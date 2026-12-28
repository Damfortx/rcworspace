// Taller de aviones RC — simulador: el panel «Equipo y peso». Cualquier hélice, motor y batería, y los pesos se arrastran sobre el avión; si está volando, cambia en ese momento.
// Aquí, la pantalla y lo que elige la persona: u.k = el equipo (null: el de su avión), u.mat = {id, d, B}, el mismo avión en otro material (null: el suyo), y u.cam = los pesos movidos ({bateria: {x, g}, receptor: {x}, variador: {x}, plomo: {g, x}, extra: [{g, x, n}]}).
// Las cuentas son de otros: sim_peso.js (peso y centro), fuerza_motor.js (empuje), sim_modelo.js y sim_fisica.js (cómo vuela).
import * as PS from './sim_peso.js?v=1';
import * as EQ from './fuerza_motor.js?v=1';
import { T, num, es } from './sim_txt.js?v=1';
import { isFW, buildPreview } from './geom.js?v=3';
import { movidos, firmar } from './equipo_servos.js?v=1';
import { equilibrio } from './equilibrio.js?v=1';
import { assistOf, applyAuto, groupOfPath, groupsOf } from './sizing.js?v=3';
import { methodOf } from './foamgeo.js?v=4';
import { nacaCode, naca4, resample } from './airfoil.js?v=2';
import { ic } from './icons.js?v=1';

const D = document, $ = (q, r = D) => r.querySelector(q), $$ = (q, r = D) => [...r.querySelectorAll(q)], clamp = (v, a, b) => Math.min(b, Math.max(a, v)), clon = (o) => JSON.parse(JSON.stringify(o)), igual = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])), html = (e, s) => { if (e && e._h !== s) { e._h = s; e.innerHTML = s; } }, tx = (e, s) => { if (e && e.textContent !== s) e.textContent = s; };
const metodo = () => (window.plane.method ? window.plane.method() : 'print3d'), corto = (v, k = 1) => { const s = String(+(+v).toFixed(k)); return es() ? s.replace('.', ',') : s; }, lee = (s) => { const v = parseFloat(String(s).replace(',', '.').replace(/[^\d.-]/g, '')); return Number.isFinite(v) ? v : null; };
export const talla = (n) => String(n).replace(/^(\d{4})(\d{4})$/, '$1–$2');      // «2208–2212» vuelve del taller sin la raya
export const gramos = (g) => (g >= 1000 ? `${num(g / 1000, 2)} kg` : `${num(g)} g`), kmh = (v) => `${num(v * 3.6)} km/h`;
const LIM = { D: [2, 24, 0.5], P: [1, 16, 0.5], s: [1, 12, 1], mah: [50, 30000, 100] }, MAX_EXTRAS = 6;

// ------------------------------------------------------------------ las cuentas
/* la batería donde la dejó la persona en el taller (arrastrándola o en «Equilibrio»). El plomo no se toca: el peso se va con ella */
export function conBateria(B, x) {
  if (!B || B.wait || !B.E || !B.E.batt || x == null) return B; const lo = Math.min(B.bmin ?? B.xBest, B.xBest), hi = Math.max(B.bmax ?? B.xBest, B.xBest), g = B.E.batt.g * (B.E.nb || 1), X = clamp(x, lo, hi), dx = X - B.xBest; if (Math.abs(dx) < 0.5) return B;
  const M = B.M + (B.wood ? 0 : Math.max(0, B.ballast || 0) + Math.max(0, B.aft || 0)), cg = (B.ballast > 0.5 || B.aft > 0.5 ? B.cg : B.cgGot) + g * dx / M; return { ...B, xBest: X, xb: X, cg, cgGot: cg, dx, dcg: g * dx / M };
}
/* los planos no llegan (servidor cargado): mientras, el peso previsto, el mismo con el que vuela modelo() en ese caso */
export function previsto(d, getAf) { const A = assistOf(d); try { return equilibrio(d, { getAf, T: A ? A.T : null, method: 'print3d', pieces: isFW(d) ? buildPreview(d, getAf).pieces : null }); } catch (e) { console.warn('simulador: sin peso previsto', e); return null; } }
const kit = (u) => u.k || u.k0, servosG = () => (window.plane.radio && window.plane.radio.masses ? window.plane.radio.masses() : null);
/* los perfiles para pesar: los NACA, de su fórmula, como el taller (u.getAf sólo conoce los de alas y cola, y las aletas de punta de un ala volante pesaban de más) */
const NACA = new Map(), perfil = (u) => (id) => { const c = id && nacaCode(id); if (!c) return u.getAf(id); if (!NACA.has(c)) NACA.set(c, resample(naca4(c))); return NACA.get(c); };
/* el avión con el equipo k y su material, sin los pesos movidos → {d, B} */
function conKit(u, k, mat = u.mat && u.mat.B ? u.mat : null) {
  const f = JSON.stringify(k), BT = mat ? mat.B : u.BT; if (u.memo && u.memo.f === f && u.memo.BT === BT) return u.memo; let p = null; const af = perfil(u), d0 = mat ? mat.d : u.d0;
  if (k) { try { p = EQ.pesa(d0, k, { getAf: af, B: BT, method: mat ? methodOf(d0) : metodo(), servos: servosG(), pieces: isFW(d0) ? buildPreview(d0, af).pieces : null }); } catch (e) { console.warn('simulador: el equipo no se pudo pesar', e); } }
  let d = (p && p.d) || d0, B = (p && p.B) || BT; if ((mat || (BT && BT.planos)) && B !== BT && B.src !== 'est') B = PS.otroMotor(B, d, af); if (mat) { const { build, print, foam, balsa } = u.d0; d = { ...d, build, print, foam, balsa }; }      // (la forma del avión no cambia con el material: así no se rehace su punto neutro en pleno vuelo)
  return (u.memo = { f, BT, d, B: conBateria(PS.conPartes(B, d, u.getAf), mat ? mat.xm : u.xm) });
}
/* el avión tal como sale del taller: de aquí parte todo lo demás */
export function delTaller(u) { u.base = conKit(u, u.k0, null); return u.base; }
const pesos = (u) => { const q = conKit(u, kit(u)), r = PS.aplica(q.d, q.B, kit(u), u.cam || {}, { getAf: u.getAf }); return { d: q.d, r, B: r ? r.B : q.B }; };
export const cambiado = (u) => !!u.k || !!u.mat || !!(u.cam && Object.keys(u.cam).length);
/* el modelo con lo de ahora. Lo rápido (sólo masas y motor) si se puede; si no, entero */
export function modelo(u, M) { const q = pesos(u), k = kit(u); u.d = q.d; u.r = q.r; u.B = q.B; return (u.Mo0 && M.rapido && M.rapido(u.Mo0, { balance: q.B, kit: k, getAf: u.getAf })) || M.modelo(q.d, { getAf: u.getAf, balance: q.B, radio: u.sv && u.sv.check, kit: k }); }
export function cifras(Mo, k) { const g = Mo.masa * 1000, G = k ? EQ.grupo(k, true) : null; return { g, vmin: Mo.ref.vmin, ...(G ? { T: G.T0 / 9.80665 * 1000, tw: G.T0 / 9.80665 / Mo.masa, A: G.A0, min: EQ.rato(G, k, Mo.masa) } : {}) }; }

