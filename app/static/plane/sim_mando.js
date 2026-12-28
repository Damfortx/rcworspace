// Simulador — el control: radio por USB, mando de consola, teclado y dedos. Sin dibujar nada (eso es sim_mando_ui.js).
// lee() → {ail, ele, rud (−1…1), thr, flap, tren (0…1), aux[], fuego, pausa, reset, camara, lanzar, fpv, ok, nombre, fuente}. Signos: docs/avion/specs/interfaz_radio.md §1
// (ail + = derecha, ele + = palanca ATRÁS, rud + = derecha). Gamepad API: https://www.w3.org/TR/gamepad/ . Exponencial: s·(1−e) + e·s³, la misma de radio_links.py.
// Una radio con EdgeTX por USB («Classic») es un mando de 8 ejes (canales 1–8) y 24 botones (canales 9–32); en algunos sistemas llega como mando de consola y el gas (canal 3) sale por un gatillo, de 0 a 1.
const LS = 'mech3d.sim.mando', STICKS = ['ail', 'ele', 'rud'], FN = [...STICKS, 'thr'], AC = ['flap', 'tren', 'rec', 'fuego', 'pausa', 'reset', 'camara', 'lanzar', 'fpv'], EV = AC.slice(4), NUEVAS = { fuego: 7, fpv: 1 };      // NUEVAS: de fábrica en un mando de consola, RT dispara y B entra y sale de la vista FPV
const lim = (v, a = -1, b = 1) => (v < a ? a : v > b ? b : v), num = (v, d = 0) => (typeof v === 'number' && isFinite(v) ? v : d), ahora = () => performance.now();
const SRC = /^[ab]\d{1,2}(@.{1,200})?$/s, RADIO = /1209.{0,14}4f54|0483.{0,14}5710|edge ?tx|open ?tx|radiomaster|taranis|frsky|jumper|horus|tx16|tx12|boxer|zorro|flysky|spektrum|interlink|futaba|graupner/i;
export const FUNCIONES = FN, ACCIONES = AC;
/** Qué palanca lleva cada mando según el modo: [lado, eje]. */
export const palanca = (modo, f) => ({ 1: { ele: 'Ly', rud: 'Lx', thr: 'Ry', ail: 'Rx' }, 2: { thr: 'Ly', rud: 'Lx', ele: 'Ry', ail: 'Rx' }, 3: { ele: 'Ly', ail: 'Lx', thr: 'Ry', rud: 'Rx' }, 4: { thr: 'Ly', ail: 'Lx', ele: 'Ry', rud: 'Rx' } }[modo] || palanca(2))[f];

// ------------------------------------------------------------------ lo guardado (por control, en este navegador)
const aj0 = (c) => ({ alto: 1, bajo: 0.6, expo: c === 'consola' ? 0.3 : 0, zona: c === 'consola' ? 0.08 : 0, trim: 0 });
let G = { v: 1, usar: null, modo: 2, mandos: {} };
function limpiaCfg(c) {                                         // lo que viene del navegador o de un archivo: sólo lo que se entiende
  if (!c || typeof c !== 'object') return null; const s = (x) => (typeof x === 'string' && SRC.test(x) ? x : null), o = { v: 1, clase: ['radio', 'consola', 'otro'].includes(c.clase) ? c.clase : 'otro', hecho: !!c.hecho, modo: [1, 2, 3, 4].includes(c.modo) ? c.modo : 2, f: {}, par: null, ac: {}, aj: {} };
  for (const k of FN) { const f = (c.f || {})[k], q = f && s(f.src); if (q) o.f[k] = { src: q, min: num(f.min, -1), cen: num(f.cen), max: num(f.max, 1), ...(k === 'thr' && f.suma ? { suma: true } : {}) }; }
  const p = c.par; if (p && Array.isArray(p.de) && p.de.length === 2 && p.de.every((k) => STICKS.includes(k)) && p.de[0] !== p.de[1] && Array.isArray(p.src) && p.src.length === 2 && p.src.every(s) && Array.isArray(p.M) && p.M.length === 2 && p.M.every((r) => Array.isArray(r) && r.length === 2 && r.every((v) => isFinite(v))) && Math.abs(p.M[0][0] * p.M[1][1] - p.M[0][1] * p.M[1][0]) > 0.02) o.par = { de: [...p.de], src: [...p.src], cen: [num((p.cen || [])[0]), num((p.cen || [])[1])], M: p.M.map((r) => r.map(Number)) };
  for (const k of AC) { const a = (c.ac || {})[k]; if (!a || !Array.isArray(a.srcs) || !a.srcs.length || a.srcs.length > 6 || !a.srcs.every(s)) continue; o.ac[k] = { srcs: [...a.srcs], pos: Array.isArray(a.pos) && a.pos.length > 1 && a.pos.length < 9 ? a.pos.map(String) : null, min: num(a.min, -1), max: num(a.max, 1), modo: ['sigue', 'toque', 'cambio'].includes(a.modo) ? a.modo : 'sigue', inv: !!a.inv };
    if (!EV.includes(k) && o.ac[k].modo === 'toque' && (o.clase === 'radio' || o.clase === 'otro' && a.srcs[0][0] === 'a')) o.ac[k].modo = 'sigue'; }      // un interruptor de radio manda por su POSICIÓN: quien lo asigna suele subirlo y bajarlo, y no por eso es un pulsador
  if (o.clase === 'consola') { if (c.n !== 2) { const u = [...Object.values(o.f).map((f) => f.src), ...Object.values(o.ac).flatMap((a) => a.srcs), ...(o.par ? o.par.src : [])]; for (const [k, b] of Object.entries(NUEVAS)) if (!o.ac[k] && !u.includes('b' + b)) o.ac[k] = { srcs: ['b' + b], pos: ['0', '1'], min: -1, max: 1, modo: 'toque', inv: false }; } o.n = 2; }      // guardado antes de que hubiera disparos: se añaden donde el botón está libre, una sola vez. A una radio no se le toca nada
  for (const k of STICKS) { const a = (c.aj || {})[k] || {}, d = aj0(o.clase); o.aj[k] = { alto: lim(num(a.alto, d.alto), 0.1, 1.5), bajo: lim(num(a.bajo, d.bajo), 0.1, 1.5), expo: lim(num(a.expo, d.expo), 0, 1), zona: lim(num(a.zona, d.zona), 0, 0.4), trim: lim(num(a.trim), -0.4, 0.4) }; }
  return o;
}
try { const q = JSON.parse(localStorage.getItem(LS) || 'null'); if (q && q.v === 1) { G.usar = typeof q.usar === 'string' ? q.usar : null; G.modo = [1, 2, 3, 4].includes(q.modo) ? q.modo : 2; for (const [k, c] of Object.entries(q.mandos || {})) { const l = limpiaCfg(c); if (l) G.mandos[k] = l; } } } catch (e) { /* guardado roto: se empieza de cero */ }
export function guarda() { try { localStorage.setItem(LS, JSON.stringify(G)); return true; } catch (e) { return false; } }

