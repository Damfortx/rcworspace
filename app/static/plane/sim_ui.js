// Taller de aviones RC — simulador: la pestaña. Antes de volar (servos, control, equipo), los números en vuelo, la pausa y lo que pasó al terminar.
// Aquí no hay física ni dibujo 3D: sim_modelo.js (tu avión en números), sim_fisica.js (cómo vuela), sim_mando.js (el control) y sim_escena.js (el campo).
import { escena, CAMARAS, PILOTO } from './sim_escena.js?v=1';
import * as MA from './sim_mando.js?v=1';
import * as EQ from './fuerza_motor.js?v=1';
import * as PE from './sim_equipo.js?v=1';
import * as PA from './sim_pantalla.js?v=1';
import { T, mando as nomMando, num, pct, es } from './sim_txt.js?v=1';
import { visor } from './sim_fpv.js?v=1';
import { cosineXs } from './airfoil.js?v=2';
import { isFW } from './geom.js?v=3';
import { ic } from './icons.js?v=1';

const D = document, H = D.documentElement, $ = (q, r = D) => r.querySelector(q), $$ = (q, r = D) => [...r.querySelectorAll(q)], clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const dedo = matchMedia('(pointer:coarse)'), esMovil = () => dedo.matches && Math.min(screen.width, screen.height) < 820;
const LS = 'mech3d.sim', op = { viento: 0, empezar: '', camara: 'piloto', sonido: false, ayuda: 1 }; try { Object.assign(op, JSON.parse(localStorage.getItem(LS) || '{}')); } catch { /* sin guardar */ }
const guarda = () => { try { localStorage.setItem(LS, JSON.stringify(op)); } catch { /* sin guardar */ } };
const VIENTO = [{ v: 0, de: 0, racha: 0 }, { v: 2.5, de: 25, racha: 0.35 }, { v: 6, de: 35, racha: 0.6 }];
const chico = () => esMovil() || innerWidth < 821 || innerHeight < 500;      // aquí el panel de equipo no deja sitio para volar: se usa en pausa
const kmh = (v) => `${num(v * 3.6)} km/h${es() ? '' : ` (${num(v * 2.23694)} mph)`}`, met = (v) => `${num(v, v < 10 ? 1 : 0)} m`, gramos = (g) => (g >= 1000 ? `${num(g / 1000, 2)} kg` : `${num(g)} g`);
const ICO = { acostado: 'M3 10V4a1 1 0 0 1 1-1h5a1 1 0 0 1 1 1v6 M4 13h16a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1z M18 16.500v1 M14 4a6 6 0 0 1 5 5.500 M21.500 7.500l-2.500 2.500-2.500-2.500', sonido: 'M4 9.5h3.5L12 5.500v13L7.500 14.500H4z M15.500 9a4.500 4.500 0 0 1 0 6 M18 6.500a8 8 0 0 1 0 11', mudo: 'M4 9.500h3.500L12 5.500v13L7.500 14.500H4z M16 9.500l5 5 M21 9.500l-5 5' }, ico = (n) => (ICO[n] ? `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICO[n]}"/></svg>` : ic(n));

let U = null;                                                     // la sesión: {el, esc, f: 'carga'|'antes'|'vuela'|'pausa'|'fin', …}
const mods = {}; const trae = async () => { [mods.M, mods.F, mods.C] = await Promise.all([import('./sim_modelo.js?v=1'), import('./sim_fisica.js?v=1'), import('./sim_mando_ui.js?v=1').catch((e) => { console.warn('simulador: sin la pantalla del control', e); return null; })]); return mods; };

/* el perfil de cada ala por la función pública de la página, en el formato de airfoil.js (como fuerza_ui.js) */
function perfiles(P, d) {
  const memo = new Map(), xs = cosineXs();
  return (id) => {
    if (memo.has(id)) return memo.get(id); let donde = null; for (const k of ['wing', 'wing2', 'wing3', 'htail']) if (d[k] && !donde) { if (d[k].airfoil === id) donde = [k, 0]; else if (d[k].tip_airfoil === id) donde = [k, 1]; }
    const [k, t] = donde || ['wing', 0], pt = (x, s) => P.sectionPoint(k, t, x, s), A = pt(0, 'up'), B = pt(1, 'up'), c = Math.hypot(B[0] - A[0], B[1] - A[1], B[2] - A[2]), up = [], lo = [];
    for (const x of xs) { const u = pt(x, 'up'), l = pt(x, 'lo'), th = Math.hypot(u[0] - l[0], u[1] - l[1], u[2] - l[2]), n = th > 1e-6 ? u.map((v, i) => (v - l[i]) / th) : [0, 0, 0], m = u.reduce((s, v, i) => s + ((v + l[i]) / 2 - A[i] - x * (B[i] - A[i])) * n[i], 0) / c; up.push(m + th / 2 / c); lo.push(m - th / 2 / c); }
    const r = { xs, up, lo }; memo.set(id, r); return r;
  };
}

// ------------------------------------------------------------------ sonido: motor (paso de palas + zumbido) y aire. Nada suena hasta que se toca el botón
function sonido() {
  let X = null, n = null; const hace = () => {
    X = new (window.AudioContext || window.webkitAudioContext)(); const g = X.createGain(); g.gain.value = 0; g.connect(X.destination);
    const o1 = X.createOscillator(), o2 = X.createOscillator(), o3 = X.createOscillator(); o1.type = 'sawtooth'; o2.type = 'triangle'; o3.type = 'sine'; const g1 = X.createGain(), g2 = X.createGain(), g3 = X.createGain(), f = X.createBiquadFilter(); f.type = 'lowpass'; f.Q.value = 0.8; o1.connect(g1); o2.connect(g2); o3.connect(g3); for (const q of [g1, g2, g3]) { q.gain.value = 0; q.connect(f); } f.connect(g);
    const b = X.createBuffer(1, X.sampleRate * 2, X.sampleRate), c = b.getChannelData(0); let y = 0; for (let i = 0; i < c.length; i++) { y = 0.96 * y + 0.04 * (Math.random() * 2 - 1); c[i] = y * 6; } const s = X.createBufferSource(); s.buffer = b; s.loop = true; const fa = X.createBiquadFilter(), ga = X.createGain(); fa.type = 'bandpass'; fa.Q.value = 0.6; ga.gain.value = 0; s.connect(fa); fa.connect(ga); ga.connect(g);
    [o1, o2, o3, s].forEach((q) => q.start()); n = { g, o1, o2, o3, g1, g2, g3, f, fa, ga };
  };
  return { on(v) { if (v && !X) { try { hace(); } catch { return; } } if (!X) return; if (v) X.resume(); n.g.gain.setTargetAtTime(v ? 0.55 : 0, X.currentTime, 0.05); },
    pon(rpm, gas, V, dist, vr) { if (!X || X.state !== 'running') return; const t = X.currentTime, r = Math.max(0, rpm), dop = 1 / (1 + clamp(vr, -60, 60) / 340), hz = clamp(r / 60 * 2 * dop, 18, 900), a = r < 200 ? 0 : 0.12 + 0.55 * gas, L = 1 / (1 + dist / 16), S = (p, v) => p.setTargetAtTime(v, t, 0.04);
      S(n.o1.frequency, hz); S(n.o2.frequency, hz * 0.5); S(n.o3.frequency, clamp(hz * 7.02, 80, 5200)); S(n.g1.gain, a * 0.34 * L); S(n.g2.gain, a * 0.42 * L); S(n.g3.gain, a * 0.045 * L); S(n.f.frequency, 500 + 2600 * gas + 1400 * L); S(n.fa.frequency, 260 + 26 * V); S(n.ga.gain, clamp(V * V / 900, 0, 0.5) * L); },
    fin() { if (X) X.close().catch(() => {}); X = null; } };
}

