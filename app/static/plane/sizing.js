// Taller de aviones RC — asistente de diseño (anexo 4, plane_spec_assist.md): tabla de tipos de avión y cálculos automáticos.
// Sin DOM ni three.js (se prueba con node). Unidades: mm, g, grados. Coordenadas como la base (X hacia la cola, Y envergadura, Z arriba).
// Todas las reglas de cada tipo están en la tabla TYPES (no esparcidas por el código).
//   - sizeType(id, span, opts) → números de la tarjeta + diseño completo (assist.auto = todo automático)
//   - computeAuto(design, ctx) → valores de los grupos en AUTO (función pura de las entradas y de los grupos en MANUAL)
//   - explain(design, ctx) → filas del panel «🧮 Cálculos» (valor actual, recomendado y frase sencilla)
import { fromTemplate, clone, clamp, stats as geoStats, autoCuts, fuseDims, getPath, setPath, segmentsOf, segmentBox, tenonExtra, fitsBed, AXIS, isOn, isV3, kindLabel, KINDS, layoutOf, isVTail, buildPreview } from './geom.js?v=3';
import { planform, joinerInfo, smOf, isFW } from './tailless.js?v=2';
import { afStats } from './airfoil.js?v=2';
import { syncLegacy } from './controls.js?v=1';
import { catalog } from './catalog.js?v=1';
import { conMio, mio, medidas, capacidad, busca, faltaSitio } from './tengo_mio.js?v=1';
import * as S3 from './sizing3.js?v=1';                 // reglas de los aviones por partes (v3)
import { equilibrio, decir, pesoVuelo } from './equilibrio.js?v=1';  // dónde va la batería y cuánto plomo: lo mismo que dice el resto de la página
import { cuantosServos, grandes } from './equipo_servos.js?v=1';
const conServos = (E, d, ctx) => { const B = ctx && ctx.balance && ctx.balance(), a = B && B.alt; if (a) E = { ...E, cells: a.cells, mAh: a.mAh, batt: a }; if (isFW(d)) return E; const G = grandes(d, (d.build || {}).method === 'foamboard'); return { ...E, nServo: cuantosServos(d), servo: E.servo + (G.n && G.tipo === 'std' ? ' (los del ala, de 40 g)' : '') }; };      // al decirlo, los servos que lleva de verdad (los reactores, uno más que en el reparto de pesos) y la batería que se esté probando

const R = (v, k = 1) => Math.round(v / k) * k;
const macOf = (lam, cr) => (2 / 3) * cr * (1 + lam + lam * lam) / (1 + lam);
const yMacOf = (lam, half) => (half / 3) * (1 + 2 * lam) / (1 + lam);      // desde la raíz (half = semienvergadura o altura)

// ------------------------------------------------------------------ tabla de tipos (cifras habituales de aeromodelismo)
/* AR alargamiento · lam estrechamiento (punta/raíz) · sweep flecha del BA en mm por cada metro de envergadura · dih diedro (°) · twist torsión (°)
   airfoil perfil · pos ala alta/media/baja · Lb largo del fuselaje / envergadura · Vh, Vv volúmenes de cola · load carga alar típica (g/dm²)
   fusW, fusH ancho/alto del fuselaje / envergadura · round redondez · wkg potencia (W por kg) · prop Ø hélice / envergadura · thr gas medio
   minutes vuelo previsto · ail alerones · elev, rud bisagras de los timones · material filamento recomendado.
   Alas volantes: plantilla del anexo (tpl) escalada desde su envergadura de referencia (ref). */
// Una sola fuente: data/types.json (los 8 de v2, con sus mismos números, y los de v3); catalog.js lo carga antes de arrancar.
export const TYPES = catalog.types;
export const typeOf = (id) => TYPES.find((t) => t.id === id) || null;

// colas del avión clásico (anexo 4): alargamiento 4 (horizontal) y 1,6 (vertical), estrechamiento 0,7
export const TAIL = { ARh: 4, ARv: 1.6, lam: 0.7, hEnd: 8, vEnd: 4 };
// espesor relativo de los perfiles de la tabla (si no se conoce la forma real)
export const AF_TC = { 'clarky-il': 0.117, 'sd7037-il': 0.092, 'e387-il': 0.091, 'ag35-il': 0.087, 'naca2412-il': 0.12, 'n0012-il': 0.12, 'naca0012-il': 0.12,
  'naca4412-il': 0.12, 's1223-il': 0.121, 'mh45-il': 0.098, 'mh60-il': 0.101, 'naca:0009': 0.09, 'naca:0008': 0.08 };
const RHO = { pla: 1.24, lwpla: 0.8, petg: 1.27 };
export const SPAN_MIN = 400, SPAN_MAX = 2500;
export const BEDS = [
  { id: '180', name: 'Pequeña 180 × 180 × 180', bed: [180, 180, 180] },
  { id: '220', name: 'Ender 3 / Prusa 220 × 220 × 250', bed: [220, 220, 250] },
  { id: '256', name: 'Bambu / P1 256 × 256 × 256', bed: [256, 256, 256] },
  { id: '300', name: 'Grande 300 × 300 × 400', bed: [300, 300, 400] },
];

// ------------------------------------------------------------------ grupos AUTO/MANUAL (campos que vigila cada grupo)
export const GROUPS = ['wing', 'htail', 'vtail', 'fuselage', 'cg', 'mass', 'cuts'];
const FIELDS = {
  classic: {
    wing: ['wing.root_chord', 'wing.tip_chord', 'wing.sweep', 'wing.dihedral'],
    htail: ['htail.span', 'htail.root_chord', 'htail.tip_chord', 'htail.sweep', 'htail.x', 'htail.z'],
    vtail: ['vtail.height', 'vtail.root_chord', 'vtail.tip_chord', 'vtail.sweep', 'vtail.x', 'vtail.z'],
    fuselage: ['fuselage.length', 'fuselage.width', 'fuselage.height', 'fuselage.nose', 'fuselage.tail_w', 'fuselage.tail_h', 'fuselage.hatch.x0', 'fuselage.hatch.len'],
    cg: ['wing.x', 'wing.z'],
    mass: ['mass.target_g'],
    cuts: ['cuts.wing', 'cuts.htail', 'cuts.vtail', 'cuts.fuselage'],
  },
  flying_wing: {
    wing: ['wing.root_chord', 'wing.tip_chord', 'wing.sweep', 'wing.dihedral'],
    htail: ['wing.elevons.start', 'wing.elevons.end', 'wing.elevons.hinge'],
    vtail: ['winglets.height', 'winglets.root_chord', 'winglets.tip_chord', 'winglets.sweep'],
    fuselage: ['pod.length', 'pod.width', 'pod.height', 'motor.prop_d'],
    cg: ['pod.x', 'pod.foam'],
    mass: ['mass.target_g', 'mass.battery_g', 'mass.battery_len', 'mass.motor_g', 'mass.servo_g', 'mass.rx_esc_g'],
    cuts: ['cuts.wing'],
  },
};
FIELDS.modular = S3.FIELDS3;
// familia de reglas: «classic» = avión de v2 tal cual; «modular» = lleva algo de v3 (o es de un tipo v3); «flying_wing»
export const famOf = (d) => { if (isFW(d)) return 'flying_wing'; const T = d && d.assist && typeOf(d.assist.type); return (T && T.v3) || isV3(d) ? 'modular' : 'classic'; };
export const groupsOf = (d) => (famOf(d) === 'modular' ? S3.GROUPS3 : GROUPS);
// campos «virtuales» de los paneles (fwpanels.js) → campo real
export const VIRTUAL_OF = { 'wing._sweep_deg': 'wing.sweep', 'pod._ahead': 'pod.x' };
export const LABEL = {
  classic: { wing: 'Ala', htail: 'Cola horizontal', vtail: 'Deriva', fuselage: 'Fuselaje', cg: 'Posición del ala (CG)', mass: 'Peso', cuts: 'Cortes' },
  flying_wing: { wing: 'Ala', htail: 'Elevones', vtail: 'Derivas de punta', fuselage: 'Cápsula y motor', cg: 'Posición de la cápsula (CG)', mass: 'Peso y equipo', cuts: 'Cortes' },
};
LABEL.modular = S3.LABEL3;
export const labelOf = (d, g) => (LABEL[famOf(d)] || LABEL.classic)[g] || g;
export const kindOf = (d) => (isFW(d) ? 'flying_wing' : 'classic');
export const fieldsOf = (d, g) => FIELDS[famOf(d)][g] || [];
export function groupOfPath(d, path) {
  const p = VIRTUAL_OF[path] || path, F = FIELDS[famOf(d)];
  for (const g of groupsOf(d)) if (F[g].includes(p)) return g;
  return null;
}
export const allAuto = (v = true) => Object.fromEntries(GROUPS.map((g) => [g, v]));

// ¿el asistente está activo para este diseño? (mismo tipo de avión que el que se eligió)
export function assistOf(d) {
  const a = d && d.assist, T = conMio(a && typeOf(a.type), a);
  if (!T || T.kind !== kindOf(d)) return null;
  // (los grupos que sólo existen en v3 van en AUTO si nadie dijo lo contrario: p. ej. un entrenador de v2 al que se le pone tren)
  return { a, T, auto: { ...allAuto(false), ...(famOf(d) === 'modular' ? { wing2: true, power: true, gear: true } : {}), ...(a.auto || {}) } };
}

// ------------------------------------------------------------------ electrónica orientativa
const MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000];
const ESC_A = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100];
const SERVO_G = { '5g': 5.5, '9g': 9.5, mg90: 13.4 };
export function electronics(T, M, b) {
  const kg = Math.max(0.05, M / 1000), P = T.wkg ? kg * T.wkg : 0;
  const cells = !P ? 2 : P < 90 ? 2 : P < 450 ? 3 : 4, V = 3.7 * cells;
  let need = P ? P * T.thr * (T.minutes / 60) / V / 0.8 * 1000 : 250 + 0.4 * M;   // sin motor: sólo receptor y servos
  const mAh = capacidad(T, T.pila ? [...MAH, 6000] : MAH, need, cells, M, 1, b);
  const wh = mAh * cells * 3.7 / 1000, bw = R(30 + 0.002 * mAh), bh = R(6.5 * cells + 0.0015 * mAh);
  const batt = { cells, mAh, g: R(0.028 * mAh * cells + 6), w: bw, h: bh, len: R(clamp(3800 * wh / (bw * bh), 40, 200)) };
  const propIn = P ? clamp(Math.round(T.prop * b / 25.4 * 2) / 2, 4, 18) : 0;
  const prop_mm = R(propIn * 25.4), motor_g = P ? R(12 + 0.25 * P) : 0, prop_g = P ? R(0.00025 * prop_mm * prop_mm + 2) : 0;
  const amps = P ? ESC_A.find((a) => a >= P / (V * 0.9) * 1.3) || 120 : 0, esc_g = P ? R(4 + 0.7 * amps) : 0;
  const kv = P ? R(17900 * P ** 0.225 * propIn ** -1.18 * cells ** -1.155, 50) : 0;      // el KV con el que un motor de ese peso gasta esos vatios con esa hélice (ajustado a tengo_calc.js en los 37 aviones; sólo es un texto)
  const size = P < 60 ? '18xx' : P < 130 ? '2208–2212' : P < 250 ? '2212–2216' : P < 400 ? '2814' : '3536';
  const servo = M <= 450 ? '5g' : M <= 2000 ? '9g' : 'mg90';
  const nServo = T.kind === 'flying_wing' ? 2 : 4;
  const servo_g = SERVO_G[servo] + 2;                             // + cable y brazo
  const rx_g = 8, wires_g = R(0.03 * M);
  const total = motor_g + prop_g + esc_g + batt.g + rx_g + nServo * servo_g + wires_g;
  return mio(T, { P: R(P), cells, mAh, batt, propIn, prop_mm, motor_g, prop_g, amps, esc_g, kv, size, servo, nServo, servo_g, rx_g, wires_g, total });
}
export function elecText(E) {
  const out = [];
  if (E.P) out.push(`Motor ≈ ${E.P} W (tipo ${E.size}, ~${E.kv} kV)`, `hélice ${String(E.propIn).replace('.', ',')}″ (${E.prop_mm} mm)`, `variador ${E.amps} A`);
  else out.push('sin motor');
  out.push(`batería ${E.cells}S ${E.mAh} mAh (≈ ${E.batt.g} g)`, `${E.nServo} servos de ${E.servo}`);
  return out.join(' · ');
}

