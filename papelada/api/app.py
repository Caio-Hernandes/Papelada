"""A API: recebe documentos e mostra o que o worker já leu. Nunca chama o modelo."""

import sqlite3
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import cv2
import pypdfium2
from fastapi import Depends, FastAPI, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from papelada.api.exportacao import gerar_csv
from papelada.banco import fila
from papelada.banco.conexao import DADOS, conectar
from papelada.processamento.conferencia import Motivo

TAMANHO_MAXIMO = 20 * 1024 * 1024

app = FastAPI(title="Papelada")
# Impede que um site aberto no navegador se passe por este endereço para ler os documentos.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


class Resumo(BaseModel):
    """O que aparece na lista. Valores em centavos e datas em AAAA-MM-DD."""

    id: int
    nome: str
    status: str
    motivos: list[Motivo]
    tipo: str | None
    empresa: str | None
    mes_referencia: str | None
    data_emissao: str | None
    vencimento: str | None
    valor_bruto: int | None
    desconto: int | None
    valor_total: int | None
    enviado_em: str
    processado_em: str | None
    corrigido: bool  # uma pessoa mudou algum campo


class Documento(Resumo):
    texto: str | None
    # Só dos PDFs. A proporção é a largura dividida pela altura da primeira página.
    proporcao: float | None
    paginas: int | None


Centavos = Annotated[int, Field(ge=0, le=100_000_000_00)]


class Correcao(BaseModel):
    """Todos os campos, como devem ficar. O que vier nulo fica vazio."""

    tipo: Literal["conta_de_consumo", "boleto", "cupom_fiscal", "recibo", "outro"]
    empresa: Annotated[str, Field(min_length=1, max_length=200)] | None
    mes_referencia: Annotated[str, Field(pattern=r"^(0[1-9]|1[0-2])/\d{4}$")] | None
    data_emissao: date | None
    vencimento: date | None
    valor_bruto: Centavos | None
    desconto: Centavos | None
    valor_total: Centavos | None


def pasta_de_dados() -> Path:
    return DADOS


Pasta = Annotated[Path, Depends(pasta_de_dados)]


def abrir_banco(pasta: Pasta) -> Iterator[sqlite3.Connection]:
    banco = conectar(pasta)
    try:
        yield banco
    finally:
        banco.close()


Banco = Annotated[sqlite3.Connection, Depends(abrir_banco)]


def buscar(banco: sqlite3.Connection, id_: int) -> sqlite3.Row:
    documento = banco.execute("SELECT * FROM documentos WHERE id = ?", (id_,)).fetchone()
    if documento is None:
        raise HTTPException(404, "Documento não encontrado")
    return documento


def para_json(documento: sqlite3.Row) -> dict:
    return {
        **documento,
        "motivos": fila.ler_motivos(documento["motivos"]),
        "corrigido": documento["antes_da_correcao"] is not None,
    }


# O leitor de PDF não aceita duas threads ao mesmo tempo, e a API atende cada requisição em uma.
_um_pdf_por_vez = Lock()


def medir_pdf(caminho: Path) -> dict:
    """O que a tela precisa para mostrar o PDF sem sobra em volta."""
    nada = {"proporcao": None, "paginas": None}  # a tela usa a proporção de uma A4
    if caminho.suffix != ".pdf":
        return nada
    with _um_pdf_por_vez:
        try:
            with pypdfium2.PdfDocument(caminho) as pdf:
                largura, altura = pdf.get_page_size(0)
                return {"proporcao": round(largura / altura, 4), "paginas": len(pdf)}
        except (pypdfium2.PdfiumError, OSError, ZeroDivisionError):
            return nada


