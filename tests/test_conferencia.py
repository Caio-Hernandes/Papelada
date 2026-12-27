from datetime import date

import pytest

from papelada.processamento.conferencia import conferir, datas_no_texto, meses_no_texto, valores_no_texto

CABECALHO = "EMPÓRIO  EXEMPLO | 24/11/2024\n"
TEXTO = CABECALHO + "VALOR TOTAL | 243,48\nDESCONTO | 12,17\nVALOR A PAGAR | 231,31"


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


def frases(campos, texto):
    return [motivo.texto for motivo in conferir(campos, texto)]


def test_cupom_certo():
    assert frases(campos(), TEXTO) == []


def test_total_sem_o_desconto():
    assert frases(campos(valor_total=243.48), TEXTO) == ["243,48 menos 12,17 não dá 243,48"]


def test_desconto_trocado_com_o_total():
    assert frases(campos(desconto=231.31, valor_total=12.17), TEXTO) == [
        "desconto (231,31) maior que o total (12,17), podem estar trocados"
    ]


@pytest.mark.parametrize("desconto", [None, 0])
def test_cupom_sem_desconto(desconto):
    assert frases(campos(valor_bruto=231.31, desconto=desconto), TEXTO) == []


def test_boleto_com_valor_calculado_pelo_modelo():
    texto = CABECALHO + "Vencimento 26/10/2025\nValor do documento | 216,31\nConceder desconto de R$ 10,82 até o vencimento."
    boleto = campos(tipo="boleto", vencimento="26/10/2025", valor_bruto=216.31, desconto=10.82, valor_total=205.49)
    assert frases(boleto, texto) == ["valor total (205,49) não aparece no texto"]


def test_boleto_com_total_trocado_pelo_valor_antes_do_desconto():
    texto = CABECALHO + "Vencimento 04/08/2026\nValor do documento 4.187,08\nDescontos 460,58\nValor cobrado 3.726,50"
    boleto = campos(tipo="boleto", vencimento="04/08/2026", valor_bruto=4187.08, desconto=460.58, valor_total=3726.50)
    assert frases(boleto, texto) == []
    trocado = {**boleto, "valor_bruto": 3726.50, "valor_total": 4187.08}
    assert frases(trocado, texto) == [
        "total (4.187,08) maior que o valor antes do desconto (3.726,50), podem estar trocados"
    ]
    # O modelo também troca sem informar o desconto.
    assert len(frases({**trocado, "desconto": None}, texto)) == 1


@pytest.mark.parametrize("campo, inventado, motivo", [
    ("empresa", "Banco Exemplo", "empresa (Banco Exemplo) não aparece no texto"),
    ("data_emissao", "25/11/2024", "data de emissão (25/11/2024) não aparece no texto"),
    ("vencimento", "10/12/2024", "vencimento (10/12/2024) não aparece no texto"),
    # Tirado da data de emissão: o papel não diz que é o mês de referência.
    ("mes_referencia", "11/2024", "mês de referência (11/2024) não aparece no texto"),
])
def test_campo_que_nao_esta_escrito_no_documento(campo, inventado, motivo):
    assert frases(campos(**{campo: inventado}), TEXTO) == [motivo]


def test_mes_escrito_de_outro_jeito():
    assert frases(campos(mes_referencia="06/2024"), TEXTO + "\naluguel referente a junho de 2024") == []


def test_campos_obrigatorios_dependem_do_tipo():
    vazio = dict.fromkeys(campos(), None)
    assert frases({**vazio, "tipo": "outro"}, "") == []
    assert frases({**vazio, "tipo": "conta_de_consumo"}, "") == [
        "não encontrei: empresa",
        "não encontrei: vencimento",
        "não encontrei: valor total",
    ]


def test_data_que_nao_existe():
    assert frases(campos(data_emissao="31/02/2026"), TEXTO) == ["data inválida em data de emissão: 31/02/2026"]


def test_valores_no_texto():
    assert valores_no_texto("R$ 1.223,11 | 47.05 | RS-0,42 | 07/12/2026 | 150 kWh") == {122311, 4705, 42}


def test_datas_no_texto():
    texto = "05/03/2026 | 6-3-26 | São Paulo, 7 de março de 2026 | 31/02/2026 | 12.231.254/0001-08"
    assert datas_no_texto(texto) == {date(2026, 3, 5), date(2026, 3, 6), date(2026, 3, 7)}


def test_meses_no_texto():
    assert meses_no_texto("ref. 05/2026 | JUN/26 | julho de 2026 | 10/08/2026") == {(5, 2026), (6, 2026), (7, 2026)}


@pytest.mark.parametrize("mudancas, em_duvida", [
    ({"valor_bruto": None}, [["valor_bruto"]]),  # a frase também fala em "total", que não está em dúvida
    ({"valor_total": 243.48}, [["valor_bruto", "desconto", "valor_total"]]),
    ({"desconto": 231.31, "valor_total": 12.17}, [["desconto", "valor_total"]]),
    ({"empresa": "Banco Exemplo", "vencimento": "31/02/2026"}, [["vencimento"], ["empresa"]]),
])
def test_motivo_diz_quais_campos_estao_em_duvida(mudancas, em_duvida):
    assert [motivo.campos for motivo in conferir(campos(**mudancas), TEXTO)] == em_duvida
