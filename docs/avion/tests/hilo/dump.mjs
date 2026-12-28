// Corta diseños con hilo_geo.js (el de la página) y deja las piezas en una carpeta: STL + JSON. Lo llama test_hilo.py.   node dump.mjs CARPETA tipo.envergadura…
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync, existsSync } from 'node:fs';
import path from 'node:path'; import { tmpdir } from 'node:os'; import { fileURLToPath, pathToFileURL } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../../..'), [OUT, ...QUE] = process.argv.slice(2), TMP = mkdtempSync(path.join(process.env.TMPDIR || tmpdir(), 'hilo-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
cpSync(path.join(ROOT, 'app/static/plane'), TMP, { recursive: true }); writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const imp = (f) => { const [a, q] = f.split('?'); return import(`${pathToFileURL(path.join(TMP, a)).href}?${q}`); }, A = await imp('airfoil.js?v=2'), g = await imp('geom.js?v=3'), H = await imp('hilo_geo.js?v=1');
const lee = (t) => t.split(/\r?\n/).slice(1).map((l) => l.trim().split(/[\s,]+/).map(Number)).filter((m) => m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])).map((m) => [m[0], m[1]]).filter((p, i) => i || !(p[0] > 1.5 || p[1] > 1.5));
const C = new Map(), getAf = (id) => { if (!C.has(id)) { const c = A.nacaCode(id, false), f = path.join(ROOT, 'data/airfoils', `${id}.dat`); if (!c && !existsSync(f)) throw new Error(`falta el perfil ${id}`); C.set(id, A.resample(c ? A.naca4(c) : lee(readFileSync(f, 'latin1')))); } return C.get(id); };
for (const q of QUE) {
  const [t, e] = q.split('.'), own = path.join(OUT, `${t}.json`), raw = existsSync(own) ? JSON.parse(readFileSync(own)) : JSON.parse(readFileSync(path.join(HERE, '../designs', `${t}.json`))).designs[e], t0 = performance.now(); let r;
  try { const R = await H.tramos(g.fillDefaults(raw), getAf); r = { ms: performance.now() - t0, piezas: R.piezas.map(({ A: _a, B: _b, stl, ...p }) => { writeFileSync(path.join(OUT, `${q}.${p.id}.stl`), stl()); return p; }), huecos: R.huecos, enteras: R.enteras.map((E) => { const id = `${E.zona}${E.lado}`; writeFileSync(path.join(OUT, `${q}.entera.${id}.stl`), H.stlDe([E])); return { zona: E.zona, lado: E.lado, id }; }), tubos: R.tubos, mandos: R.mandos, sitios: R.sitios, fuera: R.fuera, cg: R.cg }; } catch (x) { r = { error: String(x.stack || x) }; }
  writeFileSync(path.join(OUT, `${q}.json`), JSON.stringify(r));
}
