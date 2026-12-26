"""Transforma um arquivo em texto: o Indra lê os trechos e aqui eles voltam a ser linhas."""

from functools import cache
from pathlib import Path
from statistics import median

import indra_ocr
from indra_ocr.pipeline import InputError


class ArquivoInvalido(Exception):
    """O arquivo não é um PDF nem uma imagem que dê para abrir."""


@cache
def _indra():
    # Carregar leva mais de um segundo, então o modelo fica na memória entre um documento e outro.
    return indra_ocr.load()


def ler_documento(caminho: Path) -> str:
    try:
        paginas = [pagina.lines for _, pagina in _indra().convert(caminho)]
    except InputError as erro:
        raise ArquivoInvalido(str(erro)) from erro
    return "\n\n".join(montar_linhas(trechos) for trechos in paginas if trechos)


def montar_linhas(trechos) -> str:
    """Junta os trechos que estão na mesma altura da página, como rótulo e valor.

    Cada trecho tem `text` e `box` (esquerda, topo, direita, base).
    """
    if not trechos:
        return ""
    medidas = _medir_inclinacoes(trechos)
    centro = (min(t.box[0] for t in trechos) + max(t.box[2] for t in trechos)) / 2

    posicionados = []
    for trecho in trechos:
        esquerda, topo, direita, base = trecho.box
        meio = (topo + base) / 2
        # A inclinação muda do topo ao rodapé da foto, então valem as medidas mais próximas.
        proximas = sorted(medidas, key=lambda m: abs(m[0] - meio))[:9]
        inclinacao = median(m[1] for m in proximas) if proximas else 0
        altura_corrigida = meio - inclinacao * ((esquerda + direita) / 2 - centro)
        posicionados.append((altura_corrigida, esquerda, direita, base - topo, trecho.text))

    linhas = []
    for atual in sorted(posicionados):
        if linhas and _mesma_linha(atual, linhas[-1]):
            linhas[-1].append(atual)
        else:
            linhas.append([atual])
    return "\n".join(" | ".join(t[4] for t in sorted(linha, key=lambda t: t[1])) for linha in linhas)


def _mesma_linha(atual, linha) -> bool:
    altura, esquerda, direita, tamanho, _ = atual
    anterior = linha[-1]
    if altura - anterior[0] >= min(tamanho, anterior[3]) / 2:
        return False
    # Trechos na mesma faixa horizontal estão um embaixo do outro, como as linhas de um parágrafo.
    # A folga existe porque as caixas de trechos vizinhos às vezes se encostam.
    return all(min(direita, t[2]) - max(esquerda, t[1]) < tamanho / 2 for t in linha)


def _medir_inclinacoes(trechos) -> list[tuple[float, float]]:
    """Mede a inclinação entre cada trecho e o vizinho da direita: (altura na página, inclinação).

    O Indra informa uma inclinação só para a página inteira, e em algumas fotos ela vem errada.
    Entre vizinhos próximos o desnível é menor que uma linha, então não há como confundir as linhas.
    """
    medidas = []
    for a in trechos:
        a_esquerda, a_topo, a_direita, a_base = a.box
        altura = a_base - a_topo
        vizinhos = []
        for b in trechos:
            b_esquerda, b_topo, b_direita, b_base = b.box
            distancia = b_esquerda - a_direita
            desnivel = (b_topo + b_base - a_topo - a_base) / 2
            if 0 < distancia < 10 * altura and abs(desnivel) < altura / 2:
                entre_centros = (b_esquerda + b_direita - a_esquerda - a_direita) / 2
                vizinhos.append((distancia, desnivel / entre_centros))
        if vizinhos:
            medidas.append(((a_topo + a_base) / 2, min(vizinhos)[1]))
    return medidas
