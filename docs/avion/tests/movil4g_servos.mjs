// El simulador con y sin &zones=true: ¿sale el MISMO avión? Lo llama test_movil4g.py, que pone las respuestas. Entrada (stdin): [{id, kind, d, sin, con, ruta}] ; salida: [{id, kind, datos, modelo, revisa, ruta}]
import { modulo, getAf, bal, EQ } from './tengo/lib.mjs';
import { readFileSync } from 'node:fs';
const S = await modulo('sim_modelo'), X = await modulo('fuerza_motor'), g = await modulo('geom');
const can = (v) => (Array.isArray(v) ? `[${v.map(can)}]` : v && typeof v === 'object' ? `{${Object.keys(v).sort().map((k) => `${k}:${can(v[k])}`)}}` : JSON.stringify(v)), out = [];
for (const c of JSON.parse(readFileSync(0, 'utf8'))) {
  const d = g.fillDefaults(structuredClone(c.d)), B = bal(d), kit = X.equipo(d, { B }), pide = [];
  const de = (r) => S.servos(c.d, { kind: c.kind, pon: async (u) => { pide.push(u); return structuredClone(r); } }), a = await de(c.sin), b = await de(c.con);
  const hace = (s) => { const Mo = S.modelo(d, { getAf, balance: B, radio: s && s.check, kit }); return [JSON.stringify(Mo, (_k, v) => (typeof v === 'function' ? undefined : v)), JSON.stringify(S.revisa(d, s && s.check, getAf))]; };
  const [ma, ra] = hace(a), [mb, rb] = hace(b), sinZ = (r) => { if (!r) return r; const q = structuredClone(r); for (const o of [q, q.check]) if (o) { delete o.zones; for (const v of o.servos || []) delete v.poses; } return q; };
  out.push({ id: c.id, kind: c.kind, pide: [...new Set(pide)], datos: can(sinZ(c.sin)) === can(sinZ(c.con)), modelo: ma === mb && ma.length > 1000, revisa: ra === rb, n: ma.length, con: !!a });
}
console.log(JSON.stringify(out));
