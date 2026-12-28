import { stats, isFW } from './geom.js?v=3';
import { decir, cerca } from './equilibrio.js?v=1';
import { ic } from './icons.js?v=1';

const groups = {frame:'Estructura', battery:'Batería', motor:'Motor', gear:'Servos y electrónica', extra:'Lastre o carga'};
const bound = (n,a,b)=>Math.min(b,Math.max(a,n));
const mm = x=>x.toFixed(1);

// X en mm, masas en g. La estimación de inicio reparte la tara prevista
// entre las piezas de la vista previa, con el centro de cada caja como brazo.
// B = equilibrio() de equilibrio.js: las mismas masas, batería y plomo que dicen «Datos de vuelo», Simple y la galería. Sin B (no se pudo calcular), una estimación con la batería donde equilibra.
const KIT={motor:'motor',variador:'gear',receptor:'gear',cables:'gear',servos:'gear',Plomo:'extra'};
const placed=()=>globalThis.plane?.radio?.masses?.()||null;      // servos puestos en «Servos y mandos» (radiolab.js): [[g,x]…]
export function loadingModel(d,pieces,B=null,servos=placed()) {
  const w=d.wing, fw=isFW(d), s=stats(d), m=d.mass, input=d.balanceLab||{};
  let lo=fw?Math.min(0,+w.x,+d.pod.x):0;
  let hi=fw?Math.max(+w.x + +w.root_chord,+w.x + +w.sweep + +w.tip_chord,+d.pod.x + +d.pod.length):+d.fuselage.length;
  const length=Math.max(1,hi-lo);
  let total=0,moment=0;
  for(const p of pieces) {
    if(!p.box || !(p.mass_g>0))continue;
    total+=+p.mass_g;
    moment+=p.mass_g*(p.box.min[0]+p.box.max[0])/2;
  }
  const sg=servos?servos.reduce((v,q)=>v+q[0],0):0, sx=servos?servos.reduce((v,q)=>v+q[0]*q[1],0):0, rx=+m.rx_esc_g||35;
  const battery=+m.battery_g||150, motor=+m.motor_g||35, gear=servos?rx+sg:rx+(+m.servo_g||9)*(fw?2:4);
  const base={
    frame:[Math.max(1,m.target_g-battery-motor-gear), total?moment/total:s.cg_x],
    battery:[battery,lo+length*.14],motor:[motor,lo+length*(fw ? .93 : .035)],
    gear:[gear,servos?(rx*s.cg_x+sx)/gear:s.cg_x],extra:[0,lo+length*.5]
  };
  const known=!!(B && B.parts);
  if(known) {
    const sum={frame:[0,0],motor:[0,0],gear:[0,0],extra:[0,0]};
    for(const [g,x,k] of B.parts){const t=sum[KIT[k]||'frame'];t[0]+=g;t[1]+=g*x;hi=Math.max(hi,x);lo=Math.min(lo,x);}
    const lead=B.wood?0:B.ballast||B.aft||0;                       // el plomo que hace falta ya sale puesto en «Lastre o carga» (en balsa viene dentro de las masas)
    if(lead>.5){sum.extra[0]+=lead;sum.extra[1]+=lead*B.leadX;}
    for(const [id,[g,q]] of Object.entries(sum))base[id]=[g,g>0?q/g:id==='extra'?lo+length*.5:s.cg_x];
    base.battery=[(B.E.nb||1)*B.E.batt.g,B.xBest];
    lo=Math.min(lo,B.xBest);hi=Math.max(hi,B.xBest);
  } else {
    const o=Object.entries(base).filter(([id])=>id!=='battery').map(([,q])=>q), M=o.reduce((v,q)=>v+q[0],battery), Q=o.reduce((v,q)=>v+q[0]*q[1],0);
    base.battery[1]=bound((M*s.cg_x-Q)/battery,lo,hi);
  }
  const rows=Object.keys(groups).map(id=>({
    id,name:groups[id],g:bound(Number(input[id]?.g??base[id][0]),id==='frame'?1:0,100000),
    x:bound(Number(input[id]?.x??base[id][1]),lo,hi)
  }));
  const own=Object.keys(groups).some(id=>input[id]);
  return {rows,lo,hi,s,kit:known,own,say:decir(B),front:known && !B.aft?B.leadX:lo,bat:known?[Math.min(B.bmin,B.xBest),Math.max(B.bmax,B.xBest)]:[lo,hi],trim:input.trim??true,rho:bound(+(input.rho??1.225),.01,2),speed:bound(+(input.speed??12),0,150),cl:bound(+(input.cl??.6),-3,3),cm:bound(+(input.cm??-.04),-1,1)};
}