// ------------------------------------------------------------------ el material
export const NOMBRE = { foamboard: 'Foamboard', balsa: 'Balsa', lwpla: 'LW-PLA', pla: 'PLA', petg: 'PETG', abs: 'ABS' };
export const material = (u) => (u.mat ? u.mat.id : u.d0 ? PS.materialDe(u.d0) : ''); const PLANOS = new Map();      // lo que contestó el servidor, por avión y material
/* por qué no sale en balsa, dicho por el taller ('' si sale) */
function sinBalsa(u) { const c = u.sb; if (c && c.d === u.d0 && c.no === u.noBalsa && c.es === es()) return c.t; const t = porQueNo(u); u.sb = { d: u.d0, no: u.noBalsa, es: es(), t }; return t; }
function porQueNo(u) { if (PS.materialDe(u.d0) === 'balsa') return ''; const b = window.plane.balsa, s = b && b.support ? b.support() : { ok: false, why: [] }, r = s.ok ? u.noBalsa : s; return !r ? '' : (r.why || []).map((w) => (window.i18n ? window.i18n.t(w.msg) : w.msg)).join(' ') || T('mat_nb'); }
/* foamboard y balsa: la misma petición que hace el taller con el avión en ese método */
async function planos(id, d) {
  const { name: _n, paint: _p, ...cl } = d, cual = id + JSON.stringify(cl); if (PLANOS.has(cual)) return PLANOS.get(cual); let q = d; if (id === 'balsa') { const { foam: _f, radio: _r, paint: _q, balanceLab: _l, ...r } = d; q = r; }
  const r = await fetch(id === 'balsa' ? '/api/plane/balsa' : '/api/plane/foam', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(q), signal: AbortSignal.timeout ? AbortSignal.timeout(120000) : undefined }); if (!r.ok) throw new Error(`${id}: ${r.status}`);
  let j = await r.json(); if (id === 'balsa' && j.support && j.support.ok && window.tengo && window.tengo.pesa) j = await window.tengo.pesa(j, d); const s = { support: j.support, summary: { mass_items: (j.summary || {}).mass_items, cg: (j.summary || {}).cg } }; if (PLANOS.size > 20) PLANOS.delete(PLANOS.keys().next().value); PLANOS.set(cual, s); return s;
}
/* el taller en foamboard o balsa: el total y el centro son los suyos; cómo se reparte (ala, cola, cuerpo), de sus planos, igual que al elegirlo aquí. Si no cuadra, se queda la cuenta aproximada */
export async function reparto(u) {
  const P = window.plane, d = u.d0, id = methodOf(d), B = u.BT; if (id === 'print3d' || !B || B.wait || B.src === 'est') return; const pide = id === 'balsa' ? P.balsa && P.balsa.plans : P.foamPlans; if (!pide) return;
  try {
    const j = await Promise.race([pide(), new Promise((r) => setTimeout(r, 3000))]), s = (j || {}).summary || {}, o = { getAf: perfil(u), servos: servosG() }, Z = id === 'balsa' ? PS.madera(d, s, u.k0 && u.k0.fab && u.k0.fab.bat, o.getAf) : PS.espuma(d, s.mass_items, o); if (!Z || Z.wait || !Z.parts) return;
    const l = B.wood ? (B.ballast || 0) + (B.aft || 0) : 0, M = B.M - l, cg = l ? (B.M * B.cgGot - l * B.leadX) / M : B.cgGot; if (Math.abs(Z.M - M) < 0.5 && Math.abs(Z.cgGot - cg) < 0.5) u.BT = { ...(B.wood ? Z : { ...B, parts: Z.parts }), planos: true };
  } catch (e) { console.warn('simulador: sin el reparto de los planos', e); }
}
/* como quedaría en el taller al ponerlo: con el peso previsto en automático, los cables (y en algunos los servos) se cuentan con el del plástico nuevo. Las medidas y el equipo, los de ahora. ABS, entre LW-PLA y PLA */
const COMO = new WeakMap();      // por avión y plástico: sólo se hace una vez, y en otro cuadro que lo demás, para que el vuelo no se note
function comoTaller(d, id, u) {
  const af = perfil(u), a = d.assist; if (!assistOf(d) || !a.auto || a.auto.mass === false) return d; const e = clon(d), auto = e.assist.auto; e.assist.auto = { ...Object.fromEntries([...groupsOf(d), ...Object.keys(auto)].map((g) => [g, false])), mass: true };      // (sólo el peso: rehacer también las medidas para dejarlas igual paraba el vuelo medio segundo)
  fijaEquipo(e, u.k0, af); for (let n = 0; n < 6 && applyAuto(e, { getAf: af }).length; n++); e.assist.auto = auto;
  if (id === 'abs') { const q = comoTaller({ ...d, print: { ...d.print, material: 'lwpla' } }, 'lwpla', u), t = (PS.DENS.abs - PS.DENS.lwpla) / (PS.DENS.pla - PS.DENS.lwpla); e.mass.target_g = Math.round(+q.mass.target_g + t * (e.mass.target_g - q.mass.target_g)); }
  return e;
}
/* → {id, d, B, xm}, o null si es el que ya tiene en el taller */
async function hazMaterial(u, id) {
  const d0 = u.d0; if (id === PS.materialDe(d0)) return null; let corte = null; if (id === 'balsa') { try { corte = JSON.parse(localStorage.getItem('mech3d.plane.balsamat')); } catch { /* las de siempre */ } corte ||= window.plane.balsa.params(); }
  let d = PS.enMaterial(d0, id, corte); const o = { getAf: perfil(u), servos: servosG(), d: d0, B: u.BT }, alt = u.BT && u.BT.alt; if (alt) d.assist = { ...(d.assist || {}), mio: { ...((d.assist || {}).mio || {}), b: [alt.cells, alt.mAh, alt.g, alt.w, alt.h, alt.len] } };      // (la batería que eligió en «Equilibrio»: el equipo es el mismo)
  let B = null; if (id !== 'foamboard' && id !== 'balsa') { let C = COMO.get(d0); if (!C) COMO.set(d0, C = {}); if (!C[id] || C[id].g !== JSON.stringify(alt)) { C[id] = { g: JSON.stringify(alt), d: comoTaller(d, id, u) }; await new Promise((r) => setTimeout(r, 0)); } d = C[id].d; B = PS.impreso(d, id, o); } else { const j = await planos(id, d); if (id === 'balsa' && !(j.support && j.support.ok)) { u.noBalsa = j.support || { why: [] }; throw new Error('no sale en balsa'); } B = id === 'balsa' ? PS.madera(d, j.summary, u.k0 && u.k0.fab && u.k0.fab.bat, o.getAf) : PS.espuma(d, j.summary.mass_items, o); }
  if (!B || B.wait || !(B.M > 0)) throw new Error(`${id}: sin pesos`); return { id, d, B, xm: movidos(d, methodOf(d)).bat };
}
const ESPERA = 6000;
/* al preparar el avión: el material que se recordaba, con sus pesos de ahora */
export async function traeMaterial(u) {
  const id = u.mat && u.mat.id; if (!id) return; const d0 = u.d0, falla = (e) => { console.warn('simulador: sin ese material', e); u.malo = id; }, h = hazMaterial(u, id); let m = null, tarde = false;
  try { m = await Promise.race([h, new Promise((r) => setTimeout(() => { tarde = true; r(null); }, ESPERA))]); } catch (e) { falla(e); tarde = false; } if (!u.mat || u.mat.id !== id || u.d0 !== d0) return; u.mat = m; if (!tarde || m) return;
  u.espera = id; h.then((q) => { if (u.espera !== id || u.d0 !== d0) return; u.mat = q; u.espera = ''; toca(u); pon(u); }, (e) => { if (u.espera !== id || u.d0 !== d0) return; u.espera = ''; falla(e); pon(u); });      // (servidor lento: se puede volar con lo del taller, y cambia al llegar)
}
/* otro material, también volando: el plomo es el que pide el nuevo; la batería y lo demás se quedan donde están */
async function ponMaterial(u, id) {
  u.malo = ''; if (id === material(u)) { u.espera = ''; pon(u); return; } u.espera = id; pon(u); const d0 = u.d0, BT = u.BT; let m = null, mal = false; try { m = await hazMaterial(u, id); } catch (e) { console.warn('simulador: sin ese material', e); mal = true; }
  if (u.espera !== id || !u.el.isConnected) return; if (u.d0 !== d0 || u.BT !== BT || u.recarga) { u.espera = ''; if (!u.recarga && u.d0) ponMaterial(u, id); else pon(u); return; } u.espera = ''; if (mal) { u.malo = u.noBalsa && id === 'balsa' ? '' : id; pon(u); return; }
  const b = ahora(u, 'bateria'), g0 = (ahora(u, 'plomo') || { g: 0 }).g, c = u.cam = { ...(u.cam || {}) }; delete c.plomo; if (b) c.bateria = { ...(c.bateria || {}), x: b.x }; u.mat = m; if (!u.k) limpia(u); toca(u);
  const r = pesos(u).r, p = r && r.lista.find((q) => q.id === 'plomo'), g1 = p ? p.g : 0; u.dicho = { g0, g1, cola: !!r && r.B.aft > 0.5, bat: !!(r && b) && (r.cg > r.cgMax + 0.5 || r.cg < r.cgMin - 0.5) }; if (!u.arr && g0 > 0.5 !== g1 > 0.5) u.repinta = true; pon(u);
}
const dice = ({ g0, g1, cola, bat }) => [Math.round(g0) === Math.round(g1) ? '' : g1 < 0.5 ? T('pl_fuera', num(g0)) : T(cola ? 'pl_cola' : 'pl_morro', num(g1)) + (g0 > 0.5 ? ` ${T('pl_antes', num(g0))}` : ''), bat ? `${T('bat_queda')} <button type="button" class="sm-lk" data-a="eq-equilibra">${T('solo')}</button>` : ''].filter(Boolean).join(' ');
const selector = (u) => `<section class="sq-mat"><h3><button type="button" class="u-lab" data-tip="${esc(T('mat_ay'))}">${T('mat')}</button></h3><div role="group" aria-label="${T('mat')}">${PS.MATERIALES.map((m) => `<button type="button" data-mat="${m}">${NOMBRE[m]}</button>`).join('')}</div><div class="sq-dice" role="status"></div></section>`;
function ponSelector(u, w) {
  const no = sinBalsa(u), ya = material(u); for (const b of $$('[data-mat]', w)) { const m = b.dataset.mat; b.setAttribute('aria-pressed', String(m === ya)); b.toggleAttribute('aria-busy', false); if (u.espera === m) b.setAttribute('aria-busy', 'true'); b.disabled = m === 'balsa' && !!no; }
  const q = u.dicho; html($('.sq-dice', w), [u.espera ? T('mat_esp') : u.malo ? T('mat_mal', NOMBRE[u.malo]) : q ? dice(q) : '', ya === 'abs' && !u.espera ? T('mat_abs') : '', no ? `${NOMBRE.balsa}: ${esc(no)}` : ''].filter(Boolean).map((t) => `<p>${t}</p>`).join(''));
}

