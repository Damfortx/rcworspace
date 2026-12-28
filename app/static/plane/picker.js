// Taller de aviones RC — perfiles: almacén (servidor + caché local + NACA generado aquí) y ventana para elegir perfil.
import { naca4, nacaCode, resample, afStats, svgPath, searchAirfoils, thinAirfoil, nacaThin, CM0_PUB, RE_MIN, fwLabel, fmtCm } from './airfoil.js?v=2';
import { $, esc, fmt, lsGet, lsSet, errText } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';

// recomendados para alas volantes (perfiles «reflex», anexo §4; todos comprobados en airfoiltools)
export const POPULAR_FW = [
  { id: 'mh45-il', name: 'MH 45', label: 'MH 45 — ala volante, el clásico' },
  { id: 'mh60-il', name: 'MH 60', label: 'MH 60 — ala volante, algo más grueso' },
  { id: 'mh62-il', name: 'MH 62', label: 'MH 62 — ala volante rápida' },
  { id: 'mh61-il', name: 'MH 61', label: 'MH 61 — más reflex: poca flecha' },
  { id: 's5010-il', name: 'S5010', label: 'S5010 — ala volante deportiva ' },
  { id: 's5020-il', name: 'S5020', label: 'S5020 — ala volante lenta, más sustentación' },
  { id: 'eh1590-il', name: 'EH 1.5/9', label: 'EH 1.5/9 — momento cero, suave' },
  { id: 'eh2012-il', name: 'EH 2.0/12', label: 'EH 2.0/12 — grueso y robusto, fácil de imprimir' },
  { id: 'e184-il', name: 'E184', label: 'E184 — reflex fuerte: ala recta (tablón)' },
  { id: 'naca23012-il', name: 'NACA 23012', label: 'NACA 23012 — poco momento, robusto' },
  { id: 'naca:0008', name: 'NACA 0008', label: 'NACA 0008 — derivas (simétrico)' },
];

// recomendados para principiantes (el servidor puede mandar los suyos en «popular»)
export const POPULAR = [
  { id: 'clarky-il', name: 'CLARK Y', label: 'Clark Y — entrenador, fácil' },
  { id: 'naca2412-il', name: 'NACA 2412', label: 'NACA 2412 — uso general' },
  { id: 'naca4412-il', name: 'NACA 4412', label: 'NACA 4412 — vuelo lento, mucha sustentación' },
  { id: 's1223-il', name: 'S1223', label: 'S1223 — carga pesada / muy lento' },
  { id: 'e387-il', name: 'E387', label: 'E387 — planeador' },
  { id: 'sd7037-il', name: 'SD7037', label: 'SD7037 — velero / planeador' },
  { id: 'ag35-il', name: 'AG35', label: 'AG35 — planeador ligero' },
  { id: 'mh32-il', name: 'MH32', label: 'MH32 — velero rápido' },
  { id: 'rg15-il', name: 'RG15', label: 'RG15 — velero rápido' },
  { id: 'naca0012-il', name: 'NACA 0012', label: 'NACA 0012 — acrobático (simétrico)' },
  { id: 'naca:0009', name: 'NACA 0009', label: 'NACA 0009 — cola (simétrico)' },
];
const CACHE_KEY = 'mech3d.plane.afcache', LIST_KEY = 'mech3d.plane.aflist', MAX_CACHE = 40;

