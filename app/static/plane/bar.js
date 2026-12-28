// Taller de aviones RC — la barra de arriba y su menú (el HTML está en index.html; el aspecto, en look.css).
// Va el primero de los módulos: pone los dibujos (<i data-ic>) y las ayudas (tips.js). No hace nada por su cuenta: cada botón lo atiende quien lo atendía (plane.js, assistant.js, simple.js, foamui.js, community.js, shared.js…).
// En pantalla pequeña, lo que no cabe se muda al menú (el mismo botón, no una copia): Simple | Avanzado, cómo se hace, rehacer y las pestañas del sitio.
import { fill } from './icons.js?v=1';
import { hide } from './tips.js?v=1';

fill();
const D = document, H = D.documentElement, $ = (q, r = D) => r.querySelector(q), $$ = (q, r = D) => [...r.querySelectorAll(q)];
const bar = $('#bar'), menu = $('.menu', bar), mb = $('.mbtn', menu), panel = $('.mpanel', menu), name = $('#d-name');
const narrow = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)'), P = () => window.plane;

// ------------------------------------------------------------------ el nombre del avión, en el botón
const native = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value'), nom = $('#m-nom');
const say = () => { const v = native.get.call(name).trim() || (H.lang === 'en' ? 'My airplane' : 'Mi avión'); if (nom.textContent !== v) nom.textContent = v; };      // (native: lo que se ve, ya en el idioma puesto; i18n.js, nameBox)
function mirror() {
  const d = Object.getOwnPropertyDescriptor(name, 'value') || native;
  Object.defineProperty(name, 'value', { configurable: true, enumerable: true, get() { return d.get.call(name); }, set(v) { d.set.call(name, v); say(); } }); say();
}
if (D.readyState === 'complete') mirror(); else addEventListener('load', mirror, { once: true });      // (después de i18n.js, que también lo envuelve)
name.addEventListener('input', say); addEventListener('mech3d-lang', () => setTimeout(say, 0)); if (window.i18n) window.i18n.ready.then(say);
name.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); close(true); } });

// ------------------------------------------------------------------ el menú: lo abre y lo cierra plane.js con .open; aquí, lo que necesita quien usa el teclado o un lector de pantalla
const isOpen = () => menu.classList.contains('open');
function close(back) { if (!isOpen()) return; menu.classList.remove('open'); if (back) mb.focus({ preventScroll: true }); }
let was = false;
new MutationObserver(() => {
  const o = isOpen(); if (o === was) return; was = o; mb.setAttribute('aria-expanded', String(o)); hide();
  if (o) { panel.scrollTop = 0; paint(); if (D.activeElement === mb && mb.matches(':focus-visible')) { const f = items()[0]; if (f) f.focus({ preventScroll: true }); } } else if (D.activeElement === name) name.blur();
}).observe(menu, { attributes: true, attributeFilter: ['class'] });
const items = () => $$('button,summary,a[href]', panel).filter((e) => e.getClientRects().length && !e.disabled && !e.hasAttribute('data-cierra'));
menu.addEventListener('keydown', (e) => {
  if (!isOpen()) return;
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); return; }
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && e.target !== name) { const L = items(), i = L.indexOf(D.activeElement), n = L[(i + (e.key === 'ArrowDown' ? 1 : i < 0 ? 0 : -1) + L.length) % L.length]; if (n) n.focus(); e.preventDefault(); e.stopPropagation(); }
});
menu.addEventListener('focusout', (e) => { if (isOpen() && e.relatedTarget && !menu.contains(e.relatedTarget)) close(); });       // se salió con Tab
panel.addEventListener('click', (e) => { if (e.target.closest('[data-cierra]')) close(true); else if (e.target.closest('button.u-mi,.m-lang button,#sh-tabs button,#fab-sel button,#ui-sw button')) setTimeout(close, 0); });

const count = () => { const n = $$('[data-open]', $('#saved-list')).length; $('#m-n').textContent = n || ''; }; new MutationObserver(count).observe($('#saved-list'), { childList: true }); count();
$('#f-tipo').onclick = () => P() && P().convert && P().convert();
/* lo que depende del momento: el tipo de avión y, si hay comunidad, la página «Mis aviones» entera */
function paint() {
  for (const b of $$('.m-lang [data-l]')) b.setAttribute('aria-pressed', String(b.dataset.l === H.lang));
  const p = P(); if (!p || !p.type) return; const fw = p.type() === 'flying_wing', s = $('#f-tipo span'), t = fw ? 'Convertir en un avión con cola' : 'Convertir en ala volante'; if (s.textContent !== t) s.textContent = t;
  if (window.shared && !$('#m-todos')) { const b = D.createElement('button'); b.type = 'button'; b.id = 'm-todos'; b.className = 'u-mi'; b.innerHTML = '<span>Ver todos</span>'; b.onclick = () => window.shared.open('mine'); $('.m-mios').append(b); }
}

// ------------------------------------------------------------------ Donar, a la vista en Avanzado en el teléfono (en Simple sale en el paso 3; en el computador, en su sitio)
const C = window.M3D_COMMUNITY, don = $('#b-don');
if (C && (C.wallets || C.donate)) { don.hidden = false; don.onclick = () => window.community && window.community.donate(); }

// ------------------------------------------------------------------ cada botón, en su sitio según el ancho
function seat() {
  for (const [q, to, after] of [['#fab-sel', '#m-modo', '.menu'], ['#ui-sw', '#m-modo', '#p-ui'], ['#b-redo', '#m-av', '#b-undo']]) {
    const e = $(q), inMenu = e && panel.contains(e); if (!e || inMenu === narrow.matches) continue;
    if (narrow.matches) $(to).append(e); else $(after, bar).after(e);
  }
}
narrow.addEventListener('change', () => { close(); seat(); });
window.barra = { seat, close };
seat();
