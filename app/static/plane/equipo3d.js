// Taller de aviones RC — el equipo a la vista: batería, servos y plomo dentro del avión, y la balanza (dónde debe ir cada cosa y cómo queda el CG).
// Los números salen de equipo.js (que parte de equilibrio()); aquí sólo se dibuja, se arrastra y se guarda en design.balanceLab = {battery: {x, alt}, servos: {x}, de}.
// La tarjeta se llama «Equilibrio»: la frase, las cifras y los arreglos salen de veredicto.js.
// 1 dibujo (todo lo de un tipo va en UNA malla) · 2 el equipo de este avión · 3 la tarjeta, con la balanza · 4 arrastrar · 5 cuándo se ve
import { THREE } from './view3d.js?v=6';
import { ic } from './icons.js?v=1';
import { toast } from './ui.js?v=1';
import { tip } from './tips.js?v=1';
import { isFW, fuseDims, clamp, surf, surfPoint, sectionRes } from './geom.js?v=3';
import { zAt } from './airfoil.js?v=2';
import { twinY } from './twin.js?v=1';
import { loadingModel } from './balanceLab.js?v=2';
import { servosDe, cuenta, juzga, tramos, tramosServos, cerca, paso, probando, conMedidas, movidos, firmar, caduca, CAJA } from './equipo.js?v=1';
import { fijo as sabe, frase, avisosDe, busca, seBusca } from './veredicto.js?v=1';

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]), V = (p) => new THREE.Vector3(...p), $ = (q, r = document) => r.querySelector(q), H = document.documentElement;
const COL = { bat: 0xffb000, servo: 0x2f80f5, oreja: 0x1d5cc0, brazo: 0xf4f7fb, varilla: 0x5aa2ff, cuerno: 0xffb000, plomo: 0x6d7885, variador: 0xc9d3df, carril: 0x16263a, bien: 0x39c46a };
const LS = 'mech3d.plane.equipo'; const lee = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, pon = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* sin guardar */ } };

