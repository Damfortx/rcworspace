// «Lo que ya tengo», con el avión ya en el taller: qué sale al servidor, dónde va la batería en balsa, qué comprar y avisar si a otro tamaño su equipo ya no le va. Baja sólo si el avión lleva equipo propio (tengostart.js).
import { enCompras } from './tengo_mio.js?v=1';
import { ICONOS } from './icons.js?v=1';
let A = null, T = null; const $ = (q) => document.querySelector(q); const LS = 'mech3d.tengo', NO = LS + '.no', lang = () => A.lang(), json = (k) => A.json(k), guarda = { pon: (k, v) => A.guarda.pon(k, v) }, avisa = (...a) => A.avisa(...a);
const MAL = {
  es: { empuje: 'Así tu motor se queda corto.', quema: 'Así quemaría tu motor.', bat: 'Así tu batería no da tanta corriente.', cabe: 'Así tu batería no cabe.', rato: 'Así volaría muy poco.', pesado: 'Así sale muy pesado para tu equipo.', plomo: 'Así pide demasiado plomo.', motores: 'Así lleva más motores de los que tienes.', otro: 'Así tu equipo no le va.', cambio: 'Así hay que cambiar algo de tu equipo.' },
  en: { empuje: 'Like this your motor is too weak.', quema: 'Like this it would burn your motor.', bat: 'Like this your battery can’t give enough current.', cabe: 'Like this your battery doesn’t fit.', rato: 'Like this it would fly for too little time.', pesado: 'Like this it’s too heavy for your gear.', plomo: 'Like this it needs too much lead.', motores: 'Like this it needs more motors than you have.', otro: 'Like this your gear doesn’t suit it.', cambio: 'Like this part of your gear has to change.' },
}, FIN = { es: 'Ahora lleva el equipo recomendado.', en: 'It now has the recommended gear.' };

/* lo que recibe el servidor: las medidas y el peso total, que hacen falta para que aguante; de cada cosa, el peso recomendado, y "mio": 1 */
function tapa(o, d) {
  if (!o || typeof o !== 'object') return; if (Array.isArray(o)) { o.forEach((x) => tapa(x, d)); return; }
  const m = o.assist && o.assist.mio, r = m ? A.limpio(o) : !o.assist && d && o.mass ? A.limpio(d) : null; if (!r) { for (const k in o) tapa(o[k], d); return; }      // (algunas consultas mandan el avión sin su tipo, pero con sus pesos)
  if (m) o.assist.mio = 1; if (o.mass) for (const k of A.COSAS) if (k in o.mass) { if (r.mass && k in r.mass) o.mass[k] = r.mass[k]; else delete o.mass[k]; }
}
export function tapado(t) {
  let b = ''; try { const o = JSON.parse(t); tapa(o, A.vivo()); b = JSON.stringify(o); } catch { /* */ }
  return !b || b.includes('"mio":{') ? t.replace(/"mio":\{[^{}]*\}/g, '"mio":1') : b;
}
/* balsa calculada por el servidor, que no sabe qué equipo es: aquí se le pone el de verdad y se vuelve a buscar el sitio de la batería (la cuenta de sum_up, mech3d/balsa_mass.py) */
export function pesa(j, d) {
  const m = d && d.assist && d.assist.mio, s = j && j.summary, c = s && s.cg, o = c && c.own; if (!m || !Array.isArray(m.b) || !(m.b[2] > 0) || !o) return j;
  const mm = m.p ? Math.round(m.p[0] * 25.4) : 0, L = s.mass_items.filter((q) => q.name !== 'Batería' && q.name !== 'Plomo').map((q) => ({ ...q, g: /^Motor/.test(q.name) && m.m ? m.m[0] + Math.round(0.00025 * mm * mm + 2) : /^Variador/.test(q.name) && m.e ? m.e[1] : /^Servos/.test(q.name) && m.s && o.sg ? q.g * m.s[1] / o.sg : q.g }));
  const g = m.b[2], M = L.reduce((a, q) => a + q.g, 0), Mx = L.reduce((a, q) => a + q.g * q.x, 0); let x = (c.x * (M + g) - Mx) / g, lead = 0; const fuera = x < o.bay[0] ? -1 : x > o.bay[1] ? 1 : 0;
  if (fuera) { x = o.bay[fuera < 0 ? 0 : 1]; const xp = fuera < 0 ? c.nose_cut + 5 : o.x1 - 10; lead = (c.x * (M + g) - Mx - g * x) / (xp - c.x); L.push({ name: 'Plomo', g: lead, x: xp, kind: 'equipo' }); }
  L.push({ name: 'Batería', g, x, kind: 'equipo' }); const r = (v) => Math.round(v * 10) / 10;
  return { ...j, summary: { ...s, mass_items: L.map((q) => ({ ...q, g: r(q.g), x: r(q.x) })), mass_total_g: r(M + g + lead), cg: { ...c, battery_x: r(x), battery_from_firewall: r(x - o.fw), lead_g: r(lead), lead_at: lead ? (fuera < 0 ? 'morro' : 'cola') : '' } } };
}

