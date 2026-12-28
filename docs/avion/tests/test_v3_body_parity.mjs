// Compara bodygeo.js (página) con aircraft_body.py (servidor): perfil del fuselaje, motores, góndolas, tren, turbina, tubos y montantes. Tolerancia 0,05 mm.
//   .venv/bin/python docs/avion/tests/test_v3_body_parity.py > ref.json ; node docs/avion/tests/test_v3_body_parity.mjs ref.json
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync } from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..'), TMP = mkdtempSync(path.join(process.env.TMP_V3 || os.tmpdir(), 'v3body-'));
process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(ROOT, 'app/static/plane'), TMP, { recursive: true }); writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const imp = (f) => import(pathToFileURL(path.join(TMP, f.split('?')[0])).href + '?' + f.split('?')[1]);
const g = await imp('geom.js?v=3'), a = await imp('airfoil.js?v=2'), b = await imp('bodygeo.js?v=1');
const cache = {}, getAf = (id) => (cache[id] ??= a.resample(a.naca4(a.nacaCode(id, true) || '2412')));
const REF = JSON.parse(readFileSync(process.argv[2], 'utf8')); let n = 0, bad = 0, worst = 0; const out = [];
const eq = (w, x, y, tol = 0.05) => { n++; const e = Math.abs(x - y); if (!(e <= tol)) { bad++; out.push(`${w}: página ${(+x).toFixed(3)} · servidor ${(+y).toFixed(3)}`); } else worst = Math.max(worst, e); };
b.useAf(getAf);
for (const [k, r] of Object.entries(REF)) {
  const d = g.fillDefaults(JSON.parse(JSON.stringify(r.design)));
  try {
    const F = b.fusOf(d); r.X.forEach((X, i) => F.prof(X).forEach((v, j) => eq(`${k} prof(${X})[${j}]`, v, r.prof[i][j])));
    const P = b.propellers(d, getAf).filter((p) => p.kind === 'prop' && p.y >= 0), Q = r.motors.filter((m) => m.kind === 'prop');
    eq(`${k} nº hélices`, P.length, Q.length, 0); Q.forEach((m, i) => P[i] && (eq(`${k} hélice x`, P[i].x, m.prop_x), eq(`${k} hélice y`, P[i].y, m.y), eq(`${k} hélice z`, P[i].z, m.z)));
    const G = b.gearLayout(d, getAf), S = r.gear;
    if (S) { eq(`${k} suelo`, G.zg, S.ground); S.wheels.forEach((w, i) => { const v = G.wheels[i]; for (const q of 'xyzDw') eq(`${k} ${w.id}.${q}`, v[q], w[q]); w.leg.forEach((p, j) => p.forEach((c, m) => eq(`${k} ${w.id} alambre ${j}.${m}`, v.leg[j][m], c))); });
      S.blocks.forEach((w, i) => { for (const q of ['x', 'y', 'z', 'bx', 'by', 'dep']) eq(`${k} ${w.id}.${q}`, G.blocks[i][q], w[q]); });
      if (S.float) { eq(`${k} flotador x`, G.float.X0, S.float.x); eq(`${k} flotador z`, G.float.z, S.float.zm); eq(`${k} flotador y`, G.float.y, S.float.y); }
      if (S.x1 != null) eq(`${k} patín x1`, G.x1, S.x1); }
    if (r.edf) { const E = b.edfData(d); for (const q of ['x', 'z', 'hi', 'wi', 'Xi', 'Xj', 'r_t', 'r_e']) eq(`${k} edf.${q}`, E[q], r.edf[q]); }
    if (r.boom) { const B = b.boomLayout(d, getAf)[0]; for (const q of ['d', 'y', 'z', 'x0', 'x1']) eq(`${k} tubo.${q}`, B[q], r.boom[q]); }
    if (r.feet.length) { const T = b.strutLayout(d, getAf), M = [...T.wing, ...T.cabanes]; r.feet.forEach((f, i) => { f.hi.forEach((p, j) => p.forEach((c, m) => eq(`${k} montante ${i} arriba`, M[i].H[j][m], c))); f.lo.forEach((p, j) => p.forEach((c, m) => eq(`${k} montante ${i} abajo`, M[i].Lo[j][m], c))); }); }
  } catch (e) { bad++; out.push(`${k}: ${e.stack.split('\n').slice(0, 3).join(' | ')}`); }
}
console.log(`${n - bad}/${n} comparaciones bien, mayor diferencia aceptada ${worst.toFixed(4)} mm`); out.slice(0, +(process.argv[3] || 60)).forEach((x) => console.log('  ✗', x)); process.exit(bad ? 1 : 0);
