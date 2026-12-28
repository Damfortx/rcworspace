// Moderar la comunidad (/stats/comunidad, app/shared.py). Sólo para quien lleva la web: usa la clave del panel /stats, guardada en este navegador.
// Todo lo que escribió la gente entra con textContent; la silueta sale del diseño que el servidor ya limpió.
import { fillDefaults } from './geom.js?v=3';
import { nacaCode, naca4, resample } from './airfoil.js?v=2';
import { silhouetteSvg } from './bodygeo.js?v=1';

const $ = (s) => document.querySelector(s), K = 'mech3d.stats.key', API = '/api/plane/shared/admin', nf = new Intl.NumberFormat('es');
const mk = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
let key = ''; try { key = localStorage.getItem(K) || ''; } catch { /* sin memoria */ }
const TABS = [['review', 'Por revisar'], ['live', 'Visibles'], ['hidden', 'Ocultos'], ['trash', 'Papelera']];
const STATE = { idea: 'Idea', making: 'Lo está haciendo', done: 'Hecho', flew: 'Ya voló' }, METHOD = { print3d: 'Impresora 3D', foamboard: 'Foamboard', balsa: 'Balsa' };
const WHY = { rude: 'grosero', spam: 'publicidad', other: 'no es un avión' };
const NONE = { review: 'Nada por revisar.', live: 'Todavía no hay aviones publicados.', hidden: 'No hay ninguno oculto.', trash: 'La papelera está vacía.' };
let tab = 'review', page = 0, turn = 0;

const foils = new Map(), foil = (id) => { const c = nacaCode(id, true) || '2412'; if (!foils.has(c)) foils.set(c, resample(naca4(c))); return foils.get(c); };
function picture(box, design) {
  try { box.innerHTML = silhouetteSvg(fillDefaults(design), foil, { view: 'top' }); } catch { box.textContent = '—'; }
}
const say = (t) => { $('#msg').textContent = t || ''; };
async function call(opt = {}, q = '') {
  let r; try { r = await fetch(API + q, { cache: 'no-store', ...opt, headers: { Authorization: 'Bearer ' + key, 'Content-Type': 'application/json', 'X-Lang': 'es' } }); } catch { say('Sin conexión. Prueba otra vez.'); return null; }
  if (r.status === 401) { location.href = '/stats'; return null; }
  if (!r.ok) { say(r.status === 429 ? 'Demasiados intentos. Espera un minuto.' : (await r.json().catch(() => ({}))).detail || 'El servidor no contesta. Prueba en un momento.'); return null; }
  return r.json();
}
async function act(b, id, what) {
  const row = b.closest('.it'); row.querySelectorAll('button').forEach((x) => { x.disabled = true; });
  if (await call({ method: 'POST', body: JSON.stringify({ id, do: what }) })) { page = 0; await load(); say({ hide: 'Oculto.', delete: 'En la papelera: se puede restaurar durante 30 días.', restore: 'Ya está visible.' }[what]); }
  else row.querySelectorAll('button').forEach((x) => { x.disabled = false; });
}
function row(it) {
  const e = mk('div', 'it'), pic = mk('div', 'pic'), txt = mk('div'), acts = mk('div', 'act'), n = Object.values(it.reports).reduce((a, b) => a + b, 0);
  txt.append(mk('b', '', it.name), mk('span', 'sub', `${it.nick || 'Anónimo'} · ${it.at} · ${METHOD[it.method] || it.method} · ${Math.round(it.span / 10)} cm · ${STATE[it.state] || it.state}`), mk('span', 'sub', `${nf.format(it.opens)} ${it.opens === 1 ? 'apertura' : 'aperturas'} · me gusta: ${nf.format(it.likes)}`));
  if (it.status === 'waiting') txt.append(mk('span', 'why', 'Espera tu aprobación'));
  if (it.status === 'hidden') txt.append(mk('span', 'why', it.why === 'reports' ? 'Se ocultó solo por los avisos' : 'Lo ocultaste tú'));
  if (n) txt.append(mk('span', 'why', `${n} ${n === 1 ? 'aviso' : 'avisos'}: ` + Object.entries(it.reports).map(([k, v]) => `${WHY[k]} ${v}`).join(', ')));
  const add = (t, what, c) => { const b = mk('button', c, t); b.type = 'button'; b.onclick = () => act(b, it.id, what); acts.append(b); };
  if (it.status === 'live') { const a = mk('a', 'b', 'Abrir'); a.href = '/p/' + it.id; a.target = '_blank'; a.rel = 'noopener'; acts.append(a); if (n) add('Está bien', 'restore'); add('Ocultar', 'hide'); }
  else add(it.status === 'waiting' ? 'Aprobar' : 'Restaurar', 'restore');
  if (it.status === 'waiting') add('Ocultar', 'hide');
  if (it.status !== 'deleted') add('Borrar', 'delete', 'red');
  e.append(pic, txt, acts); setTimeout(() => picture(pic, it.design)); return e;
}
async function load() {
  const me = ++turn, j = await call({}, `?show=${tab}&page=${page}`); if (!j || me !== turn) return;
  $('#n').textContent = `${nf.format(j.used)} de ${nf.format(j.max)} aviones` + (j.used >= j.max * 0.8 ? ' · queda poco sitio' : '') + (j.approve ? ' · lo nuevo espera tu aprobación' : '');
  $('#tabs').replaceChildren(...TABS.map(([k, t]) => { const b = mk('button', '', `${t} (${nf.format(j.counts[k])})`); b.type = 'button'; b.setAttribute('aria-pressed', String(k === tab)); b.onclick = () => { tab = k; page = 0; say(''); load(); }; return b; }));
  const L = j.items.map(row); if (page) $('#list').append(...L); else $('#list').replaceChildren(...(L.length ? L : [mk('p', 'sub', NONE[tab])]));
  const more = mk('button', '', 'Ver más'); more.type = 'button'; more.onclick = () => { page++; more.disabled = true; load(); }; $('#more').replaceChildren(...(j.more ? [more] : []));
}
if (key) load(); else location.href = '/stats';
