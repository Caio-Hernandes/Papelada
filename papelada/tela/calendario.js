// Calendário para escolher um período. O do navegador não aceita estilo e só escolhe uma data por vez.
// Primeiro clique: aquele dia. Segundo clique: fecha o período entre os dois.

const $ = (id) => document.getElementById(id);
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const curta = (dia) => dia.split("-").reverse().join("/");
const porExtenso = (d, opcoes) => d.toLocaleDateString("pt-BR", opcoes);

const hoje = () => new Date();
const ATALHOS = {
  "Este mês": () => mesInteiro(hoje().getFullYear(), hoje().getMonth()),
  "Mês passado": () => mesInteiro(hoje().getFullYear(), hoje().getMonth() - 1),
  "Este ano": () => ({ de: `${hoje().getFullYear()}-01-01`, ate: `${hoje().getFullYear()}-12-31` }),
  "Qualquer data": () => ({ de: "", ate: "" }),
};
// O dia 0 de um mês é o último do mês anterior.
const mesInteiro = (ano, mes) => ({ de: iso(new Date(ano, mes, 1)), ate: iso(new Date(ano, mes + 1, 0)) });

export const periodo = { de: "", ate: "" };

// `diasComDocumento` devolve as datas que ganham um ponto; `aoMudar` roda a cada escolha.
export function iniciarCalendario(diasComDocumento, aoMudar) {
  const painel = $("calendario");
  let mes; // primeiro dia do mês à vista
  let faltaOFim = false;

  function escolher(novo) {
    Object.assign(periodo, novo);
    $("periodo").textContent = nomeDoPeriodo();
    aoMudar();
  }

  function clicarNoDia(dia) {
    if (faltaOFim) {
      const [de, ate] = [periodo.de, dia].sort(); // funciona também de trás para frente
      escolher({ de, ate });
      painel.hidePopover();
    } else {
      escolher({ de: dia, ate: dia });
      faltaOFim = true;
      desenhar();
      painel.querySelector(`[data-dia="${dia}"]`).focus();
    }
  }

  function desenhar() {
    $("mes").textContent = porExtenso(mes, { month: "long", year: "numeric" });
    $("dica").textContent = faltaOFim ? "Agora escolha o último dia" : "Escolha o primeiro dia";
    const comDocumento = diasComDocumento();
    const total = new Date(mes.getFullYear(), mes.getMonth() + 1, 0).getDate();
    $("dias").replaceChildren(...Array.from({ length: total }, (_, i) => {
      const d = new Date(mes.getFullYear(), mes.getMonth(), i + 1);
      const dia = iso(d);
      const botao = document.createElement("button");
      botao.type = "button";
      botao.textContent = i + 1;
      botao.dataset.dia = dia;
      botao.classList.toggle("tem", comDocumento.has(dia));
      botao.classList.toggle("ponta", dia === periodo.de || dia === periodo.ate);
      botao.classList.toggle("dentro", dia > periodo.de && dia < periodo.ate);
      botao.setAttribute("aria-label", porExtenso(d, { day: "numeric", month: "long", year: "numeric" }) + (comDocumento.has(dia) ? ", tem documento" : ""));
      botao.setAttribute("aria-pressed", dia >= periodo.de && dia <= periodo.ate);
      if (dia === iso(hoje())) botao.setAttribute("aria-current", "date");
      if (i === 0) botao.style.gridColumnStart = d.getDay() + 1;
      botao.onclick = () => clicarNoDia(dia);
      return botao;
    }));
  }

  const andar = (meses) => {
    mes = new Date(mes.getFullYear(), mes.getMonth() + meses, 1);
    desenhar();
  };
  $("mes-anterior").onclick = () => andar(-1);
  $("mes-seguinte").onclick = () => andar(1);

  $("atalhos").replaceChildren(...Object.entries(ATALHOS).map(([nome, calcular]) => {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.textContent = nome;
    botao.onclick = () => {
      escolher(calcular());
      painel.hidePopover();
    };
    return botao;
  }));

  $("dias").onkeydown = (evento) => {
    const passo = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[evento.key];
    if (!passo) return;
    evento.preventDefault();
    const dias = [...$("dias").children];
    dias[dias.indexOf(evento.target) + passo]?.focus();
  };

  // O popover já fecha sozinho com Esc ou clique fora; só falta a posição, logo abaixo do botão.
  painel.addEventListener("beforetoggle", (evento) => {
    if (evento.newState !== "open") return;
    faltaOFim = false;
    const [ano, m] = (periodo.ate || iso(hoje())).split("-");
    mes = new Date(ano, m - 1, 1);
    desenhar();
    const botao = $("periodo").getBoundingClientRect();
    painel.style.top = `${botao.bottom + scrollY + 8}px`;
    // Alinhado à direita do botão, mas sem sair da tela no celular (344 é a largura dele no CSS).
    const tela = document.documentElement.clientWidth;
    painel.style.right = `${Math.max(20, Math.min(tela - botao.right, tela - 344 - 20))}px`;
  });
}

function nomeDoPeriodo() {
  const { de, ate } = periodo;
  if (!de) return "Qualquer data";
  if (de === ate) return curta(de);
  const [ano, mes] = de.split("-").map(Number);
  const inteiro = mesInteiro(ano, mes - 1);
  if (de === inteiro.de && ate === inteiro.ate) return porExtenso(new Date(ano, mes - 1, 1), { month: "long", year: "numeric" });
  if (de === `${ano}-01-01` && ate === `${ano}-12-31`) return `Ano de ${ano}`;
  return `${curta(de)} a ${curta(ate)}`;
}
