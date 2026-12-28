// Taller de aviones RC — simulador: del diseño al modelo de vuelo. Sin DOM ni three.js: corre igual en la página, en un worker y en node (docs/avion/tests/test_sim_modelo.mjs).
// modelo(d, {getAf, balance, radio, kit, masas}) → Mo, sólo números y listas normales (JSON.stringify vale). Lo que significa cada campo está al final del archivo.
// De dónde sale cada cosa:
//   · Alas, colas y derivas: secFrame() de geom.js, las mismas que se ven y se imprimen, partidas en franjas a los DOS lados.
//   · Cómo se estorban unas franjas a otras: red de vórtices de herradura (Katz y Plotkin, «Low-Speed Aerodynamics», cap. 12), la misma cuenta que fuerza_calc.js pero con el avión
//     entero, para que sirva también resbalando y girando. De ahí salen las matrices W, K, S y D.
//   · Cuerpo: momento de un cuerpo esbelto (Munk, NACA Report 184, 1924, con su factor por esbeltez) y resistencia de través (Allen y Perkins, NACA Report 1048, 1951).
//   · Masas: las de equilibrio.js pieza a pieza, puestas en su sitio en las tres direcciones; inercia de cada una por el teorema de Steiner.
//   · Mandos: lo que de verdad mueve cada servo con su varilla (respuesta de /api/plane/radio/check y linkgeo.js).
//   · Motor, hélice y batería: grupo() de fuerza_motor.js.
// Marcos: diseño = X hacia la cola, Y a la derecha, Z arriba, mm. Mo = ejes del avión desde su centro de gravedad: x al morro, y a la derecha, z ABAJO, m, kg, s, rad.
import { surf, secFrame, sectionRes, ctrlList, isOn, isFW, isV3, wingKinds, roleOf, twinFins, isVTail, shapeOf, stats, buildPreview, clamp } from './geom.js?v=3';
import { zAt } from './airfoil.js?v=2';
import { bodyOf, hold, useAf, noseMotor, nacelles, edfData, gearLayout, floatLayout, strutLayout, boomLayout, sponsons } from './bodygeo.js?v=1';
import { foil } from './fuerza_geo.js?v=1';
import { NC, RHO, G9, NU, clMax, alpha0Net } from './fuerza_calc.js?v=1';
import { equipo, grupo } from './fuerza_motor.js?v=1';
import { equilibrio } from './equilibrio.js?v=1';
import { servosDe } from './equipo_servos.js?v=1';
import { assistOf } from './sizing.js?v=3';
import { motorInfo, podZb, finsInfo, planform, enEspuma } from './tailless.js?v=2';
import { catalog } from './catalog.js?v=1';
import { twinY } from './twin.js?v=1';
import { createSim, effect, MIX_CAP } from './linkgeo.js?v=1';

const PI = Math.PI, D2R = PI / 180, NT = 21, sum = (L, f = (x) => x) => L.reduce((a, q) => a + f(q), 0), r6 = (v) => Math.round(v * 1e7) / 1e7;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], cruz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => { const l = Math.sqrt(dot(a, a)) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }, mezcla = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

// ================================================================== mandos
/* Recorridos de siempre cuando no hay servos que mirar (los mismos que pone «Servos y mandos»: radio_links.py TRAVEL) */
const RECORRIDO = { ail: 22, ele: 20, rud: 25, flap: 35, spoiler: 35 }, DIFF = 0.3, VEL = 60 / 0.12 * 0.5;       // VEL: servo de 9 g, 60° en 0,12 s, y el mando gira más o menos la mitad que el servo
const baja = (v, diff) => (v < 0 ? v * (1 - diff) : v);
function topes(mix, diff) {
  let lo = 0, hi = 0, m = 0; const K = Object.keys(mix);
  for (const k of K) { for (const x of ['ail', 'ele', 'rud'].includes(k) ? [mix[k], -mix[k]] : [mix[k]]) { const y = k === 'ail' ? baja(x, diff) : x; lo += Math.min(y, 0); hi += Math.max(y, 0); } m = Math.max(m, Math.abs(mix[k])); }
  const cap = K.length > 1 ? MIX_CAP * m : m; return [Math.max(lo, -cap), Math.min(hi, cap)];
}
/* Lo que se mueve un mando (grados, > 0 = borde de salida ARRIBA, o a la DERECHA en las derivas) con las palancas st = {ail, ele, rud: −1…1; flap, spoiler: 0…1} */
export function pide(m, st) {
  let v = 0; for (const k in m.mix) { const x = m.mix[k] * (+st[k] || 0); v += k === 'ail' ? baja(x, m.diff) : x; }
  const [a, b] = m.rango; if (!(b > a)) return 0; const u = (clamp(v, a, b) - a) / (b - a) * (NT - 1), i = Math.min(NT - 2, Math.floor(u)); return m.tabla[i] + (m.tabla[i + 1] - m.tabla[i]) * (u - i);
}
/* Un mando muy abierto ya no hace el efecto entero: se le despega el aire. Forma de la curva K′ de DATCOM (§6.1.1.1) para un mando del 25 % de la cuerda, a ojo: es una estimación */
const EF = [[0, 1], [12, 1], [20, 0.88], [30, 0.72], [40, 0.6], [60, 0.45], [90, 0.3]];
export function efecto(deg) { const a = Math.abs(deg); for (let i = 1; i < EF.length; i++) if (a <= EF[i][0]) return EF[i - 1][1] + (EF[i][1] - EF[i - 1][1]) * (a - EF[i - 1][0]) / (EF[i][0] - EF[i - 1][0]); return 0.3; }
/* Parte de lo que dice el perfil delgado que de verdad da un mando poco abierto. W. F. Phillips, «Mechanics of Flight», §1.7 (rendimiento de la charnela; ensayos de Abbott y von Doenhoff, «Theory of Wing Sections»):
   con un mando del 25 % de la cuerda, cerca de 0,9 con la ranura tapada y de 0,7 con ella abierta. Un avión RC está en medio (bisagra de cinta o de varilla): 0,8. Cifras del libro citadas de memoria */
export const RENDIMIENTO = 0.8;

// los mandos que tiene el avión, con el mismo nombre que en «Servos y mandos»: wing.c1.R, htail.elevator.L, vtail.rudder.C
function lista(d, getAf) {
  const out = [];
  for (const k of [...wingKinds(d), ...['htail', 'vtail'].filter((q) => isOn(d, q))]) {
    const S = surf(d, k); let L = []; try { L = ctrlList(d, k, getAf); } catch { L = []; }
    for (const c of L) for (const lado of k === 'vtail' && !twinFins(d) ? [0] : [1, -1]) {
      const T = c.type || c.group, t = (c.sa + c.sb) / 2 / S.L, tipo = k === 'htail' && isVTail(d) ? 'ruddervator' : T;
      const viejo = k === 'wing' && !Array.isArray(d.wing.controls), id = `${k}.${k === 'htail' ? 'elevator' : k === 'vtail' ? 'rudder' : viejo ? (isFW(d) ? 'elevons' : 'ailerons') : c.id}.${lado > 0 ? 'R' : lado < 0 ? 'L' : 'C'}`;
      out.push({ id, k, lado, tipo, sa: c.sa / S.L, sb: c.sb / S.L, hinge: (q) => (c.hingeAt ? c.hingeAt(q) : c.hinge), t, canard: roleOf(d, k) === 'canard', te: tipo !== 'spoiler' });
    }
  }
  return out;
}
const casi = { ailerons: 'aileron', elevons: 'elevon' };
function mezclas(c, d) {                                                 // = radio_links.mix_of
  const s = c.lado < 0 ? -1 : 1, R = RECORRIDO, t = c.tipo, m = {};
  if (['aileron', 'flaperon', 'elevon'].includes(t)) m.ail = s * R.ail; if (t === 'flaperon') m.flap = -0.5 * R.flap; if (t === 'flap') m.flap = -R.flap; if (t === 'spoiler') m.spoiler = R.spoiler;
  if (t === 'elevon' || t === 'ruddervator') m.ele = R.ele; if (t === 'elevator') m.ele = c.canard ? -R.ele : R.ele; if (t === 'rudder') m.rud = R.rud;
  if (t === 'ruddervator') m.rud = -Math.sign(surf(d, 'htail').roll || 1) * s * R.rud;                                        // hacia la derecha: sube el lado cuya cara de arriba mira a la derecha
  return m;
}
// la recta alrededor de la que gira (mm, diseño): e ya orientada para que +δ suba el borde de salida (o lo lleve a la derecha), como en interfaz_radio.md §1
function gozne(c, d, getAf) {
  const S = surf(d, c.k), P = (t) => { const h = c.hinge(t); return secFrame(S, t, c.lado < 0)(h, zAt(sectionRes(d, c.k, t, getAf), h, c.te ? 'mid' : 'up')).map((v) => Math.round(v * 100) / 100); }, a = P(c.sa), b = P(c.sb); let e = unit(sub(b, a)); if (c.k === 'vtail' ? e[2] < 0 : e[1] > 0) e = e.map((v) => -v); return { a, b, e };
}
function mandos(d, L, radio, avisos, balsa, getAf) {
  const M = {}, by = radio ? new Map(radio.controls.map((c) => [c.id, c])) : null, sim = radio ? createSim(radio) : null, sin = [];
  const T = (catalog.servos || {}).types || {}, usa = new Map(); if (radio) for (const l of radio.links) if (l.ok) usa.set(l.control, { l, s: radio.servos.find((s) => (s.links || []).includes(l.id)) });
  for (const c of L) {
    let q = by && by.get(c.id); if (by && !q) { const [, cid, sd] = c.id.split('.'); q = radio.controls.find((x) => x.surface === c.k && x.side === sd && (x.cid === cid || x.type === c.tipo || x.type === casi[cid])); }
    const o = { id: q ? q.id : c.id, tipo: c.tipo, sup: c.k, lado: c.lado, bisagra: q && q.hinge ? { a: q.hinge.a, b: q.hinge.b, e: q.hinge.e } : gozne(c, d, getAf), ...(q && q.pieces ? { piezas: q.pieces } : {}) }; c.mid = o.id;
    if (balsa && c.tipo === 'flap') { M[o.id] = { ...o, mix: {}, diff: 0, rango: [0, 0], tabla: new Array(NT).fill(0), recorrido: [0, 0], vel: VEL, fijo: true }; continue; }      // en balsa los flaps van fijos
    if (q && !(q.id in M)) {
      const diff = +((radio.radio || {}).diff ?? DIFF), rango = [...q.range], src = q.follows ? q.follows.id : q.id, u = usa.get(src), real = sim.driven.has(src), ratio = q.follows ? q.follows.ratio : 1;
      let tabla = Array.from({ length: NT }, (_, i) => rango[0] + (rango[1] - rango[0]) * i / (NT - 1)), vel = VEL;
      if (real && u) {
        // se le pide al servo cada punto del recorrido y se mira a dónde llega el mando con su varilla
        const r0 = by.get(src).range, L4 = sim.links.get(u.l.id), primero = (u.s.links || [])[0] === u.l.id;
        if (primero && L4) tabla = tabla.map((v) => { const cmd = clamp(q.follows ? v / (ratio || 1) : v, r0[0], r0[1]), g = cmd >= 0 ? (r0[1] > 1e-9 ? u.l.th_up * cmd / r0[1] : 0) : (r0[0] < -1e-9 ? u.l.th_dn * cmd / r0[0] : 0), bien = (u.l.dir > 0) !== !!u.s.reverse ? g : -g, lim = u.l.geo.th_lim || L4.L.th_lim, de = L4.L.delta(clamp(bien, Math.max(lim[0], -60), Math.min(lim[1], 60))); return (de ?? 0) * ratio; });
        const st = T[u.s.type], th = Math.max(Math.abs(u.l.th_up || 0), Math.abs(u.l.th_dn || 0), 5); vel = 60 / ((st && st.speed) || 0.12) * Math.max(...tabla.map(Math.abs)) / th;
      } else sin.push(o.id);
      M[o.id] = { ...o, mix: { ...q.mix }, diff, rango, tabla: tabla.map(r6), recorrido: [Math.min(...tabla), Math.max(...tabla)].map(r6), vel: r6(vel) };
    } else {
      const mix = mezclas(c, d), rango = topes(mix, DIFF); sin.push(o.id);
      M[o.id] = { ...o, mix, diff: DIFF, rango, tabla: Array.from({ length: NT }, (_, i) => r6(rango[0] + (rango[1] - rango[0]) * i / (NT - 1))), recorrido: rango, vel: VEL };
    }
  }
  if (!L.length) avisos.push({ id: 'sin_mandos' }); else if (balsa) avisos.push({ id: 'balsa_recorridos' }); else if (sin.length) avisos.push({ id: 'recorridos_normales', mandos: sin });
  return M;
}
/* ¿Está todo para volar? → [{fn: 'ail'|'ele'|'rud'|'flap'|'spoiler', ok, que, mandos: [ids]}]
   que: '' bien · 'sin_mando' el avión no lo lleva · 'falta' no tiene servo · 'reves' el servo gira al revés · 'traba' la varilla no llega a su tope · 'balsa' recorridos normales (en balsa no hay taller de servos)
   check = respuesta de /api/plane/radio/check; sin ella, todo lo que haya sale como «falta» */
