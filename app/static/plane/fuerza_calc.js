// Taller de aviones RC — «Ver la fuerza del ala»: red de vórtices (vortex lattice) en JavaScript puro. Sin DOM, sin three.js y sin importar nada:
// corre igual en un Web Worker (fuerza_worker.js), en la página y en node (docs/avion/tests/test_fuerza.mjs, con los casos publicados).
// Qué es: el ala se parte en cuadros; en cada cuadro va un remolino en herradura (1/4 del cuadro) y se pide que el aire no la atraviese en los 3/4.
// Qué NO es: CFD. Aire sin viscosidad, estela recta, sin fuselaje, hélice ni derivas; no vale en pérdida ni con remolinos de borde de ataque (deltas).
// Lo que no sale de la red va aparte y a la vista: tope de cada perfil (clMax), fricción (cdFric) y cómo suelta un perfil pasado su tope (curva).
// Dos cuentas con la misma red: flight() = recta, para volar recto; alfa() = franja a franja con la curva de cada perfil, para pasar el límite.
// Unidades: m, kg, s, radianes. X hacia la cola, Y a la derecha, Z arriba (como geom.js). Sólo la mitad derecha: la izquierda es su espejo.
export const RHO = 1.225, NU = 1.5e-5, G9 = 9.81, NC = 6;
const PI = Math.PI, D2R = PI / 180, T_TIP = 0.97;                       // el último 3 % de la punta no decide (cuerdas diminutas en puntas redondas)

// ------------------------------------------------------------------ red
// velocidad en P de una herradura A→B (Γ = 1) con las patas hacia +X; e2 = radio² del núcleo de las patas (0 en la propia superficie)
function horse(P, A, B, e2, out) {
  let u = 0, v = 0, w = 0;
  const ax = P[0] - A[0], ay = P[1] - A[1], az = P[2] - A[2], bx = P[0] - B[0], by = P[1] - B[1], bz = P[2] - B[2], ra = Math.hypot(ax, ay, az), rb = Math.hypot(bx, by, bz);
  const cx = ay * bz - az * by, cy = az * bx - ax * bz, cz = ax * by - ay * bx, c2 = cx * cx + cy * cy + cz * cz, lx = ax - bx, ly = ay - by, lz = az - bz;
  const core = e2 * (lx * lx + ly * ly + lz * lz);
  if (c2 + core > 1e-16) {
    const k = (lx * (ax / ra - bx / rb) + ly * (ay / ra - by / rb) + lz * (az / ra - bz / rb)) / (c2 + core);
    u += k * cx; v += k * cy; w += k * cz;
  }
  let h = ay * ay + az * az + e2, k = (1 + ax / ra) / h;                 // pata que llega por A: viene del infinito
  if (h > 1e-16) { v += k * az; w -= k * ay; }
  h = by * by + bz * bz + e2; k = (1 + bx / rb) / h;                     // pata que se va por B
  if (h > 1e-16) { v -= k * bz; w += k * by; }
  out[0] = u / (4 * PI); out[1] = v / (4 * PI); out[2] = w / (4 * PI);
}
// Gauss con pivote y varias columnas a la derecha
function solve(A, R, n) {
  const m = R.length;
  for (let k = 0; k < n; k++) {
    let p = k, big = Math.abs(A[k * n + k]);
    for (let i = k + 1; i < n; i++) { const a = Math.abs(A[i * n + k]); if (a > big) { big = a; p = i; } }
    if (!(big > 1e-12)) throw new Error('singular');
    if (p !== k) { for (let j = k; j < n; j++) { const t = A[k * n + j]; A[k * n + j] = A[p * n + j]; A[p * n + j] = t; } for (const r of R) { const t = r[k]; r[k] = r[p]; r[p] = t; } }
    const d = 1 / A[k * n + k];
    for (let i = k + 1; i < n; i++) {
      const f = A[i * n + k] * d; if (f === 0) continue;
      for (let j = k + 1; j < n; j++) A[i * n + j] -= f * A[k * n + j];
      for (let q = 0; q < m; q++) { const z = R[q][k]; if (z !== 0) R[q][i] -= f * z; }
    }
  }
  for (const r of R) for (let i = n - 1; i >= 0; i--) { let s = r[i]; for (let j = i + 1; j < n; j++) s -= A[i * n + j] * r[j]; r[i] = s / A[i * n + i]; }
}
// ángulo de sustentación nula de una línea media vista por la red en 2D (pendientes en los 3/4 de cada cuadro): se corrige con el exacto del perfil
const A2 = new Map();
export function alpha0Net(slopes) {
  const n = slopes.length;
  if (!A2.has(n)) { const A = new Float64Array(n * n), one = new Float64Array(n).fill(1); for (let j = 0; j < n; j++) for (let k = 0; k < n; k++) A[j * n + k] = 1 / (2 * PI * ((j - k + 0.5) / n)); A2.set(n, [A, one]); }
  const [A, one] = A2.get(n), r1 = Float64Array.from(one), r2 = Float64Array.from(slopes);
  solve(A.slice(), [r1, r2], n);
  return r2.reduce((a, b) => a + b, 0) / r1.reduce((a, b) => a + b, 0);
}

