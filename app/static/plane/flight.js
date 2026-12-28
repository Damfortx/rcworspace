// Taller de aviones RC — «Datos de vuelo» de un avión con fuselaje (contrato v3 §6.6 y §6.7): CG, punto neutro, margen, velocidad mínima, cargas,
// colas y hélice, con el dibujo en planta (CG, NP y cuerda media de cada superficie) y los avisos con «Arreglar». Los números salen de stats().
import { kindLabel, checks, isOn, isVTail, isV3 } from './geom.js?v=3';
import { silhouette } from './bodygeo.js?v=1';
import { finNeed } from './aero.js?v=1';
import { esc, fmt } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { decir, pesoVuelo } from './equilibrio.js?v=1';

/* Una fila: punto de color, nombre y valor. Qué es y cómo va, en la ayuda del nombre; si va mal (amarillo o rojo), qué pasa se lee debajo sin tener que buscarlo. */
export const datum = (dot, label, value, desc = '', what = '') => {
  const bad = dot === 'y' || dot === 'r', say = { g: 'Bien', y: 'Regular', r: 'Mal' }[dot];
  return `<div class="dt"><i class="dot ${dot}"${say ? ` role="img" aria-label="${say}"` : ''}></i><button type="button" class="u-lab"${tip(`${what} ${bad ? '' : desc}`)}>${label}</button><b>${value}</b>${bad && desc ? `<div class="sd">${desc}</div>` : ''}</div>`;
};
const card = (dot, label, value, desc, what = '') => ({ dot, html: datum(dot, label, value, desc, what) });
const inR = (v, a, b, t) => (v >= a && v <= b ? 'g' : v >= a * (1 - t) && v <= b * (1 + t) ? 'y' : 'r');

/* Planta con marcas. Unidades del dibujo = mm; el morro queda arriba. */
export function planMarks(d, getAf, st) {
  let V; try { V = silhouette(d, getAf).top; } catch { return ''; }
  const [x0, y0, w, h] = V.vb.split(' ').map(Number), u = Math.max(w, h) / 100, L = [], cap = (t, y, cls, side) => `<text class="fl-${cls}" x="${(x0 + w * (side < 0 ? 0.02 : 0.98)).toFixed(1)}" y="${(y + 1.3 * u).toFixed(1)}" text-anchor="${side < 0 ? 'start' : 'end'}" font-size="${(4.6 * u).toFixed(1)}">${t}</text>`;
  L.push(...V.parts.filter((q) => q.k !== 'prop').map((q) => `<path class="fl-p ${q.k}" d="${q.d}"/>`));
  for (const s of st.surfaces || []) for (const sg of [1, -1]) L.push(`<line class="fl-mac" x1="${(sg * s.y).toFixed(1)}" x2="${(sg * s.y).toFixed(1)}" y1="${s.x_le.toFixed(1)}" y2="${(s.x_le + s.MAC).toFixed(1)}" stroke-width="${(1.1 * u).toFixed(1)}"><title>${esc(kindLabel(d, s.kind))}: cuerda media ${fmt(s.MAC)} mm</title></line>`);
  L.push(`<rect class="fl-band" x="${(x0 + 0.2 * w).toFixed(1)}" width="${(0.6 * w).toFixed(1)}" y="${st.cg_min.toFixed(1)}" height="${Math.max(0.5 * u, st.cg_max - st.cg_min).toFixed(1)}"/>`);
  L.push(`<line class="fl-l cg" x1="${x0 + 0.2 * w}" x2="${x0 + 0.8 * w}" y1="${st.cg_x.toFixed(1)}" y2="${st.cg_x.toFixed(1)}" stroke-width="${(0.7 * u).toFixed(1)}"/>`);
  if (st.np_x != null) L.push(`<line class="fl-l np" x1="${x0 + 0.2 * w}" x2="${x0 + 0.8 * w}" y1="${st.np_x.toFixed(1)}" y2="${st.np_x.toFixed(1)}" stroke-width="${(0.7 * u).toFixed(1)}" stroke-dasharray="${(2.4 * u).toFixed(1)} ${(1.6 * u).toFixed(1)}"/>`);
  const near = st.np_x != null && Math.abs(st.np_x - st.cg_x) < 5 * u;
  L.push(cap('CG', st.cg_x - (near ? 0.6 * u : 0), 'cg', -1)); if (st.np_x != null) L.push(cap('NP', st.np_x + (near ? 0.6 * u : 0), 'np', 1));
  return `<figure class="flplan"><svg viewBox="${V.vb}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Avión desde arriba con el centro de gravedad y el punto neutro">${L.join('')}</svg>
    <figcaption><span><i class="cg"></i>CG</span><span><i class="np"></i>Punto neutro</span><span><i class="mac"></i>Cuerda media</span></figcaption></figure>`;
}

