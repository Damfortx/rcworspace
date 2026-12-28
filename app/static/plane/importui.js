// Taller de aviones RC — abrir un modelo 3D propio (STL, OBJ, 3MF, GLB, ZIP): la ventana, la guía transparente sobre el avión y «Hacer uno parecido».
// La carga importstart.js (menú, galería, soltar un archivo) la primera vez que se usa, o al entrar si había una guía guardada. A su vez pide:
//   importmesh.js (lee el archivo en un Worker sin red) · importfit.js (de la medida a un avión del taller) · import.css
// El archivo no sale del navegador, y la guía NO es parte del diseño: nunca va en compartir, .json ni Comunidad. Tampoco el nombre del archivo.
// Textos en los dos idiomas aquí mismo. Pruebas: window.planeImport.
const V = { mesh: './importmesh.js?v=1', fit: './importfit.js?v=1', css: './import.css?v=1', view: './view3d.js?v=6', geom: './geom.js?v=3', picker: './picker.js?v=2', sizing: './sizing.js?v=3' };   // (los del taller, con el mismo ?v= que plane.js: ganchos.py lo comprueba)
const MEASURE = './importmeasure.js?v=1', CONVERT = './importconvui.js?v=1'; let Cv = null;
import { ic as icono } from './icons.js?v=1';
const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)], P = () => window.plane;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), nap = (ms = 0) => new Promise((r) => setTimeout(r, ms)), painted = () => new Promise((r) => { const t = setTimeout(r, 120); requestAnimationFrame(() => setTimeout(() => { clearTimeout(t); r(); }, 0)); });
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const lang = () => ((window.i18n && window.i18n.lang ? window.i18n.lang() : document.documentElement.lang) === 'es' ? 'es' : 'en'), full = () => !document.documentElement.classList.contains('simple');
const SMIN = 400, SMAX = 2500, OP = 0.25, PINK = 0xff4fa3, LINE = 0xff8cc6;

const T = {
  es: {
    title: 'Tu modelo 3D', close: 'Cerrar', pick: 'Elegir archivo', kinds: 'STL, OBJ, 3MF, GLB o ZIP', own: 'Usa modelos tuyos o con permiso.', stay: 'Tu archivo no sale de este navegador.', drop: 'Suelta aquí tu modelo', dropPc: 'También puedes soltarlo en la ventana.',
    use2: ['Usar de guía', 'Hacer uno parecido', 'Convertir en piezas'], use2p: ['Se ve transparente encima de tu avión', 'Un avión nuevo que puedes cambiar', 'Listas para tu impresora'], multi: 'Se admiten varios archivos', guideP: 'Se ve encima de tu avión', likeP: 'Lo cambias y lo fabricas', read: 'Abriendo tu modelo…', join: 'Juntando los archivos…', measure: 'Midiendo tu modelo…', thin: 'Preparando la vista…', cancel: 'Cancelar', again: 'Elegir otro archivo',
    a: 'Colocación', aP: 'Morro hacia la flecha amarilla.', nose: 'Morro', turn: 'Girar 90°', flip: 'Morro al otro lado', up: 'Darle la vuelta', tip: 'Levantar 90°', span: 'Envergadura', sure: 'Comprueba el tamaño', sureP: 'El archivo no siempre lo dice', guide: 'Usar de guía', like: 'Hacer uno parecido', tilt: 'Inclinar', tiltX: 'De lado', tiltY: 'Morro', tiltZ: 'Rumbo',
    b: 'Comparación', both: 'Los dos', model: 'Modelo', plane: 'Avión', top: 'Arriba', side: 'Lado', front: 'Frente', simT: 'Parecido desde cada lado. Toca uno para verlo.', sim: 'Parecido: arriba {a} %, lado {b} %, frente {c} %', not: 'Beta: parecido, no idéntico. Revísalo antes de volar.', notP: 'El perfil del ala, el peso y el motor los pone el taller', ok: 'Medido', chk: 'Por comprobar', table: 'Medidas',
    motor: 'Motor', gear: 'Tren', tail: 'Cola', wings: 'Alas', seen: 'visto en tu modelo', guess: 'no se ve claro', legs: 'el tuyo parece llevar algo debajo', use: 'Usar este avión', back: 'Atrás', calc: 'Haciendo tu avión…', bad: 'No salió bien. Úsalo de guía y copia la forma a mano.', noplane: 'No veo un avión entero. Añade las piezas que falten o úsalo de guía.', loose: 'Las piezas están sueltas, como para imprimir. Abre el archivo del avión ya armado.', half: 'No veo un avión entero. Puedes usarlo de guía.', add: 'Añadir piezas', other: 'Otro archivo', fail: 'No pude hacer el avión. Puedes usarlo de guía.', used: 'Avión creado. Para comparar, toca «Tu modelo».',
    E: { nose: 'Delante', pusher: 'Detrás', pylon: 'Encima', twin: 'Dos', quad: 'Cuatro', edf: 'Turbina', edf_pods: 'Dos turbinas', none: 'Sin motor' }, G: { none: 'Sin ruedas', tricycle: 'Una delante', taildragger: 'Una detrás', skid: 'Patín', floats: 'Flotadores' }, C: { conventional: 'Normal', t: 'En T', cruciform: 'En cruz', v: 'En V', inv_v: 'V al revés', twin: 'Doble', h: 'En H', none: 'Sin cola' },
    L: { conventional: 'Un ala', biplane: 'Dos alas', triplane: 'Tres alas', canard: 'Ala pequeña delante', tandem: 'Dos alas, una detrás de otra', tailless: 'Sin cola' }, W: { 1: 'Una', 2: 'Dos', 3: 'Tres' }, m: { span: 'Envergadura', len: 'Largo', chord: 'Ancho del ala', body: 'Cuerpo', tail: 'Cola', layout: 'Alas' },
    t: { main: 'Ala', upper: 'Ala de arriba', lower: 'Ala de abajo', canard: 'Ala delantera', tandem: 'Segunda ala', htail: 'Cola', fin: 'Deriva', span: 'Envergadura', cr: 'Cuerda en el centro', ct: 'Cuerda en la punta', sw: 'Flecha', dih: 'Diedro', x: 'Desde el morro', h: 'Alto' },
    N: { sym: 'Los dos lados no son iguales: tomé el promedio.', nose: 'No estoy seguro de dónde está el morro.', up: 'No estoy seguro de qué lado va arriba.', parts: 'Hay partes que no se tocan. Si tu avión es así, sigue.', engine_no: 'Ese motor no va con esta forma: puse otro.', tail_changed: 'La cola es distinta a la de tu modelo.', tail_no: 'Esa cola no va con estas alas.', wings_added: 'El ala añadida la calculó el taller.', fin: 'No vi la deriva: la puso el taller.', htail: 'No vi la cola: la puso el taller.', thin: 'Las alas son una lámina: el grosor lo pone el taller.', body: 'No pude medir bien el cuerpo.', wing_moved: 'El ala estaba en el aire: la acerqué al cuerpo.', scoops: 'Vi bultos a los lados del cuerpo, como tomas de aire: no los copié.', size_max: 'Alguna parte pasaba del tamaño máximo y la recorté.', cut: 'El archivo llegó cortado: falta una parte.', bad: 'Había trozos rotos: los quité.' },
    err: { type: 'Aquí se abren archivos STL, OBJ, 3MF, GLB y ZIP.', zip: 'Ese ZIP no trae ningún modelo 3D dentro (STL, OBJ, 3MF o GLB).', packed: 'Ese GLB viene comprimido. Ábrelo en Blender y expórtalo como STL.', bin: 'Falta su archivo .bin. Elige los dos juntos.', old1: 'Es un GLB de una versión antigua. Expórtalo otra vez como STL.', step: 'Los STEP no se abren aquí. En tu programa, elige Exportar → STL.', big: 'Es demasiado grande. Exporta el STL con menos detalle.', many: 'Es demasiado grande. Exporta el STL con menos detalle.', files: 'Son demasiados archivos. Abre hasta 100 a la vez.', memory: 'No hay memoria para abrirlo. Exporta el STL con menos detalle.', time: 'Tarda demasiado. Exporta el STL con menos detalle.', nothing: 'Ese archivo no tiene ninguna forma dentro.', old: 'Este navegador es antiguo para abrirlo. Prueba con Chrome, Edge, Firefox o Safari al día.', broken: 'No pude leer ese archivo. Prueba a exportarlo otra vez como STL.', gl: 'Este navegador no puede mostrarlo en 3D.' },
    chip: 'Tu modelo', wait: 'Elige el avión más parecido: tu modelo saldrá encima', show: 'Ver mi modelo encima', hide: 'Ocultar mi modelo', op: 'Transparencia de la guía', more: 'Opciones de la guía', less: 'Cerrar opciones', fit: 'Igualar a mi avión', fitH: 'Pone la guía de la misma envergadura que tu avión y morro con morro', move: 'Mover la guía', mv: ['Hacia delante', 'Hacia atrás', 'Subir', 'Bajar'], place: 'Girar o cambiar tamaño', remove: 'Quitar la guía', saved: 'Guardada sólo en este navegador', lost: 'Se perderá al recargar', off: 'Oculta: cambiaste de avión. Toca el ojo para verla aquí.', apart: 'Se esconde en esta vista', scene: 'Vista 3D de tu modelo. Flechas: girar. Más y menos: acercar.', added: 'Tu modelo quedó de guía sobre el avión.',
  },
  en: {
    title: 'Your 3D model', close: 'Close', pick: 'Choose a file', kinds: 'STL, OBJ, 3MF, GLB or ZIP', own: 'Use models that are yours or that you have permission to use.', stay: 'Your file never leaves this browser.', drop: 'Drop your model here', dropPc: 'You can also drop it on the window.',
    use2: ['Use as a guide', 'Make a similar one', 'Turn into parts'], use2p: ['See-through, over your plane', 'A new plane you can change', 'Ready for your printer'], multi: 'Several files allowed', guideP: 'See it over your plane', likeP: 'Change it and build it', read: 'Opening your model…', join: 'Putting the files together…', measure: 'Measuring your model…', thin: 'Getting the view ready…', cancel: 'Cancel', again: 'Choose another file',
    a: 'Placement', aP: 'Nose toward the yellow arrow.', nose: 'Nose', turn: 'Turn 90°', flip: 'Swap nose and tail', up: 'Turn upside down', tip: 'Tip up 90°', span: 'Wingspan', sure: 'Check the size', sureP: "The file doesn't always say", guide: 'Use as a guide', like: 'Make a similar one', tilt: 'Tilt', tiltX: 'Sideways', tiltY: 'Nose', tiltZ: 'Heading',
    b: 'Comparison', both: 'Both', model: 'Model', plane: 'Plane', top: 'Top', side: 'Side', front: 'Front', simT: 'Match from each side. Tap one to see it.', sim: 'Match: top {a}%, side {b}%, front {c}%', not: 'Beta: similar, not identical. Check it before flying.', notP: 'The workshop picks the airfoil, weight and motor', ok: 'Measured', chk: 'To check', table: 'Measurements',
    motor: 'Motor', gear: 'Landing gear', tail: 'Tail', wings: 'Wings', seen: 'seen in your model', guess: 'hard to tell', legs: 'yours seems to have something underneath', use: 'Use this plane', back: 'Back', calc: 'Making your plane…', bad: "That didn't come out well. Use it as a guide and copy the shape by hand.", noplane: "I can't see a whole airplane. Add the missing pieces or use it as a guide.", loose: 'The pieces are loose, laid out for printing. Open the file with the airplane assembled.', half: "I can't see a whole airplane. You can still use it as a guide.", add: 'Add pieces', other: 'Another file', fail: "I couldn't make the plane. You can still use it as a guide.", used: 'Plane created. To compare, tap “Your model”.',
    E: { nose: 'Front', pusher: 'Back', pylon: 'On top', twin: 'Two', quad: 'Four', edf: 'Ducted fan', edf_pods: 'Two fans', none: 'No motor' }, G: { none: 'No wheels', tricycle: 'Nose wheel', taildragger: 'Tail wheel', skid: 'Skid', floats: 'Floats' }, C: { conventional: 'Standard', t: 'T-tail', cruciform: 'Cross', v: 'V-tail', inv_v: 'Inverted V', twin: 'Twin fin', h: 'H-tail', none: 'No tail' },
    L: { conventional: 'One wing', biplane: 'Two wings', triplane: 'Three wings', canard: 'Small wing in front', tandem: 'Two wings, one behind the other', tailless: 'No tail' }, W: { 1: 'One', 2: 'Two', 3: 'Three' }, m: { span: 'Wingspan', len: 'Length', chord: 'Wing width', body: 'Body', tail: 'Tail', layout: 'Wings' },
    t: { main: 'Wing', upper: 'Upper wing', lower: 'Lower wing', canard: 'Front wing', tandem: 'Second wing', htail: 'Tail', fin: 'Fin', span: 'Span', cr: 'Root chord', ct: 'Tip chord', sw: 'Sweep', dih: 'Dihedral', x: 'From the nose', h: 'Height' },
    N: { sym: "The two sides don't match: I used the average.", nose: "I'm not sure which end is the nose.", up: "I'm not sure which side is up.", parts: "Some parts don't touch. If your plane is like that, carry on.", engine_no: "That motor doesn't work with this shape, so I used another one.", tail_changed: "The tail is different from your model's.", tail_no: "That tail doesn't work with these wings.", wings_added: 'The workshop worked out the added wing.', fin: "I couldn't see a fin, so the workshop added one.", htail: "I couldn't see a tail, so the workshop added one.", thin: 'The wings are a flat sheet, so the workshop picks the thickness.', body: "I couldn't measure the body well.", wing_moved: 'The wing was floating, so I moved it onto the body.', scoops: "I saw bulges on the sides of the body, like air intakes. I didn't copy them.", size_max: 'A part was over the maximum size, so I trimmed it.', cut: 'The file was cut short: part of it is missing.', bad: 'Some pieces were broken, so I left them out.' },
    err: { type: 'You can open STL, OBJ, 3MF, GLB and ZIP files here.', zip: 'That ZIP has no 3D model inside (STL, OBJ, 3MF or GLB).', packed: 'That GLB is compressed. Open it in Blender and export it as STL.', bin: 'Its .bin file is missing. Choose both together.', old1: 'That GLB is an old version. Export it again as STL.', step: "STEP files don't open here. In your CAD app, choose Export → STL.", big: "It's too big. Export the STL with less detail.", many: "It's too big. Export the STL with less detail.", files: 'Too many files. Open up to 100 at a time.', memory: "There isn't enough memory to open it. Export the STL with less detail.", time: "It's taking too long. Export the STL with less detail.", nothing: 'That file has no shape in it.', old: 'This browser is too old to open it. Try an up-to-date Chrome, Edge, Firefox or Safari.', broken: "I couldn't read that file. Try exporting it again as STL.", gl: "This browser can't show it in 3D." },
    chip: 'Your model', wait: 'Pick the closest plane: your model will show over it', show: 'See my model on top', hide: 'Hide my model', op: 'How see-through the guide is', more: 'Guide options', less: 'Close options', fit: 'Match my plane', fitH: 'Makes the guide the same wingspan as your plane, nose to nose', move: 'Move the guide', mv: ['Forward', 'Back', 'Up', 'Down'], place: 'Turn or resize', remove: 'Remove the guide', saved: 'Saved only in this browser', lost: 'It will be lost when you reload', off: 'Hidden: you changed planes. Tap the eye to see it here.', apart: 'Hidden in this view', scene: '3D view of your model. Arrow keys: turn. Plus and minus: zoom.', added: 'Your model is now a guide over the plane.',
  },
};
const t = (k, v) => { let s = T[lang()][k]; if (v) for (const q of Object.keys(v)) s = s.replace(`{${q}}`, v[q]); return s; };
const mm = (v) => `${Math.round(v)} mm${lang() === 'en' ? ` (${(v / 25.4).toFixed(v < 254 ? 1 : 0)} in)` : ''}`;

