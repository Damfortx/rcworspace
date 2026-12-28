import { THREE as T } from './view3d.js?v=6';
import { isV3 } from './geom.js?v=3';
import { hasBody } from './bodygeo.js?v=1';
import { PAINT_GLSL, PAINT_KIND, paintOf, schemeIndex } from './paint.js?v=1';

// Acabado exclusivo del visor. Las coordenadas son las del modelo sin separar.
export function studio(view, allowed) {
  const extras = new T.Group();
  view.scene.add(extras);
  // los tres colores de muestra salen en «Colores» (paso Motor) mientras el avión no tenga pintura propia; «Pintado» es una de las vistas de arriba (viewmodes.js)
  const SAMPLES = [['#ff601c', 'Naranja'], ['#00dfc6', 'Turquesa'], ['#fb2454', 'Carmín']]; let sampled = '#ff601c';
  const enabled = {value:true}, v3Paint = {uPaintOn:{value:true},uC1:{value:new T.Color()},uC2:{value:new T.Color()},uC3:{value:new T.Color()},uScheme:{value:0},uSpan:{value:1000}};
  let painted = false;                     // ¿el diseño lleva pintura propia (d.paint)?
  const paint = {value:new T.Color(0xff5209)}, span = {value:500};
  const own = {value:false}, camo = {value:false}, cBase = {value:new T.Color()}, cInk = {value:new T.Color()}, cBand = {value:new T.Color()};      // foamboard con pintura propia: sus tres colores (las placas no traen coordenadas de pintura, así que el dibujo es de franjas)
  function sync() {
    const on = allowed() && !view.isReal &&
      !view.printMode && !view.exploded && !view.el.classList.contains('cutting') &&
      (!view.el.dataset.vmode || view.el.dataset.vmode==='solid') && !document.querySelector('body.foam #foam-inside.on');
    enabled.value = on;
    // la pintura del diseño también se ve con las piezas separadas (los adornos ilustrativos no)
    v3Paint.uPaintOn.value = painted && !view.isReal && !view.printMode && !view.altOn && allowed() && !view.el.classList.contains('cutting') && (!view.el.dataset.vmode || view.el.dataset.vmode==='solid');
    extras.visible = on && !view.el.matches('.isolated,.moving-hull');
    view.req();
  }
  new MutationObserver(sync).observe(view.el,{attributes:true,attributeFilter:['class','data-vmode']});
  for(const event of ['explode','show','recolor','alt']) view.on(event,sync);
  view.el.addEventListener('click',(e)=>{if(e.target.closest('#vtop,#vside'))queueMicrotask(sync);});
  function stripe(mesh, group, foam) {
    const kind = ['wing','wing2','wing3','htail','winglet','vtail'].includes(group) ? 1 :
      ['fuselage','pod','hatch','cowl','nacelle','float'].includes(group) ? 2 :
      ['ctrl','aileron','elevator','rudder','elevon'].includes(group) ? 3 : 0;
    if(!kind || mesh.material.userData.painted) return;
    const m = mesh.material;
    m.userData.painted = true;
    m.customProgramCacheKey = ()=>'studio'+kind+(foam?'f':'');
    m.onBeforeCompile = shader => {
      Object.assign(shader.uniforms,{studioOn:enabled,paint,halfSpan:span,...(foam ? {ownOn:own,camoOn:camo,cBase,cInk,cBand} : {})});
      shader.vertexShader = 'varying vec3 localP;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nlocalP=position;');
      shader.fragmentShader = 'varying vec3 localP; uniform bool studioOn; uniform vec3 paint; uniform float halfSpan;\n'+(foam ? 'uniform bool ownOn; uniform bool camoOn; uniform vec3 cBase; uniform vec3 cInk; uniform vec3 cBand;\n' : '')+shader.fragmentShader.replace('#include <color_fragment>',`
        #include <color_fragment>
        if(studioOn) {
          vec3 ink=vec3(.006,.025,.061), white=vec3(.85,.90,.94);
          float u=(abs(localP.y)+localP.x*.18)/halfSpan;
          float t=(localP.z-localP.x*.028)/halfSpan;
          vec3 base=white;
          if(${kind}==1) {
            if(u>.77 && u<.81 || u>.84 && u<.96 || u>1.06) base=ink;
            if(u>.96 && u<1.06 || u>.70 && u<.74) base=paint;
            if(localP.z>halfSpan*.18 && abs(localP.y)<halfSpan*.09)
              base=mod(floor(localP.x*40./halfSpan)+floor(localP.z*40./halfSpan),2.)<1.?ink:white;
          } else if(${kind}==2) {
            base=t>.022?white:ink;
            if(abs(t-.014)<.011 || localP.x<halfSpan*.048) base=paint;
            if(abs(t+.009)<.003) base=white;
          } else base=paint;
          ${foam ? `if(ownOn) {
            base=cBase;
            if(camoOn) { if(sin(localP.x*9./halfSpan+2.*sin(localP.y*7./halfSpan))+sin(localP.y*11./halfSpan+localP.z*6./halfSpan)>.35) base=cInk; }
            else if(${kind}==2) { if(abs(t-.014)<.016) base=cInk; else if(abs(t+.009)<.004) base=cBand; }
            else { if(u>.72 && u<.90) base=cInk; if(u>.92 && u<.95) base=cBand; }
          }` : ''}
          diffuseColor.rgb=base;
        }`);
    };
    m.needsUpdate=true;
  }
  // pintura del diseño (paint.js): el patrón sale de las coordenadas de pintura de cada vértice
  function scheme(mesh, piece) {
    const m = mesh.material, kind = PAINT_KIND[piece.kind] || PAINT_KIND[piece.group] || 0;
    if(!kind || m.userData.painted || !mesh.geometry.attributes.paintUv) return;
    m.userData.painted = true;
    m.customProgramCacheKey = ()=>'pintura'+kind;
    m.onBeforeCompile = shader => {
      Object.assign(shader.uniforms,v3Paint);
      shader.vertexShader='attribute vec3 paintUv; varying vec3 vPaint; varying vec3 vPos;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvPaint=paintUv; vPos=position;');
      shader.fragmentShader=PAINT_GLSL+'\n'+shader.fragmentShader.replace('#include <color_fragment>',`#include <color_fragment>\nif(uPaintOn) diffuseColor.rgb=paintAt(${kind});`);
    };
    m.needsUpdate=true;
  }
  // las placas de foamboard llegan más tarde (las calcula el servidor o el navegador): cada vez que cambian se vuelven a pintar, y así no sale unas veces pintado y otras no
  const foamy = () => { for(const m of view.G.alt.children) if(m.material) stripe(m,m.userData.group,true); view.req(); };
  view.on('alt',on=>{ if(on && document.documentElement.classList.contains('simple')) foamy(); });
  const api = d => {
    span.value=d.wing.span/2;
    painted=!!d.paint && d.type!=='flying_wing'; own.value=!!d.paint;
    if(own.value) { const p=paintOf(d); [cBase,cInk,cBand].forEach((c,i)=>{ const v=c.value.set(p['c'+(i+1)]), h=v.getHSL({}); v.setHSL(h.h,Math.min(1,h.s*1.12),h.l*(h.s>.25?.80:.93)); }); camo.value=/camo/.test(p.scheme); if(p.scheme==='solid') { cInk.value.copy(cBase.value); cBand.value.copy(cBase.value); } }
    if(painted) { const p=paintOf(d); for(const k of ['1','2','3']) { const c=v3Paint['uC'+k].value.set(p['c'+k]), h=c.getHSL({}); c.setHSL(h.h,Math.min(1,h.s*1.12),h.l*(h.s>.25?.80:.93)); }   /* el tono ACES aclara mucho: se compensa */ v3Paint.uScheme.value=schemeIndex(p.scheme);v3Paint.uSpan.value=+d.wing.span; }
    for(const g of view.G.preview.children) if(g.userData.skin && !g.userData.extra) painted ? scheme(g.userData.skin,g.userData.piece) : stripe(g.userData.skin,g.userData.group);
    foamy();
    view.clear(extras);
    if(d.type!=='flying_wing' && d.fuselage.on && !isV3(d) && !hasBody(d)) dress(extras,d);   // v3: la hélice es la de verdad
    sync();
  };
  return Object.assign(api, { sync, SAMPLES, sample: (c) => { if(c) { sampled = c; paint.value.set(c); sync(); } return sampled; } });
}

