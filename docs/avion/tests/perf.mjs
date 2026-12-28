import { naca4, resample, nacaCode } from './mod/airfoil.js';
import { fromTemplate, buildPreview, autoCuts, stats, checks } from './mod/geom.js';
const cache = new Map();
const getAf = (id) => { if (!cache.has(id)) cache.set(id, resample(naca4(nacaCode(id, true) || '2412'))); return cache.get(id); };
for (const t of ['trainer', 'glider', 'sport']) {
  const d = fromTemplate(t);
  buildPreview(d, getAf);
  let t0 = performance.now(); let nv = 0;
  for (let k = 0; k < 20; k++) { const r = buildPreview(d, getAf); nv = r.pieces.reduce((a, p) => a + p.mesh.v.length / 3, 0); }
  const tb = (performance.now() - t0) / 20;
  t0 = performance.now(); for (let k = 0; k < 20; k++) checks(d, getAf, []); const tc = (performance.now() - t0) / 20;
  t0 = performance.now(); autoCuts(d, getAf); const ta = performance.now() - t0;
  console.log(`${t}: buildPreview ${tb.toFixed(1)} ms (${nv} vértices), checks ${tc.toFixed(2)} ms, autoCuts ${ta.toFixed(0)} ms`);
}
