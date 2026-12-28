import { partTools } from './partTools.js?v=5';
// Taller de aviones RC — clic derecho (anexo 3 §B): averigua qué hay bajo el ratón (semiala o trozo, mando, cola, deriva, fuselaje,
// cápsula, deriva de punta, costilla, larguero, junta, pieza real o fila de la lista de piezas) y abre un menú contextual con
// secciones Agregar / Cambiar / Ver, más la tarjeta de propiedades (props.js). Clic derecho SIN arrastrar: si se arrastra, la
// cámara se mueve como siempre. Usa las funciones de vista y selección que ya existen (window.plane.viewMode, select, section…).
import { THREE } from './view3d.js?v=6';
import { esc, fmt, status, toast } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { surf, chordAt, xleAt, axisLen, cutsOf, ribStations, sectionRing, isFW, isOn, clamp, KIND_LABEL, getPath, setPath, kindLabel, toFlat, tipOf, twinFins, layoutOf, roleOf, isWingKind, effective } from './geom.js?v=3';
import {
  CTRL_TYPES, CTRL_ORDER, TAIL_CTRL, STRUCT_MODES, SPAR_KINDS, sparKindOf, listControls, controlAt, controlById, addControl as addCtrlModel,
  setControlType, setControlProps, setStructureMode, setSparKind, structModeId, ctrlTypeId, ribList, r1, DEFAULT_SERVO,
} from './ctrlmodel.js?v=2';
import { createProps, propsSpec, structSvg, sparSvg } from './props.js?v=4';

// hoja de estilos propia (así no hay que tocar index.html ni plane.css)
(function css() {
  if (document.getElementById('ctxmenu-css')) return;
  const l = document.createElement('link');
  l.id = 'ctxmenu-css'; l.rel = 'stylesheet'; l.href = new URL('./ctxmenu.css?v=3', import.meta.url).href;
  document.head.append(l);
})();

const SURFS = ['wing', 'wing2', 'wing3', 'htail', 'vtail'];
// partes del cuerpo (v3): grupo de la pieza → tipo de elemento, y de qué selector de «Armar por partes» sale
const BODY = { canopy: 'canopy', cowl: 'cowl', nacelle: 'engine', duct: 'engine', gear: 'gear', wheel: 'gear', float: 'gear', strut: 'strut', boom_mount: 'boom' };
const BODY_X = { prop: 'engine', motor: 'engine', edf: 'engine', tube: 'boom', wire: 'gear', axle: 'gear' };
const PART_OF = { canopy: 'canopy', cowl: 'cowl', engine: 'engines', gear: 'gear', strut: 'struts', boom: 'fuselage', fuselage: 'fuselage', htail: 'tail', vtail: 'tail' };
const BODY_SUB = { canopy: 'Cabina', cowl: 'Carenado del motor', engine: 'Motor', gear: 'Tren de aterrizaje', strut: 'Montante', boom: 'Tubo de cola' };
// superficie a la que pertenece cada grupo de pieza (también los mandos nuevos: flap, flaperón, spoiler…)
const SURF_OF = {
  wing: 'wing', aileron: 'wing', elevon: 'wing', flap: 'wing', flaperon: 'wing', spoiler: 'wing', control: 'wing',
  htail: 'htail', elevator: 'htail', vtail: 'vtail', rudder: 'vtail', fuselage: 'fuselage', hatch: 'fuselage',
  pod: 'pod', winglet: 'winglet', motor_mount: 'motor', wing2: 'wing2', wing3: 'wing3',
};
const NOT_CTRL = new Set(['wing', 'htail', 'vtail', 'fuselage', 'hatch', 'pod', 'winglet', 'motor_mount', 'extra', 'wing2', 'wing3', ...Object.keys(BODY)]);
const SEC_AXIS = { wing2: 'y', wing3: 'y', body: 'x', wing: 'y', htail: 'y', vtail: 'z', fuselage: 'x', pod: 'x', winglet: 'z', motor: 'x' };
const AXI = { x: 0, y: 1, z: 2 };
const pct = (f) => fmt(f * 100, 1);
const norm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/[^a-z0-9ñ%▸ ]+/g, ' ').replace(/\s+/g, ' ').trim();

// ------------------------------------------------------------------ geometría del clic
// coordenadas de un punto sobre una superficie: estación (mm), fracción de cuerda y lado
function surfCoords(d, kind, p) {
  const S = surf(d, kind), two = kind !== 'vtail' || S.twin, q0 = p;
  p = S.simple ? p : toFlat(S, [p[0], two ? Math.abs(p[1]) : p[1], p[2]]);          // (cola en V, derivas inclinadas, incidencia: en su propio plano)
  const raw = kind === 'vtail' ? p[2] - S.z : Math.abs(p[1]);
  const st = clamp(raw, 0, S.L), t = S.L > 0 ? st / S.L : 0, c = chordAt(S, t), xle = xleAt(S, t);
  return { S, st, t, c, xle, xa: clamp((p[0] - xle) / Math.max(1, c), 0, 1), side: two ? (q0[1] < 0 ? -1 : 1) : 0 };
}
const cutKindOf = (surface) => (surface === 'pod' ? 'pod' : surface === 'winglet' || surface === 'motor' ? null : surface);
function stationOn(d, surface, p) {
  if (SURFS.includes(surface)) return surfCoords(d, surface, p).st;
  if (surface === 'fuselage' || surface === 'pod' || surface === 'motor') return p[0];
  if (surface === 'winglet') return p[2];
  return null;
}
function cutsFor(d, kind) {
  if (kind === 'pod') return ((d.cuts && d.cuts.pod) || []).map(Number).filter(Number.isFinite).sort((a, b) => a - b);
  return SURFS.includes(kind) || kind === 'fuselage' ? cutsOf(d, kind) : [];
}
function nearCut(d, kind, st, tol) {
  if (!kind || st == null) return null;
  let best = null;
  for (const c of cutsFor(d, kind)) if (Math.abs(c - st) <= tol && (!best || Math.abs(c - st) < Math.abs(best.pos - st))) best = { kind, pos: c };
  return best;
}
function nearRib(d, kind, st, tol) {
  if (!SURFS.includes(kind) || st == null || ((d[kind] || {}).structure || {}).mode === 'solid') return null;
  let best = null;
  for (const y of ribStations(d, kind)) if (Math.abs(y - st) <= tol && (best == null || Math.abs(y - st) < Math.abs(best - st))) best = y;
  return best;
}
function nearestSpar(d, kind, xa) {
  const arr = (d[kind] && d[kind].spars) || [];
  let bi = -1, bd = Infinity;
  arr.forEach((sp, i) => { const dd = Math.abs(+sp.pos - xa); if (dd < bd) { bd = dd; bi = i; } });
  return bi;
}
// autovalores de una matriz simétrica 3×3 (Jacobi): para la dirección «perpendicular a esta pieza»
function eig3(A) {
  const a = A.map((r) => r.slice()), V = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  for (let sweep = 0; sweep < 30; sweep++) {
    let off = 0;
    for (let p = 0; p < 3; p++) for (let q = p + 1; q < 3; q++) off += a[p][q] * a[p][q];
    if (off < 1e-18) break;
    for (let p = 0; p < 3; p++) for (let q = p + 1; q < 3; q++) {
      if (Math.abs(a[p][q]) < 1e-30) continue;
      const th = (a[q][q] - a[p][p]) / (2 * a[p][q]), t = Math.sign(th || 1) / (Math.abs(th) + Math.sqrt(th * th + 1)), c = 1 / Math.sqrt(t * t + 1), s = t * c;
      for (let k = 0; k < 3; k++) { const akp = a[k][p], akq = a[k][q]; a[k][p] = c * akp - s * akq; a[k][q] = s * akp + c * akq; }
      for (let k = 0; k < 3; k++) { const apk = a[p][k], aqk = a[q][k]; a[p][k] = c * apk - s * aqk; a[q][k] = s * apk + c * aqk; }
      for (let k = 0; k < 3; k++) { const vkp = V[k][p], vkq = V[k][q]; V[k][p] = c * vkp - s * vkq; V[k][q] = s * vkp + c * vkq; }
    }
  }
  return [0, 1, 2].map((i) => ({ val: a[i][i], vec: [V[0][i], V[1][i], V[2][i]] })).sort((p, q) => p.val - q.val);
}

// ------------------------------------------------------------------ módulo
/* H = { design(), getAf(id), preview(), built(), commit(), update(), render(), undo(), addCut(kind, pos), openAf(path), afName(id),
         viewer(): window.plane (viewMode, select, section, solo, measure…) } */