// ------------------------------------------------------------------ preparar el avión
async function prepara(u, cambio) {
  const gal = $('#gal'); if (gal && gal.open) gal.close();                            // (la galería que se abre sola a quien llega por primera vez)
  const P = window.plane, n = u.n = (u.n || 0) + 1; let B0 = P.balance(true); u.viejo = false;
  // foamboard y balsa: lo que pesa sale de sus planos y llega un momento después; se espera, para volar el mismo peso que dice el taller
  if (B0 && B0.wait) { u.pesando = true; pintaPanel(u); for (let k = 0; k < 150 && B0 && B0.wait && U === u && u.n === n; k++) { await new Promise((r) => setTimeout(r, 100)); B0 = P.balance(true); } u.pesando = false; } if (U !== u || u.n !== n) return;
  const d0 = P.design(), dib = JSON.stringify(d0); u.clave = clave(B0); u.d0 = d0; u.getAf = perfiles(P, d0); u.BT = B0 && !B0.wait ? B0 : PE.previsto(d0, u.getAf) || B0; u.memo = null; u.k0 = EQ.equipo(d0, { B: B0 }); u.xm = PE.taller(u);
  const pide = u.sv ? null : trae().then((m) => m.M.servos(d0, { kind: P.method ? P.method() : 'print3d' })); if (pide) pide.catch(() => {});      // a la vez que lo demás
  await PE.reparto(u); if (U !== u || u.n !== n) return;
  if (cambio) { u.k = cambio.k; u.cam = cambio.cam; u.mat = cambio.mat ? { id: cambio.mat } : null; u.dicho = null; u.espera = u.malo = ''; u.fir = PE.firma(u); PE.guarda(u); } else if (u.fir !== PE.firma(u)) { u.fir = PE.firma(u); PE.recuerda(u); }      // lo que cambió aquí la última vez, si el avión sigue igual
  if (u.mat) { u.pesando = true; if (u.f === 'carga') pintaPanel(u); await PE.traeMaterial(u); u.pesando = false; if (U !== u || u.n !== n) return; }
  const q0 = PE.delTaller(u), cg0 = [(q0.B && q0.B.cg) || +d0.wing.x + 60, 0, +d0.wing.z || 0];
  if (!u.esc.a || u.dib !== dib) { u.dib = dib; u.esc.avion(d0, u.getAf, cg0, null); const fw = isFW(d0), b = u.esc.a.caja; u.retrato = null; u.foto = () => { u.foto = null; u.esc.a.mueve(() => 0); u.retrato = u.esc.retrato(840, { arriba: fw, tope: 0.2 * (b.max.x - b.min.x) }); }; u.pares = null; u.cg = cg0; if (!cambio) { bucle(u); await new Promise((r) => setTimeout(r, 30)); } }
  u.el.classList.toggle('sin-motor', !u.k0); if (u.sala) u.sala.avion();
  await trae(); if (U !== u || u.n !== n) return;
  if (!u.sv) { u.svMal = false; try { u.sv = await pide; } catch (e) { console.warn('simulador: sin servos', e); u.sv = null; u.svMal = U === u && u.n === n; } if (U !== u || u.n !== n) return; }
  u.Mo0 = mods.M.modelo(q0.d, { getAf: u.getAf, balance: q0.B, radio: u.sv && u.sv.check, kit: u.k0 }); if (!u.Mo0) throw new Error('sin modelo');
  u.Mo = PE.modelo(u, mods.M); if (!PE.cambiado(u)) u.Mo = u.Mo0; u.sucio = false; u.pares = null;      // (en balsa, un biplano puede llevar otros alerones: el dibujo vuelve a buscar los suyos)
  u.rev = null; try { u.rev = mods.M.revisa(d0, u.sv && u.sv.check, u.getAf); } catch (e) { console.warn(e); }
  viste(u);
  if (!u.k0 && op.empezar !== 'mano') u.empezar = 'vuelo';                          // un velero, desde el aire: lanzado a mano en llano dura unos segundos
  else if (!op.empezar || (op.empezar === 'pista' && !rueda(u))) u.empezar = rueda(u) ? 'pista' : 'mano'; else u.empezar = op.empezar; if (!cambio || u.f === 'antes') atras(u); else if (u.S && !(u.E && u.E.roto) && !u.S.cambia(u.Mo)) u.viejo = true;
}
/* el dibujo, con la hélice y el centro de gravedad de ahora */
function viste(u) { u.cg = u.Mo.cg; if (!u.esc.a) return; u.esc.a.otraHelice((u.Mo.motores || []).filter((q) => !q.edf).map((q) => ({ x: u.cg[0] - q.p[0] * 1000, y: q.p[1] * 1000, z: u.cg[2] - q.p[2] * 1000, D: Math.round((q.D || 0) * 1000), dir: q.giro ? -q.giro : -1 }))); u.esc.centro(u.cg); if (u.sala) u.sala.avion(); }
/* cambió el equipo o un peso: antes de volar se vuelve a colocar; volando o en pausa, el avión sigue donde está y como va, con lo nuevo dentro */
function alDia(u) {
  if (!u.sucio || !u.Mo0 || u.recarga) return; u.sucio = false; const t0 = performance.now(); let Mo = null; try { Mo = PE.modelo(u, mods.M); } catch (e) { console.warn('simulador: no se pudo cambiar', e); } if (!Mo) return; u.Mo = Mo;
  if (u.f === 'antes' || (u.f === 'vuela' || u.f === 'pausa') && u.enMano) { atras(u); if (u.f !== 'antes') u.enMano = true; } else if (u.f !== 'fin' || !u.E.roto) { if (!u.S.cambia(Mo)) u.viejo = true; u.E = u.S.estado; viste(u); }
  u.msC = performance.now() - t0; if (u.f === 'antes') pintaEquipo(u); if (u.repinta) { u.repinta = false; PE.pinta(u); } else PE.pon(u);
}
/* «Ponerlo en mi avión»: el taller tiene otro avión; se prepara de nuevo sin cerrar nada ni mover el que vuela */
async function recarga(u, cambio) {
  u.recarga = true; if (u.f === 'vuela') pausar(u); const P = window.plane, espera = (ms) => new Promise((r) => setTimeout(r, ms)); await espera(60); for (let k = 0; k < 200 && !P.ready(); k++) await espera(50);
  try { await prepara(u, cambio); } catch (e) { falla(u, e); } u.recarga = false; if (U !== u) return; pintaEquipo(u); PE.pinta(u); marco(u);
}
const pintaEquipo = (u) => { const f = $('[data-fila=equipo]', u.el); if (f) f.outerHTML = filaEquipo(u); };
/* el taller sabe algo nuevo del peso (llegaron los planos o las piezas): el modelo se rehace; si se está volando, al volver a empezar */
const clave = (B) => (B && !B.wait ? [Math.round(B.M), Math.round(B.ballast || 0), Math.round(B.aft || 0), Math.round(B.cg)].join() + window.plane.method() : 'espera');
function pesoNuevo(u) { clearTimeout(u.tP); u.tP = setTimeout(() => { if (U !== u) return; if (u.recarga) { pesoNuevo(u); return; } const k = clave(window.plane.balance()); if (k === 'espera' || k === u.clave) return; if (u.f === 'antes') deNuevo(u, true); else if (u.f !== 'carga') u.viejo = true; }, 250); }
const rueda = (u) => !!(u.Mo && u.Mo.parado && u.k0 && ((u.Mo.tren || []).some((c) => !c.patin) || (u.Mo.avisos || []).some((a) => a.id === 'agua')));      // sin motor o sin ruedas ni flotadores no hay despegue (= pon() de sim_fisica.js)
const sale = (u, modo) => { const p = { pista: [-22, 0, 0], mano: [0, 0, 0], vuelo: [-48, 24, u.k0 ? -15 : -40] }[modo]; return u.sala ? u.sala.sitio(modo, p) : p; };      // (en una sala, cada uno al lado del otro)
function atras(u) { viste(u); u.S = mods.F.crea(u.Mo, { viento: VIENTO[op.viento], estado: { modo: u.empezar, pos: sale(u, u.empezar) } }); u.E = u.S.estado; u.enMano = u.empezar === 'mano'; u.an = { t: 0, max: 0, alto: 0, aire: 0, perd: [], toca: null, roto: null, quieto: 0, vz: 0, voló: false }; u.finT = 0; u.gas0 = null; const r = (u.S.inicio && u.S.inicio.gas) || 0; u.thr = u.empezar === 'vuelo' ? r : u.empezar === 'mano' && u.k0 ? 1 : 0; if (MA.gas) MA.gas(u.thr); if (u.empezar === 'vuelo') u.gas0 = { v: r, de: null }; if (u.esc.a) u.esc.corte(); }

