// Moldura de uma historia: cabecalho, abas, dados e acompanhamento dos trabalhos.
import { $, $$, api, html, icone, menu, ocupado, pintar, tentar, confirmar, recado } from './nucleo.js';
import { chegar, trilho, vibrar } from './mola.js';
import { telaRoteiro } from './roteiro.js';
import { telaCenas, telaCena, personagemPronto } from './cenas.js';
import { telaSom } from './som.js';
import { painelVideo, andamento } from './video.js';
import { lerRascunho, mandarRascunho, tirarRascunho } from './rascunho.js';

/** Historia aberta. H.d = dados do servidor; as telas leem daqui e chamam mudar()/receber(). */
export const H = { d: null, aba: null, cena: null, aoSair: [], sujo: null, falta: null };       // sujo() = ha texto na tela que o servidor nao tem; falta = por que um rascunho nao foi: 'rede' ou 'escolha'
let app, relogio, depois;

const ABAS = [['roteiro', 'Roteiro', 'roteiro'], ['cenas', 'Cenas', 'cenas'], ['som', 'Voz e som', 'som'], ['video', 'Vídeo', 'video']];
const larga = matchMedia('(min-width: 62rem)');

export async function abrirHistoria(el, id, aba, cena, lado) {
  app = el;
  await limparTela();                     // espera guardar o roteiro: a proxima tela ja mostra as cenas novas
  if (H.d?.id !== id) {
    H.d = null;
    H.d = await api(`historias/${id}`);
  }
  await mandarPendente(id);
  if (!ABAS.some(([a]) => a === aba)) aba = 'roteiro';
  const de = ABAS.findIndex(([a]) => a === H.aba), para = ABAS.findIndex(([a]) => a === aba), antes = H.cena;
  const ordem = H.d.cenas.map((c) => c.id), dentro = cena && antes ? ordem.indexOf(cena) - ordem.indexOf(antes) : cena ? 1 : antes && aba === 'cenas' ? -1 : para - de;
  Object.assign(H, { aba, cena: cena || null });
  desenhar();
  scrollTo(0, 0);
  chegar($('.corpo', app), lado || Math.sign(dentro));
  vigiar();
}

/** Texto que ficou neste aparelho quando a rede caiu: vai agora, seja qual for a aba aberta. Devolve true se foi. */
async function mandarPendente(id) {
  clearTimeout(depois);
  H.falta = null;
  const r = lerRascunho(id);
  if (!r) return false;
  if (r.texto === H.d.roteiro) { tirarRascunho(id); return false; }
  try {
    const h = await mandarRascunho(id);
    if (h && H.d?.id === id) { H.d = h; return true; }
    H.falta = 'escolha';
  } catch (e) {
    if (e.codigo && e.codigo < 500) { if (e.codigo !== 401) recado(e.message, true); return false; }
    H.falta = 'rede';
    depois = setTimeout(() => tentarDepois(id), 8000);
  }
  return false;
}
/** Fora da aba Roteiro, que tenta sozinha: quando o texto chegar, as cenas aparecem como ele manda. */
async function tentarDepois(id) {
  if (H.d?.id !== id || H.sujo || $('#caixa').open || !await mandarPendente(id)) return;
  await limparTela();
  desenhar();
  vigiar();
  recado('A conexão voltou, e o roteiro foi guardado.');
}

/** Voltou para esta pagina: se a historia mudou em outro aparelho, mostra como ela esta agora. */
async function atualizar() {
  if (document.visibilityState !== 'visible' || !H.d || ocupado() || $('#caixa').open || H.sujo?.()) return;
  const { id } = H.d;
  if (lerRascunho(id)) { tentarDepois(id); return; }
  let d;
  try { d = await api(`historias/${id}`); } catch { return; }
  if (H.d?.id !== id || d.rev <= H.d.rev || ocupado() || H.sujo?.() || $('#caixa').open) return;
  await limparTela();
  if (H.cena && !d.cenas.some((c) => c.id === H.cena)) { H.d = d; location.hash = `#/h/${id}/cenas`; return; }
  H.d = d;
  desenhar();
  vigiar();
  recado('A história mudou em outro aparelho. A tela já está em dia.');
}
document.addEventListener('visibilitychange', atualizar);

