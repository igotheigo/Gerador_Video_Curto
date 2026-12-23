// Ajudantes usados por todas as telas.
export const $ = (s, onde = document) => onde.querySelector(s);
export const $$ = (s, onde = document) => [...onde.querySelectorAll(s)];

class Cru { constructor(t) { this.t = t; } }
export const cru = (t) => new Cru(t);
const TROCA = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => TROCA[c]);
const valor = (v) => v instanceof Cru ? v.t : Array.isArray(v) ? v.map(valor).join('') : v === false || v == null ? '' : esc(v);
/** Monta HTML escapando tudo que vier de fora (nomes de arquivo, titulos, texto do roteiro). */
export const html = (partes, ...vs) => cru(partes.reduce((s, p, i) => s + p + (i < vs.length ? valor(vs[i]) : ''), ''));
export const pintar = (el, h) => { el.innerHTML = valor(h); return el; };

const DESENHOS = {
  volta: 'M15 5l-7 7 7 7', frente: 'M9 5l7 7-7 7', mais: 'M12 5v14M5 12h14', lixo: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
  toca: 'M7 4l13 8-13 8z', para: 'M7 5v14M17 5v14', sobe: 'M12 16V4M7 9l5-5 5 5M4 16v4h16v-4', baixa: 'M12 4v12M7 11l5 5 5-5M4 20h16',
  fecha: 'M6 6l12 12M18 6L6 18', certo: 'M5 13l4 4L19 7', microfone: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM6 11a6 6 0 0 0 12 0M12 17v4',
  pessoa: 'M12 4a4 4 0 1 1 0 8a4 4 0 0 1 0-8zM4 21c0-4.5 3.5-7 8-7s8 2.5 8 7',
};
export const GRAVURA = html`<svg viewBox="0 0 200 220" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><g fill="none" stroke="#17203b" stroke-width="5" stroke-linecap="round">
  <path d="M-5 176c40-10 80 6 120-2s60-8 95 0M20 192h34M88 196h40M150 190h30M60 208h50M140 208h40"/><circle cx="146" cy="50" r="20" fill="#17203b"/>
  <path d="M146 18v-8M146 90v-8M114 50h-8M186 50h-8M123 27l-6-6M169 27l6-6M123 73l-6 6M169 73l6 6"/>
  <path stroke-width="17" d="M66 172V74M66 128h-24q-8 0-8-8V98M66 112h22q9 0 9-9V88"/></g><path fill="none" stroke-width="2.6" stroke-dasharray="7 8" stroke-linecap="round" d="M62 168V76M70 168V76" style="stroke:var(--papel)"/></svg>`;
export const icone = (n) => cru(`<svg class="icone" viewBox="0 0 24 24" aria-hidden="true"><path d="${DESENHOS[n]}"/></svg>`);

export const base = 'api/';
export async function api(caminho, { metodo = 'GET', corpo } = {}) {
  let r;
  try {
    r = await fetch(base + caminho, { method: metodo, headers: { 'X-Crecrole': '1', ...(corpo ? { 'Content-Type': 'application/json' } : {}) },
      body: corpo ? JSON.stringify(corpo) : undefined });
  } catch {
    throw new Error('Sem conexão com o servidor. Confira o Tailscale e tente de novo.');
  }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) dispatchEvent(new Event('fora'));
  if (!r.ok) throw Object.assign(new Error(d.erro || `O servidor respondeu com erro ${r.status}.`), { codigo: r.status });
  return d;
}
/** Envia um arquivo mostrando quanto ja foi. */
export function enviar(caminho, arquivo, nome, aoAndar) {
  return new Promise((ok, falha) => {
    const x = new XMLHttpRequest(), f = new FormData();
    f.append('arquivo', arquivo, nome || arquivo.name);
    x.open('POST', base + caminho);
    x.setRequestHeader('X-Crecrole', '1');
    x.upload.onprogress = (e) => e.lengthComputable && aoAndar?.(e.loaded / e.total);
    x.onload = () => {
      let d = {};
      try { d = JSON.parse(x.responseText); } catch { /* resposta sem JSON */ }
      x.status < 300 ? ok(d) : falha(Object.assign(new Error(d.erro || `O envio falhou (erro ${x.status}).`), { codigo: x.status }));
      if (x.status === 401) dispatchEvent(new Event('fora'));
    };
    x.onerror = () => falha(new Error('O envio caiu no meio. Confira a conexão e tente de novo.'));
    x.send(f);
  });
}

export const limparRecados = () => $$('#recados > :not(.erro)').forEach((d) => d.remove());
export function recado(texto, erro = false) {
  limparRecados();
  const d = document.createElement('div');
  d.textContent = texto;
  d.classList.toggle('erro', erro);
  $('#recados').append(d);
  setTimeout(() => d.remove(), erro ? 8000 : 3500);
}
/** Roda uma acao; se der errado, mostra o motivo. Devolve undefined em caso de erro. */
export async function tentar(f) {
  try { return await f(); } catch (e) { if (e.codigo !== 401) { console.error(e); recado(e.message, true); } }
}

/** Caixa de dialogo. Devolve o valor do botao tocado (ou null se fechou). */
export function caixa(conteudo, aoAbrir) {
  const d = $('#caixa');
  pintar(d, conteudo);
  return new Promise((ok) => {
    d.returnValue = '';
    d.onclick = (e) => {
      const b = e.target.closest('[data-valor]');
      if (b) d.close(b.dataset.valor); else if (e.target === d) d.close('');
    };
    d.onclose = () => ok(d.returnValue || null);
    d.showModal();
    aoAbrir?.(d);
  });
}
export const confirmar = async (titulo, texto, botao) => (await caixa(html`<h2>${titulo}</h2><p>${texto}</p>
  <div class="fim"><button class="bt quieto" data-valor="">Voltar</button><button class="bt perigo" data-valor="sim">${botao}</button></div>`)) === 'sim';

export const minutos = (s) => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`;
export const segundos = (s) => `${(+s).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} s`;
export const mb = (n) => `${(+n).toLocaleString('pt-BR', { maximumFractionDigits: n < 10 ? 1 : 0 })} MB`;
export const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
export function escolherArquivos(aceita, varios = false) {
  return new Promise((ok) => {
    const i = Object.assign(document.createElement('input'), { type: 'file', accept: aceita, multiple: varios });
    i.onchange = () => ok([...i.files]);
    i.oncancel = () => ok([]);
    i.click();
  });
}

// Um som por vez: tocar outro para o anterior.
let tocando = null;
export function tocar(url, botao) {
  const mesmo = tocando?.botao === botao;
  tocando?.som.pause();
  if (tocando?.botao) pintar(tocando.botao, tocando.rotulo);
  tocando = null;
  if (mesmo) return;
  const som = new Audio(url);
  tocando = { som, botao, rotulo: cru(botao.innerHTML) };
  pintar(botao, html`${icone('para')}${botao.textContent.trim() ? 'Parar' : ''}`);
  const fim = () => { if (tocando?.som === som) { pintar(botao, tocando.rotulo); tocando = null; } };
  som.onended = fim;
  som.play().catch(() => { fim(); recado('Não consegui tocar esse som.', true); });
}
