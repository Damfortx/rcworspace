// Taller de aviones RC — paneles del anexo 3 (lado página): lista de mandos del ala (agregar / quitar / tipo / inicio / fin /
// bisagra / holgura / servo) con un dibujo en planta, selector del tipo de refuerzo con mini dibujos (Macizo, Piel + costillas,
// Esqueleto, Geodésico), leyenda de colores de los mandos y la API window.plane.ctrl (con deshacer) para el menú de clic derecho.
// Los campos numéricos usan las rutas wing.controls.N.* y los eventos genéricos de plane.js; aquí sólo los botones propios.
import { esc, fmt, numField, chkField, segField } from './ui.js?v=1';
import { surf, chordAt, xleAt, ctrlList, cutsOf, isFW } from './geom.js?v=3';
import {
  CTRL_TYPES, typesFor, ctrlHex, controlsOf, resolveControls, addControl, removeControl, setControlType, setControlProps, controlIssues,
  freeGaps, controlAt, SERVOS, SPOILER_W, STRUCT_MODES, STRUCT_ORDER, modeOf, setStructureMode, setSparKind, retypeControls, ctrlBase, hasList,
} from './controls.js?v=1';
import { servoReport } from './surfprev.js?v=2';
import { HINGES, HINGE_ORDER, XC_MIN, XC_MAX, xcEnServos } from './mandos.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';

// hoja de estilos propia (así index.html sólo cambia de versión)
(function css() {
  if (typeof document === 'undefined' || document.getElementById('ctrlpanel-css')) return;
  const l = document.createElement('link');
  l.id = 'ctrlpanel-css'; l.rel = 'stylesheet'; l.href = new URL('./ctrlpanel.css?v=2', import.meta.url).href;
  document.head.append(l);
})();

const pc = (v) => `${Math.round(v * 100)} %`;
const openIds = new Set();                 // tarjetas de mando desplegadas (sobreviven al redibujar el paso)
let lastAdded = null;

// ------------------------------------------------------------------ dibujo en planta de la semiala con los mandos
function planSvg(d, getAf) {
  const S = surf(d, 'wing'), L = S.L, ts = [0, ...(S.kink ? [S.kink.t] : []), 1];
  let x0 = Infinity, x1 = -Infinity;
  for (const t of ts) { x0 = Math.min(x0, xleAt(S, t)); x1 = Math.max(x1, xleAt(S, t) + chordAt(S, t)); }
  const W = 300, pad = 8, k = Math.min((W - 2 * pad) / L, 74 / Math.max(1, x1 - x0)), H = Math.round((x1 - x0) * k + 2 * pad + 12);
  const X = (y) => pad + y * k, Y = (x) => pad + 10 + (x - x0) * k, f = (v) => v.toFixed(1);
  const le = ts.map((t) => `${f(X(t * L))},${f(Y(xleAt(S, t)))}`), te = ts.slice().reverse().map((t) => `${f(X(t * L))},${f(Y(xleAt(S, t) + chordAt(S, t)))}`);
  let out = `<polygon class="cpl" points="${le.join(' ')} ${te.join(' ')}"/>`;
  for (const c of cutsOf(d, 'wing')) out += `<line class="ccut" x1="${f(X(c))}" y1="${f(Y(xleAt(S, c / L)) - 3)}" x2="${f(X(c))}" y2="${f(Y(xleAt(S, c / L) + chordAt(S, c / L)) + 3)}"/>`;
  const list = controlsOf(d);
  for (const c of ctrlList(d, 'wing', getAf)) {
    const hX = (y) => xleAt(S, y / L) + (c.hingeAt ? c.hingeAt(y / L) : c.hinge) * chordAt(S, y / L);
    const back = (y) => (c.te ? xleAt(S, y / L) + chordAt(S, y / L) : hX(y) + SPOILER_W * chordAt(S, y / L));
    const ys = [c.sa, ...ts.map((t) => t * L).filter((y) => y > c.sa && y < c.sb), c.sb], col = ctrlHex(c.type);
    const a = ys.map((y) => `${f(X(y))},${f(Y(hX(y)))}`), b = ys.slice().reverse().map((y) => `${f(X(y))},${f(Y(back(y)))}`);
    const n = list.findIndex((q) => q.id === c.id) + 1, ym = (c.sa + c.sb) / 2;
    out += `<polygon class="cc" data-cid="${esc(c.id)}" points="${a.join(' ')} ${b.join(' ')}" style="fill:${col}66;stroke:${col}"><title>${esc(c.label)} ${n}: ${Math.round(c.sa)}–${Math.round(c.sb)} mm del centro</title></polygon>`;
    out += `<text class="cn" x="${f(X(ym))}" y="${f(Y((hX(ym) + back(ym)) / 2) + 3)}">${n}</text>`;
  }
  for (const g of servoReport(d, getAf)) if (g.ok) out += `<rect class="csv" x="${f(X(g.y0))}" y="${f(Y(g.Xf))}" width="${f((g.y1 - g.y0) * k)}" height="${f(Math.max(1, (g.Xb - g.Xf) * k))}"><title>Hueco de servo ${esc(g.label)}</title></rect>`;
  out += `<text class="cl" x="${X(0)}" y="${pad + 4}">centro</text><text class="cl e" x="${X(L)}" y="${pad + 4}">punta</text>`;
  return `<svg class="ctrlplan" viewBox="0 0 ${W} ${H}" aria-label="Mandos vistos desde arriba (semiala derecha)">${out}</svg>`;
}

