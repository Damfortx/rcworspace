// «Convertir»: la geometría de la piel de la persona. Sin dependencias y sin DOM: corre en importconv_worker.js y, en las pruebas, en node.
//   prepare(pos)            sopa de triángulos → piezas cerradas (soldar, quitar repetidos, tapar bordes abiertos). No usa las normales. S.src: de qué triángulo de pos sale cada uno
//   field(S, lo, hi, o)     distancia con signo a la piel: une piezas cruzadas, llena lo encerrado, engrosa bordes finos. {free:true} = pieza sin piel (cuna, cuerno): todo es macizo
//   carve(G, ops)           esa piel + operaciones (pared, cortes, agujeros, refuerzos) → malla cerrada con aristas vivas (contorneado dual)
//   simplify · check · noCrumbs · bodies · stlOf · spansAlong · touch
// La rejilla va por bloques de 8×8×8 y sólo existen los que tocan la piel: una punta de ala en flecha ocupa 43 millones de nudos en su caja y se guardan unos pocos.
// Todo en mm. Por dentro = negativo.

/* Un cálculo largo es un generador que para de vez en cuando (yield): así el Worker puede respirar, y al cancelar el navegador lo suelta en el acto en vez de esperar 2 s.
   run(g) lo hace de un tirón (pruebas) · breathe(g) respira cada 60 ms */
export function run(g) { for (;;) { const r = g.next(); if (r.done) return r.value; } }
let lap = 0; const gap = () => new Promise((ok) => { const c = new MessageChannel(); c.port1.onmessage = () => { c.port1.close(); ok(); }; c.port2.postMessage(0); });
export async function breathe(g) { for (;;) { const r = g ? g.next() : { done: true }; if (performance.now() - lap > 60) { await gap(); lap = performance.now(); } if (r.done) return r.value; } }

/* ------------------------------------------------------------------ 1. la sopa, en piezas cerradas (suma módulo 2: el borde de cualquier sopa siempre son lazos) */
/* un modelo con las esquinas sueltas (cada triángulo con las suyas, a centésimas unas de otras) no tiene ni una arista compartida: se juntan las que estén a menos de 0,05… 0,4 mm. Sólo si con eso casa de verdad */
export function prepare(pos, eps = 0.01) {
  const torn = (S) => S.stats.open / Math.max(1, S.stats.edges); let best = sew(pos, eps); if (torn(best) < 0.3) return best;
  for (const r of [0.05, 0.15, 0.4]) { const S = sew(snap(pos, r), eps); if (torn(S) < 0.5 * torn(best) && S.stats.kept > 0.5 * best.stats.kept) best = S; if (torn(best) < 0.05) break; }
  return best;
}
/* cada esquina se va a la primera que se vio a menos de r (el orden de los triángulos no cambia) */
function snap(pos, r) {
  const out = new Float32Array(pos), H = new Map(), cell = (v) => Math.floor(v / r) + 32768, key = (a, b, c) => (a * 65536 + b) * 65536 + c;
  for (let i = 0; i < pos.length; i += 3) { const x = pos[i], y = pos[i + 1], z = pos[i + 2]; if (!Number.isFinite(x + y + z)) continue; const a = cell(x), b = cell(y), c = cell(z); let m = r * r, o = -1;
    for (let u = -1; u < 2; u++) for (let v = -1; v < 2; v++) for (let w = -1; w < 2; w++) { const L = H.get(key(a + u, b + v, c + w)); if (L) for (const j of L) { const d = (pos[j] - x) ** 2 + (pos[j + 1] - y) ** 2 + (pos[j + 2] - z) ** 2; if (d < m) { m = d; o = j; } } }
    if (o < 0) { const k = key(a, b, c), L = H.get(k); if (L) L.push(i); else H.set(k, [i]); } else { out[i] = pos[o]; out[i + 1] = pos[o + 1]; out[i + 2] = pos[o + 2]; } }
  return out;
}
function sew(pos, eps) {
  const n = pos.length / 3, id = new Uint32Array(n), cap = 1 << Math.ceil(Math.log2(n * 2 + 16)), H = new Int32Array(cap).fill(-1), V = new Float64Array(pos.length); let nv = 0; const g = 1 / eps;
  for (let i = 0; i < n; i++) {
    if (!(i % 3) && !Number.isFinite(pos[3 * i] + pos[3 * i + 1] + pos[3 * i + 2] + pos[3 * i + 3] + pos[3 * i + 4] + pos[3 * i + 5] + pos[3 * i + 6] + pos[3 * i + 7] + pos[3 * i + 8])) { id[i] = id[i + 1] = id[i + 2] = 0; i += 2; continue; }   // un triángulo con números rotos no cuenta
    const a = Math.round(pos[3 * i] * g), b = Math.round(pos[3 * i + 1] * g), c = Math.round(pos[3 * i + 2] * g); let h = (Math.imul(a, 73856093) ^ Math.imul(b, 19349663) ^ Math.imul(c, 83492791)) >>> 0; h = (h ^ (h >>> 15)) & (cap - 1);
    for (;;) { const j = H[h]; if (j < 0) { H[h] = nv; V[3 * nv] = a * eps; V[3 * nv + 1] = b * eps; V[3 * nv + 2] = c * eps; id[i] = nv++; break; } if (V[3 * j] === a * eps && V[3 * j + 1] === b * eps && V[3 * j + 2] === c * eps) { id[i] = j; break; } h = (h + 1) & (cap - 1); }
  }
  const ek = (a, b) => (a < b ? a * nv + b : b * nv + a), rep = new Map(), T0 = [], S0 = [], src = new Int32Array(n / 3).fill(-1); let dup = 0;
  for (let t = 0; t < n; t += 3) { const a = id[t], b = id[t + 1], c = id[t + 2]; if (a === b || b === c || a === c) continue; const lo = Math.min(a, b, c), hi = Math.max(a, b, c), k = (lo * nv + (a + b + c - lo - hi)) + hi / nv / 2, r = rep.get(k); if (r !== undefined) { dup++; T0[r + 3] = 1; src[t / 3] = r / 4; continue; } rep.set(k, T0.length); src[t / 3] = T0.length / 4; T0.push(a, b, c, 0); }
  rep.clear(); let E = new Map(); const add = (k) => E.set(k, (E.get(k) || 0) + 1); for (let q = 0; q < T0.length; q += 4) { add(ek(T0[q], T0[q + 1])); add(ek(T0[q + 1], T0[q + 2])); add(ek(T0[q + 2], T0[q])); }
  // un triángulo repetido: si sus aristas ya casan sin él, era un tabique por dentro y sobra; si no, era una copia y se queda uno
  const T = []; for (let q = 0; q < T0.length; q += 4) { const a = T0[q], b = T0[q + 1], c = T0[q + 2]; if (T0[q + 3]) { const K = [ek(a, b), ek(b, c), ek(c, a)], even = K.filter((k) => { const m = E.get(k) - 1; return m > 0 && m % 2 === 0; }).length; if (even >= 2) { for (const k of K) E.set(k, E.get(k) - 1); S0.push(-1); continue; } } S0.push(T.length / 3); T.push(a, b, c); }
  const up = new Int32Array(nv).map((_, i) => i), f = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  for (let q = 0; q < T.length; q += 3) { const r = f(T[q]); up[f(T[q + 1])] = r; up[f(T[q + 2])] = r; }
  // bordes abiertos → lazos → tapas
  const next = new Map(), edges = E.size; let open = 0, multi = 0; for (const [k, m] of E) { if (m > 2) multi++; if (m & 1) { open++; const a = Math.floor(k / nv), b = k - a * nv; (next.get(a) || next.set(a, []).get(a)).push(b); (next.get(b) || next.set(b, []).get(b)).push(a); } }
  const W = Array.from(V.subarray(0, 3 * nv)), caps = [], capOf = []; E = null;
  for (const [s] of next) for (;;) {
    let L = next.get(s); if (!L || !L.length) break; const path = [s], at = new Map([[s, 0]]); let v = s;
    for (;;) {
      L = next.get(v); if (!L || !L.length) break; const w = L.pop(), M = next.get(w); M.splice(M.indexOf(v), 1);
      if (at.has(w)) { const i = at.get(w), loop = path.splice(i + 1); loop.unshift(w); for (const q of loop) if (q !== w) at.delete(q); if (loop.length > 2) caps.push(loop); v = w; } else { at.set(w, path.length); path.push(w); v = w; }
    }
  }
  const nt0 = T.length / 3, holes = [];
  for (const L of caps) {
    let per = 0; const c = [0, 0, 0]; for (let i = 0; i < L.length; i++) { const a = L[i], b = L[(i + 1) % L.length]; per += Math.hypot(W[3 * a] - W[3 * b], W[3 * a + 1] - W[3 * b + 1], W[3 * a + 2] - W[3 * b + 2]); for (let j = 0; j < 3; j++) c[j] += W[3 * a + j] / L.length; }
    holes.push({ n: L.length, per, c, comp: f(L[0]) });
    if (L.length === 3) T.push(...L); else { const m = W.length / 3; W.push(...c); for (let i = 0; i < L.length; i++) T.push(L[i], L[(i + 1) % L.length], m); }
  }
  // por piezas sueltas, seguidas en memoria
  const nt = T.length / 3, C = new Map(); for (let t = 0; t < nt; t++) { let r = T[3 * t] < nv ? f(T[3 * t]) : -1; (C.get(r) || C.set(r, []).get(r)).push(t); }
  const P = Float64Array.from(W), TT = new Uint32Array(3 * nt), isCap = new Uint8Array(nt), comps = [], now = new Int32Array(nt), moved = new Map(); let k = 0;
  for (const [r, L] of [...C].sort((a, b) => b[1].length - a[1].length)) {
    const o = { t0: k, t1: k + L.length, lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9], holes: holes.filter((h) => h.comp === r), area: 0, vol: 0, on: true };
    for (const t of L) { now[t] = k; isCap[k] = t >= nt0 ? 1 : 0; for (let j = 0; j < 3; j++) { const v = TT[3 * k + j] = T[3 * t + j]; for (let x = 0; x < 3; x++) { o.lo[x] = Math.min(o.lo[x], P[3 * v + x]); o.hi[x] = Math.max(o.hi[x], P[3 * v + x]); } } k++; }
    // una hoja sin grosor (su tapa es tan grande como ella) no encierra nada: se queda sin tapa y sólo recibe el grosor mínimo
    let own = 0, lid = 0; for (let t = o.t0; t < o.t1; t++) { const [a, b, c] = [0, 1, 2].map((j) => 3 * TT[3 * t + j]), u = [0, 1, 2].map((j) => P[b + j] - P[a + j]), v = [0, 1, 2].map((j) => P[c + j] - P[a + j]), s = Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2; if (isCap[t]) lid += s; else own += s; } o.area = own; o.lid = lid / (own || 1);
    if (o.lid > 0.85) { o.sheet = true; let e = o.t1; for (let t = o.t0; t < e; t++) while (t < e && isCap[t]) { e--; for (let j = 0; j < 3; j++) TT[3 * t + j] = TT[3 * e + j]; isCap[t] = isCap[e]; isCap[e] = 1; moved.set(e, t); } o.t1 = e; }
    comps.push(o);
  }
  for (let i = 0; i < src.length; i++) { const q = src[i] < 0 ? -1 : S0[src[i]]; let z = q < 0 ? -1 : now[q]; if (moved.has(z)) z = moved.get(z); src[i] = z; }
  return { V: P, T: TT, isCap, comps, src, stats: { tris: n / 3, kept: nt0, dup, open, edges, multi, loops: caps.length, comps: comps.length } };
}