addEventListener('trocar-roteiro', ({ detail: { id, de, para } }) => tentar(async () => {       // Desfazer da escolha entre dois textos
  if (H.d?.id !== id || H.d.roteiro !== de) return;
  const h = await api(`historias/${id}`, { metodo: 'PATCH', corpo: { roteiro: para, texto_rev: H.d.texto_rev } });
  if (H.d?.id !== id) return;
  await limparTela();
  H.d = h;
  desenhar();
}));

export async function sairDaHistoria() {
  await limparTela();
  clearTimeout(relogio);
  Object.assign(H, { d: null, aba: null, cena: null });
  $('#abas').hidden = true;
  if (app) delete app.dataset.tela;
}

const limparTela = () => Promise.allSettled(H.aoSair.splice(0).map((f) => f()));

function desenhar() {
  const { d, aba, cena } = H, n = cena ? d.cenas.findIndex((c) => c.id === cena) + 1 : 0;
  document.title = `${d.titulo} | Crecrole`;
  app.dataset.tela = d.tela;                                // as proporcoes da pagina seguem a do video
  pintar(app, html`<header class="alto com-abas"><a class="bt quieto volta" href="${cena ? `#/h/${d.id}/cenas` : '#/'}">${icone('volta')}${cena ? 'Cenas' : 'Histórias'}</a>
      <span class="nome">${n ? `Cena ${n} de ${d.cenas.length}` : d.titulo}</span><span>${cena ? '' : html`<button class="bt quieto redondo" id="mais" aria-label="Mais opções" aria-haspopup="menu" aria-expanded="false">${icone('opcoes')}</button>`}</span></header>
    <div class="corpo ${cena ? '' : 'dupla'}" data-aba="${aba}"><div>${cena ? '' : html`<textarea id="titulo-historia" rows="1" aria-label="Título da história" maxlength="80" autocomplete="off" spellcheck="false" enterkeyhint="done">${d.titulo}</textarea>`}
      <section id="tela" class="pilha"></section></div>${cena ? '' : html`<aside id="video" class="painel-video pilha" aria-label="Vídeo"></aside>`}</div>`);
  abas();
  const t = $('#titulo-historia');
  if (t) {
    t.onchange = () => tentar(async () => { receber(await api(`historias/${d.id}`, { metodo: 'PATCH', corpo: { titulo: t.value } })); t.value = $('.alto .nome').textContent = H.d.titulo; document.title = `${H.d.titulo} | Crecrole`; });
    t.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); t.blur(); } };
    const altura = () => { t.style.height = 'auto'; t.style.height = `${t.scrollHeight}px`; };
    if (!CSS.supports('field-sizing', 'content')) { t.oninput = altura; altura(); }
    $('#mais').onclick = (e) => menu(e.currentTarget, [{ nome: 'Mudar título', icone: 'roteiro', fazer: () => { scrollTo(0, 0); t.focus(); t.select(); } }, { nome: d.tela === 'horizontal' ? 'Mudar para vertical' : 'Mudar para horizontal', icone: 'virar', fazer: () => virar(d.tela === 'horizontal' ? 'vertical' : 'horizontal') }, { nome: 'Apagar história', icone: 'lixo', perigo: true, fazer: apagar }]);
  }
  const tela = $('#tela');
  if (cena) telaCena(tela, cena);
  else if (aba === 'cenas') telaCenas(tela);
  else if (aba === 'som') telaSom(tela);
  else if (aba === 'roteiro') telaRoteiro(tela);
  else tela.hidden = !larga.matches;
  if (!cena) painelVideo($('#video'));
  if (aba === 'video' && larga.matches) location.replace(`#/h/${d.id}/cenas`);
}

/** A barra de abas mora fora da pagina: a pilula desliza de uma aba para a outra sem ser refeita. */
function abas() {
  const el = $('#abas'), { d, aba } = H;
  el.hidden = false;
  if (el.dataset.id !== d.id) {
    el.dataset.id = d.id;
    $$('a', el).forEach((a) => a.remove());
    el.insertAdjacentHTML('beforeend', String(ABAS.map(([a, nome, i]) => html`<a href="#/h/${d.id}/${a}" data-aba="${a}" draggable="false" class="${a === 'video' ? 'so-celular' : ''}">${icone(i)}<span>${nome}</span></a>`.t).join('')));
  }
  $$('a', el).forEach((a) => (a.dataset.aba === aba ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  trilho(el, { itens: () => $$('a', el), atual: () => $('[aria-current]', el), escolher: (a) => { location.hash = a.hash; } });
}

/** Troca o formato da historia. Nada se perde: as imagens ficam, e Desfazer devolve tudo, ate o lugar da legenda. */
async function virar(tela) {
  const { id, tela: antes, legenda } = H.d;
  const temImagem = H.d.cenas.some((c) => c.imagens.length || c.clipe || c.fundo);
  const por = (corpo) => tentar(async () => {
    if (H.d?.id !== id) return;
    await limparTela();                                      // guarda o roteiro que ainda estava so na tela
    try { await mudar(corpo); } finally { if (H.d?.id === id && !H.cena) desenhar(); }
    return true;
  });
  if (!await por({ tela })) return;
  recado(`A história agora é ${tela}.${!temImagem ? '' : tela === 'horizontal' ? ' Imagens em pé vão aparecer cortadas.' : ' Imagens deitadas vão aparecer cortadas.'}`, false,
    { nome: 'Desfazer', fazer: () => por({ tela: antes, legenda: { posicao: legenda.posicao } }) });
}

async function apagar() {
  const { d } = H;
  if (!await confirmar('Apagar esta história?', `“${d.titulo}”, as imagens, as gravações e os vídeos dela saem do servidor. Uma cópia fica em Conta por 7 dias, se houver espaço no disco.`, 'Apagar história')) return;
  const r = await tentar(() => api(`historias/${d.id}`, { metodo: 'DELETE' }));
  if (!r) return;
  tirarRascunho(d.id);
  H.d = null;
  location.hash = '#/';
  setTimeout(() => recado(r.volta ? 'História apagada. Dá para recuperar por 7 dias, em Conta.' : 'História apagada, também das cópias: o disco está quase cheio.'), 60);      // depois que a tela troca, senao o aviso some junto
}

/** Guarda os dados novos que vieram do servidor e avisa o painel do video. */
export function receber(d) {
  if (!d || (H.d && d.id !== H.d.id)) return d;
  H.d = d;
  if ($('#video')) painelVideo($('#video'));
  vigiar();
  return d;
}
export const mudar = (corpo) => api(`historias/${H.d.id}`, { metodo: 'PATCH', corpo }).then(receber);
export const mudarCena = (cid, corpo) => api(`historias/${H.d.id}/cenas/${cid}`, { metodo: 'PATCH', corpo }).then(receber);

const ativo = (t) => t.estado === 'espera' || t.estado === 'fazendo';
/** Enquanto houver trabalho, pergunta a cada segundo como ele esta. */
export function vigiar() {
  clearTimeout(relogio);
  if (!H.d?.trabalhos.some(ativo)) return;
  const id = H.d.id;
  relogio = setTimeout(async () => {
    let r;
    try { r = await api(`historias/${id}/trabalhos`); } catch { if (H.d?.id === id) relogio = setTimeout(vigiar, 3000); return; }
    if (H.d?.id !== id) return;
    const antes = H.d.trabalhos.filter(ativo).map((t) => t.id);
    H.d.trabalhos = r.trabalhos;
    H.d.saidas = r.saidas;
    for (const c of H.d.cenas) for (const f of c.personagens) if (!f.recortado && r.recortados.includes(f.arq)) { f.recortado = true; personagemPronto(f.arq); }
    const acabaram = r.trabalhos.filter((t) => antes.includes(t.id) && !ativo(t));
    for (const t of acabaram) if (t.estado === 'erro' && t.tipo === 'recorte') recado(t.erro, true);
    if (acabaram.some((t) => t.tipo !== 'recorte')) {
      if (acabaram.some((t) => t.tipo !== 'medida')) vibrar(...(acabaram.some((t) => t.estado === 'erro') ? [30, 60, 30] : [30]));
      receber(await api(`historias/${id}`)); $$('[data-dur]').forEach((e) => e.dispatchEvent(new Event('atualizar'))); } else andamento($('#video'));
    vigiar();
  }, 1000);
}
