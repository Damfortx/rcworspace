// Taller de aviones RC — «La fuerza del ala»: motor, hélice y batería. Sin DOM (se prueba en node: docs/avion/tests/test_fuerza_motor.mjs).
// El empuje, los amperios y los vatios con el avión quieto son los de tengo_calc.js (empuje(): motores medidos y un modelo ajustado a 634 ensayos): los mismos que dicen «Lo que ya tengo» y «Qué comprar».
// Volando, lo que ya usa el taller: T(V) = T0·(1 − V/(1,2·Vp)), con Vp = vueltas × paso. A menos gas: T(r, V) = T0·r²·(1 − V/(1,2·Vp·r)), r = vueltas / vueltas a tope.
// Estimado y dicho: los vatios a r vueltas son W0·r³ (los del avión quieto: volando gasta algo menos) · turbina: el chorro sale a Ve = √(T0/(ρ·área)) y T(V) = T0·(1 − V/Ve), o sea Vp = Ve/1,2
//   · la resistencia es la de flight(): sin tren, rendijas ni hélice parada, así que la velocidad máxima sale por arriba · la hélice no sopla sobre el ala.
// Se puede poner CUALQUIER hélice, motor o batería: nunca se impide, se dice (ok, why, quema, batFloja) y, si no se parece a nada medido, aprox: true. Con grupo(k, true), tope: 'disco'|'sonido'|'chorro'|'bateria' si se ha
//   recortado porque nadie puede dar eso (pide = los amperios que querría cada motor).
// Unidades: m, s, N, W, A; sólo g y mAh en el equipo. k (el equipo elegido) es JSON puro:
//   {motor: {id} | {talla, kv, a?, w?, g?} | {edf: mm} | {fab: 1, …} (el que ya dice el taller), n: motores, nb: baterías, s: celdas, mah, c?, D, P (pulgadas), fab: con qué salió el avión, cabe: hélice más grande (″), M: g del avión}
import { MOTORES, EDFS, MARGEN, empuje, motorDe, motorAMano, pila } from './tengo_calc.js?v=1';
import { flight, stallV, RHO, G9 } from './fuerza_calc.js?v=1';
import { isFW, isV3 } from './geom.js?v=3';
import { assistOf, electronics, typeOf } from './sizing.js?v=3';
import { electronics3, motorsOf } from './sizing3.js?v=1';
import { conMio, sinMio } from './tengo_mio.js?v=1';
import { equilibrio, pesoVuelo, conPeso } from './equilibrio.js?v=1';

const R = Math.round, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), IN = 0.0254, PI = Math.PI, clon = (o) => JSON.parse(JSON.stringify(o));
const ESC = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100, 120], MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000];      // = tengo_calc.js
const HEL = [[4, 2.5], [4, 4], [4.5, 3], [5, 3], [5, 4.3], [6, 3], [6, 4], [7, 4], [7, 5], [7, 6], [8, 4], [8, 4.5], [8, 6], [9, 4.5], [9, 6], [10, 5], [10, 7], [11, 5.5], [11, 7], [12, 6], [12, 8], [13, 6.5], [13, 8], [14, 7], [15, 8], [16, 8], [17, 8], [18, 8]];      // las que se venden (= shop_motor.js)
const LIBRE = { wkg: 150, thr: 0.45, minutes: 8, prop: 0.25 };         // = equilibrio.js: avión sin tipo elegido
export const LEY = 1.2, UTIL = 0.8, HOLGURA = 1.3;                     // a 1,2 veces la velocidad de paso ya no empuja · parte de la batería que se gasta · el crucero, nunca por debajo de 1,3 veces la mínima

