// Aba Voz e som: quem narra, personagens, nomes dificeis, musica, efeitos e legenda.
import { $, $$, api, base, confirmar, cru, enviar, escolherArquivos, html, icone, minutos, pintar, recado, reguas, tentar, tocar } from './nucleo.js';
import { H, mudar } from './historia.js';
import { listaDeSons } from './efeitos.js';

let dados = null;
const GRUPOS = [['local', 'Do servidor, livres para uso comercial'], ['edge', 'Microsoft Edge'], ['outras', 'Microsoft Edge, outros sotaques']];

export async function telaSom(el) {
  pintar(el, html`<p class="leve">Abrindo as vozes…</p>`);
  const tudo = await tentar(() => Promise.all([dados || api('vozes'), api('sons'), api('musicas')]));
  if (!tudo || !el.isConnected) return;
  dados = tudo[0];
  const [, sons, musicas] = tudo;
  pintar(el, html`<div class="secoes"><section id="s-voz" class="pilha"></section><section id="s-musica" class="pilha"></section><section id="s-sons" class="pilha"></section><section id="s-legenda" class="pilha"></section></div>`);
  vozes();
  musica(musicas);
  efeitos(sons);
  legenda();
}

const SUAVE = ['normal', 'suave', 'bem suave', 'o mais suave'], FAIXAS = [['grave', 'Grave'], ['medio', 'Médio'], ['agudo', 'Agudo']];
const comSinal = (n) => (+n === 0 ? 'normal' : `${+n > 0 ? '+' : '−'}${Math.abs(n)}`);
const nomeDoEfeito = (id) => dados.efeitos.find((x) => x.id === id);
/** O equalizador em poucas palavras, para ler sem abrir: "Monstro, grave +2". */
const resumoDoSom = (e = {}) => [nomeDoEfeito(e.efeito)?.nome, ...FAIXAS.filter(([k]) => +e[k]).map(([k]) => `${{ grave: 'grave', medio: 'médio', agudo: 'agudo' }[k]} ${comSinal(e[k])}`), +e.s ? `S ${SUAVE[e.s]}` : ''].filter(Boolean).join(', ') || 'natural';
const equalizador = (e = {}) => html`<details class="ajuda larga eq"><summary><span>Equalizador: <data data-resumo>${resumoDoSom(e)}</data></span></summary><div class="eq-corpo">
      <label class="campo larga"><span>Efeito</span><select data-eq="efeito"><option value="">Nenhum</option>${dados.efeitos.map((x) => html`<option value="${x.id}" ${x.id === e.efeito ? cru('selected') : ''}>${x.nome}</option>`)}</select><small class="leve mini" data-diz>${nomeDoEfeito(e.efeito)?.diz || 'Muda o jeito da voz: monstro, eco, voz abafada.'}</small></label>
      ${FAIXAS.map(([k, nome]) => html`<label class="campo"><span>${nome}: <data>${comSinal(e[k] || 0)}</data></span><input type="range" data-eq="${k}" min="-6" max="6" step="1" value="${e[k] || 0}"></label>`)}
      <label class="campo"><span>S e X: <data>${SUAVE[e.s || 0]}</data></span><input type="range" data-eq="s" min="0" max="3" step="1" value="${e.s || 0}"></label>
      <div class="larga"><button class="bt menor quieto" data-natural ${resumoDoSom(e) === 'natural' ? cru('disabled') : ''}>Voltar ao natural</button></div></div></details>`;