/* grados de cada mando para el dibujo: lo que mide la superficie en la física o, parado, lo que piden las palancas */
function gradosDe(u, m) {
  const Q = u.Mo && u.Mo.mandos, R = 180 / Math.PI; if (!Q) return () => 0; const tim = u.E && u.E.tim, ids = Object.keys(Q); u.pares ||= new Map();
  const par = (c) => { let id = u.pares.get(c.id); if (id === undefined) { const l = c.side > 0 ? 'R' : c.side < 0 ? 'L' : 'C', f = c.ctrl || c.group; id = [`${c.sup}.${f}.${l}`, `${c.sup}.${f}.C`, `${c.sup}.${f}.R`].find((x) => Q[x]) || ids.find((x) => x.startsWith(c.sup + '.') && x.endsWith('.' + l) && (Q[x].tipo === c.group)) || ids.find((x) => x.startsWith(c.sup + '.') && x.endsWith('.' + l)) || ids.find((x) => x.startsWith(c.sup + '.')) || null; u.pares.set(c.id, id); const b = id && Q[id].bisagra; if (b && b.a && b.e) { c.h.a.fromArray(b.a); c.h.e.fromArray(b.e).normalize(); c.g = 999; } }
    return id; };
  return (c) => { const id = par(c); if (!id || !Q[id]) return 0; if (u.f !== 'antes' && !u.enMano && tim && tim[id] != null) return tim[id] * R; return mods.M.pide(Q[id], m) || 0; };
}

/* Ayuda para quien vuela con teclas o con los dedos (con una radio, nunca): lo que haría un estabilizador de los que se compran. Sin tocar nada endereza las alas; la tecla pide una
   inclinación (hasta 45°), no un giro sin fin; y no deja el morro muy arriba ni muy abajo. Sólo mueve los mandos del avión: la física es la misma, y se quita en la pantalla de antes de volar. */
const conAyuda = (u, m) => op.ayuda && !u.piloto && (m.fuente === 'teclado' || m.fuente === 'dedos');
function ayuda(u, m) {
  const E = u.E; if (!E || E.enSuelo || !conAyuda(u, m) || !mods.F.euler) return m; const [al, ca] = mods.F.euler(E.q), [p, q] = E.w || [0, 0], tope = (v) => clamp(v, -1, 1), G = Math.PI / 180;
  let ele = m.ele + 0.45 * (1 / Math.cos(Math.min(Math.abs(al), 60 * G)) - 1); if (ca > 20 * G) ele -= 2.2 * (ca - 20 * G) + 0.15 * q; else if (ca < -18 * G) ele += 1.6 * (-18 * G - ca); if (E.pierde > 0.25) ele = Math.min(ele, 0.1);
  return { ...m, ail: tope(1.5 * (m.ail * 45 * G - al) - 0.22 * p), ele: tope(ele) };
}

// ------------------------------------------------------------------ cada cuadro
function bucle(u) {
  if (u.raf) return; let ant = 0; const paso = (now) => {
    if (U !== u) return; u.raf = requestAnimationFrame(paso); const dt = ant ? Math.min(0.05, (now - ant) / 1000) : 0.016, real = ant ? now - ant : 16; ant = now; if (D.hidden) return; alDia(u);
    let m; try { m = MA.lee(); } catch (e) { m = { ail: 0, ele: 0, rud: 0, thr: 0, flap: 0, tren: 1, ok: false }; } if (u.piloto) m = { ...m, ...u.piloto(u.E, m) };      // (piloto: sólo las pruebas)
    u.m = m; const fl = (k) => { const v = !!m[k], q = v && !u['_' + k]; u['_' + k] = v; return q; }, pausa = fl('pausa'), reset = fl('reset'), camara = fl('camara'), lanza = fl('lanzar'), fpv = fl('fpv');
    if (!D.querySelector('dialog[open]') && !u.conf) { if (pausa) (u.f === 'vuela' ? pausar(u) : u.f === 'pausa' ? seguir(u) : 0); if (reset && ['vuela', 'pausa', 'fin'].includes(u.f)) volar(u); if (camara && u.f === 'vuela') otraCamara(u); if (fpv && u.f === 'vuela') enFpv(u); if (lanza && u.f === 'vuela') lanzar(u); }
    if (u.f === 'vuela' && m.fuente === 'perdido') perdido(u);
    if (u.f === 'pausa' && u.motivo !== 'ct_perdido' && m.fuente === 'perdido') { u.motivo = 'ct_perdido'; pintaPanel(u); foco(u); }
    if (u.f === 'pausa' && u.motivo === 'ct_perdido' && m.fuente !== 'perdido') { u.motivo = 'ct_vuelve'; pintaPanel(u); foco(u); }
    if (u.f === 'vuela' && u.fu !== m.fuente && m.fuente !== 'perdido') { const antes = u.fu; u.fu = m.fuente; if (antes) { if (MA.gas) MA.gas(u.thr || 0); if (MA.gasSuma && MA.gasSuma()) m = u.m = { ...m, thr: u.thr || 0 }; guia(u); dedos(u); } }      // enchufó o movió un control en pleno vuelo
    // empezar en el aire con el gas que lleva: la palanca manda al alcanzar ese gas o en cuanto se baja (con una radio está abajo, y tocarla no puede cortar el motor)
    if (u.gas0 && u.f === 'vuela') { const g = u.gas0, x = m.thr; if (g.de == null) g.de = g.mx = x; g.mx = Math.max(g.mx, x); if (x < g.mx - 0.04 || (x >= g.v && Math.abs(x - g.de) > 0.04)) u.gas0 = null; else m = u.m = { ...m, thr: g.v }; }
    if (u.f === 'vuela' && m.fuente !== 'perdido') u.thr = m.thr;
    let v = u.f === 'vuela' || u.f === 'fin' ? dt * (u.lenta ? 0.35 : 1) : 0;
    if (u.S && v && !(u.enMano && u.f === 'vuela') && !(u.f === 'fin' && u.E.roto)) { const t0 = performance.now(); if (u.f === 'vuela') m = u.abatido ? { ...m, ...u.abatido } : ayuda(u, m); u.S.paso(v, { ail: m.ail, ele: m.ele, rud: m.rud, thr: u.f === 'fin' ? 0 : m.thr, flap: m.flap, spoiler: m.spoiler || 0, freno: u.f === 'fin' ? 1 : 0 }); u.E = u.S.estado; u.ms = 0.95 * (u.ms || 0) + 0.05 * (performance.now() - t0); if (u.f === 'vuela') anota(u, v); }
    const E = u.E, rpm = E ? (Array.isArray(E.rpm) ? E.rpm[0] || 0 : E.rpm || 0) : 0;
    if (u.esc.a) {
      u.esc.a.mueve(gradosDe(u, m)); const posa = u.f === 'antes' && (u.empezar !== 'pista' || !E), pose = E && !posa ? { pos: E.pos, q: E.q, vel: E.vel, rpm: u.enMano ? 900 + 6000 * m.thr * (rpm >= 0 ? 1 : 0) : rpm, viento: E.viento && u.f !== 'antes' ? { v: Math.hypot(E.viento[0], E.viento[1]), de: Math.atan2(-E.viento[1], -E.viento[0]) * 180 / Math.PI } : VIENTO[op.viento] } : { pos: [...sale(u, 'pista').slice(0, 2), -(u.cg[2] - u.esc.a.caja.min.z) / 1000], q: [1, 0, 0, 0], vel: [0, 0, 0], rpm: 0, viento: VIENTO[op.viento] };
      if (!u.k0) pose.rpm = 0; if (u.f === 'antes' && !u.enMano) pose.rpm = 0;
      if (u.f === 'fin' && E && E.roto) u.esc.rompe(E.roto.V || 8); if (u.sala) u.sala.cuadro(pose, m, now); const t0 = performance.now(); u.esc.pinta(pose, u.f === 'pausa' ? 0 : u.f === 'antes' ? dt : v || dt); u.msP = 0.95 * (u.msP || 0) + 0.05 * (performance.now() - t0); if (u.sala) u.sala.rotula(now); if (u.fpv) { const si = u.f === 'vuela' && op.camara === 'avion'; u.fpv.cuadro(si, E, now, si && u.sala ? u.sala.cerca(E) : null); }
    }
    if (u.f === 'vuela') u.dens = u.esc.ritmo(real); u.fps = 0.95 * (u.fps || 60) + 0.05 * (1000 / Math.max(1, real));
    if (E && u.son) { const dx = E.pos[0] - PILOTO.n, dy = E.pos[1] - PILOTO.e, dz = E.pos[2] + PILOTO.ojos, cerca = op.camara === 'piloto', r = Math.max(1, Math.hypot(dx, dy, dz)); u.son.pon(u.f === 'pausa' || (u.f === 'antes') ? 0 : rpm, u.k0 ? m.thr : 0, u.f === 'pausa' ? 0 : Math.hypot(...E.vel), cerca ? r : 3, cerca ? (E.vel[0] * dx + E.vel[1] * dy + E.vel[2] * dz) / r : 0); }
    if (now - (u.hudT || 0) > 90) { u.hudT = now; pintaHud(u); if (u.f === 'antes' && u.eq !== true) { if (u.Mo && u.conT !== (m.fuente !== 'mando')) { const o = $('.sm-ops', u.el); if (o) o.innerHTML = opciones(u); } pintaControl(u); cor($('.sm-nom span', u.el), nombre(u)); } }
  }; u.raf = requestAnimationFrame(paso);
}
function anota(u, dt) {
  const E = u.E, a = u.an, alt = E.alt != null ? E.alt : -E.pos[2], V = E.V || 0, vs = E.vel[2]; a.t += dt; a.alt = alt; a.gasMax = Math.max(a.gasMax || 0, u.m.thr || 0); if (!E.enSuelo) { a.aire += dt; a.max = Math.max(a.max, V); a.alto = Math.max(a.alto, alt); if (a.aire > 1.5 && alt > 0.8) a.voló = true; }
  a.pi = E.pierde > 0.3 && !(E.aoa < 0) && !E.enSuelo && alt > 0.6 ? (a.pi || 0) + dt : 0; if (a.pi > 0.2 && !a.dentro) { a.dentro = true; a.perd.push({ V, alt, t: a.t }); } if (!a.pi) a.dentro = false;
  if (E.helice === false && u.k0) a.helice = true; if (E.enSuelo && !a.antes && a.aire > 1 && !(a.toca && a.toca.vz > a.vz)) a.toca = { vz: a.vz, V, t: a.t }; a.antes = E.enSuelo; if (!E.enSuelo) a.vz = vs;
  if (E.roto && !a.roto) { a.roto = { ...E.roto, vz: Math.max(a.vz, E.roto.Vz || 0), V: E.roto.V || V }; u.finT = 1; pon(u, 'fin'); u.el.classList.add('espera'); marco(u); setTimeout(() => { if (U === u && u.f === 'fin') { u.el.classList.remove('espera'); pintaPanel(u); marco(u); foco(u); u.esc.camara('muestra');      // al terminar, de cerca: aterrizó o se rompió quizá a cien metros
      } }, 1300); return; }
  a.quieto = E.enSuelo && Math.hypot(...E.vel) < 0.4 ? a.quieto + dt : 0; if (a.voló && a.quieto > 1.2 && (u.m.thr || 0) < 0.08) { pon(u, 'fin'); foco(u); }
}

