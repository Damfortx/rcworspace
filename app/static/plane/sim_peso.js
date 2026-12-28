// Taller de aviones RC — simulador: los pesos del avión, uno a uno, y qué pasa al moverlos. Sin DOM: se prueba en node (docs/avion/tests/test_sim_peso.mjs).
// Es sólo la regla de la palanca (Σ g·x / Σ g): se parte del peso y del centro que dice el taller y se suma o se quita lo que cambia, así que sin cambios sale EXACTAMENTE lo del taller.
// Las x, en mm del diseño (0 en el morro, + hacia la cola); los pesos, en g y el total de cada cosa (dos baterías: las dos juntas).
//   lista(d, B, k, {getAf, cambios}) → [{id, g, x, y, z, min, max (donde cabe), mueve, cuantos, n (nombre, sólo las extras)}]: bateria, receptor, variador, plomo, motor, servos, cables, estructura, extra1…
//   aplica(d, B, k, cambios, {getAf}) → {B (para modelo() o rapido()), masa (kg), cg, cgIdeal, cgMin, cgMax, np (mm), margen (cuerdas), avisos, lista}
//   enMaterial(d, id) → el mismo avión hecho de otra cosa · impreso(…), espuma(…), madera(…) → su B, la del taller con ese material
//   roces(Mo) → si la hélice toca el suelo, el ala, el cuerpo u otra hélice · equilibra(…) → cambios que lo dejan equilibrado
//   cambios = {bateria: {x, g}, receptor: {x}, variador: {x}, plomo: {g, x}, extra: [{g, x, n}]}; lo que falte se queda como estaba. Nada se mueve solo
//   avisos = [{id: 'fuera', que, x, min, max, mm} · {id: 'inestable'|'cg_atras'|'cg_delante', mm}]
// B = P.balance() o el B de pesa() de fuerza_motor.js con el equipo k ya puesto.
import { isFW, isOn, stats, buildPreview } from './geom.js?v=3';
import { bodyOf, hold, useAf, noseMotor, nacelles, edfData } from './bodygeo.js?v=1';
import { equilibrio, sitio, cerca, estimadas } from './equilibrio.js?v=1';
import { assistOf } from './sizing.js?v=3';
import { probando } from './equipo.js?v=1';
import { ensureFoam, methodOf } from './foamgeo.js?v=4';
import { twinY } from './twin.js?v=1';
import { podZb, motorInfo, enEspuma } from './tailless.js?v=2';
import { neutro } from './sim_modelo.js?v=1';

const suma = (L, f) => L.reduce((a, q) => a + f(q), 0), num = (v, si) => (v !== null && v !== '' && Number.isFinite(+v) ? +v : si), KIT = ['motor', 'variador', 'receptor', 'cables', 'servos'], MOV = ['receptor', 'variador'];

/* P.balance() dice el total y el centro, pero no la lista de pesos. Se saca de la cuenta prevista y se ajusta la estructura (alas, cola, cuerpo) para que sume lo que dice el taller con el
   material elegido: el peso y el centro son los del taller, y sólo es aproximado cómo se reparte la estructura */
export function conPartes(B, d, getAf) {
  if (!B || B.wait || B.parts) return B; const A = assistOf(d); let E = null; try { E = equilibrio(d, { getAf, T: A ? A.T : null, method: 'print3d', pieces: isFW(d) ? buildPreview(d, getAf).pieces : null }); } catch (e) { console.warn('simulador: sin reparto de pesos', e); } if (!E || !E.parts) return B;
  const kit = (p) => KIT.includes(p[2]), plomo = B.wood ? (B.ballast || 0) + (B.aft || 0) : 0, M = B.M - plomo, bat = ((B.E || {}).batt || { g: 0 }).g * ((B.E || {}).nb || 1), k = Math.max(0.05, (M - bat - suma(E.parts.filter(kit), (p) => p[0])) / Math.max(1, suma(E.parts.filter((p) => !kit(p)), (p) => p[0])));
  return { ...B, wood: false, M, parts: E.parts.map((p) => (kit(p) ? p : [p[0] * k, ...p.slice(1)])) };
}
const BASE = new WeakMap(); function base(B, d, getAf) { if (B.parts && !B.wood) return B; let q = BASE.get(B); if (!q) BASE.set(B, q = conPartes(B.wood && B.parts ? { ...B, parts: undefined } : B, d, getAf)); return q; }
// ------------------------------------------------------------------ el mismo avión en otro material: las mismas medidas y el mismo equipo; cambia lo que pesa la estructura y dónde
/* g/cm³ ya impreso: las del taller (DENSITY de mech3d/aircraft.py), que no tiene ABS. ABS: 1040 kg/m³ en pieza impresa, ISO 1183-1, ficha técnica de Ultrafuse ABS v5.2 (BASF, Forward AM);
   es también la de mech3d/recipe.py */
