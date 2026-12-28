// «Lo que ya tengo»: la cuenta. Sin DOM ni módulos del taller (se prueba con node). g, mm, W, A, V.
//   calcula(yo) → un resultado por avión, SIEMPRE todos: st 'si' (con lo suyo) · 'adapta' (con lo suyo, cambiando el avión: r.receta) · 'cambio' (hay que comprar algo) · 'no' (r.haria: qué haría falta; r.pariente: el más parecido que sí), con el tamaño que mejor le va, el intervalo, el equipo entero y lo que falta.
//   r.receta = [{k, v, a, t, d, te, de, g}…] (tengo_adapta.js; la aplica tengo_receta.js) · r.sin = {why} sin esos cambios · r.antes = {span, make, M, lead, min} el avión tal cual con ese mismo equipo
//   r.avisos = [[código, cifra]…], lo que hay que mirar en lo que ya tiene porque la cuenta no puede saberlo: su variador ['celdas', s] que admita sS, ['bec', n] que alimente n servos (si no, BEC de 5 V aparte),
//     ['voltios', v] salida para servos a v V como mucho; su hélice ['lenta', D] que no sea «Slow Fly»; ['flojo', x] un 3D que empuja menos de 1,2 veces su peso: vuela, pero no se cuelga de la hélice
// Motores: medidos (docs/avion/tests/tengo/ensayos.json). Lo demás se estima y lleva margen (MARGEN).
import { TIPOS } from './tengo_data.js?v=1';
import { avion, letras, receta, candidatos, pequeno, PARIENTE, CMAKE, CFIL } from './tengo_adapta.js?v=1';

/* id, nombre, KV, peso, celdas, A máx, W máx, medidas [celdas, D, paso, A, W, empuje, vale]. «vale: 0» = medida por encima del límite: no se propone nunca. */
export const MOTORES = [
  ['m1806', '1806', 2300, 18, 2, 2, 5.4, 40, [[2, 5, 3, 4.4, 36, 200, 1], [2, 6, 3, 4.6, 34, 184, 1]]],
  ['mt1806', 'EMAX MT1806', 2280, 18, 2, 3, 8, 89, [[2, 5, 3, 4.4, 36, 200, 1], [3, 5, 3, 7.2, 89, 370, 1], [3, 6, 3, 11, 135, 485, 0]]],      // el de los ensayos: a 3S sólo con la 5 × 3 (la misma que da shop.js)
  ['a2212_1000', 'A2212', 1000, 50, 2, 3, 12, 133, [], 'd2830_1000'],         // ficha genérica: 12 A durante 60 s, 2-3S. El último campo: motor medido del mismo tamaño y KV con el que se corrige la estimación
  ['a2212_1400', 'A2212', 1400, 47, 2, 3, 16, 180, [], 'd2826_1400'],
  ['d2826_1400', 'D2826', 1400, 50, 2, 3, 18.5, 205, [[3, 7, 4, 11, 114, 573, 1], [3, 8, 4.5, 16, 168, 772, 1], [3, 9, 4.5, 22.5, 250, 1080, 0]]],
  ['x2212_1400', 'SunnySky X2212', 1400, 59, 2, 4, 28, 365, [[3, 9, 4.5, 22.5, 250, 1080, 1], [3, 8, 3.8, 20.2, 224, 950, 1], [3, 8, 6, 22, 244, 830, 1], [3, 7, 6, 16, 178, 600, 1], [4, 7, 6, 24.6, 364, 930, 1]]],
  ['at2312_1150', 'T-Motor AT2312', 1150, 60, 2, 4, 25, 350, [[3, 9, 6, 18.03, 200, 1029, 1], [3, 10, 4.7, 22.6, 244, 1244, 1], [4, 8, 6, 22.4, 326, 1222, 1]]],
  ['gt2215_1180', 'EMAX GT2215/09', 1180, 70, 2, 3, 26, 288, [[3, 10, 6, 24, 266, 1140, 1]]],
  ['d2830_1000', 'D2830', 1000, 69, 3, 4, 16.8, 283, [[3, 9, 6, 13.72, 161, 820, 1], [3, 10, 5, 16.8, 197, 953, 1]]],
  ['d2830_1300', 'D2830', 1300, 69, 3, 3, 28.3, 324, [[3, 9, 6, 23.74, 274, 1108, 1], [3, 10, 5, 28.33, 324, 1228, 1]]],
  ['d2836_1120', 'D2836', 1120, 70, 2, 3, 30, 336, [[3, 9, 6, 19.95, 233, 1008, 1]]],
  ['x2216_1250', 'SunnySky X2216', 1250, 72, 2, 4, 28, 392, [[3, 8, 6, 17, 189, 780, 1], [3, 9, 4.5, 17.5, 194, 980, 1], [3, 9, 6, 20.8, 231, 1040, 1], [3, 10, 4.7, 29, 322, 1350, 0], [4, 8, 6, 26.5, 392, 1210, 1]]],
  ['d3536_1000', 'D3536', 1000, 108, 3, 4, 24.4, 348, [[3, 8, 6, 15.44, 191, 768, 1], [3, 10, 5, 24.44, 300, 1332, 1], [4, 7, 5, 22.52, 348, 1100, 1]]],
  ['at2814_1050', 'T-Motor AT2814', 1050, 107, 3, 4, 50, 700, [[4, 10, 5.5, 39.83, 582, 2274, 1], [4, 11, 5.5, 46.09, 669, 2553, 1], [3, 12, 6, 36.08, 393, 1988, 1], [3, 13, 6.5, 42.37, 458, 2196, 1]]],
  ['d3542_1000', 'D3542', 1000, 130, 2, 4, 37, 543, [[3, 10, 5, 26.84, 326, 1451, 1], [3, 12, 6, 36.7, 439, 1867, 1], [3, 11, 7, 40.27, 478, 1615, 0], [3, 13, 6.5, 50.28, 586, 2136, 0], [4, 10, 5, 37, 511, 2017, 1]]],
  ['x2820_800', 'SunnySky X2820', 800, 138, 3, 5, 46, 700, [[4, 12, 6, 32.7, 484, 2240, 1], [4, 12, 8, 38.5, 570, 2300, 1], [4, 13, 6.5, 37.5, 555, 2500, 1], [4, 13, 8, 45.2, 669, 2790, 1]]],
  ['at2820_880', 'T-Motor AT2820', 880, 139, 3, 4, 45, 700, [[4, 12, 6, 42, 613, 2755, 1], [4, 11, 7, 39.03, 571, 2362, 1], [3, 13, 6.5, 32.73, 359, 2039, 1], [3, 14, 7, 39.48, 429, 2269, 1]]],
].map(([id, n, kv, g, s0, s1, A, W, med, como]) => ({ id, n, kv, g, s: [s0, s1], A, W, med, como }));
// los que se proponen a quien no tiene motor: sólo medidos y que están en «Qué comprar» (shop.js)
const TIENDA = ['m1806', 'd2826_1400', 'x2212_1400', 'at2312_1150', 'd2836_1120', 'x2216_1250', 'at2814_1050', 'd3542_1000', 'x2820_800', 'at2820_880'];
export const EDFS = [[40, 330, 170, 3, 38], [50, 700, 420, 4, 62], [64, 1300, 800, 4, 112], [70, 1900, 1250, 4, 150], [80, 2900, 1900, 6, 235], [90, 4000, 2700, 6, 330]];   // = sizing3.js
const HEL = [[5, 3], [6, 4], [7, 4], [7, 6], [8, 4], [8, 6], [9, 4.5], [9, 6], [10, 5], [11, 5.5], [12, 6], [13, 6.5], [14, 7], [15, 8]];
const MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000], ESC = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100, 120];
export const SERVOS = { '5g': [7.5, 550], '9g': [11.5, 2300], mg90: [15.4, 3300], std: [50, 9000] };      // [g con cable y brazo, peso máximo del avión]
export const MARGEN = { A: 1.3, Amano: 1.4, Acal: 1.15, T: 0.85, esc: 1.2, C: 25, plomo: 0.1 };
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), R = Math.round;

