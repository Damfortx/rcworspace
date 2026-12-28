import { balanceLab, loadingModel, solve } from './balanceLab.js?v=2';
let refreshBalance = () => {};
import { assembly } from './assembly.js';
import { studio } from './finish.js?v=4';
import { spanPanel, describeSpan, resizeWing, askScale } from './span.js?v=3';
// Taller de aviones RC — página principal: pasos, controles, vista 3D instantánea, cortes, piezas reales y exportación.
// Contrato con el servidor: /tmp/…/plane_spec.md (GET /api/plane/airfoils, GET /api/plane/airfoil/{id}, POST /api/plane/build, POST /api/plane/export).
import { $, $$, esc, fmt, lsGet, lsSet, status, toast, numField, chkField, segField, selField, fieldLabel, fieldHelp, paintRange, download, slug, errText } from './ui.js?v=1';
import { createView, colorOf, hex } from './view3d.js?v=6';
import { initViewer, beside } from './viewmodes.js?v=6';
import { createAfStore, openPicker, thumb } from './picker.js?v=2';
import {
  clone, clamp, fillDefaults, fromTemplate, TEMPLATES, getPath, setPath, stats as calcStats, buildPreview, autoCuts, sectionRing,
  sectionPoint as secPoint, stationOf, axisLen, cutsOf, segmentsOf, AXIS, KINDS, KIND_LABEL, isOn, checks, fuseDims, isFW, ribStations,
  isV3, kindLabel, wingKinds, roleOf, layoutOf, tailType, isVTail, twinFins, effective, cutRings, npMark, shapeOf, instancesOf,
} from './geom.js?v=3';
import { cleanDesign } from './share.js?v=1';               // un .json o un enlace ajeno se limpia antes de usarse
import { fwSteps, setField, fieldValue, applyAuto, refreshField, typeSelectorHtml, fwAct, fwStatsHtml, fwMassHtml, fwMarks } from './fwpanels.js?v=2';
import { sparEditorHtml, ribStripHtml, bindReinforce, ribRings } from './refuerzos.js?v=2';
import { fwStats } from './tailless.js?v=2';
import { sparTubes } from './fwgeom.js?v=2';
import { onePieceInfo, hingeBuy } from './mandos.js?v=1';
import { podCutRow, podAutoCuts } from './pod.js?v=1';
import { gearLegFields } from './bodygeo.js?v=1';
import { ctrlList } from './geom.js?v=3';
import { servoReport } from './surfprev.js?v=2';
// anexo 3: mandos como lista y tipos de refuerzo (paneles, leyenda y window.plane.ctrl)
import { controlsPanelHtml, structureSelectorHtml, bindControls, refreshCtrls, ctrlLegendHtml, ctrlApi, hingeHtml, servoXcHtml } from './ctrlpanel.js?v=2';
import { withLegacy, retypeControls, hasWall, hasRibs, straightRibs, controlsOf, CTRL_TYPES, STRUCT_MODES } from './controls.js?v=1';
import { createFwMarks } from './fwview.js?v=1';
import { initCtxMenu } from './ctxmenu.js?v=9';
import { initAssist } from './assistant.js?v=5';
import { initPanels } from './panels.js?v=3';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { hoja } from './hoja.js?v=1';
import { initRail } from './rail.js?v=1';                       // la columna de pasos y, en el teléfono, sus pestañas
import { silhouetteSvg } from './bodygeo.js?v=1';
import { createFoam } from './foamui.js?v=6';
import { createBalsa } from './balsaui.js?v=3';                     // tercera forma de hacerlo: balsa, láser o cúter
// v3: galería, partes, editores de planta y de fuselaje, y datos de vuelo de cualquier avión
import { initGallery } from './gallery.js?v=2';
import * as PR from './impresion.js?v=1';                         // con qué programa se imprime: el ZIP sale con el proyecto .3mf ya listo
import { initParts } from './parts.js?v=1';
import { planformHtml, bindPlanform, wingTabName } from './planform.js?v=1';
import { fuseEditHtml, bindFuse } from './fusedit.js?v=1';
import { flightHtml } from './flight.js?v=1';
import { equilibrio, decir, conPeso } from './equilibrio.js?v=1';
import { probando } from './equipo.js?v=1';
import * as SZ from './sizing.js?v=3';
import { serverSplits, autoCuts3, layoutEng, kindF, setControls } from './sizing3.js?v=1';
import { twinY } from './twin.js?v=1';
import { catalog } from './catalog.js?v=1';
import { SCHEMES, PALETTES, paintOf, schemeSvg } from './paint.js?v=1';
import { initEquipo } from './equipo3d.js?v=1';                    // batería, servos y CG a la vista
import { initRadio } from './radiolab.js?v=1';                     // «🎮 Servos y mandos»

const LS = { cur: 'mech3d.plane.current', saved: 'mech3d.plane.saved', step: 'mech3d.plane.step', sec: 'mech3d.plane.sec', fmt: 'mech3d.plane.fmt', marks: 'mech3d.plane.marks' };

// ------------------------------------------------------------------ estado
// el avión de salida y las plantillas del menú: los de la galería. Las de geom.js (PLA, morro corto) pedían de 300 a 600 g de plomo; siguen como base de los cálculos
const plantilla = (id, getAf) => { const t = fromTemplate(id); return ['trainer', 'glider', 'sport'].includes(id) ? SZ.makeDesign(id, +t.wing.span, {}, { getAf }) : t; };
let design = fillDefaults(lsGet(LS.cur, null) || plantilla('trainer'));
const OLD_STEPS = ['wing', 'tail', 'fuse', 'cuts', 'print'];         // (antes se guardaba el número de paso)
let stepId = ((v) => (typeof v === 'string' ? v : OLD_STEPS[clamp(+v || 0, 0, 4)]))(lsGet(LS.step, 'wing'));
let step = 0;
const sid = () => (steps()[step] || {}).id;                          // id del paso que se ve
const makeStep = () => step >= steps().length - 2;                   // los dos últimos: cortes e imprimir (o método y planos en foamboard)
const goStep = (id) => { const i = steps().findIndex((s) => s.id === id); if (i >= 0) setStep(i); };
let wingTab = 'wing';                                                // pestaña del paso «Alas»
let cutMode = false, showingReal = false, exploded = false, building = null, buildPromise = null, built = null;
let preview = { pieces: [], deco: [] }, previewOk = false, hiId = null, hoverCut = null;
const secOpen = lsGet(LS.sec, {}) || {};
const hist = { list: [JSON.stringify(design)], i: 0 };
const store = createAfStore();
const view = createView($('#view'));
// «Pintado» o «Piezas» (cada pieza de un color). En los pasos de cortar e imprimir salen las piezas, salvo que pidas el pintado
let look = 'paint', stepLook = null;
const lookNow = () => (view.altOn || !makeStep() ? look : stepLook || 'pieces');
function setLook(v) { if (v !== lookNow()) { if (view.altOn || !makeStep()) look = v; else stepLook = v; repaint(); } return lookNow(); }
function repaint() { view.recolor(colorMode(), preview.pieces); updateLegend(); finish.sync(); if (window.plane && window.plane.paintViews) window.plane.paintViews(); }
const finish = studio(view, () => lookNow() === 'paint');
const fwm = createFwMarks(view);                    // punto neutro y ranura del CG del ala volante
// fabricación en foamboard (foamui.js): selector arriba, pasos «Método» / «Planos», visor de planos 2D y avión de placas en 3D
const foam = createFoam(view, {
  d: () => design, getAf: (id) => store.res(id), commit: () => commit(), renderAll: () => renderAll(), renderStep: () => renderStep(),
  update: () => scheduleUpdate(), step: () => step, setStep: (i) => setStep(i), steps: () => steps(),
  weights: () => newWeights(),       // llegó lo que pesa la espuma: equilibrio nuevo
});
// balsa (balsaui.js): usa el mismo 3D y el mismo visor de planchas que foamboard
const balsa = createBalsa(view, {
  d: () => design, getAf: (id) => store.res(id), commit: (solo) => commit(solo), renderStep: () => renderStep(), update: () => scheduleUpdate(),
  setStep: (i) => setStep(i), steps: () => steps(), stepId: () => sid(), foam, weights: () => newWeights(),
});
let typePending = null;                             // cambio de tipo pendiente de confirmar (paso 1)
// contexto para los paneles del ala volante (fwpanels.js)
const FWC = {
  d: () => design, aero: (id) => store.aero(id), getAf: (id) => store.res(id),
  stats: () => (isFW(design) ? fwStats((SZ.assistOf(design) || { auto: {} }).auto.mass ? conPeso(design, balanceNow()) : design, { aeroOf: (id) => store.aero(id), getAf: (id) => store.res(id) }) : null),
  pieces: () => (isCurrentBuild() ? built.resp.pieces : preview.pieces), real: () => isCurrentBuild(), balance: () => balanceNow(),
  afName: (id) => afName(id), strName: (d, k) => strName(d, k), sparSum: (d, k) => sparSum(d, k), ctrlSum: (d) => ctrlSum(d),
};

const designKey = () => { const { name, build: _b, foam: _f, balsa: _w, balanceLab: _lab, assist: _a, ...rest } = design; return JSON.stringify(rest); };   // (build/foam/balsa/assist no cambian las piezas impresas)
const colorMode = () => (makeStep() || look === 'pieces' ? 'pieces' : 'group');
const ctx = () => ({ wingUp: +design.wing.z >= 0 ? 1 : -1, vz: +design.vtail.z || 0 });
const isCurrentBuild = () => !!(built && built.key === designKey());

// ------------------------------------------------------------------ historial y autoguardado
let saveT = 0;
const preHooks = [];                                // asistente (assistant.js): recalcula los grupos en AUTO antes de guardar/dibujar
function autosave() { clearTimeout(saveT); saveT = setTimeout(() => lsSet(LS.cur, design), 400); }
// solo: lo que cambia el taller por su cuenta. No es un paso de la persona: corrige el apunte de ahora. Si fuera uno nuevo, «deshacer» volvería siempre al mismo avión
function commit(solo) {
  const auto = solo === true || JSON.stringify(design) === hist.list[hist.i];
  preHooks.forEach((f) => f('commit'));
  const s = JSON.stringify(design);
  if (hist.list[hist.i] === s) return;
  if (auto) { hist.list[hist.i] = s; autosave(); undoButtons(); return; }
  hist.list.splice(hist.i + 1);
  hist.list.push(s);
  if (hist.list.length > 150) hist.list.shift();
  hist.i = hist.list.length - 1;
  autosave(); undoButtons();
}
function undo() {
  // sólo se apunta lo que aún no estaba: apuntar siempre dejaba que el ajuste automático (en foamboard, 1 mm arriba y abajo) contara como un cambio nuevo, y deshacer no pasaba de ahí
  if (JSON.stringify(design) !== hist.list[hist.i]) commit();
  if (hist.i <= 0) { status('No hay nada más que deshacer'); return; }
  hist.i--; design = JSON.parse(hist.list[hist.i]); afterReplace('Deshecho');
}
function redo() {
  if (hist.i >= hist.list.length - 1) { status('No hay nada que rehacer'); return; }
  hist.i++; design = JSON.parse(hist.list[hist.i]); afterReplace('Rehecho');
}
function undoButtons() {
  $('#b-undo').disabled = hist.i <= 0 && hist.list[hist.i] === JSON.stringify(design);
  $('#b-redo').disabled = hist.i >= hist.list.length - 1;
}
function afterReplace(msg) { renderAll(); scheduleUpdate(); autosave(); undoButtons(); if (msg) status(msg); }
let fitNext = false;
// encuadre de un avión recién elegido: con algo de aire y corrido hacia arriba si la fila de partes tapa el pie de la vista
function frameAll(instant = false) {
  const box = view.boxOfVisible(); if (isV3(design)) { const s = box.max.clone().sub(box.min), k = 0.06; box.expandByScalar(k * Math.max(s.x, s.y)); if ($('#view').classList.contains('parts-on')) box.min.z -= 0.16 * Math.max(s.x, s.y); }
  view.setView('iso', instant, box);
}
function replaceDesign(d, msg) { design = foam.prepare(fillDefaults(d)); commit(); fitNext = true; afterReplace(msg); }   // (foam.prepare: sigue en foamboard si lo elegiste)

// ------------------------------------------------------------------ definición de los pasos
const F = (p, l, u, min, max, step, h, extra = {}) => ({ k: 'num', p, l, u, min, max, step, h, ...extra });
const hOn = (d) => isOn(d, 'htail'), vOn = (d) => isOn(d, 'vtail'), fOn = (d) => d.fuselage.on;
// hueco de servo de los timones de la cola (anexo 3 §A.1: htail.elevator.servo / vtail.rudder.servo; sin objeto = sin hueco)
const svOn = (c) => !!(c && c.on && c.servo && typeof c.servo === 'object' && c.servo.on !== false);
const SV_OPTS = [['9g', '9 g'], ['5g', '5 g'], ['mg90', 'MG90']];
const tailServoFields = (p, get) => [
  { k: 'chk', p: `${p}.servo.on`, l: 'Soporte del servo', h: 'Hueco en la cara de abajo (o un lado), delante de la bisagra, con un canal de Ø6 para el cable.', when: (d) => !!(get(d) || {}).on },
  { k: 'seg', p: `${p}.servo.size`, l: 'Servo', opts: SV_OPTS, when: (d) => svOn(get(d)), get: (d) => (SV_OPTS.some((o) => o[0] === get(d).servo.size) ? get(d).servo.size : '9g') },
  F(`${p}.servo.at`, 'Posición a lo largo', '% del timón', 0, 100, 1, '50 % = en el medio del timón.', { pct: true, when: (d) => svOn(get(d)), get: (d) => (Number.isFinite(+get(d).servo.at) && get(d).servo.at !== null ? +get(d).servo.at : 0.5) }),
  { k: 'html', when: (d) => svOn(get(d)), html: () => servoXcHtml(p, get(design).servo, servoReport(design, store.res, p.split('.')[0])[0]) },
];
// tipo de bisagra de un timón de la cola (mandos.js)
const tailHinge = (p, get) => ({ k: 'html', when: (d) => !!(get(d) || {}).on, html: () => hingeHtml(p, get(design), ctrlList(design, p.split('.')[0], store.res)[0]) });
const onePieceHtml = () => {
  const q = onePieceInfo(design); if (!q.show) return '';
  if (!q.why) return chkField({ p: 'htail.one_piece', l: 'Estabilizador de una pieza', h: 'Las dos mitades se imprimen juntas, sin junta ni llave en el centro. El elevador sigue en dos mitades.' + (design.tail && design.tail.type === 'h' ? ' Sale tumbada: pide soportes por debajo.' : '') }, !!design.htail.one_piece);
  return `<div class="fld chkf"><label class="sw"><input type="checkbox" disabled><span class="knob"></span><span class="u-lab"${tip(q.why === 'cama' ? `Mide ${fmt(q.size)} mm y en tu impresora caben ${fmt(Math.floor(q.max))}: sale en dos mitades.` : 'Con diedro tiene que ir en dos mitades.')}>Estabilizador de una pieza</span></label></div>`;
};
// ---- v3: valores efectivos (los que salen aunque no estén escritos), botones que abren «Armar por partes» y pestañas de las alas
const eff = (d) => effective(d), E = (p) => (d) => getPath(eff(d), p);                    // para leer campos «cortos»: canopy, engines, gear…
const body = (d) => fOn(d), v3 = (d) => isV3(d), eng = (d) => layoutEng(d), gk = (d) => (d.gear && d.gear.kind) || 'none', wheels = (d) => ['tricycle', 'taildragger'].includes(gk(d));
const can = (d) => { const c = eff(d).fuselage.canopy; return c && c.on ? c.kind : 'none'; }, domeOn = (d) => ['bubble', 'razorback', 'glider', 'open'].includes(can(d));
const partTile = (part, group) => ({ k: 'html', html: () => { const cur = parts.current(group || part), o = parts.options(group || part).find((x) => x.id === cur) || {}, c = { fuselage: 'fuselages', tail: 'tails', engines: 'engines', gear: 'gears', canopy: 'canopies', cowl: 'cowls', layout: 'wing_layouts' }[group || part], t = c && (catalog[c][cur] || catalog[c].mono);
  let sil = ''; try { sil = silhouetteSvg(design, store.res, { view: { form: 'top', tail: 'front', engines: 'top' }[part] || 'side', cls: 'psil' }); } catch { /* sin perfil todavía */ }
  return `<button type="button" class="u-tj ptbtn" data-act="part" data-part="${part}" aria-haspopup="dialog"${tip((t && t.desc) || o.desc || '')}>${sil}<span><b>${esc(o.name || '')}</b></span>${ic('derecha', 's')}</button>${part === 'fuselage' ? bodyMore() : ''}`; } });
