from pathlib import Path

from papelada.processamento import processamento
from papelada.processamento.extracao import TextoLongo


def test_documento_sem_texto_nao_chama_o_modelo(monkeypatch):
    monkeypatch.setattr(processamento, "ler_documento", lambda _: " \n")
    monkeypatch.setattr(processamento, "extrair_campos", lambda _: 1 / 0)
    resultado = processamento.processar(Path("vazio.png"))
    assert (resultado.status, resultado.campos) == ("revisar", None)


def test_documento_longo_vai_para_revisao_com_o_texto(monkeypatch):
    def extrair(_):
        raise TextoLongo

    monkeypatch.setattr(processamento, "ler_documento", lambda _: "texto enorme")
    monkeypatch.setattr(processamento, "extrair_campos", extrair)
    resultado = processamento.processar(Path("longo.pdf"))
    assert (resultado.status, resultado.texto) == ("revisar", "texto enorme")
    assert resultado.motivos == ["documento longo demais para o modelo"]