// ---- motor + hélice + celdas
/* motor (KV, resistencia, corriente en vacío) y hélice (Cp y Ct), ajustados con 634 ensayos publicados de 40 motores: docs/avion/tests/tengo/ajuste_motor.py */
const K = { cp: Math.exp(-3.1505), ex: 0.7887, gc: -0.3843, ct: Math.exp(-2.2205), et: 0.1719, gt: -0.4568, r: 0.1963, al: 1.5431, i0: 1.5, kk: 0.9619, rk: 1.0096, lp: 0.6 };
export function modelo(kv, g, V, D, P) {
  const d = D * 0.0254, x = P / D / 0.55, Cp = K.cp * x ** K.ex * (D / 10) ** K.gc * Math.max(1, P / D / 0.7) ** K.lp, Ct = K.ct * x ** K.et * (Math.max(6.5, D) / 10) ** K.gt, KV = kv * K.kk, Kt = 9.5493 / KV;
  const res = K.r * (1000 / kv) ** K.rk * (60 / Math.max(18, g)) ** K.al, I0 = K.i0 * (g / 60) * (kv / 1000), a = Cp * 1.2 * d ** 5 / (2 * Math.PI), A = a * res / Kt, B = 60 / KV, C = I0 * res - V;
  const n = (-B + Math.sqrt(Math.max(0, B * B - 4 * A * C))) / (2 * A), I = I0 + a * n * n / Kt;
  return { A: I, W: I * V, T: Ct * 1.2 * n * n * d ** 4 / 9.81 * 1000, rpm: n * 60 };
}
/* → {A, W, T (g), rpm, ok, src:'med'|'cal'|'est', why:'A'|'rpm'|'S'} con el margen ya puesto en ok. SF = hélice «Slow Fly»: gira mucho más despacio como mucho */
const esSF = (P) => Math.abs(P - 4.7) < 0.03 || Math.abs(P - 3.8) < 0.03;      // paso 4,7 o 3,8: así son las «Slow Fly» de APC, y casi todas las que copian la medida
export function empuje(m, s, D, P, sf = false) {
  const q = modelo(m.kv, m.g, 3.7 * s, D, P), M = m.med || [], ex = M.filter((r) => r[0] === s && Math.abs(r[1] - D) < 0.3 && Math.abs(r[2] - P) < 0.31).sort((a, b) => Math.abs(a[2] - P) - Math.abs(b[2] - P))[0]; let src = 'est', o = q, slow = sf || esSF(P), k = D < 4.5 ? 2 : m.id === 'mano' && !m.est ? MARGEN.Amano : MARGEN.A;      // con los amperios de la etiqueta no queda la holgura de los 3 W por gramo; de las hélices de 3″ no hay casi medidas
  if (ex) { const e = ex[1] === D && ex[2] === P ? null : modelo(m.kv, m.g, 3.7 * s, ex[1], ex[2]), a = e ? q.A / e.A : 1; o = { A: ex[3] * a, W: ex[4] * a, T: ex[5] * (e ? q.T / e.T : 1), rpm: q.rpm }; src = 'med'; k = e ? 1.05 : 1; }      // la medida más parecida (hasta 0,3″), llevada a esta hélice
  else { const ref = m.como ? MOTORES.find((x) => x.id === m.como) : m, L = ref.med.filter((r) => m.como || r[0] === s || !M.some((r) => r[0] === s)); if (L.length) { let a = 0, t = 0; for (const r of L) { const e = modelo(ref.kv, ref.g, 3.7 * r[0], r[1], r[2]); a += Math.log(r[3] / e.A); t += Math.log(r[5] / e.T); } a = Math.max(0.85, Math.exp(a / L.length)); t = Math.min(1.15, Math.exp(t / L.length));      // la corrección nunca quita mucha corriente ni regala mucho empuje
      o = { A: q.A * a, W: q.W * a, T: q.T * t, rpm: q.rpm }; if (m.como || M.some((r) => r[0] === s)) { src = 'cal'; k = MARGEN.Acal; } } }
  if (slow && !ex) { o = { ...o, A: o.A * 1.12, W: o.W * 1.12 }; }      // pala ancha: en 123 ensayos, un 10 % más de lo que dice el modelo
  const lim = Math.min(m.A || 1e9, (m.W || 1e9) / (3.7 * s)), rmax = (slow ? 65000 : 145000) / D;
  // y si la hélice frena el motor por debajo del 55 % de sus vueltas en vacío, es demasiado grande aunque la cuenta de amperios cuadre (en 482 ensayos de fábrica dentro de su límite, el 95 % va por encima)
  const why = s < m.s[0] || s > m.s[1] ? 'S' : ex && !ex[6] ? 'A' : (src === 'med' ? o.A * k > (m.A || 1e9) * 1.001 || o.W * k > (m.W || 1e9) * 1.001 : o.A * k > lim * 1.001 || (!ex && q.rpm < 0.55 * m.kv * 3.7 * s)) ? 'A' : o.rpm > rmax ? 'rpm' : '';
  return { ...o, D, P, s, src, ok: !why, why, lim: src === 'med' ? m.A || lim : lim, Asafe: o.A * k, uso: Math.max(o.A / (m.A || 1e9), o.W / (m.W || 1e9)) };
}
/* Motor a mano: «2212», KV y, si se saben, celdas, amperios, vatios, peso. Lo que falte se pone por lo bajo */
export function motorAMano({ talla, kv, s, a, w, g }) {
  const t = /^(\d\d)(\d\d)$/.exec(String(talla || '').replace(/\D/g, '')); if (!t || !(kv >= 100 && kv <= 6000)) return null;
  const d = +t[1], h = +t[2]; if (d < 11 || d > 60 || !h) return null;
  const est = (h >= 0.9 * d || (h >= 21 && d >= 26) ? 0.0024 : 0.0098) * (d === 28 && h < 15 && kv >= 1400 ? 0.42 : 1) * d * d * h, G = +g ? clamp(+g, 0.7 * est, 2 * est) : est;      // estátor (2212, 2814) o campana entera (2826, 3536): la misma cifra, otro motor. 2822 y 2812 de 1400 KV o más: los EMAX CF de 39 g y 16 A, no los de estátor de 28 mm, que pesan cuatro veces más
  if (!(G >= 5 && G <= 900)) return null;
  const smax = +s || (G >= 90 && kv <= 1100 ? 4 : G < 25 && kv > 2000 ? 2 : 3), tope = (G < 40 ? 15 : 7) * G;      // por si apunta los amperios del variador
  const W = Math.min(tope, +w || (+a ? +a * 3.7 * Math.max(3, smax) : (G < 25 ? 2.2 : 3) * G)), A = Math.min(+a || 1e9, W / (+a ? 7.4 : 11.1));
  return { id: 'mano', n: `${d}${String(h).padStart(2, '0')}`, kv: +kv, g: G, s: [Math.min(2, R(smax)), clamp(R(smax), 1, 6)], A, W, med: [], est: !(+a || +w) };
}
export const motorDe = (q) => (!q || q.edf ? null : (q.id && MOTORES.find((m) => m.id === q.id)) || motorAMano(q));

