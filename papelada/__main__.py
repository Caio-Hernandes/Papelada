"""Comandos do Papelada:

python -m papelada worker                    processa a fila
python -m papelada enviar conta.pdf foto.jpg põe documentos na fila
python -m papelada lista                     mostra os documentos e os status
"""

import json
import sys
from pathlib import Path

from papelada import fila
from papelada.banco import DADOS, conectar


def enviar(caminhos: list[str]) -> None:
    banco = conectar()
    for caminho in map(Path, caminhos):
        if caminho.is_file():
            print(f"{caminho.name}: na fila, documento {fila.enviar(banco, caminho, DADOS)}")
        else:
            print(f"{caminho}: arquivo não encontrado")


def lista() -> None:
    from papelada.conferencia import reais

    for d in conectar().execute("SELECT * FROM documentos ORDER BY id"):
        valor = "" if d["valor_total"] is None else f"R$ {reais(d['valor_total'] / 100)}"
        print(f"{d['id']:>3}  {d['status']:<12} {d['tipo'] or '':<17} {valor:<14} {d['nome']}")
        for motivo in json.loads(d["motivos"]):
            print(f"       - {motivo}")


def worker() -> None:
    # Só o worker precisa do Indra, que demora a carregar.
    from papelada.worker import JaExisteWorker, trabalhar

    try:
        trabalhar(DADOS)
    except JaExisteWorker:
        sys.exit("Já existe um worker rodando.")


match sys.argv[1:]:
    case ["worker"]:
        worker()
    case ["enviar", _, *_]:
        enviar(sys.argv[2:])
    case ["lista"]:
        lista()
    case _:
        sys.exit(__doc__)
