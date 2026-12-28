// Taller de aviones RC — paneles del ala volante: selector de tipo, pasos (Ala · Elevones y derivas · Cápsula y motor),
// campos «virtuales» (flecha en grados, cuerda constante de los elevones), torsión automática de Panknin y el panel de estabilidad.
// Contrato: plane_spec_flyingwing.md §1, §3, §5, §8 y §9. plane.js lo usa; aquí no se toca la vista 3D.
import { getPath, setPath, clamp, fromTemplate, TEMPLATES } from './geom.js?v=3';
import { isFW, planform, suggestTwist, fwStats, smLevel, smOf, wingChord, podZb, kinkOf } from './tailless.js?v=2';
import { syncLegacy, retypeControls, hasWall, hasRibs, straightRibs } from './controls.js?v=1';   // anexo 3: mandos como lista
import { fmtCm, zAt } from './airfoil.js?v=2';
import { esc, fmt } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { datum } from './flight.js?v=1';
import { decir } from './equilibrio.js?v=1';
import { xcEnServos } from './mandos.js?v=1';
import { podForm, podAct, setPodCut, podShapeHtml, podUi } from './pod.js?v=1';

podUi({ esc, fmt, ic, tip });
const D2R = Math.PI / 180;
const F = (p, l, u, min, max, step, h, extra = {}) => ({ k: 'num', p, l, u, min, max, step, h, ...extra });
const r1 = (v) => Math.round(v * 10) / 10;
const sgnA = (v) => (v > 0.05 ? '+' : v < -0.05 ? '−' : '') + fmt(Math.abs(v), 1);

// ------------------------------------------------------------------ campos virtuales y reglas al cambiar un valor
export const VIRTUAL = {
  // flecha del borde de ataque en grados (se guarda en mm: sweep = b2·tan φ)
  'wing._sweep_deg': { get: (d) => r1(Math.atan((+d.wing.sweep || 0) / (+d.wing.span / 2)) / D2R), set: (d, v) => { d.wing.sweep = r1(+d.wing.span / 2 * Math.tan(clamp(v, -10, 60) * D2R)); } },
  // elevón de cuerda constante (chord_mm) o fracción de cuerda (hinge)
  // la cápsula se coloca respecto del borde de ataque central (se guarda pod.x en X absoluta)
  'pod._ahead': { get: (d) => r1(+d.wing.x - +d.pod.x), set: (d, v) => { const x = r1(+d.wing.x - v), m = x - +d.pod.x; d.pod.x = x; if (d.cuts && Array.isArray(d.cuts.pod)) d.cuts.pod = d.cuts.pod.map((c) => r1(+c + m)); } },      // (sus cortes van con ella)
  'wing.elevons._const': {
    get: (d) => d.wing.elevons.chord_mm != null && +d.wing.elevons.chord_mm > 0,
    set: (d, v) => { const w = d.wing; w.elevons.chord_mm = v ? Math.round(0.21 * (+w.root_chord + +w.tip_chord) / 2) : null; },
  },
};
/* Pone un valor del diseño respetando las reglas del ala volante. Devuelve true si cambió algo.
   - flecha en grados (virtual); al cambiar la envergadura se mantiene el ángulo de la flecha;
   - mover la torsión a mano apaga la torsión automática. */
export function setField(d, path, v) {
  if (VIRTUAL[path]) { VIRTUAL[path].set(d, v); return true; }
  if (path.startsWith('cuts.pod.@')) { setPodCut(d, +path.slice(10), v); return true; }      // corte de la cápsula, en mm desde su morro (pod.js)
  if (isFW(d) && path === 'wing.span') {
    const ang = Math.atan((+d.wing.sweep || 0) / (+d.wing.span / 2));
    d.wing.span = v; d.wing.sweep = r1(v / 2 * Math.tan(ang));
    return true;
  }
  if (isFW(d) && path === 'wing.twist') d.wing.twist_auto = false;
  setPath(d, path, v);
  syncLegacy(d, path);                   // wing.ailerons.* / wing.elevons.* (código viejo) mueven su mando de wing.controls
  if (path.endsWith('.servo.xc')) xcEnServos(d, path.slice(0, -9));
  return true;
}
export const fieldValue = (d, f) => (f.get ? f.get(d) : VIRTUAL[f.p] ? VIRTUAL[f.p].get(d) : getPath(d, f.p));

// torsión automática (anexo §1.1 twist_auto): devuelve true si cambió la torsión
export function applyAuto(d, aeroOf) {
  if (!isFW(d) || !d.wing.twist_auto) return false;
  const s = suggestTwist(d, aeroOf);
  if (s.twist == null || Math.abs(s.twist - +d.wing.twist) < 1e-9) return false;
  d.wing.twist = s.twist;
  return true;
}

