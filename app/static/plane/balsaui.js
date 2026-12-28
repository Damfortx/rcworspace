// Taller de aviones RC — BALSA en la página (docs/avion/specs/balsa_spec.md §10): tercera forma de hacer el avión, para cortadora láser o cúter.
// Aquí: si el avión sale o no y por qué, las opciones de corte, la prueba, las planchas, las descargas y la estructura en 3D. Las piezas las calcula mech3d/balsa*.py.
// Usa el mismo 3D (foam3d.js) y el mismo visor de planchas (plans.js) que foamboard: foamui.js los presta con guest().
// Se engancha a plane.js con createBalsa(view, C) → {steps(base), onStep(S), update(), massItems(), api}. Simple (simple.js) sólo coloca los trozos de html.*
// Los botones llevan data-bal="acción" y los campos data-balf="campo": valen igual en Simple, en Avanzado y en las ventanas.
// Faltan pruebas de corte: el aviso «Beta» no se quita.
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { $, $$, esc, fmt, toast, status, download, slug, errText, lsGet, lsSet } from './ui.js?v=1';
import { surf, chordAt, xleAt, tipLen, tipOf, shapeOf, tailType, isOn, isFW, dihKinks, fuseDims, sectionPoint, effective, D2R, stats as planeStats } from './geom.js?v=3';
import { methodOf } from './foamgeo.js?v=4';
import { summaryText } from './plans.js?v=6';
import { datum } from './flight.js?v=1';
import { catalog } from './catalog.js?v=1';
import { isBi, biShape, biWide } from './balsabi.js?v=1';
import { planOf, traits, highLow } from './balsafam.js?v=1';
import { variant } from './sizing.js?v=3';

const LS_MAT = 'mech3d.plane.balsamat';
const US = /^en-(US|CA)|^es-(US|CO|MX)/i.test(navigator.language || '');       // (la misma lista que simple.js: madera en pulgadas y hoja Carta)
export const isBalsa = (d) => methodOf(d) === 'balsa';

// lo que comparten la página y mech3d/balsa*.py. Se lee antes de arrancar; si no llega, el botón de balsa se esconde y lo demás sigue igual
let DATA = null;
try { const r = await fetch(new URL('./data/balsa.json', import.meta.url)); if (r.ok) DATA = await r.json(); } catch { /* sin balsa */ }
// maneras de construir de cada encargo (balsafam.js); si una tabla no llega, lo que ya salía sigue saliendo
if (DATA) for (const j of await Promise.all(['alas', 'cuerpos', 'colas'].map((n) => fetch(new URL(`./data/balsa_${n}.json`, import.meta.url)).then((r) => (r.ok ? r.json() : null)).catch(() => null)))) if (j) { DATA.familias.push(...j.familias); Object.assign(DATA.msgs, j.msgs); DATA.size_codes.push(...j.size_codes); }
if (!DATA) document.documentElement.classList.add('no-balsa');

// ------------------------------------------------------------------ ¿sale este avión? (las mismas reglas de forma que balsa.py; la fuerza del larguero la dice el cálculo)
/* → {ok, why: [{code, msg, fix?}]}. Mismos códigos y orden que balsa._shape(); luego, el tamaño. */
export function shapeSupport(d, getAf, R = DATA.rules, M = DATA.msgs, F = DATA.familias) {
  const s = shape0(d, getAf, R, M), b0 = +d.wing.span;
  const near = () => !!planOf(d, getAf, R, F, true).ids;                 // ¿hay alguna manera que admita esas envergaduras?
  if (!s.ok && s.why[0].code === 'span' && near()) return { ok: true, why: [] };      // fuera de las medidas de siempre: con otra de las familias, si alguna llega
  if (s.ok && isBi(d) && highLow(traits(d, getAf, R))) return { ok: false, why: [{ code: 'bajo', msg: M.bajo }] };
  const far = isBi(d) ? s.why.filter((w) => w.code === 'stack' || w.code === 'tilt') : []; if (far.length) return { ok: false, why: far };      // las cuentas de la cabaña no valen para eso, se haga como se haga
  if (s.ok || s.why[0].code === 'span' || !F.some((f) => !f.clasica && f.on !== false)) return s;      // lo de siempre, como siempre; lo demás, por familias (balsafam.js)
  const p = planOf(d, getAf, R, F); if (p.why) return { ok: false, why: p.why.map((c) => ({ code: c, msg: M[c] })) };
  const q = p.wing.span || [0, 1e9];
  return near() ? { ok: true, why: [] } : { ok: false, why: [{ code: 'span', msg: b0 < q[0] ? M.small : M.big }] };
}
function shape0(d, getAf, R, M) {
  const why = [], no = (c) => why.push({ code: c, msg: M[c] });
  if (R.no_types.includes(d.type) || isFW(d)) { no('family'); return { ok: false, why }; }
  const two = isBi(d); if (!two && (isOn(d, 'wing2') || isOn(d, 'wing3'))) no('wings');
  const w = d.wing, S = surf(d, 'wing'), E = effective(d), shape = shapeOf(w);
  if (!R.shapes.includes(shape)) no('shape');
  if (dihKinks(d, 'wing').length) no('breaks');
  const dih = +w.dihedral || 0; if (dih < R.dihedral[0] || dih > R.dihedral[1]) no('dihedral');
  // línea del larguero: recta, del 30 % de la raíz al 30 % de la última costilla
  const cos = Math.cos(dih * D2R), Le = S.L - (tipOf(w) === 'round' ? tipLen(w, S.L) : 0), at = (y, f) => xleAt(S, y / S.L) + f * chordAt(S, y / S.L), a = at(0, R.spar_at), b = at(Le, R.spar_at);
  if (Math.abs(Math.atan2(b - a, Le / cos)) / D2R >= R.sweep_max) no('sweep');
  else if (!why.some((q) => q.code === 'shape')) for (let k = 0; k <= 24; k++) { const y = Le * k / 24, f = (a + (b - a) * k / 24 - xleAt(S, y / S.L)) / chordAt(S, y / S.L); if (f < R.spar_band[0] - 1e-6 || f > R.spar_band[1] + 1e-6) { no('shape'); break; } }
  if (!R.tails.includes(tailType(d)) || !(d.htail && d.htail.on) || !(d.vtail && d.vtail.on)) no('tail');
  if (!R.engines.includes((E.engines && E.engines.layout) || 'nose')) no('engine');
  const f = d.fuselage || {}, booms = (E.booms || E.fuselage && E.fuselage.booms || f.booms) || {};
  if (!f.on || R.bodies_no.includes(f.kind) || booms.on) no('body');
  else {
    const L = [], U = [], T = [], B = [];
    for (let k = 0; k < 15; k++) {
      const u = 0.05 + 0.9 * k / 14, q = fuseDims(d, S.x + u * S.cr);
      U.push(sectionPoint(d, 'wing', 1e-6, u, 'up', getAf)[2]); L.push(sectionPoint(d, 'wing', 1e-6, u, 'lo', getAf)[2]); T.push(q.zc + q.b); B.push(q.zc - q.b);
    }
    const top = Math.max(...T), bot = Math.min(...B);
    if (Math.min(top - Math.max(...U), Math.min(...L) - bot) / Math.max(top - bot, 1e-6) > R.gap_max) no('height');
  }
  if (f.twin && f.twin.on) { why.length = 0; no('twin'); }      // (con decir eso basta)
  const gear = (E.gear && E.gear.kind) || 'none';
  if (R.gears_no.includes(gear)) no('gear');
  if (two && f.on) for (const c of biShape(d, getAf, R)) if (!why.some((q) => q.code === c)) no(c);
  if (why.length === 1 && why[0].code === 'gear' && gear === 'floats') why[0].fix = { gear: 'none' };
  const wide = two ? biWide(d) : 0;
  if (!why.length && (+w.span < R.span[0] || +w.span > R.span[1] || wide)) why.push({ code: 'span', msg: +w.span < R.span[0] || +w.span <= R.span[1] && wide < 0 ? M.small : M.big });
  return { ok: !why.length, why };
}

