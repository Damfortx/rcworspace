// Taller de aviones RC — importar un modelo propio, primera mitad: MEDIR una malla cualquiera como avión.
// Sin DOM y sin importaciones: corre igual en el Worker (importmesh_worker.js), en la página y en node.
//   measure(pos, hint?) → M     pos: Float32Array, 9 números por triángulo, en los ejes y unidades del archivo · hint {R}: giro 3×3 mandado por la persona
//   guessSpan(raw, unit?) → {span, unit, sure}     raw: envergadura en unidades del archivo (= 1000 / M.k)
// M sale en milésimas de la envergadura (envergadura = 1000): x hacia atrás desde el morro, y a la derecha, z arriba. Punto del avión = R·(p − c)·k, y a x se le resta x0.
// M.ok = false: no parece un avión entero (M.why: 'empty' | 'shape' | 'wing' | 'parts'). M.conf: cuánto fiarse de cada dato, de 0 a 1 (≥ 0,8 = medido; menos = compruébalo).
// No usa normales ni topología, ni pide que la malla esté cerrada: sólo cortes planos. Por eso aguanta cáscaras sueltas, agujeros y triángulos al revés.
// Método: 1) simetría → eje de las alas; 2) cortes planos → manchas → cadenas de punta a raíz = superficies; 3) lo que queda en medio = cuerpo.
const lsq = (P) => { let n = 0, sx = 0, sy = 0, sxx = 0, sxy = 0; for (const [x, y, w = 1] of P) { n += w; sx += w * x; sy += w * y; sxx += w * x * x; sxy += w * x * y; } const D = n * sxx - sx * sx; if (Math.abs(D) < 1e-9) return [n ? sy / n : 0, 0]; const b = (n * sxy - sx * sy) / D; return [(sy - b * sx) / n, b]; };
/* recta por medianas (Theil–Sen): un corte raro no la tuerce */
const ts = (P) => { const M = []; for (let i = 0; i < P.length; i++) for (let j = 0; j < i; j++) if (P[i][0] !== P[j][0]) M.push((P[i][1] - P[j][1]) / (P[i][0] - P[j][0])); const b = med(M); return [med(P.map(([x, y]) => y - b * x)), b]; };
const med = (a) => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (s[(n - 1) >> 1] + s[n >> 1]) / 2 : 0; };
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const random = (s) => () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

/* puntos repartidos por superficie (deterministas) */
function samples(pos, N = 24000) {
  const n = pos.length / 9, cum = new Float64Array(n); let A = 0;
  for (let t = 0, q = 0; t < n; t++, q += 9) { const ax = pos[q + 3] - pos[q], ay = pos[q + 4] - pos[q + 1], az = pos[q + 5] - pos[q + 2], bx = pos[q + 6] - pos[q], by = pos[q + 7] - pos[q + 1], bz = pos[q + 8] - pos[q + 2]; A += Math.hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx) / 2; cum[t] = A; }
  const out = new Float64Array(N * 3), r = random(7); let t = 0;
  for (let i = 0; i < N; i++) { const a = (i + r()) / N * A; while (t < n - 1 && cum[t] < a) t++; let u = r(), v = r(); if (u + v > 1) { u = 1 - u; v = 1 - v; } const q = 9 * t; for (let j = 0; j < 3; j++) out[3 * i + j] = pos[q + j] + u * (pos[q + 3 + j] - pos[q + j]) + v * (pos[q + 6 + j] - pos[q + j]); }
  return { P: out, area: A };
}
function bounds(P) { const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity]; for (let i = 0; i < P.length; i++) { const v = P[i], j = i % 3; if (v < lo[j]) lo[j] = v; if (v > hi[j]) hi[j] = v; } return { lo, hi, size: hi.map((v, i) => v - lo[i]) }; }

/* ¿cuánto se parece la nube a su espejo por el eje a? Prueba el centro de la caja y el que mejor casa el reparto por ese eje */
function mirror(P, box, a, fast = false) {
  const N = P.length / 3, S = Math.max(...box.size), h = S / (fast ? 44 : 72), D = box.size.map((s) => Math.ceil(s / h) + 5), key = (x, y, z) => ((x + 2) * D[1] + y + 2) * D[2] + z + 2, occ = new Uint8Array(D[0] * D[1] * D[2]);
  const I = new Int32Array(P.length); for (let i = 0; i < P.length; i++) I[i] = Math.floor((P[i] - box.lo[i % 3]) / h);
  for (let i = 0; i < N; i++) for (let dx = -1; dx < 2; dx++) for (let dy = -1; dy < 2; dy++) for (let dz = -1; dz < 2; dz++) if (Math.abs(dx) + Math.abs(dy) + Math.abs(dz) < 2) occ[key(I[3 * i] + dx, I[3 * i + 1] + dy, I[3 * i + 2] + dz)] = 1;
  const nb = 240, H = new Float64Array(nb + 1); for (let i = 0; i < N; i++) H[Math.round((P[3 * i + a] - box.lo[a]) / (box.size[a] || 1) * nb)]++;
  let bc = 0, bs = -1; for (let c = Math.round(nb * 0.7); c <= Math.round(nb * 1.3); c++) { let s = 0; for (let i = Math.max(0, c - nb); i <= Math.min(nb, c); i++) s += Math.min(H[i], H[c - i]); if (s > bs) { bs = s; bc = c; } }
  const score = (m) => { let ok = 0, n = 0; for (let i = 0; i < N; i += 2, n++) { const q = [I[3 * i], I[3 * i + 1], I[3 * i + 2]]; q[a] = Math.floor((2 * m - P[3 * i + a] - box.lo[a]) / h); if (q[a] >= -1 && q[a] < D[a] - 3 && occ[key(q[0], q[1], q[2])]) ok++; } return ok / n; };
  let best = { c: 0, s: -1 }; const mid = (box.lo[a] + box.hi[a]) / 2, c1 = box.lo[a] + bc / nb * box.size[a] / 2;
  for (const c of [mid, c1]) { const s = score(c) + (c === mid ? 0.004 : 0); if (s > best.s) best = { c, s }; }
  if (!fast) for (let st = h; st > h / 40; st /= 2) for (const c of [best.c - st, best.c + st]) { const s = score(c); if (s > best.s + 0.002) best = { c, s }; }
  return best;
}

/* cortes por planos eje = c. fold: junta y con −y. Devuelve por plano una lista plana [u0, v0, u1, v1, …] */
function slices(P, axis, planes, U, V, fold = false) {
  const out = planes.map(() => []), n = planes.length, p0 = planes[0], dp = n > 1 ? planes[1] - planes[0] : 1;
  for (let q = 0; q < P.length; q += 9) {
    for (const sg of fold ? [1, -1] : [1]) {
      const a = P[q + axis] * sg, b = P[q + 3 + axis] * sg, c = P[q + 6 + axis] * sg, lo = Math.min(a, b, c), hi = Math.max(a, b, c);
      if (hi < p0 || lo > planes[n - 1]) continue;
      for (let k = Math.max(0, Math.ceil((lo - p0) / dp)); k < n && planes[k] <= hi; k++) {
        const s = planes[k]; if (s < lo) continue; const e = [];
        for (const [i, j, A, B] of [[0, 3, a, b], [3, 6, b, c], [6, 0, c, a]]) if ((A <= s) !== (B <= s)) { const t = (s - A) / (B - A); e.push(P[q + i + U] + t * (P[q + j + U] - P[q + i + U]), P[q + i + V] + t * (P[q + j + V] - P[q + i + V])); }
        if (e.length === 4) out[k].push(e[0], e[1], e[2], e[3]);
      }
    }
  }
  return out;
}
/* manchas: trozos del corte que se tocan (o casi: rendijas de los mandos y de las piezas). cell en unidades de trabajo (envergadura = 1000) */
function blobs(seg, cell = 2.5, gu = 2, gv = 2) {
  if (!seg.length) return [];
  let u0 = Infinity, v0 = Infinity, u1 = -Infinity, v1 = -Infinity; for (let i = 0; i < seg.length; i += 2) { u0 = Math.min(u0, seg[i]); u1 = Math.max(u1, seg[i]); v0 = Math.min(v0, seg[i + 1]); v1 = Math.max(v1, seg[i + 1]); }
  const W = Math.min(1600, Math.ceil((u1 - u0) / cell) + 3), H = Math.min(1600, Math.ceil((v1 - v0) / cell) + 3), L = new Int32Array(W * H), at = (u, v) => (clamp(Math.floor((v - v0) / cell) + 1, 0, H - 1)) * W + clamp(Math.floor((u - u0) / cell) + 1, 0, W - 1);
  for (let i = 0; i < seg.length; i += 4) { const d = Math.hypot(seg[i + 2] - seg[i], seg[i + 3] - seg[i + 1]), n = Math.min(3000, Math.ceil(d / cell * 1.5)) || 1; for (let k = 0; k <= n; k++) L[at(seg[i] + (seg[i + 2] - seg[i]) * k / n, seg[i + 1] + (seg[i + 3] - seg[i + 1]) * k / n)] = -1; }
  let id = 0; const st = [];
  for (let s = 0; s < L.length; s++) if (L[s] === -1) { L[s] = ++id; st.push(s); while (st.length) { const c = st.pop(), x = c % W, y = (c / W) | 0; for (let dy = -gv; dy <= gv; dy++) for (let dx = -gu; dx <= gu; dx++) { const X = x + dx, Y = y + dy; if (X >= 0 && Y >= 0 && X < W && Y < H && L[Y * W + X] === -1) { L[Y * W + X] = id; st.push(Y * W + X); } } } }
  const B = Array.from({ length: id }, () => ({ seg: [], u0: Infinity, u1: -Infinity, v0: Infinity, v1: -Infinity, vl: 0, vt: 0 }));
  for (let i = 0; i < seg.length; i += 4) { const b = B[L[at(seg[i], seg[i + 1])] - 1]; if (!b) continue; b.seg.push(seg[i], seg[i + 1], seg[i + 2], seg[i + 3]); for (const j of [i, i + 2]) { const u = seg[j], v = seg[j + 1]; if (u < b.u0) { b.u0 = u; b.vl = v; } if (u > b.u1) { b.u1 = u; b.vt = v; } if (v < b.v0) b.v0 = v; if (v > b.v1) b.v1 = v; } }
  // borde cortado a escuadra (planchas): los dos cantos están igual de lejos; vale el medio, no el que tocó primero
  for (const b of B) { const e = 0.001 * (b.u1 - b.u0) + 1e-3, l = [Infinity, -Infinity], t = [Infinity, -Infinity]; for (let i = 0; i < b.seg.length; i += 2) { const u = b.seg[i], v = b.seg[i + 1]; if (u < b.u0 + e) { if (v < l[0]) l[0] = v; if (v > l[1]) l[1] = v; } if (u > b.u1 - e) { if (v < t[0]) t[0] = v; if (v > t[1]) t[1] = v; } } if (b.seg.length) { b.vl = (l[0] + l[1]) / 2; b.vt = (t[0] + t[1]) / 2; } }
  return B.filter((b) => b.seg.length);
}
/* contorno de una mancha en n columnas de u: [techo, suelo] */
function contour(b, n = 24, u0 = b.u0, u1 = b.u1) {
  const T = new Float64Array(n).fill(-Infinity), Q = new Float64Array(n).fill(Infinity), du = (u1 - u0) / n || 1;
  for (let i = 0; i < b.seg.length; i += 4) { let [a, va, c, vc] = [b.seg[i], b.seg[i + 1], b.seg[i + 2], b.seg[i + 3]]; if (a > c) [a, va, c, vc] = [c, vc, a, va]; for (let k = Math.max(0, Math.floor((a - u0) / du)); k < n && u0 + k * du <= c; k++) for (const u of [clamp(u0 + k * du, a, c), clamp(u0 + (k + 1) * du, a, c)]) { const v = c - a > 1e-9 ? va + (vc - va) * (u - a) / (c - a) : va; if (v > T[k]) T[k] = v; if (v < Q[k]) Q[k] = v; if (c - a <= 1e-9) { T[k] = Math.max(T[k], vc); Q[k] = Math.min(Q[k], vc); } } }
  return { T, Q, du, u0 };
}