// ------------------------------------------------------------------ los controles enchufados
export function nombre(id) { const s = String(id || '').replace(/\s*\((?:standard gamepad\s*)?(?:vendor:[^)]*)?\)\s*/gi, ' ').replace(/^[0-9a-f]{1,4}-[0-9a-f]{1,4}-/i, '').replace(/\s+/g, ' ').replace(/^(open|edge)tx (?=\S)/i, '').trim().replace(/ joystick$/i, ''); return s || 'USB'; }
export const clase = (p) => (RADIO.test(p.id) ? 'radio' : p.mapping === 'standard' ? 'consola' : 'otro');
const NOES = /passthrough|\bmouse\b|\bkeyboard\b|touchpad|trackpad|digitizer|accelerometer|motion sensors|beef.{0,14}dead/i;   // ratones, teclados y sensores que Linux enseña como si fueran un control
function pads() { let l = []; try { l = navigator.getGamepads ? [...navigator.getGamepads()] : []; } catch (e) { /* prohibido en este marco */ } return l.filter((p) => p && p.connected !== false && p.axes && p.axes.length > 1 && (p.axes.length > 2 || p.buttons.length > 3) && !NOES.test(p.id)); }
const boton = (b) => (typeof b === 'number' ? b : b ? (b.value || (b.pressed ? 1 : 0)) : 0);
const crudoDe = (p, s) => { const i = parseInt(s.slice(1), 10); return s[0] === 'a' ? num(p.axes[i]) : boton(p.buttons[i]); };
const quieto = new Map(), movido = new Map();                    // por índice: cómo estaba y cuándo se movió por última vez
let act = null, actId = null, perdido = null, forzado = null, fijo = 0, ultimo = 'teclado';
const oye = {}; export function on(ev, fn) { (oye[ev] = oye[ev] || new Set()).add(fn); return () => oye[ev].delete(fn); }
const avisa = (ev, x) => { for (const f of oye[ev] || []) try { f(x); } catch (e) { console.error(e); } };

/** Apunta qué controles se han movido y cuándo. */
function vigila(l, t) {
  for (const p of l) { const v = [...p.axes.map(num), ...p.buttons.map(boton)], q = quieto.get(p.index); if (!q || q.id !== p.id || q.v.length !== v.length) { quieto.set(p.index, { id: p.id, v }); movido.delete(p.index); continue; } if (v.some((x, i) => Math.abs(x - q.v[i]) > 0.25)) { movido.set(p.index, t); q.v = v; } }
  for (const i of [...quieto.keys()]) if (!l.some((p) => p.index === i)) { quieto.delete(i); movido.delete(i); }
}
const tras = (l, t0) => l.filter((x) => movido.has(x.index) && movido.get(x.index) > t0).sort((a, b) => movido.get(b.index) - movido.get(a.index))[0] || null;
/** Mira qué hay enchufado y decide cuál manda: el elegido a mano; si no, el que ya mandaba; si ése nunca se ha movido, el que se mueva. */
function mira(t = ahora()) {
  const l = pads(); vigila(l, t); const antes = act; let p = (G.usar && l.find((x) => x.id === G.usar)) || l.find((x) => x.index === act && x.id === actId) || (perdido && l.find((x) => x.id === perdido.id)) || null;
  if (!(p && (G.usar === p.id || movido.has(p.index)))) { const m = l.filter((x) => movido.has(x.index)).sort((a, b) => movido.get(b.index) - movido.get(a.index))[0]; p = m || p || l.find((x) => clase(x) === 'radio') || l.find((x) => clase(x) === 'consola') || l[0] || null; }
  if (actId && !l.some((x) => x.id === actId) && !perdido) { perdido = { id: actId, nombre: nombre(actId), t }; act = null; avisa('desenchufa', perdido); }
  if (perdido && p && p.id === perdido.id) { perdido = null; act = p.index; actId = p.id; avisa('enchufa', { id: p.id, nombre: nombre(p.id) }); return p; }
  if (perdido) { p = tras(l, perdido.t); if (!p) return null; perdido = null; }      // se fue el que mandaba: otro sólo toma el avión si la persona lo mueve después (cambió de radio) o lo dice (usa())
  if (p) { act = p.index; if (actId !== p.id) { actId = p.id; ref.clear(); avisa(antes == null ? 'enchufa' : 'cambia', { id: p.id, nombre: nombre(p.id) }); } }
  return p;
}
export function lista() { const a = mira(), l = pads(); return l.map((p) => ({ index: p.index, id: p.id, nombre: nombre(p.id), clase: clase(p), ejes: p.axes.length, botones: p.buttons.length, activo: !!a && a.index === p.index, movido: movido.has(p.index) })); }
/** usa(índice | 'teclado' | 'dedos' | null): elegir a mano; null = automático. */
export function usa(q) { perdido = null; fijo = ahora(); if (typeof q === 'number') { const p = pads().find((x) => x.index === q); if (!p) return false; forzado = null; G.usar = p.id; act = p.index; if (actId !== p.id) { actId = p.id; ref.clear(); } guarda(); return true; } forzado = q === 'teclado' || q === 'dedos' ? q : null; if (forzado || q == null) { G.usar = null; act = actId = null; } return true; }

