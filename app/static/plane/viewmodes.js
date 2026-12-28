// Taller de aviones RC — vistas tipo laminador (anexo «vista detallada», §C): barra «Vista» (Sólido, Rayos X, Refuerzos, Juntas,
// Corte, Capas, Cama), leyenda con casillas, deslizador «Separar», plano de corte con la cara cortada en otro color (stencil),
// capas de impresión de una pieza y todas las piezas en su cama. Se engancha a view3d.js: añade ayudas, cambia materiales y usa G.print.
import { THREE, featMat, subMat, edgeMats, hex } from './view3d.js?v=6';
import { pieceFeatures, designExtras, jointSpots } from './prevfeat.js?v=3';
import { hasBody } from './bodygeo.js?v=1';
import { createInspector } from './inspect.js?v=4';
import { esc, fmt, lsGet, lsSet } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { hoja } from './hoja.js?v=1';
import { crearCamas } from './camas.js?v=1';
import { ajustesDe, paredDe, pideMedida, renglonDe } from './ajustes_impresion.js?v=1';

export const MODES = [
  { id: 'solid', t: 'Piezas', ic: 'solido', h: 'Cada pieza de un color, como quedará.' },
  { id: 'xray', t: 'Rayos X', ic: 'rayosx', h: 'Piel transparente: costillas, largueros y juntas.' },
  { id: 'struct', t: 'Refuerzos', ic: 'refuerzos', h: 'Sólo costillas, largueros y tubos.' },
  { id: 'joints', t: 'Juntas', ic: 'juntas', h: 'Espigas, huecos y pasadores, con sus medidas.' },
  { id: 'section', t: 'Sección', ic: 'seccion', h: 'Lo parte con un plano para ver el interior.' },
  { id: 'layers', t: 'Capas', ic: 'capas', h: 'La pieza elegida, capa a capa, como la imprime tu impresora.' },
  { id: 'bed', t: 'Cama', ic: 'cama', h: 'Las piezas como salen de la impresora, cada una en su cama.' },
];
const PAINTED = { t: 'Pintado', ic: 'pintura', h: 'Con sus colores. La pintura sólo es dibujo.' };        // no es otro modo: es «Piezas» con la pintura puesta (plane.js, setLook)
const OLD = { 'sólido': 'solid', corte: 'section' };                                                   // nombres de antes
/* una hoja abierta desde la columna de iconos: a su lado, no encima */
export function beside(h, by) { const c = h.classList.contains('near') && by && by.closest('#vside'); if (!c) return h; const r = c.getBoundingClientRect(), b = by.getBoundingClientRect(); h.style.left = `${r.right + 10}px`; h.style.top = `${Math.max(66, Math.min(b.top, innerHeight - h.offsetHeight - 10))}px`; return h; }
export const LEGEND = [
  { k: 'skin', t: 'Piel', c: 0xece7dc, h: 'La superficie de las piezas (ala, cola…)' },
  { k: 'rib', t: 'Costillas', c: 0x5fd08a, h: 'Paredes interiores que dan forma y rigidez al ala hueca' },
  { k: 'spar', t: 'Largueros', c: 0x4f9cf0, h: 'Tubo impreso alrededor de cada larguero de carbono' },
  { k: 'joint', t: 'Juntas', c: 0xffc94a, h: 'Espigas, llaves y pasadores que unen las piezas' },
  { k: 'socket', t: 'Huecos', c: 0xc77dff, h: 'Agujeros donde entran las espigas, los pasadores y los tubos' },
  { k: 'ctrl', t: 'Mandos', c: 0xf29a3b, h: 'Alerones, flaps, flaperones, elevones, spoilers y timones (piezas móviles) y sus bisagras' },
  { k: 'fuselage', t: 'Cuerpo', c: 0x6fa8dc, h: 'Cuerpo, tapa y cortafuegos' },
  { k: 'strut', t: 'Montantes', c: 0xc79a5e, h: 'Montantes entre alas, cabaña y tornapuntas', opt: true },
  { k: 'gear', t: 'Tren', c: 0xa8b0ba, h: 'Ruedas, anclajes, patines, flotadores y el alambre de acero (se compra)', opt: true },
  { k: 'engine', t: 'Motor y hélice', c: 0x3a4048, h: 'Motores, hélices y turbinas: NO se imprimen, se compran', opt: true },
  { k: 'rod', t: 'Varillas de carbono', c: 0x2a2d31, h: 'Tubos de carbono que NO se imprimen: se compran y se cortan' },
];                                                                // opt: sólo sale en la leyenda si el avión lo tiene
const NEEDS_REAL = new Set(['joints', 'layers', 'bed']);
// qué se ve en cada modo: piel sólida / rayos X / fantasma; ayudas (null = sólo si la piel está oculta); piezas no impresas
const ALL = 'all';
const STYLE = {
  solid: { skin: 'solid', feats: null, extras: ALL },
  xray: { skin: 'xray', feats: ALL, extras: ALL },
  struct: { skin: 'ghost', feats: ['rib', 'spar'], extras: ['rod', 'joiner', 'tube'] },
  joints: { skin: 'ghost', feats: ['joint', 'socket', 'hole', 'hinge'], extras: ['pin'], solidCats: ['joint'] },
  section: { skin: 'solid', feats: ALL, extras: ALL },
  layers: { skin: 'solid', feats: null, extras: [] },
  bed: { skin: 'solid', feats: null, extras: [] },
};
const LS = { mode: 'mech3d.plane.vmode', legend: 'mech3d.plane.legend', sec: 'mech3d.plane.section', spin: 'mech3d.plane.spin' };
const LAYER_H = 0.2;
// lo que cada modo esconde de la vista normal (CG/MAC y aros de los cortes estorban al cortar o al mirar juntas)
const MUTE = { section: { markers: true, cuts: true }, joints: { markers: true }, struct: {}, xray: {} };
const AX = { x: 0, y: 1, z: 2 };
const AX_TXT = { x: 'X · de morro a cola', y: 'Y · a lo ancho', z: 'Z · de abajo arriba' };
const keep = (m) => { m.userData.keep = true; return m; };

// ------------------------------------------------------------------ orientación de impresión (si el servidor no manda print_matrix)
// misma idea que _orient del servidor: apoyar la pieza sobre su cara de corte (o la más plana), girarla en planta para que quepa
function basesOf(p) {
  const id = p.id || '', g = p.group, side = /_L(\d|$)/.test(id) ? -1 : 1;
  if (/_key$/.test(id)) return [];
  if (g === 'wing' || g === 'wing2' || g === 'wing3' || g === 'htail' || g === 'winglet') return [[0, -side, 0]];
  if (g === 'strut' || g === 'wheel' || (g === 'gear' && /skid/.test(id))) return [[0, -1, 0], [0, 1, 0]];
  if (g === 'cowl') return [[1, 0, 0]];
  if (g === 'nacelle' || g === 'float' || g === 'boom_mount') return [[-1, 0, 0], [1, 0, 0]];
  if (g === 'canopy' || g === 'gear') return [[0, 0, -1]];
  if (g === 'duct') return /tail/.test(id) ? [[1, 0, 0]] : [[0, -side, 0]];
  if (g === 'vtail' || g === 'pod') return [[0, 0, -1]];
  if (g === 'aileron' || g === 'elevator' || g === 'elevon' || g === 'rudder' || g === 'motor_mount' || g === 'flap' || g === 'flaperon') return [[-1, 0, 0]];
  if (g === 'spoiler') return [[0, 0, -1]];
  if (g === 'fuselage') return [[-1, 0, 0]];
  if (g === 'hatch') return [[0, 0, 1]];
  return [];
}
const DOWN = new THREE.Vector3(0, 0, -1);
function orientFallback(geo, piece, bed) {
  const pos = geo.attributes.position, n = pos.count, step = Math.max(1, Math.floor(n / 2500)), V = [];
  for (let i = 0; i < n; i += step) V.push(new THREE.Vector3(pos.getX(i), pos.getY(i), pos.getZ(i)));
  const [bx, by, bz] = bed, axes = [[0, 0, -1], [0, 0, 1], [0, -1, 0], [0, 1, 0], [-1, 0, 0], [1, 0, 0]];
  const cands = basesOf(piece).map((b) => [b, true]).concat(axes.map((a) => [a, false]));
  let first = null; const flat = [];
  const q = new THREE.Quaternion(), w = new THREE.Vector3();
  for (const [nv, pref] of cands) {
    q.setFromUnitVectors(new THREE.Vector3(...nv).normalize(), DOWN);
    const W = V.map((p) => w.copy(p).applyQuaternion(q).toArray());
    let z0 = Infinity, z1 = -Infinity;
    for (const p of W) { if (p[2] < z0) z0 = p[2]; if (p[2] > z1) z1 = p[2]; }
    const dz = z1 - z0;
    let best = null;
    for (let k = 0; k < 180; k += 3) {
      const a = k * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const p of W) { const x = p[0] * c - p[1] * s, y = p[0] * s + p[1] * c; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
      const dx = x1 - x0, dy = y1 - y0, m = Math.max(dx / bx, dy / by), fit = m <= 1 + 1e-6;
      const o = { fit, area: dx * dy, m, a };
      if (!best || (o.fit && (!best.fit || o.area < best.area - 0.1)) || (!o.fit && !best.fit && o.m < best.m)) best = o;
    }
    const item = { q: q.clone(), a: best.a, fits: best.m <= 1 + 1e-6 && dz <= bz + 1e-6, dz };
    if (!first) first = item;
    if (pref && item.fits) return item;
    if (!pref) flat.push(item);
  }
  flat.sort((p, r) => p.dz - r.dz);
  return flat.find((it) => it.fits) || first;
}
// matriz de la postura de impresión (apoyada en Z = 0, centrada en (0, 0)) y su caja
function printPose(grp, bed) {
  const ud = grp.userData, p = ud.piece || {}, geo = ud.skin.geometry, key = bed.join('x');
  if (ud.pose && ud.pose.key === key) return ud.pose;
  let M = null, fits = p.fits_bed ?? p.fits;
  if (Array.isArray(p.print_matrix) && p.print_matrix.length === 16) M = new THREE.Matrix4().fromArray(p.print_matrix);
  else {
    const o = orientFallback(geo, p, bed);
    M = new THREE.Matrix4().makeRotationZ(o.a).multiply(new THREE.Matrix4().makeRotationFromQuaternion(o.q));
    if (fits == null) fits = o.fits;
  }
  // recentrar con todos los vértices (así queda exactamente apoyada y centrada)
  const box = new THREE.Box3(), v = new THREE.Vector3(), pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) box.expandByPoint(v.fromBufferAttribute(pos, i).applyMatrix4(M));
  const c = box.getCenter(new THREE.Vector3());
  M = new THREE.Matrix4().makeTranslation(-c.x, -c.y, -box.min.z).multiply(M);
  const size = box.getSize(new THREE.Vector3());
  ud.pose = { key, M, size: [size.x, size.y, size.z], fits: fits !== false, server: Array.isArray(p.print_matrix) };
  return ud.pose;
}

