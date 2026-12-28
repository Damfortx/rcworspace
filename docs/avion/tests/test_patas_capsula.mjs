// La mitad de página de test_patas_capsula.py: node test_patas_capsula.mjs diseños.json salida.json
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync } from 'node:fs'; import path from 'node:path'; import { tmpdir } from 'node:os'; import { fileURLToPath, pathToFileURL } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..'), TMP = mkdtempSync(path.join(process.env.TMPDIR || tmpdir(), 'patas-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(ROOT, 'app/static/plane'), TMP, { recursive: true }); writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const load = (f) => { const [file, q] = f.split('?'); return import(pathToFileURL(path.join(TMP, file)).href + '?' + q); };
const g = await load('geom.js?v=3'), A = await load('airfoil.js?v=2'), S3 = await load('sizing3.js?v=1'), B = await load('bodygeo.js?v=1'), P = await load('pod.js?v=1');
const parse = (t) => { const o = []; for (const l of t.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) o.push([m[0], m[1]]); } if (o.length && (o[0][0] > 1.5 || o[0][1] > 1.5)) o.shift(); return o; };
const cache = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (!cache.has(id)) { const code = A.nacaCode(id, false); cache.set(id, A.resample(code ? A.naca4(code) : parse(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return cache.get(id); };
const out = {}; for (const [k, d0] of Object.entries(JSON.parse(readFileSync(process.argv[2], 'utf8')))) {
  const d = g.fillDefaults(d0); B.useAf(getAf); const r = out[k] = {}, pv = g.buildPreview(d, getAf).pieces; r.pieces = pv.filter((p) => ['gear', 'wheel', 'pod'].includes(p.group)).map((p) => p.id);
  if (d.type === 'flying_wing') { r.k = [0, .05, .13, .22, .3, .36, .5, .7, .9, 1].map((u) => [P.podK(u, d.pod), P.podKh(u, d.pod)]); r.room = P.podBatRoom(d); r.auto = P.podAutoCuts(JSON.parse(JSON.stringify(d))); }
  else r.G = B.gearLayout(d, getAf); r.checks = g.checks(d, getAf, pv).map((c) => c.msg); r.extras = B.bodyExtras(d, getAf).filter((e) => ['wire', 'axle'].includes(e.kind)).map((e) => e.name); r.note = d.gear ? B.gearLegNote(d, getAf) : '';
}
writeFileSync(process.argv[3], JSON.stringify(out));