/* la doble viga, a un toque: no la encontraban */
const bodyMore = () => `<div class="btnrow">${kindF(design) === 'twin_boom' || twinY(design) ? '' : `<button type="button" class="u-b u-l" data-act="part-set" data-part="fuselage" data-v="twin_boom"${tip('Cuerpo corto con el motor detrás; la cola cuelga de dos tubos de carbono que salen del ala.')}>${ic('dobleviga')}Doble viga</button>`}<button type="button" class="u-b u-l" data-act="part" data-part="fuselage" aria-haspopup="dialog">Ver los ${parts.options('fuselage').length}${ic('derecha', 's')}</button></div>`;
/* uno o dos cuerpos: lo mismo que «Cuántos» en Partes, a la vista */
const bodyTwo = { k: 'html', html: () => { const c = parts.current('bodies'); return `<div class="fld"><div class="u-seg" role="group" aria-label="Cuántos cuerpos">${parts.options('bodies').map((o) => `<button type="button" data-act="part-set" data-part="bodies" data-v="${o.id}" aria-pressed="${o.id === c}"${o.why && o.id !== c ? ' aria-disabled="true"' : ''}${tip((o.id !== c && o.why) || o.desc)}>${ic(o.id === 'two' ? 'doscuerpos' : 'avion', 's')}${o.id === 'two' ? 'Dos cuerpos' : 'Un cuerpo'}</button>`).join('')}</div></div>`; } };
const wingTabs = () => {
  const ks = wingKinds(design); if (!ks.includes(wingTab)) wingTab = 'wing';
  return `<div class="wtabs"><div class="u-seg" role="group" aria-label="Alas del avión">${ks.map((k) => `<button type="button" data-act="wtab" data-k="${k}" class="${k === wingTab ? 'on' : ''}" aria-pressed="${k === wingTab}">${esc(wingTabName(design, k))}</button>`).join('')}</div><button type="button" class="u-b u-t add" data-act="part" data-part="layout" aria-haspopup="dialog"${tip('Biplano, triplano, canard o tándem')}>${ks.length > 1 ? `${ic('partes', 's')}Cambiar alas` : `${ic('nuevo')}Añadir ala`}</button></div>`;
};
const mainWingSecs = [
  { id: 'w-form', t: 'Planta', open: true, sum: () => optName('form'), fields: [partTile('form'), { k: 'planform', kind: 'wing' }] },
  { id: 'w-size', t: 'Tamaño', sum: (d) => `${fmt(d.wing.span)} mm`, fields: [
    F('wing.span', 'Envergadura', 'mm', 300, 2500, 10, 'Largo total del ala, de punta a punta. 1 m es buen tamaño para empezar.', { lo: 100, hi: 5000 }),
    F('wing.root_chord', 'Cuerda en la raíz', 'mm', 60, 350, 1, 'Ancho del ala junto al cuerpo, de delante hacia atrás.', { lo: 20, hi: 800 }),
    F('wing.tip_chord', 'Cuerda en la punta', 'mm', 30, 350, 1, 'Ancho en la punta. Algo más estrecha que la raíz = ala trapezoidal, más eficiente.', { lo: 10, hi: 800, when: (d) => shapeOf(d.wing) !== 'elliptic' }),
    F('wing.sweep', 'Flecha', 'mm', -50, 300, 1, 'Cuánto se retrasa la punta respecto a la raíz. 0 = ala recta, la más fácil.', { lo: -300, hi: 800 }),
  ] },
  { id: 'w-af', t: 'Perfil', sum: (d) => afName(d.wing.airfoil), fields: [
    { k: 'af', p: 'wing.airfoil', l: 'Perfil' },
    { k: 'af', p: 'wing.tip_airfoil', l: 'Perfil en la punta', tip: true, h: 'Opcional: otro perfil en la punta (se mezcla poco a poco desde la raíz).' },
  ] },
  { id: 'w-ail', t: 'Alerones y flaps', sum: (d) => ctrlSum(d), fields: [{ k: 'ctrls' }] },   // alerón, flap, flaperón, spoiler… (anexo 3)
  { id: 'w-ang', t: 'Ángulos', sum: (d) => `${fmt(d.wing.dihedral, 1)}°`, fields: [
    F('wing.dihedral', 'Diedro', '°', -5, 12, 0.5, 'Inclina las alas hacia arriba; más diedro = más estable, el avión se endereza solo.', { lo: -25, hi: 40 }),
    F('wing.twist', 'Torsión (washout)', '°', -6, 3, 0.5, 'Negativo: la punta va con menos ángulo y el avión no entra en pérdida de golpe. −1 a −3° es lo normal.', { lo: -10, hi: 10 }),
    F('wing.incidence', 'Incidencia', '°', -3, 5, 0.5, 'Gira el ala entera sobre el cuerpo. 0 va bien casi siempre.', { lo: -10, hi: 10, get: (d) => +d.wing.incidence || 0 }),
  ] },
  { id: 'w-pos', t: 'Posición', sum: (d) => ({ high: 'alta', mid: 'centrada', low: 'baja' }[SZ.posFromZ(d)] || ''), fields: [
    { k: 'html', html: () => { const p = SZ.posFromZ(design); return `<div class="fld"><div class="u-seg" role="group" aria-label="Altura del ala">${[['high', 'Alta', 'La más estable: ideal para aprender'], ['mid', 'Media', 'Neutra: vuela igual del derecho y del revés'], ['low', 'Baja', 'Más ágil']].map(([k, n, h]) => `<button type="button" data-act="wing-${k}" aria-pressed="${p === k}"${tip(h)}>${n}</button>`).join('')}</div></div>`; } },
    F('wing.x', 'Distancia desde el morro', 'mm', 0, 800, 1, 'Dónde empieza el ala (su borde de ataque), medido desde la punta del morro.', { hi: 3000 }),
    F('wing.z', 'Altura', 'mm', -100, 100, 1, 'Altura del borde de ataque respecto al centro del cuerpo.', { lo: -400, hi: 400 }),
  ] },
  { id: 'w-str', t: 'Costillas y piel', sum: (d) => strName(d, 'wing'), fields: [
    { k: 'struct', kind: 'wing' },                                  // Macizo / Piel + costillas / Esqueleto / Geodésico (ctrlpanel.js)
    F('wing.structure.wall', 'Grosor de la piel', 'mm', 0.4, 3, 0.1, '0,8–1,2 mm es lo normal (2–3 pasadas de tu boquilla).', { when: (d) => hasWall(d, 'wing') }),
    F('wing.structure.rib_spacing', 'Separación de costillas', 'mm', 20, 150, 5, 'Más juntas = ala más rígida, pero más pesada. En geodésico, distancia entre las diagonales.', { when: (d) => hasRibs(d, 'wing') }),
    F('wing.structure.rib_t', 'Grosor de costilla', 'mm', 0.4, 3, 0.1, 'Grosor de cada costilla interior (las paredes que van de delante a atrás).', { when: (d) => hasRibs(d, 'wing') }),
    { k: 'ribs2d', kind: 'wing', when: (d) => straightRibs(d, 'wing') },
  ] },
  { id: 'w-spar', t: 'Largueros', sum: (d) => sparSum(d, 'wing'), fields: [{ k: 'spars2d', kind: 'wing' }] },
];
const strutSec = { id: 'w-struts', t: 'Montantes', when: (d) => !!(d.struts && d.struts.on !== false) || wingKinds(d).length > 1, fields: [
  { k: 'seg', p: 'struts.kind', l: 'Forma', opts: [['I', 'I'], ['N', 'N'], ['V', 'V'], ['X', 'X']], when: (d) => layoutOf(d) !== 'conventional' && !!d.struts && d.struts.on !== false, get: E('struts.kind') },
  { k: 'html', html: () => (design.struts && design.struts.on !== false ? '' : `<div class="btnrow"><button type="button" class="u-b u-l u-w" data-act="struts-on">${ic('nuevo')}Añadir montantes</button></div>`) },
  F('struts.y.0', 'Posición', '% semiala', 15, 92, 1, 'Distancia del centro hacia la punta.', { pct: true, when: (d) => !!d.struts, get: E('struts.y.0') }),
  F('struts.chord', 'Ancho', 'mm', 6, 40, 1, '', { hi: 60, when: (d) => !!d.struts, get: E('struts.chord') }), F('struts.t', 'Grosor', 'mm', 2, 8, 0.5, '', { hi: 12, when: (d) => !!d.struts, get: E('struts.t') }),
  { k: 'chk', p: 'struts.cabane', l: 'Montantes del cuerpo', h: 'Los cortos, del cuerpo al ala alta.', when: (d) => !!d.struts && ['biplane', 'triplane'].includes(layoutOf(d)), get: E('struts.cabane') },
] };
// secciones de otra ala (segunda, tercera, canard, trasera): los mismos campos, sin lo que sólo tiene la principal
function otherWingSecs(k) {
  const role = roleOf(design, k), can2 = role === 'canard', tan = role === 'tandem', c0 = (d) => ((d[k].controls || [])[0]);
  return [
    { id: 'w2-form', t: 'Planta', open: true, fields: [{ k: 'planform', kind: k }] },
    { id: 'w2-size', t: 'Tamaño', sum: (d) => `${fmt(d[k].span)} mm`, fields: [
      F(`${k}.span`, 'Envergadura', 'mm', can2 ? 120 : 300, can2 ? 900 : 2500, 10, can2 ? 'La alita suele medir un tercio del ala grande.' : 'De punta a punta. En un biplano la de arriba suele ser algo mayor.', { lo: 60, hi: 5000 }),
      F(`${k}.root_chord`, 'Cuerda en la raíz', 'mm', 30, 350, 1, '', { lo: 15, hi: 800 }), F(`${k}.tip_chord`, 'Cuerda en la punta', 'mm', 20, 350, 1, '', { lo: 10, hi: 800, when: (d) => shapeOf(d[k]) !== 'elliptic' }), F(`${k}.sweep`, 'Flecha', 'mm', -50, 300, 1, '', { lo: -300, hi: 800 })] },
    { id: 'w2-pos', t: 'Posición', sum: (d) => `${fmt(d[k].x)} mm`, fields: [
      F(`${k}.x`, 'Distancia desde el morro', 'mm', 0, 1500, 1, can2 || tan ? 'Separarla más del ala principal la hace más eficaz.' : 'Más adelante que la otra = decalaje: mejor visión y despegue más noble.', { lo: -100, hi: 4000 }),
      F(`${k}.z`, 'Altura', 'mm', -200, 300, 1, can2 || tan ? 'Respecto al centro del cuerpo.' : 'Las alas se estorban si están a menos de 0,7 cuerdas.', { lo: -600, hi: 800 }),
      F(`${k}.dihedral`, 'Diedro', '°', -5, 12, 0.5, '', { lo: -25, hi: 40 }), F(`${k}.incidence`, 'Incidencia', '°', -3, 5, 0.5, can2 ? 'Un par de grados más que el ala: así entra antes en pérdida y el morro baja solo.' : 'Giro de toda el ala.', { lo: -10, hi: 10, get: (d) => +d[k].incidence || 0 })] },
    { id: 'w2-af', t: 'Perfil', sum: (d) => afName(d[k].airfoil), fields: [{ k: 'af', p: `${k}.airfoil`, l: 'Perfil' }] },
    { id: 'w2-ail', t: can2 || tan ? 'Elevador' : 'Alerones', fields: can2 || tan ? [
      { k: 'html', html: () => (c0(design) ? '' : `<div class="btnrow"><button type="button" class="u-b u-l u-w" data-act="w2-elev" data-k="${k}">${ic('nuevo')}Añadir elevador</button></div>`) },
      F(`${k}.controls.0.start`, 'Empieza en', '% semiala', 0, 90, 1, can2 ? 'En un canard el cabeceo se manda desde la alita de delante.' : 'En un tándem el cabeceo se manda desde el ala de atrás.', { pct: true, when: c0 }), F(`${k}.controls.0.end`, 'Termina en', '% semiala', 10, 100, 1, '', { pct: true, when: c0 }), F(`${k}.controls.0.hinge`, 'Bisagra', '% cuerda', 50, 90, 1, '', { pct: true, when: c0 })]
      : [{ k: 'chk', p: `${k}.ailerons.on`, l: 'Alerones también en esta ala', h: 'Se unen con un alambre a los de la otra ala, o llevan su propio servo.' },
        F(`${k}.ailerons.start`, 'Empieza en', '% semiala', 0, 90, 1, '', { pct: true, when: (d) => d[k].ailerons.on }), F(`${k}.ailerons.end`, 'Termina en', '% semiala', 10, 100, 1, '', { pct: true, when: (d) => d[k].ailerons.on }), F(`${k}.ailerons.hinge`, 'Bisagra', '% cuerda', 50, 90, 1, '', { pct: true, when: (d) => d[k].ailerons.on })] },
    { id: 'w2-str', t: 'Costillas y largueros', sum: (d) => strName(d, k), fields: [{ k: 'struct', kind: k }, F(`${k}.structure.wall`, 'Grosor de la piel', 'mm', 0.4, 3, 0.1, '', { when: (d) => hasWall(d, k) }), F(`${k}.structure.rib_spacing`, 'Separación de costillas', 'mm', 20, 150, 5, '', { when: (d) => hasRibs(d, k) }), { k: 'spars2d', kind: k }] },
  ];
}
const STEPS = [
  {
    id: 'wing', t: 'Alas', intro: 'Dale forma a las alas: arrastra los puntos del dibujo o mueve los controles. El avión cambia al instante.',
    top: () => wingTabs(),
    get secs() { const k = wingKinds(design).includes(wingTab) ? wingTab : 'wing'; return [...(k === 'wing' ? mainWingSecs : otherWingSecs(k)), strutSec]; },
  },
  {
    id: 'tail', t: 'Cola', intro: 'La cola mantiene el avión recto, como las plumas de una flecha. Si en «Datos de vuelo» sale en verde, va bien.',
    low: () => (isV3(design) ? '' : `<div class="btnrow"><button type="button" class="u-b u-l u-w" data-act="tail-place">${ic('siguiente')}Llevar al final del cuerpo</button></div>`),
    secs: [
      { id: 't-type', t: 'Tipo', open: true, fields: [partTile('tail'),
        F('tail.vangle', 'Ángulo de la V', '°', 25, 50, 1, 'Más abierta (número bajo) = más cabeceo; más cerrada = más dirección. 35–40° es lo normal.', { lo: 10, hi: 60, when: isVTail }),
        F('tail.fin_y', 'Separación de las derivas', 'mm del centro', 20, 500, 1, '', { lo: 0, hi: 2000, when: (d) => twinFins(d) && tailType(d) !== 'h' && !twinY(d) }),
        F('tail.cant', 'Inclinación hacia fuera', '°', 0, 30, 1, 'Unos 20° dan aspecto de caza.', { lo: -30, hi: 45, when: (d) => twinFins(d) && tailType(d) !== 'h' && !twinY(d) }),
        F('tail.ventral', 'Parte por debajo', '% de la altura', 0, 50, 1, 'Cuánto cuelga la deriva por debajo del estabilizador.', { pct: true, when: (d) => tailType(d) === 'h' })] },
      { id: 'h-main', t: 'Estabilizador', sum: (d) => (hOn(d) ? `${fmt(d.htail.span)} mm` : ''), fields: [
        { k: 'chk', p: 'htail.on', l: 'Cola horizontal', when: (d) => !isV3(d) || tailType(d) === 'conventional' },
        { k: 'html', html: () => (hOn(design) || tailType(design) !== 'none' ? '' : '<p class="u-leg">Sin cola horizontal</p>') },
        { k: 'planform', kind: 'htail', when: (d) => hOn(d) && isV3(d) },
        { k: 'af', p: 'htail.airfoil', l: 'Perfil', when: hOn },
        F('htail.span', 'Envergadura', 'mm', 100, 800, 5, 'De punta a punta. Suele medir 1/3 de la envergadura del ala.', { when: hOn, lo: 40, hi: 2000 }),
        F('htail.root_chord', 'Cuerda en la raíz', 'mm', 30, 250, 1, 'Ancho de la cola junto al cuerpo.', { when: hOn, lo: 10, hi: 600 }),
        F('htail.tip_chord', 'Cuerda en la punta', 'mm', 20, 250, 1, 'Ancho en la punta de la cola.', { when: hOn, lo: 5, hi: 600 }),
        F('htail.sweep', 'Flecha', 'mm', -30, 150, 1, 'Cuánto se retrasa la punta de la cola.', { when: hOn, lo: -300, hi: 500 }),
        F('htail.dihedral', 'Diedro', '°', -10, 20, 0.5, 'Normalmente 0.', { when: (d) => hOn(d) && !isVTail(d), lo: -45, hi: 45 }),
        F('htail.x', 'Distancia desde el morro', 'mm', 200, 1800, 1, 'Más atrás = más estable (más brazo de palanca).', { when: hOn, lo: 0, hi: 4000 }),
        F('htail.z', 'Altura', 'mm', -80, 150, 1, 'Respecto al centro del cuerpo; va metida en una ranura.', { when: (d) => hOn(d) && !['t', 'cruciform'].includes(tailType(d)), lo: -400, hi: 400 }),
      ] },
      { id: 'h-elev', t: 'Elevador', when: hOn, sum: (d) => (d.htail.elevator.on ? '' : 'no'), fields: [
        { k: 'chk', p: 'htail.elevator.on', l: 'Elevador', h: 'Sube y baja el morro.' },
        F('htail.elevator.hinge', 'Bisagra', '% cuerda', 40, 90, 1, 'Dónde empieza la parte móvil (70 % = el último 30 %).', { pct: true, when: (d) => d.htail.elevator.on }),
        F('htail.elevator.gap', 'Holgura', 'mm', 0.3, 3, 0.1, 'Hueco para que se mueva libre.', { when: (d) => d.htail.elevator.on }),
        tailHinge('htail.elevator', (d) => d.htail.elevator),
        ...tailServoFields('htail.elevator', (d) => d.htail.elevator),
      ] },
      { id: 'v-main', t: 'Deriva', sum: (d) => (vOn(d) ? `${fmt(d.vtail.height)} mm` : 'no'), when: (d) => !isVTail(d), fields: [
        { k: 'chk', p: 'vtail.on', l: 'Deriva' },
        { k: 'af', p: 'vtail.airfoil', l: 'Perfil', when: vOn },
        F('vtail.height', 'Altura', 'mm', 40, 400, 1, 'Desde su base (dentro del cuerpo) hasta la punta.', { when: vOn, lo: 10, hi: 1000 }),
        F('vtail.root_chord', 'Cuerda abajo', 'mm', 30, 300, 1, 'Ancho de la deriva en su base.', { when: vOn, lo: 10, hi: 600 }),
        F('vtail.tip_chord', 'Cuerda arriba', 'mm', 20, 300, 1, 'Ancho en la punta de arriba.', { when: vOn, lo: 5, hi: 600 }),
        F('vtail.sweep', 'Inclinación hacia atrás', 'mm', -30, 250, 1, 'Cuánto se retrasa la punta.', { when: vOn, lo: -300, hi: 600 }),
        F('vtail.x', 'Distancia desde el morro', 'mm', 200, 1800, 1, 'Normalmente junto a la cola horizontal.', { when: vOn, lo: 0, hi: 4000 }),
        F('vtail.z', 'Altura de la base', 'mm', -50, 150, 1, 'La base va metida en una ranura del cuerpo.', { when: (d) => vOn(d) && tailType(d) !== 'h', lo: -400, hi: 400 }),
      ] },
      { id: 'v-rud', t: 'Timón', when: vOn, sum: (d) => (d.vtail.rudder.on ? '' : 'no'), fields: [
        { k: 'chk', p: 'vtail.rudder.on', l: 'Timón', h: 'Gira el morro a izquierda y derecha.' },
        F('vtail.rudder.hinge', 'Bisagra', '% cuerda', 40, 90, 1, 'Dónde empieza la parte móvil.', { pct: true, when: (d) => d.vtail.rudder.on }),
        F('vtail.rudder.gap', 'Holgura', 'mm', 0.3, 3, 0.1, 'Hueco para que se mueva libre.', { when: (d) => d.vtail.rudder.on }),
        tailHinge('vtail.rudder', (d) => d.vtail.rudder),
        ...tailServoFields('vtail.rudder', (d) => d.vtail.rudder),
      ] },
      { id: 't-str', t: 'Estructura', fields: [
        { k: 'struct', kind: 'htail', l: 'Cola horizontal', compact: true, when: hOn, h: 'Una cola pequeña va bien maciza; una grande pesa menos con piel y costillas.' },
        { k: 'html', when: hOn, html: onePieceHtml },
        { k: 'struct', kind: 'vtail', l: 'Deriva', compact: true, when: vOn },
        { k: 'spars2d', kind: 'htail', when: hOn },
        F('htail.structure.rib_spacing', 'Separación de costillas', 'mm', 20, 150, 5, 'Las de la cola horizontal.', { when: (d) => hOn(d) && hasRibs(d, 'htail') }),
        { k: 'ribs2d', kind: 'htail', when: (d) => hOn(d) && straightRibs(d, 'htail') },
        { k: 'ribs2d', kind: 'vtail', when: (d) => vOn(d) && straightRibs(d, 'vtail') },
      ] },
    ],
  },
  {
    id: 'fuse', t: 'Cuerpo', intro: 'Lleva la batería dentro y la cola detrás. Elige uno y moldéalo a tu gusto.',
    low: () => (isV3(design) ? '' : `<div class="btnrow"><button type="button" class="u-b u-l u-w" data-act="fuse-fit"${tip('Ajusta el largo para que la cola quede justo al final')}>${ic('escala')}Ajustar a la cola</button></div>`),
    secs: [
      { id: 'f-kind', t: 'Tipo', open: true, when: fOn, fields: [partTile('fuselage'), bodyTwo, { k: 'fuse' }] },
      { id: 'f-size', t: 'Tamaño', sum: (d) => (fOn(d) ? `${fmt(d.fuselage.length)} mm` : 'no'), fields: [
        { k: 'chk', p: 'fuselage.on', l: 'Cuerpo' },
        F('fuselage.length', 'Largo', 'mm', 200, 2000, 5, 'Del morro a la cola. Suele ser el 70–80 % de la envergadura.', { when: fOn, lo: 80, hi: 4000 }),
        F('fuselage.width', 'Ancho', 'mm', 30, 200, 1, 'Tiene que caber tu batería, el receptor y los servos.', { when: fOn, lo: 8, hi: 500 }),
        F('fuselage.height', 'Alto', 'mm', 30, 200, 1, 'Medido en la parte más alta del cuerpo.', { when: fOn, lo: 15, hi: 500 }),
        F('fuselage.twin.y', 'Separación del centro', 'mm', 100, 400, 1, 'Del centro del avión al centro de cada cuerpo. Las hélices tienen que pasar sin tocarse.', { lo: 40, hi: 1500, when: (d) => !!twinY(d) }),
        F('fuselage.wall', 'Grosor de la pared', 'mm', 0.6, 3, 0.1, '0,8 mm (dos pasadas) va bien; 1–1,2 mm aguanta más golpes.', { when: fOn }),
      ] },
      { id: 'f-shape', t: 'Forma', when: (d) => fOn(d) && kindF(d) === 'classic' && !(d.fuselage.sections || []).length, fields: [
        F('fuselage.nose', 'Largo del morro', 'mm', 20, 400, 1, 'Parte delantera que se va ensanchando desde el motor.', { lo: 5, hi: 1500 }),
        F('fuselage.tail_w', 'Ancho al final', 'mm', 5, 100, 1, 'Tamaño del final del cuerpo, donde va la cola.', { lo: 2, hi: 400 }),
        F('fuselage.tail_h', 'Alto al final', 'mm', 5, 100, 1, 'Debe dejar sitio a las ranuras de la cola.', { lo: 2, hi: 400 }),
        F('fuselage.round', 'Redondez', '%', 0, 100, 5, '0 % = caja de piso plano, más fácil de imprimir. 100 % = óvalo.', { pct: true }),
      ] },
      { id: 'f-can', t: 'Cabina', sum: () => optName('canopy'), when: (d) => fOn(d) && kindF(d) !== 'profile', fields: [partTile('canopy'),
        F('fuselage.canopy.x0', 'Empieza en', 'mm del morro', 0, 800, 1, '', { hi: 3500, when: domeOn, get: E('fuselage.canopy.x0') }), F('fuselage.canopy.len', 'Largo', 'mm', 40, 400, 1, '', { lo: 25, hi: 1500, when: domeOn, get: E('fuselage.canopy.len') }),
        F('fuselage.canopy.w', 'Ancho', 'mm', 15, 150, 1, '', { lo: 12, hi: 400, when: domeOn, get: E('fuselage.canopy.w') }), F('fuselage.canopy.h', 'Alto', 'mm', 0, 120, 1, 'Cuánto sobresale del lomo.', { hi: 400, when: domeOn, get: E('fuselage.canopy.h') }),
        { k: 'chk', p: 'fuselage.canopy.hatch', l: 'Tapa de batería', h: 'La cabina se quita para meter la batería: no hace falta otra tapa.', when: (d) => ['bubble', 'razorback', 'glider'].includes(can(d)), get: E('fuselage.canopy.hatch') }] },
      { id: 'f-hatch', t: 'Tapa de batería', sum: (d) => (d.fuselage.hatch.on ? '' : 'no'), when: (d) => fOn(d) && kindF(d) !== 'profile', fields: [
        { k: 'chk', p: 'fuselage.hatch.on', l: 'Tapa', h: 'Por aquí entra la batería. Es una pieza aparte.' },
        { k: 'seg', p: 'fuselage.hatch.side', l: 'Lado', opts: [['top', 'Arriba'], ['bottom', 'Abajo']], when: (d) => d.fuselage.hatch.on && isV3(d), get: E('fuselage.hatch.side') },
        F('fuselage.hatch.x0', 'Empieza en', 'mm', 0, 600, 1, 'Distancia desde el morro.', { when: (d) => d.fuselage.hatch.on, hi: 4000 }),
        F('fuselage.hatch.len', 'Largo', 'mm', 30, 400, 1, 'Que quepa tu batería con holgura.', { when: (d) => d.fuselage.hatch.on, lo: 10, hi: 2000 }),
      ] },
      { id: 'f-boom', t: 'Tubos de cola', when: (d) => fOn(d) && ['pod_boom', 'twin_boom'].includes(kindF(d)), fields: [
        F('fuselage.boom.d', 'Diámetro del tubo', 'mm', 6, 20, 1, 'Tubo de carbono: es la cola del avión.', { lo: 4, hi: 30, when: (d) => kindF(d) === 'pod_boom', get: E('fuselage.boom.d') }),
        F('fuselage.booms.y', 'Separación del centro', 'mm', 50, 400, 1, 'La hélice tiene que caber entre los dos tubos.', { lo: 20, hi: 1200, when: (d) => kindF(d) === 'twin_boom', get: E('fuselage.booms.y') }),
        F('fuselage.booms.d', 'Diámetro de los tubos', 'mm', 6, 20, 1, '', { lo: 4, hi: 30, when: (d) => kindF(d) === 'twin_boom', get: E('fuselage.booms.d') })] },
    ],
  },
  {
    id: 'power', t: 'Motor', long: 'Motor y tren', intro: 'Motor, tren y colores. Los colores cambian el dibujo, no las piezas.',
    secs: [
      { id: 'm-eng', t: 'Motor', open: true, when: fOn, fields: [partTile('engines'),
        F('engines.prop_d', 'Diámetro de la hélice', 'mm', 76, 400, 1, '25,4 mm = 1 pulgada. Más grande = más empuje a baja velocidad.', { lo: 40, hi: 700, when: (d) => v3(d) && !['none', 'edf', 'edf_pods'].includes(eng(d)), get: E('engines.prop_d') }),
        F('engines.edf_d', 'Diámetro de la turbina', 'mm', 40, 90, 1, 'Las habituales: 50, 64, 70, 80 y 90 mm. Entra por una tapa de abajo y se atornilla a su asiento; las tomas de los lados tienen el área que necesita.', { lo: 27, hi: 130, when: (d) => ['edf', 'edf_pods'].includes(eng(d)), get: E('engines.edf_d') }),
        F('engines.y.0', 'Posición en el ala', '% semiala', 12, 80, 1, 'Del centro hacia la punta. Cada góndola lleva su motor y su variador; los cables pasan por dentro del ala.', { pct: true, when: (d) => ['twin', 'quad', 'edf_pods'].includes(eng(d)), get: E('engines.y.0') }),
        F('engines.y.1', 'Posición de los de fuera', '% semiala', 20, 90, 1, '', { pct: true, when: (d) => eng(d) === 'quad', get: E('engines.y.1') }),
        F('engines.h', 'Altura del pilón', 'mm', 40, 300, 1, 'La hélice tiene que pasar por encima del cuerpo.', { lo: 15, hi: 400, when: (d) => eng(d) === 'pylon', get: (d) => +(d.engines || {}).h || Math.round(+E('engines.prop_d')(d) / 2 + 15) }),
        { k: 'chk', p: 'engines.push', l: 'Hélice detrás', when: (d) => eng(d) === 'pylon', get: E('engines.push') },
        { k: 'chk', p: 'fuselage.firewall.on', l: 'Cortafuegos', h: 'Placa de 3 mm con los agujeros para atornillar el motor.', when: (d) => !v3(d) },
        { k: 'html', html: () => powerNote() }] },
      { id: 'm-mount', t: 'Soporte y carenado', when: (d) => fOn(d) && !['none', 'edf', 'edf_pods'].includes(eng(d)), fields: [
        { k: 'seg', p: 'fuselage.cowl.kind', l: 'Carenado', opts: [['none', 'Sin'], ['round', 'Redondo'], ['radial', 'Radial'], ['scoop', 'Con toma']], when: (d) => v3(d) && eng(d) === 'nose' && kindF(d) !== 'profile', get: E('fuselage.cowl.kind') },
        F('fuselage.cowl.len', 'Largo del carenado', 'mm', 20, 120, 1, 'Tiene que tapar el motor.', { lo: 12, hi: 250, when: (d) => E('fuselage.cowl.kind')(d) !== 'none' && eng(d) === 'nose' && kindF(d) !== 'profile' && v3(d), get: E('fuselage.cowl.len') }),
        { k: 'sel', p: 'fuselage.firewall.pattern', l: 'Agujeros del soporte', opts: [['16x19', '16 × 19 mm (motores 22xx / 23xx)'], ['19x25', '19 × 25 mm (motores 28xx)']], when: (d) => d.fuselage.firewall.on && ['nose', 'pusher'].includes(eng(d)), h: 'Distancia entre los tornillos de la cruz del motor. Van en el cortafuegos.' },
        { k: 'sel', p: 'engines.pattern', l: 'Agujeros del soporte', opts: [['16x19', '16 × 19 mm (motores 22xx / 23xx)'], ['19x25', '19 × 25 mm (motores 28xx)']], when: (d) => ['twin', 'quad', 'pylon'].includes(eng(d)), get: E('engines.pattern') },
        F('engines.motor_d', 'Diámetro del motor', 'mm', 18, 50, 1, '', { lo: 10, hi: 80, when: v3, get: E('engines.motor_d') }), F('engines.motor_len', 'Largo del motor', 'mm', 14, 60, 1, '', { lo: 8, hi: 90, when: v3, get: E('engines.motor_len') }),
        F('engines.nac_d', 'Grosor de la góndola', 'mm', 28, 90, 1, '', { lo: 18, hi: 160, when: (d) => ['twin', 'quad'].includes(eng(d)), get: E('engines.nac_d') }), F('engines.nac_len', 'Largo de la góndola', 'mm', 60, 250, 1, '', { lo: 40, hi: 500, when: (d) => ['twin', 'quad'].includes(eng(d)), get: E('engines.nac_len') }),
        F('fuselage.firewall.shaft', 'Agujero central', 'mm', 4, 14, 0.5, 'Para el eje trasero del motor.', { when: (d) => d.fuselage.firewall.on && ['nose', 'pusher'].includes(eng(d)) })] },
      { id: 'm-gear', t: 'Tren de aterrizaje', sum: () => optName('gear'), when: fOn, fields: [partTile('gear'), ...gearLegFields((d) => wheels(d)),
        F('gear.wheel_d', 'Diámetro de las ruedas', 'mm', 30, 120, 1, 'Pasto alto = ruedas grandes.', { lo: 20, hi: 160, when: wheels, get: E('gear.wheel_d') }),
        { k: 'chk', p: 'gear.spats', l: 'Ruedas carenadas', h: 'Gotas que tapan las ruedas: muy de los años 30.', when: wheels, get: E('gear.spats') },
        F('gear.track', 'Separación entre ruedas', '% envergadura', 10, 45, 1, 'Más ancho = no se va de lado al rodar. A lo largo, las ruedas se colocan según el CG y la hélice.', { pct: true, lo: 8, hi: 60, when: (d) => wheels(d) || gk(d) === 'floats', get: E('gear.track') }),
        F('gear.wire_d', 'Alambre', 'mm', 2, 5, 0.5, 'Acero de cuerda de piano: 3 mm hasta 1,5 kg.', { lo: 1.5, hi: 6, when: (d) => wheels(d), get: E('gear.wire_d') }),
        { k: 'html', html: () => (wheels(design) ? gearNote() : '') }] },
      { id: 'm-paint', t: 'Colores', sum: (d) => (d.paint ? '' : 'por defecto'), fields: [{ k: 'html', html: () => paintHtml() }] },
      { id: 'm-elec', t: 'Lista de compra', when: (d) => !!SZ.assistOf(d), fields: [{ k: 'html', html: () => { try { const e = SZ.summary(design, SZ.assistOf(design).T, {}); return `<ul class="buy">${e.elecText.split(' · ').map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`; } catch { return ''; } } }] },
    ],
  },
  { id: 'cuts', t: 'Cortes', long: 'Cortes y juntas', intro: 'Aquí partes el avión en trozos que quepan en tu impresora. Las juntas para pegarlos se añaden solas.', custom: true },
  { id: 'print', t: 'Imprimir', intro: 'Prepara las piezas terminadas, con juntas y huecos, y descárgalas listas para tu impresora.', custom: true },
];
// pasos del ala volante (fwpanels.js): Ala · Elevones y derivas · Cápsula y motor · Cortes · Imprimir
FWC.paint = () => paintHtml();
const FW_STEPS = fwSteps(FWC, STEPS.slice(4));
// en foamboard el tercer paso reúne fuselaje, motor y tren (los pasos 4 y 5 son «Método» y «Planos»)
const FOAM_STEPS = STEPS.map((s) => (s.id === 'fuse' ? { ...s, t: 'Cuerpo', long: 'Cuerpo, motor y tren', secs: [...s.secs, ...STEPS.find((q) => q.id === 'power').secs] } : s));
const steps = () => balsa.steps(foam.steps(isFW(design) ? FW_STEPS : design.build && (design.build.method === 'foamboard' || design.build.method === 'balsa') ? FOAM_STEPS : STEPS));   // (en foamboard los pasos 4–5 son «Método» y «Planos»)