// ------------------------------------------------------------------ peso impreso estimado (rápido, sin mallas)
function tcOf(id, ctx) {
  if (ctx && ctx.getAf && id) { try { const t = afStats(ctx.getAf(id)).thickness / 100; if (t > 0.02) return t; } catch { /* forma aún no disponible */ } }
  return AF_TC[id] ?? 0.11;
}
// volumen de una superficie trapecial (L = semienvergadura o altura; n = 2 mitades o 1)
function surfVol(s, L, n, tc, cuts) {
  const cr = +s.root_chord, ct = +s.tip_chord, A = L * (cr + ct) / 2, c2 = L * (cr * cr + cr * ct + ct * ct) / 3;
  const st = s.structure || {};
  if (st.mode !== 'shell' && st.mode !== 'skeleton' && st.mode !== 'geodesic') {    // macizo: 2 perímetros + 15 % de relleno (como el servidor)
    const vol = 0.68 * tc * c2, sh = Math.min(vol, 2.04 * A * 0.8);
    return n * (sh + 0.15 * Math.max(0, vol - sh));
  }
  const wall = +st.wall || 0.8, rs = Math.max(10, +st.rib_spacing || 70), rt = +st.rib_t || 0.8, cm = (cr + ct) / 2;
  const ribs = Math.floor(L / rs) + 2 * (cuts || 0) + 1;
  const spars = (s.spars || []).reduce((a, sp) => a + Math.PI * ((+sp.d || 0) + 2.4) * 1.2 * L * (+sp.end || 1), 0);
  return n * (2.04 * A * wall + ribs * 0.68 * tc * cm * cm * rt * 0.75 + spars) * 1.08;
}
export function printedMass(d, ctx) {
  const rho = RHO[(d.print || {}).material] || 1.24, g = (v) => v * rho / 1000, out = {};
  const nc = (k) => ((d.cuts && d.cuts[k]) || []).length;
  const w = d.wing;
  out.wing = g(surfVol(w, +w.span / 2, 2, tcOf(w.airfoil, ctx), nc('wing')));
  if (isFW(d)) {
    const f = d.winglets, p = d.pod;
    out.fins = f && f.on ? g(surfVol({ ...f, structure: { mode: 'solid' } }, +f.height, 2, 0.08)) : 0;
    out.pod = p && p.on ? g((+p.width + 1.6 * +p.height) * +p.length * 0.8 * (+p.wall || 1)) : 0;
    out.motor = d.motor && d.motor.mount === 'pusher' ? 4800 * 1.27 / 1000 : 0;
  } else {
    const f = d.fuselage, h = d.htail, v = d.vtail;
    if (f && f.on) {
      const P = Math.PI * (+f.width + +f.height) / 2 * (1 + 0.27 * (1 - clamp(+f.round, 0, 1)));
      const vol = P * +f.length * 0.78 * (+f.wall || 0.8) + Math.PI * 0.35 * +f.width * 0.35 * +f.height * 3 + nc('fuselage') * P * 24 * (+f.wall || 0.8);
      out.fuselage = g(vol * 1.1);
    } else out.fuselage = 0;
    out.htail = h && h.on ? g(surfVol(h, +h.span / 2, 2, tcOf(h.airfoil, ctx), nc('htail'))) : 0;
    out.vtail = v && v.on ? g(surfVol(v, +v.height, 1, tcOf(v.airfoil, ctx), nc('vtail'))) : 0;
  }
  out.total = Object.values(out).reduce((a, b) => a + b, 0);
  return out;
}

// ------------------------------------------------------------------ cálculo de cada grupo (escribe en w, un diseño de trabajo)
const tailMac = (s) => { const l = +s.tip_chord / +s.root_chord; return { lam: l, mac: macOf(l, +s.root_chord) }; };
function wingAC(w) { const s = geoStats(w); return s.x_le_MAC + 0.25 * s.MAC; }
const posZ = (pos, h, c) => R(pos === 'high' ? h / 2 - 0.075 * c : pos === 'low' ? -h / 2 + 0.08 * c : -0.03 * c);

const C = {};   // derivadas del tipo clásico: C[g](w, T, ctx) → info para las explicaciones
C.wing = (w, T) => {
  const b = +w.wing.span, S = b * b / T.AR, cr = 2 * S / (b * (1 + T.lam)), ct = T.lam * cr;
  Object.assign(w.wing, { root_chord: R(cr), tip_chord: R(ct), sweep: R(T.sweep * b / 1000), dihedral: T.dih });
  return { S, cr, ct, AR: T.AR, lam: T.lam };
};
/* Largo del cuerpo. Antes, una parte fija de la envergadura (Lb); con T.brazo, lo que pide la cola: el centro aerodinámico de la cola, T.brazo cuerdas medias detrás del
   del ala, y nunca menos de T.hueco cuerdas de aire entre el ala y la cola */
function largo(w, T, xw) {
  const b = +w.wing.span; if (!T.brazo || !w.htail.on) return T.Lb * b;
  const s = geoStats(w), c = s.MAC, h = w.htail, { lam, mac } = tailMac(h), half = +h.span / 2, cr = +h.root_chord, q = xw + (s.x_le_MAC - +w.wing.x) + 0.25 * c;
  return Math.max(q + T.brazo * c - (+h.sweep || 0) * yMacOf(lam, half) / half - 0.25 * mac, xw + +w.wing.root_chord + (T.hueco || 0) * c) + cr + TAIL.hEnd;
}
C.fuselage = (w, T, ctx) => {
  const b = +w.wing.span, f = w.fuselage, cr = +w.wing.root_chord, wall = +f.wall || 0.8;
  const E = electronics(T, +w.mass.target_g || T.load * b * b / T.AR / 1e4, b), B = E.batt;
  const width = Math.max(T.fusW * b, B.w + 2 * wall + 10), height = Math.max(T.fusH * b, B.h + 2 * wall + 16);
  const xw = +w.wing.x, L = largo(w, T, xw);
  const crh = w.htail.on ? +w.htail.root_chord : 60;
  const bal = balanceOf(w, T, ctx, xw), hlen = B.len + 30, xb = clamp(bal.xb, bal.bmin, bal.bmax);   // la tapa, donde va la batería
  const x0 = clamp(xb - hlen / 2, 15, Math.max(15, xw + 0.85 * cr - hlen));
  Object.assign(f, {
    length: R(L, 5), width: R(width), height: R(height), nose: R(clamp(xw, 30, 0.3 * L)),
    tail_w: R(Math.max(12, 0.26 * width)), tail_h: R(Math.max(16, 0.3 * height, 0.09 * crh + 12)),
  });
  f.hatch = { ...(f.hatch || {}), on: true, x0: R(x0), len: R(hlen) };
  if (T.v >= 3) Object.assign(f.hatch, boca(w, T, ctx, B.len));
  return { L, E, width, height, Lb: T.Lb, b, fw: T.fusW, fh: T.fusH };
};
/* La tapa, centrada donde va de verdad la batería (la cuenta de la página, no la rápida, que la ponía mucho más atrás) y, si el ala va arriba o por medio, acabando antes que ella:
   debajo del ala puesta la abertura no sirve. Si no hay sitio para la holgura de siempre, algo menos, y nunca menos de 8 mm más que la batería */
function boca(w, T, ctx, bl) {
  const xw = +w.wing.x, cr = +w.wing.root_chord, pos = (w.assist && w.assist.pos) || T.pos, fin = pos === 'low' ? xw + 0.85 * cr : xw - 5, B = w.__xb === undefined ? cuenta(w, T, ctx, xw) : null;
  const xb = B ? B.xBest ?? clamp(B.xb, B.bmin, B.bmax) : w.__xb, len = R(clamp(fin - 15, bl + 8, bl + 30)); return { x0: R(clamp(xb - len / 2, 15, Math.max(15, fin - len))), len };
}
// brazo y superficie de la cola horizontal: la cola acaba junto al final del fuselaje y se ajusta para mantener Vh
C.htail = (w, T) => {
  const ws = geoStats(w), S = ws.S_mm2, MAC = ws.MAC, q = ws.x_le_MAC + 0.25 * MAC, h = w.htail, b = +w.wing.span;
  const xEnd = (w.fuselage.on ? +w.fuselage.length : T.Lb * b) - TAIL.hEnd;
  let lh = (T.Lb - 0.25) * b, Sh = 0, span = 0, cr = 0, ct = 0, sw = 0, x = 0;
  for (let it = 0; it < 6; it++) {
    Sh = T.Vh * S * MAC / Math.max(50, lh);
    span = Math.sqrt(TAIL.ARh * Sh); cr = 2 * Sh / (span * (1 + TAIL.lam)); ct = TAIL.lam * cr; sw = 0.5 * (cr - ct);
    const mac = macOf(TAIL.lam, cr), yh = yMacOf(TAIL.lam, span / 2);
    x = xEnd - cr;
    lh = x + sw * yh / (span / 2) + 0.25 * mac - q;
  }
  const lh0 = (T.Lb - 0.25) * b;
  Object.assign(h, { span: R(span), root_chord: R(cr), tip_chord: R(ct), sweep: R(sw), x: R(x) });
  const D = fuseDims(w, h.x + 0.3 * h.root_chord);
  h.z = w.fuselage.on ? R(D.zc) : 0;
  return { S, MAC, lh, lh0, Sh, Vh: T.Vh, span, cr, ct };
};
C.vtail = (w, T) => {
  const ws = geoStats(w), S = ws.S_mm2, q = ws.x_le_MAC + 0.25 * ws.MAC, v = w.vtail, b = +w.wing.span;
  const xEnd = (w.fuselage.on ? +w.fuselage.length : T.Lb * b) - TAIL.vEnd;
  let lv = (T.Lb - 0.25) * b, Sv = 0, hgt = 0, cr = 0, ct = 0, sw = 0, x = 0;
  for (let it = 0; it < 6; it++) {
    Sv = T.Vv * S * b / Math.max(50, lv);
    hgt = Math.sqrt(TAIL.ARv * Sv); cr = 2 * Sv / (hgt * (1 + TAIL.lam)); ct = TAIL.lam * cr; sw = cr - ct + 0.15 * hgt;
    const mac = macOf(TAIL.lam, cr), zv = yMacOf(TAIL.lam, hgt);
    x = xEnd - cr;
    lv = x + sw * zv / hgt + 0.25 * mac - q;
  }
  Object.assign(v, { height: R(hgt), root_chord: R(cr), tip_chord: R(ct), sweep: R(sw), x: R(x) });
  const D = fuseDims(w, v.x + 0.3 * v.root_chord);
  const hz = w.htail.on ? +w.htail.z + 0.06 * +w.htail.root_chord + 4 : D.zc;
  v.z = R(w.fuselage.on ? Math.max(hz, D.zc) : hz);
  return { S, b, lv, Sv, Vv: T.Vv, height: hgt, cr, ct };
};
C.mass = (w, T, ctx) => {
  const b = +w.wing.span, S = geoStats(w).S_dm2, pm = printedMass(w, ctx);
  let M = T.load * S, E = null;
  for (let it = 0; it < 4; it++) { E = electronics(T, M, b); M = Math.max(T.load * S, pm.total + E.total); }
  if (T.pila && ctx && ctx.getAf) for (let it = 0, was = -1; it < 4 && R(M, 10) !== was; it++) { was = w.mass.target_g = R(M, 10); const B = cuenta(w, T, ctx); E = B.E; M = Math.max(T.load * S, B.M); }      // (con tubos, varillas y servos: el peso de verdad)
  w.mass.target_g = R(M, 10);
  return { M, S, load: T.load, printed: pm, E, typical: T.load * S };
};
/* Equilibrado del avión clásico con el ala en xw: dónde tiene que ir el centro de la batería (X desde el morro) para que el CG
   caiga en el 28 % de la MAC. Piezas impresas y equipo con su posición; la batería es lo que se mueve.
   → {xb, bmin (pegada al cortafuegos), bmax (bajo el ala), ballast (g en el morro si ni pegada delante basta), cg, M, E, k} */
