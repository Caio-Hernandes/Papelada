# Papelada

Lê contas, boletos, cupons e recibos com modelos de IA que rodam no próprio computador. Nenhum documento sai da máquina.

Você envia uma foto ou um PDF e recebe a empresa, as datas e o valor. Quando algo não bate, o documento fica marcado para conferir. No fim, dá para baixar tudo em uma planilha.

![Lista de documentos com o total e um boleto marcado para conferir](docs/images/documentos.png)

![Um cupom fiscal com os campos lidos ao lado da foto original](docs/images/documento.png)

## Como funciona

1. A API recebe o arquivo, guarda em disco e o põe em uma fila no SQLite.
2. O worker, em outro processo, pega um documento por vez.
3. O [Indra OCR](https://github.com/datalab-to/indra) transforma a imagem em texto, usando só o processador. O código junta os trechos que estão na mesma altura da página, para cada rótulo ficar ao lado do seu valor.
4. O Qwen 3.5 de 4B, no Ollama, devolve os campos em JSON.
5. O código confere a resposta: o valor precisa estar escrito no texto, as datas precisam existir e o desconto precisa fazer sentido. Ele aponta o problema, mas nunca corrige sozinho.

A fila existe porque cada documento leva alguns segundos e a placa de vídeo só dá conta de um por vez. Ela fica no próprio SQLite porque há um único worker, e um serviço como o RabbitMQ seria mais uma peça para instalar sem ganho.

## Medição

40 fotos que não foram usadas no desenvolvimento: 18 boletos, 18 recibos e 4 cupons. São documentos fictícios, impressos e fotografados, de uma [base pública](https://github.com/AndreCA1/dataset_sintetico_documentos_fiscais_brasileiros). Um campo só conta como certo se for igual ao impresso, sem considerar acentos, espaços e maiúsculas.

| Campo | Acertos |
|---|---|
| Tipo do documento | 40 de 40 |
| Data de emissão | 40 de 40 |
| Vencimento | 40 de 40 |
| Empresa | 20 de 22 |
| Valor total | 35 de 40 |
| Mês de referência | 21 de 40 |
| **Total** | **196 de 222 (88%)** |

Dos 5 valores errados, 4 foram marcados para conferir e 1 passou como certo. Na primeira medição eram 3 e 2: em dois boletos, o modelo trocou o total pelo valor antes do desconto. Criei uma conferência para essa troca, e ela pegou um deles. No outro, o modelo também não informou o desconto, e a regra depende dele. Como a conferência nasceu de um erro visto nestas mesmas fotos, este resultado não prova que ela funciona em outras.

Cada documento levou 8,0 s (mediana) e no máximo 9,9 s, em uma GTX 1660 Super com Windows 10. O worker espera a placa esfriar até 56 °C antes de cada documento, e essa espera não entra no tempo. O pico foi de 65 °C.

**Limites:**
- O resultado varia um pouco: a primeira medição deu 198 de 222. A diferença veio de um só boleto, em que o modelo respondeu dois campos de outro jeito.
- O mês de referência falhou nos 18 boletos.
- Os recibos ficaram fora da conta de "empresa", porque quem os emite costuma ser uma pessoa.
- Contas de água, luz e telefone funcionam, mas não foram medidas: a base não tem fotos delas.
- São só 4 cupons, pouco para concluir algo sobre eles.

Para repetir, baixe a base, descompacte nela o `fotos_reais.zip` do release v1.0 e rode:

```
uv run python -m medicao.medir PASTA_DA_BASE
```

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

Abra http://localhost:8000 e envie os documentos. Os testes rodam com `uv run pytest`.

Os documentos e o banco ficam na pasta `dados/`, fora do git. Não há login: a API foi feita para uso no próprio computador.

## API

| Método | Rota | O que faz |
|---|---|---|
| POST | `/api/documentos` | recebe um arquivo e o põe na fila |
| GET | `/api/documentos` | lista os documentos |
| GET | `/api/documentos/{id}` | campos, motivos e texto lido |
| GET | `/api/documentos/{id}/arquivo` | o arquivo original |
| GET | `/api/documentos.csv` | exporta os que já foram lidos, ou só alguns com `?id=3&id=7` |
| DELETE | `/api/documentos/{id}` | apaga o registro e o arquivo |

A documentação interativa fica em http://localhost:8000/docs.

## Créditos

- Documentos da medição e das imagens: base de André Carvalho Araújo, licença [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.pt-br). A conta de luz da lista é um exemplo criado para este projeto.
- Fontes da tela: [Cascadia Mono](https://github.com/microsoft/cascadia-code) no modo escuro e [Courier Prime](https://github.com/quoteunquoteapps/CourierPrime) no claro, licença OFL.
