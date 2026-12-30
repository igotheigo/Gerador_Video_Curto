// Ajudantes usados por todas as telas.
import { elastico, gesto, Mola, projetar, quieto, vibrar } from './mola.js';

export const $ = (s, onde = document) => onde.querySelector(s);
export const $$ = (s, onde = document) => [...onde.querySelectorAll(s)];

class Cru { constructor(t) { this.t = t; } }
export const cru = (t) => new Cru(t);
const TROCA = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => TROCA[c]);
const valor = (v) => v instanceof Cru ? v.t : Array.isArray(v) ? v.map(valor).join('') : v === false || v == null ? '' : esc(v);
/** Monta HTML escapando tudo que vier de fora (nomes de arquivo, titulos, texto do roteiro). */
export const html = (partes, ...vs) => cru(partes.reduce((s, p, i) => s + p + (i < vs.length ? valor(vs[i]) : ''), ''));
export const pintar = (el, h) => { el.innerHTML = valor(h); return el; };

const DESENHOS = {
  volta: 'M15 5l-7 7 7 7', frente: 'M9 5l7 7-7 7', mais: 'M12 5v14M5 12h14', lixo: 'M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12.5h9.4l.8-12.5M10.2 11v5M13.8 11v5',
  toca: 'M8 5.2v13.6L18.6 12z', para: 'M8.5 6v12M15.5 6v12', sobe: 'M12 15V4M7.5 8.5L12 4l4.5 4.5M5 14.5V19h14v-4.5', baixa: 'M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14',
  fecha: 'M6.5 6.5l11 11M17.5 6.5l-11 11', certo: 'M5 12.8l4.5 4.5L19 7.5', microfone: 'M12 3.5a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0v-5a3 3 0 0 1 3-3zM6 11.5a6 6 0 0 0 12 0M12 17.5V21',
  opcoes: 'M6 12h.01M12 12h.01M18 12h.01', roteiro: 'M5 6h14M5 10.5h14M5 15h14M5 19.5h8', cenas: 'M4 6.5h11v14H4zM7.5 3.5H20v13.5',
  relogio: 'M12 3.8a8.2 8.2 0 1 0 0 16.4a8.2 8.2 0 0 0 0-16.4zM12 7.8V12l2.8 2',
  atencao: 'M12 4.2l8.6 15.3H3.4zM12 10v4.4M12 17.2h.01',
  virar: 'M8.5 4.5h7v15h-7zM3.5 9.5v5M20.5 9.5v5',
  som: 'M5 10v4M9 6.5v11M13 9v6M17 4.5v15M21 10v4', video: 'M4 5.5h16v13H4zM10 9.3v5.4l4.6-2.7z',
};
const PONTOS = new Set(['opcoes']);
export const icone = (n) => cru(`<svg class="icone${PONTOS.has(n) ? ' pontos' : ''}" viewBox="0 0 24 24" aria-hidden="true"><path d="${DESENHOS[n]}"/></svg>`);
/** O passaro do Crecrole, tirado do icone. */
export const PASSARO = html`<svg viewBox="0 0 440 390" aria-hidden="true"><use href="#passaro" width="440" height="390"/></svg>`;

export const base = 'api/';
let mudando = 0;
/** Ha algum pedido que muda dados no meio do caminho? */
export const ocupado = () => mudando > 0;
export async function api(caminho, opcoes = {}) {
  const muda = (opcoes.metodo || 'GET') !== 'GET';
  mudando += muda;
  try { return await pedir(caminho, opcoes); } finally { mudando -= muda; }
}
async function pedir(caminho, { metodo = 'GET', corpo } = {}) {
  let r;
  try {
    r = await fetch(base + caminho, { method: metodo, headers: { 'X-Crecrole': '1', ...(corpo ? { 'Content-Type': 'application/json' } : {}) },
      body: corpo ? JSON.stringify(corpo) : undefined });
  } catch {
    throw new Error('Sem conexão com o servidor. Confira o Tailscale e tente de novo.');
  }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) dispatchEvent(new Event('fora'));
  if (!r.ok) throw Object.assign(new Error(d.erro || `O servidor respondeu com erro ${r.status}.`), { codigo: r.status, dados: d });
  return d;
}
/** Envia um arquivo mostrando quanto ja foi. */
export function enviar(caminho, arquivo, nome, aoAndar) {
  mudando++;
  return new Promise((ok, falha) => {
    const x = new XMLHttpRequest(), f = new FormData();
    f.append('arquivo', arquivo, nome || arquivo.name);
    x.open('POST', base + caminho);
    x.setRequestHeader('X-Crecrole', '1');
    x.upload.onprogress = (e) => e.lengthComputable && aoAndar?.(e.loaded / e.total);
    x.onload = () => {
      let d = {};
      try { d = JSON.parse(x.responseText); } catch { /* resposta sem JSON */ }
      x.status < 300 ? ok(d) : falha(Object.assign(new Error(d.erro || `O envio falhou (erro ${x.status}).`), { codigo: x.status }));
      if (x.status === 401) dispatchEvent(new Event('fora'));
    };
    x.onerror = () => falha(new Error('O envio caiu no meio. Confira a conexão e tente de novo.'));
    x.send(f);
  }).finally(() => { mudando--; });
}