// ================================================================== 1 · dibujo
const keep = { userData: { keep: true } }, fijo = (m) => Object.assign(m, keep);
const mPieza = fijo(new THREE.MeshStandardMaterial({ vertexColors: true, transparent: true, roughness: 0.55, envMapIntensity: 0.4 })), mRaya = fijo(new THREE.LineBasicMaterial({ color: 0x0c1420, transparent: true, opacity: 0.6 }));
const mBlanco = fijo(new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, toneMapped: false }));
const mCarril = fijo(new THREE.MeshBasicMaterial({ color: COL.carril, transparent: true, opacity: 0.6, depthWrite: false })), mZona = fijo(new THREE.MeshBasicMaterial({ color: COL.bien, transparent: true, opacity: 0.6, depthTest: false, depthWrite: false, toneMapped: false }));
const CUBO = new THREE.BoxGeometry(1, 1, 1), TUBO = new THREE.CylinderGeometry(1, 1, 1, 14).rotateX(Math.PI / 2), Z1 = new THREE.Vector3(0, 0, 1), _m = new THREE.Matrix4(), _n = new THREE.Matrix3(), _v = new THREE.Vector3(), tinte = new Map();
const ESQ = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => [i & 1 ? 0.5 : -0.5, i & 2 ? 0.5 : -0.5, i & 4 ? 0.5 : -0.5]), ARI = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
/* junta cajas y tubos en una sola malla con color por vértice (más otra de rayas para los bordes) */
function molde() {
  const P = [], N = [], C = [], I = [], E = [];
  const pieza = (geo, M, c) => {
    const p = geo.attributes.position, n = geo.attributes.normal, b = P.length / 3; if (!tinte.has(c)) tinte.set(c, new THREE.Color(c)); const k = tinte.get(c); _n.getNormalMatrix(M);
    for (let i = 0; i < p.count; i++) { _v.fromBufferAttribute(p, i).applyMatrix4(M); P.push(_v.x, _v.y, _v.z); _v.fromBufferAttribute(n, i).applyNormalMatrix(_n); N.push(_v.x, _v.y, _v.z); C.push(k.r, k.g, k.b); }
    for (const i of geo.index.array) I.push(b + i);
  };
  const local = (M, [l, w, h], [x, y, z]) => _m.makeScale(l, w, h).setPosition(x, y, z).premultiply(M);
  return {
    caja(M, tam, en, c, borde) { const T = local(M, tam, en); pieza(CUBO, T, c); if (borde) for (const [a, b] of ARI) for (const q of [ESQ[a], ESQ[b]]) { _v.set(...q).applyMatrix4(T); E.push(_v.x, _v.y, _v.z); } },
    tubo(M, r, h, en, c) { pieza(TUBO, local(M, [r, r, h], en), c); },
    barra(a, b, r, c) { const A = V(a), Q = V(b), L = A.distanceTo(Q); if (L < 0.5) return; const q = new THREE.Quaternion().setFromUnitVectors(Z1, Q.clone().sub(A).normalize()); pieza(TUBO, new THREE.Matrix4().compose(A.lerp(Q, 0.5), q, new THREE.Vector3(r, r, L)), c); },
    malla(padre, mat = mPieza, orden = 6) {
      if (!I.length) return; const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); if (mat.vertexColors) g.setAttribute('color', new THREE.Float32BufferAttribute(C, 3)); g.setIndex(I);
      const o = new THREE.Mesh(g, mat); o.renderOrder = orden; o.raycast = () => {}; padre.add(o);
      if (E.length) { const e = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(E, 3)), mRaya); e.renderOrder = orden + 0.5; e.raycast = () => {}; padre.add(e); }
      return o;
    },
  };
}
const YO = new THREE.Matrix4();
/* contorno blanco de una caja: doce barras, que una línea de 1 px no se ve en el teléfono */
function contorno(padre, [L, W, Hh], g, en = [0, 0, 0]) {
  const K = molde(), a = [L + g, W + g, Hh + g]; for (const k of [0, 1, 2]) for (const s of [-0.5, 0.5]) for (const t of [-0.5, 0.5]) { const tam = [g, g, g], p = [0, 0, 0], i = (k + 1) % 3, j = (k + 2) % 3; tam[k] = a[k] + g; p[i] = s * a[i]; p[j] = t * a[j]; K.caja(YO, tam, p.map((v, q) => v + en[q]), 0xffffff); }
  return K.malla(padre, mBlanco, 8);
}
/* un servo, igual que lo pone «Servos y mandos»: marco = {o (centro de la base), u (largo), v (ancho), w (hacia el eje)} */
function dibujaServo(K, s) {
  const F = s.marco, [L, W, Hh] = F.caja, b = F.b || { ears: L * 1.39, ear_z: Hh * 0.75 - 1.1, ear_t: 2.2, shaft_off: L * 0.256, shaft_h: 4.6 }, M = new THREE.Matrix4().makeBasis(V(F.u), V(F.v), V(F.w)).setPosition(...F.o), ej = b.shaft_off;
  K.caja(M, [L, W, Hh], [0, 0, Hh / 2], COL.servo, true); if (b.ears > L + 1) K.caja(M, [b.ears, W, b.ear_t], [0, 0, b.ear_z + b.ear_t / 2], COL.oreja); K.tubo(M, W * 0.44, 3.4, [ej, 0, Hh + 1.7], COL.oreja);
  if (!s.A0) return; const eje = V(F.o).addScaledVector(V(F.u), ej).addScaledVector(V(F.w), Hh + b.shaft_h), A = V(s.A0), q = A.clone().sub(eje); q.addScaledVector(V(F.w), -q.dot(V(F.w))); const l = q.length() || 1; q.divideScalar(l);
  K.caja(new THREE.Matrix4().makeBasis(q, V(F.w).cross(q), V(F.w)).setPosition(eje), [l + 5, 4.4, 1.8], [l / 2, 0, 0], COL.brazo);
  if (!s.H0) return; const via = s.camino ? [s.A0, ...s.camino, s.H0] : [s.A0, s.H0]; for (let i = 1; i < via.length; i++) K.barra(via[i - 1], via[i], 1.1, COL.varilla); if (s.K) K.barra(s.K, V(s.H0).add(V(s.H0).sub(V(s.K)).normalize().multiplyScalar(2.5)).toArray(), 1.7, COL.cuerno);
}
/* lo que dice el servidor (radio_links: impreso y foamboard; balsa_servos: balsa) → lo que se dibuja, tal cual: es el mismo marco con el que se corta el hueco */
export const deMarcos = (L) => L.filter((s) => s.frame).map((s) => { const F = s.frame, b = F.box; return { id: s.id, ctl: s.control || '', m: s.mount[0], tipo: s.type, pose: s.pose, g: 0, x: F.center[0], y: F.center[1], z: F.center[2], listo: true, marco: { o: F.o, u: F.u, v: F.v, w: F.w, caja: [b.L, b.W, b.H], b }, A0: s.A0, H0: s.H0, K: s.K, camino: s.camino }; });
export const deCheck = (res) => deMarcos(res.servos.map((s) => { const l = res.links.find((q) => q.servo === s.id && q.ok && q.geo) || {}; return { ...s, control: l.control, A0: l.geo && l.geo.A0, H0: l.geo && l.geo.H0, K: l.horn && l.horn.frame && l.horn.frame.o }; }));
const corrido = (s, dx) => { const f = (p) => (p ? [p[0] + dx, p[1], p[2]] : p); return { ...s, marco: { ...s.marco, o: f(s.marco.o) }, A0: f(s.A0) }; };
/* de la tabla (centro, sitio y mando) a marco, punta del brazo A0, agujero del cuerno H0 y su base K: sólo mientras el servidor no contesta. En el ala, acostado: ahí es donde va casi siempre */
function marcoDe(s, X = s.x) {
  const caja = CAJA[s.tipo] || CAJA['9g'], [L, , h] = caja, lado = s.y < 0 ? -1 : 1, ej = L * 0.256; let u, v, w, c, n;
  if (s.m === 'f') { u = [1, 0, 0]; v = [0, 1, 0]; w = [0, 0, 1]; c = [X, s.y, s.z]; n = s.v ? [0, lado, 0] : [0, 0, -1]; }
  else if (s.v) { u = [0, 0, 1]; v = [1, 0, 0]; w = [0, 1, 0]; c = [X, s.y + h / 2 - 6, s.z]; n = [0, 1, 0]; }
  else if (s.m === 'w') { const W = caja[1], o = [X, s.y - lado * h / 2, s.z + W / 2], eje = [X - ej, s.y + lado * (h / 2 + 4.6), s.z + W / 2]; return { ...s, x: X, marco: { o, u: [-1, 0, 0], v: [0, 0, -lado], w: [0, lado, 0], caja }, A0: [eje[0], eje[1], eje[2] - 10], H0: s.a && [s.a[0], eje[1], s.a[2] - 13.5], K: s.a && [s.a[0], eje[1], s.a[2]] }; }
  else { u = [0, lado, 0]; v = [1, 0, 0]; w = [0, 0, -1]; c = [X, s.y, s.z + h / 2 - 6]; n = [0, 0, -1]; }
  const o = c.map((q, i) => q - w[i] * h / 2), eje = o.map((q, i) => q + u[i] * ej + w[i] * (h + 4.6)), hacia = s.m === 'f' ? [0, lado, 0] : u;
  return { ...s, x: X, marco: { o, u, v, w, caja }, A0: eje.map((q, i) => q + hacia[i] * 9), H0: s.a.map((q, i) => q + n[i] * 13.5), K: s.a };
}
// la señal de CG de los planos (círculo en cuartos), siempre de cara a quien mira
function señal(c1) { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); g.translate(64, 64); const disco = (r, f) => { g.fillStyle = f; g.beginPath(); g.arc(0, 0, r, 0, 7); g.fill(); }; disco(62, '#0c1420'); disco(58, c1); disco(45, '#fff'); g.fillStyle = '#141c28'; for (const a of [0, Math.PI]) { g.beginPath(); g.moveTo(0, 0); g.arc(0, 0, 45, a, a + Math.PI / 2); g.fill(); } const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; }
const SE = {}, sello = (lvl) => (SE[lvl] ||= fijo(new THREE.SpriteMaterial({ map: señal({ ok: '#39c46a', atras: '#ff5a4a', adelante: '#ff9d3c' }[lvl]), depthTest: false, sizeAttenuation: false, transparent: true, toneMapped: false })));
/* la pegatina de la batería: la misma imagen en todas sus caras largas; las puntas, oscuras */
let peg = null;
function pegatina(t1, t2) {
  const key = t1 + t2; if (peg && peg.key === key) return peg.m; const c = document.createElement('canvas'); c.width = 512; c.height = 256; const g = c.getContext('2d'); g.fillStyle = '#ffb000'; g.fillRect(0, 0, 512, 256); g.fillStyle = '#1c2430'; g.fillRect(0, 0, 44, 256);
  g.textBaseline = 'middle'; g.font = '900 118px system-ui,sans-serif'; g.fillText(t1, 72, 84, 410); g.font = '700 84px system-ui,sans-serif'; g.fillText(t2, 72, 188, 410);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; if (peg) { peg.m.map.dispose(); peg.m.map = t; peg.key = key; } else peg = { key, m: fijo(new THREE.MeshStandardMaterial({ map: t, transparent: true, roughness: 0.55, envMapIntensity: 0.4 })) }; return peg.m;
}
function bateria(L, W, Hh, t1, t2) {
  const G = new THREE.Group(), geo = new THREE.BoxGeometry(L, W, Hh), { uv, position: p, normal: n } = geo.attributes;       // el texto, derecho desde arriba y desde los dos lados; las puntas, oscuras
  for (let i = 0; i < p.count; i++) { const a = p.getX(i) / L, b = p.getY(i) / W, c = p.getZ(i) / Hh; if (Math.abs(n.getX(i)) > 0.5) uv.setXY(i, 0.04, 0.5); else uv.setXY(i, 0.5 + (n.getY(i) > 0.5 ? -a : a), 0.5 + (Math.abs(n.getY(i)) > 0.5 ? c : b * Math.sign(n.getZ(i)))); }
  const o = new THREE.Mesh(geo, pegatina(t1, t2)); o.renderOrder = 6; o.raycast = () => {}; G.add(o);
  const e = new THREE.LineSegments(new THREE.EdgesGeometry(geo), mRaya); e.renderOrder = 6.5; e.raycast = () => {}; G.add(e); return G;
}

