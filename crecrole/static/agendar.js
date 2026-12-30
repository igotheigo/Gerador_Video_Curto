// Agendar o video nas redes: o quadro da aba Video e a janela com data, texto e redes.
import { $, $$, api, base, caixa, confirmar, cru, html, icone, menu, pintar, plural, recado, tentar } from './nucleo.js';
import { H } from './historia.js';
import { eu } from './entrada.js';
import { quieto, vibrar } from './mola.js';

const guardado = {};                 // historia -> postagens, para o painel nao piscar enquanto pergunta
const rascunhos = {};                // historia -> o que ficou escrito numa janela fechada sem querer
let relogio;

export const dia = (ts) => new Date(ts * 1000).toLocaleString('pt-BR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).replace(/\./g, '');
const paraCampo = (d) => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const andando = (e) => e.redes.some((r) => r.estado === 'espera' || r.estado === 'enviando');
const vivo = (e) => andando(e) || e.redes.some((r) => ['agendado', 'incerto', 'mao'].includes(r.estado));

const DIZ = { espera: 'Na fila para enviar', enviando: 'Enviando ao Buffer', agendado: 'Agendado', postado: 'No ar', erro: 'Não foi', incerto: 'Sem confirmação do Buffer', cancelado: 'Cancelado', mao: 'Você posta na hora' };

export function painelEnvios(el) {
  if (!el || !H.d || !eu.postar) return;
  const id = H.d.id;
  desenhar(el);
  if (guardado[id]) return vigiar(el);
  tentar(async () => {
    guardado[id] = await api(`historias/${id}/envios`);
    if (H.d?.id === id && el.isConnected) desenhar(el);
    const velhas = guardado[id].some((e) => e.quando * 1000 < Date.now() && e.redes.some((r) => r.estado === 'agendado') || e.redes.some((r) => r.estado === 'incerto'));
    if (velhas) await receber(el, id, api(`historias/${id}/envios/conferir`, { metodo: 'POST', corpo: {} }));      // ja passou da hora: saiu mesmo?
    vigiar(el);
  });
}
async function receber(el, id, pedido) {
  guardado[id] = await pedido;
  const onde = el.isConnected ? el : $('#envios');
  if (H.d?.id === id && onde) { desenhar(onde); vigiar(onde); }
}
/** Enquanto o video sobe, pergunta como esta. */
function vigiar(el) {
  clearTimeout(relogio);
  const id = H.d?.id;
  if (!guardado[id]?.some(andando)) return;
  relogio = setTimeout(async () => {
    try {
      const antes = guardado[id];
      await receber(el, id, api(`historias/${id}/envios`));
      if (antes.some(andando) && !guardado[id].some(andando)) vibrar(...(guardado[id][0].redes.some((r) => r.estado === 'erro') ? [30, 60, 30] : [30]));
    } catch { relogio = setTimeout(() => vigiar(el), 3000); }
  }, 1500);
}

function desenhar(el) {
  const { d } = H, lista = guardado[d.id], pronto = d.saidas.final?.atual;
  pintar(el, html`<h2>Postar</h2>${lista ? '' : html`<p class="leve">Abrindo…</p>`}
    ${lista?.map((e) => html`<article class="folha rente" data-envio="${e.id}"><div class="linha pontas envio-topo"><div><h3>${dia(e.quando)}</h3>${e.titulo ? html`<p class="mini recorte">${e.titulo}</p>` : ''}<p class="leve mini recorte">${e.texto || e.sem_hashtag}</p></div>
        <button class="bt quieto redondo" data-mais aria-label="Mais opções da postagem de ${dia(e.quando)}" aria-haspopup="menu" aria-expanded="false">${icone('opcoes')}</button></div>
      <ul class="lista">${e.redes.map((r) => html`<li><span><b class="rede">${r.nome}</b> <span class="mini ${r.estado === 'erro' || r.estado === 'incerto' ? 'falta' : r.estado === 'postado' ? 'medida bom' : 'leve'}">${r.rede === 'kwai' && r.estado === 'postado' ? 'Postado' : DIZ[r.estado]}${r.quando ? `, ${dia(r.quando)}` : ''}</span>
          ${r.erro ? html`<span class="mini leve bloco">${r.erro}</span>` : ''}</span>
        ${r.link ? html`<a class="bt menor quieto" href="${r.link}" target="_blank" rel="noopener noreferrer">Abrir</a>` : ''}
        ${r.rede === 'kwai' && (r.estado === 'mao' || r.estado === 'postado') ? html`<label class="marca curta"><input type="checkbox" data-kwai ${r.estado === 'postado' ? cru('checked') : ''}><span class="mini">Já postei</span></label>` : ''}</li>`)}</ul>
      ${e.redes.some((r) => r.estado === 'mao') ? html`<div class="linha kwai"><a class="bt menor" href="${base}historias/${d.id}/envios/${e.id}.mp4" download>${icone('baixa')}Vídeo</a>
        <button class="bt menor" data-copiar>Copiar texto sem hashtag</button><a class="bt menor quieto" href="${lembrete(e)}" target="_blank" rel="noopener noreferrer">Criar lembrete</a></div>` : ''}
      ${e.redes.some((r) => r.estado === 'erro' || r.estado === 'incerto') && e.quando * 1000 > Date.now() ? html`<div class="linha kwai"><button class="bt menor papel" data-denovo>Tentar de novo</button></div>` : ''}
      ${e.redes.some((r) => r.rede === 'facebook' && r.estado === 'postado') && e.ia ? html`<p class="leve mini kwai">No Facebook, abra a postagem e ligue o rótulo de IA. O Buffer não faz isso.</p>` : ''}</article>`) || ''}
    ${lista && d.tela === 'horizontal' ? html`<p class="leve">Vídeo horizontal vai pelo YouTube Studio: o Buffer só publica Shorts. ${pronto ? 'Baixe o vídeo final aqui em cima e envie por lá, já com a data, se quiser. Marque que não é para crianças.' : 'Primeiro, gere o vídeo final.'}</p>
      <a class="bt ${pronto ? 'papel' : ''}" href="https://studio.youtube.com" target="_blank" rel="noopener noreferrer">Abrir o YouTube Studio</a>`
      : lista ? pronto ? html`<button class="bt ${lista.some(vivo) ? '' : 'papel'}" id="agendar">${icone('relogio')}Agendar postagem</button>`
      : html`<p class="leve">${d.saidas.final ? 'Você mudou a história. Gere o vídeo final de novo para agendar.' : 'Gere o vídeo final para agendar nas redes.'}</p>` : ''}`);
  if ($('#agendar', el)) $('#agendar', el).onclick = () => tentar(() => janela(el));
  $$('[data-envio]', el).forEach((a) => {
    const e = lista.find((x) => x.id === a.dataset.envio), u = `historias/${d.id}/envios/${e.id}`, vai = (caminho, op) => tentar(() => receber(el, d.id, api(caminho, op)));
    $('[data-mais]', a).onclick = (ev) => menu(ev.currentTarget, [
      { nome: 'Copiar texto', icone: 'roteiro', fazer: () => copiar(e.texto) },
      ...(e.redes.some((r) => r.rede !== 'kwai' && r.estado !== 'cancelado') ? [{ nome: 'Conferir no Buffer', icone: 'certo', fazer: () => vai(`historias/${d.id}/envios/conferir`, { metodo: 'POST', corpo: { agora: true } }) }] : []),
      vivo(e) ? { nome: 'Cancelar postagem', icone: 'fecha', perigo: true, fazer: async () => {
        const onde = e.redes.filter((r) => ['espera', 'enviando', 'agendado', 'incerto'].includes(r.estado)).map((r) => r.nome);
        if (await confirmar('Cancelar esta postagem?', onde.length ? `Ela sai da fila do Buffer e não vai ao ar em: ${onde.join(', ')}. O vídeo continua aqui.` : 'Ela sai da sua lista. O vídeo continua aqui.', 'Cancelar postagem', true, 'Voltar')) vai(u, { metodo: 'DELETE' });
      } } : { nome: 'Tirar da lista', icone: 'lixo', fazer: () => vai(`${u}?tirar=1`, { metodo: 'DELETE' }) }]);
    if ($('[data-copiar]', a)) $('[data-copiar]', a).onclick = () => copiar(e.sem_hashtag);
    if ($('[data-kwai]', a)) $('[data-kwai]', a).onchange = (ev) => vai(u, { metodo: 'PATCH', corpo: { kwai: ev.target.checked } });
    if ($('[data-denovo]', a)) $('[data-denovo]', a).onclick = (ev) => { ev.currentTarget.disabled = true; vai(`${u}/denovo`, { metodo: 'POST' }); };
  });
}

/** Sem https, o navegador so deixa copiar a partir de um campo escolhido. */
function copiar(texto) {
  const t = Object.assign(document.createElement('textarea'), { value: texto, readOnly: true });
  t.style.cssText = 'position:fixed;top:0;opacity:0';
  document.body.append(t);
  t.select();
  const deu = document.execCommand('copy');
  t.remove();
  recado(deu ? 'Texto copiado.' : 'O navegador não deixou copiar.', !deu);
}
function lembrete(e) {
  const z = (ts) => new Date(ts * 1000).toISOString().replace(/[-:]|\.\d+/g, '');
  return `https://calendar.google.com/calendar/render?${new URLSearchParams({ action: 'TEMPLATE', text: 'Postar no Kwai', dates: `${z(e.quando)}/${z(e.quando + 600)}`, details: 'Abra o Crecrole, baixe o vídeo e copie o texto.' })}`;
}

const contar = (t) => (t.match(/(?<![\p{L}\p{N}_#&])#[\p{L}\p{N}_]+/gu) || []).length;
const partir = (t) => [...new Set(t.split(/[\s,;]+/).map((x) => x.replace(/^[#.]+|[#.]+$/g, '')).filter(Boolean))];

async function janela(el) {
  const { d } = H, r = await api('redes'), amanha = new Date(Date.now() + 86400000);
  amanha.setHours(18, 0, 0, 0);
  const saiu = Object.fromEntries((guardado[d.id] || []).flatMap((e) => e.redes.filter((x) => x.estado === 'postado').map((x) => [x.rede, Math.min(Date.now() / 1000, x.quando || e.quando)])));      // ja foi ao ar: comeca desmarcada
  const g = rascunhos[d.id] ||= { titulo: '', texto: '', hashtags: r.hashtags, quando: paraCampo(amanha), ia: true, fora: Object.keys(saiu) };
  const redes = [...r.redes.map((x) => { const c = x.canais.find((y) => y.id === x.canal); return { rede: x.rede, nome: x.nome, conta: c?.nome, falta: !r.ligado ? 'Buffer desligado' : !c ? 'Não ligado no Buffer' : c.problema }; }), { rede: 'kwai', nome: 'Kwai', conta: 'Você posta na hora' }];
  const ok = await caixa(html`<h2>Agendar postagem</h2><form class="pilha" id="f-agendar">
      <label class="campo"><span>Quando</span><input type="datetime-local" name="quando" value="${g.quando}" required></label>
      <label class="campo"><span>Texto</span><textarea name="texto" rows="3" maxlength="2200" placeholder="O que você faria no lugar dela?">${g.texto}</textarea></label>
      <label class="campo"><span>Hashtags: <data id="quantas"></data></span><input type="text" name="hashtags" value="${g.hashtags}" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="fantasia sertao"></label>
      <fieldset><legend class="so-leitor">Redes</legend><ul class="lista">${redes.map((x) => html`<li><label class="marca"><input type="checkbox" name="redes" value="${x.rede}" ${x.falta ? cru('disabled') : g.fora.includes(x.rede) ? '' : cru('checked')}><span>${x.nome}<span class="mini bloco ${x.falta ? 'falta' : 'leve'}">${x.falta || (saiu[x.rede] ? `Já saiu, ${dia(saiu[x.rede])}` : x.conta)}</span></span></label></li>`)}</ul></fieldset>
      <label class="campo" id="do-youtube" hidden><span>Título no YouTube: <data id="letras"></data></span><input type="text" name="titulo" value="${g.titulo}" maxlength="100" autocomplete="off" autocapitalize="sentences" placeholder="Ninguém quis abrir a porta"></label>
      <label class="marca"><input type="checkbox" name="ia" ${g.ia ? cru('checked') : ''}><span>Avisar que usa IA<span class="mini leve bloco">No TikTok e no Instagram. No YouTube, desenho não precisa.${redes.some((x) => x.rede === 'facebook') ? ' No Facebook, ligue na postagem depois.' : ''}</span></span></label>
      ${redes.some((x) => x.falta) && eu.admin ? html`<p class="mini"><a href="#/redes" data-valor="redes">Ligar as contas em Redes sociais</a></p>` : ''}
      <p class="nota erro" role="alert" hidden></p>
      <div class="fim"><button type="button" class="bt" data-valor="">Voltar</button><button class="bt forte" id="vai">Agendar</button></div></form>`, (j, fechar) => {
    const f = $('#f-agendar', j), nota = $('.nota.erro', j), b = $('#vai', j);
    let repetir = false;                                     // a pessoa viu que o video ja saiu e quer assim mesmo
    const ler = () => { const x = new FormData(f); return { quando: x.get('quando'), titulo: x.get('titulo').trim(), texto: x.get('texto').trim(), hashtags: x.get('hashtags'), ia: f.elements.ia.checked, redes: x.getAll('redes') }; };
    const olhar = () => {                                    // confere enquanto a pessoa escreve
      const v = ler(), n = partir(v.hashtags).length + contar(v.texto), cedo = new Date(v.quando) < Date.now() + 600000, so = v.redes.every((x) => x === 'kwai'), yt = v.redes.includes('youtube');
      Object.assign(g, v, { fora: redes.filter((x) => !x.falta && !v.redes.includes(x.rede)).map((x) => x.rede) });
      $('#do-youtube', j).hidden = !yt;
      $('#letras', j).textContent = `${v.titulo.length} de 100`;
      $('#quantas', j).textContent = `${n} de 5`;
      $('#quantas', j).classList.toggle('falta', n > 5);
      nota.textContent = n > 5 && !so ? 'Use até 5 hashtags, contando as do texto.' : v.quando && cedo && !so ? 'Marque para daqui a pelo menos 10 minutos: o vídeo precisa de tempo para subir.' : yt && /[<>]/.test(v.titulo + v.texto) ? 'O YouTube não aceita os sinais < e >. Tire do título e do texto.' : '';
      nota.hidden = !nota.textContent;
      b.disabled = !v.redes.length || !v.quando || yt && !v.titulo || !!nota.textContent;
      b.textContent = yt && !v.titulo ? 'Falta o título do YouTube' : v.redes.length ? `Agendar em ${plural(v.redes.length, 'rede', 'redes')}` : 'Escolha uma rede';
    };
    f.oninput = () => { repetir = false; olhar(); };
    olhar();
    f.onsubmit = async (e) => {
      e.preventDefault();
      const v = ler();
      b.disabled = true;
      b.textContent = 'Agendando…';
      try {
        guardado[d.id] = await api(`historias/${d.id}/envios`, { metodo: 'POST', corpo: { ...v, repetir, quando: new Date(v.quando).getTime() / 1000 } });
        delete rascunhos[d.id];
        fechar('agendado');
      } catch (x) {
        olhar();
        nota.textContent = x.message;
        nota.hidden = false;
        if (x.dados?.ja) { repetir = true; b.textContent = 'Agendar mesmo assim'; }
        b.scrollIntoView({ block: 'nearest', behavior: quieto.matches ? 'auto' : 'smooth' });
        vibrar(30, 60, 30);
      }
    };
  });
  if (ok === 'redes') { location.hash = '#/redes'; return; }
  if (ok !== 'agendado') return;
  const onde = el.isConnected ? el : $('#envios');
  if (onde) { desenhar(onde); vigiar(onde); $('[data-envio]', onde)?.scrollIntoView({ block: 'center' }); }
}