/* o = {st, pieces, real, getAf, type (fila de types.json o null), balance (balance3 o null), needSplit} */
export function flightHtml(d, o) {
  const { st, pieces, real, getAf, type: T } = o, w = d.wing, main = [], more = [], put = (c, first) => (first || c.dot === 'y' || c.dot === 'r' ? main : more).push(c.html);            // (lo que va mal, arriba)
  const v3 = isV3(d), lo = st.cg_min - +w.x, hi = st.cg_max - +w.x;
  let html = `<div class="cgcard"><div class="cgt"><button type="button" class="u-lab"${tip('Centro de gravedad: donde el avión queda recto al sujetarlo con dos dedos bajo el ala. Si está muy atrás, es difícil de volar.')}>CG (punto de equilibrio)</button></div><div class="cgv">${fmt(st.cg_x)} mm <small>desde el morro</small></div>
    <div class="sd">${fmt(Math.abs(st.cg_from_le))} mm ${st.cg_from_le >= 0 ? 'detrás' : 'delante'} del borde de ataque${v3 && (st.surfaces || []).length > 2 ? ' del ala principal' : ''}, en la raíz (${fmt(lo)}–${fmt(hi)})</div>`;
  const B = o.balance;
  if (B) {                                                         // el plomo lo dice la tarjeta de equilibrio; aquí sale si está apagada (equipo3d.js). La cuenta entera, en la ayuda
    const s = decir(B), b = s.breve, visor = !!(globalThis.document && document.querySelector('#view.eq-on'));
    html += b.bateria ? `<div class="sd"><button type="button" class="u-lab"${tip(s.text)}>${b.bateria}</button></div>` : b.plomo ? '' : `<div class="sd ${s.lvl === 'warn' ? 'wy' : ''}">${b.texto}</div>`; if (b.plomo) html += `<div class="sd wy" data-sin-tarjeta${visor ? ' hidden' : ''}>${b.plomo}</div>`;
  }
  html += '</div>' + planMarks(d, getAf, st);
  if (st.static_margin != null) {
    const [a, b] = st.sm_range || [0.08, 0.18], m = st.static_margin, dt = m <= 0 ? 'r' : m < a - 0.005 ? 'y' : m > b + 0.06 ? 'y' : 'g';
    put(card(dt, 'Estabilidad', `${fmt(m * 100)} %`, `${m <= 0 ? 'Inestable: el CG está detrás del punto neutro.' : dt === 'y' && m < a ? 'Muy sensible: para pilotos expertos.' : dt === 'y' ? 'Muy estable: algo pesado de morro.' : 'Bien: si lo sueltas, vuelve solo.'} <span class="muted">(${fmt(a * 100)}–${fmt(b * 100)} %)</span>`, 'Margen estático: distancia del equilibrio al punto neutro. Más = más estable; menos = más sensible.'), true);
  }
  if (st.stall_kmh) put(card(st.stall_kmh < 32 ? 'g' : st.stall_kmh < 45 ? 'g' : 'y', 'Velocidad mínima', `≈ ${fmt(st.stall_kmh)} km/h`, st.stall_kmh < 27 ? 'Muy lento: aterriza casi andando.' : st.stall_kmh < 36 ? 'Tranquilo: cómodo para aterrizar.' : st.stall_kmh < 45 ? 'Entra ligero a la pista: necesita algo de sitio.' : 'Aterriza rápido: necesita pista larga.', 'Por debajo de esta velocidad el ala deja de sostener el avión (entra en pérdida).'), true);
  const L = st.loading, cb = st.cubic_loading, want = T && T.load ? T.load : 0, ld = L <= 60 || (want && L <= want * 1.5) ? 'g' : L <= 85 ? 'y' : 'r';
  put(card(ld, 'Carga alar', `${fmt(L, 1)} g/dm²`, `${L < 30 ? 'Ligera: vuelo lento.' : L <= 60 ? 'Buena para un avión de este tamaño.' : ld === 'g' ? 'Alta, pero normal en este tipo de avión: vuela rápido.' : L <= 85 ? 'Alta: vuela rápido.' : 'Muy alta: aligera el avión o agranda el ala.'}`, 'Peso total dividido por la superficie de las alas.'));
  if (cb) put(card('b', 'Carga cúbica', `${fmt(cb, 1)} g/dm³`, cb <= 7 ? 'Flota como un planeador.' : cb <= 10 ? 'Fácil de volar.' : cb <= 14 ? 'Ágil: pide atención.' : 'Rápido y exigente, como los cazas y reactores.', 'Compara aviones de distinto tamaño: hasta 7 flota, 10 es un entrenador, más de 14 es un caza.'));
  const A = st.AR; put(card(A < 1.6 || A > 18 ? 'y' : 'b', 'Alargamiento', fmt(A, 1), A < 3 ? 'Ala corta y ancha: resistente y ágil.' : A < 5 ? 'Ágil, gasta un poco más.' : A <= 8.5 ? 'Equilibrado.' : A <= 18 ? 'De planeador: planea muy bien.' : 'Muy larga: usa largueros fuertes.', 'Lo largo y fino que es el ala. Alto = planea mejor; bajo = más ágil.'));
  put(card('b', 'Superficie de alas', `${fmt(st.s_total_dm2 || st.S_dm2, 2)} dm²`));
  put(card('b', 'Cuerda media', `${fmt(st.MAC)} mm`, '', 'MAC: el ancho promedio del ala. El equilibrio se mide en % de ella; 25–33 % es lo seguro.'));
  if (st.Vh != null && st.Sh_mm2) { const t = (T && T.Vh) || 0.5, dt = inR(st.Vh, Math.min(0.35, 0.8 * t), Math.max(0.6, 1.25 * t), 0.2); put(card(dt, isVTail(d) ? 'Cola en V: cabeceo' : 'Cola horizontal', fmt(st.Vh, 2), dt === 'g' ? 'Bien: estabiliza el cabeceo.' : st.Vh < 0.4 ? 'Poca cola: agrándala o llévala más atrás.' : 'Mucha cola: estable, pero pesa y responde lento.', 'Volumen de cola: su tamaño por su distancia al ala. Si es pequeño, el avión no es estable.')); }
  else if (st.vc != null) { const dt = inR(st.vc, 0.2, 0.6, 0.2); put(card(dt, 'Canard', fmt(st.vc, 2), dt === 'g' ? 'Bien: levanta el morro y entra en pérdida antes que el ala.' : 'Fuera de lo normal (0,2–0,6).', 'Volumen de la alita delantera.')); }
  else if (st.layout === 'conventional') put(card('r', 'Cola horizontal', 'sin cola', 'Sin cola horizontal el avión no es estable.'));
  if (st.Vv != null) { const t = finNeed(d, (T && T.Vv) || 0.035, st), dt = inR(st.Vv, Math.min(0.02, 0.8 * t), Math.max(0.05, 1.25 * t), 0.25); put(card(dt, isVTail(d) ? 'Cola en V: dirección' : isOn(d, 'vtail') ? kindLabel(d, 'vtail') : 'Deriva', fmt(st.Vv, 3), dt === 'g' ? 'Bien: mantiene el morro recto.' : st.Vv < 0.03 ? 'Poca deriva: «culeará». Agrándala o llévala atrás.' : 'Mucha deriva: vuela bien, pero pesa más.')); }
  else put(card('y', 'Deriva', 'sin deriva', 'Sin deriva el avión puede girar sin control.'));
  if (st.prop_clearance != null) { const c = st.prop_clearance; put(card(c >= 20 ? 'g' : c >= 8 ? 'y' : 'r', 'Hélice al suelo', `${fmt(c)} mm`, c >= 20 ? 'Bien: no toca al despegar.' : 'Muy justa: alarga el tren o usa una hélice más pequeña.')); }
  const all = pesoVuelo(B), pg = B && B.src === 'est' ? B.made : pieces.reduce((a, p) => a + (+p.mass_g || 0), 0), tgt = +d.mass.target_g || 1, r = pg / tgt, fits = all ? all <= tgt * 1.2 : r <= 0.75;
  put(card(fits ? 'g' : r <= 0.8 ? 'y' : 'r', 'Peso de las piezas', `${real ? '' : '≈ '}${fmt(pg)} g`, fits && all ? `Con motor, batería, servos y receptor, listo para volar: unos ${fmt(all)} g.` : fits ? `De los ${fmt(tgt)} g en vuelo quedan ${fmt(tgt - pg)} g para motor, batería, servos y receptor.` : `Con el equipo pasa de ${fmt(tgt)} g: aligera las piezas o sube el peso objetivo.`), true);
  const bad = pieces.filter((p) => !(p.fits_bed ?? p.fits)).length, sp = pieces.filter((p) => p.split > 1).length;
  put(card(bad ? 'r' : 'g', 'Piezas para imprimir', `${pieces.length}`, bad ? `${bad} no ${bad === 1 ? 'cabe' : 'caben'} en tu impresora (en rojo en «Cortes»).` : sp ? `Todas caben; ${sp} se ${sp === 1 ? 'parte' : 'parten'} en dos o más al generar las piezas.` : `Todas caben en ${d.print.bed.join(' × ')} mm.`), true);
  html += `<div class="dts">${main.join('')}${more.join('')}</div>`;
  const ws = checks(d, getAf, []).filter((c) => !(o.quiet && o.quiet(c)));
  if (ws.length) html += `<div class="avs">${ws.map((c) => `<div class="u-av ${c.lvl === 'warn' ? '' : 'info'}">${ic(c.lvl === 'warn' ? 'aviso' : 'info')}<div>${esc(c.msg)}${c.fix ? `<br><button type="button" class="u-b u-l fixb" data-act="fix" data-fix="${esc(JSON.stringify(c.fix))}">Arreglar: ${esc(c.fix.label.toLowerCase())}</button>` : ''}</div></div>`).join('')}</div>`;
  else if (v3) html += `<p class="u-ok">${ic('listo', 's')} Todo encaja</p>`;
  return `${html}<p class="u-leg">Estimado. Comprueba el CG antes de volar.</p>`;
}