/** Deja de estar fijado al teclado o a los dedos (al abrir la pantalla del control con uno enchufado). */
export function suelta() { if (pads().length) forzado = null; }

export function defecto(p, modo = G.modo) {
  const c = clase(p), e = (src, inv, x = {}) => ({ src, min: inv ? 1 : -1, cen: 0, max: inv ? -1 : 1, ...x }), o = { clase: c, modo, hecho: false, f: {}, ac: {}, aj: {} }, st = p.mapping === 'standard';
  if (c === 'consola') {
    const S = { Lx: ['a0', 0], Ly: ['a1', 0], Rx: ['a2', 0], Ry: ['a3', 0] };                                            // en estos mandos, abajo = +
    for (const k of STICKS) o.f[k] = e(...S[palanca(modo, k)]); o.f.thr = e(S[palanca(modo, 'thr')][0], 1, { suma: true });   // la palanca vuelve sola al centro: sube y baja el gas y se queda
    const b = (i, m) => ({ srcs: ['b' + i], pos: ['0', '1'], modo: m }); o.ac = { lanzar: b(0, 'toque'), tren: b(2, 'toque'), camara: b(3, 'toque'), rec: b(4, 'toque'), flap: b(5, 'toque'), reset: b(8, 'toque'), pausa: b(9, 'toque') };
  } else if (c === 'radio' && st) o.f = { ail: e('a0'), ele: e('a1', 1), thr: { src: 'b6', min: 0, cen: 0, max: 1 }, rud: e('a2') };
  else o.f = { ail: e('a0'), ele: e('a1', 1), thr: e('a2'), rud: e('a3') };                                               // AETR; en EdgeTX el elevador hacia delante es +
  for (const k of FN) { const f = o.f[k], i = parseInt(f.src.slice(1), 10); if (i >= (f.src[0] === 'a' ? p.axes : p.buttons).length) delete o.f[k]; }
  return limpiaCfg(o);
}
const base = new Map();
export function cfg(p = mira()) { if (!p) return null; if (G.mandos[p.id]) return G.mandos[p.id]; if (!base.has(p.id)) base.set(p.id, defecto(p)); return base.get(p.id); }
/** Cambia y guarda lo de un control. fn(cfg) lo modifica. */
export function pon(fn, p = mira()) { if (!p) return null; const c = JSON.parse(JSON.stringify(cfg(p))), r = limpiaCfg(fn(c) || c); G.mandos[p.id] = r; ref.clear(); guarda(); return r; }
export function borra(p = mira()) { if (!p) return; delete G.mandos[p.id]; base.delete(p.id); ref.clear(); guarda(); }
export const modo = () => { const c = cfg(); return c ? c.modo : G.modo; };
export function ponModo(m) { if (![1, 2, 3, 4].includes(m)) return; G.modo = m; const p = mira(); if (p) { const c = cfg(p); if (!c.hecho && c.clase === 'consola') { const d = defecto(p, m); pon((x) => { x.f = d.f; x.modo = m; }, p); } else pon((x) => { x.modo = m; }, p); } guarda(); }
export function invierte(f, p = mira()) { return pon((c) => { const q = c.par && c.par.de.indexOf(f); if (c.par && q >= 0) { c.par.M[0][q] *= -1; c.par.M[1][q] *= -1; } else if (c.f[f]) { const o = c.f[f];[o.min, o.max] = [o.max, o.min]; } else if (c.ac[f]) c.ac[f].inv = !c.ac[f].inv; }, p); }
export function quita(f) { return pon((c) => { if (AC.includes(f)) delete c.ac[f]; }); }
export function exporta() { const p = mira(); return JSON.stringify({ tipo: 'mech3d-control', v: 1, control: p ? nombre(p.id) : '', cfg: p ? cfg(p) : null }, null, 1); }
export function importa(txt) { let o; try { o = JSON.parse(txt); } catch (e) { return { ok: false, que: 'json' }; } const c = o && o.tipo === 'mech3d-control' && limpiaCfg(o.cfg), p = mira(); if (!c || !Object.keys(c.f).length && !c.par) return { ok: false, que: 'tipo' }; if (!p) return { ok: false, que: 'sin_mando' }; pon(() => c, p); const f = [...FN.map((k) => (c.f[k] || {}).src), ...(c.par ? c.par.src : [])].filter(Boolean); return { ok: true, faltan: f.filter((s) => valor(p, s) === null) }; }

