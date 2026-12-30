// Aba Roteiro: texto livre, uma linha por cena, guardado sozinho.
import { $, $$, api, caixa, duracao, html, pintar, plural, recado, tentar } from './nucleo.js';
import { listaDeSons } from './efeitos.js';
import { quieto } from './mola.js';
import { H, mudar, receber } from './historia.js';
import { lerRascunho, mandarRascunho, porRascunho, tirarRascunho } from './rascunho.js';

export function telaRoteiro(el) {
  const { id } = H.d, pendente = lerRascunho(id);              // ficou texto que ainda nao chegou ao servidor
  pintar(el, html`<div class="pilha junta">
      <label class="so-leitor" for="roteiro">Roteiro, uma linha por cena</label>
      <div class="chips" role="group" aria-label="Incluir no roteiro">
        <button class="bt menor" data-poe=" [tremor]">Tremor</button><button class="bt menor" id="por-som">Som</button>
        <button class="bt menor" data-poe=" [pausa: 1]">Pausa</button><button class="bt menor" data-poe=" [pose]">Troca de pose</button>
        <button class="bt menor" data-linha="+ ">Continuar a cena</button></div>
      <div class="papel-roteiro"><div id="espelho" aria-hidden="true"></div>
        <textarea id="roteiro" spellcheck="true" autocapitalize="sentences" placeholder="Escreva uma frase por linha. Cada linha vira uma cena.">${pendente ? pendente.texto : H.d.roteiro}</textarea></div>
      <span id="guardado" class="leve mini" role="status"></span></div>
    <div id="contas" class="pilha junta"></div>
    <details class="ajuda folha rente"><summary>Como escrever</summary><dl>
      <div><dt>Uma linha, uma cena</dt><dd>Cada linha tem a sua imagem. Para outra fala na mesma imagem, comece a linha com <code>+</code>.</dd></div>
      <div><dt><code>Guarda: Abra o portão!</code></dt><dd>Fala de personagem. O nome precisa estar na lista de personagens, em Voz e som.</dd></div>
      <div><dt><code>[tremor]</code></dt><dd>A câmera treme. Pode ser <code>[tremor: leve]</code> ou <code>[tremor: forte]</code>.</dd></div>
      <div><dt><code>[som: flecha]</code></dt><dd>Toca um efeito. São mais de 150: toque em Som para procurar e ouvir. No fim da linha, toca no começo da cena. No meio da frase, toca naquela palavra. O tremor segue a mesma regra.</dd></div>
      <div><dt><code>[pausa: 1]</code></dt><dd>Um segundo de silêncio naquele ponto.</dd></div>
      <div><dt><code>[pose]</code></dt><dd>Muda para a próxima pose naquela palavra. Sem isso, as poses dividem o tempo da cena em partes iguais.</dd></div>
      <div><dt><code># lembrete</code></dt><dd>Linha só para você. Não entra no vídeo.</dd></div></dl></details>`);
  const t = $('#roteiro'), guardado = $('#guardado');
  let relogio, enviado = pendente ? null : H.d.roteiro, rev = pendente ? pendente.rev : H.d.texto_rev, indo = null, espera = 0, avisado = false;

  const guardar = async () => {
    clearTimeout(relogio);
    if (indo) await indo;
    if (t.value === enviado) { tirarRascunho(id); return; }
    const texto = t.value;
    porRascunho(id, texto, rev);
    guardado.textContent = 'Guardando…';
    indo = mandarRascunho(id).then((h) => {
      if (!h) { guardado.textContent = 'Falta escolher qual texto fica.'; return; }
      receber(h);
      [enviado, rev, espera, avisado] = [h.roteiro, h.texto_rev, 0, false];
      if (h.roteiro !== texto && t.value === texto) por0(h.roteiro);              // ficou o texto do outro aparelho
      guardado.textContent = t.value === enviado ? 'Guardado' : '';
      if (t.isConnected) contas();
    }).catch(falhou).finally(() => { indo = null; });
    return indo;
  };
  /** Sem rede, o texto ja esta neste aparelho: diz isso e continua tentando sozinho, cada vez com mais calma. */
  const falhou = (e) => {
    if (e.codigo === 401) { guardado.textContent = ''; return; }                  // a porta abre por cima; ao entrar, guarda de novo
    const rede = !e.codigo || e.codigo >= 500;
    guardado.textContent = rede ? 'Sem conexão. O texto está a salvo neste aparelho.' : 'Não guardou';
    if (!rede || !avisado) recado(rede ? 'O servidor não respondeu. O roteiro ficou guardado neste aparelho e vai sozinho quando a conexão voltar.' : e.message, true);
    avisado = rede;
    espera = Math.min(30000, espera * 2 || 4000);
    if (rede && H.sujo) relogio = setTimeout(guardar, espera);
  };
  const por0 = (texto) => { t.value = texto; espelhar(); };
  // Copia invisivel do texto atras do campo: numera as cenas, pinta as marcacoes e da a altura certa.
  const espelho = $('#espelho');
  const espelhar = () => {
    let n = 0;
    pintar(espelho, t.value.split('\n').map((l) => html`<div ${/^\s*#/.test(l) ? html`class="lembrete"` : l.trim() && !/^\s*\+/.test(l) ? html`data-n="${++n}"` : ''}>${l.split(/(\[[^\[\]]*\])/).map((x, i) => i % 2 ? html`<mark>${x}</mark>` : x)}${l ? '' : '\u200b'}</div>`));
  };
  const por = (texto, linhaNova) => {
    t.focus();
    let a = t.selectionStart, b = t.selectionEnd;
    if (linhaNova) { a = b = (t.value.indexOf('\n', b) + 1 || t.value.length + 1) - 1; texto = '\n' + texto; }
    if (!linhaNova && /[\s]$/.test(t.value.slice(0, a))) texto = texto.trimStart();
    if (!document.execCommand('insertText', false, texto)) t.setRangeText(texto, a, b, 'end');      // assim o Desfazer do teclado continua valendo
    t.dispatchEvent(new Event('input'));
  };
  t.oninput = () => { porRascunho(id, t.value, rev); if (!avisado) guardado.textContent = ''; clearTimeout(relogio); relogio = setTimeout(guardar, avisado ? 4000 : 900); espelhar(); };
  t.onblur = guardar;
  $$('[data-poe]', el).forEach((b) => { b.onclick = () => por(b.dataset.poe); });
  $('[data-linha]', el).onclick = () => { t.focus(); const fim = t.value.indexOf('\n', t.selectionEnd); t.selectionStart = t.selectionEnd = fim < 0 ? t.value.length : fim; por('\n' + '+ '); };
  $('#por-som').onclick = async () => { const [a, b] = [t.selectionStart, t.selectionEnd], s = await escolherSom(); t.focus(); t.setSelectionRange(a, b); if (s) por(` [som: ${s}]`); };
  const sair = () => guardar();
  addEventListener('pagehide', sair);
  addEventListener('dentro', sair);                       // a sessao tinha vencido: guarda agora o que ficou na tela
  addEventListener('online', sair);
  H.sujo = () => t.value !== enviado;
  H.aoSair.push(() => { clearTimeout(relogio); ['pagehide', 'dentro', 'online'].forEach((x) => removeEventListener(x, sair)); H.sujo = null; return guardar(); });            // se nao for agora, a historia continua tentando
  if (pendente && H.falta === 'escolha') guardado.textContent = 'Falta escolher qual texto fica.';
  else if (pendente) falhou({});                          // ao abrir a historia ja tentamos mandar, e nao foi
  contas();
  espelhar();
  if (H.linha) requestAnimationFrame(irParaLinha);              // depois que a tela nova volta para o alto
}