// ------------------------------------------------------------------ el grupo: empuje, amperios y vatios con el avión quieto y a tope
const pesoHel = (D) => R(0.00025 * R(D * 25.4) ** 2 + 2);              // = sizing3.js
const firma = (k) => JSON.stringify([k.motor, k.s, k.D, k.P]);
// el motor que ya dice el taller, sin marca: «≈ N W, tipo 2212, ~K kV». Aguanta 1,4 veces lo que gasta con su hélice, que es lo que se pide al recomendarlo (shop_motor.js)
const deFab = (m) => ({ id: 'mano', n: m.talla || '', kv: m.kv, g: m.g, s: [1, 6], A: m.A, W: m.W, med: [], est: true });
export const motorK = (k) => (!k.motor || k.motor.edf ? null : k.motor.fab ? deFab(k.motor) : motorDe(k.motor) || raro(k.motor));
/* Un motor a mano que motorAMano() no admite (los diminutos y los enormes, o el que sólo se sabe por su peso y sus KV): la misma cuenta, sin intervalo. null si no hay ni medida ni peso */
function raro({ talla, kv, s, a, w, g }) {
  const t = /^(\d\d)(\d\d)$|^(\d\d)(\d\d\d)$|^(\d\d\d)(\d\d\d?)$/.exec(String(talla || '').replace(/\D/g, '')), d = t ? +(t[1] || t[3] || t[5]) : 0, h = t ? +(t[2] || t[4] || t[6]) : 0; if (!(kv >= 20 && kv <= 40000)) return null;
  const G = +g > 0 ? clamp(+g, 1, 5000) : d >= 4 && h ? clamp((h >= 0.9 * d ? 0.0024 : 0.0098) * d * d * h, 1, 5000) : 0; if (!G) return null;
  const S = clamp(R(+s || (G >= 300 ? 12 : G >= 90 ? 6 : G < 8 ? 1 : 3)), 1, 14), W = +w || (+a ? +a * 3.7 * S : (G < 25 ? 2.2 : 3) * G);
  return { id: 'mano', n: t ? `${String(d).padStart(2, '0')}${String(h).padStart(2, '0')}` : `${R(G)} g`, kv: +kv, g: G, s: [1, S], A: +a || W / (3.7 * S), W, med: [], est: !(+a || +w), raro: true };
}
/* Lo que ninguna hélice, turbina o batería puede dar, por rara que sea la mezcla (con equipos normales no se llega a ninguno: test_sim_peso.mjs). Los topes son estimaciones por arriba:
     disco: el mejor empuje parado de un disco es (2·ρ·área·P²)^⅓ (Glauert; McCormick); motor y hélice buenos juntos no pasan de 0,78 de eso, con P = vatios de la batería (lo más alto medido, 0,67)
     sonido: con la punta de la pala a más de 0,8 veces la velocidad del sonido, más vueltas ya no empujan más · chorro: en una turbina pasa lo mismo cuando el aire sale a unos 120 m/s
     bateria: una LiPo no pasa de unas 100 C ni un momento: se hunde la tensión, y con ella las vueltas (par ∝ vueltas²) */
const TOPE = { disco: 0.78, punta: 270, chorro: 120, C: 100 };
function topes(u, k, nb, n) {
  let { T, A, W, rpm } = u, tope = ''; const N = (g) => g / 1000 * G9;
  if (k.motor.edf) { const top = RHO * 0.8 * PI / 4 * (k.motor.edf / 1000) ** 2 * TOPE.chorro ** 2; if (N(T) > top) { T = top / G9 * 1000; tope = 'chorro'; } }
  else { const f = TOPE.punta / (PI * k.D * IN * rpm / 60); if (f < 1) { T *= f * f; rpm *= f; tope = 'sonido'; } const top = TOPE.disco * Math.cbrt(2 * RHO * PI / 4 * (k.D * IN) ** 2 * W * W); if (N(T) > top) { T = top / G9 * 1000; tope = 'disco'; } }
  const x = TOPE.C * k.mah / 1000 * nb / (A * n); if (x < 1) { const r = Math.sqrt(x); T *= x; A *= x; W *= x * r; if (rpm) rpm *= r; tope = 'bateria'; }
  return tope ? { ...u, T, A, W, rpm, tope, pide: u.A } : u;
}
// ¿se parece a lo que se ha medido? (los 634 ensayos con los que se ajustó: ajuste_motor.py; de las hélices muy pequeñas, muy grandes o de paso raro no hay casi nada)
const lejos = (k, m, u) => (k.motor.edf ? k.s > 6 : u.src !== 'med' && (k.D < 4.5 || k.D > 18 || k.P < 0.26 * k.D || k.P > 1.05 * k.D || k.s > 6 || m.kv > 3900 || m.kv < 300 || m.g > 360 || !!m.raro));