export function revisa(d, check = null, getAf = null) {
  const L = getAf ? (useAf(getAf), hold(d, () => lista(d, getAf))) : null, balsa = (d.build || {}).method === 'balsa', C = check ? check.controls : (L || []).map((c) => ({ id: c.id, type: c.tipo, mix: mezclas(c, d), range: [0, 0] })), sim = check ? createSim(check) : null, cg = [stats(d).cg_x, 0, 0], out = [];
  for (const fn of ['ail', 'ele', 'rud', 'flap', 'spoiler']) {
    const Q = C.filter((c) => c.mix && c.mix[fn]), m = Q.map((c) => c.id); if (!Q.length) { if (!['flap', 'spoiler'].includes(fn)) out.push({ fn, ok: fn === 'rud' && C.some((c) => c.mix && c.mix.ail), que: 'sin_mando', mandos: [] }); continue; }
    if (balsa) { out.push({ fn, ok: true, que: 'balsa', mandos: m }); continue; }
    if (!sim) { out.push({ fn, ok: false, que: 'falta', mandos: m }); continue; }
    const falta = m.filter((id) => sim.orphans.includes(id)); if (falta.length) { out.push({ fn, ok: false, que: 'falta', mandos: falta }); continue; }
    const r = sim.simulate({ [fn]: 1 }), mal = Q.filter((c) => { const v = r.controls[c.id], w = c.mix[fn]; return Math.abs(v) > 0.5 && Math.sign(v) !== Math.sign(w); }).map((c) => c.id), corto = Q.filter((c) => Math.abs(r.controls[c.id]) < 0.6 * Math.min(Math.abs(c.mix[fn]) * (fn === 'ail' && c.mix[fn] < 0 ? 1 - (+check.radio.diff || 0) : 1), Math.max(...c.range.map(Math.abs)))).map((c) => c.id);
    const e = effect(check.controls, r.controls, cg), va = { ail: e.roll, ele: e.pitch, rud: e.yaw }[fn];
    out.push(mal.length || (va !== undefined && va < -0.02) ? { fn, ok: false, que: 'reves', mandos: mal.length ? mal : m } : corto.length ? { fn, ok: false, que: 'traba', mandos: corto } : { fn, ok: true, que: '', mandos: m });
  }
  return out;
}
/* Servos del avión: si no los tiene, se ponen solos (en el servidor, como hace «Servos y mandos»). → {radio, check, solos} o null (balsa o avión sin mandos). pon(ruta, cuerpo) → respuesta JSON; por defecto, fetch.
   zones=true: la misma dirección que pide «Servos y mandos». Así sale de la memoria o de lo ya hecho; sin eso arrancaba el motor de Python (9,8 MB) sólo para esta cuenta. ligero: con datos móviles, al servidor (engine.js) */
