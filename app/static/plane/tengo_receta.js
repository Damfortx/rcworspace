// «Lo que ya tengo»: poner en un avión los cambios que propone la cuenta (tengo_calc.js), y quitarlos. Con las piezas de siempre (sizing.js); sin DOM.
//   aplicaReceta(diseño, receta, {getAf}) → diseño nuevo, ya cuadrado; el original no se toca. receta = [{k, v}…]; para deshacer uno, [{k, v: a}] con su valor de antes (a)
//   k: span (mm) · fil ('lw'|'pla') · engines, fuselage, gear, canopy, cowl, tail (los de «Armar por partes») · shape (forma del ala) · chord (cuánta cuerda: 1,2 = un 20 % más; 1 = la suya) · make (lo elige la página: aquí no cambia nada)
import { makeDesign, variant, computeAuto, typeOf, assistOf, famOf, fitStructure } from './sizing.js?v=3';
import { formNumbers, formIdOf, fitSpars, fitStruts, fitControls } from './sizing3.js?v=1';
import { fillDefaults, isFW, isOn } from './geom.js?v=3';
export const ORDEN = ['span', 'fil', 'make', 'engines', 'fuselage', 'gear', 'canopy', 'cowl', 'tail', 'shape', 'chord'];      // el orden en que se ponen: siempre el mismo, para que dé el mismo avión
const PARTE = { shape: 'form' }, clone = (o) => JSON.parse(JSON.stringify(o)), R = Math.round;
const pon = (d, V) => { for (const [p, v] of Object.entries(V)) { const K = p.split('.'), z = K.pop(); let o = d; for (const k of K) o = o[k] ??= {}; o[z] = clone(v); } };
const cuadra = (d, ctx) => pon(d, computeAuto(d, ctx).vals);
const estructura = (d, ctx) => { const T = assistOf(d).T; if (isFW(d)) return; fitStructure(d, d, T, ctx, ['wing', 'wing2', 'wing3', 'htail', 'vtail']); cuadra(d, ctx); if (famOf(d) === 'modular') { if (fitSpars(d, ctx)) cuadra(d, ctx); fitStruts(d, ctx); fitControls(d, ctx); } };
const serie = (d, s, ctx) => { const a = d.assist; return makeDesign(a.type, s, { v: a.v || 0, bed: (d.print || {}).bed, ...(a.mio ? { mio: a.mio } : {}), mat: (d.print || {}).material }, ctx); };
const firma = (d) => JSON.stringify([d.assist.auto, d.assist.form, d.assist.pos, d.fuselage && [d.fuselage.kind, d.fuselage.canopy, d.fuselage.cowl, d.fuselage.twin && 1], d.engines && d.engines.layout, d.tail && d.tail.type, d.gear && d.gear.kind, d.wing.span, d.wing.root_chord, d.wing.airfoil, d.struts]);

/* otro tamaño: si el avión está como sale de la lista, el que saldría a ese tamaño; si ya le han cambiado algo, el mismo, vuelto a cuadrar */
function talla(d, s, ctx) {
  if (firma(d) === firma(serie(d, +d.wing.span, ctx))) { const n = serie(d, s, ctx); if (d.paint) n.paint = clone(d.paint); for (const k of ['foam', 'build']) if (d[k]) n[k] = clone(d[k]); return n; }
  const k = d.assist.cuerda || 1; if (k !== 1) d.assist.auto.wing = true; d.wing.span = s; d.assist.span = s; cuadra(d, ctx); estructura(d, ctx); return k !== 1 ? cuerda(d, k, ctx) : d;
}
/* más o menos cuerda que la suya. Queda como medida puesta a mano (assist.auto.wing = false): los cálculos de siempre la respetan */
function cuerda(d, k, ctx) {
  const A = assistOf(d); d.assist.auto = { ...A.auto, wing: true }; delete d.assist.cuerda; cuadra(d, ctx); if (k !== 1) {
    const w = d.wing, id = isFW(d) ? '' : formIdOf(d, A.T), ref = id && famOf(d) === 'modular' ? formNumbers(A.T, id, isOn(d, 'htail')).ref || 0 : 0.3, cr = +w.root_chord, ct = +w.tip_chord;
    w.sweep = R(+w.sweep + ref * (cr - ct) * (k - 1)); w.root_chord = R(cr * k); w.tip_chord = R(ct * k); d.assist.auto.wing = false; d.assist.cuerda = k; cuadra(d, ctx);
  }
  estructura(d, ctx); return d;
}
export function aplicaReceta(d0, receta, ctx = {}) {
  let d = clone(d0); if (!d.assist || !typeOf(d.assist.type) || !assistOf(d)) return d;
  const L = (Array.isArray(receta) ? receta : []).filter((c) => c && ORDEN.includes(c.k)).sort((a, b) => ORDEN.indexOf(a.k) - ORDEN.indexOf(b.k)), k0 = d.assist.cuerda || 1;
  for (const { k, v } of L) {
    if (k === 'span') { if (+v >= 300 && +v <= 5000 && R(+v) !== R(+d.wing.span)) d = talla(d, R(+v), ctx); }
    else if (k === 'fil') { d.print = { ...d.print, material: v === 'lw' ? 'lwpla' : 'pla' }; cuadra(d, ctx); }
    else if (k === 'chord') { if (!isFW(d) && +v >= 0.7 && +v <= 1.5) d = cuerda(d, +v, ctx); }
    else if (k !== 'make' && !isFW(d)) { const r = variant(d, PARTE[k] || k, v, ctx); if (!r.why) d = r.d; }
  }
  if (k0 !== 1 && L.some((c) => c.k === 'shape') && !L.some((c) => c.k === 'chord')) d = cuerda(d, k0, ctx);
  return fillDefaults(d);
}
/* ¿hay algún cambio que este avión no admita? → los que no */
export const noVan = (d, receta, ctx = {}) => receta.filter((c) => !['span', 'fil', 'make', 'chord'].includes(c.k) && variant(d, PARTE[c.k] || c.k, c.v, ctx).why);
