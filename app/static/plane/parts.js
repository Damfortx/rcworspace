// Taller de aviones RC — partes del avión (contrato v3 §6.2): Alas · Forma · Cuerpo · Cola · Motor · Tren · Cabina · Colores. Cada una abre una hoja (hoja.js) con
// tarjetas donde se ve TU avión con esa parte cambiada (silueta real, no un icono); al tocar una se aplica ese mismo diseño. Lo demás se adapta sólo en los
// grupos que siguen en AUTO (sizing.js → variant()). En el computador la hoja va a la derecha del avión; en el teléfono sube desde abajo y tapa el panel, no el avión.
//   window.plane.parts.tiles() → el HTML de los ocho botones, para ponerlos donde haga falta (paso 1 de Simple, pestaña «Partes» de Avanzado): se atienden solos.
import * as SZ from './sizing.js?v=3';
import { FORMS, formsFor, isTwin, formIdOf, layoutEng, kindF, partWhy as porQueNo } from './sizing3.js?v=1';
// (sizing3.js, que es de cálculo, aún lo llama como antes)
const partWhy = (...a) => (porQueNo(...a) || '').replace('el cuerpo «Góndola y doble larguero»', 'el cuerpo «Doble viga»').replace('doble larguero', 'doble viga');
import { clone, layoutOf, tailType, isFW, effective, checks, wingKinds } from './geom.js?v=3';
import { silhouetteSvg } from './bodygeo.js?v=1';
import { catalog, listOf } from './catalog.js?v=1';
import { SCHEMES, PALETTES, paintOf, schemeSvg } from './paint.js?v=1';
import { $, $$, esc, lsGet, lsSet } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { hoja } from './hoja.js?v=1';