/* ------------------------------------------------------------------ geometría suelta */
const Q = new Float64Array(3);                                                    // el punto más cercano, de salida
export function near2(P, a, b, c, px, py, pz) {                                          // distancia² de un punto a un triángulo (Ericson)
  const ax = P[a], ay = P[a + 1], az = P[a + 2], abx = P[b] - ax, aby = P[b + 1] - ay, abz = P[b + 2] - az, acx = P[c] - ax, acy = P[c + 1] - ay, acz = P[c + 2] - az, apx = px - ax, apy = py - ay, apz = pz - az;
  const d1 = abx * apx + aby * apy + abz * apz, d2 = acx * apx + acy * apy + acz * apz; let u = 0, v = 0;
  if (!(d1 <= 0 && d2 <= 0)) {
    const bpx = px - P[b], bpy = py - P[b + 1], bpz = pz - P[b + 2], d3 = abx * bpx + aby * bpy + abz * bpz, d4 = acx * bpx + acy * bpy + acz * bpz;
    if (d3 >= 0 && d4 <= d3) u = 1; else {
      const vc = d1 * d4 - d3 * d2;
      if (vc <= 0 && d1 >= 0 && d3 <= 0) u = d1 / (d1 - d3); else {
        const cpx = px - P[c], cpy = py - P[c + 1], cpz = pz - P[c + 2], d5 = abx * cpx + aby * cpy + abz * cpz, d6 = acx * cpx + acy * cpy + acz * cpz;
        if (d6 >= 0 && d5 <= d6) v = 1; else {
          const vb = d5 * d2 - d1 * d6, va = d3 * d6 - d5 * d4;
          if (vb <= 0 && d2 >= 0 && d6 <= 0) v = d2 / (d2 - d6); else if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) { v = (d4 - d3) / (d4 - d3 + (d5 - d6)); u = 1 - v; } else { const q = 1 / (va + vb + vc); u = vb * q; v = vc * q; }
        }
      }
    }
  }
  if (!(u === u && v === v)) { u = 0; v = 0; }
  const x = ax + abx * u + acx * v, y = ay + aby * u + acy * v, z = az + abz * u + acz * v; Q[0] = x; Q[1] = y; Q[2] = z; return (px - x) * (px - x) + (py - y) * (py - y) + (pz - z) * (pz - z);
}
/* cortes de una recta paralela al eje ax que pasa por (u, v) con cada pieza → tramos macizos [[a, b]…], ya unidos */
export function spansAlong(S, ax, u, v) {
  const P = S.V, T = S.T, i1 = (ax + 1) % 3, i2 = (ax + 2) % 3, out = []; u += 1.3e-5; v += 0.7e-5;
  if (S.fast) {                                                                    // con índice: casillas en el plano perpendicular (se hace una vez, cuando ya nada se mueve)
    const G = (S.fast[ax] ||= columns(S, ax, i1, i2)), i = Math.floor((u - G.a) / G.s), j = Math.floor((v - G.b) / G.s), L = i < 0 || j < 0 || i >= G.n || j >= G.m ? null : G.L[i + G.n * j]; if (!L) return []; const X = new Map();
    for (const t of L) { const r = cross1(P, T, t, ax, i1, i2, u, v); if (r === r) { const c = G.of[t], q = X.get(c); if (q) q.push(r); else X.set(c, [r]); } } for (const q of X.values()) { q.sort((a, b) => a - b); for (let i = 0; i + 1 < q.length; i += 2) out.push([q[i], q[i + 1]]); }
  } else for (const C of S.comps) {
    if (!C.on || C.sheet || u < C.lo[i1] || u > C.hi[i1] || v < C.lo[i2] || v > C.hi[i2]) continue; const X = [];
    for (let t = C.t0; t < C.t1; t++) { const r = cross1(P, T, t, ax, i1, i2, u, v); if (r === r) X.push(r); }
    X.sort((a, b) => a - b); for (let i = 0; i + 1 < X.length; i += 2) out.push([X[i], X[i + 1]]);
  }
  out.sort((a, b) => a[0] - b[0]); const J = []; for (const s of out) { const l = J[J.length - 1]; if (l && s[0] <= l[1] + 1e-6) l[1] = Math.max(l[1], s[1]); else J.push([...s]); } return J;
}
function columns(S, ax, i1, i2) {
  const P = S.V, T = S.T; let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const C of S.comps) if (C.on && !C.sheet) { a = Math.min(a, C.lo[i1]); b = Math.min(b, C.lo[i2]); c = Math.max(c, C.hi[i1]); d = Math.max(d, C.hi[i2]); } const s = Math.max(1, Math.max(c - a, d - b) / 160), n = Math.max(1, Math.ceil((c - a) / s + 1e-6)), m = Math.max(1, Math.ceil((d - b) / s + 1e-6)), L = new Array(n * m), of = new Uint16Array(T.length / 3);
  S.comps.forEach((C, q) => { if (!C.on || C.sheet) return; for (let t = C.t0; t < C.t1; t++) { of[t] = q; const v = [0, 1, 2].map((j) => 3 * T[3 * t + j]), u0 = Math.min(P[v[0] + i1], P[v[1] + i1], P[v[2] + i1]), u1 = Math.max(P[v[0] + i1], P[v[1] + i1], P[v[2] + i1]), w0 = Math.min(P[v[0] + i2], P[v[1] + i2], P[v[2] + i2]), w1 = Math.max(P[v[0] + i2], P[v[1] + i2], P[v[2] + i2]); for (let j = Math.floor((w0 - b) / s); j <= Math.min(m - 1, Math.floor((w1 - b) / s)); j++) for (let i = Math.floor((u0 - a) / s); i <= Math.min(n - 1, Math.floor((u1 - a) / s)); i++) (L[i + n * j] ||= []).push(t); } });
  return { a, b, s, n, m, L, of };
}
function cross1(P, T, t, ax, i1, i2, u, v) {                                      // dónde corta la recta al triángulo t (NaN si no). Las aristas se evalúan siempre en el mismo orden: el recuento par/impar es exacto
  let k = 0, s = 0; const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2];
  if (Math.max(P[a + i1], P[b + i1], P[c + i1]) < u || Math.min(P[a + i1], P[b + i1], P[c + i1]) > u || Math.max(P[a + i2], P[b + i2], P[c + i2]) < v || Math.min(P[a + i2], P[b + i2], P[c + i2]) > v) return NaN;
  const e = (p, q) => { if (P[p + i2] > v === P[q + i2] > v) return; if (p > q) { const w = p; p = q; q = w; } if (P[p + i1] + (P[q + i1] - P[p + i1]) * (v - P[p + i2]) / (P[q + i2] - P[p + i2]) > u) k ^= 1; };
  e(a, b); e(b, c); e(c, a); if (!k) return NaN;
  const nx = (P[b + i1] - P[a + i1]) * (P[c + i2] - P[a + i2]) - (P[b + i2] - P[a + i2]) * (P[c + i1] - P[a + i1]); if (!nx) return P[a + ax];
  const w1 = ((u - P[a + i1]) * (P[c + i2] - P[a + i2]) - (v - P[a + i2]) * (P[c + i1] - P[a + i1])) / nx, w2 = ((P[b + i1] - P[a + i1]) * (v - P[a + i2]) - (P[b + i2] - P[a + i2]) * (u - P[a + i1])) / nx;
  s = P[a + ax] + w1 * (P[b + ax] - P[a + ax]) + w2 * (P[c + ax] - P[a + ax]); return s;
}
/* profundidad exacta de un punto dentro del macizo (+ dentro). skip: pieza que no cuenta */
export function depth(S, x, y, z) {
  const inside = spansAlong(S, 2, x, y).some(([a, b]) => z > a && z < b); let m = 1e18;
  for (const C of S.comps) { if (!C.on) continue; const dx = Math.max(C.lo[0] - x, 0, x - C.hi[0]), dy = Math.max(C.lo[1] - y, 0, y - C.hi[1]), dz = Math.max(C.lo[2] - z, 0, z - C.hi[2]); if (dx * dx + dy * dy + dz * dz > m) continue;
    for (let t = C.t0; t < C.t1; t++) { const d = near2(S.V, 3 * S.T[3 * t], 3 * S.T[3 * t + 1], 3 * S.T[3 * t + 2], x, y, z); if (d < m) { if (inside && buried(S, C, Q[0], Q[1], Q[2])) continue; m = d; } } }
  return (inside ? 1 : -1) * Math.sqrt(m);
}
function buried(S, own, x, y, z) { for (const C of S.comps) { if (C === own || !C.on || C.sheet || x < C.lo[0] || x > C.hi[0] || y < C.lo[1] || y > C.hi[1] || z < C.lo[2] || z > C.hi[2]) continue; let k = 0; for (let t = C.t0; t < C.t1; t++) { const r = cross1(S.V, S.T, t, 2, 0, 1, x + 1.3e-5, y + 0.7e-5); if (r > z) k ^= 1; } if (k) return true; } return false; }