// ------------------------------------------------------------------ texturas y materiales de las vistas de impresión
function canvasTex(draw, size = 64) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  draw(c.getContext('2d'), size);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return t;
}
const hatchTex = (bg, fg) => canvasTex((g, s) => {
  g.fillStyle = bg; g.fillRect(0, 0, s, s); g.strokeStyle = fg; g.lineWidth = s / 10;
  g.beginPath(); for (let k = -s; k <= 2 * s; k += s / 4) { g.moveTo(k, 0); g.lineTo(k + s, s); } g.stroke();
});
const bedTex = () => canvasTex((g, s) => {
  g.fillStyle = '#2a2f37'; g.fillRect(0, 0, s, s);
  g.strokeStyle = '#3a414d'; g.lineWidth = 2; g.strokeRect(0, 0, s, s);
}, 64);
function writerMat(planes) {
  return keep(new THREE.MeshBasicMaterial({
    colorWrite: false, depthWrite: false, depthTest: false, side: THREE.DoubleSide, clippingPlanes: planes,
    stencilWrite: true, stencilFunc: THREE.AlwaysStencilFunc,
    stencilFail: THREE.InvertStencilOp, stencilZFail: THREE.InvertStencilOp, stencilZPass: THREE.InvertStencilOp,
  }));
}
function capMat(map, color = 0xffffff) {
  return keep(new THREE.MeshStandardMaterial({
    color, map, roughness: 0.7, metalness: 0, side: THREE.DoubleSide,
    stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc,
    stencilFail: THREE.ReplaceStencilOp, stencilZFail: THREE.ReplaceStencilOp, stencilZPass: THREE.ReplaceStencilOp,
  }));
}
// colores por altura (de azul a rojo, como la vista de capas de un laminador)
const STOPS = [[0, [0.23, 0.44, 0.88]], [0.35, [0.18, 0.78, 0.65]], [0.68, [0.95, 0.79, 0.3]], [1, [0.94, 0.38, 0.25]]];
function heightColor(u) {
  u = Math.min(1, Math.max(0, u));
  for (let k = 1; k < STOPS.length; k++) {
    if (u <= STOPS[k][0]) {
      const [a, ca] = STOPS[k - 1], [b, cb] = STOPS[k], f = (u - a) / (b - a);
      return ca.map((v, i) => v + (cb[i] - v) * f);
    }
  }
  return STOPS[STOPS.length - 1][1];
}
const fmtMin = (m) => { m = Math.max(1, Math.round(m)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`; };

// ------------------------------------------------------------------ módulo
export function initViewer(view, ctx) {
  const G = view.G, root = view.el;
  const legend = Object.fromEntries(LEGEND.map((l) => [l.k, true]));
  const savedLeg = lsGet(LS.legend, {}) || {};
  for (const k of Object.keys(legend)) if (typeof savedLeg[k] === 'boolean') legend[k] = savedLeg[k];
  const sec = { axis: 'y', pos: { x: null, y: null, z: null }, flip: { x: false, y: false, z: false } };
  const savedSec = lsGet(LS.sec, null);
  if (savedSec && AX[savedSec.axis] != null) { sec.axis = savedSec.axis; Object.assign(sec.flip, savedSec.flip || {}); }
  let mode = 'solid', solo = null, camSaved = null;
  const hidden = new Set();
  const layer = { id: null, i: null, n: 1, height: 0 };
  let bedItems = [], bedLabels = [], bedSel = null, bedMore = false, bedInset = false;

  // aspecto de las aristas en cada modo
  const EDGE = {
    solid: edgeMats.normal,
    xray: keep(new THREE.LineBasicMaterial({ color: 0xbfd0e4, transparent: true, opacity: 0.55, depthWrite: false })),
    ghost: keep(new THREE.LineBasicMaterial({ color: 0x9aabc0, transparent: true, opacity: 0.32, depthWrite: false })),
  };
  const allEdgeMats = [edgeMats.normal, edgeMats.sel, EDGE.xray, EDGE.ghost, view.outlineMat].filter(Boolean);

  // plano de corte (modo Corte) con tapa rayada naranja
  const clip = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const secWriter = writerMat([clip]);
  const secCapTex = hatchTex('#ff8a4c', '#c4502a');
  const secCap = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), capMat(secCapTex));
  secCap.renderOrder = 2; secCap.visible = false;
  secCap.onAfterRender = (r) => r.clearStencil();
  const secFrame = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints([0, 1, 2, 3].map(() => new THREE.Vector3())),
    keep(new THREE.LineBasicMaterial({ color: 0xff9a5c, transparent: true, opacity: 0.8 })));
  secFrame.visible = false;
  G.overlay.add(secCap, secFrame);

  // capas: plano horizontal (se ve lo que hay por debajo) y tapa clara = la capa que se está imprimiendo
  const layerClip = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e6);
  const layerWriter = writerMat([layerClip]);
  const layerCap = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), capMat(null, 0xfff1c2));
  layerCap.renderOrder = 2; layerCap.onAfterRender = (r) => r.clearStencil(); layerCap.userData.sharedGeo = true;
  const layerMat = keep(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.8, metalness: 0, envMapIntensity: 0.5, toneMapped: false, side: THREE.DoubleSide, clippingPlanes: [layerClip] }));
  const plateTex = bedTex(), blobTex = canvasTex((g, s) => { g.fillStyle = g.shadowColor = '#fff'; g.shadowBlur = 12; g.fillRect(14, 14, s - 28, s - 28); });
  const camas = crearCamas(view, G.print, { escritor: writerMat });

  // ------------------------------------------------------------------ DOM: barra «Vista», separar, leyenda, panel del modo
  const mk = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const one = (at, m) => `<button type="button" class="u-ib" ${at} aria-pressed="false"${tip(m.h, { n: m.t })}>${ic(m.ic)}<span class="n">${esc(m.t)}</span></button>`;
  const bar = mk('div', '', one('data-look="paint"', PAINTED) + MODES.map((m) => one(`data-mode="${m.id}"`, m)).join(''));
  bar.id = 'vmodes'; bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'Vista');
  const panel = mk('div', 'vpanel'); panel.id = 'vpanel'; panel.hidden = true;
  const vbar = root.querySelector('#vbar');
  if (vbar) { vbar.after(bar); bar.before(mk('span', 'u-vr')); } else root.append(bar);
  root.append(panel);
  // «Por dentro» de foamboard y balsa (foamui.js lo crea en #vbar): va con las demás formas de verlo
  const inside0 = root.querySelector('#foam-inside');
  if (inside0) { inside0.type = 'button'; inside0.classList.remove('u-tg'); inside0.classList.add('u-ib'); inside0.innerHTML = `${ic('rayosx')}<span class="n">Interior</span>`; inside0.removeAttribute('title'); inside0.dataset.tn = 'Interior'; inside0.dataset.tip = 'Ver largueros y cuadernas'; inside0.setAttribute('aria-label', 'Interior'); inside0.setAttribute('aria-pressed', String(inside0.classList.contains('on'))); bar.append(inside0); }
  // cuánto se separan: sale al lado del botón mientras están separadas
  const exBtn = root.querySelector('#v-explode');
  const amount = mk('label', 'u-flota', `${ic('separar', 's')}`); amount.id = 'v-amount'; amount.hidden = true;
  const exk = mk('input', 'vexk'); exk.type = 'range'; exk.min = '0'; exk.max = '100'; exk.step = '1'; exk.value = '0'; exk.setAttribute('aria-label', 'Cuánto se separan las piezas');
  amount.append(exk); root.append(amount);
  const paintEx = () => { exk.style.setProperty('--pct', exk.value + '%'); amount.hidden = !+exk.value && document.activeElement !== exk; };
  exk.addEventListener('blur', paintEx);
  exk.addEventListener('input', () => { view.setExplodeAmount(+exk.value / 100, true); paintEx(); });
  view.on('explode', (k) => { const v = String(Math.round(k * 100)); if (exk.value !== v) exk.value = v; paintEx(); });
  paintEx();

  // interruptor de las hélices (sólo si el avión lleva alguna)
  const spinBtn = mk('button', 'vspin u-ib u-tg', ic('motor')); spinBtn.type = 'button'; spinBtn.id = 'vspin'; spinBtn.hidden = true; spinBtn.dataset.tn = 'Hélices'; spinBtn.setAttribute('aria-label', 'Hélices');
  if (lsGet(LS.spin, null) === false) view.setPropSpin(false);
  const paintSpin = () => { spinBtn.hidden = !view.hasProps; spinBtn.classList.toggle('on', view.propSpin); spinBtn.setAttribute('aria-pressed', String(view.propSpin)); };
  spinBtn.addEventListener('click', (e) => { e.stopPropagation(); view.setPropSpin(!view.propSpin); lsSet(LS.spin, view.propSpin); paintSpin(); });
  if (exBtn) exBtn.after(spinBtn); else bar.append(spinBtn);
  view.on('extras', paintSpin); view.on('spin', paintSpin); paintSpin();

  // la leyenda antigua (colores por grupo / por pieza) se muestra dentro de la nueva
  const oldLeg = root.querySelector('#legend');
  let legHint = '';
  if (oldLeg) {
    const copy = () => { legHint = oldLeg.innerHTML; const h = document.querySelector('#h-leyenda .vlhint'); if (h) h.innerHTML = legHint; };
    new MutationObserver(copy).observe(oldLeg, { childList: true, subtree: true, characterData: true });
    copy();
  }

  // ------------------------------------------------------------------ ayudas (features) y piezas no impresas
  const previewById = () => { const m = new Map(); for (const p of ctx.getPreview().pieces || []) m.set(p.id, p); return m; };
  // agujero largo a lo largo del larguero (no de una junta): se pinta como «bore» para que no salga en el modo Juntas
  function boreOf(f) {
    if (!f || f.kind !== 'hole' || !f.mesh || !f.mesh.v) return f;
    const v = f.mesh.v, mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < v.length; i += 3) for (let k = 0; k < 3; k++) { if (v[i + k] < mn[k]) mn[k] = v[i + k]; if (v[i + k] > mx[k]) mx[k] = v[i + k]; }
    const lim = 3 * (+((ctx.getDesign().print || {}).tenon_len) || 12) + 10;
    return Math.max(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]) > lim ? { ...f, kind: 'bore' } : f;
  }
  function featuresFor(grp) {
    const ud = grp.userData, p = ud.piece || {};
    if (Array.isArray(p.features)) return p.features.map(boreOf);       // las del servidor
    const pv = ud.which === 'real' ? previewById().get(ud.id) : p;     // si no, las aproximadas de la vista previa
    return pv && pv.seg ? pieceFeatures(ctx.getDesign(), ctx.getAf, pv) : [];
  }
  function extrasFor(which) {
    const resp = ctx.getBuilt();
    const list = which === 'real' && resp && Array.isArray(resp.extras) ? resp.extras.map((e, k) => ({ id: e.id || `extra_${k + 1}`, ...e })) : designExtras(ctx.getDesign(), ctx.getAf);
    // cada varilla se separa con la pieza en la que está su centro
    const groups = view.pieceGroups(which).filter((g) => !g.userData.extra);
    const ctr = new THREE.Vector3(), c2 = new THREE.Vector3();
    for (const e of list) {
      const v = e.mesh && e.mesh.v;
      if (!v || !v.length) continue;
      ctr.set(0, 0, 0);
      const n = v.length / 3;
      for (let i = 0; i < v.length; i += 3) ctr.x += v[i] / n, ctr.y += v[i + 1] / n, ctr.z += v[i + 2] / n;
      let best = null, bd = Infinity;
      for (const g of groups) {
        const bb = g.userData.skin.geometry.boundingBox;
        const dd = bb.containsPoint(ctr) ? -1 / (bb.getSize(c2).length() || 1) : bb.distanceToPoint(ctr);
        if (dd < bd) { bd = dd; best = g; }
      }
      e.off = best ? best.userData.off.toArray() : [0, 0, 0];
    }
    return list;
  }
  const wantsFeats = () => true;                 // baratas (~10 ms): siempre listas, así «Piel» apagada enseña el interior al momento
  function ensureAids(which, force = false) {
    if (view.printMode) return;
    let added = false;
    if (wantsFeats() || force) {
      for (const grp of view.pieceGroups(which)) {
        if (grp.userData.extra || grp.userData.feats) continue;
        view.setFeatures(grp, featuresFor(grp)); added = true;
      }
    }
    const gs = view.pieceGroups(which);
    if (!gs.some((g) => g.userData.extra) && gs.length) { view.setExtras(which, extrasFor(which)); added = true; }
    if (added || force) { styleAll(); renderLegend(); }
  }
  let aidT = 0;
  function scheduleAids(which, ms) { clearTimeout(aidT); aidT = setTimeout(() => ensureAids(which), ms); }

  // ------------------------------------------------------------------ estilo de cada pieza según el modo y la leyenda
  function skinLook(m, look) {
    const glass = !!m.userData.glass, tr = look !== 'solid' || glass, op = look === 'xray' ? 0.16 : look === 'ghost' ? 0.06 : glass ? 0.46 : 1;
    if (m.transparent !== tr) { m.transparent = tr; m.needsUpdate = true; }
    m.opacity = op; m.depthWrite = !tr;
  }
  function setClip(m, on) {
    const want = on ? 1 : 0, has = (m.clippingPlanes || []).length;
    if (want !== has) { m.clippingPlanes = on ? [clip] : []; m.needsUpdate = true; }
  }
  function styleGroup(grp) {
    const ud = grp.userData, s = ud.skin, st = STYLE[mode] || STYLE.solid, id = ud.id, cat = ud.cat;
    if (!s) return;
    grp.visible = !hidden.has(id) && (!solo || solo === id) && (!ud.extra || st.extras === ALL || st.extras.includes(ud.kind));
    const look = ud.extra || (st.solidCats && st.solidCats.includes(cat)) ? 'solid' : st.skin;
    const skinOn = legend[cat] !== false && !ud.hideSkin;
    s.visible = skinOn;
    s.castShadow = look === 'solid' && st.skin === 'solid';     // en Rayos X / fantasma sólo quedarían las sombras de las varillas
    if (!ud.extra) skinLook(s.material, look);
    setClip(s.material, mode === 'section');
    ud.edgeMat = look === 'solid' ? EDGE.solid : look === 'xray' ? EDGE.xray : EDGE.ghost;
    for (const o of ud.subs || []) o.visible = skinOn && look === 'solid';   // ventanas, tomas, llantas
    if (ud.edges) { ud.edges.material = id === view.selected ? edgeMats.sel : ud.edgeMat; ud.edges.visible = skinOn; }
    for (const f of ud.feats || []) {
      const fc = f.userData.cat, fk = f.userData.kind;
      let vis = legend[fc] !== false;
      if (st.feats === null) vis = vis && (!skinOn || fk === 'servo');     // (el bolsillo del servo se ve también desde abajo en la vista normal)
      else if (st.feats !== ALL) vis = vis && st.feats.includes(fk);
      f.visible = vis;
    }
    // escritores del stencil (la tapa del corte sale donde el plano está dentro de una pieza)
    const wantW = mode === 'section' && !(ud.which === 'preview' && (ud.group === 'hatch' || ud.group === 'duct')) && !(ud.extra && ['prop', 'edf', 'motor'].includes(ud.kind));
    if (wantW && !ud.writer) {
      const w = new THREE.Mesh(s.geometry, secWriter);
      w.renderOrder = 1; w.userData = { part: 'stencil' }; w.raycast = () => {};
      s.add(w); ud.writer = w;
    } else if (!wantW && ud.writer) { s.remove(ud.writer); ud.writer = null; }
  }
  // CG/MAC y aros de corte fuera cuando estorban (Corte, Juntas, «Ver sola»)
  const applyMute = () => view.setMuted(solo ? { markers: true, cuts: true } : MUTE[mode] || {});
  view.restylePiece = styleGroup;
  function styleAll() {
    for (const grp of view.pieceGroups()) styleGroup(grp);
    const on = mode === 'section';
    for (const k of Object.keys(LEGEND_FEATS)) setClip(featMat(k), on);
    for (const m of allEdgeMats) setClip(m, on);
    for (const k of ['window', 'dark', 'duct', 'rim']) setClip(subMat(k), on);
    if (on) updateSection();
    secCap.visible = on && !view.printMode; secFrame.visible = secCap.visible;
    view.req();
  }
  const LEGEND_FEATS = { rib: 1, spar: 1, joint: 1, socket: 1, hole: 1, bore: 1, firewall: 1, hinge: 1, rod: 1, joiner: 1, pin: 1, tube: 1, wire: 1, axle: 1, prop: 1, motor: 1, edf: 1 };

  // ------------------------------------------------------------------ modo Corte
  function secRange() {
    const box = view.boxOfVisible(), k = AX[sec.axis];
    return { min: box.min.getComponent(k) - 1, max: box.max.getComponent(k) + 1, box };
  }
  function secDefault(axis) {
    const d = ctx.getDesign(), w = d.wing || {};
    if (axis === 'y') return -0.35 * (+w.span || 1000) / 2;
    if (axis === 'x') return +w.x + 0.35 * +w.root_chord;
    const r = secRange(); return (r.min + r.max) / 2;
  }
  function secPos() { const v = sec.pos[sec.axis]; return v == null || !Number.isFinite(+v) ? secDefault(sec.axis) : +v; }
  function updateSection() {
    const k = AX[sec.axis], { min, max, box } = secRange(), pos = Math.min(max, Math.max(min, secPos()));
    // lado que se queda: X e Y = lo de detrás del plano (la tapa mira a la cámara), Z = lo de abajo
    const keepHi = (sec.axis !== 'z') !== !!sec.flip[sec.axis];
    const n = new THREE.Vector3().setComponent(k, keepHi ? 1 : -1);
    clip.set(n, keepHi ? -pos : pos);
    const size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3()).setComponent(k, pos);
    const u = (k + 1) % 3, v = (k + 2) % 3, su = size.getComponent(u) + 40, sv = size.getComponent(v) + 40;
    secCap.position.copy(c);
    secCap.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), n.clone().negate());
    secCap.scale.set(1, 1, 1);
    // PlaneGeometry(1×1) está en XY: tras el giro, sus ejes locales X/Y quedan en el plano; escala grande para cubrirlo todo
    const s = Math.max(su, sv) * 1.05;
    secCap.scale.set(s, s, 1);
    secCapTex.repeat.set(s / 14, s / 14);
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => c.clone().setComponent(u, c.getComponent(u) + a * su / 2).setComponent(v, c.getComponent(v) + b * sv / 2));
    secFrame.geometry.setFromPoints(corners);
    view.req();
    return { axis: sec.axis, pos, min, max, keep: keepHi ? 'mayor' : 'menor' };
  }

  // ------------------------------------------------------------------ modos Cama y Capas (grupo G.print)
  const bedSize = () => ((ctx.getDesign().print || {}).bed || [220, 220, 250]).map(Number);
  function clearPrint() {
    for (const o of [...G.print.children]) {
      G.print.remove(o);
      o.traverse((nd) => {
        if (nd.geometry && !nd.userData.sharedGeo) nd.geometry.dispose();
        if (nd.userData.plateTex) nd.userData.plateTex.dispose();
        if (nd.material) [].concat(nd.material).forEach((m) => { if (!(m.userData && m.userData.keep)) m.dispose(); });
      });
    }
  }
  function plate(bx, by, bad) {
    const g = new THREE.Group();
    const tex = plateTex.clone(); tex.needsUpdate = true; tex.repeat.set(bx / 20, by / 20);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(bx, by), new THREE.MeshStandardMaterial({ map: tex, color: bad ? 0xff9a94 : 0xffffff, roughness: 0.9, metalness: 0 }));
    m.position.z = -0.4; m.userData.plateTex = tex;
    const edge = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints([[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => new THREE.Vector3(a * bx / 2, b * by / 2, 0))),
      new THREE.LineBasicMaterial({ color: bad ? 0xe5534b : 0x57c77a, transparent: true, opacity: 0.9 }));
    g.add(m, edge);
    return g;
  }
  function volumeBox(bx, by, bz, bad) {
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(bx, by, bz)),
      new THREE.LineBasicMaterial({ color: bad ? 0xe5534b : 0x8b95a5, transparent: true, opacity: bad ? 0.45 : 0.18, depthWrite: false }));
    e.position.z = bz / 2;
    return e;
  }
  function pieceList() {
    return view.activeGroups().filter((g) => !g.userData.extra && !hidden.has(g.userData.id));
  }
  /* cama y volumen de todas las piezas, en una sola malla y dos juegos de líneas (con 46 piezas, tres dibujos en vez de casi doscientos) */
  function bedFloor(cells, bx, by, bz) {
    const n = cells.length, pos = new Float32Array(12 * n), uv = new Float32Array(8 * n), col = new Float32Array(12 * n), idx = [], L = [], LC = [], C = new THREE.Color(), edge = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
    cells.forEach((c, k) => {
      C.setHex(c.bad ? 0xff9a94 : 0xffffff); const E = new THREE.Color(c.bad ? 0xe5534b : 0x57c77a), B = new THREE.Color(c.bad ? 0xe5534b : 0x8b95a5), ab = c.bad ? 0.45 : 0.18;
      edge.forEach(([a, b], j) => {
        const x = c.cx + a * bx / 2, y = c.cy + b * by / 2, [a2, b2] = edge[(j + 1) % 4], x2 = c.cx + a2 * bx / 2, y2 = c.cy + b2 * by / 2;
        pos.set([x, y, -0.4], 12 * k + 3 * j); uv.set([(a + 1) * bx / 40, (b + 1) * by / 40], 8 * k + 2 * j); col.set([C.r, C.g, C.b], 12 * k + 3 * j);
        L.push(x, y, 0, x2, y2, 0, x, y, 0, x, y, bz, x, y, bz, x2, y2, bz); LC.push(E.r, E.g, E.b, 0.9, E.r, E.g, E.b, 0.9); for (let q = 0; q < 4; q++) LC.push(B.r, B.g, B.b, ab);
      });
      idx.push(4 * k, 4 * k + 1, 4 * k + 2, 4 * k, 4 * k + 2, 4 * k + 3);
    });
    const g = new THREE.BufferGeometry(), up = new Float32Array(12 * n); for (let k = 2; k < up.length; k += 3) up[k] = 1;
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(up, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.setIndex(idx);
    // (la cama se pinta primero y sin profundidad: así nada de lo que va pegado a ella parpadea de lejos)
    const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: plateTex, vertexColors: true, roughness: 0.9, metalness: 0, depthWrite: false })); m.renderOrder = -3; m.userData.part = 'plate';
    // sombra de contacto: una mancha suave bajo cada pieza
    const sp = [], su = [], si = []; cells.forEach((c, k) => { const w = c.pose.size[0] / 2 + 12, l = c.pose.size[1] / 2 + 12; edge.forEach(([a, b]) => { sp.push(c.cx + a * w, c.cy + b * l, -0.2); su.push((a + 1) / 2, (b + 1) / 2); }); si.push(4 * k, 4 * k + 1, 4 * k + 2, 4 * k, 4 * k + 2, 4 * k + 3); });
    const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3)); sg.setAttribute('uv', new THREE.Float32BufferAttribute(su, 2)); sg.setIndex(si);
    const sh = new THREE.Mesh(sg, new THREE.MeshBasicMaterial({ map: blobTex, color: 0, transparent: true, opacity: 0.3, depthWrite: false })); sh.renderOrder = -2; sh.raycast = () => {}; sh.userData.part = 'plate'; G.print.add(sh);
    const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.Float32BufferAttribute(L, 3)); lg.setAttribute('color', new THREE.Float32BufferAttribute(LC, 4));
    G.print.add(m, new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false })));
  }
  let bedGrow = false;
  // lo que tapan los iconos de la vista [arriba, derecha, abajo, izquierda], y el hueco que queda para las camas
  const ancho = () => window.innerWidth > 900, bedPad = () => (ancho() ? [58, bedIt() ? 14 : 66, 58, 58] : [52, 6, 6, 6]);
  const bedFree = () => { const [a, r, b, l] = bedPad(), w = root.clientWidth; return { W: Math.max(120, w - r - l), H: Math.max(120, root.clientHeight - a - b - (ancho() ? 0 : 90)) }; };
  function buildBed(grow = false) {
    bedGrow = grow || (bedGrow && camas.espera);
    const [bx, by, bz] = bedSize(), items = pieceList(), gap = 36, cw = bx + gap, ch = by + gap + 26;
    const { W: vw, H: vh } = bedFree(); let cols = 1, best = 0;
    for (let c = 1; c <= items.length; c++) { const k = Math.min(vw / (c * cw), vh / (Math.ceil(items.length / c) * ch * 0.9 + 0.4 * bz)); if (k > best * 1.001) { best = k; cols = c; } }      // tantas a lo ancho como las deje más grandes en el hueco
    const labels = [], list = [];
    const next = items.map((grp, i) => {
      const pose = printPose(grp, [bx, by, bz]), ud = grp.userData, p = ud.piece || {}, d = ctx.getDesign(), pared = paredDe(p, d), real = ud.which === 'real';
      const cx = (i % cols) * cw, cy = -Math.floor(i / cols) * ch, bad = !pose.fits || pose.size[2] > bz + 0.5, last = !((p.count || 1) - 1 > (p.index || 0));
      // vista previa: por dónde está abierta la pieza de verdad (sus cortes), si va de pie sobre uno
      const up = !real && pared != null && ['wing', 'wing2', 'wing3', 'htail', 'vtail', 'fuselage', 'float'].includes(ud.group) && Array.isArray(p.seg) && Math.abs(pose.size[2] - Math.abs(p.seg[1] - p.seg[0])) < 0.2 * pose.size[2];
      list.push({
        id: ud.id, kind: ud.kind, group: ud.group, color: ud.color, v: p.mesh.v, i: p.mesh.i, M: pose.M, H: pose.size[2], W: Math.min(pose.size[0], pose.size[1]), pared, hueca: pared != null || (real && ud.group === 'pod'), mide: pideMedida(p), ajustes: (m) => ajustesDe(p, d, insp.info(ud.id), m), real, geo: ud.skin.geometry, x: cx, y: cy,
        abre: up ? [ud.group === 'fuselage' || ud.group === 'float' ? p.index > 0 : true, !last] : [false, false], dentro: !real && pared != null ? featuresFor(grp).filter((f) => ['rib', 'spar', 'firewall'].includes(f.kind)) : [],
      });
      labels.push({ html: `${esc(p.name || ud.id)} ${bad ? `<span class="no">${ic('cerrar', 's')}</span>` : `<span class="ok">${ic('listo', 's')}</span>`}`, cls: 'bedlbl' + (bad ? ' bad' : ''), pos: [cx, cy - by / 2 - 4, 0], ancho: bx, id: ud.id });
      return { id: ud.id, mesh: null, cell: null, pose, bad, color: ud.color, a: null, cx, cy };
    });
    const floor = () => { clearPrint(); bedItems = next; bedFloor(next, bx, by, bz); bedLabels = labels; paintBedLabels(); };
    if (!bedItems.length) floor();                                 // al entrar, las camas ya; si sólo cambia el diseño, lo de antes se queda hasta que está lo nuevo
    camas.montar(list, () => { if (bedItems !== next) floor(); }, (made) => {
      for (const it of next) {
        const x = made.get(it.id); it.cell = new THREE.Group(); it.cell.position.set(it.cx, it.cy, 0);
        if (x) { it.a = x.a; it.mesh = x.mesh; it.cell.add(x.mesh); if (x.esc) it.cell.add(x.esc); }
        G.print.add(it.cell);
      }
      if (view.outlineMat) { view.outlineMat.clippingPlanes = [camas.plano]; view.outlineMat.needsUpdate = true; }
      restylePrint(); renderPanel();
      if (bedGrow && !calm()) camas.animar();
      bedGrow = false;
    });
  }
  /* con una pieza elegida sólo queda su nombre: los de las camas de atrás caían encima de ella */
  const bedIt = () => (bedSel && bedItems.find((x) => x.id === bedSel)) || null;
  const paintBedLabels = () => view.setLabelSet('bed', bedIt() ? bedLabels.filter((L) => L.id === bedSel) : bedLabels, { declutter: true });
  const bedN = () => { const it = bedIt(); return it && it.mesh ? Math.max(1, Math.min(camas.n, Math.ceil(it.pose.size[2] / camas.capa - 1e-6))) : camas.n; };      // con una pieza elegida, el mando recorre sus capas
  // el mando de las capas de la vista Cama: arriba, las piezas enteras; al bajar, se cortan todas a esa altura
  function bedCutText() {
    const i = camas.i, n = bedN(), h = Math.min(camas.alto, i * camas.capa); if (camas.n < 2) return '&nbsp;';           // (aún se están preparando)
    return i >= n ? `${bedIt() ? 'Entera' : 'Enteras'} · <b>${fmt(n)}</b> capas de ${fmt(camas.capa, 2)} mm` : `Capa <b>${fmt(i)}</b> de ${fmt(n)} · altura <b>${fmt(h, 1)} mm</b>`;
  }
  function paintBedCut() {
    const r = panel.querySelector('input[data-v="bedcut"]'), t = panel.querySelector('[data-v="bed-txt"]');
    if (r) { r.max = String(bedN()); r.value = String(Math.min(bedN(), camas.i)); paintRange(r); }
    if (t) t.innerHTML = bedCutText();
  }
  camas.alAnimar(paintBedCut);
  function setBedCut(i) { camas.parar(); camas.corte(i); paintBedCut(); return camas.i; }
  /* la pieza tocada, en un renglón */
  function bedPieceHtml() {
    const it = bedItems.find((x) => x.id === view.selected), I = it && it.a && insp.info(it.id); if (!I) return '';
    return `<div class="bedpz"><b>${esc(I.name)}</b><div class="bedpz-l">${renglonDe(it.a, I, fmt, fmtMin).map((t, k, L) => `<span>${esc(t)}${k < L.length - 1 ? ' ·' : ''}</span>`).join(' ')}</div>
      <div class="bedpz-b"><button type="button" class="u-b u-l" data-v="bed-all">Ver todas</button><button type="button" class="u-b u-l" data-v="bed-more" aria-pressed="${bedMore}">Todos los datos</button></div></div>`;
  }
  function buildLayers() {
    clearPrint();
    const items = pieceList();
    if (!items.length) { view.setLabelSet('bed', []); return; }
    let grp = items.find((g) => g.userData.id === layer.id);
    if (!grp) grp = items.find((g) => g.userData.id === view.selected) || items.find((g) => g.userData.cat === 'skin') || items[0];
    const changed = layer.id !== grp.userData.id;
    layer.id = grp.userData.id;
    const [bx, by, bz] = bedSize(), pose = printPose(grp, [bx, by, bz]);
    const geo = grp.userData.skin.geometry.clone();
    geo.applyMatrix4(pose.M);
    const pos = geo.attributes.position, H = Math.max(0.2, pose.size[2]), col = new Float32Array(pos.count * 3);
    const cc = new THREE.Color();
    for (let i = 0; i < pos.count; i++) { const c = heightColor(pos.getZ(i) / H); cc.setRGB(c[0], c[1], c[2], THREE.SRGBColorSpace); col[3 * i] = cc.r; col[3 * i + 1] = cc.g; col[3 * i + 2] = cc.b; }
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    const mesh = new THREE.Mesh(geo, layerMat);
    mesh.userData = { id: layer.id, kind: grp.userData.kind, group: grp.userData.group, part: 'layer' };
    const w = new THREE.Mesh(geo, layerWriter); w.renderOrder = 1; w.userData = { part: 'stencil', sharedGeo: true }; w.raycast = () => {};
    const bad = !pose.fits || pose.size[2] > bz + 0.5;
    const cell = new THREE.Group();
    cell.add(plate(bx, by, bad), volumeBox(bx, by, bz, bad), mesh, w);
    layerCap.scale.set(bx, by, 1);
    G.print.add(cell, layerCap);
    layer.height = H; layer.n = Math.max(1, Math.ceil(H / LAYER_H - 1e-6));
    if (changed || layer.i == null || layer.i > layer.n) layer.i = layer.n;
    view.setLabelSet('bed', []);
    setLayer(layer.i);
    restylePrint();
  }
  const volOf = (g) => { const s = g.userData.skin.geometry.boundingBox.getSize(new THREE.Vector3()); return s.x * s.y * s.z; };
  function setLayer(i) {
    layer.i = Math.max(1, Math.min(layer.n, Math.round(+i) || layer.n));
    const h = Math.min(layer.height, layer.i * LAYER_H);
    layerClip.constant = h + 1e-3;
    layerCap.position.set(0, 0, h);
    const t = panel.querySelector('[data-v="layer-txt"]');
    if (t) t.innerHTML = layerText();
    const r = panel.querySelector('input[data-v="layer"]');
    if (r && +r.value !== layer.i) r.value = String(layer.i);
    if (r) r.style.setProperty('--pct', ((layer.i - 1) / Math.max(1, layer.n - 1) * 100).toFixed(1) + '%');
    view.req();
  }
  function layerText() {
    const h = Math.min(layer.height, layer.i * LAYER_H);
    return `Capa <b>${fmt(layer.i)}</b> de ${fmt(layer.n)} <span class="muted">(${fmt(LAYER_H, 1)} mm)</span> · altura <b>${fmt(h, 1)} mm</b>`;
  }
  function restylePrint() {
    for (const it of bedItems) {
      if (!it.mesh) continue;
      const m = it.mesh.material;
      if (m && m.emissive) m.emissive.setHex(it.id === view.selected ? 0x0c2238 : 0x000000);   // (su color no cambia: la tapa del corte lleva el mismo)
      if (it.id === view.selected) view.addOutline(it.mesh); else view.removeOutline(it.mesh);
    }
    view.req();
  }
  function focusBed(id) {
    const it = bedItems.find((x) => x.id === id);
    if (!it) return false;
    bedSel = id;
    const c = { x: it.cx, y: it.cy }, [w, l, h] = it.pose.size.map((v) => v / 2);
    updateInsets();
    view.setView('piece', false, new THREE.Box3(new THREE.Vector3(c.x - w, c.y - l, 0), new THREE.Vector3(c.x + w, c.y + l, 2 * h)).expandByScalar(Math.max(6, 0.06 * Math.hypot(w, l, h), 28 - Math.max(w, l))), bedPad());
    return true;
  }
  /* se ha elegido otra pieza (tocándola, o en la lista): se acerca y sale su renglón */
  function bedPicked() {
    if (mode !== 'bed' || view.selected === bedSel) return;
    bedSel = view.selected; if (!bedSel) bedMore = false;
    paintBedLabels(); renderPanel(); if (bedSel) focusBed(bedSel);
  }
  function fitPrint() {
    const box = new THREE.Box3();
    G.print.updateMatrixWorld(true);
    G.print.traverse((o) => { if (o.isMesh && o.userData.part !== 'stencil' && o.geometry) { if (!o.geometry.boundingBox) o.geometry.computeBoundingBox(); box.union(o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld)); } });
    if (box.isEmpty()) return;
    box.expandByVector(box.getSize(new THREE.Vector3()).multiplyScalar(0.03));
    if (mode === 'bed') {
      const [bx, by] = bedSize(); box.pts = bedItems.flatMap((it) => { const [w, l, h] = it.pose.size; return [-1, 1].flatMap((a) => [-1, 1].flatMap((b) => [new THREE.Vector3(it.cx + a * bx / 2, it.cy + b * by / 2, 0), new THREE.Vector3(it.cx + a * w / 2, it.cy + b * l / 2, h)])); });
      updateInsets(); view.setView('bed', false, box, bedPad());
    } else view.setView('iso', false, box);
  }
  function buildPrint(grow) {
    if (mode === 'bed') buildBed(grow); else if (mode === 'layers') buildLayers();
    renderPanel();
  }
  const calm = () => !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  let printT = 0;
  const schedulePrint = (ms = 180) => { clearTimeout(printT); printT = setTimeout(() => { if (mode === 'bed' || mode === 'layers') buildPrint(); }, ms); };

  // ------------------------------------------------------------------ etiquetas de las juntas (modo Juntas)
  function updateJointLabels() {
    if (mode !== 'joints') { view.setLabelSet('joints', []); return; }
    const byId = new Map(view.activeGroups().map((g) => [g.userData.id, g]));
    const spots = jointSpots(ctx.getDesign(), ctx.getAf);
    view.setLabelSet('joints', spots.map((s) => ({ html: esc(s.text), cls: 'jlbl', pos: s.pos, follow: byId.get(s.follow) || byId.get(s.alt) || null })), { declutter: true });
  }

  // ------------------------------------------------------------------ cambiar de modo
  const painted = () => !ctx.look || ctx.look() === 'paint';
  /* qué icono de arriba va encendido (en foamboard y balsa sólo están «Pintado» y «Por dentro») */
  function paintModes() {
    const p = mode === 'solid' && painted(), inside = document.querySelector('#foam-inside');
    for (const b of bar.querySelectorAll('[data-look],[data-mode]')) { const on = b.dataset.look ? (ctx.plates && ctx.plates() ? painted() && !(inside && inside.classList.contains('on')) : p) : b.dataset.mode === mode && !(mode === 'solid' && p); b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); }
    if (inside) inside.setAttribute('aria-pressed', String(inside.classList.contains('on')));
  }
  function pickLook(v) {                                           // «Pintado»; en foamboard, tocarlo otra vez quita la pintura
    const inside = document.querySelector('#foam-inside');
    if (ctx.plates && ctx.plates()) { if (inside && inside.classList.contains('on')) { inside.click(); ctx.look('paint'); } else ctx.look(painted() ? 'pieces' : 'paint'); } else { if (mode !== 'solid') setMode('solid'); ctx.look(v); }
    paintModes();
  }
  const isReal = () => view.isReal && !!ctx.getBuilt();
  function setMode(name) {
    const q = String(name).toLowerCase(), m = MODES.find((x) => x.id === (OLD[q] || q) || x.t.toLowerCase() === q);
    if (!m) throw new Error(`modo de vista desconocido: ${name} (usa ${MODES.map((x) => x.id).join(', ')})`);
    const prev = mode, wasPrint = prev === 'bed' || prev === 'layers', isPrint = m.id === 'bed' || m.id === 'layers';
    mode = m.id;
    lsSet(LS.mode, mode);
    if (isPrint && !wasPrint) camSaved = { p: view.camera.position.clone(), t: view.orbit.target.clone() };
    view.setPrintMode(isPrint);
    applyMute();
    if (mode !== 'bed') { camas.quitar(); bedItems = []; bedMore = false; }
    if (!isPrint) { clearPrint(); bedItems = []; view.setLabelSet('bed', []); }
    styleAll();
    ensureAids(view.isReal ? 'real' : 'preview');
    updateJointLabels();
    root.dataset.vmode = mode; paintModes();
    if (isPrint) {
      bedSel = view.selected; buildPrint(prev !== 'bed'); if (mode !== 'bed' || !focusBed(bedSel)) fitPrint();        // (con una pieza ya elegida, a ella)
    }
    else {
      renderPanel();
      if (wasPrint && camSaved) { view.camera.position.copy(camSaved.p); view.orbit.target.copy(camSaved.t); view.orbit.update(); view.camera.updateMatrixWorld(); view.orbit.dispatchEvent({ type: 'change' }); camSaved = null; }        // (el aviso: las marcas que otros módulos pegan a la imagen se quedaban escondidas hasta mover la cámara)
    }
    insp.refresh();
    view.req();
    return mode;
  }

  // ------------------------------------------------------------------ leyenda
  function legendCounts() {
    const n = Object.fromEntries(LEGEND.map((l) => [l.k, 0]));
    for (const g of view.activeGroups()) {
      n[g.userData.cat] = (n[g.userData.cat] || 0) + 1;
      for (const f of g.userData.feats || []) n[f.userData.cat] = (n[f.userData.cat] || 0) + 1;
    }
    return n;
  }
  const legBtn = root.querySelector('#v-legend');
  /* la leyenda: los colores de lo que se ve y las casillas para esconder cada cosa. En foamboard y balsa es la suya (#foam-leg, foamui.js) */
  function openLegend(by) {
    if (ctx.plates && ctx.plates()) { const on = root.classList.toggle('leg-on'); legBtn.setAttribute('aria-pressed', String(on)); legBtn.classList.toggle('on', on); return; }
    const d = document.querySelector('#h-leyenda'); if (d && d.open) { d.close(); return; }
    const h = hoja({ id: 'h-leyenda', t: 'Leyenda', by, w: 350, modal: false, html: legendHtml(), close: () => { legBtn.setAttribute('aria-pressed', 'false'); legBtn.classList.remove('on'); } });
    beside(h, by); legBtn.setAttribute('aria-pressed', 'true'); legBtn.classList.add('on');
    h.onchange = (e) => { const k = e.target.dataset && e.target.dataset.leg; if (k) setLegend(k, e.target.checked); };
  }
  if (legBtn) legBtn.onclick = () => openLegend(legBtn);
  function renderLegend() {
    const d = document.querySelector('#h-leyenda'); if (!d || !d.open) return;
    const f = d.contains(document.activeElement) && document.activeElement.dataset.leg; d.querySelector('.u-hoja-c').innerHTML = legendHtml(); if (f) { const e = d.querySelector(`[data-leg="${f}"]`); if (e) e.focus(); }
  }
  function legendHtml() {
    const n = legendCounts(), multi = new Set(view.activeGroups().filter((g) => g.userData.cat === 'skin').map((g) => g.userData.color)).size > 2;
    const featsKnown = view.activeGroups().some((g) => !g.userData.extra && g.userData.feats);
    return `<div class="vlb">${legHint ? `<div class="vlhint">${legHint}</div>` : ''}
      ${LEGEND.filter((l) => !l.opt || n[l.k]).map((l) => {
        const none = !n[l.k] && (featsKnown || ['skin', 'ctrl', 'fuselage', 'joint', 'rod'].includes(l.k));
        const sw = l.k === 'skin' && multi ? 'class="multi"' : `style="background:${hex(l.c)}"`;
        return `<label class="vli ${none ? 'none' : ''}"${tip(`${l.h}${none ? ' — no hay en esta vista' : ''}`)}><input type="checkbox" data-leg="${l.k}" ${legend[l.k] ? 'checked' : ''}><i ${sw}></i>${esc(l.t)}</label>`;
      }).join('')}</div>`;
  }
  function setLegend(k, on) {
    if (!(k in legend)) throw new Error(`categoría desconocida: ${k} (usa ${Object.keys(legend).join(', ')})`);
    legend[k] = !!on; lsSet(LS.legend, legend);
    ensureAids(view.isReal ? 'real' : 'preview');
    styleAll(); renderLegend();
    if (mode === 'bed' || mode === 'layers') schedulePrint(0);
  }

  // ------------------------------------------------------------------ panel del modo (abajo a la derecha)
  function realNote() {
    const resp = ctx.getBuilt();
    if (isReal()) return '';
    if (resp) return `<div class="vnote">Estás viendo la vista previa. <button type="button" data-v="show-real" class="u-b u-l">Ver las piezas terminadas</button></div>`;
    return `<div class="vnote">${mode === 'joints' ? 'Juntas aproximadas: las de verdad, con su holgura, salen al preparar las piezas.' : mode === 'bed' ? 'Interior aproximado, sin juntas.' : 'Vista previa aproximada (sin juntas ni huecos).'}
      <button type="button" data-v="build" class="u-b u-l">Preparar las piezas</button></div>`;
  }
  function renderPanel() {
    const M = MODES.find((x) => x.id === mode);
    let html = '';
    if (mode === 'section') {
      const r = updateSection(), step = 1;
      html = `<div class="vph"><b>Sección</b></div>
        <div class="u-seg vaxis" role="group" aria-label="Hacia dónde corta">${Object.keys(AX).map((a) => `<button type="button" data-v="axis" data-a="${a}" aria-pressed="${a === sec.axis}"${tip(AX_TXT[a])}>${a.toUpperCase()}</button>`).join('')}</div>
        <div class="vrow"><input type="range" data-v="sec" min="${r.min.toFixed(1)}" max="${r.max.toFixed(1)}" step="${step}" value="${r.pos.toFixed(1)}" aria-label="Posición del corte">
        <span class="vval" data-v="sec-txt">${sec.axis.toUpperCase()} = ${fmt(r.pos)} mm</span><button type="button" class="u-ib" data-v="flip"${tip('', { n: 'Ver el otro lado del corte' })}>${ic('volteo')}</button></div>`;
    } else if (mode === 'layers') {
      const items = pieceList(), grp = items.find((g) => g.userData.id === layer.id);
      const pose = grp ? printPose(grp, bedSize()) : null, inf = grp ? insp.info(layer.id) : null;
      html = `<div class="vph"><b>Capas</b></div>
        <div class="vrow"><select data-v="layer-piece" aria-label="Pieza">${items.map((g) => `<option value="${esc(g.userData.id)}" ${g.userData.id === layer.id ? 'selected' : ''}>${esc((g.userData.piece || {}).name || g.userData.id)}</option>`).join('')}</select></div>
        ${grp ? `<div class="vrow"><input type="range" data-v="layer" min="1" max="${layer.n}" step="1" value="${layer.i}" aria-label="Capa"></div>
        <div class="vval" data-v="layer-txt">${layerText()}</div>
        <div class="help">Impresa mide ${pose.size.map((v) => fmt(v)).join(' × ')} mm ${pose.fits ? '<span class="ok">cabe</span>' : '<span class="no">no cabe</span>'}${inf && inf.print_min ? ` · ≈ ${fmtMin(inf.print_min)}` : ''}. ${pose.server ? '' : '<span class="muted">(postura calculada en el navegador)</span>'}</div>` : ''}`;
    } else if (mode === 'bed') {
      const bad = bedItems.filter((x) => x.bad).length, [bx, by, bz] = bedSize();
      const pz = bedPieceHtml();
      html = `<div class="vph"><b>Cama</b>${pz ? '' : `<span class="muted">Cada cuadro es tu cama: ${fmt(bx)} × ${fmt(by)} mm (alto ${fmt(bz)}).</span>`}</div>
        ${bedItems.length ? `<div class="vrow"><input type="range" data-v="bedcut" min="1" max="${bedN()}" step="1" value="${Math.min(bedN(), camas.i)}" aria-label="Hasta qué capa se ve"></div>
        <div class="vval" data-v="bed-txt">${bedCutText()}</div>` : ''}
        ${pz || `<div class="sum ${bad ? 'bad' : 'ok'}">${bedItems.length} piezas · ${bad ? `${bad} no ${bad === 1 ? 'cabe' : 'caben'} (en rojo)` : 'todas caben'}</div>`}`;
    }
    if (NEEDS_REAL.has(mode) || (mode !== 'solid' && !isReal() && ctx.getBuilt())) html += realNote();
    panel.innerHTML = html;
    panel.hidden = !html;
    panel.querySelectorAll('input[type=range]').forEach((r) => paintRange(r));
    root.style.setProperty('--vpanel-h', panel.hidden ? '0px' : `${panel.offsetHeight + 12}px`);
    updateInsets();
  }
  panel.addEventListener('input', (e) => {
    const t = e.target, v = t.dataset.v;
    if (v === 'sec') {
      sec.pos[sec.axis] = +t.value; const r = updateSection();
      const tx = panel.querySelector('[data-v="sec-txt"]'); if (tx) tx.textContent = `${sec.axis.toUpperCase()} = ${fmt(r.pos)} mm`;
      paintRange(t);
    } else if (v === 'layer') setLayer(+t.value);
    else if (v === 'bedcut') setBedCut(+t.value >= bedN() ? camas.n : +t.value);
  });
  panel.addEventListener('change', (e) => {
    const t = e.target;
    if (t.dataset.v === 'layer-piece') { layer.id = t.value; layer.i = null; insp.select(t.value, { from: 'layers' }); buildLayers(); renderPanel(); }
    if (t.dataset.v === 'sec') lsSet(LS.sec, { axis: sec.axis, flip: sec.flip });
  });
  panel.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const v = b.dataset.v;
    if (v === 'axis') { sec.axis = b.dataset.a; lsSet(LS.sec, { axis: sec.axis, flip: sec.flip }); renderPanel(); styleAll(); }
    else if (v === 'flip') { sec.flip[sec.axis] = !sec.flip[sec.axis]; lsSet(LS.sec, { axis: sec.axis, flip: sec.flip }); updateSection(); }
    else if (v === 'build') { if (ctx.build) ctx.build(); }
    else if (v === 'bed-all') { insp.select(null); fitPrint(); }
    else if (v === 'bed-more') { bedMore = !bedMore; b.setAttribute('aria-pressed', String(bedMore)); insp.refresh(); }
    else if (v === 'show-real') { if (ctx.setReal) ctx.setReal(true); }
  });
  const paintRange = (r) => { const lo = +r.min, hi = +r.max; r.style.setProperty('--pct', ((+r.value - lo) / ((hi - lo) || 1) * 100).toFixed(1) + '%'); };

  bar.addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.look) pickLook('paint'); else if (b.dataset.mode) { setMode(b.dataset.mode); if (b.dataset.mode === 'solid' && ctx.look) { ctx.look('pieces'); paintModes(); } } });
  root.addEventListener('click', (e) => { if (e.target.closest('#foam-inside')) queueMicrotask(paintModes); });

  // ------------------------------------------------------------------ en el teléfono: un solo botón, «Vista», con todo dentro
  const ANG = [['iso', 'Perspectiva', 'iso'], ['top', 'Arriba', 'avion'], ['side', 'Lado', 'lado'], ['front', 'Frente', 'frente']];
  function openViews(by) {
    const plates = ctx.plates && ctx.plates(), Q = (q) => root.querySelector(q), on = (e) => !!e && e.getAttribute('aria-pressed') === 'true', shown = (e) => !!e && !e.hidden && !(plates && /^(vspin|v-explode)$/.test(e.id));
    const line = (i, t, k, o = {}) => `<button type="button" class="u-mi" data-k="${k}"${o.h ? tip(o.h) : ''}${o.p == null ? '' : ` aria-pressed="${o.p}"`}>${ic(i)}<span>${t}</span>${o.s ? `<small>${o.s}</small>` : ''}</button>`;
    const inside = Q('#foam-inside'), modes = plates ? [line('pintura', 'Pintado', 'look', { h: PAINTED.h, p: on(bar.querySelector('[data-look]')) }), inside ? line('rayosx', 'Interior', 'inside', { h: inside.dataset.tip, p: inside.classList.contains('on') }) : '']
      : [line('pintura', 'Pintado', 'look', { h: PAINTED.h, p: on(bar.querySelector('[data-look]')) }), ...MODES.map((m) => line(m.ic, m.t, 'm:' + m.id, { h: m.h, p: on(bar.querySelector(`[data-mode="${m.id}"]`)) }))];
    const tog = (q, i, t, yes = 'sí', no = 'no') => { const e = Q(q); return shown(e) ? line(i, t, 'b:' + q, { s: on(e) ? yes : no }) : ''; };
    const h = hoja({ id: 'h-vista', t: 'Vista', by, w: 340, html: `<div class="u-cuatro">${ANG.map(([k, t, i]) => `<button type="button" class="u-tc" data-k="a:${k}" aria-pressed="${on(Q(`#vbar [data-view=${k}]`))}">${ic(i)}<span>${t}</span></button>`).join('')}</div><div class="u-hr"></div>${modes.join('')}<div class="u-hr"></div>${tog('#v-explode', 'separar', 'Despiece')}${tog('#v-marks', 'equilibrio', 'Equilibrio', 'se ve', 'no se ve')}${tog('#vspin', 'motor', 'Hélices')}${line('leyenda', 'Leyenda', 'leg')}${line('escala', 'Ampliar', 'big')}${line('info', 'Controles', 'how')}` });
    h.onclick = (e) => {
      const b = e.target.closest('[data-k]'); if (!b) { if (e.target === h || e.target.closest('[data-cierra]')) h.close(); return; } const k = b.dataset.k; h.close();
      if (k === 'look') pickLook('paint'); else if (k === 'inside') inside.click(); else if (k === 'leg') openLegend(by); else if (k === 'how') ctx.howTo(by); else if (k === 'big') root.querySelector('#stage').click();
      else if (k.startsWith('a:')) Q(`#vbar [data-view=${k.slice(2)}]`).click(); else if (k.startsWith('m:')) bar.querySelector(`[data-mode="${k.slice(2)}"]`).click(); else Q(k.slice(2)).click();
    };
  }
  { const t = root.querySelector('#vtop'); if (t) new ResizeObserver(() => { if (t.offsetHeight) root.style.setProperty('--vt', `${t.offsetHeight}px`); }).observe(t); }       // (si los iconos de arriba ocupan dos filas, lo de debajo baja)
  { const b = root.querySelector('#v-tel'); if (b) b.onclick = () => openViews(b); }

  // ------------------------------------------------------------------ eventos de la vista
  view.on('pieces', (which) => {
    if (which === 'real') ensureAids('real'); else scheduleAids('preview', 90);
    // hélices, alambres y tubos de cola forman parte del avión: se ponen al momento (si no, parpadearían al arrastrar un control)
    if (which === 'preview' && !view.printMode && hasBody(ctx.getDesign())) view.setExtras('preview', extrasFor('preview'));
    styleAll();
    if (mode === 'joints') updateJointLabels();
    if (mode === 'bed' || mode === 'layers') schedulePrint(which === 'real' ? 0 : 200);
    if (solo && !view.activeGroups().some((g) => g.userData.id === solo)) { solo = null; applyMute(); styleAll(); }
    insp.refresh();
  });
  view.on('show', () => {
    ensureAids(view.isReal ? 'real' : 'preview');
    styleAll(); renderLegend(); updateJointLabels();
    if (mode === 'bed' || mode === 'layers') schedulePrint(0); else renderPanel();
    insp.refresh();
  });
  view.on('edges', (grp) => styleGroup(grp));
  view.on('recolor', () => { renderLegend(); if (mode === 'bed') schedulePrint(0); });
  view.on('select', () => { restylePrint(); bedPicked(); });
  view.on('exploded', () => { if (mode === 'section') updateSection(); });
  // el alto del panel cambia también sin volver a pintarlo (en Cama, el mando sale o vuelve según esté la tarjeta): la tarjeta acaba siempre encima de él
  new ResizeObserver(() => { if (!panel.hidden) root.style.setProperty('--vpanel-h', `${panel.offsetHeight + 12}px`); }).observe(panel);
  // altura de capa o borde cambiados en «Imprimir»: las camas se rehacen con lo nuevo
  document.addEventListener('click', (e) => { if (mode === 'bed' && e.target.closest && e.target.closest('[data-pr]')) schedulePrint(60); });
  // «Cortar aquí» necesita la vista normal
  new MutationObserver(() => { if (root.classList.contains('cutting') && mode !== 'solid') setMode('solid'); }).observe(root, { attributes: true, attributeFilter: ['class'] });

  // ------------------------------------------------------------------ selección, tarjeta de info y medidas (inspect.js)
  // la vista se corre a la izquierda cuando la tarjeta (o el panel de Cama/Capas) tapa la derecha
  function updateInsets() {
    const card = root.querySelector('#vcard'), hoja = root.classList.contains('parts-side') && document.getElementById('partes');      // (con la hoja de Partes abierta manda ella: al cambiar de cuerpo el avión se metía debajo)
    // en Cama: con una pieza elegida, la vista le deja sitio al panel; en el teléfono (panel a lo ancho, abajo), siempre
    const w = root.clientWidth, pan = mode === 'bed' && !panel.hidden ? panel : null, wide = pan && pan.offsetWidth > 0.7 * w;
    const right = hoja && hoja.open ? hoja.offsetWidth + 20 : card && !card.hidden ? card.offsetWidth + 20 : pan && !wide && bedSel ? pan.offsetWidth + 20 : 0;
    if (mode === 'bed' || bedInset) { bedInset = mode === 'bed'; view.setInsets({ right, bottom: wide ? pan.offsetHeight + 12 : 0 }); } else view.setInsets({ right });
  }
  const insp = createInspector(view, ctx, {
    mode: () => mode,
    setMode,
    solo: () => solo,
    toggleSolo(id) {
      solo = solo === id ? null : id;
      styleAll(); applyMute();
      if (solo && !view.printMode) { const g = view.activeGroups().find((x) => x.userData.id === solo); if (g) view.setView('fit', false, new THREE.Box3().setFromObject(g.userData.skin)); }
      else if (!view.printMode) view.setView('fit');
      return solo;
    },
    hide(id) { hidden.add(id); if (solo === id) solo = null; styleAll(); applyMute(); if (view.printMode) schedulePrint(0); },
    showAll() { hidden.clear(); solo = null; styleAll(); applyMute(); if (view.printMode) schedulePrint(0); },
    hiddenCount: () => hidden.size,
    focusBed,
    layerPiece(id) { if (mode === 'layers' && id && id !== layer.id) { layer.id = id; layer.i = null; buildLayers(); renderPanel(); } },
    // objeto a medir: en Cama/Capas la pieza colocada; si no, su malla montada
    objectFor(id) {
      if (mode === 'bed') { const it = bedItems.find((x) => x.id === id); return it && it.mesh ? it.mesh : null; }
      if (mode === 'layers') { let o = null; G.print.traverse((n) => { if (!o && n.isMesh && n.userData.part === 'layer' && n.userData.id === id) o = n; }); return o; }
      const g = view.activeGroups().find((x) => x.userData.id === id);
      return g ? g.userData.skin : null;
    },
    extraById(id) { const g = view.activeGroups().find((x) => x.userData.id === id && x.userData.extra); return g ? g.userData.piece : null; },
    updateInsets: () => updateInsets(),
    quiet: () => mode === 'bed' && !bedMore,                        // en Cama basta el renglón del panel; la tarjeta entera, si se pide
  });

  // ------------------------------------------------------------------ arranque y API de pruebas
  renderLegend();
  const start = lsGet(LS.mode, 'solid');
  setMode(MODES.some((m) => m.id === start) ? start : 'solid');

  const api = {
    viewMode: (name) => (name != null ? setMode(name) : mode),
    paintViews: () => paintModes(), views: (by) => openViews(by || root.querySelector('#v-tel')),
    select: (id) => { insp.select(id ?? null); return insp.selected(); },
    selected: () => insp.selected(),
    info: (id) => insp.info(id ?? insp.selected()),
    explodeAmount: (k) => { if (k != null) { view.setExplodeAmount(+k, true); } return view.explodeAmount; },
    legend: (kind, on) => { if (kind == null) return { ...legend }; if (on != null) setLegend(kind, on); return legend[kind]; },
    section(axis, pos) {
      if (axis != null) { const a = String(axis).toLowerCase(); if (!(a in AX)) throw new Error('eje del corte: x, y o z'); sec.axis = a; }
      if (pos != null) sec.pos[sec.axis] = +pos;
      if (mode !== 'section') setMode('section'); else { renderPanel(); styleAll(); }
      return updateSection();
    },
    layer: (i) => { if (i != null && mode === 'layers') setLayer(i); return { id: layer.id, layer: layer.i, of: layer.n, height: layer.height }; },
    bedLayer: (i) => { if (i != null && mode === 'bed') setBedCut(i); return { layer: camas.i, of: camas.n, height: camas.alto, layer_h: camas.capa, moving: camas.anima || camas.espera }; },
    printSettings: (id) => { const it = bedItems.find((x) => x.id === id); return it ? it.a : null; },
    propSpin: (on) => { if (on != null) { view.setPropSpin(on); paintSpin(); } return view.propSpin; },
    bed: () => bedItems.map((x) => ({ id: x.id, size: x.pose.size.map((v) => Math.round(v * 10) / 10), fits: !x.bad, server_pose: x.pose.server })),
    aids: () => {
      const out = {};
      for (const g of view.activeGroups()) for (const f of g.userData.feats || []) out[f.userData.kind] = (out[f.userData.kind] || 0) + 1;
      out.extras = view.activeGroups().filter((g) => g.userData.extra).length;
      return out;
    },
    hide: (id) => { insp.hooks.hide(id); return [...hidden]; },
    showPiece: (id) => { hidden.delete(id); solo = null; styleAll(); applyMute(); if (view.printMode) schedulePrint(0); },
    showAll: () => insp.hooks.showAll(),
    solo: (id) => insp.hooks.toggleSolo(id),
    measure: (on) => insp.measure(on),
  };
  return api;
}
