// Taller de aviones RC — galería «Elegir avión» (contrato v3 §6.1): categorías, buscador, tarjetas con la silueta REAL de cada tipo ya calculado
// para la envergadura elegida, y una ficha con el avión en 3D girando, sus datos y «Usar este avión». Los números salen de sizing.js.
import { THREE as T3, geoFrom, matOf, subMat, featMat } from './view3d.js?v=6';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import * as SZ from './sizing.js?v=3';
import { clone, clamp, stats, buildPreview, checks, isV3, isFW } from './geom.js?v=3';
import { silhouetteSvg, propMesh, groundOf } from './bodygeo.js?v=1';
import { designExtras } from './prevfeat.js?v=3';
import { PAINT_GLSL, PAINT_KIND, paintOf, schemeIndex } from './paint.js?v=1';
import { $, $$, esc, fmt, lsGet, lsSet, paintRange } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { equilibrio, decir, pesoVuelo, conPeso } from './equilibrio.js?v=1';

const LS = { opts: 'mech3d.plane.gallery', seen: 'mech3d.plane.assist.seen' };
export const CATS = [
  { id: 'aprender', name: 'Aprender', desc: 'Para los primeros vuelos.' },
  { id: 'clasicos', name: 'Clásicos y biplanos', tab: 'Clásicos', desc: 'Alas con montantes y cabinas abiertas.' },
  { id: 'planeadores', name: 'Planeadores', desc: 'Alas largas para volar con el viento.' },
  { id: 'rapidos', name: 'Rápidos y acrobacia', tab: 'Rápidos', desc: 'Cazas, carreras y acrobacia.' },
  { id: 'reactores', name: 'Reactores', desc: 'Turbinas eléctricas y alas en delta.' },
  { id: 'raros', name: 'Raros', desc: 'Canards, tándems, dos cuerpos, deltas y alas volantes.' },
  { id: 'trabajo', name: 'Trabajo y agua', tab: 'Trabajo', desc: 'Varios motores, carga, flotadores y cámaras.' },
];
// lo último que ha llegado: con 38 aviones, lo nuevo quedaba varias pantallas más abajo
const NUEVOS = ['twin_body', 'amphibian'], CNEW = { id: 'nuevos', name: 'Nuevos', desc: 'Los más recientes.' };
const gk = (c, t, h = '', i = c ? 'aviso' : 'listo') => `<span${c ? ` class="${c}"` : ''}${h ? tip(h) : ''}>${ic(i, 's')}<span>${t}</span></span>`;
export const LEVELS = { g: { n: 1, t: 'Fácil', d: 'Para empezar' }, b: { n: 2, t: 'Medio', d: 'Con unas horas de vuelo' }, y: { n: 3, t: 'Exigente', d: 'Cuando ya vuelas con soltura' }, r: { n: 4, t: 'Experto', d: 'Manos con mucha experiencia' } };
const WARN = { y: 'No como primer avión.', r: 'No es para aprender.' };
// En la ficha, una línea con lo que el dibujo no dice, y sólo si lo hay. La frase entera de cada tipo (desc) es la ayuda de su nombre.
const NOTA = {
  trainer_low: 'Para practicar con alerones.', easy_pusher: 'La hélice queda lejos del suelo al aterrizar.', stol: 'Para despegar y aterrizar en poco sitio.', bush: 'Para pistas cortas y de pasto.', biplane: 'Pensado para volar lento.', bipe_aero: 'Pensado para girar rápido.', golden_racer: 'Aterriza rápido.',
  glider: 'Para días tranquilos.', motoglider: 'El motor es para subir.', sailplane_v: 'Para térmicas o ladera.', sailplane_t: 'Para goma, remolque o ladera.', sport: 'No se endereza solo.', warbird: 'No lo frenes demasiado al aterrizar.', pylon: 'Se lanza a mano.', aero3d: 'Mandos muy sensibles.', profile3d: 'Ligero y con pocas piezas.',
  delta_edf: 'Aterriza con el morro alto. Elevones con mezcla.', canard: 'La alita está calculada para ceder antes que el ala.', tandem: 'Mucha ala en poco ancho.', triplane: 'Mucha ala en poco ancho.', twin_body: 'Un motor y una batería en cada cuerpo.', delta_prop: 'Elevones con mezcla.', fw_zagi: 'El de menos piezas. Elevones con mezcla.', fw_glider: 'Se lanza a mano o en ladera.',
  cargo: 'Para carga o una cámara grande.', airliner: 'Necesita pista larga.', amphibian: 'Viene sin ruedas.', survey: 'Morro libre para la cámara.',
};
// Frases de la galería: dicen cómo es el avión, sin prometer cómo vuela. Se ponen aquí, al mostrarlas: tocar types.json obligaría a rehacer los archivos de los 36.
const SAY = {
  amphibian: { beta: 'Faltan pruebas. Agua en calma y sin viento.' },
  twin_body: { beta: 'Faltan pruebas. No disponible en balsa.' },
  trainer: { who: 'Bueno para empezar', desc: 'Diseñado para ser lento y estable.' },
  easy_pusher: { who: 'El motor va arriba, lejos del suelo', desc: 'La hélice va en alto y hacia atrás, y queda lejos del suelo al aterrizar de panza. Planea y vuela lento.' },
  delta_prop: { who: 'Corto, ancho y con hélice', desc: 'Un triángulo con motor delante: sencillo y rápido de armar. Elevones con mezcla.' },
  fw_zagi: { who: 'El que menos piezas lleva', desc: 'Sin cola: sólo un ala en flecha con motor detrás. Elevones con mezcla.' },
  delta_edf: { who: 'Un triángulo con una turbina dentro', desc: 'Un triángulo enorme sin cola que aterriza con el morro alto. Elevones con mezcla.' },
};
for (const t of SZ.TYPES) if (SAY[t.id]) Object.assign(t, SAY[t.id]);
const inEn = () => (window.i18n ? window.i18n.lang() : 'es') === 'en', cm = (mm) => `${Math.round(mm / 10)} cm${inEn() ? ` (${Math.round(mm / 25.4)} in)` : ''}`;
const norm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const dots = (l) => { const L = LEVELS[l] || LEVELS.b; return `<span class="glv ${l}"${tip(L.d)}><i></i><i></i><i></i><i></i> ${L.t}</span>`; };
// el diseño tal como se dibuja: los tipos de v2 no guardan pintura propia, pero en la galería se ven con la de su ficha
const shown = (d, T) => (d.paint || !T.paint ? d : { ...d, paint: T.paint });

