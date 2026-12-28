// Taller de aviones RC v3 — cálculo automático de cualquier avión por partes: varias alas, colas en T/V/H, dobles derivas, canard, tándem, delta,
// góndolas, turbinas, pilones, largueros de cola, flotadores… (contrato v3 §5). Lo usa sizing.js cuando el diseño lleva algo de v3.
// Sin DOM ni three.js (se prueba con node). mm, g, grados. Los números de cada tipo están en data/types.json; aquí, las reglas.
//   FORMS, W2_DEF          formas de ala y alas extra que ofrece «Armar por partes»
//   applyPart(d, T, parte, valor)   pone una parte (campos que ELIGE el usuario; nunca medidas calculadas)
//   derive(w, T, ctx, auto)         calcula los grupos en AUTO partiendo de semillas fijas (función pura) → info por grupo
//   balance3(w, T, ctx, xw)         equilibrio con la batería: dónde va y si hace falta lastre
import { rodItems } from './mandos.js?v=1';
import {
  clone, clamp, stats as fullStats, isV3, autoCuts, fuseDims, fusePoint, isOn, isFW, surf, chordAt, xleAt, baseZ, nodesOf, wingKinds, roleOf, layoutOf, tailType, isVTail, twinFins, shapeOf, tipOf,
  cutsOf, tailZ, fitsBed, ctrlList, sparRuns, ellChord, dihKinks, segmentsOf, segmentBox, tenonExtra, axisLen, AXIS, kindLabel,
} from './geom.js?v=3';
import { bodyOf, propellers, nacelles, gearLayout, plateMass, plateHard, floatLayout, strutLayout, boomLayout, sponsons, sponsonMass, noseMotor, edfData, rowOf, mountSize, useAf, hold } from './bodygeo.js?v=1';
import { planOf, aeroStats, finNeed } from './aero.js?v=1';
import { afStats } from './airfoil.js?v=2';
import { mio, capacidad, busca, faltaSitio } from './tengo_mio.js?v=1';
import { canTwin, twinY, isNew } from './twin.js?v=1';

const R = (v, k = 1) => Math.round(v / k) * k;
const D2R = Math.PI / 180, tanD = (a) => Math.tan((+a || 0) * D2R);
// datos de vuelo sin la holgura de la hélice (que obliga a colocar todo el tren): lo único que hace falta para calcular medidas
const stats = (d) => hold(d, () => (isV3(d) ? aeroStats(d, {}, true) : fullStats(d)));
// dos cuerpos completos (fuselage.twin, twin.js): todo lo del cuerpo, dos veces
export const isTwin = (d) => !!(d.fuselage && d.fuselage.twin && twinY(d));
const tw = (d) => (isTwin(d) ? 2 : 1);
const has = (v) => v !== undefined && v !== null;
const RHO = { pla: 1.24, lwpla: 0.8, petg: 1.27 };
const SURFS = ['wing', 'wing2', 'wing3', 'htail', 'vtail'];
const linspace = (a, b, n) => Array.from({ length: n }, (_, k) => a + (b - a) * k / (n - 1));

// ================================================================== formas de ala
/* shape/tip = campos del diseño · lam estrechamiento · ref fracción de cuerda que queda recta (0 = borde de ataque recto) · phi flecha (°) ·
   dih diedro del primer tramo (si falta, el del tipo) · panels: y (fracción de semiala), c (cuerda / raíz), dih (°), phi (° de ese tramo) */
export const FORMS = {
  rect: { name: 'Recta', desc: 'Un rectángulo: la más fácil de imprimir. Suele perder fuerza primero en el centro.', lvl: 'g', shape: 'trap', tip: 'square', lam: 1, ref: 0 },
  round: { name: 'Recta redondeada', desc: 'Rectangular con las puntas redondas: aspecto clásico.', lvl: 'g', shape: 'trap', tip: 'round', lam: 1, ref: 0 },
  taper: { name: 'Trapecial', desc: 'Se estrecha hacia la punta: más ligera y eficiente.', lvl: 'g', shape: 'trap', tip: 'round', lam: 0.65, ref: 0.3 },
  elliptic: { name: 'Elíptica', desc: 'La curva de los cazas clásicos: preciosa y con poca resistencia.', lvl: 'y', shape: 'elliptic', tip: 'square', lam: 0.12, ref: 0.3 },
  swept: { name: 'En flecha', desc: 'Puntas hacia atrás, como los reactores.', lvl: 'y', shape: 'trap', tip: 'raked', lam: 0.5, ref: 0, phi: 25 },
  delta: { name: 'Delta', desc: 'Un triángulo: mucha ala en poco ancho. Lento, vuela con el morro muy alto.', lvl: 'y', shape: 'delta', tip: 'square', lam: 0.2, ref: 0, phi: 44 },
  cranked: { name: 'Doble flecha', desc: 'Ancha en la raíz y con quiebro: la de los aviones de pasajeros.', lvl: 'y', shape: 'panels', tip: 'raked', lam: 0.34, ref: 0, phi: 24, panels: [{ y: 0.32, c: 0.62 }] },
  poly: { name: 'Poliedro', desc: 'Las puntas suben: el avión se endereza solo. De motoveleros.', lvl: 'g', shape: 'panels', tip: 'round', lam: 0.6, ref: 0.3, dih: 2, panels: [{ y: 0.56, c: 0.92, dih: 8 }] },
  poly3: { name: 'Poliedro triple', desc: 'Tres tramos cada vez más finos y altos: de velero grande.', lvl: 'b', shape: 'panels', tip: 'raked', lam: 0.45, ref: 0.3, dih: 1, panels: [{ y: 0.42, c: 0.95, dih: 4 }, { y: 0.76, c: 0.76, dih: 8 }] },
  gull: { name: 'Gaviota', desc: 'Sube desde el cuerpo y luego sigue casi recta.', lvl: 'y', shape: 'panels', tip: 'round', lam: 0.62, ref: 0.3, dih: 15, panels: [{ y: 0.25, c: 0.96, dih: 1 }] },
  invgull: { name: 'Gaviota invertida', desc: 'Baja y luego sube: deja sitio a una hélice enorme con patas cortas.', lvl: 'r', shape: 'panels', tip: 'round', lam: 0.6, ref: 0.3, dih: -10, panels: [{ y: 0.27, c: 0.93, dih: 9 }] },
  crescent: { name: 'Media luna', desc: 'Cada tramo con menos flecha que el anterior: curva y elegante.', lvl: 'r', shape: 'panels', tip: 'raked', lam: 0.42, ref: 0, phi: 14, panels: [{ y: 0.34, c: 0.82, phi: 32 }, { y: 0.68, c: 0.62, phi: 22 }] },
  mid: { name: 'Recta en el centro', desc: 'Recta hasta pasar los dos cuerpos y estrecha en las puntas: los tubos van enteros de un cuerpo al otro.', lvl: 'y', shape: 'panels', tip: 'round', lam: 0.72, ref: 0.3, dih: 0, panels: [{ y: 0.33, c: 1 }] },
};
// («mid» sólo se ofrece con dos cuerpos: formsFor)
export const FORM_ORDER = ['rect', 'round', 'taper', 'elliptic', 'swept', 'delta', 'cranked', 'crescent', 'poly', 'poly3', 'gull', 'invgull'];
export const formsFor = (d) => (isTwin(d) ? ['mid', ...FORM_ORDER] : FORM_ORDER);
const gullForm = (id) => id === 'gull' || id === 'invgull';
// forma elegida (assist.form); si no está escrita, se deduce del ala
export function formIdOf(d, T) {
  const a = d.assist || {}, s = shapeOf(d.wing), ok = (id) => FORMS[id] && FORMS[id].shape === s;
  if (isTwin(d) && s === 'panels') return 'mid';
  if (ok(a.form) && a.form !== 'mid') return a.form;
  if (T && ok(T.wing_shape)) return T.wing_shape;
  if (s === 'panels') { const p = (d.wing.panels || [])[0] || {}, d0 = +d.wing.dihedral || 0; return d0 < -3 ? 'invgull' : d0 > 9 && +p.dihedral < 5 ? 'gull' : has(p.dihedral) && +p.dihedral > d0 + 1 ? 'poly' : 'cranked'; }
  if (s !== 'trap') return s;
  const cr = +d.wing.root_chord, ct = +d.wing.tip_chord, tip = tipOf(d.wing), phi = Math.atan(((+d.wing.sweep || 0) + 0.25 * (ct - cr)) / (+d.wing.span / 2)) / D2R;
  return phi > 12 ? 'swept' : ct / cr > 0.95 ? (tip === 'round' ? 'round' : 'rect') : 'taper';
}
const DELTA_AR = 2.4;
export function formNumbers(T, id, tailed = false, y1 = 0) {
  const F = FORMS[id] || FORMS.taper, own = T.wing_shape === id, tDelta = T.wing_shape === 'delta';
  const pick = (k, dflt) => (own && has(T[k]) ? T[k] : has(F[k]) ? F[k] : dflt);
  const AR = own ? T.AR : id === 'delta' ? DELTA_AR : tDelta ? 5.2 : id === 'swept' ? Math.min(T.AR, 5.4) : T.AR;
  const dih = own && has(T.dih) && !gullForm(id) ? T.dih : has(F.dih) ? F.dih : T.dih || 0;
  if (id === 'delta' && !own && tailed) return { F, own, AR: 3.3, lam: 0.26, ref: 0, phi: 35, dih: Math.min(dih, 2), panels: [] };      // delta con cola detrás: más corta y esbelta
  return { F, own, AR, lam: pick('lam', T.lam || 0.7), ref: pick('ref', 0.3), phi: pick('phi', 0), dih, panels: id === 'mid' && y1 ? [{ y: y1, c: 1 }] : F.panels || [] };
}
// ∫ cuerda / cuerda raíz a lo largo de la semiala (para sacar la cuerda de la superficie)
function areaK(N) {
  if (N.F.shape === 'elliptic') { let s = 0; const n = 60; for (let i = 0; i < n; i++) s += ellChord((i + 0.5) / n); return s / n; }
  const P = [{ y: 0, c: 1 }, ...N.panels, { y: 1, c: N.lam }];
  let k = 0; for (let i = 1; i < P.length; i++) k += (P[i].y - P[i - 1].y) * (P[i].c + P[i - 1].c) / 2;
  return k;
}

// ================================================================== alas extra (en cuerdas del ala principal)
export const W2_DEF = {
  upper: { span: 1.04, chord: 1, x: -0.25, gap: 1.0, dih: 0 }, lower: { span: 0.9, chord: 0.9, x: 0.2, gap: -1.0, dih: 1.5 }, middle: { span: 1.0, chord: 1 },
  canard: { vc: 0.42, AR: 5.5, lam: 0.75 }, tandem: { span: 1.0, chord: 0.95, arm: 3.3, dz: 0.42, dih: 1 },
};
export function wingSpec(w, T, kind) {
  const role = roleOf(w, kind), same = T.layout === layoutOf(w), own = same ? (kind === 'wing2' ? T.w2 : T.w3) : null, base = { ...W2_DEF[role] };
  if (role === 'upper' && isOn(w, 'wing3')) base.gap = 1.72;
  return { ...base, ...(own && (!own.role || own.role === role) ? own : {}), role };
}