def desenhar_pagina(caminho: Path, numero: int) -> bytes | None:
    """Uma página do PDF como JPG, ou None se ela não existe ou o arquivo não abre."""
    with _um_pdf_por_vez:
        try:
            with pypdfium2.PdfDocument(caminho) as pdf:
                if not 1 <= numero <= len(pdf):
                    return None
                pagina = pdf[numero - 1]
                # O lado maior fica com 2000 pontos: dá para ler as letras pequenas sem a imagem pesar.
                imagem = pagina.render(scale=2000 / max(pagina.get_size())).to_numpy()
                return cv2.imencode(".jpg", imagem, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
        except (pypdfium2.PdfiumError, OSError, ZeroDivisionError):
            return None


@app.post("/api/documentos", status_code=201)
def enviar(arquivo: UploadFile, banco: Banco, pasta: Pasta) -> Resumo:
    if arquivo.size > TAMANHO_MAXIMO:
        raise HTTPException(413, "O arquivo passa de 20 MB")
    try:
        id_ = fila.enviar(banco, arquivo.filename or "sem nome", arquivo.file, pasta)
    except fila.TipoNaoAceito as erro:
        raise HTTPException(415, "Só aceito PDF, PNG e JPG") from erro
    return para_json(buscar(banco, id_))


@app.get("/api/documentos")
def listar(banco: Banco) -> list[Resumo]:
    return [para_json(d) for d in banco.execute("SELECT * FROM documentos ORDER BY id DESC")]


@app.get("/api/documentos.csv")
def exportar(banco: Banco, id_: Annotated[list[int] | None, Query(alias="id")] = None) -> Response:
    """Todos os que já foram lidos ou, com ?id=3&id=7, só os pedidos."""
    prontos = banco.execute("SELECT * FROM documentos WHERE status IN ('lido', 'revisar') ORDER BY id").fetchall()
    if id_ is not None:
        prontos = [d for d in prontos if d["id"] in set(id_)]
    return Response(
        gerar_csv(prontos),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="papelada.csv"'},
    )


@app.get("/api/documentos/{id_}")
def detalhar(id_: int, banco: Banco, pasta: Pasta) -> Documento:
    documento = buscar(banco, id_)
    return {**para_json(documento), **medir_pdf(pasta / "arquivos" / documento["arquivo"])}


@app.get("/api/documentos/{id_}/arquivo")
def abrir_arquivo(id_: int, banco: Banco, pasta: Pasta) -> FileResponse:
    documento = buscar(banco, id_)
    # "inline" mostra o arquivo no navegador em vez de baixar.
    return FileResponse(
        pasta / "arquivos" / documento["arquivo"], filename=documento["nome"], content_disposition_type="inline"
    )


@app.get("/api/documentos/{id_}/paginas/{numero}", response_class=Response)
def abrir_pagina(id_: int, numero: int, banco: Banco, pasta: Pasta) -> Response:
    """A tela mostra o PDF como imagem: em celular, o navegador não mostra PDF dentro da página."""
    documento = buscar(banco, id_)
    imagem = desenhar_pagina(pasta / "arquivos" / documento["arquivo"], numero)
    if imagem is None:
        raise HTTPException(404, "Página não encontrada")
    return Response(imagem, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.put("/api/documentos/{id_}/campos")
def corrigir(id_: int, correcao: Correcao, banco: Banco) -> Resumo:
    buscar(banco, id_)
    if not fila.corrigir(banco, id_, correcao.model_dump(mode="json")):
        raise HTTPException(409, "Só dá para corrigir um documento que já foi lido")
    return para_json(buscar(banco, id_))


@app.put("/api/documentos/{id_}/conferido")
def marcar_conferido(id_: int, banco: Banco) -> Resumo:
    fila.marcar_conferido(banco, id_)
    return para_json(buscar(banco, id_))


@app.delete("/api/documentos/{id_}/conferido")
def desfazer_conferido(id_: int, banco: Banco) -> Resumo:
    fila.desfazer_conferido(banco, id_)
    return para_json(buscar(banco, id_))


@app.delete("/api/documentos/{id_}", status_code=204)
def excluir(id_: int, banco: Banco, pasta: Pasta) -> None:
    try:
        existia = fila.excluir(banco, id_, pasta)
    except fila.EstaSendoLido as erro:
        raise HTTPException(409, "O documento está sendo lido. Tente de novo em alguns segundos") from erro
    if not existia:
        raise HTTPException(404, "Documento não encontrado")


class Tela(StaticFiles):
    """Sem este cabeçalho, o navegador pode continuar com a tela antiga depois de uma atualização.

    "no-cache" não impede de guardar: só obriga a perguntar se mudou antes de usar.
    """

    def file_response(self, *args, **kwargs) -> Response:
        resposta = super().file_response(*args, **kwargs)
        resposta.headers["Cache-Control"] = "no-cache"
        return resposta


# Fica por último: a tela responde por tudo que não é uma rota da API.
app.mount("/", Tela(directory=Path(__file__).parents[1] / "tela", html=True))