/* → G. null si no hay con qué contar (motor a mano sin medida o KV). T0, A0 y W0 son de TODOS los motores. libre: con los topes de lo imposible (el simulador, donde se puede poner cualquier cosa) */
export function grupo(k, libre = false) {
  if (!k || !k.motor || !(k.s > 0) || !(k.mah > 0)) return null;
  const n = k.n || 1, nb = k.nb || 1, f = k.fab || {}, igual = f.firma === firma(k), pb = f.bat && f.bat.s === k.s && f.bat.mah === k.mah ? f.bat : pila(k.s, k.mah); let u, m = null, Vp, ph = 0, need, mg;
  if (k.motor.edf) {
    const e = EDFS.find((x) => x[0] === +k.motor.edf), o = igual && f.edf; if (!e) return null; const z = k.s / e[3];      // con menos celdas empuja menos; con más se quema (= tengo_calc.js)
    u = o ? { T: o[1], W: o[2] } : { T: e[1] * z ** 1.6, W: e[2] * z ** 2.4 }; Object.assign(u, { A: u.W / (3.7 * k.s), rpm: null, src: 'est', why: k.s > e[3] ? 'A' : '', lim: e[2] / (3.7 * e[3]) }); mg = o ? o[3] : e[4]; need = u.A * 1.05 * MARGEN.esc; if (libre) u = topes(u, k, nb, n);
    Vp = Math.sqrt(u.T / 1000 * G9 / (RHO * 0.8 * PI / 4 * (e[0] / 1000) ** 2)) / LEY;      // (el buje tapa un 20 % del hueco)
  } else {
    m = motorK(k); if (!m || !(k.D > 0) || !(k.P > 0)) return null; u = empuje(m, k.s, k.D, k.P); if (!(u.T > 0)) return null;
    if (k.motor.fab && u.why === 'A' && u.Asafe <= u.lim * 1.001) u = { ...u, why: '' };      // (es un motor sin marca, elegido para esa hélice: aquí manda la corriente, no lo que la hélice lo frena)
    need = u.Asafe / (u.src === 'est' ? 1.1 : 1) * MARGEN.esc; if (libre) u = topes(u, k, nb, n);
    Vp = u.rpm / 60 * k.P * IN; ph = pesoHel(k.D); mg = !k.motor.fab && !k.motor.id && +k.motor.g > 0 ? +k.motor.g : m.g;      // (el peso escrito a mano manda en la balanza; para la corriente, motorAMano() lo acota)
  }
  const amp = (k.c ? Math.min(MARGEN.C, 0.6 * k.c) : MARGEN.C) * k.mah / 1000 * nb, A0 = u.A * n, W0 = u.W * n, flojo = (u.pide || u.A) * n * (u.src === 'est' && !igual ? 1.15 : 1) > amp;      // lo que da la batería, con su margen
  const esc = igual && f.esc ? f.esc : (k.esc >= need ? [k.esc, R(4 + 0.7 * k.esc)] : (() => { const a = ESC.find((x) => x >= need) || Math.ceil(need / 10) * 10; return [a, R(4 + 0.7 * a)]; })()), why = u.why || (flojo ? 'bat' : '');
  return { T0: u.T * n / 1000 * G9, A0, W0, rpm0: u.rpm, Vp, Vcero: LEY * Vp, src: u.src, ok: !why, why, quema: u.why === 'A' || (u.why === 'S' && !!m && k.s > m.s[1]), batFloja: flojo,
    volt: W0 / A0, Wh: 3.7 * k.s * k.mah / 1000 * nb, n, nb, s: k.s, mah: k.mah, D: k.motor.edf ? 0 : k.D, P: k.motor.edf ? 0 : k.P, edf: k.motor.edf || 0, kv: m ? m.kv : 0, uno: { T: u.T, A: u.A, W: u.W, lim: u.lim }, ...(u.tope ? { tope: u.tope, pide: u.pide } : {}), aprox: lejos(k, m, u), celdas: m ? m.s : [2, EDFS.find((x) => x[0] === +k.motor.edf)[3]], Abat: amp, esc: esc[0], bat: pb,
    g: { motor: mg, prop: ph, esc: esc[1], bat: pb.g, total: n * (mg + ph + esc[1]) + nb * pb.g } };
}

