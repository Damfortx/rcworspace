// Taller de aviones RC — vista 3D (three.js 0.160): escena, piezas (piel + aristas + refuerzos), marcadores de CG/MAC, cortes,
// vista separada (0–100 %), selección y etiquetas. Los modos (Rayos X, Corte, Capas, Cama…) están en viewmodes.js.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

import { propMesh } from './bodygeo.js?v=1';

export { THREE };
export const GROUP_COLORS = {
  wing: 0xece7dc, aileron: 0xf29a3b, htail: 0xe1e7ef, elevator: 0xf29a3b, vtail: 0xe1e7ef, rudder: 0xf29a3b, fuselage: 0x6fa8dc, hatch: 0x4fc9c0,
  elevon: 0xff8a5c, winglet: 0xe1e7ef, pod: 0x6fa8dc, motor_mount: 0x9b7653,
  flap: 0x9b8cf5, flaperon: 0xe86fa6, spoiler: 0xc3e65a,          // anexo 3: cada mando con su color (= controls.js CTRL_TYPES)
  // v3: más alas, cabina, carenados, góndolas, montantes, tren y flotadores
  wing2: 0xf1e3c4, wing3: 0xe6d9c0, canopy: 0x9ccbe6, cowl: 0x4a87c4, nacelle: 0x5b97cf, duct: 0x86a3bd, boom_mount: 0x8a7bd1, strut: 0xc79a5e, gear: 0xa8b0ba, wheel: 0x2b2f36, float: 0x7fc4d6, radio: 0xffc94d,
};
// nombre en español de cada grupo (leyenda, listas y fichas)
export const GROUP_LABEL = {
  wing: 'Ala', wing2: 'Segunda ala', wing3: 'Tercera ala', htail: 'Cola horizontal', vtail: 'Deriva', winglet: 'Derivas de punta', fuselage: 'Fuselaje', hatch: 'Tapa', pod: 'Cápsula', motor_mount: 'Bancada del motor',
  aileron: 'Alerones', flap: 'Flaps', flaperon: 'Flaperones', elevon: 'Elevones', spoiler: 'Spoilers', elevator: 'Elevador', rudder: 'Timón de dirección',
  canopy: 'Cabina', cowl: 'Carenado', nacelle: 'Góndolas', duct: 'Tomas y tobera', boom_mount: 'Soportes de tubos', strut: 'Montantes', gear: 'Tren', wheel: 'Ruedas', float: 'Flotadores', radio: 'Servos y mandos',
};
export const PIECE_COLORS = [0x5aa9e6, 0x7bc87b, 0xe5a53b, 0xb48ad9, 0x4fc9c0, 0xe08a4a, 0xd9c36b, 0x8fb3ff, 0x9dd39a, 0xd98bb4, 0x6fd0e8, 0xc4a3f0];
export const RED = 0xe5534b;
export const hex = (c) => '#' + c.toString(16).padStart(6, '0');

export function colorOf(piece, idx, mode) {
  if (mode === 'pieces') return piece.fits === false ? RED : PIECE_COLORS[idx % PIECE_COLORS.length];
  return GROUP_COLORS[piece.group] ?? 0xcccccc;
}

// categoría de la leyenda de cada pieza y de cada ayuda («feature»)
const CTRL_GROUPS = new Set(['aileron', 'elevator', 'rudder', 'elevon', 'flap', 'flaperon', 'spoiler']), BODY_GROUPS = new Set(['fuselage', 'hatch', 'pod', 'motor_mount', 'canopy', 'cowl', 'nacelle', 'boom_mount', 'duct']);
const EXTRA_CAT = { pin: 'joint', wire: 'gear', axle: 'gear', prop: 'engine', motor: 'engine', edf: 'engine' };
export function catOf(p) {
  if (p.extra) return EXTRA_CAT[p.kind] || 'rod';
  if (/_key$/.test(p.id || '')) return 'joint';
  if (CTRL_GROUPS.has(p.group)) return 'ctrl';
  if (BODY_GROUPS.has(p.group)) return 'fuselage';
  if (p.group === 'gear' || p.group === 'wheel' || p.group === 'float') return 'gear';
  if (p.group === 'strut') return 'strut';
  return 'skin';
}
// (bore = agujero del tubo de carbono a lo largo del larguero: «Huecos», pero no sale en el modo Juntas)
export const FEAT_CAT = { rib: 'rib', spar: 'spar', joint: 'joint', socket: 'socket', hole: 'socket', bore: 'socket', firewall: 'fuselage', hinge: 'ctrl', rod: 'rod', joiner: 'rod', pin: 'joint', servo: 'socket' };
// (servo = bolsillo del servo en el intradós: oscuro y opaco, se ve también en la vista normal desde abajo)
export const FEAT_COLORS = { rib: 0x5fd08a, spar: 0x4f9cf0, joint: 0xffc94a, socket: 0xc77dff, hole: 0xc77dff, bore: 0xc77dff, firewall: 0x9b7653, hinge: 0xff5fa2, rod: 0x1f2124, joiner: 0x1f2124, pin: 0xd6b07a, servo: 0x2a2f38, tube: 0x1f2124, wire: 0xb9c0c8, axle: 0xb9c0c8, prop: 0x24272c, motor: 0x3a4048, edf: 0x4b535d };

