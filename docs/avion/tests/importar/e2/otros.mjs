// Cosas que NO son un avión entero: nadie las miró al hacer el prototipo. node e2/otros.mjs [--detalle]
// Cada una se prueba tal cual y con giro, escala y desorden al azar (cinco veces). Tiene que decir «no lo reconozco» (M.ok = false).
import * as Gn from '../gen.mjs'; import { mod } from '../lib.mjs'; import { fileURLToPath } from 'node:url';
const { measure } = await mod('importmeasure.js?v=1');
class S {
  constructor() { this.a = []; }
  tri(p, q, r) { this.a.push(...p, ...q, ...r); return this; }
  quad(a, b, c, d) { return this.tri(a, b, c).tri(a, c, d); }
  rings(R) { for (let i = 1; i < R.length; i++) { const A = R[i - 1], B = R[i], n = A.length; for (let k = 0; k < n; k++) this.quad(A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]); } for (const r of [R[0], R[R.length - 1]]) { const c = r.reduce((s, p) => s.map((v, j) => v + p[j] / r.length), [0, 0, 0]); for (let k = 0; k < r.length; k++) this.tri(c, r[k], r[(k + 1) % r.length]); } return this; }
  box(x0, y0, z0, x1, y1, z1) { return this.rings([z0, z1].map((z) => [[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]])); }
  tube(p, q, r, r2 = r, n = 20) { const d = q.map((v, i) => v - p[i]), L = Math.hypot(...d), u = d.map((v) => v / L), w = Math.abs(u[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], x = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], a = x(u, w), l = Math.hypot(...a), e = a.map((v) => v / l), f = x(u, e); return this.rings([[p, r], [q, r2]].map(([o, rr]) => Array.from({ length: n }, (_, k) => { const t = 2 * Math.PI * k / n; return o.map((v, i) => v + Math.max(rr, 0.01) * (Math.cos(t) * e[i] + Math.sin(t) * f[i])); }))); }
  ball(c, r, n = 14) { return this.rings(Array.from({ length: n - 1 }, (_, i) => { const a = Math.PI * (i + 1) / n; return Array.from({ length: 2 * n }, (_, k) => [c[0] + r[0] * Math.sin(a) * Math.cos(Math.PI * k / n), c[1] + r[1] * Math.sin(a) * Math.sin(Math.PI * k / n), c[2] + r[2] * Math.cos(a)]); })); }
  /* ala: perfil fino entre dos secciones [x, y, z, cuerda, grosor] */
  blade(A, B, up = false) { const sec = ([x, y, z, c, t]) => Array.from({ length: 24 }, (_, k) => { const f = 2 * Math.PI * k / 24, u = (1 - Math.cos(f)) / 2, v = Math.sin(f) * t / 2; return up ? [x + u * c, y + v, z] : [x + u * c, y, z + v]; }); return this.rings([sec(A), sec(B)]); }
  plate(P, z0, z1) { return this.rings([z0, z1].map((z) => P.map(([x, y]) => [x, y, z]))); }
  get pos() { return Float32Array.from(this.a); }
}
const rot = (n, r, f) => Array.from({ length: n }, (_, i) => f(2 * Math.PI * i / n, r));
export const OTHERS = {
  silla: () => new S().box(0, 0, 40, 45, 45, 44).box(41, 0, 44, 45, 45, 95).box(0, 0, 0, 4, 4, 40).box(41, 0, 0, 45, 4, 40).box(0, 41, 0, 4, 45, 40).box(41, 41, 0, 45, 45, 40),
  mesa: () => new S().box(0, 0, 70, 160, 80, 74).box(4, 4, 0, 10, 10, 70).box(150, 4, 0, 156, 10, 70).box(4, 70, 0, 10, 76, 70).box(150, 70, 0, 156, 76, 70),
  persona: () => new S().ball([0, 0, 165], [11, 9, 13]).tube([0, 0, 90], [0, 0, 150], 14, 18).tube([0, 9, 0], [0, 8, 90], 6, 9).tube([0, -9, 0], [0, -8, 90], 6, 9).tube([0, 18, 145], [0, 75, 140], 5, 3.5).tube([0, -18, 145], [0, -75, 140], 5, 3.5),
  coche_alas: () => new S().box(0, -45, 5, 300, 45, 35).box(80, -30, 35, 190, 30, 60).box(-45, -90, 4, -5, 90, 9).box(300, -70, 60, 335, 70, 64).box(305, -72, 20, 330, -68, 66).box(305, 68, 20, 330, 72, 66).tube([20, -95, 15], [20, -65, 15], 22).tube([20, 65, 15], [20, 95, 15], 22).tube([260, -95, 15], [260, -65, 15], 24).tube([260, 65, 15], [260, 95, 15], 24),
  cohete: () => { const s = new S().tube([0, 0, 0], [0, 0, 260], 18).tube([0, 0, 260], [0, 0, 330], 18, 0.2); for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) s.quad([18 * a, 18 * b, 0], [55 * a, 55 * b, -10], [55 * a, 55 * b, 25], [18 * a, 18 * b, 70]); return s; },
  dron: () => { const s = new S().box(-35, -35, -12, 35, 35, 18); for (const a of [45, 135, 225, 315]) { const c = Math.cos(a * Math.PI / 180), q = Math.sin(a * Math.PI / 180); s.tube([20 * c, 20 * q, 0], [160 * c, 160 * q, 0], 6).tube([160 * c, 160 * q, -8], [160 * c, 160 * q, 20], 12).box(160 * c - 60, 160 * q - 5, 20, 160 * c + 60, 160 * q + 5, 22); } return s; },
  helicoptero: () => new S().ball([0, 0, 0], [70, 32, 36]).tube([50, 0, 8], [240, 0, 14], 12, 5).box(-200, -9, 48, 200, 9, 51).tube([0, 0, 30], [0, 0, 50], 4).blade([215, 0, 10, 40, 5], [240, 0, 60, 24, 4], true).tube([-50, -30, -52], [60, -30, -52], 3).tube([-50, 30, -52], [60, 30, -52], 3),
  barco_vela: () => new S().ball([0, 0, 0], [150, 40, 30]).tube([-10, 0, 20], [-10, 0, 280], 3).quad([-5, 0, 40], [120, 0, 40], [-5, 0, 270], [-5, 0, 270]).quad([-15, 0, 40], [-110, 0, 40], [-15, 0, 220], [-15, 0, 220]),
  barco: () => new S().rings([[-200, 5, 40], [-120, 40, 30], [100, 45, 30], [200, 35, 32]].map(([x, w, h]) => [[x, -w, h], [x, w, h], [x, w * 0.6, -20], [x, -w * 0.6, -20]])).box(-20, -25, 30, 110, 25, 80).tube([60, 0, 80], [60, 0, 120], 10),
  helice: () => new S().tube([0, 0, -8], [0, 0, 8], 9).blade([-9, 0, 0, 18, 5], [-4, 130, 6, 10, 2]).blade([-9, 0, 0, 18, 5], [-4, -130, 6, 10, 2]),
  helice3: () => { const s = new S().tube([0, 0, -8], [0, 0, 8], 12); for (const a of [0, 120, 240]) { const c = Math.cos(a * Math.PI / 180), q = Math.sin(a * Math.PI / 180); s.quad([-9 * q, 9 * c, -4], [9 * q, -9 * c, 4], [130 * c + 6 * q, 130 * q - 6 * c, 2], [130 * c - 6 * q, 130 * q + 6 * c, -2]); } return s; },
  bumeran: () => new S().blade([0, 0, 0, 45, 6], [120, 200, 0, 30, 5]).blade([0, 0, 0, 45, 6], [120, -200, 0, 30, 5]),
  espada: () => new S().box(-2, -20, 0, 2, 20, 400).box(-8, -70, -12, 8, 70, 0).tube([0, 0, -90], [0, 0, -12], 10).ball([0, 0, -100], [14, 14, 14]),
  ala_entera: () => new S().blade([0, 0, 0, 200, 24], [15, 600, 40, 140, 16]).blade([0, 0, 0, 200, 24], [15, -600, 40, 140, 16]),
  ala_recta: () => new S().blade([0, -500, 0, 180, 22], [0, 500, 0, 180, 22]),
  cuerpo_solo: () => new S().rings([[0, 6], [60, 30], [250, 42], [500, 30], [800, 8]].map(([x, r]) => Array.from({ length: 24 }, (_, k) => [x, r * Math.cos(k * Math.PI / 12), 1.2 * r * Math.sin(k * Math.PI / 12)]))),
  cola_sola: () => new S().blade([0, 0, 0, 100, 9], [30, 180, 0, 70, 7]).blade([0, 0, 0, 100, 9], [30, -180, 0, 70, 7]).blade([0, 0, 0, 110, 9], [50, 0, 140, 60, 6], true),
  cama_simetrica: () => { const s = new S(); for (const g of [1, -1]) { s.box(0, g * 20, 0, 150, g * 45, 190).box(0, g * 60, 0, 110, g * 74, 120).box(170, g * 15, 0, 230, g * 70, 200); } return s; },
  cruz: () => new S().box(-10, -10, 0, 10, 10, 300).box(-10, -90, 180, 10, 90, 200),
  letra_t: () => new S().box(0, -12, 0, 20, 12, 200).box(0, -90, 200, 20, 90, 230),
  letra_h: () => new S().box(0, -90, 0, 20, -65, 200).box(0, 65, 0, 20, 90, 200).box(0, -65, 88, 20, 65, 112),
  engranaje: () => new S().plate(rot(72, 60, (a, r) => { const q = r + (Math.floor(a / (Math.PI / 18)) % 2 ? 8 : 0); return [q * Math.cos(a), q * Math.sin(a)]; }), 0, 12),
  estrella: () => new S().plate(rot(10, 1, (a) => { const q = Math.round(a / (Math.PI / 5)) % 2 ? 40 : 100; return [q * Math.cos(a), q * Math.sin(a)]; }), 0, 10),
  rosquilla: () => { const s = new S(), P = (i, j) => { const a = i * Math.PI / 24, b = j * Math.PI / 12; return [(80 + 25 * Math.cos(b)) * Math.cos(a), (80 + 25 * Math.cos(b)) * Math.sin(a), 25 * Math.sin(b)]; }; for (let i = 0; i < 48; i++) for (let j = 0; j < 24; j++) s.quad(P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)); return s; },
  jarron: () => new S().rings([[0, 30], [40, 55], [110, 60], [170, 22], [200, 34]].map(([z, r]) => Array.from({ length: 32 }, (_, k) => [r * Math.cos(k * Math.PI / 16), r * Math.sin(k * Math.PI / 16), z]))),
  satelite: () => new S().box(-40, -40, -60, 40, 40, 60).box(-30, 60, -2, 30, 360, 2).box(-30, -360, -2, 30, -60, 2).tube([0, 40, 0], [0, 60, 0], 4).tube([0, -60, 0], [0, -40, 0], 4).tube([0, 0, 60], [0, 0, 90], 5, 45),
  ventilador: () => { const s = new S().tube([0, 0, 0], [0, 0, 40], 30).tube([0, 0, 40], [0, 0, 140], 6); for (let i = 0; i < 4; i++) { const c = Math.cos(i * Math.PI / 2), q = Math.sin(i * Math.PI / 2), P = (r, w) => [r * c - w * q, r * q + w * c, 10]; s.quad(P(30, -20), P(30, 20), P(260, 26), P(260, -26)); } return s; },
  soporte: () => new S().box(0, 0, 0, 80, 60, 5).box(0, 0, 5, 5, 60, 90).box(5, 27, 5, 60, 33, 45),
  llave: () => new S().box(0, -9, 0, 160, 9, 8).tube([0, 0, 0], [0, 0, 8], 24).tube([160, 0, 0], [160, 0, 8], 20),
  casa: () => new S().box(0, 0, 0, 120, 90, 70).rings([[-8, 1], [128, 1]].map(([x]) => [[x, -10, 70], [x, 100, 70], [x, 45, 120]])),
  sofa: () => new S().box(0, 0, 0, 80, 200, 40).box(60, 0, 40, 80, 200, 85).box(0, 0, 40, 60, 18, 62).box(0, 182, 40, 60, 200, 62),
  submarino: () => new S().ball([0, 0, 0], [300, 40, 40], 24).box(-60, -10, 30, 20, 10, 75).blade([250, 0, 0, 40, 5], [265, 70, 0, 25, 4]).blade([250, 0, 0, 40, 5], [265, -70, 0, 25, 4]).blade([250, 0, 0, 40, 5], [265, 0, 70, 25, 4], true).blade([250, 0, 0, 40, 5], [265, 0, -70, 25, 4], true),
  misil: () => { const s = new S().tube([0, 0, 0], [400, 0, 0], 16).tube([-60, 0, 0], [0, 0, 0], 0.2, 16); for (const x of [150, 350]) { const h = x > 200 ? 55 : 45; s.blade([x, 0, 0, 60, 4], [x + 35, h, 0, 25, 3]).blade([x, 0, 0, 60, 4], [x + 35, -h, 0, 25, 3]).blade([x, 0, 0, 60, 4], [x + 35, 0, h, 25, 3], true).blade([x, 0, 0, 60, 4], [x + 35, 0, -h, 25, 3], true); } return s; },
  perchero: () => new S().tube([0, 0, 0], [0, 200, 60], 4).tube([0, 0, 0], [0, -200, 60], 4).tube([0, 200, 60], [0, -200, 60], 4).tube([0, 0, 60], [0, 0, 120], 3),
  paraguas: () => new S().rings([[0, 200], [40, 170], [80, 100], [95, 5]].map(([z, r]) => Array.from({ length: 24 }, (_, k) => [r * Math.cos(k * Math.PI / 12), r * Math.sin(k * Math.PI / 12), z]))).tube([0, 0, -200], [0, 0, 90], 4),
  plancha: () => new S().box(0, 0, 0, 300, 500, 5),
  caja_abierta: () => new S().box(0, 0, 0, 150, 220, 3).box(0, 0, 3, 3, 220, 60).box(147, 0, 3, 150, 220, 60).box(0, 0, 3, 150, 3, 60).box(0, 217, 3, 150, 220, 60),
  ruido: () => { const r = Gn.rng(5), s = new S(); for (let i = 0; i < 3000; i++) { const p = [r() * 500, r() * 500, r() * 500]; s.tri(p, p.map((v) => v + r() * 20), p.map((v) => v + r() * 20)); } return s; },
  torre: () => new S().box(-60, -60, 0, 60, 60, 10).box(-20, -20, 10, 20, 20, 300).box(-50, -50, 300, 50, 50, 320),
  pinza: () => new S().box(0, 10, 0, 160, 16, 20).box(0, -16, 0, 160, -10, 20).tube([80, -16, 10], [80, 16, 10], 8),
  mariposa: () => new S().ball([0, 0, 0], [50, 6, 6]).plate([[-40, 5], [-70, 90], [-10, 110], [5, 20]], -1, 1).plate([[-40, -5], [-70, -90], [-10, -110], [5, -20]], -1, 1).plate([[5, 10], [20, 70], [60, 60], [40, 5]], -1, 1).plate([[5, -10], [20, -70], [60, -60], [40, -5]], -1, 1),
};
/* montones simétricos al azar de cajas, bolas y tubos: muebles, robots, trastos */
export function heap(q) {
  const r = Gn.rng(9000 + q), u = (a, b) => a + (b - a) * r(), s = new S(), n = 2 + Math.floor(r() * 6);
  for (let i = 0; i < n; i++) { const c = [u(-120, 120), r() < 0.4 ? 0 : u(10, 150), u(-90, 90)], z = [u(4, 90), u(4, 90), u(3, 70)], k = r(); for (const g of c[1] ? [1, -1] : [1]) { const y = c[1] * g; if (k < 0.55) s.box(c[0] - z[0], y - z[1], c[2] - z[2], c[0] + z[0], y + z[1], c[2] + z[2]); else if (k < 0.75) s.ball([c[0], y, c[2]], z); else s.tube([c[0], y, c[2] - z[2]], [c[0] + u(-20, 20), y, c[2] + z[2]], z[0] / 2, z[1] / 2); } }
  return s;
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  // una línea JSON por prueba; e2/otros_resumen.mjs las junta.  node e2/otros.mjs i/n [--azar N] [--separadas]
  const [i, n] = (process.argv[2] || '0/1').split('/').map(Number), R = (a, b, c) => { const [ca, sa, cb, sb, cc, sc] = [a, b, c].flatMap((v) => [Math.cos(v), Math.sin(v)]); return Gn.mul(Gn.mul([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]], [[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]]), [[1, 0, 0], [0, cc, -sc], [0, sc, cc]]); };
  const J = [], arg = (k) => (process.argv.includes(k) ? +process.argv[process.argv.indexOf(k) + 1] || 1 : 0);
  for (const [id, f] of Object.entries({ ...OTHERS, ...Object.fromEntries(Gn.JUNK.map((j) => ['g_' + j, () => Gn.junk(j)])) })) for (let k = 0; k < 5; k++) J.push(() => { const P = f().pos, r = Gn.rng(k * 91 + 7); return ['cosa', id + '#' + k, k ? Gn.spoil(P, { rot: k < 3 ? Gn.ROTS[Math.floor(r() * 24)] : R(r() * 6, r() * 6, r() * 6), scale: [1, 0.001, 0.04, 3][k - 1], shift: [r() * 99, r() * 99, 0], flip: 0.5, shuffle: true, seed: k }) : P]; });
  for (let q = 0; q < arg('--azar'); q++) J.push(() => ['montón', 'm' + q, heap(q).pos]);
  if (arg('--separadas')) {                                             // las piezas de cada avión apartadas como en la vista «separada» del taller
    const { G, getAf } = await import('../lib.mjs');
    for (const f of [0, 0.25, 0.5, 1]) for (const id of Gn.IDS) J.push(() => { const a = []; for (const p of G.buildPreview(Gn.workshop(id).design, getAf).pieces) { const e = (p.explode || [0, 0, 0]).map((v) => v * f); for (const i of p.mesh.i) for (let j = 0; j < 3; j++) a.push(p.mesh.v[3 * i + j] + e[j]); } return ['separadas×' + f, id, Float32Array.from(a)]; });
  }
  for (let j = i; j < J.length; j += n) { const [set, id, P] = J[j](), M = measure(P), r = (v) => (typeof v === 'number' ? +v.toFixed(2) : v); console.log(JSON.stringify({ set, id, ok: M.ok, why: M.why, sure: M.sure, loose: M.loose, side: M.side, warn: M.warn, got: M.ok ? `${M.layout}/${M.tail}` : '', w: M.ok ? M.wings.map((w) => [w.role, w.span, w.cr, w.ct, w.tc].map(r)) : 0, f: M.fins.length, b: M.body && [M.body.L, M.body.W, M.body.H].map(Math.round).join('x') })); }
}