const passo = (n, mais, menos) => +n === 0 ? 'normal' : `${+n > 0 ? '+' : '−'}${Math.abs(n)}${+n > 0 ? mais : menos}`;
function umaVoz(v, quem) {
  const existe = dados.vozes.some((x) => x.id === v.voz);
  return html`<div class="voz" data-quem="${quem}">
    <label class="campo larga"><span>${quem === '' ? 'Voz do narrador' : quem}</span><select data-campo="voz">${GRUPOS.map(([g, nome]) => html`<optgroup label="${nome}">${dados.vozes.filter((x) => x.grupo === g).map((x) => html`<option value="${x.id}" ${x.id === v.voz ? cru('selected') : ''}>${x.nome}, ${x.genero === 'F' ? 'feminina' : 'masculina'}${x.diz ? `, ${x.diz}` : ''}</option>`)}</optgroup>`)}
      ${existe ? '' : html`<option value="${v.voz}" selected>${v.voz.split(':')[1]}</option>`}</select></label>
    <label class="campo"><span>Velocidade: <data>${passo(v.vel, '%', '%')}</data></span><input type="range" data-campo="vel" min="-30" max="40" step="5" value="${v.vel}"></label>
    <label class="campo"><span>Tom: <data>${passo(v.tom, ' agudo', ' grave')}</data></span><input type="range" data-campo="tom" min="-5" max="5" step="1" value="${v.tom}"></label>
    ${equalizador(v.eq)}
    <div class="linha larga"><button class="bt menor" data-ouvir>${icone('toca')}Ouvir</button>${quem === '' ? '' : html`<button class="bt menor quieto" data-tirar>${icone('lixo')}Tirar personagem</button>`}</div></div>`;
}

const usaEdge = () => { const v = H.d.voz; return [v.narrador, ...(v.modo === 'narrador' ? [] : Object.values(v.personagens))].some((x) => x.voz.startsWith('edge:')); };

const MODOS = [['narrador', 'Um narrador só', 'A mesma voz lê tudo, até as falas dos personagens.'], ['personagens', 'Uma voz por personagem', 'O narrador lê a história e cada personagem fala com a sua voz.'],
  ['gravacao', 'Minha gravação', 'Você grava ou envia o áudio de cada cena. Onde faltar, entram as vozes escolhidas aqui.']];

