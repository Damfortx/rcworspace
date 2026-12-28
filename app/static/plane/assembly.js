import { THREE as T, colorOf } from './view3d.js?v=6';
import { fromTemplate, stats } from './geom.js?v=3';
import { naca4, resample } from './airfoil.js?v=2';
import { silhouetteSvg } from './bodygeo.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';

// El visor de miniaturas comparte las geometrías con el modelo y conserva su propia cámara.
function thumbnailStudio() {
  const renderer = new T.WebGLRenderer({alpha:true,antialias:true});
  renderer.setSize(180,112);
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-1,1,1,-1,.01,20000);
  camera.up.set(0,0,1);
  scene.add(new T.HemisphereLight(0xe8f6ff,0x465775,1.55));
  const key = new T.DirectionalLight(0xffffff,2.3);
  key.position.set(-3,-4,6);
  scene.add(key);
  const mat = new T.MeshStandardMaterial({side:T.DoubleSide,roughness:.55});
  const mesh = new T.Mesh(new T.BufferGeometry(),mat);
  scene.add(mesh);
  return (canvas,obj,color) => {
    const skin = obj.userData.skin || obj;
    mesh.geometry = skin.geometry;
    if(color==null)mat.color.copy(skin.material.color);else mat.color.set(color);
    const b = mesh.geometry.boundingBox || (mesh.geometry.computeBoundingBox(),mesh.geometry.boundingBox);
    const c = b.getCenter(new T.Vector3()), size = b.getSize(new T.Vector3());
    const direction = size.y>size.x ? [-1,-.55,.85] : [-.6,-1,.65];
    camera.position.copy(c).addScaledVector(new T.Vector3(...direction),5000);
    camera.lookAt(c); camera.updateMatrixWorld();
    const box = b.clone().applyMatrix4(camera.matrixWorldInverse).getSize(new T.Vector3());
    const h = Math.max(box.x*112/180, box.y,1)*.54;
    camera.top=h;camera.bottom=-h;camera.right=h*180/112;camera.left=-camera.right;
    camera.updateProjectionMatrix();
    renderer.render(scene,camera);
    canvas.getContext('2d').drawImage(renderer.domElement,0,0);
  };
}

// planta real del avión (silueta de bodygeo.js). En la vista desde arriba el perfil casi no se nota: basta uno genérico
const flat=resample(naca4('2410'));
const plan=(d,getAf=()=>flat)=>{try{return silhouetteSvg(d,getAf,{view:'top'});}catch(err){console.warn('silueta',err);return '';}};

