// Carga los módulos del taller en node (copiados a una carpeta temporal como paquete ES) y los 36 aviones con sus perfiles.
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync, existsSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
export const HERE = path.dirname(fileURLToPath(import.meta.url)), TREE = path.resolve(HERE, '../../../..'), ROOT = path.resolve(HERE, '../../../..');
const TMP = mkdtempSync(path.join(process.env.IMP_TMP || tmpdir(), 'imp-'));
process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(TREE, 'app/static/plane'), TMP, { recursive: true, filter: (s) => !/\/(home|i18n)$/.test(s) });
writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
export const mod = (f) => import(pathToFileURL(path.join(TMP, f.split('?')[0])).href + (f.includes('?') ? '?' + f.split('?')[1] : ''));
export const G = await mod('geom.js?v=3'), B = await mod('bodygeo.js?v=1'), A = await mod('airfoil.js?v=2'), SZ = await mod('sizing.js?v=3'), S3 = await mod('sizing3.js?v=1'), TL = await mod('tailless.js?v=2'), CAT = await mod('catalog.js?v=1');
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) P.shift(); return P; }
const c = new Map();
export const getAf = (id) => { if (!c.has(id)) { const code = A.nacaCode(id, false), f = path.join(ROOT, 'data/airfoils', id + '.dat'); c.set(id, !code && existsSync(f) ? A.resample(parseDat(readFileSync(f, 'latin1'))) : A.resample(A.naca4(A.nacaCode(id, true) || '2412'))); } return c.get(id); };
export const ctx = { getAf };
export const DES = path.join(TREE, 'docs/avion/tests/designs'), IDS = readdirSync(DES).filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5));
const J = new Map();
export const design = (id, size = 'def') => { if (!J.has(id)) J.set(id, JSON.parse(readFileSync(path.join(DES, id + '.json'), 'utf8'))); return G.fillDefaults(J.get(id).designs[size]); };
