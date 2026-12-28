// Taller de aviones RC — «Convertir»: ¿VUELA? Motor, batería, equilibrio, plomo y velocidad mínima del avión convertido.
// Las formas las mide un avión paramétrico gemelo que no se ve (importfit.js + importrefine.js) y las cuentas son las del taller (balance3, stats), con las PIEZAS, los servos,
// los motores y la varilla del plano de importconvplan.js. En la página, sin red: los perfiles que hagan falta mientras se busca el gemelo se dibujan aquí.
//   twin(M, pos, C) → tw · equip(tw, C, L?) → eq · fly(tw, L, masas) → F · settle(tw, C, ask) → {eq, L, F} · propose(tw, L, C, F) → [{C, vmin, level, F}]      (contrato: convertir/spec.md §5)
//   masas = Map id → {g, x} de toda la pieza (las dos si va repetida); null = estimación por la piel que lleva cada una
import * as G from './geom.js?v=3'; import * as AERO from './aero.js?v=1';
import * as SZ from './sizing.js?v=3';
import { electronics3, balance3, EDFS } from './sizing3.js?v=1';
import { resample, naca4, nacaCode } from './airfoil.js?v=2';
import { equilibrio, pila } from './equilibrio.js?v=1';
import { toDesign, place } from './importfit.js?v=1';
import { refineSlow } from './importrefine.js?v=1';
import { norm, MAT, SERVO } from './importconvplan.js?v=1';

const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), rest = () => new Promise((ok) => setTimeout(ok, 0));
export const VMAX = 50, VFAST = 36, K_EST = 1.02;                    // km/h: por encima de 50 no hay ningún avión del taller, y hasta 36 dice «tranquilo» (flight.js) · corrección medida del peso estimado (ver e2)
const AF = new Map(), getAf = (id) => { if (!AF.has(id)) AF.set(id, resample(naca4(nacaCode(id, true) || '2412'))); return AF.get(id); }, ctx = { getAf };
/* turbinas: las del taller y una de 30 mm */
const FANS = [{ d: 30, T: 160, P: 90, cells: 3, g: 24 }, ...EDFS], G_PER_W = 5.5;      // hélice: gramos de empuje parado por vatio, tirando a poco

/* ------------------------------------------------------------------ el gemelo */
const LAY = { nose: 'nose', tail: 'pusher' };
const layoutOf = (M, C, L) => { const m = L && L.motor ? L.motor : C.motor, n = (M.pods || []).length; if (m.kind === 'none') return 'none'; if (m.kind === 'edf') return n ? 'edf_pods' : 'nose'; if (m.kind === 'prop' && m.where) return LAY[m.where] || (n > 1 ? 'quad' : 'twin'); if (m.kind === 'prop') return n ? (n > 1 ? 'quad' : 'twin') : M.engine === 'pusher' ? 'pusher' : 'nose'; return M.engine === 'edf' ? 'nose' : M.engine || 'nose'; };
const KEEP = new WeakMap();                                          // un gemelo por modelo, tamaño y motor: mover un alerón no lo rehace
export function twin(M, pos, C0, L = null) {
  const C = norm(C0, M), engine = layoutOf(M, C, L), k = C.span + engine; let m = KEEP.get(pos); if (!m || m.M !== M) KEEP.set(pos, (m = { M, all: new Map() })); if (!m.all.has(k)) { if (m.all.size > 7) m.all.delete(m.all.keys().next().value); const p = build(M, pos, C, engine); m.all.set(k, p); p.catch(() => m.all.delete(k)); } return m.all.get(k);
}
async function build(M, pos, C, engine) {
  const D = toDesign(M, { span: C.span, engine }, ctx); await rest(); const P = place(pos, M, C.span, D.frame); await rest();
  const design = await refineSlow(rest, D, P, M, C.span, ctx); let x0 = null; try { x0 = equilibrio(design, { getAf, T: SZ.typeOf(D.type) }).xb ?? null; } catch { /* sin adelanto */ } return { M, pos, span: C.span, engine, design, x0, frame: D.frame, type: D.type, notes: D.notes, T: SZ.typeOf(D.type) };
}
/* el mismo gemelo si nada de lo suyo ha cambiado; si no, otro */
async function same(tw, C, L) { return tw.span === C.span && tw.engine === layoutOf(tw.M, C, L) ? tw : twin(tw.M, tw.pos, C, L); }

