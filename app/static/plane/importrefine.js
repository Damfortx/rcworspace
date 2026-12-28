// Taller de aviones RC — segunda vuelta del «parecido»: con el avión paramétrico ya puesto encima del modelo, se vuelve a medir el modelo pegado a cada parte
// (cuerdas, quiebros, diedro, perfil, deriva, góndolas) y se ajusta lo que el diseño de hoy ya sabe guardar. Sin DOM ni red.
//   refine(D, A, M, span, ctx) → diseño limpio y recalculado     D = lo que devuelve toDesign de importfit.js · A = triángulos del modelo en los ejes y mm del avión (place) · ctx = {getAf}
//   refineSlow(rest, …) → lo mismo, soltando el hilo entre paso y paso con await rest()
//   better(D, A, M, span, ctx) → D con el diseño ajustado, sólo si ninguna de las tres siluetas empeora más de medio punto; si no, D tal cual
import * as G from './geom.js?v=3';
import * as SZ from './sizing.js?v=3';
import * as S3 from './sizing3.js?v=1';
import * as F from './importfit.js?v=1';
import { cleanDesign } from './share.js?v=1';

const D2R = Math.PI / 180, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), R = (v, s = 1) => +(Math.round(v / s) * s).toFixed(4), med = (a) => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (s[(n - 1) >> 1] + s[n >> 1]) / 2 : NaN; };
const ts = (P) => { const M = []; for (let i = 0; i < P.length; i++) for (let j = 0; j < i; j++) if (P[i][0] !== P[j][0]) M.push((P[i][1] - P[j][1]) / (P[i][0] - P[j][0])); const b = P.length > 1 ? med(M) : 0; return [med(P.map(([x, y]) => y - b * x)), b]; };
/* índice por eje: qué triángulos cruzan cada franja (cortar 80 veces una malla grande sin recorrerla entera) */
class Cortes {
  constructor(P) { this.P = P; this.ix = {}; }
  de(e) {
    if (this.ix[e]) return this.ix[e]; const P = this.P, n = P.length / 9; let lo = Infinity, hi = -Infinity; for (let i = e; i < P.length; i += 3) { if (P[i] < lo) lo = P[i]; if (P[i] > hi) hi = P[i]; }
    const B = 256, w = (hi - lo) / B || 1, L = Array.from({ length: B }, () => []); for (let t = 0; t < n; t++) { const o = 9 * t + e, a = Math.min(P[o], P[o + 3], P[o + 6]), b = Math.max(P[o], P[o + 3], P[o + 6]); for (let k = clamp(Math.floor((a - lo) / w), 0, B - 1); k <= clamp(Math.floor((b - lo) / w), 0, B - 1); k++) L[k].push(t); }
    return (this.ix[e] = { lo, hi, w, L });
  }
  /* segmentos [u1, v1, u2, v2] del corte eje = c */
  en(e, c) {
    const I = this.de(e), P = this.P, k = Math.floor((c - I.lo) / I.w); if (k < 0 || k >= I.L.length) return []; const [u, v] = [[1, 2], [0, 2], [0, 1]][e], out = [];
    for (const t of I.L[k]) { const q = []; for (let i = 0; i < 3; i++) { const a = 9 * t + 3 * i, b = 9 * t + 3 * ((i + 1) % 3), A = P[a + e] - c, B = P[b + e] - c; if ((A <= 0) !== (B <= 0)) { const s = A / (A - B); q.push(P[a + u] + s * (P[b + u] - P[a + u]), P[a + v] + s * (P[b + v] - P[a + v])); } } if (q.length === 4) out.push(q); }
    return out;
  }
}
/* grupos de segmentos que se tocan (a menos de g mm) */
function grupos(S, g) {
  const F = S.map((_, i) => i), f = (i) => { while (F[i] !== i) i = F[i] = F[F[i]]; return i; }, H = new Map();
  S.forEach((s, i) => { const n = Math.min(400, Math.ceil(Math.hypot(s[2] - s[0], s[3] - s[1]) / g) + 1); for (let q = 0; q <= n; q++) { const x = Math.floor((s[0] + (s[2] - s[0]) * q / n) / g), y = Math.floor((s[1] + (s[3] - s[1]) * q / n) / g); for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) { const o = H.get((x + a) * 65537 + y + b); if (o !== undefined) F[f(o)] = f(i); } H.set(x * 65537 + y, i); } });
  const out = new Map(); S.forEach((s, i) => { const r = f(i); if (!out.has(r)) out.set(r, []); out.get(r).push(s); }); return [...out.values()];
}
const caja = (g) => { let a = 1e9, b = -1e9, c = 1e9, d = -1e9; for (const s of g) { a = Math.min(a, s[0], s[2]); b = Math.max(b, s[0], s[2]); c = Math.min(c, s[1], s[3]); d = Math.max(d, s[1], s[3]); } return { a, b, c, d }; };
/* una sección (corte de una superficie): borde de ataque y de salida, y espesor y curva en 11 puntos de la cuerda */
const U = [0.04, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.96];
function seccion(S) {
  let le = null, te = null; for (const s of S) for (const i of [0, 2]) { if (!le || s[i] < le[0]) le = [s[i], s[i + 1]]; if (!te || s[i] > te[0]) te = [s[i], s[i + 1]]; }
  if (!le || te[0] - le[0] < 2) return null; const medio = (x) => { let a = 1e9, b = -1e9; for (const s of S) { const p = Math.min(s[0], s[2]), q = Math.max(s[0], s[2]); if (x < p || x > q) continue; for (const z of q - p > 1e-6 ? [s[1] + (s[3] - s[1]) * (x - s[0]) / (s[2] - s[0])] : [s[1], s[3]]) { a = Math.min(a, z); b = Math.max(b, z); } } return a > b ? null : [a, b]; };
  const c = te[0] - le[0], e0 = medio(le[0] + 0.004 * c), e1 = medio(te[0] - 0.004 * c); if (e0) le[1] = (e0[0] + e0[1]) / 2; if (e1) te[1] = (e1[0] + e1[1]) / 2;
  const T = [], C = []; for (const u of U) { const m = medio(le[0] + u * c), z = le[1] + (te[1] - le[1]) * u; T.push(m ? (m[1] - m[0]) / c : NaN); C.push(m ? ((m[1] + m[0]) / 2 - z) / c : NaN); }
  return { x: le[0], c, zl: le[1], zt: te[1], z25: le[1] + 0.25 * (te[1] - le[1]), a: Math.atan2(te[1] - le[1], c) / D2R, T, C };
}
/* de la raíz a la punta siguiendo la superficie: cada corte se busca donde lo dejó el anterior */
function estaciones(K, S, G, span, lim) {
  const out = [], Lm = lim.y1, ys = []; for (let i = 0; i <= 44; i++) ys.push(lim.y0 + (Lm * 0.94 - lim.y0) * i / 44); for (let i = 1; i <= 30; i++) ys.push(Lm * 0.94 + (Lm * 0.06 - 0.3) * i / 30);
  for (const sg of [1, -1]) { let prev = null, back = null;
    for (const y of ys) {
      const t = clamp(y / S.L, 0, 1), a = G.surfPoint(S, t, 0, 0), b = G.surfPoint(S, t, 1, 0), ex = prev ? { x: prev.x, c: prev.c, zl: prev.zl, zt: prev.zt } : { x: a[0], c: b[0] - a[0], zl: a[2], zt: b[2] };
      const punta = y > 0.9 * Lm, tol = (punta ? 0.03 : 0.022) * span, mid = (x) => ex.zl + (ex.zt - ex.zl) * clamp((x - ex.x) / ex.c, 0, 1), seg = K.en(1, sg * y).filter((s) => { const x = (s[0] + s[2]) / 2, z = (s[1] + s[3]) / 2; return x > ex.x - 0.45 * ex.c - 5 && x < ex.x + 1.45 * ex.c + 5 && z < mid(x) + tol * (punta ? 2.5 : 1) && z > mid(x) - tol; });
      if (!seg.length) continue; let best = null; for (const g of grupos(seg, Math.max(0.6, 0.0022 * span))) { const q = caja(g), o = Math.min(q.b, ex.x + ex.c) - Math.max(q.a, ex.x), v = o / (q.b - q.a + ex.c - Math.max(0, o)); if (!best || v > best.v) best = { v, g }; }
      if (!best || best.v < (punta ? 0.15 : 0.45)) continue; const q = seccion(best.g); if (!q) continue; q.y = y; q.sg = sg; out.push(q);
      if (!back || Math.abs(q.zl - prev.zl) < 0.02 * span + 1.6 * (y - back)) prev = q; back = y;
    } }
  return out;
}
/* la línea quebrada (hasta n tramos) que mejor sigue varias medidas a la vez: programación dinámica sobre las propias estaciones; cada desvío cuenta hasta un tope, así un bulto suelto no manda */
function quebrada(P, keys, n, tope, sep) {
  const N = P.length, dev = (i, j) => { let s = 0; for (let k = i + 1; k < j; k++) { const u = (P[k].y - P[i].y) / (P[j].y - P[i].y); let e = 0; for (const q of keys) e = Math.max(e, Math.abs(P[k][q] - P[i][q] - (P[j][q] - P[i][q]) * u)); s += Math.min(e, tope) * P[k].w; } return s; };
  const C = Array.from({ length: N }, () => new Float64Array(N)); for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) C[i][j] = dev(i, j);
  const best = []; let F = new Float64Array(N).fill(Infinity); F[0] = 0; const back = [];
  for (let k = 1; k <= n; k++) { const Q = new Float64Array(N).fill(Infinity), B = new Int32Array(N).fill(-1); for (let j = 1; j < N; j++) for (let i = 0; i < j; i++) { if (F[i] === Infinity || P[j].y - P[i].y < sep) continue; const v = F[i] + C[i][j]; if (v < Q[j]) { Q[j] = v; B[j] = i; } } back.push(B); F = Q; const path = [N - 1]; let ok = F[N - 1] < Infinity; for (let q = k - 1; ok && q >= 0; q--) path.unshift(back[q][path[0]]); best.push(ok ? { cost: F[N - 1], path } : { cost: Infinity }); }
  return best;
}
/* las dos alas juntas, y mediana de tres para quitar cortes raros */
function juntar(E) {
  const by = new Map(); for (const q of E) { const k = q.y.toFixed(3); if (!by.has(k)) by.set(k, []); by.get(k).push(q); }
  let L = [...by.values()].map((g) => { const m = (f) => med(g.map(f)); return { y: g[0].y, le: m((q) => q.x), te: m((q) => q.x + q.c), zl: m((q) => q.zl), zt: m((q) => q.zt), a: m((q) => q.a), c: m((q) => q.c), T: U.map((_, i) => med(g.map((q) => q.T[i]).filter(Number.isFinite))), C: U.map((_, i) => med(g.map((q) => q.C[i]).filter(Number.isFinite))) }; }).sort((a, b) => a.y - b.y);
  return L.map((q, i) => { const g = L.slice(Math.max(0, i - 1), i + 2); if (g.length < 3) return q; const o = { ...q }; for (const k of ['le', 'te', 'zl', 'zt', 'a']) o[k] = med(g.map((p) => p[k])); return o; });
}
function medirSup(d, k, K, G, span, y0 = null) {
  const S = G.surf(d, k), I = K.de(1), top = Math.max(-I.lo, I.hi), y1 = k === 'wing' ? top - 0.0008 * span : Math.min(top, S.L * 1.06); let body = 0;
  if (G.isOn(d, 'fuselage')) { const x = S.x + 0.4 * S.cr, D = G.fuseDims(d, clamp(x, 0, d.fuselage.length)), z = S.z; if (z > (D.zb ?? D.zc - D.b) - 0.01 * span && z < (D.zt ?? D.zc + D.b) + 0.01 * span) body = D.a; }
  const E = juntar(estaciones(K, S, G, span, { y0: y0 ?? Math.min(body + 0.012 * span, 0.4 * S.L), y1 })); return E;
}
/* planta de una superficie horizontal. dmax: diedro mayor que admite un tramo (hoy 60) */
function planta(d, k, E, G, span, { dmax = 60, nmax = 6, plano = false } = {}) {
  if (E.length < 14) return null; const s = d[k], P0 = E.filter((q) => q.te - q.le > 4), yT = P0[P0.length - 1].y; if (yT < 0.7 * s.span / 2) return null;
  // inclinación: recta robusta en la parte limpia del ala
  const lim = P0.filter((q) => q.y < 0.88 * yT), [a0, a1] = ts(lim.filter((_, i) => i % 2 === 0).map((q) => [q.y, q.a])), L = yT + 0.0008 * span, inc = Math.abs(a0) > 0.4 ? clamp(R(-a0, 0.1), -6, 8) : 0, tw = k === 'htail' ? 0 : Math.abs(a1 * L) > 0.5 ? clamp(R(-a1 * L, 0.1), -8, 6) : 0;
  // (el ángulo del dibujo es atan(caída/cuerda): morro arriba = incidencia positiva)
  const [cr0, crb] = ts(P0.slice(0, 12).map((q) => [q.y, q.te - q.le])), [x0, xb] = ts(P0.slice(0, 12).map((q) => [q.y, q.le])), [z0] = ts(P0.slice(0, 12).map((q) => [q.y, q.zl + 0.25 * (q.zt - q.zl)])); void crb; void xb;
  const base = { inc, x: x0, cr: cr0, z: z0, zp: z0, roll: 0, y0: 0 }, N = P0.map((q, i) => { const c = Math.hypot(q.te - q.le, q.zt - q.zl), f = G.toFlat(base, [q.le + 0.25 * (q.te - q.le), q.y, q.zl + 0.25 * (q.zt - q.zl)]), w = ((P0[i + 1] || q).y - (P0[i - 1] || q).y) / 2 / L; return { y: q.y, le: f[0] - 0.25 * c, te: f[0] + 0.75 * c, z: f[2], w }; });
  // hasta la raíz: la recta de los primeros cortes
  const h = N.slice(0, 10), at = (key) => ts(h.map((q) => [q.y, q[key]]))[0]; N.unshift({ y: 0, le: at('le'), te: at('te'), z: at('z'), w: 0 }); N.push({ ...N[N.length - 1], y: L, w: 0 });
  const tol = 0.0028 * span, B = quebrada(N, ['le', 'te', 'z'], nmax, 0.03 * span, 11); let n = 0; while (n < B.length - 1 && B[n].cost > 0.0009 * span && B[n + 1].cost < 0.8 * B[n].cost) n++; if (B[n].cost === Infinity) return null; void tol;
  const Q = B[n].path.map((i) => N[i]), dih = (i, a, b) => clamp(R(Math.atan2(Q[i + 1].z - Q[i].z, Q[i + 1].y - Q[i].y) / D2R, 0.1), a, b), o = { ...s, span: R(2 * L), root_chord: Math.max(20, R(Q[0].te - Q[0].le)), tip_chord: Math.max(10, R(Q[Q.length - 1].te - Q[Q.length - 1].le)), sweep: R(Q[Q.length - 1].le - Q[0].le), x: R(Q[0].le), z: R(Q[0].z, 0.1), dihedral: dih(0, -15, 20), incidence: inc, tip: 'square', shape: 'trap' };
  if (k !== 'htail') { o.twist = tw; o.twist_auto = false; } delete o.panels;
  if (Q.length > 2) { o.shape = 'panels'; o.panels = Q.slice(1, -1).map((q, i) => ({ y: R(q.y), chord: Math.max(10, R(q.te - q.le)), x: R(q.le - Q[0].le), dihedral: dih(i + 1, -45, dmax) })); }
  if (plano) return { o, Q, L }; return o;
}
/* NACA de 4 cifras que mejor sigue las secciones de una zona */
const YT = (u) => 5 * (0.2969 * Math.sqrt(u) - 0.126 * u - 0.3516 * u * u + 0.2843 * u ** 3 - 0.1036 * u ** 4);
function naca(E, tmin = 5) {
  const T = U.map((_, i) => med(E.map((q) => q.T[i]).filter(Number.isFinite))), C = U.map((_, i) => med(E.map((q) => q.C[i]).filter(Number.isFinite))); if (T.some((v) => !Number.isFinite(v))) return null;
  let sa = 0, sb = 0; U.forEach((u, i) => { const y = 2 * YT(u); sa += y * T[i]; sb += y * y; }); const t = sa / sb; if (t < 0.02) return null; let best = null;
  for (let m = 0; m <= 7; m++) for (let p = m ? 2 : 0; p <= (m ? 7 : 0); p++) { const M = m / 100, q = p / 10, e = U.reduce((s, u, i) => s + (C[i] - (m ? (u < q ? M / q / q * (2 * q * u - u * u) : M / (1 - q) ** 2 * (1 - 2 * q + 2 * q * u - u * u)) : 0)) ** 2, 0); if (!best || e < best.e - 1e-9) best = { e, m, p }; }
  const err = Math.sqrt(U.reduce((s, u, i) => s + (T[i] - 2 * YT(u) * t) ** 2, 0) / U.length); return { id: `naca:${best.m}${best.p}${String(clamp(Math.round(100 * t), tmin, 24)).padStart(2, '0')}`, t, err, ec: Math.sqrt(best.e / U.length) };
}
function perfiles(d, k, E, tmin) {
  const L = E[E.length - 1].y, a = E.filter((q) => q.y < 0.4 * L), b = E.filter((q) => q.y > 0.6 * L && q.y < 0.9 * L), r = naca(a.length > 4 ? a : E, tmin), t = naca(b.length > 4 ? b : E, tmin); if (!r || !t) return null; return { airfoil: r.id, tip_airfoil: k === 'htail' ? undefined : t.id === r.id ? null : t.id, r, t };
}