export async function servos(d, { kind = null, pon = null } = {}) {
  const k = kind || (d.build || {}).method || 'print3d'; if (k === 'balsa') return null;
  const post = pon || (async (u, b) => { const r = await fetch(u, { method: 'POST', ligero: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status); return r.json(); });
  if (d.radio && d.radio.on !== false && (d.radio.servos || []).length) { const check = await post(`/api/plane/radio/check?kind=${k}&zones=true`, d); return { radio: check.radio, check, solos: false }; }
  const a = await post(`/api/plane/radio/auto?kind=${k}&zones=true`, d); return a && a.check && a.check.controls.length ? { radio: a.radio, check: a.check, solos: true } : null;
}

// ================================================================== franjas
// bordes de franja: repartidos, y con uno justo en cada quiebro del ala y en cada extremo de un mando (= edges() de fuerza_geo.js)
function bordes(n, stops) {
  const E = Array.from({ length: n + 1 }, (_, i) => i / n), fijo = new Set([0, n]);
  for (const s of stops) { if (!(s > 0.02 && s < 0.98)) continue; let k = 1; for (let i = 1; i < n; i++) if (Math.abs(E[i] - s) < Math.abs(E[k] - s)) k = i; if (!fijo.has(k)) { E[k] = s; fijo.add(k); } }
  const K = [...fijo].sort((a, b) => a - b); for (let j = 1; j < K.length; j++) for (let i = K[j - 1] + 1; i < K[j]; i++) E[i] = E[K[j - 1]] + (E[K[j]] - E[K[j - 1]]) * (i - K[j - 1]) / (K[j] - K[j - 1]);
  return E;
}
function franjas(d, L, getAf) {
  const wk = wingKinds(d), out = [], C = (P) => P.map((v) => v / 1000);
  const mete = (o, P0, P1, F, arr) => {                                  // P0, P1 = [borde de ataque, borde de salida] de dentro y de fuera; arr = hacia dónde mira el extradós
    // dentro→fuera en el lado derecho y al revés en el izquierdo: así «arriba» sale siempre arriba
    const [a, b] = o.lado < 0 && o.sup !== 'vtail' && o.sup !== 'winglet' ? [P1, P0] : [P0, P1];
    out.push({ ...o, a, b, fuera: a === P1 ? 'a' : 'b', slopes: F.slopes, a0: F.a0, th: F.th, camb: F.camb, arr });
  };
  for (const k of [...wk, ...['htail', 'vtail'].filter((q) => isOn(d, q))]) {
    const S = surf(d, k), Q = L.filter((c) => c.k === k), n = k === 'vtail' ? 5 : k === 'htail' ? 6 : roleOf(d, k) === 'canard' ? 7 : wk.length > 2 ? 9 : wk.length > 1 ? 11 : 14;
    const E = bordes(n, [...(S.nodes ? S.nodes.map((q) => q.y / S.L) : S.kink ? [S.kink.t] : []), ...Q.flatMap((c) => [c.sa, c.sb])]);
    for (const lado of k === 'vtail' && !twinFins(d) ? [0] : [1, -1]) {
      const P = E.map((t) => { const f = secFrame(S, t, lado < 0); return [C(f(0, 0)), C(f(1, 0))]; });
      for (let i = 0; i < n; i++) {
        const t = (E[i] + E[i + 1]) / 2, f = secFrame(S, t, lado < 0), arr = sub(f(0.3, 1), f(0.3, 0)), mio = Q.filter((c) => c.lado === lado && t > c.sa && t < c.sb);
        mete({ id: `${k}${lado > 0 ? 'R' : lado < 0 ? 'L' : ''}${i}`, sup: k, lado, t, punta: i === n - 1, ctl: mio.map((c) => ({ c, h: c.hinge(t) })) }, P[i], P[i + 1], foil(sectionRes(d, k, t, getAf)), arr);
      }
    }
  }
  const w = d.winglets;
  if (isFW(d) && w && w.on && +w.height > 1) {
    const fi = finsInfo(d, planform(d)), S = surf(d, 'wing'), Z0 = S.z + S.L * Math.tan(S.dih * D2R), kap = clamp(+w.cant || 0, -30, 45) * D2R, F0 = foil(getAf(w.airfoil || 'naca:0008')), n = 4;
    for (const lado of [1, -1]) for (let i = 0; i < n; i++) {
      const P = (s) => { const h = s * +w.height, c = +w.root_chord + (+w.tip_chord - +w.root_chord) * s, x = fi.X0 + (+w.sweep || 0) * s, y = lado * (S.L + h * Math.sin(kap)), z = Z0 + h * Math.cos(kap); return [C([x, y, z]), C([x + c, y, z])]; };
      mete({ id: `winglet${lado > 0 ? 'R' : 'L'}${i}`, sup: 'winglet', lado, t: (i + 0.5) / n, punta: i === n - 1, ctl: [] }, P(i / n), P((i + 1) / n), { ...F0, a0: 0, slopes: F0.slopes.map(() => 0), camb: 0 }, [0, lado, 0]);
    }
    for (const q of out) if (q.sup === 'wing' && q.punta) q.junta = true;          // la punta del ala sigue en la deriva: no hay borde libre
  }
  return out;
}

// ================================================================== red de vórtices del avión entero
// velocidad en P de una herradura A→B con las patas hacia +X (Γ = 1; × 1/4π fuera). Igual que horse() de fuerza_calc.js, sin hypot (que es lenta)
function herradura(P, A, B, e2, out) {
  let u = 0, v = 0, w = 0; const ax = P[0] - A[0], ay = P[1] - A[1], az = P[2] - A[2], bx = P[0] - B[0], by = P[1] - B[1], bz = P[2] - B[2], ra = Math.sqrt(ax * ax + ay * ay + az * az), rb = Math.sqrt(bx * bx + by * by + bz * bz);
  const cx = ay * bz - az * by, cy = az * bx - ax * bz, cz = ax * by - ay * bx, c2 = cx * cx + cy * cy + cz * cz, lx = ax - bx, ly = ay - by, lz = az - bz, core = e2 * (lx * lx + ly * ly + lz * lz);
  if (c2 + core > 1e-16) { const k = (lx * (ax / ra - bx / rb) + ly * (ay / ra - by / rb) + lz * (az / ra - bz / rb)) / (c2 + core); u += k * cx; v += k * cy; w += k * cz; }
  let h = ay * ay + az * az + e2, k; if (h > 1e-16) { k = (1 + ax / ra) / h; v += k * az; w -= k * ay; }
  h = by * by + bz * bz + e2; if (h > 1e-16) { k = (1 + bx / rb) / h; v -= k * bz; w += k * by; }
  out[0] = u; out[1] = v; out[2] = w;
}
// A·X = R por filas, con pivote. R = n × m, plana; se queda con la solución
function resuelve(A, R, n, m) {
  for (let k = 0; k < n; k++) {
    let p = k, big = Math.abs(A[k * n + k]); for (let i = k + 1; i < n; i++) { const a = Math.abs(A[i * n + k]); if (a > big) { big = a; p = i; } } if (!(big > 1e-13)) throw new Error('singular');
    if (p !== k) { for (let j = k; j < n; j++) { const t = A[k * n + j]; A[k * n + j] = A[p * n + j]; A[p * n + j] = t; } for (let j = 0; j < m; j++) { const t = R[k * m + j]; R[k * m + j] = R[p * m + j]; R[p * m + j] = t; } }
    const d = 1 / A[k * n + k], ak = k * n, rk = k * m;
    for (let i = k + 1; i < n; i++) { const ai = i * n, f = A[ai + k] * d; if (f === 0) continue; for (let j = k + 1; j < n; j++) A[ai + j] -= f * A[ak + j]; const ri = i * m; for (let j = 0; j < m; j++) R[ri + j] -= f * R[rk + j]; }
  }
  for (let i = n - 1; i >= 0; i--) { const ai = i * n, ri = i * m; for (let j = i + 1; j < n; j++) { const f = A[ai + j]; if (f === 0) continue; const rj = j * m; for (let q = 0; q < m; q++) R[ri + q] -= f * R[rj + q]; } const d = 1 / A[ai + i]; for (let q = 0; q < m; q++) R[ri + q] *= d; }
}
function red(F, ids, nc = NC) {
  const P = [], N = F.length, tx = (e, x) => mezcla(e[0], e[1], x);
  F.forEach((s, si) => {
    // la franja de la punta se queda a 1/4 de su ancho del borde (Hough 1973), como en fuerza_calc.js
    let { a, b } = s; if (s.punta && !s.junta) { const corre = (p, r) => p.map((v, k) => mezcla(v, r[k], 0.25)); if (s.fuera === 'b') b = corre(b, a); else a = corre(a, b); }
    const qa = tx(a, 0.25), qb = tx(b, 0.25), c0 = mezcla(a[0], b[0], 0.5), c1 = mezcla(a[1], b[1], 0.5), cv = unit(sub(c1, c0)), sv = sub(qb, qa), n = unit(cruz(cv, sv)), sg = Math.sign(dot(n, s.arr)) || 1;
    const real = Math.hypot(s.b[0][1] - s.a[0][1], s.b[0][2] - s.a[0][2]), w = Math.hypot(b[0][1] - a[0][1], b[0][2] - a[0][2]);
    Object.assign(s, { A: qa, B: qb, c0, cv, n, sg, w, real, c: Math.sqrt(dot(sub(c1, c0), sub(c1, c0))), cosL: Math.min(1, w / Math.sqrt(dot(sv, sv))), i0: P.length }); s.a00 = sg * s.a0; s.kc = 2 * PI * s.cosL;
    const fix = s.a0 - alpha0Net(s.slopes);
    for (let k = 0; k < nc; k++) P.push({ A: tx(a, (k + 0.25) / nc), B: tx(b, (k + 0.25) / nc), C: mezcla(tx(a, (k + 0.75) / nc), tx(b, (k + 0.75) / nc), 0.5), n, sl: sg * (s.slopes[k] + fix), x: (k + 0.25) / nc, si, w, sup: s.sup, lado: s.lado });
  });
  const n = P.length, M = new Float64Array(n * n), v = [0, 0, 0];
  for (let i = 0; i < n; i++) { const p = P[i]; for (let j = 0; j < n; j++) { const q = P[j], e2 = q.sup === p.sup ? 0 : (0.5 * Math.max(q.w, p.w)) ** 2; herradura(p.C, q.A, q.B, e2, v); M[i * n + j] = (v[0] * p.n[0] + v[1] * p.n[1] + v[2] * p.n[2]) / (4 * PI); } }
  // columnas: una por franja (esa franja ve el aire 1 rad más de frente), la curvatura de los perfiles y una por mando (1 rad)
  const m = N + 1 + ids.length, R = new Float64Array(n * m);
  P.forEach((p, i) => { R[i * m + p.si] = -1; R[i * m + N] = p.sl; for (const { c, h } of F[p.si].ctl) if (c.te) { const f = Math.min(1, Math.max(0, (i - F[p.si].i0 + 1) - h * nc)); R[i * m + N + 1 + ids.indexOf(c.mid)] = -f * F[p.si].sm; } });
  resuelve(M, R, n, m);
  // por franjas: circulación G y su centro
  const G = new Float64Array(N * m), X = new Float64Array(N * m);
  P.forEach((p, i) => { for (let j = 0; j < m; j++) { G[p.si * m + j] += R[i * m + j]; X[p.si * m + j] += R[i * m + j] * p.x; } });
  return { G, X, m };
}

/* Mo.paneles y matrices. org = centro de gravedad en el diseño (mm) */
function aire(F, Ls, org, V) {
  const N = F.length, ids = [...new Set(Ls.filter((c) => c.te).map((c) => c.mid))];
  for (const s of F) s.sm = 0;                                            // hacia dónde empuja un mando con δ > 0 (borde de salida arriba, o a la derecha en las derivas)
  for (const s of F) { const cv = unit(sub(mezcla(s.a[1], s.b[1], 0.5), mezcla(s.a[0], s.b[0], 0.5))), sv = sub(mezcla(s.b[0], s.b[1], 0.25), mezcla(s.a[0], s.a[1], 0.25)), n = unit(cruz(cv, sv)); s.sm = s.sup === 'vtail' || s.sup === 'winglet' ? -Math.sign(n[1]) : -Math.sign(n[2]); }
  const { G, X, m } = red(F, ids), K = new Float64Array(N * N), Ki = new Float64Array(N * N), W = new Array(N * N), S = new Array(N * N), D = new Array(N * N), col = N, nx = ids.length;
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) K[i * N + j] = G[i * m + j];
  // ángulo «como si» de la curvatura y de cada mando: con él, Γ/V = K·x da la misma circulación que la red
  const Z = new Float64Array(N * (N + 1 + nx)), mz = N + 1 + nx; for (let i = 0; i < N; i++) { Z[i * mz + i] = 1; for (let q = 0; q <= nx; q++) Z[i * mz + N + q] = G[i * m + N + q]; }
  resuelve(K.slice(), Z, N, mz);
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) Ki[i * N + j] = Z[i * mz + j];
  for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) W[i * N + j] = Ki[i * N + j] - (i === j ? 2 / (F[i].c * F[i].kc) : 0);
  // S: lo que suelta una franja lo notan un poco sus vecinas (la misma cuenta que red() de fuerza_calc.js, REPARTE = 0,5 cuerdas)
  { const A = new Float64Array(N * N), R = new Float64Array(N * N); for (let i = 0; i < N; i++) A[i * N + i] = R[i * N + i] = 1;
    for (let i = 0; i + 1 < N; i++) { const p = F[i], q = F[i + 1]; if (p.sup !== q.sup || p.lado !== q.lado) continue; const l = 0.5 * (p.c + q.c) / 2, f = l * l / ((p.w + q.w) / 2); A[i * N + i] += f / p.w; A[i * N + i + 1] -= f / p.w; A[(i + 1) * N + i + 1] += f / q.w; A[(i + 1) * N + i] -= f / q.w; }
    resuelve(A, R, N, N); for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) { const v = R[i * N + j] / F[i].kc - (i === j ? 1 / F[i].kc : 0); S[i * N + j] = Math.abs(v) < 1e-9 ? 0 : v; } }
  // D: plano de Trefftz (la estela, lejos). Fuerza contra el avance de la franja i = ρ·Γi·ancho·ΣD·Γ
  for (let i = 0; i < N; i++) { const s = F[i], y = (s.A[1] + s.B[1]) / 2, z = (s.A[2] + s.B[2]) / 2, L = Math.hypot(s.n[1], s.n[2]) || 1, ny = s.n[1] / L, nz = s.n[2] / L;
    for (let j = 0; j < N; j++) { const q = F[j], e2 = q.sup === s.sup ? 0 : (0.5 * Math.max(q.w, s.w)) ** 2; let vy = 0, vz = 0; for (const [Q, g] of [[q.A, -1], [q.B, 1]]) { const ry = y - Q[1], rz = z - Q[2], r2 = ry * ry + rz * rz + e2; if (r2 > 1e-14) { vy -= g * rz / r2; vz += g * ry / r2; } } D[i * N + j] = -(vy * ny + vz * nz) / (4 * PI); } }
  // cada franja: la fuerza, donde la pone la red (≈ 1/4 de la cuerda; en flechas grandes se corre), y el resto como momento
  const O = org.map((v) => v / 1000), eje = (p) => [O[0] - p[0], p[1] - O[1], O[2] - p[2]].map(r6), dir = (v) => [-v[0], v[1], -v[2]].map(r6);
  const paneles = F.map((s, i) => {
    let g = 0, x = 0; const alza = (q) => Math.abs(q.n[2]) > 0.5; for (let j = 0; j < N; j++) if (alza(F[j]) === alza(s)) { g += G[i * m + j]; x += X[i * m + j]; }
    const xa = Math.abs(g) > 1e-6 ? clamp(x / g, 0.1, 0.5) : 0.25, mom = (q) => 2 * (xa * G[i * m + q] - X[i * m + q]) / s.c;      // cm alrededor de xa, + levanta el borde de ataque
    const pt = (u) => [0, 1, 2].map((k) => s.c0[k] + s.cv[k] * s.c * u), Re = V * s.c / NU;
    return { id: s.id, sup: s.sup, lado: s.lado, t: r6(s.t), p: eje(pt(xa)), q: eje(pt(0.75)), n: dir(s.n), c: dir(s.cv), xa: r6(xa), cuerda: r6(s.c), ancho: r6(s.w), area: r6(s.c * s.w), a0: r6(-Z[i * mz + N]), cm0: r6(mom(col)), cla2d: r6(s.kc), cosL: r6(s.cosL),
      clmaxP: r6(Math.max(0.3, clMax(s.th, s.sg * s.camb, Re)) * s.cosL), clmaxN: r6(Math.max(0.3, clMax(s.th, s.sg * s.camb, Re, true)) * s.cosL), th: r6(s.th), camb: r6(s.sg * s.camb), flecha: r6(Math.atan2(Math.abs(s.b[0][0] - s.a[0][0]), Math.hypot(s.b[0][1] - s.a[0][1], s.b[0][2] - s.a[0][2]))),
      mandos: s.ctl.map(({ c, h }) => { if (!c.te) return { fn: c.mid, tau: 0, k: 0, cmd: 0, dcl: -0.45, dcd: 0.09 /* spoiler abierto: estimación */ }; const q = N + 1 + ids.indexOf(c.mid), e = Z[i * mz + q]; return { fn: c.mid, tau: r6(Math.abs(e)), k: RENDIMIENTO * (Math.sign(e) || 1), cmd: r6(RENDIMIENTO * mom(q)), h: r6(h) }; }), chorro: [] };
  });
  return { paneles, W: W.map(r6), K: Array.from(K, r6), S, D: D.map(r6) };
}

