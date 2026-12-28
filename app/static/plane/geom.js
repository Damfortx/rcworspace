// Taller de aviones RC — diseño, fórmulas comunes con el servidor, datos de vuelo, trozos y mallas de vista previa.
// Sin DOM ni three.js (se prueba con node). Unidades: mm, grados, gramos.
// Coordenadas: X desde la punta del morro hacia la cola, Y envergadura (+Y = ala derecha), Z arriba.
import { cosineXs, blendRes, zAt, areaBetween } from './airfoil.js?v=2';
import { isFW, kinkOf, planform, smOf, elevonSpan, motorInfo } from './tailless.js?v=2';
import { fwParts } from './fwgeom.js?v=2';
import { controlsOf, hasList, resolveControls, controlIssues, controlName, CTRL_TYPES, sparKindOf, SPOILER_W, hingeOpts, servoOpts } from './controls.js?v=1';   // mandos como lista (anexo 3)
import { isStraight, sparLine, sparStop, prepHinges, isOnePiece } from './mandos.js?v=1';                     // bisagras, larguero recto, estabilizador de una pieza
import { previewSurface, servoReport } from './surfprev.js?v=2';
import { aeroStats } from './aero.js?v=1';                                                    // punto neutro, margen, carga cúbica… (contrato v3 §2)
import { bodyDims, bodyKind, bodyBreaks, bodyPieces, bodyChecks, bodyOf, ctrlBlocks, hold, heldMemo, useAf, fillBody, effective, propellers, groundOf, edfData, boomLayout } from './bodygeo.js?v=1';   // fuselajes, cabinas, motores, tren (v3 §1.4–1.6)
import { twinY } from './twin.js?v=1';
export { isFW, propellers, effective, twinY };

export const D2R = Math.PI / 180;
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const clone = (o) => JSON.parse(JSON.stringify(o));
const isObj = (v) => v && typeof v === 'object' && !Array.isArray(v);

// ------------------------------------------------------------------ diseño por defecto (= especificación)
export const DEFAULT_DESIGN = {
  version: 1, type: 'classic', name: 'Mi avión',
  wing: {
    airfoil: 'clarky-il', tip_airfoil: null,
    span: 1000, root_chord: 200, tip_chord: 140,
    sweep: 0, dihedral: 3, twist: -2, twist_auto: false,
    x: 140, z: 25,
    structure: { mode: 'shell', wall: 0.8, rib_spacing: 70, rib_t: 0.8, rib_stations: null },
    spars: [{ pos: 0.28, d: 6 }],
    ailerons: { on: true, hinge: 0.75, start: 0.45, end: 0.95, gap: 0.8 },
    // sólo ala volante (anexo §1.1; valores de la plantilla 0,9 m)
    kink: { on: false, y: 90, chord: 205, sweep: 30 },
    joiner: { on: true, pos: 0.45, d: 6, len: 200 },
    elevons: { on: true, hinge: 0.78, chord_mm: null, start: 0.17, end: 0.96, gap: 0.8 },
  },
  htail: {
    on: true, airfoil: 'naca:0009', span: 360, root_chord: 110, tip_chord: 80, sweep: 15, dihedral: 0, x: 640, z: 10,
    structure: { mode: 'solid', wall: 1.0, rib_spacing: 50, rib_t: 1.0, rib_stations: null }, spars: [], elevator: { on: true, hinge: 0.7, gap: 0.8 },
  },
  vtail: {
    on: true, airfoil: 'naca:0009', height: 150, root_chord: 120, tip_chord: 70, sweep: 40, x: 630, z: 20,
    structure: { mode: 'solid', wall: 1.0, rib_spacing: 50, rib_t: 1.0, rib_stations: null }, rudder: { on: true, hinge: 0.7, gap: 0.8 },
  },
  fuselage: {
    on: true, length: 760, width: 70, height: 80, nose: 140, tail_w: 18, tail_h: 24, round: 0.6, wall: 1.2,
    firewall: { on: true, pattern: '16x19', shaft: 8 }, hatch: { on: true, x0: 40, len: 120 },
  },
  winglets: { on: true, airfoil: 'naca:0008', height: 90, root_chord: 110, tip_chord: 55, sweep: 40, cant: 0, x_off: null, structure: { mode: 'solid' } },
  pod: { on: true, x: 10, length: 190, width: 60, height: 38, z: null, round: 0.7, wall: 1.0 },
  motor: { mount: 'pusher', prop_d: 127, len: 32, x_frac: 0.75, pattern: '16x19', shaft: 8 },
  tailless: { static_margin: 0.10, cl_design: 0.20 },
  print: { bed: [220, 220, 250], joint: 'tenon', clear: 0.2, tenon_len: 12, pin_d: 3, material: 'pla', fit_diagonal: true, cg_mark: true },
  cuts: { wing: [250], htail: [], vtail: [], fuselage: [300, 520], pod: [] },
  mass: { target_g: 900, battery_g: 150, battery_len: 70, motor_g: 35, servo_g: 9, rx_esc_g: 35 },
};

/* Bloques nuevos del contrato v3 (wing2, wing3, tail, struts, engines, gear…): se completan SÓLO los que ya vienen en el diseño
   (un avión v1/v2 sale igual que siempre). Mismos valores por defecto que el servidor. */
const COPY_WING = ['airfoil', 'tip_airfoil', 'span', 'root_chord', 'tip_chord', 'sweep', 'dihedral', 'twist', 'structure', 'spars', 'shape', 'panels', 'ell_ref', 'tip', 'incidence'];
function fillWing(out, kind) {
  const src = isObj(out[kind]) ? out[kind] : null;
  if (!src) { delete out[kind]; return; }
  const w = out.wing, cr = +w.root_chord, role = ['upper', 'lower', 'middle', 'canard', 'tandem'].includes(src.role) ? src.role : kind === 'wing2' ? 'upper' : 'middle';
  const base = { on: true, role };
  for (const k of COPY_WING) if (w[k] !== undefined) base[k] = clone(w[k]);
  base.ailerons = { ...clone(w.ailerons), on: false }; delete base.ailerons.hinge_kind; delete base.ailerons.pin_d; if (isObj(base.ailerons.servo)) delete base.ailerons.servo.pose; if (Array.isArray(base.spars)) for (const q of base.spars) if (q) delete q.line; base.incidence = 0; base.x = +w.x; base.z = +w.z;
  const w2 = kind === 'wing3' && isObj(out.wing2) ? out.wing2 : null;
  Object.assign(base, role === 'canard' ? { span: 0.4 * +w.span, root_chord: 0.6 * cr, tip_chord: 0.6 * +w.tip_chord, x: 40, dihedral: 0, twist: 0, sweep: 0, shape: 'trap', panels: [],
    controls: [{ id: 'e1', type: 'elevator', start: 0.12, end: 0.95, hinge: 0.7, gap: 0.8 }] }
    : role === 'tandem' ? { x: +w.x + 2.5 * cr, z: +w.z + 0.3 * cr }
      : role === 'middle' ? (w2 && w2.on ? { x: (+w.x + +w2.x) / 2, z: (+w.z + +w2.z) / 2 } : { z: +w.z + cr })
        : role === 'lower' ? { z: +w.z - cr } : { x: +w.x - 0.15 * cr, z: +w.z + cr });
  out[kind] = mergeInto(base, src);
  out[kind].role = role; out[kind].on = !!src.on;
  if (!Array.isArray(out[kind].spars)) out[kind].spars = [];
  if (out[kind].controls != null && !Array.isArray(out[kind].controls)) delete out[kind].controls;
  if (!Array.isArray(out.cuts[kind])) out.cuts[kind] = [];
}
const TAIL_DEF = { type: 'conventional', vangle: 38, fins: 1, fin_y: 0, cant: 0, ventral: 0 };
function fillV3(out) {
  if (out.wing2 !== undefined) fillWing(out, 'wing2');
  if (out.wing3 !== undefined) fillWing(out, 'wing3');
  if (out.tail !== undefined) out.tail = isObj(out.tail) ? mergeInto({ ...TAIL_DEF }, out.tail) : { ...TAIL_DEF };
  return fillBody(out);
}

function mergeInto(dst, src) {
  for (const k of Object.keys(src || {})) {
    const v = src[k];
    if (v === undefined) continue;
    if (isObj(v) && isObj(dst[k])) mergeInto(dst[k], v);
    else if (typeof dst[k] === 'number' && typeof v === 'string' && v.trim() !== '' && Number.isFinite(+v)) dst[k] = +v;
    else dst[k] = v === null ? null : clone(v);
  }
  return dst;
}

// rellena lo que falte con los valores por defecto (igual que hace el servidor)
export function fillDefaults(d) {
  const out = mergeInto(clone(DEFAULT_DESIGN), isObj(d) ? d : {});
  out.version = 1;
  if (out.type !== 'flying_wing') out.type = 'classic';
  if (!Array.isArray(out.wing.spars)) out.wing.spars = [];
  if (!Array.isArray(out.htail.spars)) out.htail.spars = [];
  for (const k of ['wing', 'htail', 'vtail', 'fuselage', 'pod']) if (!Array.isArray(out.cuts[k])) out.cuts[k] = [];
  for (const k of ['wing', 'htail', 'vtail']) { const st = out[k].structure; if (st && st.rib_stations != null && !Array.isArray(st.rib_stations)) st.rib_stations = null; }
  if (!Array.isArray(out.print.bed) || out.print.bed.length !== 3) out.print.bed = [220, 220, 250];
  if (out.wing.controls != null && !Array.isArray(out.wing.controls)) delete out.wing.controls;   // (lista de mandos: sólo si es una lista)
  return fillV3(out);
}

// ------------------------------------------------------------------ plantillas
export const TEMPLATES = [
  {
    id: 'trainer', name: 'Entrenador ala alta 1 m', icon: '🛩',
    desc: 'Pensado para aprender. Ala alta con diedro y perfil Clark Y.',
    // fuselaje con pared de 0,8 mm (2 perímetros): baja el entrenador de ~950 g a ~880 g impreso (objetivo < 900 g)
    patch: { name: 'Entrenador ala alta', fuselage: { wall: 0.8 }, cuts: { wing: [167, 333], htail: [], vtail: [], fuselage: [190, 380, 570] } },
  },
  {
    id: 'glider', name: 'Planeador 1,5 m', icon: '🪁',
    desc: 'Ala larga y fina que planea mucho con poco motor. Perfil SD7037 de velero.',
    patch: {
      name: 'Planeador 1,5 m',
      wing: {
        airfoil: 'sd7037-il', span: 1500, root_chord: 180, tip_chord: 110, sweep: 20, dihedral: 4, twist: -2, x: 130, z: 22,
        structure: { mode: 'shell', wall: 0.8, rib_spacing: 70, rib_t: 0.8 }, spars: [{ pos: 0.27, d: 6 }],
        ailerons: { on: true, hinge: 0.78, start: 0.55, end: 0.9, gap: 0.8 },
      },
      htail: { span: 340, root_chord: 85, tip_chord: 60, sweep: 12, x: 820, z: 6 },
      vtail: { height: 150, root_chord: 120, tip_chord: 65, sweep: 45, x: 805, z: 18 },
      fuselage: { length: 950, width: 54, height: 62, nose: 110, tail_w: 14, tail_h: 18, round: 0.75, wall: 1.0, hatch: { on: true, x0: 30, len: 110 } },
      cuts: { wing: [188, 375, 563], htail: [], vtail: [], fuselage: [190, 380, 570, 760] },
      mass: { target_g: 650 },
    },
  },
  {
    id: 'sport', name: 'Ala baja deportivo 0,9 m', icon: '✈',
    desc: 'Más rápido y ágil, para cuando ya sabes volar. Ala baja con poco diedro, perfil NACA 2412.',
    patch: {
      name: 'Deportivo ala baja',
      wing: {
        airfoil: 'naca2412-il', span: 900, root_chord: 200, tip_chord: 150, sweep: 15, dihedral: 2, twist: -1, x: 150, z: -22,
        structure: { mode: 'shell', wall: 0.8, rib_spacing: 70, rib_t: 0.8 }, spars: [{ pos: 0.25, d: 6 }],
        ailerons: { on: true, hinge: 0.74, start: 0.35, end: 0.95, gap: 0.8 },
      },
      htail: { span: 320, root_chord: 100, tip_chord: 75, sweep: 15, x: 600, z: 8 },
      vtail: { height: 130, root_chord: 110, tip_chord: 65, sweep: 40, x: 590, z: 20 },
      fuselage: { length: 720, width: 72, height: 82, nose: 130, tail_w: 18, tail_h: 24, round: 0.5, hatch: { on: true, x0: 40, len: 120 } },
      cuts: { wing: [150, 300], htail: [], vtail: [], fuselage: [180, 360, 540] },
      mass: { target_g: 850 },
    },
  },
  {
    id: 'fw09', name: 'Ala volante 0,9 m (principiante)', icon: '🔺',
    desc: 'Tipo Zagi: sin cola, motor detrás (empujador) y perfil MH 45 con reflex. Robusta y fácil de imprimir.',
    patch: {
      type: 'flying_wing', name: 'Ala volante 0,9 m',
      wing: {
        airfoil: 'mh45-il', tip_airfoil: null, span: 900, root_chord: 220, tip_chord: 130, sweep: 180, dihedral: 0, twist: -2.0, twist_auto: true,
        x: 60, z: 0, kink: { on: false, y: 90, chord: 205, sweep: 30 },
        structure: { mode: 'shell', wall: 1.0, rib_spacing: 50, rib_t: 1.0, rib_stations: null }, spars: [{ pos: 0.27, d: 6, end: 0.9 }],
        joiner: { on: true, pos: 0.45, d: 6, len: 200 },
        ailerons: { on: false, hinge: 0.75, start: 0.45, end: 0.95, gap: 0.8 },
        elevons: { on: true, hinge: 0.78, chord_mm: null, start: 0.17, end: 0.96, gap: 0.8 },
      },
      winglets: { on: true, airfoil: 'naca:0008', height: 90, root_chord: 110, tip_chord: 55, sweep: 40, cant: 0, x_off: null, structure: { mode: 'solid' } },
      pod: { on: true, x: 10, length: 190, width: 60, height: 38, z: null, round: 0.7, wall: 1.0 },
      motor: { mount: 'pusher', prop_d: 127, len: 32, x_frac: 0.75, pattern: '16x19', shaft: 8 },
      tailless: { static_margin: 0.10, cl_design: 0.20 },
      htail: { on: false }, vtail: { on: false }, fuselage: { on: false },
      print: { bed: [220, 220, 250], joint: 'tenon', clear: 0.2, tenon_len: 12, pin_d: 3, material: 'lwpla', cg_mark: true },
      cuts: { wing: [150, 300], pod: [] },
      mass: { target_g: 500, battery_g: 150, battery_len: 70, motor_g: 35, servo_g: 9, rx_esc_g: 35 },
    },
  },
  {
    id: 'fw12', name: 'Velero ala volante 1,2 m', icon: '🦅',
    desc: 'Planeador sin cola y sin motor: perfil MH 60 en la raíz y MH 45 en la punta. Para lanzar a mano o en ladera.',
    patch: {
      type: 'flying_wing', name: 'Velero ala volante 1,2 m',
      wing: {
        airfoil: 'mh60-il', tip_airfoil: 'mh45-il', span: 1200, root_chord: 210, tip_chord: 120, sweep: 240, dihedral: 0, twist: -3.3, twist_auto: true,
        x: 60, z: 0, kink: { on: false, y: 90, chord: 205, sweep: 30 },
        structure: { mode: 'shell', wall: 1.0, rib_spacing: 50, rib_t: 1.0, rib_stations: null }, spars: [{ pos: 0.27, d: 8, end: 0.9 }],
        joiner: { on: true, pos: 0.45, d: 8, len: 180 },
        ailerons: { on: false, hinge: 0.75, start: 0.45, end: 0.95, gap: 0.8 },
        elevons: { on: true, hinge: 0.80, chord_mm: null, start: 0.12, end: 0.96, gap: 0.8 },
      },
      winglets: { on: true, airfoil: 'naca:0008', height: 100, root_chord: 100, tip_chord: 50, sweep: 50, cant: 0, x_off: null, structure: { mode: 'solid' } },
      pod: { on: true, x: 20, length: 170, width: 50, height: 32, z: null, round: 0.7, wall: 1.0 },
      motor: { mount: 'none', prop_d: 127, len: 32, x_frac: 0.75, pattern: '16x19', shaft: 8 },
      tailless: { static_margin: 0.10, cl_design: 0.30 },
      htail: { on: false }, vtail: { on: false }, fuselage: { on: false },
      print: { bed: [220, 220, 250], joint: 'tenon', clear: 0.2, tenon_len: 12, pin_d: 3, material: 'lwpla', cg_mark: true },
      cuts: { wing: [200, 400], pod: [] },
      mass: { target_g: 600, battery_g: 60, battery_len: 55, motor_g: 0, servo_g: 9, rx_esc_g: 15 },
    },
  },
];