export const DENS = { pla: 1.24, lwpla: 0.8, petg: 1.27, abs: 1.04 }, MATERIALES = ['foamboard', 'balsa', 'lwpla', 'pla', 'petg', 'abs'];
export const materialDe = (d) => { const m = methodOf(d), p = (d.print || {}).material; return m !== 'print3d' ? m : p !== 'abs' && DENS[p] ? p : 'pla'; };
/* el diseño como quedaría al elegirlo en el taller, sin tocar el original. ABS va escrito como PLA, que es lo que entiende el resto: su peso lo pone impreso(). balsa: las opciones de corte de la persona */
export function enMaterial(d, id, balsa) {
  const q = JSON.parse(JSON.stringify(d)); if (id === 'foamboard') ensureFoam(q, id); else q.build = { ...(q.build || {}), method: id === 'balsa' ? id : 'print3d' };
  if (id === 'balsa') { if (!q.balsa || typeof q.balsa !== 'object') q.balsa = { ...(balsa || {}) }; } else if (id !== 'foamboard') q.print = { ...(q.print || {}), material: id === 'abs' ? 'pla' : id }; return q;
}
/* las piezas del taller con ese plástico: [{k, m, x, fijo}]. Cada una pesa fijo + densidad × volumen; fijo es lo que no cambia con el filamento (la pata plana del tren va siempre en PETG) */
function piezas(d, id, getAf) {
  const con = (m) => { const q = { ...d, print: { ...(d.print || {}), material: m } }; useAf(getAf); return isFW(q) ? buildPreview(q, getAf).pieces.map((p) => ({ k: p.group || 'pieza', m: p.mass_g, x: (p.box.min[0] + p.box.max[0]) / 2 })) : hold(q, () => estimadas(q, { getAf })); };
  const a = con('lwpla'), b = con('pla'), c = id === 'abs' ? null : con(id); return a.map((p, i) => { const v = (b[i].m - p.m) / (DENS.pla - DENS.lwpla), fijo = p.m - DENS.lwpla * v; return { ...p, fijo, m: c ? c[i].m : fijo + DENS.abs * v }; });
}
const cuenta = (d, L, o) => { const A = assistOf(d); return equilibrio(d, { getAf: o.getAf, T: A ? A.T : null, method: 'print3d', servos: o.servos || null, real: !isFW(d), pieces: L.map((p) => ({ group: p.k, mass_g: p.m, centroid: [p.x] })) }); };
/* Impreso en id → B. q = enMaterial(d, id). o = {getAf, servos, d y B (el avión del taller y su P.balance())}: si el taller ya hizo las piezas, se guarda lo que se apartan de la estimación */
export function impreso(q, id, o) {
  let L = piezas(q, id, o.getAf); const B0 = o.B, real = !!(B0 && B0.src === 'real' && B0.made > 0 && methodOf(o.d) === 'print3d');
  if (real) {
    const fw = isFW(q) ? 0.93 : 1, P = piezas(o.d, materialDe(o.d), o.getAf), fijo = suma(P, (p) => p.fijo), f = Math.max(0.3, (B0.made / fw - fijo) / Math.max(1, suma(P, (p) => p.m) - fijo)), pon = (X, dx) => X.map((p) => ({ ...p, m: p.fijo + (p.m - p.fijo) * f, x: p.x + dx }));      // (0,93: FW_CAL de equilibrio.js, que ya lo aplica él)
    const V = cuenta(o.d, pon(P, 0), o), dx = (B0.M * B0.cgGot - gBat(B0) * B0.xBest - suma(V.parts, (p) => p[0] * p[1])) / B0.made; L = pon(L, Number.isFinite(dx) ? dx : 0);
  }
  return { ...probando(q, cuenta(q, L, o), 'print3d'), src: id === 'abs' ? 'abs' : real ? 'real' : 'est' };
}
/* Foamboard: items = summary.mass_items de sus planos. null si no traen pesos */
export function espuma(q, items, o) { if (!Array.isArray(items) || !items.length) return null; const A = assistOf(q); return probando(q, equilibrio(q, { getAf: o.getAf, T: A ? A.T : null, method: 'foamboard', items, wall: (q.foam || {}).thickness, servos: o.servos || null }), 'foamboard'); }
/* Balsa: s = summary de sus planos (mech3d/balsa_mass.py). La misma cuenta que balance() de balsaui.js, con el plomo aparte, como en los demás */
export function madera(q, s, bat, getAf) {
  const L = ((s || {}).mass_items || []).filter((p) => +p.g > 0), b = L.find((p) => p.name === 'Batería'), pl = L.find((p) => p.name === 'Plomo'), c = (s || {}).cg || {}; if (!b) return null;
  const R = L.filter((p) => p !== b && p !== pl), M = suma(R, (p) => +p.g) + +b.g, cgGot = (suma(R, (p) => p.g * p.x) + b.g * b.x) / M, st = stats(q), x = +b.x, lead = +c.lead_g > 0.5 && pl ? +pl.g : 0, atras = /col|tail/i.test(c.lead_at || ''), kit = (n) => (/^Motor/.test(n) ? 'motor' : /^Variador/.test(n) ? 'variador' : /^Servos/.test(n) ? 'servos' : /^Receptor/.test(n) ? 'receptor' : n);
  return { src: 'balsa', cabe: true, otra: null, xb: x, xBest: x, bmin: Math.min((+c.nose_cut || 0) + 50, x), bmax: Math.max(+c.x - +c.from_le + 0.6 * +q.wing.root_chord - 35, x), ballast: atras ? 0 : lead, aft: atras ? lead : 0, leadX: lead ? +pl.x : 15, cg: st.cg_x, cgGot, cgMin: st.cg_min, cgMax: st.cg_max, M,
    E: { batt: { ...(bat && Math.abs(bat.g - b.g) < 0.6 ? { w: bat.w, h: bat.h, len: bat.len } : {}), g: +b.g } }, parts: aparte(R.map((p) => [+p.g, +p.x, kit(p.name)]), q, getAf), ok: !lead };
}
/* balsa_mass.py junta receptor y cables, y el ala volante del taller, receptor y variador: se dejan como en los otros materiales, sin cambiar la suma ni el centro */
function aparte(P, q, getAf) {
  if (isFW(q)) return P.map((p) => (p[2] === 'variador' ? [p[0], p[1], 'receptor'] : p)); const A = assistOf(q); let g = 0; try { g = suma(equilibrio({ ...q, build: { method: 'print3d' } }, { getAf, T: A ? A.T : null, method: 'print3d' }).parts.filter((p) => p[2] === 'receptor'), (p) => p[0]); } catch { return P; }
  return P.flatMap((p) => (p[2] === 'receptor' && g > 0 && p[0] > g + 0.05 ? [[g, p[1], 'receptor'], [p[0] - g, p[1], 'cables']] : [p]));
}
/* pesa() de fuerza_motor.js, con otro motor, deja la lista con el de antes: se cambian motor, variador y receptor por los nuevos, y la estructura cierra la suma */
export function otroMotor(B, d, getAf) {
  if (!B || !B.parts) return B; const N = conPartes({ ...B, parts: undefined }, d, getAf); if (!N.parts) return B; const nuevo = (p) => ['motor', 'variador', 'receptor'].includes(p[2]), eq = [...B.parts.filter((p) => KIT.includes(p[2]) && !nuevo(p)), ...N.parts.filter(nuevo)], S = B.parts.filter((p) => !KIT.includes(p[2])), k = Math.max(0.05, (B.M - gBat(B) - suma(eq, (p) => p[0])) / Math.max(1, suma(S, (p) => p[0])));
  return { ...B, parts: [...S.map((p) => [p[0] * k, ...p.slice(1)]), ...eq] };
}
const nb = (B) => (B.E && B.E.nb) || 1, gBat = (B) => (B.E && B.E.batt ? B.E.batt.g * nb(B) : 0), lastre = (B) => (B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0);
const centro = (B) => (lastre(B) ? B.cg : B.cgGot ?? B.cg), total = (B) => B.M + (B.wood ? 0 : lastre(B));      // los mismos que usa modelo()
const grupo = (B, id) => { const Q = (B.parts || []).filter((p) => p[2] === id), g = suma(Q, (p) => p[0]); return g > 0 ? { g, x: suma(Q, (p) => p[0] * p[1]) / g, n: Q.length } : null; };