export function balanceOf(w, T, ctx, xw) {
  const b = +w.wing.span, M0 = +w.mass.target_g || T.load * b * b / T.AR / 1e4, E = electronics(T, M0, b), pm = printedMass(w, ctx);
  const ws = geoStats(w), cr = +w.wing.root_chord, sm = (+w.wing.sweep || 0) * ws.y_MAC / (b / 2), L = w.fuselage.on ? +w.fuselage.length : T.Lb * b;
  const k = sm + 0.28 * ws.MAC, cg = xw + k;
  const parts = [
    [E.motor_g + E.prop_g, -18], [E.esc_g, 0.35 * xw], [E.rx_g, xw + 0.3 * cr], [E.nServo * E.servo_g, xw + 0.55 * cr],
    [pm.wing, xw + sm + 0.42 * ws.MAC], [pm.fuselage || 0, 0.4 * L], [E.wires_g, 0.45 * L],
  ];
  for (const [kd, s] of [['htail', w.htail], ['vtail', w.vtail]]) {
    if (!s.on || !pm[kd]) continue;
    const { lam, mac } = tailMac(s), half = kd === 'htail' ? +s.span / 2 : +s.height, y = yMacOf(lam, half);
    parts.push([pm[kd], +s.x + (+s.sweep || 0) * y / half + 0.42 * mac]);
  }
  const mb = E.batt.g;
  let M = mb, mx = 0;
  for (const [m, x] of parts) { M += m; mx += m * x; }
  const xb = (M * cg - mx) / mb, bmin = 18 + E.batt.len / 2, bmax = xw + 0.25 * cr, xl = 12;
  const ballast = xb < bmin ? Math.max(0, (M * cg - mx - mb * bmin) / (xl - cg)) : 0;
  return { xb, bmin, bmax, ballast, cg, k, M, E, pm };
}
/* «Morro»: el ala va donde la regla del brazo de cola, lh ≈ (L/b − 0,25)·b; si con la batería pegada al cortafuegos
   el CG aún queda atrás (colas impresas pesadas), se alarga el morro (el ala se retrasa hasta el 36 % del fuselaje,
   con el brazo de cola en ≥ 70 % de la regla)
   y lo que falte es lastre. La cola se re-dimensiona después para mantener Vh con el brazo nuevo. */
C.cg = (w, T, ctx) => {
  const b = +w.wing.span, ws = geoStats(w), cr = +w.wing.root_chord, sm = (+w.wing.sweep || 0) * ws.y_MAC / (b / 2);
  if (T.morro) return cgMorro(w, T, ctx, ws, cr);
  const lh0 = (T.Lb - 0.25) * b, L = w.fuselage.on ? +w.fuselage.length : T.Lb * b;
  let xac = L - TAIL.hEnd - 0.75 * 0.09 * b;                                   // centro aerodinámico de la cola (si no hay)
  if (w.htail.on) {
    const h = w.htail, { lam, mac } = tailMac(h), yh = yMacOf(lam, +h.span / 2);
    xac = +h.x + (+h.sweep || 0) * yh / (+h.span / 2) + 0.25 * mac;
  }
  const xRule = clamp(xac - lh0 - sm - 0.25 * ws.MAC, 0.45 * cr, 0.35 * L);
  let xw = xRule;
  const b0 = balanceOf(w, T, ctx, xRule);
  if (b0.xb < b0.bmin) {                                                        // la batería no llega: morro más largo (xb crece con xw)
    const xMax = Math.max(xRule, Math.min(0.36 * L, xRule + 0.3 * lh0));      // (el brazo de cola no baja de ~70 % de la regla)
    let xa = xRule, fa = b0.xb - b0.bmin;
    for (let it = 0, xb = xRule + 50; it < 4; it++) {                          // secante sobre xw: batería pegada al cortafuegos
      const bb = balanceOf(w, T, ctx, xb), fb = bb.xb - bb.bmin;
      if (Math.abs(fb - fa) < 1e-6) break;
      const xn = clamp(xb - fb * (xb - xa) / (fb - fa), xRule, xMax);
      xa = xb; fa = fb; xb = xn; xw = xn;
      if (Math.abs(xb - xa) < 0.5) break;
    }
  }
  w.wing.x = R(xw);
  const h = w.fuselage.on ? +w.fuselage.height : 0, pos = (w.assist && w.assist.pos) || T.pos;
  w.wing.z = w.fuselage.on ? posZ(pos, h, cr) : 0;
  const bal = balanceOf(w, T, ctx, +w.wing.x);
  return { x: +w.wing.x, xRule, lh0, cgX: bal.cg, cgLe: bal.k, MAC: ws.MAC, E: bal.E, motor: bal.E.motor_g + bal.E.prop_g, batt: bal.E.batt.g, xb: bal.xb, bmin: bal.bmin, bmax: bal.bmax, ballast: bal.ballast, pos };
};

/* Con T.morro = [mínimo, el de siempre, máximo] (cuerdas medias, de la punta al borde de ataque) el ala va donde queda bien el avión, y sólo se corre dentro de esos límites
   si la batería no tiene sitio para ajustar: AJUSTE cuerdas de CG hacia cada lado. El cuerpo se alarga o acorta con ella: el brazo de cola no cambia. */
function cgMorro(w, T, ctx, ws, cr) {
  const c = ws.MAC, [a, m, z] = T.morro.map((k) => k * c), mueve = !w.__auto || w.__auto.fuselage, x0 = +w.wing.x, S = [w.htail, w.vtail].filter((s) => s.on).map((s) => [s, +s.x]), L0 = +w.fuselage.length;
  const en = (x, lado) => { w.wing.x = x; if (mueve) { w.fuselage.length = L0 + x - x0; for (const [s, q] of S) s.x = q + x - x0; } return faltaSitio(cuenta(w, T, ctx, x), c, lado); };
  const xw = busca(en, a, m, z); w.fuselage.length = L0; for (const [s, q] of S) s.x = q; w.wing.x = R(xw);
  const h = w.fuselage.on ? +w.fuselage.height : 0, pos = (w.assist && w.assist.pos) || T.pos; w.wing.z = w.fuselage.on ? posZ(pos, h, cr) : 0;
  const bal = cuenta(w, T, ctx, +w.wing.x); if (T.v >= 3) w.__xb = bal.xBest ?? bal.xb;
  return { x: +w.wing.x, xRule: m, lh0: (T.brazo || 0) * c, cgX: bal.cg, cgLe: bal.cg - +w.wing.x, MAC: c, E: bal.E, motor: bal.E.motor_g + bal.E.prop_g, batt: bal.E.batt.g, xb: bal.xb, bmin: bal.bmin, bmax: bal.bmax, ballast: bal.ballast, pos };
}
// la misma cuenta que dice la página (equilibrio.js); sin las formas de los perfiles, la rápida
export const cuenta = (w, T, ctx, x = +w.wing.x) => (ctx && ctx.getAf ? equilibrio(w, { getAf: ctx.getAf, T, medidas: true }) : isV3(w) ? S3.balance3(w, T, ctx) : balanceOf(w, T, ctx, x));
// ---- alas volantes: plantilla del anexo escalada
const F = {};
const tplOf = (T) => fromTemplate(T.tpl);
F.wing = (w, T) => {
  const t = tplOf(T), s = +w.wing.span / T.ref;
  Object.assign(w.wing, { root_chord: R(t.wing.root_chord * s), tip_chord: R(t.wing.tip_chord * s), sweep: R(t.wing.sweep * s), dihedral: t.wing.dihedral });
  return { s, ref: T.ref, t };
};
F.htail = (w, T) => {
  const t = tplOf(T), e = w.wing.elevons, b2 = +w.wing.span / 2, push = w.motor.mount === 'pusher';
  const Rp = push ? +w.motor.prop_d / 2 : 0, need = push ? (Rp + 8 + (+e.gap || 0.8) + 2) / b2 : 0;
  const start = Math.max(t.wing.elevons.start, need + 0.01);
  Object.assign(e, { on: true, start: Math.ceil(start * 100) / 100, end: t.wing.elevons.end, hinge: t.wing.elevons.hinge });
  return { need, start: e.start, Rp };
};
F.vtail = (w, T) => {
  const t = tplOf(T), s = +w.wing.span / T.ref, f = w.winglets;
  Object.assign(f, { height: R(t.winglets.height * s), root_chord: R(t.winglets.root_chord * s), tip_chord: R(t.winglets.tip_chord * s), sweep: R(t.winglets.sweep * s) });
  return { s, pct: t.winglets.height * s / +w.wing.span };
};
F.fuselage = (w, T) => {
  const t = tplOf(T), b = +w.wing.span, s = b / T.ref, E = electronics(T, +w.mass.target_g || t.mass.target_g * s * s, b), B = E.batt, p = w.pod;
  Object.assign(p, { length: R(Math.max(t.pod.length * s * (T.capsula || 1), B.len + 80 * (T.capsula || 1))), width: R(Math.max(t.pod.width * s, B.w + 10)), height: R(Math.max(t.pod.height * s, B.h + 12)) });
  if (T.capsula) p.length = Math.max(S3.bedMax(w, p.length, +p.width, +p.height), B.len + 40);      // más larga que antes, para que la batería pueda correrse; sin pasarse de la cama
  if (w.motor.mount === 'pusher' && E.prop_mm) w.motor.prop_d = E.prop_mm;
  return { s, E };
};
F.mass = (w, T, ctx) => {
  const b = +w.wing.span, S = planform(w).S_dm2, pm = printedMass(w, ctx);
  let M = T.load * S, E = null;
  for (let it = 0; it < 4; it++) { E = electronics(T, M, b); M = Math.max(T.load * S, pm.total + E.total); }
  Object.assign(w.mass, { target_g: R(M, 10), battery_g: E.batt.g, battery_len: E.batt.len, motor_g: E.motor_g + E.prop_g, servo_g: R(E.servo_g), rx_esc_g: R(E.rx_g + E.esc_g) });
  return { M, S, load: T.load, printed: pm, E, typical: T.load * S };
};
// la cápsula se coloca para que la batería quede donde hace falta para el CG (ayuda de equilibrado del anexo §5.5, simplificada)
F.cg = (w, T, ctx) => {
  const pf = planform(w), cg = pf.np - smOf(w) * pf.MAC, ms = w.mass, p = w.pod, pm = printedMass(w, ctx);
  const L = +p.length, push = w.motor.mount === 'pusher', Xn = +w.wing.x + (+w.motor.x_frac || 0.75) * +w.wing.root_chord;
  const e = w.wing.elevons, b2 = pf.b2, ys = Math.min((+e.start || 0.17) + 0.08, +e.end || 0.96) * b2;
  const cs = +w.wing.root_chord + (+w.wing.tip_chord - +w.wing.root_chord) * ys / b2, Xs = +w.wing.x + +w.wing.sweep * ys / b2 + ((+e.hinge || 0.78) - 0.12) * cs;
  const fin = w.winglets.on ? +w.wing.x + +w.wing.sweep + (+w.wing.tip_chord - +w.winglets.root_chord) + 0.5 * +w.winglets.root_chord : 0;
  const parts = [[pm.wing, pf.xLeMac + 0.42 * pf.MAC], [pm.fins || 0, fin], [pm.motor || 0, Xn], [push ? +ms.motor_g : 0, Xn + (+w.motor.len || 32) / 2], [2 * +ms.servo_g, Xs]];
  let M = +ms.battery_g, mx = 0;
  for (const [m, x] of parts) { M += m; mx += m * x; }
  const podW = pm.pod || 0, rx = +ms.rx_esc_g, mb = Math.max(1, +ms.battery_g);
  // batería en el centro de la cápsula: X_b = pod.x + L/2; la cápsula y el receptor van con ella
  const mAll = M + podW + rx, needCenter = (mAll * cg - mx) / (mb + podW + rx);       // centro común de batería + cápsula + receptor
  let x = needCenter - L / 2;
  const lo = +w.wing.x - (T.capsula ? 0.56 : 0.5) * L, hi = push ? Xn - 5 - L : +w.wing.x + 0.2 * +w.wing.root_chord;
  x = clamp(x, lo, Math.max(lo, hi));
  p.x = R(x);
  // T.espuma = [largo respecto de la impresa, dónde acaba (cuerdas de raíz desde el borde de ataque)]: la caja de foamboard, más corta y más atrás (enEspuma de tailless.js)
  if (T.espuma) p.foam = { dx: R(+w.wing.x + T.espuma[1] * +w.wing.root_chord - R(L * T.espuma[0]) - p.x), k: T.espuma[0] };
  const ballast = (needCenter - L / 2) < lo ? R(((mAll * cg - mx) - (mb + podW + rx) * (p.x + L / 2)) / ((p.x + 10) - cg)) : 0;
  return { cg, np: pf.np, MAC: pf.MAC, sm: smOf(w), x: p.x, ahead: +w.wing.x - p.x, ballast: Math.max(0, ballast) };
};