export function fromTemplate(id) {
  const t = TEMPLATES.find((x) => x.id === id) || TEMPLATES[0], d = fillDefaults(mergeInto(clone(DEFAULT_DESIGN), t.patch));
  // aviones NUEVOS con cola (plantillas y galería): encajes repasados en el servidor. No va en DEFAULT_DESIGN: un avión guardado sin el campo conserva sus piezas
  if (d.type === 'classic') d.print.fit = 2;
  return d;
}

export function getPath(o, path) {
  return String(path).split('.').reduce((a, k) => (a == null ? undefined : a[k]), o);
}
export function setPath(o, path, v) {
  const ks = String(path).split('.');
  let a = o;
  for (let i = 0; i < ks.length - 1; i++) {
    const k = ks[i];
    if (a[k] == null || typeof a[k] !== 'object') a[k] = /^\d+$/.test(ks[i + 1]) ? [] : {};
    a = a[k];
  }
  a[ks[ks.length - 1]] = v;
  return o;
}

// ------------------------------------------------------------------ superficies (alas, cola horizontal, derivas)
// Claves del diseño (d[kind]); isOn(d, kind) dice cuáles están. wing = SIEMPRE el ala principal (contrato v3 §1.2).
export const SURF_KINDS = ['wing', 'wing2', 'wing3', 'htail', 'vtail'];
export const WING_KINDS = ['wing', 'wing2', 'wing3'];
export const KINDS = [...SURF_KINDS, 'fuselage'];
export const AXIS = { wing: 1, wing2: 1, wing3: 1, htail: 1, vtail: 2, fuselage: 0 };          // eje de los cortes: Y, Y, Y, Y, Z, X
export const KIND_LABEL = { wing: 'Ala', wing2: 'Segunda ala', wing3: 'Tercera ala', htail: 'Cola horizontal', vtail: 'Deriva', fuselage: 'Fuselaje' };
export const isWingKind = (kind) => kind === 'wing' || kind === 'wing2' || kind === 'wing3';

export const TAIL_TYPES = ['conventional', 't', 'cruciform', 'v', 'inv_v', 'twin', 'h', 'none'];
export const tailType = (d) => { const t = d && d.tail && d.tail.type; return !isFW(d) && TAIL_TYPES.includes(t) ? t : 'conventional'; };
export const isVTail = (d) => { const t = tailType(d); return t === 'v' || t === 'inv_v'; };
const tailOn = (d, k) => !!(d[k] && d[k].on);
// ¿hay dos derivas? (twin, h, o «none» con fins: 2)
export const twinFins = (d) => { const t = tailType(d); return t === 'twin' || t === 'h' || (t === 'none' && +d.tail.fins >= 1.5); };
// en un ala volante no hay cola ni fuselaje (se ignoran aunque digan on: true; anexo §1); la cola en V no lleva deriva y «none» no lleva cola horizontal
export function isOn(d, kind) {
  if (kind === 'wing') return true;
  if (kind === 'htail' && d.htail && isVTail(d)) return true;    // (la cola en V SON las dos mitades de htail)
  if (!(d[kind] && d[kind].on)) return false;
  if (isFW(d) && (kind === 'htail' || kind === 'vtail' || kind === 'fuselage' || kind === 'wing2' || kind === 'wing3')) return false;
  if (kind === 'htail') return tailType(d) !== 'none';
  if (kind === 'vtail') return !isVTail(d);
  return true;
}
export const surfKinds = (d) => SURF_KINDS.filter((k) => isOn(d, k));
export const wingKinds = (d) => WING_KINDS.filter((k) => isOn(d, k));
export const roleOf = (d, kind) => (kind === 'wing' ? 'main' : kind === 'wing2' ? (d.wing2 && d.wing2.role) || 'upper' : kind === 'wing3' ? (d.wing3 && d.wing3.role) || 'middle' : kind);
// alas que cuentan como «ala principal» (biplano, triplano, tándem: todas; canard: sólo la grande)
export const mainWings = (d) => wingKinds(d).filter((k) => roleOf(d, k) !== 'canard');
export function layoutOf(d) {
  if (isFW(d)) return 'tailless';
  const roles = wingKinds(d).slice(1).map((k) => roleOf(d, k));
  if (roles.includes('canard')) return 'canard';
  if (roles.includes('tandem')) return 'tandem';
  if (roles.length >= 2) return 'triplane';
  if (roles.length === 1) return 'biplane';
  return isOn(d, 'htail') ? 'conventional' : 'tailless';
}
// nombres de las piezas de una superficie: [derecha, izquierda, conjunto]
export function surfNames(d, kind) {
  if (kind === 'htail') return isVTail(d) ? ['Cola en V derecha', 'Cola en V izquierda', 'cola en V'] : ['Estabilizador derecho', 'Estabilizador izquierdo', 'estabilizador'];
  if (kind === 'vtail') return twinFins(d) ? ['Deriva derecha', 'Deriva izquierda', 'deriva'] : ['Deriva', 'Deriva', 'deriva'];
  const roles = wingKinds(d).slice(1).map((k) => roleOf(d, k));
  const L = kind !== 'wing' ? { upper: 'Ala superior', lower: 'Ala inferior', middle: 'Ala media', canard: 'Canard', tandem: 'Ala trasera' }[roleOf(d, kind)]
    : roles.includes('upper') ? 'Ala inferior' : roles.includes('lower') ? 'Ala superior' : roles.includes('tandem') ? 'Ala delantera' : 'Ala';
  return L === 'Canard' ? ['Canard derecho', 'Canard izquierdo', 'canard'] : [`${L} derecha`, `${L} izquierda`, L.toLowerCase()];
}
// nombre visible de una superficie según su papel
export function kindLabel(d, kind) {
  if (isWingKind(kind) && wingKinds(d).length > 1) { const n = surfNames(d, kind)[2]; return n === 'ala' ? 'Ala principal' : n[0].toUpperCase() + n.slice(1); }
  if (kind === 'htail' && isVTail(d)) return tailType(d) === 'v' ? 'Cola en V' : 'Cola en V invertida';
  if (kind === 'vtail' && twinFins(d)) return 'Derivas';
  return KIND_LABEL[kind] || kind;
}

// ---- forma en planta → nodos (contrato v3 §1.1)
const ELL_T = [0, 0.2, 0.4, 0.55, 0.7, 0.8, 0.88, 0.94, 0.975, 0.99, 1], ROUND_U = [0, 0.35, 0.6, 0.8, 0.93, 1];
export const ELL_TIP = 0.12;                                       // cuerda de la punta de un ala elíptica (fracción de la raíz), como el servidor
export const ellChord = (t) => Math.max(Math.sqrt(Math.max(0, 1 - t * t)), 0.22 - (0.22 - ELL_TIP) * Math.max(t - 0.975, 0) / 0.025);   // los últimos 2,5 % bajan rectos: punta redondeada, sin muñón
export const shapeOf = (s) => (s && ['panels', 'elliptic', 'delta'].includes(s.shape) ? s.shape : 'trap');
export const tipOf = (s) => (s && (s.tip === 'round' || s.tip === 'raked') && shapeOf(s) !== 'elliptic' ? s.tip : 'square');
export const PANEL_MAX = 5;
// paneles limpios (como el servidor): y acotada a [10, L − 10], ordenados, separados ≥ 10 mm y 5 como mucho.
// Lo que falte: dihedral = el del tramo anterior, x = sweep·y/L, chord = la lineal raíz-punta.
export function panelsOf(s, L) {
  const out = [], cr = +s.root_chord, ct = +s.tip_chord, sw = +s.sweep || 0, has = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(+v);
  const list = (Array.isArray(s.panels) ? s.panels : []).filter((p) => p && typeof p === 'object' && has(p.y)).map((p) => ({ p, y: clamp(+p.y, 10, L - 10) })).sort((a, b) => a.y - b.y);
  let dih = +s.dihedral || 0;
  for (const { p, y } of list) {
    if ((out.length && y - out[out.length - 1].y < 10) || out.length >= PANEL_MAX) continue;
    if (has(p.dihedral)) dih = clamp(+p.dihedral, -45, 60);
    out.push({ y, c: has(p.chord) ? clamp(+p.chord, 10, 1000) : cr + (ct - cr) * y / L, xo: has(p.x) ? +p.x : sw * y / L, dih });
  }
  return out;
}
// largo de la punta redondeada / en flecha (mm): el del contrato, sin comerse más del 90 % del último tramo
export function tipLen(s, L) {
  const tip = tipOf(s), ct = +s.tip_chord;
  if (tip === 'square') return 0;
  const P = shapeOf(s) === 'panels' ? panelsOf(s, L) : [], yi = P.length ? P[P.length - 1].y : 0;
  return Math.min(tip === 'round' ? Math.min(0.35 * ct, 0.2 * L) : Math.min(0.6 * ct, 0.25 * L), 0.9 * (L - yi));
}
function rawNodes(s, L) {
  const cr = +s.root_chord, sw = +s.sweep || 0, dih = +s.dihedral || 0, shape = shapeOf(s);
  let N;
  if (shape === 'elliptic') {
    const er = Number.isFinite(+s.ell_ref) && s.ell_ref != null ? +s.ell_ref : 0.3;
    return ELL_T.map((t) => { const c = cr * ellChord(t); return { y: t * L, c, xo: er * (cr - c) + sw * t, dih }; });
  }
  N = [{ y: 0, c: cr, xo: 0, dih }];
  if (shape === 'panels') N.push(...panelsOf(s, L));
  N.push({ y: L, c: +s.tip_chord, xo: sw, dih: N[N.length - 1].dih });
  const tip = tipOf(s), e = tipLen(s, L);
  if (tip === 'square' || !(e > 0.5)) return N;
  const lin = (y) => { let k = 1; while (k < N.length - 1 && y > N[k].y) k++; const a = N[k - 1], b = N[k], u = (y - a.y) / (b.y - a.y); return { y, c: a.c + (b.c - a.c) * u, xo: a.xo + (b.xo - a.xo) * u, dih: a.dih }; };
  const y0 = L - e, out = N.filter((n) => n.y < y0 - 1e-6), us = tip === 'round' ? ROUND_U : [0, 1];
  for (const u of us) {
    const q = lin(y0 + u * e);
    if (tip === 'round') { const c = q.c * (0.35 + 0.65 * Math.sqrt(Math.max(0, 1 - u * u))); out.push({ ...q, c, xo: q.xo + 0.4 * (q.c - c) }); }
    else out.push({ ...q, c: q.c * (1 - 0.5 * u), xo: q.xo + 0.5 * u * q.c });
  }
  return out;
}
// nodos de una superficie [{y, c, xo, dih, z}] raíz → punta (z = altura sobre la raíz). El quiebro del ala volante sale como un nodo más.
export function nodesOf(d, kind) {
  const s = d[kind];
  if (kind === 'vtail') return [{ y: 0, c: +s.root_chord, xo: 0, dih: 0, z: 0 }, { y: +s.height, c: +s.tip_chord, xo: +s.sweep || 0, dih: 0, z: 0 }];
  const L = +s.span / 2, k = kind === 'wing' ? kinkOf(d) : null;
  const N = k ? [{ y: 0, c: +s.root_chord, xo: 0, dih: +s.dihedral || 0 }, { y: k.y, c: k.c, xo: k.s, dih: +s.dihedral || 0 }, { y: L, c: +s.tip_chord, xo: +s.sweep || 0, dih: +s.dihedral || 0 }] : rawNodes(s, L);
  let z = 0;
  return N.map((n, i) => { if (i) z += Math.tan(N[i - 1].dih * D2R) * (n.y - N[i - 1].y); return { ...n, z }; });
}
// quiebros de diedro (cambio ≥ 1°): son cortes obligatorios
export function dihKinks(d, kind) {
  if (!isWingKind(kind) && kind !== 'htail') return [];
  if (shapeOf(d[kind]) !== 'panels' || isFW(d)) return [];
  const N = nodesOf(d, kind), out = [];
  for (let i = 1; i < N.length - 1; i++) if (Math.abs(N[i].dih - N[i - 1].dih) >= 1 - 1e-9) out.push(N[i].y);
  return out;
}

// ¿usa algo que no existía en v1/v2? (como aircraft.is_v3 del servidor)
export function isV3(d) {
  if (isFW(d)) return false;
  const T = d.tail || {}, f = d.fuselage || {}, kindOk = (k) => k == null || k === 'classic';
  if (tailType(d) !== 'conventional' || +T.ventral) return true;
  if (['wing2', 'wing3'].some((k) => d[k] && d[k].on)) return true;
  if (['wing', 'htail'].some((k) => shapeOf(d[k]) !== 'trap' || tipOf(d[k]) !== 'square' || +d[k].incidence)) return true;
  if (!kindOk(f.kind) || (Array.isArray(f.sections) && f.sections.length)) return true;
  if ((f.canopy && f.canopy.on) || (f.cowl && f.cowl.kind && f.cowl.kind !== 'none') || (f.booms && f.booms.on) || (d.struts && d.struts.on)) return true;
  return !!((d.engines && d.engines.layout && d.engines.layout !== 'nose') || (d.gear && d.gear.kind && d.gear.kind !== 'none'));
}

const incOf = (s) => clamp(+(s && s.incidence) || 0, -15, 15);
// alturas que manda el tipo de cola: T (encima de la deriva), cruz (a media altura) y H (derivas en las puntas del estabilizador)
export function tailZ(d, kind) {
  const t = tailType(d), h = d.htail, v = d.vtail, both = tailOn(d, 'htail') && tailOn(d, 'vtail');
  if (kind === 'htail') {
    if (both && t === 't') return +v.z + +v.height;
    if (both && t === 'cruciform') { const f = (+h.z - +v.z) / +v.height; return f >= 0.3 && f <= 0.7 ? +h.z : +v.z + 0.5 * +v.height; }
    return +h.z || 0;
  }
  if (both && t === 'h') { const N = nodesOf(d, 'htail'); return (+h.z || 0) + N[N.length - 1].z; }
  return +v.z || 0;
}
// separación de las dos derivas respecto del centro (como el servidor: con menos de 5 mm se ponen solas en un sitio razonable)
export function finY(d) {
  if (!twinFins(d)) return 0;
  const hOn = isOn(d, 'htail');
  if (tailType(d) === 'h' && hOn) return +d.htail.span / 2;
  const ty = twinY(d); if (ty) return ty;                          // dos cuerpos: una deriva en cada uno
  const y = clamp(+d.tail.fin_y || 0, 0, 3000);
  return y >= 5 ? y : Math.round((hOn ? 0.35 * +d.htail.span : 0.3 * +d.wing.span) * 10) / 10;
}
// cuánto baja la raíz de la deriva por debajo de su punto de unión
export function finDrop(d) {
  const T = d.tail || {}, v = d.vtail, dr = clamp(+T.ventral || 0, 0, 0.5) * +v.height;
  return tailType(d) === 'h' ? Math.max(dr, 0.06 * +d.htail.tip_chord + 2) : tailType(d) === 'conventional' && !d.tail ? 0 : dr;
}

/* Superficie lista para calcular. Marco PLANO (como siempre) + giro: incidencia (eje Y por el 25 % de la cuerda raíz), alabeo roll (eje X por la
   raíz) y desplazamiento y0. S.simple = superficie de v1/v2: usa EXACTAMENTE las fórmulas de antes. Todo es del lado derecho; mirror = espejo. */
