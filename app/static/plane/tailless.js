// Taller de aviones RC — ala volante (sin cola): planta con quiebro, punto neutro, CG y margen estático, torsión de Panknin,
// Reynolds, derivas, largueros en flecha, unión central, ayuda de equilibrado y avisos para principiantes.
// Contrato: plane_spec_flyingwing.md §2, §5, §8 y §9 (mismas fórmulas que el servidor). Sin DOM ni three.js: se prueba con node.
// Unidades: mm, grados, gramos. Coordenadas como la base: X hacia la cola, Y envergadura (+ = derecha), Z arriba.
import { zAt, blendRes, CM0_PUB, RE_MIN } from './airfoil.js?v=2';
import { controlIssues, controlsOf } from './controls.js?v=1';
import { sparLine, sparThrough } from './mandos.js?v=1';

const D2R = Math.PI / 180, R2D = 180 / Math.PI;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const num = (v, d = 0) => (Number.isFinite(+v) && v !== null && v !== '' ? +v : d);

export const isFW = (d) => !!d && d.type === 'flying_wing';
export const SM_DEFAULT = 0.10;
export const smOf = (d) => clamp(num(d && d.tailless && d.tailless.static_margin, SM_DEFAULT), -0.5, 0.6);
export const clOf = (d) => clamp(num(d && d.tailless && d.tailless.cl_design, 0.2), 0.01, 2);

// ------------------------------------------------------------------ planta de la semiala (con quiebro opcional, §2.1)
// El quiebro sólo se usa con ala volante (al volver a «clásico» la página lo apaga).
export function kinkOf(d) {
  const w = d && d.wing, k = w && w.kink;
  if (!isFW(d) || !k || !k.on) return null;
  const b2 = num(w.span) / 2, y = num(k.y), c = num(k.chord), s = num(k.sweep);
  if (!(y > 0 && y < b2 - 20 && c > 0)) return null;
  return { y, c, s };
}
// cuerda y X del borde de ataque en la estación y (mm desde el centro, 0…span/2)
export function wingChord(d, y) {
  const w = d.wing, b2 = num(w.span) / 2, cr = num(w.root_chord), ct = num(w.tip_chord), k = kinkOf(d);
  if (!k) return cr + (ct - cr) * clamp(y / b2, 0, 1);
  if (y <= k.y) return cr + (k.c - cr) * clamp(y / k.y, 0, 1);
  return k.c + (ct - k.c) * clamp((y - k.y) / (b2 - k.y), 0, 1);
}
export function wingXle(d, y) {
  const w = d.wing, b2 = num(w.span) / 2, sw = num(w.sweep), x = num(w.x), k = kinkOf(d);
  if (!k) return x + sw * clamp(y / b2, 0, 1);
  if (y <= k.y) return x + k.s * clamp(y / k.y, 0, 1);
  return x + k.s + (sw - k.s) * clamp((y - k.y) / (b2 - k.y), 0, 1);
}

// §5.1: superficie, MAC, punto neutro (= 25 % de la MAC en su sitio real, con la flecha) y ángulos
export function planform(d) {
  const w = d.wing, b = num(w.span), b2 = b / 2, cr = num(w.root_chord), ct = num(w.tip_chord), sw = num(w.sweep), x = num(w.x);
  const k = kinkOf(d);
  const panels = k ? [[0, k.y, cr, k.c, 0, k.s], [k.y, b2, k.c, ct, k.s, sw]] : [[0, b2, cr, ct, 0, sw]];
  let sS = 0, sMac = 0, sY = 0, sX = 0;
  for (const [y0, y1, a, c, s0, s1] of panels) {
    const s = y1 - y0, Si = s * (a + c) / 2, MACi = (2 / 3) * (a * a + a * c + c * c) / (a + c), f = (a + 2 * c) / (3 * (a + c));
    const yi = y0 + s * f, xle = x + s0 + (s1 - s0) * f, xac = xle + MACi / 4;
    sS += Si; sMac += Si * MACi; sY += Si * yi; sX += Si * xac;
  }
  const S = 2 * sS, MAC = sMac / sS, np = sX / sS;
  return {
    S, S_dm2: S / 1e4, MAC, yMAC: sY / sS, np, xLeMac: np - MAC / 4, lam: ct / cr, AR: b * b / S, b2,
    phiLE: Math.atan(sw / b2) * R2D, phi25: Math.atan((sw + 0.25 * (ct - cr)) / b2) * R2D, kink: k,
  };
}

