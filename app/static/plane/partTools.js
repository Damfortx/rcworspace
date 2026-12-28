import { THREE } from './view3d.js?v=6';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';

export function partTools(view) {
  const panel = document.createElement('section');
  panel.className = 'part-tools';
  panel.hidden = true;
  view.el.append(panel);
  const canvas = view.renderer.domElement, ray = new THREE.Raycaster();
  const {camera,orbit} = view;
  let active, drag, reset = () => {}, move, focus;
  const original = new Map();
  function restoreOthers() {
    for (const [item,v] of original) item.visible = v;
    original.clear();
  }
  function inspect(obj) {
    if (active === obj) return;
    reset();
    if (!obj) return;
    active = obj;
    const foam = obj.userData.part === 'foam';
    const skin = foam ? obj : obj.userData.skin;
    const bounds = () => new THREE.Box3().setFromObject(skin);
    const size = bounds().getSize(new THREE.Vector3());
    const delta = new THREE.Vector3();
    // Copia translúcida en el encaje original, fuera del árbol de piezas seleccionables.
    const ghost = new THREE.Mesh(skin.geometry,new THREE.MeshBasicMaterial({
      color:0x5ad7ff, transparent:true, opacity:.23, depthWrite:false, side:THREE.DoubleSide
    }));
    ghost.visible = false;
    ghost.position.copy(obj.position);
    const outline = new THREE.LineSegments(new THREE.EdgesGeometry(skin.geometry,24),
      new THREE.LineBasicMaterial({color:0x77ddff,transparent:true,opacity:.85}));
    ghost.add(outline);
    // Resaltar el contorno incluso si la pieza queda detrás de otra en el montaje.
    const edge = new THREE.LineSegments(outline.geometry, new THREE.LineBasicMaterial({
      color:0x53e6ff, transparent:true, opacity:.95, depthTest:false, depthWrite:false
    }));
    edge.renderOrder=10;
    edge.raycast=()=>{};
    skin.add(edge);
    view.scene.add(ghost);
    const cue = () => { ghost.visible = !focused && !hidden && delta.lengthSq()>4; };
    const start = camera.position.clone(), target = orbit.target.clone();
    const oldTint = skin.material.emissive.clone();
    let hidden = false, focused = false;
    obj.userData.manualOffset = delta;
    view.el.classList.add('exploring');
    view.el.classList.toggle('moving-hull',['fuselage','hatch'].includes(obj.userData.group));
    skin.material.emissive.setHex(0x063951);
    panel.hidden = false;
    panel.innerHTML = `<header><b></b><span>${size.toArray().map(x=>x.toFixed(1)).join(' × ')} mm</span></header>
      <div><button type="button" class="primary"${tip('La sube para verla entera')}>${ic('arriba','s')}Elevar</button><button type="button"${tip('Esconde lo demás. También con doble clic')}>Explorar</button><button type="button">${foam?'Ocultar placa':'Ocultar piel'}</button><button type="button"${tip('La deja en su sitio')}>${ic('deshacer','s')}Restaurar</button></div>
      <details><summary>Posición en mm · solo vista</summary><div>${['x','y','z'].map(k=>`<label>${k.toUpperCase()}<input type="number" step="5" value="0" name="${k}"></label>`).join('')}</div></details>`;
    panel.querySelector('b').textContent = obj.userData.name || obj.userData.piece?.name || obj.userData.id;
    const [lift,solo,hide,close] = panel.querySelectorAll('button');
    const inputs = panel.querySelectorAll('input');
    function hideLayer(value) {
      hidden = value;
      cue();
      if (foam) obj.visible = !value;
      else {
        obj.userData.hideSkin = value;
        view.restylePiece(obj);
      }
      hide.textContent = value ? 'Mostrar' : foam ? 'Ocultar placa' : 'Ocultar piel';
      view.req();
    }
    move = v => {
      obj.position.sub(delta).add(v);
      delta.copy(v);
      cue();
      inputs.forEach(input => { if (input !== document.activeElement) input.value = v[input.name].toFixed(1); });
      panel.querySelector('summary').textContent = 'Δ XYZ  ' + v.toArray().map(n=>n.toFixed(1)).join(' / ') + ' mm · solo vista';
      view.req();
    };
    panel.oninput = e => {
      const v = e.target.valueAsNumber;
      if (Number.isFinite(v)) move(Object.assign(delta.clone(),{[e.target.name]:v}));
    };
    function restoreCamera() {
      view.cancelFlight();
      camera.position.copy(start);
      orbit.target.copy(target);
      orbit.update();
      view.req();
    }
    lift.onclick = () => {
      if (hidden) hideLayer(false);
      move(delta.clone().add(new THREE.Vector3(0,0, camera.position.distanceTo(orbit.target)*0.10)));
    };
    focus = solo.onclick = () => {
      if (focused) {
        restoreOthers(); restoreCamera();
      } else {
        if (hidden) hideLayer(false);
        for (const item of [...obj.parent.children,view.G.markers,view.G.deco,view.G.cuts]) {
          if (item === obj) continue;
          original.set(item,item.visible); item.visible = false;
        }
        view.setView('fit',false,bounds().expandByScalar(size.length()*0.12));
      }
      focused = !focused;
      cue();
      solo.textContent = focused ? 'Ver conjunto' : 'Explorar';
      view.el.classList.toggle('isolated',focused);
    };
    hide.onclick = () => {
      if (foam && focused) focus();
      hideLayer(!hidden);
    };
    if (!foam) {
      const info = document.createElement('button');
      info.textContent = 'Ficha técnica';
      panel.querySelector('details').append(info);
      info.onclick = () => { reset(); window.plane.select(obj.userData.id); };
    }
    reset = close.onclick = () => {
      restoreOthers();
      view.scene.remove(ghost);
      skin.remove(edge);
      edge.material.dispose();
      ghost.material.dispose();
      outline.material.dispose();
      outline.geometry.dispose();
      obj.position.sub(delta);
      delete obj.userData.manualOffset;
      if (hidden && obj.parent) hideLayer(false);
      skin.material.emissive.copy(oldTint);
      if (obj.parent && obj.parent.visible && !view.printMode) restoreCamera();
      active = drag = null;
      panel.hidden = true;
      panel.oninput = null;
      view.el.classList.remove('exploring','isolated','moving-hull');
      reset = () => {};
      view.req();
    };
    view.req();
  }
  function pointerRay(e) {
    const r = canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(2*(e.clientX-r.left)/r.width-1,1-2*(e.clientY-r.top)/r.height),camera);
    return ray.ray;
  }
  canvas.addEventListener('pointerdown', e => {
    if (e.button || !e.isPrimary || e.shiftKey || document.documentElement.classList.contains('simple') || view.printMode || view.el.classList.contains('cutting') ||
        !['solid',undefined].includes(view.el.dataset.vmode)) return;
    const r = pointerRay(e);
    const picked = view.altOn ? null : view.pick(e);
    if (!view.altOn && !picked) return;
    const obj = view.altOn ? ray.intersectObjects(view.G.alt.children.filter(m=>m.visible),false)[0]?.object :
      view.activeGroups().find(g=>g.userData.id===picked?.id);
    if (!obj) return;
    e.stopImmediatePropagation();
    canvas.setPointerCapture(e.pointerId);
    view.cancelFlight();
    inspect(obj);
    const center = new THREE.Box3().setFromObject(obj).getCenter(new THREE.Vector3());
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(camera.getWorldDirection(new THREE.Vector3()),center);
    drag = {id:e.pointerId,plane,origin:r.intersectPlane(plane,new THREE.Vector3()),base:obj.userData.manualOffset.clone()};
    canvas.style.cursor='grabbing';
  },true);
  canvas.addEventListener('pointermove', e=>{
    if (!drag || e.pointerId!==drag.id) return;
    e.stopImmediatePropagation();
    const point = pointerRay(e).intersectPlane(drag.plane,new THREE.Vector3());
    if (point && drag.origin) move(point.sub(drag.origin).add(drag.base));
  },true);
  for (const type of ['pointerup','pointercancel','lostpointercapture']) canvas.addEventListener(type,e=>{
    if (drag?.id!==e.pointerId) return;
    drag=null; canvas.style.cursor='';
    e.stopImmediatePropagation();
  },true);
  canvas.addEventListener('dblclick',e=>{
    if (!active) return;
    const hit = view.altOn ? (pointerRay(e),ray.intersectObject(active,false).length) : view.pick(e)?.id===active.userData.id;
    if (hit) focus();
  });
  document.addEventListener('keydown', e=>{if(e.key==='Escape' && active) reset();});
  view.on('frame', () => {
    if (active && (!active.parent || !active.parent.visible || view.printMode || view.el.dataset.vmode!=='solid')) reset();
  });
  view.inspectPart = inspect;
  view.resetPart = () => reset();
  return inspect;
}
