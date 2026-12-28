// Taller de aviones RC — opciones de alas, colas y mandos: tipo de bisagra, larguero recto, servo a lo largo de la cuerda y estabilizador de una pieza.
// Sin DOM ni three.js. MISMAS cuentas que mech3d/aircraft_mandos.py: si cambias una, cambia la otra.
// Los mandos impresos llevan el frente redondo y la parte fija un canal a juego; en foamboard y balsa, nada de esto.
import { surf, chordAt, xleAt, baseZ, dihAt, dihKinks, secFrame, sectionRes, cutsOf, isOn, isV3, isFW, tailType, twinFins, surfNames, toWorld, isWingKind, SURF_KINDS, nodeTs, ctrlList, clamp } from './geom.js?v=3';
import { zAt } from './airfoil.js?v=2';
import { sparKindOf, hingeOpts, PIN_DS, controlsOf, servoOpts } from './controls.js?v=1';

export const HINGES = {
  auto: { label: 'Varilla', help: 'Lo normal: el alerón, redondo por delante, gira sobre una varilla que lo recorre entero. Donde no cabe, salen ranuras para bisagras de lámina.' },
  ca: { label: 'De lámina', help: 'Redondo por delante y con ranuras de 20 mm para bisagras finas de lámina. Se pegan con cianoacrilato fluido.' },
  tape: { label: 'Cinta', help: 'Frentes planos, con un bisel por abajo para que gire. Se cuelga con cinta por arriba.' },
};
export const HINGE_ORDER = ['auto', 'ca', 'tape'];
export const XC_MIN = 0.15, XC_MAX = 0.7;
const PIN_BORE = 0.25, PIN_WALL = 0.8, OUT_BORE = 0.4, NOSE_IN = 0.15, LIP = 0.8, SPARE = 50, U_ROOT = 26, OUT_WALL = 0.45, CA_L = 20, CA_W = 11.2, CA_MIN = 2.2, ROD_G = 1.6e-3, D2R = Math.PI / 180;
export const SLOT = 0.5;                                              // holgura entre la nariz del mando y el canal del ala (mm)
const isPrinted = (d) => !['foamboard', 'balsa'].includes(((d || {}).build || {}).method);
const roundKind = (d, c) => isPrinted(d) && c.hinge_kind !== 'tape';
const n1 = (v) => (Math.round(v * 10) / 10).toLocaleString('es-ES');

// ------------------------------------------------------------------ marco plano
const flat = (d, kind) => { const S = surf(d, kind); return S.simple ? S : { ...S, inc: 0, roll: 0, y0: 0, simple: !S.nodes && !S.vertical }; };
const T = (S, y) => clamp(y / S.L, 0, 1);
const point = (d, kind, S, y, f, getAf) => secFrame(S, T(S, y))(f, zAt(sectionRes(d, kind, T(S, y), getAf), f, 'mid'));
// punto (X, altura) de la estación y → [x desde el borde de ataque, altura en el perfil]
function local(S, y, X, h) {
  const t = T(S, y);
  if (S.vertical) return [X - xleAt(S, t), h];
  const c = chordAt(S, t), th = S.twist * t * D2R, dx = X - xleAt(S, t) - 0.25 * c, dz = h - baseZ(S, y);
  return [dx * Math.cos(th) - dz * Math.sin(th) + 0.25 * c, dx * Math.sin(th) + dz * Math.cos(th)];
}
// distancia (en vertical) de un punto a la piel más cercana
function room(d, kind, S, y, X, h, getAf) {
  const c = chordAt(S, T(S, y)), [x, z] = local(S, y, X, h), r = sectionRes(d, kind, T(S, y), getAf);
  return x > 0 && x < c ? Math.min(zAt(r, x / c, 'up') * c - z, z - zAt(r, x / c, 'lo') * c) : -1;
}
const has = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(+v);

