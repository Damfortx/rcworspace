// data/equipo.json a partir de «Servos y mandos» (radio/auto) a tamaño recomendado: node tabla.mjs RAIZ disenos.json auto.json > equipo.json (después de disenos.mjs y auto.py)
//   … tabla.mjs RAIZ disenos.json auto.json vieja.json   sólo cambia los del ala y la cola: los del fuselaje se quedan como en la tabla vieja (así no se corre el peso)
import { readFileSync } from 'node:fs'; import { load } from './base.mjs';
const [ROOT, d1, a1, v1] = process.argv.slice(2), { aero, geom: g, bodygeo: bg, twin } = await load(ROOT, ['aero', 'geom', 'bodygeo', 'twin']);
const D = JSON.parse(readFileSync(d1)), A = JSON.parse(readFileSync(a1)), r3 = (v) => Math.round(v * 1000) / 1000, T = {};
for (const { id, d } of D) for (const [kind, k] of [['print3d', 'p'], ['foamboard', 'f']]) {
  const L = [], lado = (s) => ((A[id][kind].links.find((q) => q.servo === s.id) || {}).control || ''), dos = A[id][kind].servos.filter((s) => s.mount === 'tail' && lado(s).startsWith('htail')).length === 2; for (const s of A[id][kind].servos) {
    if (s.id.endsWith('_L') && s.mount !== 'fuselage') continue; const p = s.pos, l = A[id][kind].links.find((q) => q.servo === s.id), ctl = l ? l.control : '';
    if (s.mount === 'fuselage') { const N = g.isFW(d) ? null : g.fuseDims(d, p.x), W = d.wing; L.push(['f', ctl, r3((p.x - W.x) / W.root_chord), Math.round((p.y - Math.sign(p.y) * twin.twinY(d)) * 10) / 10, r3((p.z - N.zb) / (N.zt - N.zb)), s.type]); }
    else { const P = aero.planOf(d, s.surface), v = s.surface === 'vtail'; L.push([s.mount[0], ctl, r3((p.x - P.xle) / P.mac), r3((v ? p.z - (+d.vtail.z || 0) : p.y) / (v ? +d.vtail.height || 1 : d[s.surface].span / 2)), 0, s.type, ...(s.mount === 'tail' && ctl.startsWith('htail') ? [dos ? 2 : 1] : /^(17g|std)$/.test(s.type) ? [2] : []), ...(/^(17g|std)$/.test(s.type) ? [Math.round(0.8 * d.mass.target_g)] : [])]); }
  }
  (T[id] ||= {})[k] = L;
}
if (v1) for (const [id, q] of Object.entries(JSON.parse(readFileSync(v1)).t2)) for (const k of ['p', 'f']) if (T[id]) T[id][k] = q[k].map((r) => (r[0] === 'f' ? r : (T[id][k] || []).find((n) => n[0] === r[0] && n[1] === r[1]) || r));
// la de los aviones de antes (sin assist.v) no se rehace nunca: se copia
const ANTES = JSON.parse(readFileSync(new URL('../../../../app/static/plane/data/equipo.json', import.meta.url))).t;
process.stdout.write('{"_doc":"Dónde va cada servo de cada tipo: [sitio (w ala, t cola, f fuselaje), mando, X, Y, Z, tamaño, lados, y si es de los grandes, desde qué peso del avión (g)]. Sale de «Servos y mandos»: docs/avion/tests/equipo/tabla.mjs. t: aviones hechos antes del 28-12-2026; t2: los de ahora","t":{\n' + [ANTES, T].map((q) => Object.entries(q).map(([k, v]) => `"${k}":${JSON.stringify(v)}`).join(',\n')).join('\n},"t2":{\n') + '\n}}\n');