// ------------------------------------------------------------------ se recuerda por avión, mientras no cambie
const LS = 'mech3d.sim.equipo'; export const firma = (u) => { const { name: _n, paint: _p, ...d } = u.d0, s = metodo() + JSON.stringify(d); let h = 5381; for (let i = 0; i < s.length; i++) h = (h * 33 ^ s.charCodeAt(i)) >>> 0; return h.toString(36) + s.length.toString(36); };
const guardados = () => { try { const v = JSON.parse(localStorage.getItem(LS) || '[]'); return Array.isArray(v) ? v : []; } catch { return []; } };
export function guarda(u) { const f = firma(u), L = guardados().filter((q) => q && q.f !== f); if (cambiado(u)) L.unshift({ f, k: u.k, cam: u.cam, ...(u.mat ? { mat: u.mat.id } : {}) }); try { localStorage.setItem(LS, JSON.stringify(L.slice(0, 12))); } catch { /* sin guardar */ } }
export function recuerda(u) { const f = firma(u), q = guardados().find((x) => x && x.f === f); u.k = null; u.cam = {}; u.mat = null; u.dicho = null; u.malo = u.espera = ''; u.noBalsa = null; if (!q) return; if (PS.MATERIALES.includes(q.mat) && q.mat !== PS.materialDe(u.d0)) u.mat = { id: q.mat }; if (q.cam && typeof q.cam === 'object') u.cam = q.cam; if (q.k && u.k0 && !!q.k.D === !!u.k0.D && EQ.grupo({ ...u.k0, ...q.k })) u.k = q.k; }

// ------------------------------------------------------------------ cambiar algo
let tG = 0; const toca = (u) => { u.sucio = true; u.puesto = u.dicho = null; clearTimeout(tG); tG = setTimeout(() => guarda(u), 400); };
const ahora = (u, id) => ((u.r && u.r.lista) || []).find((q) => q.id === id);
function mueve(u, id, x, g) {
  const c = u.cam = { ...(u.cam || {}) }; if (/^extra/.test(id)) { const i = +id.slice(5) - 1; c.extra = (c.extra || []).map((e, j) => (j === i ? { ...e, ...(x != null ? { x } : {}), ...(g != null ? { g } : {}) } : e)); }
  else { c[id] = { ...(c[id] || {}), ...(x != null ? { x } : {}), ...(g != null ? { g } : {}) }; if (id === 'plomo' && c.plomo.x == null) { const q = ahora(u, 'plomo'); c.plomo.x = q ? q.x : 15; } } toca(u);
}
/* otro motor, hélice o batería: lo que ya estaba puesto se queda donde está (la batería, el plomo); el centro se mueve, y se ve */
function ponKit(u, q) {
  const k0 = kit(u), k = { ...k0, ...q }, c = u.cam = { ...(u.cam || {}) }, b = ahora(u, 'bateria'), p = ahora(u, 'plomo'); if (b) { c.bateria = { ...(c.bateria || {}), x: b.x }; if (k.s !== k0.s || k.mah !== k0.mah) delete c.bateria.g; } if (p) c.plomo = { x: p.x, ...(c.plomo || {}), g: p.g };
  u.k = igual(k, u.k0) ? null : k; if (!u.k) limpia(u); toca(u);
}
/* con el equipo de siempre, lo que está donde lo pone el taller no es un cambio */
function limpia(u) { const c = u.cam, s = conKit(u, u.k0), L = PS.lista(s.d, s.B, u.k0, { getAf: u.getAf }); for (const id of ['bateria', 'receptor', 'variador', 'plomo']) { const q = L.find((x) => x.id === id); if (c[id] && q && (c[id].x == null || Math.abs(c[id].x - q.x) < 0.05 || (id === 'plomo' && !(q.g > 0.5) && !(c.plomo.g > 0.5))) && (c[id].g == null || Math.abs(c[id].g - q.g) < 0.05)) delete c[id]; } if (c.extra && !c.extra.length) delete c.extra; }

