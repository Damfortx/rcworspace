// Taller de aviones RC — las ayudas: un único globo para toda la página (contrato: build/pendientes/rediseno/contrato.md).
//   data-tip="qué hace"   data-tn="Nombre" (botón con sólo el icono; lleva también aria-label)   data-key="Ctrl+Z"
//   Ratón: a los 0,4 s (seguido, si ya leías otra). Teclado: al llegar con Tab; Esc la quita. Dedo: mantener pulsado 0,45 s, SIN apretar el botón; lo que lleva la raya de puntos (.u-lab), con un toque.
//   Los title="…" que quedan salen en el mismo globo: mientras se ve, se quita del elemento (si no, el navegador enseñaría otro) y después se devuelve.
//   data-hold (o una pieza de la lista): ese elemento ya hace algo al mantener pulsado; aquí no se toca. data-side="right|left" en una columna: el globo sale a ese lado.
// Importar SIEMPRE con la misma dirección ('./tips.js?v=1'): con otra habría dos globos. Pruebas: docs/avion/tests/rediseno/test_base.py
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
/* Un texto con etiquetas (<b>…</b>) → texto corrido para un atributo */
export const plain = (h) => String(h ?? '').replace(/<[^>]*>/g, '').replace(/&(amp|lt|gt|quot|nbsp|#39);/g, (_, k) => ({ amp: '&', lt: '<', gt: '>', quot: '"', nbsp: ' ', '#39': "'" })[k]).replace(/\s+/g, ' ').trim();
/* Los atributos de un botón, para escribirlos en un HTML: `<button ${tip('Copia un enlace', { n: 'Compartir', k: 'C' })}>` */
export const tip = (t, { n = '', k = '' } = {}) => `${t ? ` data-tip="${esc(plain(t))}"` : ''}${n ? ` data-tn="${esc(n)}" aria-label="${esc(n)}"` : ''}${k ? ` data-key="${esc(k)}"` : ''}`;

const D = document, SEL = '[data-tip],[data-tn],[title]', OWN = '[data-hold],.pi[data-pid],canvas,input,select,textarea,a[target=_blank]';
const box = D.createElement('div'); box.id = 'ayuda'; box.setAttribute('role', 'tooltip'); box.setAttribute('translate', 'no'); box.setAttribute('data-no-i18n', ''); box.hidden = true;
const TOP = typeof box.showPopover === 'function'; if (TOP) box.popover = 'manual';        // por encima de las ventanas (dialog); sin popover, el globo se mete dentro de la que esté abierta
let on = null, who = null, kept = null, tWait = 0, tEnd = 0, tLive = 0, last = 0, finger = false, keys = false, ate = false, from = null, born = 0, press = null;

const data = (e) => ({ t: (e.dataset.tip || e.getAttribute('title') || '').trim(), n: (e.dataset.tn || '').trim(), k: e.dataset.key || '' });
const at = (e) => { const x = e && e.closest && e.closest(SEL); return x && x.nodeName !== 'IFRAME' && !(x instanceof SVGElement && x.nodeName !== 'svg') ? x : null; };
/* con el teclado se llega al campo, no a su nombre: se enseña la ayuda del nombre */
const near = (e) => at(e) || (e && e.closest && e.closest('.fld') && e.closest('.fld').querySelector('.u-lab[data-tip]')) || null;
const strip = () => { if (on && on.hasAttribute('title')) { kept = on.getAttribute('title'); on.removeAttribute('title'); } };
const back = () => { if (on && kept != null && !on.hasAttribute('title')) on.setAttribute('title', kept); kept = null; };
const seenText = (e) => { let s = ''; for (const n of e.querySelectorAll('*')) if (!n.childElementCount && n.textContent && n.offsetWidth > 2) s += ` ${n.innerText || ''}`; return `${s} ${e.childElementCount ? '' : e.innerText || ''}`; };

/* tapado por una ventana que se abrió encima (el ratón no se movió, así que no avisa nadie) */
const under = (e) => { const r = e.getBoundingClientRect(), q = D.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2), w = q && q.closest('dialog[open]'); return !!w && !w.contains(e); };

export function hide() {
  clearTimeout(tWait); clearTimeout(tEnd); clearInterval(tLive); if (!on) return;
  back(); if (who) who.removeAttribute('aria-describedby'); on.classList.remove('u-held'); on = who = null; last = Date.now();
  if (TOP && box.matches(':popover-open')) box.hidePopover(); box.hidden = true;
}
export function show(e, target = e) {
  const { t, n, k } = data(e), name = n && !seenText(e).toLowerCase().includes(n.toLowerCase()) ? n : ''; hide(); if ((!t && !name) || under(e)) return false;
  const key = k && !finger ? `<kbd>${esc(k)}</kbd>` : '';
  box.innerHTML = name ? `<b>${esc(name)}${key}</b>${t && t !== name ? esc(t) : ''}` : `${esc(t)}${key}`;
  const home = TOP ? D.body : e.closest('dialog[open]') || D.body; if (box.parentNode !== home) home.append(box);
  on = e; strip(); box.hidden = false; if (TOP) box.showPopover();
  if (!target.hasAttribute('aria-describedby')) { who = target; who.setAttribute('aria-describedby', 'ayuda'); }
  if (finger) e.classList.add('u-held');
  born = Date.now(); place();
  tLive = setInterval(() => { if (!on || !on.isConnected || !on.getClientRects().length || under(on)) hide(); else if (on.hasAttribute('title')) strip(); }, 250);        // el panel se volvió a pintar debajo
  return true;
}
function place() {
  const e = on, r = e.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight, W = innerWidth, H = innerHeight, G = finger ? 14 : 8, fit = (v, a, b) => Math.max(a, Math.min(v, b));
  const S = e.closest('[data-side]'), side = S && !finger && S.dataset.side, q = S && S.getBoundingClientRect(), x1 = side === 'left' ? q.left - w - G : side ? q.right + G : -1;
  if (side && x1 >= 8 && x1 + w <= W - 8) { box.style.left = `${x1}px`; box.style.top = `${fit(r.top + r.height / 2 - h / 2, 8, H - h - 8)}px`; } else {
    const up = r.top - h - G, dn = r.bottom + G, above = up >= 8 && (finger || dn + h > H - 8);
    box.style.left = `${fit(r.left + r.width / 2 - w / 2, 8, Math.max(8, W - w - 8))}px`; box.style.top = `${above ? up : fit(dn, 8, Math.max(8, H - h - 8))}px`;
  }
}

addEventListener('pointerover', (e) => {
  if (e.pointerType !== 'mouse') return; finger = false; const x = at(e.target); if (x === on) return; if (!e.buttons || on) hide(); if (!x || e.buttons) return;
  const quick = Date.now() - last < 400; clearTimeout(tWait); tWait = setTimeout(() => { if (x.isConnected) show(x); }, quick ? 60 : 380);
}, true);
D.documentElement.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') hide(); });
addEventListener('focusin', (e) => { const x = keys && !finger && near(e.target); if (x) show(x, e.target); else if (keys) hide(); });
addEventListener('focusout', () => { if (keys) hide(); });
addEventListener('keydown', (e) => { if (/^(Tab|Arrow|Home|End)/.test(e.key)) { keys = true; finger = false; } else if (e.key === 'Escape' || e.key === 'Enter') hide(); }, true);
addEventListener('scroll', (e) => { if (on && !box.contains(e.target) && (e.target === D || (e.target.contains && e.target.contains(on)))) { if (Date.now() - born < 250) place(); else hide(); } }, true);        // (al llegar con Tab, la página se desliza sola hasta el botón)
addEventListener('resize', hide); addEventListener('blur', hide);

// ------------------------------------------------------------------ con el dedo
addEventListener('pointerdown', (e) => {
  keys = false; ate = false; if (e.pointerType === 'mouse') { hide(); return; }
  finger = true; D.documentElement.classList.add('u-dedo'); if (!e.isPrimary) { hide(); from = null; return; }
  const own = e.target.closest && e.target.closest(OWN), x = own ? null : at(e.target); if (on && x !== on) hide(); clearTimeout(tWait); from = [e.clientX, e.clientY];
  const t0 = e.timeStamp; press = x ? () => { press = null; clearTimeout(tWait); if (!from || !x.isConnected || !show(x)) return; ate = true; try { if (navigator.vibrate && navigator.userActivation && navigator.userActivation.hasBeenActive) navigator.vibrate(8); } catch { /* sin vibración */ } } : null; if (press) { press.t0 = t0; tWait = setTimeout(press, 450); }
}, true);
addEventListener('pointermove', (e) => { if (e.pointerType !== 'mouse' && from && !ate && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 10) { clearTimeout(tWait); from = null; } }, true);
for (const n of ['pointerup', 'pointercancel']) addEventListener(n, (e) => {
  if (e.pointerType === 'mouse') return; if (n === 'pointerup' && press && from && !ate && e.timeStamp - press.t0 >= 450) press();        // (la página estaba ocupada y el reloj llegó tarde: se mantuvo pulsado igual)
  if (!ate) clearTimeout(tWait); press = from = null;
  if (on) { clearTimeout(tEnd); tEnd = setTimeout(hide, Math.min(9000, 2200 + 45 * box.textContent.length)); } if (ate) setTimeout(() => { ate = false; }, 350);
}, true);
addEventListener('contextmenu', (e) => { if (finger && (ate || on) && !(e.target.closest && e.target.closest(OWN))) e.preventDefault(); }, true);        // que el menú del teléfono no tape la ayuda
addEventListener('click', (e) => {
  if (ate) { ate = false; e.preventDefault(); e.stopImmediatePropagation(); return; }                       // se mantuvo pulsado para leer: soltar no es apretar
  const l = e.target.closest && e.target.closest('.u-lab[data-tip]'); if (l && (finger || l.nodeName === 'BUTTON')) { if (l.matches('label[for],button')) { e.preventDefault(); e.stopPropagation(); } if (on === l && finger) { hide(); return; } show(l); if (finger) { clearTimeout(tEnd); tEnd = setTimeout(hide, Math.min(9000, 2200 + 45 * box.textContent.length)); } return; }
  first(e);
}, true);

/* La primera vez en el teléfono, una línea que lo cuenta (después del primer toque a un botón con ayuda, y nunca más) */
const KEY = 'mech3d.plane.tip_seen'; let told = null;
function first(e) {
  if (!finger || told || !at(e.target)) return; try { told = localStorage.getItem(KEY); if (told) return; } catch { /* ventana privada */ } told = '1';
  let tries = 0; const go = () => {
    const T = D.getElementById('toasts'); if (!T || tries++ > 60) return; if (D.querySelector('dialog[open],.menu.open,#toasts .toast,#cm-ask') || /(radio|fold|trace)-on/.test(D.body.className)) { setTimeout(go, 2000); return; }
    const m = D.createElement('div'); m.className = 'toast'; m.setAttribute('role', 'status'); m.innerHTML = '<span>Mantén pulsado cualquier botón para ver qué hace</span>'; T.append(m); setTimeout(() => m.remove(), 6000); try { localStorage.setItem(KEY, '1'); } catch { /* otra vez será */ }
  }; setTimeout(go, 1500);
}
D.body.append(box);
window.tips = { show, hide, state: () => ({ on, text: on ? box.textContent : '', finger }) };
