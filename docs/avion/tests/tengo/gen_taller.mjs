// 1 de 3 · Lo que dice el taller de cada avión a cada tamaño: peso, ala, plomo según el equipo y los diseños para gen_planos.py.
//   node gen_taller.mjs <parte> <de>   → build/tengo/taller_<parte>.json, disenos_<parte>.json
import { SZ, g, bal, diseno, crudo, equipo, rejilla, cada, guarda, getAf, modulo } from './lib.mjs'; const { cuantosServos } = await modulo('equipo_servos');
const part = +process.argv[2] || 0, of = +process.argv[3] || 1, out = {}, dis = {}, r1 = (v) => Math.round(v * 10) / 10;
const conPla = (T, mat, fn) => { const m = T.material; T.material = mat; try { return fn(); } finally { T.material = m; } };
SZ.TYPES.forEach((T, i) => {
  if (i % of !== part) return;
  const { min, def, max } = T.span, S = [...new Set([min, Math.round((min + def) / 20) * 10, def, Math.round((max + def) / 20) * 10, max])], o = out[T.id] = { rows: [], lead: [] };
  for (const s of S) {
    const row = { s };
    for (const mat of ['lwpla', 'pla']) conPla(T, mat, () => {
      const d = diseno(T.id, s), B = bal(d); row[mat] = r1(B.M - B.E.total); if (mat === 'pla') return;
      const A = SZ.assistOf(d), E = g.isFW(d) ? SZ.electronics(A.T, +d.mass.target_g, s) : B.E, st = g.stats(d);
      Object.assign(row, { S: st.S_dm2, prop: g.isFW(d) ? d.motor.prop_d : (d.engines || {}).prop_d || B.E.prop_mm || 0, ns: g.isFW(d) ? 2 : cuantosServos(d), nm: E.nm ?? (E.P ? 1 : 0), ...(E.nb === 2 ? { nb: 2 } : {}), std: r1(B.E.total), stall: st.stall_kmh });
      row.fit = Object.fromEntries(SZ.BEDS.map((b) => [b.id, SZ.notFitting(SZ.makeDesign(T.id, s, { bed: b.bed }, { getAf }), { getAf }).length]));
    });
    o.rows.push(row);
  }
  const nm = o.rows[0].nm;
  for (const r of o.rows) o.lead.push({ s: r.s, dry: r.lwpla, L: rejilla(T).map(([b, f]) => conPla(T, 'lwpla', () => { const d = diseno(T.id, r.s, { mio: equipo(r.lwpla, b, f, T, nm, r.prop, r.nb) }), B = bal(d), q = crudo(d, B); return [b, f, r1(q.m), B.cabe ? 1 : 0, q.k1, q.k2]; })) });
  for (const s of cada(min, max)) dis[`${T.id}|${s}`] = diseno(T.id, s);
  console.error(T.id);
});
guarda(`taller_${part}.json`, out); guarda(`disenos_${part}.json`, dis);