// frase del hueco de servo (mismas reglas que el servidor: si no cabe, no se hace)
export function servoNote(sv) {
  if (!sv.ok) {
    const why = sv.why === 'cortes' ? 'No cabe entre los cortes: mueve un corte o el servo.'
      : sv.why === 'sitio' ? 'No cabe entre el larguero y la bisagra: usa uno más pequeño o atrasa la bisagra.'
        : `No cabe: hay ${fmt(sv.avail || 0, 1)} mm de hondo. Usa uno más pequeño o muévelo hacia la raíz.`;
    return `<div class="u-av">${ic('aviso')}<div>${why}</div></div>`;
  }
  return sv.fits ? `<div class="help ok">Cabe: ${fmt(sv.depth, 1)} mm de hondo</div>`
    : `<div class="u-av">${ic('aviso')}<div>Sobresale ${fmt(sv.protrude, 1)} mm por abajo: tápalo o usa uno de 5 g.</div></div>`;
}

// ------------------------------------------------------------------ tipo de bisagra y servo a lo largo de la cuerda (también en los timones de la cola)
// live: el mando tal como sale (ctrlList de geom.js), con su varilla o por qué no cabe
export function hingeNote(live) {
  if (!live || !live.rnd) return '';
  if (live.ca && live.hinge_note && live.hinge_kind === 'auto') return `<div class="help">${esc(live.hinge_note)}</div>`;
  if (live.hinge_note && !live.pin) return `<div class="u-av">${ic('aviso')}<div>${esc(live.hinge_note)}</div></div>`;
  if (live.ca) return '';
  const p = live.pin; if (!p) return '';
  return `${live.hinge_note ? `<div class="u-av">${ic('aviso')}<div>${esc(live.hinge_note)}</div></div>` : ''}<div class="help">Varilla de ${fmt(p.d, 1)} × ${fmt(Math.hypot(...p.A.map((v, i) => p.B[i] - v)))} mm, ${p.way === 'cut' ? 'por el corte, antes de pegar' : p.way === 'tip' ? 'por la punta' : 'por la raíz, antes de pegar'}</div>`;
}
export function hingeHtml(p, c, live) {
  const k = c.hinge_kind === 'ca' || c.hinge_kind === 'tape' ? c.hinge_kind : 'auto', v = c.pin_d != null ? (+c.pin_d >= 1 ? +c.pin_d : 0) : c.hinge_kind === 'pin' ? 2 : 0;
  return segField({ p: `${p}.hinge_kind`, l: 'Tipo de bisagra', h: HINGES[k].help + (k === 'ca' ? ' Las ranuras salen hechas en el ala y en el mando.' : ''), opts: HINGE_ORDER.map((q) => [q, HINGES[q].label]) }, k)
    + (k === 'auto' ? segField({ p: `${p}.pin_d`, l: 'Grosor de la varilla', opts: [[0, 'Automática'], [1, '1 mm'], [1.5, '1,5 mm'], [2, '2 mm'], [3, '3 mm']] }, v) : '') + `<div data-hnote="${esc(p)}">${hingeNote(live)}</div>`;
}
const xcNote = (servo, sv, p) => (servo.xc == null ? ''
  : `${sv && sv.ok && sv.moved > 3 ? `<div class="u-av">${ic('aviso')}<div>Queda al ${pc(sv.xc)} por ${sv.stop === 'bisagra' ? 'la' : 'el'} ${sv.stop}.</div></div>` : ''}<div class="btnrow"><button type="button" class="u-b u-t" data-xc-auto="${esc(p)}">${ic('automatico', 's')}Posición automática</button></div>`);
