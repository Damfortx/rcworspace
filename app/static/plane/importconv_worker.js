// «Convertir»: el Worker que hace las piezas del modelo de la persona. Sin red (su CSP está en app/public.py) y sin DOM; lo maneja importconv.js. Para parar, se mata.
//   → {id, op:'load', pos, M, h} · {id, op:'plan', C, eq, show} · {id, op:'part', key}
//   ← {hello:1} · {id, ok:true, …} · {id, ok:false, code, msg}
// Cada Worker planea lo mismo por su cuenta: las operaciones de una pieza son funciones y no se pueden mandar.
import * as K from './importconvskin.js?v=1'; import { norm, pick, planSteps, hash } from './importconvplan.js?v=1';
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), WHO = 4000;                       // puntos sobre la piel con los que se comprueba que las piezas la cubren

/* ------------------------------------------------------------------ el modelo, en ejes del avión (x atrás, y derecha, z arriba) y en mm */
export function toPlane(pos, M, span) {
  const s = span / 1000, k = M.k * s, R = M.R, c = M.c, x0 = M.x0 * s, out = new Float32Array(pos.length);
  for (let i = 0; i < pos.length; i += 3) { const x = pos[i] - c[0], y = pos[i + 1] - c[1], z = pos[i + 2] - c[2]; for (let j = 0; j < 3; j++) out[i + j] = (R[j][0] * x + R[j][1] * y + R[j][2] * z) * k - (j ? 0 : x0); }
  return out;
}
const rnd = (s) => () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
/* puntos sobre una malla, repartidos por área y siempre los mismos → {p: xyz…, n: normales…, t: triángulo} */
export function scatter(V, T, n, seed, use) {
  const nt = T.length / 3, A = new Float64Array(nt + 1), N = new Float32Array(3 * nt); for (let t = 0; t < nt; t++) { let l = 0; if (!use || use(t)) { const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], ux = V[b] - V[a], uy = V[b + 1] - V[a + 1], uz = V[b + 2] - V[a + 2], vx = V[c] - V[a], vy = V[c + 1] - V[a + 1], vz = V[c + 2] - V[a + 2], x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx; l = Math.hypot(x, y, z); if (l > 1e-12) { N[3 * t] = x / l; N[3 * t + 1] = y / l; N[3 * t + 2] = z / l; } } A[t + 1] = A[t] + l; }
  const r = rnd(seed), p = new Float32Array(3 * n), m = new Float32Array(3 * n), w = new Int32Array(n); if (!(A[nt] > 0)) return { p: p.subarray(0, 0), n: m.subarray(0, 0), t: w.subarray(0, 0) };
  for (let i = 0, t = 0; i < n; i++) { const s = A[nt] * (i + r()) / n; while (t < nt - 1 && A[t + 1] < s) t++; let u = r(), v = r(); if (u + v > 1) { u = 1 - u; v = 1 - v; } const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2]; for (let j = 0; j < 3; j++) { p[3 * i + j] = V[a + j] + u * (V[b + j] - V[a + j]) + v * (V[c + j] - V[a + j]); m[3 * i + j] = N[3 * t + j]; } w[i] = t; }
  return { p, n: m, t: w };
}