// ------------------------------------------------------------------ de lo crudo a las palancas
/** valor de una fuente: 'a3' (eje), 'b5' (botón) del control que manda, o 'a3@id' de otro enchufado a la vez. null = no está. */
function valor(p, s, l) { const i = s.indexOf('@'), q = i < 0 ? p : (l || pads()).find((x) => x.id === s.slice(i + 1)); if (!q) return null; const k = parseInt(s.slice(1), 10); return k < (s[0] === 'a' ? q.axes : q.buttons).length ? crudoDe(q, s) : null; }
function norma(v, f) { if (v == null) return 0; const a = f.max - f.cen, b = f.cen - f.min, d = v - f.cen, r = d * a >= 0 ? a : b; return Math.abs(r) < 0.05 ? 0 : lim(d / r); }
export function ajusta(s, a, bajo) { const z = a.zona, m = Math.abs(s); s = m <= z ? 0 : Math.sign(s) * (m - z) / (1 - z); s = s * (1 - a.expo) + a.expo * s * s * s; return lim(s * (bajo ? a.bajo : a.alto) + a.trim); }
const ref = new Map();                                            // memoria de cada interruptor (vueltas, flancos) y del gas que se suma
function nivel(p, k, a, l) {
  let t; if (a.pos) { const q = a.srcs.map((s) => ((valor(p, s, l) || 0) > 0.5 ? '1' : '0')).join(''), i = a.pos.indexOf(q), r = ref.get('n' + k); t = i < 0 ? (r == null ? 0 : r) : i / (a.pos.length - 1); ref.set('n' + k, t); } else { const v = valor(p, a.srcs[0], l); t = v == null || Math.abs(a.max - a.min) < 0.05 ? 0 : lim((v - a.min) / (a.max - a.min), 0, 1); if (t < 0.02) t = 0; else if (t > 0.98) t = 1; }
  return a.inv ? 1 - t : t;
}
function accion(p, k, a, l, t) {
  const n = nivel(p, k, a, l), up = n > 0.5, r = ref.get(k) || { up, v: 0, hasta: 0 }; ref.set(k, r); const sube = up && !r.up, cambia = up !== r.up; r.up = up;
  if (EV.includes(k)) { if (a.modo !== 'cambio') return up; if (cambia) r.hasta = t + 150; return t < r.hasta; }               // un interruptor que se queda puesto: cada cambio es un toque
  if (k === 'fuego') return up;                                                                              // mientras se aprieta (o con el interruptor puesto)
  if (a.modo !== 'toque') return n; if (sube) r.v = k === 'flap' ? (r.v >= 1 ? 0 : r.v + 0.5) : 1 - r.v; return r.v;
}
function dePad(p, t, dt) {
  const c = cfg(p), l = pads(), o = { ail: 0, ele: 0, rud: 0, thr: 0 }, par = c.par, s = { ...o }; let falta = false;
  const bajo = c.ac.rec ? accion(p, 'rec', c.ac.rec, l, t) > 0.5 : kb.rec;
  if (par) { const d = par.src.map((q, i) => { const v = valor(p, q, l); if (v == null) falta = true; return v == null ? 0 : v - par.cen[i]; }), [[a, b], [e, f]] = par.M, D = a * f - b * e; s[par.de[0]] = lim((d[0] * f - d[1] * b) / D); s[par.de[1]] = lim((a * d[1] - e * d[0]) / D); }   // la radio ya mezcla dos mandos: se deshace (2×2)
  for (const k of STICKS) { if (!(par && par.de.includes(k))) { const f = c.f[k]; if (f) { const v = valor(p, f.src, l); if (v == null) falta = true; s[k] = norma(v, f); } } o[k] = ajusta(s[k], c.aj[k], bajo); }
  const g = c.f.thr; if (g) { const v = valor(p, g.src, l); if (v == null) falta = true; if (g.suma) { const q = norma(v, g), z = 0.12, x = Math.abs(q) < z ? 0 : Math.sign(q) * (Math.abs(q) - z) / (1 - z); ref.set('gas', lim((ref.get('gas') || 0) + x * 0.9 * dt, 0, 1)); o.thr = ref.get('gas'); } else { const x = v == null ? 0 : lim((v - g.min) / ((g.max - g.min) || 1), 0, 1); o.thr = x < 0.015 ? 0 : x > 0.985 ? 1 : x; } }
  for (const k of AC) if (k !== 'rec' && c.ac[k]) o[k] = accion(p, k, c.ac[k], l, t);
  const en = new Set([...FN.map((k) => (c.f[k] || {}).src), ...(par ? par.src : [])]);
  o.aux = p.axes.map((v, i) => (en.has('a' + i) ? null : num(v))).filter((v) => v !== null); o.rec = bajo ? 1 : 0; o.palancas = s; o.falta = falta; return o;
}

