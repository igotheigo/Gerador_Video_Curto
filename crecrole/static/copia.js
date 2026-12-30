// Copia de seguranca, na tela da conta: o que ha no servidor, baixar tudo, recuperar uma historia e abrir uma copia baixada.
import { $, api, base, caixa, enviar, escolherArquivos, esperar, html, icone, mb, pintar, plural, recado, tentar } from './nucleo.js';

const TARDE = 14;                                // dias sem baixar que ja merecem um aviso
const diasAtras = (ts) => Math.floor((Date.now() / 1000 - ts) / 86400);
const quando = (ts) => new Date(ts * 1000).toLocaleString('pt-BR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
const curto = (dia) => new Date(`${dia}T12:00`).toLocaleDateString('pt-BR', { day: 'numeric', month: 'long' });
const atrasada = (c) => c.historias > 0 && (!c.baixada || diasAtras(c.baixada) >= TARDE);

let lida = null;                                // { c, em }: a lista se refaz sozinha enquanto ha trabalho, e a resposta serve por 5 minutos
/** Uma linha no fim da lista de historias, so quando faz tempo que a pessoa nao baixa. */
export async function lembreteDaCopia(el) {
  if (!lida || Date.now() - lida.em > 300000) try { lida = { c: await api('copia'), em: Date.now() }; } catch { return; }
  const { c } = lida;
  if (el.isConnected && atrasada(c)) pintar(el, html`${c.baixada ? `Faz ${plural(diasAtras(c.baixada), 'dia', 'dias')} que você não baixa uma cópia das suas histórias.` : 'Você ainda não baixou uma cópia das suas histórias.'} <a href="#/conta">Baixar em Conta</a>`);
}

export async function painelCopia(el) {
  lida = null;
  const c = await tentar(() => api('copia'));
  if (!c || !el.isConnected) return;
  pintar(el, html`<h2>Cópia de segurança</h2><p class="leve">O servidor guarda uma cópia por dia, por ${c.dias} dias. Se o disco dele falhar, só vale a que você baixou.</p>
    <ul class="lista folha larga"><li><span>No servidor</span><span class="leve mini">${c.quando ? quando(c.quando) : 'A primeira sai em até uma hora'}</span></li>
      <li><span>Baixada por você</span><span class="mini ${atrasada(c) ? 'falta' : 'leve'}">${c.baixada ? quando(c.baixada) : 'Nunca'}</span></li></ul>
    <div class="linha">${c.historias ? html`<a class="bt papel" href="${base}copia.zip" download>${icone('baixa')}Baixar tudo${c.mb >= 1 ? `, ${mb(c.mb)}` : ''}</a>` : ''}<button class="bt" id="abrir-copia">${icone('sobe')}Abrir cópia baixada</button>
      ${c.guardadas.length ? html`<button class="bt" id="recuperar">Recuperar história</button>` : ''}</div>
    <p class="leve mini">Vêm os roteiros, as imagens, as gravações e os vídeos finais. Senhas e a chave do Buffer ficam de fora.</p>`);
  if ($('#recuperar', el)) $('#recuperar', el).onclick = () => recuperar(c.guardadas, el);
  $('#abrir-copia', el).onclick = () => tentar(() => abrir(el));
}

async function recuperar(guardadas, el) {
  const i = await caixa(html`<h2>Recuperar história</h2><p class="leve">Ela volta como história nova. A que está na sua lista não muda.</p>
    <ul class="lista larga">${guardadas.map((g, k) => html`<li><span>${g.titulo}<span class="mini leve bloco">${curto(g.dia)}, ${plural(g.cenas, 'cena', 'cenas')}. ${g.existe ? 'Versão de antes' : 'Apagada'}</span></span><button class="bt menor papel" data-valor="${k + 1}" aria-label="Recuperar ${g.titulo}, de ${curto(g.dia)}">Recuperar</button></li>`)}</ul>
    <div class="fim"><button class="bt" data-valor="">Fechar</button></div>`);
  if (!i) return;
  const { dia, id } = guardadas[i - 1], h = await tentar(() => api('copia/recuperar', { metodo: 'POST', corpo: { dia, id } }));
  if (h) recado(`“${h.titulo}” está na sua lista.`, false, { nome: 'Abrir', fazer: () => { location.hash = `#/h/${h.id}/cenas`; } });
  if (h && el.isConnected) painelCopia(el);
}

async function abrir(el) {
  const [f] = await escolherArquivos('.zip,application/zip');
  if (!f) return;
  const { d, fim } = esperar(html`<h2>Abrindo a cópia</h2><p id="qual" class="leve">Enviando ${f.name}</p><div class="barra" style="margin:.9rem 0"><i id="quanto"></i></div><p class="leve mini">Deixe esta página aberta até terminar.</p>`);
  let r;
  try {
    r = await enviar('copia/abrir', f, f.name, (q) => { $('#quanto', d).style.setProperty('--p', q); if (q >= 1) $('#qual', d).textContent = 'Conferindo as imagens e os vídeos…'; });
  } finally { fim(); }
  await caixa(html`<h2>${r.feitas.length ? `${plural(r.feitas.length, 'história voltou', 'histórias voltaram')}` : 'Nenhuma história voltou'}</h2>
    ${r.feitas.length ? html`<ul class="lista">${r.feitas.map((t) => html`<li><span>${t}</span></li>`)}</ul>` : ''}${r.falhas.map((t) => html`<p class="nota erro">${t}</p>`)}
    <div class="fim"><button class="bt forte" data-valor="ok">Entendi</button></div>`);
  if (el.isConnected) painelCopia(el);
}
