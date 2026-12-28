// Taller de aviones RC — «🎮 Servos y mandos»: poner los servos (Colocación), cablearlos (Cableado) y moverlo todo (Prueba), en la vista
// previa, en las piezas reales y en el avión de foamboard. Los cálculos vienen de POST /api/plane/radio/{auto,check}
// (docs/avion/specs/interfaz_radio.md); el movimiento se calcula aquí con linkgeo.js, sin rehacer ninguna geometría: sólo se cambian
// la posición y el giro de cada malla. Al salir, todo vuelve a neutro.
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { THREE } from './view3d.js?v=6';
import * as LG from './linkgeo.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { createSticks, NEUTRAL } from './sticks.js?v=1';
import { $, $$, esc, fmt, toast, status, errText, lsGet, lsSet } from './ui.js?v=1';
import { propellers, stats as calcStats, isFW } from './geom.js?v=3';
import { propMesh } from './bodygeo.js?v=1';
import { puestos } from './equipo_servos.js?v=1';
import { xcDe, xcEnMando } from './mandos.js?v=1';
import { twinY } from './twin.js?v=1';
import { htmlPose, deBalsa, guardaPose } from './servopose.js?v=1';

const V = (p) => new THREE.Vector3(p[0], p[1], p[2]);
const clone = (o) => JSON.parse(JSON.stringify(o));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const CTRL_GROUPS = new Set(['aileron', 'elevator', 'rudder', 'elevon', 'flap', 'flaperon', 'spoiler']);
export const CH_COLORS = ['#ff9f43', '#4fb3ff', '#ffd54a', '#7bd88f', '#c792ff', '#ff7aa8', '#5fe0d0', '#e0a37a', '#9fb4ff', '#d4e157', '#ff8a65', '#80cbc4'];
const chColor = (n) => CH_COLORS[(n - 1 + CH_COLORS.length) % CH_COLORS.length];
const LS_TAB = 'mech3d.plane.radio.tab';
const TABS = [['place', 'lugar', 'Colocación'], ['wire', 'enchufe', 'Cableado'], ['test', 'mandos', 'Prueba']];
/* textos: build/pendientes/textos/guia.md. Un nombre con su ayuda, que sólo sale al pedirla (tips.js) */
const lab = (t, ayuda) => (ayuda ? `<button type="button" class="u-lab"${tip(ayuda)}>${t}</button>` : t);
/* «Alerón derecho del ala inferior» (servidor) → «Alerón inferior derecho» */
const ADJ = { inferior: 'inferior', abajo: 'inferior', superior: 'superior', arriba: 'superior', media: 'medio', trasera: 'trasero' };
const corto = (t) => String(t).replace(/ (derecho|izquierdo)(?: del| ·) ala (?:de )?(inferior|superior|media|trasera|abajo|arriba)/g, (_, l, a) => ` ${ADJ[a]} ${l}`);

let CAT = null;                                                     // servos.json (la misma tabla que usa el servidor)
const catalog = async () => { if (!CAT) { const r = await fetch(new URL('./data/servos.json', import.meta.url)); if (!r.ok) throw new Error('no se pudo leer la tabla de servos'); CAT = await r.json(); } return CAT; };

// ================================================================== dibujo 3D de servos, brazos, varillas y cuernos
const MAT = {};
function mat(name, color, o = {}) {
  if (!MAT[name]) MAT[name] = new THREE.MeshStandardMaterial({ color, roughness: 0.45, metalness: 0, envMapIntensity: 0.9, side: THREE.DoubleSide, ...o });
  return MAT[name];
}
const M = {
  body: () => mat('body', 0x2c6fd1), ear: () => mat('ear', 0x2459a8), gear: () => mat('gear', 0xd9dee6, { metalness: 0.4 }), arm: () => mat('arm', 0xf7f8fa), hole: () => mat('hole', 0x20242b), used: () => mat('used', 0xff8f3a),
  sel: () => mat('sel', 0xffa531, { emissive: 0x7a3c00 }), bad: () => mat('bad', 0xe5534b, { emissive: 0x4a0d08 }), wire: () => mat('wire', 0xdfe5ec, { metalness: 0.75, roughness: 0.28 }), carbon: () => mat('carbon', 0x30343b, { roughness: 0.3 }),
  horn: () => mat('horn', 0xffc94a), clip: () => mat('clip', 0xe5534b), batt: () => mat('batt', 0xf0b429), esc: () => mat('esc', 0x46515f), rx: () => mat('rx', 0x39424e), prop: () => mat('prop', 0x2a2d33), hot: () => mat('hot', 0xff4d5e, { emissive: 0x5a0b12 }),
};
// lo que queda tapado por el ala o el fuselaje se ve en suave (segunda pasada sin profundidad)
const ghostOf = (m) => m.userData.ghost || (m.userData.ghost = new THREE.MeshBasicMaterial({ color: m === MAT.arm ? 0x51617a : m.color, transparent: true, opacity: m === MAT.sel ? 0.8 : m === MAT.arm ? 0.6 : 0.45, depthTest: false, depthWrite: false, side: THREE.FrontSide }));
function part(geo, m, parent, ghost = true) {
  const o = new THREE.Mesh(geo, m);
  parent.add(o);
  if (ghost) { const g = new THREE.Mesh(geo, ghostOf(m)); g.renderOrder = 4; g.raycast = () => {}; o.add(g); o.userData.g = g; }
  return o;
}
const recolor = (o, m) => { o.material = m; if (o.userData.g) o.userData.g.material = ghostOf(m); };
const box = (l, w, h) => new THREE.BoxGeometry(l, w, h);
function basis(o, x, y, z) { const m = new THREE.Matrix4().makeBasis(V(x), V(y), V(z)); m.setPosition(o[0], o[1], o[2]); return m; }
function put(g, m) { m.decompose(g.position, g.quaternion, g.scale); return g; }
const Z = new THREE.Vector3(0, 0, 1);

function servoMesh(s) {
  const F = s.frame, B = F.box, g = put(new THREE.Group(), basis(F.o, F.u, F.v, F.w)), k = s.ok === false ? M.bad() : M.body();
  g.userData.body = [part(box(B.L, B.W, B.H).translate(0, 0, B.H / 2), k, g)];
  g.userData.body.push(part(box(B.ears, B.W, B.ear_t).translate(0, 0, B.ear_z + B.ear_t / 2), M.ear(), g));
  part(new THREE.CylinderGeometry(B.W * 0.46, B.W * 0.46, B.shaft_h * 0.62, 24).rotateX(Math.PI / 2).translate(B.shaft_off, 0, B.H + B.shaft_h * 0.31), k, g);
  part(new THREE.CylinderGeometry(B.W * 0.2, B.W * 0.2, B.shaft_h, 16).rotateX(Math.PI / 2).translate(B.shaft_off, 0, B.H + B.shaft_h / 2), M.gear(), g);
  const hit = new THREE.Mesh(box(B.ears + 8, B.W + 12, B.H + B.shaft_h + 8).translate(0, 0, (B.H + B.shaft_h) / 2), new THREE.MeshBasicMaterial({ visible: false }));
  hit.userData.servo = s.id; g.add(hit); g.userData.hit = hit;
  return g;
}
// brazo dibujado en neutro sobre el eje x local (hacia el agujero usado), z = eje del servo
function armMesh(s, l) {
  const F = s.frame, B = F.box, hs = s.holes || [8, 10, 12], top = Math.max(...hs, s.arm.len) + B.arm_w * 0.55, w0 = B.arm_w * 0.95, w1 = B.arm_w * 0.5;
  const g = new THREE.Group(), sh = new THREE.Shape();
  sh.absarc(0, 0, w0, Math.PI / 2, Math.PI * 1.5, false); sh.lineTo(top - w1, -w1); sh.absarc(top - w1, 0, w1, -Math.PI / 2, Math.PI / 2, false); sh.lineTo(0, w0);
  g.userData.arm = part(new THREE.ExtrudeGeometry(sh, { depth: B.arm_t, bevelEnabled: false, curveSegments: 10 }).translate(0, 0, -B.arm_t / 2), M.arm(), g);
  for (const h of hs) part(new THREE.CylinderGeometry(0.75, 0.75, B.arm_t + 0.3, 10).rotateX(Math.PI / 2).translate(h, 0, 0), Math.abs(h - s.arm.len) < 0.6 ? M.used() : M.hole(), g, false);
  part(new THREE.CylinderGeometry(1.7, 1.7, B.arm_t + 1.4, 14).rotateX(Math.PI / 2), M.gear(), g, false);
  const ax = F.shaft.axis, u = l && l.geo ? l.geo.arm.u : armDir(s);
  g.userData.q0 = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(V(u), V(LG.cross(ax, u)), V(ax)));
  g.userData.ax = V(ax); g.position.copy(V(F.shaft.o)); g.quaternion.copy(g.userData.q0);
  return g;
}
const armDir = (s) => { if (s.pose === 'flat') return [0, 0, -1]; const F = s.frame, side = s.arm.side < 0 ? -1 : 1; return s.mount === 'fuselage' ? (Math.abs(F.w[2]) > 0.5 ? F.v.map((x) => x * side * (F.v[1] > 0 ? 1 : -1)) : [0, 0, side]) : F.u.map((x) => x * side); };
function rodMesh(l) {
  const d = Math.max(+l.rod.d || 1.5, l.rod.kind === 'pull' ? 0.8 : 1.1), g = new THREE.Group(), m = l.rod.kind === 'carbon' ? M.carbon() : M.wire(), L = l.geo.len;
  g.userData.rod = part(new THREE.CylinderGeometry(d / 2, d / 2, L, 10).rotateX(Math.PI / 2).translate(0, 0, L / 2), m, g);
  for (const z of [0, L]) part(new THREE.SphereGeometry(d * 0.5 + 0.9, 12, 8).translate(0, 0, z), M.wire(), g);
  if (L > 34) part(box(3.4, 3.4, 13).translate(0, 0, L - 8.5), M.clip(), g);           // pinza regulable en el lado del cuerno
  g.userData.m = m;
  return g;
}
// cuerno en el marco (x = cuerda, y = hacia el agujero, z = envergadura), con la base sobre la piel
function hornMesh(l) {
  const H = l.horn, f = H.frame, g = new THREE.Group(), xo = +H.x_off || 0, base = Math.max(0.5, Math.min(...H.holes) - 5.5), top = Math.max(...H.holes) + 2.8;
  const sh = new THREE.Shape([[xo - 3, base], [xo + 15, base], [xo + 12, base + 1.6], [xo + 2.7, top - 1.5], [xo + 1.2, top], [xo - 1.2, top], [xo - 2.7, top - 1.5]].map((p) => new THREE.Vector2(...p)));
  g.userData.horn = part(new THREE.ExtrudeGeometry(sh, { depth: 1.8, bevelEnabled: false }).translate(0, 0, -0.9), M.horn(), g);
  part(box(19, 1.4, 9).translate(xo + 6, base, 0), M.horn(), g);
  H.holes.forEach((h) => part(new THREE.CylinderGeometry(0.8, 0.8, 2.3, 10).rotateX(Math.PI / 2).translate(xo, h, 0), Math.abs(h - H.h) < 0.6 ? M.used() : M.hole(), g, false));
  put(g, basis(f.o, f.x, f.n, LG.cross(f.x, f.n)));
  g.updateMatrix(); g.userData.p0 = g.position.clone(); g.userData.q0 = g.quaternion.clone();
  return g;
}

// flecha curva alrededor de un eje: arco simétrico respecto a `mid`; girarla media vuelta sobre `mid` le cambia el sentido
function arcArrow(color, R, half, axis, mid) {
  const g = new THREE.Group(), m = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.95, depthTest: false, toneMapped: false }), r = R * 0.028 + 1.2;
  const a = new THREE.Mesh(new THREE.TorusGeometry(R, r, 10, 48, 2 * half).rotateZ(-half), m); a.renderOrder = 9;
  const c = new THREE.Mesh(new THREE.ConeGeometry(r * 3.1, r * 7.5, 20), m); c.position.set(R * Math.cos(half), R * Math.sin(half), 0); c.rotation.z = half + 0.05; c.renderOrder = 9;
  g.add(a, c); for (const o of [a, c]) o.raycast = () => {};
  // local: x = mid, z = axis (el arco avanza con la mano derecha sobre axis)
  const q = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(V(mid), V(LG.cross(axis, mid)), V(axis))), flip = q.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI));
  g.userData = { q: [q, flip], m, color };
  g.visible = false;
  return g;
}