// ------------------------------------------------------------------ dibujo del panel izquierdo
const STEP_IC = { tail: 'cola', fuse: 'fuselaje', power: 'motor', cuts: 'cortar', print: 'impresora3d', fwctrl: 'flap', fwpod: 'fuselaje', 'foam-method': 'foamboard', 'foam-plans': 'documento', 'balsa-build': 'balsa' };
const stepIcon = (id) => (id === 'wing' ? (isFW(design) ? 'volante' : 'ala') : id === 'balsa-files' ? ((design.balsa || {}).cut === 'knife' ? 'cuter' : 'laser') : STEP_IC[id] || 'partes');
/* el dato que resume cada sección, a la derecha de su título: se ve sin abrirla y sigue al avión */
const optName = (part) => { try { return (parts.options(part).find((o) => o.id === parts.current(part)) || {}).name || ''; } catch { return ''; } };
const afName = (id) => (id ? store.prettyName(id, store.get(id).name) : '');
const strName = (d, k) => { const m = ((d[k] || {}).structure || {}).mode || 'solid'; return (STRUCT_MODES[m] || {}).label || ''; };
const sparSum = (d, k) => { const L = (d[k] || {}).spars || []; return L.length === 1 ? `Ø${fmt(L[0].d, 1)} mm` : L.length ? String(L.length) : 'no'; };
const ctrlSum = (d) => { const L = controlsOf(d); return !L.length ? 'no' : [...new Set(L.map((c) => (CTRL_TYPES[c.type] || {}).label))].join(' + '); };
const secInfo = (s) => { if (!s.sum) return ''; try { return s.sum(design) || ''; } catch { return ''; } };
function secSums() {
  const S = steps()[step]; for (const s of [...(S.secs || []), ...OWN_SECS]) { if (!s.sum) continue; const e = document.querySelector(`#step-body [data-sec="${s.id}"]>summary>small`), t = e && secInfo(s); if (e && e.textContent !== t) e.textContent = t; }
}
/* teléfono: en el último paso, el botón de bajar que en PC está en la barra */
function paintDown() { const m = (design.build || {}).method, b = $('#s-down'), wait = $('#b-export-top').disabled; b.disabled = wait; b.innerHTML = `${ic('bajar', 's')}<span>${wait ? 'Preparando…' : m === 'foamboard' ? 'Descargar planos' : m === 'balsa' ? 'Descargar archivos' : 'Descargar piezas'}</span>`; }
function renderStepsNav() {
  const SS = steps();
  $('#steps').innerHTML = SS.map((s, i) => `<button type="button" class="${i === step ? 'on' : ''}" data-step="${i}"${i === step ? ' aria-current="step"' : ''}${tip(s.long && s.long !== s.t ? s.long : '', { k: String(i + 1) })} data-tn="${esc(s.t)}">${ic(stepIcon(s.id))}<span class="t">${esc(s.t)}</span></button>`).join('');
  const prev = SS[step - 1], next = SS[step + 1], P = $('#s-prev'), N = $('#s-next');
  P.hidden = !prev; P.innerHTML = prev ? `${ic('anterior', 's')}<span>${esc(prev.t)}</span>` : ''; if (prev) P.setAttribute('aria-description', 'Paso anterior');
  N.hidden = !next; N.innerHTML = next ? `<span>${esc(next.t)}</span>${ic('siguiente', 's')}` : ''; if (next) N.setAttribute('aria-description', 'Paso siguiente');
  $('#s-down').hidden = !!next; paintDown();
  document.body.classList.toggle('fw', isFW(design));
}