// ------------------------------------------------------------------ dibujos propios (sin emojis)
const svg = (d, box = 24, cls = '') => `<svg viewBox="0 0 ${box} ${box}" class="ii ${cls}" aria-hidden="true" focusable="false">${d}</svg>`;
const TOP = '<path d="M12 4.5v15M4 10.5h16M9 19h6"/>';                   // un avión visto desde arriba
const I = {
  more2: svg('<path d="M12 5v14M5 12h14"/>'), cube: svg('<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9"/>'), x: svg('<path d="M6 6l12 12M18 6L6 18"/>'), eye: svg('<path d="M2.5 12S6 5.5 12 5.5 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="3"/>'),
  noeye: svg('<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12zM4 4l16 16"/>'), more: svg('<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="17" r="2"/>'), bin: svg('<path d="M4.500 6.500h15M9 6V4h6v2M6.500 6.500l1 13.500h9l1-13.500M10 10v6.500M14 10v6.500"/>'),
  turn: svg('<path d="M12 8v9M7.500 11.500h9M10 16.500h4"/><path d="M20 12a8.500 8.500 0 1 1-3-6.200M17.500 2v4h-4"/>'), flip: svg('<path d="M6 4v16M3 7l3-3 3 3M18 20V4M15 17l3 3 3-3"/>'), up: svg('<path d="M3 12h18M8 9.500c0-2 1.800-3.500 4-3.500s4 1.500 4 3.500"/><path d="M8 14.500c0 2 1.800 3.500 4 3.500s4-1.500 4-3.500" stroke-dasharray="2 2"/><path d="M20.500 7.500v-4M18.700 5.300l1.800-1.800 1.800 1.800"/>'), tip: svg('<path d="M4 20h16M4 20V6M2 8.500L4 6l2 2.500"/><path d="M17 17a11 11 0 0 0-8-9" stroke-dasharray="2.500 2"/>'),
  fit: svg('<path d="M3 12h18M6 9l-3 3 3 3M18 9l3 3-3 3M12 6v12"/>'), like: svg('<path d="M12 4v12M4 9.500h16M9 16h6"/><path d="M18 15v6M15 18h6"/>'), arrow: svg('<path d="M12 19V5M6 11l6-6 6 6"/>'), check: svg('<path d="M5 12.500l4.500 4.500L19 7.500"/>'), warn: svg('<path d="M12 4l9 16H3zM12 10v4.500M12 17v.5"/>'), file: svg('<path d="M12 16V5M7.500 9.500L12 5l4.500 4.500M4.500 15v4.500h15V15"/>'),
};
/* las dos opciones, dibujadas: el modelo (rosa) encima del avión (blanco), y del modelo sale un avión */
const JET = 'M32 2c2 0 3 3 3 8l24 3v6l-24 2-1 10 9 2v4H21v-4l9-2-1-10-24-2v-6l24-3c0-5 1-8 3-8z', pic = (d, w) => `<svg viewBox="0 0 ${w} 40" class="pic" style="aspect-ratio:${w}/40" aria-hidden="true" focusable="false">${d}</svg>`;
const PIC = { guide: pic(`<path class="w" d="${JET}"/><path class="p g" transform="translate(5 -5.500) scale(1.060)" d="${JET}"/>`, 74), like: pic(`<path class="p" transform="translate(0 8) scale(.6)" d="${JET}"/><path class="a" d="M43 20h9M48.500 15.500L53 20l-4.500 4.500"/><path class="w" transform="translate(57 8) scale(.6)" d="${JET}"/>`, 96) };
const prop = (x, y) => `<path class="hot" d="M${x - 2.7} ${y}h5.4"/>`, fan = (x, y) => `<circle class="hot" cx="${x}" cy="${y}" r="1.9"/>`;
const EI = { nose: prop(12, 3), pusher: prop(12, 21.5), pylon: prop(12, 13.6), twin: prop(7.500, 8) + prop(16.500, 8), quad: prop(5.500, 8) + prop(9.200, 8) + prop(14.800, 8) + prop(18.500, 8), edf: fan(12, 16), edf_pods: fan(7.500, 12.500) + fan(16.500, 12.500), none: '' };
const wheel = (x, y, r = 1.900) => `<circle class="hot" cx="${x}" cy="${y}" r="${r}"/>`, SIDE = '<path d="M2.500 11.500C5 8 9 8 13 8.500l7.500 1V5l-3 4M20.500 9.500l-9 3.500c-4 1-8 .5-9-1.500z"/>', CI = { conventional: 'M12 17V6M5 17h14', t: 'M12 18V7M5 7h14', cruciform: 'M12 19V5M5 12h14', v: 'M12 17L5 7M12 17l7-10', inv_v: 'M12 7L5 17M12 7l7 10', twin: 'M8 16V7M16 16V7M4 16h16', h: 'M5 7v10M19 7v10M5 12h14', none: 'M7 12h10' };
const GI = { none: '', tricycle: '<path d="M6.500 10.500V16M14 10v6"/>' + wheel(6.500, 17.500) + wheel(14, 17.500), taildragger: '<path d="M8.500 10v6M20 10.500V15"/>' + wheel(8.500, 17.500, 2.300) + wheel(20, 16, 1.200), skid: '<path class="hot" d="M6 16.500h11M9 10.500v6M14 10v6.500"/>', floats: '<path d="M8 10v6M14 10v6"/><path class="hot" d="M4 17h15c0 2-1.500 3-3 3H6c-1.500 0-2-1.500-2-3z"/>' };
const wingsIcon = (n) => svg([12, 7.500, 16.500].slice(0, n).map((y) => `<path d="M3 ${n === 2 && y === 12 ? 16.500 : y}h18"/>`).join('') + '<circle cx="12" cy="12" r="2.500" class="body"/>');
const OPT = { engine: { q: 'motor', L: 'E', ico: (v) => svg(TOP + EI[v]), all: ['nose', 'pusher', 'pylon', 'twin', 'quad', 'edf', 'edf_pods', 'none'] }, gear: { q: 'gear', L: 'G', ico: (v) => svg(SIDE + GI[v]), all: ['none', 'tricycle', 'taildragger', 'skid', 'floats'] }, tail: { q: 'tail', L: 'C', ico: (v) => svg(`<path d="${CI[v]}"/>`), all: ['conventional', 't', 'cruciform', 'v', 'inv_v', 'twin', 'h'] }, wings: { q: 'wings', L: 'W', ico: (v) => wingsIcon(+v), all: [1, 2, 3] } };