// ================================================================== visor 3D pequeño (gira solo; se puede arrastrar)
export function miniViewer(box, idle = () => true) {
  const renderer = new T3.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.toneMapping = T3.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.95;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = T3.PCFSoftShadowMap;
  box.append(renderer.domElement);
  const scene = new T3.Scene(), cam = new T3.PerspectiveCamera(32, 1, 5, 30000); cam.up.set(0, 0, 1);
  try { const pm = new T3.PMREMGenerator(renderer); scene.environment = pm.fromScene(new RoomEnvironment(renderer), 0.04).texture; pm.dispose(); } catch { /* sin entorno */ }
  scene.add(new T3.HemisphereLight(0xffffff, 0x445566, 0.5));
  const sun = new T3.DirectionalLight(0xffffff, 1.7); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024); sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.8; scene.add(sun, sun.target);
  const floor = new T3.Mesh(new T3.PlaneGeometry(1, 1), new T3.ShadowMaterial({ opacity: 0.3 })); floor.receiveShadow = true; scene.add(floor);
  const G = new T3.Group(); scene.add(G);
  const orbit = new OrbitControls(cam, renderer.domElement); orbit.enableDamping = true; orbit.enablePan = false; orbit.autoRotate = !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); orbit.autoRotateSpeed = 1.1;
  const U = { uPaintOn: { value: true }, uC1: { value: new T3.Color() }, uC2: { value: new T3.Color() }, uC3: { value: new T3.Color() }, uScheme: { value: 0 }, uSpan: { value: 1000 } }, props = [];
  let on = false, raf = 0, last = 0, slow = 0, base = 1;
  function paintMat(kind) {
    const m = matOf(0xffffff); m.customProgramCacheKey = () => 'gal' + kind;
    m.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, U);
      s.vertexShader = 'attribute vec3 paintUv; varying vec3 vPaint; varying vec3 vPos;\n' + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvPaint=paintUv; vPos=position;');
      s.fragmentShader = PAINT_GLSL + '\n' + s.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>\nif(uPaintOn) diffuseColor.rgb=paintAt(${kind});`);
    };
    return m;
  }
  function clear() { props.length = 0; for (const o of [...G.children]) { G.remove(o); o.traverse((n) => { if (n.geometry) n.geometry.dispose(); if (n.material && !(n.material.userData && n.material.userData.keep)) n.material.dispose(); }); } }
  function size() { const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; renderer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); }
  const ro = new ResizeObserver(size); ro.observe(box);
  function show(d, getAf, prop) {
    clear(); size();
    const P = paintOf(d); for (const k of ['1', '2', '3']) { const c = U['uC' + k].value.set(P['c' + k]), h = c.getHSL({}); c.setHSL(h.h, Math.min(1, h.s * 1.12), h.l * (h.s > 0.25 ? 0.8 : 0.93)); }
    U.uScheme.value = schemeIndex(P.scheme); U.uSpan.value = +d.wing.span / 2;
    const pv = buildPreview(d, getAf), c1 = new T3.Color(P.c1), c2 = new T3.Color(P.c2), dark = 0x23272e;
    for (const p of pv.pieces) {
      const geo = geoFrom(p.mesh, 0), kind = PAINT_KIND[p.kind] || PAINT_KIND[p.group] || 0;
      let m;
      if (p.group === 'canopy') { m = matOf(0x9fd0ea); m.transparent = true; m.opacity = 0.5; m.roughness = 0.08; } else if (p.group === 'wheel') m = matOf(0x17191d);
      else if (kind && geo.attributes.paintUv) m = paintMat(kind); else { m = matOf(0xffffff); m.color.copy(['vtail', 'rudder', 'winglet', 'aileron', 'elevon', 'elevator', 'flap'].includes(p.group) ? c2 : c1); }
      const q = new T3.Mesh(geo, m); q.castShadow = p.group !== 'canopy'; q.receiveShadow = true; G.add(q);
      for (const s of p.sub || []) G.add(new T3.Mesh(geoFrom(s.mesh, 0), subMat(s.kind)));
    }
    const EX = designExtras(d, getAf).filter((e) => ['prop', 'edf', 'tube', 'wire', 'axle', 'motor'].includes(e.kind));
    if (prop) { const b = { v: [], i: [], grid(R) { const o = this.v.length / 3, C = R[0].length; for (const r of R) for (const p of r) this.v.push(p[0], p[1], p[2]); for (let r = 0; r < R.length - 1; r++) for (let c = 0; c < C - 1; c++) { const a = o + r * C + c; this.i.push(a, a + C, a + 1, a + 1, a + C, a + C + 1); } }, fan(c, r) { const o = this.v.length / 3; this.v.push(...c.slice(0, 3)); for (const p of r) this.v.push(p[0], p[1], p[2]); for (let k = 0; k < r.length - 1; k++) this.i.push(o, o + 1 + k, o + 2 + k); } }; propMesh(b, { x: 0, y: 0, z: 0, d: prop.d, dir: prop.dir || -1 }); EX.push({ kind: 'prop', x: prop.x, y: 0, z: prop.z, d: prop.d, dir: prop.dir || -1, mesh: b, own: true }); }
    for (const e of EX) {
      if (!e.mesh || !e.mesh.i.length) continue;
      const geo = geoFrom(e.mesh, 0), q = new T3.Mesh(geo, e.kind === 'prop' ? matOf(dark) : featMat(e.kind)); q.castShadow = true;
      if (e.kind === 'prop') { if (!e.own) geo.translate(-e.x, -(e.y || 0), -(e.z || 0)); q.position.set(e.x, e.y || 0, e.z || 0); q.userData.dir = e.dir || -1; props.push(q); }
      G.add(q);
    }
    const bb = new T3.Box3().setFromObject(G), c = bb.getCenter(new T3.Vector3()), s = bb.getSize(new T3.Vector3()), r = s.length() / 2;
    let gz = isFW(d) ? null : groundOf(d, getAf); gz = gz == null ? bb.min.z - 0.1 * r : Math.min(gz, bb.min.z);
    floor.position.set(c.x, c.y, gz); floor.scale.set(r * 6, r * 6, 1);
    sun.target.position.copy(c); sun.position.copy(c).add(new T3.Vector3(-0.35, -0.5, 1).normalize().multiplyScalar(r * 2.4)); const k = sun.shadow.camera; k.left = k.bottom = -r * 1.2; k.right = k.top = r * 1.2; k.near = r * 0.2; k.far = r * 5; k.updateProjectionMatrix();
    const dir = cam.position.clone().sub(orbit.target); if (dir.length() < 1 || !show.done) dir.set(-0.95, -1, 0.62);
    base = r / Math.sin(Math.min(32 * Math.PI / 180, 2 * Math.atan(Math.tan(16 * Math.PI / 180) * cam.aspect)) / 2) * 0.8;
    orbit.target.copy(c); cam.position.copy(c).addScaledVector(dir.normalize(), base); orbit.minDistance = base * 0.35; orbit.maxDistance = base * 2.2; show.done = true;
    draw();
    return pv;
  }
  function draw() { orbit.update(); renderer.render(scene, cam); }
  function loop(now) {
    if (!on) return; raf = requestAnimationFrame(loop);
    if (now - last < 30 || !idle()) return;                                 // (primero se terminan de dibujar las tarjetas)
    const gap = now - last; last = now;
    if (slow > 8) { if (gap < 400) return; }                               // equipo sin tarjeta gráfica: a cámara lenta para no atascar la página
    for (const p of props) p.rotation.x += 0.35 * p.userData.dir;
    const t0 = performance.now(); draw(); slow = performance.now() - t0 > 45 ? slow + 1 : Math.max(0, slow - 1);
  }
  return { show, start() { if (!on) { on = true; last = 0; raf = requestAnimationFrame(loop); } }, stop() { on = false; cancelAnimationFrame(raf); }, el: renderer.domElement, resize: size };
}

// ================================================================== ventana
/* api = {getDesign(), getAf(id), onAirfoil(fn), replace(d, msg), status(msg), setStep(i), openParts()} */
export function initGallery(api) {
  const ctx = () => ({ getAf: api.getAf }), o0 = lsGet(LS.opts, {}) || {};
  const S = { cat: 'todos', q: '', span: +o0.span > 0 ? +o0.span : 0, bed: o0.bed || '220x220x250', mass: null, sel: null, fromNew: false, lvl: '' };
  const TYPES = SZ.TYPES, byId = new Map(TYPES.map((t) => [t.id, t]));
  const dlg = document.createElement('dialog');
  dlg.id = 'gal'; dlg.className = 'gal'; dlg.setAttribute('aria-label', 'Elegir avión');
  dlg.innerHTML = `<div class="gw">
    <header class="gh"><div class="gt"><b>Aviones</b><small>${TYPES.length}</small></div>
      <label class="gq">${ic('buscar', 's')}<input type="search" id="gal-q" placeholder="Buscar: biplano, turbina, agua…" aria-label="Buscar avión"></label>
      <button type="button" class="x u-ib" data-g="close"${tip('', { n: 'Cerrar', k: 'Esc' })}>${ic('cerrar')}</button></header>
    <div class="gctl">
      <nav class="gcats" role="tablist" aria-label="Categorías"><button type="button" data-cat="todos">Todos</button>${[CNEW, ...CATS].map((c) => `<button type="button" data-cat="${c.id}"${tip(c.desc)}>${esc(c.tab || c.name)}</button>`).join('')}</nav>
      <div class="gspan"><label for="gal-span">Envergadura</label><button type="button" data-g="ideal"${tip('Cada avión con el tamaño que mejor le va')}>Ideal</button>
        <input type="range" class="rng" id="gal-rng" min="600" max="2500" step="10" aria-label="Envergadura en milímetros"><span class="nv"><input type="number" class="num" id="gal-span" min="400" max="2500" step="10" placeholder="ideal"><i>mm</i></span></div>
    </div>
    <div class="gmain"><div class="ggrid" id="gal-grid" role="listbox" aria-label="Aviones" tabindex="-1"></div>
      <aside class="gdet" id="gal-det"><div class="g3d" id="gal-3d"${tip('Arrastra para girarlo')}><div class="gload"><span class="spin"></span></div></div><div class="gdbody"></div><div class="gfoot"></div></aside></div></div>`;
  document.body.append(dlg);
  const grid = $('#gal-grid', dlg), det = $('#gal-det', dlg), rng = $('#gal-rng', dlg), num = $('#gal-span', dlg);
  let mini = null, cache = new Map(), queue = [], working = false, showT = 0, afT = 0;

  const spanOf = (t) => (S.span ? clamp(S.span, t.span.min, t.span.max) : t.span.def);
  const bedOf = () => (S.bed === 'cur' ? api.getDesign().print.bed : S.bed.split('x')).map(Number);
  const keyOf = (t) => `${t.id}|${spanOf(t)}|${S.bed}`;
  function model(t) {
    const k = keyOf(t); if (cache.has(k)) return cache.get(k);
    const d = SZ.makeDesign(t.id, spanOf(t), { bed: bedOf() }, ctx()), v = shown(d, t), m = { d, v, sum: SZ.summary(d, t, ctx()) };
    m.bal = equilibrio(d, { getAf: api.getAf, T: t, pieces: isFW(d) ? buildPreview(d, api.getAf).pieces : null }); m.st = stats(conPeso(d, m.bal));      // (la misma cuenta que «Datos de vuelo», con las mismas piezas)
    m.top = silhouetteSvg(v, api.getAf, { view: 'top', cls: 'gtop', title: `${t.name} visto desde arriba` }); m.side = silhouetteSvg(v, api.getAf, { view: 'side', cls: 'gside' });
    if (cache.size > 260) cache = new Map([...cache].slice(-120));
    cache.set(k, m); return m;
  }
  const list = () => { const q = norm(S.q).split(/\s+/).filter(Boolean); return TYPES.filter((t) => (S.cat === 'todos' || q.length || (S.cat === 'nuevos' ? NUEVOS.includes(t.id) : t.cat === S.cat)) && q.every((w) => norm([t.name, t.short, t.desc, t.who, t.noun, (CATS.find((c) => c.id === t.cat) || {}).name, (SYN[t.id] || '')].map((x) => (window.i18n ? window.i18n.both(x) : x)).join(' ')).includes(w))); };
  function cardHtml(t) {
    return `<button type="button" class="gc" role="option" data-id="${t.id}" aria-selected="${S.sel === t.id}"><span class="gsil"><span class="gph">${ic('avion', 'l')}</span></span>
      <span class="gn"${tip(t.desc)}><b>${esc(t.name)}</b>${t.beta ? '<small>Beta</small>' : ''}</span><span class="gk">${dots(t.lvl)}<span class="gnum" style="flex-basis:100%">${cm(spanOf(t))}</span></span></button>`;
  }
  function render() {
    const L = list();
    $$('.gcats button', dlg).forEach((b) => { const on = !S.q && b.dataset.cat === S.cat; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    if (S.cat === 'todos' && !S.q) grid.innerHTML = CATS.map((c) => { const q = L.filter((t) => t.cat === c.id); return q.length ? `<h4>${esc(c.name)}</h4><div class="gcs">${q.map(cardHtml).join('')}</div>` : ''; }).join('');
    else grid.innerHTML = L.length ? `<h4>${S.q ? `${L.length} ${L.length === 1 ? 'resultado' : 'resultados'}` : esc(([CNEW, ...CATS].find((c) => c.id === S.cat) || {}).name || '')}</h4><div class="gcs">${L.map(cardHtml).join('')}</div>` : '<div class="gempty">Sin resultados</div>';
    if (L.length && !L.some((t) => t.id === S.sel)) select(L[0].id, false); else mark();
    fill(L);
  }
  // las siluetas se calculan por tandas cortas: primero lo que se ve
  function fill(L) {
    queue = []; for (const t of L) { const m = cache.get(keyOf(t)); if (m) put(t, m); else queue.push(t); }
    const box = grid.getBoundingClientRect(), y = (t) => { const e = grid.querySelector(`[data-id="${t.id}"]`); return e ? e.getBoundingClientRect().top - box.top : 1e6; };
    const see = new Map(queue.map((t) => [t, y(t)])); queue.sort((a, b) => (see.get(a) < 0 ? 1e5 : see.get(a)) - (see.get(b) < 0 ? 1e5 : see.get(b)));
    work();
  }
  function work() {
    if (working || !queue.length || !dlg.open) return;
    working = true;
    requestAnimationFrame(() => setTimeout(() => { working = false; const t0 = performance.now(); while (queue.length && performance.now() - t0 < 40) { const t = queue.shift(); try { put(t, model(t)); } catch (err) { console.error(t.id, err); } } work(); }, 0));
  }
  function put(t, m) {
    const e = grid.querySelector(`[data-id="${t.id}"]`); if (!e) return;
    $('.gsil', e).innerHTML = m.top + m.side;
    $('.gnum', e).textContent = cm(+m.d.wing.span);
  }
  const mark = () => $$('.gc', grid).forEach((b) => { const on = b.dataset.id === S.sel; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
  function select(id, scroll = true) {
    S.sel = id; mark();
    if (scroll) { const e = grid.querySelector(`[data-id="${id}"]`); if (e) e.scrollIntoView({ block: 'nearest' }); }
    clearTimeout(showT); showT = setTimeout(detail, 10);
  }
  const kmh = (v) => `${fmt(v)} km/h`;
  function detail() {
    const t = byId.get(S.sel); if (!t || !dlg.open) return;
    let m; try { m = model(t); } catch (err) { console.error(err); return; }
    const say = decir(m.bal), n = m.sum.numbers, st = m.st, E = m.sum.elec, sp = +m.d.wing.span, tope = !S.span ? '' : S.span > t.span.max ? 'Tamaño máximo' : S.span < t.span.min ? 'Tamaño mínimo' : '', warn = checks(m.d, api.getAf, []).filter((c) => c.lvl === 'warn');
    const row = (l, v, h = '') => `<div><span${h ? ` class="u-lab"${tip(h)} tabindex="0"` : ''}>${l}</span><b>${v}</b></div>`, noCabe = m.sum.warn.find((q) => q.startsWith('No cabe'));
    const elec = m.sum.elecText.split(' · ').filter((x, i) => !i || /batería/.test(x)).map((x) => x.replace(/\s*\([^)]*\)/, '').replace('batería ', '')).join(' · ');      // (el motor y la batería; lo demás, en su ayuda)
    $('.gdbody', det).innerHTML = `<div class="gdh"${NOTA[t.id] ? '' : ' style="margin-bottom:10px"'}><h3><span class="u-lab"${tip(t.desc)} tabindex="0">${esc(t.name)}</span></h3>${dots(t.lvl)}</div>${NOTA[t.id] ? `<p>${NOTA[t.id]}</p>` : ''}${t.beta ? `<p class="glw y"><b>Beta</b><span>${esc(t.beta)}</span></p>` : ''}${WARN[t.lvl] ? `<p class="glw ${t.lvl}">${ic('aviso', 's')}<span>${WARN[t.lvl]}</span></p>` : ''}
      ${tope ? `<div class="gnote">${tope}: ${cm(sp)}</div>` : ''}
      <div class="gnums">${row('Envergadura', cm(sp))}${row('Largo', cm(m.d.fuselage.on && !isFW(m.d) ? Math.max(+m.d.fuselage.length, m.d.htail.on ? +m.d.htail.x + +m.d.htail.root_chord : 0) : n.length))}${row('Peso en vuelo', `≈ ${fmt(pesoVuelo(m.bal))} g`, 'Piezas impresas en LW-PLA, motor, batería, servos y receptor')}${row('Piezas impresas', `≈ ${fmt(m.bal.made)} g`)}
        ${row('Carga alar', `${fmt(st.loading)} g/dm²`, 'Gramos por cada decímetro cuadrado de ala: menos = vuela más lento')}${row('Vel. mínima', kmh(st.stall_kmh), 'Por debajo de esta velocidad el ala deja de sostenerlo')}</div>
      <div class="gelec">${ic(E.edf ? 'turbina' : E.P ? 'helice' : 'pluma', 's')}<span class="u-lab"${tip(m.sum.elecText)} tabindex="0">${esc(elec)}</span></div>
      <div class="gok">${warn.length ? gk('y', esc(warn[0].msg)) : `${gk(say.lvl === 'ok' ? '' : 'y', say.short, `Impreso en 3D. ${say.text}`, say.lvl === 'ok' ? 'listo' : 'equilibrio')}${noCabe ? gk('y', esc(noCabe)) : ''}`}</div>
      <details class="gmore"><summary>Impresora</summary><label>Tamaño de la cama <select id="gal-bed">${SZ.BEDS.map((b) => `<option value="${b.bed.join('x')}">${esc(b.name)}</option>`).join('')}<option value="cur">La de mi diseño actual</option></select></label></details>`;
    const sel = $('#gal-bed', det); sel.value = S.bed; if (sel.selectedIndex < 0) sel.value = '220x220x250';
    foot(false);
    try {
      if (!mini) mini = miniViewer($('#gal-3d', dlg), () => !queue.length && !working);
      const f = m.d.fuselage, z = 0, old = !isV3(m.d) && !isFW(m.d) && f.firewall && f.firewall.on;
      const prop = old ? { x: -34, z: +f.height * 0.15, d: E.prop_mm, dir: -1 } : isFW(m.d) && m.d.motor.mount === 'pusher' ? { x: +m.d.wing.x + (+m.d.motor.x_frac || 0.75) * +m.d.wing.root_chord + (+m.d.motor.len || 32), z, d: +m.d.motor.prop_d, dir: 1 } : null;
      mini.show(m.v, api.getAf, prop); mini.start();
      $('.gload', det).hidden = true;
    } catch (err) { console.warn('sin vista 3D en la galería', err); $('.gload', det).innerHTML = m.side; }
  }
  function foot(ask) {
    const t = byId.get(S.sel), cur = api.getDesign();
    $('.gfoot', det).innerHTML = ask ? `<div class="gask">¿Cambiar «${esc(cur.name || 'Mi avión')}» por este?</div><button type="button" class="primary big" data-g="yes"${tip('Se puede deshacer con Ctrl+Z')}>Cambiar</button><button type="button" data-g="no">Cancelar</button>`
      : `<button type="button" class="primary big" data-g="use">Usar este avión</button>`;
    if (ask) $('[data-g="yes"]', det).focus();
    return t;
  }
  function use(force) {
    const t = byId.get(S.sel); if (!t) return;
    if (!force && !S.fromNew && api.dirty && api.dirty()) { foot(true); return; }
    const m = model(t), d = clone(m.d);
    save(); close();
    api.replace(d, `${t.name} de ${cm(+d.wing.span)} listo.`);
    api.setStep(0);
  }
  const save = () => { lsSet(LS.opts, { span: S.span || null, bed: S.bed }); };
  function spanUi() {
    rng.value = String(S.span || 1100); num.value = S.span ? String(S.span) : ''; paintRange(rng);
    $('[data-g="ideal"]', dlg).classList.toggle('on', !S.span); rng.classList.toggle('off', !S.span);
  }
  let spT = 0;
  function setSpan(v, now = false) { S.span = v ? clamp(Math.round(v / 10) * 10, 400, 2500) : 0; spanUi(); clearTimeout(spT); spT = setTimeout(() => { save(); render(); clearTimeout(showT); showT = setTimeout(detail, 30); }, now ? 0 : 130); }

  let wasSpin = null;
  function open({ span, fromNew = false, type } = {}) {
    S.fromNew = !!fromNew; S.cat = 'todos'; S.q = ''; $('#gal-q', dlg).value = '';                 // siempre abre con los 36 a la vista, no en la última pestaña
    if (span) S.span = clamp(Math.round(+span), 400, 2500);
    const cur = (api.getDesign().assist || {}).type;
    if (type && byId.has(type)) S.sel = type; else if (!S.sel) S.sel = byId.has(cur) ? cur : 'trainer';
    spanUi();
    if (api.view && wasSpin == null) { wasSpin = api.view.propSpin; api.view.setPropSpin(false); }     // el visor de detrás descansa mientras tanto
    if (!dlg.open) { try { dlg.showModal(); } catch { dlg.setAttribute('open', ''); } }
    for (const id of new Set(TYPES.map((t) => t.airfoil).filter(Boolean))) api.getAf(id);      // pide ya todos los perfiles que hacen falta
    render(); select(S.sel);
    lsSet(LS.seen, 1);
    if (window.matchMedia && matchMedia('(pointer: fine)').matches) $('#gal-q', dlg).focus(); else grid.focus({ preventScroll: true });
  }
  function close() { if (mini) mini.stop(); if (dlg.open) dlg.close(); }
  dlg.addEventListener('close', () => { if (mini) mini.stop(); if (api.view && wasSpin != null) { api.view.setPropSpin(wasSpin); wasSpin = null; } });
  dlg.addEventListener('click', (e) => {
    if (e.target === dlg) { close(); return; }
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.cat) { S.cat = b.dataset.cat; S.q = ''; $('#gal-q', dlg).value = ''; grid.scrollTop = 0; render(); return; }
    if (b.dataset.id) { select(b.dataset.id, false); return; }
    const g = b.dataset.g;
    if (g === 'close') close(); else if (g === 'ideal') setSpan(0, true); else if (g === 'use') use(false); else if (g === 'yes') use(true); else if (g === 'no') foot(false);
  });
  grid.addEventListener('dblclick', (e) => { const b = e.target.closest('.gc'); if (b) { S.sel = b.dataset.id; use(false); } });
  dlg.addEventListener('input', (e) => {
    if (e.target.id === 'gal-q') { S.q = e.target.value; render(); }
    else if (e.target === rng) setSpan(+rng.value);
    else if (e.target === num) { const v = +num.value; if (v >= 400 && v <= 2500) { S.span = v; rng.value = v; paintRange(rng); clearTimeout(spT); spT = setTimeout(() => { save(); $('[data-g="ideal"]', dlg).classList.remove('on'); rng.classList.remove('off'); render(); detail(); }, 260); } }
  });
  dlg.addEventListener('change', (e) => {
    if (e.target.id === 'gal-bed') { S.bed = e.target.value; save(); cache.clear(); render(); detail(); }
    else if (e.target === num) setSpan(+num.value, true);
  });
  dlg.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') e.stopPropagation();                            // los atajos de la página no actúan detrás
    const c = e.target.closest && e.target.closest('.gc'), cards = $$('.gc', grid);
    if (c && ['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key)) {
      const i = cards.indexOf(c), per = Math.max(1, Math.round(c.parentElement.clientWidth / (c.offsetWidth + 8))), n = cards[clamp(i + { ArrowRight: 1, ArrowLeft: -1, ArrowDown: per, ArrowUp: -per }[e.key], 0, cards.length - 1)];
      e.preventDefault(); n.focus(); select(n.dataset.id);
    } else if (e.key === 'Enter' && e.target.id === 'gal-q') { e.preventDefault(); if (list().length) $('[data-g="use"]', det).focus(); }
  });
  addEventListener('mech3d-lang', () => { if (dlg.open) { render(); detail(); } });      // (pulgadas sólo en inglés)
  // al llegar la forma real de un perfil, se rehacen sólo los aviones que lo usan
  api.onAirfoil((id) => {
    if (id === '*list') return;
    let own = false;
    for (const [k, m] of [...cache]) if (['wing', 'wing2', 'wing3', 'htail'].some((q) => m.d[q] && (m.d[q].airfoil === id || m.d[q].tip_airfoil === id))) { cache.delete(k); if (k.startsWith(S.sel + '|')) own = true; }
    if (!dlg.open) return;
    clearTimeout(afT); afT = setTimeout(() => { fill(list()); }, 200); if (own) { clearTimeout(showT); showT = setTimeout(detail, 60); }
  });
  return { open, close, isOpen: () => dlg.open, words: (id) => { const t = byId.get(id); return t ? { who: t.who, desc: t.desc } : null; },      // (las frases que se enseñan; types.json aún trae las viejas)
    model: (id, span) => { const t = byId.get(id); return t ? SZ.makeDesign(id, span || t.span.def, { bed: bedOf() }, ctx()) : null; }, busy: () => working || queue.length > 0, state: () => ({ ...S }) };
}
// palabras que la gente buscaría y no están en el nombre
const SYN = {
  biplane: 'dos alas vintage antiguo', bipe_aero: 'dos alas piruetas', triplane: 'tres alas', parasol: 'sesquiplano antiguo ala alta', gull: 'antiguo ala doblada', golden_racer: 'racer velocidad antiguo', glider: 'velero', motoglider: 'velero motor', sailplane_v: 'planeador térmica ladera', sailplane_t: 'planeador remolque sin motor',
  warbird: 'guerra caza segunda elíptica', warbird_gull: 'guerra caza segunda', pylon: 'velocidad racer', profile3d: 'plano indoor acrobacia', aero3d: 'acrobacia piruetas', jet_edf: 'turbina avión de combate ducted fan', delta_edf: 'turbina triángulo sin cola', jet_twin_tail: 'turbina combate caza moderno', canard: 'alita delante pato', tandem: 'dos alas libélula',
  twin_body: 'gemelo gemelos dos doble fuselaje fuselajes motores twin fuselage',
  twin_boom: 'doble viga dos tubos cámara empujador', delta_prop: 'triángulo sin cola', fw_zagi: 'sin cola flecha', fw_glider: 'sin cola planeador ladera', twin: 'dos motores', cargo: 'cuatro motores transporte', airliner: 'línea aérea turbina dos motores comercial', seaplane: 'agua lago casco barco', amphibian: 'agua lago casco barco hidroavión moderno pilón empujador cabina', floatplane: 'agua lago', survey: 'cámara fpv dron autonomía video', bush: 'stol campo pasto montaña ruedas grandes', easy_pusher: 'principiante primer planeador empujador', trainer: 'principiante primer escuela', trainer_low: 'segundo escuela', stol: 'lento corto principiante',
};
