// Aba Cenas: lista, envio de varios arquivos e o editor de uma cena.
import { $, $$, api, base, caixa, confirmar, cru, enviar, escolherArquivos, esperar, html, icone, pintar, plural, recado, reguas, segundos, tentar } from './nucleo.js';
import { H, mudarCena, receber } from './historia.js';
import { gesto, Mola, naBorda, projetar, trilho } from './mola.js';

const VISUAIS = 'image/*,video/*', FOTOS = 'image/png,image/jpeg,image/webp,image/*', SONS = 'audio/*,video/webm,video/mp4';
const url = (arq, fim = '') => `${base}historias/${H.d.id}/midia/${arq}${fim}`;
const mini = (f) => url(f.arq, '.mini.webp');
const NOMES = { clipe: 'Clipe', poses: 'Poses', camadas: 'Fundo e personagem', imagem: 'Imagem' };
const deitada = () => H.d.tela === 'horizontal';
const CURTOS = { ...NOMES, camadas: 'Personagem' };

function miniatura(c) {
  const p = c.tipo === 'camadas' && c.personagens[0], a = c.ajustes;
  if (p?.recortado) return html`<span class="quadro">${c.fundo ? html`<img src="${mini(c.fundo)}" alt="" loading="lazy">` : ''}
    <img class="boneco" src="${url(p.arq, '.recorte.png')}" alt="" loading="lazy" style="height:${a.tam * 100}%;left:${a.x * 100}%;bottom:${(1 - a.y) * 100}%;transform:translateX(-50%) scaleX(${a.espelhar ? -1 : 1})"></span>`;
  const f = c.tipo === 'clipe' ? c.clipe : c.tipo === 'camadas' ? c.fundo || c.personagens[0] : c.imagens[0];
  return f ? html`<span class="quadro"><img src="${mini(f)}" alt="" loading="lazy"></span>` : html`<span class="quadro vazio">${icone('mais')}</span>`;
}

export function telaCenas(el) {
  const { d } = H;
  if (!d.cenas.length) {
    pintar(el, html`<div class="vazio-geral" style="padding-top:8dvh"><h2>Nenhuma cena ainda</h2><p class="leve">Escreva o roteiro primeiro. Cada linha dele vira uma cena aqui.</p><a class="bt forte" href="#/h/${d.id}/roteiro">Ir para o roteiro</a></div>`);
    return;
  }
  const faltam = d.cenas.filter((c) => c.falta).length;
  pintar(el, html`<div class="linha pontas"><h2>${faltam ? `${faltam === 1 ? 'Falta' : 'Faltam'} ${plural(faltam, 'cena', 'cenas')}` : 'Todas as cenas prontas'}</h2>
      <button class="bt papel" id="varios">${icone('sobe')}Enviar vários arquivos</button></div>
    <p class="leve mini">Dê aos arquivos o número da cena: <code>08.mp4</code>, <code>12 fundo.png</code>, <code>12 personagem.png</code>. Várias imagens com o mesmo número viram poses.</p>
    <ol class="cenas">${d.cenas.map((c, i) => html`<li><a href="#/h/${d.id}/cenas/${c.id}"><span class="num">${i + 1}</span>${miniatura(c)}
      <span><p>${c.texto}</p><span class="sob">${c.falta ? html`<span class="falta">${maiuscula(c.falta)}</span>` : html`<span>${NOMES[c.tipo]}</span>`}<span>${segundos(c.dur)}</span>
      ${c.gravacao ? html`<span>com a sua voz</span>` : ''}</span></span></a></li>`)}</ol>`);
  $('#varios').onclick = () => tentar(enviarVarios);
}
const maiuscula = (s) => s[0].toUpperCase() + s.slice(1);