// §5.2: CG recomendado para un margen estático (fracción de la MAC)
export function cgFor(pf, sm) { return pf.np - sm * pf.MAC; }
export function smLevel(sm) {
  if (!(sm > 0)) return 'r';
  if (sm < 0.03 || sm > 0.18) return 'r';
  if (sm < 0.06 || sm > 0.12) return 'y';
  return 'g';
}

// ------------------------------------------------------------------ §5.3 torsión de Panknin (fórmula exacta, K1 sin redondear)
export function panknin({ lam, AR, phi25, cmR, cmT, a0R, a0T, CL, SM }) {
  const k1 = 0.25 * (3 + 2 * lam + lam * lam) / (1 + lam + lam * lam), k2 = 1 - k1;
  const cmMean = k1 * cmR + k2 * cmT;
  if (!(phi25 >= 5)) return { k1, k2, cm_mean: cmMean, alpha_total: null, alpha_geo: null, straight: true };
  const at = (cmMean - CL * SM) / (1.4e-5 * AR ** 1.43 * phi25);
  return { k1, k2, cm_mean: cmMean, alpha_total: at, alpha_geo: at - (a0R - a0T), straight: false };
}

// datos aerodinámicos de un perfil: {alpha0, cm0 (calculado), cm0_pub, re_min, cm (el que se usa), src 'publ'|'calc', approx}
export function aeroPick(id, a) {
  a = a || {};
  const pub = CM0_PUB[id] ?? (Number.isFinite(a.cm0_pub) ? a.cm0_pub : null);
  const cm = pub ?? (Number.isFinite(a.cm0) ? a.cm0 : 0);
  return {
    alpha0: Number.isFinite(a.alpha0) ? a.alpha0 : 0, cm0: Number.isFinite(a.cm0) ? a.cm0 : null, cm0_pub: pub,
    re_min: RE_MIN[id] ?? (Number.isFinite(a.re_min) ? a.re_min : null), cm, src: pub != null ? 'publ' : 'calc', approx: !!a.approx,
  };
}

// torsión sugerida (redondeada a 0,1° y limitada a [−8, +2]); null si el ala es recta (φ25 < 5°)
export function suggestTwist(d, aeroOf) {
  const pf = planform(d), w = d.wing;
  const R = aeroPick(w.airfoil, aeroOf(w.airfoil)), T = aeroPick(w.tip_airfoil || w.airfoil, aeroOf(w.tip_airfoil || w.airfoil));
  const p = panknin({ lam: pf.lam, AR: pf.AR, phi25: pf.phi25, cmR: R.cm, cmT: T.cm, a0R: R.alpha0, a0T: T.alpha0, CL: clOf(d), SM: smOf(d) });
  if (p.alpha_geo == null) return { ...p, twist: null, clamped: false, R, T, pf };
  const v = clamp(p.alpha_geo, -8, 2);
  return { ...p, twist: Math.round(v * 10) / 10, clamped: v !== p.alpha_geo, R, T, pf };
}

// ------------------------------------------------------------------ perfil local (mezcla raíz → punta) y espesor relativo
function resAtY(d, y, getAf) {
  const w = d.wing, b2 = num(w.span) / 2, r = getAf(w.airfoil), tip = w.tip_airfoil;
  if (!tip || tip === w.airfoil) return r;
  return blendRes(r, getAf(tip), clamp(y / b2, 0, 1));
}
const relT = (res, f) => zAt(res, f, 'up') - zAt(res, f, 'lo');