/* m = {surfs: [{id, lift, strips: [{a: [LE, TE], b: [LE, TE], t, c, slopes[NC], a0 (rad, exacto del perfil), hinge (0..1 | null), th, camb}]}], xcg}
   a = borde de dentro, b = borde de fuera. → base lineal: la circulación de cualquier vuelo es cosα·(G0 + δ·Gd) + senα·G1 (V = 1) */
export function lattice(m, nc = NC) {
  const P = [], strips = [];
  // la última franja se queda a 1/4 de su ancho de la punta (Hough 1973): con pocas franjas da ya el resultado de muchas
  const inset = (q) => ({ ...q, b: q.b.map((p, k) => p.map((v, i) => v + (q.a[k][i] - v) * 0.25)) });
  m.surfs.forEach((s, si) => s.strips.forEach((q0, k0) => {
    const q = k0 === s.strips.length - 1 && s.tip !== false ? inset(q0) : q0, w = Math.hypot(q.b[0][1] - q.a[0][1], q.b[0][2] - q.a[0][2]), at = (e, x) => [0, 1, 2].map((i) => e[0][i] + (e[1][i] - e[0][i]) * x), mid = (x) => { const p = at(q.a, x), r = at(q.b, x); return [0, 1, 2].map((i) => (p[i] + r[i]) / 2); };
    const c0 = mid(0), c1 = mid(1), ch = Math.hypot(c1[0] - c0[0], c1[1] - c0[1], c1[2] - c0[2]), cv = [0, 1, 2].map((i) => (c1[i] - c0[i]) / ch), qa = at(q.a, 0.25), qb = at(q.b, 0.25);
    let sv = [0, 1, 2].map((i) => qb[i] - qa[i]); const len = Math.hypot(...sv);
    let n0 = [cv[1] * sv[2] - cv[2] * sv[1], cv[2] * sv[0] - cv[0] * sv[2], cv[0] * sv[1] - cv[1] * sv[0]]; const nl = Math.hypot(...n0); n0 = n0.map((v) => v / nl);
    const slopes = q.slopes || new Array(nc).fill(0), fix = q.a0 == null ? 0 : q.a0 - alpha0Net(slopes), i0 = P.length;
    for (let k = 0; k < nc; k++) {
      const x = (k + 0.25) / nc, sl = slopes[k] + fix, f = q.hinge == null ? 0 : Math.min(1, Math.max(0, (k + 1) - q.hinge * nc));
      P.push({ A: at(q.a, x), B: at(q.b, x), C: mid((k + 0.75) / nc), n: n0.map((v, i) => v - sl * cv[i]), nd: f * cv[0], si, w });
    }
    strips.push({ si, i0, w, c: ch, t: q.t, dy: q.b[0][1] - q.a[0][1], cosL: Math.min(1, w / len), n: [n0[1], n0[2]], A: [qa[1], qa[2]], B: [qb[1], qb[2]], y: (qa[1] + qb[1]) / 2, th: q.th || 0.1, camb: q.camb || 0, hinge: q.hinge ?? null, a0: q.a0 || 0, cmax: q.cmax ?? null, lift: s.lift !== false });
  }));
  const n = P.length, M = new Float64Array(n * n), R0 = new Float64Array(n), R1 = new Float64Array(n), Rd = new Float64Array(n), v = [0, 0, 0], u = [0, 0, 0];
  for (let i = 0; i < n; i++) {
    const p = P[i], C = p.C, Cm = [C[0], -C[1], C[2]];
    for (let j = 0; j < n; j++) {
      const q = P[j], e2 = q.si === p.si ? 0 : (0.5 * Math.max(q.w, p.w)) ** 2;
      horse(C, q.A, q.B, e2, v); horse(Cm, q.A, q.B, e2, u);
      M[i * n + j] = (v[0] + u[0]) * p.n[0] + (v[1] - u[1]) * p.n[1] + (v[2] + u[2]) * p.n[2];
    }
    R0[i] = -p.n[0]; R1[i] = -p.n[2]; Rd[i] = -p.nd;
  }
  const hasD = Rd.some((x) => x !== 0);
  // y una columna por franja: qué pasa en todas si ESA franja ve el aire un radián más de frente (lo que usa alfa() para «soltarla»)
  const Rs = strips.map((s) => { const r = new Float64Array(n); r.fill(-1, s.i0, s.i0 + nc); return r; });
  solve(M, hasD ? [R0, R1, Rd, ...Rs] : [R0, R1, ...Rs], n);
  // por franjas: suma de Γ; y del avión entero (dos lados): sustentación/q y momento/q respecto del CG (+ = levanta el morro)
  const G = [R0, R1, Rd].map((r) => strips.map((s) => { let a = 0; for (let k = 0; k < nc; k++) a += r[s.i0 + k]; return a; }));
  const L = [0, 0, 0], X = [0, 0, 0];
  [R0, R1, Rd].forEach((r, b) => P.forEach((p, i) => { const f = 4 * r[i] * (p.B[1] - p.A[1]); L[b] += f; X[b] += f * (p.A[0] + p.B[0]) / 2; }));
  // plano de Trefftz (la estela, lejos): W[i][j] = aire que baja en la franja i por la j
  const ns = strips.length, W = new Float64Array(ns * ns), K = new Float64Array(ns * ns), XK = new Float64Array(ns);
  Rs.forEach((r, j) => { strips.forEach((s, i) => { let a = 0; for (let k = 0; k < nc; k++) a += r[s.i0 + k]; K[i * ns + j] = a; }); P.forEach((p, i) => { XK[j] += 2 * r[i] * (p.B[1] - p.A[1]) * (p.A[0] + p.B[0]); }); });
  let Sref = 0, cc = 0; m.surfs.forEach((s) => { if (s.lift !== false) for (const q of s.strips) { const a = q.a[1][0] - q.a[0][0], b = q.b[1][0] - q.b[0][0], dy = q.b[0][1] - q.a[0][1]; Sref += dy * (a + b); cc += 2 * dy * (a * a + a * b + b * b) / 3; } });
  strips.forEach((s, i) => {
    const y = (s.A[0] + s.B[0]) / 2, z = (s.A[1] + s.B[1]) / 2;
    strips.forEach((q, j) => {
      const e2 = q.si === s.si ? 0 : (0.5 * Math.max(q.w, s.w)) ** 2; let vy = 0, vz = 0;
      for (const [Q, sg, my] of [[q.A, -1, 1], [q.B, 1, 1], [q.A, 1, -1], [q.B, -1, -1]]) { const ry = y - my * Q[0], rz = z - Q[1], r2 = ry * ry + rz * rz + e2; if (r2 > 1e-14) { vy -= sg * rz / r2; vz += sg * ry / r2; } }
      W[i * ns + j] = -(vy * s.n[0] + vz * s.n[1]) / (2 * PI);
    });
  });
  return { G, L, X, W, K, XK, Sref, mac: cc / Sref, delta: !!m.delta, strips, xcg: m.xcg, hasD, np: X[1] / L[1], surfs: m.surfs.map((s) => ({ id: s.id, lift: s.lift !== false })) };
}