// ================================================================== elegir partes (sólo campos que decide el usuario)
const ctrl = (id, type, o) => ({ id, type, start: o.start, end: o.end, hinge: o.hinge, gap: 0.8 });
const AIL = { hinge: 0.75, start: 0.45, end: 0.95 }, ELEVON = { hinge: 0.8, start: 0.25, end: 0.93 };
// mandos del ala principal según el avión: alerones, + flaps, + spoiler, o elevones si no hay cola
export function setControls(d, T) {
  const w = d.wing, lay = layoutOf(d), noPitch = !isOn(d, 'htail') && lay !== 'canard' && lay !== 'tandem', a = { ...AIL, ...(T.ail || {}) };
  delete w.controls;
  w.ailerons = { on: true, hinge: a.hinge, start: a.start, end: a.end, gap: 0.8 };
  if (noPitch) { const e = { ...ELEVON, ...(T.elevon || {}) }; w.controls = [ctrl('c1', 'elevon', e)]; w.ailerons = { on: true, hinge: e.hinge, start: e.start, end: e.end, gap: 0.8 }; }
  else if (T.noail && lay === T.layout) w.ailerons.on = false;
  else if (T.flaps) w.controls = [ctrl('c1', 'aileron', a), ctrl('c2', 'flap', { hinge: 0.72, start: 0.14, end: Math.max(0.3, a.start - 0.02) })];
  else if (T.spoiler) w.controls = [ctrl('c1', 'aileron', a), ctrl('c2', 'spoiler', { hinge: 0.38, start: 0.24, end: 0.4 })];
  for (const k of ['wing2', 'wing3']) {
    if (!isOn(d, k)) continue;
    const role = roleOf(d, k), sp = wingSpec(d, T, k), s = d[k];
    s.ailerons = { on: !!sp.ail && role !== 'canard' && role !== 'tandem', hinge: a.hinge, start: a.start, end: a.end, gap: 0.8 };
    delete s.controls;
    if (role === 'canard') s.controls = [ctrl('e1', 'elevator', { start: 0.24, end: 0.95, hinge: 0.7 })];
    if (role === 'tandem') s.controls = [ctrl('e1', 'elevator', { start: 0.2, end: 0.9, hinge: 0.72 })];
  }
}
function newWing(d, role, T) {
  const w = d.wing, s = { on: true, role, airfoil: w.airfoil, tip_airfoil: null, twist: role === 'canard' ? 0 : +w.twist || 0, incidence: role === 'canard' ? 2 : 0, structure: clone(w.structure), spars: clone(w.spars || []),
    shape: 'trap', tip: tipOf(w), span: 0, root_chord: 0, tip_chord: 0, sweep: 0, dihedral: 0, x: 0, z: 0, ailerons: { ...AIL, ...(T.ail || {}), gap: 0.8, on: false } };
  if (role === 'canard') { s.airfoil = 'clarky-il'; s.tip = 'round'; }
  if ((role === 'upper' || role === 'middle') && shapeOf(w) === 'elliptic') s.shape = 'elliptic';
  return s;
}
export function setForm(d, T, id) {
  const F = FORMS[id]; if (!F) return;
  const w = d.wing; w.shape = F.shape; w.tip = F.tip; w.ell_ref = 0.3;
  if (F.shape !== 'panels') delete w.panels; else if (!Array.isArray(w.panels)) w.panels = [];
  (d.assist = d.assist || {}).form = id;
  for (const k of ['wing2', 'wing3']) if (d[k] && ['upper', 'middle', 'lower'].includes(d[k].role)) { d[k].shape = F.shape === 'elliptic' ? 'elliptic' : 'trap'; d[k].tip = F.tip; }
}
export function setLayout(d, T, lay) {
  const w2 = T.layout === lay && T.w2 ? T.w2 : {};
  delete d.wing2; delete d.wing3; delete d.cuts.wing2; delete d.cuts.wing3;
  if (lay !== 'biplane' && d.assist && d.assist.pos === 'parasol') d.assist.pos = 'high';                 // sin las alitas de abajo no hay de dónde sujetarla en alto
  d.tail = { type: 'conventional', vangle: 38, fins: 1, fin_y: 0, cant: 0, ventral: 0, ...(d.tail || {}) };
  if (lay === 'biplane' || lay === 'triplane') {
    d.wing2 = newWing(d, w2.role || 'upper', T);
    if (lay === 'triplane') d.wing3 = newWing(d, 'middle', T);
    const own = T.layout === lay && T.struts;
    d.struts = { on: true, kind: lay === 'triplane' ? 'I' : 'N', y: [0.68], chord: 14, t: 4, cabane: true, ...(own || {}) };
  } else if (lay === 'canard' || lay === 'tandem') {
    d.wing2 = newWing(d, lay, T);
    if (T.layout !== lay || !T.struts) delete d.struts;
  } else if (d.struts && d.struts.kind !== 'wing') delete d.struts;
  for (const k of ['wing2', 'wing3']) if (d[k]) d.cuts[k] = [];
  if (lay === 'canard' || lay === 'tandem') { if (d.tail.type !== 'none') setTail(d, T, 'none', lay === 'canard' ? 2 : 1); }
  else if (lay === 'tailless') { if (d.tail.type !== 'none') setTail(d, T, 'none', 1); }
  else if (d.tail.type === 'none') setTail(d, T, T.tail && T.tail !== 'none' ? T.tail : 'conventional');
}
export function setTail(d, T, type, fins = null) {
  const own = T.tail === type;
  d.tail = { type, vangle: 38, fins: type === 'twin' || type === 'h' ? 2 : fins || (own && T.fins) || 1, fin_y: 0, cant: type === 'twin' ? (own && has(T.cant) ? T.cant : 0) : 0, ventral: type === 'h' ? (own && has(T.ventral) ? T.ventral : 0.25) : 0 };
  d.htail.on = type !== 'none'; d.vtail.on = type !== 'v' && type !== 'inv_v';
  d.htail.elevator = { ...(d.htail.elevator || {}), on: true, hinge: T.elev || 0.7, gap: 0.8 };
  d.vtail.rudder = { ...(d.vtail.rudder || {}), on: true, hinge: T.rud || 0.68, gap: 0.8 };
  const w = shapeOf(d.wing), wt = tipOf(d.wing);
  d.htail.shape = w === 'elliptic' && ['conventional', 'cruciform'].includes(type) ? 'elliptic' : 'trap';
  d.htail.tip = d.htail.shape === 'elliptic' || type === 'h' || type === 'twin' ? 'square' : wt === 'square' ? 'square' : 'round';
}
const canopyDef = (row) => ({ on: !!row.canopy.on, kind: row.canopy.kind });
export function setFuselage(d, T, kind) {
  const f = d.fuselage, row = rowOf(kind), own = T.fuselage === kind;
  f.on = true; f.kind = kind; delete f.sections; delete f.boom; delete f.booms;
  const ck = own && T.canopy ? T.canopy : canopyDef(row).on ? row.canopy.kind : 'none';
  setCanopy(d, T, ck);
  setCowl(d, T, own && T.cowl ? T.cowl : row.cowl.kind);
  f.hatch = { ...(f.hatch || {}), on: !(f.canopy.on && f.canopy.hatch) && kind !== 'profile', side: row.hatch.side || 'top' };
  if (kind === 'twin_boom') f.booms = { on: true };
}
/* Uno o dos cuerpos completos. Con dos: ala arriba y recta entre ellos, cola de uno a otro con una deriva en cada uno y un motor en cada morro */
export function setTwin(d, T, on) {
  const f = d.fuselage;
  if (!on) { delete f.twin; setForm(d, T, T.wing_shape === 'mid' ? 'taper' : T.wing_shape); setTail(d, T, T.twin || T.tail === 'none' ? 'conventional' : T.tail, T.fins); d.wing.twist = T.twist || 0; setControls(d, T);
    if (!T.v3) { for (const q of ['shape', 'tip', 'ell_ref', 'panels']) delete d.wing[q]; for (const q of ['shape', 'tip']) delete d.htail[q]; if (d.assist) delete d.assist.form; }      // un tipo de los primeros: sin formas de ala
    if (!T.twin) {                                                // lo que dos cuerpos obligaron a cambiar vuelve a ser lo de este avión
      if ((d.assist || {}).pos === 'high') d.assist.pos = T.pos || 'high';
      if (layoutEng(d) === 'nose' && T.engines !== 'nose') setEngines(d, T, T.engines);
      if ((d.gear || {}).kind === 'taildragger' && T.gear !== 'none') setGear(d, T, T.gear);
      if (T.struts && !d.struts) d.struts = { on: true, chord: 14, t: 4, cabane: true, ...clone(T.struts) };
    }
    return;
  }
  f.twin = { on: true, y: R(0.123 * +d.wing.span) };
  if (layoutEng(d) !== 'nose') setEngines(d, T, 'nose');
  setTail(d, T, 'twin'); setForm(d, T, 'mid'); d.wing.twist = 0; d.htail.shape = 'trap'; d.htail.tip = 'square';
  const g = (d.gear || {}).kind || 'none'; if (!['none', 'taildragger', 'skid'].includes(g)) setGear(d, T, 'taildragger'); if (d.gear) d.gear.spats = false;
  (d.assist = d.assist || {}).pos = 'high'; if (d.struts) delete d.struts;
}
// tubos del ala con dos cuerpos: el gordo, al 30 %, de punta a punta; el fino, entre los cuerpos y un poco más, para que el ala no gire
export function twinSpars(w, ctx) {
  const b = +w.wing.span, L = b / 2, y1 = +((w.wing.panels || [])[0] || {}).y || twinY(w) + +w.fuselage.width / 2 + 12, cap = b <= 1350 ? 8 : b <= 1700 ? 10 : 12;
  const llega = (d) => { if (!ctx || !ctx.getAf) return true; const q = sparRuns(w, 'wing', { pos: 0.3, d }, ctx.getAf)[0]; return !!q && q.sb >= 0.6 * L; };      // en un ala fina, uno más delgado que pase de media ala
  return [{ pos: 0.3, d: [12, 10, 8].find((v) => v <= cap && llega(v)) || 6 }, { pos: 0.58, d: 5, end: Math.ceil((y1 + 18) / L * 200) / 200 }];
}
export function setCanopy(d, T, kind) {
  const f = d.fuselage, row = rowOf(f.kind);
  const dome = ['bubble', 'razorback', 'glider'].includes(kind);
  f.canopy = kind === 'none' ? { on: false, kind: row.canopy.kind } : { on: true, kind, hatch: dome && !(f.kind === 'racer' && kind === 'razorback') && !(row.canopy.fix && kind === row.canopy.kind) };
  f.hatch = { ...(f.hatch || {}), on: !(f.canopy.on && f.canopy.hatch) && f.kind !== 'profile' };
}
export function setCowl(d, T, kind) { d.fuselage.cowl = { kind }; }
export function setEngines(d, T, layout) {
  const own = T.engines === layout, e = { layout };
  if (layout === 'pylon') { e.on = 'wing'; e.push = own ? !!T.push : true; }
  if (layout === 'edf_pods') e.mount = 'wing';
  d.engines = e;
  d.fuselage.firewall = { ...(d.fuselage.firewall || {}), on: layout === 'nose' || layout === 'pusher' };
}
export function setGear(d, T, kind) {
  d.gear = { kind, spats: kind === 'taildragger' || kind === 'tricycle' ? !!(T.gear === kind && T.spats) : false };
}
/* Una parte de «Armar por partes». → grupos que hay que volver a calcular (los demás siguen como estén: AUTO o a mano) */
export function applyPart(d, T, part, val) {
  switch (part) {
    case 'layout': setLayout(d, T, val); setControls(d, T); return ['wing', 'wing2', 'htail', 'vtail'];
    case 'form': setForm(d, T, val); if (val === 'delta' && layoutOf(d) === 'tailless') setControls(d, T); return ['wing', 'wing2'];
    case 'fuselage': {
      setFuselage(d, T, val);
      const e = d.engines && d.engines.layout, row = rowOf(val);
      if (val === 'twin_boom') { if (!['pusher', 'twin', 'quad', 'edf_pods', 'none'].includes(e)) setEngines(d, T, 'pusher'); if (!['inv_v', 'twin', 'h', 'conventional'].includes(tailType(d)) && layoutOf(d) !== 'canard') setTail(d, T, 'twin'); }
      else if (e === 'pusher' && layoutOf(d) !== 'canard') setEngines(d, T, row.engine === 'pusher' ? 'nose' : row.engine || 'nose');
      if (e === 'edf' && val !== 'jet' && !row.nose_intake) setEngines(d, T, row.engine || 'nose');
      if ((val === 'jet' || row.nose_intake) && !['edf', 'edf_pods', 'nose'].includes(e)) setEngines(d, T, 'edf');
      if (row.sponsons && ['low', 'mid'].includes((d.assist || {}).pos || T.pos)) (d.assist = d.assist || {}).pos = 'high';      // el ala tiene que pasar por encima de las aletas
      if (row.sponsons && d.struts && d.struts.kind === 'wing') delete d.struts;      // la tornapunta las atravesaría
      if (row.hull) { setEngines(d, T, 'pylon'); setGear(d, T, 'hull'); if (tailType(d) === 'conventional') setTail(d, T, val === 'flying_boat' ? 'cruciform' : 't'); }
      else if (d.gear && d.gear.kind === 'hull') setGear(d, T, row.gear === 'hull' ? 'tricycle' : row.gear || 'none');
      if (val === 'profile') { if (e && e !== 'nose') setEngines(d, T, 'nose'); if (d.gear && !['none', 'taildragger'].includes(d.gear.kind)) setGear(d, T, 'taildragger'); }
      return ['fuselage', 'power', 'gear', 'cg', 'htail', 'vtail'];
    }
    case 'tail': {
      const lay = layoutOf(d);
      if (val === 'none' && lay !== 'canard' && lay !== 'tandem') { setTail(d, T, 'none', 1); setControls(d, T); }
      else { const was = tailType(d); setTail(d, T, val); if (was === 'none') setControls(d, T); }
      return ['htail', 'vtail', 'cg'];
    }
    case 'engines': setEngines(d, T, val); if (val === 'edf' && d.fuselage.kind !== 'jet' && !rowOf(d.fuselage.kind).nose_intake) setFuselage(d, T, 'jet'); return ['power', 'fuselage', 'cg'];
    case 'bodies': setTwin(d, T, val === 'two'); return ['wing', 'htail', 'vtail', 'fuselage', 'power', 'gear', 'cg', 'mass', 'cuts'];
    case 'gear': setGear(d, T, val); if (val === 'hull' && !rowOf(d.fuselage.kind).hull) setFuselage(d, T, 'flying_boat'); return ['gear'];
    case 'canopy': setCanopy(d, T, val); return ['fuselage'];
    case 'cowl': setCowl(d, T, val); return ['fuselage'];
    case 'pos': (d.assist = d.assist || {}).pos = val; if (val !== 'high' && d.struts && d.struts.kind === 'wing') delete d.struts; return ['cg'];
    case 'struts': if (val === 'none') delete d.struts; else d.struts = { on: true, kind: val, y: [val === 'wing' ? 0.42 : 0.68], chord: 14, t: 4, cabane: true }; return [];
    default: throw new Error('parte desconocida: ' + part);
  }
}
/* ¿Se puede combinar? → '' o el motivo, en español (para apagar la tarjeta y explicar por qué) */
export function partWhy(d, part, val) {
  const lay = layoutOf(d), k = (d.fuselage && d.fuselage.kind) || 'classic', e = (d.engines && d.engines.layout) || 'nose', t = tailType(d), two = isTwin(d);
  if (part === 'bodies' && val === 'two' && !two) {
    if (isFW(d) || lay !== 'conventional') return 'Dos cuerpos van con una sola ala y la cola detrás.';
    if (!canTwin(k)) return 'Este cuerpo no se puede poner doble: prueba con Avioneta, Deportivo, Carreras o Velero.';
    if (+d.wing.span < 1000) return 'Con dos cuerpos hace falta más ala: al menos 100 cm.';
  }
  if (two) {
    if (part === 'layout' && val !== 'conventional') return 'Dos cuerpos van con una sola ala y la cola detrás.';
    if (part === 'fuselage' && !canTwin(val)) return 'Este cuerpo no se puede poner doble: prueba con Avioneta, Deportivo, Carreras o Velero.';
    if (part === 'form' && val !== 'mid') return 'Con dos cuerpos el ala va recta entre ellos.';
    if (part === 'tail' && val !== 'twin') return 'Con dos cuerpos la cola va de uno al otro, con una deriva en cada uno.';
    if (part === 'pos' && val !== 'high') return 'Con dos cuerpos el ala va arriba: abajo va la rueda de cada uno.';
    if (part === 'engines' && val !== 'nose') return 'Con dos cuerpos va un motor en cada morro.';
    if (part === 'gear' && !['none', 'taildragger', 'skid'].includes(val)) return 'Con dos cuerpos va una rueda debajo de cada uno, o patines.';
    if (part === 'struts' && val !== 'none') return 'Con dos cuerpos no hacen falta montantes.';
  } else if (part === 'form' && val === 'mid') return 'Esta forma es para el avión de dos cuerpos.';
  if (part === 'layout' && lay !== val && ['canard', 'tandem'].includes(val) && (['twin_boom', 'pod_boom'].includes(k) || rowOf(k).hull)) return 'Con este cuerpo no hay dónde apoyar la segunda ala: cambia antes el cuerpo.';
  if ((part === 'fuselage' && rowOf(val).sponsons && ['biplane', 'triplane'].includes(lay)) || (rowOf(k).sponsons && ((part === 'layout' && ['biplane', 'triplane'].includes(val)) || (part === 'pos' && ['low', 'mid'].includes(val))))) return 'El ala de abajo chocaría con las aletas flotantes: el anfibio lleva una sola ala, arriba.';
  if ((part === 'fuselage' && rowOf(val).sponsons && lay === 'tailless') || (rowOf(k).sponsons && ((part === 'layout' && val === 'tailless') || (part === 'tail' && val === 'none')))) return 'El anfibio necesita su cola: sin ella el ala llega hasta el motor y choca con las aletas flotantes.';
  if (part === 'canopy' && val === 'open' && rowOf(k).sponsons) return 'Aquí no cabe: detrás va el pilón del motor, y por el hueco entraría agua.';
  if (part === 'struts' && val === 'wing' && rowOf(k).sponsons) return 'La tornapunta chocaría con las aletas flotantes.';
  if (part === 'tail') {
    if (k === 'twin_boom' && ['t', 'cruciform', 'v', 'none'].includes(val)) return 'Con doble larguero la cola va entre los dos tubos: V invertida, dos derivas o en H.';
    if (k === 'pod_boom' && ['twin', 'none'].includes(val)) return 'En un solo tubo de cola no se pueden sujetar así.';
    if (k !== 'twin_boom' && val === 'inv_v') return 'La V invertida cuelga de dos largueros: elige el cuerpo «Góndola y doble larguero».';
    if (val === 'none' && lay === 'conventional' && !['delta', 'swept', 'crescent'].includes(formIdOf(d, null))) return 'Sin cola hace falta un ala delta o en flecha: cambia antes la forma del ala.';
    if (['canard', 'tandem'].includes(lay) && val !== 'none') return 'Con una alita delante o dos alas en tándem no hace falta cola horizontal.';
    if (k === 'profile' && ['t', 'v', 'cruciform', 'h'].includes(val)) return 'El cuerpo plano sólo sujeta bien la cola convencional.';
    if (e === 'edf' && ['v', 'cruciform'].includes(val)) return 'El tubo de escape ocupa el final del cuerpo: usa cola convencional, en T o dos derivas.';
  }
  if (part === 'engines') {
    if (k === 'profile' && val !== 'nose' && val !== 'none') return 'El cuerpo plano sólo admite el motor en el morro.';
    if (val === 'pusher' && k !== 'twin_boom' && lay !== 'canard') return 'Detrás iría la cola: para empujar, usa doble larguero o un canard.';
    if (val === 'edf' && ['twin_boom', 'pod_boom'].includes(k)) return 'La turbina necesita un cuerpo largo por donde soplar: se cambia al de reactor.';
    if (rowOf(k).hull && val === 'edf') return 'La turbina tragaría agua: usa el motor en pilón o turbinas en góndola.';
    if (rowOf(k).hull && val === 'nose') return 'La hélice delante tragaría agua: usa el motor en pilón o en el ala.';
  }
  if (part === 'gear') {
    if (rowOf(k).hull && val === 'floats') return 'El casco ya flota: elige «Casco».';
    if (k === 'profile' && ['tricycle', 'skid', 'floats', 'hull'].includes(val)) return 'En el cuerpo plano sólo se puede poner el alambre del patín de cola.';
  }
  if (part === 'pos' && val === 'parasol' && lay !== 'biplane') return 'Para llevar el ala en alto hacen falta montantes desde otra ala: elige antes «Biplano».';
  if (part === 'canopy') {
    if (k === 'profile' && val !== 'none') return 'El cuerpo plano no lleva cabina.';
    if (['cabin', 'airliner'].includes(val) && !rowOf(k).windows) return 'Estas ventanas sólo están dibujadas para los cuerpos de cabina, pasajeros y carga.';
    if (['twin_boom'].includes(k) && val === 'open') return 'La góndola es demasiado corta para una cabina abierta.';
  }
  if (part === 'cowl' && val !== 'none' && (e !== 'nose' || k === 'profile')) return 'El carenado va con el motor en el morro.';
  return '';
}