// §2.4: largueros (un tubo por semiala de Y = 1 a y_end) y comprobación de que caben
export function sparInfo(d, getAf) {
  const w = d.wing, b2 = num(w.span) / 2, wall = num(w.structure && w.structure.wall, 1.2), tdh = Math.tan(num(w.dihedral) * D2R);
  const k = kinkOf(d);
  return (w.spars || []).map((sp) => {
    const pos = num(sp.pos, 0.28), dd = num(sp.d, 6), end = clamp(num(sp.end, 1), 0.05, 1), yEnd = end * b2;
    if (sp.line === 'straight') {                                // recto: X constante (mandos.js)
      const y = sparLine(d, 'wing', sp, getAf).y, thr = sparThrough(d, 'wing', sp);
      return { pos, d: dd, end: y / b2, y_end: y, g: 0, lam_deg: 0, len_each: (thr ? 2 * y : y) * Math.sqrt(1 + tdh * tdh), fits: y >= 15, y_bad: y >= 15 ? null : 0, t_min: dd + 2 * wall + 1, straight: true, through: thr };
    }
    const X0 = wingXle(d, 0) + pos * wingChord(d, 0), X1 = wingXle(d, yEnd) + pos * wingChord(d, yEnd);
    const g = (X1 - X0) / yEnd, len = (yEnd - 1) * Math.sqrt(1 + g * g + tdh * tdh);
    const checkAt = [yEnd].concat(k && k.y < yEnd ? [k.y] : []);
    let fits = true, yBad = null, tMin = Infinity;
    for (const y of checkAt) {
      const th = relT(resAtY(d, y, getAf), pos) * wingChord(d, y);
      tMin = Math.min(tMin, th);
      if (th < dd + 2 * wall + 1) { fits = false; yBad = y; }
    }
    return { pos, d: dd, end, y_end: yEnd, g, lam_deg: Math.atan(g) * R2D, len_each: len, fits, y_bad: yBad, t_min: tMin };
  });
}

// §2.4: largo máximo de la unión central recta
export function joinerInfo(d, getAf) {
  const w = d.wing, j = w.joiner;
  if (!j || !j.on) return null;
  if ((w.spars || []).some((s) => s.line === 'straight' && Math.abs(num(s.pos, 0.28) - num(j.pos, 0.45)) * num(w.root_chord) < (num(s.d, 6) + num(j.d, 6)) / 2 + 2.4)) return null;      // el larguero recto ya cruza por ahí
  const b2 = num(w.span) / 2, cr = num(w.root_chord), x = num(w.x), z = num(w.z), wall = num(w.structure && w.structure.wall, 1.2);
  const tdh = Math.tan(num(w.dihedral) * D2R), pj = num(j.pos, 0.45), dj = num(j.d, 6), len = num(j.len, 200);
  const r0 = getAf(w.airfoil), Xj = x + pj * cr, Zj = z + zAt(r0, pj, 'mid') * cr;
  let yCross = Infinity, dSp = 0;
  for (const s of sparInfo(d, getAf)) {
    const Xs0 = x + s.pos * cr;
    if (Xj > Xs0 && s.g > 1e-9) {
      const yc = (Xj - Xs0) / s.g - (s.d + dj) / 2 - 2;
      if (yc < yCross) { yCross = yc; dSp = s.d; }
    }
  }
  let yFit = 0;
  for (let y = 0; y <= b2; y += 1) {
    const c = wingChord(d, y), f = (Xj - wingXle(d, y)) / c, res = resAtY(d, y, getAf);
    if (!(f >= 0.12 && f <= 0.65)) break;
    const T = relT(res, f) * c, Zm = z + y * tdh + zAt(res, f, 'mid') * c;
    if (T < dj + 2 * wall + 1 || Math.abs(Zj - Zm) + dj / 2 + wall > T / 2) break;
    yFit = y;
  }
  const lenMax = Math.max(0, 2 * Math.min(yFit, yCross));
  return { pos: pj, d: dj, len, len_max: lenMax, y_fit: yFit, y_cross: yCross, d_spar: dSp, x: Xj, z: Zj, too_long: len > lenMax + 1e-6 };
}