/* ¿cuánto se hunde una pieza en las demás? {in: mm hundida (0 si no toca), gap, dir: hacia la más cercana} */
export function touch(S, own) {
  const P = S.V, vs = new Set(); for (let t = 3 * own.t0; t < 3 * own.t1; t++) vs.add(S.T[t]); const L = [...vs], st = Math.max(1, Math.floor(L.length / 150)), O = S.comps.filter((C) => C !== own && C.on && C.hi.every((v, j) => v > own.lo[j] - 20) && C.lo.every((v, j) => v < own.hi[j] + 20)), r = { in: 0, gap: 1e9, dir: [0, 0, 0] };
  for (let i = 0; i < L.length; i += st) { const x = P[3 * L[i]], y = P[3 * L[i] + 1], z = P[3 * L[i] + 2]; let m = 1e18, d = null, ins = false;
    for (const C of O) { if (x < C.lo[0] - 20 || x > C.hi[0] + 20 || y < C.lo[1] - 20 || y > C.hi[1] + 20 || z < C.lo[2] - 20 || z > C.hi[2] + 20) continue; let k = 0; for (let t = C.t0; t < C.t1; t++) { const q = near2(P, 3 * S.T[3 * t], 3 * S.T[3 * t + 1], 3 * S.T[3 * t + 2], x, y, z); if (q < m) { m = q; d = [Q[0] - x, Q[1] - y, Q[2] - z]; } if (cross1(P, S.T, t, 2, 0, 1, x + 1.3e-5, y + 0.7e-5) > z) k ^= 1; } if (k) ins = true; }
    if (!d) continue; const g = Math.sqrt(m); if (ins) { if (g > r.in) { r.in = g; r.gap = 0; r.dir = d.map((v) => -v); } } else if (!r.in && g < r.gap) { r.gap = g; r.dir = d; } }
  return r;
}
/* ------------------------------------------------------------------ 2. la rejilla: distancia con signo a la piel */
const RUN = new Uint8Array(256), ODD = new Uint8Array(256); for (let b = 0; b < 256; b++) { let s = 0, r = 0; for (let i = 0; i < 8; i++) { s ^= (b >> i) & 1; r |= s << i; } RUN[b] = r; ODD[b] = s; }   // de «aquí cambia» a «aquí es dentro», de 8 en 8
const more = (a, n) => { const b = new a.constructor(Math.max(n, a.length * 2)); b.set(a); return b; };
export const field = (...a) => run(fieldG(...a));
export function* fieldG(S, lo, hi, { h = 0.7, deep = 4.6, edge = 0.45, free = false, slit = 4 } = {}) {
  const P = S && S.V, T = S && S.T, o = lo.map((v) => v - 2.5 * h - 0.0137), [bx, by, bz] = hi.map((v, i) => Math.ceil((Math.ceil((v - o[i]) / h) + 4) / 8)), nx = 8 * bx, ny = 8 * by, nz = 8 * bz, dim = [nx, ny, nz], s2 = nx * ny, N = s2 * nz, lim = deep + h, end = o.map((v, i) => v + (dim[i] - 1) * h);
  if (!(N > 0 && N < 2 ** 31)) throw new RangeError('grid');
  const bits = new Uint8Array(N / 8), map = new Int32Array(bx * by * bz).fill(-1); let ns = 0, cap = 1024, D = new Float32Array(cap * 512), who = new Int32Array(cap * 512), sb = new Int32Array(cap);
  const G = { o, h, nx, ny, nz, bx, by, bz, map, bits, lim, N, thin: 0 }; if (free) { bits.fill(255); G.D = D.subarray(0, 0); G.ns = 0; return G; }
  const slot = (b) => { let s = map[b]; if (s >= 0) return s; if (ns === cap) { cap *= 2; D = more(D, cap * 512); who = more(who, cap * 512); sb = more(sb, cap); } s = map[b] = ns++; sb[s] = b; D.fill(1e9, s * 512, s * 512 + 512); who.fill(-1, s * 512, s * 512 + 512); return s; };
  const bit = (n) => (bits[n >> 3] >> (n & 7)) & 1;
  // a) dentro o fuera: cada pieza por su cuenta (par / impar en líneas a lo largo de x) y se suman
  for (const C of S.comps) {
    if (!C.on || C.sheet || C.hi[1] < o[1] || C.lo[1] > end[1] || C.hi[2] < o[2] || C.lo[2] > end[2] || C.hi[0] < o[0]) continue;
    const j0 = Math.max(0, Math.floor((C.lo[1] - o[1]) / h)), j1 = Math.min(ny - 1, Math.ceil((C.hi[1] - o[1]) / h)), k0 = Math.max(0, Math.floor((C.lo[2] - o[2]) / h)), k1 = Math.min(nz - 1, Math.ceil((C.hi[2] - o[2]) / h)), wj = j1 - j0 + 1, W = new Uint8Array(bx * wj * (k1 - k0 + 1));
    for (let t = C.t0; t < C.t1; t++) { if (!(t & 255)) yield;
      const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], J0 = Math.max(j0, Math.ceil((Math.min(P[a + 1], P[b + 1], P[c + 1]) - o[1]) / h)), J1 = Math.min(j1, Math.floor((Math.max(P[a + 1], P[b + 1], P[c + 1]) - o[1]) / h)), K0 = Math.max(k0, Math.ceil((Math.min(P[a + 2], P[b + 2], P[c + 2]) - o[2]) / h)), K1 = Math.min(k1, Math.floor((Math.max(P[a + 2], P[b + 2], P[c + 2]) - o[2]) / h));
      for (let k = K0; k <= K1; k++) for (let j = J0; j <= J1; j++) { const x = cross1(P, T, t, 0, 1, 2, o[1] + j * h, o[2] + k * h); if (x === x) { const i = Math.max(0, Math.ceil((x - o[0]) / h)); if (i < nx) W[(i >> 3) + bx * (j - j0 + wj * (k - k0))] ^= 1 << (i & 7); } }
    }
    yield; for (let k = k0; k <= k1; k++) for (let j = j0; j <= j1; j++) { let c = 0, q = bx * (j - j0 + wj * (k - k0)), r = bx * (j + ny * k); for (let i = 0; i < bx; i++, q++, r++) { const w = W[q]; if (w || c) { bits[r] |= RUN[w] ^ (c ? 255 : 0); c ^= ODD[w]; } } }
  }
  // a2) rendijas de menos de `slit` mm entre dos macizos (la bisagra dibujada de un alerón) se tapan: si no, el ala saldría en dos. A lo largo (x) y a lo ancho (y)
  const wide = Math.floor(slit / h), fill = [], line = nx >> 3; if (wide > 0) {
    const put = (n) => { bits[n >> 3] |= 1 << (n & 7); fill.push(n); };
    for (let r = 0, n0 = 0; r < ny * nz; r++, n0 += nx) { if (!(r & 4095)) yield; let li = -1e9; for (let b = 0; b < bx; b++) { const w = bits[(n0 >> 3) + b]; if (!w) continue; const i0 = 8 * b; if (w === 255) { const g = i0 - li - 1; if (g > 0 && g <= wide) for (let i = li + 1; i < i0; i++) put(n0 + i); li = i0 + 7; continue; } for (let i = 0; i < 8; i++) if ((w >> i) & 1) { const g = i0 + i - li - 1; if (g > 0 && g <= wide) for (let e = li + 1; e < i0 + i; e++) put(n0 + e); li = i0 + i; } } }
    for (let k = 0; k < nz; k++) { yield; for (let j = 0; j < ny - 2; j++) { const r = line * (j + ny * k); for (let b = 0; b < line; b++) { let e = bits[r + b] & ~bits[r + b + line]; if (!e) continue; for (let m = 2; m <= wide + 1 && j + m < ny && e; m++) { const back = e & bits[r + b + m * line]; if (!back) continue; e &= ~back; for (let q = 1; q < m; q++) for (let i = 0; i < 8; i++) if ((back >> i) & 1 && !bit(8 * (r + b + q * line) + i)) put(8 * (r + b + q * line) + i); } } } }
  }
  // b) distancia exacta pegado a la piel
  const R = 1.75 * h, R2 = R * R, X = [0, 0, 0], at3 = [0, 0, 0];
  for (const C of S.comps) {
    if (!C.on || C.hi.some((v, i) => v < o[i] - R) || C.lo.some((v, i) => v > end[i] + R)) continue;
    for (let t = C.t0; t < C.t1; t++) { if (!(t & 63)) yield;
      const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2]; let out = false; const lo3 = [0, 0, 0], hi3 = [0, 0, 0];
      for (let x = 0; x < 3; x++) { lo3[x] = Math.max(0, Math.ceil((Math.min(P[a + x], P[b + x], P[c + x]) - R - o[x]) / h)); hi3[x] = Math.min(dim[x] - 1, Math.floor((Math.max(P[a + x], P[b + x], P[c + x]) + R - o[x]) / h)); if (lo3[x] > hi3[x]) out = true; } if (out) continue;
      const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2], n = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx], L = Math.hypot(n[0], n[1], n[2]); let w = 0; if (Math.abs(n[1]) > Math.abs(n[w])) w = 1; if (Math.abs(n[2]) > Math.abs(n[w])) w = 2;
      const p = (w + 1) % 3, q = (w + 2) % 3, flat = L > 1e-9, half = flat ? R * L / Math.abs(n[w]) : 1e9, sg = flat ? Math.sign(n[w]) : 1, E = [];
      if (flat) for (const [e, f] of [[a, b], [b, c], [c, a]]) { const dx = P[f + p] - P[e + p], dy = P[f + q] - P[e + q], l = Math.hypot(dx, dy); if (l > 1e-9) E.push(-dy * sg / l, dx * sg / l, P[e + p], P[e + q]); }   // las aristas, para saltarse las columnas que caen lejos
      for (let kq = lo3[q]; kq <= hi3[q]; kq++) { const yq = o[q] + kq * h; for (let kp = lo3[p]; kp <= hi3[p]; kp++) {
        const yp = o[p] + kp * h; let far = false; for (let e = 0; e < E.length; e += 4) if ((yp - E[e + 2]) * E[e] + (yq - E[e + 3]) * E[e + 1] < -R) { far = true; break; } if (far) continue;
        let w0 = lo3[w], w1 = hi3[w]; if (flat) { const c0 = P[a + w] - ((yp - P[a + p]) * n[p] + (yq - P[a + q]) * n[q]) / n[w]; w0 = Math.max(w0, Math.ceil((c0 - half - o[w]) / h)); w1 = Math.min(w1, Math.floor((c0 + half - o[w]) / h)); }
        X[p] = yp; X[q] = yq; at3[p] = kp; at3[q] = kq;
        for (let kw = w0; kw <= w1; kw++) { X[w] = o[w] + kw * h; const d = near2(P, a, b, c, X[0], X[1], X[2]); if (d > R2) continue; at3[w] = kw; const s = slot((at3[0] >> 3) + bx * ((at3[1] >> 3) + by * (at3[2] >> 3))), i = 512 * s + (at3[0] & 7) + 8 * (at3[1] & 7) + 64 * (at3[2] & 7); if (d < D[i]) { D[i] = d; who[i] = t; } }
      } }
    }
  }
  // la boca de una rendija tapada no tiene triángulos: su piel son puntos sueltos, en medio de cada nudo de dentro y su vecino de fuera
  const NT = T.length / 3, mouth = []; for (const n of fill) { const k = (n / s2) | 0, j = ((n - k * s2) / nx) | 0, i = n - k * s2 - j * nx; if (i < 1 || j < 1 || k < 1 || i > nx - 2 || j > ny - 2 || k > nz - 2) continue;
    for (let a = 0; a < 3; a++) for (let e = -1; e < 2; e += 2) { const i2 = i + (a === 0 ? e : 0), j2 = j + (a === 1 ? e : 0), k2 = k + (a === 2 ? e : 0); if (bit(i2 + nx * (j2 + ny * k2))) continue; const t = NT + mouth.length / 3; mouth.push(o[0] + (i + i2) / 2 * h, o[1] + (j + j2) / 2 * h, o[2] + (k + k2) / 2 * h); for (const [x, y, z] of [[i, j, k], [i2, j2, k2]]) { const q = 512 * slot((x >> 3) + bx * ((y >> 3) + by * (z >> 3))) + (x & 7) + 8 * (y & 7) + 64 * (z & 7); if (h * h / 4 < D[q]) { D[q] = h * h / 4; who[q] = t; } } } }
  // c) lo encerrado cuenta como macizo (cabinas huecas, dobles pieles)   d) piel tapada por otra pieza (ala que entra en el cuerpo): no es piel, porque a los dos lados es macizo
  const dirs = []; for (let z = -1; z < 2; z++) for (let y = -1; y < 2; y++) for (let x = -1; x < 2; x++) if (x || y || z) dirs.push(x + nx * (y + ny * z));
  const cell = (s, f) => { const b = sb[s], i0 = 8 * (b % bx), j0 = 8 * (((b / bx) | 0) % by), k0 = 8 * ((b / bx / by) | 0); let q = 512 * s; for (let k = k0; k < k0 + 8; k++) for (let j = j0; j < j0 + 8; j++) for (let i = i0; i < i0 + 8; i++, q++) if (who[q] >= 0) f(q, i, j, k); };
  let F = []; const near = ns; for (let s = 0; s < near; s++) { if (!(s & 255)) yield; cell(s, (q, i, j, k) => { let skin = false; if (i > 0 && j > 0 && k > 0 && i < nx - 1 && j < ny - 1 && k < nz - 1) { const n = i + nx * (j + ny * k); if (!bit(n)) skin = true; else for (let d = 0; d < 26; d++) if (!bit(n + dirs[d])) { skin = true; break; } if (skin) F.push(n); } if (skin) D[q] = Math.sqrt(D[q]); else { D[q] = 1e9; who[q] = -1; } }); }
  // e) hacia dentro, el triángulo más cercano pasa de vecino a vecino. Si lo más cercano de ese triángulo ya está enterrado en otra pieza (el lomo del cuerpo bajo la cabina), no es piel: cuenta la última parte vista, para que no salgan tabiques por dentro y la esquina quede maciza
  const deepIn = (x, y, z) => { const i = Math.floor((x - o[0]) / h), j = Math.floor((y - o[1]) / h), k = Math.floor((z - o[2]) / h); if (i < 0 || j < 0 || k < 0 || i > nx - 2 || j > ny - 2 || k > nz - 2) return false; const n = i + nx * (j + ny * k); return bit(n) && bit(n + 1) && bit(n + nx) && bit(n + nx + 1) && bit(n + s2) && bit(n + s2 + 1) && bit(n + s2 + nx) && bit(n + s2 + nx + 1); };
  const id = (i, j, k) => { const s = map[(i >> 3) + bx * ((j >> 3) + by * (k >> 3))]; return s < 0 ? -1 : 512 * s + (i & 7) + 8 * (j & 7) + 64 * (k & 7); }, tri = (t, x, y, z) => { if (t >= NT) { const m = 3 * (t - NT); Q[0] = mouth[m]; Q[1] = mouth[m + 1]; Q[2] = mouth[m + 2]; return (x - Q[0]) ** 2 + (y - Q[1]) ** 2 + (z - Q[2]) ** 2; } return near2(P, 3 * T[3 * t], 3 * T[3 * t + 1], 3 * T[3 * t + 2], x, y, z); }, V6 = [1, 0, 0, -1, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, 1, 0, 0, -1];
  while (F.length) { const Z = []; let c0 = 0; for (const n of F) { if (!(++c0 & 16383)) yield;
    const k = (n / s2) | 0, j = ((n - k * s2) / nx) | 0, i = n - k * s2 - j * nx, q = id(i, j, k), t = who[q], di = D[q]; if (di > lim) continue;
    for (let e = 0; e < 18; e += 3) { const a = i + V6[e], b = j + V6[e + 1], c = k + V6[e + 2]; if (a < 0 || b < 0 || c < 0 || a >= nx || b >= ny || c >= nz) continue; const m = a + nx * (b + ny * c); if (!bit(m)) continue; const r = 512 * slot((a >> 3) + bx * ((b >> 3) + by * (c >> 3))) + (a & 7) + 8 * (b & 7) + 64 * (c & 7); if (D[r] <= di - 1e-4) continue; const x = o[0] + a * h, y = o[1] + b * h, z = o[2] + c * h; let d = Math.sqrt(tri(t, x, y, z)), w = t; if (d >= D[r] - 1e-3) continue;
      if (t < NT && deepIn(Q[0], Q[1], Q[2])) { tri(t, o[0] + i * h, o[1] + j * h, o[2] + k * h); if (deepIn(Q[0], Q[1], Q[2])) continue; d = Math.sqrt((x - Q[0]) ** 2 + (y - Q[1]) ** 2 + (z - Q[2]) ** 2); if (d >= D[r] - 1e-3) continue; w = NT + mouth.length / 3; mouth.push(Q[0], Q[1], Q[2]); }
      D[r] = d; who[r] = w; Z.push(m); }
  } F = Z; }
  for (let s = 0; s < ns; s++) { const b = sb[s], n0 = 8 * (b % bx) + nx * (8 * (((b / bx) | 0) % by) + ny * 8 * ((b / bx / by) | 0)); let q = 512 * s; for (let k = 0; k < 8; k++) for (let j = 0; j < 8; j++) { const w = bits[(n0 + nx * (j + ny * k)) >> 3]; for (let i = 0; i < 8; i++, q++) D[q] = (w >> i) & 1 ? -Math.min(D[q], lim) : Math.min(D[q], 2 * h); } }
  // f) bordes finos: grosor de verdad entre las dos caras; donde no llega a 2·edge, la piel sale lo justo
  if (edge > 0) {
    const u = [0, 0, 0], v = [0, 0, 0], U = (q, i, j, k, w) => { const x = o[0] + i * h, y = o[1] + j * h, z = o[2] + k * h, d = Math.sqrt(tri(who[q], x, y, z)) || 1e-9, s = D[q] < 0 ? -1 : 1; w[0] = s * (x - Q[0]) / d; w[1] = s * (y - Q[1]) / d; w[2] = s * (z - Q[2]) / d; }, lip = edge + h, sw = new Map(), o3 = [0, 0, 0], e3 = [0, 1, 2].map(() => new Float64Array(5));
    for (let s = 0; s < ns; s++) { if (!(s & 63)) yield; cell(s, (q, i, j, k) => {
      if (Math.abs(D[q]) >= lip + h || i < 2 || j < 2 || k < 2 || i > nx - 4 || j > ny - 4 || k > nz - 4) return;
      for (let a = 0; a < 3; a++) { const i2 = i + (a === 0), j2 = j + (a === 1), k2 = k + (a === 2), r = id(i2, j2, k2); if (r < 0 || who[r] < 0 || Math.abs(D[r]) > lip + h || (who[r] === who[q] && (D[q] < 0 || D[r] < 0)) || (-D[q] - D[r] + h) / 2 < -0.05) continue;
        U(q, i, j, k, u); U(r, i2, j2, k2, v); if (u[0] * v[0] + u[1] * v[1] + u[2] * v[2] > -0.3) continue; const c = (Math.abs(u[a]) + Math.abs(v[a])) / 2; if (c < 0.3) continue;
        const p = Math.max(0, (-D[q] - D[r] + h * c) / 2); o3[0] = o3[1] = o3[2] = 0; o3[a] = Math.min(1, Math.max(0, 0.5 + (D[q] - D[r]) / (2 * h * c)));                    // el medio de las dos caras cae entre los dos nudos: ahí, media pared = p
        for (let e = 0; e < 3; e++) for (let x = 0; x < 5; x++) e3[e][x] = Math.exp(-1.6 * (x - 2 - o3[e]) ** 2);
        for (let z = -2; z < 3; z++) for (let y = -2; y < 3; y++) for (let x = -2; x < 3; x++) { if (x * x + y * y + z * z > 6) continue; const g = id(i + x, j + y, k + z); if (g < 0) continue; let W = sw.get(g >> 9); if (!W) sw.set(g >> 9, W = new Float32Array(1024)); const e = e3[0][x + 2] * e3[1][y + 2] * e3[2][z + 2]; W[2 * (g & 511)] += e; W[2 * (g & 511) + 1] += e * p; } } }); }
    for (const [s, W] of sw) for (let i = 0; i < 512; i++) if (W[2 * i]) { const q = 512 * s + i; if (who[q] < 0 || Math.abs(D[q]) >= edge + h) continue; const g = edge - W[2 * i + 1] / W[2 * i]; if (g > 0.01) { D[q] -= g; G.thin++; } }
  }
  G.D = D.slice(0, ns * 512); G.ns = ns; return G;
}

