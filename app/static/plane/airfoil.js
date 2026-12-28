// Taller de aviones RC — matemática de perfiles alares (sin DOM ni three.js, se puede probar con node).
// Perfil normalizado: xa 0 = borde de ataque, 1 = borde de fuga; za = espesor (arriba +).
// Remuestreo común con el servidor (mech3d/aircraft.py: resample): 80 puntos por cara con espaciado coseno,
// perfil girado para que la cuerda LE→TE quede horizontal, LE en (0,0), TE en (1,0), borde de fuga cerrado.

export const M_SIDE = 79;              // intervalos → 80 puntos por cara (NPTS del servidor)

export function cosineXs(m = M_SIDE) {
  const xs = [];
  for (let i = 0; i <= m; i++) xs.push((1 - Math.cos(Math.PI * i / m)) / 2);
  return xs;
}

// «naca:2412» → '2412'; también reconoce «naca2412-il» (perfil de airfoiltools) para usarlo de aproximación
export function nacaCode(id, loose = false) {
  const s = String(id || '').toLowerCase();
  let m = s.match(/^naca:(\d{4})$/);
  if (m) return m[1];
  if (loose) { m = s.match(/^naca(\d{4})(?:-il)?$/); if (m) return m[1]; }
  return null;
}

// NACA de 4 dígitos con borde de fuga cerrado, en orden Selig (TE → extradós → LE → intradós → TE); n puntos por cara como el servidor
export function naca4(code, n = 200) {
  const s = String(code).replace(/\D/g, '').padStart(4, '0').slice(-4);
  const m = +s[0] / 100, p = +s[1] / 10, t = +s.slice(2) / 100;
  const up = [], lo = [];
  for (let i = 0; i < n; i++) {
    const x = (1 - Math.cos(Math.PI * i / (n - 1))) / 2;
    const yt = 5 * t * (0.2969 * Math.sqrt(x) - 0.1260 * x - 0.3516 * x * x + 0.2843 * x ** 3 - 0.1036 * x ** 4);
    let yc = 0, dy = 0;
    if (m > 0 && p > 0) {
      if (x < p) { yc = m / (p * p) * (2 * p * x - x * x); dy = 2 * m / (p * p) * (p - x); }
      else { yc = m / ((1 - p) ** 2) * (1 - 2 * p + 2 * p * x - x * x); dy = 2 * m / ((1 - p) ** 2) * (p - x); }
    }
    const th = Math.atan(dy);
    up.push([x - yt * Math.sin(th), yc + yt * Math.cos(th)]);
    lo.push([x + yt * Math.sin(th), yc - yt * Math.cos(th)]);
  }
  return [...up.reverse(), ...lo.slice(1)];
}

// lleva x a [0, 1] (sólo traslada y escala; no gira el perfil)
export function normalizePts(pts) {
  let x0 = Infinity, x1 = -Infinity;
  for (const p of pts) { if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; }
  const c = x1 - x0;
  if (!(c > 0)) return pts.map((p) => [p[0], p[1]]);
  if (Math.abs(x0) < 1e-6 && Math.abs(x1 - 1) < 1e-6) return pts.map((p) => [p[0], p[1]]);
  return pts.map((p) => [(p[0] - x0) / c, p[1] / c]);
}

// separa extradós e intradós (cada uno de LE a TE). Si el archivo viene al revés, los intercambia.
export function splitSurfaces(pts) {
  let iLE = 0;
  for (let i = 1; i < pts.length; i++) if (pts[i][0] < pts[iLE][0]) iLE = i;
  let a = pts.slice(0, iLE + 1).reverse(), b = pts.slice(iLE);
  const mean = (s) => s.reduce((acc, p) => acc + p[1], 0) / Math.max(1, s.length);
  if (a.length > 1 && b.length > 1 && mean(a) < mean(b)) [a, b] = [b, a];
  return { up: a, lo: b };
}

