// Ao abrir a página inicial, o título e a frase são digitados, como num terminal.
// O texto que falta continua no lugar, invisível, para nada se mexer enquanto as letras aparecem.

const espera = (ms) => new Promise((pronto) => setTimeout(pronto, ms));

async function digitar(elemento, msPorLetra) {
  const texto = elemento.textContent;
  const [digitado, cursor, falta] = ["span", "i", "span"].map((tag) => document.createElement(tag));
  cursor.className = "cursor";
  falta.className = "falta";
  elemento.setAttribute("aria-label", texto);
  elemento.replaceChildren(digitado, cursor, falta);
  elemento.style.visibility = "visible";

  const inicio = performance.now();
  for (let letras = 0; letras < texto.length; ) {
    // Pelo relógio, e não contando voltas: se o navegador engasgar, a digitação não atrasa.
    letras = Math.min(texto.length, Math.floor((performance.now() - inicio) / msPorLetra) + 1);
    digitado.textContent = texto.slice(0, letras);
    falta.textContent = texto.slice(letras);
    await espera(msPorLetra);
  }
  return () => {
    elemento.textContent = texto;
    elemento.removeAttribute("aria-label");
    elemento.removeAttribute("style");
  };
}

if (document.documentElement.classList.contains("abrindo")) {
  const [titulo, frase] = document.querySelectorAll("#enviar > h1, #enviar > h1 + p");
  const terminarTitulo = await digitar(titulo, 28);
  terminarTitulo();
  titulo.style.visibility = "visible";
  const terminarFrase = await digitar(frase, 12);
  await espera(2400); // o cursor pisca algumas vezes e some
  terminarFrase();
  titulo.removeAttribute("style");
  document.documentElement.classList.remove("abrindo");
}
