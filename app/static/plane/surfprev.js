// Taller de aviones RC — vista previa de las superficies (ala, cola horizontal, deriva) con VARIOS mandos (wing.controls:
// alerón, flap, flaperón, elevón y spoiler, cada uno con su color), huecos de servo y los cuatro tipos de refuerzo:
// macizo, piel + costillas, esqueleto (sin piel: costillas con el contorno del perfil + bordes + largueros) y geodésico (celosía ±45°).
// Anexo 3 §A (lado página). Sin DOM ni three.js. geom.js llama a previewSurface() desde buildPreview() con sus utilidades
// (H = {newBuf, finish, surfLoft, shellMass, keyLoft, rho, clear, P}); prevfeat.js usa servoFeatures() y latticeRibs().
import { surf, chordAt, xleAt, surfPoint, secFrame, toWorld, baseZ, dihAt, nodeTs, sectionRes, segmentsOf, cutsOf, ribStations, tenonExtra, segNames, AXIS, isFW, isWingKind, runsOf, runAt, roleOf, isV3, tailLink, instancesOf, surfNames, clamp, ctrlList } from './geom.js?v=3';
import { zAt, cosineXs, areaBetween } from './airfoil.js?v=2';
import { motorInfo } from './tailless.js?v=2';
import { edfData } from './bodygeo.js?v=1';
import { twinY } from './twin.js?v=1';
import { servoPocketSize, servoT, sparKindOf, SPOILER_W, CTRL_TYPES } from './controls.js?v=1';
import { front, servoBay, servoPuesto, isStraight, sparLine, isOnePiece } from './mandos.js?v=1';

const EDGE_LE = 4, LID_T = 1.6;                  // larguerito del esqueleto (mm) y grosor de la tapa del spoiler (como el servidor)
const SQ2 = Math.SQRT2;
const MODES = new Set(['solid', 'shell', 'skeleton', 'geodesic']);
const modeOf = (s) => { const m = ((s && s.structure) || {}).mode; return MODES.has(m) ? m : 'solid'; };
const nf = (v, dec = 1) => (Math.round(v * 10 ** dec) / 10 ** dec).toLocaleString('es-ES');

// ------------------------------------------------------------------ utilidades de malla
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => { const l = Math.hypot(a[0], a[1], a[2]); return l > 1e-9 ? [a[0] / l, a[1] / l, a[2] / l] : null; };
const lerp3 = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
const dist3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

