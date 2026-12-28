// Taller de aviones RC — estabilidad, CG y datos de vuelo de cualquier avión (contrato v3 §2). MISMAS fórmulas que mech3d/aircraft_aero.py:
// si cambias una, cambia la otra. Sin DOM ni three.js. mm, mm² (S en dm² al publicar), grados, gramos.
//  - Un avión v1/v2 (un ala + cola detrás) conserva su CG al 28 % de la MAC; sólo se le añaden np_x, static_margin y compañía.
//  - Los demás: punto neutro sumando las superficies horizontales (pendiente de Helmbold-DATCOM, estela, rendimiento de cola) y CG = NP − margen·MACref.
import { nodesOf, isOn, isV3, layoutOf, wingKinds, roleOf, tailType, twinFins, shapeOf, isFW, surf, surfPoint, fuseDims } from './geom.js?v=3';
import { bodyOf, propClearance, useAf } from './bodygeo.js?v=1';
import { isNew, twinY } from './twin.js?v=1';

const D2R = Math.PI / 180, RHO = 1.225, ETA_TAIL = 0.9, FUS_SHIFT = 0.03, FUS_SHIFT_NAC = 0.05;
// margen estático [mínimo, recomendado, máximo] por configuración
export const SM_TABLE = { conventional: [0.08, 0.12, 0.18], biplane: [0.08, 0.12, 0.18], triplane: [0.08, 0.12, 0.18], canard: [0.12, 0.18, 0.25], tandem: [0.10, 0.15, 0.20], tailless: [0.05, 0.08, 0.12] };
export const CUBIC_OK = 10, CUBIC_WARN = 14;                         // g/dm³: hasta 10 vuela fácil, hasta 14 con cuidado, más = rápido y exigente
const smKey = (d, lay) => (['canard', 'tandem', 'tailless'].includes(lay) ? lay : !isOn(d, 'htail') ? 'tailless' : lay);
export const smRange = (d) => SM_TABLE[smKey(d, layoutOf(d))];

// área, MAC y posiciones de una superficie horizontal por sus nodos (exacto por tramos). S = las dos mitades
export function planOf(d, kind) {
  const N = nodesOf(d, kind), b = +d[kind].span, x = +d[kind].x || 0;
  let A = 0, c2 = 0, cx = 0, cy = 0, tn = 0;
  for (let i = 1; i < N.length; i++) {
    const p = N[i - 1], q = N[i], dy = q.y - p.y, a = p.c, e = q.c;
    if (dy <= 0) continue;
    const Ai = dy * (a + e) / 2;
    A += Ai; c2 += dy * (a * a + a * e + e * e) / 3;
    cx += dy / 6 * (2 * a * p.xo + a * q.xo + e * p.xo + 2 * e * q.xo);
    cy += dy / 6 * (2 * a * p.y + a * q.y + e * p.y + 2 * e * q.y);
    tn += Ai * Math.abs((q.xo + 0.5 * e - p.xo - 0.5 * a) / dy);
  }
  const S = 2 * A, mac = c2 / A, x25 = x + cx / A + 0.25 * mac;
  return { S, mac, y: cy / A, x25, xle: x25 - 0.25 * mac, AR: b * b / S, tan50: tn / A, b };
}
function finPlan(d) {
  const p = d.vtail, cr = +p.root_chord, ct = +p.tip_chord, H = +p.height, lam = ct / cr, mac = 2 / 3 * cr * (1 + lam + lam * lam) / (1 + lam), z = H / 3 * (1 + 2 * lam) / (1 + lam);
  return { S: H * (cr + ct) / 2, mac, x25: +p.x + (+p.sweep || 0) * z / H + 0.25 * mac, z };
}
// pendiente de sustentación (1/rad) y deflexión de estela dε/dα
export const slope = (AR, t50) => 2 * Math.PI * AR / (2 + Math.sqrt(4 + AR * AR * (1 + t50 * t50)));
export const downwash = (a, AR) => Math.min(0.6, 2 * a / (Math.PI * AR));