// ------------------------------------------------------------------ volando
export const empujeA = (G, V) => Math.max(0, G.T0 * (1 - Math.max(0, V) / (LEY * G.Vp)));
/* Lo que hace falta para empujar Dn newtons a V. gas = vueltas / vueltas a tope (no es la posición de la palanca). A: de la batería (A × volt = W); Am: del motor. null = ni a tope */
export function gas(G, V, Dn) {
  const a = Math.max(0, V) / (LEY * G.Vp), r = (a + Math.sqrt(a * a + 4 * Math.max(0, Dn) / G.T0)) / 2; if (!(r <= 1 + 1e-9)) return null;
  const W = G.W0 * r ** 3; return { gas: r, rpm: G.rpm0 === null ? null : G.rpm0 * r, W, A: G.A0 * r ** 3, Am: G.A0 * r * r, min: UTIL * G.Wh * 60 / W };
}
/* extra = m.extra · vs = velocidad mínima si ya se sabe (r.vs; en un delta hay que darla) → {vmin, vmax, sube: {v, V, vertical}, crucero: {V, min, W, A, gas}, tw, curva: [{V, T, D}], por}
   por = '' | 'pesado' (el ala no puede) | 'empuje' (no se sostiene volando recto a ninguna velocidad: lo demás, null) */
export function vuelos(B, kg, extra, G, vs = stallV(B, kg, extra)) {
  const W = kg * G9, tw = G.T0 / W, o = { vmin: vs || null, vmax: null, sube: null, crucero: null, tw, curva: [], por: '' }; if (!vs) return { ...o, por: 'pesado' };
  const res = (V) => { const f = flight(B, V, kg, extra); return f.Di + f.Df; }, neto = (V) => empujeA(G, V) - res(V), hi = Math.max(LEY * G.Vp, 1.05 * vs), N = 48;
  for (let i = 0; i <= N; i++) { const V = vs + (hi - vs) * i / N; o.curva.push({ V, T: empujeA(G, V), D: res(V) }); }
  let j = -1; o.curva.forEach((q, i) => { if (q.T > q.D) j = i; }); if (j < 0) return { ...o, por: 'empuje' };
  let a = o.curva[j].V, b = o.curva[Math.min(N, j + 1)].V; for (let i = 0; i < 40; i++) { const m = (a + b) / 2; if (neto(m) > 0) a = m; else b = m; } o.vmax = a;
  // lo mejor de una función en [x0, x1]: rejilla y, alrededor, sección áurea
  const mejor = (F, x0, x1) => { let k = 0, v = -Infinity; for (let i = 0; i <= 30; i++) { const y = F(x0 + (x1 - x0) * i / 30); if (y > v) { v = y; k = i; } } let p = x0 + (x1 - x0) * Math.max(0, k - 1) / 30, q = x0 + (x1 - x0) * Math.min(30, k + 1) / 30; for (let i = 0; i < 24; i++) { const c = q - 0.618 * (q - p), d = p + 0.618 * (q - p); if (F(c) > F(d)) q = d; else p = c; } return (p + q) / 2; };
  const sub = (V) => V * Math.min(1, neto(V) / W), v1 = Math.min(1.1 * vs, o.vmax), Vs = mejor(sub, v1, o.vmax); o.sube = { v: sub(Vs), V: Vs, vertical: neto(Vs) >= W };      // (de punta para arriba no sube más deprisa de lo que vuela)
  const c0 = Math.min(HOLGURA * vs, o.vmax), min = (V) => { const g = gas(G, V, res(V)); return g ? g.min : 0; }, Vc = mejor(min, c0, o.vmax), g = gas(G, Vc, res(Vc)); if (g) o.crucero = { V: Vc, ...g };
  return o;
}

/* Minutos volando «normal», con despegue, subidas y virajes: la cuenta de «Lo que ya tengo» (tengo_calc.js), la misma cifra. Los de gas() y crucero son en línea recta y sin tocar nada: salen bastantes más, sobre todo con turbina */
export const rato = (G, k, kg) => UTIL * G.Wh * 60 / (G.edf ? 0.65 * G.W0 : Math.max(kg * (k.wk || 68), 0.2 * G.W0));

// ------------------------------------------------------------------ el equipo del avión
const T_ = (d) => { const A = assistOf(d); const m = (d.assist || {}).mio; return A ? A.T : { ...(conMio(typeOf((d.assist || {}).type), d.assist) || {}), ...(m ? { mio: m } : {}) }; };
const sinMotor = (d) => (isFW(d) ? !!d.motor && d.motor.mount === 'none' : isV3(d) ? !motorsOf(d) : !!(d.fuselage && d.fuselage.firewall && d.fuselage.firewall.on === false));
const elec = (d) => { const T = T_(d), M = +d.mass.target_g, b = +d.wing.span; return isV3(d) ? electronics3(T, M, b, d) : electronics(T.wkg === undefined ? { ...T, ...LIBRE } : T, M, b); };      // la misma llamada que hacen «Electrónica» y equilibrio.js
// el taller sólo dice el diámetro: el paso, 0,53 veces (con el que ajustó el KV), llevado a la hélice que se vende más parecida
const pasoDe = (D) => { const p = 0.53 * D, h = HEL.filter((x) => x[0] === D).sort((a, b) => Math.abs(a[1] - p) - Math.abs(b[1] - p))[0]; return h && Math.abs(h[1] - p) <= 0.36 ? h[1] : R(p * 2) / 2; };