// ------------------------------------------------------------------ estabilizador de una pieza
export function bedRoom(bed, w, up = true) {
  const [bx, by, bz] = bed; let m = Math.max(bx, by);
  for (let q = 0.5; q < 90; q += 0.5) { const c = Math.cos(q * D2R), s = Math.sin(q * D2R); m = Math.max(m, Math.min((bx - w * s) / c, (by - w * c) / s)); }
  return up ? Math.max(m, bz) : m;                                  // (de pie, sólo si la punta es plana)
}
/* ¿Puede ir en una pieza? {show, why, size, max}: show = tiene sentido ofrecerlo; why = null | 'diedro' | 'cama' */
export function onePieceInfo(d) {
  const h = d.htail || {}, t = tailType(d), P = Array.isArray(h.panels) ? h.panels : [];
  if (isFW(d) || !isOn(d, 'htail') || !((d.fuselage && d.fuselage.booms && d.fuselage.booms.on) || t === 'h' || t === 't') || t === 'v' || t === 'inv_v') return { show: false, why: 'cola' };
  const bed = ((d.print || {}).bed || [220, 220, 250]).map(Number), max = bedRoom(bed, Math.max(+h.root_chord, ...P.map((p) => +p.chord || 0)), t !== 'h'), size = +h.span;
  const why = Math.abs(+h.dihedral || 0) > 0.05 || P.some((p) => Math.abs(+p.dihedral || 0) > 0.05) ? 'diedro' : size > max ? 'cama' : null;
  return { show: true, why, size, max };
}
export const isOnePiece = (d) => !!(d.htail && d.htail.one_piece) && onePieceInfo(d).why === null;

// ------------------------------------------------------------------ larguero recto
export const isStraight = (d, kind, sp) => kind !== 'vtail' && (sp.line === 'straight' || (kind === 'htail' && isOnePiece(d)));
// cuánto por delante del eje acaba la parte fija (front0 de Python)
export function front0(d, kind, S, y, f, c, getAf) {
  const r = sectionRes(d, kind, T(S, y), getAf), gap = has(c.gap) ? +c.gap : 0.8;
  return roundKind(d, c) ? (zAt(r, f, 'up') - zAt(r, f, 'lo')) * chordAt(S, T(S, y)) / 2 + SLOT : gap / 2;
}
function confCtrls(d, kind) {
  const p = d[kind];
  if (!isWingKind(kind)) { const e = p.elevator; return e && e.on ? [{ a: 0, b: 1, h: () => +e.hinge, c: e }] : []; }
  const L = kind === 'wing' ? controlsOf(d) : Array.isArray(p.controls) ? p.controls : p.ailerons && p.ailerons.on ? [p.ailerons] : [];
  return L.filter((c) => c && c.type !== 'spoiler').map((c) => ({ a: +c.start, b: +c.end, h: (ch) => (c.chord_mm ? 1 - c.chord_mm / ch : +c.hinge), c }));
}
const memo = new Map();
/* Larguero recto: X constante desde el centro, siguiendo el diedro. → {y: alcance, A, B} (marco plano) */
export function sparLine(d, kind, sp, getAf) {
  const s = d[kind], af = getAf(s.airfoil), key = JSON.stringify([kind, sp, s, (d.print || {}).clear, d.winglets && d.winglets.on, kind === 'htail' ? [d.tail, d.vtail && d.vtail.z, d.vtail && d.vtail.height] : 0, isFW(d)]);
  let m = memo.get(key);
  if (!m || m.af !== af) { if (memo.size > 80) memo.clear(); m = { af, v: line0(d, kind, sp, getAf) }; memo.set(key, m); }
  return m.v;
}
function line0(d, kind, sp, getAf) {
  const S = flat(d, kind), L = S.L, st = d[kind].structure || {}, wall = +st.wall || 0.8, clear = has((d.print || {}).clear) ? +d.print.clear : 0.2, sk = sparKindOf(sp);
  const r = sk === 'printed' ? 0 : ((sk === 'strip' ? Math.max(+sp.d, +sp.h || 0) : +sp.d || 6) + clear) / 2, pos = +sp.pos;
  const A = point(d, kind, S, 0, pos, getAf), k = Math.tan(dihAt(S, Math.min(1, L)) * D2R), ct = confCtrls(d, kind);
  const lim = Math.min(clamp(has(sp.end) ? +sp.end : 1, 0.05, 1) * L, ...dihKinks(d, kind));
  let ok = 0;
  for (let y = 0; y <= lim + 1e-9; y += 1) {
    const c = chordAt(S, T(S, y)), [x, z] = local(S, y, A[0], A[2] + y * k), f = x / c;
    if (!(f >= 0.08 && f <= 0.7)) break;
    const R = sectionRes(d, kind, T(S, y), getAf);
    if (Math.min(zAt(R, f, 'up') * c - z, z - zAt(R, f, 'lo') * c) < r + 1.2 + wall / 2) break;
    if (ct.some((q) => q.a * L - 5 <= y && y <= q.b * L + 5 && x + r + 2 + front0(d, kind, S, y, q.h(c), q.c, getAf) > q.h(c) * c)) break;
    ok = y;
  }
  const y = ok > lim - 1 ? lim : ok;
  return { y, A, B: [A[0], y, A[2] + y * k] };
}
/* Un larguero que va muy atrás acaba antes de tocar el canal de un mando de frente redondo (spar_stop de Python). → [hasta dónde, B] */
export function sparStop(d, kind, A, B, a, sb, r, getAf) {
  const ct = confCtrls(d, kind).filter((q) => roundKind(d, q.c)); if (!ct.length || sb - a < 1) return [sb, B];
  const S = flat(d, kind), L = S.L, at = (y) => [0, 1, 2].map((k) => A[k] + (B[k] - A[k]) * (y - a) / (sb - a)); let ok = a;
  for (let i = 0; i <= 60; i++) {
    const y = a + (sb - a) * i / 60, P = at(y), [x] = S.vertical ? [P[0] - xleAt(S, T(S, y))] : local(S, y, P[0], P[2]), c = chordAt(S, T(S, y));
    if (ct.some((q) => q.a * L - 3 <= y && y <= q.b * L + 3 && x + r + 1.2 + front0(d, kind, S, y, q.h(c), q.c, getAf) > q.h(c) * c)) return [ok, at(ok)];
    ok = y;
  }
  return [sb, B];
}
// ¿cruza de lado a lado en un solo tubo?
export const sparThrough = (d, kind, sp) => { const S = surf(d, kind); return isStraight(d, kind, sp) && !S.roll && Math.abs(dihAt(S, Math.min(1, S.L))) <= 0.5; };