/* ------------------------------------------------------------------ equipo */
/* el del taller para ese peso, con la turbina que de verdad cabe y la batería que cabe o la que eligió la persona */
function gear(tw, d, M, C, L) {
  const E = { ...electronics3(tw.T, M, tw.span, d) }, m = L ? L.motor : null, ns = L ? L.servos.reduce((a, s) => a + (s.side ? 2 : 1), 0) : E.nServo; E.batt = { ...E.batt };
  if (E.edf) { const T = tw.T, own = T.prop === 0, fit = L ? L.fits.edf : null, need = C.motor.d || E.edf.d; E.wantD = fit && fit.length ? fit.find((q) => q <= need + 0.5) || fit[fit.length - 1] : need; const want = m && m.d ? m.d : E.wantD; if (want !== E.edf.d) { const F = FANS.reduce((p, f) => (Math.abs(f.d - want) < Math.abs(p.d - want) ? f : p)), P = F.P * E.nm; Object.assign(E, { edf: F, P, cells: F.cells, motor_g: F.g, Pm: F.P, auto: 0 }); const V = 3.7 * F.cells, mah = P * (own && T.thr ? T.thr : 0.62) * ((own ? T.minutes || 8 : 4) / 60) / V / 0.8 * 1000; E.batt = pila(F.cells, SIZES.find((v) => v >= mah * 0.92) || 6000); E.amps = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100].find((a) => a >= F.P / (V * 0.9) * 1.3) || 120; E.esc_g = Math.round(4 + 0.7 * E.amps); } }
  const b = C.batt; if (b && b.cells) { E.batt = pila(b.cells, b.mAh); for (const [k, q] of [['l', 'len'], ['w', 'w'], ['h', 'h'], ['g', 'g']]) if (b[k]) E.batt[q] = b[k]; }
  E.auto = { cells: E.cells, mAh: E.auto || E.batt.mAh }; if (!(b && b.cells) && L && L.batt && L.batt.mAh) E.batt = { cells: L.batt.cells, mAh: L.batt.mAh, g: L.batt.g, len: L.batt.l, w: Math.max(L.batt.w, L.batt.h), h: Math.min(L.batt.w, L.batt.h) };      // la del plano: su hueco es para ésa
  E.cells = E.batt.cells; E.mAh = E.batt.mAh; const kind = C.servo || (E.servo === '5g' ? '5g' : '9g'); E.servo = kind; E.servo_g = SERVO[kind].g + 2; E.nServo = ns;
  E.total = E.nm * (E.motor_g + E.prop_g + E.esc_g) + E.batt.g + E.rx_g + (L ? L.servos.reduce((a, s) => a + (s.side ? 2 : 1) * (SERVO[s.kind].g + 2), 0) : ns * E.servo_g) + E.wires_g;
  E.thrust = E.edf ? E.edf.T * E.nm : Math.round(E.P * G_PER_W); E.minutes = E.P ? Math.round(10 * E.mAh * 3.7 * E.cells / 1000 * 0.8 * 60 / (E.P * (E.edf && tw.T.prop !== 0 ? 0.62 : tw.T.thr || 0.45))) / 10 : 0; return E;
}
const SIZES = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000];

