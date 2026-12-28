// Taller de aviones RC — modo SIMPLE (docs/avion/specs/simple_ui.md; prueba: docs/avion/tests/test_simple_ui.py).
// No dibuja aviones ni calcula nada: pide todo a window.plane y aprieta los botones que ya existen. Textos en español; el inglés sale de data/i18n/en.json.
// <html class="simple"> manda: simple.css esconde lo avanzado. «Avanzado» sólo quita esa clase, así que no se pierde nada de lo cambiado.
// Iconos: icons.js; ayudas: tips.js; piezas .u-…: look.css. Lo que es de seguridad (avisos, equilibrio, láser, compras) va siempre a la vista, nunca en una ayuda.
// Se entra en Simple; «Avanzado» se elige con el interruptor (en el teléfono, dentro del menú ☰) o con ?ui=full. La página de inicio manda aquí con #new=, #open… (docs/avion/diseno-inicio/ui_spec.md §2) y la ayuda, con #ir=CLAVE (indice.js).
import { renombra } from './catalog.js?v=1';
import { encode, readHash, cleanDesign } from './share.js?v=1';
import { createFoamLaser, laserOn } from './laserfoam.js?v=1';
import { fillDefaults } from './geom.js?v=3';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { compartir } from './compartir.js?v=1';
import { twinY } from './twin.js?v=1';
import * as PR from './impresion.js?v=1';

const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const LS = { ui: 'mech3d.plane.ui', stage: 'mech3d.plane.simple.stage', mine: 'mech3d.plane.before_link', trying: 'mech3d.plane.link_try', cur: 'mech3d.plane.current', saved: 'mech3d.plane.saved', seen: 'mech3d.plane.assist.seen', mineStage: 'mech3d.plane.before_link.stage', linkH: 'mech3d.plane.link_h', now: 'mech3d.plane.shared.now', got: 'mech3d.plane.simple.got' };
const get = (k, d = null) => { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } };
const put = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); return true; } catch { return false; } };
const H = document.documentElement, en = () => (window.i18n ? window.i18n.lang() : H.lang) === 'en';
const cm = (mm) => `${Math.round(mm / 10)} cm${en() ? ` (${Math.round(mm / 25.4)} in)` : ''}`;
const num = (v) => Math.round(+v || 0).toLocaleString('es-ES');
/* piezas de la página */
const btn = (a, t, { i = '', f = '', c = 'u-l', v = '', h = '', more = '' } = {}) => `<button type="button" class="u-b ${c}" data-s="${a}"${v !== '' ? ` data-v="${v}"` : ''}${tip(h)} ${more}>${i ? ic(i) : ''}<span>${t}</span>${f ? ic(f, 's') : ''}</button>`;
const op = (a, t, i, on, { v = '', h = '', small = '', c = '' } = {}) => `<button type="button" class="u-op ${c}" data-s="${a}"${v !== '' ? ` data-v="${v}"` : ''} aria-pressed="${!!on}"${tip(h)}>${i ? ic(i) : ''}<span>${t}</span>${small ? `<small>${small}</small>` : ''}</button>`;
const lab = (t, h) => `<button type="button" class="u-lab"${tip(h)}>${t}</button>`;
const warn = (t, more = '', c = '') => `<div class="u-av ${c}">${ic('aviso')}<div>${t}${more ? `<div class="s-do">${more}</div>` : ''}</div></div>`;
const good = (t) => `<p class="u-ok">${ic('listo', 's')}<span>${t}</span></p>`;
const HOW = { print3d: ['Impresión 3D', 'impresora3d', 'Descargas las piezas, las imprimes y las pegas.'], foamboard: ['Foamboard', 'foamboard', 'Planchas de papelería, regla, cúter y pegamento caliente.'], balsa: ['Balsa', 'balsa', 'Madera ligera, cortada con láser o cúter.'] };
const BEDS = [['180x180x180', 'Pequeña: 18 × 18 × 18 cm'], ['220x220x250', 'Mediana: 22 × 22 × 25 cm (Ender 3, Prusa)'], ['256x256x256', 'Bambu Lab: 25,6 × 25,6 × 25,6 cm'], ['300x300x400', 'Grande: 30 × 30 × 40 cm']];
const BOARDS = [['508x762', '51 × 76 cm (20 × 30 in)'], ['500x700', '50 × 70 cm'], ['700x1000', '70 × 100 cm'], ['762x1016', '76 × 102 cm (30 × 40 in)']];
const US = /^en-(US|CA)|^es-(US|CO|MX)/i.test(navigator.language || '');       // hojas Carta y planchas en pulgadas

/* la huella de un avión: igual si es el mismo, sin importar el orden de las claves */
const stable = (v) => (Array.isArray(v) ? `[${v.map(stable)}]` : v && typeof v === 'object' ? `{${Object.keys(v).sort().map((k) => k + ':' + stable(v[k]))}}` : JSON.stringify(v));
/* sin forma de hacerlo apuntada = impresora 3D. Hay que decirlo antes de cargarlo: si no, foamui.js le pone la del último avión, y uno de impresora se abría en foamboard */
const made = (d) => (d && d.build && d.build.method ? d : { ...d, build: { ...((d || {}).build || {}), method: 'print3d' } });
const own = (d) => ((get('mech3d.plane.fab') || 'print3d') === 'print3d' ? d : made(d));      // (si el último ya era de impresora, vuelve tal cual)
const mark = (d) => { const { balanceLab: _b, ...c } = JSON.parse(JSON.stringify(made(d))), s = stable(c); let a = 7; for (let i = 0; i < s.length; i++) a = (Math.imul(a, 31) + s.charCodeAt(i)) | 0; return `${s.length}.${a}`; };