export function servoXcHtml(p, servo, sv) {
  return numField({ p: `${p}.servo.xc`, l: 'Posición en la cuerda', u: '% cuerda', min: XC_MIN * 100, max: XC_MAX * 100, step: 1, pct: true, h: 'Centro del servo, del borde delantero al trasero. En automático, junto a la bisagra. La varilla de mando se recalcula.' }, servo.xc != null ? servo.xc : (sv && sv.xc) || 0.5)
    + `<div data-xcnote="${esc(p)}">${xcNote(servo, sv, p)}</div>`;
}

// ------------------------------------------------------------------ una tarjeta de mando
function cardHtml(d, c, i, info, fw, getAf, sv, list1) {
  // campos: los de la lista (wing.controls.i.*) o, si aún no hay lista, los de siempre (wing.ailerons.* / wing.elevons.*)
  const T = CTRL_TYPES[c.type], base = ctrlBase(d, i), col = ctrlHex(c.type), r = info.res.find((x) => x.id === c.id) || {};
  const raw = (hasList(d) ? d.wing.controls[i] : isFW(d) ? d.wing.elevons : d.wing.ailerons) || {};
  const v = (k, def) => (Number.isFinite(+raw[k]) && raw[k] !== null && raw[k] !== '' ? +raw[k] : def);
  const live = info.live.get(c.id), spoiler = c.type === 'spoiler', open = openIds.has(c.id);
  const range = `${pc(c.start)}–${pc(c.end)}`;
  let state = '';
  if (r.dropped) state = `<span class="cst bad">${r.why === 'overlap' ? 'tapado' : 'muy corto'}</span>`;
  else if (!live) state = '<span class="cst bad">no cabe</span>';
  else if (r.trimmed || live.trimmed) state = `<span class="cst warn">recortado a ${pc(live.sa / info.L)}–${pc(live.sb / info.L)}</span>`;
  else if (live.moved) state = `<span class="cst warn">movido al ${pc(live.hinge)}</span>`;
  const base0 = typesFor(d), types = base0.concat(base0.includes(c.type) || !CTRL_TYPES[c.type] ? [] : [c.type]);
  let body = `<div class="fld ctype"><div class="fl"><label class="u-lab"${tip(T.help)}>Tipo</label></div>
    <div class="seg ctypes" role="group" aria-label="Tipo">${types.map((t) => `<button type="button" data-ctrl-type="${i}" data-t="${t}" class="${t === c.type ? 'on' : ''}" aria-pressed="${t === c.type}"${tip(CTRL_TYPES[t].help)}><i style="background:${ctrlHex(t)}"></i>${esc(CTRL_TYPES[t].label)}</button>`).join('')}</div></div>`;
  body += numField({ p: `${base}.start`, l: 'Empieza en', u: '% semiala', min: 0, max: 95, step: 1, pct: true, h: 'Desde el centro del avión (0 %) hacia la punta (100 %).' }, v('start', c.start));
  body += numField({ p: `${base}.end`, l: 'Termina en', u: '% semiala', min: 5, max: 100, step: 1, pct: true }, v('end', c.end));
  const cst = c.chord_mm != null && c.legacy;                     // cuerda constante: sólo los elevones de siempre (sin lista)
  if (c.legacy && fw && c.type === 'elevon') {
    body += chkField({ p: 'wing.elevons._const', l: 'Cuerda constante', h: 'Mismo ancho de punta a punta: más fácil de hacer y de colocar el servo.' }, cst);
  }
  if (cst) body += numField({ p: 'wing.elevons.chord_mm', l: 'Ancho del elevón', u: 'mm', min: 15, max: 80, step: 1, lo: 5, hi: 300, h: 'Suele ser el 20 % de la cuerda media.' }, c.chord_mm);
  else body += numField({ p: `${base}.hinge`, l: spoiler ? 'Borde delantero' : 'Bisagra', u: '% cuerda', min: spoiler ? 20 : 50, max: spoiler ? 60 : 90, step: 1, pct: true,
    h: spoiler ? `La tapa va del ${pc(c.hinge)} al ${pc(c.hinge + SPOILER_W)} de la cuerda, por arriba (35–60 % es lo normal).` : `Dónde empieza la parte móvil: ${pc(c.hinge)} = se mueve el último ${pc(1 - c.hinge)} de la cuerda.` }, v('hinge', c.hinge));
  body += numField({ p: `${base}.gap`, l: 'Holgura', u: 'mm', min: 0.3, max: 3, step: 0.1, h: 'Hueco para que se mueva libre.' }, v('gap', c.gap));
  if (!spoiler) body += hingeHtml(base, c, live);
  // servo
  body += `<div class="cserv">${chkField({ p: `${base}.servo.on`, l: 'Soporte del servo', h: 'Hueco en la cara de abajo del ala, delante de la bisagra, con un canal de Ø6 para el cable hasta el centro.' }, c.servo.on)}`;
  if (c.servo.on) {
    body += segField({ p: `${base}.servo.size`, l: 'Servo', opts: Object.entries(SERVOS).map(([k, sv2]) => [k, esc(sv2.label)]) }, c.servo.size);
    body += numField({ p: `${base}.servo.at`, l: 'Posición a lo largo', u: '% del mando', min: 0, max: 100, step: 1, pct: true, h: '50 % = en el medio del mando. Más cerca del centro del avión, el cable es más corto.' }, c.servo.at);
    body += servoXcHtml(base, c.servo, sv);
    if (sv) body += servoNote(sv);
  }
  body += '</div>';
  return `<details class="ccard" data-cid="${esc(c.id)}" ${open ? 'open' : ''} style="--cc:${col}">
    <summary><span class="ccsw" style="background:${col}"></span><b>${list1 ? '' : `${i + 1}. `}${esc(T.label)}</b><span class="ccr">${range}${c.servo.on ? ' · servo' : ''}</span>${state}
      <button type="button" class="u-ib" data-ctrl-del="${i}"${tip('En los dos lados', { n: 'Quitar este mando' })}>${ic('cerrar', 's')}</button></summary>
    <div class="ccb">${body}</div></details>`;
}

