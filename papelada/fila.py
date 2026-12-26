"""As mudanças de status de um documento, do envio ao resultado."""

import json
import shutil
import sqlite3
from pathlib import Path
from uuid import uuid4

from papelada.conferencia import centavos, ler_data
from papelada.processamento import Resultado

MAXIMO_DE_TENTATIVAS = 3
AGORA = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"


def enviar(banco: sqlite3.Connection, origem: Path, pasta: Path) -> int:
    # O nome guardado é sorteado, para dois "conta.pdf" não se sobrescreverem. A cópia vem antes
    # do registro: se algo falhar no meio, sobra um arquivo solto, e não um documento sem arquivo.
    arquivo = uuid4().hex + origem.suffix.lower()
    shutil.copyfile(origem, pasta / "arquivos" / arquivo)
    return banco.execute(
        "INSERT INTO documentos (nome, arquivo) VALUES (?, ?)", (origem.name, arquivo)
    ).lastrowid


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
        "motivos": json.dumps(resultado.motivos, ensure_ascii=False),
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
            "motivos": json.dumps([motivo], ensure_ascii=False),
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
