"""Tudo que muda um documento no banco: envio, resultado, falha e exclusão."""

import json
import shutil
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from papelada.processamento.conferencia import Motivo
from papelada.processamento.processamento import Resultado
from papelada.utils.formatos import centavos, ler_data

MAXIMO_DE_TENTATIVAS = 3
CAMPOS = ["tipo", "empresa", "mes_referencia", "data_emissao", "vencimento", "valor_bruto", "desconto", "valor_total"]
AGORA = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"


class TipoNaoAceito(Exception):
    """O arquivo não é PDF, PNG nem JPG."""


class EstaSendoLido(Exception):
    """O worker está com o documento aberto."""


def enviar(banco: sqlite3.Connection, nome: str, conteudo: BinaryIO, pasta: Path) -> int:
    # O nome guardado é sorteado, para dois "conta.pdf" não se sobrescreverem. A cópia vem antes
    # do registro: se algo falhar no meio, sobra um arquivo solto, e não um documento sem arquivo.
    arquivo = uuid4().hex + _descobrir_extensao(conteudo)
    with open(pasta / "arquivos" / arquivo, "wb") as destino:
        shutil.copyfileobj(conteudo, destino)
    return banco.execute("INSERT INTO documentos (nome, arquivo) VALUES (?, ?)", (nome, arquivo)).lastrowid


def _descobrir_extensao(conteudo: BinaryIO) -> str:
    """Olha o começo do arquivo, porque o nome pode mentir: um .exe renomeado para .pdf."""
    inicio = conteudo.read(1024)
    conteudo.seek(0)
    if b"%PDF-" in inicio:
        return ".pdf"
    if inicio.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if inicio.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    raise TipoNaoAceito


def excluir(banco: sqlite3.Connection, id_: int, pasta: Path) -> bool:
    """Apaga o registro e o arquivo. Devolve False se o documento não existe."""
    # A transação impede o worker de pegar o documento entre a conferência e a exclusão.
    banco.execute("BEGIN IMMEDIATE")
    try:
        documento = banco.execute("SELECT arquivo, status FROM documentos WHERE id = ?", (id_,)).fetchone()
        if documento is None:
            return False
        if documento["status"] == "processando":
            raise EstaSendoLido
        # O arquivo sai primeiro: se algo falhar no meio, o registro continua na lista e dá para repetir.
        (pasta / "arquivos" / documento["arquivo"]).unlink(missing_ok=True)
        banco.execute("DELETE FROM documentos WHERE id = ?", (id_,))
        return True
    finally:
        banco.execute("COMMIT")


def pegar_proximo(banco: sqlite3.Connection) -> sqlite3.Row | None:
    """Reserva o próximo documento. Escolher e marcar são um comando só, então ninguém pega o mesmo."""
    # Quem já falhou vai para o fim, para não atrasar os outros. O fetchall garante que o
    # comando terminou, e portanto foi gravado, antes de seguir.
    linhas = banco.execute("""
        UPDATE documentos SET status = 'processando', tentativas = tentativas + 1
        WHERE id = (SELECT id FROM documentos WHERE status = 'na_fila' ORDER BY tentativas, id LIMIT 1)
        RETURNING *
    """).fetchall()
    return linhas[0] if linhas else None


def concluir(banco: sqlite3.Connection, id_: int, resultado: Resultado) -> None:
    colunas = {
        "status": resultado.status,
        "motivos": _guardar_motivos(resultado.motivos),
        "texto": resultado.texto,
        **(_para_o_banco(resultado.campos) if resultado.campos else {}),
    }
    mudancas = ", ".join(f"{coluna} = :{coluna}" for coluna in colunas)
    banco.execute(
        f"UPDATE documentos SET {mudancas}, processado_em = {AGORA} WHERE id = :id", {**colunas, "id": id_}
    )


def falhar(banco: sqlite3.Connection, id_: int, motivo: str, definitivo: bool = False) -> None:
    """Volta para a fila até acabarem as tentativas. Definitivo é o que não adianta repetir."""
    banco.execute(
        f"""UPDATE documentos SET motivos = :motivos, processado_em = {AGORA},
            status = CASE WHEN :definitivo OR tentativas >= :maximo THEN 'falhou' ELSE 'na_fila' END
            WHERE id = :id""",
        {
            "motivos": _guardar_motivos([Motivo(motivo)]),
            "definitivo": definitivo,
            "maximo": MAXIMO_DE_TENTATIVAS,
            "id": id_,
        },
    )


