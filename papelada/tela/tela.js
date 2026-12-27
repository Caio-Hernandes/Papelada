import { iniciarCalendario, periodo } from "./calendario.js";

const TIPOS = {
  conta_de_consumo: "Conta de consumo",
  boleto: "Boleto",
  cupom_fiscal: "Cupom fiscal",
  recibo: "Recibo",
  outro: "Outro documento",
};
const TEM_VENCIMENTO = ["conta_de_consumo", "boleto"];

const $ = (id) => document.getElementById(id);
let documentos = [];
let desenhado = { lista: "", recentes: "[]", documento: "" }; // para só redesenhar o que mudou
const recentes = new Set(); // enviados há pouco, cujo resultado a pessoa ainda não abriu
const marcados = new Set(); // selecionados na lista para baixar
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

const dinheiro = (centavos) => (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const data = (iso) => iso.split("-").reverse().join("/");
const hora = (iso) => new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const plural = (n, um, varios) => (n === 1 ? um : varios.replace("%", n));
const estaPendente = (d) => d.status === "na_fila" || d.status === "processando";
const estaPronto = (d) => d.status === "lido" || d.status === "revisar";
const planilha = (ids) => `/api/documentos.csv?${ids.map((id) => `id=${id}`).join("&")}`;
const contar = (status) => documentos.filter((d) => d.status === status).length;

function quando(d) {
  if (TEM_VENCIMENTO.includes(d.tipo) && d.vencimento) return `vence em ${data(d.vencimento)}`;
  return d.data_emissao ? data(d.data_emissao) : "";
}

// --- Meus documentos

// Cada linha diz o que é o documento e, à direita, o valor e o que fazer com ele.
function linha(d) {
  const [valor, situacao] = {
    na_fila: ["", "Na fila"],
    processando: ["", "Lendo"],
    falhou: ["", "Não consegui ler"],
    revisar: [d.valor_total == null ? "" : dinheiro(d.valor_total), "Precisa conferir"],
    lido: [d.valor_total == null ? "" : dinheiro(d.valor_total), quando(d)],
  }[d.status];
  // Só dá para baixar o que já foi lido, então os outros não têm caixa.
  const caixa = estaPronto(d) && criar("label", { class: "marcar" },
    criar("input", { type: "checkbox", value: d.id, checked: marcados.has(d.id) ? "" : null, "aria-label": `Selecionar ${d.empresa ?? d.nome}` }));
  return criar("li", { class: d.status }, caixa || null, criar("a", { href: `#${d.id}` },
    criar("b", {}, d.empresa ?? d.nome),
    criar("b", { class: "direita" }, valor),
    criar("span", {}, d.tipo ? TIPOS[d.tipo] : `Enviado em ${hora(d.enviado_em)}`),
    criar("span", { class: "direita" }, situacao),
  ));
}

// A data que aparece na linha: o vencimento ou, se não houver, a emissão.
const diaDo = (d) => (TEM_VENCIMENTO.includes(d.tipo) && d.vencimento) || d.data_emissao;

function filtrados() {
  const situacao = $("situacao").value; // vazio quando é "Todos"
  return documentos.filter((d) =>
    (!situacao || d.status === situacao) &&
    (!periodo.de || (diaDo(d) >= periodo.de && diaDo(d) <= periodo.ate)));
}

function desenharLista() {
  const visiveis = filtrados();
  const versao = JSON.stringify(visiveis);
  $("ver-documentos").hidden = !documentos.length || location.hash === "#documentos";
  $("ver-documentos").textContent = `Documentos (${documentos.length})`;
  $("nada").hidden = visiveis.length > 0;
  if (versao !== desenhado.lista) {
    desenhado.lista = versao;
    const foco = document.activeElement?.closest("#lista a, #lista input");
    const comFoco = foco && (foco.matches("a") ? `#lista a[href="${foco.getAttribute("href")}"]` : `#lista input[value="${foco.value}"]`);
    $("lista").replaceChildren(...visiveis.map(linha));
    // Redesenhar tira o foco de quem navega pelo teclado, então ele volta para o mesmo lugar.
    if (comFoco) document.querySelector(comFoco)?.focus();
  }
  desenharSelecao(visiveis.filter(estaPronto));
}

// Baixa os selecionados. Sem nenhum selecionado, baixa todos os que estão à vista.
function desenharSelecao(prontos) {
  const escolhidos = prontos.filter((d) => marcados.has(d.id));
  const baixar = escolhidos.length ? escolhidos : prontos;
  $("csv").hidden = !baixar.length;
  $("csv").textContent = `Baixar planilha (${baixar.length})`;
  $("csv").href = planilha(baixar.map((d) => d.id));
  desenharTotal(baixar, escolhidos.length > 0);
  $("marcar-todos").disabled = !prontos.length;
  $("marcar-todos").checked = prontos.length > 0 && escolhidos.length === prontos.length;
  $("marcar-todos").indeterminate = escolhidos.length > 0 && escolhidos.length < prontos.length;
}

// Soma os mesmos documentos que o botão baixaria. Quem não tem valor fica fora da conta.
function desenharTotal(lista, soSelecionados) {
  const comValor = lista.filter((d) => d.valor_total != null);
  const conferir = comValor.filter((d) => d.status === "revisar").length;
  $("total").hidden = !comValor.length;
  $("total-nome").textContent = (soSelecionados
    ? plural(comValor.length, "1 selecionado com valor", "% selecionados com valor")
    : plural(comValor.length, "1 documento com valor", "% documentos com valor"))
    + (conferir ? `, ${conferir} a conferir` : "");
  $("total-valor").textContent = dinheiro(comValor.reduce((soma, d) => soma + d.valor_total, 0));
}

// --- Enviar: quem volta para cá durante a leitura precisa ver que o documento continua lá

function recente(d) {
  if (estaPendente(d)) {
    return criar("a", { href: `#${d.id}` },
      criar("div", {}, criar("b", {}, d.status === "processando" ? "Lendo o documento" : "Na fila"), criar("small", {}, d.nome)),
      criar("div", { class: "barra" }));
  }
  const resumo = [d.empresa ?? d.nome, d.valor_total == null ? null : dinheiro(d.valor_total)].filter(Boolean).join(", ");
  const titulo = { lido: "Pronto", revisar: "Pronto, mas precisa conferir", falhou: "Não consegui ler" }[d.status];
  return criar("a", { href: `#${d.id}` },
    criar("div", {}, criar("b", {}, titulo), criar("small", {}, resumo)),
    criar("span", { class: "ver" }, "Ver"));
}

function desenharRecentes() {
  for (const d of documentos) {
    if (estaPendente(d)) recentes.add(d.id);
    else if (d.id === abertoAgora()) recentes.delete(d.id); // o resultado já foi visto
  }
  const lista = documentos.filter((d) => recentes.has(d.id));
  const versao = JSON.stringify(lista);
  if (versao === desenhado.recentes) return;
  desenhado.recentes = versao;
  const extras = lista.length - 3;
  $("recentes").replaceChildren(...lista.slice(0, 3).map(recente),
    ...(extras > 0 ? [criar("a", { href: "#documentos" }, plural(extras, "Mais 1 documento", "Mais % documentos"), criar("span", { class: "ver" }, "Ver todos"))] : []));
}

// --- Um documento

function campos(d) {
  const temDesconto = d.desconto > 0;
  const linhas = [
    ["Valor", d.valor_total != null && dinheiro(d.valor_total), "valor"],
    ["Vencimento", d.vencimento && data(d.vencimento)],
    ["Emissão", d.data_emissao && data(d.data_emissao)],
    ["Mês de referência", d.mes_referencia],
    ["Antes do desconto", temDesconto && d.valor_bruto != null && dinheiro(d.valor_bruto)],
    ["Desconto", temDesconto && dinheiro(d.desconto)],
  ].filter(([, valor]) => valor);
  if (!linhas.length) return null;
  return criar("dl", {}, ...linhas.map(([nome, valor, classe]) =>
    criar("div", {}, criar("dt", {}, nome), criar("dd", { class: classe }, valor))));
}

function texto(d) {
  if (!d.texto) return null;
  const copiar = criar("button", { class: "discreto copiar", type: "button", onclick: async () => {
    await navigator.clipboard.writeText(d.texto);
    copiar.textContent = "Copiado";
    setTimeout(() => (copiar.textContent = "Copiar"), 2000);
  } }, "Copiar");
  const conteudo = [copiar, criar("pre", { tabindex: "0", "aria-label": "Texto lido" }, d.texto)];
  // Em "outro" não há campos que resumam o documento, então o texto é o resultado.
  if (d.tipo === "outro" || !d.tipo) return criar("section", { class: "texto" }, criar("h2", {}, "Texto lido"), ...conteudo);
  return criar("details", { class: "texto" }, criar("summary", {}, "Ver texto lido"), ...conteudo);
}

function lendo(d) {
  const naFrente = documentos.filter((o) => estaPendente(o) && o.id < d.id).length;
  const espera = d.status === "na_fila" && naFrente > 0;
  return criar("section", { class: `ficha ${espera ? "espera" : "lendo"}` },
    criar("div", {},
      criar("h1", {}, espera ? "Na fila" : "Lendo o documento"),
      criar("p", {}, d.nome),
    ),
    // Os campos já ficam no lugar em que os valores vão aparecer.
    criar("dl", { "aria-hidden": "true" }, ...[["Valor", "valor"], ["Vencimento"], ["Emissão"]].map(([nome, classe]) =>
      criar("div", {}, criar("dt", {}, nome), criar("dd", { class: classe }, criar("i", { class: "vazio" }))))),
    criar("p", {}, espera
      ? plural(naFrente, "Há 1 documento na frente. O resultado aparece aqui.", "Há % documentos na frente. O resultado aparece aqui.")
      : "Leva alguns segundos. O resultado aparece aqui."),
    criar("div", { class: "acoes" }, criar("a", { class: "botao", href: "#" }, "Enviar outro")),
  );
}

function motivos(d) {
  if (!d.motivos.length || estaPendente(d)) return null;
  return criar("section", { class: "motivos" },
    criar("strong", {}, d.status === "falhou" ? "Não consegui ler este documento" : "Confira com o original antes de usar"),
    criar("ul", {}, ...d.motivos.map((motivo) => criar("li", {}, motivo))),
  );
}

function original(d) {
  const endereco = `/api/documentos/${d.id}/arquivo`;
  return criar("div", { class: `original ${d.paginas > 1 ? "paginas" : ""}`, "data-id": d.id, style: d.proporcao ? `--proporcao: ${d.proporcao}` : null }, d.nome.toLowerCase().endsWith(".pdf")
    ? criar("iframe", { src: `${endereco}#toolbar=0&navpanes=0&view=FitH`, title: `Arquivo original: ${d.nome}` })
    : criar("a", { href: endereco, target: "_blank", title: "Abrir em tamanho real" },
        criar("img", { src: endereco, alt: `Arquivo original: ${d.nome}` })));
}

function ficha(d) {
  return criar("section", { class: `ficha ${d.status}` },
    criar("div", {},
      criar("h1", {}, d.empresa ?? d.nome),
      d.tipo ? criar("p", {}, TIPOS[d.tipo]) : null,
      d.paginas > 1 ? criar("p", {}, criar("a", { href: `/api/documentos/${d.id}/arquivo`, target: "_blank" }, `Abrir as ${d.paginas} páginas`)) : null,
    ),
    motivos(d),
    d.tipo ? campos(d) : null,
    texto(d),
    criar("div", { class: "acoes" },
      criar("a", { class: "botao principal", href: "#" }, "Enviar outro"),
      estaPronto(d) ? criar("a", { class: "botao", href: planilha([d.id]), download: "" }, "Baixar planilha") : null,
      criar("button", { class: "discreto", type: "button", onclick: () => confirmarExclusao(d) }, "Excluir"),
    ),
  );
}

async function desenharDocumento(id) {
  const naLista = documentos.find((d) => d.id === id);
  // Na fila, o texto depende também de quantos estão na frente.
  const versao = JSON.stringify([naLista, naLista && estaPendente(naLista) && documentos.filter(estaPendente).length]);
  if (versao === desenhado.documento) return;
  const d = naLista && (await pedir(`/api/documentos/${id}`));
  if (abertoAgora() !== id) return; // a pessoa já abriu outro enquanto este carregava
  desenhado.documento = versao;
  if (!d) $("documento").replaceChildren(criar("section", { class: "sumiu" }, criar("h1", {}, "Este documento não existe mais")));
  else {
    const lado = estaPendente(d) ? lendo(d) : ficha(d);
    // Quando a leitura termina, só os dados mudam: o original já está na tela.
    const mesmo = $("documento").querySelector(`.original[data-id="${id}"]`);
    if (mesmo) mesmo.previousElementSibling.replaceWith(lado);
    else $("documento").replaceChildren(lado, original(d));
  }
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

// Três páginas: enviar (sem nada no endereço), #documentos e #12, o documento 12.
function mostrarPagina() {
  const pagina = abertoAgora() ? "documento" : location.hash === "#documentos" ? "documentos" : "enviar";
  for (const nome of ["enviar", "documento", "documentos"]) $(nome).hidden = nome !== pagina;
  // Na lista, o botão "Documentos" não levaria a lugar nenhum: o lugar dele é do próximo passo.
  $("enviar-outro").hidden = pagina !== "documentos";
  $("ver-documentos").hidden = pagina === "documentos" || !documentos.length;
}

async function atualizar() {
  mostrarPagina();
  documentos = await pedir("/api/documentos");
  desenharLista();
  desenharRecentes();
  avisarSeParado();
  if (abertoAgora()) await desenharDocumento(abertoAgora());
}

// O worker é outro programa. Se ele estiver fechado, a fila não anda e ninguém fica sabendo.
function avisarSeParado() {
  paradoDesde = !contar("na_fila") || contar("processando") ? null : (paradoDesde ?? Date.now());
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
  const enviados = [];
  for (const arquivo of arquivos) {
    const corpo = new FormData();
    corpo.append("arquivo", arquivo);
    try {
      enviados.push(await pedir("/api/documentos", { method: "POST", body: corpo }));
    } catch (erro) {
      avisar(`${arquivo.name}: ${erro instanceof ErroDaApi ? erro.message : "não consegui enviar"}`);
    }
  }
  // Um só: vai direto para o resultado dele. Vários: vai para a lista.
  if (enviados.length) location.hash = enviados.length === 1 ? enviados[0].id : "documentos";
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
    location.hash = "documentos";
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

$("situacao").addEventListener("change", desenharLista);
$("lista").addEventListener("change", (evento) => {
  const id = Number(evento.target.value);
  if (evento.target.checked) marcados.add(id);
  else marcados.delete(id);
  desenharLista();
});
$("marcar-todos").addEventListener("change", (evento) => {
  for (const caixa of document.querySelectorAll("#lista input")) {
    caixa.checked = evento.target.checked;
    if (caixa.checked) marcados.add(Number(caixa.value));
    else marcados.delete(Number(caixa.value));
  }
  desenharLista();
});
iniciarCalendario(() => new Set(documentos.map(diaDo).filter(Boolean)), () => desenharLista());

// Um print ou uma foto copiada entra direto, sem precisar salvar antes.
addEventListener("paste", (evento) => {
  const arquivos = [...evento.clipboardData.files];
  if (arquivos.length) enviar(arquivos.map((a) => (a.name === "image.png" ? new File([a], "imagem colada.png", { type: a.type }) : a)));
});

// Sem escolha guardada, vale o modo do sistema.
const sistemaEscuro = matchMedia("(prefers-color-scheme: dark)");
function desenharModo() {
  const { modo } = document.documentElement.dataset;
  const escuro = modo ? modo === "escuro" : sistemaEscuro.matches;
  $("modo").classList.toggle("escuro", escuro);
  $("modo").setAttribute("aria-label", escuro ? "Usar modo claro" : "Usar modo escuro");
  document.dispatchEvent(new Event("modo")); // o filtro de tubo depende dele
  return escuro;
}
$("modo").addEventListener("click", () => {
  const novo = desenharModo() ? "claro" : "escuro";
  document.documentElement.dataset.modo = novo;
  localStorage.setItem("modo", novo);
  desenharModo();
});
sistemaEscuro.addEventListener("change", desenharModo);
desenharModo();

// Dá para soltar em qualquer lugar da janela, não só no bloco de envio.
const temArquivo = (evento) => evento.dataTransfer?.types.includes("Files");
const arrastando = (sim) => document.body.classList.toggle("arrastando", sim);
addEventListener("dragover", (evento) => {
  if (!temArquivo(evento)) return;
  evento.preventDefault();
  arrastando(true);
});
addEventListener("dragleave", (evento) => {
  if (!evento.relatedTarget) arrastando(false);
});
addEventListener("drop", (evento) => {
  if (!temArquivo(evento)) return;
  evento.preventDefault();
  arrastando(false);
  enviar([...evento.dataTransfer.files]);
});

addEventListener("hashchange", async () => {
  desenhado.documento = "";
  $("documento").replaceChildren();
  mostrarPagina();
  scrollTo(0, 0);
  document.body.scrollTo(0, 0); // com o filtro de tubo, quem rola é o body
  await atualizar().catch(() => {});
  document.querySelector("main:not([hidden])").focus({ preventScroll: true });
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