// ---- lo que apunta la persona
const DE = (v, a, b) => ((typeof v === 'number' || typeof v === 'string') && v !== '' && +v >= a && +v <= b ? +v : 0), tiene = (o, k) => typeof k === 'string' && Object.prototype.hasOwnProperty.call(o, k);
/* Venga como venga (guardado de otra versión, texto, nada), sale con forma; lo que no tiene sentido se queda vacío */
export function sanea(q) {
  q = q && typeof q === 'object' ? q : {}; const L = (v) => (Array.isArray(v) ? v : []), m = q.motor && typeof q.motor === 'object' ? q.motor : null, y = { con: ['print3d', 'foamboard', 'balsa'].filter((k) => L(q.con).includes(k)), cama: ['180', '220', '256', '300'].includes(String(q.cama)) ? String(q.cama) : '220', fil: q.fil === 'pla' ? 'pla' : 'lw', motor: null, n: [1, 2, 4].includes(+q.n) ? +q.n : 1, esc: DE(q.esc, 1, 300), servo: tiene(SERVOS, q.servo) ? q.servo : '' };
  if (m && m.edf) { const e = EDFS.find((x) => x[0] === +m.edf); if (e) y.motor = { edf: e[0], s: DE(m.s, 2, 6) || undefined }; }
  else if (m) { const o = { id: m.id, talla: m.talla, kv: DE(m.kv, 100, 6000), s: R(DE(m.s, 1, 6)), a: DE(m.a, 1, 300), w: DE(m.w, 1, 20000), g: DE(m.g, 5, 900) }; if (motorDe(o)) y.motor = o; }
  y.bat = L(q.bat).filter((b) => b && DE(b.s, 1, 12) && DE(b.mah, 50, 30000)).slice(0, 8).map((b) => ({ s: R(+b.s), mah: +b.mah, g: DE(b.g, 5, 3000), c: DE(b.c, 1, 200) }));
  y.hel = L(q.hel).filter((h) => Array.isArray(h) && DE(h[0], 2, 30) && DE(h[1], 1, 30)).slice(0, 12).map((h) => [R(h[0] * 10) / 10, R(h[1] * 100) / 100, !!h[2]]); return y;
}

// ---- batería
export function pila(s, mah, g = 0) { const w = R(30 + 0.002 * mah * (s > 4 ? 1.35 : 1)), h = R(6.5 * Math.min(s, 4) * (s > 4 ? 1.35 : 1) + 0.0015 * mah); return { s, mah, g: g || R(0.028 * mah * s + 6), w, h, len: R(clamp(3800 * mah * s * 3.7 / 1000 / (w * h), 40, 200)) }; }      // = equilibrio.js
const amperios = (b) => (b.c ? Math.min(MARGEN.C, 0.6 * b.c) : MARGEN.C) * b.mah / 1000;

// ---- el avión
const tramo = (X, x) => { let i = 1; while (i < X.length - 1 && x > X[i]) i++; return i; };
const lerp = (X, Y, x) => { const i = tramo(X, x), a = X[i - 1], b = X[i], t = Math.log(x / a) / Math.log(b / a), ya = Y[i - 1], yb = Y[i]; return ya > 0 && yb > 0 ? ya * (yb / ya) ** t : ya + t * (yb - ya); };
const GB = [0.08, 0.16, 0.3, 0.5, 0.8, 1.4], GF = [0.05, 0.13, 0.3], MAT = { print3d: 'lw', foamboard: 'fo', balsa: 'ba' }, pesosDe = (t, k) => (k === 'fo' ? t.fs : k === 'ba' ? t.bs : t.s);
/* plomo (g; + morro, − cola) y si la batería cabe (alta = 4S o más: abulta más que la 3S de la tabla). Tabla: ‰ del peso seco según batería y morro; se pide si pasa de t.u, como en el taller */
function plomo(c, gb, gf, base, cel) {
  let alta = cel > 3; const ad = !!(c.t.v || c.t.ad), cuerpo = !!c.t.v && /f/.test(c.t.v), F0 = gf / c.dry; if (alta && c.alta) { c = { ...c, ...c.alta }; alta = false; }      // (medido con 4 celdas)
  const { Q, dry } = c, n = c.t.k === 'none' ? 1 : 3, filas = Q[0].length / n, b = clamp(gb / dry, 0.04, 1.5), f = clamp(gf / dry, 0, 0.6);
  let i = 0; while (i < filas - 2 && b > GB[i + 1]) i++; const u = (b - GB[i]) / (GB[i + 1] - GB[i]), j = n > 1 && f > GF[1] ? 1 : 0, v = n > 1 ? (f - GF[j]) / (GF[j + 1] - GF[j]) : 0; let g = 0, no = 0, tope = 0;
  for (let k = 0; k < 8; k++) {      // tamaño × batería × morro: las ocho esquinas
    const w = (k & 4 ? c.z : 1 - c.z) * (k & 2 ? u : 1 - u) * (k & 1 ? v : 1 - v); if (!w) continue; let q = Q[c.e - (k & 4 ? 0 : 1)][(i + (k & 2 ? 1 : 0)) * n + j + (k & 1)]; if (q > 4500) { q -= 9000; if ((k & 4 ? 1 : 0) === (c.z < 0.5 ? 0 : 1)) no += w; } g += w * q; if (w > 0.06) tope = Math.max(tope, Math.abs(q));
  }
  // en un cuerpo más fino, una 2S es más ancha que la 3S de su mismo peso (la de la tabla): tiene que caber una 3S de los mismos mAh
  if (cuerpo && cel < 3) { const b2 = clamp(1.5 * gb / dry, 0.04, 1.5); let k = 0; while (k < filas - 2 && b2 > GB[k + 1]) k++; const v2 = clamp((b2 - GB[k]) / (GB[k + 1] - GB[k]), 0, 1); no = 0; for (const [e, w1] of [[c.e - 1, 1 - c.z], [c.e, c.z]]) for (const [q, w2] of [[k, 1 - v2], [k + 1, v2]]) if (w1 * w2 > 0.02 && Q[e][q * n + j] > 4500) no = 1; }
  g *= dry / 1000; return { g: g > 0 ? (g < c.U[0] / 1e4 * base ? 0 : g) : -g < (ad && F0 > 0.4 ? 0.4 : 1) * c.U[1] / 1e4 * base ? 0 : g, no: no > (alta || cuerpo ? 0.1 : 0.3) * Math.max(c.z, 1 - c.z), salta: ad && (Math.abs(g) > 0.07 * base || c.t.b && ((c.t.b.nm && g < 0) || c.t.b.k === 'edf') && tope * dry / 1000 > MARGEN.plomo * base) };      // aviones con cambios: el plomo que se promete lleva margen, y si pesa el morro (canard, reactor con hélice) la batería cae delante o detrás del ala según quepa y da saltos: si algún vecino de la tabla pide demasiado, no se promete. Con un motor pesado para el avión (la tabla llega a 0,3 veces su peso pelado), el plomo de la cola se cuenta antes de que haga falta
}
const VELEROS = ['glider', 'motoglider', 'sailplane_v'], RAPIDOS = ['sport', 'warbird', 'warbird_gull', 'pylon', 'golden_racer'];
const secoDe = (t, make, fil) => { const k = MAT[make], Y = make === 'print3d' ? t.g[fil === 'pla' ? 'pla' : 'lw'] : t.g[k], X = pesosDe(t, k); return X && Y ? [X, Y] : null; };
/* lo que no depende del equipo: el avión pelado a ese tamaño, y dónde cae en la tabla del plomo. Con cambios (t.b), la velocidad que se le pide sigue siendo la del avión de siempre */
function celda(id, make, fil, span, t = TIPOS[id]) {
  const p = t.b || t, G = secoDe(t, make, fil), k = t.q[MAT[make]] ? MAT[make] : 'lw', X = t.h[k] || pesosDe(t, k), e = tramo(X, span);
  // en balsa, hasta qué peso aguanta el ala. El taller lo mira con el peso previsto, que sale del avión impreso
  const dry = lerp(G[0], G[1], span), tope = make === 'balsa' && t.bm ? lerp(t.bs, t.bm, span) : 0, extra = tope ? (lerp(t.s, t.g.lw, span) - dry) * 1.03 : 0;
  return { t, tope, extra, dry, S: lerp(t.s, t.S, span), v0: p.vs * Math.sqrt(p.M / lerp(p.s, p.S, p.z[1])) * (span / p.z[1]) ** 0.25, Q: t.q[k], U: t.u[k], e, z: zona(X, e, span), ...(t.q[k + '4'] ? { alta: { Q: t.q[k + '4'], U: t.u[k + '4'], e: tramo(t.h[k + '4'], span), z: zona(t.h[k + '4'], tramo(t.h[k + '4'], span), span) } } : {}) };
}
const zona = (X, e, span) => clamp(Math.log(span / X[e - 1]) / Math.log(X[e] / X[e - 1]), 0, 1);
const conMargen = (kit) => (kit.src === 'med' ? 0.95 : MARGEN.T);

