// «Laminador» y «Ajustes»: lo elige la persona una vez y se recuerda. Lo usan simple.js y plane.js; el archivo lo hace print3mf.js,
// que sólo se baja al pulsar «Descargar piezas». Los textos van en español; el inglés sale de data/i18n/en.json.
import { ic } from './icons.js?v=1';

const KEY = 'mech3d.plane.print';
export const PROGS = [['orca', 'Orca o Bambu', 'con ajustes', 'OrcaSlicer o Bambu Studio. Cada pieza lleva sus ajustes y su sitio en la cama.'],
  ['prusa', 'PrusaSlicer', 'con ajustes', 'Cada pieza lleva sus ajustes y su sitio en la cama.'],
  ['otro', 'Cura u otro', 'sin ajustes', 'Un archivo por pieza y una hoja con los ajustes para ponerlos a mano.']];
const LAYER = [[0.16, 'Fina', 'Mejor acabado. Tarda más.'], [0.2, 'Normal', 'La más usada.'], [0.24, 'Gruesa', 'Termina antes. Se notan más las capas.']];
export function prefs() {
  let v = null; try { v = JSON.parse(localStorage.getItem(KEY)); } catch { /* sin permiso o roto */ }
  v = v && typeof v === 'object' ? v : {};
  return { prog: PROGS.some((p) => p[0] === v.prog) ? v.prog : 'orca', layer: LAYER.some((l) => l[0] === v.layer) ? v.layer : 0.2, brim: v.brim !== false };
}
export function setPref(k, v) {
  const p = prefs(); p[k] = k === 'layer' ? +v : k === 'brim' ? v === true || v === '1' : v;
  try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* sin permiso: vale para esta vez */ } return p;
}
export const loose = () => prefs().prog === 'otro';
/* lo plegado: altura de capa y borde. attr: el nombre del atributo con el que esa pantalla atiende sus botones */
let open = false;
document.addEventListener('toggle', (e) => { if (e.target.classList && e.target.classList.contains('pr-mas')) open = e.target.open; }, true);
export function tune(attr, tip = () => '') {
  const p = prefs(), B = (k, v, t, on, h = '') => `<button type="button" ${attr}="${k}" data-v="${v}" aria-pressed="${on}"${h ? tip(h) : ''}>${t}</button>`;
  return `<details class="pr-mas" ${open ? 'open' : ''}><summary><span>Ajustes</span>${ic('abajo', 's')}</summary>
    <h4>Altura de capa</h4><div class="u-seg s-seg" role="group" aria-label="Altura de capa">${LAYER.map(([v, t, h]) => B('pr-layer', v, `<span>${t}</span> <small>${v} mm</small>`, p.layer === v, h)).join('')}</div>
    <h4>Borde en piezas altas</h4><div class="u-seg s-seg" role="group" aria-label="Borde en piezas altas">${B('pr-brim', 1, 'Con borde', p.brim, 'Un reborde fino que las sujeta a la cama. Se quita con la mano.')}${B('pr-brim', 0, 'Sin borde', !p.brim, 'Sólo si a tu impresora se le pega todo muy bien.')}</div></details>`;
}
/* el ZIP del servidor (STL y su plan) → el que se lleva la persona. Si algo falla, el de siempre: las piezas están todas */
export async function finish(blob, lang) {
  try {
    const { project } = await import('./print3mf.js?v=1'), r = await project(blob, { ...prefs(), lang });
    return r ? { blob: r.blob, ready: r.files.length > 0 } : { blob, ready: false };
  } catch (e) { console.warn('3MF', e); return { blob, ready: false }; }
}