// ------------------------------------------------------------------ teclado y dedos
const TEC = { ArrowLeft: ['ail', -1], ArrowRight: ['ail', 1], ArrowDown: ['ele', 1], ArrowUp: ['ele', -1], KeyA: ['rud', -1], KeyD: ['rud', 1], KeyW: ['thr', 1], KeyS: ['thr', -1] }, TOCA = { KeyF: 'flap', KeyG: 'tren', KeyB: 'rec', Space: 'lanzar', KeyX: 'corta' };
export const TECLAS = { ail: '← →', ele: '↑ ↓', rud: 'A D', thr: 'W S', flap: 'F', tren: 'G', rec: 'B', lanzar: 'Espacio', corta: 'X', fuego: 'Espacio', fpv: 'V' };
const kb = { ail: 0, ele: 0, rud: 0, thr: 0, flap: 0, tren: 1, rec: false, lanza: 0, fuego: false }, pul = new Set(); let leido = -1e9, puesto = false, D = null;
/** Deja en v (0…1) el gas que se va sumando: teclas, dedos y palanca de consola. Al de una radio no le hace nada (está donde está la palanca). */
export function gas(v) { v = lim(num(v), 0, 1); kb.thr = v; ref.set('gas', v); if (D) D.thr = v; avisa('gas', v); }
/** ¿el gas del que manda se va sumando (teclas, dedos, palanca de consola) o es la posición de una palanca (radio)? */
export const gasSuma = () => { const p = forzado ? null : mira(), c = p && cfg(p); return !p || !!(c.f.thr && c.f.thr.suma); };
/** Un toque de un botón de la pantalla o de una tecla: toca('flap'|'tren'|'rec'|'corta'|'lanzar'). */
export function toca(k) { if (k === 'flap') kb.flap = kb.flap >= 1 ? 0 : kb.flap + 0.5; else if (k === 'tren') kb.tren = 1 - kb.tren; else if (k === 'rec') kb.rec = !kb.rec; else if (k === 'corta') gas(0); else if (k === 'lanzar') kb.lanza = ahora() + 150; }
/** El botón de disparar de la pantalla: apretado o suelto. */
export const fuego = (si) => { kb.fuego = !!si; };
function tecla(e) {
  if (e.type === 'keyup' && e.code === 'Space') kb.fuego = false;
  if (ahora() - leido > 400) { pul.clear(); kb.fuego = false; return; }               // nadie está leyendo el control: las teclas son del taller
  const x = e.target, enCaja = x && x.closest && x.closest('input:not([type=range]):not([type=checkbox]),textarea,select,[contenteditable=true]'); if (enCaja || e.ctrlKey || e.metaKey || e.altKey) return;
  const m = TEC[e.code], q = TOCA[e.code]; if (!m && !q) return; if (x && x.closest && (x.closest('input') && m || e.code === 'Space' && x.closest('button,summary,a,input'))) return;
  if (e.type === 'keyup') { pul.delete(e.code); return; }
  e.preventDefault(); if (e.repeat) return; if (e.code === 'Space') kb.fuego = true; if (m) { pul.add(e.code); ultimo = 'teclado'; } else toca(q);
}
function engancha() { if (puesto) return; puesto = true; addEventListener('keydown', tecla, { capture: true }); addEventListener('keyup', tecla, { capture: true }); addEventListener('blur', () => { pul.clear(); kb.fuego = false; }); }
function deTeclas(dt) {
  const q = { ail: 0, ele: 0, rud: 0, thr: 0 }; for (const c of pul) q[TEC[c][0]] += TEC[c][1];
  for (const k of STICKS) { const m = lim(q[k]), v = kb[k], r = (m && m * v >= 0 ? (Math.abs(v) < 0.3 ? 3.5 : 0.55) : 7) * dt; kb[k] = Math.abs(m - v) <= r ? m : v + Math.sign(m - v) * r; }   // una tecla no es una palanca: un toque la mueve un tercio y, si se deja pulsada, va llegando al tope en algo más de 1 s
  kb.thr = lim(kb.thr + lim(q.thr) * 0.7 * dt, 0, 1); const b = kb.rec ? 0.6 : 1; return { ail: kb.ail * b, ele: kb.ele * b, rud: kb.rud * b, thr: kb.thr, aux: [], palancas: { ail: kb.ail, ele: kb.ele, rud: kb.rud } };
}
/** Las palancas en pantalla escriben aquí: dedos({ail, ele, rud, thr}); dedos(null) al quitarlas. */
export function dedos(o) { if (!o) { D = null; if (ultimo === 'dedos') ultimo = 'teclado'; return; } const nuevo = !D; D = D || { ail: 0, ele: 0, rud: 0, thr: 0 }; for (const k of FN) if (o[k] != null) D[k] = lim(num(o[k]), k === 'thr' ? 0 : -1, 1); if (!nuevo || !pul.size) ultimo = 'dedos'; }

// ------------------------------------------------------------------ lee(): lo que usa el simulador, una vez por cuadro
let tAnt = 0;
export function lee(t = ahora()) {
  engancha(); const dt = lim((t - tAnt) / 1000, 0, 0.1); tAnt = t; leido = ahora();
  if (forzado) { const l = pads(); vigila(l, t); if (tras(l, fijo)) forzado = null; }      // se siguió con teclas o dedos y ahora mueve un control: vuelve a mandar él
  const p = forzado ? null : mira(t), K = deTeclas(dt); let r, f;
  if (p) { r = dePad(p, t, dt); f = 'mando'; } else if (perdido) { r = { ail: 0, ele: 0, rud: 0, thr: 0, aux: [], palancas: { ail: 0, ele: 0, rud: 0 } }; f = 'perdido'; } else if (D && (forzado === 'dedos' || !forzado && ultimo === 'dedos')) { const b = kb.rec ? 0.6 : 1; r = { ail: D.ail * b, ele: D.ele * b, rud: D.rud * b, thr: D.thr, aux: [], palancas: { ...D } }; f = 'dedos'; } else { r = K; f = 'teclado'; }
  if (r.flap == null) r.flap = kb.flap; if (r.tren == null) r.tren = kb.tren; if (r.rec == null) r.rec = kb.rec ? 1 : 0;       // lo que el control no tiene asignado, con las teclas
  r.fuego = !!r.fuego || kb.fuego; for (const k of EV) r[k] = !!r[k]; if (ahora() < kb.lanza) r.lanzar = true;
  r.fuente = f; r.ok = f !== 'perdido' && !r.falta; r.nombre = p ? nombre(p.id) : perdido ? perdido.nombre : f; delete r.falta; return r;
}
/** Antes de volar: {ok, fuente, nombre, configurado, avisos}. avisos: 'sin_configurar', 'gas_alto', 'desenchufado', 'sin_mandos'. */
export function listo() { const r = lee(), p = r.fuente === 'mando' ? mira() : null, c = p && cfg(p), a = []; if (r.fuente === 'perdido') a.push('desenchufado'); if (c && !c.hecho && c.clase !== 'consola') a.push('sin_configurar'); if (c && FN.some((k) => !c.f[k] && !(c.par && c.par.de.includes(k)))) a.push('sin_mandos'); if (r.thr > 0.1) a.push('gas_alto'); return { ok: r.ok && !a.includes('sin_mandos'), fuente: r.fuente, nombre: r.nombre, configurado: !!(c ? c.hecho || c.clase === 'consola' : true), avisos: a }; }
/** Para dibujar: los canales tal como llegan y para qué se usa cada uno. */
export function crudo() { const p = mira(); if (!p) return null; const c = cfg(p), u = {}; for (const k of FN) if (c.f[k] && !(c.par && c.par.de.includes(k))) (u[c.f[k].src] = u[c.f[k].src] || []).push(k); if (c.par) for (const s of c.par.src) (u[s] = u[s] || []).push(...c.par.de); for (const k of AC) if (c.ac[k]) for (const s of c.ac[k].srcs) (u[s] = u[s] || []).push(k); return { id: p.id, nombre: nombre(p.id), clase: clase(p), a: p.axes.map(num), b: p.buttons.map(boton), uso: u }; }

