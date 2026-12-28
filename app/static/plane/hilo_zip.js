// «Para hilo caliente»: el ZIP. Los STL de hilo_geo.js, los contornos en DXF y la guía de una hoja (es / en). Se baja sólo al pedirlo (hilo.js).
import { tramos, stlDe } from './hilo_geo.js?v=1';
import { HOLGURA } from './hilo_huecos.js?v=1';
import { Zip } from './importconvzip.js?v=1';
import { esc, slug } from './ui.js?v=1';
import { createAfStore } from './picker.js?v=2';
import { wingKinds, roleOf, isVTail } from './geom.js?v=3';

const XPS = 0.03, EPS = 0.02;                      // g/cm³
let ES = true; const L = (es, en) => (ES ? es : en);
const n = (v, k = 1) => (Math.abs(v) < 0.5 * 10 ** -k ? 0 : v).toLocaleString(ES ? 'es-ES' : 'en-US', { maximumFractionDigits: k, useGrouping: false });
const cinco = (v) => Math.ceil(v / 5 - 1e-6) * 5;

function nombres(d) {
  const R = wingKinds(d).slice(1).map((k) => roleOf(d, k)), rol = { upper: L('Ala superior', 'Upper wing'), lower: L('Ala inferior', 'Lower wing'), middle: L('Ala media', 'Middle wing'), canard: 'Canard', tandem: L('Ala trasera', 'Rear wing') };
  return { wing: R.includes('upper') ? rol.lower : R.includes('lower') ? rol.upper : R.includes('tandem') ? L('Ala delantera', 'Front wing') : L('Ala', 'Wing'), wing2: rol[roleOf(d, 'wing2')], wing3: rol[roleOf(d, 'wing3')], htail: isVTail(d) ? L('Cola en V', 'V-tail') : L('Estabilizador', 'Stabilizer'), vtail: L('Deriva', 'Fin'), winglet: L('Deriva de punta', 'Tip fin'), fuselage: L('Cuerpo', 'Body'), pod: L('Cápsula', 'Pod'), float: L('Flotador', 'Float') };
}
const LADO = () => ({ R: L('derecha', 'right'), L: L('izquierda', 'left') }), masc = (z) => ES && /^(htail|fuselage|float)$/.test(z), lado = (p) => (p.lado ? (masc(p.zona) ? { R: 'derecho', L: 'izquierdo' } : LADO())[p.lado] : '');

/* contorno en DXF (mm). LWPOLYLINE cerrada, un solo contorno por archivo: es lo que lee Wirepath */
export function dxf(P, capa) {
  const q = P.filter((p, i) => { const a = P[(i + P.length - 1) % P.length]; return Math.hypot(p[0] - a[0], p[1] - a[1]) > 1e-4; });
  return `0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1015\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nLWPOLYLINE\n100\nAcDbEntity\n8\n${capa}\n100\nAcDbPolyline\n90\n${q.length}\n70\n1\n${q.map(([x, y]) => `10\n${x.toFixed(4)}\n20\n${y.toFixed(4)}\n`).join('')}0\nENDSEC\n0\nEOF\n`;
}

/* lo que hay que hacerle a la pieza después del hilo */
function bisel(p, k) {
  const j = p.bis[k]; if (!j) return ''; const cara = k === 'a' ? L('raíz', 'root') : L('punta', 'tip'), alto = (k === 'a') === (j.deg > 0), W = p.zona === 'winglet', donde = W ? alto ? L('por fuera', 'on the outside') : L('por dentro', 'on the inside') : alto ? L('arriba', 'at the top') : L('abajo', 'at the bottom');
  return L(`Lija la ${cara} a ${n(Math.abs(j.deg))}°: ${n(j.hi - j.lo)} mm ${donde}, 0 en el otro borde.`, `Sand the ${cara} to ${n(Math.abs(j.deg))}°: ${n(j.hi - j.lo)} mm ${donde}, 0 at the other edge.`) + (Math.abs(j.sesgo) > 0.3 ? ' ' + L(`Y ${n(Math.abs(j.sesgo))}° de delante a atrás.`, `And ${n(Math.abs(j.sesgo))}° front to back.`) : '');
}
const tareas = (p) => [bisel(p, 'a'), bisel(p, 'b'), p.lija ? L(`Taco más grande que la pieza: redondea ${p.lija === 'a' ? 'el morro' : /fuselage|float|pod/.test(p.zona) ? 'la cola' : 'la punta'} a mano con las plantillas DXF.`, `Oversize block: round the ${p.lija === 'a' ? 'nose' : /fuselage|float|pod/.test(p.zona) ? 'tail' : 'tip'} by hand with the DXF templates.`) : '', p.sobra > 0.2 ? L(`Recorta ${n(p.sobra)} mm de la raíz: queda de ${n(p.L - p.sobra)} mm.`, `Trim ${n(p.sobra)} mm off the root: final height ${n(p.L - p.sobra)} mm.`) : '', p.tabla ? L('Es una tabla: corta el contorno en una plancha.', 'Flat board: cut the outline from a sheet.') : ''].filter(Boolean).join(' ');

