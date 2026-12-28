// Volar con amigos: la conexión (app/static/plane/sim_red.js) sin navegador ni servidor. Uso: node docs/avion/tests/test_sim_red.mjs
// El reloj, los temporizadores y el WebSocket son de mentira: diez minutos de vuelo tardan un instante y salen siempre igual.
import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url'; import { readFileSync } from 'node:fs';
const AQUI = path.dirname(fileURLToPath(import.meta.url)), SRC = readFileSync(path.join(AQUI, '../../../app/static/plane/sim_red.js')), R = await import('data:text/javascript;base64,' + SRC.toString('base64'));
const { codifica, descodifica, abrePaquete, gira, pista, red, limpiaSala, limpiaNombre, BYTES, BANDERAS: B } = R;
let n = 0, mal = 0; const si = (t, c, x = '') => { n++; mal += !c; console.log(`${c ? 'OK ' : 'MAL'} ${t} ${x}`); }, cerca = (a, b, e) => a.every((v, k) => Math.abs(v - b[k]) <= e), giroDe = (a, b) => 2 * Math.acos(Math.min(1, Math.abs(a.reduce((s, v, k) => s + v * b[k], 0)))) * 180 / Math.PI;
const azar = (s) => () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

console.log('--- los 40 bytes');
{
  const E = { pos: [-22.125, 341.5, -87.0625], q: [0.5, -0.5, 0.5, -0.5], vel: [12.34, -7.89, 0.05] }, m = { ail: -1, ele: 0.5, rud: 1, flap: 0.25, thr: 0.6 }, b = codifica(E, m, B.vuela | B.tren, 65535, 4294967295.7), d = descodifica(new DataView(b)), D = new DataView(b);
  si('mide 40 y empieza por 1', b.byteLength === 40 && BYTES === 40 && D.getUint8(0) === 1 && D.getUint8(39) === 0); si('sitios y orden de los bytes (little-endian), como dice el contrato', D.getUint8(1) === 17 && D.getUint16(2, true) === 65535 && D.getUint32(4, true) === 4294967295 && D.getFloat32(8, true) === -22.125 && D.getInt16(20, true) === 16384 && D.getInt16(28, true) === 1234 && D.getInt8(34) === -127 && D.getUint8(38) === 153);
  si('ida y vuelta: sitio exacto, giro < 0,01°, velocidad al cm/s, mandos al 1 %', cerca(d.pos, E.pos, 1e-6) && giroDe(d.q, E.q) < 0.01 && cerca(d.vel, E.vel, 0.0051) && cerca([d.mandos.ail, d.mandos.ele, d.mandos.rud, d.mandos.flap, d.gas], [-1, 0.5, 1, 0.25, 0.6], 0.005) && d.banderas === 17 && d.seq === 65535);
  si('lo que no es un número no sale', codifica({ ...E, pos: [NaN, 0, 0] }, m, 1, 0, 0) === null && codifica({ ...E, vel: [Infinity, 0, 0] }, m, 1, 0, 0) === null && codifica({ ...E, q: [0, 0, 0, 0] }, m, 1, 0, 0) === null && codifica(null, m, 1, 0, 0) === null);
  const x = descodifica(new DataView(codifica({ ...E, vel: [900, -900, 0] }, { ail: 7, thr: NaN }, 1, 0, 0))); si('lo que se pasa se queda en el tope, y un mando que falta vale 0', cerca(x.vel, [327.67, -327.67, 0], 0.01) && x.mandos.ail === 1 && x.gas === 0 && x.mandos.rud === 0);
  const p = new Uint8Array(2 + 80); p.set([2, 2]); p.set(new Uint8Array(b), 2); p[2] = 5; p.set(new Uint8Array(b), 42); p[42] = 7; const L = abrePaquete(p.buffer); si('paquete del servidor con dos', L.length === 2 && L[0].id === 5 && L[1].id === 7 && L[1].pos[1] === 341.5); si('paquete cortado o de otro tipo: nada', !abrePaquete(p.buffer.slice(0, 60)).length && !abrePaquete(b).length && !abrePaquete(new ArrayBuffer(0)).length);
  si('código y nombre', limpiaSala(' abcd-2345 ') === 'ABCD2345' && limpiaSala('ABCD234O') === null && limpiaSala('ABC') === null && limpiaSala(null) === null && limpiaNombre('  Ana\u0000\n\u202e  María  ' + 'x'.repeat(40)) === 'Ana María xxxxxx' && limpiaNombre(null) === '');
}

