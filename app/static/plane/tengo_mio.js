// assist.mio = el equipo de la persona. Los cálculos de siempre lo leen; sin él, nada cambia. La misma cuenta: mech3d/aircraft_mio.py
//   {m:[g, W, KV, 'talla'], p:[pulgadas, paso], e:[A, g], b:[celdas, mAh, g, ancho, alto, largo], s:['9g', g], edf:[mm, empuje g, W, g], own:['motor','batt'…], n: cuántos motores tiene, si le faltan}
// sinMio() lo quita de todo lo que viaja.
const mat = (a) => ['lwpla', 'pla', 'petg'].includes(a.mat);
/* Las medidas de fábrica se rehicieron el 28 de diciembre de 2026 (cola fina, morro corto, batería normal). Un avión hecho antes (sin assist.v = 2) sigue con sus números
   de entonces: los de `antes` de su fila en data/types.json, y sin los que son nuevos. La misma regla en Python: aircraft_mio.py, tipo()
   Unos pocos tipos se retocaron después, el mismo día (tapa más larga que la batería, cápsula de foamboard): su fila lleva `v: 3`, y en `v2` lo que tenían los hechos con assist.v = 2.
   Los demás tipos siguen en 2: sus aviones, y todo lo ya calculado de ellos, no cambian */
