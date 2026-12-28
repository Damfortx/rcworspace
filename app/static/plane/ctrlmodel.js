// Taller de aviones RC — anexo 3 (clic derecho): adaptador del menú contextual y de la tarjeta de propiedades sobre controls.js
// (la lista `wing.controls`, tipos de refuerzo y de larguero que también usan los paneles). Aquí sólo hay lo que el menú necesita:
// nombres y ayudas cortas, el mando que hay en una estación, cuánto sitio tiene un mando para moverse y las costillas a mano.
// Sin DOM ni three.js (se prueba con node).
import * as C from './controls.js?v=1';

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const r1 = (v) => Math.round(v * 10) / 10;

// tipos de mando (nombre, icono y explicación de controls.js)
export const CTRL_TYPES = Object.fromEntries(C.CTRL_ORDER.map((k) => [k, { t: C.CTRL_TYPES[k].label, icon: C.CTRL_TYPES[k].icon, h: C.CTRL_TYPES[k].help, color: C.CTRL_TYPES[k].color, te: C.CTRL_TYPES[k].te }]));
export const CTRL_ORDER = C.CTRL_ORDER;
export const typesFor = C.typesFor;
// mandos de la cola (siguen igual: htail.elevator y vtail.rudder)
export const TAIL_CTRL = {
  elevator: { t: 'Elevador', path: 'htail.elevator', surface: 'htail', h: 'Sube y baja el morro.' },
  rudder: { t: 'Timón de dirección', path: 'vtail.rudder', surface: 'vtail', h: 'Gira el morro a izquierda y derecha.' },
};
export const SERVOS = Object.fromEntries(Object.entries(C.SERVOS).map(([k, s]) => [k, { t: `${s.label} (${String(s.dims[0]).replace('.', ',')} × ${String(s.dims[1]).replace('.', ',')} mm${s.ears ? `, orejas ${s.ears}` : ''})`, dims: s.dims }]));
export const DEFAULT_SERVO = () => ({ ...C.SERVO_DEFAULT });
export const STRUCT_MODES = C.STRUCT_ORDER.map((id) => ({ id, t: C.STRUCT_MODES[id].label, h: C.STRUCT_MODES[id].help }));
export const SPAR_KINDS = C.SPAR_ORDER.map((id) => ({ id, t: C.SPAR_KINDS[id].label, short: C.SPAR_KINDS[id].short, h: C.SPAR_KINDS[id].help, ds: C.SPAR_KINDS[id].ds, dl: C.SPAR_KINDS[id].dl }));
export const sparKindOf = C.sparKindOf;

const ALIAS = {
  macizo: 'solid', maciza: 'solid', solid: 'solid', piel: 'shell', 'piel + costillas': 'shell', hueco: 'shell', hueca: 'shell', shell: 'shell',
  esqueleto: 'skeleton', skeleton: 'skeleton', geodesico: 'geodesic', geodésico: 'geodesic', geodesic: 'geodesic',
};
export const structModeId = (m) => ALIAS[String(m || '').trim().toLowerCase()] || null;
const CALIAS = { aleron: 'aileron', alerón: 'aileron', flaperon: 'flaperon', flaperón: 'flaperon', elevon: 'elevon', elevón: 'elevon', flap: 'flap', spoiler: 'spoiler', aileron: 'aileron' };
export const ctrlTypeId = (t) => CALIAS[String(t || '').trim().toLowerCase()] || null;

// ------------------------------------------------------------------ mandos del ala
const b2Of = (d) => (+d.wing.span || 1000) / 2;
// lista con el tramo real tras quitar solapes (s, e) — como la dibuja la vista previa
export function listControls(d) {
  const R = C.resolveControls(d);
  return C.controlsOf(d).map((c, i) => { const r = R.find((x) => x.id === c.id) || {}; return { ...c, index: i, s: r.s ?? c.start, e: r.e ?? c.end, dropped: !!r.dropped }; });
}
export const controlById = (d, id) => listControls(d).find((c) => c.id === id) || null;
// mando que ocupa la estación y (mm desde el centro); si no hay ninguno justo ahí, el más cercano a menos de tol mm
export function controlAt(d, y, tol = 2) {
  const b2 = b2Of(d), id = C.controlAt(d, y / b2);
  if (id) return controlById(d, id);
  let best = null, bd = Infinity;
  for (const c of listControls(d)) {
    if (c.dropped) continue;
    const a = c.s * b2, b = c.e * b2, dist = y < a ? a - y : y > b ? y - b : 0;
    if (dist <= tol + (+c.gap || 0) && dist < bd) { best = c; bd = dist; }
  }
  return best;
}
/* Agrega un mando: con start y end, en ese tramo (recortado a lo libre); con `at` (fracción, p. ej. donde se hizo clic), cerca de ahí;
   sin nada, en el sitio típico del tipo. → {ok, control, msg} */
export function addControl(d, type, at = null, start = null, end = null) {
  type = ctrlTypeId(type) || type;
  if (start != null && end != null) return C.addControl(d, type, +start, +end);
  if (at != null) return C.addControl(d, type, clamp(+at, 0, 1));
  return C.addControl(d, type);
}
export function setControlType(d, id, type) {
  const r = C.setControlType(d, id, ctrlTypeId(type) || type);
  return r.ok ? r.id : null;
}
export const removeControl = (d, id) => C.removeControl(d, id);
export const setControlProps = (d, id, props) => C.setControlProps(d, id, props);
// cuánto se puede estirar un mando sin pisar a sus vecinos (fracciones de la semiala)
export function controlRoom(d, id) {
  const c = controlById(d, id), b2 = b2Of(d);
  if (!c) return { lo: 0, hi: 1, b2 };
  const gaps = C.freeGaps(d, id);
  let best = null, ov = -Infinity;
  for (const [a, b] of gaps) { const o = Math.min(c.end, b) - Math.max(c.start, a); if (o > ov) { ov = o; best = [a, b]; } }
  return best ? { lo: Math.min(best[0], c.start), hi: Math.max(best[1], c.end), b2 } : { lo: c.start, hi: c.end, b2 };
}
export const setStructureMode = (d, surface, mode) => C.setStructureMode(d, surface, structModeId(mode) || mode);
export const setSparKind = (d, surface, i, kind) => C.setSparKind(d, surface, i, kind);

// ------------------------------------------------------------------ costillas a mano
// estaciones actuales (las automáticas si no hay lista) → lista editable del diseño
export function ribList(d, kind, autoList) {
  const st = d[kind].structure || (d[kind].structure = {});
  if (!Array.isArray(st.rib_stations)) st.rib_stations = autoList.slice();
  return st.rib_stations;
}