console.log('--- giros');
{
  const g = (a) => [Math.cos(a / 2), Math.sin(a / 2), 0, 0], r = Math.PI / 180, a = g(170 * r), b = g(190 * r).map((v) => -v), m = gira(a, b, 0.5);
  si('por el camino corto aunque el signo venga cambiado', giroDe(m, g(180 * r)) < 1e-4); si('  y nunca se aparta más de 10°', [0.1, 0.3, 0.7, 0.9].every((u) => giroDe(gira(a, b, u), g(180 * r)) <= 10)); si('casi iguales: sin dividir por cero', gira(a, a.map((v) => v), 0.5).every(Number.isFinite) && giroDe(gira(a, a.map((v) => -v), 0.5), a) < 1e-4);
}

/* un vuelo de verdad: círculo de 30 m a 15 m/s, subiendo y bajando, con el giro que toca */
const vuelo = (s) => { const w = 0.5, a = w * s, f = 0.45 * Math.sin(0.8 * s), c = Math.cos(a / 2), d = Math.sin(a / 2), cf = Math.cos(f / 2), sf = Math.sin(f / 2); return { pos: [30 * Math.sin(a), -30 * Math.cos(a), -20 + 4 * Math.sin(0.7 * s)], vel: [30 * w * Math.cos(a), 30 * w * Math.sin(a), 2.8 * Math.cos(0.7 * s)], q: [c * cf, c * sf, d * sf, d * cf].map((v) => (Math.floor(s * 3) % 2 ? -v : v)) }; };
/* manda 15/s desde un reloj distinto, por una red mala, y mira cada 1/60 s. → errores frente a donde debía estar */
function prueba({ seg = 40, demora = 40, jit = 0, pierde = 0, orden = false, reloj = 0, deriva = 0, seq0 = 0, semilla = 1 }) {
  const al = azar(semilla), P = pista(), cola = [], h = 1000 / 15; let sq = seq0, ultima = 0; for (let k = 0; k * h < seg * 1000; k++) { const t = 1000 + k * h, ms = Math.floor(reloj + t * (1 + deriva)); if (al() < pierde) { sq++; continue; } let ll = t + demora + al() * jit; if (orden) { ll = Math.max(ll, ultima); ultima = ll; } cola.push([ll, descodifica(new DataView(codifica(vuelo(t / 1000), {}, 1, sq++ & 65535, ms % 4294967296)))]); }
  cola.sort((a, b) => a[0] - b[0]); let i = 0, eP = [], eQ = 0, salto = 0, ant = null, fin = 0; for (let t = 1000; t < seg * 1000; t += 1000 / 60) { while (i < cola.length && cola[i][0] <= t) { P.llega(cola[i][1], cola[i][0]); i++; } const e = P.en(t); if (!e || t < 6000) { ant = null; continue; }
    const cuando = ((t - P.des - P.retraso) - reloj) / (1 + deriva) / 1000, v = vuelo(cuando); eP.push(Math.hypot(...e.pos.map((x, k) => x - v.pos[k]))); eQ = Math.max(eQ, giroDe(e.q, v.q)); if (ant) salto = Math.max(salto, Math.abs(Math.hypot(...e.pos.map((x, k) => x - ant[k])) - 15.1 / 60)); ant = e.pos; fin = t - cuando * 1000; if (!e.pos.every(Number.isFinite) || !e.q.every(Number.isFinite)) eP.push(1e9); }
  eP.sort((a, b) => a - b); return { max: eP[eP.length - 1], p99: eP[Math.floor(0.99 * eP.length)], eQ, salto, fin, retraso: P.retraso };
}
const dice = (r) => `(peor ${r.max.toFixed(3)} m, 99 % ${r.p99.toFixed(3)} m, giro ${r.eQ.toFixed(1)}°, tirón ${(r.salto * 100).toFixed(1)} cm, se ve ${r.fin.toFixed(0)} ms después)`;
console.log('--- red mala');
{
  let r = prueba({}); si('red buena: a menos de 2 cm y 1° de donde estaba', r.max < 0.02 && r.eQ < 1, dice(r)); si('  y con unos 150 ms sobre el viaje', Math.abs(r.fin - 190) < 25);
  r = prueba({ seq0: 65500 }); si('el contador de paquetes da la vuelta (65535 → 0)', r.max < 0.02, dice(r)); r = prueba({ reloj: 4294967296 - 15000 }); si('el reloj de quien envía da la vuelta (32 bits)', r.max < 0.02, dice(r)); r = prueba({ reloj: 1.7e9 }); si('relojes que marcan horas distintas', r.max < 0.02, dice(r)); r = prueba({ seg: 600, deriva: 0.0002 }); si('10 minutos con un reloj que adelanta (200 partes por millón)', r.max < 0.03 && Math.abs(r.fin - 190) < 60, dice(r)); r = prueba({ seg: 600, deriva: -0.0002 }); si('  y otro que atrasa', r.max < 0.03 && Math.abs(r.fin - 190) < 60, dice(r));
  r = prueba({ jit: 60 }); si('llegan con 0-60 ms de más, desordenados', r.max < 0.03, dice(r)); r = prueba({ pierde: 0.1 }); si('se pierde el 10 %', r.p99 < 0.1 && r.max < 0.3 && r.salto < 0.12, dice(r));
  for (const s of [1, 2, 3]) { r = prueba({ jit: 300, semilla: s }); si(`0-300 ms de más, desordenados (${s})`, r.p99 < 0.15 && r.max < 0.8 && r.salto < 0.12, dice(r)); r = prueba({ jit: 300, pierde: 0.1, semilla: s, reloj: 9e8 }); si(`  y se pierde el 10 % (${s})`, r.p99 < 0.25 && r.max < 1.2 && r.salto < 0.12, dice(r)); r = prueba({ jit: 300, orden: true, semilla: s }); si(`  o en fila, como llega por un WebSocket (${s})`, r.p99 < 0.3 && r.max < 1.2 && r.salto < 0.12, dice(r)); }
}
console.log('--- sin noticias, en pausa, vuelta a empezar');
{
  const e = (t, x, o = {}) => ({ banderas: 1, seq: Math.round(t / 50), ms: t, pos: [x, 0, -10], q: [1, 0, 0, 0], vel: [20, 0, 0], mandos: { ail: 0, ele: 0, rud: 0, flap: 0 }, gas: 0.5, ...o }), corre = (P, a, b) => { let r; for (let t = a; t <= b; t += 10) r = P.en(t); return r; };
  let P = pista(); for (let t = 0; t <= 1000; t += 50) P.llega(e(t, t / 50), t); let r = corre(P, 1000, 2500); si('sin paquetes sigue 250 ms y se queda ahí', Math.abs(r.pos[0] - 25) < 0.05, `${r.pos[0].toFixed(2)} m (20 + 5)`); si('  a los 1,5 s aún no es «viejo»; pasados 3 s, sí', !r.viejo && corre(P, 2500, 4050).viejo);
  si('el mismo paquete dos veces cuenta una', P.llega(e(1000, 20), 4100) === false);
  P = pista(); for (let t = 0; t <= 1000; t += 50) P.llega(e(t, 7, { banderas: 1 | 8 }), t); r = corre(P, 1000, 1600); si('en pausa no se mueve aunque la velocidad diga 20 m/s', Math.abs(r.pos[0] - 7) < 1e-6);
  P = pista(); let peor = 0; for (let t = 0; t <= 3000; t += 10) { if (t % 50 === 0) P.llega(e(t, 0.35 * t / 50), t); const q = P.en(t); if (t > 600) peor = Math.max(peor, Math.abs(q.pos[0] - 0.35 * (t - P.des - P.retraso) / 50)); } si('a cámara lenta va suave', peor < 0.02, `${(peor * 100).toFixed(1)} cm`);
  P = pista(); let medio = 0; for (let t = 0; t <= 2000; t += 10) { if (t % 50 === 0) P.llega(e(t, t < 1000 ? 300 + t / 50 : -22, t < 1000 ? {} : { vel: [0, 0, 0] }), t); const q = P.en(t); if (q.pos[0] < 299 && q.pos[0] > -21) medio++; } si('al volver a la pista salta, no cruza el campo', medio === 0);
  P = pista(); for (let t = 0; t <= 1000; t += 50) P.llega(e(t, t / 50), t); P.llega(e(500000, 99, { seq: 3 }), 1100); si('otra página, otro reloj: empieza de cero', Math.abs(corre(P, 1100, 1240).pos[0] - 99) < 0.01);
}

