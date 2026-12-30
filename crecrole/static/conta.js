// Tela da conta: senha, sair e, para o administrador, as pessoas.
import { $, $$, api, caixa, confirmar, cru, html, icone, mb, menu, pintar, plural, recado, tentar } from './nucleo.js';
import { campoSenha, eu, medida, olhos } from './entrada.js';
import { painelCopia } from './copia.js';

export async function telaConta(app) {
  document.title = 'Conta | Crecrole';
  pintar(app, html`<header class="alto"><a class="bt quieto volta" href="#/">${icone('volta')}Histórias</a><span class="nome">${eu.nome}</span><span></span></header>
    <div class="corpo estreito"><h1 style="margin-bottom:1.1rem">${eu.nome}</h1><div class="secoes">
      <section class="pilha">
        ${eu.admin ? html`<a class="folha rente atalho" href="#/redes">Redes sociais<span class="leve mini">Buffer e postagens</span></a>` : ''}
        <details class="ajuda folha rente"><summary>Trocar a minha senha</summary><form class="pilha junta" id="f-senha">
          <input type="text" name="nome" value="${eu.nome}" autocomplete="username" hidden>${campoSenha('atual', 'Senha atual')}${campoSenha('nova', 'Senha nova', true)}${medida}
          <div><button class="bt forte">Trocar senha</button></div></form></details>
        <div class="folha rente"><label class="marca"><input type="checkbox" id="solido" ${document.documentElement.classList.contains('solido') ? cru('checked') : ''}>Reduzir transparência</label></div>
        <p class="leve mini">Troca o vidro por cores cheias neste aparelho. Ajuda se a tela estiver lenta.</p>
        <div class="linha"><button class="bt" data-sair>Sair</button><button class="bt quieto" data-sair="todos">Sair de todos os aparelhos</button></div></section>
      <section id="s-copia" class="pilha"></section>
      ${eu.admin ? html`<section id="s-pessoas" class="pilha"></section>` : ''}</div></div>`);
  olhos(app);
  $('#solido').onchange = (e) => { document.documentElement.classList.toggle('solido', e.target.checked); try { localStorage.solido = e.target.checked ? '1' : ''; } catch { /* vale ate fechar */ } };
  $('#f-senha').onsubmit = (e) => { e.preventDefault(); const f = e.target; tentar(async () => {
    await api('senha', { metodo: 'POST', corpo: Object.fromEntries(new FormData(f)) });
    f.reset();
    f.parentElement.open = false;
    recado('Senha trocada. Os outros aparelhos vão pedir a senha nova.');
  }); };
  $$('[data-sair]', app).forEach((b) => { b.onclick = () => tentar(async () => {
    await api('sair', { metodo: 'POST', corpo: { todos: b.dataset.sair === 'todos' } });
    location.hash = '#/';
    location.reload();
  }); });
  await Promise.all([painelCopia($('#s-copia')), eu.admin && listar()]);
}