const LS = 'mech3d.plane.parts.bar';      // (la clave vieja, partsbar, quedó en «no» a quien entraba por Simple sin haberlo elegido)
const POS = { high: { name: 'Ala alta', desc: 'La más estable: el peso cuelga debajo del ala.' }, mid: { name: 'Ala media', desc: 'Neutra: vuela igual del derecho y del revés.' }, low: { name: 'Ala baja', desc: 'Más ágil y rápida; pide algo de diedro.' }, parasol: { name: 'En alto', desc: 'Sobre montantes, por encima del cuerpo.' } };
const LAYOUTS = { conventional: 'mono', biplane: 'biplane', triplane: 'triplane', canard: 'canard', tandem: 'tandem' };
/* nombres cortos: caben en una tarjeta y en un botón. Los demás salen del catálogo (data/*.json) */
const SHORT = {
  wing_layouts: { mono: ['Una'], canard: ['Alita delante'] },
  fuselages: { cabin: ['Avioneta'], barnstormer: ['Años 30'], airliner: ['De pasajeros'], amphibian: ['Anfibio'], flying_boat: ['Hidroavión'], profile: ['Plano (3D)'],
    twin_boom: ['Doble viga', 'Cuerpo corto con el motor detrás; la cola cuelga de dos tubos de carbono que salen del ala.'], pod_boom: ['Cuerpo y un tubo', 'Un cuerpo corto y un tubo de carbono como cola: ligero y barato de reparar.'] },
  tails: { conventional: ['Normal'], v: ['Cola en V'] }, engines: { nose: ['Delante'], pusher: ['Detrás'], pylon: ['En alto'], edf: ['Turbina dentro'], edf_pods: ['Turbinas fuera'] }, struts: { wing: ['Tornapunta'] },
};
const row = (k, id) => { const m = catalog[k][id] || {}, s = (SHORT[k] || {})[id] || []; return { id, name: s[0] || m.name || id, desc: s[1] || m.desc || '' }; };
/* el orden de las tarjetas: los cuerpos que más se buscan, en las dos primeras filas */
const BODIES = ['classic', 'cabin', 'sport', 'twin_boom', 'pod_boom', 'amphibian', 'duster', 'glider', 'old_glider', 'warbird', 'racer', 'barrel', 'barnstormer', 'flying_boat', 'jet', 'tube_jet', 'airliner', 'cargo', 'observer', 'whale', 'profile'];
const bodies = () => { const L = listOf('fuselages').map((f) => f.id); return [...BODIES.filter((k) => L.includes(k)), ...L.filter((k) => !BODIES.includes(k))]; };
const posOf = (d) => SZ.posFromZ(d) || (d.assist || {}).pos || 'high';
const strutOf = (d) => (d.struts && d.struts.on !== false ? d.struts.kind || 'N' : 'none');
/* Grupos de tarjetas de cada parte: {t: título, part: clave de variant(), pic: (opción, diseño) → [vista, cuánto del ancho se ve], tall: dibujo alto, opts(d), cur(d)}. Un solo dibujo por tarjeta: el que enseña esa parte */
export const PARTS = [
  { id: 'layout', ic: 'ala', t: 'Alas', cur: (d) => row('wing_layouts', LAYOUTS[layoutOf(d)] || 'mono').name, groups: [
    { part: 'layout', t: 'Número', pic: (v) => (/plane$/.test(v) ? ['front', 0.62] : ['top']), tall: true, opts: () => Object.entries(LAYOUTS).map(([id, k]) => ({ ...row('wing_layouts', k), id })), cur: (d) => (layoutOf(d) === 'tailless' ? 'conventional' : layoutOf(d)) },
    { part: 'pos', t: 'Altura', pic: () => ['front', 0.45], opts: () => Object.entries(POS).map(([id, v]) => ({ id, ...v })), cur: posOf },
    { part: 'struts', t: 'Montantes', pic: (v, d) => (/plane$/.test(layoutOf(d)) ? ['side'] : ['front', 0.6]), when: (d) => wingKinds(d).length > 1 || strutOf(d) !== 'none' || posOf(d) === 'high', opts: (d) => (['biplane', 'triplane'].includes(layoutOf(d)) ? ['I', 'N', 'V', 'X', 'none'] : ['none', 'wing']).map((id) => row('struts', id)), cur: strutOf },
  ] },
  { id: 'form', ic: 'forma', t: 'Forma', h: 'Forma del ala', cur: (d) => (FORMS[formIdOf(d, typeOfD(d))] || {}).name, groups: [{ part: 'form', pic: (v) => [/gull|poly/.test(v) ? 'front' : 'top'], tall: true, opts: (d) => formsFor(d).map((id) => ({ id, name: FORMS[id].name, desc: FORMS[id].desc })), cur: (d) => formIdOf(d, typeOfD(d)) }] },
  { id: 'fuselage', ic: 'fuselaje', t: 'Cuerpo', cur: (d) => (isTwin(d) ? '2 × ' : '') + row('fuselages', kindF(d)).name, groups: [
    { part: 'bodies', t: 'Número', seg: true, pic: () => ['lying'], opts: () => [{ id: 'one', name: 'Un cuerpo', ic: 'avion', desc: 'El avión de siempre.' }, { id: 'two', name: 'Dos cuerpos', ic: 'doscuerpos', desc: 'Dos cuerpos completos unidos por el ala y la cola, cada uno con su motor y su batería.' }], cur: (d) => (isTwin(d) ? 'two' : 'one') },
    { part: 'fuselage', t: 'Tipo', pic: (v) => [/_boom$/.test(v) ? 'lying' : 'side'], opts: () => bodies().map((id) => row('fuselages', id)), cur: kindF }] },
  { id: 'tail', ic: 'cola', t: 'Cola', cur: (d) => row('tails', tailType(d)).name, groups: [{ part: 'tail', pic: (v) => (v === 'none' ? ['top'] : ['front', 0.42]), tall: true, opts: () => listOf('tails').map((f) => row('tails', f.id)), cur: tailType }] },
  { id: 'engines', ic: 'motor', t: 'Motor', cur: (d) => row('engines', layoutEng(d)).name, groups: [
    { part: 'engines', pic: (v) => [/^(pusher|pylon|edf)$/.test(v) ? 'side' : 'top'], tall: true, opts: () => listOf('engines').map((f) => row('engines', f.id)), cur: layoutEng },
    { part: 'cowl', t: 'Carenado', pic: () => ['side'], when: (d) => layoutEng(d) === 'nose' && kindF(d) !== 'profile', opts: () => listOf('cowls').map((f) => row('cowls', f.id)), cur: (d) => effective(d).fuselage.cowl ? effective(d).fuselage.cowl.kind : 'none' }] },
  { id: 'gear', ic: 'tren', t: 'Tren', h: 'Tren de aterrizaje', cur: (d) => row('gears', (d.gear || {}).kind || 'none').name, groups: [{ part: 'gear', pic: () => ['side'], opts: () => listOf('gears').map((f) => row('gears', f.id)), cur: (d) => (d.gear || {}).kind || 'none' }] },
  { id: 'canopy', ic: 'cabina', t: 'Cabina', cur: (d) => { const c = effective(d).fuselage.canopy; return row('canopies', c && c.on ? c.kind : 'none').name; }, groups: [{ part: 'canopy', pic: () => ['side'], opts: () => listOf('canopies').map((f) => row('canopies', f.id)), cur: (d) => { const c = effective(d).fuselage.canopy; return c && c.on ? c.kind : 'none'; } }] },
  { id: 'paint', ic: 'pintura', t: 'Colores', cur: (d) => (d.paint ? (SCHEMES.find((s) => s.id === paintOf(d).scheme) || {}).name : 'Por defecto'), paint: true },
];
const typeOfD = (d) => (d.assist && SZ.typeOf(d.assist.type)) || SZ.typeOf('trainer');
export const partName = (part, val) => { for (const P of PARTS) for (const g of P.groups || []) if (g.part === part) { const o = g.opts({ wing: {} }).find?.((x) => x.id === val); if (o) return o.name; } return val; };