export const CREASE = 30 * Math.PI / 180;
// malla {v, i} → BufferGeometry; crease > 0: normales con pliegue (aristas vivas, curvas suaves)
export function geoFrom(m, crease = 0) {
  let g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(m.v, 3));
  const n = m.v.length / 3;
  if (m.uv && m.uv.length === m.v.length) g.setAttribute('paintUv', new THREE.Float32BufferAttribute(m.uv, 3));   // coordenadas de pintura (paint.js)
  g.setIndex(new THREE.BufferAttribute(n > 65535 ? Uint32Array.from(m.i) : Uint16Array.from(m.i), 1));
  if (crease > 0) {
    try { const c = toCreasedNormals(g, crease); g.dispose(); g = c; } catch (err) { g.computeVertexNormals(); }
  } else g.computeVertexNormals();
  g.computeBoundingBox(); g.computeBoundingSphere();
  return g;
}
// plástico impreso: un poco de brillo (clearcoat) y reflejos suaves del entorno
export const matOf = (color) => new THREE.MeshPhysicalMaterial({
  color, roughness: 0.5, metalness: 0, clearcoat: 0.28, clearcoatRoughness: 0.45, envMapIntensity: 0.85,
  side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
});
// cabina translúcida y goma de las ruedas
export function matFor(group, color) {
  const m = matOf(color);
  if (group === 'canopy') Object.assign(m, { transparent: true, opacity: 0.46, roughness: 0.06, clearcoat: 1, clearcoatRoughness: 0.04, envMapIntensity: 1.5, depthWrite: false });
  else if (group === 'wheel') Object.assign(m, { roughness: 0.82, clearcoat: 0.05, envMapIntensity: 0.45 });
  m.userData.glass = group === 'canopy';
  return m;
}
// detalles de una pieza (ventanas, interior de tomas y toberas, llantas): materiales compartidos
const SUB = { window: [0x15293d, 0.08, 0.2, 1.6], dark: [0x0c0f14, 0.75, 0, 0.35], duct: [0x343a42, 0.42, 0.7, 0.8], rim: [0xd3d8de, 0.35, 0.35, 1] };
const subMats = {};
export function subMat(kind) {
  if (subMats[kind]) return subMats[kind];
  const [color, roughness, metalness, envMapIntensity] = SUB[kind] || SUB.dark;
  const m = new THREE.MeshPhysicalMaterial({ color, roughness, metalness, envMapIntensity, clearcoat: kind === 'window' ? 1 : 0, clearcoatRoughness: 0.05, side: THREE.DoubleSide });
  m.userData.keep = true;
  return (subMats[kind] = m);
}
// material de las ayudas (compartido: no se libera al regenerar)
const featMats = {};
export function featMat(kind) {
  if (featMats[kind]) return featMats[kind];
  const ghost = kind === 'socket' || kind === 'hole' || kind === 'bore', semi = kind === 'spar';     // el tubo deja ver la varilla negra
  const m = new THREE.MeshPhysicalMaterial({
    color: FEAT_COLORS[kind] ?? 0xcccccc, roughness: ['rod', 'joiner', 'tube', 'wire', 'motor'].includes(kind) ? 0.32 : 0.5, metalness: ['wire', 'axle', 'motor', 'edf'].includes(kind) ? 0.75 : 0,
    clearcoat: ['rod', 'joiner', 'tube', 'prop'].includes(kind) ? 0.9 : 0.25, clearcoatRoughness: 0.3, side: THREE.DoubleSide,
    transparent: ghost || semi, opacity: ghost ? 0.38 : semi ? 0.55 : 1, depthWrite: !ghost,
  });
  m.userData.keep = true;
  featMats[kind] = m;
  return m;
}
export const edgeMats = {
  normal: new THREE.LineBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.22, depthWrite: false }),
  sel: new THREE.LineBasicMaterial({ color: 0x8fd0ff, transparent: true, opacity: 0.95, depthWrite: false }),
};
for (const m of Object.values(edgeMats)) m.userData.keep = true;
const SEL_TINT = new THREE.Color(0x3d8ef0);
// contorno de la pieza elegida: «casco invertido» (caras de atrás infladas a lo largo de la normal), grosor según la distancia
const outlineW = { value: 1.5 };
export const outlineMat = new THREE.MeshBasicMaterial({ color: 0x5ab4ff, side: THREE.BackSide, toneMapped: false });
outlineMat.userData.keep = true;
outlineMat.onBeforeCompile = (sh) => {
  sh.uniforms.uOut = outlineW;
  sh.vertexShader = 'uniform float uOut;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n\ttransformed += normalize( normal ) * uOut;');
};
// ¿las normales apuntan hacia fuera? (las mallas de la vista previa mezclan el sentido de los triángulos: ahí no hay contorno)
function outwardOK(geo) {
  if (geo.userData.outward != null) return geo.userData.outward;
  const p = geo.attributes.position, n = geo.attributes.normal;
  if (!p || !n) return (geo.userData.outward = false);
  if (!geo.boundingBox) geo.computeBoundingBox();
  const c = geo.boundingBox.getCenter(new THREE.Vector3()), step = Math.max(1, Math.floor(p.count / 3000));
  let good = 0, tot = 0;
  for (let i = 0; i < p.count; i += step, tot++) {
    if ((p.getX(i) - c.x) * n.getX(i) + (p.getY(i) - c.y) * n.getY(i) + (p.getZ(i) - c.z) * n.getZ(i) > 0) good++;
  }
  return (geo.userData.outward = tot > 0 && good / tot > 0.8);
}
export function addOutline(mesh) {
  if (!mesh || mesh.userData.outline || !outwardOK(mesh.geometry)) return;
  const o = new THREE.Mesh(mesh.geometry, outlineMat);
  o.userData = { part: 'stencil', outline: true, sharedGeo: true }; o.raycast = () => {};
  mesh.add(o); mesh.userData.outline = o;
}
export function removeOutline(mesh) {
  if (!mesh || !mesh.userData.outline) return;
  mesh.remove(mesh.userData.outline); mesh.userData.outline = null;
}

// disco translúcido de la hélice girando (más denso hacia la punta) — textura compartida
let discMatC = null;
function discMat() {
  if (discMatC) return discMatC;
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'), gr = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  gr.addColorStop(0, 'rgba(190,205,225,0)'); gr.addColorStop(0.12, 'rgba(190,205,225,0.05)'); gr.addColorStop(0.85, 'rgba(200,214,232,0.17)'); gr.addColorStop(0.945, 'rgba(255,196,84,0.42)'); gr.addColorStop(0.985, 'rgba(255,196,84,0.42)'); gr.addColorStop(1, 'rgba(255,196,84,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  discMatC = new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, side: THREE.DoubleSide, toneMapped: false });
  discMatC.userData.keep = true;
  return discMatC;
}

const EXPLODE_K = 1.6;
// separación de la «vista separada» según el grupo de la pieza (si la pieza no trae la suya)
function explodeOffset(group, c, ctx) {
  const k = 0.3, sy = Math.sign(c[1]) || 1;
  const o = [c[0] * 0.25, 0, 0];
  if (group === 'wing' || group === 'aileron' || group === 'flap' || group === 'flaperon' || group === 'spoiler') { o[1] = c[1] * k + sy * 25; o[2] = 70 * ctx.wingUp; if (group !== 'wing') o[0] += 40; }
  else if (group === 'htail' || group === 'elevator') { o[1] = c[1] * k + sy * 20; o[2] = 30; o[0] += group === 'elevator' ? 70 : 40; }
  else if (group === 'vtail' || group === 'rudder') { o[2] = (c[2] - ctx.vz) * k + 60; o[0] += group === 'rudder' ? 70 : 40; }
  else if (group === 'wing2' || group === 'wing3') o[2] = 130;
  else if (group === 'canopy' || group === 'nacelle') o[2] = 60;
  else if (group === 'cowl') o[0] = -55;
  else if (group === 'gear' || group === 'wheel' || group === 'float' || group === 'boom_mount') { o[1] = c[1] * k; o[2] = -45; }
  else if (group === 'hatch') o[2] = 50;
  return new THREE.Vector3(...o);
}