const wk = (d) => { const T = T_(d), t = T.wkg === undefined ? LIBRE : T; return R(t.wkg * (t.thr || 0.45)); };      // vatios por kilo volando normal (= tengo_data.js)
/* De qué parte la pantalla: lo que ya dice el avión, o lo suyo si vino de «Lo que ya tengo» (assist.mio). d = P.design(), SIN pasar por conPeso() (el peso previsto es el que elige el equipo).
   o.B = P.balance(): si la persona eligió la otra batería que propone el equilibrio, es ésa. null: no lleva motor */
export function equipo(d, o = {}) {
  if (sinMotor(d)) return null; const E = elec(d), n = E.nm === undefined ? (E.P ? 1 : 0) : E.nm; if (!n) return null;
  const K = (d.assist || {}).mio || {}, alt = o.B && o.B.alt, b = alt && alt.mAh ? alt : E.batt, base = E.nm === undefined ? E : elec(sinMio(d));
  const k = { motor: null, n, nb: E.nb || 1, s: E.cells, mah: b.mAh || E.mAh, D: E.propIn, P: 0, M: +d.mass.target_g, wk: wk(d), fab: { bat: { s: E.cells, mah: b.mAh || E.mAh, g: b.g, w: b.w, h: b.h, len: b.len }, esc: [E.amps, E.esc_g] } };
  if (E.edf) { k.motor = { edf: E.edf.d }; k.fab.edf = [E.edf.d, E.edf.T, E.edf.P, E.motor_g]; k.D = 0; } else {
    k.P = Array.isArray(K.p) && +K.p[1] > 0 ? +K.p[1] : pasoDe(E.propIn);
    const cab = E.nm === undefined && (d.assist || {}).mio ? elec(sinMio(d)) : base; k.cabe = Math.max(cab.propIn + (isFW(d) ? 0 : 0.5), E.propIn);
    const real = Array.isArray(K.m) && MOTORES.find((m) => m.kv === K.m[2] && m.n.replace(/^.* /, '') === K.m[3] && Math.abs(m.g - K.m[0]) <= 1);
    if (real) k.motor = { id: real.id }; else {
      const m = { fab: 1, talla: String(E.size || ''), kv: E.kv, g: E.motor_g }, u = empuje({ ...deFab(m), A: 1e9, W: 1e9 }, k.s, k.D, k.P), z = (k.D < 4.5 ? 2 : MARGEN.Amano) * 1.001;
      k.motor = { ...m, A: u.A * z, W: u.W * z, dice: E.Pm || E.P }; }
  }
  k.fab.firma = firma(k); return k;
}
const mismaBat = (k) => !!k.fab && k.fab.bat.s === k.s && k.fab.bat.mah === k.mah;
/* El mismo diseño con ese equipo (assist.mio, lo que leen «Electrónica» y equilibrio.js); no toca el original. Las medidas del avión no se mueven: sólo cambia lo que lleva dentro */
export function conEquipo(d, k) {
  const G = grupo(k); if (!G) return d; const f = k.fab || {}; if (f.firma === firma(k) && mismaBat(k)) return d;
  const E = elec(d), old = (d.assist || {}).mio || {}, m = motorK(k), b = G.bat, d2 = clon(d), mio = { ...old, b: [k.s, k.mah, b.g, b.w, b.h, b.len], e: [G.esc, G.g.esc] }, cambia = { motor: 0, prop: 0, esc: +(old.e || [])[0] !== G.esc, batt: !mismaBat(k) };
  delete mio.r; delete mio.n; delete mio.fn;
  if (G.edf) { mio.edf = [G.edf, R(G.uno.T), R(G.uno.W), G.g.motor]; cambia.motor = !(old.edf && old.edf[0] === G.edf); } else {
    mio.m = [R(G.g.motor), R(G.uno.W), m.kv, k.motor.fab ? k.motor.talla : m.n.replace(/^.* /, '')]; mio.p = [k.D, k.P]; cambia.motor = !(old.m && old.m[2] === m.kv && old.m[0] === R(G.g.motor)); cambia.prop = !(old.p && old.p[0] === k.D && old.p[1] === k.P);
    if (k.motor.id) mio.fn = `${/^D\d/.test(m.n) ? 'Flash Hobby ' : ''}${m.n} ${m.kv}KV`; }
  mio.own = (Array.isArray(old.own) ? old.own : []).filter((q) => !cambia[q]); d2.assist = { ...(d2.assist || {}), mio };
  if (isFW(d)) { const n = G.n, x = d2.mass; x.motor_g = Math.max(0, +x.motor_g + n * (R(G.g.motor) + G.g.prop - E.motor_g - E.prop_g)); x.rx_esc_g = Math.max(0, +x.rx_esc_g + n * (G.g.esc - E.esc_g)); if (!mismaBat(k)) { x.battery_g = b.g * G.nb; x.battery_len = b.len; } }      // (el ala volante lleva los pesos a la vista: tailless.js)
  return d2;
}
/* Peso, plomo, batería y centro de gravedad con ese equipo → {d (con su peso puesto: para model()), B (como P.balance()), kg, cg (mm), xb, plomo (g; + morro, − cola), cabe}
   o = {getAf, B: P.balance(), method: P.method(), servos: P.radio && P.radio.masses(), pieces: vista previa (sólo ala volante)}
   Impreso sin hacer aún: la cuenta entera otra vez (equilibrio()). Con las piezas ya hechas, foamboard o balsa: de su equilibrio de ahora se quita lo viejo y se pone lo nuevo, y se vuelve a buscar el sitio de la batería entre sus topes (corridos lo que se corren en la cuenta entera) */