export function surf(d, kind) {
  const s = d[kind], vertical = kind === 'vtail', wingLike = isWingKind(kind), fw = isFW(d);
  const S = {
    kind, vertical, L: vertical ? +s.height : +s.span / 2, cr: +s.root_chord, ct: +s.tip_chord, sweep: +s.sweep || 0,
    dih: vertical ? 0 : (+s.dihedral || 0), twist: vertical ? 0 : (+s.twist || 0), x: +s.x || 0, z: +s.z || 0, kink: null,
    inc: 0, roll: 0, y0: 0, zp: +s.z || 0, simple: true, nodes: null, twin: false,
  };
  const k = kind === 'wing' ? kinkOf(d) : null;                  // ala de dos tramos (anexo §2.1)
  if (k) S.kink = { t: k.y / S.L, c: k.c, s: k.s };
  if (fw) return S;
  if (vertical) {
    S.twin = twinFins(d);
    if (d.tail) {
      const drop = finDrop(d);
      S.zp = tailZ(d, 'vtail'); S.z = S.zp - drop; S.y0 = finY(d); S.drop = drop;
      if (S.twin) S.roll = -clamp(+d.tail.cant || 0, -30, 45);
      if (S.twin || S.roll) S.simple = false;
    }
    return S;
  }
  if (kind === 'htail') {
    if (d.tail) { S.z = S.zp = tailZ(d, 'htail'); if (isVTail(d)) S.roll = clamp(Number.isFinite(+d.tail.vangle) && d.tail.vangle != null ? +d.tail.vangle : 38, 10, 60) * (tailType(d) === 'v' ? 1 : -1); }
  }
  S.inc = incOf(s);
  if (shapeOf(s) === 'panels' || shapeOf(s) === 'elliptic' || tipOf(s) !== 'square') {
    S.nodes = nodesOf(d, kind);
    const e = S.nodes[S.nodes.length - 1];
    S.ct = e.c; S.sweep = e.xo;
  }
  if (S.inc || S.roll || S.nodes) S.simple = false;
  if (!wingLike && !S.simple) S.twist = 0;                       // (como el servidor: la torsión sólo existe en las alas)
  return S;
}
const segAt = (N, y) => { let k = 1; const n = N.length - 1; while (k < n && y > N[k].y) k++; return k; };
export const chordAt = (S, t) => {
  if (S.nodes) { const y = t * S.L, N = S.nodes, k = segAt(N, y), a = N[k - 1], b = N[k]; return a.c + (b.c - a.c) * (y - a.y) / (b.y - a.y); }
  const k = S.kink;
  if (!k) return S.cr + (S.ct - S.cr) * t;
  return t <= k.t ? S.cr + (k.c - S.cr) * (t / k.t) : k.c + (S.ct - k.c) * ((t - k.t) / (1 - k.t));
};
export const xleAt = (S, t) => {
  if (S.nodes) { const y = t * S.L, N = S.nodes, k = segAt(N, y), a = N[k - 1], b = N[k]; return S.x + a.xo + (b.xo - a.xo) * (y - a.y) / (b.y - a.y); }
  const k = S.kink;
  if (!k) return S.x + S.sweep * t;
  return t <= k.t ? S.x + k.s * (t / k.t) : S.x + k.s + (S.sweep - k.s) * ((t - k.t) / (1 - k.t));
};
// altura (marco plano) del eje de la sección a y mm de la raíz
export function baseZ(S, y) {
  if (!S.nodes) return S.z + y * Math.tan(S.dih * D2R);
  const N = S.nodes, k = segAt(N, y), a = N[k - 1];
  return S.z + a.z + (y - a.y) * Math.tan(a.dih * D2R);
}
export const dihAt = (S, y) => (S.nodes ? S.nodes[segAt(S.nodes, y) - 1].dih : S.dih);
// t de los nodos interiores (para que las mallas y las medidas pasen por ellos)
export const nodeTs = (S) => (S.nodes ? S.nodes.slice(1, -1).map((n) => n.y / S.L) : S.kink ? [S.kink.t] : []);

// del marco plano al mundo (lado derecho) y al revés
export function toWorld(S, X, Y, Z) {
  if (S.inc) { const a = S.inc * D2R, px = S.x + 0.25 * S.cr, dx = X - px, dz = Z - S.z, c = Math.cos(a), s = Math.sin(a); X = px + dx * c + dz * s; Z = S.z - dx * s + dz * c; }
  if (S.roll) { const a = S.roll * D2R, dz = Z - S.zp, c = Math.cos(a), s = Math.sin(a), y = Y; Y = y * c - dz * s; Z = S.zp + y * s + dz * c; }
  return [X, Y + S.y0, Z];
}
export function toFlat(S, p) {
  let [X, Y, Z] = p; Y -= S.y0;
  if (S.roll) { const a = -S.roll * D2R, dz = Z - S.zp, c = Math.cos(a), s = Math.sin(a), y = Y; Y = y * c - dz * s; Z = S.zp + y * s + dz * c; }
  if (S.inc) { const a = -S.inc * D2R, px = S.x + 0.25 * S.cr, dx = X - px, dz = Z - S.z, c = Math.cos(a), s = Math.sin(a); X = px + dx * c + dz * s; Z = S.z - dx * s + dz * c; }
  return [X, Y, Z];
}

/* FÓRMULA COMÚN (especificación). t ∈ [0,1] raíz → punta; (xa, za) = punto del perfil normalizado. mirror = lado izquierdo.
   secFrame prepara la sección una vez y devuelve (xa, za) → [X, Y, Z] (las mallas piden decenas de puntos por sección). */
export function secFrame(S, t, mirror = false) {
  const c = chordAt(S, t), xle = xleAt(S, t);
  if (S.vertical) {
    const h = S.z + t * S.L;
    if (S.simple) return (xa, za) => [xle + xa * c, za * c, h];
    return (xa, za) => { const p = toWorld(S, xle + xa * c, za * c, h); if (mirror) p[1] = -p[1]; return p; };
  }
  const y = t * S.L, zsec = baseZ(S, y), th = S.twist * t * D2R, ct = Math.cos(th), st = Math.sin(th), yy = mirror ? -y : y;
  if (S.simple) return (xa, za) => { const xc = (xa - 0.25) * c, zc = za * c; return [xle + 0.25 * c + xc * ct + zc * st, yy, zsec - xc * st + zc * ct]; };
  return (xa, za) => {
    const xc = (xa - 0.25) * c, zc = za * c, p = toWorld(S, xle + 0.25 * c + xc * ct + zc * st, y, zsec - xc * st + zc * ct);
    if (mirror) p[1] = -p[1];
    return p;
  };
}
export function surfPoint(S, t, xa, za, mirror = false) { return secFrame(S, t, mirror)(xa, za); }

/* v3: tramos rectos de un larguero (_spar_runs del servidor): [{sa, sb, A, B}] en el marco PLANO. Uno por tramo entre quiebros de diedro; en
   plantas curvas (elíptica, puntas redondas) el extremo se corre lo justo para que quepa y, si no cabe hasta la punta, acaba antes. */
/* Primer punto del larguero A→B (marco plano) que ya no toca el tubo que pasa por el centro de la cola: el escape de la turbina interior o el larguero
   de cola de una góndola (_spar_start del servidor). null = empieza en la raíz, como siempre */
function sparStart(d, kind, S, A, B, r) {
  if (kind !== 'htail' && kind !== 'vtail') return null;
  const T = edfData(d), P = T ? [[T.x - 8, +d.fuselage.length + 4, T.z, T.r_t + 1.5]] : [], W = (q) => (S.simple ? q : toWorld(S, q[0], q[1], q[2]));
  for (const b of boomLayout(d)) if (!b.twin) P.push([b.x0, b.x1 + 2, b.z, b.d / 2 + (+((d.print || {}).clear) || 0) / 2]);
  let k = 0; const at = (i) => [0, 1, 2].map((j) => A[j] + (B[j] - A[j]) * 0.6 * i / 399);
  for (const [xa, xb, z, rt] of P) {
    let first = -1, last = -1;
    for (let i = 0; i < 400; i++) { const q = W(at(i)); if (Math.hypot(q[0] - clamp(q[0], xa, xb), q[1], q[2] - z) < rt + r + 0.8) { if (first < 0) first = i; last = i; } }
    if (first >= 0 && first < 200) k = Math.max(k, last + 1);
  }
  return k ? at(Math.min(k, 399)) : null;
}
export function sparRuns(d, kind, sp, getAf) {
  const S0 = surf(d, kind), S = S0.simple ? S0 : { ...S0, inc: 0, roll: 0, y0: 0, simple: !S0.nodes && !S0.vertical }, L = S.L, clear = +((d.print || {}).clear) || 0, sk = sparKindOf(sp);
  const r = sk === 'printed' ? 0 : sk === 'strip' ? Math.max((+sp.d + clear) / 2, (+sp.h || 0) / 2) : ((+sp.d || 6) + clear) / 2, pos = clamp(+sp.pos || 0.28, 0.02, 0.98);
  const pt = (y, f) => { const t = clamp(y / L, 0, 1); return secFrame(S, t)(f, zAt(sectionRes(d, kind, t, getAf), f, 'mid')); };
  if (isStraight(d, kind, sp)) {                                  // recto: X constante, un solo tramo desde el centro (mandos.js)
    const G = sparLine(d, kind, sp, getAf), q = sparStart(d, kind, S0, G.A, G.B, r), sa = q ? q[1] : 0;
    return G.y - sa >= 15 ? [{ sa, sb: G.y, A: q || G.A, B: G.B, S: S0 }] : [];
  }
  const lim = [0, ...dihKinks(d, kind), clamp(sp.end == null ? 1 : +sp.end, 0.05, 1) * L], out = [];
  for (let i = 0; i < lim.length - 1; i++) {
    let a = lim[i], A; const b = lim[i + 1];
    if (b - a < 5) continue;
    A = pt(a, pos);
    if (a === 0) { const q = sparStart(d, kind, S0, A, pt(b, pos), r); if (q) { a = q[S0.vertical ? 2 : 1] - (S0.vertical ? S.z : 0); A = q; if (b - a < 15) continue; } }
    const fits = (B) => {
      let m = 1e9;
      for (let k = 0; k <= 14; k++) {
        const u = k / 14, X = A[0] + (B[0] - A[0]) * u, y = A[1] + (B[1] - A[1]) * u, Z = A[2] + (B[2] - A[2]) * u, t = clamp(y / L, 0, 1), c = chordAt(S, t), th = S.twist * t * D2R;
        const dx = X - xleAt(S, t) - 0.25 * c, dz = Z - baseZ(S, y), xl = dx * Math.cos(th) - dz * Math.sin(th) + 0.25 * c, zl = dx * Math.sin(th) + dz * Math.cos(th);
        if (!(xl > 0.03 * c && xl < 0.94 * c)) return -1;
        const R = sectionRes(d, kind, t, getAf);
        m = Math.min(m, zAt(R, xl / c, 'up') * c - zl, zl - zAt(R, xl / c, 'lo') * c);
      }
      return m;
    };
    const lev = twinY(d) && ['wing', 'htail'].includes(kind) && lim.length === 2 && !S.dih, at = (y, f) => (lev ? [A[0], y, A[2]] : pt(y, f));      // dos cuerpos: recto de lado a lado (Surf.level del servidor)
    let B = at(b, pos), sb = b;
    if (S.nodes && fits(B) < r + 0.7) {
      find: for (let k = 0; k < 25; k++) {
        const y = b + (a + 0.3 * (b - a) - b) * k / 24;
        for (const df of [0, 0.03, -0.03, 0.06, -0.06, 0.1, -0.1, 0.15, -0.15]) {
          const f = pos + df; if (!(f > 0.08 && f < 0.8) || (lev && df)) continue;
          const Q = at(y, f);
          if (fits(Q) >= r + 0.7) { sb = y; B = Q; break find; }
        }
      }
    }
    [sb, B] = sparStop(d, kind, A, B, a, sb, r, getAf);
    if (sb - a >= 15) out.push({ sa: a, sb, A, B, S: S0 });
  }
  return out;
}
const runMemo = new Map();
export function runsOf(d, kind, sp, getAf) {                       // (con caché: lo piden todas las piezas de la superficie)
  if (isStraight(d, kind, sp)) return sparRuns(d, kind, sp, getAf); // (el recto lleva su propia caché)
  const s = d[kind], key = JSON.stringify([kind, sp, s.airfoil, s.tip_airfoil, s.span, s.root_chord, s.tip_chord, s.sweep, s.dihedral, s.twist, s.x, s.z, s.shape, s.panels, s.ell_ref, s.tip, (d.print || {}).clear, isWingKind(kind) ? twinY(d) : [d.engines, d.fuselage, d.tail], s.controls, s.ailerons, s.elevator, (d.build || {}).method]);
  let m = runMemo.get(key);
  if (!m || m.af !== getAf(s.airfoil)) { m = { af: getAf(s.airfoil), v: sparRuns(d, kind, sp, getAf) }; if (runMemo.size > 60) runMemo.clear(); runMemo.set(key, m); }
  return m.v.map((r) => ({ ...r, S: surf(d, kind) }));
}
// punto de un tramo de larguero a la estación y, en el mundo
export function runAt(run, y, mirror = false) {
  const u = (y - run.sa) / Math.max(run.sb - run.sa, 1e-6), q = [0, 1, 2].map((k) => run.A[k] + (run.B[k] - run.A[k]) * u), p = run.S.simple ? q : toWorld(run.S, q[0], q[1], q[2]);
  return mirror ? [p[0], -p[1], p[2]] : p;
}

// copias que se dibujan y se imprimen de cada superficie: derecha e izquierda (alas, cola) o la deriva (una, o dos con twin / h)
export function instancesOf(d, kind) {
  if (kind === 'vtail' && !twinFins(d)) return [{ side: 0, mirror: false, tag: '' }];
  return [{ side: 1, mirror: false, tag: 'R' }, { side: -1, mirror: true, tag: 'L' }];
}

// perfil de la sección t (interpolado entre raíz y punta si la punta tiene otro perfil)
export function sectionRes(d, kind, t, getAf) {
  const s = d[kind], r = getAf(s.airfoil), tip = s.tip_airfoil;
  if (!tip || tip === s.airfoil) return r;
  return blendRes(r, getAf(tip), t);
}

export function normSide(side) {
  if (side === -1 || side === false) return 'lo';
  const s = String(side == null ? 'up' : side).toLowerCase();
  if (/^(lo|low|lower|bottom|intrad|abajo|inf|-)/.test(s)) return 'lo';
  if (/^(mid|media|camber|comb)/.test(s)) return 'mid';
  return 'up';
}

// punto 3D del perfil (para comparar con el servidor)
export function sectionPoint(d, kind, t, xa, side, getAf, mirror = false) {
  if (kind === 'fuselage') {
    const D = fuseDims(d, t), [y, z] = fusePoint(D, xa * D2R);
    return [t, mirror ? -y : y, z];
  }
  const S = surf(d, kind), res = sectionRes(d, kind, t, getAf);
  return surfPoint(S, t, xa, zAt(res, xa, normSide(side)), mirror);
}

// ------------------------------------------------------------------ fuselaje (secciones superelípticas)
// (igual que la clase Fus del servidor: X_te entre nose + 1 y length − 1)
export function fuseXte(d) {
  const f = d.fuselage;
  return Math.min(Math.max(+d.wing.x + +d.wing.root_chord, +f.nose + 1), +f.length - 1);
}
export function fuseDims(d, X) {
  if (bodyKind(d) !== 'classic') return bodyDims(d, X);          // tipos nuevos: secciones de la tabla (bodygeo.js, contrato v3 §1.4)
  const f = d.fuselage, w = +f.width, h = +f.height, nose = +f.nose, xte = fuseXte(d);
  X = clamp(X, 0, +f.length);
  let a, b;
  if (X <= nose && nose > 0) { const s = Math.sin(Math.PI / 2 * X / nose); a = (0.35 + 0.15 * s) * w; b = (0.35 + 0.15 * s) * h; }
  else if (X <= xte) { a = w / 2; b = h / 2; }
  else {
    const u = Math.min(1, (X - xte) / Math.max(1e-6, +f.length - xte));
    a = w / 2 + (+f.tail_w / 2 - w / 2) * u; b = h / 2 + (+f.tail_h / 2 - h / 2) * u;
  }
  const n = 2 + 8 * (1 - clamp(+f.round, 0, 1));
  return { a, b, zc: h / 2 - b, n, nt: n, nb: n, zt: h / 2, zb: h / 2 - 2 * b };
}
// X donde cambia la fórmula del fuselaje (para que las mallas pasen por ahí)
export const fuseBreaks = (d) => (bodyKind(d) !== 'classic' ? bodyBreaks(d) : [+d.fuselage.nose, fuseXte(d)]);
// |y/a|^n + |z/b|^n = 1 parametrizada con el ángulo phi
export function fusePoint(D, phi) {
  const c = Math.cos(phi), s = Math.sin(phi);
  if (D.sec) {                                                   // sección de los tipos nuevos: mitad de arriba y mitad de abajo desde el eje z = 0
    const e = 2 / (s >= 0 ? D.nt : D.nb), h = s >= 0 ? D.zt - D.zm : D.zm - D.zb;
    return [D.a * Math.sign(c) * Math.abs(c) ** e, D.zm + h * Math.sign(s) * Math.abs(s) ** e];
  }
  const e = 2 / D.n;
  return [D.a * Math.sign(c) * Math.abs(c) ** e, D.zc + D.b * Math.sign(s) * Math.abs(s) ** e];
}
// altura del techo de la sección en y (para la tapa)
export function fuseTopZ(D, y) {
  const r = Math.min(1, Math.abs(y) / D.a);
  if (D.sec) return D.zm + (D.zt - D.zm) * Math.pow(Math.max(0, 1 - r ** D.nt), 1 / D.nt);
  return D.zc + D.b * Math.pow(Math.max(0, 1 - r ** D.n), 1 / D.n);
}