export function initEquipo(C) {
  const { view } = C, root = view.el, cv = view.renderer.domElement, G = new THREE.Group(); G.name = 'equipo'; view.scene.add(G);
  const small = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)'), simple = () => H.classList.contains('simple');
  let B0 = null, B = null, N = null, S = [], T = [], TS = [], x = 0, best = 0, puesta = 0, sx = null, sv = null, s0 = null, alt = null, radio = false, suyos = false, visto = '';       // x, best: la batería ahora y donde debe ir (puesta: donde está si nadie la movió; con pesos cambiados a mano no se mueve sola); sx, s0: lo mismo de los servos sueltos; sv: donde estaban al rehacer
  let bat = null, hueco = null, hueco2 = null, suelto = null, cgs = null, carril = null, zs = 0, Y0 = 0, dim = { L: 70, W: 30, H: 18 };      // Y0: dos cuerpos, una batería en cada uno (se arrastran juntas)
  let que = 'bat', wait = false, drag = null, mano = false, pend = false, tk = 0, tw = 0, open = lee(LS, null), on = true, aviso = '', et = {};
  let F = null, ve2 = null, faena = null, quiere = ''; const hallados = new Map();      // F: peso, plomo y velocidad de este avión; ve2: la frase de ahora; hallados: los arreglos ya buscados, por avión; faena: la búsqueda en marcha

  // ================================================================ 2 · el equipo de este avión
  const zBat = (d, X) => { if (isFW(d)) { const S0 = surf(d, 'wing'), xa = clamp((X - S0.x) / S0.rc || 0.2, 0.02, 0.95); return surfPoint(S0, 0, xa, zAt(sectionRes(d, 'wing', 0, C.getAf), xa, 'mid'))[2]; } const F = fuseDims(d, clamp(X, 0, +d.fuselage.length)); return F.zb + (F.zt - F.zb) * 0.42; };
  const lab = () => C.d().balanceLab || {}, foamy = () => C.kind() === 'foamboard', conRadio = () => { const r = C.d().radio; return !!(r && r.on !== false && r.servos && r.servos.length); };
  /* pesos cambiados a mano en «Equilibrio»: entonces la cuenta es la de esa pestaña, con esos pesos, para que las dos digan lo mismo */
  const pesados = () => { const l = lab(); return ['frame', 'motor', 'gear', 'extra', 'battery'].some((k) => l[k] && (l[k].g != null || k !== 'battery' && l[k].x != null)); };
  function cuentas() {
    N = cuenta(B, S, dx()); suyos = pesados(); if (!suyos) return; let M = 0, q = 0, b = 0, p = 0; for (const f of loadingModel(C.d(), [], B).rows) { M += f.g; if (f.id === 'battery') b = f.g; else q += f.g * f.x; if (f.id === 'extra') p = f.g; } for (const s of S) if (s.libre) q += s.g * dx();
    N = { cg: (X) => (q + b * X) / M, x: (cg) => (cg * M - q) / (b || 1), M, lead: p > 0.5 ? p : 0 };
  }
  /* los avisos cuestan: sólo se miran otra vez si cambió el avión */
  let avK = '', avL = []; const avisos = () => { const k = llave(); if (k !== avK) { avL = avisosDe(C.d(), C.getAf).sort((a, b) => !!b.fix - !!a.fix); avK = k; } return avL; };
  const llave = () => { const { name: _n, paint: _p, radio: _r, balanceLab: _l, ...d } = C.d(); return C.kind() + JSON.stringify(d); };
  const saca = () => { F = sabe(C.d(), B, { getAf: C.getAf, avisos: avisos(), propios: suyos ? { g: (lab().extra || {}).g == null ? (N.lead > 0.5 ? g5(N.lead) : 0) : 0, peso: N.M } : null }); };
  const ops = () => ({ getAf: C.getAf, foam: foamy(), wall: (C.d().foam || {}).thickness, servo_g: B0.E.servo_g || +C.d().mass.servo_g + 2, x: (B0.sv || {}).x, x0: (B0.sv || {}).x0, puestos: radio ? (window.plane.radio.masses() || {}).puestos : null });
  function limpia() { for (const o of [...G.children]) { G.remove(o); view.disposeTree(o); } bat = hueco = hueco2 = suelto = cgs = carril = null; }
  function calc() {
    radio = !B0.wood && conRadio(); visto = JSON.stringify(lab()); const d = C.d(), o = ops(), sv0 = !radio && !B0.wood && !B0.fw && B0.sv;
    S = servosDe(d, o); if (B0.wood && B0.servos) S = deMarcos(B0.servos); else if (radio) S = puestos(S); else if (!B0.wood) S = exactos(S, sv0); if (!sv0) for (const s of S) s.libre = false; s0 = sv0 ? sv0.x0 : null; sx = sv = sv0 ? sv0.x : null;
    B = probando(d, B0, C.kind()); alt = B.alt || null; cuentas(); const b = B.E.batt; dim = { L: b.len || 70, W: b.w || 30, H: b.h || 18 };
    T = tramos(d, B, o); best = suyos ? cerca(T, N.x(B.cg)) : B.xBest; const m = movidos(d, C.kind()).bat; puesta = suyos ? cerca(T, B.xBest) : best; x = m == null ? puesta : cerca(T, m); TS = sv0 ? tramosServos(d, S, { ...o, B, xb: x }) : [];
  }
  /* sin abrir «Servos y mandos»: los que lleva puestos, donde irá su hueco (el servidor los pone igual al hacer las piezas y los planos: radio_links.resolve). Mientras contesta, la tabla.
     Los del fuselaje siguen sueltos: se corren con la batería. Si el avión es de los ya hechos o hay motor en marcha llega enseguida; si no, no se arranca nada sólo para esto (engine.js, «poco») */
  const MAR = new Map(); let mt = 0;
  function marcas0() {
    const d = C.d(); if (d.radio) return null; const k = llave() + JSON.stringify((d.balanceLab || {}).servos || 0), hay = MAR.get(k); if (hay !== undefined) return hay;
    clearTimeout(mt); mt = setTimeout(async () => {
      let L = null; try { const r = await fetch(`/api/plane/radio/check?kind=${C.kind()}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(C.body(C.d())), poco: !view.isReal }); if (r.status === 204) return; if (r.ok) L = deCheck(await r.json()); } catch { return; }
      if (MAR.size > 24) MAR.clear(); MAR.set(k, L); if (L) later();
    }, 450); return null;
  }
  function exactos(T, sueltos) {
    const L = marcas0(); if (!L || !L.length) return T; const F = sueltos ? T.filter((s) => s.libre) : [], out = [];
    for (const s of L) { const f = s.m === 'f' && F.find((q) => !q.sv && q.ctl.split('.')[0] === s.ctl.split('.')[0]); if (f) f.sv = s; else out.push({ ...s, libre: false }); }
    return [...out, ...F.filter((s) => s.sv)];
  }
  /* ya puestos en «Servos y mandos»: tal como los calculó (o, mientras contesta, en el sitio que guardó) */
  function puestos(tabla) {
    const r = C.d().radio, P = window.plane && window.plane.radio, res = P && P.state().ready ? P.check() : null;
    if (res) return deCheck(res);
    return r.servos.filter((s) => s.pos).map((s) => { const l = (r.links || []).find((q) => q.servo === s.id), c = l ? l.control : '', t = tabla.find((q) => q.ctl === c && !q.id.endsWith("'")) || tabla.find((q) => q.ctl.slice(0, -1) === c.slice(0, -1) && q.id.endsWith("'")), m = s.mount === 'wing' ? 'w' : s.mount === 'fuselage' ? 'f' : 't', v = s.surface === 'vtail', h = (CAJA[s.type] || CAJA['9g'])[2] / 2 - 6;
      return { id: s.id, m, v, tipo: s.type, x: s.pos.x, y: s.pos.y - (m !== 'f' && v ? h : 0), z: s.pos.z - (m !== 'f' && !v ? h : 0), a: t ? t.a : null }; });
  }
  const arriba = (d, X) => (isFW(d) ? zBat(d, X) + 14 : Math.max(fuseDims(d, clamp(X, 0, +d.fuselage.length)).zt, (+d.wing.z || 0) + 0.09 * +d.wing.root_chord)) + 3;
  function build() {
    pend = false; if (des && des.k && des.k !== JSON.stringify(C.d())) quita(); const d = C.d(); let vieja = false; C.ajusta((q) => { vieja = caduca(q, C.kind()); }); if (vieja) { toast('La batería volvió a su sitio', 'warn'); setTimeout(C.changed, 0); }
    limpia(); B0 = C.balance(); if (B0 && B0.wood) B0 = conMedidas(d, B0); if (!B0 || B0.wait || !B0.parts || !B0.E) { const ya = wait && !B; B = null; wait = !!(B0 && B0.wait); clearTimeout(tw); if (wait) { tw = setTimeout(later, 800); if (ya) return; } /* (si al final no sale en balsa, nadie avisa: se vuelve a mirar) */ view.setLabelSet('equipo', []); et = {}; F = null; para(); paint(); view.req(); return; }
    wait = false; calc(); saca(); Y0 = twinY(d); const lados = Y0 ? [Y0, -Y0] : [0], doble = (o) => { if (!Y0) return; const q = o.clone(); q.position.set(0, -2 * Y0, 0); o.add(q); }, { L, W, H: Hh } = dim, b = B.E.batt, g = Math.max(1.6, 0.0026 * +d.wing.span);
    const llave = new THREE.Mesh(CUBO.clone(), mCarril); llave.scale.setScalar(1e-4); llave.renderOrder = 4; llave.frustumCulled = false; llave.raycast = () => {}; llave.onBeforeRender = (R) => { R.state.buffers.depth.setMask(true); R.clearDepth(); }; G.add(llave);      // desde aquí, lo del equipo se ve a través de la piel y bien ordenado entre sí
    const K = molde(); for (const y of lados) for (const [a, z] of T) { const l2 = L / 2 + 4, za = zBat(d, a), zz = zBat(d, z), M = new THREE.Matrix4().makeRotationY(-Math.atan2(zz - za, Math.max(1, z - a))).setPosition((a + z) / 2, y, (za + zz) / 2 - Hh / 2 - 3); K.caja(M, [z - a + 2 * l2, W + 8, 3], [0, 0, 0], COL.carril); } carril = K.malla(G, mCarril, 4.5);
    bat = bateria(L, W, Hh, b.cells ? `${b.cells}S` : 'LiPo', b.mAh ? `${b.mAh} mAh` : `${Math.round(b.g)} g`); doble(bat); G.add(bat); hueco = new THREE.Group(); contorno(hueco, [L, W, Hh], g); doble(hueco); hueco.position.set(best, Y0, zBat(d, best)); G.add(hueco);
    const Mo = molde(); for (const s of S) if (!s.libre) dibujaServo(Mo, s.listo ? s : s.a ? marcoDe(s) : { ...marcoDe({ ...s, a: [0, 0, 0] }), A0: null });
    if (N.lead) for (const y of lados) { const r = clamp(Math.cbrt(N.lead * 40 / lados.length), 5, 16); Mo.tubo(new THREE.Matrix4().makeRotationY(Math.PI / 2).setPosition(B.leadX, y, zBat(d, B.leadX)), r, r * 0.9, [0, 0, 0], COL.plomo); } if (B.esc) for (let k = 0; k < B.esc.n; k++) Mo.caja(new THREE.Matrix4().setPosition(B.esc.x, (k - (B.esc.n - 1) / 2) * 26, zBat(d, B.esc.x) - Hh / 2 - 8), [44, 22, 8], [0, 0, 0], COL.variador, true); Mo.malla(G);
    const fr = S.filter((s) => s.libre); zs = fr.length ? fr.reduce((a, s) => a + s.z, 0) / fr.length : 0; if (fr.length) { const y = fr.map((s) => s.y), c = CAJA[fr[0].tipo] || CAJA['9g']; hueco2 = new THREE.Group(); contorno(hueco2, [c[0] * 1.39, Math.max(...y) - Math.min(...y) + c[1], c[2]], g, [0, (Math.max(...y) + Math.min(...y)) / 2, 0]); hueco2.position.set(s0, 0, zs); G.add(hueco2); } ponSueltos();
    const zona = new THREE.Mesh(new THREE.BoxGeometry(B.cgMax - B.cgMin, 0.16 * +d.wing.span, 1), mZona), t = arriba(d, B.cg); zona.renderOrder = 3.5; zona.raycast = () => {}; zona.position.set((B.cgMin + B.cgMax) / 2, 0, t); G.add(zona);
    cgs = new THREE.Sprite(sello('ok')); cgs.renderOrder = 9; cgs.raycast = () => {}; cgs.position.z = t + 4; G.add(cgs); letreros(); pinta3(); paint();
  }
  const dx = () => (sx == null ? 0 : sx - sv);
  function ponSueltos() { if (suelto) { G.remove(suelto); view.disposeTree(suelto); suelto = null; } const L = S.filter((s) => s.libre); if (!L.length) return; const K = molde(); for (const s of L) dibujaServo(K, s.sv ? corrido(s.sv, s.x + dx() - s.sv.x) : marcoDe(s, s.x + dx())); suelto = new THREE.Group(); K.malla(suelto); G.add(suelto); }
  /* los letreros: se crean una vez y luego sólo cambian de sitio (el visor lee `pos`) */
  function letreros() {
    et = { bat: [0, 0, 0], ahi: [0, 0, 0] }; const d = C.d(), L = [{ html: 'Batería', cls: 'eq-l bat', pos: et.bat }, { html: 'Va aquí', cls: 'eq-l eq-k', pos: et.ahi }]; if (N.lead) L.push({ html: 'Plomo', cls: 'eq-l pb', pos: [B.leadX, Y0, zBat(d, B.leadX) - 45] }); if (B.esc && Math.abs(B.esc.x - best) > 0.11 * +d.wing.span) L.push({ html: B.esc.n > 1 ? 'Variadores' : 'Variador', cls: 'eq-l pb', pos: [B.esc.x, 0, zBat(d, B.esc.x) - dim.H / 2 - 45] }); view.setLabelSet('equipo', L);
  }
  const iman = (v, ref) => (Math.abs(v - ref) < Math.max(3, 0.006 * +C.d().wing.span) ? ref : v), n5 = (v) => 5 * Math.round((v - 0.2) / 5), g5 = (v) => (v < 10 ? Math.max(1, Math.round(v)) : 5 * Math.round(v / 5));
  const fuera = () => ({ b: Math.abs(x - best) > 1, s: s0 != null && Math.abs(sx - s0) > 1 });
  function pinta3() {
    if (!bat) return; const d = C.d(), cg = N.cg(x), j = juzga(B, cg), f = fuera(); bat.position.set(x, Y0, zBat(d, x)); hueco.visible = f.b; if (hueco2) hueco2.visible = f.s; if (carril) carril.visible = !!drag && drag.k === 'bat' || f.b;
    cgs.position.x = cg; cgs.material = sello(j.lvl); const e = small.matches ? 0.05 : 0.036; cgs.scale.set(e, e, 1);
    // «Batería» va encima de ella, salvo que ahí esté la señal del CG
    const chico = small.matches; et.bat.splice(0, 3, x, Y0, bat.position.z + (chico ? -dim.H / 2 : Math.abs(x - cg) < 0.11 * +d.wing.span ? -0.05 * +d.wing.span - dim.H / 2 : dim.H / 2 + 14)); const q = que === 'sv' && f.s || !f.b ? hueco2 || hueco : hueco; et.ahi.splice(0, 3, q.position.x, Y0, q.position.z + (chico ? -dim.H / 2 : -dim.H / 2 - 6));
    const c = root.classList; c.toggle('eq-ahi', q.visible); c.toggle('eq-mano', !!drag); view.req();
  }

  // ================================================================ 3 · la balanza
  const dock = document.createElement('section'); dock.id = 'equipo'; dock.setAttribute('aria-label', 'Equilibrio'); root.append(dock);
  const voz = document.createElement('p'); voz.className = 'vh'; voz.setAttribute('role', 'status'); document.body.append(voz);
  const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = new URL('./equipo.css?v=1', import.meta.url).href; document.head.append(css);
  /* el paso «Antes de volar» de Simple ya dice los gramos: aquí, sólo que lo pide */
  let ojo = null; const dicho = () => { const e = $('#simple'); if (e && !ojo) (ojo = new MutationObserver(() => { if (B && !drag && !mano) nums(); })).observe(e, { childList: true }); return simple() && !!e && !!$('[data-plomo]', e); };
  const abierta = () => open ?? (!small.matches && simple() && root.clientWidth >= 840), esSv = () => que === 'sv' && TS.length > 0, L0 = () => (esSv() ? [TS, s0] : [T, best]);
  const lim = () => { const [Z, r] = L0(), a = Math.min(Z[0][0], r), b = Math.max(Z[Z.length - 1][1], r); return [a, b - a < 20 ? a + 20 : b]; }, pct = (v, L) => ((v - L[0]) / (L[1] - L[0]) * 100).toFixed(1);
  const QUE = 'Equilibrio', punto = { ok: ic('listo', 's'), casi: ic('aviso'), mal: ic('cerrar', 's') };
  /* cómo queda el CG: se lee junto a la barra */
  const estado = () => {
    if (B.cabe === false) return ['adelante', 'No cabe la batería', 'muy grande'];
    const j = juzga(B, N.cg(x)), mm = Math.max(1, Math.round(j.mm)); return j.lvl === 'atras' ? ['atras', 'Cae de cola', `${mm} mm atrás`] : j.lvl === 'adelante' ? ['adelante', 'Cae de morro', `${mm} mm adelante`]
      : F.g ? ['plomo', 'Pide plomo', `≈ ${F.g} g en ${F.cola ? 'la cola' : 'el morro'}`] : ['ok', 'Equilibrado', 'aprox.'];
  };
  const tapa = () => { document.body.classList.toggle('eq-open', !dock.hidden && !dock.classList.contains('off') && abierta() && !!B); if (lado() !== lado.v || Math.abs(baja() - lado.t) > 6) view.setInsets({ right: lado.otros || 0 }); };
  /* computador: con la tarjeta abierta el avión se corre un poco a la izquierda, para que no le tape la cola (manda el panel que pida más sitio: Partes, la tarjeta de una pieza) */
  const lado = () => (!small.matches && ve && B && abierta() ? Math.round(Math.min(120, 0.12 * root.clientWidth)) : 0), corre = view.setInsets;
  /* y en una ventana estrecha también baja, al hueco que queda entre la tarjeta y «Cambiar partes»: si no, le tapaba el centro */
  const baja = () => { const w = root.clientWidth, f = clamp((900 - w) / 300, 0, 1); if (!f || !lado() || !dock.offsetHeight) return 0; const p = $('#parts'), r = root.getBoundingClientRect(), t = dock.getBoundingClientRect().bottom, s = p && p.offsetHeight ? Math.min(r.bottom, p.getBoundingClientRect().top) : r.bottom; return s - t < 170 ? 0 : Math.round(f * Math.max(0, (t + s - r.top - r.bottom) / 2)); };      // (si no queda hueco, con las partes desplegadas, no se mueve)
  view.setInsets = (o) => { lado.otros = +(o && o.right) || 0; lado.v = lado(); lado.t = baja(); corre({ ...o, right: Math.max(lado.otros, lado.v), top: lado.t }); }; lado.t = 0;
  /* al tocar un servo que no se mueve */
  const fijoTxt = () => (B0.wood ? 'En balsa, los servos van en su plano.' : 'Se mueven en «Servos».');
  function paint() {
    dock.hidden = !B && !wait; const casa = small.matches && B && abierta() ? document.body : root; if (dock.parentNode !== casa) casa.append(dock); tapa(); if (dock.hidden) return;
    if (!B) { dock.classList.remove('open'); dock.removeAttribute('data-lvl'); dock.innerHTML = `<p class="eq-w"><span class="spin sm"></span><span>${QUE}</span> <b>Calculando…</b></p>`; return; }
    const act = dock.contains(document.activeElement) ? ['.eq-h', '[type=range]', '[data-q=bat]', '[data-q=sv]', '[data-alt]', '[data-sv]', '.eq-ok', '[data-fx="0"]', '[data-fx="1"]'].find((q) => document.activeElement.matches(q)) : '';
    if (!TS.length) que = 'bat'; const o = abierta(), [Z, r] = L0(), L = lim(), sel = esSv(); dock.classList.toggle('open', o);
    dock.innerHTML = `<button type="button" class="eq-h" aria-expanded="${o}"${tip(ayudaT())}><i class="eq-d"></i><span class="eq-l1"><b class="eq-t"></b> <span class="eq-q">${QUE}</span></span>${ic(o ? 'abajo' : small.matches ? 'arriba' : 'derecha', 's')}</button>
      ${o ? `<div class="eq-b"><div class="eq-g" aria-hidden="true"><span class="z"></span><i class="m"></i></div><div class="eq-m"><small>Morro</small><span class="eq-s"></span><small>Cola</small></div>
      ${aviso ? `<div class="u-av info eq-av">${ic('servo')}<div>${aviso}</div>${B0.wood ? '' : '<button type="button" class="u-b u-l" data-sv>Servos</button>'}</div>` : ''}
      <div class="eq-r">${TS.length ? `<div class="u-seg" role="group" aria-label="Qué mover"><button type="button" data-q="bat" aria-pressed="${!sel}">Batería</button><button type="button" data-q="sv" aria-pressed="${sel}">Servos</button></div>` : `<span class="eq-n1">${ic('bateria')}<span>Batería</span></span>`}<div class="eq-c ${sel ? 'sv' : 'bat'}"><span class="t">${Z.map(([a, b]) => `<i style="left:${pct(a, L)}%;right:${100 - pct(b, L)}%"></i>`).join('')}<span class="eq-goal" style="left:${pct(r, L)}%"></span></span><input type="range" min="${L[0].toFixed(1)}" max="${L[1].toFixed(1)}" step="0.1" aria-label="${sel ? 'Mover los servos' : 'Mover la batería'}"></div></div>
      <div class="eq-f"><span class="eq-x"></span><button type="button" class="u-b u-l eq-ok">Mover</button>${B0.otra && !sel ? `<button type="button" class="u-b u-l" data-alt="${alt ? 0 : B0.otra.mAh}">${alt ? 'Volver' : 'Probarla'}</button>` : ''}</div>
      ${frase(F, B).nivel === 'ok' ? '' : F.avisos.slice(0, 2).map((c) => `<p class="eq-av2">${ic('aviso', 's')}<span>${esc(c.msg)}</span></p>`).join('')}<div class="eq-fx">${ayuda()}</div>
      <dl class="eq-num">${F.peso ? `<div><dt><span class="u-lab"${tip(suyos ? 'Con los pesos que pusiste en «Equilibrio».' : F.g ? 'El avión entero, con batería y plomo.' : 'El avión entero, con batería.')}>Peso</span></dt><dd style="margin-top:5px">≈ ${F.peso.toLocaleString('es-ES')} g</dd></div>` : ''}${F.vmin ? `<div><dt><span class="u-lab"${tip('Más lento, el ala deja de sostener el avión.')}>Velocidad mínima</span></dt><dd style="margin-top:5px">≈ ${F.vmin} km/h</dd></div>` : ''}</dl></div>` : ''}`;
    cuelga(); alto(); tapa(); nums(); luego(); if (act) { const e = $(act, dock); if (e && !e.hidden) e.focus({ preventScroll: true }); else if ($('.eq-c input', dock)) $('.eq-c input', dock).focus({ preventScroll: true }); }
  }
  /* la ayuda del título: cuánto fiarse y con qué se contó */
  const ayudaT = () => 'Estimado. Compruébalo con dos dedos bajo el ala. ' + (!B.esc ? '' : B.esc.n > 1 ? `Calculado con los variadores a ≈ ${n5(B.esc.x)} mm del morro.` : `Calculado con el variador a ≈ ${n5(B.esc.x)} mm del morro.`);
  /* si lo que falla es dónde están las cosas, el arreglo es la fila de arriba: ponerlas en su sitio */
  const mal = () => juzga(B, N.cg(x)).lvl !== 'ok' && B.cabe !== false;
  // ---- los arreglos: con otra batería (ya la propone equilibrio()) y, si no basta, cambiando una parte del avión
  const cuantos = () => (B0.otra ? 1 : 2), falta = () => { const v = frase(F, B); return v.nivel === 'mal' || v.nivel === 'casi' && !B0.otra ? v : null; };
  function ayuda() {
    const v = falta(), L = hallados.get(llave()); if (!v || alt || !seBusca(C.d(), suyos)) return '';
    if (!L) return (C.kind() === 'print3d' || quiere === llave() ? `<p class="eq-bu"><span class="spin sm"></span><span>Buscando arreglos…</span></p>` : `<button type="button" class="u-b u-l eq-pb" data-busca>Buscar arreglos</button>`);
    return (L.length ? L.slice(0, cuantos()).map((a, i) => `<div class="eq-fila">${ic(a.i)}<span>${esc(a.t)}<small>${esc(a.d)}</small></span><button type="button" class="u-b u-l" data-fx="${i}" aria-label="${esc(`Probar: ${a.t}`)}">Probarlo</button></div>`).join('') : B0.otra ? '' : '<p class="eq-n">Sin arreglo sencillo. Prueba otro tamaño.</p>');
  }
  const para = () => { clearTimeout(faena && faena.t); if (faena) faena.c.abort(); faena = null; };
  /* se busca con la tarjeta abierta y el avión quieto. Con impresora, solo; en foamboard y en balsa hay que rehacer planos: cuando la persona lo pide */
  function luego() {
    const k = llave(); if (faena && faena.k !== k) para(); if (faena || hallados.has(k) || !B || alt || !abierta() || ve === false || !falta() || !seBusca(C.d(), suyos) || C.kind() !== 'print3d' && quiere !== k) return;
    const yo = faena = { k, c: new AbortController(), t: 0 }, v = { ...falta(), g: F.g }; yo.t = setTimeout(async () => {
      let L = null; try { L = await busca(structuredClone(C.d()), F, v, C.kind(), C.getAf, yo.c.signal, cuantos()); } catch (e) { if (e.name !== 'AbortError') { console.warn('arreglos', e); L = []; } }
      if (faena !== yo) return; faena = null; if (!L || k !== llave()) return; if (hallados.size > 30) hallados.clear(); hallados.set(k, L); if (B && !drag && !mano) paint();
    }, 700);
  }
  /* aplicado: a la vista, cómo deshacerlo. Se quita solo si el avión vuelve a cambiar (deshacer entonces quitaría otra cosa) */
  let des = null; const quita = () => { if (des) { clearTimeout(des.t); des.e.remove(); des = null; } };
  function hecho(txt) {
    quita(); const T = $('#toasts'); if (!T) return; const e = document.createElement('div'); e.classList.add('toast', 'ok', 'eq-des'); e.setAttribute('role', 'status'); e.innerHTML = `<span>${esc(txt)}</span><button type="button" class="u-b u-t">Deshacer</button>`;
    const yo = des = { e, k: '', t: setTimeout(() => { if (des === yo) quita(); }, 9000) }; $('button', e).onclick = () => { quita(); window.plane.undo(); }; if (small.matches) cuelga(); else T.append(e); setTimeout(() => { yo.k = JSON.stringify(C.d()); }, 900);
  }
  const cuelga = () => { const b = small.matches && des && $('.eq-b', dock); if (b) b.prepend(des.e); };      // teléfono: dentro de la hoja; suelto acababa encima del avión
  const usa = (a) => { if (!a) return; para(); const T = $('#toasts'), n = new Set(T ? T.children : []); if (a.aplicar() === false) return; if (T) for (const e of [...T.children]) if (!n.has(e)) e.remove(); hecho(a.t); $('.eq-h', dock)?.focus({ preventScroll: true }); };      // (el aviso de siempre dice lo mismo sin el botón)
  const alto = () => { if (!(small.matches && abierta() && innerWidth < innerHeight)) { if (dock.style.maxHeight) dock.style.maxHeight = ''; return; } const h = innerHeight - root.getBoundingClientRect().bottom; dock.style.maxHeight = h > 200 ? `${Math.floor(h)}px` : ''; };      // teléfono: la hoja llega como mucho hasta el dibujo
  const desvio = () => { const v = esSv() ? sx - s0 : x - best; return Math.abs(v) <= 1 ? 0 : v; };
  /* qué hacer, no «cuánto está»: «229 mm más atrás» se leía como una orden, y era al revés */
  const lugar = () => { const v = desvio(), m = Math.round(Math.abs(v)); return !v ? (esSv() ? 'Los servos están en su sitio' : 'La batería está en su sitio') : esSv() ? (v > 0 ? `Muévelos ${m} mm hacia el morro` : `Muévelos ${m} mm hacia la cola`) : v > 0 ? `Muévela ${m} mm hacia el morro` : `Muévela ${m} mm hacia la cola`; };
  const otraTxt = () => (alt ? `Batería ${alt.cells}S ${alt.mAh} mAh` : `Sin plomo: ${B0.otra.cells}S ${B0.otra.mAh} mAh`);
  function nums() {
    if (!B || !$('.eq-t', dock)) return; const [k, t, s] = estado(), o = abierta(), w = B.cgMax - B.cgMin, p = clamp(50 + (N.cg(x) - (B.cgMin + B.cgMax) / 2) / w * 26, 3, 97);
    const v0 = ve2; ve2 = frase(F, B, juzga(B, N.cg(x))); const vz = dicho() ? frase(F, B, juzga(B, N.cg(x)), true) : ve2; dock.dataset.lvl = k; dock.dataset.ve = ve2.nivel; $('.eq-t', dock).textContent = o ? vz.larga : vz.corta; if (!v0 || v0.nivel !== ve2.nivel || !$('.eq-d svg', dock)) $('.eq-d', dock).innerHTML = punto[ve2.nivel];
    if ($('.eq-s', dock)) $('.eq-s', dock).textContent = B.cabe !== false && (k === 'atras' || k === 'adelante') ? s : '';      // (lo demás ya lo dice el título)
     if ($('.eq-fx', dock)) $('.eq-fx', dock).hidden = !!desvio() || !!mal(); const r = $('.eq-c input', dock); if (!r) return;
    $('.eq-g .m', dock).style.left = p + '%'; const tx = lugar(); r.value = esSv() ? sx : x; r.setAttribute('aria-valuetext', tx); const v = desvio(), a = $('[data-alt]', dock); $('.eq-x', dock).textContent = a && !v ? otraTxt() : v ? tx : ''; $('.eq-ok', dock).hidden = !v; if (a) a.hidden = !!v; $('.eq-f', dock).style.display = a || v ? '' : 'none';      // una sola fila: fuera de su sitio, cómo volver; en su sitio, la batería que ahorra el plomo
  }
  const di = () => { if (!B) return; const [, t, s] = estado(); voz.textContent = `${t} · ${s} · ${lugar()}`; };
  function guarda(ya) {
    clearTimeout(tk); tk = 0; const d = C.d(), l = { ...(d.balanceLab || {}) }, b = { ...(l.battery || {}) }, was = JSON.stringify(d.balanceLab || {}); delete b.x; delete b.alt;
    if (Math.abs(x - puesta) > 0.5) b.x = Math.round(x * 10) / 10; if (alt) b.alt = alt.mAh; if (Object.keys(b).length) l.battery = b; else delete l.battery;
    if (sx != null && Math.abs(sx - s0) > 0.5) l.servos = { x: Math.round(sx * 10) / 10 }; else if (sx != null) delete l.servos;
    const f = { ...d, balanceLab: l }; firmar(f, C.kind()); di(); if (JSON.stringify(f.balanceLab || {}) === was && !ya) { if (pend) later(); return; } if (f.balanceLab && Object.keys(f.balanceLab).length) d.balanceLab = f.balanceLab; else delete d.balanceLab; visto = JSON.stringify(lab()); C.commit(); C.changed();
  }
  /* q = 'bat' | 'sv'; libre: sin imán */
  const alDia = () => { if (bat && !drag && !mano && !tk && JSON.stringify(lab()) !== visto) build(); };      // recién deshecho algo, lo que hay en pantalla aún es lo de antes: moverla entonces volvía a guardar lo deshecho
  function mueve(v, fin, q = 'bat', libre = false) {
    alDia();
    if (!B || q === 'sv' && !TS.length) return; if (q === 'sv') { v = cerca(TS, v); sx = libre ? v : iman(v, s0); cuentas(); ponSueltos(); } else { v = cerca(T, v); x = libre ? v : iman(v, best); }
    pinta3(); nums(); if (fin) guarda();
  }
  const elige = (k) => { que = k; aviso = ''; paint(); pinta3(); };
  dock.addEventListener('click', (e) => {
    const en = (q) => e.target.closest(q), q = en('[data-q]'), a = en('[data-alt]');
    if (en('.eq-h')) { open = !abierta(); aviso = ''; pon(LS, open); paint(); pinta3(); $('.eq-h', dock).focus({ preventScroll: true }); } else if (q) { elige(q.dataset.q); $(`[data-q=${que}]`, dock).focus(); }
    else if (en('.eq-ok')) { $('.eq-c input', dock).focus({ preventScroll: true }); const s = esSv(); mueve(s ? s0 : best, true, s ? 'sv' : 'bat'); hecho(s ? 'Servos en su sitio' : 'Batería en su sitio'); } else if (en('[data-sv]')) { aviso = ''; paint(); window.plane.radio.open('place'); } else if (en('[data-fx]')) usa((hallados.get(llave()) || [])[+en('[data-fx]').dataset.fx]); else if (en('[data-busca]')) { quiere = llave(); paint(); }
    else if (a) { const d = C.d(), v = +a.dataset.alt, l = { ...lab() }; delete l.battery; if (v) l.battery = { alt: v }; d.balanceLab = l; firmar(d, C.kind()); build(); guarda(true); if (v) hecho(B0.otra ? `Batería ${B0.otra.cells}S ${v} mAh` : 'Batería cambiada'); }
  });
  /* con el teclado, de 5 en 5 mm y sin imán (con él no se podía salir del sitio bueno) */
  dock.addEventListener('keydown', (e) => { const k = { ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5, PageUp: 25, PageDown: -25 }[e.key]; if (e.target.type !== 'range') return; if (k) { e.preventDefault(); e.stopPropagation(); const q = esSv() ? 'sv' : 'bat'; mueve(paso(q === 'sv' ? TS : T, q === 'sv' ? sx : x, k), false, q, true); clearTimeout(tk); tk = setTimeout(() => guarda(), 500); } });
  dock.addEventListener('pointerdown', (e) => { if (e.target.type === 'range') { alDia(); mano = true; } }); for (const n of ['pointerup', 'pointercancel']) addEventListener(n, () => { if (mano) { mano = false; if (pend) later(); } });
  dock.addEventListener('input', (e) => mueve(+e.target.value, false, esSv() ? 'sv' : 'bat')); dock.addEventListener('change', (e) => { if (e.target.type === 'range') mueve(+e.target.value, true, esSv() ? 'sv' : 'bat'); });

  // ================================================================ 4 · arrastrar en el 3D: lo tocado corre por su recta (paralela a X) con la cámara de ahora
  const ray = new THREE.Raycaster(), nd = new THREE.Vector2(), P0 = new THREE.Vector3(); let R = null;
  const apunta = (e) => { R = cv.getBoundingClientRect(); nd.set((e.clientX - R.left) / R.width * 2 - 1, 1 - (e.clientY - R.top) / R.height * 2); ray.setFromCamera(nd, view.camera); };
  const px = (a) => { P0.set(...a).project(view.camera); return [(P0.x + 1) / 2 * R.width + R.left, (1 - P0.y) / 2 * R.height + R.top]; };
  /* qué hay bajo el puntero: se mide en la pantalla, para que con el dedo haya sitio (44 px) aunque el avión se vea pequeño */
  function toca(e) {
    if (!bat || !G.visible) return null; apunta(e); const dedo = e.pointerType !== 'mouse', esc = R.height / (2 * Math.tan(view.camera.fov * Math.PI / 360) * view.camera.position.distanceTo(bat.position)); let best2 = null;
    const mira = (k, a, b, r, min) => { const A = px(a), Q = px(b), ux = Q[0] - A[0], uy = Q[1] - A[1], t = clamp(((e.clientX - A[0]) * ux + (e.clientY - A[1]) * uy) / (ux * ux + uy * uy || 1), 0, 1), q = Math.hypot(e.clientX - A[0] - t * ux, e.clientY - A[1] - t * uy) / Math.max(min, r * esc); if (q <= 1 && (!best2 || q < best2.q - 0.15)) best2 = { k, q }; };
    const z = bat.position.z; for (const y of Y0 ? [Y0, -Y0] : [0]) mira('bat', [x - dim.L / 2, y, z], [x + dim.L / 2, y, z], dim.H / 2 + 5, dedo ? 22 : 9);
    if (TS.length) for (const y of Y0 ? [Y0, -Y0] : [0]) mira('sv', [sx - 13, y, zs], [sx + 13, y, zs], 20, dedo ? 20 : 9);
    for (const s of S) if (!s.libre) { const c = [s.x, s.y, s.z]; mira('fijo', c, c, 15, dedo ? 16 : 7); }
    return best2 && best2.k;
  }
  const sobre = (k) => { const p = k === 'sv' ? [sx, 0, zs] : bat.position.toArray(), r = ray.ray, w = r.origin.clone().sub(P0.set(...p)), b = r.direction.x, q = 1 - b * b; return q < 0.02 ? null : p[0] + (w.x - b * w.dot(r.direction)) / q; };        // punto de su recta más cercano al rayo
  let vuelve = false;                                                                      // el toque que se devuelve a la cámara no es nuestro
  // se escucha en el visor, antes que el lienzo: si no, en Avanzado se llevaba el toque la pieza de debajo (partTools.js)
  root.addEventListener('pointerdown', (e) => {
    if (vuelve || e.target !== cv) return;
    if (drag && e.pointerId !== drag.id) {                                                 // segundo dedo: era para la cámara. Todo vuelve a donde estaba y los dos dedos son suyos
      const g = drag; drag = null; root.classList.remove('eq-drag'); mueve(g.x0, false, g.k === 'sv' ? 'sv' : 'bat', true); vuelve = true;
      try { cv.dispatchEvent(new PointerEvent('pointerdown', { pointerId: g.id, pointerType: g.tipo, clientX: g.cx, clientY: g.cy, button: 0, buttons: 1, isPrimary: true, bubbles: false })); } finally { vuelve = false; } if (pend) later(); return;
    }
    if (e.button || !e.isPrimary) return; alDia(); const k = toca(e); if (!k) return; const s = k === 'fijo' ? 0 : sobre(k); e.stopImmediatePropagation(); e.preventDefault();
    drag = { id: e.pointerId, tipo: e.pointerType, k, x0: k === 'sv' ? sx : x, off: s == null ? null : (k === 'sv' ? sx : x) - s, px: e.clientX, py: e.clientY, cx: e.clientX, cy: e.clientY, va: false }; cv.setPointerCapture(e.pointerId); root.classList.add('eq-drag');
    if (k !== 'fijo' && que !== k) elige(k); else pinta3();
  }, true);
  root.addEventListener('pointermove', (e) => {
    if (e.target !== cv) return; if (!drag) { if (!e.buttons && e.pointerType === 'mouse') { const k = toca(e); cv.classList.toggle('eq-grab', k === 'bat' || k === 'sv'); cv.classList.toggle('eq-toca', k === 'fijo'); } return; }
    if (e.pointerId !== drag.id) return; e.stopImmediatePropagation(); drag.cx = e.clientX; drag.cy = e.clientY; if (!drag.va && Math.hypot(e.clientX - drag.px, e.clientY - drag.py) < (drag.tipo === 'mouse' ? 3 : 7)) return; drag.va = true;
    if (drag.k === 'fijo' || drag.off == null) return; apunta(e); const s = sobre(drag.k); if (s != null) mueve(s + drag.off, false, drag.k);
  }, true);
  const suelta = (e) => {
    if (!drag || e.pointerId !== drag.id) return; e.stopImmediatePropagation(); const g = drag; drag = null; root.classList.remove('eq-drag');
    if (e.type === 'pointercancel') { mueve(g.x0, false, g.k === 'sv' ? 'sv' : 'bat', true); if (pend) later(); return; }
    if (g.va) { pinta3(); if (g.k !== 'fijo') guarda(); return; }
    aviso = g.k === 'fijo' ? fijoTxt() : ''; open = true; paint(); pinta3(); if (aviso) voz.textContent = aviso; if (pend) later();        // un toque sin mover: abre la balanza con lo tocado
  };
  for (const n of ['pointerup', 'pointercancel']) root.addEventListener(n, suelta, true);

  // ================================================================ 5 · cuándo se ve
  const marcas = $('#v-marks'); if (marcas) marcas.dataset.tip = 'Muestra la batería, los servos y dónde se equilibra el avión';
  const toca3 = () => { const b = document.body.classList; return on && (simple() || !marcas || marcas.classList.contains('on')) && !['radio-on', 'fold-on', 'trace-on'].some((k) => b.contains(k)) && !view.printMode && !view.exploded && !root.classList.contains('plans-on') && !root.classList.contains('cutting'); };
  let ve = null, sube = 0;
  /* teléfono: la imagen sube lo que mide la pastilla, para que no tape el morro ni la punta del ala */
  const hueco4 = (ok) => { if (document.body.classList.contains('radio-on')) { sube = 0; return; } const b = ok && small.matches ? (foamy() && !simple() ? 74 : root.clientHeight < 200 ? 48 : 30) : 0; if (b !== sube) { sube = b; view.setInsets({ right: 0, bottom: b }); } };
  function visible() { const ok = toca3(); hueco4(ok); ve = ok; G.visible = ok; delete G.userData.vmWas; dock.classList.toggle('off', !ok); for (const e of document.querySelectorAll('[data-sin-tarjeta]')) e.hidden = ok; root.classList.toggle('eq-on', ok); if (!ok) para(); else if (B) luego(); for (const m of view.G.markers.children) if (m.userData.eq || m.name === 'lab-battery') m.visible = !ok; tapa(); view.labelSetVisible('equipo', ok); view.req(); }
  view.on('frame', () => { if (toca3() !== ve || G.visible !== ve) visible(); });
  const pon0 = view.setMarkers; view.setMarkers = (m) => { pon0(m); visible(); if (bat && !drag && !mano && !tk && JSON.stringify(lab()) !== visto) { visto = JSON.stringify(lab()); x = movidos(C.d(), C.kind()).bat ?? puesta; pinta3(); nums(); later(); } };        // («Equilibrio» también la mueve)
  let t = 0; function later() { clearTimeout(t); t = setTimeout(() => { if (drag || mano || tk) { pend = true; return; } build(); visible(); }, 60); }
  document.addEventListener('m3d:balance', later); for (const n of ['pieces', 'show', 'alt']) view.on(n, later); view.on('explode', visible); for (const e of [document.body, H, root, marcas]) if (e) new MutationObserver(() => { if (toca3() !== ve) visible(); }).observe(e, { attributes: true, attributeFilter: ['class'] });
  let modo = simple(); new MutationObserver(() => { if (modo !== simple()) { modo = simple(); paint(); hueco4(ve); } }).observe(H, { attributes: true, attributeFilter: ['class'] }); small.addEventListener('change', () => { paint(); pinta3(); hueco4(ve); }); new ResizeObserver(alto).observe(root); later();
  /* para «Equilibrio»: por dónde cabe la batería ahora mismo, y la firma del avión para el que se movió */
  const cabe = () => { B0 = C.balance(); if (!B0 || B0.wait || !B0.E) return null; if (B0.wood) B0 = conMedidas(C.d(), B0); radio = !B0.wood && conRadio(); return tramos(C.d(), B0, ops()); };
  const partes = () => { const o = {}; for (const [g, x, k] of (B0 && B0.parts) || []) (o[k] ||= []).push([g, x]); return o; };      // (para las pruebas)
  return { build, mueve, partes, cabe, firma: () => firmar(C.d(), C.kind()), show: (v) => { on = v; visible(); }, servos: () => S, _G: G, _view: () => view, _cam: () => view.camera.position.toArray(), _px: (k) => { R = cv.getBoundingClientRect(); return px(k === 'sv' ? [sx, 0, zs] : k === 'bat' ? bat.position.toArray() : [S[k].x, S[k].y, S[k].z]); },
    state: () => ({ x, best, sx, s0, TS, tramos: T, alt, que, aviso, open: abierta(), visible: ve, lvl: B && juzga(B, N.cg(x)).lvl, estado: B && estado(), lead: N && N.lead, dice: B && ve2 && { ...ve2, g: F.g, peso: F.peso, vmin: F.vmin, avisos: F.avisos.length }, arreglos: B ? (hallados.get(llave()) || []).map(({ t, d, g, nivel }) => ({ t, d, g, nivel })) : [], busca: !!faena, cg: N && N.cg(x), n: S.length, radio, mallas: G.children.length, calls: view.renderer.info.render.calls }) };
}
