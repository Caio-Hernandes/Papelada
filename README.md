# Papelada

Lê contas, boletos, cupons e recibos com modelos de IA que rodam no próprio computador. Nenhum documento sai da máquina.

Você envia uma foto ou um PDF e recebe a empresa, as datas e o valor. Quando algo não bate, o documento fica marcado para conferir. No fim, dá para baixar tudo em uma planilha.

![Um cupom é enviado, um lápis rabisca os campos enquanto o modelo lê, e o valor aparece](docs/images/leitura.gif)

*Em tempo real, com o modelo já carregado em uma GTX 1660 Super.*

## Papel ou terminal

A tela tem dois visuais. No modo claro, ela parece papel: textura, botões pintados à tinta, letra de máquina de escrever, carimbo e um lápis que escreve durante a leitura. No escuro, vira um terminal antigo, com letras verdes e a tela curva. O texto continua sendo texto de verdade, e a textura e a curva começam desligadas: há um botão para elas no topo.

| Papel | Terminal |
|---|---|
| ![Lista de documentos com textura de papel e um carimbo vermelho](docs/images/papel.png) | ![A mesma lista em letras verdes, em uma tela de tubo](docs/images/terminal.png) |

## Quando o modelo erra

O documento marcado abre em uma tela de revisão, com o motivo, o texto extraído e o original lado a lado. O campo em dúvida fica sublinhado, e os candidatos ficam grifados no texto. Você confirma que está certo ou corrige.

![Um boleto marcado para conferir é aberto, e o valor é corrigido de 205,49 para 216,31](docs/images/correcao.gif)

O que o modelo tinha lido fica guardado, então a correção pode ser desfeita. Na planilha, a coluna `status` separa o que passou direto (`lido`), o que falta conferir (`revisar`) e o que uma pessoa já conferiu (`conferido`). A coluna `alterado` diz se ela mudou algum campo.

## Como funciona