/* góndolas: las que van bajo el ala o en ella. Devuelve [{y, d, x0, x1, z}] en mm (d = ancho mayor; z = centro) medidas en su parte delantera, donde van sueltas */
function gondolas(d, K, G, span, pods) {
  const out = [], S = G.surf(d, 'wing');
  for (const p of pods) {
    const t = clamp(p.y / S.L, 0, 1), le = G.surfPoint(S, t, 0, 0), te = G.surfPoint(S, t, 1, 0), W = [], b = 0.09 * span; let y = p.y, z = p.z;
    for (const sg of [1, -1]) for (let i = 0; i <= 60; i++) {
      const nt = (q) => { const w = q.b - q.a, h = q.d - q.c; return Math.min(w, h) - 1.2 * Math.abs(sg * (q.a + q.b) / 2 - y) - 0.6 * Math.abs(w - h); };
      const x = le[0] - 0.16 * span + (te[0] - le[0] + 0.24 * span) * i / 60, seg = K.en(0, x).filter((s) => Math.abs(sg * (s[0] + s[2]) / 2 - y) < b && Math.abs((s[1] + s[3]) / 2 - z) < b); if (!seg.length) continue;
      const g = grupos(seg, 0.0025 * span).map((q) => ({ q, ...caja(q) })).filter((q) => q.b - q.a > 0.012 * span && Math.abs(sg * (q.a + q.b) / 2 - y) < 0.05 * span).sort((a, c) => nt(c) - nt(a))[0]; if (!g) continue;
      W.push({ x, sg, w: g.b - g.a, y: sg * (g.a + g.b) / 2, lo: g.c, hi: g.d, front: x < le[0] - 1 });
    }
    const O = W.filter((q) => q.front && q.w < 0.16 * span && (q.hi - q.lo) < 1.35 * q.w && (q.hi - q.lo) > 0.72 * q.w), m0 = med(O.map((q) => q.w)), F = O.filter((q) => q.w < 1.3 * m0); if (F.length < 4) { out.push(null); continue; }
    const D = Math.max(...F.map((q) => q.w)), big = F.filter((q) => q.w > 0.9 * D), zc = med(big.map((q) => q.lo + q.w / 2)), yc = med(big.map((q) => q.y)), x0 = Math.min(...F.map((q) => q.x)), low = (q) => q.lo < zc - 0.05 * D, X = W.filter((q) => low(q)).map((q) => q.x);
    out.push({ y: yc, d: D, z: zc, x0: x0 - 0.006 * span, x1: Math.max(...X) + 0.003 * span, colgada: zc + D * 0.3 < G.surfPoint(S, t, 0.3, 0)[2] });
  }
  return out;
}
/* deriva (una, en el centro): estaciones en z y su quebrada. nodos = lo que pide; recta = lo que cabe hoy */
function deriva(d, K, G, span) {
  const v = d.vtail, S = G.surf(d, 'vtail'); if (!G.isOn(d, 'vtail')) return null; const tw = G.twinFins(d), z1 = Math.min(K.de(2).hi, S.z + S.L + 0.02 * span), f = d.fuselage, D = G.fuseDims(d, clamp(S.x + 0.5 * S.cr, 0, f.length)), z0 = Math.max(S.z, (tw ? S.z : D.zt ?? D.zc + D.b)) + 0.004 * span, E = [];
  for (const sg of tw ? [1, -1] : [1]) { let prev = null; for (let i = 0; i <= 50; i++) { const z = z1 - 0.0008 * span - (z1 - z0) * i / 50, t = clamp((z - S.z) / S.L, 0, 1), a = G.surfPoint(S, t, 0, 0), b = G.surfPoint(S, t, 1, 0), ex = prev || { x: a[0], c: b[0] - a[0], y: sg * a[1] }, seg = K.en(2, z).filter((s) => { const x = (s[0] + s[2]) / 2, y = (s[1] + s[3]) / 2; return Math.abs(y - ex.y) < 0.035 * span && x > ex.x - 0.5 * ex.c - 10 && x < ex.x + 1.5 * ex.c; }); if (!seg.length) continue;
    let best = null; for (const g of grupos(seg, 0.0025 * span)) { const q = caja(g), o = Math.min(q.b, ex.x + ex.c) - Math.max(q.a, ex.x), w = o / (q.b - q.a + ex.c - Math.max(0, o)); if (!best || w > best.w) best = { w, g }; } if (best.w < 0.35) continue; const q = seccion(best.g); if (!q || q.c > 1.35 * (b[0] - a[0]) + 6) continue; prev = { x: q.x, c: q.c, y: q.zl }; E.push({ y: z, le: q.x, te: q.x + q.c, o: sg * q.zl, T: q.T, C: q.C, w: 0.02, sg }); } }
  if (E.length < 10) return null; const by = new Map(); for (const q of E) { const k = q.y.toFixed(2); if (!by.has(k)) by.set(k, []); by.get(k).push(q); }
  const L = [...by.values()].map((g) => ({ y: g[0].y, le: med(g.map((q) => q.le)), te: med(g.map((q) => q.te)), o: med(g.map((q) => q.o)), w: 0.02 })).sort((a, b) => a.y - b.y), up = L.filter((q) => q.y > L[0].y + 0.25 * (L[L.length - 1].y - L[0].y)), [la, lb] = ts(up.map((q) => [q.y, q.le])), [ta, tb] = ts(up.map((q) => [q.y, q.te])), [oa, ob] = ts(L.map((q) => [q.y, q.o])), n = naca(E, 5);
  const B = quebrada(L, ['le', 'te'], 4, 0.03 * span, 8); let k = 0; while (k < B.length - 1 && B[k].cost > 0.0012 * span && B[k + 1].cost < 0.75 * B[k].cost) k++; const N = B[k].path.map((i) => L[i]);
  return { tw, L, nodos: N, le: [la, lb], te: [ta, tb], o: [oa, ob], top: z1, foil: n, err: Math.max(...L.map((q) => Math.abs(q.le - la - lb * q.y))) };
}
/* lo que de la deriva cabe hoy: un trapecio (y, si son dos, dónde nacen y cuánto se abren) */
function ponerDeriva(d, q, G) {
  const v = d.vtail, S = G.surf(d, 'vtail'), h0 = S.z, at = (l, z) => l[0] + l[1] * z, cant = q.tw ? clamp(R(Math.atan(q.o[1]) / D2R, 1), -20, 45) : 0, k = Math.cos(cant * D2R), top = q.top; if (G.tailType(d) === 't' || G.tailType(d) === 'h') return d;
  const cr = at(q.te, h0) - at(q.le, h0), ct = at(q.te, top) - at(q.le, top); if (!(cr > 15 && ct > 5)) return d;
  Object.assign(v, { root_chord: R(cr), tip_chord: Math.max(10, R(ct)), x: R(at(q.le, h0)), sweep: R(at(q.le, top) - at(q.le, h0)), height: R((top - h0) / k) }); if (q.tw) { d.tail.cant = cant; d.tail.fin_y = R(at(q.o, h0)); }
  if (q.foil) v.airfoil = `naca:00${String(clamp(Math.round(100 * q.foil.t), 5, 15)).padStart(2, '0')}`; return d;
}

