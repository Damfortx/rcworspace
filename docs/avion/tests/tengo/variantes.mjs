// Los cambios que «Lo que ya tengo» puede proponer en cada avión. Cada variante es un avión entero, calculado de verdad (gen_variantes.mjs), no una suma de ahorros.
//   g sin tren · c sin cabina ni carenado · f cuerpo más ligero · n ala más estrecha (15 % menos de cuerda) · e* otros motores (et dos hélices, e1 una hélice delante)
// Cuerpo: el más ligero del catálogo en el que caben la batería y el equilibrio sin plomo de más y que no le quita el aire al avión (los cazas no llevan cuerpo de velero, los reactores siguen siendo reactores,
// los de doble viga y dos cuerpos lo son por eso, y el de carga sigue teniendo bodega). Cola: probada en los 38 y no ahorra ni un 2 %: no se propone.
export const CUERPO = { trainer: 'glider', trainer_low: 'glider', stol: 'glider', bush: 'old_glider', biplane: 'glider', bipe_aero: 'glider', triplane: 'glider', parasol: 'old_glider', gull: 'glider', golden_racer: 'sport', glider: 'glider', motoglider: 'glider', sport: 'glider', warbird: 'sport', warbird_gull: 'sport', pylon: 'glider', canard: 'glider', tandem: 'glider', twin: 'glider', cargo: 'classic', amphibian: 'flying_boat', floatplane: 'old_glider', twin_body: 'glider', delta_edf: 'tube_jet', jet_twin_tail: 'tube_jet' };
// el delta y el caza de dos derivas, con hélice delante, piden de golpe hasta 140 g de plomo en la cola que la tabla no ve venir: se quedan con su turbina (y de pariente, el delta con hélice)
export const ESTRECHA = 0.85, MOTOR = { twin: ['e1'], cargo: ['et', 'e1'], airliner: ['et', 'e1'], jet_edf: ['e1'] }, VALE = { et: 'twin', e1: 'nose' };
// ala estrecha: en un velero pequeño el larguero ya no cabe en la punta, y con dos cuerpos el centro tiene que ser recto
const SIN_N = ['glider', 'motoglider', 'twin_body'], MENOR = { glider: 850, motoglider: 700, delta_prop: 530, twin_body: 1000 };      // y hasta dónde se encogen, por lo mismo: sin avisos nuevos del taller (avisos.mjs)
const QUITA = ['taildragger', 'tricycle', 'skid'];      // el casco y los flotadores no se quitan: son el avión
/* → [[letras, receta]…] de un tipo (T, de types.json), de menos a más */
export function variantes(T) {
  if (T.kind === 'flying_wing') return [['p', []]];
  const g = QUITA.includes(T.gear) ? [{ k: 'gear', v: 'none', a: T.gear }] : [], c = [...(T.canopy && T.canopy !== 'none' ? [{ k: 'canopy', v: 'none', a: T.canopy }] : []), ...(T.cowl && T.cowl !== 'none' ? [{ k: 'cowl', v: 'none', a: T.cowl }] : [])], f = CUERPO[T.id] ? [{ k: 'fuselage', v: CUERPO[T.id], a: T.fuselage }] : [], n = T.wing_shape === 'delta' || SIN_N.includes(T.id) ? [] : [{ k: 'chord', v: ESTRECHA, a: 1 }];
  // en el tubo, con hélice delante, la batería cae delante o detrás del ala según el tamaño exacto y el plomo no se puede prometer: esa mezcla no se ofrece
  const X = { g, c, f, n }, L = [], ya = new Set(), pon = (s, e) => { let z = '', r = e ? [{ k: 'engines', v: VALE[e], a: T.engines }] : []; for (const q of s) if (X[q] && X[q].length) { z += q; r = [...r, ...X[q]]; } const id = (e || '') + (z || (e ? '' : 'p')); if (!ya.has(id)) { ya.add(id); L.push([id, r]); } };
  for (const s of ['', 'g', 'gc', 'f', 'gcf', 'n', 'gcn', 'gcfn']) pon(s); for (const e of MOTOR[T.id] || []) for (const s of CUERPO[T.id] === 'tube_jet' ? ['', 'gc'] : ['', 'gc', 'gcf', 'gcfn']) pon(s, e); return L;
}
/* tamaños: hasta un cuarto menos que el menor de la galería, y sin pasar del normal */
export const tallas = (T) => { const { min, def } = T.span, lo = Math.min(min, MENOR[T.id] || Math.max(450, Math.round(0.75 * min / 10) * 10)); return [...new Set([lo, ...(min - lo > 80 ? [Math.round((lo + min) / 20) * 10] : []), min, Math.round((min + def) / 20) * 10, def])]; };
