// Taller de aviones RC — tarjeta flotante de propiedades (anexo 3 §B «Propiedades…»): los parámetros de UN elemento (ala, mando, cola,
// fuselaje, costilla, larguero, junta…) con deslizador + número, deshacer y «Quitar». Se abre junto al clic y se puede arrastrar.
// Los cambios van al diseño de la página (mismo historial: Ctrl+Z también vale) y la vista 3D se actualiza al momento.
import { esc, fmt, numField, chkField, segField, selField, paintRange, status } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { getPath, setPath, clamp, axisLen, cutsOf, ribStations, isFW, isOn, KIND_LABEL, kindLabel, isWingKind, roleOf, isVTail, twinFins, tailType, effective, shapeOf } from './geom.js?v=3';
import { useAf } from './bodygeo.js?v=1';
import { variant } from './sizing.js?v=3';
import { twinY } from './twin.js?v=1';
import { setField, fieldValue, refreshField } from './fwpanels.js?v=2';
import {
  CTRL_TYPES, CTRL_ORDER, TAIL_CTRL, SERVOS, STRUCT_MODES, SPAR_KINDS, sparKindOf, listControls, controlById, controlRoom, setControlType, removeControl,
  setControlProps, setStructureMode, setSparKind, ribList, r1,
} from './ctrlmodel.js?v=2';

export const SPAR_DS = [3, 4, 5, 6, 8, 10];
const r3 = (v) => Math.round(v * 1000) / 1000;
const NAME_K = { wing2: 'de la otra ala', wing3: 'de la tercera ala', wing: 'del ala', htail: 'de la cola horizontal', vtail: 'de la deriva', winglets: 'de las derivas de punta' };

// dibujitos de los tipos de refuerzo (en planta) y de larguero (en sección), para el menú y la tarjeta
export function structSvg(id, w = 30, h = 14) {
  const o = `<svg class="mini" viewBox="0 0 30 14" width="${w}" height="${h}" aria-hidden="true">`;
  const box = '<rect x="1" y="1.5" width="28" height="11" rx="2"';
  if (id === 'solid') return `${o}${box} class="fill"/></svg>`;
  if (id === 'shell') return `${o}${box} class="skin"/>${[7, 13, 19, 25].map((x) => `<line x1="${x}" y1="2" x2="${x}" y2="12" class="rib"/>`).join('')}</svg>`;
  if (id === 'skeleton') return `${o}<line x1="1" y1="2" x2="29" y2="2" class="edge"/><line x1="1" y1="12" x2="29" y2="12" class="edge"/><line x1="1" y1="5.5" x2="29" y2="5.5" class="spar"/>${[2, 9, 16, 23, 28].map((x) => `<line x1="${x}" y1="2" x2="${x}" y2="12" class="rib"/>`).join('')}</svg>`;
  if (id === 'geodesic') return `${o}${box} class="skin"/>${[-6, 2, 10, 18, 26].map((x) => `<line x1="${x}" y1="12" x2="${x + 10}" y2="2" class="rib"/><line x1="${x}" y1="2" x2="${x + 10}" y2="12" class="rib"/>`).join('')}</svg>`;
  return '';
}
export function sparSvg(id) {
  const o = '<svg class="mini sq" viewBox="0 0 14 14" width="14" height="14" aria-hidden="true">';
  if (id === 'tube') return `${o}<circle cx="7" cy="7" r="5" class="ring"/></svg>`;
  if (id === 'rod') return `${o}<circle cx="7" cy="7" r="5" class="dot"/></svg>`;
  if (id === 'strip') return `${o}<rect x="5.5" y="1" width="3" height="12" class="dot"/></svg>`;
  if (id === 'printed') return `${o}<path d="M2 1.5h10M2 12.5h10M7 1.5v11" class="ibeam"/></svg>`;
  return '';
}

// ------------------------------------------------------------------ qué campos tiene cada elemento
const F = (p, l, u, min, max, step, h, extra = {}) => ({ k: 'num', p, l, u, min, max, step, h, ...extra });
// «Quitar» o cambiar una parte entera: mismo cálculo que «Armar por partes», escrito sobre el diseño que ya está abierto
export function swapPart(d, part, val) {
  const v = variant(d, part, val, { getAf: useAf() });
  if (v.why) return v.why;
  for (const k of Object.keys(d)) delete d[k];
  Object.assign(d, v.d);
  return '';
}
const eget = (p) => (d) => getPath(effective(d), p);
const structOpts = () => STRUCT_MODES.map((m) => [m.id, `${structSvg(m.id, 22, 11)}<span>${esc(m.t)}</span>`]);
function structFields(d, kind) {
  const base = kind === 'winglets' ? 'winglets.structure' : `${kind}.structure`, st = getPath(d, base) || {}, m = st.mode || 'solid';
  const out = [{ k: 'seg', p: `${base}.mode`, l: 'Estructura', opts: structOpts(), cls: 'structseg', h: (STRUCT_MODES.find((x) => x.id === m) || {}).h,
    get: (dd) => (getPath(dd, base) || {}).mode || 'solid', set: (dd, v) => setStructureMode(dd, kind, v) }];
  if (kind === 'winglets') return out;
  if (m === 'shell' || m === 'geodesic') out.push(F(`${base}.wall`, 'Grosor de la piel', 'mm', 0.4, 3, 0.1, '0,8–1,2 mm es lo normal.'));
  if (m !== 'solid') {
    out.push(F(`${base}.rib_spacing`, m === 'geodesic' ? 'Separación de la celosía' : 'Separación de costillas', 'mm', 20, 150, 5, 'Más juntas = más rígido y más pesado.'));
    out.push(F(`${base}.rib_t`, 'Grosor de costilla', 'mm', 0.4, 3, 0.1));
  }
  return out;
}