export function initCtxMenu(view, H) {
  const inspectPart = partTools(view);
  const root = view.el, canvas = view.renderer.domElement;
  const P = () => H.viewer() || {};
  const menu = document.createElement('dialog');
  menu.className = 'pctx'; menu.id = 'pctx'; menu.setAttribute('aria-label', 'Menú del elemento'); menu.setAttribute('role', 'menu'); menu.tabIndex = -1;
  const dot = document.createElement('div'); dot.className = 'pctx-dot'; dot.hidden = true;
  const chip = document.createElement('div'); chip.className = 'pundo'; chip.hidden = true;
  document.body.append(menu); root.append(dot, chip);
  let cur = null, flat = [], at = [0, 0];
  const props = createProps({
    design: H.design, commit: H.commit, update: H.update, render: H.render, undo: H.undo, openAf: H.openAf, afName: H.afName,
    onRemoved: (msg) => undoChip(msg), viewRect: () => root.getBoundingClientRect(), onClose: () => cardClosed(),
  });

  // ------------------------------------------------------------------ qué hay bajo el ratón
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), inv = new THREE.Matrix4();
  function targets() {
    const out = [];
    if (view.printMode) {
      view.G.print.traverseVisible((o) => { if (o.isMesh && o.userData.id && o.userData.part !== 'stencil') out.push(o); });
      return out;
    }
    if (view.altOn) return out;                                      // (avión de foamboard: sus placas no son piezas)
    for (const grp of view.activeGroups()) {
      if (!grp.userData.skin || !shown(grp)) continue;
      const s = grp.userData.skin;
      if (s.visible && s.material.visible !== false && !grp.userData.noPick) out.push(s);
      for (const f of grp.userData.feats || []) if (shown(f)) out.push(f);
    }
    return out;
  }
  // el raycast de three.js no mira si el objeto (o un padre) está oculto
  const shown = (o) => { for (let q = o; q; q = q.parent) if (!q.visible) return false; return true; };
  const seeThrough = (o) => o.userData.part === 'skin' && o.material && o.material.transparent && o.material.opacity < 0.5 && !(o.userData.pg && o.userData.pg.userData.extra);
  const groupById = (id) => view.activeGroups().find((g) => g.userData.id === id) || null;
  function hitAt(x, y) {
    const r = canvas.getBoundingClientRect();
    if (x < r.left || x > r.right || y < r.top || y > r.bottom) return null;
    ndc.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, view.camera);
    const hits = ray.intersectObjects(targets(), false).filter((h) => {
      const cp = h.object.material && h.object.material.clippingPlanes;              // con el plano de corte, lo cortado no cuenta
      return !cp || !cp.length || cp.every((pl) => pl.distanceToPoint(h.point) >= 0);
    });
    if (!hits.length) return null;
    // con la piel transparente (Rayos X, Refuerzos, Juntas) manda lo de dentro: costilla, larguero, junta…
    let h = hits[0];
    if (seeThrough(h.object)) h = hits.find((q) => q.object.userData.part === 'feat') || hits.find((q) => !seeThrough(q.object)) || h;
    const o = h.object, ud = o.userData, grp = ud.pg || groupById(ud.id);
    // mm por píxel donde se tocó: para «atinar» a una costilla o un larguero finos que se ven a través de la piel
    const pxmm = 2 * h.distance * Math.tan(view.camera.fov * Math.PI / 360) / Math.max(1, r.height);
    o.updateWorldMatrix(true, false);
    const p = h.point.clone().applyMatrix4(inv.copy(o.matrixWorld).invert());       // posición de ensamble (sin separar ni girar)
    if (ud.part === 'layer' && grp && grp.userData.pose) p.applyMatrix4(inv.copy(grp.userData.pose.M).invert());
    const world = view.printMode ? (grp ? p.clone().add(grp.position) : p.clone()) : h.point.clone();
    const g = grp ? grp.userData : ud;
    return { id: ud.id || g.id, group: g.group, piece: g.piece || null, feat: ud.part === 'feat' ? ud.kind : null, extra: !!g.extra, p: p.toArray(), world: world.toArray(), screen: [x, y], grp,
      see: seeThrough(o), tol: Math.max(1.5, 7 * pxmm) };
  }
  // fila de la lista de piezas: sin punto del clic → el centro de la pieza
  function hitOfPiece(id, x, y) {
    const grp = groupById(id);
    let pc = grp ? grp.userData.piece : null;
    if (!pc) { const pv = (H.preview().pieces || []).find((q) => q.id === id) || ((H.built() || {}).pieces || []).find((q) => q.id === id); pc = pv || null; }
    if (!pc && !grp) return null;
    let p;
    if (grp) { const b = grp.userData.skin.geometry.boundingBox; p = b.getCenter(new THREE.Vector3()).toArray(); }
    else if (pc.box) p = pc.box.min.map((v, k) => (v + pc.box.max[k]) / 2);
    else if (pc.bbox) p = pc.bbox[0].map((v, k) => (v + pc.bbox[1][k]) / 2);
    else p = [0, 0, 0];
    const world = grp ? new THREE.Vector3(...p).add(grp.position).toArray() : p.slice();
    return { id, group: (grp && grp.userData.group) || pc.group, piece: pc, feat: null, extra: !!(grp && grp.userData.extra), p, world, screen: [x, y], grp, fromList: true };
  }

  // ------------------------------------------------------------------ qué ELEMENTO del diseño es
  function surfaceOf(h) {
    const pc = h.piece || {}, id = h.id || '';
    if (h.extra) return pc.of || pc.group || 'wing';
    if (pc.surface && SURFS.includes(pc.surface)) return pc.surface;                   // (piezas del servidor de la 2.ª y 3.ª ala)
    if (BODY[h.group]) return 'body';
    if (['wing', 'wing2', 'wing3', 'htail', 'vtail', 'fuselage', 'pod', 'winglet', 'motor'].includes(pc.kind)) return pc.kind;
    if (SURF_OF[h.group]) return SURF_OF[h.group];
    const m = /^([a-z]+\d?)_/.exec(id);
    if (m && SURF_OF[m[1]]) return SURF_OF[m[1]];
    if (/^fus/.test(id)) return 'fuselage';
    return 'wing';
  }
  function classify(h) {
    const d = H.design(), pc = h.piece || {}, surface = surfaceOf(h);
    const sc = SURFS.includes(surface) && (surface === 'wing' || isOn(d, surface)) ? surfCoords(d, surface, h.p) : null;
    const el = {
      id: h.id, name: pc.name || h.id, group: h.group, surface, kind: surface, p: h.p, world: h.world, screen: h.screen, fromList: !!h.fromList,
      real: !!(view.isReal && H.built()), st: sc ? sc.st : stationOn(d, surface, h.p), xa: sc && !h.fromList ? sc.xa : null, side: sc ? sc.side : (pc.side || 0),
    };
    if (pc.seg && h.fromList) el.st = (pc.seg[0] + pc.seg[1]) / 2;         // desde la lista: el centro del trozo
    // piezas que no se imprimen (tubos de carbono, unión central, pasadores)
    if (BODY[h.group]) return { ...el, type: BODY[h.group], kind: 'body', st: null };
    if (h.extra) {
      if (BODY_X[pc.kind]) return { ...el, type: BODY_X[pc.kind], kind: 'body', surface: 'body', st: null };
      if (pc.kind === 'joiner') return { ...el, type: 'joiner', kind: 'wing', surface: 'wing' };
      if (pc.kind === 'pin') return { ...el, type: 'pin', cut: nearCut(d, cutKindOf(surface), el.st, 40) };
      const k = SURFS.includes(surface) && surface !== 'vtail' ? surface : 'wing', i = nearestSpar(d, k, sc ? sc.xa : 0.3);
      return i >= 0 ? { ...el, type: 'spar', kind: k, surface: k, spar: i } : { ...el, type: 'wing' };
    }
    // ayudas: costilla, larguero, junta, bisagra
    if (h.feat === 'rib' && sc) {
      const y = nearRib(d, surface, sc.st, 6), cut = nearCut(d, surface, sc.st, (+d.print.tenon_len || 12) + 8);
      if (y != null) return { ...el, type: 'rib', rib: y };
      if (cut) return { ...el, type: 'joint', cut };
    }
    if ((h.feat === 'spar' || h.feat === 'bore') && sc && (isWingKind(surface) || surface === 'htail')) {
      const i = nearestSpar(d, surface, sc.xa);
      if (i >= 0) return { ...el, type: 'spar', spar: i };
    }
    // piel transparente (Rayos X, Refuerzos): una costilla o un larguero a pocos píxeles del clic cuentan como tocados
    const skel = sc && ((d[surface] || {}).structure || {}).mode === 'skeleton';     // (esqueleto: las costillas SON la pieza)
    if ((h.see || skel) && sc && !h.feat && NOT_CTRL.has(h.group)) {
      const y = nearRib(d, surface, sc.st, h.tol);
      if (y != null && ribsShown()) return { ...el, type: 'rib', rib: y };
      const i = isWingKind(surface) || surface === 'htail' ? nearestSpar(d, surface, sc.xa) : -1, sp = i >= 0 ? d[surface].spars[i] : null;
      if (sp && Math.abs(+sp.pos - sc.xa) * sc.c < h.tol + (+sp.d || 6) / 2 && (sp.end == null || sc.st <= +sp.end * sc.S.L + h.tol)) return { ...el, type: 'spar', spar: i };
    }
    if (/_key$/.test(h.id || '')) return { ...el, type: 'joint', cut: null };
    if (['joint', 'socket', 'hole'].includes(h.feat)) return { ...el, type: 'joint', cut: nearCut(d, cutKindOf(surface), el.st, (+d.print.tenon_len || 12) + 30) };
    // grupos de pieza (las piezas de la vista previa dicen de qué mando son: pc.ctrl)
    if (surface === 'wing' && (!NOT_CTRL.has(h.group) || h.feat === 'hinge')) {
      const c = (pc.ctrl && controlById(d, pc.ctrl)) || controlAt(d, el.st, 8) || (h.feat === 'hinge' ? null : listControls(d)[0]);
      if (c) return { ...el, type: 'control', ctrl: { id: c.id } };
    }
    if (surface === 'wing2' || surface === 'wing3') return { ...el, type: !NOT_CTRL.has(h.group) || h.feat === 'hinge' ? 'octrl' : 'wing' };
    if (surface === 'wing') return { ...el, type: 'wing' };
    if (h.group === 'elevator' || (surface === 'htail' && h.feat === 'hinge')) return { ...el, type: 'elevator' };
    if (h.group === 'rudder' || (surface === 'vtail' && h.feat === 'hinge')) return { ...el, type: 'rudder' };
    if (surface === 'fuselage') return { ...el, type: h.group === 'hatch' ? 'hatch' : 'fuselage' };
    return { ...el, type: surface };                                       // htail, vtail, pod, winglet, motor
  }
  const ribsShown = () => { const v = P(); return !v.legend || v.legend('rib') !== false; };
  function elementAt(x, y) {
    const row = document.elementFromPoint(x, y);
    const r = row && row.closest && row.closest('.pi[data-pid]');
    const h = r ? hitOfPiece(r.dataset.pid, x, y) : hitAt(x, y);
    return h ? classify(h) : null;
  }

  // ------------------------------------------------------------------ títulos
  function titleOf(el) {
    const d = H.design(), sideTxt = el.side < 0 ? 'izquierdo' : 'derecho';
    if (BODY_SUB[el.type]) return { t: el.name || BODY_SUB[el.type], s: BODY_SUB[el.type] + (el.real ? ' · pieza real' : '') };
    const where = el.st != null && SURFS.includes(el.surface) ? (el.surface === 'vtail' ? `a ${fmt(el.st)} mm de la base` : `a ${fmt(el.st)} mm del centro`) : el.st != null && (el.surface === 'fuselage' || el.surface === 'pod') ? `a ${fmt(el.st)} mm del morro` : '';
    const chordTxt = el.xa != null && !el.fromList ? `${fmt(el.xa * 100)} % de la cuerda` : '';
    const realTxt = el.real ? ' · pieza real' : '';
    switch (el.type) {
      case 'control': {
        const c = controlById(d, el.ctrl.id), T = CTRL_TYPES[c ? c.type : 'aileron'];
        return { t: `${T.t} ${sideTxt}`, s: c ? `Mando del ala · del ${pct(c.start)} al ${pct(c.end)} % de la semiala${realTxt}` : 'Mando del ala' };
      }
      case 'rib': return { t: `Costilla a ${fmt(el.rib, 1)} mm`, s: `Dentro de «${el.name}» · ${el.kind === 'vtail' ? 'desde la base' : 'desde el centro'}` };
      case 'spar': {
        const sp = ((d[el.kind] || {}).spars || [])[el.spar] || {}, K = SPAR_KINDS.find((k) => k.id === sparKindOf(sp)) || SPAR_KINDS[0];
        return { t: `Larguero ${el.spar + 1}: Ø${fmt(sp.d, 1)} mm`, s: `${K.t} al ${fmt((+sp.pos || 0) * 100)} % de la cuerda${el.kind === 'htail' ? ' (cola)' : ''}` };
      }
      case 'joint': return el.cut ? { t: `Junta del corte a ${fmt(el.cut.pos, 1)} mm`, s: `${SURFS.includes(el.cut.kind) ? kindLabel(d, el.cut.kind) : el.cut.kind === 'fuselage' ? 'Cuerpo' : KIND_LABEL[el.cut.kind] || 'Cápsula'} · ${jointTxt(d)}` } : { t: el.name || 'Junta', s: jointTxt(d) };
      case 'joiner': return { t: 'Unión central', s: 'Tubo de carbono recto que cruza el centro' };
      case 'pin': return { t: el.name || 'Pasador', s: 'No se imprime: trozo de filamento o palillo' };
      default: return { t: el.name || KIND_LABEL[el.surface] || 'Pieza', s: [{ wing: kindLabel(d, isWingKind(el.surface) ? el.surface : 'wing'), octrl: `Mando · ${kindLabel(d, el.surface).toLowerCase()}`, htail: kindLabel(d, 'htail'), vtail: kindLabel(d, 'vtail'), elevator: 'Elevador', rudder: 'Timón de dirección', fuselage: 'Cuerpo', hatch: 'Tapa de batería', pod: 'Cápsula de batería', winglet: 'Deriva de punta', motor: 'Bancada del motor' }[el.type] || '', where, chordTxt].filter(Boolean).join(' · ') + realTxt };
    }
  }
  function jointTxt(d) {
    const P = d.print || {};
    return P.joint === 'pins' ? `Pasadores Ø${fmt(P.pin_d, 2)} × ${fmt(P.tenon_len)} mm` : P.joint === 'none' ? 'a tope (sólo pegamento)' : `espiga ${fmt(P.tenon_len)} mm, holgura ${fmt(P.clear, 2)}`;
  }

  // ------------------------------------------------------------------ acciones sobre el diseño
  function changed(msg) { H.commit(); H.update(); H.render(); if (msg) status(msg); }
  function undoChip(msg) {
    chip.innerHTML = `<span>${esc(msg)}</span><button type="button" class="u-b" data-u="undo">${ic('deshacer', 's')}Deshacer</button><button type="button" class="u-ib" data-u="x" aria-label="Cerrar">${ic('cerrar', 's')}</button>`;
    chip.hidden = false;
    clearTimeout(undoChip.t); undoChip.t = setTimeout(() => { chip.hidden = true; }, 8000);
    status(msg + ' (Ctrl+Z para deshacer)');
  }
  chip.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-u]');
    if (!b) return;
    if (b.dataset.u === 'undo') { H.undo(); status('Deshecho.'); }
    chip.hidden = true;
  });
  // pantalla → posición del elemento (para abrir su tarjeta cuando se añade por la API)
  function screenOf(world) {
    const r = canvas.getBoundingClientRect(), v = new THREE.Vector3(...world).project(view.camera);
    return [r.left + (v.x + 1) / 2 * r.width, r.top + (1 - v.y) / 2 * r.height];
  }
  function ctrlWorld(c, side = 1) {
    const d = H.design(), S = surf(d, 'wing'), y = (c.start + c.end) / 2 * S.L, t = y / S.L, x = xleAt(S, t) + (c.hinge + 1) / 2 * chordAt(S, t);
    const z = S.z + y * Math.tan(S.dih * Math.PI / 180);
    return [x, side * y, z];
  }
  function addControlAt(type, el, start = null, end = null) {
    type = ctrlTypeId(type);
    if (!type) throw new Error('tipo de mando: aileron, flap, flaperon, elevon o spoiler');
    const d = H.design(), T = CTRL_TYPES[type], b2 = +d.wing.span / 2;
    const atF = el && el.st != null && SURFS.includes(el.surface) && el.surface === 'wing' && !el.fromList ? el.st / b2 : null;
    const before = JSON.stringify(d);
    const res = addCtrlModel(d, type, atF, start, end), c = res && res.ok ? res.control : null;
    if (!c) { toast(`${T.t}: ${(res && res.msg) || 'no cabe: hace falta un tramo libre de al menos 30 mm.'}`, 'warn', 8000); return null; }
    changed(`${T.t} añadido: del ${pct(c.start)} al ${pct(c.end)} % de la semiala (en los dos lados).`);
    if (type === 'flap' && isFW(d)) toast('Ojo: un flap en un ala volante cambia su equilibrio (el morro sube o baja al usarlo). Úsalo poco y revisa el CG.', 'warn', 9000);
    const side = el && el.side < 0 ? -1 : 1, sp = el && el.screen && !el.fromList ? el.screen : screenOf(ctrlWorld(c, side));
    openProps({ type: 'control', ctrl: { id: c.id }, side, surface: 'wing', kind: 'wing' }, sp[0], sp[1], { snap: before });
    return c;
  }
  function addSparAt(el) {
    const d = H.design(), k = el.surface, arr = d[k].spars || (d[k].spars = []);
    if (arr.length >= 3) { toast('Ya hay 3 largueros: es el máximo.', 'warn'); return; }
    const pos = Math.round(clamp(el.xa != null ? el.xa : 0.3, 0.08, 0.75) * 200) / 200, last = arr[arr.length - 1];
    const sp = { pos, d: last ? +last.d : isWingKind(k) ? 6 : 4, kind: last && last.kind ? last.kind : 'tube' };
    if (k === 'wing' && isFW(d)) sp.end = last ? +last.end || 0.9 : 0.9;
    arr.push(sp);
    changed(`Larguero ${arr.length} añadido al ${fmt(pos * 100)} % de la cuerda (Ø${fmt(sp.d)} mm).`);
  }
  function addRibAt(el) {
    const d = H.design(), k = el.surface, st = d[k].structure || (d[k].structure = {}), y = r1(el.st), L = axisLen(d, k);
    if (!(y > 3 && y < L - 3)) { toast('Ahí no cabe una costilla: está pegada a la raíz o a la punta.', 'warn'); return; }
    let extra = '';
    if (!st.mode || st.mode === 'solid') { setStructureMode(d, k, 'shell'); extra = ' Era maciza: ahora es «Piel + costillas».'; }
    const list = ribList(d, k, ribStations(d, k));
    const near = list.find((v) => Math.abs(+v - y) < 3);
    if (near != null) { status(`Ya hay una costilla a ${fmt(near, 1)} mm.`); return; }
    list.push(y); list.sort((a, b) => a - b);
    changed(`Costilla añadida a ${fmt(y, 1)} mm ${k === 'vtail' ? 'de la base' : 'del centro'}.${extra}`);
  }
  // ¿se puede cortar en la estación del clic? → '' o el motivo (mismas reglas que «Cortar aquí»)
  function cutWhy(el) {
    const d = H.design(), kind = cutKindOf(el.surface), st = Math.round(el.st);
    if (!kind) return 'Esta pieza no se corta';
    if (kind === 'pod') {
      const x0 = +d.pod.x, x1 = x0 + +d.pod.length;
      if (!(st > x0 + 10 && st < x1 - 10)) return 'Demasiado cerca del borde de la cápsula';
      const near = cutsFor(d, 'pod').find((c) => Math.abs(c - st) < 10);
      return near != null ? `Ya hay un corte en ${fmt(near)} mm` : '';
    }
    const L = axisLen(d, kind);
    if (st < 10) return isWingKind(kind) || kind === 'htail' ? 'Aquí no: el centro ya se separa solo (lado izquierdo y derecho)' : 'Demasiado cerca del principio';
    if (st > L - 10) return 'Demasiado cerca del final';
    const near = cutsOf(d, kind).find((c) => Math.abs(c - st) < 10);
    return near != null ? `Ya hay un corte en ${fmt(near)} mm` : '';
  }
  function addCutAt(el) {
    const d = H.design(), kind = cutKindOf(el.surface), st = Math.round(el.st), why = cutWhy(el);
    if (why) { toast(why + '.', 'warn'); return; }
    if (kind === 'pod') {
      d.cuts.pod = [...cutsFor(d, 'pod'), st].sort((a, b) => a - b);
      changed(`Corte de la cápsula a ${fmt(st)} mm del morro.`);
      return;
    }
    H.addCut(kind, st);
  }
  function setServo(el, on) {
    const d = H.design();
    if (el.type === 'control') setControlProps(d, el.ctrl.id, { servo: { on: !!on } });
    else {
      const base = (TAIL_CTRL[el.type] || {}).path;
      if (!base) return;
      setPath(d, `${base}.servo`, { ...DEFAULT_SERVO(), ...(getPath(d, `${base}.servo`) || {}), on: !!on });
    }
    changed(on ? 'Soporte del servo añadido (9 g, en el medio del mando). Se cambia en «Medidas y ajustes».' : 'Soporte del servo quitado.');
  }
  function structureMode(surface, mode) {
    const d = H.design(), k = surface === 'winglet' ? 'winglets' : surface, m = structModeId(mode);
    if (!m) throw new Error('tipo de refuerzo: solid, shell, skeleton o geodesic (macizo, piel, esqueleto, geodésico)');
    if (![...SURFS, 'winglets'].includes(k) || !d[k]) throw new Error('superficie: wing, htail, vtail o winglets');
    const r = setStructureMode(d, k, m);
    if (!r.ok) throw new Error(r.msg);
    const M = STRUCT_MODES.find((x) => x.id === m);
    changed(`${k === 'winglets' ? 'Derivas de punta' : kindLabel(d, k)}: ${M.t.toLowerCase()}. ${M.h}`);
    return m;
  }
  function changeCtrlType(el, k) {
    const d = H.design(), id = setControlType(d, el.ctrl.id, k);
    if (!id) return null;
    el.ctrl = { id };
    changed(`Ahora es un ${CTRL_TYPES[k].t.toLowerCase()} (en los dos lados).`);
    if (k === 'flap' && isFW(d)) toast('Ojo: un flap en un ala volante cambia su equilibrio (el morro sube o baja al usarlo).', 'warn', 8000);
    return controlById(H.design(), id);
  }
  function sparKind(el, kind) {
    const d = H.design(), k = SURFS.includes(el.kind) && el.kind !== 'vtail' ? el.kind : 'wing', arr = (d[k] && d[k].spars) || [];
    const idx = el.type === 'spar' ? [el.spar].filter((i) => arr[i]) : arr.map((_, i) => i);
    for (const i of idx) setSparKind(d, k, i, kind);
    const K = SPAR_KINDS.find((x) => x.id === kind);
    changed(`${idx.length === 1 ? 'Larguero' : 'Largueros'}: ${K.t.toLowerCase()}. ${K.h}`);
  }
  function removeEl(el) {
    const spec = propsSpec(el, H.design());
    if (!spec || !spec.remove) return;
    const msg = spec.remove.fn(H.design());
    H.commit(); H.update(); H.render();
    if (props.isOpen()) props.sync();
    undoChip(msg);
  }

  // ------------------------------------------------------------------ acciones de la vista
  function elementBox(el) {
    const grp = groupById(el.id);
    let box = null;
    if (view.printMode) {
      view.G.print.traverse((o) => { if (!box && o.isMesh && o.userData.id === el.id && o.userData.part !== 'stencil') box = new THREE.Box3().setFromObject(o); });
      if (box) return box;
    }
    const off = grp ? grp.position.clone() : new THREE.Vector3();
    const d = H.design(), ringBox = (kind, st, mirror) => new THREE.Box3().setFromPoints(sectionRing(d, kind, st, H.getAf, mirror).map((q) => new THREE.Vector3(...q).add(off))).expandByScalar(8);
    if (el.type === 'rib' && SURFS.includes(el.kind)) return ringBox(el.kind, el.rib, el.side < 0);
    if (el.type === 'joint' && el.cut && (SURFS.includes(el.cut.kind) || el.cut.kind === 'fuselage')) return ringBox(el.cut.kind, el.cut.pos, el.side < 0);
    if (grp) return new THREE.Box3().setFromObject(grp.userData.skin);
    return view.boxOfVisible();
  }
  let camAnim = null;
  view.orbit.addEventListener('start', () => { camAnim = null; });
  function lookDir(dir, box) {
    const cam = view.camera, c = box.getCenter(new THREE.Vector3()), r = Math.max(15, box.getSize(new THREE.Vector3()).length() / 2);
    const v = new THREE.Vector3(...dir).normalize();
    if (Math.abs(v.z) > 0.995) v.set(v.x, v.y - 0.03, v.z).normalize();      // (justo encima la cámara «da la vuelta»)
    const fov = cam.fov * Math.PI / 180, aspect = Math.max(0.3, cam.aspect);
    const dist = r / Math.sin(Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * aspect)) / 2) * 0.92;
    const p0 = cam.position.clone(), q0 = view.orbit.target.clone(), p1 = c.clone().addScaledVector(v, dist), t0 = performance.now();
    camAnim = { t0 };
    const me = camAnim;
    const step = (now) => {
      if (camAnim !== me) return;
      const u = Math.min(1, (now - t0) / 450), e = u < 0.5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2;
      cam.position.lerpVectors(p0, p1, e); view.orbit.target.lerpVectors(q0, c, e); view.req();
      if (u < 1) requestAnimationFrame(step); else camAnim = null;
    };
    requestAnimationFrame(step);
  }
  function perpDir(el) {
    let geo = null, M = null;
    const grp = groupById(el.id);
    if (view.printMode) view.G.print.traverse((o) => { if (!geo && o.isMesh && o.userData.id === el.id && o.userData.part !== 'stencil') { geo = o.geometry; o.updateWorldMatrix(true, false); M = o.matrixWorld; } });
    if (!geo && grp) { geo = grp.userData.skin.geometry; M = null; }
    if (el.type === 'rib' || (el.type === 'joint' && el.cut)) {
      const k = el.type === 'rib' ? el.kind : el.cut.kind;
      return k === 'vtail' ? [0.0, -0.05, 1] : k === 'fuselage' || k === 'pod' ? [-1, -0.05, 0.05] : [0.05, el.side < 0 ? -1 : 1, 0.05];
    }
    if (!geo) return [0, -0.03, 1];
    const pos = geo.attributes.position, n = pos.count, stp = Math.max(1, Math.floor(n / 3000)), m = [0, 0, 0];
    let cnt = 0;
    for (let i = 0; i < n; i += stp) { m[0] += pos.getX(i); m[1] += pos.getY(i); m[2] += pos.getZ(i); cnt++; }
    for (let k = 0; k < 3; k++) m[k] /= cnt;
    const C = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    for (let i = 0; i < n; i += stp) {
      const q = [pos.getX(i) - m[0], pos.getY(i) - m[1], pos.getZ(i) - m[2]];
      for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) C[a][b] += q[a] * q[b];
    }
    const v = new THREE.Vector3(...eig3(C)[0].vec);
    if (M) v.transformDirection(M);
    const toCam = view.camera.position.clone().sub(view.orbit.target);
    if (v.dot(toCam) < 0) v.negate();
    return v.toArray();
  }
  const DIR_NAME = { front: 'Frente (X)', side: 'Lado (Y)', top: 'Arriba (Z)' };
  function lookFrom(el, which) {
    const box = elementBox(el);
    box.expandByScalar(box.getSize(new THREE.Vector3()).length() * 0.2);       // margen (la barra de arriba y la leyenda tapan un trozo)
    if (which === 'perp') { lookDir(perpDir(el), box); status(`Mirando «${titleOf(el).t}» de frente a su cara.`); return; }
    view.setView(which, false, box);
    status(`Mirando «${titleOf(el).t}» desde ${DIR_NAME[which].toLowerCase()}.`);
  }
  function ensureSolo(id) {
    const v = P();
    if (!v.solo || !id) return;
    if (v.solo(id) !== id) v.solo(id);                                 // (solo(id) alterna: así queda sola sí o sí)
    // encuadre con margen (el de la vista deja la pieza justa y en perspectiva se sale por los lados)
    const grp = groupById(id);
    if (grp && !view.printMode) {
      const b = new THREE.Box3().setFromObject(grp.userData.skin);
      b.expandByScalar(b.getSize(new THREE.Vector3()).length() * 0.2);
      view.setView('fit', false, b);
    }
  }
  function viewOnly(el, mode) {
    const v = P();
    if (v.viewMode) v.viewMode(mode);
    ensureSolo(el.id);
    if (v.select) v.select(el.id);
  }
  function sectionHere(el) {
    const v = P(), ax = SEC_AXIS[el.surface] || 'y', k = AXI[ax];
    let pos = el.world[k];
    // en una costilla o en un corte: justo en su estación (también con las piezas separadas)
    const st = el.type === 'rib' ? el.rib : el.type === 'joint' && el.cut ? el.cut.pos : null, sk = el.type === 'rib' ? el.kind : el.cut ? el.cut.kind : null;
    if (st != null && (SURFS.includes(sk) || sk === 'fuselage' || sk === 'pod')) {
      const grp = groupById(el.id), off = grp ? grp.position.getComponent(k) : 0;
      pos = (sk === 'vtail' ? surf(H.design(), 'vtail').z + st : sk === 'fuselage' || sk === 'pod' ? st : (el.side < 0 ? -1 : 1) * st) + off;
    }
    if (!v.section) return;
    const r = v.section(ax, pos), dir = [-0.3, -0.45, 0.35];
    dir[k] = r && r.keep === 'mayor' ? -1 : 1;
    lookDir(dir, elementBox(el));
    status(`Corte en ${ax.toUpperCase()} = ${fmt(r ? r.pos : pos)} mm: la cara cortada se ve rayada en naranja.`);
  }
  function measureEl(el) { const v = P(); if (v.select) v.select(el.id); if (v.measure) v.measure(true); }
  function bedEl(el) {
    const v = P();
    if (v.select) v.select(el.id);
    const b = document.querySelector('#vcard [data-c="bed"]');
    if (b) b.click(); else if (v.viewMode) v.viewMode('bed');
  }
  function infoEl(el) { const v = P(); if (v.select) v.select(el.id); }

  // ------------------------------------------------------------------ el menú de cada elemento
  /* i: nombre del icono (icons.js) o, con html:true, su dibujo. was: cómo se llamaba antes (menuPick lo sigue encontrando) */
  const it = (i, t, act, o = {}) => ({ i, t, act, ...o });
  const CTRL_IC = { aileron: 'alabeo', flap: 'flap', flaperon: 'flap', elevon: 'volante', spoiler: 'arriba', elevator: 'cabeceo' };
  function menuModel(el) {
    const d = H.design(), fw = isFW(d), secs = [], T = el.type, onWing = isWingKind(el.surface) && ['wing', 'control', 'rib', 'spar', 'joint'].includes(T), mainW = el.surface === 'wing', PP = P().parts, bodyEl = !!BODY_SUB[T];
    const setPart = (part, val) => () => { PP.set(part, val); };
    const partSub = (part) => (PP ? PP.options(part).map((o) => it('', o.name, setPart(part, o.id), { on: PP.current(part) === o.id, dis: !!o.why, hint: o.why || '' })) : []);
    const xy = () => el.screen || at;
    const aqui = el.fromList ? 'en el medio' : 'aquí';                 // (desde la lista de piezas no hay punto del clic: el centro del trozo)
    // ---- Agregar
    const add = []; let more = null;
    if (onWing && mainW && (T === 'wing' || T === 'control')) {
      const types = fw ? ['elevon', 'aileron', 'flap', 'flaperon', 'spoiler'] : [...((d.tail || {}).type === 'none' ? ['elevon'] : []), 'aileron', 'flap', 'flaperon', 'spoiler'];
      for (const k of types) add.push(it(CTRL_IC[k] || 'flap', CTRL_TYPES[k].t, () => addControlAt(k, el), { hint: CTRL_TYPES[k].h, cls: 'add' }));
      if (fw) add.push(it('cola', 'Derivas en las puntas', () => { d.winglets.on = true; changed('Derivas de punta añadidas (en las dos puntas).'); }, { dis: !!(d.winglets && d.winglets.on), hint: d.winglets && d.winglets.on ? 'Ya tiene derivas de punta' : 'Placas verticales en las puntas: estabilidad de dirección', cls: 'add', was: 'Winglet / deriva de punta' }));
    }
    if (onWing && el.xa != null && (T === 'wing' || T === 'rib')) {
      const n = ((d[el.surface] || {}).spars || []).length;
      add.push(it('varilla', `Larguero aquí (al ${fmt(clamp(el.xa, 0.08, 0.75) * 100)} % de la cuerda)`, () => addSparAt(el), { dis: n >= 3, hint: n >= 3 ? 'Ya hay 3 largueros' : 'Tubo de carbono en la posición de cuerda del clic', cls: 'add' }));
    }
    const surfOk = SURFS.includes(el.surface) && (el.surface === 'wing' || isOn(d, el.surface));
    const here = ['wing', 'control', 'htail', 'vtail', 'elevator', 'rudder', 'fuselage', 'hatch', 'pod'].includes(T);
    if (surfOk && el.st != null && ['wing', 'control', 'htail', 'vtail'].includes(T)) {
      const geo = ((d[el.surface] || {}).structure || {}).mode === 'geodesic';
      add.push(it('refuerzos', `Costilla ${aqui} (a ${fmt(el.st, 1)} mm)`, () => addRibAt(el), { dis: geo, hint: geo ? 'En «Geodésico» las costillas van en diagonal (celosía): cambia el tipo de refuerzo para ponerlas a mano' : 'Pared interior en la estación del clic', cls: 'add' }));
    }
    if (T === 'htail' && d.htail.elevator && !d.htail.elevator.on) add.push(it('cabeceo', 'Elevador', () => { d.htail.elevator.on = true; changed('Elevador añadido.'); }, { cls: 'add' }));
    if (T === 'vtail' && d.vtail.rudder && !d.vtail.rudder.on) add.push(it('guinada', 'Timón de dirección', () => { d.vtail.rudder.on = true; changed('Timón de dirección añadido.'); }, { cls: 'add' }));
    if (here && (surfOk || el.surface === 'fuselage' || el.surface === 'pod') && el.st != null && cutKindOf(el.surface)) {
      const why = cutWhy(el);
      add.push(it('cortar', `Corte ${aqui} (a ${fmt(el.st)} mm)`, () => addCutAt(el), { dis: !!why, hint: why || 'Parte la pieza aquí (las juntas se añaden solas)', cls: 'add' }));
    }
    if (el.surface === 'fuselage' && isOn(d, 'fuselage') && !d.fuselage.hatch.on) add.push(it('bateria', 'Tapa de batería', () => { const h = d.fuselage.hatch; h.on = true; if (el.st != null) h.x0 = Math.round(clamp(el.st - (+h.len || 120) / 2, 0, +d.fuselage.length - (+h.len || 120))); changed('Tapa de batería añadida en el techo.'); }, { cls: 'add' }));
    if (T === 'control' || T === 'elevator' || T === 'rudder') {
      const c = T === 'control' ? controlById(d, el.ctrl.id) : null, sv = c ? c.servo : getPath(d, `${TAIL_CTRL[T].path}.servo`);
      if (!sv || !sv.on) add.push(it('servo', 'Soporte del servo', () => setServo(el, true), { hint: 'Bolsillo para un servo de 9 g en la cara de abajo, con canal para el cable', cls: 'add' }));
    }
    // partes enteras del avión (v3): lo que falta y tiene sentido en lo que se clicó
    if (!fw && PP && !el.fromList) {
      const lay = layoutOf(d), ef = effective(d), g = (d.gear || {}).kind || 'none', bodyT = ['fuselage', 'hatch', 'canopy', 'cowl', 'gear', 'engine', 'boom'].includes(T), pa = [];
      const one = (part, val, name, ic, hint = '') => { const o = PP.options(part).find((x) => x.id === val); if (o) pa.push(it(ic, name, setPart(part, val), { dis: !!o.why, hint: o.why || hint, cls: 'add' })); };
      if ((onWing || bodyT) && lay === 'conventional') { one('layout', 'biplane', 'Segunda ala encima (biplano)', 'ala'); one('layout', 'canard', 'Alita delante (canard)', 'ala'); }
      if ((onWing || bodyT) && lay === 'biplane') one('layout', 'triplane', 'Tercera ala (triplano)', 'ala');
      if (onWing && !(d.struts && d.struts.on !== false)) one('struts', lay === 'biplane' || lay === 'triplane' ? 'N' : 'wing', 'Montantes', 'varilla');
      if (onWing && mainW && !['twin', 'quad'].includes((ef.engines || {}).layout)) one('engines', 'twin', 'Un motor en cada ala (bimotor)', 'motor', 'El del morro se quita');
      if (onWing && tipOf(d[el.surface]) === 'square' && d[el.surface].shape !== 'elliptic') pa.push(it('forma', 'Puntas redondas', () => { d[el.surface].tip = 'round'; changed('Puntas redondeadas.'); }, { cls: 'add' }));
      if (bodyT && !(ef.fuselage.canopy && ef.fuselage.canopy.on)) one('canopy', 'bubble', 'Cabina', 'cabina');
      if (bodyT && ef.engines.layout === 'nose' && (ef.fuselage.cowl || {}).kind === 'none') one('cowl', 'round', 'Carenado del motor', 'helice');
      if ((bodyT || onWing) && g === 'none') { one('gear', 'taildragger', 'Ruedas (patín de cola)', 'tren'); one('gear', 'tricycle', 'Ruedas (triciclo)', 'tren'); }
      if (bodyT && g !== 'floats' && g !== 'hull') one('gear', 'floats', 'Flotadores', 'gota');
      if (pa.length) more = it('partes', 'Partes del avión', null, { sub: pa, sec: 'Agregar' });
    }
    // ---- Cambiar
    const chg = [];
    const spec = propsSpec(el, d);
    if (spec) chg.push(it('regla', 'Medidas y ajustes', () => openProps(el, xy()[0], xy()[1]), { key: 'P', hint: 'Tarjeta con sus medidas', was: 'Propiedades…' }));
    if (add.length) chg.push(it('nuevo', el.fromList ? 'Agregar' : 'Agregar aquí', null, { sub: add, sec: 'Agregar', hint: 'Mandos, larguero, costilla, corte…' }));
    if (more) chg.push(more);
    if (PART_OF[T] && PP && !fw) { const sub = partSub(PART_OF[T]); if (sub.length) chg.push(it({ canopy: 'cabina', cowl: 'helice', engine: 'motor', gear: 'tren', strut: 'varilla', boom: 'dobleviga', fuselage: 'fuselaje' }[T] || 'cola', { canopy: 'Tipo de cabina', cowl: 'Tipo de carenado', engine: 'Tipo de motor', gear: 'Tipo de tren', strut: 'Tipo de montante', boom: 'Tipo de cuerpo', fuselage: 'Tipo de cuerpo', htail: 'Tipo de cola', vtail: 'Tipo de cola' }[T], null, { sub })); }
    if (T === 'wing' && mainW && PP && !fw) chg.push(it('forma', 'Forma del ala', null, { sub: partSub('form') }));
    if (T === 'control') {
      const c = controlById(d, el.ctrl.id);
      if (c) chg.push(it('flap', 'Cambiar a', null, { sub: CTRL_ORDER.filter((k) => k !== 'elevon' || fw || c.type === 'elevon').map((k) => it(CTRL_IC[k] || 'flap', CTRL_TYPES[k].t, () => changeCtrlType(el, k), { on: c.type === k, hint: CTRL_TYPES[k].h })) }));
      if (c && c.servo && c.servo.on) chg.push(it('servo', 'Quitar el soporte del servo', () => setServo(el, false)));
    }
    if ((T === 'elevator' || T === 'rudder') && (getPath(d, `${TAIL_CTRL[T].path}.servo`) || {}).on) chg.push(it('servo', 'Quitar el soporte del servo', () => setServo(el, false)));
    const skind = T === 'winglet' ? 'winglets' : T === 'rib' ? el.kind : T === 'wing' || T === 'control' ? (isWingKind(el.surface) ? el.surface : 'wing') : T === 'htail' || T === 'vtail' ? T : null;
    if (skind && d[skind]) {
      const curM = ((d[skind] || {}).structure || {}).mode || 'solid';
      chg.push(it('refuerzos', 'Estructura', null, { key: 'T', sub: STRUCT_MODES.filter((m) => skind !== 'winglets' || m.id === 'solid' || m.id === 'shell').map((m) => it(structSvg(m.id), m.t, () => structureMode(skind, m.id), { on: curM === m.id, hint: m.h, html: true })) }));
    }
    const sparSurf = T === 'spar' ? el.kind : (T === 'wing' || T === 'control' || T === 'htail') ? (T === 'htail' ? 'htail' : isWingKind(el.surface) ? el.surface : 'wing') : null;
    if (sparSurf && ((d[sparSurf] || {}).spars || []).length) {
      const arr = d[sparSurf].spars, curK = T === 'spar' ? sparKindOf(arr[el.spar]) : (arr.every((s) => sparKindOf(s) === sparKindOf(arr[0])) ? sparKindOf(arr[0]) : null);
      chg.push(it('varilla', T === 'spar' ? 'Tipo de larguero' : 'Tipo de los largueros', null, { sub: SPAR_KINDS.map((k) => it(sparSvg(k.id), k.t, () => sparKind({ ...el, kind: sparSurf }, k.id), { on: curK === k.id, hint: k.h, html: true })) }));
    }
    const afPath = T === 'wing' ? `${isWingKind(el.surface) ? el.surface : 'wing'}.airfoil` : T === 'htail' ? 'htail.airfoil' : T === 'vtail' ? 'vtail.airfoil' : T === 'winglet' ? 'winglets.airfoil' : null;
    if (afPath) chg.push(it('perfil', 'Perfil', () => H.openAf(afPath), { hint: 'Elegir otro perfil de la lista', was: 'Perfil…' }));
    // quitar lo que hay justo al lado del clic (costilla, corte)
    const fixed = ['wing', 'htail', 'vtail', 'fuselage', 'pod'].includes(T);
    if (fixed && SURFS.includes(el.surface) && el.st != null && !el.fromList) {
      const y = nearRib(d, el.surface, el.st, 3);
      if (y != null) chg.push(it('borrar', `Quitar la costilla de ${fmt(y, 1)} mm`, () => removeEl({ type: 'rib', kind: el.surface, rib: y }), { cls: 'danger' }));
    }
    if (fixed && el.st != null && !el.fromList) {
      const cut = nearCut(d, cutKindOf(el.surface), el.st, 4);
      if (cut) chg.push(it('borrar', `Quitar el corte de ${fmt(cut.pos)} mm`, () => removeEl({ type: 'joint', cut }), { cls: 'danger' }));
    }
    if (spec && spec.remove) chg.push(it('borrar', spec.remove.t, () => removeEl(el), { key: 'Supr', cls: 'danger', hint: 'Se puede deshacer (Ctrl+Z)' }));
    if (chg.length) secs.push({ t: 'Cambiar', items: chg });
    // ---- Ver
    const hasPiece = !!groupById(el.id) || view.printMode;
    const ver = [
            it('iso', 'Mirar desde', null, { sub: [it('frente', 'Frente', () => lookFrom(el, 'front'), { key: '1' }), it('lado', 'Lado', () => lookFrom(el, 'side'), { key: '2' }), it('avion', 'Arriba', () => lookFrom(el, 'top'), { key: '3' }), it('mover', 'Perpendicular a esta pieza', () => lookFrom(el, 'perp'), { key: '4' })] }),
      it('ver', 'Ver sola', () => ensureSolo(el.id), { key: 'S', dis: !hasPiece }),
      it('rayosx', 'Rayos X', () => viewOnly(el, 'xray'), { key: 'X', dis: !hasPiece, was: 'Rayos X de esta pieza' }),
      it('refuerzos', 'Sólo refuerzos', () => viewOnly(el, 'struct'), { key: 'R', dis: !hasPiece, was: 'Ocultar piel y ver refuerzos' }),
      it('juntas', 'Sólo juntas', () => viewOnly(el, 'joints'), { key: 'J', dis: !hasPiece, was: 'Sólo juntas de esta pieza' }),
      it('seccion', `Sección ${aqui}`, () => sectionHere(el), { key: 'C', hint: el.fromList ? 'Plano de corte por el medio de la pieza, perpendicular a la envergadura' : 'Plano de corte en el punto del clic, perpendicular a la envergadura' }),
      it('escala', 'Mover y analizar', () => inspectPart(groupById(el.id)), { dis: !hasPiece || view.printMode, was: 'Mover pieza y analizar' }),
      it('regla', 'Medir', () => measureEl(el), { key: 'M', dis: !hasPiece, was: 'Medidas' }),
      it('cama', 'En la cama', () => bedEl(el), { was: 'Ver en la cama', key: 'B', dis: !hasPiece || el.type === 'spar' && !!(groupById(el.id) || {}).userData?.extra }),
      it('info', 'Datos de la pieza', () => infoEl(el), { key: 'I', dis: !hasPiece, was: 'Info' }),
    ];
    secs.push({ t: 'Ver', items: ver });
    return secs;
  }

  // ------------------------------------------------------------------ dibujar el menú
  function itemHtml(x, i, sub = false) {
    const d = x.html ? x.i : x.i ? ic(x.i) : '', choice = x.on != null;
    return `<button type="button" class="ci ${x.cls || ''} ${x.on ? 'on' : ''}" data-i="${i}" ${x.dis ? 'disabled' : ''}${tip(x.hint || '')} role="${choice ? 'menuitemradio' : 'menuitem'}"${choice ? ` aria-checked="${!!x.on}"` : ''}${x.sub ? ' aria-haspopup="true" aria-expanded="false"' : ''}>
      ${d ? `<span class="i">${d}</span>` : ''}<span class="lb">${esc(x.t)}</span>${x.on ? `<span class="ck">${ic('listo', 's')}</span>` : ''}${x.sub ? `<span class="ar">${ic('derecha', 's')}</span>` : x.key ? `<kbd>${esc(x.key)}</kbd>` : ''}</button>`;
  }
  function render(el) {
    const T = titleOf(el), grp = groupById(el.id), col = grp ? '#' + grp.userData.color.toString(16).padStart(6, '0') : '#8b95a5';
    flat = [];
    let html = `<div class="ph"><span class="sw" style="background:${col}"></span><div><b>${esc(T.t)}</b><small>${esc(T.s)}</small></div><button type="button" class="u-ib" data-cierra${tip('', { n: 'Cerrar' })}>${ic('cerrar')}</button></div>`;
    for (const s of menuModel(el)) {
      html += html.endsWith('</div></div>') || !flat.length ? '' : '<div class="u-hr" role="separator"></div>';
      for (const x of s.items) {
        const i = flat.push({ sec: s.t, ...x }) - 1;
        html += itemHtml(x, i);
        if (x.sub) {
          html += `<div class="sub" data-sub="${i}" hidden>`;
          for (const y of x.sub) { const j = flat.push({ sec: x.sec || s.t, ...y, parent: x.t }) - 1; html += itemHtml(y, j, true); }
          html += '</div>';
        }
      }
    }
    menu.innerHTML = html;
  }
  function placeMenu() {
    if (!menu.hasAttribute('open')) return;
    menu.style.left = '0px'; menu.style.top = '0px';
    const r = menu.getBoundingClientRect(), W = innerWidth, Hh = innerHeight, bar = document.getElementById('bar'), top0 = (bar && !document.body.classList.contains('stage') ? bar.getBoundingClientRect().bottom : 0) + 6;      // (nunca debajo de la barra)
    menu.style.left = `${Math.max(6, Math.min(at[0] + 2, W - r.width - 6))}px`;
    menu.style.top = `${Math.max(top0, Math.min(at[1] + 2, Hh - r.height - 6))}px`;
  }
  function showMark(el) {
    const r = root.getBoundingClientRect();
    dot.hidden = !el.screen || el.fromList;
    if (!dot.hidden) { dot.style.left = `${el.screen[0] - r.left}px`; dot.style.top = `${el.screen[1] - r.top}px`; }
    markEl(el);
  }
  // resalta el elemento: su pieza y, si es una costilla o un corte, su contorno
  let ringOn = false;
  const cutting = () => root.classList.contains('cutting');
  function markEl(el) {
    view.highlight(el.id || null);
    const d = H.design(), g = el.id ? groupById(el.id) : null, off = g ? g.position.toArray() : [0, 0, 0];
    const shift = (ring) => ring.map((q) => [q[0] + off[0], q[1] + off[1], q[2] + off[2]]);
    let ring = null;
    try {
      if (el.type === 'rib' && SURFS.includes(el.kind) && !view.printMode) ring = shift(sectionRing(d, el.kind, el.rib, H.getAf, el.side < 0));
      else if (el.type === 'joint' && el.cut && el.cut.kind !== 'pod' && !view.printMode) ring = shift(sectionRing(d, el.cut.kind, el.cut.pos, H.getAf, el.side < 0));
    } catch (err) { ring = null; /* sólo es un resaltado */ }
    if (ring && !cutting()) { view.showCutPlane({ planes: [], rings: [ring] }); ringOn = true; }
    else if (ringOn) { if (!cutting()) view.showCutPlane(null); ringOn = false; }
  }
  function clearMark() {
    dot.hidden = true;
    if (cardEl && props.isOpen()) { markEl(cardEl); return; }      // (la tarjeta de propiedades sigue abierta: su elemento sigue marcado)
    if (!cutting()) view.showCutPlane(null);
    ringOn = false;
    view.highlight(null);
  }
  // tarjeta de propiedades: mientras está abierta, su elemento queda resaltado
  let cardEl = null;
  function openProps(el, x, y, opts) {
    const ok = props.open(el, x, y, opts);
    cardEl = ok ? el : null;
    if (ok) markEl(el);
    return ok;
  }
  function cardClosed() { cardEl = null; if (!menuOpen()) clearMark(); }
  function openMenu(el, x, y) {
    cur = el; at = [x, y];
    render(el);
    menu.setAttribute('open', '');
    placeMenu();
    showMark(el);
    menu.focus({ preventScroll: true });            // (sin elegir nada todavía: ↓ / ↑ recorren las opciones, Intro elige)
  }
  function closeMenu() {
    if (!menu.hasAttribute('open')) return;
    menu.removeAttribute('open'); menu.innerHTML = ''; cur = null; flat = [];
    clearMark();
  }
  const menuOpen = () => menu.hasAttribute('open');
  function toggleSub(i, force) {
    const s = menu.querySelector(`.sub[data-sub="${i}"]`), b = menu.querySelector(`.ci[data-i="${i}"]`);
    if (!s) return;
    s.hidden = force != null ? !force : !s.hidden;
    if (b) { b.classList.toggle('open', !s.hidden); b.setAttribute('aria-expanded', String(!s.hidden)); }
    placeMenu(); if (!s.hidden) s.scrollIntoView({ block: 'nearest' });
  }
  function activate(i) {
    const x = flat[i];
    if (!x || x.dis) return { ok: false, why: x ? `desactivado${x.hint ? ': ' + x.hint : ''}` : 'no existe' };
    if (x.sub) { toggleSub(i); return { ok: true, opened: x.t }; }
    const el = cur;
    closeMenu();
    let res;
    try { res = x.act ? x.act() : null; } catch (err) { console.error(err); toast(`No se pudo: ${err.message || err}`, 'err'); return { ok: false, why: String(err.message || err) }; }
    return { ok: true, item: x.parent ? `${x.parent} ▸ ${x.t}` : x.t, element: el ? el.type : null, result: res && typeof res === 'object' ? JSON.parse(JSON.stringify(res)) : res ?? null };
  }
  menu.addEventListener('click', (e) => {
    if (e.target.closest('[data-cierra]')) { closeMenu(); return; }
    const b = e.target.closest('.ci[data-i]');
    if (!b || b.disabled) return;
    e.stopPropagation();
    activate(+b.dataset.i);
  });
  menu.addEventListener('contextmenu', (e) => e.preventDefault());

  // ------------------------------------------------------------------ ratón y teclado
  let rc = null;
  canvas.addEventListener('pointerdown', (e) => { if (e.button === 2) rc = { x: e.clientX, y: e.clientY, t: performance.now(), far: 0 }; }, true);
  addEventListener('pointermove', (e) => { if (rc) rc.far = Math.max(rc.far, Math.hypot(e.clientX - rc.x, e.clientY - rc.y)); }, true);
  addEventListener('pointerup', (e) => {
    if (e.button !== 2 || !rc) return;
    const far = Math.max(rc.far, Math.hypot(e.clientX - rc.x, e.clientY - rc.y)), dt = performance.now() - rc.t;
    rc = null;
    if (far > 5 || dt > 900) return;                                  // arrastró: era mover la cámara
    menuAt(e);
  }, true);
  // con el dedo: mantener pulsado medio segundo sin moverse
  let hold = 0, hx = 0, hy = 0, eat = false; const drop = () => { clearTimeout(hold); hold = 0; };
  addEventListener('pointerdown', (e) => { drop(); if (e.target !== canvas || e.pointerType !== 'touch' || !e.isPrimary) return; hx = e.clientX; hy = e.clientY; const at = { clientX: hx, clientY: hy }; hold = setTimeout(() => { hold = 0; if (view.resetPart) view.resetPart(); menuAt(at); eat = menuOpen(); }, 550); }, true);
  addEventListener('pointermove', (e) => { if (hold && Math.hypot(e.clientX - hx, e.clientY - hy) > 8) drop(); }, true);
  addEventListener('pointerup', () => { drop(); if (eat) setTimeout(() => { eat = false; }, 350); }, true); addEventListener('pointercancel', drop, true);
  addEventListener('click', (e) => { if (eat) { eat = false; e.preventDefault(); e.stopImmediatePropagation(); } }, true);       // al soltar el dedo, ese «clic» no es elegir una opción
  function menuAt(e) {
    if (root.classList.contains('cutting') || root.classList.contains('eq-drag') || document.documentElement.classList.contains('simple')) return;                   // en «Cortar aquí» no hay menú
    if (view.altOn && !view.printMode) {
      const r = canvas.getBoundingClientRect();
      ndc.set(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height);
      ray.setFromCamera(ndc, view.camera);
      const hit = ray.intersectObjects(view.G.alt.children.filter(m => m.visible), false)[0];
      inspectPart(hit?.object);
      return;
    }
    const el = elementAt(e.clientX, e.clientY);
    if (el) openMenu(el, e.clientX, e.clientY); else closeMenu();
  }
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  // filas de la lista de piezas (pasos 4 y 5)
  document.addEventListener('contextmenu', (e) => {
    const row = e.target.closest && e.target.closest('.pi[data-pid]');
    if (!row) return;
    e.preventDefault();
    const h = hitOfPiece(row.dataset.pid, e.clientX, e.clientY);
    if (h) openMenu(classify(h), e.clientX, e.clientY);
  });
  // se cierra con un clic fuera, la rueda o al cambiar el tamaño de la ventana
  addEventListener('pointerdown', (e) => { if (menuOpen() && !menu.contains(e.target)) closeMenu(); }, true);
  addEventListener('wheel', (e) => { if (menuOpen() && !menu.contains(e.target)) closeMenu(); }, { capture: true, passive: true });
  addEventListener('resize', () => closeMenu());
  addEventListener('keydown', (e) => {
    if (menuOpen()) {
      const k = e.key, btns = [...menu.querySelectorAll('.ci:not([disabled])')].filter((b) => b.offsetParent !== null);
      let handled = true;
      if (k === 'Escape') closeMenu();
      else if (k === 'ArrowDown' || k === 'ArrowUp') {
        const i = btns.indexOf(document.activeElement), n = btns.length;
        if (n) btns[((i < 0 ? (k === 'ArrowDown' ? -1 : 0) : i) + (k === 'ArrowDown' ? 1 : -1) + n) % n].focus();
      } else if (k === 'ArrowRight' || k === 'ArrowLeft') {
        const b = document.activeElement && document.activeElement.closest && document.activeElement.closest('.ci[data-i]');
        if (b) { const i = +b.dataset.i, x = flat[i]; if (x && x.sub) { toggleSub(i, k === 'ArrowRight'); if (k === 'ArrowRight') { const f = menu.querySelector(`.sub[data-sub="${i}"] .ci:not([disabled])`); if (f) f.focus(); } } else if (k === 'ArrowLeft') { const s = b.closest('.sub'); if (s) { toggleSub(+s.dataset.sub, false); const pb = menu.querySelector(`.ci[data-i="${s.dataset.sub}"]`); if (pb) pb.focus(); } } }
      } else if (k === 'Enter' || k === ' ') {
        const b = document.activeElement && document.activeElement.closest && document.activeElement.closest('.ci[data-i]');
        if (b && !b.disabled) activate(+b.dataset.i);
      } else if (!e.ctrlKey && !e.metaKey && !e.altKey) {
        const key = k === 'Delete' || k === 'Backspace' ? 'SUPR' : k.length === 1 ? k.toUpperCase() : null;
        // primero las del submenú abierto (1–4 de «Mirar desde»), luego las del menú
        const open = [...menu.querySelectorAll('.sub:not([hidden]) .ci[data-i]')].map((b) => +b.dataset.i);
        const pickI = key && (open.find((i) => (flat[i].key || '').toUpperCase() === key && !flat[i].dis) ?? flat.findIndex((x, i) => !x.parent && (x.key || '').toUpperCase() === key && !x.dis));
        if (pickI != null && pickI >= 0) activate(pickI); else handled = k.length === 1;
      } else handled = false;
      if (handled) { e.preventDefault(); e.stopImmediatePropagation(); }
      return;
    }
    if (e.key === 'Escape' && props.isOpen()) {
      const t = e.target;
      if (t && t.closest && t.closest('#pcard') && /^(INPUT|SELECT)$/.test(t.tagName) && t.type !== 'range') { t.blur(); }
      props.close(); e.preventDefault(); e.stopImmediatePropagation();
    }
  }, true);
  // la tarjeta sigue al diseño (deshacer, panel izquierdo…)
  view.on('pieces', () => {
    props.sync();
    if (cardEl && props.isOpen() && !menuOpen()) markEl(props.el() || cardEl);     // (p. ej. la costilla se movió desde la tarjeta)
  });

  // ------------------------------------------------------------------ API de pruebas (window.plane)
  const fullLabel = (x) => (x.parent ? `${x.parent} ▸ ${x.t}` : x.sub ? `${x.t} ▸` : x.t);
  function findItem(text) {
    const q = norm(text).replace(/\s*▸\s*/g, ' ▸ ').trim();
    const cand = flat.flatMap((x, i) => [x.t, ...(x.was ? [x.was] : [])].map((t) => ({ i, full: norm(fullLabel({ ...x, t })).replace(/\s*▸\s*/g, ' ▸ ').trim(), last: norm(t), sec: norm(x.sec) })));
    const tests = [(c) => c.full === q, (c) => c.last === q, (c) => `${c.sec} ${c.last}` === q, (c) => c.last.startsWith(q), (c) => c.full.startsWith(q), (c) => c.last.includes(q), (c) => c.full.includes(q)];
    for (const tst of tests) { const c = cand.find((x) => tst(x) && !flat[x.i].dis) || cand.find(tst); if (c) return c.i; }
    return -1;
  }
  const api = {
    contextMenu(x, y) {
      const el = elementAt(+x, +y);
      if (!el) { closeMenu(); return null; }
      openMenu(el, +x, +y);
      const T = titleOf(el);
      return { element: el.type, surface: el.surface, id: el.id, title: T.t, sub: T.s, station: el.st != null ? Math.round(el.st * 10) / 10 : null, chord: el.xa != null ? Math.round(el.xa * 1000) / 1000 : null, items: api.menuItems() };
    },
    menuItems: () => (menuOpen() ? flat.map((x) => fullLabel(x) + (x.dis ? ' (desactivado)' : '')) : []),
    menuPick(text) {
      if (!menuOpen()) throw new Error('no hay ningún menú abierto (usa contextMenu(x, y) antes)');
      const i = findItem(text);
      if (i < 0) throw new Error(`«${text}» no está en el menú: ${api.menuItems().join(' | ')}`);
      const x = flat[i];
      if (x.parent) { const pi = flat.findIndex((y) => y.sub && y.t === x.parent); if (pi >= 0) toggleSub(pi, true); }
      return activate(i);
    },
    menuClose: () => { closeMenu(); return true; },
    // (pruebas) qué toca el ratón en (x, y) sin abrir nada
    pickAt(x, y) {
      const h = hitAt(+x, +y);
      if (!h) return null;
      const el = classify(h);
      return { id: h.id, group: h.group, feat: h.feat, extra: h.extra, p: h.p.map((v) => Math.round(v * 10) / 10), element: el.type, title: titleOf(el).t };
    },
    addControl(type, start = null, end = null) {
      const c = addControlAt(type, null, start != null ? +start : null, end != null ? +end : null);
      return c ? JSON.parse(JSON.stringify(c)) : null;
    },
    structureMode(surface = 'wing', mode) {
      if (mode == null) { const k = surface === 'winglet' ? 'winglets' : surface; return ((H.design()[k] || {}).structure || {}).mode || null; }
      return structureMode(surface, mode);
    },
    propsCard() {
      if (!props.isOpen()) return null;
      const c = props.card;
      return { title: (c.querySelector('.pct b') || {}).textContent || '', fields: [...c.querySelectorAll('.pcb .fld')].map((f) => (f.querySelector('label') || {}).textContent || '').filter(Boolean) };
    },
    propsClose: () => { props.close(); return true; },
  };
  return api;
}
