// Taller de aviones RC — BALSA, biplanos: ¿es un biplano? ¿se puede hacer por su forma? Las mismas reglas que mech3d/balsa_bi.py (`on` y `shape`): si cambian allí, aquí también.
// Lo usa balsaui.js (shapeSupport). La resistencia de la madera la dice el cálculo, no esto.
import { surf, chordAt, xleAt, tipLen, tipOf, shapeOf, isOn, dihKinks, fuseDims, sectionPoint, D2R } from './geom.js?v=3';

const B = { clear: 28, gap: [0.6, 1.8], stagger: 0.55, span2: [650, 1650], tilt: 3 };       // = balsa_bi.B

/* dos alas, la segunda encima (ni parasol ni triplano) */
export const isBi = (d) => isOn(d, 'wing2') && !isOn(d, 'wing3') && ((d.wing2 && d.wing2.role) || 'upper') === 'upper';

/* el ala de arriba, por envergadura: −1 pequeña, 0 bien, 1 grande (código «span», como la de abajo) */
export const biWide = (d) => (+d.wing2.span < B.span2[0] ? -1 : +d.wing2.span > B.span2[1] ? 1 : 0);

/* códigos de lo que no deja hacerlo, del ala de arriba y de cómo están puestas las dos. R = reglas de data/balsa.json */
export function biShape(d, getAf, R) {
  const why = [], w = d.wing2, S = surf(d, 'wing2'), L = surf(d, 'wing'), shape = shapeOf(w), dih = +w.dihedral || 0;
  if (!R.shapes.includes(shape)) why.push('shape');
  if (dihKinks(d, 'wing2').length) why.push('breaks');
  if (dih < R.dihedral[0] || dih > R.dihedral[1]) why.push('dihedral');
  const Le = S.L - (tipOf(w) === 'round' ? tipLen(w, S.L) : 0), at = (y, f) => xleAt(S, y / S.L) + f * chordAt(S, y / S.L), a = at(0, R.spar_at), b = at(Le, R.spar_at);
  if (Math.abs(Math.atan2(b - a, Le / Math.cos(dih * D2R))) / D2R >= R.sweep_max) why.push('sweep');
  else if (!why.includes('shape')) for (let k = 0; k <= 24; k++) { const y = Le * k / 24, f = (a + (b - a) * k / 24 - xleAt(S, y / S.L)) / chordAt(S, y / S.L); if (f < R.spar_band[0] - 1e-6 || f > R.spar_band[1] + 1e-6) { why.push('shape'); break; } }
  // sitio entre el techo y el ala, separación y decalaje
  let under = 1e9, top = -1e9;
  for (let k = 0; k < 15; k++) { const u = 0.05 + 0.9 * k / 14, q = fuseDims(d, S.x + u * S.cr); under = Math.min(under, sectionPoint(d, 'wing2', 1e-6, u, 'lo', getAf)[2]); top = Math.max(top, q.zc + q.b); }
  const c = S.cr, gap = (+w.z - +d.wing.z) / c;
  if (under - top < B.clear || gap < B.gap[0] || gap > B.gap[1] || Math.abs(S.x + S.cr / 2 - L.x - L.cr / 2) > B.stagger * c || S.x < 40) why.push('stack');
  if (Math.max(Math.abs(+w.incidence || 0), Math.abs(+d.wing.incidence || 0)) > B.tilt) why.push('tilt');
  return why;
}