/* Panel «Superficies de mando» (paso Ala; en el ala volante, paso Mandos) */
export function controlsPanelHtml(d, getAf) {
  const list = controlsOf(d), fw = isFW(d);
  if (lastAdded && list.some((c) => c.id === lastAdded)) { openIds.add(lastAdded); lastAdded = null; }
  if (list.length === 1 && !openIds.size) openIds.add(list[0].id);
  const info = { res: resolveControls(d), live: new Map(ctrlList(d, 'wing', getAf).map((c) => [c.id, c])), L: +d.wing.span / 2 };
  const svs = new Map(servoReport(d, getAf).map((g) => [g.id, g]));
  const cards = list.map((c, i) => cardHtml(d, c, i, info, fw, getAf, svs.get(c.id), list.length === 1)).join('');
  const roomT = freeGaps(d, null, 'aileron').length > 0, roomS = freeGaps(d, null, 'spoiler').length > 0, full = list.length >= 8, room = roomT || roomS;
  const adds = typesFor(d).map((t) => { const ok = !full && (t === 'spoiler' ? roomS : roomT); return `<button type="button" data-ctrl-add="${t}" ${ok ? '' : 'disabled'} class="u-b u-l"${tip(ok ? CTRL_TYPES[t].help : 'Sin tramo libre para este mando')}>${ic('nuevo', 's')}${esc(CTRL_TYPES[t].label)}</button>`; }).join('');
  return `<div class="fld ctrls" data-ctrls>
    ${planSvg(d, getAf)}
    <div class="clist">${cards || `<div class="muted small">${fw ? 'Sin elevones no se puede controlar: añádelos.' : 'Sin alerones: gira con el timón y necesita diedro.'}</div>`}</div>
    <div class="caddl"><span class="u-lab"${tip('Sale en los dos lados. Dos mandos del borde de atrás no caben en el mismo tramo; un spoiler sí puede ir encima.')}>Añadir mando</span></div><div class="btnrow cadd">${adds}</div>
    ${room ? '' : '<div class="help">Sin tramo libre: acorta un mando.</div>'}
  </div>`;
}