// semiancho del fuselaje en (X, z); 0 si z queda fuera de la sección
export function fuseHalfW(d, X, z) {
  if (!isOn(d, 'fuselage') || X < 0 || X > +d.fuselage.length) return 0;
  const D = fuseDims(d, X), sec = !!D.sec, up = z >= D.zm, dz = sec ? z - D.zm : z - D.zc, h = sec ? (up ? D.zt - D.zm : D.zm - D.zb) : D.b, n = sec ? (up ? D.nt : D.nb) : D.n;
  const u = Math.abs(dz) / Math.max(1e-6, h);
  return u >= 1 ? 0 : D.a * (1 - u ** n) ** (1 / n);
}

// ------------------------------------------------------------------ datos de vuelo
const macOf = (lam, cr) => (2 / 3) * cr * (1 + lam + lam * lam) / (1 + lam);

export function stats(d) { return hold(d, () => { const st = stats0(d); return Object.assign(st, aeroStats(d, st)); }); }
// CG recomendado y MAC de referencia (para colocar el tren sin dar la vuelta por la holgura de la hélice)
export function cgMac(d) { const st = stats0(d), a = aeroStats(d, st, true); return { cg: a.cg_x ?? st.cg_x, mac: a.mac_ref }; }
function stats0(d) {
  if (isFW(d)) {                                                 // ala volante: CG = punto neutro − margen·MAC (anexo §5.1–5.2)
    const p = planform(d), SM = smOf(d), cg = p.np - SM * p.MAC;
    return {
      type: 'flying_wing', S_mm2: p.S, S_dm2: p.S_dm2, AR: p.AR, taper: p.lam, MAC: p.MAC, y_MAC: p.yMAC, x_le_MAC: p.xLeMac, np_x: p.np,
      static_margin: SM, cg_x: cg, cg_min: p.np - 0.12 * p.MAC, cg_max: p.np - 0.06 * p.MAC, cg_from_le: cg - +d.wing.x,
      loading: (+d.mass.target_g || 0) / p.S_dm2, target_g: +d.mass.target_g || 0, Vh: null, Vv: null,
      sweep_le_deg: p.phiLE, sweep_c4_deg: p.phi25,
    };
  }
  const w = d.wing, b = +w.span, cr = +w.root_chord, ct = +w.tip_chord;
  const S = b * (cr + ct) / 2, lam = ct / cr;
  const MAC = macOf(lam, cr), yMAC = (b / 6) * (1 + 2 * lam) / (1 + lam);
  const xLe = +w.x + (+w.sweep || 0) * yMAC / (b / 2);
  const q = xLe + 0.25 * MAC, Sdm2 = S / 1e4;
  const out = {
    S_mm2: S, S_dm2: Sdm2, AR: b * b / S, taper: lam, MAC, y_MAC: yMAC, x_le_MAC: xLe,
    cg_x: xLe + 0.28 * MAC, cg_min: xLe + 0.25 * MAC, cg_max: xLe + 0.33 * MAC, cg_from_le: xLe + 0.28 * MAC - +w.x,
    loading: (+d.mass.target_g || 0) / Sdm2, target_g: +d.mass.target_g || 0,
    Vh: null, Vv: null,
  };
  if (isOn(d, 'htail')) {
    const h = d.htail, l = +h.tip_chord / +h.root_chord, Sh = +h.span * (+h.root_chord + +h.tip_chord) / 2;
    const MACh = macOf(l, +h.root_chord), yh = (+h.span / 6) * (1 + 2 * l) / (1 + l), xh = +h.x + (+h.sweep || 0) * yh / (+h.span / 2);
    const lh = xh + 0.25 * MACh - q;
    Object.assign(out, { Sh_mm2: Sh, Sh_dm2: Sh / 1e4, MACh, y_MACh: yh, x_le_MACh: xh, lh, Vh: Sh * lh / (S * MAC) });
  }
  if (isOn(d, 'vtail')) {
    const v = d.vtail, l = +v.tip_chord / +v.root_chord, Sv = +v.height * (+v.root_chord + +v.tip_chord) / 2;
    const MACv = macOf(l, +v.root_chord), zv = (+v.height / 3) * (1 + 2 * l) / (1 + l), xv = +v.x + (+v.sweep || 0) * zv / +v.height;
    const lv = xv + 0.25 * MACv - q;
    Object.assign(out, { Sv_mm2: Sv, Sv_dm2: Sv / 1e4, MACv, z_MACv: zv, x_le_MACv: xv, lv, Vv: Sv * lv / (S * b) });
  }
  return out;
}


// ------------------------------------------------------------------ cortes y trozos
export function axisLen(d, kind) {
  return kind === 'fuselage' ? +d.fuselage.length : kind === 'vtail' ? +d.vtail.height : +d[kind].span / 2;
}
// v3 (surf_cuts del servidor): los del diseño a ≥ 8 mm de los extremos y a ≥ 16 mm de los obligatorios (quiebros de diedro; cruce de la deriva en cruz)
function cutsV3(d, kind, L) {
  let cuts = [];
  for (const v of ((d.cuts && d.cuts[kind]) || []).map(Number).filter((q) => Number.isFinite(q) && q >= 10 && q <= L - 10).map((q) => Math.round(q * 100) / 100).sort((a, b) => a - b)) if (!cuts.length || v - cuts[cuts.length - 1] >= 10) cuts.push(v);
  const must = dihKinks(d, kind).map((y) => Math.round(y * 1000) / 1000);
  if (kind === 'vtail') { const lk = tailLink(d); if (lk && lk.mode === 'through') must.push(Math.round(lk.s * 1000) / 1000); }
  for (const y of must) { cuts = cuts.filter((c) => Math.abs(c - y) >= 16 || must.includes(c)); if (!cuts.includes(y)) cuts.push(y); }
  return cuts.sort((a, b) => a - b);
}
/* Cómo se une la deriva a la superficie que cruza (tail_link del servidor): {host, mode: top|saddle|through|tip|inside, s: estación de la deriva
   (mm), sh: del anfitrión, th} o null. Sin perfil a mano se usa el espesor nominal (sólo decide el modo; la línea media se toma plana). */
export function tailLink(d) {
  if (!isOn(d, 'vtail')) return null;
  const v = surf(d, 'vtail'), type = tailType(d), kap = -v.roll * D2R, tk = (id) => { const m = /(\d\d)$/.exec(String(id || '').replace(/-il$/, '')); return m ? clamp(+m[1] / 100, 0.05, 0.2) : 0.09; };
  const tv = tk(d.vtail.airfoil) * chordAt(v, clamp((v.drop || 0) / v.L, 0, 1));
  for (const k of ['htail', 'wing', 'wing2', 'wing3']) {
    if (!isOn(d, k)) continue;
    const h = surf(d, k);
    if (h.roll) continue;
    const at = (y, xa) => secFrame(h, y / h.L)(xa, 0), Yt = at(h.L, 0.4)[1];
    if (v.y0 > Yt + tv / 2 + 1) continue;
    const y0 = at(0, 0.4)[1], sh = clamp((v.y0 - y0) / Math.max(Yt - y0, 1e-9) * h.L, 0, h.L);
    let s = 0.5 * v.L, f = 0.4;
    for (let i = 0; i < 6; i++) {
      const xm = xleAt(v, s / v.L) + 0.45 * chordAt(v, s / v.L);
      f = clamp((xm - at(sh, 0)[0]) / chordAt(h, sh / h.L), 0.02, 0.98);
      s = clamp((at(sh, f)[2] - (v.z + (v.drop || 0))) / Math.max(Math.cos(kap), 0.3) + (v.drop || 0), -200, v.L + 200);
    }
    const th = tk(d[k].airfoil) * chordAt(h, sh / h.L) * 10 * (0.2969 * Math.sqrt(f) - 0.126 * f - 0.3516 * f ** 2 + 0.2843 * f ** 3 - 0.1015 * f ** 4);      // (grosor donde cruza, no el mayor: thick_at del servidor)
    if (!(s > -th / 2 - 0.5 && s < v.L + th / 2 + 0.5)) continue;
    const sc = clamp(s, 0, v.L) / v.L, lo = Math.max(xleAt(v, sc), at(sh, 0)[0]), hi = Math.min(xleAt(v, sc) + chordAt(v, sc), at(sh, 1)[0]);
    if (hi - lo < 12) continue;
    let mode = k === 'htail' && v.y0 > 0 && v.y0 >= Yt - tv / 2 - 1 ? 'tip' : s >= v.L - th / 2 - 6 ? 'top' : s <= th / 2 + 6 ? 'saddle' : 'through';
    if (type === 'conventional' && v.y0 === 0) mode = 'inside';
    else if ((mode === 'saddle' || mode === 'through') && isOn(d, 'fuselage')) {
      const p = toWorld(v, (lo + hi) / 2, 0, v.z + Math.min(s + th / 2 + 3, v.L));
      if (Math.abs(Math.abs(p[1]) - twinY(d)) < fuseHalfW(d, p[0], p[2])) mode = 'inside';
    }
    return { host: k, mode, s, sh, th, x: [lo, hi] };
  }
  return null;
}
export function cutsOf(d, kind) {
  const L = axisLen(d, kind);
  if (kind === 'htail' && isOnePiece(d)) return [];
  if (kind !== 'fuselage' && isV3(d)) return cutsV3(d, kind, L);
  const k = kind === 'wing' ? kinkOf(d) : null;                  // el quiebro siempre es un corte (no sale en la lista)
  const arr = ((d.cuts && d.cuts[kind]) || []).map(Number).filter((v) => !k || Math.abs(v - k.y) >= 8).concat(k ? [k.y] : [])   // (como wing_cuts del servidor)
    .filter((v) => Number.isFinite(v) && v > 0.5 && v < L - 0.5).sort((a, b) => a - b);
  const out = [];
  for (const v of arr) if (!out.length || v - out[out.length - 1] > 0.5) out.push(v);
  return out;
}
export function segmentsOf(d, kind) {
  const pts = [0, ...cutsOf(d, kind), axisLen(d, kind)];
  return pts.slice(0, -1).map((a, i) => [a, pts[i + 1]]);
}
// posición del corte a partir de un punto 3D de la superficie
export function stationOf(d, kind, p) {
  if (kind === 'fuselage') return p[0];
  const S = surf(d, kind);
  if (!S.simple) { const q = toFlat(S, [p[0], S.vertical && !S.twin ? p[1] : Math.abs(p[1]), p[2]]); return S.vertical ? q[2] - S.z : Math.abs(q[1]); }
  if (kind === 'vtail') return p[2] - S.z;
  return Math.abs(p[1]);
}

// nombres como el servidor: «Ala derecha 1 (raíz)», «Deriva 2 (punta)», «Fuselaje 1 (morro)», «Alerón derecho 2»
export function segNames(base, n, ends = ['raíz', 'punta']) {
  if (n === 1) return [base];
  return Array.from({ length: n }, (_, j) => `${base} ${j + 1}` + (j === 0 ? ` (${ends[0]})` : j === n - 1 ? ` (${ends[1]})` : ''));
}
const CTRL = {
  wing: { group: 'aileron', label: 'Alerón' }, htail: { group: 'elevator', label: 'Elevador' }, vtail: { group: 'rudder', label: 'Timón de dirección' },
  elevon: { group: 'elevon', label: 'Elevón' },
};
// el elevador de un canard es un mando más de su lista (controls.js puede no conocer el tipo)
const ELEV_TYPE = { label: 'Elevador', plural: 'Elevadores', group: 'elevator', color: 0xf29a3b, te: true };
export const ctrlType = (t) => CTRL_TYPES[t] || (t === 'elevator' ? ELEV_TYPE : CTRL_TYPES.aileron);
// el diseño visto desde otra ala: los módulos de mandos trabajan siempre sobre «wing»
export const asWing = (d, kind) => (kind === 'wing' ? d : { ...d, wing: d[kind] });
export function wingControls(d, kind) {
  if (kind === 'wing' && !isV3(d)) return controlsOf(d);
  const raw = Array.isArray(d[kind].controls) ? d[kind].controls.filter((c) => c && typeof c === 'object') : null, list = controlsOf(asWing(d, kind));
  if (raw) list.forEach((c, i) => { const t = (raw[i] || {}).type; if (t === 'elevator' || (!CTRL_TYPES[t] && roleOf(d, kind) === 'canard')) c.type = 'elevator'; });
  return list;
}

// estaciones de las costillas de una superficie (Y > 0 en el ala y la cola, Z relativa en la deriva): la lista del usuario
// (structure.rib_stations) o automáticas cada rib_spacing. Las de los cortes las pone solas el servidor (no se listan).
export function ribStations(d, kind) {
  const s = d[kind], st = (s && s.structure) || {}, L = axisLen(d, kind);
  if (Array.isArray(st.rib_stations)) {
    const v = st.rib_stations.map(Number).filter((y) => Number.isFinite(y) && y > 0.5 && y < L - 0.5).sort((a, b) => a - b);
    return v.filter((y, i) => i === 0 || y - v[i - 1] > 0.5);
  }
  const rs = Math.max(5, +st.rib_spacing || 70), out = [];   // (misma regla que prevfeat.js: la última no se pega a la punta)
  for (let y = rs; y < L - rs * 0.3; y += rs) out.push(Math.round(y * 10) / 10);
  return out;
}

// largo extra por la espiga: sale de la pieza más cercana a la raíz / al morro (en la raíz va una «llave central» aparte)
export function tenonExtra(d, kind, i, n) {
  const P = d.print || {};
  return P.joint === 'tenon' && i < n - 1 ? (+P.tenon_len || 0) : 0;
}

function fitsRotated(p, q, X, Y) {
  for (let a = 1; a < 90; a++) {
    const r = a * D2R, c = Math.cos(r), s = Math.sin(r);
    if (p * c + q * s <= X && p * s + q * c <= Y) return true;
  }
  return false;
}
/* ¿cabe la caja dims en la cama? axes = ejes preferidos que quedan verticales (de pie sobre una cara de corte);
   si así no cabe se prueba tumbada (la orientación más plana primero), como hace el servidor.
   → {ok, diag (girada en la cama), flat (sólo cabe tumbada), up, size:[a, b, alto]} */
export function fitsBed(dims, bed, axes = [], diagOk = true) {
  const B = (bed || [220, 220, 250]).map(Number), pref = [].concat(axes).filter((k) => k >= 0);
  const others = (hI) => [0, 1, 2].filter((i) => i !== hI).map((i) => dims[i]);
  const tryUp = (hI) => {
    if (dims[hI] > B[2] + 1e-6) return null;
    const [p, q] = others(hI);
    if ((p <= B[0] && q <= B[1]) || (q <= B[0] && p <= B[1])) return { ok: true, diag: false, up: hI, size: [p, q, dims[hI]] };
    if (diagOk && fitsRotated(p, q, B[0], B[1])) return { ok: true, diag: true, up: hI, size: [p, q, dims[hI]] };
    return null;
  };
  for (const hI of pref) { const r = tryUp(hI); if (r) return { ...r, flat: false }; }
  const order = [0, 1, 2].sort((i, j) => dims[i] - dims[j]);
  for (const hI of order) { if (pref.includes(hI)) continue; const r = tryUp(hI); if (r) return { ...r, flat: pref.length > 0 }; }
  const hI = pref.length ? pref[0] : order[0];
  return { ok: false, diag: false, flat: false, up: hI, size: [...others(hI), dims[hI]] };
}

function stations(a, b, step, breaks = []) {
  const pts = [a, ...breaks.filter((x) => x > a + 1e-6 && x < b - 1e-6), b].sort((p, q) => p - q);
  const out = [];
  for (let k = 0; k < pts.length - 1; k++) {
    const p = pts[k], q = pts[k + 1], n = Math.max(1, Math.ceil((q - p) / step));
    for (let j = 0; j < n; j++) out.push(p + (q - p) * j / n);
  }
  out.push(b);
  return out;
}

