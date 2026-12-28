// Taller de aviones RC — «La fuerza del ala», en vivo: qué le pasa al avión a ESTA velocidad y qué tendería a hacer. Sin DOM ni three.js (se prueba en node:
// docs/avion/tests/test_fuerza_vivo.mjs). Todo sale de la cuenta (fuerza_calc.js): qué trozo llega antes a su límite, el ángulo, cuánto usa y la velocidad mínima.
// Pasado el límite la cuenta deja de valer: lo que se mueve entonces es la TENDENCIA conocida de cada reparto, en pequeño; no una cuenta de cómo cae.
const D = 180 / Math.PI, clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a), 0, 1); return k * k * (3 - 2 * k); };
export const COMODA = 1.4, RAPIDA = 2, HOLGURA = 1.3;                   // en veces la velocidad mínima; por debajo de 1,3 se va justo (la regla de siempre para aterrizar)

/* quién suelta primero y cómo: punta | todo | centro | media (un ala o varias iguales) · delante | detras (canard y tándem) · nose (delta: no se sabe) */
export function primero(m, zones) {
  if (m.delta) return { como: 'nose', id: 'wing' };
  const L = zones.filter((z) => z.lift), f = L.reduce((a, z) => (z.top > a.top ? z : a), L[0]), [a, b, c] = f.z, mx = f.top, solo = L.length === 1;
  if (m.layout === 'canard') return { como: f.id !== 'wing' ? 'delante' : 'detras', id: f.id, solo };
  if (m.layout === 'tandem') return { como: f.id === 'wing' ? 'delante' : 'detras', id: f.id, solo };
  return { como: c >= 0.985 * mx ? (Math.max(a, b) >= 0.985 * mx ? 'todo' : 'punta') : b > a * 1.005 ? 'media' : 'centro', id: f.id, solo };
}
// cuánto ha soltado un trozo que pide u veces lo que puede dar (0 = pegado, 1 = suelto) y la fuerza que le queda, para dibujarla
export const suelto = (u) => smooth(1, 1.1, u);
export const queda = (u) => (u > 1 ? (1 - 0.4 * suelto(u)) / u : 1);
// qué parte de la fuerza que pide la cuenta se dibuja en el trozo q. En delta no se sabe cuál suelta: toda el ala por igual, y menos cuanto más lento (V²)
export const dibuja = (m, w, q) => (!w.cae || m.surfs[q.si].lift === false ? 1 : m.delta ? w.r * w.r : queda(q.u));

/* f = flight(V) · fs = flight(vs) · → {k: qué frase, lvl, a: ángulo del ala (°), usa: 0..1, r: V/mínima, roto: parte del ala que ya soltó, pose: {pitch, roll, sink}, viento} (grados; sink en envergaduras) */
export function vivo(m, first, f, fs, vs, B) {
  const r = f.V / vs, cae = r < 0.997, a = f.a * D, as = fs.a * D; let S = 0, R = 0;
  if (cae && !m.delta) f.strips.forEach((q, i) => { if (m.surfs[q.si].lift === false) return; const s = q.c * B.strips[i].w; S += s; R += s * suelto(q.u); });
  const roto = S ? R / S : 0, g = cae ? smooth(0, 0.1, 1 - r) : 0, o = { r, a: a + (m.inc || 0), usa: f.top, roto, g, cae, como: first.como, id: first.id };
  o.k = !cae ? (r >= 1.85 ? 'rapido' : r >= HOLGURA ? 'comodo' : r >= 1.1 ? 'justo' : 'borde') : first.como === 'nose' ? 'nose' : roto > 0.8 && !['delante', 'detras'].includes(first.como) ? 'casi' : first.como;
  o.lvl = !cae ? (r >= HOLGURA ? 'g' : 'y') : 'r';
  // postura: en vuelo, el ángulo de verdad; pasado el límite se queda en el del límite y desde ahí hace lo que tendería a hacer
  const T = { centro: [-12, 0, 0.035], media: [-12, 0, 0.035], todo: [-12, 13, 0.035], punta: [-6, 24, 0.03], delante: [-10, 0, 0.025], detras: [12, 0, 0.04], nose: [0, 0, 0.055] }[first.como];
  const base = cae ? as : a, fin = first.como === 'detras' ? as + T[0] : first.como === 'nose' ? as : T[0];
  o.pose = { pitch: base + (fin - base) * g, roll: T[1] * g, sink: T[2] * g };
  o.viento = cae ? as + 3 * g : a;                                      // de dónde le llega el aire al ala: al hundirse, desde abajo
  o.limite = as;
  return o;
}

