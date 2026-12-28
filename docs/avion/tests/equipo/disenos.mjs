// los 37 diseños de fábrica: node disenos.mjs RAIZ [min|def|max] > disenos.json
import { load } from './base.mjs'; const [ROOT, Z = 'def'] = process.argv.slice(2), { getAf, geom: g, sizing: SZ } = await load(ROOT, ['geom', 'sizing']);
process.stdout.write(JSON.stringify(SZ.TYPES.map((T) => ({ id: T.id, d: g.fillDefaults(SZ.makeDesign(T.id, T.span[Z], {}, { getAf })) }))));