const CUT_KINDS = { classic: ['wing', 'htail', 'vtail', 'fuselage'], flying_wing: ['wing'] };
let cutMemo = { key: '', val: null };
function afSig(w, ctx) {
  if (!ctx || !ctx.getAf) return '';
  const ids = [w.wing.airfoil, w.wing.tip_airfoil, w.htail && w.htail.airfoil, w.vtail && w.vtail.airfoil].filter(Boolean);
  return ids.map((id) => { try { const r = ctx.getAf(id); return id + ':' + (r.up[10] || 0).toFixed(5) + (r.lo[30] || 0).toFixed(5); } catch { return id; } }).join('|');
}
function cutsDerive(w, ctx) {
  const ks = CUT_KINDS[kindOf(w)];
  const key = JSON.stringify([w.type, w.wing, w.htail, w.vtail, w.fuselage, w.print]) + afSig(w, ctx);
  if (!ctx || !ctx.getAf) return { cuts: clone(w.cuts), notes: [], bed: (w.print && w.print.bed) || [220, 220, 250] };   // sin formas de perfil: no se tocan
  if (cutMemo.key !== key) {
    const getAf = ctx.getAf;
    let r = null;
    if (getAf) { try { r = autoCuts(w, getAf); } catch (e) { r = null; } }
    cutMemo = { key, val: r ? r.cuts : null, notes: r ? r.notes : [] };
  }
  if (cutMemo.val) for (const k of ks) w.cuts[k] = cutMemo.val[k].slice();
  return { cuts: clone(w.cuts), notes: cutMemo.notes || [], bed: (w.print && w.print.bed) || [220, 220, 250] };
}

const ORDER = ['wing', 'fuselage', 'mass', 'cg', 'htail', 'vtail'];
const ORDER_FW = ['wing', 'vtail', 'fuselage', 'htail', 'mass', 'cg'];
function deriveOne(w, g, T, ctx) {
  if (g === 'cuts') return cutsDerive(w, ctx);
  const D = T.kind === 'flying_wing' ? F : C;
  return D[g] ? D[g](w, T, ctx) : null;
}

/* Valores de los grupos en AUTO. Función pura de las entradas (envergadura, perfiles, estructura, cama…) y de los grupos en MANUAL:
   no depende del valor actual de los grupos automáticos (se parte de semillas fijas), así que aplicarla dos veces da lo mismo.
   opts.only = lista de grupos a calcular como AUTO (por defecto, los que están en AUTO). → {vals: {ruta: valor}, info: {grupo: datos}} */
export let perfiles = null;                              // las formas de los perfiles de la página, para quien calcula sin tenerlas a mano (tengostart.js)
export function computeAuto(d, ctx = {}, opts = {}) {
  const A = assistOf(d);
  if (!A) return { vals: {}, info: {} };
  if (ctx.getAf) perfiles = ctx.getAf;
  const T = A.T, auto = opts.only ? Object.fromEntries(groupsOf(d).map((g) => [g, opts.only.includes(g)])) : A.auto;
  const w = clone(d), info = {};
  if (famOf(d) === 'modular') { const inf = S3.derive(w, T, { ...ctx, cuenta }, auto); return { vals: S3.valuesOf(w, S3.GROUPS3.filter((g) => auto[g])), info: inf, work: w }; }
  // semillas fijas para lo que está en AUTO
  if (T.kind === 'classic') {
    const b = +w.wing.span, S = b * b / T.AR;
    if (auto.wing) C.wing(w, T);
    if (auto.mass) w.mass.target_g = R(T.load * S / 1e4, 10);
    w.__auto = auto;
    if (auto.cg) w.wing.x = R((T.morro ? T.morro[1] : 0.75) * +w.wing.root_chord);
    if (auto.fuselage) w.fuselage.length = R(T.Lb * b, 5);
    if (auto.htail) Object.assign(w.htail, { root_chord: 100, tip_chord: 70, span: 300, sweep: 15, x: R(T.Lb * b - 110) });
    if (auto.vtail) Object.assign(w.vtail, { root_chord: 100, tip_chord: 70, height: 140, sweep: 40, x: R(T.Lb * b - 104) });
  } else {
    const t = tplOf(T), s = +w.wing.span / T.ref;
    if (auto.mass) Object.assign(w.mass, { target_g: R(t.mass.target_g * s * s, 10) });
    if (auto.cg) w.pod.x = R(+w.wing.x - (t.wing.x - t.pod.x) * s);
  }
  const order = T.kind === 'flying_wing' ? ORDER_FW : ORDER;
  // (los cortes van primero en cada vuelta: el peso impreso depende de ellos y así nada depende de los valores automáticos anteriores)
  // (con las medidas de ahora, si una vuelta no cambió nada ya está: la siguiente daría lo mismo)
  for (let it = 0, was = ''; it < 4; it++) { for (const g of ['cuts', ...order]) if (auto[g]) info[g] = deriveOne(w, g, T, ctx); if (T.pila) { const now = JSON.stringify(w); if (now === was) break; was = now; } }
  if (auto.cuts) info.cuts = deriveOne(w, 'cuts', T, ctx);
  const vals = {};
  for (const g of GROUPS) if (auto[g]) for (const p of fieldsOf(d, g)) { const v = getPath(w, p); if (v !== undefined) vals[p] = clone(v); }
  if (auto.fuselage && T.kind === 'classic') vals['fuselage.hatch.on'] = true;
  delete w.__auto; delete w.__xb;
  return { vals, info, work: w };
}

// pone en el diseño los valores calculados; devuelve las rutas que cambiaron
export function applyAuto(d, ctx = {}) {
  const A = assistOf(d);
  if (!A) return [];
  const { vals } = computeAuto(d, ctx), changed = [];
  for (const [p, v] of Object.entries(vals)) {
    if (!same(getPath(d, p), v)) { setPath(d, p, clone(v)); syncLegacy(d, p); changed.push(p); }   // (con lista de mandos, mueve el elevón)
  }
  if (+A.a.span !== +d.wing.span) A.a.span = +d.wing.span;
  return changed;
}
export function same(a, b) {
  if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) < 1e-6;
  return JSON.stringify(a) === JSON.stringify(b);
}
// valores actuales de los campos de todos los grupos (para saber qué cambió el usuario)
export function snapshot(d) {
  const out = {};
  for (const g of groupsOf(d)) for (const p of fieldsOf(d, g)) { const v = getPath(d, p); out[p] = v === undefined ? undefined : clone(v); }
  return out;
}
/* Detecta qué grupos en AUTO tocó el usuario: un campo distinto de la última vez Y distinto de lo que daría el cálculo
   (si coincide con el cálculo es que lo movió otra regla, p. ej. la flecha del ala volante al cambiar la envergadura). */
export function touchedGroups(d, base, ctx = {}) {
  const A = assistOf(d);
  if (!A || !base) return [];
  let rec = null;
  const out = [];
  for (const g of groupsOf(d)) {
    if (!A.auto[g]) continue;
    for (const p of fieldsOf(d, g)) {
      if (!(p in base) || same(getPath(d, p), base[p])) continue;
      if (!rec) rec = computeAuto(d, ctx).vals;
      if (p in rec && !same(getPath(d, p), rec[p])) { out.push(g); break; }
    }
  }
  return out;
}
// ¿wing.z coincide con «ala alta / media / baja»? → esa posición (los botones del paso 1 cambian la posición, no pasan el grupo a manual)
export function posFromZ(d) {
  if (isFW(d) || !d.fuselage || !d.fuselage.on) return null;
  const h = +d.fuselage.height, c = +d.wing.root_chord, z = +d.wing.z;
  if (famOf(d) === 'modular') { const T = d.assist && conMio(typeOf(d.assist.type), d.assist) || {}; for (const pos of ['high', 'mid', 'low', 'parasol']) if (Math.abs(S3.posZ3(d, pos, T) - z) < 0.6) return pos; return null; }
  for (const pos of ['high', 'mid', 'low']) if (Math.abs(posZ(pos, h, c) - z) < 0.6) return pos;
  return null;
}

