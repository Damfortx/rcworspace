// Taller de aviones RC — dónde va cada servo de este avión, sin preguntar al servidor. La misma cuenta en Python: mech3d/aircraft_servos.py (si cambias una, cambia la otra).
// Los sitios salen de «Servos y mandos» (radio_links.auto_radio), guardados por tipo en data/equipo.json como fracciones: [w ala | t cola | f fuselaje, mando, X, Y, Z, tamaño, lados, desde qué peso (los grandes)].
// X: en ala y cola, fracción de su cuerda media; en el fuselaje, cuerdas del ala por detrás de su borde delantero. Sin DOM. mm y g.
import { isFW, isOn, surf, fuseDims, xleAt, chordAt, surfPoint, sectionRes, wingKinds, roleOf, isVTail, twinFins, clamp } from './geom.js?v=3';
import { zAt } from './airfoil.js?v=2';
import { planOf } from './aero.js?v=1';
import { boomLayout, hold, useAf } from './bodygeo.js?v=1';
import { catalog } from './catalog.js?v=1';
import { twinY } from './twin.js?v=1';

const sup = (ctl) => ctl.split('.')[0];
const lados = (k, d) => (k === 'htail' ? isVTail(d) : twinFins(d));
/* los renglones de este avión: los de su tipo y, donde se le cambió algo (otra ala con alerones, otra cola), lo normal. [[…fila, cuántos lados]] */
export function filas(d, foam) {
  const a = d.assist || {}, T = (a.v >= 2 && (catalog.equipo2 || {})[a.type]) || (catalog.equipo || {})[a.type], M = +d.mass.target_g, L = T ? T[foam ? 'f' : 'p'].map((r) => (r[7] && M < r[7] ? [...r.slice(0, 5), '9g_metal', r[6]] : r)) : [], out = [];
  for (const k of wingKinds(d)) {
    const c = d[k].controls, n = isFW(d) ? 1 : Array.isArray(c) ? c.length : (d[k].ailerons || {}).on ? 1 : 0, q = L.filter((r) => sup(r[1]) === k), can = roleOf(d, k) === 'canard';
    for (let i = 0; i < n; i++) { const r = q[i] && (q[i][0] === 'f') === can ? q[i] : can ? ['f', `${k}.c${i}.R`, -0.6, 0, 0.5, '9g'] : ['w', `${k}.c${i}.R`, foam ? 0.54 : 0.38, 0.7, 0, '9g']; out.push([...r.slice(0, 6), r[0] === 'f' ? 1 : 2]); }
  }
  if (isFW(d)) return out;
  const tubos = boomLayout(d).length > 0, turbina = ((d.engines || {}).layout || '') === 'edf';
  for (const [k, c] of [['htail', 'elevator'], ['vtail', 'rudder']]) {
    if (!isOn(d, k) || !(d[k][c] || {}).on) continue; const dos = lados(k, d), nr = (r) => (r[0] === 'f' ? 1 : r[6] || (dos ? 2 : 1)), q = L.filter((r) => sup(r[1]) === k), n = q.reduce((a, r) => a + nr(r), 0);
    // (la fila del tipo vale si pone tantos servos como mandos hay; los dos reactores llevan uno por mitad: con la turbina en medio no pasa el alambre que las uniría)
    if (q.length && (q[0][0] === 't' || !tubos) && (n === (dos ? 2 : 1) || (k === 'htail' && n === 2 && turbina))) { for (const r of q) out.push([...r.slice(0, 6), nr(r)]); continue; }
    const m = tubos || (dos && k === 'vtail' && !twinY(d)) ? 't' : 'f'; for (let i = 0; i < (m === 'f' && dos ? 2 : 1); i++) out.push([m, `${k}.${c}.${i ? 'L' : 'R'}`, m === 't' ? 0.45 : 0.47, m === 't' ? 0.5 : (k === 'htail' && !i ? 7.8 : -7.7), 0.45, m === 't' ? '5g' : '9g', m === 't' && dos ? 2 : 1]);
  }
  return out;
}
/* los que tienen que ser grandes (17 o 40 g): cuántos y de qué tamaño, para «Qué comprar» */
export const grandes = (d, foam) => hold(d, () => { const L = Array.isArray(((d.assist || {}).mio || {}).s) ? [] : filas(d, foam).filter((f) => /^(17g|std)$/.test(f[5])); return { n: L.reduce((a, f) => a + f[6], 0), tipo: L.some((f) => f[5] === 'std') ? 'std' : '17g' }; });
/* cuántos servos lleva de verdad: lo que dicen «Qué comprar» y «Electrónica» */
export const cuantosServos = (d, foam = false) => hold(d, () => filas(d, foam).reduce((a, f) => a + f[6], 0));
const VARILLA = (L) => { const c = L > 230, D = c ? (L <= 330 ? 2 : L <= 640 ? 3 : 4) : 1.5; return Math.PI * D * D / 4 * L * (c ? 1.6e-3 : 7.85e-3) + (c ? 0.8 : 0); };
const PESO = { '3.7g': 3.7, '5g': 5, '9g': 9, '9g_metal': 13.5, '12g': 12.5, '17g': 17, std: 40, '8mm': 8 };           // (data/servos.json)
const OREJA = { '3.7g': 14, '5g': 13.5, '9g': 16, '9g_metal': 16, '12g': 16.5, '17g': 20, std: 27, '8mm': 12 }, AIRE = 3;  // medio largo con orejas, y el aire que se deja hasta la batería
const suelto = (f) => f[0] === 'f' && sup(f[1]) !== 'wing2' && sup(f[1]) !== 'wing3';
const enFus = (d, f) => +d.wing.x + f[2] * +d.wing.root_chord;
const medio = (d, F) => { const L = F.filter(suelto); return L.length ? L.reduce((a, f) => a + enFus(d, f), 0) / L.length : null; };
/* lo que pesa un servo en la cuenta, esté puesto o no: el de «Electrónica» (servo_g), salvo los pequeños del ala en un avión grande y los de 17 o 40 g */
const propioS = (d) => Array.isArray(((d.assist || {}).mio || {}).s);
export const pesoServo = (d, servo_g, m, tipo) => (m !== 'f' && /^(3|5)/.test(tipo) && +d.mass.target_g > 650 ? Math.min(servo_g, 7.5) : !propioS(d) && PESO[tipo] > 1.4 * servo_g ? PESO[tipo] : servo_g);
/* sólo X y peso: [{f (fila), n, g, x, x0, xc (mando), libre}]. o = {foam, servo_g, x, x0 (centro de los del fuselaje: dónde están y dónde deben ir; los dos se corren juntos)} */
function sitios(d, o) {
  const F = filas(d, o.foam), c = medio(d, F);
  return F.map((f) => {
    const [m, ctl, r, , , tipo, n] = f, P = planOf(d, sup(ctl)), libre = suelto(f), t0 = m === 'f' ? enFus(d, f) : P.xle + r * P.mac, x0 = libre && o.x0 != null ? t0 + o.x0 - c : t0;
    return { f, n, m, ctl, tipo, libre, g: pesoServo(d, o.servo_g, m, tipo), x0, x: libre && o.x != null ? t0 + o.x - c : x0, xc: P.xle + 0.72 * P.mac };
  });
}
/* [[g, x]…] de servos, varillas y cuernos, para equilibrio(): la misma forma que radio.masses() */
export function masasServos(d, o) {
  return hold(d, () => { const out = []; for (const s of sitios(d, o)) { out.push([s.n * s.g, s.x], [s.n * 1.3, s.xc]); if (s.m === 'f') out.push([VARILLA(Math.abs(s.xc - s.x)), (s.x + s.xc) / 2]); } return out; });
}
/* «Servos y mandos» los puso solo y nadie los ha movido (radio.auto): la cuenta es la misma que antes de ponerlos, y así hay UNA cifra de peso y de plomo. Al moverlos a mano, radiolab.js quita la marca */
export const solos = (d) => typeof (d.radio || {}).auto === 'string' && !!d.radio.auto;
/* movidos a mano: cada uno donde quedó (L = radio.masses()), con el mismo peso que sin poner. Mientras el servidor no contesta sólo se sabe dónde van los servos: varillas y cuernos, los de la tabla */
export function masasPuestas(d, o, L) {
  const S = ((L.puestos || {}).servos || (d.radio || {}).servos || []).filter((s) => s && s.pos), fw = isFW(d), out = L.map(([g, x], i) => [i < S.length ? (fw ? o.servo_g : pesoServo(d, o.servo_g, s0(S[i].mount), S[i].type)) : g, x]);
  if (!L.puestos && !fw) hold(d, () => { for (const s of sitios(d, o)) { out.push([s.n * 1.3, s.xc]); if (s.m === 'f') out.push([VARILLA(Math.abs(s.xc - s.x)), (s.x + s.xc) / 2]); } });
  return out;
}
const s0 = (m) => (m === 'fuselage' ? 'f' : m === 'wing' ? 'w' : 't');

