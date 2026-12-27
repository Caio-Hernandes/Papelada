import pytest

from papelada.processamento.conferencia import conferir, valores_no_texto

TEXTO = "VALOR TOTAL | 243,48\nDESCONTO | 12,17\nVALOR A PAGAR | 231,31"


def campos(**mudancas):
    return {
        "tipo": "cupom_fiscal",
        "empresa": "Empório Exemplo",
        "mes_referencia": None,
        "data_emissao": "24/11/2024",
        "vencimento": None,
        "valor_bruto": 243.48,
        "desconto": 12.17,
        "valor_total": 231.31,
        **mudancas,
    }


def test_cupom_certo():
    assert conferir(campos(), TEXTO) == []


def test_total_sem_o_desconto():
    assert conferir(campos(valor_total=243.48), TEXTO) == ["243,48 menos 12,17 não dá 243,48"]


def test_desconto_trocado_com_o_total():
    assert conferir(campos(desconto=231.31, valor_total=12.17), TEXTO) == [
        "desconto (231,31) maior que o total (12,17), podem estar trocados"
    ]


@pytest.mark.parametrize("desconto", [None, 0])
def test_cupom_sem_desconto(desconto):
    assert conferir(campos(valor_bruto=231.31, desconto=desconto), TEXTO) == []


def test_boleto_com_valor_calculado_pelo_modelo():
    texto = "Valor do documento | 216,31\nConceder desconto de R$ 10,82 até o vencimento."
    boleto = campos(tipo="boleto", vencimento="26/10/2025", valor_bruto=216.31, desconto=10.82, valor_total=205.49)
    assert conferir(boleto, texto) == ["valor total (205,49) não aparece no texto"]


def test_boleto_com_total_trocado_pelo_valor_antes_do_desconto():
    texto = "Valor do documento 4.187,08\nDescontos 460,58\nValor cobrado 3.726,50"
    boleto = campos(tipo="boleto", vencimento="04/08/2026", valor_bruto=4187.08, desconto=460.58, valor_total=3726.50)
    assert conferir(boleto, texto) == []
    trocado = {**boleto, "valor_bruto": 3726.50, "valor_total": 4187.08}
    assert conferir(trocado, texto) == [
        "total (4.187,08) maior que o valor antes do desconto (3.726,50), podem estar trocados"
    ]


def test_campos_obrigatorios_dependem_do_tipo():
    vazio = dict.fromkeys(campos(), None)
    assert conferir({**vazio, "tipo": "outro"}, "") == []
    assert conferir({**vazio, "tipo": "conta_de_consumo"}, "") == [
        "não encontrei: empresa",
        "não encontrei: vencimento",
        "não encontrei: valor total",
    ]


def test_data_que_nao_existe():
    assert conferir(campos(data_emissao="31/02/2026"), TEXTO) == ["data inválida em data de emissão: 31/02/2026"]


def test_valores_no_texto():
    assert valores_no_texto("R$ 1.223,11 | 47.05 | RS-0,42 | 07/12/2026 | 150 kWh") == {122311, 4705, 42}
