# Papelada

Lê contas, boletos, cupons e recibos com modelos de IA que rodam no próprio computador. Nenhum documento sai da máquina.

Em construção: falta a medição final.

## Como rodar

Precisa do [uv](https://docs.astral.sh/uv/) e do [Ollama](https://ollama.com).

```
ollama pull qwen3.5:4b
uv sync
```

Em dois terminais:

```
uv run python -m papelada api
uv run python -m papelada worker
```

Abra http://localhost:8000 e envie os documentos. A API também pode ser testada em http://localhost:8000/docs. Os testes rodam com `uv run pytest`.

Os documentos e o banco ficam na pasta `dados/`, fora do git.

## API

| Método | Rota | O que faz |
|---|---|---|
| POST | `/api/documentos` | recebe um arquivo e o põe na fila |
| GET | `/api/documentos` | lista os documentos |
| GET | `/api/documentos/{id}` | campos, motivos e texto lido |
| GET | `/api/documentos/{id}/arquivo` | o arquivo original |
| GET | `/api/documentos.csv` | exporta os que já foram lidos |
| DELETE | `/api/documentos/{id}` | apaga o registro e o arquivo |