function vozes() {
  const el = $('#s-voz'), v = H.d.voz, nomes = Object.keys(v.personagens);
  pintar(el, html`<h2>Quem narra</h2><fieldset class="opcoes folha rente"><legend class="so-leitor">Quem narra</legend>${MODOS.map(([m, nome, diz]) => html`<label><b>${nome}</b><span>${diz}</span><input type="radio" name="modo" value="${m}" ${m === v.modo ? cru('checked') : ''}></label>`)}</fieldset>
    ${v.modo === 'gravacao' ? html`<p class="nota">Abra cada cena para enviar a sua voz. ${H.d.cenas.filter((c) => c.gravacao).length} de ${H.d.cenas.length} já têm gravação. As que faltam usam a voz abaixo.</p>` : ''}
    <div class="folha rente">${umaVoz(v.narrador, '')}${v.modo === 'narrador' ? '' : nomes.map((n) => umaVoz(v.personagens[n], n))}</div>
    <p class="nota" id="so-edge" ${usaEdge() ? '' : cru('hidden')}>Nenhum documento público da Microsoft diz se as vozes do Edge podem ser usadas em vídeos que dão dinheiro. As vozes do servidor têm licença que permite uso comercial.</p>
    ${v.modo === 'narrador' && nomes.length ? html`<p class="leve">Personagens guardados: ${nomes.join(', ')}. As vozes deles valem no modo “Uma voz por personagem”.</p>` : ''}
    <form class="linha folha" id="f-nome"><label class="campo" style="flex:1;min-width:11rem"><span>Novo personagem</span><input type="text" maxlength="40" placeholder="Guarda" autocomplete="off"></label><button class="bt" style="align-self:end">Criar</button></form>
    <div class="folha pilha junta"><label class="campo"><span>Nomes difíceis de falar</span><textarea id="pronuncias" rows="3" placeholder="Crecrole = Crecróle">${Object.entries(v.pronuncias).map(([a, b]) => `${a} = ${b}`).join('\n')}</textarea></label>
    <p class="leve mini">Um por linha: como se escreve = como se fala. A legenda continua com o nome certo.</p></div>`);
  reguas(el);
  $$('[name=modo]', el).forEach((r) => { r.onchange = () => tentar(async () => { await mudar({ voz: { modo: r.value } }); vozes(); }); });
  $$('.voz', el).forEach((bloco) => {
    const quem = bloco.dataset.quem, valores = (qual) => Object.fromEntries($$(`[data-${qual}]`, bloco).map((x) => [x.dataset[qual], x.type === 'range' ? +x.value : x.value]));
    const ler = () => ({ ...valores('campo'), eq: valores('eq') });
    const guardar = () => tentar(async () => { await mudar({ voz: quem === '' ? { narrador: ler() } : { personagens: { ...H.d.voz.personagens, [quem]: ler() } } }); $('#so-edge').hidden = !usaEdge(); });
    const contar = () => { const e = valores('eq'), r = resumoDoSom(e); $('[data-resumo]', bloco).textContent = r; $('[data-natural]', bloco).disabled = r === 'natural'; $('[data-diz]', bloco).textContent = nomeDoEfeito(e.efeito)?.diz || 'Muda o jeito da voz: monstro, eco, voz abafada.'; };
    const por = (e) => { $$('[data-eq]', bloco).forEach((x) => { x.value = e[x.dataset.eq] || (x.type === 'range' ? 0 : ''); x.dispatchEvent(new Event('input')); }); contar(); return guardar(); };
    const dizer = (x) => (x.dataset.campo === 'vel' ? passo(x.value, '%', '%') : x.dataset.campo === 'tom' ? passo(x.value, ' agudo', ' grave') : x.dataset.eq === 's' ? SUAVE[x.value] : comSinal(x.value));
    $$('input[type=range]', bloco).forEach((x) => { x.oninput = () => { $('data', x.parentElement).textContent = dizer(x); if (x.dataset.eq) contar(); }; });
    $$('[data-campo], [data-eq]', bloco).forEach((x) => { x.onchange = () => { if (x.dataset.eq) contar(); guardar(); }; });
    $('[data-natural]', bloco).onclick = async () => {
      const antes = valores('eq'), id = H.d.id;
      await por({});
      recado('A voz voltou ao natural.', false, { nome: 'Desfazer', fazer: () => H.d?.id === id && bloco.isConnected && por(antes) });
    };
    $('[data-ouvir]', bloco).onclick = (e) => ouvirVoz(e.currentTarget, ler(), quem);
    if ($('[data-tirar]', bloco)) $('[data-tirar]', bloco).onclick = async () => {
      const antes = H.d.voz.personagens, { [quem]: _, ...resto } = antes, id = H.d.id, por = (personagens) => tentar(async () => { await mudar({ voz: { personagens } }); if ($('#s-voz')) vozes(); });
      await por(resto);
      recado(`${quem} saiu dos personagens. As falas voltam a ser narração.`, false, { nome: 'Desfazer', fazer: () => H.d?.id === id && por(antes) });
    };
  });
  $('#f-nome').onsubmit = (e) => { e.preventDefault(); const n = $('input', e.target).value.trim(); if (n) tentar(async () => {
    await mudar({ voz: { personagens: { ...H.d.voz.personagens, [n]: H.d.voz.personagens[n] || { ...v.narrador } }, ...(v.modo === 'narrador' ? { modo: 'personagens' } : {}) } });
    vozes();
  }); };
  $('#pronuncias').onchange = (e) => tentar(() => {
    const pares = e.target.value.split('\n').map((l) => l.split('=').map((x) => x.trim())).filter((p) => p.length === 2 && p[0] && p[1]);
    return mudar({ voz: { pronuncias: Object.fromEntries(pares) } });
  });
}

