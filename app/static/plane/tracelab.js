// Taller de aviones RC — «📏 Trazar en la plancha»: hacer el avión SIN imprimir planos (docs/avion/specs/foam_trace_spec.md §3).
// Pantalla completa con tres momentos: antes de empezar (qué plancha tienes) → la plancha con sus reglas, UNA indicación cada vez → fin.
// Datos: POST /api/plane/foam/trace (docs/avion/specs/interfaz_trace.md). El dibujo está en tracedraw.js. Una vez cargado no usa internet.
// createTraceLab(H) con H = {design, key, ready, toast, fold, use(plancha, grosor)} → {open, close, setup, sheet, piece, step, done, state, …}
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { esc, fmt, lsGet, lsSet, download, slug, errText } from './ui.js?v=1';
import * as D from './tracedraw.js?v=1';

const LS_O = 'mech3d.plane.trace.opts', LS_P = 'mech3d.plane.trace.done';
const SIZES = [[500, 700, '50 × 70 cm', ''], [700, 1000, '70 × 100 cm', ''], [508, 762, '51 × 76 cm', '20″ × 30″'], [762, 1016, '76 × 102 cm', '30″ × 40″'], [600, 900, '60 × 90 cm', ''], [420, 594, 'A2', '42 × 59,4 cm'], [297, 420, 'A3', '29,7 × 42 cm'], [210, 297, 'A4', '21 × 29,7 cm'], [216, 279, 'Carta', '21,6 × 27,9 cm']];
const BOARDS = [['white', 'Blanca', ''], ['black', 'Negra', 'Espuma blanca'], ['blackcore', 'Toda negra', '']];
const PHASES = { marcar: ['Marcar', 'lapiz'], medio: ['Cortar a la mitad', 'mediocorte'], quitar: ['Quitar tiras', 'tiras'], bisel: ['Biseles', 'bisel'], cortar: ['Cortar del todo', 'cortar'] };
const PHASE_TXT = {
  marcar: ['Marcar', 'Regla, escuadra y lápiz. Se corta después.'],
  medio: ['Cortes a la mitad', 'Aprieta poco: el papel de abajo queda entero. Prueba antes en un retal.'],
  quitar: ['Tiras', 'Saca la espuma entre dos cortes a la mitad. El papel de abajo se queda.'],
  bisel: ['Biseles', 'Cúter tumbado a 45° y regla metálica. Dejan sitio para que el mando se mueva.'],
  cortar: ['Cortar del todo', 'Regla metálica, hoja nueva y dos o tres pasadas suaves. Los dedos, siempre detrás del filo.'],
};
const VERB = { cut: 'Corta del todo', score: 'Corta a la mitad', strip: 'Quita la tira', bevel: 'Corta inclinado, a 45°', pencil: 'Dibuja con el lápiz' };
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const and = (L) => (L.length < 2 ? L.join('') : `${L.slice(0, -1).join(', ')} ${/^[iI]$/.test(L[L.length - 1]) ? 'e' : 'y'} ${L[L.length - 1]}`);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const mk = (b) => (b === 'white' ? 'white' : 'black');

// ------------------------------------------------------------------ de la respuesta del servidor a lo que necesita la página
function shapeOf(it) {
  const pm = new Map(it.points.map((p) => [p.id, p])), at = (id) => pm.get(id), els = new Map();
  for (const l of it.lines || []) els.set(l.id, { ...l, el: 'line', pts: l.pts ? l.pts.map((p) => ({ x: p[0] ?? p.x, y: p[1] ?? p.y })) : [at(l.from), at(l.to)].filter(Boolean) });
  for (const c of it.curves || []) {
    let pts = [];
    if (c.kind === 'arc') {
      const M = at(c.center) || c.center, a = at(c.from), b = at(c.to);
      let t0 = 0, dt = Math.PI * 2;
      if (!c.full && a && b) { t0 = Math.atan2(a.y - M.y, a.x - M.x); dt = Math.atan2(b.y - M.y, b.x - M.x) - t0; if (c.ccw) { while (dt <= 1e-6) dt += Math.PI * 2; } else while (dt >= -1e-6) dt -= Math.PI * 2; }
      const n = Math.max(6, Math.ceil(Math.abs(dt) / 0.13)); for (let i = 0; i <= n; i++) pts.push({ x: M.x + c.r * Math.cos(t0 + dt * i / n), y: M.y + c.r * Math.sin(t0 + dt * i / n) });
      if (!c.full && a && b) { pts[0] = a; pts[pts.length - 1] = b; }
    } else pts = [at(c.from), ...(c.rows || []), at(c.to)].filter(Boolean);
    els.set(c.id, { ...c, el: 'curve', pts });
  }
  for (const [id, e] of els) if (e.pts.length < 2) els.delete(id);
  for (const s of it.strips || []) for (const id of s.lines || []) if (els.has(id)) els.get(id).stripOf = s;
  const loops = (it.loops || []).map((L) => ({ role: L.role, pts: L.seq.flatMap((id) => (els.has(id) ? els.get(id).pts.slice(0, -1).concat(els.get(id).full ? els.get(id).pts.slice(-1) : []) : [])) })).filter((L) => L.pts.length > 2);
  const b = it.bbox || it.points.reduce((a, p) => [Math.min(a[0], p.x), Math.min(a[1], p.y), Math.max(a[2], p.x), Math.max(a[3], p.y)], [1e9, 1e9, -1e9, -1e9]);
  return { it, id: it.id, pm, els, loops, bbox: b, c: [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] };
}
// cada paso del servidor se reparte en indicaciones que caben de un vistazo: marcar (de dos en dos) → tabla → unir → comprobar
const joins = (jj) => { const n = Math.ceil(jj.length / 4); return Array.from({ length: n }, (_, i) => { const s = jj.slice(Math.round(i * jj.length / n), Math.round((i + 1) * jj.length / n)); return { kind: 'join', pts: [...new Set(s.flatMap((l) => [l.from, l.to]))].filter(Boolean), els: s }; }); };
const byGauge = (els) => { const M = new Map(); for (const e of els) { const k = `${e.gauge.d}|${e.type}`; M.set(k, [...(M.get(k) || []), e]); } return [...M.values()]; };      // de cada vez, rayas a la misma distancia y del mismo tipo
function micros(sh, data, extra, told) {
  const lastMark = new Map(); for (const st of sh.steps || []) if (st.phase === 'marcar') lastMark.set(st.item, st);
  const out = []; let phase = null, pass = 1;
  for (const st of sh.steps || []) {
    const G = sh.shapes.get(st.item) || null, base = { n: st.n, phase: st.phase, pass: st.pass || 1, item: st.item, piece: st.piece, st, G }, L = [];
    const els = [...(st.lines || []), ...(st.curves || [])].map((q) => (typeof q === 'object' ? q.id : q)).map((id) => G && G.els.get(id)).filter(Boolean);
    const P = (st.points || []).map((q) => (typeof q === 'object' ? q.id : q)).filter((id) => G && G.pm.has(id));
    if (st.phase !== phase || (st.pass || 1) !== pass) { phase = st.phase; pass = st.pass || 1; const t = `${phase}${pass > 1 ? 2 : 1}`; if (st.what === 'paper') { /* esa pantalla ya se explica sola */ } else if (!told.has(t) || (pass === 1 && (phase === 'marcar' || phase === 'cortar'))) L.push({ kind: 'phase' }); if (st.what !== 'paper') told.add(t); }   // (la explicación de cada fase, una vez; en cada plancha sólo «ahora se marca» y «ahora se corta»)
    if (st.phase === 'marcar' && G && G.it.how === 'template') {      // se calca: dos marcas, apoyar la plantilla y repasar
      if (P.length) L.push({ kind: 'mark', pts: P, els: [] });
      const inn = [...G.els.values()].filter((e) => !e.edge && !e.opt), hole = inn.filter((e) => e.loop && !els.includes(e)), rest = inn.filter((e) => !e.loop && e.el === 'line' && !els.includes(e)), rj = rest.filter((e) => !e.gauge), rg = rest.filter((e) => e.gauge);
      const copy = { kind: 'copy', pins: rj.length > 0, pts: P, els: [...els.filter((e) => !e.edge), ...hole] }, pins = { kind: 'pins', pts: [...new Set(rj.flatMap((l) => [l.from, l.to]))].filter(Boolean), els: [] };
      // (si va del revés, sus líneas quedan debajo: hay que agujerearla antes de darle la vuelta)
      L.push(...(!rj.length ? [copy] : G.it.flip ? [pins, copy] : [copy, pins]), ...joins(rj));   // lo de dentro: se pincha a través de la plantilla
      for (const g of byGauge(rg)) L.push({ kind: 'gauge', pts: [], els: g });
      if (st.check) L.push({ kind: 'check', check: st.check, pts: [st.check.a, st.check.b], els: [] });
    } else if (st.phase === 'marcar') {
      const lines = els.filter((e) => e.el === 'line' && !e.edge), curves = els.filter((e) => e.el === 'curve');
      for (let i = 0; i < P.length; i += 2) L.push({ kind: 'mark', pts: P.slice(i, i + 2), els: [] });
      const gg = lines.filter((l) => l.gauge), jj = lines.filter((l) => !l.gauge);
      L.push(...joins(jj));
      for (const c of curves) {
        if (c.kind === 'ordinates') { const R = c.rows.slice().sort((a, b) => a.d - b.d); for (let i = 0; i < R.length; i += 6) L.push({ kind: 'rows', curve: c, all: R, from: i, rows: R.slice(i, i + 6), pts: [], els: [] }); L.push({ kind: 'curve', curve: c, pts: [c.from, c.to].filter(Boolean), els: [c] }); }
        else L.push({ kind: 'arc', curve: c, pts: [c.center, c.from, c.to].filter((q) => q && G.pm.has(q)), els: [c] });
      }
      for (const g of byGauge(gg)) L.push({ kind: 'gauge', pts: [], els: g });
      if (!L.some((q) => q.kind !== 'phase') && !st.check) L.push({ kind: 'say', pts: P, els });
      if (st.check) L.push({ kind: 'check', check: st.check, pts: [st.check.a, st.check.b], els: [] });
    } else { L.push({ kind: 'cut', pts: P, els: els.filter((e) => !e.edge), ...(st.what === 'paper' && G ? { zones: (G.it.strips || []).filter((q) => q.what === 'paper').map((q) => q.poly) } : {}) }); if (st.check) L.push({ kind: 'check', check: st.check, pts: [st.check.a, st.check.b], els: [] }); }
    if (extra && G && lastMark.get(st.item) === st) {                 // lo opcional (centro de gravedad, dónde va cada cosa…), si se pide
      for (const e of G.els.values()) if (e.opt && e.el === 'line') { if (e.gauge) L.push({ kind: 'gauge', opt: true, pts: [], els: [e], ko: `o${e.id}` }); else L.push({ kind: 'mark', opt: true, pts: [e.from, e.to], els: [], ko: `o${e.id}m` }, { kind: 'join', opt: true, pts: [e.from, e.to], els: [e], ko: `o${e.id}j` }); }
    }
    L.forEach((q, k) => out.push({ ...base, pts: [], els: [], ...q, key: `${sh.n}.${st.n}.${q.ko || k}` }));
  }
  return out;
}
function prepare(data, extra) {
  const told = new Set();
  const pieces = new Map((data.pieces || []).map((p) => [p.id, p]));
  const sheets = (data.sheets || []).map((s) => { const sh = { ...s, w: +(s.w || data.sheet.w), h: +(s.h || data.sheet.h) }; sh.shapes = new Map((s.items || []).map((it) => [it.id, shapeOf(it)])); sh.micro = micros(sh, data, extra, told); return sh; });
  const items = sheets.flatMap((s, si) => [...s.shapes.values()].map((G) => ({ G, si, keys: s.micro.filter((m) => m.item === G.id && m.kind !== 'phase').map((m) => m.key) })));
  return { data, pieces, sheets, items, byItem: new Map(items.map((q) => [q.G.id, q])) };
}

// las dos tarjetas «¿Cómo quieres hacerlo?»: en el paso «Planos» (howHtml) y sobre el avión al elegir Foamboard (howBox)
const CARD = {
  trace: `<button type="button" class="rec" data-fa="trace"${tip('Marcas las piezas en la plancha con regla, escuadra y lápiz, paso a paso. No se imprime nada.')}>${ic('regla', 'l')}<span><b>Regla</b><small>Recomendada</small></span></button>`,
  print: `<button type="button" data-fa="view2d"${tip('Hojas a tamaño real que se imprimen, se pegan juntas y se calcan en la espuma')}>${ic('papel', 'l')}<span><b>Plantillas</b><small>Impresas</small></span></button>`,
};
export const howHtml = () => `<div class="how">${CARD.trace}${CARD.print}</div>`;
export function howBox(root, on) {
  const b = el('button', 'trace-open', `${ic('regla')}<span>Trazar en la plancha</span>`), box = el('div', 'howbox', `<h3>Método</h3><button type="button" class="x u-ib" data-fa="no" aria-label="Cerrar">${ic('cerrar')}</button>${howHtml()}`);
  b.type = 'button'; b.id = 'trace-open'; b.dataset.tip = 'Medidas para marcar con regla y lápiz, sin imprimir planos'; b.onclick = () => { box.hidden = true; on.trace(); }; box.id = 'trace-how'; box.hidden = true; root.append(b, box);
  box.onclick = (e) => { const q = e.target.closest('[data-fa]'); if (!q) return; box.hidden = true; if (q.dataset.fa === 'trace') on.trace(); else if (q.dataset.fa === 'view2d') on.print(); };
  return { show: (v) => { box.hidden = !v; } };
}