/* ------------------------------------------------------------------ peso, equilibrio y plomo */
/* lo que pesa cada pieza: la de verdad si ya está hecha; si no, por la piel que lleva */
const skinOf = (L, id, wall) => { const v = (L.vol || {})[id]; return v ? v[wall < 0.7 ? 0 : wall < 1 ? 1 : 2] : (L.area[id] || 0) * (wall + 0.3); };
export function pieces(L, masas) {
  const C = L.C, rho = MAT[C.mat] / 1000; return L.parts.map((p) => { const m = masas && masas.get(p.id); if (m) return { k: p.group, id: p.id, m: m.g * (p.mat === 'pla' ? MAT.pla / MAT[C.mat] * (p.id === 'horn' ? p.count : 1) : 1), x: m.x, real: true };      /* (la cuna y los cuernos van macizos y en PLA) */ const s = (L.solid || {})[p.id] || 0; return { k: p.group, id: p.id, m: s ? s * (p.id === 'horn' ? p.count : 1) * MAT.pla / 1000 : skinOf(L, p.id, C.wall) * rho * K_EST, x: L.acg[p.id], real: false }; });
}
/* el ala del gemelo sin la punta doblada hacia arriba; null si no la lleva */
function flatTip(w) { const P = w.shape === 'panels' && Array.isArray(w.panels) ? w.panels : [], k = P.findIndex((p, i) => i > 0 && P.slice(i).every((q) => +q.dihedral >= 35)); return k < 1 || P[k].y < 0.35 * w.span ? null : { ...w, span: 2 * P[k].y, tip_chord: P[k].chord, sweep: P[k].x, panels: P.slice(0, k) }; }
/* velocidad mínima: la del taller (la primera zona del ala que cede), sin contar la punta doblada hacia arriba. Esa aleta casi no sostiene, y contarla como ala daba 76 km/h en vez de 64 en un avión de pasajeros */
function slowest(d, st) {
  const w = flatTip(d.wing); if (!w || !AERO.stallSpeed) return null; const g = +d.mass.target_g, v = AERO.stallSpeed({ ...d, wing: w }, g, st.cg_x); return v ? 3.6 * Math.max(v, Math.sqrt(2 * g / 1000 * 9.81 / (1.225 * st.S_dm2 / 100 * 1.2))) : null;
}
function account(tw, L, C, masas, at = null) {
  const items = pieces(L, masas), d = G.clone(tw.design), sp = (s) => L.tubes.filter((t) => t.s === s).map((t) => ({ d: t.d, end: t.reach, pos: clamp(0.25 + t.pos, 0.15, 0.6) }));
  for (const [k, s] of [['wing', 'wing'], ['htail', 'htail'], ['wing2', (L.tubes.find((t) => !['wing', 'htail'].includes(t.s)) || {}).s]]) if (d[k] && d[k].spars) d[k].spars = sp(s); if (d.gear) d.gear = { ...d.gear, kind: 'none', on: false };
  const servos = L.servos.flatMap((s) => (s.side ? [s, s] : [s])).map((s) => [SERVO[s.kind].g + 2, s.x]), mx = L.motors.flatMap((m) => (m.side ? [m.x, m.x] : [m.x])).sort((a, b) => a - b); let M = +d.mass.target_g || 800, B = null;
  for (let i = 0; i < 6; i++) {
    d.mass = { ...d.mass, target_g: M }; const E = gear(tw, d, M, C, L), R = balance3(d, tw.T, { getAf, servos, items, E, place: (b, xb) => ({ x: xb, bmin: 0, bmax: 1e4, cabe: true }) }, M);
    // los motores, donde de verdad van en su modelo
    const P = R.parts.map((q) => [...q]), mo = P.filter((q) => q[2] === 'motor').sort((a, b) => a[1] - b[1]); if (mo.length === mx.length) mo.forEach((q, j) => { q[1] = mx[j]; }); let m = 0, s = 0; for (const [g, x] of P) { m += g; s += g * x; }
    const g = E.batt.g, all = m + g, cg = R.cg, want = (all * cg - s) / g, x = at ?? (L.batt ? L.batt.x : want), got = (s + g * x) / all, lim = (cg + R.cgMax) / 2, x0 = (L.nose ?? L.lo[0]) + 12, x1 = L.hi[0] - 20; let lead = 0, aft = 0;
    if (got > lim) lead = all * (got - cg) / Math.max(20, cg - x0); else if (got < R.cgMin) aft = all * (cg - got) / Math.max(20, x1 - cg); if (lead < 0.01 * all && got <= R.cgMax + 1.5) lead = 0; if (aft < 0.01 * all && got >= R.cgMin - 1.5) aft = 0;      // a milímetro y medio, la cuenta no da para pedir plomo
   
    B = { E, M: all, cg, cgMin: R.cgMin, cgMax: R.cgMax, want, x, got, lead: Math.min(lead + aft, 0.4 * all), leadX: lead ? x0 : aft ? x1 : null, made: items.reduce((a, q) => a + q.m, 0), est: items.some((q) => !q.real), bal: { parts: P, cg, cgMin: R.cgMin, cgMax: R.cgMax, x0, x1 } }; const next = all + Math.min(lead + aft, 0.4 * all); if (Math.abs(next - M) < 1) { M = next; break; } M = next;
  }
  const fly = { ...d, mass: { ...d.mass, target_g: 10 * Math.round(M / 10) } }, st = G.stats(fly), v = slowest(fly, st); if (v) st.stall_kmh = v; return { ...B, g: fly.mass.target_g, st, design: fly };
}
/* la batería de tienda que menos plomo pide sin alejarse de la que el motor necesita, entre las que caben */
function choose(E, L, F) {
  const need = E.auto, fit = (L.fits.battAt || []).filter(() => L.fits.cells === need.cells), g0 = pila(need.cells, need.mAh).g, b = F.bal; let best = null, m = 0, s = 0; if (!fit.length) return pila(need.cells, need.mAh); for (const [g, x] of b.parts) { m += g; s += g * x; }
  for (const [mAh, x] of fit) { const p = pila(need.cells, mAh); if (E.P && E.P / (3.7 * need.cells * 0.9) > 30 * mAh / 1000) continue; if (p.g > 1.9 * g0) continue; const all = m + p.g, want = (all * b.cg - s) / p.g, at = Math.abs(want - F.battX) < 1 || (x - want) * (x - F.battX) >= 0 ? x : clamp(want, Math.min(x, F.battX), Math.max(x, F.battX)), got = (s + p.g * at) / all, lead = got > (b.cg + b.cgMax) / 2 ? all * (got - b.cg) / Math.max(20, b.cg - b.x0) : got < b.cgMin ? all * (b.cg - got) / Math.max(20, b.x1 - b.cg) : 0, cost = lead + 0.5 * Math.abs(p.g - g0) + (mAh < need.mAh ? 0.5 * (g0 - p.g) : 0); if (!best || cost < best.cost) best = { cost, p }; }
  return best ? best.p : pila(need.cells, fit[fit.length - 1][0]);
}
export function equip(tw, C0, L = null, F = null) {
  const C = norm(C0, tw.M), d = tw.design; let E = F ? F.E : L ? account(tw, L, C, null).E : gear(tw, d, +d.mass.target_g, C, null); const m = C.motor, lay = tw.engine;
  const kind = m.kind || (E.edf ? 'edf' : lay === 'none' ? 'none' : 'prop'), where = m.where || (kind === 'edf' || lay === 'twin' || lay === 'quad' ? 'pods' : lay === 'pusher' ? 'tail' : kind === 'none' ? null : 'nose');
  if (F && !(C.batt && C.batt.cells)) E = { ...E, batt: choose(E, L, F) };
  return { motor: { kind, where, d: m.d || (E.edf && E.wantD) || null, g: E.motor_g, thrust: E.thrust, n: E.nm }, batt: { cells: E.batt.cells, mAh: E.batt.mAh, l: E.batt.len, w: E.batt.w, h: E.batt.h, g: E.batt.g }, battX: (C.batt && C.batt.x) || (F ? F.battX : tw.x0), servo: { ...SERVO[E.servo] } };
}
const ROJO = ['vmin', 'tw', 'lead', 'balance', 'nomotor', 'noelev', 'loose'];
export function fly(tw, L, masas = null, C0 = null) {
  if (L.no) return { level: 'red', why: [L.no], g: 0, load: 0, vmin: 0, tw: 0, cg: [0, 0, 0], battX: 0, lead: 0, leadX: null, est: true };
  const C = C0 ? norm(C0, tw.M) : L.C, B = account(tw, L, C, masas), v = B.st.stall_kmh, why = [], n = (k) => L.notes.some((q) => q.k === k), none = L.motor.kind === 'none', t = none ? 0 : B.E.thrust / B.g, J = strength(L, B.g);
  if (v > VMAX) why.push('vmin'); if (none && C.motor.kind !== 'none') why.push('nomotor'); else if (!none && t < 0.35) why.push('tw'); if (B.lead > 0.1 * B.g) why.push('lead'); if (!L.hatch || !L.batt || !L.batt.ok) why.push('balance'); if (n('noelev') || L.notes.some((q) => q.k === 'nohinge' && /htail|canard|tandem/.test(q.s))) why.push('noelev'); if (n('loose')) why.push('loose');
  if (v > VFAST && v <= VMAX) why.push('fast'); if (B.lead > 0.5 && B.lead <= 0.1 * B.g) why.push('ballast'); if (B.E.edf && t >= 0.35 && t < 0.55) why.push('thrust'); if (n('spar_short') || n('nospar')) why.push('spar');
  const r = (x) => Math.round(x * 10) / 10; return { level: why.some((k) => ROJO.includes(k)) ? 'red' : why.length ? 'amb' : 'ok', why, g: B.g, load: r(B.st.loading), area: r(B.st.S_dm2), vmin: r(v), tw: Math.round(t * 100) / 100, cg: [r(B.cgMin), r(B.cg), r(B.cgMax)], got: r(B.got), battX: r(B.want), lead: Math.round(B.lead), leadX: B.leadX === null ? null : r(B.leadX), est: B.est, made: Math.round(B.made), minutes: B.E.minutes, joint: J, E: B.E, bal: B.bal, parts: Object.fromEntries(pieces(L, masas).map((p) => [p.id, Math.round(p.m * 10) / 10])) };
}
/* cuántas veces su peso aguanta la unión del ala: el tubo (carbono, 1 mm de pared; macizo hasta 3 mm) a ras del cuerpo y la cuna (PLA macizo) en el centro. Sólo cuenta, sin ensayo */
export function strength(L, g) {
  const out = [], S = L.joints.reduce((a, j) => a + j.half, 0) || 1; for (const j of L.joints) {
    const W = g / 1000 * 9.81 * j.half / S / 2, y = 0.424 * j.half, D = j.d, di = D <= 3 ? 0 : D - 2, Zt = Math.PI * (D ** 4 - di ** 4) / (32 * D), tube = 500 * Zt / (W * Math.max(5, y - j.root)), cr = j.kind === 'cradle' ? 30 * j.b * j.h * j.h / 6 / (W * y) : Infinity, bear = j.kind === 'cradle' && j.grip ? 25 * D * j.grip ** 2 / 6 / (W * y) : Infinity, all = j.kind === 'stub' ? 0 : Math.min(tube, cr, bear);      // bear: lo que el tubo aprieta contra las paredes de la cuna
    out.push({ s: j.s, kind: j.kind, d: D, tube: Math.round(tube * 10) / 10, cradle: Number.isFinite(cr) ? Math.round(Math.min(cr, bear) * 10) / 10 : null, g: Math.round(all * 10) / 10, glue: all < 3 });
  } return out;
}
/* equipo → plano → equilibrio → plano con la batería en su sitio. ask(C, eq) → L (o promesa) */
export async function settle(tw0, C0, ask, on = () => {}) {
  const C = norm(C0, tw0.M); let tw = await same(tw0, C, null), eq = equip(tw, C), L = await ask(C, eq); if (L.no) return { tw, eq, L, F: fly(tw, L) }; tw = await same(tw, C, L); let F = fly(tw, L, null, C); on({ tw, L, F });
  for (let i = 0; i < 2; i++) { const e = equip(tw, C, L, F), moved = Math.abs((e.battX ?? 0) - (L.batt ? L.batt.want : 0)) > 3, b = e.batt, o = L.batt || {}, other = b.g !== o.g || b.l !== o.l || (e.motor.kind === 'edf' && L.motor.kind === 'edf' && e.motor.d !== L.motor.d); if (!moved && !other) break; eq = e; L = await ask(C, eq); tw = await same(tw, C, L); F = fly(tw, L, null, C); }
  return { tw, eq, L, F };
}

