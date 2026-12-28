// las alas y la cola de los 37 a tres tamaños, en tiras, y la zona buena que dice la página: node plantas.mjs RAIZ (lo usa test_margen.py)
import { load } from './base.mjs'; const [ROOT] = process.argv.slice(2), { getAf, geom: g, sizing: SZ } = await load(ROOT, ['geom', 'sizing']), out = [];
for (const z of ['min', 'def', 'max']) for (const T of SZ.TYPES) {
  const d = g.fillDefaults(SZ.makeDesign(T.id, T.span[z], {}, { getAf })), st = g.stats(d), S = [], F = [];
  for (const k of [...g.wingKinds(d), ...(g.isOn(d, 'htail') ? ['htail'] : [])]) { const s = g.surf(d, k), L = []; for (let i = 0; i <= 12; i++) L.push([g.surfPoint(s, i / 12, 0, 0), g.surfPoint(s, i / 12, 1, 0)]); S.push({ k, L }); }
  if (g.isOn(d, 'fuselage')) for (let i = 0; i <= 30; i++) { const X = +d.fuselage.length * i / 30, f = g.fuseDims(d, X); F.push([X, 2 * f.a]); }
  out.push({ id: T.id, z, S, F, cg: st.cg_x, max: st.cg_max, mac: st.MAC });
}
process.stdout.write(JSON.stringify(out));