export function solve({rows,s,rho,speed,cl,cm,trim}) {
  const mass=rows.reduce((v,r)=>v+r.g,0);
  const cg=rows.reduce((v,r)=>v+r.g*r.x,0)/mass;
  const ac=s.x_le_MAC+s.MAC/4;
  const qS=.5*rho*speed**2*s.S_mm2/1e6;
  const weight=mass*.00980665;
  // Fuerzas verticales positivas hacia arriba. Momento positivo de morro arriba.
  // Lw + Lt = W y Lt·lh = W·(xCG − xAC) + q·S·MAC·Cm.
  const tail = s.lh>1 && qS>0 ? (weight*(cg-ac)+qS*s.MAC*cm)/s.lh : null;
  const requiredCL=tail===null?null:(weight-tail)/qS;
  if(trim && requiredCL!==null) cl=requiredCL;
  const lift=qS*cl;
  const cp=Math.abs(cl)>.0001 && qS>0 ? ac-s.MAC*cm/cl:null;
  const bat=rows.find(r=>r.id==='battery');
  const target=bat.g>0 ? bat.x+(s.cg_x-cg)*mass/bat.g:null;
  return {mass,cg,ac,cp,lift,weight,target,bat,tail,requiredCL,cl,tailX:ac+s.lh,trimmed:trim && tail!==null};
}