function afButton(f) {
  const id = getPath(design, f.p);
  if (f.tip && !id) {
    return `<div class="fld"><div class="fl">${fieldLabel(f)}</div>
      <button type="button" class="u-tj afbtn same" data-af="${esc(f.p)}" aria-haspopup="dialog"><span class="afi"><b>Igual que la raíz</b></span>${ic('derecha', 's')}</button>
      ${fieldHelp(f)}</div>`;
  }
  const e = store.get(id), name = store.prettyName(id, e.name);
  const sub = e.status === 'error' ? 'no se pudo cargar: forma aproximada' : e.approx ? 'cargando forma…' : `espesor ${fmt(e.st.thickness, 1)} % · curvatura ${fmt(e.st.camber, 1)} %`;
  return `<div class="fld"><div class="fl">${fieldLabel(f)}</div>
    <button type="button" class="u-tj afbtn ${e.status === 'error' ? 'bad' : ''}" data-af="${esc(f.p)}" aria-haspopup="dialog"${e.status === 'error' || e.approx ? '' : tip(sub)}>${thumb(e.approx ? null : e)}<span class="afi"><b>${esc(name)}</b>${e.status === 'error' || e.approx ? `<small>${esc(sub)}</small>` : ''}</span>${ic('derecha', 's')}</button>
    ${fieldHelp(f)}</div>`;
}

function sparsHtml(p) {
  const arr = getPath(design, p) || [];
  const rows = arr.map((sp, i) => `<div class="spar"><div class="sph"><b>Larguero ${i + 1}</b><button type="button" class="x" data-act="spar-del" data-p="${esc(p)}" data-i="${i}"${tip('', { n: 'Quitar' })}>${ic('cerrar', 's')}</button></div>
    ${numField({ p: `${p}.${i}.pos`, l: 'Posición', u: '% cuerda', min: 10, max: 70, step: 1, pct: true }, sp.pos)}
    ${numField({ p: `${p}.${i}.d`, l: 'Diámetro', u: 'mm', min: 2, max: 12, step: 0.5, lo: 1, hi: 25 }, sp.d)}</div>`).join('');
  return `<div class="spars">${rows || '<div class="muted">Sin largueros</div>'}
    <div class="btnrow"><button type="button" class="u-b u-l" data-act="spar-add" data-p="${esc(p)}" ${arr.length >= 3 ? 'disabled' : ''}${tip('Tubos o varillas de carbono que atraviesan todas las piezas: dan rigidez y sirven de guía al pegar.')}>${ic('nuevo')}Añadir larguero</button></div></div>`;
}

function fieldHtml(f) {
  if (f.when && !f.when(design)) return '';
  const v = fieldValue(design, f);
  switch (f.k) {
    case 'num': return numField(f, v);
    case 'chk': return chkField(f, v);
    case 'seg': return segField(f, v);
    case 'sel': return selField(f, v);
    case 'af': return afButton(f);
    case 'spars': return sparsHtml(f.p);
    case 'spars2d': return sparEditorHtml(design, f.kind, store.res);     // editor de refuerzos (refuerzos.js)
    case 'ribs2d': return ribStripHtml(design, f.kind, store.res);
    case 'ctrls': return controlsPanelHtml(design, store.res);           // lista de mandos (ctrlpanel.js, anexo 3)
    case 'struct': return structureSelectorHtml(design, f.kind, f);      // tipo de refuerzo con mini dibujos
    case 'html': return f.html();
    case 'planform': return planformHtml(design, f.kind, store.res);        // planta y diedro arrastrables (planform.js)
    case 'fuse': return fuseEditHtml(design, store.res);                   // perfil del fuselaje (fusedit.js)
    default: return '';
  }
}

// notas del paso «Motor y tren»
function powerNote() {
  const s = calcStats(design), out = [];
  if (s.prop_clearance != null) out.push(`<div class="fwl ${s.prop_clearance >= 20 ? 'g' : 'y'}">Hélice a ${fmt(s.prop_clearance)} mm del suelo${s.prop_clearance >= 20 ? '' : ': alarga el tren o usa una más pequeña.'}</div>`);
  return out.join('');
}
function gearNote() {
  const g = design.gear || {}, auto = g.main_x == null && g.h == null;
  return auto ? '' : `<div class="btnrow"><button type="button" class="u-b u-l" data-act="gear-auto"${tip('Coloca las ruedas según el CG y la hélice. Ahora su posición está fijada.')}>${ic('automatico', 's')}Posición automática</button></div>`;
}
function paintHtml() {
  const p = paintOf(design), on = !!design.paint, sample = on ? '' : `<div class="psample" role="group" aria-label="Color de muestra">${finish.SAMPLES.map(([c, n]) => `<button type="button" data-act="sample" data-c="${c}" style="--paint:${c}" aria-pressed="${finish.sample() === c}"${tip('', { n })}></button>`).join('')}</div>`;
  if (isFW(design)) return sample;
  return `${sample}<div class="pgrid paint in">${SCHEMES.map((s) => `<button type="button" class="pcd ${on && s.id === p.scheme ? 'on' : ''}" data-act="paint" data-scheme="${s.id}" aria-pressed="${on && s.id === p.scheme}"${tip(s.desc)}><span class="psv">${schemeSvg(s.id, p.c1, p.c2, p.c3, { w: 62, h: 46 })}</span><b>${esc(s.name)}</b></button>`).join('')}</div>
    <div class="ppal">${PALETTES.map((q) => `<button type="button" data-act="paint" data-pal="${q.id}" class="${on && q.c1 === p.c1 && q.c2 === p.c2 ? 'on' : ''}" aria-pressed="${on && q.c1 === p.c1 && q.c2 === p.c2}"${tip('', { n: q.name })}><i style="background:${q.c1}"></i><i style="background:${q.c2}"></i><i style="background:${q.c3}"></i></button>`).join('')}
    <span class="pown">${[1, 2, 3].map((k) => `<label data-tn="Color ${k}"><input type="color" data-col="c${k}" value="${p['c' + k]}" aria-label="Color ${k}"></label>`).join('')}</span></div>`;
}
function secHtml(s, body) {
  const open = s.id in secOpen ? secOpen[s.id] : !!s.open;
  return `<details class="sec" data-sec="${s.id}" ${open ? 'open' : ''}><summary><span>${esc(s.t)}</span>${s.badge ? `<span class="badge">${s.badge}</span>` : ''}${s.sum ? `<small>${esc(secInfo(s))}</small>` : ''}${ic('abajo', 's')}</summary><div class="body">${body}</div></details>`;
}

/* el título del paso va en la cabecera del panel (panels.js), con su explicación en la ayuda */
function renderTitle() {
  const S = steps()[step], h = $('#left>.phead .pt'); if (!h) return;
  h.innerHTML = `<button type="button" class="u-lab"${tip(S.intro || '')}>${esc(S.long || S.t)}</button>`;
}
function renderStep() {
  const S = steps()[step], box = $('#step-body'), top = box.scrollTop, T = design.assist && SZ.typeOf(design.assist.type);
  let html = '';
  if (step === 0) html += typeSelectorHtml(design, typePending) + (T && T.beta ? '<p class="u-leg">Beta: modelo nuevo</p>' : '');       // la pregunta de «Convertir en ala volante» (menú del avión)
  renderTitle();
  if (S.top) html += S.top();
  if (S.id === 'cuts') html += cutsStepHtml();
  else if (S.id === 'print') html += printStepHtml();
  else for (const s of S.secs) { if (s.when && !s.when(design)) continue; const bd = s.fields.map(fieldHtml).join(''); if (bd.trim()) html += secHtml(s, s === S.secs[0] && S.low ? bd + S.low() : bd); }
  box.innerHTML = html;
  spanPanel(box, design);
  const sizing = box.querySelector('[data-sec=w-size],[data-sec=fw-size]');
  const profile = box.querySelector('[data-sec=w-af],[data-sec=fw-af]');
  if (sizing && profile && (sizing.compareDocumentPosition(profile) & 2)) profile.before(sizing);
  box.scrollTop = top;
  updateDynamic();
  foam.onStep(S); balsa.onStep(S);
}

function renderMassBox() {
  if (isFW(design)) { $('#mass-box').innerHTML = fwMassHtml(design, numField); return; }   // + margen estático y C_L de crucero
  $('#mass-box').innerHTML = numField({ p: 'mass.target_g', l: 'Peso objetivo', u: 'g', min: 100, max: 4000, step: 10, lo: 20, hi: 20000,
    h: 'El avión listo para volar: piezas, motor, batería, servos y receptor. Con este peso se eligen las medidas y el motor.' }, design.mass.target_g);
}

function renderAll() {
  { const i = steps().findIndex((s) => s.id === stepId); step = i >= 0 ? i : clamp(step, 0, steps().length - 1); stepId = sid(); }   // (al cambiar de clásico a ala volante, o a foamboard, cambia la lista de pasos)
  $('#d-name').value = design.name || '';
  renderStepsNav(); renderStep(); renderMassBox(); renderSaved(); undoButtons();
}

// ------------------------------------------------------------------ paso 4: cortes y juntas
const MAT_NAME = { pla: 'PLA', lwpla: 'LW-PLA', petg: 'PETG' };
const AXIS_TXT = { wing: 'del centro', wing2: 'del centro', wing3: 'del centro', htail: 'del centro', vtail: 'de la base', fuselage: 'del morro' };
function pinDiagram(n) {
  const rows = Array.from({length:n}, (_,i) => 29 + (i-(n-1)/2)*14);
  return `<svg viewBox="0 0 220 64" class="jsvg">
    <rect x="8" y="8" width="78" height="48" rx="5" class="pa"/>
    <rect x="134" y="8" width="78" height="48" rx="5" class="pb"/>
    ${rows.map(y => `<g transform="translate(0,${y})"><rect x="66" width="20" height="6" class="hole"/>
      <rect x="93" width="34" height="6" rx="3" class="pin"/><rect x="134" width="20" height="6" class="hole"/></g>`).join('')}
    </svg>`;
}
const JOINT_SVG = {
  tenon: `<svg viewBox="0 0 220 64" class="jsvg"><rect x="8" y="12" width="78" height="40" rx="5" class="pa"/><rect x="84" y="24" width="34" height="16" rx="2" class="pa"/>
    <rect x="132" y="12" width="80" height="40" rx="5" class="pb"/><rect x="132" y="22" width="38" height="20" rx="2" class="hole"/>
    <path d="M118 32 h10" class="arrow"/><text x="100" y="60">espiga</text><text x="152" y="60">hueco</text></svg>`,
  none: `<svg viewBox="0 0 220 64" class="jsvg"><rect x="20" y="12" width="88" height="40" rx="5" class="pa"/><rect x="112" y="12" width="88" height="40" rx="5" class="pb"/><rect x="108" y="10" width="4" height="44" class="glue"/><text x="92" y="62">pegamento</text></svg>`,
};
const JOINT_TXT = {
  tenon: 'Un tapón con la forma del perfil entra en el hueco de la pieza siguiente. Alinea y pega fuerte.',
  pins: 'Salen menos si el perfil es fino o los largueros no dejan sitio. Compruébalo en las piezas reales.',
  none: 'Las piezas se pegan a tope: resiste menos. Refuérzalas con largueros.',
};

const kindName = (k) => (k === 'fuselage' ? 'Cuerpo' : KIND_LABEL[k]);                     // (KIND_LABEL sale también en los archivos: ahí sigue «Fuselaje»)
const twoSides = (k) => ['wing', 'wing2', 'wing3', 'htail'].includes(k);
function cutListHtml() {
  return KINDS.filter((k) => isOn(design, k)).map((kind) => {
    const cs = (design.cuts[kind] || []).map(Number);
    const L = axisLen(design, kind), segs = segmentsOf(design, kind);
    const rows = cs.map((c, i) => `<div class="crow"><input type="number" class="cutin" data-kind="${kind}" data-i="${i}" min="5" max="${Math.round(L - 5)}" step="1" value="${Math.round(c * 10) / 10}" aria-label="Corte ${i + 1}, en milímetros"><i>mm ${AXIS_TXT[kind]}</i>
      <button type="button" class="u-ib" data-act="cut-del" data-kind="${kind}" data-i="${i}"${tip('', { n: 'Quitar este corte' })}>${ic('cerrar', 's')}</button></div>`).join('');
    const parts = segs.map(([a, b]) => fmt(b - a)).join(' + ');
    return `<div class="cutk"><div class="ch"><b class="u-lab"${tip(`Largos: ${parts} mm${kind === 'wing' ? ' · el centro siempre se separa en ala izquierda y derecha' : ''}`)}>${kindName(kind)}</b><span class="muted">${segs.length} ${segs.length === 1 ? 'trozo' : 'trozos'}${twoSides(kind) ? ' por lado' : ''}</span>
      <button type="button" class="u-ib" data-act="cut-add" data-kind="${kind}"${tip('En el trozo más largo', { n: 'Añadir un corte' })}>${ic('nuevo', 's')}</button></div>
      ${rows}</div>`;
  }).join('') + podCutRow(design);
}

