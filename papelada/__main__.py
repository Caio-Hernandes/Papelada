"""Processa arquivos pelo terminal: python -m papelada conta.pdf foto.jpg"""

import json
import sys
from pathlib import Path

from papelada.leitura import ArquivoInvalido
from papelada.processamento import processar

if len(sys.argv) < 2:
    sys.exit(__doc__)

for caminho in sys.argv[1:]:
    print(f"\n{caminho}")
    try:
        resultado = processar(Path(caminho))
    except ArquivoInvalido as erro:
        print("status: falhou\n  -", erro)
        continue
    print(json.dumps(resultado.campos, indent=2, ensure_ascii=False))
    print("status:", resultado.status)
    for motivo in resultado.motivos:
        print("  -", motivo)
