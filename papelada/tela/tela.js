const TIPOS = {
  conta_de_consumo: "Conta de consumo",
  boleto: "Boleto",
  cupom_fiscal: "Cupom fiscal",
  recibo: "Recibo",
  outro: "Outro documento",
};
const STATUS = {
  na_fila: "Na fila",
  processando: "Lendo",
  lido: "Lido",
  revisar: "Revisar",
  falhou: "Falhou",
};
const TEM_VENCIMENTO = ["conta_de_consumo", "boleto"];

const $ = (id) => document.getElementById(id);
let documentos = [];
let mostrado = ""; // o que está no detalhe agora, para só redesenhar quando mudar
let paradoDesde = null;

// Cria um elemento. O texto entra sempre como texto, nunca como HTML: ele vem de documentos
// que podem conter qualquer coisa.
function criar(tag, atributos = {}, ...filhos) {
  const elemento = document.createElement(tag);
  for (const [nome, valor] of Object.entries(atributos)) {
    if (nome.startsWith("on")) elemento.addEventListener(nome.slice(2), valor);
    else if (valor != null) elemento.setAttribute(nome, valor);
  }
  elemento.append(...filhos.filter((filho) => filho != null));
  return elemento;
}

const dinheiro = (centavos) =>
  (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const data = (iso) => iso.split("-").reverse().join("/");
const hora = (iso) => new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const plural = (n, um, varios) => (n === 1 ? um : varios.replace("%", n));
const estaPendente = (d) => d.status === "na_fila" || d.status === "processando";

function etiqueta(status) {
  return criar("span", { class: `status ${status}` }, STATUS[status]);
}

// --- Lista

function resumir(d) {
  if (!d.tipo) return `Enviado em ${hora(d.enviado_em)}`;
  if (TEM_VENCIMENTO.includes(d.tipo) && d.vencimento) return `${TIPOS[d.tipo]}, vence em ${data(d.vencimento)}`;
  if (d.data_emissao) return `${TIPOS[d.tipo]} de ${data(d.data_emissao)}`;
  return TIPOS[d.tipo];
}

function desenharLista(aberto) {
  const comFoco = document.activeElement?.closest("#lista a")?.getAttribute("href");
  $("lista").replaceChildren(
    ...documentos.map((d) =>
      criar("a", { href: `#${d.id}`, "aria-current": d.id === aberto ? "true" : null },
        criar("span", { class: "nome", title: d.nome }, d.nome),
        criar("span", { class: "valor" }, d.valor_total == null ? "" : dinheiro(d.valor_total)),
        criar("span", { class: "resumo" }, resumir(d)),
        etiqueta(d.status),
      ),
    ),
  );
  // Redesenhar tira o foco de quem navega pelo teclado, então ele volta para o mesmo item.
  if (comFoco) document.querySelector(`#lista a[href="${comFoco}"]`)?.focus();
}

// --- Detalhe: cada tipo de documento mostra primeiro o que interessa nele

function destaque(d) {
  if (d.valor_total == null) return null;
  const quando = TEM_VENCIMENTO.includes(d.tipo)
    ? d.vencimento && `vence em ${data(d.vencimento)}`
    : d.data_emissao && `em ${data(d.data_emissao)}`;
  return criar("div", { class: "destaque" },
    criar("p", { class: "numero" }, dinheiro(d.valor_total)),
    quando ? criar("p", { class: "data" }, quando) : null,
  );
}

function campos(d) {
  const temDesconto = d.desconto > 0;
  const linhas = [
    ["Tipo", TIPOS[d.tipo]],
    ["Empresa", d.empresa],
    ["Mês de referência", d.mes_referencia],
    ["Emissão", d.data_emissao && data(d.data_emissao)],
    ["Vencimento", d.vencimento && data(d.vencimento)],
    ["Antes do desconto", temDesconto && d.valor_bruto != null && dinheiro(d.valor_bruto)],
    ["Desconto", temDesconto && dinheiro(d.desconto)],
  ].filter(([, valor]) => valor);
  return criar("dl", {}, ...linhas.flatMap(([nome, valor]) => [criar("dt", {}, nome), criar("dd", {}, valor)]));
}

function texto(d) {
  if (!d.texto) return null;
  const copiar = criar("button", { class: "botao", type: "button", onclick: async () => {
    await navigator.clipboard.writeText(d.texto);
    copiar.textContent = "Copiado";
    setTimeout(() => (copiar.textContent = "Copiar texto"), 2000);
  } }, "Copiar texto");
  const conteudo = [criar("pre", { tabindex: "0", "aria-label": "Texto lido" }, d.texto), copiar];
  // Em "outro" não há campos que resumam o documento, então o texto é o resultado.
  if (d.tipo === "outro" || !d.tipo) {
    return criar("section", { class: "texto" }, criar("h3", {}, "Texto lido"), ...conteudo);
  }
  return criar("details", { class: "texto" }, criar("summary", {}, "Ver texto lido"), ...conteudo);
}

function andamento(d) {
  if (d.status === "processando") return criar("p", {}, "Lendo o documento. Costuma levar alguns segundos.");
  if (d.status !== "na_fila") return null;
  const naFrente = documentos.filter((o) => estaPendente(o) && o.id < d.id).length;
  return criar("p", {}, naFrente
    ? plural(naFrente, "Há 1 documento na frente deste.", "Há % documentos na frente deste.")
    : "É o próximo da fila.");
}

function motivos(d) {
  if (!d.motivos.length || estaPendente(d)) return null;
  const titulo = d.status === "falhou" ? "Não consegui ler este documento" : "Confira com o original antes de usar";
  return criar("section", { class: `motivos ${d.status}` },
    criar("strong", {}, titulo),
    criar("ul", {}, ...d.motivos.map((motivo) => criar("li", {}, motivo))),
  );
}

function original(d) {
  const endereco = `/api/documentos/${d.id}/arquivo`;
  return criar("div", { class: "original" }, d.nome.toLowerCase().endsWith(".pdf")
    ? criar("iframe", { src: `${endereco}#navpanes=0&view=FitH`, title: `Arquivo original: ${d.nome}` })
    : criar("a", { href: endereco, target: "_blank", title: "Abrir em tamanho real" },
        criar("img", { src: endereco, alt: `Arquivo original: ${d.nome}` })));
}

function ficha(d) {
  return criar("section", { class: "ficha" },
    criar("a", { class: "voltar", href: "#" }, "Voltar para a lista"),
    criar("div", { class: "titulo" }, criar("h2", {}, d.nome), etiqueta(d.status)),
    andamento(d),
    motivos(d),
    d.tipo ? destaque(d) : null,
    d.tipo ? campos(d) : null,
    texto(d),
    criar("div", { class: "acoes" },
      criar("span", {}, `Enviado em ${hora(d.enviado_em)}`),
      criar("button", { class: "botao", type: "button", onclick: () => confirmarExclusao(d), disabled: d.status === "processando" ? "" : null }, "Excluir"),
    ),
  );
}

async function desenharDetalhe(id) {
  const naLista = documentos.find((d) => d.id === id);
  document.body.classList.toggle("aberto", Boolean(naLista));
  // Na fila, o texto depende também de quantos estão na frente.
  const versao = naLista ? JSON.stringify([naLista, naLista.status === "na_fila" && documentos.filter(estaPendente).length]) : "";
  if (versao === mostrado) return;
  const mesmoDocumento = $("detalhe").dataset.id === String(id);
  mostrado = versao;
  if (!naLista) {
    $("detalhe").replaceChildren();
    delete $("detalhe").dataset.id;
    return;
  }
  const d = await pedir(`/api/documentos/${id}`);
  if (abertoAgora() !== id) return; // a pessoa já abriu outro enquanto este carregava
  // O original fica no lugar quando só o status muda, para o PDF não recarregar.
  if (mesmoDocumento) $("detalhe").firstElementChild.replaceWith(ficha(d));
  else $("detalhe").replaceChildren(ficha(d), original(d));
  $("detalhe").dataset.id = id;
}

// --- Conversa com a API

class ErroDaApi extends Error {}

async function pedir(endereco, opcoes) {
  const resposta = await fetch(endereco, opcoes);
  if (!resposta.ok) {
    const corpo = await resposta.json().catch(() => ({}));
    throw new ErroDaApi(typeof corpo.detail === "string" ? corpo.detail : `Erro ${resposta.status}`);
  }
  return resposta.status === 204 ? null : resposta.json();
}

const abertoAgora = () => Number(location.hash.slice(1)) || null;

async function atualizar() {
  documentos = await pedir("/api/documentos");
  const aberto = abertoAgora();
  $("vazio").hidden = documentos.length > 0;
  $("lista").hidden = documentos.length === 0;
  $("csv").hidden = !documentos.some((d) => d.status === "lido" || d.status === "revisar");
  desenharLista(aberto);
  avisarSeParado();
  await desenharDetalhe(aberto);
}

// O worker é outro programa. Se ele estiver fechado, a fila não anda e ninguém fica sabendo.
function avisarSeParado() {
  const andando = !documentos.some((d) => d.status === "na_fila") || documentos.some((d) => d.status === "processando");
  paradoDesde = andando ? null : (paradoDesde ?? Date.now());
  const parado = paradoDesde && Date.now() - paradoDesde > 60_000;
  const aviso = $("avisos").querySelector(".parado");
  if (parado && !aviso) $("avisos").prepend(criar("p", { class: "parado" }, "A fila está parada. Confira se o worker e o Ollama estão abertos."));
  if (!parado) aviso?.remove();
}

function avisar(mensagem) {
  const aviso = criar("p", {}, mensagem, criar("button", { type: "button", onclick: () => aviso.remove() }, "Fechar"));
  $("avisos").append(aviso);
}

async function enviar(arquivos) {
  for (const arquivo of arquivos) {
    const corpo = new FormData();
    corpo.append("arquivo", arquivo);
    try {
      const novo = await pedir("/api/documentos", { method: "POST", body: corpo });
      if (arquivos.length === 1) location.hash = novo.id;
    } catch (erro) {
      avisar(`${arquivo.name}: ${erro instanceof ErroDaApi ? erro.message : "não consegui enviar"}`);
    }
    await atualizar().catch(() => {});
  }
}

// Cada abertura troca a ação do botão, então só o documento mostrado na janela pode ser excluído.
function confirmarExclusao(d) {
  $("confirmar-nome").textContent = d.nome;
  $("confirmar-sim").onclick = () => excluir(d);
  $("confirmar").showModal();
}

async function excluir(d) {
  try {
    await pedir(`/api/documentos/${d.id}`, { method: "DELETE" });
    location.hash = "";
  } catch (erro) {
    avisar(`${d.nome}: ${erro instanceof ErroDaApi ? erro.message : "não consegui excluir"}`);
  }
  await atualizar().catch(() => {});
}

// --- Eventos

$("arquivos").addEventListener("change", async (evento) => {
  const arquivos = [...evento.target.files];
  evento.target.value = ""; // permite enviar o mesmo arquivo de novo
  await enviar(arquivos);
});

const temArquivo = (evento) => evento.dataTransfer?.types.includes("Files");
addEventListener("dragover", (evento) => {
  if (!temArquivo(evento)) return;
  evento.preventDefault();
  $("soltar").hidden = false;
});
addEventListener("dragleave", (evento) => {
  if (!evento.relatedTarget) $("soltar").hidden = true;
});
addEventListener("drop", (evento) => {
  if (!temArquivo(evento)) return;
  evento.preventDefault();
  $("soltar").hidden = true;
  enviar([...evento.dataTransfer.files]);
});

addEventListener("hashchange", async () => {
  await atualizar().catch(() => {});
  if (abertoAgora()) {
    $("detalhe").focus({ preventScroll: true });
    scrollTo(0, 0);
  }
});

// Pergunta à API de tempos em tempos: mais rápido quando há algo sendo lido.
async function acompanhar() {
  let semApi = false;
  try {
    if (!document.hidden) await atualizar();
  } catch {
    semApi = true;
  }
  const aviso = $("avisos").querySelector(".sem-api");
  if (semApi && !aviso) $("avisos").prepend(criar("p", { class: "sem-api" }, "Perdi a conexão com o Papelada. Confira se a API está aberta."));
  if (!semApi) aviso?.remove();
  setTimeout(acompanhar, documentos.some(estaPendente) ? 1500 : 5000);
}
acompanhar();