/* cadenas: sigue cada mancha de la punta hacia la raíz. Lo que de golpe se hace mucho más grande (góndola, cuerpo, montante) se salta; si no vuelve, ahí acaba. */
function chains(S, planes, restart = false) {
  const act = [], done = [], K = planes.length;
  for (let k = K - 1; k >= 0; k--) {
    const c = planes[k], used = new Set(), from = new Map(), list = S[k];
    for (const A of [...act].sort((a, b) => b.n.length - a.n.length)) {
      const N = A.n, last = N[N.length - 1], tail = N.slice(-9), young = N.length < 5, f = (key) => { if (young) return last[key]; const [a, b] = ts(tail.map((q) => [q.c, q[key]])); return a + b * c; };
      const x0 = f('x0'), x1 = f('x1'), v = f('v'), ch = Math.max(x1 - x0, 4), step = Math.abs(planes[0] - planes[1]) * (A.miss + 1); let pick = null, bump = null;
      for (const b of list) {
        const w = b.u1 - b.u0, ov = Math.min(b.u1, x1) - Math.max(b.u0, x0), vm = (b.vl + b.vt) / 2, th = b.v1 - b.v0; if (ov < 0.5 * Math.min(w, ch)) continue;
        const near = vm > v - 12 - 1.9 * step && vm < v + 12 + 1.9 * step, inside = v > b.v0 - 6 && v < b.v1 + 6;
        if (!near && !inside) continue;
        const good = near && !used.has(b) && (young ? w < (N.length < 3 ? 4.5 : 1.7) * ch + 10 && w > 0.85 * ch : Math.abs(w - ch) < 0.2 * ch + 3 && Math.abs(b.u0 - x0) < 0.16 * ch + 3 && Math.abs(b.u1 - x1) < 0.16 * ch + 3) && th < Math.max(2 * last.h + 4, 0.17 * w);
        if (good) { const e = Math.abs(b.u0 - x0) + Math.abs(b.u1 - x1) + Math.abs(vm - v); if (!pick || e < pick.e) pick = { b, e, vm, th }; } else if (!bump || w > bump.u1 - bump.u0) bump = b;
      }
      if (pick) { const b = pick.b; used.add(b); if (A.pend.length) { A.bumps.push(...A.pend); A.pend = []; } A.miss = 0; N.push({ k, c, x0: b.u0, x1: b.u1, v: pick.vm, vl: b.vl, vt: b.vt, h: pick.th, b }); }
      else if (restart && bump && young) {                             // recién empezada y cambia de tamaño (astillas de una punta redonda, de un tubo o de una deriva): no le quita el sitio a nadie, y la que empiece aquí recuerda dónde estaba la punta
        from.set(bump, Math.max(from.get(bump) ?? 0, A.from ?? N[0].c)); if (bump.u1 - bump.u0 < 2.2 * ch || ++A.miss > 3) A.end = true;
      }
      else { A.miss++; if (bump) { used.add(bump); A.pend.push({ k, c, b: bump, x0, x1, v }); } if (A.miss > (bump ? Math.max(12, K * 0.2) : 3)) A.end = true; }
    }
    for (const b of list) if (!used.has(b) && b.u1 - b.u0 > 6) act.push({ n: [{ k, c, x0: b.u0, x1: b.u1, v: (b.vl + b.vt) / 2, vl: b.vl, vt: b.vt, h: b.v1 - b.v0, b }], miss: 0, bumps: [], pend: [], end: false, from: from.get(b) });
    for (let i = act.length - 1; i >= 0; i--) if (act[i].end) done.push(...act.splice(i, 1));
  }
  return [...done, ...act].filter((A) => A.n.length >= 4);
}

/* recta(s) robustas por tramos para (borde de ataque, borde de salida, altura). Devuelve nodos [{y, xl, xt, z}] y el error medio */
function hinge(Q, br, keys) {                                          // mínimos cuadrados continuos por tramos, con peso que ignora lo que se sale
  const Y = [0, ...br, Q[0].y], m = Y.length, W = Q.map(() => 1), out = {}; let R = null;
  const phi = (y) => { let i = 1; while (i < m - 1 && y > Y[i]) i++; const t = (y - Y[i - 1]) / (Y[i] - Y[i - 1]); return [i - 1, 1 - t, t]; }, F = Q.map((q) => phi(q.y));
  for (let it = 0; it < 6; it++) {
    const M = Array.from({ length: m }, () => new Float64Array(m)), b = {}; for (const k of keys) b[k] = new Float64Array(m);
    Q.forEach((q, i) => { const [a, s, t] = F[i], w = W[i]; M[a][a] += w * s * s; M[a][a + 1] += w * s * t; M[a + 1][a] += w * s * t; M[a + 1][a + 1] += w * t * t; for (const k of keys) { b[k][a] += w * s * q[k]; b[k][a + 1] += w * t * q[k]; } });
    for (let i = 0; i < m; i++) M[i][i] += 1e-6;
    for (const k of keys) out[k] = solve(M, b[k]);
    R = Q.map((q, i) => { const [a, s, t] = F[i]; let e = 0; for (const k of keys) e += (q[k] - s * out[k][a] - t * out[k][a + 1]) ** 2; return Math.sqrt(e / keys.length); });
    const s = Math.max(med(R) * 2.2, 0.35); for (let i = 0; i < W.length; i++) W[i] = 1 / (1 + (R[i] / s) ** 4);
  }
  const good = R.filter((_, i) => W[i] > 0.4);
  return { nodes: Y.map((y, i) => ({ y, ...Object.fromEntries(keys.map((k) => [k, out[k][i]])) })), err: Math.sqrt(R.reduce((s, e) => s + Math.min(e, 12) ** 2, 0) / R.length), in: good.length / R.length };
}
function solve(M, b) { const n = b.length, A = M.map((r, i) => [...r, b[i]]); for (let i = 0; i < n; i++) { let p = i; for (let j = i + 1; j < n; j++) if (Math.abs(A[j][i]) > Math.abs(A[p][i])) p = j; [A[i], A[p]] = [A[p], A[i]]; const d = A[i][i] || 1e-12; for (let j = i + 1; j < n; j++) { const f = A[j][i] / d; if (f) for (let k = i; k <= n; k++) A[j][k] -= f * A[i][k]; } } const x = new Float64Array(n); for (let i = n - 1; i >= 0; i--) { let s = A[i][n]; for (let j = i + 1; j < n; j++) s -= A[i][j] * x[j]; x[i] = s / (A[i][i] || 1e-12); } return x; }

/* forma en planta: recta, con quiebros o elíptica. tipY = punta de verdad */
const ELL = 0.12, ellC = (t) => Math.max(Math.sqrt(Math.max(0, 1 - t * t)), 0.22 - (0.22 - ELL) * Math.max(t - 0.975, 0) / 0.025);
function planform(N, tipY) {
  const all = N.map((q) => ({ y: q.c, xl: q.x0, xt: q.x1, z: q.v })), keys = ['xl', 'xt', 'z'], cut = Math.max(0.09 * tipY, 0.06 * tipY + 4);
  let Q = all.filter((q) => q.y < tipY - cut); if (Q.length < 4) Q = all;
  const span = Q[0].y - Q[Q.length - 1].y, cm = med(Q.map((q) => q.xt - q.xl)), tol = Math.max(0.6, 0.006 * cm), one = hinge(Q, [], keys); let best = { shape: 'trap', ...one }; const cost = (r, k) => r.err + k * tol;
  // elíptica: cuerda = cr·√(1−t²), con la línea de referencia recta
  if (Q.length > 8) {
    let e = null; for (const L of [tipY, tipY * 1.01, tipY * 1.02]) { let a = 0, b = 0; for (const q of Q) { const f = ellC(q.y / L); a += f * (q.xt - q.xl); b += f * f; } const cr = a / b; if (!(cr > 0)) continue;
      const P = Q.map((q) => [q.y, q.xl]); let s = [0, 0, 0, 0, 0, 0, 0, 0, 0]; const M = [new Float64Array(3), new Float64Array(3), new Float64Array(3)], v = new Float64Array(3); for (const q of Q) { const t = q.y / L, f = [1, cr * (1 - ellC(t)), t]; for (let i = 0; i < 3; i++) { v[i] += f[i] * q.xl; for (let j = 0; j < 3; j++) M[i][j] += f[i] * f[j]; } } const [x, er, sw] = solve(M, v), [z0, dz] = lsq(Q.map((q) => [q.y, q.z]));
      let r = 0; for (const q of Q) { const t = q.y / L, c = cr * ellC(t), xl = x + er * (cr - c) + sw * t; r += ((q.xl - xl) ** 2 + (q.xt - xl - c) ** 2 + Math.min(144, (q.z - z0 - dz * q.y) ** 2)) / 3; } r = Math.sqrt(r / Q.length); if (!e || r < e.err) e = { shape: 'elliptic', err: r, cr, er, sw, x, z0, dz, L, in: 1 }; void s; void P; }
    if (e && cost(e, 1) < 0.6 * cost(best, 0) && e.er > -0.1 && e.er < 1.1) best = e;
  }
  if (cost(best, 0) > 1.6 * tol && Q.length > 10) {
    const step = Math.max(1, Math.round(Q.length / 26)), C = []; for (let i = 3; i < Q.length - 2; i += step) C.push(Q[i].y);
    let two = null; for (const y of C) { const r = hinge(Q, [y], keys); if (!two || r.err < two.err) two = { shape: 'panels', ...r, br: [y] }; }
    if (two && cost(two, 1.5) < 0.72 * cost(best, best.shape === 'elliptic' ? 1 : 0)) best = two;
    if (cost(two, 0) > 1.6 * tol && best.shape !== 'elliptic') { let three = null; for (const a of C) for (const b of C) if (a < b - 0.1 * tipY) { const r = hinge(Q, [a, b], keys); if (!three || r.err < three.err) three = { shape: 'panels', ...r, br: [a, b] }; } if (three && cost(three, 3) < 0.72 * cost(two, 1.5)) best = three; }
  }
  // punta: ¿redonda, en flecha o recta? se mira cuánto le falta a la cuerda junto al borde frente a la recta
  const ext = (y, key) => { const M = best.nodes, i = M.length - 1, a = M[i - 1], b = M[i]; return a[key] + (b[key] - a[key]) * (y - a.y) / (b.y - a.y); };
  let tip = 'square'; if (best.shape !== 'elliptic') { const o = all[0], e = all[Math.min(1, all.length - 1)], c = ext(o.y, 'xt') - ext(o.y, 'xl'), dl = o.x0, miss = 1 - (o.xt - o.xl) / Math.max(c, 1), back = (o.xl - ext(o.y, 'xl')) / Math.max(c, 1); void e; void dl; if (miss > 0.13) tip = back > 0.72 * miss + 0.05 ? 'raked' : 'round'; for (const n of [best.nodes[best.nodes.length - 1]]) { n.xl = ext(tipY, 'xl'); n.xt = ext(tipY, 'xt'); n.z = ext(tipY, 'z'); n.y = tipY; } }
  return { ...best, tip, span };
}