// ------------------------------------------------------------------ servo a lo largo de la cuerda
/* walls: [[X de delante, X de atrás] que ocupa cada larguero con su pared]; Xb = tope de atrás. → {Xb, moved, why} o null */
export function servoBay(S, walls, ss, xc, y, Ws, Xb) {
  const lo = Math.max(...ss.map((s) => xleAt(S, T(S, s)) + 0.12 * chordAt(S, T(S, s)))), free = [];
  let a = lo;
  for (const [p, q] of walls.slice().sort((m, n) => m[0] - n[0])) if (p < Xb) { free.push([a, p, 'larguero']); a = Math.max(a, q); }
  free.push([a, Xb, 'bisagra']);
  const want = xleAt(S, T(S, y)) + xc * chordAt(S, T(S, y));
  let best = null;
  free.forEach(([p, q, why], i) => {
    if (q - p < Ws) return;
    const x = Math.min(Math.max(want, p + Ws / 2), q - Ws / 2), m = Math.abs(x - want);
    if (!best || m < best.moved - 1e-9) best = { Xb: x + Ws / 2, moved: m, why: x < want ? why : i ? 'larguero' : 'borde de ataque' };
  });
  return best;
}

// Con los servos ya puestos (d.radio) el sitio se guarda en el hueco del mando y en el servo: lo que se toca en un panel se copia al otro (si no, el cambio
// se perdía al hacer las piezas, porque ahí manda el servo: attach de radio_links.py). v = null: automático
const mandoDe = (d, s) => { const l = ((d.radio || {}).links || []).find((q) => q.id === (s.links || [])[0]), [k, id] = String((l || {}).control || '').split('.'), w = d[k] || {}; return (Array.isArray(w.controls) ? w.controls.find((c) => c.id === id) : w[id]) || null; };
/* el servo de un mando tal como se va a cortar: el puesto en «Servos y mandos» si lo hay (attach de radio_links.py: el lado izquierdo es el espejo del derecho) o el hueco que pide el mando */
export function servoPuesto(d, kind, c) {
  const r = d.radio, on = r && typeof r === 'object' && r.on !== false && Array.isArray(r.servos) && r.servos.length; if (!on) return c.servo;
  const id = !isWingKind(kind) || Array.isArray((d[kind] || {}).controls) ? c.id : isFW(d) ? 'elevons' : 'ailerons';
  for (const s of r.servos) {
    if (s.mount === 'fuselage' || !(s.links || []).length) continue; const q = String(((r.links || []).find((l) => l.id === s.links[0]) || {}).control || '').split('.');
    if (q[0] !== kind || q[1] !== id || q[2] === 'L') continue;
    const o = c.servo || {}; return { on: true, size: s.type, at: Number.isFinite(+s.at) && s.at !== null ? clamp(+s.at, 0, 1) : 0.5, bay: true, ...servoOpts({ ...s, xc: s.xc ?? o.xc }) };
  }
  return c.servo;
}
const ponXc = (o, v) => { if (v == null) delete o.xc; else o.xc = v; };
export function xcEnServos(d, path) {
  const c = path.split('.').reduce((o, k) => (o || {})[k], d); if (!c || !c.servo) return;
  for (const s of (d.radio || {}).servos || []) if (s.mount !== 'fuselage' && mandoDe(d, s) === c) ponXc(s, c.servo.xc);
}
export function xcEnMando(d, id, v) { const s = ((d.radio || {}).servos || []).find((q) => q.id === id), c = s && mandoDe(d, s); if (c && c.servo) ponXc(c.servo, v); }
export function xcDe(d, s) { const c = s.xc == null ? mandoDe(d, s) : s; return ((c && c.servo) || s).xc ?? null; }

