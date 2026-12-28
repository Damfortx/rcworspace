// Taller de aviones RC — vista 3D en FOAMBOARD (anexo 5 §C): el avión hecho de placas de espuma (paneles con grosor, el ala plegada),
// para ver cómo quedará. Las mallas salen de foamgeo.js (foamModel); aquí sólo se dibujan en el grupo «alt» de view3d.js, que
// sustituye a la vista previa de impresión mientras el modo foamboard está activo. Globo con el nombre de cada placa al pasar el ratón.
import { THREE, geoFrom, CREASE } from './view3d.js?v=6';

export const FOAM_COLORS = {
  // (carbono «rod» algo más claro que el negro: si no, no se ve sobre el fondo oscuro)
  wing: 0xf3efe5, ctrl: 0xf2a65a, spar: 0x86cf8e, rod: 0x3a3f47, htail: 0xece7da, vtail: 0xece7da, fuselage: 0xd6e5f6,
  hatch: 0x67cfc2, former: 0xd8bd88, winglet: 0xece7da, pod: 0xd6e5f6,
  // aviones v3: más alas, montantes, vigas, góndolas, carenado, cabina, tren, flotadores y lo que se compra (motor, hélice, lámina)
  rib: 0xd8bd88, key: 0xc9b6e4, strut: 0xe0c08a, boom: 0xc3d4ea, nacelle: 0xb9d0ec, cowl: 0x9fc0e6, canopy: 0x9ccbe6, gear: 0xb7bfca, wheel: 0x4a5059, float: 0xa9d8e6,
  duct: 0x9aa6b4, motor: 0x7d8590, prop: 0x8fa0b3, servo: 0x2f80f5,
  // balsa (balsaui.js)
  b_balsa: 0xe6cfa0, b_ply: 0xc79a63, b_birch: 0xd9b98a, b_pine: 0xe0b070, b_skin: 0xf0e2c0, b_ctrl: 0xf2a65a, b_rod: 0x3a3f47,
};
export const FOAM_LEGEND = [
  ['wing', 'Ala y cola (espuma)'], ['ctrl', 'Mandos (bisagra de papel)'], ['fuselage', 'Fuselaje'], ['former', 'Cuadernas y cortafuegos'], ['spar', 'Larguero de espuma'], ['rod', 'Carbono / brocheta'], ['hatch', 'Tapa'],
  ['strut', 'Montantes'], ['boom', 'Viga de cola'], ['nacelle', 'Góndolas'], ['cowl', 'Carenado'], ['canopy', 'Cabina'], ['gear', 'Tren'], ['wheel', 'Ruedas'], ['float', 'Flotadores'], ['key', 'Llaves de unión'],
  ['motor', 'Motor y hélice (se compran)'], ['duct', 'Tubo de escape (lámina)'],
];
// piezas que se ven a través de las demás en «Ver interior», y lo que no es espuma
const INNER = new Set(['former', 'rod', 'spar', 'rib', 'key', 'motor', 'duct', 'b_balsa', 'b_ply', 'b_birch', 'b_pine', 'b_ctrl', 'b_rod']), BOUGHT = new Set(['rod', 'motor', 'prop', 'duct']);