/* Especificación de la tarjeta de un elemento: {title, sub, fields:[…], remove: {t, fn(d) → mensaje}|null, color}
   El campo puede traer get(d)/set(d, v) propios (posición de una costilla, inicio de un mando…). */
export function propsSpec(el, d, ctx) {
  const fw = isFW(d), t = el.type;
  if (t === 'control') {
    const c = controlById(d, el.ctrl.id);
    if (!c) return null;
    const T = CTRL_TYPES[c.type] || CTRL_TYPES.aileron, spoiler = c.type === 'spoiler', id = () => el.ctrl.id;
    const room = (dd) => controlRoom(dd, id()), minF = 30 / (+d.wing.span / 2);
    const cur = (dd) => controlById(dd, id()) || {};
    const prop = (key) => ({ get: (dd) => cur(dd)[key], set: (dd, v) => setControlProps(dd, id(), { [key]: v }) });
    const types = CTRL_ORDER.filter((k) => k !== 'elevon' || fw || c.type === 'elevon' || (d.tail || {}).type === 'none');
    const fields = [
      { k: 'seg', p: '_c.type', l: 'Tipo', opts: types.map((k) => [k, CTRL_TYPES[k].t]), get: (dd) => cur(dd).type,
        set: (dd, v) => { const nid = setControlType(dd, id(), v); if (nid) el.ctrl = { id: nid }; }, h: T.h },
      F('_c.start', 'Empieza en', '% semiala', 0, 100, 0.5, 'Desde el centro del avión (0 %) hacia la punta (100 %).', { pct: true, get: (dd) => cur(dd).start,
        set: (dd, v) => { const cc = cur(dd), r = room(dd); setControlProps(dd, id(), { start: r3(clamp(v, r.lo, cc.end - minF)) }); } }),
      F('_c.end', 'Termina en', '% semiala', 0, 100, 0.5, '', { pct: true, get: (dd) => cur(dd).end,
        set: (dd, v) => { const cc = cur(dd), r = room(dd); setControlProps(dd, id(), { end: r3(clamp(v, cc.start + minF, r.hi)) }); } }),
      spoiler ? F('_c.hinge', 'Borde delantero', '% cuerda', 20, 65, 1, 'El spoiler va encima del ala, de aquí a 15 % más atrás.', { pct: true, ...prop('hinge') })
        : F('_c.hinge', 'Bisagra', '% cuerda', 50, 92, 1, '75 % = el último cuarto del ala es móvil.', { pct: true, ...prop('hinge') }),
      F('_c.gap', 'Holgura', 'mm', 0.3, 3, 0.1, 'Hueco para que se mueva libre.', prop('gap')),
      ...servoFields('_c.servo', d, {
        get: (dd, k) => (cur(dd).servo || {})[k],
        set: (dd, k, v) => setControlProps(dd, id(), { servo: { [k]: v } }),
      }),
    ];
    return { title: `${T.t} ${el.side < 0 ? 'izquierdo' : 'derecho'}`, sub: 'En los dos lados', fields,
      remove: { t: `Quitar este ${T.t.toLowerCase()}`, fn: (dd) => { removeControl(dd, el.ctrl.id); return `${T.t} quitado.`; } } };
  }
  if (t === 'elevator' || t === 'rudder') {
    const C = TAIL_CTRL[t], base = C.path;
    if (!getPath(d, base) || !getPath(d, `${base}.on`)) return null;
    return { title: C.t, sub: C.h, fields: [
      F(`${base}.hinge`, 'Bisagra', '% cuerda', 40, 90, 1, 'Dónde empieza la parte móvil.', { pct: true }),
      F(`${base}.gap`, 'Holgura', 'mm', 0.3, 3, 0.1, 'Hueco para que se mueva libre.'),
      ...servoFields(`${base}.servo`, d, {
        get: (dd, k) => (getPath(dd, `${base}.servo`) || {})[k],
        set: (dd, k, v) => setPath(dd, `${base}.servo`, { on: false, size: '9g', at: 0.5, ...(getPath(dd, `${base}.servo`) || {}), [k]: v }),
      }),
    ], remove: { t: `Quitar el ${C.t.toLowerCase()}`, fn: (dd) => { setPath(dd, `${base}.on`, false); return `${C.t} quitado.`; } } };
  }
  if (t === 'wing') {
    const k = isWingKind(el.surface) ? el.surface : 'wing', main = k === 'wing';
    if (!isOn(d, k)) return null;
    const fields = [
      { k: 'af', p: `${k}.airfoil`, l: 'Perfil' },
      F(`${k}.span`, 'Envergadura', 'mm', main ? 300 : 120, 2500, 10, 'De punta a punta.', { lo: main ? 100 : 60, hi: 5000 }),
      F(`${k}.root_chord`, 'Cuerda en la raíz', 'mm', main ? 60 : 30, 350, 1, '', { lo: 15, hi: 800 }),
      ...(shapeOf(d[k]) === 'elliptic' ? [] : [F(`${k}.tip_chord`, 'Cuerda en la punta', 'mm', main ? 30 : 20, 350, 1, '', { lo: 10, hi: 800 })]),
      fw ? F('wing._sweep_deg', 'Flecha', '°', 0, 40, 0.5, 'Ángulo del borde de ataque hacia atrás.')
        : F(`${k}.sweep`, 'Flecha', 'mm', -50, 300, 1, 'Cuánto se retrasa la punta. 0 = ala recta.', { lo: -300, hi: 800 }),
      F(`${k}.dihedral`, 'Diedro', '°', -5, 12, 0.5, 'Más diedro = más estable.', { lo: -25, hi: 40 }),
      F(`${k}.twist`, 'Torsión', '°', fw ? -8 : -6, fw ? 2 : 3, 0.1, fw ? 'Si la mueves a mano se apaga la torsión automática.' : 'Negativo: la punta con menos ángulo (−1 a −3°).', { lo: -10, hi: 10 }),
      ...(main ? [] : [F(`${k}.x`, 'Distancia desde el morro', 'mm', 0, 1500, 1, '', { lo: -100, hi: 4000 }), F(`${k}.z`, 'Altura', 'mm', -200, 300, 1, '', { lo: -600, hi: 800 })]),
      ...structFields(d, k),
    ];
    const n = kindLabel(d, k), lay3 = isOn(d, 'wing3');
    return { title: n, sub: 'El ala entera', fields, remove: main ? null : { t: `Quitar ${n.toLowerCase().startsWith('ala') ? 'el ' : 'el '}${n.toLowerCase()}`, fn: (dd) => { swapPart(dd, 'layout', lay3 ? 'biplane' : 'conventional'); return `${n}: quitada.`; } } };
  }
  if (t === 'octrl') {
    const k = el.surface, s = d[k]; if (!isWingKind(k) || !isOn(d, k)) return null;
    const list = Array.isArray(s.controls) && s.controls.length, b = list ? `${k}.controls.0` : `${k}.ailerons`;
    if (!list && !(s.ailerons || {}).on) return null;
    return { title: list ? 'Elevador' : 'Alerones', sub: 'En los dos lados', fields: [
      F(`${b}.start`, 'Empieza en', '% semiala', 0, 90, 1, '', { pct: true }), F(`${b}.end`, 'Termina en', '% semiala', 10, 100, 1, '', { pct: true }), F(`${b}.hinge`, 'Bisagra', '% cuerda', 50, 90, 1, '', { pct: true })],
    remove: { t: 'Quitar este mando', fn: (dd) => { if (list) dd[k].controls = []; else dd[k].ailerons.on = false; return 'Mando quitado.'; } } };
  }
  // ---- partes del cuerpo (v3)
  if (t === 'canopy') {
    const c = effective(d).fuselage.canopy; if (!c || !c.on) return null;
    const dome = !['cabin', 'airliner'].includes(c.kind);
    return { title: 'Cabina', sub: dome ? 'Pieza aparte: en transparente o pintada' : 'Ventanas grabadas en el cuerpo', fields: dome ? [
      F('fuselage.canopy.x0', 'Empieza en', 'mm del morro', 0, 800, 1, '', { hi: 3500, get: eget('fuselage.canopy.x0') }), F('fuselage.canopy.len', 'Largo', 'mm', 40, 400, 1, '', { lo: 25, hi: 1500, get: eget('fuselage.canopy.len') }),
      F('fuselage.canopy.w', 'Ancho', 'mm', 15, 150, 1, '', { lo: 12, hi: 400, get: eget('fuselage.canopy.w') }), F('fuselage.canopy.h', 'Alto', 'mm', 0, 120, 1, 'Cuánto sobresale del lomo.', { hi: 400, get: eget('fuselage.canopy.h') }),
      ...(c.kind === 'open' ? [] : [{ k: 'chk', p: 'fuselage.canopy.hatch', l: 'Tapa de batería', get: eget('fuselage.canopy.hatch') }])] : [], remove: { t: 'Quitar la cabina', fn: (dd) => { swapPart(dd, 'canopy', 'none'); return 'Cabina quitada.'; } } };
  }
  if (t === 'cowl') {
    const c = effective(d).fuselage.cowl; if (!c || c.kind === 'none') return null;
    return { title: 'Carenado del motor', sub: 'Atornillado delante del cuerpo', fields: [
      { k: 'seg', p: 'fuselage.cowl.kind', l: 'Forma', opts: [['round', 'Redondo'], ['radial', 'Radial'], ['scoop', 'Con toma']], get: eget('fuselage.cowl.kind') }, F('fuselage.cowl.len', 'Largo', 'mm', 20, 120, 1, 'Tiene que tapar el motor.', { lo: 12, hi: 250, get: eget('fuselage.cowl.len') })],
    remove: { t: 'Quitar el carenado', fn: (dd) => { swapPart(dd, 'cowl', 'none'); return 'Carenado quitado.'; } } };
  }
  if (t === 'engine') {
    const e = effective(d).engines; if (!e || e.layout === 'none') return null;
    const edf = e.layout === 'edf' || e.layout === 'edf_pods', G = (n) => ({ get: eget(`engines.${n}`) }), many = ['twin', 'quad', 'edf_pods'].includes(e.layout);
    return { title: edf ? 'Turbina' : many ? 'Motores' : 'Motor y hélice', sub: 'El soporte se imprime', fields: [
      edf ? F('engines.edf_d', 'Diámetro de la turbina', 'mm', 40, 90, 1, '', { lo: 27, hi: 130, ...G('edf_d') }) : F('engines.prop_d', 'Diámetro de la hélice', 'mm', 76, 400, 1, '25,4 mm = 1 pulgada.', { lo: 40, hi: 700, ...G('prop_d') }),
      ...(many ? [F('engines.y.0', 'Posición en el ala', '% semiala', 12, 80, 1, '', { pct: true, ...G('y.0') })] : []), ...(e.layout === 'quad' ? [F('engines.y.1', 'Posición de los de fuera', '% semiala', 20, 90, 1, '', { pct: true, ...G('y.1') })] : []),
      ...(e.layout === 'twin' || e.layout === 'quad' ? [F('engines.nac_d', 'Grosor de la góndola', 'mm', 28, 90, 1, '', { lo: 18, hi: 160, ...G('nac_d') }), F('engines.nac_len', 'Largo de la góndola', 'mm', 60, 250, 1, '', { lo: 40, hi: 500, ...G('nac_len') })] : []),
      ...(e.layout === 'pylon' ? [F('engines.h', 'Altura del pilón', 'mm', 40, 300, 1, '', { lo: 15, hi: 400, get: (dd) => +(dd.engines || {}).h || Math.round(+eget('engines.prop_d')(dd) / 2 + 15) }), { k: 'chk', p: 'engines.push', l: 'Hélice detrás', ...G('push') }] : [])],
    remove: { t: 'Quitar el motor (planeador)', fn: (dd) => swapPart(dd, 'engines', 'none') || 'Motor quitado: ahora es un planeador.' } };
  }
  if (t === 'gear') {
    const g = effective(d).gear; if (!g || g.kind === 'none') return null;
    const wh = ['tricycle', 'taildragger'].includes(g.kind), G = (n) => ({ get: eget(`gear.${n}`) });
    return { title: { tricycle: 'Tren triciclo', taildragger: 'Tren con patín de cola', skid: 'Patín de panza', floats: 'Flotadores', hull: 'Flotadores de punta' }[g.kind], sub: wh ? 'Ruedas impresas, patas de alambre' : 'En LW-PLA', fields: [
      ...(wh ? [F('gear.wheel_d', 'Diámetro de las ruedas', 'mm', 30, 120, 1, '', { lo: 20, hi: 160, ...G('wheel_d') }), { k: 'chk', p: 'gear.spats', l: 'Ruedas carenadas', ...G('spats') }, F('gear.wire_d', 'Alambre', 'mm', 2, 5, 0.5, '', { lo: 1.5, hi: 6, ...G('wire_d') })] : []),
      ...(wh || g.kind === 'floats' ? [F('gear.track', 'Separación', '% envergadura', 10, 45, 1, '', { pct: true, lo: 8, hi: 60, ...G('track') })] : [])],
    remove: { t: g.kind === 'floats' ? 'Quitar los flotadores' : 'Quitar el tren', fn: (dd) => { swapPart(dd, 'gear', 'none'); return 'Tren quitado: se lanza a mano y aterriza de panza.'; } } };
  }
  if (t === 'strut') {
    if (!d.struts || d.struts.on === false) return null;
    const G = (n) => ({ get: eget(`struts.${n}`) }), many = isOn(d, 'wing2');
    return { title: 'Montantes', sub: 'Todos iguales', fields: [
      ...(many ? [{ k: 'seg', p: 'struts.kind', l: 'Forma', opts: [['I', 'I'], ['N', 'N'], ['V', 'V'], ['X', 'X']], ...G('kind') }] : []), F('struts.y.0', 'Posición', '% semiala', 15, 92, 1, '', { pct: true, ...G('y.0') }),
      F('struts.chord', 'Ancho', 'mm', 6, 40, 1, '', { hi: 60, ...G('chord') }), F('struts.t', 'Grosor', 'mm', 2, 8, 0.5, '', { hi: 12, ...G('t') })],
    remove: { t: 'Quitar los montantes', fn: (dd) => { swapPart(dd, 'struts', 'none'); return 'Montantes quitados.'; } } };
  }
  if (t === 'boom') {
    const f = effective(d).fuselage; if (!f.boom && !f.booms) return null;
    return { title: f.booms ? 'Largueros de cola' : 'Tubo de cola', sub: 'Tubo de carbono, a medida', fields: f.booms ? [F('fuselage.booms.y', 'Separación del centro', 'mm', 50, 400, 1, 'La hélice tiene que caber en medio.', { lo: 20, hi: 1200, get: eget('fuselage.booms.y') }), F('fuselage.booms.d', 'Diámetro', 'mm', 6, 20, 1, '', { lo: 4, hi: 30, get: eget('fuselage.booms.d') })]
      : [F('fuselage.boom.d', 'Diámetro', 'mm', 6, 20, 1, '', { lo: 4, hi: 30, get: eget('fuselage.boom.d') })], remove: null };
  }
  if (t === 'htail') {
    if (!isOn(d, 'htail')) return null;
    return { title: kindLabel(d, 'htail'), sub: isVTail(d) ? 'Estabilizador y deriva a la vez' : '', fields: [
      ...(isVTail(d) ? [F('tail.vangle', 'Ángulo de la V', '°', 25, 50, 1, '', { lo: 10, hi: 60 })] : []),
      { k: 'af', p: 'htail.airfoil', l: 'Perfil' },
      F('htail.span', 'Envergadura', 'mm', 100, 800, 5, '', { lo: 40, hi: 2000 }),
      F('htail.root_chord', 'Cuerda en la raíz', 'mm', 30, 250, 1, '', { lo: 10, hi: 600 }),
      F('htail.tip_chord', 'Cuerda en la punta', 'mm', 20, 250, 1, '', { lo: 5, hi: 600 }),
      F('htail.sweep', 'Flecha', 'mm', -30, 150, 1, '', { lo: -300, hi: 500 }),
      F('htail.dihedral', 'Diedro', '°', -10, 20, 0.5, 'Normalmente 0.', { lo: -45, hi: 45 }),
      F('htail.x', 'Distancia desde el morro', 'mm', 200, 1800, 1, 'Más atrás = más estable.', { lo: 0, hi: 4000 }),
      F('htail.z', 'Altura', 'mm', -80, 150, 1, '', { lo: -400, hi: 400 }),
      ...structFields(d, 'htail'),
    ], remove: isVTail(d) ? null : { t: 'Quitar la cola horizontal', fn: (dd) => { dd.htail.on = false; return 'Cola horizontal quitada.'; } } };
  }
  if (t === 'vtail') {
    if (!isOn(d, 'vtail')) return null;
    return { title: kindLabel(d, 'vtail'), sub: twinFins(d) ? 'Las dos iguales' : '', fields: [
      ...(twinFins(d) && tailType(d) !== 'h' ? [F('tail.cant', 'Inclinación hacia fuera', '°', 0, 30, 1, '', { lo: -30, hi: 45 })] : []),
      { k: 'af', p: 'vtail.airfoil', l: 'Perfil' },
      F('vtail.height', 'Altura', 'mm', 40, 400, 1, '', { lo: 10, hi: 1000 }),
      F('vtail.root_chord', 'Cuerda abajo', 'mm', 30, 300, 1, '', { lo: 10, hi: 600 }),
      F('vtail.tip_chord', 'Cuerda arriba', 'mm', 20, 300, 1, '', { lo: 5, hi: 600 }),
      F('vtail.sweep', 'Inclinación hacia atrás', 'mm', -30, 250, 1, '', { lo: -300, hi: 600 }),
      F('vtail.x', 'Distancia desde el morro', 'mm', 200, 1800, 1, '', { lo: 0, hi: 4000 }),
      F('vtail.z', 'Altura de la base', 'mm', -50, 150, 1, '', { lo: -400, hi: 400 }),
      ...structFields(d, 'vtail'),
    ], remove: { t: 'Quitar la deriva', fn: (dd) => { dd.vtail.on = false; return 'Deriva quitada.'; } } };
  }
  if (t === 'fuselage') {
    if (!isOn(d, 'fuselage')) return null;
    return { title: 'Cuerpo', sub: '', fields: [
      F('fuselage.length', 'Largo', 'mm', 200, 2000, 5, '', { lo: 80, hi: 4000 }),
      F('fuselage.width', 'Ancho', 'mm', 30, 200, 1, 'Que quepan batería, receptor y servos.', { lo: 15, hi: 500 }),
      F('fuselage.height', 'Alto', 'mm', 30, 200, 1, '', { lo: 15, hi: 500 }),
      ...(twinY(d) ? [F('fuselage.twin.y', 'Separación del centro', 'mm', 100, 400, 1, 'Los dos cuerpos cambian a la vez.', { lo: 40, hi: 1500 })] : []),
      ...((d.fuselage.kind || 'classic') !== 'classic' ? [] : [F('fuselage.nose', 'Largo del morro', 'mm', 20, 400, 1, '', { lo: 5, hi: 1500 }),
      F('fuselage.tail_w', 'Ancho al final', 'mm', 5, 100, 1, '', { lo: 2, hi: 400 }),
      F('fuselage.tail_h', 'Alto al final', 'mm', 5, 100, 1, '', { lo: 2, hi: 400 }),
      F('fuselage.round', 'Redondez', '%', 0, 100, 5, '0 % = caja, 100 % = óvalo.', { pct: true })]),
      F('fuselage.wall', 'Grosor de la pared', 'mm', 0.6, 3, 0.1),
      ...((d.fuselage.kind || 'classic') !== 'classic' ? [] : [{ k: 'chk', p: 'fuselage.firewall.on', l: 'Cortafuegos' }]),
    ], remove: { t: 'Quitar el cuerpo', fn: (dd) => { dd.fuselage.on = false; return 'Cuerpo quitado.'; } } };
  }
  if (t === 'hatch') {
    if (!isOn(d, 'fuselage') || !d.fuselage.hatch.on) return null;
    return { title: 'Tapa de batería', sub: '', fields: [
      F('fuselage.hatch.x0', 'Empieza en', 'mm', 0, 600, 1, 'Distancia desde el morro.', { hi: 4000 }),
      F('fuselage.hatch.len', 'Largo', 'mm', 30, 400, 1, 'Que quepa tu batería con holgura.', { lo: 10, hi: 2000 }),
    ], remove: { t: 'Quitar la tapa', fn: (dd) => { dd.fuselage.hatch.on = false; return 'Tapa quitada.'; } } };
  }
  if (t === 'pod') {
    if (!fw || !d.pod || !d.pod.on) return null;
    return { title: 'Cápsula de batería', sub: 'Con la batería y la electrónica', fields: [
      F('pod._ahead', 'Sobresale por delante', 'mm', -40, 120, 1, 'Cuánto asoma delante del borde de ataque central.'),
      F('pod.length', 'Largo', 'mm', 60, 400, 1, '', { lo: 20, hi: 1000 }),
      F('pod.width', 'Ancho', 'mm', 20, 150, 1, '', { lo: 10, hi: 400 }),
      F('pod.height', 'Alto', 'mm', 10, 100, 1, '', { lo: 5, hi: 300 }),
      F('pod.round', 'Redondez', '%', 0, 100, 5, '', { pct: true }),
      F('pod.wall', 'Pared', 'mm', 0.6, 3, 0.1),
    ], remove: { t: 'Quitar la cápsula', fn: (dd) => { dd.pod.on = false; return 'Cápsula quitada.'; } } };
  }
  if (t === 'winglet') {
    if (!fw || !d.winglets || !d.winglets.on) return null;
    return { title: 'Derivas de punta', sub: 'Las dos iguales', fields: [
      { k: 'af', p: 'winglets.airfoil', l: 'Perfil' },
      F('winglets.height', 'Altura', 'mm', 30, 250, 1, '', { lo: 10, hi: 600 }),
      F('winglets.root_chord', 'Cuerda abajo', 'mm', 30, 250, 1, '', { lo: 10, hi: 600 }),
      F('winglets.tip_chord', 'Cuerda arriba', 'mm', 15, 250, 1, '', { lo: 5, hi: 600 }),
      F('winglets.sweep', 'Flecha', 'mm', 0, 150, 1, '', { lo: -100, hi: 400 }),
      F('winglets.cant', 'Inclinación hacia fuera', '°', 0, 20, 1, '0 = vertical.'),
      ...structFields(d, 'winglets'),
    ], remove: { t: 'Quitar las derivas de punta', fn: (dd) => { dd.winglets.on = false; return 'Derivas de punta quitadas.'; } } };
  }
  if (t === 'motor') {
    if (!fw || !d.motor || d.motor.mount !== 'pusher') return null;
    return { title: 'Motor y bancada', sub: 'Hélice detrás', fields: [
      F('motor.prop_d', 'Diámetro de la hélice', 'mm', 100, 250, 1),
      F('motor.len', 'Bancada → hélice', 'mm', 15, 80, 1),
      F('motor.x_frac', 'Bancada en', '% cuerda raíz', 50, 95, 1, '', { pct: true }),
      { k: 'sel', p: 'motor.pattern', l: 'Agujeros del soporte', opts: [['16x19', '16 × 19 mm'], ['19x25', '19 × 25 mm']] },
    ], remove: { t: 'Quitar el motor (planeador)', fn: (dd) => { dd.motor.mount = 'none'; return 'Motor quitado: ahora es un planeador.'; } } };
  }
  if (t === 'rib') {
    const kind = el.kind, L = axisLen(d, kind), all = ribStations(d, kind);
    if (el.rib == null || !all.some((y) => Math.abs(y - el.rib) < 0.06)) return null;
    const fields = [
      F('_rib', 'Posición', kind === 'vtail' ? 'mm desde la base' : 'mm desde el centro', 3, Math.max(4, Math.floor(L - 3)), 0.5, 'Mueve esta costilla; las demás quedan puestas a mano.', {
        get: () => el.rib,
        set: (dd, v) => {
          const list = ribList(dd, kind, ribStations(dd, kind)), i = list.findIndex((y) => Math.abs(+y - el.rib) < 0.06), nv = r1(clamp(v, 3, L - 3));
          if (i >= 0) { list[i] = nv; list.sort((a, b) => a - b); el.rib = nv; }
        } }),
      F(`${kind}.structure.rib_t`, 'Grosor de costilla', 'mm', 0.4, 3, 0.1),
    ];
    return { title: `Costilla a ${fmt(el.rib, 1)} mm`, sub: `Costilla ${NAME_K[kind] || ''}${kind === 'vtail' ? '' : ' (y su espejo)'}.`, fields,
      remove: { t: 'Quitar esta costilla', fn: (dd) => { const list = ribList(dd, kind, ribStations(dd, kind)); dd[kind].structure.rib_stations = list.filter((y) => Math.abs(+y - el.rib) > 0.06); return `Costilla de ${fmt(el.rib, 1)} mm quitada.`; } } };
  }
  if (t === 'spar') {
    const kind = el.kind, arr = (d[kind] && d[kind].spars) || [], i = el.spar, sp = arr[i];
    if (!sp) return null;
    const base = `${kind}.spars.${i}`, K = SPAR_KINDS.find((k) => k.id === sparKindOf(sp)) || SPAR_KINDS[0];
    const dl = K.dl === 'Ø' ? 'Diámetro' : K.dl === 'grosor' ? 'Grosor de la pletina' : 'Ancho del alma';
    const fields = [
      { k: 'seg', p: `${base}.kind`, l: 'Tipo', get: (dd) => sparKindOf(getPath(dd, base)), set: (dd, v) => setSparKind(dd, kind, i, v),
        opts: SPAR_KINDS.map((k) => [k.id, `${sparSvg(k.id)}<span>${esc(k.short || k.t.split(' ')[0])}</span>`]), cls: 'sparseg', h: K.h },
      F(`${base}.pos`, 'Posición', '% cuerda', 8, 75, 1, 'Mejor donde el perfil es más grueso (≈ 25–30 %).', { pct: true }),
      { k: 'sel', p: `${base}.d`, l: dl, opts: [...new Set([...(K.ds || SPAR_DS), +sp.d])].sort((a, b) => a - b).map((v) => [v, `${fmt(v, 1)} mm`]) },
    ];
    if (kind === 'wing' && fw) fields.push({ k: 'sel', p: `${base}.end`, l: 'Llega hasta', opts: [0.5, 0.6, 0.7, 0.8, 0.9, 1].map((v) => [v, `${Math.round(v * 100)} % de la semiala`]) });
    return { title: `Larguero ${i + 1} ${NAME_K[kind] || ''}`, sub: '', fields,
      remove: { t: 'Quitar este larguero', fn: (dd) => { dd[kind].spars.splice(i, 1); return `Larguero ${i + 1} quitado.`; } } };
  }
  if (t === 'joint' || t === 'pin') {
    const P = d.print, j = P.joint, fields = [
      { k: 'seg', p: 'print.joint', l: 'Tipo de junta', opts: [['tenon', 'Espiga'], ['pins', 'Pasadores'], ['none', 'Sin junta']], h: 'Se usa en todos los cortes.' },
    ];
    if (el.cut) {
      const { kind } = el.cut, L = axisLen(d, kind === 'pod' ? 'fuselage' : kind);
      fields.unshift(F('_cut', 'Posición del corte', 'mm', 5, Math.max(6, Math.round(kind === 'pod' ? +d.pod.length + +d.pod.x : L) - 5), 0.5, '', {
        get: () => el.cut.pos,
        set: (dd, v) => {
          const arr = dd.cuts[kind] || [], k = arr.findIndex((c) => Math.abs(+c - el.cut.pos) < 0.06);
          if (k >= 0) { arr[k] = r1(v); arr.sort((a, b) => a - b); el.cut.pos = r1(v); }
        } }));
    }
    if (j !== 'none') fields.push(F('print.clear', 'Holgura', 'mm', 0, 0.6, 0.05, 'Si encajan duras, súbela; si bailan, bájala.'));
    if (j !== 'none') fields.push(F('print.tenon_len', j === 'pins' ? 'Profundidad' : 'Largo de la espiga', 'mm', 4, 30, 1));
    if (j === 'pins') fields.push(F('print.pin_d', 'Diámetro del pasador', 'mm', 1.5, 5, 0.05));
    const cutKind = el.cut ? el.cut.kind : null;
    return { title: el.cut ? `Corte a ${fmt(el.cut.pos, 1)} mm` : el.name || 'Junta', sub: el.cut ? KIND_LABEL[cutKind] || 'Cápsula' : '', fields,
      remove: el.cut ? { t: 'Quitar este corte', fn: (dd) => { dd.cuts[cutKind] = (dd.cuts[cutKind] || []).filter((c) => Math.abs(+c - el.cut.pos) > 0.06); return `Corte de ${fmt(el.cut.pos, 1)} mm quitado.`; } } : null };
  }
  if (t === 'joiner') {
    if (!fw || !d.wing.joiner || !d.wing.joiner.on) return null;
    return { title: 'Unión central', sub: 'Tubo recto que cruza el centro', fields: [
      F('wing.joiner.pos', 'Posición', '% cuerda raíz', 20, 70, 1, 'Detrás del larguero.', { pct: true }),
      { k: 'sel', p: 'wing.joiner.d', l: 'Diámetro', opts: [...new Set([...SPAR_DS, +d.wing.joiner.d])].sort((a, b) => a - b).map((v) => [v, `${fmt(v, 1)} mm`]) },
      F('wing.joiner.len', 'Largo', 'mm', 40, 400, 5),
    ], remove: { t: 'Quitar la unión central', fn: (dd) => { dd.wing.joiner.on = false; return 'Unión central quitada.'; } } };
  }
  return null;
}
// campos del hueco del servo; S = {get(d, clave), set(d, clave, valor)} (en la lista de mandos o en el timón de la cola)
function servoFields(base, d, S) {
  const g = (k) => (dd) => S.get(dd, k), s = (k) => (dd, v) => S.set(dd, k, v);
  const out = [{ k: 'chk', p: `${base}.on`, l: 'Soporte del servo', h: 'Hueco en la cara de abajo, delante de la bisagra, con canal para el cable.', get: (dd) => !!S.get(dd, 'on'), set: s('on') }];
  if (S.get(d, 'on')) {
    out.push({ k: 'sel', p: `${base}.size`, l: 'Servo', get: (dd) => S.get(dd, 'size') || '9g', set: s('size'), opts: Object.entries(SERVOS).map(([k, sv]) => [k, sv.t]) });
    out.push(F(`${base}.at`, 'Posición a lo largo', '% del mando', 10, 90, 1, '0 % = extremo interior del mando.', { pct: true, get: (dd) => S.get(dd, 'at') ?? 0.5, set: s('at') }));
  }
  return out;
}