export const MEDIDAS = 2, NUEVAS = ['morro', 'brazo', 'hueco', 'pila', 'cola', 'capsula', 'espuma', 'boca', 'corto'];
export const medidas = (T) => (T && T.v) || MEDIDAS;      // con qué medidas sale un avión nuevo de este tipo
const viejos = new WeakMap(), de2 = new WeakMap();
export function deAntes(T) { if (!viejos.has(T)) { const o = { ...T, ...T.antes }; for (const k of [...NUEVAS, 'antes', 'v', 'v2']) delete o[k]; viejos.set(T, o); } return viejos.get(T); }
function conV2(T) { if (!de2.has(T)) { const o = { ...T, ...T.v2 }; for (const k of ['v', 'v2', 'espuma', 'boca', 'corto']) delete o[k]; de2.set(T, o); } return de2.get(T); }
const suya = (T, a) => (!T || !T.antes || !a ? T : !(a.v >= MEDIDAS) ? deAntes(T) : T.v2 && a.v < medidas(T) ? conV2(T) : T);
export const conMio = (T0, a) => { const T = suya(T0, a); return T && a && (a.mio || mat(a)) ? { ...T, ...(a.mio ? { mio: a.mio } : {}), ...(mat(a) ? { material: a.mat } : {}) } : T; };
// un archivo abierto puede traer cualquier cosa: sólo cuentan números con sentido
const nums = (v, n, a = 0) => Array.isArray(v) && v.length >= n && v.slice(0, n).every((x) => typeof x === 'number' && x >= a && x < 1e5), texto = (s, n = 40) => (typeof s === 'string' ? s.replace(/[^\w .,×/-]/g, '').slice(0, n) : ''), SERVO = ['5g', '9g', 'mg90'];
export function mio(T, E) {
  const K = T && T.mio; if (!K || typeof K !== 'object') return E;
  const o = { ...E }, n = E.nm === undefined ? (E.P ? 1 : 0) : E.nm;
  if (nums(K.b, 6, 1)) { const [cells, mAh, g, w, h, len] = K.b; o.cells = cells; o.mAh = mAh; o.batt = { cells, mAh, g, w, h, len }; }
  if (n && E.edf && nums(K.edf, 4)) { const [d, Th, P, g] = K.edf; o.edf = { d, T: Th, P, cells: o.cells, g }; o.motor_g = g; o.Pm = P; o.P = P * n; }
  else if (n && !E.edf && nums(K.m, 3)) { o.motor_g = K.m[0]; o.Pm = K.m[1]; o.P = K.m[1] * n; o.kv = K.m[2]; o.size = texto(K.m[3], 8) || E.size; }
  if (n && !E.edf && nums(K.p, 1)) { o.propIn = K.p[0]; o.prop_mm = Math.round(K.p[0] * 25.4); o.prop_g = Math.round(0.00025 * o.prop_mm * o.prop_mm + 2); }
  if (n && nums(K.e, 2)) { o.amps = K.e[0]; o.esc_g = K.e[1]; }
  if (Array.isArray(K.s) && SERVO.includes(K.s[0]) && nums(K.s.slice(1), 1)) { o.servo = K.s[0]; o.servo_g = K.s[1]; }
  o.total = n * (o.motor_g + o.prop_g + o.esc_g) + (o.nb || 1) * o.batt.g + o.rx_g + o.nServo * o.servo_g + o.wires_g;
  return o;
}
export function sinMio(d) { if (!d || !d.assist || !d.assist.mio) return d; const { mio: _, ...a } = d.assist; return { ...d, assist: a }; }
/* «Qué comprar»: lo suyo, marcado; lo que falta, con la medida de la cuenta. Filas, enlaces y avisos, los de shop.js */
export function enCompras(P, L, lang) {
  const K0 = P && P.design && (P.design().assist || {}).mio; if (!K0 || typeof K0 !== 'object') return L; const de = (k, n) => (nums(K0[k], n) ? K0[k] : null), K = { m: de('m', 3), p: de('p', 2), e: de('e', 2), b: de('b', 6), edf: de('edf', 4), own: Array.isArray(K0.own) ? K0.own : [], fn: texto(K0.fn) }; const es = lang === 'es', own = new Set(K.own.filter((k) => k !== 'batt' || !((P.balance && P.balance()) || {}).alt)), n = (v) => (es ? String(v).replace('.', ',') : String(v)), tu = es ? ['Tu motor', 'Tu hélice', 'Tu variador', 'Tu batería', 'Tus servos', 'Tu turbina'] : ['Your motor', 'Your propeller', 'Your speed controller', 'Your battery', 'Your servos', 'Your fan'];
  const NM = { motor: K.m && `${tu[0]} · ${texto(K.m[3], 8)} ${K.m[2]} KV`, edf: K.edf && `${tu[5]} · ${K.edf[0]} mm`, prop: K.p && `${tu[1]} · ${n(K.p[0])} × ${n(K.p[1])}`, esc: K.e && `${tu[2]} · ${K.e[0]} A`, batt: K.b && `${tu[3]} · ${K.b[0]}S ${K.b[1]} mAh`, servo: tu[4] };
  const nn = [1, 2, 3].includes(K0.n) ? K0.n : 0, igual = { motor: K.m && [`${texto(K.m[3], 8)} ${K.m[2]} KV`, `${texto(K.m[3], 8)} ${K.m[2]}KV brushless motor`], edf: [] , esc: [] };
  return L.flatMap((x) => { if (x.cat === 'rprop' || (x.cat === 'batt' && x.qty > 1 && !own.has('batt'))) return x;      // (dos cuerpos: la hélice inversa no la tiene)
    if (x.cat === 'batt' && x.qty > 1 && K.b) return [{ ...x, name: NM.batt, mine: true, note: '', qty: 1 }, { ...x, name: `${K.b[0]}S ${K.b[1]} mAh`, q: `${K.b[0]}S ${K.b[1]}mAh LiPo battery`, qty: x.qty - 1, key: 'batt2' }];      // y dos baterías iguales: falta la segunda
    const k = x.cat === 'edf' ? 'motor' : x.cat; if (own.has(k) && NM[x.cat]) { const y = { ...x, name: NM[x.cat], mine: true, note: '' }, g = nn && nn < x.qty && igual[x.cat]; return g ? [{ ...y, qty: nn }, { ...x, ...(g[0] ? { name: g[0], q: g[1], note: '' } : {}), qty: x.qty - nn, key: x.cat + '2' }] : y; }
    if (x.cat === 'prop' && K.p) { const w = `${K.p[0]}x${K.p[1]}`; return { ...x, name: x.name.replace(/\d+(\.\d+)? × \d+(\.\d+)?/, `${n(K.p[0])} × ${n(K.p[1])}`), q: x.q.replace(/\d+(\.\d+)?x\d+(\.\d+)?/, w), why: '' }; }
    if (x.cat === 'motor' && K.fn) return { ...x, name: K.fn, q: `${K.fn} brushless motor` }; return x; });
}

