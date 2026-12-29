// Lista de efeitos sonoros com busca e grupos: a mesma no Roteiro (para usar) e em Voz e som (para conhecer).
import { $, $$, base, html, icone, pintar, tocar } from './nucleo.js';

const simples = (t) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
const dura = (s) => (s.seg >= 1.5 ? `${Math.round(s.seg)}\u00a0s` : '');                // so diz quando ele demora

/** `acoes(s)` devolve os botoes de cada linha, depois do Ouvir. `vazio` e o que dizer quando nada combina. */
export function listaDeSons(el, sons, acoes, vazio) {
  const grupos = [...new Set(sons.map((s) => s.grupo))], chave = sons.map((s) => simples([s.nome, s.toca, ...s.tambem, s.grupo].join(' ')));
  pintar(el, html`<div class="procurar"><label class="so-leitor" for="busca-som">Procurar um som</label><input type="search" id="busca-som" placeholder="Procurar" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search">
      <label class="so-leitor" for="grupo-som">Grupo</label><select id="grupo-som"><option value="">Todos</option>${grupos.map((g) => html`<option>${g}</option>`)}</select></div>
    <p class="so-leitor" role="status" id="achei-som"></p>
    <ul class="lista sons folha rente">${grupos.map((g) => html`<li class="grupo" data-g="${g}"><h3>${g}</h3></li>${sons.map((s, i) => (s.grupo !== g ? '' : html`<li data-i="${i}"><span>${s.nome}<small class="leve">${[s.toca, dura(s)].filter(Boolean).join(' · ')}</small></span>
      <button class="bt menor quieto" data-ouvir="${s.nome}" aria-label="Ouvir ${s.nome}">${icone('toca')}</button>${acoes(s)}</li>`))}`)}<li class="nada" hidden><span class="leve">${vazio}</span></li></ul>`);
  const busca = $('#busca-som', el), grupo = $('#grupo-som', el), itens = $$('li[data-i]', el), titulos = $$('li.grupo', el);
  const filtrar = () => {
    const ps = simples(busca.value).split(/\s+/).filter(Boolean), tem = new Set();
    for (const li of itens) {
      const s = sons[li.dataset.i], serve = (!grupo.value || s.grupo === grupo.value) && ps.every((p) => chave[li.dataset.i].includes(p));
      li.hidden = !serve;
      if (serve) tem.add(s.grupo);
    }
    for (const t of titulos) t.hidden = !tem.has(t.dataset.g);
    $('.nada', el).hidden = tem.size > 0;
    $('.lista', el).scrollTop = 0;
    const n = itens.filter((li) => !li.hidden).length;
    $('#achei-som', el).textContent = ps.length || grupo.value ? (n === 1 ? '1 som' : `${n} sons`) : '';
  };
  busca.oninput = grupo.onchange = filtrar;
  busca.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); busca.blur(); } };
  $$('[data-ouvir]', el).forEach((b) => { b.onclick = (e) => { e.stopPropagation(); tocar(`${base}sons/${encodeURIComponent(b.dataset.ouvir)}/ouvir`, b); }; });
}
