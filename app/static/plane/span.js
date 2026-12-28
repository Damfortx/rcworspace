import { stats } from './geom.js?v=3';
import { kinkOf, isFW } from './tailless.js?v=2';
import { tip } from './tips.js?v=1';

// Escala ambas cuerdas por el mismo factor para conservar el estrechamiento.
export function spanPanel(box, d) {
  const field = box.querySelector('.fld[data-p="wing.span"]');
  if (!field) return;
  field.insertAdjacentHTML('afterend', `<div class="span-rule"><div class="fl"><label for="span-policy" class="u-lab"${tip('Qué pasa con el ancho del ala cuando cambias su largo')}>Al cambiar el largo</label></div>
    <select id="span-policy"><option value="">${d.assist?.auto?.wing ? 'Calcular lo demás' : 'Mantener el ancho'}</option>
    <option value="ar">Conservar el alargamiento</option><option value="area">Conservar la superficie</option></select>
    <output aria-live="polite"></output></div>`);
  const select = box.querySelector('#span-policy');
  select.value = d.wing.spanPolicy || '';
  select.onchange = () => { d.wing.spanPolicy = select.value; describeSpan(d); };
  describeSpan(d);
}

export function describeSpan(d, warning = '') {
  const out = document.querySelector('.span-rule output');
  if (!out) return;
  const w = d.wing, { S_dm2, AR } = stats(d);
  out.textContent = `${S_dm2.toFixed(2)} dm² · alargamiento ${AR.toFixed(2)}${warning ? `. ${warning}` : ''}`;
}

export function resizeWing(d, span) {
  const w = d.wing;
  if (!w.spanPolicy || span === +w.span) return true;
  const factor = w.spanPolicy === 'ar' ? span / w.span : w.span / span;
  const root = w.root_chord * factor, tip = w.tip_chord * factor;
  const k = kinkOf(d);
  if (root < 20 || tip < 10 || Math.max(root, tip) > (isFW(d) ? 900 : 800)) return false;
  if (isFW(d) && w.kink?.on) {
    if (!k) return false;
    const y = k.y * span / w.span, chord = k.c * factor;
    if (y < 5 || y > 2000 || y >= span / 2 - 20 || chord < 10 || chord > 900) return false;
    Object.assign(w.kink, { y, chord });
  }
  if (d.assist?.auto) d.assist.auto.wing = false;
  Object.assign(w, {root_chord: root, tip_chord: tip});
  return true;
}

import { TYPES, applyAuto, allAuto, kindOf, posFromZ } from './sizing.js?v=3';

export function askScale(d, getAf, accept) {
  const options=TYPES.filter(t=>t.kind===kindOf(d));
  const fw=isFW(d);
  const dialog=document.createElement('dialog');
  dialog.id='resize-aircraft';
  const choices=fw ? [['fuselage','Cápsula y hélice'],['vtail','Derivas'],['cg','Posición de cápsula'],['htail','Elevones']] :
    [['fuselage','Largo y sección del cuerpo'],['htail','Cola horizontal'],['vtail','Deriva vertical'],['cg','Posición del ala']];
  choices.push(['cuts','Repartir cortes de impresión'],['mass','Peso objetivo']);
  if(!d.wing.spanPolicy)choices.unshift(['wing','Cuerdas, flecha y diedro']);
  dialog.innerHTML=`<h2>Envergadura de ${+d.wing.span} mm</h2>
    <label>¿Qué tipo de avión quieres?<select>${options.map(t=>`<option value="${t.id}">${t.name}</option>`).join('')}</select></label>
    <p>Selecciona las medidas que seguirán a la envergadura. Las demás quedan en manual.</p>
    ${choices.map(([id,label])=>`<label><input type="checkbox" value="${id}" ${(d.assist?.auto?.[id] ?? !['mass','wing'].includes(id))?'checked':''}> ${label}</label>`).join('')}
    <output></output><div><button type="button" class="u-b u-l">Sin más cambios</button><button type="button" class="u-b u-cta primary">Aplicar ajustes</button></div>`;
  document.body.append(dialog);
  const sel=dialog.querySelector('select');
  sel.value=options.find(t=>t.id===d.assist?.type || (!d.assist && d.name?.toLowerCase().includes(t.short.toLowerCase())))?.id || options[0].id;
  let next;
  function recalc(){
    next=structuredClone(d);
    const auto=allAuto(false);
    for(const el of dialog.querySelectorAll('input:checked')) auto[el.value]=true;
    const t=options.find(t=>t.id===sel.value);
    next.assist={...next.assist,type:t.id,span:+d.wing.span,auto,pos:auto.cg?t.pos:posFromZ(d)};
    applyAuto(next,{getAf});
    const fields=fw?[['Cápsula', 'pod','length'],['Deriva','winglets','height']]:
      [['Cuerpo','fuselage','length'],['Cola','htail','span'],['Deriva','vtail','height']];
    fields.push(['Cuerda raíz','wing','root_chord']);
    dialog.querySelector('output').innerHTML=fields.map(([label,key,p])=>`<div>${label} <b>${+d[key][p]} → ${+next[key][p]} mm</b></div>`).join('');
  }
  dialog.onchange=recalc;
  dialog.querySelector('button').onclick=()=>dialog.close();
  dialog.querySelector('.primary').onclick=()=>{dialog.close();accept(next);};
  dialog.onclose=()=>dialog.remove();
  recalc();dialog.showModal();
}