// ------------------------------------------------------------------ la tarjeta
/* H = {design(), commit(), update(), render(), undo(), openAf(path), afName(id), view, onRemoved(msg)} */
export function createProps(H) {
  const card = document.createElement('dialog');
  card.className = 'pcard'; card.id = 'pcard';
  card.setAttribute('aria-label', 'Propiedades');
  document.body.append(card);
  let el = null, spec = null, snap = null, lastKey = '', busy = false, pos = null, drag = null;

  const valueOf = (f) => (f.get ? f.get(H.design()) : fieldValue(H.design(), f));
  const keyOf = () => (spec ? JSON.stringify(spec.fields.map(valueOf)) : '');
  function afBtn(f) {
    const id = getPath(H.design(), f.p);
    return `<div class="fld"><div class="fl"><label>${esc(f.l)}</label></div><button type="button" class="pafb" data-af="${esc(f.p)}" aria-haspopup="dialog"><b>${esc(H.afName ? H.afName(id) : id)}</b>${ic('derecha', 's')}</button></div>`;
  }
  function fieldHtml(f) {
    const v = valueOf(f);
    if (f.k === 'num') return numField(f, v);
    if (f.k === 'chk') return chkField(f, v);
    if (f.k === 'seg') return segField(f, v).replace('<div class="seg"', `<div class="seg ${f.cls || ''}"`);
    if (f.k === 'sel') return selField(f, v);
    if (f.k === 'af') return afBtn(f);
    return '';
  }
  function render() {
    const d = H.design();
    spec = el ? propsSpec(el, d) : null;
    if (!spec) { close(); return; }
    const changed = snap !== JSON.stringify(d);
    card.innerHTML = `<div class="pch" data-drag><div class="pct"><b>${esc(spec.title)}</b>${spec.sub ? `<small>${esc(spec.sub)}</small>` : ''}</div>
        <button type="button" class="u-ib" data-pc="close"${tip('', { n: 'Cerrar', k: 'Esc' })}>${ic('cerrar')}</button></div>
      <div class="pcb">${spec.fields.map(fieldHtml).join('')}</div>
      <div class="pcf"><button type="button" class="u-b u-l" data-pc="undo" ${changed ? '' : 'disabled'}${tip('Deshace el último cambio', { k: 'Ctrl+Z' })}>${ic('deshacer', 's')}Deshacer</button>
        <button type="button" class="u-b u-l" data-pc="restore" ${changed ? '' : 'disabled'}${tip('Vuelve a como estaba al abrir esta tarjeta')}>Restaurar</button>
        ${spec.remove ? `<button type="button" class="u-b danger" data-pc="remove">${ic('borrar', 's')}${esc(spec.remove.t)}</button>` : ''}</div>`;
    card.querySelectorAll('input[type=range]').forEach(paintRange);
    lastKey = keyOf();
  }
  function place(x, y) {
    const W = innerWidth, Hh = innerHeight, r = card.getBoundingClientRect();
    const left = clamp(x, 6, Math.max(6, W - r.width - 6)), top = clamp(y, 50, Math.max(50, Hh - r.height - 6));
    card.style.left = `${left}px`; card.style.top = `${top}px`;
    pos = [left, top];
  }
  // opts.snap = diseño de ANTES (p. ej. antes de agregar el mando): así «Deshacer» / «Como estaba» también quitan lo agregado
  function open(e, x, y, opts = {}) {
    el = e; snap = opts.snap || JSON.stringify(H.design()); busy = false;
    card.setAttribute('open', '');
    render();
    if (!spec) return false;
    // junto al clic pero sin tapar lo que se clicó: en el lado de la vista 3D más alejado del clic
    const w = card.offsetWidth || 300, v = H.viewRect ? H.viewRect() : null;
    if (v) place(x < v.left + v.width / 2 ? v.right - w - 10 : v.left + 10, y - 60);
    else place(x + 18 + w < innerWidth ? x + 18 : x - w - 18, y - 40);
    return true;
  }
  function close() {
    if (!card.hasAttribute('open')) return;
    card.removeAttribute('open'); el = null; spec = null; card.innerHTML = '';
    if (H.onClose) H.onClose();
  }
  const isOpen = () => card.hasAttribute('open');

  // cambios: «input» = vista en vivo; «change» = guardar en el historial y redibujar el panel izquierdo
  const fieldOf = (p) => (spec ? spec.fields.find((f) => f.p === p) : null);
  function setVal(f, v) {
    const d = H.design();
    if (f.set) f.set(d, v); else setField(d, f.p, v);
  }
  function numInput(t, final) {
    const fld = t.closest('.fld[data-p]'), f = fld && fieldOf(fld.dataset.p);
    if (!f) return;
    const num = fld.querySelector('.num'), rng = fld.querySelector('.rng'), k = +t.dataset.k || 1;
    let v = parseFloat(t.value);
    if (!Number.isFinite(v)) { if (final) num.value = rng.value; return; }
    const lo = +num.min, hi = +num.max;
    if (!final && (v < lo || v > hi)) return;
    v = clamp(v, lo, hi);
    if (final) num.value = String(v);
    if (t !== rng) rng.value = String(v);
    if (t !== num) num.value = rng.value;
    paintRange(rng);
    setVal(f, Math.round(v / k * 1e6) / 1e6);
    if (!f.set) refreshField(document.querySelector('#step-body'), H.design(), f.p, k);
    H.update();
    lastKey = keyOf();
    if (final) done();
  }
  function done() { H.commit(); H.render(); render(); }
  card.addEventListener('input', (e) => { const t = e.target; if (t.classList.contains('num') || t.classList.contains('rng')) { busy = true; numInput(t, false); } });
  card.addEventListener('change', (e) => {
    const t = e.target;
    busy = false;
    if (t.classList.contains('num') || t.classList.contains('rng')) { numInput(t, true); return; }
    const f = t.dataset.p ? fieldOf(t.dataset.p) : null;
    if (!f) return;
    if (t.type === 'checkbox') setVal(f, t.checked);
    else if (t.tagName === 'SELECT') { const old = valueOf(f); setVal(f, typeof old === 'number' ? +t.value : t.value); }
    H.update(); done();
  });
  card.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    const seg = b.closest('.seg[data-p]');
    if (seg && b.dataset.v != null) {
      const f = fieldOf(seg.dataset.p);
      if (!f) return;
      const old = valueOf(f);
      setVal(f, typeof old === 'number' ? +b.dataset.v : b.dataset.v);
      H.update(); done(); return;
    }
    if (b.dataset.af) { H.openAf(b.dataset.af); return; }
    const c = b.dataset.pc;
    if (c === 'close') close();
    else if (c === 'undo') { H.undo(); setTimeout(render, 0); }
    else if (c === 'restore' && snap) {                               // (en el mismo objeto del diseño: así la cámara no se mueve)
      const d = H.design(), s = JSON.parse(snap);
      for (const k of Object.keys(d)) delete d[k];
      Object.assign(d, s);
      if (el && el.ctrl && !controlById(d, el.ctrl.id)) { const c0 = listControls(d)[0]; if (c0) el.ctrl = { id: c0.id }; }
      H.commit(); H.update(); H.render(); render();
      status('Restaurado');
    }
    else if (c === 'remove' && spec && spec.remove) {
      const msg = spec.remove.fn(H.design());
      H.commit(); H.update(); H.render(); close();
      if (H.onRemoved) H.onRemoved(msg); else status(msg);
    }
  });
  // arrastrar la tarjeta por su título
  card.addEventListener('pointerdown', (e) => {
    if (!e.target.closest('[data-drag]') || e.target.closest('button')) return;
    drag = { x: e.clientX, y: e.clientY, p: pos ? pos.slice() : [card.offsetLeft, card.offsetTop] };
    try { card.setPointerCapture(e.pointerId); } catch { /* puntero sintético */ }
    e.preventDefault();
  });
  card.addEventListener('pointermove', (e) => { if (drag) place(drag.p[0] + e.clientX - drag.x, drag.p[1] + e.clientY - drag.y); });
  const endDrag = () => { drag = null; };
  card.addEventListener('pointerup', endDrag); card.addEventListener('pointercancel', endDrag);
  card.addEventListener('pointerdown', () => { busy = true; }, true);
  addEventListener('pointerup', () => { busy = false; }, true);

  // el diseño cambió por fuera (deshacer, panel izquierdo…): redibujar si los valores ya no son los que se ven
  function sync() {
    if (!isOpen() || busy) return;
    const d = H.design();
    const sp = el ? propsSpec(el, d) : null;
    if (!sp) { close(); return; }
    spec = sp;
    if (keyOf() !== lastKey) { const st = card.querySelector('.pcb') ? card.querySelector('.pcb').scrollTop : 0; render(); const b = card.querySelector('.pcb'); if (b) b.scrollTop = st; }
  }
  return { open, close, isOpen, sync, el: () => el, card, render };
}
