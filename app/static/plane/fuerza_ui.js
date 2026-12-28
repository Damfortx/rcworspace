// Taller de aviones RC — pantalla «Fuerza del ala»: el avión con el ala pintada según lo cerca que está cada zona de su límite, flechas con la fuerza
// que hace, una frase y tres números. Tiene su propia escena: no toca nada de la página de debajo. El cálculo va en un worker (fuerza_worker.js);
// mover la velocidad sólo combina lo ya resuelto (fuerza_calc.js: flight) y es instantáneo. Textos: fuerza_txt.js (los dos idiomas; no van en el diccionario común, que baja todo el mundo).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import * as C from './fuerza_calc.js?v=1';
import { model, skin } from './fuerza_geo.js?v=1';
import { primero, vivo, dibuja, COMODA, RAPIDA, A0, puesto, curva, curvaYa, adelanta, angulo, finAng } from './fuerza_vivo.js?v=3';
import { aire } from './fuerza_aire.js?v=3';
import { cosineXs } from './airfoil.js?v=2';
import { surfNames, isFW, buildPreview } from './geom.js?v=3';
import { T, en } from './fuerza_txt.js?v=4';
import { conPeso, pesoVuelo } from './equilibrio.js?v=1';
import { assistOf } from './sizing.js?v=3';
import { twinY } from './twin.js?v=1';
import { tip } from './tips.js?v=1';
import * as M from './fuerza_motor.js?v=1';
import { grafAla, equipoUI, corto, banda } from './fuerza_mas.js?v=1';