// ------------------------------------------------------------------ avisos: descem do alto e voltam por la

export const limparRecados = () => $$('#recados > :not(.erro)').forEach((d) => d.sair());
/** acao: { nome, fazer } poe um botao no aviso, como Desfazer. */
export function recado(texto, erro = false, acao = null) {
  limparRecados();
  const area = $('#recados'), d = document.createElement('div');
  pintar(d, html`<span>${texto}</span>${acao ? html`<button class="bt menor quieto">${acao.nome}</button>` : ''}`);
  d.classList.toggle('erro', erro);
  for (const x of $$('#recados > .erro')) if (!erro || x.textContent === texto) x.sair();        // deu certo: o erro de antes ja era
  area.append(d);
  area.hidePopover?.();
  area.showPopover?.();                              // volta para a frente ate das janelas
  const m = new Mola((p) => { d.style.setProperty('--p', p); if (!quieto.matches) d.style.transform = `translateY(${(1 - p) * -(d.offsetHeight + 40)}px)`; });
  m.precisao = 0.004;
  m.por(0).ir(1, { resp: 0.35 });
  d.sair = (vel = 0) => { clearTimeout(relogio); m.ir(0, { resp: 0.3, vel, fim: () => { d.remove(); if (!area.children.length) area.hidePopover?.(); } }); };
  const relogio = setTimeout(() => d.sair(), erro ? 8000 : acao ? 7000 : 3500);
  const alto = () => d.offsetHeight + 40;
  gesto(d, { eixo: 'y', mover: (_, dy) => m.por(1 + (dy > 0 ? elastico(dy, 60) : dy) / alto()), soltar: (v) => (m.valor + projetar(v.y, 0.99) / alto() < 0.6 ? d.sair(v.y / alto()) : m.ir(1, { amort: 0.8, resp: 0.3, vel: v.y / alto() })) });
  if (acao) $('button', d).onclick = () => { d.sair(); acao.fazer(); };
  if (erro) vibrar(30, 60, 30);
}
/** Roda uma acao; se der errado, mostra o motivo. Devolve undefined em caso de erro. */
export async function tentar(f) {
  try { return await f(); } catch (e) { if (e.codigo !== 401) { console.error(e); recado(e.message, true); } }
}

// ------------------------------------------------------------------ janelas

const largo = matchMedia('(min-width: 44rem)');
let toque = null;                                    // de onde a janela sai
addEventListener('pointerdown', (e) => { toque = { x: e.clientX, y: e.clientY }; }, true);
addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { const r = document.activeElement?.getBoundingClientRect(); if (r?.width) toque = { x: r.left + r.width / 2, y: r.top + r.height / 2 }; } }, true);

