import socket
from urllib.error import URLError

import pytest

from papelada.processamento import extracao


@pytest.mark.parametrize("motivo", [ConnectionRefusedError(), socket.gaierror()])
def test_ollama_fora_do_ar_nao_e_culpa_do_documento(monkeypatch, motivo):
    def abrir(*_, **__):
        raise URLError(motivo)

    monkeypatch.setattr(extracao.urllib.request, "urlopen", abrir)
    with pytest.raises(extracao.ModeloIndisponivel):
        extracao.extrair_campos("texto")