/* ------------------------------------------------------------------ 3. operaciones y malla
   ops: { t, cut:[p], shell:[p], add:[p], hole:[p] }     p = { f(x, y, z, d) → distancia (− dentro), lo, hi }    d = distancia a la piel en ese punto
   pieza = piel ∩ cut… ∩ (pared ∪ add…) − hole…          shell: planos que también llevan pared (junto a una bisagra o a la tapa) */
export const carve = (...a) => run(carveG(...a));
export function* carveG(G, ops, { simplifyTo = 0.03 } = {}) {
  const { o, h, nx, ny, nz, bx, by, bz, D, map, bits, lim } = G, t = ops.t, cut = ops.cut || [], shell = ops.shell || [], add = t ? ops.add || [] : [], hole = ops.hole || [], BL = new Array(bx * by * bz), S8 = 8 * h, rb = S8 * 0.87 * 1.12;
  // por bloques: sólo las operaciones que pueden cambiar algo ahí (todas cambian ~1 mm por mm, así que basta mirar el centro)
  const fs = (P) => P.map((p) => p.f), block = (i, j, k) => { const q = i + bx * (j + by * k); let L = BL[q]; if (L) return L; const x = o[0] + (i + 0.5) * S8, y = o[1] + (j + 0.5) * S8, z = o[2] + (k + 0.5) * S8, r = S8 / 2, near = (p) => x + r >= p.lo[0] && x - r <= p.hi[0] && y + r >= p.lo[1] && y - r <= p.hi[1] && z + r >= p.lo[2] && z - r <= p.hi[2];
    let out = false; const C = [], W = []; for (const p of cut) { const v = p.f(x, y, z, 0); if (v > rb + 2 * h) { out = true; break; } if (v > -rb - 0.5) C.push(p); } if (!out) for (const p of shell) { const v = p.f(x, y, z, 0); if (v > rb + 2 * h) { out = true; break; } if (v > -rb - t - 1) W.push(p); }
    L = BL[q] = out ? { out } : { out, C: fs(C), W: fs(W), A: fs(add.filter((p) => near(p) && p.f(x, y, z, 1e3) < rb + 3)), H: fs(hole.filter((p) => near(p) && Math.min(p.f(x, y, z, 1e3), p.f(x, y, z, -1e3)) < rb + 3)) }; return L; };
  const ev = (L, x, y, z, d) => { if (L.out) return 1; let a = d, w = d; const { C, W, A, H } = L; for (let e = 0; e < C.length; e++) { const v = C[e](x, y, z, d); if (v > a) a = v; } for (let e = 0; e < W.length; e++) { const v = W[e](x, y, z, d); if (v > a) a = v; if (v > w) w = v; }
    if (t) { let b = -(w + t); for (let e = 0; e < A.length; e++) { const v = A[e](x, y, z, d); if (v < b) b = v; } if (b > a) a = b; } for (let e = 0; e < H.length; e++) { const v = -H[e](x, y, z, d); if (v > a) a = v; } return a; };
  const s2 = nx * ny, Dn = (i, j, k) => { const s = map[(i >> 3) + bx * ((j >> 3) + by * (k >> 3))]; if (s >= 0) return D[512 * s + (i & 7) + 8 * (j & 7) + 64 * (k & 7)]; const n = i + nx * (j + ny * k); return (bits[n >> 3] >> (n & 7)) & 1 ? -lim : 2 * h; };
  const at = (x, y, z) => { let u = (x - o[0]) / h, v = (y - o[1]) / h, w = (z - o[2]) / h; const i = Math.max(0, Math.min(nx - 2, Math.floor(u))), j = Math.max(0, Math.min(ny - 2, Math.floor(v))), k = Math.max(0, Math.min(nz - 2, Math.floor(w))), I = i & 7, J = j & 7, K = k & 7; u -= i; v -= j; w -= k; let a, b, c, d, e, f, g, m; const s = map[(i >> 3) + bx * ((j >> 3) + by * (k >> 3))];
    if (s >= 0 && I < 7 && J < 7 && K < 7) { const q = 512 * s + I + 8 * J + 64 * K; a = D[q]; b = D[q + 1]; c = D[q + 8]; d = D[q + 9]; e = D[q + 64]; f = D[q + 65]; g = D[q + 72]; m = D[q + 73]; } else { a = Dn(i, j, k); b = Dn(i + 1, j, k); c = Dn(i, j + 1, k); d = Dn(i + 1, j + 1, k); e = Dn(i, j, k + 1); f = Dn(i + 1, j, k + 1); g = Dn(i, j + 1, k + 1); m = Dn(i + 1, j + 1, k + 1); }
    return ev(block(i >> 3, j >> 3, k >> 3), x, y, z, (1 - w) * ((1 - v) * ((1 - u) * a + u * b) + v * ((1 - u) * c + u * d)) + w * ((1 - v) * ((1 - u) * e + u * f) + v * ((1 - u) * g + u * m))); };
  const border = (i, j, k) => i < 1 || j < 1 || k < 1 || i > nx - 2 || j > ny - 2 || k > nz - 2;
  const val = (i, j, k) => { if (border(i, j, k)) return 1; const d = Dn(i, j, k); if (d > 1.9 * h) return 1; const v = ev(block(i >> 3, j >> 3, k >> 3), o[0] + i * h, o[1] + j * h, o[2] + k * h, d); return Math.abs(v) < 1e-5 ? 1e-5 : v; };
  // el signo de cada nudo: −1 bloque todo fuera · −2 todo dentro · si no, sus 512 signos
  const sg = new Int32Array(bx * by * bz).fill(-1); let gn = 0, gs = new Uint8Array(512 * 1024);
  for (let c = 0, q = 0; c < bz; c++) for (let b = 0; b < by; b++) { yield; for (let a = 0; a < bx; a++, q++) {
    const n0 = 8 * a + nx * (8 * b + ny * 8 * c), s = map[q]; let some = s >= 0; if (!some) for (let k = 0; k < 8 && !some; k++) for (let j = 0; j < 8; j++) if (bits[(n0 + nx * (j + ny * k)) >> 3]) { some = true; break; } if (!some) continue;
    const L = block(a, b, c); if (L.out) continue; const edge = !a || !b || !c || a === bx - 1 || b === by - 1 || c === bz - 1;
    if (s < 0 && !edge && !L.C.length && !L.W.length && !L.A.length && !L.H.length) { let all = true; for (let k = 0; k < 8 && all; k++) for (let j = 0; j < 8; j++) if (bits[(n0 + nx * (j + ny * k)) >> 3] !== 255) { all = false; break; } if (all) { if (!t) sg[q] = -2; continue; } }
    if (512 * (gn + 1) > gs.length) gs = more(gs, 0); let any = 0, r = 512 * gn; for (let k = 8 * c; k < 8 * c + 8; k++) for (let j = 8 * b; j < 8 * b + 8; j++) for (let i = 8 * a; i < 8 * a + 8; i++, r++) { let d; if (s >= 0) d = D[512 * s + (r & 511)]; else { const n = i + nx * (j + ny * k); d = (bits[n >> 3] >> (n & 7)) & 1 ? -lim : 2 * h; } let v = 0; if (d <= 1.9 * h && !(edge && border(i, j, k))) v = ev(L, o[0] + i * h, o[1] + j * h, o[2] + k * h, d) <= -1e-5 ? 1 : 0; gs[r] = v; any += v; }
    if (any === 512) sg[q] = -2; else if (any) sg[q] = gn++;
  } }
  const mesh = yield* dual({ sg, gs, val }, at, G); return simplifyTo ? yield* simplifyG(mesh, simplifyTo) : mesh;
}

