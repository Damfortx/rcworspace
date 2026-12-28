const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)], H = document.documentElement, esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const DB = JSON.parse($('#data').textContent), P = DB.P, S = DB.S, by = Object.assign(Object.create(null), Object.fromEntries(P.map((p) => [p.id, p]))), CFG = JSON.parse($('#cfg').textContent), WS = '/workshop';
const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, wide = matchMedia('(min-width:1000px)');
const get = (k) => { try { return JSON.parse(localStorage.getItem('mech3d.' + k)); } catch { return null; } }, put = (k, v) => { try { localStorage.setItem('mech3d.' + k, JSON.stringify(v)); } catch { /* ventana privada */ } };
const US = /^en-(US|CA)|^es-(US|CO|MX)/i.test(navigator.language || '') ? 0 : 1;                      // hojas y planchas: la misma regla que simple.js
const HOW = { __proto__: null, print3d: '[[3D print||Impresión 3D]]', foamboard: 'Foamboard', balsa: 'Balsa' }, STEPS = ['[[Your plane||Tu avión]]', '[[Make it||Hacerlo]]', '[[Build it||Armarlo]]'], SC = ['solid', 'stripe', 'scallops', 'bands', 'sunburst', 'checker', 'camo_simple'];
const cm = (mm) => Math.round(mm / 10), size = (mm) => `${cm(mm)} cm[[ (${Math.round(mm / 25.4)} in)||]]`, ARR = '{{ARR}}';
{{DRAW}}

// ---------------------------------------------------------------- mis aviones: lo que el taller guarda en este navegador
function mine() {
  const L = [], hex = /^#[0-9a-f]{6}$/i, add = (...a) => { try { one(...a); } catch { /* uno estropeado no estorba a los demás */ } }, one = (d, key, st, href) => {
    if (!d || typeof d !== 'object' || !d.wing || L.some((p) => p.key === key)) return; const nm = typeof d.name === 'string' ? d.name.trim() : '';
    const t = (d.assist || {}).type, id = by[t] ? t : d.type === 'flying_wing' ? 'fw_zagi' : 'trainer', p = d.paint || {}, own = ['c1', 'c2', 'c3'].every((k) => hex.test(p[k])), sp = +d.wing.span || by[id].z[1], auto = /^(.+) [\d.,]+ m$/.exec(nm), m = (d.build || {}).method;
    L.push({ key, href, id, sp, st: Math.min(3, Math.max(1, +st || 1)), m: HOW[m] ? m : 'print3d', n: !nm || auto && auto[1] === by[id].e ? `${by[id].n} ${cm(sp)} cm` : nm.slice(0, 60), c: own ? [p.c1, p.c2, p.c3] : null, s: own ? Math.max(0, SC.indexOf(p.scheme)) : by[id].s });
  };
  const all = get('plane.saved') || {}, g = get('plane.before_link'), c = g || get('plane.current'), st = +get('plane.simple.stage') || 1, full = get('plane.ui') === 'full', kept = (get('plane.shared.now') || {}).h === '';      // (kept: «Hacer mi versión» de uno de la Comunidad, shared.js: ya es suyo aunque siga en el paso 1)
  if (c && (g || full || kept || st > 1 || all[c.name])) add(c, c.name, g ? 1 : st, WS + '#open');                    // el que está abierto; si estás viendo el de otra persona, el tuyo
  for (const n of Object.keys(all).sort((a, b) => +(all[b] || {}).t - +(all[a] || {}).t || 0)) add((all[n] || {}).design, n, (all[n] || {}).stage);
  return L;
}
const link = (p) => { try { return p.href || `${WS}#open=${encodeURIComponent(p.key)}`; } catch { return '/my-planes'; } };       // (un nombre con medio emoji no se puede escribir en una dirección)