// caja (ensamblado) de un trozo [a, b] a lo largo del eje de cortes, por muestreo de la superficie
export function segmentBox(d, kind, a, b, getAf) {
  const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
  const add = (p) => { for (let k = 0; k < 3; k++) { if (p[k] < mn[k]) mn[k] = p[k]; if (p[k] > mx[k]) mx[k] = p[k]; } };
  if (kind === 'fuselage') {
    for (const X of stations(a, b, 20, fuseBreaks(d))) {
      const D = fuseDims(d, X); add([X, -D.a, D.zc - D.b]); add([X, D.a, D.zc + D.b]);
    }
  } else {
    const S = surf(d, kind);
    // (marco plano: con roll o incidencia la pieza se imprime en su propia postura; su tamaño no cambia)
    const F = S.simple ? S : { ...S, inc: 0, roll: 0, y0: 0 };
    for (const y of stations(a, b, 40, S.nodes ? S.nodes.map((n) => n.y) : [])) {
      const t = clamp(y / S.L, 0, 1), res = sectionRes(d, kind, t, getAf), P = secFrame(F, t);
      for (let k = 0; k < res.xs.length; k += 2) { add(P(res.xs[k], res.up[k])); add(P(res.xs[k], res.lo[k])); }
      const k = res.xs.length - 1; add(P(1, res.up[k]));
    }
  }
  return { min: mn, max: mx, dims: mx.map((v, k) => v - mn[k]) };
}

// cortes de un ala con quiebros de diedro: en cada tramo recto, el menor número de trozos iguales que quepan de pie (null = no cabe)
function cutTramos(d, kind, ends, bed, getAf) {
  const out = [], ax = AXIS[kind], last = ends.length - 2;
  for (let q = 0; q <= last; q++) {
    const a = ends[q], b = ends[q + 1];
    let ok = null;
    for (let n = 1; n <= 20 && !ok; n++) {
      const pts = Array.from({ length: n + 1 }, (_, k) => (k === 0 ? a : k === n ? b : Math.round(a + (b - a) * k / n)));
      let good = true;
      for (let i = 0; i < n && good; i++) {
        const dims = segmentBox(d, kind, pts[i], pts[i + 1], getAf).dims.slice();
        dims[ax] += q === last && i === n - 1 ? 0 : tenonExtra(d, kind, 0, 2);
        const f = fitsBed(dims, bed, ax);
        good = f.ok && !f.flat;
      }
      if (good) ok = pts.slice(1, -1);
    }
    if (!ok) return null;
    out.push(...ok);
  }
  return out;
}

// «Cortar automático para mi impresora»: el menor número de trozos iguales que quepan DE PIE sobre su cara de corte
/* Fuselaje clásico: ¿el trozo [a, b] sale en dos mitades sueltas porque el ala lo atraviesa de punta a punta? Recorre el trozo por rebanadas: donde no
   hay ala el anillo une arriba y abajo; donde la hay quedan un arco encima (si el ala no asoma por el techo) y otro debajo. m: margen (mm) detrás y
   delante del ala. → null (una pieza) o {part, up: [x0, x1], lo: [x0, x1], cut(X, arriba)} con part = tamaño del trozo suelto entre el resto (up y lo: de dónde a dónde va cada mitad) */
export function fuseLoose(d, a, b, getAf, m = 0) {
  if (!isOn(d, 'fuselage') || bodyKind(d) !== 'classic' || isV3(d) || isFW(d)) return null;
  const P = d.print || {}, S = surf(d, 'wing'), Ln = +d.fuselage.length, cl = +P.clear || 0.2, e = b < Ln - 0.5 && P.joint === 'tenon' ? Math.min(Ln, b + (+P.tenon_len || 0)) : b;
  const n = Math.max(2, Math.ceil((e - a) / 3)), R = [];
  const at = (X, y) => {
    const t = clamp(y / S.L, 0, 1), c = chordAt(S, t), u = (X - xleAt(S, t)) / c; if (u < -(cl + m) / c || u > 1 + (cl + m) / c) return null;
    const r = sectionRes(d, 'wing', t, getAf), v = clamp(u, 0, 1); return [surfPoint(S, t, v, zAt(r, v, 'lo'))[2] - cl, surfPoint(S, t, v, zAt(r, v, 'up'))[2] + cl];
  };
  const G = [{ w: 0, x: [] }], add = (g, w, X, k) => { g.w += w; g.x.push([X, k]); };     // G[0]: lo que está unido por un anillo entero
  // plástico de una rebanada: perímetro del arco (entero, o por encima / por debajo de z) × grosor; junto al corte se suma el manguito (2 mm más)
  const wall = +d.fuselage.wall || 0.8, thick = (X) => (e > b && X > 2 * b - e ? (X > b ? 2.2 : wall + 2.2) / wall : 1);
  const arc = (D, z, k) => { let p = -Math.PI / 2, q = Math.PI / 2; for (let j = 0; j < 14; j++) { const h = (p + q) / 2; if (fusePoint(D, h)[1] < z) p = h; else q = h; } return 2 * Math.abs(fusePoint(D, p)[0]) + 2 * Math.max(0, k * ((k > 0 ? D.zc + D.b : D.zc - D.b) - z)); };
  let up = null, lo = null;                                                              // grupos abiertos en la rebanada anterior
  const join = (p, q) => { if (p && p !== q) { q.w += p.w; q.x.push(...p.x); p.w = 0; p.x = []; p.to = q; } }, of = (g) => { while (g && g.to) g = g.to; return g; };
  for (let k = 0; k <= n; k++) {
    const X = a + (e - a) * k / n, D = fuseDims(d, X), side = at(X, D.a), mid = at(X, 0) || side, top = D.zc + D.b, bot = D.zc - D.b, tk = thick(X), per = 4 * (D.a + D.b) * tk;
    if (!side) { const g = { w: per, x: [[X, 0]] }; join(of(up), g); join(of(lo), g); G.push(g); up = lo = g; continue; }
    const U = mid[1] < top - 0.3, B = mid[0] > bot + 0.3; let gu = of(up), gl = of(lo);
    if (U) { if (!gu) { gu = { w: 0, x: [] }; G.push(gu); } add(gu, tk * arc(D, side[1], 1), X, 1); up = gu; } else up = null;
    if (B) { if (!gl) { gl = { w: 0, x: [] }; G.push(gl); } add(gl, tk * arc(D, side[0], -1), X, -1); lo = gl; } else lo = null;
  }
  const Q = G.filter((g) => g.w > 0).sort((p, q) => q.w - p.w); if (Q.length < 2) return null;
  const run = (g) => { const x = g.x.map((v) => v[0]); return [Math.min(...x), Math.max(...x)]; }, only = (k) => Q[1].x.every((v) => v[1] === k), sg = only(1) ? 1 : only(-1) ? -1 : 0;
  return { part: Q[1].w / Q[0].w, up: sg ? run(Q[sg > 0 ? 1 : 0]) : null, lo: sg ? run(Q[sg > 0 ? 0 : 1]) : null, cut: (X, arriba) => { const q = at(X, fuseDims(d, X).a) || at(X, 0); return q && q[arriba ? 1 : 0]; } };
}
/* Cortes del fuselaje de un avión nuevo (print.fit): si un corte deja un trozo partido en dos por el ala, se corre lo justo para que cada trozo
   salga entero (a un anillo completo por delante o por detrás del ala) siempre que siga cabiendo en la cama. */
function clearOfWing(d, cs, bed, getAf) {
  const L = +d.fuselage.length, n = cs.length + 1, p = [0, ...cs, L], bad = (i, m) => { const q = fuseLoose(d, p[i], p[i + 1], getAf, m); return !!q && q.part > 0.08; };
  const fits = (i) => { const q = segmentBox(d, 'fuselage', p[i], p[i + 1], getAf).dims.slice(); q[0] += tenonExtra(d, 'fuselage', i, n); const f = fitsBed(q, bed, 0); return f.ok && !f.flat; };
  for (let i = 1; i < n; i++) {
    if (!bad(i - 1, 0)) continue;
    const p0 = p.slice(); let ok = false;
    for (const all of [false, true]) for (let k = 1; k <= 40 && !ok; k++) for (const s of [1, -1]) {        // sólo ese corte; si no basta, también los de delante, en proporción
      for (let j = all ? 1 : i; j <= i; j++) p[j] = Math.round(p0[j] + s * 3 * k * j / i);
      const J = Array.from({ length: all ? i + 1 : 2 }, (_, q) => i - q);
      if (J.every((j) => p[j + 1] - p[j] >= 40 && fits(j) && !bad(j, 4))) { ok = true; break; }
    }
    if (!ok) p.splice(0, p.length, ...p0);
  }
  return p.slice(1, -1);
}
export function autoCuts(d, getAf) {
  const bed = (d.print && d.print.bed) || [220, 220, 250];
  const cuts = {}, notes = [];
  for (const kind of KINDS) {
    if (!isOn(d, kind)) { if (d.cuts && d.cuts[kind] || !isWingKind(kind)) cuts[kind] = ((d.cuts && d.cuts[kind]) || []).slice(); continue; }
    const L = axisLen(d, kind), ax = AXIS[kind], ks = kind === 'fuselage' ? [] : dihKinks(d, kind);
    let found = null, crossBad = false;
    if (ks.length) {                                             // con quiebros de diedro: se reparte cada tramo recto por separado
      const R = cutTramos(d, kind, [0, ...ks, L], bed, getAf);
      if (R) { cuts[kind] = R; continue; }
      crossBad = true;
    }
    for (let n = 1; n <= 40 && !found && !crossBad; n++) {
      const cs = [];
      for (let k = 1; k < n; k++) cs.push(Math.round(L * k / n));
      const pts = [0, ...cs, L];
      let ok = true;
      for (let i = 0; i < n && ok; i++) {
        const dims = segmentBox(d, kind, pts[i], pts[i + 1], getAf).dims.slice();
        dims[ax] += tenonExtra(d, kind, i, n);
        const f = fitsBed(dims, bed, ax);
        if (!f.ok || f.flat) {
          ok = false;
          const cross = dims.slice(); cross[ax] = 1;
          const fc = fitsBed(cross, bed, ax);
          if (!fc.ok || fc.flat) crossBad = true;
        }
      }
      if (ok) found = kind === 'fuselage' && +(d.print || {}).fit === 2 ? clearOfWing(d, cs, bed, getAf) : cs;
    }
    if (!found) {
      const room = Math.max(20, +bed[2] - (+((d.print || {}).tenon_len) || 0));
      const n = Math.max(1, Math.ceil(L / room));
      found = [];
      for (let k = 1; k < n; k++) found.push(Math.round(L * k / n));
      notes.push(`${kindLabel(d, kind)}: su sección es más grande que la cama de tu impresora; aunque se corte no cabrá de pie. Reduce la cuerda o el ancho, o usa una impresora más grande.`);
    }
    cuts[kind] = found;
  }
  return { cuts, notes };
}

// ------------------------------------------------------------------ superficies de mando (mismas reglas que _ctrl_params del servidor)
function rootZRange(d, kind, getAf) {
  const r = sectionRing(d, kind, 0, getAf);
  let lo = Infinity, hi = -Infinity;
  for (const p of r) { if (p[2] < lo) lo = p[2]; if (p[2] > hi) hi = p[2]; }
  return [lo, hi];
}
// (ala: el primer mando del borde de fuga de ctrlList; cola: elevador / de dirección)
export function ctrlParams(d, kind, getAf) {
  if (isWingKind(kind)) return ctrlList(d, kind, getAf).find((c) => c.te) || null;
  const S = surf(d, kind), L = S.L, F = isOn(d, 'fuselage') ? d.fuselage : null;
  const Ln = F ? +F.length : 0;
  const c = kind === 'htail' ? d.htail.elevator : d.vtail.rudder;
  if (!c || !c.on) return null;
  if (isV3(d)) {                                                 // huelgos comprobados punto a punto (_ctrl_v3 del servidor)
    const gp = +c.gap || 0, hg = clamp(+c.hinge || 0.7, 0.4, 0.95), r = hold(d, () => ctrlRange(d, kind, S, hg, gp, 0, kind === 'htail' ? Math.min(L, twinY(d) || L) : L, getAf));      // (dos cuerpos: el elevador, sólo entre ellos)
    if (!r || r[1] - r[0] < 30) return null;
    return { sa: r[0] + (r[0] < 1 ? 1.2 * gp : 0), sb: r[1] >= L - 0.5 ? L : r[1], hinge: hg, gap: gp, group: CTRL[kind].group, label: kind === 'htail' && S.roll ? 'Timón en V' : CTRL[kind].label };
  }
  const g = +c.gap || 0, hinge = clamp(+c.hinge || 0.75, 0.05, 0.98), Xh = S.x + hinge * S.cr;
  const { group, label } = CTRL[kind];
  if (kind === 'htail') {
    let need = 0;
    const [zlo, zhi] = rootZRange(d, 'htail', getAf);
    if (F) { const D = fuseDims(d, Xh); if (zlo < D.zt && zhi > D.zb && Xh < Ln) need = Math.max(need, D.a); }
    if (isOn(d, 'vtail')) {
      const V = surf(d, 'vtail'), vx0 = V.x + Math.min(0, V.sweep), vx1 = V.x + Math.max(0, V.sweep) + Math.max(V.cr, V.ct);
      if (V.z < zhi && V.z + V.L > zlo && vx0 < S.x + S.cr && vx1 > Xh) {
        const r = sectionRes(d, 'vtail', 0, getAf);
        let th = 0; r.xs.forEach((_, k) => { th = Math.max(th, r.up[k] - r.lo[k]); });
        need = Math.max(need, th * V.cr / 2);
      }
    }
    const sa = need + 1.5 * g;
    if (L - sa < 30) return null;
    return { sa, sb: L, hinge, gap: g, group, label };
  }
  let need = 0, sb = L;
  if (F && Xh < Ln) { const top = fuseDims(d, Xh).zt; if (S.z < top) need = top - S.z; }
  if (isOn(d, 'htail')) {
    const Hs = surf(d, 'htail'), [hz0, hz1] = rootZRange(d, 'htail', getAf);
    const hx0 = Hs.x + Math.min(0, Hs.sweep), hx1 = Hs.x + Math.max(0, Hs.sweep) + Math.max(Hs.cr, Hs.ct);
    if (hx0 < S.x + 2 * S.sweep + S.ct && hx1 > Xh && hz1 > S.z && hz0 < S.z + L) {
      if (hz1 - S.z < L / 2) need = Math.max(need, hz1 - S.z);
      else sb = Math.min(sb, hz0 - S.z - g);
    }
  }
  const sa = need + 1.5 * g;
  if (sb - sa < 30) return null;
  return { sa, sb, hinge, gap: g, group, label };
}

// hasta dónde puede llegar un mando trasero (mm): las puntas redondeadas / en flecha y la elíptica no llevan mando (como el servidor)
function teLimit(d, kind, S) {
  const s = d[kind];
  return shapeOf(s) === 'elliptic' ? 0.94 * S.L : tipOf(s) !== 'square' ? S.L - tipLen(s, S.L) : S.L;
}
// caja y datos de una superficie para saber si un punto (mundo, lado derecho) cae dentro de ella engordada g mm (Surf.contains del servidor)
function container(d, kind, getAf) {
  const S = surf(d, kind), sec = new Map();
  const at = (y) => { const k = Math.round(y / 2); if (!sec.has(k)) { const t = clamp(2 * k / S.L, 0, 1); sec.set(k, { c: chordAt(S, t), x0: xleAt(S, t), r: sectionRes(d, kind, t, getAf), t }); } return sec.get(k); };
  return (p, g) => {
    const q = toFlat(S, p), y = S.vertical ? q[2] - S.z : q[1];
    if (y <= -g || y >= S.L + g) return false;
    const T = at(clamp(y, 0, S.L)), xl0 = q[0] - T.x0;
    if (xl0 < -g - 0.1 * T.c || xl0 > 1.1 * T.c + g) return false;
    let xl = xl0, zl = S.vertical ? q[1] : q[2] - baseZ(S, clamp(y, 0, S.L));
    if (!S.vertical && S.twist) { const th = S.twist * T.t * D2R, dx = xl0 - 0.25 * T.c, dz = zl; xl = dx * Math.cos(th) - dz * Math.sin(th) + 0.25 * T.c; zl = dx * Math.sin(th) + dz * Math.cos(th); }
    if (xl <= -g || xl >= T.c + g) return false;
    const f = clamp(xl / T.c, 0, 1);
    return zl > zAt(T.r, f, 'lo') * T.c - g && zl < zAt(T.r, f, 'up') * T.c + g;
  };
}
/* v3 (ctrl_range del servidor): tramo más largo de [sa, sb] donde el mando puede moverse ±25° sin tocar fuselaje, derivas, estabilizador ni la
   otra mitad de una cola en V, sin cruzar un quiebro de diedro ni pasar de la puntera. → [sa, sb] o null */
