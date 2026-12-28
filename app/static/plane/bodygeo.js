// Taller de aviones RC — cuerpos v3 en la página: fuselajes con forma, cabinas, carenados, góndolas, turbinas, tren, flotadores, montantes,
// largueros de cola y hélices, con las MISMAS fórmulas que mech3d/aircraft_body.py (contrato v3 §1.4–1.6; docs/avion/specs/interfaz_v3.md, S2).
// Las tablas de formas viven en data/fuselages.json. Sin DOM ni three.js (se prueba con node). mm y grados; X hacia la cola, +Y derecha, Z arriba.
import { catalog } from './catalog.js?v=1';
import { isFW } from './tailless.js?v=2';
import { twinY, half as medio, twinId, twinName, isNew, oneLeg, tubeD, S_C } from './twin.js?v=1';
import { surf, secFrame, sectionRes, isOn, wingKinds, roleOf, twinFins, cutsOf, segmentsOf, segNames, tenonExtra, chordAt, cgMac, fuseDims, fusePoint } from './geom.js?v=3';
import { zAt } from './airfoil.js?v=2';
import { fitsFlat } from './pod.js?v=1';
import { sponsonHit, sponsonData, sponsonMesh, sponsonArea, sponsonSil, tabRoot, pylonBase, pylonAt } from './amphi.js?v=1';

const D2R = Math.PI / 180;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
const F = (v, d, lo, hi) => { let x = v === null || v === undefined || v === '' || typeof v === 'object' ? NaN : Number(v); if (!Number.isFinite(x)) x = +d; return Math.min(Math.max(x, lo), hi); };
const B = (v, d) => (v === true || v === 'true' || v === 1 || v === '1' ? true : v === false || v === 'false' || v === 0 || v === '0' ? false : d);
const r2 = (v) => Math.round(v * 100) / 100;

export const LAYOUTS = ['nose', 'none', 'twin', 'quad', 'pusher', 'pylon', 'edf', 'edf_pods'];
export const GEARS = ['none', 'tricycle', 'taildragger', 'skid', 'floats', 'hull'];
export const CANOPIES = ['bubble', 'razorback', 'cabin', 'open', 'glider', 'airliner'];
export const COWLS = ['none', 'round', 'radial', 'scoop'];
export const STRUTS = ['I', 'N', 'V', 'X', 'wing'];
export const STEP_DX = 0.5, QMIN = 0.08, EDF_WALL = 1.2, LIP_T = 2.4;      // LIP_T: grueso del labio de la boca del reactor
const PAT = /^\d{1,2}(\.\d)?x\d{1,2}(\.\d)?$/;
export const mountSize = (p) => { const [a, b] = String(p).split('x').map(Number); return Math.max(a, b) + 9; };

// ------------------------------------------------------------------ PCHIP (Fritsch-Carlson, igual que scipy.PchipInterpolator)
function slopes(x, y) {
  const n = x.length, h = [], dl = [];
  for (let k = 0; k < n - 1; k++) { h.push(x[k + 1] - x[k]); dl.push((y[k + 1] - y[k]) / h[k]); }
  if (n === 2) return [dl[0], dl[0]];
  const m = new Array(n).fill(0);
  for (let k = 1; k < n - 1; k++) { const a = dl[k - 1], b = dl[k]; if (a * b > 0) { const w1 = 2 * h[k] + h[k - 1], w2 = h[k] + 2 * h[k - 1]; m[k] = (w1 + w2) / (w1 / a + w2 / b); } }
  const edge = (h0, h1, d0, d1) => { const v = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1); return v * d0 <= 0 ? 0 : d0 * d1 <= 0 && Math.abs(v) > 3 * Math.abs(d0) ? 3 * d0 : v; };
  m[0] = edge(h[0], h[1], dl[0], dl[1]); m[n - 1] = edge(h[n - 2], h[n - 3], dl[n - 2], dl[n - 3]);
  return m;
}
// x = [..], Y = [[col0, col1…], …] → q => [col0, col1…]
export function pchip(x, Y) {
  const nc = Y[0].length;
  if (x.length === 1) return () => Y[0].slice();
  const M = Array.from({ length: nc }, (_, j) => slopes(x, Y.map((r) => r[j])));
  return (q) => {
    q = clamp(q, x[0], x[x.length - 1]);
    let k = 0; while (k < x.length - 2 && q >= x[k + 1]) k++;
    const h = x[k + 1] - x[k], t = (q - x[k]) / h, u = 1 - t, out = new Array(nc);
    const a = (1 + 2 * t) * u * u, b = t * u * u * h, c = t * t * (3 - 2 * t), e = t * t * (t - 1) * h;
    for (let j = 0; j < nc; j++) out[j] = a * Y[k][j] + b * M[j][k] + c * Y[k + 1][j] + e * M[j][k + 1];
    return out;
  };
}

// ------------------------------------------------------------------ campos de cuerpo normalizados (como aircraft_body.normalize)
const BLOCKS = ['engines', 'gear', 'struts', 'canopy', 'cowl', 'booms', 'boom'], FKEYS = ['sections', 'canopy', 'cowl', 'boom', 'booms'];
// ¿el diseño trae algo de los cuerpos v3? (si no, todo sigue por el camino de siempre)
export function hasBody(d) {
  if (isFW(d)) return false;
  const f = (d && d.fuselage) || {};
  return BLOCKS.some((k) => isObj(d[k])) || FKEYS.some((k) => f[k] != null) || (f.kind || 'classic') !== 'classic' || twinY(d) > 0;
}
export const bodyKind = (d) => (hasBody(d) && d.fuselage && d.fuselage.on && Object.keys(catalog.fuselages).length ? 'v3' : 'classic');   // «v3» = lo dibuja este módulo

export function cleanSections(lst) {
  const out = [];
  for (const s of (Array.isArray(lst) ? lst : []).slice(0, 24)) {
    if (!isObj(s)) continue;
    const o = { x: Math.round(F(s.x, 0, 0, 1) * 1e5) / 1e5, w: F(s.w, 1, 0.03, 1.5), top: F(s.top, 0.5, 0, 1.2), bot: F(s.bot, 0.5, 0, 1.2), nt: F(s.nt, 2, 1.1, 12), nb: F(s.nb, 2, 1.1, 12) };
    if (s.zc) o.zc = F(s.zc, 0, -1, 1);
    if (o.top + o.bot < 0.04) o.top += 0.04;
    out.push(o);
  }
  out.sort((a, b) => a.x - b.x);
  const clean = [];
  for (const s of out) {
    const same = clean.filter((c) => Math.abs(c.x - s.x) < 1e-6);
    if (same.length >= 2 || (same.length && (s.x === 0 || s.x === 1))) continue;
    if (clean.length) { const g = s.x - clean[clean.length - 1].x; if (g > 1e-6 && g < 0.004) continue; }
    clean.push(s);
  }
  if (clean.length < 2) return null;
  clean[0].x = 0; clean[clean.length - 1].x = 1;
  return clean;
}
export const rowOf = (k) => catalog.fuselages[k] || catalog.fuselages.classic || { defaults: {}, sections: [], canopy: { kind: 'bubble', x0: 0.24, len: 0.2, w: 0.72, h: 0.28 }, cowl: { kind: 'none', len: 0.5 }, nose: { close: 0.1, e: 0.5, z: 0 }, hatch: { side: 'top' } };

function normBody(d) {
  const T = catalog.fuselages, fi = d.fuselage || {}, known = !!T[fi.kind], k = known ? fi.kind : 'classic', row = rowOf(k);
  const TY = twinY(d), solo = TY > 0 || !!fi.half, L = +fi.length, W = +fi.width, H = +fi.height, wing = d.wing, span = +wing.span, h = d.htail || {}, v = d.vtail || {};
  const tt = (d.tail || {}).type, hOn = tt === 'v' || tt === 'inv_v' ? true : tt === 'none' ? false : !!h.on, vOn = tt === 'v' || tt === 'inv_v' ? false : !!v.on;
  const f = { ...fi, kind: k, wall: +fi.wall || 0.8, firewall: { on: true, pattern: '16x19', shaft: 8, ...(fi.firewall || {}) }, hatch: { on: true, x0: 40, len: 120, ...(fi.hatch || {}) } };
  if (!PAT.test(String(f.firewall.pattern))) f.firewall.pattern = '16x19';
  f.sections = cleanSections(fi.sections); f.twin = TY ? { on: true, y: TY } : null;       // dos cuerpos (twin.js)
  const sub = (n) => (isObj(fi[n]) ? fi[n] : isObj(d[n]) ? d[n] : {});
  // motores
  const e = isObj(d.engines) ? d.engines : {}, empty = !Object.keys(e).length;
  const lay = LAYOUTS.includes(e.layout) ? e.layout : known && empty ? row.engine || 'nose' : 'nose';
  const prop0 = span >= 850 ? 229 : 178;
  let ys = Array.isArray(e.y) ? e.y.slice(0, 2).map((y) => F(y, 0.3, 0.08, 0.92)) : [];
  if (lay === 'quad') {
    const add = ys.length < 2 ? [0.27, 0.56].filter((q) => ys.every((u) => Math.abs(q - u) > 0.12)) : [];
    ys = [...ys, ...add].sort((a, b) => a - b).slice(0, 2); if (!ys.length) ys = [0.27, 0.56];
  } else if (lay === 'twin' || lay === 'edf_pods') { ys = ys.slice(0, 1); if (!ys.length) ys = [0.3]; }
  const small = lay === 'quad' || lay === 'edf_pods';
  const eng = { layout: lay, y: ys, prop_d: F(e.prop_d, prop0, 40, 700), edf_d: F(e.edf_d, 64, 27, 130), motor_d: F(e.motor_d, 28, 10, 80), motor_len: F(e.motor_len, 26, 8, 90),
    pattern: PAT.test(String(e.pattern || '')) ? String(e.pattern) : f.firewall.pattern };
  eng.nac_d = F(e.nac_d, small ? 34 : 38, Math.max(18, mountSize(eng.pattern)), 160);
  eng.nac_len = F(e.nac_len, 120, 40, 500);
  if (lay === 'edf_pods') eng.mount = e.mount === 'tail' ? 'tail' : 'wing';
  if (lay === 'pylon') { eng.on = e.on === 'wing' ? 'wing' : 'fuselage'; eng.x = e.x == null ? null : F(e.x, 0, 0, L); eng.h = e.h == null ? null : F(e.h, 60, 15, 400); eng.push = B(e.push, false); if (B(e.fair, !!row.pylon_fair)) eng.fair = true; }
  if (lay === 'edf') { eng.x = e.x == null ? null : F(e.x, 0.6 * L, 0.2 * L, 0.92 * L); eng.edf_len = F(e.edf_len, Math.round(8.5 * eng.edf_d) / 10, 15, 150); eng.intake = F(e.intake, 1, 0.3, 2); }
  f.firewall.on = !!f.firewall.on && (lay === 'nose' || lay === 'pusher');
  // tubos de cola
  if (k === 'pod_boom') {
    const b = sub('boom'), bt = row.boom, df = hOn ? +h.x + +h.root_chord : bt.x1 * span;
    f.boom = { d: F(b.d, bt.d, 4, 30), x1: Math.max(F(b.x1, df, L + 30, 6000), L + 30) };
  } else f.boom = null;
  const bb = sub('booms');
  if ((k === 'twin_boom' || B(bb.on, false)) && !TY) {
    const bt = (T.twin_boom || { booms: { y: 0.155, d: 12, x1: 0.74 } }).booms;
    const tl = d.tail || {};                                          // cola en V: las puntas quedan más juntas; dos derivas sin estabilizador (o encima de él): los tubos van a ellas
    const y0 = (hOn ? +h.span / 2 : bt.y * span) * (hOn && ['v', 'inv_v'].includes(tl.type) ? Math.cos(F(tl.vangle, 38, 0, 80) * D2R) : 1), yf = ['twin', 'none'].includes(tl.type) && F(tl.fin_y, 0, 0, 5000) > 20 ? +tl.fin_y : y0, x1 = Math.max(vOn ? +v.x + +v.root_chord : 0, hOn ? +h.x + +h.root_chord : 0) || bt.x1 * span;
    const bo = { on: B(bb.on, true), y: F(bb.y, yf, 20, span / 2 - 10), d: F(bb.d, bt.d, 4, 30), x0: F(bb.x0, +wing.x + 0.08 * +wing.root_chord, -500, 6000), x1: F(bb.x1, x1, 0, 7000), z: bb.z == null ? null : F(bb.z, 0, -500, 500) };
    bo.x1 = Math.max(bo.x1, bo.x0 + 60);
    f.booms = bo;
  } else f.booms = null;
  // cabina, carenado y tapa
  const c = sub('canopy'), ct = row.canopy, ck = CANOPIES.includes(c.kind) ? c.kind : ct.kind;
  let con = B(c.on, known ? !!ct.on : false);
  if ((ck === 'cabin' || ck === 'airliner') && !row.windows) con = false;
  const x0 = F(c.x0, ct.x0 * L, 0, 0.92 * L);
  f.canopy = { on: con && k !== 'profile', kind: ck, x0: r2(x0), len: r2(F(c.len, ct.len * L, 25, 0.97 * L - x0)), w: r2(F(c.w, ct.w * W, 12, W)), h: r2(F(c.h, ct.h * H, 0, 1.5 * H)), hatch: B(c.hatch, !!ct.hatch) && ['bubble', 'razorback', 'glider'].includes(ck) };
  const g = sub('cowl'), gt = row.cowl, gk = COWLS.includes(g.kind) ? g.kind : known ? gt.kind : 'none';
  f.cowl = { kind: lay === 'nose' && k !== 'profile' && f.firewall.on ? gk : 'none', len: r2(F(g.len, Math.max(gt.len * W, eng.motor_len + 6), 12, 250)) };
  f.hatch.side = ((fi.hatch || {}).side || (row.hatch || {}).side) === 'bottom' ? 'bottom' : 'top';
  if ((f.canopy.on && f.canopy.hatch) || k === 'profile') f.hatch.on = false;
  if (row.sponsons) f.sponsons = { on: B(sub('sponsons').on, true) };     // aletas flotantes del casco (amphi.js)
  // tren
  const r = isObj(d.gear) ? d.gear : {}, wd = span >= 900 ? 55 : 45;
  const gk0 = GEARS.includes(r.kind) ? r.kind : 'none', gear = { kind: solo ? { tricycle: 'taildragger', floats: 'none', hull: 'none' }[gk0] || gk0 : gk0, wheel_d: F(r.wheel_d, wd, 20, 160), track: F(r.track, 0.2, 0.08, 0.6), wire_d: F(r.wire_d, 3, 1.5, 6), spats: B(r.spats, false) && !solo,
    main_x: r.main_x == null ? null : F(r.main_x, 0, 0, 6000), nose_x: r.nose_x == null ? null : F(r.nose_x, 0, 0, 6000), h: r.h == null ? null : F(r.h, 60, 10, 600), ...(LEGS.includes(r.leg) && printed(d) && ['tricycle', 'taildragger'].includes(r.kind) ? { leg: r.leg } : {}) };
  // montantes
  let struts = null;
  if (isObj(d.struts)) {
    const s = d.struts, sy = Array.isArray(s.y) && s.y.length ? s.y.slice(0, 3).map((y) => F(y, 0.62, 0.12, 0.95)) : [0.62];
    struts = { on: B(s.on, true) && !solo, kind: STRUTS.includes(s.kind) ? s.kind : 'N', y: sy.sort((a, b2) => a - b2), chord: F(s.chord, 14, 6, 60), t: F(s.t, 4, 2, 12), cabane: B(s.cabane, true) };
  }
  return { fuselage: f, engines: eng, gear, struts, row, kind: k, fin: vOn && !twinFins(d) ? +v.x : null };
}

// ------------------------------------------------------------------ fuselaje por secciones (BodyFus del servidor)
export class BodyFus {
  constructor(N, d) {
    const f = N.fuselage;
    this.f = f; this.N = N; this.kind = N.kind; this.ty = f.twin ? f.twin.y : 0; this.Ln = +f.length; this.W = +f.width; this.H = +f.height; this.row = N.row; this.eng = N.engines; this.lay = N.engines.layout; this.wall = f.wall;
    this.mouth = !!this.row.nose_intake && this.lay === 'edf'; this.closed_nose = (this.lay !== 'nose' || !f.firewall.on) && !this.mouth; this.rear_fw = this.lay === 'pusher';
    this.cl = this.row.nose; this.tl = this.row.tail && !this.rear_fw ? this.row.tail : null;
    this.v1 = this.kind === 'classic' && !f.sections;
    this.steps = []; this.segs = [];
    if (this.v1) {
      this.nose = +f.nose; this.n = 2 + 8 * (1 - clamp(+f.round, 0, 1));
      this.xte = Math.min(Math.max(+d.wing.x + +d.wing.root_chord, this.nose + 1), this.Ln - 1);
    } else this.build();
    this._xs = null;
  }
  sections() {
    const S = (this.f.sections || this.row.sections).map((s) => ({ zc: 0, ...s })), e = this.eng;
    const least = (s, w, h, n = null) => {
      s.w = Math.max(s.w, w / this.W);
      const mid = s.zc + (s.top - s.bot) / 2;
      if ((s.top + s.bot) * this.H < h) { s.top = s.bot = h / 2 / this.H; s.zc = mid; }
      if (n) { s.nt = n > 2 ? Math.max(s.nt, n) : n; s.nb = n > 2 ? Math.max(s.nb, n) : n; }
    };
    const m = mountSize(e.pattern || '16x19'), last = S[S.length - 1];
    if (!this.closed_nose && !this.mouth && this.kind !== 'profile') least(S[0], m, m);
    if (this.rear_fw) least(last, m, m);
    if (this.lay === 'edf') { const t = e.edf_d + 2 * EDF_WALL + 2 * this.wall + 2; least(last, t, t, 2); }
    if (this.kind === 'pod_boom') {
      const r = this.f.boom.d / 2 + 3.4, mid = last.zc + (last.top - last.bot) / 2;
      Object.assign(last, { w: 2 * r / this.W, top: r / this.H, bot: r / this.H, zc: mid, nt: 2, nb: 2 });
    }
    return S;
  }
  build() {
    const S = this.sections(), L = this.Ln, raw = [];
    let cur = [];
    for (const s of S) {
      const row = [s.w * this.W / 2, s.zc * this.H, s.top * this.H, s.bot * this.H, s.nt, s.nb];
      if (cur.length && s.x * L <= cur[cur.length - 1][0] + 1e-6) { raw.push(cur); cur = [[s.x * L + STEP_DX, row]]; } else cur.push([s.x * L, row]);
    }
    raw.push(cur);
    this.steps = raw.slice(1).map((g) => g[0][0] - STEP_DX);
    this.segs = raw.map((g) => ({ x0: g[0][0], x1: g[g.length - 1][0], fn: pchip(g.map((p) => p[0]), g.map((p) => p[1])) }));
    this.knots = raw.flatMap((g) => g.map((p) => p[0]));
  }
  raw(X) {
    X = clamp(X, 0, this.Ln);
    if (this.v1) {
      const { W: w, H: h, f } = this; let a, b;
      if (X <= this.nose && this.nose > 0) { const k = 0.35 + 0.15 * Math.sin(Math.PI / 2 * X / this.nose); a = k * w; b = k * h; }
      else if (X <= this.xte) { a = w / 2; b = h / 2; } else { const u = (X - this.xte) / (this.Ln - this.xte); a = w / 2 + (+f.tail_w / 2 - w / 2) * u; b = h / 2 + (+f.tail_h / 2 - h / 2) * u; }
      return [a, h / 2 - b, b, b, this.n, this.n];
    }
    let prev = null;
    for (const s of this.segs) {
      if (prev && X > prev.x1 && X < s.x0) { const A0 = prev.fn(prev.x1), B0 = s.fn(s.x0), t = (X - prev.x1) / (s.x0 - prev.x1); return A0.map((v, j) => v + (B0[j] - v) * t); }
      if (X >= s.x0 && X <= s.x1) return s.fn(X);
      prev = s;
    }
    return prev.fn(prev.x1);
  }
  // [a, zm, ht, hb, nt, nb]: semiancho, altura de la línea más ancha, alto por encima y por debajo, exponentes
  prof(X) {
    X = clamp(X, 0, this.Ln);
    const P = this.raw(X);
    const close = (u, c) => {
      const q = Math.max(QMIN, Math.max(0, 1 - (1 - clamp(u, 0, 1)) ** 2) ** c.e), zn = c.z * this.H;
      P[0] *= q; P[1] = zn + (P[1] - zn) * q; P[2] *= q; P[3] *= q;
    };
    if (this.closed_nose) close(X / (this.cl.close * this.Ln), this.cl);
    if (this.tl) close((this.Ln - X) / (this.tl.close * this.Ln), this.tl);
    return P;
  }
  eroded(X, off) {
    const P = this.prof(X);
    if (!off) return P;
    const r = Math.abs(off), kt = 2 ** Math.max(0, 1 / P[4] - 0.5), kb = 2 ** Math.max(0, 1 / P[5] - 0.5), ka = Math.max(kt, kb), sg = off > 0 ? 1 : -1;
    let a = off > 0 ? 1e9 : -1e9, t = a, b = -a;
    for (let i = 0; i < 9; i++) {
      const dx = -r + r * i / 4, x = X + dx;
      if (x < -1e-9 || x > this.Ln + 1e-9) continue;
      const h = Math.sqrt(Math.max(0, r * r - dx * dx)), Q = this.prof(x), zt = Q[1] + Q[2], zb = Q[1] - Q[3];
      if (sg > 0) { a = Math.min(a, Q[0] - h * ka); t = Math.min(t, zt - h * kt); b = Math.max(b, zb + h * kb); } else { a = Math.max(a, Q[0] + h * ka); t = Math.max(t, zt + h * kt); b = Math.min(b, zb - h * kb); }
    }
    const mid = (t + b) / 2;
    t = Math.max(t, mid + 0.3); b = Math.min(b, mid - 0.3);
    const zm = Math.min(Math.max(P[1], b + 0.15), t - 0.15);
    return [Math.max(a, 0.3), zm, t - zm, zm - b, P[4], P[5]];
  }
  top(X) { const p = this.prof(X); return p[1] + p[2]; }
  bot(X) { const p = this.prof(X); return p[1] - p[3]; }
  ab(X) { const p = this.prof(X); return [p[0], (p[2] + p[3]) / 2]; }
  zc(X) { const p = this.prof(X); return p[1] + (p[2] - p[3]) / 2; }
  point(X, phi, off = 0) { return [X, ...ringPt(this.eroded(X, off), phi)]; }
  halfW(X, z, off = 0) { const [a, zm, ht, hb, nt, nb] = this.eroded(X, off), up = z >= zm, h = up ? ht : hb, n = up ? nt : nb, u = Math.abs(z - zm) / Math.max(h, 1e-6); return u < 1 ? a * (1 - u ** n) ** (1 / n) : 0; }
  zAt(X, y, up = true, off = 0) { const [a, zm, ht, hb, nt, nb] = this.eroded(X, off), h = up ? ht : -hb, n = up ? nt : nb, u = Math.min(Math.abs(y) / Math.max(a, 1e-6), 1); return zm + h * (1 - u ** n) ** (1 / n); }
  // estaciones donde hace falta una sección para que el loft recto siga la curva (error < 0,12 mm; mismo reparto que el servidor)
  breaks() {
    if (this._xs) return this._xs;
    const L = this.Ln, set = new Set();
    for (let k = 0; k < 700; k++) set.add(L * k / 699);
    for (let k = 0; k < 160; k++) { const x = 0.3 * (L / 0.3) ** (k / 159); set.add(Math.min(x, L)); set.add(Math.max(0, L - x)); }
    for (const x of this.steps) { set.add(x); set.add(x + STEP_DX); }
    const g = [...set].sort((a, b) => a - b), Fm = g.map((x) => { const P = this.prof(x); return [P[0], P[1] + P[2], P[1] - P[3], P[0] * 2 ** (-1 / P[4]), P[0] * 2 ** (-1 / P[5])]; });
    const keep = new Set([0, g.length - 1]), st = [[0, g.length - 1]];
    while (st.length) {
      const [i, j] = st.pop();
      if (j - i < 2) continue;
      let best = 0, kb = -1;
      for (let k = i + 1; k < j; k++) { const t = (g[k] - g[i]) / (g[j] - g[i]); for (let q = 0; q < 5; q++) { const e = Math.abs(Fm[k][q] - (Fm[i][q] + (Fm[j][q] - Fm[i][q]) * t)); if (e > best) { best = e; kb = k; } } }
      if (best > 0.12) { keep.add(kb); st.push([i, kb], [kb, j]); }
    }
    const xs = [...keep].sort((a, b) => a - b).map((k) => g[k]), out = [xs[0]];
    for (const x of xs.slice(1)) if (x - out[out.length - 1] > 0.45 || x === xs[xs.length - 1]) out.push(x);
    return (this._xs = out);
  }
}
export function ringPt(p, phi) {
  const [a, zm, ht, hb, nt, nb] = p, z0 = (v) => (Math.abs(v) < 1e-9 ? 0 : v), c = z0(Math.cos(phi)), s = z0(Math.sin(phi)), up = s >= 0, n = up ? nt : nb;
  return [a * Math.sign(c) * Math.abs(c) ** (2 / n), zm + (up ? ht : hb) * Math.sign(s) * Math.abs(s) ** (2 / n)];
}