/* vista de arriba, con el morro arriba y el número de cada pieza */
function dibujo(R) {
  const G = [], W = (p, x, y, z) => [0, 1].map((k) => p.M[3][k] + x * p.M[0][k] + y * p.M[1][k] + z * p.M[2][k]);
  for (const p of R.piezas) { if (p.zona === 'vtail' && !p.lado) continue; const lim = (P) => { let a = P[0], b = P[0]; for (const q of P) { if (q[0] < a[0]) a = q; if (q[0] > b[0]) b = q; } return [a, b]; }, [a0, a1] = lim(p.A), [b0, b1] = lim(p.B), C = p.tabla ? [W(p, 0, 0, 0), W(p, p.caja[0], 0, 0), W(p, p.caja[0], 0, p.L), W(p, 0, 0, p.L)] : [W(p, ...a0, 0), W(p, ...b0, p.L), W(p, ...b1, p.L), W(p, ...a1, 0)]; G.push([p, C]); }
  const X = G.flatMap(([, C]) => C.map((q) => q[1])), Y = G.flatMap(([, C]) => C.map((q) => q[0])), x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y), f = (x1 - x0) / 46, m = f;
  return `<svg viewBox="${[x0 - m, y0 - m, x1 - x0 + 2 * m, y1 - y0 + 2 * m].map((v) => v.toFixed(1)).join(' ')}" role="img" aria-label="${L('Vista de arriba con los números', 'Top view with part numbers')}">${G.map(([, C]) => `<path d="M${C.map((q) => `${q[1].toFixed(1)} ${q[0].toFixed(1)}`).join('L')}Z"/>`).join('')}${G.map(([p, C]) => { const c = [0, 1].map((k) => C.reduce((s, q) => s + q[k] / 4, 0)); return p.zona === 'winglet' || p.zona === 'vtail' ? '' : `<text x="${c[1].toFixed(1)}" y="${(c[0] + f * 0.35).toFixed(1)}" font-size="${f.toFixed(1)}">${p.num}</text>`; }).join('')}</svg>`;
}

