// módulos de la página en node (copia temporal). import { load } from './base.mjs'
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os'; import { pathToFileURL } from 'node:url'; import path from 'node:path';
export async function load(ROOT, names) {
  const SRC = path.join(ROOT, 'app/static/plane'), TMP = mkdtempSync(path.join(process.env.TMPDIR || tmpdir(), 'eq3-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
  for (const f of readdirSync(SRC)) if (f.endsWith('.js')) cpSync(path.join(SRC, f), path.join(TMP, f));
  cpSync(path.join(SRC, 'data'), path.join(TMP, 'data'), { recursive: true, filter: (f) => !f.endsWith('i18n') }); writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
  const vers = {}; for (const f of ['plane.js', 'sizing.js', 'geom.js', 'gallery.js', 'equilibrio.js']) for (const m of readFileSync(path.join(SRC, f), 'utf8').matchAll(/'\.\/(\w+)\.js\?v=(\d+)'/g)) vers[m[1]] ??= m[2];
  const mod = (k) => import(pathToFileURL(path.join(TMP, k + '.js')).href + (vers[k] ? '?v=' + vers[k] : ''));
  const A = await mod('airfoil');
  function dat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P; }
  const C = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (!C.has(id)) { const c = A.nacaCode(id, false); C.set(id, A.resample(c ? A.naca4(c) : dat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return C.get(id); };
  const o = { getAf }; for (const n of names) o[n] = await mod(n); return o;
}