/* Datos normalizados + objeto fuselaje de un diseño, con caché (el diseño se edita en el sitio, así que la clave es su contenido).
   hold(d, fn): mientras corre fn el diseño no cambia → sin recalcular la clave en cada punto. */
let memo = { key: null, val: null }, held = null;
const keyOf = (d) => JSON.stringify([d.fuselage, d.engines, d.gear, d.struts, d.canopy, d.cowl, d.boom, d.booms, d.tail, printed(d), d.wing.x, d.wing.root_chord, d.wing.span, d.htail && [d.htail.on, d.htail.x, d.htail.root_chord, d.htail.span], d.vtail && [d.vtail.on, d.vtail.x, d.vtail.root_chord], d.wing2 && d.wing2.on, d.wing3 && d.wing3.on]);
export function bodyOf(d) {
  if (held && held.d === d && held.val) return held.val;
  const key = keyOf(d);
  if (memo.key !== key) { const N = normBody(d); memo = { key, val: { ...N, F: new BodyFus(N, d) } }; }
  if (held && held.d === d) held.val = memo.val;
  return memo.val;
}
export function hold(d, fn) {
  if (held && held.d === d) return fn();
  const prev = held; held = { d, val: null, memo: {} };
  try { return fn(); } finally { held = prev; }
}
// resultado guardado mientras dura hold (p. ej. los mandos de cada superficie, que se piden muchas veces por fotograma)
export function heldMemo(d, key, fn) { if (!held || held.d !== d) return fn(); const m = held.memo; return key in m ? m[key] : (m[key] = fn()); }
export const fusOf = (d) => bodyOf(d).F;

// medidas de la sección en X con el formato de geom.fuseDims (a, b, zc, n) + techo, panza y exponentes reales
export function bodyDims(d, X) {
  const p = fusOf(d).prof(X), zt = p[1] + p[2], zb = p[1] - p[3];
  return { a: p[0], b: (zt - zb) / 2, zc: (zt + zb) / 2, n: p[4], nt: p[4], nb: p[5], zt, zb, zm: p[1], sec: p };
}
export const bodyBreaks = (d) => fusOf(d).breaks();
export const fillBody = (d) => d;                                    // (el diseño se guarda «corto»; los valores efectivos se leen con bodyOf / effective)
// diseño con TODOS los bloques nuevos rellenos (para leer en los paneles qué vale cada cosa aunque no esté escrita)
export function effective(d) {
  if (isFW(d)) return d;
  const N = bodyOf(d);
  return { ...d, fuselage: { ...N.fuselage }, engines: N.engines, gear: N.gear, struts: N.struts || { on: false, kind: 'N', y: [0.62], chord: 14, t: 4, cabane: true } };
}

