// Taller de aviones RC — modo SIMPLE (prototipo de docs/avion/specs/simple_ui.md; probado sobre la página real, listo para pasar a app/static/plane/).
// No dibuja aviones ni calcula nada: pide todo a window.plane y aprieta los botones que ya existen. Textos en español; el inglés sale de data/i18n (simple.en.json).
// <html class="simple"> manda: simple.css esconde lo avanzado. «Todas las opciones» sólo quita esa clase, así que no se pierde nada de lo cambiado.
import { encode, readHash, cleanDesign } from './share.js';

const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const LS = { ui: 'mech3d.plane.ui', stage: 'mech3d.plane.simple.stage', mine: 'mech3d.plane.before_link', cur: 'mech3d.plane.current', seen: 'mech3d.plane.assist.seen' };
const get = (k, d = null) => { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } };
const put = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch { /* sin almacenamiento */ } };
const H = document.documentElement, en = () => (window.i18n ? window.i18n.lang() : H.lang) === 'en';
const cm = (mm) => `${Math.round(mm / 10)} cm${en() ? ` (${Math.round(mm / 25.4)} in)` : ''}`;
const num = (v) => Math.round(+v || 0).toLocaleString('es-ES');
const BEDS = [['180x180x180', 'Pequeña: 18 × 18 × 18 cm'], ['220x220x250', 'Mediana: 22 × 22 × 25 cm (Ender 3, Prusa)'], ['256x256x256', 'Bambu Lab: 25,6 × 25,6 × 25,6 cm'], ['300x300x400', 'Grande: 30 × 30 × 40 cm']];
const BOARDS = [['508x762', '51 × 76 cm (20 × 30 in)'], ['500x700', '50 × 70 cm'], ['700x1000', '70 × 100 cm'], ['762x1016', '76 × 102 cm (30 × 40 in)']];
const US = /^en-(US|CA)|^es-(US|CO|MX)/i.test(navigator.language || '');       // hojas Carta y planchas en pulgadas