function interpSide(s, x) {
  if (!s.length) return 0;
  if (x <= s[0][0]) return s[0][1];
  if (x >= s[s.length - 1][0]) return s[s.length - 1][1];
  let lo = 0, hi = s.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (s[mid][0] <= x) lo = mid; else hi = mid; }
  const a = s[lo], b = s[hi], u = (x - a[0]) / (b[0] - a[0] || 1);
  return a[1] + (b[1] - a[1]) * u;
}

// sólo los puntos con x creciente (como _mono del servidor)
function mono(side) {
  const out = [side[0]];
  for (let k = 1; k < side.length; k++) if (side[k][0] > out[out.length - 1][0] + 1e-9) out.push(side[k]);
  return out;
}

// remuestreo: {xs, up, lo} (z del extradós/intradós en cada xs). Igual que resample() del servidor.
export function resample(pts, m = M_SIDE) {
  const P = [];
  for (const p of pts || []) {
    const q = [+p[0], +p[1]];
    if (!Number.isFinite(q[0]) || !Number.isFinite(q[1])) continue;
    if (!P.length || Math.hypot(q[0] - P[P.length - 1][0], q[1] - P[P.length - 1][1]) > 1e-9) P.push(q);
  }
  let i = 0;
  for (let k = 1; k < P.length; k++) if (P[k][0] < P[i][0]) i = k;
  let a, b;
  if (P.length >= 5 && i > 0 && i < P.length - 1) {
    const le = P[i], te = [(P[0][0] + P[P.length - 1][0]) / 2, (P[0][1] + P[P.length - 1][1]) / 2];
    const vx = te[0] - le[0], vy = te[1] - le[1], ch = Math.hypot(vx, vy) || 1, ang = Math.atan2(vy, vx);
    const ca = Math.cos(-ang), sa = Math.sin(-ang);
    const Q = P.map((p) => { const x = p[0] - le[0], y = p[1] - le[1]; return [(x * ca - y * sa) / ch, (x * sa + y * ca) / ch]; });
    a = Q.slice(0, i + 1).reverse(); b = Q.slice(i);
    const mean = (s) => s.reduce((acc, p) => acc + p[1], 0) / s.length;
    if (mean(a) < mean(b)) [a, b] = [b, a];
  } else ({ up: a, lo: b } = splitSurfaces(normalizePts(P.length ? P : naca4('0012'))));
  const su = mono(a), sl = mono(b);
  const xs = cosineXs(m);
  const U = xs.map((x) => interpSide(su, x)), L = xs.map((x) => interpSide(sl, x));
  const zm = (U[m] + L[m]) / 2, du = U[m] - zm, dl = L[m] - zm;
  for (let k = 0; k <= m; k++) { U[k] -= du * xs[k]; L[k] -= dl * xs[k]; }
  U[0] = 0; L[0] = 0;
  for (let k = 0; k <= m; k++) if (L[k] > U[k]) L[k] = U[k];
  return { xs, up: U, lo: L };
}

// mezcla lineal raíz → punta (mismo número de puntos)
export function blendRes(a, b, t) {
  if (!b || b === a || t <= 0) return a;
  if (t >= 1) return b;
  return { xs: a.xs, up: a.up.map((u, i) => u + (b.up[i] - u) * t), lo: a.lo.map((l, i) => l + (b.lo[i] - l) * t) };
}

// z normalizada del perfil en xa (cara 'up' o 'lo'; 'mid' = línea media)
export function zAt(res, xa, side = 'up') {
  const xs = res.xs, n = xs.length - 1;
  const x = Math.min(1, Math.max(0, xa));
  let lo = 0, hi = n;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
  const u = (x - xs[lo]) / (xs[hi] - xs[lo] || 1);
  const f = (arr) => arr[lo] + (arr[hi] - arr[lo]) * u;
  if (side === 'mid') return (f(res.up) + f(res.lo)) / 2;
  return side === 'lo' ? f(res.lo) : f(res.up);
}