// ------------------------------------------------------------------ la malla: triángulos en enteros de 16 bits alrededor de su centro (la mitad de memoria, y así se guarda)
function pack(pos) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < pos.length; i++) { const j = i % 3, v = pos[i]; if (v < lo[j]) lo[j] = v; if (v > hi[j]) hi[j] = v; }
  const c0 = lo.map((v, j) => (v + hi[j]) / 2), s = Math.max(...hi.map((v, j) => v - lo[j])) / 2 / 32700 || 1, q = new Int16Array(pos.length);
  for (let i = 0; i < pos.length; i++) q[i] = Math.round((pos[i] - c0[i % 3]) / s);
  return { q, s, c0 };
}
function unpack(g) { const P = new Float32Array(g.q.length); for (let i = 0; i < P.length; i++) P[i] = g.q[i] * g.s + g.c0[i % 3]; return P; }
const mul = (A, B) => A.map((r) => [0, 1, 2].map((j) => r[0] * B[0][j] + r[1] * B[1][j] + r[2] * B[2][j])), app = (R, v) => R.map((r) => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]);
const EYE = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], rot = (ax, a) => { const c = Math.round(Math.cos(a) * 1e12) / 1e12, s = Math.round(Math.sin(a) * 1e12) / 1e12; return ax === 'x' ? [[1, 0, 0], [0, c, -s], [0, s, c]] : ax === 'y' ? [[c, 0, s], [0, 1, 0], [-s, 0, c]] : [[c, -s, 0], [s, c, 0], [0, 0, 1]]; };
/* lo que ocupa la malla ya girada, en unidades del archivo alrededor de su centro */
function extent(g, R) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity], q = g.q, n = q.length;
  for (let j = 0; j < 3; j++) { const [a, b, c] = R[j]; let l = Infinity, h = -Infinity; for (let i = 0; i < n; i += 3) { const v = a * q[i] + b * q[i + 1] + c * q[i + 2]; if (v < l) l = v; if (v > h) h = v; } lo[j] = l * g.s; hi[j] = h * g.s; }
  return { lo, hi };
}
/* postura: punto del avión en milésimas de la envergadura = R·(p − c)·k, menos x0. Sale de la medida o, si no la hay, de la caja */
const good = (M) => !!(M && M.R && M.c && M.k > 0 && Number.isFinite(M.k) && M.c.every(Number.isFinite) && M.R.flat().every(Number.isFinite));
const poseOf = (M) => ({ R: M.R.map((r) => [...r]), c: [...M.c], k: M.k, x0: +M.x0 || 0, zc: M.body ? +M.body.zc || 0 : M.wings && M.wings[0] ? +M.wings[0].z || 0 : 0 });
function poseOfBox(g, R) { const E = extent(g, R), m = E.lo.map((v, j) => (v + E.hi[j]) / 2), k = 1000 / (E.hi[1] - E.lo[1] || 1), inv = [0, 1, 2].map((j) => R[0][j] * m[0] + R[1][j] * m[1] + R[2][j] * m[2]); return { R, c: g.c0.map((v, j) => v + inv[j]), k, x0: (E.lo[0] - m[0]) * k, zc: 0 }; }
/* matriz de «entero de la malla» a mm del taller */
function matrixOf(THREE, g, p, span, d) {
  const f = p.k * span / 1000, s = g.s * f, a = app(p.R, g.c0.map((v, j) => v - p.c[j])).map((v) => v * f); a[0] += d.dx - p.x0 * span / 1000; a[1] += d.dy || 0; a[2] += d.dz;
  const [x, y, z] = p.R; return new THREE.Matrix4().set(x[0] * s, x[1] * s, x[2] * s, a[0], y[0] * s, y[1] * s, y[2] * s, a[1], z[0] * s, z[1] * s, z[2] * s, a[2], 0, 0, 0, 1);
}
/* aristas de más de 28° (y bordes sueltos), a ratos para no parar la página. Un triángulo puede venir al revés: lo dice el sentido de la arista que comparten */
async function edgesOf(g, alive = () => true) {
  const q = g.q, n = q.length / 9, id = new Map(), E = new Map(), out = [], N = new Float32Array(n * 3), cos = Math.cos(28 * Math.PI / 180), at = []; let t0 = performance.now();
  const key = (i) => { const k = ((q[i] + 32768) * 65536 + q[i + 1] + 32768) * 65536 + q[i + 2] + 32768; let v = id.get(k); if (v === undefined) { v = at.length; at.push(i); id.set(k, v); } return v; };
  for (let f = 0; f < n; f++) {
    if (!(f & 255) && performance.now() - t0 > 12) { await nap(); if (!alive()) return null; t0 = performance.now(); }
    const o = f * 9, a = key(o), b = key(o + 3), c = key(o + 6); if (a === b || b === c || a === c) continue;
    const ux = q[o + 3] - q[o], uy = q[o + 4] - q[o + 1], uz = q[o + 5] - q[o + 2], vx = q[o + 6] - q[o], vy = q[o + 7] - q[o + 1], vz = q[o + 8] - q[o + 2], x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = Math.hypot(x, y, z) || 1; N[3 * f] = x / l; N[3 * f + 1] = y / l; N[3 * f + 2] = z / l;
    for (const [i, j] of [[a, b], [b, c], [c, a]]) {
      const dir = i < j, k = dir ? i * 4194304 + j : j * 4194304 + i, w = E.get(k); if (w === undefined) { E.set(k, dir ? f + 1 : -f - 1); continue; } if (!w) continue;
      const h = Math.abs(w) - 1, same = (w > 0) === dir ? -1 : 1, dot = same * (N[3 * f] * N[3 * h] + N[3 * f + 1] * N[3 * h + 1] + N[3 * f + 2] * N[3 * h + 2]); if (dot < cos) out.push(at[i], at[j]); E.set(k, 0);
    }
  }
  for (const [k, w] of E) { if (w) out.push(at[Math.floor(k / 4194304)], at[k % 4194304]); if (!(out.length & 4095) && performance.now() - t0 > 12) { await nap(); if (!alive()) return null; t0 = performance.now(); } }
  if (out.length > 600000) return new Int16Array(0);                      // (malla rota en migas: serían todo rayas)
  const L = new Int16Array(out.length * 3); for (let i = 0; i < out.length; i++) { L[3 * i] = q[out[i]]; L[3 * i + 1] = q[out[i] + 1]; L[3 * i + 2] = q[out[i] + 2]; } return L;
}
function geoOf(THREE, arr) { const G = new THREE.BufferGeometry(); G.setAttribute('position', new THREE.BufferAttribute(arr, 3)); G.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 57000); G.boundingBox = new THREE.Box3(new THREE.Vector3(-32768, -32768, -32768), new THREE.Vector3(32767, 32767, 32767)); return G; }
/* el modelo transparente: el mismo en la ventana y encima del avión */
function ghost(THREE, g) {
  const root = new THREE.Group(), skin = new THREE.Mesh(geoOf(THREE, g.q), new THREE.MeshBasicMaterial({ color: PINK, transparent: true, opacity: OP, depthWrite: false, side: THREE.DoubleSide, toneMapped: false })), no = () => {};
  root.name = 'import-guide'; root.matrixAutoUpdate = false; skin.raycast = no; skin.renderOrder = 5; root.add(skin);
  const o = { root, skin, lines: null, op: OP, edges(L) { if (!L || !L.length || o.lines) return; o.lines = new THREE.LineSegments(geoOf(THREE, L), new THREE.LineBasicMaterial({ color: LINE, transparent: true, opacity: 0.35, depthWrite: false, toneMapped: false })); o.lines.raycast = no; o.lines.renderOrder = 6; root.add(o.lines); o.opacity(o.op); },
    opacity(v) { o.op = v; skin.material.opacity = v; if (o.lines) o.lines.material.opacity = Math.min(1, 0.15 + 0.8 * v); }, dispose() { root.removeFromParent(); for (const m of root.children) { m.geometry.dispose(); m.material.dispose(); } } };
  return o;
}