// ================================================================== mallas
// Los puntos pueden llevar 3 valores más [x, y, z, u, v, cara] = coordenadas de pintura (paint.js): u a lo largo, v a lo alto o cuerda.
const TAU = 2 * Math.PI;
const ell = (cy, cz, ry, rz, n = 2, K = 32) => Array.from({ length: K + 1 }, (_, k) => { const p = TAU * k / K - Math.PI / 2, c = Math.cos(p), s = Math.sin(p); return [cy + ry * Math.sign(c) * Math.abs(c) ** (2 / n), cz + rz * Math.sign(s) * Math.abs(s) ** (2 / n)]; });
const mid = (r) => { const c = [0, 0, 0, 0, 0, 0], n = r.length - 1; for (let k = 0; k < n; k++) for (let j = 0; j < 6; j++) c[j] += (r[k][j] || 0) / n; return c; };
function loft(buf, rings, capA = true, capB = true) {
  buf.grid(rings);
  if (capA) buf.fan(mid(rings[0]), rings[0]);
  if (capB) buf.fan(mid(rings[rings.length - 1]), rings[rings.length - 1]);
}
// filas (X, cy, cz, ry, rz[, n]) → cuerpo de secciones superelípticas a lo largo de X
function rows(buf, R, capA = true, capB = true, K = 32) {
  const x0 = R[0][0], x1 = R[R.length - 1][0];
  loft(buf, R.map((r) => ell(r[1], r[2], r[3], r[4], r[5] || 2, K).map(([y, z]) => [r[0], y, z, (r[0] - x0) / ((x1 - x0) || 1), (z - r[2]) / (2 * r[4] || 1) + 0.5, 0])), capA, capB);
}
function cyl(buf, a, b, r, K = 18, r1 = r) {
  const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L = Math.hypot(...u) || 1; for (let k = 0; k < 3; k++) u[k] /= L;
  const h = Math.abs(u[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], p = [u[1] * h[2] - u[2] * h[1], u[2] * h[0] - u[0] * h[2], u[0] * h[1] - u[1] * h[0]], m = Math.hypot(...p);
  for (let k = 0; k < 3; k++) p[k] /= m;
  const q = [u[1] * p[2] - u[2] * p[1], u[2] * p[0] - u[0] * p[2], u[0] * p[1] - u[1] * p[0]];
  const ring = (c, R) => Array.from({ length: K + 1 }, (_, k) => { const t = TAU * k / K, co = Math.cos(t) * R, si = Math.sin(t) * R; return [c[0] + p[0] * co + q[0] * si, c[1] + p[1] * co + q[1] * si, c[2] + p[2] * co + q[2] * si]; });
  loft(buf, [ring(a, r), ring(b, r1)]);
}
// prisma recto de un polígono: P = [(x, z)] entre Y0 e Y1 (axis 'y'), [(x, y)] entre Z0 y Z1 ('z') o [(y, z)] entre X0 y X1 ('x')
function prism(buf, P, axis, lo, hi) {
  const at = (v) => [...P, P[0]].map(([a, b]) => (axis === 'y' ? [a, v, b] : axis === 'z' ? [a, b, v] : [v, a, b]));
  loft(buf, [at(lo), at(hi)]);
}
const box = (buf, x0, x1, y0, y1, z0, z1) => prism(buf, [[x0, z0], [x1, z0], [x1, z1], [x0, z1]], 'y', y0, y1);
const mirrorMesh = (m) => ({ v: m.v.map((x, k) => (k % 3 === 1 ? -x : x)), i: m.i, ...(m.uv ? { uv: m.uv } : {}) });
const meshOf = (b) => ({ v: b.v, i: b.i, ...(b.uv ? { uv: b.uv } : {}) });
class Buf {                                                          // (ayudas y sub-mallas; las piezas usan el de geom.js)
  constructor() { this.v = []; this.i = []; }
  grid(R) { const base = this.v.length / 3, C = R[0].length; for (const r of R) for (const p of r) this.v.push(p[0], p[1], p[2]); for (let r = 0; r < R.length - 1; r++) for (let c = 0; c < C - 1; c++) { const a = base + r * C + c, b = a + 1, e = a + C; this.i.push(a, e, b, b, e, e + 1); } }
  fan(c, ring) { const base = this.v.length / 3; this.v.push(c[0], c[1], c[2]); for (const p of ring) this.v.push(p[0], p[1], p[2]); for (let k = 0; k < ring.length - 1; k++) this.i.push(base, base + 1 + k, base + 2 + k); }
}
const linspace = (a, b, n) => Array.from({ length: n }, (_, k) => a + (b - a) * k / (n - 1));

// ================================================================== colocación de cada parte (mismas fórmulas que el servidor)
const shapeTab = (group, name) => { const T = catalogShapes(group)[name]; return pchip(T.map((r) => r[0]), T.map((r) => r.slice(1))); };
const catalogShapes = (g) => catalog.shapes[g] || {};
// el último lector de perfiles que pasó la página: stats(d) y los mandos no lo reciben, pero la altura de góndolas y soportes depende del perfil
let AF = null;
export const useAf = (f) => { if (f) AF = f; return f || AF; };
const memoPer = (name, fn) => (d, f) => { const a = [useAf(f)], c = held && held.d === d ? (held.memo = held.memo || {}) : null; if (c && name in c) return c[name]; const v = fn(d, ...a); if (c) c[name] = v; return v; };

export function noseMotor(d) {                                       // cortafuegos del morro (nose) o de detrás (pusher)
  const { F, engines: e, fuselage: f } = bodyOf(d);
  if (!isOn(d, 'fuselage') || !f.firewall.on || (e.layout !== 'nose' && e.layout !== 'pusher')) return null;
  const back = e.layout === 'pusher', X = back ? F.Ln : F.kind === 'profile' ? -3.2 : 0, p = F.prof(X), z = p[1] + (p[2] - p[3]) / 2, len = f.cowl.kind !== 'none' ? Math.max(e.motor_len, f.cowl.len) : e.motor_len;
  return { X, z, back, x1: back ? X + e.motor_len : X - e.motor_len, prop: back ? X + e.motor_len + 5 : X - len - 5, a: p[0], b: (p[2] + p[3]) / 2 };
}
const wingAt = (d, kind, s, xa, side, getAf) => { getAf = getAf || AF; const S = surf(d, kind), t = clamp(s / S.L, 0, 1), P = secFrame(S, t); return P(xa, getAf ? zAt(sectionRes(d, kind, t, getAf), xa, side) : 0); };

// góndolas: [{id, tag, side, sg, kind:'prop'|'edf', Xf, N, y, z, D, push, pylon}]  (lado derecho y su espejo)
export const nacelles = memoPer('nac', (d, getAf) => {
  const { F, engines: e } = bodyOf(d), out = [], lay = e.layout, w = d.wing, L2 = +w.span / 2;
  const both = (o) => { out.push({ ...o, sg: 1, side: 1, id: `nacelle_R${o.n}` }, { ...o, y: -o.y, sg: -1, side: -1, id: `nacelle_L${o.n}` }); };
  if (lay === 'twin' || lay === 'quad') e.y.forEach((yf, i) => {
    const s = yf * L2, S = surf(d, 'wing'), c = chordAt(S, yf), le = wingAt(d, 'wing', s, 0, 'mid', getAf), q = wingAt(d, 'wing', s, 0.25, 'mid', getAf), N = Math.min(e.nac_len, 0.82 * c / 0.58), D = Math.max(e.nac_d, 1.25 * thickAt(d, 'wing', s, 0.25) + 10);   // más gorda que el ala: así la abraza por arriba y por abajo
    both({ n: i + 1, kind: 'prop', Xf: le[0] - 0.42 * N, N, y: q[1], z: q[2] - 0.12 * D, D, s });
  });
  if (lay === 'edf_pods') {
    const D = e.edf_d + 9, N = 1.5 * e.edf_d;
    if (e.mount === 'tail' && isOn(d, 'fuselage')) { const Xf = 0.70 * F.Ln, z = F.top(0.78 * F.Ln) - 0.30 * F.H, hw = F.halfW(0.78 * F.Ln, z); both({ n: 1, kind: 'edf', Xf, N, y: hw + 10 + D / 2, z, D, tail: true, hw }); }
    else e.y.forEach((yf, i) => { const s = yf * L2, le = wingAt(d, 'wing', s, 0, 'mid', getAf), q = wingAt(d, 'wing', s, 0.35, 'lo', getAf); both({ n: i + 1, kind: 'edf', Xf: le[0] - 0.30 * N, N, y: q[1], z: q[2] - D / 2 - 12, D, s, zw: q[2] }); });
  }
  if (lay === 'pylon') {
    const D = Math.max(mountSize(e.pattern), e.motor_d + 6), N = 2.1 * D, x = e.x ?? +w.x + (e.fair ? 0.62 : 0.35) * +w.root_chord, h = e.h ?? e.prop_d / 2 + 15, xt = x + 0.15 * N, bp = e.fair ? pylonBase(xt, 0.62 * N, 0.34 * D, N) : null, xs = bp ? bp.xb : xt, fon = isOn(d, 'fuselage');
    let onW = null, zb = fon && xs >= 0 && xs <= F.Ln ? F.top(xs) : -1e9;
    for (const k of wingKinds(d)) { const a = wingAt(d, k, 0, 0, 'mid', getAf)[0], b = wingAt(d, k, 0, 1, 'mid', getAf)[0], xa = (xs - a) / (b - a); if (xa >= -0.001 && xa <= 1.001) { const z = wingAt(d, k, 0, clamp(xa, 0, 1), 'up', getAf)[2]; if (!fon || z > F.bot(clamp(xs, 0, F.Ln)) || e.on === 'wing') { if (z > zb) onW = k; zb = Math.max(zb, z); } } }
    if (zb < -1e8) zb = 0;
    let low = 0;
    if (bp) {                                                         // hasta dónde baja la base del pilón carenado (_pylon_low del servidor)
      const X = [-0.5, 0, 0.5].map((u) => bp.xb + u * bp.cb), Z = (k) => X.map((x) => surfZ(d, k, x, 0, 'up')).filter((z) => z != null);
      low = onW ? Math.min(...Z(onW)) - 5 : Math.min(...X.map((x) => F.zAt(clamp(x, 0, F.Ln), bp.tb / 2))) - 5;
      if (!onW) for (const k of wingKinds(d)) { const z = Z(k); if (z.length) low = Math.max(low, Math.max(...z) < zb ? Math.min(Math.max(...z) + 1.5, zb - 0.5) : Math.min(...z)); }
    }
    out.push({ n: 1, id: 'nacelle_1', sg: 0, side: 0, kind: 'prop', Xf: x - 0.3 * N, N, y: 0, z: zb + h, D, push: e.push, pylon: true, zb, ...(bp ? { ...bp, fair: true, xs: xt, cp: 0.62 * N, tp: 0.34 * D, zt: zb + h - 0.5 * D, low } : {}) });
  }
  return out;
});

export const edfData = memoPer('edf', (d, getAf) => {
  const { F, engines: e } = bodyOf(d);
  if (e.layout !== 'edf' || !isOn(d, 'fuselage')) return null;
  const L = F.Ln, D = e.edf_d, ln = e.edf_len, w = d.wing, p = F.prof(L), z = p[1] + (p[2] - p[3]) / 2;
  const x = e.x ?? Math.min(Math.max(0.60 * L, +w.x + +w.root_chord + 8), L - ln - 0.12 * L), afan = Math.PI / 4 * D * D, hi = 0.56 * F.H, wi = e.intake * 0.5 * afan * 1.05 / (0.86 * (hi - 2.4)) + 2.4;
  if (F.mouth) { const q = F.prof(0); return { x, len: ln, D, z, hi: 0, wi: 0, Xi: x, Xj: x, mouth: true, afan, a_in: Math.PI * (q[0] - LIP_T) * ((q[2] + q[3]) / 2 - LIP_T), r_t: D / 2 + 0.8, r_e: 0.94 * D / 2 }; }      // el aire entra por el morro
  let Xj = x - 0.04 * L; const bz = +(((d.print || {}).bed || [])[2]) || 250, zc = F.prof(+w.x)[1] - 0.03 * F.H;
  for (const k of wingKinds(d)) {                                     // un ala a la altura de la toma la taparía: la toma va entera delante de ella
    const S = surf(d, k), st = Math.min(F.W / 2 + 4, S.L), le = wingAt(d, k, st, 0, 'mid', getAf)[0], te = wingAt(d, k, st, 1, 'mid', getAf)[0];
    if (le < Xj && te > 0.24 * L && wingAt(d, k, st, 0.3, 'lo', getAf)[2] < zc + hi / 2 + 2 && wingAt(d, k, st, 0.3, 'up', getAf)[2] > zc - hi / 2 - 2) Xj = le - 6;
  }
  return { x, len: ln, D, z, hi, wi, Xi: Math.max(Xj - Math.min(0.30 * L, bz - 12), Math.min(0.24 * L, Xj - 80)), Xj, afan, a_in: 2 * 0.86 * (hi - 2.4) * (wi - 2.4), r_t: D / 2 + 0.8, r_e: 0.94 * D / 2 };
});

// hélices y turbinas del avión: [{x, y, z, d, kind:'prop'|'edf', nac}]
export function propellers(d, getAf = null) {
  if (isFW(d) || !hasBody(d)) return [];
  return hold(d, () => {
    const { engines: e, F } = bodyOf(d), out = [], m = noseMotor(d);
    if (m) for (const y of F.ty ? [F.ty, -F.ty] : [0]) out.push({ x: m.prop, y, z: m.z, d: e.prop_d, kind: 'prop', dir: m.back ? 1 : -1, nac: null });
    for (const n of nacelles(d, getAf)) {
      if (n.kind === 'edf') out.push({ x: n.Xf + 0.3 * n.N, y: n.y, z: n.z, d: e.edf_d, kind: 'edf', nac: n.id });
      else if (n.push) out.push({ x: n.Xf + n.N + e.motor_len + 5, y: n.y, z: n.z, d: e.prop_d, kind: 'prop', dir: 1, nac: n.id });
      else out.push({ x: n.Xf - e.motor_len - 5, y: n.y, z: n.z, d: e.prop_d, kind: 'prop', dir: -1, nac: n.id });
    }
    const t = edfData(d);
    if (t) out.push({ x: t.x + 4, y: 0, z: t.z, d: t.D, kind: 'edf', nac: null });
    return out;
  });
}

// altura de la piel de un ala en el punto (X, y) del mundo (surf_z del servidor); null si X cae fuera de la cuerda
const stationAt = (S, y) => { if (S.simple) return y; const a = secFrame(S, 0)(0.4, 0)[1], b = secFrame(S, 1)(0.4, 0)[1]; return (y - a) / Math.max(b - a, 1e-9) * S.L; };
function surfZ(d, k, X, y, side) {
  const S = surf(d, k), st = clamp(stationAt(S, Math.abs(y)), 0, S.L), a = wingAt(d, k, st, 0, 'mid')[0], b = wingAt(d, k, st, 1, 'mid')[0], f = (X - a) / Math.max(b - a, 1e-6);
  return f < -0.001 || f > 1.001 ? null : wingAt(d, k, st, clamp(f, 0, 1), side)[2];
}
const thickAt = (d, k, st, f) => { const S = surf(d, k), t = clamp(st / S.L, 0, 1), r = AF ? sectionRes(d, k, t, AF) : null; return r ? (zAt(r, f, 'up') - zAt(r, f, 'lo')) * chordAt(S, t) : 0.1 * chordAt(S, t); };
const spanH = (d, k) => +d[k].span / 2;

// ---- patas del tren principal además del alambre (_brace y _plate de aircraft_body.py): dos alambres en V · pata plana impresa
const LEGS = ['brace', 'plate'], printed = (d) => !['foamboard', 'balsa'].includes((d.build || {}).method);      // (en foamboard y balsa, siempre el alambre)
export const legLoad = (d) => 1.5 * (+(d.mass || {}).target_g || 900) / 1000 * 9.81;                // N en una rueda, aterrizaje de 3 g
function gearLegs(d, G, F, f, r) {
  if (F.kind === 'profile' || bodyOf(d).kind === 'profile') { G.legWhy = 'En el avión de tabla el tren es siempre un alambre por lado.'; return; }
  (r.leg === 'brace' ? braceLeg : plateLeg)(d, G, F, f, r);
}
function braceSpot(d, G, F, f, b, x) {                                                               // segundo bloque en X, o null si algo estorba
  const fx = b.bx / 2 + 4, L = F.Ln, q = { ...b, id: b.id.replace('block', 'block2'), x }, hit = (a, e, m = 0) => x - fx - m < e && x + fx + m > a, bot = (X) => F.bot(X);
  if (b.host !== 'fuselage') {
    const S = surf(d, b.host), st = Math.min(Math.max(stationAt(S, b.y), 14), S.L - 14), le = wingAt(d, b.host, st, 0, 'mid')[0], c = chordAt(S, st / S.L), h = b.bx / 2 + 1.5;
    if (!(le + 0.10 * c + h <= x && x <= le + 0.72 * c - h) || (d[b.host].spars || []).some((sp) => Math.abs(x - le - +sp.pos * c) < h + +sp.d / 2)) return null;
    const z = surfZ(d, b.host, x, b.y, 'lo'); if (z == null) return null;
    q.z = z; q.dep = Math.min(10, ...[-12, 12].flatMap((u) => [-12, 12].map((v) => (surfZ(d, b.host, x + u, b.y + v, 'up') || z) - Math.max(z, surfZ(d, b.host, x + u, b.y + v, 'lo') || z) - 2.4)));
    return q.dep >= 4 ? q : null;
  }
  if (x - fx < 8 || x + fx > L - 8 || F.prof(x)[0] < 14 || Math.abs(bot(x + fx) - bot(x - fx)) > 12) return null;
  if (cutsOf(d, 'fuselage').some((v) => hit(v, v, 4)) || F.steps.some((v) => hit(v, v, 3))) return null;
  if (G.blocks.some((n) => n.id === 'gear_block_N' && hit(n.x - 17, n.x + 17, 2)) || (G.skidX != null && hit(G.skidX - 22, G.skidX + 12, 2))) return null;
  const h = f.hatch || {}, z = bot(x), e = edfData(d); if (h.on && h.side === 'bottom' && hit(+h.x0, +h.x0 + +h.len, 3)) return null;
  if (e && x + fx > e.x - 10 && z + b.dep + 3 > e.z - e.r_t - 2) return null;
  for (const k of wingKinds(d)) for (const u of [x - 16, x, x + 16]) { const lo = surfZ(d, k, u, 0, 'lo'), hi = surfZ(d, k, u, 0, 'up'); if (lo != null && hi > z - 1 && lo < z + 13) return null; }
  q.z = z; q.by = Math.min(40, Math.max(24, 0.93 * F.prof(x)[0])); return q;
}
function braceLeg(d, G, F, f, r) {
  const b = G.blocks[0], w = G.wheels[0], wd = r.wire_d;
  const A0 = w.leg[w.leg.length - 3], E = w.leg[w.leg.length - 2], dx0 = clamp(0.45 * (b.z - E[2]), 35, 70), DX = [...new Set([dx0, ...Array.from({ length: 36 }, (_, i) => 35 + i)])].sort((p, q) => Math.abs(p - dx0) - Math.abs(q - dx0) || p - q);
  for (const sg of [1, -1]) for (const dx of DX) {
    const q = braceSpot(d, G, F, f, b, b.x + sg * dx); if (!q) continue;
    const v = E.map((c, k) => c - A0[k]), l = Math.hypot(...v), at = (m) => E.map((c, k) => c - v[k] / l * m + (k ? 0 : sg * wd)), { x, z } = q;
    G.blocks.splice(1, 0, q); G.leg = 'brace'; G.dx = sg * dx;
    w.leg2 = [...(q.host === 'fuselage' ? [[x, 5, z + 6], [x, 5, z], [x, q.by / 2 + 5, z]] : [[x, q.y - 8, z + q.dep - 3], [x, q.y - 8, z], [x, q.y + 8, z]]), at(18), at(4)]; return;
  }
  G.legWhy = 'No hay sitio para la segunda pata del tren: se queda una por lado.';
}
function plateLeg(d, G, F, f, r) {
  const b = G.blocks[0], w = G.wheels[0], n0 = (v) => Math.round(v).toLocaleString('es-ES');
  if (b.host !== 'fuselage') { G.legWhy = 'La pata plana se atornilla a la panza, y aquí la tapa el ala: se queda el alambre.'; return; }
  const x = b.x + 5, za = w.z, zt = Math.min(...[x - 17, x, x + 17].map((u) => F.bot(clamp(u, 0, F.Ln)))) - 2.65, yo = w.y - w.w / 2 - (r.spats ? 5.2 : 1.6), yb = b.by / 2 + 4, P = legLoad(d), zk = za + 14; let t = 5, lat = 0;
  for (let i = 0; i < 3; i++) { lat = yo - t / 2 - yb; t = Math.max(5, Math.ceil(Math.sqrt(6 * P * Math.max(lat, 0) / 450) - 1e-9)); }
  if (lat < 8 || zt - t - zk < 8) { G.legWhy = 'La pata plana no cabe entre la panza y la rueda: sepáralas más o sube el avión. Se queda el alambre.'; return; }
  const wide = 2 * yo, tall = zt - za + 10, Pr = d.print || {};
  if (!fitsFlat(wide, tall, Pr.bed || [220, 220, 250], Pr.fit_diagonal !== false)) { G.legWhy = `La pata plana mide ${n0(wide)} × ${n0(tall)} mm y no cabe en tu cama: se queda el alambre.`; return; }
  const need = t + w.w + (r.spats ? 15.5 : 8.5), L = Math.hypot(lat, zt - t / 2 - zk);
  b.x = x; b.z = F.bot(x); b.plain = true; w.axle = 4; G.leg = 'plate';
  G.plate = { t, xa: x - 15, yb, yo, zt, zk, za, wide, tall, bolt: [16, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80].find((v) => v >= need) || 100, screw: t < 9 ? 16 : 20, sag: P * L * lat * lat / (3 * 2000 * 25 * t ** 3 / 12) };
}
// línea media (y, z) de la mitad derecha de la pata plana, con las esquinas redondeadas (plate_path del servidor)
function platePath(p, n = 7) {
  const t = p.t, Q = [[0, p.zt - t / 2], [p.yb, p.zt - t / 2], [p.yo - t / 2, p.zk], [p.yo - t / 2, p.za - 10]], out = [Q[0]], D = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  for (let i = 1; i < 3; i++) {
    const a = Q[i - 1], b = Q[i], c = Q[i + 1], la = D(a, b), lc = D(c, b), u = [(a[0] - b[0]) / la, (a[1] - b[1]) / la], v = [(c[0] - b[0]) / lc, (c[1] - b[1]) / lc], half = Math.acos(clamp(u[0] * v[0] + u[1] * v[1], -1, 1)) / 2;
    const k = Math.min(2.5 * t / Math.tan(half), 0.45 * la, 0.45 * lc), R = k * Math.tan(half), m = [u[0] + v[0], u[1] + v[1]], lm = Math.hypot(...m), o = [b[0] + m[0] / lm * k / Math.cos(half), b[1] + m[1] / lm * k / Math.cos(half)];
    const a0 = Math.atan2(b[1] + u[1] * k - o[1], b[0] + u[0] * k - o[0]); let da = Math.atan2(b[1] + v[1] * k - o[1], b[0] + v[0] * k - o[0]) - a0; da = ((da + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
    for (let j = 0; j < n; j++) out.push([o[0] + R * Math.cos(a0 + da * j / (n - 1)), o[1] + R * Math.sin(a0 + da * j / (n - 1))]);
  }
  out.push(Q[3]); return out;
}
const plateVol = (p) => { const H = platePath(p); let l = 0; for (let i = 1; i < H.length; i++) l += Math.hypot(H[i][0] - H[i - 1][0], H[i][1] - H[i - 1][1]); return 2 * l * p.t * 25; };
export const plateMass = (p) => plateVol(p) * 1.27e-3 * 0.5;                                       // g, en PETG (con el relleno de las piezas macizas)
export const plateHard = (p) => 2 * (0.09 * p.bolt + 2);                                           // g de los dos ejes M4 con su tuerca
function plateMesh(buf, p) {
  const H = platePath(p), h = p.t / 2, un = (a, b) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [(b[0] - a[0]) / l, (b[1] - a[1]) / l]; };
  const T = H.map((q, i) => { const a = i ? un(H[i - 1], q) : [1, 0], b = i < H.length - 1 ? un(q, H[i + 1]) : [0, -1], v = i && i < H.length - 1 ? [a[0] + b[0], a[1] + b[1]] : i ? b : a, l = Math.hypot(...v); return [v[0] / l, v[1] / l]; });
  const wd = (z) => 20 + 10 * clamp((z - p.za - 10) / (p.zt - p.t - 4 - p.za - 10), 0, 1), ring = (q, n, sg) => { const o = [q[0] - n[1] * h, q[1] + n[0] * h], i = [q[0] + n[1] * h, q[1] - n[0] * h], w = wd(q[1]); return [[p.xa, sg * o[0], o[1]], [p.xa + w, sg * o[0], o[1]], [p.xa + w, sg * i[0], i[1]], [p.xa, sg * i[0], i[1]], [p.xa, sg * o[0], o[1]]]; };
  const R = [...H.map((q, i) => ring(q, T[i], -1)).reverse(), ...H.slice(1).map((q, i) => ring(q, T[i + 1], 1))]; loft(buf, R);
}

// ---- tren (gear_layout del servidor): suelo, ruedas con su alambre (leg) y bloques de anclaje; todo del lado derecho
export const gearLayout = memoPer('gear', (d, getAf) => {
  const { F, gear: r, engines: e, fuselage: f, kind: fk } = bodyOf(d), kind = r.kind;
  if (kind === 'none' || !isOn(d, 'fuselage')) return null;
  const { cg, mac } = cgMac(d), L = F.Ln, D = r.wheel_d, belly = (X) => F.bot(clamp(X, 0, L)), nac = nacelles(d, getAf);
  let half = r.track * +d.wing.span / 2, minB = Infinity; for (const X of linspace(0, L, 60)) minB = Math.min(minB, belly(X));
  const zp = propellers(d, getAf).filter((p) => p.kind === 'prop').map((p) => p.z), G = { kind, wheels: [], blocks: [], belly, minB, cg, mac, wire: r.wire_d, spats: r.spats, D };
  if (kind === 'taildragger' && (F.ty || f.half)) {                    // dos cuerpos: una rueda en el centro de cada uno, y un patín en cada cola
    let zg = Math.min(minB - 0.75 * D, ...zp.map((z) => z - e.prop_d / 2 - 25)), xm = r.main_x ?? cg - Math.min(Math.max(Math.tan(17 * D2R) * -zg, 0.12 * mac), 0.18 * mac);
    xm = Math.min(Math.max(xm, 25), L - 25); const w = clamp(0.28 * D, 8, 30), zb = belly(xm); zg = Math.min(zg, zb - D - 14); if (r.h != null) zg = zb - r.h; const za = zg + D / 2;
    G.blocks.push({ id: 'gear_block_N', host: 'fuselage', x: xm, y: 0, z: zb, bx: 26, by: Math.min(24, 1.3 * F.prof(xm)[0]), dep: 14 });
    G.wheels.push({ id: 'wheel_N', x: xm, y: 0, z: za, D, w, leg: [[xm, 0, zb + 11], [xm, 0, za + D / 2 + 8], [xm, w / 2 + 4, za + D / 2 + 3], [xm, w / 2 + 4, za], [xm, -w / 2 - 6, za]] });
    G.skidX = 0.93 * L; G.zg = zg; G.Xm = xm;
  } else if (kind === 'tricycle' || kind === 'taildragger') {
    let zg = Math.min(minB - 0.75 * D, ...zp.map((z) => z - e.prop_d / 2 - 25), ...nac.map((n) => n.z - n.D / 2 - 15));
    let xm = r.main_x ?? (kind === 'tricycle' ? cg + 0.08 * mac : cg - Math.min(Math.max(Math.tan(17 * D2R) * -zg, 0.12 * mac), 0.18 * mac));
    xm = Math.min(Math.max(xm, 25), L - 25);
    if (kind === 'tricycle') zg = Math.min(zg, belly(Math.min(Math.max(r.nose_x ?? Math.max(0.12 * L, 30), 22), xm - 60)) - 0.85 * D - 14);   // la rueda de morro cabe entera bajo su bloque
    if (r.h != null) zg = belly(xm) - r.h;
    let host = null, zb0 = belly(xm);
    for (const k of wingKinds(d)) for (const x of [xm - 16, xm, xm + 16]) { const lo = surfZ(d, k, x, 0, 'lo'), hi = surfZ(d, k, x, 0, 'up'); if (lo != null && hi > zb0 - 1 && lo < zb0 + 13) host = k; }
    let leg, S, yb, st, le, c;
    if (host) {
      S = surf(d, host); yb = Math.max(half - 4, F.prof(xm)[0] + 16); st = Math.min(Math.max(stationAt(S, yb), 14), S.L - 14); le = wingAt(d, host, st, 0, 'mid')[0]; c = chordAt(S, st / S.L);
      for (const sp of d[host].spars || []) { const xs = le + +sp.pos * c, q = +sp.d / 2 + 13.5; if (Math.abs(xm - xs) < q) { const back = xs + q, fwd = xs - q; xm = kind === 'taildragger' && fwd >= le + 0.10 * c + 13.5 ? fwd : back; } }
      xm = Math.min(Math.max(xm, le + 0.10 * c + 13.5), le + 0.72 * c - 13.5);
      const xf = wingAt(d, host, 0, 0, 'mid')[0] - 18;                // si en el ala quedarían pegadas al CG, el bloque va en la panza, delante del ala
      if (kind === 'taildragger' && r.main_x == null && xm > cg - 0.10 * mac && xf > Math.max(30, cg - 0.6 * mac)) { host = null; xm = xf; zb0 = belly(xm); }
    }
    if (isNew(d) && r.spats && r.h == null) zg = Math.min(zg, ((host && surfZ(d, host, xm, yb, 'lo')) || zb0) - 1.12 * D - 14);      // cuerpos nuevos, algunos con la panza muy baja: el carenado entero, por debajo del bloque o de la placa
    if (host) {
      const zl = surfZ(d, host, xm, yb, 'lo') || wingAt(d, host, st, 0.3, 'lo')[2], dep = Math.max(3, Math.min(10, ...[-12, 12].flatMap((u) => [-12, 12].map((v) => (surfZ(d, host, xm + u, yb + v, 'up') || zl) - Math.max(zl, surfZ(d, host, xm + u, yb + v, 'lo') || zl) - 2.4))));
      G.blocks.push({ id: 'gear_block_R', host, x: xm, y: yb, z: zl, bx: 24, by: 24, dep });
      leg = [[xm, yb - 8, zl + dep - 3], [xm, yb - 8, zl], [xm, yb + 8, zl], null];
    } else {
      const by = Math.min(40, Math.max(24, 0.93 * F.prof(xm)[0]));
      G.blocks.push({ id: 'gear_block', host: 'fuselage', x: xm, y: 0, z: zb0, bx: 26, by, dep: 9 });
      leg = [[xm, 5, zb0 + 6], [xm, 5, zb0], [xm, by / 2 + 5, zb0], null];
    }
    const wb = clamp(0.28 * D, 8, 30);
    if (zg + D > minB) half = Math.max(half, F.halfW(xm, zg + D) + wb / 2 + 4);
    if (isNew(d) && zg + 1.15 * D > minB) half = Math.max(half, F.ab(xm)[0] + (r.spats ? (wb + 9) / 2 + 3 : wb / 2 + 4));      // cuerpos nuevos, algunos muy anchos: ni la rueda ni su carenado rozan el costado
    const yo = fk === 'profile' ? F.W / 2 + 4 : leg[2][1];              // por aquí baja la pata: si no es más adentro que la rueda, la rueda va por fuera de ella (y de su carenado)
    let yi = half - wb / 2 - 3; if (yi < yo - 1e-6) { yi = yo; half = yo + wb / 2 + (r.spats ? 5.5 + r.wire_d / 2 : Math.max(3, 1.5 + r.wire_d / 2)); }
    leg[3] = [xm, yi, zg + D / 2]; leg.push([xm, half + wb / 2 + 7, zg + D / 2]);
    G.wheels.push({ id: 'wheel_R', x: xm, y: half, z: zg + D / 2, D, w: wb, leg });
    if (kind === 'tricycle') {
      const nx = Math.min(Math.max(r.nose_x ?? Math.max(0.12 * L, 30), 22), xm - 60), Dn = 0.85 * D, wn = clamp(0.28 * Dn, 8, 30), zb = belly(nx), za = zg + Dn / 2;
      G.blocks.push({ id: 'gear_block_N', host: 'fuselage', x: nx, y: 0, z: zb, bx: 26, by: Math.min(24, 1.3 * F.prof(nx)[0]), dep: 14 });
      G.wheels.push({ id: 'wheel_N', x: nx, y: 0, z: za, D: Dn, w: wn, leg: [[nx, 0, zb + 11], [nx, 0, za + Dn / 2 + 8], [nx, wn / 2 + 4, za + Dn / 2 + 3], [nx, wn / 2 + 4, za], [nx, -wn / 2 - 6, za]] });
    } else G.skidX = fk === 'pod_boom' || (f.booms && f.booms.on) ? null : 0.93 * L;
    G.zg = zg; G.Xm = xm; if (r.leg) gearLegs(d, G, F, f, r);
  } else if (kind === 'skid') {
    const bed = (d.print || {}).bed || [220, 220, 250];
    G.x0 = 0.14 * L; G.x1 = G.x0 + Math.min(0.42 * L, 1.28 * Math.min(+bed[0], +bed[1])); G.zg = Math.min(...linspace(G.x0, 0.56 * L, 20).map(belly)) - 9;
    for (const k of wingKinds(d)) { const a = wingAt(d, k, 0, 0, 'mid')[0], cr = +d[k].root_chord, z = surfZ(d, k, a + 0.3 * cr, 0, 'lo'); if (z != null && z < belly(a + 0.3 * cr) + 8 && a < G.x1) G.x1 = Math.max(a - 6, G.x0 + 40); }
  } else if (kind === 'floats') {
    const Lf = 0.80 * Math.max(L, 0.75 * +d.wing.span), wf = clamp(Math.sqrt(950 * (+(d.mass || {}).target_g || 900) / (0.56 * Lf)), 30, 160), hf = 0.95 * wf;
    const zd = Math.min(minB - 0.45 * wf, ...zp.map((z) => z - e.prop_d / 2 - 12));
    G.zg = zd - hf; G.float = { X0: cg + 0.05 * mac - 0.54 * Lf, L: Lf, W: wf, H: hf, y: Math.max(half, wf / 2 + 12), zd, z: zd - 0.48 * hf };
  } else {
    const ln = 0.17 * +d.wing.span, wf = 0.24 * ln, hf = 0.26 * ln, q = wingAt(d, 'wing', 0.74 * spanH(d, 'wing'), 0.35, 'lo');
    G.zg = minB; G.float = { tip: true, X0: q[0] - 0.45 * ln, L: ln, W: wf, H: hf, y: q[1], z: minB + 0.28 * F.H + 0.52 * hf, zw: q[2] };
  }
  return G;
});
const floatFus = (Lf, wf, hf) => new BodyFus({ kind: 'float', fuselage: { length: Lf, width: wf, height: hf, wall: 0.8, firewall: { on: false }, sections: null }, engines: { layout: 'none' }, row: catalog.shapes.float }, null);
export const floatLayout = memoPer('flo', (d, getAf) => {
  const G = gearLayout(d, getAf), f = G && G.float; if (!f || !catalog.shapes.float || (f.tip && bodyOf(d).row.sponsons)) return null;
  const { F } = bodyOf(d), B = floatFus(f.L, f.W, f.H), P = d.print || {}, Lt = +P.tenon_len || 12, out = { ...f, F: B, legs: [], cuts: [] };
  if (f.tip) return out;
  const hz = Math.min((+((P.bed || [])[2]) || 250) - 4, 240) - Lt, n = Math.max(1, Math.ceil(f.L / hz)), step = 0.54 * f.L;
  for (let k = 1; k < n; k++) { const c = f.L * k / n; out.cuts.push(Math.abs(c - step) < 20 ? c + (c >= step ? 22 : -22) : c); }
  [0.30, 0.62].forEach((u, i) => {
    const X = Math.min(Math.max(f.X0 + u * f.L, 30), F.Ln - 30), xl = X - f.X0, yi = 0.45 * F.prof(X)[0];
    out.legs.push({ n: i + 1, X, xl, yi, zi: F.zAt(X, yi, false), yo: f.y, zo: f.z + B.top(xl) });
  });
  return out;
});
// altura del suelo (o del agua): bajo las ruedas, los flotadores o el casco; null sin tren
export function groundOf(d, getAf) {
  if (!hasBody(d) || isFW(d)) return null;
  return hold(d, () => {
    const G = gearLayout(d, getAf); return G ? G.zg : null;
  });
}
/* Holgura libre más pequeña de las hélices (mm; negativa = toca): suelo, fuselaje, alas, colas y otra hélice. */
export function propClearance(d, cg, mac, detail = false) {
  return hold(d, () => {
    const P = propellers(d, null).filter((p) => p.kind === 'prop'); if (!P.length) return null;
    const zg = groundOf(d, null);
    let best = Infinity; const rows = [];
    for (const p of P) { if (zg != null) { const c = p.z - p.d / 2 - zg; rows.push({ p, c }); best = Math.min(best, c); } }
    return detail ? rows : Number.isFinite(best) ? best : null;
  });
}
export const ctrlBlocks = (d, kind, S) => {                          // detrás de una góndola no puede haber mandos
  if (kind !== 'wing' || !hasBody(d)) return [];
  return nacelles(d, null).filter((n) => n.sg > 0 && n.kind === 'prop' && n.Xf + n.N > secFrame(S, n.s / S.L)(0.70, 0)[0]).map((n) => { const h = 0.30 * n.D + 2; return [n.s - h, n.s + h]; });
};

// ================================================================== piezas de la vista previa
/* Dos cuerpos: las piezas de «el medio» (twin.js), en su cuerpo derecho y, de espejo, en el izquierdo */
export function shiftMesh(m, y) { return { ...m, v: m.v.map((v, k) => (k % 3 === 1 ? v + y : v)) }; }
function twinPieces(d, getAf, H, y) {
  const h = medio(d), k0 = H.pieces.length; hold(h, () => bodyPieces(h, getAf, H));
  const L = H.pieces.splice(k0), put = (p, s) => {
    const move = (m) => { const q = shiftMesh(m, y); return s === 'R' ? q : mirrorMesh(q); }, [mn, mx] = [p.box.min.slice(), p.box.max.slice()], sg = s === 'R' ? 1 : -1;
    if (sg > 0) { mn[1] += y; mx[1] += y; } else { mn[1] = -(p.box.max[1] + y); mx[1] = -(p.box.min[1] + y); }
    H.pieces.push({ ...p, id: twinId(p.id, s), name: twinName(p.name, s), side: sg, ty: sg * y, mesh: move(p.mesh), box: { min: mn, max: mx }, explode: [p.explode[0], sg * (p.explode[1] + 60), p.explode[2]], ...(p.sub ? { sub: p.sub.map((q) => ({ ...q, mesh: move(q.mesh) })) } : {}) });
  };
  for (const s of ['R', 'L']) for (const p of L) put(p, s);
}
export function bodyPieces(d, getAf, H) {
  const TY = twinY(d); if (TY) return twinPieces(d, getAf, H, TY);
  if (!hasBody(d) || !Object.keys(catalog.fuselages).length) return;
  const N = bodyOf(d), { F, fuselage: f, engines: e, gear: g, struts: st } = N, { finish, pieces, rho, P } = H, clear = H.clear, fon = isOn(d, 'fuselage');
  // pieza nueva: mk(id, nombre, grupo, buf, bases, separación, extra) — la masa por defecto es la de una pared de 1 mm
  const mk = (id, name, group, buf, axes, ex, o = {}) => {
    if (!buf.i.length) return null;
    const pc = { id, name, group, kind: o.kind || group, side: o.side || 0, seg: o.seg || [0, 0], index: o.index || 0, count: o.count || 1 };
    finish(pc, buf, axes, o.extra || 0, ex, null);
    pc.explode = ex.slice();
    pc.mass_g = o.mass != null ? o.mass : pc.area * (o.wall || 1) * rho * (o.k || 1);
    if (o.sub && o.sub.length) pc.sub = o.sub.filter((q) => q.mesh.i.length);
    if (o.notes) pc.notes = o.notes;
    if (o.wall) pc.wall = o.wall;                                   // (la pared, para la vista Cama: ajustes_impresion.js)
    return pc;
  };
  const twoSides = (id, name, group, fill, axes, ex, o = {}) => {     // derecha + su espejo
    const b = H.newBuf(), subs = []; fill(b, subs);
    mk(id.replace('#', 'R'), name, group, b, axes, ex, { ...o, side: 1, sub: subs });   // (nombre del lado derecho; el izquierdo sale solo)
    const b2 = H.newBuf(); Object.assign(b2, mirrorMesh(b));
    mk(id.replace('#', 'L'), name.replace('derech', 'izquierd'), group, b2, axes, [ex[0], -ex[1], ex[2]], { ...o, side: -1, sub: subs.map((q) => ({ ...q, mesh: mirrorMesh(q.mesh) })) });
  };
  const solidMass = (vol, area) => { const sh = Math.min(vol, area * 0.8); return (sh + 0.15 * Math.max(0, vol - sh)) * rho; };
  const nfus = Math.max(H.nfus, 1), segs = fon ? segmentsOf(d, 'fuselage') : [], segOf = (X) => { let k = 0; segs.forEach(([a], i) => { if (a <= X) k = i; }); return k; };
  const exF = (X) => 40 * segOf(X);

  if (fon) fuselage();
  function fuselage() {
    const n = segs.length, NP = 64, pod = N.kind === 'pod_boom' || N.kind === 'twin_boom', names = segNames(pod ? 'Góndola' : 'Fuselaje', n, ['morro', pod ? 'detrás' : 'cola']), wall = f.wall, L = F.Ln, brk = F.breaks(), T = edfData(d), nm = noseMotor(d);
    const ringAt = (X, off = 0) => { const p = off ? F.eroded(X, off) : F.prof(X), r = []; for (let k = 0; k <= NP; k++) { const [y, z] = ringPt(p, -Math.PI / 2 + TAU * k / NP); r.push([X, y, z, X / L, (z - p[1] + p[3]) / (p[2] + p[3]), 0]); } return r; };
    const win = windowPolys(d);
    segs.forEach(([a, b], i) => {
      if (b - a < 0.5) return;
      const xs = [a]; for (const x of [...brk.filter((q) => q > a + 0.3 && q < b - 0.3), b]) { const p = xs[xs.length - 1], m = Math.ceil((x - p) / 14); for (let k = 1; k < m; k++) xs.push(p + (x - p) * k / m); xs.push(x); }
      const buf = H.newBuf(), subs = [], R = xs.map((x) => ringAt(x));
      buf.grid(R);
      if (i === 0 && F.mouth) {                                      // boca abierta: labio redondeado y conducto oscuro
        const l = [[2, 0], [1, 0.1], [0.4, 0.3], [0, 0.7], [0, 1.9], [0.5, 2.2], [1.2, LIP_T], [5, LIP_T]].map(([x, o]) => ringAt(x, o)); buf.grid(l);
        const D = new Buf(), z = ringAt(60, LIP_T + 0.6); D.grid([ringAt(5, LIP_T + 0.1), z]); D.fan(mid(z), z); subs.push({ kind: 'dark', mesh: meshOf(D) });
      } else buf.fan(mid(R[0]), R[0]);
      if (i === n - 1 && T) {                                        // tobera abierta: borde + tubo oscuro
        const E = (x, r) => Array.from({ length: NP + 1 }, (_, k) => { const q = -Math.PI / 2 + TAU * k / NP; return [x, r * Math.cos(q), T.z + r * Math.sin(q)]; });
        buf.grid([R[R.length - 1], E(L, T.r_e + 1.2), E(L - 61, T.r_e + 1.2)]); buf.fan([L - 61, 0, T.z], E(L - 61, T.r_e + 1.2));
        const D = new Buf(); D.grid([E(L, T.r_e + 1.2), E(L - 2, T.r_e), E(L - 60, T.r_e)]); D.fan([L - 60, 0, T.z], E(L - 60, T.r_e)); subs.push({ kind: 'duct', mesh: meshOf(D) });
      } else buf.fan(mid(R[R.length - 1]), R[R.length - 1]);
      const W = windowMesh(win, a, b, F); if (W) subs.push({ kind: 'window', mesh: W });
      const hs = N.kind === 'profile' ? profileHoles().filter((P) => { const c = P.reduce((q, p) => q + p[0], 0) / P.length; return c >= a && c < b; }) : [];
      if (hs.length) { const D = new Buf(); for (const P of hs) for (const y of [-F.W / 2 - 0.06, F.W / 2 + 0.06]) { const E = [...P, P[0]].map(([x, z]) => [x, y, z]); D.fan(mid(E), E); } subs.push({ kind: 'dark', mesh: meshOf(D) }); }
      const o = openCockpit(d, a, b, F); if (o) subs.push({ kind: 'dark', mesh: o });
      const pc = { id: `fus_${i + 1}`, name: names[i], group: 'fuselage', kind: 'fuselage', side: 0, seg: [a, b], index: i, count: n };
      finish(pc, buf, 0, tenonExtra(d, 'fuselage', i, n), [40 * i, 0, 0]);
      pc.mass_g = N.kind === 'profile' ? solidMass(pc.dims[0] * 0.8 * pc.dims[2] * pc.dims[1], pc.area) : pc.area * wall * rho + (nm && ((i === 0 && !nm.back) || (i === n - 1 && nm.back)) ? Math.PI * nm.a * nm.b * 3 * rho : 0);
      if (subs.length) pc.sub = subs;
    });
    hatch(); canopy(); cowl(); intakes();
    if (N.kind === 'profile' && nm && !nm.back) {                    // tabla: bancada en U que abraza el morro
      const q = H.newBuf(), m = mountSize(e.pattern), g = F.W / 2 + clear / 2; box(q, -3.2, -0.1, -m / 2, m / 2, nm.z - m / 2, nm.z + m / 2);
      for (const s of [1, -1]) prism(q, [[-0.2, nm.z - m / 2], [30, nm.z - 9], [30, nm.z + 9], [-0.2, nm.z + m / 2]], 'y', s * g, s * (g + 3.2));
      mk('motor_mount', 'Bancada del motor', 'cowl', q, 0, [-35, 0, 0], { mass: (m * m * 3.1 + 2 * 3.2 * 30 * (m + 18) / 2) * rho });
    }
  }
  // triángulos de aligerado de la tabla (como _profile_pieces del servidor)
  function profileHoles() {
    const L = F.Ln, Lt = +P.tenon_len || 12, cuts = cutsOf(d, 'fuselage'), out = [], m = 7.5, T = (x) => F.top(x) - m, Bt = (x) => F.bot(x) + m;
    const sb = ['wing', 'wing2', 'wing3', 'htail', 'vtail'].filter((k) => isOn(d, k)).map((k) => { const S = surf(d, k); if (S.vertical) return [S.x, S.x + S.cr, S.z, S.z + S.L]; const R = sectionRes(d, k, 0, getAf), Q = secFrame(S, 0), Z = []; for (const x of [0, .1, .3, .5, .8, 1]) Z.push(Q(x, zAt(R, x, 'up'))[2], Q(x, zAt(R, x, 'lo'))[2]); return [S.x, S.x + S.cr, Math.min(...Z), Math.max(...Z)]; });
    const inset = (A) => {
      const c = [0, 1].map((k) => (A[0][k] + A[1][k] + A[2][k]) / 3), area = Math.abs((A[1][0] - A[0][0]) * (A[2][1] - A[0][1]) - (A[1][1] - A[0][1]) * (A[2][0] - A[0][0])) / 2, per = [0, 1, 2].reduce((s, k) => s + Math.hypot(A[k][0] - A[(k + 2) % 3][0], A[k][1] - A[(k + 2) % 3][1]), 0), k = 1 - 4 / Math.max(2 * area / Math.max(per, 1e-9), 1e-6);
      if (k < 0.3) return null;
      const Q = A.map((p) => [c[0] + (p[0] - c[0]) * k, c[1] + (p[1] - c[1]) * k]), R = [];
      for (let i = 0; i < 3; i++) for (const t of [Q[(i + 2) % 3], Q[(i + 1) % 3]]) { const dx = t[0] - Q[i][0], dz = t[1] - Q[i][1], l = Math.hypot(dx, dz), w = Math.min(3, 0.2 * l) / l; R.push([Q[i][0] + dx * w, Q[i][1] + dz * w]); }
      return R;
    };
    let x = nm34(), k = 0;
    while (x < L - 40) {
      const cell = clamp(0.75 * (F.top(x) - F.bot(x)), 26, 75), p = x, q = Math.min(x + cell, L - 16), c = (p + q) / 2, A = inset(k % 2 === 0 ? [[p, Bt(p)], [q, Bt(q)], [c, T(c)]] : [[p, T(p)], [c, Bt(c)], [q, T(q)]]);
      x += cell * 0.62; k++;
      if (!A) continue;
      const lo = [Math.min(...A.map((v) => v[0])), Math.min(...A.map((v) => v[1]))], hi = [Math.max(...A.map((v) => v[0])), Math.max(...A.map((v) => v[1]))];
      if (cuts.some((v) => Math.abs((lo[0] + hi[0]) / 2 - v) < Lt + 6 + (hi[0] - lo[0]) / 2)) continue;
      if (!sb.some((b) => b[0] - 7 < hi[0] && b[1] + 7 > lo[0] && b[2] - 7 < hi[1] && b[3] + 7 > lo[1])) { out.push(A); continue; }
      const on = sb.filter((b) => b[0] - 7 < q && b[1] + 7 > p), x0 = p + 4, x1 = q - 4; if (!on.length) continue;
      for (const up of [true, false]) { const z0 = up ? Math.max(...on.map((b) => b[3])) + 8 : Math.max(F.bot(x0), F.bot(x1)) + m, z1 = up ? Math.min(F.top(x0), F.top(x1)) - m : Math.min(...on.map((b) => b[2])) - 8, r = 2.5; if (z1 - z0 > 9 && x1 - x0 > 9) out.push([[x0 + r, z0], [x1 - r, z0], [x1, z0 + r], [x1, z1 - r], [x1 - r, z1], [x0 + r, z1], [x0, z1 - r], [x0, z0 + r]]); }
    }
    return out;
  }
  function nm34() { return F.closed_nose ? 22 : 34; }
  // tapa: la franja del casco por encima (o por debajo) del plano z, un pelo por fuera para que se vea la junta
  function lid(id, name, x0, x1, z, up, ex) {
    if (x1 - x0 < 15) return;
    const buf = H.newBuf(), NU = 22, nx = Math.max(4, Math.ceil((x1 - x0) / 7)), o = up ? 0.45 : -0.45;
    buf.grid(linspace(x0, x1, nx).map((X) => { const w = Math.max(F.halfW(X, z), 1), p = F.prof(X); return Array.from({ length: NU + 1 }, (_, k) => { const y = w * Math.sin(-Math.PI / 2 + Math.PI * k / NU), q = F.zAt(X, y, up) + o; return [X, y * 1.004, q, X / F.Ln, (q - p[1] + p[3]) / (p[2] + p[3]), 0]; }); }));
    const pc = { id, name, group: 'hatch', kind: 'fuselage', side: 0, seg: [x0, x1], index: 0, count: 1 };
    finish(pc, buf, 2, 0, ex); pc.explode = ex.slice(); pc.mass_g = pc.area * f.wall * rho * 0.85;
  }
  function hatch() {
    const h = f.hatch; if (!h.on) return;
    const x0 = Math.max(+h.x0 || 0, 2), x1 = Math.min(x0 + (+h.len || 0), F.Ln - 2), up = h.side !== 'bottom';
    if (x1 - x0 < 15) return;
    const P = linspace(x0, x1, 17).map((X) => F.prof(X)), bm = Math.min(...P.map((p) => (p[2] + p[3]) / 2));
    lid('hatch', 'Tapa de batería', x0, x1, up ? Math.min(...P.map((p) => p[1] + p[2])) - 0.6 * bm : Math.max(...P.map((p) => p[1] - p[3])) + 0.6 * bm, up, [exF(x0), 0, up ? 45 : -45]);
  }
  function canopy() {
    const c = f.canopy; if (!c.on) return;
    if (['bubble', 'razorback', 'glider'].includes(c.kind)) {
      const b = H.newBuf(); domeMesh(b, dome(F, c.kind, c.x0, c.len, c.w, c.h));
      mk('canopy', c.hatch ? 'Cabina (tapa de batería)' : 'Cabina', 'canopy', b, 2, [exF(c.x0), 0, 55], { seg: [c.x0, c.x0 + c.len], wall: 0.7, notes: c.hatch ? ['Se quita entera: debajo va la batería.'] : [] });
    } else if (c.kind === 'open') {
      const k = cockpit(N), b = H.newBuf(); domeMesh(b, dome(F, 'headrest', ...k.head));
      mk('headrest', 'Apoyacabezas', 'canopy', b, 0, [0, 0, 60], { seg: [k.head[0], k.head[0] + k.head[1]] });
      const w = H.newBuf(), zt = F.top(k.x0) + k.h, arc = (cx, q, z, off) => linspace(-0.42 * Math.PI, 0.42 * Math.PI, 22).map((t) => { const y = q * (0.46 * k.w - off) * Math.sin(t), x = cx - q * (0.36 * k.w - off) * Math.cos(t); return [x, y, z == null ? F.zAt(clamp(x, 0, F.Ln), y) - 0.5 : z]; });
      const cx = k.x0 + 0.10 * k.len, A = arc(cx, 1, null, 0), Bt = arc(cx + 0.55 * k.h, 0.82, zt, 0), Ai = arc(cx, 1, null, 1.2), Bi = arc(cx + 0.55 * k.h, 0.82, zt, 1.2);
      w.grid([A, Bt]); w.grid([Bi, Ai]); w.grid([Bt, Bi]); w.grid([Ai, A]); w.grid([[A[0], Bt[0]], [Ai[0], Bi[0]]]); w.grid([[A[21], Bt[21]], [Ai[21], Bi[21]]]);
      mk('windscreen', 'Parabrisas', 'canopy', w, 2, [-15, 0, 60], { seg: [k.x0 - 0.36 * k.w, k.x0], wall: 0.6 });
    }
  }
  function cowl() {
    const c = f.cowl, m = noseMotor(d); if (c.kind === 'none' || !m || m.back) return;
    const p = F.prof(0), zf = m.z, q = shapeTab('cowl_shapes', c.kind), K = 48, b = H.newBuf(), subs = [];
    const ring = (s, k = 1, X = -c.len * s) => Array.from({ length: K + 1 }, (_, i) => { const [y, z] = ringPt(p, -Math.PI / 2 + TAU * i / K); return [X, y * k * q(s)[0], zf + (z - zf) * k * q(s)[0], 0.5 - s / 2, (z - p[1] + p[3]) / (p[2] + p[3]), 0]; });
    const S = linspace(0, 1, 16).map((s) => ring(s)), mouth = c.kind === 'radial' ? 0.80 : 0.42;
    b.grid(S); b.fan([0, 0, zf], ring(0)); const bot = ring(1, mouth, -c.len * 0.34);
    b.grid([ring(1), ring(1, 0.965, -c.len - 1.6), ring(1, mouth + 0.02, -c.len - (c.kind === 'radial' ? 1.6 : 2.2)), ring(1, mouth, -c.len + 1), bot]); b.fan([-c.len * 0.34, 0, zf], bot);
    const D = new Buf(); D.grid([ring(1, mouth * 0.99, -c.len + 1), ring(1, mouth * 0.97, -c.len * 0.35)]); D.fan([-c.len * 0.35, 0, zf], ring(1, mouth * 0.97, -c.len * 0.35)); subs.push({ kind: 'dark', mesh: meshOf(D) });
    if (c.kind !== 'radial') { const Y = new Buf(), a = p[0] * q(1)[0], h = (p[2] + p[3]) / 2 * q(1)[0]; for (const sg of [1, -1]) { const rc = 0.42 * Math.min(a, h) + 2.6, ph = linspace(-48 * D2R, 48 * D2R, 13), at = (ry, rz) => ph.map((t) => [-c.len - 2.7, sg * ry * Math.cos(t), zf + rz * Math.sin(t)]); if (0.84 * a - rc > 2) Y.grid([at(rc, rc), at(0.84 * a, 0.84 * h)]); } subs.push({ kind: 'dark', mesh: meshOf(Y) }); }
    if (c.kind === 'scoop') {
      const R = linspace(0, 1, 14).map((s) => { const a = 0.42 * p[0], k = q(s)[0], kk = 0.45 * p[3] * k, zc = zf - (zf - (p[1] - p[3])) * k + kk, dz = 0.34 * p[0] * Math.sin(Math.PI / 2 * Math.min(1, s / 0.6)); return linspace(0, Math.PI, 17).map((t) => [-c.len * s, a * Math.cos(t), zc - (kk + dz) * Math.sin(t)]); });
      const RC = R.map((r) => [...r, r[0]]); loft(b, RC); const last = R[R.length - 1], dk = new Buf(), M = mid([...last, last[0]]);
      const E = last.map((v) => [v[0] - 0.5, M[1] + (v[1] - M[1]) * 0.8, M[2] + (v[2] - M[2]) * 0.8]); dk.fan([M[0] - 0.5, M[1], M[2]], [...E, E[0]]); subs.push({ kind: 'dark', mesh: meshOf(dk) });
    }
    mk('cowl', { round: 'Carenado del motor', radial: 'Carenado radial', scoop: 'Carenado con toma' }[c.kind], 'cowl', b, 0, [-45, 0, 0], { seg: [-c.len, 0], wall: 0.7, sub: subs });
  }
  function intakes() {
    const T = edfData(d); if (!T) return;
    if (T.mouth) grid(); else side();
    function grid() {                                                // rejilla que se pega dentro del labio (intake_grid del servidor)
      const b = H.newBuf(), p = F.eroded(2, LIP_T + 0.15), q = F.eroded(2, LIP_T + 1.75), R = (v, X) => Array.from({ length: 41 }, (_, k) => [X, ...ringPt(v, TAU * k / 40)]), s = [];
      b.grid([R(p, 1.4), R(p, 2.6)]); b.grid([R(p, 2.6), R(q, 2.6), R(q, 1.4), R(p, 1.4)]);
      for (const [, y0, y1, z0, z1] of gridBars(p)) box(b, 1.4, 2.6, y0, y1, z0, z1);
      mk('intake_grid', 'Rejilla de la boca', 'duct', b, 0, [-35, 0, 0], { mass: gridArea(p) * 1.2 * rho });
    }
    function side() {
    const sec = (X, off = 0, X1 = X) => { const v = clamp((X - T.Xi) / (T.Xj - T.Xi), 0, 1), p = Math.max(1 - v * v * (3 - 2 * v), 0.02), Q = F.prof(X), a = Q[0], zc = Q[1] - 0.03 * F.H, o = T.wi * p - off, hh = T.hi / 2 - off, base = Math.min(6, a * 0.2);
      return linspace(-Math.PI / 2, Math.PI / 2, 22).map((t) => { const s = Math.sin(t), c = Math.max(Math.cos(t), 0); return [X1, a - base + (o + base) * c ** (2 / 3.4), zc + hh * Math.sign(s) * Math.abs(s) ** (2 / 3.4), X / F.Ln, 0.5 + 0.4 * s, 0]; }); };
    twoSides('intake_#', 'Toma de aire derecha', 'duct', (b, subs) => {
      b.grid(linspace(T.Xi, T.Xj, 22).map((X) => sec(X)));
      const o = sec(T.Xi), q = sec(T.Xi, 1.4); b.grid([o, q]);
      const D = new Buf(); D.grid([q, sec(T.Xi, 1.8, T.Xi + 14)]); const z = sec(T.Xi, 1.8, T.Xi + 14); D.fan(mid([...z, z[0]]), [...z, z[0]]); subs.push({ kind: 'dark', mesh: meshOf(D) });
    }, [0, 1], [0, 40, 0], { seg: [T.Xi, T.Xj], wall: 1.2 });
    }
    const b = H.newBuf(), E = (x, r) => Array.from({ length: 41 }, (_, k) => { const q = TAU * k / 40; return [x, r * Math.cos(q), T.z + r * Math.sin(q)]; }), L = F.Ln;
    const xt = T.x + T.len + 1, rt = (X) => T.r_t + (T.r_e - T.r_t) * clamp((X - xt) / (L + 2 - xt), 0, 1) ** 2, Xt = linspace(xt, L, 6), pf = F.prof(L)[0];   // se estrecha hacia la tobera; pestaña enrasada con el fuselaje
    b.grid([...Xt.map((X) => E(X, rt(X) + 1)), E(L, pf), E(L + 2, pf), ...linspace(L + 2, xt, 7).map((X) => E(X, rt(X))), E(xt, rt(xt) + 1)]);
    mk('duct_tail', 'Tubo de escape', 'duct', b, 0, [90, 0, 0], { seg: [T.x + T.len, L], wall: 0.6 });
    const xa = T.x - 6, xb = T.x + T.len + 8, Ps = linspace(xa, xb, 9).map((X) => F.prof(X)), zp = Math.max(...Ps.map((p) => p[1] - p[3])), zm = Math.min(...Ps.map((p) => p[1]));
    let z = zm; for (const q of linspace(zp + 4, zm, 25)) if (Math.min(...linspace(xa, xb, 5).map((X) => F.halfW(X, q, f.wall))) >= T.D / 2 + 6.1) { z = q; break; }
    lid('hatch_edf', 'Tapa de la turbina', xa, xb, z, false, [exF(xa), 0, -45]);
  }
  // ---- góndolas
  for (const n of nacelles(d, getAf)) {
    const b = H.newBuf(), subs = [], tab = shapeTab('nacelle_shapes', n.kind === 'edf' ? 'edf' : 'prop'), U = linspace(0, 1, 26);
    const X = (u) => n.push ? n.Xf + n.N * (1 - u) : n.Xf + n.N * u, sec = (u) => { const [r, dz] = tab(u); return [X(u), n.y, n.z + dz * (n.pylon ? n.D * 0.3 : n.D), r * n.D / 2, r * n.D / 2, 2]; };
    if (n.kind === 'prop') rows(b, U.map(sec));
    else {
      rows(b, U.map(sec), false, false);
      const dt = shapeTab('nacelle_shapes', 'duct'), R = e.edf_d / 2, ring = (u, r) => ell(n.y, n.z, r, r, 2, 32).map(([y, z]) => [X(u), y, z]), so = (u) => tab(u)[0] * n.D / 2, si = (u) => dt(u)[0] * R;
      b.grid([ring(0, so(0)), ring(0, si(0))]); b.grid([ring(1, si(1)), ring(1, so(1))]);
      const D = new Buf(); D.grid(linspace(0, 1, 12).map((u) => ring(u, si(u)))); subs.push({ kind: 'duct', mesh: meshOf(D) });
      b.grid([0, 0.12, 0.62, 1].map((u) => ring(u, si(u) + (u === 0 || u === 1 ? 0 : 0.5))));
    }
    if (n.fair) { const w = H.newBuf(), at = (z, q = 0) => { const [x, a, t] = pylonAt(n, z); return ell(0, 0, 1, 1, 2, 28).map(([u, v]) => [x + u * (a + q), v * (t + q), z]); }; loft(w, [at(Math.min(n.low, n.zb), 5), at(n.zb + 1.5, 5), at(n.zb + 5), at(n.zt), at(n.z - 0.3 * n.D)]); mk('pylon', 'Pilón del motor', 'nacelle', w, 2, [0, 0, 90], { wall: 1.4 }); }
    else if (n.pylon) { const c = 0.62 * n.N, xc = n.Xf + 0.45 * n.N, w = H.newBuf(), at = (z, k = 1, q2 = 0) => ell(0, 0, 0.5, 0.5, 2, 28).map(([a, q]) => [xc + a * (c + q2) * k, q * (0.34 * n.D + q2) * k, z]); loft(w, [at(n.zb - 3, 1, 9), at(n.zb + 1.5, 1, 9), at(n.zb + 5), at(n.z - 0.3 * n.D)]); mk('pylon', 'Pilón del motor', 'nacelle', w, 2, [0, 0, 90], { wall: 1.4 }); }
    else if (n.kind === 'edf' && !n.tail) prism(b, [[n.Xf + 0.30 * n.N, n.z + n.D * 0.42], [n.Xf + 0.92 * n.N, n.z + n.D * 0.40], [n.Xf + 1.02 * n.N, n.zw + 3], [n.Xf + 0.40 * n.N, n.zw + 3]], 'y', n.y - 3, n.y + 3);
    else if (n.tail) { const s = Math.sign(n.y); prism(b, [[n.Xf + 0.30 * n.N, s * (n.hw - 3)], [n.Xf + 0.92 * n.N, s * (n.hw - 3)], [n.Xf + 0.86 * n.N, n.y - s * n.D * 0.42], [n.Xf + 0.36 * n.N, n.y - s * n.D * 0.42]], 'z', n.z - 3, n.z + 3); }
    const cnt = nacelles(d, getAf).filter((q) => q.sg > 0).length, side = n.sg > 0 ? 'derecha' : 'izquierda', nm = n.sg === 0 ? 'Góndola del motor' : n.kind === 'edf' ? `Góndola de turbina ${side}` : `Góndola ${side}${cnt > 1 ? ` ${n.n}` : ''}`;
    mk(n.id, nm, 'nacelle', b, 0, n.sg === 0 ? [0, 0, 130] : n.kind === 'edf' ? [0, n.sg * 40, -40] : [-60, n.sg * 30, 0], { side: n.side, seg: [n.Xf, n.Xf + n.N], wall: 1.2, sub: subs });
  }
  strutPieces(d, getAf, N, twoSides, H);
  boomPieces(d, getAf, N, twoSides, mk, H);
  const sp = sponsons(d); if (sp) twoSides('sponson_#', 'Aleta flotante derecha', 'float', (b) => sponsonMesh(b, sp, F, box), 1, [0, 60, -30], { mass: sponsonMass(d) * rho });
  gearPieces(d, getAf, N, twoSides, mk, H, solidMass);
}

/* Rejilla de la boca: marco de 1,6 y barras de 0,8 cada 8 mm. → [[dir, y0, y1, z0, z1]…] recortadas al hueco p; gridArea: mm² de plástico */
function gridBars(p) {
  const out = [], zc = p[1] + (p[2] - p[3]) / 2, h = (p[2] + p[3]) / 2, a = p[0], w = 0.4;
  for (let k = -Math.floor((a - 2) / 8); k * 8 <= a - 2; k++) { const y = 8 * k, q = h * Math.sqrt(1 - (y / a) ** 2) - 0.8; if (q > 1) out.push([0, y - w, y + w, zc - q, zc + q]); }
  for (let k = -Math.floor((h - 2) / 8); k * 8 <= h - 2; k++) { const z = 8 * k, q = a * Math.sqrt(1 - (z / h) ** 2) - 0.8; if (q > 1) out.push([1, -q, q, zc + z - w, zc + z + w]); }
  return out;
}
const gridArea = (p) => gridBars(p).reduce((s, [, a, b, c, e]) => s + (b - a) * (e - c), 0) + Math.PI * (p[0] + (p[2] + p[3]) / 2) * 1.6;
// ---- aletas flotantes del anfibio (sponsons, amphi.js)
export function sponsons(d) { if (!isOn(d, 'fuselage')) return null; const { F, row, fuselage: f } = bodyOf(d); return sponsonData(row, F, !!(f.sponsons && f.sponsons.on), row.sponsons ? cutsOf(d, 'fuselage') : [], +((d.print || {}).tenon_len) || 12, d.print); }
export function sponsonMass(d) { const S = sponsons(d); return S ? 1.05 * (0.8 * sponsonArea(S) + S.tabs.length * 1.3 * S.th * (S.y1 - S.y0)) + S.tabs.length * 1300 + 1.2 * S.th * S.c0 : 0; }     // mm³ de una: piel de 0,8 más sus dos nervios
// ---- cabina
export function dome(F, kind, x0, len, w, h) {
  const tab = shapeTab('canopy_shapes', kind === 'bubble' && F.row.dome ? F.row.dome : kind);
  const at = (X) => { const [hh, ww, n] = tab(clamp((X - x0) / len, 0, 1)), [a, zm, ht, , nt] = F.prof(X), aw = Math.min(w / 2 * ww, 0.985 * a); return { aw, zb: zm + ht * (1 - (aw / a) ** nt) ** (1 / nt), zt: zm + ht + h * hh, n, X }; };
  return { x0, len, F, at };
}
function domeMesh(buf, D) {
  const us = [0, .015, .03, .05, .07, .09, .11, .135, .16, .185, .21, .24, .27, .305, .34, .38, .42, .47, .52, .57, .62, .67, .72, .76, .80, .835, .87, .90, .93, .95, .97, .985, 1], K = 28;
  const R = us.map((u) => {
    const q = D.at(D.x0 + u * D.len), r = [[q.X, q.aw, q.zb - 2.5]];
    for (let k = 0; k <= K; k++) { const t = Math.PI * k / K, c = Math.cos(t), s = Math.sin(t); r.push([q.X, q.aw * Math.sign(c) * Math.abs(c) ** (2 / q.n), q.zb + (q.zt - q.zb) * Math.abs(s) ** (2 / q.n)]); }
    r.push([q.X, -q.aw, q.zb - 2.5]);
    return r;
  });
  buf.grid(R);
  for (const r of [R[0], R[R.length - 1]]) { const z = [...r, r[0]]; buf.fan([r[0][0], 0, r[0][2]], z); }
  buf.grid(R.map((r) => [r[0], r[r.length - 1]]));                 // suelo: malla cerrada (el modo Corte la necesita)
}
export function cockpit(N) {
  const c = N.fuselage.canopy, h = Math.max(c.h, 8), hx = c.x0 + c.len + 3;
  return { x0: c.x0, len: c.len, cx: c.x0 + c.len / 2, w: c.w, h, head: [hx, Math.max(20, Math.min(1.7 * c.len, (N.fin != null && N.fin > hx ? Math.min(0.97 * N.F.Ln, N.fin - 4) : 0.97 * N.F.Ln) - hx)), 0.56 * c.w, 0.8 * h] };
}
// hueco de la cabina abierta: borde acolchado oscuro + fondo (sólo lo que toca el trozo [a, b])
function openCockpit(d, a, b, F) {
  const N = bodyOf(d), c = N.fuselage.canopy;
  if (!c.on || c.kind !== 'open') return null;
  const k = cockpit(N); if (k.cx < a || k.cx >= b) return null;
  const B = new Buf(), K = 44, E = (q, dz) => Array.from({ length: K + 1 }, (_, i) => { const t = TAU * i / K, co = Math.cos(t), s = Math.sin(t), x = k.cx + (k.len / 2 * q) * Math.sign(co) * Math.abs(co) ** (2 / 2.6), y = (k.w / 2 * q) * Math.sign(s) * Math.abs(s) ** (2 / 2.6); return [x, y, F.zAt(clamp(x, 0, F.Ln), y) + dz]; });
  B.grid([E(1.06, 0.2), E(1.04, 2), E(0.98, 2.2), E(0.95, 0.9)]); const e = E(0.95, 0.9); B.fan([k.cx, 0, F.zAt(k.cx, 0) + 0.9], e);
  return meshOf(B);
}
// ventanas grabadas: costados [(x, z)] y parabrisas [(y, z)] visto de frente (mm)
export function windowPolys(d) {
  const { fuselage: f, row, F } = bodyOf(d), c = f.canopy, w = row.windows;
  if (!w || !c.on || (c.kind !== 'cabin' && c.kind !== 'airliner')) return null;
  const L = F.Ln, side = (w.side || []).map((P) => P.map(([x, z]) => [x * L, z * F.H])), r = w.row;
  if (r) for (let k = 0; r.x0 + k * r.pitch <= r.x1 + 1e-9; k++) { const x = r.x0 + k * r.pitch; side.push(ell((x + r.w / 2) * L, r.z * F.H, r.w * L / 2, r.h * F.H / 2, 4, 16).slice(0, 16)); }
  let front = null;
  if (w.front) { const s = (w.front.split || 0) / 2; front = { x0: w.front.x0 * L, x1: w.front.x1 * L, polys: [1, -1].map((sg) => w.front.poly.map(([y, z]) => [(y * sg > 0 ? y : sg * s) * F.W, z * F.H])) }; }
  return { side, front };
}
function windowMesh(W, a, b, F) {
  if (!W) return null;
  const B = new Buf(), OFF = 0.35;
  const tri = (P, at) => {                                           // polígono convexo → abanico subdividido, pegado a la piel
    const c = [P.reduce((s, p) => s + p[0], 0) / P.length, P.reduce((s, p) => s + p[1], 0) / P.length], RINGS = 7, edge = [];
    P.forEach((p, i) => { const q = P[(i + 1) % P.length], m = Math.max(1, Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / 5)); for (let k = 0; k < m; k++) edge.push([p[0] + (q[0] - p[0]) * k / m, p[1] + (q[1] - p[1]) * k / m]); });
    edge.push(edge[0]);
    B.grid(linspace(0.001, 1, RINGS).map((t) => edge.map(([u, v]) => at(c[0] + (u - c[0]) * t, c[1] + (v - c[1]) * t))));
  };
  for (const P of W.side) {
    const xc = P.reduce((s, p) => s + p[0], 0) / P.length; if (xc < a || xc >= b) continue;
    for (const sg of [1, -1]) tri(P, (x, z) => [x, sg * (F.halfW(clamp(x, 0, F.Ln), z) + OFF), z]);
  }
  if (W.front && (W.front.x0 + W.front.x1) / 2 >= a && (W.front.x0 + W.front.x1) / 2 < b) for (const P of W.front.polys) tri(P, (y, z) => {
    let lo = W.front.x0 - 0.02 * F.Ln, hi = W.front.x1 + 0.03 * F.Ln;                         // primera X donde la piel pasa por (y, z)
    for (let k = 0; k < 18; k++) { const m = (lo + hi) / 2; if (F.halfW(m, z) >= Math.abs(y) && F.top(m) >= z) hi = m; else lo = m; }
    return [hi - OFF * 1.5, y, z + OFF * 0.6];
  });
  return B.i.length ? meshOf(B) : null;
}

// ---- montantes entre alas, cabaña y tornapuntas (strut_data del servidor)
// fracción de cuerda del pie de un montante, corrida si cae sobre un larguero
function footFrac(d, k, st, fr, half = 7) {
  const S = surf(d, k), a = wingAt(d, k, st, 0, 'mid')[0], c = chordAt(S, clamp(st / S.L, 0, 1));
  let X = wingAt(d, k, st, fr, 'mid')[0];
  for (const sp of d[k].spars || []) { const xs = a + +sp.pos * c, r = +sp.d / 2 + 1.6; if (Math.abs(X - xs) < half + r) X = xs + (half + r) * (X >= xs ? 1 : -1); }
  return (Math.min(Math.max(X, a + half + 3), a + 0.70 * c - half) - a) / c;
}
// corre un montante para que no caiga en un corte ni en un quiebro
function clearY(d, y) {
  const Lt = +((d.print || {}).tenon_len) || 12, bad = wingKinds(d).flatMap((k) => cutsOf(d, k)), L = Math.min(...wingKinds(d).map((k) => spanH(d, k))), cand = [y];
  for (let v = 2; v < 60; v += 2) cand.push(y - v, y + v);
  return cand.find((q) => q > 12 && q < L - 12 && bad.every((b) => Math.abs(q - b) > Lt + 7)) ?? y;
}
export const strutLayout = memoPer('str', (d) => {
  const { struts: st, F } = bodyOf(d), out = { wing: [], cabanes: [], cabane: null, brace: null }, fon = isOn(d, 'fuselage');
  if (!st || !st.on) return out;
  if (st.kind === 'wing') {
    if (!fon) return out;
    const L = spanH(d, 'wing'), y = clearY(d, st.y[0] * L), fr = footFrac(d, 'wing', y, 0.35, st.chord / 2 + 1), q = wingAt(d, 'wing', y, fr, 'lo'), X = clamp(wingAt(d, 'wing', 0, 0.35, 'mid')[0], 20, F.Ln - 20), zb = F.bot(X) + 0.14 * F.H;
    if (q[2] - zb >= 25) out.brace = { p: [X, F.halfW(X, zb), zb], q, s: y };
    return out;
  }
  const W = wingKinds(d).filter((k) => ['main', 'upper', 'lower', 'middle'].includes(roleOf(d, k))).sort((a, b) => wingAt(d, a, 0, 0.25, 'mid')[2] - wingAt(d, b, 0, 0.25, 'mid')[2]);
  if (W.length < 2) return out;
  const feet = (kind, lo, hi, y) => {
    const fr = kind === 'I' ? [0.18, 0.56] : [0.14, 0.60], pt = (k, f, side) => { const S = surf(d, k), t = clamp(stationAt(S, y), 0, S.L), p = wingAt(d, k, t, footFrac(d, k, t, f), side); return [p[0], p[2]]; };
    const H = fr.map((f) => pt(hi, f, 'lo'));
    const Lo = lo ? (kind === 'V' ? [0.40] : fr).map((f) => pt(lo, f, 'up')) : H.map(([x]) => { const X = clamp(x, 14, F.Ln - 14); return [X, F.zAt(X, y)]; });
    return { H, Lo };
  };
  const Lm = Math.min(...W.map((k) => spanH(d, k)));
  st.y.forEach((fy, i) => { const y = clearY(d, fy * Lm); W.slice(1).forEach((hi, j) => out.wing.push({ n: i * (W.length - 1) + j + 1, y, lo: W[j], hi, kind: st.kind, ...feet(st.kind, W[j], hi, y) })); });
  if (st.cabane && fon) {
    let lo = null; const cn = bodyOf(d).fuselage.canopy || {};         // del lomo a la primera ala que queda por encima, y de ésa a la siguiente
    for (const hi of W) {
      const x0 = wingAt(d, hi, 0, 0, 'mid')[0], cr = +d[hi].root_chord, zt = F.top(clamp(x0 + 0.3 * cr, 0, F.Ln)), zh = wingAt(d, hi, 0, 0.3, 'lo')[2];
      if (zh <= zt + 1) { if (wingAt(d, hi, 0, 0.3, 'up')[2] > zt + 1) lo = hi; continue; }    // medio enterrada en el lomo: la cabaña se apoya en ella
      let y = 0.36 * F.W;
      if (!lo && cn.on && ['bubble', 'razorback', 'glider'].includes(cn.kind) && x0 - 5 < cn.x0 + cn.len && x0 + 0.70 * cr > cn.x0) y = Math.max(y, Math.min(cn.w / 2 + st.t / 2 + 2, 0.46 * F.W));   // abraza la cúpula por fuera
      y = Math.max(y, 7);
      if (zh - (lo ? wingAt(d, lo, 0, 0.3, 'up')[2] : zt) > 12) out.cabanes.push({ n: out.cabanes.length + 1, y, lo, hi, kind: 'N', cabane: true, ...feet('N', lo, hi, y) });
      lo = hi;
    }
    out.cabane = out.cabanes[0] || null;
  }
  for (const m of [...out.wing, ...out.cabanes]) m.polys = strutPolys(m, st.chord);
  return out;
});
// polígonos (x, z) de un montante plano: barras y zapatas, como strut_piece del servidor
function strutPolys(m, chord) {
  const E = 3, up = (p) => [p[0], p[1] + E], dn = (p) => [p[0], p[1] - E], { H, Lo } = m, cb = chord * (m.cabane ? 0.62 : 1), mix = (p, q, r) => [p[0] + (q[0] - p[0]) * r, p[1] + (q[1] - p[1]) * r], dx = (p, v) => [p[0] + v, p[1]];
  const bar2 = (p, q, w) => { const x = q[0] - p[0], z = q[1] - p[1], l = Math.hypot(x, z) || 1, nx = -z / l * w / 2, nz = x / l * w / 2; return [[p[0] - nx, p[1] - nz], [q[0] - nx, q[1] - nz], [q[0] + nx, q[1] + nz], [p[0] + nx, p[1] + nz]]; };
  if (m.kind === 'I') { const a = up(H[0]), b = up(H[1]), e = dn(Lo[1]), g = dn(Lo[0]), w = 0.24, w2 = (p, q, r, s, t) => mix(mix(p, q, t), mix(r, s, t), w); return [[dx(g, -6), dx(e, 6), w2(e, b, g, a, 0.3), w2(e, b, g, a, 0.7), dx(b, 6), dx(a, -6), w2(a, g, b, e, 0.3), w2(a, g, b, e, 0.7)]]; }
  const B2 = m.kind === 'V' ? [[dn(Lo[0]), up(H[0])], [dn(Lo[0]), up(H[1])]] : m.kind === 'X' ? [[dn(Lo[0]), up(H[1])], [dn(Lo[1]), up(H[0])]]
    : [[dn(Lo[0]), up(H[0])], [dn(Lo[1]), up(H[1])], [[Lo[1][0], Lo[1][1] + cb * 0.3], [H[0][0], H[0][1] - cb * 0.3]]];
  const P = B2.map(([p, q], k) => bar2(p, q, k < 2 ? cb : cb * 0.6));
  for (const [q, sg] of [...H.map((p) => [p, 1]), ...Lo.map((p) => [p, -1])]) P.push([[q[0] - 10, q[1] + sg * E], [q[0] + 10, q[1] + sg * E], [q[0] + cb * 0.4, q[1] - sg * 8], [q[0] - cb * 0.4, q[1] - sg * 8]]);
  return P;
}
function strutPieces(d, getAf, N, twoSides) {
  const st = N.struts, S = strutLayout(d, getAf); if (!st || !st.on) return;
  const plate = (buf, m) => { for (const P of m.polys) prism(buf, P, 'y', m.y - st.t / 2, m.y + st.t / 2); };
  for (const s of S.wing) twoSides(`strut_#${s.n}`, `Montante derecho${S.wing.length > 1 ? ` ${s.n}` : ''}`, 'strut', (b) => plate(b, s), 1, [0, 30, 30], { seg: [s.y, s.y], wall: st.t / 2 * 0.4 });
  for (const s of S.cabanes) twoSides(s.n === 1 ? 'cabane_#' : `cabane${s.n}_#`, `Montante de cabaña derecho${s.n === 1 ? '' : ' (alto)'}`, 'strut', (b) => plate(b, s), 1, [0, 10, 30], { wall: st.t / 2 * 0.4 });
  if (S.brace) twoSides('strut_#1', 'Tornapunta derecho', 'strut', (b) => {
    const { p, q } = S.brace, c = st.chord / 2, t = st.t, fx = (y) => p[0] + (q[0] - p[0]) * (y - p[1]) / Math.max(q[1] - p[1], 1e-6), l = Math.hypot(q[1] - p[1], q[2] - p[2]) || 1, u = [(q[1] - p[1]) / l, (q[2] - p[2]) / l];
    const A = [p[1] - 3 * u[0], p[2] - 3 * u[1]], E = [q[1] + 3 * u[0], q[2] + 3 * u[1]], n = [-u[1] * t / 2, u[0] * t / 2];
    for (const P of [[[A[0] - n[0], A[1] - n[1]], [E[0] - n[0], E[1] - n[1]], [E[0] + n[0], E[1] + n[1]], [A[0] + n[0], A[1] + n[1]]], [[q[1] - 9, q[2] + 1.5], [q[1] - t / 2, q[2] - 7], [q[1] + t / 2, q[2] - 7], [q[1] + 9, q[2] + 1.5]], [[p[1] - 3, p[2] - 8], [p[1] + 7, p[2] - t / 2], [p[1] + 7, p[2] + t / 2 + 1], [p[1] - 3, p[2] + 8]]]) loft(b, [-c, c].map((o) => [...P, P[0]].map(([y, z]) => [fx(y) + o, y, z])));
  }, 1, [0, 25, -30], { wall: st.t / 2 * 0.4 });
}
// ---- tubos de cola y sus soportes (boom_data, boom_mount_piece y tail_mount_piece del servidor)
export const boomLayout = memoPer('boo', (d) => {
  const { fuselage: f, F, kind } = bodyOf(d);
  if (kind === 'pod_boom' && isOn(d, 'fuselage')) return [{ twin: false, y: 0, z: F.zc(F.Ln), d: f.boom.d, x0: F.Ln - 52, x1: f.boom.x1 }];
  const b = f.booms; if (!b || !b.on) return [];
  const S = surf(d, 'wing'), y = Math.min(b.y, S.L - 15), st = clamp(stationAt(S, y), 0, S.L), zs = linspace(0.06, 0.80, 12).map((q) => wingAt(d, 'wing', st, q, 'lo')[2]);
  return [{ twin: true, y, z: b.z ?? Math.min(...zs) - b.d / 2 - 2.4, d: b.d, x0: b.x0, x1: b.x1, xa: wingAt(d, 'wing', st, 0.06, 'mid')[0], xb: wingAt(d, 'wing', st, 0.80, 'mid')[0], st }];
});
function boomPieces(d, getAf, N, twoSides, mk, H) {
  for (const b of boomLayout(d, getAf)) {
    const r = b.d / 2;
    if (b.twin) twoSides('boom_mount_#', 'Soporte derecho del tubo de cola', 'boom_mount', (q) => {
      const w = r + 3, xs = linspace(b.xa, b.xb, 14), z1 = (X) => (surfZ(d, 'wing', X, b.y, 'lo') ?? b.z + r + 2.4) + 1;
      loft(q, xs.map((X) => { const zt = Math.max(z1(X), b.z + 0.2 * r), P = [[-w, b.z - 0.4 * r], [-0.62 * w, b.z - r - 2.4], [0.62 * w, b.z - r - 2.4], [w, b.z - 0.4 * r], [w, zt], [-w, zt]]; return [...P, P[0]].map(([u, z]) => [X, b.y + u, z]); }));
    }, [2, 0], [0, 20, -45], { wall: 1.6 });
    // bloque de cola: abraza el tubo y el estabilizador / la deriva
    let w = r + 3; const xs = [], zs = [b.z];
    if (isOn(d, 'htail')) { const S = surf(d, 'htail'), tipY = secFrame(S, 1)(0.4, 0)[1]; if (b.y <= Math.abs(tipY) + w) { const st = clamp(stationAt(S, b.y), 0, S.L), P = (f, sd) => wingAt(d, 'htail', st, f, sd); xs.push(P(0, 'mid')[0], P(1, 'mid')[0]); zs.push(P(0.3, 'up')[2] + 2.6, P(0.3, 'lo')[2] - 2.6); } }
    if (isOn(d, 'vtail')) { const S = surf(d, 'vtail'), q = secFrame(S, 0)(0, 0); if (Math.abs(q[1] - b.y) <= w + 4) { xs.push(q[0], secFrame(S, 0)(1, 0)[0]); zs.push(q[2] + 6); w = Math.max(w, thickAt(d, 'vtail', 0, 0.3) / 2 + 2.4); } }
    if (!xs.length) continue;
    const lo = Math.min(...xs), xa = lo - 9, xb = Math.min(b.x1 + 2, ...xs.filter((_, i) => i % 2 === 0).map((a, i) => a + 0.64 * (xs[2 * i + 1] - a))); if (xb - xa < 25) continue;
    const zl = Math.min(b.z - r - 2.4, ...zs), zh = Math.max(b.z + r + 2.4, ...zs), k = Math.min(3, 0.4 * w), P = [[-w, zl + k], [-w + k, zl], [w - k, zl], [w, zl + k], [w, zh - k], [w - k, zh], [-w + k, zh], [-w, zh - k]];
    const fill = (q) => prism(q, P.map(([u, z]) => [b.y + u, z]), 'x', xa, xb);
    if (b.twin) twoSides('tail_mount_#', 'Soporte de la cola derecho', 'boom_mount', fill, [2, 0], [60, 0, -25], { wall: 1.15 });
    else { const q = H.newBuf(); fill(q); mk('tail_mount', 'Soporte de la cola', 'boom_mount', q, [2, 0], [60, 0, -25], { wall: 1.15 }); }
  }
}
// ---- tren, ruedas, patines y flotadores
function wheelMesh(buf, subs, c, D) {
  const w = clamp(0.28 * D, 8, 30) / 2, R = D / 2, K = 40, Q = [], prof = [];
  for (let k = 0; k <= 14; k++) { const t = -Math.PI / 2 + Math.PI * k / 14; prof.push([w * Math.sin(t), R - w * 0.9 + w * 0.9 * Math.cos(t)]); }
  const ring = (r, dy) => Array.from({ length: K + 1 }, (_, k) => { const a = TAU * k / K; return [c[0] + r * Math.cos(a), c[1] + dy, c[2] + r * Math.sin(a)]; });
  for (const [dy, r] of prof) Q.push(ring(r, dy));
  Q.push(Q[0]);
  buf.grid(Q);
  const h = new Buf(), rr = R - w * 0.9;
  for (const s of [1, -1]) h.grid([ring(rr, s * w), ring(rr * 0.92, s * w * 0.72), ring(rr * 0.35, s * w * 0.78), ring(rr * 0.30, s * w * 1.05), ring(0.01, s * w * 1.05)]);
  subs.push({ kind: 'rim', mesh: meshOf(h) });
}
function gearPieces(d, getAf, N, twoSides, mk, H, solidMass) {
  const G = gearLayout(d, getAf), { F } = N; if (!G) return;
  const belly = G.belly, wm = (w) => solidMass(Math.PI * w.D * w.D / 4 * w.w * 0.62, Math.PI * w.D * w.D * 0.8);
  for (const w of G.wheels) {
    const c = [w.x, w.y, w.z];
    if (w.id === 'wheel_R') twoSides('wheel_#', 'Rueda derecha', 'wheel', (b, subs) => wheelMesh(b, subs, c, w.D), 1, [0, 25, -70], { mass: wm(w) });
    else { const b = H.newBuf(), subs = []; wheelMesh(b, subs, c, w.D); mk('wheel_N', 'Rueda de morro', 'wheel', b, 1, [0, 0, -70], { mass: wm(w), sub: subs }); }
    if (G.spats && w.id === 'wheel_R') twoSides('spat_#', 'Carenado de rueda derecho', 'gear', (b) => spat(b, w), 1, [0, 40, -60], { wall: 1.2 });
  }
  for (const b of N.kind === 'profile' ? [] : G.blocks) {                                        // bloque metido en su hueco + pestaña + tapita del alambre
    const hx = b.bx / 2, hy = b.by / 2, fx = hx + 4, fy = hy + 4, fus = b.host === 'fuselage', zs = [], C = [[-fx, -fy], [fx, -fy], [-fx, fy], [fx, fy]].map(([u, v]) => (fus ? F.zAt(clamp(b.x + u, 0, F.Ln), Math.min(Math.abs(v), 0.97 * F.prof(b.x)[0]), false) : surfZ(d, b.host, b.x + u, b.y + v, 'lo') ?? b.z)); zs.push(...C, b.z);
    const zl = (fus ? Math.min(...[-fx, 0, fx].map((u) => belly(b.x + u))) : Math.min(...zs)) - 2.6, zh = Math.max(...zs) + (N.row.sponsons ? 0 : 1);
    const body = (q) => { box(q, b.x - fx, b.x + fx, b.y - fy, b.y + fy, zl, Math.max(zl + 2, Math.min(zh, zl + (N.row.sponsons ? 40 : 9)))); box(q, b.x - hx, b.x + hx, b.y - hy, b.y + hy, zl + 1, b.z + b.dep); }, cap = (q) => box(q, b.x - fx, b.x + fx, b.y - fy, b.y + fy, zl - 2.4, zl - 0.02);
    const vol = b.bx * b.by * (b.dep + 3) * 0.33 + (4 * fx * fy) * 3 * 0.36, two = b.id.includes('block2'), n2 = two ? '2' : '';
    if (b.id.endsWith('_R')) { twoSides(`gear_block${n2}_#`, two ? 'Segundo bloque del tren derecho' : 'Bloque del tren derecho', 'gear', body, 2, [0, 0, -35], { mass: vol * H.rho }); twoSides(`gear_cap${n2}_#`, two ? 'Segunda tapita del tren derecho' : 'Tapita del tren derecho', 'gear', cap, 2, [0, 0, -50], { mass: 4 * fx * fy * 2.4 * 0.9 * H.rho }); }
    else {
      const nose = b.id === 'gear_block_N', q = H.newBuf(); body(q); mk(b.id, nose ? 'Bloque de la rueda de morro' : two ? 'Segundo bloque del tren principal' : 'Bloque del tren principal', 'gear', q, 2, [0, 0, -35], { mass: vol * H.rho });
      if (!nose && !b.plain) { const k = H.newBuf(); cap(k); mk(`gear_cap${n2}`, two ? 'Segunda tapita del tren principal' : 'Tapita del tren principal', 'gear', k, 2, [0, 0, -50], { mass: 4 * fx * fy * 2.4 * 0.9 * H.rho }); }
    }
  }
  if (G.plate) { const b = H.newBuf(); plateMesh(b, G.plate); mk('gear_leg', 'Pata plana del tren', 'gear', b, 0, [0, 0, -60], { mass: plateMass(G.plate) }); }
  if (G.skidX != null && N.kind !== 'profile') { const X = G.skidX, z = belly(X), h = 14, b = H.newBuf(); prism(b, [[X - 22, z + 2], [X + 8, z + 2], [X + 12, z - h + 3], [X + 7, z - h], [X - 1, z - h], [X - 12, z - 4]], 'y', -3, 3); mk('tail_skid', 'Patín de cola', 'gear', b, 1, [30, 0, -40], { wall: 1.5 }); }
  if (G.kind === 'skid') {
    const b = H.newBuf(), xs = linspace(G.x0, G.x1, 24), dn = xs.map((x) => { const u = (x - G.x0) / (G.x1 - G.x0); return [x, belly(x) - 9 * Math.max(0, Math.min(1, u / 0.16, (1 - u) / 0.22)) ** 0.6 - 0.8]; });
    prism(b, [...dn, ...xs.slice().reverse().map((x) => [x, belly(x) + 1])], 'y', -3, 3); mk('skid_1', 'Patín de panza', 'gear', b, 1, [0, 0, -40], { wall: 0.9 });
  }
  const fl = floatLayout(d, getAf); if (!fl || fl.none) return;
  const NP = 40, ringF = (x) => { const p = fl.F.prof(x); return Array.from({ length: NP + 1 }, (_, k) => { const [y, z] = ringPt(p, -Math.PI / 2 + TAU * k / NP); return [fl.X0 + x, fl.y + y, fl.z + z, x / fl.L, (z - p[1] + p[3]) / (p[2] + p[3]), 0]; }); };
  const hull = (b, a, e) => { const xs = [a]; for (const x of [...fl.F.breaks().filter((q) => q > a + 0.3 && q < e - 0.3), e]) { const p = xs[xs.length - 1], m = Math.ceil((x - p) / 16); for (let k = 1; k < m; k++) xs.push(p + (x - p) * k / m); xs.push(x); } loft(b, xs.map(ringF)); };
  const leg = (b, polys, X, h) => { for (const P of polys) loft(b, [X - h, X + h].map((x) => [...P, P[0]].map(([y, z]) => [x, y, z]))); };
  if (!fl.tip) {
    const st = [0, ...fl.cuts, fl.L], n = st.length - 1;
    for (let i = 0; i < n; i++) twoSides(`float_#${i + 1}`, `Flotador derecho${n === 1 ? '' : ` ${i + 1}${i === 0 ? ' (proa)' : i === n - 1 ? ' (popa)' : ''}`}`, 'float', (b) => hull(b, st[i], st[i + 1]), 0, [30 * i, 40, -90], { wall: 0.9, seg: [st[i], st[i + 1]], index: i, count: n, extra: i < n - 1 ? +((d.print || {}).tenon_len) || 12 : 0 });
    for (const l of fl.legs) twoSides(`float_leg_#${l.n}`, `Pata derecha del flotador ${l.n}`, 'strut', (b) => {
      const p = [l.yi, l.zi + 1], q = [l.yo, l.zo + 1], L = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, nx = -(q[1] - p[1]) / L * 2.5, nz = (q[0] - p[0]) / L * 2.5;
      leg(b, [[[p[0] - nx, p[1] - nz], [q[0] - nx, q[1] - nz], [q[0] + nx, q[1] + nz], [p[0] + nx, p[1] + nz]], [[l.yo - 9, l.zo - 1.5], [l.yo + 9, l.zo - 1.5], [l.yo + 2.5, l.zo + 7], [l.yo - 2.5, l.zo + 7]], [[l.yi - 7, l.zi + 1], [l.yi + 7, l.zi + 1], [l.yi + 2.5, l.zi - 5], [l.yi - 2.5, l.zi - 5]]], l.X, 8);
    }, 1, [0, 25, -50], { wall: 0.88 });
  } else {
    twoSides('tipfloat_#', 'Flotador de punta derecho', 'float', (b) => hull(b, 0, fl.L), 0, [0, 60, -50], { wall: 0.9 });
    twoSides('tipstrut_#', 'Montante derecho del flotador', 'strut', (b) => { const X = fl.X0 + 0.45 * fl.L, E = (z, a, q) => ell(0, 0, a, q, 2, 24).map(([u, h]) => [X + u, fl.y + h, z]); loft(b, [E(fl.z + fl.F.top(0.45 * fl.L) - 5, 12, 3), E(fl.zw - 5, 12, 3), E(fl.zw - 3.5, 17, 7), E(fl.zw + 1.5, 17, 7)]); }, 1, [0, 60, -20], { wall: 1.8 });
  }
}
// carenado de rueda: gota abierta por abajo (spat_piece del servidor)
function spat(b, w) {
  const D = w.D, Bw = w.w + 9, Lg = 1.75 * D, q = pchip([0, 0.06, 0.18, 0.34, 0.55, 0.80, 1], [[0.10], [0.52], [0.86], [1], [0.90], [0.50], [0.08]]), K = 30, zc = w.z - 0.02 * D, zcut = w.z - 0.24 * D;
  loft(b, linspace(0, 1, 26).map((u) => {
    const v = q(u)[0], a = Math.max(Bw / 2 * Math.min(1, v * 1.06) ** 0.7, 0.8), ht = Math.max(0.64 * D * v, 1), hb = Math.max(0.42 * D * v, 1), X = w.x - 0.40 * Lg + u * Lg;
    return Array.from({ length: K + 1 }, (_, k) => { const [y, z] = ringPt([a, 0, ht, hb, 2.2, 2.6], -Math.PI / 2 + TAU * k / K); return [X, w.y + y, Math.max(zc + z, zcut), u, clamp((z + hb) / (ht + hb), 0, 1), 0]; });
  }));
}

// alambre del lado sg: puntos, largo y grados de cada doblez
function wirePath(leg, sg) {
  const P = leg.map((p) => [p[0], sg * p[1], p[2]]), S = P.slice(1).map((p, i) => p.map((c, k) => c - P[i][k])), l = S.map((v) => Math.hypot(...v) || 1);
  return { P, len: l.reduce((a, v) => a + v, 0), bends: S.slice(1).map((v, i) => Math.round(Math.acos(clamp(v.reduce((s, c, k) => s + c * S[i][k], 0) / l[i] / l[i + 1], -1, 1)) / D2R)) };
}

// ================================================================== lo que no se imprime (extras): motores, hélices, tubos, alambres
export function bodyExtras(d, getAf) {
  if (isFW(d) || !hasBody(d)) return [];
  return hold(d, () => {
    const N = bodyOf(d), { engines: e, F } = N, out = [], G = gearLayout(d, getAf);
    const add = (kind, id, name, fill, o = {}) => { const b = new Buf(); fill(b); out.push({ id, kind, name, mesh: meshOf(b), side: 0, of: 'body', ...o }); };
    const g3 = (v) => String(+(+v).toPrecision(6));                 // (números como los escribe el servidor)
    propellers(d, getAf).forEach((p, i) => {
      if (p.kind === 'prop') add('prop', `prop_${i + 1}`, `Hélice de ${Math.round(p.d / 25.4)} pulgadas (Ø${g3(p.d)} mm)`, (b) => propMesh(b, p), { d: p.d, length: 0, prop_d: p.d, x: p.x, y: p.y, z: p.z, dir: p.dir });
      else add('edf', `edf_${i + 1}`, `Turbina EDF de ${g3(p.d)} mm`, (b) => { cyl(b, [p.x, p.y, p.z], [p.x + 0.5 * p.d, p.y, p.z], p.d * 0.21, 24, p.d * 0.12); for (let k = 0; k < 9; k++) { const a = TAU * k / 9, c = Math.cos(a), s = Math.sin(a), r = p.d * 0.485, q = p.d * 0.19, t = 0.16; b.grid([[[p.x, p.y + q * Math.cos(a), p.z + q * Math.sin(a)], [p.x, p.y + r * c, p.z + r * s]], [[p.x + p.d * 0.16, p.y + q * Math.cos(a + t), p.z + q * Math.sin(a + t)], [p.x + p.d * 0.12, p.y + r * Math.cos(a + t * 1.6), p.z + r * Math.sin(a + t * 1.6)]]]); } }, { d: p.d, length: e.edf_len || 0 });
    });
    const m = noseMotor(d), mot = (id, x0, x1, y, z) => add('motor', id, `Motor eléctrico Ø${g3(e.motor_d)} × ${g3(e.motor_len)} mm (bancada ${e.pattern})`, (b) => { cyl(b, [x0, y, z], [x1, y, z], e.motor_d / 2, 28); cyl(b, [x1, y, z], [x1 + Math.sign(x1 - x0) * 5, y, z], 2.5, 12); }, { d: e.motor_d, length: e.motor_len });
    let k = 0; if (m) for (const y of F.ty ? [F.ty, -F.ty] : [0]) mot(`motor_${++k}`, m.X, m.x1, y, m.z);
    for (const n of nacelles(d, getAf)) if (n.kind === 'prop') mot(`motor_${++k}`, n.push ? n.Xf + n.N : n.Xf, n.push ? n.Xf + n.N + e.motor_len : n.Xf - e.motor_len, n.y, n.z);
    for (const b of boomLayout(d, getAf)) for (const sg of b.twin ? [1, -1] : [1]) add('tube', `boom_${b.twin ? (sg > 0 ? 'R' : 'L') : '1'}`, `Tubo de carbono Ø${g3(b.d)} × ${Math.round(b.x1 - b.x0)} mm (cola)`, (q) => cyl(q, [b.x0, sg * b.y, b.z], [b.x1, sg * b.y, b.z], b.d / 2, 20), { d: b.d, length: Math.round(b.x1 - b.x0), side: b.twin ? sg : 0 });
    if (G && F.ty) for (const w of G.wheels) for (const sg of [1, -1]) {      // dos cuerpos: una rueda en cada uno
      const P = w.leg.map((p) => [p[0], sg * (p[1] + F.ty), p[2]]), seg = P.slice(1).map((p, i) => p.map((c, q) => c - P[i][q])), ls = seg.map((v) => Math.hypot(...v)), len = ls.reduce((a, v) => a + v, 0), sd = sg > 0 ? 'R' : 'L', y0 = sg * (F.ty - w.w / 2 - 5);
      add('wire', `wire_${sd}`, `Alambre de acero Ø${g3(G.wire)} × ${Math.round(len)} mm (una rueda en cada cuerpo)`, (b) => { for (let i = 1; i < P.length; i++) cyl(b, P[i - 1], P[i], G.wire / 2, 10); }, { d: G.wire, length: Math.round(len), side: sg, bends: seg.slice(1).map((v, i) => Math.round(Math.acos(clamp(v.reduce((s, c, q) => s + c * seg[i][q], 0) / (ls[i] * ls[i + 1]), -1, 1)) / D2R)) });
      add('axle', `axle_${sd}`, `Prisionero con agujero de Ø${g3(G.wire)} mm`, (b) => cyl(b, [w.x, y0, w.z], [w.x, y0 + 3 * sg, w.z], G.wire / 2 + 2.2, 16), { d: G.wire, length: 3, side: sg });
    } else if (G) for (const w of G.wheels) for (const sg of w.id === 'wheel_N' ? [1] : [1, -1]) {
      if (w.axle) { const y = w.y - w.w / 2 - (G.spats ? 5.2 : 1.6) - G.plate.t; add('axle', `axle_${sg > 0 ? 'R' : 'L'}`, `Tornillo M4 × ${G.plate.bolt} mm con tuerca de freno (eje)`, (b) => cyl(b, [w.x, sg * (y - 2.5), w.z], [w.x, sg * (y + G.plate.bolt), w.z], 2, 16), { d: 4, length: G.plate.bolt, side: sg }); continue; }
      if (w.leg2) { const { P, len, bends } = wirePath(w.leg2, sg); add('wire', `wire2_${sg > 0 ? 'R' : 'L'}`, `Alambre de acero Ø${g3(G.wire)} × ${Math.round(len)} mm (segunda pata del tren)`, (b) => { for (let i = 1; i < P.length; i++) cyl(b, P[i - 1], P[i], G.wire / 2, 10); }, { d: G.wire, length: Math.round(len), side: sg, bends }); }
      const zp = F.bot(w.x) + 7, leg = N.kind === 'profile' ? [[w.x, 0, zp], [w.x, F.W / 2 + 4, zp], ...w.leg.slice(-2)] : w.leg, P = leg.map((p) => [p[0], sg * p[1], p[2]]), len = P.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - P[i][0], p[1] - P[i][1], p[2] - P[i][2]), 0), nm = w.id === 'wheel_N' ? 'rueda de morro' : 'tren principal', dirs = P.slice(1).map((p, i) => { const v = p.map((c, k) => c - P[i][k]), l = Math.hypot(...v) || 1; return v.map((c) => c / l); });
      add('wire', `wire_${w.id === 'wheel_N' ? 'N' : sg > 0 ? 'R' : 'L'}`, `Alambre de acero Ø${g3(G.wire)} × ${Math.round(len)} mm (${nm})`, (b) => { for (let i = 1; i < P.length; i++) cyl(b, P[i - 1], P[i], G.wire / 2, 10); }, { d: G.wire, length: Math.round(len), side: sg, bends: dirs.slice(1).map((v, i) => Math.round(Math.acos(clamp(v.reduce((s, c, k) => s + c * dirs[i][k], 0), -1, 1)) / D2R)) });
      const y0 = w.id === 'wheel_N' ? -w.w / 2 - 5 : sg * (w.y + w.w / 2 + 3); add('axle', `axle_${w.id === 'wheel_N' ? 'N' : sg > 0 ? 'R' : 'L'}`, `Prisionero con agujero de Ø${g3(G.wire)} mm`, (b) => cyl(b, [w.x, y0, w.z], [w.x, y0 + (w.id === 'wheel_N' ? 3 : 3 * sg), w.z], G.wire / 2 + 2.2, 16), { d: G.wire, length: 3, side: sg });
    }
    const fl = floatLayout(d, getAf); if (fl) for (const l of fl.legs) add('wire', `float_rod_${l.n}`, `Varilla de carbono Ø4 × ${Math.round(2 * l.yo)} mm (entre flotadores)`, (b) => cyl(b, [l.X + 14, -l.yo, fl.z], [l.X + 14, l.yo, fl.z], 2, 14), { d: 4, length: Math.round(2 * l.yo) });
    return out;
  });
}
// hélice de dos palas (forma genérica) con su cono
export function propMesh(b, p, ang = 0.6) {
  const R = p.d / 2, dir = p.dir || -1, hub = Math.max(6, R * 0.09);
  for (const s of [0, Math.PI]) {
    const rowsB = linspace(0.08, 1, 14).map((u) => { const c = R * (0.075 + 0.17 * Math.sin(Math.PI * Math.min(1, u * 0.86 + 0.10)) ** 0.9) * (u > 0.93 ? 0.72 : 1), tw = Math.atan(0.55 / (Math.PI * Math.max(u, 0.16))) + 0.05, a = ang + s, r = u * R; return linspace(-0.5, 0.5, 5).map((q) => { const t = q * c * Math.cos(tw), x = p.x + dir * q * c * Math.sin(tw); return [x, p.y + r * Math.cos(a) - t * Math.sin(a), p.z + r * Math.sin(a) + t * Math.cos(a)]; }); });
    b.grid(rowsB);
  }
  const sp = linspace(0, 1, 9).map((u) => [p.x - dir * hub * 0.5 + dir * u * hub * 2.6, p.y, p.z, hub * Math.max(0.03, Math.sqrt(1 - u * u)), hub * Math.max(0.03, Math.sqrt(1 - u * u))]);
  rows(b, sp, true, true, 24);
}

