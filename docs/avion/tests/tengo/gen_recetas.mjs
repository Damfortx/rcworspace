// Junta los aviones cambiados (gen_variantes.mjs y sus planos) → app/static/plane/tengo_recetas.js.   node gen_recetas.mjs
import { SRC, SZ, bal, diseno, partes, getAf, modulo } from './lib.mjs'; import { variantes, tallas } from './variantes.mjs'; import fs from 'node:fs'; import path from 'node:path';
const { aplicaReceta } = await modulo('tengo_receta'), V = partes('var'), PF = partes('vplomo'), BA = partes('vbalsa'), V4 = partes('cuatro'), R = Math.round, out = {}, faltan = [];
/* números de 0 a 8099 en dos letras; un cero, «!»; varios ceros seguidos, «~» y cuántos */
const AB = Array.from({ length: 95 }, (_, i) => String.fromCharCode(32 + i)).filter((c) => !' !~"\'\\`$<&'.includes(c)), N = AB.length, junta = (L) => { let s = ''; for (let i = 0; i < L.length; i++) { const v = L[i]; if (!(v >= 0 && v < N * N) || v % 1) throw new Error('no cabe: ' + v + ' en ' + i); if (v) { s += AB[Math.floor(v / N)] + AB[v % N]; continue; } let k = 1; while (L[i + k] === 0 && k < N - 1) k++; s += k > 2 ? '~' + AB[k] : '!'.repeat(k); i += k - 1; } return s; };
const media = (Z) => R(Z.reduce((a, b) => a + b, 0) / Z.length * 1e4);
/* ‰ del peso seco, de 5 en 5: v ≥ 0 más atrás no… → 0 = nada; 1-800 morro; 801-1600 cola; +2000 si la batería no cabe */
const casilla = ([, , m, cabe], dry) => { const v = Math.max(-800, Math.min(800, R(m / dry * 200))); return (v >= 0 ? v : 800 - v) + (cabe ? 0 : 2000); };
const plomos = (L, S) => { let K = L; if (L.length === 3) { const [a, b, c] = L, u = Math.log(b.s / a.s) / Math.log(c.s / a.s); if (b.L.every((q, j) => Math.abs((1 - u) * a.L[j][2] / a.dry + u * c.L[j][2] / c.dry - q[2] / b.dry) < 0.03 && q[3] === c.L[j][3] && q[3] === a.L[j][3])) K = [a, c]; } const Z = K.flatMap((q) => q.L); return [K.length, ...K.map((q) => q.s), media(Z.map((z) => z[4])), media(Z.map((z) => z[5])), ...K.flatMap((q) => q.L.map((z) => casilla(z, q.dry)))]; };
for (const T of SZ.TYPES) {
  const o = out[T.id] = { s: tallas(T), v: {} }, d0 = diseno(T.id, T.span.def), dry = (rec) => { const B = bal(aplicaReceta(d0, rec, { getAf })); return B.M - B.E.total; }, L = variantes(T), todo = L.find((x) => x[0].endsWith('gcf') || x[0].endsWith('gc')), M0 = dry([]);
  const R0 = [...new Map(L.flatMap((x) => x[1]).filter((c) => c.k !== 'engines').map((c) => [c.k, c])).values()]; if (R0.length) o.r = Object.fromEntries(R0.map((c) => [c.k, [c.v, c.a]])); if (L.some((x) => x[0][0] === 'e')) o.e = T.engines;
  const c = ['canopy', 'cowl'].filter((k) => o.r && o.r[k]); if (c.length) { const w = c.map((k) => Math.max(0, M0 - dry([{ k, v: 'none' }]))); c.forEach((k, i) => { o.r[k].push(R(w[i] / Math.max(0.1, w.reduce((a, b) => a + b, 0)) * 100) / 100); if (w[i] < 0.004 * M0) o.r[k].push(1); }); }      // el reparto entre cabina y carenado; lo que no llega al 0,4 % del peso no se cuenta como cambio
  for (const [v] of L) {
    const k = T.id + '#' + v, x = V[k]; if (!x) { faltan.push(k); continue; } const W = x.rows, X = [];
    X.push(...W.map((r) => R(r.lwpla)), ...W.map((r) => R(r.pla / r.lwpla * 1000)), ...W.map((r) => R(r.S * 10)), R(W.reduce((a, r) => a + r.stall / Math.sqrt((r.lwpla + r.std) / r.S), 0) / W.length * 1000), W[0].ns, ...(v[0] === 'e' ? [W[0].nm, ...W.map((r) => R(r.prop / 12.7))] : []), ...plomos(x.lead), ...(v[0] === 'e' ? plomos(V4[k]) : []));
    const f = PF[k]; if (f) X.push(f.seco.length, ...f.seco.flatMap(([s, m]) => [s, R(m)]), ...plomos(f.L), ...(v[0] === 'e' ? plomos(f.L4) : [])); else X.push(0);
    const b = Object.entries(BA).filter(([q, z]) => q.startsWith(k + '|') && z.dry).map(([q, z]) => [+q.split('|')[1], z]).sort((a, c) => a[0] - c[0]), bl = b.filter((z) => z[1].L).map(([s, z]) => ({ s, dry: z.dry, L: z.L.map(([p, q, m]) => [p, q, m, 1, 0, 0]) }));
    if (b.length > 1 && bl.length > 1) X.push(b.length, ...b.flatMap(([s, z]) => [s, R(z.dry), Math.min(8000, z.tope)]), ...plomos(bl)); else X.push(0); o.v[v] = junta(X);
  }
}
if (!process.env.PROVISIONAL && (faltan.length || !Object.keys(PF).length || !Object.keys(BA).length)) { console.error('faltan', faltan.join(' ') || 'planos'); process.exit(2); }
const F = path.join(SRC, 'tengo_recetas.js'); fs.writeFileSync(F, `// Hecho por docs/avion/tests/tengo/tabla.py: los aviones de la galería con los cambios que propone «Lo que ya tengo» (variantes.mjs), pesados con los mismos cálculos del taller. No editar a mano.\nexport const AB = ${JSON.stringify(AB.join(''))};\nexport const RECETAS = ${JSON.stringify(out).replace(/"(\w+)":/g, '$1:')};\n`);
const n = Object.values(out).flatMap((o) => Object.keys(o.v)).length; console.log(n, 'aviones cambiados ·', fs.statSync(F).size, 'bytes');