// ------------------------------------------------------------------ motor empujador (§2.5), cápsula (§2.3) y derivas (§2.2, §5.6)
export function motorInfo(d) {
  const m = d.motor || {}, w = d.wing;
  if (!isFW(d) || m.mount !== 'pusher') return null;
  const Xn = num(w.x) + num(m.x_frac, 0.75) * num(w.root_chord), R = num(m.prop_d, 127) / 2;
  return { Xn, Xp: Xn + num(m.len, 32), R, notchY: R + 8 };
}
/* El ala volante de foamboard: misma ala, pero su caja de batería va donde dice pod.foam = {dx: mm hacia atrás respecto de la impresa, k: largo respecto de la impresa}. Lo pone el
   asistente: la espuma pesa la mitad y, con la batería donde la impresa, el morro cae. Sin eso, d tal cual; y sobre un avión ya pasado, nada. = en_espuma de aircraft_fw.py */
export function enEspuma(d) {
  const p = d && d.pod, q = p && p.foam; if (!isFW(d) || !p.on || !q || typeof q !== 'object') return d;
  const { foam: _, ...r } = p, dx = Math.min(500, Math.max(-500, num(q.dx))), k = Math.min(2, Math.max(0.3, num(q.k, 1)));
  return { ...d, pod: { ...r, x: Math.round((num(p.x) + dx) * 10) / 10, length: Math.max(20, Math.round(num(p.length) * k)) } };
}
export function podZb(d, getAf) {
  const p = d.pod || {}, w = d.wing;
  if (p.z != null && Number.isFinite(+p.z)) return +p.z;
  return num(w.z) + zlMin(getAf(w.airfoil)) * num(w.root_chord) + num(w.structure && w.structure.wall, 1.0);
}
// mínimo del intradós (cuerda 1): el del .dat original si el servidor lo mandó (res.zl_min), si no el del perfil remuestreado
export function zlMin(res) {
  if (res && Number.isFinite(res.zl_min)) return res.zl_min;
  let zl = Infinity;
  for (const v of res.lo) if (v < zl) zl = v;
  return zl;
}
export function podK(u) {
  if (u < 0.25) return 0.3 + 0.7 * Math.sin(Math.PI / 2 * u / 0.25);
  if (u <= 0.75) return 1;
  return 1 - 0.5 * (u - 0.75) / 0.25;
}
export function finsInfo(d, pf) {
  const f = d.winglets;
  if (!isFW(d) || !f || !f.on) return null;
  const w = d.wing, h = num(f.height), cr = num(f.root_chord), ct = num(f.tip_chord), lam = ct / cr;
  const Sf = h * (cr + ct) / 2, MACf = (2 / 3) * cr * (1 + lam + lam * lam) / (1 + lam), zf = h * (1 + 2 * lam) / (3 * (1 + lam));
  const xOff = f.x_off == null || !Number.isFinite(+f.x_off) ? num(w.tip_chord) - cr : +f.x_off;
  const X0 = num(w.x) + num(w.sweep) + xOff, Xac = X0 + num(f.sweep) * zf / h + MACf / 4;
  return { S_each: Sf, area_ratio: 2 * Sf / pf.S, vv: 2 * Sf * (Xac - pf.np) / (pf.S * num(w.span)), X0, x_off: xOff, mac: MACf };
}
// tramo efectivo de los elevones (mismas reglas que el servidor: fuera del quiebro y a ≥ 3 mm de la deriva).
// Con la lista wing.controls (anexo 3), como fw_elevons del servidor: lo que cubren sus elevones / alerones / flaperones (o, si no hay,
// los demás mandos traseros); bisagra y holgura del que llega más lejos; sin cuerda constante. Sin lista: wing.elevons.
export function elevonSpan(d) {
  const b2 = num(d.wing.span) / 2, cl = Array.isArray(d.wing.controls) ? controlsOf(d).filter((c) => c.type !== 'spoiler') : null;
  let e = d.wing.elevons;
  if (cl) {
    const el = cl.filter((c) => c.type === 'elevon' || c.type === 'aileron' || c.type === 'flaperon'), L = el.length ? el : cl;
    const far = L.length ? L.reduce((m, c) => (c.end > m.end ? c : m), L[0]) : null;
    e = far ? { on: true, start: Math.min(...L.map((c) => c.start)), end: Math.max(...L.map((c) => c.end)), hinge: far.hinge, gap: far.gap, chord_mm: null } : null;
  }
  if (!e || !e.on) return null;
  let s = clamp(num(e.start, 0.17), 0, 1), en = clamp(num(e.end, 0.96), 0, 1);
  const k = kinkOf(d);
  if (k) s = Math.max(s, k.y / b2);
  if (d.winglets && d.winglets.on) en = Math.min(en, 1 - 3 / b2);
  s = Math.max(0, Math.min(s, en - 0.05));
  return { start: s, end: en, sa: s * b2, sb: en * b2, hinge: num(e.hinge, 0.78), gap: num(e.gap, 0.8), chord_mm: e.chord_mm != null && Number.isFinite(+e.chord_mm) && +e.chord_mm > 0 ? +e.chord_mm : null };
}

