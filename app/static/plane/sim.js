// Taller de aviones RC — entrada al simulador: la pestaña «Simulador» junto a Taller y Comunidad (en el teléfono, en el menú del avión).
// Sólo pone la pestaña; el campo, la física y lo demás se bajan la primera vez que alguien lo abre. Sin comunidad (versión de casa) pone sus dos pestañas.
import { ic } from './icons.js?v=1';
import { T } from './sim_txt.js?v=1';
import { entraSola, sale } from './sim_pantalla.js?v=1';
import { trae, pantallaMando } from './sim_carga.js?v=1';
const D = document, H = D.documentElement, $ = (q, r = D) => r.querySelector(q), tel = matchMedia('(max-width:1000px)');
let S = null, cargando = null, mia = null, abierto = false;
/* #sim = el simulador; #sala=CODIGO = el simulador en la sala de unos amigos. Mientras se está en una sala, la dirección es la suya: recargar vuelve a ella y «atrás» sale */
const SITIO = /^#(sim$|sala=)/i, enSim = () => SITIO.test(location.hash), codigo = () => { const m = /^#sala=(.*)$/i.exec(location.hash); return m ? m[1] : null; }, dir = () => (S && S.direccion && S.direccion()) || '#sim';
const css = D.createElement('link'); css.rel = 'stylesheet'; css.href = new URL('./sim.css?v=1', import.meta.url); D.head.append(css);

const boton = () => { const b = D.createElement('button'); b.type = 'button'; b.dataset.tab = 'sim'; b.innerHTML = `${ic('emisora')}<span></span>`; b.onclick = (e) => { e.stopPropagation(); if (window.barra) window.barra.close(); entraSola(); abre(); }; return b; };
/* en el teléfono la pestaña queda dentro del menú, y nadie la encontraba: un botón «Volar» en la barra, siempre a la vista */
let volar = null;
function pintaVolar() {
  const m = $('#bar > .menu'); if (!m || !tel.matches || abierto || H.classList.contains('sh-on')) { if (volar) { volar.remove(); volar = null; } return; }
  if (!volar) { volar = D.createElement('button'); volar.type = 'button'; volar.id = 'sim-tel'; volar.setAttribute('data-no-i18n', ''); volar.setAttribute('translate', 'no'); volar.innerHTML = `${ic('avion')}<span></span>`; volar.onclick = (e) => { e.stopPropagation(); entraSola(); abre(); }; }
  if (m.nextElementSibling !== volar) m.after(volar); const s = $('span', volar); if (s.textContent !== T('tel')) { s.textContent = T('tel'); volar.setAttribute('aria-label', `${T('tel')}: ${T('tab')}`); }
}
function pinta() {
  pintaVolar();
  const nav = $('#sh-tabs'); if (nav && mia) { mia.remove(); mia = null; }
  if (nav) { let b = $('[data-tab=sim]', nav); if (!b) { b = boton(); const m = $('[data-tab=com]', nav); if (m) m.before(b); else nav.append(b); } }
  else if (!mia) { mia = D.createElement('nav'); mia.id = 'sim-tabs'; mia.setAttribute('data-no-i18n', ''); mia.setAttribute('translate', 'no'); const t = D.createElement('button'); t.type = 'button'; t.dataset.tab = 'taller'; t.innerHTML = '<span></span>'; t.onclick = () => cierra(); mia.append(t, boton()); }
  if (mia) { const enMenu = tel.matches, at = enMenu ? $('#m-mas') : $('#bar .logo'); if (at) { if (enMenu) { if (at.firstChild !== mia) at.prepend(mia); } else if (at.nextElementSibling !== mia) at.after(mia); } const x = $('[data-tab=taller]', mia); if ($('span', x).textContent !== T('taller')) $('span', x).textContent = T('taller'); }
  const w = nav || mia, b = $('[data-tab=sim]', w), s = $('span', b); if (s.textContent !== T('tab')) s.textContent = T('tab');
  const cur = nav ? H.classList.contains('sh-on') ? null : $('[data-tab=taller]', nav) : $('[data-tab=taller]', mia);
  const pon = (e, on) => { if (!e) return; if (on) { if (e.getAttribute('aria-current') !== 'page') e.setAttribute('aria-current', 'page'); } else if (e.hasAttribute('aria-current')) e.removeAttribute('aria-current'); };
  pon(b, abierto); if (cur) pon(cur, !abierto);
}
export async function abre() {
  if (abierto || cargando) return cargando; if (H.classList.contains('sh-on') && window.shared) await window.shared.close();
  cargando = (async () => { if (!(await trae())) { cierra(); setTimeout(aparta, 60); return; }      // (se fue antes de que llegara)
    for (let k = 0; !(window.plane && window.plane.ready && window.plane.ready()) && k < 400; k++) await new Promise((r) => setTimeout(r, 50));
    const m = await import('./sim_ui.js?v=1'); abierto = true; H.classList.add('sim-on'); pinta(); if (!enSim()) history.pushState({ sim: 1 }, '', '#sim'); S = m; await m.abre({ cierra, sala: codigo() });
  })().catch((e) => { console.error(e); cierra(); const t = D.createElement('div'); t.className = 'toast err'; t.setAttribute('data-no-i18n', ''); t.textContent = T('mal'); const c = $('#toasts'); if (c) { c.append(t); setTimeout(() => t.remove(), 7000); } }).finally(() => { cargando = null; });
  return cargando;
}
/* Quien llega por la dirección (#sim, #sim-mando, #sala=…) viene a volar: la pregunta «¿Cómo quieres trabajar?» se aparta hasta que entre al taller, y la galería de la primera visita no se pone delante.
   Quitar un <dialog> de la página lo saca de encima sin cerrarlo: la respuesta sigue pendiente y simple.js no se entera.
   La de tamaño y material (#s-start) sale al cerrarse la galería, así que puede salir en cualquier momento: se cierra, y al volver al taller se avisa otra vez de ese cierre: simple.js la abre, si aún toca, con el avión que haya entonces. */