// dónde cabe cada cosa y a qué altura va (del dibujo del avión: no cambia al mover pesos)
const SITIO = new WeakMap(), CAJA = { w: 25, h: 12, len: 45 };          // un receptor o un variador normales
function medidas(d, B, getAf) {
  let q = SITIO.get(d); if (q) return q; useAf(getAf);
  return SITIO.set(d, q = hold(d, () => {
    if ((d.build || {}).method === 'foamboard') d = enEspuma(d); const w = d.wing; if (isFW(d)) {
      const p = d.pod && d.pod.on ? d.pod : null, z = p ? podZb(d, getAf) + +p.height / 2 : +w.z || 0, a = Math.min(+w.x, p ? +p.x : 1e9), b = Math.max(+w.x + +w.root_chord, +w.x + +w.sweep + +w.tip_chord, p ? +p.x + +p.length : 0), L = ((B.E || {}).batt || {}).len / 2 || 20, m = motorInfo(d);
      return { a, b, y: 0, z: () => z, caja: Number.isFinite(B.bmin) ? [[Math.min(B.bmin - L + 22, B.bmax), Math.max(B.bmax + L - 22, B.bmin)]] : [[a, b]], zm: m ? z : 0, ym: 0 };
    }
    const fu = isOn(d, 'fuselage'), F = fu ? bodyOf(d).F : null, L = F ? F.Ln : Math.max(+w.x + +w.root_chord, isOn(d, 'htail') ? +d.htail.x + +d.htail.root_chord : 0), z = (x) => { if (!F) return +w.z || 0; const X = Math.min(L - 1, Math.max(1, x)); return (F.top(X) + F.bot(X)) / 2; };
    const foam = (d.build || {}).method === 'foamboard'; let caja = []; if (F) try { caja = sitio(d, CAJA, foam ? 5 : +d.fuselage.wall || 0.8, getAf); } catch { caja = []; } if (!caja.length) caja = [[0.05 * L, 0.8 * L]];
    const m = noseMotor(d), nc = nacelles(d, getAf), t = edfData(d); return { a: 0, b: L, y: twinY(d), z, caja, zm: m ? m.z : nc.length ? nc[0].z : t ? t.z : z(20), ym: m ? twinY(d) : nc.length ? Math.abs(nc[0].y) : 0 };
  })), q;
}