// ================================================================== ayudas (Rayos X, Juntas) y juntas de la ficha
export function bodyFeatures(d, getAf, pc) {
  if (pc.group !== 'fuselage' || !hasBody(d) || pc.index !== 0) return [];
  return hold(d, () => {
    const m = noseMotor(d); if (!m || m.back) return [];
    const b = new Buf(), p = bodyOf(d).F.eroded(1.5, 0.8), ring = (X) => Array.from({ length: 41 }, (_, k) => { const [y, z] = ringPt(p, TAU * k / 40); return [X, y, z]; });
    loft(b, [ring(0.2), ring(3)]);
    return [{ kind: 'firewall', mesh: meshOf(b) }];
  });
}
const JOINTS = {
  canopy: [['Fuselaje', 'encaja en su rebaje (lengüeta delante, imán detrás)', 'lomo']], cowl: [['Fuselaje', 'faldón con 4 tornillos M2 × 6', 'cortafuegos']], nacelle: [['Ala', 'encastre en el ala, pegado', 'borde de ataque']],
  strut: [['Ala', 'espiga en su hueco', 'los dos extremos']], boom_mount: [['Tubo de carbono', 'abrazadera pegada', 'a lo largo del tubo']], gear: [['Fuselaje', 'tornillos y ranura para el alambre', 'panza']],
  wheel: [['Alambre de acero', 'eje', 'centro']], float: [['Patas del flotador', 'espiga', 'cubierta']], duct: [['Fuselaje', 'encastre pegado', 'costado']],
};
export function bodyJoints(d, pieces, pc) { return (JOINTS[pc.group] || []).map(([w, k, at]) => ({ with: w, kind: k, at, len: null, clear: +((d.print || {}).clear) || 0.2 })); }