// ------------------------------------------------------------------ la conexión
class Reloj { constructor() { this.t = 5000; this.L = []; this.n = 0; } pon = (f, ms) => { this.L.push({ n: ++this.n, t: this.t + ms, f }); return this.n; }; quita = (n) => { this.L = this.L.filter((x) => x.n !== n); }; ve(ms, cada = null, paso = 1000 / 60) { const fin = this.t + ms; while (this.t < fin) { const s = Math.min(fin, this.t + paso); for (;;) { const x = this.L.filter((q) => q.t <= s).sort((a, b) => a.t - b.t)[0]; if (!x) break; this.quita(x.n); this.t = Math.max(this.t, x.t); x.f(); } this.t = s; if (cada) cada(s); } } }
function monta(o = {}, { responde = true, dentro = {} } = {}) {
  const K = new Reloj(), W = [], O = {}, doc = { hidden: false, addEventListener: (k, f) => { O[k] = f; }, removeEventListener: (k) => { delete O[k]; } }, C = { responde, no: null, dentro, muerto: false };
  class WS { constructor(u) { this.u = u; this.readyState = 0; this.out = []; this.txt = []; this.nacio = K.t; this.bufferedAmount = 0; W.push(this); K.pon(() => { if (this.readyState > 1) return; if (C.muerto) { this.readyState = 3; this.onclose && this.onclose({}); return; } this.readyState = 1; this.onopen && this.onopen(); }, 5); } send(d) { if (typeof d === 'string') { const q = JSON.parse(d); this.txt.push([K.t, q]); if (q.t === 'hola' && C.responde) this.di(C.no ? { t: 'no', por: C.no } : { t: 'dentro', sala: q.sala || 'ABCD2345', yo: 0, otros: [], ...C.dentro }); } else this.out.push([K.t, descodifica(new DataView(d))]); } di(q) { this.onmessage && this.onmessage({ data: q instanceof ArrayBuffer ? q : JSON.stringify(q) }); } close() { this.readyState = 3; } corta() { this.readyState = 3; this.onclose && this.onclose({}); } }
  const ev = [], r = red({ sala: null, nombre: 'Ana', avion: { a: 1 }, alCambiar: (x, q) => ev.push([K.t, x.estado, q]), ...o, _: { WebSocket: WS, reloj: () => K.t, pon: K.pon, quita: K.quita, doc, win: null, url: 'ws://x/api/fly', azar: () => 0.5 } }); return { K, W, O, doc, C, r, ev, ve: (h) => { doc.hidden = h; O.visibilitychange && O.visibilitychange(); } };
}
const E0 = { pos: [1, 2, -3], q: [1, 0, 0, 0], vel: [10, 0, 0] };
console.log('--- saludo y ritmo');
{
  const { K, W, r, ev, C } = monta(); si('empieza conectando', r.estado === 'conectando'); K.ve(20); const h = W[0].txt[0][1]; si('saludo', h.t === 'hola' && h.v === 1 && h.sala === null && h.nombre === 'Ana' && h.avion.a === 1 && /^[a-z0-9]{24}$/.test(h.llave) && Object.keys(h)[0] === 't'); si('dentro, con el código que da el servidor', r.estado === 'dentro' && r.sala === 'ABCD2345' && r.yo === 0 && ev.at(-1)[2].t === 'dentro' && ev.at(-1)[2].otraVez === false);
  const cuenta = (ms, b, paso) => { const a = W[0].out.length; K.ve(ms, () => r.envia(E0, { thr: 1 }, b), paso); return W[0].out.length - a; }; let v = cuenta(10000, 1); si('volando, 15 por segundo a 60 cuadros', v >= 145 && v <= 152, `${v / 10}/s`); v = cuenta(10000, 1, 1000 / 144); si('  a 144 cuadros', v >= 145 && v <= 155, `${v / 10}/s`); v = cuenta(10000, 1, 1000 / 40); si('  a 40 cuadros', v >= 130 && v <= 155, `${v / 10}/s`); v = cuenta(20000, 1 | 8); si('en pausa, 1 cada 2 s (y el cambio sale enseguida)', v >= 10 && v <= 12, `${v} en 20 s`); v = cuenta(20000, 0); si('antes de volar, igual', v >= 10 && v <= 12, `${v}`);
  const q = W[0].out.map((x) => x[1].seq); si('contador seguido', q.every((x, i) => x === (i & 65535)));
  W[0].bufferedAmount = 9000; v = cuenta(5000, 1); si('la red no da abasto: no se hace cola', v === 0); K.ve(11000, () => r.envia(E0, {}, 1)); si('  y a los 15 s vuelve a conectar', W.length >= 2, `${W.length} conexiones`); void C;
  r.cierra(); const m = W.length; K.ve(60000); si('al salir no vuelve ni deja temporizadores', r.estado === 'fuera' && W.length === m && K.L.filter((x) => x.f.name !== '').length === 0, `${K.L.length}`);
}
{
  const { K, W, r, ev } = monta({ sala: 'wxyz2345' }, { dentro: { yo: 2, otros: [{ id: 0, nombre: 'Leo<b>\u0007', avion: { x: 1 } }] } }); K.ve(20); si('entra en la sala pedida, con quien ya estaba', r.sala === 'WXYZ2345' && r.otros.get(0).nombre === 'Leo<b>' && r.otros.get(0).avion.x === 1);
  W[0].di({ t: 'entra', id: 1, nombre: '', avion: {} }); W[0].di({ t: 'nombre', id: 1, nombre: 'Bea' }); W[0].di({ t: 'avion', id: 1, avion: { y: 2 } }); W[0].di({ t: 'entra', id: 2, nombre: 'yo mismo', avion: {} }); W[0].di('basura'); W[0].onmessage({ data: '{mal' }); si('entra, nombre, avión', r.otros.size === 2 && r.otros.get(1).nombre === 'Bea' && r.otros.get(1).avion.y === 2 && ev.slice(-3).map((x) => x[2].t).join() === 'entra,nombre,avion');
  const paq = (...L) => { const p = new Uint8Array(2 + 40 * L.length); p.set([2, L.length]); L.forEach(([id, E, s], k) => { p.set(new Uint8Array(codifica(E, { ail: 0.5, thr: 0.5 }, 1, s, K.t)), 2 + 40 * k); p[2 + 40 * k] = id; }); return p.buffer; };
  for (let k = 0; k < 20; k++) { W[0].di(paq([1, E0, k], [2, E0, k], [6, E0, k], [0, { ...E0, pos: [9000, 0, 0] }, k])); K.ve(66); } const M = r.muestra(K.t); si('sólo se enseña a quien está, no a mí, ni a un desconocido, ni a quien está a 9 km', M.length === 1 && M[0].id === 1 && Math.abs(M[0].mandos.ail - 0.5) < 0.01 && M[0].viejo === false && cerca(M[0].pos, E0.pos, 0.1)); si('un reloj que no es el de la página no rompe nada', r.muestra(1.7e12).length === 1);
  W[0].di({ t: 'sale', id: 1 }); si('sale', !r.otros.has(1) && !r.muestra(K.t).length && ev.at(-1)[2].nombre === 'Bea');
  r.cambiaNombre('Un nombre larguísimo de verdad'); K.ve(3000); const a = W[0].txt.length; for (let k = 1; k <= 5; k++) { r.cambiaAvion({ k }); K.ve(100); } K.ve(6000); const T = W[0].txt.slice(a).filter((x) => x[1].t === 'avion'); si('cambiar de avión 5 veces seguidas: el primero y el último, con 2 s entre medias', T.length === 2 && T[0][1].avion.k === 1 && T[1][1].avion.k === 5 && T[1][0] - T[0][0] >= 2000); si('nombre recortado a 16', [...W[0].txt.find((x) => x[1].t === 'nombre')[1].nombre].length <= 16);
}
{
  const { K, W, r } = monta({}, { responde: false }); K.ve(8); r.cambiaAvion({ nuevo: 1 }); r.cambiaNombre('Eva'); W[0].di({ t: 'dentro', sala: 'ABCD2345', yo: 0, otros: [] }); K.ve(3000); si('avión y nombre cambiados mientras entraba: se mandan al entrar', W[0].txt.some((x) => x[1].t === 'avion' && x[1].avion.nuevo) && W[0].txt.some((x) => x[1].t === 'nombre' && x[1].nombre === 'Eva'));
}
console.log('--- pestaña escondida');
{
  const { K, W, r, ve } = monta(); K.ve(20); K.ve(2000, () => r.envia(E0, {}, 1)); const a = W[0].out.length; ve(true); K.ve(100000, () => r.envia(E0, {}, 1)); const L = W[0].out.slice(a); si('al esconderla, un «en pausa»; luego sólo un latido cada 20 s', L.length === 6 && L[0][1].banderas === 9 && L.slice(1).every((x, k) => Math.abs(x[0] - L[k][0] - 20000) < 300), `${L.length} en 100 s`);
  const c = W.length; W[0].corta(); K.ve(120000); si('si se corta escondida, no insiste', W.length === c && r.estado === 'reconectando'); ve(false); K.ve(50); si('  y al volver a mirarla entra enseguida', r.estado === 'dentro' && W.length === c + 1); const b = W.at(-1).out.length; K.ve(1000, () => r.envia(E0, {}, 1)); si('  y sigue a 15 por segundo', W.at(-1).out.length - b >= 14);
}
{
  const { K, W } = monta(); K.ve(65000); si('dentro y sin nada que mandar (cargando el avión): también da señales de vida', W[0].txt.filter((x) => x[1].t === 'latido').length >= 2);
}
console.log('--- se corta');
{
  const { K, W, r, C, ev } = monta({ sala: 'WXYZ2345' }); K.ve(15000); C.muerto = true; W[0].corta(); si('se corta: reconectando', r.estado === 'reconectando' && r.motivo === 'red'); K.ve(200000); const t = W.slice(1).map((w) => w.nacio), d = t.slice(1).map((x, k) => Math.round((x - t[k]) / 100) / 10); si('cada vez espera más, hasta 30 s', d.length > 6 && d.slice(0, 6).every((x, k) => k === 0 || x > d[k - 1] * 1.5 || x >= 29) && Math.max(...d) < 31, d.join(' ')); C.muerto = false; K.ve(31000); si('vuelve sola a la misma sala, con la misma llave', r.estado === 'dentro' && W.at(-1).txt[0][1].sala === 'WXYZ2345' && W.at(-1).txt[0][1].llave === W[0].txt[0][1].llave && ev.at(-1)[2].otraVez === true);
  K.ve(11000); const x = W.length; W.at(-1).corta(); K.ve(700); si('tras un rato bien, la espera vuelve a ser corta', W.length === x + 1 && r.estado === 'dentro'); W.at(-1).corta(); C.no = 'llena'; K.ve(6000); si('llena al volver (mi conexión de antes): insiste', r.estado === 'reconectando'); C.no = null; K.ve(12000); si('  y entra', r.estado === 'dentro');
}
for (const [por, e, mo] of [['llena', 'llena', ''], ['limite', 'limite', ''], ['mala', 'fuera', 'mala'], ['version', 'fuera', 'version']]) { const X = monta(); X.C.no = por; X.K.ve(60000); si(`«${por}» al llegar: se dice y no insiste`, X.r.estado === e && X.r.motivo === mo && X.W.length === 1); if (por === 'llena') { X.C.no = null; X.r.reintenta(); X.K.ve(50); si('  «Reintentar» entra', X.r.estado === 'dentro'); } }
{ const { K, W, r } = monta(); K.ve(20); W[0].readyState = 3; W[0].onclose({ code: 4001 }); K.ve(60000); si('otra conexión con mi llave: no se pelean', r.estado === 'fuera' && r.motivo === 'otra' && W.length === 1); }
{ const { K, W, r } = monta({}, { responde: false }); K.ve(13000); si('un servidor que no contesta: a los 12 s se prueba otra vez', W.length === 2 && r.estado === 'reconectando'); const X = monta(); X.C.muerto = true; X.ve(true); X.K.ve(10000); X.C.muerto = false; X.ve(false); X.K.ve(50); si('se escondió antes de llegar a entrar: entra al volver', X.r.estado === 'dentro'); }
console.log(mal ? `\n${mal} de ${n} MAL` : `\n${n} bien`); process.exit(mal ? 1 : 0);
