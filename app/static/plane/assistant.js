// Taller de aviones RC — grupos AUTO/MANUAL (se marca sólo lo puesto a mano, con un botón para volver al cálculo) y el panel «Fuentes» (anexo 4 §B y §C). La ventana para elegir
// el avión es la galería (gallery.js). Los números salen de sizing.js; aquí sólo hay interfaz.
// plane.js llama a los ganchos api.hooks (antes de cada actualización y de cada commit) para recalcular lo que está en AUTO.
import * as SZ from './sizing.js?v=3';
import { clone } from './geom.js?v=3';
import { fieldValue, refreshField } from './fwpanels.js?v=2';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';

const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const fmt = (v, dec = 0) => (Number.isFinite(+v) ? (+v).toLocaleString('es-ES', { minimumFractionDigits: dec, maximumFractionDigits: dec }) : '—');
const ls = {
  get(k, f) { try { const v = localStorage.getItem(k); return v == null ? f : JSON.parse(v); } catch { return f; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* sin almacenamiento */ } },
};
const lab = (d, g) => String(SZ.labelOf(d, g)).replace('Fuselaje', 'Cuerpo').replace('fuselaje', 'cuerpo');      // (en la página, «cuerpo»)
const LSK = { calcs: 'mech3d.plane.calcs.open', seen: 'mech3d.plane.assist.seen' };