/* getAf: los perfiles de verdad. bodygeo.js recuerda el último que le dieron: con el genérico, la altura de la hélice salía unos milímetros distinta */
export function assembly(view, getAf) {
  const right=document.querySelector('#right');
  const title=right.querySelector('.pt');                         // en el teléfono se lee este título; en el computador, las tres pestañas
  const tabs=document.createElement('nav');
  tabs.id='inspect-tabs'; tabs.className='u-seg'; tabs.setAttribute('aria-label','Qué se ve');
  tabs.innerHTML='<button type="button" class="on" data-ins="piezas" aria-pressed="true">Piezas</button><button type="button" data-ins="datos" aria-pressed="false">Datos</button>';
  new MutationObserver(()=>{for(const b of tabs.children){const on=b.classList.contains('on');if(b.getAttribute('aria-pressed')!==String(on))b.setAttribute('aria-pressed',String(on));if(on&&title.textContent!==b.textContent)title.textContent=b.textContent;}}).observe(tabs,{subtree:true,childList:true,attributes:true,attributeFilter:['class']});
  const panel=document.createElement('section');
  panel.id='assembly';
  panel.innerHTML=`<div class="overview"></div><div class="filter"><label>${ic('buscar','s')}<input type="search" placeholder="Buscar pieza" aria-label="Buscar pieza"></label><button type="button" class="u-ib" ${tip('Vuelve a enseñar las piezas que escondiste',{n:'Mostrar todas'})}>${ic('ver')}</button></div><div class="parts"></div>`;
  const flight=right.querySelector('.rbody');
  title.after(tabs); flight.before(panel);
  function tab(mount) {
    right.classList.toggle('mount',mount);
    tabs.firstElementChild.classList.toggle('on',mount);
    tabs.lastElementChild.classList.toggle('on',!mount);
  }
  tab(true);
  tabs.onclick=e=>{if(e.target.tagName==='BUTTON')tab(e.target===tabs.firstElementChild);};
  const list=panel.querySelector('.parts'), search=panel.querySelector('input');
  let rows=[], draw, timer;
  const observer=new IntersectionObserver(entries=>{
    for(const entry of entries) if(entry.isIntersecting) {
      const canvas=entry.target, obj=canvas.aircraftPart;
      if(canvas.isConnected && obj.parent) {
        draw ||= thumbnailStudio();
        draw(canvas,obj,canvas.aircraftColor);
      }
      observer.unobserve(canvas);
    }
  },{root:list});
  const objects=()=>view.altOn?view.G.alt.children:view.activeGroups().filter(g=>!g.userData.extra);
  function filter() {
    const text=search.value.trim().toLocaleLowerCase();
    rows.forEach(({row})=>row.hidden=!(window.i18n?window.i18n.textOf(row):row.textContent).toLocaleLowerCase().includes(text));
  }
  search.oninput=filter;
  function showAll() {
    view.resetPart();
    if(view.altOn) objects().forEach(m=>m.visible=true);
    else window.plane.showAll();
    view.req();
  }
  panel.querySelector('.filter button').onclick=showAll;
  function refresh(){
    const d=window.plane.design(), s=stats(d), pieces=objects();
    const grams=Math.round(window.plane.stats?.().print_g||0);
    panel.querySelector('.overview').innerHTML=`<div>${plan(d,getAf)}</div><div><strong>${pieces.length}</strong> <span>${view.altOn?'elementos':'piezas'}</span>${view.altOn||!grams?'':`<small>≈ ${grams} g</small>`}</div>`;
    panel.querySelector('.overview').dataset.tip=`${Math.round(d.wing.span)} mm de envergadura · ${s.S_dm2.toFixed(1)} dm² · AR ${s.AR.toFixed(2)}`;
    observer.disconnect();
    const top=list.scrollTop;
    list.replaceChildren();
    rows=pieces.map((obj,i)=>{
      const u=obj.userData, name=u.name||u.piece?.name||u.id;
      const row=document.createElement('div');
      row.innerHTML=`<button type="button" class="part"><canvas width="180" height="112"></canvas><span><b></b><small></small></span></button><button type="button" class="eye u-ib" ${tip('',{n:'Ocultar pieza'})}>${ic('ver')}</button>`;
      const canvas=row.querySelector('canvas'), eye=row.lastElementChild;
      const skin=u.skin||obj;
      if(!skin.geometry.boundingBox)skin.geometry.computeBoundingBox();
      const size=skin.geometry.boundingBox.getSize(new T.Vector3());
      row.querySelector('b').textContent=name;
      row.querySelector('small').textContent=size.toArray().map(Math.round).join(' × ')+' mm';
      canvas.aircraftPart=obj; canvas.aircraftColor=view.altOn||!u.piece?null:colorOf(u.piece,i,'pieces');      // el mismo color que en la vista «Piezas»
      observer.observe(canvas);
      list.append(row);
      function toggle(){
        view.resetPart();
        if(view.altOn)obj.visible=!obj.visible;
        else if(obj.visible) window.plane.hide(u.id);
        else window.plane.showPiece(u.id);
        view.req();
      }
      eye.onclick=toggle;
      row.firstElementChild.onclick=()=>{
        view.resetPart();
        if(!obj.visible)toggle();
        if(view.printMode || view.el.dataset.vmode!=='solid') window.plane.viewMode('solid');
        view.inspectPart(obj);
      };
      return {obj,row,eye};
    });
    filter();list.scrollTop=top;
    updateRows();
  }
  function updateRows(){
    for(const {obj,row,eye} of rows) {
      const off=!obj.visible;
      if(row.classList.contains('off')!==off) {
        row.classList.toggle('off',off);
        eye.dataset.tn=off?'Mostrar pieza':'Ocultar pieza';
        eye.setAttribute('aria-label',eye.dataset.tn); eye.innerHTML=ic(off?'ocultar':'ver');
      }
      const active=!!obj.userData.manualOffset;
      if(row.classList.contains('chosen')!==active)row.classList.toggle('chosen',active);
    }
  }
  view.on('frame', updateRows);
  for(const ev of ['pieces','show','alt']) view.on(ev,()=>{clearTimeout(timer);timer=setTimeout(refresh,120);});
  for(const item of document.querySelectorAll('[data-tpl]'))item.querySelector('.ti').innerHTML=plan(fromTemplate(item.dataset.tpl));
  const expand=document.createElement('button');
  expand.id='stage'; expand.type='button'; expand.className='u-ib';
  const paint=(big)=>{expand.innerHTML=ic(big?'cerrar':'escala')+(big?'<span class="n">Volver</span>':'');expand.dataset.tn=big?'Volver':'Ampliar';expand.dataset.tip=big?'Vuelve a los paneles':'Esconde los paneles';expand.setAttribute('aria-label',big?'Volver':'Ampliar');};
  paint(false);
  (view.el.querySelector('#vside')||view.el).append(expand);
  expand.onclick=()=>{
    const big=document.body.classList.toggle('stage');
    paint(big);
    setTimeout(()=>view.setView('fit'),150);                     // (cuando el lienzo ya tiene su tamaño nuevo)
  };
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape' && document.body.classList.contains('stage') && !document.querySelector('dialog[open]'))expand.click();
  });
  refresh();
}
