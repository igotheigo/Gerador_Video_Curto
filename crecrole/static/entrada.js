// Porta de entrada: primeiro acesso, nome e senha, e a troca da senha provisoria.
// Abre por cima da tela: se a sessao vencer no meio do trabalho, o que estava escrito continua embaixo.
import { $, api, html, pintar } from './nucleo.js';
import { chegar, vibrar } from './mola.js';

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
  <input type="password" id="c-${nome}" name="${nome}" maxlength="200" autocomplete="${nova ? 'new' : 'current'}-password" required ${nova ? html`minlength="8" data-nova aria-describedby="medida"` : ''}>
  <button type="button" data-olho aria-pressed="false">Mostrar</button></div></div>`;
export const medida = html`<small class="medida" id="medida" role="status">Pelo menos 8 letras ou números.</small>`;
export function olhos(onde) {
  onde.querySelectorAll('[data-olho]').forEach((b) => { b.onclick = () => {
    const i = b.previousElementSibling, ver = i.type === 'password';
    i.type = ver ? 'text' : 'password';
    b.textContent = ver ? 'Esconder' : 'Mostrar';
    b.setAttribute('aria-pressed', ver);
  }; });
  const nova = $('[data-nova]', onde), m = $('#medida', onde);           // diz enquanto a pessoa digita, nao so depois de enviar
  if (nova) nova.oninput = () => {
    const n = 8 - nova.value.length;
    m.textContent = !nova.value ? 'Pelo menos 8 letras ou números.' : n > 0 ? `${n === 1 ? 'Falta 1 letra' : `Faltam ${n} letras`} ou números.` : 'Tamanho certo.';
    m.classList.toggle('bom', n <= 0);
  };
}

const FORMAS = {
  entrar: () => ({ para: 'entrar', botao: 'Entrar', titulo: 'Crecrole', texto: 'Entre com o seu nome e a sua senha.', corpo: html`${campoNome}${campoSenha('senha', 'Senha')}`, pe: html`<small>Esqueceu a senha? Peça outra ao administrador.</small>` }),
  comecar: () => ({ para: 'comecar', botao: 'Criar conta', titulo: 'Crie a conta do administrador', texto: 'O código apareceu no terminal, no fim da instalação.',
    corpo: html`<label class="campo"><span>Código</span><input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" placeholder="0000-0000" maxlength="12" required></label>${campoNome}${campoSenha('senha', 'Senha', true)}`, meio: medida }),
  trocar: (r) => ({ para: 'senha', botao: 'Guardar senha', titulo: `Olá, ${r.eu.nome}`, texto: 'Crie a sua senha. É ela que vale daqui para a frente.', corpo: campoSenha('nova', 'Senha', true), meio: medida, sair: true }),
};

function pedir(d, r) {
  const f = FORMAS[r.estado](r);
  return new Promise((ok) => {
    pintar(d, html`<div class="entrada"><div class="cara"><img class="marca-casa" src="s/icone.svg" alt=""><h1>${f.titulo}</h1><p class="leve">${f.texto}</p></div>
      <form class="pilha"><div class="pilha junta"><div class="juntos">${f.corpo}</div>${f.meio || ''}</div><p class="nota erro" role="alert" hidden></p>
        <button class="bt forte">${f.botao}</button>${f.sair ? html`<button type="button" class="bt quieto" id="desistir">Sair</button>` : ''}${f.pe || ''}</form></div>`);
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
        vibrar(30, 60, 30);
      }
    };
    form.onsubmit = (e) => { e.preventDefault(); mandar(f.para, Object.fromEntries(new FormData(form))); };
    if (f.sair) $('#desistir', d).onclick = () => mandar('sair', {});
    d.onclose = () => d.showModal();                      // Esc nao pula a porta
    if (!d.open) d.showModal();
    chegar($('.entrada', d));
    $('input', d).focus();
  });
}
