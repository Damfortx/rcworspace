// Taller de aviones RC — «Para hilo caliente»: una descarga más junto a las otras (Simple: Hacerlo; Avanzado: Imprimir, Planos y Planchas) y el enlace a Wirepath.
// Sólo pone los dos botones. La geometría y el ZIP (hilo_geo.js, hilo_zip.js) se bajan al tocarlo y se calculan en este navegador: el servidor no hace nada.
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { download } from './ui.js?v=1';
const D = document, $ = (q, r = D) => r.querySelector(q), WIREPATH = 'https://hot-wire-cnc-toolpath-studio.replit.app/app';
const es = () => (window.i18n && window.i18n.lang ? window.i18n.lang() : D.documentElement.lang) === 'es', T = (a, b) => (es() ? a : b);
let busy = false, fin = null;
const cara = () => `${busy ? '<span class="spin sm"></span>' : ic('bajar')}<span>${T('Para hilo caliente', 'For hot wire')}</span>`;
const ayuda = () => T('Alas, cola y cuerpo macizos en STL, con los agujeros de los tubos, contornos en DXF y una guía. Para cortar en icopor o XPS.', 'Solid wings, tail and body as STL, with the tube holes, outlines as DXF, and a guide. For cutting EPS or XPS foam.');
function caja() {
  const e = D.createElement('div'); e.className = 'hilo'; e.setAttribute('data-no-i18n', ''); e.setAttribute('translate', 'no'); e.style.cssText = 'display:flex;gap:8px;margin-top:8px'; pinta(e); return e;
}
function pinta(e) {
  e.innerHTML = `<button type="button" class="u-b u-l" data-hilo style="flex:1 1 auto;min-width:0;min-height:44px"${tip(ayuda())}${busy ? ' disabled' : ''}>${cara()}</button><a class="u-b u-l" data-wirepath href="${WIREPATH}" target="_blank" rel="noopener noreferrer" style="flex:0 0 auto;min-height:44px" data-tip="${T('Abre la app que corta', 'Opens the cutting app')}"><span>Wirepath</span>${ic('externo', 's')}</a>`;
  $('[data-hilo]', e).onclick = baja;
}
const todos = () => D.querySelectorAll('.hilo').forEach(pinta);
function avisa(t, k) { const c = $('#toasts'); if (!c) return; const e = D.createElement('div'); e.className = `toast ${k}`; e.setAttribute('data-no-i18n', ''); e.setAttribute('role', 'status'); e.textContent = t; c.append(e); setTimeout(() => e.remove(), 7000); }
export async function baja() {
  if (busy) return; const P = window.plane; if (!P || !P.ready || !P.ready()) { avisa(T('Espera a que cargue el avión.', 'Wait for the airplane to load.'), 'warn'); return; }
  busy = true; fin = null; todos();
  try {
    const d = P.design(), m = await import('./hilo_zip.js?v=1');
    const r = await m.haz(d, es(), () => new Promise((ok) => setTimeout(ok))); download(r.blob, r.nombre); fin = { nombre: r.nombre, piezas: r.piezas, bytes: r.blob.size };
    avisa(T(`${r.piezas} piezas. Empieza por la guía del ZIP.`, `${r.piezas} parts. Start with the guide in the ZIP.`), 'ok');
  } catch (e) { console.error(e); fin = { error: String(e && e.message || e) }; avisa(T('No se pudo preparar este avión para hilo. No se descargó nada.', "Couldn't prepare this airplane for hot wire. Nothing was downloaded."), 'err'); } finally { busy = false; todos(); }
}
function pon() {
  const s = $('#simple .s-tabs [data-v="2"][aria-selected=true]') && $('#simple .s-body'); if (s && !$('.hilo', s)) s.append(caja());
  const b = $('#step-body'); if (!b) return; const x = $('[data-act="export"]', b), f = $('[data-fa="guide"]', b), w = $('[data-balbox="bf-get"]', b) || $('[data-balbox="bf-no"]', b);
  if (x && !$('.hilo', x.parentElement)) x.after(caja());
  if (f) { const r = f.closest('.btnrow'), z = r.parentElement; if (!$('.hilo', z)) { const l = [...z.querySelectorAll('.btnrow')].pop(); l.after(caja()); } }
  if (w && w.firstElementChild && !$('.hilo', w.parentElement)) w.after(caja());
}
/* desde el buscador: al paso donde se descarga, con lo que esté abierto encima ya cerrado (como libre() de indice.js) */
async function lleva() {
  const P = window.plane, B = D.body.classList; if (D.documentElement.classList.contains('sh-on') && window.shared) await window.shared.close();
  for (const [c, f] of [['trace-on', P.trace], ['fold-on', P.fold], ['radio-on', P.radio]]) if (B.contains(c) && f) f.close(); for (const d of D.querySelectorAll('dialog[open]')) d.close();
  if (P.simple.state().simple) P.simple.stage(2); else { P.stepId({ foamboard: 'foam-plans', balsa: 'balsa-files' }[P.method()] || 'print'); P.rail.step(); }
  for (let k = 0; k < 40; k++) { await new Promise((ok) => setTimeout(ok, 50)); const e = [...D.querySelectorAll('.hilo')].find((x) => x.getClientRects().length); if (e) return e; } return null;
}
let toca = 0; const mira = () => { if (!toca) { toca = 1; queueMicrotask(() => { toca = 0; pon(); }); } };
function arranca(k = 0) {
  const b = $('#step-body'); if (b) new MutationObserver(mira).observe(b, { childList: true, subtree: true }); pon();
  const s = () => { const e = $('#simple'); if (e) { new MutationObserver(mira).observe(e, { childList: true }); pon(); } else if (k++ < 600) setTimeout(s, 100); }; s();
}
arranca(); addEventListener('mech3d-lang', todos);
{ let k = 0; const f = () => { if (window.indice && window.indice.suma) window.indice.suma([{ id: 'hilo', i: 'cortar', crudo: 1, tf: () => T('Para hilo caliente', 'For hot wire'), h: '', s: 'hilo caliente cable cortar corte icopor espuma poliestireno eps xps cnc dxf stl wirepath hot wire foam cutter cut polystyrene styrofoam solid', ir: lleva, marca: ['#simple .hilo', '#step-body .hilo'] }]); else if (k++ < 100) setTimeout(f, 200); }; f(); }
window.hilo = { baja, estado: () => ({ busy, ...(fin || {}) }) };
