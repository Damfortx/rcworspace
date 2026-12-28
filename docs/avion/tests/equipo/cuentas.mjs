// La cuenta de la página sin navegador: node cuentas.mjs RAIZ < [{d, kind, items?, wall?}…] → lo que contesta equilibrio() en cada caso (lo usa test_equipo.py)
import { readFileSync } from 'node:fs'; import { load } from './base.mjs';
const { getAf, geom: g, sizing: SZ, equilibrio: EQ, equipo: Q, equipo_servos: ES } = await load(process.argv[2], ['geom', 'sizing', 'equilibrio', 'equipo', 'equipo_servos']), out = [];
for (const c of JSON.parse(readFileSync(0, 'utf8'))) {
  const d = c.d, fw = g.isFW(d), foam = c.kind === 'foamboard'; try {
    const P = fw && (!foam || !c.items) ? g.buildPreview(d, getAf).pieces : null, T = SZ.typeOf((d.assist || {}).type); let items = c.items;
    if (!items) items = fw ? EQ.equilibrio(d, { getAf, pieces: P }).parts.filter((p) => p[2] === 'pieza') : EQ.estimadas(d, { getAf }).map((p) => [p.m, p.x, p.k]);
    const o = foam ? { getAf, method: 'foamboard', wall: c.wall, items: items.map(([m, x, k]) => ({ m, x, k })) } : { getAf, method: 'print3d', real: true, pieces: items.map(([m, x]) => ({ mass_g: m, centroid: [x], group: 'x' })) }, _ = c.res && (o.servos = Object.assign(c.res.masses.map((m) => [m.g, m.x]), { puestos: ES.puestos(c.res.servos) })), t0 = performance.now(), B = EQ.equilibrio(d, o), ms = performance.now() - t0;
    const eo = { getAf, foam, wall: c.wall, servo_g: B.E.servo_g || 11, x: B.sv && B.sv.x, x0: B.sv && B.sv.x0, puestos: (o.servos || {}).puestos }, S = fw ? [] : ES.servosDe(d, eo), N = Q.cuenta(B), v = B.cgGot + (N.lead ? (N.lead * (B.leadX - B.cgGot)) / (B.M + N.lead) : 0);
    out.push({ items, ms, x: B.xBest, bmin: B.bmin, bmax: B.bmax, cabe: B.cabe, ballast: B.ballast, aft: B.aft, cg: B.cg, cg_got: B.cgGot, cg_min: B.cgMin, cg_max: B.cgMax, mass_g: B.M, sv: B.sv || null, len: B.E.batt.len, servo_g: B.E.servo_g, otra: B.otra, text: EQ.decir(B).text, puestos: (o.servos || {}).puestos || [], st: { cg: g.stats(d).cg_x }, nServo: B.E.nServo, lay: (d.engines || {}).layout,
      S: S.map((s) => [s.id, s.m, s.x, s.x0, s.y, s.z, s.g, s.libre, s.tipo]), sum: S.reduce((a, s) => a + s.g, 0), equipo: { cg: N.cg(B.xBest), real: v, lvl: Q.juzga(B, N.cg(B.xBest)).lvl }, tramos: Q.tramos(d, B, eo), tsv: Q.tramosServos(d, S, { ...eo, B, xb: B.xBest }) });
  } catch (e) { out.push({ err: String(e && e.stack || e) }); }
}
process.stdout.write(JSON.stringify(out));