// ================================================================== motores
function motores(d, getAf, G, eje, paneles) {
  if (!G) return []; const out = [], mete = (x, y, z, lado, edf, atras) => out.push({ X: [x, y, z], p: eje([x, y, z]), dir: [1, 0, 0], G, n: 0, D: 0, giro: 1, inercia: 0, edf, atras: !!atras, lado });
  if (isFW(d)) { const m = motorInfo(d); if (m) mete(m.Xp, 0, +d.wing.z + zAt(getAf(d.wing.airfoil), +d.motor.x_frac || 0.75, 'mid') * +d.wing.root_chord, 0, false, true); if (out.length) out[0].hueco = r6(m.notchY / 1000); } else {
    const { F, engines: e } = bodyOf(d), m = noseMotor(d), t = edfData(d); if (m) for (const y of F.ty ? [F.ty, -F.ty] : [0]) mete(m.prop, y, m.z, Math.sign(y), false, m.back);
    for (const n of nacelles(d, getAf)) if (n.kind === 'edf') mete(n.Xf + 0.3 * n.N, n.y, n.z, n.sg, true, false); else mete(n.push ? n.Xf + n.N + e.motor_len + 5 : n.Xf - e.motor_len - 5, n.y, n.z, n.sg, false, n.push);
    if (t) mete(t.x + 4, 0, t.z, 0, true, false);
  }
  const g = G.g; for (const m of out) {
    m.n = out.length; m.D = (G.edf ? G.edf : G.D * 25.4) / 1000; m.giro = m.lado < 0 ? -1 : 1;      // los de la izquierda giran al revés: los pares se anulan (dos hélices que giran al contrario: en RC basta con cambiar dos cables)
    m.inercia = (G.edf ? 0.25 * g.motor / 1000 * (m.D / 2) ** 2 * 0.5 : g.prop / 1000 * m.D ** 2 / 12 + 0.5 * g.motor / 1000 * (0.45 * 0.013 * Math.cbrt(g.motor / 30) * 2) ** 2);      // hélice como varilla, y la campana del motor (la mitad de su peso)
    m.nombre = `motor${out.length > 1 ? out.indexOf(m) + 1 : ''}`; delete m.lado;
  }
  // a quién le sopla cada hélice: lo que tiene detrás y dentro del chorro, que se estrecha hasta 0,707 veces el disco (teoría del disco, McCormick)
  if (!G.edf) paneles.forEach((p) => out.forEach((m, i) => {
    if (p.p[0] > m.p[0] - 0.02 * m.D) return; const R = 0.5 * m.D * (m.p[0] - p.p[0] < 0.3 * m.D ? 0.85 : 0.75), s = unit(cruz(p.n, p.c)), v = sub(p.p, m.p); v[0] = 0; const u = v[1] * s[1] + v[2] * s[2], h2 = v[1] * v[1] + v[2] * v[2] - u * u; if (h2 >= R * R) return;
    const q = Math.sqrt(R * R - Math.max(0, h2)), f = (Math.min(q, u + p.ancho / 2) - Math.max(-q, u - p.ancho / 2)) / p.ancho; if (f > 0.02) p.chorro.push([i, r6(Math.min(1, f))]);
  }));
  return out;
}

