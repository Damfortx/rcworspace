// Taller de aviones RC — marcas del ala volante en la vista 3D: punto neutro (NP, línea morada) y ranura del CG bajo el ala.
// Se añaden a la escena de view3d.js como un grupo propio (no cambia nada del visor). Etiqueta HTML en #labels.
import * as THREE from 'three';

export function createFwMarks(view) {
  const group = new THREE.Group();
  group.name = 'fw-marks';
  view.scene.add(group);
  const box = view.el.querySelector('#labels');
  const lbl = document.createElement('div');
  lbl.className = 'lbl np';
  lbl.hidden = true;
  if (box) box.append(lbl);
  let pos = null, on = true, spec = null;
  const v3 = new THREE.Vector3();
  function place() {
    if (!pos || !on || !spec) { lbl.hidden = true; return; }
    v3.set(...pos).project(view.camera);
    const w = view.el.clientWidth, h = view.el.clientHeight, vis = v3.z < 1 && Math.abs(v3.x) < 1.2 && Math.abs(v3.y) < 1.2;
    lbl.hidden = !vis;
    if (vis) lbl.style.transform = `translate(${((v3.x + 1) / 2 * w).toFixed(1)}px, ${((1 - v3.y) / 2 * h).toFixed(1)}px)`;
  }
  if (view.orbit) view.orbit.addEventListener('change', place);
  addEventListener('resize', () => requestAnimationFrame(place));
  function clear() {
    for (const o of [...group.children]) { group.remove(o); if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); }
  }
  /* m = {np, cg, mac, zTop, slot:{x, y0, y1, z}} o null */
  function set(m) {
    spec = m; clear();
    if (!m) { pos = null; place(); view.req(); return; }
    const c = 0xc77dff, z0 = m.zTop + 6, z1 = m.zTop + 60;
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(m.np, 0, z0 - 30), new THREE.Vector3(m.np, 0, z1)]),
      new THREE.LineDashedMaterial({ color: c, dashSize: 6, gapSize: 4, transparent: true, opacity: 0.95 }));
    line.computeLineDistances();
    group.add(line);
    const tick = new THREE.Mesh(new THREE.ConeGeometry(4.5, 11, 18), new THREE.MeshStandardMaterial({ color: c, roughness: 0.4 }));
    tick.rotation.x = -Math.PI / 2;                      // punta hacia abajo (Z arriba)
    tick.position.set(m.np, 0, z1 + 5.5);
    group.add(tick);
    // flecha CG ← NP (margen estático)
    if (Number.isFinite(m.cg) && Math.abs(m.np - m.cg) > 0.5) {
      const zz = z0 + 4;
      const arr = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(m.np, 0, zz), new THREE.Vector3(m.cg, 0, zz)]),
        new THREE.LineBasicMaterial({ color: c, transparent: true, opacity: 0.8 }));
      group.add(arr);
    }
    if (m.slot) {
      const s = m.slot, g = new THREE.BoxGeometry(1.2, s.y1 - s.y0, 0.8);
      const slot = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x7bd88f }));
      slot.position.set(s.x, (s.y0 + s.y1) / 2, s.z);
      group.add(slot);
    }
    pos = [m.np, 0, z1 + 12];
    lbl.innerHTML = `NP ${Math.round(m.np)} mm`;
    place(); view.req();
  }
  function visible(v) { on = !!v; group.visible = on; place(); view.req(); }
  return { set, visible, place, group };
}