// ------------------------------------------------------------------ bisagras
// distancia (mm de X) del eje de la bisagra al fondo del canal de la parte fija (o al corte plano), en la fracción t de la envergadura
export const front = (c, t) => (c.rnd ? (c.rnd.R(t) + c.rnd.slot) / c.rnd.cos : c.gap / 2);
const interp = (X, Y) => (x) => { if (x <= X[0]) return Y[0]; for (let i = 1; i < X.length; i++) if (x <= X[i]) return Y[i - 1] + (Y[i] - Y[i - 1]) * (x - X[i - 1]) / Math.max(X[i] - X[i - 1], 1e-9); return Y[Y.length - 1]; };
// los puntos justos de una línea quebrada (_fewer de Python)
function fewer(P, tol) {
  const a = P[0], b = P[P.length - 1], D = P.map(([s, r]) => Math.abs(r - (a[1] + (b[1] - a[1]) * (s - a[0]) / Math.max(b[0] - a[0], 1e-9)))), k = D.indexOf(Math.max(...D));
  return D[k] <= tol ? [a, b] : [...fewer(P.slice(0, k + 1), tol).slice(0, -1), ...fewer(P.slice(k), tol)];
}
const linsp = (a, b, n) => Array.from({ length: n }, (_, i) => a + (b - a) * i / (n - 1));
// reparto de orejas o láminas entre a y b (_stations de Python)
function stations(a, b, end, step, half, bad) {
  let n = Math.max(2, Math.ceil((b - a) / step) + 1), lo = a + end, hi = b - end; const out = [];
  if (hi - lo < 2 * half + 4) { n = 1; lo = hi = 0.5 * (a + b); }
  for (let i = 0; i < n; i++) {
    const s0 = lo + (hi - lo) * i / Math.max(n - 1, 1);
    for (let k = 0; k <= 120; k++) {
      const q = s0 + Math.floor((k + 1) / 2) * (k % 2 ? 1 : -1);
      if (lo - 1e-6 <= q && q <= hi + 1e-6 && bad.every(([p, r]) => !(p - half < q && q < r + half)) && out.every((v) => Math.abs(q - v) >= 2 * half + 4)) { out.push(q); break; }
    }
  }
  return out;
}
/* Deja en cada mando impreso su frente redondo c.rnd {R(t), xl(t), slot, cos} y c.pin {d, R, T, way, A, B, ears}, c.ca o nada (cinta), y en c.hinge_note lo que haya que
   contar. En foamboard y balsa no toca nada. (prepare de Python) */