function guia(d, R, N) {
  const filas = [], vistos = new Set();
  for (const p of R.piezas) {
    if (vistos.has(p.id)) continue; const par = p.lado ? R.piezas.find((q) => q.zona === p.zona && q.lado !== p.lado && q.i === p.i) : null; vistos.add(p.id); if (par) vistos.add(par.id);
    const [w, h, l] = p.caja, ancho = (P) => Math.max(...P.map((q) => q[0])) - Math.min(...P.map((q) => q[0]));
    filas.push(`<tr><td>${p.num}${par ? ` · ${par.num}` : ''}</td><td>${esc(N[p.zona])}${p.n > 1 ? ` ${p.i}/${p.n}` : ''}${par ? ` <small>${esc(`${lado(p)} · ${lado(par)}`)}</small>` : ''}</td><td>${p.tabla ? `${n(w, 0)} × ${n(h, 0)} × ${n(l)}` : `${n(l)} × ${cinco(w + 20)} × ${cinco(h + 10)}`}</td><td>${p.tabla ? '—' : `${n(ancho(p.A), 0)} → ${n(ancho(p.B), 0)}`}</td><td>${p.lija ? L('a lija', 'sanded') : n(Math.max(0.1, Math.ceil(p.err * 10 - 1e-6) / 10))}</td><td>${p.tabla ? L('No hace falta', 'Not needed') : p.eje4 ? L('Sí', 'Yes') : L('No: la punta es la raíz encogida', 'No: the tip is a scaled root')}</td><td>${esc(tareas(p))}</td></tr>`);
  }
  const vol = R.piezas.reduce((s, p) => s + p.vol, 0) / 1000, TIPO = { tube: L('tubo', 'tube'), rod: L('varilla', 'rod'), strip: L('pletina', 'strip') }, M = { aileron: L('Alerón', 'Aileron'), flap: 'Flap', flaperon: L('Flaperón', 'Flaperon'), elevon: L('Elevón', 'Elevon'), spoiler: 'Spoiler', elevator: L('Elevador', 'Elevator'), rudder: L('Timón', 'Rudder') };
  const conH = R.piezas.some((p) => p.hoyos.length), hay = (z, dd) => R.huecos.filter((h) => h.zona === z && h.d === dd && !h.union), nota = (z, dd) => { const H = hay(z, dd); if (!H.length || H.some((h) => !h.va)) return ' ' + L('Sin agujero en las piezas: ábrelo a mano.', 'No hole in the parts: cut it by hand.'); if (H.some((h) => h.falta)) return ' ' + L('En parte de las piezas no cabe el agujero: ábrelo a mano.', 'The hole does not fit in some parts: cut it by hand.'); const m = Math.max(...H.map((h) => h.mano)); return m > 4 ? ' ' + L(`Los últimos ${cinco(m)} mm, a mano.`, `Cut the last ${cinco(m)} mm by hand.`) : ''; };
  const extra = [...R.huecos.filter((h) => h.union).map((h) => `<li><b>${L('Unión central', 'Center joiner')}</b>: ${TIPO.tube} Ø${n(h.d)} × ${h.L} mm, ${L('a', '')} ${n(h.x)} mm ${L('del borde de ataque en la raíz.', 'behind the leading edge at the root.')}${h.va && !h.falta ? '' : ' ' + L('Sin agujero en las piezas: ábrelo a mano.', 'No hole in the parts: cut it by hand.')}</li>`), ...R.huecos.filter((h) => h.cola).map((h) => `<li><b>${L('Cola', 'Tail')}</b>: ${TIPO.tube} Ø${n(h.d)}, ${L('entra 52 mm en el cuerpo.', 'goes 52 mm into the body.')}${h.va && !h.falta ? '' : ' ' + L('Sin agujero en las piezas: ábrelo a mano.', 'No hole in the parts: cut it by hand.')}</li>`)];
  const tubos = R.tubos.map((t) => `<li><b>${esc(N[t.zona])}</b>: ${TIPO[t.tipo] || t.tipo} Ø${n(t.d)}, ${L('de', 'from')} ${n(t.y[0], 0)} ${L('a', 'to')} ${n(t.y[1], 0)} mm ${L('de la raíz; a', 'from the root;')} ${n(t.x[0])} mm ${L('del borde de ataque, y', 'behind the leading edge, and')} ${n(t.x[1])} ${L('al final', 'at the end')}.${nota(t.zona, t.d)}</li>`).concat(extra);
  const mandos = R.mandos.map((m) => `<li><b>${esc(M[m.tipo] || m.tipo)}</b> (${esc(N[m.zona].toLowerCase())}): ${L('de', 'from')} ${n(m.y[0], 0)} ${L('a', 'to')} ${n(m.y[1], 0)} mm ${L('de la raíz; bisagra a', 'from the root; hinge')} ${n(m.bf[0]) === n(m.bf[1]) ? n(m.bf[0]) : `${n(m.bf[0])} → ${n(m.bf[1])}`} mm ${L('del borde de fuga', 'from the trailing edge')}.</li>`);
  const sitios = R.sitios.map((s) => `<li><b>${esc(N[s.zona])}</b>: ${L('borde de ataque a', 'leading edge')} ${n(s.x)} mm ${L('del morro y', 'from the nose and')} ${n(s.z)} mm ${L('sobre la panza', 'above the belly')}${s.inc ? `, ${n(s.inc)}°` : ''}.</li>`);
  const F = { boom: (x) => L(`${x.n === 2 ? 'Dos tubos' : 'Tubo'} de cola de carbono Ø${n(x.d)} × ${x.L} mm`, `${x.n === 2 ? 'Two carbon tail tubes' : 'Carbon tail tube'} Ø${n(x.d)} × ${x.L} mm`), canopy: () => L('cabina', 'canopy'), cowl: () => L('carenado del motor', 'cowl'), nacelle: (x) => L(`góndolas de motor (${x.n})`, `engine nacelles (${x.n})`), duct: (x) => L(`conducto de la turbina Ø${n(x.d)} y sus tomas de aire`, `Ø${n(x.d)} fan duct and its air intakes`), sponson: () => L('aletas flotantes', 'sponsons') };
  const cuerpo = R.piezas.some((p) => /fuselage|pod/.test(p.zona) && !p.tabla), otro = [...R.fuera.map((x) => F[x.que](x)), d.type === 'flying_wing' ? L('bancada del motor', 'motor mount') : L('bancada del motor, tren y montantes', 'motor mount, landing gear and struts')].join(', '), corta = R.piezas.some((p) => p.L < 30 && !p.tabla), larga = Math.max(...R.piezas.map((p) => p.caja[0]));
  const par = R.piezas.filter((p) => p.par).map((p) => p.num), dos = R.piezas.filter((p) => p.dosPerfiles).map((p) => p.num);
  const li = (a) => (a.length ? `<ul>${a.join('')}</ul>` : '');
  return `<!doctype html><html lang="${ES ? 'es' : 'en'}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(d.name || 'RC')} · ${L('hilo caliente', 'hot wire')}</title>
<style>@page{size:A4;margin:9mm}body{font:12px/1.4 system-ui,sans-serif;color:#111;background:#fff;max-width:900px;margin:0 auto;padding:12px}h1{font-size:18px;margin:0 0 2px}h2{font-size:13px;margin:10px 0 3px}p{margin:3px 0}ul,ol{margin:2px 0;padding-left:18px}.t{overflow-x:auto}table{border-collapse:collapse;width:100%}td:first-child{white-space:nowrap}td,th{border:1px solid #bbb;padding:2px 5px;text-align:left;vertical-align:top}th{background:#eee}small{color:#555}.d{display:grid;grid-template-columns:1fr 1fr;gap:0 18px}svg{width:100%;max-height:230px}path{fill:#f3f3f3;stroke:#333;vector-effect:non-scaling-stroke}text{text-anchor:middle;font-weight:700}.av{border:1px solid #b60;padding:4px 8px;margin:6px 0}@media(max-width:640px){.d{grid-template-columns:1fr}}@media print{body{padding:0;font-size:9.5px;line-height:1.28}svg{max-height:150px}h2{margin:6px 0 2px}tr,li{break-inside:avoid}${filas.length > 18 ? 'body{font-size:8px;line-height:1.2}svg{max-height:105px}td,th{padding:1px 4px}h1{font-size:14px}h2{font-size:10px;margin:4px 0 1px}ul,ol{margin:1px 0}p{margin:2px 0}' : ''}}</style>
<h1>${esc(d.name || 'RC')} · ${L('corte con hilo caliente', 'hot-wire cutting')}</h1>
<p>${L(`${R.piezas.length} piezas de ${n(+d.wing.span / 10, 0)} cm de envergadura. Espuma: ${n(vol / 1000, 1)} litros, ≈ ${n(vol * XPS, 0)} g en XPS de 30 kg/m³ o ${n(vol * EPS, 0)} g en icopor (EPS) de 20 kg/m³, sin vaciar.`, `${R.piezas.length} parts, ${n(+d.wing.span / 10, 0)} cm wingspan. Foam: ${n(vol / 1000, 1)} liters, ≈ ${n(vol * XPS, 0)} g in 30 kg/m³ XPS or ${n(vol * EPS, 0)} g in 20 kg/m³ EPS, before hollowing.`)}</p>
<div class="av"><b>${conH ? L('Piezas macizas, con los agujeros de los tubos.', 'Solid parts, with the tube holes.') : L('Las piezas son macizas.', 'The parts are solid.')}</b> ${L('No llevan huecos de servo ni mandos recortados: van abajo, con sus medidas.', 'They have no servo pockets or cut-out control surfaces: positions are listed below.')} ${L('Corta con ventilación: el humo es tóxico.', 'Cut with ventilation: the fumes are toxic.')}</div>
<div class="t"><table><thead><tr><th>${L('N.º', 'No.')}</th><th>${L('Pieza', 'Part')}</th><th>${L('Bloque: largo × ancho × alto (mm)', 'Block: length × width × height (mm)')}</th><th>${L('Ancho raíz → punta', 'Width root → tip')}</th><th>${L('Error máx. (mm)', 'Max error (mm)')}</th><th>${L('¿4 ejes?', '4 axes?')}</th><th>${L('Después de cortar', 'After cutting')}</th></tr></thead><tbody>${filas.join('')}</tbody></table></div>
<div class="d"><div><h2>${L('Cortar', 'Cutting')}</h2><ol>
<li>${L('<b>avion_completo.stl</b> y la carpeta «partes» son para ver el avión o usar otro programa. Para cortar con Wirepath, usa la carpeta «wirepath»: cada tramo va suelto y de pie, como lo pide esa página.', '<b>full_airplane.stl</b> and the “parts” folder are for viewing or for other software. To cut with Wirepath, use the “wirepath” folder: each segment is separate and upright, as that app needs.')}</li>
<li>${L('Corta el bloque al largo exacto. El ancho y el alto ya llevan margen.', 'Cut the block to the exact length. Width and height already include a margin.')}</li>
<li>${L('Abre los STL de «wirepath» en Wirepath, en mm. La raíz es la cara Z = 0; en los cuerpos, la que mira al morro.', 'Open the “wirepath” STLs in Wirepath, in mm. The root is the Z = 0 face; on bodies, the one facing the nose.')}</li>
${conH ? `<li>${L(`Cada agujero mide ${n(HOLGURA)} mm más que su tubo y lleva una ranura de hasta 2 mm: por ahí entra y sale el hilo. No la borres. «avion_completo» y «partes» llevan el agujero cerrado.`, `Each hole is ${n(HOLGURA)} mm larger than its tube and has a slot up to 2 mm wide: the wire enters and leaves through it. Keep it. “full_airplane” and “parts” have plain round holes.`)}</li>` : ''}
<li>${L('Una pieza por trabajo; con varias, pulsa «Nest».', 'One part per job; with several, click “Nest”.')}</li>
${par.length ? `<li>${L(`Wirepath lee de lado ${par.length === 1 ? 'la pieza' : 'las piezas'} ${par.join(', ')}: en «Advanced 3D import settings», elige el par (Pair) que mide el largo de la pieza.`, `Wirepath reads ${par.length === 1 ? 'part' : 'parts'} ${par.join(', ')} sideways: in “Advanced 3D import settings”, pick the pair that matches the part length.`)}</li>` : ''}${dos.length ? `<li>${L(`El perfil cambia de la raíz a la punta en ${dos.length === 1 ? 'la pieza' : 'las piezas'} ${dos.join(', ')}: ahí elige «Airfoil LE/TE».`, `The airfoil changes from root to tip on parts ${dos.join(', ')}: choose “Airfoil LE/TE” there.`)}</li>` : ''}
<li>${L('Si pide «Allow approximate cut», acéptalo sólo con 1 mm de desviación o menos.', 'If it asks for “Allow approximate cut”, accept it only at 1 mm deviation or less.')}</li>
<li>${L('Wirepath corta modelos 3D sólo con 4 ejes. Con pivote fijo, donde dice «No», usa el DXF de la raíz y la relación raíz → punta.', 'Wirepath cuts 3D models on 4 axes only. With a fixed pivot, where it says “No”, use the root DXF and the root → tip ratio.')}</li>
<li>${L('No está compensado el ancho del corte (kerf): ponlo en Wirepath.', 'Kerf is not compensated: set it in Wirepath.')}</li>
${larga > 225 ? `<li>${L(`La pieza más ancha mide ${n(larga, 0)} mm: comprueba el recorrido de tu máquina.`, `The widest part is ${n(larga, 0)} mm: check your machine's travel.`)}</li>` : ''}${corta ? `<li>${L('Las piezas de menos de 30 mm son delicadas: baja la velocidad.', 'Parts under 30 mm are delicate: cut slower.')}</li>` : ''}</ol>
<h2>${L('Pegar', 'Gluing')}</h2><p>${L('En el orden de los números, la raíz de cada pieza con la punta de la anterior. El diedro lo dan las caras lijadas. Une las mitades en la raíz con el larguero puesto. Pega el tubo dentro y cierra la ranura con cinta.', 'In number order, the root of each part to the tip of the previous one. The sanded faces set the dihedral. Join the halves at the root with the spar in place. Glue the tube in and tape over the slot.')}</p>
<h2>${L('A mano o de otra forma', 'By hand or another way')}</h2><ul>${cuerpo ? `<li>${d.type === 'flying_wing' ? L('Vacía la cápsula para la batería y recorta lo que se mete en el ala.', 'Hollow the pod for the battery and cut away what goes inside the wing.') : L('Vacía el cuerpo para la batería y la electrónica, y recorta el asiento del ala y la cola con los DXF de sus raíces.', 'Hollow the body for the battery and electronics, and cut the wing and tail seats using their root DXFs.')}</li>` : ''}<li>${L('El borde de fuga sale en filo: refuérzalo con cinta.', 'The trailing edge comes to a point: reinforce it with tape.')}</li><li>${L('No van en este ZIP', 'Not in this ZIP')}: ${esc(otro)}.</li></ul></div>
<div>${dibujo(R)}${tubos.length ? `<h2>${L('Largueros', 'Spars')}</h2>${li(tubos)}` : ''}${mandos.length ? `<h2>${L('Mandos', 'Control surfaces')}</h2>${li(mandos)}` : ''}${sitios.length ? `<h2>${L('Sitio en el cuerpo', 'Position on the body')}</h2>${li(sitios)}` : ''}
${Number.isFinite(R.cg.le) ? `<p><b>CG</b>: ${n(Math.abs(R.cg.le), 0)} mm ${R.cg.le < 0 ? L('por delante', 'ahead') : L('por detrás', 'behind')} ${L('del borde de ataque, en la raíz. El peso de la página es el del material elegido allí: pesa y equilibra el avión terminado.', 'of the leading edge, at the root. The weight on the page is for the material chosen there: weigh and balance the finished airplane.')}</p>` : ''}</div></div>
<p><small>${L('Beta. Geometría comprobada por cálculo; sin prueba de corte. STL y DXF en mm.', 'Beta. Geometry checked by calculation; not test-cut. STL and DXF in mm.')} rcplaneworkshop.com</small></p></html>`;
}