const D = document, { flight } = C, RAD = 180 / Math.PI;
const NF = {}, nf = (v, k = 0) => { const l = en() ? 'en-US' : 'es-ES'; return (NF[l + k] ||= new Intl.NumberFormat(l, { maximumFractionDigits: k, minimumFractionDigits: k })).format(v); };
const kmh = (v) => `${nf(v * 3.6)} km/h${en() ? ` (${nf(v * 2.23694)}\u00a0mph)` : ''}`;
// iconos de un trazo, con los mismos nombres y dibujos que el juego del rediseño (iconos.js): cuando esté puesto, basta con importar ic de allí
const ICONOS = { cerrar: 'M5.5 5.5l13 13 M18.5 5.5l-13 13', listo: 'M4.5 12.5 10 18 19.5 7', aviso: 'M12 3.5 22 20.5H2z M12 10v4.5 M12 17.3v.2', info: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0z M12 11v5.5 M12 7.6v.2', abajo: 'M6 9.5l6 6 6-6', reproducir: 'M7.5 4.5v15L20 12z', pausa: 'M7.5 5v14 M16.5 5v14', sube: 'M5 19 19 5 M9.5 5H19v9.5', aire: 'M3 9h10.5a2.6 2.6 0 1 0-2.6-2.6 M3 13h15a2.6 2.6 0 1 1-2.6 2.6 M3 17h8' };
const ic = (n, k = '') => `<svg class="ic ${k}" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONOS[n]}"/></svg>`;
const pc = (s) => `${s}${en() ? '' : '\u00a0'}%`;
const cap = (s) => s[0].toUpperCase() + s.slice(1);
// de «le sobra» a «al límite»: un solo camino de claro a oscuro, se distingue también sin ver los colores
export const RAMP = [[0, 0xfff1bf], [0.35, 0xfdd070], [0.6, 0xf79a3e], [0.8, 0xe4572e], [1, 0xb3121d]];
const ramp = (() => { const C = RAMP.map(([u, c]) => [u, new THREE.Color(c)]), o = new THREE.Color(); return (u) => { u = Math.min(1, Math.max(0, u)); let k = 1; while (k < C.length - 1 && u > C[k][0]) k++; return o.copy(C[k - 1][1]).lerp(C[k][1], (u - C[k - 1][0]) / (C[k][0] - C[k - 1][0])); }; })();
const cssRamp = `linear-gradient(90deg,${RAMP.map(([u, c]) => `#${c.toString(16).padStart(6, '0')} ${u * 100}%`).join(',')})`;

let W = null, seq = 0, S = null, deja = null;
/* el worker, o la página misma si el navegador no puede con él (son unas centésimas de segundo) */
function compute(m) {
  const here = () => import('./fuerza_calc.js?v=1').then((c) => c.analyse(m));
  if (W === false) return here();
  return new Promise((ok, no) => {
    const id = ++seq, dead = () => { if (W) W.terminate(); W = false; here().then(ok, no); };
    try { W = W || new Worker(new URL('./fuerza_worker.js?v=1', import.meta.url), { type: 'module' }); } catch { return dead(); }
    const t = setTimeout(dead, 8000); deja = () => { clearTimeout(t); ok(null); };
    W.addEventListener('message', function f(e) { if (e.data.id !== id) return; W.removeEventListener('message', f); clearTimeout(t); deja = null; if (e.data.error) no(new Error(e.data.error)); else { compute.via = 'worker'; ok(e.data.r); } });
    W.onerror = () => { clearTimeout(t); deja = null; dead(); };
    W.postMessage({ id, model: m });
  });
}

// el perfil de cada ala, leído de la página por su función pública (P.sectionPoint), en el mismo formato que airfoil.js
function foils(P, d) {
  const memo = new Map(), xs = cosineXs();
  return (id) => {
    if (memo.has(id)) return memo.get(id);
    let where = null; for (const k of ['wing', 'wing2', 'wing3', 'htail']) if (d[k] && !where) { if (d[k].airfoil === id) where = [k, 0]; else if (d[k].tip_airfoil === id) where = [k, 1]; }
    const [k, t] = where || ['wing', 0], pt = (x, s) => P.sectionPoint(k, t, x, s), A = pt(0, 'up'), B = pt(1, 'up'), c = Math.hypot(B[0] - A[0], B[1] - A[1], B[2] - A[2]);
    const up = [], lo = [];
    for (const x of xs) {
      const u = pt(x, 'up'), l = pt(x, 'lo'), th = Math.hypot(u[0] - l[0], u[1] - l[1], u[2] - l[2]), n = th > 1e-6 ? u.map((v, i) => (v - l[i]) / th) : [0, 0, 0];
      const m = u.reduce((s, v, i) => s + ((v + l[i]) / 2 - A[i] - x * (B[i] - A[i])) * n[i], 0) / c; up.push(m + th / 2 / c); lo.push(m - th / 2 / c);
    }
    const r = { xs, up, lo }; memo.set(id, r); return r;
  };
}

// ------------------------------------------------------------------ lo que se dice
function words(d, m, r) {
  if (m.delta) return { lvl: 'i', t: 'Ala delta o muy corta: no se sabe qué parte suelta primero.' };
  const L = r.zones.filter((z) => z.lift), first = L.reduce((a, z) => (z.top > a.top ? z : a), L[0]), i = m.layout, name = (k) => cap(surfNames(d, k)[2]), [a, b, c] = first.z, mx = first.top;
  if (i === 'canard') return first.id !== 'wing' ? { lvl: 'g', t: 'Avisa antes de caer: el canard suelta primero y baja el morro.' } : { lvl: 'y', t: 'El morro puede subir de golpe: el ala suelta antes que el canard.', h: 'Ayuda un canard más pequeño o el CG más adelante.' };
  if (i === 'tandem') return first.id === 'wing' ? { lvl: 'g', t: 'Avisa antes de caer: el ala delantera suelta primero y baja el morro.' } : { lvl: 'y', t: 'El morro puede subir de golpe: el ala trasera suelta primero.', h: 'Ayuda llevar el CG más adelante.' };
  const pre = L.length > 1 ? { lvl: 'g', t: T(`${name(first.id)}: suelta primero.`) } : null, join = (q) => (pre ? { ...q, t: `${pre.t} ${T(q.t)}`, done: true } : q);
  if (c >= 0.985 * mx && Math.max(a, b) >= 0.985 * mx) return join({ lvl: 'y', t: 'Avisa poco antes de caer: suelta toda el ala a la vez.', h: 'Ayuda dar torsión a la punta, hacia abajo.' });
  if (c >= 0.985 * mx) return join({ lvl: 'y', t: 'Puede caer de lado sin avisar: la punta suelta primero.', h: 'Ayuda dar torsión a la punta, hacia abajo, o hacerla más ancha.' });
  if (c >= 0.95 * mx) return join({ lvl: 'i', t: 'Avisa poco antes de caer: la punta suelta justo después del centro.' });
  return join({ lvl: 'g', t: 'Suele avisar antes de caer: la punta suelta la última.' });
}
// los límites, dichos con claridad
const LIM = [
  'Es una estimación rápida, no una simulación completa del aire (CFD) ni un túnel de viento. Es una beta: faltan pruebas en vuelo.',
  'Las flechas son la fuerza de cada trozo del ala. En vuelo recto, todas juntas suman el peso del avión.',
  'No cuenta el cuerpo, la hélice ni las derivas al repartir la fuerza.',
  'En «Vuelo recto», la cuenta deja de valer cuando el ala ya ha perdido fuerza: dice dónde empieza, no cómo cae.',
  'En «Ángulo de ataque», cada trozo del ala sigue la curva de su perfil también después de soltar. Cuánta fuerza pierde y cuánto frena entonces es una estimación, no una medida.',
  'El ángulo del máximo puede salir unos grados antes o después que en un túnel de viento.',
  'Usa el perfil elegido, bien hecho. Un ala doblada de foamboard o con bultos aguanta menos.',
  'El límite de cada zona sale del grosor y la curva del perfil: puede fallar un 10 % o más.',
  'El aire que ves es un dibujo aproximado: sale de la fuerza que ya calculamos para cada trozo, no de simular el aire. Va a cámara lenta y el remolino de las puntas está exagerado.',
  'El ángulo del avión es el que sale de la cuenta. Al pasar el límite, la caída, las flechas y el aire enseñan en pequeño lo que tendería a hacer; no cómo caerá el tuyo.',
  'El empuje parado sale de medidas de motores reales o de un modelo ajustado a ellas; la pantalla dice cuál. En vuelo se calcula con una fórmula sencilla: menos empuje cuanto más rápido.',
  'La hélice sopla sobre el ala y eso la ayuda a sostener: aquí no se cuenta. Tampoco el freno del tren, así que lo más rápido saldrá algo menor en la realidad.',
  'El planeo cuenta el roce de alas, cola y un cuerpo liso; no el tren, la hélice parada, los servos ni las rendijas.',
];
const ZN = ['Centro', 'Media ala', 'Punta'], lab = (t, a) => `<button type="button" class="u-lab"${tip(a)}>${t}</button>`;

// ------------------------------------------------------------------ escena
const mqCalma = matchMedia('(prefers-reduced-motion: reduce)'), calm = () => mqCalma.matches, esLite = () => (matchMedia('(pointer:coarse)').matches && Math.min(screen.width, screen.height) < 820) || (navigator.hardwareConcurrency || 8) <= 4;
const acerca = (x, a, dt) => a + (x - a) * (1 - Math.exp(-dt / 0.28));
function scene(box, P, d, m, getAf, B, op) {
  const R = new THREE.WebGLRenderer({ antialias: true }), sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(36, 1, 5, 60000), root = new THREE.Group();
  const lite = esLite(), dpr = () => Math.min(lite || nivel ? 1.5 : 2, devicePixelRatio || 1); let nivel = 0;
  R.setPixelRatio(dpr()); sc.background = new THREE.Color(0x111c2b); cam.up.set(0, 0, 1); R.domElement.setAttribute('role', 'img'); R.domElement.setAttribute('aria-label', T('Tu avión con el ala pintada: claro, le sobra fuerza; rojo oscuro, al límite')); box.prepend(R.domElement);
  sc.add(new THREE.HemisphereLight(0xffffff, 0x8090a4, 2.6)); const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.position.set(-400, -600, 900); sc.add(sun, root);
  // el avión gira alrededor de su centro de gravedad: craft (postura) → body (sus medidas de siempre)
  const craft = new THREE.Group(), body = new THREE.Group(), cgx = m.xcg * 1000, cgz = m.surfs[0].strips[0].a[0][2] * 1000; craft.position.set(cgx, 0, cgz); body.position.set(-cgx, 0, -cgz); craft.rotation.order = 'YXZ'; root.add(craft); craft.add(body);
  const V3 = new THREE.Vector3(), orb = new OrbitControls(cam, R.domElement); orb.enableDamping = false; orb.enablePan = false;
  // fuselaje, derivas y tren: en gris, copiados de lo que ya se ve en la página
  const deTubo = new Set(['tube', 'wire', 'axle']);                  // larguerillos de cola y alambres del tren: comprados, pero sin ellos la cola y las ruedas quedan en el aire
  const grey = new THREE.MeshLambertMaterial({ color: 0x55657a, side: THREE.DoubleSide }), wings = new Set(m.surfs.map((s) => s.id)), G = P._view && P._view.G;
  for (const o of G ? [...G.preview.children, ...G.deco.children] : []) {
    const u = o.userData || {}; if (wings.has(u.kind) || (u.extra && !deTubo.has(u.kind))) continue;
    const s = u.skin || (o.isMesh ? o : null); if (!s || !s.geometry) continue;
    const g = new THREE.Mesh(s.geometry.clone(), grey); if (s !== o) g.position.copy(s.position); body.add(g);
  }
  // el ala: un color por estación y, donde ya soltó, rayas (se distingue sin ver los colores)
  const alaMat = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, toneMapped: false }), ancho = { value: 20 }, porAng = { value: 0 };
  alaMat.onBeforeCompile = (s) => {
    s.uniforms.ancho = ancho; s.uniforms.porAng = porAng;
    s.vertexShader = `attribute float carga, cuerda; varying float vCarga, vCuerda; varying vec2 vSitio;\n${s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vCarga = carga; vCuerda = cuerda; vSitio = position.xy;')}`;
    s.fragmentShader = `uniform float ancho, porAng; varying float vCarga, vCuerda; varying vec2 vSitio;\n${s.fragmentShader.replace('#include <color_fragment>', '#include <color_fragment>\n if (porAng > .5 ? vCarga > 1.03 && vCuerda > 2. - vCarga : vCarga > 1.) { float r = fract((vSitio.x + abs(vSitio.y)) / ancho); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1., .93, .88), step(.72, r)); }')}`;
  };
  // alas y cola: malla propia; la izquierda es el espejo
  const skins = m.surfs.map((s, si) => {
    const Q = skin(d, s.id, getAf), n = Q[0].up.length, v = [], I = [], T = [], X = [];
    for (const sg of [1, -1]) for (const side of ['up', 'lo']) {
      const b = v.length / 3; for (const q of Q) q[side].forEach((p, j) => { v.push(p[0], sg * p[1], p[2]); T.push(q.t); X.push((1 - Math.cos(Math.PI * j / (n - 1))) / 2); });
      for (let i = 0; i < Q.length - 1; i++) for (let j = 0; j < n - 1; j++) { const a = b + i * n + j; I.push(a, a + 1, a + n, a + 1, a + n + 1, a + n); }
    }
    for (const sg of [1, -1]) { const b = v.length / 3, e = Q[Q.length - 1]; for (let j = 0; j < n; j++) for (const p of [e.up[j], e.lo[j]]) { v.push(p[0], sg * p[1], p[2]); T.push(1); X.push((1 - Math.cos(Math.PI * j / (n - 1))) / 2); } for (let j = 0; j < n - 1; j++) { const a = b + 2 * j; I.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(v.length), 3)); g.setAttribute('carga', new THREE.Float32BufferAttribute(new Float32Array(v.length / 3), 1)); g.setAttribute('cuerda', new THREE.Float32BufferAttribute(X, 1)); g.setIndex(I); g.computeVertexNormals();
    body.add(new THREE.Mesh(g, alaMat));
    // dónde nace cada flecha: encima del ala, a 1/4 de la cuerda
    const at = s.strips.map((q) => { let k = 0; for (let i = 1; i < Q.length; i++) if (Math.abs(Q[i].t - q.t) < Math.abs(Q[k].t - q.t)) k = i; return Q[k].up[Math.round((n - 1) / 3)]; }), mid = Q[0].up[Math.round((n - 1) / 3)];
    return { si, Q, g, T, at, mid, ts: s.strips.map((q) => q.t) };
  });
  const piezas = body.children.slice();
  const span = Math.max(...skins.map((k) => Math.max(...k.at.map((p) => p[1])))) * 2; ancho.value = span * 0.022;
  const mat = { line: new THREE.LineBasicMaterial({ color: 0x9fd2ff, transparent: true, opacity: 0.95 }), veil: new THREE.MeshBasicMaterial({ color: 0x6fb7ff, transparent: true, opacity: 0.2, side: THREE.DoubleSide, depthWrite: false }), tip: new THREE.MeshBasicMaterial({ color: 0x9fd2ff }), aviso: new THREE.MeshBasicMaterial({ color: 0xffb03a }) }, cone = new THREE.ConeGeometry(1, 1, 10); cone.rotateX(Math.PI / 2); cone.translate(0, 0, -0.5);
  // las flechas: se crean una vez y luego sólo se mueven
  const flechas = skins.flatMap((k) => [1, -1].map((sg) => {                                             // (empieza en el centro del avión, para que las dos mitades se unan)
    const base = [k.mid, ...k.at].map((p) => new THREE.Vector3(p[0], sg * p[1], p[2] + 1)), n = base.length, buf = (c) => new THREE.BufferAttribute(new Float32Array(c * 3), 3).setUsage(THREE.DynamicDrawUsage), I = [], g = new THREE.Group();
    for (let j = 1; j < n; j++) { const a = 2 * (j - 1); I.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    const gv = new THREE.BufferGeometry().setAttribute('position', buf(2 * n)), gl = new THREE.BufferGeometry().setAttribute('position', buf(n)), palos = base.map((_, j) => j).filter((j) => j % 2), gs = new THREE.BufferGeometry().setAttribute('position', buf(2 * palos.length)); gv.setIndex(I);
    const veil = new THREE.Mesh(gv, mat.veil), puntas = new THREE.InstancedMesh(cone, mat.tip, palos.length); veil.renderOrder = 2; g.add(veil, new THREE.Line(gl, mat.line), new THREE.LineSegments(gs, mat.line), puntas); g.traverse((o) => { o.frustumCulled = false; }); body.add(g); return { k, sg, base, gv, gl, gs, palos, puntas, g };
  }));
  // hacia dónde tendería a irse: una flecha gorda en el morro, en la punta o en el centro
  const va = new THREE.Group(), palo = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 12).rotateX(Math.PI / 2).translate(0, 0, 0.5), mat.aviso), cabeza = new THREE.Mesh(cone, mat.aviso); va.add(palo, cabeza); va.visible = false; body.add(va);
  { const s = 0.13 * span; palo.scale.set(0.045 * s, 0.045 * s, 0.7 * s); cabeza.scale.set(0.14 * s, 0.14 * s, 0.4 * s); cabeza.position.z = s; }
  const caja = new THREE.Box3().setFromObject(body); caja.translate(body.position.clone().add(craft.position).negate());
  // cuánto levanta el morro: una línea a nivel, otra que sigue al avión y el hueco entre las dos (sin esa referencia no se nota que se inclina)
  const morro = (() => { const p = new THREE.Vector3(), L = [], y = -twinY(d); root.updateMatrixWorld(true); for (const o of piezas) { const a = o.geometry.attributes.position; for (let i = 0; i < a.count; i += 1) { p.fromBufferAttribute(a, i).applyMatrix4(o.matrixWorld).sub(craft.position); L.push([p.x, p.z]); } } let x0 = Infinity, x1 = -Infinity, z = 0, n = 0; for (const [x] of L) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); } for (const q of L) if (q[0] < x0 + 0.02 * (x1 - x0)) { z += q[1]; n++; } return new THREE.Vector3(x0, y, n ? z / n : 0); })();
  const NC = 10, largoC = 0.125 * span, cuna = new THREE.Group(), gc = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(3 * (NC + 2)), 3)), gn = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3)), gh = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(-largoC * 1.12, 0, 0)]); gc.setIndex(Array.from({ length: NC }, (_, i) => [0, i + 1, i + 2]).flat());
  mat.hueco = new THREE.MeshBasicMaterial({ color: 0xffd070, transparent: true, opacity: 0.3, side: THREE.DoubleSide, depthWrite: false }); mat.nariz = new THREE.LineBasicMaterial({ color: 0xffd070 }); mat.nivel = new THREE.LineDashedMaterial({ color: 0xdfe9f5, dashSize: 0.018 * span, gapSize: 0.012 * span });
  { const h = new THREE.Line(gh, mat.nivel); h.computeLineDistances(); cuna.add(new THREE.Mesh(gc, mat.hueco), new THREE.Line(gn, mat.nariz), h); cuna.traverse((o) => { o.frustumCulled = false; }); cuna.visible = false; root.add(cuna); }
  const puntaC = (p, k = 1.12) => [cuna.position.x - Math.cos(p / 57.2958) * largoC * k, cuna.position.y, cuna.position.z + Math.sin(p / 57.2958) * largoC * k];
  function inclina() { cuna.visible = !!v && !v.cae && Math.abs(pose.roll) < 1.5 && Math.abs(pose.pitch) >= 0.5; if (!cuna.visible) return; craft.updateMatrixWorld(true); cuna.position.copy(craft.localToWorld(V3.copy(morro))); const a = pose.pitch / 57.2958, pc = gc.attributes.position; for (let i = 0; i <= NC; i++) { const f = a * i / NC; pc.setXYZ(i + 1, -Math.cos(f) * largoC, 0, Math.sin(f) * largoC); } pc.needsUpdate = true; gn.attributes.position.setXYZ(1, -Math.cos(a) * largoC * 1.12, 0, Math.sin(a) * largoC * 1.12); gn.attributes.position.setXYZ(2, 0, 0, 0); gn.attributes.position.needsUpdate = true; }
  const wind = aire(m, B, skins, [cgx, cgz], span); body.add(wind.obj); if (lite) wind.lineas(true); wind.obj.visible = op.aire;

  const ABAJO = new THREE.Quaternion(1, 0, 0, 0), endereza = () => { va.quaternion.copy(craft.quaternion).invert(); if (haciaAbajo) va.quaternion.multiply(ABAJO); }; let haciaAbajo = true;       // (la flecha gorda señala abajo o arriba de verdad, gire como gire el avión)
  let unit = 0, v = null, vuelo = null, sucio = false, foco = null; const pose = { pitch: 0, roll: 0, sink: 0 }, meta = { pitch: 0, roll: 0, sink: 0 };
  const M4 = new THREE.Matrix4(), Q0 = new THREE.Quaternion(), S3 = new THREE.Vector3();
  function paint(f, w, salta) {
    const primera = !vuelo; vuelo = f; v = w; const by = skins.map(() => []); f.strips.forEach((q) => by[q.si].push(q));
    if (!unit) unit = 0.17 * span / Math.max(...f.strips.map((q) => Math.abs(q.N)));                     // (las flechas no cambian de escala al mover la velocidad)
    const ang = w.modo === 'ang', alto = ang && w.N1 ? Math.min(unit, 0.36 * span / w.N1) : unit; porAng.value = ang ? 1 : 0;            // (a mucha velocidad y mucho ángulo, las flechas se saldrían: se encogen todas a la vez)
    const cede = ang ? () => 1 : (q) => dibuja(m, w, q), top = m.delta ? Math.max(...f.strips.map((q) => q.u)) * 1.15 : 1;   // delta: sólo comparar zonas, no «límite»
    skins.forEach((k, i) => {
      const L = by[i], col = k.g.attributes.color, car = k.g.attributes.carga, t = k.ts, val = (x, key) => { if (x <= t[0]) return L[0][key]; for (let j = 1; j < t.length; j++) if (x <= t[j]) return L[j - 1][key] + (L[j][key] - L[j - 1][key]) * (x - t[j - 1]) / (t[j] - t[j - 1]); return L[L.length - 1][key]; }, raya = (w.cae || ang) && !m.delta && m.surfs[i].lift; let x0 = -1, u = 0, z = 0;
      for (let j = 0; j < k.T.length; j++) { if (k.T[j] !== x0) { x0 = k.T[j]; u = val(x0, 'u') / top; z = ang ? 1 + val(x0, 'sep') : u; } const c = ramp(u); col.setXYZ(j, c.r, c.g, c.b); car.setX(j, raya ? z : 0); } col.needsUpdate = car.needsUpdate = true;
    });
    for (const a of flechas) {
      const L = by[a.k.si]; if (!(a.g.visible = Math.max(...L.map((q) => Math.abs(q.N))) * alto >= 0.012 * span)) continue;                       // cola casi sin carga: sin flechas
      const H = [L[0], ...L].map((q) => q.N * alto * cede(q)), pv = a.gv.attributes.position, pl = a.gl.attributes.position, ps = a.gs.attributes.position;
      a.base.forEach((p, j) => { pv.setXYZ(2 * j, p.x, p.y, p.z); pv.setXYZ(2 * j + 1, p.x, p.y, p.z + H[j]); pl.setXYZ(j, p.x, p.y, p.z + H[j]); });
      a.palos.forEach((j, i) => { const p = a.base[j], h = Math.abs(H[j]) < 0.02 * span ? 0 : H[j], s = 0.02 * span; ps.setXYZ(2 * i, p.x, p.y, p.z); ps.setXYZ(2 * i + 1, p.x, p.y, p.z + h); a.puntas.setMatrixAt(i, M4.compose(new THREE.Vector3(p.x, p.y, p.z + h), Q0, h ? S3.set(s * 0.33, s * 0.33, s * Math.sign(h)) : S3.set(1e-6, 1e-6, 1e-6))); });
      pv.needsUpdate = pl.needsUpdate = ps.needsUpdate = a.puntas.instanceMatrix.needsUpdate = true;
    }
    // el trozo que más trabaja (el que se señala), y la flecha de lo que tendería a hacer
    { let b = null; const fijo = w.cae && !m.delta ? w.id : null; f.strips.forEach((q) => { if (!m.surfs[q.si].lift || q.t > 0.97 || q.t < 0.1 || (fijo && m.surfs[q.si].id !== fijo)) return; if (!b || q.u + (ang ? 3 * q.sep : 0) > b.u + (ang ? 3 * b.sep : 0) + 1e-3) b = q; }); foco = b && skins[b.si].at[m.surfs[b.si].strips.findIndex((s) => s.t === b.t)]; }
    va.visible = w.g > 0.35; if (primera || va.visible) { const s = 0.13 * span, A = skins[0].at, e = A[A.length - 1], arriba = w.como === 'detras'; haciaAbajo = !arriba;
      if (w.como === 'punta') va.position.set(e[0], -e[1] - 0.03 * span, e[2] - 0.04 * span); else if (w.como === 'nose') va.position.set(cgx, 0, caja.min.z + cgz - 0.02 * span); else va.position.set(caja.min.x + cgx - 0.02 * span, 0, cgz + (arriba ? 0.3 * s : -0.1 * s)); }
    Object.assign(meta, w.pose); if (calm() && w.cae) Object.assign(meta, { pitch: w.limite, roll: 0, sink: 0 });      // sin movimiento: se queda en su límite y lo dice la flecha
    if (primera || salta || calm()) Object.assign(pose, meta);
    sucio = true; tCambio = performance.now(); need();
  }
  // ---- etiquetas sobre el dibujo: el trozo que más trabaja y la leyenda, al lado del ala
  const tag = box.querySelector('.fz-tag'), key = box.querySelector('.fz-key'), hilo = box.querySelector('.fz-hilo'), tm = box.querySelector('.fz-morro'), pant = (p) => { V3.set(p[0], p[1], p[2]).applyMatrix4(body.matrixWorld).project(cam); return [(V3.x + 1) / 2 * ancho3, (1 - V3.y) / 2 * alto3]; };
  // el avión en vuelo y en la postura a la que tendería a irse: para encuadrar y para colocar la leyenda cuentan las dos
  const enPosturas = (f) => { const r0 = craft.rotation.clone(), z0 = craft.position.z, p = op.poses || [], v0 = va.visible; for (const q of p.length ? p : [pose]) { craft.rotation.set(q.roll / 57.2958, q.pitch / 57.2958, 0); craft.position.z = cgz - q.sink * span; endereza(); root.updateMatrixWorld(true); f(); } craft.rotation.copy(r0); craft.position.z = z0; endereza(); va.visible = v0; root.updateMatrixWorld(true); };
  let ancho3 = 1, alto3 = 1, tagL = -1, tagX = '', tw = 0, th = 0;                  // (medidas guardadas: preguntarlas en cada cuadro obliga al navegador a recolocar la página)
  let sitio = null, kh0 = 0;                                                   // dónde va la leyenda y a qué punto del ala apunta
  // hasta dónde baja el dibujo en cada franja de 8 px (se cuenta una vez, al colocar)
  let fondo = [], tmX = '', tmw = 0; const enMundo = (p) => { V3.set(...p).project(cam); return [(V3.x + 1) / 2 * ancho3, (1 - V3.y) / 2 * alto3]; };
  const hondo = (a, b) => { let y = 0; for (let i = Math.max(0, Math.floor(a / 8)); i <= b / 8; i++) y = Math.max(y, fondo[i] || 0); return y; };
  function etiquetas() {
    const w = ancho3, h = alto3, chico = w < 620 || h < 380; root.updateMatrixWorld(true);
    { const si = cuna.visible && !chico; let t = ''; if (si) { const s = T(meta.pitch > 0 ? 'morro {}° arriba' : 'morro {}° abajo', nf(Math.abs(meta.pitch), 1)), a = enMundo(puntaC(pose.pitch)), b = enMundo(puntaC(0)); if (tm.textContent !== s) { tm.textContent = s; tmw = 0; } if (!tmw) { tm.style.display = ''; tmw = tm.offsetWidth; } t = `translate(${Math.min(w - tmw - 8, Math.max(8, Math.min(a[0], b[0]) - tmw / 2)).toFixed(1)}px,${Math.min(h - 28, Math.max(a[1], b[1]) + 5).toFixed(1)}px)`; } if (t !== tmX) { tmX = t; tm.style.display = si ? '' : 'none'; if (si) tm.style.transform = t; } } if (tag.textContent.length !== tagL) { tagL = tag.textContent.length; tw = tag.offsetWidth; th = tag.offsetHeight; }
    if (foco) { const a = pant([foco[0], -foco[1], foco[2]]), b = pant([foco[0], foco[1], foco[2]]), izq = (cam.position.y < craft.position.y) !== !!(v && v.cae && v.como === 'punta'), p = izq ? a : b, bajo = chico ? hondo(p[0] - tw / 2 - 4, p[0] + tw / 2 + 4) + 6 : 0, y = Math.min(h - th - (chico ? kh0 + 12 : 8), Math.max(p[1] + 44, bajo)), k = sitio; let x = Math.min(w - tw - 8, Math.max(8, p[0] - tw / 2)); if (k && x < k.x + k.w + 8 && x + tw > k.x - 8 && y < k.y + k.h + 8 && y + th > k.y - 8) x = p[0] > k.x + k.w / 2 || k.x < tw + 16 ? Math.min(w - tw - 8, k.x + k.w + 8) : k.x - tw - 8;      // (nunca debajo de la leyenda, ni encima de la flecha gorda)
      if (va.visible) { const a = pant(va.position.toArray()), wp = va.getWorldPosition(V3), b = enMundo([wp.x, wp.y, wp.z + (haciaAbajo ? -1 : 1) * 0.13 * span]), x0 = Math.min(a[0], b[0]) - 14, x1 = Math.max(a[0], b[0]) + 14; if (x < x1 && x + tw > x0 && y < Math.max(a[1], b[1]) + 6 && y + th > Math.min(a[1], b[1]) - 6) x = p[0] >= (x0 + x1) / 2 && x1 + tw < w - 8 || x0 - tw < 8 ? Math.min(w - tw - 8, x1) : x0 - tw; }
      tag.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; const xh = `--x:${Math.min(tw - 12, Math.max(12, p[0] - x)).toFixed(0)}px;--h:${Math.max(0, y - p[1]).toFixed(0)}px`; if (xh !== tagX) { tagX = xh; for (const q of xh.split(';')) tag.style.setProperty(...q.split(':')); } }
    if (sitio && sitio.p) { const p = pant(sitio.p), x = Math.min(sitio.x + sitio.w, Math.max(sitio.x, p[0])), y = Math.min(sitio.y + sitio.h, Math.max(sitio.y, p[1])), l = Math.hypot(p[0] - x, p[1] - y); hilo.style.cssText = `display:${l > 14 ? 'block' : 'none'};width:${l.toFixed(1)}px;transform:translate(${x.toFixed(1)}px,${y.toFixed(1)}px) rotate(${Math.atan2(p[1] - y, p[0] - x).toFixed(4)}rad)`; } else hilo.style.display = 'none';
  }
  // la leyenda busca el hueco libre más cerca del ala (en un teléfono, justo debajo)
  function coloca() {
    const w = box.clientWidth, h = box.clientHeight, kw = key.offsetWidth, kh = key.offsetHeight; key.style.left = key.style.top = ''; sitio = null; kh0 = kh; const chico = w < 620 || h < 380;
    root.updateMatrixWorld(true); const pts = [], ala = [], tapa = (r) => { let k = 0; for (const p of pts) k += p[0] > r[0] - 10 && p[0] < r[2] + 10 && p[1] > r[1] - 10 && p[1] < r[3] + 10; return k; };
    enPosturas(() => body.traverse((o) => { const a = o !== wind.obj && !o.isInstancedMesh && o.geometry && o.geometry.attributes.position; if (a) for (let i = 0, st = Math.max(1, Math.floor(a.count / 260)); i < a.count; i += st) { V3.fromBufferAttribute(a, i).applyMatrix4(o.matrixWorld).project(cam); pts.push([(V3.x + 1) / 2 * w, (1 - V3.y) / 2 * h]); } }));
    if (chico) { fondo = []; for (const [x, y] of pts) if (x >= 0) { const i = Math.floor(x / 8); if (!(fondo[i] >= y)) fondo[i] = y; } etiquetas(); return; } if (v && !v.cae) for (const e of [0, 5, 12]) pts.push(enMundo(puntaC(e)));
    for (const sg of [1, -1]) for (const q of skins[0].Q) if (q.t > 0.25 && q.t < 0.9) for (const j of [3, 9]) ala.push([q.up[j][0], sg * q.up[j][1], q.up[j][2]]);
    const A = ala.map((p) => [pant(p), p]), dicho = box.querySelector('.fz-live').getBoundingClientRect(), o = box.getBoundingClientRect(), t = tag.getBoundingClientRect(), otros = [[0, 0, Math.max(dicho.right - o.left, Math.min(560, w - 340)), Math.max(dicho.bottom - o.top, 106)], [w - 70, 0, w, 62], [t.left - o.left, t.top - o.top - 20, t.right - o.left, t.bottom - o.top]], tn = tm.getBoundingClientRect(); if (tn.width) otros.push([tn.left - o.left, tn.top - o.top - 30, tn.right - o.left, tn.bottom - o.top + 10]); let best = null;
    for (let y = 14; y <= h - kh - 14; y += 14) for (let x = 14; x <= w - kw - 14; x += 18) { const r = [x, y, x + kw, y + kh]; if (otros.some((q) => q[0] < r[2] + 8 && q[2] > r[0] - 8 && q[1] < r[3] + 8 && q[3] > r[1] - 8) ) continue; const k = 10 * tapa(r);
      for (const [s, p] of A) { const dd = Math.hypot(Math.max(r[0] - s[0], 0, s[0] - r[2]), Math.max(r[1] - s[1], 0, s[1] - r[3])); if (!best || dd + k < best.d) best = { d: dd + k, x, y, p }; } }
    if (best) { key.style.left = `${best.x}px`; key.style.top = `${best.y}px`; sitio = { ...best, w: kw, h: kh }; } etiquetas();
  }
  // ---- un solo bucle: anda mientras algo se mueva (el aire, la postura o la demostración) y la pantalla esté a la vista
  let tCambio = 0, gone = false, raf = 0, antes = 0, tAire = -1e9, cAire = 0, fps = 0; const cuadros = [];
  const pinta = () => { if (gone || R.getContext().isContextLost()) return; R.render(sc, cam); etiquetas(); };                  // (un teléfono justo de memoria puede quitar la imagen: al volver se repinta)
  const need = () => { if (!raf && !gone && !D.hidden) raf = requestAnimationFrame(bucle); };
  function bucle(now) {
    raf = 0; if (gone || D.hidden) { antes = 0; return; } const real = antes ? now - antes : 16; if (antes && real < 11) { need(); return; } antes = now; const dt = Math.min(0.05, real / 1000); let sigue = !!(op.cada && op.cada(dt));
    for (const k of ['pitch', 'roll', 'sink']) { pose[k] = acerca(meta[k], pose[k], dt); if (Math.abs(pose[k] - meta[k]) > (k === 'sink' ? 1e-4 : 0.02)) sigue = true; else pose[k] = meta[k]; }
    craft.rotation.set(pose.roll / 57.2958, pose.pitch / 57.2958, 0); craft.position.z = cgz - pose.sink * span; endereza(); inclina();
    if (wind.obj.visible && v) {
      if (sucio && now - tAire > Math.min(220, cAire * 7)) { const t = performance.now(); wind.set(vuelo, v.viento / 57.2958, v.cae, v.cae && m.delta ? v.r * v.r : 1); cAire = performance.now() - t; tAire = now; sucio = false; }
      if (!calm()) { wind.corre(dt, 0.4 * v.r); sigue = true; } else if (sucio) sigue = true;
      if (real < 400) { cuadros.push(real); if (cuadros.length > 70) cuadros.shift(); }
      if (cuadros.length > 55) { const m1 = cuadros.slice(12).reduce((a, x) => a + x, 0) / (cuadros.length - 12); fps = 1000 / m1; if (m1 > 34 && !calm() && (!nivel || now - tCambio > 3000)) baja(); }
    }
    pinta(); if (sigue) need(); else antes = 0;
  }
  // si el aparato no llega a 30 cuadros por segundo: primero menos líneas y menos puntos, y si ni así, sin aire (salvo que la persona lo haya pedido)
  function baja() { cuadros.length = 0; nivel++; if (nivel === 1) { wind.lineas(true); sucio = true; tAire = -1e9; R.setPixelRatio(Math.min(1, devicePixelRatio || 1)); mide(); } else if (nivel === 2 && op.sinAire) op.sinAire(); }
  const alVer = () => { antes = 0; cuadros.length = 0; need(); }; D.addEventListener('visibilitychange', alVer);
  R.domElement.addEventListener('webglcontextrestored', () => setTimeout(() => { sucio = true; need(); }, 50)); orb.addEventListener('change', () => { if (!raf) pinta(); });
  let moved = false; orb.addEventListener('start', () => { moved = true; }); orb.addEventListener('end', coloca);
  function mide() { const w = ancho3 = box.clientWidth, h = alto3 = box.clientHeight; tagL = -1; R.setSize(w, h); wind.tam(w, h, R.getPixelRatio()); }
  function fit() {
    const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; mide(); cam.aspect = w / h; cam.updateProjectionMatrix();
    if (!moved) {                                                // que quepa entero, entre la frase de arriba y la leyenda de abajo: se mide lo que ocupa en la pantalla y se acerca o aleja
      const b = new THREE.Box3().setFromObject(body), c = b.getCenter(new THREE.Vector3()), dir = new THREE.Vector3(-0.85, -0.72, 0.5).normalize(); let far = b.getSize(new THREE.Vector3()).length() * 1.6;
      const chico = w < 620 || h < 380, top = Math.max(chico ? 88 : 104, box.querySelector('.fz-live').offsetHeight + (chico && v && v.modo === 'ang' ? 20 : 16)), bot = chico ? key.offsetHeight + 14 : 30, y1 = 1 - 2 * top / h, y0 = -1 + 2 * bot / h, ym = (y0 + y1) / 2, yh = Math.max(0.5, y1 - y0) * 0.97;
      const pts = []; enPosturas(() => { const N = craft.localToWorld(morro.clone()); pts.push(N.clone().setX(N.x - largoC * 1.12), N.setX(N.x - largoC).setZ(N.z + 0.2 * largoC)); body.traverse((o) => { const a = o !== wind.obj && !o.isInstancedMesh && o.geometry && o.geometry.attributes.position; if (a) for (let i = 0, st = Math.max(1, Math.floor(a.count / 60)); i < a.count; i += st) pts.push(new THREE.Vector3().fromBufferAttribute(a, i).applyMatrix4(o.matrixWorld)); }); });
      for (let k = 0; k < 7; k++) { cam.position.copy(c).addScaledVector(dir, far); cam.lookAt(c); cam.updateMatrixWorld(); let xa = 9, xb = -9, ya = 9, yb = -9; for (const p of pts) { V3.copy(p).project(cam); xa = Math.min(xa, V3.x); xb = Math.max(xb, V3.x); ya = Math.min(ya, V3.y); yb = Math.max(yb, V3.y); }
        const hh = Math.tan(cam.fov * Math.PI / 360) * far, rt = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0), upv = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1); c.addScaledVector(rt, (xa + xb) / 2 * hh * cam.aspect).addScaledVector(upv, ((ya + yb) / 2 - ym) * hh);
        far *= Math.min(1.6, Math.max(0.5, Math.max((xb - xa) / (chico ? 1.86 : 1.72), (yb - ya) / yh))); }
      orb.target.copy(c); cam.position.copy(c).addScaledVector(dir, far); orb.update();
    }
    pinta(); coloca(); need();
  }
  const ro = new ResizeObserver(() => (op.encaja || fit)()); ro.observe(box);
  return { paint, fit, need, coloca, encuadra(p) { op.poses = p; fit(); }, ver(si) { wind.obj.visible = si; sucio = true; tAire = -1e9; cuadros.length = 0; need(); },
    get info() { return { aire: wind.obj.visible, lineas: wind.n, lite: wind.lite, fps: Math.round(fps), nivel, anda: !!raf, pose: { ...pose }, msAire: cAire, flecha: va.visible }; }, malla: () => wind.malla(),
    // para las pruebas: lo que de verdad está pintado en cada estación del ala (color, rayas) y en cada flecha (alto)
    pintado: () => ({ alas: skins.map((k) => { const m1 = new Map(); k.T.forEach((t, j) => { if (!m1.has(t)) m1.set(t, [t, ...[0, 1, 2].map((i) => k.g.attributes.color.array[3 * j + i]), k.g.attributes.carga.array[j]]); }); return [...m1.values()]; }), flechas: flechas.map((a) => ({ si: a.k.si, sg: a.sg, ve: a.g.visible, h: a.base.map((p, j) => a.gl.attributes.position.array[3 * j + 2] - p.z).slice(1) })), unit: v && v.modo === 'ang' && v.N1 ? Math.min(unit, 0.36 * span / v.N1) : unit, cuna: cuna.visible, morro: tm.style.display === 'none' ? '' : tm.textContent }),
    dispose() { gone = true; cancelAnimationFrame(raf); raf = 0; D.removeEventListener('visibilitychange', alVer); ro.disconnect(); orb.dispose(); wind.dispose(); sc.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.isInstancedMesh) o.dispose(); }); [grey, alaMat, ...Object.values(mat)].forEach((x) => x.dispose()); R.dispose(); R.forceContextLoss(); R.domElement.remove(); } };
}

