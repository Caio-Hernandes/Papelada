"""O caminho completo de um documento: ler, extrair e conferir."""

from dataclasses import dataclass, field
from pathlib import Path

from papelada.processamento.conferencia import conferir
from papelada.processamento.extracao import TextoLongo, extrair_campos
from papelada.processamento.leitura import ler_documento


@dataclass
class Resultado:
    texto: str
    campos: dict | None = None
    motivos: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "revisar" if self.motivos else "lido"


def processar(caminho: Path) -> Resultado:
    texto = ler_documento(caminho)
    if not texto.strip():
        return Resultado(texto, motivos=["nenhum texto encontrado no documento"])
    try:
        campos = extrair_campos(texto)
    except TextoLongo:
        return Resultado(texto, motivos=["documento longo demais para o modelo"])
    return Resultado(texto, campos, conferir(campos, texto))