function mueve(B0, cambios) {
  const c = cambios || {}, M0 = total(B0), cg0 = centro(B0), l0 = lastre(B0); let dg = 0, dq = 0; const pon = (g0, x0, g, x) => { dg += g - g0; dq += g * x - g0 * x0; };
  const B = { ...B0, parts: [...(B0.parts || [])] }; let toca = false;
  if (c.bateria && gBat(B0) >= 0 && B0.E && B0.E.batt) { const g0 = gBat(B0), x0 = B0.xBest, g = Math.max(0, num(c.bateria.g, g0)), x = num(c.bateria.x, x0); if (g !== g0 || x !== x0) { toca = true; pon(g0, x0, g, x); B.E = { ...B0.E, batt: { ...B0.E.batt, g: g / nb(B0) } }; B.xBest = B.xb = x; if (Math.abs(x - x0) >= 0.5) B.dx = (B0.dx || 0) + x - x0; } }
  for (const id of MOV) { const q = c[id] && grupo(B0, id); if (!q) continue; const x = num(c[id].x, q.x), g = Math.max(0, num(c[id].g, q.g)); if (x === q.x && g === q.g) continue; toca = true; pon(q.g, q.x, g, x); B.parts = B.parts.map((p) => (p[2] === id ? [p[0] * g / q.g, p[1] + x - q.x, ...p.slice(2)] : p)); }
  let l = l0, xl = num(B0.leadX, 15); if (c.plomo) { const g = Math.max(0, num(c.plomo.g, l0)), x = num(c.plomo.x, xl), gg = g > 0.5 ? g : 0; if (gg !== l0 || (gg && x !== xl)) { toca = true; pon(l0, xl, gg, x); } l = gg; xl = x; }
  (c.extra || []).forEach((e, i) => { const g = Math.max(0, num(e && e.g, 0)); if (!(g > 0)) return; toca = true; const x = num(e.x, cg0); pon(0, 0, g, x); B.parts.push([g, x, 'extra' + (i + 1)]); });
  if (!toca) return { B: B0, M: M0, cg: cg0, l, xl };
  const M = M0 + dg, cg = (M0 * cg0 + dq) / M, atras = l > 0 && (l === l0 && xl === B0.leadX ? B0.aft > 0.5 : xl > cg);
  Object.assign(B, { M: M - (B0.wood ? 0 : l), cg, cgGot: cg, ballast: atras ? 0 : l, aft: atras ? l : 0, leadX: xl, dcg: cg - cg0 }); return { B, M, cg, l, xl };
}