const PAPEIS = { clipe: 'clipe', imagem: 'imagem', pose: 'mais uma pose', fundo: 'fundo', personagem: 'mais uma pose do personagem', personagem_novo: 'personagem', gravacao: 'gravação da sua voz' };
async function enviarVarios() {
  const arquivos = await escolherArquivos(`${VISUAIS},audio/*`, true);
  if (!arquivos.length) return;
  const plano = await api(`historias/${H.d.id}/distribuir`, { metodo: 'POST', corpo: { nomes: arquivos.map((a) => a.name) } });
  const vai = plano.filter((p) => p.cena), sobra = plano.filter((p) => !p.cena);
  const ok = await caixa(html`<h2>${vai.length ? `Enviar ${plural(vai.length, 'arquivo', 'arquivos')}?` : 'Nenhum arquivo tem lugar'}</h2>
    <ul class="lista">${vai.sort((a, b) => a.numero - b.numero).map((p) => html`<li><span>${p.nome}</span><span class="leve mini">Cena ${p.numero}, ${p.reserva ? 'fica de reserva: a cena usa o vídeo' : PAPEIS[p.papel]}</span></li>`)}</ul>
    ${sobra.length ? html`<p class="nota">Sem cena para ${sobra.map((p) => p.nome).join(', ')}. Confira o número no começo do nome.</p>` : ''}
    <div class="fim"><button class="bt" data-valor="">Cancelar</button>${vai.length ? html`<button class="bt forte" data-valor="sim">Enviar</button>` : ''}</div>`);
  if (!ok) return;
  const porNome = new Map(arquivos.map((a) => [a.name, a])), falhas = [];
  const { d, fim } = esperar(html`<h2>Enviando</h2><p id="qual" class="leve"></p><div class="barra" style="margin:.9rem 0"><i id="quanto"></i></div><p class="leve mini">Deixe esta página aberta até terminar.</p>`);
  for (const [i, p] of vai.entries()) {
    $('#qual', d).textContent = `${i + 1} de ${vai.length}: ${p.nome}`;
    try {
      receber(await enviar(`historias/${H.d.id}/cenas/${p.cena}/arquivo?papel=${p.papel}`, porNome.get(p.nome), p.nome,
        (q) => $('#quanto', d).style.setProperty('--p', (i + q) / vai.length)));
    } catch (e) { falhas.push(`${p.nome}: ${e.message}`); }
  }
  fim();
  if ($('#varios')) telaCenas($('#tela'));
  if (falhas.length) await caixa(html`<h2>${plural(falhas.length, 'arquivo não foi', 'arquivos não foram')}</h2>${falhas.map((f) => html`<p class="nota erro">${f}</p>`)}<div class="fim"><button class="bt forte" data-valor="ok">Entendi</button></div>`);
  else recado(`${plural(vai.length, 'arquivo enviado', 'arquivos enviados')}.`);
}

// ------------------------------------------------------------------ editor de uma cena

let aberta = null;             // { el, cid }
const cenaAtual = () => H.d.cenas.find((c) => c.id === aberta.cid);

export function telaCena(el, cid) {
  aberta = { el, cid };
  if (!cenaAtual()) { location.replace(`#/h/${H.d.id}/cenas`); return; }
  const teclas = (e) => {
    if (e.target.closest('input, textarea, select, dialog')) return;
    const b = $(e.key === 'ArrowLeft' ? '#antes' : e.key === 'ArrowRight' ? '#depois' : '#nada');
    if (b?.href) location.hash = b.hash;
  };
  addEventListener('keydown', teclas);
  H.aoSair.push(() => { removeEventListener('keydown', teclas); aberta = null; pararGravacao(true); clearInterval(girando); });
  desenhar();
}

export function personagemPronto() {
  if (aberta && cenaAtual()?.tipo === 'camadas') desenhar();
}

const CAMERAS = [['auto', 'Automática'], ['aproxima', 'Aproxima'], ['afasta', 'Afasta'], ['direita', 'Passeia para a direita'], ['esquerda', 'Passeia para a esquerda'], ['parada', 'Parada']];
let MOVIMENTOS = null, girando = null;