// ================================================================== electrónica orientativa
const MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000];
const ESC_A = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100, 120];
const SERVO_G = { '5g': 5.5, '9g': 9.5, mg90: 13.4 };
// turbinas habituales: Ø, empuje (g), potencia (W), celdas, peso con soporte (g)
export const EDFS = [{ d: 40, T: 330, P: 170, cells: 3, g: 38 }, { d: 50, T: 700, P: 420, cells: 4, g: 62 }, { d: 64, T: 1300, P: 800, cells: 4, g: 112 }, { d: 70, T: 1900, P: 1250, cells: 4, g: 150 }, { d: 80, T: 2900, P: 1900, cells: 6, g: 235 }, { d: 90, T: 4000, P: 2700, cells: 6, g: 330 }];
const layoutEng = (d) => (d.engines && d.engines.layout) || (d.fuselage && d.fuselage.firewall && d.fuselage.firewall.on === false ? 'none' : 'nose');
export const motorsOf = (d) => ({ nose: 1, pusher: 1, pylon: 1, twin: 2, quad: 4, edf: 1, edf_pods: 2, none: 0 })[layoutEng(d)];
function servosOf(d) {
  let n = 0;
  for (const k of wingKinds(d)) { const c = d[k].controls; if (Array.isArray(c)) n += c.length * (roleOf(d, k) === 'canard' ? 1 : 2); else if (d[k].ailerons && d[k].ailerons.on) n += 2; }
  if (isOn(d, 'htail') && (d.htail.elevator || {}).on) n += isVTail(d) ? 2 : 1;
  if (isOn(d, 'vtail') && (d.vtail.rudder || {}).on) n += twinFins(d) ? 2 : 1;
  return n;
}
export function electronics3(T, M, b, d) {
  const lay = layoutEng(d), nb = tw(d), nm = motorsOf(d) * nb, kg = Math.max(0.05, M / 1000), edf = lay === 'edf' || lay === 'edf_pods', nServo = servosOf(d);
  const servo = M <= 450 ? '5g' : M <= 2200 ? '9g' : 'mg90', servo_g = SERVO_G[servo] + 2, rx_g = 8, wires_g = R(0.03 * M + (nm > 1 ? 10 * nm : 0));
  let P = 0, cells = 2, F = null, wkg = T.wkg || 160, thr = T.thr || 0.45, minutes = T.minutes || 8;
  if (edf) {
    const need = (T.tw || 0.75) * M / nm; F = EDFS.find((e) => e.T >= need) || EDFS[EDFS.length - 1];
    P = F.P * nm; cells = F.cells; thr = T.thr && T.prop === 0 ? T.thr : 0.62; minutes = T.prop === 0 ? minutes : 4;
  } else if (nm) { P = kg * wkg; cells = P / nb < 90 ? 2 : P / nb < 450 ? 3 : 4; }
  const V = 3.7 * cells;
  const need = (P ? P * thr * (minutes / 60) / V / 0.8 * 1000 : 500 + 0.8 * M) / nb;                  // sin motor: la batería del receptor hace de contrapeso en el morro
  const mAh = capacidad(T, MAH, need, cells, M, nb, b);
  const wh = mAh * V / 1000, wide = cells > 4 ? 1.35 : 1, bw = R(30 + 0.002 * mAh * wide), bh = R(6.5 * Math.min(cells, 4) * (cells > 4 ? 1.35 : 1) + 0.0015 * mAh);
  const batt = { cells, mAh, g: R(0.028 * mAh * cells + 6), w: bw, h: bh, len: R(clamp(3800 * wh / (bw * bh), 40, 200)) };
  const Pm = nm ? P / nm : 0, prop0 = (nb === 2 && !T.twin ? 0.72 : 1) * (T.prop && nm && !edf && T.engines === lay ? T.prop : { nose: 0.24, pusher: 0.2, pylon: 0.17, twin: 0.165, quad: 0.1 }[lay] || 0.2);
  const propIn = nm && !edf ? clamp(R(prop0 * b / 25.4, 0.5), 4, 18) : 0, prop_mm = R(propIn * 25.4);
  const motor_g = edf ? F.g : nm ? R(10 + 0.23 * Pm) : 0, prop_g = propIn ? R(0.00025 * prop_mm * prop_mm + 2) : 0;
  const amps = nm ? ESC_A.find((a) => a >= Pm / (V * 0.9) * 1.3) || 120 : 0, esc_g = nm ? R(4 + 0.7 * amps) : 0;
  const kv = propIn ? R(17900 * Pm ** 0.225 * propIn ** -1.18 * cells ** -1.155, 50) : 0;      // el KV con el que un motor de ese peso gasta esos vatios con esa hélice (ajustado a tengo_calc.js en los 37 aviones; sólo es un texto)
  const size = Pm < 60 ? '18xx' : Pm < 130 ? '2208–2212' : Pm < 250 ? '2212–2216' : Pm < 400 ? '2814' : '3536';
  const total = nm * (motor_g + prop_g + esc_g) + nb * batt.g + rx_g + nServo * servo_g + wires_g;
  return mio(T, { P: R(P), nm, nb, edf: F, lay, cells, mAh, batt, propIn, prop_mm, motor_g, prop_g, amps, esc_g, kv, size, servo, nServo, servo_g, rx_g, wires_g, total, minutes, Pm: R(Pm) });
}
const es = (v) => String(v).replace('.', ',');
export function elecText3(E) {
  const out = [], x = E.nm > 1 ? `${E.nm} × ` : '';
  if (E.edf) out.push(`${x}turbina EDF de ${E.edf.d} mm (≈ ${E.edf.T} g de empuje)`, `${x}variador ${E.amps} A`);
  else if (E.nm) out.push(`${x}motor ≈ ${E.Pm} W (tipo ${E.size}, ~${E.kv} kV)`, `${x}hélice ${es(E.propIn)}″ (${E.prop_mm} mm)`, `${x}variador ${E.amps} A`);
  else out.push('sin motor');
  out.push(`${E.nb === 2 ? '2 × ' : ''}batería ${E.cells}S ${E.mAh} mAh (≈ ${E.batt.g} g)`, `${E.nServo} servos de ${E.servo}`);
  return out.join(' · ').replace(/^./, (c) => c.toUpperCase());
}