/* tabla del contorneado dual: para cada una de las 256 esquinas, qué grupo (hoja) lleva cada arista de la celda */
const CE = []; for (let a = 0; a < 3; a++) for (let v = 0; v < 2; v++) for (let u = 0; u < 2; u++) { const c = [0, 0, 0]; c[(a + 1) % 3] = u; c[(a + 2) % 3] = v; const p = c[0] + 2 * c[1] + 4 * c[2]; CE.push([p, p + (1 << a), a]); }   // arista a·4 + u + 2v
const GRP = (() => {
  const E = (p, q) => CE.findIndex(([a, b]) => (a === p && b === q) || (a === q && b === p)), FACES = []; for (let a = 0; a < 3; a++) for (let s = 0; s < 2; s++) { const u = 1 << ((a + 1) % 3), v = 1 << ((a + 2) % 3), b = s << a; FACES.push([b, b + u, b + u + v, b + v]); }
  return Array.from({ length: 256 }, (_, m) => { let amb = false; const up = CE.map((_, i) => i), f = (i) => { while (up[i] !== i) i = up[i]; return i; }, on = (c) => (m >> c) & 1;
    for (const Fc of FACES) { const X = []; for (let i = 0; i < 4; i++) if (on(Fc[i]) !== on(Fc[(i + 1) % 4])) X.push(i); if (X.length === 2) up[f(E(Fc[X[0]], Fc[(X[0] + 1) % 4]))] = f(E(Fc[X[1]], Fc[(X[1] + 1) % 4])); else if (X.length === 4 && (amb = true)) for (let i = 0; i < 4; i++) if (!on(Fc[i])) up[f(E(Fc[i], Fc[(i + 1) % 4]))] = f(E(Fc[(i + 3) % 4], Fc[i])); }
    const g = new Int8Array(12).fill(-1), seen = []; CE.forEach(([p, q], i) => { if (on(p) !== on(q)) { const r = f(i); let k = seen.indexOf(r); if (k < 0) k = seen.push(r) - 1; g[i] = k; } }); return { g, n: seen.length, amb }; });
})();
class Grow { constructor(T, n) { this.a = new T(n); this.n = 0; } push3(x, y, z) { if (this.n + 3 > this.a.length) { const b = new this.a.constructor(this.a.length * 2); b.set(this.a); this.a = b; } this.a[this.n++] = x; this.a[this.n++] = y; this.a[this.n++] = z; } get done() { return this.a.subarray(0, this.n); } }
function* dual({ sg, gs, val }, at, { o, h, nx, ny, nz, bx, by, bz }) {
  const P = new Grow(Float32Array, 3 << 16), T = new Grow(Uint32Array, 3 << 17), odd = new Set(), X = new Grow(Float32Array, 3 << 17), Nn = new Grow(Float32Array, 3 << 17), dl = 0.12 * h, nb = bx * by * bz;
  // celdas y cruces, también por bloques: celda → primer vértice y dibujo de esquinas; arista de la rejilla → su cruce (punto y normal, una sola vez)
  const cm = new Int32Array(nb).fill(-1), em = new Int32Array(nb).fill(-1); let cn = 0, en = 0, ci = new Int32Array(512 * 512), cg = new Uint8Array(512 * 512), ei = new Int32Array(1536 * 512); const eb = [];
  const cross = (i, j, k, a) => { const b = (i >> 3) + bx * ((j >> 3) + by * (k >> 3)); let s = em[b]; if (s < 0) { s = em[b] = en++; eb.push(b); if (1536 * en > ei.length) ei = more(ei, 0); } const w = 1536 * s + 3 * ((i & 7) + 8 * (j & 7) + 64 * (k & 7)) + a; if (ei[w]) return ei[w] - 1;
    const p = [o[0] + i * h, o[1] + j * h, o[2] + k * h]; let s0 = 0, s1 = 1, f0 = val(i, j, k), f1 = val(i + (a === 0), j + (a === 1), k + (a === 2)); const p0 = p[a]; let u = f0 / (f0 - f1);
    for (let it = 0; it < 7; it++) { p[a] = p0 + u * h; const v = at(p[0], p[1], p[2]); if (Math.abs(v) < 2e-3) break; if (v < 0 === f0 < 0) { s0 = u; f0 = v; } else { s1 = u; f1 = v; } u = it % 2 ? (s0 + s1) / 2 : s0 + (s1 - s0) * Math.min(0.95, Math.max(0.05, f0 / (f0 - f1))); } p[a] = p0 + u * h;
    const gx = at(p[0] + dl, p[1], p[2]) - at(p[0] - dl, p[1], p[2]), gy = at(p[0], p[1] + dl, p[2]) - at(p[0], p[1] - dl, p[2]), gz = at(p[0], p[1], p[2] + dl) - at(p[0], p[1], p[2] - dl), l = Math.hypot(gx, gy, gz) || 1, e = X.n / 3; X.push3(p[0], p[1], p[2]); Nn.push3(gx / l, gy / l, gz / l); ei[w] = e + 1; return e; };
  const B9 = new Uint8Array(729), CO = [0, 1, 9, 10, 81, 82, 90, 91], sign = (b, r) => { const s = sg[b]; return s >= 0 ? gs[512 * s + r] : s === -2 ? 1 : 0; }, L = new Int32Array(12);
  for (let c = 0; c < bz; c++) for (let b = 0; b < by; b++) { yield; for (let a = 0; a < bx; a++) {
    const q0 = a + bx * (b + by * c), da = a < bx - 1 ? 1 : 0, db = b < by - 1 ? bx : 0, dc = c < bz - 1 ? bx * by : 0, v0 = sg[q0]; if (v0 < 0 && sg[q0 + da] === v0 && sg[q0 + db] === v0 && sg[q0 + dc] === v0 && sg[q0 + da + db] === v0 && sg[q0 + da + dc] === v0 && sg[q0 + db + dc] === v0 && sg[q0 + da + db + dc] === v0) continue;
    for (let k = 0, w = 0; k < 9; k++) for (let j = 0; j < 9; j++) for (let i = 0; i < 9; i++, w++) B9[w] = (i > 7 && !da) || (j > 7 && !db) || (k > 7 && !dc) ? 0 : sign(q0 + (i > 7 ? da : 0) + (j > 7 ? db : 0) + (k > 7 ? dc : 0), (i & 7) + 8 * (j & 7) + 64 * (k & 7));
    for (let k = 0; k < 8; k++) for (let j = 0; j < 8; j++) for (let i = 0; i < 8; i++) { const w = i + 9 * j + 81 * k; let m = 0; for (let e = 0; e < 8; e++) if (B9[w + CO[e]]) m |= 1 << e; if (m === 0 || m === 255) continue;
      const I = 8 * a + i, J = 8 * b + j, K = 8 * c + k, { g, n, amb } = GRP[m]; if (I > nx - 2 || J > ny - 2 || K > nz - 2) continue; if (cm[q0] < 0) { cm[q0] = cn++; if (512 * cn > ci.length) { ci = more(ci, 0); cg = more(cg, 0); } } const r0 = P.n / 3, z = 512 * cm[q0] + i + 8 * j + 64 * k; ci[z] = r0; cg[z] = m; if (amb) for (let r = 0; r < n; r++) odd.add(r0 + r);
      for (let r = 0; r < n; r++) {
        let cx = 0, cy = 0, cz = 0, c2 = 0; for (let e = 0; e < 12; e++) if (g[e] === r) { const f = CE[e][0], y = 3 * cross(I + (f & 1), J + ((f >> 1) & 1), K + (f >> 2), CE[e][2]); L[c2++] = y; cx += X.a[y]; cy += X.a[y + 1]; cz += X.a[y + 2]; } cx /= c2; cy /= c2; cz /= c2;
        let A0 = 0.03, B0 = 0, D0 = 0, e2 = 0.03, f = 0, i2 = 0.03, t0 = 0, t1 = 0, t2 = 0; for (let e = 0; e < c2; e++) { const y = L[e], u = Nn.a[y], v = Nn.a[y + 1], w2 = Nn.a[y + 2], s = u * (X.a[y] - cx) + v * (X.a[y + 1] - cy) + w2 * (X.a[y + 2] - cz); A0 += u * u; B0 += u * v; D0 += u * w2; e2 += v * v; f += v * w2; i2 += w2 * w2; t0 += u * s; t1 += v * s; t2 += w2 * s; }
        const A = e2 * i2 - f * f, B = D0 * f - B0 * i2, C = B0 * f - D0 * e2, det = A0 * A + B0 * B + D0 * C, x = (A * t0 + B * t1 + C * t2) / det, y = (B * t0 + (A0 * i2 - D0 * D0) * t1 + (B0 * D0 - A0 * f) * t2) / det, zz = (C * t0 + (B0 * D0 - A0 * f) * t1 + (A0 * e2 - B0 * B0) * t2) / det;
        const x0 = o[0] + I * h, y0 = o[1] + J * h, z0 = o[2] + K * h, m0 = 0.02 * h, cl = (v, l) => Math.min(l + h - m0, Math.max(l + m0, v)); P.push3(cl(cx + x, x0), cl(cy + y, y0), cl(cz + zz, z0));
      } }
  } }
  const vert = (i, j, k, e) => { const z = 512 * cm[(i >> 3) + bx * ((j >> 3) + by * (k >> 3))] + (i & 7) + 8 * (j & 7) + 64 * (k & 7); return ci[z] + GRP[cg[z]].g[e]; }, p = P.a, U = [[0, 1, 0], [0, 0, 1], [1, 0, 0]], W3 = [[0, 0, 1], [1, 0, 0], [0, 1, 0]];
  for (let s = 0; s < en; s++) { if (!(s & 255)) yield; const b = eb[s], i0 = 8 * (b % bx), j0 = 8 * (((b / bx) | 0) % by), k0 = 8 * ((b / bx / by) | 0); for (let r = 0; r < 512; r++) for (let a = 0; a < 3; a++) { if (!ei[1536 * s + 3 * r + a]) continue;
    const i = i0 + (r & 7), j = j0 + ((r >> 3) & 7), k = k0 + (r >> 6), [ux, uy, uz] = U[a], [vx, vy, vz] = W3[a], A = vert(i, j, k, 4 * a), B = vert(i - ux, j - uy, k - uz, 4 * a + 1), C = vert(i - ux - vx, j - uy - vy, k - uz - vz, 4 * a + 3), E = vert(i - vx, j - vy, k - vz, 4 * a + 2);
    const d1 = Math.hypot(p[3 * A] - p[3 * C], p[3 * A + 1] - p[3 * C + 1], p[3 * A + 2] - p[3 * C + 2]), d2 = Math.hypot(p[3 * B] - p[3 * E], p[3 * B + 1] - p[3 * E + 1], p[3 * B + 2] - p[3 * E + 2]);
    if (sign(b, r)) { if (d1 < d2) { T.push3(A, B, C); T.push3(A, C, E); } else { T.push3(A, B, E); T.push3(B, C, E); } } else if (d1 < d2) { T.push3(A, C, B); T.push3(A, E, C); } else { T.push3(A, E, B); T.push3(B, E, C); } } }
  yield; return part2(P.done.slice(), T.done.slice(), odd);
}
/* donde dos esquinas macizas se tocan por una arista (4 triángulos en ella), se separan un pelo: queda cerrado para cualquier laminador */
function part2(V, T, odd) {
  const nv = V.length / 3, cnt = new Map(), key = (a, b) => (a < b ? a * nv + b : b * nv + a); for (let t = 0; t < T.length; t += 3) for (let j = 0; j < 3; j++) { if (!odd.has(T[t + j]) || !odd.has(T[t + (j + 1) % 3])) continue; const k = key(T[t + j], T[t + (j + 1) % 3]); cnt.set(k, (cnt.get(k) || 0) + 1); }
  const bad = new Set(), at = new Map(); for (const [k, n] of cnt) if (n > 2) { bad.add(k); const a = Math.floor(k / nv); at.set(a, []); at.set(k - a * nv, []); } if (!bad.size) return { V, T };
  for (let t = 0; t < T.length; t += 3) for (let j = 0; j < 3; j++) { const L = at.get(T[t + j]); if (L) L.push(t); }
  const W = Array.from(V), O = T.slice(), p = (v) => [V[3 * v], V[3 * v + 1], V[3 * v + 2]], sub = (a, b) => a.map((x, i) => x - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], X = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const mate = new Map(); for (const k of bad) { const a = Math.floor(k / nv), b = k - a * nv, L = at.get(a).filter((t) => T[t] === b || T[t + 1] === b || T[t + 2] === b), e = sub(p(b), p(a)), l = Math.hypot(...e) || 1, z = e.map((v) => v / l), h = Math.abs(z[0]) < 0.8 ? [1, 0, 0] : [0, 1, 0], x = X(h, z), y = X(z, x);
    const F = L.map((t) => { const i = [0, 1, 2].find((j) => T[t + j] === a), fwd = T[t + (i + 1) % 3] === b, c = fwd ? T[t + (i + 2) % 3] : T[t + (i + 1) % 3], d = sub(p(c), p(a)); return { t, fwd, w: Math.atan2(dot(d, y), dot(d, x)) }; }).sort((u, v) => u.w - v.w); F.forEach((f, i) => { if (!f.fwd) { for (let s = 1; s < F.length; s++) { const g = F[(i + s) % F.length]; if (g.fwd && !g.used) { g.used = true; mate.set(k + ':' + f.t, g.t); break; } } } }); }
  for (const [v, L] of at) { const up = new Map(L.map((t) => [t, t])), f = (t) => { while (up.get(t) !== t) t = up.get(t); return t; }, E = new Map(); for (const t of L) for (let j = 0; j < 3; j++) { const a = T[t + j], b = T[t + (j + 1) % 3]; if (a !== v && b !== v) continue; const k = key(a, b); if (bad.has(k)) { const m = mate.get(k + ':' + t); if (m !== undefined) up.set(f(t), f(m)); } else if (E.has(k)) up.set(f(t), f(E.get(k))); else E.set(k, t); }
    const G = new Map(); for (const t of L) { const r = f(t); (G.get(r) || G.set(r, []).get(r)).push(t); } if (G.size < 2) continue; let first = true; for (const Q2 of G.values()) { const c = [0, 0, 0]; for (const t of Q2) for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) c[i] += V[3 * T[t + j] + i] / Q2.length / 3; const d = sub(c, p(v)), l = Math.hypot(...d) || 1, q = p(v).map((x, i) => x + d[i] / l * 0.03); let id = v; if (first) { first = false; W[3 * v] = q[0]; W[3 * v + 1] = q[1]; W[3 * v + 2] = q[2]; } else { id = W.length / 3; W.push(...q); } for (const t of Q2) for (let j = 0; j < 3; j++) if (T[t + j] === v) O[t + j] = id; } }
  // si las dos hojas también se juntan más allá, separar las puntas no basta: cada pareja de triángulos se queda con su propio punto a mitad de la arista
  const O_ = O.slice(), extra = [], kids = new Map(), has = (t, v) => (t < O.length ? [O[t], O[t + 1], O[t + 2]] : [extra[t - O.length], extra[t - O.length + 1], extra[t - O.length + 2]]).includes(v), set = (t, i, v) => { if (t < O.length) O[t + i] = v; else extra[t - O.length + i] = v; }, get = (t, i) => (t < O.length ? O[t + i] : extra[t - O.length + i]);
  for (const k of bad) { const a = Math.floor(k / nv), b = k - a * nv, L = at.get(a).filter((t) => T[t] === b || T[t + 1] === b || T[t + 2] === b), end = (t, v) => O_[t + [0, 1, 2].find((j) => T[t + j] === v)], cnt2 = new Map(); for (const t of L) { const q = end(t, a) + ',' + end(t, b); cnt2.set(q, (cnt2.get(q) || 0) + 1); } if ([...cnt2.values()].every((n) => n < 3)) continue;
    for (const t0 of L) { const t1 = mate.get(k + ':' + t0); if (t1 === undefined) continue; const A = end(t0, a), B = end(t0, b), mid = [0, 1, 2].map((i) => (W[3 * A + i] + W[3 * B + i]) / 2), d = [0, 0, 0], id = W.length / 3; for (const t of [t0, t1]) for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) d[i] += (V[3 * T[t + j] + i] - mid[i]) / 6; const l = Math.hypot(...d) || 1; W.push(...mid.map((v, i) => v + d[i] / l * 0.02));
      for (const t of [t0, t1]) { const x = end(t, a), y = end(t, b), q = [t, ...(kids.get(t) || [])].find((e) => has(e, x) && has(e, y)); if (q === undefined) continue; const c = [0, 1, 2].map((i) => get(q, i)); extra.push(...c.map((v) => (v === x ? id : v))); (kids.get(t) || kids.set(t, []).get(t)).push(O.length + extra.length - 3); set(q, c.indexOf(y), id); } } }
  if (extra.length) { const Z = new Uint32Array(O.length + extra.length); Z.set(O); Z.set(extra, O.length); return { V: Float32Array.from(W), T: Z }; }
  return { V: Float32Array.from(W), T: O };
}

