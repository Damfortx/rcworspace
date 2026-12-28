// Generador de mallas de prueba con su verdad (importar modelos). Nada sale de internet: 36 aviones del taller × 3 tamaños, aviones «ajenos» dibujados con otras
// fórmulas, y cosas que no son un avión. Todo determinista (semilla). Uso como módulo; `node gen.mjs muestras <carpeta>` escribe unos pocos archivos STL/OBJ/3MF reales.
import { G, B, SZ, S3, IDS, design, getAf, ctx } from './lib.mjs';
export { IDS };
export const rng = (s) => () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

// ---------------------------------------------------------------- verdad de un diseño del taller (mm, x hacia atrás, y a la derecha, z arriba)
export function truthOf(d) {
  const T = { frame: 'taller', surfaces: [], span: 0 };
  for (const k of G.surfKinds(d)) {
    const S = G.surf(d, k), N = [0, 0.25, 0.5, 0.75, 0.9, 1].map((t) => { const c = G.chordAt(S, t), p = G.surfPoint(S, t, 0, 0), q = G.surfPoint(S, t, 1, 0); return { t, c, le: p, te: q }; });
    const h = S.vertical ? 0 : Math.max(...N.map((n) => n.le[1]));
    T.surfaces.push({ kind: k, role: G.roleOf(d, k), vertical: !!S.vertical, L: S.L, cr: S.cr, ct: +d[k].tip_chord, nodes: N, y0: S.y0, half: h, dih: Math.atan2(N[4].le[2] - N[0].le[2], N[4].le[1] - N[0].le[1]) / G.D2R });
    if (!S.vertical) T.span = Math.max(T.span, 2 * h);
  }
  T.layout = G.layoutOf(d); T.tail = G.isFW(d) ? 'fw' : G.tailType(d); T.shape = G.isFW(d) ? 'fw' : G.shapeOf(d.wing); T.fw = G.isFW(d);
  if (!T.fw && G.isOn(d, 'fuselage')) {
    const f = d.fuselage, L = +f.length, pr = []; for (let i = 0; i <= 40; i++) { const D = G.fuseDims(d, L * i / 40), zt = D.zt ?? D.zc + D.b, zb = D.zb ?? D.zc - D.b; pr.push([L * i / 40, D.a, zt, zb]); }
    T.body = { L, W: 2 * Math.max(...pr.map((p) => p[1])), H: Math.max(...pr.map((p) => p[2])) - Math.min(...pr.map((p) => p[3])), prof: pr, kind: f.kind || 'classic' };
  }
  T.engines = T.fw ? { layout: d.motor.mount, props: [] } : { layout: (d.engines && d.engines.layout) || 'nose', props: G.propellers(d, getAf).map((p) => ({ x: p.x, y: p.y, z: p.z, d: p.d, kind: p.kind })) };
  T.gear = (d.gear && d.gear.kind) || 'none';
  return T;
}
// extras: la hélice, el motor, las ruedas… (como un modelo «completo»); sin ellos, sólo lo que se imprime
export function meshOf(d, extras = false) {
  const P = G.buildPreview(d, getAf), M = P.pieces.map((p) => p.mesh);
  if (extras) M.push(...B.bodyExtras(d, getAf).map((e) => e.mesh));
  let n = 0; for (const m of M) n += m.i.length; const pos = new Float32Array(n * 3); let k = 0;
  for (const m of M) for (const i of m.i) { pos[k++] = m.v[3 * i]; pos[k++] = m.v[3 * i + 1]; pos[k++] = m.v[3 * i + 2]; }
  return pos;
}
export function workshop(id, size = 'def', { extras = false } = {}) { const d = design(id, size); return { id: `${id}/${size}${extras ? '+extras' : ''}`, pos: meshOf(d, extras), truth: truthOf(d), design: d }; }
/* un avión al azar: tipo, tamaño y de 1 a 4 partes cambiadas; uno de cada cuatro, ajeno con medidas al azar */
export function random(q) {
  const r = rng(77000 + q * 13), pick = (a) => a[Math.floor(r() * a.length)], u = (a, b) => a + (b - a) * r();
  if (q % 4 === 3) {
    const b = u(600, 2400), cr = b * u(0.12, 0.27), ct = cr * u(0.35, 1), sw = b * u(-0.03, 0.12), L = b * u(0.65, 1.05), W = b * u(0.05, 0.1), H = W * u(0.9, 1.5), x = L * u(0.2, 0.34), hb = b * u(0.26, 0.42), hc = cr * u(0.45, 0.7), pos = pick([-0.36, 0, 0.42]), O = oval(L, W, H);
    return { ...foreign({ id: 'azar' + q, style: pick(['suave', 'suave', 'cajas', 'hojas']), tc: u(0.07, 0.16), wing: { b, cr, ct, sw, dih: u(-1, 7), x, z: H * pos }, h: { b: hb, cr: hc, ct: hc * u(0.5, 1), sw: hc * u(0, 0.5), x: L - hc * u(1, 1.25), z: H * 0.2 }, v: { h: b * u(0.09, 0.15), cr: hc * u(0.9, 1.3), ct: hc * u(0.4, 0.7), sw: hc * u(0.2, 0.7), x: L - hc * u(1.2, 1.4), z: H * 0.24 }, body: O, ...(r() < 0.3 ? { nac: { y: b * u(0.13, 0.2), x: x - cr * 0.4, L: cr * u(0.8, 1), d: b * u(0.035, 0.05), z: H * pos + 4 } } : { prop: r() < 0.5 ? { x: -14, z: 0, d: b * 0.24, n: pick([2, 3]) } : null }), gear: r() < 0.5 ? { x: x + cr * 0.1, y: b * 0.11, z0: -H * 0.4, z: -H * 0.5 - b * 0.07, r: b * 0.025, x2: L * 0.95, z2: -5 } : null }) };
  }
  for (;;) {
    const T = pick(SZ.TYPES.filter((t) => t.v3)), d = SZ.makeDesign(T.id, Math.round(u(T.span.min, T.span.max)), {}, ctx), n = 1 + Math.floor(r() * 4);
    try { for (let k = 0; k < n; k++) { const [part, val] = pick([['form', pick(S3.FORM_ORDER)], ['tail', pick(['conventional', 't', 'cruciform', 'v', 'inv_v', 'twin', 'h'])], ['fuselage', pick(['cabin', 'sport', 'warbird', 'barnstormer', 'racer', 'glider', 'airliner', 'cargo', 'jet', 'pod_boom', 'twin_boom'])], ['engines', pick(['nose', 'none', 'twin', 'quad', 'pusher'])], ['pos', pick(['high', 'mid', 'low'])], ['gear', pick(['none', 'tricycle', 'taildragger'])]]); if (S3.partWhy(d, part, val)) continue; S3.applyPart(d, T, part, val); }
      for (const [p, v] of Object.entries(SZ.computeAuto(d, ctx).vals)) G.setPath(d, p, G.clone(v)); const pos = meshOf(d, r() < 0.5); if (pos.some((v) => !Number.isFinite(v))) throw new Error('nan'); return { id: `azar${q}:${T.id}+${d.wing.shape || ''}/${d.tail.type}/${d.fuselage.kind}/${d.engines.layout}`, pos, truth: truthOf(d), design: d }; } catch { /* combinación imposible: otra */ }
  }
}

