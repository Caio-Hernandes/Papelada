FROM ghcr.io/astral-sh/uv:0.13.7-python3.12-trixie-slim

WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" \
    PAPELADA_DADOS=/dados PAPELADA_HOST=0.0.0.0 HF_HOME=/modelos

# Sem administrador: se um arquivo malicioso explorar o leitor, o estrago fica no contêiner.
RUN useradd --create-home papelada && mkdir /dados /modelos && chown papelada /app /dados /modelos
USER papelada

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache

# O leitor de texto (cerca de 110 MB) já vai na imagem, para não depender de internet ao abrir.
RUN python -c "import indra_ocr; indra_ocr.load()"

COPY papelada papelada
