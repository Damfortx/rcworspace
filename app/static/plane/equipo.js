// Taller de aviones RC — EL EQUIPO: dónde queda el centro de gravedad al mover la batería o los servos, y hasta dónde se pueden mover. Sin DOM ni 3D.
// No hace otra cuenta: parte de lo que contesta equilibrio() (B, equilibrio.js) y vuelve a sumar lo mismo con la batería en otro sitio. mm y g; X desde el morro hacia la cola.
import { isOn, isV3 } from './geom.js?v=3';
import { sitio, cerca } from './equilibrio.js?v=1';
import { electronics, typeOf } from './sizing.js?v=3';
import { conMio } from './tengo_mio.js?v=1';
import { electronics3 } from './sizing3.js?v=1';
import { hold } from './bodygeo.js?v=1';
import { bloque, carril, quita, movidos } from './equipo_servos.js?v=1';
export { servosDe, masasServos, cuantosServos, movidos, firmar, caduca } from './equipo_servos.js?v=1';
export { cerca };

export const CAJA = { '3.7g': [20, 8.6, 17], '5g': [18.5, 8.5, 16], '9g': [23, 12.5, 22.5], '9g_metal': [23, 12.5, 22.5], '12g': [23.2, 12.6, 25.5], '17g': [29, 13, 30], std: [40, 20, 38], '8mm': [23.5, 8, 16.8] };       // (data/servos.json)
/* B con lo que la persona está probando: la otra batería que ya propone equilibrio() */
export const probando = (d, B, kind) => {
  const a = B && B.otra && movidos(d, kind).alt === B.otra.mAh ? B.otra : null; if (!a) return B;
  const nb = B.E.nb || 1, M = B.M - nb * B.E.batt.g + nb * a.g; return { ...B, E: { ...B.E, batt: a }, ballast: 0, aft: 0, ok: true, xBest: a.x, M, cgGot: (B.parts.reduce((v, [g, x]) => v + g * x, 0) + nb * a.g * a.x) / M, alt: a };
};
/* balsa: el servidor sólo dice lo que pesa la batería; su tamaño y sus mAh, de la misma cuenta que «Electrónica» (sin él se dejaba poner una larga donde no cabe) */
export function conMedidas(d, B) {
  if (!B.wood || B.E.batt.len) return B; const a = d.assist || {}, T = conMio(typeOf(a.type), { ...a, mio: undefined }), q = (a.mio || {}).b; if (!T) return B;
  const M = +d.mass.target_g, b = +d.wing.span, E = Array.isArray(q) && q.length > 5 ? { batt: { cells: q[0], mAh: q[1], g: q[2], w: q[3], h: q[4], len: q[5] } } : isV3(d) ? electronics3(T, M, b, d) : electronics(T, M, b); return Math.abs(E.batt.g - B.E.batt.g) < 0.6 ? { ...B, E: { ...B.E, batt: E.batt } } : B;
}
/* → {cg(x), x(cg), M, lead}: el CG con la batería en x, con su plomo puesto. S, dx = los servos sueltos y cuánto se corren mientras se arrastran */
export function cuenta(B, S = [], dx = 0) {
  let m = 0, q = 0; for (const [g, x] of B.parts) { m += g; q += g * x; } for (const s of S) if (s.libre) q += s.g * dx;
  const lead = B.wood ? 0 : B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0; m += lead; q += lead * B.leadX;
  const b = (B.E.nb || 1) * B.E.batt.g; return { cg: (x) => (q + b * x) / (m + b), x: (cg) => (cg * (m + b) - q) / b, M: m + b, lead };
}
/* {lvl: 'ok'|'atras'|'adelante', mm} respecto a la zona buena (0,3 mm: lo que cambia el medio gramo de plomo que no se pide) */
export const juzga = (B, cg) => (cg > B.cgMax + 0.3 ? { lvl: 'atras', mm: cg - B.cgMax } : cg < B.cgMin - 0.3 ? { lvl: 'adelante', mm: B.cgMin - cg } : { lvl: 'ok', mm: 0 });
const pared = (d, o) => (o.foam ? +o.wall || 5 : +d.fuselage.wall || 0.8);
/* dónde cabe la batería, sin encimarse con los servos: [[adelante, atrás]…] de su centro */
export function tramos(d, B, o) {
  if (B.wood) { const e = Math.max(0, ((B.E.batt.len || 70) - 70) / 2); return [[Math.min(B.bmin + e, B.xBest), Math.max(B.bmax - e, B.xBest)]]; }       // (balsaui.js da el sitio de una de 70 mm)
  if (B.fw || !isOn(d, 'fuselage')) return [[B.bmin, B.bmax]];
  const Z = hold(d, () => sitio(d, B.E.batt, pared(d, o), o.getAf)), O = B.sv ? [[B.sv.x - B.sv.a, B.sv.x + B.sv.b]] : (o.puestos || []), R = quita(Z, O, B.E.batt.len || 0); return R.length ? R : Z.length ? Z : [[B.bmin, B.bmax]];
}
/* hasta dónde se corren los servos del fuselaje (los dos juntos; X de su centro), sin encimarse con la batería, que está en o.xb. [] = no se mueven */
export function tramosServos(d, S, o) {
  const v = o.B && o.B.sv; if (!v || !S.some((s) => s.libre)) return [];
  const s = hold(d, () => bloque(d, o.foam)), L = o.B.E.batt.len || 70, xb = o.xb ?? o.B.xBest; let Z = hold(d, () => carril(s, sitio(d, s, pared(d, o), o.getAf)));
  Z = quita(Z, [[xb - L / 2 - s.b, xb + L / 2 + s.a]]); if (!Z.some(([a, b]) => v.x >= a - 0.01 && v.x <= b + 0.01)) Z.push([v.x, v.x]); return Z.sort((a, b) => a[0] - b[0]);
}
/* un paso de teclado: al llegar al borde de un tramo salta al siguiente (así se pasa al otro lado de los servos o del ala) */
export function paso(T, x, dx) { const v = cerca(T, x + dx); if (Math.abs(v - x) > 0.01 && (v - x) * dx > 0) return v; const L = dx > 0 ? T.filter(([a]) => a > x + 0.01).map(([a]) => a) : T.filter(([, b]) => b < x - 0.01).map(([, b]) => b); return L.length ? (dx > 0 ? Math.min(...L) : Math.max(...L)) : x; }
