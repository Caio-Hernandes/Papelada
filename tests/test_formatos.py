from datetime import date

from papelada.utils.formatos import ler_data, reais


def test_ler_data():
    assert ler_data("08/04/2025") == ler_data("2025-04-08") == date(2025, 4, 8)
    assert ler_data("08/04") is None


def test_reais():
    assert reais(1223.1) == "1.223,10"
