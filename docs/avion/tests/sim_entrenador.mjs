// Entrenador de mentira, hecho a mano, para probar sim_fisica.js sin depender de sim_modelo.js: 1,2 m, 1,1 kg, ala alta con diedro, NACA 2412, cola y deriva.
// La influencia entre franjas sale de una herradura por franja (Weissinger: torbellino en 1/4, punto en 3/4), los dos lados y la deriva.
const PI = Math.PI, D2R = PI / 180;
function seg(P, A, B) { const a = P.map((v, i) => v - A[i]), b = P.map((v, i) => v - B[i]), c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], ra = Math.hypot(...a), rb = Math.hypot(...b), c2 = c[0] ** 2 + c[1] ** 2 + c[2] ** 2; if (c2 < 1e-14) return [0, 0, 0]; const l = B.map((v, i) => v - A[i]), k = l.reduce((s, v, i) => s + v * (a[i] / ra - b[i] / rb), 0) / c2 / (4 * PI); return c.map((v) => v * k); }
export function herraduras(L, e = 0) {      // L = [{A, B (extremos del 1/4, ejes avión), p, n, c, cuerda, cla2d}] → {W, WT}
  const n = L.length, W = new Float64Array(n * n), WT = new Float64Array(n * n), far = 200;
  for (let i = 0; i < n; i++) { const p = L[i], C = p.p.map((v, k) => v + p.c[k] * p.cuerda / 2), T = [-far / 2, p.p[1], p.p[2]]; for (let j = 0; j < n; j++) { const q = L[j], A8 = [-far, q.A[1], q.A[2]], B8 = [-far, q.B[1], q.B[2]], v = [seg(C, A8, q.A), seg(C, q.A, q.B), seg(C, q.B, B8)].reduce((s, x) => s.map((y, k) => y + x[k])), t = [seg(T, A8, q.A), seg(T, q.B, B8)].reduce((s, x) => s.map((y, k) => y + x[k])), d = (x) => x.reduce((s, y, k) => s + y * p.n[k], 0); W[i * n + j] = -d(v) - (i === j ? 2 / (p.cuerda * p.cla2d) : 0); WT[i * n + j] = -d(t) / 2; } }
  return { W: Array.from(W), WT: Array.from(WT) };
}
// una superficie: raíz y punta (borde de ataque), en metros desde el CG y ejes avión; lado +1 derecha, −1 izquierda, 0 deriva
export function franjas(id, { le0, le1, c0, c1, n = 10, inc = 0, tor = 0, lado = 1, f, vert = false }) {
  const out = []; for (let i = 0; i < n; i++) { const E = [i / n, i === n - 1 ? (i + 0.75) / n : (i + 1) / n].map((t) => { const c = c0 + (c1 - c0) * t, p = le0.map((v, k) => v + (le1[k] - v) * t); return [p[0] - c / 4, p[1], p[2], c]; }), t = (i + 0.5) / n, a = inc + tor * t, [P, Q] = E, cuerda = (P[3] + Q[3]) / 2, w = Math.hypot(Q[1] - P[1], Q[2] - P[2]), sp = [0, (Q[1] - P[1]) / w, (Q[2] - P[2]) / w], c = [-Math.cos(a), 0, Math.sin(a)];
    // n = s × c orientada: la fuerza + hacia arriba en alas; hacia la derecha en la deriva
    let nn = [c[1] * sp[2] - c[2] * sp[1], c[2] * sp[0] - c[0] * sp[2], c[0] * sp[1] - c[1] * sp[0]]; if (vert ? nn[1] < 0 : nn[2] > 0) nn = nn.map((v) => -v); const L = Math.hypot(Q[0] - P[0], w), inv = vert ? (Q[2] < P[2] ? 1 : 0) : lado < 0 ? 1 : 0, ends = [P.slice(0, 3), Q.slice(0, 3)]; if (inv) ends.reverse();
    // el sentido A→B tiene que dar fuerza hacia n con el aire de frente: F ∝ V × l
    const l = ends[1].map((v, k) => v - ends[0][k]), Fd = [0, -(-1) * l[2] * 1, -1 * l[1]]; if (Fd[1] * nn[1] + Fd[2] * nn[2] < 0) ends.reverse();
    out.push({ id: `${id}${lado < 0 ? 'i' : ''}${i}`, sup: id, lado, p: P.slice(0, 3).map((v, k) => (v + Q[k]) / 2), n: nn, c, cuerda, area: cuerda * w, cla2d: 2 * PI * w / L, A: ends[0], B: ends[1], ...f(t) }); }
  return out;
}
export const GRUPO = { T0: 9.5, A0: 17, W0: 180, rpm0: 8600, Vp: 21.8, Vcero: 26.2, volt: 10.6, Wh: 24.4, n: 1, nb: 1, s: 3, mah: 2200, D: 10, P: 6, edf: 0, kv: 1000 };
export function entrenador(o = {}) {
  const dx = o.cg || 0, D = 4 * D2R, s = 0.6, P2412 = { a0: -2.08 * D2R, th: 0.12, camb: 0.02, cm0: -0.053 }, sim = { a0: 0, th: 0.06, camb: 0, cm0: 0 }, al = (k) => (t) => ({ ...P2412, mandos: t > 0.5 && t < 0.95 ? [{ fn: 'ail', tau: 0.6, k }] : t < 0.5 ? [{ fn: 'flap', tau: 0.6, k: 1 }] : [] }), co = () => ({ ...sim, mandos: [{ fn: 'ele', tau: 0.65, k: -1 }] });
  const X = 0.055 + dx, L = [];      // borde de ataque del ala: el CG al 27 % de la cuerda
  for (const l of [1, -1]) L.push(...franjas('wing', { le0: [X, 0, -0.05], le1: [X, l * s * Math.cos(D), -0.05 - s * Math.sin(D)], c0: 0.2, c1: 0.2, n: 14, inc: 2 * D2R, tor: 0, lado: l, f: al(-l) }));
  for (const l of [1, -1]) L.push(...franjas('htail', { le0: [-0.55 + dx, 0, 0], le1: [-0.57 + dx, l * 0.22, 0], c0: 0.14, c1: 0.11, n: 6, inc: -1 * D2R, lado: l, f: co }));
  L.push(...franjas('vtail', { le0: [-0.55 + dx, 0, -0.01], le1: [-0.62 + dx, 0, -0.17], c0: 0.16, c1: 0.09, n: 5, lado: 0, vert: true, f: () => ({ ...sim, mandos: [{ fn: 'rud', tau: 0.65, k: -1 }] }) }));
  return { masa: 1.1, cg: [0, 0, 0], I: [0.036, 0.055, 0.086, 0.001], paneles: L.map(({ A, B, ...p }) => p), ...herraduras(L), cuerpo: { roce: [{ S: 0.24, L: 0.95, k: 1.25 }], x0: 0.28 + dx, largo: 0.95, ancho: 0.08, alto: 0.09, z: 0, vol: 0.0045 }, motores: [{ p: [0.3 + dx, 0, 0], dir: [1, 0, 0], G: GRUPO, D: 0.254, giro: 1, inercia: 1e-4 }],
    tren: [{ id: 'rueda_d', p: [0.06 + dx, 0.13, 0.12], radio: 0.03 }, { id: 'rueda_i', p: [0.06 + dx, -0.13, 0.12], radio: 0.03 }, { id: 'rueda_cola', p: [-0.62 + dx, 0, 0.03], radio: 0.012, gira: 25, k: 600 }], puntas: [{ id: 'punta_d', p: [0, 0.6, -0.09] }, { id: 'punta_i', p: [0, -0.6, -0.09] }, { id: 'morro', tipo: 'morro', p: [0.28 + dx, 0, 0.03] }, { id: 'helice', tipo: 'helice', p: [0.3 + dx, 0, 0.127] }, { id: 'cola', p: [-0.66 + dx, 0, -0.17] }],
    mandos: { ail: { recorrido: 18, vel: 400 }, ele: { recorrido: 18, vel: 400 }, rud: { recorrido: 25, vel: 400 }, flap: { recorrido: 30, vel: 60 } }, avisos: [] };
}
