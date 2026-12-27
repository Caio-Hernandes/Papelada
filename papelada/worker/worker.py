"""Processa a fila, um documento por vez."""

import sqlite3
import time
from pathlib import Path

from papelada.banco import fila
from papelada.banco.conexao import conectar
from papelada.processamento.extracao import ModeloIndisponivel
from papelada.processamento.leitura import ArquivoInvalido
from papelada.processamento.processamento import processar
from papelada.worker.gpu import esperar_esfriar


# Arquivo vazio criado na pasta de dados. Enquanto um worker está ligado, ele fica trancado.
ARQUIVO_DA_TRAVA = "trava-do-worker"


class JaExisteWorker(Exception):
    pass


def trabalhar(pasta: Path) -> None:
    trava = travar(pasta)
    banco = conectar(pasta)
    fila.recuperar_interrompidos(banco)
    print("Worker pronto. Ctrl+C para parar.", flush=True)
    try:
        while True:
            if banco.execute("SELECT 1 FROM documentos WHERE status = 'na_fila' LIMIT 1").fetchone() is None:
                time.sleep(1)
                continue
            esperar_esfriar()
            if not processar_proximo(banco, pasta):
                time.sleep(10)
    except KeyboardInterrupt:
        print("Worker parado.")
    finally:
        banco.close()
        trava.close()


def processar_proximo(banco: sqlite3.Connection, pasta: Path) -> bool:
    """Devolve False quando o modelo está fora do ar e é melhor esperar."""
    documento = fila.pegar_proximo(banco)
    if documento is None:
        return True
    id_, nome = documento["id"], documento["nome"]
    try:
        resultado = processar(pasta / "arquivos" / documento["arquivo"])
    except KeyboardInterrupt:
        fila.devolver(banco, id_)
        raise
    except ModeloIndisponivel as erro:
        fila.devolver(banco, id_)
        print(erro, flush=True)
        return False
    except (ArquivoInvalido, FileNotFoundError):
        fila.falhar(banco, id_, "o arquivo não é um PDF ou imagem que dê para abrir", definitivo=True)
        print(f"{nome}: falhou", flush=True)
    except Exception as erro:
        # Um documento com problema não pode parar a fila inteira.
        fila.falhar(banco, id_, f"erro inesperado: {erro}")
        print(f"{nome}: erro na tentativa {documento['tentativas']}: {erro!r}", flush=True)
    else:
        fila.concluir(banco, id_, resultado)
        print(f"{nome}: {resultado.status}", flush=True)
    return True


def travar(pasta: Path) -> sqlite3.Connection:
    """Impede dois workers ao mesmo tempo: o segundo devolveria à fila o documento do primeiro.

    A trava é de um arquivo SQLite só para isso. O sistema a solta sozinho se o worker cair.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    trava = sqlite3.connect(pasta / ARQUIVO_DA_TRAVA, timeout=0, isolation_level=None)
    try:
        trava.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError as erro:
        trava.close()
        raise JaExisteWorker from erro
    return trava
