"""Exporta os documentos lidos em CSV, no formato que o Excel brasileiro abre direto."""

import csv
import json
import sqlite3
from datetime import date
from io import StringIO

from papelada.utils.formatos import reais

CABECALHO = [
    "arquivo", "tipo", "empresa", "mes_referencia", "data_emissao", "vencimento",
    "valor_bruto", "desconto", "valor_total", "status", "motivos", "texto",
]


def gerar_csv(documentos: list[sqlite3.Row]) -> str:
    saida = StringIO()
    # Com ponto e vírgula e vírgula decimal, o Excel em português separa as colunas sozinho.
    planilha = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    planilha.writerow(CABECALHO)
    for d in documentos:
        planilha.writerow([
            _texto(d["nome"]),
            d["tipo"],
            _texto(d["empresa"]),
            _texto(d["mes_referencia"]),
            _data(d["data_emissao"]),
            _data(d["vencimento"]),
            _dinheiro(d["valor_bruto"]),
            _dinheiro(d["desconto"]),
            _dinheiro(d["valor_total"]),
            d["status"],
            _texto(", ".join(json.loads(d["motivos"]))),
            # Em "outro" não há valores nem vencimento, então o que interessa é o texto.
            _texto(d["texto"]) if d["tipo"] == "outro" else "",
        ])
    # A marca no início avisa ao Excel que o texto é UTF-8. Sem ela, os acentos quebram.
    return "\ufeff" + saida.getvalue()


def _texto(valor: str | None) -> str:
    # O Excel executa célula que começa com estes sinais, e o texto vem de um documento qualquer.
    return f"'{valor}" if valor and valor[0] in "=+-@\t\r" else valor or ""


def _data(valor: str | None) -> str:
    return date.fromisoformat(valor).strftime("%d/%m/%Y") if valor else ""


def _dinheiro(centavos: int | None) -> str:
    return "" if centavos is None else reais(centavos / 100).replace(".", "")