// ------------------------------------------------------------------ una sola guía guardada, sólo en este navegador (IndexedDB)
const db = (mode, fn) => new Promise((ok, no) => {
  let r; try { r = indexedDB.open('mech3d-import', 1); } catch (e) { no(e); return; }
  r.onupgradeneeded = () => r.result.createObjectStore('guide'); r.onerror = () => no(r.error); r.onblocked = () => no(new Error('blocked'));
  r.onsuccess = () => { const d = r.result; try { const x = d.transaction('guide', mode), q = fn(x.objectStore('guide')); x.oncomplete = () => { d.close(); ok(q.result); }; x.onerror = x.onabort = () => { d.close(); no(x.error); }; } catch (e) { d.close(); no(e); } };
});

// ------------------------------------------------------------------ la guía encima del avión del taller
const Gd = { rec: null, g3: null, shown: null, saved: null, open: false, chip: null, n: 0 };
const typeKey = () => { const d = P().live ? P().live() : P().design(); return (d.assist && d.assist.type) || d.type || '?'; };
const busyView = () => /\b(trace-on|fold-on|radio-on)\b/.test(document.body.className) || !!P().explode() || !!P()._view.printMode;       // piezas separadas, cama, trazar, doblar, servos: ahí estorba
const choosing = () => !!$('#gal[open],#s-start[open]');
function sync() {
  const r = Gd.rec; if (!r) return; if (r.home == null && !choosing()) { r.home = typeKey(); keep(); waiting(); }
  const mine = r.home == null || r.home === typeKey(), away = busyView(), on = r.on && mine && !away, st = `${r.on}|${mine}|${away}`;
  if (Gd.g3 && Gd.g3.root.visible !== on) { Gd.g3.root.visible = on; P()._view.req(); }
  if (st !== Gd.shown) { Gd.shown = st; chip(); }
}
/* primera visita: aún no hay avión donde ponerlo. La fila de la galería lo dice */
function waiting() { const b = $('#gal-model'), on = !!Gd.rec && Gd.rec.home == null && choosing(); if (!b || b.classList.contains('imp-wait') === on && !on) return; b.classList.toggle('imp-wait', on); if (on) $('span', b).textContent = t('wait'); else dispatchEvent(new Event('mech3d-import-names')); }
const foot = (r) => `${mm(r.span)} · ${Gd.saved === false ? t('lost') : t('saved')}`;
let keepT = 0;      // (al guardar sólo cambia el pie: volver a pintar la ficha se comía el toque que cayera en ese instante)
function keep(now) { clearTimeout(keepT); keepT = setTimeout(async () => { const r = Gd.rec, was = Gd.saved; if (!r) return; try { await db('readwrite', (s) => s.put({ v: 1, ...r }, 'g')); if (Gd.rec === r) Gd.saved = true; else if (!Gd.rec) await db('readwrite', (s) => s.delete('g')); } catch { Gd.saved = false; } const f = Gd.chip && $('.foot', Gd.chip); if (was !== Gd.saved && Gd.rec && f) f.textContent = foot(Gd.rec); }, now ? 0 : 500); }
function put3() { const r = Gd.rec, v = P()._view; if (!r || !Gd.g3) return; Gd.g3.root.matrix.copy(matrixOf(Gd.THREE, r, r.pose, r.span, r)); Gd.g3.root.matrixWorldNeedsUpdate = true; Gd.g3.opacity(r.op); v.req(); }
async function setGuide(rec, edges = null) {
  await css(); const n = ++Gd.n, { THREE } = await import(V.view); if (n !== Gd.n) return; if (Gd.g3) Gd.g3.dispose();
  Gd.THREE = THREE; Gd.rec = rec; Gd.shown = null; Gd.g3 = ghost(THREE, rec); Gd.g3.root.visible = false; P()._view.scene.add(Gd.g3.root); put3(); sync(); chip();
  if (!rec.plain) (async () => { const L = edges || await edgesOf(rec, () => n === Gd.n); if (n === Gd.n && L) { Gd.g3.edges(L); P()._view.req(); } })();      // (las aristas llegan después: el aviso no las espera)
}
function dropGuide() { Gd.n++; if (Gd.g3) Gd.g3.dispose(); Gd.g3 = Gd.rec = null; Gd.open = false; Gd.shown = Gd.saved = null; waiting(); clearTimeout(keepT); if (Gd.chip) Gd.chip.remove(); Gd.chip = null; P()._view.req(); db('readwrite', (s) => s.delete('g')).catch(() => {}); }
/* dónde cae: morro con morro y eje con eje. Si el avión es un ala volante, ala con ala */
function seat(pose, M, span) {
  const d = P().live ? P().live() : P().design(), k = span / 1000, w = M && M.wings && M.wings[0];
  if (d.type === 'flying_wing' && w) return { dx: (+d.wing.x || 0) - w.x * k, dy: 0, dz: (+d.wing.z || 0) - w.z * k };
  return { dx: 0, dy: 0, dz: -pose.zc * k };
}
function chip() {
  waiting();
  const r = Gd.rec, host = $('#view'); if (!r || !host) return; let c = Gd.chip;
  if (!c) { c = Gd.chip = document.createElement('section'); c.id = 'imp-chip'; c.setAttribute('data-no-i18n', ''); c.setAttribute('translate', 'no'); host.append(c); c.addEventListener('click', onChip); c.addEventListener('input', (e) => { if (e.target.type !== 'range') return; r2(+e.target.value / 100); }); c.addEventListener('keydown', (e) => { if (e.key === 'Escape' && Gd.open) { e.stopPropagation(); Gd.open = false; chip(); $('[data-c=more]', c).focus(); } else if (e.target.type === 'range') e.stopPropagation(); }); }
  const r2 = (v) => { Gd.rec.op = v; const i = $('input', c); i.style.setProperty('--pct', `${(v * 100 - 5) / 0.95}%`); put3(); keep(); };
  const mine = r.home == null || r.home === typeKey(), away = busyView(), on = r.on && mine, had = c.contains(document.activeElement) && document.activeElement.dataset.c, b = (k, ico, txt, tip = '') => `<button type="button" class="wide" data-c="${k}"${tip ? ` title="${esc(tip)}"` : ''}>${ico}<span>${esc(txt)}</span></button>`;
  c.setAttribute('aria-label', t('chip')); c.className = `${Gd.open ? 'open' : ''}${on ? '' : ' off'}`;
  const pct = Math.round(r.op * 100), say = !mine ? t('off') : away && r.on ? t('apart') : '';
  c.innerHTML = `<div class="ir"><button type="button" class="ib eye" data-c="eye" aria-pressed="${on}" title="${esc(t(on ? 'hide' : 'show'))}" aria-label="${esc(t(on ? 'hide' : 'show'))}">${on ? I.eye : I.noeye}<b>${esc(t('chip'))}</b></button><input type="range" class="op" min="5" max="100" step="5" value="${pct}" style="--pct:${(pct - 5) / 0.95}%" aria-label="${esc(t('op'))}" title="${esc(t('op'))}" ${on ? '' : 'disabled'}><button type="button" class="ib more" data-c="more" aria-expanded="${Gd.open}" title="${esc(t(Gd.open ? 'less' : 'more'))}" aria-label="${esc(t(Gd.open ? 'less' : 'more'))}">${Gd.open ? I.x : `<span class="pc">${I.more}</span><span class="tel">${I.cube}<b>${esc(t('chip'))}</b></span>`}</button></div>
    <p class="say" role="status">${esc(say)}</p>
    ${Gd.open ? `<div class="ib2">${b('fit', I.fit, `${t('fit')}`, t('fitH'))}<div class="mv" role="group" aria-label="${esc(t('move'))}">${T[lang()].mv.map((s, i) => `<button type="button" class="ib" data-c="mv" data-v="${i}" title="${esc(s)}" aria-label="${esc(s)}"><i style="rotate:${[-90, 90, 0, 180][i]}deg">${I.arrow}</i></button>`).join('')}</div>${b('place', I.turn, t('place'))}${r.M && r.M.ok ? b('like', I.like, t('like')) : ''}${b('remove', I.bin, t('remove'))}<p class="foot">${esc(foot(r))}</p></div>` : ''}`;
  if (had) { const f = $(`[data-c="${had}"]`, c); if (f) f.focus(); }
}
function onChip(e) {
  const b = e.target.closest('[data-c]'), r = Gd.rec; if (!b || !r) return; const a = b.dataset.c;
  if (a === 'eye') { const mine = r.home == null || r.home === typeKey(); r.on = !(r.on && mine); r.home = typeKey(); keep(); Gd.shown = null; sync(); } else if (a === 'more') { Gd.open = !Gd.open; if (Gd.open && !r.on && r.home === typeKey() && !$('.eye', Gd.chip).offsetWidth) { r.on = true; keep(); Gd.shown = null; sync(); }      // en el teléfono este botón es el único: tocar «Tu modelo» lo enseña
    $$('#toasts .imp-t').forEach((x) => x.remove()); chip(); }
  else if (a === 'fit') { r.span = +P().design().wing.span; Object.assign(r, seat(r.pose, r.M, r.span)); put3(); keep(); chip(); }
  else if (a === 'mv') { const s = Math.max(1, Math.round(r.span / 200)), i = +b.dataset.v; if (i < 2) r.dx += i ? s : -s; else r.dz += i === 2 ? s : -s; put3(); keep(); }
  else if (a === 'place') reopen('A'); else if (a === 'like') reopen('B'); else if (a === 'remove') { dropGuide(); toast(''); const v = $('#view canvas'); if (v) v.focus(); }
}