// ================================================================== peso impreso estimado (rápido, sin mallas; calibrado con la vista previa)
const AF_TC = { 'clarky-il': 0.117, 'sd7037-il': 0.092, 'e387-il': 0.091, 'naca2412-il': 0.12, 'n0012-il': 0.12, 'naca4412-il': 0.12, 's1223-il': 0.121, 'naca:0009': 0.09, 'naca:0008': 0.08 };
const tcMemo = new Map();
function tcOf(id, ctx) {
  if (ctx && ctx.getAf && id) {
    try { const r = ctx.getAf(id), key = `${id}:${r.up[20]}`; if (!tcMemo.has(key)) tcMemo.set(key, afStats(r).thickness / 100); const t = tcMemo.get(key); if (t > 0.02) return t; } catch { /* forma aún no disponible */ }
  }
  return AF_TC[id] ?? 0.11;
}
function surfMass(d, k, ctx, rho) {
  const s = d[k], N = nodesOf(d, k), st = s.structure || {}, tc = tcOf(s.airfoil, ctx), n = k === 'vtail' ? (twinFins(d) ? 2 : 1) : 2, L = N[N.length - 1].y;
  let A = 0, c2 = 0; for (let i = 1; i < N.length; i++) { const p = N[i - 1], q = N[i], dy = q.y - p.y; A += dy * (p.c + q.c) / 2; c2 += dy * (p.c * p.c + p.c * q.c + q.c * q.c) / 3; }
  if (!['shell', 'skeleton', 'geodesic'].includes(st.mode)) { const vol = 0.68 * tc * c2, sh = Math.min(vol, 2.04 * A * 0.8); return n * (sh + 0.15 * Math.max(0, vol - sh)) * rho * 1.05; }
  const wall = +st.wall || 0.8, rs = Math.max(10, +st.rib_spacing || 70), rt = +st.rib_t || 0.8, cuts = cutsOf(d, k).length;
  const spars = (s.spars || []).reduce((a, sp) => a + Math.PI * ((+sp.d || 0) + 2.4) * 1.2 * L * (+sp.end || 1), 0);
  const cr = N[0].c, kv = k === 'vtail' ? 0 : 0.26 * tc * cr * cr * 24, ks = Math.min(kv, 0.8 * (25 * cr + 0.52 * tc * cr * cr)), key = 1.7 * (ks + 0.15 * (kv - ks)) * rho;     // llave central
  return key + n * (2.04 * A * wall + (Math.floor(L / rs) + 2 * cuts + 2) * 0.68 * tc * c2 / L * rt * 0.75 + spars) * (s.shape === 'delta' ? 1.14 : 1.08) * rho;
}
// perímetro y sección del fuselaje a lo largo de X → {área de piel, volumen, x del centro}
function fuseSkin(d) {
  const L = +d.fuselage.length, n = 18, xs = linspace(0, L, n); let A = 0, Ax = 0, V = 0, prev = null;
  for (const X of xs) {
    const D = fuseDims(d, X); let P = 0, S = 0, a = fusePoint(D, 0);
    for (let k = 1; k <= 24; k++) { const b = fusePoint(D, 2 * Math.PI * k / 24); P += Math.hypot(b[0] - a[0], b[1] - a[1]); S += (a[0] * b[1] - b[0] * a[1]) / 2; a = b; }
    if (prev) { const h = X - prev.X, q = h * (P + prev.P) / 2; A += q; Ax += q * (X + prev.X) / 2; V += h * (S + prev.S) / 2; }
    prev = { X, P, S };
  }
  const mid = fuseDims(d, 0.4 * L);
  return { A, x: Ax / A, V, S: Math.PI * mid.a * (mid.zt - mid.zb) / 2 };
}
/* Masas impresas: [{k, m (g), x (mm desde el morro)}] */
export const printedParts = (d, ctx) => hold(d, () => printed(d, ctx));     // (hold: mientras se calcula, el diseño no cambia)
function printed(d, ctx) {
  const rho = (RHO[(d.print || {}).material] || 1.24) / 1000, out = [], add = (k, m, x) => { if (m > 0) out.push({ k, m, x }); };
  for (const k of wingKinds(d)) { const p = planOf(d, k); add(k, surfMass(d, k, ctx, rho), p.xle + 0.42 * p.mac); }
  if (isOn(d, 'htail')) { const p = planOf(d, 'htail'); add('htail', surfMass(d, 'htail', ctx, rho), p.xle + 0.42 * p.mac); }
  if (isOn(d, 'vtail')) add('vtail', surfMass(d, 'vtail', ctx, rho), +d.vtail.x + 0.5 * (+d.vtail.sweep || 0) + 0.42 * (+d.vtail.root_chord + +d.vtail.tip_chord) / 2);
  const fon = isOn(d, 'fuselage'), N = bodyOf(d), f = N.fuselage, e = N.engines;
  if (fon) {
    const q = fuseSkin(d), L = +f.length, wall = +f.wall || 0.8, nseg = cutsOf(d, 'fuselage').length + 1;
    if (N.kind === 'profile') { const vol = q.V * 0.82; add('fuselage', (Math.min(vol, q.A * 0.8) + 0.15 * Math.max(0, vol - q.A * 0.8)) * rho * 1.12, q.x); add('cowl', 6000 * rho, 0); }
    else add('fuselage', (q.A + 2 * nseg * q.S * 0.9) * wall * rho * 1.02 + (f.firewall.on ? 2600 * rho : 0), q.x);
    const c = f.canopy, h = f.hatch;
    if (c.on && ['bubble', 'razorback', 'glider'].includes(c.kind)) add('canopy', c.len * (c.w * 1.15 + c.h * 2.2 + 12) * 1.0 * rho, c.x0 + c.len / 2);
    if (c.on && c.kind === 'open') add('canopy', (c.w * c.len * 2.6 + 1.5 * c.w * c.h) * rho, c.x0 + 1.2 * c.len);
    if (h.on) add('hatch', +h.len * +f.width * 1.05 * wall * 0.85 * rho, +h.x0 + +h.len / 2);
    if (f.cowl.kind !== 'none') { const m = noseMotor(d); add('cowl', (Math.PI * (m.a + m.b) * f.cowl.len * 1.3 + 2.4 * m.a * m.b * 2) * 0.75 * rho, -f.cowl.len / 2); }
    const T = edfData(d);
    if (T) { add('duct', (2 * (T.Xj - T.Xi) * (T.hi + 2 * T.wi) * 1.2 + 2 * Math.PI * T.r_t * (L - T.x - T.len) * 0.75 + (T.len + 14) * 1.5 * T.D * wall * 0.85) * rho, (T.Xi + L) / 2); }
  }
  if (isTwin(d)) for (const p of out) if (!SURFS.includes(p.k)) p.m *= 2;
  const nac = nacelles(d, ctx.getAf);
  for (const n of nac) add('nacelle', Math.PI * n.D * n.N * (n.kind === 'edf' ? 2.1 : 0.98) * 1.2 * rho + (n.pylon ? (n.z - n.zb) * n.N * 0.62 * 2.1 * 1.2 * rho * 0.9 : 0), n.Xf + n.N / 2);
  const S = strutLayout(d, ctx.getAf), st = N.struts;
  for (const m of [...S.wing, ...S.cabanes]) { const h = Math.abs(m.H[0][1] - m.Lo[0][1]), len = m.kind === 'I' ? h * 2.6 : 3.2 * h + 40; add('strut', 2 * len * st.chord * st.t * 0.62 * rho, (m.H[0][0] + m.Lo[0][0]) / 2 + 30); }
  if (S.brace) { const { p, q } = S.brace; add('strut', 2 * Math.hypot(q[1] - p[1], q[2] - p[2]) * st.chord * st.t * 0.62 * rho, p[0]); }
  for (const b of boomLayout(d, ctx.getAf)) add('boom', b.twin ? 2 * (((b.xb - b.xa) * (b.d + 16) * 2 * 1.6) + 0.64 * 110 * (b.d + 26) * 2.6 * 1.15) * rho : 90 * (b.d + 20) * 3 * 1.15 * rho, b.twin ? (b.xa + b.x1) / 2 : b.x1 - 50);
  const G = gearLayout(d, ctx.getAf);
  if (G) {
    const wm = (w) => { const vol = Math.PI * w.D * w.D / 4 * w.w * 0.62, sh = Math.min(vol, Math.PI * w.D * w.D * 0.64); return (sh + 0.15 * (vol - sh)) * rho; };
    for (const w of G.wheels) { const n = w.id === 'wheel_R' || isTwin(d) ? 2 : 1; add('wheel', n * wm(w), w.x); if (G.spats && n === 2) add('gear', 2 * 1.75 * w.D * 1.5 * w.D * 1.6 * 1.2 * rho, w.x); }
    for (const b of G.blocks) add('gear', (b.id.endsWith('_R') || isTwin(d) ? 2 : 1) * (b.bx * b.by * (b.dep + 3) * 0.33 + (b.bx + 8) * (b.by + 8) * 3.3) * rho, b.x);
    if (G.plate) add('gear', plateMass(G.plate), G.plate.xa + 12);
    if (G.skidX != null && N.kind !== 'profile') add('gear', tw(d) * 700 * rho, G.skidX);
    if (G.kind === 'skid') add('gear', tw(d) * (G.x1 - G.x0) * 10 * 2.6 * rho, (G.x0 + G.x1) / 2);
  }
  const sp = sponsons(d); if (sp) add('float', 2 * sponsonMass(d) * rho, sp.x0 + 0.5 * sp.c0);
  const fl = floatLayout(d, ctx.getAf);
  if (fl) { const q = linspace(0, fl.L, 12).map((x) => fl.F.prof(x)), P = q.reduce((a, p) => a + Math.PI * (p[0] + (p[2] + p[3]) / 2), 0) / 12; add('float', 2 * (P * fl.L * 1.05 + 2 * (fl.cuts.length + 1) * fl.W * fl.H * 0.7) * 0.9 * rho, fl.X0 + 0.46 * fl.L); add('strut', (fl.tip ? 2 * 4500 : 4 * 5200) * rho, fl.X0 + 0.45 * fl.L); }
  return out;
}
export const printedTotal = (d, ctx) => printedParts(d, ctx).reduce((a, p) => a + p.m, 0);
// lo que no se imprime ni es electrónica: tubos, alambre, varillas
function hardware(d, ctx) {
  const out = [], tube = (D) => (D <= 4 ? 0.0010 * D * D : 0.00155 * Math.PI / 4 * (D * D - (D - 2) * (D - 2)));       // g/mm (varilla maciza hasta 4 mm; tubo de pared 1 mm)
  for (const k of [...wingKinds(d), ...(isOn(d, 'htail') ? ['htail'] : [])]) for (const s of d[k].spars || []) { const p = planOf(d, k); out.push({ k: 'spar', m: +d[k].span * (+s.end || 1) * tube(+s.d), x: p.xle + (+s.pos || 0.28) * p.mac }); }
  if (ctx.getAf) for (const [m, x] of rodItems(d, ctx.getAf)) out.push({ k: 'pin', m, x });      // varillas de las bisagras de los mandos impresos
  for (const b of boomLayout(d, ctx.getAf)) out.push({ k: 'tube', m: (b.twin ? 2 : 1) * (b.x1 - b.x0) * tube(b.d), x: (b.x0 + b.x1) / 2 });
  const G = gearLayout(d, ctx.getAf);
  if (G) for (const w of G.wheels) { if (w.axle) { out.push({ k: 'wire', m: plateHard(G.plate), x: w.x }); continue; } let l = 0; for (const leg of [w.leg, w.leg2 || []]) for (let i = 1; i < leg.length; i++) l += Math.hypot(...leg[i].map((v, j) => v - leg[i - 1][j])); out.push({ k: 'wire', m: (w.id === 'wheel_R' || isTwin(d) ? 2 : 1) * l * 0.0062 * G.wire * G.wire, x: w.x }); }
  return out;
}

// ================================================================== equilibrio con la batería
/* Dónde puede ir la batería: → [adelante, atrás] (X de su centro) */
function battRange(w, B) {
  const N = bodyOf(w), f = N.fuselage, F = N.F, L = +f.length, need = B.w / 2 + (+f.wall || 0.8) + 2, nh = B.h + 2 * (+f.wall || 0.8) + 3, lay = N.engines.layout;
  if (N.kind === 'profile') return [30 + B.len / 2, Math.max(60, 0.5 * L)];                  // (en la tabla la batería va pegada a un costado con velcro)
  let x0 = lay === 'nose' && f.firewall.on ? 18 : 6;
  for (let X = x0; X < 0.6 * L; X += 4) { const p = F.prof(X); if (p[0] >= need && p[2] + p[3] >= nh) { x0 = X; break; } if (X + 4 >= 0.6 * L) x0 = 0.2 * L; }
  let x1 = Math.max(x0 + B.len + 4, lay === 'pusher' ? L - 30 : 0.72 * L);
  const T = edfData(w); if (T) x1 = Math.min(x1, T.x - 12);
  return [x0 + B.len / 2, Math.max(x0 + B.len / 2 + 1, x1 - B.len / 2)];
}
export function balance3(w, T, ctx, M0 = null) { useAf(ctx.getAf); return hold(w, () => balance(w, T, ctx, M0)); }
function balance(w, T, ctx, M0) {
  const b = +w.wing.span, M = M0 || +w.mass.target_g || T.load * b * b / T.AR / 1e4, E = ctx.E || electronics3(T, M, b, w), st = stats(w), xw = +w.wing.x, cr = +w.wing.root_chord, fon = isOn(w, 'fuselage'), L = fon ? +w.fuselage.length : 0.8 * b;
  if (typeof ctx.servos === 'function') ctx = { ...ctx, servos: ctx.servos(E) };
  // (foamboard: ctx.foamParts = lo que pesa la espuma según sus planos; los tubos del ala ya van dentro, y las varillas de las bisagras son de los mandos impresos: aquí no van, como en Python)
  const parts = (ctx.foamParts ? [...ctx.foamParts, ...hardware(w, ctx).filter((p) => p.k !== 'spar' && p.k !== 'pin')] : [...(ctx.items || printedParts(w, ctx)), ...hardware(w, ctx)]).map((p) => [p.m, p.x, p.k]), N = bodyOf(w), e = N.engines, m = noseMotor(w), T2 = edfData(w);
  let [bmin, bmax] = fon ? battRange(w, E.batt) : [xw, xw + cr];
  const mot = [];
  if (m) mot.push(m.back ? m.X + e.motor_len / 2 : m.X - e.motor_len / 2);
  for (const n of nacelles(w, ctx.getAf)) mot.push(n.kind === 'edf' ? n.Xf + 0.45 * n.N : n.push ? n.Xf + n.N + e.motor_len / 2 : n.Xf - e.motor_len / 2);
  if (T2) mot.push(T2.x + T2.len / 2);
  if (E.nb === 2) mot.push(...mot);
  for (const x of mot) parts.push([E.motor_g + E.prop_g, x, 'motor'], [E.esc_g, m && !m.back ? Math.max(30, 0.35 * xw) : bmin + 0.35 * Math.max(0, x - bmin), 'variador']);
  parts.push([E.rx_g, clamp(xw + 0.3 * cr, 0.1 * L, 0.8 * L), 'receptor'], [E.wires_g, 0.45 * L, 'cables']);
  // servos: alerones en el ala; cabeceo y dirección en el fuselaje, cerca del ala (o en la cola si va en tubos). ctx.servos = [[g, x]…]: los puestos en «Servos y mandos»
  if (ctx.servos) parts.push(...ctx.servos.map(([g, x]) => [g, x, 'servos']));
  const inWing = ctx.servos ? 0 : wingKinds(w).reduce((a, k) => { const c = w[k].controls, n = Array.isArray(c) ? c.length * 2 : (w[k].ailerons || {}).on ? 2 : 0; if (n && roleOf(w, k) !== 'canard') { const p = planOf(w, k); parts.push([n * E.servo_g, p.xle + 0.6 * p.mac, 'servos']); return a + n; } return a; }, 0);
  const rest = ctx.servos ? 0 : Math.max(0, E.nServo - inWing), booms = boomLayout(w, ctx.getAf), xs = booms.length && isOn(w, 'htail') ? +w.htail.x : clamp(xw + 0.6 * cr, 0.15 * L, 0.8 * L);
  if (rest) parts.push([rest * E.servo_g, xs, 'servos']);
  const Bg = E.batt.g * (E.nb || 1); let mm = Bg, mx = 0; for (const [g, x] of parts) { mm += g; mx += g * x; }
  const cg = ctx.place ? Math.round(st.cg_x * 10) / 10 : st.cg_x, xb = (mm * cg - mx) / Bg, P = ctx.place ? ctx.place(E.batt, xb, [bmin, bmax]) : null, xBest = P ? P.x : clamp(xb, bmin, bmax), cgGot = (mx + Bg * xBest) / mm;
  if (P) { bmin = P.bmin; bmax = P.bmax; }
  const lim = P ? (cg + st.cg_max) / 2 : st.cg_max;                 // al decirlo (equilibrio.js) no se apura el borde de atrás, que es el peligroso: a media distancia ya se pide plomo
  // lastre: delante si el CG queda detrás de lo admisible; detrás (raro) si queda delante
  const front = m && !m.back ? 12 : 16, tail = L - 20, cero = (v) => (Math.abs(v) < 1e-6 ? 0 : v), over = cero(cgGot - lim), under = cero(st.cg_min - cgGot);
  const ballast = over > 0 ? mm * (cgGot - cg) / Math.max(20, cg - front) : 0, aft = under > 0 ? mm * (cg - cgGot) / Math.max(20, tail - cg) : 0;
  return { xb, xBest, bmin, bmax, cabe: !P || P.cabe, ballast, aft, leadX: aft ? tail : front, cg, cgGot, cgMin: st.cg_min, cgMax: st.cg_max, M: mm, E, parts, st, ok: over <= 0 && under <= 0, exact: xb >= bmin - 0.5 && xb <= bmax + 0.5 };
}

// ================================================================== cálculo de cada grupo (escribe en w)
const C = {};
const fon = (w) => isOn(w, 'fuselage');
const kindF = (w) => (w.fuselage && w.fuselage.kind) || 'classic';
const topAt = (w, X) => fuseDims(w, clamp(X, 0, +w.fuselage.length)).zt, botAt = (w, X) => fuseDims(w, clamp(X, 0, +w.fuselage.length)).zb, halfAt = (w, X) => fuseDims(w, clamp(X, 0, +w.fuselage.length)).a;
const layK = { biplane: 1.12, triplane: 1.4, tandem: 1.15 };          // con varias alas, la cuerda se reduce si el tipo no era así de origen