// ------------------------------------------------------------------ selector del tipo de refuerzo (con mini dibujos)
function structIcon(m, uid) {
  const top = (x) => 4 + 3 * (x - 3) / 50, bot = (x) => 26 - 4 * (x - 3) / 50, f = (v) => v.toFixed(1);
  const poly = '3,4 53,7 53,22 3,26', spar = `<line class="sspar" x1="3" y1="${f(4 + 0.3 * 22)}" x2="53" y2="${f(7 + 0.3 * 15)}"/>`;
  const ribs = (xs, cls) => xs.map((x) => `<line class="${cls}" x1="${x}" y1="${f(top(x))}" x2="${x}" y2="${f(bot(x))}"/>`).join('');
  if (m === 'solid') return `<polygon class="sfill" points="${poly}"/>`;
  if (m === 'shell') return `<polygon class="sskin" points="${poly}"/>${ribs([13, 23, 33, 43], 'srib')}${spar}`;
  if (m === 'skeleton') return `${ribs([4, 13, 23, 33, 43, 52], 'srib b')}<line class="sedge" x1="3" y1="4" x2="53" y2="7"/><line class="sedge" x1="3" y1="26" x2="53" y2="22"/>${spar}`;
  // geodésico: celosía a ±45° recortada a la planta
  let lat = '';
  for (let x = -24; x < 56; x += 9) lat += `<line class="srib" x1="${x}" y1="26" x2="${x + 22}" y2="4"/><line class="srib" x1="${x}" y1="4" x2="${x + 22}" y2="26"/>`;
  return `<clipPath id="${uid}"><polygon points="${poly}"/></clipPath><polygon class="sskin" points="${poly}"/><g clip-path="url(#${uid})">${lat}</g>${spar}`;
}
export function structIconSvg(m, w = 56, h = 30, uid = `sc_${m}_${Math.random().toString(36).slice(2, 7)}`) {
  return `<svg class="sicon" viewBox="0 0 56 30" width="${w}" height="${h}" aria-hidden="true">${structIcon(m, uid)}</svg>`;
}
export function structureSelectorHtml(d, kind, f = {}) {
  const m = modeOf(d, kind), M = STRUCT_MODES[m];
  return `<div class="fld structfld"><div class="fl"><label class="u-lab"${tip(`${M.help}${f.h ? ` ${f.h}` : ''}`)}>${esc(f.l || 'Estructura')}</label><button type="button" class="u-ib" data-struct-see="${m}"${tip('', { n: 'Interior' })}>${ic('ver')}</button></div>
    <div class="seg structsel ${f.compact ? 'compact' : ''}" data-p="${kind}.structure.mode">${STRUCT_ORDER.map((k) => `<button type="button" data-v="${k}" class="${k === m ? 'on' : ''}" aria-pressed="${k === m}"${tip(STRUCT_MODES[k].help)}>${structIconSvg(k, f.compact ? 40 : 52, f.compact ? 22 : 28, `sc_${kind}_${k}`)}<span>${esc(STRUCT_MODES[k].label)}</span></button>`).join('')}</div></div>`;
}