// ------------------------------------------------------------------ §5.4 Reynolds
export function reynolds(d, pf) {
  const m = num(d.mass && d.mass.target_g) / 1000, CL = clOf(d), S = pf.S / 1e6;
  if (!(m > 0 && S > 0)) return { v: null, re_root: null, re_tip: null };
  const v = Math.sqrt(2 * m * 9.81 / (1.225 * S * CL));
  return { v, re_root: v * num(d.wing.root_chord) / 1000 / 1.5e-5, re_tip: v * num(d.wing.tip_chord) / 1000 / 1.5e-5 };
}

// ------------------------------------------------------------------ §5.6 datos de vuelo del ala volante + §9 avisos
const fmtN = (v, dec = 0) => (Number.isFinite(v) ? v.toLocaleString('es-ES', { minimumFractionDigits: dec, maximumFractionDigits: dec }) : '—');
const fmtA = (v) => (Number.isFinite(v) ? (v > 0 ? '+' : v < 0 ? '−' : '') + fmtN(Math.abs(v), 1) : '—');

export function fwStats(d, { aeroOf, getAf }) {
  const w = d.wing, pf = planform(d), SM = smOf(d), CL = clOf(d), b2 = pf.b2;
  const cg = cgFor(pf, SM), tw = suggestTwist(d, aeroOf), re = reynolds(d, pf);
  const fins = finsInfo(d, pf), el = elevonSpan(d), mot = motorInfo(d);
  const spars = sparInfo(d, getAf), joiner = joinerInfo(d, getAf);
  const loading = num(d.mass && d.mass.target_g) / pf.S_dm2;
  let chordFrac = null, spanFrac = null;
  if (el) {
    const ym = (el.sa + el.sb) / 2;
    chordFrac = el.chord_mm ? el.chord_mm / wingChord(d, ym) : 1 - el.hinge;
    spanFrac = el.end - el.start;
  }
  const out = {
    type: 'flying_wing', S_dm2: pf.S_dm2, AR: pf.AR, taper: pf.lam, mac: pf.MAC, y_mac: pf.yMAC, x_le_mac: pf.xLeMac, np_x: pf.np,
    cg_x: cg, cg_from_le: cg - num(w.x), cg_pct_mac: 25 - 100 * SM, static_margin: SM, sweep_le_deg: pf.phiLE, sweep_c4_deg: pf.phi25,
    wing_loading: loading, v_cruise: re.v, re_root: re.re_root, re_tip: re.re_tip, cl_design: CL,
    panknin: {
      k1: tw.k1, k2: tw.k2, cm_root: tw.R.cm, cm_tip: tw.T.cm, cm_src_root: tw.R.src, cm_src_tip: tw.T.src, a0_root: tw.R.alpha0, a0_tip: tw.T.alpha0,
      cm_mean: tw.cm_mean, alpha_total: tw.alpha_total, alpha_geo: tw.alpha_geo, twist_suggested: tw.twist, clamped: tw.clamped, straight: tw.straight,
      approx: tw.R.approx || tw.T.approx,
    },
    fins: fins ? { area_ratio: fins.area_ratio, vv: fins.vv, S_each: fins.S_each } : null,
    elevons: el ? { chord_frac: chordFrac, span_frac: spanFrac, start: el.start, end: el.end } : null,
    spars: spars.map((s) => ({ len_each: s.len_each, fits: s.fits, d: s.d, pos: s.pos, lam_deg: s.lam_deg, y_bad: s.y_bad, t_min: s.t_min, ...(s.straight ? { straight: true, through: s.through, y_end: s.y_end } : {}) })),
    joiner: joiner ? { len_max: joiner.len_max, len: joiner.len, too_long: joiner.too_long } : null,
    motor: mot, Vh: null, Vv: null, warnings: [],
  };
  // ---- avisos (§9): {id, lvl 'r'|'y'|'i', msg}
  const W = out.warnings, add = (id, lvl, msg) => W.push({ id, lvl, msg });
  const cmM = tw.cm_mean, tws = num(w.twist), p25 = pf.phi25, ag = tw.alpha_geo;
  if (SM <= 0) add('W1', 'r', '¡Inestable! El CG está detrás del punto neutro: el ala no se podrá controlar. Adelanta el CG.');
  else if (SM < 0.03) add('W2', 'r', 'CG muy atrás: muy sensible. Para empezar usa un margen del 10 %.');
  else if (SM > 0.18) add('W3', 'y', 'CG muy adelante: volará «pesada» y necesitará elevones arriba. Prueba 8–12 %.');
  if (cmM < -0.02) add('W4', 'y', `Este perfil hace picar el morro (Cm0 = ${fmtN(cmM, 3)}). En un ala volante usa un perfil «reflex» de la lista.`);
  if (p25 < 15 && cmM < -0.01 && tws > -1) add('W5', 'r', 'Poca flecha + perfil normal + sin torsión: no se puede equilibrar. Usa perfil reflex, o más flecha (≥ 20°) y torsión.');
  if (p25 < 5 && cmM < CL * SM - 0.005) add('W6', 'r', `Ala recta («tablón»): necesita un perfil con reflex fuerte (Cm0 ≈ +${fmtN(CL * SM, 3)}). El elegido tiene ${fmtN(cmM, 3)}.`);
  if (ag != null && tws - ag > 2) add('W7', 'y', `Poca torsión (recomendado ${fmtA(ag)}°): tendrás que subir un poco los elevones.`);
  if (ag != null && tws - ag < -2) add('W7b', 'y', `Demasiada torsión (recomendado ${fmtA(ag)}°): más resistencia y elevones abajo.`);
  if (tws > 0 && p25 >= 5) add('W8', 'r', 'Torsión positiva en un ala en flecha: la punta entrará en pérdida primero. Usa torsión negativa (lavado).');
  if (pf.lam < 0.35) add('W9', 'y', 'Puntas muy estrechas: entran en pérdida antes. Usa λ ≥ 0,4 o más torsión.');
  if (p25 > 35) add('W10', 'y', 'Mucha flecha: más difícil de controlar a baja velocidad. Para empezar, 15–25°.');
  else if (p25 > 20) add('W10', 'i', 'Bastante flecha: algo más difícil de controlar a baja velocidad. Para empezar, 15–25° va muy bien.');
  if (el) {
    if (chordFrac < 0.15) add('W11', 'r', 'Elevones pequeños: poco control. Usa una cuerda del 20–25 %.');
    else if (chordFrac < 0.18) add('W11', 'y', 'Elevones algo pequeños: poco control. Usa una cuerda del 20–25 %.');
    else if (chordFrac > 0.32) add('W11', 'r', 'Elevones muy grandes: muy sensible. Usa una cuerda del 20–25 %.');
    else if (chordFrac > 0.28) add('W11', 'y', 'Elevones algo grandes: muy sensible. Usa una cuerda del 20–25 %.');
    if (spanFrac < 0.4) add('W11', 'r', 'Elevones cortos: poco control. Hazlos llegar de la cápsula hasta cerca de la punta.');
    else if (spanFrac < 0.5) add('W11', 'y', 'Elevones algo cortos: poco control al alabear.');
    if (mot && el.sa < mot.R + 8 + el.gap + 2) add('W12', 'r', 'La hélice tocaría los elevones: empieza los elevones más afuera.');
  } else add('W11', 'r', 'Sin elevones el ala volante no se puede controlar: actívalos.');
  if (!fins && p25 < 25) add('W13', 'y', 'Sin derivas y con poca flecha le falta estabilidad de dirección: activa las derivas.');
  if (fins) {
    const ar = fins.area_ratio * 100;
    if (ar < 4) add('W14', p25 < 25 ? 'r' : 'y', `Derivas pequeñas (${fmtN(ar, 1)} % del ala): poca estabilidad de dirección. Usa 6–12 %.`);
    else if (ar < 6) add('W14', 'y', `Derivas algo pequeñas (${fmtN(ar, 1)} % del ala). Lo normal es 6–12 %.`);
    else if (ar > 16) add('W14', 'y', `Derivas grandes (${fmtN(ar, 1)} % del ala): más peso y resistencia. Lo normal es 6–12 %.`);
    else if (ar > 12) add('W14', 'y', `Derivas algo grandes (${fmtN(ar, 1)} % del ala). Lo normal es 6–12 %.`);
  }
  if (loading > 45) add('W15', 'y', 'Muy cargada: el lanzamiento a mano será difícil. Aligera o agranda el ala.');
  const reChk = [[tw.R, re.re_root, w.airfoil], [tw.T, re.re_tip, w.tip_airfoil || w.airfoil]];
  for (const [A, r, id] of reChk) {
    if (A.re_min && r && r < A.re_min) add('W16', 'y', `El perfil ${id} trabaja mejor por encima de Re ${fmtN(A.re_min)}; aquí ~${fmtN(Math.round(r / 1000) * 1000)}. Usa más cuerda o un perfil para Re bajo.`);
  }
  for (const s of spars) if (!s.fits) add('W17', 'r', `El larguero de ${fmtN(s.d, 1)} mm no cabe en ${fmtN(s.y_bad)} mm: acórtalo (hasta dónde llega) o usa uno más fino.`);
  if (joiner && joiner.too_long) add('W18', 'r', `La unión central es demasiado larga: máximo ${fmtN(joiner.len_max)} mm.`);
  if (num(w.dihedral) > 3 && p25 > 15) add('W19', 'i', 'La flecha ya da estabilidad lateral; con diedro extra puede balancearse. Prueba 0–2°.');
  const pod = d.pod;
  if (mot && pod && pod.on && num(pod.x) + num(pod.length) > mot.Xn - 5) add('W20', 'r', 'La cápsula llega al motor: acórtala o muévela hacia delante.');
  if (tw.clamped) add('W21', 'y', `La fórmula pide ${fmtA(ag)}°: demasiado. Usa un perfil con más reflex, más flecha o menos margen.`);
  if (tw.R.src === 'calc' || tw.T.src === 'calc') add('W22', 'i', 'Cm0 estimado: la torsión sugerida es aproximada (±2–3°).');
  for (const c of controlIssues(d)) add(c.id, c.lvl, c.msg);      // anexo 3: flap en ala volante (C1), mandos solapados (C2), mal puestos (C3)
  const order = { r: 0, y: 1, i: 2 };
  W.sort((a, b) => order[a.lvl] - order[b.lvl]);
  return out;
}

