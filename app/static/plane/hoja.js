// Taller de aviones RC — hoja: la ventana de elegir algo (partes, vistas, menú de una pieza). En el computador, junto al botón o en el centro; en el teléfono sube desde abajo. Aspecto: .u-hoja en look.css.
//   const h = hoja({ id: 'partes', t: '¿Qué cuerpo lleva?', html: '<div class="u-tarj">…</div>', by: boton, w: 420, modal: true, close: () => {} });
//   Es un <dialog>: Esc, tocar fuera, la X y h.close() la cierran, y el foco vuelve al botón. modal:false = se puede seguir girando el avión con la hoja abierta (sólo en el computador; en el teléfono siempre es modal).
//   Abrir otra vez el mismo id cambia lo de dentro sin parpadear y conserva por dónde ibas.
import { ic } from './icons.js?v=1';
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]), phone = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)');
export function hoja({ id = 'hoja', t = '', html = '', by = null, w = 360, modal = true, cls = '', close = null }) {
  let d = document.getElementById(id), fresh = !d; const top = d && d.open ? d.querySelector('.u-hoja-c').scrollTop : 0;
  if (fresh) {
    d = document.createElement('dialog'); d.id = id;
    d.addEventListener('click', (e) => { if (e.target === d || e.target.closest('[data-cierra]')) d.close(); });
    d.addEventListener('close', () => { const f = d._close, b = d._by; d._close = d._by = null; if (b && b.isConnected) b.focus({ preventScroll: true }); if (f) f(); });
    d.addEventListener('keydown', (e) => { if (e.key === 'Escape' && d.open) { e.preventDefault(); d.close(); } if (!e.ctrlKey && !e.metaKey) e.stopPropagation(); });        // (las teclas sueltas del taller no se enteran; Ctrl+Z, Ctrl+Y y Ctrl+S, sí: aquí se cambian partes)
    document.body.append(d);
  }
  d._close = close; if (by) d._by = by; d.className = `u-hoja ${cls}`; d.setAttribute('aria-label', t || 'Opciones'); d.style.setProperty('--w', `${w}px`);
  d.innerHTML = `<div class="u-hoja-h"><h2>${esc(t)}</h2><button type="button" class="u-ib" data-cierra aria-label="Cerrar" data-tn="Cerrar">${ic('cerrar')}</button></div><div class="u-hoja-c">${html}</div>`;
  if (!d.open) { if (modal || phone.matches) d.showModal(); else d.show(); }
  const near = by && !phone.matches; d.classList.toggle('near', !!near); d.style.left = d.style.top = '';
  if (near) { const r = by.getBoundingClientRect(), W = d.offsetWidth, H = d.offsetHeight, x = r.left + W > innerWidth - 8 ? r.right - W : r.left, y = r.bottom + 6 + H > innerHeight - 8 ? r.top - H - 6 : r.bottom + 6; d.style.left = `${Math.max(8, Math.min(x, innerWidth - W - 8))}px`; d.style.top = `${Math.max(8, Math.min(y, innerHeight - H - 8))}px`; }
  d.querySelector('.u-hoja-c').scrollTop = top; if (fresh || !d.contains(document.activeElement)) { const f = d.querySelector('[aria-pressed=true],[aria-checked=true]') || d.querySelector('.u-hoja-c button,.u-hoja-c input') || d.querySelector('[data-cierra]'); if (f) f.focus({ preventScroll: true }); }
  return d;
}