/* ------------------------------------------------------------------ de quién es cada trozo de piel, y por dónde pasan los cortes */
const far = (p) => p.inside || p.free || /_cradle/.test(p.id);
const claim = (p) => { const O = p.ops, side = p.side, F = [...(O.cut || []), ...(O.shell || [])].map((q) => q.f), H = (O.hole || []).map((q) => [q.f, q.lo, q.hi]); return (x, y, z) => { if (side && y < 0) y = -y; let m = Math.max(p.lo[0] - 1 - x, x - p.hi[0] - 1, p.lo[1] - 1 - y, y - p.hi[1] - 1, p.lo[2] - 1 - z, z - p.hi[2] - 1); for (let i = 0; i < F.length; i++) { const v = F[i](x, y, z, 0); if (v > m) m = v; } for (let i = 0; i < H.length; i++) { const [f, l, h] = H[i]; if (x < l[0] - 3 || x > h[0] + 3 || y < l[1] - 3 || y > h[1] + 3 || z < l[2] - 3 || z > h[2] + 3) continue; const v = -f(x, y, z, 0); if (v > m) m = v; } return m; }; };
const outside = (S, x, y, z, nx, ny, nz) => { for (const e of [0.35, -0.35]) { const a = x + nx * e, b = y + ny * e, c = z + nz * e; let ins = false; for (const w of K.spansAlong(S, 2, a, b)) if (c > w[0] && c < w[1]) ins = true; if (!ins) return true; } return false; };
export const paint = (...a) => K.run(paintG(...a));
function* paintG(S, parts) {
  const G = parts.map((p) => (far(p) ? null : claim(p))), V = S.V, T = S.T, nt = T.length / 3, mine = new Uint8Array(nt).fill(255), np = parts.length, acc = new Float64Array(np + 1), one = S.skew > 1; let lines = [], sp = new Float32Array(9 * 4096), so = new Uint8Array(4096), sn = 0;
  /* la piel para la vista, cortada por donde van los cortes: sin parches de otro color ni bordes a dientes. Si el modelo no es igual por los dos lados, se enseña lo que sale: el derecho y su espejo */
  const lay = (i, ax, ay, az, bx, by, bz, cx, cy, cz) => { if (one && ay + by + cy < 0) return; if (sn + 2 > so.length) { const p = new Float32Array(2 * sp.length), o = new Uint8Array(2 * so.length); p.set(sp); o.set(so); sp = p; so = o; } sp.set([ax, ay, az, bx, by, bz, cx, cy, cz], 9 * sn); so[sn++] = i; if (one) { sp.set([ax, -ay, az, cx, -cy, cz, bx, -by, bz], 9 * sn); so[sn++] = i; } };
  const who = (L, x, y, z) => { let b = -1, m = 0; for (const i of L) { const v = G[i](x, y, z); if (v < m) { m = v; b = i; } } return b; };
  for (const C of S.comps) { if (!C.on) { mine.fill(254, C.t0, C.t1); continue; } for (let t = C.t0; t < C.t1; t++) { if (!(t & 63)) yield;
    if (S.isCap[t]) continue; const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], ux = V[b] - V[a], uy = V[b + 1] - V[a + 1], uz = V[b + 2] - V[a + 2], vx = V[c] - V[a], vy = V[c + 1] - V[a + 1], vz = V[c + 2] - V[a + 2]; let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx; const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l; acc.fill(0);
    const go = (ax, ay, az, bx, by, bz, cx, cy, cz, L) => {
      const x = (ax + bx + cx) / 3, y = (ay + by + cy) / 3, z = (az + bz + cz) / 3, r = 1.15 * Math.sqrt(Math.max((ax - x) ** 2 + (ay - y) ** 2 + (az - z) ** 2, (bx - x) ** 2 + (by - y) ** 2 + (bz - z) ** 2, (cx - x) ** 2 + (cy - y) ** 2 + (cz - z) ** 2)), A = Math.hypot((by - ay) * (cz - az) - (bz - az) * (cy - ay), (bz - az) * (cx - ax) - (bx - ax) * (cz - az), (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)); let near = [], best = -1, m = 0; const e = []; for (const i of L) { const v = G[i](x, y, z); if (v < r) { near.push(i); e.push(v); } if (v < m) { m = v; best = i; } }
      if (!near.length || (m < -r && (near.length === 1 || !e.some((v, q) => near[q] !== best && v < m + 2 * r)))) { acc[best < 0 ? np : best] += A; if (best >= 0) lay(best, ax, ay, az, bx, by, bz, cx, cy, cz); return best; }
      if (r > 2.4) { if (near.length > 1 && m < 0) near = near.filter((_, q) => e[q] < m + 2 * r);                                        // por la mitad del lado más largo: las tiras finas no se multiplican
        const ab = (ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2, bc = (bx - cx) ** 2 + (by - cy) ** 2 + (bz - cz) ** 2, ca = (cx - ax) ** 2 + (cy - ay) ** 2 + (cz - az) ** 2, k0 = sn; let g, h;
        if (ab >= bc && ab >= ca) { const u = (ax + bx) / 2, v = (ay + by) / 2, w = (az + bz) / 2; g = go(ax, ay, az, u, v, w, cx, cy, cz, near); h = go(u, v, w, bx, by, bz, cx, cy, cz, near); }
        else if (bc >= ca) { const u = (bx + cx) / 2, v = (by + cy) / 2, w = (bz + cz) / 2; g = go(ax, ay, az, bx, by, bz, u, v, w, near); h = go(ax, ay, az, u, v, w, cx, cy, cz, near); }
        else { const u = (ax + cx) / 2, v = (ay + cy) / 2, w = (az + cz) / 2; g = go(ax, ay, az, bx, by, bz, u, v, w, near); h = go(u, v, w, bx, by, bz, cx, cy, cz, near); } if (g === h && g >= 0) { sn = k0; lay(g, ax, ay, az, bx, by, bz, cx, cy, cz); } return g === h ? g : -2; }      // (dos mitades del mismo dueño vuelven a ser una: la vista no necesita más triángulos que los del borde)
      acc[best < 0 ? np : best] += A; if (best >= 0) lay(best, ax, ay, az, bx, by, bz, cx, cy, cz); const P = [[ax, ay, az], [bx, by, bz], [cx, cy, cz]], o = P.map((p) => who(near, ...p)); if (o[0] === o[1] && o[1] === o[2]) return best; if (!outside(S, x, y, z, nx, ny, nz)) return best;
      const X = []; for (let i = 0; i < 3; i++) { const j = (i + 1) % 3, p = P[i], q = P[j], A1 = o[i], B1 = o[j]; if (A1 === B1) continue; const g = (e) => (A1 < 0 ? 0 : G[A1](...e)) - (B1 < 0 ? 0 : G[B1](...e)), f0 = g(p), f1 = g(q), u = f0 === f1 ? 0.5 : clamp(f0 / (f0 - f1), 0, 1); X.push(p.map((v, k) => v + u * (q[k] - v))); } if (X.length === 2) lines.push(...X[0], ...X[1]); else if (X.length === 3) { const m3 = [0, 1, 2].map((k) => (X[0][k] + X[1][k] + X[2][k]) / 3); for (const q of X) lines.push(...q, ...m3); } return best;
    };
    const all = []; for (let i = 0; i < np; i++) if (G[i]) all.push(i); go(V[a], V[a + 1], V[a + 2], V[b], V[b + 1], V[b + 2], V[c], V[c + 1], V[c + 2], all);
    let k = np; for (let i = 0; i < np; i++) if (acc[i] > acc[k]) k = i; mine[t] = k === np ? 255 : k;
  } }
  const owner = new Uint8Array(S.src.length).fill(255); for (let i = 0; i < owner.length; i++) if (S.src[i] >= 0) owner[i] = mine[S.src[i]];
  if (one) { const o = []; for (let i = 0; i < lines.length; i += 6) if (lines[i + 1] + lines[i + 4] >= 0) o.push(...lines.slice(i, i + 6), lines[i], -lines[i + 1], lines[i + 2], lines[i + 3], -lines[i + 4], lines[i + 5]); lines = o; }
  return { owner, lines: Float32Array.from(lines), skin: { P: sp.slice(0, 9 * sn), O: so.slice(0, sn) }, G };      // owner: 255 = de ninguna pieza, 254 = lo que se quitó del modelo
}

