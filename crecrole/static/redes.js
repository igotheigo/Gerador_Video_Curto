// Redes sociais: a ligacao com o Buffer e tudo que ainda vai sair nas contas. So para o administrador.
import { $, $$, api, confirmar, cru, html, icone, pintar, recado, tentar } from './nucleo.js';
import { campoSenha, olhos } from './entrada.js';
import { dia } from './agendar.js';

export async function telaRedes(app) {
  document.title = 'Redes sociais | Crecrole';
  pintar(app, html`<header class="alto"><a class="bt quieto volta" href="#/conta">${icone('volta')}Conta</a><span class="nome">Redes sociais</span><span></span></header>
    <div class="corpo estreito"><h1 style="margin-bottom:1.1rem">Redes sociais</h1><div id="redes" class="secoes"></div></div>`);
  const r = await tentar(() => api('redes'));
  if (r && $('#redes')) desenhar(r);
}

function desenhar(r) {
  const el = $('#redes');
  if (!el) return;
  const por = (pedido, dizer) => tentar(async () => { desenhar(await pedido); if (dizer) recado(dizer); });
  pintar(el, html`${r.ligado ? html`<section class="pilha"><h2>Contas ligadas</h2>
      <ul class="lista folha">${r.redes.map((x) => { const c = x.canais.find((y) => y.id === x.canal); return html`<li><span>${x.nome}<span class="mini bloco ${!c || c.problema ? 'falta' : 'leve'}">${!c ? 'Não ligado no Buffer' : c.problema ? `${c.nome}. ${c.problema}` : c.nome}</span></span>
        ${x.canais.length > 1 ? html`<select data-rede="${x.rede}" aria-label="Conta do ${x.nome}" style="width:auto;max-width:11rem">${x.canais.map((y) => html`<option value="${y.id}" ${y.id === x.canal ? cru('selected') : ''}>${y.nome}</option>`)}</select>` : c && !c.problema ? html`<span class="medida bom">${icone('certo')}</span>` : ''}</li>`; })}
        <li><span>Kwai<span class="mini leve bloco">Na mão. O Crecrole deixa o vídeo e o texto prontos.</span></span></li></ul>
      <p class="leve mini">As contas são ligadas no site do Buffer. Mudou alguma coisa lá? Toque em Atualizar.</p>
      <div class="linha"><button class="bt papel" id="atualizar">Atualizar</button><button class="bt quieto perigo" id="desligar">Desligar o Buffer</button></div></section>`
    : html`<section class="pilha"><p class="leve">O Buffer publica no TikTok, no Instagram e no YouTube na hora marcada, mesmo com o seu servidor desligado. O plano grátis aceita três contas.</p>
      <ol class="passos folha"><li>Crie uma conta em <a href="https://buffer.com" target="_blank" rel="noopener noreferrer">buffer.com</a> e ligue o TikTok, o Instagram profissional e o canal do YouTube. Uma Página do Facebook também serve. <b>Não passe o TikTok para conta comercial.</b></li>
        <li>No Buffer, abra <a href="https://publish.buffer.com/settings/api" target="_blank" rel="noopener noreferrer">Settings, API</a> e crie uma chave. Marque as permissões <code>account:read</code> <code>posts:read</code> <code>posts:write</code> <code>assets:read</code> <code>assets:write</code>.</li>
        <li>Copie a chave e cole aqui embaixo.</li></ol>
      <form class="folha pilha junta" id="f-chave">${campoSenha('chave', 'Chave do Buffer')}<p class="leve mini">Ela fica só no seu servidor e não aparece de novo. Nunca mande essa chave por conversa.</p><div><button class="bt forte">Ligar o Buffer</button></div></form></section>`}
    <section class="pilha"><h2>Próximas postagens</h2>${r.proximas?.length ? html`<ul class="lista folha">${r.proximas.map((p) => html`<li><span>${dia(p.quando)}<span class="mini leve bloco">${p.redes.join(', ')}, por ${p.por}</span><span class="mini leve recorte">${p.texto}</span></span>
        <button class="bt menor quieto perigo" data-cancelar="${p.historia}/${p.id}" data-quando="${dia(p.quando)}">Cancelar</button></li>`)}</ul>`
      : html`<p class="leve">Nada agendado. Para agendar, abra uma história com o vídeo final pronto e vá na aba Vídeo.</p>`}</section>`);
  olhos(el);
  if ($('#f-chave')) {
    $('#c-chave').autocomplete = 'off';
    $('#c-chave').maxLength = 4000;
    $('#f-chave').onsubmit = (e) => { e.preventDefault(); const b = $('.forte', e.target); b.disabled = true; b.textContent = 'Falando com o Buffer…'; por(api('redes', { metodo: 'POST', corpo: { chave: $('#c-chave').value } }), 'Buffer ligado.').then(() => { if (b.isConnected) { b.disabled = false; b.textContent = 'Ligar o Buffer'; } }); };
  }
  if ($('#atualizar')) $('#atualizar').onclick = (e) => { e.target.disabled = true; por(api('redes', { metodo: 'PATCH', corpo: { atualizar: true } }), 'Contas atualizadas.').then(() => { e.target.disabled = false; }); };
  if ($('#desligar')) $('#desligar').onclick = async () => { if (await confirmar('Desligar o Buffer?', 'O Crecrole esquece a chave. O que já está agendado continua na fila do Buffer: cancele antes, se não quiser que vá ao ar.', 'Desligar')) por(api('redes', { metodo: 'DELETE' }), 'Buffer desligado.'); };
  $$('[data-rede]', el).forEach((s) => { s.onchange = () => por(api('redes', { metodo: 'PATCH', corpo: { escolha: { [s.dataset.rede]: s.value } } })); });
  $$('[data-cancelar]', el).forEach((b) => { b.onclick = async () => { if (await confirmar('Cancelar esta postagem?', `A de ${b.dataset.quando} sai da fila do Buffer e não vai ao ar.`, 'Cancelar postagem', true, 'Voltar')) por(api(`redes/${b.dataset.cancelar}`, { metodo: 'DELETE' }), 'Postagem cancelada.'); }; });
}