/* los perfiles de verdad: con uno aproximado (sin red) no se hace nada */
export async function perfiles(d) {
  const S = createAfStore(), ids = [...new Set(['wing', 'wing2', 'wing3', 'htail', 'vtail', 'winglets'].flatMap((k) => (d[k] ? [d[k].airfoil, d[k].tip_airfoil] : [])).filter(Boolean))];
  for (const id of ids) S.get(id); for (let k = 0; k < 200 && ids.some((id) => S.get(id).status === 'loading'); k++) await new Promise((r) => setTimeout(r, 100));
  const mal = ids.filter((id) => S.get(id).status !== 'ok'); if (mal.length) throw new Error(`perfil sin cargar: ${mal.join(', ')}`); return S.res;
}
/* → {blob, nombre, piezas} o un error (nunca un ZIP a medias) */
export async function haz(d, es, nap, getAf = null) {
  getAf = getAf || await perfiles(d); ES = es; const R = await tramos(d, getAf, { nap }), N = nombres(d), z = new Zip(), limpio = (t) => slug(t).toLowerCase(), base = (p, con) => [N[p.zona], con ? lado(p) : '', p.n > 1 ? p.i : ''].filter((x) => x !== '').map(limpio).join('_');
  ES = es; const html = guia(d, R, N); await z.add(L('GUIA.html', 'GUIDE.html'), html);
  // primero, el avión entero y sus partes, en su sitio; los tramos para la máquina, en su carpeta
  await z.add(`${L('avion_completo', 'full_airplane')}.stl`, stlDe(R.enteras)); for (const q of R.enteras) await z.add(`${L('partes', 'parts')}/${base({ ...q, n: 1 }, true)}.stl`, stlDe([q]));
  for (const p of R.piezas) { await z.add(`wirepath/${String(p.num).padStart(2, '0')}_${base(p, true)}${p.lija ? L('_lijar', '_sand') : ''}.stl`, p.stl()); }
  const hechos = new Set(), D = (p, cara, P) => z.add(`dxf/${base(p, false)}_${cara}.dxf`, dxf(P, cara));
  for (const p of R.piezas) {                      // uno por pareja: el otro lado es su espejo
    const k = `${p.zona}${p.i}`; if (hechos.has(k) || p.inv && R.piezas.some((q) => q !== p && q.zona === p.zona && q.i === p.i && !q.inv)) continue; hechos.add(k);
    if (p.tabla) await D(p, L('contorno', 'outline'), p.A); else if (p.dxf) { await D(p, L('raiz', 'root'), p.A); if (!p.lija) await D(p, L('punta', 'tip'), p.B); }
    if (p.planta) { await D(p, L('plantilla_planta', 'template_top'), p.planta); await D(p, L('plantilla_lado', 'template_side'), p.perfil); }
  }
  return { blob: z.done(), nombre: `${slug(d.name)}_${L('hilo_caliente', 'hot_wire')}.zip`, piezas: R.piezas.length };
}