// ---------------------------------------------------------------- pantalla
const RACK = DB.rack; let own = [], me = null, cur = RACK[0], span = 0, how = HOW[get('home.make')] ? get('home.make') : 'print3d', asking = false;
const lv = (n) => `<span class="lv" aria-hidden="true">${[0, 1, 2, 3].map((i) => `<i${i <= n ? ' class="y"' : ''}></i>`).join('')}</span>${DB.lv[n]}`, looks = () => (me ? { c: me.c || by[cur].c, s: me.s ?? by[cur].s } : by[cur]);
function info() {
  const p = by[cur]; H.style.setProperty('--fl', p.f); $('meta[name=theme-color]').content = p.f;
  if (me) { $('#h1').innerHTML = `<span dir="auto">${esc(me.n)}</span>`; $('#mt').textContent = `${HOW[me.m]} · ${size(me.sp)}`; $('#rail').innerHTML = STEPS.map((s, i) => `<li class="${i + 1 < me.st ? 'ok' : i + 1 === me.st ? 'on' : ''}"${i + 1 === me.st ? ' aria-current="step"' : ''}>${i + 1 < me.st ? '✓ ' : ''}${s}</li>`).join(''); $('#go span').textContent = '[[Continue||Seguir]]'; $('#go').href = link(me); }
  else { $('#nm').textContent = p.n; $('#mt').innerHTML = `${lv(p.l)} · ${size(p.z[1])}${p.beta ? '<br>Beta' : ''}`; $('#go').href = `${WS}#new=${cur}`; }
  $('#rail').hidden = !me; $$('#rack button').forEach((b) => { const on = b.dataset.t === cur; b.setAttribute('aria-pressed', on); if (on) { const r = $('#rack'); r.scrollTo({ left: b.offsetLeft - r.clientWidth / 2 + 34, behavior: calm ? 'auto' : 'smooth' }); } });
}
const px0 = () => { const r = $('#stage').getBoundingClientRect(), v = S[cur][0]; return Math.min(r.width * .9 / v[2], r.height * .94 / v[3]); };
function sil() { const k = px0(), v = S[cur][0], e = $('#stage'), l = looks(); e.innerHTML = svg(cur, l.c, l.s); const s = e.firstChild; s.id = 'sil'; s.style.width = v[2] * k + 'px'; s.style.height = v[3] * k + 'px'; }
function show(id, plane = null) { cur = id; me = plane; span = by[id].z[1]; if (how === 'balsa' && !by[id].k) how = 'print3d'; info(); sil(); fly(id); }
function board() {
  $('#many').hidden = !own.length; $('#many').textContent = own.length; const o = own.slice(1, 4); $('#mine').hidden = !o.length;
  $('#bays').innerHTML = o.map((p) => `<li><a href="${esc(link(p))}">${svg(p.id, p.c, p.s)}<span><b dir="auto">${esc(p.n)}</b><small>${HOW[p.m]} · [[step||paso]] ${p.st}: ${STEPS[p.st - 1]}</small></span><u>[[Open||Abrir]]</u></a></li>`).join('');
  if (own.length && $('#com')) $('#all').before($('#com'));                              // quien vuelve: lo suyo, la comunidad y el catálogo
}