/* El variador se cuenta en la parte de delante. Con el motor atrás o en las alas, ponerlo pegado al motor corre el CG hacia atrás más de 3 mm: entonces hay que decirlo. {x, n (cuántos), k (g·mm que se irían atrás)} o null */
export function variador(parts, M) {
  const V = parts.filter((p) => p[2] === 'variador'), T = parts.filter((p) => p[2] === 'motor'); if (!V.length || V.length !== T.length) return null;
  const k = V.reduce((a, p, i) => a + p[0] * (T[i][1] - p[1]), 0); return k / M > 3 ? { x: V.reduce((a, p) => a + p[1], 0) / V.length, n: V.length, k } : null;
}

// ------------------------------------------------------------------ que la batería y los servos no caigan en el mismo sitio
/* los servos sueltos del fuselaje, como un bloque: {x (su centro según la tabla), a, b (lo que ocupan por delante y por detrás, con aire), len, w, h, tope}; null si no hay */
export function bloque(d, foam) {
  return hold(d, () => {
    if (isFW(d) || !isOn(d, 'fuselage')) return null; const F = filas(d, foam), L = F.filter(suelto); if (!L.length) return null; const x = medio(d, F), v = L.map((f) => [enFus(d, f) - x, OREJA[f[5]] || 16]);
    const a = Math.max(...v.map(([q, r]) => r - q)) + AIRE, b = Math.max(...v.map(([q, r]) => q + r)) + AIRE; const tope = Math.min(...L.map((f) => { const P = planOf(d, sup(f[1])); return P.xle + 0.72 * P.mac; })) - 60 - (b - AIRE);
    return { x, a, b, len: a + b - 2 * AIRE, w: L.length > 1 ? 28 : 13, h: 26, tope };
  });
}
/* por dónde se corren: Z = sitio() del bloque, que habla de su centro → X de los servos */
export const carril = (s, Z) => Z.map(([p, q]) => [p + (s.a - s.b) / 2, Math.min(q + (s.a - s.b) / 2, s.tope)]).filter(([p, q]) => q >= p);
/* x si no toca la batería (centro xb, largo L); si la toca, justo detrás o justo delante: donde menos haya que correrlos; null si no caben en ningún lado */
export function aparta(s, x, xb, L, Z) {
  const l = xb - L / 2, r = xb + L / 2; if (x - s.a >= r - 0.01 || x + s.b <= l + 0.01) return x;
  let v = null; for (const [p, q] of Z) for (const w of [Math.max(p, r + s.a), Math.min(q, l - s.b)]) if (w >= p && w <= q && (w >= r + s.a || w <= l - s.b) && (v === null || Math.abs(w - x) < Math.abs(v - x) - 0.01)) v = w;
  return v;
}
/* [[a, b]…] de un centro (de algo de largo L) sin lo que tapan los obstáculos O = [[desde, hasta]…] */
export const quita = (Z, O, L = 0) => O.reduce((T, [p, q]) => T.flatMap(([a, b]) => { const u = p - L / 2, v = q + L / 2; return v <= a || u >= b ? [[a, b]] : [...(u >= a ? [[a, u]] : []), ...(v <= b ? [[v, b]] : [])]; }), Z);
/* los del fuselaje ya puestos en «Servos y mandos» (los que contesta el servidor) no se corren: la batería va donde no estén. [[desde, hasta]…] */
export const puestos = (L) => Object.assign((L || []).filter((s) => s && s.mount === 'fuselage' && s.pos && Number.isFinite(+s.pos.x)).map((s) => { const e = (OREJA[s.type] || 16) + AIRE; return [+s.pos.x - e, +s.pos.x + e]; }), { servos: L || [] });      // (.servos: quién es cada uno, para masasPuestas())