// ================================================================== masas e inercia
/* [{g, X, Y, Z, e: [largo, ancho, alto] mm, que}] a partir de la cuenta del equilibrio ([g, x, qué]). El centro a lo largo es el del equilibrio; a lo ancho y a lo alto, el de la pieza */
function masas(d, B, F, getAf, radio, nombres, mot) {
  const fw = isFW(d), foam = (d.build || {}).method === 'foamboard', out = [], N = fw ? null : bodyOf(d), cuerpo = N && isOn(d, 'fuselage') ? N.F : null, ty = fw ? 0 : twinY(d), LC = cuerpo ? cuerpo.Ln : 0;
  const pod = fw && d.pod && d.pod.on ? d.pod : null, zpod = pod ? podZb(d, getAf) + +pod.height / 2 : 0;
  const zc = (x) => (cuerpo ? (cuerpo.top(clamp(x, 1, LC - 1)) + cuerpo.bot(clamp(x, 1, LC - 1))) / 2 : pod ? zpod : +d.wing.z || 0), pon = (g, X, Y, Z, e, que) => { if (g > 0) out.push({ g, X, Y, Z, e, que }); };
  const centro = (g, x, e, que, ancho = 0) => { if (ty) { pon(g / 2, x, ty, zc(x), e, que); pon(g / 2, x, -ty, zc(x), e, que); } else pon(g, x, 0, zc(x), [e[0], Math.max(e[1], ancho), e[2]], que); };
  // peso repartido por una superficie: según la cuerda (piel) o por igual (tubos), corrido entero para que su centro caiga en x
  const reparte = (g, x, Q, que, modo = 'piel') => {
    const P = Q.map((s) => { const c = s.c * 1000, u = modo === 'tubo' ? 0.3 : modo === 'bisagra' ? 0.75 : 0.42; return { g: modo === 'piel' ? s.c * s.real : s.real, p: [0, 1, 2].map((k) => 1000 * (s.c0[k] + s.cv[k] * s.c * u)), e: [modo === 'piel' ? c : 6, Math.abs(s.b[0][1] - s.a[0][1]) * 1000, Math.abs(s.b[0][2] - s.a[0][2]) * 1000] }; });
    const t = sum(P, (q) => q.g); if (!(t > 0)) return centro(g, x, [60, 20, 20], que); const dx = x - sum(P, (q) => q.g * q.p[0]) / t; for (const q of P) pon(g * q.g / t, q.p[0] + dx, q.p[1], q.p[2], q.e, que);
  };
  const de = (k) => F.filter((s) => s.sup === k), alas = [...new Set(F.map((s) => s.sup))].filter((k) => k !== 'winglet'), cerca = (x, u) => alas.map((k) => { const Q = de(k), a = sum(Q, (s) => s.real); return [Math.abs(sum(Q, (s) => s.real * 1000 * (s.c0[0] + u * s.c)) / a - x), k]; }).sort((a, b) => a[0] - b[0])[0][1];
  const casco = (g, x, que) => {
    if (!cuerpo) return centro(g, x, pod ? [+pod.length, +pod.width, +pod.height] : [60, 30, 30], que); const n = 16, S = Array.from({ length: n }, (_, i) => { const X = LC * (i + 0.5) / n, [a, , t, b] = cuerpo.prof(X); return { X, a, h: (t + b) / 2, w: cuerpo.kind === 'profile' ? a * (t + b) : a + (t + b) / 2 }; });
    const t = sum(S, (s) => s.w), m = sum(S, (s) => s.w * s.X) / t, v = sum(S, (s) => s.w * (s.X - m) ** 2) / t, l = (x - m) / v; let w = S.map((s) => s.w * Math.max(0.05, 1 + l * (s.X - m))); const tw = sum(w); w = w.map((q) => q / tw); const dx = x - S.reduce((a, s, i) => a + w[i] * s.X, 0);
    // piel fina: el radio de giro de un tubo es 1,2 veces el de un bloque macizo del mismo tamaño
    S.forEach((s, i) => { for (const y of ty ? [ty, -ty] : [0]) pon(g * w[i] / (ty ? 2 : 1), s.X + dx, y, zc(s.X), [LC / n, 2 * s.a * 1.2, 2 * s.h * 1.2], que); });
  };
  const tren = fw ? null : gearLayout(d, getAf), ruedas = (g, x, que, alt) => { const w = tren && tren.wheels.length ? tren.wheels.reduce((a, q) => (Math.abs(q.x - x) < Math.abs(a.x - x) ? q : a)) : null; if (!w) return centro(g, x, [20, 20, 20], que); const z = alt ? (w.z + zc(w.x)) / 2 : w.z, e = alt ? [10, w.id === 'wheel_R' ? w.y : 10, Math.abs(zc(w.x) - w.z)] : [w.D, w.w, w.D]; if (w.id === 'wheel_R') { pon(g / 2, x, w.y * (alt ? 0.6 : 1), z, e, que); pon(g / 2, x, -w.y * (alt ? 0.6 : 1), z, e, que); } else if (ty) { pon(g / 2, x, ty, z, e, que); pon(g / 2, x, -ty, z, e, que); } else pon(g, x, 0, z, e, que); };
  const nac = fw ? [] : nacelles(d, getAf), fl = fw ? null : floatLayout(d, getAf), sp = fw ? null : sponsons(d), bo = fw ? [] : boomLayout(d, getAf);
  const lados = (g, x, y, z, e, que) => { if (Math.abs(y) < 1) pon(g, x, 0, z, e, que); else { pon(g / 2, x, y, z, e, que); pon(g / 2, x, -y, z, e, que); } };
  let im = 0; const sv = [];
  let L = B.parts.map((p, i) => [p[0], p[1], nombres && nombres[i] ? nombres[i] : p[2]]);
  if (B.wood) {
    // balsaui.js junta la madera con un solo nombre, pero en el orden de balsa_mass.py: ala, cuerpo, cola, lámina, pegamento, herrajes y, si lleva, plomo. Se comprueba con el pegamento, que va en el centro de la madera
    if (!nombres) for (const cola of [['Cola'], []]) { const M = L.map((p, i) => [p, i]).filter(([p]) => p[2] === 'madera'), S = ['Ala', 'Cuerpo', ...cola, 'Lámina', 'Pegamento', 'Herrajes', 'Plomo'], w = M.slice(0, S.length - 4).map((q) => q[0]), pg = M[S.length - 3]; if (nombres || !pg || M.length > S.length || !(Math.abs(sum(w, (p) => p[0] * p[1]) / sum(w, (p) => p[0]) - pg[0][1]) < 4)) continue; M.forEach(([p, i], j) => { L[i] = [p[0], p[1], S[j]]; }); nombres = S; }
    if (nombres) { L = L.filter((p) => p[2] !== 'Plomo'); const l = B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0; if (l) L.push([l, B.leadX ?? (B.ballast > 0.5 ? 15 : (LC || 1000) - 15), 'Plomo']); }
  }
  // con otro motor (pesa() de fuerza_motor.js) el total y el centro ya son los nuevos y la lista aún la vieja: lo que falta se reparte entre motor y variador de modo que cuadren los dos
  { const l = B.wood ? 0 : B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0, b = ((B.E || {}).batt || { g: 0 }).g * ((B.E || {}).nb || 1), M = B.M + l, d0 = M - sum(L, (p) => p[0]) - b - l, cg = B.ballast > 0.5 || B.aft > 0.5 ? B.cg : B.cgGot;
    const de = (k) => { const Q = L.filter((p) => p[2] === k), a = sum(Q, (p) => p[0]); return a > 0 ? { Q, a, x: sum(Q, (p) => p[0] * p[1]) / a } : null; }, m = de('motor'), v = de('variador') || de('receptor');
    if (Math.abs(d0) > 1 && m) { let e = 0; const q = M * cg - sum(L, (p) => p[0] * p[1]) - b * B.xBest - l * B.leadX; if (v && Math.abs(v.x - m.x) > 20 && Number.isFinite(q)) e = clamp((q - d0 * m.x) / (v.x - m.x), -0.9 * v.a, Math.max(v.a, 60)); const mm = Math.max(0.1 * m.a, m.a + d0 - e); for (const p of m.Q) p[0] *= mm / m.a; if (v) for (const p of v.Q) p[0] *= (v.a + e) / v.a; } }
  if (B.wood && !nombres) {                                              // balsa sin nombres: la madera se reparte entre alas, colas y cuerpo como en los planos (7 g/dm² las alas y 5 las colas); el resto, el cuerpo
    const M = L.filter((p) => p[2] === 'madera'), g = sum(M, (p) => p[0]), x = sum(M, (p) => p[0] * p[1]) / g, A = alas.map((k) => [k, sum(de(k), (s) => s.c * s.real) * 100 * (k.startsWith('wing') ? 9.5 : 6)]), t = Math.min(0.75 * g, sum(A, (q) => q[1])), k0 = t / sum(A, (q) => q[1]);
    const antes = out.length; for (const [k, m] of A) { const Q = de(k), a = sum(Q, (s) => s.c * s.real); reparte(m * k0, sum(Q, (s) => s.c * s.real * 1000 * (s.c0[0] + 0.42 * s.c)) / a, Q, 'ala'); }
    const gx = sum(out.slice(antes), (q) => q.g * q.X); casco(g - t, clamp((g * x - gx) / (g - t), 0.2 * LC, 0.8 * LC), 'cuerpo');
  }
  for (const [g, x, k] of L) {
    if (!(g > 0)) continue; const K = String(k);
    if (B.wood && !nombres && K === 'madera') continue;
    if (/^(wing|wing2|wing3|htail|vtail|delta)$/.test(K)) reparte(g, x, de(K === 'delta' ? 'wing' : K), K);
    else if (/^(aileron|flap|flaperon|elevon|spoiler)$/.test(K)) reparte(g, x, de(cerca(x, 0.8)), K, 'bisagra');
    else if (K === 'elevator' || K === 'rudder') reparte(g, x, de(K === 'rudder' ? 'vtail' : 'htail').length ? de(K === 'rudder' ? 'vtail' : 'htail') : de(cerca(x, 0.8)), K, 'bisagra');
    else if (K === 'spar' || K === 'rib' || K === 'key' || K === 'rods' || K === 'tubos' || K === 'pin') { const q = K === 'pin' ? 'bisagra' : 'tubo'; reparte(g, x, de(cerca(x, q === 'tubo' ? 0.3 : 0.75)), K, q); }
    else if (K === 'Ala') reparte(g, x, F.filter((s) => s.sup.startsWith('wing')), K); else if (/^(Lámina|Pegamento|Herrajes)$/.test(K)) { const Q = K === 'Lámina' ? F : F.filter((s) => s.sup.startsWith('wing')); reparte(g * 0.6, x, Q, K); casco(g * 0.4, x, K); }
    else if (K === 'Cola') reparte(g, x, F.filter((s) => /tail|winglet/.test(s.sup)), K); else if (K === 'Cuerpo') casco(g, x, K);
    else if (K === 'winglet') reparte(g, x, de('winglet'), K);
    else if (K === 'pieza' && fw) {                                      // ala volante: todas las piezas juntas. Se separan por la piel de cada una
      const A = sum(de('wing'), (s) => s.c * s.real), w = sum(de('winglet'), (s) => s.c * s.real), p = pod ? (+pod.width + 1.6 * +pod.height) * +pod.length * 0.4e-6 * (+pod.wall || 1.2) : 0, t = A + w + p, xw = sum(de('winglet'), (s) => s.c * s.real * 1000 * (s.c0[0] + 0.42 * s.c)) / (w || 1), xp = pod ? +pod.x + +pod.length / 2 : 0;
      if (w) reparte(g * w / t, xw, de('winglet'), K); if (p) pon(g * p / t, xp, 0, zpod, [+pod.length, +pod.width, +pod.height], K); reparte(g * A / t, (g * x - g * w / t * xw - g * p / t * xp) / (g * A / t), de('wing'), K);
    } else if (K === 'motor') { const T = L.filter((p) => p[2] === 'motor').length < mot.length ? mot : mot.length ? [mot[im++ % mot.length]] : []; for (const e of T) pon(g / T.length, x, e.X[1], e.X[2], [30, 28, 28], K); if (!T.length) centro(g, x, [30, 28, 28], K); }
    else if (K === 'servos') sv.push([g, x]);
    else if (K === 'cables') centro(g, x, [0.5 * LC || 60, 30, 15], K, 0.15 * +d.wing.span); else if (K === 'receptor' || K === 'variador') centro(g, x, [45, 25, 12], K);
    else if (/wheel/.test(K)) ruedas(g, x, K, false); else if (K === 'gear' || K === 'wire') ruedas(g, x, K, true);
    else if (K === 'nacelle' && nac.length) { const n = nac.reduce((a, q) => (Math.abs(q.Xf + q.N / 2 - x) < Math.abs(a.Xf + a.N / 2 - x) - 1e-6 ? q : a)), q = nac.filter((z) => Math.abs(z.Xf - n.Xf) < 1); const u = nac.length === B.parts.filter((p) => p[2] === 'nacelle').length ? [nac[sv.nac = (sv.nac ?? -1) + 1]] : q; for (const z of u) pon(g / u.length, x, z.y, z.z, [z.N, z.D, z.D], K); }
    else if (K === 'float' && fl) lados(g, x, fl.y, fl.z, [0.8 * fl.L, fl.W, fl.H], K); else if (K === 'float' && sp) lados(g, x, (sp.y0 + sp.y1) / 2, sp.z0, [sp.c0, sp.y1 - sp.y0, 8], K);
    else if ((K === 'boom' || K === 'tube' || K === 'boom_mount') && bo.length) { const b = bo[0], l = K === 'tube' ? b.x1 - b.x0 : 40; lados(g, x, b.twin ? b.y : 0, b.z, [l, b.d, b.d], K); }
    else if (K === 'strut') { const zz = F.filter((s) => s.sup.startsWith('wing')).map((s) => s.c0[2] * 1000), y = 0.3 * +d.wing.span; lados(g, x, y, (Math.min(...zz) + Math.max(...zz)) / 2, [30, 20, Math.max(20, Math.max(...zz) - Math.min(...zz))], K); }
    else if (K === 'duct') { const t = edfData(d); centro(g, x, t ? [LC - t.Xi, 1.2 * t.D, 1.2 * t.D] : [120, 60, 60], K); } else if ((K === 'canopy' || K === 'hatch' || K === 'cowl') && cuerpo) { const c = K === 'hatch' ? N.fuselage.hatch : N.fuselage[K], l = +(c || {}).len || 60, X = clamp(x, 1, LC - 1), z = K === 'cowl' ? zc(X) : cuerpo.top(X), e = [l, 2 * cuerpo.prof(X)[0], K === 'cowl' ? cuerpo.top(X) - cuerpo.bot(X) : 15]; for (const y of ty ? [ty, -ty] : [0]) pon(g / (ty ? 2 : 1), x, y, z, e, K); } else if (K === 'fuselage' || K === 'former') casco(g, x, K);
    else centro(g, x, [40, 30, 30], K);
  }
  // servos: donde están puestos; si no se sabe, donde los pone el taller. El peso y su centro a lo largo son los del equilibrio
  if (sv.length) {
    let P = radio && radio.masses && radio.masses.length ? radio.masses.map((m) => ({ g: m.g, p: [m.x, m.y, m.z] })) : null;
    if (!P) try { P = servosDe(d, { getAf, foam, servo_g: 9 }).map((s) => ({ g: s.g, p: [s.x, s.y, s.z] })); } catch { P = null; }
    const g = sum(sv, (q) => q[0]), x = sum(sv, (q) => q[0] * q[1]) / g; if (P && P.length && P.every((q) => q.p.every(Number.isFinite))) { const t = sum(P, (q) => q.g), dx = x - sum(P, (q) => q.g * q.p[0]) / t; for (const q of P) pon(g * q.g / t, q.p[0] + dx, q.p[1], q.p[2], [23, 12, 22], 'servos'); } else centro(g, x, [23, 12, 22], 'servos');
  }
  const E = B.E || {}, b = E.batt; if (b && b.g > 0) { const nb = E.nb || 1; for (let i = 0; i < nb; i++) pon(b.g, B.xBest, nb > 1 ? (i ? -ty : ty) : 0, zc(B.xBest), [b.len || 70, b.w || 35, b.h || 20], 'bateria'); }
  if (!B.wood) { const l = B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0; if (l) centro(l, B.leadX, [15, 15, 15], 'plomo'); }
  return out;
}
/* Masa, centro (mm, diseño) e inercia (kg·m², ejes del avión) de una lista de cajas: Steiner más la de cada caja */
export function inercia(L) {
  const g = sum(L, (q) => q.g), c = ['X', 'Y', 'Z'].map((k) => sum(L, (q) => q.g * q[k]) / g); c[1] = 0; let xx = 0, yy = 0, zz = 0, xz = 0;
  for (const q of L) { const m = q.g / 1000, x = (c[0] - q.X) / 1000, y = q.Y / 1000, z = (c[2] - q.Z) / 1000, [a, b, h] = q.e.map((v) => v / 1000); xx += m * (y * y + z * z + (b * b + h * h) / 12); yy += m * (x * x + z * z + (a * a + h * h) / 12); zz += m * (x * x + y * y + (a * a + b * b) / 12); xz += m * x * z; }
  return { masa: g / 1000, cg: c, I: [xx, yy, zz, xz] };
}