async function desenhar() {
  if (!MOVIMENTOS) MOVIMENTOS = (await tentar(() => api('vozes')))?.movimentos || {};
  if (!aberta) return;
  const de = $('#tipos')?.molas;
  const { d } = H, c = cenaAtual(), i = d.cenas.indexOf(c), a = c.ajustes, tipo = c.tipo || 'imagem';
  const vizinha = (n, id, nome, ic) => d.cenas[n] ? html`<a class="bt quieto" id="${id}" href="#/h/${d.id}/cenas/${d.cenas[n].id}" aria-label="${nome}">${icone(ic)}</a>` : html`<span class="bt quieto" style="visibility:hidden">${icone(ic)}</span>`;
  pintar(aberta.el, html`<div class="cena-topo">${vizinha(i - 1, 'antes', 'Cena anterior', 'volta')}<h2>Cena ${i + 1} de ${d.cenas.length}</h2>${vizinha(i + 1, 'depois', 'Próxima cena', 'frente')}</div>
    <div class="editor"><div class="pilha junta"><div class="palco" id="palco"></div><p id="dica" class="leve mini" style="text-align:center"></p></div>
    <div class="pilha">
      <p class="frase">${c.falas.map((f, k) => html`${k ? ' ' : ''}${f.quem ? html`<b>${f.quem}: </b>` : ''}${f.texto}${f.marcas.map(([t, v]) => html` <mark>${rotulo(t, v)}</mark>`)}`)} <span class="leve mini">${segundos(c.dur)}</span></p>
      <fieldset><legend class="so-leitor">O que vai nesta cena</legend><div class="trilho" id="tipos">${Object.entries(CURTOS).map(([t, nome]) => html`<label><input type="radio" name="tipo" value="${t}" ${t === tipo ? cru('checked') : ''}>${nome}</label>`)}</div></fieldset>
      <div id="partes" class="pilha folha">${PARTES[tipo](c, a)}</div>
      ${gravacao(c)}
    </div></div>`);
  montarPalco(c, tipo);
  ligar(c, tipo);
  reguas(aberta.el);
  dispatchEvent(new Event('scroll'));                     // o nome pequeno da barra confere se o grande esta a vista
  moverTipos(de);
}
function moverTipos(de) {
  const t = $('#tipos');
  trilho(t, { itens: () => $$('label', t), atual: () => $('label:has(:checked)', t), escolher: (l) => $('input', l).click(), de });
}
const rotulo = (t, v) => t === 'som' ? `som: ${v}` : t === 'pausa' ? `pausa de ${segundos(v)}` : t === 'tremor' ? (v > 1 ? 'tremor forte' : v < 1 ? 'tremor leve' : 'tremor') : 'troca de pose';

const seletor = (campo, nome, itens, atual) => html`<label class="campo"><span>${nome}</span><select data-ajuste="${campo}">${itens.map(([v, t]) => html`<option value="${v}" ${v === atual ? cru('selected') : ''}>${t}</option>`)}</select></label>`;
const regua = (campo, nome, valor, min, max, passo, diz) => html`<label class="campo"><span>${nome}: <data>${diz(valor)}</data></span><input type="range" data-ajuste="${campo}" min="${min}" max="${max}" step="${passo}" value="${valor}"></label>`;
const marca = (campo, nome, valor) => html`<label class="marca"><input type="checkbox" data-ajuste="${campo}" ${valor ? cru('checked') : ''}>${nome}</label>`;
const pct = (v) => `${Math.round(v * 100)}%`;
const DIZ = { tam: pct, inicio: (v) => segundos(v), repetir: (v) => +v ? `${v} por segundo` : 'uma vez só' };

const botaoEnviar = (papel, texto, forte = true) => html`<button class="bt ${forte ? 'forte' : ''}" data-enviar="${papel}">${icone('sobe')}${texto}</button>`;
const arquivo = (f, nome) => html`<li><span>${nome}: ${f.nome}</span><button class="bt quieto menor" data-tirar="${f.arq}" aria-label="Tirar ${f.nome}">${icone('lixo')}</button></li>`;
const poses = (lista, campo) => html`<ol class="poses" data-lista="${campo}">${lista.map((f, i) => html`<li><span class="quadro"><img src="${f.recortado ? url(f.arq, '.recorte.png') : mini(f)}" alt="Pose ${i + 1}: ${f.nome}"></span>
  <span class="acoes"><button data-move="${i},-1" ${i ? '' : cru('disabled')} aria-label="Pose ${i + 1} para antes">${icone('volta')}</button><button data-tirar="${f.arq}" aria-label="Tirar pose ${i + 1}">${icone('lixo')}</button>
  <button data-move="${i},1" ${i < lista.length - 1 ? '' : cru('disabled')} aria-label="Pose ${i + 1} para depois">${icone('frente')}</button></span></li>`)}</ol>`;

