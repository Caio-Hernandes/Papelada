from pathlib import Path

import pytest

from papelada.processamento import processamento
from papelada.processamento.extracao import TextoLongo, achar_mes_de_referencia


def test_documento_sem_texto_nao_chama_o_modelo(monkeypatch):
    monkeypatch.setattr(processamento, "ler_documento", lambda _: " \n")
    monkeypatch.setattr(processamento, "extrair_campos", lambda _: 1 / 0)
    resultado = processamento.processar(Path("vazio.png"))
    assert (resultado.status, resultado.campos) == ("revisar", None)


def test_documento_longo_vai_para_revisao_com_o_texto(monkeypatch):
    def extrair(_):
        raise TextoLongo

    monkeypatch.setattr(processamento, "ler_documento", lambda _: "texto enorme")
    monkeypatch.setattr(processamento, "extrair_campos", extrair)
    resultado = processamento.processar(Path("longo.pdf"))
    assert (resultado.status, resultado.texto) == ("revisar", "texto enorme")
    assert [motivo.texto for motivo in resultado.motivos] == ["documento longo demais para o modelo"]


@pytest.mark.parametrize("texto, mes", [
    ("Aluguel residencial - ref. 10/2024 | Autenticação mecânica", "10/2024"),
    ("Mês de referência: 11/2026", "11/2026"),
    ("MÊS DE REFERENCIA 11/2026", "11/2026"),
    ("ref. 05/2026\nref. 05/2026", "05/2026"),
    ("ref. 05/2026\nref. 06/2026", None),
    ("ref. 13/2026", None),
    ("ref. 05/10/2026", None),
    ("referente a 05/2026", None),
    ("Vencimento 10/2024", None),
])
def test_acha_o_mes_de_referencia(texto, mes):
    assert achar_mes_de_referencia(texto) == mes


@pytest.mark.parametrize("do_modelo, final", [(None, "10/2024"), ("09/2024", "09/2024")])
def test_o_texto_so_completa_o_mes_que_o_modelo_deixou_em_branco(monkeypatch, do_modelo, final):
    campos = dict.fromkeys(["empresa", "data_emissao", "vencimento", "valor_bruto", "desconto", "valor_total"])
    campos |= {"tipo": "outro", "mes_referencia": do_modelo}
    monkeypatch.setattr(processamento, "ler_documento", lambda _: "Aluguel - ref. 10/2024")
    monkeypatch.setattr(processamento, "extrair_campos", lambda _: campos)
    assert processamento.processar(Path("boleto.pdf")).campos["mes_referencia"] == final


@pytest.mark.parametrize("vencimento, texto, tipo", [
    ("14/12/2026", "NOTA FISCAL\nVENCIMENTO 14/12/2026", "conta_de_consumo"),
    ("14/12/2026", "NOTA FISCAL\nVENCIMENTO 15/12/2026", "cupom_fiscal"),  # data que não está no papel
    ("14/12/2026", "Emissão 14/12/2026", "cupom_fiscal"),  # o papel não fala em vencimento
    (None, "Vencimento do cartão", "cupom_fiscal"),
])
def test_cupom_com_vencimento_e_uma_conta(monkeypatch, vencimento, texto, tipo):
    campos = dict.fromkeys(["empresa", "mes_referencia", "data_emissao", "valor_bruto", "desconto", "valor_total"])
    campos |= {"tipo": "cupom_fiscal", "vencimento": vencimento}
    monkeypatch.setattr(processamento, "ler_documento", lambda _: texto)
    monkeypatch.setattr(processamento, "extrair_campos", lambda _: campos)
    assert processamento.processar(Path("conta.jpg")).campos["tipo"] == tipo