// ------------------------------------------------------------------ lo que la red no sabe: tope del perfil y fricción (estimaciones declaradas)
/* Tope de sustentación de un perfil por grosor (th) y curvatura (camb), en fracción de la cuerda, y tamaño·velocidad (Re). Recta ajustada a mano y
   comparada con medidas en túnel de la Universidad de Illinois (UIUC LSAT vol. 3): ver test_fuerza.mjs. Error típico: ± 10 %. */
export function clMax(th, camb, Re, neg = false) {
  const t = Math.min(13, Math.max(2, th * 100)), k = Math.min(9, Math.max(-6, camb * 100)) * (neg ? -1 : 1);
  return Math.max(0.35, (0.55 + 0.033 * t + 0.11 * k) * Math.min(1.12, Math.max(0.8, (Math.max(Re, 5000) / 150000) ** 0.05)));
}
// placa plana turbulenta por las dos caras, con el grosor; sube cuando el ala se acerca a su tope
export const cdFric = (th, Re) => 2 * 0.074 / Math.max(Re, 20000) ** 0.2 * (1 + 2 * th);
const flapTau = (h) => { const q = Math.acos(1 - 2 * Math.min(1, Math.max(0, h))); return 1 - (q - Math.sin(q)) / PI; };

// ------------------------------------------------------------------ un vuelo concreto
/* Vuelo nivelado a V (m/s): ángulo α y timón δ con los que la sustentación iguala al peso y el morro no se mueve. Sin timón útil, sólo α */
export function trim(B, V, kg) {
  const q = 0.5 * RHO * V * V, need = kg * G9 / q, M = B.L.map((l, i) => B.xcg * l - B.X[i]);
  let ca = 1, t = 0, dl = 0, trimmed = B.hasD;
  for (let k = 0; k < 8; k++) {
    const r = need / ca - B.L[0], det = B.L[1] * M[2] - B.L[2] * M[1];
    if (trimmed && Math.abs(det) > 1e-12) { t = (r * M[2] + B.L[2] * M[0]) / det; dl = (-B.L[1] * M[0] - r * M[1]) / det; if (Math.abs(dl) > 25 * D2R) { dl = Math.sign(dl) * 25 * D2R; trimmed = false; t = (r - dl * B.L[2]) / B.L[1]; } }
    else t = (r - dl * B.L[2]) / B.L[1];
    ca = 1 / Math.sqrt(1 + t * t);
  }
  return { a: Math.atan(t), d: dl, trimmed };
}
export function flight(B, V, kg, extra = [], fix = null) {
  const T = fix || trim(B, V, kg), ca = Math.cos(T.a), sa = Math.sin(T.a), q = 0.5 * RHO * V * V, ns = B.strips.length, g = new Float64Array(ns), st = [];
  let L = 0, Df = 0, Di = 0, top = 0, topAll = 0;
  for (let i = 0; i < ns; i++) g[i] = ca * (B.G[0][i] + T.d * B.G[2][i]) + sa * B.G[1][i];
  for (let i = 0; i < ns; i++) {
    const s = B.strips[i], Re = V * s.c / NU, cl = 2 * g[i] / s.c, dcl = s.hinge == null ? 0 : PI * flapTau(s.hinge) * T.d * (cl < 0 ? -1 : 1);
    const cm = Math.max(0.3, clMax(s.th, s.camb, Re, cl < 0) + Math.min(0.5, Math.max(-0.5, dcl))) * s.cosL, u = Math.abs(cl) / cm;
    let w = 0; for (let j = 0; j < ns; j++) w += B.W[i * ns + j] * g[j];
    Di += 2 * g[i] * w * s.w; Df += 2 * cdFric(s.th, Re) * (1 + 0.5 * Math.min(1.5, u * u)) * s.c * s.w; L += 4 * g[i] * s.dy;
    if (s.t <= T_TIP) { if (s.lift) top = Math.max(top, u); topAll = Math.max(topAll, u); }
    st.push({ si: s.si, t: s.t, y: s.y, c: s.c, cl, u, N: 2 * g[i] * q });            // N = newtons por metro de ala
  }
  for (const e of extra) Df += e.S * (e.wing ? 2 : 1) * 0.074 / Math.max(V * e.L / NU, 20000) ** 0.2 * (e.k || 1);
  return { V, a: T.a, d: T.d, trimmed: T.trimmed, strips: st, L: L * q, Di: Di * q, Df: Df * q, LD: L / (Di + Df), top, topAll, CLS: L, CDiS: Di };
}
// ------------------------------------------------------------------ pasado el límite: la misma red, franja a franja y con la curva de cada perfil
/* Método del «decambering» (Mukherjee y Gopalarathnam, J. Aircraft 43(3), 2006): a la franja que ya no da lo que pide la red se le quita ángulo hasta que
   lo que da coincide con la curva de su perfil al ángulo que de verdad ve; quitárselo a una cambia el aire de todas (B.K).
   La CURVA es una estimación con la forma de lo medido (Clark Y, UIUC LSAT vol. 3; NACA 44XX, SERI/STR-217-2559): recta hasta el 55 % del tope, redondeo
   hasta el tope y, en los 12° siguientes, bajada hasta la de una placa plana inclinada. */
