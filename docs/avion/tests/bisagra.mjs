// Bisagras de los mandos en la página, en números, para test_bisagra.py:  node bisagra.mjs diseños.json salida.json
//   entrada {clave: diseño} → salida {clave: {ctrls: {superficie: [{type, kind, d, len, way, R0, R1, xl0, xl1, ears, note}]}, mass: {pieza: g}, rods: [[g, X]], buy}}
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..');
const TMP = mkdtempSync(path.join(process.env.TMP_V3 || tmpdir(), 'v3dump-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(ROOT, 'app/static/plane'), TMP, { recursive: true }); writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const load = (f) => { const [file, q] = f.split('?'); return import(pathToFileURL(path.join(TMP, file)).href + '?' + q); };
const g = await load('geom.js?v=3'), A = await load('airfoil.js?v=2');
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P; }
const cache = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (!cache.has(id)) { const code = A.nacaCode(id, false); cache.set(id, A.resample(code ? A.naca4(code) : parseDat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return cache.get(id); };
const M = await load('mandos.js?v=1');
const out = {};
for (const [k, d0] of Object.entries(JSON.parse(readFileSync(process.argv[2], 'utf8')))) {
  const d = g.fillDefaults(d0), ctrls = {}; let mass = {};
  for (const s of g.surfKinds(d)) {
    const S = g.surf(d, s);
    ctrls[s] = g.ctrlList(d, s, getAf).filter((c) => c.te).map((c) => ({ type: c.type, kind: c.pin ? 'pin' : c.ca ? 'ca' : 'tape', d: c.pin ? c.pin.d : 0, len: c.pin ? Math.hypot(...c.pin.A.map((v, i) => c.pin.B[i] - v)) : 0,
      way: c.pin ? c.pin.way : '', n: c.pin ? c.pin.ears.length : c.ca ? c.ca.s.length : 0, R0: c.rnd ? c.rnd.R(c.sa / S.L) : 0, R1: c.rnd ? c.rnd.R(Math.min(c.sb, S.L) / S.L) : 0, xl0: c.rnd ? c.rnd.xl(c.sa / S.L) : 0, xl1: c.rnd ? c.rnd.xl(Math.min(c.sb, S.L) / S.L) : 0, note: c.hinge_note || '' }));
  }
  if (!process.argv.includes('--rapido')) for (const p of g.buildPreview(d, getAf).pieces) mass[p.id] = p.mass_g;
  out[k] = { ctrls, mass, rods: M.rodItems(d, getAf), buy: M.hingeBuy(d, (q, s) => g.ctrlList(q, s, getAf)) };
}
writeFileSync(process.argv[3], JSON.stringify(out));