// ------------------------------------------------------------------ avisos, con cifras: se avisa y se vuela igual
const ROCE = { suelo: 'av_suelo', suelo_cola: 'av_suelo2', ala: 'av_ala', cuerpo: 'av_cuerpo', cola: 'av_cola', helices: 'av_entre' };
function avisosMotor(u) {
  const k = kit(u), G = k && EQ.grupo(k, true), o = { helice: [], motor: [], bateria: [] }; if (!k) return o; if (!G) { o.motor.push(['mal', T('av_nada')]); return o; } const A = G.pide || G.uno.A, L = G.uno.lim, f = (v) => num(v, v < 10 ? 1 : 0), z = G.celdas || [], m = G.edf ? null : EQ.motorK(k), At = Math.max(G.A0, A * (G.n || 1));
  // un motor escrito a mano sin sus amperios: lo que aguanta y sus celdas salen de su tamaño, así que se dice como lo que es, una estimación
  if (m && m.est && !k.motor.fab) { if (A > L) o.helice.push(['ojo', T('av_quema_e', f(A), f(L))]); }
  else if (k.s < z[0]) o.bateria.push(['ojo', T('av_pocas')]); else if (k.s > z[1]) o.bateria.push(['mal', T('av_celdas', z[1], k.s, f(A), f(L))]);
  else if (G.quema || G.why === 'A') o[G.edf ? 'bateria' : 'helice'].push(A > L ? ['mal', T('av_quema', f(A), f(L))] : ['ojo', T('av_justo', f(A), f(L))]); else if (G.why === 'rpm') o.helice.push(['ojo', T('av_rpm', num(G.rpm0))]);
  if (G.batFloja) o.bateria.push(['ojo', T(At > G.Abat ? 'av_bat' : 'av_batj', f(At), f(G.Abat))]); if (!G.edf && u.Mo) for (const q of PS.roces(u.Mo)) o.helice.push([q.id === 'suelo_cola' ? 'ojo' : 'mal', T(ROCE[q.id] || 'av_cuerpo', num(Math.max(1, q.mm)))]);
  if (G.aprox) o[G.edf ? 'bateria' : 'helice'].push(['info', T('av_aprox')]); return o;
}
const NOM = { bateria: 'bateria', receptor: 'p_receptor', variador: 'p_variador', plomo: 'p_plomo' }, ICO = { bateria: 'bateria', receptor: 'receptor', variador: 'variador', plomo: 'bloque' };
const nombre = (u, q) => (/^extra/.test(q.id) ? q.n || T('p_extra') : T(q.id === 'receptor' && q.con ? 'p_junto' : NOM[q.id])), lista = (L) => L.map(([l, t]) => `<p class="sq-av ${l}">${ic(l === 'info' ? 'info' : 'aviso')}<span>${t}</span></p>`).join('');
/* qué se notará con el peso ahí: margen = cuerdas medias entre el centro de gravedad y donde el avión se vuelve inestable */
const txMargen = (m, base) => T(m < 0 ? 'mg_no' : m < 0.04 ? 'mg_poco' : m < Math.min(0.08, base - 0.02) ? 'mg_nervioso' : m > Math.max(base + 0.16, 0.3) ? 'mg_clavado' : m > base + 0.08 ? 'mg_pesado' : 'mg_bien');
export function centro(Mo) { const r = Mo.ref, d = Math.round(Mo.cg[0] - r.cgIdeal), mac = r.mac * 1000; return { d, t: d ? T(d < 0 ? 'q_del' : 'q_atras', num(Math.abs(d))) : T('q_bien'), n: txMargen(r.margen, r.margen + (Mo.cg[0] - r.cgIdeal) / mac), mal: r.margen < 0 ? 'mal' : Mo.cg[0] > r.cgMax + 0.5 || Mo.cg[0] < r.cgMin - 0.5 ? 'ojo' : 'ok' }; }

