// Filtro de monitor de tubo: curva a página inteira, como o vidro abaulado. Só no modo escuro.

const CURVA = { x: 0.018, y: 0.028 }; // quanto as bordas entram, em relação a meia tela
const raiz = document.documentElement;
const botao = document.getElementById("tubo");
const telaLarga = matchMedia("(min-width: 34.01rem)");
let ligado = localStorage.getItem("tubo") === "sim";

// De onde vem o que aparece em cada ponto da tela. No centro nada muda; nas bordas, entra.
function origem(x, y) {
  const u = (2 * x) / innerWidth - 1;
  const v = (2 * y) / innerHeight - 1;
  return [((u * (1 + CURVA.x * v * v) + 1) * innerWidth) / 2, ((v * (1 + CURVA.y * u * u) + 1) * innerHeight) / 2];
}

// O filtro pega um pixel só para cada ponto, o que deixa as letras serrilhadas.
// Por isso a página é curvada quatro vezes, com um quarto de pixel de diferença, e o resultado é a média.
const amostras = [[-1, -1], [1, -1], [-1, 1], [1, 1]];
const media = (a, b, nome) => `<feComposite in="${a}" in2="${b}" operator="arithmetic" k2=".5" k3=".5" result="${nome}"/>`;

document.body.insertAdjacentHTML("beforeend", `
  <svg width="0" height="0" style="position: absolute" aria-hidden="true">
    <filter id="curva" filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" x="0" y="0" color-interpolation-filters="sRGB">
      <feImage x="0" y="0" preserveAspectRatio="none" result="mapa"/>
      ${amostras.map((_, i) => `
        <feColorMatrix in="mapa" result="mapa${i}"/>
        <feDisplacementMap in="SourceGraphic" in2="mapa${i}" xChannelSelector="R" yChannelSelector="G" result="curva${i}"/>`).join("")}
      ${media("curva0", "curva1", "cima")}${media("curva2", "curva3", "baixo")}${media("cima", "baixo", "final")}
    </filter>
  </svg>`);

// O filtro lê o deslocamento de uma imagem: o vermelho diz quanto andar na horizontal e o verde, na vertical.
function desenharMapa() {
  const lado = 256;
  const maximo = Math.max(CURVA.x * innerWidth, CURVA.y * innerHeight);
  const mapa = Object.assign(document.createElement("canvas"), { width: lado, height: lado });
  const pincel = mapa.getContext("2d");
  const pontos = pincel.createImageData(lado, lado);
  for (let i = 0; i < lado * lado; i++) {
    const x = (((i % lado) + 0.5) / lado) * innerWidth;
    const y = ((Math.floor(i / lado) + 0.5) / lado) * innerHeight;
    const [deX, deY] = origem(x, y);
    pontos.data.set([255 * (0.5 + (deX - x) / maximo), 255 * (0.5 + (deY - y) / maximo), 0, 255], i * 4);
  }
  pincel.putImageData(pontos, 0, 0);

  const filtro = document.getElementById("curva");
  const imagem = filtro.querySelector("feImage");
  for (const elemento of [filtro, imagem]) {
    elemento.setAttribute("width", innerWidth);
    elemento.setAttribute("height", innerHeight);
  }
  imagem.setAttribute("href", mapa.toDataURL());
  filtro.querySelectorAll("feDisplacementMap").forEach((curva) => curva.setAttribute("scale", maximo));
  filtro.querySelectorAll("feColorMatrix").forEach((desvio, i) => {
    const [x, y] = amostras[i].map((lado) => (lado * 0.25) / maximo);
    desvio.setAttribute("values", `1 0 0 0 ${x}  0 1 0 0 ${y}  0 0 1 0 0  0 0 0 1 0`);
  });
}

function desenharTubo() {
  const escuro = document.getElementById("modo").classList.contains("escuro");
  const ativo = ligado && escuro && telaLarga.matches;
  botao.hidden = !escuro;
  botao.setAttribute("aria-pressed", String(ligado));
  if (ativo) desenharMapa();
  if (ativo === raiz.classList.contains("tubo")) return;
  // Com o filtro, quem rola é o body, para a curva ficar parada. A posição passa de um para o outro.
  const altura = ativo ? scrollY : document.body.scrollTop;
  raiz.classList.toggle("tubo", ativo);
  (ativo ? document.body : window).scrollTo(0, altura);
  // Sem o foco no body, Page Down e as setas só rolariam a página depois de um clique.
  if (ativo) document.body.tabIndex = -1;
  else document.body.removeAttribute("tabindex");
  if (ativo && document.activeElement === document.body) document.body.focus({ preventScroll: true });
}

botao.addEventListener("click", () => {
  ligado = !ligado;
  localStorage.setItem("tubo", ligado ? "sim" : "");
  desenharTubo();
});
document.addEventListener("modo", desenharTubo);
addEventListener("resize", desenharTubo);
desenharTubo();

// O filtro muda só o desenho: para o navegador, os botões continuam no lugar antigo.
// Então o clique é levado para o que a pessoa está vendo. O teclado (detail 0) não precisa disso.
addEventListener("click", (evento) => {
  if (!raiz.classList.contains("tubo") || !evento.isTrusted || !evento.detail) return;
  if (evento.target.closest("dialog, [popover], select")) return; // estes ficam por cima, sem curva
  const visto = document.elementFromPoint(...origem(evento.clientX, evento.clientY));
  if (visto === evento.target) return;
  // Clicar num rótulo faz o navegador clicar também no campo dele: esse segundo clique tem que passar.
  if ([...(evento.target.labels ?? [])].includes(visto?.closest("label"))) return;
  evento.preventDefault();
  evento.stopPropagation();
  const alvo = visto?.closest("a, button, label, input, summary");
  alvo?.focus({ preventScroll: true });
  alvo?.click();
}, true);
