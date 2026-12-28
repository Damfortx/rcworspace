// Taller de aviones RC — paneles libres (anexo 4 §A): borde arrastrable para el ancho (doble clic = normal), plegar (el izquierdo deja su columna de pasos a la vista),
// ventana flotante que se mueve por su título y se redimensiona por sus bordes/esquinas, acoplar, y todo guardado en localStorage.
// La vista 3D ocupa el hueco libre (view3d.js la reajusta sola con su ResizeObserver).
const KEY = 'mech3d.plane.panels';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
const RAIL = 78;                                                 // la columna de pasos va dentro del panel izquierdo (adv.css, #rail)
const MIN = { left: 250 + RAIL, right: 256 }, MIN_H = 180, FOLD = { left: RAIL, right: 44 }, KEEP_VIEW = 280;
const WIDE = { left: 500 + RAIL, right: 470 }, WIDE3 = { left: 800 + RAIL, right: 800 };
const SIDES = ['left', 'right'];
const TXT = { left: { title: 'Pasos', unfold: 'Abrir el panel de pasos' }, right: { title: 'Piezas', unfold: 'Abrir piezas, equilibrio y datos' } };
const T_FLOAT = ['Ventana suelta', 'Separa el panel para moverlo y agrandarlo', 'flotante'], T_DOCK = ['Volver a su sitio', 'Pega el panel otra vez al borde', 'acoplar'];
const lsRead = () => { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { return null; } };
const lsWrite = (v) => { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch { /* sin almacenamiento: sólo esta sesión */ } };
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
const num = (v) => (Number.isFinite(+v) && v !== null && v !== '' ? +v : null);

/* opts.refit(): vuelve a encuadrar el avión (misma dirección de cámara) cuando un cambio de panel deja la vista 3D
   bastante más estrecha o más ancha; el renderer y la cámara ya se reajustan solos con el ResizeObserver de view3d.js. */