/* las secciones que se escriben enteras aquí abajo, con su resumen */
const OWN_SECS = [
  { id: 'c-bed', t: 'Impresora', sum: (d) => d.print.bed.map((v) => fmt(v)).join(' × ') },
  { id: 'c-cuts', t: 'Cortes', open: true },
  { id: 'c-pieces', t: 'Trozos', sum: () => { const n = preview.pieces.length, bad = preview.pieces.filter((p) => !p.fits).length; return bad ? `${n} · ${bad} no ${bad === 1 ? 'cabe' : 'caben'}` : `${n} · todos caben`; } },
  { id: 'c-joint', t: 'Juntas', sum: (d) => ({ tenon: 'espiga', pins: 'pasadores', none: 'sin junta' }[d.print.joint] || '') },
  { id: 'p-mat', t: 'Material', open: true, sum: (d) => MAT_NAME[d.print.material] || '' },
  { id: 'p-gen', t: 'Piezas', open: true },
  { id: 'p-exp', t: 'Descarga', open: true },
];
const OWN = (id) => OWN_SECS.find((s) => s.id === id);
function cutsStepHtml() {
  const P = design.print, j = P.joint, count = [1,3].includes(+P.pin_count) ? +P.pin_count : 2;
  const bed = secHtml(OWN('c-bed'),
    `<div class="bed3">${[0, 1, 2].map((i) => numField({ p: `print.bed.${i}`, l: ['Cama X', 'Cama Y', 'Altura Z'][i], u: 'mm', min: 100, max: 500, step: 5, lo: 50, hi: 1500, h: ['Ancho útil. Mira la ficha de tu impresora: por ejemplo, 220 × 220 × 250.', 'Fondo útil', 'Alto útil. Las piezas se imprimen de pie sobre su cara de corte.'][i] }, P.bed[i])).join('')}</div>`);
  const cuts = secHtml(OWN('c-cuts'),
    `<div class="btnrow"><button type="button" class="u-b u-l" data-act="auto-cuts"${tip('Trozos que caben en tu impresora')}>${ic('automatico')}Automático</button><button type="button" class="u-b u-l ${cutMode ? 'on' : ''}" data-act="cut-mode" aria-pressed="${cutMode}"${tip('Toca el avión donde quieras partirlo', { k: 'C' })}>${ic('cortar')}<span>${cutMode ? 'Cortando…' : 'Manual'}</span></button></div>
     <div id="cut-lists">${cutListHtml()}</div>
     <div class="btnrow"><button type="button" class="u-b u-t" data-act="cuts-clear">${ic('borrar', 's')}Borrar cortes</button></div>`);
  const pieces = secHtml(OWN('c-pieces'), `<div id="pv-sum"></div><div id="pv-list" class="plist"></div>`);
  const joints = secHtml(OWN('c-joint'),
    `${segField({ p: 'print.joint', l: 'Tipo de junta', h: JOINT_TXT[j] || '', opts: [['tenon', 'Espiga'], ['pins', 'Pasadores'], ['none', 'Sin junta']] }, j)}
     ${j === 'pins' ? segField({p:'print.pin_count', l:'Pasadores por corte', opts:[[1,'Simple'],[2,'Doble'],[3,'Triple']]},count) : ''}
     <div class="jbox">${j === 'pins' ? pinDiagram(count) : JOINT_SVG[j] || ''}</div>
     ${j !== 'none' ? numField({ p: 'print.clear', l: 'Holgura', u: 'mm', min: 0, max: 0.6, step: 0.05, h: 'Si las piezas encajan muy duras, súbela; si bailan, bájala. 0,2 mm suele ir bien.' }, P.clear) : ''}
     ${j !== 'none' ? numField({ p: 'print.tenon_len', l: j === 'pins' ? 'Profundidad' : 'Largo de la espiga', u: 'mm', min: 4, max: 30, step: 1, h: 'Cuánto entra en cada pieza.' }, P.tenon_len) : ''}
     ${j === 'pins' ? numField({ p: 'print.pin_d', l: 'Diámetro del pasador', u: 'mm', min: 1.5, max: 5, step: 0.05, h: '1,75 = trozos de filamento; 3 = palillos o varilla.' }, P.pin_d) : ''}`);
  return bed + cuts + pieces + joints;
}

function previewListHtml() {
  return preview.pieces.map((p, i) => {
    const d = p.print_dims.map((v) => fmt(v)).join(' × ');
    return `<div class="pi ${p.fits ? '' : 'bad'} ${hiId === p.id ? 'hi' : ''}" data-pid="${esc(p.id)}"><span class="swc" style="background:${hex(colorOf(p, i, 'pieces'))}"></span>
      <span class="pn">${esc(p.name)}</span><span class="pd">${d}</span><span class="pf"${p.flat || p.diag ? tip(p.flat ? 'Cabe tumbada, no de pie sobre su cara de corte' : 'Cabe girada en diagonal sobre la cama') : ''}>${p.fits ? `${ic('listo', 's')}${p.split > 1 ? `<small>en ${p.split} partes</small>` : p.flat ? '<small>tumbada</small>' : p.diag ? '<small>diagonal</small>' : ''}` : `${ic('cerrar', 's')}no cabe`}</span></div>`;
  }).join('');
}

