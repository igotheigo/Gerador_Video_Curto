// Painel do video: previa, video final, andamento e download.
import { $, $$, api, base, duracao, html, icone, mb, pintar, tentar } from './nucleo.js';
import { H, vigiar } from './historia.js';
import { quieto, trilho } from './mola.js';
import { painelEnvios } from './agendar.js';
import { linhaDaConferencia, refazerConferencia } from './conferencia.js';

const qualVer = {};               // historia -> 'previa' | 'final' escolhido pelo Igor
const ativo = (t) => t.estado === 'espera' || t.estado === 'fazendo';
const doVideo = () => H.d.trabalhos.filter((t) => t.tipo === 'previa' || t.tipo === 'final');
const NOMES = { final: 'Vídeo final', previa: 'Prévia', medida: 'Conferência' };
let desenhado = '';

export function painelVideo(el) {
  if (!el || !H.d) return;
  const { d } = H, { previa, final } = d.saidas;
  const novo = [final, previa].filter(Boolean).sort((a, b) => b.feito - a.feito)[0];
  const ver = d.saidas[qualVer[d.id]] ? qualVer[d.id] : novo === previa && previa ? 'previa' : final ? 'final' : null;
  const s = ver && d.saidas[ver], faltam = d.cenas.map((c, i) => c.falta && i + 1).filter(Boolean), indo = doVideo().filter(ativo);
  const erro = doVideo().filter((t) => t.estado === 'erro').at(-1), semErro = !erro || indo.length || (novo && novo.feito > erro.pedido);
  const chave = `${d.id}/${ver}/${s?.feito}`, mesmo = el.dataset.chave === chave && $('video', el);
  const de = $('#qual-video')?.molas, antigo = mesmo ? $('.tela', el) : null;           // nao recarrega o video que esta tocando
  pintar(el, html`${d.saidas.previa && final ? html`<div class="trilho" id="qual-video" role="group" aria-label="Qual vídeo ver">${[['previa', 'Prévia'], ['final', 'Vídeo final']].map(([v, nome]) => html`<button data-ver="${v}" aria-pressed="${v === ver}">${nome}</button>`)}</div>` : ''}
    <div class="tela">${s ? html`<video controls playsinline preload="metadata" src="${base}historias/${d.id}/${ver}.mp4?v=${s.feito}"></video>` : html`<p>${d.cenas.length ? 'Gere uma prévia para ver o ritmo. Ela funciona mesmo antes de ter as imagens.' : 'O vídeo aparece aqui.'}</p>`}</div>
    ${s ? html`<div class="saltos" role="group" aria-label="Ir para a cena">${s.inicios.map((t, i) => html`<button data-ir="${t}" aria-label="Ir para a cena ${i + 1}">${i + 1}</button>`)}</div>` : ''}
    ${s && !s.atual && !indo.length ? html`<p class="nota">Você mudou a história depois ${ver === 'final' ? 'deste vídeo' : 'desta prévia'}. Gere de novo para ver as mudanças.</p>` : ''}
    ${s?.avisos.map((a) => html`<p class="nota">${a}</p>`) || ''}
    ${semErro ? '' : html`<p class="nota erro">${erro.erro}</p>`}
    <div id="andamento" class="pilha junta"></div>
    <div id="conferencia"></div>
    <div class="pilha junta">
      ${final?.atual ? baixar(d, final) : ''}
      <button class="bt ${final?.atual ? '' : 'papel'}" data-gerar="previa" ${d.cenas.length ? '' : 'disabled'}>Gerar prévia</button>
      <button class="bt ${final?.atual ? '' : 'forte'}" data-gerar="final" ${faltam.length || !d.cenas.length ? 'disabled' : ''}>Gerar vídeo final</button>
      ${final && !final.atual ? baixar(d, final) : ''}</div>
    ${faltam.length ? html`<p class="leve mini">Para o vídeo final, complete ${faltam.length === 1 ? 'a cena' : 'as cenas'} ${lista(faltam)}.</p>` : ''}
    ${s && s.dur < d.minimo ? html`<p class="nota">Este vídeo tem ${duracao(s.dur)}. ${d.tela === 'horizontal' ? 'O YouTube só deixa pôr anúncio no meio a partir de 8 minutos.' : 'O TikTok só paga por vídeos com mais de 1 minuto.'}</p>` : ''}
    <section id="envios" class="pilha"></section>`);
  el.dataset.chave = chave;
  if (antigo) $('.tela', el).replaceWith(antigo);
  const v = $('video', el);
  $$('[data-ir]', el).forEach((b) => { b.onclick = () => { v.currentTime = +b.dataset.ir + 0.02; v.play().catch(() => {}); }; });
  if (v) { v.ontimeupdate = () => { let k = 0; s.inicios.forEach((t, i) => { if (v.currentTime >= t) k = i; }); if (k !== v.cena) { v.cena = k; $$('[data-ir]', el).forEach((b, i) => { b.setAttribute('aria-current', i === k); if (i === k) mostrarBotao(b); }); } }; }
  $$('[data-ver]', el).forEach((b) => { b.onclick = () => { qualVer[d.id] = b.dataset.ver; painelVideo(el); }; });
  $$('[data-gerar]', el).forEach((b) => { b.onclick = () => tentar(async () => {
    qualVer[d.id] = null;
    const r = await api(`historias/${d.id}/gerar`, { metodo: 'POST', corpo: { tipo: b.dataset.gerar } });
    H.d.trabalhos = r.trabalhos;
    painelVideo(el);
    vigiar();
  }); });
  const q = $('#qual-video');
  if (q) trilho(q, { itens: () => $$('button', q), atual: () => $('[aria-pressed=true]', q), escolher: (b) => b.click(), de });
  desenhado = '';
  andamento(el);
  linhaDaConferencia($('#conferencia', el));
  refazerConferencia();
  painelEnvios($('#envios', el));
}
const baixar = (d, f) => html`<a class="bt ${f.atual ? 'forte' : ''}" href="${base}historias/${d.id}/final.mp4?baixar=1" download>${icone('baixa')}Baixar vídeo final, ${mb(f.mb)}</a>`;
/** A fila de cenas acompanha o video, sem mexer na rolagem da pagina. */
const mostrarBotao = (b) => { const f = b.parentElement, x = b.offsetLeft - f.offsetLeft; if (x < f.scrollLeft || x + b.offsetWidth > f.scrollLeft + f.clientWidth) f.scrollTo({ left: x - f.clientWidth / 3, behavior: quieto.matches ? 'auto' : 'smooth' }); };
const lista = (ns) => { const x = ns.slice(0, 8), fim = ns.length > 8 ? ` e mais ${ns.length - 8}` : ''; return fim ? x.join(', ') + fim : x.length > 1 ? `${x.slice(0, -1).join(', ')} e ${x.at(-1)}` : `${x[0]}`; };

