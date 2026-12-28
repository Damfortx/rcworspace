// Taller de aviones v3 — genera docs/avion/tests/designs/<tipo>.json (envergadura mínima, normal y máxima, con cortes automáticos) y comprueba que
// todos salgan «en verde»: CG alcanzable sin lastre, Vh y Vv en su rango, hélice libre, peso estimado ≤ objetivo, piezas que caben y ningún aviso.
// Uso: node docs/avion/tests/gen_v3_types.mjs [--check] [tipo,tipo…]      (--check: sólo comprueba, no escribe)
//   Cada archivo: {type, name, spans:{min,def,max}, designs:{min:{…}, def:{…}, max:{…}}}  → el cuerpo de POST /api/plane/build es designs.def
// Con --v2 COPIA (carpeta app/static/plane de la copia de antes de v3) comprueba además que los 8 tipos de v2 dan exactamente lo mismo.
import { cpSync, mkdtempSync, mkdirSync, writeFileSync, rmSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..'), args = process.argv.slice(2), CHECK = args.includes('--check');
const iv = args.indexOf('--v2'), V2 = iv >= 0 ? args[iv + 1] : null, only = args.filter((a, i) => !a.startsWith('--') && !(iv >= 0 && i === iv + 1)).flatMap((a) => a.split(','));
const base = process.env.TMP_V3 || tmpdir(); mkdirSync(base, { recursive: true });
const TMP = mkdtempSync(path.join(base, 'v3types-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
async function load(src, name, mods) {
  const dst = path.join(TMP, name); mkdirSync(dst); cpSync(src, dst, { recursive: true }); writeFileSync(path.join(dst, 'package.json'), '{"type":"module"}');
  const out = {}; for (const [k, f] of Object.entries(mods)) { const [file, q] = f.split('?'); out[k] = await import(pathToFileURL(path.join(dst, file)).href + (q ? '?' + q : '')); } return out;
}
const N = await load(path.join(ROOT, 'app/static/plane'), 'new', { g: 'geom.js?v=3', a: 'airfoil.js?v=2', b: 'bodygeo.js?v=1', S: 'sizing.js?v=3', S3: 'sizing3.js?v=1', L: 'balanceLab.js?v=2' }), { g, S: SZ, S3 } = N;
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P; }
const store = (A) => { const c = new Map(); return (id) => { id = id || 'naca:0012'; if (!c.has(id)) { const code = A.nacaCode(id, false); c.set(id, A.resample(code ? A.naca4(code) : parseDat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return c.get(id); }; };
const getAf = store(N.a), ctx = { getAf }, f = (v, n = 0) => (v == null ? '—' : (+v).toFixed(n));

let bad = 0, n = 0, tMax = 0, tSum = 0; const DST = path.join(HERE, 'designs'); if (!CHECK) mkdirSync(DST, { recursive: true });
for (const T of SZ.TYPES) {
  if (only.length && !only.includes(T.id)) continue;
  const out = { type: T.id, name: T.name, spans: T.span, designs: {} };
  for (const q of ['min', 'def', 'max']) {
    n++; const t0 = performance.now(), d = g.fillDefaults(SZ.makeDesign(T.id, T.span[q], {}, ctx)), dt = performance.now() - t0; tMax = Math.max(tMax, dt); tSum += dt;
    out.designs[q] = d;
    const st = g.stats(d), P = g.buildPreview(d, getAf).pieces, mass = P.reduce((a, p) => a + p.mass_g, 0), no = [], fw = g.isFW(d), v3 = !!T.v3;
    const nofit = P.filter((p) => !p.fits && !S3.serverSplits(d, p, ctx)); if (nofit.length) no.push('no caben: ' + nofit.map((p) => p.id).join(' '));
    const chk = g.checks(d, getAf, []).filter((c) => c.lvl === 'warn'); if (v3 && chk.length) no.push('avisos: ' + chk.map((c) => c.msg).join(' | '));
    const E = v3 ? S3.electronics3(T, +d.mass.target_g, +d.wing.span, d) : SZ.electronics(T, +d.mass.target_g, +d.wing.span);
    if (v3) {
      const B = S3.balance3(d, T, ctx); if (!B.ok || B.ballast > 0 || B.aft > 0) no.push(`equilibrio: lastre ${f(B.ballast)}/${f(B.aft)} g`);
      const lab = N.L.solve(N.L.loadingModel(d, P, B)); if (!(lab.cg >= st.cg_min - 0.5 && lab.cg <= st.cg_max + 0.5) || Math.abs(lab.cg - B.cgGot) > 0.5) no.push(`«Equilibrio» no coincide: CG ${f(lab.cg)} (${f(st.cg_min)}–${f(st.cg_max)})`);
      if (st.Vh != null && Math.abs(st.Vh / T.Vh - 1) > 0.12) no.push(`Vh ${f(st.Vh, 2)}`); if (st.Vv == null || st.Vv < 0.018 || st.Vv > 0.055) no.push(`Vv ${f(st.Vv, 3)}`);
      if (st.vc != null && (st.vc < 0.2 || st.vc > 0.6)) no.push(`canard ${f(st.vc, 2)}`); if (st.prop_clearance != null && st.prop_clearance < 20) no.push(`hélice a ${f(st.prop_clearance)} mm`);
      if (!(st.static_margin >= st.sm_range[0] - 0.005 && st.static_margin <= st.sm_range[1] + 0.06)) no.push(`margen ${f(100 * st.static_margin)} %`);
      const again = SZ.computeAuto(d, ctx).vals, diff = Object.entries(again).filter(([p, v]) => !SZ.same(g.getPath(d, p), v)); if (diff.length) no.push('no es estable al recalcular: ' + diff.slice(0, 3).map((x) => x[0]).join(' '));
      if (mass + E.total > +d.mass.target_g + 1) no.push(`peso ${f(mass + E.total)} > ${d.mass.target_g} g`);
    }
    if (no.length) bad++;
    console.log(`${no.length ? '✗' : '✓'} ${T.id.padEnd(13)} ${String(T.span[q]).padStart(4)} mm · ${f(d.mass.target_g).padStart(4)} g · ${f(st.loading).padStart(3)} g/dm² · CG ${f(st.cg_x)} · Vh ${f(st.Vh, 2)} · Vv ${f(st.Vv, 3)} · hélice ${f(st.prop_clearance)} · ${P.length} piezas${fw ? ' (ala volante)' : ''}${no.length ? '\n    ' + no.join('\n    ') : ''}`);
  }
  if (!CHECK) writeFileSync(path.join(DST, T.id + '.json'), JSON.stringify(out, null, 1) + '\n');
}
console.log(`\n${n - bad}/${n} en verde · ${f(tSum / n)} ms de media por avión (máx ${f(tMax)})${CHECK ? '' : ` · escritos en ${path.relative(ROOT, DST)}/`}`);
if (V2 && existsSync(V2)) {
  const O = await load(V2, 'old', { S: 'sizing.js?v=3', a: 'airfoil.js?v=2' }); let k = 0, e = 0;
  for (const T of SZ.TYPES.filter((t) => !t.v3)) for (const b of [500, 650, 900, 1000, 1234, 1500, 2100, 2500]) for (const o of [{}, { mass: 900 }, { bed: [256, 256, 256] }]) {
    const A = O.S.makeDesign(T.id, b, o, ctx), B = SZ.makeDesign(T.id, b, o, ctx); A.name = B.name = ''; delete B.print.fit; k++;      // (print.fit: encajes repasados, sólo en los aviones nuevos)
    if (JSON.stringify(A) !== JSON.stringify(B) || JSON.stringify(O.S.computeAuto(A, ctx).vals) !== JSON.stringify(SZ.computeAuto(B, ctx).vals) || JSON.stringify(O.S.explain(A, ctx).rows) !== JSON.stringify(SZ.explain(B, ctx).rows)) { e++; console.log('✗ v2 distinto:', T.id, b); }
  }
  console.log(`tipos de v2 contra la copia: ${k - e}/${k} idénticos`); bad += e;
}
process.exitCode = bad ? 1 : 0;