// ================================================================== avisos de los cuerpos, con arreglo cuando hay uno claro
// push({lvl, id, msg, fix?:{label, set:{ruta: valor}}})
export function bodyChecks(d, getAf, push, st) {
  if (isFW(d) || !hasBody(d)) return;
  const N = bodyOf(d), { F, engines: e, fuselage: f } = N, fon = isOn(d, 'fuselage'), n0 = (v) => Math.round(v).toLocaleString('es-ES');
  const warn = (id, msg, fix) => push({ lvl: 'warn', id, msg, ...(fix ? { fix } : {}) }), info = (id, msg, fix) => push({ lvl: 'info', id, msg, ...(fix ? { fix } : {}) });
  const P = propellers(d, getAf).filter((p) => p.kind === 'prop'), G = gearLayout(d, getAf);
  if (d.fuselage && d.fuselage.kind && !catalog.fuselages[d.fuselage.kind]) warn('B0', `El tipo de cuerpo «${d.fuselage.kind}» no existe: se usa el clásico.`, { label: 'Usar el clásico', set: { 'fuselage.kind': 'classic' } });
  if (G && G.kind !== 'skid' && G.kind !== 'hull') {
    const zg = groundOf(d, getAf);
    for (const p of P) { const c = p.z - p.d / 2 - zg; if (c < 20) { const need = G.belly(G.Xm) - zg + (25 - c); warn('B1', `La hélice queda a ${n0(c)} mm del suelo (hacen falta unos 25 mm): alarga el tren o usa una hélice más pequeña.`, { label: 'Alargar el tren', set: { 'gear.h': Math.ceil(need) } }); break; } }
  }
  // dos cuerpos: separación, ala recta entre ellos, cola que llegue, y qué hacer si se para un motor
  if (F.ty) {
    const need = e.prop_d + 40, y1 = Math.ceil(F.ty + F.W / 2 + 12), S = surf(d, 'wing'), t1 = clamp(y1 / S.L, 0, 1), at = (t, x) => secFrame(S, t)(x, 0), a = at(0, 0), b = at(t1, 0);
    if (2 * F.ty < need) warn('B22', `Las hélices casi se tocan: separa los cuerpos ${n0(need - 2 * F.ty)} mm o usa hélices más pequeñas.`, { label: 'Separar los cuerpos', set: { 'fuselage.twin.y': Math.ceil(need / 2) } });
    const kink = (S.nodes || []).some((n, i, L) => i && i < L.length - 1 && n.y < y1 - 1 && Math.abs(n.dih - L[i - 1].dih) > 0.05);
    if (S.twist || kink || Math.abs(chordAt(S, t1) - S.cr) > 2 || Math.abs(b[0] - a[0]) > 2) warn('B23', 'El ala tiene que ser recta hasta pasar los cuerpos: sin torsión, sin quiebros y con la misma cuerda.', { label: 'Ponerla recta', set: { 'wing.shape': 'panels', 'wing.twist': 0, 'wing.sweep': Math.round(0.3 * (S.cr - S.ct)), 'wing.dihedral': 0, 'wing.panels': [{ y: y1, chord: Math.round(S.cr), x: 0, dihedral: 0 }] } });
    if (oneLeg(d) > S_C) warn('B27', `El tubo que cabe dentro del ala (Ø${tubeD(d)} mm) se queda corto si el avión cae sobre un solo cuerpo.`, 2 * F.ty > 1.3 * need ? { label: 'Juntar los cuerpos', set: { 'fuselage.twin.y': Math.max(Math.ceil(need / 2), Math.floor(F.ty * 0.95 * S_C / oneLeg(d))) } } : null);
    if (+d.wing.dihedral || (d.wing.panels || []).some((p) => +p.dihedral)) info('B25', 'Con diedro, el tubo del ala se parte junto al cuerpo: refuerza esa unión con una varilla doblada.');
    if (isOn(d, 'htail') && +d.htail.span / 2 < F.ty + 10) warn('B26', `El estabilizador no llega a los dos cuerpos: hazlo de al menos ${n0(2 * F.ty + 70)} mm.`, { label: 'Alargar el estabilizador', set: { 'htail.span': Math.ceil(2 * F.ty + 70) } });
    info('B24', 'Si un motor se para, el avión gira hacia ese lado: corta el gas y planea. Carga las dos baterías a la vez y aterriza antes de que se agoten.');
  }
  // hélice contra hélice, cuerpo y alas
  if (!F.ty) P.forEach((p, i) => P.slice(i + 1).forEach((q) => { const dd = Math.hypot(p.y - q.y, p.z - q.z) - (p.d + q.d) / 2; if (Math.abs(p.x - q.x) < 40 && dd < 8) warn('B2', `Dos hélices se tocarían (faltan ${n0(8 - dd)} mm entre ellas): sepáralas o usa hélices más pequeñas.`, { label: 'Hélices más pequeñas', set: { 'engines.prop_d': Math.max(40, Math.floor((Math.hypot(p.y - q.y, p.z - q.z) - 10) / 5) * 5) } }); }));
  if (fon) for (const p of P) {
    if (p.y <= 0 && P.some((q) => q !== p && q.y === -p.y)) continue;
    if (p.x > 0 && p.x < F.Ln) {
      const gap = p.nac === 'nacelle_1' ? p.z - p.d / 2 - F.top(p.x) : Math.abs(p.y) - p.d / 2 - F.halfW(p.x, clamp(p.z, F.bot(p.x) + 1, F.top(p.x) - 1));
      if (gap < 8) warn('B3', `La hélice pasa a ${n0(gap)} mm del cuerpo: ${p.nac === 'nacelle_1' ? 'sube el pilón' : 'separa las góndolas'} o usa una hélice más pequeña.`,
        p.nac === 'nacelle_1' ? { label: 'Subir el pilón', set: { 'engines.h': Math.ceil((e.h ?? e.prop_d / 2 + 15) + 12 - gap) } } : { label: 'Hélice más pequeña', set: { 'engines.prop_d': Math.max(40, Math.floor((p.d - 2 * (10 - gap)) / 5) * 5) } });
    }
  }
  for (const b of boomLayout(d, getAf)) if (b.twin) for (const p of P) if (p.y === 0 && p.x > b.x0 && p.x < b.x1 && p.d / 2 > b.y - b.d / 2 - 6) warn('B4', `La hélice (Ø${n0(p.d)}) toca los largueros de cola: sepáralos o usa una de Ø${n0(2 * (b.y - b.d / 2 - 8))} mm como mucho.`, { label: 'Hélice más pequeña', set: { 'engines.prop_d': Math.max(40, Math.floor(2 * (b.y - b.d / 2 - 8) / 5) * 5) } });
  for (const p of P) for (const k of ['wing', 'wing2', 'wing3', 'htail']) {
    if (!isOn(d, k) || (p.y < 0)) continue;
    const S = surf(d, k), st = clamp(stationAt(S, p.y), 0, S.L), a = wingAt(d, k, st, 0, 'mid')[0], b = wingAt(d, k, st, 1, 'mid')[0], z = wingAt(d, k, st, 0.3, 'mid')[2];
    if (a - 5 < p.x && p.x < b + 5 && Math.abs(z - p.z) < p.d / 2 + 6) warn('B10', `La hélice toca ${{ wing: 'el ala', wing2: 'la segunda ala', wing3: 'la tercera ala', htail: 'el estabilizador' }[k]}: mueve el motor o usa una hélice más pequeña.`, k === 'htail' ? { label: 'Alejar la cola', set: { 'htail.x': Math.ceil(+d.htail.x + (p.x - a) + 15), ...(isOn(d, 'vtail') ? { 'vtail.x': Math.ceil(+d.vtail.x + (p.x - a) + 15) } : {}) } } : null);
  }
  for (const p of P) if (isOn(d, 'vtail') && p.y >= 0) { const V = surf(d, 'vtail'), q = secFrame(V, 0), a = q(0, 0), b = q(1, 0); if (Math.abs(a[1]) - p.y < p.d / 2 && a[0] - 6 < p.x && p.x < b[0] + 6 && a[2] < p.z + p.d / 2) warn('B11', 'La hélice toca la deriva: aleja el motor o la cola.', { label: 'Alejar la deriva', set: { 'vtail.x': Math.ceil(+d.vtail.x + p.x - a[0] + 12) } }); }
  if (G && G.legWhy) warn('B25', G.legWhy, { label: 'Volver al alambre', set: { 'gear.leg': 'wire' } });
  if (G && G.wheels.length) {
    const w = G.wheels[0];
    if (G.kind === 'taildragger' && w.x > G.cg - 0.08 * G.mac) warn('B12', 'Las ruedas quedan muy cerca del CG: el avión puede volcar de morro al frenar.', (() => {   // (los largueros del ala baja corren el bloque: se busca la X que de verdad deja las ruedas delante)
      for (let q = 0.10; q <= 0.45; q += 0.03) { const x = Math.round(G.cg - q * G.mac), H2 = gearLayout({ ...d, gear: { ...d.gear, main_x: x } }, getAf); if (H2 && H2.wheels[0].x <= G.cg - 0.08 * G.mac) return { label: 'Adelantar las ruedas', set: { 'gear.main_x': x } }; }
      return null;
    })());
    if (G.kind === 'tricycle' && w.x < G.cg + 0.03 * G.mac) warn('B13', 'El tren principal queda por delante del CG: el avión se sentaría de cola.', { label: 'Atrasar las ruedas', set: { 'gear.main_x': Math.round(G.cg + 0.10 * G.mac) } });
  }
  if (G && isOn(d, 'htail')) {                                     // cola en V invertida (o muy baja) que toca antes que el tren
    const S = surf(d, 'htail'), z = Math.min(secFrame(S, 1)(1, 0)[2], secFrame(S, 0)(1, 0)[2]), dz = G.zg - z;
    if (dz > 2) info('B19', `La cola cuelga ${n0(dz)} mm por debajo del ${G.kind === 'skid' ? 'patín' : 'tren'}: tocará el suelo primero. Súbela o usa un tren más alto.`, G.wheels.length ? { label: 'Alargar el tren', set: { 'gear.h': Math.ceil(G.belly(G.Xm) - z + 15) } } : { label: 'Subir la cola', set: { 'htail.z': Math.ceil(+d.htail.z + dz + 5) } });
  }
  const SL = strutLayout(d, getAf);
  if (N.struts && N.struts.on && N.struts.kind === 'wing' && !SL.brace) warn('B14', 'La tornapunta no cabe: hace falta un ala alta, bien por encima de la panza.', { label: 'Quitar la tornapunta', set: { 'struts.on': false } });
  if (SL.cabane && !SL.cabane.lo && fon) { const cn = f.canopy, h = f.hatch, zones = [cn.on && !['cabin', 'airliner'].includes(cn.kind) && SL.cabane.y < cn.w / 2 + 2 ? [cn.x0, cn.x0 + cn.len, 'la cabina', 'fuselage.canopy.x0'] : null, h.on && h.side !== 'bottom' ? [+h.x0, +h.x0 + +h.len, 'la tapa de batería', 'fuselage.hatch.x0'] : null].filter(Boolean); for (const [a, b, nm, pth] of zones) if (SL.cabane.Lo.some(([x]) => x > a - 7 && x < b + 7)) { const x0 = Math.min(...SL.cabane.Lo.map((q) => q[0])), x1 = Math.max(...SL.cabane.Lo.map((q) => q[0])), fwd = x0 - 10 - (b - a); warn('B15', `Un montante de cabaña apoya sobre ${nm}: mueve la tapa, la cabina o el decalaje del ala alta.`, nm === 'la cabina' ? { label: 'Atrasar la cabina', set: { [pth]: Math.ceil(x1 + 10) } } : fwd > 15 ? { label: 'Adelantar la tapa', set: { [pth]: Math.floor(fwd) } } : { label: 'Acortar la tapa', set: { [pth]: Math.min(Math.round(a), 20), 'fuselage.hatch.len': Math.max(15, Math.floor(x0 - 10 - Math.min(a, 20))) } }); } }
  const T = edfData(d);
  if (T) {
    for (const k of wingKinds(d)) if (linspace(T.x, Math.min(T.x + T.len, F.Ln), 5).some((x) => { const a = surfZ(d, k, x, 0, 'lo'); return a != null && a < T.z + T.D / 2 + 2 && surfZ(d, k, x, 0, 'up') > T.z - T.D / 2 - 2; })) warn('B16', 'El ala cruza la turbina: súbela, bájala o mueve la turbina hacia atrás.', { label: 'Atrasar la turbina', set: { 'engines.x': Math.round(Math.min(wingAt(d, k, 0, 1, 'mid')[0] + 8, F.Ln - T.len - 0.08 * F.Ln)) } });
    for (const cx of cutsOf(d, 'fuselage')) if (T.x - 4 - (+((d.print || {}).tenon_len) || 12) < cx && cx < T.x + 1) warn('B17', `Un corte del cuerpo (X = ${n0(cx)}) cae justo en el asiento de la turbina: muévelo unos 20 mm.`, { label: 'Mover la turbina', set: { 'engines.x': Math.round(Math.min(cx + 20, F.Ln - T.len - 20)) } });
    if (T.mouth && T.a_in < 0.9 * T.afan) { const k = Math.sqrt(0.95 * T.afan / T.a_in); warn('B5', `La boca del morro es pequeña para la turbina (${Math.round(100 * T.a_in / T.afan)} % de su área; hace falta un 90 %).`, { label: 'Ensanchar el cuerpo', set: { 'fuselage.width': Math.ceil(F.W * k), 'fuselage.height': Math.ceil(F.H * k) } }); }
    else if (T.a_in < 0.9 * T.afan) warn('B5', `Las tomas de aire son pequeñas para la turbina (${Math.round(100 * T.a_in / T.afan)} % de su área; hace falta un 90 %).`, { label: 'Agrandar las tomas', set: { 'engines.intake': 1 } });
    if (T.D + 5 > Math.min(F.W, F.H)) warn('B6', `Una turbina de ${n0(T.D)} mm no cabe en un cuerpo de ${n0(F.W)} × ${n0(F.H)} mm.`, { label: 'Ensanchar el cuerpo', set: { 'fuselage.width': Math.ceil(Math.max(F.W, T.D + 26)), 'fuselage.height': Math.ceil(Math.max(F.H, T.D + 26)) } });
  }
  if (N.gear.kind === 'hull' && !N.row.hull) warn('B7', 'El tren «casco» sólo funciona con el cuerpo de hidroavión.', { label: 'Usar casco de hidroavión', set: { 'fuselage.kind': 'flying_boat' } });
  const sp = sponsons(d), tl = +((d.print || {}).tenon_len) || 12;
  if (sp) for (const st of F.steps) for (const c of cutsOf(d, 'fuselage')) if (c > st - tl - 2 && c < st + 3) warn('B21', `Un corte del cuerpo (X = ${n0(c)}) cae en el escalón del casco: muévelo unos ${n0(tl + 8)} mm.`, { label: 'Mover el corte', set: { 'cuts.fuselage': cutsOf(d, 'fuselage').map((x) => (x === c ? Math.floor(st - tl - 4) : x)) } });
  if (sp) for (const k of wingKinds(d)) if (sponsonHit(sp, (x, y, s) => surfZ(d, k, x, y, s))) warn('B20', 'El ala choca con las aletas flotantes del casco: súbela.', { label: 'Subir el ala', set: { [`${k}.z`]: Math.ceil(sp.z0 + sp.dz + 0.5 * sp.th + 0.12 * +d[k].root_chord + 6) } });
  const c = (d.fuselage && d.fuselage.canopy) || {};
  if (c.on && (c.kind === 'cabin' || c.kind === 'airliner') && !N.row.windows) info('B8', 'Las ventanas grabadas están dibujadas para los cuerpos de cabina, pasajeros y carga: en éste no se ponen.', { label: 'Poner una cúpula', set: { 'fuselage.canopy.kind': 'bubble' } });
  if (fon && N.kind !== 'profile') for (const k of wingKinds(d)) {      // cabina o tapa debajo de un ala
    const a = wingAt(d, k, 0, 0, 'mid')[0], b = wingAt(d, k, 0, 1, 'mid')[0], L = F.Ln;
    for (const [id, nm, on, x0, x1, pth] of [['B9', 'La cabina', f.canopy.on && !['cabin', 'airliner'].includes(f.canopy.kind), f.canopy.x0, f.canopy.x0 + f.canopy.len, 'fuselage.canopy.x0'], ['B18', 'La tapa de batería', f.hatch.on && f.hatch.side !== 'bottom', +f.hatch.x0, +f.hatch.x0 + +f.hatch.len, 'fuselage.hatch.x0']]) {
      if (!on || !(x0 < b - 4 && x1 > a + 4)) continue;
      const xm = (Math.max(x0, a) + Math.min(x1, b)) / 2, z = surfZ(d, k, xm, 0, 'up'), lo = surfZ(d, k, xm, 0, 'lo'), p = F.prof(xm), top = p[1] + p[2];
      if (z == null || !(z > top - 0.35 * (p[2] + p[3]) / 2 && lo < top + (id === 'B9' && f.canopy.kind === 'open' ? Math.max(f.canopy.h, 20) : 0))) continue;   // (el piloto necesita sitio por encima)
      const len = x1 - x0, fwd = Math.floor(a - len - 4), back = Math.ceil(b + 4);
      warn(id, `${nm} se cruza con el ala: muévela hacia delante o hacia atrás.`, fwd >= 12 ? { label: 'Moverla delante del ala', set: { [pth]: fwd } } : a - 24 > 40 ? { label: 'Acortarla y ponerla delante', set: { [pth]: 20, [pth.replace('x0', 'len')]: Math.floor(a - 24) } } : back + len < 0.9 * L ? { label: 'Moverla detrás del ala', set: { [pth]: back } } : null);
    }
  }
}