// cuánto adelantan el punto neutro (en MAC) uno o dos cuerpos anchos (aircraft_aero.body_shift)
const two = (d) => (twinY(d) || d.fuselage.half ? 2 : 1);
function bodyShift(d, Sc) { const f = d.fuselage, x = +d.wing.x || 0; return two(d) * (+f.width) ** 2 * (0.265 * Math.max(0, x) + 0.125 * Math.max(0, +f.length - x - +d.wing.root_chord)) / Sc - 0.007; }
/* Volumen de cola vertical que hace falta: el del tipo o, con dos cuerpos o un cuerpo alto de los nuevos, el que compensa lo que el morro tira de lado (Munk × 0,6, con el
   timón de popa del propio cuerpo) y las hélices de delante, y deja 0,033/rad: como los aviones de siempre. st = stats */
export function finNeed(d, base, st) {
  if (!isNew(d) || !isOn(d, 'fuselage') || !isOn(d, 'vtail') || !(st.S_mm2 > 0)) return base;
  const L = +d.fuselage.length, n = two(d), b = Math.max(...wingKinds(d).map((k) => +d[k].span)), cg = +st.cg_x || 0, e = d.engines || {}, N = 40;
  let q = 0, h2 = 0; for (let i = 0; i < N; i++) { const D = fuseDims(d, (i + 0.5) * L / N); h2 = (D.zt - D.zb) ** 2; q += h2 * L / N; }
  const prop = (e.layout || 'nose') === 'nose' ? 0.12 * Math.PI / 4 * (+e.prop_d || 0) ** 2 * cg : 0;
  return Math.max(base, (n * (0.3 * Math.PI * (q - h2 * Math.max(0, L - cg)) + prop) / (st.S_mm2 * b) + 0.033) / 2.44);
}

// todas las superficies horizontales con su pendiente y su factor de estela, y las referencias (MACref, S total…)
export function surfacesAero(d) {
  const typ = tailType(d), lay = layoutOf(d), sum = (L, f) => L.reduce((a, r) => a + f(r), 0);
  const rows = wingKinds(d).map((kind) => ({ ...planOf(d, kind), kind, role: roleOf(d, kind), eta: 1, k: 1 }));
  const main = rows.filter((r) => r.role !== 'canard'), stack = main.filter((r) => r.role !== 'tandem');
  if (stack.length > 1) { const bm = Math.max(...stack.map((r) => r.b)), Ss = sum(stack, (r) => r.S); for (const r of stack) r.AR_eff = (1.1 * bm) ** 2 / Ss; }   // alas apiladas
  const ar = (r) => r.AR_eff ?? r.AR;
  for (const r of rows) r.a = slope(ar(r), r.tan50);
  const S = sum(main, (r) => r.S), mac = sum(main, (r) => r.S * r.mac) / S, x25 = sum(main, (r) => r.S * r.x25) / S, y = sum(main, (r) => r.S * r.y) / S;
  const canard = rows.find((r) => r.role === 'canard') || null;
  if (canard) { const e = downwash(canard.a, canard.AR); for (const r of main) r.k = 1 - 0.5 * e; }   // el ala grande vuela en parte en la estela del canard
  const Sst = sum(stack, (r) => r.S), eps = downwash(sum(stack, (r) => r.S * r.a) / Sst, sum(stack, (r) => r.S * ar(r)) / Sst);
  for (const r of main) if (r.role === 'tandem') r.k = 1 - eps;
  if (isOn(d, 'htail')) {
    const h = { ...planOf(d, 'htail'), kind: 'htail', role: 'htail', eta: typ === 't' ? 1 : ETA_TAIL };
    h.a = slope(h.AR, h.tan50); h.k = 1 - eps * (typ === 't' ? 0.8 : 1); h.S_full = h.S;
    if (typ === 'v' || typ === 'inv_v') h.S *= Math.cos(vang(d)) ** 2;
    rows.push(h);
  }
  const w = (r) => r.eta * r.a * r.S * r.k, num = sum(rows, (r) => w(r) * r.x25), den = sum(rows, w);
  const lay2 = isV3(d) ? bodyOf(d).engines.layout : 'nose', sh0 = isOn(d, 'fuselage') ? (lay2 === 'twin' || lay2 === 'quad' ? FUS_SHIFT_NAC : FUS_SHIFT) : 0, shift = sh0 && isNew(d) ? Math.max(sh0, bodyShift(d, S * mac)) : sh0;
  return { rows, S, mac, x25, xle: x25 - 0.25 * mac, y, b: Math.max(...main.map((r) => r.b)), np: num / den - shift * mac, layout: lay, main, canard };
}
const vang = (d) => { const v = (d.tail || {}).vangle; return Math.min(60, Math.max(10, v != null && Number.isFinite(+v) ? +v : 38)) * D2R; };
// superficie vertical efectiva: deriva(s) y la parte vertical de una cola en V → [Sv, x25]
function finArea(d, an) {
  let Sv = 0, Sx = 0;
  if (isOn(d, 'vtail')) {
    const v = finPlan(d), two = twinFins(d), cant = two ? Math.min(45, Math.max(-30, +d.tail.cant || 0)) : 0, s = v.S * (two ? 2 : 1) * Math.cos(cant * D2R) ** 2;
    Sv = s; Sx = s * v.x25;
  }
  const t = tailType(d);
  if (t === 'v' || t === 'inv_v') { const h = an.rows.find((r) => r.kind === 'htail'), s = h.S_full * Math.sin(vang(d)) ** 2; Sv += s; Sx += s * h.x25; }
  return Sv > 0 ? [Sv, Sx / Sv] : [0, null];
}