// ---------------------------------------------------------------- tamaño y con qué, aquí mismo
const sizes = () => { const [a, d, c] = by[cur].z, r = (v) => Math.round(Math.min(c, Math.max(a, v)) / 50) * 50; return [['[[Small||Pequeño]]', r(d * .8)], ['[[Best size||El ideal]]', d], ['[[Large||Grande]]', r(d * 1.25)]].filter((x, i, L) => L.findIndex((y) => y[1] === x[1]) === i); };
function gets() {
  const p = by[cur], ideal = span === p.z[1], sheet = ['[[20 × 30 in||51 × 76 cm]]', '50 × 70 cm'][US];
  if (how === 'balsa') return '[[<b>Laser files or paper templates.</b> Beta: start with the test piece.||<b>Archivos para láser o plantillas de papel.</b> Beta: empieza por la pieza de prueba.]]';
  if (how === 'print3d') return ideal ? `[[<b>${p.k3} parts to print, ready now.</b> A ZIP with the parts and the gluing order.||<b>${p.k3} piezas para imprimir, listas ya.</b> Un ZIP con las piezas y el orden de pegado.]]` : '[[<b>Takes 1 to 3 minutes.</b> The parts have to be calculated again for this size.||<b>Tarda de 1 a 3 minutos.</b> Hay que calcular las piezas otra vez para este tamaño.]]';
  return ideal ? `[[<b>${p.b[US]} foamboard sheets</b> of ${sheet}. Draw the parts with a ruler or print the templates (${p.q[US]} pages).||<b>${p.b[US]} planchas</b> de ${sheet}. Dibuja las piezas con regla o imprime las plantillas (${p.q[US]} hojas).]]` : '[[The workshop tells you how many foamboard sheets this size takes.||El taller te dice cuántas planchas lleva este tamaño.]]';
}
function opts() {
  const p = by[cur], f = document.activeElement && document.activeElement.dataset, z = f && f.z, w = f && f.how; $('#an').textContent = p.n;
  $('#sizes').innerHTML = sizes().map(([t, v]) => `<button type="button" data-z="${v}" aria-pressed="${v === span}">${cm(v)} cm<small>[[${Math.round(v / 25.4)} in · ||]]${t}</small></button>`).join('');
  $('#makes').innerHTML = Object.keys(HOW).map((k) => { const no = k === 'balsa' && !p.k; return `<button type="button" data-how="${k}" aria-pressed="${k === how}"${no ? ' disabled' : ''}>${HOW[k]}${k === 'balsa' ? `<small>${no ? '[[not this one||este aún no]]' : 'beta'}</small>` : ''}</button>`; }).join('');
  $('#gets').innerHTML = gets() + (p.beta ? ' [[Beta: tell me how yours turns out.||Beta: cuéntame cómo te queda.]]' : ''); $('#make').innerHTML = `<span>${how === 'print3d' ? '[[Get the parts||Ir por las piezas]]' : '[[Get the plans||Ir por los planos]]'}</span>${ARR}`; $('#make').href = `${WS}#new=${cur}&span=${span}&make=${how}`;
  zoom = span / p.z[1]; dirty = 1; const b = z ? $(`[data-z="${z}"]`) : w ? $(`[data-how="${w}"]`) : null; if (b) b.focus({ preventScroll: true });
}
function ask(on, popped) {
  if (on === asking) return; asking = on; H.classList.toggle('asking', on); $('#ask').hidden = !on; zoom = 1;
  if (on) { seen('home', 'size'); warm(); opts(); history.pushState({ ask: 1 }, ''); $('#an').focus({ preventScroll: true }); place(true); }
  else { if (!popped && (history.state || {}).ask) history.back(); if (own.length) show(own[0].id, own[0]); else place(true); $('#go').focus({ preventScroll: true }); }
}
addEventListener('popstate', () => { if (asking) ask(false, true); });
addEventListener('keydown', (e) => { if (e.key === 'Escape' && asking) { e.preventDefault(); ask(false); } });
const want = (id) => { show(id); if (asking) opts(); else ask(true); scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' }); };      // desde el catálogo: va directo a tamaño y material
let cat = 0, open36 = false;
function wall() { $('#wall').classList.toggle('cut', !cat && !open36); $('#wall').classList.toggle('big', cat === 3 || cat === 7);      // (planeadores y trabajo: alas largas, menos columnas)
  $('#more').hidden = !!cat || open36; $$('#cats button').forEach((b, i) => b.setAttribute('aria-pressed', i === cat)); $$('#wall li').forEach((l) => { l.hidden = !!cat && +l.dataset.c !== cat; }); }

// comunidad: de verdad y sin esperar a nadie. Si no hay aviones o no contesta, se queda el recuadro vacío
const STATE = { __proto__: null, idea: 'Idea', making: '[[In progress||En proceso]]', done: '[[Built||Construido]]', flew: '[[Flown (their words)||Volado (según su autor)]]' };
function shared(items) {
  if (!Array.isArray(items) || !items.length) return; $('#comall').hidden = false;
  $('#shared').innerHTML = items.slice(0, 4).map((x) => { const p = (x.design || {}).paint || {}, ok = ['c1', 'c2', 'c3'].every((k) => /^#[0-9a-f]{6}$/i.test(p[k])), id = by[x.type] ? x.type : 'trainer'; return `<li><a href="${WS}#a=${encodeURIComponent(x.id)}">${svg(id, ok ? [p.c1, p.c2, p.c3] : null, ok ? Math.max(0, SC.indexOf(p.scheme)) : undefined)}<span><b dir="auto">${esc(x.name)}</b><small>${x.nick ? `[[by||de]] ${esc(x.nick)} · ` : ''}${STATE[x.state] || 'Idea'}</small></span></a></li>`; }).join('');
}

// ---------------------------------------------------------------- contador anónimo, igual que community.js: una vez por página y día; no cuenta robots ni el navegador del autor
const sent = new Set(), today = () => new Date(Date.now() - 5 * 36e5).toISOString().slice(0, 10);
function seen(e, v, more) {
  try { if (!CFG.count || navigator.webdriver || localStorage.getItem('mech3d.nostats') === '1' || sent.has(today() + e + v)) return; sent.add(today() + e + v); navigator.sendBeacon('/api/plane/seen', new Blob([JSON.stringify({ e, v, ...more })], { type: 'application/json' })); } catch { /* contar nunca estorba */ }
}
function opened() {
  try { if (sessionStorage.getItem('mech3d.open') === today()) return; sessionStorage.setItem('mech3d.open', today()); } catch { /* sin memoria: se manda */ }
  let from = ''; try { from = document.referrer ? new URL(document.referrer).hostname : ''; if (from === location.hostname) from = ''; } catch { /* */ }
  seen('open', undefined, { lang: /^es/i.test(navigator.language || '') ? 'es' : 'en', tz: Intl.DateTimeFormat().resolvedOptions().timeZone, dev: !matchMedia('(pointer: coarse)').matches ? 'pc' : Math.min(screen.width, screen.height) < 600 ? 'phone' : 'tablet', from });
}
if (document.visibilityState === 'visible') opened(); else document.addEventListener('visibilitychange', opened, { once: true });
// el taller se adelanta cuando alguien ya está eligiendo tamaño, nunca antes ni con datos contados
let warmed = false; function warm() { const c = navigator.connection || {}; if (warmed || c.saveData || /[23]g/.test(c.effectiveType)) return; warmed = true; for (const u of CFG.pre || []) fetch(u, { priority: 'low' }).then((r) => r.arrayBuffer()).catch(() => {}); }
const people = () => { if (CFG.shared !== false) fetch('/api/plane/shared?sort=new').then((r) => (r.ok ? r.json() : null)).then((o) => shared((o || {}).items)).catch(() => {}); };

// ---------------------------------------------------------------- 3D: el dibujo de arriba se levanta y se vuelve avión
let rig = null, M = null, need = '', pxs = 1, box = [0, 0], from = null, move = null, t0 = 0, last = 0, out = 0, vis = true, hold = 0, dirty = 0, zoom = 1, awake = 0, slow = 0, lf = 0;
const ease = (x) => 1 - (1 - Math.min(1, Math.max(0, x))) ** 3, mix = (a, b, k) => a + (b - a) * k, END = { az: -122, el: 27 }, ANG = [-165, -140, -115, -90, -60, -30, 0].map((a) => [a, 27]), wake = () => { awake = performance.now(); };
function place(soft) { if (!rig || !M) return; rig.size(); const h = $('#hero').getBoundingClientRect(), r = $('#stage').getBoundingClientRect(), old = box, o = pxs; box = [r.left - h.left + r.width / 2, r.top - h.top + r.height * (asking ? .52 : .48)]; pxs = rig.fit(M, r.width, r.height, ANG, 0, wide.matches ? (own.length ? .96 : 1.02) : 1.03) * (asking ? .82 : 1); if (soft && !calm) move = { box: old, px: o, t: performance.now() }; dirty = 1; }
function flat() { M = from = move = null; out = 0; H.classList.remove('gl'); }                                                              // se queda el dibujo
async function fly(id) {
  need = id; wake(); const l = looks(); if (!rig) return; const wait = M && setTimeout(() => { if (need === id) flat(); }, 400);                  // si tarda, se ve el dibujo del nuevo, no el avión anterior
  let m = null; try { m = await load(id); } catch { /* sin red */ } clearTimeout(wait); if (need !== id || !rig) return; if (!m) return flat();
  const first = !M; if (!first && !calm) { out = performance.now(); await new Promise((r) => setTimeout(r, 230)); if (need !== id || !rig) return; }
  M = m; rig.S.paint = { c: l.c, s: l.s, f: by[id].f }; rig.S.scale = 1; out = 0; move = null; place(); from = first ? { plan: px0() } : {}; t0 = performance.now(); if (calm) from = null; Object.assign(rig.S, END, { x: 0, roll: 0 }); step(t0); H.classList.add('gl');
}
function step(now) {
  const s = rig.S, dt = Math.min(60, now - last); let b = box, p = pxs; last = now;
  if (from) { const k = (now - t0) / (from.plan ? 1500 : 620), e = ease(k); if (from.plan) { const q = k < .5 ? 4 * k * k * k : 1 - (2 - 2 * Math.min(1, k)) ** 3 / 2; s.az = mix(0, END.az, q); s.el = mix(89.5, END.el, q); p = mix(from.plan, pxs, q); s.grid = q; } else { s.x = mix(M.h.sp * 1.5, 0, e); s.roll = mix(.5, 0, e); s.az = mix(-140, END.az, e); s.grid = 1; } if (k >= 1) { from = null; s.x = s.roll = 0; } } else if (!calm && !hold) s.az -= dt * .011;
  if (out) { const k = (now - out) / 230; s.x = -M.h.sp * 2.4 * k * k; s.roll = -.5 * k; }
  if (move) { const k = ease((now - move.t) / 420); b = [mix(move.box[0], box[0], k), mix(move.box[1], box[1], k)]; p = mix(move.px, pxs, k); if (k >= 1) move = null; }
  s.scale += (zoom - s.scale) * (calm ? 1 : Math.min(1, dt * .012)); s.spin += dt * .009; rig.draw(M, b, p);
}
function loop(now) {                                                        // gira mientras lo miras; se para fuera de la vista, con la pestaña oculta y al minuto sin tocar nada
  requestAnimationFrame(loop); if (document.hidden || !vis || !M || !rig) return; const gap = now - lf; if (slow > 12 && gap < 350) return; lf = now;
  if (slow <= 12) slow = gap > 90 && gap < 1500 ? slow + 1 : Math.max(0, slow - .5);
  if (from || out || move || dirty || Math.abs(rig.S.scale - zoom) > .001 || !calm && now - awake < 6e4) { dirty = 0; step(now); }
}
const boot = () => { const slowNet = (navigator.connection || {}).saveData; if (slowNet) return; try { rig = Rig($('#cv')); } catch (e) { console.warn('sin 3D', e); } if (!rig) return; $('#cv').addEventListener('webglcontextlost', () => { rig = null; flat(); }); fly(cur); requestAnimationFrame(loop); };

// ---------------------------------------------------------------- toques
document.addEventListener('click', (e) => {
  const b = e.target.closest('button,a'); if (!b) return; const d = b.dataset, to = b.getAttribute('href') || ''; wake();
  if (d.d || d.t) seen('home', 'pick'); else if (/^\/community|#a=/.test(to)) seen('home', 'com'); else if (to === '/my-planes') seen('home', 'mine'); else if (/#open/.test(to)) seen('home', 'keep');
  if (b.id === 'go' && !me) { e.preventDefault(); ask(true); }
  else if (b.id === 'make') { seen('home', 'go'); if (!(e.ctrlKey || e.metaKey || e.shiftKey)) { e.preventDefault(); location.replace(b.href); } }        // ocupa el sitio de la pregunta: «atrás» en el taller vuelve al inicio, no a la pregunta
  else if (d.d) { const i = RACK.indexOf(cur); show(RACK[(i + +d.d + RACK.length) % RACK.length]); }
  else if (d.z) { span = +d.z; opts(); } else if (d.how) { how = d.how; put('home.make', how); opts(); } else if (b.id === 'back') ask(false);
  else if (d.way) { how = d.way; put('home.make', how); want(how === 'balsa' && !by[cur].k ? 'trainer' : cur); }
  else if (d.t) { if (b.closest('#rack')) show(d.t); else want(d.t); } else if (d.c) { cat = +d.c; wall(); } else if (b.id === 'more') { const n = $$('#wall li').find((l) => !l.offsetParent); open36 = true; wall(); if (n) $('button', n).focus({ preventScroll: true }); }
  else if (b.id === 'lang') { try { localStorage.setItem('mech3d.plane.lang', b.lang); } catch { /* ventana privada */ } }
});
{ const s = $('#stage'); let g = null; s.addEventListener('pointerdown', (e) => { if (!rig) return; g = [e.clientX, rig.S.az]; hold = 1; wake(); s.setPointerCapture(e.pointerId); }); s.addEventListener('pointermove', (e) => { if (g) { rig.S.az = g[1] - (e.clientX - g[0]) * .55; dirty = 1; wake(); } }); for (const k of ['pointerup', 'pointercancel']) s.addEventListener(k, () => { g = null; hold = 0; }); }

function begin() {
  asking = false; H.classList.remove('asking'); $('#ask').hidden = true; zoom = 1; own = mine(); H.classList.toggle('back', !!own.length); me = own[0] || null; if (me) cur = me.id; else $('#h1').innerHTML = H1; span = by[cur].z[1]; info(); board(); sil();
}
const H1 = $('#h1').innerHTML; if ((history.state || {}).ask) history.replaceState(null, ''); if (CFG.shared === false) $$('[data-com]').forEach((e) => e.remove());
begin(); wall();
addEventListener('pageshow', (e) => { if (e.persisted) { begin(); fly(cur); place(); } });                                                    // vuelve del taller con «atrás»: puede que ahora sí tenga un avión
addEventListener('hashchange', () => { if (/^#((p|a)=|community$|mine$)/.test(location.hash)) location.reload(); });                          // un enlace viejo pegado aquí mismo: lo atiende head.js
requestAnimationFrame(() => setTimeout(() => { boot(); people(); }, 0)); { const I = new IntersectionObserver((E) => E.forEach((e) => { if (e.isIntersecting) { e.target.src = e.target.dataset.src; I.unobserve(e.target); } }), { rootMargin: '500px' }); $$('img[data-src]').forEach((i) => I.observe(i)); }      // (loading=lazy las pide 2.000 px antes)
new IntersectionObserver((E) => { vis = E[0].isIntersecting; }).observe($('#hero')); addEventListener('resize', () => { if (!M) sil(); place(); });
