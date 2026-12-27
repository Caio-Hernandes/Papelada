"""O caminho completo de um documento: ler, extrair e conferir."""

from dataclasses import dataclass, field
from pathlib import Path

from papelada.processamento.conferencia import Motivo, conferir, datas_no_texto
from papelada.processamento.extracao import TextoLongo, achar_mes_de_referencia, extrair_campos
from papelada.processamento.leitura import ler_documento
from papelada.utils.formatos import ler_data


@dataclass
class Resultado:
    texto: str
    campos: dict | None = None
    motivos: list[Motivo] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "revisar" if self.motivos else "lido"


def processar(caminho: Path) -> Resultado:
    texto = ler_documento(caminho)
    if not texto.strip():
        return Resultado(texto, motivos=[Motivo("nenhum texto encontrado no documento")])
    try:
        campos = extrair_campos(texto)
    except TextoLongo:
        return Resultado(texto, motivos=[Motivo("documento longo demais para o modelo")])
    campos["mes_referencia"] = campos["mes_referencia"] or achar_mes_de_referencia(texto)
    if campos["tipo"] == "cupom_fiscal" and _tem_vencimento(campos, texto):
        campos["tipo"] = "conta_de_consumo"
    return Resultado(texto, campos, conferir(campos, texto))


def _tem_vencimento(campos: dict, texto: str) -> bool:
    """Cupom é compra já paga e nunca vence. Conta de água comprida, com "nota fiscal" e QR code, engana o modelo."""
    vencimento = campos["vencimento"] and ler_data(campos["vencimento"])
    return "vencimento" in texto.lower() and vencimento in datas_no_texto(texto)