// ------------------------------------------------------------------ velocidad mínima
/* La velocidad a la que la PRIMERA zona de un ala llega a lo más que da su perfil, con el avión equilibrado (fuerza = peso, morro quieto) y el CG en su sitio.
   Un canard o el ala delantera de un tándem tienen que ceder antes que la de atrás, así que mandan ellos: el resto del ala no llega nunca a dar todo.
   Red de vórtices de una fila (Weissinger): la misma física que «Ver la fuerza del ala» (fuerza_calc.js), con menos cuadros. En aircraft_aero.py, igual.
   Fuentes: W. F. Phillips y N. R. Alley, J. of Aircraft 44 (2007): el tope del ala es el de su primera sección en llegar · S. B. Anderson, NASA TM 88354 (1986): el canard
   cede antes que el ala · UIUC, Summary of Low-Speed Airfoil Data vol. 3: topes de perfil a Re 60.000–300.000 · E. C. Polhamus, NASA TN D-3767 (1966): remolinos de un delta */
const NU = 1.5e-5, NW = 10, NT = 5, TIP = 0.97, A_DELTA = 18, K_VORTEX = 0.5;
// perfiles de siempre: [grosor, curvatura, ángulo sin sustentación (rad), Cm0]; el resto se calcula con su dibujo
const FOILS = { 'ag17-il': [0.0646, 0.0203, -0.03816, -0.0542], 'ag35-il': [0.0865, 0.0238, -0.03631, -0.0467], 'ah83150q-il': [0.15, 0.0413, -0.0633, -0.0753], 'clarky-il': [0.1167, 0.0343, -0.05892, -0.0841], 'e184-il': [0.0832, 0.0114, 0.01132, 0.0304], 'e387-il': [0.0907, 0.0365, -0.05837, -0.0822], 'eh1090-il': [0.0899, 0.01, -0.00591, 0], 'eh1590-il': [0.0899, 0.0149, -0.00886, 0], 'eh2012-il': [0.1199, 0.0199, -0.01182, 0], 'mh32-il': [0.0869, 0.0239, -0.04188, -0.0578], 'mh45-il': [0.0984, 0.0173, -0.00653, 0.0063], 'mh60-il': [0.1008, 0.0182, -0.00688, 0.0056], 'mh61-il': [0.1023, 0.0149, 0.00326, 0.0184], 'mh62-il': [0.0929, 0.0164, -0.00861, -0.0003], 'n0012-il': [0.1193, 0, 0, 0], 'naca0008-il': [0.0795, 0, 0, 0], 'naca23012-il': [0.1193, 0.0183, -0.01985, -0.0113], 'naca2412-il': [0.1192, 0.0199, -0.03666, -0.0529], 'naca4412-il': [0.1194, 0.0399, -0.07293, -0.105], 'rg15-il': [0.0891, 0.0176, -0.04521, -0.0685], 's1223-il': [0.1213, 0.0858, -0.24747, -0.3927], 's5010-il': [0.0982, 0.023, -0.01072, 0.0079], 's5020-il': [0.084, 0.0265, -0.01307, 0.0069], 'sd7037-il': [0.092, 0.0291, -0.05509, -0.0798] };
const foils = new Map();
function foilOf(id) {
  const k = String(id || '').toLowerCase(), key = k === 'naca0012-il' ? 'n0012-il' : k; if (FOILS[key]) return FOILS[key];
  const m = key.match(/^naca:(\d)(\d)(\d\d)$/), res = m ? key : (useAf() || (() => null))(id); if (!res) return [0.1, 0, 0, 0];
  if (foils.has(res)) return foils.get(res);
  const N = 100, X = [], Z = []; let th = 0, camb = 0;
  for (let j = 0; j <= N; j++) {
    const x = (1 - Math.cos(Math.PI * j / N)) / 2; let z, t;
    if (m) { const c = +m[1] / 100, p = +m[2] / 10; z = !c || !p ? 0 : x < p ? c / (p * p) * (2 * p * x - x * x) : c / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x * x); t = +m[3] / 100; }
    else { const Q = res.xs; let i = 1; while (i < Q.length - 1 && Q[i] < x) i++; const u = Math.min(1, Math.max(0, (x - Q[i - 1]) / (Q[i] - Q[i - 1] || 1))), a = res.up[i - 1] + (res.up[i] - res.up[i - 1]) * u, b = res.lo[i - 1] + (res.lo[i] - res.lo[i - 1]) * u; z = (a + b) / 2; t = a - b; }
    X.push(x); Z.push(z); th = Math.max(th, t); if (Math.abs(z) > Math.abs(camb)) camb = z;
  }
  let a0 = 0, cm = 0;                                                // perfil delgado (Glauert), con la línea media a tramos rectos
  for (let j = 0; j < N; j++) { const q0 = Math.PI * j / N, q1 = Math.PI * (j + 1) / N, s = (Z[j + 1] - Z[j]) / (X[j + 1] - X[j]), F = (q) => Math.sin(q) - q, G = (q) => Math.sin(2 * q) / 2 - Math.sin(q); a0 -= s * (F(q1) - F(q0)) / Math.PI; cm += 0.5 * s * (G(q1) - G(q0)); }
  const o = [th, camb, a0, cm]; foils.set(res, o); return o;
}
// tope de un perfil (el de fuerza_calc.js, clMax)
const clTop = (th, camb, Re, neg) => { const t = Math.min(13, Math.max(2, th * 100)), k = Math.min(9, Math.max(-6, camb * 100)) * (neg ? -1 : 1); return Math.max(0.35, (0.55 + 0.033 * t + 0.11 * k) * Math.min(1.12, Math.max(0.8, (Math.max(Re, 5000) / 150000) ** 0.05))); };
// el mando que sube y baja el morro: [superficie, de, a, bisagra] en fracciones
function pitchOf(d) {
  if (isOn(d, 'htail')) return ['htail', 0, 1, +((d.htail.elevator || {}).hinge) || 0.7];
  for (const k of wingKinds(d)) { const c = k !== 'wing' && Array.isArray(d[k].controls) && d[k].controls.find((q) => q && q.type === 'elevator'); if (c) return [k, +c.start || 0, +c.end || 1, +c.hinge || 0.7]; }
  const w = d.wing, L = (Array.isArray(w.controls) ? w.controls : []).filter((c) => c && ['elevon', 'aileron', 'flaperon'].includes(c.type)), e = w.elevons;
  if (L.length) return ['wing', Math.min(...L.map((c) => +c.start || 0)), Math.max(...L.map((c) => +c.end || 1)), +L[0].hinge || 0.75];
  if (isFW(d) && !Array.isArray(w.controls) && e && e.on) return ['wing', +e.start || 0, +e.end || 0.96, e.chord_mm ? 1 - e.chord_mm / (+w.root_chord + (+w.tip_chord - +w.root_chord) * ((+e.start || 0) + (+e.end || 0.96)) / 2) : +e.hinge || 0.78];
  return ['wing', 0.15, 0.95, 0.75];
}
// velocidad (rad, m) que mete en P una herradura A→B con las patas hacia +X; e2 = radio² del núcleo de las patas
function horse(P, A, B, e2) {
  const ax = P[0] - A[0], ay = P[1] - A[1], az = P[2] - A[2], bx = P[0] - B[0], by = P[1] - B[1], bz = P[2] - B[2], ra = Math.sqrt(ax * ax + ay * ay + az * az), rb = Math.sqrt(bx * bx + by * by + bz * bz);
  const cx = ay * bz - az * by, cy = az * bx - ax * bz, cz = ax * by - ay * bx, lx = ax - bx, ly = ay - by, lz = az - bz, c2 = cx * cx + cy * cy + cz * cz + e2 * (lx * lx + ly * ly + lz * lz);
  const k = c2 > 1e-16 ? (lx * (ax / ra - bx / rb) + ly * (ay / ra - by / rb) + lz * (az / ra - bz / rb)) / c2 : 0, ha = ay * ay + az * az + e2, hb = by * by + bz * bz + e2, p = ha > 1e-16 ? (1 + ax / ra) / ha : 0, q = hb > 1e-16 ? (1 + bx / rb) / hb : 0;
  return [k * cx, k * cy + p * az - q * bz, k * cz - p * ay + q * by];
}
const speeds = new Map();
/* → m/s, o null si no se puede (sin peso, medidas imposibles). cg en mm */
export function stallSpeed(d, g, cg) {
  const ids = wingKinds(d).flatMap((k) => [foilOf(d[k].airfoil), d[k].tip_airfoil && foilOf(d[k].tip_airfoil)]), key = JSON.stringify([d.type, d.wing, d.wing2, d.wing3, d.htail, d.tail, d.vtail, d.winglets, g, cg, ids]);
  if (!speeds.has(key)) { if (speeds.size > 60) speeds.clear(); let v = null; try { v = stallSpeed0(d, g, cg); } catch { v = null; } speeds.set(key, v); }
  return speeds.get(key);
}
function stallSpeed0(d, g, cg) {
  const [ck, cs, ce, hinge] = pitchOf(d), Q = [], kinds = [...wingKinds(d), ...(isOn(d, 'htail') ? ['htail'] : [])];
  const qh = Math.acos(1 - 2 * Math.min(1, Math.max(0, hinge))), tau = 1 - (qh - Math.sin(qh)) / Math.PI, cmd = -0.5 * Math.sin(qh) * (1 - Math.cos(qh));
  let Sw = 0;
  kinds.forEach((kind, si) => {
    const S = surf(d, kind), n = kind === 'htail' ? NT : NW, fr = foilOf(d[kind].airfoil), ft = d[kind].tip_airfoil ? foilOf(d[kind].tip_airfoil) : fr, P = [];
    for (let i = 0; i <= n; i++) P.push([surfPoint(S, i / n, 0, 0), surfPoint(S, i / n, 1, 0)].map((p) => p.map((v) => v / 1000)));
    for (let i = 0; i < n; i++) {
      const t = (i + 0.5) / n, a = P[i], b = i < n - 1 ? P[i + 1] : P[n].map((p, j) => p.map((v, x) => v + (P[n - 1][j][x] - v) * 0.25));     // la última, a 1/4 de su ancho de la punta (Hough 1973)
      const at = (e, x) => e[0].map((v, j) => v + (e[1][j] - v) * x), A = at(a, 0.25), B = at(b, 0.25), le = a[0].map((v, j) => (v + b[0][j]) / 2), te = a[1].map((v, j) => (v + b[1][j]) / 2);
      const cv = te.map((v, j) => v - le[j]), c = Math.hypot(...cv), u = cv.map((v) => v / c), sv = B.map((v, j) => v - A[j]), nx = [u[1] * sv[2] - u[2] * sv[1], u[2] * sv[0] - u[0] * sv[2], u[0] * sv[1] - u[1] * sv[0]], nl = Math.hypot(...nx);
      const f = [0, 1, 2, 3].map((j) => fr[j] + (ft[j] - fr[j]) * t), w = Math.hypot(b[0][1] - a[0][1], b[0][2] - a[0][2]);
      Q.push({ si, lift: kind !== 'htail', t, A, B, c, w, dy: b[0][1] - a[0][1], C: at([A, B], 0.5).map((v, j) => v + (te[j] - le[j]) / 2), n: nx.map((v, j) => v / nl - f[2] * u[j]), cosL: Math.min(1, w / Math.hypot(...sv)), th: f[0], camb: f[1], cm: f[3], fl: kind === ck && t > cs && t < ce ? 1 : 0 });
      if (kind === 'wing') Sw += 2 * (b[0][1] - a[0][1]) * c;
    }
  });
  const n = Q.length, M = Q.map(() => new Float64Array(n + 3));
  for (let i = 0; i < n; i++) {
    const p = Q[i], C = p.C, D = [C[0], -C[1], C[2]], R = M[i];
    for (let j = 0; j < n; j++) { const q = Q[j], e2 = q.si === p.si ? 0 : (0.5 * Math.max(q.w, p.w)) ** 2, v = horse(C, q.A, q.B, e2), u = horse(D, q.A, q.B, e2); R[j] = ((v[0] + u[0]) * p.n[0] + (v[1] - u[1]) * p.n[1] + (v[2] + u[2]) * p.n[2]) / (4 * Math.PI); }
    R[n] = -p.n[0]; R[n + 1] = -p.n[2]; R[n + 2] = -p.n[2] * tau * p.fl;
  }
  for (let k = 0; k < n; k++) {
    let p = k; for (let i = k + 1; i < n; i++) if (Math.abs(M[i][k]) > Math.abs(M[p][k])) p = i;
    if (!(Math.abs(M[p][k]) > 1e-12)) return null;
    [M[k], M[p]] = [M[p], M[k]]; const A = M[k];
    for (let i = k + 1; i < n; i++) { const B = M[i], f = B[k] / A[k]; if (f) for (let j = k; j < n + 3; j++) B[j] -= f * A[j]; }
  }
  for (let i = n - 1; i >= 0; i--) for (let b = n; b < n + 3; b++) { let s = M[i][b]; for (let j = i + 1; j < n; j++) s -= M[i][j] * M[j][b]; M[i][b] = s / M[i][i]; }
  // fuerza/q y momento/q (+ = levanta el morro) de los tres vuelos base: curvatura y torsión, ángulo y mando
  const L = [0, 0, 0], X = [0, 0, 0], x0 = cg / 1000;
  Q.forEach((q, i) => { for (let b = 0; b < 3; b++) { const f = 4 * M[i][n + b] * q.dy; L[b] += f; X[b] += f * (x0 - (q.A[0] + q.B[0]) / 2); } X[0] += 2 * q.cm * q.c * q.c * q.w; X[2] += 2 * cmd * q.fl * q.c * q.c * q.w; });
  const W = g / 1000 * 9.81, lim = 25 * D2R, det = L[1] * X[2] - L[2] * X[1], has = Math.abs(det) > 1e-12;
  if (shapeOf(d.wing) === 'delta' || (+d.wing.span / 1000) ** 2 / Sw < 2.5) {       // delta: los remolinos lo sostienen más allá; se vuela hasta unos 18° y el mando, para sujetar el morro, quita fuerza
    const s = Math.sin(A_DELTA * D2R), c = Math.cos(A_DELTA * D2R), v = K_VORTEX * Math.PI * s * s * c * Sw, up = (dl) => c * (c * (L[0] + dl * L[2]) + s * L[1]) + v, dl = has ? Math.max(-lim, Math.min(lim, -(c * X[0] + s * X[1]) / (c * X[2]))) : 0;
    const q = Math.min(up(dl), 0.9 * Sw); return q > 0 ? Math.sqrt(2 * W / (RHO * q)) : null;      // (nunca más de CL = 0,9: con poca flecha casi no hay remolino y la punta ya ha cedido)
  }
  const top = (V) => {
    const need = 2 * W / (RHO * V * V); let ca = 1, t = 0, dl = 0;
    for (let k = 0; k < 6; k++) {
      const r = need / ca - L[0]; dl = has ? (-L[1] * X[0] - r * X[1]) / det : 0; dl = Math.max(-lim, Math.min(lim, dl)); t = (r - dl * L[2]) / L[1]; ca = 1 / Math.sqrt(1 + t * t);
    }
    let m = 0; const sa = t * ca;
    Q.forEach((q, i) => { if (!q.lift || q.t > TIP) return; const cl = 2 * (ca * (M[i][n] + dl * M[i][n + 2]) + sa * M[i][n + 1]) / q.c, dc = q.fl ? Math.PI * tau * dl * (cl < 0 ? -1 : 1) : 0; m = Math.max(m, Math.abs(cl) / (Math.max(0.3, clTop(q.th, q.camb, V * q.c / NU, cl < 0) + Math.min(0.5, Math.max(-0.5, dc))) * q.cosL)); });
    return m;
  };
  let a = 1, b = 80; if (!(W > 0) || !(top(b) <= 1)) return null;
  for (let k = 0; k < 30; k++) { const m = (a + b) / 2; if (top(m) > 1) a = m; else b = m; }
  return b;
}

