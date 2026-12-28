// Taller de aviones RC — del diseño a la red de «Ver la fuerza del ala» (fuerza_calc.js). Sin DOM ni three.js. Las alas y la cola salen de geom.js,
// las mismas que se ven y se imprimen. getAf(id) = perfil remuestreado {xs, up, lo}.
import { surf, secFrame, sectionRes, isOn, isFW, wingKinds, roleOf, layoutOf, tailType, twinFins, shapeOf, chordAt, stats } from './geom.js?v=3';
import { resolveControls } from './controls.js?v=1';
import { elevonSpan } from './tailless.js?v=2';
import { NC } from './fuerza_calc.js?v=1';
import { twinY } from './twin.js?v=1';

const D2R = Math.PI / 180;
const at = (r, side, x) => { const X = r.xs; let lo = 0, hi = X.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (X[m] <= x) lo = m; else hi = m; } const u = (x - X[lo]) / (X[hi] - X[lo] || 1), a = r[side]; return a[lo] + (a[hi] - a[lo]) * u; };
const mid = (r, x) => (at(r, 'up', x) + at(r, 'lo', x)) / 2;
// línea media de un perfil: pendiente en los 3/4 de cada cuadro, ángulo de sustentación nula (perfil delgado), grosor y curvatura
const memo = new WeakMap();
export function foil(r) {
  if (memo.has(r)) return memo.get(r);
  const h = 0.5 / NC, slopes = Array.from({ length: NC }, (_, k) => { const x = (k + 0.75) / NC, a = x - h, b = Math.min(1, x + h); return (mid(r, b) - mid(r, a)) / (b - a); });
  const N = 200; let a0 = 0, th = 0, camb = 0;
  const F = (q) => Math.sin(q) - q, X = (q) => (1 - Math.cos(q)) / 2;
  for (let j = 0; j < N; j++) { const p = Math.PI * j / N, q = Math.PI * (j + 1) / N, s = (mid(r, X(q)) - mid(r, X(p))) / (X(q) - X(p)); a0 -= s * (F(q) - F(p)) / Math.PI; }
  for (const x of r.xs) { th = Math.max(th, at(r, 'up', x) - at(r, 'lo', x)); const m = mid(r, x); if (Math.abs(m) > Math.abs(camb)) camb = m; }
  const o = { slopes, a0, th, camb }; memo.set(r, o); return o;
}
// el timón que sube y baja el morro: {surf: {s, e, hinge}} en fracción de la media ala
export function pitchCtrl(d) {
  if (isOn(d, 'htail')) return { htail: { s: 0, e: 1, hinge: +((d.htail.elevator || {}).hinge) || 0.7 } };
  for (const k of wingKinds(d)) { const c = k !== 'wing' && Array.isArray(d[k].controls) && d[k].controls.find((q) => q && q.type === 'elevator'); if (c) return { [k]: { s: +c.start || 0, e: +c.end || 1, hinge: +c.hinge || 0.7 } }; }
  if (isFW(d)) { const e = elevonSpan(d); if (e) return { wing: { s: e.start, e: e.end, hinge: e.chord_mm ? 1 - e.chord_mm / chordAt(surf(d, 'wing'), (e.start + e.end) / 2) : e.hinge } }; }
  const L = resolveControls(d).filter((c) => !c.dropped && ['elevon', 'aileron', 'flaperon'].includes(c.type));
  if (L.length) return { wing: { s: Math.min(...L.map((c) => c.s)), e: Math.max(...L.map((c) => c.e)), hinge: L[0].hinge } };
  return { wing: { s: 0.15, e: 0.95, hinge: 0.75 } };
}
// bordes de las franjas: iguales, y con un borde justo en cada quiebro del ala y en cada extremo del timón
function edges(n, stops) {
  const E = Array.from({ length: n + 1 }, (_, i) => i / n), fixed = new Set([0, n]);
  for (const s of stops) { if (!(s > 0.02 && s < 0.98)) continue; let k = 1; for (let i = 1; i < n; i++) if (Math.abs(E[i] - s) < Math.abs(E[k] - s)) k = i; if (!fixed.has(k)) { E[k] = s; fixed.add(k); } }
  const K = [...fixed].sort((a, b) => a - b); for (let j = 1; j < K.length; j++) for (let i = K[j - 1] + 1; i < K[j]; i++) E[i] = E[K[j - 1]] + (E[K[j]] - E[K[j - 1]]) * (i - K[j - 1]) / (K[j] - K[j - 1]);
  return E;
}
export function model(d, getAf, cg = null) {
  const ctl = pitchCtrl(d), kinds = [...wingKinds(d), ...(isOn(d, 'htail') ? ['htail'] : [])], st = stats(d), extra = [], many = kinds.length > 3;
  const surfs = kinds.map((k) => {
    const S = surf(d, k), n = k === 'htail' ? 8 : roleOf(d, k) === 'canard' ? 10 : many ? 13 : 16, c = ctl[k], stops = [...(S.nodes ? S.nodes.map((q) => q.y / S.L) : S.kink ? [S.kink.t] : []), ...(c ? [c.s, c.e] : [])];
    const E = edges(n, stops), P = E.map((t) => { const f = secFrame(S, t); return [f(0, 0), f(1, 0)].map((p) => p.map((v) => v / 1000)); });
    return { id: k, lift: k !== 'htail', strips: E.slice(1).map((t1, i) => { const t = (E[i] + t1) / 2, F = foil(sectionRes(d, k, t, getAf)); return { a: P[i], b: P[i + 1], t, slopes: F.slopes, a0: F.a0, th: F.th, camb: F.camb, hinge: c && t > c.s && t < c.e ? c.hinge : null }; }) };
  });
  // fricción de lo que no sostiene: derivas y un fuselaje liso (sin tren, hélice, servos ni rendijas)
  const v = d.vtail, w = d.winglets;
  if (isOn(d, 'vtail')) extra.push({ wing: true, S: +v.height * (+v.root_chord + +v.tip_chord) / 2e6 * (twinFins(d) ? 2 : 1), L: (+v.root_chord + +v.tip_chord) / 2000, k: 1.2 });
  if (isFW(d) && w && w.on) extra.push({ wing: true, S: +w.height * (+w.root_chord + +w.tip_chord) / 1e6, L: (+w.root_chord + +w.tip_chord) / 2000, k: 1.2 });
  const f = isFW(d) ? (d.pod && d.pod.on ? d.pod : null) : isOn(d, 'fuselage') ? d.fuselage : null;
  if (f) { const L = +f.length / 1000, D = (+f.width + +f.height) / 2000, r = L / D; extra.push({ S: (twinY(d) ? 2 : 1) * 0.75 * Math.PI * D * L, L, k: 1 + 60 / r ** 3 + r / 400 }); }
  const lay = layoutOf(d), S = surfs.filter((s) => s.lift).reduce((a, s) => a + s.strips.reduce((q, z) => q + (z.b[0][1] - z.a[0][1]) * (z.a[1][0] - z.a[0][0] + z.b[1][0] - z.b[0][0]), 0), 0);
  const wingS = 1e6 * surfs[0].strips.reduce((q, z) => q + (z.b[0][1] - z.a[0][1]) * (z.a[1][0] - z.a[0][0] + z.b[1][0] - z.b[0][0]), 0);
  return { surfs, inc: surf(d, 'wing').inc || 0, xcg: (cg ?? st.cg_x) / 1000, kg: (+(d.mass || {}).target_g || 500) / 1000, extra, S, layout: lay, b: +d.wing.span / 1000, vtailed: ['v', 'inv_v'].includes(tailType(d)),
    // en un ala en delta (o muy corta) el aire hace remolinos en el borde de ataque: esta cuenta no sabe cuándo se cae
    delta: kinds.some((k) => k === 'wing' && (shapeOf(d.wing) === 'delta' || (+d.wing.span) ** 2 / wingS < 2.5)), np: st.np_x, mac: st.mac_ref ?? st.MAC, cgx: st.cg_x, stall_kmh: st.stall_kmh };
}
// malla de una superficie para pintarla: por estación, [t, puntos de arriba, puntos de abajo] (mm, lado derecho)
export function skin(d, k, getAf, n = 48, m = 14) {
  const S = surf(d, k), xs = Array.from({ length: m + 1 }, (_, i) => (1 - Math.cos(Math.PI * i / m)) / 2), extra = S.nodes ? S.nodes.map((q) => q.y / S.L) : S.kink ? [S.kink.t] : [];
  return [...new Set([...Array.from({ length: n + 1 }, (_, i) => i / n), ...extra])].filter((t) => t >= 0 && t <= 1).sort((a, b) => a - b).map((t) => { const F = secFrame(S, t), r = sectionRes(d, k, t, getAf); return { t, up: xs.map((x) => F(x, at(r, 'up', x))), lo: xs.map((x) => F(x, at(r, 'lo', x))) }; });
}
