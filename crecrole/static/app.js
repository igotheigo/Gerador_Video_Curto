// Rotas: "#/" = varal com as historias; "#/h/<id>/<aba>[/<cena>]" = uma historia.
import { $, api, html, icone, pintar, tentar, recado, limparRecados, caixa, plural, minutos, base } from './nucleo.js';
import { abrirHistoria, sairDaHistoria } from './historia.js';

const app = $('#app');
let relogio;

async function rota() {
  clearTimeout(relogio);
  const [, tela, id, aba, extra] = location.hash.split('/');
  if (tela === 'h' && id) {
    document.body.className = '';
    try { await abrirHistoria(app, id, aba || 'roteiro', extra); } catch (e) { recado(e.message, true); if (e.codigo === 404) location.hash = '#/'; else falhou(e); }
  } else {
    await sairDaHistoria();
    document.title = 'Crecrole';
    document.body.className = '';
    await varal();
  }
}

function falhou(e) {
  pintar(app, html`<div class="corpo pilha"><h2>Não deu para abrir</h2><p>${e.message}</p><p><button class="bt" id="denovo">Tentar de novo</button></p></div>`);
  $('#denovo').onclick = rota;
}

function situacao(h) {
  const t = h.trabalhos[0];
  if (t) return t.estado === 'espera' ? 'Na fila' : `${t.etapa}…`;
  if (!h.cenas) return 'Sem roteiro ainda';
  if (h.saidas.final?.atual) return `Vídeo pronto, ${minutos(h.saidas.final.dur)}`;
  return h.faltam ? `${plural(h.cenas, 'cena', 'cenas')}, ${h.faltam === 1 ? 'falta' : 'faltam'} ${h.faltam}` : `${plural(h.cenas, 'cena', 'cenas')}, falta gerar`;
}

const SEM_CAPA = html`<svg viewBox="0 0 200 220" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><g fill="none" stroke="#17203b" stroke-width="5" stroke-linecap="round">
  <path d="M-5 176c40-10 80 6 120-2s60-8 95 0M20 192h34M88 196h40M150 190h30M60 208h50M140 208h40"/><circle cx="146" cy="50" r="20" fill="#17203b"/>
  <path d="M146 18v-8M146 90v-8M114 50h-8M186 50h-8M123 27l-6-6M169 27l6-6M123 73l-6 6M169 73l6 6"/>
  <path stroke-width="17" d="M66 172V74M66 128h-24q-8 0-8-8V98M66 112h22q9 0 9-9V88"/></g><path fill="none" stroke-width="2.6" stroke-dasharray="7 8" stroke-linecap="round" d="M62 168V76M70 168V76" style="stroke:var(--papel)"/></svg>`;

async function varal() {
  let lista;
  try { lista = await api('historias'); } catch (e) { return falhou(e); }
  if (location.hash.split('/')[1] === 'h') return;
  pintar(app, html`<header class="topo"><div class="marca-casa"><img src="s/icone.svg" alt=""><h1>Crecrole</h1></div></header>
    <ul class="varal">
      <li><button class="folheto novo" id="nova">${icone('mais')}<strong>${lista.length ? 'Nova história' : 'Escreva a primeira história'}</strong></button></li>
      ${lista.map((h) => html`<li><a class="folheto cor-${h.cor}" href="#/h/${h.id}/${h.cenas ? 'cenas' : 'roteiro'}">
        <strong>${h.titulo}</strong>
        <span class="gravura">${h.capa ? html`<img src="${base}historias/${h.id}/midia/${h.capa}.mini.webp" alt="" loading="lazy">` : SEM_CAPA}</span>
        <small>${situacao(h)}</small></a></li>`)}
    </ul>`);
  $('#nova').onclick = nova;
  if (lista.some((h) => h.trabalhos.length)) relogio = setTimeout(varal, 2500);
}

async function nova() {
  const titulo = await caixa(html`<h2>Nova história</h2><label class="campo"><span>Título</span>
    <input type="text" id="titulo" maxlength="80" autocomplete="off" enterkeyhint="done"></label>
    <div class="fim"><button class="bt quieto" data-valor="">Voltar</button><button class="bt forte" id="criar">Criar história</button></div>`, (d) => {
    const i = $('#titulo', d), fim = () => d.close(i.value.trim() || 'Sem título');
    i.focus();
    i.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); fim(); } };
    $('#criar', d).onclick = fim;
  });
  if (!titulo) return;
  const h = await tentar(() => api('historias', { metodo: 'POST', corpo: { titulo } }));
  if (h) location.hash = `#/h/${h.id}/roteiro`;
}

addEventListener('hashchange', () => { limparRecados(); rota(); });
rota();
