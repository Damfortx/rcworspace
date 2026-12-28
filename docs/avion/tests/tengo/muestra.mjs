// Lo que dice la tabla y lo que dice hoy el taller, de los 37 aviones a su tamaño normal → JSON (lo usa tabla.py --vieja)
import { SZ, g, bal, diseno, datos, guarda, getAf, modulo } from './lib.mjs'; import { variantes, tallas } from './variantes.mjs';
const AD = await modulo('tengo_adapta'), { aplicaReceta } = await modulo('tengo_receta');
const D = await datos(), out = [], en = (X, Y, x) => { let i = 1; while (i < X.length - 1 && x > X[i]) i++; const t = Math.log(x / X[i - 1]) / Math.log(X[i] / X[i - 1]); return Y[i - 1] * (Y[i] / Y[i - 1]) ** t; }, dis = {};
for (const T of SZ.TYPES) {
  const t = D[T.id]; if (!t) { out.push([T.id, 'no está en la tabla', 0, 1]); continue; } const s = T.span.def, d = diseno(T.id, s), B = bal(d), st = g.stats(d);
  out.push([T.id, 'peso impreso', en(t.s, t.g.lw, s), B.M - B.E.total], [T.id, 'ala', en(t.s, t.S, s), st.S_dm2], [T.id, 'velocidad mínima', t.vs * Math.sqrt(t.M / en(t.s, t.S, s)), st.stall_kmh]);
  if ([T.span.min, T.span.def, T.span.max].join() !== t.z.join()) out.push([T.id, 'tamaños', t.z[1], NaN]);
  for (const m of ['foamboard', 'balsa']) dis[`${T.id}|${m}`] = d;
}
// y de los aviones con cambios (tengo_recetas.js), el más cambiado de cada tipo, al tamaño menor y al normal
for (const T of SZ.TYPES) { const V = variantes(T).filter((x) => x[0][0] !== 'e').at(-1), t = AD.variante(T.id, V[0]); for (const s of [tallas(T)[0], T.span.def]) { const B = bal(aplicaReceta(diseno(T.id, s), V[1], { getAf })); out.push([T.id, `con cambios (${V[0]}) a ${s}`, t ? AD.seco(t, 'print3d', 'lw', s) : 0, B.M - B.E.total]); } }
for (const id of Object.keys(D)) if (!SZ.typeOf(id)) out.push([id, 'ya no existe', 1, 0]);
guarda('muestra.json', dis); process.stdout.write(JSON.stringify(out));
