// Cuenta el equilibrio con los módulos de la página, sin navegador: node equilibrio.mjs [tipo,tipo…] < {"foam": {"tipo|tamaño": [{k, m, x}…]}} → JSON (lo usa test_equilibrio.py)
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..'), SRC = path.join(ROOT, 'app/static/plane');
const TMP = mkdtempSync(path.join(process.env.TMPDIR || tmpdir(), 'equil-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
for (const f of readdirSync(SRC)) if (f.endsWith('.js')) cpSync(path.join(SRC, f), path.join(TMP, f));
cpSync(path.join(SRC, 'data'), path.join(TMP, 'data'), { recursive: true, filter: (f) => !f.endsWith('i18n') });
writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const vers = {}; for (const f of ['plane.js', 'sizing.js', 'geom.js', 'gallery.js', 'equilibrio.js']) for (const m of readFileSync(path.join(SRC, f), 'utf8').matchAll(/'\.\/(\w+)\.js\?v=(\d+)'/g)) vers[m[1]] ??= m[2];
const mod = (k) => import(pathToFileURL(path.join(TMP, k + '.js')).href + (vers[k] ? '?v=' + vers[k] : ''));
const A = await mod('airfoil'), g = await mod('geom'), SZ = await mod('sizing'), EQ = await mod('equilibrio'), L = await mod('balanceLab');
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P; }
const C = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (!C.has(id)) { const c = A.nacaCode(id, false); C.set(id, A.resample(c ? A.naca4(c) : parseDat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return C.get(id); };
const IN = JSON.parse(readFileSync(0, 'utf8') || '{}'), only = (process.argv[2] || '').split(',').filter(Boolean), out = [];
const brief = (B) => B.wait ? null : { ok: B.ok, x: B.xBest, bmin: B.bmin, bmax: B.bmax, cabe: B.cabe, ballast: B.ballast, aft: B.aft, cg: B.cg, cg_got: B.cgGot, mass_g: B.M, batt: B.E.batt.g, otra: B.otra ? B.otra.mAh : null, text: EQ.decir(B).text };
for (const T of SZ.TYPES) {
  if (only.length && !only.includes(T.id)) continue;
  for (const q of ['min', 'def', 'max']) {
    const d = g.fillDefaults(SZ.makeDesign(T.id, T.span[q], {}, { getAf })), fw = g.isFW(d), P = g.buildPreview(d, getAf).pieces, st = g.stats(d);
    const est = EQ.equilibrio(d, { getAf, T, pieces: P }), items = fw ? est.parts.filter((p) => p[2] === 'pieza') : EQ.estimadas(d, { getAf }).map((p) => [p.m, p.x, p.k]);
    const lab = (B) => { const r = L.solve(L.loadingModel(d, P, B, null)); return { cg: r.cg, min: st.cg_min, max: st.cg_max }; };
    const real = EQ.equilibrio(d, { getAf, T, real: true, pieces: items.map(([m, x]) => ({ mass_g: m, centroid: [x], group: 'x' })) }), o = { type: T.id, size: q, design: d, items, est: brief(est), print: brief(real), lab: lab(est), tol: { cg: st.cg_x, min: st.cg_min, max: st.cg_max } };
    const F = (IN.foam || {})[`${T.id}|${q}`]; if (F) { const B = EQ.equilibrio(d, { getAf, T, method: 'foamboard', items: F.items, wall: F.wall }); o.foam = brief(B); o.foam_lab = lab(B); }
    out.push(o);
  }
}
process.stdout.write(JSON.stringify(out));