/* Un avión, un tamaño, un equipo → cifras y nota (0 = no vuela bien; `mal` dice por qué). Más empuje nunca baja la nota: `sobra` va aparte y sólo elige el tamaño */
export function vuela(id, make, fil, span, kit, c = celda(id, make, fil, span)) {
  const { t, dry, S, v0 } = c, nb = t.nb || 1, bg = nb * kit.b.g, nm = t.k === 'none' ? 0 : t.nm, front = nm * (kit.mg + kit.pg + kit.eg);
  const base = (dry + front + bg + 8 + t.ns * kit.sg) * 1.03 + (nm > 1 ? 10 * nm : 0), L = plomo(c, bg, front, base, kit.b.s), lead = Math.abs(L.g) < 0.005 * base ? 0 : L.g, M = base + Math.abs(lead);
  const vs = t.vs * Math.sqrt(M / S), o = { span, M: 10 * R(M / 10), S, vs, lead: R(lead), dry };
  let mal = '';
  if (vs > 1.22 * v0 || vs > 50 || bg > 1.2 * dry || nm * kit.mg > 0.36 * M || (c.tope && base + c.extra > 0.97 * c.tope)) mal = 'pesado';
  if (L.no) mal = 'cabe'; else if (L.salta || Math.abs(lead) > 0.9 * MARGEN.plomo * base) mal = 'plomo';
  let n = 1 - 1.6 * Math.max(0, vs / v0 - 1.04) - 1.5 * Math.abs(lead) / M, sobra = 0;
  if (nm) {
    const Th = nm * kit.T, tw = Th / M, twS = tw * conMargen(kit), I = nm * kit.A; o.T = R(Th); o.tw = tw; o.A = I;
    o.min = 0.8 * nb * kit.b.mah / 1000 * 3.7 * kit.b.s * 60 / (t.k === 'edf' ? 0.65 * nm * kit.W : Math.max(M / 1000 * t.wk, 0.2 * nm * kit.W));
    if (kit.rpm) { o.vp = kit.rpm * kit.P * 0.0254 / 60 * 3.6; const lo = /3d$/.test(id) ? 1.5 : RAPIDOS.includes(id) ? 2.2 : 1.7; if (o.vp < lo * vs) mal = mal || 'lento';
      // subir de verdad: lo que empuja la hélice a 1,4 veces la mínima (a su velocidad de paso ya no empuja) menos la resistencia
      if (twS * (1 - 1.4 * vs / (1.2 * o.vp)) - (VELEROS.includes(id) ? 1 / 12 : 1 / 7) < 0.05) mal = mal || 'empuje';
      n -= 0.25 * clamp(lo + 0.7 - o.vp / vs, 0, 1); }
    if (twS < t.tw[0]) mal = 'empuje'; if (o.min < (t.k === 'edf' ? 2.5 : 4)) mal = mal || 'rato';
    n -= 0.6 * (kit.chica || 0) + 0.9 * clamp((t.tw[1] - twS) / t.tw[1], 0, 1) + 0.4 * clamp((0.75 * t.min - o.min) / t.min, 0, 1) + 0.03 * Math.max(0, o.min / t.min - 2); sobra = 0.12 * Math.max(0, twS / t.tw[1] - 1.7);
  } else o.min = 0;
  n -= 0.22 * Math.abs(Math.log(span / t.z[1])) / Math.log(1.5); o.mal = mal; o.sobra = sobra; o.nota = mal ? Math.min(0, n - 1) : Math.max(0.01, n); return o;
}

/* yo = {con:['print3d','foamboard','balsa'], cama:'220', fil:'lw'|'pla', motor:{id}|{talla,kv,s,a,w,g}|{edf,s}|null, n, bat:[{s,mah,g,c}], hel:[[D,P,sf]], esc, servo} — todo opcional
   o = {ids, span, make}: sólo esos aviones, a ese tamaño y con ese material */