/* ------------------------------------------------------------------ 4. menos triángulos (cuádricas, sin romper lo cerrado) */
export const simplify = (...a) => run(simplifyG(...a));
export function* simplifyG(M, tol = 0.03, rounds = 14) {
  const nv = M.V.length / 3, V = Float64Array.from(M.V), K = new Float64Array(10 * nv), T = Uint32Array.from(M.T), mark = new Int32Array(nv).fill(-1), used = new Uint8Array(nv), R0 = new Uint32Array(nv + 1), R = new Uint32Array(T.length), p = new Uint32Array(nv + 1), lim = tol * tol; let nt = T.length / 3, dead = new Uint8Array(nt), dirty = new Uint8Array(nt), live = nt, stamp = 0;
  for (let t = 0; t < nt; t++) { if (!(t & 65535)) yield; const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], ux = V[b] - V[a], uy = V[b + 1] - V[a + 1], uz = V[b + 2] - V[a + 2], vx = V[c] - V[a], vy = V[c + 1] - V[a + 1], vz = V[c + 2] - V[a + 2]; let x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx; const l = Math.sqrt(x * x + y * y + z * z); if (l < 1e-9) continue; x /= l; y /= l; z /= l; const d = -(x * V[a] + y * V[a + 1] + z * V[a + 2]);
    for (let j = 0; j < 3; j++) { const k = 10 * T[3 * t + j]; K[k] += x * x; K[k + 1] += x * y; K[k + 2] += x * z; K[k + 3] += x * d; K[k + 4] += y * y; K[k + 5] += y * z; K[k + 6] += y * d; K[k + 7] += z * z; K[k + 8] += z * d; K[k + 9] += d * d; } }
  for (let r = 0; r < rounds; r++) { yield;
    if (live < 0.8 * nt) { let k = 0; for (let t = 0; t < nt; t++) if (!dead[t]) { T[3 * k] = T[3 * t]; T[3 * k + 1] = T[3 * t + 1]; T[3 * k + 2] = T[3 * t + 2]; k++; } nt = k; dead.fill(0); }
    R0.fill(0); for (let t = 0; t < nt; t++) if (!dead[t]) for (let j = 0; j < 3; j++) R0[T[3 * t + j] + 1]++; for (let i = 0; i < nv; i++) R0[i + 1] += R0[i]; yield; p.set(R0); for (let t = 0; t < nt; t++) if (!dead[t]) for (let j = 0; j < 3; j++) R[p[T[3 * t + j]]++] = t;
    yield; dirty.fill(0); used.fill(0); const th = lim * Math.min(1, Math.pow((r + 1) / Math.min(8, rounds), 2)), was = live;
    for (let t = 0; t < nt; t++) {
      if (!(t & 32767)) yield; if (dead[t] || dirty[t]) continue;
      for (let j = 0; j < 3; j++) {
        const a = T[3 * t + j], b = T[3 * t + (j + 1) % 3]; if (used[a] || used[b]) continue;
        // dónde: el punto óptimo si se puede; si no, un extremo o el medio
        const A0 = 10 * a, B0 = 10 * b, m0 = K[A0] + K[B0], m1 = K[A0 + 1] + K[B0 + 1], m2 = K[A0 + 2] + K[B0 + 2], m3 = K[A0 + 3] + K[B0 + 3], m4 = K[A0 + 4] + K[B0 + 4], m5 = K[A0 + 5] + K[B0 + 5], m6 = K[A0 + 6] + K[B0 + 6], m7 = K[A0 + 7] + K[B0 + 7], m8 = K[A0 + 8] + K[B0 + 8], m9 = K[A0 + 9] + K[B0 + 9];
        const ax = V[3 * a], ay = V[3 * a + 1], az = V[3 * a + 2], bx = V[3 * b], by = V[3 * b + 1], bz = V[3 * b + 2], mx = (ax + bx) / 2, my = (ay + by) / 2, mz = (az + bz) / 2, A = m4 * m7 - m5 * m5, B = m2 * m5 - m1 * m7, C = m1 * m5 - m2 * m4, det = m0 * A + m1 * B + m2 * C; let e = 1e18, X = 0, Y = 0, Z = 0;
        if (det > 1e-3 || det < -1e-3) { const x = -(A * m3 + B * m6 + C * m8) / det, y = -(B * m3 + (m0 * m7 - m2 * m2) * m6 + (m1 * m2 - m0 * m5) * m8) / det, z = -(C * m3 + (m1 * m2 - m0 * m5) * m6 + (m0 * m4 - m1 * m1) * m8) / det; if ((x - mx) ** 2 + (y - my) ** 2 + (z - mz) ** 2 < (ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2) { X = x; Y = y; Z = z; e = m0 * x * x + 2 * m1 * x * y + 2 * m2 * x * z + 2 * m3 * x + m4 * y * y + 2 * m5 * y * z + 2 * m6 * y + m7 * z * z + 2 * m8 * z + m9; } }
        if (e === 1e18) for (let w = 0; w < 3; w++) { const x = w === 0 ? mx : w === 1 ? ax : bx, y = w === 0 ? my : w === 1 ? ay : by, z = w === 0 ? mz : w === 1 ? az : bz, q = m0 * x * x + 2 * m1 * x * y + 2 * m2 * x * z + 2 * m3 * x + m4 * y * y + 2 * m5 * y * z + 2 * m6 * y + m7 * z * z + 2 * m8 * z + m9; if (q < e - 1e-12) { e = q; X = x; Y = y; Z = z; } }
        if (e > th) continue;
        // se puede: vecinos comunes = 2 (sigue siendo una superficie) y ningún triángulo se da la vuelta
        stamp++; let common = 0, bad = false, deg = 0; const a0 = R0[a], a1 = R0[a + 1], b0 = R0[b], b1 = R0[b + 1];
        for (let i = a0; i < a1; i++) { const q = R[i]; if (dead[q]) continue; deg++; mark[T[3 * q]] = stamp; mark[T[3 * q + 1]] = stamp; mark[T[3 * q + 2]] = stamp; } mark[a] = mark[b] = -1;
        for (let i = b0; i < b1; i++) { const q = R[i]; if (dead[q]) continue; deg++; for (let k = 0; k < 3; k++) { const v = T[3 * q + k]; if (mark[v] === stamp) { common++; mark[v] = -1; } } } if (common !== 2 || deg > 40) continue;
        for (let s = 0; s < 2 && !bad; s++) { const v = s ? b : a, w = s ? a : b, i1 = s ? b1 : a1; for (let i = s ? b0 : a0; i < i1; i++) { const q = R[i]; if (dead[q]) continue; const k = T[3 * q] === v ? 0 : T[3 * q + 1] === v ? 1 : 2, g = T[3 * q + (k + 1) % 3], h = T[3 * q + (k + 2) % 3]; if (g === w || h === w) continue;
          const gx = V[3 * g], gy = V[3 * g + 1], gz = V[3 * g + 2], hx = V[3 * h], hy = V[3 * h + 1], hz = V[3 * h + 2], ox = V[3 * v], oy = V[3 * v + 1], oz = V[3 * v + 2]; let x1 = gx - ox, y1 = gy - oy, z1 = gz - oz, x2 = hx - ox, y2 = hy - oy, z2 = hz - oz, n0 = y1 * z2 - z1 * y2, n1 = z1 * x2 - x1 * z2, n2 = x1 * y2 - y1 * x2; const nl = Math.sqrt(n0 * n0 + n1 * n1 + n2 * n2); if (nl > 1e-12) { n0 /= nl; n1 /= nl; n2 /= nl; }
          x1 = gx - X; y1 = gy - Y; z1 = gz - Z; x2 = hx - X; y2 = hy - Y; z2 = hz - Z; const lu = Math.sqrt(x1 * x1 + y1 * y1 + z1 * z1), lv = Math.sqrt(x2 * x2 + y2 * y2 + z2 * z2); if (lu < 1e-3 || lv < 1e-3) { bad = true; break; } const cx = y1 * z2 - z1 * y2, cy = z1 * x2 - x1 * z2, cz = x1 * y2 - y1 * x2, l = Math.sqrt(cx * cx + cy * cy + cz * cz); if (l < 0.01 * lu * lv || cx * n0 + cy * n1 + cz * n2 < 0.5 * l) { bad = true; break; } } }
        if (bad) continue;
        V[3 * a] = X; V[3 * a + 1] = Y; V[3 * a + 2] = Z; for (let i = 0; i < 10; i++) K[A0 + i] += K[B0 + i]; used[a] = used[b] = 1;
        for (let i = a0; i < a1; i++) { const q = R[i]; if (dead[q]) continue; if (T[3 * q] === b || T[3 * q + 1] === b || T[3 * q + 2] === b) { dead[q] = 1; live--; } else dirty[q] = 1; } for (let i = b0; i < b1; i++) { const q = R[i]; if (dead[q]) continue; for (let k = 0; k < 3; k++) if (T[3 * q + k] === b) T[3 * q + k] = a; dirty[q] = 1; } break;
      }
    }
    if (r > 8 && was - live < 0.01 * was) break;
  }
  yield; const re = new Int32Array(nv).fill(-1), OV = new Float32Array(3 * nv), OT = new Uint32Array(3 * live); let n = 0, k = 0; for (let t = 0; t < nt; t++) if (!dead[t]) for (let j = 0; j < 3; j++) { const v = T[3 * t + j]; if (re[v] < 0) { re[v] = n; OV[3 * n] = V[3 * v]; OV[3 * n + 1] = V[3 * v + 1]; OV[3 * n + 2] = V[3 * v + 2]; n++; } OT[k++] = re[v]; }
  return { V: OV.slice(0, 3 * n), T: OT, full: M.T.length / 3 };
}

