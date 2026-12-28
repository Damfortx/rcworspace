// Un avión guardado o compartido antes del 28-12-2026 (sin assist.v) no cambia: ni al abrirlo, ni su batería, ni lo que sale al cambiarle el ala.
//   node test_antes.mjs      ·      RAIZ=<la página de antes> node test_antes.mjs --saca > antes.json   (cómo se guardó lo que hacía)
import { fileURLToPath } from 'node:url'; import path from 'node:path'; import { execFileSync } from 'node:child_process'; import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
const AQUI = path.dirname(fileURLToPath(import.meta.url)), F = path.join(AQUI, 'antes.json');
const { SZ, g, bal, getAf, EQ } = await import('./tengo/lib.mjs');
if (process.argv[2] === '--saca') {      // con RAIZ = la de antes: lo que hacía
  const o = {}; for (const T of SZ.TYPES) for (const q of ['min', 'def', 'max']) { const d = g.fillDefaults(SZ.makeDesign(T.id, T.span[q], {}, { getAf })), e = JSON.parse(JSON.stringify(d)); e.wing.span = Math.round(T.span[q] * 1.07); for (let i = 0; i < 6 && SZ.applyAuto(e, { getAf }).length; i++); const B = bal(d), t = SZ.variant(d, 'gear', 'none', { getAf });
    o[`${T.id}|${q}`] = { d, e, v: t.why ? null : t.d, B: [B.E.batt.g, B.E.batt.mAh || 0, B.xBest, B.ballast, B.aft, B.M] }; }
  process.stdout.write(JSON.stringify(o)); process.exit(0);
}
// antes2.json: los tipos retocados después (v: 3 en su fila), hechos con assist.v = 2; sacado con la página publicada el 28-12-2026 (pub10)
const O = { ...JSON.parse(readFileSync(F, 'utf8')), ...Object.fromEntries(Object.entries(JSON.parse(readFileSync(path.join(AQUI, 'antes2.json'), 'utf8'))).map(([k, v]) => [k + ' (v2)', v])) }; let n = 0, mal = 0; const chk = (c, m) => { n++; if (!c) { mal++; console.log('MAL', m); } }, J = (x) => JSON.stringify(x);
for (const [k, o] of Object.entries(O)) {
  const d = JSON.parse(J(o.d)); let c = SZ.applyAuto(d, { getAf }); chk(!c.length && J(d) === J(o.d), `${k}: al abrirlo cambian ${c.slice(0, 4)}`);
  const B = bal(d); chk(J([B.E.batt.g, B.E.batt.mAh || 0, B.xBest, B.ballast, B.aft, B.M]) === J(o.B), `${k}: otra batería u otro equilibrio`);
  if (o.e) { d.wing.span = o.e.wing.span; for (let i = 0; i < 6 && SZ.applyAuto(d, { getAf }).length; i++); chk(J(d) === J(o.e), `${k}: con más ala sale otro avión`); }
  if (o.v) { const t = SZ.variant(JSON.parse(J(o.d)), 'gear', 'none', { getAf }); chk(J(t.d) === J(o.v), `${k}: sin tren sale otro avión`); }
}
console.log(`${Object.keys(O).length} aviones de antes · ${n} comprobaciones · ${mal} fallos`); process.exit(mal ? 1 : 0);