// ------------------------------------------------------------------ medidas y nombres
const G = () => DATA.sizes;
const inch = (b) => b.units === 'in';
const same = (a, b) => Math.abs(a - b) < 0.05;
/* grosor nominal (el del plano) → «plancha de N mm», que es la clave de real y coupon también en pulgadas */
const sizeOf = (t, units) => { const L = units === 'in' ? G().in : G().mm, i = L.findIndex((v) => same(v, t)); return i >= 0 ? G().mm[i] : G().mm.find((v) => same(v, t)) ?? t; };
const inName = (size) => { const i = G().mm.indexOf(+size); return i < 0 ? '' : `${G().in_names[i]}″`; };
const thick = (size, units) => (units === 'in' && inName(size) ? inName(size) : `${fmt(size, 1)} mm`);
const matName = (mat, size, units) => `${(DATA.mats[mat] || {}).name || mat} de ${thick(size, units)}`;
const keyOfMat = (mat, size) => `${mat}${size}`;
const num = (v) => { const n = parseFloat(String(v ?? '').replace(',', '.')); return Number.isFinite(n) ? n : null; };
const BOARDS = { mm: [[1000, 100, '100 × 10 cm'], [1000, 80, '100 × 8 cm'], [915, 100, '91,5 × 10 cm'], [915, 75, '91,5 × 7,5 cm']], in: [[915, 100, '36 × 4 in'], [915, 75, '36 × 3 in']] };
const PLYS = { mm: [[600, 300, '60 × 30 cm'], [300, 300, '30 × 30 cm'], [900, 300, '90 × 30 cm'], [900, 600, '90 × 60 cm']], in: [[600, 300, '24 × 12 in'], [300, 300, '12 × 12 in'], [600, 600, '24 × 24 in']] };
const PAGES = [['A4', 'A4'], ['Letter', 'Carta'], ['Full', 'Completo']];
const opt = (L, v) => L.map(([k, t]) => `<option value="${esc(k)}" ${String(k) === String(v) ? 'selected' : ''}>${esc(t)}</option>`).join('');
const pairOpt = (L, v) => { const k = v.map(Math.round).join('x'), O = L.map(([a, b, t]) => [`${a}x${b}`, t]); return opt(O.some((q) => q[0] === k) ? O : [...O, [k, `${fmt(v[0] / 10, 1)} × ${fmt(v[1] / 10, 1)} cm`]], k); };
const dec = (s) => ((window.i18n ? window.i18n.lang() : 'es') === 'en' ? String(s).replace(',', '.') : s);       // (lo que va dentro de un campo no lo traduce i18n.js)
const lab = (t, h) => `<button type="button" class="u-lab"${tip(h)}>${t}</button>`;      // nombre con la ayuda que se pide (tips.js)
const tabla = (n) => `${n} ${n === 1 ? 'tabla' : 'tablas'}`;