// área de la sección (cuerda 1) entre xa0 y xa1
export function areaBetween(res, xa0 = 0, xa1 = 1) {
  const n = 60; let s = 0, prev = null;
  for (let i = 0; i <= n; i++) {
    const x = xa0 + (xa1 - xa0) * i / n, h = zAt(res, x, 'up') - zAt(res, x, 'lo');
    if (prev !== null) s += (prev + h) / 2 * (xa1 - xa0) / n;
    prev = h;
  }
  return s;
}

// espesor y combadura máximos (en % de la cuerda) y dónde están
export function afStats(res) {
  let t = 0, tx = 0, c = 0, cx = 0;
  res.xs.forEach((x, i) => {
    const th = res.up[i] - res.lo[i], cm = (res.up[i] + res.lo[i]) / 2;
    if (th > t) { t = th; tx = x; }
    if (Math.abs(cm) > Math.abs(c)) { c = cm; cx = x; }
  });
  const r1 = (v) => Math.round(v * 1000) / 10;
  return { thickness: r1(t), thickness_x: r1(tx), camber: r1(c), camber_x: r1(cx) };
}

// trazo SVG del perfil (miniaturas). Devuelve el atributo d con el perfil cerrado, centrado en w×h.
export function svgPath(res, w = 100, h = 34, pad = 4) {
  const sx = w - 2 * pad;
  let zmin = Infinity, zmax = -Infinity;
  res.lo.forEach((z) => { if (z < zmin) zmin = z; });
  res.up.forEach((z) => { if (z > zmax) zmax = z; });
  const s = Math.min(sx, (h - 2 * pad) / Math.max(1e-6, zmax - zmin));
  const ox = (w - s) / 2, oz = h / 2 + (zmax + zmin) / 2 * s;
  const P = (x, z) => `${(ox + x * s).toFixed(2)},${(oz - z * s).toFixed(2)}`;
  const parts = [];
  for (let i = res.xs.length - 1; i >= 0; i--) parts.push(P(res.xs[i], res.up[i]));
  for (let i = 1; i < res.xs.length; i++) parts.push(P(res.xs[i], res.lo[i]));
  return 'M' + parts.join('L') + 'Z';
}

// búsqueda en la lista completa: todas las palabras deben aparecer en «id nombre»
export function searchAirfoils(items, q, limit = 150) {
  const words = String(q || '').toLowerCase().replace(/[^a-z0-9.\-_: ]/g, ' ').split(/\s+/).filter(Boolean);
  if (!words.length) return { list: items.slice(0, limit), total: items.length };
  const out = []; let total = 0;
  for (const it of items) {
    const hay = (it.id + ' ' + (it.name || '')).toLowerCase();
    const hay2 = hay.replace(/[\s\-_.]/g, '');
    if (words.every((w) => hay.includes(w) || hay2.includes(w.replace(/[\-_.]/g, '')))) { total++; if (out.length < limit) out.push(it); }
  }
  return { list: out, total };
}

// ------------------------------------------------------------------ α0 y Cm0 (teoría de perfil delgado; anexo de alas volantes §6)
// Cm0 publicados por el autor de los perfiles (M. Hepperle) y Reynolds mínimo recomendado: se prefieren a los calculados.
export const CM0_PUB = { 'mh45-il': 0.0145, 'mh60-il': 0.0140, 'mh61-il': 0.0175, 'mh62-il': -0.004, 'mh64-il': -0.0050 };
export const RE_MIN = { 'mh45-il': 100000, 'mh60-il': 150000, 'mh61-il': 150000, 'mh62-il': 150000, 'mh64-il': 100000 };

