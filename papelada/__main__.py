"""Comandos do Papelada:

python -m papelada api                       abre o servidor em http://localhost:8000
python -m papelada worker                    processa a fila
python -m papelada enviar conta.pdf foto.jpg põe documentos na fila
python -m papelada lista                     mostra os documentos e os status
"""

import os
import sys
from pathlib import Path

from papelada.banco import fila
from papelada.banco.conexao import DADOS, conectar


def enviar(caminhos: list[str]) -> None:
    banco = conectar()
    for caminho in map(Path, caminhos):
        try:
            with open(caminho, "rb") as conteudo:
                id_ = fila.enviar(banco, caminho.name, conteudo, DADOS)
        except fila.TipoNaoAceito:
            print(f"{caminho.name}: só aceito PDF, PNG e JPG")
        except OSError as erro:
            print(f"{caminho}: {erro.strerror}")
        else:
            print(f"{caminho.name}: na fila, documento {id_}")


def lista() -> None:
    from papelada.utils.formatos import reais

    for d in conectar().execute("SELECT * FROM documentos ORDER BY id"):
        valor = "" if d["valor_total"] is None else f"R$ {reais(d['valor_total'] / 100)}"
        print(f"{d['id']:>3}  {d['status']:<12} {d['tipo'] or '':<17} {valor:<14} {d['nome']}")
        for motivo in fila.ler_motivos(d["motivos"]):
            print(f"       - {motivo.texto}")


def worker() -> None:
    # Só o worker precisa do Indra, que demora a carregar.
    from papelada.worker.worker import JaExisteWorker, trabalhar

    try:
        trabalhar(DADOS)
    except JaExisteWorker:
        sys.exit("Já existe um worker rodando.")


def api() -> None:
    import uvicorn

    # 127.0.0.1 só aceita conexões deste computador. Os documentos não ficam visíveis na rede.
    # No Docker o endereço muda, e quem faz essa restrição é o compose.yaml.
    uvicorn.run("papelada.api.app:app", host=os.environ.get("PAPELADA_HOST", "127.0.0.1"), port=8000)


match sys.argv[1:]:
    case ["api"]:
        api()
    case ["worker"]:
        worker()
    case ["enviar", _, *_]:
        enviar(sys.argv[2:])
    case ["lista"]:
        lista()
    case _:
        sys.exit(__doc__)