// ------------------------------------------------------------------ medidas de fábrica: lo que usan sizing.js y sizing3.js (aquí, que no importa nada: si uno importara del otro, el navegador no arranca)
/* La capacidad que se compra. Hasta diciembre de 2026, la justa para el vuelo previsto: pilas de un 8 a un 11 % del peso, y el morro largo y el plomo hacían de contrapeso.
   Con T.pila, la normal de un avión de hélice: la de la lista que más se acerca a esa parte del peso, y nunca menos que la justa. La misma en aircraft_equilibrio.py y balsa_mass.py
   T.boca = [k, c]: el ala no deja abrir una tapa de más de k · envergadura − c (con su holgura ya quitada): si la batería es más larga, la siguiente más corta
   T.corto = [envergadura, k]: por debajo de esa envergadura, la justa es para k veces el vuelo previsto (el reactor de 70 cm: con más batería, la velocidad mínima pasa de 50 km/h) */
const largoPila = (cells, mAh) => Math.round(Math.min(200, Math.max(40, 3800 * mAh * cells * 3.7 / 1000 / (Math.round(30 + 0.002 * mAh) * Math.round(6.5 * cells + 0.0015 * mAh)))));      // (= pila() de equilibrio.js hasta 4S)
export function capacidad(T, L, need, cells, M, nb = 1, b = 0) {
  if (T.corto && b && b < T.corto[0]) need *= T.corto[1];
  const justa = L.find((v) => v >= need * 0.92) || L[L.length - 1]; if (!T.pila) return justa;
  const pide = Math.max(1, (T.pila * M / nb - 6) / (0.028 * cells)); let v = L[0]; for (const c of L) if (Math.abs(Math.log(c / pide)) < Math.abs(Math.log(v / pide)) - 1e-9) v = c;
  if (T.boca && b) while (v > L[0] && largoPila(cells, v) > T.boca[0] * b - T.boca[1]) v = L[L.indexOf(v) - 1];
  return Math.max(v, justa);
}
/* AJUSTE: cuerdas medias de CG que la batería tiene que poder mover hacia cada lado */
export const AJUSTE = 0.02;
// mm que le faltan a la batería para poder ajustar hacia los dos lados (+ hacia delante, − hacia atrás). lado = 1 o −1: lo de ese lado, con su signo aunque sobre (para buscar dónde se hace cero)
export function faltaSitio(B, c, lado = 0) {
  const aire = Math.min(AJUSTE * c * B.M / (B.E.batt.g * (B.E.nb || 1)), (B.bmax - B.bmin) / 2), del = B.bmin + aire - B.xb, atr = B.bmax - aire - B.xb;
  return lado ? (lado > 0 ? del : atr) : del > 0 ? del : atr < 0 ? atr : 0;
}
/* el sitio más cercano a m, entre a y z, donde deja de faltar sitio; si en ninguno, el extremo. err(x, lado) = faltaSitio con el ala en x: va casi recto, así que con dos o tres
   pruebas basta (cada una equilibra el avión entero: es lo lento al mover un número) */
export function busca(err, a, m, z) {
  const e0 = err(m); if (Math.abs(e0) < 0.5) return m; const s = Math.sign(e0), fin = s > 0 ? z : a, e1 = err(fin, s); if (e1 * s > 0) return fin;
  let p = m, ep = e0, q = fin, eq = e1; for (let i = 0; i < 7 && Math.abs(q - p) > 0.12; i++) { const h = Math.sign(q - p) * 0.05, x = i > 3 ? (p + q) / 2 : p + (q - p) * ep / (ep - eq) + h, y = Math.abs(x - p) >= Math.abs(q - p) ? (p + q) / 2 : x, e = err(y, s); if (e * s > 0) { p = y; ep = e; } else { q = y; eq = e; if (Math.abs(e) < 0.15) break; } } return q;
}