export function prepHinges(d, kind, list, getAf) {
  if (!isPrinted(d) || !list.some((c) => c.te)) return list;
  const w = d[kind], S = surf(d, kind), afs = [w.airfoil, w.tip_airfoil].map((a) => a && getAf(a));      // (se pide muchas veces por cambio y la cuenta de los labios cuesta unos milisegundos)
  const key = JSON.stringify([kind, w, d.tail, d.type, cutsOf(d, kind), isV3(d), S.x, S.z, S.y0, S.L, S.roll, S.inc, list.map((c) => [c.sa, c.sb, c.gap, c.hinge, c.chord_mm, c.hinge_kind, c.pin_d, c.te, c.type])]);
  let m = made.get(key);
  if (!m || m.afs.some((a, i) => a !== afs[i])) {
    prep(d, kind, list, getAf); if (made.size > 60) made.clear();
    made.set(key, { afs, v: list.map(({ rnd, pin, ca, tape, hinge_note }) => ({ rnd, pin, ca, tape, hinge_note })) });
  } else m.v.forEach((v, i) => { for (const k in v) if (v[k] !== undefined) list[i][k] = v[k]; });
  return list;
}
const made = new Map();
function prep(d, kind, list, getAf) {
  for (const c of list) {
    if (!c.te || c.hinge_kind === 'tape') continue;
    const S = flat(d, kind), L = S.L, sa = c.sa, sb = Math.min(c.sb, L), se = Math.max(c.sb, sa + 1), ih = S.vertical ? 1 : 2;
    const fr = (y) => (c.chord_mm ? 1 - c.chord_mm / chordAt(S, T(S, y)) : c.hinge), P0 = point(d, kind, S, sa, fr(sa), getAf), P1 = point(d, kind, S, se, fr(se), getAf);
    const u0 = S.vertical && !isV3(d) ? S.z : 0, ax = (y) => { const u = (y - sa - u0) / (se - sa);      // (en los planos clásicos el servidor dibuja la bisagra de la deriva un poco adelantada)
      return [P0[0] + (P1[0] - P0[0]) * u, P0[ih] + (P1[ih] - P0[ih]) * u]; };
    const sides = (y, dx) => { const [X, h] = ax(y), ch = chordAt(S, T(S, y)), [x, z] = local(S, y, X + dx, h), q = sectionRes(d, kind, T(S, y), getAf); return x > 0 && x < ch ? [zAt(q, x / ch, 'up') * ch - z, z - zAt(q, x / ch, 'lo') * ch] : null; };
    const rm = (y) => { const q = sides(y, 0); return q ? Math.min(...q) : -1; };
    const sl = (P1[0] - P0[0]) / (se - sa), cos = 1 / Math.sqrt(1 + sl * sl), dz = (P1[ih] - P0[ih]) / (se - sa), nz = Math.max(0.5, 1 / Math.sqrt(1 + dz * dz));
    // ---- frente redondo
    let Y = linsp(sa, sb, 9); if (S.nodes) Y = [...Y, ...nodeTs(S).map((t) => t * L).filter((y) => y > sa + 0.3 && y < sb - 0.3 && Y.every((q) => Math.abs(q - y) > 0.5))].sort((a, b) => a - b);
    let R = Y.map((y) => Math.max(rm(y) * nz - NOSE_IN, 0.35)); const a0 = R[0], a1 = R[R.length - 1], lin = (y) => a0 + (a1 - a0) * (y - sa) / Math.max(sb - sa, 1e-6);
    if (Math.max(...Y.map((y, i) => Math.abs(R[i] - lin(y)))) < 0.06) { const k = Math.min(...Y.map((y, i) => R[i] / lin(y))); Y = [Y[0], Y[Y.length - 1]]; R = [a0 * k, a1 * k]; }
    else { const Q = fewer(Y.map((y, i) => [y, R[i]]), 0.1); Y = Q.map((q) => q[0]); R = Q.map((q) => q[1]); }
    const lip = (y, Rc, top) => {                                         // dónde acaban los labios que tapan la ranura
      let xl = Rc; const a = top * D2R;
      for (let x = 0; x < Rc; x += 0.1) { const q = sides(y, -x / cos); if (q && Math.min(...q) * nz - Math.sqrt(Math.max(Rc * Rc - x * x, 0)) >= LIP) { xl = x; break; } }
      for (let x = 0; x < 4 * Rc; x += 0.25) { const q = sides(y, x / cos); if (!q) break; for (const v of q) { const h = Math.max(v, 0) * nz; if (Math.hypot(x, h) > Rc - 0.2) xl = Math.max(xl, h * Math.sin(a) - x * Math.cos(a) + 0.3); } }
      return Math.min(xl, Rc);
    };
    const lips = (top) => {
      const Q = Y.map((y, i) => lip(y, R[i] + SLOT, top)); if (Y.length > 2) return Q;
      const m = Math.max(0, ...[0.25, 0.5, 0.75].map((u) => lip(sa + (sb - sa) * u, R[0] + (R[1] - R[0]) * u + SLOT, top) - (Q[0] + (Q[1] - Q[0]) * u))); return Q.map((x, i) => Math.min(x + m, R[i] + SLOT));
    };
    const far = c.type === 'flap' || c.type === 'flaperon' ? 40 : ['rudder', 'elevon'].includes(c.type) || (kind === 'htail' && surf(d, kind).roll) ? 30 : 25;
    let X = lips(SPARE); if (Math.max(...X.map((x, i) => x / (R[i] + SLOT))) > 0.8) { const Q = lips(far + 6); if (Math.max(...X.map((x, i) => x - Q[i])) > 0.5) X = Q; }      // (planta curva: la piel se aparta del eje por un lado)
    const fR = interp(Y, R), fX = interp(Y, X), Rm = Math.max(...R);
    c.rnd = { R: (t) => fR(t * L), xl: (t) => fX(t * L), slot: SLOT, cos, x: (P0[0] + P1[0]) / 2, len: (sb - sa) / cos };
    // ---- la varilla, si cabe y hay por dónde meterla
    const Y25 = linsp(sa, sb, 25), Tk = Y25.map((y) => 2 * rm(y)), Tm = Math.min(...Tk), auto = c.hinge_kind !== 'pin', want = auto ? 2 : c.pin_d || 2, need = (q) => q + PIN_BORE + 2 * PIN_WALL + 2 * NOSE_IN;
    const kf = Math.tan((45 + Math.min(Math.abs(Math.atan(sl)) / D2R, 20)) * D2R);      // (flare de Python: cuánto se ensanchan orejas y huecos)
    const cuts = cutsOf(d, kind), tip = Math.min(L, ...cuts.filter((q) => q >= sb - 0.5)), root = Math.max(0, ...cuts.filter((q) => q <= sa + 0.5)), near = cuts.filter((q) => q > sa - 40 && q < sb + 40);
    const others = list.filter((q) => q !== c && q.te).map((q) => [q.sa - q.gap, q.sb + q.gap]), u = (kind === 'htail' || c.group === 'elevator') && !surf(d, kind).roll, keep = u ? Math.min(U_ROOT, 0.3 * (sb - sa)) : 0;      // (keep: sitio del alambre que une las dos mitades)
    // por dónde se mete (_pin_way de Python): por la punta siempre que se pueda; un elevador, sólo por ahí: en el centro va, por el mismo eje, el alambre que une las dos mitades
    const plug = ((d.print || {}).tenon_len ?? 12) + 4;
    let open = null;                                                      // desde dónde va abierto el agujero, en una punta que se afila
    const free = (a, b) => !others.some(([p, q]) => p < b - 0.6 && q > a + 0.6), wayOf = (dd, end) => {
      const r = (dd + OUT_BORE) / 2; open = null;
      if (end >= sb && (tip - sb < 0.6 || free(sb, tip))) {
        let out = null; if (tip - sb >= 0.6) for (let y = sb; y < tip + 0.01; y += 1) if (rm(y) < r + OUT_WALL) { out = y; break; }
        if (out === null || (tip >= L - 0.5 && out - sb >= Math.max(4, 0.25 * (tip - sb)))) { open = out; return 'tip'; }
      }
      if (u) return null;
      if (sa - root < 0.6 || (free(root, sa) && Math.min(...linsp(root, sa, 7).map(rm)) >= r + 0.6)) return 'root';
      return cuts.some((q) => q >= sa + 41 && q <= Math.min(sb, end) - 41) ? 'cut' : null;      // (…o por el corte, antes de juntar los dos trozos)
    };
    let why = null, best = null; const thin = `la bisagra mide ${n1(Tm)} mm de grueso y la varilla más fina pide ${n1(need(PIN_DS[0]))}`;
    for (const dd of c.hinge_kind === 'ca' ? [] : PIN_DS.filter((q) => q <= want).reverse()) {
      if (Tk[0] < need(dd)) { why = why || thin; continue; }
      const k = Tk.findIndex((q) => q < need(dd)), end = k < 0 || Math.min(...Tk.slice(k)) >= need(dd) - 0.4 ? sb : Y25[k] - (sb - sa) / 24;      // (si sólo faltan un par de décimas, sigue hasta el final con 0,6 mm de pared)
      if (end - sa < 0.6 * (sb - sa)) { why = why || thin; continue; }
      const way = wayOf(dd, end);
      if (!way) { why = u ? 'la varilla no se puede meter por la punta y por el centro estorba al alambre que une las dos mitades' : 'no hay por dónde meter la varilla'; continue; }
      const half = 3 + 0.4 + (dd / 2 + PIN_WALL + 0.6 + Rm) * kf + 4, ears = stations(sa + keep, end, half, 110, 0, near.map((q) => [q - half, q + half]));
      if (ears.length < 2) { why = 'es demasiado corto para una varilla'; continue; }
      const g = c.gap / 2, ends = [sa + keep + (keep ? 1 : g + 1), end >= sb ? sb - (sb >= L - 0.5 ? 0.5 : g + 0.5) : end - 1];
      if (way === 'tip' && sb < L - 0.5 && tip - sb >= 0.6) ends[1] = Math.max(ends[1], tip < L - 0.5 ? tip - plug : open === null ? tip - 0.5 : Math.min(open + 3, tip - 0.5));      // llega hasta donde asoma, en la parte fija: ahí se pega
      if (way === 'root' && sa - root >= 0.6) ends[0] = Math.min(ends[0], root + plug);      // (en una junta, sin llegar a donde entran la espiga o la llave)
      const pts = ends.map((y) => { const [x, h] = ax(y); return S.vertical ? [x, h, S.z + y] : [x, y, h]; });
      const q = { d: dd, T: Tm, way, A: pts[0], B: pts[1], ears };
      if (way === 'tip' || !auto) { best = q; break; }
      best = best || q; if (dd <= 1.5) break;                             // (de serie, mejor una de 1,5 que entre por la punta que una de 2 que no)
    }
    if (best) {
      c.pin = best;
      if (!auto && best.d < want) c.hinge_note = `La varilla de ${n1(want)} mm no cabe en la bisagra (${n1(Tm)} mm de grueso): se usa la de ${n1(best.d)} mm.`;
      continue;
    }
    // ---- si no, bisagras de lámina en el eje; y si ni eso, cinta
    const da = (far + 3) * D2R, ce = 0.4 + Math.max(CA_W, CA_W + 1.2 * (1 - kf) + kf * ((Rm + SLOT) * (1 - Math.cos(da)) + Math.min(2.2, Rm + 0.1) * Math.sin(da) - 1.2)) + (1 + Rm) * kf + 2, bad = near.map((q) => [q - ce + CA_L / 2, q + ce - CA_L / 2]); let a = null;
    for (let y = sa; y < sb + 0.99; y += 1) { const lo = 2 * rm(Math.min(y, sb)) < CA_MIN; if (lo && a === null) a = y; if (a !== null && (!lo || y >= sb - 0.01)) { bad.push([a, y]); a = null; } }
    if (a !== null) bad.push([a, sb]);
    if (u && sb - sa > 110) bad.push([sa - 99, sa + U_ROOT]);
    const at = stations(sa, sb, ce, 90, CA_L / 2, bad), W = why ? why[0].toUpperCase() + why.slice(1) : '';
    if (at.length > 1 || (at.length && sb - sa < 110)) { c.ca = { s: at }; if (why) c.hinge_note = `${W}: lleva bisagras de lámina.`; }
    else { const top = far; c.tape = true; c.rnd.slot = Math.max(SLOT, 2 * (Rm + NOSE_IN) * Math.sin((top + 3) / 2 * D2R) + 0.15); c.hinge_note = `${W || 'Es muy fino'}: se queda con cinta.`; }
  }
  return list;
}
// varillas de pasador que hay que comprar (no se imprimen), en el mundo: [{kind:'rod', name, d, length, p0, p1, side}]
export function hingeRods(d, kind, list) {
  const S = surf(d, kind), W = (p) => (S.simple ? p : toWorld(S, p[0], p[1], p[2])), out = [], two = kind !== 'vtail' || twinFins(d);
  for (const c of list) if (c.pin) for (const sg of two ? [1, -1] : [1]) {
    const m = (p) => { const q = W(p); return [q[0], sg * q[1], q[2]]; }, p0 = m(c.pin.A), p1 = m(c.pin.B), length = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]);
    out.push({ kind: 'rod', name: `Varilla de la bisagra Ø${c.pin.d.toLocaleString('es-ES')} × ${Math.round(length)} mm (${c.label.toLowerCase()})`, m: Math.PI * c.pin.d ** 2 / 4 * length * ROD_G, d: c.pin.d, length, p0, p1, side: two ? sg : 0, pos: c.hinge });
  }
  return out;
}
// lo que pesan y dónde (rod_items de Python): [[g, X]]
export const rodItems = (d, getAf) => (isPrinted(d) ? SURF_KINDS.filter((k) => isOn(d, k)).flatMap((k) => hingeRods(d, k, ctrlList(d, k, getAf)).map((r) => [r.m, (r.p0[0] + r.p1[0]) / 2])) : []);
// lo que pesan de más el frente redondo, el canal y las orejas, para la estimación de antes de hacer las piezas: [{k, m, x}] (medido en las piezas de verdad: 4,7 × radio mm² de plástico)
export const frentes = (d, getAf, rho) => (isPrinted(d) ? SURF_KINDS.filter((k) => isOn(d, k)).flatMap((k) => ctrlList(d, k, getAf).filter((c) => c.rnd).map((c) => ({ k, m: (k !== 'vtail' || twinFins(d) ? 2 : 1) * 4.7 * (c.rnd.R(c.sa / surf(d, k).L) + c.rnd.R(c.sb / surf(d, k).L)) / 2 * c.rnd.len * rho, x: c.rnd.x }))) : []);
// lo mismo, resumido para «Qué comprar»: {pin: {Ø: [largos]}, ca: cuántas}
export function hingeBuy(d, ctrlsOf) {
  const out = { pin: {}, ca: 0 };
  for (const kind of SURF_KINDS) if (isOn(d, kind)) {
    const L = ctrlsOf(d, kind), two = kind !== 'vtail' || twinFins(d) ? 2 : 1;
    for (const r of hingeRods(d, kind, L)) (out.pin[r.d] = out.pin[r.d] || []).push(Math.ceil(r.length));
    for (const c of L) if (c.ca) out.ca += two * c.ca.s.length;
  }
  return out;
}
export { hingeOpts };