// ------------------------------------------------------------------ aprender: qué se movió
function foto(baseId) { const o = new Map(), l = pads(); for (const p of l) { if (l.some((x) => x !== p && x.id === p.id && (x.index === act || p.index !== act && x.index < p.index))) continue;   // dos iguales: el que manda
    const s = p.id === baseId || baseId == null ? '' : '@' + p.id; p.axes.forEach((v, i) => o.set('a' + i + (baseId == null ? '@' + p.id : s), num(v))); p.buttons.forEach((b, i) => o.set('b' + i + (baseId == null ? '@' + p.id : s), boton(b))); } return o; }
const deltas = (a, b) => { const o = []; for (const [k, v] of b) if (a.has(k)) o.push([k, v - a.get(k)]); return o.sort((x, y) => Math.abs(y[1]) - Math.abs(x[1])); };

/** Asistente paso a paso. tick() cada cuadro; mira .paso, .fase, .veo, .aviso; sigue()/responde(sí)/salta()/atras(); al final termina() guarda.
 *  Pasos: centro (con botón) → ail, ele, rud (hasta el tope y soltar) → thr (sube y baja) → topes (círculos, con botón) → fin. */
export function asistente(m = modo()) {
  const PASOS = ['centro', 'ail', 'ele', 'rud', 'thr', 'topes', 'fin'], A = { modo: m, i: 0, paso: 'centro', fase: 'espera', veo: null, aviso: null, f: {}, par: null, topes: {}, saltados: [], pasos: PASOS };
  let R = null, id = null, vec = {}, pico = null, t0 = 0, vq = null, tq = 0, cand = null; const alto = {};
  const va = (i) => { A.i = i; A.paso = PASOS[i]; A.fase = 'espera'; A.veo = null; A.aviso = null; pico = null; vq = null; cand = null; t0 = ahora(); if (A.paso === 'topes') { for (const s of usados()) { const v = foto(id).get(s) || 0; A.topes[s] = { lo: Math.min(R.get(s) ?? v, v), hi: Math.max(R.get(s) ?? v, v), ok: false }; } } };
  const usados = () => [...new Set([...FN.filter((k) => !(A.par && A.par.de.includes(k))).map((k) => (A.f[k] || {}).src), ...(A.par ? A.par.src : [])].filter(Boolean))];
  const dueno = (s) => FN.find((k) => A.f[k] && A.f[k].src === s);
  const estable = (v, t, ms, e = 0.05) => { if (vq == null || Math.abs(v - vq) > e) { vq = v; tq = t; } return t - tq >= ms; };
  A.sigue = () => { if (A.paso === 'centro') { const F = foto(null); if (!F.size) return false; R = F; id = null; va(1); return true; } if (A.paso === 'topes') { va(6); return true; } return false; };
  A.salta = () => { if (A.i >= 1 && A.i <= 4) { delete A.f[A.paso]; A.saltados.push(A.paso); va(A.i + 1); } };
  A.atras = () => { if (A.i > 0) { const i = A.i - 1, k = PASOS[i]; delete A.f[k]; delete vec[k]; if (A.par && (A.par.de.includes(k) || i === 0)) { A.f[A.par.de[0]] = A.par.antes; A.par = null; } if (i === 0) { A.f = {}; vec = {}; id = null; A.saltados = []; } A.saltados = A.saltados.filter((x) => x !== k); va(i); } };
  const cierra = (k, d) => { const s = d[0][0]; A.f[k] = { src: s, min: R.get(s) - d[0][1], cen: R.get(s), max: R.get(s) + d[0][1] }; vec[k] = d; va(A.i + 1); };
  /** «¿Tu radio ya mezcla estas dos?» */
  A.responde = (si) => { if (A.fase !== 'mezcla' || !cand) return; const { k, o, d, a, b, M, antes } = cand; if (si) { A.par = { de: [o, k], src: [a, b], cen: [R.get(a), R.get(b)], M, antes: A.f[o] }; A.f[k] = { src: b, min: -1, cen: 0, max: 1 }; vec[k] = d; va(A.i + 1); } else { const libre = d.filter((x) => x[0] !== A.f[o].src); if (libre.length) { if (antes) A.f[o] = antes; cierra(k, libre); } else { pico = null; A.fase = 'espera'; } } };
  A.tick = (t = ahora()) => {
    let F = foto(id); if (!F.size) { A.aviso = 'sin_mando'; return A; } if (A.aviso === 'sin_mando') A.aviso = null;
    if (A.paso === 'centro' || A.paso === 'fin' || A.fase === 'mezcla') return A;
    if (A.paso === 'topes') { for (const s of usados()) { const v = F.get(s), q = A.topes[s]; if (v == null || !q) continue; q.lo = Math.min(q.lo, v); q.hi = Math.max(q.hi, v); q.v = v; const g = A.f.thr && A.f.thr.src === s, r = g && !A.f.thr.suma ? A.f.thr : null; q.ok = r ? q.hi - q.lo >= 0.9 * Math.abs(r.max - r.min) : q.hi - R.get(s) > 0.55 && R.get(s) - q.lo > 0.55 || (A.par && A.par.src.includes(s) && q.hi - q.lo > 0.8); } A.todo = usados().every((s) => A.topes[s].ok); return A; }
    const k = A.paso, d = deltas(R, F).filter(([s]) => k === 'thr' || s[0] === 'a' || F.get(s) % 1 !== 0 || pico && pico.s === s), top = d[0]; if (!top) return A; const m0 = Math.abs(top[1]);
    if (k === 'thr' && pico && pico.fase === 2) {                                 // …y ahora abajo del todo
      const v = F.get(pico.s), lejos = Math.abs(pico.v - v); A.fase = 'baja'; A.veo = { src: pico.s, cuanto: lim(1 - lejos / Math.max(0.5, Math.abs(pico.v - R.get(pico.s))), 0, 1) };
      if (lejos >= 0.6 && lejos >= 0.92 * Math.abs(pico.v - R.get(pico.s)) && estable(v, t, 600)) { A.f.thr = { src: pico.s, min: v, cen: v, max: pico.v }; va(A.i + 1); } return A;
    }
    if (!pico) { if (m0 < 0.4) { A.veo = m0 > 0.08 ? { src: top[0], cuanto: m0 } : null; return A; } pico = { s: top[0], m: m0, d, t }; vq = null; }
    const v = F.get(pico.s), a = Math.abs(v - R.get(pico.s)); if (m0 > pico.m) { pico.m = m0; pico.d = d; pico.s = top[0]; } A.fase = 'suelta'; A.veo = { src: pico.s, cuanto: Math.min(1, a) };
    const ya = FN.find((x) => x !== k && A.f[x] && A.f[x].src === pico.s && !(A.par && A.par.de.includes(x))) || (A.par && A.par.src.includes(pico.s) ? A.par.de[0] : null);
    if (k === 'thr') {
      if (ya) { A.aviso = 'repetido:' + ya; if (a < 0.2) { pico = null; A.fase = 'espera'; } return A; } A.aviso = null; const r0 = R.get(pico.s), muelle = pico.s[0] === 'a' && Math.abs(r0) < 0.3;
      if (a > 0.85 * pico.m && pico.m >= 0.6 && estable(v, t, 700)) { pico.fase = 2; pico.v = v; vq = null; A.fase = 'baja'; } else if (a < 0.15 && pico.m >= 0.6) { const mx = r0 + pico.d[0][1]; A.f.thr = muelle ? { src: pico.s, min: r0 - pico.d[0][1], cen: r0, max: mx, suma: true } : { src: pico.s, min: r0, cen: r0, max: mx }; va(A.i + 1); } return A;
    }
    if (ya && !mezclado(k, ya)) { A.aviso = 'repetido:' + ya; if (a < 0.2) { pico = null; A.fase = 'espera'; } return A; } A.aviso = null;
    const vuelve = a < 0.22 * pico.m; if (vuelve ? !estable(0, t, 200) : (vq = null, !(t - pico.t > 6000))) return A;
    if (id == null) {                                                              // el primero que se mueve es el control que manda; lo de los demás lleva su nombre
      const s = pico.s, q = s.slice(s.indexOf('@') + 1), c = (x) => (x.endsWith('@' + q) ? x.slice(0, x.indexOf('@')) : x); id = q; R = new Map([...R].map(([x, y]) => [c(x), y])); pico.d = pico.d.map(([x, y]) => [c(x), y]); pico.s = c(s); const p = pads().find((x) => x.id === q); if (p && (act !== p.index || actId !== q)) { if (G.usar) G.usar = q; act = p.index; actId = q; ref.clear(); movido.set(p.index, t); }
    }
    let D2 = pico.d.filter(([, y]) => Math.abs(y) >= 0.5 * pico.m && Math.abs(y) > 0.2); const D1 = Math.abs(pico.d[0][1]), par = D2.filter(([, y]) => Math.abs(y) > 0.92 * D1).sort((x, y) => orden(x[0]) - orden(y[0])); if (par.length > 1) D2 = [par[0], ...D2.filter((x) => x !== par[0])];   // la radio saca el mismo mando por dos canales: el primero
    const o = STICKS.slice(0, STICKS.indexOf(k)).find((x) => A.f[x] && !(A.par && A.par.de.includes(x)) && mezclado(k, x, D2));
    if (o) { const c = mezclado(k, o, D2); cand = { k, o, d: D2, ...c }; A.fase = 'mezcla'; A.mezcla = [o, k]; return A; }
    cierra(k, D2.length ? D2 : pico.d.slice(0, 1)); return A;
  };
  const orden = (s) => (s[0] === 'a' ? 0 : 100) + parseInt(s.slice(1), 10);
  /** ¿las dos palancas mueven los MISMOS dos canales? (elevones o cola en V mezclados en la radio) */
  function mezclado(k, o, d = pico && pico.d.filter(([, y]) => Math.abs(y) >= 0.5 * pico.m)) { const A1 = new Map(vec[o] || []), B = new Map(d || []), c = [...B.keys()].filter((s) => A1.has(s)); if (c.length < 2) return null; c.sort((x, y) => orden(x) - orden(y)); for (let i = 0; i < c.length; i++) for (let j = i + 1; j < c.length; j++) { const M = [[A1.get(c[i]), B.get(c[i])], [A1.get(c[j]), B.get(c[j])]], D = M[0][0] * M[1][1] - M[0][1] * M[1][0], n = Math.hypot(M[0][0], M[1][0]) * Math.hypot(M[0][1], M[1][1]); if (Math.abs(D) > 0.5 * n) return { a: c[i], b: c[j], M }; } return null; }
  A.vista = () => { const p = pads().find((x) => x.id === id) || mira(); const c = JSON.parse(JSON.stringify(cfg(p))); c.modo = A.modo; c.hecho = true; c.par = null; for (const k of FN) { if (!A.f[k]) { if (!A.saltados.includes(k)) delete c.f[k]; continue; } const f = { ...A.f[k] }, q = A.topes[f.src]; if (q) { const u = Math.sign(f.max - f.min) || 1, ap = (x, y) => y + (x - y) * 0.985; if (k === 'thr' && !f.suma) { f.min = u > 0 ? Math.min(q.lo, f.min) : Math.max(q.hi, f.min); f.max = u > 0 ? Math.max(q.hi, f.max) : Math.min(q.lo, f.max); } else { const mx = u > 0 ? q.hi : q.lo, mn = u > 0 ? q.lo : q.hi; f.max = ap(u * mx > u * f.max ? mx : f.max, f.cen); if (Math.abs(mn - f.cen) > 0.3) f.min = ap(mn, f.cen); } } c.f[k] = f; } if (A.par) { c.par = { de: A.par.de, src: A.par.src, cen: A.par.cen, M: A.par.M }; for (const k of A.par.de) delete c.f[k]; } const u = new Set([...FN.map((k) => (c.f[k] || {}).src), ...(c.par ? c.par.src : [])]); for (const k of AC) if (c.ac[k] && c.ac[k].srcs.some((s) => u.has(s))) delete c.ac[k]; return { p, c: limpiaCfg(c) }; };
  A.termina = () => { const { p, c } = A.vista(); G.modo = A.modo; return pon(() => c, p); };
  return A;
}