class Buf {
  constructor() { this.v = []; this.i = []; }
  get n() { return this.v.length / 3; }
  grid(rows) {
    const base = this.n, R = rows.length, C = rows[0].length;
    if (R < 2 || C < 2) return;
    for (const r of rows) for (const p of r) this.v.push(p[0], p[1], p[2]);
    for (let r = 0; r < R - 1; r++) for (let c = 0; c < C - 1; c++) { const a = base + r * C + c, b = a + 1, e = a + C, f = e + 1; this.i.push(a, e, b, b, e, f); }
  }
  fan(center, ring) {
    const base = this.n;
    this.v.push(center[0], center[1], center[2]);
    for (const p of ring) this.v.push(p[0], p[1], p[2]);
    for (let k = 0; k < ring.length - 1; k++) this.i.push(base, base + 1 + k, base + 2 + k);
  }
  get empty() { return !this.i.length; }
  mesh() { return { v: this.v, i: this.i }; }
}
// cilindro cerrado de p0 a p1
export function tube(buf, p0, p1, r, n = 16) {
  const a = unit(sub(p1, p0));
  if (!a || !(r > 0)) return;
  const h = Math.abs(a[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], u = unit(cross(a, h)), w = cross(a, u);
  const ring = (p) => Array.from({ length: n + 1 }, (_, k) => {
    const q = 2 * Math.PI * k / n, c = Math.cos(q) * r, s = Math.sin(q) * r;
    return [p[0] + u[0] * c + w[0] * s, p[1] + u[1] * c + w[1] * s, p[2] + u[2] * c + w[2] * s];
  });
  const r0 = ring(p0), r1 = ring(p1);
  buf.grid([r0, r1]); buf.fan(p0, r0); buf.fan(p1, r1);
}
// caja deformada: c[i] con i = x + 2·y + 4·z (0/1 en cada eje)
function hexa(buf, c) {
  const q = (a, b, e, f) => buf.grid([[c[a], c[b]], [c[e], c[f]]]);
  q(0, 1, 2, 3); q(4, 5, 6, 7); q(0, 1, 4, 5); q(2, 3, 6, 7); q(0, 2, 4, 6); q(1, 3, 5, 7);
}
// barra rectangular de p0 a p1 (vertical): medio ancho hw en X, medio alto hh0 / hh1 en Z en cada extremo
export function slab(buf, p0, p1, hw, hh0, hh1) {
  const c = [];
  for (const z of [0, 1]) for (const y of [0, 1]) for (const x of [0, 1]) {
    const p = y ? p1 : p0, hh = y ? hh1 : hh0;
    c.push([p[0] + (x ? hw : -hw), p[1], p[2] + (z ? hh : -hh)]);
  }
  hexa(buf, c);
}

// ------------------------------------------------------------------ largueros (recta de la raíz a end·L, por la línea media)
// (v3: at(y) sigue el tramo recto donde cae y; ver geom.runsOf)
export function sparGeo(d, kind, sp, getAf, mirror = false) {
  if (isV3(d)) {
    const S = surf(d, kind), R = runsOf(d, kind, sp, getAf), last = R[R.length - 1], pos = clamp(+sp.pos || 0.28, 0.02, 0.98);
    if (!last) return null;
    const run = (y) => R.find((q) => y <= q.sb + 1e-6) || last;
    const th = (y) => { const t = clamp(y / S.L, 0, 1), r = sectionRes(d, kind, t, getAf); return (zAt(r, pos, 'up') - zAt(r, pos, 'lo')) * chordAt(S, t); };
    return { S, runs: R, A: runAt(R[0], 0, mirror), B: runAt(last, last.sb, mirror), yEnd: last.sb, pos, d: +sp.d || 6, kind: sparKindOf(sp), at: (y) => runAt(run(y), y, mirror), th };
  }
  const S = surf(d, kind), sl = isStraight(d, kind, sp) ? sparLine(d, kind, sp, getAf) : null, e = sl ? Math.max(sl.y, 1) / S.L : clamp(sp.end == null ? 1 : +sp.end, 0.05, 1), pos = clamp(+sp.pos || 0.28, 0.02, 0.98);
  const r0 = sectionRes(d, kind, 0, getAf), re = sectionRes(d, kind, e, getAf);
  const A = surfPoint(S, 0, pos, zAt(r0, pos, 'mid'), mirror), B = surfPoint(S, e, pos, zAt(re, pos, 'mid'), mirror);
  const yEnd = e * S.L;
  if (sl) { const m = (p) => (mirror ? [p[0], -p[1], p[2]] : p); A.splice(0, 3, ...m(sl.A)); B.splice(0, 3, ...m(sl.B)); }
  const th = (y) => { const t = clamp(y / S.L, 0, 1), r = sectionRes(d, kind, t, getAf); return (zAt(r, pos, 'up') - zAt(r, pos, 'lo')) * chordAt(S, t); };
  return { S, A, B, yEnd, pos, d: +sp.d || 6, kind: sparKindOf(sp), at: (y) => lerp3(A, B, clamp(y / yEnd, 0, 1.2)), th };
}
// manguito impreso alrededor de cada larguero dentro de [a, b] (esqueleto: es lo que lo sujeta). Devuelve el volumen.
function sparSleeves(buf, d, kind, getAf, a, b, mirror, clear) {
  if (kind === 'vtail') return 0;
  let vol = 0;
  for (const sp of (d[kind] && d[kind].spars) || []) {
    const G = sparGeo(d, kind, sp, getAf, mirror);
    if (!G) continue;
    const tipEnd = G.yEnd >= G.S.L - 0.5;
    const y0 = Math.max(a, 0.5), y1 = Math.min(b, G.yEnd - (tipEnd ? 3 : 0));
    if (y1 - y0 < 1) continue;
    const p0 = G.at(y0), p1 = G.at(y1), len = dist3(p0, p1), t0 = G.th(y0), t1 = G.th(y1);
    if (G.kind === 'printed') { slab(buf, p0, p1, G.d / 2, t0 / 2, t1 / 2); vol += G.d * (t0 + t1) / 2 * len; }
    else if (G.kind === 'strip') {
      const hw = (G.d + clear) / 2 + 1.2;
      slab(buf, p0, p1, hw, 0.3 * t0 + 1.2, 0.3 * t1 + 1.2);
      vol += (2 * hw * (0.6 * (t0 + t1) / 2 + 2.4) - (G.d + clear) * 0.6 * (t0 + t1) / 2) * len;
    } else {
      const r = (G.d + clear) / 2;
      tube(buf, p0, p1, r + 1.2);
      vol += Math.PI * ((r + 1.2) ** 2 - r * r) * len;
    }
  }
  return vol;
}

// ------------------------------------------------------------------ esqueleto: costillas completas + largueritos de borde
// costilla con el contorno del perfil entre las fracciones lo..hi, en la estación y (grosor rt). → volumen
function ribPlate(buf, S, resAt, y, lo, hi, rt, mirror) {
  const L = S.L, t = clamp(y / L, 0, 1), c = chordAt(S, t);
  if (!(hi - lo > 2 / c)) return 0;
  const xs = [lo, ...cosineXs(40).filter((x) => x > lo + 1e-4 && x < hi - 1e-4), hi];
  const rows = [clamp(y - rt / 2, 0, L), clamp(y + rt / 2, 0, L)].map((yy) => {
    const tt = yy / L, rr = resAt(tt), F = secFrame(S, tt, mirror);
    return { U: xs.map((x) => F(x, zAt(rr, x, 'up'))), W: xs.map((x) => F(x, zAt(rr, x, 'lo'))) };
  });
  for (const R of rows) buf.grid([R.U, R.W]);
  const ring = (R) => [...R.U, ...R.W.slice().reverse(), R.U[0]];
  buf.grid([ring(rows[0]), ring(rows[1])]);
  return areaBetween(resAt(t), lo, hi) * c * c * rt;
}
/* collares macizos de una pieza del esqueleto: [c0 (lado de dentro), c1 (lado de fuera), largo del hueco de la espiga en c0],
   con las mismas reglas que _build_surface del servidor (tabique tras el fondo del hueco, tabique junto a la espiga, pasadores…) */
function skelEnds(d, S, j, n, rt, wall) {
  const P = d.print || {}, jt = P.joint || 'tenon', Lt = +P.tenon_len || 12, clear = +P.clear || 0.2;
  const bulk = Math.max(rt, wall, 1), coll = jt === 'tenon' || jt === 'pins' ? Lt + 3 : 3, inner = j > 0 || !S.vertical, outer = j < n - 1;
  let c0 = inner ? coll : wall, c1 = outer ? coll : wall;
  if (inner && jt === 'tenon') c0 = Lt + clear + bulk; else if (inner && jt === 'pins') c0 = bulk;
  if (outer && jt === 'tenon') c1 = 1.5 + Math.max(rt, wall, 1.2); else if (outer && jt === 'pins') c1 = bulk;
  return [c0, c1, inner && jt === 'tenon' ? Lt + clear : 0];
}
// bordes del tramo [y0, y1] entre loF(t) y hiF(t): delante (borde de ataque o bisagra) y detrás (borde de fuga o bisagra)
// (como el servidor: borde de ataque de max(4 mm, 2 % de la cuerda); borde de fuga hasta donde el perfil ya tiene ≥ 3 mm de espesor,
//  entre 4 mm y el 30 % de la cuerda; junto a una bisagra, una tira de 4 mm)
function teWidth(S, resAt, t) {
  const r = resAt(t), c = chordAt(S, t);
  let xm = -1;
  for (let k = 0; k < r.xs.length; k++) if ((r.up[k] - r.lo[k]) * c >= 3) xm = Math.max(xm, r.xs[k]);
  return xm < 0 ? 0.3 * c : clamp(c - xm * c, 4, 0.3 * c);
}
function skelStrips(buf, S, resAt, y0, y1, loF, hiF, mirror, surfLoft) {
  const t0 = y0 / S.L, t1 = y1 / S.L, c = (t) => chordAt(S, t);
  const fw = (t) => (loF(t) <= 1e-9 ? Math.max(EDGE_LE, 0.02 * c(t)) : EDGE_LE) / c(t), rw = (t) => (hiF(t) >= 1 - 1e-9 ? teWidth(S, resAt, t) : EDGE_LE) / c(t);
  let vol = 0;
  const fr = surfLoft(buf, S, resAt, t0, t1, loF, (t) => Math.min(hiF(t), loF(t) + fw(t)), mirror);
  if (fr) vol += fr.vol;
  const rr = surfLoft(buf, S, resAt, t0, t1, (t) => Math.max(loF(t) + fw(t), hiF(t) - rw(t)), hiF, mirror);
  if (rr) vol += rr.vol;
  return vol;
}
/* Esqueleto de una pieza entre a y b: tramos [{y0, y1, lo(t), hi(t)}] (cambian donde empieza un mando), costillas en ribsY
   y en los bordes de la pieza y de cada tramo. → volumen de plástico */
function skeleton(buf, S, resAt, parts, ribsY, rt, mirror, surfLoft, ends = null) {
  let vol = 0;
  const a = parts[0].y0, b = parts[parts.length - 1].y1;
  // collares macizos junto a las juntas (como el servidor: no vacía el tramo del hueco de la espiga ni el tabique del otro lado)
  const [c0, c1] = ends || [0, 0], hasA = c0 > rt + 0.1, hasB = c1 > rt + 0.1;
  const A = hasA ? Math.min(a + c0, b) : a, B = hasB ? Math.max(b - c1, A) : b;
  const block = (y0, y1) => { for (const q of parts) { const u0 = Math.max(y0, q.y0), u1 = Math.min(y1, q.y1); if (u1 - u0 > 0.2) { const r = surfLoft(buf, S, resAt, u0 / S.L, u1 / S.L, q.lo, q.hi, mirror); if (r) vol += r.vol; } } };
  if (hasA) block(a, A);
  if (hasB) block(B, b);
  for (const q of parts) { const u0 = Math.max(A, q.y0), u1 = Math.min(B, q.y1); if (u1 - u0 > 1e-6) vol += skelStrips(buf, S, resAt, u0, u1, q.lo, q.hi, mirror, surfLoft); }
  if (B - A < rt + 0.5) return vol;
  const at = (y) => { const t = clamp(y / S.L, 0, 1), here = parts.filter((q) => y >= q.y0 - 1e-6 && y <= q.y1 + 1e-6); return [Math.max(...here.map((q) => q.lo(t))), Math.min(...here.map((q) => q.hi(t)))]; };
  const ys = new Set([...(hasA ? [] : [A + rt / 2]), ...(hasB ? [] : [B - rt / 2]), ...parts.slice(1).map((q) => q.y0).filter((y) => y > A + rt && y < B - rt), ...ribsY.filter((y) => y > A + rt && y < B - rt)]);
  for (const y of [...ys].sort((p, q) => p - q)) { const [lo, hi] = at(y); vol += ribPlate(buf, S, resAt, y, lo, hi, rt, mirror); }
  return vol;
}

// ------------------------------------------------------------------ spoiler: tapa del extradós de hinge a hinge + 0,15
function spoilerLoft(buf, S, resAt, y0, y1, h0F, mirror, th) {
  const len = y1 - y0;
  if (len <= 1) return null;
  const nst = Math.max(2, Math.ceil(len / 12) + 1), N = 10, O = [], I = [];
  let cm = 0;
  for (let j = 0; j < nst; j++) {
    const y = y0 + len * j / (nst - 1), t = clamp(y / S.L, 0, 1), c = chordAt(S, t), r = resAt(t), h0 = h0F(t);
    const xs = Array.from({ length: N + 1 }, (_, k) => h0 + SPOILER_W * k / N);
    O.push(xs.map((x) => surfPoint(S, t, x, zAt(r, x, 'up') + 0.5 / c, mirror)));
    I.push(xs.map((x) => surfPoint(S, t, x, zAt(r, x, 'up') - th / c, mirror)));
    cm += c / nst;
  }
  buf.grid(O); buf.grid(I);
  buf.grid(O.map((row, j) => [row[0], I[j][0]])); buf.grid(O.map((row, j) => [row[N], I[j][N]]));
  buf.grid([O[0], I[0]]); buf.grid([O[nst - 1], I[nst - 1]]);
  return { vol: SPOILER_W * cm * len * (th + 0.5), len };
}

// ------------------------------------------------------------------ hueco de servo (anexo 3 §A.2, mismas reglas que servo_pocket del servidor)
/* Bolsillo en el intradós del mando c: largo (envergadura) L + 0,3, ancho (cuerda) W + 0,3 y hondo H + 0,3 como mucho lo que deja el
   ala menos una pared; detrás del larguero (o del 12 % de la cuerda) y delante de la bisagra; lejos de los cortes y de la raíz; si
   no cabe (o quedaría < 3 mm de hondo) no se hace. → {ok, ys, y0, y1, Xf, Xb, nl, depth, need, avail, fits, protrude, label, ears, why} */
export function servoGeom(d, kind, getAf, c, all = null) {
  if (!c) return null; const sv0 = servoPuesto(d, kind, c); if (!sv0 || !sv0.on) return null; if (sv0 !== c.servo) c = { ...c, servo: sv0 };
  if (sv0.pose === 'flat' && c.type !== 'spoiler') return servoAcostado(d, kind, getAf, c, all);
  const S = surf(d, kind), sp = d[kind] || {}, st = sp.structure || {}, P = d.print || {}, L = S.L;
  const wall = +st.wall || (isWingKind(kind) ? 0.8 : 1), clear = +P.clear || 0.2, Lt = +P.tenon_len || 12;
  const SV = servoPocketSize(c.servo.size), Ls = SV.span, Ws = SV.chord, Hs = SV.depth, bay = c.servo.bay ? servoT(c.servo.size) : null, Le = bay ? bay.ears + 0.6 : SV.ears;   // (L × W × H = envergadura × cuerda × hondo; bay: el de «Servos y mandos», con el rebaje de las orejas donde quedan de verdad)
  const base = { ok: false, label: SV.label, need: Hs, id: c.id, type: c.type };
  const spanLen = Math.max(Ls, Le || 0), half = spanLen / 2 + wall + 0.5;
  let lo = c.sa + half, hi = Math.min(c.sb, L) - half;
  if (hi < lo) lo = hi = (c.sa + Math.min(c.sb, L)) / 2;
  const yd = clamp(c.sa + clamp(+c.servo.at, 0, 1) * (c.sb - c.sa), lo, hi);
  const zones = [0, ...cutsOf(d, kind)].map((x) => [x - Lt - 4 - half, x + Lt + 4 + half]).concat([[L - 2 - half, Infinity]]);
  const cands = [];
  if (hi > lo) for (let v = lo; v <= hi + 1e-9; v += 0.5) cands.push(v); else cands.push(lo);
  cands.sort((p, q) => Math.abs(p - yd) - Math.abs(q - yd));
  const y = cands.find((v) => zones.every(([p, q]) => !(p < v && v < q)));
  if (y == null) return { ...base, why: 'cortes' };
  const lh = spanLen / 2 + wall, ss = [y - lh, y, y + lh], T = (s) => clamp(s / L, 0, 1);
  const hx = (s) => xleAt(S, T(s)) + (c.hingeAt ? c.hingeAt(T(s)) : c.hinge) * chordAt(S, T(s)) - front(c, T(s));
  const XbMax = Math.min(...ss.map(hx)) - wall - 1;
  let XfMin = Math.max(...ss.map((s) => xleAt(S, T(s)) + 0.12 * chordAt(S, T(s))));
  const walls = new Map(), W = largueros(d, kind, S, sp, clear, getAf);  // lo que ocupa cada larguero, para el servo puesto a mano (servo.xc)
  for (const s of ss) for (const [x, h, i] of W(s)) {
    const w = walls.get(i) || [Infinity, -Infinity]; walls.set(i, [Math.min(w[0], x - h - wall - 1), Math.max(w[1], x + h + wall + 1)]);
    if (x - h < XbMax) XfMin = Math.max(XfMin, x + h + wall + 1);
  }
  let XbTop = XbMax, pick = null;
  if (c.servo.xc != null) { pick = servoBay(S, [...walls.values()], ss, +c.servo.xc, y, Ws, XbMax); if (!pick) return { ...base, why: 'sitio' }; XbTop = pick.Xb; XfMin = pick.Xb - Ws; }
  if (XbTop - XfMin < Ws && bay && !pick) {                             // (detrás del larguero no: delante de uno, si ahí sí: _spar_bay)
    const l0 = Math.max(...ss.map((s) => xleAt(S, T(s)) + 0.12 * chordAt(S, T(s)))), Q = [...walls.values()].sort((p, q) => p[0] - q[0]);
    for (let i = Q.length - 1; i >= 0; i--) { const q = Math.max(l0, i ? Q[i - 1][1] : -Infinity); if (Q[i][0] - q >= Ws) { XfMin = q; XbTop = Q[i][0]; break; } }
  }
  if (XbTop - XfMin < Ws - 1e-6) return { ...base, why: 'sitio' };
  const spoilers = (all || []).filter((o) => o.te === false && o !== c && o.sa - 5 < y + lh && o.sb + 5 > y - lh);
  let best = null; const alt = alturaEn(d, kind, S, getAf, y);
  for (let Xb = XbTop; Xb - Ws >= XfMin - 1e-6; Xb -= 0.5) {
    let nl = Infinity, nu = Infinity;
    for (const s of ss) {
      const t = T(s), ch = chordAt(S, t), x0 = xleAt(S, t);
      for (let q = 0; q <= 6; q++) {
        const X = Xb - Ws + Ws * q / 6;
        nl = Math.min(nl, alt(s, X, 'lo'));
        let top = alt(s, X, 'up');
        for (const o of spoilers) {                                 // bajo un spoiler el techo es más bajo (su rebaje)
          const a = x0 + o.hinge * ch - o.gap / 2 - wall, b = x0 + (o.hinge + SPOILER_W) * ch + o.gap / 2 + wall;
          if (X > a - 1 && X < b + 1) top -= LID_T + 0.3 + wall;
        }
        nu = Math.min(nu, top);
      }
    }
    const avail = nu - nl - wall - 0.2;
    if (!best || avail > best.avail + 1e-6) best = { Xb, avail, nl };
    if (avail >= Hs) { best = { Xb, avail, nl }; break; }
  }
  const depth = Math.min(Hs, best.avail);
  if (depth < 3) return { ...base, why: 'fina', avail: Math.max(0, best.avail) };
  return { ...base, ok: true, ys: y, y0: y - Ls / 2, y1: y + Ls / 2, Xf: best.Xb - Ws, Xb: best.Xb, nl: best.nl, depth, avail: best.avail,
    fits: depth >= Hs - 1e-6, protrude: Math.max(0, Hs - depth), ears: Le && (!bay || depth - bay.ear_z + 0.3 > 0.2) ? Le : null, earD: bay ? Math.min(depth - bay.ear_z + 0.3, depth) : 2.5, th: best.avail + wall + 0.2, xc: (best.Xb - Ws / 2 - xleAt(S, T(y))) / chordAt(S, T(y)), ...(pick ? { moved: pick.moved, stop: pick.why } : {}) };
}
/* ---- acostado: la cara grande contra la piel, el eje a lo largo del ala. Las mismas cuentas que mech3d/servo_pose.py (impreso, hueco, contorno, cierre) y aircraft_ctx._flat_room.
   Devuelve lo mismo que servoGeom más pose, tramos [[y0, y1, Xa0, Xb0, Xa1, Xb1]] (la figura del hueco vista desde abajo) y up (hacia dónde sube al imprimir) */
const H0 = 0.3, SEPARA = 14, CABLE_G = 2, CABLE_H = 7.5, PUENTE = 12;
export function contornoServo(R, up = 1, e = [0, 0]) {
  if (up === 0) {
    const A = contornoServo(R, 1, e), B = contornoServo(R, -1, e), U = [...new Set([...A, ...B].flatMap((t) => [t[0], t[1]]))].sort((a, b) => a - b);
    const F = (L, y, s) => { const t = L.find((q) => q[0] - 1e-9 <= y + s && y + s <= q[1] + 1e-9); if (!t) return [1e9, -1e9]; const u = (y - t[0]) / (t[1] - t[0]); return [t[2] + (t[4] - t[2]) * u, t[3] + (t[5] - t[3]) * u]; };
    for (let j = U.length - 1; j > 0; j--) for (const i of [0, 1]) { const [p, q] = [U[j - 1], U[j]], [d0, d1] = [[p, 1e-6], [q, -1e-6]].map(([y, s]) => F(A, y, s)[i] - F(B, y, s)[i]); if (d0 * d1 < -1e-12 && Math.abs(d0) < 1e8 && Math.abs(d1) < 1e8) U.push(p + (q - p) * d0 / (d0 - d1)); }
    return tramos(U.sort((a, b) => a - b), (y, s) => { const a = F(A, y, s), b = F(B, y, s); return [Math.min(a[0], b[0]), Math.max(a[1], b[1])]; });
  }
  if (up < 0) return contornoServo(R.map(([a, b, p, q]) => [a, b, -q, -p]), 1, [e[1], e[0]]).map(([p, q, a0, b0, a1, b1]) => [-q, -p, a1, b1, a0, b0]).reverse();
  const end = Math.max(...R.map((r) => r[3])) + e[0], ini = Math.min(...R.map((r) => r[2])), U = [end];
  for (const [a, b, p, q] of R) { U.push(p, q); for (const [a2, b2] of R) U.push(q + b - b2, q + a2 - a); }
  return tramos([...new Set(U)].filter((y) => y >= ini && y <= end).sort((a, b) => a - b), (y, s) => {
    const on = R.filter((r) => r[2] <= y + s).map(([a, b, , q]) => (q >= y + s ? [a, b] : [a + y - q, b - (y - q)])).filter((v) => v[1] > v[0]); return [Math.min(...on.map((v) => v[0])), Math.max(...on.map((v) => v[1]))];
  });
}
function tramos(U, f) {
  const out = [];
  for (let i = 1; i < U.length; i++) {
    const p = U[i - 1], q = U[i]; if (q - p < 1e-6) continue; const a = f(p, 1e-7), b = f(q, -1e-7), u = out[out.length - 1];
    if (u && [0, 1].every((k) => Math.abs(u[k + 4] - a[k]) < 1e-6 && Math.abs((u[k + 4] - u[k + 2]) / (u[1] - u[0]) - (b[k] - a[k]) / (q - p)) < 1e-6)) out[out.length - 1] = [u[0], q, u[2], u[3], b[0], b[1]]; else out.push([p, q, ...a, ...b]);
  }
  return out;
}
/* hacia dónde sube al imprimirla la pieza que lleva la estación y (_print_up de aircraft.py): 1 = hacia la punta, −1 = hacia la raíz, 0 = las dos cosas */
function subeHacia(d, kind, S, y) {
  if (kind === 'htail' && isOnePiece(d)) return 0; if (!isV3(d)) return 1;
  const cuts = cutsOf(d, kind), n = cuts.length + 1, j = cuts.filter((q) => q <= y).length, lk = kind === 'vtail' ? tailLink(d) : null; let b = [-1, ...(j === n - 1 ? [1] : [])];
  if (lk && lk.mode === 'saddle' && j === 0) b = n === 1 ? [1] : [];
  if (lk && lk.mode === 'through' && cuts.length) { const jc = cuts.reduce((m, q, i) => (Math.abs(q - lk.s) < Math.abs(cuts[m] - lk.s) ? i : m), 0) + 1; if (j === jc) b = j === n - 1 ? [1] : []; }
  if (!S.vertical && S.roll && j === 0) b = [...b.slice(1), -1];
  return b.length ? -b[0] : 0;
}
// largueros que llegan a la estación s: [[X, medio ancho, cuál]] (_spar_x)
function largueros(d, kind, S, sp, clear, getAf) {
  const Q = (sp.spars || []).map((q) => {
    const hw = sparKindOf(q) === 'printed' ? (+q.d || 2) / 2 : ((+q.d || 6) + clear) / 2 + 1.2;
    if (isStraight(d, kind, q)) { const l = sparLine(d, kind, q, getAf); return { hw, R: l.y >= 15 ? [{ sa: -1e6, sb: l.y, A: l.A, B: l.A }] : [] }; }
    if (isV3(d)) return { hw, R: runsOf(d, kind, q, getAf) };
    const e = q.end == null ? 1 : +q.end, X = (t) => xleAt(S, t) + +q.pos * chordAt(S, t); return { hw, R: [{ sa: 0, sb: e * S.L, A: [X(0)], B: [X(e)] }], ini: -1e6 };
  });
  return (s) => Q.flatMap(({ hw, R, ini = 0 }, i) => R.filter((r) => s >= r.sa - 3 + ini && s <= r.sb + 3).map((r) => [r.A[0] + (r.B[0] - r.A[0]) * (s - r.sa) / Math.max(r.sb - r.sa, 1e-6), hw, i]));
}
// altura de la piel ('up' | 'lo') en la X de la estación s, en el marco del ala en y0 (_frame y _curves)
function alturaEn(d, kind, S, getAf, y0) {
  const D = Math.PI / 180, dh = S.vertical ? 0 : (dihAt(S, y0) || 0) * D, B = S.vertical ? 0 : baseZ(S, y0), M = new Map();
  return (s, X, w) => {
    let m = M.get(s); if (!m) { const t = clamp(s / S.L, 0, 1), c = chordAt(S, t), th = S.vertical ? 0 : (S.twist || 0) * t * D; M.set(s, m = { c, x0: xleAt(S, t) + 0.25 * c, r: sectionRes(d, kind, t, getAf), ct: Math.cos(th), st: Math.sin(th), z: S.vertical ? 0 : baseZ(S, s) - B - (s - y0) * Math.tan(dh) }); }
    let xc = X - m.x0, zc = 0; for (let i = 0; i < 3; i++) { zc = zAt(m.r, clamp(xc / m.c + 0.25, 0, 1), w) * m.c; xc = (X - m.x0 - zc * m.st) / m.ct; }
    return (m.z - xc * m.st + zc * m.ct) * Math.cos(dh);
  };
}
const inglete = (d, kind, S, getAf) => { const r = sectionRes(d, kind, 0, getAf); let z = 0; for (let i = 0; i <= 60; i++) for (const w of ['up', 'lo']) z = Math.max(z, Math.abs(zAt(r, i / 60, w))); return z * chordAt(S, 0) * Math.tan(Math.abs(S.roll) * Math.PI / 180) + 1; };      // (Surf.miter_len)
function servoAcostado(d, kind, getAf, c, all) {
  const S = surf(d, kind), sp = d[kind] || {}, P = d.print || {}, L = S.L, wall = +(sp.structure || {}).wall || (isWingKind(kind) ? 0.8 : 1), clear = +P.clear || 0.2, Lt = +P.tenon_len || 12, sv = c.servo, t = servoT(sv.size), k = sv.flip ? -1 : 1;
  const base = { ok: false, pose: 'flat', label: t.short, need: t.W + H0, id: c.id, type: c.type }, T = (s) => clamp(s / L, 0, 1), o = t.ears / 2 + H0, ch = 2 * o, r = t.W / 2 * Math.tan(50 * Math.PI / 180) + t.arm_w / 2 + 0.5, hw2 = t.H / 2;
  const alto = Math.max(3.5, Math.min(CABLE_H, t.ear_z - H0 - (t.ears - t.L) / 2 - 1.5)), arm = [Math.max(t.shaft_off - r, -o), Math.min(t.shaft_off + r, o)], top0 = t.H + t.shaft_h + t.arm_t / 2 + 0.8;
  const a = hw2 + H0 + wall + 0.5, b = top0 - hw2 + wall + 0.5, Ws = t.W + H0;
  let lo = c.sa + a, hi = Math.min(c.sb, L) - b; if (hi < lo) lo = hi = 0.5 * (lo + hi);
  const yd = clamp(c.sa + clamp(+sv.at, 0, 1) * (c.sb - c.sa), lo, hi), zones = [0, ...cutsOf(d, kind)].map((x) => [x - Lt - 4 - b, x + Lt + 4 + a]).concat([[L - 2 - b, Infinity]]), miter = !S.vertical && S.roll ? inglete(d, kind, S, getAf) : 0;
  if (miter) zones.push([-Infinity, Lt + 4 + a + miter]);
  const cands = []; if (hi > lo) for (let v = lo; v <= hi + 1e-9; v += 0.5) cands.push(v); else cands.push(lo);
  const y = cands.sort((p, q) => Math.abs(p - yd) - Math.abs(q - yd)).find((v) => zones.every(([p, q]) => !(p < v && v < q))); if (y == null) return { ...base, why: 'cortes' };
  const ss = [y - a + 0.5, y, y + b - 0.5], le = (s) => xleAt(S, T(s)), cd = (s) => chordAt(S, T(s)), hx = (s) => le(s) + (c.hingeAt ? c.hingeAt(T(s)) : c.hinge) * cd(s) - front(c, T(s));
  let Xb = Math.min(...ss.map(hx)) - wall - 1, Xf = Math.max(...ss.map((s) => le(s) + 0.12 * cd(s))); const top = Xb, W = largueros(d, kind, S, sp, clear, getAf), rows = ss.map((s) => W(s).sort((p, q) => p[0] - q[0]));
  for (const R of rows) for (const [x, h] of R) if (x - h < Xb) Xf = Math.max(Xf, x + h + wall + 1);
  const same = rows.every((R) => R.length === rows[0].length), walls = rows[0].map((_, i) => rows.map((R) => R[i]).filter(Boolean)).map((R) => [Math.min(...R.map(([x, h]) => x - h)) - wall - 1, Math.max(...R.map(([x, h]) => x + h)) + wall + 1]); let pick = null;
  if (sv.xc != null) { pick = servoBay(S, walls, ss, +sv.xc, y, ch, top); if (pick) { Xb = pick.Xb; Xf = Xb - ch; } }
  if (Xb - Xf < ch && !pick && same) {                                  // detrás del larguero no: delante de él, si ahí sí (_spar_bay)
    const l0 = Math.max(...ss.map((s) => le(s) + 0.12 * cd(s))); for (let i = walls.length - 1; i >= 0; i--) { const p = walls[i][0], q = Math.max(l0, i ? walls[i - 1][1] : -Infinity); if (p - q >= ch) { Xf = q; Xb = p; break; } }
  }
  if (Xb - Xf < ch - 1e-6) return { ...base, why: 'sitio' };
  const spoilers = (all || []).filter((q) => q.te === false && q !== c && q.sa - 5 < y + b && q.sb + 5 > y - a), alt = alturaEn(d, kind, S, getAf, y), deep = [];
  for (let xb = Xb; xb >= Xf + ch - 1e-6; xb -= 0.5) {
    let nl = Infinity, nu = Infinity;
    for (const s of ss) for (let q = 0; q <= 12; q++) {
      const X = xb - ch + ch * q / 12; nl = Math.min(nl, alt(s, X, 'lo')); let u = alt(s, X, 'up');
      for (const z of spoilers) if (X > le(s) + z.hinge * cd(s) - z.gap / 2 - wall - 1 && X < le(s) + (z.hinge + SPOILER_W) * cd(s) + z.gap / 2 + wall + 1) u -= LID_T + 0.3 + wall;
      nu = Math.min(nu, u);
    }
    deep.push([xb, nu - nl - wall - 0.2, nl]);
  }
  const full = Math.min(Math.max(...deep.map((v) => v[1])), Ws), want = Xb - SEPARA, best = deep.filter((v) => v[1] >= full - 0.05).reduce((m, v) => (Math.abs(v[0] - want) < Math.abs(m[0] - want) - 1e-9 ? v : m)), depth = Math.min(Ws, best[1]);
  if (depth < 3) return { ...base, why: 'fina', avail: Math.max(0, best[1]) };
  const Xm = best[0] - ch / 2, g = y - hw2, R = [[Xm - o, Xm + o, g - CABLE_G, g + alto], [Xm - t.L / 2 - H0, Xm + t.L / 2 + H0, g - H0, g + t.H + H0], [Xm - o, Xm + o, g + t.ear_z - H0, g + t.ear_z + t.ear_t + H0], [Xm + Math.min(k * arm[0], k * arm[1]), Xm + Math.max(k * arm[0], k * arm[1]), g + t.H, g + top0]];
  const up = subeHacia(d, kind, S, y), e = [0, 0], cabe = (q, sg, v) => [0, 0.5, 1].every((u) => {                      // ¿cabe el chaflán del final? (_flat_room)
    const s = (sg > 0 ? q[3] : q[2]) + sg * u * v, x0 = q[0] + u * v, x1 = q[1] - u * v; if (s < 1 || s > L - 2 - wall || [0, ...cutsOf(d, kind)].some((z) => Math.abs(s - z) < Lt + 2 + wall) || (miter && s < Lt + 2 + wall + miter)) return false;
    if (x1 + wall + 0.5 > hx(clamp(s, c.sa, c.sb)) || x0 < le(s) + 0.06 * cd(s) || W(s).some(([x, h]) => x0 - wall - 0.5 < x + h && x1 + wall + 0.5 > x - h) || (all || []).some((z) => z.te === false && z.sa - 5 < s && s < z.sb + 5)) return false;
    return Math.min(...[0, 1, 2, 3, 4, 5, 6].map((i) => alt(s, x0 + (x1 - x0) * i / 6, 'up'))) >= best[2] + depth + wall;
  });
  [[0, 1, R[3]], [1, -1, R[0]]].forEach(([i, sg, q]) => { if (up !== sg && up !== 0) return; let v = Math.max(0, (q[1] - q[0] - PUENTE) / 2); while (v > 0.3 && !cabe(q, sg, v)) v -= 0.5; e[i] = v > 0.3 ? v : 0; });
  const M = contornoServo(R, up, e);
  return { ...base, ok: true, ys: y, y0: M[0][0], y1: M[M.length - 1][1], Xf: best[0] - ch, Xb: best[0], nl: best[2], depth, avail: best[1], fits: depth >= Ws - 1e-6, protrude: Math.max(0, Ws - depth), ears: null, th: best[1] + wall + 0.2, up, tramos: M,
    xc: (Xm - le(y)) / cd(y), ...(pick ? { moved: pick.moved, stop: pick.why } : {}) };
}
// todos los huecos de servo de una superficie (con el mando al que pertenecen; ok = false → no se hace, why = por qué)
export function servoReport(d, getAf, kind = 'wing') {
  const all = ctrlList(d, kind, getAf), out = [];
  for (const c of all) { const g = servoGeom(d, kind, getAf, c, all); if (g) out.push({ ...g, group: c.group, ctrl: c, puesto: servoPuesto(d, kind, c) !== c.servo }); }
  return out;
}
// caja del bolsillo en coordenadas de la sección (X absoluto, n = altura sobre la cuerda), recortada a [a, b] a lo largo de la envergadura
/* ys = estación del servo: el hueco va a escuadra con el ala ahí, así que con diedro se inclina con ella (como aircraft_ctx._frame) */
function pocketBox(buf, S, a, b, mirror, Xf, Xb, y0, y1, n0, n1, ys) {
  const ya = Math.max(y0, a), yb = Math.min(y1, b);
  if (yb - ya < Math.min(0.5, (y1 - y0) / 2)) return;
  const an = S.vertical ? 0 : S.simple ? S.dih * Math.PI / 180 : Math.atan((baseZ(S, ys + 1) - baseZ(S, ys - 1)) / 2), sn = Math.sin(an), cs = Math.cos(an);
  const P = (X, y, n) => {
    if (sn) {
      const Y = ys + (y - ys) * cs - n * sn, Z = (y - ys) * sn + n * cs;
      if (S.simple) return [X, mirror ? -Y : Y, S.z + ys * Math.tan(an) + Z];
      const q = toWorld(S, X, Y, baseZ(S, ys) + Z); return mirror ? [q[0], -q[1], q[2]] : q;
    }
    if (S.simple) return S.vertical ? [X, n, S.z + y] : [X, mirror ? -y : y, S.z + y * Math.tan(S.dih * Math.PI / 180) + n];
    const p = S.vertical ? toWorld(S, X, n, S.z + y) : toWorld(S, X, y, baseZ(S, y) + n);
    return mirror ? [p[0], -p[1], p[2]] : p;
  };
  const c = [];
  const en = (X, y) => (Array.isArray(X) ? X[0] + (X[1] - X[0]) * (y - y0) / (y1 - y0) : X);      // (un tramo que se estrecha: [X en y0, X en y1])
  for (const z of [0, 1]) for (const yi of [0, 1]) for (const xi of [0, 1]) { const y = yi ? yb : ya; c.push(P(en(xi ? Xb : Xf, y), y, z ? n1 : n0)); }
  hexa(buf, c);
}
// ayudas de una pieza fija entre a y b: bolsillos de servo ('servo') y canal Ø6 del cable hasta la raíz / la base ('bore')
export function servoFeatures(d, kind, getAf, a, b, mirror) {
  const out = [], S = surf(d, kind), sv = new Buf(), ch = new Buf();
  const sp = (((d[kind] || {}).spars) || [])[0] || null;
  for (const g of servoReport(d, getAf, kind)) {
    if (!g.ok) continue;
    if (g.y1 > a && g.y0 < b) {
      if (g.tramos) for (const t of g.tramos) pocketBox(sv, S, a, b, mirror, [t[2], t[4]], [t[3], t[5]], t[0], t[1], g.nl - 0.3, g.nl + g.depth, g.ys);
      else pocketBox(sv, S, a, b, mirror, g.Xf, g.Xb, g.y0, g.y1, g.nl - 0.3, g.nl + g.depth, g.ys);
      if (g.ears) pocketBox(sv, S, a, b, mirror, g.Xf, g.Xb, g.ys - g.ears / 2, g.ys + g.ears / 2, g.nl - 0.3, g.nl + Math.min(g.earD, g.depth), g.ys);
    }
    // canal del cable: del bolsillo a la raíz, detrás del primer larguero (si cabe), a media altura
    const y0 = Math.max(a, 0.5), y1 = Math.min(b, g.y0);
    if (y1 - y0 > 1) {
      const pt = (y) => {
        const t = clamp(y / S.L, 0, 1), c = chordAt(S, t), x0 = xleAt(S, t);
        const xa = clamp(sp ? +sp.pos + ((+sp.d || 6) / 2 + 1.2 + 3.5) / c : 0.4, 0.12, (g.Xf - x0) / c - 0.01);
        return surfPoint(S, t, xa, zAt(sectionRes(d, kind, t, getAf), xa, 'mid'), mirror);
      };
      tube(ch, pt(y0), pt(y1), 3, 12);
    }
  }
  if (!sv.empty) out.push({ kind: 'servo', mesh: sv.mesh() });
  if (!ch.empty) out.push({ kind: 'bore', mesh: ch.mesh() });
  return out;
}

// ------------------------------------------------------------------ geodésico: costillas en diagonal (±45° en planta)
/* Celosía de la pieza [a, b]: cintas verticales de piel a piel (dentro de la pared) a lo largo de las rectas X = X0 + k·s·√2 ± y
   (s = rib_spacing, a lo largo de la envergadura, como diag_slabs del servidor). xMaxF(y) = fracción de cuerda donde acaba el ala fija. → malla o null */
export function latticeRibs(d, kind, getAf, a, b, mirror, xMaxF = null) {
  const S = surf(d, kind), st = (d[kind] && d[kind].structure) || {}, s = Math.max(10, +st.rib_spacing || 70), wall = +st.wall || 0.8;
  const ya = Math.max(0, a), yb = Math.min(S.L, b);
  if (yb - ya < 2) return null;
  const resAt = (y) => sectionRes(d, kind, clamp(y / S.L, 0, 1), getAf);
  let X0 = Infinity, X1 = -Infinity;
  for (const y of [ya, yb, ...nodeTs(S).map((t) => t * S.L)].filter((y) => y >= ya && y <= yb)) { const t = y / S.L; X0 = Math.min(X0, xleAt(S, t)); X1 = Math.max(X1, xleAt(S, t) + chordAt(S, t)); }
  const buf = new Buf(), n = Math.max(2, Math.ceil((yb - ya) / 2.5)), Xr = S.x;
  for (const sgn of [1, -1]) {
    const k0 = ((sgn > 0 ? X0 - yb : X0 + ya) - Xr) / s, k1 = ((sgn > 0 ? X1 - ya : X1 + yb) - Xr) / s;   // rectas X = Xr + k·s ± y
    for (let k = Math.floor(k0) - 1; k <= Math.ceil(k1) + 1; k++) {
      let run = [];
      const flush = () => { if (run.length >= 2) buf.grid([run.map((p) => p[0]), run.map((p) => p[1])]); run = []; };
      for (let j = 0; j <= n; j++) {
        const y = ya + (yb - ya) * j / n, t = y / S.L, c = chordAt(S, t), xa = (Xr + k * s + sgn * y - xleAt(S, t)) / c;
        const xm = xMaxF ? xMaxF(y) : 1;
        if (xa < 0.03 || xa > xm - wall / c - 0.01) { flush(); continue; }
        const r = resAt(y), zu = zAt(r, xa, 'up') - wall / c, zl = zAt(r, xa, 'lo') + wall / c;
        if ((zu - zl) * c < 0.6) { flush(); continue; }
        run.push([surfPoint(S, t, xa, zu, mirror), surfPoint(S, t, xa, zl, mirror)]);
      }
      flush();
    }
  }
  return buf.empty ? null : buf.mesh();
}

// ------------------------------------------------------------------ la superficie entera (sustituye al bucle de buildPreview)
/* Perfil metido e mm (inner() del servidor): {x0, x1, z(x) → [arriba, abajo]} en mm de cuerda local, sólo donde mide al menos minT; null si no cabe */
function inset(res, c, e, minT, xMax) {
  const n = res.xs.length, P = (arr) => res.xs.map((x, i) => [x * c, arr[i] * c]), side = (arr, sg) => {
    const p = P(arr), q = [];
    for (let i = 0; i < n; i++) {
      const a = p[Math.max(0, i - 1)], b = p[Math.min(n - 1, i + 1)], dx = b[0] - a[0], dz = b[1] - a[1], l = Math.hypot(dx, dz) || 1, v = [p[i][0] + e * sg * dz / l, p[i][1] - e * sg * dx / l];
      if (!q.length || v[0] > q[q.length - 1][0] + 1e-9) q.push(v);
    }
    return q;
  };
  const U = side(res.up, 1), Lo = side(res.lo, -1), at = (Q, x) => {
    if (x < Q[0][0] || x > Q[Q.length - 1][0]) return NaN;
    let a = 0, b = Q.length - 1; while (b - a > 1) { const m = (a + b) >> 1; if (Q[m][0] <= x) a = m; else b = m; }
    return Q[a][1] + (Q[b][1] - Q[a][1]) * (x - Q[a][0]) / (Q[b][0] - Q[a][0] || 1);
  }, z = (x) => [at(U, x), at(Lo, x)], th = (x) => { const [a, b] = z(x); return Number.isFinite(a - b) ? a - b : -1; };
  const G = 600, xg = (k) => c * k / (G - 1), T = Array.from({ length: G }, (_, k) => th(xg(k))); let k = 0; T.forEach((v, i) => { if (v > T[k]) k = i; });
  if (T[k] < minT) return null;
  let k0 = k, k1 = k; while (k0 > 0 && T[k0 - 1] >= minT) k0--; while (k1 < G - 1 && T[k1 + 1] >= minT) k1++;
  let x0 = xg(k0), x1 = Math.min(xg(k1), xMax);
  const O = [...P(res.up).reverse(), ...P(res.lo).slice(1)], dist = (x, y) => { let m = Infinity; for (let i = 0; i + 1 < O.length; i++) { const a = O[i], b = O[i + 1], ux = b[0] - a[0], uy = b[1] - a[1], t = clamp(((x - a[0]) * ux + (y - a[1]) * uy) / (ux * ux + uy * uy || 1), 0, 1); m = Math.min(m, Math.hypot(x - a[0] - t * ux, y - a[1] - t * uy)); } return m; };
  for (let it = 0; it < 16; it++) {                                   // aleja del contorno los puntos que quedaron a menos de e (morro muy afilado)
    if (x1 - x0 < 1) return null;
    const bad = cosineXs(40).map((q) => x0 + (x1 - x0) * q).filter((x) => { const [a, b] = z(x); return !(a - b >= 0.05) || Math.min(dist(x, a), dist(x, b)) < 0.92 * e - 0.01; });
    if (!bad.length) return { x0, x1, z };
    const mid = (x0 + x1) / 2, lo = bad.filter((x) => x < mid), hi = bad.filter((x) => x >= mid); if (lo.length) x0 = Math.max(...lo) + 0.25; if (hi.length) x1 = Math.min(...hi) - 0.25;
  }
  return null;
}
// largo máximo de una pieza de ancho w tumbada en la cama, en diagonal si se permite (bed_max del servidor)
function bedMax(bed, w, diag) {
  const [bx, by] = bed; let m = Math.max(bx, by); if (!diag) return m;
  for (let q = 0.5; q < 90; q += 0.5) { const c = Math.cos(q * Math.PI / 180), s = Math.sin(q * Math.PI / 180); m = Math.max(m, Math.min((bx - w * s) / c, (by - w * c) / s)); }
  return m;
}
/* Llave central de un avión v3 con su forma real: la espiga del servidor a los dos lados de Y = 0, partida si no cabe en la cama y sin el trozo que ocupa el tubo de la turbina */
function keysV3(d, kind, S, resAt, TE, tun, tunR, H) {
  const { finish, newBuf, shellMass, rho, clear, P } = H, s = d[kind], Lt = +P.tenon_len || 12, st0 = s.structure || {}, hollow = modeOf(s) !== 'solid', wall = +st0.wall || 0.8, e = hollow ? Math.max(2, wall + 0.8) : 2;
  const xlim = (y) => Math.min(Infinity, ...TE.filter((c) => c.mlo - Lt - 4 <= y && y <= c.mhi + Lt + 4).map((c) => { const t = clamp(y / S.L, 0, 1); return c.hT(t) * chordAt(S, t) - front(c, t) - e - 1; }));
  const xm = Math.min(xlim(0), xlim(Lt), xlim(Lt + clear));
  const sec = [0, Lt].map((y) => { const t = y / S.L, c = chordAt(S, t), q = inset(resAt(t), c, e, 1.6, xm); return q && { ...q, c, W: secFrame(S, t) }; });
  if (!sec[0] || !sec[1]) return;
  const X = (q, x) => q.W(x / q.c, 0)[0], lx = (q, Xw) => { const a = X(q, 0), b = X(q, q.c); return (Xw - a) / (b - a) * q.c; };
  let xa = Math.min(...sec.map((q) => X(q, q.x0))), xb = Math.max(...sec.map((q) => X(q, q.x1)));
  if (tun && xb > tun.x - 8) {
    const far = Math.max(...sec.flatMap((q) => [0, 0.3, 0.6, 1].flatMap((u) => { const x = q.x0 + (q.x1 - q.x0) * u; return q.z(x).map((z) => Math.abs(q.W(x / q.c, z / q.c)[2] - tun.z)); })));
    if (Math.hypot(Lt, far) < tunR) { xb = tun.x - 8; if (xb - xa < 6) return; }
  }
  const lk = xb - xa, th = Math.max(...sec.map((q) => { const [a, b] = q.z(q.x0 + 0.3 * (q.x1 - q.x0)); return a - b; })), M = bedMax(P.bed || [220, 220, 250], Math.min(2 * Lt, th), P.fit_diagonal !== false) - 3;
  const v3 = isV3(d), n = v3 ? Math.ceil(lk / M) : 1, f2 = Math.min(Math.max(0.4, 1 - M / lk), M / lk), at = [xa, ...Array.from({ length: n - 1 }, (_, i) => xa + lk * (n === 2 ? f2 : (i + 1) / n)), xb], nm = v3 ? `Llave central (${surfNames(d, kind)[2]})` : kind === 'wing' ? 'Llave central del ala' : 'Llave central del estabilizador';      // (clásico con print.fit: la llave real, de una pieza)
  let I = at.slice(1).map((x, i) => [at[i], x]);
  if (n === 1 && twinY(d)) for (const q of s.spars || []) {               // cola fina: el agujero del tubo parte la llave en dos, delante y detrás (_key_solids del servidor)
    const x = S.x + +q.pos * S.cr, [a, b] = sec[0].z(lx(sec[0], x)), r = (+q.d + clear) / 2, w = r * r - ((a - b) / 2) ** 2; if (!(w > 0) || x < xa || x > xb) continue;
    const vol = ([p, u]) => { let v = 0; for (let k = 0; k < 20; k++) { const [g, h] = sec[0].z(lx(sec[0], p + (u - p) * (k + 0.5) / 20)); v += (g - h) * (u - p) / 20; } return v * 2 * Lt; };
    I = [[xa, x - Math.sqrt(w)], [x + Math.sqrt(w), xb]].filter((q2) => q2[1] > q2[0] && vol(q2) >= 300); if (!I.length) return; break;
  }
  const N = I.length;
  for (let i = 0; i < N; i++) {
    const buf = newBuf(), area = [], ring = (q, sg) => {
      const p = clamp(lx(q, I[i][0]), q.x0, q.x1), r = clamp(lx(q, I[i][1]), q.x0, q.x1), xs = cosineXs(24).map((u) => p + (r - p) * u), pt = (x, k) => { const w = q.W(x / q.c, q.z(x)[k] / q.c); return [w[0], sg * w[1], w[2]]; };
      area.push(xs.slice(1).reduce((A, x, j) => { const [a, b] = q.z(x), [g, h] = q.z(xs[j]); return A + (x - xs[j]) * (a - b + g - h) / 2; }, 0));
      const o = [...xs.slice().reverse().map((x) => pt(x, 0)), ...xs.map((x) => pt(x, 1))]; o.push(o[0]); return o;
    };
    const R = [ring(sec[1], -1), ring(sec[0], -1), ring(sec[0], 1), ring(sec[1], 1)], mid = (r) => [0, 1, 2].map((k) => r.slice(0, -1).reduce((a, p) => a + p[k], 0) / (r.length - 1));
    buf.grid(R); buf.fan(mid(R[0]), R[0]); buf.fan(mid(R[3]), R[3]);
    let vol = (area[0] + area[1]) * Lt;
    for (const q of s.spars || []) { const x = S.x + +q.pos * S.cr; if (x > I[i][0] && x < I[i][1]) vol -= Math.PI * ((+q.d + clear) / 2) ** 2 * 2 * Lt; }
    if (v3 && N === 1 && vol < 300) return;                                  // en un canard diminuto el larguero se la come entera: raíz maciza, sin llave
    const last = i === N - 1, pc = { id: last ? `${kind}_key` : i === 0 ? `${kind}_front_key` : `${kind}_mid${i}_key`, name: nm + (N === 1 ? '' : last ? ' detrás' : i === 0 ? ' delante' : ` centro ${i}`), group: kind, kind, side: 0, seg: [-Lt, Lt], index: i, count: N };
    finish(pc, buf, 1, 0, [N === 1 ? 0 : 20 * (i - 0.5), 0, -25]);
    pc.mass_g = shellMass({ mode: 'solid' }, pc.area, Math.max(vol, 1), 0, 2 * Lt, [], clear, rho, false);
  }
}
// ------------------------------------------------------------------ mandos de frente redondo: nariz del mando y canal de la parte fija (aircraft_mandos.py)
// Se cosen a la malla de surfLoft (R: lo que devuelve) con sus mismas secciones, para que la pieza siga cerrada.
const ARC = 18;                                                          // (par: el punto del medio es el fondo del canal)
function redondo(buf, S, resAt, c, R, mirror, rowOf, area) {
  const rows = [], A = [];
  for (const t of R.ts) {
    const ch = chordAt(S, t), r = resAt(t), P = secFrame(S, t, mirror), h = c.hT(t), z = zAt(r, h, 'mid');
    const skin = (x) => { const f = h - x / c.rnd.cos / ch; return [P(f, zAt(r, f, 'up')), P(f, zAt(r, f, 'lo'))]; };
    rows.push(rowOf(c.rnd.R(t), c.rnd.xl(t), (x, v) => P(h - x / c.rnd.cos / ch, z + v / ch), skin)); A.push(area(c.rnd.R(t), c.rnd.xl(t)) / c.rnd.cos);
  }
  buf.grid(rows);
  return { rows, vol: A.slice(1).reduce((v, a, j) => v + (a + A[j]) / 2 * (R.ts[j + 1] - R.ts[j]), 0) * S.L };
}
function narizLoft(buf, S, resAt, c, R, mirror, back = false) {
  const q = redondo(buf, S, resAt, c, R, mirror, (r, xl, at, skin) => { const [a, b] = skin(0); return [a, ...Array.from({ length: ARC + 1 }, (_, k) => { const g = Math.PI * k / ARC; return at(r * Math.sin(g), r * Math.cos(g)); }), b]; }, (r) => Math.PI * r * r / 2);
  for (const r of [q.rows[0], q.rows[q.rows.length - 1]]) buf.fan(r[0], r.slice(1));
  if (back) buf.grid(q.rows.map((r) => [r[0], r[r.length - 1]]));          // (esqueleto: la nariz es una barra suelta)
  return q.vol;
}
function canalLoft(buf, S, resAt, c, R, mirror) {
  const e = c.rnd.slot;
  const q = redondo(buf, S, resAt, c, R, mirror, (r, xl, at, skin) => {
    const Rc = r + e, a = Math.asin(clamp(xl / Rc, -1, 1)), [u, l] = skin(xl);
    return [u, ...Array.from({ length: ARC + 1 }, (_, k) => { const g = a + (Math.PI - 2 * a) * k / ARC; return at(Rc * Math.sin(g), Rc * Math.cos(g)); }), l];
  }, (r, xl) => { const Rc = r + e, x = clamp(xl, 0, Rc); return Rc * Rc * Math.acos(x / Rc) - x * Math.sqrt(Rc * Rc - x * x); });
  // tapas de los extremos: el perfil hasta el fondo del canal y, encima y debajo, lo que queda de labio
  const xy = (p) => p[0], tri = (a, b, d) => buf.grid([[a, b], [d, d]]);
  R.ends.forEach((E, n) => {
    const row = q.rows[n ? q.rows.length - 1 : 0], arc = row.slice(1, -1), M = arc[ARC / 2], fx = c.hT(E.t) - (c.rnd.R(E.t) + e) / c.rnd.cos / chordAt(S, E.t);
    let s = 0; while (s < E.x.length - 2 && E.x[s + 1] <= fx) s++;
    buf.grid([E.U.slice(0, s + 1), E.L.slice(0, s + 1)]); tri(E.U[s], M, E.L[s]);
    for (const [A, B] of [[E.U.slice(s), arc.slice(0, ARC / 2 + 1).reverse()], [E.L.slice(s), arc.slice(ARC / 2)]]) {      // entre la piel y el canal, avanzando por el que va más atrás
      let i = 0, k = 0;
      while (i < A.length - 1 || k < B.length - 1) {
        if (k === B.length - 1 || (i < A.length - 1 && xy(A[i + 1]) <= xy(B[k + 1]))) { tri(A[i], A[i + 1], B[k]); i++; } else { tri(A[i], B[k], B[k + 1]); k++; }
      }
    }
  });
  return q.vol;
}
// mm³ de más en una pieza hueca: las orejas (o lengüetas) con su macizo en la parte fija…
function orejas(c, y0, y1, wall) {
  const L = c.pin ? c.pin.ears : c.ca ? c.ca.s : []; let v = 0;
  for (const s of L) if (s >= y0 && s <= y1) { const Rc = c.rnd.R(0.5) + c.rnd.slot, w = (c.pin ? 3 : 11.2) + Rc; v += 2 * w * 2.2 * 2 * Rc * 0.8 + w * Rc * 2 * Math.min(c.pin ? c.pin.d / 2 + 1.6 : 2.2, Rc); }
  return v;
}
// …y, en el mando, el tubo de la varilla con el tabique que lo sujeta (o el frente macizo, si es fino), menos los huecos de las orejas
function alma(c, y0, y1, L, wall) {
  const R = c.rnd.R(clamp((y0 + y1) / 2 / L, 0, 1)), Ri = Math.max(R - wall, 0.1), D = c.pin ? c.pin.d + 0.25 : 0, rt = D / 2 + 0.8, back = c.pin ? rt - 0.4 + wall : 1.2 + wall;
  const open = c.pin ? Ri - rt >= 0.7 : Ri >= 1.5, sec = open ? 2 * Ri * (c.pin ? wall : back) + (c.pin ? 0.85 * Math.PI * (D + 0.8) * 0.8 : 0) : Math.PI * Ri * Ri / 2 + 2 * Ri * back - Math.PI * D * D / 4;
  const w = 2 * (c.pin ? 3.4 + 3.2 + R / 2 : 12.8 + R / 2), n = (c.pin ? c.pin.ears : c.ca ? c.ca.s : []).filter((q) => q >= y0 && q <= y1).length;
  return Math.max(0, (y1 - y0) * sec - n * w * (Math.PI * R * wall + sec / 2));
}

export function previewSurface(d, kind, getAf, H) {
  const { finish, newBuf, surfLoft, shellMass, keyLoft, rho, clear, P } = H;
  const S = surf(d, kind), s = d[kind];
  if (!(S.L > 1 && S.cr > 1 && S.ct > 0.5)) return;
  const resAt = (t) => sectionRes(d, kind, t, getAf);
  const st0 = s.structure || {}, mode = modeOf(s), skel = mode === 'skeleton', geo = mode === 'geodesic';
  const rt = Math.max(0.6, +st0.rib_t || 0.8), spacing = Math.max(5, +st0.rib_spacing || 70);
  const stShell = geo ? { ...st0, mode: 'shell' } : st0;               // la piel del geodésico pesa como la de «piel + costillas»
  const shellLike = geo || mode === 'shell', wallOf = +st0.wall || 0.8;
  const all = ctrlList(d, kind, getAf);
  const TE = all.filter((c) => c.te).map((c) => { const ctip = c.sb >= S.L - 0.5; return { ...c, ctip, mlo: c.sa - c.gap / 2, mhi: ctip ? S.L : c.sb + c.gap / 2, hT: c.hingeAt || (() => c.hinge) }; });
  const SP = all.filter((c) => !c.te).map((c) => ({ ...c, ctip: false, hT: () => c.hinge }));
  // frente redondo: el mando empieza en el eje y lleva delante su nariz; la parte fija acaba en los labios que tapan la ranura, con el canal por detrás
  const hiCut = (c) => (t) => c.hT(t) - (c.rnd && !skel ? c.rnd.xl(t) / c.rnd.cos : front(c, t)) / chordAt(S, t), loCut = (c, t) => c.hT(t) + (c.rnd ? 0 : c.gap / 2) / chordAt(S, t);
  const fw = kind === 'wing' && isFW(d), mi = fw ? motorInfo(d) : null;
  const nY = mi ? Math.min(S.L, mi.notchY) : 0;                        // hueco de la hélice (anexo §2.5): |Y| ≤ R + 8, X ≥ X_n
  const notchF = (t) => clamp((mi.Xn - xleAt(S, t)) / chordAt(S, t), 0.02, 1);
  const ribsY = ribStations(d, kind);
  const segs = segmentsOf(d, kind), n = segs.length, st = [0, ...cutsOf(d, kind), S.L];
  const [nR, nL] = surfNames(d, kind), names = segNames(nR, n, S.vertical ? ['base', 'punta'] : fw ? ['centro', 'punta'] : ['raíz', 'punta']);
  const gsuf = kind === 'wing2' ? '2' : kind === 'wing3' ? '3' : '';   // ids de los mandos de las otras alas: aileron2_R1, flap3_L1…
  const servos = servoReport(d, getAf, kind);
  // dos derivas apoyadas sobre el estabilizador o el ala: por debajo de esa superficie no hay pieza (tail_link → saddle)
  const lk = kind === 'vtail' && isV3(d) ? tailLink(d) : null, s0 = lk && lk.mode === 'saddle' ? clamp(lk.s, 0, S.L * 0.4) : 0;
  if (s0 > 0.2) segs[0] = [Math.min(s0, segs[0][1] - 1), segs[0][1]];
  // turbina interior: el tubo de escape pasa por el centro de la cola, que empieza a su lado (edf_tunnel del servidor)
  const tun = isV3(d) && (kind === 'htail' || kind === 'vtail') ? edfData(d, getAf) : null, tunR = tun ? tun.r_t + 1.5 : 0;
  if (tun && kind === 'htail' && !S.roll) {
    const W0 = secFrame(S, 0), z = [0.05, 0.15, 0.3, 0.5, 0.7, 0.95].flatMap((xa) => ['up', 'lo'].map((q) => Math.abs(W0(xa, zAt(resAt(0), xa, q))[2] - tun.z))), far = Math.max(...z);
    if (far < tunR && W0(0, 0)[0] >= tun.x - 8) segs[0] = [Math.min(Math.sqrt(tunR * tunR - far * far), segs[0][1] - 1), segs[0][1]];
  }
  const modeNote = skel ? `Esqueleto: sin piel (costillas de ${rt} mm con el contorno del perfil, bordes y largueros). Fórrala con film termoadhesivo.`
    : geo ? `Geodésico: piel de ${+st0.wall || 0.8} mm y costillas en diagonal (±45°) cada ${spacing} mm.` : null;
  for (const { mirror, side, tag } of instancesOf(d, kind)) {
    const sg = mirror ? -1 : 1, sideCh = S.vertical ? '' : tag, idk = S.vertical ? `${kind}${tag}` : kind;
    // ---- trozos fijos (entre cortes)
    const one = kind === 'htail' && isOnePiece(d), w2 = one ? 2 : 1;                      // estabilizador de una pieza: la derecha lleva también su espejo
    if (!one || !mirror) segs.forEach(([a, b], j) => {
      const buf = newBuf();
      let vol = 0, mA = 0, cnt = 0, extra = 0;
      const brk = [a, b];
      for (const c of TE) { if (c.mlo > a && c.mlo < b) brk.push(c.mlo); if (c.mhi > a && c.mhi < b) brk.push(c.mhi); }
      if (nY > a && nY < b) brk.push(nY);
      brk.sort((p, q) => p - q);
      const parts = [];
      for (let k = 0; k < brk.length - 1; k++) {
        const mid = (brk[k] + brk[k + 1]) / 2, fs = TE.filter((c) => mid > c.mlo && mid < c.mhi).map(hiCut);
        if (mid < nY) fs.push(notchF);
        const hiF = fs.length === 0 ? () => 1 : fs.length === 1 ? fs[0] : (t) => Math.min(...fs.map((f) => f(t)));
        if (skel) { if (brk[k + 1] - brk[k] > 1e-6) parts.push({ y0: brk[k], y1: brk[k + 1], lo: () => 0, hi: hiF }); continue; }
        const rc = TE.find((c) => c.rnd && mid > c.mlo && mid < c.mhi), canal = rc && mid >= nY;
        for (const mm of one ? [false, true] : [mirror]) {
          const r = surfLoft(buf, S, resAt, brk[k] / S.L, brk[k + 1] / S.L, () => 0, hiF, mm, 12, canal ? 2 : 0); if (!r) continue;
          vol += r.vol; mA += r.meanA; cnt++; if (canal) { vol -= canalLoft(buf, S, resAt, rc, r, mm); if (shellLike) extra += orejas(rc, brk[k], brk[k + 1], wallOf); }
        }
      }
      let sv = 0;
      if (skel && parts.length) {
        const E = skelEnds(d, S, j, n, rt, +st0.wall || 0.8);
        sv = skeleton(buf, S, resAt, parts, ribsY, rt, mirror, surfLoft, E);
        if (one) sv += skeleton(buf, S, resAt, parts, ribsY, rt, true, surfLoft, E);
        sv += sparSleeves(buf, d, kind, getAf, a + E[0], b - E[1], mirror, clear);
        if (E[2] > 0) { const t = clamp(a / S.L, 0, 1), c = chordAt(S, t); sv -= Math.min(sv * 0.3, areaBetween(resAt(t), 0.08, 0.6) * 0.55 * c * c * E[2]); }   // hueco de la espiga
      }
      if (!buf.i.length) return;
      const pc = one ? { id: `${kind}_1`, name: 'Estabilizador', group: kind, kind, side: 0, both: true, seg: [a, b], index: 0, count: 1, notes: ['En una sola pieza: no lleva junta ni llave en el centro.', ...(isV3(d) && (tailLink(d) || {}).mode === 'tip' ? ['Se imprime tumbada: ponle soportes por debajo.'] : [])] }
        : { id: `${idk}_${sideCh}${j + 1}`, name: mirror ? names[j].replace(nR, nL) : names[j], group: kind, kind, side, seg: [a, b], index: j, count: n };
      finish(pc, buf, AXIS[kind], one ? 0 : tenonExtra(d, kind, j, n), one ? [0, 0, 0] : S.vertical ? [0, side * 25, 30 * j] : [0, sg * 30 * (j + 1), 0], S);
      const jr = (j > 0 ? 1 : 0) + (j < n - 1 ? 1 : 0);
      if (skel) pc.mass_g = shellMass({ mode: 'solid' }, pc.area, sv, 0, b - a, [], clear, rho, false);   // (como el servidor: 2 perímetros + 15 %)
      else if (geo) pc.mass_g = shellMass(stShell, pc.area, vol, cnt ? mA / cnt : 0, w2 * (b - a), s.spars, clear, rho, true, w2 * (jr + 2 * SQ2 * (b - a) / spacing));
      else pc.mass_g = shellMass(s.structure, pc.area, vol, cnt ? mA / cnt : 0, w2 * (b - a), s.spars, clear, rho, true, w2 * (ribsY.filter((y) => y > a && y < b).length + jr));
      if (extra) pc.mass_g += extra * rho;
      const notes = pc.notes || [];
      if (modeNote) notes.push(modeNote);
      for (const g of servos) if (g.ys >= a && g.ys < b) {
        notes.push(`Hueco de servo ${g.label} (${CTRL_TYPES[g.type] ? CTRL_TYPES[g.type].label.toLowerCase() : g.type}) en el intradós, a ${Math.round(g.ys)} mm del centro${g.fits ? '' : `: el ala sólo deja ${nf(g.avail)} mm de hondo, el servo sobresale ${nf(g.protrude)} mm`}, con canal de Ø6 para el cable hasta la raíz.${g.pose === 'flat' ? ' El servo va acostado.' : ''}`);
      }
      if (notes.length) pc.notes = notes;
    });
    // ---- mandos del borde de fuga y spoilers: numerados por tipo y lado («Flap derecho 2»), partidos en los cortes
    const items = [];
    for (const c of [...TE, ...SP]) {
      const loC = c.sa + c.gap / 2, hiC = c.ctip ? S.L : c.sb - c.gap / 2;
      const rng = [loC, ...st.slice(1, -1).filter((x) => x >= loC + 40 && x <= hiC - 40), hiC];
      for (let k = 0; k < rng.length - 1; k++) items.push({ c, u0: rng[k], u1: rng[k + 1] });
    }
    const total = {}, seen = {};
    for (const q of items) total[q.c.group] = (total[q.c.group] || 0) + 1;
    for (const q of items) {
      const { c, u0, u1 } = q, k = seen[c.group] = (seen[c.group] || 0) + 1;
      const buf = newBuf();
      let r = null, mass = null;
      if (!c.te) {
        r = spoilerLoft(buf, S, resAt, u0, u1, c.hT, mirror, LID_T);
        if (r) mass = r.vol * rho;
      } else if (skel) {
        const v = skeleton(buf, S, resAt, [{ y0: u0, y1: u1, lo: (t) => loCut(c, t), hi: () => 1 }], ribsY, rt, mirror, surfLoft);
        if (buf.i.length) r = { vol: v + (c.rnd ? narizLoft(buf, S, resAt, c, { ts: Array.from({ length: Math.max(2, Math.ceil((u1 - u0) / 12) + 1) }, (_, i, n = Math.max(2, Math.ceil((u1 - u0) / 12) + 1)) => (u0 + (u1 - u0) * i / (n - 1)) / S.L) }, mirror, true) : 0), len: u1 - u0, skel: true };
      } else {
        r = surfLoft(buf, S, resAt, u0 / S.L, u1 / S.L, (t) => loCut(c, t), () => 1, mirror, 12, c.rnd ? 1 : 0);
        if (r && c.rnd) r.vol += narizLoft(buf, S, resAt, c, r, mirror);
      }
      if (!r) continue;
      let jseg = 0;
      for (let i = 0; i < n; i++) if (st[i] <= u0 + 1e-6) jseg = i;
      const cname = c.label + (side === 0 ? '' : mirror ? ' izquierdo' : ' derecho');
      const pc = {
        id: S.vertical ? `${c.group}${tag}_${k}` : `${c.group}${gsuf}_${sideCh}${k}`, name: (total[c.group] > 1 ? `${cname} ${k}` : cname) + (gsuf ? ` (${surfNames(d, kind)[2]})` : ''), group: c.group, kind,
        side, seg: [u0, u1], index: k - 1, count: total[c.group], ctrl: c.id, ctype: c.type,
      };
      finish(pc, buf, c.te ? [0, AXIS[kind]] : 2, 0, S.vertical ? [40, side * 25, 30 * jseg] : c.te ? [40, sg * 30 * (jseg + 1), 0] : [0, sg * 30 * (jseg + 1), 40], S);
      if (mass == null && r.skel) mass = shellMass({ mode: 'solid' }, pc.area, r.vol, 0, r.len, [], clear, rho, false);
      if (mass == null) {
        mass = geo ? shellMass(stShell, pc.area, r.vol, r.meanA, r.len, [], clear, rho, false, 2 * SQ2 * r.len / spacing)
          : shellMass(s.structure, pc.area, r.vol, r.meanA, r.len, [], clear, rho, false);
      }
      if (c.te && c.rnd && shellLike) mass += alma(c, u0, u1, S.L, wallOf) * rho;
      pc.mass_g = mass;
      if (!c.te) pc.notes = ['Spoiler: tapa del extradós que se levanta. Pégale una bisagra de cinta en su borde delantero.'];
      else if (modeNote && skel) pc.notes = [modeNote];
    }
  }
  // ala volante: si la bahía de la cápsula ocupa el centro, la llave no cabe (el servidor la quita y deja la unión central)
  const podEatsKey = fw && d.pod && d.pod.on && +d.pod.x <= S.x + 0.08 * S.cr && +d.pod.x + +d.pod.length >= S.x + 0.6 * S.cr;
  if (kind === 'htail' && isOnePiece(d)) return;                          // sin llave central
  if (!S.vertical && P.joint === 'tenon' && (isV3(d) || !fw && +P.fit === 2)) keysV3(d, kind, S, resAt, TE, tun, tunR, H);
  else if (!S.vertical && P.joint === 'tenon' && !podEatsKey) {
    const buf = newBuf(), Lt = +P.tenon_len || 12;
    const vol = keyLoft(buf, d, kind, getAf, Lt);
    const pc = { id: `${kind}_key`, name: kind === 'wing' ? 'Llave central del ala' : 'Llave central del estabilizador', group: kind, kind, side: 0, seg: [-Lt, Lt], index: 0, count: 1 };
    finish(pc, buf, S.roll ? 0 : 1, 0, [0, 0, -25]);
    pc.mass_g = vol * rho;
  }
}
