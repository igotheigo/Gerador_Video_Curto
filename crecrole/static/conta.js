// Tela da conta: senha, sair e, para o administrador, as pessoas.
import { $, $$, api, caixa, confirmar, cru, html, icone, mb, pintar, plural, recado, tentar } from './nucleo.js';
import { campoSenha, eu, olhos } from './entrada.js';

export async function telaConta(app) {
  document.title = 'Conta | Crecrole';
  pintar(app, html`<header class="topo"><div class="marca-casa"><a class="bt quieto" href="#/" aria-label="Voltar para as histórias">${icone('volta')}</a><h1>${eu.nome}</h1></div></header>
    <div class="corpo estreito secoes">
      <section class="pilha">
        <details class="ajuda"><summary>Trocar a minha senha</summary><form class="pilha" id="f-senha">
          <input type="text" name="nome" value="${eu.nome}" autocomplete="username" hidden>${campoSenha('atual', 'Senha atual')}${campoSenha('nova', 'Senha nova', true)}
          <div><button class="bt">Trocar senha</button></div></form></details>
        <div class="linha"><button class="bt" data-sair>Sair</button><button class="bt quieto" data-sair="todos">Sair de todos os aparelhos</button></div></section>
      ${eu.admin ? html`<section id="s-pessoas" class="pilha"></section>` : ''}</div>`);
  olhos(app);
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
  if (eu.admin) await listar();
}

async function listar() {
  const lista = await tentar(() => api('pessoas')), el = $('#s-pessoas');
  if (!lista || !el) return;
  const outras = lista.filter((p) => p.id !== eu.id);
  pintar(el, html`<h2>Pessoas</h2><p class="leve">Cada pessoa vê só as próprias histórias. As músicas e os efeitos sonoros são de todos.</p>
    <form class="linha" id="f-pessoa"><label class="campo" style="flex:1;min-width:11rem"><span>Nome da pessoa</span><input type="text" maxlength="30" autocomplete="off" autocapitalize="words" required></label><button class="bt" style="align-self:end">Criar acesso</button></form>
    ${outras.length ? html`<ul class="pessoas">${outras.map((p) => html`<li data-id="${p.id}" class="pilha junta"><div><h3>${p.nome}</h3><p class="mini ${p.ativo && !p.venceu ? 'leve' : 'falta'}">${situacao(p)}</p></div>
      <label class="marca"><input type="checkbox" data-postar ${p.postar ? cru('checked') : ''}>Pode postar nas redes</label>
      <div class="linha"><button class="bt menor" data-senha>Nova senha</button><button class="bt menor" data-ativo="${p.ativo ? '' : '1'}">${p.ativo ? 'Suspender' : 'Liberar'}</button><button class="bt menor quieto perigo" data-apagar>Apagar</button></div></li>`)}</ul>
      <p class="leve mini">“Pode postar nas redes” começa a valer quando o agendamento chegar ao Crecrole. As postagens vão sair nas suas contas.</p>` : ''}`);
  $('#f-pessoa').onsubmit = (e) => { e.preventDefault(); const nome = $('input', e.target).value; tentar(async () => { await convite(await api('pessoas', { metodo: 'POST', corpo: { nome } })); await listar(); }); };
  $$('.pessoas > li', el).forEach((li) => {
    const p = outras.find((x) => x.id === li.dataset.id), mudar = (corpo) => tentar(async () => { await api(`pessoas/${p.id}`, { metodo: 'PATCH', corpo }); await listar(); });
    $('[data-postar]', li).onchange = (e) => mudar({ postar: e.target.checked });
    $('[data-ativo]', li).onclick = async (e) => {
      const ativo = !!e.currentTarget.dataset.ativo;
      if (ativo || await confirmar(`Suspender ${p.nome}?`, 'A pessoa sai na hora e não consegue mais entrar. As histórias dela continuam guardadas.', 'Suspender')) mudar({ ativo });
    };
    $('[data-senha]', li).onclick = async () => {
      if (await confirmar(`Nova senha para ${p.nome}?`, 'A senha de agora deixa de valer e a pessoa precisa entrar de novo.', 'Criar senha')) tentar(async () => { await convite(await api(`pessoas/${p.id}/senha`, { metodo: 'POST' })); await listar(); });
    };
    $('[data-apagar]', li).onclick = async () => {
      const leva = p.historias ? `${plural(p.historias, 'história', 'histórias')} com as imagens e os vídeos` : 'O acesso';
      if (await confirmar(`Apagar ${p.nome}?`, `${leva} ${p.historias > 1 ? 'serão apagadas' : p.historias ? 'será apagada' : 'será apagado'} do servidor. Não dá para desfazer. Para só impedir a entrada, use Suspender.`, `Apagar ${p.nome}`)) tentar(async () => { await api(`pessoas/${p.id}`, { metodo: 'DELETE' }); await listar(); });
    };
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
    <div class="fim"><button class="bt" id="copiar">Copiar</button><button class="bt forte" data-valor="ok">Pronto</button></div>`, (d) => {
    $('#copiar', d).onclick = (e) => {                     // sem https, o navegador so deixa copiar deste jeito
      $('#convite', d).select();
      e.target.textContent = document.execCommand('copy') ? 'Copiado' : 'Segure o texto para copiar';
    };
  });
}