/* ------------------------------------------------------------------ qué cambiar para que vuele mejor */
/* el plano a otro tamaño sin volver a hacerlo: sólo para comparar */
function scaled(L, C, k, base) {
  const s2 = k * k, q = (o, f) => Object.fromEntries(Object.entries(o).map(([i, v]) => [i, v * f])), up = (v) => v * k, room = Math.max(0, ...L.fits.edf), big = [70, 64, 50, 40, 30].filter((d) => d <= room * k + 0.5);
  return { ...L, C, area: q(L.area, s2), vol: Object.fromEntries(Object.entries(L.vol).map(([i, v]) => [i, v.map((e) => e * s2)])), acg: q(L.acg, k), solid: q(L.solid, s2), lo: L.lo.map(up), hi: L.hi.map(up), servos: L.servos.map((s) => ({ ...s, x: s.x * k })), motors: L.motors.map((m) => ({ ...m, x: m.x * k })), motor: { ...L.motor, d: k === 1 ? C.motor.d || L.motor.d : C.motor.d || null }, batt: L.batt && { ...L.batt, x: base, ...(k === 1 ? {} : { mAh: null }) }, joints: L.joints.map((j) => ({ ...j, root: j.root * k, half: j.half * k, from: j.from, h: j.h, b: j.b, grip: j.grip * k })), fits: { ...L.fits, edf: k === 1 ? L.fits.edf : big, batt: k > 1 ? SIZES : L.fits.batt } };
}
export async function propose(tw, L, C0, F, masas = null) {
  if (L.no || F.level === 'ok') return []; const C = norm(C0, tw.M), out = [], fix = masas ? F.made / pieces(L, null).reduce((a, q) => a + q.m, 0) : 1, mult = (q) => new Map(pieces(q, null).map((p) => [p.id, { g: p.m * fix, x: p.x }])), base = L.batt ? L.batt.x : F.battX;
  const test = async (ch, k = 1, kind = '', over = null) => { const C2 = norm({ ...C, ...ch }, tw.M), slack = L.batt ? Math.abs(base - L.batt.want) < 6 : false, L2 = Object.assign(scaled(L, C2, k, base * k), over || {}), t2 = await twin(tw.M, tw.pos, C2, L2); if (slack) { const p = account(t2, L2, C2, mult(L2), null); L2.batt = { ...L2.batt, x: clamp(p.want, base * k - 25, base * k + 25) }; } else if (L2.batt && ch.batt && ch.batt.l) L2.batt = { ...L2.batt, x: base + (base > L.batt.want ? 1 : -1) * (ch.batt.l - L.batt.l) / 2 }; const F2 = fly(t2, L2, mult(L2), C2), gone = F.why.filter((w) => !F2.why.includes(w) && !(w === 'vmin' && F2.vmin > F.vmin - 1)), less = gone.some((w) => (w === 'fast' ? kind !== 'span' && F.vmin - F2.vmin >= 1 : w === 'ballast' ? F.lead >= 10 : true)), worse = F2.why.some((w) => ROJO.includes(w) && !F.why.includes(w)); if (!worse && (F.vmin - F2.vmin >= 2 || (less && F2.vmin < F.vmin + 1))) out.push({ C: C2, vmin: F2.vmin, level: F2.level, F: { ...F2, est: true }, kind, gain: F.vmin - F2.vmin }); await rest(); };
  if (C.wall > 0.84) await test({ wall: 0.84 }, 1, 'wall'); if (C.wall > 0.6) await test({ wall: 0.6 }, 1, 'wall'); if (C.mat !== 'lwpla') await test({ mat: 'lwpla' }, 1, 'mat');
  for (const k of [1.2, 1.5]) { const s = 10 * Math.round(C.span * k / 10); if (s <= 2500) await test({ span: s, batt: null, cuts: { body: null, wing: null } }, s / C.span, 'span'); }
  if (L.batt && L.fits.batt.length) { const E = F.E, list = L.fits.batt.filter((m) => m !== E.mAh && pila(E.cells, m).g > 0.45 * E.batt.g && pila(E.cells, m).g < 1.9 * E.batt.g && (!E.P || E.P / (3.7 * E.cells * 0.9) <= 30 * m / 1000)); for (const m of list) { const p = pila(E.cells, m); await test({ batt: { cells: E.cells, mAh: m, l: p.len, w: p.w, h: p.h, g: p.g, x: null } }, 1, 'batt'); } }
  if (F.why.includes('tw') || F.why.includes('thrust')) for (const d of L.fits.edf) if (d > (L.motor.d || 0)) await test({ motor: { ...C.motor, kind: 'edf', where: 'pods', d } }, 1, 'motor');
  if (L.motor.kind === 'edf' && (F.why.includes('tw') || F.why.includes('thrust'))) for (const w of ['nose', 'tail']) if (L.fits.where.includes(w)) await test({ motor: { kind: 'prop', where: w, d: null } }, 1, 'prop', { motor: { kind: 'prop', where: w, d: null }, motors: [{ kind: w === 'nose' ? 'nose' : 'pusher', d: 0, x: w === 'nose' ? L.nose + 10 : L.hi[0] - 0.12 * (L.hi[0] - L.lo[0]), y: 0, z: 0, side: 0 }], batt: L.batt && { ...L.batt, mAh: null } });
  if (!out.length && F.level === 'red' && C.wall > 0.6) for (const k of [1.2, 1.5, 1.8]) { const s = 10 * Math.round(C.span * k / 10); if (s <= 2500) await test({ wall: 0.6, span: s, batt: null, cuts: { body: null, wing: null } }, s / C.span, 'both'); }
  const rank = { ok: 0, amb: 1, red: 2 }; out.sort((a, b) => rank[a.level] - rank[b.level] || a.F.why.length - b.F.why.length || a.vmin - b.vmin); const seen = new Set(), best = []; for (const o of out) { if (seen.has(o.kind)) continue; seen.add(o.kind); best.push(o); if (best.length === 3) break; }
  if (F.why.includes('vmin') && best.every((o) => o.vmin > VMAX)) { const q = near(tw, F); if (q) { best.splice(2); best.unshift(q); } } return best;
}
/* ningún cambio lo salva: es la forma del ala (fina, plana, con la punta torcida hacia arriba). El avión parecido, con la misma planta y un ala que sostiene más, sí puede. design = para P.load */
function near(tw, F) {
  const d = G.clone(tw.design), w = flatTip(d.wing) || d.wing; d.wing = { ...w, airfoil: 'clarky-il', tip_airfoil: null, twist: Math.min(-2, +w.twist || 0) }; d.wing.spars = (d.wing.spars || []).map((s) => (['strip', 'printed'].includes(s.kind) || 0.117 * d.wing.tip_chord >= +s.d + 1.9 ? s : { ...s, kind: 'strip', d: 1.5 }));      /* (un tubo que no cabe en la punta, como pletina: si no, el taller lo recibe con un aviso) */ d.mass = { ...d.mass, target_g: Math.max(F.g, +d.mass.target_g || 0) }; const v = +G.stats(d).stall_kmh; return v > 0 && F.vmin - v >= 5 ? { near: true, C: null, design: d, vmin: Math.round(10 * v) / 10, level: v > VMAX ? 'red' : v > VFAST ? 'amb' : 'ok', F: { vmin: v, est: true, why: [] }, kind: 'near', gain: F.vmin - v } : null;
}
export { getAf as twinAf };