// ------------------------------------------------------------------ «Ángulo de ataque»: el avión puesto a un ángulo y a una velocidad, aunque no sea vuelo recto
// (C = fuerza_calc.js, que se pasa de fuera: este archivo no importa nada). `a` = ángulo del AVIÓN en rad; el del ala, en grados, = a·D + m.inc
export const A0 = -5, A1 = 25;                                          // lo que recorre el deslizador (grados del ala); si el máximo cae cerca de 25°, llega más allá (tope)
/* el timón que aguanta el morro quieto a ese ángulo (como trim() de fuerza_calc.js, que lo busca para una velocidad): no más de 25° */
export function timon(B, a) { const M = B.L.map((l, i) => B.xcg * l - B.X[i]); return !B.hasD || Math.abs(M[2]) < 1e-12 ? 0 : clamp(-(M[0] + Math.tan(a) * M[1]) / M[2], -25 / D, 25 / D); }
export const puesto = (C, m, B, V, a) => C.alfa(B, V, a, timon(B, a), m.extra);
/* La recta CL = CLα·(α − α₀) y la curva entera, con el timón que toca en cada ángulo. V se redondea al 3 % (la curva casi no cambia y así se guarda) */
const guardadas = new WeakMap(), de = (B) => { let G = guardadas.get(B); if (!G) guardadas.set(B, G = new Map()); return G; }, paso = (V) => Math.round(Math.log(V) / Math.log(1.03));
export function curva(C, m, B, V) { const G = de(B), n = paso(V); if (!G.has(n)) for (const _ of haz(C, m, B, n)); return G.get(n); }
// Al mover la velocidad con el dedo, una curva entera por paso (20 ms en un triplano; 120 en un teléfono) daba tirones: se calculan unas pocas (cada 5 pasos, un 16 %) y entre dos se mezcla.
const SALTO = 5, mezcla = (a, b, k) => { const x = (p, q) => (p == null || q == null ? null : p + (q - p) * k); return { V: x(a.V, b.V), pts: a.pts.map((p, i) => [p[0], x(p[1], b.pts[i][1]), x(p[2], b.pts[i][2])]), cla: x(a.cla, b.cla), a0: x(a.a0, b.a0), aMax: x(a.aMax, b.aMax), CLmax: x(a.CLmax, b.CLmax), N1: x(a.N1, b.N1) }; };
/* la curva a esa velocidad sin calcular nada: la exacta, la mezcla de sus dos vecinas o null si aún no están (adelanta) */
export function curvaYa(B, V) { const G = de(B), n = paso(V), i = Math.floor(n / SALTO) * SALTO, a = G.get(i), b = G.get(i + SALTO); if (G.has(n)) return G.get(n); if (!a || !b) return null; const o = mezcla(a, b, (n - i) / SALTO); G.set(n, o); return o; }
/* calcula a ratos las que hacen falta entre lo y hi, primero las de al lado de V. Devuelve sigue(ms): trabaja ese rato y dice si queda algo */
export function adelanta(C, m, B, lo, hi, V) {
  const G = de(B), L = [], c = Math.log(V) / Math.log(1.03); for (let i = Math.floor(paso(lo) / SALTO) * SALTO; i < paso(hi) + SALTO; i += SALTO) if (!G.has(i)) L.push(i); L.sort((a, b) => Math.abs(a - c) - Math.abs(b - c));
  let g = null; return (ms) => { const t = performance.now(); while (performance.now() - t < ms) { if (!g) { if (!L.length) return false; g = haz(C, m, B, L.shift()); } if (g.next().done) g = null; } return true; };
}
function* haz(C, m, B, n) {
  const v = 1.03 ** n, G = de(B);
  const inc = (m.inc || 0) / D, at = (g) => puesto(C, m, B, v, g / D - inc), pts = [], fin = m.delta ? 15 : 30;
  for (let g = A0 - 1; g <= fin; g++) { const f = at(g); pts.push([g, f.CL, f.CD]); yield; }
  // parte recta: la de la red (seno del ángulo ≈ ángulo), por grado
  const x = at(0), y = at(4), cla = (y.CL - x.CL) / 4, o = { V: v, pts, cla, a0: -x.CL / cla, aMax: null, CLmax: null };
  if (!m.delta) {
    let i = 1; while (i < pts.length - 1 && !(pts[i][0] > o.a0 && pts[i][1] >= pts[i - 1][1] && pts[i][1] > pts[i + 1][1])) i++;
    let lo = pts[i - 1][0], hi = pts[Math.min(i + 1, pts.length - 1)][0]; for (let k = 0; k < 11; k++) { const p = lo + (hi - lo) * 0.382, q = lo + (hi - lo) * 0.618; if (at(p).CL < at(q).CL) lo = p; else hi = q; yield; }
    const t = at((lo + hi) / 2); o.aMax = (lo + hi) / 2; o.CLmax = t.CL; o.N1 = Math.max(...t.strips.map((s) => Math.abs(s.N))) / (v * v);
  } else o.N1 = Math.max(...at(fin).strips.map((s) => Math.abs(s.N))) / (v * v);
  G.set(n, o);
}
export const finAng = (m, C) => (m.delta ? 15 : clamp(Math.ceil(C.aMax) + 5, A1, 30));
/* qué se dice: k = 'menos' (empuja hacia abajo) | 'falta' | 'justo' | 'sube' · tope = 'antes' | 'max' | 'pasado' | null (delta) · roto: parte del ala que ya soltó */
export function angulo(m, B, f, C, kg, vs) {
  const g = f.a * D + (m.inc || 0), W = kg * 9.81, r = f.L / W; let S = 0, R = 0;
  f.strips.forEach((q, i) => { if (m.surfs[q.si].lift === false) return; const s = q.c * B.strips[i].w; S += s; R += s * smooth(0.56, 0.72, q.sep); });
  const tope = C.aMax == null ? null : g > C.aMax + 0.6 ? 'pasado' : g > C.aMax - 0.6 ? 'max' : 'antes', roto = R / S, k = f.L < 0 ? 'menos' : r < 0.97 ? 'falta' : r > 1.03 ? 'sube' : 'justo';
  return { modo: 'ang', a: g, k, tope, roto, r: f.V / vs, peso: r, lvl: tope === 'pasado' || k === 'menos' ? 'r' : tope === 'max' || k === 'falta' || (C.CLmax && f.CL > 0.94 * C.CLmax) ? 'y' : 'g', cae: false, g: 0, usa: C.CLmax ? clamp(f.CL / C.CLmax, 0, 1) : 0, id: 'wing', como: '', pose: { pitch: f.a * D, roll: 0, sink: 0 }, viento: f.a * D, llega: C.CLmax == null ? null : C.CLmax * 0.5 * 1.225 * f.V * f.V * f.Sref / W };
}