const REDONDO = 0.55, CAE = 12 * D2R, PLACA = 2, REPARTE = 0.5;         // REPARTE: lo que suelta una franja se nota a su lado en esta parte de la cuerda
/* x = seno del ángulo que ve el perfil desde el de sustentación nula; c = {k: pendiente, cm, cn: topes por arriba y por abajo, a0} → o = [cl, pendiente, caída 0..1, ángulo de verdad] */
function curva(x, c, o) {
  const s = x < 0 ? -1 : 1, X = Math.abs(x), cm = s > 0 ? c.cm : c.cn, x1 = REDONDO * cm / c.k, xp = (2 - REDONDO) * cm / c.k, al = Math.asin(Math.min(1, X)) + s * c.a0;
  o[2] = 0; o[3] = al;
  if (X <= x1) { o[0] = c.k * x; o[1] = c.k; return o; }
  if (X <= xp) { const e = xp - X, q = c.k * c.k / (4 * (1 - REDONDO) * cm); o[0] = s * (cm - q * e * e); o[1] = 2 * q * e; return o; }
  const z = Math.min(1, (X - xp) / CAE), w = z * z * (3 - 2 * z), dw = z < 1 ? 6 * z * (1 - z) / CAE : 0, p = PLACA * Math.sin(al) * Math.cos(al) * c.cos, dp = X < 0.999 ? PLACA * Math.cos(2 * al) * c.cos / Math.sqrt(1 - X * X) : 0;
  o[0] = s * (cm + w * (p - cm)); o[1] = w * dp + dw * (p - cm); o[2] = w; return o;
}
// parte de la cuerda con el aire suelto que corresponde a esa pérdida de fuerza (Kirchhoff: cl = recta·((1 + √pegado)/2)²)
const suelta = (cl, lin) => { if (Math.abs(lin) < 1e-9) return 0; const p = Math.min(1, Math.max(0, 2 * Math.sqrt(Math.max(0, cl / lin)) - 1)); return 1 - p * p; };
// lo que sólo depende del avión, una vez: M reparte lo que suelta cada franja y dice cuánto cambia el ángulo que ven las demás (H)
const REDES = new WeakMap();
function red(B) {
  if (REDES.has(B)) return REDES.get(B);
  const n = B.strips.length, k = B.strips.map((s) => 2 * PI * s.cosL), A = new Float64Array(n * n), cols = Array.from({ length: n }, (_, j) => { const r = new Float64Array(n); r[j] = 1; return r; });
  for (let i = 0; i < n; i++) A[i * n + i] = 1;
  for (let i = 0; i + 1 < n; i++) { const p = B.strips[i], q = B.strips[i + 1]; if (p.si !== q.si) continue; const l = REPARTE * (p.c + q.c) / 2, f = l * l / ((p.w + q.w) / 2); A[i * n + i] += f / p.w; A[i * n + i + 1] -= f / p.w; A[(i + 1) * n + i + 1] += f / q.w; A[(i + 1) * n + i] -= f / q.w; }
  solve(A, cols, n);
  const S = new Float64Array(n * n), Q = new Float64Array(n * n), H = new Float64Array(n * n);
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) S[i * n + j] = cols[j][i] / k[i];                    // ángulo que se le quita a i por lo que pierde j
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { let v = 0; for (let q = 0; q < n; q++) v += B.K[i * n + q] * S[q * n + j]; Q[i * n + j] = 2 * v / B.strips[i].c; H[i * n + j] = S[i * n + j] - Q[i * n + j] / k[i]; }
  const o = { n, k, S, Q, H }; REDES.set(B, o); return o;
}
/* El avión a V (m/s) con el morro a `a` rad (como flight().a) y el timón a d: lo que da de verdad cada franja, también pasado su tope.
   Como flight(): strips {si, t, y, c, cl, u, N} (u = lo que se le pide / su tope: sigue creciendo después de soltar) y además sep (parte de la cuerda con el
   aire suelto: 0 pegado … 1 suelto; en su tope va por 0,56). Del avión: CL, CD = CDi + CDf (CDf lleva la fricción y lo que frena el aire suelto), L y D en N, Cm
   (alrededor del CG, + levanta el morro). Referencias: Sref (alas, sin la cola) y mac. En un delta no hay tope que valga: sale la recta y delta = true. */