async function ouvirVoz(b, v, quem) {
  const fala = H.d.cenas.flatMap((c) => c.falas).find((f) => (f.quem || '') === quem && f.texto.length > 12) || (quem === '' ? H.d.cenas[0]?.falas[0] : null);
  const guardado = cru(b.innerHTML);
  b.disabled = true;
  b.textContent = v.voz.startsWith('local:') ? 'Gerando, a primeira vez demora…' : 'Gerando…';
  const r = await tentar(() => api('vozes/amostra', { metodo: 'POST', corpo: { ...v, texto: fala?.texto } }));
  b.disabled = false;
  pintar(b, guardado);
  if (r && b.isConnected) tocar(r.url, b);
}

function musica(lista) {
  const el = $('#s-musica'), m = { ...H.d.musica };
  if (!lista.some((x) => x.arq === m.arq)) m.arq = null;
  pintar(el, html`<h2>Música de fundo</h2><ul class="lista folha rente">
      <li><label class="marca"><input type="radio" name="musica" value="" ${m.arq ? '' : cru('checked')}>Sem música</label></li>
      ${lista.map((x) => html`<li><label class="marca"><input type="radio" name="musica" value="${x.arq}" ${x.arq === m.arq ? cru('checked') : ''}><span>${x.nome} <span class="leve mini">${minutos(x.dur)}</span></span></label>
        <button class="bt menor quieto" data-ouvir="${x.arq}" aria-label="Ouvir ${x.nome}">${icone('toca')}</button>${x.tira ? html`<button class="bt menor quieto" data-tirar="${x.arq}" data-nome="${x.nome}" aria-label="Apagar ${x.nome}">${icone('lixo')}</button>` : ''}</li>`)}</ul>
    <div class="linha"><button class="bt papel" id="mais-musica">${icone('sobe')}Enviar música</button></div>
    ${m.arq ? html`<label class="campo folha"><span>Volume: <data>${Math.round(m.volume * 100)}%</data></span><input type="range" id="volume" min="0" max="1" step="0.05" value="${m.volume}"></label>` : ''}
    <p class="leve mini">A música e os efeitos abaixam sozinhos enquanto alguém fala. Para ganhar dinheiro com o vídeo, use só música que você pode usar comercialmente.</p>`);
  reguas(el);
  $$('[name=musica]', el).forEach((r) => { r.onchange = () => tentar(async () => { await mudar({ musica: { arq: r.value || null } }); musica(lista); }); });
  $$('[data-ouvir]', el).forEach((b) => { b.onclick = () => tocar(`${base}musicas/${b.dataset.ouvir}/ouvir`, b); });
  $$('[data-tirar]', el).forEach((b) => { b.onclick = async () => { if (await confirmar('Apagar música?', `“${b.dataset.nome}” sai das histórias de todo mundo que usa.`, 'Apagar')) tentar(async () => { const l = await api(`musicas/${b.dataset.tirar}`, { metodo: 'DELETE' }); if (H.d.musica.arq === b.dataset.tirar) await mudar({ musica: { arq: null } }); musica(l); }); }; });
  if ($('#volume')) { $('#volume').oninput = (e) => { $('data', e.target.parentElement).textContent = `${Math.round(e.target.value * 100)}%`; }; $('#volume').onchange = (e) => tentar(() => mudar({ musica: { volume: +e.target.value } })); }
  $('#mais-musica').onclick = (e) => mandar(e.currentTarget, 'musicas', async (r) => { await mudar({ musica: { arq: r.nova } }); musica(r.musicas); });
}

async function mandar(b, caminho, depois) {
  const [f] = await escolherArquivos('audio/*,video/mp4,video/webm');
  if (!f) return;
  const guardado = cru(b.innerHTML);
  b.disabled = true;
  await tentar(async () => depois(await enviar(typeof caminho === 'function' ? caminho(f) : caminho, f, f.name, (q) => { b.textContent = q < 1 ? `Enviando ${Math.round(q * 100)}%` : 'Conferindo…'; })));
  if (b.isConnected) { b.disabled = false; pintar(b, guardado); }
}