// ------------------------------------------------------------------ diseño completo de un tipo (al pulsar «Elegir»)
function sparsFor(T, b, ct, tc, fw) {
  const cap = b <= 700 ? 4 : b <= 1150 ? 6 : b <= 1700 ? 8 : 10;
  const room = tc * ct * (fw ? 1 : 0.95) - 2 * 1.2 - 1;
  const d = [10, 8, 6, 5, 4, 3].find((v) => v <= cap && v <= room);
  if (d) return [{ pos: fw ? 0.27 : 0.28, d, ...(fw ? { end: 0.9 } : {}) }];
  return [{ pos: fw ? 0.27 : 0.28, d: 3, end: fw ? 0.75 : 0.8 }];
}
const nameOf = (T, b) => `${T.short} ${String(Math.round(b / 10) / 100).replace('.', ',')} m`;
// guarda en assist.pos la posición del ala si wing.z coincide con alta / media / baja (devuelve true si cambió)
export function syncPos(d) {
  const A = assistOf(d), pos = A ? posFromZ(d) : null;
  if (!pos || A.a.pos === pos) return false;
  A.a.pos = pos;
  return true;
}

export function makeDesign(typeId, span, opts = {}, ctx = {}) {
  const v = opts.v === undefined ? medidas(typeOf(typeId) || TYPES[0]) : opts.v, T = conMio(typeOf(typeId) || TYPES[0], { ...opts, v }), b = clamp(Math.round(+span || 1000), 150, 5000);
  if (T.v3) return makeDesign3(T, b, { ...opts, v }, ctx);
  const bed = Array.isArray(opts.bed) && opts.bed.length === 3 ? opts.bed.map(Number) : [220, 220, 250];
  const massIn = +opts.mass > 0 ? Math.round(+opts.mass) : null;
  let d;
  if (T.kind === 'flying_wing') {
    d = fromTemplate(T.tpl);
    const s = b / T.ref;
    d.wing.span = b;
    d.wing.joiner = { ...d.wing.joiner, len: R(d.wing.joiner.len * s, 5), d: b > 1000 ? 8 : b < 650 ? 4 : 6 };
    d.pod.x = R(+d.wing.x - (60 - (T.tpl === 'fw09' ? 10 : 20)) * s);
  } else {
    d = fromTemplate('trainer');
    const big = b > 1600;
    Object.assign(d.wing, {
      span: b, airfoil: T.airfoil, tip_airfoil: null, twist: T.twist, twist_auto: false,
      structure: { mode: 'shell', wall: 0.8, rib_spacing: 70, rib_t: 0.8, rib_stations: null },
      ailerons: { on: true, hinge: T.ail.hinge, start: T.ail.start, end: T.ail.end, gap: 0.8 },
    });
    Object.assign(d.htail, { on: true, airfoil: 'naca:0009', dihedral: 0, elevator: { on: true, hinge: T.elev, gap: 0.8 } });
    Object.assign(d.vtail, { on: true, airfoil: 'naca:0009', rudder: { on: true, hinge: T.rud, gap: 0.8 } });
    Object.assign(d.fuselage, { on: true, round: T.round, wall: 0.8, firewall: { on: true, pattern: big ? '19x25' : '16x19', shaft: 8 } });
  }
  d.name = nameOf(T, b);
  d.print = { ...d.print, bed, material: T.material, fit_diagonal: true };
  d.cuts = { wing: [], htail: [], vtail: [], fuselage: [], pod: [] };
  if (massIn) d.mass.target_g = massIn;
  d.assist = { type: T.id, ...(v ? { v } : {}), span: b, pos: T.pos || null, auto: { ...allAuto(true), mass: !massIn }, ...(opts.mio ? { mio: opts.mio } : {}) };
  // primero la forma, luego estructura de cola y largueros según el tamaño, y al final todo lo automático
  let r = computeAuto(d, ctx, { only: GROUPS.filter((g) => g !== 'cuts' && (g !== 'mass' || !massIn)) });
  for (const [p, v] of Object.entries(r.vals)) setPath(d, p, clone(v));
  const tcW = tcOf(d.wing.airfoil, ctx);
  d.wing.spars = sparsFor(T, b, +d.wing.tip_chord, tcW, T.kind === 'flying_wing');
  if (T.kind === 'classic') {
    for (const k of ['htail', 'vtail']) {
      d[k].structure = estCola(+d[k].root_chord, T);
    }
    d.htail.spars = +d.htail.root_chord >= 120 ? [{ pos: 0.25, d: 3 }] : [];
    if (T.cola) for (const [k, o] of Object.entries(colaFuerte(d, T))) Object.assign(d[k], o);
  } else {
    if (ctx.getAf) { try { const j = joinerInfo(d, ctx.getAf); if (j && j.len > j.len_max) d.wing.joiner.len = Math.max(40, Math.floor(j.len_max / 5) * 5); } catch { /* sin forma */ } }
  }
  // mandos como lista (anexo 3): si el diseño por defecto ya trae «controls», se actualizan los alerones
  if (Array.isArray(d.wing.controls)) {
    d.wing.controls = d.wing.controls.filter((c) => c && (T.kind === 'flying_wing' ? c.type === 'elevon' : c.type === 'aileron'));
    if (!d.wing.controls.length) delete d.wing.controls;
    else for (const c of d.wing.controls) { const src = T.kind === 'flying_wing' ? d.wing.elevons : d.wing.ailerons; Object.assign(c, { start: src.start, end: src.end, hinge: src.hinge }); }
  }
  r = computeAuto(d, ctx);
  for (const [p, v] of Object.entries(r.vals)) setPath(d, p, clone(v));
  return d;
}

// diseño completo de un tipo v3: primero las partes que lo definen y luego todo lo calculado
function makeDesign3(T, b, opts, ctx) {
  const bed = Array.isArray(opts.bed) && opts.bed.length === 3 ? opts.bed.map(Number) : [220, 220, 250], massIn = +opts.mass > 0 ? Math.round(+opts.mass) : null, big = b > 1500;
  const d = fromTemplate('trainer');
  d.name = nameOf(T, b);
  d.print = { ...d.print, bed, material: T.material || 'lwpla', fit_diagonal: true };
  d.cuts = { wing: [], htail: [], vtail: [], fuselage: [], pod: [] };
  if (massIn) d.mass.target_g = massIn;
  d.assist = { type: T.id, ...(opts.v ? { v: opts.v } : {}), span: b, pos: T.pos || 'high', form: T.wing_shape, auto: { ...Object.fromEntries(S3.GROUPS3.map((g) => [g, true])), mass: !massIn }, ...(opts.mio ? { mio: opts.mio } : {}) };
  const shell = (rib) => ({ mode: 'shell', wall: 0.8, rib_spacing: rib, rib_t: 0.8, rib_stations: null });
  Object.assign(d.wing, { span: b, airfoil: T.airfoil, tip_airfoil: null, twist: T.twist || 0, twist_auto: false, structure: shell(big ? 80 : 70), spars: [{ pos: 0.28, d: 5 }] });
  Object.assign(d.htail, { airfoil: 'naca:0009', dihedral: 0, spars: [], structure: { mode: 'solid', wall: 0.8, rib_spacing: 60, rib_t: 0.8, rib_stations: null } });
  Object.assign(d.vtail, { airfoil: 'naca:0009', structure: { mode: 'solid', wall: 0.8, rib_spacing: 60, rib_t: 0.8, rib_stations: null } });
  Object.assign(d.fuselage, { round: T.round || 0.6, wall: 0.8, firewall: { on: true, pattern: '16x19', shaft: 8 } });
  S3.setForm(d, T, T.wing_shape); S3.setFuselage(d, T, T.fuselage); S3.setEngines(d, T, T.engines); S3.setLayout(d, T, T.layout);
  S3.setTail(d, T, T.tail, T.fins); S3.setGear(d, T, T.gear); S3.setControls(d, T);
  if (T.twin) S3.setTwin(d, T, true);
  if (T.struts && !d.struts) d.struts = { on: true, chord: 14, t: 4, cabane: true, ...clone(T.struts) };
  if (T.paint) d.paint = clone(T.paint);
  // primera pasada para conocer los tamaños; con ellos se eligen largueros y colas huecas o macizas
  const w = clone(d); S3.derive(w, T, { ...ctx, cuenta }, { ...d.assist.auto, cuts: false });
  fitStructure(d, w, T, ctx);
  const calc = () => { for (const [p, v] of Object.entries(computeAuto(d, ctx).vals)) setPath(d, p, clone(v)); };
  calc();
  if (S3.fitSpars(d, ctx)) calc();
  S3.fitStruts(d, ctx); S3.fitControls(d, ctx);
  if (T.pila) for (let i = 0; i < 3; i++) { const a = JSON.stringify(d); calc(); if (JSON.stringify(d) === a) break; }      // (el peso cuenta varillas y servos: con los mandos ya en su sitio, otra vez, y así al abrirlo no cambia nada)
  return d;
}
// la cola: hueca si es grande; con T.cola (mm), de una sola línea de plástico y hueca también en las pequeñas (el peso de detrás cuenta doble)
const estCola = (cr, T, wall = T.cola) => ({ mode: cr >= (T.cola ? 45 : 80) ? 'shell' : 'solid', wall: T.cola && cr >= 45 ? wall : 0.8, rib_spacing: T.cola ? 45 : 60, rib_t: T.cola ? 0.6 : 0.8, rib_stations: null });
/* La cola fina tiene que aguantar el mando a fondo a la velocidad máxima: varilla de carbono en la horizontal (la que la lleva ella sola, si cabe) y, donde no hay varilla o no basta,
   pared de 0,6 a 1 mm. Cuenta a ojo (docs/avion/tests/cola_resiste.mjs la explica y la repite por su lado): LW-PLA con E = 1200 MPa y 8 MPa entre capas, sin ensayar.
   w = el avión ya con medidas. → {htail: {structure, spars}, vtail: {structure}} */
