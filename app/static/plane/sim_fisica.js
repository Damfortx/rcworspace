// Simulador de vuelo: la física. Sin DOM, sin azar (lo mismo dentro, lo mismo fuera) y probada en node: docs/avion/tests/test_sim_fisica.mjs.
// Qué hace: un cuerpo rígido (6 grados de libertad) al que empujan sus franjas de ala, cola y deriva, el cuerpo, la hélice y el suelo. Cada franja ve SU aire
// (avanza, gira, viento, soplo de la hélice y lo que le quitan las demás) y da lo que dice la curva de su perfil, la misma de «La fuerza del ala» (fuerza_calc.js):
// la pérdida, la caída de ala y la barrena no están programadas en ningún sitio, salen de ahí.
// Ejes: avión x morro, y derecha, z abajo, desde el CG; mundo norte-este-abajo con el suelo en z = 0; SI; q lleva de avión a mundo. El modelo (Mo) lo hace sim_modelo.js.
// Física de libro. B. L. Stevens y F. L. Lewis, Aircraft Control and Simulation (2003), §1.3-1.5: ecuaciones del movimiento y cuaternión · B. Etkin y L. D. Reid,
// Dynamics of Flight (1996): viento y modos · W. F. Phillips, Mechanics of Flight (2004): línea sustentadora numérica, chorro de la hélice · M. M. Munk, NACA Report 184
// (1924): momento de un cuerpo alargado · H. Glauert (1926): timón en un perfil delgado y disco de hélice · E. C. Polhamus, NASA TN D-3767 (1966): remolinos de un delta
// · B. W. McCormick, Aerodynamics, Aeronautics and Flight Mechanics (1979): efecto suelo y lo que frena un flap, 1,7·(cf/c)^1,38·sen²δ · S. F. Hoerner, Fluid-Dynamic Drag (1965): placa con el
// aire suelto · H. J. Allen y E. W. Perkins, NACA Report 1048 (1951): el cuerpo de través, con 1,1 (cilindro de lado; Hoerner) · D. P. Raymer, Aircraft Design, §16.4: cuerpo e inclinación de lado.
// Motor de continua (par = lo que sobra de tensión) y hélice con par ∝ vueltas²: electricidad de libro. Suelo: muelle, amortiguador y rozamiento de Coulomb.
// Estimado y dicho: retraso del aire de unas franjas a otras, remolino de la hélice, frenado de hélice parada, timones a mucho ángulo o con el aire suelto, deltas (dónde se rompe el remolino), rozamiento de la hierba y con qué golpe se rompe.
import { RHO, NU, G9, clMax, cdFric } from './fuerza_calc.js?v=1';
import { pide, efecto } from './sim_modelo.js?v=1';

const PI = Math.PI, D2R = PI / 180, abs = Math.abs, sqrt = Math.sqrt, sin = Math.sin, cos = Math.cos, clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
export const PASO = 1 / 480;
const LEY = 1.2;                                                       // = fuerza_motor.js: a 1,2 veces la velocidad de paso ya no empuja
const RETRASO = 1;                                                     // cuerdas que recorre el avión hasta que el aire de una franja se nota en las demás (estimación)
const REMOLINO = 0.5, ETA = 0.75;                                      // parte del giro del chorro que llega (el ala lo endereza) y rendimiento del motor eléctrico

// ---- copia al pie de la letra de curva() y suelta() de fuerza_calc.js, que no las exporta. test_sim_fisica.mjs comprueba que siguen siendo iguales
const REDONDO = 0.55, CAE = 12 * D2R, PLACA = 2, REPARTE = 0.5;
function curva(x, c, o) {
  const s = x < 0 ? -1 : 1, X = Math.abs(x), cm = s > 0 ? c.cm : c.cn, x1 = REDONDO * cm / c.k, xp = (2 - REDONDO) * cm / c.k, al = Math.asin(Math.min(1, X)) + s * c.a0;
  o[2] = 0; o[3] = al;
  if (X <= x1) { o[0] = c.k * x; o[1] = c.k; return o; }
  if (X <= xp) { const e = xp - X, q = c.k * c.k / (4 * (1 - REDONDO) * cm); o[0] = s * (cm - q * e * e); o[1] = 2 * q * e; return o; }
  const z = Math.min(1, (X - xp) / CAE), w = z * z * (3 - 2 * z), dw = z < 1 ? 6 * z * (1 - z) / CAE : 0, p = PLACA * Math.sin(al) * Math.cos(al) * c.cos, dp = X < 0.999 ? PLACA * Math.cos(2 * al) * c.cos / Math.sqrt(1 - X * X) : 0;
  o[0] = s * (cm + w * (p - cm)); o[1] = w * dp + dw * (p - cm); o[2] = w; return o;
}
const suelta = (cl, lin) => { if (Math.abs(lin) < 1e-9) return 0; const p = Math.min(1, Math.max(0, 2 * Math.sqrt(Math.max(0, cl / lin)) - 1)); return 1 - p * p; };

// ------------------------------------------------------------------ cuentas pequeñas
const V3 = (a, b = [0, 0, 0]) => (Array.isArray(a) || ArrayBuffer.isView(a) ? [+a[0], +a[1], +a[2]] : [...b]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cruz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const uni = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); };
function inversa(A, n) {                                               // Gauss-Jordan con pivote
  const M = Float64Array.from(A), I = new Float64Array(n * n); for (let i = 0; i < n; i++) I[i * n + i] = 1;
  for (let k = 0; k < n; k++) {
    let p = k; for (let i = k + 1; i < n; i++) if (abs(M[i * n + k]) > abs(M[p * n + k])) p = i; if (!(abs(M[p * n + k]) > 1e-14)) throw new Error('singular');
    if (p !== k) for (let j = 0; j < n; j++) { let t = M[k * n + j]; M[k * n + j] = M[p * n + j]; M[p * n + j] = t; t = I[k * n + j]; I[k * n + j] = I[p * n + j]; I[p * n + j] = t; }
    const d = 1 / M[k * n + k]; for (let j = 0; j < n; j++) { M[k * n + j] *= d; I[k * n + j] *= d; }
    for (let i = 0; i < n; i++) { const f = M[i * n + k]; if (i === k || f === 0) continue; for (let j = 0; j < n; j++) { M[i * n + j] -= f * M[k * n + j]; I[i * n + j] -= f * I[k * n + j]; } }
  }
  return I;
}
// charnela (fracción de cuerda) que corresponde a un tau de perfil delgado, y el momento en 1/4 por radián de timón (Glauert): −½·senθ·(1 − cosθ)
function timon(tau) { let lo = 0, hi = PI; for (let i = 0; i < 40; i++) { const q = (lo + hi) / 2; if (1 - (q - sin(q)) / PI > tau) lo = q; else hi = q; } return { cf: 1 - (1 - cos(lo)) / 2, cm: -0.5 * sin(lo) * (1 - cos(lo)) }; }
export const euler = (q) => { const [w, x, y, z] = q; return [Math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)), Math.asin(clamp(2 * (w * y - x * z), -1, 1)), Math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))]; };      // alabeo, cabeceo, rumbo
export const deEuler = (f, t, p) => { const a = cos(f / 2), b = sin(f / 2), c = cos(t / 2), d = sin(t / 2), e = cos(p / 2), g = sin(p / 2); return [a * c * e + b * d * g, b * c * e - a * d * g, a * d * e + b * c * g, a * c * g - b * d * e]; };

/* El viento: sopla menos cerca del suelo (ley logarítmica, hierba de 3 cm) y las rachas son ondas de 9 a 150 m que viajan con él (turbulencia congelada de Taylor). Sin azar */
const ONDAS = [[9, 0.3, 0.7], [17, 0.45, 2.9], [34, 0.6, 4.4], [71, 0.75, 1.3], [150, 0.9, 5.6]], ONORM = sqrt(ONDAS.reduce((s, o) => s + o[1] * o[1], 0) / 2);
function vientoDe(o) {
  const v = +(o && o.v) || 0, de = (+(o && o.de) || 0) * D2R, r = clamp(+(o && o.racha) || 0, 0, 1), dn = -cos(de), dee = -sin(de), L0 = Math.log((10 + 0.03) / 0.03);
  return { v, f(n, e, h, t, out) {
    if (!(v > 0)) { out[0] = out[1] = out[2] = 0; return out; }
    const H = Math.max(0.1, h), m = v * Math.min(1.35, Math.log((H + 0.03) / 0.03) / L0), sg = r * 0.3 * v / ONORM, a = n * dn + e * dee - v * t, b = -n * dee + e * dn; let u = 0, l = 0, w = 0;
    if (r > 0) for (const [lam, A, f] of ONDAS) { const k = 2 * PI / lam; u += A * sin(k * (a + 0.31 * b) + f); l += A * sin(k * (0.87 * a - 0.44 * b) + 2.1 * f + 1); w += A * sin(k * (0.93 * a + 0.52 * b) + 3.3 * f + 2); }
    u = m + sg * u; l *= 0.8 * sg; w *= 0.5 * sg * Math.min(1, H / 10); out[0] = u * dn - l * dee; out[1] = u * dee + l * dn; out[2] = w; return out;
  } };
}