export function createBalsa(view, C) {
  const { foam } = C, f3 = foam.foam3d, pv = foam.plansView, P = () => window.plane;
  const off = { steps: (b) => b, onStep() {}, update() {}, massItems: () => null, balance: () => null, api: { balsa: { support: () => ({ ok: false, why: [] }), pick: () => false, params: () => ({}), state: () => ({}), buy: () => [], html: { make: () => '', plan: () => '', battery: () => '' } } } };
  if (!DATA) return off;

  // ------------------------------------------------------------------ parámetros (design.balsa; los rellena y acota balsa.balsa_params)
  const fresh = () => { const D = DATA.defaults, u = US ? D.in : {}; return { cut: D.cut, machine: D.machine, units: u.units || D.units, table: [...(u.table || D.table)], ply: [...D.ply], tabs: false, page: u.page || D.page }; };
  const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v), pair = (v, d) => (Array.isArray(v) && v.length === 2 && v.every((x) => Number.isFinite(+x)) ? v.map(Number) : [...d]);
  function params(d = C.d()) {
    const q = isObj(d.balsa) ? d.balsa : {}, o = { ...fresh(), ...q }, m = DATA.machines.find((x) => x.id === o.machine) || DATA.machines[0];
    o.cut = o.cut === 'knife' ? 'knife' : 'laser'; o.machine = m.id; o.units = o.units === 'in' ? 'in' : 'mm'; o.table = pair(o.table, DATA.defaults.table); o.ply = pair(o.ply, DATA.defaults.ply);
    o.bed = pair(m.bed || o.bed, DATA.defaults.bed); o.coupon = isObj(o.coupon) ? o.coupon : {}; o.real = isObj(o.real) ? o.real : {}; o.kerf0 = m.kerf; if (!PAGES.some((x) => x[0] === o.page)) o.page = 'A4';
    return o;
  }
  function write(fn, quietly) {
    const d = C.d(); if (!isObj(d.balsa)) d.balsa = isObj(lsGet(LS_MAT)) ? lsGet(LS_MAT) : fresh();
    fn(d.balsa); lsSet(LS_MAT, d.balsa); if (quietly) return;
    C.commit(); if (/^balsa-/.test(C.stepId() || '')) C.renderStep(); C.update(); say();
  }
  const say = () => document.dispatchEvent(new Event('m3d:balsa'));             // (simple.js vuelve a pintar su panel)

  // ------------------------------------------------------------------ estado
  let plans = null, plansKey = '', busy = false, lastOk = null, err = '', stopped = false, ctl = null, debT = 0, was = false, want2d = true, t0 = 0, shownFor = '', items = '';
  const known = new Map();                                            // lo que dijo el cálculo de cada avión: {ok, why}
  const T = { mat: '', row: {}, slot: {}, done: false, wood: false, steps: false };        // lo que se está rellenando en el panel
  const clean = (d) => { const { foam: _f, radio: _r, paint: _p, balanceLab: _l, ...r } = d; return r; };      // (nada de esto cambia la madera)
  const keyOf = (d) => { const { name: _n, build: _b, ...r } = clean(d); return JSON.stringify(r); };
  const planeKey = (d) => { const { name: _n, build: _b, balsa: q, ...r } = clean(d); return JSON.stringify([r, (q || {}).units === 'in']); };
  let memo = ['', null];
  function support(d = C.d()) {
    const k = planeKey(d), K = known.get(k); if (K) return K;
    const af = C.getAf(d.wing.airfoil), id = `${k}|${!!(af && af.approx)}|${af && af.xs ? af.xs.length : 0}`;
    if (memo[0] !== id) { let s; try { s = shapeSupport(d, C.getAf); } catch (e) { console.warn('balsa', e); s = { ok: true, why: [] }; } memo = [id, s]; }     // (si aquí falla algo, que lo diga el cálculo)
    return memo[1];
  }
  const current = () => !!plans && plansKey === keyOf(C.d());
  const good = () => !!plans && !!plans.support.ok && plans.sheets.length > 0;
  const hasPlane = () => good() && shownFor === planeKey(C.d());        // la estructura que hay hecha es la de ESTE avión (aunque se estén rehaciendo las planchas)

  // ------------------------------------------------------------------ calcular
  async function post(d, signal) {
    const r = await fetch('/api/plane/balsa', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(clean(d)), signal });
    if (!r.ok) throw new Error(await errText(r));
    const j = await r.json(); if (!j || !j.support || !Array.isArray(j.sheets)) throw new Error('respuesta inesperada del servidor'); return window.tengo ? window.tengo.pesa(j, d) : j;
  }
  function refresh(now) {
    const d = C.d(), k = keyOf(d), s = support(d);
    if (plansKey === k && lastOk === s.ok && !now) return;
    clearTimeout(debT);
    if (ctl) { ctl.abort(); ctl = null; }
    err = ''; stopped = false; busy = false; plansKey = k; lastOk = s.ok;
    if (!s.ok && !(s.why.length === 1 && s.why[0].code === 'span' && !known.has(planeKey(d)))) { plans = null; items = ''; publish(); say(); return; }    // no sale: ni se pide (el tamaño sí, para saber cuál vale)
    if (plans && shownFor !== planeKey(d)) plans = null;                // otro avión: lo de antes ya no vale
    busy = true; t0 = performance.now(); publish(); say();
    debT = setTimeout(() => run(d, k), now ? 0 : 500);
  }
  async function run(d, k) {
    const my = ctl = new AbortController(), pk = planeKey(d);
    try {
      const j = await post(d, my.signal); if (ctl !== my) return;
      known.set(pk, { ok: !!j.support.ok, why: j.support.why || [] }); if (known.size > 60) known.delete(known.keys().next().value);
      plans = j.support.ok ? j : null; plansKey = k; shownFor = pk;
      for (const s of j.sheets) if (inch(j.balsa)) s.short = `${(DATA.mats[s.mat] || {}).name || ''} ${thick(sizeOf(s.t, 'in'), 'in')}`;       // (la etiqueta del cálculo va en mm: «0,8 mm» no dice nada a quien compra 1/32″)
      if (j.support.ok && !j.sheets.length) { err = 'No salió ninguna pieza.'; plans = null; }
    } catch (e) {
      if (e.name === 'AbortError' || ctl !== my) return;
      err = String(e.message || e);
    }
    ctl = null; busy = false; lastOk = support().ok; publish(); say(); document.dispatchEvent(new Event('m3d:shop'));
  }
  function cancel() { clearTimeout(debT); if (ctl) ctl.abort(); ctl = null; busy = false; stopped = true; publish(); say(); }

  // ------------------------------------------------------------------ en la vista: cartel de espera y estructura
  const wait = document.createElement('div'); wait.id = 'bal-wait'; wait.hidden = true; wait.setAttribute('role', 'status'); view.el.append(wait);
  setInterval(() => { const e = $('#bal-sec'); if (e && busy) e.textContent = Math.round((performance.now() - t0) / 1000); }, 500);
  let waitT = 0;
  function paintWait() {
    const on = isBalsa(C.d()), what = !on ? '' : busy ? 'busy' : err ? 'err' : stopped ? 'stop' : '';
    view.el.classList.toggle('bal-dim', on && !hasPlane() && what !== '');
    if (wait.dataset.w === what + err) return;
    wait.dataset.w = what + err; clearTimeout(waitT); wait.classList.toggle('bad', what === 'err');
    if (!what) { wait.hidden = true; return; }
    wait.innerHTML = what === 'busy' ? '<span class="spin"></span><div><b>Haciendo la estructura…</b><small data-no-i18n translate="no"><span id="bal-sec">0</span> s</small></div><button type="button" data-bal="cancel">Cancelar</button>'
      : `<div><b>${what === 'err' ? ic('aviso', 's in') + ' No se pudo hacer la estructura' : 'Cancelado'}</b>${what === 'err' ? `<small>${esc(err)}</small>` : ''}</div><button type="button" data-bal="again">Reintentar</button>`;
    if (what === 'busy') waitT = setTimeout(() => { wait.hidden = false; }, 250); else wait.hidden = false;     // (lo que sale enseguida no enseña cartel)
  }
  const soft = (p) => p.group === 'b_skin' || p.kind === 'side' && /_L$/.test(p.id);        // chapas y un lateral, translúcidos: lo bonito es la estructura
  let drawn = null;
  // el avión decorado (ruedas, cabina, hélice) no va sobre la estructura: «moving-hull» es la clase con que finish.js lo quita
  const bare = () => { const on = isBalsa(C.d()) && hasPlane() && f3.on; if (on && !view.el.classList.contains('moving-hull')) view.el.classList.add('moving-hull'); else if (!on && bare.on) view.el.classList.remove('moving-hull'); bare.on = on; };
  new MutationObserver(() => { if (bare.on) bare(); }).observe(view.el, { attributes: true, attributeFilter: ['class'] });
  function draw() { place(); bare(); }
  function place() {
    if (!isBalsa(C.d())) return;
    if (!hasPlane()) { if (f3.on) f3.visible(false); return; }
    if (drawn !== plans) {
      const first = !drawn; drawn = plans;
      try { f3.set((plans.model3d || []).map((p) => (soft(p) ? { ...p, soft: true } : p))); f3.interior($('#foam-inside').classList.contains('on')); } catch (e) { console.error(e); status('No se pudo dibujar la estructura: ' + e.message, 'err'); }
      f3.visible(true); if (first) { const b = f3.box(); if (b) view.setView('iso', false, b); }
    } else if (!f3.on) f3.visible(true);
  }
  function publish() {
    if (!isBalsa(C.d())) return;
    draw(); paintWait(); paintBar();
    pv.setData(hasPlane() ? plans : null, { loading: busy, error: err });
    fillPanel();
    const it = JSON.stringify(massItems()); if (it !== items) { items = it; C.weights(); }
    patchStats();
  }
  // lo que pesa la madera y dónde (para el equilibrio): los herrajes los pone ya sizing3.js
  function massItems() {
    if (!isBalsa(C.d()) || !hasPlane()) return null;
    const L = ((plans.summary || {}).mass_items || []).filter((q) => +q.g > 0 && q.kind !== 'equipo' && !/^Herrajes/.test(q.name)); return L.length ? L.map((q) => ({ m: +q.g, x: +q.x, k: q.name })) : null;
  }
  /* el equilibrio que calculó mech3d/balsa_mass.py, con la forma de balance3() (sizing3.js): «Equilibrio» y «Datos de vuelo» dicen lo mismo que Simple.
     Sin esto contaban el avión impreso (batería en la punta del morro) o sumaban dos veces el motor y la batería */
  function balance() {
    if (!isBalsa(C.d()) || !hasPlane()) return null;
    const s = plans.summary, c = s.cg || {}, L = (s.mass_items || []).filter((q) => +q.g > 0), bat = L.find((q) => q.name === 'Batería'), d = C.d(); if (!bat) return null;
    const kit = (n) => (/^Motor/.test(n) ? 'motor' : /^Variador/.test(n) ? 'variador' : /^Servos/.test(n) ? 'servos' : /^Receptor/.test(n) ? 'receptor' : 'madera'), st = planeStats(d), parts = L.filter((q) => q !== bat).map((q) => [+q.g, +q.x, kit(q.name)]);
    const M = L.reduce((a, q) => a + +q.g, 0), cgGot = L.reduce((a, q) => a + q.g * q.x, 0) / M, lead = +c.lead_g || 0, back = /col|tail/i.test(c.lead_at || ''), le = +c.x - +c.from_le, x = +bat.x, lo = (+c.nose_cut || 0) + 50, hi = le + 0.6 * +d.wing.root_chord - 35;
    return { wood: true, servos: s.servos || null, cabe: true, otra: null, desde: +c.battery_from_firewall || 0, frente: c.from === 'frente', leadX: lead > 0.5 ? (L.find((q) => q.name === 'Plomo') || {}).x : x, xb: x, xBest: x, bmin: Math.min(lo, x), bmax: Math.max(hi, x), ballast: back ? 0 : lead, aft: back ? lead : 0, cg: st.cg_x, cgGot, cgMin: st.cg_min, cgMax: st.cg_max, M, E: { batt: { g: +bat.g }, total: L.filter((q) => q.kind === 'equipo').reduce((a, q) => a + +q.g, 0) }, parts, st, ok: lead < 0.5, exact: true };
  }
  const woodG = () => ((plans.summary || {}).mass_items || []).filter((q) => q.kind !== 'equipo').reduce((a, q) => a + +q.g, 0);
  function patchStats() {
    const box = $('#stats'); if (!box || !isBalsa(C.d())) return; const s = hasPlane() ? plans.summary : null;
    for (const st of $$('.dt', box)) {                                                     // (las filas son de flight.js)
      const t = (st.querySelector('.u-lab') || {}).textContent || '';
      if (/^Peso de (las piezas|la madera)/.test(t)) st.outerHTML = datum('b', 'Peso de la madera', s ? `≈ ${fmt(woodG())} g` : '…', '', `Con lámina, pegamento y herrajes. Sin motor, batería ni servos.${s ? ` Listo para volar: ≈ ${fmt(s.mass_total_g)} g.` : ''}`);
      else if (/^(Piezas para imprimir|Planchas para cortar)/.test(t)) st.outerHTML = datum('b', 'Planchas para cortar', s ? s.sheets : '…', '', s ? summaryText(plans) : support().ok ? 'Calculando…' : DATA.msgs.no);
    }
  }

  // ------------------------------------------------------------------ «aún no»: motivo, arreglo de un toque y lo más parecido que sí sale
  const types = () => DATA.types_ok.map((id) => catalog.types.find((t) => t.id === id)).filter(Boolean);
  // por cada motivo, qué partes probar (las de «Cambia lo que quieras»). Con cada una se mira si el avión cambiado sale por su forma: se ofrece la primera que sirve
  const TRY = { twin: ['bodies'], quiebro: ['form', 'engines'], pilon_bajo: ['pos', 'engines'], casco_bajo: ['pos', 'fuselage'], encaje: ['pos', 'tail', 'engines', 'form'], bateria: ['fuselage'], bajo: ['pos', 'layout'], tail: ['tail', 'fuselage'], cola: ['tail', 'layout'], cola_servo: ['tail'], alita: ['layout'], engine: ['engines', 'fuselage'], body: ['fuselage', 'engines'], gear: ['gear'], wings: ['fuselage', 'layout', 'engines'], stack: ['pos', 'layout'], tilt: ['layout'], cabane: ['layout'],
    height: ['pos', 'form', 'layout'], shape: ['form', 'layout'], breaks: ['form'], dihedral: ['form'], sweep: ['form'], mezcla: ['pos', 'tail', 'form', 'engines', 'fuselage'], cuerpo: ['fuselage'], turbina_cola: ['engines'], pilon: ['engines'], gondola: ['engines'] };
  const PART = { bodies: 'Cuerpos', tail: 'Cola', engines: 'Motor', fuselage: 'Cuerpo', gear: 'Tren', layout: 'Alas', pos: 'Altura del ala', form: 'Forma del ala' };
  let near = ['', []];
  function closest(s) {
    const d = C.d(), k = `${planeKey(d)}|${s.why.map((w) => w.code)}`; if (near[0] === k) return near[1]; const out = [], pp = P() && P().parts;
    if (pp && !isFW(d)) for (const part of [...new Set(s.why.flatMap((w) => TRY[w.code] || ['fuselage', 'form', 'engines']))]) {
      const now = pp.current(part), o = pp.options(part).find((q) => { if (q.id === now || q.why) return false; try { const v = variant(d, part, q.id, { getAf: C.getAf }); return !v.why && shapeSupport(v.d, C.getAf).ok; } catch { return false; } });
      if (o) out.push([part, o]); if (out.length === 3) break;
    }
    near = [k, out]; return out;
  }
  const fixText = (f) => (f.span ? DATA.msgs.fix_span.replace('{}', Math.round(f.span / 10)) : f.gear ? 'Quitar flotadores' : 'Arreglar');
  function noHtml(s, title = true) {
    const fix = s.why.find((w) => w.fix), cur = types().find((t) => t.id === (C.d().assist || {}).type), L = fix ? [] : closest(s);
    return `<div class="bal-no">${title ? `<b class="bal-nt">${DATA.msgs.no}</b>` : ''}${s.why.map((w) => `<p>${esc(w.msg)}</p>`).join('')}
      ${fix ? `<button type="button" class="primary bal-fix" data-bal="fix" data-v="${esc(JSON.stringify(fix.fix))}">${fixText(fix.fix)}</button>` : ''}
      ${L.length || cur ? `<h4>${lab(DATA.msgs[L.length ? 'near' : 'yes_list'], DATA.msgs.all)}</h4><div class="bal-yes">${L.map(([part, o]) => `<button type="button" data-bal="part" data-v="${part}:${esc(o.id)}">${ic('partes', 's')}<span><b>${PART[part]}</b><span>${esc(o.name)}</span></span></button>`).join('')}
        ${cur ? `<button type="button" data-bal="yes" data-v="${cur.id}">${ic('avion', 's')}<span><b>Como viene</b><span>${esc(cur.name)}</span></span></button>` : ''}</div>` : ''}</div>`;
  }
  let dlg = null, done = null;
  function openNo(fn) {
    done = fn || null; if (dlg) dlg.remove();
    dlg = document.createElement('dialog'); dlg.id = 'bal-no'; dlg.setAttribute('aria-labelledby', 'bal-no-h');
    const fill = () => { dlg.innerHTML = `<header><h3 id="bal-no-h">${DATA.msgs.no}</h3><button type="button" class="u-ib" data-bal="close"${tip('', { n: 'Cerrar', k: 'Esc' })}>${ic('cerrar')}</button></header>${noHtml(support(), false)}`; };
    fill(); dlg.addEventListener('keydown', (e) => e.stopPropagation()); dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
    document.body.append(dlg); dlg.showModal(); ($('[data-bal=fix],[data-bal=part],[data-bal=yes]', dlg) || $('[data-bal=close]', dlg)).focus();
    // el tamaño que sí vale lo sabe el cálculo (tarda poco: no hace las piezas)
    const d = C.d(), s = support(d), k = planeKey(d), my = dlg;
    if (s.why.length === 1 && s.why[0].code === 'span' && !known.has(k)) post(d).then((j) => { known.set(k, { ok: !!j.support.ok, why: j.support.why || [] }); if (dlg === my && my.open && planeKey(C.d()) === k) fill(); }).catch(() => {});
  }
  const settled = async () => { await new Promise((r) => setTimeout(r, 140)); for (let i = 0; i < 200 && !P().ready(); i++) await new Promise((r) => setTimeout(r, 50)); };
  /* elegir balsa: si el avión no sale, no cambia de método y abre la tarjeta. fn corre cuando por fin queda elegida */
  function pick(fn) {
    if (!support().ok) { openNo(fn); return false; }
    P().method('balsa'); if (fn) fn(); return true;
  }
  async function solve(change) {
    const fn = done, from = !!(dlg && dlg.open); if (from) dlg.close(); done = null;
    change(); await settled();
    if (isBalsa(C.d())) { say(); if (from && fn) fn(); return; }
    if (from) pick(fn);
  }
  // cambiar el tamaño como lo hace Simple: conserva lo tuyo y rehace el resto
  const resize = (v) => { const S = P().simple; if (S && S.resize) S.resize(v); else P().set('wing.span', v); };

  // ------------------------------------------------------------------ trozos de panel (Simple y Avanzado)
  const used = () => (hasPlane() ? plans.summary.by.map((g) => ({ ...g, size: sizeOf(g.t, plans.balsa.units) })) : []);
  const cutHtml = (b) => `<div class="bal-two"><button type="button" data-bal="cut" data-v="laser" aria-pressed="${b.cut === 'laser'}">${ic('laser')}<b>Láser</b></button><button type="button" data-bal="cut" data-v="knife" aria-pressed="${b.cut === 'knife'}">${ic('cuter')}<b>Cúter</b></button></div>`;
  function machineHtml(b) {
    const u = inch(b) ? 25.4 : 1;
    return `<select data-balf="machine" id="bal-machine" aria-label="Máquina">${opt(DATA.machines.map((m) => [m.id, m.name]), b.machine)}</select>${b.machine === 'own' ? `<div class="bal-pair">${['Ancho', 'Largo'].map((t, i) => `<label>${t}<input type="number" data-balf="bed.${i}" id="bal-bed${i}" inputmode="decimal" min="${fmt(200 / u)}" max="${Math.round(1500 / u)}" step="any" value="${Math.round(b.bed[i] / u * 10) / 10}"> ${inch(b) ? 'in' : 'mm'}</label>`).join('')}</div>` : ''}`;
  }
  const woodHtml = (b) => `<div class="bal-wood"><label>Tablas de balsa<select data-balf="table" id="bal-table">${pairOpt(BOARDS[b.units], b.table)}</select></label><label>Contrachapado<select data-balf="ply" id="bal-ply">${pairOpt(PLYS[b.units], b.ply)}</select></label>
      <div class="seg bal-units" role="group" aria-label="Medidas de la madera"><button type="button" data-bal="units" data-v="mm" aria-pressed="${!inch(b)}">Milímetros</button><button type="button" data-bal="units" data-v="in" aria-pressed="${inch(b)}">Pulgadas</button></div></div>`;
  function sumHtml(see = true) {
    if (err || stopped) return `<div class="bal-warn"><p>${err ? `${ic('aviso', 's in')} ${esc(err)}` : 'Cancelado.'}</p><button type="button" data-bal="again">Reintentar</button></div>`;
    if (!hasPlane()) return '<div class="bal-sum" aria-live="polite"><span class="spin"></span><span>Calculando…</span></div>';
    const n = plans.sheets.length, t = used().reduce((a, g) => a + g.tables, 0);
    return `<div class="bal-sum" aria-live="polite">${busy ? '<span class="spin"></span>' : ''}<b>${n}</b><span>${n === 1 ? 'plancha' : 'planchas'} en ${tabla(t)}</span>${see ? `<button type="button" data-bal="sheets">${ic('ver', 's')}<span>Verlas</span></button>` : ''}</div>
      <ul class="bal-by">${used().map((g) => `<li><span>${esc(matName(g.mat, g.size, plans.balsa.units))}</span><b>${tabla(g.tables)}</b></li>`).join('')}</ul>`;
  }
  function warnHtml(all) {
    if (!hasPlane()) return ''; const W = notes().filter((w) => all || w.lvl !== 'info');
    return W.map((w) => `<p class="bal-w ${w.lvl === 'info' ? 'info' : ''}">${ic(w.lvl === 'info' ? 'info' : 'aviso', 's in')} ${esc(w.msg)}</p>`).join('');
  }
  // la prueba: tres pasos cortos, y se puede saltar. El título y su ayuda los comparten Simple y Avanzado
  const slotSvg = (i) => `<svg viewBox="0 0 20 22" width="20" height="22" aria-hidden="true"><path d="M1 3h${(18 - (3 + i * 1.1)) / 2}v13h${3 + i * 1.1}v-13h${(18 - (3 + i * 1.1)) / 2}v18H1z" fill="currentColor"/></svg>`;
  function testHtml(b) {
    if (b.machine === 'service') return '<p class="bal-help">Dile al taller: medidas sin compensar, escala 1:1.</p>';
    const L = used(); if (!L.length) return `<p class="bal-help">${busy ? 'Calculando…' : 'Sin planchas'}</p>`;
    const cur = L.find((g) => keyOfMat(g.mat, g.size) === T.mat) || L.find((g) => !b.coupon[keyOfMat(g.mat, g.size)]) || L[0], k = keyOfMat(cur.mat, cur.size), C0 = b.coupon[k], u = plans.balsa.units;
    const row = T.row[k] ?? (C0 ? fmt(C0[1], 2) : ''), slot = T.slot[k] ?? (C0 ? C0[0] : ''), v = num(row), out = row !== '' && (v == null || v < 95 || v > 100);
    return `<ol class="bal-test"><li><span>Corta la prueba en cada madera.</span><button type="button" data-bal="get" data-v="test">${ic('bajar', 's')}<span>Descargar prueba</span></button></li>
      <li><label for="bal-mat">Madera</label><select id="bal-mat" data-balf="mat">${L.map((g) => { const q = keyOfMat(g.mat, g.size); return `<option value="${q}" ${q === k ? 'selected' : ''}>${esc(matName(g.mat, g.size, u))}${b.coupon[q] ? ' (medida)' : ''}</option>`; }).join('')}</select>
        <label for="bal-row">${lab('Fila de 10 cuadros', 'Junta los 10 cuadros y mide la fila entera.')}</label><div class="bal-mm"><input type="text" inputmode="decimal" id="bal-row" data-balf="row" data-k="${k}" maxlength="6" autocomplete="off" placeholder="${dec('98,5')}" value="${esc(dec(row))}"><span>mm</span></div>${out ? '<p class="bal-bad" role="alert">Debe medir entre 95 y 100 mm. Mídela otra vez.</p>' : ''}</li>
      <li><span id="bal-slot-h">${lab('Ranura justa', 'La que entra sin forzar y no baila.')}</span><div class="bal-slots" role="group" aria-labelledby="bal-slot-h">${[...DATA.coupon.letters].map((c, i) => `<button type="button" data-bal="slot" data-v="${c}" aria-pressed="${c === slot}">${slotSvg(i)}<b>${c}</b></button>`).join('')}</div></li></ol>
      ${C0 ? `<p class="bal-ok" role="status">${ic('listo', 's in')} Piezas ajustadas a tu máquina</p><button type="button" class="bal-link" data-bal="untest">Borrar medida</button>` : `<p class="bal-help">${lab('Opcional', 'Sin la prueba se usan los valores normales de tu máquina.')}</p>`}`;
  }
  // con las dos respuestas de una madera se rehacen las piezas (balsa_params saca de ahí el corte de la láser y el grosor de verdad)
  function answer(k) {
    const b = params(), C0 = b.coupon[k], v = num(T.row[k] ?? (C0 && C0[1])), s = T.slot[k] ?? (C0 && C0[0]);
    if (v == null || v < 95 || v > 100 || !s) { say(); if (/^balsa-/.test(C.stepId() || '') && isBalsa(C.d())) fillPanel(); return; }
    if (C0 && C0[0] === s && C0[1] === v) return;
    write((q) => { q.coupon = { ...(isObj(q.coupon) ? q.coupon : {}), [k]: [s, v] }; });
  }
  const matNow = () => { const b = params(), L = used().map((g) => keyOfMat(g.mat, g.size)); return L.includes(T.mat) ? T.mat : L.find((k) => !b.coupon[k]) || L[0] || ''; };
  // (con cúter o con un taller no hay prueba que descargar: se dice otra cosa)
  const beta = () => { const b = params(); return `<p class="bal-beta">${ic('aviso')}${lab('Beta:', 'Faltan pruebas de corte.')} <span>${b.cut === 'knife' ? 'prueba primero el encaje de dos piezas.' : b.machine === 'service' ? 'pide primero una sola plancha.' : 'corta primero la prueba.'}</span>${window.M3D_COMMUNITY && window.M3D_COMMUNITY.feedback ? `<button type="button" class="bal-fb" data-cm="fb">${ic('comentar', 's')}<span>Contar cómo quedó</span></button>` : ''}</p>`; };
  const PLANO = 'A tamaño real. Imprímelo al 100 % y pégalo a la mesa.', PVC = 'Nunca cortes PVC ni vinilo con láser.';

  const paper = (b, h) => `<label class="s-inline" for="bal-page">${h ? lab('Papel', h) : 'Papel'} <select data-balf="page" id="bal-page">${opt(PAGES, b.page)}</select></label>`;
  /* paso 2 de Simple */
  function make(phone) {
    const s = support(), b = params(); if (!s.ok) return noHtml(s);
    const sec = (h, x, c = '') => `<section class="s-sec ${c}">${h ? `<h3>${h}</h3>` : ''}${x}</section>`;
    return sec('', beta()) + sec('Método', cutHtml(b)) + (b.cut === 'laser' ? sec('Máquina', machineHtml(b)) : sec('', `${paper(b, 'Pega las plantillas en la madera y corta por la línea.')}<p class="s-help">Cuchilla nueva y varias pasadas suaves.</p>`))
      + sec('', `${sumHtml()}${warnHtml()}<button type="button" class="s-link" data-bal="wood" aria-expanded="${T.wood}">Medidas de la madera</button>${T.wood ? woodHtml(b) : ''}`)
      + (b.cut === 'laser' ? sec(testT(), testHtml(b), 'bal-card') : '')
      + (b.cut === 'laser' ? sec('', `${phone ? '<p class="s-help">Abre los archivos de la láser en un computador.</p>' : ''}<p class="s-help">${PVC}</p>`) : '');
  }
  /* paso 3 de Simple: plano y pasos en texto (lo demás lo pone simple.js) */
  function plan() {
    const b = params(), S = hasPlane() ? plans.summary.steps || [] : [];
    return `<p class="s-help">Arma sobre el plano, en una mesa plana.</p>${paper(b)}<button type="button" class="s-wide" data-bal="get" data-v="plan"${tip(PLANO)} ${hasPlane() ? '' : 'disabled'}>${ic('bajar', 's')}<span>Descargar plano (PDF)</span></button>
      ${S.length ? `<button type="button" class="s-link" data-bal="steps" aria-expanded="${T.steps}">${T.steps ? 'Ocultar los pasos' : `Leer los ${S.length} pasos`}</button>${T.steps ? stepsHtml() : ''}` : ''}`;
  }
  const stepsHtml = () => `<ol class="bal-steps">${((hasPlane() && plans.summary.steps) || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ol>`;
  function battery() {
    const c = hasPlane() ? plans.summary.cg || {} : {}, L = [];
    if (+c.battery_from_firewall) L.push(c.from === 'frente' ? `La batería va a ${fmt(c.battery_from_firewall)} mm de la cuaderna de delante, la primera del cuerpo.` : `La batería va a ${fmt(c.battery_from_firewall)} mm del cortafuegos, la pieza del morro donde se atornilla el motor.`);
    if (+c.lead_g > 0.5) L.push(`Hacen falta unos ${fmt(c.lead_g)} g de plomo en ${/col|tail/i.test(c.lead_at || '') ? 'la cola' : 'el morro'}.`);
    return L.map((t) => `<p class="s-help">${t}</p>`).join('');
  }

  // ------------------------------------------------------------------ Avanzado: pasos «Construcción» y «Planchas y archivos»
  function buildTable() {
    if (!hasPlane()) return sumHtml(false);
    const N = plans.parts, u = plans.balsa.units, g = (k, f = () => true) => N.filter((p) => p.group === k && f(p)), one = (p) => (p ? matName(p.mat, sizeOf(p.t, u), u) : '—'), st = (id) => (plans.sticks || []).find((s) => s.id === id || s.group === id);
    const parts3 = new Set(N.map((p) => (/· (tramo .+)$/.exec(p.name) || [])[1]).filter(Boolean)).size, ribs = g('rib', (p) => (parts3 ? /^(w\d_)?rib_\d+$/ : /^rib_\d+$/).test(p.id)), cap = st('cap_top'), rod = (plans.sticks || []).filter((s) => s.group === 'rod'), rods = rod.filter((s) => s.mat === 'carbon' && !/^Pasador/.test(s.name)), tube = rod.find((s) => s.mat === 'tube' && /^Tubo de las alas/.test(s.name)), wire = rod.filter((s) => s.mat === 'steel' && /^Alambre/.test(s.name)), web = g('web', (p) => p.id === 'web')[0], side = g('side', (p) => p.id === 'side')[0], tail = g('htail')[0], skin = g('skin')[0];
    const gap = ribs.length - parts3 > 1 ? +C.d().wing.span / 2 / (ribs.length - 1 - parts3) : 0, R = [
      skin && ['Chapa del ala', one(skin), 'Cierra el borde de delante del ala. Así no se tuerce.'],
      ribs.length && ['Costillas', `${ribs.length} por lado, cada ${fmt(gap)} mm`, 'Dan la forma del ala. Más juntas pesan más; más separadas, la lámina se hunde.'],
      web && ['Alma del larguero', one(web), 'La tira con ranuras donde entran las costillas.'],
      cap && cap.sec && ['Tapas del larguero', cap.mat === 'carbon' ? `Tira de carbono de ${fmt(cap.sec[0], 1)} × ${fmt(cap.sec[1], 1)} mm` : `Pino de ${fmt(cap.sec[0], 1)} × ${fmt(cap.sec[1], 1)} mm`, 'Aguantan la fuerza de las alas al volar. Es la medida más pequeña que alcanza.'],
      rods.length && ['Varillas de unión', `${rods.length} de carbono, Ø${fmt(rods[0].d, 1)} × ${fmt(rods[0].length)} mm`, 'Unen las dos mitades del ala.'],
      tube && ['Tubo de las alas', `De carbono, Ø${fmt(tube.d, 1)} × ${fmt(tube.length)} mm`, 'Cruza el cuerpo. Las dos mitades del ala se ensartan en él y se pueden quitar.'],
      wire.length && ['Alambres de unión', `${wire.reduce((a, s) => a + s.qty, 0)} de acero, Ø${[...new Set(wire.map((s) => fmt(s.d, 1)))].join(' y Ø')} mm`, 'Van doblados al ángulo del ala y unen sus tramos.'],
      side && ['Lados del cuerpo', one(side), 'Dos tablas con las cuadernas en medio.'],
      tail && ['Cola', one(tail), 'Tabla plana: ligera, para no cargar peso atrás.'],
    ].filter(Boolean);
    return `<table class="bal-tab">${R.map(([a, b, c]) => `<tr><th>${lab(a, c)}</th><td><b>${esc(b)}</b></td></tr>`).join('')}</table>`;
  }
  const H = (id, t, html, o = {}) => ({ id, t, open: true, ...o, fields: [{ k: 'html', html: () => `<div class="bal-adv" data-balbox="${id}">${html()}</div>` }] });
  // avisos y notas del cálculo; «sin tren» no: lo eligió la persona
  const notes = () => (hasPlane() ? (plans.warnings_detail || []).filter((w) => !/^Sin tren/.test(w.msg)) : []), notesT = () => { const N = notes(); return N.some((w) => w.lvl !== 'info') ? 'Avisos' : N.length ? 'Notas' : ''; };
  let notesOn = '';
  const yes = () => support().ok, laser = () => params().cut === 'laser';
  const BOX = {
    'bb-no': () => noHtml(support()), 'bf-no': () => noHtml(support()), 'bb-tab': buildTable, 'bb-warn': () => warnHtml(true),
    'bf-cut': () => { const b = params(); return `${cutHtml(b)}${b.cut === 'laser' ? `<label class="bal-l" for="bal-machine">Máquina</label>${machineHtml(b)}` : ''}${woodHtml(b)}`; },
    'bf-sum': () => `${sumHtml(false)}<div class="seg wide2 bal-see"><button type="button" data-bal="sheets" class="${pv.open ? 'on' : ''}" aria-pressed="${!!pv.open}">${ic('plancha', 's')}<span>Planchas</span></button><button type="button" data-bal="see3d" class="${pv.open ? '' : 'on'}" aria-pressed="${!pv.open}">${ic('iso', 's')}<span>Estructura 3D</span></button></div>`,
    'bf-test': () => testHtml(params()),
    'bf-fit': fitHtml,
    'bf-get': () => { const b = params(), no = hasPlane() ? '' : 'disabled', L = b.cut === 'laser'; return `${beta()}<div class="btnrow wide"><button type="button" class="big" data-bal="get" data-v="${L ? 'svg' : 'templates'}" ${no}>${ic('bajar', 's')}<span>${L ? 'Descargar para láser (ZIP)' : 'Descargar plantillas (PDF)'}</span></button></div>
      <div class="btnrow wide"><button type="button" data-bal="get" data-v="plan"${tip(PLANO)} ${no}>${ic('bajar', 's')}<span>Descargar plano (PDF)</span></button></div><div class="btnrow wide">${L ? `<button type="button" data-bal="get" data-v="dxf" ${no}>DXF</button><button type="button" data-bal="get" data-v="templates" ${no}>Plantillas (PDF)</button>` : `<button type="button" data-bal="get" data-v="svg" ${no}>SVG</button>`}</div>
      <label class="bal-l">Papel <select data-balf="page">${opt(PAGES, b.page)}</select></label><div class="btnrow wide"><button type="button" data-bal="fold" ${no}>${ic('pasos', 's')}<span>Armar paso a paso</span></button></div>${L ? `<div class="help">${PVC}</div>` : ''}`; },
    'bf-parts': listHtml, 'bf-steps': stepsHtml,
  };
  function fitHtml() {
    const b = params(), L = used(), p = hasPlane() ? plans.balsa : null; if (!p) return sumHtml(false);
    const campo = (id, t, h, [min, max], f, v, off) => `<label for="${id}">${lab(t, h)}<span><input type="number" step="0.01" id="${id}" min="${min}" max="${max}" data-balf="${f}" value="${v}" ${off ? 'disabled' : ''}> mm</span></label>`;
    return `<div class="bal-fit">${Object.keys(p.kerf).filter((m) => L.some((g) => g.mat === m)).map((m) => { const hecha = Object.keys(b.coupon).some((k) => k.startsWith(m)); return campo(`bal-kerf-${m}`, `Kerf · ${esc(DATA.mats[m].name)}`, hecha ? 'Ancho que quema la láser al cortar. Sale de tu prueba de corte.' : 'Ancho que quema la láser al cortar.', [0, 0.5], `kerf.${m}`, p.kerf[m], hecha); }).join('')}
      ${L.map((g) => { const k = esc(keyOfMat(g.mat, g.size)); return campo(`bal-real-${k}`, `Grosor real · ${esc(matName(g.mat, g.size, p.units))}`, 'Lo que mide tu tabla con un calibre.', [0.5, 6], `real.${k}`, p.t_real[keyOfMat(g.mat, g.size)] ?? g.t); }).join('')}</div>
      <label class="bal-chk" for="bal-tabs"><input type="checkbox" id="bal-tabs" data-balf="tabs" ${b.tabs ? 'checked' : ''}> ${lab('Puentes', 'Trocitos sin cortar en el contorno, para que las piezas no se caigan. Se sueltan con el cúter.')}</label>`;
  }
  function listHtml() {
    if (!hasPlane()) return '<div class="muted">Sin piezas</div>'; const u = plans.balsa.units;
    return `<div class="plist fplist" id="bal-list">${plans.parts.map((p) => `<div class="fpi" data-balid="${esc(p.id)}"${tip('Ver en su plancha')}><span class="pn"><i class="pnum">${+p.num}</i> ${esc(p.name)}</span><span class="pq">×${p.qty}</span><span class="pd">${fmt(p.size[0])} × ${fmt(p.size[1])}</span><span class="ps">${esc(thick(sizeOf(p.t, u), u))}</span></div>`).join('')}</div>`;
  }
  const no = (id) => H(id, 'Balsa', BOX[id], { when: () => !yes() }), box = (id, t, o = {}) => { const w = o.when; return H(id, t, BOX[id], { ...o, when: () => yes() && (!w || w()) }); };
  const vivo = (q, t) => Object.defineProperty(q, 't', { get: t }), testT = () => (params().machine === 'service' ? 'Taller de corte' : 'Prueba de corte');      // (título que depende del avión o de la máquina)
  const nota = vivo(box('bb-warn', '', { when: () => !!(notesOn = notesT()) }), notesT);
  const BUILD = { id: 'balsa-build', t: 'Madera', intro: 'Medidas que calcula el programa para tu avión.', secs: [no('bb-no'), box('bb-tab', 'Medidas'), nota] };
  const FILES = { id: 'balsa-files', t: 'Planchas', intro: 'Corte, medidas de la madera y archivos.', secs: [no('bf-no'), box('bf-cut', 'Método'), box('bf-sum', 'Resumen'), vivo(box('bf-test', '', { when: laser }), testT), box('bf-get', 'Descarga'), box('bf-fit', 'Ajuste fino', { open: false, when: laser }), box('bf-parts', 'Piezas', { open: false }), box('bf-steps', 'Armado', { open: false })] };
  const steps = (base) => (isBalsa(C.d()) ? [...base.slice(0, 3), BUILD, FILES] : base);
  // vuelve a escribir los trozos del paso abierto (llegaron planchas nuevas) sin mover el panel ni quitar el cursor de donde esté
  function fillPanel() {
    if (!isBalsa(C.d())) return;
    if (/^balsa-/.test(C.stepId() || '') && (!!$('#step-body [data-balbox$=-no]') === yes() || C.stepId() === 'balsa-build' && yes() && notesOn !== notesT())) { C.renderStep(); return; }       // cambió de «sale» a «no sale», o llegaron notas: otras secciones
    for (const e of $$('#step-body [data-balbox]')) {
      const h = BOX[e.dataset.balbox](); if (e.dataset.h === h) continue;
      const a = document.activeElement, id = e.contains(a) && a.id, sel = id && a.selectionStart; e.dataset.h = h; e.innerHTML = h;
      if (id) { const q = $('#' + id, e); if (q) { q.focus({ preventScroll: true }); try { if (sel != null) q.setSelectionRange(sel, sel); } catch { /* no es de texto */ } } }
    }
  }

  // ------------------------------------------------------------------ planchas en 2D
  function setOpen(on) {
    want2d = !!on; const show = want2d && isBalsa(C.d()) && C.stepId() === 'balsa-files' && support().ok;
    pv.show(show); $$('.bal-see button').forEach((b) => b.classList.toggle('on', (b.dataset.bal === 'sheets') === show));
    if (!show && hasPlane()) { const b = f3.box(); if (b) view.setView('iso', false, b); }
  }
  const mark = (hi, sel) => $$('#bal-list .fpi').forEach((r) => { if (hi !== undefined) r.classList.toggle('hi', !!hi && r.dataset.balid === hi); if (sel !== undefined) r.classList.toggle('sel', !!sel && r.dataset.balid === sel); });
  const guest = { on3d: () => (document.documentElement.classList.contains('simple') ? api.plansView({ open: false }) : setOpen(false)), onRetry: () => refresh(true), onPdf: (b) => get(laser() ? 'svg' : 'templates', b), onHover: (id) => mark(id, undefined), onSelect: (id) => mark(undefined, id) };

  // ------------------------------------------------------------------ descargas
  const GET = {
    svg: ['svg?kind=sheets', 'laser_svg.zip', 'los archivos para la láser'], dxf: ['dxf?kind=sheets', 'laser_dxf.zip', 'los archivos para la láser'], test: ['svg?kind=test', 'prueba_svg.zip', 'la prueba'],
    plan: ['pdf?kind=plan', 'plano', 'el plano'], templates: ['pdf?kind=templates', 'plantillas', 'las plantillas'],
  };
  const getting = new Set();
  async function get(kind, btn) {
    const q = GET[kind]; if (!q || getting.has(kind)) return { ok: false }; getting.add(kind);        // (un segundo toque mientras se prepara no pide otro)
    const d = C.d(), page = params(d).page, pdf = q[0].startsWith('pdf'), label = btn ? btn.innerHTML : '';
    const name = `${slug(d.name)}_${pdf ? `${q[1]}_${(PAGES.find((x) => x[0] === page) || [])[1]}.pdf` : q[1]}`;
    if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spin sm"></span> Preparando…'; } status(`Preparando ${q[2]}…`, 'busy');
    try {
      const r = await fetch(`/api/plane/balsa/${q[0]}${pdf ? `&page=${page}` : ''}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(clean(d)) });
      if (!r.ok) throw new Error(await errText(r));
      const blob = await r.blob(); download(blob, name); status(`Descargado: ${name} (${fmt(blob.size / 1024)} KB)`);
      toast(kind === 'svg' || kind === 'dxf' ? 'Descargado. Corta primero la prueba.' : pdf ? 'Descargado. Imprímelo al 100 % y mide el cuadro de 100 mm.' : 'Descargado', 'ok', 5000);
      return { ok: true, name, size: blob.size };
    } catch (e) { toast(`No se pudo descargar: ${e.message || e}`, 'err', 8000); status('No se pudo descargar', 'err'); return { ok: false, error: String(e.message || e) }; } finally { getting.delete(kind); if (btn && btn.isConnected) { btn.disabled = false; btn.innerHTML = label; } }
  }
  // «Armar paso a paso» es foldlab.js; si todavía no sabe de balsa, quedan los pasos escritos
  async function fold() {
    const F = P().fold; let ok = false;
    try { await F.open(); for (let k = 0; F.state().loading && k < 600; k++) await new Promise((r) => setTimeout(r, 100)); ok = !!F.state().open; } catch (e) { console.warn('armado', e); }
    if (!ok) { T.steps = true; say(); const e = $('.bal-steps'); if (e) e.scrollIntoView({ block: 'nearest' }); }
    return ok;
  }

  // ------------------------------------------------------------------ botones y campos
  document.addEventListener('click', async (e) => {
    const b = e.target.closest && e.target.closest('[data-bal]'); if (!b || b.disabled) return; const a = b.dataset.bal, v = b.dataset.v;
    if (a === 'close') dlg.close(); else if (a === 'cancel') cancel(); else if (a === 'again') { refresh(true); say(); }
    else if (a === 'yes') solve(() => P().chooseType(v)).then(() => { const e = $('#simple .s-body'); if (e) e.scrollTop = 0; }); else if (a === 'fix') { const f = JSON.parse(v); solve(() => (f.span ? resize(f.span) : P().set('gear.kind', f.gear))); }
    else if (a === 'part') { const [k, o] = v.split(':'); solve(() => P().parts.set(k, o)); }
    else if (a === 'cut') { if (params().cut !== v) write((q) => { q.cut = v; }); }
    else if (a === 'units') write((q) => { q.units = v; const D = v === 'in' ? DATA.defaults.in : DATA.defaults; q.table = [...D.table]; q.ply = [...DATA.defaults.ply]; });
    else if (a === 'slot') { const k = matNow(); T.slot[k] = v; answer(k); }
    else if (a === 'untest') { const k = matNow(); delete T.row[k]; delete T.slot[k]; write((q) => { const { [k]: _x, ...r } = q.coupon || {}; q.coupon = r; }); }
    else if (a === 'wood') { T.wood = !T.wood; say(); } else if (a === 'steps') { T.steps = !T.steps; say(); }
    else if (a === 'sheets') api.plansView({ open: true }); else if (a === 'see3d') setOpen(false);
    else if (a === 'get') get(v, b); else if (a === 'fold') fold();
  });
  document.addEventListener('click', (e) => { const r = e.target.closest && e.target.closest('[data-balid]'); if (!r) return; if (!pv.open) setOpen(true); const id = pv.state().selected === r.dataset.balid ? null : r.dataset.balid; pv.select(id); if (id) pv.zoomPart(id); });
  document.addEventListener('input', (e) => { if (e.target.dataset && e.target.dataset.balf === 'row') { T.row[e.target.dataset.k] = e.target.value; e.stopPropagation(); } }, true);
  // un campo se da por cambiado al tocar OTRO botón: si se repinta en ese momento, el toque se pierde. Se espera a que el dedo (o el ratón) se levante
  let down = false; addEventListener('pointerdown', () => { down = true; }, true); for (const ev of ['pointerup', 'pointercancel']) addEventListener(ev, () => { down = false; }, true);
  const calm = (fn) => { const go = () => (down ? setTimeout(go, 40) : fn()); setTimeout(go, 30); };
  document.addEventListener('change', (e) => {
    const t = e.target, f = t.dataset && t.dataset.balf; if (f) calm(() => changed(t, f));
  });
  function changed(t, f) {
    const [k, i] = [f.split('.')[0], f.slice(f.indexOf('.') + 1)];
    if (f === 'mat') { T.mat = t.value; say(); fillPanel(); return; }
    if (f === 'row') { answer(t.dataset.k); return; }
    if (k === 'bed') { const u = inch(params()) ? 25.4 : 1, n = num(t.value); if (n == null) { say(); return; } write((q) => { const B = pair(q.bed, DATA.defaults.bed); B[+i] = Math.round(Math.min(DATA.limits.bed[1], Math.max(DATA.limits.bed[0], n * u)) * 10) / 10; q.bed = B; }); return; }
    if (k === 'kerf' || k === 'real') { const n = num(t.value); write((q) => { const o = { ...(isObj(q[k]) ? q[k] : {}) }; if (n == null) delete o[i]; else o[i] = n; q[k] = o; }); return; }
    write((q) => {
      // otra máquina: lo que se midió con la de antes ya no vale (el grosor de la madera, sí)
      if (f === 'machine') { q.machine = t.value; delete q.kerf; delete q.coupon; T.row = {}; T.slot = {}; T.mat = ''; if (t.value === 'own' && !Array.isArray(q.bed)) q.bed = [...DATA.defaults.bed]; else if (t.value !== 'own') delete q.bed; }
      else if (f === 'tabs') q.tabs = t.checked; else if (f === 'page') q.page = t.value; else q[f] = t.value.split('x').map(Number);
    });
  }
  // el botón de arriba y la tecla «C» (cortar para la impresora) cambian de sentido
  document.addEventListener('click', (e) => { const b = isBalsa(C.d()) && e.target.closest && e.target.closest('#b-export-top'); if (!b) return; e.stopImmediatePropagation(); e.preventDefault(); if (hasPlane()) get(laser() ? 'svg' : 'templates', b); else if (!support().ok) openNo(); }, true);
  addEventListener('keydown', (e) => { if (isBalsa(C.d()) && e.key.toLowerCase() === 'c' && !e.ctrlKey && !e.metaKey && !e.altKey && !/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) e.stopImmediatePropagation(); }, true);
  const top = $('#b-export-top'), TOP = top && { html: top.innerHTML, tip: top.dataset.tip };
  function paintBar() {
    const b = $('#fab-sel [data-fab=balsa]'); if (!b) return; const s = support().ok;
    b.classList.toggle('no', !s); let n = b.querySelector('small'); if (!s && !n) { n = document.createElement('small'); n.textContent = 'aún no'; b.append(n); } else if (s && n) n.remove();
  }

  // ------------------------------------------------------------------ enganches de plane.js
  foam.guest(null, () => pick());
  function onStep(S) { if (!isBalsa(C.d())) return; document.body.classList.add('balsa'); if (S && S.id === 'balsa-files') setOpen(want2d); }
  function update() {
    const d = C.d(), on = isBalsa(d); document.body.classList.toggle('balsa', on); paintBar();
    if (!on) {
      if (!was) return; was = false; drawn = null; foam.guest(null); clearTimeout(debT); if (ctl) ctl.abort(); ctl = null; if (busy) { busy = false; plansKey = ''; } paintWait(); bare();
      if (methodOf(d) === 'foamboard') { top.dataset.foam = TOP.html; top.dataset.was = TOP.tip; } else { f3.visible(false); pv.show(false); top.innerHTML = TOP.html; top.dataset.tip = TOP.tip; }
      return;
    }
    if (!isObj(d.balsa)) { d.balsa = isObj(lsGet(LS_MAT)) ? lsGet(LS_MAT) : fresh(); if (window.tengo) window.tengo.corta(d.balsa); C.commit(true); }       // (avión nuevo: sigue con tu máquina y tu madera)
    if (!was) {
      was = true; foam.guest(guest); pv.setKind('balsa'); drawn = null;
      const p = P(); try { if (p && p.viewMode && p.viewMode() !== 'solid') p.viewMode('solid'); if (p && p.selected && p.selected()) p.select(null); if (p && p.explode && p.explode()) p.explode(false); } catch { /* aún no hay visor */ }
      if (C.stepId() === 'balsa-files') setOpen(want2d);
    }
    const L = params(d).cut === 'laser'; if (top) { top.innerHTML = `${ic('bajar')}<span>${L ? 'Archivos' : 'Plantillas'}</span>`; top.dataset.tip = L ? 'Descarga las planchas para la láser (ZIP)' : 'Descarga las plantillas para el cúter (PDF)'; }
    refresh(); draw(); paintWait(); patchStats();
    if (!pv.state().sheets && hasPlane()) pv.setData(plans, { loading: busy, error: err });
  }

  const api = {
    plansView(o) {
      if (!isBalsa(C.d())) return foam.api.plansView(o);
      if (o && typeof o === 'object') {
        if (o.open != null) { if (o.open && C.stepId() !== 'balsa-files') C.setStep('balsa-files'); setOpen(!!o.open); }
        if (o.select !== undefined) { pv.select(o.select); if (o.select) pv.zoomPart(o.select); }
      }
      return { ...pv.state(), view3d: f3.on && !pv.open, plates: f3.count(), summary: hasPlane() ? summaryText(plans) : null };
    },
    balsa: {
      pick, support, get, fold, refresh: () => refresh(true), cancel, check: (d) => shapeSupport(d, C.getAf), params: () => params(),
      plans: async () => { if (!isBalsa(C.d())) return null; refresh(); for (let k = 0; busy && k < 3000; k++) await new Promise((r) => setTimeout(r, 50)); return hasPlane() ? plans : null; },
      buy: () => (hasPlane() ? plans.summary.buy || [] : []), knife: () => params().cut === 'knife', units: () => params().units,
      state: () => ({ on: isBalsa(C.d()), ok: support().ok, busy, err, stopped, shown: hasPlane() && f3.on, ready: hasPlane() && current() && !busy, sheets: hasPlane() ? plans.sheets.length : 0, cg: hasPlane() ? plans.summary.cg || null : null, servos: hasPlane() ? plans.summary.servos || null : null }),
      html: { make, plan, battery },
    },
  };
  return { steps, onStep, update, massItems, balance, api };
}
