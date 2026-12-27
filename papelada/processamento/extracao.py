"""Pergunta ao modelo local (Ollama) quais são os campos do documento."""

import json
import os
import re
import socket
import urllib.error
import urllib.request

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434") + "/api/chat"
MODELO = "qwen3.5:4b"
LIMITE_DE_TOKENS = 4096

PERGUNTA = """Extraia os dados do documento abaixo. O texto veio de um OCR e pode ter erros de leitura.

Tipos:
- conta_de_consumo: cobrança mensal de água, luz, gás, internet ou telefone, com vencimento, mesmo que o papel diga "nota fiscal".
- cupom_fiscal: compra já paga em loja, mercado ou restaurante, com lista de produtos e sem vencimento. Inclui DANFE NFC-e.
- boleto: cobrança bancária com beneficiário, pagador e linha digitável.
- recibo: declaração de que um valor foi recebido, com o título RECIBO.
- outro: qualquer outro texto.

Campos:
- empresa: quem emitiu o documento. No boleto, é o beneficiário. Nunca é o banco, o cliente ou a agência reguladora.
- mes_referencia: só se o texto disser o mês de referência ("mês de referência" ou "ref."), no formato MM/AAAA. Não deduza a partir de outra data.
- data_emissao: a data do documento, no formato DD/MM/AAAA.
- vencimento: no formato DD/MM/AAAA. Cupom fiscal e recibo não têm.
- valor_bruto: o valor total antes do desconto.
- desconto: o valor do desconto. Se não houver desconto, use null.
- valor_total: o valor a pagar ou recebido. Se houver mais de um, use o final, depois dos descontos. Contas, cupons, boletos e recibos sempre têm um valor. Escreva como número, com ponto nos centavos: 1.234,56 vira 1234.56.

O OCR pode separar o nome do campo e o valor em linhas diferentes: procure o valor nas linhas próximas.
Use null só quando o texto realmente não tiver o campo.

Documento:
"""

TIPOS = ["conta_de_consumo", "cupom_fiscal", "boleto", "recibo", "outro"]

_TEXTO = {"type": ["string", "null"]}
# Se só texto fosse aceito nos valores, o modelo desistiria de escrever o número e responderia null.
_NUMERO = {"type": ["number", "null"]}

_CAMPOS = {
    "tipo": {"enum": TIPOS},
    "empresa": _TEXTO,
    "mes_referencia": _TEXTO,
    "data_emissao": _TEXTO,
    "vencimento": _TEXTO,
    "valor_bruto": _NUMERO,
    "desconto": _NUMERO,
    "valor_total": _NUMERO,
}
FORMATO = {"type": "object", "properties": _CAMPOS, "required": list(_CAMPOS)}


class TextoLongo(Exception):
    """O texto não cabe no limite do modelo."""


class ModeloIndisponivel(Exception):
    """O Ollama está fora do ar ou sem o modelo. Não é culpa do documento."""


def extrair_campos(texto: str) -> dict:
    pedido = {
        "model": MODELO,
        "messages": [{"role": "user", "content": PERGUNTA + texto}],
        "format": FORMATO,
        "think": False,
        "stream": False,
        # Sem isto, um texto longo poderia ser cortado sem aviso e o total sumiria do final.
        "truncate": False,
        "options": {"temperature": 0, "num_ctx": LIMITE_DE_TOKENS},
    }
    requisicao = urllib.request.Request(
        URL, data=json.dumps(pedido).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        # Folga para a primeira leitura, que carrega o modelo, e para computadores sem placa de vídeo.
        with urllib.request.urlopen(requisicao, timeout=600) as resposta:
            corpo = json.load(resposta)
    except urllib.error.HTTPError as erro:
        mensagem = erro.read().decode(errors="replace")
        if erro.code == 400 and "context" in mensagem:
            raise TextoLongo from erro
        if erro.code == 404:
            raise ModeloIndisponivel(f"Falta o modelo. Rode: ollama pull {MODELO}") from erro
        raise RuntimeError(f"Ollama respondeu {erro.code}: {mensagem}") from erro
    except urllib.error.URLError as erro:
        # No Docker, um contêiner parado some da rede e o erro é de nome não encontrado.
        if isinstance(erro.reason, (ConnectionRefusedError, socket.gaierror)):
            raise ModeloIndisponivel("O Ollama não está aberto. Abra o Ollama para continuar.") from erro
        raise

    if corpo["done_reason"] == "length":
        raise TextoLongo
    return json.loads(corpo["message"]["content"])


def achar_mes_de_referencia(texto: str) -> str | None:
    """Procura "ref. 05/2026" ou "mês de referência: 05/2026", que o modelo costuma deixar passar."""
    achados = set(re.findall(r"\bref(?:er[eê]ncia)?\b[.:\s]*((?:0[1-9]|1[0-2])/20\d\d)(?!\d)", texto, re.IGNORECASE))
    # Com dois meses diferentes não há como saber qual vale, então fica em branco.
    return achados.pop() if len(achados) == 1 else None