// ------------------------------------------------------------------ lo que pasó, en tres líneas como mucho
export function cuenta(a, Mo, E) {
  const L = [], ref = (Mo && Mo.ref) || {}, mg = ref.margen, p = a.perd[a.perd.length - 1], G = Mo && Mo.motores && Mo.motores[0] && Mo.motores[0].G;
  if (a.roto) { const q = String(a.roto.que || a.roto.donde || ''); if (p && a.t - p.t < 6 && a.voló) L.push(T('r_perdida', kmh(p.V), met(p.alt))); L.push(a.roto.vz > 1 ? T('r_golpe', `${num(a.roto.vz, 1)} m/s`) : T('r_golpe_v', kmh(a.roto.V))); const t = /helice/.test(q) ? 'r_helice' : /punta|ala/.test(q) ? 'r_punta' : /morro/.test(q) ? 'r_morro' : ''; if (t && !p) L.push(T(t)); }
  else { if (p) L.push(T('r_perdida', kmh(p.V), met(p.alt))); if (a.helice) L.push(T('r_helice2')); if (a.toca) L.push(T(a.toca.vz < 1.2 ? 'r_suave' : 'r_duro', `${num(Math.max(0, a.toca.vz), 1)} m/s`)); }
  if (!a.voló && a.roto) L.push(T(G && a.gasMax < 0.35 ? 'r_singas' : 'r_corto'));
  if (mg != null && mg < 0.03) L.push(T('r_cgatras')); else if (mg != null && mg > 0.32) L.push(T('r_cgadel')); else if (G && G.T0 && Mo.masa && G.T0 / (Mo.masa * 9.81) < 0.3) L.push(T('r_flojo'));
  if (L.length < 3 && a.voló) L.push(T('r_max', kmh(a.max), met(a.alto))); if (L.length < 3 && G && E && E.bateria != null && E.bateria < 0.97) L.push(T('r_bat', pct((1 - E.bateria) * 100)));
  return L.slice(0, 3);
}