const ULT = new Map();                                              // las hélices de las últimas listas enteras (una por motor): al abrir la ficha o mover el tamaño se mantiene la misma
export function calcula(yo0, o) {
  o = o || {}; const yo = sanea(yo0), con = yo.con.length ? yo.con : ['print3d', 'foamboard'], ids = (o.ids || Object.keys(TIPOS)).filter((id) => tiene(TIPOS, id)), make = o.make && MAT[o.make] ? [o.make] : con, fijo = DE(o.span, 100, 10000), P = [], P0 = [];
  for (const id of ids) {
    if (Array.isArray(o.receta)) { P.push(conReceta(id, make[0], con[0], yo, fijo, o.receta)); continue; }
    const X = make.map((m) => uno(id, m, yo, fijo)); let b = X.reduce((a, r) => (orden(r) > orden(a) ? r : a)); viste(b, id, { make: b.make, fil: yo.fil }, yo); if (b.alt) P0.push(b); b = b.st === 'si' ? b : adapta(id, b, yo, make, con, fijo, !!o.make) || b;
    P.push(b);
  }
  // la hélice que hay que comprar: entre las que le van casi igual de bien, la que más se repite en la lista (así una sola sirve para casi todos)
  const clave = JSON.stringify(yo), una = !!(o.ids || fijo), u = una && ULT.get(clave), N = u ? u[0] : {}, era = u ? u[1] : {}, casi = (r) => r.alt.filter((x) => x.v >= r.v - 0.04);
  if (!u) for (const r of P0) if (r.alt) for (const x of casi(r)) N[x.h] = (N[x.h] || 0) + 1;
  const L = P.map((r) => { if (!r.alt) return r; const e = era[r.id + r.make + (r.vario || '')], x = r.alt.find((q) => q.h === e && q.v >= r.v - 0.08) || casi(r).sort((a, b) => (N[b.h] || 0) - (N[a.h] || 0) || b.v - a.v)[0]; if (!una) era[r.id + r.make + (r.vario || '')] = x.h; return r.hace(x); });
  if (!una) { ULT.delete(clave); ULT.set(clave, [N, era]); if (ULT.size > 4) ULT.delete(ULT.keys().next().value); } L.sort((a, b) => orden(b) - orden(a));
  if (!o.ids) { const S = Object.fromEntries(L.map((r) => [r.id, r.st])); for (const r of L) if (r.st === 'no' || r.st === 'cambio') r.pariente = (PARIENTE[r.id] || []).find((q) => S[q] === 'si' || S[q] === 'adapta') || (r.why === 'helice' ? L.find((q) => q.nm && TIPOS[q.id].k === 'edf' && (q.st === 'si' || q.st === 'adapta')) || {} : {}).id || null; }
  return L;
}
/* ---- cambiar el avión para que salga con lo que hay. Se prueba de menos a más y se para en cuanto ningún otro puede salir más barato */
const VACIA = { e: '', g: 0, c: 0, f: 0, n: 0 };
/* a un resultado se le pone lo que lleva cambiado y de dónde venía */
function viste(r, id, x, yo, por) {
  const t = TIPOS[id], o = x.o || VACIA, make0 = x.make0 || r.make, span0 = Math.max(t.z[1], r.span || 0), llega = r.span > 0; r.receta = []; r.sin = por ? { why: por } : null; r.haria = []; r.pariente = null; r.vario = x.v || ''; const h = r.hace; if (h) r.hace = (q) => { const n = h(q); n.v = q.v; n.alt = r.alt; return viste(Object.assign(n, { coste: r.coste, st: r.st === 'cambio' ? 'cambio' : n.st === 'cambio' ? 'cambio' : r.st }), id, x, yo, por); };
  if (!x.o && r.cambio && r.cambio.includes('fil')) { r.receta = receta(id, { make: r.make, fil: 'lw', make0: r.make, fil0: 'pla', span: r.span, span0: r.span, o }); r.sin = { why: por || 'pesado' }; }
  if (x.o) r.receta = receta(id, { make: r.make, fil: r.make === 'print3d' ? x.fil : yo.fil, make0, fil0: r.make === 'print3d' && make0 === 'print3d' ? yo.fil : r.make === 'print3d' ? x.fil : yo.fil, span: llega ? r.span : span0, span0, o, solo: x.solo, para: x.para, sinb: !secoDe(t, make0, yo.fil), nm: r.nm });
  const k = r.kit || r.kit0; if (r.receta.length && k && (t.k === 'none' || !!k.edf === (t.k === 'edf')) && secoDe(t, make0, yo.fil)) { const q = vuela(id, make0, yo.fil, clamp(span0, t.z[0], t.z[2]), k); r.antes = { span: q.span, make: make0, M: q.M, lead: q.lead, min: q.min }; } else if (r.receta.length) r.antes = { span: span0, make: make0 };
  return r;
}
/* lo más que puede empujar su motor con sus baterías (o con cualquiera): para no probar lo que no puede ser */
const llega = (t, G, lo, mio, yo) => t.k !== 'prop' || tope(yo, mio) * t.nm >= t.tw[0] * (lerp(G[0], G[1], lo) + 8 + (yo.bat.length ? Math.min(...yo.bat.map((q) => q.g || 0.028 * q.mah * q.s + 6)) : 14) + t.nm * mio.g);
const TOPE = new Map(); function tope(yo, mio) { const k = JSON.stringify([mio.id === 'mano' ? yo.motor : mio.id, yo.bat.map((b) => b.s), yo.hel]); if (TOPE.has(k)) return TOPE.get(k); let T = 0; const S = yo.bat.length ? yo.bat.map((b) => b.s) : [1, 2, 3, 4, 5, 6]; for (const s of new Set(S)) for (const h of [...yo.hel, ...HEL]) { const q = perf(mio, s, h[0], h[1], h[2]); if (q.ok) T = Math.max(T, q.T * (q.src === 'med' ? 0.95 : MARGEN.T)); } if (TOPE.size > 60) TOPE.clear(); TOPE.set(k, T); return T; }
/* el avión de la galería, pero de otra cosa (LW-PLA, foamboard): se le pide el mismo margen que a los cambiados */
const OTROS = new Map(), deOtro = (id) => { let t = OTROS.get(id); if (!t) OTROS.set(id, t = { ...TIPOS[id], ad: true }); return t; };
const CORTE = (o) => o.e + ['g', 'c', 'f', 'n'].filter((z) => o[z]).join('') || 'p';
function adapta(id, b, yo, make, con, fijo, unMat) {
  const T = TIPOS[id], mio = motorDe(yo.motor), edf = yo.motor && yo.motor.edf ? yo.motor : null, C = candidatos(id), L = [], fils = (m) => (m === 'print3d' && yo.fil === 'pla' ? ['pla', 'lw'] : [yo.fil]); if (!C.length) return sinSalida(b, id, yo, make, fijo);
  const n = mio || edf ? yo.n : 9;
  const mats = [...make.map((m) => [m, 0]), ...(unMat || con.includes('foamboard') ? [] : [['foamboard', CMAKE]])];
  for (const [m, cm] of mats) for (const f of fils(m)) for (const c of C) {
    const otro = cm || f !== yo.fil; if (c.v === 'p' && otro) L.push({ m, f, c, t: deOtro(id), k: cm + (f !== yo.fil ? CFIL : 0) });      // el mismo avión, de otra cosa
    if (c.v === 'p' && fijo >= T.z[0]) continue;
    if (T.k === 'edf' && mio ? !c.e : c.e && (edf || !mio || T.nm <= n)) continue; const t = c.v === 'p' ? pequeno(id) : avion(id, c.o); if (!t || (t.k !== 'none' && t.nm > n)) continue;
    L.push({ m, f, c, t, k: c.c + cm + (f !== yo.fil ? CFIL : 0) });
  }
  L.sort((x, y) => x.k - y.k); let best = null, bv = 1e9;
  const prueba = (x, suya) => { const G = secoDe(x.t, x.m, x.f); if (!G) return null; const y = x.f === yo.fil ? yo : { ...yo, fil: x.f }, lo = Math.max(x.t.z[0], G[0][0]);
    if (mio && !llega(x.t, G, lo, mio, suya ? yo : { ...yo, bat: [] })) return null;
    const r = uno(id, x.m, y, fijo, x.f === yo.fil ? [] : ['fil'], x.t, suya); if (r.st === 'no' || (suya && r.st === 'cambio')) return null; r.coste = x.k + 3 * Math.max(0, 1 - r.span / T.z[0]); return r; };
  const toma = (r, x) => { const v = r.coste - 0.6 * r.nota; if (v < bv) { bv = v; best = [r, x]; } };
  for (const x of L) { if (x.k - 0.6 > bv) break; const r = prueba(x, true); if (r) toma(r, x); }
  // de lo que lleva, fuera lo que no hace falta (y de lo que se queda, para qué está)
  const poda = (suya) => { if (!best) return; let [r, x] = best; const por = {}; for (const q of ['c', 'f', 'g', 'n']) { const o = x.c.o; if (!o[q] || !['g', 'c', 'f', 'n'].some((z) => z !== q && o[z])) continue; const o2 = { ...o, [q]: 0 }, t = avion(id, o2), G = t && secoDe(t, x.m, x.f); if (!G) continue;
      const s = uno(id, x.m, x.f === yo.fil ? yo : { ...yo, fil: x.f }, fijo, x.f === yo.fil ? [] : ['fil'], t, suya); if (s.st === 'no' || (suya && s.st === 'cambio')) { por[q] = s.why || ''; continue; } const c = CORTE(o2); s.coste = Math.max(0, x.k - 0.9) + 3 * Math.max(0, 1 - s.span / T.z[0]); r = s; x = { ...x, t, k: x.k - 0.9, c: { ...x.c, v: c, o: o2 } }; } best = [r, x, por]; };
  poda(true); if (best) { const [r, x, para] = best; r.st = 'adapta'; return viste(r, id, { o: x.c.o, para, v: x.c.v, make0: make.includes(x.m) ? x.m : b.make, fil: x.f }, yo, b.st === 'no' ? b.why : b.cambio.includes('motores') ? 'motores' : b.por || 'bat'); }
  if (b.st !== 'no') return b;
  // ni así: con los cambios y además otra batería
  { const X = L.filter((x) => !x.c.e || T.k === 'edf'), Y = [...X.filter((x) => x.t === deOtro(id)), X[0], X.find((x) => /^(e1|et)?gc$/.test(x.c.v)), X.find((x) => /f$/.test(x.c.v)), X.find((x) => /n$/.test(x.c.v) && x.c.v.length > 1), ...X.filter((x) => x.m === 'foamboard').slice(0, 2)]; for (const x of new Set(Y)) { if (!x || x.k - 0.6 > bv) continue; const r = prueba(x, false); if (r) toma(r, x); } }
  poda(false); if (best) { const [r, x, para] = best; r.st = 'cambio'; return viste(r, id, { o: x.c.o, para, v: x.c.v, make0: make.includes(x.m) ? x.m : b.make, fil: x.f }, yo, b.why); }
  return sinSalida(b, id, yo, make, fijo);
}
/* el que no sale: el menor cambio de equipo con el que saldría, tal cual o ya más ligero */
function sinSalida(r, id, yo, make, fijo) {
  if (r.st !== 'no') return r; const t = TIPOS[id], mio = motorDe(yo.motor), edf = yo.motor && yo.motor.edf ? yo.motor : null, V = [TIPOS[id], pequeno(id), ...candidatos(id).filter((c) => !c.e && /f$|gc$/.test(c.v)).slice(-1).map((c) => avion(id, c.o))].filter(Boolean);
  const puede = (q, m, y) => { const z = { ...yo, ...y }, M = motorDe(z.motor), G = secoDe(q, m, yo.fil); return !M || llega(q, G, Math.max(q.z[0], G[0][0]), M, z); }, sale = (y) => make.some((m) => V.some((q) => secoDe(q, m, yo.fil) && puede(q, m, y) && uno(id, m, { ...yo, ...y }, fijo, [], q, true).st === 'si')); r.haria = [];
  if (t.k === 'edf' && mio) { r.haria = [['tipo', 'turbina']]; return r; } if (t.k === 'prop' && edf) { r.haria = [['tipo', 'helice']]; return r; }
  if (r.why === 'forma') { r.haria = [['make', 'foamboard']]; return r; } if (r.why === 'cama') { const c = ['180', '220', '256', '300'].find((q) => +q > +yo.cama && sale({ cama: q })); r.haria = c ? [['cama', +c]] : [['make', 'foamboard']]; return r; }
  if (yo.bat.length) { const b0 = yo.bat.reduce((a, b) => (b.mah * b.s > a.mah * a.s ? b : a)), sm = mio ? mio.s[1] : edf ? 6 : 4; for (let s = b0.s + 1; s <= sm; s++) if (sale({ bat: [{ s, mah: b0.mah }] })) { r.haria = [['s', s]]; return r; } for (const mah of MAH.filter((q) => q > b0.mah).slice(0, 6)) if (sale({ bat: [{ s: b0.s, mah }] })) { r.haria = [['mah', mah]]; return r; } for (const mah of MAH.filter((q) => q < b0.mah).reverse().slice(0, 8)) if (sale({ bat: [{ s: b0.s, mah }] })) { r.haria = [['bat', mah]]; return r; } }
  if (yo.esc && sale({ esc: 0 })) { r.haria = [['esc', ESC.find((a) => a > yo.esc) || yo.esc]]; return r; }
  if (t.k !== 'none' && t.nm > yo.n && sale({ n: t.nm })) { r.haria = [['n', t.nm]]; return r; }
  if (edf) { const e = EDFS.find((q) => q[0] > edf.edf && sale({ motor: { edf: q[0] }, bat: [], n: t.nm })); if (e) r.haria = [['edf', e[0]]]; return r; }
  if (mio) for (const q of TIENDA.map((i) => MOTORES.find((m) => m.id === i)).filter((m) => (/^(cabe|plomo|pesado)$/.test(r.why) ? m.g < mio.g : m.g > mio.g * 0.8)).sort((a, b) => (/^(cabe|plomo|pesado)$/.test(r.why) ? b.g - a.g : a.g - b.g))) { const y = { motor: { id: q.id }, bat: [], hel: [], esc: 0, n: t.nm }; if (sale(y)) { const k = V.flatMap((w) => make.map((m) => (secoDe(w, m, yo.fil) && puede(w, m, y) ? uno(id, m, { ...yo, ...y }, fijo, [], w, true) : { st: 'no' }))).find((x) => x.st === 'si'); r.haria = [[k.kit.T < tope(yo, mio) ? 'motorp' : 'motor', 50 * R(k.kit.T / 50), `${q.n} ${q.kv} KV`], ...(t.nm > yo.n ? [['n', t.nm]] : [])]; return r; } }
  return r;
}
/* ESOS cambios y ninguno más (el interruptor de cada uno, el mando del tamaño y el taller) */
function conReceta(id, make, make1, yo, fijo, rec) {
  const t = TIPOS[id], de = (k) => { const c = rec.find((q) => q && q.k === k); return c && c.v; }, o = letras(id, rec.filter(Boolean)), m = de('make'), mk = MAT[m] ? m : make, fil = de('fil') === 'lw' ? 'lw' : yo.fil, sp = DE(de('span'), 100, 10000), quiere = fijo || sp || (rec.length ? t.z[1] : 0); if (!o) return viste({ id, make: mk, st: 'no', why: 'forma', nota: 0, falta: [], avisos: [], cambio: [] }, id, { make0: mk }, yo);
  // justo en el más pequeño de la galería, la lista lo encoge con la tabla de los pequeños si el de siempre no sale a ningún tamaño: aquí, la misma
  const solo = () => /no|cambio/.test(uno(id, mk, { ...yo, fil }, 0, [], fil !== yo.fil || (m && m !== make1) ? deOtro(id) : t, true).st);
  const vacia = !o.e && !o.g && !o.c && !o.f && !o.n, q = vacia ? (quiere && (quiere < t.z[0] || (sp && quiere === t.z[0] && solo())) ? pequeno(id) : fil !== yo.fil || (m && m !== make1) ? deOtro(id) : t) : avion(id, o); const r = uno(id, mk, fil === yo.fil ? yo : { ...yo, fil }, quiere, fil === yo.fil ? [] : ['fil'], q || t); if (r.st === 'si' && (rec.length || (quiere && quiere < t.z[0]))) r.st = 'adapta';
  r.coste = 0; return viste(r, id, { o, v: vacia ? 'p' : CORTE(o), make0: m && m !== make1 ? make1 : mk, fil, solo: rec.map((x) => x && x.k) }, yo, (() => { const b = uno(id, make1 && secoDe(t, make1, yo.fil) ? make1 : mk, yo, 0); return b.st === 'no' ? b.why : ''; })());
}