/* ================================================================== medir: pos en ejes de avión (x hacia atrás, y derecha, z arriba), envergadura = 1000 */
function surfacesOf(P, box) {
  const Bh = Math.max(box.hi[1], -box.lo[1]), KY = 88, py = Array.from({ length: KY }, (_, k) => Bh * (k + 0.5) / KY), Sy = slices(P, 1, py, 0, 2, true).map((s) => blobs(s, 2.5, 5, 1));      // la rendija de un mando va a lo largo de la cuerda: ahí se perdona más que en vertical
  const KZ = 72, zh = box.hi[2] - box.lo[2], pz = Array.from({ length: KZ }, (_, k) => box.lo[2] + zh * (k + 0.5) / KZ);
  const Fz = (() => { const Q = P.slice(); for (let q = 0; q < Q.length; q += 9) if (Q[q + 1] + Q[q + 4] + Q[q + 7] < 0) { Q[q + 1] *= -1; Q[q + 4] *= -1; Q[q + 7] *= -1; } return Q; })();
  const Sz = slices(Fz, 2, pz, 0, 1).map((s) => blobs(s, 2, 6, 1)), dy = py[1] - py[0], dz = pz[1] - pz[0];
  const tidy = (A, L) => { const N = A.n, o = N[0], i = N[N.length - 1], c = med(N.map((q) => q.x1 - q.x0)), t = med(N.map((q) => q.h / Math.max(q.x1 - q.x0, 1))); return { A, N, y1: o.c, y0: i.c, c, t, len: o.c - i.c + L, x: med(N.map((q) => (q.x0 + q.x1) / 2)), v: med(N.map((q) => q.v)) }; };
  const flat = chains(Sy, py, true).map((A) => tidy(A, dy)), up = chains(Sz, pz).map((A) => tidy(A, dz));
  return { flat, up, Bh, dy, dz, py, pz, Sy, Sz };
}
const slope = (N) => Math.atan(lsq(N.map((q) => [q.c, q.v]))[1]) * 180 / Math.PI;

function measureFrame(P, box) {
  const s = surfacesOf(P, box), { Bh, dy, dz } = s, L = box.size[0];
  let W = s.flat.filter((w) => (w.c > 22 || (w.c > 12 && w.t < 0.16 && w.len > 2.2 * w.c && w.y0 < 0.09 * Bh)) && w.t < 0.3 &&      /* las colas finas de un velero grande; un montante o un cable son más gordos o no llegan al centro */
    w.len > 0.03 * Bh && Math.abs(slope(w.N)) < 62);
  for (const w of W) { w.tip = Math.min(Bh, w.y1 + dy / 2); w.area = w.c * w.tip; w.dih = slope(w.N); }
  // la misma superficie partida en dos cadenas (algo la cortó): se juntan
  W.sort((a, b) => b.area - a.area);
  for (let i = 0; i < W.length; i++) for (let j = W.length - 1; j > i; j--) { const a = W[i], b = W[j], [o, n] = a.y0 > b.y0 ? [a, b] : [b, a]; if (o.y0 > n.y1 - 2 * dy && o.y0 - n.y1 < 0.25 * Bh) { const e = o.N[o.N.length - 1], g = n.N[0]; if (Math.abs(e.x0 - g.x0) < 0.5 * n.c && Math.abs(e.v - g.v) < 0.35 * n.c && Math.abs(e.x1 - g.x1) < 0.5 * n.c) { a.N = [...o.N, ...n.N]; a.A = { from: o.A.from, bumps: [...o.A.bumps, ...n.A.bumps, ...o.A.pend], pend: n.A.pend }; Object.assign(a, { y1: o.y1, y0: n.y0, tip: o.tip, c: med(a.N.map((q) => q.x1 - q.x0)), len: o.y1 - n.y0, dih: slope(a.N) }); a.area = a.c * a.tip; W.splice(j, 1); } } }
  // punta exacta: el triángulo más lejano de esa superficie, no el centro del último corte
  for (const w of W) { const o = w.N[0], out = Math.max(o.c, w.A.from ?? 0); let m = out; for (let q = 0; q < P.length; q += 3) { const y = Math.abs(P[q + 1]); if (y > m && y < out + 1.2 * dy && P[q] > o.x0 - 0.5 * w.c && P[q] < o.x1 + 0.5 * w.c && Math.abs(P[q + 2] - o.v) < 0.25 * w.c + 2 * dy) m = y; } w.tip = m; w.plan = planform(w.N, w.tip); w.tc = med(w.N.slice(2).map((q) => q.h / (q.x1 - q.x0))); }
  W = W.filter((w) => w.y0 < Math.max(0.3 * Bh, 0.45 * w.y1));
  W = W.filter((w) => w.c < 2.2 * w.tip && w.len > 0.4 * w.tip);                             // un flotador o un trozo de cuerpo: larguísimo y sin envergadura
  W = W.filter((w) => w.tip > 0.13 * Bh || w.tip > 1.2 * w.c);
  const main = W[0];
  // derivas: cadenas verticales finas (no patas, montantes, flotadores ni el lomo del cuerpo). Con el ala muy por encima del cuerpo, la altura la da la cola
  const aft = main && W.find((w) => w !== main && w.x > main.x + main.c && w.area < 0.5 * main.area), low = main ? Math.min(...W.filter((w) => w.area > 0.3 * main.area).map((w) => w.v)) : 0, mid = aft ? Math.min(low, aft.v + 0.02 * Bh) : low;
  let V = !main ? [] : s.up.filter((v) => v.c > 18 && v.t < 0.24 && v.len > 0.05 * Bh && v.len > 0.28 * v.c && v.c < 0.45 * L && v.len / 2 + v.y0 > (v.v > 5 ? low - 0.15 * Bh : (v.x > main.x + main.c ? mid : low) - 0.05 * Bh)
    && (v.v > 0.85 * main.tip ? v.x > main.x - 0.5 * main.c : v.x > main.x + 0.1 * main.c));
  return { W, V, s, L, Bh, dy, dz };
}
/* ¿dónde está el morro y dónde el techo? Votos con peso: > 0 = ya están bien */
function votes(F, P, box) {
  const nose = {}, up = {}, { W, Bh } = F; if (!W.length) return { nose, up, n: 0, u: 0 };
  // perfil: lo más grueso va por delante; la línea media va hacia arriba
  let a = 0, b = 0, w = 0; for (const f of W.slice(0, 1)) for (const q of f.N.slice(1)) { if (q.h < 0.03 * (q.x1 - q.x0)) continue; const K = contour(q.b, 24), H = [...K.T].map((t, i) => Math.max(0, t - K.Q[i])), s = H.reduce((x, y) => x + y, 0); if (!(s > 0)) continue; const xm = H.reduce((x, y, i) => x + y * (i + 0.5) / 24, 0) / s, zl = q.vl, zt = q.vt; let cam = 0, nc = 0; for (let i = 3; i < 21; i++) if (K.T[i] > -Infinity) { cam += ((K.T[i] + K.Q[i]) / 2 - (zl + (zt - zl) * (i + 0.5) / 24)) / (q.x1 - q.x0); nc++; } a += (0.5 - xm) * q.h; b += cam / (nc || 1) * q.h; w += q.h; }
  if (w) { nose.perfil = clamp(a / w / 0.05, -1, 1) * 2; up.perfil = Math.abs(b / w) < 0.004 ? 0 : clamp(b / w / 0.012, -1, 1) * 1.5; }
  // deriva: arriba y detrás. Se mira la silueta de lado: cuánto sobresale por encima y por debajo del ala en cada extremo
  const sum = (o) => Object.values(o).reduce((s, v) => s + v, 0), x0 = box.lo[0], L = box.size[0], n = 40, T = new Float64Array(n).fill(-Infinity), Q = new Float64Array(n).fill(Infinity); for (let q = 0; q < P.length; q += 3) { const i = clamp(Math.floor((P[q] - x0) / L * n), 0, n - 1); { T[i] = Math.max(T[i], P[q + 2]); Q[i] = Math.min(Q[i], P[q + 2]); } }
  const fin = (k) => { let m = -Infinity, o = -Infinity; for (let i = 0; i < n; i++) { const r = i / (n - 1); if (r < 0.2) o = Math.max(o, k > 0 ? T[i] : -Q[i]); if (r > 0.8) m = Math.max(m, k > 0 ? T[i] : -Q[i]); } return [o, m]; };
  const [fu, bu] = fin(1), [fd, bd] = fin(-1), Z = box.size[2] || 1; nose.deriva = clamp((Math.max(bu, bd) - Math.max(fu, fd)) / Z * 3, -1, 1) * 1.2;
  // la cola pequeña va detrás del ala (o es un canard: por eso pesa poco)
  if (W.length > 1 && W[1].area < 0.5 * W[0].area) nose.cola = clamp((W[1].x - W[0].x) / (0.3 * L), -1, 1) * 0.8;
  const sw = W[0].plan.nodes ? W[0].plan.nodes : null; if (sw) { const e = sw[sw.length - 1], r = sw[0], dl = (e.xl - r.xl) + (e.xt - r.xt); nose.flecha = clamp(dl / 2 / (0.35 * Bh), -1, 1); }
  const rear = sum(nose) < 0 ? 0 : 1, ax = []; { const A = new Float64Array(n).fill(-Infinity), Z0 = new Float64Array(n).fill(Infinity); for (let q = 0; q < P.length; q += 3) if (Math.abs(P[q + 1]) < 0.09 * Bh) { const i = clamp(Math.floor((P[q] - x0) / L * n), 0, n - 1); A[i] = Math.max(A[i], P[q + 2]); Z0[i] = Math.min(Z0[i], P[q + 2]); } for (let i = 0; i < n; i++) if (Math.abs((rear ? i / n : 1 - i / n) - 0.65) < 0.15 && A[i] > -Infinity) ax.push((A[i] + Z0[i]) / 2); }
  const mz = ax.length ? med(ax) : W[0].v, upv = (rear ? bu : fu) - mz, dn = (rear ? bd : fd) + mz; up.deriva = clamp((upv - dn) / Z * 2.4, -1, 1) * 1.6;
  up.diedro = clamp(W[0].dih / 4, -1, 1) * 0.8;
  return { nose, up, n: sum(nose), u: sum(up) };
}
const apply = (pos, R, c, k) => { const P = new Float32Array(pos.length); for (let q = 0; q < pos.length; q += 3) { const x = pos[q] - c[0], y = pos[q + 1] - c[1], z = pos[q + 2] - c[2]; for (let j = 0; j < 3; j++) P[q + j] = (R[j][0] * x + R[j][1] * y + R[j][2] * z) * k; } return P; };
const mat = (A, B) => A.map((r) => [0, 1, 2].map((j) => r[0] * B[0][j] + r[1] * B[1][j] + r[2] * B[2][j])), rotP = (P, R) => { const Q = new Float64Array(P.length); for (let i = 0; i < P.length; i += 3) for (let j = 0; j < 3; j++) Q[i + j] = R[j][0] * P[i] + R[j][1] * P[i + 1] + R[j][2] * P[i + 2]; return Q; };
const unit = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], frameOf = (n, h) => { const u = unit(cross(Math.abs(h[0] * n[0] + h[1] * n[1] + h[2] * n[2]) > 0.95 ? [n[1], n[2], n[0]] : h, n)); return [cross(n, u), n, u].map((v) => [...v]); };
/* ejes principales de la nube (Jacobi) */
function axes(P) {
  const n = P.length / 3, m = [0, 0, 0], A = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]; let V = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]; for (let i = 0; i < P.length; i++) m[i % 3] += P[i] / n; for (let i = 0; i < P.length; i += 3) for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) A[a][b] += (P[i + a] - m[a]) * (P[i + b] - m[b]) / n;
  for (let k = 0; k < 24; k++) { let p = 0, q = 1; for (const [a, b] of [[0, 2], [1, 2]]) if (Math.abs(A[a][b]) > Math.abs(A[p][q])) { p = a; q = b; } if (Math.abs(A[p][q]) < 1e-12) break; const t = 0.5 * Math.atan2(2 * A[p][q], A[p][p] - A[q][q]), c = Math.cos(t), s = Math.sin(t); for (let i = 0; i < 3; i++) { const x = A[i][p], y = A[i][q]; A[i][p] = c * x + s * y; A[i][q] = -s * x + c * y; } for (let i = 0; i < 3; i++) { const x = A[p][i], y = A[q][i]; A[p][i] = c * x + s * y; A[q][i] = -s * x + c * y; } for (let i = 0; i < 3; i++) { const x = V[i][p], y = V[i][q]; V[i][p] = c * x + s * y; V[i][q] = -s * x + c * y; } }
  return [0, 1, 2].map((j) => V.map((r) => r[j]));
}
/* modelo guardado torcido: busca el plano de simetría en cualquier dirección. Devuelve un giro previo o null */
function straighten(pos) {
  const { P } = samples(pos, 5000), score = (n) => { const Q = rotP(P, frameOf(n, [0, 0, 1])); return mirror(Q, bounds(Q), 1, true).s; }, S = []; for (let i = 0; i < 46; i++) { const z = (i + 0.5) / 46, a = i * 2.39996, r = Math.sqrt(1 - z * z); S.push([r * Math.cos(a), r * Math.sin(a), z]); }
  S.push([1, 0, 0], [0, 1, 0], [0, 0, 1], ...axes(P)); let top = S.map((n) => ({ n, s: score(n) })).sort((a, b) => b.s - a.s).slice(0, 4);
  for (const t of top) for (let st = 8; st > 0.2; st /= 2) for (let go = 0; go < 3; go++) { const F = frameOf(t.n, [0, 0, 1]); let up = false; for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const k = st * Math.PI / 180, n = unit(t.n.map((v, i) => v + k * (a * F[0][i] + b * F[2][i]))), s = score(n); if (s > t.s + 0.0015) { t.s = s; t.n = n; up = true; break; } } if (!up) break; }
  top.sort((a, b) => b.s - a.s); const t = top[0]; if (t.s < 0.86) return null;
  const fine = (n) => { const Q = rotP(P, frameOf(n, [0, 0, 1])); return mirror(Q, bounds(Q), 1).s; }; t.s = fine(t.n); for (let st = 1.2; st > 0.03; st /= 2) for (let go = 0; go < 4; go++) { const F = frameOf(t.n, [0, 0, 1]); let up = false; for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const k = st * Math.PI / 180, n = unit(t.n.map((v, i) => v + k * (a * F[0][i] + b * F[2][i]))), s = fine(n); if (s > t.s + 0.0004) { t.s = s; t.n = n; up = true; break; } } if (!up) break; }
  const n = t.n;
  // dentro del plano: la dirección en la que el avión es más largo y más bajo
  const F = frameOf(n, [0, 0, 1]); let best = null; const Q = rotP(P, F); for (let a = -90; a < 90; a += 2) { const c = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180); let m = 0, mm = 0, k = 0; for (let i = 0; i < Q.length; i += 3) { const z = -s * Q[i] + c * Q[i + 2]; m += z; mm += z * z; k++; } const v = mm / k - (m / k) ** 2; if (!best || v < best.v) best = { v, a }; }
  const c = Math.cos(best.a * Math.PI / 180), s = Math.sin(best.a * Math.PI / 180); return mat([[c, 0, s], [0, 1, 0], [-s, 0, c]], F);
}
/* Ejes del archivo → ejes de avión. Devuelve la rotación 3×3 (filas = x atrás, y derecha, z arriba), el centro y cuánto fiarse. forced: los ejes ya vienen puestos (x atrás, y derecha, z arriba) y sólo se mide */
function orient(pos, forced = false) {
  const { P } = samples(pos), box = bounds(P), full = bounds(pos), S = Math.max(...box.size); if (!(S > 0)) return null;
  if (forced) {
    const m = mirror(P, box, 1), c = [(full.lo[0] + full.hi[0]) / 2, m.c, (full.lo[2] + full.hi[2]) / 2], k = 1000 / (2 * Math.max(full.hi[1] - m.c, m.c - full.lo[1], 1e-9)), R = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], Q = apply(pos, R, c, k), b = bounds(Q), F = measureFrame(Q, b);
    return { R, c, k, sym: m.s, v: votes(F, Q, b), P: Q, box: b, F, size: full.size };
  }
  const M = [0, 1, 2].map((a) => mirror(P, box, a)), top = Math.max(...M.map((m) => m.s));
  let span = [0, 1, 2].filter((a) => M[a].s > top - 0.05).sort((a, b) => full.size[b] - full.size[a])[0];
  // entre los casi iguales, el más largo suele ser el ala… salvo un cuerpo más largo que el ala: ahí manda la simetría
  if (M[span].s < top - 0.02) { const t = [0, 1, 2].find((a) => M[a].s === top); if (full.size[t] > 0.45 * full.size[span]) span = t; }
  const [i, j] = [0, 1, 2].filter((a) => a !== span), long = full.size[i] >= full.size[j] ? i : j, vert = long === i ? j : i, mk = (sx, sz) => { const R = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]; R[0][long] = sx; R[2][vert] = sz; const o = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; R[1] = o(R[2], R[0]); return R; };
  const c = [0, 0, 0]; c[span] = M[span].c; c[long] = (full.lo[long] + full.hi[long]) / 2; c[vert] = (full.lo[vert] + full.hi[vert]) / 2;
  const k = 1000 / (2 * Math.max(full.hi[span] - c[span], c[span] - full.lo[span])); let R = mk(1, 1), Q = apply(pos, R, c, k), b = bounds(Q), F = measureFrame(Q, b), v = votes(F, Q, b);
  const sx = v.n < 0 ? -1 : 1, sz = v.u < 0 ? -1 : 1; if (sx < 0 || sz < 0) { R = mk(sx, sz); Q = apply(pos, R, c, k); b = bounds(Q); F = measureFrame(Q, b); v = { ...votes(F, Q, b) }; }
  return { R, c, k, sym: M[span].s, v, P: Q, box: b, F, size: full.size };
}