// ------------------------------------------------------------------ pantallas
const seg = (k, vals, v) => `<div class="sm-seg" role="radiogroup" aria-label="${T(k)}" data-seg="${k}"><span>${T(k)}</span><div>${vals.map(([x, t, no]) => `<button type="button" role="radio" data-v="${x}" aria-checked="${String(x) === String(v)}"${no ? ' disabled' : ''}>${T(t)}</button>`).join('')}</div></div>`;
const fila = (k, lvl, t, b = '') => `<div class="sm-fila ${lvl}" data-fila="${k}"><i>${ic(lvl === 'ok' ? 'listo' : lvl === 'mal' ? 'aviso' : lvl === 'esp' ? 'reloj' : 'info')}</i><div><b>${T(k)}</b><span>${t}</span></div>${b}</div>`;
const opciones = (u) => (u.conT = !(u.m && u.m.fuente === 'mando'), '') + seg('viento', [[0, 'v0'], [1, 'v1'], [2, 'v2']], op.viento) + seg('empezar', [['pista', 'e_pista', !rueda(u)], ['mano', 'e_mano'], ['vuelo', 'e_vuelo']].filter((x) => !x[2]), u.empezar) + (u.conT ? seg('ayuda', [[1, 'a_si'], [0, 'a_no']], op.ayuda ? 1 : 0) : '');
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function txServos(u) {
  if (!u.Mo) return ['esp', T(u.pesando ? 'pesando' : 'calculando')]; const mm = Object.values(u.Mo.mandos || {}), nom = [...new Set(mm.map((m) => nomMando(m.tipo || m.fn)))], lista = nom.join(', '), mal = (u.rev || []).filter((r) => !r.ok && r.que !== 'sin_mando');
  if ((u.rev || []).some((r) => r.que === 'balsa')) return ['ok', T('sv_balsa')]; if (!u.sv) return ['ojo', T('sv_no') + (u.svMal ? ` <button type="button" class="sm-lk" data-a="reint">${T('reint')}</button>` : '')];
  if (u.sv.solos) return ['ok', T('sv_solos', lista)]; if (mal.length) return ['mal', T('sv_mal', mal.slice(0, 3).map((r) => { const n = nomMando((u.Mo.mandos[r.fn] || {}).tipo || r.fn); return /rev/.test(r.que) ? T('sv_reves', n) : /falta/.test(r.que) ? T('sv_falta', n) : /traba/.test(r.que) ? T('sv_traba', n) : r.texto || n; }).join(', '))]; const s = T('sv_ok', lista); return ['ok', s[0].toUpperCase() + s.slice(1)];
}
function txControl() {
  const l = MA.listo(), a = l.avisos || []; if (l.fuente === 'mando') { const n = esc(l.nombre); return a.includes('sin_mandos') ? ['ojo', T('ct_sin', n)] : a.includes('gas_alto') ? ['ojo', `${n}<small>${T('ct_gas')}</small>`] : ['ok', `${n}<small>${T(a.includes('sin_configurar') ? 'ct_prueba' : 'ct_mira')}</small>`]; }
  if (a.includes('desenchufado')) return ['mal', T('ct_perdido')]; return ['ok', `${T(esMovil() ? 'ct_dedos' : 'ct_teclas')}${esMovil() ? '' : `<small>${T('ct_mueve')}</small>`}`];
}
const plomo = (u) => { const B = u.B, a = B && !B.wait ? (B.ballast || 0) + (B.aft || 0) : 0; return (a > 0.5 ? ` ${T(B.aft > 0.5 ? 'plomo_c' : 'plomo_m', num(a))}` : '') + (B && B.dx ? ` ${T(B.dx > 0 ? 'bat_atras' : 'bat_del', num(Math.abs(B.dx)))}` : ''); };
function txEquipo(u) {
  const k = u.k || u.k0, c = u.Mo ? PE.centro(u.Mo) : null, mal = c && PE.cambiado(u) && c.mal !== 'ok', extra = `${u.clave === 'espera' ? ` ${T('previsto')}` : ''}${plomo(u)}${u.mat ? ` ${T('en_mat', PE.NOMBRE[u.mat.id])}` : ''}${PE.cambiado(u) ? ` ${T('eq_tuyo')}` : ''}${mal ? ` ${T('q_cg')}: ${c.t}` : ''}`; if (!k) return [mal ? 'ojo' : 'ok', `${T('eq_no')}${u.Mo ? `<small>${T('eq_peso', gramos(u.Mo.masa * 1000))}${extra}</small>` : ''}`];
  const G = EQ.grupo(k, true), m = k.motor.edf ? null : EQ.motorK(k), n = k.motor.edf ? `EDF ${k.motor.edf} mm` : `${m ? `${PE.talla(m.n)} ${m.kv} KV` : '?'} · ${num(k.D, k.D % 1 ? 1 : 0)}×${num(k.P, k.P % 1 ? 1 : 0)}`, kg = u.Mo ? u.Mo.masa : +u.d0.mass.target_g / 1000;
  return [G && G.ok !== false && !mal ? 'ok' : 'ojo', `${esc(n)} · ${k.s}S ${num(k.mah)} mAh<small>${G ? T('eq_empuje', gramos(G.T0 / 9.80665 * 1000), gramos(kg * 1000)) : ''}${G && G.ok === false ? ` ${T('eq_mal')}.` : ''}${extra}</small>`];
}
const filaEquipo = (u) => fila('equipo', ...(u.d0 && (u.k0 || u.Mo) ? txEquipo(u) : ['esp', T('calculando')]), u.Mo ? `<button type="button" class="u-b u-l" data-a="equipo">${T('eq_camb')}</button>` : '');
function pintaControl(u) { const [l, t] = txControl(), k = l + t; if (u.ctl === k) return; u.ctl = k; const f = $('[data-fila=control]', u.el); if (f) f.outerHTML = fila('control', l, t, `<button type="button" class="u-b u-l" data-a="control">${T('ct_conf')}</button>`); }
const nombre = (u) => (u.d0 ? ($('#m-nom') || {}).textContent || u.d0.name || '' : '');
function pintaPanel(u) {
  const a = D.activeElement, k = a && a.dataset && a.dataset.sl === 'nombre' ? a.selectionStart : null; panel(u); pintaSala(u); if (k != null) { const i = $('.sm-panel [data-sl=nombre]', u.el); if (i) { i.focus({ preventScroll: true }); i.setSelectionRange(k, k); } }      // (que no se corte a quien escribe su nombre)
}
function panel(u) {
  const p = $('.sm-panel', u.el), n = esc(nombre(u)); u.ctl = ''; if (u.f === 'vuela') { p.innerHTML = ''; return; }
  if (u.f === 'antes' || u.f === 'carga') {
    const c = !u.Mo, sv = txServos(u);
    p.innerHTML = `<h2>${T('h')} <small>${T('beta')}</small></h2><p class="sm-nom"><span>${n}</span><button type="button" class="sm-lk" data-a="avion">${T('otroav')}</button></p>${u.error ? `<p class="u-av mal">${ic('aviso')}<span>${T('sinmod')}</span></p>` : ''}
      <div class="sm-filas">${fila('servos', ...sv, u.sv ? `<button type="button" class="u-b u-l" data-a="servos">${T('sv_ver')}</button>` : '')}${fila('control', ...txControl(), `<button type="button" class="u-b u-l" data-a="control">${T('ct_conf')}</button>`)}${filaEquipo(u)}<div class="sl-sitio"></div></div>
      <div class="sm-ops">${c ? '' : opciones(u)}</div><button type="button" class="u-b u-cta u-g u-w" data-a="${u.error ? 'reint' : 'volar'}"${c && !u.error ? ' disabled' : ''}>${u.error ? T('reint') : c ? T('calculando') : T('volar')}</button><p class="sm-aviso">${T('aviso')}</p><button type="button" class="u-b u-t sm-vuelve" data-a="taller">${T('volver')}</button>`; return;
  }
  const a = u.an, m = Math.floor(a.t / 60), s = Math.floor(a.t % 60), L = u.f === 'fin' ? cuenta(a, u.Mo, u.E) : [];
  p.innerHTML = `<h2>${u.f === 'pausa' ? T(u.motivo || 'f_pausa') : a.roto ? T('f_choque') : T('f_tierra')}</h2>${u.f === 'fin' ? `<p class="sm-nom">${T('f_vuelo', `${m}:${String(s).padStart(2, '0')}`)}</p><ul class="sm-paso">${L.map((x) => `<li>${x}</li>`).join('')}</ul>` : `${u.motivo === 'ct_perdido' ? `<p class="sm-aviso">${T('ct_espera')}</p>` : ''}<div class="sm-ops">${opciones(u)}</div>`}${u.sala ? '<div class="sl-sitio"></div>' : ''}
    <div class="sm-bts">${u.f === 'pausa' ? `<button type="button" class="u-b u-cta u-g" data-a="seguir">${T(u.motivo === 'ct_perdido' ? (esMovil() ? 'seguir_d' : 'seguir_t') : 'seguir')}</button><button type="button" class="u-b u-l" data-a="volar">${ic('repetir')}${T('otra')}</button><button type="button" class="u-b u-l" data-a="equipo">${ic('equilibrio')}${T('q_h')}</button><button type="button" class="u-b u-l" data-a="control">${ic('emisora')}${T('control')}</button>` : `<button type="button" class="u-b u-cta u-g" data-a="volar">${T('otra')}</button><button type="button" class="u-b u-l" data-a="equipo">${ic('equilibrio')}${T('q_h')}</button>`}<button type="button" class="u-b u-l" data-a="${u.f === 'fin' ? 'taller' : 'antes'}">${u.f === 'fin' ? T('cambiar') : T('salir')}</button></div>`;
}
/* volar con amigos: sim_sala.js y la conexión se bajan sólo al crear una sala o al llegar con un enlace. Sin sala, aquí no hay más que una fila con un botón */
function pintaSala(u) {
  const c = $('.sm-panel .sl-sitio', u.el); if (!c) return; if (u.sala) { u.sala.pinta(c); return; } if (u.f !== 'antes' && u.f !== 'carga') { c.remove(); return; } const q = u.salaE;
  c.innerHTML = `<div class="sl-fila"><i>${ic(q === 'sl_sin' ? 'aviso' : 'personas')}</i><div><b>${T('amigos')}</b><span>${T(q || 'sl_ay')}</span></div><button type="button" class="u-b u-l" data-a="${q === 'sl_sin' ? 'sala-otra' : 'sala'}"${q && q !== 'sl_sin' ? ' disabled' : ''}>${T(q === 'sl_sin' ? 'reint' : 'sl_crea')}</button></div>`;
}
async function entraSala(u, codigo) {
  salSala(u, true); const n = u.salaN = (u.salaN || 0) + 1, vale = () => U === u && u.salaN === n; u.salaC = codigo; u.salaE = codigo == null ? 'sl_creando' : 'sl_ent'; pintaSala(u); let m = null; try { m = await import('./sim_sala.js?v=1'); } catch (e) { console.warn('simulador: sin la sala', e); }
  if (!vale()) return; u.salaE = m ? '' : 'sl_sin'; if (m) { u.sala = m.sala(u, { codigo, op, guarda, dir(c) { history.replaceState(history.state, '', `#sala=${c}`); }, alSitio() { if (u.f === 'antes' && u.Mo) { atras(u); marco(u); } }, sal: () => { salSala(u); foco(u); }, volar: () => { if (U === u) volar(u); }, crea: () => entraSala(u, null) }); if (u.d0 && u.esc && u.esc.a) u.sala.avion(); } pintaSala(u); const b = codigo == null && $('.sl-sitio button', u.el); if (b) b.focus({ preventScroll: true });
}
function salSala(u, sigue) { u.salaN = (u.salaN || 0) + 1; u.salaE = ''; const s = u.sala; if (s) { u.sala = null; s.cierra(); } if (sigue) return; if (/^#sala=/i.test(location.hash)) history.replaceState(history.state, '', '#sim'); if (s && u.f === 'antes' && u.Mo) atras(u); pintaSala(u); }
function pintaBotones(u) {
  const c = { piloto: 'personas', detras: 'avion', avion: 'gafas' }[op.camara], b = (a, i, t, on, k) => `<button type="button" class="u-ib" data-a="${a}" aria-label="${T(t)}" title="${T(t)}${k ? ` (${k})` : ''}"${on == null ? '' : ` aria-pressed="${on}"`}>${ico(i)}</button>`;
  $('.sm-bot', u.el).innerHTML = `<button type="button" class="u-ib sm-beq" data-a="equipo" aria-label="${T('q_h')}" title="${T('q_h')} (E)" aria-pressed="${!!u.eq}">${ic('equilibrio')}<span>${T('q_h')}</span></button>` + b('pausar', 'pausa', 'pausa', null, 'P') + b('volar', 'repetir', 'otra', null, 'R') + b('camara', c, { piloto: 'c_piloto', detras: 'c_detras', avion: 'c_avion' }[op.camara], null, 'C') + `<button type="button" class="u-ib sm-fpv" data-a="fpv" aria-label="${T('fpv')}" title="${T('fpv')} (V)" aria-pressed="${op.camara === 'avion'}">FPV</button>` + b('lenta', 'reloj', 'lenta', !!u.lenta, 'L') + b('sonido', op.sonido ? 'sonido' : 'mudo', 'sonido', !!op.sonido, 'M') + (PA.puede() ? b('pantalla', 'encuadrar', 'pantalla', PA.llena()) : '');
}
/* el teléfono de pie: se pide girarlo (en Android se gira solo al tocar «Volar»). Si se endereza volando, pausa */
function pintaGiro(u) {
  const g = $('.sm-gira', u.el), si = PA.telefono() && PA.dePie() && !op.asi; if (si && u.f === 'vuela') pausar(u);
  g.innerHTML = si ? `${ico('acostado')}<b>${T('gira')}</b><p>${T(PA.puede() ? 'gira_a' : 'gira_i')}</p>${PA.puede() ? `<button type="button" class="u-b u-cta u-g" data-a="horizontal">${T('gira_b')}</button>` : ''}<button type="button" class="u-b u-l" data-a="asi">${T('asi')}</button>` : ''; g.hidden = !si; if (u.f === 'vuela') pintaBotones(u);
}
const cor = (e, t) => { if (e && e.textContent !== t) e.textContent = t; };
function pintaHud(u) {
  const E = u.E, h = $('.sm-hud', u.el); if (!E || (u.f !== 'vuela' && u.f !== 'pausa')) return; const V = u.enMano ? 0 : E.V || 0, alt = Math.max(0, (E.alt != null ? E.alt : -E.pos[2]) - (u.alt0 || 0));
  cor($('.v b', h), num(V * 3.6)); cor($('.a b', h), num(alt, alt < 10 ? 1 : 0)); const g = u.k0 ? u.m.thr : 0; $('.g i', h).style.transform = `scaleX(${g.toFixed(3)})`; cor($('.g b', h), num(g * 100)); if (u.k0 && E.bateria != null) { cor($('.b b', h), num(E.bateria * 100)); $('.b i', h).style.transform = `scaleX(${clamp(E.bateria, 0, 1).toFixed(3)})`; cor($('.b small', h), E.minutos != null && isFinite(E.minutos) && E.minutos < 100 ? T('min', num(E.minutos, E.minutos < 10 ? 1 : 0)) : T('bat')); $('.b', h).classList.toggle('poca', E.bateria < 0.2); }
  const d = Math.hypot(E.pos[0], E.pos[1] - PILOTO.e), av = E.helice === false && u.k0 && !E.enSuelo ? 'sinhel' : E.pierde > 0.3 && !(E.aoa < 0) && !E.enSuelo && alt > 0.5 ? 'pierde' : u.k0 && E.bateria != null && E.bateria < 0.02 ? 'sinbat' : d > 320 && op.camara !== 'avion' ? 'lejos' : ''; const w = $('.sm-grita', u.el); if (u.av !== av) { u.av = av; w.hidden = !av; cor(w, av ? T(av) : ''); w.classList.toggle('mal', av === 'pierde'); }
  const p = $('.sm-guia', u.el); if (!p.hidden && !u.enMano && ((E.enSuelo ? 0 : u.an.aire) > (u.empezar === 'pista' ? 2.5 : 6) || p.textContent === T('t_vuelo2') && !u.gas0)) p.hidden = true;
}
function guia(u) {
  const p = $('.sm-guia', u.el), f = u.m && u.m.fuente, k = (x) => `<kbd>${x}</kbd>`; let h = ''; if (f === 'mando' || f === 'dedos' || esMovil()) h = u.enMano ? (u.k0 && f === 'mando' ? T('t_mano2') : '') : u.empezar === 'pista' && u.k0 ? T(f === 'mando' ? 't_mando' : 't_dedos') : u.gas0 && u.k0 && f === 'mando' && !(MA.gasSuma && MA.gasSuma()) && u.gas0.v > (u.gas0.mx ?? u.m.thr) + 0.1 ? T('t_vuelo2') : ''; else if (u.enMano) h = T('t_mano', k(T('espacio'))); else if (u.empezar === 'pista') h = T('t_pista', k('W'), k('↓')); else h = T('t_vuelo', k('←') + k('→'), k('↓') + k('↑'), k('W') + k('S'));
  p.innerHTML = h ? `<span>${h}</span>` : ''; if (u.enMano) p.innerHTML += `<button type="button" class="u-b u-cta" data-a="lanzar">${T('lanzar')}</button>`; p.hidden = !p.innerHTML;
}

// ------------------------------------------------------------------ pasar de una cosa a otra
/* el panel de equipo y peso, a la izquierda: se puede volar con él abierto (en pantallas chicas, en pausa) */
function equipo(u, on = !u.eq) {
  if (on && (!u.Mo || u.f === 'carga')) return; if (on && u.f === 'vuela' && chico()) pausar(u); const w = $('.sm-eq', u.el), antes = u.eq; u.eq = on; w.hidden = !on; u.el.classList.toggle('con-eq', on); if (on) { PE.pinta(u); w.scrollTop = 0; const b = $('.sq-todo', w); if (b) b.scrollTop = 0; } marco(u); if (u.f === 'vuela') pintaBotones(u);
  if (!on && antes) { u.puesto = null; if (u.f !== 'vuela') { pintaPanel(u); foco(u); } } else if (on && u.f !== 'vuela') { const b = $('[data-a=eq-cierra]', w); if (b) b.focus({ preventScroll: true }); }
}
/* la foto para el panel de equipo: en un rato libre antes de volar. Quien abre el panel o sale a volar antes, la hace en ese momento: volando daría un tirón */
function luego(u) { clearTimeout(u.tF); u.tF = setTimeout(() => (window.requestIdleCallback || setTimeout)(() => { if (U === u && u.f === 'antes' && u.foto) u.foto(); }), 700); }
function pon(u, f) { if (f === 'vuela' && u.foto) u.foto(); else if (f === 'antes') luego(u); u.f = f; if (u.eq && (f === 'carga' || f === 'fin' || f === 'antes' || (f === 'vuela' && chico()))) equipo(u, false); u.el.dataset.f = f; u.el.classList.remove('espera'); H.classList.toggle('sim-vuela', f === 'vuela' || f === 'pausa' || f === 'fin'); u.esc.camara(f === 'antes' || f === 'carga' || (f === 'fin' && !u.E.roto) ? 'muestra' : op.camara); marco(u); pintaPanel(u); if (u.eq) PE.pinta(u); if (f === 'vuela') { pintaBotones(u); guia(u); } dedos(u); }
function marco(u) { if ((u.f === 'vuela' && !u.eq) || u.el.classList.contains('espera')) { u.esc.margen(0, 0); return; } const p = $(u.eq ? '.sm-eq' : '.sm-panel', u.el).getBoundingClientRect(), c = u.el.getBoundingClientRect(); if (p.width > c.width * 0.8) u.esc.margen(0, Math.min(p.height, c.height * 0.72)); else u.esc.margen(p.right - c.left, 0); }
const foco = (u) => { if (u.eq || (D.activeElement && D.activeElement.dataset.sl === 'nombre')) return; const b = $('.sm-panel .u-cta', u.el); if (b) b.focus({ preventScroll: true }); };
function volar(u) { if (!u.Mo) return; if (u.viejo) { prepara(u).then(() => { if (U === u) volar(u); }, (e) => falla(u, e)); return; } if (u.m && u.m.fuente === 'perdido') { MA.usa('teclado'); u.m = MA.lee(); } atras(u); u.motivo = null; u.fu = null; u.alt0 = u.empezar === 'pista' && u.E.alt != null ? u.E.alt : 0; if (u.esc.restaura) u.esc.restaura(); pon(u, 'vuela'); if (D.activeElement && u.el.contains(D.activeElement)) D.activeElement.blur(); if (u.son) u.son.on(op.sonido); }
function pausar(u) { if (u.f !== 'vuela') return; u.motivo = null; pon(u, 'pausa'); foco(u); if (u.son) u.son.on(false); }
/* se desenchufó la radio volando: pausa, y con el panel de equipo cerrado, que si no tapa el aviso */
function perdido(u) { pausar(u); u.motivo = 'ct_perdido'; if (u.eq) equipo(u, false); else pintaPanel(u); }
function seguir(u) { if (u.eq && u.motivo === 'ct_perdido') { equipo(u, false); return; } const solto = u.m && u.m.fuente === 'perdido'; if (solto) MA.usa('teclado'); else if (u.motivo === 'ct_vuelve' && !(MA.gasSuma && MA.gasSuma())) u.gas0 = { v: u.thr || 0, de: null }; u.motivo = null; u.fu = null; pon(u, 'vuela'); if ((solto || u.pal) && MA.gas) MA.gas(u.thr || 0);      // teclas y palancas de pantalla siguen con el gas que llevaba
  if (u.son) u.son.on(op.sonido); if (D.activeElement) D.activeElement.blur(); }
function lanzar(u) { if (!u.enMano) return; u.enMano = false; guia(u); if (u.S.lanza) { u.S.lanza(); u.E = u.S.estado; } }
/* un toque entra en primera persona y otro vuelve a la vista de antes */
function enFpv(u) { const ya = op.camara === 'avion'; if (!ya) op.antes = op.camara; op.camara = ya ? (CAMARAS.includes(op.antes) && op.antes !== 'avion' ? op.antes : 'piloto') : 'avion'; guarda(); u.esc.camara(op.camara); pintaBotones(u); }
function otraCamara(u) { op.camara = CAMARAS[(CAMARAS.indexOf(op.camara) + 1) % CAMARAS.length]; guarda(); u.esc.camara(op.camara); pintaBotones(u); }
function dedos(u) { const c = $('.sm-dedos', u.el), si = (u.f === 'vuela') && esMovil() && mods.C && mods.C.palancas && (!u.m || u.m.fuente !== 'mando'); c.hidden = !si; if (si && !u.pal) { MA.usa('dedos');      // (a la vista antes de ponerlas: escondidas miden cero y el gas salía dibujado en el centro)
    u.pal = mods.C.palancas(c); if (MA.gas) MA.gas(u.thr || 0); } else if (!si && u.pal) { u.pal.quita(); u.pal = null; if (u.f !== 'pausa' && !(u.m && u.m.fuente === 'mando')) MA.usa(null); } }
/* la galería de siempre, por encima; al cerrarla, si el avión es otro, se prepara de nuevo */
function otroAvion(u) {
  const P = window.plane, G = $('#gal'); if (!P.gallery || !G) return; const antes = JSON.stringify(P.design()); G.addEventListener('close', async () => {
    const espera = (ms) => new Promise((r) => setTimeout(r, ms)), otro = () => JSON.stringify(P.design()) !== antes; for (let k = 0; k < 20 && !otro(); k++) await espera(40); if (U !== u || !otro()) return;
    u.Mo = null; u.f = u.el.dataset.f = 'carga'; pintaPanel(u); for (let k = 0; k < 200 && !P.ready(); k++) await espera(50); await espera(200); for (let k = 0; k < 200 && !P.ready(); k++) await espera(50); if (U === u) deNuevo(u);      // (enseguida: que no se pueda echar a volar el de antes)
  }, { once: true }); P.gallery.open({});
}
function deNuevo(u, mismo) { if (u.eq) equipo(u, false); if (!mismo) u.fir = null; u.sv = u.Mo = u.Mo0 = u.S = u.E = u.pares = u.d = null; u.el.dataset.f = 'carga'; u.error = false; u.f = 'carga'; pintaPanel(u); setTimeout(() => prepara(u).then(() => { if (U === u) { pon(u, 'antes'); foco(u); } }, (e) => falla(u, e)), 30); }
function falla(u, e) { console.error(e); if (U !== u) return; u.error = true; pintaPanel(u); }
function accion(u, a, b) {
  if (a === 'reint') deNuevo(u, true); else if (a === 'avion') otroAvion(u); else if (a === 'volar') volar(u); else if (a === 'pausar') pausar(u); else if (a === 'seguir') seguir(u); else if (a === 'lanzar') lanzar(u); else if (a === 'camara') otraCamara(u); else if (a === 'fpv') enFpv(u); else if (a === 'antes') { atras(u); pon(u, 'antes'); } else if (a === 'equipo') equipo(u); else if (a === 'eq-cierra') equipo(u, false); else if (PE.accion(u, a)) { if (b && u.f !== 'vuela') return; } else if (a === 'taller') u.api.cierra(); else if (a === 'sala') { entraSala(u, null); return; } else if (a === 'sala-otra') { entraSala(u, u.salaC); return; }
  else if (a === 'lenta') { u.lenta = !u.lenta; pintaBotones(u); } else if (a === 'sonido') { op.sonido = !op.sonido; guarda(); u.son ||= sonido(); u.son.on(op.sonido); pintaBotones(u); }
  else if (a === 'servos') u.api.cierra(() => { const s = $('#rail [data-k=servos], #rail [data-rail=servos], #m-tabs [data-k=servos]'); if (s) s.click(); }); else if (a === 'control' && mods.C) { u.conf = true; mods.C.abre(null, { alCerrar() { u.conf = false; if (U === u) { pintaPanel(u); } } }); } if (b && b.isConnected && !(['control', 'equipo'].includes(a) && u.f !== 'vuela')) b.blur();
}
function teclas(e) {
  const u = U; if (!u) return; const dlg = D.querySelector('dialog[open]'); if (e.target.closest && e.target.closest('dialog')) return; e.stopPropagation(); if (PE.tecla(u, e)) { e.preventDefault(); return; } if (dlg || u.conf || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) { if (e.type === 'keydown' && /^(Enter|Escape)$/.test(e.key) && e.target.tagName === 'INPUT') { e.preventDefault(); e.target.blur(); } return; } if (e.type !== 'keydown' || e.repeat) return;
  const k = e.key.toLowerCase(), v = u.f === 'vuela'; if (k === 'e' && (v || u.f === 'pausa' || u.f === 'antes')) equipo(u); else if (k === 'escape' && u.eq) equipo(u, false); else if (k === 'escape' || k === 'p') { if (v) pausar(u); else if (u.f === 'pausa') seguir(u); else if (k === 'escape' && u.f === 'antes') u.api.cierra(); } else if ((k === 'r' || k === 'backspace') && ['vuela', 'pausa', 'fin'].includes(u.f)) volar(u); else if (k === 'c' && v) otraCamara(u); else if (k === 'v' && v) enFpv(u); else if (k === 'l' && v) accion(u, 'lenta'); else if (k === 'm') accion(u, 'sonido'); else return; e.preventDefault();
}

export async function abre(api) {
  cierra(); const el = D.createElement('section'); el.id = 'sim'; el.setAttribute('data-no-i18n', ''); el.setAttribute('translate', 'no'); el.setAttribute('aria-label', T('tab')); el.dataset.f = 'carga';
  el.innerHTML = `<div class="sm-3d" role="img" aria-label="${T('campo')}"></div><div class="sm-hud"><div class="v"><b>0</b> km/h<small>${T('vel')}</small></div><div class="a"><b>0</b> m<small>${T('alt')}</small></div><div class="g"><span><b>0</b> %</span><s><i></i></s><small>${T('gas')}</small></div><div class="b"><span><b>100</b> %</span><s><i></i></s><small></small></div></div>
    <div class="sm-lupa" hidden></div><div class="sm-bot"></div><p class="sm-grita" role="status" hidden></p><div class="sm-guia" hidden></div><div class="sm-dedos" hidden></div><div class="sm-gira" hidden></div><aside class="sm-eq" aria-label="${T('q_h')}" hidden></aside><div class="sm-panel" aria-live="polite"><p class="sm-esp"><span class="spin"></span>${T('cargando')}</p></div>`;
  D.body.append(el); const u = U = { el, api, f: 'carga', m: null }; addEventListener('keydown', teclas, true); addEventListener('keyup', teclas, true); el.addEventListener('click', (e) => { const b = e.target.closest('[data-a]'), s = e.target.closest('[data-seg] button'); if (b && !b.disabled) { const q = b.dataset.a; if (q === 'volar' || q === 'seguir') PA.entraSola(); if (q === 'pantalla') PA.cambia(); else if (q === 'horizontal') PA.entra(); else if (q === 'asi') { op.asi = 1; guarda(); pintaGiro(u); foco(u); } else accion(u, q, b); } else if (s) { const k = s.closest('[data-seg]').dataset.seg; if (k === 'viento') op.viento = +s.dataset.v; else if (k === 'ayuda') op.ayuda = +s.dataset.v; else op.empezar = u.empezar = s.dataset.v; guarda(); if (k === 'viento' && u.S && u.S.viento) u.S.viento(VIENTO[op.viento]); if (k === 'ayuda') { /* vale desde ya */ } else if (u.f === 'antes') { atras(u); marco(u); } else u.cambio = true; $$('button', s.parentElement).forEach((x) => x.setAttribute('aria-checked', String(x === s))); } });
  PE.engancha(u, $('.sm-eq', el), { recarga: (c) => recarga(u, c) }); u.peso = () => pesoNuevo(u); D.addEventListener('m3d:balance', u.peso); u.vis = () => { if (D.hidden) { pausar(u); if (u.sala) u.sala.esconde(); } }; D.addEventListener('visibilitychange', u.vis); u.noMira = PA.mira(() => { if (U === u) pintaGiro(u); }); pintaGiro(u); await new Promise((r) => setTimeout(r, 30)); if (U !== u) return;
  try { u.esc = escena($('.sm-3d', el), { movil: esMovil(), lupa: $('.sm-lupa', el) }); u.fpv = visor(u); } catch (e) { console.error(e); $('.sm-panel', el).innerHTML = `<p>${T('sin3d')}</p><button type="button" class="u-b u-l" data-a="taller">${T('volver')}</button>`; return; }
  u.giro = new ResizeObserver(() => marco(u)); u.giro.observe(el); u.quita = MA.on ? MA.on('desenchufa', () => { if (U === u && u.f === 'vuela') perdido(u); }) : null; u.esc.camara('muestra'); pon(u, 'carga'); if (api.sala != null) entraSala(u, api.sala); try { await prepara(u); if (U === u) { pon(u, 'antes'); foco(u); } } catch (e) { falla(u, e); }
}
export function cierra() { const u = U; if (!u) return; U = null; if (u.sala) { u.sala.cierra(); u.sala = null; } cancelAnimationFrame(u.raf); removeEventListener('keydown', teclas, true); removeEventListener('keyup', teclas, true); D.removeEventListener('visibilitychange', u.vis); D.removeEventListener('m3d:balance', u.peso); clearTimeout(u.tP); if (u.noMira) u.noMira(); if (u.giro) u.giro.disconnect(); if (u.quita) u.quita(); if (u.pal) { u.pal.quita(); MA.usa(null); } if (u.son) u.son.fin(); if (u.esc) u.esc.fin(); u.el.remove(); }
/* la dirección cambió con el simulador abierto (otro enlace, «atrás»): a esa sala, o a ninguna */
export function vaSala(c) { const u = U; if (!u || !u.esc) return; if (c == null) { if (u.sala || u.salaE) salSala(u); } else if (!u.sala || u.sala.codigo !== c.trim().toUpperCase()) entraSala(u, c); }
export const direccion = () => (U && U.sala && U.sala.codigo ? `#sala=${U.sala.codigo}` : '#sim');
export const cierraEquipo = () => { if (U && U.eq) equipo(U, false); };
export function idioma() { const u = U; if (!u || !u.esc) return; u.el.setAttribute('aria-label', T('tab')); cor($('.v small', u.el), T('vel')); cor($('.a small', u.el), T('alt')); cor($('.g small', u.el), T('gas')); u.av = null; pintaPanel(u); $('.sm-eq', u.el).setAttribute('aria-label', T('q_h')); PE.pinta(u); if (u.f === 'vuela') { pintaBotones(u); guia(u); } if (u.sala) u.sala.idioma(); }
export const estado = () => U && { f: U.f, E: U.E, an: U.an, Mo: U.Mo, ms: U.ms, msP: U.msP, fps: U.fps, m: U.m, info: U.esc && U.esc.info(), empezar: U.empezar, sala: U.sala ? U.sala.estado() : null, u: U };