function pesos(d, r, cambios, getAf) {
  const { B, M, cg, l, xl } = r, z = medidas(d, B, getAf), out = [], fw = isFW(d), mete = (id, g, x, o = {}) => out.push({ id, g, x, y: z.y, z: z.z(x), min: z.a, max: z.b, mueve: false, cuantos: 1, ...o }), caja = [z.caja[0][0], z.caja[z.caja.length - 1][1]];
  if (B.E && B.E.batt) { const x = B.xBest, a = num(B.bmin, x), b = num(B.bmax, x); mete('bateria', gBat(B), x, { min: Math.min(a, b), max: Math.max(a, b), mueve: true, cuantos: nb(B), largo: B.E.batt.len || 70, alto: B.E.batt.h || 20 }); }
  for (const id of MOV) { const q = grupo(B, id); if (q) mete(id, q.g, q.x, { min: caja[0], max: caja[1], mueve: true, cuantos: q.n, ...(fw && id === 'receptor' ? { con: 'variador' } : {}) }); }
  mete('plomo', l, xl, { min: z.a, max: z.b, mueve: true });
  for (const id of ['motor', 'servos', 'cables']) { const q = grupo(B, id); if (q) mete(id, q.g, q.x, { cuantos: q.n, ...(id === 'motor' ? { y: z.ym, z: z.zm } : {}) }); }
  ((cambios || {}).extra || []).forEach((e, i) => { mete('extra' + (i + 1), Math.max(0, num(e && e.g, 0)), num(e && e.x, cg), { mueve: true, ...(e && e.n ? { n: e.n } : {}) }); });
  // la estructura (alas, cola, cuerpo, tren, tubos): lo que falta hasta el total del taller, donde hace falta para que el centro sea el suyo
  const g = M - suma(out, (q) => q.g); if (g > 0) mete('estructura', g, (M * cg - suma(out, (q) => q.g * q.x)) / g);
  return out;
}

export function lista(d, B, k, { getAf, cambios = null } = {}) { if (!B || B.wait) return []; const r = mueve(base(B, d, getAf), cambios); return pesos(d, r, cambios, getAf); }

export function aplica(d, B, k, cambios, { getAf } = {}) {
  if (!B || B.wait) return null; const b = base(B, d, getAf), r = mueve(b, cambios), L = pesos(d, r, cambios, getAf), st = stats(d), mac = (st.mac_ref ?? st.MAC) / 1000, np = neutro(d, { getAf, balance: b, kit: k ?? null }), margen = (np - r.cg) / 1000 / mac, avisos = [], C = cambios || {};
  // sólo se avisa de lo que ha puesto la persona: lo demás está donde lo pone el taller
  for (const q of L) { const c = /^extra/.test(q.id) ? true : C[q.id]; if (!c || !q.mueve || !(q.g > 0)) continue; const mm = q.x < q.min - 0.5 ? q.x - q.min : q.x > q.max + 0.5 ? q.x - q.max : 0; if (mm) avisos.push({ id: 'fuera', que: q.id, x: q.x, min: q.min, max: q.max, mm }); }
  if (margen < 0) avisos.push({ id: 'inestable', mm: r.cg - np }); else if (r.cg > st.cg_max + 0.5) avisos.push({ id: 'cg_atras', mm: r.cg - st.cg_max }); else if (r.cg < st.cg_min - 0.5) avisos.push({ id: 'cg_delante', mm: st.cg_min - r.cg });
  return { B: r.B, masa: r.M / 1000, cg: r.cg, cgIdeal: st.cg_x, cgMin: st.cg_min, cgMax: st.cg_max, np, margen, avisos, lista: L };
}