/* GRANDE = hay que comprar algo de lo importante; lo demás va en «te falta» */
const PENA = { hel: 0.2, esc: 0.12, servo: 0.12, bat: 0.35, fil: 0.5 }, GRANDE = ['bat', 'motores'];
export const NIV = { si: 3, adapta: 2, cambio: 1, no: 0 }, orden = (r) => NIV[r.st] * 10 + (r.nota || 0) - 0.04 * (r.falta ? r.falta.length : 0) - 0.5 * (r.coste || 0);
/* en foamboard, por debajo de aquí la batería pasa de golpe de delante a detrás del ala y el plomo no se puede prometer */
const MENOR_FO = { canard: 880 };
/* t = el avión, si lleva cambios (tengo_adapta.js) · suya = sin proponer otra batería */
function uno(id, make, yo, fijo, mas = [], t = TIPOS[id], suya = false) {
  const nb = t.nb || 1, no = (why, x = {}) => ({ id, make, st: 'no', why, nota: 0, falta: [], avisos: [], ...x }), G = secoDe(t, make, yo.fil); if (!G) return no('forma');
  const lo = Math.max(t.z[0], G[0][0], make === 'foamboard' ? MENOR_FO[id] || 0 : 0), hi = Math.min(t.z[2], G[0].at(-1), make === 'print3d' && t.bed && t.bed[yo.cama] ? t.bed[yo.cama] - 50 : 1e9); if (hi < lo) return no('cama');
  const mio = motorDe(yo.motor), edf = yo.motor && yo.motor.edf ? yo.motor : null; if (t.k === 'edf' && mio) return no('turbina'); if (t.k === 'prop' && edf) return no('helice');
  const n = yo.n, nm = t.k === 'none' ? 0 : t.nm, pocos = t.k !== 'none' && (mio || edf) && t.nm > n ? t.nm - n : 0, B = yo.bat.map((b) => ({ ...pila(b.s, b.mah, b.g), c: b.c }));
  if (!mio && !edf && !B.length && !yo.hel.length && !yo.esc && !yo.servo) { const d = clamp(fijo || t.z[1], lo, hi), malos = make === 'balsa' && t.bx ? t.bx : []; let span = d; for (let k = 50; malos.includes(span) && k < 800; k += 50) span = !malos.includes(d - k) && d - k >= lo ? d - k : !malos.includes(d + k) && d + k <= hi ? d + k : span; return { id, make, st: 'si', nota: 1 - 0.08 * t.l, span, lo, hi, cambio: [], falta: [['todo', 1]], avisos: [], kit: null, cifras: { M: make === 'print3d' && yo.fil !== 'pla' ? t.M : 0 }, nm: t.nm, ns: t.ns }; }
  const paso = mio || edf || t.k === 'none' ? 50 : 100, hueco = make === 'balsa' && t.bx ? t.bx : [], spans = fijo ? [clamp(fijo, lo, hi)] : []; for (let s = Math.ceil(lo / 50) * 50; !fijo && s <= hi; s += paso) if (!hueco.includes(s)) spans.push(s); if (!spans.length) spans.push(R(lo / 10) * 10);
  const alt = new Map(), celdas = new Map(); let best = null, peor = null, tuya = null, flojo = null; const todo = new Map();      // qué tamaños salen con cada cambio
  const falla = (nota, mal, r, kit) => { if (!peor || nota > peor[0]) peor = [nota, mal, r || (peor && peor[2]), kit || (peor && peor[3])]; else if (r && !peor[2]) { peor[2] = r; peor[3] = kit; } };
  const mira = (span, kit, cb, cs, ce, ch, own) => {
    const r = vuela(id, make, yo.fil, span, kit, celdas.get(span)); if (r.mal) return falla(r.nota, r.mal, r, kit);
    let v = r.nota - r.sobra + (kit.src === 'med' ? 0.02 : 0) - (own ? 0 : 0.6 * Math.max(0, (kit.uso || 0) - 0.85)); if (cb) v -= PENA.bat; if (cs) v -= PENA.servo; if (ce) v -= PENA.esc; if (ch) v -= PENA.hel;      // (si hay que comprar hélice, una que no apure el motor)
    const q = (cb ? 8 : 0) + (cs ? 4 : 0) + (ce ? 2 : 0) + (ch ? 1 : 0), h = kit.D ? kit.D + 'x' + kit.P : '', a = alt.get(h); let T = todo.get(q); if (!T) todo.set(q, T = new Set()); T.add(span);
    if (a && v <= a.v) return; const x = { v, r, kit, q, span, h }; alt.set(h, x); if (!best || v > best.v) best = x;
  };
  const servoDe = (M) => { const k = yo.servo; return k && SERVOS[k][1] >= M && !(k === 'std' && M < 1500) && !(k === 'mg90' && M < 350) ? k : M <= 450 ? '5g' : M <= 2200 ? '9g' : 'mg90'; };
  /* las suyas que valen de celdas; si no hay (o con `otra`), las que se venden */
  const conB = (cel, need, otra) => { const mias = otra ? [] : B.filter((b) => cel.includes(b.s)); if (mias.length) return mias.map((b) => [b, false]); const L = [], c = B.length > 0, tope = mio || edf ? 2.2 : 1.7; for (const s of cel) { let k = 0; for (const m of MAH) if (m >= need * (otra ? 0.95 : 0.8) && m <= need * tope && !(otra && (k++ % 2 || k > 5))) L.push([pila(s, m), c]); } return L; };
  const HM = new Map(), helices = (m, s) => { let M = HM.get(m); if (!M) HM.set(m, M = []); return M[s] ??= [...yo.hel.map((h) => [true, h]), ...HEL.map((h) => [false, h])].map(([own, h]) => [own, h, perf(m, s, h[0], h[1], h[2])]); };
  const busca = (otra, otroE) => { for (const span of otra && !fijo ? [...spans.filter((s, i) => !(i % 2)), 0, ...spans.filter((s, i) => i % 2)] : spans) {
    if (!span) { if (best) return; continue; }      // con otra batería, primero uno de cada dos tamaños; los demás sólo si no sale ninguno
    let c0 = celdas.get(span); if (!c0) celdas.set(span, c0 = celda(id, make, yo.fil, span, t)); const dry = c0.dry, Mg = dry * 1.55, sv = servoDe(Mg), sg = SERVOS[sv][0], cs = !!yo.servo && sv !== yo.servo, fijos = dry + 8 + t.ns * sg;
    if (t.k === 'none') { /* sólo da de comer a los servos: una de motor pesaría más que el avión */ const W = otra ? [] : B.filter((b) => b.s >= 2 && b.s <= 4 && b.g <= 0.6 * dry); for (const b of W.length ? W : [pila(2, MAH.find((m) => m >= 0.6 * dry) || 2200)]) mira(span, { mg: 0, pg: 0, eg: 0, b, sg, sv }, B.length && !W.length, cs); continue; }
    if (t.k === 'edf') {
      for (const e of EDFS) {
        if (edf ? e[0] !== edf.edf : e[0] < 50) continue; const s = (edf && edf.s) || e[3], k = s / e[3], T = e[1] * k ** 1.6, W = e[2] * k ** 2.4; if (s > e[3]) { falla(-3, 'quema'); continue; }      // (con menos celdas empuja menos; con más se quema)
        for (const [b, cb] of conB([s], W * t.nm * 0.65 * 4 / 60 / (3.7 * s) / 0.8 * 1000 / nb, otra)) { const A = W / (3.7 * s); if (A * t.nm > nb * amperios(b)) { falla(-2, 'bat'); continue; } const E = esc(A * 1.05, yo, otroE); mira(span, { mg: e[4], pg: 0, eg: 4 + 0.7 * E.a, b, sg, sv, T, A, W, edf: e[0], esc: E.a, src: 'est' }, cb, cs, E.c); }
      } continue;
    }
    const inD = lerp(t.s, t.in, span), Dmax = Math.min(18, inD * (['twin', 'cargo', 'twin_boom', 'survey', 'canard', 'amphibian', 'seaplane', 'easy_pusher'].includes(id) ? 1.1 : id === 'fw_zagi' ? 1.6 : 1.25)), Dmin = Math.max(4, 0.5 * inD);
    const pide = Mg / 1000 * Math.max(t.wk * 1.6, t.tw[1] * 195) / t.nm;      // sin motor: los tres más ligeros que dan la potencia
    for (const m of mio ? [mio] : TIENDA.map((i) => MOTORES.find((q) => q.id === i)).filter((q) => q.W >= pide).sort((a, b) => a.g - b.g).slice(0, 3)) {
      if (!mio && t.nm * m.g > 0.35 * dry) continue; const cel = []; for (let s = m.s[0]; s <= Math.min(m.s[1], 4 + (m.s[1] > 4 && B.some((b) => b.s > 4) ? 2 : 0)); s++) cel.push(s);
      for (const [b, cb] of conB(cel, Mg / 1000 * t.wk * t.min / 60 / 11.1 / 0.8 * 1000 / nb, otra)) {
        for (const [own, h, q] of helices(m, b.s)) {
          const D = h[0]; if (D > Dmax || D < Dmin) continue;
          if (!q.ok) { if (own && mio && q.why === 'A' && !otra) { tuya = { D, P: h[1], A: q.A, lim: q.lim, s: b.s }; falla(-1.5, 'quema'); } else if (q.why === 'A') falla(-3, 'quema'); continue; }
          if (q.T * (q.src === 'med' ? 0.95 : MARGEN.T) * t.nm < t.tw[0] * (fijos + nb * b.g + t.nm * m.g)) { falla(-1, 'empuje'); if (!flojo || q.T > flojo[1].T) { const E = esc(q.Asafe, yo); flojo = [span, { mg: m.g, pg: 0.00025 * (D * 25.4) ** 2 + 2, eg: 4 + 0.7 * E.a, b, sg, sv, T: q.T, A: q.A, W: q.W, rpm: q.rpm, D, P: h[1], esc: E.a, src: q.src, uso: q.uso, m }]; } continue; }      // ni sin contar lo demás: para no gastar tiempo
          if (q.A * t.nm * (q.src === 'est' ? 1.15 : 1) > nb * amperios(b)) { falla(-2, 'bat'); continue; } const E = esc(q.Asafe / (q.src === 'est' ? 1.1 : 1), yo, otroE), d = D * 25.4;
          mira(span, { chica: Math.max(0, 0.72 - D / inD), mg: m.g, pg: 0.00025 * d * d + 2, eg: 4 + 0.7 * E.a, b, sg, sv, T: q.T, A: q.A, W: q.W, rpm: q.rpm, D, P: h[1], esc: E.a, src: q.src, uso: q.uso, m }, cb, cs, E.c, yo.hel.length > 0 && !own, own);
        }
      }
    }
  } };
  // con lo suyo; si no vuela, con un variador más ligero; si tampoco, con otra batería
  busca(false, false); const p = peor; if (!best && yo.esc && nm) busca(false, true); if (!best && B.length && !suya) { busca(true, false); if (!best && yo.esc && nm) busca(true, true); } if (!best) peor = p;
  if (!best) { if (flojo && !(peor && peor[2])) { const r = vuela(id, make, yo.fil, flojo[0], flojo[1], celdas.get(flojo[0])); peor[2] = r; peor[3] = flojo[1]; } return no(peor ? peor[1] : 'nada', { tuya, ...(peor && peor[2] ? { cifras: peor[2], kit0: peor[3], span: peor[2].span, lo, hi } : {}) }); }
  const hace = (x) => {
    const k = x.kit, c = [...[['bat', 8], ['servo', 4], ['esc', 2], ['hel', 1]].filter((q) => x.q & q[1]).map((q) => q[0]), ...mas], falta = [], S = todo.get(x.q); if (pocos) c.push('motores');
    let a = x.span, z = x.span; const salto = x.q & 8 ? 2 * paso : paso; for (const d of [salto, paso]) { while (S.has(a - d)) a -= d; while (S.has(z + d)) z += d; }      // el intervalo, sin agujeros
    if (t.k !== 'none') { if (!mio && !edf) falta.push([t.k === 'edf' ? 'edf' : 'motor', t.nm]); if (pocos) falta.push([edf ? 'edf' : 'motor', pocos]); if (t.k === 'prop' && (!yo.hel.length || c.includes('hel'))) falta.push(['hel', t.nm]); if (!yo.esc || c.includes('esc')) falta.push(['esc', t.nm]); else if (t.nm > n) falta.push(['esc', t.nm - n]); } else falta.push(['bec', 1]);
    if (!B.length || c.includes('bat')) falta.push(['bat', nb]); else if (nb > 1) falta.push(['bat', nb - 1, 'par']);      // (dos cuerpos: dos baterías iguales)
    if (!yo.servo || c.includes('servo')) falta.push(['servo', t.ns]);
    return { id, make, st: c.some((q) => GRANDE.includes(q)) ? 'cambio' : c.includes('fil') ? 'adapta' : 'si', nota: x.v - mas.reduce((q, m) => q + PENA[m], 0) - 0.08 * t.l - 0.15 * pocos - (t.k === 'none' && (mio || edf) ? 0.6 : 0), span: x.span, lo: a, hi: z, cambio: c, falta, avisos: avisosDe(t, k, c, yo, x.r), kit: k, cifras: x.r, tuya: c.includes('hel') ? tuya : null, nm: t.k === 'none' ? 0 : t.nm, ns: t.ns, por: x.q & 8 && p ? p[1] : '' };
  };
  const r = hace(best); r.v = best.v; r.alt = [...alt.values()]; r.hace = hace; return r;
}
/* según los 12 variadores de compras_specs.json */
const TIRA = { '5g': 0.5, '9g': 0.5, mg90: 0.7, std: 2.5 };       // A de cada servo, forzado
function avisosDe(t, k, c, yo, r) {
  const o = []; if (t.k === 'none') return o;
  if (yo.esc && !c.includes('esc')) { const s = k.b.s, I = t.ns * TIRA[k.sv]; if (s === 2 || s > 4 || (s === 4 && k.esc <= 20)) o.push(['celdas', s]); if (t.ns > 4 || I > (k.esc <= 40 ? 2.1 : 5)) o.push(['bec', t.ns]); if (k.esc >= 45) o.push(['voltios', k.sv === '5g' ? 5 : 6]); }
  if (k.D >= 7 && yo.hel.length && !c.includes('hel') && k.rpm > 65000 / k.D) o.push(['lenta', k.D]); if (t.tw[1] >= 1.5 && r.tw * conMargen(k) < 1.2) o.push(['flojo', R(r.tw * conMargen(k) * 10) / 10]); return o;
}
const esc = (A, yo, otro) => { const need = A * MARGEN.esc; return yo.esc >= need && !otro ? { a: yo.esc, c: false } : { a: ESC.find((a) => a >= need) || Math.ceil(need / 10) * 10, c: yo.esc > 0 }; };
const memo = new Map(), perf = (m, s, D, P, sf) => { let M = memo.get(m.id === 'mano' ? 'mano' : m); if (!M || (m.id === 'mano' && M.k !== `${m.kv}|${m.g}|${m.A}|${m.W}|${m.s}|${m.est}`)) { M = new Map(); M.k = `${m.kv}|${m.g}|${m.A}|${m.W}|${m.s}|${m.est}`; memo.set(m.id === 'mano' ? 'mano' : m, M); } const k = (s * 100 + D) * 1000 + P + (sf ? 0.002 : 0); let v = M.get(k); if (!v) M.set(k, v = empuje(m, s, D, P, sf)); return v; };
/* lo que entra en el diseño (assist.mio): pesos y medidas del equipo elegido, sin marcas */
export function paraDiseno(r, yo0) {
  const yo = sanea(yo0), k = r && r.kit; if (!k) return null; const b = k.b, own = []; if (yo.motor && r.nm) own.push('motor'); for (const [a, q] of [['prop', 'hel'], ['esc', 'esc'], ['batt', 'bat'], ['servo', 'servo']]) if ((Array.isArray(yo[q]) ? yo[q].length : yo[q]) && !(r.nm === 0 && (a === 'prop' || a === 'esc')) && !r.cambio.includes(q)) own.push(a);      // (si sólo faltan algunos, son suyos los que hay: n)
  return { b: [b.s, b.mah, b.g, b.w, b.h, b.len], s: [k.sv === 'std' ? 'mg90' : k.sv, k.sg], ...(r.nm ? { e: [k.esc, R(k.eg)], ...(k.edf ? { edf: [k.edf, R(k.T), R(k.W), k.mg] } : { m: [R(k.mg), R(k.W), k.m.kv, k.m.n.replace(/^.* /, '')], p: [k.D, k.P], ...(own.includes('motor') ? {} : { fn: `${/^D\d/.test(k.m.n) ? 'Flash Hobby ' : ''}${k.m.n} ${k.m.kv}KV` }) }) } : {}), own, ...(r.nm > yo.n && own.includes('motor') ? { n: yo.n } : {}) };
}