// ------------------------------------------------------------------ paso 5: imprimir
function printStepHtml() {
  const P = design.print, cur = isCurrentBuild();
  const mat = secHtml(OWN('p-mat'),
    segField({ p: 'print.material', l: 'Filamento', h: { pla: 'PLA: fácil de imprimir, algo pesado. Usa paredes finas.', lwpla: 'LW-PLA: se espuma al imprimir y pesa casi la mitad. Hay que ajustar la temperatura y el caudal.', petg: 'PETG: aguanta golpes y sol; pesa un poco más que el PLA.' }[P.material] || '', opts: [['pla', 'PLA'], ['lwpla', 'LW-PLA'], ['petg', 'PETG']] }, P.material)
    + (isV3(design) && !isFW(design) && isOn(design, 'fuselage') ? segField({ p: 'print.mesh', l: 'Superficie del cuerpo', h: 'Extra lisa: facetas más pequeñas. Cambia el aspecto; tarda más en prepararse y los archivos pesan el doble o más.', opts: [['', 'Normal'], ['fine', 'Extra lisa']] }, P.mesh === 'fine' ? 'fine' : '') : ''));
  let gen;
  if (building) gen = `<div class="genbox"><span class="spin"></span><div><b>Preparando las piezas…</b><div class="muted">Unos segundos; la primera vez, más.</div></div></div>`;
  else if (!built) gen = `<button type="button" class="u-b u-l u-w" data-act="build"${tip('Las piezas terminadas, para verlas antes de descargarlas: juntas, huecos de los largueros, costillas y asiento del ala.')}>${ic('solido')}Preparar piezas</button>`;
  else if (!cur) gen = `<div class="u-av">${ic('aviso')}<div>El diseño cambió<br><button type="button" class="u-b u-l" data-act="build">${ic('automatico', 's')}Preparar de nuevo</button></div></div>`;
  else {
    const r = built.resp, tot = r.pieces.reduce((a, p) => a + (+p.mass_g || 0), 0), bad = r.pieces.filter((p) => !p.fits_bed).length;
    gen = `<div class="seg wide2"><button type="button" data-act="show-preview" class="${showingReal ? '' : 'on'}" aria-pressed="${!showingReal}">Vista previa</button><button type="button" data-act="show-real" class="${showingReal ? 'on' : ''}" aria-pressed="${showingReal}">Piezas reales</button></div>
      <label class="sw"><input type="checkbox" data-act="explode" ${exploded ? 'checked' : ''}><span class="knob"></span><span>Despiece</span></label>
      <div class="sum ${bad ? 'bad' : 'ok'}">${r.pieces.length} piezas · ${fmt(tot)} g de ${esc(MAT_NAME[P.material] || P.material)} · ${bad ? `${bad} no ${bad === 1 ? 'cabe' : 'caben'}` : 'todas caben'}</div>
      <div id="real-list" class="plist">${r.pieces.map((p, i) => `<div class="pi ${p.fits_bed ? '' : 'bad'}" data-pid="${esc(p.id)}"><span class="swc" style="background:${hex(colorOf({ fits: p.fits_bed }, i, 'pieces'))}"></span>
        <span class="pn">${esc(p.name)}${(p.warn || []).length ? `<small class="pw">${p.warn.map(esc).join(' · ')}</small>` : ''}</span>
        <span class="pd">${(p.print_size || []).map((v) => fmt(v)).join(' × ')}</span><span class="pm">${fmt(p.mass_g)} g</span><span class="pf">${ic(p.fits_bed ? 'listo' : 'cerrar', 's')}</span></div>`).join('')}</div>
      ${(r.warnings || []).length ? `<div class="warns">${r.warnings.map((w) => `<div class="u-av">${ic('aviso')}<div>${esc(w)}</div></div>`).join('')}</div>` : ''}
      <button type="button" class="u-b u-t" data-act="build-again">${ic('automatico', 's')}Preparar de nuevo</button>`;
  }
  const fmtSel = lsGet(LS.fmt, 'stl');
  const pr = PR.prefs(), exp = secHtml(OWN('p-exp'),
    `<div class="fld"><div class="fl"><label for="exp-prog">Laminador</label></div><select id="exp-prog">${PR.PROGS.map(([v, l]) => `<option value="${v}" ${v === pr.prog ? 'selected' : ''}>${l}</option>`).join('')}</select></div>${PR.loose() ? '' : PR.tune('data-pr')}
     <div class="fld" ${PR.loose() ? '' : 'hidden'}><div class="fl"><label for="exp-fmt">Formato</label></div><select id="exp-fmt">${[['stl', 'STL (para el laminador)'], ['step', 'STEP (para editar en CAD)'], ['both', 'STL y STEP']].map(([v, l]) => `<option value="${v}" ${v === fmtSel ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
     <button type="button" class="u-b u-l u-w" data-act="export"${tip('Un ZIP con las piezas y un LEEME.txt: orden de pegado, largueros que hay que cortar y dónde va el CG.')}>${ic('bajar')}Descargar piezas</button>`);
  return mat + secHtml(OWN('p-gen'), gen) + exp;
}

// partes del panel que cambian con cada movimiento (sin redibujar los controles)
function updateDynamic() {
  const pl = $('#pv-list');
  if (pl) {
    pl.innerHTML = previewListHtml();
    const bad = preview.pieces.filter((p) => !p.fits).length;
    $('#pv-sum').innerHTML = bad ? `<div class="u-av mal">${ic('aviso')}<div>${bad} no ${bad === 1 ? 'cabe' : 'caben'} en tu impresora: añade cortes.</div></div>` : '';
  }
  const btn = $('[data-act="cut-mode"]');
  if (btn) { btn.classList.toggle('on', cutMode); btn.setAttribute('aria-pressed', String(cutMode)); btn.querySelector('span').textContent = cutMode ? 'Cortando…' : 'Manual'; }
  { const b = $('#v-cut'); b.classList.toggle('on', cutMode); b.setAttribute('aria-pressed', String(cutMode)); }
  secSums();
  planEd.refresh(); fuseEd.refresh();
  refreshCtrls($('#step-body'), design, store.res);              // dibujo en planta de los mandos (anexo 3)
}

// ------------------------------------------------------------------ panel derecho: datos de vuelo (flight.js; el ala volante, fwpanels.js)
function renderStats() {
  if (isFW(design)) { $('#stats').innerHTML = fwStatsHtml(design, FWC); return; }   // ala volante: NP, margen, Panknin… (fwpanels.js)
  const real = isCurrentBuild(), A = SZ.assistOf(design), bal = balanceNow(), st = calcStats(A && A.auto.mass ? conPeso(design, bal) : design);
  $('#stats').innerHTML = flightHtml(design, { st, pieces: real ? built.resp.pieces : preview.pieces, real, getAf: store.res, type: A ? A.T : null, balance: bal });
}

// ------------------------------------------------------------------ vista 3D
let upd = 0;
function scheduleUpdate() {
  { const a = JSON.stringify(design) === hist.list[hist.i]; preHooks.forEach((f) => f('update')); if (a) hist.list[hist.i] = JSON.stringify(design); }      // (lo que ajusta solo no es un paso nuevo)
  // ala volante con «torsión automática»: la torsión sigue a la fórmula de Panknin (antes de guardar en el historial)
  if (applyAuto(design, (id) => store.aero(id))) refreshField($('#step-body'), design, 'wing.twist');
  if (!upd) upd = requestAnimationFrame(() => { upd = 0; updateAll(); });
}
// piezas que el servidor parte además por su cuenta (alas muy anchas a lo largo, tubo de escape en dos): sí caben
function markLong() {
  if (!isV3(design)) return;
  for (const p of preview.pieces) if (!p.fits) { const n = serverSplits(design, p, { getAf: store.res }); if (n > 1) { p.fits = true; p.flat = false; p.diag = false; p.split = n; } }
}
function updateAll() {
  try {
    preview = buildPreview(design, store.res); previewOk = true; markLong();
  } catch (err) {
    console.error(err); previewOk = false;
    status('No se pudo dibujar el avión con estas medidas: ' + err.message, 'err');
    return;
  }
  view.setPreview(preview.pieces, colorMode(), ctx());
  view.setDeco(preview.deco);
  updateMarkers(); updateCutRings();
  let zmin = Infinity;
  for (const p of preview.pieces) zmin = Math.min(zmin, p.box.min[2]);
  view.setGround(Number.isFinite(zmin) ? Math.min(zmin - 40, -design.fuselage.height * 1.42) : -80);
  renderStats(); updateDynamic(); updateLegend();
  foam.update(); balsa.update();
  finish(design);
  refreshBalance(); parts.sync();
  if (window.plane && window.plane.radio) window.plane.radio.sync();   // servos y mandos (radiolab.js)
  if (!isCurrentBuild() && showingReal) { setReal(false); if (built) status('El diseño cambió: prepara las piezas de nuevo en «Imprimir».'); }   // (también tras cargar una plantilla: built = null)
  const n = store.pending();
  $('#af-chip').hidden = !n;
  if (n) $('#af-chip').textContent = `Cargando ${n === 1 ? 'perfil' : n + ' perfiles'}… (se dibuja uno parecido mientras tanto)`;
  document.title = `${design.name || 'Avión'} · RC Plane Workshop`;
  if (fitNext) { fitNext = false; frameAll(); }
}

function updateMarkers() {
  const s = calcStats(design);
  let zmin = Infinity, zmax = -Infinity;
  for (const p of preview.pieces) { zmin = Math.min(zmin, p.box.min[2]); zmax = Math.max(zmax, p.box.max[2]); }
  if (!Number.isFinite(zmin)) { zmin = -40; zmax = 40; }
  const ringMac = sectionRing(design, 'wing', Math.min(s.y_MAC, +design.wing.span / 2), store.res), ringRoot = sectionRing(design, 'wing', 0, store.res);
  const top = (r) => r.reduce((m, p) => Math.max(m, p[2]), -Infinity);
  let bandZ = top(ringRoot) + 1.2;
  if (isOn(design, 'fuselage')) bandZ = Math.max(bandZ, +design.fuselage.height / 2 + 1.2);
  const fm = fwMarks(design, store.res, s);                  // ala volante: punto neutro (NP) y ranura del CG
  if (fm) bandZ = Math.max(bandZ, fm.zTop + 1.2);
  const lab = document.querySelector('#right.balancing') ? solve(loadingModel(design,preview.pieces,balanceNow())) : null;
  view.setMarkers({
    lab, cg: lab ? lab.cg : s.cg_x, cgMin: s.cg_min, cgMax: s.cg_max, zmin, zmax, bandZ, bandW: (isOn(design, 'fuselage') ? +design.fuselage.width : fm && design.pod.on ? +design.pod.width - 20 : 0) + 60,
    mac: s.MAC, macX: s.x_le_MAC, macY: s.y_MAC, macZ: top(ringMac) + 2.5, np: fm ? fm.np : null,
  });
  fwm.set(fm || npMark(design, store.res, s));
}

function updateCutRings() { view.setCutRings(cutRings(design, store.res), makeStep()); }

function updateLegend() {
  const el = $('#legend');
  if (showingReal) { el.innerHTML = `<span><i style="background:#5aa9e6"></i>Piezas reales del servidor</span><span><i style="background:#e5534b"></i>No cabe</span>`; return; }
  if (colorMode() === 'pieces') { el.innerHTML = `<span><i class="multi"></i>Cada color = una pieza</span><span><i style="background:#ffb000"></i>Batería</span><span><i style="background:#2f80f5"></i>Servos</span><span><i style="background:#e5534b"></i>No cabe en tu impresora</span><span><i class="ln"></i>Corte</span>`; return; }
  if (isFW(design)) { el.innerHTML = `<span><i style="background:#ece7dc"></i>Ala y derivas</span>${ctrlLegendHtml(design)}<span><i style="background:#6fa8dc"></i>Cápsula</span><span><i style="background:#7bd88f"></i>Zona buena del CG</span><span><i style="background:#ffb000"></i>Batería</span><span><i style="background:#2f80f5"></i>Servos</span><span><i style="background:#c77dff"></i>Punto neutro</span><span><i style="background:#f2c94c"></i>MAC</span>`; return; }
  el.innerHTML = `<span><i style="background:#ece7dc"></i>Ala y cola</span>${ctrlLegendHtml(design)}<span><i style="background:#6fa8dc"></i>Cuerpo</span><span><i style="background:#4fc9c0"></i>Tapa</span><span><i style="background:#7bd88f"></i>Zona buena del CG</span><span><i style="background:#ffb000"></i>Batería</span><span><i style="background:#2f80f5"></i>Servos</span><span><i style="background:#f2c94c"></i>MAC</span>`;
}

function setReal(on) {
  showingReal = !!on && isCurrentBuild();
  view.showReal(showingReal);
  view.setCutsVisible(!showingReal && !exploded);
  if (showingReal && cutMode) setCutMode(false);
  updateLegend();
  if (sid() === 'print') renderStep();
}
function setExplode(on) {
  exploded = !!on;
  if (exploded && cutMode) setCutMode(false);
  view.setExplode(exploded);
  view.setCutsVisible(!showingReal && !exploded);
  { const b = $('#v-explode'); b.classList.toggle('on', exploded); b.setAttribute('aria-pressed', String(exploded)); }
  const cb = $('input[data-act="explode"]');
  if (cb) cb.checked = exploded;
}

// ------------------------------------------------------------------ modo «Cortar aquí»
const MIRRORED = (k) => k === 'wing' || k === 'htail';
function setCutMode(on) {
  cutMode = !!on;
  if (cutMode) {
    if (sid() !== 'cuts') goStep('cuts');
    if (window.plane && window.plane.rail) window.plane.rail.step();
    if (showingReal) setReal(false);
    if (exploded) setExplode(false);
  } else { view.showCutPlane(null); tipAt(null); hoverCut = null; }
  $('#cut-banner').hidden = !cutMode;
  $('#view').classList.toggle('cutting', cutMode);
  updateDynamic();
}
function planeFor(ring, axis) {
  const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
  for (const p of ring) for (let k = 0; k < 3; k++) { mn[k] = Math.min(mn[k], p[k]); mx[k] = Math.max(mx[k], p[k]); }
  const c = mn.map((v, k) => (v + mx[k]) / 2), dims = mx.map((v, k) => v - mn[k] + 28);
  return { center: c, axis, size: [0, 1, 2].filter((k) => k !== axis).map((k) => dims[k]) };
}
function tipAt(ev, text, ok = true) {
  const t = $('#tip');
  if (!ev) { t.hidden = true; return; }
  const r = $('#view').getBoundingClientRect();
  t.hidden = false; t.textContent = text; t.classList.toggle('bad', !ok);
  t.style.left = Math.min(r.width - 260, ev.clientX - r.left + 16) + 'px';
  t.style.top = (ev.clientY - r.top + 14) + 'px';
}
function cutHover(ev) {
  const h = view.pick(ev);
  if (!h || !h.kind || !KINDS.includes(h.kind)) { view.showCutPlane(null); tipAt(null); hoverCut = null; return; }   // derivas de punta, cápsula…: no se cortan
  const kind = h.kind, L = axisLen(design, kind);
  const st = Math.round(stationOf(design, kind, h.point));
  let ok = true, msg = '';
  if (st < 10) { ok = false; msg = MIRRORED(kind) ? 'Aquí no: el centro ya se separa solo (lado izquierdo y derecho)' : kind === 'vtail' ? 'Demasiado cerca de la base' : 'Demasiado cerca del morro'; }
  else if (st > L - 10) { ok = false; msg = kind === 'fuselage' ? 'Demasiado cerca del final' : 'Demasiado cerca de la punta'; }
  const near = cutsOf(design, kind).find((c) => Math.abs(c - st) < 10);
  if (ok && near != null) { ok = false; msg = `Ya hay un corte en ${fmt(near)} mm`; }
  const rings = [sectionRing(design, kind, clamp(st, 0, L), store.res)];
  if (MIRRORED(kind)) rings.push(sectionRing(design, kind, clamp(st, 0, L), store.res, true));
  view.showCutPlane({ planes: rings.map((r) => ({ ...planeFor(r, AXIS[kind]), bad: !ok })), rings, bad: !ok });
  tipAt(ev, ok ? `${kindName(kind)}: cortar a ${fmt(st)} mm ${AXIS_TXT[kind]}${MIRRORED(kind) ? ' (y en el otro lado)' : ''}` : msg, ok);
  hoverCut = { kind, st, ok, msg };
}

function addCut(kind, pos, silent = false) {
  kind = kind === 'fuse' ? 'fuselage' : kind;
  if (!KINDS.includes(kind)) throw new Error('tipo de corte desconocido: ' + kind);
  const L = axisLen(design, kind), v = Math.round(+pos * 10) / 10;
  if (!(v > 0 && v < L)) { if (!silent) toast(`Ese corte (${fmt(v)} mm) está fuera de la pieza (0–${fmt(L)} mm).`, 'err'); return cutsOf(design, kind); }
  const arr = (design.cuts[kind] || []).map(Number).concat(v).sort((a, b) => a - b);
  design.cuts[kind] = arr;
  commit(); scheduleUpdate();
  if (sid() === 'cuts') $('#cut-lists') && ($('#cut-lists').innerHTML = cutListHtml());
  if (!silent) status(`Corte añadido: ${kindName(kind)} a ${fmt(v)} mm ${AXIS_TXT[kind]}${MIRRORED(kind) ? ' (en los dos lados)' : ''}.`);
  return cutsOf(design, kind);
}
function refreshCutLists() { const el = $('#cut-lists'); if (el) el.innerHTML = cutListHtml(); }

function doAutoCuts() {
  const r = isV3(design) ? autoCuts3(design, { getAf: store.res }) : autoCuts(design, store.res);
  for (const k of KINDS) if (isOn(design, k)) design.cuts[k] = r.cuts[k];
  podAutoCuts(design);                                              // la cápsula del ala volante (pod.js)
  commit(); scheduleUpdate(); refreshCutLists();
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const bad = preview.pieces.filter((p) => !p.fits);
    if (r.notes.length) r.notes.forEach((n) => toast(n, 'err', 9000));
    else if (bad.length) toast(`Aún no caben: ${bad.map((p) => p.name).join(', ')}. Añade un corte o usa una impresora más grande.`, 'warn', 9000);
    else toast(`${preview.pieces.length} piezas: todas caben`, 'ok');
  }));
}

// ------------------------------------------------------------------ servidor: generar piezas y exportar
function showBusy(title, sub, onCancel) {
  $('#busy-t').textContent = title; $('#busy-s').textContent = sub || '';
  $('#busy').hidden = false;
  const t0 = performance.now();
  clearInterval(showBusy.timer);
  showBusy.timer = setInterval(() => { $('#busy-e').textContent = `${Math.round((performance.now() - t0) / 1000)} s`; }, 500);
  $('#busy-e').textContent = '0 s';
  $('#busy-cancel').onclick = onCancel || null;
  $('#busy-cancel').hidden = !onCancel;
}
function hideBusy() { $('#busy').hidden = true; clearInterval(showBusy.timer); }

function build() {
  if (buildPromise) return buildPromise;
  const key = designKey();
  if (built && built.key === key) {
    setReal(true);
    return Promise.resolve(summaryOf(built.resp));
  }
  if (cutMode) setCutMode(false);
  const ctl = new AbortController(), body = JSON.stringify(withLegacy(design));   // (+ ailerons/elevons = el 1.er mando, para servidores sin la lista)
  building = ctl;
  if (sid() === 'print') renderStep();
  showBusy('Preparando las piezas…', 'Puede tardar unos segundos (la primera vez, más).', () => ctl.abort());
  status('Preparando las piezas…', 'busy');
  buildPromise = (async () => {
    try {
      const r = await fetch('/api/plane/build', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, signal: ctl.signal });
      if (!r.ok) throw new Error(await errText(r));
      const j = await r.json();
      if (!j || !Array.isArray(j.pieces)) throw new Error('respuesta inesperada del servidor');
      built = { key, resp: j };
      view.setReal(j.pieces, ctx());
      if (designKey() === key) { setReal(true); if (sid() !== 'print') goStep('print'); }
      newWeights(); exported(true, 'pieces');
      status(`Listo: ${j.pieces.length} piezas${j.time_s != null ? ` en ${fmt(j.time_s, 1)} s` : ''}.`);
      return summaryOf(j);
    } catch (err) {
      if (err.name === 'AbortError') { status('Cancelado.'); throw err; }
      if (!inSimple()) toast('No se pudieron preparar las piezas: ' + (err.message || err), 'err', 10000); else console.warn('piezas', err);
      exported(false, 'pieces');
      status('Error al preparar las piezas', 'err');
      throw err;
    } finally {
      building = null; buildPromise = null; hideBusy();
      if (sid() === 'print') renderStep();
    }
  })();
  return buildPromise;
}
function summaryOf(j) {
  return { ok: true, pieces: j.pieces.length, not_fitting: j.pieces.filter((p) => !p.fits_bed).map((p) => p.name), mass_g: j.pieces.reduce((a, p) => a + (+p.mass_g || 0), 0), time_s: j.time_s, warnings: j.warnings || [] };
}

// Cómo acabó generar las piezas o el ZIP: {ok, what: 'pieces' | 'zip'} (lo escucha simple.js). El que cancela no recibe nada. En Simple el mensaje técnico no sale: ella enseña el suyo.
const exported = (ok, what) => document.dispatchEvent(new CustomEvent('m3d:export', { detail: { ok, what } }));
const inSimple = () => document.documentElement.classList.contains('simple');

async function exportZip() {
  const sel = $('#exp-fmt'), format = !PR.loose() ? 'stl' : sel ? sel.value : lsGet(LS.fmt, 'stl');      // (el proyecto .3mf se hace aquí, con los STL)
  if (sel && PR.loose()) lsSet(LS.fmt, format);
  const ctl = new AbortController();
  showBusy('Preparando el ZIP…', '', () => ctl.abort());
  status('Preparando el ZIP…', 'busy');
  try {
    const r = await fetch('/api/plane/export', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ design: withLegacy(design), format }), signal: ctl.signal });
    if (!r.ok) throw new Error(await errText(r));
    const { blob, ready } = await PR.finish(await r.blob(), window.i18n ? window.i18n.lang() : 'es');
    if (ctl.signal.aborted) { status('Cancelado.'); return; }
    const cd = r.headers.get('Content-Disposition') || '', m = cd.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
    const name = m ? decodeURIComponent(m[1]) : `${slug(design.name)}.zip`;
    download(blob, name);
    if (window.inapp && window.inapp.held(() => exported(true, 'zip'))) { status(''); return; }      // navegador de TikTok, Instagram…: nada bajó todavía (inapp.js pregunta antes)
    exported(true, 'zip');
    status(`Descargado: ${name} (${fmt(blob.size / 1024)} KB)`);
    toast(ready ? `Descargado: ${name}. Dentro está el .3mf, con los ajustes de cada pieza.` : `Descargado: ${name}. Dentro están las piezas y el LEEME.txt con los pasos.`, 'ok');
  } catch (err) {
    if (err.name === 'AbortError') status('Cancelado.');
    else { if (!inSimple()) toast('No se pudo descargar: ' + (err.message || err), 'err', 10000); else console.warn('ZIP', err); status('Error al descargar', 'err'); exported(false, 'zip'); }
  } finally { hideBusy(); }
}

// ------------------------------------------------------------------ pasos
function setStep(i) {
  if (typeof i === 'string') { const k = steps().findIndex((s) => s.id === i); if (k < 0) return; i = k; }
  i = clamp(i | 0, 0, steps().length - 1);
  if (i === step) return;
  if (cutMode && steps()[i].id !== 'cuts') setCutMode(false);
  step = i; stepId = sid(); stepLook = null; lsSet(LS.step, stepId);
  if (stepId !== 'print' && showingReal) setReal(false);
  if (stepId === 'print' && isCurrentBuild()) setReal(true);
  renderStepsNav(); renderStep();
  $('#step-body').scrollTop = $('#left').scrollTop = 0;
  view.recolor(colorMode(), preview.pieces);
  updateCutRings(); updateLegend(); finish.sync(); parts.sync(); if (window.plane && window.plane.paintViews) window.plane.paintViews();
}

// ------------------------------------------------------------------ acciones (botones con data-act)
function tailPlace() {
  const f = design.fuselage, len = +f.length;
  if (design.htail.on) {
    design.htail.x = Math.round(len - +design.htail.root_chord - 8);
    const D = fuseDims(design, design.htail.x + 0.3 * design.htail.root_chord);
    design.htail.z = Math.round(f.on ? D.zc : 0);
  }
  if (design.vtail.on) {
    design.vtail.x = Math.round(len - +design.vtail.root_chord - 4);
    const D = fuseDims(design, design.vtail.x + 0.3 * design.vtail.root_chord);
    const hz = design.htail.on ? +design.htail.z + 0.06 * +design.htail.root_chord + 4 : D.zc;
    design.vtail.z = Math.round(f.on ? Math.max(hz, D.zc) : hz);
  }
  commit(); renderStep(); scheduleUpdate(); status('Cola colocada al final del cuerpo.');
}
function fuseFit() {
  let end = +design.wing.x + +design.wing.root_chord + 100;
  if (design.htail.on) end = Math.max(end, +design.htail.x + +design.htail.root_chord + 8);
  if (design.vtail.on) end = Math.max(end, +design.vtail.x + +design.vtail.root_chord + 4);
  design.fuselage.length = Math.round(end);
  commit(); renderStep(); scheduleUpdate(); status(`Largo del cuerpo: ${fmt(end)} mm.`);
}
function wingHeight(kind) {
  if (isV3(design)) { parts.set('pos', kind); return; }
  const h = +design.fuselage.height, c = +design.wing.root_chord;
  design.wing.z = Math.round(kind === 'high' ? h / 2 - 0.075 * c : kind === 'low' ? -h / 2 + 0.08 * c : -0.03 * c);
  commit(); renderStep(); scheduleUpdate();
  status(kind === 'high' ? 'Ala alta.' : kind === 'low' ? 'Ala baja.' : 'Ala media.');
}

// «Arreglar» de un aviso: pone los valores que propone la comprobación (con deshacer). Los grupos que toca pasan a manual sólo si hace falta
function applyFix(fix) {
  for (const [p, v] of Object.entries(fix.set)) setPath(design, p, clone(v));
  scheduleUpdate(); commit(); renderAll(); status(`Arreglado: ${fix.label.toLowerCase()}`);
}
// diseño que viene de «Armar por partes»: entra en el historial sin mover la cámara (salvo que cambie mucho de tamaño)
// EL equilibrio de este avión y de esta forma de hacerlo (equilibrio.js): lo leen Simple, «Datos de vuelo», «Equilibrio» y «Cálculos»; null si no se puede calcular
function newWeights() { if (!previewOk) return; renderStats(); updateMarkers(); refreshBalance(); document.dispatchEvent(new Event('m3d:balance')); }
function balanceNow() {
  const W = balsa.balance(), m = foam.api.method(); if (W) return W;
  if (m === 'balsa') return balsa.api.balsa.support().ok ? { wait: true } : null;
  const real = isCurrentBuild(), radio = window.plane && window.plane.radio, A = SZ.assistOf(design);
  try { return probando(design, equilibrio(design, { getAf: store.res, T: A ? A.T : null, method: m, real, pieces: real ? built.resp.pieces : preview.pieces, items: foam.massItems(), wall: (design.foam || {}).thickness, servos: radio ? radio.masses() : null }), m); } catch (err) { console.warn('equilibrio', err); return null; }
}
function applyDesign(d, msg) {
  const size = () => { const b = preview.pieces.reduce((m, p) => Math.max(m, p.box.max[0] - p.box.min[0], p.box.max[1]), 0); return b; }, was = size();
  built = null; design = foam.prepare(fillDefaults(d)); commit(); renderAll(); scheduleUpdate(); autosave(); undoButtons(); if (msg) status(msg);
  requestAnimationFrame(() => requestAnimationFrame(() => { if (was && Math.abs(size() / was - 1) > 0.25) view.setView('fit'); }));
}
function onAct(t, e) {
  const act = t.dataset.act;
  switch (act) {
    case 'wing-high': return wingHeight('high');
    case 'wing-mid': return wingHeight('mid');
    case 'wing-low': return wingHeight('low');
    case 'tail-place': return tailPlace();
    case 'fuse-fit': return fuseFit();
    case 'part': return parts.open(t.dataset.part);
    case 'part-set': return parts.set(t.dataset.part, t.dataset.v);
    case 'sample': finish.sample(t.dataset.c); setLook('paint'); return renderStep();
    case 'gallery': return gallery.open({});
    case 'wtab': wingTab = t.dataset.k; renderStep(); return undefined;
    case 'fix': return applyFix(JSON.parse(t.dataset.fix));
    case 'struts-on': design.struts = { on: true, kind: 'N', y: [0.68], chord: 14, t: 4, cabane: true }; commit(); renderStep(); scheduleUpdate(); return status('Montantes añadidos.');
    case 'w2-elev': { const k = t.dataset.k; design[k].controls = [{ id: 'e1', type: 'elevator', start: 0.2, end: 0.92, hinge: 0.7, gap: 0.8 }]; commit(); renderStep(); scheduleUpdate(); return status('Elevador añadido.'); }
    case 'gear-auto': { const g = design.gear || {}; g.main_x = null; g.nose_x = null; g.h = null; const A = SZ.assistOf(design); if (A) design.assist.auto.gear = true; commit(); renderStep(); scheduleUpdate(); return status('Ruedas en su posición automática.'); }
    case 'paint': { const q = PALETTES.find((x) => x.id === t.dataset.pal); design.paint = { ...paintOf(design), ...(t.dataset.scheme ? { scheme: t.dataset.scheme } : {}), ...(q ? { c1: q.c1, c2: q.c2, c3: q.c3 } : {}) }; commit(); renderStep(); scheduleUpdate(); return undefined; }
    case 'spar-add': {
      const arr = getPath(design, t.dataset.p) || [];
      arr.push({ pos: arr.length ? Math.min(0.65, +arr[arr.length - 1].pos + 0.2) : 0.28, d: arr.length ? +arr[arr.length - 1].d : 6 });
      setPath(design, t.dataset.p, arr); commit(); renderStep(); return scheduleUpdate();
    }
    case 'spar-del': {
      const arr = getPath(design, t.dataset.p) || [];
      arr.splice(+t.dataset.i, 1); commit(); renderStep(); return scheduleUpdate();
    }
    case 'cut-mode': return setCutMode(!cutMode);
    case 'auto-cuts': return doAutoCuts();
    case 'cuts-clear':
      for (const k of [...KINDS, 'pod']) design.cuts[k] = [];
      commit(); refreshCutLists(); scheduleUpdate(); return status('Cortes borrados');
    case 'cut-add': {
      const kind = t.dataset.kind, segs = segmentsOf(design, kind);
      const [a, b] = segs.reduce((m, s) => (s[1] - s[0] > m[1] - m[0] ? s : m), segs[0]);
      addCut(kind, Math.round((a + b) / 2)); return refreshCutLists();
    }
    case 'cut-del':
      design.cuts[t.dataset.kind].splice(+t.dataset.i, 1);
      commit(); refreshCutLists(); return scheduleUpdate();
    case 'build': case 'build-again':
      if (act === 'build-again') built = null;
      return build().catch(() => {});
    case 'show-real': return setReal(true);
    case 'show-preview': return setReal(false);
    case 'explode': return setExplode(t.type === 'checkbox' ? t.checked : !exploded);
    case 'export': return exportZip();
    default: return fwAct(act, t, FW_API);                    // tipo de avión, «Usar esta torsión»… (fwpanels.js)
  }
}
const FW_API = {
  d: () => design, aeroOf: (id) => store.aero(id), commit: () => commit(), renderAll: () => renderAll(), renderStep: () => renderStep(),
  update: () => scheduleUpdate(), status: (m) => status(m), setPending: (v) => { typePending = v; },
  loadTemplate: (id) => { built = null; const t = TEMPLATES.find((x) => x.id === id); replaceDesign(plantilla(id, store.res), `Plantilla «${t ? t.name : id}» cargada`); },
};

// ------------------------------------------------------------------ eventos del panel izquierdo y derecho
function numInput(t, final) {
  const fld = t.closest('.fld[data-p]');
  if (!fld) return false;
  const num = fld.querySelector('.num'), rng = fld.querySelector('.rng');
  const k = +t.dataset.k || 1;
  let v = parseFloat(t.value);
  if (!Number.isFinite(v)) { if (final) { num.value = rng.value; } return true; }
  const lo = +num.min, hi = +num.max;
  if (!final && (v < lo || v > hi)) return true;                 // se corrige al terminar de escribir
  v = clamp(v, lo, hi);
  if (final) num.value = String(v);
  if (t !== rng) rng.value = String(v);
  if (t !== num) num.value = rng.value;
  paintRange(rng);
  if (fld.dataset.p === 'wing.span' && !resizeWing(design, v)) {
    describeSpan(design, 'No se aplicó el cambio por los límites de cuerda o quiebro.');
    if (final || t === rng) { num.value = rng.value = design.wing.span; paintRange(rng); }
    return true;
  }
  setField(design, fld.dataset.p, Math.round(v / k * 1e6) / 1e6);   // campos virtuales y reglas del ala volante (fwpanels.js)
  scheduleUpdate();
  if (fld.dataset.p === 'wing.span') {
    for (const key of ['root_chord','tip_chord','kink.y','kink.chord']) refreshField($('#step-body'), design, 'wing.' + key);
  }
  describeSpan(design);
  if (final) {
    commit();
    if (fld.dataset.p === 'wing.span') askScale(design,store.res,next=>replaceDesign(next,'Dimensiones actualizadas'));
  }
  return true;
}
function onPanelInput(e) {
  const t = e.target;
  if (t.classList.contains('num') || t.classList.contains('rng')) return numInput(t, false);
  if (t.classList.contains('cutin')) {
    const v = parseFloat(t.value), kind = t.dataset.kind, L = axisLen(design, kind);
    if (Number.isFinite(v) && v > 0 && v < L) { design.cuts[kind][+t.dataset.i] = v; scheduleUpdate(); }
  }
  return undefined;
}
function onPanelChange(e) {
  const t = e.target;
  if (t.dataset.col) { design.paint = { ...paintOf(design), [t.dataset.col]: t.value }; commit(); renderStep(); scheduleUpdate(); return; }
  if (t.classList.contains('num') || t.classList.contains('rng')) { numInput(t, true); if (t.closest('.fld').dataset.p.startsWith('print.bed')) refreshCutLists(); return; }
  if (t.classList.contains('cutin')) {
    const kind = t.dataset.kind, L = axisLen(design, kind), v = clamp(parseFloat(t.value) || 0, 1, L - 1);
    design.cuts[kind][+t.dataset.i] = Math.round(v * 10) / 10;
    design.cuts[kind].sort((a, b) => a - b);
    commit(); refreshCutLists(); scheduleUpdate(); return;
  }
  if (t.dataset.act === 'explode') return onAct(t, e);
  if (t.type === 'checkbox' && t.dataset.p) { setField(design, t.dataset.p, t.checked); scheduleUpdate(); commit(); renderStep(); return; }
  if (t.tagName === 'SELECT' && t.dataset.p) { const old = getPath(design, t.dataset.p); setField(design, t.dataset.p, typeof old === 'number' ? +t.value : t.value); scheduleUpdate(); commit(); return; }
  if (t.id === 'span-policy') commit();
  if (t.id === 'exp-fmt') lsSet(LS.fmt, t.value);
  if (t.id === 'exp-prog') { PR.setPref('prog', t.value); renderStep(); }
}
function onPanelClick(e) {
  const t = e.target.closest('button, input[data-act]');
  if (!t || t.disabled) return;
  if (t.dataset.pr) { PR.setPref(t.dataset.pr.replace('pr-', ''), t.dataset.v); renderStep(); return; }      // «Cambiar ajustes» de impresión
  const seg = t.closest('.seg[data-p]');
  if (seg && t.dataset.v != null) {
    const p = seg.dataset.p, old = getPath(design, p);
    setPath(design, p, typeof old === 'number' || p === 'print.pin_count' ? +t.dataset.v : t.dataset.v);
    commit(); renderStep(); scheduleUpdate(); return;
  }
  if (t.dataset.af) { openAf(t.dataset.af); return; }
  if (t.dataset.act && t.tagName === 'BUTTON') onAct(t, e);
}
function openAf(path) {
  const isTip = /tip_airfoil$/.test(path), kind = path.split('.')[0];
  const titles = { wing: isTip ? 'Perfil de la punta del ala' : 'Perfil del ala', htail: 'Perfil de la cola horizontal', vtail: 'Perfil de la deriva' };
  const chord = isTip ? +design[kind].tip_chord : +design[kind].root_chord;
  openPicker(store, {
    title: (titles[kind] || 'Elegir perfil') + (isFW(design) && kind === 'wing' ? ' (ala volante)' : ''), fw: isFW(design) && kind === 'wing',
    current: getPath(design, path) || (isTip ? design.wing.airfoil : null), allowNull: isTip, chord, extra: foam.pickerExtra(path),
    onPick: (id) => {
      setPath(design, path, id);
      commit(); renderStep(); scheduleUpdate();
      status(id ? `Perfil: ${store.prettyName(id, store.get(id).name)}` : 'Punta: igual que la raíz');
    },
  });
}
// al llegar la forma de un perfil se redibuja todo
const afWarned = new Set();
store.on((id) => {
  scheduleUpdate();
  const used = [...wingKinds(design).slice(1).map((k) => design[k].airfoil), design.wing.airfoil, design.wing.tip_airfoil, design.htail.airfoil, design.vtail.airfoil];
  if (id !== '*list' && used.includes(id) && !afWarned.has(id)) {
    const e = store.get(id);
    if (e.status === 'error') { afWarned.add(id); toast(`No se pudo cargar el perfil «${id}»: ${e.error}. Elige otro o revisa la conexión; mientras, se dibuja uno parecido.`, 'err', 10000); }
  }
  $$('.afbtn[data-af]').forEach((b) => {
    const f = steps().flatMap((s) => (s.secs || []).flatMap((x) => x.fields)).find((x) => x.k === 'af' && x.p === b.dataset.af);
    if (f) b.closest('.fld').outerHTML = afButton(f);
  });
  if (isFW(design) && step === 0 && used.includes(id) && $('.aeroline')) renderStep();   // Cm0 del perfil recién llegado
});

/* Costilla resaltada desde el editor 2D. Enganche para el visor: evento «plane:rib-hover» en window con
   detail = {kind, y (mm; null = ninguna), rings: [[x,y,z]…] (contorno 3D, y su espejo)}. Si el visor lo atiende llama a
   e.preventDefault(); si no, se dibuja aquí con el plano de corte de la vista. */
function ribHover(kind, y) {
  const rings = y == null ? [] : ribRings(design, kind, y, store.res);
  const ev = new CustomEvent('plane:rib-hover', { detail: { kind, y, rings }, cancelable: true });
  const handled = !dispatchEvent(ev);
  if (handled || cutMode) return;
  view.showCutPlane(y == null ? null : { planes: rings.map((r) => planeFor(r, AXIS[kind])), rings, bad: false });
}

function onPieceHover(e) {
  const row = e.target.closest('.pi[data-pid]');
  const id = row ? row.dataset.pid : null;
  if (id === hiId) return;
  hiId = id; view.highlight(id);
}

// ------------------------------------------------------------------ guardar / abrir / plantillas
function savedAll() { const a = lsGet(LS.saved, {}); return a && typeof a === 'object' && !Array.isArray(a) ? Object.fromEntries(Object.entries(a).filter(([, x]) => x && typeof x === 'object')) : {}; }      // (una entrada estropeada dejaba el taller sin arrancar)
function renderSaved() {
  const all = savedAll(), names = Object.keys(all).sort((a, b) => (all[b].t || 0) - (all[a].t || 0));
  $('#saved-list').innerHTML = names.length ? names.map((n) => `<div class="srow"><button type="button" data-open="${esc(n)}">${esc(n)}<small>${new Date(all[n].t || 0).toLocaleDateString('es-ES')}</small></button><button type="button" class="x" data-del="${esc(n)}" title="Borrar" aria-label="Borrar">${ic('borrar', 's')}</button></div>`).join('')
    : '<div class="muted pad">Nada guardado</div>';
}
// en qué paso va (1 elegir, 2 hacerlo, 3 armarlo): viaja con el avión guardado. En Avanzado no hay pasos 1-2-3: se deduce de la pantalla y nunca se le quita uno que ya tenía
function stageNow(old) {
  const s = window.plane && window.plane.simple && window.plane.simple.state(), n = s && s.simple ? s.stage : Math.max((old && +old.stage) || 1, document.body.classList.contains('fold-on') ? 3 : ['print', 'foam-plans', 'balsa-files'].includes(stepId) ? 2 : 1);
  return Math.min(3, Math.max(1, +n || 1));
}
function saveLocal() {
  commit();
  const all = savedAll(), name = (design.name || 'Mi avión').trim() || 'Mi avión';
  all[name] = { design: clone(design), t: Date.now(), stage: stageNow(all[name]) };
  if (lsSet(LS.saved, all)) { renderSaved(); toast(`«${name}» guardado en este navegador`, 'ok'); }
  else toast('No se pudo guardar en este navegador. Usa «Descargar diseño».', 'err');
}
function downloadJson() {
  commit();
  download(new Blob([JSON.stringify(design, null, 2)], { type: 'application/json' }), `${slug(design.name)}.json`);
  status('Diseño descargado');
}
function openJsonFile(file) {
  const fr = new FileReader();
  fr.onload = () => {
    try {
      const d = JSON.parse(String(fr.result));
      replaceDesign(cleanDesign(d, { file: true }), `Abierto «${file.name}».`);
    } catch (err) { toast(`No se pudo abrir «${file.name}»: ${err.message}`, 'err'); }
  };
  fr.readAsText(file);
}
// ------------------------------------------------------------------ editores arrastrables, galería y partes (v3)
const edApi = { design: () => design, getAf: store.res, set: (p, v) => setField(design, p, v), update: () => scheduleUpdate(), commit: () => commit(), rerender: () => renderStep(), status: (m, k) => status(m, k) };
const planEd = bindPlanform($('#step-body'), edApi), fuseEd = bindFuse($('#step-body'), edApi);
const gallery = initGallery({ view, getDesign: () => design, getAf: store.res, onAirfoil: (fn) => store.on(fn), replace: (d, msg) => { built = null; parts.close(); replaceDesign(d, msg); }, status, setStep: (i) => setStep(i), dirty: () => hist.i > 0 || lsGet(LS.cur, null) != null });
const parts = initParts({ view, compact: () => makeStep(), getDesign: () => design, getAf: store.res, onAirfoil: (fn) => store.on(fn), apply: (d, msg) => applyDesign(d, msg), status, openGallery: () => gallery.open({}), fix: (f) => applyFix(f) });
function closeMenus() { $$('.menu.open').forEach((m) => m.classList.remove('open')); }

/* Ningún aviso tapa un botón. El sitio de salida lo dice el CSS; si ahí hay algo que se pueda tocar, el aviso se corre al primer hueco libre (en el teléfono, de la barra
   hacia abajo; en pantalla grande, de abajo hacia arriba). Si no cabe ni así, se esconden los avisos más viejos. Se repasa mientras haya avisos: el panel cambia debajo. */
function initToasts() {
  const box = $('#toasts'), H = document.documentElement, phone = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)'); let timer = 0;
  const TAP = 'button,a[href],input,select,textarea,summary,[role="button"],[role="tab"]';
  function taps() {                                          // lo que se puede tocar y se ve de verdad (sin contar los propios avisos)
    const W = innerWidth, V = innerHeight, L = []; box.classList.add('probe');
    for (const e of document.querySelectorAll(TAP)) {
      if (box.contains(e)) continue; const b = e.getBoundingClientRect(); if (b.width < 2 || b.height < 2 || b.right <= 0 || b.bottom <= 0 || b.left >= W || b.top >= V) continue;
      const x = clamp((b.left + b.right) / 2, 1, W - 1);
      if ([(b.top + b.bottom) / 2, b.top + 3, b.bottom - 3].some((y) => { const t = y > 0 && y < V && document.elementFromPoint(x, y); return t && (e === t || e.contains(t)); })) L.push([b.left, b.top, b.right, b.bottom, e.classList.contains('primary') ? 20 : 1]);
    }
    box.classList.remove('probe'); return L;
  }
  function put() {
    if (!box.childElementCount) { clearInterval(timer); timer = 0; box.style.translate = ''; return; }
    if (H.classList.contains('sh-on')) { box.style.translate = ''; return; }                    // (Comunidad ya le hace sitio abajo: shared.js)
    for (const t of box.children) t.hidden = false; box.classList.remove('tight');
    const L = taps(), was = box.style.translate, G = 4;
    const hit = (x, y, w, h) => L.reduce((n, q) => n + q[4] * Math.max(0, Math.min(x + w, q[2]) - Math.max(x, q[0]) + G) * Math.max(0, Math.min(y + h, q[3]) - Math.max(y, q[1]) + G) * (x < q[2] + G && x + w > q[0] - G && y < q[3] + G && y + h > q[1] - G ? 1 : 0), 0);
    for (;;) {
      if (was) { const b = box.getBoundingClientRect(); if (b.top >= 0 && b.bottom <= innerHeight && !hit(b.left, b.top, b.width, b.height)) return; }      // donde está no estorba: no se mueve
      box.style.translate = 'none';
      const b = box.getBoundingClientRect(), w = b.width, h = b.height, end = innerHeight - h - 6, bar = $('#bar').getBoundingClientRect(), xs = [b.left, 8, innerWidth - w - 8, (innerWidth - w) / 2].filter((x, i, a) => x >= 0 && a.indexOf(x) === i);
      const from = phone.matches ? Math.max(6, bar.height ? bar.bottom + 6 : 6) : clamp(b.top, 6, Math.max(6, end)), ys = [];
      for (let k = 0; k <= innerHeight; k += 4) { if (phone.matches) { if (from + k <= end) ys.push(from + k); } else { if (from - k >= 6) ys.push(from - k); if (k && from + k <= end) ys.push(from + k); } }
      if (!ys.length) ys.push(clamp(from, 0, Math.max(0, end)));
      let best = null; seek: for (const x of xs) for (const y of ys) { const n = hit(x, y, w, h); if (!best || n < best[0]) best = [n, x, y]; if (!n) break seek; }
      const show = [...box.children].filter((t) => !t.hidden);
      if (best[0] && show.length > 1) { (show.slice(0, -1).find((t) => !t.classList.contains('err')) || show[0]).hidden = true; continue; }
      if (best[0] && !box.classList.contains('tight')) { box.classList.add('tight'); continue; }                // último recurso: letra y márgenes más justos
      box.style.translate = `${Math.round(best[1] - b.left)}px ${Math.round(best[2] - b.top)}px`; return;
    }
  }
  new MutationObserver(() => { if (!timer && box.childElementCount) timer = setInterval(put, 400); put(); }).observe(box, { childList: true });
  addEventListener('resize', put);
}

function initChrome() {
  initToasts();
  $('#tpl-list').innerHTML = TEMPLATES.map((t) => `<button type="button" data-tpl="${t.id}"><span class="ti">${t.icon}</span><span><b>${esc(t.name)}</b><small>${esc(t.desc)}</small></span></button>`).join('');
  document.addEventListener('click', (e) => {
    const mb = e.target.closest('.mbtn');
    if (mb) { const m = mb.parentElement, was = m.classList.contains('open'); closeMenus(); if (!was) m.classList.add('open'); return; }
    if (!e.target.closest('.mpanel')) closeMenus();
  });
  $('#tpl-list').addEventListener('click', (e) => {
    const b = e.target.closest('[data-tpl]');
    if (!b) return;
    closeMenus();
    const t = TEMPLATES.find((x) => x.id === b.dataset.tpl);
    built = null;
    replaceDesign(plantilla(b.dataset.tpl, store.res), `Plantilla «${t.name}» cargada`);
  });
  $('#f-save').onclick = () => { closeMenus(); saveLocal(); };
  $('#f-download').onclick = () => { closeMenus(); downloadJson(); };
  $('#f-upload').onclick = () => { closeMenus(); $('#file-in').click(); };
  $('#b-parts').onclick = () => { if (isFW(design)) gallery.open({ cat: 'todos' }); else if (parts.isOpen()) parts.close(); else parts.open('layout'); };
  $('#file-in').onchange = (e) => { const f = e.target.files[0]; if (f) openJsonFile(f); e.target.value = ''; };
  $('#saved-list').addEventListener('click', (e) => {
    const o = e.target.closest('[data-open]'), d = e.target.closest('[data-del]');
    const all = savedAll();
    if (o && all[o.dataset.open]) { closeMenus(); built = null; const x = all[o.dataset.open].design; replaceDesign(x.build ? x : { ...x, build: { method: 'print3d' } }, `Abierto «${o.dataset.open}».`); }
    else if (d) { delete all[d.dataset.del]; lsSet(LS.saved, all); renderSaved(); e.stopPropagation(); }
  });
  $('#d-name').addEventListener('input', (e) => { design.name = e.target.value; autosave(); document.title = `${design.name || 'Avión'} · RC Plane Workshop`; });
  $('#d-name').addEventListener('change', () => commit());
  $('#b-undo').onclick = undo; $('#b-redo').onclick = redo;
  $('#b-export-top').onclick = () => exportZip();
  $('#steps').addEventListener('click', (e) => { const b = e.target.closest('[data-step]'); if (b) setStep(+b.dataset.step); });
  $('#s-prev').onclick = () => setStep(step - 1);
  $('#s-next').onclick = () => setStep(step + 1);
  $('#s-down').onclick = () => $('#b-export-top').click();
  new MutationObserver(paintDown).observe($('#b-export-top'), { childList: true });
  for (const id of ['#step-body', '#mass-box']) {
    const el = $(id);
    el.addEventListener('input', onPanelInput);
    el.addEventListener('change', onPanelChange);
    el.addEventListener('click', onPanelClick);
  }
  $('#step-body').addEventListener('toggle', (e) => {
    const d = e.target;
    if (d.matches && d.matches('details[data-sec]')) { secOpen[d.dataset.sec] = d.open; lsSet(LS.sec, secOpen); }
  }, true);
  $('#step-body').addEventListener('mouseover', onPieceHover);
  $('#step-body').addEventListener('mouseleave', () => { hiId = null; view.highlight(null); });
  // editor de refuerzos 2D (largueros arrastrables y costillas con clic) — refuerzos.js
  bindReinforce($('#step-body'), {
    design: () => design, getAf: (id) => store.res(id), commit: () => commit(), update: () => scheduleUpdate(), rerender: () => renderStep(),
    ribHover: (kind, y) => ribHover(kind, y), status: (m) => status(m),
  });
  // lista de mandos y selector del tipo de refuerzo (ctrlpanel.js, anexo 3)
  bindControls($('#step-body'), {
    design: () => design, getAf: (id) => store.res(id), commit: () => commit(), update: () => scheduleUpdate(), rerender: () => renderStep(),
    status: (m, k) => status(m, k), viewMode: (m) => window.plane.viewMode && window.plane.viewMode(m),
  });
  // botones del panel de datos de vuelo («Usar esta torsión»)
  $('#stats').addEventListener('click', onPanelClick);
  // los iconos de la vista (los de cómo se ve, en viewmodes.js)
  const marks = (on) => { const b = $('#v-marks'); b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); view.setMarkersVisible(on); fwm.visible(on); };
  const angle = (k) => { for (const q of $$('#vbar [data-view]:not([data-view=fit])')) q.setAttribute('aria-pressed', String(q.dataset.view === k)); };
  $('#view').addEventListener('click', (e) => {
    const b = e.target.closest('#vtop button,#vside button,#vtel button');
    if (!b) return;
    if (b.dataset.view) { view.setView(b.dataset.view); if (b.dataset.view !== 'fit') angle(b.dataset.view); }
    else if (b.id === 'v-marks') { const on = !b.classList.contains('on'); marks(on); lsSet(LS.marks, on); }
    else if (b.id === 'v-explode') setExplode(!exploded);
    else if (b.id === 'v-cut') setCutMode(!cutMode);
    else if (b.id === 'v-how') howTo(b);
  });
  if (lsGet(LS.marks, true) === false) marks(false);
  view.renderer.domElement.addEventListener('pointermove', (e) => { if (e.buttons || e.pointerType === 'touch') angle(''); });      // se giró a mano: ya no es ninguna de las cuatro
  $('#cut-exit').onclick = () => setCutMode(false);
  // ratón sobre la vista 3D
  const cv = view.renderer.domElement;
  let downAt = null;
  cv.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY, e.button]; });
  cv.addEventListener('pointermove', (e) => { if (cutMode && !e.buttons) cutHover(e); });
  cv.addEventListener('pointerleave', () => { if (cutMode) { view.showCutPlane(null); tipAt(null); hoverCut = null; } });
  cv.addEventListener('pointerup', (e) => {
    if (!downAt) return;
    const moved = Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]), btn = downAt[2];
    downAt = null;
    if (moved > 5 || btn !== 0) return;
    if (cutMode) {
      cutHover(e);
      if (hoverCut && hoverCut.ok) { addCut(hoverCut.kind, hoverCut.st); cutHover(e); }
      else if (hoverCut) status(hoverCut.msg, 'err');
      return;
    }
    const h = view.pick(e);
    if (!h) { hiId = null; view.highlight(null); return; }
    hiId = h.id; view.highlight(h.id);
    const list = showingReal && built ? built.resp.pieces : preview.pieces;
    const p = list.find((x) => x.id === h.id);
    if (p) {
      const dims = (p.print_size || p.print_dims || []).map((v) => fmt(v)).join(' × ');
      const fits = p.fits_bed ?? p.fits;
      status(`${p.name}: ${dims} mm · ${fmt(p.mass_g)} g · ${fits ? 'cabe en tu impresora' : 'NO cabe en tu impresora'}`, fits ? '' : 'err');
    }
  });
  // teclado (sólo si no se escribe en un campo)
  addEventListener('keydown', (e) => {
    const tag = e.target.tagName, typing = (tag === 'INPUT' && !/^(range|checkbox|button)$/.test(e.target.type)) || tag === 'TEXTAREA' || tag === 'SELECT';
    const ctrl = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
    if (ctrl && k === 's') { e.preventDefault(); saveLocal(); return; }
    if ($('#af-dlg').open) return;
    if (typing) return;
    if (ctrl && k === 'z') { e.preventDefault(); if (e.shiftKey) redo(); else undo(); return; }
    if (ctrl && k === 'y') { e.preventDefault(); redo(); return; }
    if (ctrl || e.altKey) return;
    if (e.key === 'Escape') { if (cutMode) setCutMode(false); else if (exploded) setExplode(false); closeMenus(); return; }
    if (/^[1-6]$/.test(e.key)) { if (+e.key <= steps().length) setStep(+e.key - 1); return; }
    if (k === 'c') { setCutMode(!cutMode); return; }
    if (k === 'f') { view.setView('fit'); return; }
  });
}

// «Cómo se maneja»: lo que antes iba escrito al pie
function howTo(by) {
  const touch = matchMedia('(pointer: coarse)').matches, R = touch
    ? [['girar', 'Girar', 'un dedo en el fondo'], ['acercar', 'Acercar o alejar', 'dos dedos'], ['mover', 'Mover una pieza', 'arrástrala'], ['mantener', 'Menú de una pieza', 'mantenla pulsada'], ['ayuda', 'Qué hace un botón', 'mantenlo pulsado']]
    : [['girar', 'Girar', 'arrastra el fondo'], ['acercar', 'Acercar o alejar', 'rueda'], ['mover', 'Mover la vista', 'arrastra con el botón derecho'], ['separar', 'Mover una pieza', 'arrástrala'], ['menu', 'Menú de una pieza', 'botón derecho'], ['encuadrar', 'Ver el avión entero', 'F'], ['cortar', 'Corte manual', 'C'], ['pasos', 'Ir a un paso', '1 a 6'], ['deshacer', 'Deshacer', 'Ctrl+Z']];
  beside(hoja({ id: 'h-how', t: 'Controles', by, w: 370, modal: false, html: `<ul class="howl">${R.map(([i, a, b]) => `<li>${ic(i)}<b>${a}</b><span>${b}</span></li>`).join('')}</ul>` }), by);
}
// ------------------------------------------------------------------ objeto de pruebas
window.plane = {
  design: () => clone(design),
  live: () => design,
  set(path, value) {
    if (path === 'wing.span' && !resizeWing(design, +value)) return design.wing.span;
    setField(design, path, value);
    scheduleUpdate(); commit(); renderAll();
    return clone(fieldValue(design, { p: path }));
  },
  load(d) { replaceDesign(d, 'Diseño cargado.'); return clone(design); },
  template(id) { built = null; replaceDesign(fromTemplate(id), 'Plantilla cargada.'); return clone(design); },
  stats() {
    const s = calcStats(design), real = isCurrentBuild();
    const list = real ? built.resp.pieces : preview.pieces;
    return { ...s, print_g: list.reduce((a, p) => a + (+p.mass_g || 0), 0), print_g_source: real ? 'piezas' : 'estimado', pieces: list.length, not_fitting: list.filter((p) => !(p.fits_bed ?? p.fits)).length };
  },
  hinges: () => hingeBuy(design, (d, k) => ctrlList(d, k, store.res)),      // varillas y láminas de las bisagras, para «Qué comprar»
  addCut: (kind, pos) => addCut(kind, pos, true),
  autoCuts() { doAutoCuts(); return clone(design.cuts); },
  build: () => build(),
  ready: () => previewOk && !upd && store.pending() === 0 && !building,
  pieces() {
    if (isCurrentBuild()) return built.resp.pieces.map((p) => ({ id: p.id, name: p.name, group: p.group, print_size: p.print_size, fits_bed: p.fits_bed, mass_g: p.mass_g, warn: p.warn || [], source: 'servidor' }));
    return preview.pieces.map((p) => ({ id: p.id, name: p.name, group: p.group, print_size: p.print_dims.map((v) => Math.round(v * 10) / 10), fits_bed: p.fits, diag: p.diag, flat: p.flat, mass_g: Math.round(p.mass_g * 10) / 10, source: 'vista previa' }));
  },
  sectionPoint: (kind, t, xa, side = 'upper', mirror = false) => secPoint(design, kind, t, xa, side, store.res, mirror === true || mirror === 'left' || mirror === -1),
  step: (i) => { if (i != null) setStep(i); return step; },
  stepId: (id) => { if (id != null) goStep(id); return sid(); },
  gallery, parts, planform: planEd, fuse: fuseEd, warnings: () => checks(design, store.res, preview.pieces),
  balance: () => { const B = balanceNow(); return B ? (({ parts: _p, st: _s, fwb: _f, ...r }) => ({ ...r, say: decir(B) }))(B) : null; },
  effective: () => clone(effective(design)),
  cutMode: (on) => { if (on != null) setCutMode(on); return cutMode; },
  explode: (on) => { if (on != null) setExplode(on); return exploded; },
  real: (on) => { if (on != null) setReal(on); return showingReal; },
  view: (name) => { fitNext = false; view.setView(name || 'iso'); },
  airfoil: (id) => { const e = store.get(id); return { id: e.id, name: e.name, status: e.status, ...e.st, ...(e.approx ? {} : { aero: store.aero(id) }) }; },
  undo, redo,
  _view: view,
  // ala volante y refuerzos (fwpanels.js, tailless.js, refuerzos.js)
  convert: () => { setStep(0); if (window.plane.rail) window.plane.rail.step(); fwAct(isFW(design) ? 'type-classic' : 'type-fw', null, FW_API); },      // pregunta antes, en el primer paso (menú del avión)
  type: (t) => { if (t != null) { typePending = null; design.type = t === 'flying_wing' ? 'flying_wing' : 'classic'; retypeControls(design); commit(); renderAll(); scheduleUpdate(); } return design.type; },
  fwStats: () => (isFW(design) ? fwStats(design, { aeroOf: (id) => store.aero(id), getAf: (id) => store.res(id) }) : null),
  ribStations: (kind = 'wing') => ribStations(design, kind),
  sparTubes: (kind = 'wing') => sparTubes(design, store.res, kind),
  ribHover: (kind, y) => ribHover(kind, y),
  /* mandos y refuerzos (ctrlpanel.js / controls.js), todo con deshacer: ctrl.list(), ctrl.add(type, start, end), ctrl.remove(id),
     ctrl.type(id, type), ctrl.props(id, {start, end, hinge, gap, chord_mm, servo:{on,size,at}}), ctrl.structure(surface, mode),
     ctrl.sparKind(surface, i, kind), ctrl.issues(), ctrl.free(), ctrl.at(u) */
  ctrl: ctrlApi({ design: () => design, commit: () => commit(), update: () => scheduleUpdate(), rerender: () => renderStep(), status: (m, k) => status(m, k) }),
};

Object.assign(window.plane, foam.api);              // method(name), foamPlans(), plansView(opts)
Object.assign(window.plane, balsa.api);             // balsa.* y plansView(opts), que en balsa enseña sus planchas

// ------------------------------------------------------------------ arranque
initChrome();
renderAll();
updateAll();
view.setView('iso', true);
updateLegend();
status('Listo');
// vista detallada (viewmodes.js / inspect.js): barra «Vista», leyenda, separar 0–100 %, clic = info de la pieza
Object.assign(window.plane, initViewer(view, {
  getDesign: () => design, getPreview: () => preview, getBuilt: () => (isCurrentBuild() ? built.resp : null), getAf: store.res,
  build: () => build().catch(() => {}), setReal: (on) => setReal(on), onExplode: (on) => setExplode(on),
  look: (v) => (v ? setLook(v) : lookNow()), plates: () => foam.api.method() !== 'print3d', howTo: (by) => howTo(by),
}));
view.onExplode = (on) => setExplode(on);
// clic derecho (ctxmenu.js / props.js): menú Agregar / Cambiar / Ver y tarjeta de propiedades del elemento
Object.assign(window.plane, initCtxMenu(view, {
  design: () => design, getAf: store.res, preview: () => preview, built: () => (isCurrentBuild() ? built.resp : null),
  commit: () => commit(), update: () => scheduleUpdate(), render: () => renderAll(), undo: () => undo(), addCut: (k, p) => addCut(k, p),
  openAf: (p) => openAf(p), afName: (id) => store.prettyName(id, store.get(id).name), viewer: () => window.plane,
}));
// asistente «✨ ¿Qué avión quieres hacer?», grupos AUTO/MANUAL y panel «🧮 Cálculos» (assistant.js) + paneles libres (panels.js)
Object.assign(window.plane, initAssist({
  getDesign: () => design, replace: (d, msg) => { built = null; replaceDesign(d, msg); }, getAf: store.res, hooks: preHooks,
  commit: () => commit(), update: () => scheduleUpdate(), renderAll: () => renderAll(), renderStep: () => renderStep(), setStep: (i) => setStep(i),
  status: (m, k) => status(m, k), toast: (m, k, ms) => toast(m, k, ms), gallery, balance: () => balanceNow(),
}), initPanels({ refit: () => view.setView('fit') }));
renderTitle();
// servos, varillas y palancas: Colocar · Conectar · Probar (radiolab.js)
window.plane.radio = initRadio({
  view, d: () => design, getAf: store.res, body: (d) => withLegacy(d), commit: () => commit(), update: () => scheduleUpdate(), plane: () => window.plane,
  setExplode: (on) => setExplode(on), setCut: (on) => { if (cutMode && !on) setCutMode(false); }, isReal: () => showingReal, hasReal: () => isCurrentBuild(), setReal: (on) => setReal(on),
  balance: () => newWeights(),      // llegaron los pesos de los servos
  battX: () => { const B = balanceNow(); return B && !B.wait ? B.xBest : null; },
  maderas: () => { const s = balsa.api.balsa.state(); return s.ready ? s.servos : null; },      // balsa: los servos de su plano; null mientras se hace
});

const diagram = document.createElement('dialog');
diagram.id = 'diagram';
document.body.append(diagram);
diagram.onclick = () => diagram.close();
$('#step-body').addEventListener('click', e => {
  const svg = e.target.closest('.fsvg,.jsvg');
  if (!svg) return;
  diagram.replaceChildren(svg.cloneNode(true));
  diagram.showModal();
}, true);
assembly(view, store.res);

window.plane.equipo = initEquipo({ view, d: () => design, body: (d) => withLegacy(d), getAf: store.res, kind: () => foam.api.method(), balance: () => balanceNow(), commit: () => commit(), changed: () => newWeights(),
  // arregla el diseño de ahora y también su apunte en el historial: si no, «deshacer» volvía siempre al mismo
  ajusta: (f) => { const a = JSON.stringify(design); f(design); const b = JSON.stringify(design); if (a !== b) { if (hist.list[hist.i] === a) hist.list[hist.i] = b; autosave(); } } });
refreshBalance=balanceLab({read:()=>design,pieces:()=>preview.pieces,commit:()=>{window.plane.equipo.firma();commit();},view,markers:updateMarkers,balance:balanceNow,cabe:()=>window.plane.equipo.cabe()});
window.plane.rail = initRail({ view, d: () => design, isFW: () => isFW(design), parts, gallery, goStep: (i) => setStep(i), method: () => foam.api.method(), setMethod: (m) => { const b = $(`#fab-sel [data-fab="${m}"]`); if (b) b.click(); } });