export function createView(el) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x111c2b);
  const camera = new THREE.PerspectiveCamera(40, 1, 2, 40000);
  camera.up.set(0, 0, 1);
  camera.position.set(-700, -1100, 650);
  const renderer = new THREE.WebGLRenderer({ antialias: true, stencil: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.93;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.localClippingEnabled = true;
  renderer.shadowMap.autoUpdate = false;                         // la sombra se recalcula sólo cuando cambia algo (no en cada vuelta de hélice)
  el.prepend(renderer.domElement);
  // entorno de estudio (reflejos suaves en el plástico) + sol con sombras suaves sobre el suelo
  try {
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(renderer), 0.04).texture;
    pmrem.dispose();
  } catch (err) { console.warn('sin entorno PMREM', err); }
  scene.add(new THREE.HemisphereLight(0xffffff, 0x445566, 0.45));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(-400, -600, 900); scene.add(sun, sun.target);
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.6; sun.shadow.radius = 4;
  const fill = new THREE.DirectionalLight(0xffffff, 0.35); fill.position.set(600, 500, -200); scene.add(fill);
  const grid = new THREE.GridHelper(5000, 60, 0x344e69, 0x213045); grid.rotation.x = Math.PI / 2; scene.add(grid);
  const shadowPlane = new THREE.Mesh(new THREE.PlaneGeometry(8000, 8000), new THREE.ShadowMaterial({ opacity: 0.32 }));
  shadowPlane.receiveShadow = true; shadowPlane.position.z = 0.3; scene.add(shadowPlane);
  // «suelo» claro y difuminado bajo el avión: sin él la sombra no se ve sobre el fondo oscuro
  const glowTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 128;
    const g = c.getContext('2d'), gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, 'rgba(120,132,150,0.30)'); gr.addColorStop(0.55, 'rgba(110,122,140,0.14)'); gr.addColorStop(1, 'rgba(110,122,140,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  const floorGlow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: glowTex, transparent: true, depthWrite: false, toneMapped: false }));
  floorGlow.renderOrder = -1; scene.add(floorGlow);
  const orbit = new OrbitControls(camera, renderer.domElement);
  orbit.target.set(350, 0, 0); orbit.enableDamping = true; orbit.dampingFactor = 0.12; orbit.zoomToCursor = true; orbit.screenSpacePanning = true;
  orbit.minDistance = 30; orbit.maxDistance = 12000;
  orbit.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.PAN, RIGHT: THREE.MOUSE.PAN };

  const G = {};
  for (const k of ['preview', 'real', 'deco', 'markers', 'cuts', 'hover', 'print', 'overlay', 'alt']) { G[k] = new THREE.Group(); scene.add(G[k]); }
  G.real.visible = false; G.print.visible = false; G.alt.visible = false;
  let altOn = false;             // vista alternativa (avión de foamboard, foam3d.js): sustituye a la vista previa y a las piezas reales

  // hélices girando despacio (se apaga con setPropSpin; por defecto parado si el sistema pide menos movimiento)
  const calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const spin = { on: !calm, a: 0.6, t: 0, slow: 0, set: new Set() };
  let groundFix = null;                                          // Z del suelo bajo las ruedas (lo manda la vista previa con tren)
  let dirty = true, anim = null, exK = 0, exTarget = 0, exLast = 1, hi = null, sel = null, hov = null;
  let realOn = false, cutsOn = true, markersOn = true, printMode = false;
  const labelSets = { markers: [] }, labelHidden = {};
  const listeners = {};
  const emit = (type, data) => { for (const fn of listeners[type] || []) { try { fn(data); } catch (err) { console.error(err); } } };
  const req = () => { dirty = true; };
  orbit.addEventListener('change', req);
  orbit.addEventListener('start', () => { anim = null; });

  const labelBox = el.querySelector('#labels');
  // hueco a la derecha (tarjeta de la pieza / panel): la imagen entera se encoge en la zona libre de la izquierda (setViewOffset),
  // así no se corta nada de lo que se veía y el centro queda en el hueco libre
  let insetR = 0, insetCur = 0;
  let insetB = 0;                                                // hueco abajo (palancas y esquema de «Servos y mandos», radiolab.js)
  let insetT = 0, topCur = 0;                                     // cuánto baja la imagen, sin encogerla (la tarjeta «¿Va a volar bien?» abierta en una ventana estrecha, equipo3d.js)
  function applyInset() {
    const w = el.clientWidth, h = el.clientHeight, r = Math.round(insetCur), t = Math.round(topCur);
    if (!w || !h) return;
    camera.aspect = w / h;
    if (insetB > 0) { const k = Math.min((w - r) / w, (h - insetB) / h), fw = w * k, fh = h * k; camera.setViewOffset(fw, fh, -(w - r - fw) / 2, -(h - insetB - fh) / 2, w, h); }
    else if (r > 0) { const fw = w - r, fh = h * fw / w; camera.setViewOffset(fw, fh, 0, (fh - h) / 2 - t, w, h); }
    else if (t > 0) camera.setViewOffset(w, h, 0, -t, w, h);
    else if (camera.view && camera.view.enabled) camera.clearViewOffset();
    camera.updateProjectionMatrix();
  }
  function setInsets(o) {
    insetR = Math.max(0, Math.min(el.clientWidth * 0.45, +(o && o.right) || 0)); if (o && 'top' in o) insetT = Math.max(0, Math.min(el.clientHeight * 0.4, +o.top || 0)); req();
    if (o && 'bottom' in o) { const b = Math.max(0, Math.min(el.clientHeight * 0.6, +o.bottom || 0)); if (b !== insetB) { insetB = b; applyInset(); } }
  }
  function resize() {
    const w = el.clientWidth, h = el.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h); applyInset(); req();
  }
  new ResizeObserver(resize).observe(el);
  resize();

  const v3 = new THREE.Vector3();
  function updateLabels() {
    const w = el.clientWidth, h = el.clientHeight;
    for (const key of Object.keys(labelSets)) {
      if (labelHidden[key]) continue;
      const placed = labelSets[key].declutter ? [] : null;
      for (const L of labelSets[key]) {
        v3.set(...L.pos);
        if (L.follow && L.follow.position) v3.add(L.follow.position);
        v3.project(camera);
        let vis = v3.z < 1 && Math.abs(v3.x) < 1.2 && Math.abs(v3.y) < 1.2 && (!L.follow || L.follow.visible !== false);
        const x = (v3.x + 1) / 2 * w, y = (1 - v3.y) / 2 * h;
        if (vis && placed) {                                  // sin amontonar: si tapa a otra ya colocada, no se muestra
          if (!L.size) L.size = [L.el.offsetWidth || 80, L.el.offsetHeight || 18];
          if (L.ancho) { v3.set(...L.pos); v3.x += L.ancho; v3.project(camera); if (L.size[0] > 2.4 * Math.abs((v3.x + 1) / 2 * w - x)) { L.el.style.display = 'none'; continue; } }      // (mucho más ancha que su cama: de lejos sólo taparía piezas)
          const r = [x - L.size[0] / 2 - 3, y, x + L.size[0] / 2 + 3, y + L.size[1] + 2];
          if (placed.some((q) => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1])) vis = false;
          else placed.push(r);
        }
        L.el.style.display = vis ? '' : 'none';
        if (vis) L.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      }
    }
  }
  function applyExplode() {
    for (const g of [G.preview, G.real]) for (const m of g.children) if (m.userData.off) {
      m.position.copy(m.userData.off).multiplyScalar(exK);
      if (m.userData.manualOffset) m.position.add(m.userData.manualOffset);
    }
  }
  // sombra: la cámara del sol abarca lo que se ve
  const shadowBox = new THREE.Box3();
  function fitShadow() {
    const box = boxOfVisible(), c = box.getCenter(new THREE.Vector3()), r = Math.max(100, box.getSize(new THREE.Vector3()).length() / 2 * 1.15);
    sun.target.position.copy(c);
    sun.position.copy(c).add(new THREE.Vector3(-0.35, -0.5, 1).normalize().multiplyScalar(r * 2.2));
    const cam = sun.shadow.camera;
    cam.left = -r; cam.right = r; cam.top = r; cam.bottom = -r; cam.near = r * 0.2; cam.far = r * 4.4;
    cam.updateProjectionMatrix(); sun.target.updateMatrixWorld();
    shadowBox.copy(box);
    floorGlow.position.set(c.x, c.y, shadowPlane.position.z - 0.2);
    floorGlow.scale.set(r * 2.6, r * 2.6, 1);
  }
  function loop(now) {
    requestAnimationFrame(loop);
    let moving = false;
    if (anim) {
      const u = Math.min(1, (now - anim.t) / anim.dur), e = u < 0.5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2;
      camera.position.lerpVectors(anim.p0, anim.p1, e); orbit.target.lerpVectors(anim.q0, anim.q1, e);
      if (u >= 1) anim = null;
      moving = true;
    }
    if (insetCur !== insetR) { const s = Math.sign(insetR - insetCur); insetCur += s * Math.min(Math.abs(insetR - insetCur), 26); applyInset(); moving = true; }
    if (topCur !== insetT) { topCur += Math.sign(insetT - topCur) * Math.min(Math.abs(insetT - topCur), 26); applyInset(); moving = true; }
    if (exK !== exTarget) {
      const s = Math.sign(exTarget - exK); exK += s * Math.min(Math.abs(exTarget - exK), 0.06); applyExplode(); placeGround(); moving = true;
      if (exK === exTarget) { fitShadow(); emit('exploded', exK); }
    }
    if (orbit.update()) moving = true;
    if (moving || dirty) {
      outlineW.value = Math.min(12, Math.max(0.25, camera.position.distanceTo(orbit.target) * 0.0026));
      if (!api.shadowHold) renderer.shadowMap.needsUpdate = true;      // (shadowHold: equipo lento moviendo los mandos, radiolab.js)
      renderer.render(scene, camera); updateLabels(); dirty = false; emit('frame');
    } else if (spin.on && spin.set.size && now - spin.t > 32 && document.hasFocus()) {
      const vis = [...spin.set].filter((m) => m.parent && m.parent.visible && m.visible && m.parent.parent && m.parent.parent.visible);
      if (vis.length) { spin.a = (spin.a + Math.min(100, now - spin.t) * 0.0042) % (2 * Math.PI); for (const m of spin.set) m.rotation.x = spin.a * (m.userData.dir || -1); renderer.render(scene, camera); }
      // equipo lento (o sin tarjeta gráfica): si los fotogramas tardan demasiado, las hélices se paran solas
      const gap = now - spin.t; spin.slow = vis.length && gap > 130 && gap < 4000 ? spin.slow + 1 : Math.max(0, spin.slow - 1);
      if (spin.slow > 6) { spin.on = false; spin.slow = 0; emit('spin', 'slow'); }
      spin.t = now;
    }
  }
  requestAnimationFrame(loop);

  function disposeTree(o) {
    o.traverse((n) => {
      if (n.geometry && !(n.geometry.userData && n.geometry.userData.keep)) n.geometry.dispose();
      if (n.material) [].concat(n.material).forEach((m) => { if (!(m.userData && m.userData.keep)) m.dispose(); });
    });
  }
  function clear(g) {
    for (const o of [...g.children]) { g.remove(o); disposeTree(o); }
  }
  /* Cada pieza es un Group (posición = separación) con: skin (la malla de la pieza), edges (aristas suaves, se crean al quedar quieta la vista)
     y feats (ayudas: costillas, largueros, juntas…, se crean cuando un modo las pide). userData: {id, kind, group, idx, off, cat, skin, color, piece, which} */
  function makePiece(p, idx, color, ctx, which, meshKey = 'mesh') {
    const m = p[meshKey];
    if (!m || !m.i || !m.i.length) return null;
    const geo = geoFrom(m, which === 'real' ? CREASE : 0);
    const skin = new THREE.Mesh(geo, matFor(p.group, color));
    skin.castShadow = true;
    const grp = new THREE.Group();
    const c = geo.boundingBox.getCenter(new THREE.Vector3());
    // separación: la que manda el servidor (o la misma regla calculada en la vista previa); si falta, una por grupo
    const off = Array.isArray(p.explode) && p.explode.length === 3 ? new THREE.Vector3(...p.explode).multiplyScalar(EXPLODE_K) : explodeOffset(p.group, [c.x, c.y, c.z], ctx);
    grp.userData = { id: p.id, kind: p.kind, group: p.group, idx, off, cat: catOf(p), skin, color, piece: p, which, edges: null, feats: null };
    skin.userData = { id: p.id, part: 'skin', pg: grp };
    grp.add(skin);
    if (p.sub) grp.userData.subs = p.sub.map((q) => {             // ventanas, interior de tomas y toberas, llantas
      const o = new THREE.Mesh(geoFrom(q.mesh, 0), subMat(q.kind));
      o.userData = { id: p.id, part: 'sub', pg: grp }; o.raycast = () => {};
      grp.add(o); return o;
    });
    grp.position.copy(off).multiplyScalar(exK);
    return grp;
  }
  function addPieces(g, list, mode, ctx, which) {
    clear(g);
    list.forEach((p, idx) => {
      const grp = makePiece(p, idx, colorOf(p, idx, mode), ctx, which);
      if (grp) g.add(grp);
    });
    restyleSel();
    fitShadow();
    scheduleEdges();
    req();
    emit('pieces', which);
  }
  // piezas no impresas (tubos de carbono, pasadores): extras = [{id, kind, name, mesh, off:[x,y,z]}]
  function setExtras(which, list) {
    const g = which === 'real' ? G.real : G.preview;
    for (const o of [...g.children]) if (o.userData.extra) { g.remove(o); disposeTree(o); }
    for (const e of list || []) {
      if (!e.mesh || !e.mesh.i || !e.mesh.i.length) continue;
      const isProp = e.kind === 'prop' && Number.isFinite(+e.x) && +(e.prop_d || e.d) > 0;
      const geo = geoFrom(isProp ? propGeo(e) : e.mesh, 0), skin = new THREE.Mesh(geo, featMat(FEAT_COLORS[e.kind] != null ? e.kind : 'rod'));
      skin.castShadow = !isProp;
      const grp = new THREE.Group();
      grp.userData = { id: e.id, kind: e.kind, group: 'extra', idx: -1, off: new THREE.Vector3(...(e.off || [0, 0, 0])), cat: catOf({ ...e, extra: true }), skin, color: FEAT_COLORS[e.kind] ?? 0x1f2124, piece: e, which, extra: true, edges: null, feats: [] };
      skin.userData = { id: e.id, part: 'skin', pg: grp };
      grp.add(skin);
      if (isProp) {                                              // gira alrededor de su eje, con el disco que barre
        skin.position.set(+e.x, +e.y || 0, +e.z || 0); skin.rotation.x = spin.a; skin.userData.dir = +e.dir || -1; spin.set.add(skin);
        const r = +(e.prop_d || e.d) / 2, disc = new THREE.Mesh(new THREE.PlaneGeometry(2 * r, 2 * r), discMat());
        disc.rotation.y = Math.PI / 2; disc.position.copy(skin.position); disc.raycast = () => {}; disc.renderOrder = 3; disc.userData = { part: 'disc', pg: grp };
        grp.add(disc);
      }
      grp.position.copy(grp.userData.off).multiplyScalar(exK);
      g.add(grp);
    }
    for (const m of [...spin.set]) if (!m.parent || !m.parent.parent) spin.set.delete(m);
    req(); emit('extras', which);
  }
  // palas centradas en el buje (el eje es X)
  const propGeo = (e) => { const b = { v: [], i: [], grid(R) { const base = this.v.length / 3, C = R[0].length; for (const r of R) for (const p of r) this.v.push(p[0], p[1], p[2]); for (let r = 0; r < R.length - 1; r++) for (let c = 0; c < C - 1; c++) { const a = base + r * C + c; this.i.push(a, a + C, a + 1, a + 1, a + C, a + C + 1); } }, fan(c, ring) { const base = this.v.length / 3; this.v.push(c[0], c[1], c[2]); for (const p of ring) this.v.push(p[0], p[1], p[2]); for (let k = 0; k < ring.length - 1; k++) this.i.push(base, base + 1 + k, base + 2 + k); } }; propMesh(b, { x: 0, y: 0, z: 0, d: +(e.prop_d || e.d), dir: +e.dir || -1 }, 0); return { v: b.v, i: b.i }; };
  function setPropSpin(on) { spin.on = !!on; req(); }
  // ayudas de una pieza: feats = [{kind, mesh}] en posición de ensamble
  function setFeatures(grp, feats) {
    if (grp.userData.featGroup) { grp.remove(grp.userData.featGroup); disposeTree(grp.userData.featGroup); }
    const fg = new THREE.Group();
    for (const f of feats || []) {
      if (!f || !f.mesh || !f.mesh.i || !f.mesh.i.length) continue;
      const mesh = new THREE.Mesh(geoFrom(f.mesh, 0), featMat(f.kind));
      mesh.userData = { id: grp.userData.id, part: 'feat', kind: f.kind, cat: FEAT_CAT[f.kind] || 'skin', pg: grp };
      fg.add(mesh);
    }
    grp.add(fg);
    grp.userData.feats = fg.children;
    grp.userData.featGroup = fg;
    req();
    return fg;
  }
  // Aristas de más de 25°, sin las motas: una rayita suelta y abierta de menos de 14 mm es un defecto del mallado en una pared curva, no un borde
  function cleanEdges(geo) {
    const E = new THREE.EdgesGeometry(geo, 25), a = E.attributes.position.array, n = a.length / 6; if (n < 2) return E;
    const ids = new Map(), up = [], deg = [], len = [], vid = (k) => { const q = `${Math.round(a[k] * 50)},${Math.round(a[k + 1] * 50)},${Math.round(a[k + 2] * 50)}`; let i = ids.get(q); if (i === undefined) { i = up.length; ids.set(q, i); up.push(i); deg.push(0); len.push(0); } return i; };
    const root = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }, at = new Int32Array(n * 2);
    for (let s = 0; s < n; s++) { const i = at[2 * s] = vid(6 * s), j = at[2 * s + 1] = vid(6 * s + 3); deg[i]++; deg[j]++; up[root(i)] = root(j); }
    for (let s = 0; s < n; s++) len[root(at[2 * s])] += Math.hypot(a[6 * s] - a[6 * s + 3], a[6 * s + 1] - a[6 * s + 4], a[6 * s + 2] - a[6 * s + 5]);
    const open = new Set(); deg.forEach((d, i) => { if (d === 1) open.add(root(i)); });
    const keep = []; for (let s = 0; s < n; s++) { const r = root(at[2 * s]); if (len[r] >= 14 || !open.has(r)) for (let k = 0; k < 6; k++) keep.push(a[6 * s + k]); }
    if (keep.length < a.length) E.setAttribute('position', new THREE.Float32BufferAttribute(keep, 3));
    return E;
  }
  // aristas suaves (umbral 25°): se calculan poco a poco cuando la vista deja de cambiar
  let edgeT = 0;
  function scheduleEdges() {
    clearTimeout(edgeT);
    edgeT = setTimeout(function step() {
      const t0 = performance.now();
      for (const g of [G.real, G.preview]) for (const grp of g.children) {
        if (grp.userData.edges || grp.userData.extra || !grp.userData.skin) continue;
        const e = new THREE.LineSegments(cleanEdges(grp.userData.skin.geometry), grp.userData.id === sel ? edgeMats.sel : (grp.userData.edgeMat || edgeMats.normal));
        e.userData = { part: 'edges', pg: grp };
        e.raycast = () => {};
        grp.userData.edges = e; grp.add(e);
        emit('edges', grp);
        if (performance.now() - t0 > 30) { edgeT = setTimeout(step, 16); req(); return; }
      }
      req();
    }, 220);
  }

  function lineOf(pts, color, opacity = 1, closed = false) {
    const g = new THREE.BufferGeometry().setFromPoints(pts.map((p) => new THREE.Vector3(...p)));
    const m = new THREE.LineBasicMaterial({ color, transparent: opacity < 1, opacity });
    return closed ? new THREE.LineLoop(g, m) : new THREE.Line(g, m);
  }

  function makeLabel(text, cls, pos, follow) {
    const e = document.createElement('div');
    e.className = 'lbl ' + (cls || ''); e.innerHTML = text;
    labelBox.append(e);
    return { el: e, pos, follow };
  }
  // conjuntos de etiquetas independientes (markers = CG/MAC; los modos añaden los suyos): list = [{html, cls, pos, follow?: Object3D}]
  function setLabelSet(key, list, opts = {}) {
    for (const L of labelSets[key] || []) L.el.remove();
    labelSets[key] = (list || []).map((L) => Object.assign(makeLabel(L.html, L.cls, L.pos, L.follow), { ancho: L.ancho }));
    labelSets[key].declutter = !!opts.declutter;
    for (const L of labelSets[key]) L.el.hidden = !!labelHidden[key];
    req();
  }
  function labelSetVisible(key, on) {
    labelHidden[key] = !on;
    for (const L of labelSets[key] || []) L.el.hidden = !on;
    req();
  }
  const setLabels = (list) => setLabelSet('markers', list);

  function boxOfVisible() {
    const box = new THREE.Box3(), tmp = new THREE.Box3();
    const add = (o) => {
      if (!o.visible) return;
      if (o.isMesh && o.geometry && o.userData.part !== 'stencil' && o.userData.part !== 'disc') {
        if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
        o.updateWorldMatrix(true, false);
        box.union(tmp.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld));
      }
      for (const ch of o.children) add(ch);
    };
    for (const g of [G.preview, G.real, G.print, G.alt]) if (g.visible && g.children.length) for (const ch of g.children) add(ch);
    if (box.isEmpty()) box.set(new THREE.Vector3(0, -500, -50), new THREE.Vector3(800, 500, 100));
    return box;
  }
  const DIRS = { iso: [-0.95, -1.0, 0.82], top: [0, -0.03, 1], side: [0, -1, 0.0001], front: [-1, 0, 0.12], back: [1, -0.35, 0.35], bed: [-0.1, -0.5, 1], piece: [-0.5, -0.9, 0.95], below: [-0.55, -0.7, -0.75], pilot: [1, -0.22, 0.5] };
  /* encuadre justo de una caja (o de box.pts, los puntos de verdad) en el hueco libre (sin lo que tapan los paneles); pad = píxeles que además se dejan [arriba, derecha, abajo, izquierda] */
  function fitTight(box, dir, pad) {
    const w = el.clientWidth, h = el.clientHeight, W = w - insetR, H = h - insetB, k = insetB > 0 ? Math.min(W / w, H / h) : W / w, px = Math.tan(camera.fov * Math.PI / 360) / (h * k / 2);     // px = tangente de un píxel
    const c = box.getCenter(new THREE.Vector3()), right = new THREE.Vector3().crossVectors(camera.up, dir).normalize(), up = new THREE.Vector3().crossVectors(dir, right), p = new THREE.Vector3();
    const pts = box.pts || Array.from({ length: 8 }, (_, j) => new THREE.Vector3(j & 1 ? box.max.x : box.min.x, j & 2 ? box.max.y : box.min.y, j & 4 ? box.max.z : box.min.z));
    const [a, r, b, l] = pad, tx = px * Math.max(40, W - r - l) / 2, ty = px * Math.max(40, H - a - b) / 2; let lo = [Infinity, Infinity], hi = [-Infinity, -Infinity], dist = 15;
    for (let n = 0; n < 6; n++) {                                    // centrar lo que se ve (con perspectiva no es el centro de la caja) y ajustar la distancia
      dist = 15; lo = [Infinity, Infinity]; hi = [-Infinity, -Infinity]; const q = [];
      for (const o of pts) { p.copy(o).sub(c); const x = p.dot(right), y = p.dot(up), z = p.dot(dir); q.push([x, y, z]); dist = Math.max(dist, z + Math.abs(x) / tx, z + Math.abs(y) / ty); }
      for (const [x, y, z] of q) { const u = x / (dist - z), v = y / (dist - z); lo = [Math.min(lo[0], u), Math.min(lo[1], v)]; hi = [Math.max(hi[0], u), Math.max(hi[1], v)]; }
      c.addScaledVector(right, (lo[0] + hi[0]) / 2 * dist).addScaledVector(up, (lo[1] + hi[1]) / 2 * dist);
    }
    c.addScaledVector(right, (r - l) / 2 * px * dist).addScaledVector(up, (a - b) / 2 * px * dist);
    return { c, dist };
  }
  // box (opcional) = caja a encuadrar; si no, lo que se ve. pad: encuadre justo (fitTight)
  function setView(name = 'iso', instant = false, box = null, pad = null) {
    box = box || boxOfVisible();
    const c = box.getCenter(new THREE.Vector3()), r = Math.max(15, box.getSize(new THREE.Vector3()).length() / 2);
    const dir = new THREE.Vector3(...(DIRS[name] || DIRS.iso)).normalize();
    if (name === 'fit') dir.copy(camera.position).sub(orbit.target).normalize();
    const fov = camera.fov * Math.PI / 180, aspect = Math.max(0.3, camera.aspect);
    const dist = r / Math.sin(Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * aspect)) / 2)  * (name === "iso" ? 0.76 : 0.92);
    const T = pad && fitTight(box, dir, pad); if (T) c.copy(T.c);
    const p1 = c.clone().addScaledVector(dir, T ? T.dist : dist);
    if (instant) { camera.position.copy(p1); orbit.target.copy(c); orbit.update(); req(); return; }
    anim = { t: performance.now(), dur: 450, p0: camera.position.clone(), p1, q0: orbit.target.clone(), q1: c };
  }

  // resaltado: hi = pasar el ratón por la lista o la pieza (suave); sel = pieza elegida (fuerte, con aristas de color)
  function pieceGroups(which) {
    const gs = which === 'real' ? [G.real] : which === 'preview' ? [G.preview] : [G.preview, G.real];
    return gs.flatMap((g) => g.children.filter((o) => o.userData && o.userData.skin));
  }
  function restyleSel() {
    for (const grp of pieceGroups()) {
      const s = grp.userData.skin, id = grp.userData.id;
      // elegida: tono azul bien visible (+ contorno si la malla lo permite); bajo el ratón: un poco más clara
      if (s.material && s.material.emissive && !grp.userData.extra) {
        s.material.color.setHex(grp.userData.color);
        if (id === sel && sel) s.material.color.lerp(SEL_TINT, 0.62);
        s.material.emissive.setHex(id === sel && sel ? 0x12406f : id === hi || id === hov ? 0x2a3440 : 0x000000);
      } else if (s.material && s.material.emissive) s.material.emissive.setHex(id === sel && sel ? 0x1d4f8a : 0x000000);
      if (id === sel && sel) addOutline(s); else removeOutline(s);
      if (grp.userData.edges) grp.userData.edges.material = id === sel ? edgeMats.sel : (grp.userData.edgeMat || edgeMats.normal);
    }
    emit('select', sel);
    req();
  }
  function highlight(id) { hi = id || null; restyleSel(); }
  function setHover(id) { if ((id || null) === hov) return; hov = id || null; restyleSel(); }
  function select(id) { sel = id || null; restyleSel(); }

  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  // lo que se puede tocar con el ratón: pieles y ayudas visibles de la vista activa (los modos Cama/Capas ponen las suyas)
  function pickTargets() {
    if (altOn && !printMode) return [];                          // avión de foamboard: sus placas no son piezas (foam3d.js tiene su globo)
    if (printMode) {
      const out = [];
      G.print.traverseVisible((o) => { if (o.isMesh && o.userData.id && o.userData.part !== 'stencil') out.push(o); });
      return out;
    }
    const out = [];
    for (const grp of (realOn ? G.real : G.preview).children) {
      if (!grp.visible || !grp.userData.skin) continue;
      const s = grp.userData.skin;
      if (s.visible && s.material.visible !== false && !grp.userData.noPick) out.push(s);
      for (const f of grp.userData.feats || []) if (f.visible) out.push(f);
    }
    return out;
  }
  function pick(ev) {
    const r = renderer.domElement.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hits = ray.intersectObjects(pickTargets(), false);
    const hit = hits.find((h) => {                                   // con el plano de corte activo, lo cortado no cuenta
      const cp = h.object.material && h.object.material.clippingPlanes;
      return !cp || !cp.length || cp.every((pl) => pl.distanceToPoint(h.point) >= 0);
    });
    if (!hit) return null;
    const ud = hit.object.userData, grp = ud.pg;
    const p = hit.point.clone();
    if (grp && !printMode) p.sub(grp.position);
    const g = grp ? grp.userData : ud, extra = !!(grp && grp.userData.extra);
    // (kind = superficie a la que pertenece: lo usa el modo «Cortar aquí»; las varillas no se cortan → null)
    return { kind: extra ? null : g.kind, group: g.group, id: ud.id, point: [p.x, p.y, p.z], part: ud.part, feat: ud.part === 'feat' ? ud.kind : null, extra };
  }

  // plano de corte que sigue al ratón: planes = [{center, axis, size:[u,v]}], rings = [[pts]]
  const planeMat = new THREE.MeshBasicMaterial({ color: 0x4f9cf0, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false });
  function showCutPlane(spec) {
    clear(G.hover);
    if (!spec) { req(); return; }
    for (const P of spec.planes || []) {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), planeMat.clone());
      if (P.axis === 1) { m.rotation.x = Math.PI / 2; m.scale.set(P.size[0], P.size[1], 1); }
      else if (P.axis === 0) { m.rotation.y = Math.PI / 2; m.scale.set(P.size[1], P.size[0], 1); }
      else m.scale.set(P.size[0], P.size[1], 1);
      m.position.set(...P.center);
      if (P.bad) m.material.color.setHex(RED);
      G.hover.add(m);
    }
    for (const r of spec.rings || []) G.hover.add(lineOf(r, spec.bad ? RED : 0xffffff, 1, false));
    req();
  }

  function setCutRings(rings, strong) {
    clear(G.cuts);
    for (const r of rings) G.cuts.add(lineOf(r, 0xffffff, strong ? 0.95 : 0.45, false));
    req();
  }

  function setDeco(deco) {
    clear(G.deco); groundFix = null;
    for (const d of deco) {
      if (d.kind === 'ground') { groundFix = +d.z; continue; }
      if (d.mesh) G.deco.add(new THREE.Mesh(geoFrom(d.mesh), matOf(0x3b4048)));
      for (const l of d.lines || []) G.deco.add(lineOf(l, 0x9aa4b2));
    }
    req();
  }

  // CG (línea vertical, bola y franja 25–33 %) y MAC (barra amarilla en las dos alas)
  function setMarkers(m) {
    clear(G.markers);
    if (!m) { setLabels([]); return; }
    const out = [];
    const line = lineOf([[m.cg, 0, m.zmin - 25], [m.cg, 0, m.zmax + 45]], 0x7bd88f, 0.9); line.userData.eq = true; G.markers.add(line);
    const ball = new THREE.Mesh(new THREE.SphereGeometry(5, 20, 12), new THREE.MeshStandardMaterial({ color: 0x7bd88f, roughness: 0.4 }));
    ball.position.set(m.cg, 0, m.zmax + 45); ball.userData.eq = true; G.markers.add(ball);
    const band = new THREE.Mesh(new THREE.BoxGeometry(Math.max(1, m.cgMax - m.cgMin), m.bandW, 1.2),
      new THREE.MeshBasicMaterial({ color: 0x7bd88f, transparent: true, opacity: 0.35, depthWrite: false }));
    band.position.set((m.cgMin + m.cgMax) / 2, 0, m.bandZ); band.userData.eq = true; G.markers.add(band);
    out.push({ html: `${m.lab?"CG":"CG objetivo"} ${Math.round(m.cg)} mm`, cls: 'cg', pos: [m.cg, 0, m.zmax + 45] });
    if (m.lab) {
      const {cp,bat,lift,tail,tailX}=m.lab;
      if(m.lab.trimmed && Math.abs(tail)>.001){
        const z=m.bandZ+12, len=30+Math.min(75,Math.abs(tail)*22);
        G.markers.add(new THREE.ArrowHelper(new THREE.Vector3(0,0,Math.sign(tail)),new THREE.Vector3(tailX,0,z),len,0xefa2ff,11,7));
        out.push({html:`Cola ${tail.toFixed(2)} N`,cls:'tail-load',pos:[tailX,0,z+len*Math.sign(tail)]});
      }
      const battery = new THREE.Mesh(new THREE.BoxGeometry(29,15,12),new THREE.MeshBasicMaterial({color:0x42bfff,depthTest:false,transparent:true,opacity:.88}));
      battery.position.set(bat.x,0,m.bandZ+10);
      battery.name='lab-battery';
      battery.renderOrder=6;
      if (bat.g>0) {
        G.markers.add(battery);
        out.push({html:`Bat. ${Math.round(bat.x)} mm`,cls:'battery',pos:[bat.x,0,m.bandZ+25]});
      } else disposeTree(battery);
      if(cp!==null && Math.abs(cp-m.macX)<3*m.mac) {
        const base=new THREE.Vector3(cp,-m.macY*.55,m.bandZ);
        const height=55+Math.min(95,Math.abs(lift)*3);
        const arrow=new THREE.ArrowHelper(new THREE.Vector3(0,0,Math.sign(lift)),base,height,0xffb235,15,9);
        G.markers.add(arrow);
        out.push({html:`CP ${Math.round(cp)} mm · ${lift.toFixed(1)} N`,cls:'pressure',pos:[cp,base.y,m.bandZ+height*Math.sign(lift)]});
      }
    }
    for (const sgn of [1, -1]) {
      const bar = new THREE.Mesh(new THREE.CylinderGeometry(1.7, 1.7, Math.max(1, m.mac), 10), new THREE.MeshStandardMaterial({ color: 0xf2c94c, roughness: 0.4 }));
      bar.rotation.z = Math.PI / 2; bar.position.set(m.macX + m.mac / 2, sgn * m.macY, m.macZ); G.markers.add(bar);
    }
    out.push({ html: `MAC ${Math.round(m.mac)} mm`, cls: 'mac', pos: [m.macX + m.mac, -m.macY, m.macZ + 4] });   // en el ala izquierda (la cercana en la vista iso)
    setLabels(out);
  }
  // qué grupos se ven: printMode = modos Capas/Cama (sólo G.print, con su propia cama)
  let muted = {};                // lo que un modo de vista esconde: {markers, cuts}
  function setMuted(m) { muted = m || {}; updateAux(); }
  function updateAux() {
    G.preview.visible = !printMode && !realOn && !altOn; G.real.visible = !printMode && realOn && !altOn; G.deco.visible = !printMode && !realOn && !altOn;
    G.alt.visible = !printMode && altOn;
    G.markers.visible = !printMode && markersOn && !muted.markers; labelSetVisible('markers', G.markers.visible);
    G.cuts.visible = !printMode && cutsOn && exTarget === 0 && !muted.cuts && !altOn;
    G.hover.visible = !printMode;
    G.print.visible = printMode;
    grid.visible = !printMode; shadowPlane.visible = !printMode; floorGlow.visible = !printMode;
    // marcas que otros módulos añaden a la escena (p. ej. punto neutro del ala volante): fuera en Cama/Capas
    for (const o of scene.children) {
      if (!o.isGroup || Object.values(G).includes(o)) continue;
      if (printMode) { if (o.userData.vmWas == null) o.userData.vmWas = o.visible; o.visible = false; }
      else if (o.userData.vmWas != null) { o.visible = o.userData.vmWas; delete o.userData.vmWas; }
    }
    req();
  }
  function setMarkersVisible(on) { markersOn = !!on; updateAux(); }
  let groundZ = 0;
  function setGround(z) { groundZ = groundFix != null ? groundFix : z; placeGround(); req(); }
  // con las piezas separadas el suelo baja lo necesario para que ninguna quede enterrada
  function placeGround() {
    let z = groundZ;
    if (exK > 0) for (const m of (realOn ? G.real : G.preview).children) { const s = m.userData.skin; if (s && s.geometry.boundingBox && m.visible) z = Math.min(z, s.geometry.boundingBox.min.z + s.position.z + m.position.z - 6); }
    grid.position.z = z; shadowPlane.position.z = z + 0.3; floorGlow.position.z = z + 0.1;
  }
  function showReal(on) { realOn = !!on; updateAux(); placeGround(); fitShadow(); emit('show', realOn); }
  // separación 0..1 (animada); setExplode(on) = la última cantidad usada o nada
  function setExplodeAmount(k, notify = false) {
    k = Math.min(1, Math.max(0, +k || 0));
    const was = exTarget > 0;
    exTarget = Math.round(k * 1000) / 1000;
    if (exTarget > 0) exLast = exTarget;
    updateAux(); emit('explode', exTarget);
    if (notify && was !== exTarget > 0 && api.onExplode) api.onExplode(exTarget > 0);
  }
  function setExplode(on) { setExplodeAmount(on ? exLast : 0); }
  function setCutsVisible(on) { cutsOn = !!on; updateAux(); }
  function setPrintMode(on) { printMode = !!on; updateAux(); }
  function setAlt(on) { altOn = !!on; updateAux(); fitShadow(); emit('alt', altOn); }

  const api = {
    renderer, camera, orbit, scene, el, req, cancelFlight: () => { anim = null; }, setView, pick, showCutPlane, setCutRings, setDeco, setMarkers, setMarkersVisible, setGround, showReal,
    setExplode, setCutsVisible, highlight, setPropSpin, get propSpin() { return spin.on; }, get hasProps() { return spin.set.size > 0; },
    setPreview: (pieces, mode, ctx) => addPieces(G.preview, pieces, mode, ctx, 'preview'),
    setReal: (pieces, ctx) => addPieces(G.real, pieces.map((p) => ({ ...p, fits: p.fits_bed })), 'pieces', ctx, 'real'),
    recolor(mode, list, which = 'preview') {
      const g = which === 'real' ? G.real : G.preview;
      g.children.forEach((grp) => {
        const p = list[grp.userData.idx], s = grp.userData.skin;
        if (p && s && !grp.userData.extra && s.material) { grp.userData.color = colorOf(p, grp.userData.idx, mode); s.material.color.setHex(grp.userData.color); }
      });
      restyleSel(); emit('recolor', which);
    },
    get exploded() { return exTarget > 0; },
    get explodeAmount() { return exTarget; },
    get isReal() { return realOn; },
    get printMode() { return printMode; },
    get selected() { return sel; },
    boxOfVisible,
    // nuevo (vista detallada)
    G, grid, shadowPlane, sun, on(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    setExplodeAmount, setPrintMode, setMuted, setInsets, setHover, select, pieceGroups, setFeatures, setExtras, setLabelSet, labelSetVisible, clear, disposeTree,
    setAlt, get altOn() { return altOn; },
    fitShadow, lineOf, scheduleEdges, activeGroups: () => pieceGroups(realOn ? 'real' : 'preview'), onExplode: null, addOutline, removeOutline, outlineMat,
  };
  return api;
}