// ------------------------------------------------------------------ vista 3D de la ventana (se crea al abrir y se libera al cerrar)
async function makeStage(box) {
  const { THREE, geoFrom, matOf } = await import(V.view), { OrbitControls } = await import('three/addons/controls/OrbitControls.js');
  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true }); R.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); box.prepend(R.domElement); R.domElement.setAttribute('aria-hidden', 'true');
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, 5, 40000), sun = new THREE.DirectionalLight(0xffffff, 2.2); cam.up.set(0, 0, 1); scene.add(new THREE.HemisphereLight(0xffffff, 0x51657a, 1.5), sun, sun.target);
  const plane = new THREE.Group(), floor = new THREE.GridHelper(4000, 40, 0x3a5672, 0x24384c), arrow = new THREE.Mesh(new THREE.ShapeGeometry(new THREE.Shape([[0, 0], [0.5, -0.42], [0.5, -0.16], [1.1, -0.16], [1.1, 0.16], [0.5, 0.16], [0.5, 0.42]].map((p) => new THREE.Vector2(...p)))), new THREE.MeshBasicMaterial({ color: 0xffd21f, side: THREE.DoubleSide })); floor.rotation.x = Math.PI / 2; scene.add(plane, floor, arrow); arrow.visible = false;
  const orbit = new OrbitControls(cam, R.domElement); orbit.enablePan = false; orbit.enableDamping = false; let dead = false, raf = 0, model = null, solid = null, bb = null, onDraw = null, base = 1000;
  const draw = () => { if (dead || raf) return; raf = requestAnimationFrame(() => { raf = 0; if (dead) return; sun.position.copy(cam.position).add(new THREE.Vector3(0, 0, base * 0.8)); sun.target.position.copy(orbit.target); sun.target.updateMatrixWorld(); R.render(scene, cam); if (onDraw) onDraw(); }); };
  const size = () => { const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; R.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); if (bb) dist(); draw(); }, ro = new ResizeObserver(size); ro.observe(box); orbit.addEventListener('change', draw);
  const free = (o) => o.traverse((n) => { if (n.geometry) n.geometry.dispose(); if (n.material) n.material.dispose(); });
  /* a qué distancia cabe entero visto desde donde está la cámara: con puntos de la propia malla (y la flecha), no con su caja */
  const need = () => {
    const w = cam.position.clone().sub(orbit.target).normalize(), u = new THREE.Vector3().crossVectors(cam.up, w), tv = Math.tan(16 * Math.PI / 180) * 0.9, th = tv * cam.aspect, v = new THREE.Vector3(), q = model.skin.geometry.attributes.position, step = Math.max(1, Math.floor(q.count / 3000)); if (u.lengthSq() < 1e-9) u.set(0, -1, 0); u.normalize(); const up = new THREE.Vector3().crossVectors(w, u); let d = 60;
    const see = () => { v.sub(orbit.target); d = Math.max(d, v.dot(w) + Math.max(Math.abs(v.dot(u)) / th, Math.abs(v.dot(up)) / tv)); };
    for (let i = 0; i < q.count; i += step) { v.set(q.array[3 * i], q.array[3 * i + 1], q.array[3 * i + 2]).applyMatrix4(model.root.matrix); see(); } if (arrow.visible) for (const k of [0, 1.1]) { v.copy(arrow.position); v.x += k * arrow.scale.x; see(); } return d;
  };
  const dist = () => { const d = cam.position.clone().sub(orbit.target), L = d.length(), was = base; base = need(); if (L > 1) cam.position.copy(orbit.target).addScaledVector(d, base * Math.min(1, L / was) / L); orbit.minDistance = base * 0.25; orbit.maxDistance = base * 2.5; orbit.update(); };
  const DIR = { iso: [-1, -0.95, 0.7], top: [-0.001, 0, 1], side: [0, -1, 0.02], front: [-1, 0, 0.02] };
  const api = {
    el: box, THREE, draw,
    setModel(g, L) { if (model) model.dispose(); if (solid) { scene.remove(solid); free(solid); } model = ghost(THREE, g); scene.add(model.root); if (L) model.edges(L); solid = new THREE.Mesh(geoOf(THREE, g.q), new THREE.MeshLambertMaterial({ color: LINE, flatShading: true, side: THREE.DoubleSide })); solid.matrixAutoUpdate = false; scene.add(solid); },
    edges(L) { if (model) { model.edges(L); draw(); } },
    pose(m, box3) { for (const o of [model.root, solid]) { o.matrix.copy(m); o.matrixWorldNeedsUpdate = true; } bb = box3; floor.position.z = box3.min.z - 1; const w = box3.max.x - box3.min.x, s = Math.max(60, 0.16 * Math.max(w, box3.max.y - box3.min.y)); arrow.scale.setScalar(s); arrow.position.set(box3.min.x - 1.55 * s, (box3.min.y + box3.max.y) / 2, box3.min.z); draw(); },
    async setPlane(d, getAf) {
      const { buildPreview } = await import(V.geom); if (dead) return; free(plane); plane.clear();      // blanco, como dice el botón: con su pintura debajo del rosa no se distinguía cuál es cuál
      for (const q of buildPreview(d, getAf).pieces) { const m = matOf(0xffffff); m.clearcoat = 0; if (q.group === 'canopy') { m.color.set(0x9fd0ea); m.transparent = true; m.opacity = 0.5; } else if (q.group === 'wheel') m.color.set(0x23272e); else m.color.set(/^(rudder|aileron|elevon|elevator|flap)/.test(q.group) ? 0xc3ccd6 : 0xf4f6f8); plane.add(new THREE.Mesh(geoFrom(q.mesh, 0), m)); }
      draw();
    },
    show(what) { const ghosted = what === 'both'; model.root.visible = ghosted; solid.visible = what === 'model' || what === 'solo'; plane.visible = what === 'both' || what === 'plane'; arrow.visible = what === 'solo'; draw(); },
    look(name = 'iso') { orbit.target.copy(bb.getCenter(new THREE.Vector3())); cam.position.copy(orbit.target).addScaledVector(new THREE.Vector3(...DIR[name]).normalize(), 1000); base = need(); cam.position.sub(orbit.target).setLength(base).add(orbit.target); dist(); draw(); },
    center() { const c = bb.getCenter(new THREE.Vector3()), d = cam.position.clone().sub(orbit.target); orbit.target.copy(c); cam.position.copy(c).add(d); dist(); draw(); },
    turn(a, b, z = 1) { const S = new THREE.Spherical(), d = cam.position.clone().sub(orbit.target).applyMatrix4(new THREE.Matrix4().makeRotationX(-Math.PI / 2)); S.setFromVector3(d); S.theta += a; S.phi = clamp(S.phi + b, 0.02, Math.PI - 0.02); S.radius = clamp(S.radius * z, orbit.minDistance, orbit.maxDistance); cam.position.copy(orbit.target).add(d.setFromSpherical(S).applyMatrix4(new THREE.Matrix4().makeRotationX(Math.PI / 2))); orbit.update(); draw(); },
    label(el) { onDraw = !el ? null : () => { const v = arrow.position.clone().add(new THREE.Vector3(0.5 * arrow.scale.x, 0, 0)).project(cam); el.hidden = !arrow.visible || v.z > 1; const w = box.clientWidth, h = box.clientHeight; el.style.transform = `translate(-50%,-150%) translate(${clamp((v.x + 1) / 2 * w, 34, w - 34).toFixed(1)}px,${clamp((1 - v.y) / 2 * h, 44, h - 4).toFixed(1)}px)`; }; draw(); },
    size, dispose() { dead = true; cancelAnimationFrame(raf); ro.disconnect(); orbit.dispose(); free(scene); if (model) model.dispose(); R.dispose(); R.forceContextLoss(); R.domElement.remove(); },
  };
  size(); return api;
}