function ctrlRange(d, kind, S, hinge, gap, sa, sb, getAf) {
  sb = Math.min(sb, teLimit(d, kind, S));
  if (sb - sa < 5) return null;
  const n = Math.max(12, Math.trunc((sb - sa) / 1.5)), g = 1.5 * gap + 0.5, fus = isOn(d, 'fuselage');
  const others = surfKinds(d).filter((k) => k !== kind && !(isWingKind(k) && isWingKind(kind))).map((k) => container(d, k, getAf));
  const mid0 = (S.roll && !S.vertical) || (S.vertical && S.y0 > 0), A = [-25, 0, 25].map((q) => [Math.cos(q * D2R), Math.sin(q * D2R)]);
  const ys = Array.from({ length: n }, (_, i) => sa + (sb - sa) * i / (n - 1)), free = new Array(n);
  const TY = twinY(d), blocks = ctrlBlocks(d, kind, S), far = { W: fus ? +d.fuselage.width * 0.75 + g + 5 : 0, L: fus ? +d.fuselage.length : 0 };
  for (let i = 0; i < n; i++) {
    const s = ys[i], t = s / S.L, c = chordAt(S, t), r = sectionRes(d, kind, t, getAf), zh = zAt(r, hinge, 'mid'), P = secFrame(S, t);
    let bad = blocks.some(([a, b]) => s > a && s < b);
    for (const f of [0.05, 0.35, 0.7, 1]) {
      if (bad) break;
      const x = hinge + (1 - hinge) * f, dz = zAt(r, x, 'mid') - zh, q = x - hinge;
      for (const [ca, sn] of A) {
        const p = P(hinge + q * ca, zh + dz + q * sn);
        if (mid0 && p[1] < gap + 0.5) { bad = true; break; }
        if (fus && Math.abs(Math.abs(p[1]) - TY) < far.W && p[0] > -g && p[0] < far.L + g && inFuse(d, p, g)) { bad = true; break; }
        if (others.some((o) => o(p, g))) { bad = true; break; }
      }
    }
    free[i] = !bad;
  }
  const ks = dihKinks(d, kind), runs = [];
  let a = -1;
  const push = (i0, i1) => {
    const lim = [ys[i0], ...ks.filter((y) => y > ys[i0] && y < ys[i1]), ys[i1]];
    for (let q = 0; q < lim.length - 1; q++) { const u = lim[q] + (ks.includes(lim[q]) ? 1.5 + gap : 0), w = lim[q + 1] - (ks.includes(lim[q + 1]) ? 1.5 + gap : 0); if (w - u >= 5) runs.push([u, w]); }
  };
  for (let i = 0; i <= n; i++) { if (i < n && free[i]) { if (a < 0) a = i; } else if (a >= 0) { push(a, i - 1); a = -1; } }
  return runs.length ? runs.reduce((m, r) => (r[1] - r[0] > m[1] - m[0] ? r : m), runs[0]) : null;
}
// ¿el punto cae dentro del fuselaje engordado g mm?
function inFuse(d, p, g) {
  const D = fuseDims(d, clamp(p[0], 0.01, +d.fuselage.length - 0.01)), y = Math.abs(Math.abs(p[1]) - twinY(d)), up = p[2] >= (D.sec ? D.zm : D.zc);
  const h = D.sec ? (up ? D.zt - D.zm : D.zm - D.zb) : D.b, dz = Math.abs(p[2] - (D.sec ? D.zm : D.zc)), n = up ? D.nt : D.nb;
  return (y / (D.a + g)) ** n + (dz / (h + g)) ** n < 1;
}

/* Mandos de una superficie con su tramo real (mm desde la raíz): [{id, type, group, label, te, sa, sb, hinge, hingeAt, chord_mm, gap, servo}].
   Ala sin lista: alerones / elevones EXACTAMENTE como antes. Ala con wing.controls: como wing_controls del servidor (aircraft_ctx.py):
   fuera del fuselaje, sin solapes (traseros con traseros, spoilers con spoilers: el que va después se recorta a su mayor trozo libre,
   < 30 mm → no se hace) y el spoiler corrido para no chocar con largueros ni mandos. te = mando del borde de fuga (el spoiler no). */
// una bisagra es SIEMPRE recta: en plantas curvas o por paneles une los puntos a `hinge` de cuerda de los dos extremos del mando (hinge_fn del servidor). null = da igual
function straightHinge(S, sa, sb, hinge) {
  if (!S.nodes || S.nodes.length < 3 || sb - sa < 1) return null;
  const X = (y) => xleAt(S, y / S.L) + hinge * chordAt(S, y / S.L), a = X(sa), b = X(sb);
  return (t) => clamp((a + (b - a) * (t * S.L - sa) / (sb - sa) - xleAt(S, t)) / chordAt(S, t), 0.05, 0.98);
}
export function ctrlList(d, kind, getAf) { return isV3(d) ? hold(d, () => heldMemo(d, 'ctrl_' + kind, () => prepHinges(d, kind, ctrlList0(d, kind, getAf), getAf))) : prepHinges(d, kind, ctrlList0(d, kind, getAf), getAf); }
function ctrlList0(d, kind, getAf) {
  if (!isWingKind(kind)) {
    const c = ctrlParams(d, kind, getAf), src = kind === 'htail' ? d.htail.elevator : d.vtail.rudder;
    return c ? [{ ...c, id: c.group, type: c.group, te: true, chord_mm: null, hingeAt: isV3(d) ? straightHinge(surf(d, kind), c.sa, c.sb, c.hinge) : null, servo: tailServo(src), ...hingeOpts(src) }] : [];
  }
  const S = surf(d, kind), L = S.L, F = isOn(d, 'fuselage') ? d.fuselage : null, fw = isFW(d), mi = fw ? motorInfo(d) : null;
  const W = asWing(d, kind), v3 = isV3(d);                         // v3: huelgos y quiebros con ctrlRange (como el servidor)
  const out = [];
  let zr = null;
  const fuse = (sa, g, hinge) => {                               // como los alerones: que no empiece dentro del fuselaje
    if (!F) return sa;
    const D = fuseDims(d, S.x + hinge * S.cr);
    zr = zr || rootZRange(d, kind, getAf);
    return zr[0] < D.zt && zr[1] > D.zb && sa - g < D.a + g ? D.a + 1.5 * g : sa;
  };
  const mk = (c, sa, sb, extra = {}) => {
    const T = ctrlType(c.type), cmm = c.chord_mm && T.te ? c.chord_mm : null;
    return { id: c.id, type: c.type, group: T.group, label: T.label, te: T.te, sa, sb, hinge: c.hinge, gap: c.gap, chord_mm: cmm,
      hingeAt: cmm ? (t) => clamp(1 - cmm / chordAt(S, t), 0.05, 0.98) : v3 && T.te ? straightHinge(S, sa, sb, c.hinge) : null, servo: c.servo, ...hingeOpts(c), ...extra };
  };
  const notch = (c, sa, sb) => (mi && ctrlType(c.type).te && sa < mi.notchY + c.gap ? Math.min(sb, mi.notchY + c.gap) : sa);   // hueco de la hélice (W12)
  if (!hasList(W)) {
    const c = controlsOf(W)[0];
    if (c && v3) { const r = ctrlRange(d, kind, S, c.hinge, c.gap, c.start * L, c.end * L, getAf); if (r && r[1] - r[0] >= 30) out.push(mk(c, r[0], r[1] >= L - 0.5 ? L : r[1])); return out; }
    if (!c) return out;
    if (fw) {                                                     // elevones (anexo §1.1, §2.1, §2.2)
      const es = elevonSpan(d);
      if (!es) return out;
      const sa = notch(c, es.sa, es.sb);
      if (es.sb - sa >= 30) out.push(mk(c, sa, es.sb));
    } else {
      const sa = fuse(c.start * L, c.gap, c.hinge), sb = c.end * L;
      if (sb - sa >= 30) out.push(mk(c, sa, sb));
    }
    return out;
  }
  const taken = { trail: [], spoiler: [] };
  for (const c of wingControls(d, kind)) {
    const T = taken[c.type === 'spoiler' ? 'spoiler' : 'trail'], z0 = v3 ? [c.start * L, c.end * L] : [fuse(c.start * L, c.gap, c.hinge), c.end * L];
    const [sa0, sb0] = !v3 ? z0 : c.type === 'spoiler' ? spoilerRange(d, kind, S, z0) : ctrlRange(d, kind, S, c.hinge, c.gap, z0[0], z0[1], getAf) || [0, 0];
    let segs = sb0 > sa0 ? [[sa0, sb0]] : [];
    for (const [a, b] of T) segs = segs.flatMap(([p, q]) => (b <= p || a >= q ? [[p, q]] : [...(a > p ? [[p, a]] : []), ...(b < q ? [[b, q]] : [])]));
    const free = segs.length ? segs.reduce((m, x) => (x[1] - x[0] > m[1] - m[0] ? x : m), segs[0]) : null;
    if (!free || free[1] - free[0] < 30) continue;
    T.push(free);
    const sa = notch(c, free[0], free[1]);
    if (free[1] - sa < 30) continue;
    out.push(mk(c, sa, free[1], { trimmed: Math.abs(free[0] - sa0) > 1e-6 || Math.abs(free[1] - sb0) > 1e-6, fused: !v3 && z0[0] > c.start * L + 1e-6, shortened: v3 && (sa0 > z0[0] + 4 || sb0 < z0[1] - 4) }));
  }
  for (const c of out) if (!c.te) fitSpoiler(d, kind, c, out, S, getAf);
  return out.filter((c) => !c.skip);
}
// servo de la cola (htail.elevator.servo / vtail.rudder.servo): sin objeto → apagado; con objeto, encendido salvo on: false
function tailServo(src) {
  const s = src && src.servo;
  if (!s || typeof s !== 'object') return null;
  return { on: s.on == null ? true : !!s.on, size: ['9g', '5g', 'mg90'].includes(s.size) ? s.size : '9g', at: clamp(+s.at >= 0 ? +s.at : 0.5, 0, 1), ...servoOpts(s) };
}
// v3: un spoiler empieza fuera del fuselaje, no pasa de la puntera ni cruza un quiebro de diedro
function spoilerRange(d, kind, S, [a, b]) {
  let ex = 0;
  if (isOn(d, 'fuselage')) for (let y = 0; y < Math.min(S.L, +d.fuselage.width + twinY(d)); y += 2) { const p = secFrame(S, y / S.L)(0.4, 0); if (inFuse(d, p, 1)) ex = y; }
  a = Math.max(a, ex + 3); b = Math.min(b, teLimit(d, kind, S));
  const lim = [a, ...dihKinks(d, kind).filter((y) => y > a && y < b), b];
  let k = 0; for (let i = 1; i < lim.length - 1; i++) if (lim[i + 1] - lim[i] > lim[k + 1] - lim[k]) k = i;
  return [lim[k] + (k ? 3 : 0), lim[k + 1] - (k < lim.length - 2 ? 3 : 0)];
}
// spoiler: borde delantero lo más cerca posible del pedido (0,20–0,60) sin chocar con un larguero ni con los mandos traseros (_fit_spoiler)
function fitSpoiler(d, kind, c, all, S, getAf) {
  const w = d[kind], trail = all.filter((o) => o.te), wall = +(w.structure || {}).wall || 0.8, clear = +(d.print || {}).clear || 0.2, L = S.L, g = c.gap, D = 1.6 + 0.3;
  const ok = (h) => {
    for (const s of [c.sa, (c.sa + c.sb) / 2, c.sb]) {
      const t = clamp(s / L, 0, 1), ch = chordAt(S, t), xb = (h + SPOILER_W) * ch + g / 2 + wall + 2, r = sectionRes(d, kind, t, getAf);
      for (const o of trail) if (o.sa - 5 <= s && s <= o.sb + 5 && xb > (o.hingeAt ? o.hingeAt(t) : o.hinge) * ch - o.gap / 2 - wall) return false;
      for (const sp of w.spars || []) {
        if (s > (sp.end == null ? 1 : +sp.end) * L + 3) continue;
        const pos = +sp.pos, xs = pos * ch;
        if (!(h * ch - g / 2 - wall - 6 < xs && xs < (h + SPOILER_W) * ch + g / 2 + wall + 6)) continue;
        const k = sparKindOf(sp);
        if (k === 'printed') return false;
        const top = zAt(r, pos, 'mid') * ch + (k === 'strip' ? (+sp.h || +sp.d) : +sp.d) / 2 + clear / 2 + 1.2;
        if (top > zAt(r, pos, 'up') * ch - D - wall - 0.3) return false;
      }
    }
    return true;
  };
  const h0 = c.hinge, cands = [...new Set(Array.from({ length: 81 }, (_, k) => Math.round(clamp(h0 + (k - 40) * 0.01, 0.2, 0.6) * 1000) / 1000))]
    .sort((a, b) => Math.abs(a - h0) - Math.abs(b - h0) || a - b);
  const h = cands.find(ok);
  if (h == null) { c.skip = true; return; }
  c.moved = Math.abs(h - h0) > 1e-6; c.hinge = h;
}

// separación de la «vista separada» (misma regla que el servidor: _piece(... explode) + _final_explode)
function finalExplode(group, e, nfus, kind, d) {
  const o = e.slice();
  if (SURF_KINDS.includes(kind) && isV3(d)) {                    // v3: cada superficie hacia su lado (_final_explode del servidor)
    const back = 40 * Math.max(nfus - 1, 0) + 40, t = tailType(d), role = isWingKind(kind) ? roleOf(d, kind) : '', roles = wingKinds(d).slice(1).map((k) => roleOf(d, k));
    if (kind === 'htail') { o[0] += back; o[2] += t === 't' ? 95 : 25; } else if (kind === 'vtail') { o[0] += back; o[2] += t === 't' ? 30 : 55; }
    else if (role === 'canard') { o[0] -= 40; o[2] += 20; } else if (role === 'upper' || (kind === 'wing' && roles.includes('lower'))) o[2] += 110;
    else if (role === 'lower' || (kind === 'wing' && roles.includes('upper'))) o[2] -= 70; else o[2] += role !== 'middle' ? 60 : 30;
    return o;
  }
  if (group === 'wing' || group === 'aileron' || group === 'elevon' || group === 'winglet' || group === 'flap' || group === 'flaperon' || group === 'spoiler') o[2] += 60;
  else if (group === 'htail' || group === 'elevator') { o[0] += 40 * Math.max(nfus - 1, 0) + 40; o[2] += 25; }
  else if (group === 'vtail' || group === 'rudder') { o[0] += 40 * Math.max(nfus - 1, 0) + 40; o[2] += 55; }
  return o;
}

// ------------------------------------------------------------------ mallas de vista previa
class MeshBuf {
  constructor(uv = false) { this.v = []; this.i = []; if (uv) this.uv = []; }   // uv: coordenadas de pintura (paint.js), sólo si el diseño lleva pintura
  get n() { return this.v.length / 3; }
  // filas de puntos (todas del mismo largo): quads entre filas/columnas vecinas
  grid(rows) {
    const base = this.n, R = rows.length, C = rows[0].length;
    for (const r of rows) for (const p of r) this.v.push(p[0], p[1], p[2]);
    if (this.uv) for (const r of rows) for (const p of r) this.uv.push(p[3] || 0, p[4] || 0, p[5] || 0);
    for (let r = 0; r < R - 1; r++) for (let c = 0; c < C - 1; c++) {
      const a = base + r * C + c, b = a + 1, e = a + C, f = e + 1;
      this.i.push(a, e, b, b, e, f);
    }
  }
  fan(center, ring) {
    const base = this.n;
    this.v.push(center[0], center[1], center[2]);
    for (const p of ring) this.v.push(p[0], p[1], p[2]);
    if (this.uv) for (const p of [center, ...ring]) this.uv.push(p[3] || 0, p[4] || 0, p[5] || 0);
    for (let k = 0; k < ring.length - 1; k++) this.i.push(base, base + 1 + k, base + 2 + k);
  }
  area() {
    const v = this.v, I = this.i; let s = 0;
    for (let k = 0; k < I.length; k += 3) {
      const a = I[k] * 3, b = I[k + 1] * 3, c = I[k + 2] * 3;
      const ux = v[b] - v[a], uy = v[b + 1] - v[a + 1], uz = v[b + 2] - v[a + 2];
      const wx = v[c] - v[a], wy = v[c + 1] - v[a + 1], wz = v[c + 2] - v[a + 2];
      s += Math.hypot(uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx) / 2;
    }
    return s;
  }
  box() {
    const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity], v = this.v;
    for (let k = 0; k < v.length; k += 3) for (let j = 0; j < 3; j++) { if (v[k + j] < mn[j]) mn[j] = v[k + j]; if (v[k + j] > mx[j]) mx[j] = v[k + j]; }
    return { min: mn, max: mx };
  }
}