export function balanceLab({read,pieces,commit,markers,view,balance=()=>null,cabe=()=>null}) {
  const tabs=document.querySelector('#inspect-tabs'), right=document.querySelector('#right');
  const btn=document.createElement('button');
  btn.type='button'; btn.dataset.ins='equilibrio'; btn.setAttribute('aria-pressed','false'); btn.textContent='Equilibrio';
  const flight=tabs.lastElementChild;
  tabs.insertBefore(btn,flight);
  const pane=document.createElement('div');
  pane.id='balance-lab';
  right.querySelector('.rbody').before(pane);
  let model; const open={};                                       // qué apartados dejó abiertos
  const q=t=>` data-tip="${t}"`;
  const visor=()=>!!document.querySelector('#view.eq-on');           // con la tarjeta de equilibrio a la vista, el plomo ya está dicho (equipo3d.js)
  const sec=(id,t,sum,html)=>`<details class="sec" data-lab="${id}" ${open[id]?'open':''}><summary><span>${t}</span><small>${sum}</small>${ic('abajo','s')}</summary><div class="body">${html}</div></details>`;
  pane.addEventListener('toggle',e=>{if(e.target.dataset.lab)open[e.target.dataset.lab]=e.target.open;},true);
  function render() {
    model=loadingModel(read(),pieces(),balance());
    const {lo,hi,rows}=model, bat=rows.find(r=>r.id==='battery'), Z=model.kit&&cabe();
    model.fit=v=>Z&&Z.length&&Number.isFinite(v)?cerca(Z,v):v; bat.x=model.fit(bat.x); if(Z&&Z.length)model.bat=[Z[0][0],Z[Z.length-1][1]];
    pane.innerHTML=`<div class="lab-read"></div>
      <div class="lab-bat"><div class="fl"><label for="lab-bx" class="u-lab"${q(`${!model.own&&model.say&&model.say.lvl!=='wait'?`${model.say.text} `:''}Su centro, desde el morro. También se arrastra en el dibujo.`)}>Batería</label><span class="nv"><input id="lab-bx" data-row="battery" name="x" type="number" min="${lo}" max="${hi}" step="any" value="${mm(bat.x)}"><i>mm</i></span></div>
        <input class="rng" aria-label="Mover batería" data-row="battery" name="x" type="range" min="${model.bat[0]}" max="${model.bat[1]}" step="0.1" value="${bat.x}" tabindex="-1"></div>
      <div class="lab-target"></div><button type="button" class="u-b u-l u-w" data-goto hidden></button>
      ${sec('masas','Pesos y posiciones','',`<div class="lab-row"><b class="u-lab"${q(model.kit?'Salen de las piezas y del equipo que propone el programa. Cámbialos por lo que peses.':'Estimados con el peso objetivo. Cámbialos por lo que peses.')}>Elemento</b><b>g</b><b class="u-lab"${q('Centro de cada cosa, en milímetros desde el morro')}>mm</b></div>
      ${rows.map(r=>`<div class="lab-row"><span>${r.name}</span>
        <input aria-label="${r.name} en gramos" data-row="${r.id}" name="g" type="number" min="${r.id==='frame'?1:0}" max="100000" step="any" value="${mm(r.g)}">
        <input aria-label="X de ${r.name}" data-row="${r.id}" name="x" type="number" min="${lo}" max="${hi}" step="any" value="${mm(r.x)}"></div>`).join('')}
      <button type="button" class="u-b u-l u-w" data-reset>${ic('automatico','s')}Volver a lo estimado</button>`)}
      ${sec('lift','Sustentación del ala','',`${model.s.lh>1?`<label class="sw"><input type="checkbox" name="trim" ${model.trim?'checked':''}><span class="knob"></span><span class="u-lab"${q('Calcula el CL y la fuerza de la cola para volar recto, sin contar empuje, resistencia ni pérdida.')}>Vuelo nivelado</span></label>`:''}
      ${[['speed','Velocidad','m/s',0,150,''],['rho','Densidad del aire','kg/m³',.01,2,''],['cl','Coeficiente CL','',-3,3,'Cuánto levanta el ala con este ángulo'],['cm','Momento Cm','',-1,1,'En el primer cuarto de la cuerda media']].map(([id,label,u,a,b,h])=>`<div class="fl"><label for="lab-${id}"${h?` class="u-lab"${q(h)}`:''}>${label}</label><span class="nv"><input id="lab-${id}" type="number" name="${id}" min="${a}" max="${b}" step="any" value="${model[id]}"><i>${u}</i></span></div>`).join('')}
      <div class="lab-lift"></div>
      <button type="button" class="u-lab"${q('CG = Σ(m · x) / Σm. L = ½ ρ V² S CL. Centro de presión del ala ≈ ¼ MAC − MAC · Cm / CL desde el borde de ataque de la MAC. Cm y el CL manual son supuestos. En la cola, un número con menos empuja hacia abajo.')}>Fórmulas</button>`)}
      <p class="u-leg">Estimado. Comprueba el CG antes de volar.</p>`;
    draw();
  }
  const paintBat=v=>{const r=pane.querySelector('.lab-bat .rng');r.style.setProperty('--pct',`${((v-model.bat[0])/(model.bat[1]-model.bat[0]||1)*100).toFixed(1)}%`);};
  function draw() {
    paintBat(model.rows.find(r=>r.id==='battery').x);
    const {s,lo,hi}=model, {mass,cg,cp,lift,weight,target,bat,tail,cl}=solve(model);
    const auto = model.trim && tail!==null;
    const field=pane.querySelector('[name=cl]');
    field.disabled=auto;
    if(field!==document.activeElement)field.value=cl.toFixed(3);
    const px=x=>10+220*(x-lo)/(hi-lo);
    const ok=cg>=s.cg_min-.3 && cg<=s.cg_max+.3, wait=!model.own && model.say && model.say.lvl==='wait';
    pane.querySelector('.lab-read').innerHTML=`<strong>${mm(cg)} mm</strong> · ${mm(mass)} g
      <svg viewBox="0 0 240 64" aria-label="Posiciones longitudinales">
      <path d="M10 29H230" stroke="#58748f" stroke-width="4"/>
      <rect x="${px(s.cg_min)}" y="20" width="${Math.max(1,px(s.cg_max)-px(s.cg_min))}" height="18" fill="#53df9444"/>
      <path d="M${px(cg)} 29l-6 10h12z" fill="#69efae"/>
      <text x="${bound(px(cg),14,226)}" y="53" fill="#69efae">CG</text>
      <rect x="${px(bat.x)-7}" y="24" width="14" height="10" fill="#51bcff" rx="2"/>
      <text x="${bound(px(bat.x),20,220)}" y="15" fill="#68caff">Bat.</text>
      ${cp!==null && cp>=lo && cp<=hi?`<path d="M${px(cp)} 41v-30m-4 6l4-6 4 6" fill="none" stroke="#ffbb51" stroke-width="2"/>`:''}</svg>
      <div class="${ok||wait?'ok':'wy'}">${wait?'Rango':ok?'En rango':cg<s.cg_min?'CG adelantado':'CG atrasado'}: ${Math.round(s.cg_min)}–${Math.round(s.cg_max)} mm</div>
      <small>Objetivo ${mm(s.cg_x)} mm · ${mm((cg-s.x_le_MAC)*100/s.MAC)} % MAC</small>`;
    const reach=bound(target,...model.bat), short=target===null?0:mass*(cg+(reach-bat.x)*bat.g/mass-s.cg_x)/Math.max(20,s.cg_x-model.front);      // g que faltan delante con la batería en su tope
    // dónde va la batería lo dice su campo; aquí, sólo lo que falta. Con lo calculado, el plomo (si la tarjeta no está para decirlo) o que no cabe
    const t=pane.querySelector('.lab-target'), P=!model.own && model.say && model.say.breve; delete t.dataset.sinTarjeta; t.hidden=false;
    if(P && P.plomo){t.dataset.sinTarjeta='';t.hidden=visor();}
    t.textContent=P?P.plomo||(P.bateria?'':P.texto):target===null?'Batería sin peso':Math.abs(target-reach)<=.5||cg+(reach-bat.x)*bat.g/mass<=(s.cg_x+s.cg_max)/2 && cg+(reach-bat.x)*bat.g/mass>=s.cg_min?'':
      short>0?'Faltan ≈ '+Math.ceil(short)+' g de plomo en el morro':'Pesado de morro: usa una batería más pequeña o pon peso en la cola.';
    const go=pane.querySelector('[data-goto]'), away=target!==null&&Math.abs(reach-bat.x)>.5; go.hidden=!away; if(away){go.dataset.goto=reach;go.innerHTML=`${ic('listo','s')}<span>Mover a ${mm(reach)} mm</span>`;}
    pane.querySelector('[data-lab=masas]>summary>small').textContent=`${Math.round(mass)} g`;
    pane.querySelector('.lab-lift').textContent=`Ala ${mm(lift)} N · Peso ${mm(weight)} N · Carga ${mm(mass/s.S_dm2)} g/dm²${auto?' · Cola '+tail.toFixed(2)+' N': ''} · Centro de presión ${cp===null?'—':mm(cp)+' mm'}`;
  }
  // Convertir el arrastre a una estación longitudinal con la cámara actual.
  // La captura se conserva en el contenedor porque las etiquetas se regeneran.
  const labels=document.querySelector('#labels');
  let drag=null;
  labels.addEventListener('pointerdown',e=>{
    if(e.button!==0 || !e.target.closest('.battery') || !right.classList.contains('balancing'))return;
    const battery=view.G.markers.getObjectByName('lab-battery');
    if(!battery)return;
    const rect=labels.getBoundingClientRect();
    const project=x=>{
      const v=battery.position.clone();v.x=x;
      const depth=-v.clone().applyMatrix4(view.camera.matrixWorldInverse).z;
      v.project(view.camera);
      return {x:v.x*rect.width/2,y:-v.y*rect.height/2,depth};
    };
    const a=project(model.lo),b=project(model.hi),p=project(battery.position.x);
    const dx=b.x-a.x,dy=b.y-a.y,n=dx*dx+dy*dy;
    if(n<100 || Math.min(a.depth,b.depth)<=0)return;
    drag={id:e.pointerId,a,b,dx,dy,n,x:e.clientX-p.x,y:e.clientY-p.y};
    labels.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  labels.addEventListener('pointermove',e=>{
    if(!drag || e.pointerId!==drag.id)return;
    const {a,b,dx,dy,n,x,y}=drag;
    const u=bound(((e.clientX-x-a.x)*dx+(e.clientY-y-a.y)*dy)/n,0,1);
    const fraction=u*a.depth/((1-u)*b.depth+u*a.depth);
    const slider=pane.querySelector('[type=range]');
    slider.value=model.lo+fraction*(model.hi-model.lo);
    slider.dispatchEvent(new Event('input',{bubbles:true}));
  });
  labels.addEventListener('lostpointercapture',()=>{if(drag){drag=null;commit();}});
  pane.oninput=e=>{
    const t=e.target, id=t.dataset.row, key=t.name, value=id==='battery'&&key==='x'?model.fit(t.valueAsNumber):t.valueAsNumber;
    if(key==='trim'){
      (read().balanceLab ||= {}).trim=model.trim=t.checked;
      draw();markers();return;
    }
    if(!Number.isFinite(value)||!t.validity.valid)return;
    const d=read();
    d.balanceLab ||= {};
    if(id){
      model.own=true;                                              // ya no es lo calculado: se dice lo que sale con lo que pusiste
      (d.balanceLab[id] ||= {})[key]=value;
      model.rows.find(r=>r.id===id)[key]=value;
      if(id==='battery' && key==='x')paintBat(value); if(id==='battery' && key==='x')for(const el of pane.querySelectorAll('[data-row=battery][name=x]'))if(el!==t)el.value=value;
    }else d.balanceLab[key]=model[key]=value;
    draw();markers();
  };
  pane.onchange=e=>{if(!e.target.validity.valid){render();return;}commit();markers();if(e.target.dataset.row==='battery'&&e.target.name==='x'){const v=mm(model.rows.find(r=>r.id==='battery').x);for(const el of pane.querySelectorAll('[data-row=battery][name=x]'))el.value=v;}};
  pane.onclick=e=>{const g=e.target.closest('[data-goto]');if(g){const r=pane.querySelector('[type=range]');r.value=g.dataset.goto;r.dispatchEvent(new Event('input',{bubbles:true}));commit();markers();return;}
    if(e.target.closest('[data-reset]')){delete read().balanceLab;commit();render();markers();}};
  tabs.addEventListener('click',e=>{
    if(e.target.tagName!=='BUTTON')return;
    const on=e.target===btn;
    right.classList.toggle('balancing',on);
    btn.classList.toggle('on',on);
    if(on){flight.classList.remove('on');render();document.querySelector('#v-marks:not(.on)')?.click();}
    markers();
  });
  return ()=>{if(right.classList.contains('balancing'))render();};
}
