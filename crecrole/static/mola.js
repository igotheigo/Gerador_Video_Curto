// Molas e gestos, conforme o APPLE.md (capitulos 1 a 10 e 14). Nada aqui conhece as telas.
// Uma mola sempre parte do que esta na tela, na velocidade de agora: da para interromper, inverter e agarrar no meio.

export const quieto = matchMedia('(prefers-reduced-motion: reduce)');
const vivas = new Set();
let antes = 0;

function girar(agora) {
  const dt = Math.min(0.064, Math.max(0.001, (agora - antes) / 1000));
  antes = agora;
  for (const m of [...vivas]) m.andar(dt);
  if (vivas.size) requestAnimationFrame(girar);
}

/** amort: 1 = para sem quique; 0,8 = quique leve, so depois de um gesto com embalo. resp: segundos para chegar. */
export class Mola {
  constructor(aoMudar, valor = 0) { Object.assign(this, { aoMudar, valor, vel: 0, alvo: valor }); }

  /** Vai ate o alvo. Chamar de novo no meio so troca o alvo: a velocidade continua. */
  ir(alvo, { amort = 1, resp = 0.4, vel = this.vel, fim } = {}) {
    Object.assign(this, { alvo, amort, resp, vel, fim });
    if (!vivas.size) { antes = performance.now(); requestAnimationFrame(girar); }
    vivas.add(this);
    return this;
  }

  /** Cola no dedo: vale o valor dado, sem animar. */
  por(valor) {
    vivas.delete(this);
    this.valor = this.alvo = valor;
    this.vel = 0;
    this.aoMudar(valor);
    return this;
  }

  get andando() { return vivas.has(this); }

  andar(t) {
    const w = 2 * Math.PI / this.resp, z = this.amort, x = this.valor - this.alvo, v = this.vel;
    if (z >= 1) {
      const c = v + w * x, e = Math.exp(-w * t);
      this.valor = this.alvo + (x + c * t) * e;
      this.vel = (c - w * (x + c * t)) * e;
    } else {
      const d = w * Math.sqrt(1 - z * z), e = Math.exp(-z * w * t), s = Math.sin(d * t), k = Math.cos(d * t);
      this.valor = this.alvo + e * (x * k + (v + z * w * x) / d * s);
      this.vel = e * (v * k - (w * w * x + z * w * v) / d * s);
    }
    const perto = this.precisao || 0.3;
    if (Math.abs(this.valor - this.alvo) < perto && Math.abs(this.vel) < perto * 12) {
      const { fim } = this;
      this.por(this.alvo);
      fim?.();
    } else this.aoMudar(this.valor);
  }
}

/** Onde um arremesso vai parar: a mesma conta da rolagem da Apple. */
export const projetar = (vel, freio = 0.998) => vel / 1000 * freio / (1 - freio);
/** Passou da borda: acompanha cada vez menos. */
export const elastico = (sobra, tamanho, k = 0.55) => sobra * tamanho * k / (tamanho + k * Math.abs(sobra));
export const naBorda = (v, min, max, tamanho) => v < min ? min + elastico(v - min, tamanho) : v > max ? max + elastico(v - max, tamanho) : v;

/** Segue o dedo desde onde ele pegou. So comeca depois de 10 px na direcao certa, e entrega a velocidade ao soltar.
    eixo: 'x', 'y' ou null (os dois, sem espera). vale(e) pode recusar; ja(e) dispensa a espera, para pegar algo em movimento. */
export function gesto(el, { eixo = null, vale, ja, comecar, mover, soltar }) {
  el.addEventListener('pointerdown', (e) => {
    if (e.button || !e.isPrimary || (vale && !vale(e))) return;
    let rastro = [[e.timeStamp, e.clientX, e.clientY]], pego = !eixo || !!ja?.(e), base = { x: e.clientX, y: e.clientY };
    if (pego) { e.preventDefault(); el.setPointerCapture(e.pointerId); comecar?.(e); }
    const anda = (m) => {
      if (m.pointerId !== e.pointerId) return;
      const dx = m.clientX - base.x, dy = m.clientY - base.y;
      if (!pego) {
        const [certo, outro] = eixo === 'x' ? [dx, dy] : [dy, dx];
        if (Math.abs(outro) > 10 && Math.abs(outro) > Math.abs(certo)) return larga();
        if (Math.abs(certo) < 10) return;
        pego = true;
        base = eixo === 'x' ? { x: base.x + Math.sign(dx) * 10, y: base.y } : { x: base.x, y: base.y + Math.sign(dy) * 10 };   // sem salto ao pegar
        el.setPointerCapture(e.pointerId);
        comecar?.(e);
      }
      rastro.push([m.timeStamp, m.clientX, m.clientY]);
      rastro = rastro.filter(([t]) => m.timeStamp - t < 90);
      mover(m.clientX - base.x, m.clientY - base.y, m);
    };
    const solta = (m) => {
      if (m.pointerId !== e.pointerId) return;
      larga();
      if (!pego) return;
      const [t0, x0, y0] = rastro[0], [t1, x1, y1] = rastro.at(-1), dt = (t1 - t0) / 1000, parado = m.timeStamp - t1 > 80 || dt < 0.008;
      if (eixo) el.addEventListener('click', (c) => { c.preventDefault(); c.stopPropagation(); }, { capture: true, once: true, signal: AbortSignal.timeout(80) });
      soltar({ x: parado ? 0 : (x1 - x0) / dt, y: parado ? 0 : (y1 - y0) / dt }, { dx: m.clientX - base.x, dy: m.clientY - base.y }, m);
    };
    const larga = () => { removeEventListener('pointermove', anda); removeEventListener('pointerup', solta); removeEventListener('pointercancel', solta); };
    addEventListener('pointermove', anda);
    addEventListener('pointerup', solta);
    addEventListener('pointercancel', solta);
  });
}