/* ================================================================== el cuerpo y lo demás, ya orientado */
const NEXP = (() => { const T = []; const area = (n) => { let s = 0; for (let i = 0; i < 400; i++) s += (1 - ((i + 0.5) / 400) ** n) ** (1 / n) / 400; return s; }; for (let n = 1.1; n < 12.2; n += 0.1) T.push([area(n), n]); return (a) => { for (let i = 1; i < T.length; i++) if (T[i][0] >= a) return T[i - 1][1] + (T[i][1] - T[i - 1][1]) * (a - T[i - 1][0]) / (T[i][0] - T[i - 1][0]); return 12; }; })();
function wingAt(w, y) {                                          // {xl, xt, z} de una superficie a y de la raíz
  const p = w.plan; if (p.shape === 'elliptic') { const t = Math.min(1, y / p.L), c = p.cr * ellC(t), xl = p.x + p.er * (p.cr - c) + p.sw * t; return { xl, xt: xl + c, z: p.z0 + p.dz * y }; }
  const N = p.nodes; let i = 1; while (i < N.length - 1 && y > N[i].y) i++; const a = N[i - 1], b = N[i], t = (y - a.y) / (b.y - a.y); return { xl: a.xl + (b.xl - a.xl) * t, xt: a.xt + (b.xt - a.xt) * t, z: a.z + (b.z - a.z) * t };
}
function bodyOf(P, box, F, flat = false) {
  const { W, V } = F, n = 96, dx = box.size[0] / n, px = Array.from({ length: n }, (_, i) => box.lo[0] + dx * (i + 0.5)), S = slices(P, 0, px, 1, 2), out = [];
  const twist = W.map((w) => med(w.N.map((q) => (q.vt - q.vl) / Math.max(1, q.x1 - q.x0)))), arch = W.map((w) => (flat ? med(w.N.map((q) => ((q.b.v0 + q.b.v1) / 2 - q.v) / Math.max(1, q.x1 - q.x0))) : 0));      // flat: perfil de panza plana, todo por encima de su cuerda
  const band = (x, y, z) => W.some((w, i) => { const s = wingAt(w, Math.min(y, w.tip)), c = s.xt - s.xl, u = (x - s.xl) / c; if (u < -0.03 || u > 1.03 || y > w.tip + 3) return false; const m = s.z + (u - 0.5) * c * twist[i], h = Math.max(w.tc, 0.02) * c * 0.62 + 2.5, e = arch[i] * c; return z > m - h + Math.min(0, e) && z < m + h * 1.12 + Math.max(0, e); });
  const fin = (x, y, z) => V.some((v) => Math.abs(y - v.v) < 0.075 * v.c + 3 && z > v.y0 - 3 && x > v.N[v.N.length - 1].x0 - 0.12 * v.c - (z < v.y0 + 6 ? 3 : 0) && z <= v.y1 + 99);
  const gap = (x) => { let g = 0; for (const w of W) { const q = wingAt(w, 0), o = wingAt(w, 45), m = 0.06 * (q.xt - q.xl) + 4; if (x > Math.min(q.xl, o.xl) - m && x < Math.max(q.xt, o.xt) + m) g = Math.max(g, 1.25 * Math.max(w.tc, 0.04) * (q.xt - q.xl) + 4); } return g; };
  for (let i = 0; i < n; i++) {
    const s = S[i], x = px[i], keep = []; for (let k = 0; k < s.length; k += 4) { if (s[k] * s[k + 2] < 0) { const t = s[k] / (s[k] - s[k + 2]), zc = s[k + 1] + t * (s[k + 3] - s[k + 1]); s.push(0, zc, s[k + 2], s[k + 3]); s[k + 2] = 0; s[k + 3] = zc; } const y0 = Math.abs(s[k]), y1 = Math.abs(s[k + 2]), ym = (y0 + y1) / 2, zm = (s[k + 1] + s[k + 3]) / 2; if (band(x, ym, zm) && (Math.abs(s[k + 1] - s[k + 3]) < 3 * Math.abs(s[k] - s[k + 2]) + 2)) continue; if (fin(x, ym, zm)) continue; keep.push(y0, s[k + 1], y1, s[k + 3]); }
    const B = blobs(keep, 2).filter((b) => b.u0 < 9 || (b.u0 < 45 && gap(x) > 0)); // lo que quitó la franja del ala puede partir el cuerpo en dos (arriba y abajo): se vuelve a juntar
    B.sort((a, b) => a.v0 - b.v0); const join = Math.max(5, 1.4 * gap(x) + 3);
    for (let j = 1; j < B.length; j++) if (B[j].v0 - B[j - 1].v1 < join) { const a = B[j - 1], b = B[j]; a.seg = a.seg.concat(b.seg); a.v1 = Math.max(a.v1, b.v1); a.u0 = Math.min(a.u0, b.u0); a.u1 = Math.max(a.u1, b.u1); B.splice(j--, 1); }
    out.push({ x, B, all: s });
  }
  // sigue el cuerpo desde donde es más grande, hacia el morro y hacia la cola
  const big = (b) => Math.min(b.u1, 2.5 * (b.v1 - b.v0)) * (b.v1 - b.v0),      // (lo que quede de un ala es anchísimo y sin alto: no es el cuerpo)
    at = out.map((o) => o.B.reduce((m, b) => (!m || big(b) > big(m) ? b : m), null)); let i0 = -1; let bm = 0; for (let i = 4; i < n - 4; i++) { let m = Infinity; for (let j = i - 4; j <= i + 4; j++) m = Math.min(m, at[j] ? big(at[j]) : 0); if (m > bm) { bm = m; i0 = i; } } if (i0 < 0) for (let i = 0; i < n; i++) if (at[i] && (i0 < 0 || big(at[i]) > big(at[i0]))) i0 = i; if (i0 < 0) return null;
  { const L = []; for (let j = Math.max(0, i0 - 4); j <= Math.min(n - 1, i0 + 4); j++) if (at[j]) L.push(j); const zc = (j) => at[j].v0 + at[j].v1, m = med(L.map(zc)), h = med(L.map((j) => at[j].v1 - at[j].v0)), K = L.filter((j) => Math.abs(zc(j) - m) < 0.7 * h + 4); K.sort((a, b) => big(at[a]) - big(at[b])); if (K.length) i0 = K[(K.length - 1) >> 1]; }      // (uno normal de su vecindad)
  const rows = new Array(n).fill(null), read = (b, last = null) => {
    const top = Math.min(b.u1, last ? Math.max(1.6 * last.a + 6, 8) : 1e9), K = contour(b, Math.max(4, Math.min(60, Math.round(top / 1.5))), 0, top), m = K.T.length, T = K.T, Q = K.Q, in1 = Math.max(1, Math.ceil(m * 0.35)), hole = (v, up) => { const L = [...v.slice(0, in1)].filter(Number.isFinite), c = L.length ? med(L) : up ? -Infinity : Infinity; let e = c; for (let j = 0; j < m * 0.92; j++) if (Number.isFinite(v[j])) e = up ? Math.max(e, v[j]) : Math.min(e, v[j]); return [c, e]; };
    let zt = -Infinity, zb = Infinity; for (let j = 0; j < in1; j++) { zt = Math.max(zt, T[j]); zb = Math.min(zb, Q[j]); }
    // cuerpo abierto (tapa o cabina quitada): en el centro sólo está el otro lado; el borde del hueco dice dónde iba el lomo
    const [ct, et] = hole(T, true), [cb, eb] = hole(Q, false), all = et - eb; if (all > 0 && ct < et - 0.45 * all) zt = et; if (all > 0 && cb > eb + 0.45 * all) zb = eb; if (!Number.isFinite(zt) || !Number.isFinite(zb)) { zt = b.v1; zb = b.v0; }      // (centro vacío: suelo dentro del ala y cabina abierta)
    // pilón, montante, antena o pata: algo estrecho en el centro no es el lomo ni la panza
    { const A = (m * 0.25) | 0, Z = Math.ceil(m * 0.5), tt = med([...T.slice(A, Z)].filter(Number.isFinite)), tb = med([...Q.slice(A, Z)].filter(Number.isFinite)), mid = (tt + tb) / 2, h = tt - tb; if (Z > A + 1 && h > 0.35 * all) { if (zt - mid > 0.8 * h) zt = mid + 0.54 * h; if (mid - zb > 0.8 * h) zb = mid - 0.54 * h; } }
    const H = zt - zb; let e = 0, miss = 0; for (let j = 0; j < m; j++) { if (T[j] === -Infinity) { if (++miss > 3 && e) break; continue; } miss = 0; if (T[j] - Q[j] > 0.2 * H || j > m - 3) e = j + 1; }
    let up = 0, dn = 0, c = 0, zm = 0; for (let j = 0; j < e; j++) if (T[j] > -Infinity) { c++; zm = (T[j] + Q[j]) / 2; } for (let j = 0; j < e; j++) if (T[j] > -Infinity) { up += Math.max(0, (T[j] < zm ? zt : T[j]) - zm) / c; dn += Math.max(0, zm - (Q[j] > zm ? zb : Q[j])) / c; }
    return { a: e * K.du, zt, zb, zm, nt: NEXP(up / Math.max(zt - zm, 0.5)), nb: NEXP(dn / Math.max(zm - zb, 0.5)) };
  };
  rows[i0] = read(at[i0]);
  for (const d of [-1, 1]) { let last = rows[i0], miss = 0; const past = [last]; for (let i = i0 + d; i >= 0 && i < n; i += d) { const L = out[i].B.filter((b) => b.v0 < last.zt + 8 && b.v1 > last.zb - 8); if (!L.length) { if (++miss > (gap(px[i]) ? 60 : 4)) break; continue; } const K = past.slice(-17), zt = med(K.map((q) => q.zt)), zb = med(K.map((q) => q.zb)), on = (q) => Math.max(0, Math.min(q.v1, zt) - Math.max(q.v0, zb)) * Math.min(q.u1, 2 * last.a + 4), b = L.reduce((m, q) => (on(q) > on(m) || (on(q) === on(m) && big(q) > big(m)) ? q : m)), r = read(b, last);      // el que sigue al de antes, no el más grande: al lado puede haber una góndola, un flotador o una pala
      if (Math.abs(r.zt + r.zb - zt - zb) / 2 > 0.6 * Math.max(r.zt - r.zb, zt - zb) + 10) { if (++miss > 8) break; continue; } rows[i] = r; last = r; past.push(r); miss = 0; } }
  // dentro del ala el cuerpo puede no verse: se rellena; y si se pierde ahí para no volver, acaba en el borde de salida
  { let a = rows.findIndex(Boolean), b = n - 1; while (b > 0 && !rows[b]) b--; if (gap(px[b])) { let e = b; while (e < n - 1 && gap(px[e + 1])) e++; const te = Math.max(...W.map((w) => { const q = wingAt(w, 0); return px[b] > q.xl && px[b] < q.xt + 5 ? q.xt : -Infinity; })); while (b < e && px[b + 1] < te) b++; } for (let i = a; i <= b; i++) if (!rows[i]) rows[i] = { a: 0, zt: 0, zb: 0, zm: 0, nt: 2, nb: 2 }; }
  // donde pasa el ala, la franja quitada se pudo llevar el lomo o la panza: techo y panza salen del corte entero cerca del centro; lo demás, de los vecinos limpios
  const clean = rows.map((r, i) => !!r && r.a > 0 && !gap(px[i]));
  rows.forEach((r, i) => {
    if (!r || clean[i]) return; let p = i, q = i; while (p >= 0 && !clean[p]) p--; while (q < n && !clean[q]) q++; const A = rows[p] || rows[q], C = rows[q] || rows[p]; if (!A || !C) return; const t = q > p && p >= 0 && q < n ? (i - p) / (q - p) : 0, mix = (key) => A[key] + (C[key] - A[key]) * t, g = gap(px[i]);
    const e = { a: rows[i - 1] && q >= n ? rows[i - 1].a : mix('a'), zt: mix('zt'), zb: mix('zb') }, s = out[i].all, Z = []; for (let k = 0; k < s.length; k += 4) if (Math.min(Math.abs(s[k]), Math.abs(s[k + 2])) < 0.45 * e.a && !fin(px[i], (Math.abs(s[k]) + Math.abs(s[k + 2])) / 2, (s[k + 1] + s[k + 3]) / 2)) Z.push(s[k + 1], s[k + 3]);
    const hi = Math.max(...Z.filter((z) => z < e.zt + g)), lo = Math.min(...Z.filter((z) => z > e.zb - g)), ok = r.zt - r.zb > 0.6 * (e.zt - e.zb); r.zt = Number.isFinite(hi) && hi > e.zt - 0.35 * (e.zt - e.zb) ? hi : e.zt; r.zb = Number.isFinite(lo) && lo < e.zb + 0.35 * (e.zt - e.zb) ? lo : e.zb;
    if (!ok || r.a < 0.75 * e.a) { let a = 0; for (const b of out[i].B) if (b.u0 < 9 && b.v1 > e.zb - 5 && b.v0 < e.zt + 5) a = Math.max(a, b.u1); r.a = a > (q >= n ? 0.5 : 0.8) * e.a && a < (q >= n ? 1.15 : 1.6) * e.a ? a : e.a; r.zm = mix('zm'); r.nt = mix('nt'); r.nb = mix('nb'); }
  });
  let R = rows.map((r, i) => (r ? { x: px[i], ...r } : null)).filter(Boolean);
  // patas, ruedas, antenas y pilones salen en pocos cortes: mediana de 7
  const smooth = (key, k = 3) => { const v = R.map((r) => r[key]); R.forEach((r, i) => { const w = v.slice(Math.max(0, i - k), i + k + 1), m = med(w); if (Math.abs(v[i] - m) > 0.12 * Math.max(...R.map((q) => q.zt - q.zb))) r[key] = m; }); }; for (const key of ['a', 'zt', 'zb', 'zm']) smooth(key);
  return { rows: R, dx, seen: clean.filter(Boolean).length / Math.max(1, R.length) };
}

