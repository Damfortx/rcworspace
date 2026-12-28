// Los aviones cambiados (variantes.mjs): lo que pesan, su ala y su plomo, con las mismas cuentas y la misma rejilla que la tabla de siempre.
//   node gen_variantes.mjs taller <parte> <de>      peso impreso, ala, plomo impreso y los diseños para los planos    → build/tengo/var_<parte>.json, vdis_<parte>.json
//   python gen_planos.py vfoam|vbalsa <parte> <de>  los planos de cada uno
//   node gen_variantes.mjs cuatro <parte> <de>      los de otro motor, con 4 celdas                                   → build/tengo/cuatro_<parte>.json
//   node gen_variantes.mjs plomo <parte> <de>       el plomo en foamboard                                            → build/tengo/vplomo_<parte>.json
import { SZ, g, EQ, bal, diseno, crudo, equipo, rejilla, guarda, getAf, modulo, partes, mueve } from './lib.mjs'; import { variantes, tallas } from './variantes.mjs';
const { cuantosServos } = await modulo('equipo_servos'), { aplicaReceta, noVan } = await modulo('tengo_receta'), [que, part, of] = [process.argv[2], +process.argv[3] || 0, +process.argv[4] || 1], r1 = (v) => Math.round(v * 10) / 10, ctx = { getAf };
const conPla = (T, mat, fn) => { const m = T.material; T.material = mat; try { return fn(); } finally { T.material = m; } }, hace = (T, s, rec, mio) => { const d = diseno(T.id, s, mio ? { mio } : {}); return rec.length ? aplicaReceta(d, rec, ctx) : d; };
const TODO = SZ.TYPES.filter((T) => !process.env.SOLO || process.env.SOLO.split(',').includes(T.id)).flatMap((T) => variantes(T).map(([v, rec]) => ({ T, v, rec }))).filter((_, i) => i % of === part), tres = (L) => [L[0], L[Math.floor(L.length / 2)], L.at(-1)];
if (que === 'cuatro') {      // los que cambian de motor, también con batería de 4 celdas: en un cuerpo de reactor es la altura la que manda
  const V = partes('var'), out = {}; for (const { T, v, rec } of TODO) { if (v[0] !== 'e') continue; const k = T.id + '#' + v, rows = V[k].rows, TT = { ...T, prop: 1, engines: 'nose' }; out[k] = tres(rows).map((r) => ({ s: r.s, dry: r.lwpla, L: rejilla(TT).map(([b, f]) => conPla(T, 'lwpla', () => { const d = hace(T, r.s, rec, equipo(r.lwpla, b, f, TT, rows[0].nm, r.prop, 1, 4)), B = bal(d), q = crudo(d, B); return [b, f, r1(q.m), B.cabe ? 1 : 0, q.k1, q.k2]; })) })); }
  guarda(`cuatro_${part}.json`, out);
} else if (que === 'taller') {
  const out = {}, dis = {};
  for (const { T, v, rec } of TODO) {
    const mal = noVan(diseno(T.id, T.span.def), rec, ctx); if (mal.length && !v.startsWith('e')) console.error('NO VA', T.id, v, JSON.stringify(mal)); const S = tallas(T), rows = [], o = out[T.id + '#' + v] = { rows, lead: [] };
    for (const s of S) {
      const row = { s };
      for (const mat of ['lwpla', 'pla']) conPla(T, mat, () => { const d = hace(T, s, rec), B = bal(d); row[mat] = r1(B.M - B.E.total); if (mat === 'pla') return; dis[`${T.id}#${v}|${s}`] = d; const A = SZ.assistOf(d), E = g.isFW(d) ? SZ.electronics(A.T, +d.mass.target_g, s) : B.E, st = g.stats(d);
        Object.assign(row, { S: st.S_dm2, prop: g.isFW(d) ? d.motor.prop_d : (d.engines || {}).prop_d || B.E.prop_mm || 0, ns: g.isFW(d) ? 2 : cuantosServos(d), nm: E.nm ?? (E.P ? 1 : 0), std: r1(B.E.total), stall: st.stall_kmh }); });
      rows.push(row);
    }
    const nm = rows[0].nm, TT = v.startsWith('e') ? { ...T, prop: 1, engines: 'nose' } : T;
    for (const r of tres(rows)) o.lead.push({ s: r.s, dry: r.lwpla, L: rejilla(TT).map(([b, f]) => conPla(T, 'lwpla', () => { const d = hace(T, r.s, rec, equipo(r.lwpla, b, f, TT, nm, r.prop, T.twin ? 2 : 1)), B = bal(d), q = crudo(d, B); return [b, f, r1(q.m), B.cabe ? 1 : 0, q.k1, q.k2]; })) });
    console.error(T.id, v);
  }
  guarda(`var_${part}.json`, out); guarda(`vdis_${part}.json`, dis);
} else {
  const V = partes('var'), F = partes('vfoam'), out = {};
  for (const { T, v, rec } of TODO) {
    const k = T.id + '#' + v, rows = V[k].rows, nm = rows[0].nm, TT = v.startsWith('e') ? { ...T, prop: 1, engines: 'nose' } : T, f = rows.map((r) => [r, F[`${k}|${r.s}`]]).filter((x) => x[1] && x[1].items); if (f.length < 3) { console.error('sin foamboard', k, JSON.stringify(rows.map((r) => (F[`${k}|${r.s}`] || {}).err))); continue; }
    const suyo = new Map(), mk = (r, q, mio) => { const d = hace(T, r.s, rec, mio); return [d, EQ.equilibrio(d, { getAf, T: SZ.assistOf(d).T, method: 'foamboard', items: mio ? mueve(q.items, suyo.get(r.s) || suyo.set(r.s, hace(T, r.s, rec)).get(r.s), d) : q.items, wall: q.wall })]; }, seco = f.map(([r, q]) => { const [, B] = mk(r, q); return [r.s, B.M - B.E.total]; });
    const pl = (cel) => tres(f).map(([r, q]) => { const dry = seco.find((x) => x[0] === r.s)[1]; return { s: r.s, dry, L: rejilla(TT).map(([b, fr]) => { const [d, B] = mk(r, q, equipo(dry, b, fr, TT, nm, r.prop, T.twin ? 2 : 1, cel)), c = crudo(d, B); return [b, fr, r1(c.m), B.cabe ? 1 : 0, c.k1, c.k2]; }) }; });
    out[k] = { seco, L: pl(3), ...(v[0] === 'e' ? { L4: pl(4) } : {}) }; console.error(k);
  }
  guarda(`vplomo_${part}.json`, out);
}
