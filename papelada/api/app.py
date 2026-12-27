"""A API: recebe documentos e mostra o que o worker já leu. Nunca chama o modelo."""

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from papelada.api.exportacao import gerar_csv
from papelada.banco import fila
from papelada.banco.conexao import DADOS, conectar

TAMANHO_MAXIMO = 20 * 1024 * 1024

app = FastAPI(title="Papelada")
# Impede que um site aberto no navegador se passe por este endereço para ler os documentos.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


class Resumo(BaseModel):
    """O que aparece na lista. Valores em centavos e datas em AAAA-MM-DD."""

    id: int
    nome: str
    status: str
    motivos: list[str]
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


class Documento(Resumo):
    texto: str | None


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
    return {**documento, "motivos": json.loads(documento["motivos"])}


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
def exportar(banco: Banco) -> Response:
    prontos = banco.execute("SELECT * FROM documentos WHERE status IN ('lido', 'revisar') ORDER BY id")
    return Response(
        gerar_csv(prontos.fetchall()),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="papelada.csv"'},
    )


@app.get("/api/documentos/{id_}")
def detalhar(id_: int, banco: Banco) -> Documento:
    return para_json(buscar(banco, id_))


@app.get("/api/documentos/{id_}/arquivo")
def abrir_arquivo(id_: int, banco: Banco, pasta: Pasta) -> FileResponse:
    documento = buscar(banco, id_)
    # "inline" mostra o arquivo no navegador em vez de baixar.
    return FileResponse(
        pasta / "arquivos" / documento["arquivo"], filename=documento["nome"], content_disposition_type="inline"
    )


@app.delete("/api/documentos/{id_}", status_code=204)
def excluir(id_: int, banco: Banco, pasta: Pasta) -> None:
    try:
        existia = fila.excluir(banco, id_, pasta)
    except fila.EstaSendoLido as erro:
        raise HTTPException(409, "O documento está sendo lido. Tente de novo em alguns segundos") from erro
    if not existia:
        raise HTTPException(404, "Documento não encontrado")


# Fica por último: a tela responde por tudo que não é uma rota da API.
app.mount("/", StaticFiles(directory=Path(__file__).parents[1] / "tela", html=True))