/* con una hélice a la vista, el motor y el cono que asoman no son cuerpo: se quitan de la punta (morro o cola) hasta donde el cuerpo ya es cuerpo */
/* ¿este punto es de un ala? Un canard o el centro de un ala volante también asoman delante, y no son una hélice */
const ofWing = (W, x, y, z) => W.some((w) => { if (y > w.tip + 2) return false; const s = wingAt(w, y), c = s.xt - s.xl; return x > s.xl - 0.1 * c - 4 && x < s.xt + 0.1 * c + 4 && Math.abs(z - s.z) < 0.2 * c + 3; });
function trimProp(B, P, W) {
  const R = B.rows, n = R.length, area = (r) => r.a * (r.zt - r.zb), far = Math.max(4, Math.round(0.12 * n)); if (n < 20) return;
  for (const back of [false, true]) {
    const at = (i) => R[back ? n - 1 - i : i], e = at(0), x0 = back ? at(far).x : R[0].x - 3 * B.dx, x1 = back ? R[n - 1].x + 3 * B.dx : at(far).x, zc = (e.zt + e.zb) / 2, m = [0, 0];
    for (let q = 0; q < P.length; q += 3) if (P[q] > x0 && P[q] < x1) { const y = Math.abs(P[q + 1]), g = P[q + 2] - zc, h = Math.abs(g), i = g > 0 ? 1 : 0; if (h > 0.3 * y && y > 0.2 * h && y < 160 && h < 190 && Math.hypot(y, h) > m[i] && (back || !ofWing(W, P[q], y, P[q + 2]))) m[i] = Math.hypot(y, h); }
    const seen = back ? (Math.min(...m) > 0.75 * Math.max(...m) ? Math.max(...m) : 0) : Math.max(...m);         // detrás también hay derivas: una hélice sobresale igual por arriba que por abajo
    const ref = at(far); if (seen < 1.8 * Math.max(ref.a, (ref.zt - ref.zb) / 2, 12)) continue;
    let cut = 0; for (let i = 0; i < far; i++) if (area(at(i)) < 0.42 * area(at(Math.min(far, i + 3)))) cut = i + 1;
    if (cut) R.splice(back ? R.length - cut : 0, cut);
    B.prop = back ? 'back' : 'front'; break;
  }
}