export function createAfStore() {
  const map = new Map(), queue = [], listeners = new Set();
  let active = 0, list = null, listP = null;
  const cache = lsGet(CACHE_KEY, {}) || {};
  const emit = (id) => listeners.forEach((fn) => { try { fn(id); } catch (e) { console.error(e); } });

  function mk(id, name, pts, approx, srv = null) {
    const res = resample(pts);
    if (srv && Number.isFinite(srv.zl_min)) res.zl_min = srv.zl_min;      // mínimo del intradós del .dat original (cápsula, derivas)
    return { id, name, pts, res, st: afStats(res), svg: svgPath(res, 100, 34, 4), approx, status: approx ? 'loading' : 'ok', error: '', srv };
  }
  // α0 / Cm0: el servidor los calcula sobre el .dat original (preferido); si no los manda, se calculan aquí con los mismos pasos.
  // Los «naca:» siempre aquí con la línea media analítica. Cm0 publicado (CM0_PUB) por delante del calculado.
  function aero(id) {
    const e = get(id);
    if (e.aero) return e.aero;
    let a0, cm, src = 'calc';
    const code = nacaCode(id), s = e.srv || {};
    if (code) ({ alpha0: a0, cm0: cm } = nacaThin(code));
    else if (Number.isFinite(s.alpha0) && Number.isFinite(s.cm0)) { a0 = s.alpha0; cm = s.cm0; src = 'server'; }
    else ({ alpha0: a0, cm0: cm } = thinAirfoil(e.pts));
    const pub = CM0_PUB[id] ?? (Number.isFinite(s.cm0_pub) ? s.cm0_pub : null);
    const out = { alpha0: a0, cm0: cm, cm0_pub: pub, re_min: RE_MIN[id] ?? (Number.isFinite(s.re_min) ? s.re_min : null), from: src, approx: !!e.approx };
    out.cm = pub ?? cm; out.label = fwLabel(out.cm);
    if (!e.approx) e.aero = out;
    return out;
  }
  function popularOf(id) {
    return (list && list.popular || POPULAR).find((p) => p.id === id) || POPULAR.find((p) => p.id === id)
      || (list && list.popular_fw || POPULAR_FW).find((p) => p.id === id) || POPULAR_FW.find((p) => p.id === id);
  }
  function prettyName(id, name) {
    const p = popularOf(id);
    if (p) return p.label.split(' — ')[0];
    return name || id;
  }
  function get(id) {
    id = id || 'naca:0012';
    let e = map.get(id);
    if (e) return e;
    const code = nacaCode(id);
    if (code) { e = mk(id, 'NACA ' + code, naca4(code), false); map.set(id, e); return e; }
    const c = cache[id];
    if (c && Array.isArray(c.pts) && c.pts.length > 10) { e = mk(id, c.name || id, c.pts, false, c.srv || null); map.set(id, e); return e; }
    // mientras llega del servidor se dibuja con un NACA parecido
    e = mk(id, id, naca4(nacaCode(id, true) || '2412'), true);
    map.set(id, e);
    queue.push(id); pump();
    return e;
  }
  function pump() {
    while (active < 2 && queue.length) {
      const id = queue.shift();
      active++;
      fetchOne(id).finally(() => { active--; pump(); });
    }
  }
  async function fetchOne(id) {
    try {
      const r = await fetch('/api/plane/airfoil/' + encodeURIComponent(id));
      if (!r.ok) throw new Error(await errText(r));
      const j = await r.json();
      if (!Array.isArray(j.pts) || j.pts.length < 10) throw new Error('el perfil llegó vacío');
      const srv = {};
      for (const k of ['alpha0', 'cm0', 'cm0_pub', 're_min', 'zl_min']) if (Number.isFinite(j[k])) srv[k] = j[k];
      const e = mk(id, j.name || id, j.pts, false, srv);
      map.set(id, e);
      cache[id] = { name: e.name, pts: j.pts.map((p) => [Math.round(p[0] * 1e5) / 1e5, Math.round(p[1] * 1e5) / 1e5]), srv, t: Date.now() };
      const keys = Object.keys(cache).sort((a, b) => (cache[b].t || 0) - (cache[a].t || 0));
      for (const k of keys.slice(MAX_CACHE)) delete cache[k];
      lsSet(CACHE_KEY, cache);
    } catch (err) {
      const e = map.get(id);
      if (e) { e.status = 'error'; e.error = String(err.message || err); }
    }
    emit(id);
  }
  function retry(id) { const e = map.get(id); if (e && e.status === 'error') { map.delete(id); get(id); } }

  async function loadList() {
    if (list) return list;
    if (listP) return listP;
    listP = (async () => {
      try {
        const r = await fetch('/api/plane/airfoils');
        if (!r.ok) throw new Error(await errText(r));
        const j = await r.json();
        list = {
          items: Array.isArray(j.items) ? j.items : [], popular: Array.isArray(j.popular) && j.popular.length ? j.popular : POPULAR,
          popular_fw: Array.isArray(j.popular_fw) && j.popular_fw.length ? j.popular_fw : POPULAR_FW, offline: !!j.offline, source: j.source || 'airfoiltools.com',
        };
        if (list.items.length > 50) lsSet(LIST_KEY, { t: Date.now(), items: list.items });
      } catch (err) {
        const old = lsGet(LIST_KEY, null);
        list = { items: old && Array.isArray(old.items) ? old.items : [...POPULAR, ...POPULAR_FW].map((p) => ({ id: p.id, name: p.name })), popular: POPULAR, popular_fw: POPULAR_FW, offline: true, error: String(err.message || err) };
      }
      listP = null;
      emit('*list');
      return list;
    })();
    return listP;
  }

  return {
    get, retry, loadList, prettyName, popularOf, aero,
    res: (id) => get(id).res,
    pending: () => [...map.values()].filter((e) => e.status === 'loading').length,
    list: () => list,
    on: (fn) => { listeners.add(fn); return () => listeners.delete(fn); },
  };
}