// ================================================================== perfiles 2D: contorno del fuselaje y siluetas del avión (rutas SVG)
export function fuseSections(d) {                                    // filas en uso (tabla del tipo o las del usuario), null si es el clásico de v1
  if (!hasBody(d)) return null;
  const { fuselage: f, row } = bodyOf(d), S = f.sections || row.sections;
  return S && S.length ? S.map((s) => ({ zc: 0, ...s })) : null;
}
/* Contorno del fuselaje en mm: {length, side:{top:[[x,z]…], bot:[[x,z]…]}, plan:[[x,y]…] (lado derecho), sections:[{…fila, X, y, zt, zb, zm}]}.
   sections = los puntos que se arrastran en el editor de perfil (fusedit.js): lomo = zt, panza = zb, ancho = y. */
export function fuseProfile(d, n = 90) {
  return hold(d, () => {
    const L = +d.fuselage.length, xs = [...new Set([...linspace(0, L, n), ...(hasBody(d) ? fusOf(d).breaks() : [+d.fuselage.nose])].map(r2))].sort((a, b) => a - b), top = [], bot = [], plan = [];
    for (const X of xs) { const D = fuseDims(d, X); top.push([X, D.zt]); bot.push([X, D.zb]); plan.push([X, D.a]); }
    const S = fuseSections(d) || [];
    return { length: L, side: { top, bot }, plan, sections: S.map((s) => { const X = s.x * L, D = fuseDims(d, X); return { ...s, X, y: D.a, zt: D.zt, zb: D.zb, zm: D.zm ?? D.zc }; }) };
  });
}
const areaOf = (P) => P.reduce((s, p, i) => { const q = P[(i + 1) % P.length]; return s + p[0] * q[1] - q[0] * p[1]; }, 0) / 2;
const n1 = (v) => String(Math.round(v * 10) / 10);
const pathOf = (P) => { const Q = areaOf(P) < 0 ? P.slice().reverse() : P; return 'M' + Q.map((p) => `${n1(p[0])} ${n1(p[1])}`).join('L') + 'Z'; };
function hull(P) {                                                   // envolvente convexa (cadena monótona)
  P = P.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const half = (L) => { const H = []; for (const p of L) { while (H.length > 1 && (H[H.length - 1][0] - H[H.length - 2][0]) * (p[1] - H[H.length - 2][1]) - (H[H.length - 1][1] - H[H.length - 2][1]) * (p[0] - H[H.length - 2][0]) <= 0) H.pop(); H.push(p); } H.pop(); return H; };
  return [...half(P), ...half(P.slice().reverse())];
}
const quad = (p, q, w) => { const dx = q[0] - p[0], dy = q[1] - p[1], L = Math.hypot(dx, dy) || 1, nx = -dy / L * w / 2, ny = dx / L * w / 2; return [[p[0] + nx, p[1] + ny], [q[0] + nx, q[1] + ny], [q[0] - nx, q[1] - ny], [p[0] - nx, p[1] - ny]]; };
const circle = (x, y, r, n = 28) => Array.from({ length: n }, (_, k) => [x + r * Math.cos(TAU * k / n), y + r * Math.sin(TAU * k / n)]);

