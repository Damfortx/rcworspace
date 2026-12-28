// Ningún avión con cambios (variantes.mjs) trae avisos del taller que no tenga ya el de la galería: larguero que no cabe, tornapunta suelta, alas juntas…   node avisos.mjs [v3 a mirar, separados por comas]
import { SZ, g, getAf, diseno, modulo } from './lib.mjs'; import { variantes, tallas } from './variantes.mjs';
const { aplicaReceta } = await modulo('tengo_receta'), solo = process.argv[2] && process.argv[2].split(','), pela = (m) => m.replace(/[\d.,]+/g, '#'); let n = 0, mal = 0;
for (const T of SZ.TYPES) { if (solo && !solo.includes(T.id)) continue; const ya = new Set([T.span.min, T.span.def].flatMap((s) => g.checks(diseno(T.id, s), getAf).map((c) => pela(c.msg)))), S = tallas(T);
  for (const [v, rec] of variantes(T)) for (const s of [S[0], T.span.def]) { const d = diseno(T.id, s); n++; for (const c of g.checks(rec.length ? aplicaReceta(d, rec, { getAf }) : d, getAf)) if (!ya.has(pela(c.msg))) { mal++; console.log(`  ${T.id} ${v} ${s}: ${c.msg.slice(0, 160)}`); } } }
console.log(mal ? `FALLOS: ${mal} avisos nuevos en ${n}` : `BIEN: ${n} aviones con cambios, ningún aviso nuevo`); process.exit(mal ? 1 : 0);
