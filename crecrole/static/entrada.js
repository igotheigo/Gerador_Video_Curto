// Porta de entrada: primeiro acesso, nome e senha, e a troca da senha provisoria.
// Abre por cima da tela: se a sessao vencer no meio do trabalho, o que estava escrito continua embaixo.
import { $, api, GRAVURA, html, pintar } from './nucleo.js';

export let eu = null;
let abrindo = null;
/** Resolve quando houver alguem dentro. */
export const porta = () => (abrindo ||= abrir().finally(() => { abrindo = null; }));

async function abrir() {
  const d = $('#porta');
  let r = await api('eu');
  while (r.estado !== 'dentro') r = await pedir(d, r);
  const antes = eu;
  eu = r.eu;
  d.onclose = null;
  if (d.open) d.close();
  pintar(d, '');
  if (antes && antes.id !== eu.id) { location.hash = '#/'; location.reload(); await new Promise(() => {}); }
  if (antes) dispatchEvent(new Event('dentro'));
}

const campoNome = html`<label class="campo"><span>Nome</span><input type="text" name="nome" maxlength="30" autocomplete="username" autocapitalize="words" spellcheck="false" required></label>`;
export const campoSenha = (nome, rotulo, nova) => html`<div class="campo"><label for="c-${nome}">${rotulo}</label><div class="com-olho">
  <input type="password" id="c-${nome}" name="${nome}" maxlength="200" autocomplete="${nova ? 'new' : 'current'}-password" required ${nova ? html`minlength="8" aria-describedby="d-${nome}"` : ''}>
  <button type="button" data-olho aria-pressed="false">Mostrar</button></div>${nova ? html`<small id="d-${nome}">Pelo menos 8 letras ou números.</small>` : ''}</div>`;
export function olhos(onde) {
  onde.querySelectorAll('[data-olho]').forEach((b) => { b.onclick = () => {
    const i = b.previousElementSibling, ver = i.type === 'password';
    i.type = ver ? 'text' : 'password';
    b.textContent = ver ? 'Esconder' : 'Mostrar';
    b.setAttribute('aria-pressed', ver);
  }; });
}

const FORMAS = {
  entrar: () => ({ para: 'entrar', botao: 'Entrar', corpo: html`${campoNome}${campoSenha('senha', 'Senha')}`, pe: 'Esqueceu a senha? Peça outra ao administrador.' }),
  comecar: () => ({ para: 'comecar', botao: 'Criar conta', titulo: 'Crie a conta do administrador', texto: 'O código apareceu no terminal, no fim da instalação.',
    corpo: html`<label class="campo"><span>Código</span><input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" placeholder="0000-0000" maxlength="12" required></label>${campoNome}${campoSenha('senha', 'Senha', true)}` }),
  trocar: (r) => ({ para: 'senha', botao: 'Guardar senha', titulo: `Olá, ${r.eu.nome}`, texto: 'Crie a sua senha. É ela que vale daqui para a frente.', corpo: campoSenha('nova', 'Senha nova', true), sair: true }),
};

function pedir(d, r) {
  const f = FORMAS[r.estado](r);
  return new Promise((ok) => {
    pintar(d, html`<div class="folheto capa cor-1"><h1>Crecrole</h1><span class="gravura">${GRAVURA}</span>
      <form class="pilha">${f.titulo ? html`<div><h2>${f.titulo}</h2><p>${f.texto}</p></div>` : ''}${f.corpo}
        <p class="nota erro" role="alert" hidden></p><button class="bt forte">${f.botao}</button>
        ${f.sair ? html`<button type="button" class="bt quieto" id="desistir">Sair</button>` : ''}${f.pe ? html`<small>${f.pe}</small>` : ''}</form></div>`);
    olhos(d);
    const form = $('form', d), nota = $('.nota', d), b = $('.forte', d);
    const mandar = async (para, corpo) => {
      b.disabled = true;
      nota.hidden = true;
      try {
        await api(para, { metodo: 'POST', corpo });
        ok(await api('eu'));
      } catch (e) {
        nota.textContent = e.message;
        nota.hidden = false;
        b.disabled = false;
      }
    };
    form.onsubmit = (e) => { e.preventDefault(); mandar(f.para, Object.fromEntries(new FormData(form))); };
    if (f.sair) $('#desistir', d).onclick = () => mandar('sair', {});
    d.onclose = () => d.showModal();                      // Esc nao pula a porta
    if (!d.open) d.showModal();
    $('input', d).focus();
  });
}