/* Silueta REAL del avión (no un icono): {top, side, front}; cada una {vb, w, h, d (todo junto), parts:[{k, d}]}. Unidades: mm.
   Planta con el morro ARRIBA (x = envergadura, y = X); perfil con el morro a la IZQUIERDA (x = X, y = −Z); frente (x = Y, y = −Z). */
export function silhouette(d, getAf) { return isFW(d) ? silFW(d, getAf) : hold(d, () => sil(d, getAf)); }
function collect() {
  const V = { top: [], side: [], front: [] };
  const add = (view, k, P) => { if (P && P.length > 2) V[view].push({ k, P }); };
  const done = () => Object.fromEntries(Object.entries(V).map(([view, L]) => {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const { P } of L) for (const p of P) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
    const pad = Math.max(x1 - x0, y1 - y0) * 0.025, w = x1 - x0 + 2 * pad, h = y1 - y0 + 2 * pad, parts = [];
    for (const { k, P } of L) { const q = parts.find((r) => r.k === k); if (q) q.d += pathOf(P); else parts.push({ k, d: pathOf(P) }); }
    return [view, { vb: `${n1(x0 - pad)} ${n1(y0 - pad)} ${n1(w)} ${n1(h)}`, w, h, d: parts.filter((q) => q.k !== 'prop').map((q) => q.d).join(''), parts }];
  }));
  return { add, done };
}
function surfOutline(d, k, getAf, add, sides) {
  const S = surf(d, k), N = S.nodes ? S.nodes.map((n) => n.y / S.L) : S.kink ? [0, S.kink.t, 1] : [0, 1], af = (t) => { try { return sectionRes(d, k, t, getAf); } catch (err) { return null; } };
  for (const m of sides) {
    const le = N.map((t) => secFrame(S, t, m)(0, 0)), te = N.map((t) => secFrame(S, t, m)(1, 0)).reverse();
    if (!S.vertical || S.roll) add('top', k, [...le, ...te].map((p) => [p[1], p[0]]));
    if (S.vertical || Math.abs(S.roll) > 12) add('side', k, [...le, ...te].map((p) => [p[0], -p[2]]));
    const all = [], tk = [];
    for (const t of N) { const r = af(t), P = secFrame(S, t, m); for (const xa of [0, 0.03, 0.1, 0.25, 0.4, 0.6, 0.8, 1]) for (const sd of ['up', 'lo']) { const p = P(xa, r ? zAt(r, xa, sd) : 0); all.push([p[0], -p[2]]); tk.push(p); } }
    if (!S.vertical && Math.abs(S.roll) <= 12) { const n = 16; for (let i = 0; i + 1 < N.length; i++) add('side', k, hull([...all.slice(i * n, (i + 2) * n)])); }
    for (let i = 0; i + 1 < N.length; i++) add('front', k, hull(tk.slice(i * 16, (i + 2) * 16).map((p) => [p[1], -p[2]])));
    if (S.vertical && !S.roll) add('top', k, hull(tk.map((p) => [p[1], p[0]])));
  }
}
function sil(d, getAf) {
  const C0 = collect(), { done } = C0, TY = twinY(d), solo = (k) => !/^(wing|htail|vtail|strut|nacelle|prop)/.test(k);      // dos cuerpos: lo de cada uno, dos veces en planta y de frente
  const add = !TY ? C0.add : (v, k, P) => { if (!solo(k) || v === 'side') C0.add(v, k, P); else for (const s of [TY, -TY]) C0.add(v, k, P.map((p) => [p[0] + s, p[1]])); };
  const fon = isOn(d, 'fuselage'), body = hasBody(d);
  for (const k of ['htail', 'wing', 'wing3', 'wing2', 'vtail']) if (isOn(d, k)) surfOutline(d, k, getAf, add, k === 'vtail' && !surf(d, 'vtail').twin ? [false] : [false, true]);
  if (fon) {
    const p = fuseProfile(d, 70);
    add('top', 'fuselage', [...p.plan.map(([x, y]) => [y, x]), ...p.plan.slice().reverse().map(([x, y]) => [-y, x])]);
    add('side', 'fuselage', [...p.side.top.map(([x, z]) => [x, -z]), ...p.side.bot.slice().reverse().map(([x, z]) => [x, -z])]);
    let best = null; for (const [X, a] of p.plan) { const D = fuseDims(d, X), A = a * (D.zt - D.zb); if (!best || A > best.A) best = { A, D }; }
    add('front', 'fuselage', Array.from({ length: 48 }, (_, k) => { const [y, z] = fusePoint(best.D, TAU * k / 48); return [y, -z]; }));
  }
  if (!body) return done();
  const N = bodyOf(d), { F, fuselage: f } = N, c = f.canopy;
  if (fon && c.on) {
    const D = ['bubble', 'razorback', 'glider'].includes(c.kind) ? dome(F, c.kind, c.x0, c.len, c.w, c.h) : c.kind === 'open' ? dome(F, 'headrest', ...cockpit(N).head) : null;
    if (D) { const xs = linspace(D.x0, D.x0 + D.len, 26).map((X) => D.at(X)); add('side', 'canopy', [...xs.map((q) => [q.X, -q.zt]), ...xs.slice().reverse().map((q) => [q.X, -q.zb])]); add('top', 'canopy', [...xs.map((q) => [q.aw, q.X]), ...xs.slice().reverse().map((q) => [-q.aw, q.X])]); const m = xs.reduce((a, q) => (q.zt > a.zt ? q : a), xs[0]); add('front', 'canopy', linspace(0, Math.PI, 20).map((t) => [m.aw * Math.cos(t), -(m.zb + (m.zt - m.zb) * Math.sin(t))])); }
    if (c.kind === 'open') { const k = cockpit(N), zt = F.top(k.x0); add('side', 'canopy', [[k.x0 - 0.26 * k.w, -zt], [k.x0 + 0.10 * k.len, -zt], [k.x0 + 0.10 * k.len + 0.55 * k.h, -(zt + k.h)], [k.x0 - 0.18 * k.w + 0.55 * k.h, -(zt + k.h)]]); add('top', 'cockpit', ell(0, k.cx, k.w / 2, k.len / 2, 2.6, 28)); }
    const W = windowPolys(d); if (W) for (const P of W.side) add('side', 'window', P.map(([x, z]) => [x, -z]));
  }
  const m = fon ? noseMotor(d) : null;
  if (m && !m.back && f.cowl.kind !== 'none') { const q = shapeTab('cowl_shapes', f.cowl.kind), S = linspace(0, 1, 12); add('top', 'cowl', [...S.map((s) => [m.a * q(s)[0], -f.cowl.len * s]), ...S.slice().reverse().map((s) => [-m.a * q(s)[0], -f.cowl.len * s])]); add('side', 'cowl', [...S.map((s) => [-f.cowl.len * s, -(m.z + m.b * q(s)[0])]), ...S.slice().reverse().map((s) => [-f.cowl.len * s, -(m.z - m.b * q(s)[0])])]); }
  const T = edfData(d); if (T && T.mouth) { const q = F.prof(0), zc = q[1] + (q[2] - q[3]) / 2, h = (q[2] + q[3]) / 2; add('side', 'cockpit', [[0, -(zc + h)], [0.012 * F.Ln, -(zc + h)], [0.012 * F.Ln, -(zc - h)], [0, -(zc - h)]]); add('front', 'cockpit', ell(0, -zc, 0.94 * q[0], 0.94 * h, 2, 30)); } if (T && !T.mouth) for (const s of [1, -1]) { const at = linspace(T.Xi, T.Xj, 14).map((X) => { const v = (X - T.Xi) / (T.Xj - T.Xi); return [X, F.prof(X)[0] + T.wi * Math.max(1 - v * v * (3 - 2 * v), 0.02)]; }); add('top', 'duct', [...at.map(([X, y]) => [s * y, X]), [0, T.Xj], [0, T.Xi]]); if (s > 0) { const zc = F.prof(T.Xi)[1] - 0.03 * F.H; add('side', 'duct', [[T.Xi, -(zc + T.hi / 2)], [T.Xj, -(zc + T.hi * 0.36)], [T.Xj, -(zc - T.hi * 0.36)], [T.Xi, -(zc - T.hi / 2)]]); } }
  for (const n of nacelles(d, getAf)) {
    const tab = shapeTab('nacelle_shapes', n.kind === 'edf' ? 'edf' : 'prop'), U = linspace(0, 1, 16), X = (u) => (n.push ? n.Xf + n.N * (1 - u) : n.Xf + n.N * u), r = (u) => tab(u)[0] * n.D / 2;
    add('top', 'nacelle', [...U.map((u) => [n.y + r(u), X(u)]), ...U.slice().reverse().map((u) => [n.y - r(u), X(u)])]);
    if (n.sg >= 0) { add('side', 'nacelle', [...U.map((u) => [X(u), -(n.z + r(u))]), ...U.slice().reverse().map((u) => [X(u), -(n.z - r(u))])]); if (n.fair) { const a = pylonAt(n, n.zb), c = pylonAt(n, n.zt); add('side', 'nacelle', [[a[0] - a[1], -n.zb], [c[0] - c[1], -n.z], [c[0] + c[1], -n.z], [a[0] + a[1], -n.zb]]); } else if (n.pylon) add('side', 'nacelle', [[n.Xf + 0.16 * n.N, -n.zb], [n.Xf + 0.2 * n.N, -n.z], [n.Xf + 0.72 * n.N, -n.z], [n.Xf + 0.78 * n.N, -n.zb]]); }
    add('front', 'nacelle', circle(n.y, -n.z, n.D / 2));
  }
  for (const b of boomLayout(d, getAf)) for (const s of b.twin ? [1, -1] : [1]) { const r = b.d / 2 + 1; add('top', 'boom', [[s * b.y - r, b.x0], [s * b.y + r, b.x0], [s * b.y + r, b.x1], [s * b.y - r, b.x1]]); if (s > 0) add('side', 'boom', [[b.x0, -(b.z + r)], [b.x1, -(b.z + r)], [b.x1, -(b.z - r)], [b.x0, -(b.z - r)]]); add('front', 'boom', circle(s * b.y, -b.z, r, 12)); }
  const S = strutLayout(d, getAf), tw = Math.max(3, N.struts ? N.struts.t : 4);
  for (const s of [...S.wing, ...S.cabanes]) { for (const P of s.polys.slice(0, 3)) add('side', 'strut', P.map(([x, z]) => [x, -z])); for (const g of [1, -1]) add('front', 'strut', quad([g * s.y, -s.Lo[0][1]], [g * s.y, -s.H[0][1]], tw)); }
  if (S.brace) { const { p, q } = S.brace; add('side', 'strut', quad([p[0], -p[2]], [q[0], -q[2]], 10)); for (const g of [1, -1]) { add('front', 'strut', quad([g * p[1], -p[2]], [g * q[1], -q[2]], tw)); add('top', 'strut', quad([g * p[1], p[0]], [g * q[1], q[0]], 10)); } }
  const G = gearLayout(d, getAf), fl = floatLayout(d, getAf);
  if (G) for (const w of G.wheels) {
    const main = w.id === 'wheel_R', r = w.D / 2, z0 = main ? w.leg[2][2] : w.leg[0][2];
    if (main && G.plate) { const p = G.plate; add('side', 'gear', [[p.xa, -p.zt], [p.xa + 30, -p.zt], [p.xa + 20, -(p.za - 10)], [p.xa, -(p.za - 10)]]); } else add('side', 'gear', quad([w.x, -z0], [w.x, -w.z], 4));
    if (w.leg2) add('side', 'gear', quad([w.leg2[2][0], -w.leg2[2][2]], [w.leg2[4][0], -w.leg2[4][2]], 4)); add('side', 'wheel', circle(w.x, -w.z, r));
    if (G.spats) add('side', 'spat', linspace(0, TAU, 24).slice(0, 23).map((t) => [w.x + 0.10 * 1.75 * w.D + 0.875 * w.D * Math.cos(t), -Math.max(w.z - 0.02 * w.D + 0.6 * w.D * Math.sin(t) * (Math.cos(t) > 0 ? 1 - 0.55 * Math.cos(t) : 1), w.z - 0.24 * w.D)]));
    for (const s of main ? [1, -1] : [1]) { if (main) { add('front', 'gear', quad([s * w.leg[2][1], -w.leg[2][2]], [s * w.leg[3][1], -w.z], 4)); add('top', 'wheel', [[s * w.y - w.w / 2, w.x - r], [s * w.y + w.w / 2, w.x - r], [s * w.y + w.w / 2, w.x + r], [s * w.y - w.w / 2, w.x + r]]); } add('front', 'wheel', [[s * w.y - w.w / 2, -(w.z + r)], [s * w.y + w.w / 2, -(w.z + r)], [s * w.y + w.w / 2, -(w.z - r)], [s * w.y - w.w / 2, -(w.z - r)]]); }
  }
  if (G && G.skidX != null) { const X = G.skidX, z = F.bot(X); add('side', 'gear', [[X - 22, -z], [X + 8, -z], [X + 12, -(z - 11)], [X + 7, -(z - 14)], [X - 1, -(z - 14)], [X - 12, -(z - 4)]]); }
  if (G && G.kind === 'skid') { const xs = linspace(G.x0, G.x1, 14); add('side', 'gear', [...xs.map((x) => [x, -F.bot(x)]), ...xs.slice().reverse().map((x) => [x, -(F.bot(x) - 9)])]); }
  if (fl) {
    const xs = linspace(0, fl.L, 24), at = xs.map((x) => fl.F.prof(x)); add('side', 'float', [...at.map((p, i) => [fl.X0 + xs[i], -(fl.z + p[1] + p[2])]), ...at.map((p, i) => [fl.X0 + xs[i], -(fl.z + p[1] - p[3])]).reverse()]);
    for (const s of [1, -1]) { add('top', 'float', [...at.map((p, i) => [s * fl.y + p[0], fl.X0 + xs[i]]), ...at.map((p, i) => [s * fl.y - p[0], fl.X0 + xs[i]]).reverse()]); add('front', 'float', ell(s * fl.y, -fl.z, fl.W / 2, fl.H / 2, 2.4, 20)); for (const l of fl.legs) add('front', 'gear', quad([s * l.yi, -l.zi], [s * l.yo, -l.zo], 5)); if (fl.tip) add('front', 'gear', quad([s * fl.y, -fl.z], [s * fl.y, -fl.zw], 5)); }
    for (const l of fl.legs) add('side', 'gear', quad([l.X, -l.zi], [l.X, -l.zo], 14)); if (fl.tip) add('side', 'gear', quad([fl.X0 + 0.45 * fl.L, -fl.z], [fl.X0 + 0.45 * fl.L, -fl.zw], 14));
  }
  const sp = sponsons(d); if (sp) sponsonSil(sp, add);
  for (const p of propellers(d, getAf)) if (p.kind === 'prop') { const r = p.d / 2; add('top', 'prop', [[p.y - r, p.x - 1.5], [p.y + r, p.x - 1.5], [p.y + r, p.x + 1.5], [p.y - r, p.x + 1.5]]); add('side', 'prop', [[p.x - 1.5, -(p.z + r)], [p.x + 1.5, -(p.z + r)], [p.x + 1.5, -(p.z - r)], [p.x - 1.5, -(p.z - r)]]); add('front', 'prop', circle(p.y, -p.z, r, 48)); }
  return done();
}
function silFW(d, getAf) {
  const { add, done } = collect(), w = d.wing, b2 = +w.span / 2, p = d.pod, f = d.winglets;
  surfOutline(d, 'wing', getAf, add, [false, true]);
  if (p && p.on) { const L = +p.length, k = (u) => (u < 0.25 ? 0.3 + 0.7 * Math.sin(Math.PI / 2 * u / 0.25) : u <= 0.75 ? 1 : 1 - 0.5 * (u - 0.75) / 0.25), U = linspace(0, 1, 24), z = +w.z; add('top', 'fuselage', [...U.map((u) => [k(u) * p.width / 2, +p.x + u * L]), ...U.slice().reverse().map((u) => [-k(u) * p.width / 2, +p.x + u * L])]); add('side', 'fuselage', [...U.map((u) => [+p.x + u * L, -(z + k(u) * p.height)]), [+p.x + L, -z + 4], [+p.x, -z + 4]]); add('front', 'fuselage', linspace(0, Math.PI, 20).map((t) => [p.width / 2 * Math.cos(t), -(z + p.height * Math.sin(t))])); }
  if (f && f.on) { const x0 = +w.x + +w.sweep + (f.x_off == null ? +w.tip_chord - +f.root_chord : +f.x_off), z = +w.z + b2 * Math.tan((+w.dihedral || 0) * D2R), P = [[x0, -z], [x0 + +f.sweep, -(z + +f.height)], [x0 + +f.sweep + +f.tip_chord, -(z + +f.height)], [x0 + +f.root_chord, -z]]; add('side', 'vtail', P); for (const s of [1, -1]) { add('top', 'vtail', [[s * b2, x0], [s * (b2 + 7), x0 + 0.3 * +f.root_chord], [s * b2, x0 + +f.root_chord]]); add('front', 'vtail', [[s * b2, -z], [s * (b2 + 7), -z], [s * (b2 + 3), -(z + +f.height)], [s * b2, -(z + +f.height)]]); } }
  return done();
}
const SIL_COLOR = { wing: 'c1', wing2: 'c1', wing3: 'c1', htail: 'c1', vtail: 'c2', fuselage: 'c1', cowl: 'c2', nacelle: 'c2', duct: 'c1', float: 'c1', sponson: 'c2', spat: 'c2', boom: 'dark', strut: 'c3', gear: 'dark', wheel: 'dark', canopy: 'glass', window: 'glass', cockpit: 'dark' };
/* «<svg …>» de una vista, listo para una tarjeta. color: usa la pintura del diseño; si no, un solo color (currentColor).
   Se puede retocar por CSS: --sil-line (borde), --sil-glass, --sil-dark. */