export function alfa(B, V, a, d = 0, extra = [], x0 = null) {
  const R = red(B), { n, k, Q, H, S } = R, ca = Math.cos(a), sa = Math.sin(a), q = 0.5 * RHO * V * V, lin = new Float64Array(n), cu = [], o = [0, 0, 0, 0];
  for (let i = 0; i < n; i++) {
    const s = B.strips[i], Re = V * s.c / NU, tau = s.hinge == null ? 0 : flapTau(s.hinge), dcl = PI * tau * d, top = (neg) => (s.cmax ?? Math.max(0.3, clMax(s.th, s.camb, Re, neg) + Math.min(0.5, Math.max(-0.5, neg ? -dcl : dcl)))) * s.cosL;
    lin[i] = 2 * (ca * (B.G[0][i] + d * B.G[2][i]) + sa * B.G[1][i]) / s.c; cu.push({ k: k[i], cm: top(false), cn: top(true), a0: s.a0 - tau * d, cos: s.cosL });
  }
  // x = lin/k + H·(k·x − curva(x)): Newton con freno; antes del tope no hay nada que resolver
  const x = Float64Array.from(lin, (v, i) => (x0 ? x0[i] : v / k[i])), e = new Float64Array(n), de = new Float64Array(n), F = new Float64Array(n), y = new Float64Array(n);
  const resid = (z) => { let m = 0; for (let i = 0; i < n; i++) { curva(z[i], cu[i], o); e[i] = k[i] * z[i] - o[0]; de[i] = k[i] - o[1]; } for (let i = 0; i < n; i++) { let v = z[i] - lin[i] / k[i]; for (let j = 0; j < n; j++) if (e[j] !== 0) v -= H[i * n + j] * e[j]; F[i] = v; m += v * v; } return Math.sqrt(m / n); };
  let r = B.delta ? 0 : resid(x), it = 0;
  for (; it < 40 && r > 1e-9; it++) {
    const J = new Float64Array(n * n), b = Float64Array.from(F); for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) J[i * n + j] = (i === j ? 1 : 0) - H[i * n + j] * de[j];
    try { solve(J, [b], n); } catch { b.set(F); }
    let big = 0; for (const v of b) big = Math.max(big, Math.abs(v));
    let f = Math.min(1, 0.15 / big), r1 = r;
    for (let h = 0; h < 8; h++, f /= 2) { for (let i = 0; i < n; i++) y[i] = x[i] - f * b[i]; r1 = resid(y); if (r1 < r) break; }
    x.set(y); r = r1;
  }
  const g = new Float64Array(n), st = []; let L = 0, X = ca * (B.X[0] + d * B.X[2]) + sa * B.X[1], Df = 0, Di = 0, Ds = 0, top = 0;
  if (B.delta) e.fill(0);
  for (let i = 0; i < n; i++) { let v = lin[i], w = 0; for (let j = 0; j < n; j++) if (e[j] !== 0) { v -= Q[i * n + j] * e[j]; w += S[i * n + j] * e[j]; } g[i] = v * B.strips[i].c / 2; X -= B.XK[i] * w; }
  for (let i = 0; i < n; i++) {
    const s = B.strips[i], c = cu[i], Re = V * s.c / NU, cl = 2 * g[i] / s.c, u = Math.abs(k[i] * x[i]) / (x[i] < 0 ? c.cn : c.cm); curva(x[i], c, o);
    const sep = B.delta ? 0 : suelta(o[0], k[i] * x[i]), frena = sep * PLACA * Math.sin(o[3]) ** 2;
    let w = 0; for (let j = 0; j < n; j++) w += B.W[i * n + j] * g[j];
    Di += 2 * g[i] * w * s.w; Df += 2 * cdFric(s.th, Re) * (1 + 0.5 * Math.min(1.5, u * u)) * s.c * s.w; Ds += 2 * frena * s.c * s.w; L += 4 * g[i] * s.dy;
    if (!B.delta) X += o[2] * 0.2 * s.c * 4 * g[i] * s.dy;                                                // suelta, la fuerza se va hacia el medio de la cuerda (estimación)
    if (s.lift && s.t <= T_TIP) top = Math.max(top, u);
    st.push({ si: s.si, t: s.t, y: s.y, c: s.c, cl, u, N: 2 * g[i] * q, sep });
  }
  for (const z of extra) Df += z.S * (z.wing ? 2 : 1) * 0.074 / Math.max(V * z.L / NU, 20000) ** 0.2 * (z.k || 1);
  Df += Ds; const A = B.Sref;
  return { V, a, d, strips: st, CL: L / A, CD: (Di + Df) / A, CDi: Di / A, CDf: Df / A, CDs: Ds / A, Cm: (B.xcg * L - X) / (A * B.mac), Sref: A, mac: B.mac, L: L * q, D: (Di + Df) * q, top, delta: B.delta, ok: r <= 1e-6, it, x };
}
// ángulo al que alfa() sostiene kg a esa velocidad (con el timón quieto en d), o null si ni en su máximo llega
export function nivel(B, V, kg, extra = [], d = 0) {
  const P = polar(B, V, extra, d), W = kg * G9; let lo = P.a0, hi = P.aMax ?? 30 * D2R; if (alfa(B, V, hi, d, extra).L < W) return null;
  for (let k = 0; k < 22; k++) { const m = (lo + hi) / 2; if (alfa(B, V, m, d, extra).L < W) lo = m; else hi = m; } return hi;
}
/* La curva entera, de −8° a 30° (rad): {pts: [{a, CL, CD}], aMax, CLmax, a0: ángulo sin sustentación, cla: pendiente por radián en la parte recta}. Delta: sin máximo (null) */
const CURVAS = new WeakMap();
export function polar(B, V, extra = [], d = 0) {
  let C = CURVAS.get(B); if (!C) CURVAS.set(B, C = new Map());
  const key = `${V.toFixed(3)}|${d.toFixed(5)}|${extra.reduce((s, z) => s + z.S * (z.k || 1) * (z.wing ? 2 : 1), 0).toFixed(6)}`; if (C.has(key)) return C.get(key);
  const at = (a) => alfa(B, V, a, d, extra), pts = []; for (let g = -8; g <= 30; g++) { const f = at(g * D2R); pts.push({ a: f.a, CL: f.CL, CD: f.CD }); }
  const cla = B.L[1] / B.Sref, a0 = -Math.atan((B.L[0] + d * B.L[2]) / B.L[1]), out = { pts, aMax: null, CLmax: null, a0, cla };
  if (!B.delta) {
    let i = 1; while (i < pts.length - 1 && !(pts[i].a > a0 && pts[i].CL >= pts[i - 1].CL && pts[i].CL > pts[i + 1].CL)) i++;
    let lo = pts[i - 1].a, hi = pts[Math.min(i + 1, pts.length - 1)].a; for (let h = 0; h < 14; h++) { const p = lo + (hi - lo) * 0.382, r = lo + (hi - lo) * 0.618; if (at(p).CL < at(r).CL) lo = p; else hi = r; }
    out.aMax = (lo + hi) / 2; out.CLmax = at(out.aMax).CL;
  }
  if (C.size > 60) C.clear(); C.set(key, out); return out;
}
// velocidad a la que la primera zona llega a su tope
export function stallV(B, kg, extra) {
  let lo = 1, hi = 80;
  if (flight(B, hi, kg, extra).top > 1) return null;
  for (let k = 0; k < 40; k++) { const m = (lo + hi) / 2; if (flight(B, m, kg, extra).top > 1) lo = m; else hi = m; }
  return hi;
}
export function bestGlide(B, kg, vs, extra) {
  let best = null; for (let k = 0; k <= 60; k++) { const f = flight(B, vs * (1.1 + 1.9 * k / 60), kg, extra); if (!best || f.LD > best.LD) best = f; }
  return best;
}
/* Qué cede antes, con el avión al borde (velocidad vs): lo más cargado de cada superficie en el centro, a media ala y en la punta (1 = su tope) */
export function zones(B, vs, kg, extra) {
  const f = flight(B, vs, kg, extra);
  return B.surfs.map((s, si) => { const z = [0, 0, 0]; for (const q of f.strips) if (q.si === si && q.t <= T_TIP) { const k = q.t < 0.4 ? 0 : q.t < 0.7 ? 1 : 2; z[k] = Math.max(z[k], q.u); } return { id: s.id, lift: s.lift, z, top: Math.max(...z) }; });
}
export function analyse(m) {
  // (delta: la velocidad mínima la pone la fórmula de siempre, que aquí no se sabe cuándo cede)
  const B = lattice(m), vs = m.delta ? m.stall_kmh / 3.6 : stallV(B, m.kg, m.extra);
  return { B, vs, best: vs ? (({ V, LD }) => ({ V, LD }))(bestGlide(B, m.kg, vs, m.extra)) : null, zones: vs ? zones(B, vs, m.kg, m.extra) : [] };
}