let J = null;                                        // a janela aberta: { d, mola, decidir, presa }
/** p = quanto da janela ja chegou, de 0 a 1. No celular ela sobe da borda; na tela grande, cresce a partir do que foi tocado. */
function mostrar(p) {
  const { d } = J, q = Math.min(1, Math.max(0, p));
  d.style.setProperty('--p', q);
  d.style.opacity = largo.matches || quieto.matches ? q : 1;
  d.style.transform = quieto.matches ? '' : largo.matches ? `scale(${0.86 + 0.14 * p})` : `translateY(${(1 - p) * J.alto}px)`;
  const app = $('#app'), veu = $('#veu');
  veu.style.opacity = q;
  if (quieto.matches || largo.matches) return;                                      // no celular a pagina recua atras da janela (cap. 12)
  app.style.transform = q > 0.001 ? `scale(${1 - 0.04 * q})` : '';
  app.style.transformOrigin = `50% ${scrollY + innerHeight / 2}px`;
}
function abrirJanela(decidir, presa) {
  const d = $('#caixa'), nova = !J;
  J = { d, mola: J?.mola || Object.assign(new Mola(mostrar), { precisao: 0.002 }), decidir, presa };
  d.classList.remove('saindo');
  if (!d.open) d.showModal();
  d.focus({ preventScroll: true });                    // nenhum campo abre o teclado sozinho
  d.scrollTop = 0;
  J.alto = d.offsetHeight + 24;
  if (nova) {
    if (toque && largo.matches) { const x = d.offsetLeft, y = d.offsetTop; d.style.transformOrigin = `${toque.x - x}px ${toque.y - y}px`; } else d.style.transformOrigin = '';
    J.mola.por(0);
  }
  J.mola.ir(1, { resp: 0.35 });
}
/** Sai pelo mesmo caminho. A pagina de baixo ja aceita toque enquanto ela vai embora. */
function fecharJanela(valor, vel = 0) {
  if (!J || J.presa) return;
  const eu = J;
  if (valor) { eu.decidir?.(valor); eu.decidir = null; }
  eu.d.classList.add('saindo');
  eu.d.onclose = null;
  if (eu.d.open) eu.d.close();
  eu.mola.ir(0, { resp: 0.3, vel, fim: () => { if (J === eu) { J = null; eu.d.classList.remove('saindo'); pintar(eu.d, ''); } eu.decidir?.(null); eu.decidir = null; } });
}
/* o teclado do celular cobre a parte de baixo da tela: a janela sobe com ele, para o que se procura continuar a vista */
const vista = window.visualViewport;
if (vista) vista.onresize = vista.onscroll = () => {
  const t = vista.scale > 1.01 ? 0 : innerHeight - vista.height - vista.offsetTop;
  document.documentElement.style.setProperty('--teclado', `${t > 80 ? Math.round(t) : 0}px`);
};
/** Caixa de dialogo. Devolve o valor do botao tocado (ou null se fechou). aoAbrir recebe a caixa e a funcao que fecha. */
export function caixa(conteudo, aoAbrir, presa = false) {
  const d = $('#caixa');
  J?.decidir?.(null);
  pintar(d, html`<div class="puxador" aria-hidden="true"></div>${conteudo}`);
  return new Promise((ok) => {
    abrirJanela(ok, presa);
    d.onclick = (e) => {
      const b = e.target.closest('[data-valor]');
      if (b) fecharJanela(b.dataset.valor);
      else if (e.target === d) { const r = d.getBoundingClientRect(); if (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right) fecharJanela(''); }
    };
    d.oncancel = (e) => { e.preventDefault(); fecharJanela(''); };
    d.onclose = () => { if (d.open) return; if (presa) d.showModal(); else fecharJanela(''); };      // o Voltar do Android fecha sem perguntar. Ainda aberta = o aviso e da janela anterior, que chega atrasado
    aoAbrir?.(d, fecharJanela);
  });
}
/** Janela que so sai quando o trabalho termina. Devolve { d, fim }. */
export function esperar(conteudo) {
  caixa(conteudo, null, true);
  return { d: $('#caixa'), fim: () => { if (J) J.presa = false; fecharJanela(''); } };
}
{
  const d = $('#caixa');
  const indo = () => d.classList.contains('saindo');
  let p0 = 0;
  gesto(d, {
    eixo: 'y',
    ja: indo,
    vale: (e) => !largo.matches && !quieto.matches && J && (indo() || (!e.target.closest('input, textarea, select, button, audio, .lista') && d.scrollTop <= 0)),
    comecar: () => { p0 = J.mola.valor; J.mola.por(p0); if (indo()) { d.classList.remove('saindo'); d.showModal(); d.onclose = () => fecharJanela(''); } },       // agarrou no meio da saida: ela volta para a mao
    mover: (_, dy) => { const y = (1 - p0) * J.alto + dy; J.mola.por(1 - (y < 0 ? elastico(y, J.alto) : J.presa ? elastico(y, J.alto / 3) : y) / J.alto); },
    soltar: (v) => {
      const vel = -v.y / J.alto, parada = J.mola.valor - projetar(v.y) / J.alto;
      if (!J.presa && parada < 0.5) { vibrar(); fecharJanela('', vel); } else J.mola.ir(1, { amort: 0.8, resp: 0.3, vel });
    },
  });
}

