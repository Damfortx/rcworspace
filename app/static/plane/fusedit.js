// Taller de aviones RC — editor del fuselaje (contrato v3 §6.3): perfil lateral donde se arrastran lomo y panza, planta para el ancho, y la sección
// del punto elegido para redondearla o dejarla en caja. La primera vez que se toca un punto, las secciones del tipo se copian a fuselage.sections
// (fuselaje libre); «Volver a la forma original» las quita. El dibujo sale de bodygeo.js: lo que se ve es lo que se imprime.
import { fuseProfile, fuseSections, silhouette, ringPt, bodyOf } from './bodygeo.js?v=1';
import { fuseDims, clamp, clone, isOn } from './geom.js?v=3';
import { fmt } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { half, twinY } from './twin.js?v=1';
import { tip as help } from './tips.js?v=1';

const W = 300, PAD = 10, r3 = (v) => Math.round(v * 1000) / 1000;
let mode = 'side', sel = 3;

// filas editables; el clásico (fórmula de v1) se muestrea en 8 secciones
function rowsOf(d) {
  const S = fuseSections(d); if (S) return S.map((s) => clone(s));
  const L = +d.fuselage.length, WW = +d.fuselage.width, H = +d.fuselage.height;
  return [0, 0.08, 0.2, 0.34, 0.5, 0.66, 0.83, 1].map((x) => { const q = fuseDims(d, x * L), h = (q.zt - q.zb) / 2; return { x, w: r3(2 * q.a / WW), top: r3(h / H), bot: r3(h / H), nt: clamp(r3(q.n), 1.6, 12), nb: clamp(r3(q.n), 1.6, 12), zc: r3((q.zt + q.zb) / 2 / H) }; });
}
const pts = (d) => { const L = +d.fuselage.length; return rowsOf(d).map((s) => { const X = s.x * L, D = fuseDims(d, X); return { ...s, X, y: D.a, zt: D.zt, zb: D.zb, zm: D.zm ?? D.zc }; }); };
function frame(d) {
  const p = fuseProfile(d, 70), L = p.length, zs = mode === 'side' ? [...p.side.top.map((q) => q[1]), ...p.side.bot.map((q) => q[1])] : p.plan.flatMap((q) => [q[1], -q[1]]), z0 = Math.min(...zs), z1 = Math.max(...zs), sc = Math.min((W - 2 * PAD) / L, 120 / Math.max(20, z1 - z0)), H = Math.max(92, (z1 - z0) * sc + 46), my = H / 2 + (z0 + z1) / 2 * sc, ox = (W - L * sc) / 2;
  return { p, L, sc, H, X: (x) => ox + x * sc, Y: (z) => my - z * sc };
}
function mainSvg(d, getAf) {
  const F = frame(d), { p, X, Y } = F, f = (v) => v.toFixed(1), path = (P) => P.map(([a, b], i) => `${i ? 'L' : 'M'}${f(X(a))} ${f(Y(b))}`).join('');
  let ctxt = '';
  try {                                                                    // el resto del avión, tenue, para saber qué hay en cada sitio
    const S = silhouette(half(d), getAf)[mode === 'side' ? 'side' : 'top'], T = mode === 'side' ? `matrix(${f(F.sc * 1000) / 1000} 0 0 ${f(F.sc * 1000) / 1000} ${f(X(0))} ${f(Y(0))})` : `matrix(0 ${-F.sc.toFixed(4)} ${F.sc.toFixed(4)} 0 ${f(X(0))} ${f(Y(0))})`;
    ctxt = `<g transform="${T}">${S.parts.filter((q) => !['fuselage', 'prop'].includes(q.k)).map((q) => `<path class="fx-${q.k}" d="${q.d}"/>`).join('')}</g>`;
  } catch { /* sin perfil todavía */ }
  const body = mode === 'side' ? path(p.side.top) + path(p.side.bot.slice().reverse()).replace('M', 'L') + 'Z' : path(p.plan) + path(p.plan.slice().reverse().map(([a, b]) => [a, -b])).replace('M', 'L') + 'Z';
  let o = `<rect class="pfbg" width="${W}" height="${f(F.H)}"/><line class="pfgr" x1="0" x2="${W}" y1="${f(Y(0))}" y2="${f(Y(0))}"/><g class="fxctx">${ctxt}</g><path class="fxb" d="${body}"/>`;
  pts(d).forEach((q, i) => {
    const on = i === sel, a = mode === 'side' ? [q.zt, q.zb] : [q.y, -q.y];
    o += `<line class="pfn ${on ? 'on' : ''}" x1="${f(X(q.X))}" x2="${f(X(q.X))}" y1="${f(Y(a[0]))}" y2="${f(Y(a[1]))}"/>`;
    for (const [w, v] of mode === 'side' ? [['top', a[0]], ['bot', a[1]]] : [['w', a[0]], ['w2', a[1]]]) o += `<g class="fxd pfd ${on ? 'on' : ''}" data-i="${i}" data-w="${w}" tabindex="0" role="slider" aria-label="${{ top: 'Lomo', bot: 'Panza', w: 'Ancho', w2: 'Ancho' }[w]} en ${Math.round(q.X)} mm"><circle class="hit" cx="${f(X(q.X))}" cy="${f(Y(v))}" r="11"/><circle class="k ${w === 'top' || w === 'w' ? 'le' : 'te'}" cx="${f(X(q.X))}" cy="${f(Y(v))}" r="4.6"/></g>`;
  });
  return `<svg class="pfsvg fxsvg" viewBox="0 0 ${W} ${f(F.H)}" role="application" aria-label="Perfil del cuerpo: arrastra los puntos">${o}<text class="pfl" x="6" y="${f(F.H - 4)}">morro</text><text class="pfl e" x="${W - 6}" y="${f(F.H - 4)}">cola · ${fmt(F.L)} mm</text><text class="pftip"></text></svg>`;
}
function secSvg(d) {
  const q = pts(d)[clamp(sel, 0, pts(d).length - 1)], B = bodyOf(d).F, sec = B ? B.prof(q.X) : null, P = []; for (let k = 0; k <= 48; k++) { const t = 2 * Math.PI * k / 48, D = fuseDims(d, q.X); P.push(sec ? ringPt(sec, t) : [D.a * Math.cos(t), D.zc + (D.zt - D.zb) / 2 * Math.sin(t)]); }
  const ys = P.map((p) => p[0]), zs = P.map((p) => p[1]), m = Math.max(Math.max(...ys) * 2, Math.max(...zs) - Math.min(...zs)), c = (Math.max(...zs) + Math.min(...zs)) / 2, sc = 62 / m;
  return `<svg class="fxsec" viewBox="0 0 76 76" aria-hidden="true"><path class="fxb" d="${P.map((p, i) => `${i ? 'L' : 'M'}${(38 + p[0] * sc).toFixed(1)} ${(38 - (p[1] - c) * sc).toFixed(1)}`).join('')}Z"/></svg>`;
}
const EXP = [2, 2.4, 3, 4, 6, 9], expI = (n) => EXP.reduce((b, v, i) => (Math.abs(v - n) < Math.abs(EXP[b] - n) ? i : b), 0);
export function fuseEditHtml(d, getAf) {
  if (!isOn(d, 'fuselage')) return '';
  if (d.fuselage.kind === 'profile' && mode === 'plan') mode = 'side';
  const Q = pts(d); sel = clamp(sel, 0, Q.length - 1); const q = Q[sel], free = Array.isArray(d.fuselage.sections) && d.fuselage.sections.length > 1;
  return `<div class="fxed" data-fxed><button type="button" class="u-lab dragh" style="margin:0 0 6px!important"${help(`Arrastra los puntos. Azul: el lomo. Naranja: la panza. Los de dentro también se mueven a lo largo.${twinY(d) ? ' Los dos cuerpos cambian a la vez.' : ''}`)}>Contorno</button><div class="fxh"><div class="u-seg" role="group" aria-label="Dibujo"><button type="button" data-fxm="side" aria-pressed="${mode === 'side'}">Lado</button><button type="button" data-fxm="plan" aria-pressed="${mode === 'plan'}" ${d.fuselage.kind === 'profile' ? 'disabled' : ''}>Arriba</button></div>
      ${free ? `<button type="button" class="u-ib" data-fxa="reset"${help('Quita tus cambios en el dibujo', { n: 'Restaurar forma' })}>${ic('automatico')}</button>` : ''}</div>
    <div class="fxm">${mainSvg(d, getAf)}</div>
    <div class="fxs">${secSvg(d)}<div class="fxsi"><b>Sección a ${fmt(q.X)} mm</b><small>${fmt(2 * q.y)} × ${fmt(q.zt - q.zb)} mm</small>
      <label>Arriba<input type="range" class="rng" min="0" max="5" step="1" value="${expI(q.nt)}" data-fxn="nt" aria-label="Redondez de arriba"></label><label${help('En «caja», el piso queda plano')}>Abajo<input type="range" class="rng" min="0" max="5" step="1" value="${expI(q.nb)}" data-fxn="nb" aria-label="Redondez de abajo"></label><small class="fxe"><span>óvalo</span><span>caja</span></small></div></div>
    <div class="pfbar"><button type="button" class="u-b u-l" data-fxa="add" ${Q.length >= 14 ? 'disabled' : ''}${help('Añade un punto para moldear el lomo y la panza')}>${ic('nuevo')}Sección</button><button type="button" class="u-b u-l" data-fxa="del" ${sel > 0 && sel < Q.length - 1 && Q.length > 4 ? '' : 'disabled'}>Quitar</button></div></div>`;
}
/* api = {design(), getAf, set(ruta, valor), update(), commit(), rerender(), status(msg)} */
export function bindFuse(root, api) {
  let drag = null;
  const redraw = (box) => { const d = api.design(); box.querySelector('.fxm').innerHTML = mainSvg(d, api.getAf); const s = box.querySelector('.fxsec'); if (s) s.outerHTML = secSvg(d); };
  const free = () => { const d = api.design(); if (!Array.isArray(d.fuselage.sections) || d.fuselage.sections.length < 2) { const S = rowsOf(d).map((s) => ({ x: s.x, w: s.w, top: s.top, bot: s.bot, nt: s.nt, nb: s.nb, ...(s.zc ? { zc: s.zc } : {}) })); if (!d.fuselage.kind) api.set('fuselage.kind', 'classic'); api.set('fuselage.sections', S); } return api.design().fuselage.sections.map((s) => ({ ...s })); };
  function move(i, w, dx, dz, o) {
    const d = api.design(), L = +d.fuselage.length, S = free(), s = S[i], H = +d.fuselage.height, WW = +d.fuselage.width, last = S.length - 1;
    if (i > 0 && i < last && Math.abs(o.x - S[i - 1].x) > 1e-6 && Math.abs(o.x - S[i + 1].x) > 1e-6) s.x = r3(clamp(o.x + dx / L, S[i - 1].x + 0.012, S[i + 1].x - 0.012));
    // cerca del morro cerrado la forma se encoge sola: se compensa para que el punto siga al ratón
    const q = clamp(o.scale, 0.25, 1);
    if (w === 'top') s.top = r3(clamp(o.top + dz / H / q, 0.02, 1.2)); else if (w === 'bot') s.bot = r3(clamp(o.bot - dz / H / q, 0.02, 1.2)); else s.w = r3(clamp(o.w + 2 * (w === 'w' ? dz : -dz) / WW / q, 0.04, 1.5));
    api.set('fuselage.sections', S);
    return w === 'top' || w === 'bot' ? `${w === 'top' ? 'Lomo' : 'Panza'} · ${Math.round(s.x * L)} mm` : `Ancho ${Math.round(s.w * WW)} mm`;
  }
  const start = (d, i) => { const Q = pts(d)[i], H = +d.fuselage.height; return { ...Q, scale: Q.top + Q.bot > 0.01 ? (Q.zt - Q.zb) / ((Q.top + Q.bot) * H) : 1 }; };
  root.addEventListener('pointerdown', (e) => {
    const g = e.target.closest && e.target.closest('.fxd'); if (!g || e.button > 0) return;
    const box = g.closest('[data-fxed]'), svg = g.ownerSVGElement, d = api.design(), F = frame(d); sel = +g.dataset.i;
    drag = { box, i: sel, w: g.dataset.w, x: e.clientX, y: e.clientY, sc: F.sc * svg.getBoundingClientRect().width / W, o: start(d, sel), pid: e.pointerId, moved: false };
    e.preventDefault(); try { root.setPointerCapture(e.pointerId); } catch { /* puntero sintético */ }
  });
  root.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.pid) return;
    if (!drag.moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 2) return;
    drag.moved = true; const k = e.shiftKey ? 0.2 : 1, dx = (e.clientX - drag.x) / drag.sc * k, dz = -(e.clientY - drag.y) / drag.sc * k;
    const t = move(drag.i, drag.w, Math.abs(dx) * drag.sc < 5 ? 0 : dx, dz, drag.o); api.update(); redraw(drag.box);
    const c = drag.box.querySelector(`.fxd[data-i="${drag.i}"][data-w="${drag.w}"] .k`), x = drag.box.querySelector('.pftip'); if (c && x) { const cy = +c.getAttribute('cy'); x.textContent = t; x.setAttribute('x', clamp(+c.getAttribute('cx'), 52, W - 52)); x.setAttribute('y', cy < 24 ? cy + 20 : cy - 10); }
    e.preventDefault();
  });
  const end = (e) => { if (!drag || e.pointerId !== drag.pid) return; const m = drag.moved; drag = null; if (m) api.commit(); api.rerender(); };
  root.addEventListener('pointerup', end); root.addEventListener('pointercancel', end);
  root.addEventListener('keydown', (e) => {
    const g = e.target.closest && e.target.closest('.fxd'); if (!g) return;
    const st = e.shiftKey ? 5 : 1, v = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, st], ArrowDown: [0, -st] }[e.key]; if (!v) return;
    e.preventDefault(); e.stopPropagation(); const i = +g.dataset.i, w = g.dataset.w; sel = i; move(i, w, v[0], v[1], start(api.design(), i)); api.update(); api.commit(); const box = g.closest('[data-fxed]'); redraw(box); const n = box.querySelector(`.fxd[data-i="${i}"][data-w="${w}"]`); if (n) n.focus({ preventScroll: true });
  });
  root.addEventListener('input', (e) => { const n = e.target.dataset && e.target.dataset.fxn; if (!n) return; e.stopPropagation(); const S = free(); S[clamp(sel, 0, S.length - 1)][n] = EXP[+e.target.value]; api.set('fuselage.sections', S); api.update(); redraw(e.target.closest('[data-fxed]')); }, true);
  root.addEventListener('change', (e) => { if (e.target.dataset && e.target.dataset.fxn) { e.stopPropagation(); api.commit(); api.rerender(); } }, true);
  root.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('[data-fxm],[data-fxa]'); if (!b || b.disabled) return; e.stopPropagation();
    if (b.dataset.fxm) { mode = b.dataset.fxm; api.rerender(); return; }
    if (b.dataset.fxa === 'reset') { api.set('fuselage.sections', undefined); delete api.design().fuselage.sections; api.update(); api.commit(); api.rerender(); api.status('Forma restaurada'); return; }
    const S = free();
    if (b.dataset.fxa === 'del') S.splice(sel, 1);
    else { let g = 0, i = 1; for (let k = 1; k < S.length; k++) if (S[k].x - S[k - 1].x > g) { g = S[k].x - S[k - 1].x; i = k; } const a = S[i - 1], c = S[i], m = {}; for (const k of ['x', 'w', 'top', 'bot', 'nt', 'nb', 'zc']) m[k] = r3(((a[k] || 0) + (c[k] || 0)) / 2); if (!m.zc) delete m.zc; S.splice(i, 0, m); sel = i; }
    api.set('fuselage.sections', S); api.update(); api.commit(); api.rerender();
  });
  return { refresh: () => { if (!drag) root.querySelectorAll('[data-fxed]').forEach(redraw); }, dragging: () => !!drag, mode: (m) => { if (m) mode = m; return mode; } };
}