/* api = {getDesign(), getAf, apply(d, msg), status(msg, kind), onAirfoil(fn), openGallery()} */
export function initParts(api) {
  const view = $('#view'), box = document.createElement('section'), ID = 'partes', small = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)');
  box.id = 'parts'; box.className = 'pparts'; box.setAttribute('aria-label', 'Partes del avión'); box.innerHTML = '<div class="pbar"></div>'; view.append(box);
  const bar = $('.pbar', box), cache = new Map(), drawn = new Map(), sheet = () => { const h = document.getElementById(ID); return h && h.open ? h : null; };
  const saved = () => lsGet(LS, true) !== false;
  let on = saved(), cur = null, queue = [], T = 0, key = '', barT = 0, inset = false;
  const ctx = () => ({ getAf: api.getAf });
  const keyOf = () => { const { name, balanceLab, foam, balsa, build, ...r } = api.getDesign(); return JSON.stringify(r); };
  const sil = (d, v) => { try { return silhouetteSvg(d, api.getAf, { view: v, cls: 'psil v-' + v }); } catch (err) { console.warn('silueta', err); return ''; } };

  /* el dibujo de una tarjeta. k < 1: sólo el centro, para ver de cerca el cuerpo, la cola o los montantes. 'lying': desde arriba con el morro a la izquierda y las alas recortadas, así se leen los tubos y la cola */
  function draw(d, [v, k = 1]) {
    const lie = v === 'lying', s = sil(d, lie ? 'top' : v), m = /viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"/.exec(s); if (!m || (!lie && k === 1)) return s;
    const [x, y, w, h] = m.slice(1).map(Number), t = Math.min(w, h * 0.5); if (!lie) return s.replace(m[0], `viewBox="${x + w * (1 - k) / 2} ${y} ${w * k} ${h}"`);
    return s.replace(m[0], `viewBox="${y} ${-(x + w / 2 + t / 2)} ${h} ${t}"`).replace('<g ', '<g transform="rotate(-90)" ');
  }

  /* la hoja, donde no tape el avión: a la derecha de la vista (y el avión se corre a la izquierda) o, en el teléfono, debajo de ella */
  function place() {
    const h = cur && sheet(), wide = !!h && !small.matches, r = view.getBoundingClientRect(), full = r.width < 40 || r.height < 40;      // (con «Trazar» o «Armar» abiertos no hay vista)
    if (h) {
      h.style.left = h.style.top = ''; h.style.maxHeight = '';
      if (wide && !full) { const m = r.width > 900 ? 16 : 10, y = r.top + (document.documentElement.classList.contains('simple') || innerHeight < 860 ? m : 62); h.style.left = `${Math.max(8, r.right - h.offsetWidth - m)}px`; h.style.top = `${y}px`; const low = $('.prow', bar), end = low && low.offsetWidth ? low.getBoundingClientRect().top - 8 : innerHeight - 12; h.style.maxHeight = `${Math.max(240, end - y)}px`; }
      else if (small.matches && innerHeight > innerWidth) {        // (sube un poco sobre el avión si así cabe todo sin deslizar; si hay que deslizar igual, no lo tapa)
        const c = $('.u-hoja-c', h), alto = (mas) => { h.style.maxHeight = `${Math.min(innerHeight * 0.82, Math.max(340, innerHeight - r.bottom + mas))}px`; };
        alto(r.height > 260 ? 56 : 0); if (r.height > 260 && c && c.scrollHeight > c.clientHeight + 1) alto(0);
      }
    }
    const w = wide && r.width - h.offsetWidth > 260 ? h.offsetWidth + 20 : 0; view.classList.toggle('parts-side', !!w);
    if (api.view && w !== inset) { inset = w; const card = view.querySelector('.vcard:not([hidden])'); api.view.setInsets({ right: w || (card ? card.offsetWidth + 20 : 0) }); }
  }
  new ResizeObserver(() => { if (cur) { inset = null; place(); } }).observe(view); small.addEventListener('change', () => { drawBar(); if (cur) drawPop(); });

  // ------------------------------------------------------------------ los ocho botones
  const tile = (P, d) => `<button type="button" class="ptile u-pt" data-part="${P.id}" aria-haspopup="dialog" aria-expanded="${cur === P.id}">${ic(P.ic)}<span>${P.t}</span><small>${esc(P.cur(d) || '')}</small></button>`;
  const tiles = () => { const d = api.getDesign(); return isFW(d) ? '<p class="u-leg pfw">Un ala volante no tiene cola ni cuerpo.</p>' : `<div class="u-cuatro ptiles" role="group" aria-label="Partes del avión">${PARTS.map((P) => tile(P, d)).join('')}</div>`; };
  const mark = () => $$('.u-pt[data-part]', document).forEach((b) => b.setAttribute('aria-expanded', String(b.dataset.part === cur)));
  function drawBar() {
    const d = api.getDesign(), fw = isFW(d), hide = !on || small.matches || (api.compact && api.compact()) || view.classList.contains('plans-on') || view.classList.contains('exploring');
    view.classList.toggle('parts-on', !hide && !fw); view.classList.toggle('parts-off', hide || fw); if (fw) closePop();
    if (fw) { bar.innerHTML = `<button type="button" class="ptog u-b" data-pp="gal"${tip('Un ala volante no tiene cola ni cuerpo')}>${ic('avion')}Cambiar avión</button>`; return; }
    if (hide) { bar.innerHTML = `<button type="button" class="ptog u-b" data-pp="on"${tip('Alas, cuerpo, cola, motor, tren, cabina y colores')}>${ic('partes')}Cambiar partes</button>`; return; }
    const w = checks(d, api.getAf, []).filter((c) => c.lvl === 'warn'), fix = w.find((c) => c.fix) || w[0];
    bar.innerHTML = `${fix ? `<div class="pwarn u-av">${ic('aviso')}<div>${esc(fix.msg)}</div>${fix.fix ? `<button type="button" class="u-b u-l" data-pp="fix"${tip(fix.fix.label)}>Arreglar</button>` : ''}</div>` : ''}
      <div class="prow" role="toolbar" aria-label="Partes del avión">${PARTS.map((P) => tile(P, d)).join('')}<button type="button" class="u-ib phide" data-pp="off"${tip('', { n: 'Esconder esta fila' })}>${ic('abajo', 's')}</button></div>`;
    bar._fix = fix && fix.fix ? fix.fix : null;
  }
  const sync = () => { if (!barT) barT = setTimeout(() => { barT = 0; const k = keyOf() + (api.compact && api.compact() ? '·' : ''); if (k !== key) { key = k; drawBar(); if (cur) drawPop(); } }, dragging ? 260 : 60); };
  let dragging = false;
  addEventListener('pointerdown', () => { dragging = true; }, true); for (const n of ['pointerup', 'pointercancel']) addEventListener(n, () => { dragging = false; }, true);

  // ------------------------------------------------------------------ la hoja con las tarjetas
  /* el dibujo de antes se queda hasta que esté el nuevo: al elegir no parpadea nada */
  const card = (attr, on_, why, desc, svg, name) => `<button type="button" class="pcd u-tc" ${attr} aria-pressed="${on_}"${why ? ' aria-disabled="true"' : ''}${tip(why || desc)}><span class="si psv">${svg}</span><span>${esc(name)}</span></button>`;
  /* los que no van, si son muchos (con dos cuerpos, 13 de 21), plegados al final: que no parezca que la hoja está vacía. Un dibujo guardado de «no va aquí» no vale cuando sí va */
  const fold = (g, O) => g.part === 'fuselage' && O.filter((x) => x.why).length > 4;
  const cards = (g, c, O) => O.map(({ o, why }) => { const s = drawn.get(`${g.part}|${o.id}`); return card(`data-set="${g.part}" data-val="${o.id}"`, o.id === c, why, o.desc, s && (why || !/pno/.test(s)) ? s : '<span class="spin sm"></span>', o.name); }).join('');
  let last = null;
  function drawPop(by) {
    const P = PARTS.find((x) => x.id === cur), d = api.getDesign(); if (!P || isFW(d)) { closePop(); return; }
    const open_ = !!$('.pnom[open]', sheet() || document), live = P.paint ? [] : P.groups.filter((g) => !g.when || g.when(d)), L = live.map((g) => { const c = g.cur(d); return { g, c, L: g.opts(d).map((o) => ({ o, why: o.id === c ? '' : partWhy(d, g.part, o.id) })).sort((a, b) => !!a.why - !!b.why) }; });
    const man = SZ.assistOf(d) ? SZ.groupsOf(d).filter((g) => !SZ.assistOf(d).auto[g]).map((g) => SZ.labelOf(d, g)) : [];
    const h = hoja({ id: ID, t: P.h || P.t, by, w: 432, modal: false, cls: 'u-partes', close: shut, html: P.paint ? paintHtml(d) : `${L.map(({ g, c, L: O }) => g.seg ? `<div class="u-seg pseg" role="group" aria-label="${esc(g.t)}">${O.map(({ o, why }) => `<button type="button" data-set="${g.part}" data-val="${o.id}" aria-pressed="${o.id === c}"${why ? ' aria-disabled="true"' : ''}${tip(why || o.desc)}>${o.ic ? ic(o.ic) : ''}${esc(o.name)}</button>`).join('')}</div>` : `${g.t && L.filter((x) => !x.g.seg).length > 1 ? `<h3>${esc(g.t)}</h3>` : ''}<div class="u-tres ${g.tall ? 'tall' : ''}" role="group" aria-label="${esc(g.t || P.t)}">${cards(g, c, O.filter((x) => !fold(g, O) || !x.why))}</div>${fold(g, O) ? `<details class="pnom"${open_ ? ' open' : ''}><summary>${O.filter((x) => x.why).length} no disponibles</summary><div class="u-tres">${cards(g, c, O.filter((x) => x.why))}</div></details>` : ''}`).join('')}${man.length ? `<p class="u-leg">A mano: ${esc(man.join(', ').toLowerCase())}.</p>` : ''}` });
    if (!h.dataset.ready) { h.dataset.ready = '1'; h.addEventListener('click', pick); h.addEventListener('change', (e) => { const c = e.target.dataset.col; if (c) paint({ [c]: e.target.value }); }); }
    mark(); place(); if (by) { const c = $('.u-hoja-c', h), e = $('.pcd[aria-pressed=true]', h) || $('.pcd', h); if (e) e.focus({ preventScroll: true }); if (e && e.offsetTop + e.offsetHeight > c.scrollTop + c.clientHeight + c.offsetTop) e.scrollIntoView({ block: 'nearest' }); }
    else if (last) { const e = $(`[data-set="${last[0]}"][data-val="${last[1]}"]`, h); if (e) e.focus({ preventScroll: true }); }      // (al elegir se repinta todo: el foco sigue en lo elegido)
    last = null; queue = []; for (const { g, c, L: O } of L) if (!g.seg) for (const { o, why } of O) queue.push([g, o.id, why, o.id === c]);
    queue.sort((a, b) => b[3] - a[3]); clearTimeout(T); T = setTimeout(work, 0);
  }
  function variantOf(g, val) {
    const d = api.getDesign(); if (g.cur(d) === val) return { d, groups: [], why: '' };
    const k = `${key}|${g.part}|${val}`; if (cache.has(k)) return cache.get(k);
    const v = SZ.variant(d, g.part, val, ctx()); if (cache.size > 90) cache.clear(); cache.set(k, v); return v;
  }
  function work() {
    const t0 = performance.now(), h = sheet(); if (!h) { queue = []; return; }
    while (queue.length && performance.now() - t0 < 20) {
      const [g, val] = queue.shift(), e = h.querySelector(`[data-set="${g.part}"][data-val="${val}"] .psv`); if (!e) continue; let s = '';
      try { const v = variantOf(g, val); s = v.why ? '<span class="pno">No disponible</span>' : draw(v.d, g.pic(val, v.d)); }
      catch (err) { console.warn('variante', g.part, val, err); s = '<span class="pno">—</span>'; }
      e.innerHTML = s; drawn.set(`${g.part}|${val}`, s);
    }
    if (queue.length) T = setTimeout(work, 0);
  }
  function paintHtml(d) {
    const p = paintOf(d);
    return `<div class="u-tres" role="group" aria-label="Dibujo">${SCHEMES.map((s) => card(`data-scheme="${s.id}"`, !!d.paint && s.id === p.scheme, '', s.desc, schemeSvg(s.id, p.c1, p.c2, p.c3, { w: 84, h: 62 }), s.name)).join('')}</div>
      <h3><button type="button" class="u-lab"${tip('Al descargar las piezas sabrás cuál va en cada filamento.')}>Paleta</button></h3><div class="ppal">${PALETTES.map((q) => `<button type="button" data-pal="${q.id}" aria-pressed="${q.c1 === p.c1 && q.c2 === p.c2}"${tip('', { n: q.name })}><i style="background:${q.c1}"></i><i style="background:${q.c2}"></i><i style="background:${q.c3}"></i></button>`).join('')}</div>
      <div class="pown">${[1, 2, 3].map((k) => `<label>Color ${k}<input type="color" data-col="c${k}" value="${p['c' + k]}" aria-label="Color ${k}"></label>`).join('')}</div>`;
  }
  /* por qué no va una opción: abajo de la hoja, a la vista, sin tener que mantener pulsado */
  function why(t) { const h = sheet(); if (!h) return; let e = $('.pwhy', h); if (!e) { e = document.createElement('div'); e.classList.add('u-av', 'pwhy'); e.setAttribute('role', 'alert'); h.append(e); } e.innerHTML = `${ic('aviso')}<div>${esc(t)}</div>`; }
  function pick(e) {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.set) { const w = $('.pwhy', sheet() || document); if (w) w.remove(); if (b.getAttribute('aria-disabled')) why(b.dataset.tip); else { last = [b.dataset.set, b.dataset.val]; set(b.dataset.set, b.dataset.val); } }
    else if (b.dataset.scheme) paint({ scheme: b.dataset.scheme }); else if (b.dataset.pal) { const q = PALETTES.find((x) => x.id === b.dataset.pal); paint({ c1: q.c1, c2: q.c2, c3: q.c3 }); }
  }
  /* se cerró (X, Esc, tocar fuera o closePop) */
  function shut() { if (sheet() || !cur) return; const was = cur; cur = null; queue = []; place(); mark(); const f = document.activeElement; if (!f || f === document.body || !f.getClientRects().length) {        // (el botón se volvió a pintar, o el foco sigue en la hoja ya cerrada)
      const b = $$(`.u-pt[data-part="${was}"]`, document).find((x) => x.getClientRects().length); if (b) b.focus({ preventScroll: true }); } }
  function closePop() { const h = sheet(); if (h) h.close(); if (cur) { cur = null; queue = []; place(); mark(); } }
  function open(id, by = null) {
    const d = api.getDesign(); if (isFW(d)) { api.openGallery(); return; }
    cur = PARTS.some((P) => P.id === id) ? id : 'layout'; const k = keyOf(); if (k !== key) { key = k; drawBar(); }
    drawPop(by || $$(`.ptile[data-part="${cur}"]`, document).find((x) => x.getClientRects().length) || document.activeElement);
  }
  // aplica una parte: el resto se recalcula sólo si está en AUTO
  function set(part, val) {
    const d = api.getDesign(), P = PARTS.find((x) => (x.groups || []).some((g) => g.part === part)), g = P && P.groups.find((q) => q.part === part);
    if (!g) throw new Error('parte desconocida: ' + part);
    key = keyOf();
    if (g.cur(d) === val) return true;
    const v = variantOf(g, val);
    if (v.why) { api.status(v.why, 'err'); return false; }
    const o = g.opts(d).find((x) => x.id === val), L = v.groups.map((q) => SZ.labelOf(v.d, q).toLowerCase());
    api.apply(clone(v.d), `${o ? o.name : val}.${L.length ? ` Recalculado: ${L.join(', ')}.` : ''}`);
    return true;
  }
  function paint(o) { const d = clone(api.getDesign()); d.paint = { ...paintOf(d), ...o }; api.apply(d, 'Pintura cambiada.'); }

  document.addEventListener('click', (e) => { const b = e.target.closest && e.target.closest('.ptile[data-part]'); if (!b || b.disabled) return; if (cur === b.dataset.part) closePop(); else open(b.dataset.part, b); });
  box.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pp]'), a = b && b.dataset.pp; if (!a) return;
    if (a === 'on' || a === 'off') { on = a === 'on'; lsSet(LS, on); drawBar(); const q = $(on ? '.phide' : '.ptog', bar); if (q) q.focus({ preventScroll: true }); } else if (a === 'gal') api.openGallery(); else if (a === 'fix' && bar._fix) api.fix(bar._fix);
  });
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && cur && !e.defaultPrevented && ![...document.querySelectorAll('dialog[open]')].some((x) => x.id !== ID)) { e.preventDefault(); e.stopPropagation(); closePop(); } });
  new MutationObserver((L) => { if (L.some((m) => /plans-on|exploring/.test(String(m.oldValue)) !== /plans-on|exploring/.test(view.className))) drawBar(); }).observe(view, { attributes: true, attributeFilter: ['class'], attributeOldValue: true });
  let afT = 0; api.onAirfoil(() => { clearTimeout(afT); afT = setTimeout(() => { cache.clear(); key = ''; sync(); }, 350); });
  drawBar();
  const find = (part) => PARTS.flatMap((p) => p.groups || []).find((q) => q.part === part);
  return { open, close: closePop, set, sync, tiles, toggle: (v) => { on = v == null ? !on : !!v; lsSet(LS, on); drawBar(); return on; }, show: (v) => { on = v == null ? saved() : !!v; drawBar(); return on; }, isOpen: () => cur, busy: () => queue.length > 0,
    options: (part) => { const g = find(part), d = api.getDesign(); return g ? g.opts(d).map((o) => ({ id: o.id, name: o.name, desc: o.desc, why: partWhy(d, part, o.id) })) : []; }, current: (part) => { const g = find(part); return g ? g.cur(api.getDesign()) : null; } };
}