/** Lista curta que nasce do botao tocado. itens: [{ nome, icone, perigo, fazer }] */
export function menu(botao, itens) {
  const m = $('#menu'), r = botao.getBoundingClientRect();
  if (m.matches(':popover-open')) { m.hidePopover(); return; }
  pintar(m, itens.map((x, i) => html`<button role="menuitem" data-i="${i}" class="${x.perigo ? 'perigo' : ''}"><span>${x.nome}</span>${icone(x.icone)}</button>`));
  m.showPopover();
  Object.assign(m.style, { top: `${r.bottom + 6}px`, left: `${Math.max(8, Math.min(innerWidth - m.offsetWidth - 8, r.right - m.offsetWidth))}px` });
  m.style.transformOrigin = `${r.left + r.width / 2 - m.offsetLeft}px -6px`;
  const mola = new Mola((p) => { m.style.setProperty('--p', Math.min(1, Math.max(0, p))); if (!quieto.matches) m.style.transform = `scale(${0.6 + 0.4 * p})`; });
  mola.precisao = 0.004;
  mola.por(0).ir(1, { resp: 0.3 });
  botao.setAttribute('aria-expanded', 'true');
  m.onclick = (e) => { const b = e.target.closest('[data-i]'); if (b) { m.hidePopover(); itens[b.dataset.i].fazer(); } };
  m.ontoggle = (e) => { if (e.newState === 'closed') botao.setAttribute('aria-expanded', 'false'); };
  m.onkeydown = (e) => { const l = $$('button', m), i = l.indexOf(document.activeElement), n = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (n) { e.preventDefault(); l.at((i + n) % l.length).focus(); } };
  $('button', m).focus({ focusVisible: false });
}
export const confirmar = async (titulo, texto, botao, perigo = true, volta = 'Cancelar') => (await caixa(html`<h2>${titulo}</h2><p>${texto}</p>
  <div class="fim"><button class="bt" data-valor="">${volta}</button><button class="bt ${perigo ? 'perigo' : 'forte'}" data-valor="sim">${botao}</button></div>`)) === 'sim';
/** A parte cheia da regua acompanha o dedo. */
export const encher = (x) => x.style.setProperty('--v', `${(x.value - x.min) / (x.max - x.min) * 100}%`);
export function reguas(onde) { $$('input[type=range]', onde).forEach((x) => { encher(x); x.addEventListener('input', () => encher(x)); }); }

export const minutos = (s) => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`;
export const segundos = (s) => `${(+s).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} s`;
/** Duracao de um video: segundos ate 2 minutos, minutos dai em diante. */
export const duracao = (s) => (s < 120 ? segundos(s) : `${Math.floor(Math.round(s) / 60)} min${Math.round(s) % 60 ? ` ${Math.round(s) % 60} s` : ''}`);
export const mb = (n) => `${(+n).toLocaleString('pt-BR', { maximumFractionDigits: n < 10 ? 1 : 0 })} MB`;
export const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
export function escolherArquivos(aceita, varios = false) {
  return new Promise((ok) => {
    const i = Object.assign(document.createElement('input'), { type: 'file', accept: aceita, multiple: varios });
    i.onchange = () => ok([...i.files]);
    i.oncancel = () => ok([]);
    i.click();
  });
}

// Um som por vez: tocar outro para o anterior.
let tocando = null;
export function tocar(url, botao) {
  const mesmo = tocando?.botao === botao;
  tocando?.som.pause();
  if (tocando?.botao) pintar(tocando.botao, tocando.rotulo);
  tocando = null;
  if (mesmo) return;
  const som = new Audio(url);
  tocando = { som, botao, rotulo: cru(botao.innerHTML) };
  pintar(botao, html`${icone('para')}${botao.textContent.trim() ? 'Parar' : ''}`);
  const fim = () => { if (tocando?.som === som) { pintar(botao, tocando.rotulo); tocando = null; } };
  som.onended = fim;
  som.play().catch(() => { fim(); recado('Não consegui tocar esse som.', true); });
}
