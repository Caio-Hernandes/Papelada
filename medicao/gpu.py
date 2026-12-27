"""Só para a medição, que lê 40 documentos seguidos: espera a placa esfriar entre um e outro."""

import subprocess
import time

# Medido em uma GTX 1660 Super: começando cada documento em até 56 °C, o pico foi de 63 °C.
MAXIMO_PARA_COMECAR = 56


def temperatura() -> int | None:
    """Devolve None em computadores sem placa NVIDIA."""
    try:
        saida = subprocess.run(
            ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10, check=True,
        )
    except FileNotFoundError:
        return None
    return int(saida.stdout.split()[0])


def esperar_esfriar() -> None:
    avisou = False
    while True:
        try:
            atual = temperatura()
        except (subprocess.SubprocessError, ValueError, IndexError) as erro:
            # Sem conseguir ler, é mais seguro esperar do que arriscar.
            print(f"não consegui ler a temperatura da GPU, tentando de novo: {erro}", flush=True)
        else:
            if atual is None or atual <= MAXIMO_PARA_COMECAR:
                return
            if not avisou:
                print(f"GPU em {atual} °C, esperando esfriar até {MAXIMO_PARA_COMECAR} °C", flush=True)
                avisou = True
        time.sleep(2)