// ================================================================== cuerpo
// factor de Munk (k2 − k1) según la esbeltez largo/diámetro (NACA Report 184, elipsoide de revolución)
const MUNK = [[1, 0], [2, 0.49], [3, 0.68], [4, 0.78], [5, 0.84], [6, 0.875], [8, 0.92], [10, 0.945], [15, 0.97], [30, 1]];
const munk = (f) => { for (let i = 1; i < MUNK.length; i++) if (f <= MUNK[i][0]) return MUNK[i - 1][1] + (MUNK[i][1] - MUNK[i - 1][1]) * (Math.max(f, 1) - MUNK[i - 1][0]) / (MUNK[i][0] - MUNK[i - 1][0]); return 1; };
function cuerpo(d, getAf, eje) {
  const fw = isFW(d), pod = fw && d.pod && d.pod.on ? d.pod : null, N = fw ? null : bodyOf(d), Fu = N && isOn(d, 'fuselage') ? N.F : null, ty = fw ? 0 : twinY(d), tramos = [], extra = [], n = 8, cu = { extra, CDAotros: 0, munkM: 0, munkN: 0, tramos, p: [0, 0, 0], largo: 0, ancho: 0, alto: 0 };
  const f = fw ? pod : isOn(d, 'fuselage') ? d.fuselage : null; if (!f) return cu;
  // factor de forma de un cuerpo, 1 + 60/f³ + f/400: Raymer, «Aircraft Design», §12.5
  { const L = +f.length / 1000, D = (+f.width + +f.height) / 2000, r = L / D; extra.push({ S: r6((ty ? 2 : 1) * 0.75 * PI * D * L), L, k: r6(1 + 60 / r ** 3 + r / 400) }); Object.assign(cu, { largo: L, ancho: +f.width / 1000, alto: +f.height / 1000 }); }      // la misma piel que cuenta fuerza_geo.js
  const x0 = pod ? +pod.x : 0, Ln = pod ? +pod.length : Fu.Ln, zb = pod ? podZb(d, getAf) : 0, sec = (X) => { if (pod) { const u = (X - x0) / Ln, k = u < 0.25 ? 0.3 + 0.7 * Math.sin(PI / 2 * u / 0.25) : u <= 0.75 ? 1 : 1 - 0.5 * (u - 0.75) / 0.25; return [+pod.width / 2 * k, zb + +pod.height * k / 2, +pod.height * k]; } const [a, zm, t, b] = Fu.prof(X); return [a, zm + (t - b) / 2, t + b]; };
  let vM = 0, vN = 0, zz = 0; const dx = Ln / n;
  for (let i = 0; i < n; i++) { const X = x0 + dx * (i + 0.5), [a, z, h] = sec(X); vM += PI / 4 * (2 * a) ** 2 * dx * 1e-9; vN += PI / 4 * h * h * dx * 1e-9; zz += z / n; for (const y of ty ? [ty, -ty] : [0]) tramos.push({ p: eje([X, y, z]), Sy: r6(h * dx * 1e-6), Sz: r6(2 * a * dx * 1e-6), vM: 0 }); }
  const k = munk(Ln / Math.sqrt(+f.width * +f.height)), dos = ty ? 2 : 1; cu.munkM = r6(k * vM * dos); cu.munkN = r6(0.65 * vN * dos);      // de lado, lo medido en aviones de verdad da menos que Munk: 1,3·volumen·alto/ancho (Raymer, «Aircraft Design», §16.4)
  cu.p = eje([x0 + Ln / 2, 0, zz]); for (const t of tramos) delete t.vM;
  /* Lo que fuerza_calc no cuenta (m² = coeficiente × lo que se ve de frente). Son coeficientes de libro llevados a estas medidas, con un margen de ±30 %; los de Raymer y Hoerner, citados de memoria:
     rueda 0,32 = 0,25 por la interferencia con la pata y el fuselaje (×1,2 y ×1,07), carenada 0,195 = 0,13 con más interferencia: Raymer, «Aircraft Design», §12.5, tabla de trenes de aterrizaje
     alambre 1,1: un cilindro de través con Reynolds de 1.000 a 100.000 (Hoerner, «Fluid-Dynamic Drag», cap. 3) · montante 0,35: sección redondeada en laminar, 2·Cf·(1 + c/t) + 1,1·t/c con t/c ≈ 1/4 (Hoerner, cap. 6)
     flotador 0,22: unos 0,15 de roce (4·0,75·largo/ancho·Cf, con la forma de Raymer) y el resto del escalón, estimado · góndola 0,15: roce de un cuerpo corto y la refrigeración, estimado
     tubo de cola 0,02 = π·Cf, y aleta de casco 0,02 = 2·Cf con su grosor, con Cf = 0,074/Re^0,2 (placa turbulenta) y Re ≈ 300.000 */
  if (!fw) {
    let q = 0; const G = gearLayout(d, getAf), S = strutLayout(d, getAf), st = N.struts; const l2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    if (G) { for (const w of G.wheels) { const m = w.id === 'wheel_R' || ty ? 2 : 1; let l = 0; for (let i = 1; i < w.leg.length; i++) l += l2(w.leg[i], w.leg[i - 1]); q += m * ((G.spats && m === 2 ? 0.195 : 0.32) * w.D * w.w + 1.1 * l * G.wire); } }
    const fl = floatLayout(d, getAf); if (fl) q += 2 * 0.22 * fl.W * fl.H; const sp = sponsons(d); if (sp) q += 2 * 0.02 * (sp.y1 - sp.y0) * 0.75 * sp.c0;
    for (const m of [...S.wing, ...S.cabanes]) { const h = Math.abs(m.H[0][1] - m.Lo[0][1]); q += 2 * 0.35 * (m.kind === 'I' ? h : 2.6 * h) * st.t; } if (S.brace) q += 2 * 0.35 * l2(S.brace.p, S.brace.q) * st.t;
    for (const g of nacelles(d, getAf)) q += 0.15 * PI / 4 * g.D ** 2; for (const b of boomLayout(d, getAf)) q += (b.twin ? 2 : 1) * 0.02 * (b.x1 - b.x0) * b.d;
    cu.CDAotros = r6(q * 1e-6);
  }
  return cu;
}