// actualiza en el panel el número y el deslizador de un campo (sin redibujar el paso)
export function refreshField(root, d, path, k = 1) {
  const fld = root && root.querySelector(`.fld[data-p="${path}"]`);
  if (!fld) return;
  const v = VIRTUAL[path] ? VIRTUAL[path].get(d) : getPath(d, path), num = fld.querySelector('.num'), rng = fld.querySelector('.rng');
  if (num && document.activeElement !== num) num.value = String(Math.round(v * k * 1000) / 1000);
  if (rng) { rng.value = String(v * k); const a = +rng.min, b = +rng.max; rng.style.setProperty('--pct', `${(clamp((v * k - a) / (b - a), 0, 1) * 100).toFixed(1)}%`); }
}

// ------------------------------------------------------------------ selector de tipo (principio del paso 1)
export function typeSelectorHtml(d, pending) {
  let ask = '';
  if (pending) {
    const toFw = pending === 'flying_wing', tpl = toFw ? 'fw09' : 'trainer', t = TEMPLATES.find((x) => x.id === tpl);
    ask = `<div class="typeask" role="group" aria-label="${toFw ? 'Convertir en ala volante' : 'Convertir en un avión con cola'}"><b>${toFw ? 'Convertir en ala volante' : 'Convertir en un avión con cola'}</b>
      <p>${toFw ? 'Pide otras medidas: flecha, perfil «reflex» y elevones. La plantilla las trae.' : 'Lleva cuerpo y cola. La plantilla los trae.'}</p>
      <button type="button" class="u-b u-l u-w" data-act="type-load" data-tpl="${tpl}">Cargar «${esc(t ? t.name : tpl)}»</button>
      <button type="button" class="u-b u-l u-w" data-act="type-only" data-type="${pending}">Conservar mi ala</button><button type="button" class="u-b u-t" data-act="type-cancel">Cancelar</button></div>`;
  }
  return ask;                                                              // (el avión elegido y «Convertir», en el menú del avión: bar.js)
}

/* acciones propias (botones con data-act). api = {d(), commit(), renderAll(), renderStep(), update(), loadTemplate(id, msg), status(msg), setPending(v), aeroOf(id)}
   Devuelve true si la acción era suya. */
export function fwAct(act, t, api) {
  const d = api.d();
  switch (act) {
    case 'type-fw': if (!isFW(d)) api.setPending('flying_wing'); else api.setPending(null); api.renderStep(); return true;
    case 'type-classic': if (isFW(d)) api.setPending('classic'); else api.setPending(null); api.renderStep(); return true;
    case 'type-cancel': api.setPending(null); api.renderStep(); return true;
    case 'type-load': api.setPending(null); api.loadTemplate(t.dataset.tpl); return true;
    case 'type-only': {
      api.setPending(null);
      d.type = t.dataset.type === 'flying_wing' ? 'flying_wing' : 'classic';
      if (d.type === 'classic' && d.wing.kink) d.wing.kink.on = false;   // el quiebro sólo existe en el ala volante
      if (d.type === 'classic' && !d.htail.on && !d.vtail.on && !d.fuselage.on) {    // venía de una plantilla de ala volante: poner cola y fuselaje
        d.htail.on = d.vtail.on = d.fuselage.on = true; d.wing.ailerons.on = true;
      }
      if (d.type === 'flying_wing') { d.wing.elevons.on = true; if (d.wing.twist_auto == null) d.wing.twist_auto = true; }
      retypeControls(d);                 // alerones ↔ elevones en la lista de mandos
      api.commit(); api.renderAll(); api.update();
      api.status(d.type === 'flying_wing' ? 'Convertido en ala volante' : 'Convertido en avión con cola');
      return true;
    }
    case 'use-twist': {
      const s = suggestTwist(d, api.aeroOf);
      if (s.twist == null) return true;
      d.wing.twist = s.twist;
      api.commit(); api.renderStep(); api.update(); api.status(`Torsión: ${sgnA(s.twist)}°`);
      return true;
    }
    case 'pod-shape': case 'pod-cut-add': case 'pod-cut-del': if (podAct(act, t, d)) { api.commit(); api.renderStep(); api.update(); } return true;      // cápsula (pod.js)
    default: return false;
  }
}