export function initPanels(opts = {}) {
  const body = document.body, bar = document.getElementById('bar'), foot = document.getElementById('foot');
  const viewEl = document.getElementById('view');
  let fitW = viewEl ? viewEl.clientWidth : 0, fitT = 0;
  const refitSoon = () => {
    if (typeof opts.refit !== 'function' || !viewEl) return;
    clearTimeout(fitT);
    fitT = setTimeout(() => {
      const w = viewEl.clientWidth;
      if (w > 0 && Math.abs(w - fitW) > 0.12 * Math.max(fitW, 1)) { fitW = w; try { opts.refit(); } catch { /* vista aún sin avión */ } }
    }, 260);
  };
  const els = { left: document.getElementById('left'), right: document.getElementById('right') };
  if (!els.left || !els.right) return {};
  const saved = lsRead() || {};
  const st = {};
  for (const s of SIDES) {
    const o = saved[s] || {};
    st[s] = { width: num(o.width) == null ? null : Math.max(MIN[s], num(o.width)), folded: !!o.folded, floating: !!o.floating, x: num(o.x), y: num(o.y), w: num(o.w), h: num(o.h) };
  }
  const defW = (s) => (innerWidth <= 1100 ? (s === 'left' ? 334 : 256) : (s === 'left' ? 378 : 290));
  const tiny = () => matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)').matches;       // pantalla pequeña (simple.css): un panel cada vez, nunca plegado ni flotante
  const topMin = () => (bar ? bar.getBoundingClientRect().bottom : 0);
  const botMax = () => innerHeight - (foot ? foot.getBoundingClientRect().height : 0);

  // ---------------------------------------------------------------- piezas de la interfaz (cabecera, pestaña, bordes)
  for (const s of SIDES) {
    const el = els[s], t = TXT[s];
    el.classList.add('pnl');
    let head = s === 'right' ? el.querySelector('.rhead') : null;
    if (!head) { head = document.createElement('div'); el.prepend(head); } else head.textContent = '';
    head.innerHTML = `<h2 class="pt">${t.title}</h2>`;                    // (el título del paso lo pone plane.js; el de la derecha, assembly.js: sus pestañas)
    head.classList.add('phead');
    head.dataset.side = s;
    head.insertAdjacentHTML('beforeend', `<span class="pgrow"></span>
      <button type="button" class="u-ib pbtn" data-pact="float"></button><button type="button" class="u-ib pbtn" data-pact="fold"></button>`);
    el.insertAdjacentHTML('beforeend', `<button type="button" class="ptab u-ib" data-pact="unfold"${tip('', { n: t.unfold })}>${ic('plegar')}</button>
      <div class="pgrip" data-side="${s}" data-tip="Arrastra para cambiar el ancho. Doble clic: tamaño normal."></div>
      ${['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'].map((d) => `<div class="prs prs-${d}" data-dir="${d}"></div>`).join('')}`);
    el.addEventListener('click', (e) => {
      const b = e.target.closest('[data-pact]');
      if (!b || !el.contains(b)) return;
      const a = b.dataset.pact, p = st[s];
      if (a === 'float') setPanel(s, { floating: !p.floating, folded: false });
      else if (a === 'fold') setPanel(s, { folded: !p.folded });
      else if (a === 'unfold') setPanel(s, { folded: false });
    });
  }

  // ---------------------------------------------------------------- aplicar el estado a la página
  function colWidth(s) {
    const p = st[s];
    if (p.floating) return 0;
    if (p.folded) return FOLD[s];
    return clamp(p.width || defW(s), MIN[s], Math.max(MIN[s], 0.6 * innerWidth));
  }
  function floatRect(s) {
    const p = st[s], el = els[s], r = el.getBoundingClientRect(), top = topMin(), bot = botMax();
    let w = p.w || Math.max(MIN[s], r.width || defW(s)), h = p.h || Math.min(560, bot - top - 20);
    w = clamp(w, MIN[s], Math.max(MIN[s], innerWidth - 8)); h = clamp(h, MIN_H, Math.max(MIN_H, bot - top - 4));
    let x = p.x != null ? p.x : s === 'left' ? 16 : innerWidth - w - 16, y = p.y != null ? p.y : top + 12;
    x = clamp(x, 0, Math.max(0, innerWidth - w)); y = clamp(y, top, Math.max(top, bot - (p.folded ? 34 : h)));
    return { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h) };
  }
  function apply() {
    let L = colWidth('left'), Rr = colWidth('right');
    const room = innerWidth - KEEP_VIEW;                         // la vista 3D nunca se queda sin sitio
    if (L + Rr > room) {
      const over = L + Rr - room;
      if (!st.right.folded && !st.right.floating && Rr > MIN.right) { const cut = Math.min(over, Rr - MIN.right); Rr -= cut; }
      if (L + Rr > room && !st.left.folded && !st.left.floating && L > MIN.left) L = Math.max(MIN.left, room - Rr);
    }
    body.style.gridTemplateColumns = `${Math.round(L)}px minmax(0,1fr) ${Math.round(Rr)}px`;
    body.style.setProperty('--lw', `${Math.round(L)}px`); body.style.setProperty('--rw', `${Math.round(Rr)}px`);
    for (const s of SIDES) {
      const el = els[s], p = tiny() ? { ...st[s], floating: false, folded: false } : st[s];
      el.classList.toggle('pfloat', p.floating);
      el.classList.toggle('pfold', p.folded);
      if (p.floating) {
        const r = floatRect(s);
        Object.assign(el.style, { left: r.x + 'px', top: r.y + 'px', width: r.w + 'px', height: p.folded ? '' : r.h + 'px' });
      } else for (const k of ['left', 'top', 'width', 'height']) el.style[k] = '';
      const fb = el.querySelector('.phead [data-pact="float"]'), fo = el.querySelector('.phead [data-pact="fold"]');
      const put = (b, [n, h, i]) => { if (!b || b._put === n + i) return; b._put = n + i; b.dataset.tn = n; b.setAttribute('aria-label', n); if (h) b.dataset.tip = h; else delete b.dataset.tip; b.innerHTML = ic(i); };
      put(fb, p.floating ? T_DOCK : T_FLOAT); put(fo, p.folded ? ['Desplegar el panel', '', p.floating ? 'abajo' : 'plegar'] : ['Plegar el panel', '', p.floating ? 'arriba' : 'plegar']);
    }
    updWide();
  }
  function updWide() {
    for (const s of SIDES) {
      const el = els[s], w = el.clientWidth;
      el.classList.toggle('pwide', w >= WIDE[s] && !st[s].folded);
      el.classList.toggle('pwide3', w >= WIDE3[s] && !st[s].folded);
    }
  }
  let saveT = 0;
  const save = () => { clearTimeout(saveT); saveT = setTimeout(() => lsWrite(st), 250); };
  function setPanel(s, o = {}) {
    if (!SIDES.includes(s)) throw new Error('panel: lado desconocido (left/right): ' + s);
    const p = st[s];
    if (o.floating === true && !p.floating) {                    // al separarlo, empieza donde estaba y con su tamaño
      const r = els[s].getBoundingClientRect();
      if (p.w == null) p.w = Math.max(MIN[s], r.width || defW(s));
      if (p.h == null) p.h = Math.min(560, botMax() - topMin() - 24);
      if (p.x == null) p.x = s === 'left' ? r.left + 12 : innerWidth - p.w - 24;
      if (p.y == null) p.y = topMin() + 12;
    }
    for (const k of ['width', 'x', 'y', 'w', 'h']) if (k in o) p[k] = o[k] == null ? null : num(o[k]);
    for (const k of ['folded', 'floating']) if (k in o) p[k] = !!o[k];
    if (p.width != null) p.width = clamp(p.width, MIN[s], Math.max(MIN[s], 0.6 * innerWidth));
    apply();
    if (p.floating) { const r = floatRect(s); Object.assign(p, r); }
    save(); refitSoon();
    return info(s);
  }
  function info(s) {
    const p = st[s], el = els[s], r = el.getBoundingClientRect();
    return { side: s, width: p.width || defW(s), folded: p.folded, floating: p.floating, x: p.x, y: p.y, w: p.w, h: p.h,
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }, wide: el.classList.contains('pwide') };
  }

  // ---------------------------------------------------------------- arrastrar: borde (ancho), título (mover), bordes de la ventana (tamaño)
  let drag = null, raf = 0;
  const frame = () => { raf = 0; apply(); };
  const later = () => { if (!raf) raf = requestAnimationFrame(frame); };
  document.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    const grip = e.target.closest('.pgrip'), rs = e.target.closest('.prs'), head = e.target.closest('.phead');
    let s = null, mode = null;
    if (grip) { s = grip.dataset.side; if (st[s].floating || st[s].folded) return; mode = 'width'; }
    else if (rs) { s = rs.closest('.pnl') === els.left ? 'left' : 'right'; if (!st[s].floating || st[s].folded) return; mode = 'resize'; }
    else if (head && !e.target.closest('button')) { s = head.dataset.side; if (!st[s].floating) return; mode = 'move'; }
    if (!mode) return;
    e.preventDefault();
    const el = els[s], r = el.getBoundingClientRect();
    drag = { s, mode, dir: rs ? rs.dataset.dir : '', x0: e.clientX, y0: e.clientY, r: { x: r.left, y: r.top, w: r.width, h: r.height }, id: e.pointerId, el: e.target };
    try { e.target.setPointerCapture(e.pointerId); } catch { /* sin captura */ }
    body.classList.add('pdragging', mode === 'width' || /^[ew]$/.test(drag.dir) ? 'pdrag-ew' : mode === 'move' ? 'pdrag-move' : 'pdrag-any');
  });
  document.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const p = st[drag.s], dx = e.clientX - drag.x0, dy = e.clientY - drag.y0, R0 = drag.r, MIN_W = MIN[drag.s];
    if (drag.mode === 'width') {
      p.width = clamp(drag.s === 'left' ? R0.w + dx : R0.w - dx, MIN_W, Math.max(MIN_W, 0.6 * innerWidth));
    } else if (drag.mode === 'move') {
      p.x = R0.x + dx; p.y = R0.y + dy;
    } else {
      let { x, y, w, h } = R0;
      const d = drag.dir;
      if (d.includes('e')) w = R0.w + dx;
      if (d.includes('s')) h = R0.h + dy;
      if (d.includes('w')) { w = R0.w - dx; x = R0.x + dx; }
      if (d.includes('n')) { h = R0.h - dy; y = R0.y + dy; }
      if (w < MIN_W) { if (d.includes('w')) x -= MIN_W - w; w = MIN_W; }
      if (h < MIN_H) { if (d.includes('n')) y -= MIN_H - h; h = MIN_H; }
      if (x < 0) { w += x; x = 0; }
      if (y < topMin()) { h -= topMin() - y; y = topMin(); }
      w = Math.min(w, innerWidth - x); h = Math.min(h, botMax() - y);
      Object.assign(p, { x, y, w, h });
    }
    later();
  });
  const end = (e) => {
    if (!drag || (e && e.pointerId !== drag.id)) return;
    const s = drag.s;
    drag = null;
    body.classList.remove('pdragging', 'pdrag-ew', 'pdrag-move', 'pdrag-any');
    apply();
    if (st[s].floating) Object.assign(st[s], floatRect(s));
    save(); refitSoon();
  };
  document.addEventListener('pointerup', end);
  document.addEventListener('pointercancel', end);
  document.addEventListener('dblclick', (e) => {
    const grip = e.target.closest('.pgrip');
    if (grip) { setPanel(grip.dataset.side, { width: null }); return; }
    const head = e.target.closest('.phead');
    if (head && !e.target.closest('button') && st[head.dataset.side].floating) setPanel(head.dataset.side, { folded: !st[head.dataset.side].folded });
  });
  addEventListener('resize', () => { later(); clearTimeout(resizeT); resizeT = setTimeout(() => { if (tiny()) return; for (const s of SIDES) if (st[s].floating) Object.assign(st[s], floatRect(s)); save(); }, 300); });
  let resizeT = 0;
  try { new ResizeObserver(updWide).observe(els.left); new ResizeObserver(updWide).observe(els.right); } catch { /* navegador antiguo */ }
  apply();
  refitSoon();                                                   // (paneles guardados con otro tamaño: encuadrar en el hueco real)

  return {
    // window.plane.panel(side, {width, floating, x, y, w, h, folded}) → estado del panel
    panel: (side, o) => (o ? setPanel(side, o) : info(side)),
  };
}