C.wing = (w, T) => {
  const id = formIdOf(w, T), N = formNumbers(T, id, isOn(w, 'htail') || layoutOf(w) === 'biplane' || layoutOf(w) === 'triplane', isTwin(w) ? (twinY(w) + +w.fuselage.width / 2 + 12) / (+w.wing.span / 2) : 0), b = +w.wing.span, lay = layoutOf(w), AR = N.AR * (T.layout !== lay ? layK[lay] || 1 : 1), S = b * b / AR, k = areaK(N), cr = S / (b * k), L = b / 2, W = w.wing;
  if (!N.own && N.phi && id !== 'delta') N.phi = Math.min(N.phi, Math.atan(1.15 * cr / L) / D2R);     // en alas muy largas, menos flecha: la punta no puede acabar en la cola
  const own = N.own && has(T.sweep) && T.sweep && !T.phi, xo = (y, c, x0, y0, c0, phi) => x0 + N.ref * (c0 - c) * cr + tanD(phi) * (y - y0) * L;
  let x = 0, y0 = 0, c0 = 1; const panels = [];
  let dih = N.dih;
  W.root_chord = R(cr); W.dihedral = R(dih, 0.5);
  for (const p of N.panels) { x = xo(p.y, p.c, x, y0, c0, has(p.phi) ? p.phi : N.phi); y0 = p.y; c0 = p.c; if (has(p.dih)) dih = p.dih; panels.push({ y: id === 'mid' ? Math.ceil(p.y * L - 1e-6) : R(p.y * L), chord: R(p.c * cr), x: R(x), dihedral: dih }); }
  x = own ? T.sweep * b / 1000 : xo(1, N.lam, x, y0, c0, N.phi);
  W.tip_chord = R(N.lam * cr); W.sweep = N.F.shape === 'elliptic' ? 0 : R(x);
  if (N.F.shape === 'panels') W.panels = panels;
  return { S, cr, ct: N.lam * cr, AR, lam: N.lam, form: id, F: N.F, k };
};
C.wing2 = (w, T, ctx) => {
  const W = w.wing, b = +W.span, cr = +W.root_chord, out = {};
  for (const k of ['wing2', 'wing3']) {
    if (!isOn(w, k)) continue;
    const q = wingSpec(w, T, k), s = w[k], lam = clamp(+W.tip_chord / cr, 0.3, 1), set = (o) => Object.assign(s, o);
    if (q.role === 'canard') {
      const L = fon(w) ? +w.fuselage.length : b, xc = R(has(q.xf) ? q.xf * L : 0.055 * L + 8), ar = q.AR || 5.5, l = q.lam || 0.75;
      let Sc = 0.12 * b * b / 6, c = 60, sp = 300;
      for (let i = 0; i < 5; i++) {
        set({ span: sp, root_chord: c, tip_chord: l * c, sweep: 0.6 * (1 - l) * c + 0.08 * sp / 2, dihedral: 0, x: xc });
        const st = stats(w), can = (st.surfaces || []).find((r) => r.kind === k), arm = st.x_le_MAC + 0.25 * st.MAC - (can ? can.x25 : xc);
        Sc = q.vc * st.S_mm2 * st.MAC / Math.max(60, arm); sp = Math.sqrt(ar * Sc); c = 2 * Sc / (sp * (1 + l));
        out.arm = arm;
      }
      set({ span: R(sp, 2), root_chord: R(c), tip_chord: R(l * c), sweep: R(0.6 * (1 - l) * c + 0.08 * sp / 2), dihedral: 0, x: xc });
      const D = fon(w) ? fuseDims(w, xc + 0.4 * c) : { zc: 0, zt: 20 };
      s.z = R(D.zc + 0.12 * (D.zt - D.zc)); Object.assign(out, { Sc, vc: q.vc });
    } else if (q.role === 'tandem') {
      const c = q.chord * cr, L = fon(w) ? +w.fuselage.length : b, x = Math.min(+W.x + q.arm * cr, L - 1.12 * c);
      set({ span: R(q.span * b, 2), root_chord: R(c), tip_chord: R(c * lam), sweep: R((+W.sweep || 0) * q.chord), dihedral: q.dih || 0, x: R(x) });
      s.z = fon(w) ? R(Math.min(topAt(w, x + 0.1 * c), topAt(w, x + 0.7 * c) + 0.03 * c) - 0.07 * c) : R(+W.z + q.dz * cr);
    } else {
      const c = q.chord * cr, shape = shapeOf(s) === 'elliptic';
      const mid = q.role === 'middle' && isOn(w, 'wing2');
      set({ span: R(q.span * b, 2), root_chord: R(c), tip_chord: R(c * (shape ? 0.12 : lam)), sweep: shape ? 0 : R((+W.sweep || 0) * q.chord), dihedral: q.dih || 0 });
      if (mid) { s.x = R((+W.x + +w.wing2.x) / 2); s.z = R((+W.z + +w.wing2.z) / 2); } else { s.x = R(+W.x + q.x * cr); s.z = R(+W.z + q.gap * cr); }
      if (q.role === 'upper' && fon(w)) {                                  // libre por encima del lomo: al menos 24 mm de montante de cabaña
        const c2 = +s.root_chord, need = Math.max(topAt(w, +s.x + 0.1 * c2), topAt(w, +s.x + 0.6 * c2)) + 24 + 0.03 * c2;
        if (+s.z < need) s.z = R(need);
      }
      if (q.role === 'lower' && fon(w)) s.z = R(botAt(w, +s.x + 0.35 * c) + 0.10 * c);
    }
    out[k] = q;
  }
  return out;
};
// tramos del lomo ocupados por un ala (o con un ala muy cerca por encima: no se podría sacar la tapa ni cabría el piloto) o por los pies de la cabaña
function topBlocks(w, ctx) {
  const out = [];
  for (const k of wingKinds(w)) {
    const S = surf(w, k), x0 = S.x, x1 = S.x + S.cr, xm = clamp(x0 + 0.4 * S.cr, 0, +w.fuselage.length), z = S.z, t = 0.1 * S.cr, D = fuseDims(w, xm);
    if (z + t > D.zt - 0.4 * (D.zt - D.zb) && z - 0.04 * S.cr < D.zt + Math.max(28, 0.3 * +w.fuselage.height)) out.push([x0 - 5, x1 + 5]);
  }
  const cab = strutLayout(w, ctx.getAf).cabane;
  if (cab && !cab.lo) { const X = cab.Lo.map((p) => p[0]); out.push([Math.min(...X) - 10, Math.max(...X) + 10]); }
  return out.sort((a, b) => a[0] - b[0]);
}
// sitio libre para algo de largo len cuyo sitio ideal es x0 → [x0, len]
function freeSpot(blocks, lo, hi, x0, len, min) {
  const gaps = []; let a = lo;
  for (const [p, q] of blocks) { if (p > a) gaps.push([a, Math.min(p, hi)]); a = Math.max(a, q); }
  if (a < hi) gaps.push([a, hi]);
  let best = null;
  for (const [p, q] of gaps) {
    const l = Math.min(len, q - p); if (l < min) continue;
    const x = clamp(x0, p, q - l), cost = Math.abs(x - x0) + 1.6 * (len - l);
    if (!best || cost < best.cost) best = { x, l, cost };
  }
  return best ? [best.x, best.l] : null;
}
// largo que cabe en la cama (tumbada, en diagonal o de pie) para una pieza de ancho wd y alto hg
export function bedMax(w, len, wd, hg) { while (len > 60 && !fitsBed([len, wd, hg], w.print.bed, 2, w.print.fit_diagonal !== false).ok) len -= 4; return len; }
// largo del fuselaje / envergadura: el del tipo, el de la tabla, o el mayor de los dos si se cambió de fuselaje (la cola necesita su brazo)
function bodyLen(T, kind) {
  const D = rowOf(kind).defaults, own = T.fuselage === kind;
  if (kind === 'twin_boom' || kind === 'pod_boom') return (own && T.podL) || D.length;
  return own && T.Lb ? T.Lb : Math.max(D.length, T.Lb && T.fuselage !== 'jet' && T.wing_shape !== 'delta' ? 0.95 * T.Lb : 0);
}
C.fuselage = (w, T, ctx) => {
  const b = +w.wing.span, f = w.fuselage, kind = kindF(w), row = rowOf(kind), D = row.defaults, own = T.fuselage === kind, wall = +f.wall || 0.8, lay = layoutEng(w);
  const E = electronics3(T, +w.mass.target_g || 800, b, w), B = E.batt, prof = kind === 'profile', pod = kind === 'pod_boom' || kind === 'twin_boom';
  const Lk = bodyLen(T, kind), fw = own && T.fusW ? T.fusW : D.width * Lk, fh = own && T.fusH ? T.fusH : D.height * Lk;   // (la tabla da ancho y alto en fracción del largo)
  const pide = largo(w, T, kind, pod);
  let L = pide || Lk * b, W = fw * b, H = fh * b;
  if (prof) { W = clamp(R(0.0125 * b), 10, 14); H = fh * b; } else {
    W = Math.max(W, B.w + 2 * wall + 12); H = Math.max(H, B.h + 2 * wall + 18);
    if (lay === 'edf') { const d = (w.engines && w.engines.edf_d) || E.edf.d; W = Math.max(W, d + 28); H = Math.max(H, d + 28); L = Math.max(L, 8.2 * d + 0.45 * b); }
    const cr = +w.wing.root_chord;
    if (pod) L = Math.max(L, B.len + 120, 1.55 * cr); else if (isOn(w, 'htail') && !pide) L = Math.max(L, 2.7 * cr, row.sponsons ? Math.min(3.25 * cr, 0.86 * b) : 0);     // que quede brazo entre el ala y la cola (y, en el anfibio, sitio para el pilón y la hélice delante de la deriva)
    if (kind === 'cabin') H = Math.max(H, 1.15 * W);
    if (row.fat) { const q = 0.965 * Math.min(+w.print.bed[0], +w.print.bed[1]); H = Math.min(H, q); W = Math.min(W, q); }      // cuerpos gordos: la sección tiene que caber en la cama
  }
  Object.assign(f, { length: R(L, 5), width: R(W), height: R(H), nose: R(clamp(+w.wing.x || 0.2 * L, 30, 0.3 * L)), tail_w: R(Math.max(12, 0.26 * W)), tail_h: R(Math.max(16, 0.3 * H)) });
  L = +f.length;
  if (isTwin(w)) f.twin.y = R(Math.max(0.123 * b, ((w.engines || {}).prop_d || E.prop_mm || 0) / 2 + 20, 0.5 * W + 45));
  if (f.booms && f.booms.on !== false && kind === 'twin_boom') {
    const d = clamp(R(0.0095 * b), 8, 16), pr = lay === 'pusher' ? ((w.engines || {}).prop_d || E.prop_mm || 200) / 2 : 0;
    f.booms.d = d; f.booms.y = R(Math.max(pr + d / 2 + 14, 0.5 * W + 0.03 * b, 0.12 * b));
  }
  if (kind === 'pod_boom') f.boom = { ...(f.boom || {}), d: clamp(R(0.0085 * b), 8, 16) };
  // cabina y tapa, esquivando alas y montantes
  const blocks = prof ? [] : topBlocks(w, ctx), c = f.canopy || {}, ct = row.canopy, h = f.hatch = { ...(f.hatch || {}) }, hi = pod ? 0.8 * L : 0.78 * L, dome = ['bubble', 'razorback', 'glider'].includes(c.kind), hlen = prof ? 60 : bedMax(w, B.len + 26, W, 0.4 * H);
  const info = { L, E, W, H, kind, row, Lk, fw, fh, b };
  if (c.on && !prof) {
    const shp = { bubble: { len: 0.26, w: 0.72, h: 0.26 }, razorback: { len: 0.29, w: 0.62, h: 0.23 }, glider: { len: 0.24, w: 0.8, h: 0.12 }, open: { len: 0.12, w: 0.66, h: 0.22 } }[c.kind] || {}, same = ct.kind === c.kind;
    let len = (same ? ct.len : shp.len || ct.len) * L, x0 = (same ? ct.x0 : c.kind === 'open' ? 0.36 : 0.24) * L;
    c.w = R((same ? ct.w : shp.w || ct.w) * W); c.h = R((same ? ct.h : has(shp.h) ? shp.h : ct.h) * H);
    if (c.kind === 'open') len = clamp(len, 60, 0.55 * Math.max(...w.print.bed.map(Number)));      // (el apoyacabezas mide 1,7 veces esto y se imprime entero)
    if (dome && c.hatch) len = Math.max(len, hlen + 14);
    len = bedMax(w, len, c.w + 6, c.h + 0.3 * H);
    if (dome || c.kind === 'open') {
      let nose0 = lay === 'nose' ? (T.v >= 3 ? 0.04 : 0.05) * L + 6 : 0.09 * L;      // (v 3: la cabina empieza algo antes, para que la batería entre derecha)
      if (c.kind === 'open') { const W2 = wingKinds(w).filter((k) => roleOf(w, k) === 'upper' || (k === 'wing' && (w.assist || {}).pos === 'parasol') || (T.pos === 'parasol' && k === 'wing')); for (const k of W2) nose0 = x0 = Math.max(x0, Math.min(+w[k].x + 0.92 * +w[k].root_chord, 0.64 * L)); }
      const spot = freeSpot(c.kind === 'open' ? blocks.map(([p, q]) => [p, q + 0.36 * c.w]) : blocks, nose0, hi, x0, len, c.kind === 'open' ? 48 : 55);   // (el parabrisas asoma por delante del hueco)
      if (spot) [x0, len] = spot;
    }
    c.x0 = R(x0); c.len = Math.floor(len);
  }
  if (h.on !== false && !prof && !(c.on && c.hatch)) {
    h.on = true;
    const bl = blocks.slice(); if (c.on && (dome || c.kind === 'open')) bl.push([+c.x0 - (c.kind === 'open' ? 0.36 * c.w + 6 : 4), +c.x0 + +c.len * (c.kind === 'open' ? 2.8 : 1) + 6]);
    bl.sort((p, q) => p[0] - q[0]);
    const lo = Math.max(lay === 'nose' ? 14 : 0.07 * L, (row.hatch.lo || 0) * L), bal = info.bal, want = clamp((w.__xb || 0.12 * L) - hlen / 2, lo, 0.6 * L), spot = freeSpot(bl, lo, hi, want, hlen, 34);
    if (spot) { h.x0 = R(spot[0]); h.len = Math.floor(spot[1]); } else { h.x0 = R(lo); h.len = 40; }
  }
  return info;
};
/* Largo del cuerpo con T.brazo: el que deja el centro de la cola a T.brazo cuerdas medias del del ala, y al menos T.hueco cuerdas de aire entre las dos (null: el de siempre, Lb).
   La cola ya está puesta para el largo de la vuelta anterior: se corrige lo que falte. */
