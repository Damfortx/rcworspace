// El mismo avión sin servos puestos, con los que pone «Servos y mandos» solo y con uno tocado a mano: node una_cifra.mjs RAIZ disenos.json auto.json (disenos.mjs y auto.py). Lo usa test_veredicto.py
import { readFileSync } from 'node:fs'; import { load } from './base.mjs';
const [ROOT, d1, a1] = process.argv.slice(2), { getAf, geom: g, sizing: SZ, equilibrio: EQ, equipo_servos: ES } = await load(ROOT, ['geom', 'sizing', 'equilibrio', 'equipo_servos']), A = JSON.parse(readFileSync(a1)), out = [];
for (const { id, d } of JSON.parse(readFileSync(d1))) {
  const a = (A[id] || {}).print3d; if (!a) continue; const T = SZ.typeOf(id), P = g.isFW(d) ? g.buildPreview(d, getAf).pieces : null, S = Object.assign(a.masses.map((m) => [m.g, m.x]), { puestos: ES.puestos(a.servos) });
  const q = (radio, servos) => { const B = EQ.equilibrio({ ...d, radio }, { getAf, T, pieces: P, servos }), s = EQ.decir(B); return { peso: EQ.pesoVuelo(B), M: B.M, g: s.g || 0, lead: B.ballast - B.aft, x: B.xBest, len: B.E.batt.len || 0, text: s.text }; };
  const sin = q(undefined, null), solo = q({ on: true, auto: 'x', servos: a.servos }, S), mano = q({ on: true, servos: a.servos }, S);
  out.push({ id, sin, solo, mano, choca: S.puestos.some(([p, r]) => p < sin.x + sin.len / 2 - 0.6 && r > sin.x - sin.len / 2 + 0.6) });
}
process.stdout.write(JSON.stringify(out));