// miniatura SVG de un perfil
export function thumb(e, w = 100, h = 34, cls = 'afsvg') {
  const d = e ? svgPath(e.res, w, h, 4) : '';
  return `<svg class="${cls}${e && e.approx ? ' approx' : ''}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><line x1="4" y1="${h / 2}" x2="${w - 4}" y2="${h / 2}" class="chord"/><path d="${d}"/></svg>`;
}

// ------------------------------------------------------------------ ventana «Elegir perfil»
export function openPicker(store, { title, current, allowNull = false, chord = 0, fw = false, extra = null, onPick }) {
  const dlg = $('#af-dlg');
  let sel = current || null, hover = null, hoverT = 0, q = '';
  dlg.innerHTML = `<div class="dlg">
    <div class="dh"><div><b><button type="button" class="u-lab"${tip('El perfil es la forma del ala vista de lado, como si la cortaras. ¿No sabes cuál? Usa uno de los recomendados. Los demás vienen de airfoiltools.com.')}>${esc(title)}</button></b></div>
      <button type="button" class="u-ib" data-close${tip('', { n: 'Cerrar' })}>${ic('cerrar')}</button></div>
    <div class="db">
      <div class="dl">
        <div class="qrow"><input type="search" id="af-q" placeholder="Busca: clark, naca 2412, eppler…" autocomplete="off" spellcheck="false"></div>
        <div id="af-list"></div>
      </div>
      <div class="dr" id="af-prev"></div>
    </div></div>`;

  const cardsHtml = (forFw = false) => {
    const L = store.list(), pops = forFw ? (L && L.popular_fw) || POPULAR_FW : (L && L.popular) || POPULAR;
    return pops.map((p) => {
      const e = store.get(p.id), [a, b] = String(p.label || p.name || p.id).split(' — ');
      let st = e.approx ? (e.status === 'error' ? 'no disponible' : 'cargando…') : `espesor ${fmt(e.st.thickness, 1)} % · curvatura ${fmt(e.st.camber, 1)} %`;
      if (forFw && !e.approx) { const A = store.aero(p.id); st = `Cm0 ${fmtCm(A.cm)} (${A.cm0_pub != null ? 'dato del autor' : 'estimado'}) · espesor ${fmt(e.st.thickness, 1)} %`; }
      return `<button type="button" class="afcard ${sel === p.id ? 'on' : ''}" data-id="${esc(p.id)}">${thumb(e.approx ? null : e)}<b>${esc(a)}</b><small>${esc(b || '')}</small><span class="st">${esc(st)}</span></button>`;
    }).join('');
  };
  // α0 / Cm0 del perfil y si sirve para un ala volante (anexo §4: etiqueta automática para cualquier perfil)
  const aeroHtml = (id) => {
    const A = store.aero(id), lab = A.label;
    return `<div class="kv"><span>Momento de cabeceo (Cm0)</span><b>${fmtCm(A.cm)}</b><small>${A.cm0_pub != null ? 'dato del autor del perfil' : 'estimado con la forma del perfil'}${A.cm0_pub != null && Number.isFinite(A.cm0) ? ` (calculado: ${fmtCm(A.cm0)})` : ''}. Negativo = hace picar el morro; ≈ 0 o positivo = «reflex», lo que necesita un ala volante.</small></div>
      <div class="kv"><span>Ángulo de sustentación nula (α0)</span><b>${fmt(A.alpha0, 2)}°</b><small>Con este ángulo el perfil no sustenta.</small></div>
      <div class="fwl ${lab.lvl}">Para ala volante: ${esc(lab.txt)}${A.re_min ? ` · mejor por encima de Re ${fmt(A.re_min)}` : ''}</div>`;
  };
  const prevHtml = () => {
    const id = hover || sel;
    if (!id) return `<div class="empty">Elige un perfil de la izquierda para verlo aquí.</div>`;
    const e = store.get(id);
    const name = store.prettyName(id, e.name), pop = store.popularOf(id);
    let body;
    if (e.status === 'error') body = `<div class="err">No se pudo cargar «${esc(id)}»: ${esc(e.error)}</div><button type="button" data-retry="${esc(id)}">Reintentar</button>`;
    else if (e.approx) body = `<div class="muted"><span class="spin sm"></span> Pidiendo la forma a airfoiltools.com…</div>`;
    else {
      const sym = Math.abs(e.st.camber) < 0.15;
      body = `<div class="kv"><span>Espesor máximo</span><b>${fmt(e.st.thickness, 1)} %</b><small>en el ${fmt(e.st.thickness_x, 0)} % de la cuerda</small></div>
        <div class="kv"><span>Curvatura</span><b>${sym ? 'simétrico' : fmt(e.st.camber, 1) + ' %'}</b><small>${sym ? 'igual arriba y abajo' : `en el ${fmt(e.st.camber_x, 0)} % de la cuerda`}</small></div>
        ${chord ? `<div class="kv"><span>En tu ala (${fmt(chord)} mm)</span><b>${fmt(e.st.thickness / 100 * chord, 1)} mm</b><small>de grueso</small></div>` : ''}
        ${extra ? extra(id, e) : ''}
        ${fw ? aeroHtml(id) : ''}
        <p class="help">${sym ? 'Simétrico: vuela igual boca abajo. Bueno para acrobacia y para la cola.' : e.st.camber > 4 ? 'Mucha curvatura: sustenta mucho a poca velocidad, ideal para volar lento o cargar peso.' : 'Con curvatura: sustenta bien y es estable; típico de entrenadores y planeadores.'}
        ${e.st.thickness > 13 ? ' Grueso: robusto y fácil de imprimir.' : e.st.thickness < 9 ? ' Fino: rápido y eficiente, pero más delicado.' : ''}</p>`;
    }
    return `${thumb(e.approx ? null : e, 300, 110, 'afsvg big')}
      <h3>${esc(name)}</h3><div class="muted mono">${esc(id)}${pop ? ' · ' + esc(String(pop.label).split(' — ')[1] || '') : ''}</div>
      ${body}
      <div class="dbtns">
        <button type="button" class="u-b u-cta primary" data-use ${!sel || store.get(sel).status === 'error' ? 'disabled' : ''}>Usar este perfil</button>
        ${allowNull ? '<button type="button" class="u-b u-l" data-null>Igual que la raíz</button>' : ''}
        <button type="button" class="u-b u-t" data-close>Cancelar</button>
      </div>`;
  };
  const resHtml = () => {
    const L = store.list();
    if (!L) return `<div class="muted pad"><span class="spin sm"></span> Cargando la lista de airfoiltools.com…</div>`;
    const items = L.items.slice();
    const m = q.trim().toLowerCase().match(/^naca\s*:?\s*(\d{4})$/);
    if (m && !items.some((it) => it.id === 'naca:' + m[1])) items.unshift({ id: 'naca:' + m[1], name: `NACA ${m[1]} (generado aquí, sin internet)` });
    const { list, total } = searchAirfoils(items, q, 120);
    const note = L.offline ? `<div class="note">Sin conexión con airfoiltools.com: sólo están los recomendados, los NACA de 4 cifras (escribe «naca 2412») y los que ya usaste.</div>` : '';
    if (!list.length) return note + `<div class="muted pad">Ningún perfil coincide con «${esc(q)}».</div>`;
    const head = q.trim() ? `<div class="rhd">${fmt(total)} ${total === 1 ? 'perfil coincide' : 'perfiles coinciden'} · pasa el ratón para verlo, doble clic para usarlo</div>` : '';
    return note + head + list.map((it) => `<button type="button" class="afrow ${sel === it.id ? 'on' : ''}" data-id="${esc(it.id)}"><b>${esc(it.id)}</b><span>${esc(it.name || '')}</span></button>`).join('')
      + (total > list.length ? `<div class="muted pad">… y ${fmt(total - list.length)} más: escribe más letras para filtrar.</div>` : '');
  };
  const drawList = () => {
    const L = store.list(), box = $('#af-list', dlg);
    if (!q.trim()) {
      box.innerHTML = (fw ? `<h4>Para alas volantes <span class="muted">(perfiles «reflex»: no hacen picar el morro)</span></h4><div class="cards" id="af-cards-fw">${cardsHtml(true)}</div>` : '')
        + `<h4>Recomendados para RC${fw ? ' <span class="muted">(aviones con cola)</span>' : ''}</h4><div class="cards" id="af-cards">${cardsHtml()}</div>
        <h4>Todos los perfiles <span class="muted">${L ? `(${fmt(L.items.length)}${L.offline ? ', sin conexión' : ''})` : ''}</span></h4>
        <div class="res" id="af-res">${resHtml()}</div>`;
    } else box.innerHTML = `<div class="res tall" id="af-res">${resHtml()}</div>`;
  };
  const draw = (what = 'all') => {
    if (what === 'all' || what === 'res') drawList();
    else if (what === 'cards') {
      const c = $('#af-cards', dlg); if (c) c.innerHTML = cardsHtml();
      const f = $('#af-cards-fw', dlg); if (f) f.innerHTML = cardsHtml(true);
    }
    if (what === 'all' || what === 'prev') $('#af-prev', dlg).innerHTML = prevHtml();
  };
  const off = store.on((id) => {
    if (!dlg.open) return;
    if (id === '*list') draw('res'); else draw('cards');
    draw('prev');
  });
  const choose = (id) => { close(); onPick && onPick(id); };
  const close = () => { off(); clearTimeout(hoverT); if (dlg.open) dlg.close(); };

  dlg.onclick = (e) => {
    if (e.target === dlg) { close(); return; }                     // clic fuera de la ventana
    const t = e.target.closest('button');
    if (!t) return;
    if (t.hasAttribute('data-close')) close();
    else if (t.hasAttribute('data-use')) { if (sel) choose(sel); }
    else if (t.hasAttribute('data-null')) choose(null);
    else if (t.dataset.retry) { store.retry(t.dataset.retry); draw('prev'); }
    else if (t.dataset.id) { sel = t.dataset.id; hover = null; store.get(sel); draw('cards'); draw('prev'); dlg.querySelectorAll('.afrow').forEach((b) => b.classList.toggle('on', b.dataset.id === sel)); }
  };
  dlg.ondblclick = (e) => { const t = e.target.closest('button[data-id]'); if (t) choose(t.dataset.id); };
  dlg.onmouseover = (e) => {
    const t = e.target.closest('.afrow');
    if (!t) return;
    clearTimeout(hoverT);
    hoverT = setTimeout(() => { hover = t.dataset.id; store.get(hover); draw('prev'); }, 450);   // pide la forma sólo si el ratón se queda encima
  };
  $('#af-list', dlg).onmouseleave = () => { clearTimeout(hoverT); if (hover) { hover = null; draw('prev'); } };
  dlg.onclose = () => { off(); };
  const qi = $('#af-q', dlg);
  qi.oninput = () => { q = qi.value; draw('res'); };
  qi.onkeydown = (e) => {
    if (e.key === 'Enter') { e.preventDefault(); const first = dlg.querySelector('.afrow'); if (first) { sel = first.dataset.id; store.get(sel); draw('prev'); draw('cards'); first.classList.add('on'); } }
  };
  draw();
  dlg.showModal();
  store.loadList().then(() => draw('res'));
  setTimeout(() => qi.focus(), 30);
}