const PARTES = {
  imagem: (c, a) => html`<div class="linha">${botaoEnviar('imagem', c.imagens[0] ? 'Trocar imagem' : 'Enviar imagem', !c.imagens[0])}</div>
    ${c.imagens[0] ? html`${seletor('camera', 'Câmera', CAMERAS, a.camera)}${deitada() ? '' : html`<p class="nota">Imagem parada com zoom conta como slideshow para o Instagram e o Facebook. Nas cenas principais, prefira clipe, poses ou personagem.</p>`}` : ''}`,
  poses: (c, a) => html`${c.imagens.length ? poses(c.imagens, 'imagens') : ''}<div class="linha">${botaoEnviar('pose', c.imagens.length ? 'Mais uma pose' : 'Enviar poses', c.imagens.length < 2)}</div>
    ${c.imagens.length > 1 ? html`${regua('repetir', 'Repetir as poses', a.repetir, 0, 12, 1, DIZ.repetir)}${seletor('camera', 'Câmera', CAMERAS, a.camera)}` : html`<p class="leve">Envie duas ou mais imagens do mesmo lugar: arco abaixado, arco puxado, flecha disparada.</p>`}`,
  camadas: (c, a) => html`<div class="linha">${botaoEnviar('personagem', c.personagens.length ? 'Outra pose do personagem' : 'Enviar personagem', !c.personagens.length)}${botaoEnviar('fundo', c.fundo ? 'Trocar fundo' : 'Enviar fundo', !c.fundo)}</div>
    ${c.fundo ? html`<ul class="lista">${arquivo(c.fundo, 'Fundo')}</ul>` : ''}
    ${c.personagens.length ? html`${poses(c.personagens, 'personagens')}
      ${seletor('mov', 'Movimento', Object.entries(MOVIMENTOS), a.mov)}${regua('tam', 'Altura', a.tam, 0.1, 1.8, 0.01, DIZ.tam)}
      ${c.personagens.length > 1 ? regua('repetir', 'Repetir as poses', a.repetir, 0, 12, 1, DIZ.repetir) : ''}
      <div class="linha">${marca('espelhar', 'Virar para o outro lado', a.espelhar)}${marca('sombra', 'Sombra no chão', a.sombra)}</div>` : html`<p class="leve">O recorte é automático. Funciona melhor com o personagem inteiro, sobre um fundo liso.</p>`}`,
  clipe: (c, a) => html`<div class="linha">${botaoEnviar('clipe', c.clipe ? 'Trocar clipe' : 'Enviar clipe', !c.clipe)}</div>
    ${c.clipe ? html`<ul class="lista">${arquivo(c.clipe, 'Clipe')}</ul><p class="leve">${sobreClipe(c)}</p>
      ${c.clipe.dur > 1 ? regua('inicio', 'Começar em', Math.min(a.inicio, c.clipe.dur - 0.5), 0, Math.max(0.1, c.clipe.dur - 0.5).toFixed(1), 0.1, DIZ.inicio) : ''}
      ${c.clipe.audio ? marca('som_clipe', 'Manter o som do clipe, baixinho', a.som_clipe) : ''}` : html`<p class="leve">${deitada() ? 'Vídeo em pé também serve: eu corto para preencher a tela.' : 'Vídeo deitado também serve: eu corto para ficar em pé.'}</p>`}`,
};
function sobreClipe(c) {
  const sobra = c.clipe.dur - c.ajustes.inicio;
  if (sobra >= c.dur) return `O clipe tem ${segundos(c.clipe.dur)}. Uso os primeiros ${segundos(c.dur)} a partir do começo escolhido.`;
  return sobra * 1.6 >= c.dur ? `O clipe tem ${segundos(c.clipe.dur)} e a cena, ${segundos(c.dur)}. Ele vai passar um pouco mais devagar.`
    : `O clipe tem ${segundos(c.clipe.dur)} e a cena, ${segundos(c.dur)}. Ele vai passar mais devagar e parar no último quadro.`;
}

function gravacao(c) {
  const modo = H.d.voz.modo === 'gravacao';
  if (!modo && !c.gravacao) return '';
  return html`<section class="pilha junta folha"><h3>Sua voz nesta cena</h3>
    ${modo ? '' : html`<p class="nota">Esta gravação está guardada, mas não é usada: a narração está em outro modo, em Voz e som.</p>`}
    ${c.gravacao ? html`<audio controls preload="none" src="${url(c.gravacao.arq)}" style="width:100%"></audio>` : html`<p class="leve">Sem gravação, uso a voz do narrador.</p>`}
    <div class="linha">${podeGravar() ? html`<button class="bt ${c.gravacao ? '' : 'forte'}" id="gravar">${icone('microfone')}${c.gravacao ? 'Gravar de novo' : 'Gravar'}</button>` : ''}
      ${botaoEnviar('gravacao', c.gravacao ? 'Trocar áudio' : 'Enviar áudio', !podeGravar() && !c.gravacao)}
      ${c.gravacao ? html`<button class="bt quieto" data-tirar="${c.gravacao.arq}">${icone('lixo')}Tirar</button>` : ''}</div>
    ${podeGravar() ? '' : html`<p class="leve mini">Para gravar direto nesta página, o navegador exige endereço https. Por aqui, grave com o gravador do celular e envie o áudio.</p>`}</section>`;
}
const podeGravar = () => window.isSecureContext && !!navigator.mediaDevices?.getUserMedia && 'MediaRecorder' in window;

