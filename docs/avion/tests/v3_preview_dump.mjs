// Vista previa de la página en números, para test_v3_types.py:  node v3_preview_dump.mjs diseños.json salida.json
//   entrada {clave: diseño} → salida {clave: {pieces: [{id, group, bbox, mass_g, fits, print_dims, splits}], stats, checks, ms}}
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..');
const TMP = mkdtempSync(path.join(process.env.TMP_V3 || tmpdir(), 'v3dump-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(ROOT, 'app/static/plane'), TMP, { recursive: true }); writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const load = (f) => { const [file, q] = f.split('?'); return import(pathToFileURL(path.join(TMP, file)).href + '?' + q); };
const g = await load('geom.js?v=3'), A = await load('airfoil.js?v=2'), S3 = await load('sizing3.js?v=1');
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P; }
const cache = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (!cache.has(id)) { const code = A.nacaCode(id, false); cache.set(id, A.resample(code ? A.naca4(code) : parseDat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return cache.get(id); };
const out = {};
for (const [k, d0] of Object.entries(JSON.parse(readFileSync(process.argv[2], 'utf8')))) {
  const d = g.fillDefaults(d0), t = performance.now(), P = g.buildPreview(d, getAf).pieces, ms = performance.now() - t;
  out[k] = { ms, stats: g.stats(d), checks: g.checks(d, getAf, P), v3: g.isV3(d),
    pieces: P.map((p) => ({ id: p.id, name: p.name, group: p.group, bbox: [p.box.min, p.box.max], mass_g: p.mass_g, fits: p.fits, print_dims: p.print_dims, splits: S3.serverSplits(d, p, { getAf }) })) };
}
writeFileSync(process.argv[3], JSON.stringify(out));