/* «Qué comprar»: lo suyo sale marcado. Si le quita la marca, vuelve a la lista como lo que falta, con su medida */
export const compra = (P, L, l) => { const d = P && P.design && P.design(), m = d && d.assist && d.assist.mio, no = json(NO) || []; if (!m || !no.length) return enCompras(P, L, l); const q = { ...d, assist: { ...d.assist, mio: { ...m, own: (m.own || []).filter((k) => !no.includes(k)), ...(m.m && !m.fn && no.includes('motor') ? { fn: `${m.m[3]} ${m.m[2]}KV` } : {}) } } }; return enCompras({ design: () => q }, L, l); };
document.addEventListener('change', (e) => { const b = e.target.closest && e.target.closest('[data-shop=have]'), d = b && window.plane && window.plane.live && window.plane.live(), m = d && d.assist && d.assist.mio; if (!m) return; const k = b.dataset.v === 'edf' ? 'motor' : b.dataset.v; if ((m.own || []).includes(k)) guarda.pon(NO, JSON.stringify((json(NO) || []).filter((x) => x !== k).concat(b.checked ? [] : [k]))); }, true);

/* Si en el taller se cambia el tamaño, el material o el plástico, el equipo se vuelve a mirar: lo que no es suyo se ajusta (otra hélice…) y, si ya no sale, se dice */
/* Los cambios que pidió su equipo: assist.mio.r = [[k, valor, el de antes, título, title, g]…]. Van con el equipo, así que ni salen en los enlaces ni hacia el servidor (sinMio, tapado).
   tengo_receta.js los pone; para deshacer uno se pone el valor de antes en el avión tal como esté: lo que la persona haya tocado después se queda */