// ---- palco: mostra como a cena fica e deixa arrastar

/** A imagem sobra para algum lado da tela: vale deixar a pessoa escolher a parte que aparece. */
const naoCabe = (f) => Math.abs((deitada() ? f.h / f.w : f.w / f.h) - 9 / 16) > 0.03;

function montarPalco(c, tipo) {
  clearInterval(girando);
  const p = $('#palco'), a = c.ajustes, dica = $('#dica'), foco = `object-position:${a.foco[0] * 100}% ${a.foco[1] * 100}%`;
  p.classList.remove('arrasta');
  dica.textContent = '';
  const vazio = (t) => pintar(p, html`<div class="centro"><p>${t}</p></div>`);
  if (tipo === 'clipe') {
    if (!c.clipe) return vazio('O clipe aparece aqui.');
    pintar(p, html`<video muted loop playsinline autoplay poster="${mini(c.clipe)}" src="${url(c.clipe.arq)}#t=${a.inicio}" style="${foco}"></video>`);
    if (naoCabe(c.clipe)) enquadrar(p, c, $('video', p), c.clipe);
  } else if (tipo === 'camadas') {
    const f = c.personagens.map((x) => (x.recortado ? url(x.arq, '.recorte.png') : null)), prontos = f.filter(Boolean);
    pintar(p, html`${c.fundo ? html`<img class="cheia" src="${url(c.fundo.arq)}" alt="" draggable="false" style="${foco}">` : ''}
      ${prontos.length ? html`<img class="boneco" src="${prontos[0]}" alt="Personagem" draggable="false">` : c.personagens.length || c.fundo ? '' : html`<div class="centro"><p>O fundo e o personagem aparecem aqui.</p></div>`}
      ${f.length > prontos.length ? html`<div class="aviso-palco">Recortando o personagem…</div>` : ''}`);
    const b = $('.boneco', p);
    if (b) { posicionar(b, a); arrastar(p, b, c); dica.textContent = 'Arraste o personagem para o lugar.'; girarPoses(b, prontos, a.repetir); }
  } else {
    if (!c.imagens.length) return vazio(tipo === 'poses' ? 'As poses aparecem aqui.' : 'A imagem aparece aqui.');
    pintar(p, html`<img class="cheia" src="${url(c.imagens[0].arq)}" alt="" draggable="false" style="${foco}">`);
    const f = c.imagens[0];
    if (naoCabe(f)) enquadrar(p, c, $('img', p), f);
    if (tipo === 'poses') girarPoses($('img', p), c.imagens.map((x) => url(x.arq)), a.repetir);
  }
}
function girarPoses(img, fotos, vezes) {
  if (fotos.length < 2 || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  fotos.forEach((f) => { new Image().src = f; });
  let k = 0;
  girando = setInterval(() => { img.src = fotos[++k % fotos.length]; }, +vezes ? 1000 / vezes : 1100);
}
function posicionar(b, a) {
  Object.assign(b.style, { height: `${a.tam * 100}%`, left: `${a.x * 100}%`, bottom: `${(1 - a.y) * 100}%`, transform: `translateX(-50%) scaleX(${a.espelhar ? -1 : 1})` });
}
/** O personagem segue o dedo de onde foi pego. Perto do limite ele resiste; ao soltar fora dele, volta (cap. 2, 5 e 9). */
function arrastar(p, b, c) {
  const r = () => p.getBoundingClientRect(), mostra = () => posicionar(b, { ...cenaAtual().ajustes, x: x.valor / p.offsetWidth, y: y.valor / p.offsetHeight });
  const x = new Mola(() => mostra()), y = new Mola(() => mostra());          // um eixo nao espera o outro
  const lado = { x: [-0.3, 1.3], y: [0.1, 1.6] }, limite = (v, [m, M], t) => Math.min(M * t, Math.max(m * t, v));
  let x0, y0;
  Object.assign(x, { valor: c.ajustes.x * p.offsetWidth }); Object.assign(y, { valor: c.ajustes.y * p.offsetHeight });
  gesto(b, {
    comecar: () => { if (!x.andando && !y.andando) { const a = cenaAtual().ajustes; x.valor = a.x * r().width; y.valor = a.y * r().height; } x0 = x.valor; y0 = y.valor; x.por(x0); y.por(y0); },
    mover: (dx, dy) => { const { width: w, height: h } = r(); x.por(naBorda(x0 + dx, lado.x[0] * w, lado.x[1] * w, w)); y.por(naBorda(y0 + dy, lado.y[0] * h, lado.y[1] * h, h)); },
    soltar: (v) => {
      const { width: w, height: h } = r(), a = cenaAtual().ajustes, fx = limite(x.valor, lado.x, w), fy = limite(y.valor, lado.y, h);
      if (fx !== x.valor) x.ir(fx, { amort: 0.8, resp: 0.3, vel: v.x });
      if (fy !== y.valor) y.ir(fy, { amort: 0.8, resp: 0.3, vel: v.y });
      Object.assign(a, { x: fx / w, y: fy / h });
      salvar(c.id, { x: a.x, y: a.y });
    },
  });
}
/** Imagem ou video maior que a tela: arrastar escolhe a parte que aparece. Um empurrao desliza ate onde iria parar (cap. 6). */
function enquadrar(p, c, el, f) {
  p.classList.add('arrasta');
  $('#dica').textContent = 'Arraste para escolher o que aparece.';
  const sobra = () => { const { width: w, height: h } = p.getBoundingClientRect(), e = Math.max(w / f.w, h / f.h); return { w, h, x: Math.max(0, f.w * e - w), y: Math.max(0, f.h * e - h) }; };
  const parte = (v, s) => (s > 2 ? Math.min(1, Math.max(0, -v / s)) : 0.5), alem = (v, s) => (v > 0 ? v : v < -s ? v + s : 0);
  const mostra = () => { const s = sobra(); el.style.objectPosition = `${parte(x.valor, s.x) * 100}% ${parte(y.valor, s.y) * 100}%`; el.style.transform = `translate(${alem(x.valor, s.x)}px, ${alem(y.valor, s.y)}px)`; };
  const x = new Mola(() => mostra()), y = new Mola(() => mostra());
  let x0, y0;
  p.quadro = {
    comecar: () => { const s = sobra(), [fx, fy] = cenaAtual().ajustes.foco; if (!x.andando && !y.andando) { x.valor = -fx * s.x; y.valor = -fy * s.y; } x0 = x.valor; y0 = y.valor; x.por(x0); y.por(y0); },
    mover: (dx, dy) => { const s = sobra(); x.por(naBorda(x0 + dx, -s.x, 0, s.w)); y.por(naBorda(y0 + dy, -s.y, 0, s.h)); },
    soltar: (v) => {
      const s = sobra(), a = cenaAtual().ajustes, para = (m, vel, t) => Math.min(0, Math.max(-t, m.valor + projetar(vel, 0.99))), fx = para(x, v.x, s.x), fy = para(y, v.y, s.y), fora = (m, t) => m.valor > 0 || m.valor < -t;
      x.ir(fx, { amort: fora(x, s.x) ? 0.8 : 1, resp: 0.35, vel: v.x });
      y.ir(fy, { amort: fora(y, s.y) ? 0.8 : 1, resp: 0.35, vel: v.y });
      a.foco = [s.x > 2 ? parte(fx, s.x) : a.foco[0], s.y > 2 ? parte(fy, s.y) : a.foco[1]];
      salvar(c.id, { foco: a.foco });
    },
  };
  if (p.ligado) return;                                   // o palco e refeito por dentro; o gesto fica
  p.ligado = true;
  gesto(p, { vale: () => p.classList.contains('arrasta'), comecar: () => p.quadro.comecar(), mover: (...m) => p.quadro.mover(...m), soltar: (v) => p.quadro.soltar(v) });
}
const salvar = (cid, ajustes) => tentar(() => mudarCena(cid, { ajustes }));

function ligar(c, tipo) {
  const el = aberta.el, caminho = `historias/${H.d.id}/cenas/${c.id}/arquivo`;
  $$('[name=tipo]', el).forEach((r) => { r.onchange = () => { moverTipos(); tentar(async () => { await mudarCena(c.id, { tipo: r.value }); desenhar(); }); }; });
  $$('[data-ajuste]', el).forEach((x) => {
    const campo = x.dataset.ajuste, ler = () => x.type === 'checkbox' ? x.checked : x.type === 'range' ? +x.value : x.value;
    if (x.type === 'range') x.oninput = () => { const a = cenaAtual().ajustes, b = $('.boneco'); $('data', x.parentElement).textContent = DIZ[campo](x.value); a[campo] = +x.value; if (b) posicionar(b, a); };
    x.onchange = async () => { await salvar(c.id, { [campo]: ler() }); const n = aberta?.cid === c.id && cenaAtual(); if (!n) return; if (['repetir', 'espelhar', 'inicio'].includes(campo)) montarPalco(n, tipo); if (campo === 'inicio') desenhar(); };
  });
  $$('[data-enviar]', el).forEach((b) => { b.onclick = () => tentar(async () => {
    const papel = b.dataset.enviar, varios = papel === 'pose' || papel === 'personagem';
    const fs = await escolherArquivos(papel === 'clipe' ? 'video/*' : papel === 'gravacao' ? SONS : FOTOS, varios);
    if (!fs.length) return;
    const texto = cru(b.innerHTML);
    b.disabled = true;
    try {
      fs.sort((x, y) => x.name.localeCompare(y.name, 'pt-BR', { numeric: true }));
      for (const [i, f] of fs.entries()) receber(await enviar(`${caminho}?papel=${papel}`, f, f.name, (q) => { b.textContent = q < 1 ? `Enviando ${Math.round((i + q) / fs.length * 100)}%` : 'Conferindo…'; }));
    } finally { if (b.isConnected) { b.disabled = false; pintar(b, texto); } if (aberta?.cid === c.id) desenhar(); }
  }); });
  $$('[data-tirar]', el).forEach((b) => { b.onclick = async () => {
    if (!await confirmar('Apagar este arquivo?', 'Ele sai da cena e do servidor. O original continua no seu aparelho.', 'Apagar arquivo')) return;
    tentar(async () => { receber(await api(`${caminho}/${b.dataset.tirar}`, { metodo: 'DELETE' })); if (aberta) desenhar(); });
  }; });
  $$('[data-move]', el).forEach((b) => { b.onclick = () => tentar(async () => {
    const campo = b.closest('[data-lista]').dataset.lista, ordem = c[campo].map((f) => f.arq), [i, para] = b.dataset.move.split(',').map(Number);
    ordem.splice(i + para, 0, ...ordem.splice(i, 1));
    await mudarCena(c.id, { [`ordem_${campo}`]: ordem });
    desenhar();
  }); });
  if ($('#gravar', el)) $('#gravar', el).onclick = (e) => tentar(() => gravar(c, e.currentTarget, caminho));
}

// ---- gravar pelo microfone (so com https)

let gravador = null;
async function gravar(c, botao, caminho) {
  if (gravador) { gravador.stop(); return; }
  let fluxo;
  try { fluxo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true, autoGainControl: false } }); } catch { throw new Error('O navegador não liberou o microfone. Libere nas permissões da página e tente de novo.'); }
  const partes = [];
  gravador = new MediaRecorder(fluxo);
  gravador.ondataavailable = (e) => e.data.size && partes.push(e.data);
  gravador.onstop = () => {
    fluxo.getTracks().forEach((t) => t.stop());
    const g = gravador;
    gravador = null;
    if (g.descartar) return;
    const ext = /mp4/.test(g.mimeType) ? 'm4a' : /ogg/.test(g.mimeType) ? 'ogg' : 'webm';
    tentar(async () => { receber(await enviar(`${caminho}?papel=gravacao`, new Blob(partes, { type: g.mimeType }), `gravacao.${ext}`)); if (aberta?.cid === c.id) desenhar(); });
  };
  gravador.start();
  pintar(botao, html`${icone('para')}Parar e guardar`);
  botao.insertAdjacentHTML('afterend', '<b class="gravando" role="status">Gravando. Leia a frase da cena.</b>');
}
function pararGravacao(descartar) {
  if (gravador) { gravador.descartar = descartar; gravador.stop(); }
}
