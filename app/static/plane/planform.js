// Taller de aviones RC — editor de la planta del ala (contrato v3 §6.3): vista desde arriba de la semiala derecha donde se arrastran los nodos
// (borde de ataque, borde de fuga, quiebros y punta), y debajo la vista de frente para el diedro de cada tramo. Sirve para cualquier ala y para la cola.
// Todo cambia el diseño directamente (rutas de siempre); quien llama guarda en el historial y redibuja.
import { surf, chordAt, xleAt, nodesOf, panelsOf, shapeOf, tipOf, cutsOf, ctrlList, isOn, isFW, clamp, stats, PANEL_MAX, kindLabel, roleOf } from './geom.js?v=3';
import { esc, fmt } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip as help } from './tips.js?v=1';

const W = 300, PAD = 14, R1 = (v) => Math.round(v);
const HEX = { wing: '#cfe0f2', wing2: '#cfe0f2', wing3: '#cfe0f2', htail: '#cfe0f2' };
let sel = { kind: null, i: 0 };                                          // nodo elegido (para el teclado y los botones)

// nodos que se arrastran: [{i, y, c, xo, dih, id:'root'|'p0'…|'tip'}]
function handles(d, k) {
  const s = d[k], L = +s.span / 2, P = shapeOf(s) === 'panels' ? panelsOf(s, L) : [];
  return [{ id: 'root', y: 0, c: +s.root_chord, xo: 0, dih: +s.dihedral || 0 }, ...P.map((p, i) => ({ id: 'p' + i, i, y: p.y, c: p.c, xo: p.xo, dih: p.dih })),
    { id: 'tip', y: L, c: shapeOf(s) === 'elliptic' ? 0.12 * +s.root_chord : +s.tip_chord, xo: +s.sweep || 0, dih: 0 }];
}
function frame(d, k) {
  const S = surf(d, k), N = nodesOf(d, k), L = S.L; let x0 = 0, x1 = 0;
  for (const n of [...N, ...handles(d, k)]) { x0 = Math.min(x0, n.xo); x1 = Math.max(x1, n.xo + n.c); }
  const sc = Math.min((W - 2 * PAD - 6) / L, 150 / Math.max(40, x1 - x0)), H = Math.max(80, (x1 - x0) * sc) + 2 * PAD + 8;
  return { S, N, L, x0, x1, sc, H, X: (y) => PAD + y * sc, Y: (xo) => PAD + 6 + (xo - x0) * sc };
}
function topSvg(d, k, getAf) {
  const F = frame(d, k), { S, N, X, Y, L } = F, f = (v) => v.toFixed(1), le = N.map((n) => `${f(X(n.y))},${f(Y(n.xo))}`), te = N.slice().reverse().map((n) => `${f(X(n.y))},${f(Y(n.xo + n.c))}`);
  let o = `<rect class="pfbg" x="0" y="0" width="${W}" height="${f(F.H)}"/>`;
  for (let y = 100; y < L; y += 100) o += `<line class="pfgr" x1="${f(X(y))}" y1="0" x2="${f(X(y))}" y2="${f(F.H)}"/>`;
  o += `<polygon class="pfw" points="${le.join(' ')} ${te.join(' ')}"/>`;
  try {
    for (const c of ctrlList(d, k, getAf)) {
      const at = (y) => { const t = y / L, h = c.te ? (c.hingeAt ? c.hingeAt(t) : c.hinge) : c.hinge; return [xleAt(S, t) - S.x + h * chordAt(S, t), c.te ? xleAt(S, t) - S.x + chordAt(S, t) : xleAt(S, t) - S.x + (h + 0.15) * chordAt(S, t)]; };
      const ys = [c.sa, ...N.map((n) => n.y).filter((y) => y > c.sa && y < c.sb), c.sb]; o += `<polygon class="pfc" points="${ys.map((y) => `${f(X(y))},${f(Y(at(y)[0]))}`).join(' ')} ${ys.slice().reverse().map((y) => `${f(X(y))},${f(Y(at(y)[1]))}`).join(' ')}"/>`;
    }
  } catch { /* sin perfil todavía */ }
  for (const y of cutsOf(d, k)) { const t = y / L; o += `<line class="pfcut" x1="${f(X(y))}" x2="${f(X(y))}" y1="${f(Y(xleAt(S, t) - S.x) - 3)}" y2="${f(Y(xleAt(S, t) - S.x + chordAt(S, t)) + 3)}"/>`; }
  if (k === 'wing' && !isFW(d)) { const st = stats(d), q = st.cg_x - S.x; if (q > F.x0 - 5 && q < F.x1 + 5) o += `<line class="pfcg" x1="${X(0)}" x2="${f(X(0.32 * L))}" y1="${f(Y(q))}" y2="${f(Y(q))}"/><text class="pfcgt" x="${f(X(0.32 * L) + 3)}" y="${f(Y(q) + 3)}">CG</text>`; }
  const HS = handles(d, k), ell = shapeOf(d[k]) === 'elliptic';
  for (const h of HS) {
    const on = sel.kind === k && sel.id === h.id, x = X(h.y);
    if (h.id !== 'root') o += `<line class="pfn ${on ? 'on' : ''}" x1="${f(x)}" x2="${f(x)}" y1="${f(Y(h.xo))}" y2="${f(Y(h.xo + h.c))}"/>`;
    if (!ell || h.id === 'root') o += dot(x, Y(h.xo + h.c), h.id, 'te', on, h.id === 'root' ? 'Ancho del ala en el centro' : 'Ancho del ala aquí');
    if (h.id !== 'root') o += dot(x, Y(h.xo), h.id, 'le', on, h.id === 'tip' ? 'Punta: arrástrala para cambiar la envergadura y la flecha' : 'Quiebro: muévelo a lo largo o hacia atrás');
  }
  o += `<text class="pfl" x="${PAD - 6}" y="${f(F.H - 4)}">centro</text><text class="pfl e" x="${W - 6}" y="${f(F.H - 4)}">punta · ${fmt(L)} mm</text>`;
  return `<svg class="pfsvg" data-pf="${k}" viewBox="0 0 ${W} ${f(F.H)}" role="application" aria-label="Planta del ala: arrastra los puntos">${o}<text class="pftip" x="0" y="0"></text></svg>`;
}
const dot = (x, y, id, w, on, t) => `<g class="pfd ${on ? 'on' : ''}" data-n="${id}" data-w="${w}" tabindex="0" role="slider" aria-label="${esc(t)}"><title>${esc(t)}</title><circle class="hit" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="13"/><circle class="k ${w}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5.2"/></g>`;
// de frente: la línea del ala con su subida; se arrastra el final de cada tramo
function frontSvg(d, k) {
  const HS = handles(d, k), L = +d[k].span / 2, sc = (W - 2 * PAD - 6) / L, H = 74, mid = 46, X = (y) => PAD + y * sc; let z = 0;
  const P = HS.map((h, i) => { if (i) z += Math.tan(HS[i - 1].dih * Math.PI / 180) * (h.y - HS[i - 1].y); return { ...h, z }; }), f = (v) => v.toFixed(1), Y = (v) => clamp(mid - v * sc, 8, H - 8);
  let o = `<rect class="pfbg" x="0" y="0" width="${W}" height="${H}"/><line class="pfgr" x1="${PAD}" x2="${W - 6}" y1="${mid}" y2="${mid}"/><circle class="pfus" cx="${PAD}" cy="${mid + 4}" r="9"/>`;
  o += `<polyline class="pff" points="${P.map((p) => `${f(X(p.y))},${f(Y(p.z))}`).join(' ')}"/>`;
  for (let i = 1; i < P.length; i++) { const a = P[i - 1], b = P[i], mx = (X(a.y) + X(b.y)) / 2, my = (Y(a.z) + Y(b.z)) / 2; o += `<text class="pfa" x="${f(mx)}" y="${f(my - 7)}">${fmt(a.dih, 1)}°</text>${dot(X(b.y), Y(b.z), b.id, 'dih', false, `Diedro del tramo ${i}: súbelo o bájalo`)}`; }
  return `<svg class="pfsvg front" data-pf="${k}" viewBox="0 0 ${W} ${H}" role="application" aria-label="Ala vista de frente: arrastra para cambiar el diedro">${o}<text class="pftip" x="0" y="0"></text></svg>`;
}
export function planformHtml(d, k, getAf) {
  const s = d[k], n = shapeOf(s) === 'panels' ? panelsOf(s, +s.span / 2).length : 0, node = sel.kind === k && /^p\d/.test(sel.id || '');
  return `<div class="pfed" data-pfed="${k}"><button type="button" class="u-lab dragh" style="margin:0 0 6px!important"${help('Arrastra los puntos. Azul: borde delantero y posición. Naranja: ancho. En la vista de frente, sube o baja cada tramo.')}>Contorno</button><div class="pftop">${topSvg(d, k, getAf)}</div><div class="pffr">${frontSvg(d, k)}</div>
    <div class="pfbar"><div class="u-seg" role="group" aria-label="Forma de la punta">${[['square', 'Recta'], ['round', 'Redondeada'], ['raked', 'En flecha']].map(([v, l]) => `<button type="button" data-pft="${v}" aria-pressed="${tipOf(s) === v}" ${shapeOf(s) === 'elliptic' ? 'disabled' : ''}>${l}</button>`).join('')}</div>
      <button type="button" class="u-b u-l" data-pfa="add" ${n >= PANEL_MAX || isFW(d) ? 'disabled' : ''}${help('Parte el ala en tramos: cada uno con su ancho y su ángulo')}>${ic('nuevo')}Quiebro</button><button type="button" class="u-b u-l" data-pfa="del" ${node ? '' : 'disabled'}${help('Quita el quiebro elegido')}>Quitar</button></div></div>`;
}