// ================================================================== tren y puntos que tocan el suelo
const RIGIDEZ = 520, AMORT = 0.35;                                       // N/m por kg en cada rueda (se hunden unos 6 mm con el avión parado) y parte del amortiguamiento crítico
function suelo(d, getAf, F, mot, eje, kg) {
  const fw = isFW(d), tren = [], puntas = [], k = RIGIDEZ * kg, c = 2 * AMORT * Math.sqrt(k * kg / 3), P = (id, X, tipo) => puntas.push({ id, p: eje(X), tipo }), ty = fw ? 0 : twinY(d);
  const pat = (id, X, mu) => tren.push({ id, p: eje(X), radio: 0, k, c, freno: 0, gira: 0, patin: true, mu });
  if (!fw && isOn(d, 'fuselage')) {
    const { F: Fu } = bodyOf(d), G = gearLayout(d, getAf), L = Fu.Ln;
    if (G) {
      for (const w of G.wheels) for (const y of w.id === 'wheel_R' ? [w.y, -w.y] : ty ? [ty, -ty] : [0]) tren.push({ id: `${w.id === 'wheel_R' || ty ? 'rueda' : 'morro'}${y > 0 ? '_R' : y < 0 ? '_L' : ''}`, p: eje([w.x, y, w.z]), radio: w.D / 2000, k, c, freno: 0.05, gira: w.id !== 'wheel_R' && !ty && w.x < G.Xm ? 20 : 0, rueda: true, mu: 0.8 });
      if (G.skidX != null) for (const y of ty ? [ty, -ty] : [0]) pat(`patin${y > 0 ? '_R' : y < 0 ? '_L' : ''}`, [G.skidX, y, Fu.bot(G.skidX) - 12], 0.35);
      if (G.kind === 'skid') { pat('quilla1', [G.x0, 0, G.zg], 0.3); pat('quilla2', [G.x1, 0, G.zg], 0.3); }
      if (G.float && !G.float.tip) { const f = G.float; for (const y of [f.y, -f.y]) for (const [i, u] of [0.12, 0.56, 0.95].entries()) pat(`flotador${i + 1}${y > 0 ? '_R' : '_L'}`, [f.X0 + u * f.L, y, u > 0.9 ? f.zd - 0.55 * f.H : f.zd - f.H], 0.12); }
      if (G.kind === 'hull') { for (const [i, u] of [0.12, 0.32, 0.5].entries()) pat(`casco${i + 1}`, [u * L, 0, Fu.bot(u * L)], 0.12); if (G.float && G.float.tip && floatLayout(d, getAf)) for (const y of [G.float.y, -G.float.y]) pat(`flotador${y > 0 ? '_R' : '_L'}`, [G.float.X0 + 0.45 * G.float.L, y, G.float.z - 0.5 * G.float.H], 0.12); const s = sponsons(d); if (s) for (const y of [s.y1, -s.y1]) pat(`aleta${y > 0 ? '_R' : '_L'}`, [s.x0 + 0.5 * s.c0, y, s.z0 - s.th / 2], 0.12); }
    }
    for (const y of ty ? [ty, -ty] : [0]) { P('morro', [0, y, Fu.zc(0)], 'morro'); for (const u of [0.12, 0.35, 0.6, 0.82]) P(`panza${u}`, [u * L, y, Fu.bot(u * L)], 'panza'); for (const u of [0.3, 0.6]) P(`lomo${u}`, [u * L, y, Fu.top(u * L)], 'panza'); P('cola', [L, y, Fu.bot(L)], 'cola'); }
    for (const b of boomLayout(d, getAf)) for (const y of b.twin ? [b.y, -b.y] : [0]) P('tubo', [b.x1, y, b.z - b.d / 2], 'cola');
    for (const n of nacelles(d, getAf)) P('gondola', [n.Xf + 0.3 * n.N, n.y, n.z - n.D / 2], 'panza');
  } else if (fw) {
    const p = d.pod && d.pod.on ? d.pod : null, w = d.wing, res = getAf(w.airfoil), zl = zAt(res, 0.3, 'lo') * +w.root_chord + +w.z;
    if (p) { const z = podZb(d, getAf); P('morro', [+p.x, 0, z + 0.2 * +p.height], 'morro'); for (const u of [0.2, 0.5, 0.85]) P(`panza${u}`, [+p.x + u * +p.length, 0, z], 'panza'); } else for (const u of [0.05, 0.35, 0.8]) P(`panza${u}`, [+w.x + u * +w.root_chord, 0, zl], u < 0.1 ? 'morro' : 'panza');
  }
  for (const s of F) if (s.punta && !s.junta) { const o = s.fuera === 'b' ? s.b : s.a, nm = /tail|winglet/.test(s.sup) ? (s.sup === 'htail' ? 'cola' : 'deriva') : 'ala'; for (const [j, q] of o.entries()) P(`${s.sup}${s.lado > 0 ? '_R' : s.lado < 0 ? '_L' : ''}${j ? 't' : 'd'}`, q.map((v) => v * 1000), nm); }
  if (fw) for (const s of F) if (s.junta) for (const [j, q] of (s.fuera === 'b' ? s.b : s.a).entries()) P(`wing${s.lado > 0 ? '_R' : '_L'}${j ? 't' : 'd'}`, q.map((v) => v * 1000), 'ala');
  mot.forEach((m, i) => { if (!m.edf) for (const [a, y, z] of [['b', 0, -1], ['d', 1, 0], ['i', -1, 0], ['a', 0, 1]]) P(`helice${i + 1}${a}`, [m.X[0], m.X[1] + y * m.D * 500, m.X[2] + z * m.D * 500], 'helice'); });
  // parado en la pista: el par de apoyos (delante y detrás del centro de gravedad) que lo sostiene con los demás por encima
  let parado = null; const Q = tren.map((t) => [t.p[0], t.p[2] + t.radio]); if (Q.length && !tren.some((t) => t.rueda)) Q.push(...puntas.filter((t) => t.tipo !== 'helice').map((t) => [t.p[0], t.p[2]]));      // sobre una quilla o un casco, se apoya también en el morro o en la cola
  if (Q.length) for (const a of Q) for (const b of Q) { if (!(a[0] > 0 && b[0] <= 0)) continue; const m = (a[1] - b[1]) / (a[0] - b[0]), h = a[1] - m * a[0]; if (Q.every((q) => q[1] <= h + m * q[0] + 1e-6)) { const co = Math.cos(Math.atan(m)); parado = { h: r6(h * co - G9 * kg / (k * tren.filter((t) => t.rueda).length || k)), cabeceo: r6(Math.atan(m)) }; } }
  return { tren, puntas, parado };
}

// ================================================================== todo junto
/* d: el diseño (P.design()). balance: P.balance() (si falta o aún no se sabe, se calcula como impreso y se avisa). radio: respuesta de /api/plane/radio/check o /auto (.check), o null.
   kit: el equipo k de fuerza_motor.js (equipo()/conEquipo()); si falta, el del avión. masas: sólo balsa, plans.summary.mass_items: con ellas cada peso va en su sitio */
export function modelo(d, o = {}) { const g = o.getAf; useAf(g); return hold(d, () => hace(d, o)); }
function hace(d, { getAf, balance = null, radio = null, kit = undefined, masas: items = null }) {
  if ((d.build || {}).method === 'foamboard') d = enEspuma(d);      // (ala volante: la caja de la batería, donde va en espuma)
  const avisos = [], balsa = (d.build || {}).method === 'balsa' || !!(balance && balance.wood), fw = isFW(d); if (radio && radio.check) radio = radio.check; if (radio && !(radio.controls || []).length) radio = null;
  let B = balance; const A = assistOf(d); let taller = null;
  if (!B || B.wait || !B.parts) {
    // P.balance() da el total y el centro de gravedad, sin el reparto por piezas: el reparto se saca aquí, pero mandan SU peso, SU plomo y SU batería (en foamboard y balsa la estructura pesa otra cosa)
    if (B && !B.wait && B.M > 0) taller = B; else if (balance) avisos.push({ id: 'peso_previsto' });
    const N = equilibrio(d, { getAf, T: A ? A.T : null, method: 'print3d', pieces: fw ? buildPreview(d, getAf).pieces : null });
    B = taller ? { ...N, ...Object.fromEntries(['M', 'ballast', 'aft', 'leadX', 'xBest', 'xb', 'cg', 'cgGot', 'cabe', 'wood', 'E'].filter((q) => taller[q] !== undefined).map((q) => [q, taller[q]])) } : N;
  }
  let k = kit; if (k === undefined) try { k = equipo(d, { B }); } catch { k = null; }
  const L = lista(d, getAf), M = mandos(d, L, balsa ? null : radio, avisos, balsa, getAf), F = franjas(d, L, getAf), st = stats(d);
  // primero las masas (dicen dónde está el centro de gravedad), y desde él todo lo demás
  for (const s of F) { const c0 = mezcla(s.a[0], s.b[0], 0.5), c1 = mezcla(s.a[1], s.b[1], 0.5), v = sub(c1, c0); Object.assign(s, { c0, cv: unit(v), c: Math.sqrt(dot(v, v)), real: Math.hypot(s.b[0][1] - s.a[0][1], s.b[0][2] - s.a[0][2]) }); }
  // lo que no cambia aunque cambien el equipo o los pesos: rapido() vuelve a empezar desde aquí
  const X = { d, getAf, L, M, F, F0: F.map((s) => ({ ...s })), st, A, fw, radio: balsa ? null : radio, nombres: items && items.length ? items.filter((q) => +q.g > 0 && q.name !== 'Batería').map((q) => nombreBalsa(q.name)) : null, avisos: [...avisos], aire: null };
  return arma(X, B, k, taller);
}
const DE_DONDE = new WeakMap(), NEUTRO = new Map(), quieta = (d) => { const { name: _n, assist: _a, mass: _m, radio: _r, balanceLab: _b, ...x } = d; return JSON.stringify(x); };
/* La vía rápida, para cambiar el equipo o mover pesos volando: el mismo avión con otra balance o otro kit → Mo2 (≈ 2 ms). Las franjas y lo que se quitan unas a otras (W, K, S, D) no dependen del
   centro de gravedad: sólo se corren. Sale lo mismo que con modelo(). null si Mo no lo hizo modelo() en esta página: entonces, modelo() entero */
