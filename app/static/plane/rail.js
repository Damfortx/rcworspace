// Taller de aviones RC — Avanzado: la columna de pasos (#rail). Los pasos los escribe plane.js (#steps); aquí van Servos, Comprar, Sugerir y Donar,
// y en el teléfono las pestañas que faltan: Partes, Piezas, Equilibrio y Datos. En el teléfono la columna es una fila debajo del avión (#m-tabs).
// También: el aviso de una línea de status(), que sale sobre el avión y se va solo. Aspecto: adv.css.
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { PARTS } from './parts.js?v=1';

const D = document, $ = (q, r = D) => r.querySelector(q), $$ = (q, r = D) => [...r.querySelectorAll(q)];
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const small = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)');
const DATA = [['piezas', 'Piezas', 'piezas'], ['equilibrio', 'Equilibrio', 'equilibrio'], ['datos', 'Datos', 'datos']];
const PIC = { layout: 'ala', form: 'forma', fuselage: 'fuselaje', tail: 'cola', engines: 'motor', gear: 'tren', canopy: 'cabina', paint: 'pintura' };
const HOW = [['print3d', 'Impresión 3D', 'impresora3d'], ['foamboard', 'Foamboard', 'foamboard'], ['balsa', 'Balsa', 'balsa']];

/* o = {view, d(), isFW(), parts, gallery, goStep(i), method(), setMethod(m)} */
export function initRail(o) {
  const rail = $('#rail'), steps = $('#steps'), left = $('#left'), right = $('#right'), body = D.body; if (!rail) return null;
  const C = window.M3D_COMMUNITY || null, com = () => window.community;
  const btn = (k, n, i, h = '', cls = '') => { const b = D.createElement('button'); b.type = 'button'; b.dataset.rail = k; b.className = cls; b.innerHTML = `${ic(i)}<span class="t">${n}</span>`; b.dataset.tn = n; if (h) b.dataset.tip = h; return b; };
  const line = (c = '') => { const e = D.createElement('span'); e.className = `u-vr ${c}`; return e; };

  // ------------------------------------------------------------------ lo que rodea a los pasos
  const partes = btn('partes', 'Partes', 'partes', 'Alas, cuerpo, cola, motor…', 'tel'), servos = btn('servos', 'Servos', 'mandos', 'Colocación, cableado y prueba'), shop = btn('comprar', 'Comprar', 'comprar', 'La lista para este avión');
  steps.before(partes); rail.append(line(), ...DATA.map(([k, n, i]) => btn(k, n, i, '', 'tel')), line('tel'), servos, shop);
  const grow = D.createElement('span'); grow.className = 'grow'; rail.append(grow);
  if (C && C.feedback) rail.append(btn('sugerir', 'Sugerir', 'comentar', 'Cuéntanos qué falta o qué no se entiende', 'pc'));
  if (C && (C.wallets || C.donate)) rail.append(btn('donar', 'Donar', 'donar', '', 'pc don'));
  const shopOn = () => { shop.hidden = !window.shop; }; shopOn(); D.addEventListener('m3d:shop', shopOn); setTimeout(shopOn, 1500);

  for (const b of $$('#fab-sel [data-tn],#b-don')) if (!b.hasAttribute('aria-label')) b.setAttribute('aria-label', b.dataset.tn || 'Donar');        // (cuando sólo se ve su icono)

  // «Servos y mandos» (radiolab.js) se abre desde aquí; su botón de siempre queda como cabecera de su panel, con la X para volver
  const radio = $('#radio-open'), rp = $('#radio-panel');
  if (radio) { const at = $('.phead', left); if (at) at.after(radio, rp); else rail.after(radio, rp); }

  // ------------------------------------------------------------------ teléfono: qué pestaña se ve. '' = el paso; si no, partes | piezas | equilibrio | datos
  const box = D.createElement('section'); box.id = 'm-partes'; box.setAttribute('aria-label', 'Tu avión'); $('#step-body').before(box);
  let tab = '';
  const isData = (k) => DATA.some((x) => x[0] === k);
  function show(k) {
    tab = small.matches ? k : ''; body.classList.toggle('mt-right', isData(tab)); body.classList.toggle('mt-partes', tab === 'partes');
    if (isData(tab)) { const b = $(`#inspect-tabs [data-ins="${tab}"]`); if (b && !b.classList.contains('on')) b.click(); }
    if (tab === 'partes') { draw(); box.scrollTop = 0; } paint();
  }
  function paint() {
    const r = body.classList.contains('radio-on'); rail.classList.toggle('off-step', !!tab || r);                          // (con otra pestaña abierta, el paso no se ve encendido)
    for (const b of $$('[data-rail]', rail)) {
      const k = b.dataset.rail, on = k === tab || (r && b === servos); b.classList.toggle('on', on);
      if (isData(k) || b === partes || b === servos) b.setAttribute('aria-pressed', String(on));
    }
  }
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const intoView = (b) => { if (b && small.matches) b.scrollIntoView({ block: 'nearest', inline: 'center', behavior: calm.matches ? 'auto' : 'smooth' }); };
  const unfold = () => { if (!small.matches && left.classList.contains('pfold') && window.plane.panel) window.plane.panel('left', { folded: false }); };
  rail.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return; intoView(b); const k = b.dataset.rail;
    if (b.dataset.step != null) { if (tab) show(''); unfold(); return; }        // (al paso va plane.js)
    if (k === 'servos') { if (tab) show(''); unfold(); if (radio) radio.click(); }
    else if (k === 'comprar') { if (window.shop) window.shop.open(); }
    else if (k === 'sugerir') { if (com()) com().open(); }
    else if (k === 'donar') { if (com()) com().donate(); }
    else show(k);
  });
  new MutationObserver(() => { if (tab && body.classList.contains('radio-on')) show(''); else paint(); }).observe(body, { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(() => { const b = $('button.on', steps); if (b && !tab) intoView(b); }).observe(steps, { childList: true });

  // ------------------------------------------------------------------ pestaña «Partes»: cambiar de avión, sus ocho partes y cómo se va a hacer
  function draw() {
    const d = o.d(), fw = o.isFW(), m = o.method(), B = window.plane.balsa, no = B && B.support && !B.support().ok;
    const val = (P) => { try { return P.cur(d) || ''; } catch { return ''; } };
    box.innerHTML = `<h2>Tu avión</h2><button type="button" class="u-b u-l u-w" data-k="gal">${ic('avion')}Cambiar avión</button>
      ${fw ? '' : `<div class="u-cuatro">${PARTS.map((P) => `<button type="button" class="u-pt" data-part="${P.id}" aria-haspopup="dialog">${ic(PIC[P.id] || 'partes')}<span>${esc(P.t)}</span><small>${esc(val(P))}</small></button>`).join('')}</div>`}
      <h3>Material</h3><div class="u-tres">${HOW.map(([k, n, i]) => `<button type="button" class="u-op" data-m="${k}" aria-pressed="${k === m}">${ic(i)}<span>${n}</span>${k === 'balsa' && no ? '<small>no disponible</small>' : ''}</button>`).join('')}</div>`;
  }
  box.onclick = (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.k) o.gallery.open({}); else if (b.dataset.part) o.parts.open(b.dataset.part); else if (b.dataset.m) { o.setMethod(b.dataset.m); setTimeout(draw, 60); }
  };
  let dT = 0; const later = () => { if (tab !== 'partes' || dT) return; dT = setTimeout(() => { dT = 0; if (tab === 'partes') draw(); }, 150); };
  o.view.on('pieces', later); o.view.on('alt', later);

  // ------------------------------------------------------------------ cada cosa en su sitio según el ancho
  function seat() {
    const phone = small.matches, tabs = $('#m-tabs'), tel = $('#vtel'), side = $('#vside'), cut = $('#v-cut'), big = $('#stage'), leg = $('#v-legend');
    if (phone) { if (!tabs) setTimeout(seat, 200); else if (rail.parentElement !== tabs) tabs.append(rail); }
    else if (rail.parentElement !== left) { left.append(rail); show(''); }
    if (tel && side && big) {
      if (phone && cut.parentElement !== tel) tel.append(cut, big);
      else if (!phone && cut.parentElement !== side) { leg.before(cut); side.append(big); }
    }
    if (phone) delete rail.dataset.side; else rail.dataset.side = 'right';
  }
  small.addEventListener('change', seat); seat(); paint();

  // ------------------------------------------------------------------ la línea de estado: sale sobre el avión y se va
  const foot = $('#foot'), st = $('#status'), pb = $('#parts'); let T = 0;
  if (foot && pb) new ResizeObserver(() => foot.style.setProperty('--pb', `${pb.offsetHeight}px`)).observe(pb);        // (encima de la fila de partes, tenga una línea o dos)
  if (foot && st) new MutationObserver(() => {
    const t = st.textContent.trim(), quiet = !t || /^(Listo|Ready|Cargando…|Diseño creado)\.?$/.test(t);
    clearTimeout(T); foot.classList.toggle('on', !quiet); if (!quiet && !st.classList.contains('busy')) T = setTimeout(() => foot.classList.remove('on'), 5200);
  }).observe(st, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  return { show, tab: () => tab, seat, step: () => { if (tab) show(''); unfold(); } };        // step(): que se vea el paso, esté donde esté la persona
}