/* ------------------------------------------------------------------ rayos y distancias contra una malla (casillas en listas seguidas) */
export class Near {
  constructor(V, T, s = 3) { this.V = V; this.T = T; this.s = s; const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (let i = 0; i < V.length; i++) { const j = i % 3; if (V[i] < lo[j]) lo[j] = V[i]; if (V[i] > hi[j]) hi[j] = V[i]; } this.lo = lo; const n = this.n = hi.map((v, i) => Math.max(1, Math.floor((v - lo[i]) / s) + 1)), N = n[0] * n[1] * n[2], C = this.C = new Uint32Array(N + 1), nt = T.length / 3;
    const each = (f) => { for (let t = 0; t < nt; t++) { const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], e = [0, 0, 0], g = [0, 0, 0]; for (let j = 0; j < 3; j++) { e[j] = Math.floor((Math.min(V[a + j], V[b + j], V[c + j]) - lo[j]) / s); g[j] = Math.floor((Math.max(V[a + j], V[b + j], V[c + j]) - lo[j]) / s); } for (let z = e[2]; z <= g[2]; z++) for (let y = e[1]; y <= g[1]; y++) for (let x = e[0]; x <= g[0]; x++) f(x + n[0] * (y + n[1] * z), t); } };
    each((k) => { C[k + 1]++; }); for (let i = 0; i < N; i++) C[i + 1] += C[i]; const L = this.L = new Uint32Array(C[N]), p = C.slice(); each((k, t) => { L[p[k]++] = t; }); this.see = new Int32Array(nt).fill(-1); this.q = 0; }
  /* lo que tarda en salir un rayo: [distancia, triángulo] */
  ray(px, py, pz, dx, dy, dz, max) { const { V, T, s, n, lo, C, L, see } = this, q = ++this.q; let best = max, hit = -1; for (let u = 0; u <= max + s; u += 0.4 * s) { if (u > best + s) break; const v = Math.min(u, max), x = Math.floor((px + dx * v - lo[0]) / s), y = Math.floor((py + dy * v - lo[1]) / s), z = Math.floor((pz + dz * v - lo[2]) / s); if (x < 0 || y < 0 || z < 0 || x >= n[0] || y >= n[1] || z >= n[2]) continue; const k = x + n[0] * (y + n[1] * z);
    for (let i = C[k]; i < C[k + 1]; i++) { const t = L[i]; if (see[t] === q) continue; see[t] = q; const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], ex = V[b] - V[a], ey = V[b + 1] - V[a + 1], ez = V[b + 2] - V[a + 2], fx = V[c] - V[a], fy = V[c + 1] - V[a + 1], fz = V[c + 2] - V[a + 2], hx = dy * fz - dz * fy, hy = dz * fx - dx * fz, hz = dx * fy - dy * fx, D = ex * hx + ey * hy + ez * hz; if (Math.abs(D) < 1e-12) continue; const wx = px - V[a], wy = py - V[a + 1], wz = pz - V[a + 2], g = (wx * hx + wy * hy + wz * hz) / D; if (g < -1e-9 || g > 1 + 1e-9) continue; const qx = wy * ez - wz * ey, qy = wz * ex - wx * ez, qz = wx * ey - wy * ex, w = (dx * qx + dy * qy + dz * qz) / D; if (w < -1e-9 || g + w > 1 + 1e-9) continue; const r = (fx * qx + fy * qy + fz * qz) / D; if (r > 1e-4 && r < best) { best = r; hit = t; } } }
    return [best, hit]; }
  dist(x, y, z, max) { const { V, T, s, n, lo, C, L, see } = this, q = ++this.q, c = [(x - lo[0]) / s, (y - lo[1]) / s, (z - lo[2]) / s].map(Math.floor); let m = max * max; for (let R = 0; R <= Math.ceil(max / s); R++) { if (R > 0 && m <= ((R - 1) * s) ** 2) break; for (let k = -R; k <= R; k++) for (let j = -R; j <= R; j++) { const e = Math.abs(k) === R || Math.abs(j) === R ? 1 : Math.max(1, 2 * R); for (let i = -R; i <= R; i += e) { const a = c[0] + i, b = c[1] + j, d = c[2] + k; if (a < 0 || b < 0 || d < 0 || a >= n[0] || b >= n[1] || d >= n[2]) continue; const w = a + n[0] * (b + n[1] * d); for (let u = C[w]; u < C[w + 1]; u++) { const t = L[u]; if (see[t] === q) continue; see[t] = q; const g = K.near2(V, 3 * T[3 * t], 3 * T[3 * t + 1], 3 * T[3 * t + 2], x, y, z); if (g < m) m = g; } } } } return Math.sqrt(m); }
}
/* grosor por rayos hacia dentro → [el que sólo el 1 % de la pieza no alcanza, el del 3 %]. Un canto afilado contra un corte da menos del 1 %; una pared rota, mucho más */
export function thin1(V, T, near, n = 800) { const q = scatter(V, T, n, 7), A = []; for (let i = 0; i < q.t.length; i++) { const nx = q.n[3 * i], ny = q.n[3 * i + 1], nz = q.n[3 * i + 2], [r, t] = near.ray(q.p[3 * i] - nx * 1e-3, q.p[3 * i + 1] - ny * 1e-3, q.p[3 * i + 2] - nz * 1e-3, -nx, -ny, -nz, 6); if (t >= 0) { const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], ux = V[b] - V[a], uy = V[b + 1] - V[a + 1], uz = V[b + 2] - V[a + 2], vx = V[c] - V[a], vy = V[c + 1] - V[a + 1], vz = V[c + 2] - V[a + 2], x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx; if ((x * nx + y * ny + z * nz) / (Math.hypot(x, y, z) || 1) > -0.7) continue; } A.push(r); } A.sort((a, b) => a - b); return A.length ? [A[Math.floor(A.length * 0.01)], A[Math.floor(A.length * 0.03)]] : [0, 0]; }
/* de pie en la cama: el eje «up» hacia arriba. ¿Cabe, y girada cuánto? → grados o −1 */
export const STAND = [[1, 2, 0], [2, 0, 1], [0, 1, 2]];
/* ¿sobre qué cara va en la cama? Sobre la que apoya plano: el morro, por ejemplo, va sobre su corte y no de punta. → 1 si hay que darle la vuelta */
export function downFor(V, T, up, a = 0, b = T.length) {
  let lo = 1e9, hi = -1e9, L = 0, H = 0; for (let i = a; i < b; i++) { const v = V[3 * T[i] + up]; if (v < lo) lo = v; if (v > hi) hi = v; } const u = (up + 1) % 3, w = (up + 2) % 3;
  for (let t = a; t < b; t += 3) { const [p, q, r] = [3 * T[t], 3 * T[t + 1], 3 * T[t + 2]], x = Math.max(V[p + up], V[q + up], V[r + up]), n = Math.min(V[p + up], V[q + up], V[r + up]); if (x > lo + 0.05 && n < hi - 0.05) continue; const s = Math.abs((V[q + u] - V[p + u]) * (V[r + w] - V[p + w]) - (V[q + w] - V[p + w]) * (V[r + u] - V[p + u])) / 2; if (x <= lo + 0.05) L += s; else H += s; }
  return L < 60 && H > 3 * L + 20 ? 1 : 0;
}
export function turnFor(V, up, bed) {
  const [i, j, k] = STAND[up], X = bed[0] - 5, Y = bed[1] - 5; let a = 1e9, b = -1e9; for (let v = k; v < V.length; v += 3) { if (V[v] < a) a = V[v]; if (V[v] > b) b = V[v]; } if (b - a > bed[2]) return -1;
  // sólo cuentan los puntos de fuera: el más lejano en cada una de 360 direcciones, de grado en grado (de dos en dos, una raíz de ala que entraba a 45° «no cabía»)
  const D = Array.from({ length: 360 }, (_, q) => [Math.cos(q * Math.PI / 180), Math.sin(q * Math.PI / 180)]), M = new Float64Array(360).fill(-1e9), st = Math.max(3, 3 * Math.floor(V.length / 90000)); for (let v = 0; v < V.length; v += st) { const x = V[v + i], y = V[v + j]; for (let q = 0; q < 360; q++) { const w = x * D[q][0] + y * D[q][1]; if (w > M[q]) M[q] = w; } }
  // recta si sobra sitio alrededor (falda, borde); si no, el giro que deja más margen
  let best = -1, room = 0; for (let g = 0; g < 180; g++) { const q = (360 - g) % 360, w = M[q] + M[(q + 180) % 360], d = M[(q + 90) % 360] + M[(q + 270) % 360], r1 = Math.min(X - w, Y - d), r2 = Math.min(X - d, Y - w); if (!g && r1 >= 18) return 0; if (r1 >= room + 0.5 || (best < 0 && r1 >= 0)) { room = r1; best = g; } if (r2 >= room + 0.5 || (best < 0 && r2 >= 0)) { room = r2; best = (g + 90) % 180; } } return best;
}