export function pesa(d, k, o = {}) {
  const d2 = conEquipo(d, k), B0 = o.B || null, sale = (B) => { const l = B.wood || B.ballast > 0.5 || B.aft > 0.5 ? (B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? -B.aft : 0) : 0, q = conPeso(d2, B); return { d: q, B, kg: +q.mass.target_g / 1000, cg: B.cg, xb: B.xBest, plomo: l, cabe: B.cabe !== false }; };
  if (d2 === d && B0 && !B0.wait) return sale(B0);
  const eq = (x) => { return equilibrio(x, { getAf: o.getAf, T: T_(x), method: 'print3d', servos: o.servos || null, pieces: o.pieces || null }); };
  const N = eq(d2); if (!B0 || B0.src === 'est') return sale(N); if (B0.wait || !B0.E) return { d: d2, B: B0, kg: +d2.mass.target_g / 1000, cg: B0.cg, xb: null, plomo: 0, cabe: true };
  const V = eq(d), suma = (L) => L.reduce((a, [g, x]) => [a[0] + g, a[1] + g * x], [0, 0]), kit = (B) => suma(B.parts.filter((p) => ['motor', 'variador', 'receptor'].includes(p[2]))), a0 = kit(V), a1 = kit(N), G = grupo(k), nb = B0.E.nb || 1, b0 = nb * B0.E.batt.g, b1 = nb * G.bat.g;
  const lead0 = B0.wood ? B0.ballast + B0.aft : 0, m = B0.M - lead0 - b0 + a1[0] - a0[0], q = B0.M * B0.cgGot - lead0 * B0.leadX - b0 * B0.xBest + a1[1] - a0[1], M = m + b1;
  let lo = B0.bmin + N.bmin - V.bmin, hi = B0.bmax + N.bmax - V.bmax; const cabe = B0.cabe && N.cabe !== false && lo <= hi + 1; if (lo > hi) lo = hi = (lo + hi) / 2; const x = clamp((M * B0.cg - q) / b1, lo, hi), cgGot = (q + b1 * x) / M, top = (B0.cg + B0.cgMax) / 2;
  const nose = B0.aft > 0.5 || !(B0.leadX < B0.cg) ? (N.ballast > 0.5 ? N.leadX : 14) : B0.leadX, tail = N.fw ? +d.wing.x + +d.wing.sweep + 0.8 * +d.wing.tip_chord : (d.fuselage && d.fuselage.on !== false ? +d.fuselage.length : 0.8 * +d.wing.span) - 20;
  const ballast = cgGot > top && M * (cgGot - B0.cg) / Math.max(20, B0.cg - nose) >= 0.005 * M ? M * (cgGot - B0.cg) / Math.max(20, B0.cg - nose) : 0, aft = cgGot < B0.cgMin ? M * (B0.cg - cgGot) / Math.max(20, tail - B0.cg) : 0, L = B0.wood ? ballast + aft : 0;
  const { alt: _a, otra: _o, ...r } = B0; return sale({ ...r, otra: null, E: { ...B0.E, batt: { ...G.bat, cells: k.s, mAh: k.mah } }, M: M + L, cgGot: L ? B0.cg : cgGot, xb: x, xBest: x, bmin: lo, bmax: hi, ballast, aft, leadX: aft ? tail : nose, cabe, ok: !ballast && !aft });
}

