// Taller de aviones RC — avión de DOS CUERPOS completos unidos por el ala y la cola: fuselage.twin = {on: true, y} (y = del centro del avión al centro de cada cuerpo).
// Todo lo del cuerpo (fuselaje, cabina, motor, batería, rueda) se calcula en «el medio»: un avión virtual de UN cuerpo con la misma ala y la misma cola; luego se pone en +y y,
// de espejo, en −y. Las mismas reglas: mech3d/aircraft_twin.py (si cambias una, cambia la otra). Sin DOM ni three.js. mm.
//   twinY(d)         separación si el avión es de dos cuerpos; 0 si no lo es
//   half(d)          el medio (cola convencional: su única deriva es una de las dos)
//   straightTo(d)    hasta qué Y va recta el ala: 12 mm más allá del costado de fuera de los cuerpos
//   twinId, twinName ids y nombres de una pieza del cuerpo en su lado: fus_3 → fus_R3 / fus_L3; canopy → canopy_R / canopy_L
import { catalog } from './catalog.js?v=1';

const yes = (v) => v === true || v === 'true' || v === 1 || v === '1', obj = (v) => !!v && typeof v === 'object';
export const canTwin = (kind) => !!(catalog.fuselages[kind || 'classic'] || {}).twin;
// el dato sólo cuenta en un avión que lo admite: un ala, cola de dos derivas, motor en el morro y un cuerpo de los que se pueden poner dobles
export function twinY(d) {
  const f = d && d.fuselage, t = f && f.twin;
  if (!obj(t) || !yes(t.on) || d.type === 'flying_wing' || f.on === false || !canTwin(f.kind)) return 0;
  if ((obj(d.wing2) && d.wing2.on) || (obj(d.wing3) && d.wing3.on) || (d.tail || {}).type !== 'twin' || !(d.htail || {}).on || !(d.vtail || {}).on) return 0;
  if (((d.engines || {}).layout || 'nose') !== 'nose' || (f.firewall || {}).on === false) return 0;
  const b = +d.wing.span, W = +f.width, y = Number(t.y), lo = W / 2 + 20, hi = b / 2 - W / 2 - 30;
  return hi > lo ? Math.min(Math.max(Number.isFinite(y) ? y : 0.123 * b, lo), hi) : 0;
}
export function half(d) {
  if (!twinY(d)) return d;
  const { twin, ...f } = d.fuselage;
  return { ...d, fuselage: { ...f, half: true }, tail: { ...(d.tail || {}), type: 'conventional', fins: 1, fin_y: 0, cant: 0, ventral: 0 } };
}
// ¿lleva algo del 25 dic 2026 (dos cuerpos o un cuerpo nuevo)? Las cuentas nuevas sólo se hacen en ellos: los 37 de antes no cambian (aircraft_twin.new)
export const NEW = ['observer', 'whale', 'barrel', 'old_glider', 'duster', 'tube_jet'], isNew = (d) => { const f = (d && d.fuselage) || {}; return NEW.includes(f.kind) || !!f.half || twinY(d) > 0; };
export const straightTo = (d) => { const y = twinY(d); return y ? Math.ceil(y + +d.fuselage.width / 2 + 12) : 0; };
// tubo gordo del ala y lo que sufre (MPa, pared de 1 mm) si el avión cae sobre un solo cuerpo a 3 g; más de S_C es demasiado (aircraft_twin.one_leg)
export const S_C = 400, tubeD = (d) => Math.max(0, ...(d.wing.spars || []).filter((s) => (s.kind || 'tube') === 'tube').map((s) => +s.d || 0));
export const oneLeg = (d) => { const D = tubeD(d); return D < 3 ? Infinity : 3 * 9.81 * 0.35 * +d.mass.target_g / 1000 * 2 * twinY(d) * 32 * D / (Math.PI * (D ** 4 - (D - 2) ** 4)); };
export const twinId = (id, s) => (/^fus_\d/.test(id) ? id.replace('fus_', 'fus_' + s) : `${id}_${s}`);
export function twinName(n, s) {
  const lado = s === 'R' ? 'derecho' : 'izquierdo';
  if (/^Fuselaje/.test(n)) return n.replace('Fuselaje', 'Cuerpo ' + lado);
  const k = n.replace(' de la rueda de morro', ' de la rueda').replace('Rueda de morro', 'Rueda'), i = k.search(/ \(|, /);
  return i < 0 ? `${k} del cuerpo ${lado}` : `${k.slice(0, i)} del cuerpo ${lado}${k.slice(i)}`;
}
/* Sitio del centro de cada batería: x = lo que diga equilibrio(d).xBest; z, si se sabe. Dos iguales, una en cada cuerpo, en el mismo X */
export function baterias(d, x, z = 0) { const y = twinY(d); return y ? [{ x, y, z }, { x, y: -y, z }] : [{ x, y: 0, z }]; }