/* ------------------------------------------------------------------ el estado: modelo, plano y piezas */
let W = null;
export const now = () => W;
export function load({ pos, M, h = null }) { W = { pos, M, h, S: null, sk: '', L: null, C: null }; return {}; }
/* cuánto se diferencia el lado izquierdo del derecho (mm, el 90 % queda por debajo). El avión se hace simétrico: el izquierdo sale del derecho */
function skew(S, N) { const d = [], n = S.see.length / 3; if (!n) return 0; const st = Math.max(1, Math.floor(n / 500)); for (let i = 0; i < n; i += st) d.push(N.dist(S.see[3 * i], -S.see[3 * i + 1], S.see[3 * i + 2], 24)); d.sort((a, b) => a - b); return d[Math.floor(0.9 * d.length)]; }
function* skin(C) {                                                                       // sólo depende del tamaño y de lo que se quita: moverla dos veces la estropearía
  const sk = JSON.stringify([C.span, C.keep]); if (W.S && W.sk === sk) return W.S; W.S = null; const P = toPlane(W.pos, W.M, C.span); yield; const S = K.prepare(P); yield; if (S.T.length < 60) throw Object.assign(new Error('mesh'), { code: 'broken' }); S.pos = P; S.gone = pick(S, W.M, C); S.fast = []; yield;
  // puntos sobre la piel que se ve: ni tapada por otra pieza, ni dentro de una rendija (ésas se cierran)
  const use = (t) => !S.isCap[t], q = scatter(S.V, S.T, WHO, 3, use), of = new Uint16Array(S.T.length / 3), keep = [], own = [], on = []; S.comps.forEach((c, i) => { for (let t = c.t0; t < c.t1; t++) of[t] = i; if (c.on) for (let t = 3 * c.t0; t < 3 * c.t1; t++) on.push(S.T[t]); }); const N = new Near(S.V, Uint32Array.from(on), Math.max(4, C.span / 160)); yield;
  for (let i = 0; i < q.t.length; i++) { const x = q.p[3 * i], y = q.p[3 * i + 1], z = q.p[3 * i + 2], a = q.n[3 * i], b = q.n[3 * i + 1], c = q.n[3 * i + 2]; if (!S.comps[of[q.t[i]]].on || !outside(S, x, y, z, a, b, c)) continue; let shut = false; for (const e of [1, -1]) { if (N.ray(x + e * a * 0.02, y + e * b * 0.02, z + e * c * 0.02, e * a, e * b, e * c, 4)[1] < 0) continue; const w = [x + e * a * 0.35, y + e * b * 0.35, z + e * c * 0.35]; if (!K.spansAlong(S, 2, w[0], w[1]).some((v) => w[2] > v[0] && w[2] < v[1])) shut = true; } if (!shut) { keep.push(x, y, z); own.push(of[q.t[i]]); } } S.see = Float32Array.from(keep); S.of = own; yield; S.skew = skew(S, N); S.drop = null;
  W.S = S; W.sk = sk; return S;
}
export const gridOf = (wall, small) => (small && wall >= 0.84 ? 0.8 : Math.min(0.7, 0.84 * wall));
/* huella de una pieza: lo que valen sus operaciones en unos puntos fijos. Si cambia cualquier número que le dé forma, cambia */
function print(p) { const r = rnd(11), O = p.ops, L = ['cut', 'shell', 'add', 'hole'].map((k) => O[k] || []), out = [O.t, ...p.lo, ...p.hi]; for (let i = 0; i < 12; i++) { const q = [0, 1, 2].map((j) => { const a = Math.max(-3000, p.lo[j]), b = Math.min(3000, p.hi[j]); return a + (b - a) * r(); }), d = -3 * r(); for (const P of L) for (const o of P) out.push(o.f(q[0], q[1], q[2], d)); } return out.map((v) => (Math.abs(v) > 1e6 ? (v > 0 ? 'i' : '-i') : Math.round(v * 100))).join(); }
const plain = (o, depth = 0) => { if (typeof o === 'function' || depth > 7) return undefined; if (!o || typeof o !== 'object' || ArrayBuffer.isView(o)) return o; if (Array.isArray(o)) return o.map((v) => plain(v, depth + 1)); const r = {}; for (const k in o) { const v = plain(o[k], depth + 1); if (v !== undefined) r[k] = v; } return r; };
const HIDE = ['parts', 'surf', 'fins', 'pods', 'main', 'owner', 'lines', 'skin'];
export const doPlan = (d) => K.run(planG(d));
/* trozos sueltos del modelo que ninguna pieza hace (flotadores, montantes, bombas): → sus números */
function orphans(S, parts, off) {
  const G = parts.filter((p) => !far(p)).map(claim), n = S.comps.map(() => [0, 0]); let big = 0; S.comps.forEach((c, i) => { if (c.on && c.area > S.comps[big].area) big = i; }); for (let i = 0; i < S.of.length; i++) { const x = S.see[3 * i], y = S.see[3 * i + 1], z = S.see[3 * i + 2], q = n[S.of[i]]; q[0]++; if (!G.some((g) => g(x, y, z) < 0.5) && !off.some((b) => x >= b.lo[0] && x <= b.hi[0] && z >= b.lo[2] && z <= b.hi[2] && ((y >= b.lo[1] && y <= b.hi[1]) || (-y >= b.lo[1] && -y <= b.hi[1])))) q[1]++; }
  return n.map((q, i) => (S.comps[i].on && i !== big && q[1] > 2 && q[1] > (['wing', 'fin'].includes(S.comps[i].kind) ? 0.7 : 0.45) * q[0] ? i : -1)).filter((i) => i >= 0);
}
export function* planG({ C: C0, eq, show = true, drop = null }) {
  const C = norm(C0, W.M), S = yield* skin(C); let L = yield* planSteps(S, W.M, C, eq || null); yield;
  if (S.drop === null && !L.no) { S.drop = drop || orphans(S, L.parts, L.off || []); if (S.drop.length) { for (const i of S.drop) S.comps[i].on = false; S.fast = []; const n = S.drop.length; if (Array.isArray(S.gone) && typeof S.gone[0] !== 'string') S.gone.push({ k: 'extra', n }); L = yield* planSteps(S, W.M, C, eq || null); } }
  const h = W.h || gridOf(C.wall, false); if (L.no) return { L: plain({ ...L, parts: [], owner: null }) };
  yield; L.parts = L.parts.filter((p) => !p.hi.some((v, i) => v <= p.lo[i]));                       // una caja del revés no es ninguna pieza; si hacía falta, lo dirá la piel sin cubrir
  for (const p of L.parts) { if (![...p.lo, ...p.hi].every(Number.isFinite)) throw Object.assign(new Error('box ' + p.id), { code: 'part', part: p.id }); p.grid = p.h || h; p.key = hash(`${p.key || ''}|${p.grid}|${C.wall}|${C.span}|${JSON.stringify(C.keep)}|${p.up}|${print(p)}`); }
  W.L = L; W.C = C; if (!show) return { keys: L.parts.map((p) => p.key) };
  yield; const A = yield* paintG(S, L.parts), out = {}; W.G = A.G; for (const k in L) if (!HIDE.includes(k)) out[k] = plain(L[k]); out.parts = L.parts.map((p) => { const { ops, ...r } = p; return plain(r); }); out.owner = A.owner; out.lines = A.lines; out.skin = A.skin;
  // los puntos que comprueban que nada se queda sin hacer. No cuentan: lo que el plano quita a propósito (L.off, conductos), ni el lado izquierdo de lo que se hace dos veces (sale del derecho)
  const off = L.off || [], n = S.see.length / 3, want = new Uint8Array(n), open = L.parts.map((p) => (far(p) ? [] : (p.ops.hole || []).map((q) => q.f))); let cut = 0;
  for (let i = 0; i < n; i++) {
    if (!S.comps[S.of[i]].on) continue; const x = S.see[3 * i], y = S.see[3 * i + 1], z = S.see[3 * i + 2], in3 = (b, w) => x >= b.lo[0] && x <= b.hi[0] && w >= b.lo[1] && w <= b.hi[1] && z >= b.lo[2] && z <= b.hi[2]; if (off.some((b) => in3(b, y) || in3(b, -y))) continue;
    let k = -1, m = 1e9; for (let q = 0; q < A.G.length; q++) if (A.G[q]) { const v = A.G[q](x, y, z); if (v < m) { m = v; k = q; } } const two = k >= 0 && L.parts[k].side; if (two && y < 0) continue; if (k >= 0 && m > 0 && open[k].some((f) => f(x, y, z, 0) < 0)) { cut++; continue; } want[i] = 1;
  } out.want = want; out.drop = S.drop; out.cut = cut / (n || 1); out.skew = S.skew; out.gone = out.gone || S.gone; out.C = C; out.tris = S.stats.tris;
  out.size = L.parts.map((p) => p.hi.reduce((s, v, i) => s * Math.min(2000, Math.max(1, v - p.lo[i])), 1)); return { L: out, move: [A.owner.buffer, A.lines.buffer, A.skin.P.buffer, A.skin.O.buffer, want.buffer] };
}
const free = (p) => p.free === true;
/* una pieza: rejilla, operaciones, menos triángulos y todas las comprobaciones. Si sale mal, otra vez con la rejilla más fina */
export const doPart = (d) => K.run(partG(d));
export function* partG({ key }) {
  const { S, L, C } = W || {}, p = L && L.parts.find((q) => q.key === key); if (!p) throw Object.assign(new Error('key'), { code: 'broken' }); const t0 = performance.now(), wall = p.ops.t || C.wall; let m, c, why, h = p.grid, tries = 0, ms, nodes, split = null;
  for (;; tries++) {
    const a = performance.now(); let G = yield* K.fieldG(S, p.lo.map((v) => v - 1), p.hi.map((v) => v + 1), { h, deep: p.deep || C.wall + 3.7, edge: Math.max(0.45, 0.5 * C.wall + 0.03), free: free(p) }); nodes = G.N; const b = performance.now(); m = yield* K.carveG(G, p.ops, { simplifyTo: 0 }); G = null; const d = performance.now(), full = m.T.length / 3; if (full) { m = yield* K.simplifyG(m, 0.05); yield; K.flush(m, p.ops); yield; m = K.noCrumbs(m); yield; const glued = K.apart(m); c = K.check(m); if (glued) c.multi += glued; yield; } else c = null; ms = [b - a, d - b, performance.now() - d].map(Math.round);
    let solid = c ? c.vols.filter((v) => v > 0) : []; split = null;
    // un trozo del modelo que no toca al resto (un flotador, medio estabilizador): si es grande va en su propio archivo y se pega; si es una esquirla, fuera. En mandos, tapa y cuna no vale: ahí es un fallo; en una góndola, sólo se quitan esquirlas
    if (solid.length > 1 && !c.open && !c.multi && !far(p) && !/aileron|elevator|rudder|hatch/.test(p.id)) { let B = K.bodies(m); const min = Math.max(1200, 0.02 * B[0].vol), big = B.filter((b) => b.vol >= min); if (big.length <= 4 && !(big.length > 1 && /pod/.test(p.id))) { if (big.length < B.length) { m = { V: m.V, T: Uint32Array.from(big.flatMap((b) => b.T)) }; } else { let k = 0; const T = new Uint32Array(m.T.length); for (const b of B) { T.set(b.T, k); k += b.T.length; } m = { V: m.V, T }; } let e = 0; c = K.check(m); solid = [1]; if (big.length > 1) split = big.map((b) => [e, e += b.T.length]); B = null; } }
    why = !c || !solid.length ? 'empty' : c.open || c.multi ? 'open' : c.turned ? 'turned' : solid.length > 1 ? 'bodies' : null; if (!why || tries > 0 || why === 'empty' || p.free) break; h *= 0.8;
  }
  if (why === 'empty') return { id: p.id, key, side: p.side ? 1 : 0, up: p.up, base: p.base, V: new Float32Array(0), T: new Uint32Array(0), vol: 0, cg: [0, 0, 0], lo: p.lo, hi: p.hi, tris: 0, thin1: 0, ok: false, why, ms: performance.now() - t0 };
  const N = new Near(m.V, m.T); yield; const [thin, thin3] = thin1(m.V, m.T, N); yield; const only = (a, b) => { const o = new Float32Array(3 * (b - a)); for (let i = a; i < b; i++) for (let j = 0; j < 3; j++) o[3 * (i - a) + j] = m.V[3 * m.T[i] + j]; return o; }; if (split) split = split.map(([a, b]) => [a, b, turnFor(only(a, b), p.up, C.bed), downFor(m.V, m.T, p.up, a, b)]); const turn = split ? Math.min(...split.map((q) => q[2])) : turnFor(m.V, p.up, C.bed); if (!why && turn < 0) why = 'bed'; if (!why && !far(p) && thin3 < 0.4 * wall) why = 'thin';
  // qué puntos de la piel quedan cubiertos por esta pieza, y a qué distancia (centésimas de mm; 65535 = lejos)
  const n = S.see.length / 3, ci = [], cd = []; if (!far(p)) for (let i = 0; i < n; i++) { const x = S.see[3 * i], y = p.side ? Math.abs(S.see[3 * i + 1]) : S.see[3 * i + 1], z = S.see[3 * i + 2]; if (x < c.lo[0] - 5 || x > c.hi[0] + 5 || y < c.lo[1] - 5 || y > c.hi[1] + 5 || z < c.lo[2] - 5 || z > c.hi[2] + 5) continue; const d = N.dist(x, y, z, 5); if (d < 5) { ci.push(i); cd.push(Math.round(d * 100)); } }
  return { id: p.id, key, group: p.group, side: p.side ? 1 : 0, up: p.up, base: p.base, turn: Math.max(0, turn), down: split ? 0 : downFor(m.V, m.T, p.up), split, V: m.V, T: m.T, vol: c.vol, area: c.area, cg: c.cg, lo: c.lo, hi: c.hi, tris: c.tris, thin1: thin, ok: !why, why, voids: c.voids, tries, h, nodes, steps: ms, ms: performance.now() - t0, ci: Uint16Array.from(ci), cd: Uint16Array.from(cd) };
}

if (typeof self !== 'undefined' && typeof self.postMessage === 'function' && typeof importScripts !== 'undefined' || (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope)) {
  self.onmessage = async ({ data: { id, op, ...d } }) => {
    try {
      if (op === 'load') { load(d); self.postMessage({ id, ok: true }); }
      else if (op === 'plan') { const t = performance.now(), { move = [], ...r } = await K.breathe(planG(d)); self.postMessage({ id, ok: true, ms: performance.now() - t, ...r }, move); }
      else if (op === 'part') { const p = await K.breathe(partG(d)); self.postMessage({ id, ok: true, p }, [p.V.buffer, p.T.buffer]); }
    } catch (e) { const mem = e instanceof RangeError || /memory|allocation|buffer/i.test(e && e.message); self.postMessage({ id, ok: false, code: e.code || (mem ? 'memory' : 'broken'), part: e.part, msg: String((e && e.stack) || e).slice(0, 900) }); }
  };
  self.postMessage({ hello: 1 });
}