function largo(w, T, kind, pod) {
  if (!T.brazo || pod || !isOn(w, 'htail') || !w.__auto.fuselage || layoutEng(w) === 'edf') return null;
  const st = stats(w), L = +w.fuselage.length, c = st.MAC; if (!(st.lh > 0)) return null;
  const te = Math.max(...wingKinds(w).filter((k) => roleOf(w, k) !== 'canard').map((k) => +w[k].x + +w[k].root_chord));
  return Math.max(L + T.brazo * c - st.lh, L + te + (T.hueco || 0) * c - +w.htail.x);
}
// ---- colas
const tailSpan = (S, ar, l, k = 1) => { const s = Math.sqrt(ar * S), c = 2 * S / (s * (1 + l)) / k; return [s, c, l * c]; };
const xTailEnd = (w, T) => {
  const kind = kindF(w), b = +w.wing.span;
  if (!fon(w)) return +w.wing.x + 0.75 * b;
  if (kind === 'twin_boom' || kind === 'pod_boom') return +w.wing.x + 0.25 * +w.wing.root_chord + ((T.fuselage === kind && T.arm) || (kind === 'pod_boom' ? 0.56 : 0.66)) * b;
  return +w.fuselage.length - (layoutEng(w) === 'edf' ? 14 : 5);
};
const jetish = (w) => ['swept', 'delta'].includes(((w.assist || {}).form) || '') || kindF(w) === 'jet' || kindF(w) === 'airliner';
C.htail = (w, T) => {
  if (!isOn(w, 'htail')) return { none: true };
  const h = w.htail, v = w.vtail, tt = tailType(w), kind = kindF(w), b = +w.wing.span, V = isVTail(w), jet = jetish(w), Vh = T.layout === layoutOf(w) || !['tailless', 'canard', 'tandem'].includes(T.layout) ? T.Vh || 0.5 : 0.5, Vv = T.Vv || 0.035;
  const ar = V ? 5.2 : tt === 't' ? 4.4 : jet ? 3.4 : tt === 'h' ? 3.8 : 4.1, lam = V ? 0.65 : jet ? 0.48 : h.tip === 'round' || h.shape === 'elliptic' ? 0.72 : 0.7, kA = h.shape === 'elliptic' ? 1.584 / (1 + 0.22) : 1, l0 = h.shape === 'elliptic' ? 0.22 : lam, phi = jet ? 24 : V ? 8 : 4;
  const booms = w.fuselage.booms && w.fuselage.booms.on !== false && kind === 'twin_boom' ? +w.fuselage.booms.y : 0, xe = xTailEnd(w, T);
  const ty = isTwin(w) ? 2 * twinY(w) + 70 : 0;                     // dos cuerpos: rectangular, de uno a otro, y asoma unos 25 mm
  let Sh = 0, ang = 38, st = stats(w), lh = Math.max(60, xe - (st.x_le_MAC + 0.25 * st.MAC) - 40), sp = 300, cr = 100, ct = 70, sw = 0, x = 0;
  for (let i = 0; i < 6; i++) {
    st = stats(w);
    Sh = Vh * st.S_mm2 * st.MAC / Math.max(60, lh);
    let S = Sh;
    if (V) { const Sv = finNeed(w, Vv, st) * st.S_mm2 * bRef(w) / Math.max(60, lh); ang = clamp(Math.atan(Math.sqrt(Sv / Sh)) / D2R, 32, 42); const q = ang * D2R; S = Math.max(Sh / Math.cos(q) ** 2, Sv / Math.sin(q) ** 2); }
    [sp, cr, ct] = tailSpan(S, ar, l0, kA);
    const cm = rowOf(kind).tail_c; if (cm && cr < cm && !ty && !V) { const q = cm / cr; cr = cm; ct *= q; sp /= q; }      // cola muy pequeña: la misma superficie con más cuerda, para que quepa su junta
    if (ty) { sp = Math.max(ty, Math.sqrt(2.8 * S)); cr = ct = Math.max(S / sp, 66); } else if (booms && tt === 'twin') { sp = 2 * booms; cr = ct = S / sp; } else if (booms && tt === 'inv_v') { const q = ang * D2R; sp = 2 * booms / Math.cos(q); cr = 2 * S / (sp * 1.75); ct = 0.75 * cr; }
    else if (booms) { sp = Math.max(sp, 2 * booms + 40); cr = 2 * S / (sp * (1 + lam)); ct = lam * cr; }
    sw = h.shape === 'elliptic' || ty ? 0 : booms && tt === 'twin' ? 0 : 0.35 * (cr - ct) + tanD(phi) * sp / 2;
    if (tt === 't' || tt === 'cruciform') {
      const S2 = surf(w, 'vtail'), q = tt === 't' ? 1 : clamp((tailZ(w, 'htail') - S2.z) / S2.L, 0.3, 0.7); x = xleAt(S2, q) + 0.52 * chordAt(S2, q) - 0.5 * cr;
    } else x = xe - cr - (V ? 0 : jet ? 0.25 * sw : 0) - (tt === 'conventional' && kind !== 'twin_boom' && kind !== 'pod_boom' && !jet ? 0.0 * cr : 0);
    Object.assign(h, { span: sp, root_chord: cr, tip_chord: ct, sweep: sw, x });
    st = stats(w); if (st.lh > 0) lh = st.lh;
  }
  Object.assign(h, { span: R(sp, 2), root_chord: R(cr), tip_chord: R(ct), sweep: R(sw), x: R(x) });
  if (V) w.tail.vangle = R(ang);
  // altura
  const D = fon(w) ? fuseDims(w, +h.x + 0.35 * cr) : { zc: 0, zt: 0, zb: 0 };
  if (kind === 'twin_boom' && fon(w)) { const bz = boomLayout(w)[0], z0 = bz ? bz.z : 0; h.z = R(tt === 'inv_v' ? z0 + Math.sin(ang * D2R) * sp / 2 + 4 : z0 + (bz ? bz.d / 2 : 6) + 5); }
  else if (kind === 'pod_boom' && fon(w)) { const bz = boomLayout(w)[0]; h.z = R((bz ? bz.z : 0) + (bz ? bz.d / 2 : 5) + 0.045 * cr + 1); }
  else if (tt === 't') h.z = R(+v.z + +v.height); else if (tt === 'cruciform') h.z = R(+v.z + 0.42 * +v.height);
  else if (kind === 'classic') h.z = fon(w) ? R(D.zc) : 0;
  else if (kind === 'profile') h.z = 0;
  else h.z = R(clamp(rowOf(kind).defaults.tail_z * +w.fuselage.height, D.zb + 0.25 * (D.zt - D.zb), D.zt - 0.2 * (D.zt - D.zb)));
  return { S: st.S_mm2, MAC: st.MAC, lh, Sh, Vh, V, ang, span: sp, cr, ct };
};
C.vtail = (w, T, ctx) => {
  if (!isOn(w, 'vtail')) return { none: true };
  const v = w.vtail, h = w.htail, tt = tailType(w), kind = kindF(w), b = +w.wing.span, two = twinFins(w), jet = jetish(w), lay = layoutOf(w), Vv0 = (T.layout === lay || lay === 'conventional') && T.Vv ? T.Vv : lay === 'tailless' || lay === 'canard' ? 0.045 : 0.036;
  const onWing = two && !isOn(w, 'htail'), ar = isTwin(w) ? 1.45 : tt === 't' ? 1.35 : tt === 'h' ? 1.7 : two ? 1.6 : lay === 'tailless' ? 1.25 : 1.45, lam = tt === 't' ? 0.78 : jet || lay === 'tailless' ? 0.42 : kind === 'warbird' || kind === 'racer' ? 0.5 : 0.56, n = two ? 2 : 1, cant = two ? (+w.tail.cant || 0) * D2R : 0;
  const booms = w.fuselage.booms && w.fuselage.booms.on !== false && kind === 'twin_boom' ? +w.fuselage.booms.y : 0, xe = xTailEnd(w, T);
  // separación de las dos derivas
  const ty = isTwin(w);
  if (ty) w.tail.fin_y = twinY(w); else if (two && tt === 'twin') w.tail.fin_y = booms ? booms : R(jet && fon(w) ? Math.max(halfAt(w, 0.9 * +w.fuselage.length) + 14, 0.17 * +h.span) : 0.36 * +h.span);
  else if (onWing) w.tail.fin_y = R((has(T.fin_y) ? T.fin_y : 0.29) * b);
  else w.tail.fin_y = 0;
  let Vv = Vv0, st = stats(w), lv = Math.max(60, xe - (st.x_le_MAC + 0.25 * st.MAC) - 50), H = 130, cr = 110, ct = 60, sw = 40, x = 0, Sv = 0;
  for (let i = 0; i < 6; i++) {
    st = stats(w); Vv = finNeed(w, Vv0, st); Sv = Vv * st.S_mm2 * bRef(w) / Math.max(50, lv);
    const S1 = Sv / n / Math.max(0.5, Math.cos(cant) ** 2);
    H = Math.sqrt(ar * S1); cr = 2 * S1 / (H * (1 + lam)); ct = lam * cr;
    sw = tt === 't' ? 0.6 * (cr - ct) + (T.fuselage === kind && T.fin_sweep || 0.16) * H : jet || lay === 'tailless' ? cr - ct + 0.32 * H : tt === 'h' ? 0.6 * (cr - ct) : cr - ct + 0.13 * H;
    if (onWing) { const S = surf(w, 'wing'), t = +w.tail.fin_y / S.L, c = chordAt(S, t); cr = Math.min(cr, 0.98 * c); ct = Math.min(ct, cr); H = 2 * S1 / (cr + ct); x = xleAt(S, t) + c - cr + 0.02 * c; }
    else if (tt === 'h') { const S = surf(w, 'htail'); x = xleAt(S, 1) + 0.5 * S.ct - 0.52 * cr - 0.1 * sw; }
    else if (tt === 'twin' && jet) x = +h.x + 0.30 * +h.root_chord - 0.45 * cr;
    else x = xe - cr + (booms ? 2 : tt === 't' ? -2 : 1);
    Object.assign(v, { height: H, root_chord: cr, tip_chord: ct, sweep: sw, x });
    st = stats(w); if (st.lv > 0) lv = st.lv;
  }
  Object.assign(v, { height: R(H), root_chord: R(cr), tip_chord: R(ct), sweep: R(sw), x: R(x) });
  // altura de la base
  const zt = (X) => (fon(w) ? topAt(w, X) : 0), base = fon(w) ? Math.min(zt(+v.x + 0.15 * cr), zt(+v.x + 0.6 * cr) + 3) - 5 : 0;
  if (onWing) { const S = surf(w, 'wing'), y = +w.tail.fin_y; v.z = R(baseZ(S, Math.min(y, S.L)) + 0.015 * cr); }
  else if (tt === 'h') v.z = R(+h.z);
  else if (booms) v.z = R(+h.z);
  else if (tt === 'twin' && !ty) { const S = surf(w, 'htail'); v.z = R(baseZ(S, Math.min(+w.tail.fin_y, S.L)) + 1); }
  else if (kind === 'pod_boom') { const bz = boomLayout(w)[0]; v.z = R((bz ? bz.z : 0) + (isOn(w, 'htail') && tt === 'conventional' ? 0.045 * +h.root_chord + 6 : 3)); }
  else if (kind === 'classic') { const D = fuseDims(w, +v.x + 0.3 * cr); v.z = R(Math.max(isOn(w, 'htail') && (tt === 'conventional' || ty) ? +h.z + 0.06 * +h.root_chord + 4 : D.zc, D.zc)); }
  else if (kind === 'profile') v.z = R(Math.min(base, 0.06 * +w.fuselage.height + 4));
  else { const D = fuseDims(w, +v.x + 0.55 * cr); v.z = R(Math.max(base, isOn(w, 'htail') && (tt === 'conventional' || ty) ? Math.min(+h.z + 0.05 * +h.root_chord + 2, D.zt - 3) : D.zm ?? D.zc)); }
  return { S: st.S_mm2, b: bRef(w), lv, Sv, Vv, height: H, cr, ct, n };
};
C.power = (w, T, ctx) => {
  const e = w.engines = { ...(w.engines || {}), layout: layoutEng(w) }, b = +w.wing.span, M = +w.mass.target_g || 800, E = electronics3(T, M, b, w), lay = e.layout, L2 = b / 2, half = fon(w) ? +w.fuselage.width / 2 : 20;
  e.motor_d = E.edf || !E.nm ? 28 : E.Pm < 60 ? 23 : E.Pm < 250 ? 28 : E.Pm < 420 ? 35 : 42; e.motor_len = E.edf || !E.nm ? 26 : E.Pm < 60 ? 20 : E.Pm < 130 ? 26 : E.Pm < 250 ? 30 : 38;
  const pat = E.Pm >= 330 ? '19x25' : '16x19';
  if (lay === 'nose' || lay === 'pusher') w.fuselage.firewall.pattern = pat;
  if (E.prop_mm) e.prop_d = E.prop_mm; if (E.edf) e.edf_d = E.edf.d;
  if (['twin', 'quad', 'pylon'].includes(lay)) e.pattern = pat;
  const p = e.prop_d || 0, mnt = mountSize(pat);
  if (lay === 'twin') { const y = Math.max(0.27 * L2, half + p / 2 + 16); e.y = [R(Math.min(0.5, y / L2), 0.005)]; e.nac_d = Math.max(mnt, R(0.030 * b), 36); e.nac_len = R(clamp(0.115 * b, 100, 190)); }
  if (lay === 'quad') {
    let d = p, y1 = half + d / 2 + 14, y2 = y1 + d + 16;
    if (y2 / L2 > 0.68) { d = R(Math.max(76, (0.68 * L2 - half - 30) / 1.5), 5); y1 = half + d / 2 + 14; y2 = y1 + d + 16; e.prop_d = d; }
    e.y = [R(y1 / L2, 0.005), R(Math.min(0.72, y2 / L2), 0.005)]; e.nac_d = Math.max(mnt, R(0.022 * b), 32); e.nac_len = R(clamp(0.085 * b, 90, 150));
  }
  if (lay === 'edf_pods') e.y = [R(Math.max(0.28, (half + 0.75 * e.edf_d + 22) / L2), 0.005)];
  if (lay === 'pylon') { e.x = null; e.h = null; }
  if (lay === 'edf') {
    e.x = null; const D = fon(w) ? edfData(w) : null;
    if (D) for (const cx of cutsOf(w, 'fuselage')) if (D.x - 4 - (+w.print.tenon_len || 12) < cx && cx < D.x + 1) e.x = R(Math.min(cx + 20, +w.fuselage.length - D.len - 20));
  }
  return { E, lay, prop: e.prop_d, M };
};
C.gear = (w, T, ctx) => {
  const g = w.gear = { ...(w.gear || {}), kind: (w.gear || {}).kind || 'none' }, b = +w.wing.span, M = +w.mass.target_g || 800, own = T.gear === g.kind && T.wheel;
  if (g.kind === 'none') return { kind: 'none' };
  g.wheel_d = R(clamp((own ? T.wheel : g.kind === 'tricycle' ? 0.048 : 0.056) * b, 34, 110)); g.wire_d = M < 700 ? 2.5 : M < 1600 ? 3 : M < 3000 ? 4 : 5; g.track = 0.2; g.main_x = null; g.h = null;
  if (kindF(w) === 'profile') g.track = 0.24; if (g.kind === 'floats') g.track = 0.24;
  if (g.kind === 'tricycle' || g.kind === 'taildragger') {                // que las ruedas queden donde deben aunque un larguero corra el bloque
    const bad = (G) => G && G.wheels.length && (g.kind === 'taildragger' ? G.wheels[0].x > G.cg - 0.085 * G.mac : G.wheels[0].x < G.cg + 0.035 * G.mac);
    const at = () => hold(w, () => gearLayout(w, ctx.getAf)), G = at();
    if (bad(G)) for (let q = 0.10; q <= 0.6; q += 0.03) { g.main_x = R(G.cg + (g.kind === 'taildragger' ? -q : q) * G.mac); if (!bad(at())) break; }
  }
  return { kind: g.kind, wheel: g.wheel_d };
};
C.mass = (w, T, ctx) => {
  const b = +w.wing.span, S = stats(w).S_dm2, pm = printedTotal(w, ctx) * 1.04, hw = hardware(w, ctx).reduce((a, p) => a + p.m, 0), load = T.layout === layoutOf(w) || T.layout === 'conventional' ? T.load : 40;
  let M = Math.max(load * S, 200), E = null;
  for (let i = 0; i < 4; i++) { E = electronics3(T, M, b, w); M = Math.max(load * S, pm + hw + E.total); }
  const nm = Math.max(1, E.nm);
  Object.assign(w.mass, { target_g: Math.ceil(M / 10) * 10, battery_g: (E.nb || 1) * E.batt.g, battery_len: E.batt.len, motor_g: R(nm * (E.motor_g + E.prop_g) * (E.nm ? 1 : 0)), servo_g: R(E.nServo * E.servo_g / 4, 0.5), rx_esc_g: R(E.rx_g + E.nm * E.esc_g) });
  return { M, S, load, printed: pm, hardware: hw, E, typical: load * S };
};
// altura del ala según la posición elegida
export function posZ3(w, pos, T) {
  const W = w.wing, c = +W.root_chord, x = +W.x, L = +w.fuselage.length, k = kindF(w), xm = clamp(x + 0.35 * c, 0, L);
  if (pos === 'parasol') return R(topAt(w, xm) + Math.max(34, 0.34 * c));
  if (pos === 'high') { const z = Math.min(topAt(w, xm), topAt(w, x + 0.08 * c) + 0.05 * c, topAt(w, x + 0.75 * c) + 0.05 * c); return R(z - 0.075 * c + (k === 'cabin' || k === 'cargo' ? 0.02 * c : 0)); }
  if (pos === 'low') return R(Math.max(botAt(w, xm), botAt(w, x + 0.7 * c) - 0.03 * c) + (T && T.morro && layoutOf(w) === 'tailless' ? 0.078 : 0.085) * c);      // (sin cola, algo más abajo: la deriva va encima y no puede tocar el ala)
  const D = fuseDims(w, xm); return R((D.zm ?? D.zc) - (k === 'profile' ? 0 : 0.02 * c));
}
C.cg = (w, T, ctx) => {
  const W = w.wing, lay = layoutOf(w), kind = kindF(w), cr = +W.root_chord, L = fon(w) ? +w.fuselage.length : 0.8 * +W.span, pos = (w.assist && w.assist.pos) || T.pos || 'high', row = rowOf(kind), eng = layoutEng(w);
  const mv = (x) => {                                                       // mueve el ala (y con ella las demás) a X = x
    const dx = x - +W.x; W.x = x;
    for (const k of ['wing2', 'wing3']) if (isOn(w, k) && w.__auto.wing2 && roleOf(w, k) !== 'canard') w[k].x = +w[k].x + dx;
    if (w.__auto.fuselage && w.fuselage.booms && kind === 'twin_boom') { if (w.__auto.htail && isOn(w, 'htail')) w.htail.x = +w.htail.x + dx; if (w.__auto.vtail && isOn(w, 'vtail')) w.vtail.x = +w.vtail.x + dx; }
  };
  // límites: el morro necesita sitio para la batería y la tapa; detrás, que quepa el ala
  let lo = Math.max(0.10 * L, 0.3 * cr, 40), hi = 0.47 * L, x0 = row.defaults.wing_x * L;
  if (lay === 'tailless' && !isOn(w, 'htail')) { hi = L - cr - 3; lo = Math.min(hi, Math.max(0.12 * L, 40)); x0 = hi - 0.03 * L; }
  if (lay === 'canard') { hi = L - cr + (eng === 'pusher' ? -4 : 0.02 * L); lo = 0.35 * L; x0 = hi; }
  if (lay === 'tandem') { hi = 0.34 * L; lo = 0.1 * L; x0 = 0.17 * L; }
  if (eng === 'edf') { const E = electronics3(T, +w.mass.target_g || 800, +W.span, w), ln = 0.85 * E.edf.d; hi = Math.min(isOn(w, 'htail') ? 0.56 * L : hi, L - ln - 0.12 * L - 9 - cr); lo = Math.min(lo, hi); }
  if (kind === 'twin_boom') { hi = Math.max(lo + 1, L - cr + (eng === 'pusher' ? 8 : 0.14 * cr)); x0 = Math.min(x0, hi); }
  if (kind === 'pod_boom') { hi = Math.max(lo + 1, L - 0.92 * cr); x0 = Math.min(x0, hi); }
  if (lay === 'biplane' || lay === 'triplane') lo = Math.max(lo, 0.13 * L + 0.25 * cr);
  if (T.morro && T.layout === lay && !(eng === 'edf' && T.engines !== 'edf')) return cgMorro(w, T, ctx, mv, pos);
  x0 = clamp(x0, lo, Math.max(lo, hi));
  // batería: err > 0 → hace falta llevarla más adelante de lo posible (el ala debe ir hacia atrás); err < 0 → al revés
  const err = (x) => { mv(x); if (fon(w)) W.z = posZ3(w, pos, T); const B = balance3(w, T, ctx); return B.xb < B.bmin ? B.bmin - B.xb : B.xb > B.bmax ? B.bmax - B.xb : 0; };
  let x = x0, e0 = err(x0);
  if (Math.abs(e0) > 0.5) {
    const end = e0 > 0 ? hi : lo, e1 = err(end);
    if (e1 * e0 > 0) x = end; else { let a = x0, b = end; for (let i = 0; i < 7; i++) { const m = (a + b) / 2, em = err(m); if (em * e0 > 0) a = m; else b = m; } x = b; }
  }
  mv(R(x)); if (fon(w)) W.z = posZ3(w, pos, T); else W.z = 0;
  const B = balance3(w, T, ctx); w.__xb = B.xBest;
  return { ...B, x: +W.x, xRule: x0, pos, lo, hi };
};
/* T.morro = [mínimo, el de siempre, máximo]: de la punta al borde de ataque (la media, si hay varias alas), en cuerdas medias. El ala va en el de siempre y sólo se corre, dentro de
   esos límites, si a la batería no le queda sitio para ajustar hacia los dos lados. Con T.brazo el cuerpo crece o se acorta con ella y el brazo de cola no cambia. */