/* «Equilibrar solo»: la batería donde el centro cae en su punto, sin salirse de donde cabe, y sólo si no llega, el plomo justo (delante o detrás). Lo demás no se toca → cambios */
export function equilibra(d, B, k, cambios, { getAf } = {}) {
  const c = { ...(cambios || {}) }, sin = { ...c, plomo: { ...(c.plomo || {}), g: 0 } }, r = aplica(d, B, k, sin, { getAf }); if (!r) return c; const b = r.lista.find((q) => q.id === 'bateria'), M = r.masa * 1000, ideal = r.cgIdeal; let x = null;
  if (b && b.g > 0) { x = cerca([[b.min, b.max]], b.x + M * (ideal - r.cg) / b.g); sin.bateria = { ...(c.bateria || {}), x }; } const cg = b && b.g > 0 ? r.cg + b.g * (x - b.x) / M : r.cg; if (cg <= (ideal + r.cgMax) / 2 && cg >= r.cgMin) return sin;      // (los mismos topes con los que el taller pide plomo)
  const p = r.lista.find((q) => q.id === 'plomo'), xl = cg > ideal ? p.min + 14 : p.max - 20; sin.plomo = { g: Math.round(M * Math.abs(cg - ideal) / Math.max(20, Math.abs(ideal - xl))), x: xl }; return sin;
}

/* ¿Toca algo la hélice? Con el modelo de vuelo hecho → [{id: 'suelo'|'suelo_cola'|'ala'|'cuerpo'|'helices', mm (lo que le sobra al diámetro para no tocar), motor}]
   suelo: parado en la pista · suelo_cola: sólo al levantar la cola para despegar · ala: la pala pasa por dentro del ala o la cola · cuerpo: por el costado del fuselaje · helices: se cruza con la de al lado */
export function roces(Mo) {
  const out = [], M = (Mo.motores || []).filter((m) => !m.edf && m.D > 0), ya = (id, mm, motor) => { const q = out.find((z) => z.id === id); if (!(mm > 0.5)) return; if (!q) out.push({ id, mm, motor }); else if (mm > q.mm) Object.assign(q, { mm, motor }); }, T = (Mo.tren || []).filter((t) => t.p);
  M.forEach((m, i) => {
    const R = m.D / 2, [x, y, z] = m.p, rueda = T.filter((t) => t.rueda);
    if (Mo.parado && T.length) {
      // el suelo, en ejes del avión: la recta que pasa por los apoyos con el morro como queda parado
      const a = Mo.parado.cabeceo, recta = (an) => Math.max(...T.map((t) => (t.p[2] + t.radio) * Math.cos(an) - t.p[0] * Math.sin(an))), alto = (an, L) => L - (z * Math.cos(an) - x * Math.sin(an)), g = 1000 * (2 * (R - alto(a, recta(a)))); ya('suelo', g, i);
      if (!(g > 0.5) && rueda.length && a > 0.03) ya('suelo_cola', 1000 * 2 * (R - alto(0, Math.max(...rueda.map((t) => t.p[2] + t.radio)))), i);
    }
    // el disco, un plano a lo ancho en x: qué franjas lo cruzan (con 4 mm de aire) y a qué distancia del eje
    for (const p of Mo.paneles || []) { const c = p.cuerda, e = [p.n[1] * p.c[2] - p.n[2] * p.c[1], p.n[2] * p.c[0] - p.n[0] * p.c[2], p.n[0] * p.c[1] - p.n[1] * p.c[0]], u = (p.q[0] - x) / (c * -p.c[0]) + 0.75; if (u < -0.004 / c || u > 1 + 0.004 / c) continue;
      const cy = p.q[1] + p.c[1] * c * (u - 0.75) - y, cz = p.q[2] + p.c[2] * c * (u - 0.75) - z, s = Math.max(-p.ancho / 2, Math.min(p.ancho / 2, -(cy * e[1] + cz * e[2]))), h = Math.max(m.hueco || 0, Math.hypot(cy + s * e[1], cz + s * e[2])); ya('ala', 2000 * (R - h), i); }
    const B = Mo.cuerpo || {}, tr = B.tramos || [], n = tr.length; if (n && B.largo && Math.abs(y) > 0.01) for (const t of tr) { const dx = B.largo / 8; if (Math.abs(t.p[0] - x) > dx / 2 + 0.004) continue; const an = t.Sz / dx / 2, al = t.Sy / dx / 2, dy = Math.max(0, Math.abs(t.p[1] - y) - an), dz = Math.max(0, Math.abs(t.p[2] - z) - al); ya('cuerpo', 2000 * (R - Math.hypot(dy, dz)), i); }
    M.forEach((o, j) => { if (j > i && Math.abs(o.p[0] - x) < 0.03) ya('helices', 1000 * (m.D / 2 + o.D / 2 - Math.hypot(o.p[1] - y, o.p[2] - z)), i); });
  });
  return out;
}
