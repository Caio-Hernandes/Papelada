# Papelada

Lê contas, boletos, cupons e recibos com modelos de IA que rodam no próprio computador. Nenhum documento sai da máquina.

Em construção: por enquanto, só a fila e o processamento, pelo terminal.

## Como rodar

Precisa do [uv](https://docs.astral.sh/uv/) e do [Ollama](https://ollama.com).

```
ollama pull qwen3.5:4b
uv sync
uv run python -m papelada worker
```

Em outro terminal:

```
uv run python -m papelada enviar conta.pdf foto.jpg
uv run python -m papelada lista
uv run pytest
```

Os documentos e o banco ficam na pasta `dados/`, fora do git.