export function silhouetteSvg(d, getAf, { view = 'top', cls = 'sil', color = true, title = '', width = null, height = null } = {}) {
  const V = silhouette(d, getAf)[view], p = Object.fromEntries(Object.entries(d.paint || {}).filter(([, v]) => /^#[0-9a-f]{3,8}$/i.test(v))), col = { c1: p.c1 || '#dbe7f3', c2: p.c2 || (color ? '#6fa8dc' : ''), c3: p.c3 || '#5a6b80', dark: 'var(--sil-dark,#2a3038)', glass: 'var(--sil-glass,#8fc4e6)' };
  const sw = Math.max(V.w, V.h) * 0.0055, order = { boom: 0, gear: 1, wheel: 2, spat: 2.5, float: 2, sponson: view === 'side' ? 8.4 : 2, htail: 3, strut: view === 'side' ? 9 : 4, wing: view === 'side' ? 8.6 : 5, nacelle: view === 'side' ? 8.7 : 6, wing3: 6, fuselage: 7, duct: 7.5, window: 8, cockpit: 8, canopy: 8, cowl: 8, wing2: 8.5, vtail: view === 'side' ? 6 : 9, prop: 10 };
  const parts = V.parts.slice().sort((a, b) => (order[a.k] ?? 5) - (order[b.k] ?? 5)).map((q) => (q.k === 'prop' ? `<path class="p-prop" d="${q.d}" fill="${color ? '#e0a93b' : 'currentColor'}" fill-opacity="${view === 'front' ? 0.14 : 0.7}" stroke="none"/>`
    : `<path class="p-${q.k}" d="${q.d}"${color ? ` fill="${col[SIL_COLOR[q.k]] || col.c1}"` : ''}/>`)).join('');
  return `<svg class="${cls}" viewBox="${V.vb}"${width ? ` width="${width}"` : ''}${height ? ` height="${height}"` : ''} preserveAspectRatio="xMidYMid meet" ${title ? `role="img" aria-label="${title}"` : 'aria-hidden="true"'}><g ${color ? '' : 'fill="currentColor" '}stroke="var(--sil-line,rgba(12,22,36,.65))" stroke-width="${n1(sw)}" stroke-linejoin="round" fill-rule="nonzero">${parts}</g></svg>`;
}

// ================================================================== panel «Tren de aterrizaje»: qué patas lleva
/* wheels(d) = ¿lleva ruedas? (plane.js). Campos para la sección m-gear. */
export function gearLegFields(wheels) {
  let cur = null; const has = (d) => { cur = d; return wheels(d) && printed(d) && bodyOf(d).kind !== 'profile' && !(d.fuselage.twin && d.fuselage.twin.on); };      // (plane.js pregunta «when» justo antes de pintar el campo)
  return [
    { k: 'seg', p: 'gear.leg', l: 'Patas', opts: [['wire', 'Alambre'], ['brace', 'Dos en V'], ['plate', 'Plana']], when: has, get: (d) => (LEGS.includes((d.gear || {}).leg) ? d.gear.leg : 'wire'), h: 'Cómo aguantan las ruedas principales. Alambre: uno por lado. Dos en V: otro más por lado, con su bloque, que para el tirón del frenazo. Plana: una U impresa en PETG, tumbada para que se doble dentro de la capa.' },
    { k: 'html', when: (d) => has(d) && LEGS.includes((d.gear || {}).leg), html: () => { const t = gearLegNote(cur, AF); return t ? `<div class="fld"><div class="help">${t}</div></div>` : ''; } },
  ];
}
/* lo que da la cuenta con las patas elegidas, para enseñarlo debajo */
export function gearLegNote(d, getAf) {
  const G = hold(d, () => gearLayout(d, getAf)), n0 = (v) => Math.round(v).toLocaleString('es-ES'); if (!G || !G.wheels.length || !(d.gear || {}).leg || d.gear.leg === 'wire') return '';
  if (G.legWhy) return G.legWhy;
  if (G.plate) return `Una pieza de ${n0(G.plate.wide)} × ${n0(G.plate.tall)} mm y ${n0(G.plate.t)} de grueso, unos ${n0(plateMass(G.plate))} g. Es más blanda que el acero: en un golpe de 3 g baja unos ${n0(G.plate.sag)} mm. Es una cuenta: faltan pruebas.`;
  return `La segunda pata va ${n0(Math.abs(G.dx))} mm por ${G.dx > 0 ? 'detrás' : 'delante'} de la primera y se atan abajo con hilo de cobre y epoxi. Es una cuenta: faltan pruebas.`;
}