// ------------------------------------------------------------------ el panel
const paso = (k, v, uni, etq, o = {}) => `<label class="sq-num"><span>${etq}</span><i><button type="button" tabindex="-1" data-q="${k}" data-s="-1" aria-label="${T('menos')}: ${etq}">−</button><input type="text" inputmode="decimal" autocomplete="off" data-k="${k}" value="${v}"${o.ph ? ` placeholder="${o.ph}"` : ''}>${uni ? `<em>${uni}</em>` : ''}<button type="button" tabindex="-1" data-q="${k}" data-s="1" aria-label="${T('mas')}: ${etq}">+</button></i></label>`;
const campo = (k, v, etq, ph = '', texto) => `<label class="sq-cam"><span>${etq}</span><input type="text"${texto ? ' maxlength="14"' : ' inputmode="decimal"'} autocomplete="off" data-k="${k}" value="${esc(v)}" placeholder="${ph}"></label>`;
const mk = (m) => JSON.stringify(m.id ? { id: m.id } : m.edf ? { edf: +m.edf } : m.fab ? { fab: 1 } : { mano: 1 });
export function pinta(u) {
  const w = $('.sm-eq', u.el); if (!w || w.hidden) return; const k = kit(u), v = u.f, gl = !k, edf = k && k.motor.edf; const foco = D.activeElement && w.contains(D.activeElement) && D.activeElement.dataset.k; u.q ||= { sel: 'bateria' };
  const LM = k ? EQ.motores(u.k0) : [], f = k && u.k0.motor.fab ? EQ.motorK(u.k0) : null, mano = k && !edf && !k.motor.id && !k.motor.fab || u.q.mano, opt = (i, t, on) => `<option value="${i}"${on ? ' selected' : ''}>${t}</option>`, mm = k && k.motor, b0 = u.r && ahora(u, 'bateria');
  const todo0 = $('.sq-todo', w), baja = todo0 ? todo0.scrollTop : 0;
  w.innerHTML = `<header><h2>${T(gl ? 'q_h2' : 'q_h')}</h2><button type="button" class="u-ib" data-a="eq-cierra" aria-label="${T('cerrar')}" title="${T('cerrar')}">${ic('cerrar')}</button></header>
    <dl class="sq-cif${gl ? ' dos' : ''}">${(gl ? ['g', 'vmin'] : ['g', 'T', 'tw', 'vmin', 'A', 'min']).map((c) => `<div data-c="${c}"><dt>${T('c_' + c)}</dt><dd><b></b><s></s></dd></div>`).join('')}</dl>
    ${gl ? '' : `<div class="sq-tabs" role="group">${['peso', 'equipo'].map((t) => `<button type="button" data-t="${t}" aria-pressed="${(u.q.t || 'peso') === t}">${T('t_' + t + (edf ? 'e' : ''))}</button>`).join('')}</div>`}
    <div class="sq-todo">${selector(u)}${gl || edf ? '' : `<section class="sq-eq"><div class="sq-fila">${paso('D', corto(k.D, 2), '″', T('diametro'))}${paso('P', corto(k.P, 2), '″', T('pasoh'))}</div><div class="sq-sug"></div><div class="sq-avs" data-v="helice"></div></section>`}<section class="sq-peso"><h3>${T('q_cg')}<small>${T('q_pesos')}</small></h3><p class="sq-cg" role="status"></p><div class="sq-dib"></div><div class="sq-regla" aria-hidden="true"><i class="z"></i><i class="n"></i><b></b><span class="tz">${T('zona')}</span><span class="tn">${T('zona_no')}</span></div><div class="sq-sel"></div><div class="sq-avs" data-v="peso"></div>
      <div class="sq-bts"><button type="button" class="u-b u-l" data-a="eq-anade">${T('anade')}</button><button type="button" class="u-b u-l" data-a="eq-equilibra">${ic('equilibrio')}${T('solo')}</button></div></section>
    ${gl ? '' : `<section class="sq-eq"><h3>${T('bateria')}</h3><div class="sq-fila tres">${paso('s', k.s, 'S', T('celdas'))}${paso('mah', corto(k.mah, 0), 'mAh', T('capacidad'))}${campo('bg', b0 ? corto(b0.g, 0) : '', T(b0 && b0.cuantos > 1 ? 'pesan' : 'pesa'), '')}</div><div class="sq-avs" data-v="bateria"></div></section>
    <section class="sq-eq"><h3>${T(edf ? 'turbina' : 'motor')}</h3><select data-k="m" aria-label="${T(edf ? 'turbina' : 'motor')}">${f ? opt('fab', `${T('eldetuavion')}: ${esc(talla(f.n))} · ${f.kv} KV · ${num(f.g)} g`, !!mm.fab && !mano) : ''}${LM.map((m, i) => opt(i, `${esc(m.n)}${m.kv ? ` · ${m.kv} KV` : ''} · ${num(m.g)} g`, !mano && mk(m.motor) === mk(mm))).join('')}${edf ? '' : opt('mano', T('otro'), !!mano)}</select>
      ${mano ? `<div class="sq-fila dos">${campo('talla', mm.talla && !mm.fab ? mm.talla : '', T('talla'), '2212')}${campo('kv', mm.kv && !mm.fab ? mm.kv : '', 'KV', '1000')}${campo('mg', mm.g && !mm.fab ? mm.g : '', T('pesog'), T('sisabe'))}${campo('ma', mm.a && !mm.fab ? mm.a : '', T('aguanta'), T('sisabe'))}</div><p class="sq-nota"></p>` : ''}<div class="sq-avs" data-v="motor"></div></section>`}
    <div class="sq-puesto" role="status"></div><p class="sq-nota">${T('eq_p')}</p><div class="sq-bts"><button type="button" class="u-b u-l" data-a="eq-pon">${T('ponlo')}</button><button type="button" class="u-b u-l" data-a="eq-vuelve">${ic('deshacer')}${T('vuelve')}</button></div></div>
    ${v === 'antes' || v === 'pausa' ? `<footer><button type="button" class="u-b u-cta u-w" data-a="${v === 'antes' ? 'eq-cierra' : 'seguir'}">${T(v === 'antes' ? 'listo' : 'seguir')}</button></footer>` : ''}`;
  w.dataset.t = gl ? 'peso' : u.q.t || 'peso'; dibujo(u, w); pon(u); $('.sq-todo', w).scrollTop = baja; if (foco) { const e = $(`[data-k="${foco}"]`, w); if (e) e.focus({ preventScroll: true }); }
}
/* el avión de lado (o desde arriba, si es ala volante), con sus pesos encima */
function dibujo(u, w) {
  if (u.foto) u.foto(); const q = $('.sq-dib', w), W = Math.max(200, q.clientWidth), R = u.retrato; if (!R) return; const m = 14, s = (W - 2 * m) / (R.x1 - R.x0), H = (R.z1 - R.z0) * s; u.g = { W, m, s, H, X: (x) => m + (x - R.x0) * s, Y: (z) => (R.z1 - z) * s, lo: Math.round(R.x0), hi: Math.round(R.x1) };
  const L = (u.r ? u.r.lista : []).filter((p) => p.mueve && (p.id !== 'plomo' || p.g > 0.5)); q.classList.remove('ya'); q.innerHTML = `<div class="av" style="height:${H.toFixed(0)}px"><svg width="${W}" height="${Math.ceil(H)}" aria-hidden="true"><line class="pl"/><line class="cabe"/><g class="hs"></g><g class="pal"></g></svg></div>`; const c = R.c; c.style.cssText = `left:${m}px;width:${(W - 2 * m).toFixed(1)}px;height:${H.toFixed(1)}px`; $('.av', q).prepend(c);
  for (const p of L) { const b = D.createElement('i'); b.className = 'bl'; b.dataset.h = p.id; $('.av', q).append(b); const e = D.createElement('label'); e.className = 'ch'; e.dataset.h = p.id; e.innerHTML = `${ic(ICO[p.id] || 'lugar')}<span></span><input type="range" data-r="${p.id}" step="1" min="${u.g.lo}" max="${u.g.hi}">`; q.append(e); }
  const cg = D.createElement('i'); cg.className = 'cg'; $('.av', q).append(cg); u.carril = null; requestAnimationFrame(() => requestAnimationFrame(() => q.classList.add('ya')));      // (la primera vez las fichas salen ya en su sitio)
}
/* las fichas, en los menos carriles que se pueda y cada una lo más cerca de su peso sin pisar a otra. Mientras se arrastra, las demás no se mueven */
function carriles(u, F) {
  const G = 5, W = u.g.W, O = [...F].sort((a, b) => a.x - b.x), sitio = {}; let n = 0, C; do { n++; C = Array.from({ length: n }, (_, c) => O.filter((_f, i) => i % n === c)); } while (n < O.length && C.some((L) => L.reduce((a, f) => a + f.w + G, -G) > W));
  C.forEach((L, c) => { let a = 0; for (const f of L) { f.x0 = Math.max(a, clamp(f.x - f.w / 2, 0, W - f.w)); a = f.x0 + f.w + G; } let b = W; for (const f of [...L].reverse()) { f.x0 = Math.max(0, Math.min(f.x0, b - f.w)); b = f.x0 - G; } for (const f of L) sitio[f.id] = [c, f.x0]; });
  u.carril = { sitio, n, alto: F.length ? F[0].e.offsetHeight + 4 : 0 };
}