def devolver(banco: sqlite3.Connection, id_: int) -> None:
    """Desfaz a reserva sem gastar tentativa, quando o problema não é do documento."""
    banco.execute(
        "UPDATE documentos SET status = 'na_fila', tentativas = tentativas - 1 WHERE id = ?", (id_,)
    )


def recuperar_interrompidos(banco: sqlite3.Connection) -> None:
    """Trata os documentos que estavam sendo lidos quando o worker caiu.

    A tentativa conta: um arquivo que derruba o worker sempre não pode voltar para sempre.
    """
    for linha in banco.execute("SELECT id FROM documentos WHERE status = 'processando'").fetchall():
        falhar(banco, linha["id"], "o processamento foi interrompido")


def marcar_conferido(banco: sqlite3.Connection, id_: int) -> None:
    """Uma pessoa olhou e está certo. Os motivos ficam guardados: são eles que mostram que passou por revisão."""
    banco.execute("UPDATE documentos SET status = 'lido' WHERE id = ? AND status = 'revisar'", (id_,))


def corrigir(banco: sqlite3.Connection, id_: int, campos: dict) -> bool:
    """Troca os campos pelos que a pessoa digitou. Devolve False se o documento ainda não foi lido."""
    # Na segunda correção, o COALESCE mantém o que o modelo leu, e não o que foi digitado na primeira.
    lidos = ", ".join(f"'{campo}', {campo}" for campo in CAMPOS)
    mudancas = ", ".join(f"{campo} = :{campo}" for campo in CAMPOS)
    corrigiu = banco.execute(
        f"""UPDATE documentos SET antes_da_correcao = COALESCE(antes_da_correcao, json_object({lidos})),
            {mudancas}, status = 'lido' WHERE id = :id AND status IN ('lido', 'revisar')""",
        {**campos, "id": id_},
    ).rowcount == 1
    # Salvar sem mudar nada, ou voltar tudo ao que era, não conta como correção.
    banco.execute(
        f"UPDATE documentos SET antes_da_correcao = NULL WHERE id = ? AND antes_da_correcao = json_object({lidos})", (id_,)
    )
    return corrigiu


def desfazer_conferido(banco: sqlite3.Connection, id_: int) -> None:
    """Volta ao que era antes de a pessoa conferir ou corrigir."""
    lidos = ", ".join(f"{campo} = json_extract(antes_da_correcao, '$.{campo}')" for campo in CAMPOS)
    banco.execute(
        f"UPDATE documentos SET {lidos}, antes_da_correcao = NULL WHERE id = ? AND antes_da_correcao IS NOT NULL", (id_,)
    )
    banco.execute("UPDATE documentos SET status = 'revisar' WHERE id = ? AND status = 'lido' AND motivos <> '[]'", (id_,))


def _guardar_motivos(motivos: list[Motivo]) -> str:
    return json.dumps([asdict(motivo) for motivo in motivos], ensure_ascii=False)


def ler_motivos(guardados: str) -> list[Motivo]:
    # Os documentos mais antigos guardaram só a frase, sem os campos.
    return [Motivo(m) if isinstance(m, str) else Motivo(**m) for m in json.loads(guardados)]


def _para_o_banco(campos: dict) -> dict:
    def data(texto):
        # Data inválida fica vazia: o valor original já está no motivo da revisão.
        lida = ler_data(texto) if texto else None
        return lida.isoformat() if lida else None

    def dinheiro(valor):
        return None if valor is None else centavos(valor)

    return {
        "tipo": campos["tipo"],
        "empresa": campos["empresa"],
        "mes_referencia": campos["mes_referencia"],
        "data_emissao": data(campos["data_emissao"]),
        "vencimento": data(campos["vencimento"]),
        "valor_bruto": dinheiro(campos["valor_bruto"]),
        "desconto": dinheiro(campos["desconto"]),
        "valor_total": dinheiro(campos["valor_total"]),
    }