1. A API recebe o arquivo, guarda em disco e o põe em uma fila no SQLite.
2. O worker, em outro processo, pega um documento por vez.
3. O [Indra OCR](https://github.com/datalab-to/indra) transforma a imagem em texto, usando só o processador. O código junta os trechos que estão na mesma altura da página, para cada rótulo ficar ao lado do seu valor.
4. O Qwen 3.5 de 4B, no Ollama, devolve os campos em JSON.
5. O código confere a resposta: empresa, datas e valores precisam estar escritos no texto, e o desconto precisa fazer sentido. Cada problema vira um motivo, com os campos em dúvida, para uma pessoa decidir. O código só corrige em dois casos: completa o mês de referência que o modelo deixou em branco, e troca "cupom" por "conta" quando o papel tem vencimento.

A fila existe porque cada documento leva alguns segundos e a placa de vídeo só dá conta de um por vez. Ela fica no próprio SQLite porque há um único worker, e um serviço como o RabbitMQ seria mais uma peça para instalar sem ganho.

## Medição

40 fotos que ficaram fora do desenvolvimento até a primeira medição: 18 boletos, 18 recibos e 4 cupons. São documentos fictícios, impressos e fotografados, de uma [base pública](https://github.com/AndreCA1/dataset_sintetico_documentos_fiscais_brasileiros). Um campo só conta como certo se for igual ao impresso, sem considerar acentos, espaços e maiúsculas.

| Campo | Acertos |
|---|---|
| Tipo do documento | 40 de 40 |
| Data de emissão | 40 de 40 |
| Vencimento | 40 de 40 |
| Empresa | 20 de 22 |
| Valor total | 35 de 40 |
| Mês de referência | 39 de 40 |
| **Total** | **214 de 222 (96%)** |

**Os 5 valores errados foram marcados para conferir.** Ao todo, 6 documentos foram marcados, e todos tinham mesmo um erro. Dos 34 que passaram como certos, 2 têm diferença em um campo: uma letra no nome da empresa ("Jardin") e o mês de um recibo, que a base não considera.

A primeira medição deu 198 de 222 (89%), com 2 valores errados passando como certos. Os erros levaram a três mudanças:
- **Mês de referência:** o modelo deixava em branco quase todo boleto, mesmo com "ref. 10/2024" no texto. Quando isso acontece, o código procura o mês.
- **Campo que não está no papel:** empresa, datas, mês e valores precisam aparecer no texto lido. Se não aparecem, o documento é marcado para conferir.
- **Total maior que o valor antes do desconto:** também é marcado, porque o modelo às vezes troca os dois. Um boleto com juros pode ser marcado mesmo estando certo.

Como as três nasceram de erros vistos nestas fotos, o resultado é otimista: em documentos novos, a nota pode ser menor.

Cada documento levou 8,1 s (mediana) e no máximo 14,0 s, em uma GTX 1660 Super com Windows 10. A medição espera a placa esfriar até 56 °C antes de cada documento, e essa espera não entra no tempo. No uso normal não há espera. O pico foi de 65 °C.

**Limites:**
- O modelo nem sempre repete a resposta: em um boleto, a empresa saiu certa na primeira medição e errada nas seguintes.
- Quando o modelo não acha o mês, o código só reconhece "ref." ou "referência" seguido de MM/AAAA.
- Os recibos ficaram fora da conta de "empresa", porque quem os emite costuma ser uma pessoa.
- Contas de água, luz e telefone funcionam, mas não foram medidas: a base não tem fotos delas.
- São só 4 cupons, pouco para concluir algo sobre eles.
- A conferência garante que o valor está escrito no papel, não que é o valor certo.
- O mesmo arquivo enviado duas vezes conta duas vezes no total.

Para repetir, baixe a base, descompacte nela o `fotos_reais.zip` do release v1.0 e rode:

```
uv run python -m medicao.medir PASTA_DA_BASE
```

## Como rodar

Só precisa do [Docker](https://docs.docker.com/get-started/get-docker/):

```
git clone https://github.com/Caio-Hernandes/Papelada
cd Papelada
docker compose up
```

A primeira vez baixa cerca de 7 GB, quase tudo o Ollama e o modelo. Quando os quatro serviços estiverem de pé, abra http://localhost:8000. Depois disso, funciona sem internet.

**Placa de vídeo:** sem mudar nada, o modelo usa só o processador. Com uma placa NVIDIA, tire o `#` da linha `gpus: all` do `compose.yaml`. Em um teste com três PDFs simples, cada um levou de 21 a 29 s em um AMD Ryzen 5 5500 e de 5 a 10 s em uma GTX 1660 Super. A primeira leitura com a placa leva mais de 2 minutos, porque o driver se prepara. Em placas AMD e em Macs, o Docker usa o processador.

Os documentos ficam em um volume do Docker, que continua lá depois de `docker compose down`. Não há login: a página só abre no próprio computador.

### Sem Docker

Para desenvolver, com [uv](https://docs.astral.sh/uv/) e [Ollama](https://ollama.com):

```
ollama pull qwen3.5:4b
uv sync
```

Em dois terminais:

```
uv run python -m papelada api
uv run python -m papelada worker
```

Os testes rodam com `uv run pytest`. Aqui os documentos ficam na pasta `dados/`, fora do git, separados dos do Docker.

## API

| Método | Rota | O que faz |
|---|---|---|
| POST | `/api/documentos` | recebe um arquivo e o põe na fila |
| GET | `/api/documentos` | lista os documentos |
| GET | `/api/documentos/{id}` | campos, motivos e texto extraído |
| GET | `/api/documentos/{id}/arquivo` | o arquivo original |
| GET | `/api/documentos/{id}/paginas/{numero}` | uma página do PDF, como imagem |
| GET | `/api/documentos.csv` | exporta os que já foram lidos, ou só alguns com `?id=3&id=7` |
| PUT | `/api/documentos/{id}/campos` | corrige os campos à mão e guarda o que o modelo tinha lido |
| PUT, DELETE | `/api/documentos/{id}/conferido` | marca como conferido por uma pessoa; o DELETE desfaz a marca e a correção |
| DELETE | `/api/documentos/{id}` | apaga o registro e o arquivo |

A documentação interativa fica em http://localhost:8000/docs.

## Créditos

- Documentos da medição, das imagens e dos GIFs: base de André Carvalho Araújo, licença [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.pt-br). A conta de luz da lista é um exemplo criado para este projeto.
- Fontes da tela: [Cascadia Mono](https://github.com/microsoft/cascadia-code) no modo escuro e [Courier Prime](https://github.com/quoteunquoteapps/CourierPrime) no claro, licença OFL.