/** So a barra: chamado a cada segundo sem mexer no resto do painel. */
export function andamento(el) {
  const caixa = el && $('#andamento', el);
  if (!caixa) return;
  const ts = H.d.trabalhos.filter((t) => t.tipo in NOMES && ativo(t)), chave = ts.map((t) => t.id + t.estado).join();
  if (chave !== desenhado) {
    desenhado = chave;
    pintar(caixa, ts.map((t) => html`<div class="pilha junta" data-trabalho="${t.id}"><div class="conta"><b>${NOMES[t.tipo]}</b><span class="etapa"></span></div>
      <div class="barra" role="progressbar" aria-label="Andamento"><i></i></div><button class="bt menor quieto" data-cancelar="${t.id}">Cancelar</button></div>`));
    $$('[data-cancelar]', caixa).forEach((b) => { b.onclick = () => tentar(async () => { await api(`trabalhos/${b.dataset.cancelar}`, { metodo: 'DELETE' }); H.d.trabalhos = (await api(`historias/${H.d.id}/trabalhos`)).trabalhos; painelVideo(el); }); });
  }
  for (const t of ts) {
    const x = $(`[data-trabalho="${t.id}"]`, caixa);
    $('.etapa', x).textContent = t.parte ? `${t.etapa}, ${Math.round(t.parte * 100)}%` : t.etapa;
    $('.barra i', x).style.setProperty('--p', t.parte);
    $('.barra', x).setAttribute('aria-valuenow', Math.round(t.parte * 100));
  }
  refazerConferencia(true);
}