// Motor y hélice de los tipos antiguos. Ni ruedas ni cabina: esos aviones no las llevan (types.json: gear y canopy = none) y nadie las encontraría entre las piezas.
function dress(group,d) {
  const f=d.fuselage, h=+f.height, s=Math.min(h,+f.width);
  const dark=0x101827, chrome=0xa3b3c1;
  function add(geo,color,x,y,z,metal=0) {
    const m=new T.Mesh(geo,new T.MeshStandardMaterial({color,metalness:metal,roughness: metal ? .25 : .55}));
    m.position.set(x,y,z);m.castShadow=true;group.add(m);return m;
  }
  function oval(color,x,y,z,a,b,c,metal=0) {
    const m=add(new T.SphereGeometry(1,32,20),color,x,y,z,metal);
    m.scale.set(a,b,c);return m;
  }
  function rod(a,b,r,color) {
    const v=new T.Vector3(...a), e=new T.Vector3(...b), mid=v.clone().lerp(e,.5);
    const m=add(new T.CylinderGeometry(r,r,v.distanceTo(e),20),color,...mid.toArray(),.64);
    m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),e.sub(v).normalize());
  }
  const z=.15*h, R=Math.min(s*1.34,d.wing.span*.115);
  rod([3,0,z],[-s*.26,0,z],s*.265,chrome);
  rod([-s*.05,0,z],[-s*.20,0,z],s*.28,dark);
  oval(dark,-s*.29,0,z,s*.34,s*.235,s*.235,.52);
  const angle=.84;
  for(const sign of [-1,1]) {
    const y=Math.cos(angle)*sign, up=Math.sin(angle)*sign;
    oval(dark,-s*.24,y*R*.55,z+up*R*.55,s*.045,R*.48,s*.098,.35).rotation.x=angle;
    oval(0xffad19,-s*.24,y*R*.94,z+up*R*.94,s*.046,R*.05,s*.052).rotation.x=angle;
  }
}
