// Rotas: "#/" = varal com as historias; "#/h/<id>/<aba>[/<cena>]" = uma historia; "#/conta" = senha e pessoas.
import { $, api, GRAVURA, html, icone, pintar, tentar, recado, limparRecados, caixa, plural, minutos, base } from './nucleo.js';
import { abrirHistoria, sairDaHistoria } from './historia.js';
import { eu, porta } from './entrada.js';
import { telaConta } from './conta.js';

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
    await (tela === 'conta' ? telaConta(app) : varal());
  }
}

function falhou(e, denovo = rota) {
  pintar(app, html`<div class="corpo pilha"><h2>Não deu para abrir</h2><p>${e.message}</p><p><button class="bt" id="denovo">Tentar de novo</button></p></div>`);
  $('#denovo').onclick = denovo;
}

function situacao(h) {
  const t = h.trabalhos[0];
  if (t) return t.estado === 'espera' ? 'Na fila' : `${t.etapa}…`;
  if (!h.cenas) return 'Sem roteiro ainda';
  if (h.saidas.final?.atual) return `Vídeo pronto, ${minutos(h.saidas.final.dur)}`;
  return h.faltam ? `${plural(h.cenas, 'cena', 'cenas')}, ${h.faltam === 1 ? 'falta' : 'faltam'} ${h.faltam}` : `${plural(h.cenas, 'cena', 'cenas')}, falta gerar`;
}

async function varal() {
  let lista;
  try { lista = await api('historias'); } catch (e) { return falhou(e); }
  if (location.hash.split('/')[1]) return;
  pintar(app, html`<header class="topo"><div class="marca-casa"><img src="s/icone.svg" alt=""><h1>Crecrole</h1></div>
      <a class="bt quieto eu" href="#/conta" aria-label="Conta de ${eu.nome}">${icone('pessoa')}<span>${eu.nome}</span></a></header>
    <ul class="varal">
      <li><button class="folheto novo" id="nova">${icone('mais')}<strong>${lista.length ? 'Nova história' : 'Escreva a primeira história'}</strong></button></li>
      ${lista.map((h) => html`<li><a class="folheto cor-${h.cor}" href="#/h/${h.id}/${h.cenas ? 'cenas' : 'roteiro'}">
        <strong>${h.titulo}</strong>
        <span class="gravura">${h.capa ? html`<img src="${base}historias/${h.id}/midia/${h.capa}.mini.webp" alt="" loading="lazy">` : GRAVURA}</span>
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

addEventListener('fora', () => porta().catch((e) => recado(e.message, true)));      // a sessao acabou no meio do uso
addEventListener('dentro', () => { if ($('#denovo')) rota(); });
async function comecar() {
  try { await porta(); } catch (e) { falhou(e, comecar); return; }
  addEventListener('hashchange', () => { limparRecados(); rota(); });
  rota();
}
comecar();