export function createTraceLab(H) {
  const O = { sheet: null, thickness: null, board: 'white', round: 'easy', units: 'cm', grid: 10, names: true, mesa: false, rot: 0, corner: 'bl', whole: false, extra: false, all: false, cal: null, ...(lsGet(LS_O, null) || {}) };
  const S = { open: false, view: 'setup', loading: false, error: null, si: 0, mi: 0, cur: 0, zoom: null, list: false, menu: false, how: false, fin: false, key: null, flash: 0, pt: null, lock: false, cal: false };
  let W = null, ui = null, ctl = null, debT = 0, done = new Set(), T = null, V = null, raf = 0, wake = null, wakeBad = false, setupWas = [], asked = false, back = null, prevFocus = null, foldT = 0;
  const saveO = () => lsSet(LS_O, O), $ = (q) => ui.querySelector(q);
  const tone = () => mk(O.board), L = (mm, unit) => D.len(mm, O.units, unit), R = (mm) => L(O.units === 'in' ? mm : Math.round(mm / (W.data.grid || 1)) * (W.data.grid || 1));   // R: largos que se leen en la regla (sin décimas de mm)
  const sheet = () => W && W.sheets[S.si], micro = () => { const s = sheet(); return s && s.micro[S.mi]; };

  // ------------------------------------------------------------------ progreso (se recuerda por avión y plancha)
  // «plan» = huella de lo que se marca y se corta: otro nombre, otra pintura u otro color de plancha no borran lo hecho; otras medidas, sí
  const planId = () => W.data.plan || W.data.hash;
  function loadDone() { const all = lsGet(LS_P, {}) || {}, r = all[planId()]; done = new Set((r && r.done) || []); S.si = clamp((r && r.at && r.at[0]) || 0, 0, W.sheets.length - 1); S.mi = clamp((r && r.at && r.at[1]) || 0, 0, Math.max(0, W.sheets[S.si].micro.length - 1)); }
  // al volver otro día con el avión cambiado: lo guardado con ese nombre era de otro plan (se avisa, no se aplica)
  const older = () => { if (done.size) return null; const all = lsGet(LS_P, {}) || {}, nm = H.design().name || '', q = Object.entries(all).filter(([k, v]) => k !== planId() && v.name === nm && nm && (v.done || []).length).sort((a, b) => b[1].t - a[1].t)[0]; return q ? { plan: q[0], n: q[1].n || 0, m: q[1].done.length } : null; };
  function saveDone() { if (!W) return; const all = lsGet(LS_P, {}) || {}; all[planId()] = { t: Date.now(), done: [...done], at: [S.si, S.mi], name: H.design().name || '', n: nDone() }; for (const k of Object.keys(all).sort((a, b) => (all[b].t || 0) - (all[a].t || 0)).slice(10)) delete all[k]; lsSet(LS_P, all); }
  const itemDone = (q) => q.keys.length > 0 && q.keys.every((k) => done.has(k)), nDone = () => W.items.filter(itemDone).length;
  const sheetDone = (i) => W.items.filter((q) => q.si === i).every(itemDone);
  const started = () => done.size > 0;

  // ------------------------------------------------------------------ pedir las medidas
  function ask() {
    const d = H.design(), f = d.foam || {};
    if (!O.sheet) O.sheet = Array.isArray(f.sheet) ? [Math.round(f.sheet[0]), Math.round(f.sheet[1])] : [500, 700];
    if (!O.thickness) O.thickness = +f.thickness || 5;
    return { sheet: O.sheet, thickness: O.thickness, board: O.board, round: O.round, origin: 'bl' };
  }
  // la plancha del avión manda (si no es la que trae de fábrica): se cambió en «Método» o al trazar la otra vez
  function follow() { const f = H.design().foam || {}, s = f.sheet; if (asked || !Array.isArray(s) || (s[0] === 508 && s[1] === 762 && (+f.thickness || 5) === 5)) return; O.sheet = [Math.round(s[0]), Math.round(s[1])]; O.thickness = +f.thickness || 5; }
  const keyOf = () => H.key() + '|' + JSON.stringify(ask());
  async function load(now = false) {
    const key = keyOf(); clearTimeout(debT);
    if (W && S.key === key && !S.loading) return true;
    S.loading = true; S.error = null; paint();
    if (!now) return new Promise((r) => { debT = setTimeout(() => r(load(true)), 350); });
    if (ctl) ctl.abort(); const my = ctl = new AbortController();
    try {
      const r = await fetch('/api/plane/foam/trace', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...H.design(), trace: ask() }), signal: my.signal });
      if (!r.ok) throw new Error(r.status === 404 || r.status === 405 ? 'el servidor no tiene esta función' : await errText(r));
      const j = await r.json(); if (ctl !== my) return false; if (key !== keyOf()) return load(true);      // (mientras llegaban se eligió otra plancha: éstas ya no valen)
      take(j, key); return true;
    } catch (err) {
      if (err.name === 'AbortError' || ctl !== my) return false;
      S.loading = false; S.error = String(err.message || err); if (W && done.size) S.was = { plan: planId(), n: nDone(), m: done.size }; W = null; S.view = 'setup'; awake(false); paint(); return false;
    }
  }
  function take(j, key) { const was = W && done.size ? { plan: planId(), n: nDone(), m: done.size } : S.was; W = prepare(j, O.extra); S.key = key; S.loading = false; S.error = null; S.fin = false; S.zoom = null; S.lock = false; S.pt = null; S.cur = 0; loadDone(); S.was = was && was.plan !== planId() ? was : older(); if (S.was && S.view === 'work') { S.view = 'setup'; awake(false); } paint(); }

  // ------------------------------------------------------------------ armazón
  function build() {
    ui = el('div', 'tr'); ui.id = 'trace'; ui.hidden = true; ui.setAttribute('role', 'dialog'); ui.setAttribute('aria-label', 'Trazar en la plancha'); ui.tabIndex = -1;
    ui.innerHTML = `<header class="tr-top"><button type="button" class="tr-x" data-t="close" aria-label="Salir">${ic('cerrar')}<span>Salir</span></button><b class="tr-h"></b><nav class="tr-tabs" aria-label="Planchas"></nav><span class="tr-grow"></span>
        <button type="button" class="tr-count" data-t="list"${tip('Todas las piezas')}></button><button type="button" data-t="all" ${tip('Todas las piezas de la plancha, con sus puntos y sus medidas', { n: 'Todos los puntos' })}>${ic('lugar')}<span>Todos los puntos</span></button><button type="button" data-t="mesa" ${tip('Letra grande y pantalla completa, para leer de lejos', { n: 'Modo mesa' })}>${ic('ver')}<span>Modo mesa</span></button><button type="button" data-t="menu" aria-haspopup="true"${tip('', { n: 'Opciones' })}>${ic('engrane')}<span>Opciones</span></button></header>
      <section class="tr-setup"></section>
      <section class="tr-work"><div class="tr-stage"><svg class="tr-svg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Tu plancha"></svg>
          <div class="tr-tools"><button type="button" data-t="rot" ${tip('Como tengas puesta la plancha', { n: 'Girar la vista' })}>${ic('girar')}</button><button type="button" data-t="zin" ${tip('', { n: 'Acercar' })}>${ic('acercar')}</button><button type="button" data-t="zout" ${tip('', { n: 'Alejar' })}>${ic('alejar')}</button><button type="button" data-t="fit" ${tip('Plancha entera o cerca de la pieza', { n: 'Encajar' })}>${ic('encuadrar')}</button></div>
          <div class="tr-zb" role="group" aria-label="Tamaño en la pantalla"><button type="button" data-z="-1" ${tip('Mantén pulsado para ir más rápido', { n: 'Más pequeño' })}>−</button><label><input type="number" inputmode="decimal" data-zoom min="5" max="1000" step="0.1" aria-label="Tamaño en la pantalla, en %"><i>%</i></label><button type="button" data-z="1" ${tip('Mantén pulsado para ir más rápido', { n: 'Más grande' })}>+</button><button type="button" data-t="real" ${tip('Un centímetro del dibujo mide un centímetro en la pantalla', { n: 'Tamaño real' })}>1:1</button><button type="button" data-t="cal" ${tip('Un centímetro de la pantalla mide lo mismo que en tu hoja', { n: 'Ajustar a mi hoja' })}>${ic('regla')}</button><button type="button" data-t="lock" ${tip('Para apoyar la hoja encima sin que se mueva el dibujo', { n: 'Fijar el dibujo' })}><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg></button></div>
          <div class="tr-flip" hidden></div></div>
        <div class="tr-panel" aria-live="polite"><div class="tr-say"></div><footer class="tr-nav"><button type="button" class="tr-prev" data-t="prev" aria-label="Paso anterior">${ic('izquierda')}</button><button type="button" class="tr-ok" data-t="ok"></button><button type="button" class="tr-next" data-t="next" ${tip('Pasa al siguiente sin marcarlo como hecho', { n: 'Paso siguiente' })}>${ic('derecha')}</button></footer></div></section>
      <aside class="tr-list" hidden></aside><div class="tr-menu" hidden></div><div class="tr-pop" hidden></div>`;
    document.body.append(ui);
    ui.addEventListener('click', onClick); ui.addEventListener('change', onChange);
    // lo que se escribe o se rueda aquí no llega al visor 3D
    for (const k of ['wheel', 'contextmenu']) ui.addEventListener(k, (e) => e.stopPropagation(), { passive: true });
    const st = $('.tr-stage'); st.addEventListener('wheel', (e) => { e.preventDefault(); if (S.lock) return; const r = st.getBoundingClientRect(), k = e.ctrlKey || e.shiftKey ? 1.01 : 1.18; zoomBy((e.deltaY || e.deltaX) < 0 ? k : 1 / k, e.clientX - r.left, e.clientY - r.top); }, { passive: false });
    pointers(st); holds(st); new ResizeObserver(() => { if (S.open && S.view === 'work') draw(); }).observe(st);
  }

  // ------------------------------------------------------------------ ratón y dedos sobre la plancha
  function pointers(st) {
    const P = new Map(); let moved = 0, start = null;
    const xy = (e) => { const r = st.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    st.addEventListener('pointerdown', (e) => { if (e.target.closest('button,.tr-zb')) return; P.set(e.pointerId, xy(e)); if (P.size === 1) { moved = 0; start = xy(e); } try { st.setPointerCapture(e.pointerId); } catch { /* puntero de prueba */ } });
    st.addEventListener('pointermove', (e) => {
      const a = P.get(e.pointerId); if (!a) return; const b = xy(e);
      if (P.size === 1) { moved = Math.max(moved, Math.hypot(b[0] - start[0], b[1] - start[1])); if (moved > 7) pan(b[0] - a[0], b[1] - a[1]); P.set(e.pointerId, b); return; }
      const o = [...P.entries()].find(([k]) => k !== e.pointerId)[1], d0 = Math.hypot(a[0] - o[0], a[1] - o[1]) || 1, d1 = Math.hypot(b[0] - o[0], b[1] - o[1]) || 1; moved = 99; P.set(e.pointerId, b);
      zoomBy(d1 / d0, (b[0] + o[0]) / 2, (b[1] + o[1]) / 2); pan((b[0] - a[0]) / 2, (b[1] - a[1]) / 2);
    });
    const up = (e) => { if (!P.delete(e.pointerId) || P.size) return; if (e.type === 'pointerup' && moved <= 7) tap(...xy(e)); };
    st.addEventListener('pointerup', up); st.addEventListener('pointercancel', up); st.addEventListener('dblclick', (e) => { if (!S.lock && !e.target.closest('button,.tr-zb')) { S.zoom = null; draw(); } });
  }
  const redraw = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; draw(); }); };
  // ---- tamaño real: píxeles de la pantalla por milímetro. Sin ajustar, lo que dice el navegador (96 por pulgada); ajustado, lo que midió la persona con su hoja
  const dpr = () => window.devicePixelRatio || 1, px = () => (O.cal && O.cal.k > 0 ? O.cal.k * O.cal.r / dpr() : 96 / 25.4);
  const pct = () => (T ? T.s / px() * 100 : 100);
  function zero0() { const c = D.cornerSides(T, O.corner), A = T.P(0, 0), B = T.P(T.w, T.h); return [c.h === 'left' ? Math.min(A[0], B[0]) : Math.max(A[0], B[0]), c.v === 'top' ? Math.min(A[1], B[1]) : Math.max(A[1], B[1])]; }
  // cambia el tamaño sin mover la esquina del 0 (si se ve): así la hoja apoyada en ella sigue en su sitio
  function setPct(p) {
    if (!T || !(p > 0)) return; const s = clamp(p, 5, 1000) / 100 * px(), z = S.zoom || { s: T.s, ox: T.ox, oy: T.oy }, [a, b] = zero0(), see = a >= 0 && a <= V.w && b >= 0 && b <= V.h, x = see ? a : V.w / 2, y = see ? b : V.h / 2, k = s / z.s;
    S.zoom = { s, ox: x - (x - z.ox) * k, oy: y - (y - z.oy) * k, hold: true }; draw();
  }
  function real() {                                                  // 100 %, con la esquina del 0 a la vista
    if (!T) return; const s = px(), c = D.cornerSides(T, O.corner), g = 40;
    S.zoom = { s, ox: c.h === 'left' ? g : V.w - g - T.W * s, oy: c.v === 'top' ? g : V.h - g - T.H * s, hold: true }; draw();
  }
  function calibrate(mm, line) { if (!(mm >= 10 && mm <= 1000)) return false; O.cal = { k: line / mm, r: dpr() }; S.cal = false; saveO(); paintPop(); real(); return true; }
  function holds(st) {                                               // − y +: una décima cada vez; con el dedo puesto, seguido y cada vez más deprisa
    let t = 0; const stop = () => { clearTimeout(t); t = 0; };
    st.addEventListener('pointerdown', (e) => { const b = e.target.closest('[data-z]'); if (!b || e.button) return; const d = +b.dataset.z; let n = 0; const one = () => { setPct(Math.round((pct() + d * (n > 45 ? 1 : n > 20 ? 0.5 : 0.1)) * 10) / 10); t = setTimeout(one, n++ ? 55 : 380); }; stop(); one(); });
    for (const k of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(k, stop);
  }
  function pan(dx, dy) { if (!T || S.lock) return; if (!S.zoom) { if (T.s <= T.fit * 1.01) return; S.zoom = { s: T.s, ox: T.ox, oy: T.oy }; } S.zoom.ox += dx; S.zoom.oy += dy; redraw(); }
  function zoomBy(k, x, y) {
    if (!T || S.lock) return; const z = S.zoom || { s: T.s, ox: T.ox, oy: T.oy }, s = clamp(z.s * k, z.hold ? Math.min(T.fit, px() * 0.3) : T.fit, Math.max(T.fit * 14, px() * 4)); k = s / z.s;
    x ??= V.w / 2; y ??= V.h / 2; S.zoom = !z.hold && s <= T.fit * 1.001 ? null : { s, ox: x - (x - z.ox) * k, oy: y - (y - z.oy) * k, hold: z.hold }; redraw();
  }
  function tap(x, y) {
    if (!T || S.lock) return; const [mx, my] = T.inv(x, y); let best = null;
    if (O.all) {
      for (const G of sheet().shapes.values()) for (const p of allPts(G)) { const d = Math.hypot(p.x - mx, p.y - my) * T.s; if (d < 22 && (!best || d < best.d)) best = { d, k: `${G.id}|${p.id}` }; }
      S.pt = best && best.k !== S.pt ? best.k : null; paintWork(); return;
    }
    for (const G of sheet().shapes.values()) { const b = G.bbox, o = 4 / T.s; if (mx > b[0] - o && mx < b[2] + o && my > b[1] - o && my < b[3] + o) { const a = (b[2] - b[0]) * (b[3] - b[1]); if (!best || a < best.a) best = { a, G }; } }
    const m = micro(); if (best && (!m || best.G.id !== m.item)) gotoItem(best.G.id);
  }

  // ------------------------------------------------------------------ la plancha
  function draw() {
    const sh = sheet(); if (!sh || S.view !== 'work') return;
    const st = $('.tr-stage'), w = st.clientWidth - 58, h = st.clientHeight - 58;   // (y 58 abajo para el tamaño) (58 px a la derecha para los botones: no tapan la plancha)
    if (w < 40 || h < 40) return;
    const big = O.mesa, band = Math.round(clamp(Math.min(w, h) * (big ? 0.052 : 0.045), 22, big ? 40 : 32)), m = S.fin || O.all ? null : micro(), b = tone(), I = D.inkOf(b), G = m && m.G;
    V = { x: 0, y: 0, w, h };
    const flip = !!m && m.els.length > 0 && m.els.every((e) => e.side === 'back');
    const Wm = O.rot % 2 ? sh.h : sh.w, Hm = O.rot % 2 ? sh.w : sh.h, pad = band + 8, fit = Math.min((w - 2 * pad) / Wm, (h - 2 * pad) / Hm);
    const z = S.zoom && (S.zoom.hold || S.zoom.s > fit) ? S.zoom : near(sh, m, flip, { w, h, Wm, Hm, pad, fit }) || { s: fit, ox: (w - Wm * fit) / 2, oy: (h - Hm * fit) / 2 };
    T = null; if (S.zoom) { z.ox = clamp(z.ox, w * 0.5 - Wm * z.s, w * 0.5); z.oy = clamp(z.oy, h * 0.5 - Hm * z.s, h * 0.5); }
    T = D.mapper(sh.w, sh.h, { s: z.s, ox: z.ox, oy: z.oy, rot: O.rot, flip }); T.fit = fit;
    const A = T.P(0, 0), B = T.P(sh.w, sh.h), x0 = Math.min(A[0], B[0]), y0 = Math.min(A[1], B[1]), bw = Math.abs(B[0] - A[0]), bh = Math.abs(B[1] - A[1]);
    let s = `${D.defs()}<rect x="${D.f1(x0)}" y="${D.f1(y0)}" width="${D.f1(bw)}" height="${D.f1(bh)}" fill="${I.sheet}" stroke="${I.edge}" stroke-width="1"/>`;
    s += D.grid(T, O.corner, { board: b, step: O.all && O.grid === 10 && T.s >= 3 ? 1 : O.grid, names: O.names, box: V, avoid: [...sh.shapes.values()].filter((q) => !G || q.id !== G.id).map((q) => T.P(...labelAt(q))) });
    const one = O.all ? picked() : null;
    if (O.all) s += everything(sh, b, I); else for (const q of sh.shapes.values()) if (!G || q.id !== G.id) s += other(q, b, I);
    if (G) s += active(m, G, b, I, T, big);
    const pts = one ? [one] : absRows(m) ? [{ id: '', ...(m.rows[S.cur] || m.rows[0]) }] : m && m.G && m.kind === 'mark' ? m.pts.map((id) => G.pm.get(id)) : m && m.kind === 'arc' && G.pm.has(m.curve.center) ? [G.pm.get(m.curve.center)] : [];
    const marks = pts.map((p) => { const q = D.measure(T, O.corner, p); return { h: q.h.mm, v: q.v.mm }; });
    s += D.rulers(T, O.corner, { units: O.units, V, band, marks, board: b });
    const box = { x: Math.max(band, x0), y: Math.max(band, y0) }; box.w = Math.min(w - band, x0 + bw) - box.x; box.h = Math.min(h - band, y0 + bh) - box.y;
    const zoom = G ? lens(m, G, b, I, big, band) : '', taken = [], fr = G ? front(m, G, b, T, big, box, false, taken, !!zoom) : '';
    if (pts.length) { const d = D.dims(T, O.corner, pts, { avoid: taken, units: O.units, board: b, size: Math.min(w, h) < 380 ? 13 : big ? 24 : 16, V: { x: band, y: band, w: w - 2 * band, h: h - 2 * band } }); s += d.lines + d.tags + fr; } else s += fr;
    if (m && m.kind === 'rows') s += rowDims(m, b, I, big, T, { x: 0, y: band, w, h: h - 2 * band }, !zoom);
    s += zoom;
    const svg = $('.tr-svg'); svg.setAttribute('width', w); svg.setAttribute('height', h); svg.setAttribute('viewBox', `0 0 ${w} ${h}`); svg.innerHTML = s;
    const zi = $('[data-zoom]'); if (document.activeElement !== zi) zi.value = pct().toFixed(1); $('[data-t="real"]').classList.toggle('on', Math.abs(pct() - 100) < 0.05); $('[data-t="lock"]').classList.toggle('on', S.lock); $('[data-t="lock"]').setAttribute('aria-pressed', S.lock); st.classList.toggle('locked', S.lock);
    const f = $('.tr-flip'); f.hidden = !flip; if (flip) f.innerHTML = ic('volteo', 's in') + ' Dale la vuelta a la plancha';
  }
  // ---- todos los puntos a la vez. Los de las tablas de una curva no tienen letra: se numeran 1, 2, 3…
  const allPts = (G) => (G.all ??= (() => { let n = 0; return [...G.pm.values(), ...[...G.els.values()].filter((e) => e.kind === 'ordinates').flatMap((e) => (e.rows || []).map((r) => ({ id: String(++n), x: r.x, y: r.y })))]; })());
  const picked = () => { if (!S.pt) return null; const i = S.pt.lastIndexOf('|'), G = sheet().shapes.get(S.pt.slice(0, i)); return (G && allPts(G).find((p) => p.id === S.pt.slice(i + 1))) || null; };
  function everything(sh, b, I) {
    const L2 = [...sh.shapes.values()], at = L2.flatMap((G) => allPts(G).map((p) => [...T.P(p.x, p.y), 6])), A0 = T.P(0, 0), B0 = T.P(sh.w, sh.h), g = 24, x = Math.max(g, Math.min(A0[0], B0[0])), y = Math.max(g, Math.min(A0[1], B0[1])), box = { x, y, w: Math.min(V.w - g, Math.max(A0[0], B0[0])) - x, h: Math.min(V.h - g, Math.max(A0[1], B0[1])) - y }, near2 = (G) => { const A = T.P(G.bbox[0], G.bbox[1]), B = T.P(G.bbox[2], G.bbox[3]), o = 60; return Math.max(A[0], B[0]) > -o && Math.min(A[0], B[0]) < V.w + o && Math.max(A[1], B[1]) > -o && Math.min(A[1], B[1]) < V.h + o; };
    return L2.filter(near2).map((G) => {
      const c = T.P(...labelAt(G)), mine = S.pt && S.pt.startsWith(G.id + '|') ? new Set([S.pt.slice(G.id.length + 1)]) : new Set();
      return `<path d="${loopD(G)}" fill="${I.tint}" fill-opacity="${b === 'black' ? 0.1 : 0.05}" fill-rule="evenodd"/>${[...G.els.values()].filter((e) => !e.opt || O.extra).map((e) => D.drawLine(T, e.edge ? { ...e, type: 'edge' } : e, b, 'on', 0.6)).join('')}${D.txt(c[0], c[1], String(G.it.num ?? ''), 17, I.dim, { op: 0.75, halo: I.halo })}${D.points(T, allPts(G), { board: b, center: G.c, size: 14, now: mine, share: at, box })}`;
    }).join('');
  }
  // encuadre automático: de la esquina del 0 hasta la pieza (así se ve de dónde se mide y la pieza sale lo más grande posible)
  function near(sh, m, flip, { w, h, Wm, Hm, pad, fit }) {
    if (O.whole || !m || !m.G || m.kind === 'phase') return null;
    const T1 = D.mapper(sh.w, sh.h, { rot: O.rot, flip }), c = D.cornerSides(T1, O.corner), b = m.G.bbox, A = T1.P(b[0], b[1]), B = T1.P(b[2], b[3]);
    const rw = Math.min(Wm, (c.h === 'left' ? Math.max(A[0], B[0]) : Wm - Math.min(A[0], B[0])) + 45), rh = Math.min(Hm, (c.v === 'top' ? Math.max(A[1], B[1]) : Hm - Math.min(A[1], B[1])) + 45), s = Math.min((w - 2 * pad) / rw, (h - 2 * pad) / rh, fit * 3);
    if (s < fit * 1.2) return null;
    const put = (L, room, start) => (L * s <= room - 2 * pad ? (room - L * s) / 2 : start ? pad : room - pad - L * s);
    return { s, ox: put(Wm, w, c.h === 'left'), oy: put(Hm, h, c.v === 'top') };
  }
  // tabla «avanza y sube»: las dos medidas del punto elegido, sobre su línea base
  const rowFoot = (c, r) => (c.base.along === 'x' ? { x: r.x, y: c.base.y } : { x: c.base.x, y: r.y });
  const way = (a, b) => (Math.abs(b[0] - a[0]) > Math.abs(b[1] - a[1]) ? (b[0] > a[0] ? GO.right : GO.left) : b[1] > a[1] ? GO.down : GO.up);
  function rowDims(m, b, I, big, T2 = T, box = null, top2 = true) {
    const c = m.curve, r = m.rows[S.cur] || m.rows[0]; if (!c.base || absRows(m)) return '';
    const o = T2.P(c.base.x, c.base.y), f = rowFoot(c, r), F = T2.P(f.x, f.y), Q = T2.P(r.x, r.y), z = big ? 22 : 15, far = m.all.reduce((a, q) => (q.d > a.d ? q : a)), e = rowFoot(c, far), E = T2.P(e.x, e.y);
    // las pastillas van por fuera: la de avanzar, al otro lado de la curva; la de la altura, más allá del punto
    const up = [Q[0] - F[0], Q[1] - F[1]], n = Math.hypot(...up) || 1, u = [up[0] / n, up[1] / n], lab = [(o[0] + F[0]) / 2 - u[0] * z * 1.3, (o[1] + F[1]) / 2 - u[1] * z * 1.3], top = [Q[0] + u[0] * z * 1.9, Q[1] + u[1] * z * 1.9], tx = zero(r.h) ? 'en la raya' : `${way(F, Q)} ${L(r.h)}`, lx = `${way(o, E)} ${L(r.d)}`;
    if (box) for (const [p, t] of [[lab, lx], [top, tx]]) { const w = String(t).length * z * 0.28 + z * 0.6, h = z; p[0] = clamp(p[0], box.x + w, box.x + box.w - w); p[1] = clamp(p[1], box.y + h, box.y + box.h - h); }
    return `<path d="M${D.pt(o)}L${D.pt(E)}" stroke="${I.soft}" stroke-width="1.5" stroke-dasharray="6 4"/><path d="M${D.pt(o)}L${D.pt(F)}L${D.pt(Q)}" fill="none" stroke="${I.dim}" stroke-width="3"/><circle cx="${D.f1(o[0])}" cy="${D.f1(o[1])}" r="6" fill="${I.dim}" stroke="${I.halo}" stroke-width="2"/>${D.pill(lab[0], lab[1], lx, z, I.dim, I.dimInk, { st: I.halo })}${top2 ? D.pill(top[0], top[1], tx, z, I.dim, I.dimInk, { st: I.halo }) : ''}`;
  }
  const labelAt = (G) => (G.it.label ? [G.it.label.x, G.it.label.y] : G.c);
  const loopD = (G, T2 = T) => G.loops.map((q) => D.poly(T2, q.pts, true)).join('');
  // las demás piezas: tenues; las ya cortadas, como un hueco
  function other(G, b, I) {
    const q = W.byItem.get(G.id), ok = itemDone(q), some = !ok && q.keys.some((k) => done.has(k)), d = loopD(G), [cx, cy] = T.P(...labelAt(G));
    const z = clamp((G.it.label && G.it.label.r ? G.it.label.r : 12) * T.s * 0.95, 9, 22), num = G.it.num ?? '';
    return `<path d="${d}" fill="${ok ? '#5c6e7c' : I.tint}" fill-opacity="${ok ? 0.55 : b === 'black' ? 0.05 : 0.03}" fill-rule="evenodd" stroke="${I.soft}" stroke-width="${some ? 1.6 : 1}" ${ok || some ? '' : 'stroke-dasharray="3 4"'} opacity="${ok || some ? 0.75 : 0.5}"/>${ok ? `<path d="M-7 1l5 5 9-11" transform="translate(${D.f1(cx)} ${D.f1(cy)}) scale(${D.f1(z / 15)})" fill="none" stroke="${I.done}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>` : D.txt(cx, cy, String(num), D.f1(z), I.soft, { op: 0.6, w: 700, halo: I.halo })}`;
  }
  const baseId = (G, bs) => [...G.pm.values()].find((p) => Math.abs(p.x - bs.x) < 0.3 && Math.abs(p.y - bs.y) < 0.3);
  // tabla cuya línea base no arranca en ningún punto marcado: se miden los puntos desde los bordes, como todos los demás
  const absRows = (m) => { if (!m || m.kind !== 'rows') return false; const bs = m.curve.base; if (!bs) return true; if (baseId(m.G, bs)) return false; const q = D.measure(T || D.mapper(sheet().w, sheet().h, { rot: O.rot }), O.corner, bs); return !(zero(q.h.mm) && zero(q.v.mm)); };
  const cutLines = (m) => m.els.filter((e) => e.from && e.to && e.el === 'line');
  const passed = (m, G) => { const s = sheet(), P = new Set(), E = new Set(), at = s.micro.indexOf(m); s.micro.forEach((q, i) => { if (q.item !== G.id || (i >= at && !done.has(q.key)) || q === m) return; q.pts.forEach((p) => P.add(p)); q.els.forEach((e) => E.add(e.id)); }); return { P, E }; };
  function active(m, G, b, I, T2, big) {
    const { E } = passed(m, G), now = new Set(m.els.map((e) => e.id)), k = big ? 1.35 : 1, cutting = m.phase !== 'marcar'; let lo = '', hi = '';
    for (const e of G.els.values()) {
      if (e.opt && !now.has(e.id) && !O.extra) continue;
      const p = e.stripOf ? { ...e, zone: e.stripOf.poly } : e;
      if (e.edge) { lo += D.drawLine(T2, { ...e, type: 'edge' }, b, 'on', k); continue; }
      if (now.has(e.id)) hi += D.drawLine(T2, p, b, 'now', k); else lo += D.drawLine(T2, p, b, E.has(e.id) || cutting ? 'on' : 'dim', E.has(e.id) || cutting ? k * 0.85 : k);
    }
    const paper = (m.zones || []).map((z) => `<path d="${D.poly(T2, z, true)}" fill="url(#tp${b === 'black' ? 'b' : 'w'})"/>`).join('');   // zona de papel que se despega
    return `<path d="${loopD(G, T2)}" fill="${I.tint}" fill-opacity="${b === 'black' ? 0.12 : 0.07}" fill-rule="evenodd"/>${paper}${lo}${hi}`;
  }
  function front(m, G, b, T2, big, box, lensOn = false, taken = null, bare = false) {
    const { P } = passed(m, G), now = new Set(m.pts), size = big ? 19 : 15, put = taken || [], used = []; let s = '';
    const named = m.kind === 'cut' && cutLines(m).length <= 6 ? new Set(cutLines(m).flatMap((e) => [e.from, e.to])) : null;   // (si al lado se nombran las letras, se ven también en el dibujo)
    if (named) for (const id of named) now.add(id);
    const from0 = m.kind === 'rows' && m.curve.base && baseId(G, m.curve.base); if (from0) now.add(from0.id);   // («Desde C…»: que se vea dónde está C)
    const show = [...G.pm.values()].filter((p) => now.has(p.id) || (named && named.has(p.id)) || (P.has(p.id) && m.phase === 'marcar'));
    if (m.kind === 'rows') s += m.all.map((r, i) => { const [x, y] = T2.P(r.x, r.y), c = i - m.from === S.cur, on = i >= m.from && i < m.from + 6; return i < m.from + 6 ? `<circle cx="${D.f1(x)}" cy="${D.f1(y)}" r="${c ? 7 : on ? 4.5 : 3}" fill="${c ? D.inkOf(b).dim : D.inkOf(b).ink}" stroke="${D.inkOf(b).halo}" stroke-width="1.5"/>` : ''; }).join('');
    const letters = D.points(T2, show, { board: b, center: G.c, now, cur: m.kind === 'mark' ? m.pts[S.cur] : null, size: lensOn ? size * 0.95 : size, box, taken: put, quiet: true, bare });
    for (const q of put) used.push([q[0], q[1], q[2], q[2]]);           // (los números de las rayas no pisan letras ni otros números)
    for (const p of show) if (now.has(p.id)) { const [x, y] = T2.P(p.x, p.y); used.push([x, y, 9, 9]); }
    if (m.kind === 'join' || m.kind === 'curve') for (const e of m.els) if (e.el === 'line' && Math.hypot(...[0, 1].map((i) => T2.P(e.pts[0].x, e.pts[0].y)[i] - T2.P(e.pts[1].x, e.pts[1].y)[i])) > (big ? 150 : 100)) s += D.span(T2, e.pts[0], e.pts[e.pts.length - 1], R(e.len), { board: b, type: e.type, size: big ? 22 : 15, box, used });
    if (m.kind === 'check') s += D.span(T2, G.pm.get(m.check.a), G.pm.get(m.check.b), R(m.check.len), { board: b, size: big ? 26 : 18, box, used });
    if (m.kind === 'arc') { const M = G.pm.get(m.curve.center), q = m.curve.pts[Math.floor(m.curve.pts.length * 0.4)]; if (M && q && m.curve.r * T2.s > 60) s += D.span(T2, M, q, `radio ${L(m.curve.r)}`, { board: b, size: big ? 20 : 14, box, used }); }
    return s + letters;
  }
  // lupa: si lo de este paso se ve muy pequeño, se enseña ampliado en la esquina que quede más libre
  function lens(m, G, b, I, big, band) {
    if (!m.pts.length && !m.els.length && m.kind !== 'rows') return '';
    const Q = [...m.pts.map((id) => G.pm.get(id)), ...(m.kind === 'rows' ? [...m.all, ...m.all.map((r) => (m.curve.base && !absRows(m) ? rowFoot(m.curve, r) : r))] : m.els.flatMap((e) => e.pts))].filter(Boolean), bx = Q.reduce((a, p) => [Math.min(a[0], p.x), Math.min(a[1], p.y), Math.max(a[2], p.x), Math.max(a[3], p.y)], [1e9, 1e9, -1e9, -1e9]);
    const ex = Math.max(bx[2] - bx[0], bx[3] - bx[1]), lim = big ? 95 : 72;
    if (ex * T.s > lim) return '';
    const R = Math.min(V.w, V.h) * (big ? 0.36 : 0.32); if (R < 105) return '';
    const cx = (bx[0] + bx[2]) / 2, cy = (bx[1] + bx[3]) / 2, [X, Y] = T.P(cx, cy), span = clamp(ex * 2.2, 26, 1e4), s = R / span, o = band + 8;
    const spots = [[V.w - o - R, o], [o, o], [V.w - o - R, V.h - o - R], [o, V.h - o - R]], q = spots.reduce((a, p) => { const d = Math.hypot(p[0] + R / 2 - X, p[1] + R / 2 - Y); return !a || d > a.d ? { p, d } : a; }, null).p;
    const T2 = D.mapper(T.w, T.h, { s, rot: T.rot, flip: T.flip }), c = T2.P(cx, cy), T3 = D.mapper(T.w, T.h, { s, rot: T.rot, flip: T.flip, ox: q[0] + R / 2 - c[0], oy: q[1] + R / 2 - c[1] });
    const r0 = Math.max(12, span * T.s / 2), near = [...sheet().shapes.values()].filter((g) => g !== G && g.bbox[0] < cx + span && g.bbox[2] > cx - span && g.bbox[1] < cy + span && g.bbox[3] > cy - span);
    return `<clipPath id="tr-lc"><rect x="${D.f1(q[0])}" y="${D.f1(q[1])}" width="${D.f1(R)}" height="${D.f1(R)}" rx="14"/></clipPath><rect x="${D.f1(X - r0)}" y="${D.f1(Y - r0)}" width="${D.f1(2 * r0)}" height="${D.f1(2 * r0)}" rx="5" fill="none" stroke="#f0a020" stroke-width="2.5"/><path d="M${D.f1(X)} ${D.f1(Y + (q[1] > Y ? r0 : -r0))}L${D.f1(q[0] + R / 2)} ${D.f1(q[1] > Y ? q[1] : q[1] + R)}" stroke="#f0a020" stroke-width="2" stroke-dasharray="5 4"/>
      <g clip-path="url(#tr-lc)"><rect x="${D.f1(q[0])}" y="${D.f1(q[1])}" width="${D.f1(R)}" height="${D.f1(R)}" fill="${I.sheet}"/>${D.grid(T3, O.corner, { board: b, step: O.grid ? 10 : 0, names: false, box: { x: q[0], y: q[1], w: R, h: R } })}${near.map((g) => `<path d="${loopD(g, T3)}" fill="none" stroke="${I.soft}" stroke-dasharray="3 4" opacity=".5"/>`).join('')}${active(m, G, b, I, T3, big)}${front(m, G, b, T3, big, { x: q[0], y: q[1] + 24, w: R, h: R - 24 }, true)}${m.kind === 'rows' ? rowDims(m, b, I, big, T3, { x: q[0], y: q[1] + 26, w: R, h: R - 26 }) : ''}</g>
      <rect x="${D.f1(q[0])}" y="${D.f1(q[1])}" width="${D.f1(R)}" height="${D.f1(R)}" rx="14" fill="none" stroke="#f0a020" stroke-width="3.5"/>${D.pill(q[0] + 46, q[1] + 14, 'De cerca', 12, '#f0a020', '#1c1206')}`;
  }

  // ------------------------------------------------------------------ lo que se dice en cada paso
  const disc = (t) => `<i class="tr-let${String(t).length > 1 ? ' two' : ''}">${esc(t)}</i>`;
  const ARW = { left: 'M5 3v18M12 12h23m-8-8 8 8-8 8', right: 'M35 3v18M28 12H5m8-8-8 8 8 8', top: 'M9 3h22M20 9v13m-7-6 7 7 7-7', bottom: 'M9 21h22M20 15V2m-7 6 7-7 7 7' };   // desde un borde: la pared y hacia dónde se mide
  const DIR = { left: 'M34 12H8m8-8L8 12l8 8', right: 'M6 12h26m-8-8 8 8-8 8', top: 'M20 22V3m-8 8 8-8 8 8', bottom: 'M20 2v19m-8-8 8 8 8-8' };
  const arw = (side, A = ARW) => `<svg class="tr-arw" viewBox="0 0 40 24" aria-hidden="true"><path d="${A[side]}" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  function coord(id, p, i, n) {
    const m = D.measure(T || D.mapper(sheet().w, sheet().h, { rot: O.rot }), O.corner, p), one = (q) => zero(q.mm) ? `<div class="tr-m e"><b>En el borde ${D.EDGE_TXT[q.side]}</b></div>` : `<div class="tr-m${L(q.mm).length > 7 ? ' lg' : ''}"><b>${L(q.mm)}</b><span>${arw(q.side)}${D.SIDE_TXT[q.side]}</span></div>`;
    return `<div class="tr-pt" data-pt="${i}">${disc(id)}<div class="tr-ms">${zero(m.h.mm) && zero(m.v.mm) ? '<div class="tr-m e"><b>En la esquina del 0</b></div>' : one(m.h) + one(m.v)}</div></div>`;
  }
  const SD = { 'la izquierda': 'left', 'la derecha': 'right', arriba: 'top', abajo: 'bottom' }, GO = { left: '←', right: '→', up: '↑', down: '↓' };
  const zero = (mm) => Math.abs(mm) < 0.05;
  const LATER = { cut: 'Luego se corta del todo', score: 'Luego se corta a la mitad', strip: 'Luego se quita esta tira', bevel: 'Luego se corta inclinado', pencil: 'Sólo lápiz: no se corta' };
  const typeRow = (type) => { const m = micro(); return `<div class="tr-type">${D.sample(type, tone(), 62, 20)}<span><b>${m && m.phase === 'marcar' ? LATER[type] : D.KINDS[type].t}</b></span></div>`; };
  // corte de la plancha visto de canto: cuánto entra el cúter
  function section(type) {
    const w = 260, y = 34, t = 34, P = 4, dark = O.board === 'blackcore', foam = dark ? '#3a3d42' : '#f7f5ee', pap = tone() === 'black' ? '#0d0e10' : '#fff', c = D.colorOf(type, 'black'); let cut = '', knife = (x, yy, a) => `<g transform="translate(${x} ${yy}) rotate(${a})"><path d="M0 0L-7 -15V-40H7V-9Z" fill="#cfd6de" stroke="#5b6672" stroke-width="1.5"/><rect x="-9" y="-62" width="18" height="24" rx="4" fill="#f0a020"/></g>`;
    if (type === 'cut') cut = `<path d="M130 ${y}V${y + t}" stroke="${c}" stroke-width="4"/>${knife(130, y + t + 2, 0)}`;
    else if (type === 'score') cut = `<path d="M130 ${y}V${y + t - P - 1}" stroke="${c}" stroke-width="4"/>${knife(130, y + t - P - 2, 0)}`;
    else if (type === 'strip') cut = `<path d="M104 ${y - 1}H156V${y + t - P}H104Z" fill="#1d2b3a"/><path d="M104 ${y}V${y + t - P}M156 ${y}V${y + t - P}" stroke="${c}" stroke-width="4"/><path d="M130 ${y + 20}V${y - 18}m-8 9 8-9 8 9" stroke="${c}" stroke-width="4" fill="none"/>`;
    else if (type === 'paper') cut = `<path d="M62 ${y - 1}H200V${y + P}H62Z" fill="${foam}"/><path d="M200 ${y + 1}C150 ${y} 128 ${y - 16} 118 ${y - 44}" fill="none" stroke="#5b6672" stroke-width="6.5"/><path d="M200 ${y + 1}C150 ${y} 128 ${y - 16} 118 ${y - 44}" fill="none" stroke="${pap}" stroke-width="4.5"/><path d="M100 ${y - 18}q2 -20 18 -28m-10 -2 10 2 -4 9" stroke="#ffb14e" stroke-width="4" fill="none"/>`;
    else if (type === 'bevel') cut = `<path d="M130 ${y}L${130 + t} ${y + t}H262V${y}Z" fill="#1d2b3a"/><path d="M130 ${y}L${130 + t - 3} ${y + t - 3}" stroke="${c}" stroke-width="4"/>${knife(130 + t * 0.7, y + t * 0.7, -45)}`;
    return `<svg class="tr-sec" viewBox="0 -24 ${w} 108" role="img" aria-label="${esc(type === 'paper' ? 'Se despega sólo el papel de arriba; la espuma se queda' : D.KINDS[type].h)}"><rect x="8" y="${y}" width="${w - 16}" height="${t}" fill="${foam}"/><rect x="8" y="${y}" width="${w - 16}" height="${P}" fill="${pap}" stroke="#7b8896" stroke-width=".7"/><rect x="8" y="${y + t - P}" width="${w - 16}" height="${P}" fill="${pap}" stroke="#7b8896" stroke-width=".7"/>${cut}</svg>`;
  }
  const gaugePic = () => { const I = D.inkOf(tone()); return `<svg class="tr-sec" viewBox="0 0 260 104" role="img" aria-label="Retal de canto en el borde"><rect x="0" y="0" width="260" height="104" fill="#5c6e7c"/><path d="M0 104V34H260V104Z" fill="${I.sheet}"/><rect x="24" y="34" width="150" height="22" fill="#f0a020" stroke="#7a4b00"/>${D.txt(99, 45, 'retal de canto', 12, '#1c1206')}<path d="M24 60H236" stroke="${I.ink}" stroke-width="2.5" stroke-dasharray="1 5" stroke-linecap="round"/><path d="M190 60l12 -7 34 -34 10 9 -34 34Z" fill="#ffd84d" stroke="#7a5a00"/>${D.txt(99, 19, 'borde de la pieza', 12, '#fff')}<path d="M0 34H260" stroke="${D.colorOf('cut', tone())}" stroke-width="3"/>${D.txt(99, 82, 'raya', 12, I.ink)}</svg>`; };
  const unitText = (s) => (O.units === 'cm' ? s : String(s || '').replace(/(\d+(?:[.,]\d+)?)\s*cm\b/g, (_, v) => L(parseFloat(v.replace(',', '.')) * 10)));
  const groupTypes = (els) => [...new Set(els.map((e) => e.type))];
  const joinTxt = (e) => (e.from && e.to ? `${disc(e.from)}<em>—</em>${disc(e.to)}` : `<span>${esc(e.name || 'línea')}</span>`);
  function body(m) {
    const st = m.st, G = m.G;
    if (m.kind === 'phase') { const [t, h] = PHASE_TXT[m.phase] || [st.title, '']; const ty = { medio: 'score', quitar: 'strip', bisel: 'bevel', cortar: 'cut' }[m.phase]; return { t, h: `<p class="tr-p">${esc(h)}</p>${ty ? section(ty) : `<p class="tr-p">Mide siempre desde la esquina del <b class="tr-zero">0</b>.</p>`}${m.phase === 'marcar' && tone() === 'black' ? '<p class="tr-note">Plancha negra: lápiz o bolígrafo de gel blanco.</p>' : ''}${m.pass > 1 && m.phase === 'marcar' ? '<p class="tr-note">Se calcan de las piezas ya cortadas.</p>' : ''}`, ok: 'Siguiente' }; }
    if (m.kind === 'mark') return { t: `Marca ${and(m.pts)}`, h: m.pts.map((id, i) => coord(id, G.pm.get(id), i, m.pts.length)).join('') };
    if (m.kind === 'join') return { t: m.els.length > 1 ? 'Únelos con la regla' : `Une ${and([m.els[0].from, m.els[0].to].filter(Boolean))}`, h: `${m.els.map((e) => `<div class="tr-ln">${joinTxt(e)}<b>${R(e.len)}</b></div>`).join('')}${groupTypes(m.els).map(typeRow).join('')}` };
    if (m.kind === 'gauge' && Math.abs(m.els[0].gauge.d - W.data.thickness) >= 0.3) return { t: `Raya a ${L(m.els[0].gauge.d)} del borde`, h: `<p class="tr-p">${m.els[0].name ? `Es la <b>${esc(m.els[0].name)}</b>. ` : ''}Mide <b>${esc(L(m.els[0].gauge.d))}</b> desde el borde de la pieza en las dos puntas y une las marcas.</p>${typeRow(m.els[0].type)}` };
    if (m.kind === 'gauge') return { t: m.els[0].name ? `Raya para: ${m.els[0].name}` : 'Raya con un retal', h: `<p class="tr-p">Pon un retal de la misma plancha <b>de canto</b>, al borde de la pieza, y pasa el lápiz por el otro lado. La raya queda a <b>${esc(L(m.els[0].gauge.d))}</b> del borde.</p>${gaugePic()}${typeRow(m.els[0].type)}` };
    if (m.kind === 'rows') {
      if (absRows(m)) {
        const Q = m.rows.map((r) => D.measure(T, O.corner, r)), head = (q) => `${arw(q.side)} ${D.SIDE_TXT[q.side].replace('desde ', '')}`;
        return { t: `Marca ${m.rows.length === 1 ? 'este punto' : `estos ${m.rows.length} puntos`}`, sub: m.curve.rows.length > 6 ? `Del ${m.from + 1} al ${m.from + m.rows.length}, de ${m.curve.rows.length}` : '', h: `<p class="tr-p">Desde los bordes de la plancha:</p><table class="tr-tab"><thead><tr><th>${head(Q[0].h)}</th><th>${head(Q[0].v)}</th></tr></thead><tbody>${Q.map((q, i) => `<tr data-row="${i}" class="${i === S.cur ? 'on' : ''}"><td>${L(q.h.mm)}</td><td>${L(q.v.mm)}</td></tr>`).join('')}</tbody></table>` };
      }
      const c = m.curve, bs = c.base, id = bs && baseId(G, bs), dirOf = (ax, sg) => { const o = T.P(0, 0), q = T.P(ax === 'x' ? sg : 0, ax === 'x' ? 0 : sg), dx = q[0] - o[0], dy = q[1] - o[1]; return Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'la derecha' : 'la izquierda') : dy > 0 ? 'abajo' : 'arriba'; };
      const go2 = bs ? dirOf(bs.along, bs.dir) : '', up = bs ? dirOf(bs.along === 'x' ? 'y' : 'x', bs.up) : '';
      return { t: `Marca ${m.rows.length === 1 ? 'este punto' : `estos ${m.rows.length} puntos`}`, sub: c.rows.length > 6 ? `Del ${m.from + 1} al ${m.from + m.rows.length}, de ${c.rows.length}` : '', h: `<p class="tr-p">${bs ? `${id ? `Desde ${disc(id.id)}, avanza` : 'Desde la esquina del <b class="tr-zero">0</b>, avanza'} hacia <b>${go2}</b> y luego mide hacia <b>${up}</b>, con la escuadra.` : ''}</p><table class="tr-tab"><thead><tr><th>Avanza ${bs ? arw(SD[go2], DIR) : ''}</th><th>Mide ${bs ? arw(SD[up], DIR) : ''}</th></tr></thead><tbody>${m.rows.map((r, i) => `<tr data-row="${i}" class="${i === S.cur ? 'on' : ''}"><td>${L(r.d)}</td><td>${zero(r.h) ? '<small>en la raya</small>' : L(r.h)}</td></tr>`).join('')}</tbody></table>` };
    }
    if (m.kind === 'pins') return { t: G.it.flip ? 'Agujerea la plantilla' : 'Pincha las líneas de dentro', h: `${m.pts.length > 8 ? `<p class="tr-p"><b>${m.pts.length} marcas</b>, en el dibujo.</p>` : `<div class="tr-pins">${m.pts.map(disc).join('')}</div>`}<p class="tr-p">${G.it.flip ? 'Antes de darle la vuelta a la pieza ya cortada, atraviésala con un alfiler en la punta de cada línea. Si la punta cae en el borde, haz una rayita en el canto.' : 'Sin mover la plantilla, atraviésala con un alfiler en la punta de cada línea. Si la punta cae en el borde, haz ahí una rayita. Luego quita la plantilla.'}</p>` };
    if (m.kind === 'copy') {
      const src = W.byItem.get(G.it.from), hole = G.loops.some((q) => q.role === 'hole');
      return { t: G.it.flip ? 'Dale la vuelta a la plantilla y repásala' : 'Apoya la plantilla y repásala', h: `<div class="tr-cp">${src ? thumb(src.G, 118, 76) : ''}<em>${ic(G.it.flip ? 'volteo' : 'siguiente', 'l')}</em>${thumb(G, 118, 76)}</div><p class="tr-p">Apoya la pieza <b>${esc(G.it.num)}</b> ya cortada en las dos marcas y pasa el lápiz por todo el borde${hole ? ' y por los agujeros' : ''}.</p>${G.it.flip && m.pins ? '<p class="tr-note">Sin moverla, mete el alfiler por los agujeros: marcan las líneas de dentro.</p>' : ''}${G.it.flip && src && [...src.G.els.values()].some((e) => e.type === 'bevel' && e.gauge) ? '<p class="tr-note">El borde inclinado queda en alto: lleva el lápiz derecho, pegado a la punta de arriba.</p>' : ''}` };
    }
    if (m.kind === 'curve') return { t: 'Une los puntos', h: `<p class="tr-p">De ${disc(m.curve.from)} a ${disc(m.curve.to)}, de punto en punto, con la regla.</p>${typeRow(m.curve.type)}` };
    if (m.kind === 'arc') { const c = m.curve; return c.drill ? { t: `Pincha un agujero en ${c.center}`, h: `${coord(c.center, G.pm.get(c.center), 0, 1)}<p class="tr-p">Con un pincho o una brocheta: ${esc(L(c.d || c.r * 2))} de ancho.</p>` } : c.full && (c.d || c.r * 2) <= 22 ? { t: `Dibuja un agujero en ${c.center}`, h: `<div class="tr-ln">${disc(c.center)}<em>centro</em><b>${L(c.d || c.r * 2)}</b></div><p class="tr-p">Un círculo de ${L(c.d || c.r * 2)} de lado a lado, a pulso, con la letra en el centro.</p>${typeRow(c.type)}` } : { t: c.full ? 'Dibuja un círculo' : 'Redondea la esquina', h: `<div class="tr-ln">${disc(c.center)}<em>centro</em><b>radio ${L(c.r)}</b></div><p class="tr-p">Con compás, o con un vaso o una moneda de <b>${L(c.d || c.r * 2)}</b> de ancho.</p>${typeRow(c.type)}` }; }
    if (m.kind === 'check') return { t: 'Comprueba con la regla', cls: 'chk', h: `<div class="tr-ln big">${disc(m.check.a)}<em>a</em>${disc(m.check.b)}</div><div class="tr-huge">${R(m.check.len)}</div><p class="tr-p">Si no sale, repite esas dos marcas antes de seguir.</p>`, ok: 'Correcto' };
    const ty = { medio: 'score', quitar: 'strip', bisel: 'bevel', cortar: 'cut' }[m.phase] || groupTypes(m.els)[0], back2 = m.els.length && m.els.every((e) => e.side === 'back'), ls = cutLines(m);
    if (m.zones) { const [a, ...z] = unitText(st.text || '').split(/(?<=\.)\s+/); return { t: 'Despega el papel rayado', h: `<p class="tr-p">${esc(a)}${z.length ? ` ${esc(z.join(' '))}` : ''}</p>${section('paper')}<p class="tr-note">La espuma y el papel de abajo se quedan.</p>` }; }
    const say1 = unitText(st.text || ''), short = say1 && say1.length <= 64;
    return { t: short ? say1.replace(/\.$/, '') : VERB[ty], h: `${short ? '' : `<p class="tr-p">${esc(say1)}</p>`}${m.kind === 'cut' ? section(ty) : ''}${m.kind === 'cut' && ls.length && ls.length <= 6 ? `<div class="tr-lns">${ls.map((e) => `<div class="tr-ln sm">${joinTxt(e)}<b>${R(e.len)}</b></div>`).join('')}</div>` : ''}${m.kind === 'cut' ? '' : typeRow(ty)}${back2 ? '<p class="tr-note">Por la otra cara. El dibujo ya está del revés.</p>' : ''}` };
  }
  function say() {
    const sh = sheet(), m = micro(), box = $('.tr-say'), nav = $('.tr-nav');
    if (O.all) { sayAll(sh, box); nav.hidden = true; return; }
    if (S.fin || !m) { finish(box); nav.hidden = true; return; }
    nav.hidden = false;
    const q = m.kind === 'phase' ? null : W.byItem.get(m.item), P = W.pieces.get(m.piece), B = body(m), mine = sh.micro.filter((x) => x.item === m.item && x.phase === m.phase && x.kind !== 'phase'), k = mine.indexOf(m), ok = done.has(m.key);
    const last = q && q.keys[q.keys.length - 1] === m.key, tip = m.st.tip && !(m.phase === 'marcar' && m.G && m.G.it.how === 'template') && (m.kind === 'cut' || m.kind === 'say' || k === mine.length - 1) && m === sh.micro.find((x) => x.phase === m.phase && x.st.tip === m.st.tip && (x.kind === 'cut' || x.st === m.st && x.item === m.item && x === m)) ? m.st.tip : '';   // (cada consejo, una vez por plancha)
    box.innerHTML = `<div class="tr-who">${q ? `<i class="tr-num">${esc(m.G.it.num)}</i><div><b>${esc(m.G.it.name)}</b><small>${esc((PHASES[m.phase] || [m.phase])[0])} · ${k + 1} de ${mine.length}${m.opt ? ' · opcional' : ''}${P && P.qty > 1 ? ` · copia ${m.G.it.copy || 1} de ${P.qty}` : ''}</small></div><label class="tr-chk"><input type="checkbox" data-t="chk" ${ok ? 'checked' : ''}><span>Hecho</span></label>` : `<div><b>Plancha ${S.si + 1}</b></div>`}</div>
      <h2>${esc(B.t)}</h2>${B.sub ? `<p class="tr-sub">${esc(B.sub)}</p>` : ''}<div class="tr-b ${m.kind} ${B.cls || ''}">${B.h}</div>${tip ? `<p class="tr-tip">${ic('idea', 's')}<span>${esc(unitText(tip))}</span></p>` : ''}${last && H.fold ? `<button type="button" class="tr-fold" data-t="fold" data-piece="${esc(m.piece)}">${ic('doblar')}<span>Doblado y lugar</span></button>` : ''}`;
    box.scrollTop = 0; $('.tr-ok').innerHTML = `${ic('listo')}<b>${B.ok || 'Hecho'}</b>`; $('.tr-prev').disabled = S.si === 0 && S.mi === 0;
  }
  function sayAll(sh, box) {
    const y = box.scrollTop, was = box.dataset.all === String(sh.n), side = D.measure(T || D.mapper(sh.w, sh.h, { rot: O.rot }), O.corner, { x: 0, y: 0 });
    box.innerHTML = `<h2>Todos los puntos</h2><p class="tr-p">Mide siempre desde la esquina del <b class="tr-zero">0</b>.</p><button type="button" class="tr-fold" data-t="all">${ic('pasos')}<span>Volver al paso a paso</span></button>${[...sh.shapes.values()].map((G) => `<section class="tr-ap"><div class="tr-who"><i class="tr-num">${esc(G.it.num ?? '')}</i><div><b>${esc(G.it.name)}</b></div></div><table class="tr-tab all"><thead><tr><th></th><th>${D.SIDE_TXT[side.h.side]}</th><th>${D.SIDE_TXT[side.v.side]}</th></tr></thead><tbody>${allPts(G).map((p) => { const q = D.measure(T || D.mapper(sh.w, sh.h, { rot: O.rot }), O.corner, p), k = `${G.id}|${p.id}`; return `<tr data-apt="${esc(k)}" class="${k === S.pt ? 'on' : ''}"><td>${disc(p.id)}</td><td>${L(q.h.mm)}</td><td>${L(q.v.mm)}</td></tr>`; }).join('')}</tbody></table></section>`).join('')}`;
    box.dataset.all = sh.n; box.scrollTop = was ? y : 0;
    const on = S.pt && box.querySelector('tr.on'); if (on) on.scrollIntoView({ block: 'nearest' });
  }
  function setAll(on) { O.all = on; S.pt = null; S.zoom = null; S.lock = false; S.list = S.menu = false; saveO(); delete $('.tr-say').dataset.all; paintWork(); }
  function finish(box) {
    const sh = S.si, all = W.sheets.every((_, i) => sheetDone(i)), left = W.sheets.findIndex((_, i) => !sheetDone(i)), miss = W.items.filter((q) => q.si === sh && !itemDone(q));
    box.innerHTML = all ? `<div class="tr-fin"><div class="tr-em">${ic('listo')}</div><h2>${W.items.length} piezas cortadas</h2><p class="tr-p">Sigue el doblado y el pegado.</p>${H.fold ? '<button type="button" class="tr-go" data-t="fold">' + ic('pasos') + '<span>Armar paso a paso</span></button>' : ''}<button type="button" data-t="close">Volver al avión</button>${window.M3D_COMMUNITY && (window.M3D_COMMUNITY.wallets || window.M3D_COMMUNITY.donate) ? '<button type="button" class="cm-b cm-d cm-end">' + ic('donar', 's') + '<span>Ayúdanos a comprar una impresora 3D</span></button>' : ''}</div>`
      : `<div class="tr-fin"><div class="tr-em${miss.length ? ' q' : ''}">${ic(miss.length ? 'buscar' : 'listo')}</div><h2>${miss.length ? `Quedan ${miss.length} sin terminar en esta plancha` : `Plancha ${sh + 1} terminada`}</h2>${miss.length ? `<div class="tr-miss">${miss.slice(0, 8).map((q) => `<button type="button" data-item="${esc(q.G.id)}"><i class="tr-num">${esc(q.G.it.num)}</i>${esc(q.G.it.name)}</button>`).join('')}</div>` : '<p class="tr-p">Escribe su número en cada pieza.</p>'}${left >= 0 && W.sheets.length > 1 ? `<button type="button" class="tr-go" data-t="sheet" data-n="${(sh + 1 < W.sheets.length ? sh + 1 : left) + 1}"><span>Ir a la plancha ${(sh + 1 < W.sheets.length ? sh + 1 : left) + 1}</span>${ic('siguiente')}</button>` : ''}<button type="button" data-t="prev">${ic('anterior', 's')}<span>Volver</span></button></div>`;
  }

  // ------------------------------------------------------------------ moverse
  function go(si, mi) { S.si = clamp(si, 0, W.sheets.length - 1); S.mi = clamp(mi, 0, Math.max(0, sheet().micro.length - 1)); S.cur = 0; S.fin = false; saveDone(); paintWork(); }
  function next(mark) {
    const m = micro(); if (!m) return;
    if (mark) { done.add(m.key); }
    if (S.mi + 1 < sheet().micro.length) go(S.si, S.mi + 1); else { S.fin = true; saveDone(); paintWork(); }
  }
  function prev() { if (S.fin) { S.fin = false; paintWork(); return; } if (S.mi > 0) go(S.si, S.mi - 1); else if (S.si > 0) go(S.si - 1, 1e6); }
  function gotoItem(id) { const q = W.byItem.get(id); if (!q) return false; const M = W.sheets[q.si].micro, i = M.findIndex((m) => m.item === id && m.kind !== 'phase' && !done.has(m.key)); S.list = false; go(q.si, i >= 0 ? i : M.findIndex((m) => m.item === id && m.kind !== 'phase')); return true; }
  function gotoSheet(n) { const i = clamp(n - 1, 0, W.sheets.length - 1), j = W.sheets[i].micro.findIndex((m) => !done.has(m.key)); S.list = false; go(i, Math.max(0, j)); }
  function setDone(id, on = true) { const q = W.byItem.get(id) || W.items.find((x) => x.G.it.piece === id && !itemDone(x)) || W.items.find((x) => x.G.it.piece === id); if (!q) return false; q.keys.forEach((k) => (on ? done.add(k) : done.delete(k))); saveDone(); paintWork(); return true; }

  // ------------------------------------------------------------------ antes de empezar
  const thumbBoard = (w, h, sel) => { const k = 54 / 1016; return `<svg width="${Math.round(w * k) + 4}" height="${Math.round(h * k) + 4}" aria-hidden="true"><rect x="2" y="2" width="${Math.round(w * k)}" height="${Math.round(h * k)}" rx="2" fill="${D.inkOf(tone()).sheet}" stroke="${sel ? '#1b2027' : '#93a5b8'}" stroke-width="2"/></svg>`; };
  function mini(sh, w = 120) {                                       // plancha en pequeño con sus piezas
    const T2 = D.mapper(sh.w, sh.h, { s: w / Math.max(sh.w, sh.h) }), I = D.inkOf(tone());
    return `<svg width="${Math.round(T2.W * T2.s)}" height="${Math.round(T2.H * T2.s)}" aria-hidden="true"><rect width="100%" height="100%" fill="${I.sheet}"/>${[...sh.shapes.values()].map((G) => `<path d="${loopD(G, T2)}" fill="${I.tint}" fill-opacity=".14" fill-rule="evenodd" stroke="${I.soft}" stroke-width=".9"/>`).join('')}</svg>`;
  }
  function setupHtml() {
    const d = W && W.data, sizeOn = SIZES.findIndex((q) => q[0] === O.sheet[0] && q[1] === O.sheet[1]), cust = O.custom || sizeOn < 0, th = [3, 5, 10].includes(O.thickness);
    const st = (d && d.stats) || {}, n = d ? d.count ?? d.sheets.length : 0;
    const res = S.error ? `<div class="tr-err"><b>No se pudo calcular</b><p>${esc(S.error)}</p><button type="button" data-t="retry">Reintentar</button></div>`
      : !d ? '<div class="tr-wait"><span class="spin"></span><b>Calculando…</b></div>'
        : `<div class="tr-buy ${S.loading ? 'old' : ''}"><div class="tr-n">${n}</div><div><b>${n === 1 ? 'plancha' : 'planchas'} de ${sizeName(d.sheet.w, d.sheet.h)}</b><small>de ${fmt(d.thickness || O.thickness, 1)} mm · ${esc(BOARDS.find((b) => b[0] === O.board)[1].toLowerCase())}</small></div>${S.loading ? '<span class="spin"></span>' : ''}</div>
          <div class="tr-minis">${W.sheets.slice(0, 8).map((s) => mini(s, 76)).join('')}</div>
          <ul class="tr-facts"><li><b>${W.items.length}</b> piezas</li>${st.templates ? `<li><b>${st.templates}</b> ${st.templates === 1 ? 'se calca' : 'se calcan'} de otra</li>` : ''}</ul>
          ${S.was && !started() ? `<div class="tr-warn">${ic('alto', 's in')} <b>Medidas nuevas.</b> Cambió el avión o la plancha: se empieza de cero.${S.was.n ? ` Con lo de antes vuelven tus ${S.was.n} ${S.was.n === 1 ? 'pieza hecha' : 'piezas hechas'}.` : ' Con lo de antes sigues donde lo dejaste.'}</div>` : ''}
          ${(d.warnings || []).map((w) => `<div class="tr-warn">${ic('aviso', 's in')} ${esc(txtOf(w))}</div>`).join('')}
          <details open><summary>Herramientas</summary><ul class="tr-ul">${(d.tools || []).map((t) => `<li><span${t.why ? ` class="u-lab" tabindex="0"${tip(t.why.replace(/^./, (c) => c.toUpperCase()))}` : ''}>${esc(txtOf(t))}</span></li>`).join('')}</ul></details>
          ${(d.buy || []).length ? `<details><summary>Lista de compra</summary><ul class="tr-ul">${d.buy.map((t) => `<li>${esc(txtOf(t))}</li>`).join('')}</ul></details>` : ''}
          ${(d.notes || []).length ? `<details><summary>Notas</summary><ul class="tr-ul">${d.notes.map((t) => `<li>${esc(txtOf(t))}</li>`).join('')}</ul></details>` : ''}`;
    const left = `<h2>Plancha</h2>
        <h3>Tamaño</h3><div class="tr-opts sizes">${SIZES.map((q, i) => `<button type="button" data-size="${i}" class="${!cust && i === sizeOn ? 'on' : ''}">${thumbBoard(q[0], q[1], !cust && i === sizeOn)}<span><b>${q[2]}</b>${q[3] ? `<small>${q[3]}</small>` : ''}</span></button>`).join('')}<button type="button" data-size="x" class="${cust ? 'on' : ''}"><span><b>Otra medida</b></span></button></div>
        ${cust ? `<div class="tr-cust"><label>Ancho <input type="number" inputmode="decimal" data-cust="0" min="20" max="250" step="0.1" value="${O.sheet[0] / 10}"> cm</label><label>Alto <input type="number" inputmode="decimal" data-cust="1" min="20" max="250" step="0.1" value="${O.sheet[1] / 10}"> cm</label></div>` : ''}
        <h3>Color</h3><div class="tr-opts boards">${BOARDS.map(([k, t, h]) => `<button type="button" data-board="${k}" class="${O.board === k ? 'on' : ''}"><i class="tr-sw ${k}"></i><span><b>${t}</b>${h ? `<small>${h}</small>` : ''}</span></button>`).join('')}</div>
        <h3><span class="u-lab" tabindex="0"${tip('Las ranuras se hacen a esa medida. Para medirlo bien, apila 4 trozos, mide y divide entre 4.')}>Grosor</span></h3><div class="tr-opts th">${[3, 5, 10].map((t) => `<button type="button" data-th="${t}" class="${O.thickness === t ? 'on' : ''}"><i style="height:${t * 2.4}px"></i><b>${t} mm</b></button>`).join('')}<label class="${th ? '' : 'on'}">Medido <input type="number" inputmode="decimal" data-thx min="2" max="12" step="0.1" value="${O.thickness}"> mm</label></div>
        <details class="tr-more"${O.round === 'exact' ? ' open' : ''}><summary>Precisión</summary><div class="tr-opts"><button type="button" data-round="easy" class="${O.round === 'easy' ? 'on' : ''}"><span><b>Milímetros enteros</b><small>Recomendado</small></span></button><button type="button" data-round="exact" class="${O.round === 'exact' ? 'on' : ''}"><span><b>Exacta</b><small>Más puntos</small></span></button></div></details>`;
    const right = `<h2>Material</h2>${res}<div class="tr-start"><button type="button" class="tr-go" data-t="start" ${d && !S.loading ? '' : 'disabled'}><span>${d && started() ? `Seguir: ${nDone()} de ${W.items.length} piezas` : 'Empezar'}</span>${ic('siguiente')}</button>${d && started() ? '<button type="button" data-t="reset">Empezar de cero</button>' : ''}</div>`;
    return [left, right];
  }
  const txtOf = (t) => (typeof t === 'string' ? t : t.text || t.msg || t.name || '');
  const sizeName = (w, h) => { const q = SIZES.find((s) => s[0] === w && s[1] === h); return q ? q[2] : `${fmt(w / 10, 1)} × ${fmt(h / 10, 1)} cm`; };

  // ------------------------------------------------------------------ lista de piezas, opciones y «cómo se dibuja la cuadrícula»
  function thumb(G, w = 74, h = 54) {
    const b = G.bbox, bw = b[2] - b[0] || 1, bh = b[3] - b[1] || 1, turn = bh > bw * 1.25 && w > h ? 1 : 0, s = Math.min((w - 8) / (turn ? bh : bw), (h - 8) / (turn ? bw : bh)), T0 = D.mapper(sheet().w, sheet().h, { s, rot: turn }), c = T0.P(...G.c), T2 = D.mapper(sheet().w, sheet().h, { s, rot: turn, ox: w / 2 - c[0], oy: h / 2 - c[1] }), I = D.inkOf(tone());
    return `<svg width="${w}" height="${h}" style="background:${I.sheet}" aria-hidden="true"><path d="${loopD(G, T2)}" fill="${I.tint}" fill-opacity=".14" fill-rule="evenodd" stroke="${I.ink}" stroke-width="1.3"/>${[...G.els.values()].filter((e) => e.type === 'score' || e.type === 'strip' || e.type === 'bevel').map((e) => `<path d="${D.poly(T2, e.pts)}" fill="none" stroke="${D.colorOf(e.type, tone())}" stroke-width="1.2" stroke-dasharray="4 2"/>`).join('')}</svg>`;
  }
  function paintList() {
    const box = $('.tr-list'); box.hidden = !(S.list && S.view === 'work'); ui.classList.toggle('listed', !box.hidden); if (box.hidden) return;
    const cur = micro(), P = W.data.pieces || [], name = (id) => { const q = W.pieces.get(id); return q ? `la ${q.num}` : 'otra'; };
    box.innerHTML = `<div class="tr-lh"><b>Piezas · ${nDone()} de ${W.items.length}</b><button type="button" data-t="list" aria-label="Cerrar la lista">${ic('cerrar')}</button></div><div class="tr-bar"><i style="width:${nDone() / Math.max(1, W.items.length) * 100}%"></i></div><div class="tr-ls">${P.map((p) => {
      const its = W.items.filter((q) => q.G.it.piece === p.id); if (!its.length) return p.how === 'buy' ? `<div class="tr-pc buy"><i class="tr-num">${esc(p.num ?? '·')}</i><div><b>${esc(p.name)}</b><small>Se compra${p.note ? `: ${esc(p.note)}` : ''}</small></div></div>` : '';
      const G = its[0].G, how = p.how === 'template' || p.template_of ? `Se calca de ${name(p.template_of)}${p.mirror ? ', dándole la vuelta' : ''}` : p.qty > 1 ? `Mide una y calca ${p.qty - 1}${p.mirror ? ' (del revés)' : ''}` : 'Se mide';
      return `<div class="tr-pc ${its.every(itemDone) ? 'ok' : ''} ${cur && cur.piece === p.id ? 'cur' : ''}"><button type="button" class="tr-pm" data-item="${esc((its.find((q) => !itemDone(q)) || its[0]).G.id)}">${thumb(G)}<div><b><i class="tr-num">${esc(p.num)}</i> ${esc(p.name)}</b><small>${esc(how)}</small></div></button><div class="tr-cs">${its.map((q, i) => `<button type="button" data-item="${esc(q.G.id)}" class="${itemDone(q) ? 'ok' : cur && cur.item === q.G.id ? 'cur' : ''}" title="Copia ${i + 1}, en la plancha ${q.si + 1}">${itemDone(q) ? ic('listo', 's') : `P${q.si + 1}`}</button>`).join('')}</div></div>`;
    }).join('')}</div>`;
    const c = box.querySelector('.cur'); if (c) c.scrollIntoView({ block: 'center' });
  }
  const seg = (k, opts, v) => `<div class="tr-seg">${opts.map(([a, t]) => `<button type="button" data-set="${k}" data-v="${a}" class="${String(v) === String(a) ? 'on' : ''}">${t}</button>`).join('')}</div>`;
  function paintMenu() {
    const box = $('.tr-menu'); box.hidden = !S.menu; if (!S.menu) return;
    const T2 = D.mapper(100, 100, { rot: O.rot }), cs = ['tl', 'tr', 'bl', 'br'], at = (c) => { const q = D.cornerSides(T2, c); return `${q.v === 'top' ? 'arriba' : 'abajo'} a la ${q.h === 'left' ? 'izquierda' : 'derecha'}`; }, order = cs.slice().sort((a, b) => { const p = D.cornerSides(T2, a), q = D.cornerSides(T2, b); return (p.v === 'top' ? 0 : 2) + (p.h === 'left' ? 0 : 1) - ((q.v === 'top' ? 0 : 2) + (q.h === 'left' ? 0 : 1)); });
    box.innerHTML = `<div class="tr-lh"><b>Opciones</b><button type="button" data-t="menu" aria-label="Cerrar">${ic('cerrar')}</button></div><h4>Unidades</h4>${seg('units', [['cm', 'cm'], ['mm', 'mm'], ['in', 'pulgadas']], O.units)}${O.units === 'in' ? '<small>Redondeadas a 1/32″</small>' : ''}
      <h4>Cuadrícula</h4>${seg('grid', [[10, '1 cm'], [50, '5 cm'], [100, '10 cm'], [0, 'Ninguna']], O.grid)}<label class="tr-tg"><input type="checkbox" data-opt="names" ${O.names ? 'checked' : ''}> Letras y números (A1, B2…)</label><button type="button" data-t="how">${ic('cama', 's')}<span>Dibujar la cuadrícula en la plancha</span></button>
      <h4>Esquina del 0</h4><div class="tr-corners">${order.map((c) => `<button type="button" data-set="corner" data-v="${c}" class="${O.corner === c ? 'on' : ''}" aria-label="${at(c)}" title="${at(c)}"><i class="${D.cornerSides(T2, c).v} ${D.cornerSides(T2, c).h}">0</i></button>`).join('')}</div>
      <h4>Más</h4><label class="tr-tg"><input type="checkbox" data-opt="extra" ${O.extra ? 'checked' : ''}> <span class="u-lab"${tip('Centro de gravedad, dónde va cada pieza…')}>Marcas opcionales</span></label><button type="button" data-t="save">${ic('bajar', 's')}<span>Descargar hoja de medidas</span></button><button type="button" data-t="setup">Cambiar de plancha</button><div class="tr-leg">${['cut', 'score', 'strip', 'bevel', 'pencil', 'edge'].map((k) => `<div>${D.sample(k, tone(), 58, 20)}<span><b class="u-lab" tabindex="0"${tip(D.KINDS[k].h)}>${D.KINDS[k].t}</b></span></div>`).join('')}</div>${wakeBad ? '<small>La pantalla puede apagarse: cámbialo en los ajustes del aparato.</small>' : ''}`;
  }
  function paintPop() {
    const box = $('.tr-pop'); box.hidden = !S.how && !S.cal; if (box.hidden) return;
    if (S.cal) {
      const n = Math.round(clamp(window.innerWidth - 110, 180, 560));
      box.innerHTML = `<div class="tr-card cal"><div class="tr-lh"><b>Ajustar a mi hoja</b><button type="button" data-t="cal" aria-label="Cerrar">${ic('cerrar')}</button></div><p class="tr-p">Apoya una regla o papel milimetrado y mide la línea, de punta a punta.</p><svg class="tr-calb" width="${n + 20}" height="46" viewBox="0 0 ${n + 20} 46" aria-hidden="true"><path d="M10 8V38M${n + 10} 8V38M10 23H${n + 10}" stroke="#ffd84d" stroke-width="2" fill="none"/></svg><label class="tr-calm">Mide <input type="number" inputmode="decimal" data-calmm data-line="${n}" min="10" max="1000" step="0.1" value="${(n / px()).toFixed(1)}"> mm</label><button type="button" class="tr-go" data-t="calok">Usar esta medida</button></div>`;
      return;
    }
    const b = tone(), I = D.inkOf(b), mm = O.corner, pic = (k) => { const w = 200, h = 150, g = []; for (let i = 1; i < 5; i++) g.push(i * 40); const tick = `${g.map((x) => `M${x} 0v11M${x} ${h}v-11`).join('')}${[1, 2, 3].map((j) => `M0 ${h - j * 40}h11M${w} ${h - j * 40}h-11`).join('')}`, vert = g.map((x) => `M${x} 0V${h}`).join(''), hor = [1, 2, 3].map((j) => `M0 ${h - j * 40}H${w}`).join('');
      return `<svg viewBox="-6 -6 212 162"><rect width="${w}" height="${h}" fill="${I.sheet}" stroke="#93a5b8"/><path d="${tick}" stroke="${I.dim}" stroke-width="4"/>${k > 0 ? `<path d="${k > 1 ? vert + hor : vert}" stroke="${I.ink}" stroke-width="1.6" opacity=".7"/>` : ''}${k === 0 ? D.txt(20, h - 24, '10', 15, I.dim) + D.txt(60, h - 24, '10', 15, I.dim) : ''}${k > 1 ? ['A', 'B', 'C', 'D', 'E'].map((c, i) => [1, 2, 3].map((j) => D.txt(i * 40 + 20, h - j * 40 + 21, c + j, 12, I.ink)).join('')).join('') : ''}<circle cx="0" cy="${h}" r="6" fill="#00734a"/></svg>`; };
    box.innerHTML = `<div class="tr-card"><div class="tr-lh"><b>Cuadrícula en la plancha</b><button type="button" data-t="how" aria-label="Cerrar">${ic('cerrar')}</button></div><p class="tr-p"><b>Opcional.</b> Las medidas valen igual sin ella.</p><ol class="tr-how"><li>${pic(0)}<span><b>1.</b> Desde la esquina del 0, una marca cada <b>10 cm</b> en los cuatro bordes.</span></li><li>${pic(1)}<span><b>2.</b> Une las de arriba con las de abajo, sin apretar.</span></li><li>${pic(2)}<span><b>3.</b> Une las de los lados y pon letras y números.</span></li></ol><p class="tr-note">${b === 'black' ? 'Con lápiz blanco.' : 'Con lápiz blando: luego se borra.'}</p><button type="button" class="tr-go" data-t="how">Cerrar</button></div>`;
  }

  // ------------------------------------------------------------------ pintar
  function paint() { if (!S.open) return; ui.classList.toggle('work', S.view === 'work'); ui.classList.toggle('mesa', S.view === 'work' && O.mesa); ui.classList.toggle('all', S.view === 'work' && O.all); if (S.view === 'work' && W) paintWork(); else { const box = $('.tr-setup'), y = box.scrollTop, f = document.activeElement, key = f && ui.contains(f) ? ['cust', 'thx'].map((k) => (k in f.dataset ? `[data-${k}${f.dataset[k] ? `="${f.dataset[k]}"` : ''}]` : '')).join('') : ''; const H2 = setupHtml(); if (!box.querySelector('.tr-in')) { box.innerHTML = '<div class="tr-in"><div class="tr-q"></div><div class="tr-r"></div></div>'; setupWas = []; }
    // sólo se cambia el lado que cambia: si al llegar las medidas se rehiciera todo, el botón que se está tocando desaparecería bajo el dedo
    ['.tr-q', '.tr-r'].forEach((q, i) => { if (setupWas[i] !== H2[i]) { box.querySelector(q).innerHTML = H2[i]; setupWas[i] = H2[i]; } }); box.scrollTop = y; if (key) { const e = box.querySelector(key); if (e) e.focus(); } $('.tr-h').textContent = 'Trazar en la plancha'; $('.tr-tabs').innerHTML = ''; paintList(); S.menu = false; paintMenu(); } paintPop(); }
  function paintWork() {
    if (S.view !== 'work' || !W) { paint(); return; }
    $('.tr-h').textContent = 'Plancha'; $('.tr-tabs').innerHTML = W.sheets.map((s, i) => `<button type="button" data-t="sheet" data-n="${i + 1}" class="${i === S.si ? 'on' : ''} ${sheetDone(i) ? 'ok' : ''}" aria-label="Plancha ${i + 1}${sheetDone(i) ? ', terminada' : ''}">${sheetDone(i) ? ic('listo', 's') : ''}${i + 1}</button>`).join('');
    $('.tr-count').innerHTML = `${ic('piezas', 's')}<b>${nDone()} de ${W.items.length}</b><span> piezas</span>`; $('[data-t="mesa"]').classList.toggle('on', O.mesa); ui.classList.toggle('all', O.all); $('.tr-top [data-t="all"]').classList.toggle('on', O.all); $('.tr-top [data-t="all"]').setAttribute('aria-pressed', O.all); $('[data-t="menu"]').classList.toggle('on', S.menu);
    const m = micro(); if (m && m.kind === 'rows') S.cur = clamp(S.cur, 0, m.rows.length - 1);
    draw(); say(); paintList(); paintMenu(); paintPop();
    const tab = $('.tr-tabs .on'); if (tab) tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }

  // ------------------------------------------------------------------ botones y teclas
  function onClick(e) {
    const b = e.target.closest('button,[data-row],[data-apt]'); if (!b) { if (S.cal && e.target.classList.contains('tr-pop')) { S.cal = false; paintPop(); } if (S.menu && !e.target.closest('.tr-menu')) { S.menu = false; paintMenu(); } if (S.how && e.target.classList.contains('tr-pop')) { S.how = false; paintPop(); } return; }
    const a = b.dataset, t = a.t;
    if (a.row != null) { S.cur = +a.row; paintWork(); return; }
    if (a.apt) { S.pt = a.apt === S.pt ? null : a.apt; paintWork(); return; }
    if (a.z) { if (!e.detail) setPct(Math.round((pct() + a.z * 0.1) * 10) / 10); return; }       // (con el ratón o el dedo ya lo hizo holds)
    if (a.item) { if (O.all) setAll(false); gotoItem(a.item); return; }
    if (a.size != null) { if (a.size === 'x') O.custom = true; else { O.custom = false; O.sheet = SIZES[+a.size].slice(0, 2); } change(); return; }
    if (a.board) { O.board = a.board; change(); return; }
    if (a.th) { O.thickness = +a.th; change(); return; }
    if (a.round) { O.round = a.round; change(); return; }
    if (a.set) { set(a.set, a.set === 'grid' ? +a.v : a.v); return; }
    if (t === 'close') close(); else if (t === 'ok') next(true); else if (t === 'next') next(false); else if (t === 'prev') prev();
    else if (t === 'sheet') gotoSheet(+a.n); else if (t === 'list') { S.list = !S.list; S.menu = false; paintWork(); } else if (t === 'menu') { S.menu = !S.menu; S.list = false; if (S.view === 'work') paintWork(); else paintMenu(); }
    else if (t === 'mesa') mesa(!O.mesa); else if (t === 'rot') set('rot', (O.rot + 1) % 4); else if (t === 'zin') zoomBy(1.5); else if (t === 'zout') zoomBy(1 / 1.5); else if (t === 'all') setAll(!O.all); else if (t === 'real') real(); else if (t === 'lock') { S.lock = !S.lock; if (S.lock && T && !S.zoom) S.zoom = { s: T.s, ox: T.ox, oy: T.oy, hold: true }; draw(); } else if (t === 'cal') { S.cal = !S.cal; S.menu = false; paintMenu(); paintPop(); } else if (t === 'calok') { const i = $('[data-calmm]'); if (!calibrate(parseFloat(String(i.value).replace(',', '.')), +i.dataset.line)) i.focus(); }
    else if (t === 'fit') { O.whole = S.zoom || O.all ? O.whole : !O.whole; S.lock = false; S.zoom = null; saveO(); draw(); }
    else if (t === 'start') start(); else if (t === 'reset') { done.clear(); S.si = S.mi = 0; saveDone(); paint(); } else if (t === 'retry') load(true); else if (t === 'setup') { S.view = 'setup'; S.menu = false; S.list = false; awake(false); paint(); }
    else if (t === 'how') { S.how = !S.how; S.menu = false; paintMenu(); paintPop(); } else if (t === 'save') saveSheet(); else if (t === 'fold') toFold(a.piece);
  }
  function onChange(e) {
    const a = e.target.dataset, v = parseFloat(String(e.target.value).replace(',', '.'));
    if (a.t === 'chk') { const m = micro(); if (e.target.checked) done.add(m.key); else done.delete(m.key); saveDone(); paintWork(); return; }
    if ('zoom' in a) { if (v > 0) setPct(v); e.target.value = pct().toFixed(1); return; }
    if ('calmm' in a) return;
    if (a.opt) { O[a.opt] = e.target.checked; saveO(); if (a.opt === 'extra') { const k = micro().key, at = S.si; W = prepare(W.data, O.extra); S.mi = Math.max(0, W.sheets[at].micro.findIndex((m) => m.key === k)); paintWork(); } else draw(); return; }
    if (a.cust != null && v > 0) { O.sheet[+a.cust] = Math.round(clamp(v, 15, 300) * 10); O.custom = true; change(); }
    if ('thx' in a && v > 0) { O.thickness = Math.round(clamp(v, 2, 12) * 10) / 10; change(); }
  }
  function change() { saveO(); paint(); load(false); }
  function set(k, v) {
    if (k === 'corner' && v !== O.corner && started()) H.toast('En una misma plancha, mide siempre desde la misma esquina.', '', 6000);
    O[k] = v; saveO(); if (k === 'rot') { S.zoom = null; S.lock = false; } if (S.view === 'work') paintWork(); else paint();
  }
  function onKey(e) {
    if (!S.open || ui.hidden) return;
    const t = e.target, typing = t && t.tagName === 'INPUT' && t.type === 'number'; e.stopImmediatePropagation();
    if (e.key === 'Escape') { e.preventDefault(); if (S.how || S.cal) { S.how = S.cal = false; paintPop(); } else if (S.menu || S.list) { S.menu = S.list = false; paintWork(); } else if (S.view === 'work' && O.mesa) mesa(false); else close(); return; }
    if (e.key === 'Tab') { const F = [...ui.querySelectorAll('button:not(:disabled),input,summary')].filter((x) => x.offsetParent), a = F[0], z = F[F.length - 1]; if (e.shiftKey && (document.activeElement === a || document.activeElement === ui)) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); } return; }
    if (typing || S.view !== 'work' || e.ctrlKey || e.metaKey || e.altKey || S.how || S.cal) return;
    if (O.all) {                                                     // flechas: mover el dibujo un píxel (con Mayús, diez); + y −: una décima
      const m = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key], k = e.shiftKey ? 10 : 1;
      if (m) { e.preventDefault(); if (T && !S.lock) { S.zoom = { s: T.s, ox: T.ox + m[0] * k, oy: T.oy + m[1] * k, hold: true }; draw(); } } else if (e.key === '+' || e.key === '-') { e.preventDefault(); setPct(Math.round((pct() + (e.key === '+' ? 0.1 : -0.1)) * 10) / 10); }
      return;
    }
    if (e.key === 'ArrowRight' || e.key === 'PageDown') { e.preventDefault(); if (!S.fin) next(false); } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); prev(); }
    else if ((e.key === 'Enter' || e.key === ' ') && !(t && t.closest && t.closest('button,label,input,summary'))) { e.preventDefault(); if (!S.fin) next(true); }
  }

  // ------------------------------------------------------------------ pantalla encendida y modo mesa
  async function awake(on) {
    if (!on) { if (wake) { try { await wake.release(); } catch { /* ya soltada */ } wake = null; } return; }
    if (wake && !wake.released) return;
    try { if (!navigator.wakeLock) throw new Error('sin Wake Lock'); wake = await navigator.wakeLock.request('screen'); wakeBad = false; } catch { wake = null; wakeBad = document.visibilityState === 'visible'; }
  }
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && S.open && S.view === 'work') awake(true); });
  function mesa(on) {
    O.mesa = on; saveO(); S.zoom = null; S.lock = false; paint();
    try { if (on && !document.fullscreenElement && ui.requestFullscreen) ui.requestFullscreen().catch(() => {}); else if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => {}); } catch { /* sin pantalla completa */ }
  }
  document.addEventListener('fullscreenchange', () => { if (S.open && O.mesa && !document.fullscreenElement && !ui.hidden) { O.mesa = false; saveO(); paint(); } });
  addEventListener('keydown', onKey, true);

  // ------------------------------------------------------------------ «Ver cómo se dobla y dónde va»: se aparta y vuelve al cerrar el taller de doblado
  async function toFold(piece) {
    if (!H.fold) return; if (document.fullscreenElement) { try { await document.exitFullscreen(); } catch { /* */ } }
    ui.hidden = true;
    if (!back) { back = el('button', 'tr-back', `${ic('regla')}<span>Volver a trazar</span>`); back.type = 'button'; back.onclick = () => { try { H.fold.close(); } catch { /* */ } fromFold(); }; document.body.append(back); }
    back.hidden = false; clearInterval(foldT);
    try {
      const ok = await H.fold.open(); if (ok === false) throw new Error('no se pudo abrir');
      const d = H.fold.data(), p = piece && d && d.parts.find((q) => q.id === piece); if (p && p.copies && p.copies[0]) H.fold.solo(p.copies[0].id);
    } catch (err) { H.toast(`No se pudo abrir el doblado: ${err.message || err}`, 'err'); fromFold(); return; }
    foldT = setInterval(() => { if (!H.fold.state().open) fromFold(); }, 300);
  }
  function fromFold() { clearInterval(foldT); if (back) back.hidden = true; if (S.open) { ui.hidden = false; paint(); ui.focus(); } }

  // ------------------------------------------------------------------ hoja de medidas (opcional): una página por plancha, a cualquier tamaño
  function measuresHtml() {
    const d = W.data, name = H.design().name || 'Avión', c = 'bl';
    const page = (sh) => {
      const w = 760, T2 = D.mapper(sh.w, sh.h, { s: (w - 60) / Math.max(sh.w, sh.h * 0.92), ox: 30, oy: 30 }), Hh = T2.H * T2.s + 60, Wd = T2.W * T2.s + 60;
      const svg = `<svg viewBox="0 0 ${Wd} ${Hh}">${D.defs()}<rect x="30" y="30" width="${T2.W * T2.s}" height="${T2.H * T2.s}" fill="#fff" stroke="#888"/>${D.grid(T2, c, { board: 'white', step: 50, names: true })}${[...sh.shapes.values()].map((G) => [...G.els.values()].map((e) => D.drawLine(T2, e.edge ? { ...e, type: 'edge' } : e, 'white', 'on', 0.6)).join('') + D.points(T2, [...G.pm.values()], { board: 'white', center: G.c, size: 9 }) + D.txt(...T2.P(G.it.label ? G.it.label.x : G.c[0], G.it.label ? G.it.label.y : G.c[1]), String(G.it.num), 15, '#0a55cf', { halo: '#fff' })).join('')}${D.rulers(T2, c, { units: 'cm', V: { x: 0, y: 0, w: Wd, h: Hh }, band: 24, board: 'white' })}</svg>`;
      const tab = [...sh.shapes.values()].map((G) => { const it = G.it, tpl = it.how === 'template' && it.anchors, P = it.points.filter((p) => !tpl || it.anchors.includes(p.id)); return `<section><h3>${esc(it.num)}. ${esc(it.name)}</h3>${tpl ? `<p>Se calca de la plantilla${it.flip ? ', del revés' : ''}. Colócala con:</p>` : ''}<table><tr><th></th><th>izquierda</th><th>abajo</th></tr>${P.map((p) => `<tr><td><b>${esc(p.id)}</b></td><td>${L(p.x)}</td><td>${L(p.y)}</td></tr>`).join('')}</table>${tpl ? '' : `<p>${(it.lines || []).filter((l) => l.from && !l.edge).map((l) => `${esc(l.from)}–${esc(l.to)}: ${R(l.len)} <i>${D.KINDS[l.type].s.toLowerCase()}</i>`).join(' · ')}</p>${(it.curves || []).map((q) => (q.kind === 'ordinates' ? `<table><tr><th>avanza</th><th>altura</th></tr>${q.rows.map((r) => `<tr><td>${L(r.d)}</td><td>${L(r.h)}</td></tr>`).join('')}</table>` : `<p>Arco con centro en ${esc(q.center)}, radio ${L(q.r)}</p>`)).join('')}`}</section>`; }).join('');
      return `<article><h2>Plancha ${sh.n} · ${sizeName(sh.w, sh.h)}</h2><p>Mide desde la esquina de abajo a la izquierda. El dibujo no está a escala: valen los números.</p>${svg}<div class="t">${tab}</div></article>`;
    };
    return `<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>${esc(name)}: hoja de medidas</title><style>body{font:14px/1.4 system-ui,sans-serif;margin:16px;color:#14181d;background:#fff}article{break-after:page;max-width:900px;margin:0 auto 40px}svg{width:100%;height:auto;max-height:70vh}.t{columns:240px;column-gap:20px}section{break-inside:avoid;margin:0 0 12px;border-top:2px solid #14181d}h3{margin:4px 0;font-size:14px}table{border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{border:1px solid #bbb;padding:2px 8px;text-align:right}p{margin:4px 0}</style><h1>${esc(name)}</h1><p>${d.count ?? W.sheets.length} planchas de ${sizeName(d.sheet.w, d.sheet.h)}, ${fmt(d.thickness, 1)} mm.</p>${W.sheets.map(page).join('')}</html>`;
  }
  function saveSheet() { const h = window.i18n ? window.i18n.html(measuresHtml()) : measuresHtml(); download(new Blob([h], { type: 'text/html' }), `${slug(H.design().name)}_medidas.html`); H.toast('Hoja de medidas descargada', 'ok'); return h.length; }

  // ------------------------------------------------------------------ abrir y cerrar
  function start() { if (!W || S.loading) return; asked = false; if (H.use && H.use(O.sheet, O.thickness)) S.key = keyOf(); S.view = 'work'; S.fin = false; S.zoom = null; S.lock = false; paint(); awake(true); ui.focus(); }
  async function open(data) {
    if (!H.ready()) return false; if (!ui) build(); if (data) O.sheet = O.sheet || [data.sheet.w, data.sheet.h];
    if (!S.open) { prevFocus = document.activeElement; S.open = true; S.view = 'setup'; S.list = S.menu = S.how = false; follow(); ask(); ui.hidden = false; document.body.classList.add('trace-on'); ui.focus(); }
    if (data) { O.sheet = [data.sheet.w, data.sheet.h]; O.thickness = data.thickness || O.thickness; O.board = data.board || O.board; take(data, keyOf()); return true; }
    paint(); return load(true);
  }
  function close() {
    if (!S.open) return; S.open = false; clearTimeout(debT); clearInterval(foldT); if (ctl) ctl.abort(); ctl = null; S.loading = false; if (back) back.hidden = true; awake(false);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    ui.hidden = true; document.body.classList.remove('trace-on'); if (prevFocus && prevFocus.isConnected) prevFocus.focus();
  }
  const sync = () => { if (S.open && !H.ready()) close(); else if (S.open && !S.loading && S.key && S.key !== keyOf()) load(false); };

  // ------------------------------------------------------------------ ganchos (window.plane.trace)
  const state = () => { const m = W && micro(); return { open: S.open, visible: !!ui && !ui.hidden, view: S.view, loading: S.loading, error: S.error, sheet: S.si + 1, sheets: W ? W.sheets.length : 0, step: S.mi + 1, steps: W ? sheet().micro.length : 0, kind: m ? m.kind : null, phase: m ? m.phase : null, item: m ? m.item : null, piece: m ? m.piece : null, points: m ? m.pts.slice() : [], fin: S.fin, done: W ? nDone() : 0, total: W ? W.items.length : 0, marked: done.size, zoom: T ? T.s / T.fit : 1, all: O.all, point: S.pt, percent: pct(), pxmm: T ? T.s : 0, zero: T ? zero0() : null, lock: S.lock, options: { ...O, sheet: O.sheet && O.sheet.slice() }, wake: !!wake, list: S.list, menu: S.menu }; };
  const need = () => { if (!W) throw new Error('No hay medidas: abre «Trazar en la plancha» primero'); if (S.view !== 'work') start(); };
  return {
    open, close, sync, state, data: () => W && W.data,
    setup: async (o = {}) => { for (const k of ['sheet', 'thickness', 'board', 'round', 'units', 'grid', 'names', 'corner', 'rot', 'extra']) if (o[k] !== undefined) O[k] = o[k]; if (o.sheet || o.thickness) asked = true; saveO(); if (S.open) { paint(); await load(true); } return state(); },
    start: () => { start(); return state(); },
    sheet: (n) => { need(); gotoSheet(n); return state(); },
    piece: (id) => { need(); if (!gotoItem(id)) { const q = W.items.find((x) => x.G.it.piece === id && !itemDone(x)) || W.items.find((x) => x.G.it.piece === id); if (q) gotoItem(q.G.id); } return state(); },
    step: (n) => { need(); go(S.si, n - 1); return state(); },
    done: (id, on = true) => { need(); setDone(id, on); return state(); },
    mesa: (on) => { need(); mesa(!!on); return state(); },
    all: (on = true) => { need(); setAll(!!on); return state(); }, percent: (p) => { need(); setPct(p); return state(); }, real: () => { need(); real(); return state(); },
    measures: () => measuresHtml(),
    /* lo que se le dice a la persona en cada paso (para comprobar los números en las pruebas) */
    script: () => W.sheets.map((s) => s.micro.map((m) => ({ key: m.key, kind: m.kind, phase: m.phase, item: m.item, points: m.pts, els: m.els.map((e) => e.id), title: body(m).t }))),
  };
}
