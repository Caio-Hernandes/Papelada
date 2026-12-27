"""Datas e dinheiro no formato brasileiro."""

from datetime import date, datetime


def ler_data(texto: str) -> date | None:
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto.strip(), formato).date()
        except ValueError:
            pass
    return None


def centavos(valor: float) -> int:
    """Compara dinheiro em centavos inteiros: em ponto flutuante, 0.1 + 0.2 não dá 0.3."""
    return round(valor * 100)


def reais(valor: float) -> str:
    return f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))