let aparte = null, talla = null, falta1 = false, hasta = 0, solo = enSim() || location.hash === '#sim-mando', mando = false;
function aparta() {
  const aqui = abierto || mando || solo && !!cargando, q = $('#s-modo'); if (aqui && q && q.open) { q.remove(); aparte = q; }
  if (aqui && solo) { const g = $('#gal'); if (g && g.open) g.close(); }
  if (!talla && (talla = $('#s-start'))) new MutationObserver(aparta).observe(talla, { attributes: true, attributeFilter: ['open'] });      // (simple.js la crea más tarde)
  if (aqui && talla && talla.open) { falta1 = true; talla.close(); }
  if (H.classList.contains('sh-on')) hasta = 0; const falta = hasta - performance.now(); if ((aparte || falta1) && !aqui && falta > 0) { setTimeout(aparta, falta + 20); return; }      // (va camino de Comunidad: allí no se pregunta)
  if (aqui || H.classList.contains('sh-on') || (window.tengo && window.tengo.abierta && window.tengo.abierta()) || $('#ind[open]')) return;
  if (aparte) { const d = aparte; aparte = null; d.removeAttribute('open'); D.body.append(d); d.showModal(); }
  else if (falta1 && !$('#s-modo[open]')) { falta1 = false; const g = $('#gal'); if (g && !g.open) g.dispatchEvent(new Event('close')); }
}
for (const n of ['pointerdown', 'keydown']) addEventListener(n, () => { solo = false; }, { capture: true, once: true });      // desde que la persona toca algo, lo que se abra lo abre ella
/* la pantalla del control sola (#sim-mando), para probar la radio sin volar */
async function abreMando() {
  if (mando) return; mando = true; aparta(); try { const m = await pantallaMando(); m.abre(null, { alCerrar() { mando = false; setTimeout(aparta, 60); } }); } catch (e) { mando = false; console.error(e); }
}
export function cierra(ir) { sale(); if (!abierto) return; abierto = false; setTimeout(aparta, 60); H.classList.remove('sim-on', 'sim-vuela'); if (S) S.cierra(); if (enSim()) history.replaceState(null, '', location.pathname + location.search); pinta(); if (typeof ir === 'function') ir(); }
function arranca() {
  const bar = $('#bar'); if (!bar) return; pinta(); tel.addEventListener('change', pinta); addEventListener('mech3d-lang', () => { pinta(); if (abierto && S) S.idioma(); });
  new MutationObserver(pinta).observe(bar, { childList: true, subtree: true }); new MutationObserver(pinta).observe(H, { attributes: true, attributeFilter: ['class'] });
  D.addEventListener('click', (e) => { if (!abierto || !e.target.closest) return; const b = e.target.closest('#sh-tabs [data-tab]:not([data-tab=sim]),#bar .logo'); if (b) { if (b.dataset.tab !== 'taller') hasta = performance.now() + 5000; if (tel.matches && window.barra) window.barra.close(); cierra(); } }, true);
  /* «atrás» con una ventana del simulador abierta (control, equipo) cierra la ventana, no el simulador */
  addEventListener('popstate', () => { const w = $('dialog#smd[open],#sim .sm-eq:not([hidden])'); if (abierto && !enSim() && w) { history.pushState({ sim: 1 }, '', dir()); if (w.id === 'smd') w.dispatchEvent(new Event('cancel', { cancelable: true })); else S.cierraEquipo(); return; }
    if (mando && w && location.hash !== '#sim-mando') { w.dispatchEvent(new Event('cancel', { cancelable: true })); return; } if (abierto && !enSim()) cierra(); else if (enSim()) ve(); });
  const ve = () => { if (abierto && S && S.vaSala) S.vaSala(codigo()); else abre(); };
  const mira = () => { if (enSim()) ve(); else if (location.hash === '#sim-mando') abreMando(); }; addEventListener('hashchange', mira); new MutationObserver(aparta).observe(D.body, { childList: true, subtree: false }); { const g = $('#gal'); if (g) new MutationObserver(aparta).observe(g, { attributes: true, attributeFilter: ['open'] }); } new MutationObserver(aparta).observe(H, { attributes: true, attributeFilter: ['class'] }); mira();
}
/* el buscador «¿Qué quieres hacer?»: encuentra el simulador y, si desde aquí se elige otra cosa, se sale para verla */
function buscador() {
  if (!window.indice || !window.indice.suma) return false;
  window.indice.suma([{ id: 'sim', i: 'emisora', crudo: 1, tf: () => T('i_sim'), h: '', s: 'volar vuelo simulador simulacion probar pilotar picasim amigos sala multijugador friends room multiplayer fly flying flight simulator simulation test pilot', ir: () => abre() }, { id: 'sim-mando', i: 'emisora', crudo: 1, tf: () => T('i_mando'), h: '', s: 'radio control mando emisora joystick palancas usb tx16s edgetx radiomaster calibrar configurar gamepad controller transmitter sticks calibrate set up', ir: () => abreMando() }]);
  const elige = (b) => { if (abierto && b && !b.disabled && !/^sim/.test(b.dataset.i || '')) cierra(); };
  D.addEventListener('click', (e) => { if (e.target.closest) elige(e.target.closest('#ind [data-i]')); }, true);
  D.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.id === 'ind-q' && e.target.value.trim()) elige($('#ind [data-i]:not(:disabled)')); }, true); return true;
}
arranca(); { let k = 0; const ve = () => { if (!buscador() && k++ < 100) setTimeout(ve, 200); }; ve(); }
window.simulador = { abre, cierra, abierto: () => abierto, get ui() { return S; } };
