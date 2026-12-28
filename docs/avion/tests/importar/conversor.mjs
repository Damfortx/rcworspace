// PROTOTIPO del conversor (E2 lo convierte en importfit.js): medidas → diseño editable del taller. Necesita geom.js, sizing.js, sizing3.js y el catálogo (hilo principal).
import { G, B, SZ, S3, CAT, ctx } from './lib.mjs';
const R = (v, s = 1) => Math.round(v / s) * s, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), clone = (o) => JSON.parse(JSON.stringify(o));
const FOILS = [['clarky-il', 0.117], ['naca2412-il', 0.12], ['sd7037-il', 0.092], ['ag35-il', 0.087]], SYM = [6, 8, 9, 10, 12, 15];
export const foilOf = (tc, cam) => { if (!(tc > 0.03)) return null; if (Math.abs(cam) < 0.008) return `naca:00${String(SYM.reduce((a, b) => (Math.abs(b / 100 - tc) < Math.abs(a / 100 - tc) ? b : a))).padStart(2, '0')}`; return FOILS.reduce((a, b) => (Math.abs(b[1] - tc) < Math.abs(a[1] - tc) ? b : a))[0]; };
/* el avión del taller que más se le parece: de él salen peso, motor, mandos y materiales */
export function baseType(M, eng) {
  const fw = M.layout === 'tailless' && (!M.body || M.body.weak || (M.body.L < 1.25 * M.wings[0].cr && (!M.fins[0] || M.fins[0].y > 0.8 * M.wings[0].span / 2)) || (M.fins[0] && M.fins[0].y > 0.85 * M.wings[0].span / 2 && M.wings[0].sweep > 0.25 * M.wings[0].span / 2)); if (fw) return SZ.typeOf(eng === 'none' ? 'fw_glider' : 'fw_zagi');
  let best = null; const w = M.wings[0], phi = Math.atan((w.sweep + 0.25 * (w.ct - w.cr)) / (w.span / 2)) * 180 / Math.PI, AR = w.span / ((w.cr + w.ct) / 2);
  for (const T of SZ.TYPES) { if (!T.v3) continue; let s = 0; if (T.layout === M.layout) s += 8; if (T.tail === M.tail) s += 2; if (T.engines === eng) s += 4; if (M.body && M.body.flat === (T.fuselage === 'profile')) s += M.body.flat ? 6 : 1; if (M.booms && M.booms.length && T.fuselage === 'twin_boom') s += 5; else if (T.fuselage === 'twin_boom' && !(M.booms && M.booms.length)) s -= 3; if (T.fuselage === 'flying_boat' || T.gear === 'floats') s -= 3;
    { const o = M.wings.find((q) => q.role === 'upper' || q.role === 'lower'); if (o && (T.id === 'parasol') !== (o.span < 0.6 * w.span)) s -= 3; }
    s -= Math.abs((T.phi || Math.atan((T.sweep || 0) / 90) * 57) - phi) / 20 + Math.abs(T.AR - AR) / 4; if ((T.wing_shape === 'elliptic') === (w.shape === 'elliptic')) s += 1; if (!best || s > best.s) best = { T, s }; }
  return best.T;
}
export function toDesign(M, { span = 1000, engine = null } = {}) {
  const k = span / 1000, eng = engine || M.engine, T = baseType(M, eng), w = M.wings[0], b = M.body, mm = (v) => R(v * k), notes = [];
  const d = SZ.makeDesign(T.id, span, {}, ctx);
  if (T.kind === 'flying_wing') { flyingWing(d, M, k, notes); return { design: d, type: T.id, notes, frame: { dx: d.wing.x - w.x * k, dz: d.wing.z - w.z * k } }; }
  if (G.layoutOf(d) !== M.layout) S3.setLayout(d, T, M.layout);
  if (d.struts && d.struts.kind === 'wing') delete d.struts;             // la tornapunta no se mide: no se inventa
  const Hh0 = M.wings.find((q) => q.role === 'htail'), loose = !!(b && Hh0 && Hh0.x > b.L * 1.04), two = M.booms.length || (loose && ((M.fins[0] && M.fins[0].y) || M.tail === 'inv_v'));      // cola más allá del cuerpo: la sujetan uno o dos tubos
  if (two && d.fuselage.kind !== 'twin_boom') S3.setFuselage(d, T, 'twin_boom'); if (loose && !two) S3.setFuselage(d, T, 'pod_boom');
  const tail = M.layout === 'conventional' || M.layout === 'biplane' || M.layout === 'triplane' ? (M.tail === 'none' ? 'conventional' : M.tail) : 'none', fin = M.fins[0];
  if (G.tailType(d) !== tail || (tail === 'none' && (d.tail.fins >= 2) !== !!(fin && fin.y))) S3.setTail(d, T, tail, fin && fin.y ? 2 : 1);
  if (d.engines.layout !== eng) S3.setEngines(d, T, eng);
  S3.setGear(d, T, M.gear ? M.gear.kind : 'none'); S3.setControls(d, { ...T, flaps: false, spoiler: false });
  // peso, motor y equipo: los calcula el taller; las formas, medidas
  d.assist.auto = { ...d.assist.auto, wing: false, wing2: false, htail: false, vtail: false, fuselage: false, cg: false };
  const z0 = b ? b.zc : w.z;
  const put = (s, q, flat) => {
    const foil = foilOf(q.tc, q.cam); if (foil) s.airfoil = flat ? (Math.abs(q.cam) < 0.01 ? 'naca:0009' : s.airfoil) : foil;
    s.span = mm(q.span); s.root_chord = Math.max(10, mm(q.cr)); s.tip_chord = Math.max(8, mm(q.ct)); s.sweep = mm(q.sweep); s.x = mm(q.x); s.z = mm(q.z - z0); s.dihedral = flat === 'v' ? 0 : R(q.dih, 0.5); if (Math.abs(s.dihedral) < 0.6) s.dihedral = 0;
    s.incidence = Math.abs(q.inc) > 0.7 ? clamp(R(q.inc, 0.5), -5, 6) : 0; if (!flat) s.twist = Math.abs(q.twist) > 0.6 ? clamp(R(q.twist, 0.5), -5, 2) : 0;
    s.shape = 'trap'; delete s.panels; s.tip = q.tip;
    if (q.shape === 'elliptic') { s.shape = 'elliptic'; s.tip = 'square'; s.ell_ref = clamp(R(q.er, 0.01), 0, 1); s.sweep = mm(q.sw); s.tip_chord = R(0.22 * s.root_chord); }
    if (q.shape === 'panels' && q.nodes.length > 2) { const N = q.nodes, dih = (i) => R(Math.atan2(N[i + 1].z - N[i].z, N[i + 1].y - N[i].y) * 180 / Math.PI, 0.5); s.shape = 'panels'; s.dihedral = dih(0); s.panels = N.slice(1, -1).map((n, i) => ({ y: mm(n.y), chord: mm(n.c), x: mm(n.x - N[0].x), dihedral: dih(i + 1) })); }
  };
  put(d.wing, w); d.assist.form = S3.formIdOf({ ...d, assist: {} }, T); d.assist.span = span;
  const same = M.wings.filter((q) => ['upper', 'lower'].includes(q.role)).sort((p, q) => q.area - p.area), H = M.wings.find((q) => q.role === 'htail');
  if (same[0] && d.wing2) { put(d.wing2, same[0]); d.wing2.role = same[0].role; } if (same[1] && d.wing3) { put(d.wing3, same[1]); d.wing3.role = same[1].role === 'upper' ? 'upper' : 'middle'; if (same[1].role === 'lower') d.wing3.role = 'lower'; }
  const other = M.wings.find((q) => q.role === 'canard' || q.role === 'tandem'); if (other && d.wing2) { put(d.wing2, other); d.wing2.role = other.role; }
  if (H && d.htail.on) { const v = tail === 'v' || tail === 'inv_v', a = Math.abs(H.dih) * Math.PI / 180; put(d.htail, H, v ? 'v' : 'cola'); if (v) { d.tail.vangle = R(clamp(Math.abs(H.dih), 10, 60)); d.htail.span = mm(H.span / Math.cos(a)); d.htail.sweep = mm(H.sweep); } d.htail.elevator = { ...d.htail.elevator, on: true }; }
  if (fin && d.vtail.on) { const v = d.vtail, near = b ? b.rows.reduce((p, q) => (Math.abs(q.x - fin.x - 0.55 * fin.cr) < Math.abs(p.x - fin.x - 0.55 * fin.cr) ? q : p)) : null, sink = near && !fin.y && fin.z - near.zt < 0.25 * fin.h && fin.z > near.zb ? Math.max(4, fin.z - near.zt + Math.min(0.35 * (near.zt - near.zb), 14)) : Math.min(6, 0.05 * fin.h), top = tail === 't' && H ? H.z : fin.z + fin.h; Object.assign(v, { height: mm(top - fin.z + sink), root_chord: mm(fin.cr + (fin.cr - fin.ct) * sink / fin.h), tip_chord: Math.max(8, mm(fin.ct)), sweep: mm(fin.sweep * (1 + sink / fin.h)), x: mm(fin.x - fin.sweep * sink / fin.h), z: mm(fin.z - sink - z0) }); d.tail.ventral = 0; if (fin.y) { d.tail.fin_y = mm(fin.y); d.tail.cant = R(clamp(fin.cant, -20, 45)); }
    if (tail === 'h' && H) { const under = H.z - fin.z; d.tail.ventral = clamp(R(under / fin.h, 0.01), 0, 0.5); v.height = mm(fin.h); v.z = mm(H.z - z0); } }
  else if (!fin && d.vtail.on && tail !== 'v' && tail !== 'inv_v') notes.push('fin');
  // cuerpo por secciones
  const f = d.fuselage; if (b) {
    const L = b.L; f.length = mm(L); f.width = Math.max(b.flat ? 8 : 20, mm(b.W)); f.height = Math.max(20, mm(b.H)); f.canopy = { on: false, kind: (f.canopy && f.canopy.kind) || 'bubble' }; f.cowl = { kind: 'none' }; if (b.flat) { f.kind = 'profile'; f.width = Math.min(f.width, 14); } else if (f.kind === 'profile') f.kind = 'sport';
    const row = B.rowOf(f.kind), nose = eng === 'nose' ? null : row.nose, W = b.W, Hh = b.H, q = (u) => { if (!nose) return 1; const t = clamp(u / nose.close, 0, 1); return Math.max(0.08, Math.max(0, 1 - (1 - t) ** 2) ** nose.e); };
    const all = [{ ...b.rows[0], x: 0 }, ...b.rows, { ...b.rows[b.rows.length - 1], x: L }].map((r) => { const u = r.x / L, s = q(u), zn = nose ? nose.z * Hh : 0, zm = r.zm - z0, zc = (zn + (zm - zn) / s) / Hh; return { x: u, w: clamp(2 * r.a / W / s, 0.03, 1.5), top: clamp((r.zt - r.zm) / Hh / s, 0, 1.2), bot: clamp((r.zm - r.zb) / Hh / s, 0, 1.2), nt: clamp(r.nt, 1.3, 8), nb: clamp(r.nb, 1.3, 8), zc: clamp(zc, -1, 1) }; });
    const pick = [0, all.length - 1], er = (a, c, e) => { const t = (e.x - a.x) / (c.x - a.x || 1); return Math.max(...['w', 'top', 'bot', 'zc'].map((key) => Math.abs(e[key] - a[key] - (c[key] - a[key]) * t))) + 0.01 * Math.abs(e.nt - a.nt - (c.nt - a.nt) * t); };
    while (pick.length < 18) { let m = 0, at = -1; for (let i = 1; i < pick.length; i++) for (let j = pick[i - 1] + 1; j < pick[i]; j++) { if (all[j].x - all[pick[i - 1]].x < 0.012 || all[pick[i]].x - all[j].x < 0.012) continue; const e = er(all[pick[i - 1]], all[pick[i]], all[j]); if (e > m) { m = e; at = j; } } if (m < 0.012) break; pick.push(at); pick.sort((a, c) => a - c); }
    f.sections = pick.map((i) => Object.fromEntries(Object.entries(all[i]).map(([key, v]) => [key, +v.toFixed(4)])));
    f.nose = mm(0.2 * L); f.hatch = { on: !b.flat, x0: mm(0.1 * L), len: Math.min(140, mm(0.18 * L)), side: 'top' };
    if (two) f.booms = { on: true, y: mm(fin && fin.y ? fin.y : M.booms[0] ? M.booms[0].y : Hh0.span / 2), d: clamp(mm(M.booms[0] ? M.booms[0].d * 0.8 : 10), 6, 16) };
  }
  if (M.gear) { d.gear.wheel_d = clamp(mm(M.gear.d), 20, 160); d.gear.track = clamp(+(2 * M.gear.y / 1000).toFixed(2), 0.08, 0.6); }
  if (M.pods.length && ['twin', 'quad', 'edf_pods'].includes(eng)) d.engines.y = M.pods.map((p) => clamp(+(p.y / (w.span / 2)).toFixed(3), 0.08, 0.92));
  // lo que calcula el taller, con las formas ya puestas
  const wk = clone(d); S3.derive(wk, T, ctx, { ...d.assist.auto, cuts: false }); SZ.fitStructure(d, wk, T, ctx);
  const keep = M.pods.length ? { y: d.engines.y, nac_d: clamp(mm(Math.max(...M.pods.map((p) => p.d))), 28, 160), nac_len: clamp(mm(M.pods[0].x1 - M.pods[0].x0) || 120, 40, 500) } : null;
  const calc = () => { for (const [p, v] of Object.entries(SZ.computeAuto(d, ctx).vals)) G.setPath(d, p, clone(v)); if (keep) Object.assign(d.engines, eng === 'edf_pods' ? { y: keep.y } : keep); };
  calc(); if (keep) d.assist.auto.power = false; if (S3.fitSpars(d, ctx)) calc(); if (d.struts) S3.fitStruts(d, ctx); S3.fitControls(d, ctx);
  return { design: d, type: T.id, notes, frame: { dx: 0, dz: -z0 * k } };
}
function flyingWing(d, M, k, notes) {
  const w = M.wings[0], mm = (v) => R(v * k), W = d.wing, f = M.fins[0]; Object.assign(W, { span: mm(w.span), root_chord: mm(w.cr), tip_chord: mm(w.ct), sweep: mm(w.sweep), dihedral: Math.abs(w.dih) < 0.6 ? 0 : R(w.dih, 0.5), twist: Math.abs(w.twist) > 0.6 ? clamp(R(w.twist, 0.5), -8, 2) : W.twist }); W.kink = { ...W.kink, on: false };
  if (w.shape === 'panels' && w.nodes.length === 3) W.kink = { on: true, y: mm(w.nodes[1].y), chord: mm(w.nodes[1].c), sweep: mm(w.nodes[1].x - w.nodes[0].x) };
  if (f && f.y > 0.8 * w.span / 2) Object.assign(d.winglets, { on: true, height: mm(f.h), root_chord: mm(f.cr), tip_chord: mm(f.ct), sweep: mm(f.sweep) }); else d.winglets.on = false;
  d.assist.auto = { ...d.assist.auto, wing: false, vtail: false }; for (const [p, v] of Object.entries(SZ.computeAuto(d, ctx).vals)) G.setPath(d, p, clone(v)); void notes;
}
/* silueta de un montón de triángulos por un eje: mapa de bits. Para comparar dos aviones ya colocados igual */
export function shadow(P, U, V, box, n = 220) {
  const s = Math.max(box.hi[U] - box.lo[U], box.hi[V] - box.lo[V]) / n, W = Math.ceil((box.hi[U] - box.lo[U]) / s) + 2, H = Math.ceil((box.hi[V] - box.lo[V]) / s) + 2, M = new Uint8Array(W * H);
  for (let q = 0; q < P.length; q += 9) { const x = [0, 3, 6].map((i) => (P[q + i + U] - box.lo[U]) / s + 0.5), y = [0, 3, 6].map((i) => (P[q + i + V] - box.lo[V]) / s + 0.5), y0 = Math.max(0, Math.floor(Math.min(...y))), y1 = Math.min(H - 1, Math.floor(Math.max(...y))); for (let r = y0; r <= y1; r++) { let a = Infinity, b = -Infinity; for (let e = 0; e < 3; e++) { const j = (e + 1) % 3; let ya = y[e], yb = y[j], xa = x[e], xb = x[j]; if (ya > yb) { [ya, yb, xa, xb] = [yb, ya, xb, xa]; } if (yb < r || ya > r + 1) continue; for (const c of [Math.max(ya, r), Math.min(yb, r + 1)]) { const X = yb - ya > 1e-9 ? xa + (xb - xa) * (c - ya) / (yb - ya) : xa; a = Math.min(a, X); b = Math.max(b, X); } if (yb - ya <= 1e-9) { a = Math.min(a, xa, xb); b = Math.max(b, xa, xb); } } for (let i = Math.max(0, Math.floor(a)); i <= Math.min(W - 1, Math.floor(b)); i++) M[r * W + i] = 1; } }
  return M;
}
export const iou = (A, C) => { let i = 0, u = 0; for (let k = 0; k < A.length; k++) { i += A[k] & C[k]; u += A[k] | C[k]; } return u ? i / u : 0; };
/* parecido de las tres siluetas (0–1): planta, perfil, frente. A y C en los mismos ejes y mm */
export function likeness(A, C) { const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (const P of [A, C]) for (let i = 0; i < P.length; i++) { const j = i % 3; if (P[i] < lo[j]) lo[j] = P[i]; if (P[i] > hi[j]) hi[j] = P[i]; } const box = { lo, hi }; return [[0, 1], [0, 2], [1, 2]].map(([u, v]) => iou(shadow(A, u, v, box), shadow(C, u, v, box))); }
export function soup(d) { const P = G.buildPreview(d, ctx.getAf), out = []; for (const p of P.pieces) for (const i of p.mesh.i) out.push(p.mesh.v[3 * i], p.mesh.v[3 * i + 1], p.mesh.v[3 * i + 2]); return Float32Array.from(out); }
/* el modelo importado, llevado a los ejes y mm del diseño (frame = lo que devuelve toDesign) */
export function place(pos, M, span, frame) { const k = M.k * span / 1000, ox = (M.x0 || 0) * span / 1000, P = new Float32Array(pos.length); for (let q = 0; q < pos.length; q += 3) { const v = [pos[q] - M.c[0], pos[q + 1] - M.c[1], pos[q + 2] - M.c[2]]; for (let j = 0; j < 3; j++) P[q + j] = (M.R[j][0] * v[0] + M.R[j][1] * v[1] + M.R[j][2] * v[2]) * k + (j === 0 ? frame.dx - ox : j === 2 ? frame.dz : 0); } return P; }
