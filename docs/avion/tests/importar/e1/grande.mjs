// Modelos grandes de verdad: piezas reales partidas hasta pasar de 2 millones de triángulos. Tiempos por paso, y cuánto cambia la medida al simplificar. node grande.mjs [avión…]
import * as Gn from '../gen.mjs'; import { real } from '../reales.mjs'; import { stlBin, obj } from './hacer.mjs'; const S = await import('../../../../../app/static/plane/importmesh_worker.js');
const split = (P) => { const Q = new Float32Array(P.length * 4); let o = 0; for (let q = 0; q < P.length; q += 9) { const m = [0, 3, 6].map((i, k) => [0, 1, 2].map((j) => (P[q + i + j] + P[q + [3, 6, 0][k] + j]) / 2)), v = [0, 3, 6].map((i) => P.subarray(q + i, q + i + 3)); for (const t of [[v[0], m[0], m[2]], [m[0], v[1], m[1]], [m[2], m[1], v[2]], [m[0], m[1], m[2]]]) for (const c of t) { Q.set(c, o); o += 3; } } return Q; };
const PC = { files: 40, mb: 1e4, tris: 4e6, measure: 8e5, view: 1.5e5, open: 600 }, SM = { files: 10, mb: 1e4, tris: 4e6, measure: 3e5, view: 6e4, open: 200 };
const L = (M) => { const w = M.wings[0], h = M.wings.find((q) => q.role === 'htail'), s = 1 / M.k; return { env: w.span * s, raiz: w.cr * s, punta: w.ct * s, alto: w.z * s, cola: h ? h.span * s : 0, cuerpo: M.body ? M.body.L * s : 0, ancho: M.body ? M.body.W * s : 0, disp: `${M.layout}/${M.tail}/${M.engine}` }; };
for (const id of process.argv.slice(2).length ? process.argv.slice(2) : ['warbird', 'sport', 'jet_edf']) {
  let m = (await real(id)).pos, ref = null; const raw = S.gauge({ pos: m, lo: [0, 1, 2].map((j) => m.reduce((a, v, i) => (i % 3 === j ? Math.min(a, v) : a), 1e9)), hi: [0, 1, 2].map((j) => m.reduce((a, v, i) => (i % 3 === j ? Math.max(a, v) : a), -1e9)) }); ref = L(raw);
  while (m.length / 9 < 1e6) m = split(m); if (m.length / 9 > 4e6) m = m.slice(0, 9 * 4e6);
  for (const [n, caps] of [['PC', PC], ['móvil', SM]]) {
    const f = new Blob([stlBin(m)]); Object.defineProperty(f, 'name', { value: 'x.stl' }); const t0 = performance.now(), at = {}; const r = await S.read([f], caps, (s) => { at[s] = at[s] || performance.now(); }), t1 = performance.now(), M = S.gauge(r.mesh), t2 = performance.now(), g = M.ok ? L(M) : { disp: 'NO ' + M.why }, d = Object.keys(ref).filter((k) => k !== 'disp').map((k) => `${k} ${(g[k] - ref[k]).toFixed(1)}`).join(' ');
    console.log(id, n, 'tri', m.length / 9, '→', r.mesh.pos.length / 9, '→', r.view.length / 9, `leer ${(at.thin - t0).toFixed(0)} reducir ${(t1 - at.thin).toFixed(0)} medir ${(t2 - t1).toFixed(0)} ms`, g.disp === ref.disp ? 'igual' : `${ref.disp} → ${g.disp}`, 'dif. mm:', d, 'pico', Math.round(process.resourceUsage().maxRSS / 1024), 'MB');
  }
}
void Gn; void obj;