// ------------------------------------------------------------------ pantalla
const css = () => new Promise((ok) => { if (D.querySelector('link[data-fz-css]')) return ok(); const l = D.createElement('link'); l.rel = 'stylesheet'; l.dataset.fzCss = ''; l.href = new URL('./fuerza.css?v=4', import.meta.url).href; l.onload = l.onerror = () => ok(); D.head.append(l); });
export async function open(P, from) {
  close(); await css();
  // el peso y el centro de gravedad de «Datos de vuelo»: el de la cuenta única (equilibrio.js), o el que puso la persona si lo fijó a mano
  const look = () => { const d0 = P.design(), A = assistOf(d0), B = A && A.auto.mass ? P.balance() : null, d = conPeso(d0, B); return { d, plan: !pesoVuelo(B) }; };
  const { d, plan } = look(), getAf = foils(P, d), m = model(d, getAf); m.plan = plan;
  const dlg = D.createElement('dialog'); dlg.id = 'fz'; dlg.setAttribute('data-no-i18n', ''); dlg.setAttribute('translate', 'no'); dlg.setAttribute('aria-labelledby', 'fz-h');
  const onda = (d) => `<svg viewBox="0 0 26 14" aria-hidden="true"><path d="${d}"/></svg>`;
  dlg.innerHTML = `<div class="fz-3d">
      <div class="fz-live" hidden><p class="fz-que" aria-live="polite"><span class="fz-ico"></span><span class="fz-txt"></span></p><p class="fz-sub"></p></div>
      <div class="fz-hilo" aria-hidden="true"></div><div class="fz-morro" style="display:none" aria-hidden="true"></div><div class="fz-tag" hidden></div>
      <div class="fz-key" hidden><div class="fz-tit">${T(m.delta ? 'Carga' : 'Fuerza de reserva')}</div><div class="fz-bar" style="background:${cssRamp}"><i></i></div><div class="fz-ends"><span>${T(m.delta ? 'Trabaja menos' : 'Le sobra')}</span><span>${T(m.delta ? 'Trabaja más' : 'No da más')}</span></div>
        <ul>${m.delta ? '' : `<li class="fz-l1"><i class="fz-raya"></i>${T('Ya soltó')}</li>`}<li class="fz-l2">${onda('M7 13V2 M3.5 5.5 7 2l3.5 3.5 M19 13V6 M16 9l3-3 3 3')}${T('Fuerza')}</li><li class="fz-l3">${onda('M1 9c6-6 12-6 24 0')}${T(m.delta ? 'Aire' : 'Aire pegado')}</li>${m.delta ? '' : `<li class="fz-l3 fz-l4">${onda('M1 11c3-4 5-5 7-5s2 4 4 4 2-7 4.500-7 2 8 4 8 2-5 4-5')}${T('Aire despegado')}</li>`}</ul></div></div>
    <button type="button" class="fz-x" aria-label="${T('Cerrar')}">${ic('cerrar')}</button>
    <div class="fz-panel"><h2 id="fz-h">${en() ? 'Wing lift' : 'Fuerza del ala'} <small class="fz-beta">beta</small></h2><div class="fz-out" aria-live="off"><p class="fz-say">${T('Calculando…')}</p></div></div>`;
  D.body.append(dlg); dlg.tabIndex = -1; dlg.showModal(); dlg.focus();
  S = { dlg, view: null, from, ready: false }; const mine = S;
  dlg.querySelector('.fz-x').onclick = () => close();
  dlg.addEventListener('cancel', (e) => { e.preventDefault(); close(); });
  // «Atrás» del teléfono cierra esta pantalla, no la página
  history.pushState({ ...(history.state || {}), fz: 1 }, ''); mine.pop = () => { mine.popped = true; close(); }; addEventListener('popstate', mine.pop);
  // en foamboard el peso de verdad llega cuando terminan los planos: se vuelve a contar a la misma velocidad
  mine.look = look; mine.weigh = () => { if (S !== mine || !mine.ready || !mine.r.vs) return; if (mine.k) { mine.cambia(mine.k); return; } const n = look(); if (n.plan === m.plan && Math.abs(+n.d.mass.target_g - m.kg * 1000) < 1) return; mine.ready = false; const k = model(n.d, getAf); k.plan = n.plan; compute(k).then((r) => { if (S !== mine) return; Object.assign(m, k); mine.r = r; if (r.vs) panel(mine, n.d, m, r, mine.f && mine.f.V); mine.ready = true; }, (e) => { console.error(e); mine.ready = true; }); };
  D.addEventListener('m3d:balance', mine.weigh);
  try {
    const t0 = performance.now(), r = await compute(m); if (S !== mine) return; mine.ms = performance.now() - t0; mine.r = r; mine.m = m; mine.getAf = getAf;
    if (!r.vs) { dlg.querySelector('.fz-say').textContent = T('El ala no puede con este peso: baja el peso objetivo o agranda el ala.'); mine.ready = true; return; }
    panel(mine, d, m, r); mine.weigh();                                // (por si el peso llegó mientras se calculaba)
  } catch (e) { console.error(e); if (S === mine) dlg.querySelector('.fz-say').textContent = T('Este avión no se puede calcular.'); }
}
// lo que se lee sobre el dibujo: {frase, lo que sigue}. Sale de fuerza_vivo.js (qué suelta antes, ángulo, cuánto usa, velocidad)
const ALAS = { 'Ala superior': 'el ala de arriba', 'Ala inferior': 'el ala de abajo', 'Ala media': 'el ala del medio', 'Ala delantera': 'el ala delantera', 'Ala trasera': 'el ala trasera', Canard: 'el canard', Ala: 'el ala' };
const sinMotor = (d) => (isFW(d) ? !!d.motor && d.motor.mount === 'none' : d.engines && d.engines.layout ? d.engines.layout === 'none' : !!(d.fuselage && d.fuselage.firewall && d.fuselage.firewall.on === false));
function frase(d, m, w, first) {
  const varias = m.surfs.filter((s) => s.lift).length > 1, n = cap(surfNames(d, w.id)[2]), quien = T(m.layout === 'canard' && w.id === 'wing' ? 'el ala grande' : ALAS[n] || 'el ala'), Q = cap(quien), sale = T(sinMotor(d) ? 'Morro abajo para coger velocidad.' : 'Morro abajo y motor.');
  const t = {
    rapido: () => T('Rápido: le sobra mucha fuerza'),
    comodo: () => T('Vuelo cómodo: le sobra fuerza'),
    justo: () => T('Va justo: lleva el morro más alto'),
    borde: () => (first.como === 'nose' ? T('Casi en la velocidad mínima: más despacio, se hundiría') : varias ? T('Casi al límite: soltaría primero {}', quien) : T({ punta: 'Casi al límite: soltaría primero la punta', todo: 'Casi al límite: soltaría toda el ala a la vez', media: 'Casi al límite: soltaría primero a media ala', centro: 'Casi al límite: soltaría primero el centro' }[first.como])),
    centro: () => (varias ? T('Muy lento: {} suelta por el centro. Tendería a bajar el morro.', quien) : T('Muy lento: suelta el centro del ala. Tendería a bajar el morro y hundirse.')),
    media: () => T('Muy lento: {} suelta a media ala. Tendería a bajar el morro.', quien),
    punta: () => T('Muy lento: suelta la punta. Tendería a caer de un ala.'),
    todo: () => T('Muy lento: suelta toda el ala. Tendería a caer de golpe, quizá de lado.'),
    casi: () => T(first.como === 'punta' ? 'Demasiado lento: casi toda el ala ha soltado. Tendería a caer de un ala.' : 'Demasiado lento: casi toda el ala ha soltado. Tendería a caer de morro.'),
    delante: () => T('Muy lento: {} suelta primero. El morro tendería a bajar solo.', quien),
    detras: () => T('Muy lento: {} suelta primero. Tendería a levantar el morro de golpe y hundirse.', quien),
    nose: () => T('Demasiado lento: el ala no puede con el peso. Tendería a hundirse.'),
  }[w.k]();
  const lado = ['punta', 'todo'].includes(first.como) ? `${T('Lado desconocido.')} ` : '';
  return [t, w.cae ? `${T('aprox.')} · ${lado}${sale}` : `${T('aprox.')} · ${m.delta ? T('ala a {}°', nf(w.a, 1)) : T('usa el {} % de su límite', nf(w.usa * 100))}`, Q];
}
const guarda = { get: () => { try { return localStorage.getItem('mech3d.plane.fuerza.aire'); } catch { return null; } }, set: (v) => { try { localStorage.setItem('mech3d.plane.fuerza.aire', v); } catch { /* sin guardar */ } } };
// «Ángulo de ataque»: lo que se lee sobre el dibujo → [frase, lo que sigue]
function fraseA(m, w, f, kg) {
  const hace = nf(Math.max(0, f.L / G9 * 1000)), pesa = nf(kg * 1000), fin = { sube: w.frena ? 'Hace {} g y pesa {} g: sube, pero se frena' : 'Hace {} g y pesa {} g: sube', justo: w.planea ? 'Hace {} g y pesa {} g: lo justo' : 'Hace {} g y pesa {} g: se mantiene', falta: 'Hace {} g y pesa {} g: cae' }[w.k], t = w.k === 'menos' ? T('El ala empuja hacia abajo: cae') : T(fin, hace, pesa), ang = T('ala a {}°', nf(w.a, 1));
  if (w.tope === 'max') return [T('No da más: máximo a {}°', nf(w.max)), `${T('aprox.')} · ${t}`];
  if (w.tope === 'pasado') return [T('Ya no da más: pasado {}° pierde fuerza', nf(w.max)), `${T('aprox.')} · ${t}`];
  return [t, `${T('aprox.')} · ${ang}${m.delta || w.k === 'menos' ? '' : ` · ${T('da el {} % de su máximo', nf(w.usa * 100))}`}`];
}
function panel(q, d, m, r, V0) {
  let { B, vs, best } = r, lo, hi, first, fs, k0 = null, J = null, G = null, Cvs = null; const dlg = q.dlg, P = window.plane, out = dlg.querySelector('.fz-out'), names = (k) => T(cap(k === 'htail' ? 'cola' : surfNames(d, k)[2]));
  const cuentaV = () => { lo = vs * 0.85; hi = vs * 2.6; first = primero(m, r.zones); fs = flight(B, vs, m.kg, m.extra); Cvs = curva(C, m, B, vs); }; cuentaV();
  let V = V0 ? Math.min(hi, Math.max(lo, V0)) : vs * COMODA, ang = q.ang ?? 0, modo = q.modo || 'recto';
  const d0 = P.design(), bal = () => P.balance(); try { k0 = q.k0 = M.equipo(d0, { B: bal() }); } catch (e) { console.warn('fuerza: equipo', e); q.k0 = null; } if (!k0 || !M.grupo(k0)) k0 = q.k0 = null;
  const kgAntes = q.k ? q.kg0 : (q.kg0 = m.kg);
  const marca = () => [[vs, 'mín'], [vs * COMODA, 'crucero'], [vs * RAPIDA, 'rápida']];
  out.innerHTML = `<div class="fz-modo" role="group" aria-label="${T('Qué mirar')}"><button type="button" data-modo="recto">${T('Vuelo recto')}</button><button type="button" data-modo="ang">${T('Ángulo de ataque')}</button></div>
    <div class="fz-solo" hidden><label class="fz-sp fz-spa"><span>${T('Ángulo del ala')}</span><output></output><input type="range" class="rng fz-ra" step="0.1"></label><div class="fz-marks fz-mka"></div></div>
    <label class="fz-sp fz-spv"><span>${T('Velocidad')}</span><output></output><input type="range" class="rng fz-rv" step="0.05"></label>
    <div class="fz-marks fz-mkv"></div>
    <div class="fz-bts"><button type="button" class="fz-demo"></button><button type="button" class="fz-aire" aria-pressed="false">${ic('aire')}<span>${T('Aire')}</span></button></div>
    <div class="fz-graf fz-ga" hidden></div>
    <p class="fz-now"></p>
    <div class="fz-dice"></div>
    <div class="fz-num" style="margin-bottom:14px"><div><b class="n1"></b><span><button type="button" class="u-lab"${tip(T(m.delta ? 'Es la de «Datos»: aquí no se sabe qué zona suelta primero.' : 'Más lento, una zona del ala empieza a soltar.'))}>${T('Velocidad mínima')}</button></span></div>
      <div><b class="n2"></b><span><button type="button" class="u-lab"${tip(T('Metros que avanza sin motor por cada metro de altura, como mucho. En la realidad, menos.'))}>${T('Planeo por metro de altura')}</button></span></div></div>
    ${k0 ? `<details class="fz-eqd" open><summary><span>${T(k0.motor.edf ? 'Turbina y batería' : 'Motor, hélice y batería')}</span><small></small>${ic('abajo')}</summary><div class="fz-eq"></div></details>` : ''}
    <div class="fz-hueco"></div>
    <details class="fz-mas"><summary><span>${T('Más números')}</span>${ic('abajo')}</summary><div class="fz-tab"></div></details>
    <details><summary><span>${T('Límites')}</span>${ic('abajo')}</summary><ul class="fz-lim">${LIM.map((s) => `<li>${T(s)}</li>`).join('')}</ul></details>`;
  const box = dlg.querySelector('.fz-3d'), $ = (c, e = out) => e.querySelector(c), live = $('.fz-live', box), tag = $('.fz-tag', box), key = $('.fz-key', box), punto = $('.fz-bar i', box), rng = $('.fz-rv'), o = $('.fz-spv output'), rA = $('.fz-ra'), oA = $('.fz-spa output'), now = $('.fz-now'), tab = $('.fz-tab'), mas = $('.fz-mas'), bAire = $('.fz-aire'), bDemo = $('.fz-demo'), guardado = guarda.get();
  live.hidden = tag.hidden = key.hidden = false; if (q.view) q.view.dispose(); if (q.banda) q.banda.quita(); q.banda = banda(dlg, $('.fz-hueco'), !!k0);
  // ---- el aire: encendido al entrar; si el aparato no puede, se apaga solo y lo dice
  const posturas = () => (modo === 'ang' ? [A0, Cvs.aMax ?? 10, fin()].map((a) => ({ pitch: a - (m.inc || 0), roll: 0, sink: 0 })) : [vivo(m, first, flight(B, vs * COMODA, m.kg, m.extra), fs, vs, B).pose, vivo(m, first, flight(B, lo, m.kg, m.extra), fs, vs, B).pose]), fin = () => finAng(m, Cvs);
  const op = { aire: q.aire ?? guardado !== '0', cada: null, poses: posturas(), sinAire: guardado === '1' ? null : () => { poneAire(false); now.dataset.x = T('Aire apagado: este aparato va justo.'); dice(); } };
  const poneAire = (si) => { q.aire = op.aire = si; bAire.setAttribute('aria-pressed', si); box.classList.toggle('sinaire', !si); q.view.ver(si); q.view.coloca(); };
  bAire.onclick = () => { op.sinAire = null; delete now.dataset.x; poneAire(!op.aire); guarda.set(op.aire ? '1' : '0'); dice(); };
  q.view = scene(box, P, d, m, q.getAf, B, op); bAire.setAttribute('aria-pressed', op.aire); box.classList.toggle('sinaire', !op.aire);
  let tTexto = 0, debe = false, w = null, clave = '', nowT = ''; const dice = () => { now.textContent = now.dataset.x || nowT; now.hidden = modo !== 'ang' && !now.textContent; };
  // lo que sólo cambia al cambiar el peso (el equipo): marcas, veredicto y los dos números
  const fijos = () => {
    const say = words(d, m, r); $('.fz-dice').innerHTML = `<p class="fz-say ${say.lvl}">${ic({ g: 'listo', y: 'aviso', i: 'info' }[say.lvl])}<span>${say.done ? say.t : T(say.t)}</span></p>${say.h ? `<p class="fz-hint">${T(say.h)}</p>` : ''}`; $('.n1').textContent = kmh(vs); $('.n2').textContent = `${nf(best.LD)} m`;
    rng.min = lo.toFixed(2); rng.max = hi.toFixed(2); rng.value = V.toFixed(2); $('.fz-mkv').innerHTML = marca().map(([v, n]) => `<button type="button" data-v="${v.toFixed(3)}" style="--at:${((v - lo) / (hi - lo)).toFixed(4)}" title="${kmh(v)}">${T(n)}</button>`).join('');
    out.querySelectorAll('.fz-mkv button').forEach((b, i) => { b.onclick = () => va([[calm() ? 0.01 : 0.7, +b.dataset.v * (i ? 1 : 1.001)]]); }); rA.min = A0; rA.max = fin();
  };
  const numeros = () => {
    const f = q.f, tot = f.strips.reduce((s, z, i) => s + z.N * B.strips[i].dy, 0), pct = [], rows = m.surfs.map((s, si) => {
      const z = [0, 0, 0]; let N = 0; f.strips.forEach((x, i) => { if (x.si !== si) return; N += x.N * B.strips[i].dy; if (x.t <= 0.97) { const k = x.t < 0.4 ? 0 : x.t < 0.7 ? 1 : 2; z[k] = Math.max(z[k], x.u); } });
      pct.push(Math.round(100 * N / tot)); return `<tr><th scope="row">${names(s.id)}</th><td>${pc(nf(Math.round(100 * N / tot) + 0))}</td>${m.delta ? '' : z.map((u) => `<td>${pc(u > 1.005 ? '&gt; 100' : nf(100 * u))}</td>`).join('')}</tr>`;
    }).join('');
    tab.innerHTML = `<table><thead><tr><th></th><th>${lab(T('Peso que lleva'), T('% del peso. En la cola, con menos es normal: empuja hacia abajo.'))}</th>${m.delta ? '' : ZN.map((t) => `<th>${lab(T(t), T('% que usa esta zona de lo que puede dar.'))}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table>
      <dl><dt>${T('Freno por sostenerse')}</dt><dd>${nf(f.Di / G9 * 1000)} g</dd><dt>${T('Freno por roce')}</dt><dd>${nf(f.Df / G9 * 1000)} g</dd><dt>${T(modo === 'ang' ? 'Fuerza entre freno, a este ángulo' : 'Planeo a esta velocidad')}</dt><dd>${nf(f.LD, 1)} : 1</dd><dt>${T('Mejor velocidad para planear')}</dt><dd>${kmh(best.V)}</dd>
      <dt>${T('Punto neutro, sin contar el cuerpo')}</dt><dd>${nf(B.np * 1000)} mm</dd>${m.np != null ? `<dt>${T('Punto neutro en «Datos de vuelo»')}</dt><dd>${nf(m.np)} mm</dd>` : ''}${m.delta || !m.stall_kmh || q.k ? '' : `<dt>${T('Velocidad mínima en «Datos de vuelo»')}</dt><dd>${kmh(m.stall_kmh / 3.6)}</dd>`}</dl>
      ${f.trimmed ? '' : `<p class="fz-help">${T('A esta velocidad el elevador no sujeta el morro: reparto aproximado.')}</p>`}`;
  };
  // ---- las dos vistas: «Vuelo recto» (el ángulo sale de la velocidad) y «Ángulo de ataque» (los dos se ponen a mano)
  const inc = m.inc || 0, recto = (v) => flight(B, v, m.kg, m.extra).a * RAD + inc, gA = grafAla($('.fz-ga'), (a) => { para(); ang = a; pide = true; q.view.need(); });
  const calcula = () => {
    const f1 = flight(B, V, m.kg, m.extra); if (modo !== 'ang') { q.C = null; w = vivo(m, first, f1, fs, vs, B); return f1; }
    const c = curvaYa(B, V) || (q.falta = true, Cvs), f = puesto(C, m, B, V, (ang - inc) / RAD), qS = 0.5 * C.RHO * V * V * f.Sref; w = angulo(m, B, f, c, m.kg, vs); w.max = c.aMax; w.N1 = c.N1 * V * V; q.C = c;
    Object.assign(f, { Di: f.CDi * qS, Df: f.CDf * qS, LD: f.L / f.D, trimmed: true }); w.pide = m.kg * G9 / qS; w.recto = c.CLmax != null && w.pide > c.CLmax ? null : Math.min(fin(), f1.a * RAD + inc); w.freno = f.D / (f1.Di + f1.Df); return f;
  };
  const lineas = (f) => {                                               // todo lo que usan «Las cuentas»: los mismos números que la pantalla
    const S = B.Sref, qd = 0.5 * C.RHO * V * V, D1 = f.Di + f.Df, W = m.kg * G9, x = { V, q: qd, S, b: m.b, c: B.mac, AR: m.b * m.b / S, W, Re: V * B.mac / C.NU, recto: modo !== 'ang', R: Cvs.cla, a0: Cvs.a0, a: f.a * RAD + inc, L: f.L, CL: f.L / qd / S, CDi: f.Di / qd / S, CDf: f.Df / qd / S, D: D1, CLmax: Cvs.CLmax, Vmin: Cvs.CLmax ? Math.sqrt(2 * W / (C.RHO * S * Cvs.CLmax)) : null, vs, varias: m.surfs.filter((s) => s.lift).length > 1, suelto: modo === 'ang' && w.roto > 0.02, motor: null };
    x.pide = x.recto && Cvs.CLmax != null && x.CL > Cvs.CLmax * 1.03;
    if (G) { const Tn = G.edf ? M.empujeA(G, V) : G.T0 * (1 - V / (M.LEY * G.Vp)), g = w.cae ? null : M.gas(G, V, D1); x.motor = { T0: G.T0, Vp: G.Vp, T: Math.max(0, Tn), sube: (Math.max(0, Tn) - D1) * V / W, W0: G.W0, Wh: G.Wh, gas: g, nn: g && g.gas, edf: G.edf }; }
    return x;
  };
  const upd = (salta) => {
    const f = calcula(), A = modo === 'ang'; q.f = f; q.w = w; q.V = V; q.ang = ang;
    rng.style.setProperty('--pct', `${((V - lo) / (hi - lo) * 100).toFixed(1)}%`); punto.style.left = `${(Math.min(1, m.delta ? 1 / 1.15 : f.top) * 100).toFixed(1)}%`; if (A) { rA.value = ang; rA.style.setProperty('--pct', `${((ang - A0) / (fin() - A0) * 100).toFixed(1)}%`); gA.pon({ C: q.C, a: ang, CL: f.CL, pide: w.pide, recto: w.recto, fin: fin() }); }
    const x = q.x = lineas(f); if (A) { w.planea = !x.motor; w.frena = !x.motor || x.motor.T < x.D; }          // (más fuerza que peso no es «sube» sin más: si el motor no puede con ese freno, pierde velocidad)
    const [t, s] = A ? fraseA(m, w, f, m.kg) : frase(d, m, w, first), t1 = performance.now(), k = A ? `${w.k}${w.tope}${w.lvl}` : t;
    if (clave !== k) { clave = k; tTexto = 0; live.className = `fz-live ${w.lvl}`; $('.fz-ico', live).innerHTML = ic({ g: 'listo', y: 'aviso', r: 'aviso' }[w.lvl]); box.classList.toggle('cae', (w.cae || w.tope === 'pasado') && !m.delta); }
    q.view.paint(f, w, salta); debe = !(salta || t1 - tTexto > 120); if (debe) return; tTexto = t1;          // (los números, unas ocho veces por segundo: escribirlos en cada cuadro es lo que más le cuesta a un teléfono)
    const tx = $('.fz-txt', live); if (tx.textContent !== t) tx.textContent = t; $('.fz-sub', live).textContent = s; o.textContent = kmh(V); rng.setAttribute('aria-valuetext', kmh(V)); if (A) { oA.textContent = `${nf(ang, 1)}°`; rA.setAttribute('aria-valuetext', `${nf(ang, 1)}°`); marcasA(); }
    tag.textContent = m.delta ? T('trabaja más') : A ? (f.strips.some((z) => m.surfs[z.si].lift && z.t < 0.97 && z.sep > 0.58) ? T('aquí ya soltó') : T('trabaja más: {} %', nf(Math.min(1, f.top) * 100))) : T(w.cae ? 'aquí ya soltó' : 'trabaja más');
    const mal = A ? w.lvl === 'r' : w.cae; now.className = `fz-now${mal ? ' bad' : ''}`;
    nowT = A ? (m.delta ? T('Delta: máximo desconocido.') : w.llega < 0.98 ? T('A esta velocidad, ni el máximo sostiene el peso.') : w.tope === 'pasado' ? T('Freno: {} veces el de vuelo recto.', nf(w.freno, w.freno < 10 ? 1 : 0)) : w.tope === 'max' ? T('Con más ángulo pierde fuerza.') : T('Quedan {}° hasta el máximo.', nf(w.max - ang)))
      : ''; dice();          // (en vuelo recto lo dice todo la frase de arriba)
    q.banda.pon(x); if (UI && J && $('.fz-eqd').open) UI.pon(J, V, x.motor.T, x.D, x.motor.gas, w.cae, A);
    if (mas.open || !tab.firstChild) numeros();
  };
  let mkA = ''; const marcasA = () => { const L = [...(w.recto == null ? [] : [[w.recto, 'vuelo recto']]), ...(q.C.aMax == null ? [] : [[q.C.aMax, 'máximo']])], k = L.map((z) => z[0].toFixed(1)).join(); if (k === mkA) return; mkA = k; const juntas = L.length > 1 && Math.abs(L[1][0] - L[0][0]) < 7; $('.fz-mka').innerHTML = L.filter((_, i) => !juntas || i).map(([a, n]) => `<button type="button" data-a="${a.toFixed(2)}" style="--at:${((a - A0) / (fin() - A0)).toFixed(4)}">${T(n)}</button>`).join(''); };
  $('.fz-mka').onclick = (e) => { const b = e.target.closest('button'); if (b) va([[calm() ? 0.01 : 0.7, +b.dataset.a]], false, 'a'); };
  mas.ontoggle = () => { if (mas.open) numeros(); };
  // ---- mover la velocidad o el ángulo: a mano, a una marca o con el botón. Todo pasa por el bucle de la escena (op.cada)
  let plan = null, pide = false; const para = () => { if (plan) { plan = null; boton(); } };
  const boton = () => { const si = !!(plan && plan.demo), A = modo === 'ang'; bDemo.innerHTML = `${ic(si ? 'pausa' : A ? 'sube' : 'reproducir')}<span>${T(si ? 'Parar' : !A ? 'Frenar hasta caer' : m.delta ? 'Subir el ángulo' : 'Subir al máximo')}</span>`; bDemo.classList.toggle('on', si); };
  const lee = (e) => (e === 'a' ? ang : V), pon = (v, e) => { if (e === 'a') ang = Math.min(fin(), Math.max(A0, v)); else { V = Math.min(hi, Math.max(lo, v)); rng.value = V; } upd(); };
  // tramos: [segundos, valor al final]; quien no quiere movimiento ve los mismos pasos, a saltos y con tiempo para leer
  const va = (tramos, demo, eje = 'v') => { plan = { T: tramos, i: 0, t: 0, de: lee(eje), demo, eje }; boton(); q.view.need(); };
  // en un aparato justo, el ala se repinta un cuadro sí y otro no (la postura, que va suavizada, en todos)
  const justo = esLite(); let par = 0;
  op.cada = (dt) => {
    const toca = !justo || ++par % 2 === 0; if (pide) { if (!toca) return true; pide = false; upd(); }
    if (!plan) { if (debe && performance.now() - tTexto > 120) upd(); return debe; } const [s, a] = plan.T[plan.i], e = plan.eje; plan.t += dt; const k = Math.min(1, plan.t / s);
    if (calm()) { if (k >= 1 || plan.t <= dt) pon(a, e); } else if ((toca || k >= 1) && (a !== lee(e) || k < 1)) pon(plan.de + (a - plan.de) * (plan.demo ? k : k * k * (3 - 2 * k)), e);
    if (k >= 1) { plan.i++; plan.t = 0; plan.de = lee(e); if (plan.i >= plan.T.length) { plan = null; boton(); } } return true;
  };
  rng.oninput = () => { para(); V = +rng.value; pide = true; q.view.need(); }; rA.oninput = () => { para(); ang = +rA.value; pide = true; q.view.need(); };
  bDemo.onclick = () => {
    if (plan && plan.demo) { para(); return; }
    if (modo === 'ang') { const x = m.delta ? fin() : q.C.aMax, y = Math.min(fin(), x + 6), a = Math.min(Math.max(A0, recto(V)), x - 4), L = calm() ? [[2.5, a], [2.5, (a + x) / 2], [3.5, x], [3, y]] : [[0.6, a], [Math.max(2.2, (x - a) / 3.2), x], [2.2, x], [2.6, y]]; va(m.delta ? L.slice(0, 2) : L, true, 'a'); return; }
    const c = vs * COMODA; va(calm() ? [[2.5, c], [2.5, vs * 1.2], [2.5, vs * 1.02], [3, vs * 0.95], [3, lo], [2, c]] : [[0.7, c], [2.6, vs * 1.15], [2.2, vs * 1.01], [2.6, vs * 0.95], [1.2, vs * 0.95], [2.2, lo], [2.4, lo], [2.6, c]], true);
  };
  // el encuadre cuenta con las flechas más altas (las del máximo), también al cambiar de tamaño la ventana o plegar las cuentas
  const encaja = op.encaja = () => { if (modo === 'ang') { const a = ang; ang = Cvs.aMax ?? fin(); upd(true); q.view.encuadra(posturas()); ang = a; upd(true); q.view.need(); } else { upd(true); q.view.encuadra(posturas()); } };
  // las curvas de las otras velocidades, a ratos cortos: así mover la velocidad no da tirones
  const curvas = () => { const B1 = B, sigue = adelanta(C, m, B, lo, hi, V), corre = () => { if (S !== q || B !== B1 || modo !== 'ang') return; const mas = sigue(4); if (q.falta && curvaYa(B, V)) { q.falta = false; pide = true; q.view.need(); } if (mas) setTimeout(corre, 8); }; corre(); };
  const modoA = (n, entra) => {
    para(); modo = q.modo = n; const A = n === 'ang'; dlg.classList.toggle('ang', A); out.querySelectorAll('.fz-modo button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.modo === n)); $('.fz-solo').hidden = $('.fz-ga').hidden = !A; $('.fz-l3', key) && ($('.fz-l1', key) || key).classList.toggle('a', A); clave = ''; mkA = ''; boton();
    if (A && !entra) ang = Math.min(fin(), Math.max(A0, recto(V))); encaja(); if (A) curvas();
  };
  out.querySelectorAll('.fz-modo button').forEach((b) => { b.onclick = () => { if (b.dataset.modo !== modo) modoA(b.dataset.modo); }; });
  // ---- motor, hélice y batería: otro equipo pesa distinto, y con el peso cambia todo (la red del ala no: es la misma ala)
  let UI = null; const nombreE = () => { const e = $('.fz-eqd summary small'); if (e) e.textContent = corto(q.k || k0); };
  const vuela = (p) => { const k = q.k || k0; q.G = G = M.grupo(k); if (!G) return; q.j = J = M.vuelos(B, m.kg, m.extra, G, vs); UI.fijos(G, J, { ...p, rato: M.rato(G, k, m.kg) }); nombreE(); };
  const conPieza = (k) => {                                             // → {d: con su peso, kg, plomo, xb, cg, cabe}
    const B0 = bal(), ds = P.design(), A = assistOf(ds), auto = !!(A && A.auto.mass); if (!k) { const n = q.look(), l = B0 && !B0.wait ? B0.ballast > 0.5 ? B0.ballast : B0.aft > 0.5 ? -B0.aft : 0 : 0; return { d: n.d, plan: n.plan, plomo: l, xb: B0 && !B0.wait ? B0.xBest : 0, cg: n.cg, cabe: true }; }
    const o = { getAf: q.getAf, B: B0, servos: P.radio && P.radio.masses ? P.radio.masses() : null, pieces: isFW(ds) ? buildPreview(ds, q.getAf).pieces : null }, p = M.pesa(ds, k, o); if (auto) return { ...p, plan: false };
    const base = M.pesa(ds, k0, o), kg = +q.look().d.mass.target_g + (p.kg - base.kg) * 1000; return { ...p, d: { ...p.d, mass: { ...p.d.mass, target_g: Math.max(20, Math.round(kg)) } }, plan: false };      // (el peso lo puso la persona: se le suma lo que cambia el equipo)
  };
  q.cambia = (k) => {
    const p = conPieza(k), n = model(p.d, q.getAf), b = { ...B, xcg: n.xcg }, v = n.delta ? n.stall_kmh / 3.6 : C.stallV(b, n.kg, n.extra); if (!v) { const e = $('.fz-ojo'); e.hidden = false; e.textContent = T('El ala no puede con el peso de ese equipo.'); return; }
    q.k = k; Object.assign(m, n, { plan: p.plan }); B = b; vs = v; best = C.bestGlide(B, m.kg, vs, m.extra); r = q.r = { B, vs, best, zones: C.zones(B, vs, m.kg, m.extra) }; cuentaV(); V = Math.min(hi, Math.max(lo, V)); ang = Math.min(ang, fin()); clave = ''; mkA = ''; fijos(); vuela({ ...p, kg: m.kg, antes: kgAntes, cg: m.cgx }); upd(true); if (modo === 'ang') curvas();
  };
  const pone = (k) => { try { const mio = M.conEquipo(P.design(), k).assist.mio; q.k = null; P.set('assist.mio', mio); const e = $('.fz-src'); setTimeout(() => { if (S !== q) return; const n = q.look(), z = model(n.d, q.getAf); z.plan = n.plan; q.ready = false; compute(z).then((s) => { if (S !== q) return; Object.assign(m, z); q.r = s; q.puesto = true; if (s.vs) panel(q, n.d, m, s, V); q.ready = true; }, (x) => { console.error(x); q.ready = true; }); }, 400); if (e) e.textContent = T('Poniéndolo…'); } catch (e) { console.error(e); } };
  if (k0) { UI = equipoUI($('.fz-eq'), { k0, k: q.k || k0, cambia: q.cambia, pon: pone }); const p = conPieza(q.k); vuela({ ...p, kg: m.kg, antes: kgAntes, cg: m.cgx }); $('.fz-eqd').ontoggle = () => upd(); if (q.puesto) { q.puesto = false; $('.fz-src').textContent = T('Puesto en tu avión. Se quita en «Con tu equipo».'); } }
  fijos(); modoA(modo, true); if (modo !== 'ang') q.view.fit(); q.ready = true;
}
const G9 = 9.81;
export function close() {
  const q = S; if (!q) return; S = null; removeEventListener('popstate', q.pop); D.removeEventListener('m3d:balance', q.weigh); if (q.banda) q.banda.quita(); if (q.view) q.view.dispose(); q.dlg.close(); q.dlg.remove();
  if (deja) { deja(); deja = null; } if (W) { W.terminate(); W = null; }     // (nada se queda corriendo: el worker se vuelve a crear al abrir)
  if (!q.popped && history.state && history.state.fz) history.back();
  const b = q.from && q.from.isConnected ? q.from : [...D.querySelectorAll('[data-fz]')].find((e) => e.offsetParent); if (b) b.focus({ preventScroll: true });
}
// para las pruebas
export const state = () => (S ? { ready: S.ready, ms: S.ms, via: compute.via || 'página', vs: S.r && S.r.vs, zones: S.r && S.r.zones, best: S.r && S.r.best, kg: S.m && S.m.kg, cg: S.m && S.m.cgx, web: S.m && S.m.stall_kmh, np: S.r && S.r.B.np * 1000, layout: S.m && S.m.layout, delta: S.m && S.m.delta, vivo: S.w && { k: S.w.k, lvl: S.w.lvl, r: S.w.r, a: S.w.a, roto: S.w.roto, como: S.w.como, cae: S.w.cae, viento: S.w.viento, pose: S.w.pose }, dibujo: S.view && S.view.info, modo: S.modo, ang: S.w && S.w.modo === 'ang' ? { a: S.w.a, k: S.w.k, tope: S.w.tope, roto: S.w.roto, peso: S.w.peso, L: S.f.L } : null, aMax: S.C && S.C.aMax, CLmax: S.C && S.C.CLmax, equipo: S.k || S.k0, G: S.G || null, vuela: S.j && { ...S.j, curva: undefined }, x: S.x, f: S.f && { V: S.f.V, a: S.f.a, d: S.f.d, top: S.f.top, LD: S.f.LD, trimmed: S.f.trimmed } } : null);
export const vista = () => S && S.view, sesion = () => S;
