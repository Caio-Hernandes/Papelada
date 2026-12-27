"""Confere os campos que o modelo extraiu. Só aponta problemas, nunca corrige."""

import re

from papelada.utils.formatos import centavos, ler_data, reais

OBRIGATORIOS = {
    "conta_de_consumo": ["empresa", "vencimento", "valor_total"],
    "boleto": ["empresa", "vencimento", "valor_total"],
    "cupom_fiscal": ["empresa", "data_emissao", "valor_total"],
    "recibo": ["data_emissao", "valor_total"],
    "outro": [],
}
NOMES = {
    "empresa": "empresa",
    "data_emissao": "data de emissão",
    "vencimento": "vencimento",
    "valor_bruto": "valor antes do desconto",
    "desconto": "desconto",
    "valor_total": "valor total",
}


def conferir(campos: dict, texto: str) -> list[str]:
    """Devolve os motivos para uma pessoa revisar. Lista vazia quer dizer que está tudo certo."""
    motivos = [f"não encontrei: {NOMES[c]}" for c in OBRIGATORIOS[campos["tipo"]] if campos[c] is None]

    for campo in ("data_emissao", "vencimento"):
        if campos[campo] is not None and ler_data(campos[campo]) is None:
            motivos.append(f"data inválida em {NOMES[campo]}: {campos[campo]}")

    # O modelo às vezes faz contas e responde um valor que não está escrito em lugar nenhum.
    no_texto = valores_no_texto(texto)
    for campo in ("valor_bruto", "desconto", "valor_total"):
        # Desconto zero é o mesmo que não ter desconto, e o papel nem sempre o imprime.
        if campos[campo] and centavos(campos[campo]) not in no_texto:
            motivos.append(f"{NOMES[campo]} ({reais(campos[campo])}) não aparece no texto")

    bruto, desconto, total = campos["valor_bruto"], campos["desconto"] or 0, campos["valor_total"]
    if campos["tipo"] == "cupom_fiscal" and total is not None:
        motivos += _conferir_desconto(bruto, desconto, total)
    elif desconto and bruto is not None and total is not None and total > bruto:
        # Conta e boleto podem ter juros e multa, então a soma exata não é cobrada deles.
        motivos.append(f"total ({reais(total)}) maior que o valor antes do desconto ({reais(bruto)}), podem estar trocados")
    return motivos


def _conferir_desconto(bruto: float | None, desconto: float, total: float) -> list[str]:
    if bruto is None:
        return ["não encontrei: valor antes do desconto, para conferir o total"]
    if centavos(bruto) - centavos(desconto) != centavos(total):
        return [f"{reais(bruto)} menos {reais(desconto)} não dá {reais(total)}"]
    # A conta também fecha com desconto e total trocados. Desconto maior que o total é sinal disso.
    if desconto > total:
        return [f"desconto ({reais(desconto)}) maior que o total ({reais(total)}), podem estar trocados"]
    return []


def valores_no_texto(texto: str) -> set[int]:
    """Todos os números com centavos do texto, em centavos: 1.234,56 e 1234.56 viram 123456."""
    achados = re.findall(r"(?<![\d.,])(\d[\d.,]*)[.,](\d\d)(?!\d)", texto)
    return {int(re.sub(r"\D", "", inteiro) + decimais) for inteiro, decimais in achados}