/* bultos del ala = góndolas o tubos de cola: tramos de cortes seguidos en los que algo asoma por delante o por detrás */
function pods(F, body, P) {
  const out = [], w = F.W[0]; if (!w) return out; const all = [...w.A.bumps], hw = body ? Math.max(...body.rows.map((r) => r.a)) : 0, G = []; all.sort((a, b) => a.c - b.c);
  for (const q of all) { const f = q.x0 - q.b.u0, r = q.b.u1 - q.x1, ch = q.x1 - q.x0; if (q.c < hw + 2 * F.dy || q.c > 0.94 * w.tip || (f < 0.07 * ch && r < 0.4 * ch)) continue; const g = G[G.length - 1]; if (g && q.c - g[g.length - 1].c < 2.6 * F.dy) g.push(q); else G.push([q]); }
  for (const g of G) { const y0 = g[0].c - F.dy / 2, y1 = g[g.length - 1].c + F.dy / 2, d = y1 - y0; const long = g.some((q) => q.b.u1 - q.x1 > 0.75 * (q.x1 - q.x0)); if (d > 0.3 * F.Bh || (g.length < 2 && !long)) continue; const m = g[(g.length - 1) >> 1], x0 = Math.min(...g.map((q) => q.b.u0)), x1 = Math.max(...g.map((q) => q.b.u1)), z0 = med(g.map((q) => q.b.v0)), z1 = med(g.map((q) => q.b.v1)); out.push({ y: (y0 + y1) / 2, d, x0, x1, z: (z0 + z1) / 2, h: z1 - z0, fwd: m.x0 - x0, back: x1 - m.x1, ch: m.x1 - m.x0, zw: m.v }); }
  // góndolas colgadas (sólo el pilón toca el ala): cadenas cortas, gordas y tan anchas como altas. Una rueda es igual de larga que alta; un flotador, larguísimo
  for (const p of F.s.flat) { const h = med(p.N.map((q) => q.h)), c = Math.max(...p.N.map((q) => q.x1 - q.x0)), y = (p.y0 + p.y1) / 2, a = wingAt(w, y); if (p.y0 < hw * 0.8 || y > 0.62 * w.tip || c < 1.25 * h || c > 6 * h || p.len < 0.45 * h || p.len > 2 * h || h < 14 || p.x + c / 2 < a.xl || p.x - c / 2 > a.xt - 0.3 * (a.xt - a.xl) || p.v > a.z || a.z - p.v > 3 * h || out.some((q) => Math.abs(q.y - y) < 40)) continue; out.push({ y, d: p.len, x0: p.x - c / 2, x1: p.x + c / 2, z: p.v, h, fwd: Math.max(a.xl - p.x + c / 2, 0.11 * (a.xt - a.xl)), back: 0, ch: a.xt - a.xl, zw: a.z, hang: true }); }
  // turbina en conducto: dos láminas iguales, una sobre otra, tan separadas como anchas
  const D = F.s.flat.filter((p) => p.y0 > hw && p.y1 < 0.75 * w.tip && p.t < 0.3 && p.c > 14);
  for (const a of D) for (const b of D) { const d = a.v - b.v, l = Math.max(a.len, b.len); if (d < 10 || Math.abs(a.x - b.x) > 0.15 * a.c || Math.abs(a.c - b.c) > 0.2 * a.c || Math.max(Math.abs(a.y0 - b.y0), Math.abs(a.y1 - b.y1)) > Math.max(9, 0.45 * d) || l < 0.55 * d || l > 1.7 * d || a.c < 0.6 * d || a.c > 4 * d) continue; const y = (Math.min(a.y0, b.y0) + Math.max(a.y1, b.y1)) / 2; if (out.some((q) => Math.abs(q.y - y) < 40)) continue; const g = wingAt(w, y); out.push({ y, d, x0: a.x - a.c / 2, x1: a.x + a.c / 2, z: (a.v + b.v) / 2, h: d, fwd: g.xt - g.xl, back: 0, ch: g.xt - g.xl, zw: g.z, hang: true }); }
  // turbina bajo el ala de un avión de línea: por delante del ala se ve suelta y redonda, siempre en el mismo sitio. (Un carenado de rueda cuelga mucho más abajo)
  if (!out.length) {
    const n = 28, a = wingAt(w, 0.15 * w.tip), b = wingAt(w, 0.6 * w.tip), c = a.xt - a.xl, x0 = a.xl - 0.8 * c, dx = (Math.max(a.xl, b.xl) - x0) / n, R = [];
    slices(P, 0, Array.from({ length: n }, (_, i) => x0 + dx * (i + 0.5)), 1, 2).forEach((s, i) => { for (let k = 0; k < s.length; k += 2) s[k] = Math.abs(s[k]); for (const q of blobs(s, 2, 1, 1)) { const W = q.u1 - q.u0, h = q.v1 - q.v0, y = (q.u0 + q.u1) / 2, z = (q.v0 + q.v1) / 2, g = wingAt(w, y); if (q.u0 < hw || q.u1 > 0.72 * w.tip || W < 12 || W > 130 || W / h < 0.6 || W / h > 1.7 || x0 + dx * i > g.xl - 2 || g.z - z < 0.25 * h || g.z - z > 1.6 * h) continue; const r = R.find((r) => Math.abs(r.y - y) < 6 && Math.abs(r.z - z) < 6); if (r) { r.n++; r.d = Math.max(r.d, W); r.h = Math.max(r.h, h); } else R.push({ y, z, d: W, h, n: 1 }); } });
    for (const r of R.sort((p, q) => q.n - p.n)) { if (r.n < 3 || out.some((q) => Math.abs(q.y - r.y) < 40)) continue; let u = Infinity, v = -Infinity; for (let q = 0; q < P.length; q += 3) if (((Math.abs(P[q + 1]) - r.y) / r.d) ** 2 + ((P[q + 2] - r.z) / r.h) ** 2 < 0.3) { u = Math.min(u, P[q]); v = Math.max(v, P[q]); } const g = wingAt(w, r.y); if (v - u < 1.25 * r.h || v - u > 6 * r.h) continue; out.push({ y: r.y, d: r.d, x0: u, x1: v, z: r.z, h: r.h, fwd: g.xl - u, back: 0, ch: g.xt - g.xl, zw: g.z, hang: true, guess: true }); }
  }
  return out;
}
/* ¿está todo junto? parte de la superficie que queda suelta, a más de un 1–2 % de la envergadura del trozo mayor. side: la que además no cruza el centro (un ala apartada del cuerpo). tailX: dónde empieza la cola (suelta porque falta dibujar su tubo: eso se perdona en «odd») */
function looseShare(P, box, tailX) {
  const { P: S } = samples(P, 60000), h = 9, D = box.size.map((s) => Math.ceil(s / h) + 3), n = S.length / 3, at = new Map(), cell = new Int32Array(n);
  for (let i = 0; i < n; i++) { const a = [0, 1, 2].map((j) => Math.floor((S[3 * i + j] - box.lo[j]) / h) + 1), key = (a[0] * D[1] + a[1]) * D[2] + a[2]; cell[i] = key; at.set(key, (at.get(key) || 0) + 1); }
  const seen = new Set(), all = [], near = [], yOf = (k) => Math.abs((Math.floor(k / D[2]) % D[1] - 0.5) * h + box.lo[1]); for (let dx = -1; dx < 2; dx++) for (let dy = -1; dy < 2; dy++) for (let dz = -1; dz < 2; dz++) near.push((dx * D[1] + dy) * D[2] + dz);
  for (const k0 of at.keys()) { if (seen.has(k0)) continue; seen.add(k0); const st = [k0]; let m = 0, y = Infinity, x = Infinity; while (st.length) { const k = st.pop(); m += at.get(k); y = Math.min(y, yOf(k)); x = Math.min(x, k); for (const d of near) if (at.has(k + d) && !seen.has(k + d)) { seen.add(k + d); st.push(k + d); } } all.push([m / n, y, (Math.floor(x / (D[1] * D[2])) - 1) * h + box.lo[0]]); }
  all.sort((a, b) => b[0] - a[0]); const rest = all.slice(1); return { loose: rest.reduce((s, q) => s + q[0], 0), odd: rest.reduce((s, q) => s + (q[2] < tailX ? q[0] : 0), 0), side: rest.reduce((s, q) => s + (q[1] > 1.5 * h ? q[0] : 0), 0) + (all[0][1] > 1.5 * h ? all[0][0] : 0) };
}
/* rampa: 0 hasta a, 1 desde b (o al revés si a > b) */
const ramp = (v, a, b) => clamp((v - a) / (b - a), 0, 1);
/* ¿es un avión entero? Las proporciones de cualquier avión, con mucho margen. → [0–1, motivo] */
function judge(M, O, F) {
  const w = M.wings[0], b = M.body, L = O.box.size[0] / 1000, fin = M.fins[0], H = M.wings.find((q) => q.role === 'htail'), main = F.W[0], AR = 2 * w.span / Math.max(1, w.cr + w.ct), perfil = Math.abs(O.v.nose.perfil || 0);
  const quarter = Math.abs(Math.atan((w.sweep + 0.25 * (w.ct - w.cr)) / (w.span / 2))) * 180 / Math.PI, solid = b && !b.weak;
  let s = ramp(O.sym, 0.8, 0.95) * ramp(main.N.length, 8, 28) * ramp(main.plan.err / main.c, 0.12, 0.06) * ramp(w.cover, 0.35, 0.6);      // simétrico, y con un ala de borde limpio
  s *= ramp(AR, 0.9, 1.3) * ramp(AR, 42, 32) * ramp(w.tc, 0.3, 0.22) * ramp(L, 3, 2.5);
  s *= ramp(Math.max(...M.wings.map((q) => q.span)), 700, 900);         // lo más ancho de un avión es un ala
  if (Math.abs(O.v.n) < 0.8 && Math.abs(O.v.u) < 0.8) s *= 0.75;      // ni morro ni techo claros
  if (b) s *= ramp(b.W, 440, 350) * ramp(b.H, 440, 350) * ramp(b.L, 3000, 2500);
  if (s < 0.45) return [s, 'shape'];
  if (M.layout === 'tailless') { if (!fin && (quarter < 9 || (!solid && perfil < 0.8))) return [0.2, 'wing']; }      // un ala sola: ni deriva, ni flecha que la haga volar sin cola
  else {
    if (!b || b.L < 170) return [0.2, 'shape'];
    if (M.layout === 'tandem' && (AR > 26 || b.L < 300)) return [0.2, 'shape'];
    if (H && !fin && Math.abs(H.dih) < 18) s *= 0.8 * ramp(b.W, 330, 240) * ramp(O.box.size[2], 60, 100);      // cola plana y sin deriva: raro
  }
  return [s, s > 0.45 ? '' : 'shape'];
}
/* La medida completa. pos: triángulos en ejes del archivo; todo sale en «mil» = envergadura 1000, con x = 0 en el morro del cuerpo e y = 0 en el centro */
export function measure(pos, hint = null) {
  const turn = hint && Array.isArray(hint.R) && hint.R.length === 3 && hint.R.every((r) => Array.isArray(r) && r.length === 3 && r.every(Number.isFinite)) ? hint.R : null;
  if (!pos || pos.length < 36) return measure0(new Float32Array(0));
  const spin = (R, forced = false) => { const A = apply(pos, R, [0, 0, 0], 1), N = measure0(A, forced); N.R = mat(N.R, R); const c = N.c; N.c = [0, 1, 2].map((j) => R[0][j] * c[0] + R[1][j] * c[1] + R[2][j] * c[2]); return N; };
  if (turn) { const N = spin(turn, true); N.asked = true; return N; }      // la persona dijo cómo está puesto: no se busca nada
  let M = measure0(pos);
  if (M.sym < 0.985) { const R = straighten(pos); if (R) { const N = spin(R); if (N.sym > M.sym + 0.006) { M = N; M.turned = true; } } }
  if (!M.ok && !M.wings.length) for (const g of [10, -10]) { const a = g * Math.PI / 180, N = spin(mat([[Math.cos(a), 0, Math.sin(a)], [0, 1, 0], [-Math.sin(a), 0, Math.cos(a)]], M.R)); if (N.ok) { M = N; M.tilt = g; break; } }      // sentado sobre la cola: tan inclinado que las alas no parecían alas
  for (let k = 0; k < 2 && M.wings && M.wings.length; k++) {            // posado o con el morro caído: ala y cola inclinadas por igual
    const w = M.wings[0], h = M.wings.find((q) => q.role === 'htail' || q.role === 'canard' || q.role === 'tandem'), t = h ? (Math.sign(w.inc) === Math.sign(h.inc) ? (h.role === 'htail' && Math.abs(h.dih) < 18 ? h.inc : Math.min(Math.abs(w.inc), Math.abs(h.inc)) * Math.sign(w.inc)) : 0) : Math.abs(w.inc) > 6 ? w.inc : 0; if (Math.abs(t) < 2.5) break;
    const a = -t * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), Y = [[c, 0, s], [0, 1, 0], [-s, 0, c]], N = spin(mat(Y, M.R)); if (!N.ok && M.ok) break; const f = N.wings[0]; if (!f || Math.abs(f.inc) > Math.abs(w.inc) + 1) break; N.tilt = (M.tilt || 0) + t; N.turned = M.turned; M = N;
  }
  return M;
}
function measure0(pos, forced = false) {
  const O = pos.length ? orient(pos, forced) : null; if (!O) return { ok: false, why: 'empty', sure: 0, sym: 0, turned: false, tilt: 0, warn: [], R: [[1, 0, 0], [0, 1, 0], [0, 0, 1]], c: [0, 0, 0], k: 1, x0: 0, wings: [], fins: [], body: null, pods: [], booms: [], layout: 'conventional', tail: 'none', engine: null, engineSure: 0, conf: {} };
  let B = O.F.W.length ? bodyOf(O.P, O.box, O.F) : null; const wideOf = (b) => (b ? 2 * Math.max(...b.rows.map((r) => r.a)) : 0);
  if (wideOf(B) > 380) { const b = bodyOf(O.P, O.box, O.F, true); if (b && b.rows.length > 5 && wideOf(b) < 0.7 * wideOf(B)) B = b; }      // un «cuerpo» tan ancho es el ala de panza plana de un entrenador, que se coló
  const F = O.F, warn = [], main = F.W[0] || null, big = main ? main.area * 2 : 0, box = O.box;
  const M = { ok: false, why: main ? '' : 'shape', sure: 0, sym: +clamp(O.sym, 0, 1).toFixed(3), turned: false, tilt: 0, R: O.R, c: O.c, k: O.k, size: O.size, votes: { nose: O.v.n, up: O.v.u }, x0: 0, box: { lo: box.lo, hi: box.hi }, wings: [], fins: [], body: null, pods: [], layout: 'conventional', tail: 'none', engine: null, warn };
  if (!main) return M;
  if (B) trimProp(B, O.P, F.W);
  const x0 = B && B.rows.length > 5 ? B.rows[0].x - B.dx / 2 : box.lo[0], useful = F.W.filter((w) => w.area * 2 > 0.035 * big);
  M.x0 = x0;
  const wing = (w) => { const p = w.plan, a = wingAt(w, 0), t = wingAt(w, w.tip), n = p.nodes ? p.nodes.map((q) => ({ y: q.y, x: q.xl - x0, c: q.xt - q.xl, z: q.z })) : null; return { span: 2 * w.tip, cr: a.xt - a.xl, ct: t.xt - t.xl, x: a.xl - x0, sweep: t.xl - a.xl, z: a.z, dih: Math.atan2(t.z - a.z, w.tip) * 180 / Math.PI, shape: p.shape, tip: p.tip, nodes: n, er: p.er, sw: p.sw, tc: w.tc, twist: -Math.atan(med(w.N.slice(0, 8).map((q) => (q.vt - q.vl) / (q.x1 - q.x0))) - med(w.N.slice(-12).map((q) => (q.vt - q.vl) / (q.x1 - q.x0)))) * 180 / Math.PI, inc: -Math.atan(med(w.N.slice(-12).map((q) => (q.vt - q.vl) / (q.x1 - q.x0)))) * 180 / Math.PI, area: 2 * w.c * w.tip, err: p.err, cover: w.N.length * F.dy / w.tip, xm: w.x - x0 }; };
  const L = useful.map(wing).map((w, i) => ({ ...w, cam: cam(useful[i]) })), m = L[0]; M.wings = [m]; m.role = 'main';
  for (const w of L.slice(1)) {
    const r = w.area / m.area, back = (w.xm - m.xm) / m.cr, over = Math.min(w.x + w.cr, m.x + m.cr) - Math.max(w.x, m.x);
    if (over > 0.3 * Math.min(w.cr, m.cr) && Math.abs(w.z - m.z) > 0.35 * m.cr) w.role = w.z > m.z ? 'upper' : 'lower';
    else if (over > 0.6 * Math.min(w.cr, m.cr) && Math.abs(back) < 0.3 && Math.abs(w.z - m.z) > 18 && w.span < 0.7 * m.span) w.role = w.z > m.z ? 'upper' : 'lower';      // las alitas de abajo de un ala en alto
    else if (back > 0) w.role = r > 0.55 && w.span > 0.62 * m.span ? 'tandem' : 'htail'; else w.role = r > 0.55 && w.span > 0.62 * m.span ? 'front' : 'canard';
    if (['upper', 'lower'].includes(w.role) && w.span < 0.3 * m.span) continue;      // una peana o un cartel no es otra ala
    if (['upper', 'lower'].includes(w.role) || !M.wings.some((q) => q.role === w.role)) M.wings.push(w);
  }
  const f = M.wings.find((w) => w.role === 'front'); if (f) { f.role = 'main'; m.role = 'tandem'; M.wings.sort((a, b) => (a.role === 'main' ? -1 : b.role === 'main' ? 1 : 0)); }
  { const t = M.wings.find((w) => w.role === 'tandem'); if (t && t.xm > M.wings[0].xm && M.wings.some((w) => w.role === 'upper' || w.role === 'lower')) t.role = 'htail'; }      // detrás de un biplano: es la cola, por grande que sea
  const H = M.wings.find((w) => w.role === 'htail');
  // derivas
  for (const v of F.V) { const N = v.N.map((q) => ({ ...q, c: q.c - v.y0 + F.dz / 2 })), top = zTop(O.P, v, F) , h = top - v.y0 + F.dz / 2, p = planform(N, h), n = p.nodes || [{ y: 0, ...at0(p, 0) }, { y: h, ...at0(p, h) }], a = n[0], e = n[n.length - 1], y = v.N[v.N.length - 1].v, yt = v.N[0].v; if (H && Math.abs(H.dih) > 18 && v.v > 6) continue; M.fins.push({ y: Math.abs(y) < 7 ? 0 : v.v, z: v.y0 - F.dz / 2, h, cr: a.xt - a.xl, ct: e.xt - e.xl, x: a.xl - x0, sweep: e.xl - a.xl, cant: Math.atan2(yt - y, v.y1 - v.y0) * 180 / Math.PI, xm: v.x - x0, err: p.err, area: v.c * h }); }
  M.fins.sort((a, b) => b.area - a.area); const fc = M.fins.find((v) => v.y === 0), fs = M.fins.find((v) => v.y > 0 && (!fc || v.area > 0.5 * fc.area)); M.fins = fs && (!fc || fs.area > 0.8 * fc.area || (H && fs.y > 0.85 * H.span / 2)) ? [fs] : fc ? [fc] : [];
  const fin = M.fins[0];
  // deriva de placa en la punta: la superficie acaba en su centro, no en su cara de fuera
  if (fin && fin.y) for (const w of M.wings) { const h = w.span / 2; if (fin.y > 0.9 * h && fin.y < h && h - fin.y < 0.18 * fin.cr && fin.x < w.x + w.sweep + w.ct * 1.3 && fin.x + fin.cr > w.x + w.sweep - 0.3 * w.ct) cutTip(w, fin.y); }
  const up = M.wings.filter((w) => w.role === 'upper' || w.role === 'lower').length, has = (r) => M.wings.some((w) => w.role === r);
  M.layout = up > 1 ? 'triplane' : up ? 'biplane' : has('tandem') ? 'tandem' : has('canard') && !H ? 'canard' : H ? 'conventional' : 'tailless';
  if (H) M.tail = Math.abs(H.dih) > 18 ? (H.dih > 0 ? 'v' : 'inv_v') : !fin ? 'conventional' : fin.y > 0 ? (fin.y > 0.86 * H.span / 2 && fin.y < 1.12 * H.span / 2 ? 'h' : 'twin') : ((u) => (u > 0.86 ? 't' : u > 0.27 ? 'cruciform' : 'conventional'))((H.z - fin.z) / fin.h);
  // cuerpo
  if (B && B.rows.length > 5) { const R = B.rows.map((r) => ({ x: r.x - x0, a: r.a, zt: r.zt, zb: r.zb, zm: r.zm, nt: r.nt, nb: r.nb })), W = 2 * Math.max(...R.map((r) => r.a)), top = Math.max(...R.map((r) => r.zt)), bot = Math.min(...R.map((r) => r.zb)); M.body = { L: R[R.length - 1].x + B.dx / 2, W, H: top - bot, zc: (top + bot) / 2, rows: R, dx: B.dx }; if (W < 0.022 * 1000 && M.body.H > 4 * W) M.body.flat = true; if (W < 14 || M.body.L < 0.12 * box.size[0]) M.body.weak = true; }
  // tubos y góndolas
  const Q = pods(F, B, O.P).map((q) => ({ ...q, x0: q.x0 - x0, x1: q.x1 - x0 })); M.booms = Q.filter((q) => q.back > 0.75 * q.ch && q.d < 0.09 * 1000).slice(0, 1); if (H && M.booms.length && !fin && M.booms[0].y > 0.88 * H.span / 2 && M.booms[0].y < H.span / 2) cutTip(H, M.booms[0].y); M.pods = Q.filter((q) => q.fwd > 0.1 * q.ch && !M.booms.includes(q) && q.d > 12 && q.h < 1.5 * q.ch).slice(0, 2);
  const under = (p) => p.zw - p.z > 0.3 * p.h && p.h > 45 && p.x1 - p.x0 < 4 * p.h;      // colgada de un soporte por debajo del ala: turbina, no motor de hélice
  M.engine = M.pods.length > 1 ? 'quad' : M.pods.length ? (M.pods[0].hang || under(M.pods[0]) ? 'edf_pods' : 'twin') : null; M.engineSure = M.engine ? (M.pods.some((p) => p.guess) ? 0.8 : 1) : 0;
  if (!M.engine && M.body) {                                          // hélice a la vista, pilón encima del cuerpo, tobera abierta… o no se sabe
    const b = M.body, P = O.P, disc = (xa, xb, z, tilted = false) => { const m = [0, 0]; for (let q = 0; q < P.length; q += 3) if (P[q] > xa && P[q] < xb) { const y = Math.abs(P[q + 1]), g = P[q + 2] - z, h = Math.abs(g), i = g > 0 ? 1 : 0; if ((!tilted || (h > 0.3 * y && y > 0.2 * h && y < 160 && h < 190)) && Math.hypot(y, h) > m[i] && (tilted || !ofWing(F.W, P[q], y, P[q + 2]))) m[i] = Math.hypot(y, h); } return tilted && Math.min(...m) < 0.75 * Math.max(...m) ? 0 : Math.max(...m); };      // tilted: detrás hay alas y derivas; sólo cuenta lo que va en diagonal y sobresale igual por arriba que por abajo, como las palas
    const r0 = b.rows[2], r1 = b.rows[b.rows.length - 3], dn = disc(box.lo[0] - 1, x0 + 0.035 * box.size[0], (r0.zt + r0.zb) / 2), dt = b.weak ? 0 : disc(x0 + b.L - 6, x0 + b.L + 0.06 * box.size[0], (r1.zt + r1.zb) / 2, true), pyl = F.s.up.find((v) => Math.abs(v.v) < 7 && !(fin && Math.abs(v.x - x0 - fin.xm) < 2) && v.c > 12 && v.y1 - v.y0 > 0.03 * F.Bh && v.x > main.x - 1.1 * main.c && v.x < main.x + 0.8 * main.c && v.y1 > b.zc + 0.5 * b.H && v.t < 0.7 && v.y1 - med(b.rows.filter((r) => Math.abs(r.x + x0 - v.x) < 0.5 * v.c + b.dx).map((r) => r.zt)) > 0.22 * b.H);
    const wingish = M.layout === 'tailless' && (b.weak || b.L < 1.6 * M.wings[0].cr);
    if (dn > Math.max(1.7 * Math.max(r0.a, 12), 0.65 * (r0.zt - r0.zb))) { M.engine = 'nose'; M.engineSure = 1; M.prop = 2 * dn; } else if (B.prop === 'back') { M.engine = 'pusher'; M.engineSure = 0.95; M.prop = 2 * dt; } else if (M.layout === 'canard' || wingish) { M.engine = 'pusher'; M.engineSure = 0.3; } else if (M.booms.length) { M.engine = 'pusher'; M.engineSure = 0.6; } else if (pyl) { M.engine = 'pylon'; M.engineSure = 0.6; M.pylon = { x: pyl.x - x0, z0: pyl.y0, z1: pyl.y1 }; }
    else if (dt > 1.9 * Math.max(r1.a, 12) && !H) { M.engine = 'pusher'; M.engineSure = 0.5; } else if (r1.a * (r1.zt - r1.zb) > 0.3 * Math.max(...b.rows.map((r) => r.a * (r.zt - r.zb))) && main.tc < 0.135 && (M.wings[0].sweep > 0.2 * M.wings[0].span / 2 || M.wings[0].ct < 0.4 * M.wings[0].cr)) { M.engine = 'edf'; M.engineSure = 0.5; } else M.engine = 'nose';
  }
  if (!M.engine) M.engine = 'pusher';
  if (M.engineSure === 0 && M.body && H && H.x > 1.04 * M.body.L && ((fin && fin.y) || M.tail === 'inv_v')) { M.engine = 'pusher'; M.engineSure = 0.4; }      // dos tubos y góndola corta: lo normal es que empuje
  // ruedas: tan largas como altas, estrechas y por debajo del cuerpo
  if (M.body) { const b = M.body, Z = F.s.flat.filter((p) => { const h = med(p.N.map((q) => q.h)), c = med(p.N.map((q) => q.x1 - q.x0)); return h > 16 && c / h > 0.7 && c / h < 1.45 && p.len < 0.75 * h && p.v < b.zc - 0.35 * b.H; }).map((p) => ({ x: p.x - x0, y: (p.y0 + p.y1) / 2, z: p.v, d: med(p.N.map((q) => q.x1 - q.x0)) })), side = Z.filter((q) => q.y > 0.03 * F.Bh + 8).sort((a, c) => c.d - a.d)[0]; if (side) M.gear = { kind: side.x < m.x + 0.25 * m.cr + 0.12 * m.cr ? 'taildragger' : 'tricycle', y: side.y, x: side.x, d: side.d, z: side.z }; }
  const [sure, why] = judge(M, O, F), { loose, side, odd } = looseShare(O.P, box, x0 + Math.min(H ? H.x : Infinity, fin ? fin.x : Infinity, 1e6) - 40), short = !M.body || M.body.L < 0.45 * box.size[0]; M.loose = +loose.toFixed(3); M.side = +side.toFixed(3);
  M.why = why || (side > LOOSE || (odd > LOOSE && short) ? 'parts' : ''); M.ok = !M.why; M.sure = +(M.why === 'parts' ? 0.3 * sure : sure).toFixed(2);
  if (Math.max(odd, side) > 0.05) warn.push('parts');
  M.conf = confidence(M, O, F, B);
  if (O.sym < 0.93) warn.push('sym'); if (Math.abs(O.v.n) < 0.8) warn.push('nose'); if (Math.abs(O.v.u) < 0.8) warn.push('up');
  for (const w of M.wings) delete w.cover;
  return M;
}
/* Cuánto fiarse de cada dato (0–1). Umbrales comprobados con pruebas/e2/confianza.mjs: lo que pasa de 0,8 falla menos de un 1 % de la envergadura en 97 de cada 100 */
function confidence(M, O, F, B) {
  const r2 = (v) => +clamp(v, 0, 1).toFixed(2), surf = (w) => (w ? ramp(w.err / Math.max(w.cr, 1), 0.05, 0.008) * ramp(w.cover, 0.3, 0.7) * ramp(w.cr, 14, 30) : 0), main = M.wings[0], H = M.wings.find((w) => w.role === 'htail'), W2 = M.wings.filter((w) => w !== main && w !== H), fin = M.fins[0], b = M.body, sym = ramp(O.sym, 0.85, 0.96), whole = M.why ? 0.3 : 1;
  const nose = r2(0.5 + Math.abs(O.v.n) * 0.3), up = r2(0.5 + Math.abs(O.v.u) * 0.3), clean = B && b ? B.seen : 0, wing = surf(main) * sym;
  const tail = H ? surf(H) : M.fins.length || W2.length ? 0.7 : 0.4, finC = fin ? ramp(fin.err / Math.max(fin.cr, 1), 0.08, 0.015) : M.tail === 'v' || M.tail === 'inv_v' ? 0.9 : 0.2;
  return { nose, up, span: r2(sym * whole), wing: r2(wing * whole), height: r2(wing * whole), wings: r2(W2.length ? Math.min(...W2.map(surf)) * whole : 0.9 * whole), tail: r2(Math.min(tail, H && !fin && Math.abs(H.dih) < 18 ? 0.5 : 1) * whole), fin: r2(finC * whole),
    body: r2(b ? (b.weak ? 0.3 : 0.45 + 0.55 * ramp(clean, 0.15, 0.45)) * whole : 0), end: r2(b && !b.weak ? ((H && H.x > b.L * 1.04) || M.loose > 0.05 ? 0.6 : B.prop === 'back' ? 0.7 : 0.9) * whole : 0), foil: main.tc > 0.03 ? 0.5 : 0, engine: r2(M.engineSure), gear: M.gear ? 0.4 : 0.2 };
}
function cutTip(w, y) {
  const t = 2 * y / w.span, N = w.nodes; w.ct = w.cr + (w.ct - w.cr) * t; w.sweep *= t; w.span = 2 * y;
  if (N && N.length > 1) { const a = N[N.length - 2], b = N[N.length - 1], u = (y - a.y) / (b.y - a.y || 1); if (u > 0) { for (const q of ['x', 'c', 'z']) b[q] = a[q] + (b[q] - a[q]) * u; b.y = y; w.ct = b.c; w.sweep = b.x - N[0].x; } }
}
const LOOSE = 0.12;
const at0 = (p, y) => { const t = Math.min(1, y / p.L), c = p.cr * ellC(t), xl = p.x + p.er * (p.cr - c) + p.sw * t; return { xl, xt: xl + c }; };
const cam = (w) => { let b = 0, n = 0; for (const q of w.N.slice(2)) { const K = contour(q.b, 24); let s = 0, k = 0; for (let i = 3; i < 21; i++) if (K.T[i] > -Infinity) { s += ((K.T[i] + K.Q[i]) / 2 - (q.vl + (q.vt - q.vl) * (i + 0.5) / 24)) / (q.x1 - q.x0); k++; } if (k > 8) { b += s / k; n++; } } return n ? b / n : 0; };
const zTop = (P, v, F) => { const o = v.N[0]; let m = o.c; for (let q = 0; q < P.length; q += 3) { const z = P[q + 2]; if (z > m && z < o.c + 1.2 * F.dz && P[q] > o.x0 - 0.5 * v.c && P[q] < o.x1 + 0.6 * v.c && Math.abs(Math.abs(P[q + 1]) - o.v) < 0.1 * v.c + 2) m = z; } return m; };

