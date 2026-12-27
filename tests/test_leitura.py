from dataclasses import dataclass
from pathlib import Path

import pytest

from papelada.processamento.leitura import ArquivoInvalido, ler_documento, montar_linhas


@dataclass
class Trecho:
    text: str
    box: list[float]


def cupom(inclinacao: float) -> list[Trecho]:
    """Três linhas com produto, conta e valor. A inclinação desce ou sobe os trechos da direita."""
    trechos = []
    for linha in range(3):
        for coluna, (nome, x) in enumerate([("rotulo", 0), ("meio", 250), ("valor", 500)]):
            y = 40 * linha + inclinacao * x
            trechos.append(Trecho(f"{nome}{linha}", [x, y, x + 100, y + 30]))
    return trechos


@pytest.mark.parametrize("inclinacao", [0, 0.03, -0.03, 0.05, -0.05])
def test_junta_rotulo_e_valor_mesmo_em_foto_torta(inclinacao):
    # Com 0.05, o valor fica 25 pixels fora do lugar: mais perto da linha vizinha do que da sua.
    assert montar_linhas(cupom(inclinacao)).splitlines() == [
        "rotulo0 | meio0 | valor0",
        "rotulo1 | meio1 | valor1",
        "rotulo2 | meio2 | valor2",
    ]


def test_paragrafo_apertado_nao_vira_uma_linha_so():
    # Caixas altas que se sobrepõem, como em foto de letra miúda.
    trechos = [Trecho(f"linha{n}", [0, 14 * n, 900, 14 * n + 30]) for n in range(4)]
    assert montar_linhas(trechos).splitlines() == ["linha0", "linha1", "linha2", "linha3"]


def test_pagina_sem_trechos():
    assert montar_linhas([]) == ""


def test_arquivo_que_nao_e_documento():
    with pytest.raises(ArquivoInvalido):
        ler_documento(Path(__file__))