/* api = {getDesign(), replace(d, msg), getAf(id), commit(), update(), renderAll(), renderStep(), setStep(i), status(msg, kind), toast(msg, kind, ms), gallery, hooks: []} */
export function initAssist(api) {
  const ctx = () => ({ getAf: api.getAf, balance: api.balance });

  // ================================================================ AUTO / MANUAL: recálculo por dependencias
  let lastObj = api.getDesign(), base = SZ.snapshot(lastObj), dragging = false, pendingRender = false, busy = false;
  function pre(kind) {
    if (busy) return;
    const d = api.getDesign();
    if (d !== lastObj) { lastObj = d; base = SZ.snapshot(d); scheduleDecor(); return; }   // diseño nuevo (deshacer, abrir, plantilla): tal cual
    if (!SZ.assistOf(d)) { base = SZ.snapshot(d); return; }
    busy = true;
    try {
      SZ.syncPos(d);                                             // «Ala alta / media / baja» cambia la posición elegida
      const touched = SZ.touchedGroups(d, base, ctx());
      for (const g of touched) d.assist.auto[g] = false;
      const changed = SZ.applyAuto(d, ctx());
      base = SZ.snapshot(d);
      if (touched.length) {
        api.status(`${touched.map((g) => lab(d, g)).join(', ')}: a mano`);
      }
      if (changed.length) refreshFields(d, changed, kind);
      if (touched.length || changed.length) scheduleDecor();
    } finally { busy = false; }
  }
  api.hooks.push(pre);
  document.addEventListener('pointerdown', () => { dragging = true; }, true);
  document.addEventListener('pointerup', () => { dragging = false; if (pendingRender) { pendingRender = false; setTimeout(() => api.renderStep(), 0); } }, true);

  // pone en el panel los números que cambió el cálculo (sin redibujar los controles, para no cortar un arrastre)
  const VIRT = { 'wing.sweep': 'wing._sweep_deg', 'pod.x': 'pod._ahead' };
  function refreshFields(d, changed, kind) {
    for (const root of [$('#step-body'), $('#mass-box')]) {
      if (!root) continue;
      for (const p of changed) {
        for (const q of [p, VIRT[p]].filter(Boolean)) {
          const fld = root.querySelector(`.fld[data-p="${q}"]`);
          if (!fld) continue;
          const k = +((fld.querySelector('.num') || {}).dataset || {}).k || 1;
          refreshField(root, d, q, k);
        }
      }
    }
    if (changed.some((p) => p.startsWith('cuts.')) && $('#cut-lists')) {
      if (dragging || kind === 'update') pendingRender = true;
      else setTimeout(() => api.renderStep(), 0);
    }
  }

  // ---- marca de lo puesto a mano, al lado de su número
  const manBtn = (g, h) => `<button type="button" class="u-ib as-man-b as-auto-btn" data-as-auto="${g}"${tip(h, { n: 'Volver a automático' })}>${ic('automatico')}</button>`;
  let decoT = 0;
  function scheduleDecor() { if (!decoT) decoT = requestAnimationFrame(() => { decoT = 0; decorate(); renderCalcs(); }); }
  function recOf(d, g, cache) {
    if (!(g in cache)) { const r = SZ.computeAuto(d, ctx(), { only: [g] }); const t = clone(d); for (const [p, v] of Object.entries(r.vals)) setPathLocal(t, p, v); cache[g] = { vals: r.vals, d: t }; }
    return cache[g];
  }
  function decorate() {
    const d = api.getDesign(), A = SZ.assistOf(d), cache = {};
    for (const root of [$('#step-body'), $('#mass-box')]) {
      if (!root) continue;
      for (const fld of $$('.fld[data-p]', root)) {
        const p = fld.dataset.p, g = A ? SZ.groupOfPath(d, p) : null, auto = !!(g && A.auto[g]), man = !!(g && !A.auto[g]);
        fld.classList.toggle('as-fauto', auto); fld.classList.toggle('as-fman', man);
        const row = fld.querySelector('.as-man-b');
        if (man) {
          const R = recOf(d, g, cache), rv = fieldValue(R.d, { p }), num = fld.querySelector('.num'), k = +((num && num.dataset.k) || 1);
          const unit = (fld.querySelector('.nv i') || {}).textContent || '';
          const dec = num && String(num.step).includes('.') ? String(num.step).split('.')[1].length : 0;
          const cur = fieldValue(d, { p }), differs = typeof rv === 'number' && Math.abs(rv - cur) * k > 0.5 * (+((num && num.step) || 1));
          const say = differs ? `Recomendado: ${fmt(rv * k, dec)} ${unit}. Volver a automático.` : 'Puesta a mano. Volver a automático.', nv = fld.querySelector('.nv');
          if (row) { if (row.dataset.tip !== say) row.dataset.tip = say; if (row.dataset.asAuto !== g) row.dataset.asAuto = g; } else if (nv) nv.insertAdjacentHTML('afterbegin', manBtn(g, say));
        } else if (row) row.remove();
      }
    }
    // cortes: marca en la sección «Dónde cortar»
    const sum = $('#step-body details[data-sec="c-cuts"] > summary');
    if (sum) {
      let b = sum.querySelector('.as-sum');
      if (!A) { if (b) b.remove(); }
      else {
        if (!b) { b = document.createElement('span'); b.className = 'as-sum'; sum.firstElementChild ? sum.firstElementChild.after(b) : sum.append(b); }
        b.innerHTML = A.auto.cuts ? '' : manBtn('cuts', 'Puestos a mano. Volver a los cortes automáticos.');
      }
    }
  }
  function setPathLocal(o, path, v) {
    const ks = path.split('.'); let a = o;
    for (let i = 0; i < ks.length - 1; i++) a = a[ks[i]] = a[ks[i]] && typeof a[ks[i]] === 'object' ? a[ks[i]] : {};
    a[ks[ks.length - 1]] = clone(v);
  }

  // ↺ Auto / ✎ manual
  function setAuto(g, on) {
    const d = api.getDesign(), A = SZ.assistOf(d);
    if (!A) return null;
    const G = SZ.groupsOf(d), gs = g === 'all' ? G : [g];
    if (on && gs.includes('wing')) delete d.wing.spanPolicy;
    for (const x of gs) { if (!G.includes(x)) throw new Error('grupo desconocido: ' + x); d.assist.auto[x] = !!on; }
    api.commit();                                                // (el gancho recalcula lo que vuelve a AUTO)
    api.renderAll(); api.update();
    const names = gs.map((x) => lab(d, x)).join(', ');
    api.status(on ? `${names}: automático` : `${names}: a mano`);
    return clone(d.assist.auto);
  }
  function onClick(e) {
    const b = e.target.closest('[data-as-auto], [data-as-man], [data-as-open], [data-as-enable]');
    if (!b) return;
    e.preventDefault(); e.stopPropagation();
    if (b.dataset.asAuto) setAuto(b.dataset.asAuto, true);
    else if (b.dataset.asMan) setAuto(b.dataset.asMan, false);
    else if (b.dataset.asOpen != null) api.gallery.open({});
    else if (b.dataset.asEnable != null) enableOn(b.dataset.asEnable);
  }
  for (const id of ['#step-body', '#mass-box']) { const el = $(id); if (el) el.addEventListener('click', onClick, true); }

  // ================================================================ «Fuentes»: de dónde sale cada número (en «Datos», plegable)
  const rbody = $('#right .rbody');
  const calcs = document.createElement('details');
  calcs.id = 'calcs'; calcs.className = 'calcs';
  calcs.open = ls.get(LSK.calcs, false) === true;
  calcs.innerHTML = `<summary><span>Fuentes</span>${ic('abajo', 's')}</summary><div class="cx-cbody"></div>`;
  if (rbody) { const st = $('#stats', rbody); if (st) st.after(calcs); else rbody.append(calcs); }
  calcs.addEventListener('toggle', () => { ls.set(LSK.calcs, calcs.open); if (calcs.open) renderCalcs(); });
  calcs.addEventListener('click', onClick);
  let calcT = 0;
  function renderCalcs() {
    if (!calcs.open) return;
    clearTimeout(calcT);
    calcT = setTimeout(renderCalcsNow, 60);
  }
  const guessType = SZ.guessType;
  function renderCalcsNow() {
    const box = $('.cx-cbody', calcs), d = api.getDesign();
    let html = '';
    if (!d.assist || !SZ.typeOf(d.assist.type)) {
      const g = SZ.typeOf(guessType(d));
      html = `<p class="cx-cmuted">Tipo más parecido: <b>${esc(g.name.toLowerCase())}</b></p>
        <div class="cx-cbtns"><button type="button" class="u-b u-l" data-as-enable="${g.id}"${tip('Dice de dónde sale cada número y qué se recomienda. No cambia el avión.')}>Activar cálculos</button><button type="button" class="u-b u-l" data-as-open>${ic('avion', 's')}Elegir avión</button></div>`;
    } else if (!SZ.assistOf(d)) {
      const T = SZ.typeOf(d.assist.type);
      html = `<p class="cx-cmuted">Los cálculos son para otro tipo: <b>${esc(T.name.toLowerCase())}</b></p>
        <div class="cx-cbtns"><button type="button" class="u-b u-l" data-as-open>${ic('avion', 's')}Elegir avión</button><button type="button" class="u-b u-l" data-as-enable="${guessType(d)}"${tip('Con el tipo que tiene ahora. No cambia el avión.')}>Activar cálculos</button></div>`;
    } else {
      let ex = null;
      try { ex = SZ.explain(d, ctx()); } catch (err) { console.error(err); }
      if (!ex) html = '<p class="cx-cmuted">No hay cálculo para estas medidas.</p>';
      else {
        const A = SZ.assistOf(d), nMan = SZ.groupsOf(d).filter((g) => !A.auto[g]).length;
        html = `<div class="cx-chead"><b>${esc(ex.type.name)}</b> de ${fmt(+d.wing.span)} mm · ${nMan ? `${nMan} ${nMan === 1 ? 'grupo' : 'grupos'} a mano` : 'todo automático'}
          ${nMan ? `<button type="button" class="u-b u-l" data-as-auto="all">${ic('automatico', 's')}Calcular todo</button>` : ''}</div>`;
        html += ex.rows.map((r) => `<div class="cx-crow ${r.info ? 'cx-cinfo' : r.auto ? 'cx-cauto' : 'cx-cman'}">
          <div class="cx-ch"><span class="cx-cl">${esc(r.label)}</span>${r.info ? '' : r.auto ? `<button type="button" class="u-ib cx-cb" data-as-man="${r.g}"${tip('Dejan de recalcularse solos', { n: 'Fijar estos valores' })}>${ic('lapiz', 's')}</button>` : manBtn(r.g, 'Lo pusiste a mano')}</div>
          <div class="cx-ct">${esc(r.title)}</div>
          <div class="cx-cv">Ahora: <b>${esc(r.now)}</b>${!r.auto && !r.info && r.rec ? ` · <span class="${r.diff ? 'cx-crec' : ''}">recomendado: ${esc(r.rec)}</span>` : ''}</div>
          <p>${esc(r.text)}</p></div>`).join('');
        html += `<div class="cx-cbtns"><button type="button" class="u-b u-l" data-as-open>${ic('avion', 's')}Cambiar avión</button></div>`;
      }
    }
    box.innerHTML = html;
  }
  function enableOn(typeId) {
    const d = api.getDesign(), T = SZ.typeOf(typeId);
    if (!T) return;
    d.assist = { type: T.id, span: +d.wing.span, pos: SZ.posFromZ(d) || T.pos || null, auto: SZ.allAuto(false) };
    api.commit(); api.renderAll(); api.update();
    api.status(`Cálculos activados: ${T.name.toLowerCase()}`);
  }

  // decorar cada vez que plane.js redibuja el panel izquierdo, el peso o los datos de vuelo
  const mo = new MutationObserver(() => scheduleDecor());
  for (const id of ['#step-body', '#mass-box', '#stats']) { const el = $(id); if (el) mo.observe(el, { childList: true }); }

  // ================================================================ elegir otro avión (la ventana es gallery.js)
  function choose(typeId, span, opts = {}, msg = true) {
    const T = SZ.typeOf(typeId);
    if (!T) throw new Error('tipo desconocido: ' + typeId);
    const d = SZ.makeDesign(T.id, Math.round(+span || T.span.def), opts, ctx());
    api.replace(d, msg ? `«${d.name}» listo` : 'Diseño creado');
    api.setStep(0);
    ls.set(LSK.seen, 1);
    return d;
  }
  // primera visita (ningún avión guardado): la galería es la primera pantalla
  const first = (() => { try { return localStorage.getItem('mech3d.plane.current') == null && !localStorage.getItem(LSK.seen); } catch { return false; } })();
  if (first) setTimeout(() => { if (document.documentElement.classList.contains('s-off') && !document.querySelector('dialog[open]') && !ls.get(LSK.seen)) api.gallery.open({}); }, 250);
  const bg = $('#b-gallery'); if (bg) bg.addEventListener('click', () => api.gallery.open({}));
  const fNew = $('#f-new');
  if (fNew) { fNew.onclick = () => { $$('.menu.open').forEach((m) => m.classList.remove('open')); api.gallery.open({ fromNew: true }); }; }

  decorate(); renderCalcs();

  return {
    // anexo 4: window.plane.assistant(span, opts) → tipos con sus números (opts.open = abrir la ventana)
    assistant(span, opts = {}) {
      if (span == null || opts.open) api.gallery.open({ span });
      const b = Math.round(+(span ?? 1000));
      return SZ.assistant(b, { mass: opts.mass, bed: opts.bed }, ctx()).map((c) => ({
        id: c.id, name: c.name, kind: c.kind, who: c.who, numbers: c.numbers, electronics: c.elecText, warn: c.warn,
      }));
    },
    chooseType(typeId, span, opts = {}) { api.gallery.close(); return clone(choose(typeId, span, opts)); },
    auto(group, on) {
      const d = api.getDesign(), A = SZ.assistOf(d);
      if (group == null) return A ? clone(d.assist.auto) : null;
      if (on == null) return A ? (group === 'all' ? clone(d.assist.auto) : !!A.auto[group]) : null;
      return setAuto(group, on);
    },
    calcs: () => { const d = api.getDesign(); const ex = SZ.assistOf(d) ? SZ.explain(d, ctx()) : null; return ex ? ex.rows.map((r) => ({ ...r })) : null; },
    assistClose: () => api.gallery.close(),
  };
}