/* ------------------------------------------------------------------ las etapas, una encima de otra */
/* peso, equipo, cortes, largueros y mandos, con las formas ya cambiadas (lo mismo que hace toDesign al final) */
function recalc(d, ctx) {
  const keep = G.clone(d.engines), w = d.assist.auto.power === false, calc = () => { for (const [p, v] of Object.entries(SZ.computeAuto(d, ctx).vals)) G.setPath(d, p, G.clone(v)); if (w) d.engines = G.clone(keep); };
  calc(); if (S3.fitSpars(d, ctx)) calc(); if (d.struts) S3.fitStruts(d, ctx); S3.fitControls(d, ctx); return d;
}
/* a trozos, para no parar la página: cada yield es un respiro */
function* run(D, A, M, span, ctx) {
  let d = G.clone(D.design); if (G.isFW(d)) return d; const K = new Cortes(A), k0 = span / 1000, E = {}, step = (f) => { const q = G.clone(d); try { if (f(q) !== false) d = q; } catch { /* esa parte se queda como estaba */ } };
  const sup = ['wing', 'wing2', 'wing3', 'htail'].filter((k) => G.isOn(d, k) && !(k === 'htail' && G.isVTail(d)));
  // el ala que toDesign bajó hasta el cuerpo se mide donde de verdad está
  const up = G.clone(d); if (D.notes && D.notes.includes('wing_moved') && M.wings[0]) up.wing.z = M.wings[0].z * k0 + D.frame.dz;
  for (const k of sup) { yield; try { E[k] = medirSup(up, k, K, G, span); } catch { E[k] = []; } }
  // si lo medido no se parece a lo que ya había (pegado al cuerpo, a otra ala…), no se toca: vale más lo de antes
  const area = (s) => { const P = [{ y: 0, c: +s.root_chord }, ...(s.shape === 'panels' ? (s.panels || []).map((p) => ({ y: +p.y, c: +p.chord })) : []), { y: +s.span / 2, c: +s.tip_chord }]; let a = 0; for (let i = 1; i < P.length; i++) a += (P[i].y - P[i - 1].y) * (P[i].c + P[i - 1].c); return a; }, near = (a, b, c) => c.shape === 'elliptic' || (area(a) > 0.72 * area(b) && area(a) < 1.4 * area(b) && Math.abs(a.x - b.x) < 0.35 * b.root_chord && Math.abs(a.span - b.span) < 0.12 * b.span);
  for (const k of sup) { yield; step((q) => { const o = planta(up, k, E[k], G, span, { dmax: 60 }); if (!o || !near(o, d[k], d[k])) { E[k] = E[k].length && o && !near(o, d[k], d[k]) ? [] : E[k]; return false; } if (k === 'wing' && up.wing.z !== d.wing.z) o.z = d.wing.z; q[k] = o; }); } yield;
  for (const k of sup) step((q) => { const p = E[k].length ? perfiles(q, k, E[k], 5) : null; if (!p) return false; q[k].airfoil = p.airfoil; if (p.tip_airfoil !== undefined) q[k].tip_airfoil = p.tip_airfoil; });
  let V = null; try { V = deriva(d, K, G, span); } catch { V = null; } if (V) step((q) => { ponerDeriva(q, V, G); });
  yield;
  // donde pasa el ala, el corte del cuerpo arrastra la carena de la raíz: esas filas siguen a las de delante y detrás; la panza se queda
  if (M.body && M.body.rows && !M.body.flat) step((q) => {
    const R0 = M.body.rows, z = M.wings.filter((s) => s.role !== 'htail'), on = (r) => z.some((s) => r.x > s.x - 8 && r.x < s.x + s.cr + 0.1 * s.sweep + 25), i0 = R0.findIndex(on), i1 = R0.length - 1 - [...R0].reverse().findIndex(on); if (i0 < 4 || i1 > R0.length - 5) return false; const a = R0[i0 - 1], b = R0[i1 + 1];
    const rows = R0.map((r, i) => { if (i < i0 || i > i1) return r; const u = (r.x - a.x) / (b.x - a.x), mx = (k) => a[k] + (b[k] - a[k]) * u; return { ...r, a: Math.min(r.a, mx('a')), zm: mx('zm'), nt: mx('nt'), nb: Math.max(mx('nb'), Math.min(r.nb, 3)) }; });
    const o = F.toDesign({ ...M, body: { ...M.body, rows, W: 2 * Math.max(...rows.map((r) => r.a)) } }, { span, engine: d.engines.layout }, ctx).design; q.fuselage.sections = o.fuselage.sections; q.fuselage.width = o.fuselage.width;
  });
  yield; if (M.pods && M.pods.length && ['twin', 'quad', 'edf_pods'].includes(d.engines.layout)) step((q) => {
    const g = gondolas(d, K, G, span, M.pods.map((p) => ({ y: p.y * k0, z: p.z * k0 + D.frame.dz }))).filter(Boolean); if (!g.length) return false; const S = G.surf(q, 'wing'), e = q.engines; q.assist.auto.power = false; e.y = g.map((p) => +(p.y / S.L).toFixed(4));
    if (e.layout === 'edf_pods') { const p = g[0], t = p.y / S.L, le = G.surfPoint(S, t, 0, 0), lo = G.surfPoint(S, t, 0.35, -0.04), w = Math.max(p.d, e.edf_d + 9); e.pod = { w: Math.round(w), l: Math.round(Math.max(p.x1 - p.x0, 1.4 * e.edf_d)), ahead: Math.round(le[0] - p.x0), drop: Math.round(Math.max(lo[2] - p.z, w / 2 + 6)) }; } else { e.nac_d = Math.round(Math.max(...g.map((p) => p.d))); e.nac_len = Math.round(g[0].x1 - g[0].x0); }
  });
  yield; return G.fillDefaults(cleanDesign(G.clone(recalc(d, ctx))));
}
export function refine(...a) { const g = run(...a); for (;;) { const r = g.next(); if (r.done) return r.value; } }
export async function refineSlow(rest, ...a) { const g = run(...a); for (;;) { const r = g.next(); if (r.done) return r.value; await rest(); } }
export function better(D, A, M, span, ctx) {
  try { const d = refine(D, A, M, span, ctx), a = F.likeness(A, F.soup(D.design, ctx.getAf)), b = F.likeness(A, F.soup(d, ctx.getAf)); return b.every((v, i) => v >= a[i] - 0.005) && b[0] + b[1] + b[2] > a[0] + a[1] + a[2] ? { ...D, design: d, like: b } : { ...D, like: a }; } catch { return D; }
}