export function colaFuerte(w, T) {
  const S = geoStats(w).S_mm2 / 1e6, M = +w.mass.target_g, b = +w.wing.span, E = famOf(w) === 'modular' ? S3.electronics3(T, M, b, w) : electronics(T, M, b), rho = 1.225, two = S3.isTwin(w), out = {};
  const V = E.P ? 0.95 * Math.cbrt(2 * 0.6 * E.P / (rho * S * 0.035)) : 2.5 * Math.sqrt(2 * M / 1000 * 9.81 / (rho * S * 1.1)), Q = 0.5 * rho * V * V / 1e6;
  for (const k of ['htail', 'vtail']) {
    const s = w[k]; if (!isOn(w, k)) continue; const cr = +s.root_chord, ct = +s.tip_chord, L = k === 'htail' ? +s.span / 2 : +s.height, h = 0.09 * cr, y = L / 3 * (cr + 2 * ct) / (cr + ct), Mf = 1.1 * Q * L * (cr + ct) / 2 * 0.9 * y;
    const cabe = 0.0855 * (s.shape === 'elliptic' ? 0.55 * cr : ct) - 1.9, D = k === 'htail' && !isVTail(w) && !two ? [3, 4, 5, 6].filter((d) => d <= cabe) : [], lleva = (d) => 600 * Math.PI * d ** 3 / 32 >= Mf, d = D.find(lleva) || (cr >= 100 ? D[D.length - 1] : 0) || 0;
    const va = (t) => { const I = 2 * cr * t * (h / 2) ** 2 * 0.53, kc = d ? 110000 * Math.PI * d ** 4 / 64 : 0, sig = Mf * (1 - kc / (1200 * I + kc)) * (h / 2) / I, p = 0.65 * cr, R = cr * cr / (4 * h), ab = 0.904 * 1200 * (t / p) ** 2 * (p / 45 + 45 / p) ** 2 + 0.3 * 1200 * t / R; return (d && lleva(d)) || sig < Math.sqrt(Math.min(ab, 8) * 8); };
    const t = [T.cola, 0.6, 0.8].find(va) || 1; out[k] = { structure: estCola(cr, T, t), ...(k === 'htail' && !two ? { spars: d ? [{ pos: 0.25, d }] : [] } : {}) };
  }
  return out;
}
// largueros que caben en cada ala y colas huecas si son grandes (w = el mismo diseño ya con medidas)
export function fitStructure(d, w, T, ctx, kinds = ['wing', 'wing2', 'wing3', 'htail', 'vtail']) {
  const b = +w.wing.span, fuerte = T.cola ? colaFuerte(w, T) : {};
  for (const k of kinds) {
    if (!isOn(w, k) || !d[k]) continue;
    const s = w[k];
    if (k === 'vtail' || k === 'htail') {
      d[k].structure = estCola(+s.root_chord, T);
      if (k === 'htail') d.htail.spars = S3.isTwin(w) ? [+s.root_chord < 55 ? { pos: 0.25, d: 2, kind: 'rod' } : { pos: 0.25, d: +s.root_chord < 90 ? 3 : 4 }] : +s.span > 420 && !isVTail(w) ? [{ pos: 0.25, d: 3 }] : [];      // (dos cuerpos: un tubo entero de uno a otro)
      if (fuerte[k]) Object.assign(d[k], clone(fuerte[k]));
      continue;
    }
    const span = +s.span, tc = tcOf(s.airfoil, ctx), small = span < 0.55 * b, cap = span <= 700 ? 4 : span <= 1150 ? 6 : span <= 1700 ? 8 : 10, shape = s.shape || 'trap';
    const cEnd = shape === 'elliptic' ? 0.55 * +s.root_chord : +s.tip_chord, room = tc * 0.95 * cEnd - 2 * 1.2 - 1, dd = [10, 8, 6, 5, 4, 3].find((v) => v <= cap && v <= room) || 3;
    d[k].spars = [{ pos: 0.28, d: small ? Math.min(4, dd) : dd }];
    if (+s.root_chord > 260) d[k].spars.push({ pos: 0.55, d: Math.min(dd, 5) });
    if (k === 'wing' && S3.isTwin(w)) d.wing.spars = S3.twinSpars(w, ctx);
    d[k].structure = { ...(d[k].structure || {}), mode: +s.root_chord < 60 ? 'solid' : 'shell', wall: 0.8, rib_spacing: b > 1500 ? 80 : 70, rib_t: 0.8, rib_stations: null };
  }
}

/* «Armar por partes»: el mismo avión con UNA parte cambiada y todo lo automático vuelto a calcular → {d, groups, why}. No toca el original.
   Lo que el usuario puso a mano se respeta, salvo la propia parte que se cambia. */
export function guessType(d) {
  if (isFW(d)) return d.motor && d.motor.mount === 'none' ? 'fw_glider' : 'fw_zagi';
  const w = d.wing, AR = (+w.span) ** 2 / (+w.span * (+w.root_chord + +w.tip_chord) / 2), lam = +w.tip_chord / +w.root_chord;
  if (/0012|0015|0010/.test(w.airfoil)) return 'aero3d';
  if (AR > 9.6) return 'glider';
  if (AR > 8) return 'motoglider';
  if (+w.z < 0 && !/4412|1223/.test(w.airfoil)) return 'sport';
  return lam > 0.95 ? 'stol' : 'trainer';
}
export function ensureAssist(d) {
  if (!assistOf(d)) {                                      // diseño hecho sin asistente: se conserva su ala y se automatiza lo demás
    const T = typeOf(guessType(d));
    d.assist = { type: T.id, span: +d.wing.span, pos: posFromZ(d) || T.pos || 'high', auto: { ...allAuto(true), wing: false, mass: true } };
  }
  return assistOf(d);
}
const sparTight = (d, k, ctx) => { const s = d[k], tc = tcOf(s.airfoil, ctx), c = (s.shape === 'elliptic' ? 0.55 : 1) * +(s.shape === 'elliptic' ? s.root_chord : s.tip_chord); return (s.spars || []).some((sp) => tc * 0.95 * c < +sp.d + 1.9); };
export function variant(d0, part, val, ctx = {}) {
  const d = clone(d0), why = S3.partWhy(d, part, val);
  if (why) return { d: d0, groups: [], why };
  const A = ensureAssist(d), T = A.T;
  const groups = S3.applyPart(d, T, part, val);
  d.assist.auto = { ...A.auto, wing2: A.auto.wing2 ?? true, power: A.auto.power ?? true, gear: A.auto.gear ?? true };
  if (famOf(d) !== 'modular') {
    const calc = () => { for (const [p, v] of Object.entries(computeAuto(d, ctx).vals)) setPath(d, p, clone(v)); }; calc();
    if (part === 'bodies') {                                      // otra vez un cuerpo: la estructura y la electrónica de siempre de este tipo
      const o = makeDesign(T.id, +d.wing.span, { bed: d.print.bed, v: d.assist.v || 0 }, ctx); for (const k of ['wing', 'htail']) d[k].spars = o[k].spars; for (const k of ['wing', 'htail', 'vtail']) d[k].structure = o[k].structure;
      d.mass = { ...o.mass, target_g: d.mass.target_g }; d.fuselage.firewall = o.fuselage.firewall; for (const k of ['wing2', 'power', 'gear']) delete d.assist.auto[k]; delete d.tail; delete d.engines; calc();
    }
    return { d, groups, why: '' };
  }
  for (const g of S3.GROUPS3) if (!(g in d.assist.auto)) d.assist.auto[g] = true;
  for (const g of groups) d.assist.auto[g] = true;
  const calc = () => { for (const [p, v] of Object.entries(computeAuto(d, ctx).vals)) setPath(d, p, clone(v)); };
  calc();
  const fix = ['wing', 'wing2', 'wing3', 'htail'].filter((k) => isOn(d, k) && ((!isOn(d0, k) && k !== 'wing') || sparTight(d, k, ctx)));      // largueros a la medida de las superficies nuevas
  if (part === 'bodies' || (S3.isTwin(d) && part === 'fuselage')) for (const k of ['wing', 'htail', 'vtail']) if (!fix.includes(k)) fix.push(k);
  if (fix.length) { fitStructure(d, d, T, ctx, fix); calc(); }
  if (part === 'bodies') { if (S3.fitSpars(d, ctx)) calc(); S3.fitControls(d, ctx); }
  return { d, groups, why: '' };
}

// ------------------------------------------------------------------ tarjetas del asistente
export function spanWarning(b) {
  if (!(b > 0)) return { lvl: 'r', msg: 'Escribe la envergadura en milímetros (de punta a punta del ala).' };
  if (b < SPAN_MIN) return { lvl: 'y', msg: `Muy pequeño (menos de ${SPAN_MIN} mm): las piezas quedan finísimas para imprimir y vuela mal con viento. Mejor 600 mm o más.` };
  if (b > SPAN_MAX) return { lvl: 'y', msg: `Muy grande (más de ${SPAN_MAX} mm): muchísimas piezas y mucho peso. Usa largueros gruesos y revisa bien la resistencia.` };
  return null;
}
/* Lista de tipos con sus números para una envergadura (lo que muestra cada tarjeta). opts: {mass, bed}.
   Cada elemento: {id, name, icon, who, desc, kind, numbers:{…}, elec, warn:[…], plan:{…para el dibujo}} */
export function assistant(span, opts = {}, ctx = {}) {
  const b = Math.round(+span || 0), out = [];
  if (!(b >= 100 && b <= 6000)) return out;
  for (const T of TYPES) {
    const d = makeDesign(T.id, b, { ...opts }, ctx);
    out.push(summary(d, T, ctx));
  }
  return out;
}
// trozos que no caben en la cama ni de pie ni tumbados (misma regla que la vista previa) → nombres de las superficies
const FIT_NAME = { wing: 'el ala', htail: 'la cola', vtail: 'la deriva', fuselage: 'el cuerpo' };
export function notFitting(d, ctx = {}) {
  const bed = (d.print && d.print.bed) || [220, 220, 250], out = [], v3 = famOf(d) === 'modular';
  for (const k of v3 ? KINDS : CUT_KINDS[kindOf(d)]) {
    if (!isOn(d, k)) continue;
    const segs = segmentsOf(d, k);
    const bad = segs.some(([a, b], i) => {
      try { const dims = segmentBox(d, k, a, b, ctx.getAf).dims.slice(); dims[AXIS[k]] += tenonExtra(d, k, i, segs.length); return !fitsBed(dims, bed, AXIS[k]).ok; } catch { return false; }
    });
    if (bad && !(v3 && longSplit(d, k, ctx))) out.push(v3 ? kindLabel(d, k).toLowerCase() : FIT_NAME[k]);
  }
  return out;
}
/* Un trozo de ala con más cuerda de la que cabe (deltas) lo parte el servidor también a lo largo, con tabique y pasadores (interfaz_v3, S1).
   → nº de tiras si así cabe todo; 0 si no hace falta o no basta */
export const longSplit = S3.longSplit;
export function summary(d, T, ctx = {}) {
  const fw = T.kind === 'flying_wing', b = +d.wing.span, M = +d.mass.target_g;
  const S_dm2 = fw ? planform(d).S_dm2 : geoStats(d).S_dm2;
  const v3 = famOf(d) === 'modular', E = v3 ? S3.electronics3(T, M, b, d) : electronics(T, M, b), pm = v3 ? { total: S3.printedTotal(d, ctx) } : printedMass(d, ctx);
  const warn = [];
  const sw = spanWarning(b);
  if (sw) warn.push(sw.msg);
  if (+d.wing.tip_chord < (v3 ? 40 : 70) && d.wing.shape !== 'elliptic') warn.push(`Cuerda de punta pequeña (${R(+d.wing.tip_chord)} mm): ala muy fina para imprimir.`);
  if (M / S_dm2 > T.load * 1.5) warn.push(`Pesará más de lo típico (${T.load} g/dm²) por ser impreso: usa LW-PLA y paredes finas.`);
  if (ctx.getAf) { const nf = notFitting(d, ctx); if (nf.length) warn.push(`No cabe en tu impresora: ${nf.join(', ')} ${nf.length > 1 ? 'son más grandes' : 'es más grande'} que la cama aunque se corte.`); }
  const numbers = {
    chord: [+d.wing.root_chord, +d.wing.tip_chord], S_dm2, mass_g: M, load: M / S_dm2, printed_g: pm.total, AR: b * b / (S_dm2 * 1e4),
    length: fw ? (d.pod.on ? Math.max(+d.wing.x + +d.wing.root_chord, +d.wing.x + +d.wing.sweep + +d.wing.tip_chord) - Math.min(+d.pod.x, +d.wing.x) : +d.wing.sweep + +d.wing.tip_chord) : +d.fuselage.length,
    sweep_deg: Math.atan((+d.wing.sweep || 0) / (b / 2)) * 180 / Math.PI,
  };
  return { id: T.id, name: T.name, icon: T.icon, who: T.who, lvl: T.lvl, desc: T.desc, kind: T.kind, numbers, elec: E, elecText: v3 ? S3.elecText3(conServos(E, d)) : elecText(conServos(E, d)), warn, design: d, T };
}

