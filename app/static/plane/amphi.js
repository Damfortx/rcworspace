// Taller de aviones RC — hidroavión anfibio: las aletas flotantes pegadas al casco y el pilón carenado del motor.
// MISMAS fórmulas que mech3d/aircraft_amphi.py (allí están explicadas); medidas en data/fuselages.json: fila `sponsons` del fuselaje y tabla `sponson`.
// Sin DOM ni three.js. mm; X hacia la cola, +Y derecha, Z arriba.
import { catalog } from './catalog.js?v=1';
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const lin = (a, b, n) => Array.from({ length: n }, (_, k) => a + (b - a) * k / (n - 1));
export const V_ST = [0, 0.3, 0.55, 0.75, 0.9, 1], TAB_IN = 8;   // estaciones de dentro afuera; lo que entra cada espiga en el casco

// ------------------------------------------------------------------ aletas flotantes
/* F = BodyFus, cuts = cortes del fuselaje (mm) → {x0, c0, y0, y1, z0, …, tabs} o null si ese fuselaje no las lleva */
export function sponsonData(row, F, on, cuts = [], tenon = 12, P = {}) {
  const s = row && row.sponsons; if (!s || !on || !F) return null;
  const [bx, by] = (P.bed || [220, 220]).map(Number), th = s.t * F.H, cap = Math.max(Math.max(bx, by) - 4, P.fit_diagonal === false ? 0 : Math.SQRT2 * Math.min(bx, by) - th - 6);   // se imprime de pie sobre la punta: la cuerda, como mucho, la diagonal de la cama
  const S = { x0: s.x * F.Ln, c0: Math.min(s.len * F.Ln, cap), y0: F.W / 2, y1: F.W / 2 + s.out * F.W, z0: s.z * F.H, dz: s.up * F.W, th, tip: s.tip, sweep: s.sweep, tt: s.tt, e: s.e, tabs: [] };
  for (const u of s.tabs) {                                            // dos espigas; si un corte del fuselaje pasa cerca, se corren hacia el centro o hacia fuera
    let x = S.x0 + u * S.c0;
    for (const c of cuts) if (x + 10 > c - tenon - 3 && x - 10 < c + 3) x = u < 0.5 === (c - tenon - 13 > S.x0 + 0.12 * S.c0) ? c - tenon - 13 : c + 13;
    S.tabs.push({ x, z: S.z0 + sponsonMid((x - S.x0) / S.c0) * S.th });
  }
  return S;
}
const tab = () => catalog.shapes.sponson || [[0, 0.1, -0.1], [1, 0.1, -0.1]];
const at = (u) => { const T = tab(); let k = 0; while (k < T.length - 2 && u >= T[k + 1][0]) k++; const f = clamp((u - T[k][0]) / (T[k + 1][0] - T[k][0]), 0, 1); return [T[k][1] + (T[k + 1][1] - T[k][1]) * f, T[k][2] + (T[k + 1][2] - T[k][2]) * f]; };
export const sponsonMid = (u) => { const [a, b] = at(u); return (a + b) / 2; };
// contorno cerrado (x, z) a la distancia y del centro: por arriba de atrás adelante y por debajo de vuelta
export function sponsonRing(S, y) {
  const v = clamp((y - S.y0) / (S.y1 - S.y0), 0, 1), k = v ** S.e, c = S.c0 * (1 - (1 - S.tip) * k), x = S.x0 + S.sweep * (S.c0 - c), z = S.z0 + S.dz * v, h = S.th * (1 - (1 - S.tt) * k), T = tab();
  return [...T.slice().reverse().map((r) => [x + r[0] * c, z + r[1] * h]), ...T.map((r) => [x + r[0] * c, z + r[2] * h])];
}
// malla de la aleta derecha: la raíz sigue la piel del casco
export function sponsonMesh(b, S, F, box) {
  const R = V_ST.map((v) => { const y = S.y0 + v * (S.y1 - S.y0), P = sponsonRing(S, y); return [...P, P[0]].map(([x, z], i) => [x, v ? y : F.halfW(x, z) + 0.05, z, (x - S.x0) / S.c0, i % P.length < P.length / 2 ? 1 : 0, 0]); });
  b.grid(R);
  const n = tab().length, cap = (r) => { for (let i = 0; i < n - 1; i++) b.grid([[r[i], r[i + 1]], [r[2 * n - 1 - i], r[2 * n - 2 - i]]]); };
  cap(R[R.length - 1]); cap(R[0].slice().map((p) => p));
  for (const t of S.tabs) { const h = tabRoot(S, F, t); box(b, t.x - 9, t.x + 9, h - TAB_IN, h + 2, t.z - 1.6, t.z + 1.6); }
}
export const tabRoot = (S, F, t) => Math.min(...[-9, 9].flatMap((d) => [-1.6, 1.6].map((e) => F.halfW(t.x + d, t.z + e))));
export const sponsonArea = (S) => { let a = 0; for (let i = 1; i < V_ST.length; i++) { const q = [V_ST[i - 1], V_ST[i]].map((v) => { const P = sponsonRing(S, S.y0 + v * (S.y1 - S.y0)); let l = 0; P.forEach((p, k) => { const r = P[(k + 1) % P.length]; l += Math.hypot(p[0] - r[0], p[1] - r[1]); }); return l; }); a += (q[0] + q[1]) / 2 * (V_ST[i] - V_ST[i - 1]) * (S.y1 - S.y0); } return a; };
// ¿pasa un ala por el sitio de la aleta? z(x, y, cara) = altura del ala o null
export function sponsonHit(S, z) {
  for (const v of [0.05, 0.5, 1]) { const y = S.y0 + v * (S.y1 - S.y0), P = sponsonRing(S, y), a = Math.min(...P.map((p) => p[1])) - 3, b = Math.max(...P.map((p) => p[1])) + 3; for (const u of [0, 0.25, 0.5, 0.75, 1]) { const x = S.x0 + u * S.c0, l = z(x, y, 'lo'), h = z(x, y, 'up'); if (l != null && l < b && h > a) return true; } }
  return false;
}
// siluetas: planta (x = Y, y = X), perfil (x = X, y = −Z) y frente (x = Y, y = −Z)
export function sponsonSil(S, add) {
  const E = V_ST.map((v) => { const y = S.y0 + v * (S.y1 - S.y0), P = sponsonRing(S, y); return { y, x0: Math.min(...P.map((p) => p[0])), x1: Math.max(...P.map((p) => p[0])), a: Math.max(...P.map((p) => p[1])), b: Math.min(...P.map((p) => p[1])) }; });
  for (const s of [1, -1]) { add('top', 'sponson', [[0, E[0].x0], ...E.map((e) => [s * e.y, e.x0]), ...E.slice().reverse().map((e) => [s * e.y, e.x1]), [0, E[0].x1]]); add('front', 'sponson', [[0, -E[0].a], ...E.map((e) => [s * e.y, -e.a]), ...E.slice().reverse().map((e) => [s * e.y, -e.b]), [0, -E[0].b]]); }
  add('side', 'sponson', sponsonRing(S, S.y0).map(([x, z]) => [x, -z]));
}

// ------------------------------------------------------------------ pilón carenado: ancho en la base, con el borde de ataque en flecha, y sin escalón hasta la góndola
/* xs, cp, tp = centro, cuerda y grueso donde hoy va la columna recta → {xb, cb, tb} abajo y {xs, cp, tp} arriba */
export const pylonBase = (xs, cp, tp, N) => ({ xb: xs - 0.375 * cp - 0.24 * N, cb: 1.75 * cp, tb: 1.3 * tp });
// centro, semicuerda y semigrueso a la altura z (n = góndola con zb abajo y zt = donde se une a la góndola)
export function pylonAt(n, z) { const f = clamp((z - n.zb) / Math.max(n.zt - n.zb, 1), 0, 1); return [n.xb + (n.xs - n.xb) * f, (n.cb + (n.cp - n.cb) * f) / 2, (n.tb + (n.tp - n.tb) * f) / 2]; }
export const pylonLevels = (n) => lin(n.zb, n.zt, 2);