// ------------------------------------------------------------------ el avión
/* crea(Mo, {viento: {v m/s, de °, racha 0…1}, suelo: {roza, rueda, si: false = no hay}, estado: {modo: 'pista'|'mano'|'vuelo', V, alt, pos, vel, q, w}}) → S
   S.paso(dt, mandos) · S.estado · S.recta(V) · S.trim (lo que se suma a las palancas para volar recto; se puede cambiar) · S.pon(estado) · S.prueba({...}) = fuerzas en régimen, para comprobar. o.retraso y o.sinOtros, sólo para las pruebas */
export function crea(Mo, o = {}) {
  const N = (Mo.paneles || []).length; let m, Ixx, Iyy, Izz, Ixz, W0, dI; const masa = () => { m = +Mo.masa; [Ixx, Iyy, Izz, Ixz = 0] = Mo.I; W0 = m * G9; dI = 1 / (Ixx * Izz - Ixz * Ixz); }; masa();
  const F64 = () => new Float64Array(N), P = Mo.paneles || [], cu = [], px = F64(), py = F64(), pz = F64(), rx = F64(), ry = F64(), rz = F64(), nx = F64(), ny = F64(), nz = F64(), cx = F64(), cy = F64(), cz = F64(), mx = F64(), my = F64(), mz = F64(), ex = F64(), ey = F64(), ez = F64();
  const A = F64(), ch = F64(), flecha = F64(), th = F64(), cm0 = F64(), dN = F64(), cdp = F64(), cdf = F64(), cmd = F64(), w = F64(), wT = F64(), gam = F64(), def = F64(), tmp = F64(), sep = F64(), rep = F64(), fu = F64(), cfT = F64(), snT = F64(), csT = F64(), esD = new Uint8Array(N), esAla = new Uint8Array(N);
  let Sala = 0, bmax = 0.1; const fnes = Object.keys(Mo.mandos || {}), tim = {}, ctl = [];
  // cada mando, como lo da sim_modelo.js ({mix, rango, tabla, vel}); uno sencillo ({recorrido: ° o [a −1, a +1], vel}) se pone igual
  const mandos = {}, PAL = ['ail', 'ele', 'rud', 'flap', 'spoiler']; const sencillo = (f, z = {}) => { const e = z.recorrido ?? 20, [a, b] = Array.isArray(e) ? e : [f === 'flap' ? 0 : -e, e]; return { mix: { [f]: Math.max(abs(a), abs(b)) }, diff: 0, rango: [a, b], tabla: Array.from({ length: 21 }, (_, i) => a + (b - a) * i / 20), vel: z.vel }; };
  P.forEach((p, i) => {
    const n = uni(p.n), c = uni(p.c), ve = [P[i - 1], P[i + 1]].filter((q) => q && q.sup === p.sup && q.lado === p.lado).map((q) => q.p), e = cruz(n, c), co = clamp(p.cla2d / (2 * PI), 0.2, 1);
    // hacia dónde corre el 1/4 de cuerda, para el derrape de un ala en flecha
    let s = p.s ? V3(p.s) : ve.length === 2 ? ve[1].map((v, k) => v - ve[0][k]) : ve.length ? ve[0].map((v, k) => v - p.p[k]) : e; const se = dot(s, e); flecha[i] = abs(se) > 1e-6 ? clamp(dot(s, c) / se, -3, 3) : 0;
    [px[i], py[i], pz[i]] = p.p; rx[i] = p.p[0] + c[0] * p.cuerda / 2; ry[i] = p.p[1] + c[1] * p.cuerda / 2; rz[i] = p.p[2] + c[2] * p.cuerda / 2; [nx[i], ny[i], nz[i]] = n; [cx[i], cy[i], cz[i]] = c; [ex[i], ey[i], ez[i]] = e;
    [mx[i], my[i], mz[i]] = e; A[i] = p.area; ch[i] = p.cuerda; th[i] = p.th || 0.1; if (p.q) [rx[i], ry[i], rz[i]] = p.q; cm0[i] = p.cm0 ?? -PI * (p.camb || 0); cu.push({ k: p.cla2d, cm: 1, cn: 1, a0: p.a0 || 0, cos: co });
    esAla[i] = /^wing\d?$/.test(String(p.sup)) ? 1 : 0; esD[i] = Mo.delta && esAla[i] ? 1 : 0; if (esAla[i]) Sala += p.area; bmax = Math.max(bmax, 2 * abs(p.p[1]) + p.area / p.cuerda);
    ctl.push((p.mandos || []).map((q) => { const t = timon(q.tau || 0); if (!fnes.includes(q.fn)) fnes.push(q.fn); return { fn: q.fn, tau: q.tau || 0, k: q.k || 0, cm: q.cmd ?? t.cm * q.k, cf: q.tau ? (q.h ? 1 - q.h : t.cf) : 0, cd: 1.7 * (q.h ? 1 - q.h : t.cf) ** 1.38 * (q.tau ? 1 : 0), dcl: q.dcl || 0, dcd: q.dcd || 0 }; }));
  });
  if (!Sala) Sala = A.reduce((a, b) => a + b, 0) || 1; for (const f of fnes) { tim[f] = 0; const z = (Mo.mandos || {})[f]; mandos[f] = z && z.mix && z.tabla ? z : sencillo(f, z); }
  // lo que se quitan unas franjas a otras (W), en la estela (WT) y cómo se reparte lo que suelta cada una (E = (A⁻¹ − 1)/k, de red() en fuerza_calc.js)
  const W = N ? Float64Array.from(Mo.W) : null, WT = N ? Float64Array.from(Mo.D || Mo.WT || Mo.W) : null, E = new Float64Array(N * N), E0 = new Int32Array(N), E1 = new Int32Array(N); let Pi = null, Pr = null, Vr = 1e-9, retraso = () => {};      // (el retraso depende del peso sólo a través de la velocidad: con menos de un 10 % de diferencia, se queda)
  if (N) {
    if (Mo.S) E.set(Mo.S); else { const Q = new Float64Array(N * N), wd = (i) => A[i] / ch[i]; for (let i = 0; i < N; i++) Q[i * N + i] = 1;
    for (let i = 0; i + 1 < N; i++) { const a = P[i], b = P[i + 1]; if (a.sup !== b.sup || a.lado !== b.lado) continue; const l = REPARTE * (ch[i] + ch[i + 1]) / 2, f = l * l / ((wd(i) + wd(i + 1)) / 2); Q[i * N + i] += f / wd(i); Q[i * N + i + 1] -= f / wd(i); Q[(i + 1) * N + i + 1] += f / wd(i + 1); Q[(i + 1) * N + i] -= f / wd(i + 1); }
    const R = inversa(Q, N); for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) E[i * N + j] = (R[i * N + j] - (i === j ? 1 : 0)) / cu[i].k; }
    for (let i = 0; i < N; i++) { let a = i, b = i; for (let j = 0; j < N; j++) if (E[i * N + j] !== 0) { a = Math.min(a, j); b = Math.max(b, j); } E0[i] = a; E1[i] = b; }
    // el retraso, resuelto hacia atrás con el ala pegada: (1 + β + β·W·½ck)⁻¹ — estable con cualquier franja estrecha
    const inv = (b) => { const X = new Float64Array(N * N); for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) X[i * N + j] = (i === j ? 1 + b : 0) + b * W[i * N + j] * 0.5 * ch[j] * cu[j].k; return inversa(X, N).map((v) => v * b); };
    let cmed = 0; for (let i = 0; i < N; i++) if (esAla[i]) cmed += ch[i] * A[i] / Sala; retraso = () => { const Vt = Math.max(5, 1.3 * sqrt(2 * W0 / (RHO * Sala * 1.0))); if (abs(Vt / Vr - 1) < 0.1) return; Vr = Vt; Pr = inv(2 * PASO * Vt / ((o.retraso ?? RETRASO) * (cmed || ch[0]))); }; retraso(); Pi = inv(1e6);
  }

  // hélices: todo por motor. El par del motor a tope, los vatios de fuerza_motor entre las vueltas; con menos palanca, las vueltas que igualan el par de un motor de continua con el de la hélice
  const motores = () => (Mo.motores || []).map((q) => { const G = q.G, n = G.n || 1, D = G.edf ? G.edf / 1000 : (q.D > 2 ? q.D * 0.0254 : q.D) || G.D * 0.0254, Om = (G.rpm0 || (G.edf ? 32000 : 9000)) * PI / 30, dir = uni(q.dir || [1, 0, 0]), lam = G.edf || !G.kv ? 0.75 : clamp(G.rpm0 / (G.kv * G.volt), 0.5, 0.92), J = q.inercia || (G.edf ? 1e-5 : 0.00025 * (D * 1000) ** 2 / 1000 * D * D / 12);
    const Q0 = ETA * G.W0 / n / Om; return { G, p: V3(q.p), dir, D, S: PI * D * D / 4 * (G.edf ? 0.8 : 1), Om, T0: G.T0 / n, W0: G.W0 / n, A0: G.A0 / n, Vc: LEY * G.Vp, lam, J, Q0, giro: G.edf ? 0 : q.giro || 1, edf: !!G.edf, r: 0, T: 0, vi: 0, os: 0, rot: false }; }); let M = motores();
  // qué parte de cada franja baña cada chorro (tubo de 0,8 radios detrás de la hélice) y a cuánto está
  let soplo; const sopla = () => { soplo = []; M.forEach((q, k) => { for (let i = 0; i < N; i++) { const d = [px[i] - q.p[0], py[i] - q.p[1], pz[i] - q.p[2]], a = -dot(d, q.dir); if (a < 0.02 || q.edf) continue; const pr = d.map((v, j) => v + a * q.dir[j]), e = [ex[i], ey[i], ez[i]], b = dot(pr, e), R = 0.4 * q.D, h2 = R * R - dot(pr, pr) + b * b; if (h2 <= 0) continue; const h = sqrt(h2), z = A[i] / ch[i] / 2, f = (Math.min(z, h - b) - Math.max(-z, -h - b)) / (2 * z); if (f > 0) soplo.push({ k, i, f: Math.min(1, f), g: 1 + a / Math.hypot(a, q.D / 2), t: cruz(q.dir, pr) }); } }); }; sopla();
  let Wh, cuerpo; const elCuerpo = () => { const B = Mo.cuerpo || null; Wh = M.length ? M[0].G.Wh : 0; cuerpo = B && { CDA: o.sinOtros ? 0 : B.CDAotros || 0, roce: B.extra || B.roce || [], mM: B.munkM ?? 0.85 * (B.vol || 0), mN: B.munkN ?? 0.85 * (B.vol || 0), la: B.ladeo || 0, tramos: B.tramos || Array.from({ length: 5 }, (_, j) => ({ p: [B.x0 - (j + 0.5) * B.largo / 5, 0, B.z || 0], Sy: B.alto * B.largo / 5, Sz: B.ancho * B.largo / 5 })) }; }; elCuerpo();
  // el suelo: ruedas y puntas. Si no dicen su muelle, el que se hunde 6 mm (ruedas) o 3 mm (puntas) con su parte del peso
  const su = { roza: 0.6, rueda: 0.05, si: true, ...(o.suelo || {}) }; let pts; const apoyos = () => { const nr = Math.max(1, (Mo.tren || []).length); pts = [...(Mo.tren || []).map((q, i) => ({ id: q.id || 'rueda' + (i + 1), p: V3(q.p), R: q.radio || 0, k: q.k || W0 / nr / 0.006, c: q.c, gira: (q.gira || 0) * D2R, freno: !!q.freno, mu: q.mu, rueda: !q.patin, tren: true })), ...(Mo.puntas || []).map((q, i) => ({ id: q.id || 'punta' + (i + 1), p: V3(q.p), tipo: q.tipo || q.id, helice: /helice/.test(q.tipo || q.id), motor: (parseInt(String(q.id).replace(/\D+/, ''), 10) || 1) - 1, R: 0, k: q.k || W0 / 0.006, c: q.c, rueda: false }))];
  for (const q of pts) { if (!(q.c > 0)) { const mm = q.tren ? m / nr : m / 4; q.c = 2 * (q.tren ? 0.55 : 0.7) * sqrt(q.k * mm); } q.F = 0; q.toca = false;
    // masa que «nota» ese punto (lejos del CG el avión gira y ofrece menos): con ella se topan muelle, freno y roce para que un paso de 2 ms nunca se pase de largo
    const [x, y, z] = q.p; q.mz = 1 / (1 / m + y * y / Ixx + x * x / Iyy); q.mt = Math.min(1 / (1 / m + z * z / Ixx + x * x / Izz), 1 / (1 / m + z * z / Iyy + y * y / Izz)); if (!q.tren) q.mz = q.mt = Math.min(q.mz, q.mt); q.c = Math.min(q.c, 2 * sqrt(q.k * q.mz)); } }; apoyos();

  // ---------------- estado
  let pos = [0, 0, -30], v = [0, 0, 0], q = [1, 0, 0, 0], om = [0, 0, 0], t = 0, resto = 0, carga = 1, Wel = 0, roto = null, aire = vientoDe(o.viento), nz1 = 1, nRe = 0; const trim = { ail: 0, ele: 0, rud: 0, thr: 0 };
  const R = new Float64Array(9), Fb = [0, 0, 0], Mb = [0, 0, 0], u0 = [0, 0, 0], g0 = [0, 0, 0], g1 = [0, 0, 0], g2 = [0, 0, 0], sal = [0, 0, 0, 0], H = [0, 0, 0], Qr = [0, 0, 0];
  const matriz = () => { const [a, b, c, d] = q; R[0] = 1 - 2 * (c * c + d * d); R[1] = 2 * (b * c - a * d); R[2] = 2 * (b * d + a * c); R[3] = 2 * (b * c + a * d); R[4] = 1 - 2 * (b * b + d * d); R[5] = 2 * (c * d - a * b); R[6] = 2 * (b * d - a * c); R[7] = 2 * (c * d + a * b); R[8] = 1 - 2 * (b * b + c * c); };
  const aCuerpo = (a, r) => { const x = a[0], y = a[1], z = a[2]; r[0] = R[0] * x + R[3] * y + R[6] * z; r[1] = R[1] * x + R[4] * y + R[7] * z; r[2] = R[2] * x + R[5] * y + R[8] * z; return r; };
  const suma = (fx, fy, fz, x, y, z) => { Fb[0] += fx; Fb[1] += fy; Fb[2] += fz; Mb[0] += y * fz - z * fy; Mb[1] += z * fx - x * fz; Mb[2] += x * fy - y * fx; };

  // timones de cada franja y topes del perfil: cambian despacio, basta cada 1/60 s (los timones, en cada paso)
  function timones(V) {
    const todo = nRe-- <= 0; if (todo) nRe = 7;
    for (let i = 0; i < N; i++) { const p = P[i], c = cu[i]; let da = 0, cm = 0, cd = 0, dcl = 0, sp = 0; cfT[i] = 0; for (const z of ctl[i]) { const d = tim[z.fn]; if (!d) continue; if (z.dcl || z.dcd) { const f = abs(d) / (35 * D2R); sp += z.dcl * f; cd += z.dcd * f; continue; } const e = efecto(d / D2R) * d; da += z.k * z.tau * e; cm += z.cm * e; cd += z.cd * sin(d) ** 2; dcl += PI * z.k * z.tau * e; cfT[i] = z.cf; snT[i] = z.k < 0 ? -sin(d) : sin(d); csT[i] = cos(d); } c.a0 = (p.a0 || 0) - da; cmd[i] = cm; cdp[i] = cd; c.sp = sp;
      if (todo) { const Re = Math.max(1, V) * ch[i] / NU; tmp[i] = 0; cdf[i] = cdFric(th[i], Re); c.t1 = p.clmax ? abs(p.clmax[0]) : clMax(th[i], p.camb || 0, Re, false); c.t2 = p.clmax ? abs(p.clmax[1]) : clMax(th[i], p.camb || 0, Re, true); }
      const x = clamp(dcl, -0.5, 0.5); c.cm = Math.max(0.3, c.t1 + x) * c.cos; c.cn = Math.max(0.3, c.t2 - x) * c.cos; }
  }

  /* Con el aire suelto un perfil es una placa, y su timón, otra más pequeña girada δ: cada trozo empuja 2·sen(su ángulo) a lo largo de su normal, el mismo 2 de PLACA (Hoerner, «Fluid-Dynamic
     Drag»; sumar los dos trozos por separado es una estimación). Da lo que hay que añadir a la placa lisa: pl = [fuerza a través del aire, frenado, momento en 1/4]. s, k = seno y coseno del ángulo del aire.
     Sin esto, pasada la pérdida los mandos no hacían nada, y no había forma de sacar de la barrena a un reactor */
  const pl = [0, 0, 0]; function placaTimon(i, s, k) { const f = cfT[i], S = s * csT[i] + k * snT[i], K = k * csT[i] - s * snT[i]; pl[0] = PLACA * f * (S * K - s * k); pl[1] = PLACA * f * (S * S - s * s); pl[2] = -PLACA * f * (S - s) * (0.75 - f / 2); return pl; }

  /* Fuerza y momento del aire y de la hélice en ejes avión. h = altura del CG (efecto suelo). fijo: el aire inducido no se toca */
  function empujes(h) {
    Fb[0] = Fb[1] = Fb[2] = Mb[0] = Mb[1] = Mb[2] = 0; const V = Math.hypot(u0[0], u0[1], u0[2]), p = om[0], qq = om[1], r = om[2];
    timones(V); const zb = 16 * Math.max(0.02, h) / bmax, gs = h < 3 * bmax ? zb * zb / (1 + zb * zb) : 1;                                    // McCormick: el suelo le quita a la estela parte de lo que baja
    if (N) { def.fill(0); fu.fill(0); }
    // hélices
    for (const k of M) {
      const ra = [u0[0] - (qq * k.p[2] - r * k.p[1]), u0[1] - (r * k.p[0] - p * k.p[2]), u0[2] - (p * k.p[1] - qq * k.p[0])], Va = -dot(ra, k.dir), q2 = 0.5 * RHO * Va * abs(Va) * k.S;
      let T = k.T0 * k.r * (k.r - Math.max(0, Va) / k.Vc); if (T < 0) T = Math.max(T, -0.12 * Math.max(0, q2)); if (k.r < 0.15 && !k.edf) T -= 0.02 * q2 * (1 - k.r / 0.15);          // más deprisa que su paso, o parada, frena (estimación)
      if (k.rot) T = 0; k.T = T; const a = Math.max(0, Va); k.vi = T > 0 ? (-a + sqrt(a * a + 2 * T / (RHO * k.S))) / 2 : 0;                                             // disco: T = 2ρS·vi·(V + vi)
      const Qa = k.Q0 * k.r * k.r; k.os = T > 0 && k.giro ? k.giro * REMOLINO * Math.min(0.3 * k.Om * k.r, Qa / (RHO * k.S * (a + k.vi) * k.D * k.D / 8 + 1e-9)) : 0;
      suma(T * k.dir[0], T * k.dir[1], T * k.dir[2], k.p[0], k.p[1], k.p[2]);
    }
    if (soplo.length && !sinSoplo) for (const z of soplo) { const k = M[z.k]; if (k.vi > 0) { def[z.i] += z.f * z.g * k.vi; tmp[z.i] = z.f * k.os; fu[z.i] = z.k + 1; } }
    // franjas
    for (let i = 0; i < N; i++) {
      const yf = 2 * ry[i] / bmax; let ax = u0[0] - (qq * rz[i] - r * ry[i]) + g1[0] * yf, ay = u0[1] - (r * rx[i] - p * rz[i]) + g1[1] * yf, az = u0[2] - (p * ry[i] - qq * rx[i]) + g1[2] * yf;
      if (fu[i]) { const k = M[fu[i] - 1], d = k.dir, dv = def[i], g = tmp[i], x = px[i] - k.p[0], y = py[i] - k.p[1], z = pz[i] - k.p[2]; ax += -dv * d[0] + g * (d[1] * z - d[2] * y); ay += -dv * d[1] + g * (d[2] * x - d[0] * z); az += -dv * d[2] + g * (d[0] * y - d[1] * x); }
      const un0 = ax * nx[i] + ay * ny[i] + az * nz[i], uc = ax * cx[i] + ay * cy[i] + az * cz[i], us = ax * ex[i] + ay * ey[i] + az * ez[i], un = un0 - gs * w[i], c = cu[i], Vp = sqrt(un0 * un0 + uc * uc);      // (como en alfa(): el ángulo, con lo que baja el aire; la velocidad, la de fuera)
      if (Vp < 1e-3) { gam[i] = 0; sep[i] = 0; dN[i] = 0; continue; }
      const qS = 0.5 * RHO * Vp * Vp * A[i]; let cl, sp, sal2, giro2, cv = 0, pide1 = 0, cmS = 0, cdS = 0;
      if (esD[i]) {
        // delta (Polhamus): la parte de la red sin tope y la del remolino, π·sen²α; las dos empujan a lo largo de n (no hay succión de borde). Pasados 28° se rompe el remolino y a 48° queda una placa
        const X = clamp((un * cos(c.a0) - uc * sin(c.a0)) / Vp, -1, 1), s0 = un0 / Vp, ab = Math.atan2(abs(un0), uc), z = clamp((ab - 28 * D2R) / (20 * D2R), 0, 1), b = z * z * (3 - 2 * z), ca = Math.max(0, cos(ab));
        cl = c.k * X * (1 - b); cv = (cl * ca + PI * s0 * abs(s0) * (1 - b) + PLACA * s0 * b); if (b > 0 && cfT[i]) { const q = placaTimon(i, s0, uc / Vp); cv += b * (q[0] * uc / Vp + q[1] * s0); cmS = b * q[2]; } sp = b; sal2 = 0; giro2 = b; suma(qS * cv * nx[i], qS * cv * ny[i], qS * cv * nz[i], px[i], py[i], pz[i]);
      } else if (uc > 0) { const X = clamp((un * cos(c.a0) - uc * sin(c.a0)) / Vp, -1, 1), lin = c.k * X; curva(X, c, sal); pide1 = lin; cl = sal[0] + rep[i]; if (c.sp) cl += c.sp * (1 - sal[2]) * clamp(cl * 4, 0, 1); sp = suelta(sal[0], lin); sal2 = sin(sal[3]) ** 2; giro2 = sal[2]; dN[i] = lin - sal[0]; if (giro2 > 0 && cfT[i]) { const q = placaTimon(i, sin(sal[3]) * (X < 0 ? -1 : 1), cos(sal[3])); cl += giro2 * q[0] * c.cos; cdS = giro2 * q[1]; cmS = giro2 * q[2]; } }
      else { const s = un0 / Vp, k = uc / Vp; cl = PLACA * s * k * c.cos; sp = 1; sal2 = s * s; giro2 = 1; dN[i] = 0; if (cfT[i]) { const q = placaTimon(i, s, k); cl += q[0] * c.cos; cdS = q[1]; cmS = q[2]; } }                              // el aire le llega por detrás: una placa
      sep[i] = sp; gam[i] = 0.5 * ch[i] * cl * Vp; const u2 = Math.min(1.5, (pide1 > 0 ? pide1 / c.cm : pide1 / c.cn) ** 2), cd = cdf[i] * (1 + 0.5 * u2) + sp * PLACA * sal2 + cdS + cdp[i] * (1 - giro2);
      const f = !flecha[i] ? 1 : clamp(1 - us * flecha[i] / Math.max(0.2 * Vp, abs(uc)), 0.2, 2), L = esD[i] ? 0 : qS * cl * f / Vp, Va = sqrt(Vp * Vp + us * us), D = (qS * cd + (esD[i] ? 0 : RHO * gam[i] * gs * wT[i] * A[i] / ch[i])) / Va;      // F = ρΓ(V × l) y resistencia inducida en la estela
      suma(L * (uc * nx[i] - un0 * cx[i]) + D * ax, L * (uc * ny[i] - un0 * cy[i]) + D * ay, L * (uc * nz[i] - un0 * cz[i]) + D * az, px[i], py[i], pz[i]);
      const cm = qS * ch[i] * ((uc > 0 ? (cm0[i] + cmd[i]) * (1 - 0.5 * sp) : 0) - 0.2 * giro2 * (esD[i] ? cv * 0.5 : cl) + cmS); Mb[0] += cm * mx[i]; Mb[1] += cm * my[i]; Mb[2] += cm * mz[i];      // suelta, la fuerza se va 0,2 cuerdas atrás (= alfa())
    }
    // cuerpo: fricción (m.extra de fuerza_geo.js), el momento de Munk, que tira del morro hacia fuera, y el empuje de costado
    if (cuerpo) {
      let S = cuerpo.CDA; for (const z of cuerpo.roce) S += z.S * 0.074 / Math.max(V * z.L / NU, 20000) ** 0.2 * (z.k || 1); const f = 0.5 * RHO * V * S; suma(f * u0[0], f * u0[1], f * u0[2], 0, 0, 0);
      const U = -u0[0]; if (U > 0) { Mb[1] += RHO * cuerpo.mM * U * -u0[2]; Mb[2] -= RHO * cuerpo.mN * U * -u0[1]; Mb[0] += 0.5 * RHO * U * cuerpo.la * -u0[1]; }
      for (const z of cuerpo.tramos) { const [x, y, c] = z.p, vy = u0[1] - (r * x - p * c), vz = u0[2] - (p * y - qq * x), a = 0.5 * RHO * 1.1 * Math.hypot(vy, vz); suma(0, a * vy * z.Sy, a * vz * z.Sz, x, y, c); }
    }
  }
  let sinSoplo = false, hubo = false, turno = 0;      // (el aire inducido, un paso sí y otro no: cambia despacio y es lo que más cuesta)
  // el aire que se quitan las franjas, con su retraso (X = Pr) o ya asentado (X = Pi)
  function inducida(X, f = 1) {
    for (let i = 0; i < N; i++) { let a = -w[i], b = 0; const k = i * N; for (let j = 0; j < N; j++) { a += W[k + j] * gam[j]; b += WT[k + j] * gam[j]; } wT[i] = b; tmp[i] = a; }
    let hay = false; for (let j = 0; j < N; j++) if (dN[j] > 1e-5 || dN[j] < -1e-5) { hay = true; break; }
    // lo que suelta una franja se reparte con sus vecinas (REPARTE): cl = curva(x) − k·ΣS·e, con e = k·x − curva(x). Es la misma cuenta que alfa(), donde k·x − cl = A⁻¹·e
    if (hay) { for (let i = 0; i < N; i++) { let a = 0; const k = i * N; for (let j = E0[i]; j <= E1[i]; j++) a += E[k + j] * dN[j]; rep[i] = -cu[i].k * a; } hubo = true; } else if (hubo) { rep.fill(0); hubo = false; }
    let big = 0; for (let i = 0; i < N; i++) { let a = 0; const k = i * N; for (let j = 0; j < N; j++) a += X[k + j] * tmp[j]; w[i] += f * a; big = Math.max(big, abs(a)); } return big;
  }
  function miraAire() { aire.f(pos[0], pos[1], -pos[2], t, g0); const a = [g0[0] - v[0], g0[1] - v[1], g0[2] - v[2]]; aCuerpo(a, u0); if (o.viento && aire.v > 0 && o.viento.racha > 0) { const d = bmax / 2; aire.f(pos[0] + R[1] * d, pos[1] + R[4] * d, -(pos[2] + R[7] * d), t, g2); g1[0] = g2[0] - g0[0]; g1[1] = g2[1] - g0[1]; g1[2] = g2[2] - g0[2]; aCuerpo([...g1], g1); } else g1[0] = g1[1] = g1[2] = 0; }

  // ---------------- suelo: muelle, amortiguador y rozamiento (Coulomb, suavizado por debajo de 0,12 m/s)
  let enSuelo = false, frenar = 0;
  function suelo() {
    enSuelo = false; if (!su.si || -pos[2] > 2 * bmax + 2) { for (const c of pts) { c.F = 0; c.toca = false; } return; }
    let tocan = 0; for (const c of pts) { c.d = pos[2] + R[6] * c.p[0] + R[7] * c.p[1] + R[8] * c.p[2] + c.R; c.F = 0; if (c.d > 0) tocan++; else c.toca = false; } if (!tocan) return; tocan = Math.max(1, tocan);
    for (const c of pts) {
      if (!(c.d > 0)) continue; if (c.helice) { const k = M[c.motor] || M[0]; if (k && k.r > 0.12 && c.d > 0.012 && !asentando) k.rot = true; if (!k || k.rot) continue; } const d = c.d, x = R[0] * c.p[0] + R[1] * c.p[1] + R[2] * c.p[2], y = R[3] * c.p[0] + R[4] * c.p[1] + R[5] * c.p[2], z = d - pos[2], kk = Math.min(c.k, 0.15 * c.mz / (PASO * PASO * tocan)), cc = Math.min(c.c, 0.4 * c.mz / (PASO * tocan)), vis = 0.3 * c.mt / (PASO * tocan);
      const wx = R[0] * om[0] + R[1] * om[1] + R[2] * om[2], wy = R[3] * om[0] + R[4] * om[1] + R[5] * om[2], wz = R[6] * om[0] + R[7] * om[1] + R[8] * om[2], vx = v[0] + wy * z - wz * y, vy = v[1] + wz * x - wx * z, vz = v[2] + wx * y - wy * x;
      if (!c.toca) { c.toca = true; golpe(c, vz, Math.hypot(vx, vy)); } const Nn = clamp(kk * (c.helice ? Math.min(d, 0.012) : d) + cc * vz, 0, 60 * W0) * (c.helice ? 0.1 : 1); c.F = Nn; enSuelo = true; let fx, fy; const vh = Math.hypot(vx, vy);
      if (c.rueda) { const a = c.gira * clamp((pal.rud || 0) + trim.rud, -1, 1), hx = R[0] * cos(a) + R[1] * sin(a), hy = R[3] * cos(a) + R[4] * sin(a), hl = Math.hypot(hx, hy) || 1, ax = hx / hl, ay = hy / hl, vl = vx * ax + vy * ay, vt = -vx * ay + vy * ax, mu = su.rueda + (c.freno ? 0.45 * frenar : 0), fl = -Math.min(vis, mu * Nn / (abs(vl) + 0.12)) * vl, ft = -Math.min(vis, (c.mu ?? su.roza) * Nn / (abs(vt) + 0.12 + 0.05 * abs(vl))) * vt; fx = fl * ax - ft * ay; fy = fl * ay + ft * ax; }
      else { const f = -Math.min(vis, (c.mu ?? su.roza) * Nn / (vh + 0.12)); fx = f * vx; fy = f * vy; }
      const b = aCuerpo([fx, fy, -Nn], Qr), e = aCuerpo([x, y, z], g2); suma(b[0], b[1], b[2], e[0], e[1], e[2]);
    }
  }
  /* Con qué se rompe (estimación): una rueda cayendo a más de 3,2 m/s (medio metro de altura); cualquier otra cosa, a más de 3. La hélice no sostiene: si gira y se mete más de 12 mm, se rompe ella y el motor se para */
  function golpe(c, vz, vh) {
    if (c.helice || roto || asentando) return; const lim = c.tren ? 3.2 : 3;
    if (vz > lim) roto = { que: c.id, V: Math.hypot(vz, vh), Vz: vz, donde: [pos[0], pos[1]], t };
  }
  // de las palancas (con su compensación) a los grados de cada mando
  const orden = {}, quiere = (f, L, tr) => { for (const k of PAL) { const x = (+L[k] || 0) + (tr ? +tr[k] || 0 : 0); orden[k] = k === 'flap' || k === 'spoiler' ? clamp(x, 0, 1) : clamp(x, -1, 1); } return pide(mandos[f], orden) * D2R; };
  let asentando = false; const pal = { ail: 0, ele: 0, rud: 0, thr: 0, flap: 0 };

  function unPaso(h) {
    // servos: cada uno a su velocidad
    for (const f of fnes) { const vm = (mandos[f].vel || 400) * D2R * h, d = (roto ? 0 : quiere(f, pal, trim)) - tim[f]; tim[f] += clamp(d, -vm, vm); }
    // motores
    H[0] = H[1] = H[2] = 0; Qr[0] = Qr[1] = Qr[2] = 0; let pot = 0; const flojo = carga > 0.1 ? 1 : carga > 0 ? 0.35 + 6.5 * carga : 0, pares = [0, 0, 0];
    for (const k of M) {
      const x = roto || k.rot ? 0 : clamp(pal.thr || 0, 0, 1) * flojo, qm = x < 0.02 ? 0 : clamp((x - k.lam * k.r) / (1 - k.lam), 0, 2), a = k.J * k.Om, rate = k.edf ? 0 : k.Q0 / a;      // par del motor / par a tope, y el de la hélice r²
      const r0 = k.r; if (k.edf) k.r += (x - k.r) * Math.min(1, h / 0.45); else { const g = rate * (x < 0.02 ? 2 * k.r + 0.3 : k.lam / (1 - k.lam) + 2 * k.r); k.r = clamp(k.r + h * rate * (qm - k.r * k.r - (x < 0.02 ? 0.15 * k.r : 0)) / (1 + h * g), 0, 1); }
      if (k.rot) k.r = 0; pot += k.W0 * (x < 0.02 ? 0 : k.r ** 3); if (k.giro) { const par = -k.giro * (k.Q0 * r0 * r0 + a * (k.r - r0) / h); for (let j = 0; j < 3; j++) { pares[j] += par * k.dir[j]; H[j] += k.giro * a * k.r * k.dir[j]; } }
    }
    Wel = pot; if (Wh) carga = Math.max(0, carga - pot * h / (Wh * 3600));
    matriz(); miraAire(); empujes(-pos[2]); if (N && (turno ^= 1)) inducida(Pr); nz1 = -Fb[2] / W0; Mb[0] += pares[0]; Mb[1] += pares[1]; Mb[2] += pares[2]; suelo();
    // Traslación: con la fuerza de este paso, exacta si es constante. Con el suelo tocando, velocidad primero (semi-implícito)
    const ax = (R[0] * Fb[0] + R[1] * Fb[1] + R[2] * Fb[2]) / m, ay = (R[3] * Fb[0] + R[4] * Fb[1] + R[5] * Fb[2]) / m, az = (R[6] * Fb[0] + R[7] * Fb[1] + R[8] * Fb[2]) / m + G9, k = enSuelo ? 1 : 0.5;
    pos[0] += h * (v[0] + k * h * ax); pos[1] += h * (v[1] + k * h * ay); pos[2] += h * (v[2] + k * h * az); v[0] += h * ax; v[1] += h * ay; v[2] += h * az;
    giraRK(h); t += h;
  }
  // Giro: I·ω' = M − ω × (I·ω + H), H = lo que gira la hélice; q' = ½·q⊗ω. Runge-Kutta 4 con el momento quieto en el paso
  function der(s, d) {
    const p = s[0], y = s[1], r = s[2], hx = Ixx * p - Ixz * r + H[0], hy = Iyy * y + H[1], hz = Izz * r - Ixz * p + H[2], a = Mb[0] - (y * hz - r * hy), b = Mb[1] - (r * hx - p * hz), c = Mb[2] - (p * hy - y * hx);
    d[0] = (Izz * a + Ixz * c) * dI; d[1] = b / Iyy; d[2] = (Ixz * a + Ixx * c) * dI; const w0 = s[3], x = s[4], j = s[5], z = s[6]; d[3] = -0.5 * (x * p + j * y + z * r); d[4] = 0.5 * (w0 * p + j * r - z * y); d[5] = 0.5 * (w0 * y + z * p - x * r); d[6] = 0.5 * (w0 * r + x * y - j * p);
  }
  const s0 = new Float64Array(7), s1 = new Float64Array(7), k1 = new Float64Array(7), k2 = new Float64Array(7), k3 = new Float64Array(7), k4 = new Float64Array(7);
  function giraRK(h) {
    s0[0] = om[0]; s0[1] = om[1]; s0[2] = om[2]; for (let i = 0; i < 4; i++) s0[3 + i] = q[i]; der(s0, k1); for (let i = 0; i < 7; i++) s1[i] = s0[i] + h / 2 * k1[i]; der(s1, k2); for (let i = 0; i < 7; i++) s1[i] = s0[i] + h / 2 * k2[i]; der(s1, k3); for (let i = 0; i < 7; i++) s1[i] = s0[i] + h * k3[i]; der(s1, k4);
    for (let i = 0; i < 7; i++) s0[i] += h / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]); om[0] = s0[0]; om[1] = s0[1]; om[2] = s0[2]; if (enSuelo) { const [a, b, c, d] = q, k = h / 2, [x, y, z] = om; s0[3] = a - k * (b * x + c * y + d * z); s0[4] = b + k * (a * x + c * z - d * y); s0[5] = c + k * (a * y + d * x - b * z); s0[6] = d + k * (a * z + b * y - c * x); } const l = 1 / Math.hypot(s0[3], s0[4], s0[5], s0[6]); for (let i = 0; i < 4; i++) q[i] = s0[3 + i] * l;
  }

  // ---------------- en régimen: fuerzas con el aire ya asentado, y volar recto
  function prueba(z = {}) {
    const V = z.V || 10, a = z.a || 0, b = z.b || 0, g = [v, om, q, pos].map((x) => [...x]), r0 = M.map((k) => k.r), t0 = { ...tim }, wa = Float64Array.from(w), wt = Float64Array.from(wT), ss = sinSoplo; sinSoplo = z.soplo === false;
    for (const f of fnes) tim[f] = z.rad ? (z.mandos || {})[f] || 0 : quiere(f, z.mandos || {}); M.forEach((k) => { k.r = z.r || 0; }); om = z.w ? [...z.w] : [0, 0, 0]; u0[0] = -V * cos(a) * cos(b); u0[1] = -V * sin(b); u0[2] = -V * sin(a) * cos(b); g1[0] = g1[1] = g1[2] = 0; nRe = 0;
    let e = 1, n = 0, f = 1; const h = z.h ?? 1e3; empujes(h); for (; n < (z.it || 60) && e > 1e-5 * V; n++) { const e1 = inducida(Pi, f); if (e1 > 0.9 * e && f > 0.1) f *= 0.7; e = e1; nRe = 1; empujes(h); } if (N) inducida(Pi, 0); nRe = 1; empujes(h);
    let T = 0, TQ = [0, 0, 0]; for (const k of M) { T += k.T; if (k.giro) for (let j = 0; j < 3; j++) TQ[j] -= k.giro * k.Q0 * k.r * k.r * k.dir[j]; }
    const F = [...Fb], Q = Mb.map((x, j) => x + TQ[j]), d = [cos(a) * cos(b), sin(b), sin(a) * cos(b)], out = { F, M: Q, L: F[0] * sin(a) - F[2] * cos(a), D: -dot(F, d), T, sep: Array.from(sep), gam: Array.from(gam), w: Array.from(w), n, e };
    sinSoplo = ss; [v, om, q, pos] = g; M.forEach((k, i) => { k.r = r0[i]; }); Object.assign(tim, t0); nRe = 0; if (!z.deja) { w.set(wa); wT.set(wt); } return out;
  }
  // velocidad mínima: el mayor empuje del ala que se puede sostener con el mando de profundidad (la palanca que deja el morro quieto en cada ángulo). En un delta, hasta 20°
  let vmin = 0; function minima() {
    if (vmin) return vmin; if (!N) return 1; let cl = 0, baja = 0; const V = 11, S = 0.5 * RHO * V * V, con = tieneF('ele'), ww = Float64Array.from(w), wt = Float64Array.from(wT); w.fill(0); wT.fill(0);
    for (let g = 4; g <= 20 && baja < 2; g += 2) { const z = { V, a: g * D2R, it: 25, deja: true }, a = prueba(z); let L = a.L; if (con) { const s = a.M[1] < 0 ? 0.5 : -0.5, b = prueba({ ...z, mandos: { ele: s } }), f = a.M[1] / (a.M[1] - b.M[1]); if (!(f >= 0 && f <= 2)) break; L += f * (b.L - a.L); } if (L / S > cl) { cl = L / S; baja = 0; } else baja++; }
    w.set(ww); wT.set(wt); return (vmin = cl > 0 ? sqrt(2 * W0 / (RHO * cl)) : 10);
  }
  const rDe = (x, k) => { if (k.edf) return x; const a = 1 - k.lam; return (-k.lam + sqrt(k.lam * k.lam + 4 * a * x)) / (2 * a); }, palDe = (r, k) => k.edf ? r : (1 - k.lam) * r * r + k.lam * r;      // palanca ↔ vueltas con el avión en régimen
  function tieneF(f) { return ctl.some((L) => L.some((c) => c.tau && mandos[c.fn].mix[f])); }
  /* Volar recto a V: ángulo, mandos y gas para llevar una senda dada (que = {gamma}, 0 = nivelado) o la senda que sale con unas vueltas dadas (que = {r}; 0 o true = planeando). Newton con las seis ecuaciones. x = [α, ele, vueltas o γ, ail, rud, alabeo] */
  function busca(V, que = !M.length) {
    const plano = que === true || (!!que && que.r !== undefined), rf = plano && que.r ? que.r : 0, gf = (que && que.gamma) || 0;
    const x = [0.05, 0, plano ? (rf ? 0.1 : -0.1) : clamp(V / M[0].Vc + 0.3, 0.5, 1.4), 0, 0, 0], qS = 0.5 * RHO * V * V * Sala, esc = [qS, qS, W0, qS * bmax * 0.2, qS * bmax * 0.2, qS * bmax * 0.2], tiene = ['ele', 'ail', 'rud'].map(tieneF);
    const res = (y) => { const g = plano ? y[2] : gf, th2 = y[0] + g, r = prueba({ V, a: y[0], r: plano ? rf : Math.max(0, y[2]), mandos: { ele: y[1], ail: y[3], rud: y[4] }, it: 14, deja: true }), f = y[5]; return [(r.F[0] - W0 * sin(th2)) / W0, (r.F[1] + W0 * cos(th2) * sin(f)) / W0, (r.F[2] + W0 * cos(th2) * cos(f)) / W0, r.M[0] / esc[3], r.M[1] / esc[4], r.M[2] / esc[5]]; };
    const v0 = [1, tiene[0], 1, tiene[1], tiene[2], 1].map((b, i) => (b ? i : -1)).filter((i) => i >= 0), ec = [0, 2, ...(tiene[0] ? [4] : []), ...(tiene[1] ? [3] : []), ...(tiene[2] ? [5] : []), 1], n = v0.length; let f = res(x), e = 1;
    for (let it = 0; it < 25; it++) {
      e = Math.max(...ec.map((i) => abs(f[i]))); if (e < 1e-4) break; const J = new Float64Array(n * n); v0.forEach((i, c) => { const y = [...x], d = i === 0 ? 0.004 : 0.01; y[i] += d; const g = res(y); ec.forEach((k, l) => { J[l * n + c] = (g[k] - f[k]) / d; }); });
      let I; try { I = inversa(J, n); } catch { break; } let big = 0; const dx = v0.map((i, c) => { let s = 0; for (let k = 0; k < n; k++) s -= I[c * n + k] * f[ec[k]]; big = Math.max(big, abs(s) / (i === 0 ? 0.08 : 0.35)); return s; }); v0.forEach((i, c) => { x[i] += dx[c] / Math.max(1, big); }); x[0] = clamp(x[0], -0.3, 0.6); for (const i of [1, 3, 4]) x[i] = clamp(x[i], -1.5, 1.5); if (!plano) x[2] = clamp(x[2], Math.min(1.9, V / M[0].Vc + 0.02), 2); else x[2] = clamp(x[2], -1.2, 1.2); f = res(x);
    }
    return { ok: e < 2e-3 && abs(x[1]) <= 1 && (plano || x[2] <= 1), V, a: x[0], ele: x[1], ail: x[3], rud: x[4], fi: x[5], r: plano ? rf : x[2], gamma: plano ? x[2] : gf, gas: plano && !rf ? 0 : clamp(palDe(Math.min(1, plano ? rf : x[2]), M[0]), 0, 1), e };
  }
  function mejorRecta(V) {
    let z = V || 1.4 * minima(), r = null; for (let k = 0; k < 7; k++) { w.fill(0); wT.fill(0); r = busca(z); if (!r.ok && M.length && r.r > 1) { w.fill(0); r = busca(z, true); } if (r.ok || V) break; z *= k % 2 ? 0.72 : 1.18; } return r;
  }
  /* Deja el avión volando recto a V (si no se dice, a 1,5 veces la mínima) y las palancas compensadas → {ok, V, a, gas, ele, …}: `gas` es donde hay que tener la palanca */
  function recta(V, x = {}) {
    const r = mejorRecta(V), rb = (x.rumbo || 0) * D2R; Object.assign(trim, { ele: clamp(r.ele, -1, 1), ail: clamp(r.ail, -1, 1), rud: clamp(r.rud, -1, 1) }); q = deEuler(r.fi, r.a + r.gamma, rb); pos = x.pos ? [...x.pos] : [0, 0, -(x.alt || 30)]; matriz();
    const g = aire.f(pos[0], pos[1], -pos[2], t, [0, 0, 0]), vb = [cos(r.a) * r.V, 0, sin(r.a) * r.V]; v = [0, 1, 2].map((i) => R[3 * i] * vb[0] + R[3 * i + 2] * vb[2] + g[i]); om = [0, 0, 0]; M.forEach((k) => { k.r = Math.min(1, r.r); }); for (const f of fnes) tim[f] = quiere(f, trim); pal.thr = r.gas; roto = null; resto = 0; nRe = 0;
    prueba({ V: r.V, a: r.a, r: Math.min(1, r.r), mandos: { ...trim }, deja: true }); foto(); return r;
  }
  /* Colocarlo: 'pista' (posado y quieto, al principio de la pista), 'mano' (lanzado a la altura del hombro) o 'vuelo'. Sin motor, o sin ruedas ni flotadores (un patín no cuenta), 'pista' = 'mano'. Con pos/vel/q/w, tal cual */
  function pon(e = {}) {
    for (const k in pal) pal[k] = 0; roto = null; t = 0; resto = 0; turno = 0; carga = e.bateria ?? 1; for (const k of M) { k.rot = false; k.r = 0; } for (const f of fnes) tim[f] = 0; om = [0, 0, 0]; w.fill(0); wT.fill(0); for (const c of pts) c.toca = false; let modo = e.modo || (e.vel || e.q || e.w || !N ? 'libre' : 'vuelo'); if (modo === 'pista' && (!M.length || !((Mo.tren || []).some((c) => !c.patin) || ((Mo.tren || []).length && (Mo.avisos || []).some((a) => a.id === 'agua'))))) modo = 'mano'; S.modo = modo;
    if (modo === 'libre') { pos = V3(e.pos, [0, 0, -30]); v = V3(e.vel); q = e.q ? [...e.q] : [1, 0, 0, 0]; om = V3(e.w); foto(); return null; }
    if (modo === 'vuelo') return recta(e.V, { alt: e.alt || 30, pos: e.pos, rumbo: e.rumbo });
    const r = mejorRecta(), rb = (e.rumbo || 0) * D2R; Object.assign(trim, { ele: clamp(r.ele, -1, 1), ail: clamp(r.ail, -1, 1), rud: clamp(r.rud, -1, 1) }); w.fill(0); wT.fill(0);
    if (modo === 'mano') {
      // Como lo lanza una persona: el morro unos 8° por encima de la senda de subida, a 1,35 veces la mínima (un brazo no pasa de unos 16 m/s) y con el gas de una subida de 14° (a tope si no llega).
      // Queda compensado para ESA subida: soltando las palancas sube solo. Sin motor, nivelado y a planear
      const V = clamp(1.35 * minima(), 6, 16), sube = (z) => { w.fill(0); wT.fill(0); return busca(V, z); }; let c = r; if (M.length) { c = sube({ gamma: 14 * D2R }); if (!c.ok || c.r > 0.97) { const b = sube({ r: 0.97 }); if (b.ok || !c.ok) c = b; } if (!c.ok) c = { ...r, r: 0.97, gas: palDe(0.97, M[0]), gamma: 0.1 }; } else c = sube(true);
      Object.assign(trim, { ele: clamp(c.ele, -1, 1), ail: clamp(c.ail, -1, 1), rud: clamp(c.rud, -1, 1) }); const gl = M.length ? clamp(c.gamma, 0, 14 * D2R) : 0; q = deEuler(c.fi, c.a + gl, rb); pos = [e.pos ? e.pos[0] : 0, e.pos ? e.pos[1] : 0, -1.9]; matriz(); const g = aire.f(pos[0], pos[1], 1.9, 0, [0, 0, 0]);
      v = [cos(rb) * V * cos(gl) + g[0], sin(rb) * V * cos(gl) + g[1], -V * sin(gl) + g[2]]; for (const f of fnes) tim[f] = quiere(f, trim); M.forEach((k) => { k.r = Math.min(1, c.r); }); pal.thr = c.gas; prueba({ V, a: c.a, r: Math.min(1, c.r), mandos: { ...trim }, deja: true }); foto(); return { ...c, V };
    }
    // en la pista: se deja caer despacio hasta que se quede quieto
    let z = -1e9; const cab = Mo.parado ? Mo.parado.cabeceo : 0; for (const c of pts) if (c.tren) z = Math.max(z, (c.p[2] + 0) * cos(cab) - c.p[0] * sin(cab) + c.R); q = deEuler(0, cab, rb); pos = [e.pos ? e.pos[0] : -60, e.pos ? e.pos[1] : 0, -z]; v = [0, 0, 0]; const a0 = aire, tr = { ...trim }; aire = vientoDe(null); asentando = true; Object.assign(pal, { ail: 0, ele: 0, rud: 0, thr: 0, flap: 0 }); trim.ail = trim.ele = trim.rud = 0; const p0 = [pos[0], pos[1]];
    for (let i = 0; i < 1920; i++) { unPaso(PASO); om[2] = 0; if (i % 2) { for (let j = 0; j < 3; j++) { v[j] *= 0.985; om[j] *= 0.985; } } if (i > 240 && Math.hypot(...v) < 2e-3 && Math.hypot(...om) < 2e-3) break; }
    aire = a0; asentando = false; Object.assign(trim, tr); v = [0, 0, 0]; om = [0, 0, 0]; pos[0] = p0[0]; pos[1] = p0[1]; const a = euler(q); q = deEuler(a[0], a[1], rb); t = 0; carga = e.bateria ?? 1; for (const f of fnes) tim[f] = 0; foto(); return { ...r, gas: 0 };
  }

  // ---------------- lo que se enseña
  const es = { t: 0, pos: [0, 0, 0], q: [1, 0, 0, 0], vel: [0, 0, 0], w: [0, 0, 0], gas: 0, rpm: [], bateria: 1, minutos: null, A: 0, aoa: 0, beta: 0, V: 0, Vsuelo: 0, alt: 0, sep, pierde: 0, tim, mandos: {}, contactos: [], enSuelo: false, roto: null, helice: true, g: 1, viento: [0, 0, 0], empuje: 0 };
  function foto() {
    matriz(); miraAire(); es.t = t; for (let i = 0; i < 3; i++) { es.pos[i] = pos[i] + resto * v[i]; es.vel[i] = v[i]; es.w[i] = om[i]; es.viento[i] = g0[i]; }
    const h = resto / 2, d = [-(q[1] * om[0] + q[2] * om[1] + q[3] * om[2]), q[0] * om[0] + q[2] * om[2] - q[3] * om[1], q[0] * om[1] + q[3] * om[0] - q[1] * om[2], q[0] * om[2] + q[1] * om[1] - q[2] * om[0]], l = Math.hypot(...q.map((x, i) => x + h * d[i])); for (let i = 0; i < 4; i++) es.q[i] = (q[i] + h * d[i]) / l;      // hasta el instante exacto que se pidió
    es.V = Math.hypot(u0[0], u0[1], u0[2]); es.aoa = es.V > 0.5 ? Math.atan2(-u0[2], -u0[0]) : 0; es.beta = es.V > 0.5 ? Math.asin(clamp(-u0[1] / es.V, -1, 1)) : 0; es.Vsuelo = Math.hypot(v[0], v[1]); es.alt = -es.pos[2];
    es.gas = pal.thr || 0; es.rpm = M.map((k) => k.r * k.Om * 30 / PI); es.empuje = M.reduce((a, k) => a + k.T, 0); es.helice = !M.some((k) => k.rot); es.bateria = carga; es.A = M.length ? Wel / (M[0].G.volt || 11) : 0; es.minutos = Wel > 1 && Wh ? Math.max(0, carga - 0.2) * Wh * 60 / Wel : null;
    let a = 0; for (let i = 0; i < N; i++) if (esAla[i]) a += sep[i] * A[i]; es.pierde = es.V > 2 ? a / Sala : 0; for (const f of fnes) es.mandos[f] = tim[f] / D2R; es.contactos = pts.filter((c) => c.F > 0).map((c) => ({ id: c.id, p: c.p, F: c.F })); es.enSuelo = enSuelo; es.roto = roto; es.g = nz1; return es;
  }
  /* Otro peso, otro equipo u otra hélice con el avión en el aire (Mo2 de rapido() o modelo(), del MISMO avión) → true; false si es otra geometría: entonces, crea() de nuevo.
     El centro de gravedad se corre dentro del avión: pos y vel pasan a ser las del centro nuevo, y así ningún punto del avión salta ni cambia de velocidad (cuerpo rígido: v2 = v1 + ω × r); lo que se
     añade llega ya con la velocidad del avión. Siguen igual el giro, los mandos, la compensación (se nota en la palanca, como de verdad), el gas, las vueltas del motor y la parte de batería gastada */
  function cambia(Mo2) {
    if (!Mo2 || !(Mo2.masa > 0) || !Mo2.I.every(Number.isFinite) || !Mo2.cg.every(Number.isFinite) || (Mo2.paneles || []).length !== N || (Mo2.motores || []).length !== M.length || Mo2.paneles.some((p, i) => p.id !== P[i].id || abs(p.cuerda - ch[i]) > 1e-5)) return false;
    const a = Mo.cg, b = Mo2.cg, d = [(a[0] - b[0]) / 1000, (b[1] - a[1]) / 1000, (a[2] - b[2]) / 1000], wr = cruz(om, d); matriz();
    for (let i = 0; i < 3; i++) { pos[i] += R[3 * i] * d[0] + R[3 * i + 1] * d[1] + R[3 * i + 2] * d[2]; v[i] += R[3 * i] * wr[0] + R[3 * i + 1] * wr[1] + R[3 * i + 2] * wr[2]; }
    Mo = Mo2; masa(); Mo.paneles.forEach((p, i) => { const c = [cx[i], cy[i], cz[i]]; [px[i], py[i], pz[i]] = p.p; [rx[i], ry[i], rz[i]] = p.q || p.p.map((x, k) => x + c[k] * ch[i] / 2); });
    const antes = M; M = motores(); M.forEach((k, i) => { const z = antes[i], igual = z.G.D === k.G.D && z.G.P === k.G.P; k.r = clamp(z.r * z.Om / k.Om, 0, 1); k.T = z.T; k.vi = z.vi; k.os = z.os; k.rot = z.rot && igual; });      // (una hélice nueva no está rota)
    sopla(); elCuerpo(); retraso(); const p0 = new Map(pts.map((c) => [c.id, c])); apoyos(); for (const c of pts) { const z = p0.get(c.id); if (z) { c.F = z.F; c.toca = z.toca; } }
    vmin = 0; nRe = 0; Object.assign(S.masas, { masa: m, W0 }); foto(); return true;
  }
  const S = {
    estado: es, trim, modo: '', recta, pon, prueba, minima, busca, dt: PASO,
    paso(dt, md = {}) { for (const f in md) if (typeof md[f] === 'number' && Number.isFinite(md[f])) pal[f] = md[f]; frenar = clamp(+md.freno || 0, 0, 1); if (md.gasCorte) pal.thr = 0; resto += clamp(dt, 0, 0.1); while (resto >= PASO - 1e-9) { unPaso(PASO); resto -= PASO; } if (resto < 0) resto = 0; return foto(); },
    viento(x) { o.viento = x; aire = vientoDe(x); },
    masas: { masa: m, Sala, b: bmax, W0 }, cambia,
  };
  S.inicio = pon(o.estado || {}); return S;
}