// ------------------------------------------------------------------ la ventana
let dlg = null, S = null, cssP = null;
const css = () => (cssP = cssP || new Promise((ok) => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = new URL(V.css, import.meta.url).href; l.onload = l.onerror = ok; document.head.append(l); }));
const mesh = () => import(V.mesh), fine = matchMedia('(pointer: fine)').matches;
const lab = (x, h) => `<span class="u-lab" tabindex="0" data-tip="${esc(h)}">${esc(x)}</span>`, uso = (i) => `<span data-tip="${esc(t('use2p')[i])}">${esc(t('use2')[i])}</span>`;      // (la ayuda que se pide: tips.js)
const BTN = (a, ico, txt, cls = '', more = '') => `<button type="button" class="${cls}" data-a="${a}" ${more}>${ico}<span>${esc(txt)}</span></button>`;
export async function open(files, then, kept) {
  if (!P()) return; await css(); $$('.menu.open').forEach((m) => m.classList.remove('open'));
  if (!dlg) {
    dlg = document.createElement('dialog'); dlg.id = 'imp'; dlg.setAttribute('data-no-i18n', ''); dlg.setAttribute('translate', 'no'); dlg.setAttribute('aria-labelledby', 'imp-t'); document.body.append(dlg);
    dlg.addEventListener('click', onClick); dlg.addEventListener('input', onInput); dlg.addEventListener('change', onChange); dlg.addEventListener('close', () => { if (!dlg.open) shut(); });      // (el aviso de cerrar llega tarde: si ya se abrió otra vez, no es para ésta)
   
    dlg.addEventListener('keydown', (e) => { if (e.target.id === 'imp-3d' && S && S.stage) { const k = { ArrowLeft: [-0.2, 0], ArrowRight: [0.2, 0], ArrowUp: [0, -0.15], ArrowDown: [0, 0.15], '+': [0, 0, 0.85], '=': [0, 0, 0.85], '-': [0, 0, 1.18] }[e.key]; if (k) { e.preventDefault(); S.stage.turn(...k); } } e.stopPropagation(); });       // (las teclas del taller no actúan detrás de la ventana)
  }
  if (!dlg.open) { shut(); const v = P()._view; S = { spin: v.propSpin, from: document.activeElement }; v.setPropSpin(false); dlg.innerHTML = ''; dlg.showModal(); }
  warm(); if (files && files.length) read(files, then, kept); else pickScreen();
}
/* al cerrar no queda nada: ni Worker, ni contexto WebGL, ni la malla */
function shut() { const s = S; if (!s) return; S = null; if (s.ac) s.ac.abort(); if (s.stage) s.stage.dispose(); if (s.mesh) s.mesh.close(); clearTimeout(s.tm); dlg.innerHTML = ''; try { P()._view.setPropSpin(s.spin); } catch { /* sin hélices */ } if (s.from && s.from.isConnected && s.from.offsetParent && s.from.focus) s.from.focus({ preventScroll: true }); sync(); }
const head = (title) => `<header class="ih"><h2 id="imp-t" tabindex="-1">${esc(title)}</h2><button type="button" class="ib" data-a="close" title="${esc(t('close'))}" aria-label="${esc(t('close'))}">${I.x}</button></header>`;
function free() { if (S.stage) { S.stage.dispose(); S.stage = null; } }
function pickScreen(code = '') {
  free(); S.scr = 'pick'; S.code = code; const e = code && (T[lang()].err[code] || t('err').broken);
  dlg.className = 'pick'; dlg.innerHTML = `${head(t('title'))}<div class="ip">${e ? `<p class="ie" role="alert">${I.warn}<span>${esc(e)}</span></p>` : `<ul class="iu"><li>${PIC.like.replace('</svg>', '<path class="k" d="M66 14v9M86.4 14v9M73.5 16.5h5.500M73.5 27h5.500"/></svg>')}${uso(2)}</li><li>${PIC.guide}${uso(0)}</li><li>${PIC.like}${uso(1)}</li></ul>`}
    ${BTN('pick', I.file, t(e ? 'again' : 'pick'), 'go big', `data-tip="${esc(t('stay'))}${fine ? ` ${esc(t('dropPc'))}` : ''}"`)}<p class="ik"><b>${esc(t('kinds'))}</b><br>${esc(t('multi'))}</p><p class="is">${esc(t('own'))}</p><input type="file" id="imp-file" multiple hidden ${fine ? 'accept=".stl,.obj,.3mf,.glb,.gltf,.bin,.zip,.step,.stp"' : ''}></div>`;
  $('[data-a=pick]', dlg).focus();
}
function waitScreen(step) {
  if (!S) return; if (S.scr !== 'wait') { free(); S.scr = 'wait'; dlg.className = 'pick'; dlg.innerHTML = `${head(t('title'))}<div class="ip"><div class="iw"><span class="spin" aria-hidden="true"></span><p id="imp-step" role="status"></p><progress max="1"></progress></div>${BTN('cancel', '', t('cancel'), 'big')}</div>`; $('[data-a=cancel]', dlg).focus(); }
  const e = $('#imp-step', dlg), m = t(step) || t('read'); if (e.textContent !== m) e.textContent = m;
}
const ORDER = { read: [0, 0.45], join: [0.45, 0.05], measure: [0.5, 0.35], thin: [0.85, 0.15] };
async function read(files, then = 'A', kept = null) {
  const s = S; if (s.ac) s.ac.abort(); const ac = s.ac = new AbortController(); waitScreen('read');
  try {
    const m = s.mesh = s.mesh || await mesh(); if (S !== s) { m.close(); return; }
    const R = await m.readModel([...files], { signal: ac.signal, onProgress: (a, b) => { if (S !== s || s.ac !== ac || s.scr !== 'wait') return; const step = a && a.step || a, done = a && a.step ? a.done : b, o = ORDER[step]; if (!o) return; waitScreen(step); $('progress', dlg).value = o[0] + o[1] * clamp(+done || 0, 0, 1); } });
    if (S !== s || s.ac !== ac) return; if (R && R.ok === false) throw R;
    s.view = R.view; s.files = [...files]; s.kept = !!kept; s.g = pack(R.view); s.M = R.M; s.unit = R.unit; s.note = R.note || []; s.tris = R.tris; s.edges = null; s.plain = kept ? !!kept.plain : R.tris > m.limits().measure; s.tilt = [0, 0, 0]; s.touched = false; s.opts = {}; s.res = null; s.what = 'both';
    s.base = good(R.M) ? R.M.R : EYE; s.pose = good(R.M) ? poseOf(R.M) : poseOfBox(s.g, EYE);
    if (kept) { s.M = kept.M; s.pose = kept.pose; s.base = EYE; s.span = kept.span; s.touched = true; } else await guess();                 // (la guía de antes: ya estaba colocada)
    if (S !== s) return; s.wants = null; await stage(); if (S !== s || s.ac !== ac) return; if (!s.plain) (async () => { const L = await edgesOf(s.g, () => S === s && s.ac === ac); if (L && S === s && s.ac === ac) { s.edges = L; if (s.stage) s.stage.edges(L); } })();
    if (then === 'B' && s.M && s.M.ok) screenB(); else screenA();
  } catch (e) { if (S !== s || s.ac !== ac) return; if (ac.signal.aborted || e && (e.name === 'AbortError' || e.code === 'abort')) { pickScreen(); return; } if (!e || !e.code) console.warn('importar', e); pickScreen(e && e.code ? String(e.code) : 'broken'); }
}
/* el tamaño: lo dice el archivo o se adivina por lo que mide; siempre a la vista y corregible */
async function guess() { const s = S; if (s.touched) return; const raw = 1000 / s.pose.k; let v = 0; try { const m = await import(MEASURE), r = m.guessSpan(raw, s.unit); v = typeof r === 'number' ? r : r && +(r.span || r.mm); } catch { v = raw >= SMIN && raw <= SMAX ? raw : 0; } if (S === s && !s.touched) s.span = clamp(Math.round(v > 0 && Number.isFinite(v) ? v : 1000), SMIN, SMAX); }
async function stage() {
  const s = S; s.scr = 'stage'; dlg.className = 'work'; dlg.innerHTML = `<div id="imp-3d" tabindex="0" role="img" aria-label="${esc(t('scene'))}"><span id="imp-nose" hidden>${esc(t('nose'))}</span><p id="imp-busy" role="status" hidden></p><div id="imp-over"></div></div><div class="ilado"></div>`;
  try { s.stage = await makeStage($('#imp-3d', dlg)); } catch (e) { console.warn('importar', e); throw { code: 'gl' }; }
  if (S !== s) { s.stage.dispose(); return; } s.stage.setModel(s.g, s.edges); s.stage.label($('#imp-nose', dlg)); repose(); s.stage.look('iso');
}
function repose(d = null) {
  const s = S, st = s.stage; if (!st) return; const off = d || (s.scr === 'B' && s.res ? s.res.frame : { dx: 0, dz: -s.pose.zc * s.span / 1000 }), E = extent(s.g, s.pose.R), f = s.pose.k * s.span / 1000, m = app(s.pose.R, s.g.c0.map((v, j) => v - s.pose.c[j])), o = [off.dx - s.pose.x0 * s.span / 1000, 0, off.dz], V3 = st.THREE.Vector3;
  st.pose(matrixOf(st.THREE, s.g, s.pose, s.span, off), new st.THREE.Box3(new V3(...E.lo.map((v, j) => (v + m[j]) * f + o[j])), new V3(...E.hi.map((v, j) => (v + m[j]) * f + o[j])))); }
const busy = (msg) => { const e = $('#imp-busy', dlg); if (e) { e.hidden = !msg; e.textContent = msg || ''; } };

// ---- pantalla A: colócalo
function screenA() {
  const s = S; s.scr = 'A'; s.stage.show('solo'); $('#imp-over', dlg).innerHTML = '';
  $('.ilado', dlg).innerHTML = `${head(t('a'))}<div class="ibody"><div id="imp-top"></div><p class="ihelp">${esc(t('aP'))}</p><div class="irot">${['turn', 'flip', 'up', 'tip'].map((k) => BTN('rot', I[k], t(k), 'tile', `data-v="${k}" title="${esc(t(k))}"`)).join('')}</div>
    <div class="ispan"><label for="imp-span">${esc(t('span'))}</label><span class="in"><input type="number" id="imp-span" inputmode="numeric" min="${SMIN}" max="${SMAX}" step="1" value="${s.span}"><i>mm</i></span><input type="range" class="rng" id="imp-rng" min="${SMIN}" max="${SMAX}" step="10" value="${s.span}" aria-label="${esc(t('span'))}"><small><span id="imp-in"></span><span id="imp-sure"> · ${lab(t('sure'), t('sureP'))}</span></small></div>
    ${full() ? `<details class="itilt" ${s.tilt.some(Boolean) ? 'open' : ''}><summary>${esc(t('tilt'))}</summary>${['tiltX', 'tiltY', 'tiltZ'].map((k, i) => `<label>${esc(t(k))}<input type="range" class="rng" data-tilt="${i}" min="-15" max="15" step="0.5" value="${s.tilt[i]}"><output>${s.tilt[i]}°</output></label>`).join('')}</details>` : ''}
    <div id="imp-say" role="status"></div>${s.kept ? '' : `<button type="button" class="link" data-a="other">${I.file}<span>${esc(t('other'))}</span></button>`}</div><footer class="ifoot two">${OPTB('guide')}${OPTB('like', 'go')}</footer>${MORE}`;
  spanUi(); sayA(); repose(); s.stage.center(); $('#imp-t', dlg).focus({ preventScroll: true });
}
const OPTB = (k, cls = '') => `<button type="button" class="opt ${cls}" data-a="${k}" data-tip="${esc(t(k + 'P'))}">${PIC[k]}<b>${esc(t(k))}</b></button>`, MORE = `<input type="file" id="imp-more" multiple hidden ${fine ? 'accept=".stl,.obj,.3mf,.glb,.gltf,.bin,.zip,.step,.stp"' : ''}>`;
function sayA() {
  const s = S, e = $('#imp-say', dlg); if (!e || s.scr !== 'A') return; const ok = !!(s.M && s.M.ok), loose = !ok && !!s.M && (s.M.why === 'parts' || (s.M.warn || []).includes('parts')), N = t('N'), L = [...((s.M && s.M.warn) || []).filter((k) => ok), ...s.note.filter((k) => k !== 'thin' && (ok || k !== 'cut'))].map((k) => N[k]).filter(Boolean), b = $('[data-a=like]', dlg);
  if (b) { b.setAttribute('aria-disabled', String(!ok || !!s.wants)); b.classList.toggle('go', ok || !!s.wants); $('[data-a=guide]', dlg).classList.toggle('go', !ok && !s.wants && !loose); if (!ok) b.setAttribute('aria-describedby', 'imp-no'); else b.removeAttribute('aria-describedby'); }
  e.innerHTML = s.wants ? `<p class="ihelp">${esc(t('measure'))}</p>` : L.map((x) => `<p class="ihelp">${esc(x)}</p>`).join('');
  if (Cv) Cv.offer(dlg, s);
  const why = ok || s.wants ? '' : s.note.includes('cut') ? 'cut' : loose ? 'loose' : s.kept ? 'half' : 'noplane', top = $('#imp-top', dlg); if (top.dataset.k === why + lang()) return; top.dataset.k = why + lang();      // el porqué, arriba y con su salida al lado: abajo se perdía detrás del pie
  top.innerHTML = why ? `<div class="ie" id="imp-no" role="alert">${I.warn}<div><p>${esc(why === 'cut' ? N.cut : t(why))}</p>${s.kept ? '' : why !== 'noplane' ? BTN('other', I.file, t('again'), 'go') : BTN('add', I.more2, t('add'))}</div></div>` : ''; if (why) $('.ibody', dlg).scrollTop = 0;
}
function spanUi(from) { const s = S, n = $('#imp-span', dlg), r = $('#imp-rng', dlg); if (!n) return; if (from !== n) n.value = s.span; r.value = s.span; r.style.setProperty('--pct', `${((s.span - SMIN) / (SMAX - SMIN) * 100).toFixed(1)}%`); r.setAttribute('aria-valuetext', mm(s.span)); $('#imp-sure', dlg).hidden = s.touched; $('#imp-in', dlg).textContent = lang() === 'en' ? `${(s.span / 25.4).toFixed(1)} in` : `${(s.span / 10).toFixed(1).replace('.', ',')} cm`; }
const TURN = { turn: rot('z', Math.PI / 2), flip: rot('z', Math.PI), up: rot('x', Math.PI), tip: rot('y', -Math.PI / 2) }, tilted = () => mul(rot('x', S.tilt[0] * Math.PI / 180), mul(rot('y', S.tilt[1] * Math.PI / 180), mul(rot('z', S.tilt[2] * Math.PI / 180), S.base)));
/* la persona manda cómo va: se ve girado en el acto y se vuelve a medir así */
async function spin(R, ms = 0) {
  const s = S, n = s.wants = {}; s.res = null; s.opts = {}; s.pose = poseOfBox(s.g, R); s.M = null; if (!s.touched) { await guess(); if (S !== s || s.wants !== n) return; spanUi(); } repose(); s.stage.center(); sayA();
  clearTimeout(s.tm); s.tm = setTimeout(async () => {
    let M = null; try { M = await s.mesh.remeasure({ R }); } catch (e) { if (S === s && s.wants === n) console.warn('medir', e && e.code || e); }
    if (S !== s || s.wants !== n) return; s.wants = null; s.M = M; if (good(M)) { s.pose = poseOf(M); if (!s.touched) { await guess(); if (S !== s) return; spanUi(); } repose(); } sayA();
  }, ms);
}
function toGuide() {
  const s = S, M = s.M, rec = { ...s.g, plain: s.plain, pose: s.pose, M: M && M.ok ? M : null, span: s.span, op: OP, on: true, home: choosing() ? null : typeKey(), ...seat(s.pose, M && M.ok ? M : null, s.span) }, flow = inFlow(), e = s.edges;
  dlg.close(); if (!flow) closeGallery(); setGuide(rec, e).then(() => { keep(true); if (!flow) toast(t('added')); });
}