// loft de un tramo [t0, t1] de superficie, entre las fracciones de cuerda loF(t)..hiF(t)
function surfLoft(buf, S, resAt, t0, t1, loF, hiF, mirror, step = 12, open = 0) {   // (12 mm entre secciones: vista previa más fina; open: 1 = sin tapa delante, 2 = sin tapa detrás ni en los extremos: los pone el canal del mando)
  const len = (t1 - t0) * S.L;
  if (len <= 1e-6) return null;
  const nst = Math.max(2, Math.ceil(len / step) + 1);
  let ts = Array.from({ length: nst }, (_, j) => t0 + (t1 - t0) * j / (nst - 1));
  if (S.nodes) {                                                 // planta con nodos: una sección en cada nodo (entre nodos, superficie reglada)
    const nt = nodeTs(S).filter((t) => t > t0 + 1e-6 && t < t1 - 1e-6), mn = 1.5 / S.L;
    if (nt.length) ts = ts.filter((t, j) => j === 0 || j === nst - 1 || nt.every((q) => Math.abs(q - t) > mn)).concat(nt).sort((a, b) => a - b);
  }
  const NS = ts.length;
  const los = ts.map(loF), his = ts.map(hiF);
  const loMax = Math.max(...los), hiMin = Math.min(...his);
  if (hiMin - loMax < 1e-3) return null;
  const inner = cosineXs().filter((x) => x > loMax + 1e-6 && x < hiMin - 1e-6);
  const U = [], Lw = [], secA = [];
  ts.forEach((t, j) => {
    const res = resAt(t), c = chordAt(S, t), xl = [los[j], ...inner, his[j]], P = secFrame(S, t, mirror);
    if (S.roll && !S.vertical && t <= 1e-9) {                    // cola en V: la raíz se corta en inglete, justo en el plano Y = 0
      const cut = (side) => xl.map((x) => { const q = secFrame({ ...S, inc: 0, roll: 0, y0: 0 }, 0)(x, zAt(res, x, side)), w = toWorld(S, q[0], (q[2] - S.zp) * Math.tan(S.roll * D2R), q[2]); return [w[0], 0, w[2]]; });
      U.push(cut('up')); Lw.push(cut('lo')); secA.push(areaBetween(res, los[j], his[j]) * c * c);
      return;
    }
    U.push(xl.map((x) => P(x, zAt(res, x, 'up'))));
    Lw.push(xl.map((x) => P(x, zAt(res, x, 'lo'))));
    if (buf.uv) xl.forEach((x, k) => { const a = U[U.length - 1][k], b = Lw[Lw.length - 1][k]; a[3] = b[3] = t; a[4] = b[4] = x; a[5] = 1; b[5] = -1; });
    secA.push(areaBetween(res, los[j], his[j]) * c * c);
  });
  let vol = 0;
  for (let j = 1; j < NS; j++) vol += (secA[j - 1] + secA[j]) / 2 * (ts[j] - ts[j - 1]) * S.L;
  const fullLE = los.every((v) => v <= 1e-9), fullTE = his.every((v) => v >= 1 - 1e-9), k = U[0].length - 1;
  if (fullLE) buf.grid(ts.map((_, j) => [...U[j].slice().reverse(), ...Lw[j].slice(1)]));
  else { buf.grid(U); buf.grid(Lw); if (!(open & 1)) buf.grid(ts.map((_, j) => [U[j][0], Lw[j][0]])); }
  if (!fullTE && !(open & 2)) buf.grid(ts.map((_, j) => [U[j][k], Lw[j][k]]));
  if (!(open & 2)) { buf.grid([U[0], Lw[0]]); buf.grid([U[NS - 1], Lw[NS - 1]]); }
  return { vol, meanA: secA.reduce((s, v) => s + v, 0) / NS, len, ts, ends: [0, NS - 1].map((j) => ({ t: ts[j], U: U[j], L: Lw[j], x: [los[j], ...inner, his[j]] })) };
}

// llave central (espiga doble que une las dos mitades en la raíz): perfil reducido entre −Lt y +Lt
function keyLoft(buf, d, kind, getAf, Lt) {
  const S = surf(d, kind), res = sectionRes(d, kind, 0, getAf), N = 24, xs = [];
  for (let k = 0; k < N; k++) xs.push(0.08 + (0.6 - 0.08) * k / (N - 1));
  const row = (y, sgn) => xs.map((xa) => {
    const zm = zAt(res, xa, 'mid'), h = (zAt(res, xa, 'up') - zAt(res, xa, 'lo')) / 2 * 0.55;
    return [S.x + xa * S.cr, y, S.z + Math.abs(y) * Math.tan(S.dih * D2R) + (zm + sgn * h) * S.cr];
  });
  // (con giro: cada mitad en el marco de su lado, unidas en el centro)
  const wrow = (y, sgn, sd) => xs.map((xa) => {
    const zm = zAt(res, xa, 'mid'), h = (zAt(res, xa, 'up') - zAt(res, xa, 'lo')) / 2 * 0.55;
    const p = toWorld(S, S.x + xa * S.cr, Math.abs(y), baseZ(S, Math.abs(y)) + (zm + sgn * h) * S.cr);
    return [p[0], sd * p[1], p[2]];
  });
  const ys = S.simple ? [-Lt, 0, Lt] : [-Lt, 0, 0, Lt], sd = [-1, -1, 1, 1], e = ys.length - 1;
  const U = ys.map((y, j) => (S.simple ? row(y, 1) : wrow(y, 1, sd[j]))), L = ys.map((y, j) => (S.simple ? row(y, -1) : wrow(y, -1, sd[j])));
  buf.grid(U); buf.grid(L);
  buf.grid(ys.map((_, j) => [U[j][0], L[j][0]])); buf.grid(ys.map((_, j) => [U[j][N - 1], L[j][N - 1]]));
  buf.grid([U[0], L[0]]); buf.grid([U[e], L[e]]);
  return areaBetween(res, 0.08, 0.6) * 0.55 * S.cr * S.cr * 2 * Lt;
}

function shellMass(st, area, vol, meanA, len, spars, clear, rho, main, nribs = null) {
  if (!st || st.mode !== 'shell') {                                    // macizo: como el servidor, 2 perímetros (0,8 mm) + 15 % de relleno
    const sh = Math.min(vol, area * 0.8);
    return (sh + 0.15 * Math.max(0, vol - sh)) * rho;
  }
  const wall = +st.wall || 1.2;
  const ribs = nribs != null ? nribs : Math.max(0, Math.floor(len / Math.max(5, +st.rib_spacing || 50)));
  let v = area * wall + ribs * meanA * (+st.rib_t || 1.2) * 0.75;
  if (main) for (const sp of spars || []) { const r = ((+sp.d || 0) + clear) / 2; v += Math.PI * ((r + 1.2) ** 2 - r * r) * len; }
  return Math.min(vol, v) * rho;
}

export function densityOf(d) { return ({ pla: 1.24, lwpla: 0.8, petg: 1.27 })[(d.print || {}).material] || 1.24; }

// medidas de una pieza de una superficie girada, en su propio marco (así se imprime)
function flatDims(S, v, left) {
  const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
  for (let k = 0; k < v.length; k += 3) {
    const q = toFlat(S, [v[k], left ? -v[k + 1] : v[k + 1], v[k + 2]]);
    for (let j = 0; j < 3; j++) { if (q[j] < mn[j]) mn[j] = q[j]; if (q[j] > mx[j]) mx[j] = q[j]; }
  }
  return mx.map((a, j) => a - mn[j]);
}

/* Vista previa completa. Devuelve {pieces, deco}:
   piece = {id, name, group, kind, side, seg:[a,b], explode:[x,y,z], mesh:{v,i}, box:{min,max}, dims, print_dims, fits, diag, flat, mass_g, area}
   deco  = adornos que no son piezas (cortafuegos). Ids y nombres como los del servidor. */
export function buildPreview(d, getAf) { return hold(d, () => preview(d, getAf)); }
function preview(d, getAf) {
  useAf(getAf);
  const pieces = [], deco = [], newBuf = () => new MeshBuf(!!d.paint);
  const P = d.print || {}, bed = P.bed || [220, 220, 250], clear = +P.clear || 0.2;
  const rho = densityOf(d) / 1000;
  const nfus = isOn(d, 'fuselage') ? segmentsOf(d, 'fuselage').length : 0;
  const finish = (pc, buf, axes, extra, ex, S = null) => {
    if (S && (S.roll || S.inc) && !/_key$/.test(pc.id)) {        // superficie girada: se separa a lo largo de su propia envergadura (como el servidor)
      const sg = pc.side < 0 ? -1 : 1, off = S.twin ? 25 : 0, o = toWorld(S, S.x, 0, S.zp), q = toWorld(S, S.x + ex[0], sg * ex[1] - off, S.zp + ex[2]);
      ex = [q[0] - o[0], sg * (q[1] - o[1] + off), q[2] - o[2]];
    }
    const box = buf.box(), dims = box.max.map((v, k) => v - box.min[k]), pd = S && !S.simple ? flatDims(S, buf.v, pc.side < 0) : dims.slice();
    const ax0 = [].concat(axes)[0];
    if (ax0 >= 0) pd[ax0] += extra;
    const f = fitsBed(pd, bed, axes, P.fit_diagonal !== false);
    Object.assign(pc, { mesh: buf.uv ? { v: buf.v, i: buf.i, uv: buf.uv } : { v: buf.v, i: buf.i }, box, dims, print_dims: f.size, fits: f.ok, diag: f.diag, flat: f.flat, area: buf.area(), explode: finalExplode(pc.group, ex, nfus, pc.kind, d) });
    pieces.push(pc);
    return pc;
  };
  // ala, cola horizontal y deriva: trozos fijos, mandos (varios, cada uno con su tipo), spoilers, llave central y los tipos de
  // refuerzo macizo / piel + costillas / esqueleto / geodésico (surfprev.js, anexo 3)
  const H = { newBuf, finish, surfLoft, shellMass, keyLoft, rho, clear, P };
  for (const kind of SURF_KINDS) if (isOn(d, kind)) previewSurface(d, kind, getAf, H);
  if (isOn(d, 'fuselage') && bodyKind(d) === 'classic') {
    const f = d.fuselage, segs = segmentsOf(d, 'fuselage'), n = segs.length, NP = 64, wall = +f.wall || 1.2;
    const brk = [+f.nose, fuseXte(d)];
    const names = segNames('Fuselaje', n, ['morro', 'cola']);
    const ringAt = (X) => {
      const D = fuseDims(d, X), ring = [];
      for (let k = 0; k <= NP; k++) { const [y, z] = fusePoint(D, -Math.PI / 2 + 2 * Math.PI * k / NP); ring.push([X, y, z]); }
      return { D, ring };
    };
    segs.forEach(([a, b], i) => {
      if (b - a < 0.5) return;
      const hv = +P.fit === 2 ? fuseLoose(d, a, b, getAf) : null;
      if (hv && hv.up && hv.part >= 0.12) {                         // el ala lo parte de punta a punta: dos mitades, como el servidor (_split_loose)
        for (const [q, tag, sg] of [['a', 'arriba del ala', 1], ['b', 'abajo del ala', -1]]) {
          const [u, v] = sg > 0 ? hv.up : hv.lo, B = new MeshBuf(), R = stations(u, Math.min(v, b), 8, brk).map((X) => {
            const D = fuseDims(d, X), z = hv.cut(X, sg > 0); let lo = -Math.PI / 2, hi = Math.PI / 2;
            if (z != null) for (let k = 0; k < 24; k++) { const m = (lo + hi) / 2; if (fusePoint(D, m)[1] < z) lo = m; else hi = m; } else lo = sg > 0 ? -Math.PI / 2 : Math.PI / 2;
            const t0 = sg > 0 ? lo : Math.PI - lo, t1 = sg > 0 ? Math.PI - lo : 2 * Math.PI + lo;      // arco de arriba o de abajo, entre los dos bordes del corte
            return Array.from({ length: NP + 1 }, (_, k) => { const [y, zz] = fusePoint(D, t0 + (t1 - t0) * k / NP); return [X, y, zz]; });
          });
          B.grid(R);
          const pc = { id: `fus_${i + 1}${q}`, name: `${names[i]}, ${tag}`, group: 'fuselage', kind: 'fuselage', side: 0, seg: [a, b], index: i, count: n, half: sg,
            notes: ['El ala pasa entera por aquí: este trozo de fuselaje va en dos mitades que se pegan al ala y a los trozos vecinos.'] };
          finish(pc, B, 0, tenonExtra(d, 'fuselage', i, n), [40 * i, 0, 18 * sg]); pc.mass_g = pc.area * wall * rho;
        }
        return;
      }
      const buf = new MeshBuf(), xs = stations(a, b, 15, brk), rings = xs.map(ringAt);
      buf.grid(rings.map((r) => r.ring));
      const r0 = rings[0], r1 = rings[rings.length - 1];
      buf.fan([a, 0, r0.D.zc], r0.ring); buf.fan([b, 0, r1.D.zc], r1.ring);
      const pc = { id: `fus_${i + 1}`, name: names[i], group: 'fuselage', kind: 'fuselage', side: 0, seg: [a, b], index: i, count: n };
      finish(pc, buf, 0, tenonExtra(d, 'fuselage', i, n), [40 * i, 0, 0]);
      let m = pc.area * wall * rho;
      if (i === 0 && f.firewall && f.firewall.on) m += Math.PI * r0.D.a * r0.D.b * 3 * rho;
      pc.mass_g = m;
    });
    // cortafuegos (adorno): placa oscura con los agujeros del motor
    if (f.firewall && f.firewall.on) {
      const { D, ring } = ringAt(0), buf = new MeshBuf();
      buf.fan([-0.6, 0, D.zc], ring.map((p) => [-0.6, p[1] * 0.97, D.zc + (p[2] - D.zc) * 0.97]));
      const m = String(f.firewall.pattern || '16x19').match(/(\d+(?:\.\d+)?)\D+(\d+(?:\.\d+)?)/) || [0, 16, 19];
      const holes = [[+m[1] / 2, 0], [-m[1] / 2, 0], [0, +m[2] / 2], [0, -m[2] / 2]].map(([y, z]) => ({ y, z: D.zc + z, r: 1.6 }));
      holes.push({ y: 0, z: D.zc, r: (+f.firewall.shaft || 8) / 2 });
      const circles = holes.map((h) => Array.from({ length: 25 }, (_, k) => [-1.0, h.y + h.r * Math.cos(k / 24 * 2 * Math.PI), h.z + h.r * Math.sin(k / 24 * 2 * Math.PI)]));
      deco.push({ kind: 'firewall', mesh: { v: buf.v, i: buf.i }, lines: circles });
    }
    // tapa de batería: parche del techo
    if (f.hatch && f.hatch.on) {
      const x0 = clamp(+f.hatch.x0 || 0, 0, +f.length), x1 = clamp(x0 + (+f.hatch.len || 0), 0, +f.length);
      if (x1 - x0 > 5) {
        const buf = new MeshBuf(), NU = 16;
        const rows = stations(x0, x1, 10, brk).map((X) => {
          const D = fuseDims(d, X), row = [];
          for (let k = 0; k <= NU; k++) { const y = (-1 + 2 * k / NU) * 0.6 * D.a; row.push([X, y, fuseTopZ(D, y) + 0.6]); }
          return row;
        });
        buf.grid(rows);
        let kseg = 0;
        segs.forEach(([a], i) => { if (a <= x0) kseg = i; });
        const pc = { id: 'hatch', name: 'Tapa de batería', group: 'hatch', kind: 'fuselage', side: 0, seg: [x0, x1], index: 0, count: 1 };
        finish(pc, buf, 2, 0, [40 * kseg, 0, 45]);
        pc.mass_g = pc.area * wall * rho;
      }
    }
  }
  // ala volante: derivas de punta, cápsula y bancada del motor (fwgeom.js)
  if (isFW(d)) fwParts(d, getAf, { newBuf, finish, rho, deco, nWing: segmentsOf(d, 'wing').length });
  // fuselajes nuevos, cabina, carenado, góndolas, montantes, tren, flotadores, largueros de cola, hélices (bodygeo.js)
  else bodyPieces(d, getAf, { newBuf, finish, rho, deco, pieces, nfus, P, clear });
  let ground = isFW(d) ? null : groundOf(d, getAf);
  if (ground != null) for (const p of pieces) ground = Math.min(ground, p.box.min[2]);   // (p. ej. una cola en V invertida que cuelga más que el patín)
  if (ground != null) deco.push({ kind: 'ground', z: ground });   // el visor pone ahí el suelo y la sombra
  return { pieces, deco, ground };
}

