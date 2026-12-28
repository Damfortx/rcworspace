// Taller de aviones RC — entrada a «Fuerza del ala»: un botón en Avanzado (Datos de vuelo) y un enlace pequeño en Simple (Tu avión).
// Sólo pone los dos botones; lo demás (estilos, fuerza_ui.js, el cálculo y su worker) se baja la primera vez que alguien lo abre.
import { ic } from './icons.js?v=1';
const D = document, $ = (q, r = D) => r.querySelector(q);
const es = () => (window.i18n && window.i18n.lang ? window.i18n.lang() : D.documentElement.lang) === 'es', name = () => (es() ? 'Fuerza del ala' : 'Wing lift');
let busy = false;
async function open(from) {
  if (busy) return; busy = true;
  try { const m = await import('./fuerza_ui.js?v=4'); await m.open(window.plane, from); } catch (e) { console.error(e); const t = D.createElement('div'); t.className = 'toast err'; t.setAttribute('data-no-i18n', ''); t.textContent = es() ? 'No se pudo calcular la fuerza del ala. Recarga la página.' : "Couldn't calculate the wing lift. Reload the page."; const box = $('#toasts'); if (box) { box.append(t); setTimeout(() => t.remove(), 6000); } } finally { busy = false; }
}
const make = (cls, html, css) => { const b = D.createElement('button'); b.type = 'button'; b.className = cls; b.dataset.fz = ''; b.setAttribute('data-no-i18n', ''); b.innerHTML = html; b.style.cssText = css; b.onclick = () => open(b); return b; };
function full() { const st = $('#right #stats'); if (st && !$('#right [data-fz]')) st.before(make('fz-full', `${ic('fuerza')}<span style="flex:1">${name()}</span><small>beta</small>`, 'display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;margin:0 0 8px;padding:8px 10px;text-align:left')); }
function simple() { const box = $('#simple'), size = box && $('#s-span', box); if (!size || $('[data-fz]', box)) return; const sec = (box.querySelector('.ptiles,.pfw') || size).closest('.s-sec'); if (sec) sec.append(make('s-link', name(), 'min-height:44px;font-size:14px')); }
const start = () => {
  full(); const box = $('#simple');
  if (!box) { if ((start.n = (start.n || 0) + 1) < 600) setTimeout(start, 100); return; }
  simple(); new MutationObserver(simple).observe(box, { childList: true });            // (el panel de Simple se vuelve a escribir entero cada vez que cambia algo)
};
start();
addEventListener('mech3d-lang', () => D.querySelectorAll('[data-fz]').forEach((b) => { (b.querySelector('span') || b).textContent = name(); }));
window.fuerza = { open: () => open(null), state: () => import('./fuerza_ui.js?v=4').then((m) => m.state()) };