const boot = $('#s-boot'), sayBoot = (t) => { if (boot) { boot.className = 'bad'; boot.textContent = t; } };
const start = async () => {
  if (!(() => { try { const c = document.createElement('canvas'); return c.getContext('webgl2') || c.getContext('webgl'); } catch { return null; } })()) return sayBoot('Este navegador no puede mostrar el avión en 3D. Prueba con Chrome, Edge, Firefox o Safari al día.');
  for (let k = 0; !(window.plane && window.plane.radio); k++) { if (k === 900) sayBoot('Está tardando más de lo normal. Recarga la página si no aparece.'); await new Promise((r) => setTimeout(r, 50)); }
  const P = window.plane;
  const view = P._view, first = get(LS.cur) == null && !get(LS.seen);
  const T = await fetch(new URL('/static/plane/data/types.json', location.href)).then((r) => r.json()).then((j) => new Map((Array.isArray(j) ? j : j.types).map((t) => [t.id, t]))).catch(() => new Map());
  const S = { stage: Math.min(3, Math.max(1, +get(LS.stage, 1) || 1)), flow: false, sheets: null, sheetKey: '', busy: false, bedOwn: false, how: 'trace' };
  const D = () => P.design(), foam = () => P.method() === 'foamboard', simple = () => H.classList.contains('simple');
  // los avisos de siempre hablan de «paso 4» y «paso 5», que en Simple no existen: se quitan los que salgan al hacer fn
  const quiet = (fn) => { const was = new Set($$('#toasts .toast')), r = fn(); if (simple()) $$('#toasts .toast:not(.err)').forEach((e) => { if (!was.has(e)) e.remove(); }); return r; };
  const type = () => T.get((D().assist || {}).type) || null;

  // ------------------------------------------------------------------ barra: interruptor y compartir
  const sw = document.createElement('div');
  sw.id = 'ui-sw'; sw.className = 'seg'; sw.setAttribute('role', 'group'); sw.setAttribute('aria-label', 'Cuántas opciones se ven');
  sw.innerHTML = '<button type="button" data-ui="simple">Sencillo</button><button type="button" data-ui="full" title="Medidas, perfiles, refuerzos, cortes, servos… Tu avión sigue igual">Todas las opciones</button>';
  const sh = document.createElement('button');
  sh.type = 'button'; sh.id = 'b-share'; sh.innerHTML = '🔗 <span class="bl">Compartir</span>'; sh.title = 'Copia un enlace que abre este mismo avión'; sh.setAttribute('aria-label', 'Compartir');
  const bar = $('#bar'); bar.append(sw); ($('#b-undo') || bar.lastChild).before(sh);
  function setUi(m) {
    const on = m !== 'full', was = simple();
    H.classList.toggle('simple', on); put(LS.ui, on ? 'simple' : 'full');
    $$('button', sw).forEach((b) => b.setAttribute('aria-pressed', String((b.dataset.ui === 'simple') === on)));
    if (was === on && setUi.done) return; setUi.done = true;
    if (on) { P.viewMode('solid'); P.cutMode(false); pin(S.stage === 3); P.stepId(!foam() && S.stage === 2 ? 'print' : 'wing'); } else { pin(null); P.explode(false); inside(false); P.stepId(S.stage === 1 ? 'wing' : foam() ? 'foam-plans' : 'print'); }
    paint(true); setTimeout(() => P.view(on ? 'iso' : 'fit'), 80);
  }
  sw.onclick = (e) => { const b = e.target.closest('[data-ui]'); if (b) setUi(b.dataset.ui); };

  // la marca del equilibrio sólo en el paso 3; al volver a «Todas las opciones» queda como la tenías
  let marks = null;
  function pin(on) { const b = $('#v-marks'); if (!b) return; if (on == null) { if (marks == null) return; on = marks; marks = null; } else if (marks == null) marks = b.classList.contains('on'); const keep = marks ?? on; if (b.classList.contains('on') !== on) b.click(); put('mech3d.plane.marks', keep); }

  // ------------------------------------------------------------------ panel y botones de la vista
  const box = document.createElement('aside');
  box.id = 'simple'; box.setAttribute('aria-label', 'Tu avión, paso a paso');
  $('#left').before(box);
  const vb = document.createElement('div');
  vb.id = 's-view'; vb.innerHTML = '<button type="button" data-s="inside" aria-pressed="false">👁 Ver por dentro</button><button type="button" data-s="apart" aria-pressed="false">⇔ Separar piezas</button><button type="button" data-s="fit" title="Ver el avión entero" aria-label="Ver el avión entero">⤢</button>';
  $('#view').append(vb);
  function inside(on) {
    const f = $('#foam-inside'), now = foam() ? !!(f && f.classList.contains('on')) : P.viewMode() === 'xray';
    if (on == null) on = !now; if (on !== now) { if (foam()) f.click(); else P.viewMode(on ? 'xray' : 'solid'); }
    return on;
  }
  const paintView = () => { const f = $('#foam-inside'); $('[data-s="inside"]', vb).setAttribute('aria-pressed', String(foam() ? !!(f && f.classList.contains('on')) : P.viewMode() === 'xray')); $('[data-s="apart"]', vb).setAttribute('aria-pressed', String(!!P.explode())); };

  // ------------------------------------------------------------------ las tres pantallas
  const row = (h, body, cls = '') => `<section class="s-sec ${cls}">${h ? `<h3>${h}</h3>` : ''}${body}</section>`;
  const opts = (L, v) => L.map(([k, t]) => `<option value="${k}" ${k === v ? 'selected' : ''}>${esc(t)}</option>`).join('');
  function checks() {
    const W = P.warnings().filter((c) => c.lvl === 'warn'), w = W.find((c) => c.fix) || W[0];
    if (!w) return '<p class="s-ok">✓ Todo encaja</p>';
    return `<div class="s-warn"><p>⚠ ${esc(w.msg)}</p>${w.fix ? '<button type="button" data-s="fix">Arreglar</button>' : '<button type="button" data-s="full">Ver en Todas las opciones</button>'}</div>`;
  }
  const manual = () => { const A = D().assist; return A && A.auto ? Object.values(A.auto).filter((v) => v === false).length : 0; };
  function plane1() {
    const d = D(), t = type(), sp = +d.wing.span, lo = t ? t.span.min : 600, hi = t ? t.span.max : 2000;
    return row('', `<div class="s-plane"><span class="s-ic">${t ? t.icon : '✈'}</span><div><b>${esc(d.name || 'Mi avión')}</b><small>${t ? esc(t.who) : ''}</small></div><button type="button" data-s="gallery">Elegir otro</button></div>`)
      + row('Tamaño', `<div class="s-size"><input type="range" class="rng" id="s-span" min="${lo}" max="${hi}" step="10" value="${sp}" style="--pct:${((sp - lo) / (hi - lo) * 100).toFixed(1)}%" aria-label="Tamaño: de punta a punta de las alas"><output>${cm(sp)}</output></div><p class="s-help">De punta a punta de las alas.</p>`)
      + row('¿Cómo lo vas a hacer?', `<div class="s-two"><button type="button" data-s="print3d" aria-pressed="${!foam()}"><i>🖨</i><b>Impresora 3D</b></button><button type="button" data-s="foamboard" aria-pressed="${foam()}"><i>📐</i><b>Foamboard</b></button></div>`)
      + row('', `<button type="button" class="s-wide" data-s="parts" aria-pressed="${H.classList.contains('s-parts')}">🎨 Cambiar partes y colores</button>${checks()}${manual() ? '<p class="s-help">Tiene medidas puestas a mano. Se conservan.</p>' : ''}`);
  }
  function make2() {
    const d = D();
    if (foam()) {
      const f = d.foam || {}, b = (f.sheet || []).map(Math.round).join('x'), L = BOARDS.some((q) => q[0] === b) ? BOARDS : [...BOARDS, [b, `${f.sheet[0] / 10} × ${f.sheet[1] / 10} cm`]], n = S.sheets;
      return row('Tu plancha', `<select id="s-board" aria-label="Tamaño de la plancha">${opts(L, b)}</select><div class="seg s-seg">${[3, 5, 6].map((t) => `<button type="button" data-s="thick" data-v="${t}" aria-pressed="${+f.thickness === t}">${t} mm</button>`).join('')}</div>`)
        + (S.err ? `<div class="s-warn"><p>⚠ ${esc(S.err)}</p><button type="button" data-s="again">Reintentar</button></div>` : `<div class="s-big" aria-live="polite">${n ? `<b>${n}</b><span>${n === 1 ? 'plancha necesaria' : 'planchas necesarias'}</span><button type="button" data-s="sheets">Verlas</button>` : '<span class="spin"></span><span>Calculando las planchas…</span>'}</div>`)
        + row('¿Cómo pasas las piezas a la plancha?', `<div class="s-list"><button type="button" data-s="how" data-v="trace" aria-pressed="${S.how === 'trace'}"><i>📏</i><b>Dibujarlas con regla</b><small>Sin imprimir nada. Te guía punto por punto.</small></button><button type="button" data-s="how" data-v="pdf" aria-pressed="${S.how === 'pdf'}"><i>📄</i><b>Imprimir plantillas (PDF)</b><small>Hojas de casa a tamaño real, para pegar y calcar.</small></button></div>
          ${S.how === 'pdf' ? `<label class="s-inline">Papel <select id="s-page">${opts([['Letter', 'Carta'], ['A4', 'A4'], ['Full', 'Plancha completa']], f.page)}</select></label>` : ''}`);
    }
    const q = d.print, bed = q.bed.map((v) => Math.round(v)).join('x'), known = BEDS.some((x) => x[0] === bed) && !S.bedOwn, s = P.stats(), bad = s.not_fitting;
    return row('Tu impresora', `<select id="s-bed" aria-label="Tu impresora">${opts([...BEDS, ['own', 'Otra medida…']], known ? bed : 'own')}</select>${known ? '' : `<div class="s-bed3">${['Ancho', 'Fondo', 'Alto'].map((l, i) => `<label>${l}<input type="number" data-bed="${i}" min="100" max="1000" step="1" value="${Math.round(q.bed[i])}"> mm</label>`).join('')}</div>`}`)
      + row('Plástico', `<div class="seg s-seg">${[['lwpla', 'LW-PLA'], ['pla', 'PLA'], ['petg', 'PETG']].map(([k, t]) => `<button type="button" data-s="mat" data-v="${k}" aria-pressed="${q.material === k}">${t}</button>`).join('')}</div><p class="s-help">${{ lwpla: 'El más ligero: vuela mejor. Pide ajustar la temperatura.', pla: 'El más fácil de imprimir. Pesa más.', petg: 'Aguanta golpes y sol. Pesa más.' }[q.material] || ''}</p>`)
      + `<div class="s-big"><b>${s.pieces}</b><span>piezas, unos ${num(s.print_g)} g</span></div>`
      + (bad ? `<div class="s-warn"><p>⚠ ${bad} ${bad === 1 ? 'pieza no cabe' : 'piezas no caben'} en tu impresora.</p><button type="button" data-s="cut">Partirlas</button></div>` : '<p class="s-ok">✓ Todas caben en tu impresora</p>')
      + `<button type="button" class="s-link" data-s="real">${P.real() ? 'Volver a la vista normal' : 'Ver las piezas terminadas antes de bajarlas'}</button>`;
  }
  function build3() {
    const s = P.stats(), le = Math.round(Math.abs(s.cg_from_le ?? 0)), B = P.balance && P.balance(), rows = (P.calcs && P.calcs()) || [], el = (rows.find((r) => r.g === 'elec') || {}).now || '', sv = P.radio.state().servos;
    const buy = el ? `<ul class="s-buy">${el.split(' · ').map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : '<p class="s-help">Elige un avión de la lista para ver qué motor y batería lleva.</p>';
    const how = foam() ? '<p class="s-help">Un dibujo por paso: cortar, doblar y pegar.</p><button type="button" class="s-wide" data-s="guide">📖 Guía para imprimir (PDF)</button>' : '<p class="s-help">Con el ZIP va una guía con el orden de pegado.</p>';
    return row(foam() ? 'Ármalo parte por parte' : 'Pega las piezas', how)
      + row('Qué comprar', buy)
      + row('Motores que mueven el timón', `<button type="button" class="s-wide" data-s="servos">🎮 ${sv ? 'Ver y probar los servos' : 'Poner los servos y probar'}</button>`)
      + row('Antes de volar: equilibrio', `<p>Sujétalo con dos dedos bajo las alas, a <b>${le} mm</b> ${(s.cg_from_le ?? 0) >= 0 ? 'por detrás' : 'por delante'} del borde delantero. Debe quedar recto.</p><p class="s-help">Es el punto verde del dibujo.</p>${B && B.ballast > 0.5 ? `<p class="s-help">Si cae de cola, añade unos ${num(B.ballast)} g en el morro.</p>` : '<p class="s-help">Si cae de cola, mueve la batería hacia delante.</p>'}`);
  }
  const NAMES = ['Tu avión', 'Hacerlo', 'Armarlo'];
  let last = '', holding = false;
  function paint(force) {
    if (!simple() || holding) return;
    const body = [plane1, make2, build3][S.stage - 1](), f = foam();
    const go = S.stage === 1 ? ['next', 'Siguiente: hacerlo →'] : S.stage === 2 ? (f ? (S.how === 'pdf' ? ['pdf', '⬇ Descargar plantillas (PDF)'] : ['trace', '📏 Empezar a dibujar']) : ['zip', '⬇ Descargar piezas (ZIP)']) : f ? ['fold', '✂️ Armar parte por parte'] : ['apart', P.explode() ? '⇔ Juntar las piezas' : '⇔ Ver cómo van las piezas'];
    const html = `<nav class="s-tabs" role="tablist" aria-label="Pasos">${NAMES.map((t, i) => `<button type="button" role="tab" data-s="stage" data-v="${i + 1}" aria-selected="${S.stage === i + 1}"><i>${i + 1}</i>${t}</button>`).join('')}</nav>
      ${get(LS.mine) ? '<div class="s-guest"><span>Estás viendo un avión compartido.</span><button type="button" data-s="mine">Volver al mío</button><button type="button" data-s="keep">Quedarme con este</button></div>' : ''}
      <div class="s-body">${body}</div>
      <footer class="s-foot"><button type="button" class="primary big" data-s="${go[0]}" ${S.busy ? 'disabled' : ''}>${go[1]}</button>${S.stage < 3 && S.stage > 1 ? '<button type="button" data-s="stage" data-v="3">Siguiente: armarlo →</button>' : ''}</footer>`;
    paintView();
    if (html === last && !force) return;
    const act = document.activeElement, key = act && box.contains(act) ? (act.id ? `#${act.id}` : act.dataset.s ? `[data-s="${act.dataset.s}"]${act.dataset.v ? `[data-v="${act.dataset.v}"]` : ''}` : '') : '', top = ($('.s-body', box) || {}).scrollTop || 0;
    box.innerHTML = html; last = html; $('.s-body', box).scrollTop = top; if (key) { const e = $(key, box); if (e) e.focus({ preventScroll: true }); }
    if (S.stage === 2 && f) askSheets();
  }
  async function askSheets(force) {
    const { name: _n, paint: _p, ...d } = D(), k = JSON.stringify(d); if (!force && k === S.sheetKey) return; S.sheetKey = k; S.err = '';
    try { const p = await P.foamPlans(); if (S.sheetKey !== k) return; S.sheets = p && p.sheets ? p.sheets.length : 0; if (!S.sheets) S.err = 'No se pudieron calcular las planchas.'; } catch (e) { S.err = String(e.message || e); }
    paint(true);
  }
  function stage(n) {
    S.stage = n; put(LS.stage, n); pin(n === 3); parts(false); P.explode(false); if (P.real()) P.real(false); if (n !== 2) P.plansView({ open: false });
    P.stepId(!foam() && n === 2 ? 'print' : 'wing'); paint(true); $('.s-body', box).scrollTop = 0; setTimeout(() => P.view('iso'), 60);
  }
  function parts(on) { H.classList.toggle('s-parts', on); P.parts.toggle(on); if (!on) P.parts.close(); }
  /* cambiar el tamaño conservando lo que cambiaste. set('wing.span') recalcula lo que está en AUTO, pero no los largueros ni el nombre (medido: a 1,2 m seguía
     con un tubo de 6 mm cuando toca de 8): si siguen siendo los del tipo, se ponen los del tamaño nuevo. Todo en un solo paso de deshacer. */
  function resize(v) {
    const t = type(), was = D(), eq = (a, b) => JSON.stringify(a) === JSON.stringify(b); if (+was.wing.span === v) return;
    P.set('wing.span', v); if (!t) return;
    const d = D(), old = P.gallery.model(t.id, +was.wing.span), now = P.gallery.model(t.id, v); if (!old || !now) return;
    P.undo();
    for (const k of ['wing', 'wing2', 'wing3', 'htail', 'vtail']) if (d[k] && now[k] && old[k] && eq(was[k].spars, old[k].spars)) d[k].spars = now[k].spars;
    if (was.wing.joiner && old.wing.joiner && eq(was.wing.joiner, old.wing.joiner)) d.wing.joiner = now.wing.joiner;
    if (was.name === old.name) d.name = now.name;
    P.load(d);
  }
  function fix() {
    const W = P.warnings().filter((c) => c.lvl === 'warn'), w = W.find((c) => c.fix); if (!w) return;
    const b = $$('#stats [data-act="fix"]').find((x) => x.dataset.fix === JSON.stringify(w.fix));
    if (b) b.click(); else for (const [p, v] of Object.entries(w.fix.set)) P.set(p, v);
  }
  async function busy(fn) { S.busy = true; paint(true); try { await fn(); } catch { /* el aviso lo da plane.js */ } finally { S.busy = false; paint(true); } }
  async function act(a, v, b) {
    if (a === 'stage') stage(+v); else if (a === 'next') stage(2); else if (a === 'gallery') P.gallery.open({});
    else if (a === 'print3d' || a === 'foamboard') { quiet(() => P.method(a)); if (a === 'foamboard') paper(); S.sheets = null; paint(true); }
    else if (a === 'parts') { if (D().type === 'flying_wing') { P.gallery.open({}); return; } parts(!H.classList.contains('s-parts')); paint(true); }
    else if (a === 'fix') fix(); else if (a === 'full') setUi('full'); else if (a === 'cut') P.autoCuts();
    else if (a === 'mat') P.set('print.material', v); else if (a === 'thick') { S.sheets = null; P.set('foam.thickness', +v); paint(true); }
    else if (a === 'zip') $('#b-export-top').click();
    else if (a === 'real') { if (P.real()) P.real(false); else await busy(() => P.build()); paint(true); }
    else if (a === 'pdf' || a === 'guide') await busy(() => P.foamDownload(a));
    else if (a === 'how') { S.how = v; paint(true); } else if (a === 'trace') { const f = D().foam; await P.trace.setup({ sheet: f.sheet.map(Math.round), thickness: +f.thickness }); P.trace.open(); } else if (a === 'sheets') P.plansView({ open: true }); else if (a === 'again') askSheets(true);
    else if (a === 'fold') { await P.fold.open(); for (let k = 0; P.fold.state().loading && k < 600; k++) await new Promise((r) => setTimeout(r, 100)); if (P.fold.state().open && P.fold.showParts) P.fold.showParts(true); }
    else if (a === 'servos') { const n = P.radio.state().servos; P.radio.open(n ? 'test' : 'place'); if (!n) { await P.radio.auto(); P.radio.tab('test'); } }
    else if (a === 'apart') { P.explode(!P.explode()); paint(true); } else if (a === 'inside') { inside(); paintView(); } else if (a === 'fit') P.view('iso');
    else if (a === 'mine') { const d = get(LS.mine); put(LS.mine, null); if (d) P.load(d); paint(true); } else if (a === 'keep') { put(LS.mine, null); paint(true); }
    void b;
  }
  for (const e of [box, vb]) e.addEventListener('click', (ev) => { const b = ev.target.closest('[data-s]'); if (b && !b.disabled) act(b.dataset.s, b.dataset.v, b); });
  box.addEventListener('pointerdown', (e) => { if (e.target.type === 'range') holding = true; });
  addEventListener('pointerup', () => { if (holding) setTimeout(() => { holding = false; paint(); }, 0); });
  box.addEventListener('input', (e) => { const t = e.target; if (t.id !== 's-span') return; t.style.setProperty('--pct', `${((t.value - t.min) / (t.max - t.min) * 100).toFixed(1)}%`); $('output', t.parentElement).textContent = cm(+t.value); });
  box.addEventListener('change', (e) => {
    const t = e.target;
    if (t.id === 's-span') resize(+t.value);
    else if (t.id === 's-bed') { S.bedOwn = t.value === 'own'; if (!S.bedOwn) P.set('print.bed', t.value.split('x').map(Number)); paint(true); }
    else if (t.dataset.bed) { const b = D().print.bed.slice(); b[+t.dataset.bed] = Math.min(1000, Math.max(100, +t.value || b[+t.dataset.bed])); S.bedOwn = true; P.set('print.bed', b); }
    else if (t.id === 's-board') { S.sheets = null; P.set('foam.sheet', t.value.split('x').map(Number)); paint(true); }
    else if (t.id === 's-page') P.set('foam.page', t.value);
  });
  const paper = () => { const f = D().foam || {}; if (!get(LS.ui + '.paper')) { put(LS.ui + '.paper', 1); if (!US) { if (f.page !== 'A4') P.set('foam.page', 'A4'); P.set('foam.sheet', [500, 700]); } else if (f.page !== 'Letter') P.set('foam.page', 'Letter'); } };

  // ------------------------------------------------------------------ primera vez: 1 avión (la galería) → 2 tamaño y 3 cómo se hace (esta ventana)
  const dlg = document.createElement('dialog'); dlg.id = 's-start'; dlg.setAttribute('aria-labelledby', 's-start-t'); document.body.append(dlg);
  function sizes() { const t = type(), q = t ? t.span : { min: 600, def: +D().wing.span, max: 2000 }, r = (v) => Math.round(Math.min(q.max, Math.max(q.min, v)) / 50) * 50; return [['Pequeño', r(q.def * 0.8), 'Menos material'], ['Recomendado', q.def, 'El tamaño ideal de este avión'], ['Grande', r(q.def * 1.25), 'Más tranquilo; pide más material']].filter((x, i, L) => L.findIndex((y) => y[1] === x[1]) === i); }
  function step2() {
    const d = D(), sp = +d.wing.span;
    dlg.innerHTML = `<p class="s-n">Pasos 2 y 3 de 3</p><h2 id="s-start-t">${esc(d.name)}</h2><h3>¿De qué tamaño?</h3><div class="s-three">${sizes().map(([t, v, h]) => `<button type="button" data-z="${v}" aria-pressed="${v === sp}"><b>${t}</b><span>${cm(v).replace(' (', '<br>(')}</span><small>${h}</small></button>`).join('')}</div>
      <h3>¿Cómo lo vas a hacer?</h3><div class="s-two big"><button type="button" data-m="print3d"><i>🖨</i><b>Impresora 3D</b><small>Bajas las piezas, las imprimes y las pegas.</small></button><button type="button" data-m="foamboard"><i>📐</i><b>Foamboard</b><small>Planchas de papelería, regla, cúter y pegamento caliente.</small></button></div>
      <button type="button" class="s-link" data-b="1">← Elegir otro avión</button>`;
    if (!dlg.open) dlg.showModal();
  }
  dlg.onclick = (e) => {
    const z = e.target.closest('[data-z]'), m = e.target.closest('[data-m]');
    if (z) { const t = type(); if (t) P.chooseType(t.id, +z.dataset.z); else P.set('wing.span', +z.dataset.z); step2(); }
    else if (m) { S.flow = false; dlg.close(); quiet(() => P.method(m.dataset.m)); if (m.dataset.m === 'foamboard') paper(); H.classList.remove('s-flow'); stage(1); $('.s-foot .primary', box).focus(); }
    else if (e.target.closest('[data-b]')) { dlg.close(); P.gallery.open({}); }
  };
  dlg.addEventListener('cancel', () => { S.flow = false; H.classList.remove('s-flow'); stage(1); });
  const gal = $('#gal');
  gal.addEventListener('close', () => setTimeout(() => { if (S.flow && !dlg.open && simple()) step2(); }, 60));      // elegido (o cerrado: sigue con el que hay)

  // «Trazar» guarda su propia plancha: se le da la del panel al entrar y, si la cambiaste allí, el panel la toma al salir (así el progreso no se pierde de vista)
  let tracing = false;
  new MutationObserver(() => { const on = document.body.classList.contains('trace-on'); if (tracing && !on && simple() && foam()) { const q = P.trace.data(), f = D().foam || {}; if (q && q.sheet && q.sheet.w && (Math.round(q.sheet.w) !== Math.round(f.sheet[0]) || Math.round(q.sheet.h) !== Math.round(f.sheet[1]))) { S.sheets = null; P.set('foam.sheet', [q.sheet.w, q.sheet.h]); } if (q && +q.thickness && +q.thickness !== +f.thickness) P.set('foam.thickness', +q.thickness); } tracing = on; }).observe(document.body, { attributes: true, attributeFilter: ['class'] });

  // ------------------------------------------------------------------ compartir
  sh.onclick = async () => {
    const u = `${location.origin}${location.pathname}#p=${await encode(D())}`;
    if (navigator.share && matchMedia('(pointer: coarse)').matches) { try { await navigator.share({ title: D().name, url: u }); return; } catch (e) { if (e.name === 'AbortError') return; } }
    try { await navigator.clipboard.writeText(u); note('Enlace copiado. Quien lo abra verá este mismo avión.'); }
    catch { dlg.innerHTML = `<h2 id="s-start-t">Copia este enlace</h2><input type="text" readonly value="${esc(u)}" aria-label="Enlace"><button type="button" class="primary" onclick="this.closest('dialog').close()">Entendido</button>`; dlg.showModal(); $('input', dlg).select(); }
  };
  function note(t) { const e = document.createElement('div'); e.className = 'toast ok'; e.setAttribute('role', 'status'); e.innerHTML = `<span>${esc(t)}</span>`; $('#toasts').append(e); setTimeout(() => e.remove(), 6000); }
  async function fromLink() {
    if (!/^#p=/.test(location.hash)) return false;
    const h = location.hash; history.replaceState(null, '', location.pathname + location.search);
    try { const d = cleanDesign(await readHash(h)), mine = get(LS.cur); if (mine && !get(LS.mine)) put(LS.mine, mine); put(LS.seen, 1); P.gallery.close(); P.load(d); S.flow = false; H.classList.remove('s-flow'); stage(1); return true; }
    catch (e) { console.warn('enlace', e); const q = document.createElement('div'); q.className = 'toast err'; q.setAttribute('role', 'alert'); q.innerHTML = '<span>Ese enlace está incompleto. Pide que te lo manden otra vez.</span>'; $('#toasts').append(q); setTimeout(() => q.remove(), 9000); return false; }
  }
  addEventListener('hashchange', fromLink);

  // ------------------------------------------------------------------ en Simple: sin menú del botón derecho ni atajos de una tecla
  addEventListener('contextmenu', (e) => { if (simple() && e.target.closest && e.target.closest('#view')) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  addEventListener('keydown', (e) => { if (simple() && /^[1-6c]$/i.test(e.key) && !e.ctrlKey && !e.metaKey && !/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && !/(radio|fold|trace)-on/.test(document.body.className)) e.stopImmediatePropagation(); }, true);
  let t = 0; const later = () => { clearTimeout(t); t = setTimeout(() => paint(), 90); };
  for (const ev of ['pieces', 'show', 'alt', 'explode']) view.on(ev, later);
  addEventListener('mech3d-lang', () => paint(true));
  $('#d-name').addEventListener('change', () => paint(true));

  setUi(H.classList.contains('simple') ? 'simple' : 'full'); H.classList.add('s-ready');
  const linked = await fromLink();
  if (!linked && first && simple()) { S.flow = true; H.classList.add('s-flow'); P.gallery.open({ cat: 'aprender' }); }
  if (simple()) stage(S.stage);
  P.simple = { ui: setUi, stage, state: () => ({ ...S, simple: simple(), foam: foam(), mine: !!get(LS.mine) }), link: async () => `#p=${await encode(D())}`, act };
};
start().catch((e) => { console.error('modo simple', e); H.classList.remove('simple'); H.classList.add('s-ready'); });      // si algo falla, queda la página completa, nunca una vacía
