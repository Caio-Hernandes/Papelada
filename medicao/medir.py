"""Mede os acertos em documentos que não foram usados para desenvolver o projeto.

Uso: python -m medicao.medir PASTA_DA_BASE

A base é https://github.com/AndreCA1/dataset_sintetico_documentos_fiscais_brasileiros,
com o fotos_reais.zip do release v1.0 descompactado na raiz.

Passa cada foto pelo mesmo caminho do worker e compara os campos com o gabarito da base.
Um campo só está certo se for igual ao impresso, sem contar acentos, espaços e maiúsculas.
"""

import json
import os
import re
import statistics
import sys
import threading
import time
import unicodedata
from collections import Counter
from pathlib import Path

from papelada.processamento.processamento import processar
from papelada.utils.formatos import centavos, ler_data
from papelada.worker.gpu import esperar_esfriar, temperatura

INEDITOS = Path(__file__).parent / "ineditos.txt"
LIMITE_C = 70
TIPOS = {"boleto": "boleto", "nfce": "cupom_fiscal", "recibo": "recibo"}
GABARITOS = {
    "boleto": "dados/sinteticos/boletos/gabarito.json",
    "nfce": "dados/sinteticos/notas_fiscais/nfce/gabarito.json",
    "recibo": "dados/sinteticos/recibos/gabarito.json",
}
pico = 0


def vigiar() -> None:
    """Para tudo se a GPU chegar ao limite."""
    global pico
    while True:
        atual = temperatura()
        if atual is None:
            return
        pico = max(pico, atual)
        if atual >= LIMITE_C:
            print(f"PARADO: GPU em {atual} °C", flush=True)
            os._exit(2)
        time.sleep(1)


def esperado(id_: str, gabaritos: dict) -> dict:
    tipo = id_.split("_")[0]
    d = gabaritos[tipo][id_]
    comum = {"tipo": TIPOS[tipo], "mes_referencia": None, "vencimento": None}
    if tipo == "boleto":
        referencia = re.search(r"ref\. (\d\d/\d{4})", " ".join(d["demonstrativo"]))
        return comum | {
            "empresa": d["beneficiario"]["nome"],
            "mes_referencia": referencia and referencia[1],
            "data_emissao": d["data_documento"],
            "vencimento": d["data_vencimento"],
            "valor_total": d["valor_cobrado"],
        }
    if tipo == "nfce":
        return comum | {
            "empresa": d["emitente"]["nome"],
            "data_emissao": d["data_emissao"],
            "valor_total": d["valor_total"],
        }
    # A empresa fica de fora: quem emite o recibo costuma ser uma pessoa.
    return comum | {"data_emissao": d["data"], "valor_total": d["valor"]}


def certo(campo: str, resposta, gabarito) -> bool:
    if resposta is None or gabarito is None:
        return resposta is gabarito
    if campo == "valor_total":
        return centavos(resposta) == centavos(gabarito)
    if campo in ("data_emissao", "vencimento"):
        return str(ler_data(resposta)) == gabarito
    return simplificar(resposta) == simplificar(gabarito)


def simplificar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())


def carregar_gabaritos(base: Path) -> dict:
    gabaritos = {}
    for tipo, caminho in GABARITOS.items():
        conteudo = json.loads((base / caminho).read_text(encoding="utf-8"))
        gabaritos[tipo] = {d["id"]: d for d in conteudo.get("boletos") or conteudo["documentos"]}
    return gabaritos


def medir(base: Path) -> None:
    gabaritos = carregar_gabaritos(base)
    acertos, totais, valores, tempos = Counter(), Counter(), Counter(), []
    threading.Thread(target=vigiar, daemon=True).start()

    for linha in INEDITOS.read_text(encoding="utf-8").splitlines():
        id_, foto = linha.split()
        esperar_esfriar()
        inicio = time.perf_counter()
        resultado = processar(base / foto)
        tempos.append(time.perf_counter() - inicio)

        erros, tipo = [], id_.split("_")[0]
        for campo, gabarito in esperado(id_, gabaritos).items():
            resposta = resultado.campos and resultado.campos[campo]
            ok = certo(campo, resposta, gabarito)
            for chave in (campo, tipo, "total"):
                totais[chave] += 1
                acertos[chave] += ok
            if not ok:
                erros.append(f"{campo}: {resposta!r}, certo {gabarito!r}")
            if campo == "valor_total":
                valores[f"valor {'certo' if ok else 'errado'}, {resultado.status}"] += 1
        print(f"{id_} {tempos[-1]:.1f}s {resultado.status}", *erros, *resultado.motivos, sep="\n   ", flush=True)

    print()
    for chave, total in totais.items():
        print(f"{chave}: {acertos[chave]} de {total} ({acertos[chave] / total:.1%})")
    print(dict(valores))
    print(f"tempo por documento: mediana {statistics.median(tempos):.1f} s, máximo {max(tempos):.1f} s")
    print(f"pico da GPU: {pico} °C")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    medir(Path(sys.argv[1]))