/* dónde va la batería. El plomo lo dice la tarjeta de equilibrio: aquí sale si está apagada (equipo3d.js, como en flight.js) */
const batHtml = (b) => `<div>${esc(b.bateria || (b.plomo ? '' : b.texto))}</div>${b.plomo ? `<div data-sin-tarjeta${document.querySelector('#view.eq-on') ? ' hidden' : ''}>${esc(b.plomo)}</div>` : ''}`;
// ------------------------------------------------------------------ pasos del ala volante
export function fwSteps(C, common) {
  const d = () => C.d();
  const elOn = (x) => x.wing.elevons.on, constEl = (x) => elOn(x) && VIRTUAL['wing.elevons._const'].get(x);
  const finOn = (x) => x.winglets.on, podOn = (x) => x.pod.on, shaped = (x) => x.pod.on && !!podForm(x.pod), push = (x) => x.motor.mount === 'pusher', shell = (x) => x.wing.structure.mode === 'shell';
  const kinkOn = (x) => x.wing.kink.on, jOn = (x) => x.wing.joiner.on;
  const aeroLine = () => {
    const x = d(), ids = [x.wing.airfoil, ...(x.wing.tip_airfoil && x.wing.tip_airfoil !== x.wing.airfoil ? [x.wing.tip_airfoil] : [])];
    return `<div class="aeroline">${ids.map((id, i) => {
      const A = C.aero(id);
      return `<div class="fwl ${A.label.lvl}"><b class="u-lab"${tip('Cm0 es el «momento» del perfil: un ala volante necesita uno cercano a 0 o positivo (perfil reflex). En la lista de perfiles hay un grupo «Para alas volantes».')}>${ids.length > 1 ? (i ? 'Punta' : 'Raíz') + ': ' : ''}Cm0 ${fmtCm(A.cm)}</b> <small>(${A.cm0_pub != null ? 'dato del autor' : 'estimado'})</small> · ${esc(A.label.txt)}</div>`;
    }).join('')}</div>`;
  };
  const twistLine = () => {
    const x = d(), s = suggestTwist(x, C.aero);
    if (s.twist == null) return `<div class="twl"><b class="u-lab"${tip('Con menos de 5° de flecha la fórmula de Panknin no sirve.')}>Torsión recomendada: ≈ 0°</b><div class="help">Con un perfil muy reflex, como el E184.</div></div>`;
    const diff = +x.wing.twist - s.twist, same = Math.abs(diff) < 0.05;
    return `<div class="twl"><div><b class="u-lab"${tip('Fórmula de Panknin con tu perfil, flecha, alargamiento y margen.')}>Torsión recomendada: ${sgnA(s.twist)}°</b>${s.clamped ? ' <small class="wy">(recortada: la fórmula pedía ' + sgnA(s.alpha_geo) + '°)</small>' : ''}</div>
      ${diff > 2 ? '<div class="help">Tienes poca: pedirá elevones arriba.</div>' : diff < -2 ? '<div class="help">Tienes demasiada: pedirá elevones abajo y frena más.</div>' : ''}
      ${same ? '' : `<button type="button" class="u-b u-l" data-act="use-twist">Usar esta torsión</button>`}</div>`;
  };
  const joinerLine = () => {
    const st = C.stats();
    if (!st || !st.joiner) return '';
    const j = st.joiner;
    return `<div class="help ${j.too_long ? 'wr' : ''}">Máximo <b>${fmt(j.len_max)} mm</b></div>`;
  };
  const balanceLine = () => {
    const st = C.stats();
    if (!st) return '';
    if (!(+d().mass.battery_g > 0)) return '';
    const B = C.balance(), say = decir(B); if (!say) return '';
    return `<div class="bal ${say.lvl === 'ok' ? 'ok' : 'warn'}"><div class="balhead">${ic('bateria', 's')}<span class="u-lab"${tip(say.text)}>Posición de la batería</span></div>${batHtml(say.breve)}</div>`;
  };
  const wingStep = {
    id: 'wing', t: 'Ala', intro: 'Un ala volante es sólo ala: sin cola ni cuerpo. La flecha y la torsión la hacen estable, y los elevones la controlan.',
    secs: [
      { id: 'fw-af', t: 'Perfil', open: true, sum: (x) => C.afName(x.wing.airfoil), fields: [
        { k: 'af', p: 'wing.airfoil', l: 'Perfil', fw: true },
        { k: 'af', p: 'wing.tip_airfoil', l: 'Perfil en la punta', tip: true, fw: true, h: 'Opcional: otro perfil en la punta (se mezcla poco a poco).' },
        { k: 'html', html: aeroLine },
      ] },
      { id: 'fw-size', t: 'Tamaño', open: true, sum: (x) => `${fmt(x.wing.span)} mm`, fields: [
        F('wing.span', 'Envergadura', 'mm', 400, 2000, 10, 'De punta a punta. 0,9–1,2 m es buen tamaño para empezar.', { lo: 150, hi: 5000 }),
        F('wing.root_chord', 'Cuerda en el centro', 'mm', 80, 400, 1, 'Ancho del ala en el centro, de delante hacia atrás.', { lo: 20, hi: 900 }),
        F('wing.tip_chord', 'Cuerda en la punta', 'mm', 40, 300, 1, 'Ancho en la punta: más o menos la mitad que en el centro.', { lo: 10, hi: 900 }),
        F('wing._sweep_deg', 'Flecha', '°', 0, 40, 0.5, 'Ángulo del borde de ataque hacia atrás. 15–25° es lo más fácil; da estabilidad sin cola.', { lo: -10, hi: 60 }),
      ] },
      { id: 'fw-kink', t: 'Quiebro', sum: (x) => (kinkOn(x) ? 'sí' : 'no'), fields: [
        { k: 'chk', p: 'wing.kink.on', l: 'Quiebro', h: 'El tramo central tiene otra forma: más ancho para la batería, por ejemplo. Ahí se corta el ala.' },
        F('wing.kink.y', 'Posición', 'mm', 30, 400, 1, 'Distancia desde el centro hasta el quiebro.', { when: kinkOn, lo: 5, hi: 2000 }),
        F('wing.kink.chord', 'Cuerda en el quiebro', 'mm', 60, 400, 1, 'Ancho del ala justo en el quiebro.', { when: kinkOn, lo: 10, hi: 900 }),
        F('wing.kink.sweep', 'Retraso en el quiebro', 'mm', 0, 300, 1, 'Cuánto se retrasa el borde de ataque en el quiebro.', { when: kinkOn, lo: -300, hi: 1500 }),
      ] },
      { id: 'fw-ang', t: 'Ángulos', sum: (x) => `${sgnA(+x.wing.twist)}° · ${fmt(x.wing.dihedral, 1)}°`, fields: [
        { k: 'chk', p: 'wing.twist_auto', l: 'Torsión automática', h: 'La de la fórmula de Panknin. Si mueves la torsión a mano, se apaga.' },
        F('wing.twist', 'Torsión (washout)', '°', -8, 3, 0.1, 'Negativo: la punta va con menos ángulo. En un ala volante es lo que hace de «cola».', { lo: -10, hi: 10 }),
        { k: 'html', html: twistLine },
        F('wing.dihedral', 'Diedro', '°', -3, 8, 0.5, 'Con flecha casi no hace falta: 0–2°.', { lo: -15, hi: 20 }),
      ] },
      { id: 'w-str', t: 'Costillas y piel', sum: (x) => C.strName(x, 'wing'), fields: [
        { k: 'struct', kind: 'wing', h: 'En un ala volante el peso de las puntas importa mucho: mejor ligera.' },                                  // Macizo / Piel + costillas / Esqueleto / Geodésico (anexo 3)
        F('wing.structure.wall', 'Grosor de la piel', 'mm', 0.4, 3, 0.1, '0,8–1,2 mm es lo normal. Las piezas del centro mejor con ≥ 1,2 mm.', { when: (x) => hasWall(x, 'wing') }),
        F('wing.structure.rib_spacing', 'Separación de costillas', 'mm', 20, 150, 5, 'Para las costillas automáticas (en geodésico, distancia entre las diagonales).', { when: (x) => hasRibs(x, 'wing') }),
        F('wing.structure.rib_t', 'Grosor de costilla', 'mm', 0.4, 3, 0.1, 'Grosor de cada costilla interior.', { when: (x) => hasRibs(x, 'wing') }),
        { k: 'ribs2d', kind: 'wing', when: (x) => straightRibs(x, 'wing') },
      ] },
      { id: 'w-spar', t: 'Largueros', sum: (x) => C.sparSum(x, 'wing'), fields: [
        { k: 'spars2d', kind: 'wing' },
        { k: 'chk', p: 'wing.joiner.on', l: 'Unión central', h: 'Con flecha los largueros forman una V y no cruzan el centro: un tubo recto une las dos mitades. Pégalo con epoxi.' },
        F('wing.joiner.pos', 'Posición', '% cuerda', 15, 65, 1, 'Detrás de los largueros, donde el perfil aún es grueso.', { pct: true, when: jOn }),
        { k: 'sel', p: 'wing.joiner.d', l: 'Diámetro', opts: [[3, '3 mm'], [4, '4 mm'], [5, '5 mm'], [6, '6 mm'], [8, '8 mm'], [10, '10 mm']], when: jOn },
        F('wing.joiner.len', 'Largo total', 'mm', 40, 400, 5, 'Centrado en el medio del ala.', { when: jOn, lo: 10, hi: 1500 }),
        { k: 'html', html: joinerLine, when: jOn },
      ] },
    ],
  };
  const ctrlStep = {
    id: 'fwctrl', t: 'Mandos', long: 'Elevones y derivas', intro: 'Los elevones hacen de alerones y de elevador a la vez (en la emisora, mezcla ELEVON o DELTA). Las derivas de las puntas mantienen el morro recto.',
    secs: [
      { id: 'fw-elev', t: 'Elevones', open: true, sum: (x) => C.ctrlSum(x), fields: [
        { k: 'ctrls' },                                                 // lista de mandos (ctrlpanel.js, anexo 3)
      ] },
      { id: 'fw-fins', t: 'Derivas de punta', open: true, sum: (x) => (finOn(x) ? `${fmt(x.winglets.height)} mm` : 'no'), fields: [
        { k: 'chk', p: 'winglets.on', l: 'Derivas de punta', h: 'Planas por dentro: se imprimen tumbadas sin soportes y se pegan a la punta con 2 pasadores.' },
        F('winglets.height', 'Altura', 'mm', 30, 200, 1, '8–12 % de la envergadura.', { when: finOn, lo: 10, hi: 500 }),
        F('winglets.root_chord', 'Cuerda abajo', 'mm', 30, 250, 1, 'Más o menos como la cuerda de la punta del ala.', { when: finOn, lo: 10, hi: 600 }),
        F('winglets.tip_chord', 'Cuerda arriba', 'mm', 15, 200, 1, 'La mitad de la de abajo queda bien.', { when: finOn, lo: 5, hi: 600 }),
        F('winglets.sweep', 'Inclinación hacia atrás', 'mm', 0, 150, 1, 'Retraso del borde de ataque arriba: 30–45° de flecha.', { when: finOn, lo: -100, hi: 500 }),
        F('winglets.cant', 'Inclinación hacia fuera', '°', 0, 20, 1, '0 = vertical. Hasta 15° queda bien.', { when: finOn, lo: -30, hi: 45 }),
      ] },
    ],
  };
  const podStep = {
    id: 'fwpod', t: 'Cápsula', long: 'Cápsula y motor', intro: 'La cápsula del centro guarda la batería y la electrónica. El motor va detrás, empujando (la hélice queda protegida al aterrizar).',
    secs: [
      { id: 'fw-pod', t: 'Cápsula', open: true, sum: (x) => (podOn(x) ? `${fmt(x.pod.length)} mm` : 'no'), fields: [
        { k: 'chk', p: 'pod.on', l: 'Cápsula', h: 'La tapa de la batería. Se sujeta con cinta o imanes.' },
        { k: 'html', when: podOn, html: () => podShapeHtml(d()) },
        F('pod._ahead', 'Sobresale por delante', 'mm', -60, 200, 1, 'Cuánto asoma la cápsula por delante del borde de ataque central (negativo = empieza detrás).', { when: podOn, lo: -1000, hi: 2000 }),
        F('pod.length', 'Largo', 'mm', 60, 400, 1, 'Que quepa la batería con holgura (y el receptor).', { when: podOn, lo: 20, hi: 2000 }),
        F('pod.width', 'Ancho', 'mm', 20, 150, 1, 'Ancho de la batería + 10 mm.', { when: podOn, lo: 10, hi: 500 }),
        F('pod.height', 'Alto', 'mm', 10, 100, 1, 'Cuánto sobresale por arriba.', { when: podOn, lo: 5, hi: 300 }),
        F('pod.round', 'Redondez', '%', 0, 100, 5, '0 % = caja, 100 % = muy redonda.', { pct: true, when: podOn }),
        F('pod.nose', 'Largo del morro', '% del largo', 15, 50, 1, 'Hasta dónde llega el morro antes de tener todo el ancho.', { pct: true, when: shaped }),
        F('pod.tail', 'Largo de la cola', '% del largo', 20, 65, 1, 'Desde dónde empieza a estrecharse por detrás.', { pct: true, when: shaped }),
        F('pod.nose_k', 'Punta del morro', '% del ancho', 6, 90, 1, 'Más pequeña = más afilada. Nunca baja de 8 mm.', { pct: true, when: shaped }),
        F('pod.tail_k', 'Punta de la cola', '% del ancho', 6, 90, 1, 'Más pequeña = más afilada. Nunca baja de 8 mm.', { pct: true, when: shaped }),
      ] },
      { id: 'fw-motor', t: 'Motor', sum: (x) => (push(x) ? 'detrás' : 'sin motor'), fields: [
        { k: 'seg', p: 'motor.mount', l: 'Motor', opts: [['pusher', 'Detrás'], ['none', 'Sin motor']], h: 'Empujador: la hélice gira en un hueco detrás del ala.' },
        F('motor.prop_d', 'Hélice', 'mm', 76, 254, 1, '5" = 127 mm. El hueco del ala se hace un poco más ancho.', { when: push, lo: 30, hi: 500 }),
        F('motor.x_frac', 'Bancada en', '% cuerda', 50, 95, 1, 'Dónde está la placa del motor, en % de la cuerda central.', { pct: true, when: push }),
        F('motor.len', 'Motor hasta la hélice', 'mm', 15, 80, 1, 'Distancia de la placa al plano de la hélice.', { when: push, lo: 5, hi: 200 }),
        { k: 'sel', p: 'motor.pattern', l: 'Agujeros de la bancada', opts: [['16x19', '16 × 19 mm (motores 22xx / 23xx)'], ['19x25', '19 × 25 mm (motores 28xx)']], when: push },
      ] },
      { id: 'fw-eq', t: 'Pesos', open: true, fields: [
        F('mass.battery_g', 'Batería', 'g', 0, 600, 5, 'Peso de tu batería.', { lo: 0, hi: 5000 }),
        F('mass.battery_len', 'Largo de la batería', 'mm', 20, 200, 1, '', { lo: 5, hi: 600 }),
        F('mass.motor_g', 'Motor', 'g', 0, 200, 1, '', { when: push, lo: 0, hi: 2000 }),
        F('mass.servo_g', 'Cada servo', 'g', 3, 40, 1, 'Van 2 servos, cerca del principio de cada elevón.', { lo: 0, hi: 200 }),
        F('mass.rx_esc_g', 'Receptor + variador', 'g', 0, 120, 1, '', { lo: 0, hi: 1000 }),
        { k: 'html', html: balanceLine },
      ] },
      { id: 'm-paint', t: 'Colores', fields: [{ k: 'html', html: () => C.paint() }] },
    ],
  };
  return [wingStep, ctrlStep, podStep, ...common];
}