/* las cifras y los sitios de ahora (se llama en cada cambio, también arrastrando) */
export function pon(u) {
  const w = $('.sm-eq', u.el); if (!w || w.hidden || !u.Mo || !u.r) return; const k = kit(u), C = cifras(u.Mo, k), C0 = cifras(u.Mo0, u.k0), F = { g: gramos, T: gramos, tw: (v) => T('veces', num(v, v < 10 ? 2 : 0)), vmin: kmh, A: (v) => `${num(v, v < 10 ? 1 : 0)} A`, min: (v) => T('min', num(v, v < 10 ? 1 : 0)) };
  for (const e of $$('[data-c]', w)) { const c = e.dataset.c, a = C[c] == null ? '–' : F[c](C[c]), b = C0[c] == null ? '–' : F[c](C0[c]); tx($('b', e), a); tx($('s', e), a === b ? '' : T('antes', b)); e.classList.toggle('va', a !== b); }
  const q = centro(u.Mo), p = $('.sq-cg', w); html(p, `<b>${q.t}</b> <span>${q.n}</span>`); p.className = 'sq-cg ' + q.mal;
  const r = u.Mo.ref, cg = u.Mo.cg[0], a = $('.sq-regla', w), an = Math.max(12, r.np - r.cgMin), x0 = r.cgMin - 1.1 * an, x1 = Math.max(r.np, r.cgMax) + 0.6 * an, X = (x) => clamp((x - x0) / (x1 - x0) * 100, 0, 100).toFixed(2) + '%', z = $('.z', a).style, no = $('.n', a).style, m = $('b', a); z.left = X(r.cgMin); z.right = `calc(100% - ${X(Math.min(r.cgMax, r.np))})`; no.left = X(r.np); m.style.left = X(cg); $('.tz', a).style.left = X((r.cgMin + Math.min(r.cgMax, r.np)) / 2); $('.tn', a).style.left = X(r.np);
  ponSelector(u, w); poneDibujo(u, w, k); const A = avisosMotor(u); for (const e of $$('[data-v]', w)) html(e, e.dataset.v === 'peso' ? lista((u.r.avisos || []).filter((x) => x.id === 'fuera').map((x) => ['ojo', T('av_fuera', nombre(u, ahora(u, x.que) || { id: x.que }))])) : lista(A[e.dataset.v] || []));
  if (k) { const val = { D: corto(k.D, 2), P: corto(k.P, 2), s: String(k.s), mah: corto(k.mah, 0), bg: corto((ahora(u, 'bateria') || { g: 0 }).g, 0) }; for (const i in val) { const e = $(`[data-k="${i}"]`, w); if (e && e !== D.activeElement && e.value !== val[i]) e.value = val[i]; }
    const s = $('.sq-sug', w); if (s) { const f = JSON.stringify([k.motor, k.s]); if (u.q.fs !== f) { u.q.fs = f; let L = []; try { L = EQ.helices({ ...k, D: u.k0.D, P: u.k0.P }).filter((h) => h.ok).sort((x, y) => y.T - x.T).slice(0, 4).sort((x, y) => x.D - y.D || x.P - y.P); } catch { /* sin sugerencias */ } u.q.sug = L; } html(s, u.q.sug.length ? `<span>${T('levan')}</span>${u.q.sug.map((h) => `<button type="button" data-hel="${h.D},${h.P}" aria-pressed="${h.D === k.D && h.P === k.P}">${corto(h.D, 2)}×${corto(h.P, 2)}</button>`).join('')}` : `<span>${T('leva0')}</span>`); } }
  editor(u, w); const cb = cambiado(u); $('[data-a=eq-vuelve]', w).disabled = !cb; $('[data-a=eq-pon]', w).disabled = !cb || !sePone(u); $('[data-a=eq-anade]', w).disabled = ((u.cam || {}).extra || []).length >= MAX_EXTRAS;
  html($('.sq-puesto', w), u.puesto ? `<p>${ic('listo')}<span>${u.puesto.t}</span>${u.puesto.antes ? `<button type="button" class="sm-lk" data-a="eq-deshaz">${T('deshacer')}</button>` : ''}</p>` : '');
}
function poneDibujo(u, w, k) {
  const q = $('.sq-dib', w), g = u.g, L = u.r.lista, fw = isFW(u.d0), sel = u.q.sel; if (!g) return; const F = [];
  for (const e of $$('.ch', q)) { const p = L.find((x) => x.id === e.dataset.h); if (!p) continue; tx($('span', e), `${nombre(u, p)} ${num(p.g)} g`); const i = $('input', e); if (+i.value !== Math.round(p.x)) i.value = Math.round(p.x); i.setAttribute('aria-label', nombre(u, p)); i.setAttribute('aria-valuetext', donde(u, p.x)); e.classList.toggle('sel', p.id === sel); const wd = e.offsetWidth, x = g.X(p.x); F.push({ id: p.id, e, p, w: wd, x }); }
  if (!u.carril || !u.arr) carriles(u, F); const c = u.carril, alto = c.n * c.alto + 6; if (!u.arr) q.style.paddingTop = `${alto}px`; let S = '';
  for (const f of F) { const [cr, x0] = c.sitio[f.id]; f.x0 = u.arr && u.arr.id === f.id ? clamp(f.x - f.w / 2, 0, g.W - f.w) : x0; const top = alto - 6 - (cr + 1) * c.alto + 2, y = fw ? g.Y(0) : clamp(g.Y(f.p.z || 0), 4, g.H - 4), b = $(`.bl[data-h="${f.id}"]`, q), W = f.id === 'bateria' ? Math.max(12, (f.p.largo || 60) * g.s) : 9, H = f.id === 'bateria' ? Math.max(7, (fw ? 34 : f.p.alto || 20) * g.s) : 9; f.e.style.transform = `translate(${f.x0.toFixed(1)}px,${top}px)`; Object.assign(b.style, { left: `${(f.x - W / 2).toFixed(1)}px`, top: `${(y - H / 2).toFixed(1)}px`, width: `${W.toFixed(1)}px`, height: `${H.toFixed(1)}px` }); b.classList.toggle('sel', f.id === sel);
    const xc = clamp(f.x, f.x0 + 10, f.x0 + f.w - 10); S += `<path class="${f.id === sel ? 'sel' : ''}" d="M${xc.toFixed(1)} ${(top + c.alto - 4 - alto).toFixed(1)}V${-4 }L${f.x.toFixed(1)} ${(y - H / 2).toFixed(1)}"/>`; }
  html($('.pal', q), S); const n = L.find((p) => p.id === sel), l = $('.cabe', q), y1 = n && (fw ? g.Y(0) : clamp(g.Y(n.z || 0), 4, g.H - 4)); if (n) { l.setAttribute('x1', g.X(n.min)); l.setAttribute('x2', g.X(n.max)); l.setAttribute('y1', y1); l.setAttribute('y2', y1); }
  const x = g.X(u.Mo.cg[0]), pl = $('.pl', q); for (const [a, v] of [['x1', x], ['x2', x], ['y1', 0], ['y2', g.H]]) pl.setAttribute(a, v); $('.cg', q).style.left = `${x}px`; const R = k && !k.motor.edf ? k.D * 12.7 : 0; let hs = ''; if (R) for (const m of u.Mo.motores || []) { const X = m.Xd || [0, 0, 0], a = fw ? X[1] : X[2]; hs += `<line x1="${g.X(X[0]).toFixed(1)}" x2="${g.X(X[0]).toFixed(1)}" y1="${g.Y(a + R).toFixed(1)}" y2="${g.Y(a - R).toFixed(1)}"/>`; } html($('.hs', q), hs);
}
const donde = (u, x) => { const d = u.d0, fw = isFW(d), v = Math.round(fw ? x - +d.wing.x : x); return T(fw ? (v < 0 ? 'mm_bd' : 'mm_b') : v < 0 ? 'mm_md' : 'mm_m', num(Math.abs(v))); };
/* el peso elegido: sitio al milímetro y, si se puede, cuánto pesa */
function editor(u, w) {
  const e = $('.sq-sel', w), L = u.r.lista.filter((q) => q.mueve && (q.id !== 'plomo' || q.g > 0.5)), p = L.find((q) => q.id === u.q.sel) || L[0]; if (!p) { html(e, ''); return; } if (p.id !== u.q.sel) { u.q.sel = p.id; poneDibujo(u, w, kit(u)); } const ex = /^extra/.test(p.id), pesa = ex || p.id === 'plomo' || (p.id === 'bateria' && !kit(u)), f = p.id + pesa + es() + ex, orig = isFW(u.d0) ? +u.d0.wing.x : 0;
  if (e.dataset.f !== f) { e.dataset.f = f; e._h = null; html(e, `${ex ? campo('n', p.n || '', T('nombre'), T('p_extra'), true) : `<b>${nombre(u, p)}</b>`}${pesa ? campo('g', '', T('pesog')) : ''}${paso('x', '', 'mm', T(orig ? 'desde_b' : 'desde_m'))}${ex ? `<button type="button" class="u-ib" data-a="eq-quita" aria-label="${T('quitar')}" title="${T('quitar')}">${ic('borrar')}</button>` : ''}`); }
  const val = { x: String(Math.round(p.x - orig)), g: corto(p.g, 0) }; for (const i in val) { const q = $(`[data-k="${i}"]`, e); if (q && q !== D.activeElement && q.value !== val[i]) q.value = val[i]; }
}