/* De qué tamaño es: la envergadura en mm. raw: en unidades del archivo; unit: la que diga el archivo ('mm' | 'cm' | 'in' | 'm' | …) o null.
   Sin unidad se adivina por el tamaño, y pulgadas y centímetros se confunden: por eso «sure» es bajo y la envergadura queda siempre a la vista. */
const UNITS = { mm: 1, millimeter: 1, cm: 10, centimeter: 10, in: 25.4, inch: 25.4, m: 1000, meter: 1000, ft: 304.8, foot: 304.8, micron: 0.001 }, SHORT = { millimeter: 'mm', centimeter: 'cm', inch: 'in', meter: 'm', foot: 'ft' };
export function guessSpan(raw, unit = null) {
  const out = (mm, u, sure) => ({ span: Math.round(clamp(mm, 400, 2500)), unit: u, sure: mm >= 400 && mm <= 2500 ? sure : Math.min(sure, 0.4), mm: Math.round(mm) });
  if (!(raw > 0) || !Number.isFinite(raw)) return { span: 1000, unit: null, sure: 0, mm: 0 };
  if (unit && UNITS[unit]) { const mm = raw * UNITS[unit], u = SHORT[unit] || unit; if (mm > 120 && mm < 6000) return out(mm, u, 1); return { ...out(1000, u, 0.2), mm: Math.round(mm) }; }      // un avión de verdad (10 m) o un llavero: se empieza en 1 m
  if (raw >= 260 && raw <= 6000) return out(raw, 'mm', raw >= 400 ? 0.9 : 0.5);
  if (raw >= 0.25 && raw <= 6) return out(raw * 1000, 'm', 0.9);
  if (raw >= 12 && raw < 99) return out(raw * 25.4, 'in', 0.5);
  if (raw >= 99 && raw < 260) return out(raw * 10, 'cm', 0.4);             // (o un avión de juguete en milímetros)
  return { span: 1000, unit: null, sure: 0, mm: 0 };
}