async function listar() {
  const lista = await tentar(() => api('pessoas')), el = $('#s-pessoas');
  if (!lista || !el) return;
  const outras = lista.filter((p) => p.id !== eu.id);
  pintar(el, html`<h2>Pessoas</h2><p class="leve">Cada pessoa vê só as próprias histórias. As músicas e os efeitos sonoros são de todos.</p>
    <form class="linha folha" id="f-pessoa"><label class="campo" style="flex:1;min-width:11rem"><span>Nome da pessoa</span><input type="text" maxlength="30" autocomplete="off" autocapitalize="words" required></label><button class="bt papel" style="align-self:end">Criar acesso</button></form>
    ${outras.length ? html`<ul class="pessoas">${outras.map((p) => html`<li data-id="${p.id}" class="folha"><div class="linha pontas"><div><h3>${p.nome}</h3><p class="mini ${p.ativo && !p.venceu ? 'leve' : 'falta'}">${situacao(p)}</p></div>
        <button class="bt quieto redondo" data-mais aria-label="Mais opções de ${p.nome}" aria-haspopup="menu" aria-expanded="false">${icone('opcoes')}</button></div>
      <label class="marca"><input type="checkbox" data-ativo ${p.ativo ? cru('checked') : ''}>Pode entrar</label>
      <label class="marca"><input type="checkbox" data-postar ${p.postar ? cru('checked') : ''}>Pode postar nas redes</label></li>`)}</ul>
      <p class="leve mini">Quem tem “Pode postar nas redes” agenda vídeos nas suas contas. Você vê e cancela tudo em Redes sociais.</p>` : ''}`);
  $('#f-pessoa').onsubmit = (e) => { e.preventDefault(); const nome = $('input', e.target).value; tentar(async () => { await convite(await api('pessoas', { metodo: 'POST', corpo: { nome } })); await listar(); }); };
  $$('.pessoas > li', el).forEach((li) => {
    const p = outras.find((x) => x.id === li.dataset.id), mudar = (corpo) => tentar(async () => { await api(`pessoas/${p.id}`, { metodo: 'PATCH', corpo }); await listar(); return true; }).then((ok) => ok || (listar(), false));
    $('[data-postar]', li).onchange = (e) => mudar({ postar: e.target.checked });
    $('[data-ativo]', li).onchange = async (e) => {                        // da para voltar atras: avisa em vez de perguntar
      const ativo = e.target.checked;
      if (await mudar({ ativo }) && !ativo) recado(`${p.nome} saiu e não consegue mais entrar.`, false, { nome: 'Desfazer', fazer: () => mudar({ ativo: true }) });
    };
    $('[data-mais]', li).onclick = (e) => menu(e.currentTarget, [
      { nome: 'Criar outra senha', icone: 'roteiro', fazer: async () => {
        if (await confirmar(`Outra senha para ${p.nome}?`, 'A senha de agora deixa de valer e a pessoa precisa entrar de novo.', 'Criar senha', false)) tentar(async () => { await convite(await api(`pessoas/${p.id}/senha`, { metodo: 'POST' })); await listar(); });
      } },
      { nome: `Apagar ${p.nome}`, icone: 'lixo', perigo: true, fazer: async () => {
        const leva = p.historias ? `${plural(p.historias, 'história', 'histórias')} com as imagens e os vídeos` : 'O acesso';
        if (await confirmar(`Apagar ${p.nome}?`, `${leva} ${p.historias > 1 ? 'serão apagadas' : p.historias ? 'será apagada' : 'será apagado'} do servidor. Não dá para desfazer. Para só impedir a entrada, desligue “Pode entrar”.`, `Apagar ${p.nome}`)) tentar(async () => { await api(`pessoas/${p.id}`, { metodo: 'DELETE' }); await listar(); });
      } }]);
  });
}

function situacao(p) {
  const tem = p.historias ? `${plural(p.historias, 'história', 'histórias')}, ${mb(p.mb)}` : 'Nenhuma história';
  if (!p.ativo) return `Suspenso, não consegue entrar. ${tem}`;
  if (p.venceu) return 'A senha provisória venceu. Crie outra.';
  return p.entrou ? tem : 'Ainda não entrou';
}

/** Mostra a senha provisoria uma vez so, num texto pronto para mandar. */
function convite({ pessoa, senha }) {
  const texto = `Crecrole: ${location.origin}${location.pathname}\nNome: ${pessoa.nome}\nSenha provisória: ${senha}\nLigue o Tailscale antes de abrir.`;
  return caixa(html`<h2>Acesso de ${pessoa.nome}</h2><p>Mande isto para a pessoa. A senha só aparece agora, vale por 7 dias e será trocada na primeira entrada.</p>
    <textarea id="convite" rows="5" readonly aria-label="Texto para mandar">${texto}</textarea>
    <div class="fim"><button class="bt" data-valor="ok">Pronto</button><button class="bt forte" id="copiar">Copiar</button></div>`, (d) => {
    $('#copiar', d).onclick = (e) => {                     // sem https, o navegador so deixa copiar deste jeito
      $('#convite', d).select();
      e.target.textContent = document.execCommand('copy') ? 'Copiado' : 'Segure o texto para copiar';
    };
  });
}
