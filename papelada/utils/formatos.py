"""Datas, dinheiro e nomes no formato brasileiro."""

import re
import unicodedata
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


def simplificar(texto: str) -> str:
    """Deixa só letras e números, para comparar nomes sem contar acentos, espaços e maiúsculas."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())