// ------------------------------------------------------------------ lo que toca la persona
function valor(u, k, v) {
  const q = kit(u), L = LIM[k]; if (v == null) { pon(u); return; }
  if (L) { v = clamp(v, L[0], L[1]); if (k === 's' || k === 'mah') v = Math.round(v); else v = Math.round(v * 100) / 100; if (v !== q[k]) ponKit(u, { [k]: v }); else pon(u); }
  else if (k === 'bg') mueve(u, 'bateria', null, clamp(v, 1, 20000)); else if (k === 'g') mueve(u, u.q.sel, null, clamp(v, u.q.sel === 'plomo' ? 0 : 1, 20000)); else if (k === 'x') mueve(u, u.q.sel, clamp(v + (isFW(u.d0) ? +u.d0.wing.x : 0), u.g.lo, u.g.hi));
}
function cambiaCampo(u, e) {
  const k = e.dataset.k; if (k === 'm') { const v = e.value; u.q.mano = v === 'mano'; if (v !== 'mano') ponKit(u, { motor: v === 'fab' ? u.k0.motor : EQ.motores(u.k0)[+v].motor }); pinta(u); return; }
  if (k === 'n') { const i = +u.q.sel.slice(5) - 1; u.cam = { ...u.cam, extra: u.cam.extra.map((q, j) => (j === i ? { ...q, n: e.value.trim() } : q)) }; toca(u); return; }
  if (['talla', 'kv', 'mg', 'ma'].includes(k)) { const w = $('.sm-eq', u.el), g = (i) => $(`[data-k="${i}"]`, w).value.trim(), m = { talla: g('talla').replace(/\D/g, ''), kv: lee(g('kv')) || 0 }, G = lee(g('mg')), A = lee(g('ma')); if (G > 0) m.g = G; if (A > 0) m.a = A; const falta = !m.kv || (!m.talla && !m.g), ok = !falta && EQ.aMano(m); tx($('.sq-nota', e.closest('section')), falta ? T('mano_falta') : ok ? '' : T('mano_no')); if (ok) ponKit(u, { motor: m }); return; }
  valor(u, k, lee(e.value));
}
const alta = (s) => (s && s.dataset ? s : null);
export function engancha(u, w, H) {
  w.addEventListener('change', (e) => { const t = alta(e.target); if (!t || !t.dataset.k) return; cambiaCampo(u, t); if (u.f === 'vuela') t.blur(); });      // en vuelo, las teclas vuelven al avión
  w.addEventListener('focusin', (e) => { const r = e.target.dataset && e.target.dataset.r; if (r && u.q.sel !== r) { u.q.sel = r; pon(u); } if (e.target.dataset && e.target.dataset.k && e.target.select) e.target.select(); });
  w.addEventListener('input', (e) => { if (e.target.dataset.r) mueve(u, e.target.dataset.r, +e.target.value); });
  // − y +: un toque, un paso; dejándolo apretado, sigue
  let t = 0; const para = () => { clearTimeout(t); t = 0; }, da = (b) => { const k = b.dataset.q, i = $(`[data-k="${k}"]`, w), v = lee(i.value) ?? 0, p = k === 'mah' ? (v + +b.dataset.s < 1000 ? 50 : v < 3000 ? 100 : 500) : k === 'x' ? 1 : LIM[k][2], s = +b.dataset.s; if (D.activeElement === i) i.blur(); valor(u, k, k === 'x' ? v + s : s > 0 ? Math.floor(v / p + 1e-6) * p + p : Math.ceil(v / p - 1e-6) * p - p); };
  w.addEventListener('pointerdown', (e) => {
    const b = e.target.closest('[data-q]'); if (b) { e.preventDefault(); para(); da(b); const sig = (ms) => { t = setTimeout(() => { if (!b.isConnected) return; da(b); sig(b.dataset.q === 'x' ? 35 : 110); }, ms); }; sig(420); return; }
    const h = e.target.closest('[data-h]'); if (!h || !u.g || e.button > 0) return; e.preventDefault(); if (D.activeElement && w.contains(D.activeElement)) D.activeElement.blur(); const id = h.dataset.h, p = ahora(u, id); if (!p) return; u.q.sel = id; u.arr = { id, x: p.x, px: e.clientX, pid: e.pointerId }; w.classList.add('arr'); try { h.setPointerCapture(e.pointerId); } catch { /* ya soltó */ } pon(u);
  });
  w.addEventListener('click', (e) => { const b = e.target.closest('[data-q]'); if (b && !e.detail) da(b); if (e.target.closest('.ch')) e.preventDefault(); const g = e.target.closest('[data-t]'); if (g && g !== w) { u.q.t = g.dataset.t; pinta(u); $('.sq-todo', w).scrollTop = 0; return; } const s = e.target.closest('[data-hel]'); const z = e.target.closest('[data-mat]'); if (z && !z.disabled) { ponMaterial(u, z.dataset.mat); if (e.detail) z.blur(); return; } if (s) { const [Dh, P] = s.dataset.hel.split(',').map(Number); ponKit(u, { D: Dh, P }); if (e.detail) s.blur(); } });
  w.addEventListener('pointermove', (e) => { const a = u.arr; if (!a || a.pid !== e.pointerId) return; mueve(u, a.id, clamp(Math.round((a.x + (e.clientX - a.px) / u.g.s) * 10) / 10, u.g.lo, u.g.hi)); });
  const fin = (e) => { para(); if (!u.arr || u.arr.pid !== e.pointerId) return; u.arr = null; w.classList.remove('arr'); pon(u); }; for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) w.addEventListener(n, fin); w.addEventListener('contextmenu', (e) => { if (e.target.closest('[data-h],[data-q]')) e.preventDefault(); });
  new ResizeObserver(() => { const q = $('.sq-dib', w); if (!w.hidden && q && u.g && Math.abs(q.clientWidth - u.g.W) > 1 && !u.arr) { dibujo(u, w); pon(u); } }).observe(w); u.H = H;
}
/* flechas con Mayús: de 10 en 10 (sin Mayús lo hace solo el propio control, de 1 en 1) */
export function tecla(u, e) { const r = e.target.dataset && e.target.dataset.r; if (!r || !e.shiftKey || !/^Arrow/.test(e.key)) return false; if (e.type === 'keydown') { const p = ahora(u, r); if (p) mueve(u, r, clamp(Math.round(p.x) + (/Right|Up/.test(e.key) ? 10 : -10), u.g.lo, u.g.hi)); } return true; }
export function accion(u, a) {
  if (a === 'eq-anade') { const L = (u.cam || {}).extra || [], n = L.length + 1; u.cam = { ...(u.cam || {}), extra: [...L, { g: 50, x: Math.round(u.Mo.cg[0]), n: L.length ? `${T('p_extra')} ${n}` : T('p_camara') }] }; u.q.sel = 'extra' + n; toca(u); u.repinta = true; }
  else if (a === 'eq-quita') { const i = +u.q.sel.slice(5) - 1, c = { ...u.cam, extra: u.cam.extra.filter((_, j) => j !== i) }; if (!c.extra.length) delete c.extra; u.cam = c; u.q.sel = 'bateria'; toca(u); u.repinta = true; }
  else if (a === 'eq-equilibra') { const q = conKit(u, kit(u)), c = u.cam || {}, solo = !u.k && !c.extra && !c.receptor && !c.variador && !(c.bateria && c.bateria.g != null) && (u.mat ? u.mat.xm : u.xm) == null; u.cam = solo ? {} : PS.equilibra(q.d, q.B, kit(u), u.cam || {}, { getAf: u.getAf }); if (!u.k) limpia(u); toca(u); u.repinta = true; }
  else if (a === 'eq-vuelve') { u.k = null; u.cam = {}; u.mat = null; u.espera = u.malo = ''; u.q = { sel: 'bateria', t: u.q.t }; toca(u); u.repinta = true; }
  else if (a === 'eq-pon') ponEnTaller(u); else if (a === 'eq-deshaz') deshaz(u); else return false; return true;
}

