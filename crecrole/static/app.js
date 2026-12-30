// Rotas: "#/" = as historias; "#/h/<id>/<aba>[/<cena>]" = uma historia; "#/conta" = senha, aparencia e pessoas; "#/redes" = Buffer.
import { $, api, html, icone, PASSARO, pintar, tentar, recado, limparRecados, caixa, plural, minutos, base } from './nucleo.js';
import { abrirHistoria, sairDaHistoria } from './historia.js';
import { eu, porta } from './entrada.js';
import { telaConta } from './conta.js';
import { telaRedes } from './redes.js';
import { dia } from './agendar.js';
import { lembreteDaCopia } from './copia.js';
import { chegar } from './mola.js';

const app = $('#app');
let relogio, fundura = 0;

try { document.documentElement.classList.toggle('solido', localStorage.solido === '1'); } catch { /* navegador sem memoria */ }

/** Entrar mais fundo vem da direita; voltar vem da esquerda. Sempre o caminho contrario (cap. 7). */
async function rota() {
  clearTimeout(relogio);
  const [, tela, id, aba, extra] = location.hash.split('/'), funda = tela === 'h' && id ? 1 : tela === 'conta' ? 1 : tela === 'redes' ? 2 : 0;
  const lado = Math.sign(funda - fundura);
  fundura = funda;
  if (tela === 'h' && id) {
    try { await abrirHistoria(app, id, aba || 'roteiro', extra, lado); } catch (e) { recado(e.message, true); if (e.codigo === 404) location.hash = '#/'; else falhou(e); }
  } else {
    await sairDaHistoria();
    document.title = 'Crecrole';
    if (tela === 'conta') await telaConta(app); else if (tela === 'redes' && eu.admin) await telaRedes(app); else await historias();
    if (lado) { scrollTo(0, 0); chegar($('.corpo', app), lado); }
  }
  rolar();
}

/** O vidro da barra e o nome pequeno aparecem conforme a pagina rola, sem salto. */
function rolar() {
  const alto = $('.alto', app), titulo = $('.corpo h1, #titulo-historia, .cena-topo h2', app);
  if (!alto) return;
  const de0a1 = (v) => Math.min(1, Math.max(0, v));
  alto.style.setProperty('--rolou', de0a1(scrollY / 18));
  alto.style.setProperty('--nome', titulo ? de0a1((alto.offsetHeight - titulo.getBoundingClientRect().bottom + 6) / 14) : 1);
}
addEventListener('scroll', rolar, { passive: true });

function falhou(e, denovo = rota) {
  pintar(app, html`<div class="corpo"><div class="vazio-geral"><h2>Não deu para abrir</h2><p class="leve">${e.message}</p><button class="bt forte" id="denovo">Tentar de novo</button></div></div>`);
  $('#denovo').onclick = denovo;
}

const situacao = (h) => `${h.tela === 'horizontal' ? 'Horizontal. ' : ''}${andar(h)}`;
function andar(h) {
  const t = h.trabalhos[0];
  if (t) return t.estado === 'espera' ? 'Na fila' : `${t.etapa}…`;
  if (!h.cenas) return 'Sem roteiro ainda';
  if (h.agendada) return h.agendada * 1000 > Date.now() ? `Sai ${dia(h.agendada)}` : 'Conferir postagem';
  if (h.saidas.final?.atual) return `Vídeo pronto, ${minutos(h.saidas.final.dur)}`;
  return h.faltam ? `${plural(h.cenas, 'cena', 'cenas')}, ${h.faltam === 1 ? 'falta' : 'faltam'} ${h.faltam}` : `${plural(h.cenas, 'cena', 'cenas')}, falta gerar`;
}

async function historias() {
  let lista;
  try { lista = await api('historias'); } catch (e) { return falhou(e); }
  if (['h', 'conta'].includes(location.hash.split('/')[1])) return;
  pintar(app, html`<header class="alto"><span><img class="casa" src="s/icone.svg" alt=""></span><span class="nome">Histórias</span>
      <span>${lista.length ? html`<button class="bt papel redondo" id="nova" aria-label="Nova história">${icone('mais')}</button>` : ''}<a class="bt eu" href="#/conta" aria-label="Conta de ${eu.nome}">${[...eu.nome][0].toUpperCase()}</a></span></header>
    <div class="corpo">${lista.length ? html`<h1>Histórias</h1><ul class="historias">${lista.map((h) => html`<li><a class="historia cor-${h.cor}" href="#/h/${h.id}/${h.cenas ? 'cenas' : 'roteiro'}">
        <span class="capa">${h.capa ? html`<img src="${base}historias/${h.id}/midia/${h.capa}.mini.webp" alt="" loading="lazy" draggable="false">` : PASSARO}</span>
        <strong>${h.titulo}</strong><small class="leve">${situacao(h)}</small></a></li>`)}</ul><p class="leve mini lembrete-copia"></p>`
      : html`<div class="vazio-geral"><img class="marca-casa" src="s/icone.svg" alt=""><h1>Sua primeira história</h1><p class="leve">Você escreve o roteiro e envia as imagens. O Crecrole narra, legenda e monta o vídeo.</p>
        <button class="bt forte" id="nova">Escrever história</button></div>`}</div>`);
  $('#nova').onclick = nova;
  if (lista.length) lembreteDaCopia($('.lembrete-copia'));
  if (lista.some((h) => h.trabalhos.length)) relogio = setTimeout(async () => { await historias(); rolar(); }, 2500);
}

async function nova() {
  let tela = 'vertical';
  const titulo = await caixa(html`<h2>Nova história</h2><label class="campo"><span>Título</span>
    <input type="text" id="titulo" maxlength="80" autocomplete="off" autocapitalize="sentences" enterkeyhint="done"></label>
    <fieldset class="opcoes telas"><legend class="so-leitor">Formato do vídeo</legend>
      <label><b>Vertical</b><span>Vídeo curto, para TikTok, Shorts, Reels e Kwai.</span><input type="radio" name="tela" value="vertical" checked></label>
      <label><b>Horizontal</b><span>Vídeo longo, de 8 minutos ou mais, para o YouTube.</span><input type="radio" name="tela" value="horizontal"></label></fieldset>
    <div class="fim"><button class="bt" data-valor="">Cancelar</button><button class="bt forte" id="criar">Criar história</button></div>`, (d, fechar) => {
    const i = $('#titulo', d), fim = () => { tela = $('[name=tela]:checked', d).value; fechar(i.value.trim() || 'Sem título'); };
    i.focus();
    i.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); fim(); } };
    $('#criar', d).onclick = fim;
  });
  if (!titulo) return;
  const h = await tentar(() => api('historias', { metodo: 'POST', corpo: { titulo, tela } }));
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