export const bordeAla = (w) => { const L = wingKinds(w).filter((k) => !['canard', 'tandem'].includes(roleOf(w, k))).map((k) => +w[k].x); return L.reduce((a, b) => a + b, 0) / L.length; };
function cgMorro(w, T, ctx, mv, pos) {
  const cuenta = ctx.cuenta || balance3;                                   // la de la página (equilibrio.js), que la pasa sizing.js
  const c = planOf(w, 'wing').mac, x0 = +w.wing.x, d0 = x0 - bordeAla(w), junto = !!(T.brazo && w.__auto.fuselage && isOn(w, 'htail') && fon(w) && !(w.fuselage.booms && w.fuselage.booms.on !== false) && kindF(w) !== 'pod_boom' && layoutEng(w) !== 'edf');
  const L0 = fon(w) ? +w.fuselage.length : 0, S = ['htail', 'vtail'].filter((k) => isOn(w, k)).map((k) => [w[k], +w[k].x]), z = () => { w.wing.z = fon(w) ? posZ3(w, pos, T) : 0; };
  const pon = (x, k) => { mv(x); if (k) { w.fuselage.length = L0 + x - x0; for (const [s, q] of S) s.x = q + x - x0; } z(); };
  const err = (x, lado) => { pon(x, junto); return faltaSitio(cuenta(w, T, ctx), c, lado); };
  const [a, m, q] = T.morro.map((k) => k * c + d0), x = R(busca(err, a, m, q));
  pon(x, junto); const B = cuenta(w, T, ctx); w.__xb = B.xBest; if (junto) { w.fuselage.length = L0; for (const [s, v] of S) s.x = v; z(); }
  return { ...B, x, xRule: m, pos, lo: a, hi: q };
}
// largo máximo que cabe tumbado en la cama para una pieza de ancho wd (bed_max del servidor)
function diagMax(bed, wd, diag) {
  const [bx, by] = [Math.max(+bed[0], +bed[1]), Math.min(+bed[0], +bed[1])];
  let m = wd <= by ? bx : wd <= bx ? by : 0; if (!diag) return m;
  for (let a = 0.5; a < 90; a += 0.5) { const s = Math.sin(a * D2R), c = Math.cos(a * D2R); m = Math.max(m, Math.min((bx - wd * s) / c, (by - wd * c) / s)); }
  return m;
}
const pieceDims = (w, k, a, b, getAf, extra) => { const q = segmentBox(w, k, a, b, getAf).dims.slice(); q[AXIS[k]] += extra; return q; };
// el servidor parte también A LO LARGO (con tabique y pasadores) un trozo con más cuerda de la que cabe: → tiras necesarias (1 = cabe entero, 0 = ni así)
function strips(w, dims, k) {
  const bed = w.print.bed, ax = AXIS[k], th = dims[k === 'vtail' ? 1 : 2];
  if (fitsBed(dims, bed, ax, w.print.fit_diagonal !== false).ok) return 1;
  if (!isV3(w) || dims[ax] > +bed[2] + 1e-6) return 0;
  const lim = diagMax(bed, th, w.print.fit_diagonal !== false) - 2; if (lim < 40) return 0;
  const n = Math.ceil(dims[0] / (lim - 4)); return n <= 5 ? n : 0;
}
export function longSplit(d, k, ctx) {
  if (k === 'fuselage' || !isV3(d) || !isOn(d, k) || !ctx || !ctx.getAf) return 0;
  let m = 0; const S = segmentsOf(d, k);
  for (let i = 0; i < S.length; i++) { const n = strips(d, pieceDims(d, k, S[i][0], S[i][1], ctx.getAf, tenonExtra(d, k, i, S.length)), k); if (!n) return 0; m = Math.max(m, n); }
  return m > 1 ? m : 0;
}
/* ¿En cuántas partes saca el servidor una pieza que en la vista previa no cabe entera? (0 = no la parte): alas anchas en tiras y tubo de escape en dos */
export function serverSplits(d, p, ctx) {
  if (p.fits) return 1;
  if (p.id === 'duct_tail') { const q = p.dims.slice(); q[0] = q[0] / 2 + 8; return fitsBed(q, d.print.bed, 0).ok ? 2 : 0; }
  return p.kind === p.group && SURFS.includes(p.kind) ? longSplit(d, p.kind, ctx) : 0;
}
/* autoCuts no sabe partir a lo largo ni respeta los cortes obligatorios (quiebros, cola en cruz) cuando algo no cabe entero: esas superficies se
   vuelven a repartir aquí, tramo a tramo, con el menor número de trozos que se puedan imprimir */
