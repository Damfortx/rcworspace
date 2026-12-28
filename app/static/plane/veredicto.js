// Taller de aviones RC — EL VEREDICTO: la frase de la tarjeta «Equilibrio» que flota sobre el avión (equipo3d.js) y los cambios que lo arreglan.
// No hace otra cuenta: lee equilibrio() (equilibrio.js), dónde está la batería (equipo.js) y los avisos de siempre (checks() de geom.js).
//   fijo(d, B, o)     lo que no cambia al arrastrar la batería: {g (plomo), peso, vmin, avisos}
//   frase(F, B, j)    → {nivel: 'ok' | 'casi' | 'mal', larga (tarjeta abierta), corta (cerrada)}      j = juzga(): dónde queda el CG ahora mismo; mudo: sin los gramos, porque ya los dice el paso de al lado
//   pruebas(d, F, …)  cambios que se prueban sobre una copia · busca(…) los cuenta y deja los que mejoran, con el plomo que queda. Nunca un número sin contar
import { stats, checks, isFW, isOn, clone, setPath, buildPreview } from './geom.js?v=3';
import * as SZ from './sizing.js?v=3';
import { layoutEng, kindF } from './sizing3.js?v=1';
import { equilibrio, decir, pesoVuelo, conPeso } from './equilibrio.js?v=1';
import { solos } from './equipo_servos.js?v=1';
import { withLegacy } from './controls.js?v=1';
import { resizeWing } from './span.js?v=3';

const ORDEN = { ok: 0, casi: 1, mal: 2 }, r10 = (v) => 10 * Math.round(v / 10);
/* lo que no vuela aunque pese lo que tiene que pesar: algo suelto o inestable */
const GRAVE = /no toca|no se apoya|no coincide con la deriva|inestable|hace falta otro mando/;
/* avisos de cómo se hace, no de cómo vuela: ya salen en sus pantallas */
const OTRO = /trozo|tapa de batería|No se hará su hueco|larguero/;
export const avisosDe = (d, getAf) => checks(d, getAf, []).filter((c) => c.lvl === 'warn' && !OTRO.test(c.msg));

/* o = {getAf, avisos, propios: {g, peso} si los pesos se cambiaron a mano en «Equilibrio»} */
export function fijo(d, B, o) {
  const s = decir(B) || {}, A = SZ.assistOf(d), peso = o.propios ? r10(o.propios.peso) : pesoVuelo(B), q = o.propios ? { ...d, mass: { ...d.mass, target_g: peso } } : A && A.auto.mass ? conPeso(d, B) : d;      // (con el peso puesto a mano, la velocidad es la de «Datos de vuelo»)
  return { g: o.propios ? o.propios.g : s.g || 0, peso, vmin: Math.round((stats(q) || {}).stall_kmh || 0), avisos: o.avisos || avisosDe(d, o.getAf), cola: B.aft > 0.5 && !(B.ballast > 0.5) };
}
export function frase(F, B, j, mudo) {
  const v = (nivel, larga, corta = larga) => ({ nivel, larga, corta }), { g } = F;
  if (B.cabe === false) return v('mal', 'La batería no cabe');
  if (j && j.lvl !== 'ok') return v('mal', j.lvl === 'atras' ? 'Pesado de cola' : 'Pesado de morro');
  if (F.avisos.some((c) => GRAVE.test(c.msg))) return v('mal', 'No volará bien', 'No volará bien: mira el aviso');
  if (g > 0.1 * B.M) return v('mal', mudo ? 'Demasiado plomo' : `Demasiado plomo: ≈ ${g} g`);
  if (g) return v('casi', mudo ? 'Pide plomo' : `Pide ≈ ${g} g de plomo`);
  return F.avisos.length ? v('casi', 'Mira el aviso') : v('ok', 'Bien');
}

