// diseños cambiados al azar, como los cambia una persona: otro tamaño, otras partes («Armar por partes») y medidas a mano. node azar.mjs RAIZ [cuántos] [semilla] > [{id, d}…]
import { load } from './base.mjs'; const [ROOT, N = 300, S = 7] = process.argv.slice(2), { getAf, geom: g, sizing: SZ } = await load(ROOT, ['geom', 'sizing']);
let sem = +S; const az = () => ((sem = (sem * 1103515245 + 12345) % 2147483648) / 2147483648), de = (L) => L[Math.floor(az() * L.length)], out = [];
const P = { layout: ['mono', 'conventional', 'biplane', 'triplane', 'canard', 'tandem', 'tailless'], pos: ['low', 'mid', 'high'], form: ['rect', 'round', 'taper', 'elliptic', 'swept', 'delta', 'poly', 'gull'], fuselage: ['classic', 'sport', 'cabin', 'jet', 'profile', 'twin_boom', 'pod_boom', 'airliner', 'cargo', 'warbird'], tail: ['conventional', 't', 'cruciform', 'v', 'twin', 'h', 'inv_v'], engines: ['nose', 'pusher', 'twin', 'quad', 'edf', 'edf_pods', 'pylon', 'none'], gear: ['none', 'taildragger', 'tricycle', 'skid'] };
const M = [['wing', 'x', 0.92, 1.08], ['wing', 'root_chord', 0.88, 1.15], ['wing', 'tip_chord', 0.8, 1.2], ['fuselage', 'length', 0.88, 1.15], ['fuselage', 'width', 0.85, 1.25], ['fuselage', 'height', 0.85, 1.25], ['htail', 'span', 0.85, 1.2], ['mass', 'target_g', 0.8, 1.3]];
for (let i = 0; out.length < +N && i < 6 * N; i++) {
  const T = de(SZ.TYPES); let d = SZ.makeDesign(T.id, Math.round(T.span.min + az() * (T.span.max - T.span.min)), {}, { getAf });
  try {
    if (!g.isFW(d)) { for (let k = Math.floor(az() * 4); k > 0; k--) { const p = de(Object.keys(P)), v = SZ.variant(d, p, de(P[p]), { getAf }); if (!v.why) d = v.d; } for (let k = Math.floor(az() * 4); k > 0; k--) { const [a, b, lo, hi] = de(M); if (d[a] && +d[a][b]) d[a][b] = Math.round(+d[a][b] * (lo + az() * (hi - lo)) * 10) / 10; }
      if (az() < 0.15 && d.wing.ailerons && !Array.isArray(d.wing.controls)) d.wing.ailerons.on = false; if (az() < 0.1 && d.vtail.rudder) d.vtail.rudder.on = false; }
    d = g.fillDefaults(d); g.buildPreview(d, getAf); out.push({ id: T.id, d });
  } catch { /* una parte que no va con ese tipo */ }
}
process.stdout.write(JSON.stringify(out));