// ------------------------------------------------------------------ §5.5 ayuda de equilibrado
// pieces: [{mass_g, centroid:[x,y,z]} | {mass_g, box:{min,max}}]. Devuelve {mode, x_b, from_le, ballast_g, sm_result, items, ...}
export function balance(d, pieces, st, servos = null, tubes = true, rods = []) {      // tubes: false si las piezas ya los llevan (foamboard); rods: varillas de las bisagras
  const w = d.wing, m = d.mass || {}, b2 = num(w.span) / 2, cr = num(w.root_chord), x = num(w.x);
  const items = [];
  let sm = 0, smx = 0;
  const add = (name, g, X) => { if (g > 0 && Number.isFinite(X)) { items.push({ name, g, x: X }); sm += g; smx += g * X; } };
  let pg = 0, pgx = 0;
  for (const p of pieces || []) {
    const g = num(p.mass_g);
    const cx = Array.isArray(p.centroid) ? +p.centroid[0] : p.box ? (p.box.min[0] + p.box.max[0]) / 2
      : Array.isArray(p.bbox) && p.bbox.length === 2 ? (+p.bbox[0][0] + +p.bbox[1][0]) / 2 : NaN;
    if (g > 0 && Number.isFinite(cx)) { pg += g; pgx += g * cx; }
  }
  if (pg > 0) add('Piezas impresas', pg, pgx / pg);
  const tube = (D) => (D <= 4 ? 0.0010 * D * D : 0.00155 * Math.PI / 4 * (D * D - (D - 2) * (D - 2)));       // g/mm (como sizing3.js)
  if (tubes) for (const [i, q] of (w.spars || []).entries()) if (q.line === 'straight') { const y = num(((st && st.spars) || [])[i]?.y_end, b2); add('Tubos', 2 * y * tube(num(q.d)), num(w.x) + num(q.pos, 0.28) * num(w.root_chord)); } else { const L = b2 * num(q.end, 1), t = Math.hypot(1, num(w.sweep) / b2); add('Tubos', 2 * L * t * tube(num(q.d)), wingXle(d, L / 2) + num(q.pos, 0.28) * wingChord(d, L / 2)); }
  if (tubes) for (const [g, X] of rods) add('Tubos', g, X);
  const mot = motorInfo(d);
  if (mot) add('Motor', num(m.motor_g), mot.Xn + num(d.motor.len, 32) / 2);
  const el = elevonSpan(d);
  if (servos) for (const [g, X] of servos) add('Servos', g, X);          // puestos en «Servos y mandos»: cada uno en su sitio, como en aircraft_fw.balance
  else if (el) {
    const ys = Math.min(el.start + 0.08, el.end) * b2, c = wingChord(d, ys);
    const hinge = el.chord_mm ? 1 - el.chord_mm / c : el.hinge;
    add('2 servos', 2 * num(m.servo_g), wingXle(d, ys) + (hinge - 0.12) * c);
  }
  const pod = d.pod && d.pod.on ? d.pod : null;
  add('Receptor y variador', num(m.rx_esc_g), pod ? num(pod.x) + 0.5 * num(pod.length) : x + 0.4 * cr);
  const mb = num(m.battery_g), Lb = num(m.battery_len, 60), M = sm + mb, Xcg = st.cg_x;
  const Xmin = pod ? num(pod.x) + 0.15 * num(pod.length) : x + 0.10 * cr, Xmax = pod ? num(pod.x) + 0.85 * num(pod.length) : x + 0.55 * cr;
  const res = { items, total_g: M, others_g: sm, battery_g: mb, x_min: Xmin, x_max: Xmax, cg_x: Xcg };
  if (!(mb > 0)) return { ...res, mode: 'nobat' };
  const Xb = (M * Xcg - smx) / mb;
  res.x_b = Xb; res.from_le = Xb - x;
  if (Xb >= Xmin + Lb / 2 && Xb <= Xmax - Lb / 2) return { ...res, mode: 'ok' };
  if (Xb < Xmin + Lb / 2) {
    const Xbf = Xmin + Lb / 2, Xl = pod ? num(pod.x) + 10 : x + 5;
    const ml = (M * Xcg - smx - mb * Xbf) / (Xl - Xcg);
    return { ...res, mode: 'nose', x_b: Xbf, from_le: Xbf - x, ballast_g: Math.max(0, ml), ballast_x: Xl };
  }
  const Xbb = Xmax - Lb / 2, cgr = (smx + mb * Xbb) / M;
  return { ...res, mode: 'tail', x_b: Xbb, from_le: Xbb - x, cg_result: cgr, sm_result: (st.np_x - cgr) / st.mac };
}