// ------------------------------------------------------------------ leyenda de colores (modo «por grupos»)
export function ctrlLegendHtml(d) {
  const types = [...new Set(controlsOf(d).map((c) => c.type))].filter((t) => t !== 'elevator');
  const tail = !isFW(d) && ((d.htail && d.htail.on && d.htail.elevator && d.htail.elevator.on) || (d.vtail && d.vtail.on && d.vtail.rudder && d.vtail.rudder.on));
  const items = types.map((t) => `<span><i style="background:${ctrlHex(t)}"></i>${esc(CTRL_TYPES[t].plural)}</span>`);
  if (tail) items.push('<span><i style="background:#f29a3b"></i>Timones</span>');
  return items.join('');
}

// ------------------------------------------------------------------ eventos propios (delegados; una sola vez)
/* api = {design(), getAf(id), commit(), update(), rerender(), status(msg), viewMode(name)} */
export function bindControls(root, api) {
  const done = (r, keepOpen) => {
    if (!r || r.ok === false) { if (r && r.msg) api.status(r.msg, 'err'); return; }
    if (keepOpen) openIds.add(keepOpen);
    api.commit(); api.update(); api.rerender(); if (r.msg) api.status(r.msg);
  };
  root.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('button');
    if (!b || b.disabled || !root.contains(b)) return;
    const d = api.design();
    if (b.dataset.ctrlAdd) { const r = addControl(d, b.dataset.ctrlAdd); if (r.ok) { lastAdded = r.id; openIds.clear(); } done(r); }
    else if (b.dataset.ctrlDel != null) { e.preventDefault(); e.stopPropagation(); const c = controlsOf(d)[+b.dataset.ctrlDel]; done(removeControl(d, c ? c.id : -1)); }
    else if (b.dataset.ctrlType != null) { const c = controlsOf(d)[+b.dataset.ctrlType]; if (c && c.type !== b.dataset.t) done(setControlType(d, c.id, b.dataset.t), c.id); }
    else if (b.dataset.xcAuto) { const s = b.dataset.xcAuto.split('.').reduce((o, k) => (o || {})[k], d); if (s && s.servo) { delete s.servo.xc; xcEnServos(d, b.dataset.xcAuto); } done({ ok: true, msg: 'Servo en su posición automática' }); }
    else if (b.dataset.structSee != null) { const m = b.dataset.structSee; if (api.viewMode) api.viewMode(m === 'solid' ? 'xray' : 'struct'); }
  });
  root.addEventListener('change', (e) => {
    const t = e.target;
    if (!t.matches || !t.matches('[data-ctrl-const]')) return;
    const d = api.design(), c = controlsOf(d)[+t.dataset.ctrlConst];
    if (!c) return;
    const w = d.wing, mean = (+w.root_chord + +w.tip_chord) / 2;
    done(setControlProps(d, c.id, { chord_mm: t.checked ? Math.round(0.21 * mean) : null }), c.id);
  });
  root.addEventListener('toggle', (e) => {
    const det = e.target;
    if (det.matches && det.matches('details.ccard[data-cid]')) { if (det.open) openIds.add(det.dataset.cid); else openIds.delete(det.dataset.cid); }
  }, true);
  // clic en un mando del dibujo en planta: abre su tarjeta
  root.addEventListener('click', (e) => {
    const p = e.target.closest && e.target.closest('svg.ctrlplan [data-cid]');
    if (!p) return;
    const det = root.querySelector(`details.ccard[data-cid="${CSS.escape(p.dataset.cid)}"]`);
    if (det) { det.open = true; det.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
  });
}
// partes del panel que cambian al mover un número (sin redibujar los campos): el dibujo en planta y el resumen de cada tarjeta
export function refreshCtrls(root, d, getAf) {
  if (root) for (const e of root.querySelectorAll('[data-hnote],[data-xcnote]')) {
    const p = e.dataset.hnote || e.dataset.xcnote, kind = p.split('.')[0], src = p.split('.').reduce((o, k) => (o || {})[k], d) || {}, all = ctrlList(d, kind, getAf);
    const c = kind === 'wing' && hasList(d) ? all.find((q) => q.id === src.id) : all.find((q) => q.te);
    const h = e.dataset.hnote ? hingeNote(c) : xcNote(src.servo || {}, c && servoReport(d, getAf, kind).find((q) => q.id === c.id), p); if (h !== e._h) { e._h = h; e.innerHTML = h; }      // (sin cambios no se toca: si no, el botón desaparecía a mitad del clic)
  }
  const box = root && root.querySelector('[data-ctrls]');
  if (!box) return;
  const svg = box.querySelector('svg.ctrlplan');
  if (svg) svg.outerHTML = planSvg(d, getAf);
  const list = controlsOf(d);
  box.querySelectorAll('details.ccard[data-cid]').forEach((det) => {
    const c = list.find((x) => x.id === det.dataset.cid), r = det.querySelector('.ccr');
    if (c && r) r.textContent = `${pc(c.start)}–${pc(c.end)}${c.servo.on ? ' · servo' : ''}`;
  });
}