export function createFoam3D(view) {
  const native = typeof view.setAlt === 'function' && view.G && view.G.alt;
  const group = native ? view.G.alt : new THREE.Group();
  if (!native) {
    // (view3d.js antiguo en la caché del navegador: se esconden a mano la vista previa y las piezas reales)
    group.name = 'foam3d'; group.visible = false; view.scene.add(group);
    for (const g of [view.G && view.G.preview, view.G && view.G.real, view.G && view.G.deco, view.G && view.G.cuts].filter(Boolean)) {
      let v = g.visible;
      Object.defineProperty(g, 'visible', { configurable: true, enumerable: true, get: () => v && !on, set: (x) => { v = !!x; } });
    }
  }
  const mats = {};
  const matOf = (g) => mats[g] || (mats[g] = new THREE.MeshStandardMaterial({
    color: FOAM_COLORS[g] ?? 0xeeeeee, roughness: g === 'rod' || g === 'b_rod' ? 0.3 : 0.82, metalness: g === 'rod' ? 0.25 : 0, side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, envMapIntensity: 0.6,
    ...(g === 'prop' ? { transparent: true, opacity: 0.13, depthWrite: false, emissive: 0x7f93a8, emissiveIntensity: 0.7, side: THREE.FrontSide } : {}),
  }));
  const edgeMat = new THREE.LineBasicMaterial({ color: 0x1b1e23, transparent: true, opacity: 0.42, depthWrite: false });
  let on = false, meshes = [], hov = null, off = false;               // off = escondido mientras está abierto «Armar paso a paso» (foldlab.js)

  function clear() {
    for (const o of [...group.children]) {
      group.remove(o);
      o.material.dispose();
      o.traverse((n) => { if (n.geometry) n.geometry.dispose(); });
    }
    meshes = []; hov = null;
  }
  // aristas: las que manda el servidor (contornos de la plancha, {e: [x0,y0,z0,x1,y1,z1,…]}) o, si no hay, las que salen de la malla
  function edgesOf(p, geo) {
    if (!Array.isArray(p.e)) return new THREE.EdgesGeometry(geo, 25);
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(p.e, 3));
    return g;
  }
  /* plates = [{id, name, group, mesh:{v,i}, e?, num?, part?}] (foamgeo.foamModel, o model3d de POST /api/plane/foam en los aviones v3) */
  let inside = false;
  const shown = (m) => !off && !(inside && m.userData.soft);           // soft (balsa: chapas y un lateral) = translúcida siempre, y fuera del todo en «Ver por dentro»
  function interior(enabled) {
    inside = enabled;
    for (const m of meshes) {
      if (m.userData.soft) { m.visible = shown(m); Object.assign(m.material, { transparent: true, opacity: 0.3, depthWrite: false }); m.material.needsUpdate = true; continue; }
      if (INNER.has(m.userData.group) || m.userData.group === 'prop') continue;
      Object.assign(m.material, { transparent: enabled, opacity: enabled ? 0.14 : 1, depthWrite: !enabled });
      m.material.needsUpdate = true;
    }
    view.req();
  }
  function set(plates) {
    clear();
    for (const p of plates || []) {
      if (!p.mesh || !p.mesh.i || !p.mesh.i.length) continue;
      const geo = geoFrom(p.mesh, CREASE);
      const m = new THREE.Mesh(geo, matOf(p.group).clone());
      m.castShadow = p.group !== 'prop'; m.receiveShadow = false;
      m.userData = { id: p.id, name: p.name, group: p.group, part: 'foam', num: p.num || null, piece: p.part || null, shape: !!p.shape, soft: !!p.soft, tip: p.tip || '' };
      const e = new THREE.LineSegments(edgesOf(p, geo), edgeMat);
      e.raycast = () => {};
      m.add(e);
      m.visible = shown(m);
      group.add(m); meshes.push(m);
    }
    interior(inside);
    if (on) { if (view.fitShadow) view.fitShadow(); }
    view.req();
  }
  function visible(v) {
    on = !!v;
    if (native) view.setAlt(on); else { group.visible = on; view.req(); }
    if (!on) tip.hidden = true;
  }
  function box() {
    const b = new THREE.Box3();
    for (const m of meshes) { m.geometry.computeBoundingBox(); b.union(m.geometry.boundingBox); }
    return b.isEmpty() ? null : b;
  }

  // ---- globo con el nombre de la placa bajo el ratón
  const root = view.el, cv = view.renderer.domElement;
  const tip = document.createElement('div');
  tip.className = 'ftip'; tip.hidden = true;
  root.append(tip);
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let raf = 0, last = null;
  function hoverNow() {
    raf = 0;
    const e = last;
    const blocked = !on || !e || e.buttons || root.classList.contains('plans-on') || (view.printMode);
    if (blocked) { setHov(null); tip.hidden = true; return; }
    const r = cv.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, view.camera);
    const h = ray.intersectObjects(meshes.filter(m => m.visible), false)[0];
    setHov(h ? h.object : null);
    if (!h) { tip.hidden = true; return; }
    const U = h.object.userData;
    if (U.shape) tip.innerHTML = `<b>${escH(U.name)}</b><small>calculando sus placas…</small>`;
    else if (U.tip) tip.innerHTML = `<b>${U.num ? `${+U.num} · ` : ''}${escH(U.tip)}</b>`;
    else tip.innerHTML = `<b>${U.num ? `${+U.num} · ` : ''}${escH(U.name)}</b><small>${BOUGHT.has(U.group) ? 'esto se compra (no sale en los planos)' : `placa de espuma de ${escH(String(thick))} mm${U.num ? ` · pieza nº ${+U.num} de los planos` : ''}`}</small>`;
    const rr = root.getBoundingClientRect();
    tip.hidden = false;
    tip.style.left = Math.min(rr.width - tip.offsetWidth - 8, e.clientX - rr.left + 14) + 'px';
    tip.style.top = Math.max(4, e.clientY - rr.top - tip.offsetHeight - 10) + 'px';
  }
  function setHov(m) {
    if (m === hov) return;
    if (hov && hov.material) hov.material.emissive.setHex(0x000000);
    hov = m;
    if (hov && hov.material) hov.material.emissive.setHex(0x2a3a4c);
    view.req();
  }
  cv.addEventListener('pointermove', (e) => { last = e; if (on && !raf) raf = requestAnimationFrame(hoverNow); });
  cv.addEventListener('pointerleave', () => { last = null; setHov(null); tip.hidden = true; });
  let thick = 5;
  function suspend(v) { off = !!v; for (const m of meshes) m.visible = shown(m); tip.hidden = true; view.req(); }
  return { suspend, interior, set, visible, box, group, get on() { return on; }, setThickness: (t) => { thick = t; }, count: () => meshes.length, groups: () => new Set(meshes.map((m) => m.userData.group)), approx: () => meshes.some((m) => m.userData.shape) };
}
const escH = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