// contorno de la sección en una estación de corte (anillo de puntos 3D)
export function sectionRing(d, kind, st, getAf, mirror = false) {
  if (kind === 'fuselage') {
    const D = fuseDims(d, st), ring = [];
    for (let k = 0; k <= 64; k++) { const [y, z] = fusePoint(D, 2 * Math.PI * k / 64); ring.push([st, y, z]); }
    return ring;
  }
  const S = surf(d, kind), t = clamp(st / S.L, 0, 1), res = sectionRes(d, kind, t, getAf), xs = res.xs, ring = [], P = secFrame(S, t, mirror);
  for (let k = xs.length - 1; k >= 0; k--) ring.push(P(xs[k], res.up[k]));
  for (let k = 1; k < xs.length; k++) ring.push(P(xs[k], res.lo[k]));
  return ring;
}
// marca del punto neutro para la vista 3D: lo que espera createFwMarks(view).set() de fwview.js (null en un avión v1/v2)
export function npMark(d, getAf, st = null) {
  if (!isV3(d)) return null;
  const s = st || stats(d); let z = -Infinity;
  for (const k of wingKinds(d)) for (const p of sectionRing(d, k, 0, getAf)) if (Math.abs(p[0] - s.np_x) < 0.6 * +d[k].root_chord) z = Math.max(z, p[2]);
  if (isOn(d, 'fuselage') && s.np_x < +d.fuselage.length) z = Math.max(z, fuseDims(d, Math.max(0, s.np_x)).zt);
  return { np: s.np_x, cg: s.cg_x, mac: s.MAC, zTop: Number.isFinite(z) ? z : +d.wing.z + 20, slot: null };
}
// aros de todos los cortes del avión (para dibujarlos encima de las piezas)
export function cutRings(d, getAf) {
  const out = [];
  for (const kind of KINDS) {
    if (!isOn(d, kind)) continue;
    const sides = kind === 'fuselage' ? [false] : instancesOf(d, kind).map((q) => q.mirror);
    const ty = kind === 'fuselage' ? twinY(d) : 0;                 // dos cuerpos: el corte de uno, en los dos
    for (const c of cutsOf(d, kind)) for (const m of sides) { const r = sectionRing(d, kind, c, getAf, m); if (ty) for (const s of [ty, -ty]) out.push(r.map((p) => [p[0], p[1] + s, p[2]])); else out.push(r); }
  }
  return out;
}

// ------------------------------------------------------------------ avisos rápidos para principiantes
export function checks(d, getAf, pieces = []) { return hold(d, () => checks0(d, getAf, pieces)); }
// avisos propios de un avión v3 (como v3_warnings del servidor), con «Arreglar» cuando hay una corrección clara
function checksV3(d, getAf, out) {
  const push = (o) => out.push(o), n0 = (v) => Math.round(v).toLocaleString('es-ES'), t = tailType(d), F = isOn(d, 'fuselage') ? d.fuselage : null, st = stats(d), up1 = (x) => x[0].toUpperCase() + x.slice(1);
  const B = bodyOf(d), booms = !!(B.fuselage.booms && B.fuselage.booms.on) || B.kind === 'pod_boom', struts = !!(B.struts && B.struts.on), link = tailLink(d);
  const touches = (k) => {
    const S = surf(d, k), lim = Math.min(S.L, Math.max(+F.width, +F.height) * 1.6 + 20 + twinY(d));
    for (let y = 0; y <= lim; y += 3) { const t2 = y / S.L, r = sectionRes(d, k, t2, getAf), P = secFrame(S, t2); for (const xa of [0.05, 0.2, 0.4, 0.6, 0.8, 0.97]) for (const sd of ['up', 'lo']) { const p = P(xa, zAt(r, xa, sd)); if (p[0] > 0 && p[0] < +F.length && inFuse(d, p, 1)) return true; } }
    return false;
  };
  if (F) for (const k of surfKinds(d)) {
    if (touches(k)) continue;
    const lab = surfNames(d, k)[0].replace(/ derech[oa]$/, '');
    if (isWingKind(k)) { if (!struts && !booms) push({ lvl: 'warn', id: 'V1', msg: `${lab}: no toca el cuerpo y no hay montantes que la sujeten. Activa los montantes o cambia su altura (Z).`, fix: { label: 'Poner montantes', set: { 'struts.on': true, 'struts.cabane': true } } }); }
    else if (!booms && !(link && (k === 'vtail' || link.host === k))) push({ lvl: 'warn', id: 'V2', msg: `${lab}: no toca el cuerpo ni otra superficie: ajusta su posición X / Z.` });
  }
  if (['t', 'cruciform', 'h'].includes(t) && isOn(d, 'vtail') && isOn(d, 'htail') && (!link || link.host !== 'htail')) {
    const V = surf(d, 'vtail'), at = t === 't' ? 1 : t === 'h' ? 0.3 : 0.5;
    push({ lvl: 'warn', id: 'V3', msg: 'El estabilizador no coincide con la deriva: muévelo en X hasta que quede encima de ella.', fix: { label: 'Alinear la cola', set: { 'htail.x': Math.round(xleAt(V, at) + 0.5 * chordAt(V, at) - 0.5 * +d.htail.root_chord) } } });
  }
  if (isOn(d, 'vtail') && twinFins(d) && !link && !booms && F && !touches('vtail')) push({ lvl: 'warn', id: 'V4', msg: 'Las derivas no se apoyan en nada: cambia su separación o su altura para que toquen el estabilizador, el ala o el cuerpo.' });
  const W = wingKinds(d).filter((k) => ['main', 'upper', 'lower', 'middle'].includes(roleOf(d, k))).sort((a, b) => +d[a].z - +d[b].z);
  for (let i = 1; i < W.length; i++) {
    const lo = d[W[i - 1]], hi = d[W[i]], gap = +hi.z - +lo.z, c = (+lo.root_chord + +hi.root_chord) / 2;
    if (gap >= 0.7 * c) continue;
    // arreglo: se recolocan todas a 0,85 cuerdas de su vecina, dejando quieta la principal
    const iw = W.indexOf('wing'), z = W.map((k) => +d[k].z), ch = (a, b) => 0.85 * (+d[W[a]].root_chord + +d[W[b]].root_chord) / 2, set = {};
    for (let q = iw + 1; q < W.length; q++) z[q] = Math.max(z[q], Math.ceil(z[q - 1] + ch(q, q - 1)));
    for (let q = iw - 1; q >= 0; q--) z[q] = Math.min(z[q], Math.floor(z[q + 1] - ch(q, q + 1)));
    W.forEach((k, q) => { if (z[q] !== +d[k].z) set[`${k}.z`] = z[q]; });
    push({ lvl: 'warn', id: 'V5', msg: `Las alas están muy juntas (${n0(gap)} mm): sepáralas al menos 0,7 cuerdas (${n0(0.7 * c)} mm) para que no se estorben.`, fix: { label: 'Separar las alas', set } });
    break;
  }
  if (t === 'none' && !wingKinds(d).some((k) => wingControls(d, k).some((c) => c.type === 'elevon' || c.type === 'elevator'))) {
    const canard = wingKinds(d).find((k) => roleOf(d, k) === 'canard'), a = d.wing.ailerons || {};
    push({ lvl: 'warn', id: 'V6', msg: 'Sin cola horizontal hace falta otro mando de cabeceo: pon elevones en el ala o un elevador en el canard.', fix: canard ? { label: 'Poner elevador en el canard', set: { [`${canard}.controls`]: [{ id: 'e1', type: 'elevator', start: 0.12, end: 0.95, hinge: 0.7, gap: 0.8 }] } }
      : { label: 'Poner elevones', set: { 'wing.controls': [{ id: 'c1', type: 'elevon', start: Math.min(+a.start || 0.2, 0.3), end: +a.end || 0.95, hinge: +a.hinge || 0.78, gap: +a.gap || 0.8 }] } } });
  }
  for (const k of surfKinds(d)) for (const c of ctrlList(d, k, getAf)) if (c.shortened) push({ lvl: 'info', id: 'V7', msg: `${up1(surfNames(d, k)[2])}: «${c.label}» se acortó (de ${n0(c.sa)} a ${n0(c.sb)} mm de la raíz) para que pueda moverse sin tocar otras piezas ni cruzar un quiebro del ala.` });
  for (const [k, v] of [['Vh', st.Vh], ['Vv', st.Vv]]) if (v != null && !(v > 0)) push({ lvl: 'warn', id: 'V8', msg: k === 'Vh' ? 'La cola horizontal queda por delante del centro del ala: el avión sería inestable. Muévela hacia atrás.' : 'La deriva queda por delante del centro del ala: el avión sería inestable de rumbo. Muévela hacia atrás.' });
  if (layoutOf(d) === 'canard' && st.vc != null && (st.vc < 0.2 || st.vc > 0.6)) push({ lvl: 'info', id: 'V9', msg: `El canard es ${st.vc < 0.2 ? 'pequeño' : 'grande'} para este avión (volumen ${st.vc.toLocaleString('es-ES', { maximumFractionDigits: 2 })}; lo normal es 0,2–0,6).` });
  bodyChecks(d, getAf, push, st);
}
function checks0(d, getAf, pieces) {
  useAf(getAf);
  const out = [], f = d.fuselage, w = d.wing, v3 = isV3(d);
  const warn = (msg) => out.push({ lvl: 'warn', msg }), info = (msg) => out.push({ lvl: 'info', msg });
  if (v3) checksV3(d, getAf, out);
  if (isOn(d, 'fuselage') && !v3) {
    if (+w.x + +w.root_chord > +f.length) warn('El ala termina detrás del final del cuerpo: alarga el cuerpo o adelanta el ala.');
    if (isOn(d, 'htail') && +d.htail.x + +d.htail.root_chord > +f.length + 15) warn('La cola horizontal sobresale por detrás del cuerpo (botón «Colocar la cola al final»).');
    if (isOn(d, 'vtail') && +d.vtail.x + +d.vtail.root_chord > +f.length + 15) warn('La deriva sobresale por detrás del cuerpo.');
    if (isOn(d, 'vtail') && +d.vtail.z > +f.height / 2 + 0.5) warn('La deriva no toca el cuerpo: baja su altura (Z) para que encaje en su ranura.');
    if (f.hatch && f.hatch.on && +f.hatch.x0 + +f.hatch.len > +f.length) warn('La tapa de batería se sale del cuerpo.');
    const [zlo, zhi] = rootZRange(d, 'wing', getAf), D = fuseDims(d, +w.x + +w.root_chord / 2);
    if (zlo > D.zt || zhi < D.zb) warn('El ala no toca el cuerpo: sube o baja el ala (altura) para que encaje en su asiento.');
  }
  if (+w.tip_chord > +w.root_chord) info('La punta del ala es más ancha que la raíz: es raro, normalmente la punta es igual o más estrecha.');
  // mandos del ala (lista wing.controls): solapes, mal puestos, demasiado cortos y servos que no caben (en el ala volante, tailless.js)
  if (!isFW(d)) for (const c of controlIssues(d)) (c.lvl === 'i' ? info : warn)(c.msg);
  const live = ctrlList(d, 'wing', getAf), okIds = new Set(live.map((c) => c.id));
  for (const c of live) {
    if (c.fused) info(`«${controlName(d, c.id)}» empezaba dentro del cuerpo: se acorta para que pueda moverse.`);
    if (c.moved) info(`«${controlName(d, c.id)}»: se corre al ${Math.round(c.hinge * 100)} % de la cuerda para no chocar con un larguero o un mando.`);
  }
  for (const r of resolveControls(d)) if (!r.dropped && !okIds.has(r.id)) warn(`«${controlName(d, r.id)}» queda demasiado corto (menos de 30 mm, o tapado por el cuerpo): no se generará.`);
  const n1 = (v) => (Math.round(v * 10) / 10).toLocaleString('es-ES');
  for (const kind of SURF_KINDS) {
    if (!isOn(d, kind)) continue;
    for (const g of servoReport(d, getAf, kind)) {
      if (g.puesto) continue;                                       // (de los puestos en «Servos y mandos» avisa esa pantalla)
      const who = kind === 'wing' ? `«${controlName(d, g.id)}»` : isWingKind(kind) ? `mando de «${kindLabel(d, kind)}»` : kind === 'htail' ? 'elevador' : 'timón de dirección';
      if (!g.ok) warn(`Servo de ${g.label} del ${who}: ${g.why === 'cortes' ? 'no hay sitio entre los cortes; mueve un corte o la posición del servo' : g.why === 'sitio' ? 'no cabe entre el larguero y la bisagra' : `el ala es demasiado fina (${n1(g.avail || 0)} mm de hueco)`}. No se hará su hueco.`);
      else if (!g.fits) info(`Servo de ${g.label} del ${who}: el hueco sólo puede tener ${n1(g.depth)} mm de hondo; el servo sobresaldrá ${n1(g.protrude)} mm por debajo (tápalo con una tapita o usa uno de 5 g).`);
    }
  }
  // ¿cabe el larguero? (misma regla que el servidor: espesor en la raíz y en la punta ≥ Ø + holgura + 1,6 mm)
  const clear = +(d.print || {}).clear || 0.2;
  for (const kind of ['wing', 'wing2', 'wing3', 'htail']) {
    if (!isOn(d, kind)) continue;
    const s = d[kind], hmin = Math.min(...ctrlList(d, kind, getAf).filter((c) => c.te).map((c) => c.hinge)), ctrl = Number.isFinite(hmin) ? { hinge: hmin } : null;
    for (const sp of s.spars || []) {
      const th = Math.min(...[0, 1].map((t) => { const r = sectionRes(d, kind, t, getAf); return (zAt(r, +sp.pos, 'up') - zAt(r, +sp.pos, 'lo')) * (t ? +s.tip_chord : +s.root_chord); })), curved = shapeOf(s) === 'elliptic' || tipOf(s) !== 'square';
      if (isStraight(d, kind, sp)) {
        const y = sparLine(d, kind, sp, getAf).y;
        if (y < 0.6 * surf(d, kind).L) info(`${kindLabel(d, kind)}: el larguero recto llega a ${Math.round(y)} mm de ${Math.round(surf(d, kind).L)}. Pon otro larguero inclinado para la parte de fuera.`);
        continue;
      }
      const round = ['tube', 'rod'].includes(sparKindOf(sp));          // la pletina (60 % del espesor) y la viga impresa siempre caben
      if (round && !curved && th < +sp.d + clear + 1.6 && !(kind === 'wing' && isFW(d))) warn(`${kindLabel(d, kind)}: el larguero de Ø${sp.d} mm casi no cabe en el perfil (espesor ${th.toFixed(1)} mm en la punta). Usa uno más fino o muévelo.`);
      if (ctrl && +sp.pos > ctrl.hinge - 0.06) warn(`${kindLabel(d, kind)}: el larguero al ${Math.round(sp.pos * 100)} % de la cuerda choca con la superficie de mando: muévelo hacia delante.`);
    }
  }
  // trozos demasiado pequeños
  for (const kind of KINDS) {
    if (!isOn(d, kind)) continue;
    const segs = segmentsOf(d, kind);
    if (segs.length > 1 && segs.some(([a, b]) => b - a < 25)) warn(`${kindLabel(d, kind)}: hay un trozo de menos de 25 mm; mueve o quita algún corte.`);
  }
  const bad = pieces.filter((p) => !p.fits);
  if (bad.length) warn(`${bad.length === 1 ? 'Una pieza no cabe' : bad.length + ' piezas no caben'} en tu impresora (en rojo). Usa «Cortar automático para mi impresora» o añade cortes.`);
  return out;
}