// ------------------------------------------------------------------ listas para elegir
/* [{motor, id, n, kv, g, s: [mín, máx], va: admite esa batería, pesado: demasiado para este avión}] por peso. El primero es el del avión; una turbina sólo se cambia por otra turbina */
export function motores(k) {
  const pes = (g) => !!k.M && k.n * g > 0.36 * k.M;                    // (= tengo_calc.js)
  if (k.motor.edf) return EDFS.map((e) => ({ motor: { edf: e[0] }, id: 'edf' + e[0], n: `EDF ${e[0]} mm`, kv: 0, g: e[4], s: [2, e[3]], va: k.s <= e[3], pesado: pes(e[4]) }));
  return [...MOTORES].sort((a, b) => a.g - b.g).map((m) => ({ motor: { id: m.id }, id: m.id, n: m.n, kv: m.kv, g: m.g, s: m.s, va: k.s >= m.s[0] && k.s <= m.s[1], pesado: pes(m.g) }));
}
/* hélices que caben, con lo que harían con ese motor y esa batería: [{D, P, T (g, cada motor), A, W, ok, why, med}] */
export function helices(k) {
  const m = motorK(k); if (!m) return []; const top = k.cabe || 18, L = [...HEL, ...(m.med || []).map((r) => [r[1], r[2]]), ...(k.D ? [[k.D, k.P]] : [])], vistas = new Set();
  return L.filter(([D, P]) => { const z = D + 'x' + P; if (vistas.has(z) || ((D > top + 0.01 || D < 0.5 * top) && !(D === k.D && P === k.P))) return false; vistas.add(z); return true; }).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([D, P]) => { const u = empuje(m, k.s, D, P); return { D, P, T: u.T, A: u.A, W: u.W, ok: u.ok, why: u.why, med: u.src === 'med' }; });
}
/* baterías que se venden, 2S a 6S, entre un tercio y el triple de la energía de la suya: [{s, mah, g, va: el motor admite esas celdas}] */
export function baterias(k) {
  const m = motorK(k), e = k.motor.edf ? EDFS.find((x) => x[0] === +k.motor.edf) : null, f = (k.fab || {}).bat || k, E0 = f.s * f.mah, L = [];
  for (let s = 2; s <= 6; s++) for (const mah of [...new Set([...MAH, ...(f.s === s ? [f.mah] : [])])].sort((a, b) => a - b)) { const x = s * mah / E0; if (x >= 0.33 && x <= 3) L.push({ s, mah, g: f.s === s && f.mah === mah && f.g ? f.g : pila(s, mah).g, va: e ? s <= e[3] : !m || (s >= m.s[0] && s <= m.s[1]) }); } return L;
}
/* al cambiar de motor (o de celdas): el mismo equipo con ese motor y, si la hélice de antes no le va, la que más empuja sin pasarse. Si ninguna le va, se queda la de antes: grupo() dirá por qué */
export function conMotor(k, motor, s = k.s) {
  const q = { ...k, motor, s }; if (motor.edf) return q; const m = motorK(q); if (!m) return q; if (q.D && empuje(m, s, q.D, q.P).ok) return q;
  const b = helices(q).filter((h) => h.ok).sort((x, y) => y.T - x.T)[0]; return b ? { ...q, D: b.D, P: b.P } : q;
}
/* «Otro: medida y KV»: ¿se entiende? → {g, s, A, W} de ese motor o null */
export const aMano = (q) => { const m = motorAMano(q) || raro(q); return m ? { g: m.g, s: m.s, A: m.A, W: m.W } : null; };