// ------------------------------------------------------------------ los arreglos
/* otro diseño, con su forma de hacerlo. En foamboard y en balsa pide sus planos: tarda unos segundos */
const pide = async (u, d, signal) => { const r = await fetch(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d), signal }); if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); };
async function cuentaDe(d, m, getAf, signal) {
  const T = SZ.typeOf((d.assist || {}).type); let B;
  if (m === 'foamboard') { const s = (await pide('/api/plane/foam', withLegacy({ ...d, build: { ...(d.build || {}), method: m } }), signal)).summary || {}; B = equilibrio(d, { getAf, T, method: m, items: s.mass_items, wall: (d.foam || {}).thickness }); }
  else if (m === 'balsa') {
    const { foam: _f, radio: _r, paint: _p, balanceLab: _l, ...q } = d, j = await pide('/api/plane/balsa', q, signal), s = j.summary || {}, c = s.cg || {}, lead = +c.lead_g || 0, back = /col|tail/i.test(c.lead_at || ''); if (!(j.support && j.support.ok && s.mass_total_g)) return null;
    B = { wood: true, cabe: true, M: +s.mass_total_g, ballast: back ? 0 : lead, aft: back ? lead : 0, E: { batt: {} } };
  } else B = equilibrio(d, { getAf, T, pieces: isFW(d) ? buildPreview(d, getAf).pieces : null });
  if (!B || B.wait) return null; const F = fijo(d, B, { getAf }); return { ...frase(F, B), g: F.g };
}
/* del que menos cambia el avión al que más: [{t, i, d (diseño), aplicar}] */
export function pruebas(d0, F, getAf) {
  const { balanceLab: _l, ...sin } = d0, d = clone(sin), L = [], ctx = { getAf }, P = window.plane, parte = (p, val, t, i) => { const r = SZ.variant(d, p, val, ctx); if (!r.why) L.push({ t, i, d: r.d, aplicar: () => P.parts.set(p, val) }); };
  for (const c of F.avisos) if (c.fix && c.fix.set) { const q = clone(d); for (const [k, x] of Object.entries(c.fix.set)) setPath(q, k, clone(x)); L.push({ t: c.fix.label, i: 'mejorar', d: q, aviso: true, aplicar: () => arregla(c.fix) }); }
  const T = SZ.typeOf((d.assist || {}).type); if (!T || isFW(d) && !T.span) return L;
  if (!isFW(d) && isOn(d, 'fuselage')) {
    const e = layoutEng(d), k = kindF(d); if (!F.cola && ['pusher', 'pylon'].includes(e)) parte('engines', 'nose', 'Motor delante', 'motor');
    for (const [q, t] of [['classic', 'Cuerpo Clásico'], ['cabin', 'Cuerpo de Avioneta']]) if (q !== k) parte('fuselage', q, t, 'fuselaje');
  }
  const b = +d.wing.span; if (T.span) for (const s of [1.15, 0.87]) { const x = Math.min(T.span.max, Math.max(T.span.min, Math.round(b * s / 50) * 50)); if (Math.abs(x - b) < 40) continue; const q = clone(d); if (!resizeWing(q, x)) continue; q.wing.span = x; SZ.applyAuto(q, ctx); L.push({ t: `Ala de ${Math.round(x / 10)} cm`, i: 'ala', d: q, aplicar: () => P.set('wing.span', x) }); }
  return L;
}
function arregla(fix) {
  const P = window.plane, b = [...document.querySelectorAll('#stats [data-act="fix"]')].find((x) => x.dataset.fix === JSON.stringify(fix)); if (b) return b.click(); const K = Object.entries(fix.set); if (K.length === 1) return P.set(K[0][0], K[0][1]);
  const d = P.design(); for (const [k, x] of K) setPath(d, k, clone(x)); return P.load(d);
}
/* mejora de verdad: sube de nivel, o quita al menos la cuarta parte del plomo (y 10 g) sin añadir otro problema */
const mejora = (a, n) => n && (ORDEN[n.nivel] < ORDEN[a.nivel] || n.nivel === a.nivel && a.g && n.g <= 0.75 * a.g && a.g - n.g >= 10);
const queda = (a, n) => (!n.g ? (a.g ? 'sin plomo' : 'bien') : `≈ ${n.g} g de plomo`);
const libre = () => new Promise((ok) => (window.requestIdleCallback ? requestIdleCallback(ok, { timeout: 400 }) : setTimeout(ok, 30)));
/* los que ayudan, dos como mucho y de distinta clase: [{t, d (cómo queda), i, g, aplicar}]. v = {nivel, g} de ahora; signal lo corta si el avión cambia */
export async function busca(d, F, v, m, getAf, signal, n = 2) {
  const para = () => { if (signal.aborted) throw new DOMException('Aborted', 'AbortError'); }; await libre(); para(); let C = pruebas(d, F, getAf), L = [];
  for (let k = 0; k < 100 && !window.plane.ready(); k++) { await new Promise((ok) => setTimeout(ok, 50)); para(); }      // (los perfiles que falten)
  if (m !== 'print3d') {                                            // cada uno pide sus planos: primero se ordenan con la cuenta de la impresora y se comprueban de verdad los tres mejores
    const R = []; for (const q of C) { await libre(); para(); const x = await cuentaDe(q.d, 'print3d', getAf); if (x) R.push([ORDEN[x.nivel] * 1e4 + x.g - (q.aviso ? 1e5 : 0), q]); } C = R.sort((x, y) => x[0] - y[0]).slice(0, 3).map((x) => x[1]);
  }
  for (const q of C) { await libre(); para(); let x = null; try { x = await cuentaDe(q.d, m, getAf, signal); } catch (e) { if (e.name === 'AbortError') throw e; } if (mejora(v, x)) L.push({ t: q.t, d: queda(v, x), i: q.i, g: x.g, nivel: x.nivel, aplicar: q.aplicar }); if (new Set(L.filter((y) => y.nivel === 'ok').map((y) => y.i)).size >= n) break; }
  para(); L.sort((x, y) => ORDEN[x.nivel] - ORDEN[y.nivel] || (x.nivel === 'ok' ? 0 : x.g - y.g)); if (L.length > 2) { const o = L.slice(1).find((x) => x.i !== L[0].i); if (o) L = [L[0], o]; } return L.slice(0, n);
}
/* con los pesos o los servos puestos a mano, otro avión no se puede comparar con éste */
export const seBusca = (d, propios) => !propios && !(d.radio && d.radio.servos && d.radio.servos.length && !solos(d));