export function rapido(Mo, { balance: B, kit = Mo.kit, getAf = null } = {}) {
  const X = DE_DONDE.get(Mo); if (!X || !B || B.wait || !B.parts) return null; const g = getAf || X.getAf; useAf(g); return hold(X.d, () => arma(X, B, kit, null));
}
/* Punto neutro (mm, diseño) con el que vuela: el del último modelo hecho con esa geometría; si no hay ninguno, se hace uno */
export function neutro(d, o = {}) {
  const c = quieta(d); if (!NEUTRO.has(c)) try { modelo(d, o); } catch { return stats(d).np_x; } return NEUTRO.get(c) ?? stats(d).np_x;
}
function arma(X, B, k, taller) {
  const { d, getAf, L, M, F, st, A, fw } = X, avisos = [...X.avisos], G = k ? grupo(k, true) : null;
  const cero = (X) => [-X[0] / 1000, X[1] / 1000, -X[2] / 1000].map(r6), mot0 = motores(d, getAf, G, cero, []), P = masas(d, B, X.F0, getAf, X.radio, X.nombres, mot0), { masa, cg, I } = inercia(taller ? alPeso(P, taller) : P);
  // manda el centro de gravedad que dice el taller (el que ve la persona); el de la lista sale igual salvo, a veces, con un motor cambiado en balsa
  const cr = B.ballast > 0.5 || B.aft > 0.5 ? B.cg : B.cgGot; if (Number.isFinite(cr) && Math.abs(cr - cg[0]) > 0.01) { if (Math.abs(cr - cg[0]) > 5) avisos.push({ id: 'cg', mm: r6(cg[0] - cr) }); cg[0] = cr; }
  const eje = (X) => [(cg[0] - X[0]) / 1000, (X[1] - cg[1]) / 1000, (cg[2] - X[2]) / 1000].map(r6);
  const S = 2 * sum(X.F0.filter((s) => s.sup.startsWith('wing') && s.lado > 0), (s) => s.c * Math.abs(s.b[0][1] - s.a[0][1])), vmin = Math.max(3, (+st.stall_kmh || 0) / 3.6 * Math.sqrt(masa * 1000 / (+d.mass.target_g || masa * 1000)) || Math.sqrt(2 * masa * G9 / (RHO * S * 1.1)));
  const Ai = X.aire ? corre(X.aire, cg, vmin) : aire(F, L, cg, vmin); if (!X.aire) X.aire = { cg: [...cg], Ai: { ...Ai, paneles: Ai.paneles.map((p) => ({ ...p, chorro: [] })) } };
  const mot = motores(d, getAf, G, eje, Ai.paneles), sue = suelo(d, getAf, F, mot, eje, masa), S1 = 2 * sum(F.filter((s) => s.sup === 'wing' && s.lado > 0), (s) => s.c * Math.abs(s.b[0][1] - s.a[0][1]));
  const delta = shapeOf(d.wing) === 'delta' || (+d.wing.span / 1000) ** 2 / S1 < 2.5;      // (= fuerza_geo.js)
  if (delta) avisos.push({ id: 'delta' }); const gk = fw ? '' : (bodyOf(d).gear || {}).kind || ''; if (gk === 'floats' || gk === 'hull') avisos.push({ id: 'agua' }); if (!sue.tren.length) avisos.push({ id: 'a_mano' }); if (B.cabe === false) avisos.push({ id: 'bateria_no_cabe' }); if (B.ballast > 0.5 || B.aft > 0.5) avisos.push({ id: 'plomo', g: Math.round(B.ballast > 0.5 ? B.ballast : -B.aft) }); if (G && !G.ok) avisos.push({ id: 'motor', why: G.why }); if (Object.values(M).some((m) => m.tipo === 'spoiler')) avisos.push({ id: 'spoiler' });
  const eqc = Ai.K, N = F.length, cu = cuerpo(d, getAf, eje), mac = (st.mac_ref ?? st.MAC) / 1000; let np, cla; { let Cla = 0, Mx = 0; for (let i = 0; i < N; i++) { const p = Ai.paneles[i]; if (Math.abs(p.n[2]) < 0.5) continue; let g = 0; for (let j = 0; j < N; j++) g += eqc[i * N + j] * -Ai.paneles[j].n[2]; const l = 2 * g * p.ancho * -p.n[2]; Cla += l; Mx += l * p.p[0]; } np = (Mx + 2 * cu.munkM) / Cla; cla = Cla / S; }      // punto neutro, con lo que lo adelanta el cuerpo
  // el aire que rodea el cuerpo de costado: un ala alta se endereza sola y una baja al revés. Clβ = −1,2·√A·z·(alto + ancho)/b² (Raymer, «Aircraft Design», §16.4); aquí, ya por q·β, en m³. Un ala separada del cuerpo (parasol) no lo nota
  cu.ladeo = 0; if (cu.tramos.length && !twinY(d)) for (const w of ['wing', 'wing2', 'wing3']) { const W = Ai.paneles.filter((p) => p.sup === w && p.lado > 0); if (!W.length) continue; const r = W.reduce((a, p) => (Math.abs(p.p[1]) < Math.abs(a.p[1]) ? p : a)), t = cu.tramos.reduce((a, q) => (Math.abs(q.p[0] - r.p[0]) < Math.abs(a.p[0] - r.p[0]) ? q : a)), n = cu.tramos.length, dx = cu.largo / n, h = t.Sy / dx, an = t.Sz / dx, z = t.p[2] - r.p[2]; if (Math.abs(z) < 0.75 * h) cu.ladeo -= 1.2 * Math.sqrt(2 * sum(W, (p) => p.area)) * Math.max(-h / 2, Math.min(h / 2, z)) * (h + an); } cu.ladeo = r6(cu.ladeo);
  const Mo = { v: 1, nombre: d.name || '', tipo: (A && A.T && A.T.id) || (d.assist || {}).type || '', masa: r6(masa), cg: cg.map(r6), I: I.map((v) => Math.round(v * 1e8) / 1e8), ref: { S: r6(S), b: +d.wing.span / 1000, mac, vmin: r6(vmin), np: r6(cg[0] - 1000 * np), margen: r6(-np / mac), cla: r6(cla), cgIdeal: st.cg_x, cgMin: st.cg_min, cgMax: st.cg_max }, delta, ...Ai, cuerpo: cu,
    motores: mot.map(({ X, ...m }) => ({ ...m, Xd: X })), ...sue, mandos: M, masas: P.map((q) => ({ g: r6(q.g), p: eje([q.X, q.Y, q.Z]), e: q.e.map((v) => r6(v / 1000)), que: q.que })), kit: k, avisos }; DE_DONDE.set(Mo, X); if (NEUTRO.size > 20) NEUTRO.clear(); NEUTRO.set(quieta(d), Mo.ref.np); return Mo;
}
// las mismas franjas vistas desde otro centro de gravedad
function corre({ cg: c0, Ai }, cg, V) {
  const dx = (cg[0] - c0[0]) / 1000, dz = (cg[2] - c0[2]) / 1000, mueve = (p) => [r6(p[0] + dx), p[1], r6(p[2] + dz)];
  return { ...Ai, paneles: Ai.paneles.map((p) => { const Re = V * p.cuerda / NU; return { ...p, p: mueve(p.p), q: mueve(p.q), chorro: [], clmaxP: r6(Math.max(0.3, clMax(p.th, p.camb, Re)) * p.cosL), clmaxN: r6(Math.max(0.3, clMax(p.th, p.camb, Re, true)) * p.cosL) }; }) };
}
// el peso del taller: el equipo pesa lo que pesa; lo que sobra o falta es la estructura
const EQUIPO = /^(motor|variador|receptor|servo|bater|plomo|h[eé]lice|turbina)/i;
function alPeso(P, W) {
  const g = W.M + (W.wood ? 0 : Math.max(0, W.ballast || 0) + Math.max(0, W.aft || 0)), eq = P.filter((q) => EQUIPO.test(q.que)).reduce((a, q) => a + q.g, 0), otra = P.reduce((a, q) => a + q.g, 0) - eq, k = (g - eq) / otra;
  if (k > 0.05) for (const q of P) if (!EQUIPO.test(q.que)) q.g *= k;
  return P;
}
const nombreBalsa = (n) => (/^Motor/.test(n) ? 'motor' : /^Variador/.test(n) ? 'variador' : /^Servos/.test(n) ? 'servos' : /^Receptor/.test(n) ? 'receptor' : n);

/* ================================================================== qué es cada cosa de Mo
masa kg · cg [X, Y, Z] mm en el diseño (para poner el modelo 3D) · I [Ixx, Iyy, Izz, Ixz] kg·m², Ixz = Σ m·x·z
ref {S, b, mac (m), vmin (m/s), np y cgIdeal/cgMin/cgMax (mm), margen (estático, en cuerdas medias, con el cuerpo), cla (por rad)} · delta: hay remolinos de borde de ataque que esta red no ve
paneles: N franjas de todo el avión. p: donde va la fuerza; q: donde se mira el aire (3/4 de la cuerda: así girar en cabeceo frena solo); n: hacia dónde empuja con ángulo + (arriba; en las derivas, a la izquierda);
  c: del borde de ataque al de salida; ancho: visto de frente (la de la punta, sin su último cuarto); area = cuerda·ancho; a0: ángulo sin sustentación (rad); cm0: momento del perfil alrededor de p, + levanta el borde de ataque;
  cla2d = 2π·cosL; clmaxP y clmaxN: topes por arriba y por abajo a vmin; th y camb: grosor y curvatura; flecha: del borde de ataque (rad); chorro: [[motor, parte bañada]];
  mandos: [{fn: cuál de Mo.mandos, tau, k (signo y rendimiento), cmd, h (bisagra, fracción de la cuerda)}]; un spoiler lleva tau 0 y dcl, dcd abierto del todo
Con û = aire unitario que llega a q (volando recto con ángulo a: [−cos a, 0, −sin a]):
  x_geo = û·n − a0·(û·c) + Σ k·tau·efecto(δ)·δ rad ;  x = x_geo − Σ W·Γ/V ;  e = cla2d·x − curva(x) ;  cl = curva(x) − cla2d·Σ S·e ;  Γ = ½·V·cuerda·cl
  mientras nada pase del 55 % de su tope, e = 0 y Γ/V = K·x_geo
  fuerza ρ·V·Γ·ancho, perpendicular al aire y hacia n, en p · momento ½ρV²·cuerda²·ancho·(cm0 + Σ cmd·efecto(δ)·δ) alrededor de n × c · resistencia inducida ρ·Γ·ancho·Σ D·Γ
W, K, S y D: N × N, seguidas por filas
cuerpo {extra: [{S, L, k}] fricción, como en flight() de fuerza_calc.js; CDAotros (m²: ruedas, alambres, montantes, góndolas; aquélla no lo cuenta); munkM y munkN (m³: M = +2q·munkM·α, N = −2q·munkN·β); ladeo (m³: L = +q·ladeo·β, − con el ala alta); tramos: [{p, Sy, Sz}] m² de lado y desde arriba}
motores [{p, dir, G: grupo() de fuerza_motor.js (las cifras de TODOS), n, D (m), giro: +1 a derechas visto desde atrás, inercia de uno, edf, Xd: sitio en el diseño (mm), hueco: media ranura que se le deja en el ala volante (m)}]
tren [{id, p: eje de la rueda, radio, k N/m, c N·s/m, freno, gira: ° con el timón a tope, rueda | patin, mu}] · puntas [{id, p, tipo: ala, cola, deriva, morro, panza, helice}] · parado {h: del centro de gravedad al suelo (m), cabeceo (rad)} o null
mandos {id: {tipo, sup, lado, mix (° por palanca a tope), diff, rango, tabla (dónde acaba el mando, en 21 puntos del rango, con su varilla), recorrido, vel °/s, bisagra {a, b, e} mm del diseño, piezas}}: usar pide()
masas [{g, p, e (tamaño, m), que}] · avisos [{id: sin_mandos, balsa_recorridos, recorridos_normales, peso_previsto, cg, delta, agua, a_mano, bateria_no_cabe, plomo, motor, spoiler}]
Estimado y dicho: tope de los perfiles y rendimiento de los mandos (0,8), momento del cuerpo, resistencia de las cosas sueltas, muelles del tren, reparto de la masa dentro de cada pieza y de la madera de balsa, y lo que quita y frena un spoiler. */