const boot = $('#s-boot'), sayBoot = (e, s) => { if (boot) { boot.className = 'bad'; boot.textContent = en() ? e : s; } };
const start = async () => {
  if (!(() => { try { const c = document.createElement('canvas'); return c.getContext('webgl2') || c.getContext('webgl'); } catch { return null; } })()) return sayBoot("This browser can't show the plane in 3D. Try an up-to-date Chrome, Edge, Firefox or Safari.", 'Este navegador no puede mostrar el avión en 3D. Prueba con Chrome, Edge, Firefox o Safari al día.');
  for (let k = 0; !(window.plane && window.plane.radio); k++) { if (k === 900) sayBoot("This is taking longer than usual. Reload the page if it doesn't show up.", 'Está tardando más de lo normal. Recarga la página si no aparece.'); await new Promise((r) => setTimeout(r, 50)); }
  const P = window.plane;
  const view = P._view, first = get(LS.cur) == null && !get(LS.seen);
  const T = await fetch(new URL('/static/plane/data/types.json', location.href)).then((r) => r.json()).then((j) => new Map(renombra('types', Array.isArray(j) ? j : j.types).map((t) => [t.id, t]))).catch(() => new Map());
  const TEL = matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600, step = (v) => Math.min(3, Math.max(1, Math.round(+v) || 1));
  const S = { stage: step(get(LS.stage, 1)), flow: false, sheets: null, sheetKey: '', busy: false, bedOwn: false, how: laserOn() ? 'laser' : TEL ? 'trace' : 'pdf', got: get(LS.got, ''), fail: '' };      // got: la huella del avión cuyos archivos ya bajaste · fail: la descarga que no terminó
  const D = () => P.design(), foam = () => P.method() === 'foamboard', balsa = () => P.method() === 'balsa', print = () => P.method() === 'print3d', plates = () => foam() || balsa() && P.balsa.state().shown, simple = () => H.classList.contains('simple');
  // los avisos de siempre hablan de «paso 4» y «paso 5», que en Simple no existen: se quitan los que salgan al hacer fn
  const quiet = (fn) => { const was = new Set($$('#toasts .toast')), r = fn(); if (simple()) $$('#toasts .toast:not(.err)').forEach((e) => { if (!was.has(e)) e.remove(); }); return r; };
  const type = () => T.get((D().assist || {}).type) || null;

  // ------------------------------------------------------------------ barra: interruptor y compartir
  const sw = document.createElement('div');
  sw.id = 'ui-sw'; sw.className = 'u-seg'; sw.setAttribute('role', 'group'); sw.setAttribute('aria-label', 'Cuántas opciones se ven');
  sw.innerHTML = '<button type="button" data-ui="simple" data-tip="Tres pasos: elegir, hacer y armar. Tu avión sigue igual.">Modo simple</button><button type="button" data-ui="full" data-tip="Todas las medidas. Tu avión sigue igual.">Modo avanzado</button>';
  const swTel = document.createElement('button'); swTel.type = 'button'; swTel.id = 'ui-tel'; swTel.textContent = 'Modo simple'; swTel.onclick = () => setUi(simple() ? 'full' : 'simple'); $('#view').append(swTel);      // (en el teléfono, sobre el avión: el de la barra va en el menú)
  const sh = $('#b-share'); sh.hidden = false; $('#p-ui').after(sw); window.barra.seat();      // (en pantalla pequeña, el interruptor va en el menú: bar.js)
  function setUi(m) {
    const on = m !== 'full', was = simple();
    H.classList.toggle('simple', on); put(LS.ui, on ? 'simple' : 'full');
    $$('button', sw).forEach((b) => b.setAttribute('aria-pressed', String((b.dataset.ui === 'simple') === on))); swTel.textContent = on ? 'Avanzado' : 'Modo simple'; try { sessionStorage.setItem('mech3d.ui.visit', on ? 'simple' : 'full'); } catch { /* sin sitio para guardar: se pregunta otra vez */ }
    if (was === on && setUi.done) return; setUi.done = true;
    if (on) { P.viewMode('solid'); P.cutMode(false); pin(S.stage === 3); parts(false); P.stepId(print() && S.stage === 2 ? 'print' : 'wing'); } else { pin(null); P.parts.close(); P.parts.show(); P.explode(false); inside(false); P.stepId(S.stage === 1 ? 'wing' : foam() ? 'foam-plans' : balsa() ? 'balsa-files' : 'print'); }
    paint(true); setTimeout(() => P.view(on ? 'iso' : 'fit'), 80);
  }
  sw.onclick = (e) => { const b = e.target.closest('[data-ui]'); if (!b) return;
    if (full()) FULL[full()](); $$('.menu.open').forEach((m) => m.classList.remove('open')); setUi(b.dataset.ui); };
  // en pantallas pequeñas, Avanzado enseña un panel cada vez: el de los pasos o el de los datos
  const mt = document.createElement('div');
  mt.id = 'm-tabs'; mt.setAttribute('role', 'group'); mt.setAttribute('aria-label', 'Panel que se ve');
  mt.innerHTML = `<button type="button" data-mt="left" aria-pressed="true">${ic('lapiz', 's')} Diseñar</button><button type="button" data-mt="right" aria-pressed="false">${ic('datos', 's')} Datos</button>`;
  $('#left').before(mt);
  mt.onclick = (e) => { const b = e.target.closest('[data-mt]'); if (!b) return; document.body.classList.toggle('mt-right', b.dataset.mt === 'right'); $$('button', mt).forEach((x) => x.setAttribute('aria-pressed', String(x === b))); };

  // el idioma, dentro del menú ☰ cuando la barra no tiene sitio para sus botones
  const ml = document.createElement('div');
  ml.className = 'm-lang u-seg'; ml.setAttribute('data-no-i18n', ''); ml.setAttribute('translate', 'no'); ml.innerHTML = '<button type="button" data-l="en">English</button><button type="button" data-l="es">Español</button>';
  ml.onclick = (e) => { const b = e.target.closest('[data-l]'); if (b && window.i18n) window.i18n.set(b.dataset.l); };
  { const m = $('#m-sitio'), l = $('#bar .logo'), to = l && l.getAttribute('href'); if (m) m.append(ml);
    if (m && to && to !== '/avion') { const a = document.createElement('a'); a.className = 'm-home u-mi'; a.href = to; a.innerHTML = `${ic('inicio')}<span>Página de inicio</span>`; m.prepend(a); } }      // (en la aplicación local no hay página de inicio)

  // la marca del equilibrio sólo en el paso 3; al volver a «Todas las opciones» queda como la tenías
  let marks = null;
  function pin(on) { const b = $('#v-marks'); if (!b) return; if (on == null) { if (marks == null) return; on = marks; marks = null; } else if (marks == null) marks = b.classList.contains('on'); const keep = marks ?? on; if (b.classList.contains('on') !== on) b.click(); put('mech3d.plane.marks', keep); }

  // ------------------------------------------------------------------ panel y botones de la vista
  const box = document.createElement('aside');
  box.id = 'simple'; box.setAttribute('aria-label', 'Tu avión, paso a paso');
  $('#left').before(box);
  const vb = document.createElement('div');
  vb.id = 's-view'; vb.className = 'u-flota'; vb.setAttribute('role', 'toolbar'); vb.setAttribute('aria-label', 'Vista');
  vb.innerHTML = `<button type="button" class="u-ib" data-s="inside" aria-pressed="false"${tip('Piel transparente: se ven los refuerzos', { n: 'Interior' })}>${ic('ver')}<span class="n">Interior</span></button><button type="button" class="u-ib" data-s="apart" aria-pressed="false"${tip('Separa las piezas para ver cuáles son', { n: 'Despiece' })}>${ic('separar')}<span class="n">Despiece</span></button><button type="button" class="u-ib" data-s="fit"${tip('', { n: 'Ver el avión entero' })}>${ic('encuadrar')}</button>`;
  $('#view').append(vb);
  function inside(on) {
    const f = $('#foam-inside'), now = plates() ? !!(f && f.classList.contains('on')) : P.viewMode() === 'xray';
    if (on == null) on = !now; if (on !== now) { if (plates()) f.click(); else P.viewMode(on ? 'xray' : 'solid'); }
    return on;
  }
  const paintView = () => { const f = $('#foam-inside'); $('[data-s="inside"]', vb).setAttribute('aria-pressed', String(plates() ? !!(f && f.classList.contains('on')) : P.viewMode() === 'xray')); const a = $('[data-s="apart"]', vb), on = !!P.explode(); if (a.getAttribute('aria-pressed') !== String(on)) { a.setAttribute('aria-pressed', String(on)); a.innerHTML = `${ic(on ? 'juntar' : 'separar')}<span class="n">Despiece</span>`; a.dataset.tip = on ? 'Vuelve a poner cada pieza en su sitio' : 'Separa las piezas para ver cuáles son'; } };

  // ------------------------------------------------------------------ las tres pantallas
  const row = (h, body, cls = '') => `<section class="s-sec ${cls}">${h ? `<h3>${h}</h3>` : ''}${body}</section>`;
  const opts = (L, v) => L.map(([k, t]) => `<option value="${k}" ${k === v ? 'selected' : ''}>${esc(t)}</option>`).join('');
  /* el aviso de lo que no va, arriba del todo; si todo va bien, una línea al final */
  function checks() {
    const W = P.warnings().filter((c) => c.lvl === 'warn'), w = W.find((c) => c.fix) || W[0], big = print() && P.stats().not_fitting;
    if (big && !(w && w.fix)) return row('', tooBig(big));      // (el aviso de siempre manda a botones de Avanzado; aquí se arregla con uno)
    return w ? row('', warn(esc(w.msg), w.fix ? btn('fix', 'Arreglar') : btn('full', 'Ver en Avanzado'))) : '';
  }
  const manual = () => { const A = D().assist; return A && A.auto ? Object.values(A.auto).filter((v) => v === false).length : 0; };
  function plane1() {
    const d = D(), t = type(), sp = +d.wing.span, lo = Math.min(sp, t ? t.span.min : 600), hi = t ? t.span.max : 2000, no = balsa() && !P.balsa.support().ok, bad = no ? '' : checks();
    return `<section class="s-sec s-plane"><div><h2><b${window.shared ? window.shared.raw(d.name) : ''}>${esc(d.name || 'Mi avión')}</b></h2><small>${t ? `<span>${esc(t.name)}</span> · <span>${{ g: 'Fácil', b: 'Medio', y: 'Exigente', r: 'Experto' }[t.lvl] || ''}</span>${t.beta ? ` · ${lab('Beta', 'Diseño nuevo: faltan pruebas. Si lo haces, cuéntanos cómo te fue.')}` : ''}` : ''}</small></div>${btn('gallery', 'Cambiar', { i: 'avion', c: '', h: 'Otro avión de la galería' })}</section>${bad}`
      + (window.tengo ? window.tengo.fila() : '') + `<section class="s-sec"><div class="s-size"><h3>${lab('Tamaño', 'De punta a punta de las alas')}</h3><output for="s-span">${cm(sp)}</output><input type="range" class="rng" id="s-span" min="${lo}" max="${hi}" step="10" value="${sp}" style="--pct:${((sp - lo) / (hi - lo) * 100).toFixed(1)}%" aria-label="Tamaño: de punta a punta de las alas"></div></section>`
      + row('Material', `<div class="u-tres s-how">${['print3d', 'foamboard'].map((k) => op(k, HOW[k][0], HOW[k][1], P.method() === k, { h: HOW[k][2] })).join('')}${balsaBtn()}</div>${no ? P.balsa.html.make(tel) : ''}`)
      + row('Partes del avión', `${P.parts.tiles()}${manual() ? `<p class="u-leg s-man">${ic('lapiz', 's')}${lab('Medidas a mano', 'Pusiste medidas en Avanzado. Se conservan al cambiar el tamaño o las partes.')}</p>` : ''}`)
      + (bad || no ? '' : good('Todo encaja'));
  }
  /* cuántas salen, y verlas */
  const tally = (n, what, small, b) => `<div class="s-big" aria-live="polite"><b>${n}</b><span>${what}${small ? `<small>${small}</small>` : ''}</span>${b}</div>`;
  const phoneBtn = () => (tel && CM ? btn('topc', 'Abrir en el computador', { i: 'computador', c: 'u-l u-w' }) : '');
  function make2() {
    const d = D(); if (balsa()) return P.balsa.html.make(tel) + (P.balsa.support().ok ? phoneBtn() : '');
    if (foam()) {
      const f = LF.view(d.foam || {}), b = (f.sheet || []).map(Math.round).join('x'), L = BOARDS.some((q) => q[0] === b) ? BOARDS : [...BOARDS, [b, `${f.sheet[0] / 10} × ${f.sheet[1] / 10} cm`]], n = S.sheets;
      const many = S.how === 'laser' ? LF.rest() : S.how !== 'pdf' ? '' : S.err ? warn(esc(S.err), btn('again', 'Reintentar')) : n ? tally(n, n === 1 ? 'plancha' : 'planchas', '', btn('sheets', 'Verlas', { i: 'ver', c: '' })) : '<div class="s-big" aria-live="polite"><span class="spin"></span><span>Calculando las planchas…</span></div>';
      const ways = [op('how', 'Regla', 'regla', S.how === 'trace', { v: 'trace', h: 'Dibujas las piezas en la plancha, punto por punto. Sin imprimir nada.' }), op('how', 'Plantillas', 'papel', S.how === 'pdf', { v: 'pdf', h: 'Hojas a tamaño real, para pegar en la plancha y calcar.' })], ray = LF.option() ? op('how', 'Láser', 'laser', S.how === 'laser', { v: 'laser', h: 'Para una cortadora láser. Beta.' }) : '';
      return row(lab('Método', 'Cómo pasas las piezas a la plancha'), `<div class="${ray ? 'u-tres' : 'u-dos'}">${(TEL ? ways : ways.reverse()).join('')}${ray}</div>
          ${S.how === 'pdf' ? `<label class="s-inline">Papel <select id="s-page">${opts([['Letter', 'Carta'], ['A4', 'A4'], ['Full', 'Plancha completa']], f.page)}</select></label>` : ''}`)
        + LF.top() + row('Plancha', `<select id="s-board" aria-label="Tamaño de la plancha">${opts(L, b)}</select><div class="u-seg s-seg" role="group" aria-label="Grosor">${[3, 5, 6].map((t) => `<button type="button" data-s="thick" data-v="${t}" aria-pressed="${+f.thickness === t}">${t} mm</button>`).join('')}</div>`) + many
        + (tel && S.how === 'trace' ? btn('pdf', 'Descargar planos (PDF)', { i: 'bajar', c: 'u-l u-w' }) : '');
    }
    const q = d.print, bed = q.bed.map((v) => Math.round(v)).join('x'), known = BEDS.some((x) => x[0] === bed) && !S.bedOwn, s = P.stats(), bad = s.not_fitting, real = !!P.real();
    return (bad ? row('', tooBig(bad)) : '')
      + row('Impresora', `<select id="s-bed" aria-label="Impresora">${opts([...BEDS, ['own', 'Otra medida…']], known ? bed : 'own')}</select>${known ? '' : `<div class="s-bed3">${['Ancho', 'Profundidad', 'Alto'].map((l, i) => `<label>${l}<input type="number" data-bed="${i}" min="100" max="1000" step="1" value="${Math.round(q.bed[i])}"> mm</label>`).join('')}</div>`}`)
      + row('Plástico', `<div class="u-tres">${[['lwpla', 'LW-PLA', 'ligero', 'Vuela mejor. Pide ajustar la temperatura.'], ['pla', 'PLA', 'rígido', 'El más fácil de imprimir. Pesa más.'], ['petg', 'PETG', 'resistente', 'Aguanta golpes y sol. Pesa más.']].map(([k, t, m, h]) => op('mat', t, '', q.material === k, { v: k, small: m, h, c: 's-low' })).join('')}</div>`)
      + row('Laminador', `<div class="u-tres">${PR.PROGS.map(([k, t, , h]) => op('prog', t, '', PR.prefs().prog === k, { v: k, h, c: 's-low' })).join('')}</div>${PR.loose() ? '' : PR.tune('data-s', tip)}`)
      + (!PR.loose() ? '' : row('Formato', `<div class="u-tres">${[['stl', 'STL', 'para imprimir', 'El que abre cualquier laminador.'], ['step', 'STEP', 'para CAD', 'Para modificar las piezas en un programa de CAD.'], ['both', 'Los dos', '', 'Cada pieza en STL y en STEP. Ocupa más.']].map(([k, t, m, h]) => op('fmt', t, '', get('mech3d.plane.fmt', 'stl') === k, { v: k, small: m, h, c: 's-low' })).join('')}</div>`))
      + tally(s.pieces, 'piezas', `≈ ${num(s.print_g)} g`, btn('real', real ? 'Vista normal' : 'Verlas', { i: real ? 'ocultar' : 'ver', c: '', h: real ? 'Vuelve al avión pintado' : 'Prepara las piezas terminadas para verlas antes de bajarlas', more: S.busy ? 'disabled' : '' }))
      + (bad ? '' : good('Caben todas')) + phoneBtn();
  }
  /* «Partirlas» sólo sirve si los cortes están puestos a mano. Con los cortes en automático, lo que no cabe es ancho de ala o de cola: ahí la salida es otro tamaño. */
  function tooBig(n) {
    const d = D(), t = type(), auto = ((d.assist || {}).auto || {}).cuts, tried = S.cut === `${d.wing.span}|${d.print.bed}`, no = `${n} ${n === 1 ? 'pieza no cabe' : 'piezas no caben'} en tu impresora.`;
    if (!auto && !tried) return warn(no, btn('cut', 'Partirlas'));
    if (+d.wing.span > (t ? t.span.min : 600) + 5) return warn(no, btn('shrink', 'Reducir el avión', { more: S.busy ? 'disabled' : '' }));
    return warn(`<span>${no}</span> <span>Prueba con otro avión, una impresora más grande o foamboard.</span>`, btn('gallery', 'Cambiar avión'));
  }
  const settled = async () => { await new Promise((r) => setTimeout(r, 120)); for (let k = 0; k < 300 && !P.ready(); k++) await new Promise((r) => setTimeout(r, 50)); };
  async function shrink() {
    for (let k = 0; k < 6; k++) {
      const L = P.pieces().filter((q) => !q.fits_bed), d = D(), t = type(), [bx, by] = d.print.bed, m = Math.min(bx, by) - 4, lo = t ? t.span.min : 600; if (!L.length || +d.wing.span <= lo) break;
      const s = Math.min(0.97, ...L.map((q) => { const [a, b] = [+q.print_size[0], +q.print_size[1]].sort((x, y) => y - x); return Math.max(m / a, m * Math.SQRT2 / (a + b)); }));       // de lado o en diagonal sobre la cama
      resize(Math.max(lo, Math.floor(d.wing.span * Math.max(0.6, s) / 10) * 10)); await settled(); if (P.stats().not_fitting && !((D().assist || {}).auto || {}).cuts) { P.autoCuts(); await settled(); }
    }
    const n = P.stats().not_fitting; note(n ? 'Sigue sin caber. Prueba con otro avión o una impresora más grande.' : `Ahora mide ${cm(+D().wing.span)} y cabe en tu impresora.`);
  }
  function build3() {
    if (balsa() && !P.balsa.support().ok) return P.balsa.html.make(tel);
    const s = P.stats(), le = Math.round(Math.abs(s.cg_from_le ?? 0)), B = P.balance && P.balance(), rows = (P.calcs && P.calcs()) || [], el = (rows.find((r) => r.g === 'elec') || {}).now || '', sv = P.radio.state().servos, say = B && B.say;
    const buy = el ? `<ul class="s-buy">${el.split(' · ').map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : '<p class="u-leg">Elige un avión de la galería para ver su motor y su batería.</p>';
    const rods = print() && P.hinges && Object.keys(P.hinges().pin).length, two = twinY(D());
    const how = balsa() ? P.balsa.html.plan() : foam() ? btn('guide', 'Guía para imprimir', { i: 'guia', c: 'u-l u-w', h: 'PDF: cortar, doblar y pegar, un dibujo por paso' }) : `<p class="u-leg">${rods ? 'Mete las varillas que marca la guía del ZIP antes de pegar.' : 'Sigue la guía del ZIP.'}</p>`;
    // dónde va la batería y cuánto plomo: la frase corta de equilibrio.js; la larga, en su ayuda. Mientras esté aquí [data-plomo], la tarjeta de equilibrio no repite los gramos (equipo3d.js)
    const b = say && say.breve, fuera = b && say.lvl === 'warn' && !b.plomo ? warn(esc(b.texto)) : '', bat = !b || fuera ? '' : say.lvl === 'wait' ? `<p>${esc(b.texto)}</p>`
      : `<p${b.plomo ? ' data-plomo' : ''}>${lab(esc(b.bateria || b.plomo), say.text)}${b.bateria && b.plomo ? ` <span style="white-space:nowrap">+ <span>${esc(b.plomo)}</span></span>` : ''}.</p>`;
    return row(balsa() || foam() ? 'Armado' : rods ? lab('Pegado', 'Los alerones, el elevador y el timón giran sobre una varilla. Casi todas entran por la punta.') : 'Pegado', how)
      + row('Revisión', `${warn(`${lab('Beta:', 'Medidas calculadas; faltan pruebas de vuelo. Cuéntanos cómo te fue.')} <span>pésalo y empieza en un sitio abierto.</span>`, CM && CM.feedback ? `<button type="button" class="u-b u-t" data-cm="fb">${ic('comentar', 's')}<span>Contar cómo voló</span></button>` : '')}
        <div class="s-cg">${ic('equilibrio')}<div><p>Equilíbralo con dos dedos, a <b><button type="button" class="u-lab"${tip(`Sujétalo bajo las alas, en la franja verde del dibujo. Debe quedar recto; si cae de cola, mueve ${two ? 'las dos baterías' : 'la batería'} hacia delante.`)}>${le} mm</button></b> ${(s.cg_from_le ?? 0) >= 0 ? 'por detrás' : 'por delante'} del borde de ataque, en la raíz.</p>${bat}</div></div>${fuera}${two ? warn('<span>Si se para un motor, corta el gas y planea: el avión gira hacia ese lado. Carga las dos baterías a la vez y aterriza antes de que se agoten.</span>') : ''}
        ${balsa() ? btn('servos', 'Ver servos', { i: 'mandos', c: 'u-l u-w', h: 'Dónde va cada uno, y acostado o de pie' }) : btn('servos', sv || !D().radio ? 'Probar servos' : 'Colocar servos', { i: 'mandos', c: 'u-l u-w', h: 'Los motores que mueven los alerones, el elevador y el timón' })}`)
      + row('Lista de compra', (window.shop && window.shop.html()) || buy);
  }
  const shopBtn = () => (window.shop ? `<button type="button" class="u-b u-l u-w s-shop" data-shop="open">${ic('comprar')}<span>Lista de compra</span></button>` : '');
  const NAMES = ['Tu avión', 'Hacerlo', 'Armarlo'];
  // versión pública (community.js): donar y, en el teléfono, mandarse el avión al computador; siempre a la vista en el paso de armarlo
  const CM = window.M3D_COMMUNITY || null, tel = TEL, giving = () => !!(CM && (CM.wallets || CM.donate)), HELP = 'Ayúdanos a comprar una impresora 3D';
  const donBtn = (t = HELP) => btn('donate', t, { i: 'donar', c: 'u-don s-don', h: t === HELP ? '' : HELP });
  const extra = () => (CM && S.stage === 3 && (tel || giving()) ? `<div class="s-extra">${tel ? btn('topc', 'Abrir en el computador', { i: 'computador', c: 'u-t' }) : ''}${giving() ? donBtn(tel ? 'Donar' : HELP) : ''}</div>` : '');
  /* ya bajaste los archivos de ESTE avión: se queda hasta que cambies algo */
  const got = () => !!S.got && S.got === mark(D());
  const gotBox = () => `<section class="s-got"><p role="status">${ic('listo')}<span>${print() ? 'Piezas descargadas' : 'Planos descargados'}</span></p>${print() && !PR.loose() ? '<small class="s-3mf">Abre el .3mf del ZIP y empieza por la placa 1.</small>' : ''}<div>${window.shop ? shopBtn() : btn('stage', 'Lista de compra', { i: 'comprar', v: 3 })}${btn(mainGet(), 'Descargar otra vez', { i: 'bajar', more: S.busy ? 'disabled' : '' })}</div>${giving() ? donBtn() : ''}</section>`;
  const mainGet = () => (print() ? 'zip' : foam() ? (S.how === 'laser' ? 'laser' : 'pdf') : goBalsa()[0]);
  const failBox = () => (S.fail ? `<div class="u-av mal s-fail" role="alert">${ic('aviso')}<div>${S.fail === 'real' ? 'No se pudieron preparar las piezas.' : 'No terminó la descarga.'}</div>${btn(S.fail, 'Reintentar')}</div>` : '');
  // el tercer botón: en gris y con «aún no» si este avión no sale en balsa (al tocarlo explica por qué: balsaui.js)
  const balsaBtn = () => { const ok = P.balsa.support().ok; return op('balsa', HOW.balsa[0], HOW.balsa[1], balsa(), { h: ok ? HOW.balsa[2] : 'Este avión no sale en balsa.', small: ok ? '' : 'aún no', c: ok ? '' : 'no' }); };
  /* el botón amarillo: [qué hace, texto, icono delante, icono detrás, ayuda, data-v] */
  const goBalsa = () => { const ok = P.balsa.support().ok, L = P.balsa.params().cut === 'laser'; return !ok ? ['gallery', 'Cambiar avión', 'avion'] : S.stage === 3 ? ['balfold', 'Armar paso a paso', 'guia'] : L ? ['balzip', 'Descargar para láser', 'bajar', '', 'ZIP con un archivo por plancha'] : ['balpdf', 'Descargar plantillas', 'bajar', '', 'PDF a tamaño real']; };
  const goMain = (done) => (done ? ['stage', 'Armarlo', '', 'siguiente', '', 3] : S.stage === 1 ? ['next', 'Hacerlo', '', 'siguiente'] : balsa() ? goBalsa()
    : S.stage === 2 ? (print() ? ['zip', 'Descargar piezas', 'bajar', '', 'Un ZIP con las piezas listas para imprimir y la guía de pegado'] : S.how === 'laser' ? ['laser', 'Descargar para láser', 'bajar', '', 'ZIP con un archivo por plancha'] : S.how === 'pdf' ? ['pdf', 'Descargar plantillas', 'bajar', '', 'PDF a tamaño real'] : ['trace', 'Empezar a dibujar', 'regla'])
      : foam() ? ['fold', 'Armar parte por parte', 'guia'] : ['apart', P.explode() ? 'Juntar piezas' : 'Ver despiece', P.explode() ? 'juntar' : 'separar']);
  let last = '', holding = false;
  function paint(force) {
    if (!simple() || holding) return;
    const f = foam(), no = balsa() && !P.balsa.support().ok, done = S.stage === 2 && !no && got(), two = S.stage === 2 && !done && !no;
    const body = (done ? gotBox() : '') + [plane1, make2, build3][S.stage - 1]() + (S.stage === 2 && !no && !done ? shopBtn() : ''), [go, t, i, z, h, v] = goMain(done);
    const html = `<nav class="s-tabs" role="tablist" aria-label="Pasos">${NAMES.map((n, k) => `<button type="button" role="tab" data-s="stage" data-v="${k + 1}" aria-selected="${S.stage === k + 1}"><i>${k + 1}</i>${n}</button>`).join('')}</nav>
      ${get(LS.mine) ? (window.shared && window.shared.strip()) || `<div class="s-guest"><span>Avión compartido</span>${btn('mine', 'Volver al mío')}${btn('keep', 'Quedarme con este')}</div>` : window.shared ? window.shared.strip() : ''}
      <div class="s-body">${body}</div>
      <footer class="s-foot">${failBox()}<div class="s-go ${two ? 'two' : ''}"><button type="button" class="u-b u-cta u-g u-w primary" data-s="${go}" ${v ? `data-v="${v}"` : ''}${tip(h || '')} ${S.busy || /^bal/.test(go) && !P.balsa.state().sheets || go === 'laser' && !LF.ready() ? 'disabled' : ''}>${S.busy && S.stage === 2 ? '<span class="spin sm"></span>' : i ? ic(i) : ''}<span>${t}</span>${z ? ic(z) : ''}</button>${two ? btn('stage', 'Armarlo', { v: 3, f: 'derecha', h: 'Armado, revisión y lista de compra' }) : ''}</div>${extra()}</footer>`;
    paintView();
    if (html === last && !force) return;
    const act = document.activeElement, key = act && box.contains(act) ? (act.id ? `#${act.id}` : act.dataset.s ? `[data-s="${act.dataset.s}"]${act.dataset.v ? `[data-v="${act.dataset.v}"]` : ''}` : act.dataset.part ? `.ptile[data-part="${act.dataset.part}"]` : act.dataset.cm ? `[data-cm="${act.dataset.cm}"]` : act.dataset.shop ? `[data-shop="${act.dataset.shop}"]${act.dataset.v ? `[data-v="${act.dataset.v}"]` : ''}` : '') : '', top = ($('.s-body', box) || {}).scrollTop || 0;
    box.innerHTML = html; last = html; $('.s-body', box).scrollTop = top; if (key) { let e = $(key, box); if (!e || e.disabled) e = $('.s-tabs [aria-selected=true]', box); if (e) e.focus({ preventScroll: true }); }      // (el botón tocado ya no está: el foco pasa al paso donde quedó, no al principio de la página)
    if (S.stage === 2 && f && S.how === 'pdf') askSheets();
  }
  async function askSheets(force) {
    const { name: _n, paint: _p, ...d } = D(), k = JSON.stringify(d); if (!force && k === S.sheetKey) return; S.sheetKey = k; S.err = ''; if (S.sheets != null) { S.sheets = null; paint(true); }      // otro avión: el número de antes ya no vale
    try { const p = await P.foamPlans(); if (S.sheetKey !== k) return; S.sheets = p && p.sheets ? p.sheets.length : 0; if (!S.sheets) S.err = 'No se pudieron calcular las planchas.'; } catch (e) { S.err = String(e.message || e); }
    paint(true);
  }
  function stage(n) {
    S.stage = n; S.fail = ''; H.dataset.stage = n; put(LS.stage, n); document.dispatchEvent(new Event('m3d:stage')); pin(n === 3); parts(false); P.explode(false); if (P.real()) P.real(false); if (n !== 2) P.plansView({ open: false });
    P.stepId(print() && n === 2 ? 'print' : 'wing'); paint(true); { const e = $('.s-body', box); if (e) e.scrollTop = 0; } setTimeout(() => P.view('iso'), 60);
  }
  function parts(on) { P.parts.show(false); if (on) P.parts.open('layout'); else P.parts.close(); }        // (sin guardarlo: lo que esconde Simple no es una elección para Avanzado)
  /* cambiar el tamaño conservando lo que cambiaste. set('wing.span') recalcula lo que está en AUTO, pero no los largueros ni el nombre (medido: a 1,2 m seguía
     con un tubo de 6 mm cuando toca de 8): si siguen siendo los del tipo, se ponen los del tamaño nuevo. Todo en un solo paso de deshacer. */
  function resize(v) {
    const t = type(), w = P.live(), J = JSON.stringify, a = +w.wing.span; if (a === v) return;        // P.live(): el diseño de verdad; lo que se cambia aquí entra en el mismo paso de deshacer que P.set()
    const old = t && P.gallery.model(t.id, a), now = t && P.gallery.model(t.id, v);
    if (old && now) {                                  // los largueros y el nombre no se recalculan solos: si siguen siendo los del tipo, se ponen los del tamaño nuevo
      for (const k of ['wing', 'wing2', 'wing3', 'htail', 'vtail']) if (w[k] && now[k] && old[k] && J(w[k].spars) === J(old[k].spars)) w[k].spars = now[k].spars;
      if (w.wing.joiner && old.wing.joiner && J(w.wing.joiner) === J(old.wing.joiner)) w.wing.joiner = now.wing.joiner;
      if (w.name === old.name) w.name = now.name;
    }
    if (!(w.assist && w.assist.auto && w.assist.auto.wing) && !w.wing.spanPolicy) w.wing.spanPolicy = 'ar';   // ala puesta a mano: sin esto las cuerdas se quedan fijas y un ala pequeña sale rechoncha
    P.set('wing.span', v);
  }
  // «Trazar» guarda su propia plancha: se le da la del panel al entrar y, si la cambiaste allí, el panel la toma al salir
  let tracing = false;
  new MutationObserver(() => {
    const on = document.body.classList.contains('trace-on');
    if (tracing && !on && foam()) { const q = P.trace.data(), f = D().foam || {}, r = Math.round; if (q && q.sheet && q.sheet.w && (r(q.sheet.w) !== r(f.sheet[0]) || r(q.sheet.h) !== r(f.sheet[1]))) { S.sheets = null; P.set('foam.sheet', [q.sheet.w, q.sheet.h]); } if (q && +q.thickness && +q.thickness !== +f.thickness) P.set('foam.thickness', +q.thickness); }
    tracing = on;
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  function fix() {
    const W = P.warnings().filter((c) => c.lvl === 'warn'), w = W.find((c) => c.fix); if (!w) return;
    const b = $$('#stats [data-act="fix"]').find((x) => x.dataset.fix === JSON.stringify(w.fix));
    if (b) b.click(); else for (const [p, v] of Object.entries(w.fix.set)) P.set(p, v);
  }
  const LF = createFoamLaser({ P, S, paint: (f) => paint(f), phone: TEL });      // láser para foamboard (laserfoam.js)
  async function busy(fn) { S.busy = true; paint(true); try { await fn(); } catch { /* el aviso lo da plane.js */ } finally { S.busy = false; paint(true); } }

  // ------------------------------------------------------------------ Mis aviones: nunca se pierde uno al cambiar a otro (lo usa también shared.js)
  const obj = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : {}), clone = (o) => JSON.parse(JSON.stringify(o));
  const savedAll = () => obj(get(LS.saved)), nameOf = (n) => (window.shared && window.shared.nameOf ? window.shared.nameOf(n) : n);
  const isSaved = (m) => { const A = savedAll(); return Object.keys(A).find((n) => A[n] && A[n].design && mark(A[n].design) === m) || ''; };
  /* en qué paso va: en Avanzado no hay pasos 1-2-3, se deduce de la pantalla y nunca se le quita uno que ya tenía (la misma regla que saveLocal() de plane.js) */
  const stageOf = () => (simple() ? S.stage : Math.max(S.stage, ['print', 'foam-plans', 'balsa-files'].includes(P.stepId()) ? 2 : 1));
  const noRoom = () => note(en() ? "This browser couldn't save your airplane. Download the design from the menu first." : 'Este navegador no pudo guardar tu avión. Descarga antes el diseño desde el menú.', 'err');
  /* la lista del menú ☰ (la misma que pinta plane.js, que sólo la rehace al guardar desde el propio menú) */
  function menuList() {
    const A = savedAll(), N = Object.keys(A).sort((a, b) => ((A[b] || {}).t || 0) - ((A[a] || {}).t || 0)), box = $('#saved-list'); if (!box) return;
    box.innerHTML = N.length ? N.map((n) => `<div class="srow"><button type="button" data-open="${esc(n)}">${esc(n)}<small>${new Date((A[n] || {}).t || 0).toLocaleDateString('es-ES')}</small></button><button type="button" class="x" data-del="${esc(n)}" title="Borrar" aria-label="Borrar">${ic('borrar', 's')}</button></div>`).join('') : '<div class="muted pad">Ningún avión guardado</div>';
  }
  function saveCopy(d, st = 1) {
    const A = savedAll(), base = String(d.name || '').trim() || (en() ? 'My airplane' : 'Mi avión'); let n = base; for (let k = 2; A[n]; k++) n = `${base} (${k})`;
    A[n] = { design: d, t: Date.now(), stage: step(st) }; if (!put(LS.saved, A)) return false;
    menuList(); note(en() ? `«${nameOf(n)}» saved in My planes` : `«${n}» guardado en Mis aviones`); return true;
  }
  /* que esté en «Mis aviones»: si ya está igual, sólo se apunta por dónde va */
  function keep(d, st) { const n = isSaved(mark(d)); if (!n) return saveCopy(d, st); const A = savedAll(); if (A[n].stage !== step(st)) { A[n].stage = step(st); put(LS.saved, A); } return true; }
  /* el de otra persona, tal como lo publicó en la Comunidad */
  const theirs = (m) => { const now = obj(get(LS.now)); return !!now.h && now.h === m; };
  /* un tipo de la lista recién elegido, sin tocar: se vuelve a sacar con un toque */
  const HOWS = ['build', 'foam', 'print', 'balsa', 'balanceLab'], bare = (d) => { d = clone(d); for (const k of HOWS) delete d[k]; return mark(d); };
  function plain(d) { const t = type(); if (!t || S.stage !== 1 || !simple()) return false; try { return bare(fillDefaults(clone(P.gallery.model(t.id, +d.wing.span)))) === bare(d); } catch { return false; } }
  /* antes de cambiar de avión: guarda el que hay (y el tuyo, si estabas viendo el de otra persona). false: el navegador no deja guardar y no hay que cambiar nada */
  function stash() {
    const g = get(LS.mine), d = D(); if (g && !keep(g, get(LS.mineStage, 1))) { noRoom(); return false; }
    if (get(LS.cur) != null && !theirs(mark(d)) && !plain(d) && !keep(d, stageOf())) { noRoom(); return false; }
    put(LS.mine, null); put(LS.mineStage, null); return true;
  }
  const goStage = (n) => { S.flow = false; H.classList.remove('s-flow'); if (simple()) stage(step(n)); else { S.stage = step(n); put(LS.stage, S.stage); P.stepId(S.stage === 1 ? 'wing' : foam() ? 'foam-plans' : balsa() ? 'balsa-files' : 'print'); } };
  /* «Volver al mío»: si al de otra persona le cambiaste algo, tu versión queda guardada */
  function back() {
    const g = get(LS.mine), d = D(), m = mark(d), was = get(LS.linkH); if (!g) return true;
    if (was && m !== was && !theirs(m) && !keep(d, stageOf())) { noRoom(); return false; }
    const st = get(LS.mineStage, S.stage); put(LS.mine, null); put(LS.mineStage, null); P.load(own(g)); goStage(st); return true;
  }
  // quedarse con el avión de un enlace no borra el tuyo: pasa a «Mis aviones»
  function keepMine() { const g = get(LS.mine); if (g && !keep(g, get(LS.mineStage, 1))) { noRoom(); return false; } put(LS.mine, null); put(LS.mineStage, null); put(LS.linkH, null); if (g) P.stepId(P.stepId()); return true; }
  /* abre uno guardado, en su paso. '' si no está o está roto */
  function openSaved(n) {
    const A = savedAll(), x = Object.prototype.hasOwnProperty.call(A, n) && A[n]; let d = null; try { cleanDesign(x.design, { file: true }); d = own(clone(x.design)); } catch { return ''; }
    if (get(LS.mine) || mark(d) !== mark(D())) { if (!stash()) return 'no'; P.load(d); put(LS.cur, P.live()); }
    put(LS.now, null); goStage(x.stage); return 'ok';
  }

  // ------------------------------------------------------------------ descargas: cómo acabó cada una
  const count = (e, v) => { if (window.community && window.community.seen) window.community.seen(e, v); };
  function ended(ok, a) {
    S.fail = ok ? '' : a; if (!ok) count('fail', a === 'real' ? 'pieces' : a);
    if (ok && a !== 'real' && a !== 'guide') { S.got = mark(D()); put(LS.got, S.got); }
    if (ok && a === 'zip') setTimeout(() => $$('#toasts .toast.ok').forEach((e) => { if (/\.zip/.test(e.textContent)) e.remove(); }), 0);      // (ya lo dice el panel, y ahí no se va solo)
    paint(true); if (ok && got()) $('.s-body', box).scrollTop = 0;
  }
  /* planos y balsa: esas funciones contestan {ok}; su aviso técnico no se enseña en Simple */
  async function fetching(a, fn) {
    const was = new Set($$('#toasts .toast')); let r = null; S.fail = '';
    await busy(async () => { r = await fn(); }); if (simple()) $$('#toasts .toast.err').forEach((e) => { if (!was.has(e)) e.remove(); });
    if (!r || !r.ok) return ended(false, a);
    if (window.inapp && window.inapp.held(() => ended(true, a))) return;      // navegador de TikTok, Instagram…: todavía no bajó nada (inapp.js pregunta antes)
    ended(true, a);
  }
  document.addEventListener('m3d:export', (e) => { const { ok, what } = e.detail || {}; if (!simple()) { if (!ok) count('fail', what); return; } if (what === 'zip' || !ok) ended(!!ok, what === 'zip' ? 'zip' : 'real'); });      // (plane.js: el ZIP y las piezas)

  async function act(a, v, b) {
    if (a === 'donate') { if (window.community) window.community.donate(); } else if (a === 'topc') { if (window.community) window.community.pc(); }
    else if (a === 'stage') stage(+v); else if (a === 'next') stage(2); else if (a === 'gallery') P.gallery.open({});
    else if (a === 'balsa') quiet(() => P.balsa.pick(() => { S.sheets = null; paint(true); }));
    else if (a === 'balzip' || a === 'balpdf') await fetching(a, () => P.balsa.get(a === 'balzip' ? 'svg' : 'templates')); else if (a === 'balfold') await P.balsa.fold();
    else if (a === 'print3d' || a === 'foamboard') { quiet(() => P.method(a)); if (a === 'foamboard') paper(); S.sheets = null; paint(true); }
    else if (a === 'parts') { if (D().type === 'flying_wing') { P.gallery.open({}); return; } parts(!P.parts.isOpen()); }
    else if (a === 'fix') fix(); else if (a === 'full') setUi('full'); else if (a === 'cut') { const d = D(); S.cut = `${d.wing.span}|${d.print.bed}`; P.autoCuts(); await settled(); paint(true); } else if (a === 'shrink') await busy(shrink);
    else if (a === 'fmt') { put('mech3d.plane.fmt', v); const e = $('#exp-fmt'); if (e) e.value = v; S.got = ''; put(LS.got, null); paint(true); }      // (exportZip lee primero ese campo)
    else if (a === 'prog' || a === 'pr-layer' || a === 'pr-brim') { PR.setPref(a.replace('pr-', ''), v); S.got = ''; put(LS.got, null); paint(true); }
    else if (a === 'mat') P.set('print.material', v); else if (a === 'thick') { S.sheets = null; P.set('foam.thickness', +v); paint(true); }
    else if (a === 'zip') { if ($('#busy').hidden) { if (S.fail) { S.fail = ''; paint(true); } $('#b-export-top').click(); } }       // (un segundo toque mientras se prepara pedía otro)
    else if (a === 'real') { S.fail = ''; if (P.real()) P.real(false); else await busy(() => P.build()); paint(true); }
    else if (a === 'pdf' || a === 'guide') await fetching(a, () => P.foamDownload(a));
    else if (a === 'how') { LF.how(v); S.how = v; paint(true); } else if (a === 'laser') await fetching(a, () => LF.get('svg')); else if (a === 'trace') { const f = D().foam; await P.trace.setup({ sheet: f.sheet.map(Math.round), thickness: +f.thickness }); P.trace.open(); count('draw'); } else if (a === 'sheets') P.plansView({ open: true }); else if (a === 'again') askSheets(true);
    else if (a === 'fold') { await P.fold.open(); for (let k = 0; P.fold.state().loading && k < 600; k++) await new Promise((r) => setTimeout(r, 100)); if (P.fold.state().open && P.fold.showParts) P.fold.showParts(true); }
    else if (a === 'servos' && balsa()) P.radio.open('place');
    else if (a === 'servos') { const n = ((D().radio || {}).servos || []).length; P.radio.open(n ? 'test' : 'place'); if (!n) { await P.radio.auto(); P.radio.tab('test'); } }
    else if (a === 'apart') { P.explode(!P.explode()); paint(true); } else if (a === 'inside') { inside(); paintView(); } else if (a === 'fit') P.view('iso');
    else if (a === 'mine') { back(); paint(true); } else if (a === 'keep') { keepMine(); paint(true); }
    void b;
  }
  for (const e of [box, vb]) e.addEventListener('click', (ev) => { const b = ev.target.closest('[data-s]'); if (b && !b.disabled) act(b.dataset.s, b.dataset.v, b); });
  box.addEventListener('pointerdown', (e) => { if (e.target.type === 'range') holding = true; });
  addEventListener('pointerup', () => { if (holding) setTimeout(() => { holding = false; paint(); }, 0); });
  box.addEventListener('input', (e) => { const t = e.target; if (t.id !== 's-span') return; t.style.setProperty('--pct', `${((t.value - t.min) / (t.max - t.min) * 100).toFixed(1)}%`); $('output', t.closest('.s-size')).textContent = cm(+t.value); });
  box.addEventListener('change', (e) => {
    const t = e.target;
    if (t.id === 's-span') resize(+t.value);
    else if (t.id === 's-bed') { S.bedOwn = t.value === 'own'; if (!S.bedOwn) P.set('print.bed', t.value.split('x').map(Number)); paint(true); }
    else if (t.dataset.bed) { const b = D().print.bed.slice(); b[+t.dataset.bed] = Math.min(1000, Math.max(100, +t.value || b[+t.dataset.bed])); S.bedOwn = true; P.set('print.bed', b); }
    else if (t.id === 's-board') { S.sheets = null; LF.sheet(t.value.split('x').map(Number)); paint(true); }
    else if (t.id === 's-page') P.set('foam.page', t.value);
  });
  const paper = () => { const f = D().foam || {}; if (!get(LS.ui + '.paper')) { put(LS.ui + '.paper', 1); if (!US) { if (f.page !== 'A4') P.set('foam.page', 'A4'); P.set('foam.sheet', [500, 700]); } else if (f.page !== 'Letter') P.set('foam.page', 'Letter'); } };

  // ------------------------------------------------------------------ al entrar, siempre (una vez por visita): ¿avanzado o simple? Por defecto, avanzado (pedido de la persona dueña, 24 dic)
  let asked = (() => { try { return !!sessionStorage.getItem('mech3d.ui.visit') || /[?&]ui=(simple|full)\b/.test(location.search); } catch { return false; } })(), asking = null, listo = false;
  function ask() {
    if (asked) return Promise.resolve();
    if (asking) return asking;
    const q = document.createElement('dialog'); q.id = 's-modo'; q.setAttribute('aria-labelledby', 's-modo-t');
    q.innerHTML = `<h2 id="s-modo-t">Modo</h2>
      <button type="button" class="u-b u-cta u-g u-w" data-q="full" autofocus><span><b>Avanzado</b><small>Todas las opciones</small></span></button>
      <button type="button" class="u-b u-l u-w" data-q="simple"><span><b>Simple</b><small>Tres pasos</small></span></button>`;
    asking = new Promise((ok) => {
      q.onclick = (e) => { const b = e.target.closest('[data-q]'); if (b) q.close(b.dataset.q); };
      q.onclose = () => { asked = true; setUi(q.returnValue === 'simple' ? 'simple' : 'full'); q.parentNode.removeChild(q); ok(); };
    });
    document.body.append(q); q.showModal(); return asking;
  }
  const lejos = () => H.classList.contains('sh-on') || !!(window.tengo && window.tengo.abierta());      // (en Comunidad o en «Lo que tengo» aún no está en el taller: se pregunta al llegar)
  new MutationObserver(() => { if (listo && !asked && !lejos()) ask(); }).observe(H, { attributes: true, attributeFilter: ['class'] });

  // ------------------------------------------------------------------ primera vez: 1 avión (la galería) → 2 tamaño y 3 cómo se hace (esta ventana)
  const dlg = document.createElement('dialog'); dlg.id = 's-start'; dlg.setAttribute('aria-labelledby', 's-start-t'); document.body.append(dlg);
  function sizes() { const t = type(), q = t ? t.span : { min: 600, def: +D().wing.span, max: 2000 }, r = (v) => Math.round(Math.min(q.max, Math.max(q.min, v)) / 50) * 50; return [['Pequeño', r(q.def * 0.8), 'Menos material'], ['Recomendado', q.def, 'El tamaño ideal de este avión'], ['Grande', r(q.def * 1.25), 'Más tranquilo; pide más material']].filter((x, i, L) => L.findIndex((y) => y[1] === x[1]) === i); }
  function step2() {
    const d = D(), sp = +d.wing.span;
    const ok = P.balsa.support().ok;
    dlg.innerHTML = `<h2 id="s-start-t">${esc(d.name)}</h2><h3>${lab('Tamaño', 'De punta a punta de las alas')}</h3><div class="u-tres">${sizes().map(([t, v, h]) => `<button type="button" class="u-op" data-z="${v}" aria-pressed="${v === sp}"${tip(h)}><span>${t}</span><small>${cm(v).replace(' (', '<br>(')}</small></button>`).join('')}</div>
      <h3>Material</h3><div class="s-hows">${Object.entries(HOW).map(([k, [t, i, h]]) => `<button type="button" class="u-op ${k === 'balsa' && !ok ? 'no' : ''}" data-m="${k}"${tip(k === 'balsa' && !ok ? 'Este avión no sale en balsa.' : h)}>${ic(i)}<span>${t}</span>${k === 'balsa' && !ok ? '<small class="ny">aún no</small>' : ''}</button>`).join('')}</div>
      <button type="button" class="u-b u-t s-back" data-b="1">${ic('anterior', 's')}<span>Cambiar avión</span></button>`;
    if (!dlg.open) dlg.showModal();
    const on = $('[data-z][aria-pressed=true]', dlg); if (on) on.focus();
  }
  dlg.onclick = (e) => {
    const z = e.target.closest('[data-z]'), m = e.target.closest('[data-m]');
    if (z) { const t = type(); if (t) P.chooseType(t.id, +z.dataset.z); else P.set('wing.span', +z.dataset.z); step2(); }
    else if (m && m.dataset.m === 'balsa') P.balsa.pick(() => { S.flow = false; dlg.close(); H.classList.remove('s-flow'); stage(2); });
    else if (m) { S.flow = false; dlg.close(); quiet(() => P.method(m.dataset.m)); if (m.dataset.m === 'foamboard') paper(); H.classList.remove('s-flow'); stage(2); $('.s-foot .primary', box).focus({ preventScroll: true }); }
    else if (e.target.closest('[data-x]')) dlg.close();
    else if (e.target.closest('[data-b]')) { dlg.close(); P.gallery.open({}); }
  };
  dlg.addEventListener('cancel', () => { S.flow = false; H.classList.remove('s-flow'); stage(1); });
  const gal = $('#gal');
  gal.addEventListener('close', () => setTimeout(() => { if (S.flow && !dlg.open && simple() && !(window.tengo && window.tengo.abierta())) { if (!type()) P.chooseType('trainer'); step2(); } }, 60));      // elegido (o cerrado: sigue con el que hay)

  // ------------------------------------------------------------------ compartir
  const travel = () => { const d = D(); if (!(d.build && d.build.method)) d.build = { ...(d.build || {}), method: P.method() }; return d; };       // (sin esto, quien lo abre lo vería hecho como su último avión)
  const shared = () => document.dispatchEvent(new Event('m3d:shared'));       // (community.js)
  sh.onclick = async () => {
    const u = `${location.origin}${location.pathname}#p=${await encode(travel())}`;
    compartir({ by: sh, u, name: window.shared ? window.shared.nameOf(D().name) : D().name, com: window.shared && window.M3D_SHARED ? () => window.shared.publish() : null, ok: shared });
  };
  function note(t, kind = 'ok') { const e = document.createElement('div'); e.className = `toast ${kind}`; e.setAttribute('role', 'status'); if (t.includes('«')) e.setAttribute('data-no-i18n', ''); e.innerHTML = `<span>${esc(t)}</span>`; $('#toasts').append(e); setTimeout(() => e.remove(), 6000); }
  async function fromLink() {
    if (!/^#p=/.test(location.hash)) return false;
    const h = location.hash, at = new URLSearchParams(location.search).get('s'); history.replaceState(null, '', location.pathname);
    let was = null; const had = get(LS.mine);
    try { const d = cleanDesign(await readHash(h)), mine = get(LS.cur); was = D(); if (mine && !get(LS.mine)) { put(LS.mine, mine); put(LS.mineStage, S.stage); } put(LS.seen, 1); P.gallery.close(); put(LS.linkH, null);
      put(LS.trying, 1); P.load(d);                                  // si este avión dejara la página sin responder, al recargar vuelve el tuyo (lo hace el <script> de index.html)
      (async () => { for (let k = 0; k < 600 && !P.ready(); k++) await new Promise((r) => setTimeout(r, 100)); if (P.ready()) { put(LS.trying, null); await new Promise((r) => setTimeout(r, 500)); if (get(LS.mine) || !mine) put(LS.linkH, mark(D())); } })();
      S.flow = false; H.classList.remove('s-flow'); const to = at === '2' ? 2 : 1;                 // (&s=2: «Mandar a mi computador» abre donde estabas)
      if (simple()) stage(to); else { S.stage = to; put(LS.stage, to); if (get(LS.mine)) keepMine(); }        // en Avanzado no hay panel Simple que pintar ni franja «avión compartido»: el tuyo se guarda y se avisa
      return true; }
    catch (e) { console.warn('enlace', e); if (was) { P.load(was); put(LS.trying, null); put(LS.mine, had); if (!had) put(LS.mineStage, null); } const q = document.createElement('div'); q.className = 'toast err'; q.setAttribute('role', 'alert'); q.innerHTML = '<span>El enlace está incompleto. Cópialo entero.</span>'; $('#toasts').append(q); setTimeout(() => q.remove(), 9000); return false; }
  }

  // ------------------------------------------------------------------ desde la página de inicio: #new=<tipo>&span=<mm>&make=<forma> · #open · #open=<nombre> · #feedback · #donate. Y desde la ayuda: #ir=<clave de indice_txt.js>
  const WAY = /^#(new=|open(=|$)|feedback$|donate$|ir=[\w:]+$)/;
  let pide = '', dentro = false;      // adónde pide ir #ir=; dentro: el taller ya terminó de abrirse
  async function vePedido() { const k = pide; if (!k) return; pide = ''; await ask(); for (let n = 0; !window.indice && n < 100; n++) await new Promise((r) => setTimeout(r, 100)); if (window.indice) await window.indice.ir(k); }
  /* true: ya hay un avión en pantalla y no hace falta la galería */
  async function fromHome() {
    const h = location.hash; if (!WAY.test(h)) return false;
    history.replaceState(null, '', location.pathname);                       // recargar no crea otro
    if (H.classList.contains('sh-on') && window.shared) await window.shared.close(); if (full()) FULL[full()]();
    if (h === '#feedback' || h === '#donate') {
      for (let k = 0; !window.community && k < 100; k++) await new Promise((r) => setTimeout(r, 100)); const c = window.community; if (!c || !CM) return false;
      if (h === '#donate') c.donate(); else c.open(); while ($('#cm[open]')) await new Promise((r) => setTimeout(r, 200)); return false;
    }
    if (/^#ir=/.test(h)) { pide = h.slice(4); S.flow = false; H.classList.remove('s-flow'); if (dentro) await vePedido(); return true; }      // (al llegar de fuera, start() lo atiende al final)
    if (/^#open/.test(h)) {
      let n = ''; try { n = decodeURIComponent(h.slice(6)); } catch { n = '?'; }
      if (n) { if (!openSaved(n)) { note(en() ? "That airplane is not in this browser." : 'Ese avión no está en este navegador.', 'warn'); return get(LS.cur) != null; } return true; }
      if (get(LS.mine)) return back(); if (get(LS.cur) == null) return false; goStage(S.stage); return true;
    }
    const q = new URLSearchParams(h.slice(1)), t = T.get(q.get('new')); if (!t || !t.span) return false;
    await ask();
    const mm = Math.round(+q.get('span')) || 0, make = q.get('make'), sp = mm > 0 ? Math.min(t.span.max, Math.max(t.span.min, mm)) : t.span.def;
    if (!stash()) return true;
    S.flow = false; H.classList.remove('s-flow'); if (dlg.open) dlg.close(); P.gallery.close();      // (S.flow, antes de tocar nada: al cerrarse la galería abriría la ventana de tamaño)
    put(LS.linkH, null); put(LS.now, null); P.chooseType(t.id, sp, q.get('tengo') && window.tengo ? window.tengo.toma(t.id, sp) : {});
    if (make === 'foamboard') { quiet(() => P.method('foamboard')); paper(); } else if (make === 'balsa' && P.balsa.support().ok) quiet(() => P.balsa.pick()); else quiet(() => P.method('print3d'));
    put(LS.cur, P.live());      // ya: plane.js espera un rato, y quien vuelve enseguida al inicio lo perdía
    S.sheets = null; S.fail = ''; goStage(2); return true;
  }
  addEventListener('hashchange', () => { if (/^#p=/.test(location.hash)) fromLink(); else fromHome(); });

  // salir al inicio no pierde el último cambio (plane.js lo guarda con 0,4 s de espera). Y al volver con «atrás» a una página congelada, si entretanto se abrió otro avión, se carga lo que hay
  let touched = 0, left = null; const raw = () => { try { return localStorage.getItem(LS.cur); } catch { return null; } };
  for (const e of ['pointerup', 'keyup', 'change']) addEventListener(e, () => { touched = Date.now(); }, true);
  addEventListener('pagehide', () => { if (Date.now() - touched < 3000 && raw() != null) put(LS.cur, P.live()); left = raw(); });
  addEventListener('pageshow', (e) => { if (e.persisted && raw() !== left) location.reload(); });

  // ------------------------------------------------------------------ «atrás» (navegador, teléfono, tableta) cierra la pantalla abierta en vez de salir del taller
  const FULL = { 'ind-on': () => window.indice.cierra(), 'trace-on': () => P.trace.close(), 'fold-on': () => P.fold.close(), 'radio-on': () => P.radio.close() }, full = () => Object.keys(FULL).find((c) => document.body.classList.contains(c));
  let deep = false; const inHist = () => !!(history.state && history.state.m3d);
  new MutationObserver(() => {
    if (full()) { if (!deep) { deep = true; if (!inHist()) history.pushState({ m3d: 1 }, ''); } }
    else if (deep) setTimeout(() => { if (deep && !full()) { deep = false; if (inHist()) history.back(); } }, 400);        // (con espera: de «Armar» a «Trazar» se pasa cerrando uno y abriendo otro)
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  /* lo que se acaba de cerrar devuelve ya su entrada del historial: lo siguiente puede poner la suya (indice.js) */
  async function suelta() { for (let k = 0; full() && k < 10; k++) await new Promise((r) => setTimeout(r, 50)); if (!deep || full()) return; deep = false; if (!inHist()) return; const p = new Promise((r) => { addEventListener('popstate', r, { once: true }); setTimeout(r, 900); }); history.back(); await p; }
  addEventListener('popstate', () => { if (!deep || inHist()) return; deep = false; const k = full(); if (k) FULL[k](); });

  // ------------------------------------------------------------------ en Simple: sin menú del botón derecho ni atajos de una tecla
  addEventListener('contextmenu', (e) => { if (simple() && e.target.closest && e.target.closest('#view')) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  addEventListener('keydown', (e) => { if (simple() && /^[1-6c]$/i.test(e.key) && !e.ctrlKey && !e.metaKey && !/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && !/(radio|fold|trace)-on/.test(document.body.className)) e.stopImmediatePropagation(); }, true);
  let t = 0; const later = () => { clearTimeout(t); t = setTimeout(() => paint(), 90); };
  for (const ev of ['pieces', 'show', 'alt', 'explode']) view.on(ev, later);
  addEventListener('mech3d-lang', () => paint(true));
  document.addEventListener('m3d:balance', () => { if (S.stage === 3) later(); });      // (plane.js: ya se sabe lo que pesan los planos)
  document.addEventListener('m3d:shop', () => { if (S.stage > 1) paint(true); });      // (shop.js: cambió el nivel o lo que ya tienes)
  document.addEventListener('m3d:balsa', () => paint(true));      // (balsaui.js: llegaron las planchas o cambió algo)
  $('#d-name').addEventListener('change', () => paint(true));

  P.simple = { ui: setUi, stage, resize, state: () => ({ ...S, simple: simple(), foam: foam(), mine: !!get(LS.mine) }), link: async () => `#p=${await encode(travel())}`, act, stash, back, keep, keepMine, saveCopy, isSaved, savedAll, openSaved, stageOf, noRoom, menuList, mark, suelta };
  if (asked) setUi(H.classList.contains('simple') ? 'simple' : 'full');
  else $$('button', sw).forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.ui === 'full')));
  H.classList.add('s-ready');
  if (window.M3D_SHARED && /^#(a=|community$|mine$)/.test(location.hash)) await import('./shared.js').then((m) => m.arrive()).catch(() => {});      // (comunidad)
  const linked = await fromLink() || await fromHome() || !!(window.tengo && window.tengo.abierta());
  listo = true; if (!lejos()) await ask();
  { const c = D().cuts || {}; if (get(LS.cur) == null && !['wing', 'fuselage'].some((k) => (c[k] || []).length)) P.autoCuts(); }      // (quien recarga sin haber elegido: el avión de muestra salía sin cortar)
  if (!linked && first && get(LS.cur) == null && !lejos()) { if (simple()) { S.flow = true; H.classList.add('s-flow'); } if (!$('#gal').open) P.gallery.open({}); }
  if (simple()) stage(S.stage);
  dentro = true; await vePedido();
};
start().catch((e) => { console.error('modo simple', e); H.classList.remove('simple'); H.classList.add('s-ready'); });      // si algo falla, queda la página completa, nunca una vacía
