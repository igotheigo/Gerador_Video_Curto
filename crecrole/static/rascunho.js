// O roteiro que ainda nao chegou ao servidor fica neste aparelho: a rede do celular cai no meio da escrita.
// Cada texto sai com o numero da versao de onde partiu. Se outro aparelho escreveu nesse meio-tempo, a pessoa decide.
import { api, caixa, html, plural, recado } from './nucleo.js';

const memoria = {};                              // vale enquanto a pagina estiver aberta, se o navegador nao deixar guardar
const chave = (id) => `roteiro:${id}`;

/** { texto, rev, foram }: o texto, a versao de onde ele partiu e as marcas do que ja tentamos mandar. */
export function lerRascunho(id) {
  if (memoria[id]) return memoria[id];
  try { return JSON.parse(localStorage.getItem(chave(id))) || null; } catch { return null; }
}
export function porRascunho(id, texto, rev) { gravar(id, { foram: [], ...lerRascunho(id), texto, rev }); }
export function tirarRascunho(id) {
  delete memoria[id];
  try { localStorage.removeItem(chave(id)); } catch { /* so na memoria */ }
}
function gravar(id, r) {
  memoria[id] = r;
  try { localStorage.setItem(chave(id), JSON.stringify(r)); } catch { /* so na memoria */ }
}
/** Resumo curto de um texto, so para reconhecer o que saiu daqui (o do navegador exige https). */
function marca(t) {
  let a = 0xdeadbeef, b = 0x41c6ce57;
  for (let i = 0; i < t.length; i++) { const c = t.charCodeAt(i); a = Math.imul(a ^ c, 2654435761); b = Math.imul(b ^ c, 1597334677); }
  return `${t.length}-${(a >>> 0).toString(36)}${(b >>> 0).toString(36)}`;
}

/** Manda o rascunho. Devolve a historia como ficou, ou null se nao havia rascunho ou se a pessoa fechou a pergunta sem escolher. */
export async function mandarRascunho(id) {
  const r = lerRascunho(id);
  if (!r) return null;
  gravar(id, { ...r, foram: [...r.foram, marca(r.texto)].slice(-20) });
  let h;
  try {
    h = await api(`historias/${id}`, { metodo: 'PATCH', corpo: { roteiro: r.texto, texto_rev: r.rev } });
  } catch (e) {
    if (e.codigo !== 409) throw e;
    const { roteiro, texto_rev: rev } = e.dados, agora = lerRascunho(id);
    if (agora.foram.includes(marca(roteiro))) {      // o texto de la saiu daqui: foi so a resposta que se perdeu
      gravar(id, { ...agora, rev });
      return mandarRascunho(id);
    }
    return decidir(id, agora.texto, roteiro, rev);
  }
  const agora = lerRascunho(id);
  if (agora && agora.texto !== r.texto) gravar(id, { ...agora, rev: h.texto_rev }); else tirarRascunho(id);      // escreveu mais enquanto ia
  return h;
}

const cenas = (t) => plural(t.split('\n').filter((l) => l.trim() && !/^\s*[+#]/.test(l)).length, 'cena', 'cenas');
/** A primeira linha em que os dois textos se separam, para reconhecer qual e qual. */
function separam(a, b) {
  const x = a.split('\n'), y = b.split('\n'), i = Math.max(0, x.findIndex((l, k) => l !== y[k]));
  return [x[i], y[i]].map((l) => (l?.trim() ? `Linha ${i + 1}: ${l.trim().slice(0, 140)}` : `Linha ${i + 1}: vazia`));
}
async function decidir(id, meu, outro, rev) {
  const [a, b] = separam(meu, outro);
  const ficar = await caixa(html`<h2>O roteiro mudou em outro aparelho</h2><p class="leve">Os dois textos estão a salvo. Escolha qual fica, e dá para voltar atrás.</p>
    <div class="folha pilha junta duas-versoes"><div><b>Neste aparelho, ${cenas(meu)}</b><p class="leve mini">${a}</p></div><div><b>No outro, ${cenas(outro)}</b><p class="leve mini">${b}</p></div></div>
    <div class="fim"><button class="bt" data-valor="outro">Usar o do outro</button><button class="bt forte" data-valor="meu">Ficar com este</button></div>`);
  if (!ficar) return null;
  const vale = ficar === 'meu' ? meu : outro, sai = ficar === 'meu' ? outro : meu;
  const guardar = (roteiro, texto_rev) => api(`historias/${id}`, { metodo: 'PATCH', corpo: { roteiro, texto_rev } });
  const h = ficar === 'meu' ? await guardar(meu, rev) : await api(`historias/${id}`);
  tirarRascunho(id);
  recado(ficar === 'meu' ? 'Ficou o texto deste aparelho.' : 'Ficou o texto do outro aparelho.', false,
    { nome: 'Desfazer', fazer: () => dispatchEvent(new CustomEvent('trocar-roteiro', { detail: { id, de: vale, para: sai } })) });
  return h;
}