// ---- pantalla B: ¿se parece?
let AF = null; const store = async () => (AF = AF || (await import(V.picker)).createAfStore());
/* perfiles y módulos que hará falta: se piden al abrir la ventana, antes de que haya un archivo. Con él abierto ya no se pide nada a la red */
const warm = () => { store().then((a) => import(V.sizing).then((Z) => new Set(['clarky-il', 'naca2412-il', 'sd7037-il', 'ag35-il', ...Z.TYPES.flatMap((q) => [q.airfoil, q.tip_airfoil])].filter(Boolean)).forEach((id) => a.res(id)))).catch(() => {}); for (const m of [V.mesh, V.fit, MEASURE]) import(m).catch(() => {}); import(CONVERT).then((m) => { Cv = m; m.warm(); if (S && S.scr === 'A') sayA(); }).catch(() => {}); };
async function screenB() {
  const s = S; s.scr = 'B'; s.stage.show('both'); $('#imp-over', dlg).innerHTML = `<div class="iseg" role="group" aria-label="${esc(t('b'))}">${['both', 'model', 'plane'].map((k) => `<button type="button" data-a="what" data-v="${k}" aria-pressed="${s.what === k}">${k === 'both' ? '' : `<i class="dot ${k}"></i>`}${esc(t(k))}</button>`).join('')}</div>`;
  $('.ilado', dlg).innerHTML = `${head(t('b'))}<div class="ibody" id="imp-b"></div><footer class="ifoot">${BTN('back', '', t('back'))}${BTN('use', I.check, t('use'), 'go', 'aria-disabled="true"')}</footer>`; $('#imp-t', dlg).focus({ preventScroll: true }); await make();
}
async function make(focus = null) {
  const s = S, n = s.making = {}, bad = () => S !== s || s.making !== n || s.scr !== 'B'; busy(t('calc')); const u = $('[data-a=use]', dlg); u.setAttribute('aria-disabled', 'true');
  try {
    const F = await import(V.fit), af = await store(); if (bad()) return; await painted(); if (bad()) return; let r; const go = () => F.toDesign(s.M, { span: s.span, ...s.opts, lang: lang() }, { getAf: af.res });
    r = go(); if (af.pending()) { for (let k = 0; af.pending() && k < 120; k++) { await nap(50); if (bad()) return; } r = go(); }                       // (los perfiles llegan la primera vez; sin conexión se dibuja uno parecido)
    if (bad()) return; r.like = null; s.res = r; await s.stage.setPlane(r.design, af.res); if (bad()) return; repose(); s.stage.show(s.what); if (!s.seenB) { s.seenB = true; s.stage.look('iso'); } await painted(); if (bad()) return;
    r.like = F.likeness(F.place(s.view, s.M, s.span, r.frame), F.soup(r.design, af.res)); s.bad = !(r.like[0] >= 0.85 && r.like[1] >= 0.7);
  } catch (e) { if (bad()) return; console.warn('parecido', e); s.res = null; s.bad = true; }
  busy(''); bodyB(focus);
}
/* ¿cuelga algo por debajo del cuerpo, las alas y la cola? Ruedas, patas o flotadores: no se miden, pero se avisa junto a la pregunta (visto de 29 a 119 milésimas con tren y de 0 a 21 sin él) */
const hangs = (M) => { const L = [...M.wings.map((w) => w.z + Math.min(0, Math.tan((w.dih || 0) * Math.PI / 180) * w.span / 2) - 0.6 * (w.tc || 0) * w.cr), ...(M.body ? M.body.rows.map((r) => r.zb) : []), ...M.fins.map((f) => f.z)]; return !!(M.box && M.box.lo) && Math.min(...L) - M.box.lo[2] > 25; };
function measures(M, k) {
  const m = T[lang()].m, w = M.wings[0], h = M.wings.find((q) => q.role === 'htail'), L = [[m.span, mm(w.span * k)], [m.chord, Math.abs(w.cr - w.ct) < 4 ? mm(w.cr * k) : `${Math.round(w.cr * k)} → ${mm(w.ct * k)}`], [m.layout, T[lang()].L[M.layout] || '']];
  if (M.body) L.push([m.len, mm(M.body.L * k)], [m.body, `${Math.round(M.body.W * k)} × ${mm(M.body.H * k)}`]); if (h) L.push([m.tail, `${T[lang()].C[M.tail] || ''}, ${mm(h.span * k)}`]); return L;
}
function table(M, k) {
  const q = T[lang()].t, d = (v) => `${(+v || 0).toFixed(1)}°`, f = (v) => Math.round(v * k), rows = M.wings.map((w) => [q[w.role] || w.role, [[q.span, f(w.span)], [q.cr, f(w.cr)], [q.ct, f(w.ct)], [q.sw, f(w.sweep)], [q.x, f(w.x)], [q.dih, d(w.dih)]]]); for (const v of M.fins.slice(0, 1)) rows.push([q.fin, [[q.h, f(v.h)], [q.cr, f(v.cr)], [q.ct, f(v.ct)], [q.x, f(v.x)]]]);
  return `<details class="itab"><summary>${esc(t('table'))} (mm)</summary>${rows.map(([n, L]) => `<h4>${esc(n)}</h4><dl>${L.map(([a, b]) => `<div><dt>${esc(a)}</dt><dd>${b}</dd></div>`).join('')}</dl>`).join('')}</details>`;
}
function bodyB(focus) {
  const s = S, r = s.res, M = s.M, box = $('#imp-b', dlg), u = $('[data-a=use]', dlg), top = box.scrollTop, k = s.span / 1000; u.setAttribute('aria-disabled', String(!r)); u.classList.toggle('go', !!r && !s.bad);
  const gBtn = BTN('guide', I.eye, t('guide'), s.bad ? 'go' : '');
  if (!r) { box.innerHTML = `<p class="ie" role="alert">${I.warn}<span>${esc(t('fail'))}</span></p>${gBtn}`; return; }
  const p = r.like.map((v) => Math.min(99, Math.round(100 * v))), d = r.design, cur = { engine: d.type === 'flying_wing' ? (d.pod && d.pod.motor === false || s.opts.engine === 'none' ? 'none' : 'pusher') : (d.engines && d.engines.layout) || 'nose', gear: (d.gear && d.gear.kind) || 'none', tail: (d.tail && d.tail.type) || 'conventional', wings: +s.opts.wings || clamp(M.wings.filter((w) => w.role !== 'htail').length, 1, 3) }, can = r.can || {};
  const ask = (key, open) => { const O = OPT[key], L = (key === 'wings' ? O.all : can[key] || O.all).filter((v) => O.all.includes(v)); if (L.length < 2) return ''; const now = L.includes(cur[key]) ? cur[key] : null, LL = T[lang()][O.L], isOpen = s.openQ ? s.openQ === key : open; return `<details class="iq" name="imp-q" data-q="${key}" ${isOpen ? 'open' : ''}><summary>${now == null ? '' : O.ico(now)}<span><b>${esc(t(O.q))}</b><small>${esc(now == null ? '' : LL[now])}${key === 'engine' && !s.opts.engine ? ` · ${esc(t(M.engineSure >= 0.9 ? 'seen' : 'guess'))}` : ''}${key === 'gear' && !s.opts.gear && cur.gear === 'none' && hangs(M) ? `<em>${esc(t('legs'))}</em>` : ''}</small></span></summary><div class="iopts" role="group" aria-label="${esc(t(O.q))}">${L.map((v) => `<button type="button" class="tile" data-a="opt" data-k="${key}" data-v="${v}" aria-pressed="${v === now}">${O.ico(v)}<span>${esc(LL[v])}</span></button>`).join('')}</div></details>`; };
  const N = t('N'), says = [...(M.warn || []), ...(r.notes || [])].map((x) => N[x]).filter(Boolean);
  box.innerHTML = `${s.bad ? `<p class="ie" role="alert">${I.warn}<span>${esc(t('bad'))}</span></p>${gBtn}` : ''}<div class="isim" role="group" aria-label="${esc(t('sim', { a: p[0], b: p[1], c: p[2] }))}" title="${esc(t('simT'))}">${['top', 'side', 'front'].map((v, i) => `<button type="button" data-a="look" data-v="${v}" class="${p[i] >= [85, 70, 60][i] ? '' : 'low'}" style="--p:${p[i]}"><b>${p[i]} %</b><span>${esc(t(v))}</span></button>`).join('')}</div>
    <p class="ihelp">${lab(t('not'), t('notP'))}</p><h3>${I.warn}${esc(t('chk'))}</h3>${ask('engine', !(M.engineSure >= 0.9))}${ask('gear', M.engineSure >= 0.9 && hangs(M))}${ask('tail')}${ask('wings')}${says.length ? `<ul class="isays">${says.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
    <h3 class="ok">${I.check}${esc(t('ok'))}</h3><dl class="imeas">${measures(M, k).map(([a, b]) => `<div><dt>${esc(a)}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl>${full() ? table(M, k) : ''}`;
  if (lang() === 'en') $$('.isim b', box).forEach((e) => { e.textContent = e.textContent.replace(' %', '%'); });
  box.scrollTop = top; if (focus) { const f = $(focus, box); if (f) f.focus({ preventScroll: true }); }
}
const inFlow = () => { try { return !!P().simple.state().flow; } catch { return false; } }, closeGallery = () => { try { P().gallery.close(); } catch { const g = $('#gal[open]'); if (g) g.close(); } };
async function use() {
  const s = S, r = s.res; if (!r) return; try { if (!P().simple.stash()) return; } catch { /* sin «Mis aviones» queda Deshacer */ }      // el que había pasa a «Mis aviones» si no estaba (como al abrir uno guardado)
  const cur = P().design(), d = r.design, flow = inFlow(), M = s.M, rec = { ...s.g, plain: s.plain, pose: poseOf(M), M, span: s.span, op: OP, on: false, home: null, dy: 0, dx: r.frame.dx, dz: r.frame.dz }, e = s.edges;
  if (cur.print && Array.isArray(cur.print.bed)) d.print = { ...d.print, bed: [...cur.print.bed] };                       // la impresora de la persona, no la de fábrica
  dlg.close(); if (flow) { const q = $('#s-start'); if (q) q.dispatchEvent(new Event('cancel')); }                  // primera visita: ya eligió avión; sin esto la ventana de tamaño lo cambiaría por uno de la lista
  closeGallery(); P().load(d); for (const k of ['shared.now', 'link_h']) try { localStorage.removeItem(`mech3d.plane.${k}`); } catch { /* sin permiso */ }      // ya no es el de un enlace ni uno publicado
  rec.home = typeKey(); try { const q = P().simple.state(); if (q.simple && q.stage !== 1) P().simple.stage(1); } catch { /* en Avanzado no hay pasos */ }
  await setGuide(rec, e); keep(true); toast(t('used'));
}
/* otra vez la ventana, desde la guía: el modelo ya reducido se vuelve a leer como un STL, por el mismo camino que cualquiera */
async function reopen(scr) {
  const r = Gd.rec; if (!r) return; const n = r.q.length / 9, b = new ArrayBuffer(84 + 50 * n), d = new DataView(b); d.setUint32(80, n, true); const R = r.pose.R;
  for (let f = 0, o = 84; f < n; f++, o += 50) for (let v = 0; v < 3; v++) { const p = app(R, [0, 1, 2].map((j) => r.q[9 * f + 3 * v + j] * r.s)); for (let j = 0; j < 3; j++) d.setFloat32(o + 12 + 12 * v + 4 * j, p[j], true); }
  const c = app(R, r.pose.c.map((v, j) => v - r.c0[j])), at = { R: EYE, c }; Gd.open = false; chip(); await open([new File([b], 'g.stl')], scr, { span: r.span, plain: r.plain, pose: { ...r.pose, ...at }, M: r.M ? { ...r.M, ...at } : null });
}
function toast(msg) { const box = $('#toasts'); if (!box || !msg) return; const e = document.createElement('div'); e.className = 'toast ok imp-t'; e.setAttribute('role', 'status'); e.setAttribute('data-no-i18n', ''); e.setAttribute('translate', 'no'); e.innerHTML = `<span>${esc(msg)}</span><button type="button" aria-label="${esc(t('close'))}">${icono('cerrar', 's')}</button>`; $('button', e).onclick = () => e.remove(); box.append(e); setTimeout(() => e.remove(), 7000); }

function onClick(e) {
  const b = e.target.closest('[data-a]'); if (!b || !S || b.getAttribute('aria-disabled') === 'true') return; const a = b.dataset.a, v = b.dataset.v;
  if (a === 'close') dlg.close(); else if (a === 'pick') $('#imp-file', dlg).click(); else if (a === 'cancel') { if (S.ac) S.ac.abort(); S.ac = null; if (S.mesh) S.mesh.close(); pickScreen(); }
  else if (a === 'rot') { const R = mul(TURN[v], tilted()); S.base = R; S.tilt = [0, 0, 0]; $$('[data-tilt]', dlg).forEach((i) => { i.value = 0; i.nextElementSibling.textContent = '0°'; }); spin(R); }
  else if (a === 'other' || a === 'add') { S.add = a === 'add'; $('#imp-more', dlg).click(); } else if (a === 'guide') toGuide(); else if (a === 'like') screenB(); else if (a === 'convert') { const q = { g: { q: S.g.q, s: S.g.s, c0: S.g.c0 }, M: S.M, span: S.span }; dlg.close(); Cv.open(q); } else if (a === 'back') { S.making = null; busy(''); screenA(); } else if (a === 'use') use();
  else if (a === 'what') { S.what = v; $$('[data-a=what]', dlg).forEach((x) => x.setAttribute('aria-pressed', String(x === b))); S.stage.show(v); } else if (a === 'look') S.stage.look(v);
  else if (a === 'opt') { const k = b.dataset.k; S.opts[k] = k === 'wings' ? +v : v; S.openQ = k; $$(`[data-k="${k}"]`, dlg).forEach((x) => x.setAttribute('aria-pressed', String(x === b))); make(`[data-k="${k}"][data-v="${v}"]`); }
}
function onInput(e) {
  const i = e.target; if (!S) return;
  if (i.id === 'imp-rng' || i.id === 'imp-span') { const v = +i.value; if (!(v >= SMIN && v <= SMAX)) return; S.span = Math.round(v); S.touched = true; S.res = null; spanUi(i); repose(); S.stage.center(); }
  else if (i.dataset.tilt) { S.tilt[+i.dataset.tilt] = +i.value; i.nextElementSibling.textContent = `${i.value}°`; spin(tilted(), 300); }
}
function onChange(e) {
  const i = e.target; if (!S) return; if (i.id === 'imp-file') { const f = [...i.files]; i.value = ''; if (f.length) read(f); }
  else if (i.id === 'imp-more') { const f = [...i.files], had = S.add ? S.files || [] : []; i.value = ''; if (f.length) read([...had, ...f.filter((x) => !had.some((y) => y.name === x.name && y.size === x.size && y.lastModified === x.lastModified))]); } else if (i.id === 'imp-span') { S.span = clamp(Math.round(+i.value) || S.span, SMIN, SMAX); S.touched = true; spanUi(); repose(); S.stage.center(); sayA(); }
}

// ------------------------------------------------------------------ el aviso al arrastrar un archivo por la página (lo llama importstart.js)
let over = null, off = 0;
export function hint(on) {
  clearTimeout(off); if (!on) { if (over) over.remove(); over = null; return; } off = setTimeout(() => hint(false), 400); if (over) return; css(); over = document.createElement('div'); over.id = 'imp-drop'; over.setAttribute('data-no-i18n', ''); over.setAttribute('translate', 'no');
  over.innerHTML = `<div>${I.cube}<b>${esc(t('drop'))}</b><small>${esc(t('kinds'))}</small></div>`; (dlg && dlg.open ? dlg : $('#gal[open]') || document.body).append(over);
}
/* un cambio de idioma con la ventana o la ficha abiertas */
function relang() {
  waiting();   if (Gd.rec) chip(); if (!S || !dlg || !dlg.open) return;
  if (S.scr === 'pick') pickScreen(S.code); else if (S.scr === 'A') screenA(); else if (S.scr === 'B') screenB(); const n = $('#imp-nose', dlg); if (n) { n.textContent = t('nose'); n.parentElement.setAttribute('aria-label', t('scene')); }
}
async function start() {
  addEventListener('mech3d-lang', relang); const v = P()._view; for (const ev of ['frame', 'pieces', 'explode', 'alt', 'show']) v.on(ev, sync); new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ['class'] }); document.addEventListener('close', () => setTimeout(sync, 80), true);
  try { const r = await db('readonly', (s) => s.get('g')); if (r && r.v === 1 && r.q instanceof Int16Array && r.q.length && r.q.length % 9 === 0 && r.s > 0 && r.c0 && r.pose && good(r.pose) && r.span > 0 && !Gd.rec) { await setGuide(r); Gd.saved = true; } } catch { /* ventana privada: no hay nada guardado */ }
}
window.planeImport = { open, put: async (rec) => { await setGuide(rec); keep(true); }, state: () => ({ open: !!(dlg && dlg.open), scr: S && S.scr, M: S && S.M, span: S && S.span, measuring: !!(S && S.wants), res: S && S.res && { type: S.res.type, like: S.res.like, notes: S.res.notes, frame: S.res.frame }, bad: !!(S && S.bad) }), guide: () => Gd.rec && { on: Gd.rec.on, home: Gd.rec.home, span: Gd.rec.span, op: Gd.rec.op, dx: Gd.rec.dx, dz: Gd.rec.dz, tris: Gd.rec.q.length / 9, saved: Gd.saved, visible: !!(Gd.g3 && Gd.g3.root.visible), lines: Gd.g3 && Gd.g3.lines ? Gd.g3.lines.geometry.attributes.position.count / 2 : 0 }, _: { pack, unpack, poseOf, poseOfBox, matrixOf, edgesOf, extent, rot, mul } };
start().catch((e) => console.warn('importar', e));
