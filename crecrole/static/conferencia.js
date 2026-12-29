// Conferencia antes de gerar: a linha no painel do video e a janela com o que arrumar, o que olhar e o que so a pessoa julga.
import { $, $$, api, caixa, html, icone, pintar, recado, tentar } from './nucleo.js';
import { H, mudar, vigiar } from './historia.js';
import { irParaLinha } from './roteiro.js';

const MAXIMO = 6;                               // lugares por ponto: um video longo pode ter dezenas
let aberta = null, fechar = null, todos = new Set();               // a janela da conferencia, enquanto estiver na tela
const nivel = (qual) => H.d.conferencia.itens.filter((x) => x.nivel === qual);
const medindo = () => H.d.trabalhos.filter((t) => t.tipo === 'medida').at(-1);
const ativo = (t) => t && (t.estado === 'espera' || t.estado === 'fazendo');

/** Sempre a vista, nunca no caminho: diz quantos pontos ha e abre a janela. Nao impede de gerar. */
export function linhaDaConferencia(el) {
  const c = H.d.conferencia;
  if (!c) { pintar(el, ''); return; }
  const graves = c.falhou ? 0 : nivel('arrume').length, leves = c.falhou ? 0 : nivel('olhe').length;
  const [classe, diz] = c.falhou ? ['', 'não funcionou'] : graves ? ['arrume', `${graves} para arrumar`] : leves ? ['', `${leves} para olhar`] : ['certo', 'Tudo certo'];
  pintar(el, html`<button class="linha-conferir" ${c.falhou ? 'disabled' : ''} aria-haspopup="dialog"><b>Conferência</b><span class="${classe}">${diz}</span>${icone('frente')}</button>`);
  $('button', el).onclick = abrir;
}

function abrir() {
  todos = new Set();
  caixa(html`<h2>Conferência</h2><p class="leve mini medindo" role="status"></p><div class="lista conferir"></div><div class="fim"><button class="bt" data-valor="">Fechar</button></div>`, (d, f) => {
    aberta = d;
    fechar = f;
    desenhar();
  }).then(() => { aberta = null; });
  if (!H.d.conferencia.medida && !ativo(medindo())) medir();
}

/** Os tempos so sao exatos com a voz pronta. A mesma voz serve depois para a previa e o video final. */
const medir = () => tentar(async () => { H.d.trabalhos = (await api(`historias/${H.d.id}/gerar`, { metodo: 'POST', corpo: { tipo: 'medida' } })).trabalhos; tempos(); vigiar(); });

/** Chamado quando a historia muda e, com `so = true`, a cada segundo de trabalho. */
export function refazerConferencia(so = false) {
  if (!aberta?.isConnected || !$('.conferir', aberta)) return;
  if (!H.d?.conferencia || H.d.conferencia.falhou) { fechar(''); return; }
  if (so) tempos(); else desenhar();
}

function tempos() {
  const el = aberta && $('.medindo', aberta), t = medindo();
  if (!el) return;
  if (H.d.conferencia.medida) el.textContent = 'Tempos medidos com a voz da história.';
  else if (ativo(t)) el.textContent = `Os tempos ainda são estimados. ${t.parte ? `${t.etapa}, ${Math.round(t.parte * 100)}%` : `${t.etapa}…`}`;
  else if (t?.estado === 'erro') { pintar(el, html`Não consegui medir com a voz, e os tempos são estimados. ${t.erro} <button class="bt menor quieto">Tentar de novo</button>`); $('button', el).onclick = medir; }
  else el.textContent = 'Os tempos ainda são estimados.';
}