/* Campos nuevos de stats(d) (geom.js los mezcla con los de siempre). st = estadística v1. Con un avión v3 también recalcula CG, Vh, Vv y carga alar
   con la suma de las alas principales y la MAC de referencia. */
export function aeroStats(d, st, lite = false) {
  const g = +(d.mass || {}).target_g || 0, out = {};
  const common = (Sdm2, clmax, cg) => {
    const cub = g / Sdm2 ** 1.5;
    out.cubic_loading = cub; out.cubic_level = cub <= CUBIC_OK ? 'g' : cub <= CUBIC_WARN ? 'y' : 'r';
    if (lite) return;                                                // (al buscar medidas no hace falta)
    out.stall_kmh = 3.6 * Math.max(Math.sqrt(2 * g / 1000 * 9.81 / (RHO * Sdm2 / 100 * clmax)), stallSpeed(d, g, cg) || 0);      // nunca menos que la cuenta corta: todo el ala a clmax
  };
  if (isFW(d)) {
    Object.assign(out, { layout: 'tailless', sm_range: [0.06, 0.12], mac_ref: st.MAC, x_ref: st.x_le_MAC, s_total_dm2: st.S_dm2, prop_clearance: null, surfaces: [] });
    common(st.S_dm2, 1.0, st.cg_x);
    return out;
  }
  const an = surfacesAero(d), v3 = isV3(d), lay = an.layout, mac = an.mac, old = !v3 && lay === 'conventional', key = smKey(d, lay), [lo, mid, hi] = SM_TABLE[key];
  let cg = st.cg_x;
  if (!old) {
    const Sdm2 = an.S / 1e4;
    cg = an.np - mid * mac;
    let cmin = an.np - hi * mac, cmax = an.np - lo * mac;
    if (key === 'conventional' || key === 'biplane' || key === 'triplane') { const lim = an.xle + 0.35 * mac; if (cg > lim) cg = lim; cmax = Math.min(cmax, Math.max(lim, cg)); cmin = Math.min(cmin, cg - 0.04 * mac); }   // nunca más atrás del 35 %
    Object.assign(out, { S_mm2: an.S, S_dm2: Sdm2, AR: an.main[0].AR, MAC: mac, y_MAC: an.y, x_le_MAC: an.xle, cg_x: cg, cg_min: cmin, cg_max: cmax, cg_from_le: cg - +d.wing.x, loading: g / Sdm2, Vh: null, Vv: null, lh: undefined, lv: undefined });
    const h = an.rows.find((r) => r.kind === 'htail');
    if (h) { const lh = h.x25 - an.x25; Object.assign(out, { Sh_mm2: h.S, Sh_dm2: h.S / 1e4, MACh: h.mac, y_MACh: h.y, x_le_MACh: h.xle, lh, Vh: h.S * lh / (an.S * mac) }); }
    const [Sv, xv] = finArea(d, an);
    if (Sv) { const lv = xv - an.x25; Object.assign(out, { Sv_mm2: Sv, Sv_dm2: Sv / 1e4, lv, Vv: Sv * lv / (an.S * an.b) }); }
    if (an.canard) out.vc = an.canard.S * (an.x25 - an.canard.x25) / (an.S * mac);
  }
  Object.assign(out, {
    layout: lay, np_x: an.np, static_margin: (an.np - cg) / mac, sm_range: [lo, hi], sm_rec: mid, mac_ref: mac, x_ref: an.xle, s_total_dm2: an.S / 1e4,
    surfaces: an.rows.map((r) => ({ kind: r.kind, role: r.role, S_dm2: r.S / 1e4, AR: r.AR, MAC: r.mac, x25: r.x25, x_le: r.xle, y: r.y, a: r.a, k: r.k, eta: r.eta })),
  });
  common(an.S / 1e4, shapeOf(d.wing) === 'delta' || lay === 'canard' || lay === 'tailless' ? 1.0 : 1.2, cg);
  out.prop_clearance = !lite && v3 && isOn(d, 'fuselage') ? propClearance(d, cg, mac) : null;
  return out;
}