// sumas exactas de §6.1 sobre una línea media m(x_k) dada en los nodos x_k = (1 − cos θ_k)/2, θ_k = π·k/N
function thinSums(m, th, xk, N) {
  const F = (t) => Math.sin(t) - t, G = (t) => Math.sin(2 * t) / 2 - Math.sin(t);
  let a0 = 0, cm = 0;
  for (let j = 0; j < N; j++) {
    const s = (m[j + 1] - m[j]) / (xk[j + 1] - xk[j]);
    a0 += s * (F(th[j + 1]) - F(th[j])); cm += s * (G(th[j + 1]) - G(th[j]));
  }
  return { alpha0: -a0 / Math.PI * 180 / Math.PI, cm0: 0.5 * cm };
}
function thinNodes(N) {
  const th = [], xk = [];
  for (let j = 0; j <= N; j++) { th.push(Math.PI * j / N); xk.push((1 - Math.cos(th[j])) / 2); }
  return { th, xk };
}

// α0 (grados) y Cm0 (respecto del 25 %) de un perfil con puntos en orden Selig (los del .dat tal cual). Igual que thin_airfoil() del servidor.
export function thinAirfoil(pts, N = 200) {
  const n = pts.length; let i0 = 0;
  for (let i = 1; i < n; i++) if (pts[i][0] < pts[i0][0]) i0 = i;
  const [xl, zl0] = pts[i0], xt = (pts[0][0] + pts[n - 1][0]) / 2, zt = (pts[0][1] + pts[n - 1][1]) / 2;
  const L = xt - xl, k = (zt - zl0) / L;
  const P = pts.map(([x, z]) => [(x - xl) / L, (z - zl0) / L - k * (x - xl) / L]);
  const mono = (s) => { const X = [], Z = []; for (const [x, z] of s) if (!X.length || x > X[X.length - 1]) { X.push(x); Z.push(z); } return [X, Z]; };
  const lerp = (X, Z, x) => {
    if (x <= X[0]) return Z[0];
    if (x >= X[X.length - 1]) return Z[Z.length - 1];
    let lo = 0, hi = X.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (X[m] <= x) lo = m; else hi = m; }
    return Z[lo] + (x - X[lo]) / (X[hi] - X[lo]) * (Z[hi] - Z[lo]);
  };
  const [ux, uz] = mono(P.slice(0, i0 + 1).reverse()), [lx, lz] = mono(P.slice(i0));
  const { th, xk } = thinNodes(N);
  let zu = xk.map((x) => lerp(ux, uz, x)), zw = xk.map((x) => lerp(lx, lz, x));
  if (zu.reduce((a, b) => a + b, 0) < zw.reduce((a, b) => a + b, 0)) [zu, zw] = [zw, zu];
  return thinSums(zu.map((v, j) => (v + zw[j]) / 2), th, xk, N);
}

// NACA de 4 cifras «naca:MPXX»: línea media analítica en los mismos nodos (§6.3), sin usar las coordenadas
export function nacaThin(code, N = 200) {
  const s = String(code).replace(/\D/g, '').padStart(4, '0').slice(-4);
  const M = +s[0] / 100, P = +s[1] / 10;
  const { th, xk } = thinNodes(N);
  const m = xk.map((x) => {
    if (!(M > 0 && P > 0)) return 0;
    return x < P ? M / (P * P) * (2 * P * x - x * x) : M / ((1 - P) ** 2) * ((1 - 2 * P) + 2 * P * x - x * x);
  });
  return thinSums(m, th, xk, N);
}

// etiqueta automática para cualquier perfil según su Cm0 (anexo §4)
export function fwLabel(cm) {
  if (!Number.isFinite(cm)) return { lvl: 'i', txt: 'sin datos' };
  if (cm >= 0.02) return { lvl: 'g', txt: 'reflex fuerte (ala recta)' };
  if (cm >= -0.01) return { lvl: 'g', txt: 'apto ala volante' };
  if (cm >= -0.02) return { lvl: 'y', txt: 'poco apto (necesita más torsión)' };
  return { lvl: 'r', txt: 'no recomendado para ala volante' };
}

// texto «+0,0145» con signo (formato español)
export function fmtCm(cm) {
  if (!Number.isFinite(cm)) return '—';
  const s = Math.abs(cm) < 5e-5 ? '0,0000' : (cm > 0 ? '+' : '−') + Math.abs(cm).toFixed(4).replace('.', ',');
  return s;
}