// ------------------------------------------------------------------ panel derecho: datos de vuelo del ala volante
const card = datum;                                                          // las mismas filas que un avión con cola (flight.js)
export function fwMassHtml(d, numField) {
  return numField({ p: 'mass.target_g', l: 'Peso objetivo', u: 'g', min: 100, max: 3000, step: 10, lo: 20, hi: 20000, h: 'El avión listo para volar: piezas, motor, batería, servos y receptor. Con este peso se eligen las medidas y el motor.' }, d.mass.target_g)
    + numField({ p: 'tailless.static_margin', l: 'Margen estático', u: '%', min: 2, max: 20, step: 0.5, pct: true, lo: -20, hi: 40, h: 'Cuánto va el CG por delante del punto neutro. 10 % para empezar: estable y tranquila.' }, d.tailless.static_margin)
    + numField({ p: 'tailless.cl_design', l: 'Sustentación en crucero (CL)', u: '', min: 0.05, max: 0.6, step: 0.01, lo: 0.01, hi: 1.5, h: '0,2 para un ala con motor, 0,3 para un velero lento. Lo usa la torsión de Panknin.' }, d.tailless.cl_design);
}

export function fwStatsHtml(d, C) {
  const st = fwStats(d, { aeroOf: C.aero, getAf: C.getAf }), pk = st.panknin, w = d.wing;
  const out = [];
  const SM = st.static_margin, smL = smLevel(SM);
  out.push(`<div class="cgcard"><div class="cgt"><button type="button" class="u-lab"${tip(`A ${fmt(st.cg_x)} mm en X. Apoya el ala en dos dedos ahí (hay una ranura debajo): debe quedar recta o con el morro un poco abajo.`)}>CG (punto de equilibrio)</button></div><div class="cgv">${fmt(st.cg_from_le)} mm <small>detrás del borde de ataque, en el centro</small></div>
    <div class="sd">${fmt(st.cg_pct_mac, 1)} % de la MAC. No vueles con el CG más atrás.</div></div>`);
  out.push(card('b', 'Punto neutro (NP)', `${fmt(st.np_x)} mm`, '', `A ${fmt(st.np_x - +w.x)} mm del borde de ataque. Si el equilibrio estuviera ahí, el ala no volvería sola a su posición: tiene que ir por delante. Es la línea morada de la vista.`));
  const smT = SM <= 0 ? 'Inestable: el CG está detrás del punto neutro.' : smL === 'g' ? 'Estable' : SM < 0.06 ? 'Sensible: para pilotos con experiencia.' : 'Pesada de morro: pedirá elevones arriba.';
  out.push(card(smL, 'Margen estático', `${fmt(SM * 100, 1)} %`, `${smT} <span class="muted">(bien: 6–12 %)</span>`, 'Distancia del equilibrio al punto neutro. Más = más estable; menos = más sensible.'));
  // torsión de Panknin
  let tw;
  if (pk.straight) tw = card('y', 'Torsión recomendada', '≈ 0°', 'Con un perfil muy reflex, como el E184.', 'Con menos de 5° de flecha la fórmula de Panknin no sirve.');
  else {
    const diff = +w.twist - pk.twist_suggested, dl = Math.abs(diff) <= 1 ? 'g' : Math.abs(diff) <= 2 ? 'y' : 'y';
    const msg = Math.abs(diff) < 0.05 ? '' : diff > 2 ? 'Tienes poca: pedirá elevones arriba.' : diff < -2 ? 'Tienes demasiada: pedirá elevones abajo y frena más.' : `Tienes ${sgnA(+w.twist)}°`;
    tw = card(pk.clamped ? 'y' : dl, 'Torsión recomendada', `${sgnA(pk.twist_suggested)}°`, msg, `Las puntas van con menos ángulo que el centro: en un ala en flecha hacen de cola. Fórmula de Panknin.${pk.clamped ? ` La fórmula pedía ${sgnA(pk.alpha_geo)}° (recortada).` : ''} Cm0 ${fmtCm(pk.cm_root)}${pk.cm_src_root === 'publ' ? ' (autor)' : ' (estimado)'}${pk.cm_tip !== pk.cm_root || pk.cm_src_tip !== pk.cm_src_root ? ` / punta ${fmtCm(pk.cm_tip)}${pk.cm_src_tip === 'publ' ? ' (autor)' : ' (estimado)'}` : ''}, CL ${fmt(st.cl_design, 2)}, ±1–2°.`);
    if (Math.abs(diff) >= 0.05) tw += '<button type="button" class="u-b u-l dtb" data-act="use-twist">Usar esta torsión</button>';
  }
  out.push(tw);
  const L = st.wing_loading;
  const [ld, lt] = L < 20 ? ['g', 'Muy ligera'] : L <= 35 ? ['g', 'Buena para lanzar a mano'] : L <= 45 ? ['y', 'Alta: lánzala con fuerza.'] : ['y', 'Muy alta para lanzar a mano: aligera o agranda el ala.'];
  out.push(card(ld, 'Carga alar', `${fmt(L, 1)} g/dm²`, lt, 'Peso total dividido por la superficie del ala.'));
  const p25 = st.sweep_c4_deg, fl = p25 > 35 ? 'y' : p25 >= 12 ? 'g' : p25 >= 5 ? 'y' : 'y';
  out.push(card(fl, 'Flecha', `${fmt(st.sweep_le_deg, 1)}°`, p25 > 35 ? 'Mucha: más difícil a baja velocidad.' : p25 >= 12 ? '' : 'Poca: pide un perfil con más reflex.', `En el 25 % de la cuerda, ${fmt(p25, 1)}°. Lo normal: 15–25°.`));
  out.push(card(st.AR >= 4 && st.AR <= 9 ? 'g' : 'y', 'Alargamiento', fmt(st.AR, 1), '', `Superficie ${fmt(st.S_dm2, 2)} dm² · MAC ${fmt(st.mac)} mm a ${fmt(st.y_mac)} mm del centro.`));
  if (st.v_cruise) {
    const rl = pk && st.warnings.some((x) => x.id === 'W16') ? 'y' : 'g';
    out.push(card(rl, 'Velocidad y Reynolds', `≈ ${fmt(st.v_cruise, 1)} m/s`, '', `Re ≈ ${fmt(Math.round(st.re_root / 1000) * 1000)} en el centro y ${fmt(Math.round(st.re_tip / 1000) * 1000)} en la punta (con CL ${fmt(st.cl_design, 2)}).`));
  }
  if (st.fins) {
    const ar = st.fins.area_ratio * 100, fd = ar >= 6 && ar <= 12 ? 'g' : ar < 4 && p25 < 25 ? 'r' : 'y';
    out.push(card(fd, 'Derivas', `${fmt(ar, 1)} % del ala`, fd === 'g' ? '' : ar < 6 ? 'Pequeñas' : 'Grandes', `Lo normal: 6–12 % entre las dos. Volumen ${fmt(st.fins.vv, 4)}.`));
  }
  if (st.elevons) {
    const cf = st.elevons.chord_frac, sf = st.elevons.span_frac;
    const ed = cf < 0.15 || cf > 0.32 || sf < 0.4 ? 'r' : cf < 0.18 || cf > 0.28 || sf < 0.5 ? 'y' : 'g';
    out.push(card(ed, 'Elevones', `${fmt(cf * 100)} % × ${fmt(sf * 100)} %`, '', 'Cuerda × largo. Lo normal: cuerda 18–28 % y largo ≥ 50 % de la semiala. Primer vuelo: recorridos de ±6 mm en cabeceo y ±8 mm en alabeo, con 30 % de expo.'));
  }
  if (st.spars.length) {
    const bad = st.spars.some((s) => !s.fits);
    out.push(card(bad ? 'r' : 'g', 'Tubos de carbono', st.spars.map((s) => `${s.through ? 1 : 2} × Ø${fmt(s.d, 1)} × ${fmt(s.len_each)} mm`).join('<br>'), `${bad ? 'Alguno no cabe: mira los avisos.' : st.spars.every((s) => s.straight) ? (st.spars.every((s) => s.through) ? 'De lado a lado.' : 'Uno por lado.') : `En V, ${fmt(st.spars.find((s) => !s.straight).lam_deg, 1)}° cada uno.`}${st.joiner ? ` Unión central Ø${fmt(w.joiner.d, 1)} × ${fmt(Math.min(st.joiner.len, st.joiner.len_max))} mm (máx. ${fmt(st.joiner.len_max)}).` : ''}`));
  }
  // peso de las piezas y ayuda de equilibrado
  const pieces = C.pieces(), real = C.real(), B = +d.mass.battery_g > 0 ? C.balance() : null, say = decir(B), pg = B && B.src === 'est' ? B.made : pieces.reduce((a, p) => a + (+p.mass_g || 0), 0), tgt = +d.mass.target_g || 1;
  const ratio = pg / tgt;
  out.push(card(ratio <= 0.55 ? 'g' : ratio <= 0.75 ? 'y' : 'r', 'Peso de las piezas', `${real ? '' : '≈ '}${fmt(pg)} g`,
    ratio <= 0.55 ? `Quedan ${fmt(tgt - pg)} g para el equipo` : 'Pesan mucho del total: prueba LW-PLA o paredes más finas.'));
  if (say) out.push(card(say.lvl === 'ok' ? 'g' : say.lvl === 'warn' ? 'y' : 'b', 'Batería', say.lvl === 'ok' ? 'cabe en su sitio' : B.wait ? 'Calculando…' : B.ballast > 0.5 ? 'falta peso delante' : B.aft > 0.5 ? 'pesa el morro' : 'no cabe', say.lvl === 'ok' ? '' : batHtml(say.breve), say.text));
  const nb = pieces.filter((p) => !(p.fits_bed ?? p.fits)).length;
  out.push(card(nb ? 'r' : 'g', 'Piezas para imprimir', `${pieces.length}`, nb ? `${nb} no ${nb === 1 ? 'cabe' : 'caben'} en tu impresora (en rojo en «Cortes»).` : 'Todas caben'));
  const ws = st.warnings;
  const warns = ws.length ? `<div class="avs">${ws.map((c) => `<div class="u-av ${c.lvl === 'r' ? 'mal' : c.lvl === 'y' ? '' : 'info'}">${ic(c.lvl === 'i' ? 'info' : 'aviso')}<div>${esc(c.msg)}</div></div>`).join('')}</div>` : `<p class="u-ok">${ic('listo', 's')} Todo encaja</p>`;
  const [cg, ...rows] = out;
  return `${cg}<div class="dts">${rows.join('')}</div>${warns}
    <p class="u-leg">Estimado. Comprueba el CG antes de volar.</p>`;
}

// marcas para la vista 3D: punto neutro y ranura del CG (las dibuja fwview.js)
export function fwMarks(d, getAf, st) {
  if (!isFW(d)) return null;
  const pf = planform(d), w = d.wing, cr = +w.root_chord, cgx = st.cg_x, res = getAf(w.airfoil);
  const pod = d.pod && d.pod.on ? d.pod : null;
  let zmax = -Infinity;
  for (const v of res.up) zmax = Math.max(zmax, v);
  const zTop = Math.max(+w.z + zmax * cr, pod ? podZb(d, getAf) + +pod.height : -Infinity);
  const f = clamp((cgx - +w.x) / cr, 0, 1), zl = +w.z + zAt(res, f, 'lo') * cr;
  return { np: pf.np, cg: cgx, mac: pf.MAC, zTop, slot: d.print && d.print.cg_mark ? { x: cgx, y0: -0.3 * cr, y1: 0.3 * cr, z: zl - 0.4 } : null };
}
export { isFW, kinkOf, wingChord, smOf };
