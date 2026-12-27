"""Confere os campos que o modelo extraiu. Só aponta problemas, nunca corrige."""

import re
from dataclasses import dataclass, field
from datetime import date

from papelada.utils.formatos import centavos, ler_data, reais, simplificar

OBRIGATORIOS = {
    "conta_de_consumo": ["empresa", "vencimento", "valor_total"],
    "boleto": ["empresa", "vencimento", "valor_total"],
    "cupom_fiscal": ["empresa", "data_emissao", "valor_total"],
    "recibo": ["data_emissao", "valor_total"],
    "outro": [],
}
NOMES = {
    "empresa": "empresa",
    "mes_referencia": "mês de referência",
    "data_emissao": "data de emissão",
    "vencimento": "vencimento",
    "valor_bruto": "valor antes do desconto",
    "desconto": "desconto",
    "valor_total": "valor total",
}


@dataclass
class Motivo:
    """A frase que a pessoa lê e os campos em dúvida, para a tela saber o que destacar."""

    texto: str
    campos: list[str] = field(default_factory=list)


def conferir(campos: dict, texto: str) -> list[Motivo]:
    """Devolve os motivos para uma pessoa revisar. Lista vazia quer dizer que está tudo certo."""
    motivos = [Motivo(f"não encontrei: {NOMES[c]}", [c]) for c in OBRIGATORIOS[campos["tipo"]] if campos[c] is None]

    # O modelo pode responder algo que não está escrito em lugar nenhum. Tudo que ele diz tem que estar no texto.
    datas = datas_no_texto(texto)
    for campo in ("data_emissao", "vencimento"):
        if campos[campo] is None:
            continue
        data = ler_data(campos[campo])
        if data is None:
            motivos.append(Motivo(f"data inválida em {NOMES[campo]}: {campos[campo]}", [campo]))
        elif data not in datas:
            motivos.append(Motivo(f"{NOMES[campo]} ({campos[campo]}) não aparece no texto", [campo]))

    mes, empresa = campos["mes_referencia"], campos["empresa"]
    if mes and not meses_no_texto(mes) & meses_no_texto(texto):
        motivos.append(Motivo(f"{NOMES['mes_referencia']} ({mes}) não aparece no texto", ["mes_referencia"]))
    if empresa and simplificar(empresa) not in simplificar(texto):
        motivos.append(Motivo(f"{NOMES['empresa']} ({empresa}) não aparece no texto", ["empresa"]))

    # Nos valores, o caso mais comum é o modelo fazer uma conta por conta própria.
    no_texto = valores_no_texto(texto)
    for campo in ("valor_bruto", "desconto", "valor_total"):
        # Desconto zero é o mesmo que não ter desconto, e o papel nem sempre o imprime.
        if campos[campo] and centavos(campos[campo]) not in no_texto:
            motivos.append(Motivo(f"{NOMES[campo]} ({reais(campos[campo])}) não aparece no texto", [campo]))

    bruto, desconto, total = campos["valor_bruto"], campos["desconto"] or 0, campos["valor_total"]
    if campos["tipo"] == "cupom_fiscal" and total is not None:
        motivos += _conferir_desconto(bruto, desconto, total)
    elif bruto is not None and total is not None and total > bruto:
        # Pode estar certo, se houver juros ou multa, mas conferir à toa custa menos que um valor errado.
        motivos.append(Motivo(
            f"total ({reais(total)}) maior que o valor antes do desconto ({reais(bruto)}), podem estar trocados",
            ["valor_bruto", "valor_total"],
        ))
    return motivos


def _conferir_desconto(bruto: float | None, desconto: float, total: float) -> list[Motivo]:
    if bruto is None:
        return [Motivo("não encontrei: valor antes do desconto, para conferir o total", ["valor_bruto"])]
    if centavos(bruto) - centavos(desconto) != centavos(total):
        return [Motivo(
            f"{reais(bruto)} menos {reais(desconto)} não dá {reais(total)}", ["valor_bruto", "desconto", "valor_total"]
        )]
    # A conta também fecha com desconto e total trocados. Desconto maior que o total é sinal disso.
    if desconto > total:
        return [Motivo(
            f"desconto ({reais(desconto)}) maior que o total ({reais(total)}), podem estar trocados",
            ["desconto", "valor_total"],
        )]
    return []


def valores_no_texto(texto: str) -> set[int]:
    """Todos os números com centavos do texto, em centavos: 1.234,56 e 1234.56 viram 123456."""
    achados = re.findall(r"(?<![\d.,])(\d[\d.,]*)[.,](\d\d)(?!\d)", texto)
    return {int(re.sub(r"\D", "", inteiro) + decimais) for inteiro, decimais in achados}


_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
_NOME_DO_MES = rf"({'|'.join(_MESES)})[a-zç]*"


def datas_no_texto(texto: str) -> set[date]:
    """As datas escritas como 05/03/2026, 05/03/26 ou 5 de março de 2026."""
    achadas = re.findall(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d\d)(?!\d)", texto)
    achadas += re.findall(rf"(?<!\d)(\d{{1,2}})º?\s*de\s*{_NOME_DO_MES}\s*de\s*(\d{{4}})", texto.lower())
    datas = set()
    for dia, mes, ano in achadas:
        try:
            datas.add(date(_ano(ano), _mes(mes), int(dia)))
        except ValueError:
            pass  # um número qualquer com cara de data
    return datas


def meses_no_texto(texto: str) -> set[tuple[int, int]]:
    """Os meses escritos sem o dia: 05/2026, mai/26 ou maio de 2026. O de uma data completa não conta."""
    texto = texto.lower()
    achados = re.findall(r"(?<![\d/.-])(\d{1,2})[/-](\d{4}|\d\d)(?![\d/.-])", texto)
    achados += re.findall(rf"\b{_NOME_DO_MES}\s*(?:/|-|de)?\s*(\d{{4}}|\d\d)(?!\d)", texto)
    return {(_mes(mes), _ano(ano)) for mes, ano in achados}


def _mes(mes: str) -> int:
    return int(mes) if mes.isdigit() else _MESES.index(mes) + 1


def _ano(ano: str) -> int:
    return int(ano) + 2000 if len(ano) == 2 else int(ano)