const ponto = (x, i) => html`<div class="ponto"><b>${x.titulo}</b>${x.texto ? html`<p>${x.texto}</p>` : ''}
  ${x.onde.length ? html`<ul class="lugares">${(x.onde.length > MAXIMO + 1 && !todos.has(x.id) ? x.onde.slice(0, MAXIMO) : x.onde).map((o) => html`<li><button data-ir="${x.ir}" data-cena="${o.id || ''}" data-linha="${o.linha || ''}"><b>${o.cena ? `Cena ${o.cena}` : `Linha ${o.linha}`}</b><span>${o.nota}</span>${icone('frente')}</button></li>`)}${x.onde.length > MAXIMO + 1 && !todos.has(x.id) ? html`<li><button data-todos="${x.id}"><b>Mostrar os outros ${x.onde.length - MAXIMO}</b></button></li>` : ''}</ul>` : ''}
  ${x.conserto === 'legenda' ? html`<button class="bt menor papel" data-legenda>${H.d.tela === 'horizontal' ? 'Pôr a legenda embaixo' : 'Pôr a legenda no meio'}</button>` : x.onde.length ? '' : x.nivel === 'certo' ? '' : html`<button class="bt menor papel" data-ir="${x.ir}">${{ roteiro: 'Abrir o Roteiro', cenas: 'Abrir as Cenas', som: 'Abrir Voz e som' }[x.ir]}</button>`}</div>`;

function desenhar() {
  const el = $('.conferir', aberta), { d } = H, c = d.conferencia, rola = el.scrollTop, certosAbertos = $('details', el)?.open;
  const arrume = nivel('arrume'), olhe = nivel('olhe'), certo = nivel('certo');
  pintar(el, html`${arrume.length ? html`<h3 class="arrume">Arrume antes de gerar</h3>${arrume.map(ponto)}` : ''}
    ${olhe.length ? html`<h3>Vale olhar</h3>${olhe.map(ponto)}` : ''}
    ${!arrume.length && !olhe.length ? html`<h3>Nada para arrumar</h3><div class="ponto"><p>Falta só o que está aqui embaixo, que o programa não sabe julgar.</p></div>` : ''}
    <h3>Só você pode responder</h3>${c.perguntas.map((q) => html`<div class="ponto"><b>${q.pergunta}</b>${q.trecho ? html`<q>${q.trecho}</q>` : ''}</div>`)}
    <details class="ajuda"${certosAbertos ? html` open` : ''}><summary>${certo.length === 1 ? '1 ponto certo' : `${certo.length} pontos certos`}</summary><ul class="certos">${certo.map((x) => html`<li>${icone('certo')}<span>${x.titulo}</span></li>`)}</ul></details>
    ${c.sem_imagem ? html`<p class="leve mini" style="padding-bottom:0.8rem">${c.sem_imagem === 1 ? 'Uma cena ainda está' : `${c.sem_imagem} cenas ainda estão`} sem imagem. Confira de novo depois de enviar.</p>` : ''}`);
  el.scrollTop = rola;
  tempos();
  $$('[data-ir]', el).forEach((b) => { b.onclick = () => ir(b.dataset); });
  $$('[data-todos]', el).forEach((b) => { b.onclick = () => { todos.add(b.dataset.todos); desenhar(); }; });
  const l = $('[data-legenda]', el);
  if (l) l.onclick = () => tentar(async () => {
    const { ligada, posicao } = d.legenda, lugar = d.tela === 'horizontal' ? 'baixo' : 'meio', por = async (legenda) => { if (H.d?.id !== d.id) return; await mudar({ legenda }); if (H.aba === 'som') dispatchEvent(new Event('hashchange')); };
    await por({ ligada: true, posicao: lugar });
    recado(lugar === 'meio' ? 'A legenda ficou ligada, no meio.' : 'A legenda foi para baixo.', false, { nome: 'Desfazer', fazer: () => tentar(() => por({ ligada, posicao })) });
  });
}

/** Fecha a janela e leva ate o lugar: a linha do roteiro acende, a cena abre. */
function ir({ ir: aba, cena, linha }) {
  const raiz = `#/h/${H.d.id}/`, para = raiz + (aba === 'cenas' && cena ? `cenas/${cena}` : aba);
  fechar('');
  H.linha = aba === 'roteiro' && linha ? +linha : null;
  if (location.hash === para || (H.aba === aba && !H.cena && !cena)) { if (H.linha) irParaLinha(); } else location.hash = para;
}