/* ------------------------------------------------------------------ 5. comprobar y escribir */
export function check(M) {
  const { V, T } = M, E = new Map(), nv = V.length / 3, up = new Int32Array(nv).map((_, i) => i), f = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }; let open = 0, multi = 0, turned = 0, vol = 0, area = 0; const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9], cg = [0, 0, 0];
  for (let t = 0; t < T.length; t += 3) for (let j = 0; j < 3; j++) { const a = T[t + j], b = T[t + (j + 1) % 3], k = a < b ? a * nv + b : b * nv + a, e = E.get(k); if (e) { e[0]++; e[1] += a < b ? 1 : -1; } else E.set(k, [1, a < b ? 1 : -1]); up[f(a)] = f(b); }
  for (const [n, s] of E.values()) { if (n & 1) open++; else if (n > 2) multi++; if (s) turned++; }
  const C = new Map(); for (let t = 0; t < T.length; t += 3) { const a = 3 * T[t], b = 3 * T[t + 1], c = 3 * T[t + 2], X = (V[b + 1] - V[a + 1]) * (V[c + 2] - V[a + 2]) - (V[b + 2] - V[a + 2]) * (V[c + 1] - V[a + 1]), Y = (V[b + 2] - V[a + 2]) * (V[c] - V[a]) - (V[b] - V[a]) * (V[c + 2] - V[a + 2]), Z = (V[b] - V[a]) * (V[c + 1] - V[a + 1]) - (V[b + 1] - V[a + 1]) * (V[c] - V[a]); area += Math.hypot(X, Y, Z) / 2; const v = (V[a] * X + V[a + 1] * Y + V[a + 2] * Z) / 6; vol += v; for (let i = 0; i < 3; i++) cg[i] += v * (V[a + i] + V[b + i] + V[c + i]) / 4; const r = f(T[t]); C.set(r, (C.get(r) || 0) + v); }
  for (let i = 0; i < V.length; i++) { const j = i % 3; if (V[i] < lo[j]) lo[j] = V[i]; if (V[i] > hi[j]) hi[j] = V[i]; }
  return { tris: T.length / 3, open, multi, turned, vol, area, lo, hi, cg: cg.map((v) => v / vol), bodies: [...C.values()].filter((v) => v > 0).length, voids: [...C.values()].filter((v) => v <= 0).length, vols: [...C.values()].sort((a, b) => b - a) };
}
/* fuera las migas: cuerpos sueltos de menos de min mm³ (y los huecos cerrados que lleven dentro se quedan) */
export function noCrumbs(M, min = 60) {
  const { V, T } = M, nv = V.length / 3, up = new Int32Array(nv).map((_, i) => i), f = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }; for (let t = 0; t < T.length; t += 3) { up[f(T[t])] = f(T[t + 1]); up[f(T[t + 1])] = f(T[t + 2]); }
  let big = 0; const C = new Map(), v6 = (a, b, c) => (V[a] * (V[b + 1] * V[c + 2] - V[b + 2] * V[c + 1]) - V[a + 1] * (V[b] * V[c + 2] - V[b + 2] * V[c]) + V[a + 2] * (V[b] * V[c + 1] - V[b + 1] * V[c])) / 6; for (let t = 0; t < T.length; t += 3) { const r = f(T[t]); C.set(r, (C.get(r) || 0) + v6(3 * T[t], 3 * T[t + 1], 3 * T[t + 2])); }
  for (const v of C.values()) big = Math.max(big, v); min = Math.max(min, 0.004 * big); const out = []; let gone = 0; for (const v of C.values()) if (Math.abs(v) < min) gone++; if (!gone) return M; for (let t = 0; t < T.length; t += 3) if (Math.abs(C.get(f(T[t]))) >= min) out.push(T[t], T[t + 1], T[t + 2]); return { V, T: Uint32Array.from(out), full: M.full, gone };
}
export function stlOf({ V, T }, map = (p) => p, title = 'RC Plane Workshop') {
  const n = T.length / 3, b = new ArrayBuffer(84 + 50 * n), d = new DataView(b); for (let i = 0; i < Math.min(80, title.length); i++) d.setUint8(i, title.charCodeAt(i)); d.setUint32(80, n, true);
  for (let t = 0; t < n; t++) { const p = [0, 1, 2].map((j) => map([V[3 * T[3 * t + j]], V[3 * T[3 * t + j] + 1], V[3 * T[3 * t + j] + 2]])), u = p[1].map((v, i) => v - p[0][i]), w = p[2].map((v, i) => v - p[0][i]), N = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], l = Math.hypot(...N) || 1; let q = 84 + 50 * t; for (const v of [...N.map((v) => v / l), ...p.flat()]) { d.setFloat32(q, v, true); q += 4; } }
  return new Uint8Array(b);
}
/* los cuerpos de una malla, de mayor a menor: cada uno con sus huecos cerrados → [{T, vol}] */
export function bodies({ V, T }) {
  const nv = V.length / 3, up = new Int32Array(nv).map((_, i) => i), f = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }; for (let t = 0; t < T.length; t += 3) { up[f(T[t])] = f(T[t + 1]); up[f(T[t + 1])] = f(T[t + 2]); }
  const B = new Map(); for (let t = 0; t < T.length; t += 3) { const r = f(T[t]); let b = B.get(r); if (!b) B.set(r, b = { T: [], vol: 0, lo: [1e9, 1e9, 1e9], hi: [-1e9, -1e9, -1e9] }); const i = 3 * T[t], j = 3 * T[t + 1], k = 3 * T[t + 2]; b.T.push(T[t], T[t + 1], T[t + 2]); b.vol += (V[i] * (V[j + 1] * V[k + 2] - V[j + 2] * V[k + 1]) - V[i + 1] * (V[j] * V[k + 2] - V[j + 2] * V[k]) + V[i + 2] * (V[j] * V[k + 1] - V[j + 1] * V[k])) / 6; for (const w of [i, j, k]) for (let e = 0; e < 3; e++) { b.lo[e] = Math.min(b.lo[e], V[w + e]); b.hi[e] = Math.max(b.hi[e], V[w + e]); } }
  const all = [...B.values()], out = all.filter((b) => b.vol > 0).sort((a, b) => b.vol - a.vol); for (const v of all) if (v.vol <= 0) { const own = [...out].reverse().find((b) => b.lo.every((x, i) => x <= v.lo[i] + 1e-3) && b.hi.every((x, i) => x >= v.hi[i] - 1e-3)); if (own) { for (const q of v.T) own.T.push(q); own.vol += v.vol; } } return out;
}
/* dos puntos distintos en el mismo sitio (dos hojas que se tocan) serían uno solo en el STL, y su arista quedaría con 4 triángulos: cada uno se aparta 4 µm hacia los suyos. → cuántas parejas siguen juntas */
export function apart({ V, T }) {
  const seen = new Map(), twin = new Set(), k = (i) => `${V[3 * i]},${V[3 * i + 1]},${V[3 * i + 2]}`, used = new Uint8Array(V.length / 3); for (const v of T) used[v] = 1; const scan = () => { seen.clear(); twin.clear(); for (let i = 0; i < used.length; i++) if (used[i]) { const s = k(i), o = seen.get(s); if (o === undefined) seen.set(s, i); else { twin.add(o); twin.add(i); } } };
  for (let r = 0; r < 3; r++) { scan(); if (!twin.size) return 0; const to = new Map([...twin].map((v) => [v, [0, 0, 0]])); for (let t = 0; t < T.length; t += 3) for (let j = 0; j < 3; j++) { const d = to.get(T[t + j]); if (d) for (let e = 0; e < 3; e++) for (let i = 0; i < 3; i++) d[i] += V[3 * T[t + e] + i] - V[3 * T[t + j] + i]; } for (const [v, d] of to) { const l = Math.hypot(...d); if (l > 1e-9) for (let i = 0; i < 3; i++) V[3 * v + i] += d[i] / l * 0.004 * (r + 1); } } scan(); return twin.size;
}
/* los puntos que asoman de un corte (décimas de mm, al redondear una esquina) vuelven al plano: si no, la pieza no apoya en la cama ni cierra contra la siguiente */
export function flush({ V }, ops, tol = 0.004) {
  const F = [...(ops.cut || []), ...(ops.shell || [])].map((p) => p.f), e = 0.01, top = (x, y, z) => { let m = -1e9, k = -1; for (let i = 0; i < F.length; i++) { const v = F[i](x, y, z, 0); if (v > m) { m = v; k = i; } } return [m, k]; }; let n = 0;
  for (let i = 0; i < V.length; i += 3) for (let it = 0; it < 4; it++) { const x = V[i], y = V[i + 1], z = V[i + 2], [m, k] = top(x, y, z); if (m <= tol || m > 1.5) break; const f = F[k], gx = (f(x + e, y, z, 0) - f(x - e, y, z, 0)) / (2 * e), gy = (f(x, y + e, z, 0) - f(x, y - e, z, 0)) / (2 * e), gz = (f(x, y, z + e, 0) - f(x, y, z - e, 0)) / (2 * e), l = gx * gx + gy * gy + gz * gz; if (l < 0.05) break; V[i] -= gx * m / l; V[i + 1] -= gy * m / l; V[i + 2] -= gz * m / l; if (!it) n++; }
  return n;
}