function recut(w, k, getAf) {
  const must = cutsOf({ ...w, cuts: { ...w.cuts, [k]: [] } }, k), L = axisLen(w, k), ends = [0, ...must, L], out = [], Lt = w.print.joint === 'tenon' ? +w.print.tenon_len || 0 : 0;
  for (let q = 0; q + 1 < ends.length; q++) {
    const a = ends[q], b = ends[q + 1]; let got = null;
    for (let n = 1; n <= 24 && !got; n++) {
      const P = Array.from({ length: n + 1 }, (_, i) => (i === 0 ? a : i === n ? b : R(a + (b - a) * i / n)));
      if (P.slice(1).every((v, i) => strips(w, pieceDims(w, k, P[i], v, getAf, v < L ? Lt : 0), k) > 0)) got = P.slice(1, -1);
    }
    if (got) out.push(...got);
  }
  return out;
}
// casco con aletas: ningún corte (ni su espiga) encima del escalón, donde el fondo cambia de golpe
function offStep(w, cs, ctx) {
  const bed = w.print.bed, L = +w.fuselage.length, Lt = w.print.joint === 'tenon' ? +w.print.tenon_len || 12 : 0, P = [0, ...cs, L], n = cs.length + 1;
  const ok = (a, b, i) => { const q = pieceDims(w, 'fuselage', a, b, ctx.getAf, i < n - 1 ? Lt : 0), f = fitsBed(q, bed, 0); return b - a >= 40 && f.ok && !f.flat; };
  for (const st of bodyOf(w).F.steps) for (let i = 1; i < n; i++) {
    const c = P[i], lo = Math.floor(st - Lt - 4), hi = Math.ceil(st + 5); if (c <= lo || c >= hi) continue;
    const q = [lo, hi].sort((a, b) => Math.abs(a - c) - Math.abs(b - c)).find((x) => ok(P[i - 1], x, i - 1) && ok(x, P[i + 1], i)); if (q) P[i] = q;
  }
  return P.slice(1, -1);
}
/* Dos cuerpos: ningún corte del ala ni del estabilizador (ni su espiga) entre y0 e y1, la zona de un cuerpo. Dentro, trozos iguales; de y1 a la punta, los menos posibles */
function offBody(w, k, ctx) {
  const y = twinY(w), h = +w.fuselage.width / 2, L = axisLen(w, k), Lt = w.print.joint === 'tenon' ? +w.print.tenon_len || 12 : 0, y1 = Math.min(Math.ceil(y + h + 12), L), y0 = Math.floor(y - h - Lt - 4);
  const ok = (a, b) => { const q = pieceDims(w, k, a, b, ctx.getAf, b < L ? Lt : 0), f = fitsBed(q, w.print.bed, AXIS[k], w.print.fit_diagonal !== false); return f.ok ? !f.flat : strips(w, q, k) > 0; };      // de pie, como se imprimen
  const equal = (a, b, m = 12) => { for (let n = 1; n <= m; n++) { const P = Array.from({ length: n + 1 }, (_, i) => (i === 0 ? a : i === n ? b : R(a + (b - a) * i / n))); if (P.slice(1).every((v, i) => ok(P[i], v))) return P.slice(1, -1); } return null; };
  if (ok(0, L)) return [];
  const out = L - y1 < 25 ? equal(y1, L) || [] : [y1, ...(equal(y1, L) || [])];
  if (ok(0, L - y1 < 25 ? L : y1)) return out;
  return y0 > 25 ? [...(equal(0, y0) || []), y0, ...out] : null;
}
let cutMemo = { key: '', val: null, notes: [] };
function cutsOfAuto(w, ctx) {
  if (!ctx.getAf) return { cuts: clone(w.cuts), notes: [] };
  const key = JSON.stringify([w.wing, w.wing2, w.wing3, w.htail, w.vtail, w.tail, w.fuselage, w.engines, w.print]);
  if (cutMemo.key !== key) {
    let r = null; try { r = autoCuts(w, ctx.getAf); } catch { r = null; }
    if (r) for (const k of SURFS) {
      if (!isOn(w, k)) continue;
      const w2 = { ...w, cuts: { ...w.cuts, [k]: r.cuts[k] || [] } }, S = segmentsOf(w2, k);
      if (S.some(([a, b], i) => b - a < 25 || strips(w2, pieceDims(w2, k, a, b, ctx.getAf, tenonExtra(w2, k, i, S.length)), k) !== 1)) { r.cuts[k] = recut(w2, k, ctx.getAf); if (longSplit({ ...w, cuts: { ...w.cuts, [k]: r.cuts[k] } }, k, ctx)) r.notes = r.notes.filter((t) => !t.startsWith(kindLabel(w, k) + ':')); }
    }
    if (r && isTwin(w)) for (const k of ['wing', 'htail']) { const c = offBody(w, k, ctx); if (c) r.cuts[k] = c; }
    if (r && isOn(w, 'fuselage') && rowOf(kindF(w)).sponsons) r.cuts.fuselage = offStep(w, r.cuts.fuselage || [], ctx);
    cutMemo = { key, val: r ? r.cuts : null, notes: r ? r.notes : [] };
  }
  if (cutMemo.val) for (const k of [...SURFS, 'fuselage']) if (cutMemo.val[k] && (isOn(w, k) || w.cuts[k])) w.cuts[k] = cutMemo.val[k].slice();
  return { cuts: clone(w.cuts), notes: cutMemo.notes, bed: w.print.bed };
}
// «Cortar automático»: los cortes de un avión v3 (también los que se parten a lo largo)
// mandos escritos en el tramo donde de verdad pueden moverse (sin cruzar un quiebro ni tocar el fuselaje): un avión recién elegido no empieza con avisos
export function fitControls(d, ctx) {
  for (const k of wingKinds(d)) {
    const L = +d[k].span / 2, list = Array.isArray(d[k].controls) ? d[k].controls : null, real = ctrlList(d, k, ctx.getAf);
    const fit = (c, r) => { if (!r) return; if (r.sa > c.start * L + 1) c.start = Math.ceil(r.sa / L * 1000 + 1) / 1000; if (r.sb < c.end * L - 1) c.end = Math.floor(r.sb / L * 1000 - 1) / 1000; };
    if (list) for (const c of list) fit(c, real.find((r) => r.id === c.id)); else if (d[k].ailerons && d[k].ailerons.on) fit(d[k].ailerons, real[0]);
  }
}
// en alas muy finas el larguero no llega a la punta: se deja escrito hasta dónde llega, para comprarlo a su medida
export function fitSpars(d, ctx) {
  let cut = false;
  for (const k of wingKinds(d)) for (const sp of d[k].spars || []) for (let it = 0; it < 3; it++) {
    const L = +d[k].span / 2, R0 = sparRuns(d, k, sp, ctx.getAf), q = R0[R0.length - 1], a = Math.max(0, ...dihKinks(d, k)), b = (sp.end == null ? 1 : +sp.end) * L;
    if (!q || q.sb >= b - 0.1 * (b - a)) break;
    sp.end = Math.floor(q.sb / L * 100) / 100; cut = true;
  }
  return cut;
}
// montantes escritos donde de verdad van (strutLayout los corre para que no caigan en un corte ni en un quiebro): así no hay nada que avisar
export function fitStruts(d, ctx) {
  const st = d.struts; if (!st || !st.on) return;
  const S = strutLayout(d, ctx.getAf), hi = Math.min(...wingKinds(d).filter((k) => ['main', 'upper', 'lower', 'middle'].includes(roleOf(d, k))).map((k) => +d[k].span / 2));
  const Y = st.kind === 'wing' ? (S.brace ? [S.brace.s / (+d.wing.span / 2)] : []) : [...new Set(S.wing.map((m) => m.y / hi))];
  if (Y.length) st.y = Y.map((v) => Math.round(v * 1000) / 1000);
}
export function autoCuts3(d, ctx) { const w = clone(d); useAf(ctx.getAf); return cutsOfAuto(w, ctx); }
C.cuts = (w, T, ctx) => cutsOfAuto(w, ctx);

// ================================================================== campos de cada grupo y cálculo completo
export const FIELDS3 = {
  wing: ['wing.root_chord', 'wing.tip_chord', 'wing.sweep', 'wing.dihedral', 'wing.panels'],
  wing2: ['wing2', 'wing3'].flatMap((k) => ['span', 'root_chord', 'tip_chord', 'sweep', 'dihedral', 'x', 'z'].map((f) => `${k}.${f}`)),
  htail: ['htail.span', 'htail.root_chord', 'htail.tip_chord', 'htail.sweep', 'htail.x', 'htail.z', 'tail.vangle'],
  vtail: ['vtail.height', 'vtail.root_chord', 'vtail.tip_chord', 'vtail.sweep', 'vtail.x', 'vtail.z', 'tail.fin_y'],
  fuselage: ['length', 'width', 'height', 'nose', 'tail_w', 'tail_h', 'hatch.x0', 'hatch.len', 'canopy.x0', 'canopy.len', 'canopy.w', 'canopy.h', 'booms.y', 'booms.d', 'boom.d', 'twin.y'].map((f) => 'fuselage.' + f),
  power: ['prop_d', 'edf_d', 'motor_d', 'motor_len', 'nac_d', 'nac_len', 'y', 'x', 'h', 'pattern'].map((f) => 'engines.' + f).concat('fuselage.firewall.pattern'),
  gear: ['gear.wheel_d', 'gear.wire_d', 'gear.track', 'gear.main_x', 'gear.h'],
  cg: ['wing.x', 'wing.z'],
  mass: ['mass.target_g', 'mass.battery_g', 'mass.battery_len', 'mass.motor_g', 'mass.servo_g', 'mass.rx_esc_g'],
  cuts: ['cuts.wing', 'cuts.wing2', 'cuts.wing3', 'cuts.htail', 'cuts.vtail', 'cuts.fuselage'],
};
export const LABEL3 = { wing: 'Ala principal', wing2: 'Otras alas', htail: 'Cola horizontal', vtail: 'Derivas', fuselage: 'Cuerpo y cabina', power: 'Motores', gear: 'Tren', cg: 'Posición del ala (CG)', mass: 'Peso y equipo', cuts: 'Cortes' };
export const GROUPS3 = Object.keys(FIELDS3);
// ¿tiene sentido este campo en este diseño? (p. ej. canopy.x0 sin cabina no se escribe)
function live(w, p) {
  const [a, b, c] = p.split('.');
  if (a === 'wing2' || a === 'wing3') return isOn(w, a);
  if (a === 'htail') return isOn(w, 'htail');
  if (a === 'vtail') return isOn(w, 'vtail');
  if (p === 'tail.vangle') return isVTail(w);
  if (p === 'tail.fin_y') return !!w.tail && twinFins(w);
  if (p === 'wing.panels') return shapeOf(w.wing) === 'panels';
  if (a === 'fuselage') {
    if (b === 'canopy') return !!(w.fuselage.canopy && w.fuselage.canopy.on);
    if (b === 'twin') return isTwin(w);
    if (b === 'booms') return w.fuselage.kind === 'twin_boom';
    if (b === 'boom') return w.fuselage.kind === 'pod_boom';
    if (b === 'hatch') return !!(w.fuselage.hatch && w.fuselage.hatch.on);
    return true;
  }
  if (a === 'cuts' && (b === 'wing2' || b === 'wing3')) return isOn(w, b);
  if (a === 'engines') return !!w.engines && w.engines[b] !== undefined;
  if (a === 'gear') return !!w.gear && w.gear.kind !== 'none' && w.gear[b] !== undefined;
  return true;
}
// semillas fijas de lo que está en AUTO: el resultado no depende de los valores anteriores
function seed(w, T, auto) {
  const b = +w.wing.span, S = b * b / T.AR;
  w.__auto = auto; w.__xb = 0;
  w.tail = { type: 'conventional', vangle: 38, fins: 1, fin_y: 0, cant: 0, ventral: 0, ...(w.tail || {}) };
  if (auto.mass) w.mass.target_g = R(T.load * S / 1e4, 10);
  if (auto.wing) C.wing(w, T);
  const kind = kindF(w), row = rowOf(kind), Lk = bodyLen(T, kind);
  if (auto.fuselage) {
    Object.assign(w.fuselage, { length: R(Lk * b, 5), width: kind === 'profile' ? 12 : R(((T.fuselage === kind && T.fusW) || row.defaults.width * Lk) * b), height: R(((T.fuselage === kind && T.fusH) || row.defaults.height * Lk) * b), nose: 100, tail_w: 20, tail_h: 24 });
    if (kind === 'twin_boom') w.fuselage.booms = { on: true, y: R(0.16 * b), d: 10 };
    if (kind === 'pod_boom') w.fuselage.boom = { d: 10 };
    if (isTwin(w)) w.fuselage.twin.y = R(0.123 * b);
    const c = w.fuselage.canopy; if (c && c.on) { delete c.x0; delete c.len; delete c.w; delete c.h; }
  }
  const L = +w.fuselage.length;
  if (auto.cg) { w.wing.x = R(row.defaults.wing_x * L); w.wing.z = 0; }
  const cr = +w.wing.root_chord, xe = xTailEnd(w, T);
  if (auto.wing2) for (const k of ['wing2', 'wing3']) if (isOn(w, k)) Object.assign(w[k], { span: 0.9 * b, root_chord: 0.9 * cr, tip_chord: 0.8 * cr, sweep: 0, dihedral: 0, x: +w.wing.x, z: +w.wing.z + cr });
  if (auto.htail) { Object.assign(w.htail, { span: 0.35 * b, root_chord: 0.11 * b, tip_chord: 0.08 * b, sweep: 0.015 * b, x: xe - 0.12 * b, z: 0 }); if (isVTail(w)) w.tail.vangle = 38; }
  if (auto.vtail) { Object.assign(w.vtail, { height: 0.14 * b, root_chord: 0.12 * b, tip_chord: 0.07 * b, sweep: 0.04 * b, x: xe - 0.12 * b, z: 0.1 * +w.fuselage.height }); w.tail.fin_y = 0; }
  if (auto.power) w.engines = { layout: layoutEng(w), ...(w.engines && has(w.engines.push) ? { push: w.engines.push } : {}), ...(w.engines && w.engines.on ? { on: w.engines.on } : {}), ...(w.engines && w.engines.mount ? { mount: w.engines.mount } : {}), ...(w.engines && has(w.engines.intake) ? { intake: w.engines.intake } : {}) };
  if (auto.gear && w.gear) { const g = w.gear; w.gear = { kind: g.kind || 'none', ...(has(g.spats) ? { spats: g.spats } : {}), ...(has(g.nose_x) ? { nose_x: g.nose_x } : {}) }; }
  if (auto.cuts) for (const k of Object.keys(w.cuts)) if (k !== 'pod' && k !== 'float') w.cuts[k] = [];
}
// envergadura mayor de las alas principales (la que usa Vv)
const bRef = (w) => { const m = wingKinds(w).filter((k) => roleOf(w, k) !== 'canard').map((k) => +w[k].span); return Math.max(...m, 1); };

/* Calcula en w (diseño de trabajo) los grupos auto → {grupo: datos para las explicaciones} */
export function derive(w, T, ctx, auto) {
  useAf(ctx.getAf);
  const info = {}, tails = ['t', 'cruciform'].includes(tailType(w)) ? ['vtail', 'htail', 'vtail'] : ['htail', 'vtail'];
  seed(w, T, auto);
  const order = ['wing', 'power', 'fuselage', 'wing2', ...tails, 'gear', 'mass', 'cg'];
  for (let it = 0, was = ''; it < 4; it++) { if (auto.cuts && it > 1) info.cuts = C.cuts(w, T, ctx); for (const g of order) if (auto[g]) info[g] = C[g](w, T, ctx); if (T.pila && it > 0) { const now = JSON.stringify(w); if (now === was) break; was = now; } }      // (con las medidas de ahora, si una vuelta no cambió nada ya está)
  // última vuelta sin mover el ala: cabina, tapa, colas, tren y cortes quedan ajustados a su sitio definitivo
  const last = () => { for (const g of ['fuselage', 'wing2', ...tails, 'cuts', 'power', 'gear', 'mass']) if (auto[g]) info[g] = C[g](w, T, ctx); info.balance = balance3(w, T, ctx); };
  last();
  // dos cuerpos y cuerpos nuevos: si esa última vuelta ha dejado el avión pidiendo plomo, se corre el ala de 5 en 5 mm (como mucho 8 veces) antes que pedirlo
  if (auto.cg && isNew(w) && info.balance.ballast > 0) {
    let best = null; const x0 = +w.wing.x, sg = Math.sign(info.balance.bmin - info.balance.xb) || 1, put = (x) => { w.wing.x = x; if (fon(w)) w.wing.z = posZ3(w, (w.assist && w.assist.pos) || T.pos || 'high', T); last(); return info.balance.ballast; }, g0 = info.balance.ballast;
    for (let i = 1; i <= 8; i++) { const x = x0 + 5 * i * sg; if (x < info.cg.lo || x > info.cg.hi) break; const g = put(x); if (!best || g < best[0]) best = [g, x]; if (!(g > 0)) break; }
    if (!best || best[0] >= g0) put(x0); else if (+w.wing.x !== best[1]) put(best[1]);
  }
  delete w.__auto; delete w.__xb;
  return info;
}
export function valuesOf(w, groups) {
  const vals = {};
  for (const g of groups) for (const p of FIELDS3[g]) { if (!live(w, p)) continue; const v = p.split('.').reduce((a, k) => (a == null ? undefined : a[k]), w); if (v !== undefined) vals[p] = clone(v); }
  return vals;
}
export { bRef, layoutEng, kindF, live as fieldLive };