/** Vibracao curta, so onde algo encaixa, termina ou da errado. */
export const vibrar = (...ms) => { try { navigator.vibrate?.(ms.length ? ms : 30); } catch { /* aparelho sem vibracao */ } };

/** Conteudo que chega: de um lado, na direcao em que a pessoa andou. Voltar faz o caminho contrario. */
export function chegar(el, lado = 0) {
  if (!el) return;
  const m = new Mola((p) => {
    el.style.opacity = p < 1 ? Math.max(0, p) : '';
    el.style.transform = p < 1 && !quieto.matches && lado ? `translateX(${(1 - p) * lado * 36}px)` : '';
  });
  m.precisao = 0.004;
  m.por(0).ir(1, { resp: 0.35 });
}

/** Pilula que marca o item escolhido e desliza ate o proximo. Arrastar leva a pilula com o dedo.
    de: o el.molas de uma versao anterior da mesma peca, para a pilula continuar de onde estava. */
export function trilho(el, { itens, atual, escolher, de }) {
  let p = el.querySelector(':scope > .pilula');
  if (!p) { p = document.createElement('i'); p.className = 'pilula'; p.setAttribute('aria-hidden', 'true'); el.prepend(p); }
  const lista = () => itens().filter((x) => x.offsetWidth);
  const m = el.molas ||= { x: new Mola((v) => { p.style.transform = `translateX(${v}px)`; }), w: new Mola((v) => { p.style.width = `${v}px`; }) };
  const levar = (i, op) => { m.x.ir(i.offsetLeft, op); m.w.ir(i.offsetWidth, op && { ...op, vel: 0 }); };
  const alvo = atual();
  p.hidden = !alvo?.offsetWidth;
  if (!alvo?.offsetWidth) return;
  if (de && !el.pronto && !quieto.matches) { m.x.por(de.x.valor); m.w.por(de.w.valor); m.x.ir(alvo.offsetLeft, { vel: de.x.vel }); m.w.ir(alvo.offsetWidth, { vel: de.w.vel }); }
  else if (el.pronto && !quieto.matches) levar(alvo); else { m.x.por(alvo.offsetLeft); m.w.por(alvo.offsetWidth); }
  if (el.pronto) return;
  el.pronto = true;
  new ResizeObserver(() => { const i = atual(); if (i?.offsetWidth && !m.x.andando) { m.x.por(i.offsetLeft); m.w.por(i.offsetWidth); } p.hidden = !i?.offsetWidth; }).observe(el);
  let x0 = 0;
  const perto = (x) => lista().reduce((a, b) => Math.abs(b.offsetLeft + b.offsetWidth / 2 - x) < Math.abs(a.offsetLeft + a.offsetWidth / 2 - x) ? b : a);
  gesto(el, {
    eixo: 'x',
    vale: (e) => { const i = atual(), r = i?.getBoundingClientRect(); return r && e.clientX >= r.left && e.clientX <= r.right; },     // so agarrando a propria pilula
    comecar: () => { x0 = m.x.valor; },
    mover: (dx) => { const l = lista(), fim = l.at(-1); m.x.por(naBorda(x0 + dx, l[0].offsetLeft, fim.offsetLeft + fim.offsetWidth - m.w.valor, el.offsetWidth)); },
    soltar: (v) => {
      const i = perto(m.x.valor + m.w.valor / 2 + projetar(v.x, 0.99));
      levar(i, { amort: 0.8, resp: 0.35, vel: v.x });
      if (i !== atual()) { vibrar(); escolher(i); }
    },
  });
}