/** Asignar un interruptor, botón, rueda o eje: aprende('flap').tick() → {fase:'espera'|'mueve'|'listo', aviso}. Al terminar queda guardado. Con 'thr' cambia el gas. */
export function aprende(k) {
  const p0 = mira(), L = { fn: k, fase: 'espera', aviso: null }; if (!p0) { L.fase = 'nada'; L.tick = () => L; return L; }
  const R = foto(p0.id), c = cfg(p0), pal = new Set([...FN.filter((x) => x !== k).map((x) => (c.f[x] || {}).src), ...(c.par ? c.par.src : [])]); if (k !== 'thr' && c.f.thr) pal.add(c.f.thr.src);
  let ult = null, t0 = 0, lo = new Map(R), hi = new Map(R); const vis = [], tocados = new Set();
  L.tick = (t = ahora()) => {
    if (L.fase === 'listo') return L; const F = foto(p0.id); if (!F.size) { L.aviso = 'sin_mando'; return L; } let cambio = false;
    for (const [s, v] of F) { if (!R.has(s)) continue; const d = Math.abs(v - R.get(s)); if (pal.has(s)) { if (d > 0.5) L.aviso = 'palanca'; continue; } if (v < lo.get(s) - 0.02) { lo.set(s, v); } if (v > hi.get(s) + 0.02) { hi.set(s, v); } if (d > 0.3) tocados.add(s); if (ult && Math.abs(v - (ult.get(s) ?? v)) > 0.02) if (tocados.has(s)) cambio = true; }
    ult = F; if (!tocados.size) return L; if (L.fase === 'espera') { L.fase = 'mueve'; L.aviso = null; t0 = t; } if (cambio) t0 = t; vis.push(F); if (vis.length > 1200) vis.splice(0, 200);
    if (t - t0 < 1100) return L;
    const ejes = [...tocados].filter((s) => s[0] === 'a' || hi.get(s) % 1 !== 0 || lo.get(s) % 1 !== 0).sort((x, y) => (hi.get(y) - lo.get(y)) - (hi.get(x) - lo.get(x))), ev = EV.includes(k); let a;
    if (ejes.length) { const s = ejes[0], r = R.get(s), l = lo.get(s), h = hi.get(s); let min = l, max = h; if (h - r < 0.25 * (h - l)) { min = h; max = l; } else if (r - l >= 0.25 * (h - l) || Math.abs(r) < 0.1 && s[0] === 'a') { if (Math.abs(r) < 0.1) { min = Math.min(l, -h); max = Math.max(h, -l); } } const mom = Math.abs(F.get(s) - r) < 0.15; a = { srcs: [s], pos: null, min, max, modo: ev ? (mom ? 'toque' : 'cambio') : mom && k !== 'thr' ? 'toque' : 'sigue' }; }
    else { const b = [...tocados].slice(0, 4), f = (q) => b.map((s) => (q.get(s) > 0.5 ? '1' : '0')).join(''), pos = [f(R)]; let n = 0, pr = null; for (const q of vis) { const x = f(q); n = x === pr ? n + 1 : 0; pr = x; if (n >= 2 && !pos.includes(x)) pos.push(x); } if (pos.length < 2) pos.push(b.map(() => '1').join('')); const mom = f(F) === pos[0] && pos.length === 2; a = { srcs: b, pos: pos.slice(0, 8), min: 0, max: 1, modo: mom ? 'toque' : ev ? 'cambio' : 'sigue' }; }
    if (k === 'thr') { if (a.pos) { L.aviso = 'eje'; tocados.clear(); vis.length = 0; L.fase = 'espera'; return L; } pon((x) => { x.f.thr = { src: a.srcs[0], min: a.min, cen: a.min, max: a.max }; }, p0); } else pon((x) => { x.ac[k] = a; }, p0); L.fase = 'listo'; L.que = a; return L;
  };
  return L;
}