// ------------------------------------------------------------------ «Ponerlo en mi avión»
const sePone = (u) => !!u.k || !!(u.cam && u.cam.bateria) || !!(u.mat && u.mat.id !== 'abs'), quedan = (c, abs) => [abs ? 'ABS' : '', c.receptor || c.variador ? T('s_movido') : '', c.plomo ? T('s_plomo') : '', c.extra ? T('s_extra') : ''].filter(Boolean).join(', ');
/* con otro equipo, el taller volvería a calcular solo las medidas que lleva en automático (corre el ala, cambia la cola) y ya no sería el avión que se voló: ésas pasan a «puestas a mano», que es
   lo mismo que hace el taller cuando la persona toca una medida. true si hubo que fijar alguna */
function fija(d, getAf) {
  if (!assistOf(d) || !d.assist.auto) return false; let hubo = false; for (let n = 0; n < 6; n++) { const G = [...new Set(applyAuto(clon(d), { getAf }).map((p) => groupOfPath(d, p)))].filter((g) => g && !['mass', 'cuts', 'power'].includes(g) && d.assist.auto[g] !== false); if (!G.length) break; for (const g of G) d.assist.auto[g] = false; hubo = true; } return hubo;
}
/* con otro material, el taller cuenta con otro peso y elegiría otro motor o batería: si es así, se deja escrito el que se voló, como «Lo que ya tengo». true si hizo falta */
function fijaEquipo(d, k, getAf) {
  if (!k || !k.fab || !assistOf(d)) return false; const e = clon(d); for (let n = 0; n < 4 && applyAuto(e, { getAf }).length; n++); const q = EQ.equipo(e), de = (z) => { const G = z && EQ.grupo(z); return G && JSON.stringify([z.s, z.mah, z.D, G.edf, G.kv, Math.round(G.g.motor), G.g.esc]); }; if (de(q) === de(k)) return false;
  const f = k.fab, b = f.bat, old = (d.assist || {}).mio || {}, m = EQ.motorK(k); d.assist = { ...(d.assist || {}), mio: { ...old, b: [b.s, b.mah, b.g, b.w, b.h, b.len], e: f.esc, ...(f.edf ? { edf: f.edf } : { m: old.m || [k.motor.g, Math.round(k.motor.dice || k.motor.W), m.kv, k.motor.talla || ''], p: old.p || [k.D, k.P] }), own: Array.isArray(old.own) ? old.own : [] } }; return true;
}
/* el equipo, como en «Lo que ya tengo» (assist.mio); la batería, como cuando se arrastra en el taller (balanceLab). Un solo paso para deshacer */
async function ponEnTaller(u) {
  const P = window.plane, k = kit(u), c = u.cam || {}, b = ahora(u, 'bateria'), d0 = P.design(); let d = u.k ? EQ.conEquipo(d0, u.k) : d0; if (d === d0) d = clon(d0); const mat = u.mat, abs = !!mat && mat.id === 'abs';
  if (mat && !abs) for (const q of ['build', 'print', 'foam', 'balsa']) if (mat.d[q] !== undefined) d[q] = clon(mat.d[q]); const como = methodOf(d);
  if (b && c.bateria && c.bateria.g != null && k) { const g = Math.round(b.g / b.cuantos * 10) / 10, m = d.assist && d.assist.mio, p = EQ.grupo(k).bat; d.assist = { ...(d.assist || {}), mio: { ...(m || {}), b: m && m.b ? [...m.b.slice(0, 2), g, ...m.b.slice(3)] : [k.s, k.mah, g, p.w, p.h, p.len] } }; if (isFW(d)) d.mass.battery_g = b.g; }
  const mismo = !!mat && !abs && !u.k && fijaEquipo(d, u.k0, u.getAf), fijas = fija(d, u.getAf); if (b && (c.bateria || u.k)) { d.balanceLab = { ...(d.balanceLab || {}), battery: { x: Math.round(clamp(b.x, b.min, b.max) * 10) / 10 } }; firmar(d, como); }
  const antes = { k: u.k, cam: u.cam, mat: mat && mat.id }, resto = { ...c }; delete resto.bateria; if (u.k && resto.plomo) { const z = conKit(u, u.k0), l = PS.lista(z.d, z.B, u.k0, { getAf: u.getAf }).find((q) => q.id === 'plomo'); if (l && Math.abs(l.g - resto.plomo.g) < 0.5 && Math.abs(l.x - resto.plomo.x) < 0.5) delete resto.plomo; }
  if (mat && resto.plomo) { const z = conKit(u, k), l = PS.lista(z.d, z.B, k, { getAf: u.getAf }).find((q) => q.id === 'plomo'); if (l && Math.abs(l.g - resto.plomo.g) < 2 && (l.g < 0.5 || Math.abs(l.x - resto.plomo.x) < 5)) delete resto.plomo; }      // el plomo que ya llevaba: lo vuelve a contar el taller
  const fuera = (u.r.avisos || []).some((x) => x.id === 'fuera' && x.que === 'bateria'), s = quedan(resto, abs); P.load(d); await u.H.recarga({ k: null, cam: resto, mat: abs ? 'abs' : null }); u.puesto = { t: [T('puesto'), mismo ? T('puesto_todo') : fijas ? T('puesto_fijo') : '', fuera ? T('puesto_cabe') : '', s ? T('solosim', s) : ''].filter(Boolean).join(' '), antes }; pon(u); const m = $('.sq-puesto', u.el); if (m) m.scrollIntoView({ block: 'nearest' });
}
async function deshaz(u) { const a = u.puesto && u.puesto.antes; if (!a) return; window.plane.undo(); await u.H.recarga(a); u.puesto = null; pon(u); }
export const taller = (u) => movidos(u.d0, metodo()).bat;