// ------------------------------------------------------------------ lo que movió la persona: balanceLab = {battery: {x, alt}, servos: {x}, de}
/* de = el avión para el que se movió. Si cambia el largo, el ala, el tipo o la forma de hacerlo, ya no vale */
export const firma = (d, kind) => [(d.assist || {}).type || '', kind || 'print3d', ...[isOn(d, 'fuselage') ? d.fuselage.length : 0, d.wing.x, d.wing.root_chord].map((v) => Math.floor((+v || 0) * 10 + 0.5))].join('|');
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null), obj = (v) => (v && typeof v === 'object' ? v : {});
/* → {bat (X o null), alt, sx (X o null), vencido}. Lo que guardó «Equilibrio» antes de existir la firma vale para la batería, no para los servos */
export function movidos(d, kind) {
  const l = obj(d.balanceLab), b = obj(l.battery), s = obj(l.servos), vale = l.de === firma(d, kind), hay = num(b.x) != null || b.alt != null || num(s.x) != null;
  return { bat: vale || !l.de ? num(b.x) : null, alt: vale || !l.de ? b.alt ?? null : null, sx: vale ? num(s.x) : null, vencido: !!l.de && !vale && hay };
}
/* al guardar algo movido */
export function firmar(d, kind) { const l = d.balanceLab; if (!l) return; if (num(obj(l.battery).x) != null || obj(l.battery).alt != null || num(obj(l.servos).x) != null) l.de = firma(d, kind); else delete l.de; if (!Object.keys(l).length) delete d.balanceLab; }
/* quita lo movido si el avión cambió: true si había algo («Cambió el avión: la batería volvió a su sitio.») */
export function caduca(d, kind) { if (!movidos(d, kind).vencido) return false; const l = d.balanceLab; if (l.battery) { delete l.battery.x; delete l.battery.alt; if (!Object.keys(l.battery).length) delete l.battery; } delete l.servos; delete l.de; if (!Object.keys(l).length) delete d.balanceLab; return true; }