// ---------------------------------------------------------------- mallas ajenas: otras fórmulas, otras costumbres
class Soup {
  constructor() { this.a = []; }
  tri(p, q, r) { this.a.push(...p, ...q, ...r); }
  quad(a, b, c, d) { this.tri(a, b, c); this.tri(a, c, d); }
  rings(R, caps = true) { for (let i = 1; i < R.length; i++) { const A = R[i - 1], B = R[i], n = A.length; for (let k = 0; k < n; k++) this.quad(A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]); } if (caps) for (const r of [R[0], R[R.length - 1]]) { const c = r.reduce((s, p) => s.map((v, j) => v + p[j] / r.length), [0, 0, 0]); for (let k = 0; k < r.length; k++) this.tri(c, r[k], r[(k + 1) % r.length]); } }
  ball(c, r, n = 12) { const R = []; for (let i = 1; i < n; i++) { const a = Math.PI * i / n; R.push(Array.from({ length: 2 * n }, (_, k) => [c[0] + r[0] * Math.cos(a), c[1] + r[1] * Math.sin(a) * Math.cos(Math.PI * k / n), c[2] + r[2] * Math.sin(a) * Math.sin(Math.PI * k / n)])); } this.rings(R); }
  tube(p, q, r, n = 10) { const d = q.map((v, i) => v - p[i]), L = Math.hypot(...d), u = d.map((v) => v / L), w = Math.abs(u[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], a = cross(u, w), la = Math.hypot(...a), e = a.map((v) => v / la), f = cross(u, e); this.rings([p, q].map((o) => Array.from({ length: n }, (_, k) => { const t = 2 * Math.PI * k / n; return o.map((v, i) => v + r * (Math.cos(t) * e[i] + Math.sin(t) * f[i])); }))); }
  get pos() { return Float32Array.from(this.a); }
}
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const foil = (n, tc, m = 0.02, style = 'naca') => { const up = [], lo = []; for (let i = 0; i <= n; i++) { const x = (1 - Math.cos(Math.PI * i / n)) / 2, yc = m * 4 * x * (1 - x), t = style === 'slab' ? tc / 2 * Math.min(1, x / 0.08, (1 - x) / 0.3) : 5 * tc * (0.2969 * Math.sqrt(x) - 0.126 * x - 0.3516 * x * x + 0.2843 * x ** 3 - 0.1015 * x ** 4); up.push([x, yc + t]); lo.push([x, yc - t]); } return [...up, ...lo.reverse().slice(1, -1)]; };
/* p: medidas en mm con morro en x = 0. style: 'suave' (cuerpo ovalado, carena en la raíz, piloto, ruedas, antena), 'cajas' (pocos triángulos), 'hojas' (alas sin espesor) */
export function foreign(p) {
  const S = new Soup(), st = p.style || 'suave', nf = st === 'cajas' ? 4 : 24, T = { frame: 'ajeno', surfaces: [], span: p.wing.b, tail: p.tail || 'conventional', layout: p.layout || 'conventional', engines: { layout: p.nac ? 'twin' : 'nose', props: [] }, body: null };
  const wing = (w, role, tc, m) => {
    const R = (sg) => { const out = [], n = st === 'cajas' ? 1 : 10; for (let i = 0; i <= n; i++) { const t = i / n, y = t * w.b / 2, c = w.cr + (w.ct - w.cr) * t, x = w.x + w.sw * t, z = w.z + y * Math.tan((w.dih || 0) * Math.PI / 180), fair = st === 'suave' && t < 0.15 && !w.v ? 1 + 0.25 * (1 - t / 0.15) ** 2 : 1;
      if (st === 'hojas') { out.push([[x, sg * y, z], [x + c, sg * y, z]]); continue; }
      out.push(foil(nf, tc * fair, m, st === 'cajas' ? 'slab' : 'naca').map(([u, v]) => [x + c * (u * (fair > 1 ? 1 + (fair - 1) * 0.3 : 1)), sg * y, z + c * v])); } return out; };
    for (const sg of [1, -1]) { const r = R(sg); if (st === 'hojas') for (let i = 1; i < r.length; i++) S.quad(r[i - 1][0], r[i - 1][1], r[i][1], r[i][0]); else S.rings(r); }
    const nodes = [0, 0.25, 0.5, 0.75, 0.9, 1].map((t) => { const y = t * w.b / 2, c = w.cr + (w.ct - w.cr) * t, x = w.x + w.sw * t, z = w.z + y * Math.tan((w.dih || 0) * Math.PI / 180); return { t, c, le: [x, y, z], te: [x + c, y, z] }; });
    T.surfaces.push({ kind: role === 'htail' ? 'htail' : T.surfaces.length ? 'wing2' : 'wing', role, vertical: false, L: w.b / 2, cr: w.cr, ct: w.ct, nodes, y0: 0, half: w.b / 2, dih: w.dih || 0 });
  };
  wing(p.wing, 'main', p.tc || 0.12, 0.025); if (p.wing2) wing(p.wing2, p.wing2.role, p.tc || 0.12, 0.025);
  if (p.h) wing(p.h, 'htail', 0.09, 0);
  if (p.v) for (const y of p.v.y ? [p.v.y, -p.v.y] : [0]) { const v = p.v, n = st === 'cajas' ? 1 : 8, R = []; for (let i = 0; i <= n; i++) { const t = i / n, c = v.cr + (v.ct - v.cr) * t, x = v.x + v.sw * t, z = v.z + v.h * t; R.push(st === 'hojas' ? [[x, y, z], [x + c, y, z]] : foil(nf, 0.09, 0, st === 'cajas' ? 'slab' : 'naca').map(([u, q]) => [x + c * u, y + c * q, z])); } if (st === 'hojas') for (let i = 1; i < R.length; i++) S.quad(R[i - 1][0], R[i - 1][1], R[i][1], R[i][0]); else S.rings(R); }
  if (p.v) { const v = p.v; T.surfaces.push({ kind: 'vtail', role: 'vtail', vertical: true, L: v.h, cr: v.cr, ct: v.ct, y0: v.y || 0, half: 0, dih: 0, nodes: [0, 0.25, 0.5, 0.75, 0.9, 1].map((t) => { const c = v.cr + (v.ct - v.cr) * t, x = v.x + v.sw * t, z = v.z + v.h * t; return { t, c, le: [x, v.y || 0, z], te: [x + c, v.y || 0, z] }; }) }); }
  if (p.body) {                                                       // [x/L, semiancho, techo, panza] en mm
    const b = p.body, n = st === 'cajas' ? 4 : 28, R = b.rows.map(([u, a, zt, zb]) => Array.from({ length: n }, (_, k) => { const f = 2 * Math.PI * (k + 0.5) / n, zc = (zt + zb) / 2, c = Math.cos(f), s = Math.sin(f), q = st === 'cajas' ? Math.SQRT2 : 1; return [b.x + u * b.L, a * c * q, zc + (zt - zb) / 2 * s * q]; })); S.rings(R);
    T.body = { L: b.L, x: b.x, W: 2 * Math.max(...b.rows.map((r) => r[1])), H: Math.max(...b.rows.map((r) => r[2])) - Math.min(...b.rows.map((r) => r[3])), prof: b.rows.map((r) => [b.x + r[0] * b.L, r[1], r[2], r[3]]) };
  }
  if (p.nac) for (const y of [p.nac.y, -p.nac.y]) { S.ball([p.nac.x + p.nac.L / 2, y, p.nac.z], [p.nac.L / 2, p.nac.d / 2, p.nac.d / 2], 14); T.engines.props.push({ x: p.nac.x, y, z: p.nac.z, d: 0, kind: 'prop' }); }
  if (p.gear) { const g = p.gear; for (const s of [1, -1]) { S.tube([g.x, s * 15, g.z0], [g.x - 10, s * g.y, g.z], 3); S.tube([g.x - 10, s * (g.y - 7), g.z], [g.x - 10, s * (g.y + 7), g.z], g.r, 24); } S.tube([g.x2, -4, g.z2], [g.x2, 4, g.z2], g.r * 0.5, 16); }
  if (p.prop) { const q = p.prop, n = q.n || 2; for (let k = 0; k < n; k++) { const a = 0.4 + 2 * Math.PI * k / n, u = [0, Math.cos(a), Math.sin(a)], v = [0.35, -Math.sin(a) * 0.94, Math.cos(a) * 0.94]; const P = (r, w) => [q.x + v[0] * w, u[1] * r + v[1] * w, q.z + u[2] * r + v[2] * w]; S.quad(P(6, -8), P(6, 8), P(q.d / 2, 4), P(q.d / 2, -4)); } S.ball([q.x, 0, q.z], [22, 16, 16], 8); }
  if (p.pilot) S.ball(p.pilot, [14, 12, 16], 8);
  if (p.antenna) S.tube(p.antenna, [p.antenna[0] + 6, 0, p.antenna[2] + 45], 0.8, 5);
  return { id: 'ajeno/' + p.id, pos: S.pos, truth: T };
}
const oval = (L, W, H, z = 0) => ({ x: 0, L, rows: [[0, 0.24 * W, z + 0.24 * H, z - 0.24 * H], [0.04, 0.38 * W, z + 0.36 * H, z - 0.38 * H], [0.15, 0.48 * W, z + 0.45 * H, z - 0.49 * H], [0.3, 0.5 * W, z + 0.5 * H, z - 0.5 * H], [0.45, 0.47 * W, z + 0.5 * H, z - 0.44 * H], [0.7, 0.27 * W, z + 0.32 * H, z - 0.2 * H], [0.9, 0.12 * W, z + 0.2 * H, z - 0.02 * H], [1, 0.05 * W, z + 0.16 * H, z + 0.06 * H]] });
export const FOREIGN = [
  { id: 'caza', wing: { b: 1050, cr: 215, ct: 118, sw: 40, dih: 5, x: 215, z: -28 }, h: { b: 380, cr: 118, ct: 74, sw: 26, x: 690, z: 22 }, v: { h: 128, cr: 132, ct: 66, sw: 58, x: 678, z: 30 }, body: oval(830, 96, 118), gear: { x: 235, y: 130, z0: -50, z: -135, r: 28, x2: 790, z2: -8 }, prop: { x: -14, z: 0, d: 250, n: 3 }, pilot: [330, 0, 66], antenna: [470, 0, 55] },
  { id: 'avioneta', wing: { b: 1400, cr: 205, ct: 170, sw: 8, dih: 1.5, x: 225, z: 62 }, h: { b: 460, cr: 130, ct: 90, sw: 28, x: 800, z: 26 }, v: { h: 150, cr: 150, ct: 72, sw: 80, x: 790, z: 26 }, body: oval(950, 120, 138), gear: { x: 260, y: 150, z0: -60, z: -150, r: 32, x2: 70, z2: -150 }, prop: { x: -14, z: 0, d: 280 } },
  { id: 'cajas', style: 'cajas', wing: { b: 900, cr: 190, ct: 150, sw: 12, dih: 3, x: 180, z: 30 }, h: { b: 320, cr: 95, ct: 80, sw: 10, x: 600, z: 8 }, v: { h: 110, cr: 100, ct: 60, sw: 35, x: 595, z: 14 }, body: oval(700, 70, 84) },
  { id: 'hojas', style: 'hojas', wing: { b: 1000, cr: 210, ct: 130, sw: 45, dih: 4, x: 190, z: 0 }, h: { b: 350, cr: 100, ct: 65, sw: 25, x: 640, z: 12 }, v: { h: 120, cr: 110, ct: 55, sw: 50, x: 630, z: 20 }, body: oval(760, 74, 88) },
  { id: 'bimotor', wing: { b: 1500, cr: 235, ct: 110, sw: 35, dih: 4, x: 330, z: -18 }, h: { b: 520, cr: 140, ct: 80, sw: 35, x: 960, z: 20 }, v: { h: 165, cr: 165, ct: 80, sw: 75, x: 945, z: 35 }, body: oval(1130, 110, 125), nac: { y: 235, x: 235, L: 230, d: 62, z: -12 } },
  { id: 'reactor', tc: 0.07, wing: { b: 800, cr: 330, ct: 95, sw: 265, dih: 0, x: 330, z: -6 }, h: { b: 400, cr: 150, ct: 60, sw: 105, x: 830, z: 0 }, v: { h: 150, cr: 170, ct: 65, sw: 125, x: 800, z: 38 }, body: { x: 0, L: 1000, rows: [[0, 3, 2, -2], [0.08, 18, 18, -18], [0.25, 38, 44, -38], [0.4, 56, 56, -46], [0.7, 58, 46, -46], [0.9, 44, 40, -40], [1, 34, 34, -34]] } },
  { id: 'canard', layout: 'canard', tail: 'none', wing: { b: 1000, cr: 240, ct: 110, sw: 150, dih: 0, x: 420, z: 0 }, wing2: { role: 'canard', b: 380, cr: 90, ct: 70, sw: 12, x: 70, z: 10 }, v: { h: 130, cr: 130, ct: 60, sw: 70, x: 560, z: 0, y: 380 }, body: oval(720, 80, 90) },
  { id: 'biplano', layout: 'biplane', wing: { b: 950, cr: 160, ct: 150, sw: 4, dih: 2, x: 210, z: -40 }, wing2: { role: 'upper', b: 1000, cr: 165, ct: 155, sw: 4, x: 165, z: 130 }, h: { b: 350, cr: 105, ct: 80, sw: 20, x: 640, z: 12 }, v: { h: 120, cr: 115, ct: 65, sw: 45, x: 635, z: 16 }, body: oval(770, 86, 104), gear: { x: 215, y: 110, z0: -50, z: -130, r: 30, x2: 740, z2: -10 } },
];
// cosas que no son un avión entero: no debe inventarse uno
export function junk(kind) {
  const S = new Soup();
  if (kind === 'bola') S.ball([0, 0, 0], [50, 50, 50], 20);
  if (kind === 'cubo') S.rings([0, 40].map((z) => [[0, 0, z], [40, 0, z], [40, 40, z], [0, 40, z]]));
  if (kind === 'trozo_ala') { const F = foil(24, 0.12); S.rings([0, 180].map((z) => F.map(([u, v]) => [u * 190, v * 190, z]))); }        // un trozo de ala de pie, como se imprime
  if (kind === 'cama') { const F = foil(24, 0.12); for (const [ox, oy, h, c] of [[0, 0, 180, 190], [0, 60, 180, 170], [210, 0, 120, 100], [210, 40, 120, 100]]) S.rings([0, h].map((z) => F.map(([u, v]) => [ox + u * c, oy + v * c, z]))); S.rings([0, 200].map((z) => Array.from({ length: 24 }, (_, k) => [60 + 40 * Math.cos(k * Math.PI / 12), 150 + 45 * Math.sin(k * Math.PI / 12), z]))); }
  if (kind === 'coche') { S.rings([[0, 60], [200, 60]].map(([x, h]) => [[x, -50, 0], [x, 50, 0], [x, 50, h], [x, -50, h]])); for (const x of [40, 160]) for (const y of [-55, 55]) S.tube([x, y - 8, 0], [x, y + 8, 0], 22, 20); }
  return { id: 'otro/' + kind, pos: S.pos, truth: null };
}
export const JUNK = ['bola', 'cubo', 'trozo_ala', 'cama', 'coche'];