function efeitos(lista) {
  const el = $('#s-sons');
  pintar(el, html`<h2>Efeitos sonoros</h2><p class="leve">Escreva <code>[som: nome]</code> no roteiro. São ${lista.length} sons, e valem para todas as histórias.</p><div class="escolher pilha junta"></div>
    <form class="linha folha" id="f-som"><label class="campo" style="flex:1;min-width:11rem"><span>Nome do som novo</span><input type="text" maxlength="40" placeholder="porta" autocomplete="off"></label><button class="bt" style="align-self:end">${icone('sobe')}Enviar som</button></form>`);
  listaDeSons($('.escolher', el), lista, (s) => (s.tira ? html`<button class="bt menor quieto" data-tirar="${s.nome}" aria-label="Apagar ${s.nome}">${icone('lixo')}</button>` : ''), 'Nenhum som com esse nome. Envie o seu aqui embaixo.');
  $$('[data-tirar]', el).forEach((b) => { b.onclick = async () => { if (await confirmar('Apagar som?', `“${b.dataset.tirar}” deixa de tocar nas histórias que usam esse nome.`, 'Apagar')) tentar(async () => efeitos(await api(`sons/${encodeURIComponent(b.dataset.tirar)}`, { metodo: 'DELETE' }))); }; });
  $('#f-som').onsubmit = (e) => { e.preventDefault(); const nome = $('input', e.target).value.trim(); mandar($('button', e.target), () => `sons?nome=${encodeURIComponent(nome)}`, (l) => { efeitos(l); recado('Som guardado.'); }); };
}

const NOMES_COR = { amarelo: 'Amarelo', verde: 'Verde', laranja: 'Laranja', azul: 'Azul' };
function legenda() {
  const el = $('#s-legenda'), g = H.d.legenda, cor = dados.cores[g.cor], T = (t) => g.maiusculas ? t.toUpperCase() : t;
  pintar(el, html`<h2>Legenda</h2><div class="folha pilha"><label class="marca"><input type="checkbox" id="ligada" ${g.ligada ? cru('checked') : ''}>Mostrar legenda no vídeo</label>
    ${g.ligada ? html`<div class="amostra-legenda" aria-hidden="true"><div>${T('rasgou')} <span style="color:${cor}">${T('a lona')}</span></div></div>
      <fieldset class="cores"><legend class="so-leitor">Cor da palavra falada</legend>${Object.entries(dados.cores).map(([n, c]) => html`<label><input type="radio" name="cor" value="${n}" ${n === g.cor ? cru('checked') : ''}><i style="background:${c}"></i><span class="so-leitor">${NOMES_COR[n]}</span></label>`)}</fieldset>
      <label class="campo"><span>Lugar</span><select id="posicao"><option value="meio" ${g.posicao === 'meio' ? cru('selected') : ''}>${H.d.tela === 'horizontal' ? 'No meio, por cima da imagem' : 'No meio, livre dos botões'}</option><option value="baixo" ${g.posicao === 'baixo' ? cru('selected') : ''}>${H.d.tela === 'horizontal' ? 'Embaixo, o melhor para o YouTube' : 'Embaixo, os botões das redes podem cobrir'}</option></select></label>
      <label class="marca"><input type="checkbox" id="maiusculas" ${g.maiusculas ? cru('checked') : ''}>Tudo em maiúsculas</label>` : ''}</div>`);
  const muda = (x) => tentar(async () => { await mudar({ legenda: x }); legenda(); });
  $('#ligada').onchange = (e) => muda({ ligada: e.target.checked });
  $$('[name=cor]', el).forEach((r) => { r.onchange = () => muda({ cor: r.value }); });
  if ($('#posicao')) $('#posicao').onchange = (e) => muda({ posicao: e.target.value });
  if ($('#maiusculas')) $('#maiusculas').onchange = (e) => muda({ maiusculas: e.target.checked });
}