/* api = {design(), getAf, set(ruta, valor), update(), commit(), rerender(), status(msg)} — eventos delegados en el panel (una sola vez) */
export function bindPlanform(root, api) {
  let drag = null;
  const ed = (t) => t.closest && t.closest('[data-pfed]');
  function redraw(box) {
    const k = box.dataset.pfed, d = api.design();
    if (!isOn(d, k)) return;
    box.querySelector('.pftop').innerHTML = topSvg(d, k, api.getAf); box.querySelector('.pffr').innerHTML = frontSvg(d, k);
    const node = sel.kind === k && /^p\d/.test(sel.id || ''), del = box.querySelector('[data-pfa="del"]'); if (del) del.disabled = !node;
  }
  // deja escritos los paneles «limpios» (los que se ven) antes de tocarlos
  function panels(k) { const s = api.design()[k], P = panelsOf(s, +s.span / 2).map((p) => ({ y: R1(p.y), chord: R1(p.c), x: R1(p.xo), dihedral: Math.round(p.dih * 2) / 2 })); return P; }
  function move(k, id, w, dy, dx, o) {
    const s = api.design()[k], L = +s.span / 2, tail = k === 'htail', cMin = 15;
    let txt = '';
    if (w === 'dih') {
      const HS = o.hs, i = HS.findIndex((h) => h.id === id), a = HS[i - 1], len = HS[i].y - a.y, v = clamp(Math.round(Math.atan((o.z0 + dx) / len) / Math.PI * 180 * 2) / 2, tail ? -20 : -25, 40);
      if (i === 1) api.set(`${k}.dihedral`, v); else { const P = panels(k); P[i - 2].dihedral = v; api.set(`${k}.panels`, P); }
      if (i === 1 && shapeOf(s) === 'panels') { const P = panels(k); P.forEach((p, q) => { p.dihedral = o.p[q].dihedral; }); api.set(`${k}.panels`, P); }
      return `Diedro ${fmt(v, 1)}°`;
    }
    if (id === 'root') { const v = clamp(R1(o.c + dx), 25, 700); api.set(`${k}.root_chord`, v); return `Raíz ${v} mm`; }
    if (id === 'tip') {
      if (w === 'te') { const v = clamp(R1(o.c + dx), cMin, 700); api.set(`${k}.tip_chord`, v); return `Punta ${v} mm`; }
      const ny = R1((L + dy)) * 2, sw = R1(o.xo + dx);
      if (Math.abs(dy) > 2 || o.span) { o.span = true; const lo = Math.max(k === 'wing' ? 300 : 80, 2 * (o.lastY + 30)); const b = clamp(Math.round((o.L + dy) * 2 / 10) * 10, lo, 3000); if (b !== +s.span) api.set(`${k}.span`, b); txt = `Envergadura ${b} mm`; }
      if (shapeOf(s) !== 'elliptic') api.set(`${k}.sweep`, sw);
      return txt || `Flecha ${sw} mm`;
    }
    const i = +id.slice(1), P = panels(k), p = P[i]; if (!p) return '';
    if (w === 'te') { p.chord = clamp(R1(o.c + dx), cMin, 700); txt = `Ancho ${p.chord} mm`; }
    else { const a = i ? P[i - 1].y + 12 : 14, b = i + 1 < P.length ? P[i + 1].y - 12 : L - 14; p.y = clamp(R1(o.y + dy), a, b); p.x = R1(o.xo + dx); txt = `${p.y} mm del centro · retraso ${p.x} mm`; }
    api.set(`${k}.panels`, P);
    return txt;
  }
  function start(e) {
    const g = e.target.closest && e.target.closest('.pfd'), box = g && ed(g); if (!box || (e.button != null && e.button > 0)) return;   // (los puntos del fuselaje también son .pfd, pero no son de este editor)
    const k = box.dataset.pfed, d = api.design(), svg = g.ownerSVGElement, F = frame(d, k), HS = handles(d, k), h = HS.find((q) => q.id === g.dataset.n), w = g.dataset.w, r = svg.getBoundingClientRect(), px = r.width / W;
    const i = HS.indexOf(h), a = HS[i - 1];
    sel = { kind: k, id: h.id };
    drag = { k, id: h.id, w, box, x: e.clientX, y: e.clientY, sc: (w === 'dih' ? (W - 2 * PAD - 6) / F.L : F.sc) * px, o: { ...h, L: F.L, lastY: HS.length > 2 ? HS[HS.length - 2].y : 0, hs: HS, z0: a ? Math.tan(a.dih * Math.PI / 180) * (h.y - a.y) : 0, p: panels(k) }, moved: false, pid: e.pointerId, tip: svg.classList.contains('front') ? 'front' : 'top' };
    e.preventDefault(); g.focus({ preventScroll: true });
    try { root.setPointerCapture(e.pointerId); } catch { /* puntero sintético */ }
  }
  function onMove(e) {
    if (!drag || e.pointerId !== drag.pid) return;
    const dy = (e.clientX - drag.x) / drag.sc, dx = (e.clientY - drag.y) / drag.sc;
    if (!drag.moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 2) return;
    drag.moved = true;
    const fine = e.shiftKey ? 0.2 : 1, t = move(drag.k, drag.id, drag.w, (drag.w === 'le' ? dy : 0) * fine, (drag.w === 'dih' ? -dx : dx) * fine, drag.o);
    api.update(); redraw(drag.box); tip(drag.box, drag.tip, drag.id, drag.w, t);
    e.preventDefault();
  }
  function tip(box, which, id, w, t) {
    const svg = box.querySelector(which === 'front' ? '.pffr svg' : '.pftop svg'), g = svg && svg.querySelector(`.pfd[data-n="${id}"][data-w="${w}"] .k`), x = svg && svg.querySelector('.pftip'); if (!g || !x) return;
    const cx = +g.getAttribute('cx'), cy = +g.getAttribute('cy'); x.textContent = t; x.setAttribute('x', clamp(cx, 62, W - 62)); x.setAttribute('y', cy < 26 ? cy + 22 : cy - 11);
    g.closest('.pfd').classList.add('on');
  }
  function end(e) { if (!drag || (e.pointerId != null && e.pointerId !== drag.pid)) return; const m = drag.moved, b = drag.box; drag = null; if (m) { api.commit(); api.rerender(); } else redraw(b); }
  root.addEventListener('pointerdown', start);
  root.addEventListener('pointermove', onMove);
  root.addEventListener('pointerup', end); root.addEventListener('pointercancel', end);
  root.addEventListener('keydown', (e) => {
    const g = e.target.closest && e.target.closest('.pfd'), box = g && ed(g); if (!box) return;
    const k = box.dataset.pfed, st = e.shiftKey ? 10 : 1, v = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, -st], ArrowDown: [0, st] }[e.key];
    if (e.key === 'Delete' && /^p/.test(g.dataset.n)) { e.preventDefault(); e.stopPropagation(); remove(k, g.dataset.n); return; }
    if (!v) return;
    e.preventDefault(); e.stopPropagation();
    const F = frame(api.design(), k), HS = handles(api.design(), k), i = HS.findIndex((h) => h.id === g.dataset.n), a = HS[i - 1], w = g.dataset.w, id = g.dataset.n;
    move(k, id, w, w === 'le' ? v[0] : 0, w === 'dih' ? -v[1] * (HS[i].y - a.y) * 0.0088 : v[1], { ...HS[i], L: F.L, lastY: HS.length > 2 ? HS[HS.length - 2].y : 0, hs: HS, z0: a ? Math.tan(a.dih * Math.PI / 180) * (HS[i].y - a.y) : 0, p: panels(k), span: w === 'le' && id === 'tip' && !!v[0] });
    sel = { kind: k, id }; api.update(); api.commit(); redraw(box); const n = box.querySelector(`.pfd[data-n="${id}"][data-w="${w}"]`); if (n) n.focus({ preventScroll: true });
  });
  function add(k, y = null) {
    const d = api.design(), s = d[k], L = +s.span / 2, HS = handles(d, k), S = surf(d, k);
    if (y == null) { let g = [0, 0]; for (let i = 1; i < HS.length; i++) if (HS[i].y - HS[i - 1].y > g[1] - g[0]) g = [HS[i - 1].y, HS[i].y]; y = (g[0] + g[1]) / 2; }
    if (HS.some((h) => Math.abs(h.y - y) < 14)) { api.status('Ahí hay otro quiebro: separa el nuevo.', 'err'); return; }
    const t = y / L, P = shapeOf(s) === 'panels' ? panels(k) : [];
    if (P.length >= PANEL_MAX) { api.status(`Como mucho ${PANEL_MAX} quiebros.`, 'err'); return; }
    const c = R1(chordAt(S, t)), x = R1(xleAt(S, t) - S.x), dih = HS.filter((h) => h.y < y).pop().dih;
    if (shapeOf(s) === 'elliptic') api.set(`${k}.tip_chord`, R1(0.5 * +s.root_chord));
    api.set(`${k}.shape`, 'panels'); P.push({ y: R1(y), chord: c, x, dihedral: dih }); P.sort((a, b) => a.y - b.y); api.set(`${k}.panels`, P);
    sel = { kind: k, id: 'p' + P.findIndex((p) => p.y === R1(y)) };
    api.update(); api.commit(); api.rerender(); api.status('Quiebro añadido');
  }
  function remove(k, id) { const P = panels(k); P.splice(+id.slice(1), 1); api.set(`${k}.panels`, P); if (!P.length) api.set(`${k}.shape`, 'trap'); sel = { kind: k, id: null }; api.update(); api.commit(); api.rerender(); api.status('Quiebro quitado.'); }
  root.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('[data-pfa],[data-pft]'), box = b && ed(b); if (!box || b.disabled) return;
    e.stopPropagation(); const k = box.dataset.pfed;
    if (b.dataset.pfa === 'add') add(k); else if (b.dataset.pfa === 'del' && /^p\d/.test(sel.id || '')) remove(k, sel.id);
    else if (b.dataset.pft) { api.set(`${k}.tip`, b.dataset.pft); api.update(); api.commit(); api.rerender(); }
  });
  root.addEventListener('dblclick', (e) => {                              // doble clic en el ala: quiebro ahí
    const svg = e.target.closest && e.target.closest('.pftop svg'); if (!svg || e.target.closest('.pfd')) return;
    const k = svg.dataset.pf, r = svg.getBoundingClientRect(), F = frame(api.design(), k); if (isFW(api.design())) return;
    e.preventDefault(); add(k, clamp(((e.clientX - r.left) / r.width * W - PAD) / F.sc, 14, F.L - 14));
  });
  return { refresh: () => { if (!drag) root.querySelectorAll('[data-pfed]').forEach(redraw); }, dragging: () => !!drag, add, remove };
}
export const wingTabName = (d, k) => (roleOf(d, k) === 'main' && kindLabel(d, k) === 'Ala' ? 'Ala' : kindLabel(d, k));
