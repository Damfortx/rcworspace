// Taller de aviones RC — catálogo de partes: fuselajes, colas, motores, trenes, cabinas… y tipos de avión (contrato v3 §0.2 y §4).
// Una sola fuente: data/*.json, los mismos archivos que lee el servidor. Se cargan ANTES de que arranquen los demás módulos
// (await de nivel superior), así geom.js, bodygeo.js y las galerías pueden usarlos sin esperar. Sin DOM: también funciona en node.

const FILES = { fuselages: 'fuselages.json', parts: 'parts.json', types: 'types.json', equipo: 'equipo.json' };
export const catalog = {
  fuselages: {}, tails: {}, engines: {}, gears: {}, canopies: {}, cowls: {}, struts: {}, wing_shapes: {}, wing_layouts: {}, tips: {}, types: [], missing: [],
  shapes: {},                                                        // tablas de formas (cúpulas, carenados, góndolas, flotador)
};

async function readJson(name) {
  const url = new URL(`./data/${name}`, import.meta.url);
  if (url.protocol === 'file:') {                                     // pruebas con node
    const { readFile } = await import(/* @vite-ignore */ 'node:fs/promises');
    return JSON.parse(await readFile(url, 'utf8'));
  }
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
// {id: {...}} a partir de {id: {...}}, {items: …} o [{id, …}]; las claves que empiezan por «_» son comentarios
function asMap(v) {
  if (Array.isArray(v)) return Object.fromEntries(v.filter((x) => x && x.id).map((x) => [x.id, x]));
  if (!v || typeof v !== 'object') return {};
  return Object.fromEntries(Object.entries(v).filter(([k, x]) => k[0] !== '_' && x && typeof x === 'object').map(([k, x]) => [k, { id: k, ...x }]));
}
const ordered = (m, order) => (Array.isArray(order) ? { ...Object.fromEntries(order.filter((k) => m[k]).map((k) => [k, m[k]])), ...m } : m);
/* Nombres nuevos para la página. Van aquí y no en data/*.json: tocar esos archivos obliga a volver a calcular los aviones ya hechos. */
export const NOMBRES = {
  types: { twin_boom: { name: 'Doble viga', short: 'Doble viga', noun: 'un avión de doble viga' } },
  fuselages: { twin_boom: { name: 'Doble viga' }, pod_boom: { name: 'Cuerpo y un tubo' } },
};
export function renombra(kind, m) { for (const [id, o] of Object.entries(NOMBRES[kind] || {})) { const x = Array.isArray(m) ? m.find((t) => t && t.id === id) : m[id]; if (x) Object.assign(x, o); } return m; }
export function setCatalog(kind, json) {
  if (kind === 'fuselages') for (const k of ['canopy_shapes', 'cowl_shapes', 'nacelle_shapes', 'float', 'sponson']) if (json[k]) catalog.shapes[k] = json[k];
  if (kind === 'fuselages') catalog.fuselages = renombra('fuselages', ordered(asMap(json.fuselages || json.kinds || json), json.order));
  else if (kind === 'equipo') { catalog.equipo = json.t || {}; catalog.equipo2 = json.t2 || {}; }      // t2: con las medidas de fábrica de ahora (assist.v = 2)
  else if (kind === 'types') catalog.types = renombra('types', Array.isArray(json) ? json : Array.isArray(json.types) ? json.types : Object.values(asMap(json.types || json)));
  else if (kind === 'parts') {
    for (const [k, v] of Object.entries(json || {})) {
      if (k[0] === '_' || k === 'types') continue;
      const key = { gear: 'gears', tail: 'tails', engine: 'engines', canopy: 'canopies', cowl: 'cowls', strut: 'struts' }[k] || k;
      catalog[key] = v && typeof v === 'object' ? asMap(v) : v;
    }
  }
  return catalog;
}
export async function loadCatalog(all = false) {
  const want = Object.keys(FILES).filter((k) => all || catalog.missing.includes(k));
  await Promise.all(want.map(async (k) => {
    try { setCatalog(k, await readJson(FILES[k])); catalog.missing = catalog.missing.filter((x) => x !== k); }
    catch (err) { if (!catalog.missing.includes(k)) catalog.missing.push(k); }
  }));
  return catalog;
}
// lista en el orden del archivo: [{id, name, icon, desc, …}]
export function listOf(kind) {
  const v = catalog[kind];
  return Array.isArray(v) ? v : Object.values(v || {});
}
export const fuseKind = (id) => catalog.fuselages[id] || null;

catalog.missing = Object.keys(FILES);
await loadCatalog();