const ICO = Object.fromEntries(['bateria', 'aviso', 'deshacer'].map((k) => [k, `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONOS[k]}"/></svg>`])); let RE = null, AF = null; const receta = () => { const d = A.vivo(), r = d && d.assist.mio.r; return Array.isArray(r) ? r.filter((q) => Array.isArray(q) && typeof q[0] === 'string') : []; };
const txt = (x) => String(x ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`), cm = (mm) => (lang() === 'es' ? `${Math.round(mm / 10)} cm` : `${Math.round(mm / 10)} cm (${Math.round(mm / 25.4)} in)`), nombre = ([k, v, , es, en]) => (k === 'span' ? cm(v) : lang() === 'es' ? es : en || es) || k;
/* los perfiles del avión, ya bajados: con ellos salen las mismas medidas que en la página */
async function perfiles(d) {
  AF = AF || (await import('./picker.js?v=2')).createAfStore(); for (const k of ['wing', 'wing2', 'wing3', 'htail', 'vtail']) if (d[k]) for (const n of ['airfoil', 'tip_airfoil']) if (d[k][n]) AF.res(d[k][n]); for (let i = 0; i < 40 && AF.pending(); i++) await new Promise((r) => setTimeout(r, 75)); return { getAf: (id) => AF.res(id) };
}
async function cambia(L, quedan) {
  RE = RE || await import('./tengo_receta.js?v=1'); const P = window.plane, id = P.live().assist.type, ctx = await perfiles(P.live()), d = P.design(); if (!d.assist || d.assist.type !== id || !d.assist.mio) return false;      // (entretanto abrió otro)
  const n = RE.aplicaReceta(d, L.map(([k, v]) => ({ k, v })), ctx); if (quedan.length) n.assist.mio = { ...n.assist.mio, r: quedan }; else if (n.assist.mio) delete n.assist.mio.r;
  olvida(); P.load(n); const m = L.find((q) => q[0] === 'make'); if (m && m[1] !== P.method()) { if (m[1] === 'balsa') P.balsa.pick(); else P.method(m[1]); } pinta(); return true;
}
export async function adapta(r) {
  if (!await cambia(r, r)) return; const x = r.map((q, i) => (i ? nombre(q).replace(/^[A-ZÁÉÍÓÚÑ](?=[a-záéíóúñ])/, (c) => c.toLowerCase()) : nombre(q))); avisa(txt(T[lang()].puesto(x.join(' · '))), `<button type="button" data-tengo="des">${T[lang()].des}</button>`, 12000, '');
}
/* k: ese cambio; sin k, todos, del último al primero */
export async function deshace(k) {
  const R = receta(), q = k ? R.filter((x) => x[0] === k) : [...R].reverse(); if (!q.length) return; document.querySelectorAll('#toasts [data-tengo^=des]').forEach((b) => b.closest('.toast').remove());
  await cambia(q.map((x) => [x[0], x[2]]), k ? R.filter((x) => x[0] !== k) : []); revisa();
}
export function cambios() {
  const R = receta(), t = T[lang()], d = A.vivo(); if (!R.length) return ''; const sp = Math.round(d.wing.span);
  return `<div class="tg-cb"><small>${t.cambios}</small>${R.map((q) => { const n = txt(nombre(q[0] === 'span' ? ['span', sp, ...q.slice(2)] : q)); return `<button type="button" data-tengo="des1" data-k="${txt(q[0])}" aria-label="${t.des}: ${n}">${n}${ICO.deshacer}</button>`; }).join('')}${R.length > 1 ? `<button type="button" data-tengo="des">${t.desT}</button>` : ''}</div>`;
}
/* en Avanzado no está «Tu avión»: lo mismo, plegado, encima de los pasos */
function pinta() {
  const c = $('#step-body'); let b = $('#tg-av'); if (!b && c && A.vivo()) c.before(b = Object.assign(document.createElement('details'), { id: 'tg-av', translate: false })); if (!b) return; b.setAttribute('data-no-i18n', '');
  const f = A.fila(), n = receta().length, h = f && `<summary>${ICO.bateria}<span>${T[lang()].fila}${n ? ` · ${T[lang()].nc(n)}` : ''}</span>${mal ? ICO.aviso : ''}</summary>${f}`; if (b.dataset.h !== h) { b.dataset.h = h; b.innerHTML = h; if (mal) b.open = true; }
}

let visto = '', base = '', vigila = 0, mal = null, C = null;
export function revisa() {
  const P = window.plane, d = P && P.live && P.live(), a = d && d.assist, m = a && a.mio, todo = m && json(LS), yo = todo && [todo, ...(Array.isArray(todo.otros) ? todo.otros : []).map((x) => ({ ...todo, ...x }))].find((q) => q.motor && (q.motor.edf ? m.edf && +q.motor.edf === m.edf[0] : m.m && +q.motor.kv === m.m[2])) || todo; if (!m || !yo) { mal = null; visto = base = ''; return; }
  const R = receta(), { r: _r, ...m0 } = m, make = P.method(), fil = (d.print || {}).material === 'lwpla' ? 'lw' : 'pla', b = [a.type, Math.round(d.wing.span), make, fil].join('|'), k = b + JSON.stringify(m) + JSON.stringify(yo); if (k === visto) return; visto = k; clearTimeout(vigila);
  vigila = setTimeout(async () => {
    try {
      C = C || await import('./tengo_calc.js?v=1'); if (visto !== k) return; const span = Math.round(d.wing.span), r = C.calcula({ ...yo, fil }, { ids: [a.type], span, make, receta: R.filter((q) => q[0] !== 'span' || Math.abs(q[2] - span) > 5).map(([k, v]) => ({ k, v: k === 'span' ? span : v })) })[0], v = r.st === 'no' ? null : C.paraDiseno(r, yo), own = (o) => (o.own || []).filter((x) => x === 'motor' || x === 'batt');
      const suyo = (yo.motor || (yo.bat || []).length) && (!v || !m.m || !v.m || !own(m).includes('motor') || m.m[2] === v.m[2] && m.m[3] === v.m[3]); const antes = JSON.stringify(mal); mal = null;
      if (suyo) { if (!v) mal = MAL.es[r.why] ? r.why : 'otro'; else if (Math.abs(r.span - span) > 10) mal = 'otro'; else if (own(m).some((x) => !own(v).includes(x))) mal = 'cambio'; else if (base && base !== b && JSON.stringify(v) !== JSON.stringify(m0)) { P.set('assist.mio', R.length ? { ...v, r: R } : v); visto = ''; } }
      base = b; if (JSON.stringify(mal) !== antes) { document.querySelectorAll('.tg-fila').forEach((e) => { e.outerHTML = A.fila(); }); pinta(); if (mal && !$('.tg-fila')) avisa(MAL[lang()][mal], `<button type="button" data-tengo="1">${T[lang()].cambia}</button>`); }
    } catch (e) { console.warn('tengo', e); }
  }, 350);
}
export const aviso = () => (mal ? MAL[lang()][mal] : ''), olvida = () => { mal = null; visto = base = ''; };
export const quita = () => { olvida(); window.plane.set('assist.mio', null); delete window.plane.live().assist.mio; pinta(); avisa(FIN[lang()]); };
export function monta(a) { if (A) return; A = a; T = a.T; addEventListener('mech3d-lang', pinta); setTimeout(pinta, 0); for (const e of ['pointerup', 'keyup', 'change']) addEventListener(e, () => { setTimeout(() => { if (A.vivo()) revisa(); pinta(); }, 600); }, true); }
