// Los huecos de servo que dibuja la página, en números, para test_servo_hueco.py:  node servo_hueco.mjs diseños.json salida.json
//   entrada {clave: diseño} → salida {tipos: {tamaño: medidas}, huecos: {clave: {"superficie/mando": lo de servoReport}}}
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..');
const TMP = mkdtempSync(path.join(process.env.TMP_V3 || tmpdir(), 'servo-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(ROOT, 'app/static/plane'), TMP, { recursive: true, filter: (f) => !/\/(home(\/|$)|data\/(?!(fuselages|parts|types|equipo|servos)\.json))/.test(f.slice(ROOT.length)) });      // (con el catálogo: sin él los cuerpos salen de la forma de siempre y los mandos de la cola, de otro largo)
writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const load = (f) => { const [file, q] = f.split('?'); return import(pathToFileURL(path.join(TMP, file)).href + '?' + q); };
const g = await load('geom.js?v=3'), A = await load('airfoil.js?v=2'), P = await load('surfprev.js?v=2'), C = await load('controls.js?v=1');
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P; }
const cache = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (!cache.has(id)) { const code = A.nacaCode(id, false); cache.set(id, A.resample(code ? A.naca4(code) : parseDat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return cache.get(id); };
const huecos = {}, tipos = Object.fromEntries(Object.keys(JSON.parse(readFileSync(path.join(ROOT, 'app/static/plane/data/servos.json'), 'utf8')).types).map((k) => [k, C.servoT(k)]));
for (const [k, d0] of Object.entries(JSON.parse(readFileSync(process.argv[2], 'utf8')))) {
  const d = g.fillDefaults(d0), o = huecos[k] = {};
  for (const s of g.surfKinds(d)) { const S = g.surf(d, s); for (const q of P.servoReport(d, getAf, s)) o[`${s}/${q.id}`] = { ...q, ctrl: undefined, sa: q.ctrl.sa, sb: q.ctrl.sb, L: S.L, mesh: P.servoFeatures(d, s, getAf, 0, S.L, false).filter((f) => f.kind === 'servo').map((f) => f.mesh.v.length) }; }
}
writeFileSync(process.argv[3], JSON.stringify({ tipos, huecos }));