/* lo mismo, con su sitio en el espacio, para dibujarlos: uno por servo {…, y, z, a (punto del mando), v (en la deriva)} */
export function servosDe(d, o) {
  useAf(o.getAf);
  return hold(d, () => sitios(d, o).flatMap((s) => {
    const [, , , yf, zr] = s.f, sf = sup(s.ctl), S = surf(d, sf), v = sf === 'vtail', LF = +d.fuselage.length;
    if (s.m === 'f') { const F = fuseDims(d, clamp(s.x, 0, LF)), D = fuseDims(d, clamp(s.xc, 0, LF)), k = Math.sign(yf) || 1; const ty = twinY(d) * (v && /R$/.test(s.ctl) ? 1 : -1); return [{ ...s, id: s.ctl, y: yf + ty, z: F.zb + zr * (F.zt - F.zb), a: v ? [s.xc, 6 * k + ty, (+d.vtail.z || 0) + 18] : [s.xc, (ty ? 1 : k) * Math.max(10, D.a) + ty, S.z || 0] }]; }
    const t = clamp(yf, 0.05, 0.97), xl = xleAt(S, t), c = chordAt(S, t), res = sectionRes(d, sf, t, o.getAf), en = (X, a, b) => clamp((X - xl) / c, a, b), xa = en(s.x, 0.1, 0.9), ha = en(Math.min(s.xc, xl + 0.8 * c), 0.1, 0.95);
    return (s.n === 2 ? [false, true] : [false]).map((mir) => { const p = surfPoint(S, t, xa, zAt(res, xa, 'lo'), mir); return { ...s, n: 1, id: s.ctl + (mir ? "'" : ''), y: p[1], z: p[2], a: surfPoint(S, t, ha, zAt(res, ha, 'lo'), mir), v }; });
  }));
}