// ------------------------------------------------------------------ API para window.plane (todo con deshacer: commit() después)
/* hooks = {design(), commit(), update(), rerender(), status(msg, kind)} → {list, add, remove, type, props, structure, sparKind, issues, free, at} */
export function ctrlApi(hooks) {
  const run = (fn) => {
    const r = fn(hooks.design());
    if (r && r.ok === false) { if (hooks.status) hooks.status(r.msg, 'err'); return r; }
    hooks.commit(); hooks.update(); hooks.rerender();
    if (r && r.msg && hooks.status) hooks.status(r.msg);
    return r;
  };
  return {
    list: () => JSON.parse(JSON.stringify(controlsOf(hooks.design()))),
    add: (type, start = null, end = null, props = null) => run((d) => { const r = addControl(d, type, start, end, props); if (r.ok) { lastAdded = r.id; openIds.clear(); } return r; }),
    remove: (id) => run((d) => removeControl(d, id)),
    type: (id, type) => run((d) => setControlType(d, id, type)),
    props: (id, props) => run((d) => setControlProps(d, id, props)),
    structure: (surface, mode) => run((d) => setStructureMode(d, surface, mode)),
    sparKind: (surface, i, kind) => run((d) => setSparKind(d, surface, i, kind)),
    retype: () => run((d) => { retypeControls(d); return { ok: true, msg: '' }; }),
    issues: () => controlIssues(hooks.design()),
    free: () => freeGaps(hooks.design()),
    at: (u) => controlAt(hooks.design(), +u),
  };
}
