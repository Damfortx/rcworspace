// diseños con equipo propio, y con los cambios que pide (tengo_receta.js) → JSON con lo que dice la página, para que test_mio.py lo compare con Python
import { SZ, g, EQ, S3, getAf, bal, diseno, calc, modulo } from './lib.mjs'; import { EQUIPOS } from './equipos.mjs';
const C = await calc(), { aplicaReceta } = await modulo('tengo_receta'), out = [], ya = new Set(), [part, of] = process.argv.slice(2).map(Number);
Object.values(EQUIPOS).forEach((y, i) => { if (of && i % of !== part) return;
  for (const make of ['print3d', 'foamboard']) for (const r of C.calcula({ ...y, con: [make] })) {
    if (r.st === 'no' || !r.kit) continue; const mio = C.paraDiseno(r, y), L = r.receta || [], k = r.id + r.span + JSON.stringify([mio, L.map((q) => [q.k, q.v])]); if (ya.has(k)) continue; ya.add(k);
    const d = L.length ? aplicaReceta(diseno(r.id, r.span, { mio }), L, { getAf }) : diseno(r.id, r.span, { mio }), T = SZ.assistOf(d).T, fw = g.isFW(d), e = bal(d), it = fw ? e.parts.filter((p) => p[2] === 'pieza') : EQ.estimadas(d, { getAf }).map((p) => [p.m, p.x, p.k]);
    const B = EQ.equilibrio(d, { getAf, T, real: true, pieces: it.map(([m, x]) => ({ mass_g: m, centroid: [x], group: 'x' })) }); out.push({ d, it, n: L.length, x: B.xBest, M: B.M, b: B.ballast, a: B.aft, t: EQ.decir(B).text });
  } });
process.stdout.write(JSON.stringify(out));