// ================================================================== página
/* C = {view, d(), getAf, body(d) → diseño para el servidor, commit(), update(), setExplode(on), setCut(on), pieces(), isReal(), hasReal(), setReal(on), plane()} */
export function initRadio(C) {
  const { view } = C, root = view.el;
  let plans0 = false, open = false, tab = lsGet(LS_TAB, 'place'), res = null, resKey = '', sim = null, busy = 0, err = '', ctl = null, checkT = 0, sel = null, notes = [];
  let mira = null, maderas = null, rehace = false;                   // mira: la postura tocada que no cabe; maderas: lo último que dijo el plano de balsa; rehace: se está rehaciendo
  let rig = null, bound = null, ang = {}, sims = null, last = { ail: NaN }, dirtyPose = true, view0 = null, raf = 0, tPrev = 0;
  let test = null, guide = null, moveSay = '', perf = { n: 0, sum: 0, max: 0 }, propA = 0, showCable = true;
  const calm = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  const kind = () => { const d = C.d(); return d.build && d.build.method === 'foamboard' ? 'foamboard' : 'print3d'; };
  const wood = () => { const p = C.plane(); return !!(p.method && p.method() === 'balsa'); };
  const radioOf = () => { const r = C.d().radio; return r && r.on !== false ? r : null; };
  const keyOf = () => { const { name, balanceLab: _b, assist: _a, paint: _p, ...rest } = C.d(); return kind() + JSON.stringify(rest); };

  // ---------------------------------------------------------------- armazón
  const btn = document.createElement('button');
  btn.type = 'button'; btn.id = 'radio-open'; btn.className = 'radio-open';
  btn.innerHTML = `<span class="ri">${ic('servo')}</span><span><b>Servos y mandos</b><small></small></span><span class="rch">${ic('derecha', 's')}</span>`;
  $('#steps').after(btn);
  const panel = document.createElement('div');
  panel.id = 'radio-panel'; panel.hidden = true;
  btn.after(panel);
  const layer = document.createElement('div');                       // capa sobre el visor: gira la cámara y agarra servos (el resto del visor no se entera)
  layer.id = 'radio-hit'; layer.hidden = true; layer.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); };
  const dock = document.createElement('div'); dock.id = 'radio-dock'; dock.hidden = true;
  const cams = document.createElement('div'); cams.id = 'radio-cams'; cams.className = 'u-flota'; cams.setAttribute('role', 'group'); cams.setAttribute('aria-label', 'Vista'); cams.hidden = true;
  cams.innerHTML = `<button type="button" data-cam="pilot"${tip('Como lo ve el piloto: desde atrás', { n: 'Atrás' })}>${ic('frente')}</button><button type="button" data-cam="iso"${tip('En perspectiva', { n: 'Vista libre' })}>${ic('iso')}</button><button type="button" data-cam="below"${tip('Desde abajo: se ven los servos del ala', { n: 'Abajo' })}>${ic('avion')}</button><button type="button" data-cam="side"${tip('', { n: 'De lado' })}>${ic('lado')}</button><button type="button" data-cam="sel"${tip('Acerca la vista al servo elegido', { n: 'Servo de cerca' })}>${ic('acercar')}</button>`;
  root.append(layer, dock, cams);
  const orbit = new OrbitControls(view.camera, layer);
  orbit.target = view.orbit.target; orbit.enabled = false; orbit.enableDamping = true; orbit.dampingFactor = 0.12; orbit.zoomToCursor = true; orbit.screenSpacePanning = true; orbit.minDistance = 30; orbit.maxDistance = 12000;
  orbit.addEventListener('change', () => view.req()); orbit.addEventListener('start', () => view.cancelFlight());
  const G = new THREE.Group(); G.name = 'radio'; G.visible = false; view.scene.add(G);
  const GR = new THREE.Group(), GZ = new THREE.Group(), GA = new THREE.Group(), GP = new THREE.Group(); G.add(GR, GZ, GA, GP);

  // ---------------------------------------------------------------- servidor
  async function post(url, d, signal) {
    const r = await fetch(`${url}?kind=${kind()}&zones=true`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(C.body(d)), signal });
    if (!r.ok) { const e = new Error(await errText(r)); e.status = r.status; throw e; }
    return r.json();
  }
  // diseño con el bloque radio (vacío si aún no hay servos: así se saben los mandos y sus bisagras)
  const withRadio = (rd) => ({ ...C.d(), radio: rd || radioOf() || { on: true, servos: [], links: [] } });
  let waiters = [];
  /* balsa: no se pregunta nada, los servos ya vienen con el plano (summary.servos). Sin plano todavía, se espera */
  function deMadera() {
    const L = C.maderas(); if (!L) { if (!res || !rehace) { rehace = !!res; renderPanel(); } return; } if (L === maderas && res && !rehace) return; maderas = L;
    rehace = false; resKey = ''; err = ''; res = deBalsa(L, CAT, C.d()); sim = { orphans: [] }; sims = null; if (sel && !res.servos.some((s) => s.id === sel)) sel = null;
    buildRig(); renderPanel(); renderDock(); labels();
  }
  function check(now = false) {
    if (wood()) { deMadera(); return; }
    clearTimeout(checkT);
    const key = keyOf();
    if (res && resKey === key && !busy) { settle(); return; }
    checkT = setTimeout(() => runCheck(key), now ? 0 : 180);
  }
  const settle = () => { const w = waiters; waiters = []; for (const f of w) f(res); };
  async function runCheck(key) {
    if (ctl) ctl.abort();
    const my = ctl = new AbortController(); busy++; paintBusy();
    try {
      const j = await post('/api/plane/radio/check', withRadio(), my.signal);
      if (ctl !== my || key !== keyOf()) return;                     // llegó tarde: el avión ya es otro (finally vuelve a preguntar)
      err = ''; accept(j, key);
    } catch (e) {
      if (e.name === 'AbortError' || ctl !== my) return;
      err = e.status === 404 || e.status === 405 ? 'Servidor sin actualizar: reinicia Mech3D.' : `No se pudieron calcular los servos: ${e.message}`;
      resKey = key; if (!res) renderPanel(); else renderPanel();
    } finally { busy--; paintBusy(); if (ctl === my) { ctl = null; if (resKey === keyOf()) settle(); else if (!autoP) { if (open || waiters.length) check(true); else later(); } } }
  }
  // con el panel cerrado: pesos y avisos al día sin prisa, para el equilibrio y el botón
  function later() { clearTimeout(checkT); const r = wood() ? null : radioOf(); if (r && r.servos && r.servos.length && resKey !== keyOf()) checkT = setTimeout(() => { if (!open && !autoP) { catalog().catch(() => {}); runCheck(keyOf()); } }, 1200); }
  // [[g, x], …] de servos, varillas y cuernos en su sitio (null = sin servos): lo usan «Equilibrio» y «Datos de vuelo»
  function masses() {
    const r = radioOf(); if (!r || !r.servos || !r.servos.length) return null;
    if (res && res.masses && resKey === keyOf()) return Object.assign(res.masses.map((m) => [m.g, m.x]), { puestos: puestos(res.servos) });
    const L = r.servos.filter((s) => s.pos).map((s) => [(CAT && CAT.types[s.type] || {}).g || 11, s.pos.x]); return L.length ? L : null;
  }
  function stopCheck() { clearTimeout(checkT); if (ctl) { ctl.abort(); ctl = null; } }
  function accept(j, key) {
    res = j; resKey = key; sim = LG.createSim(j); sims = null; dirtyPose = true;
    if (sel && !j.servos.some((s) => s.id === sel)) sel = null;
    if (key && C.balance) C.balance();
    if (!open) { paintBtn(); return; }                                 // el dibujo se hace al abrir
    buildRig(); bind(true); sticksHas(); renderPanel(); renderDock(); labels();
    if (sel && tab === 'place' && !drag) showZone(sel);
  }
  const settled = async () => { while (autoP) await autoP.catch(() => {}); return checked(); };
  const checked = () => new Promise((ok) => { if (res && resKey === keyOf() && !busy) ok(res); else { waiters.push(ok); if (open) check(true); else runCheck(keyOf()); } });
  let autoP = null, solos = false;      // solos: se están poniendo al abrir, sin que nadie pulsara nada
  const auto = () => autoP || (autoP = autoNow().finally(() => { autoP = null; }));
  async function autoNow() {
    busy++; paintBusy();
    try {
      let j, k0;
      stopCheck();                                                     // (una comprobación anterior, del avión sin servos, ya no sirve)
      for (let n = 0; n < 4; n++) { k0 = keyOf(); j = await post('/api/plane/radio/auto', { ...C.d() }); if (keyOf() === k0) break; }   // si mientras tanto cambió el avión, se vuelven a poner para el nuevo
      if (keyOf() !== k0) throw new Error('el avión está cambiando; prueba otra vez cuando termines');
      stopCheck(); C.d().radio = j.radio; notes = j.notes || []; err = '';
      sel = null; C.commit(); C.update();
      if (open && j.check) accept(j.check, '');                       // se ve ya; las zonas para arrastrar llegan con la comprobación
      if (open) check(true);
      const n = j.radio.servos.length;
      if (n && solos) { /* lo dice el panel */ } else if (n) toast(`${n} ${n === 1 ? 'servo puesto' : 'servos puestos'}`, 'ok');
      else toast(notes[0] || 'Avión sin mandos. Añade alerones o timones.', 'warn');
      return j.radio;
    } catch (e) { toast('No se pudieron poner los servos: ' + e.message, 'err', 9000); if (open) check(true); throw e; } finally { busy--; paintBusy(); paintBtn(); }
  }

  // ---------------------------------------------------------------- cambios en el bloque radio
  const merge = (o, p) => { for (const k in p) { if (p[k] && typeof p[k] === 'object' && !Array.isArray(p[k]) && o[k] && typeof o[k] === 'object') merge(o[k], p[k]); else o[k] = p[k]; } return o; };
  function edit(fn, msg) {
    // servos puestos solos: el servidor los recoloca si el avión cambió, y lo que se ve (y se toca) es lo que él contestó
    const d = C.d(), now = radioOf(), r = clone((now && !now.auto) || !res || !res.radio ? now || { on: true, servos: [], links: [] } : res.radio), was = JSON.stringify([r.servos, r.links]);
    r.on = true; fn(r); d.radio = r;
    if (JSON.stringify([r.servos, r.links]) !== was) delete r.auto;    // tocado a mano: desde ahora se queda donde lo pongas
    C.commit(); C.update(); check(true); if (msg) status(msg); return r;
  }
  const linkOf = (r, s) => (r.links || []).find((l) => l.servo === s.id && (!s.links || !s.links.length || l.id === s.links[0]));
  const ctlOf = (s) => { const l = res && res.links.find((q) => q.servo === s.id); return l ? res.controls.find((c) => c.id === l.control) : null; };
  // gemelo del otro lado (los huecos del ala son siempre un espejo)
  function twinOf(r, s) {
    const l = linkOf(r, s); if (!l || !/\.[RL]$/.test(l.control)) return null;
    const o = l.control.slice(0, -1) + (l.control.endsWith('R') ? 'L' : 'R'), l2 = (r.links || []).find((q) => q.control === o && q.servo !== s.id);
    return l2 ? { s: r.servos.find((q) => q.id === l2.servo), l: l2 } : null;
  }
  // parche a un servo (y/o a su enlace), igual en los dos lados
  function patch(id, ps, pl, msg) {
    edit((r) => {
      const s = r.servos.find((q) => q.id === id); if (!s) return;
      const l = linkOf(r, s), t = twinOf(r, s);
      if (ps) merge(s, clone(ps)); if (pl && l) merge(l, clone(pl));
      if (t && t.s) {
        const p2 = ps ? clone(ps) : null;
        if (p2) { delete p2.reverse; delete p2.ch; if (p2.pos && s.mount === 'fuselage') p2.pos.y = -p2.pos.y; if (s.mount === 'fuselage' && p2.arm) { if (p2.arm.side && twinY(C.d())) p2.arm.side = -p2.arm.side; else delete p2.arm.side; } merge(t.s, p2); }      // (dos cuerpos: uno es el espejo del otro)
        if (pl && t.l) merge(t.l, clone(pl));
      }
    }, msg);
  }
  function applyFix(f) {
    if (!f) return undefined;
    if (f.auto) return auto().catch(() => {});                       // el arreglo es volver a buscarle sitio a todo
    return edit((r) => { for (const q of [].concat(f.set || [])) {
      if (q.kind === 'radio') { for (const k in q.set) r[k] = Array.isArray(q.set[k]) || !r[k] || typeof r[k] !== 'object' ? clone(q.set[k]) : merge(r[k], clone(q.set[k])); }
      else { const o = (q.kind === 'servo' ? r.servos : r.links).find((x) => x.id === q.id); if (o) merge(o, clone(q.set)); }
    } }, 'Arreglado: ' + (f.label || 'cambio aplicado') + '.');
  }
  function removeServo(id) { edit((r) => { const s = r.servos.find((q) => q.id === id), t = s && twinOf(r, s), ids = [id, ...(t && s.mount !== 'fuselage' ? [t.s.id] : [])]; r.servos = r.servos.filter((q) => !ids.includes(q.id)); r.links = r.links.filter((l) => !ids.includes(l.servo)); }, 'Servo quitado.'); sel = null; }
  function addServo(cid) {
    const c = res.controls.find((q) => q.id === cid), used = new Set(((radioOf() || {}).servos || []).map((s) => s.ch)); used.add(3);
    edit((r) => {
      const ids = c.side === 'C' || c.type === 'elevator' ? [cid] : [cid.slice(0, -1) + 'R', cid.slice(0, -1) + 'L'].filter((x) => res.controls.some((q) => q.id === x));
      for (const x of ids) {
        const side = x.slice(-1), sid = `${c.cid}_${side}`.replace(/\W/g, '') + (r.servos.some((s) => s.id === `${c.cid}_${side}`) ? `_${r.servos.length}` : ''); let ch = { aileron: 1, elevon: 1, flaperon: 1, elevator: 2, ruddervator: 2, rudder: 4 }[c.type] || 5; while (used.has(ch)) ch = ch < 5 ? 5 : ch + 1; used.add(ch);
        r.servos.push({ id: sid, type: '9g', mount: c.surface === 'htail' || c.surface === 'vtail' ? 'tail' : 'wing', surface: c.surface, side, at: 0.5, pos: null, ch, reverse: side === 'L', arm: { len: 10, side: 1, angle0: 0 }, links: ['l_' + sid] });
        r.links.push({ id: 'l_' + sid, servo: sid, control: x, rod: { kind: 'wire', d: 1.5 }, horn: { h: 14, side: -1, at: null, x_off: 0 } });
      }
      sel = r.servos[r.servos.length - 1].id;
    }, 'Servo añadido.');
  }

  // ---------------------------------------------------------------- 3D: servos, varillas y cuernos
  function dispose(g) { for (const o of [...g.children]) { g.remove(o); o.traverse((n) => { if (n.geometry) n.geometry.dispose(); }); } }
  function buildRig() {
    dispose(GR); rig = { servos: new Map(), arms: new Map(), rods: new Map(), horns: [], elec: [] };
    if (!res) return;
    for (const s of res.servos) {
      if (!s.frame) continue;
      const g = servoMesh(s), l = res.links.find((q) => q.servo === s.id && q.ok); GR.add(g); rig.servos.set(s.id, g);
      const a = armMesh(s, l); GR.add(a); rig.arms.set(s.id, a);
    }
    for (const l of res.links) {
      if (!l.ok || !l.geo) continue;
      if (l.camino) continue; const r = rodMesh(l); GR.add(r); rig.rods.set(l.id, r); setRod(r, l.geo.A0, l.geo.H0);
      if (l.horn.frame) { const h = hornMesh(l); h.userData.ctl = l.control; h.userData.link = l.id; GR.add(h); rig.horns.push(h); }
      if (l.exit && l.exit.p) { const e = part(new THREE.TorusGeometry(4, 1, 8, 20), M.used(), GR); e.position.copy(V(l.exit.p)); e.quaternion.setFromUnitVectors(Z, V(l.exit.dir || [1, 0, 0]).normalize()); rig.elec.push(e); }
    }
    for (const l of res.links) if (l.camino && l.camino.length > 1) part(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(l.camino.map(V)), 60, 1.1, 6), M.wire(), GR);      // (balsa: la funda del mando, por donde va)
    for (const l of res.links) if (l.cuerno && l.geo) { const k = V(l.cuerno), u = V(l.geo.H0).sub(k), n = u.length() + 2.5, c = part(new THREE.CylinderGeometry(1.7, 1.7, n, 10), M.used(), GR); c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), u.normalize()); c.position.copy(k).addScaledVector(u, n / 2); }      // (balsa: el cuerno, como en el avión)
    const E = { ...((res.radio || {}).electronics || {}) }, bx = C.battX ? C.battX() : null, d = C.d(), bl = clamp(+((d.mass || {}).battery_len) || 70, 30, 200);
    for (const k of ['battery', 'battery2']) if (E[k] && bx != null) E[k] = { ...E[k], x: bx };       // donde equilibra: la misma que dice «Datos de vuelo»
    const el = (k, L, W, H, m) => { const p = E[k]; if (!p) return; const o = part(box(L, W, H), m, GR); o.position.set(p.x, p.y, p.z); o.userData.elec = k; rig.elec.push(o); };
    for (const k of ['', '2']) { el('battery' + k, bl, 30, 18, M.batt()); el('esc' + k, 38, 22, 9, M.esc()); } el('rx', 34, 22, 11, M.rx());
    // cables del servo al receptor (sólo en Colocar y Conectar)
    rig.cables = new THREE.Group(); GR.add(rig.cables);
    const rx = E.rx;
    if (rx) for (const s of res.servos) if (s.frame) {
      const F = s.frame, b = LG.add(LG.add(F.o, F.u, -F.box.L / 2), F.w, F.box.H * 0.25), R = [rx.x, rx.y, rx.z], m = [s.mount === 'fuselage' ? (b[0] + R[0]) / 2 : b[0] - 4, b[1] * 0.35, b[2] * 0.6 + R[2] * 0.4];
      const w = d.wing || {}, xw = (+w.x || 0) + 0.44 * (+w.root_chord || 0), zw = +w.z || 0, cruza = s.mount === 'fuselage' ? b[1] * R[1] < 0 : false, por = (y) => [xw, y, zw];      // (dos cuerpos: del otro cuerpo se llega por dentro del ala)
      const c = new THREE.CatmullRomCurve3((twinY(d) ? cruza ? [b, [b[0] - 5, b[1], b[2]], por(b[1]), por(b[1] * 0.6), por(R[1] * 0.6), por(R[1]), R] : s.mount === 'fuselage' ? [b, [b[0] - 5, b[1], b[2]], R] : [b, por(b[1]), por(R[1] + (b[1] - R[1]) * 0.4), por(R[1]), R] : [b, [b[0] - 5, b[1] * 0.97, b[2]], m, [(m[0] + R[0]) / 2, R[1] + b[1] * 0.04, R[2] + 5], R]).map(V), false, 'centripetal');
      const mm = mat('cable' + s.ch, new THREE.Color(chColor(s.ch)).getHex()), o = part(new THREE.TubeGeometry(c, 36, 1.1, 6), mm, rig.cables); o.userData.servo = s.id;
    }
    paintSel();
  }
  function setRod(r, A, H) { const d = LG.sub(H, A); r.position.set(A[0], A[1], A[2]); r.quaternion.setFromUnitVectors(Z, V(d).normalize()); }
  function paintSel() {
    if (!rig || !res) return;
    const bad = new Set(res.warnings ? res.warnings.filter((w) => w.level === 'red' && w.servo).map((w) => w.servo) : []);
    for (const s of res.servos) { const g = rig.servos.get(s.id); if (g) recolor(g.userData.body[0], s.id === sel ? M.sel() : s.ok === false || bad.has(s.id) ? M.bad() : M.body()); }
    for (const o of rig.cables ? rig.cables.children : []) { o.scale.setScalar(1); const on = !sel || o.userData.servo === sel; o.visible = on; }
    if (rig.cables) rig.cables.visible = open && tab === 'wire';
    for (const o of rig.elec) if (o.userData.elec) o.visible = tab !== 'test';
    view.req();
  }
  function labels() {
    const L = [];
    if (open && res && tab !== 'test') for (const s of res.servos) if (s.frame) { if (tab === 'wire' || s.id === sel) L.push({ html: `${tab === 'wire' ? `<b style="color:${chColor(s.ch)}">CH${s.ch}</b> ` : ''}${esc(servoName(s))}`, cls: 'radio' + (s.id === sel ? ' on' : ''), pos: LG.add(s.frame.center, s.frame.w, s.frame.box.H * 0.5 + 8) }); }
    if (open && res && tab === 'wire') { const E = (res.radio || {}).electronics || {}; for (const [k, t] of [['rx', 'Receptor'], ['esc', 'Variador'], ['battery', 'Batería'], ['esc2', 'Variador'], ['battery2', 'Batería']]) if (E[k]) L.push({ html: t, cls: 'radio e', pos: [E[k].x, E[k].y, E[k].z + 12] }); }
    if (open && res && tab === 'test') { view.setLabelSet('radio', res.controls.map((c) => ({ html: '', cls: 'radio deg', pos: LG.add(c.te, c.n, 24) })), { declutter: true }); degEls = $$('.lbl.radio.deg', root); degTxt = []; dirtyPose = true; return; }
    degEls = []; view.setLabelSet('radio', L, { declutter: tab === 'wire' });
  }
  let degEls = [], degTxt = [];

  // ---------------------------------------------------------------- superficies: qué mallas mueve cada mando
  /* Se guardan los objetos (malla, aristas, ayudas) y se les pone posición + giro alrededor de la bisagra. Las placas de foamboard que
     juntan varios mandos en una sola malla se separan UNA vez en trozos (mismos vértices); al salir se deja la malla original. */
  const group = () => (view.altOn ? view.G.alt : view.isReal ? view.G.real : view.G.preview);
  const sig = () => { const g = group(); return [g.uuid, g.children.length, g.children.length ? g.children[0].uuid : ''].join('|'); };
  function unbind() {
    if (!bound) return;
    for (const t of bound.items) for (const o of t.get()) { o.position.set(0, 0, 0); o.quaternion.identity(); }
    for (const s of bound.splits) { s.mesh.visible = s.vis && !document.body.classList.contains('fold-on');    // («Armar» ya escondió las placas)
      for (const q of s.parts) { q.parent && q.parent.remove(q); q.geometry.dispose(); q.traverse((n) => { if (n !== q && n.geometry) n.geometry.dispose(); }); } }
    for (const p of bound.props) p.rotation.x = p.userData.rx0;
    dispose(GP); bound = null;
  }
  function bind(force = false) {
    const s = sig();
    if (!open || !res || res.wood) return;
    if (!force && bound && bound.sig === s) return;
    unbind();
    const cs = res.controls, g = group(), idx = new Map(), cls = LG.classifier(cs);
    cs.forEach((c, i) => { for (const p of c.pieces || []) idx.set(p, i); idx.set(c.id, i); });
    bound = { sig: s, items: [], splits: [], props: [], horns: new Set() };
    if (g === view.G.alt) {
      for (const m of [...g.children]) {
        const U = m.userData; if (!m.isMesh || !m.geometry) continue;
        const hn = cs.findIndex((c) => String(U.piece || U.id) === hornId(c));     // cuernos de verdad de los planos (v3)
        if (hn >= 0) { bound.items.push({ i: hn, get: () => [m] }); bound.horns.add(cs[hn].id); continue; }
        if (U.group === 'ctrl') bindFoam(m);
      }
    } else {
      for (const p of g.children) {
        const U = p.userData; if (!U || !U.skin) continue;
        if (U.extra) { if (U.kind === 'prop' && U.skin.userData.dir) { U.skin.userData.rx0 = U.skin.rotation.x; bound.props.push(U.skin); } continue; }
        const pc = U.piece || {}, control = pc.control && idx.has(pc.control) ? idx.get(pc.control) : null;
        let i = control != null ? control : idx.has(U.id) ? idx.get(U.id) : -1;
        if (i < 0 && CTRL_GROUPS.has(U.group)) { const b = U.skin.geometry.boundingBox, c = b.getCenter(new THREE.Vector3()); i = cls(c.x, c.y, c.z); }
        if (i < 0) continue;
        if (U.group === 'radio' || /^horn_/.test(U.id)) bound.horns.add(cs[i].id);
        bound.items.push({ i, get: () => p.children });               // (aristas y ayudas se crean más tarde: se mira siempre la lista viva)
      }
    }
    if (rig) for (const h of rig.horns) h.visible = !bound.horns.has(h.userData.ctl);
    ownProps(); dirtyPose = true;
  }
  const hornId = (c) => 'horn_' + c.id.replace(/\./g, '_');
  // superficie que dice el nombre de la placa («wing2_1_R_ctrl», «vtail_L_ctrl», «vee_R_ctrl»…): sólo compiten sus mandos
  function platesOf(m, cs) {
    const q = /^(wing2|wing3|wing|htail|vtail|vee)(?=_|$)/.exec(String(m.userData.piece || m.userData.id || '')), k = q && (q[1] === 'vee' ? 'htail' : q[1]);
    return LG.classifier(cs, k && cs.some((c) => c.surface === k) ? (c) => c.surface === k && c.type !== 'spoiler' : (c) => c.type !== 'spoiler');
  }
  function bindFoam(m) {
    const geo = m.geometry, ix = geo.index, sp = LG.splitByControl(geo.attributes.position.array, ix ? ix.array : null, platesOf(m, res.controls)), who = sp.who, n = who.length, at = (k) => (ix ? ix.getX(k) : k);
    const ids = [...new Set(who)].filter((i) => i >= 0);
    if (!ids.length) return;
    if (ids.length === 1) { bound.items.push({ i: ids[0], get: () => [m] }); return; }
    const parts = [], E = m.children.find((q) => q.isLineSegments), eP = E && E.geometry.attributes.position;
    for (const i of ids) {
      const out = []; for (let t = 0; t < n; t++) if (who[t] === i) for (let k = 0; k < 3; k++) out.push(at(3 * t + k));
      const g2 = new THREE.BufferGeometry(); for (const k in geo.attributes) g2.setAttribute(k, geo.attributes[k]); g2.setIndex(out); g2.boundingSphere = geo.boundingSphere; g2.boundingBox = geo.boundingBox;
      const q = new THREE.Mesh(g2, m.material); q.castShadow = m.castShadow; q.userData = { ...m.userData, split: true };
      if (eP) { const e = []; for (let k = 0; k < eP.count; k += 2) { const a = [0, 1].map((j) => [eP.getX(k + j), eP.getY(k + j), eP.getZ(k + j)]); if (sp.of(...a[0]) === i && sp.of(...a[1]) === i) e.push(...a[0], ...a[1]); } const eg = new THREE.BufferGeometry(); eg.setAttribute('position', new THREE.Float32BufferAttribute(e, 3)); const ls = new THREE.LineSegments(eg, E.material); ls.raycast = () => {}; q.add(ls); }
      parts.push(q); bound.items.push({ i, get: () => [q] });
    }
    bound.splits.push({ mesh: m, vis: m.visible, parts }); m.visible = false;
    for (const q of parts) m.parent.add(q);
    bound.sig = sig();
  }
  // hélices: las de la vista previa si están; si no (foamboard, piezas reales, aviones clásicos), unas palas propias
  function propList() {
    const d = C.d(); let L = []; try { L = propellers(d, C.getAf); } catch { L = []; }
    if (L.length) return L;
    if (isFW(d)) { const m = d.motor || {}, w = d.wing; if (!['pusher', 'tractor'].includes(m.mount)) return []; const p = m.mount === 'pusher'; return [{ kind: 'prop', d: +m.prop_d || 127, x: p ? +w.x + (+m.x_frac || 0.75) * +w.root_chord + (+m.len || 32) : Math.min(+w.x, d.pod && d.pod.on ? +d.pod.x : 1e9) - 14, y: 0, z: +w.z + 6, dir: p ? 1 : -1 }]; }
    const F = d.fuselage || {}; if (!F.on || !(F.firewall && F.firewall.on)) return [];
    return [{ kind: 'prop', x: -(+((d.mass || {}).motor_len) || 26), y: 0, z: 0, d: clamp(Math.round(+d.wing.span * 0.22), 120, 330), dir: -1 }];
  }
  let nProps = 0, edf = false;
  function ownProps() {
    dispose(GP); const L = propList(); nProps = L.length; edf = L.length > 0 && L.every((p) => p.kind === 'edf');
    if (bound.props.length) return;
    for (const p of L) {
      if (p.kind === 'edf') continue;
      const v = [], i = [], b = { v, i, grid(R) { const base = v.length / 3, n = R[0].length; for (const r of R) for (const q of r) v.push(q[0], q[1], q[2]); for (let r = 0; r < R.length - 1; r++) for (let c = 0; c < n - 1; c++) { const a = base + r * n + c; i.push(a, a + n, a + 1, a + 1, a + n, a + n + 1); } }, fan(c, ring) { const base = v.length / 3; v.push(...c); for (const q of ring) v.push(q[0], q[1], q[2]); for (let k = 0; k < ring.length - 1; k++) i.push(base, base + 1 + k, base + 2 + k); } };
      propMesh(b, { x: 0, y: 0, z: 0, d: p.d, dir: p.dir || -1 }, 0);
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setIndex(i); g.computeVertexNormals();
      const o = new THREE.Mesh(g, M.prop()); o.position.set(p.x, p.y || 0, p.z || 0); o.rotation.x = 0.6; o.userData = { dir: p.dir || -1, rx0: 0.6 }; GP.add(o); bound.props.push(o);
    }
  }

  // ---------------------------------------------------------------- mover
  let cg = [0, 0, 0], arrows = null;
  function makeArrows() {
    dispose(GA); const d = C.d(); let s = {}; try { s = calcStats(d); } catch { s = {}; }
    const E = isFW(d) ? { x: s.cg_x || 0 } : { x: s.cg_x || 0 }, span = +d.wing.span || 1000;
    cg = [E.x, 0, +d.wing.z || 0];
    const bx = view.boxOfVisible(), nose = Math.min(bx.min.x, E.x - 60), R = clamp(span * 0.17, 70, 260), Rn = E.x - nose + 34;
    arrows = { roll: arcArrow(0x5fe08a, R, 0.95, [-1, 0, 0], [0, 0, 1]), pitch: arcArrow(0x6bbcff, Rn, 0.3, [0, 1, 0], [-1, 0, 0]), yaw: arcArrow(0xffb347, Rn, 0.34, [0, 0, -1], [-1, 0, 0]) };
    arrows.roll.position.set(E.x, 0, cg[2]); arrows.pitch.position.set(E.x, 0, cg[2]); arrows.yaw.position.set(E.x, 0, cg[2] + 4);
    GA.add(arrows.roll, arrows.pitch, arrows.yaw);
  }
  function showArrows(eff, wrong) {
    if (!arrows) return;
    for (const [k, t] of [['roll', 'los alerones'], ['pitch', 'el elevador'], ['yaw', 'el timón']]) {
      const a = arrows[k], v = eff[k], on = tab === 'test' && Math.abs(v) > 0.06; a.visible = on;
      if (on) { a.quaternion.copy(a.userData.q[v > 0 ? 0 : 1]); a.userData.m.opacity = clamp(0.35 + 0.65 * Math.abs(v), 0, 1); a.userData.m.color.setHex(wrong.includes(t) ? 0xff4d5e : a.userData.color); }
    }
  }
  function pose(st) {
    if (!res || res.wood) return;
    if (!res || !sim || !bound) return;
    const s = LG.shaped(st, res.radio), r = sim.simulate(s);
    ang = r.controls;
    if (sim.orphans.length) { const w = sim.wanted(s); for (const k of sim.orphans) ang[k] = w[k]; }   // sin servo: se enseña cómo se movería
    for (const c of res.controls) if (fixed(c)) ang[c.id] = 0;
    const P = res.controls.map((c) => LG.hingePose(c.hinge.a, c.hinge.e, ang[c.id] || 0));
    for (const t of bound.items) { const p = P[t.i]; for (const o of t.get()) { o.position.set(p.t[0], p.t[1], p.t[2]); o.quaternion.set(p.q[0], p.q[1], p.q[2], p.q[3]); } }
    for (const [id, a] of rig.arms) a.quaternion.setFromAxisAngle(a.userData.ax, (r.servos[id] || 0) * Math.PI / 180).multiply(a.userData.q0);
    for (const [id, m] of rig.rods) { const q = r.rods[id]; if (q) setRod(m, q[0], q[1]); recolor(m.userData.rod, r.bound.includes(id) ? M.hot() : m.userData.m); }
    for (const h of rig.horns) { const p = P[res.controls.findIndex((c) => c.id === h.userData.ctl)]; if (!p) continue; tq.set(...p.q); h.quaternion.copy(tq).multiply(h.userData.q0); h.position.copy(h.userData.p0).applyQuaternion(tq).add(tv.set(...p.t)); }
    const eff = LG.effect(res.controls, ang, cg), say = LG.sentence(res.controls, ang, eff, st);
    lensFollow(r.servos);
    showArrows(eff, say.wrong); sims = { r, eff, say, st: { ...st } };
    readout(st);
    view.req();
  }
  const tq = new THREE.Quaternion(), tv = new THREE.Vector3();

  function readout(st) {
    if (tab !== 'test') return;
    const { eff, say, r } = sims;
    const does = say.does.slice(); if (st.thr > 0.03 && nProps) does.unshift(`${edf ? 'la turbina' : nProps > 1 ? 'las hélices' : 'la hélice'} ${nProps > 1 && !edf ? 'empujan' : 'empuja'} al ${Math.round(st.thr * 100)} %`);
    let h, cls = '';
    if (say.wrong.length) { h = `<b>${ic('aviso', 's in')} Va al revés</b><span>${esc(cap(corto(say.what)))}: ${esc(say.wrong.join(' y '))} ${say.wrong.length > 1 ? 'hacen' : 'hace'} lo contrario de lo que pide la palanca.</span>`; cls = 'bad'; }
    else if (say.what || does.length) h = `<b>${esc(cap(does.length > 1 ? `${does.slice(0, -1).join(', ')}${does.some((q) => q.includes(' y ')) ? ', y' : ' y'} ${does[does.length - 1]}` : does[0] || '') || 'Se mueve un poco')}</b>${say.what ? `<span>${esc(cap(corto(say.what)))}</span>` : ''}`;
    else h = '';                                                   // (centrado: no hay nada que contar)
    if (r.bound.length) h += '<em>Una varilla llegó a su tope</em>';
    if (h !== moveSay) { moveSay = h; const e = $('.rsay', dock); if (e) { e.innerHTML = h; e.className = 'rsay ' + cls; } }
    for (const row of degRows) { const v = ang[row.id] || 0, t = sg(v); if (t !== row.t) { row.t = t; row.out.textContent = t; const c = row.c, m = Math.max(Math.abs(c.range[0]), Math.abs(c.range[1]), 1), k = clamp(v / m, -1, 1) * 50; row.bar.style.left = `${50 + Math.min(0, k)}%`; row.bar.style.width = `${Math.abs(k)}%`; } const sv = row.sid && r.servos[row.sid] != null ? sg(r.servos[row.sid]) : ''; if (sv !== row.ts) { row.ts = sv; row.sv.textContent = sv ? `servo ${sv}` : 'sin servo'; } }
    res.controls.forEach((c, i) => { const v = ang[c.id] || 0, t = Math.abs(v) < 1 ? '' : sg(v); if (degEls[i] && t !== degTxt[i]) { degTxt[i] = t; degEls[i].textContent = t; degEls[i].classList.toggle('z', !t); } });
  }
  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '');
  const sg = (v) => { const r = Math.round(v); return `${r > 0 ? '+' : r < 0 ? '−' : ''}${Math.abs(r)}°`; };
  let degRows = [];

  // ---------------------------------------------------------------- lupa: el servo que se mueve, de cerca (segunda cámara en una esquina)
  /* Mira a lo largo de la bisagra y un poco desde el lado del brazo, y corta lo que queda delante para que la piel no tape. Con varillas
     largas enseña los dos extremos: el brazo en el fuselaje y el cuerno en la cola. */
  const lens = document.createElement('div'); lens.id = 'radio-lens'; lens.hidden = true;
  lens.innerHTML = `<header><button type="button" data-l="-1" aria-label="Servo anterior">${ic('izquierda', 's')}</button><b></b><button type="button" data-l="1" aria-label="Servo siguiente">${ic('derecha', 's')}</button><button type="button" data-l="x" aria-label="Quitar la lupa">${ic('cerrar', 's')}</button></header><div class="lw"><i></i><i></i></div><footer></footer>`;
  const lensBtn = document.createElement('button'); lensBtn.type = 'button'; lensBtn.className = 'lensb'; lensBtn.innerHTML = `${ic('acercar', 's')}<span>Ampliar servo</span>`; lensBtn.hidden = true;
  let lensOn = lsGet('mech3d.plane.radio.lens', true) !== false, lensId = null, lensHold = false, lensCams = [];
  const oc = () => new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 1000);
  function lensSync() {
    const can = open && tab === 'test' && res && res.links.some((l) => l.ok && l.geo); lens.hidden = !(can && lensOn); lensBtn.hidden = !(can && !lensOn);
    if (!lens.hidden) aimLens(); view.req();
  }
  function aimLens() {
    const L = res.links.filter((l) => l.ok && l.geo), l = L.find((q) => q.servo === lensId) || L[0]; if (!l) return; lensId = l.servo;
    const s = res.servos.find((q) => q.id === l.servo), c = res.controls.find((q) => q.id === l.control), A = V(l.geo.A0), H = V(l.geo.H0), F = s.frame, w = V(F.w), long = l.geo.len > 170, inBody = s.mount === 'fuselage';
    $('b', lens).textContent = servoName(s); lens.classList.toggle('two', long); $('footer', lens).textContent = long ? 'brazo · cuerno' : ''; $('footer', lens).hidden = !long;
    const e = V(c.hinge.e).normalize(), sideH = V(l.horn.frame.n), up = c.type === 'rudder' ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1), mk = (at, dir, half, cut, u) => { const k = oc(), D = 400; k.position.copy(at).addScaledVector(dir, D); k.up.copy(u); k.lookAt(at); k.near = D - cut; k.far = D + 260; k.userData.half = half; return k; };
    const outer = c.type === 'rudder' ? 1 : c.side === 'L' ? -1 : 1, ax = c.type === 'rudder' ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(0, outer, 0);   // desde la punta hacia el centro
    const hornDir = ax.clone().multiplyScalar(0.85).addScaledVector(sideH, 0.42).normalize();
    if (long) {
      const armDir = inBody ? w.clone().multiplyScalar(0.8).add(new THREE.Vector3(-0.45, F.center[1] >= 0 ? 0.5 : -0.5, 0)).normalize() : hornDir, u1 = Math.abs(armDir.z) > 0.8 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
      lensCams = [mk(V(F.shaft.o).add(new THREE.Vector3(6, 0, 0)), armDir, 30, Math.max(12, s.arm.len + 6), u1), mk(V(l.horn.frame.o).lerp(H, 0.4), hornDir, 34, 16, up)];
    } else { const mid = V(F.shaft.o).lerp(V(c.te), 0.5); mid.z = (A.z + H.z) / 2 + 3; const dd = Math.abs(F.shaft.o[0] - c.te[0]) / 2 + 20; if (c.type !== 'rudder') mid.y = (A.y + H.y) / 2; lensCams = [mk(mid, hornDir, Math.max(34, dd * 0.68), 26, up)]; }
  }
  function drawLens() {
    if (!open || lens.hidden || !lensCams.length) return;
    const R = view.renderer, r0 = root.getBoundingClientRect(), W0 = root.clientWidth, H0 = root.clientHeight, z = GA.visible, bg = view.scene.background;
    GA.visible = false; const au = R.shadowMap.needsUpdate; R.shadowMap.needsUpdate = false; R.setScissorTest(true);
    $$('.lw i', lens).forEach((el, i) => {
      const c = lensCams[i]; if (!c) return; const b = el.getBoundingClientRect(), x = b.left - r0.left, y = H0 - (b.bottom - r0.top); if (b.width < 4) return;
      const a = b.width / b.height, h = c.userData.half; c.left = -h * a; c.right = h * a; c.top = h; c.bottom = -h; c.updateProjectionMatrix(); c.updateMatrixWorld();
      R.setViewport(x, y, b.width, b.height); R.setScissor(x, y, b.width, b.height); R.render(view.scene, c);
    });
    R.setScissorTest(false); R.setViewport(0, 0, W0, H0); GA.visible = z; view.scene.background = bg; R.shadowMap.needsUpdate = au;
  }
  view.on('frame', drawLens);
  // sola sigue al servo que más se mueve; si se elige uno a mano, se queda con él
  function lensFollow(sv) { if (lens.hidden || lensHold) return; let b = lensId, m = Math.abs(sv[lensId] || 0) + 8; for (const k in sv) if (Math.abs(sv[k]) > m) { m = Math.abs(sv[k]); b = k; } if (b !== lensId) { lensId = b; aimLens(); } }
  lens.onclick = (e) => { const b = e.target.closest('[data-l]'); if (!b) return; if (b.dataset.l === 'x') { lensOn = false; lsSet('mech3d.plane.radio.lens', false); return lensSync(); } const L = res.links.filter((l) => l.ok && l.geo).map((l) => l.servo), i = L.indexOf(lensId); lensHold = true; lensId = L[(i + +b.dataset.l + L.length) % L.length]; aimLens(); view.req(); };
  lensBtn.onclick = () => { lensOn = true; lensHold = false; lsSet('mech3d.plane.radio.lens', true); lensSync(); };

  // ---------------------------------------------------------------- palancas y pruebas automáticas
  let sticks = null, padUi = null;
  function ensureSticks() {
    if (sticks) return sticks;
    const host = document.createElement('div'); host.className = 'rsthost';
    sticks = createSticks(host, { onInput: () => { dirtyPose = true; }, onGrab: () => stopTest(false), onPad: (s) => { padUi = s; paintPad(); } });
    const mid = $('.rmidc', sticks.el); mid.prepend(lens); $('.rrowc', mid).append(lensBtn);
    return sticks;
  }
  const fixed = (c) => c.type === 'spoiler' && kind() === 'foamboard';                      // en espuma el spoiler se deja fijo (lo avisa el servidor)
  const hasFn = (k) => !!res && res.controls.some((c) => !fixed(c) && c.mix && c.mix[k]);
  function sticksHas() { if (sticks) sticks.setHas({ flap: hasFn('flap') || hasFn('spoiler'), thr: propList().length > 0 }); }
  const S1 = (t, T) => Math.sin(2 * Math.PI * t / T);
  // pruebas: función del tiempo → palancas; `hold` = posiciones quietas cuando el sistema pide menos movimiento
  const TESTS = {
    roll: { t: 'Alabeo', i: 'alabeo', k: ['ail'], T: 5.6, f: (t) => ({ ail: S1(t, 2.8) }), hold: [{ ail: 1 }, { ail: -1 }] },
    pitch: { t: 'Cabeceo', i: 'cabeceo', k: ['ele'], T: 5.6, f: (t) => ({ ele: S1(t, 2.8) }), hold: [{ ele: 1 }, { ele: -1 }] },
    yaw: { t: 'Guiñada', i: 'guinada', k: ['rud'], T: 5.6, f: (t) => ({ rud: S1(t, 2.8) }), hold: [{ rud: 1 }, { rud: -1 }] },
    flap: { t: 'Flaps', i: 'flap', k: ['flap', 'spoiler'], T: 4, f: (t) => ({ flap: 0.5 - 0.5 * Math.cos(2 * Math.PI * t / 4) }), hold: [{ flap: 1 }] },
    sweep: { t: 'Barrido completo', i: 'reproducir', k: null, wide: true },
    all: { t: 'Todos los mandos', i: 'mover', k: null, wide: true, T: 9, f: (t) => ({ ail: S1(t, 2.6), ele: S1(t + 0.5, 3.1), rud: S1(t + 1, 3.7), flap: 0.5 - 0.5 * Math.cos(2 * Math.PI * t / 4.5), thr: 0.5 - 0.5 * Math.cos(2 * Math.PI * t / 9) }), hold: [{ ail: 1, ele: 1, rud: 1, flap: 1, thr: 0.6 }, { ail: -1, ele: -1, rud: -1, thr: 0.2 }] },
  };
  const can = (T) => !T.k || T.k.some(hasFn);
  function startTest(id) {
    const T = TESTS[id]; if (!T || !can(T)) return;
    guide = null;
    let seq;
    if (id === 'sweep') seq = ['roll', 'pitch', 'yaw', 'flap'].filter((k) => can(TESTS[k])).map((k) => ({ T: 3, id: k, f: (t) => TESTS[k].f(t * (k === 'flap' ? 4 / 3 : 2.8 / 3)), hold: TESTS[k].hold })).concat(nProps ? [{ T: 3, id: 'thr', f: (t) => ({ thr: Math.sin(Math.PI * t / 3) ** 2 }), hold: [{ thr: 0.7 }] }] : []);
    else seq = [{ T: T.T, id, f: T.f, hold: T.hold }];
    if (calm.matches) seq = seq.flatMap((q) => q.hold.map((h) => ({ T: 1.6, id: q.id, f: () => h })));
    test = { id, seq, i: 0, t: 0 }; paintTests();
  }
  function stopTest(center = true) { if (!test) return; test = null; if (center) ensureSticks().set(NEUTRAL(), 'prueba'); paintTests(); }
  function paintTests() { $$('[data-test]', panel).forEach((b) => b.classList.toggle('on', !!test && test.id === b.dataset.test)); }

  /* Equipo lento: si al mover los mandos los fotogramas tardan demasiado, primero se deja quieta la sombra y luego se baja la resolución.
     Al salir (o al parar, la sombra) vuelve todo a como estaba. */
  let slow = 0, lite = 0, pr0 = 0, moved = 0;
  function pace(gap) {
    if (moved > 0 && gap < 2000) slow = gap > 42 ? slow + 1 : Math.max(0, slow - 0.5);
    if (slow > 12 && lite < 2) { lite++; slow = 0; if (lite === 2 && view.renderer.getPixelRatio() > 1) { pr0 = view.renderer.getPixelRatio(); view.renderer.setPixelRatio(1); } }
    const hold = lite > 0 && moved > 0; if (view.shadowHold !== hold) { view.shadowHold = hold; view.req(); }
    moved = Math.max(0, moved - 1);
  }
  function paceOff() { view.shadowHold = false; if (pr0) view.renderer.setPixelRatio(pr0); pr0 = 0; lite = 0; slow = 0; }

  function loop(now) {
    if (!open) return;
    raf = requestAnimationFrame(loop);
    if (paused) return;
    const gap = now - tPrev, dt = Math.min(0.2, gap / 1000 || 0.016); tPrev = now; pace(gap); frame(dt);
  }
  let paused = false;                                                // (las pruebas avanzan el tiempo a mano: api.step)
  function frame(dt) {
    if (orbit.enabled) orbit.update();
    const t0 = performance.now();
    bind();
    if (tab === 'test' && sticks) {
      if (test) {
        const q = test.seq[test.i]; test.t += dt;
        if (test.t >= q.T) { test.t = 0; test.i++; if (test.i >= test.seq.length) stopTest(true); }
        if (test) sticks.set({ ...NEUTRAL(), ...test.seq[test.i].f(test.t) }, 'prueba');
      } else if (guide && guide.st) { const v = sticks.value(), k = calm.matches ? 1 : 1 - Math.exp(-dt * 7), o = {}; for (const f in v) o[f] = v[f] + ((guide.st[f] || 0) - v[f]) * k; sticks.set(o, 'guia'); }
      sticks.tick(dt);
      const v = sticks.value();
      if (dirtyPose) { dirtyPose = false; moved = 6; pose(v); const ms = performance.now() - t0; perf.n++; perf.sum += ms; perf.max = Math.max(perf.max, ms); }
      if (v.thr > 0.02 && bound && bound.props.length && !calm.matches) { propA += dt * (4 + 34 * v.thr); for (const p of bound.props) p.rotation.x = p.userData.rx0 + propA * p.userData.dir; view.req(); }
    } else if (dirtyPose) { dirtyPose = false; pose(NEUTRAL()); }
  }

  // ---------------------------------------------------------------- abrir, cerrar, pestañas
  function setOpen(on, t) {
    if (on === open) { if (on && t) setTab(t); return; }
    open = on;
    const p = C.plane();
    if (on) {
      for (const k of ['fold', 'trace']) if (p[k] && p[k].close) try { p[k].close(); } catch { /* «Armar» o «Trazar» no estaban abiertos */ }
      plans0 = false;
      if (p.plansView && p.method && p.method() === 'foamboard') { const s = p.plansView(); if (s && s.open) { plans0 = true; p.plansView({ open: false }); } }
      if (p.parts && p.parts.close) p.parts.close();
      C.setCut(false); C.setExplode(false);
      const vm = p.viewMode ? p.viewMode() : 'solid';
      view0 = { spin: view.propSpin, vm: vm !== 'solid' ? vm : null };
      if (p.viewMode && vm !== 'solid') p.viewMode('solid');
      if (p.select) p.select(null);
      view.setPropSpin(false);
    }
    document.body.classList.toggle('radio-on', on); root.classList.toggle('radio-on', on);
    btn.classList.toggle('on', on); panel.hidden = dock.hidden = layer.hidden = cams.hidden = !on; G.visible = on; orbit.enabled = on; view.orbit.enabled = !on;
    view.setMuted(on ? { markers: true, cuts: true } : {});
    if (on) {
      ensureSticks(); catalog().then(() => { if (open) renderPanel(); }).catch((e) => { err = e.message; renderPanel(); });
      const bal = wood(); panel.classList.toggle('bal', bal); mira = null; maderas = null; if (bal) { res = null; resKey = ''; setTab('place', true); catalog().catch(() => {}).then(() => { if (open && wood()) { maderas = null; deMadera(); } }); tPrev = performance.now(); raf = requestAnimationFrame(loop); setTimeout(() => { if (open) cam('below'); }, 60); paintBtn(); view.req(); return; }
      if (res && res.wood) res = null;
      makeArrows(); setTab(t || tab, true); res = resKey === keyOf() ? res : null; if (res) accept(res, resKey); else { renderPanel(); check(true); }
      if (!C.d().radio) { solos = true; auto().catch(() => {}).finally(() => { solos = false; if (open) renderPanel(); }); }      // el avión ya los enseña puestos (equipo_servos.js): aquí también lo están, sin pedirlo. Quien los quita (radio sin servos) sí ve el botón
      tPrev = performance.now(); raf = requestAnimationFrame(loop);
      setTimeout(() => { if (open) cam(tab === 'test' ? 'pilot' : 'iso'); }, 60);
    } else {
      if (res && res.wood) { res = null; maderas = null; dispose(GR); }
      paceOff(); lens.hidden = lensBtn.hidden = true; lensHold = false; cancelAnimationFrame(raf); test = null; guide = null; sticks.stop(); unbind(); view.setLabelSet('radio', []); degEls = []; ang = {}; sims = null;
      view.setInsets({ right: 0, bottom: 0 });
      view.setPropSpin(view0.spin); if (view0.vm && p.viewMode) p.viewMode(view0.vm);
      if (arrows) for (const k in arrows) arrows[k].visible = false;
      dirtyPose = true; if (!yielding) { view.setView('iso'); if (plans0) p.plansView({ open: true }); }
    }
    paintBtn();
    view.req();
  }
  // «Armar paso a paso» (foldlab.js) y «Trazar en la plancha» (tracelab.js) usan el mismo visor: al abrirse, aquí se recoge todo
  let yielding = false;
  new MutationObserver(() => {
    const c = document.body.classList, fold = c.contains('fold-on');
    if (open && (fold || c.contains('trace-on'))) { yielding = true; try { setOpen(false); } finally { yielding = false; } if (fold) view.setMuted({ markers: true, cuts: true }); }
    if (!fold && G.visible !== open) { G.visible = open; view.req(); }   // (al cerrarse, «Armar» vuelve a enseñar los grupos que vio al abrir)
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  function setTab(t, first = false) {
    if (!TABS.some((q) => q[0] === t) || wood()) t = 'place';
    if (t === tab && !first) return;
    const was = tab; tab = t; lsSet(LS_TAB, t); root.dataset.radio = t;
    if (was === 'test' && t !== 'test') { test = null; guide = null; sticks.stop(); }
    if (t === 'test') sticks.start();
    clearZone(); moveSay = ''; dirtyPose = true; renderPanel(); renderDock(); paintSel(); labels();
    if (!first) cam(t === 'test' ? 'pilot' : 'iso');
  }
  function cam(name) {
    $$('button', cams).forEach((b) => { b.classList.toggle('on', b.dataset.cam === name); b.setAttribute('aria-pressed', String(b.dataset.cam === name)); });
    const h = dock.hidden ? 0 : dock.offsetHeight; view.setInsets({ right: 0, bottom: h ? h + 14 : 0 });
    if (name === 'sel') {
      const s = res && (res.servos.find((q) => q.id === sel) || res.servos[0]); if (!s || !s.frame) return;
      const l = res.links.find((q) => q.servo === s.id), b = new THREE.Box3().setFromPoints([V(s.frame.center), V(l && l.geo && l.geo.len < 170 ? l.geo.H0 : s.frame.shaft.o)]).expandByScalar(30);
      const down = s.frame.w[2] < -0.5 || s.pose === 'flat' && s.mount === 'wing'; view.setView(down ? 'below' : 'iso', false, b); return;
    }
    view.setView(name, false, fitBox(name));
  }
  // caja que hace que setView() llene de verdad la zona libre con el avión (él mide con una esfera, y un avión es ancho y plano)
  const CDIR = { iso: [-0.95, -1, 0.82], pilot: [1, -0.22, 0.5], below: [-0.55, -0.7, -0.75], side: [0, -1, 0.0001] };
  function fitBox(name) {
    const b = view.boxOfVisible(), c = b.getCenter(new THREE.Vector3()), k = Math.tan(view.camera.fov * Math.PI / 360), as = Math.max(0.3, view.camera.aspect), dir = V(CDIR[name] || CDIR.iso).normalize(), r = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 0, 1), dir).normalize(), u = new THREE.Vector3().crossVectors(dir, r);
    let d = 0; for (let i = 0; i < 8; i++) { const p = new THREE.Vector3(i & 1 ? b.min.x : b.max.x, i & 2 ? b.min.y : b.max.y, i & 4 ? b.min.z : b.max.z).sub(c); d = Math.max(d, Math.abs(p.dot(r)) / (k * as) + p.dot(dir), Math.abs(p.dot(u)) / k + p.dot(dir)); }
    const h = view.camera.fov * Math.PI / 180, q = d * 1.04 * Math.sin(Math.min(h, 2 * Math.atan(k * as)) / 2) / (name === 'iso' ? 0.76 : 0.92) / Math.sqrt(3);
    return new THREE.Box3(c.clone().subScalar(q), c.clone().addScalar(q));
  }
  cams.onclick = (e) => { const b = e.target.closest('[data-cam]'); if (b) cam(b.dataset.cam); };
  function paintBtn() {
    const r = radioOf(), n = r && r.servos ? r.servos.length : 0;
    $('small', btn).textContent = open ? '' : n && resKey === keyOf() && W().some((w) => w.level === 'red') ? 'Por revisar' : n && !wood() ? `${n} ${n === 1 ? 'servo' : 'servos'}` : (C.d().radio || {}).on === false ? 'Sin servos' : '';
    if (open) btn.dataset.tip = 'Cierra y vuelve a los pasos'; else delete btn.dataset.tip;
    $('.rch', btn).innerHTML = ic(open ? 'cerrar' : 'derecha', 's');
  }
  btn.onclick = () => setOpen(!open);
  document.addEventListener('m3d:shop', () => { if (open && wood()) deMadera(); });      // (acaba de llegar el plano de balsa)
  $('#steps').addEventListener('click', (e) => { if (open && e.target.closest('[data-step]')) setOpen(false); }, true);
  addEventListener('keydown', (e) => {
    if (!open || document.querySelector('dialog[open]')) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); if (guide || test) { guide = null; stopTest(); sticks.center(); renderPanel(); } else setOpen(false); return; }
    if (/^[1-6cf]$/i.test(e.key) && !e.ctrlKey && !e.metaKey && !/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) { e.stopImmediatePropagation(); if (/^[1-3]$/.test(e.key)) setTab(TABS[+e.key - 1][0]); else if (/f/i.test(e.key)) cam('iso'); }
  }, true);

  // ---------------------------------------------------------------- panel izquierdo
  function paintBusy() { panel.classList.toggle('busy', busy > 0); }
  // sitio del servo a lo largo de la cuerda: el puesto a mano (radio.servos[].xc) o el automático que dice el servidor
  const servoXc = (s) => { const q = ((radioOf() || {}).servos || []).find((o) => o.id === s.id) || {}, hand = xcDe(C.d(), q), own = hand != null, w = W().find((o) => o.servo === s.id && o.code === 'xc'); return { own, v: own ? +hand : (s.pocket || {}).xc ?? 0.5, note: own && w ? w.text : '' }; };
  const servoName = (s) => { const L = res.links.filter((l) => l.servo === s.id).map((l) => res.controls.find((c) => c.id === l.control)).filter(Boolean); return L.length ? cap(L.map((c) => (c.type === 'elevator' && c.side !== 'C' && !twinOf(res.radio, s) ? c.name.replace(/ (derecho|izquierdo)/, '') : corto(c.name))).join(' + ')) : 'Servo suelto'; };
  const conHelice = () => propList().some((p) => p.kind !== 'edf');      // la única frase de seguridad de la pantalla: con motor y hélice, que se quite
  let panelTab = '';
  function renderPanel() {
    if (!open) return;
    const top = $('.rbox', panel) && panelTab === tab ? $('.rbox', panel).scrollTop : 0;
    panel.innerHTML = `<nav class="rtabs" role="tablist">${TABS.map(([k, i, t]) => `<button type="button" role="tab" data-tab="${k}" aria-selected="${k === tab}" class="${k === tab ? 'on' : ''}">${ic(i, 's')}<span>${t}</span></button>`).join('')}</nav><div class="rbeta"><b>Beta</b> ${conHelice() ? 'Prueba los mandos reales sin la hélice.' : 'Revisa los mandos reales antes de volar.'}</div><div class="rbox">${!res ? (err ? `<div class="rwarn red"><span>${esc(err)}</span><button type="button" data-a="retry">Reintentar</button></div>` : `<div class="rload"><span class="spin"></span> Calculando…</div>`) : res.wood ? maderaHtml() : tab === 'place' ? placeHtml() : tab === 'wire' ? wireHtml() : testHtml()}</div>`;
    paintBusy(); $('.rbox', panel).scrollTop = top; panelTab = tab;
    if (tab === 'test' && res) { degRows = $$('.rdeg', panel).map((e) => { const c = res.controls.find((q) => q.id === e.dataset.c), l = res.links.find((q) => q.ok && (q.control === c.id || (c.follows && q.control === c.follows.id))); return { c, id: c.id, sid: l && l.servo, out: $('output', e), bar: $('i', e), sv: $('small', e), t: null, ts: null }; }); paintTests(); paintPad(); dirtyPose = true; }
    paintBtn();
  }
  const errBox = () => (err ? `<div class="rwarn red"><span>${esc(err)}</span></div>` : '');
  /* «alerón derecho», «alerón izquierdo» → «alerón»: si faltan los dos lados se nombra el mando una vez */
  const sinLado = (L) => L.filter((t, i) => !L.some((q, j) => j < i && lado(q) === lado(t))).map((t) => (L.filter((q) => lado(q) === lado(t)).length > 1 ? lado(t) : t));
  const lado = (t) => t.replace(/ (derecho|izquierdo)$/, '');
  /* nombre y dato, cada uno en su elemento: juntos, el traductor los daría como «Elevator right» */
  const dato = (t) => { const m = /^(Elevador (?:derecho|izquierdo)): (.+)$/.exec(t); return m ? `<bdi>${esc(m[1])}</bdi>: <bdi>${esc(m[2])}</bdi>` : esc(t); };
  const nombres = (ids) => sinLado(ids.map(byId).filter((c) => c && !fixed(c)).map((c) => low(corto(c.name)))).join(', ');
  /* los mandos sin servo, en un aviso (los flaps, que pueden ir pegados, en el suyo) */
  const unSinServo = (L) => ['red', 'yellow'].reduce((R, lv) => {
    const G = R.filter((x) => x.code === 'no_servo' && x.level === lv); if (G.length < 2) return R;
    const uno = { ...G[0], text: `Sin servo: ${nombres(G.map((x) => x.control))}${G[0].text.replace(/^.*?no tiene servo/, '')}` }; return R.filter((x) => !G.includes(x) || x === G[0]).map((x) => (x === G[0] ? uno : x));
  }, L);
  /* qué pasa, en una frase; el resto (por qué, cómo) es la ayuda del botón que lo arregla, si lo hay. En la ficha el nombre del servo ya está en el título */
  const SOBRA = [[/ y un doblez en Z se atascaría/, ''], [/: ya están en la lista de compra/, ''], [/Vuela igual; t(?=ápalo)/, 'T'], [/; la bandeja habría que meterla con los dos trozos ya pegados/, ''],
    [/^(.+?) (?:izquierdo|derecho): se mueve junto con .+? un alambre en U de ([\d.,]+) mm.*$/, '$1: un alambre en U de $2 mm une las dos mitades.']];
  function partes(w, ficha) {
    let t = cap(SOBRA.reduce((x, [a, b]) => x.replace(a, b), corto(w.text)).replace(/^Servo de /, '')); if (ficha) t = cap(t.replace(/^[^:.]+: /, ''));
    const m = w.fix && /^(.+?\D)[.;] (.+)$/.exec(t); return m ? [`${m[1]}.`, cap(m[2])] : [t, ''];
  }
  function warnHtml(list, ficha = false) {
    const I = { red: 'alto', yellow: 'aviso', info: 'info' };
    return list.map((w) => `<div class="rwarn ${esc(w.level)}" ${w.servo ? `data-sel="${esc(w.servo)}"` : ''}><span>${ic(I[w.level] || 'aviso', 's in')} ${dato(partes(w, ficha)[0])}</span>${w.fix ? `<button type="button" data-fix="${esc(w.id)}"${tip(partes(w, ficha)[1])}>${esc(w.fix.label || 'Arreglar')}</button>` : ''}</div>`).join('');
  }
  const W = () => (res && res.warnings) || [];

  const ESPEJO = `<p class="rtwin">${ic('volteo', 's in')} ${lab('Los dos lados', 'Los cambios se copian al servo del otro lado')}</p>`;
  /* balsa: ver dónde van y elegir la postura de los del ala. Nada más: tamaño y sitio los da el plano */
  function maderaHtml() {
    const s = res.servos.find((q) => q.id === sel);
    let h = `<h4>${lab('Servos', 'Cada servo va en el hueco de su plano. Los del ala pueden ir acostados o de pie, y el plano cambia con ellos. Los mandos se prueban en impresión 3D y en foamboard.')}</h4><div class="rlist">${res.servos.map((q) => `<button type="button" data-servo="${esc(q.id)}" class="${q.id === sel ? 'on' : ''}"><i style="background:#2f80f5"></i><span><b>${esc(servoName(q))}</b><small>${esc(((CAT || {}).types || {})[q.type] ? CAT.types[q.type].short : q.type)} · ${q.pose === 'flat' ? 'acostado' : 'de pie'}</small></span></button>`).join('')}</div>`;
    if (rehace) h += '<p class="rposay"><span class="spin sm"></span> Calculando…</p>';
    if (s) {
      const fija = s.mount !== 'wing' ? '' : s.pose === 'up' ? 'Se atornilla por las orejas a su marco.' : s.type === '8mm' ? 'Es un servo plano de 8 mm: va pegado a su marco con epoxi, envuelto en cinta de papel.' : 'Sus orejas encajan en el marco. Va pegado con epoxi, envuelto en cinta de papel.';
      h += `<section class="red"><header><b>${esc(servoName(s))}</b><button type="button" class="x" data-a="unsel" aria-label="Cerrar">${ic('cerrar', 's')}</button></header>${s.mount === 'wing' ? ESPEJO : ''}${htmlPose(s, { mira, wood: true, ayuda: fija })}<div class="rrow2"><button type="button" data-a="see">${ic('acercar', 's')}<span>Acercar</span></button></div></section>`;
    }
    return h;
  }
  /* acostado, de pie o uno más pequeño acostado: brazo, cuerno y giro llegan ya buscados para esa postura */
  function ponPose(s, k) {
    const P = s.poses, o = P && P[k]; if (!o) return; if (k === s.pose) { mira = null; renderPanel(); return; }
    if (k !== 'small' && !o.fits) { mira = k; renderPanel(); return; }
    mira = null;
    if (res.wood) { const d = C.d(); if (!guardaPose(d, s.control, k)) return; rehace = true; C.commit(); C.update(); renderPanel(); status(k === 'flat' ? 'Servo acostado.' : 'Servo de pie.'); return; }
    if (!o.set) return;
    edit((r) => { for (const q of o.set) { const e = (q.kind === 'servo' ? r.servos : r.links).find((x) => x.id === q.id); if (e) merge(e, clone(q.set)); } }, k === 'up' ? 'Servo de pie.' : 'Servo acostado.'); renderPanel();
  }
  function placeHtml() {
    const n = res.servos.length, free = sim.orphans.map((id) => res.controls.find((c) => c.id === id)).filter((c) => c.side !== 'L' && !fixed(c));
    const w = W(), red = w.filter((x) => x.level !== 'info'), info = w.filter((x) => x.level === 'info'), broken = n && (res.servos.some((s) => s.ok === false) || res.links.some((l) => !l.ok));
    if (!n && solos) return `${errBox()}<div class="rload"><span class="spin"></span> Calculando…</div>`;
    let h = errBox();        // (puestos solos y todo cabe: no hay nada que decir ni que pulsar)
    if (!n || broken || !(radioOf() || {}).auto) h += autoHtml(n, broken);
    if (!n) return `${h}<h4>${lab('Servos', 'Un servo gira un brazo; el brazo empuja una varilla, y la varilla empuja el cuerno pegado al mando')}</h4><p>Ninguno</p>`;
    h += `<h4>${lab('Servos', 'Toca uno, aquí o en el avión, para ajustarlo. En el avión también se arrastra: verde, cabe; rojo, no cabe. Las piezas salen con el hueco de cada servo.')}</h4><div class="rlist">${res.servos.map((s) => { const bad = w.some((x) => x.servo === s.id && x.level === 'red') || s.ok === false; return `<button type="button" data-servo="${esc(s.id)}" class="${s.id === sel ? 'on' : ''} ${bad ? 'bad' : ''}"><i style="background:${chColor(s.ch)}">${s.ch}</i><span><b>${esc(servoName(s))}</b><small>${esc((CAT && CAT.types[s.type] || {}).short || s.name)}</small></span>${bad ? `<em>${ic('alto', 's')}</em>` : ''}</button>`; }).join('')}</div>`;
    if (free.length) h += `<div class="rfree">${free.map((c) => `<button type="button" data-add="${esc(c.id)}">${ic('nuevo', 's')}<span>Añadir servo de ${esc(low(corto(c.name).replace(/ derecho/, '')))}</span></button>`).join('')}</div>`;
    if (sel) h += editorHtml(res.servos.find((s) => s.id === sel));
    const otros = unSinServo(red.filter((x) => !sel || x.servo !== sel)); if (otros.length) h += `<h4>Por revisar</h4>${warnHtml(otros)}`;        // (los del servo elegido ya salen en su ficha)
    if (info.length || notes.length) h += `<details class="rmore"><summary>Notas (${info.length + notes.length})</summary>${warnHtml(info)}${notes.map((t) => `<div class="rwarn info"><span>${ic('info', 's in')} ${esc(t)}</span></div>`).join('')}</details>`;
    h += buyHtml();
    h += `<button type="button" class="rnone" data-a="none"${tip('Las piezas y los planos salen sin huecos para servos')}>${ic('borrar', 's')}<span>Quitar todos los servos</span></button>`;
    return h;
  }
  const autoHtml = (n, broken) => `<button type="button" class="rauto ${n && !broken ? 'again' : ''}" data-a="auto"${tip('Elige tamaño, sitio y varilla para cada mando')}><b>${ic('mejorar', 's in')} ${n ? 'Restablecer servos' : 'Poner servos'}</b>${broken ? '<small>Algún servo ya no encaja</small>' : ''}</button>`;
  const low = (s) => s.charAt(0).toLowerCase() + s.slice(1);
  /* para comprar, la medida; brazo y cuerno están en la ficha y en la hoja. Mismos nombres que en la lista de servos */
  function compra(b) {
    const que = b.what.replace(/^Alambre de acero de ([\d.,]+) mm \(en U\)$/, 'Alambre de acero en U de $1 mm'), t = corto(b.detail || '');
    if (b.group === 'cable' && b.servo) return [que, cap(t.replace(/^Servo de /, '').replace(/: el cable .*$/, ''))];
    if (b.group === 'rx') return [que, 'Mismo protocolo que tu emisora'];
    const p = /^(Una en cada punta de las varillas que trabajan torcidas: )(.+?)\. /.exec(t); if (p) return [que, p[1] + sinLado(p[2].split(', ')).join(', ')];
    const u = /^([\d.,]+ mm) de largo\. (Une .+)$/.exec(t); if (u) return [lab(esc(que), u[2]), `Largo: ${u[1]}`, 1];
    return [que, t.replace(/( mm entre agujeros)\. Brazo a .*$/, '$1').replace(/( mm de largo, de carbono) \(de acero pesa más\)\. El mando gira sobre ella\.$/, '$1')];
  }
  function buyHtml() {
    if (!res.buy || !res.buy.length) return '';
    return `<details class="rmore"><summary>${ic('comprar', 's')} Lista de compra${res.mass_g ? ` <span class="muted">· ${fmt(res.mass_g)} g</span>` : ''}</summary><table class="rbuy">${res.buy.map((b) => { const [q, t, html] = compra(b); return `<tr><td>${html ? q : esc(q)}${t ? `<small>${dato(t)}</small>` : ''}</td><td>${typeof b.qty === 'number' ? `×${fmt(b.qty)}` : esc(b.qty ?? '')}</td></tr>`; }).join('')}</table></details>`;
  }
  // dibujos para elegir agujero: brazo visto desde arriba y cuerno visto de lado
  function armSvg(s) {
    const hs = s.holes, step = Math.min(30, 150 / hs.length), top = Math.max(...hs), x = (h) => 74 + hs.indexOf(h) * step;
    return `<svg viewBox="0 0 220 56" class="rpick"><path d="M34 13 A15 15 0 0 0 34 43 L${x(top) + 9} 36 A8 8 0 0 0 ${x(top) + 9} 20Z" class="ab"/><circle cx="34" cy="28" r="6" class="ax"/>${hs.map((h) => `<g data-arm="${h}" role="button" tabindex="0" class="${Math.abs(h - s.arm.len) < 0.6 ? 'on' : ''}"><rect x="${x(h) - step / 2}" y="0" width="${step}" height="56" class="hit"/><circle cx="${x(h)}" cy="28" r="6.5"/><text x="${x(h)}" y="52">${fmt(h, 1)}</text></g>`).join('')}</svg>`;
  }
  function hornSvg(l) {
    const H = l.horn.holes, k = 15, y = (i) => 72 - i * k;
    return `<svg viewBox="0 0 220 110" class="rpick"><path d="M8 82 L110 78 L110 92 L8 92Z" class="wg"/><path d="M116 79 L214 88 L116 92Z" class="ct"/><path d="M104 80 L106 14 L126 14 L150 82Z" class="ab hn"/>${H.map((h, i) => `<g data-horn="${i}" role="button" tabindex="0" class="${Math.abs(h - l.horn.h) < 0.6 ? 'on' : ''}"><rect x="70" y="${y(i) - k / 2}" width="130" height="${k}" class="hit"/><circle cx="116" cy="${y(i)}" r="5.2"/><text x="184" y="${y(i) + 3.5}">${fmt(h, 1)} mm</text></g>`).join('')}</svg>`;
  }
  function editorHtml(s) {
    if (!s) return '';
    const l = res.links.find((q) => q.servo === s.id), c = ctlOf(s), Zn = (res.zones || {})[s.id], tw = twinOf(res.radio, s), vert = c && c.type === 'rudder', T = CAT ? CAT.types : {};
    let h = `<section class="red"><header><b>${esc(servoName(s))}</b><button type="button" class="x" data-a="unsel" aria-label="Cerrar">${ic('cerrar', 's')}</button></header>`;
    if (s.why && !W().some((w) => w.servo === s.id && w.code === 'no_fit')) h += `<div class="rwarn red"><span>${ic('alto', 's in')} ${esc(cap(s.why))}</span></div>`;
    h += warnHtml(W().filter((w) => w.servo === s.id && w.level !== 'info'), true);
    if (tw && s.mount !== 'fuselage') h += ESPEJO;
    const pide = (radioOf() || {}).auto ? null : ((radioOf() || {}).servos || []).find((q) => q.id === s.id);      // (lo recién elegido, aunque el servidor aún no conteste)
    h += htmlPose(pide && s.mount !== 'fuselage' ? { ...s, pose: pide.pose || 'up' } : s, { mira, foam: kind() === 'foamboard' });
    h += `<h5>Tamaño</h5><div class="rtypes">${(CAT ? CAT.order : []).map((k) => { const t = T[k], q = 0.62; return `<button type="button" data-type="${k}" class="${k === s.type ? 'on' : ''}" aria-pressed="${k === s.type}" data-tip="${esc(t.desc)}"><svg viewBox="0 0 40 30"><rect x="${20 - t.L * q / 2}" y="${28 - t.H * q}" width="${t.L * q}" height="${t.H * q}" rx="1.5"/><rect x="${20 - t.ears * q / 2}" y="${28 - t.ear_z * q - 2}" width="${t.ears * q}" height="1.8"/></svg><b>${esc(t.short)}</b><small>${fmt(t.torque, 1)} kg·cm</small></button>`; }).join('')}</div>`;
    h += `<h5>${lab('Ubicación', 'También se arrastra en el avión')}</h5>`;
    if (s.mount !== 'fuselage') {
      const ok = Zn && Zn.kind === 'line' ? Zn.ok || [] : [], at = s.at == null ? 0.5 : s.at;
      h += `<div class="rpos"><span>raíz</span><span>punta</span></div><div class="rzone">${ok.map(([a, b]) => `<i style="left:calc(12px + (100% - 24px) * ${a.toFixed(4)});width:calc((100% - 24px) * ${(b - a).toFixed(4)})"></i>`).join('')}<input type="range" min="0" max="1" step="0.01" value="${at}" data-pos="at" aria-label="Posición a lo largo del mando"></div>`;
      if (kind() === 'print3d') { const xc = servoXc(s); h += `<div class="rpos"><span>adelante</span><span>atrás</span></div><div class="rzone full"><i style="left:0;width:100%"></i><input type="range" min="0.15" max="0.7" step="0.01" value="${xc.v}" data-pos="xc" aria-label="Posición de delante a atrás"></div>${xc.own ? `<div class="rrow"><span>${Math.round(xc.v * 100)} % de la cuerda</span><button type="button" class="u-b u-t" data-a="xc-auto">Automático</button></div>` : ''}${xc.note ? `<div class="rwarn yellow"><span>${ic('aviso', 's in')} ${esc(xc.note)}</span></div>` : ''}`; }
    } else if (Zn && Zn.kind === 'box' && s.pos) {
      for (const [k, t] of [['x', ['morro', 'cola']], ['y', ['izquierda', 'derecha']], ['z', ['abajo', 'arriba']]]) { const [a, b] = Zn[k]; if (b - a > 1) h += `<div class="rpos"><span>${t[0]}</span><span>${t[1]}</span></div><div class="rzone full"><i style="left:0;width:100%"></i><input type="range" min="${a}" max="${b}" step="0.5" value="${s.pos[k]}" data-pos="${k}" aria-label="Posición ${k.toUpperCase()}"></div>`; }
    }
    
    h += `<h5>${lab('Agujero del brazo', 'Más afuera: más recorrido y menos fuerza')}</h5>${armSvg(s)}`;
    if (l && l.horn && l.horn.holes && c) {
      h += `<h5>${lab('Agujero del cuerno', 'Más lejos: más fuerza y menos recorrido')}</h5>${hornSvg(l)}`;
      const hp = l.horn.frame ? l.horn.side * Math.sign(l.horn.frame.n[vert ? 1 : 2] || 1) : 1;                      // (la deriva izquierda es un espejo)
      h += `<div class="rrow"><span>Cuerno</span><span class="seg2"><button type="button" data-hside="${hp}" class="${l.horn.side === hp ? 'on' : ''}" aria-pressed="${l.horn.side === hp}">${vert ? 'Derecha' : 'Arriba'}</button><button type="button" data-hside="${-hp}" class="${l.horn.side === -hp ? 'on' : ''}" aria-pressed="${l.horn.side === -hp}">${vert ? 'Izquierda' : 'Abajo'}</button></span></div>`;
    }
    if (s.pose !== 'flat' || s.mount === 'fuselage') h += `<div class="rrow"><span>Brazo</span><span class="seg2"><button type="button" data-aside="1" class="${s.arm.side > 0 ? 'on' : ''}" aria-pressed="${s.arm.side > 0}">${s.mount === 'fuselage' ? 'Derecha' : 'Un lado'}</button><button type="button" data-aside="-1" class="${s.arm.side < 0 ? 'on' : ''}" aria-pressed="${s.arm.side < 0}">${s.mount === 'fuselage' ? 'Izquierda' : 'El otro'}</button></span></div>`;
    h += `<div class="rrow"><span>Canal</span><select data-ch aria-label="Canal del receptor">${Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}" ${s.ch === i + 1 ? 'selected' : ''}>CH${i + 1}</option>`).join('')}</select></div>`;
    h += `<label class="rrow rck"><span>Invertido</span><input type="checkbox" data-rev ${s.reverse ? 'checked' : ''}></label>`;
    if (l && l.ok) h += `<div class="rnum"><span>Largo de varilla<b>${fmt(l.len, 1)} mm</b></span><span>Recorrido<b>${c ? `${fmt(-c.range[0])}° / ${fmt(c.range[1])}°` : '—'}</b></span>${l.torque ? `<span>${lab('Esfuerzo', 'Estimado, a la velocidad máxima del diseño')}<b class="${l.torque.pct > 100 ? 'r' : l.torque.pct > 70 ? 'y' : 'g'}">${fmt(l.torque.pct)} %</b></span>` : ''}</div>`;
    h += `<div class="rrow2"><button type="button" data-a="see">${ic('acercar', 's')}<span>Acercar</span></button><button type="button" data-a="del" class="del">${ic('borrar', 's')}<span>Quitar servo</span></button></div></section>`;
    return h;
  }

  // ---------------------------------------------------------------- Conectar
  const twinsCh = (ch) => res.servos.filter((s) => s.ch === ch);
  // (la lista de compra del servidor manda; si no la trae, la misma cuenta aquí)
  function ext(s) { const T0 = CAT && CAT.types[s.type], q = (res.buy || []).find((b) => b.group === 'cable' && b.servo === s.id); if ((res.buy || []).length) { const m = q && String(q.what).match(/(\d+)\s*mm/), n = q && String(q.detail || '').match(/unos (\d+)/); return { need: n ? +n[1] : 0, have: T0 ? T0.cable : 200, add: m ? +m[1] : 0 }; }
    const rx = ((res.radio || {}).electronics || {}).rx, T = CAT && CAT.types[s.type]; if (!rx || !s.frame) return null; const need = LG.cableRun(s.frame.center, [rx.x, rx.y, rx.z]), have = T ? T.cable : 200; return { need, have, add: LG.extensionFor(need, have) }; }
  const nEsc = () => Math.max(1, nProps);
  function chanRows() {
    const L = (res.channels || []).slice().sort((a, b) => a.ch - b.ch);
    return L;
  }
  function wireSvg(paper = false) {
    const R = res.servos.slice().sort((a, b) => a.ch - b.ch), chs = [...new Set([3, ...R.map((s) => s.ch), 1, 2, 4])].filter((c) => c === 3 || R.some((s) => s.ch === c)).sort((a, b) => a - b), motor = nProps > 0;
    const rowH = 40, hN = Math.max(R.length * rowH + 16, 190), W0 = 760, rxX = 306, rxW = 92, svX = 520, rxH = Math.max(150, chs.length * 27 + 34), rxY = (hN - rxH) / 2, pin = (c) => rxY + 40 + chs.indexOf(c) * 27, sy = (i) => 8 + i * rowH + (hN - 16 - R.length * rowH) / 2;
    let w = '', b = '';
    R.forEach((s, i) => {
      const y0 = pin(s.ch), y1 = sy(i) + 17, col = chColor(s.ch), e = ext(s), on = s.id === sel, x0 = rxX + rxW, mx = x0 + 34 + ((s.ch * 13) % 40);
      w += `<g class="wr ${on ? 'on' : ''}" data-servo="${esc(s.id)}"><path d="M${x0} ${y0} C${mx + 40} ${y0} ${mx} ${y1} ${svX} ${y1}" stroke="${col}"/><path d="M${x0} ${y0} C${mx + 40} ${y0} ${mx} ${y1} ${svX} ${y1}" class="hit"/>${e && e.add ? `<g transform="translate(${svX - 80},${y1 - 9})"><rect width="72" height="18" rx="9" class="ex"/><text x="36" y="12.5" class="m b">+${e.add} mm</text></g>` : ''}</g>`;
      b += `<g class="sv ${on ? 'on' : ''}" data-servo="${esc(s.id)}" tabindex="0" role="button" aria-label="${esc(servoName(s))}"><rect x="${svX}" y="${y1 - 17}" width="232" height="34" rx="7" class="bx"/><rect x="${svX}" y="${y1 - 17}" width="6" height="34" rx="3" fill="${col}"/><text x="${svX + 14}" y="${y1 - 2}" class="b">${esc(servoName(s))}</text><text x="${svX + 14}" y="${y1 + 11}" class="s">${esc((CAT && CAT.types[s.type] || {}).short || s.type)}${s.reverse ? (paper ? ' · girado al revés' : ' · invertido') : ''}</text></g>`;
    });
    const by = hN / 2, y3 = pin(3);
    const pow = motor ? `<path d="M74 ${by} H112" class="pw r"/><path d="M74 ${by + 6} H112" class="pw k"/><path d="M198 ${by - 14} C232 ${by - 14} 226 ${y3} ${rxX} ${y3}" stroke="${chColor(3)}" class="wl"/><path d="M155 ${by - 30} V${by - 58}" class="pw t"/>
      <g><rect x="122" y="${by - 88}" width="66" height="32" rx="16" class="bx mt"/><text x="155" y="${by - 68}" class="m b">Motor${nProps > 1 ? ` ×${nProps}` : ''}</text></g><g><rect x="112" y="${by - 30}" width="86" height="66" rx="8" class="bx es"/>${paper ? `<text x="155" y="${by - 4}" class="m b">Variador</text><text x="155" y="${by + 11}" class="m s">(ESC)${nEsc() > 1 ? ` ×${nEsc()}` : ''}</text><text x="155" y="${by + 25}" class="m s">con BEC 5 V</text>` : `<text x="155" y="${by + 1}" class="m b">Variador</text><text x="155" y="${by + 17}" class="m s">${nEsc() > 1 ? `×${nEsc()} · ` : ''}BEC 5 V</text>`}</g><g><rect x="8" y="${by - 26}" width="66" height="56" rx="8" class="bx ba"/>${paper || twinY(C.d()) ? `<text x="41" y="${by}" class="m b">Batería</text><text x="41" y="${by + 14}" class="m s">${paper ? 'LiPo' : ''}${twinY(C.d()) ? ' ×2' : ''}</text>` : `<text x="41" y="${by + 6}" class="m b">Batería</text>`}</g>`
      : `<path d="M150 ${by} C220 ${by} 230 ${y3} ${rxX} ${y3}" stroke="#e5534b" class="wl"/><g><rect x="40" y="${by - 30}" width="110" height="60" rx="8" class="bx ba"/><text x="95" y="${by - 3}" class="m b">Batería 4,8–6 V</text><text x="95" y="${by + 13}" class="m s">del receptor</text></g>`;
    const pins = chs.map((c) => `<g><rect x="${rxX + rxW - 16}" y="${pin(c) - 8}" width="16" height="16" rx="3" fill="${chColor(c)}"/><text x="${rxX + rxW - 22}" y="${pin(c) + 4}" class="e b">${c === 3 && !motor ? 'BAT' : 'CH' + c}</text></g>`).join('');
    return `<svg viewBox="0 0 ${W0} ${hN}" class="rwire ${paper ? 'paper' : ''}" role="img" aria-label="Esquema de conexiones">${w}${pow}<g><rect x="${rxX}" y="${rxY}" width="${rxW}" height="${rxH}" rx="10" class="bx rx"/><text x="${rxX + rxW / 2}" y="${rxY + 19}" class="m b">Receptor</text></g>${pins}${b}</svg>`;
  }
  const wireKey = '<div class="rkey"><span><i style="background:#6b4a2f"></i>marrón o negro = −</span><span><i style="background:#e5534b"></i>rojo = + 5 V</span><span><i style="background:#ffb13d"></i>naranja, amarillo o blanco = señal</span></div>';
  const wireKeyMin = '<div class="rkey"><span><i style="background:#6b4a2f"></i>−</span><span><i style="background:#e5534b"></i>+ 5 V</span><span><i style="background:#ffb13d"></i>señal</span></div>';
  const chName = (c) => { const L = (c.servos || []).map((id) => res.servos.find((s) => s.id === id)).filter(Boolean).map(servoName); return L.length ? [...new Set(L)].join(' + ') : c.name; };
  /* Un mando con una sola palanca va con peso ±100: que el alerón que baja se mueva menos se pone con el diferencial de la mezcla (en EdgeTX
     recorta el lado negativo de la palanca si es +, y el positivo si es −), no subiendo el peso por encima de 100. */
  const diffPct = () => Math.round((+res.radio.diff || 0) * 100);
  const isAil = (c) => (c.inputs || []).length === 1 && c.inputs[0].src === 'ail';
  const inputTxt = (c, i) => (c.inputs.length === 1 && Math.abs(i.weight) > 100 ? String(i.text || '').replace(/[+−-]?\s*\d+(?:[.,]\d+)?\s*%/, `${i.weight < 0 ? '−' : '+'}100 %`) : i.text || `${i.src} ${i.weight} %`);
  /* en pantalla, lo que se copia a la emisora; las explicaciones, al pedirlas. En la hoja impresa van escritas */
  function chanMin() {
    return `<table class="rch-t"><thead><tr><th>Canal</th><th>Servo</th><th>${lab('Mezcla', 'Lo que se pone en la página Mezclas de la emisora. Diferencial: el alerón que baja se mueve menos. Invertido: INV en la página Salidas.')}</th></tr></thead><tbody>${chanRows().map((c) => `<tr class="${c.servos && c.servos.includes(sel) ? 'on' : ''}" ${c.servos && c.servos[0] ? `data-servo="${esc(c.servos[0])}"` : ''}><td><i style="background:${chColor(c.ch)}">${c.ch}</i></td><td>${esc(chName(c))}${c.servos && c.servos.length > 1 ? '<small>Cable en Y</small>' : ''}</td><td>${lab((c.inputs || []).map((i) => esc(inputTxt(c, i))).join('<br>') || '—', c.note)}${isAil(c) && diffPct() ? `<small>Diferencial ${c.inputs[0].weight < 0 ? '−' : ''}${diffPct()}</small>` : ''}${c.reverse ? '<small class="y">Invertido</small>' : ''}</td></tr>`).join('')}</tbody></table>`;
  }
  function chanTable() {
    return `<table class="rch-t"><thead><tr><th>Canal</th><th>Mueve</th><th>En la emisora</th></tr></thead><tbody>${chanRows().map((c) => `<tr class="${c.servos && c.servos.includes(sel) ? 'on' : ''}" ${c.servos && c.servos[0] ? `data-servo="${esc(c.servos[0])}"` : ''}><td><i style="background:${chColor(c.ch)}">${c.ch}</i></td><td>${esc(chName(c))}${c.servos && c.servos.length > 1 ? '<small>dos servos con un cable en Y</small>' : ''}</td><td>${(c.inputs || []).map((i) => esc(inputTxt(c, i))).join('<br>') || '—'}${isAil(c) && diffPct() ? `<small>Diferencial (Dif.) ${c.inputs[0].weight < 0 ? '−' : ''}${diffPct()}: el que baja se mueve menos</small>` : ''}${c.reverse ? '<small class="y">Salidas: dirección invertida (INV)</small>' : ''}${c.note ? `<small>${esc(c.note)}</small>` : ''}</td></tr>`).join('')}</tbody></table>`;
  }
  function txSteps() {
    const r = res.radio, inv = chanRows().filter((c) => c.reverse).map((c) => 'CH' + c.ch), ex = Math.round((+(r.expo || {}).ail || 0) * 100);
    return `<ol class="rtx"><li><b>Modelo nuevo.</b> Tecla <kbd>SYS</kbd>/<kbd>MDL</kbd> → «Selec. modelo» → crear, tipo avión, modo ${r.mode === 1 ? 1 : 2}. El orden de canales de la TX16S es <b>AETR</b>: alerón, elevador, gas, timón.</li>
      <li><b>Entradas</b> (Inputs): una por palanca, con peso 100${ex ? ` y <b>expo ${ex}</b> para que sea suave cerca del centro` : ''}. Deja el gas sin expo.</li>
      <li><b>Mezclas</b> (Mixes): en cada canal pon lo que dice la tabla de arriba.</li>
      <li><b>Salidas</b> (Outputs): ${inv.length ? `pon la dirección en <b>INV</b> en ${inv.join(', ')}` : 'deja todas en normal'}. Si un mando se pasa, baja ahí su mínimo y su máximo.</li>
      <li><b>Seguridad:</b> sin hélice la primera vez. Enciende la emisora <b>antes</b> que el avión, y prueba el corte de gas.</li></ol>`;
  }
  function wireHtml() {
    if (!res.servos.length && solos) return `${errBox()}<div class="rload"><span class="spin"></span> Calculando…</div>`;
    if (!res.servos.length) return errBox() + autoHtml(0);
    const ex = res.servos.map((s) => [s, ext(s)]).filter(([, e]) => e && e.add), by = {}; for (const [, e] of ex) by[e.add] = (by[e.add] || 0) + 1;
    const largo = ex.length && ex.reduce((a, b) => (b[1].need > a[1].need ? b : a))[1];
    return `${errBox()}<h4>${lab('Canales', 'Toca un canal o un cable para ver su servo en el avión')}</h4>${chanMin()}
      <h4>${lab('Colores del cable', 'Negativo: marrón o negro. Señal: naranja, amarillo o blanco.')}</h4>${wireKeyMin}
      ${ex.length ? `<h4>${lab('Alargadores', `El más largo: ${fmt(Math.ceil(largo.need / 10) * 10)} mm hasta el receptor; el servo trae ${fmt(largo.have)} mm`)}</h4><div class="rexs">${Object.entries(by).map(([k, n]) => `<span><b>${n} × ${k} mm</b></span>`).join('')}</div>` : ''}
      ${warnHtml(W().filter((w) => /channel/.test(w.code)))}
      <details class="rmore"><summary>${ic('emisora', 's')} Configuración de la TX16S</summary>${txSteps()}</details>
      <button type="button" class="rprint" data-a="print">${ic('papel', 's')}<span>Imprimir hoja</span></button>`;
  }
  function printSheet() {
    let p = $('#radio-paper'); if (!p) { p = document.createElement('div'); p.id = 'radio-paper'; document.body.append(p); }
    p.innerHTML = `<h1>Conexiones · ${esc(C.d().name || 'Avión')}</h1>${wireSvg(true)}${wireKey}<h2>Canales</h2>${chanTable()}<h2>Servos y varillas</h2><table class="rch-t"><thead><tr><th>Servo</th><th>Tamaño</th><th>Agujero del brazo</th><th>Agujero del cuerno</th><th>Varilla de mando</th><th>Alargador</th></tr></thead><tbody>${res.servos.map((s) => { const l = res.links.find((q) => q.servo === s.id) || {}, e = ext(s); return `<tr><td>${esc(servoName(s))} (CH${s.ch})</td><td>${esc(s.name || s.type)}</td><td>${fmt(s.arm.len, 1)} mm</td><td>${l.horn ? fmt(l.horn.h, 1) + ' mm' : '—'}</td><td>${l.len ? fmt(l.len, 1) + ' mm' : '—'}</td><td>${e && e.add ? e.add + ' mm' : 'no'}</td></tr>`; }).join('')}</tbody></table><h2>En la TX16S</h2>${txSteps()}`;
    document.body.classList.add('radio-printing');
    const done = () => { document.body.classList.remove('radio-printing'); removeEventListener('afterprint', done); };
    addEventListener('afterprint', done); window.print();
  }

  // ---------------------------------------------------------------- Probar
  const GUIDE = [
    ['ail', { ail: 1 }, 'Alerones a la derecha', (c) => (c.some((q) => q.type === 'elevon') ? '¿El elevón derecho sube y el izquierdo baja?' : '¿El alerón derecho sube y el izquierdo baja?')],
    ['ele', { ele: 1 }, 'Elevador hacia atrás', (c) => (c.some((q) => q.type === 'elevator' && q.mix.ele < 0) ? '¿El borde de atrás del canard baja?' : c.some((q) => q.type === 'elevon') ? '¿Los dos elevones suben?' : c.some((q) => q.type === 'ruddervator') ? '¿Las dos mitades de la cola suben?' : '¿El elevador sube?')],
    ['rud', { rud: 1 }, 'Timón a la derecha', (c) => (c.some((q) => q.type === 'ruddervator') ? '¿Los bordes de atrás de la cola van a la derecha?' : '¿El timón va a la derecha?')],
    ['flap', { flap: 1 }, 'Flaps abajo', () => '¿Los dos flaps bajan a la vez?'],
  ];
  const guideSteps = () => GUIDE.filter((g) => hasFn(g[0]));
  function setGuide(i) { const S = guideSteps(); stopTest(false); if (i >= S.length) { guide = { done: true, st: NEUTRAL() }; } else guide = { i, st: { ...NEUTRAL(), ...S[i][1] }, bad: guide && guide.bad }; cam('pilot'); renderPanel(); }
  // «va al revés»: se le da la vuelta a los servos de esa función
  function flipFn(fn) {
    const ids = new Set(res.links.filter((l) => { const c = res.controls.find((q) => q.id === l.control); return c && c.mix && c.mix[fn]; }).map((l) => l.servo));
    // sólo los que de verdad van al revés: invertir la pareja entera pasaba el fallo de un lado al otro (revisión del 23 dic)
    const bad = new Set(W().filter((w) => w.code === 'reversed' && ids.has(w.servo)).map((w) => w.servo));
    if (!bad.size) { toast('Aquí el sentido es correcto. Si falla en el avión real, invierte ese canal en la emisora.', 'warn'); return; }
    edit((r) => { for (const s of r.servos) if (bad.has(s.id)) s.reverse = !s.reverse; }, 'Giro invertido.');
  }
  function guideHtml() {
    const S = guideSteps();
    if (!guide) return `<button type="button" class="rguide" data-a="guide"${tip('Una pregunta por mando: si se mueve hacia el lado correcto')}><b>${ic('listo', 's in')} Comprobar sentidos</b></button>`;
    const back = W().filter((w) => w.code === 'reversed'); if (guide.done && back.length) return `<div class="rcard"><b>Mando al revés</b>${warnHtml(back)}<div class="rrow2"><button type="button" data-a="guide-x">Cerrar</button></div></div>`;
    if (guide.done) return `<div class="rcard ok"><b>${ic('listo', 's in')} Sentidos correctos</b><p>Repítelo en el avión real, visto desde atrás.</p><div class="rrow2"><button type="button" data-a="guide-x">Cerrar</button></div></div>`;
    const g = S[guide.i], cs = res.controls.filter((c) => c.mix && c.mix[g[0]]);
    return `<div class="rcard"><small>${guide.i + 1} de ${S.length} · visto desde atrás</small><b>${esc(g[2])}</b><p class="q">${esc(g[3](cs))}</p><div class="rrow2"><button type="button" class="yes" data-a="guide-yes">${ic('listo', 's')}<span>Sí</span></button><button type="button" class="no" data-a="guide-no">${ic('cerrar', 's')}<span>No</span></button></div><button type="button" class="lnk" data-a="guide-x">Salir</button></div>`;
  }
  const byId = (id) => res.controls.find((c) => c.id === id);
  function testHtml() {
    const n = res.servos.length;
    let h = errBox();
    if (!n && !solos) h += autoHtml(0);
    else if (sim.orphans.some((id) => !fixed(byId(id)))) h += `<div class="rwarn yellow"><span>${ic('aviso', 's in')} Sin servo: ${esc(nombres(sim.orphans))}</span></div>`;
    h += `<div class="rtests">${Object.entries(TESTS).filter(([, T]) => can(T)).map(([k, T]) => `<button type="button" data-test="${k}" class="${T.wide ? 'w' : ''}">${ic(T.i, 's')}<span>${T.t}</span></button>`).join('')}</div>${guideHtml()}
      <h4>Ángulos</h4><div class="rdegs">${res.controls.filter((c) => !fixed(c)).map((c) => `<div class="rdeg" data-c="${esc(c.id)}"><span>${esc(corto(c.name))}</span><output>0°</output><div class="bar"><i></i></div><small></small></div>`).join('')}</div>
      ${warnHtml(W().filter((w) => ['reversed', 'bind'].includes(w.code)))}
      <h4>${lab('Emisora', 'Conéctala por USB y enciéndela. En su pantalla elige «Joystick USB» y mueve una palanca.')}</h4><div class="rpad"></div>
      <h4>${lab('Palancas', 'Teclado: W A S D, palanca izquierda; flechas, palanca derecha; espacio, centrar')}</h4><div class="rrow"><span>${lab('Modo', 'Modo 1: gas a la derecha. Modo 2: gas a la izquierda.')}</span><span class="seg2"><button type="button" data-mode="1" class="${sticks.mode === 1 ? 'on' : ''}" aria-pressed="${sticks.mode === 1}">1</button><button type="button" data-mode="2" class="${sticks.mode === 2 ? 'on' : ''}" aria-pressed="${sticks.mode === 2}">2</button></span></div>`;
    if (C.hasReal() && kind() === 'print3d') h += `<div class="rrow"><span>Avión</span><span class="seg2"><button type="button" data-real="0" class="${C.isReal() ? '' : 'on'}" aria-pressed="${!C.isReal()}">Vista previa</button><button type="button" data-real="1" class="${C.isReal() ? 'on' : ''}" aria-pressed="${!!C.isReal()}">Piezas reales</button></span></div>`;
    return h;
  }
  function paintPad() {
    const e = $('.rpad', panel); if (!e || tab !== 'test') return;
    const s = padUi || (sticks && sticks.pad()); let h;
    if (!s || !s.supported) h = '<p>Este navegador no lee emisoras USB. Usa Chrome o Firefox.</p>';
    else if (!s.pad) h = '<p>Sin conectar</p>';
    else if (s.cal) h = `<div class="rcard"><small>Calibrar · ${s.cal.i + 1} de ${s.cal.n}</small><b>${esc(s.cal.title)}</b><p>${esc(s.cal.help)}</p>${bars(s.pad.ch)}<div class="rrow2"><button type="button" data-a="cal-skip">Saltar</button><button type="button" data-a="cal-x">Cancelar</button></div></div>`;
    else h = `<p class="${s.using ? 'g' : ''}"><b>${ic('listo', 's in')} ${s.pad.radio ? 'Emisora conectada' : 'Mando conectado'}</b>${s.using ? '' : '. Mueve una palanca.'}</p>${s.pad.armed || !nProps ? '' : '<p class="y">Baja el gas para activarlo.</p>'}${bars(s.pad.ch)}
      <p class="muted">${s.pad.calibrated ? 'Calibrada' : 'Orden AETR'}</p>${(s.pad.notes || []).map((t) => `<p class="y">${esc(t)}</p>`).join('')}<div class="rrow2"><button type="button" data-a="cal"${tip('Si una palanca mueve otro mando o va al revés. Tarda 20 segundos.')}>${ic('calibrar', 's')}<span>Calibrar</span></button>${s.pad.calibrated ? '<button type="button" data-a="cal-reset">Quitar calibración</button>' : ''}</div>`;
    e.innerHTML = h; padBars = $$('.rbars i', e);
  }
  let padBars = [];
  const bars = (ch) => `<div class="rbars">${ch.map((v, i) => (v == null ? '' : `<span><i data-k="${i}" style="height:${((v + 1) * 50).toFixed(0)}%"></i><small>${i + 1}</small></span>`)).join('')}</div>`;
  setInterval(() => { if (!open || tab !== 'test' || !padBars.length || !sticks) return; const p = sticks.pad().pad; if (p) for (const b of padBars) { const v = p.ch[+b.dataset.k]; if (v != null) b.style.height = `${((v + 1) * 50).toFixed(0)}%`; } }, 60);

  // ---------------------------------------------------------------- franja de abajo: palancas o esquema
  function renderDock() {
    if (!open) return;
    dock.className = 'rd-' + tab;
    if (tab === 'test') { if (!$('.rsthost', dock)) { dock.innerHTML = '<div class="rsay"></div>'; dock.append(sticks.el.parentElement); } moveSay = ''; }
    else { const host = $('.rsthost', dock); if (host) host.remove(); dock.innerHTML = tab === 'wire' && res && res.servos.length ? wireSvg() : ''; }
    const show = tab === 'test' || !!dock.innerHTML; dock.hidden = !show;
    const h = show ? dock.offsetHeight : 0; view.setInsets({ right: 0, bottom: h ? h + 14 : 0 }); lensSync();
  }
  const select = (id, look = false) => { sel = id; mira = null; clearZone(); if (sel && tab === 'place') showZone(sel); renderPanel(); renderDock(); paintSel(); labels(); if (look) cam('sel');
    const e = $('.red', panel), b = $('.rbox', panel); if (e && b) { const y = e.getBoundingClientRect().top, q = b.getBoundingClientRect(); if (y > q.bottom - 260) b.scrollTop += y - (q.top + q.height * 0.3); } };
  dock.addEventListener('click', (e) => { const g = e.target.closest('[data-servo]'); if (g) select(g.dataset.servo === sel ? null : g.dataset.servo); });
  panel.addEventListener('click', (e) => {
    const t = e.target.closest('button,[data-servo],[data-arm],[data-horn],[data-sel]'); if (!t) return;
    const D = t.dataset, s = res && res.servos.find((q) => q.id === sel), l = s && res.links.find((q) => q.servo === s.id);
    if (D.tab) return setTab(D.tab);
    if (s && D.pose) return ponPose(s, D.pose);
    if (D.fix) { const w = W().find((q) => String(q.id) === D.fix); return applyFix(w && w.fix); }
    if (D.add) return addServo(D.add);
    if (D.servo) return select(D.servo === sel && tab !== 'wire' ? null : D.servo);
    if (D.test) return test && test.id === D.test ? stopTest() : startTest(D.test);
    if (D.mode) { sticks.setMode(+D.mode); if (radioOf()) edit((r) => { r.mode = +D.mode; }); return renderPanel(); }
    if (D.real) { C.setReal(D.real === '1'); return renderPanel(); }
    if (s && D.type) return patch(s.id, { type: D.type, arm: { len: nearest(CAT.types[D.type].holes, s.arm.len) } }, null, 'Servo cambiado.');
    if (s && D.arm) return patch(s.id, { arm: { len: +D.arm } });
    if (s && l && D.horn) return patch(s.id, null, { horn: { h: l.horn.holes[+D.horn], hole: +D.horn } });
    if (s && D.hside) return patch(s.id, null, { horn: { side: +D.hside } });
    if (s && D.aside) return patch(s.id, { arm: { side: +D.aside } });
    if (D.sel && !D.a) return select(D.sel);
    switch (D.a) {
      case 'auto': return auto().catch(() => {});
      case 'retry': err = ''; resKey = ''; renderPanel(); return check(true);
      case 'unsel': return select(null);
      case 'see': return cam('sel');
      case 'del': return removeServo(sel);
      case 'none': C.d().radio = { on: false }; sel = null; notes = []; C.commit(); C.update(); check(true); return status('Servos quitados.');
      case 'xc-auto': if (s) xcEnMando(C.d(), s.id, null); return s && patch(s.id, { xc: null }, null, 'Posición automática.');
      case 'print': return printSheet();
      case 'guide': return setGuide(0);
      case 'guide-yes': return setGuide(guide.i + 1);
      case 'guide-no': return flipFn(guideSteps()[guide.i][0]);
      case 'guide-x': guide = null; sticks.set(NEUTRAL(), 'guia'); return renderPanel();
      case 'cal': sticks.calibrate(); return paintPad();
      case 'cal-skip': return sticks.skipCal();
      case 'cal-x': return sticks.cancelCal();
      case 'cal-reset': return sticks.resetCal();
      default: return undefined;
    }
  });
  panel.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target.closest('g[role=button]')) { e.preventDefault(); e.target.closest('g').dispatchEvent(new MouseEvent('click', { bubbles: true })); } });
  const nearest = (a, v) => a.reduce((m, x) => (Math.abs(x - v) < Math.abs(m - v) ? x : m), a[0]);
  panel.addEventListener('input', (e) => { const k = e.target.dataset.pos; if (k && k !== 'xc' && sel) { const s = res.servos.find((q) => q.id === sel); previewAt(s, k === 'at' ? { at: +e.target.value } : { pos: { ...s.pos, [k]: +e.target.value } }); } });
  panel.addEventListener('change', (e) => {
    const t = e.target, s = res && res.servos.find((q) => q.id === sel); if (!s) return;
    if (t.dataset.pos === 'xc') { xcEnMando(C.d(), s.id, +t.value); return patch(s.id, { xc: +t.value }, null, 'Servo movido.'); }
    if (t.dataset.pos) return dropAt(s, t.dataset.pos === 'at' ? { at: +t.value } : { pos: { ...s.pos, [t.dataset.pos]: +t.value } });
    if (t.dataset.ch != null) return patch(s.id, { ch: +t.value }, null, 'Canal cambiado.');
    if (t.dataset.rev != null) return patch(s.id, { reverse: t.checked }, null, t.checked ? 'Giro invertido.' : 'Giro normal.');
  });

  // ---------------------------------------------------------------- arrastrar servos en el avión
  let zone = null, drag = null, ghost = null;
  function clearZone() { dispose(GZ); zone = null; ghost = null; }
  const zoneMat = { ok: new THREE.MeshBasicMaterial({ color: 0x4fd07a, transparent: true, opacity: 0.8, depthTest: false }), no: new THREE.MeshBasicMaterial({ color: 0xe5534b, transparent: true, opacity: 0.7, depthTest: false }), box: new THREE.MeshBasicMaterial({ color: 0x4fd07a, transparent: true, opacity: 0.16, depthTest: false, depthWrite: false }) };
  function showZone(id) {
    clearZone(); const Q = res && (res.zones || {})[id]; if (!Q) return; zone = { id, ...Q };
    if (Q.kind === 'line') {
      const seg = (t0, t1, m, r) => { const a = lerp(Q.a, Q.b, t0), b = lerp(Q.a, Q.b, t1), L = LG.len(LG.sub(b, a)); if (L < 0.5) return; const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, L, 8).rotateX(Math.PI / 2).translate(0, 0, L / 2), m); o.position.copy(V(a)); o.quaternion.setFromUnitVectors(Z, V(LG.sub(b, a)).normalize()); o.renderOrder = 6; GZ.add(o); };
      let t = 0; for (const [a, b] of [...(Q.ok || [])].sort((x, y) => x[0] - y[0])) { seg(t, a, zoneMat.no, 1.6); seg(a, b, zoneMat.ok, 2.4); t = Math.max(t, b); } seg(t, 1, zoneMat.no, 1.6);      // (sin encimarlos: con transparencia, el rojo podía tapar al verde)
    } else { const s = res.servos.find((q) => q.id === id), c = ['x', 'y', 'z'].map((k) => (Q[k][0] + Q[k][1]) / 2), z = ['x', 'y', 'z'].map((k, i) => Math.max(4, Q[k][1] - Q[k][0]) + (s && s.frame ? boxDim(s.frame, i) : 0)); const o = new THREE.Mesh(box(...z), zoneMat.box); o.position.set(...c); o.renderOrder = 6; GZ.add(o); }
    view.req();
  }
  const boxDim = (F, i) => Math.abs(F.u[i]) * F.box.L + Math.abs(F.v[i]) * F.box.W + Math.abs(F.w[i]) * F.box.H;
  const lerp = (a, b, t) => [0, 1, 2].map((i) => a[i] + (b[i] - a[i]) * t);
  const fits = (Q, q) => (Q.kind === 'line' ? (Q.ok || []).some(([a, b]) => q.at >= a - 1e-6 && q.at <= b + 1e-6) : true);
  // mientras se arrastra: el servo va detrás del dedo, verde si cabe y rojo si no; al soltar, el servidor lo resuelve de verdad
  function previewAt(s, q) {
    if (!s || !s.frame) return;
    const Q = (res.zones || {})[s.id]; if (!Q) return;
    const g = rig.servos.get(s.id), a = rig.arms.get(s.id), ok = fits(Q, q), d = Q.kind === 'line' ? LG.sub(lerp(Q.a, Q.b, q.at), lerp(Q.a, Q.b, s.at == null ? 0.5 : s.at)) : [q.pos.x - s.pos.x, q.pos.y - s.pos.y, q.pos.z - s.pos.z];
    g.position.copy(V(LG.add(s.frame.o, d))); if (a) a.position.copy(V(LG.add(s.frame.shaft.o, d)));
    recolor(g.userData.body[0], ok ? mat('okb', 0x35b765, { emissive: 0x0b3a1c }) : M.bad());
    for (const l of res.links) if (l.servo === s.id) { const r = rig.rods.get(l.id); if (r) r.visible = false; }
    view.req(); return ok;
  }
  function dropAt(s, q) {
    const Q = (res.zones || {})[s.id];
    if (q.at != null) {
      if (Q && !fits(Q, q)) { const e = (Q.ok || []).flat(); if (e.length) { const n = nearest(e, q.at); toast('No cabe ahí: movido al sitio válido más cercano.', 'warn'); q = { at: n }; } }
      return patch(s.id, { at: Math.round(q.at * 1000) / 1000, pos: null }, { horn: { at: null } }, 'Servo movido.');            // el cuerno le sigue, para que la varilla quede recta
    }
    const p = {}; for (const k of ['x', 'y', 'z']) p[k] = Math.round(q.pos[k] * 10) / 10;
    return patch(s.id, { pos: p }, null, 'Servo movido.');
  }
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function aim(e) { const r = layer.getBoundingClientRect(); ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(ndc, view.camera); }
  function pick(e) { if (!rig) return null; aim(e); const h = ray.intersectObjects([...rig.servos.values()].map((g) => g.userData.hit), false)[0]; return h ? h.object.userData.servo : null; }
  // parámetro de la recta a→b más cercano al rayo
  function onLine(Q) { const o = ray.ray.origin.toArray(), u = ray.ray.direction.toArray(), v = LG.sub(Q.b, Q.a), w = LG.sub(Q.a, o), a = LG.dot(v, v), b = LG.dot(v, u), d = LG.dot(v, w), e = LG.dot(u, w), k = a - b * b; return clamp(Math.abs(k) < 1e-6 ? 0.5 : (b * e - d) / k, 0, 1); }
  const pl = new THREE.Plane(), hitP = new THREE.Vector3();
  layer.addEventListener('pointerdown', (e) => {
    drag = null; if (e.button) return;
    const id = pick(e); if (!id) { drag = { tap: [e.clientX, e.clientY] }; return; }
    if (tab !== 'place') { drag = { tap: [e.clientX, e.clientY], id }; return; }
    e.stopImmediatePropagation(); layer.setPointerCapture(e.pointerId); orbit.enabled = false;
    const s = res.servos.find((q) => q.id === id); if (sel !== id) select(id);
    const Q = (res.zones || {})[id]; drag = { id, s, Q, p0: [e.clientX, e.clientY], moved: false };
    if (Q && Q.kind === 'line') drag.off = (s.at == null ? 0.5 : s.at) - onLine(Q);
    else if (Q && s.frame) { const n = view.camera.getWorldDirection(new THREE.Vector3()); drag.free = Math.abs(n.z) > 0.35 ? 'xy' : 'xz'; pl.setFromNormalAndCoplanarPoint(drag.free === 'xy' ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(0, 1, 0), V([s.pos.x, s.pos.y, s.pos.z])); drag.h0 = ray.ray.intersectPlane(pl, new THREE.Vector3()); }
  }, true);
  layer.addEventListener('pointermove', (e) => {
    if (!drag || !drag.s) { if (!e.buttons) layer.style.cursor = pick(e) ? (tab === 'place' ? 'grab' : 'pointer') : ''; return; }
    if (!drag.moved && Math.hypot(e.clientX - drag.p0[0], e.clientY - drag.p0[1]) < 5) return;
    if (!drag.moved) view.labelSetVisible('radio', false); drag.moved = true; layer.style.cursor = 'grabbing'; aim(e);
    if (!drag.Q) return;
    if (drag.Q.kind === 'line') drag.to = { at: clamp(onLine(drag.Q) + drag.off, 0, 1) };
    else if (drag.h0 && ray.ray.intersectPlane(pl, hitP)) { const q = { ...drag.s.pos }, dd = { x: hitP.x - drag.h0.x, y: hitP.y - drag.h0.y, z: hitP.z - drag.h0.z }; for (const k of drag.free) q[k] = clamp(q[k] + dd[k], drag.Q[k][0], drag.Q[k][1]); drag.to = { pos: q }; }
    if (drag.to) previewAt(drag.s, drag.to);
  });
  const drop = (e) => {
    const g = drag; drag = null; orbit.enabled = open; if (!g) return;
    if (g.s) { layer.style.cursor = ''; view.labelSetVisible('radio', true); if (g.moved && g.to) dropAt(g.s, g.to); return; }
    if (g.tap && e.type === 'pointerup' && Math.hypot(e.clientX - g.tap[0], e.clientY - g.tap[1]) < 6) { if (g.id && tab === 'test') { lensHold = lensOn = true; lensId = g.id; lensSync(); } else if (g.id) select(g.id); else if (sel && tab !== 'test') select(null); }
  };
  layer.addEventListener('pointerup', drop); layer.addEventListener('pointercancel', drop);

  // ---------------------------------------------------------------- API
  const api = {
    open: (t) => { setOpen(true, t); return true; }, close: () => { setOpen(false); return false; }, tab: (t) => { if (t) { if (!open) setOpen(true, t); else setTab(t); } return tab; },
    auto, settled, masses,
    // set('ail_R', {type:'5g'}) · set('l_ail_R', {horn:{h:16}}) · set('radio', {mode:1})
    async set(id, p) { edit((r) => { if (id === 'radio') return merge(r, clone(p)); const o = r.servos.find((q) => q.id === id) || r.links.find((q) => q.id === id); if (!o) throw new Error('no existe: ' + id); return merge(o, clone(p)); }); await settled(); return clone(radioOf()); },
    // mueve las palancas ya mismo (sin esperar al siguiente fotograma) y devuelve los grados de cada mando
    stick(v) { if (!open || tab !== 'test') { setOpen(true, 'test'); setTab('test'); } test = null; guide = null; bind(); sticks.set({ ...NEUTRAL(), ...(v || {}) }); dirtyPose = false; pose(sticks.value()); return clone(ang); },
    angles: () => ({ controls: clone(ang), servos: sims ? clone(sims.r.servos) : {}, rods: sims ? clone(sims.r.rods) : {} }),
    warnings: () => clone(W()), select, fix: (id) => applyFix((W().find((w) => w.id === id) || {}).fix),
    test: (id) => (id ? startTest(id) : stopTest()), sticks: () => sticks, pad: () => sticks && sticks.pad(),
    state: () => ({ open, tab, busy: busy > 0, err, sel, ready: !!res && resKey === keyOf() && !busy, servos: res ? res.servos.length : 0, controls: res ? res.controls.length : 0, moving: bound ? bound.items.length : 0, splits: bound ? bound.splits.length : 0, source: view.altOn ? 'foam' : view.isReal ? 'real' : 'preview', sentence: sims ? sims.say : null, effect: sims ? sims.eff : null, bound: sims ? sims.r.bound.slice() : [], stick: sticks ? sticks.value() : null, input: sticks ? sticks.source : '', props: bound ? bound.props.length : 0, propAngle: bound && bound.props[0] ? bound.props[0].rotation.x : null, lite, test: test && test.id, guide: guide && (guide.done ? 'done' : guide.i) }),
    pause: (v) => { paused = !!v; return paused; }, step: (s = 0.016) => { for (let k = Math.max(1, Math.round(s / 0.016)); k > 0; k--) frame(0.016); return sticks ? sticks.value() : null; },
    perf: (reset) => { const o = { n: perf.n, mean: perf.n ? perf.sum / perf.n : 0, max: perf.max }; if (reset) perf = { n: 0, sum: 0, max: 0 }; return o; },
    check: () => (res ? clone(res) : null), _rig: () => rig,
    // mallas que mueve cada mando, para las pruebas
    meshes: () => (bound ? bound.items.map((t) => ({ control: res.controls[t.i].id, ids: t.get().map((o) => o.userData.id).filter(Boolean), objs: t.get() })) : []),
    // la llama updateAll() de plane.js cada vez que cambia el diseño
    sync() { paintBtn(); if (!open) { later(); return; } if (panel.classList.contains('bal') !== wood()) { setOpen(false); return; } if (wood()) { deMadera(); return; } if (arrows) makeArrows(); if (resKey !== keyOf()) check(); },
  };
  paintBtn();
  return api;
}