// ------------------------------------------------------------------ panel «🧮 Cálculos»
const f0 = (v) => (Number.isFinite(v) ? Math.round(v).toLocaleString('es-ES') : '—');
const f1 = (v) => (Number.isFinite(v) ? (Math.round(v * 10) / 10).toLocaleString('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : '—');
const f2 = (v) => (Number.isFinite(v) ? (Math.round(v * 100) / 100).toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—');
const f3 = (v) => (Number.isFinite(v) ? (Math.round(v * 1000) / 1000).toLocaleString('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 }) : '—');
const dm2 = (mm2) => f2(mm2 / 1e4);
// la frase de la batería: la del avión que se está viendo (ctx.balance, plane.js) o, sin página, la de este diseño impreso
const balOf = (d, T, ctx) => (ctx.balance ? ctx.balance() : equilibrio(d, { getAf: ctx.getAf, T, pieces: isFW(d) ? buildPreview(d, ctx.getAf).pieces : null }));
function batText(d, T, ctx) { const s = decir(balOf(d, T, ctx)); return s ? s.text : ''; }
function allText(d, T, ctx) { const g = pesoVuelo(balOf(d, T, ctx)); return g ? ` Contado pieza a pieza, listo para volar pesa unos ${f0(g)} g.` : ''; }
/* Filas del panel: [{g, title, auto, now, rec, text, diff}] (now/rec = textos cortos; text = frase de dónde sale el número).
   Para un grupo en MANUAL, «rec» es lo que pondría el cálculo con el resto del diseño tal como está. */
export function explain(d, ctx = {}) {
  const A = assistOf(d);
  if (!A) return null;
  if (famOf(d) === 'modular') return explainModular(d, ctx, A);
  const T = A.T, fw = T.kind === 'flying_wing', rows = [];
  // recomendado de cada grupo en MANUAL: el cálculo de ESE grupo con el resto del diseño tal como está
  const rec = {}, info = {}, cur = computeAuto(d, ctx);
  for (const g of GROUPS) {
    if (A.auto[g]) { rec[g] = null; info[g] = cur.info[g]; continue; }
    const r = computeAuto(d, ctx, { only: [g] });
    rec[g] = r.vals; info[g] = r.info[g];
  }
  const recVal = (g, p) => (rec[g] ? rec[g][p] : getPath(d, p));
  const diffOf = (g) => !A.auto[g] && fieldsOf(d, g).some((p) => !same(getPath(d, p), recVal(g, p)));
  const push = (g, title, now, recTxt, text, extra = {}) => rows.push({ g, label: LABEL[kindOf(d)][g], title, auto: !!A.auto[g], now, rec: recTxt, text, diff: diffOf(g), ...extra });
  const b = +d.wing.span;
  if (!fw) {
    const s = geoStats(d), iw = info.wing || {};
    const cr = recVal('wing', 'wing.root_chord'), ct = recVal('wing', 'wing.tip_chord');
    push('wing', `Ala ${dm2(s.S_mm2)} dm²`, `cuerdas ${f0(+d.wing.root_chord)} / ${f0(+d.wing.tip_chord)} mm`, `${f0(cr)} / ${f0(ct)} mm`,
      `${T.noun[0].toUpperCase() + T.noun.slice(1)} usa un alargamiento de ${String(T.AR).replace('.', ',')} (lo largo y fino que es el ala). Superficie = envergadura² ÷ ${String(T.AR).replace('.', ',')} = ${f0(b)}² ÷ ${String(T.AR).replace('.', ',')} = ${dm2(b * b / T.AR)} dm². La punta mide ${String(T.lam).replace('.', ',')} veces la raíz${T.dih ? `, y lleva ${T.dih}° de diedro para que se enderece solo` : ''}.`);
    push('wing', `Cuerda media (MAC) ${f0(s.MAC)} mm`, `CG a ${f0(s.cg_from_le)} mm del borde de ataque`, '28 % de la MAC',
      `La MAC es el ancho «promedio» del ala: (2/3) × raíz × (1 + λ + λ²) ÷ (1 + λ). El centro de gravedad va entre el 25 y el 33 % de la MAC (aquí el 28 %): ${f0(s.cg_from_le)} mm detrás del borde de ataque de la raíz.`, { info: true });
    if (d.htail.on && s.Sh_mm2) {
      const ih = info.htail || C.htail(clone(d), T);
      push('htail', `Cola horizontal ${dm2(s.Sh_mm2)} dm²`, `Vh ${f2(s.Vh)}`, `${dm2(ih.Sh)} dm² (Vh ${f2(T.Vh)})`,
        `Para que el avión sea estable, la cola debe ser ~${f2(T.Vh)} × (ala × cuerda media) ÷ brazo de cola = ${f2(T.Vh)} × ${dm2(ih.S)} dm² × ${f0(ih.MAC)} mm ÷ ${f0(ih.lh)} mm = ${dm2(ih.Sh)} dm². El brazo (de la cola al ala) sale de la regla (largo ÷ envergadura − 0,25) × envergadura ≈ ${f0(ih.lh0)} mm y se ajusta a donde acaba el cuerpo. Forma: alargamiento 4 y punta 0,7 × raíz.`);
    }
    if (d.vtail.on && s.Sv_mm2) {
      const iv = info.vtail || C.vtail(clone(d), T);
      push('vtail', `Deriva ${dm2(s.Sv_mm2)} dm²`, `Vv ${f3(s.Vv)}`, `${dm2(iv.Sv)} dm² (Vv ${f3(T.Vv)})`,
        `La deriva mantiene el morro recto: ${f3(T.Vv)} × ala × envergadura ÷ brazo = ${f3(T.Vv)} × ${dm2(iv.S)} dm² × ${f0(iv.b)} mm ÷ ${f0(iv.lv)} mm = ${dm2(iv.Sv)} dm². Alto = √(1,6 × superficie) = ${f0(iv.height)} mm.`);
    }
    if (d.fuselage.on) {
      const ifu = info.fuselage || C.fuselage(clone(d), T);
      push('fuselage', `Fuselaje ${f0(+d.fuselage.length)} mm`, `${f0(+d.fuselage.width)} × ${f0(+d.fuselage.height)} mm`, `${f0(recVal('fuselage', 'fuselage.length'))} mm · ${f0(recVal('fuselage', 'fuselage.width'))} × ${f0(recVal('fuselage', 'fuselage.height'))} mm`,
        `Largo = ${String(T.Lb).replace('.', ',')} × envergadura (lo típico para ${T.noun}). Ancho y alto ≈ ${f0(T.fusW * 100)}–${f0(T.fusH * 100)} % de la envergadura, y como mínimo lo que pide la batería (${ifu.E.batt.w} × ${ifu.E.batt.h} × ${ifu.E.batt.len} mm). La tapa de la batería va justo delante del ala.`);
    }
    const ic = info.cg || C.cg(clone(d), T, ctx);
    const batTxt = batText(d, T, ctx);
    push('cg', `Ala a ${f0(+d.wing.x)} mm del morro`, `CG a ${f0(s.cg_x)} mm del morro`, `${f0(recVal('cg', 'wing.x'))} mm`,
      `El ala se coloca para que el brazo de cola sea ≈ (largo ÷ envergadura − 0,25) × envergadura = ${f0((T.Lb - 0.25) * b)} mm${ic.x > ic.xRule + 2 ? `, con el morro ${f0(ic.x - ic.xRule)} mm más largo porque la cola impresa pesa` : ''}. Motor delante ≈ ${f0(ic.motor)} g, batería ≈ ${f0(ic.batt)} g. ${batTxt} Ala ${({ high: 'alta', mid: 'media', low: 'baja' })[A.a.pos || T.pos] || ''}: altura ${f0(+d.wing.z)} mm.`);
  } else {
    const pf = planform(d), iw = info.wing || F.wing(clone(d), T);
    push('wing', `Ala ${f2(pf.S_dm2)} dm²`, `cuerdas ${f0(+d.wing.root_chord)} / ${f0(+d.wing.tip_chord)} mm`, `${f0(recVal('wing', 'wing.root_chord'))} / ${f0(recVal('wing', 'wing.tip_chord'))} mm`,
      `Es la forma probada de un ala volante de ${f2(iw.ref / 1000)} m, llevada a tu envergadura (× ${f2(b / T.ref)}): mantiene las proporciones, el alargamiento ${f1(pf.AR)} y la flecha de ${f1(pf.phiLE)}°.`);
    const cg = pf.np - smOf(d) * pf.MAC;
    push('cg', `CG a ${f0(cg - +d.wing.x)} mm del borde de ataque`, `cápsula asoma ${f0(+d.wing.x - +d.pod.x)} mm`, `${f0(+d.wing.x - recVal('cg', 'pod.x'))} mm`,
      `En un ala volante el CG va un ${f0(smOf(d) * 100)} % de la MAC (${f0(pf.MAC)} mm) por delante del punto neutro (${f0(pf.np - +d.wing.x)} mm del borde de ataque). La cápsula se coloca para que la batería quede ahí. ${batText(d, T, ctx)}`);
    const ie = info.htail || F.htail(clone(d), T);
    push('htail', `Elevones desde el ${f0(+d.wing.elevons.start * 100)} %`, `bisagra al ${f0(+d.wing.elevons.hinge * 100)} %`, `desde el ${f0(recVal('htail', 'wing.elevons.start') * 100)} %`,
      d.motor.mount === 'pusher' ? `Empiezan fuera de la hélice: (radio ${f0(ie.Rp)} + 8 + holgura + 2) ÷ semiala = ${f0(ie.need * 100)} %. El último ~22 % de la cuerda se mueve.` : 'Sin motor: empiezan cerca del centro. El último ~20 % de la cuerda se mueve.');
    if (d.winglets.on) push('vtail', `Derivas de ${f0(+d.winglets.height)} mm`, `cuerdas ${f0(+d.winglets.root_chord)} / ${f0(+d.winglets.tip_chord)} mm`, `${f0(recVal('vtail', 'winglets.height'))} mm`,
      `Alto ≈ ${f0(100 * +d.winglets.height / b)} % de la envergadura (lo normal: 8–12 %), escaladas de la plantilla.`);
    if (d.pod.on) {
      const ifu = info.fuselage || F.fuselage(clone(d), T);
      push('fuselage', `Cápsula ${f0(+d.pod.length)} × ${f0(+d.pod.width)} mm`, d.motor.mount === 'pusher' ? `hélice ${f0(+d.motor.prop_d)} mm` : 'sin motor', `${f0(recVal('fuselage', 'pod.length'))} × ${f0(recVal('fuselage', 'pod.width'))} mm`,
        `Cabe la batería (${ifu.E.batt.w} × ${ifu.E.batt.h} × ${ifu.E.batt.len} mm) con sitio para el receptor.${d.motor.mount === 'pusher' ? ` Hélice ≈ ${f2(T.prop)} × envergadura.` : ''}`);
    }
  }
  const im = info.mass || (fw ? F.mass(clone(d), T, ctx) : C.mass(clone(d), T, ctx));
  const S = fw ? planform(d).S_dm2 : geoStats(d).S_dm2;
  push('mass', `Peso ≈ ${f0(+d.mass.target_g)} g`, `carga alar ${f1(+d.mass.target_g / S)} g/dm²`, `${f0(recVal('mass', 'mass.target_g'))} g`,
    [`Para elegir medidas se cuenta con unos ${f0(im.printed.total)} g de piezas (${({ pla: 'PLA', lwpla: 'LW-PLA', petg: 'PETG' })[d.print.material] || d.print.material}) + equipo ≈ ${f0(im.E.total)} g. Lo típico para ${T.noun} son ${T.load} g/dm² (${f0(im.typical)} g)${im.M > im.typical * 1.05 ? '; impreso pesa algo más' : ''}.`, allText(d, T, ctx)].join(''));
  rows.push({ g: 'elec', label: 'Electrónica', title: 'Electrónica sugerida', auto: true, now: elecText(conServos(im.E, d, ctx)), rec: '', text: im.E.P ? `Orientativa: potencia ≈ peso × ${T.wkg} W/kg, batería para ~${T.minutes} min, servos según el peso.` : 'Sin motor: sólo receptor, batería pequeña y 2 servos.', diff: false, info: true });
  const ic = info.cuts || cutsDerive(clone(d), ctx);
  const nc = CUT_KINDS[kindOf(d)].map((k) => (d.cuts[k] || []).length);
  push('cuts', `Cortes para tu cama ${(d.print.bed || []).join(' × ')}`, `ala en ${nc[0] + 1} trozos por lado${!fw && d.fuselage.on ? ` · fuselaje en ${nc[3] + 1}` : ''}`, rec.cuts ? `ala en ${(rec.cuts['cuts.wing'] || []).length + 1} por lado` : '',
    `Se reparten cortes iguales para que cada trozo quepa de pie en tu impresora (con la espiga de la junta).${ic.notes && ic.notes.length ? ' ' + ic.notes.join(' ') : ''}`);
  return { type: T, rows };
}

// ---- lo mismo para los aviones por partes (sizing3.js): frases cortas, un renglón por grupo que exista en este avión
const pl = (n, a, b) => `${n} ${n === 1 ? a : b}`;
const LAY_NAME = { conventional: 'un ala y cola', biplane: 'biplano', triplane: 'triplano', canard: 'canard', tandem: 'tándem', tailless: 'sin cola' };
function explainModular(d, ctx, A) {
  const T = A.T, rows = [], cur = computeAuto(d, ctx), G = S3.GROUPS3, L = S3.LABEL3, st = geoStats(d), b = +d.wing.span, lay = layoutOf(d), W = cur.work;
  const rec = {}, info = {};
  for (const g of G) { if (A.auto[g]) { info[g] = cur.info[g]; continue; } const r = computeAuto(d, ctx, { only: [g] }); rec[g] = r.vals; info[g] = r.info[g]; }
  const val = (p) => { const g = groupOfPath(d, p); return g && rec[g] && p in rec[g] ? rec[g][p] : getPath(d, p); };
  const diffOf = (g) => !A.auto[g] && Object.entries(rec[g] || {}).some(([p, v]) => !same(getPath(d, p), v));
  const push = (g, title, now, recTxt, text, extra = {}) => rows.push({ g, label: L[g], title, auto: !!A.auto[g], now, rec: recTxt, text, diff: diffOf(g), ...extra });
  const B = S3.balance3(W, T, ctx), E = B.E, iw = info.wing || {}, F = S3.FORMS[S3.formIdOf(d, T)] || {};
  push('wing', `Ala ${dm2(st.S_mm2)} dm²${lay === 'conventional' || lay === 'canard' || lay === 'tailless' ? '' : ' (sumando todas)'}`, `cuerdas ${f0(+d.wing.root_chord)} / ${f0(+d.wing.tip_chord)} mm`, `${f0(val('wing.root_chord'))} / ${f0(val('wing.tip_chord'))} mm`,
    `Forma «${(F.name || 'trapecial').toLowerCase()}» con alargamiento ${f1(iw.AR || st.AR)}: superficie = envergadura² ÷ alargamiento, y de ahí sale la cuerda. ${Math.abs(+d.wing.dihedral) > 0.4 ? `Diedro de ${f1(+d.wing.dihedral)}°${(d.wing.panels || []).length ? ' en el primer tramo' : ''} para que se enderece solo.` : ''}`);
  if (isOn(d, 'wing2')) {
    const w2 = d.wing2, gap = +w2.z - +d.wing.z, dx = +w2.x - +d.wing.x, c = +d.wing.root_chord;
    push('wing2', `${kindLabel(d, 'wing2')}: ${f0(+w2.span)} mm`, lay === 'canard' ? `volumen ${f2(st.vc)}` : lay === 'tandem' ? `${f0(dx)} mm detrás` : `separación ${f0(Math.abs(gap))} mm`, `${f0(val('wing2.span'))} mm`,
      lay === 'canard' ? `La alita se dimensiona como una cola: superficie × distancia ÷ (ala × cuerda media) = ${f2(st.vc)} (bien entre 0,2 y 0,6). Entra en pérdida antes que el ala grande, y el morro baja solo.`
        : lay === 'tandem' ? 'Dos alas casi iguales repartidas delante y detrás: el centro de gravedad cae entre las dos.'
          : `Las alas van separadas ${f2(Math.abs(gap) / c)} cuerdas (con menos de 0,7 se estorban) y la de arriba ${Math.abs(dx) < 3 ? 'justo encima' : `${f0(Math.abs(dx))} mm ${dx < 0 ? 'más adelante' : 'más atrás'}`} (decalaje).`);
  }
  if (isOn(d, 'htail') && st.Vh != null) push('htail', `${kindLabel(d, 'htail')} ${dm2(st.Sh_mm2)} dm²`, `Vh ${f2(st.Vh)}`, `Vh ${f2((info.htail || {}).Vh || T.Vh)}`,
    `Para volar estable: cola × brazo ÷ (ala × cuerda media) ≈ ${f2((info.htail || {}).Vh || T.Vh)}. Tu brazo mide ${f0(st.lh)} mm.${isVTail(d) ? ` En V a ${f0(+d.tail.vangle)}° hace a la vez de estabilizador y de deriva: activa la mezcla «cola en V» en la emisora.` : ''}`);
  if (isOn(d, 'vtail') && st.Vv != null) push('vtail', `${kindLabel(d, 'vtail')} de ${f0(+d.vtail.height)} mm`, `Vv ${f3(st.Vv)}`, `Vv ${f3((info.vtail || {}).Vv || T.Vv)}`,
    `Mantiene el morro recto: deriva × brazo ÷ (ala × envergadura) ≈ ${f3((info.vtail || {}).Vv || T.Vv)}.${(info.vtail || {}).n === 2 ? ' La superficie se reparte entre las dos.' : ''}`);
  if (d.fuselage.on) push('fuselage', `Fuselaje ${f0(+d.fuselage.length)} mm`, `${f0(+d.fuselage.width)} × ${f0(+d.fuselage.height)} mm`, `${f0(val('fuselage.length'))} mm · ${f0(val('fuselage.width'))} × ${f0(val('fuselage.height'))} mm`,
    `«${(catalog.fuselages[d.fuselage.kind] || {}).name || 'Clásico'}», con sus proporciones típicas, y como mínimo lo que pide la batería (${E.batt.w} × ${E.batt.h} × ${E.batt.len} mm)${E.edf && E.lay === 'edf' ? ` y la turbina de ${E.edf.d} mm` : ''}. La tapa y la cabina esquivan el ala y los montantes.`);
  if (E.nm) push('power', `${E.nm > 1 ? `${E.nm} motores` : 'Motor'} · ${f0(E.P)} W`, E.edf ? `turbina ${f0((d.engines || {}).edf_d)} mm` : `hélice ${f0((d.engines || {}).prop_d)} mm`, E.edf ? `${E.edf.d} mm` : `${f0(val('engines.prop_d'))} mm`,
    E.edf ? `Turbina con empuje de ≈ ${f0(E.edf.T * E.nm)} g para un avión de ${f0(+d.mass.target_g)} g (${f2(E.edf.T * E.nm / +d.mass.target_g)} de empuje/peso).` : `Unos ${f0(E.P / Math.max(1, +d.mass.target_g) * 1000)} W por kilo. La hélice deja hueco con el cuerpo, el suelo y las otras hélices.`);
  if (d.gear && d.gear.kind !== 'none') push('gear', `Tren: ${((catalog.gears[d.gear.kind] || {}).name || d.gear.kind).toLowerCase()}`, st.prop_clearance != null ? `hélice a ${f0(st.prop_clearance)} mm del suelo` : 'listo', '',
    ({ tricycle: 'Las ruedas grandes van un poco detrás del CG: así se apoya en el morro y no se sienta de cola.', taildragger: 'Las ruedas van delante del CG (12–18 % de la cuerda media): si estuvieran muy cerca, volcaría de morro.', skid: 'Una quilla bajo la panza protege el cuerpo al aterrizar en el pasto.', floats: 'Cada flotador desplaza casi el peso del avión entero, con el escalón justo detrás del CG para despegarse del agua.', hull: 'El casco flota solo; los flotadores de punta evitan que se incline.' })[d.gear.kind] || '');
  const bt = batText(d, T, ctx);
  push('cg', `CG a ${f0(st.cg_x)} mm del morro`, `ala a ${f0(+d.wing.x)} mm`, `${f0(val('wing.x'))} mm`, `El ala se coloca para que el avión quede en equilibrio con la batería en un sitio cómodo. Punto neutro a ${f0(st.np_x)} mm: el CG va un ${f0(st.static_margin * 100)} % de la cuerda media por delante. ${bt}`, { ballast: B.ballast + B.aft });
  const im = info.mass;
  if (im) push('mass', `Peso ≈ ${f0(+d.mass.target_g)} g`, `carga alar ${f1(st.loading)} g/dm²`, `${f0(val('mass.target_g'))} g`, [`Para elegir medidas se cuenta con unos ${f0(im.printed)} g de piezas (${({ pla: 'PLA', lwpla: 'LW-PLA', petg: 'PETG' })[d.print.material] || d.print.material}) + tubos y alambre ≈ ${f0(im.hardware)} g + equipo ≈ ${f0(im.E.total)} g.`, allText(d, T, ctx)].join(''));
  rows.push({ g: 'elec', label: 'Electrónica', title: 'Electrónica sugerida', auto: true, now: S3.elecText3(conServos(E, d, ctx)), rec: '', text: E.nm ? `Orientativa: batería para ~${E.minutes} min de vuelo.` : 'Sin motor: receptor, servos y una batería que además hace de contrapeso.', diff: false, info: true });
  const ic = info.cuts || {}, ls = ['wing', 'wing2', 'wing3', 'htail', 'vtail'].map((k) => S3.longSplit(d, k, ctx)).filter(Boolean);
  push('cuts', `Cortes para tu cama ${(d.print.bed || []).join(' × ')}`, `ala en ${pl(segmentsOf(d, 'wing').length, 'trozo', 'trozos')} por lado${d.fuselage.on ? ` · fuselaje en ${segmentsOf(d, 'fuselage').length}` : ''}`, rec.cuts ? `ala en ${(rec.cuts['cuts.wing'] || []).length + 1} por lado` : '',
    `Se reparten para que cada trozo quepa de pie.${ls.length ? ' Alguno es más ancho que la cama: se parte también a lo largo, con pasadores.' : ''}${ic.notes && ic.notes.length ? ' ' + ic.notes.join(' ') : ''}`);
  return { type: T, rows, layout: LAY_NAME[lay], balance: B };
}
