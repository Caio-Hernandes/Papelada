// Efeito de papel do modo claro. O desenho está todo no papel.css; aqui só se liga e desliga.

const botao = document.getElementById("papel");
let ligado = localStorage.getItem("papel") === "sim";

function desenharPapel() {
  const claro = !document.getElementById("modo").classList.contains("escuro");
  botao.hidden = !claro;
  botao.setAttribute("aria-pressed", String(ligado));
  document.documentElement.classList.toggle("papel", ligado && claro);
}

botao.addEventListener("click", () => {
  ligado = !ligado;
  localStorage.setItem("papel", ligado ? "sim" : "");
  desenharPapel();
});
document.addEventListener("modo", desenharPapel);
desenharPapel();