/** Mostra uma linha do roteiro sem abrir o teclado: rola ate ela e acende por um instante. */
export function irParaLinha() {
  const l = $('#espelho')?.children[H.linha - 1];
  H.linha = null;
  if (!l) return;
  l.scrollIntoView({ block: 'center', behavior: quieto.matches ? 'auto' : 'smooth' });
  l.classList.add('acesa');
  setTimeout(() => l.classList.remove('acesa'), 2600);
}

async function escolherSom() {
  const sons = await tentar(() => api('sons'));
  if (!sons) return null;
  return caixa(html`<h2>Qual som?</h2><div class="escolher"></div><div class="fim"><button class="bt" data-valor="">Cancelar</button></div>`, (d) =>
    listaDeSons($('.escolher', d), sons, (s) => html`<button class="bt menor papel" data-valor="${s.nome}" aria-label="Usar ${s.nome}">Usar</button>`, 'Nenhum som com esse nome. Você pode enviar o seu em Voz e som.'));
}

function falta(d) {
  const n = Math.ceil(d.minimo - d.dur);
  if (n >= 120) return `${d.medida ? 'Faltam' : 'Faltam uns'} ${duracao(n)}`;
  return n === 1 ? 'Falta 1 segundo' : `${d.medida ? 'Faltam' : 'Faltam uns'} ${n} segundos`;
}

function contas() {
  const { d } = H, el = $('#contas');
  if (!el) return;
  const n = d.cenas.length;
  pintar(el, html`${n ? html`<p class="conta" data-dur><b>${plural(n, 'cena', 'cenas')}</b><span>${d.medida ? 'Dura' : 'Cerca de'} <b>${duracao(d.dur)}</b></span></p>` : ''}
    ${n && d.dur < d.minimo ? html`<p class="nota">${falta(d)} para ${d.tela === 'horizontal' ? 'chegar a 8 minutos, o mínimo para o YouTube deixar pôr anúncio no meio.' : 'passar de 1 minuto, o mínimo para o TikTok pagar pelo vídeo.'}</p>` : ''}
    ${d.sugestoes.map((nome) => html`<div class="nota">“${nome}” é um personagem falando?<div class="linha">
      <button class="bt menor" data-sim="${nome}">É, criar personagem</button><button class="bt menor quieto" data-nao="${nome}">Não, é narração</button></div></div>`)}
    ${d.avisos.map((a) => html`<p class="nota">${a.linha ? `Linha ${a.linha}. ` : ''}${a.texto}</p>`)}`);
  $('[data-dur]', el)?.addEventListener('atualizar', contas);
  $$('[data-sim]', el).forEach((b) => { b.onclick = () => tentar(async () => {
    const v = H.d.voz;
    await mudar({ voz: { personagens: { ...v.personagens, [b.dataset.sim]: { ...v.narrador } } } });
    contas();
    recado(v.modo === 'narrador' ? 'Personagem criado. Para dar uma voz a ele, escolha “Uma voz por personagem” em Voz e som.' : 'Personagem criado. Escolha a voz dele em Voz e som.');
  }); });
  $$('[data-nao]', el).forEach((b) => { b.onclick = () => tentar(async () => { await mudar({ voz: { nao_personagens: [...H.d.voz.nao_personagens, b.dataset.nao] } }); contas(); }); });
}