// ---------------------------------------------------------------- estropear: giro, unidades, normales, agujeros, orden, basura
export const ROTS = (() => { const out = [], P = [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]]; for (const p of P) for (let s = 0; s < 8; s++) { const m = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]; p.forEach((c, r) => { m[r][c] = s >> r & 1 ? -1 : 1; }); const det = m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]); if (det > 0) out.push(m); } return out; })();
export const rotY = (a) => { const c = Math.cos(a), s = Math.sin(a); return [[c, 0, s], [0, 1, 0], [-s, 0, c]]; };
export const mul = (A, B) => A.map((r) => B[0].map((_, j) => r.reduce((s, v, k) => s + v * B[k][j], 0)));
export function spoil(pos, { rot = null, scale = 1, shift = [0, 0, 0], flip = 0, drop = 0, shuffle = false, trash = 0, seed = 1 } = {}) {
  const r = rng(seed), n = pos.length / 9, idx = []; for (let t = 0; t < n; t++) if (!(drop && r() < drop)) idx.push(t);
  if (shuffle) for (let i = idx.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [idx[i], idx[j]] = [idx[j], idx[i]]; }
  const R = rot || [[1, 0, 0], [0, 1, 0], [0, 0, 1]], extra = Math.round(trash * n), out = new Float32Array((idx.length + extra) * 9); let k = 0;
  for (const t of idx) { const f = flip && r() < flip; for (let v = 0; v < 3; v++) { const q = 9 * t + 3 * (f ? 2 - v : v), p = [pos[q], pos[q + 1], pos[q + 2]]; for (let j = 0; j < 3; j++) out[k++] = (R[j][0] * p[0] + R[j][1] * p[1] + R[j][2] * p[2] + shift[j]) * scale; } }
  for (let e = 0; e < extra; e++) { const t = idx[Math.floor(r() * idx.length)] * 9; for (let v = 0; v < 3; v++) for (let j = 0; j < 3; j++) out[k++] = out[(Math.floor(r() * idx.length)) * 9 + j] * 0 + (R[j][0] * pos[t] + R[j][1] * pos[t + 1] + R[j][2] * pos[t + 2] + shift[j]) * scale; }      // triángulos degenerados
  return out;
}
