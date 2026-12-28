// «Para hilo caliente»: los agujeros de los tubos de fibra. Sin DOM ni three.js. Los tubos son los de la vista previa, en su sitio del avión.
//   tubosDe(d, getAf, kind) → [{A, B, r, w, alto}] del lado derecho (o el único), en el avión. Unidos los que se tocan en un quiebro: {P: [punto…]}
//   ranuras(PA, PB, cortes) → los dos contornos con cada agujero y su ranura hasta la piel de abajo: un hilo no entra en un agujero cerrado
//   tapaCon(P, H) → triángulos de un contorno con agujeros redondos dentro (para el avión entero)
import { sparTubes } from './fwgeom.js?v=2';
import { isFW, runsOf, toWorld } from './geom.js?v=3';

export const HOLGURA = 0.2, PIEL = 0.5, NC = 28;      // mm de más en el diámetro; espuma mínima alrededor del agujero; puntos por agujero
export const ranura = (d) => Math.min(2, 0.6 * d);    // mm: más ancha que el surco del hilo, o al compensarlo el programa la cerraría
const men = (a, b) => a.map((v, k) => v - b[k]), dot = (a, b) => a.reduce((s, v, k) => s + v * b[k], 0), largo = (a) => Math.sqrt(dot(a, a));

export function tubosDe(d, getAf, kind) {
  const T = [];
  // los mismos tramos rectos que taladra el servidor (geom.js: runsOf); en el ala volante, sus largueros y la unión central (fwgeom.js)
  const L = isFW(d) ? sparTubes(d, getAf, kind) : ((d[kind] || {}).spars || []).filter((s) => s.kind !== 'printed').flatMap((s) => runsOf(d, kind, s, getAf).map((r) => ({ side: 1, d: +s.d || 6, spar_kind: s.kind || 'tube', h0: +s.h || 0, h1: +s.h || 0, p0: r.S.simple ? r.A : toWorld(r.S, ...r.A), p1: r.S.simple ? r.B : toWorld(r.S, ...r.B) })));
  for (const t of L) {
    if (t.side < 0) continue; let A = t.p0, B = t.p1; if (!(largo(men(B, A)) > 10)) continue;
    if (t.side === 0 && A[1] * B[1] < 0) { if (A[1] > 0) [A, B] = [B, A]; const u = A[1] / (A[1] - B[1]); A = A.map((v, k) => v + (B[k] - v) * u); }      // entero de lado a lado: la mitad derecha
    const tira = t.spar_kind === 'strip'; T.push({ ...(t.kind === 'joiner' ? { union: true } : {}), P: [A, B], r: (t.d + HOLGURA) / 2, d: t.d, ...(tira ? { alto: Math.max(t.h0 || 0, t.h1 || 0, t.d) } : {}) });
  }
  for (let i = 0; i < T.length; i++) for (let j = 0; j < T.length; j++) if (i !== j && T[i] && T[j] && T[i].r === T[j].r && !T[i].alto && !T[j].alto) { const a = T[i].P[T[i].P.length - 1], b = T[j].P[0]; if (largo(men(a, b)) < 3) { T[i].P = [...T[i].P.slice(0, -1), a.map((v, k) => (v + b[k]) / 2), ...T[j].P.slice(1)]; T[j] = null; j = -1; } }
  // dos tubos que se juntan hacia la punta (larguero en flecha con la unión central o con otro larguero): el segundo acaba antes de tocar al primero
  const x = (P, y) => { let i = 0; while (i < P.length - 2 && P[i + 1][1] < y) i++; const a = P[i], b = P[i + 1]; return a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]); }, V = T.filter(Boolean), plano = V.every((t) => t.P.every((p, i) => !i || p[1] - t.P[i - 1][1] > 1));
  if (plano) V.forEach((u, n) => { const Y0 = u.P[0][1], Y1 = u.P[u.P.length - 1][1]; let k = 0; for (; k <= 200; k++) { const y = Y0 + (Y1 - Y0) * k / 200; if (V.some((o, m) => m < n && o.P && y <= o.P[o.P.length - 1][1] && Math.abs(x(o.P, y) - x(u.P, y)) < o.r + u.r + 1.2)) break; } if (k > 200) return;
    const y = Y0 + (Y1 - Y0) * Math.max(k - 1, 0) / 200; if (y - Y0 < 20) { T[T.indexOf(u)] = null; return; } const q = u.P.filter((p) => p[1] < y - 1), a = q[q.length - 1], b = u.P[q.length], f = (y - a[1]) / (b[1] - a[1]); u.P = [...q, a.map((v, k) => v + (b[k] - v) * f)]; u.corte = y; });
  // un quiebro que no llega a 0,05 mm es un empalme en recto
  for (const t of T) if (t) t.P = t.P.filter((p, i) => { if (!i || i === t.P.length - 1) return true; const a = t.P[i - 1], b = t.P[i + 1], e = men(b, a), l = largo(e), w = men(p, a), k = dot(w, e) / l; return Math.sqrt(Math.max(0, dot(w, w) - k * k)) > 0.05; });
  return T.filter(Boolean);
}

/* agujero visto en un plano: tubo de eje t (unitario, en los ejes [x, y, normal]) y radio r → punto en la dirección [cos, sin] */
export const borde = (t, r, a) => { const c = Math.cos(a), s = Math.sin(a), k = c * t[0] + s * t[1]; const q = r / Math.sqrt(Math.max(1 - k * k, 0.04)); return [c * q, s * q]; };

const en = (P, t) => { const n = P.length / 2, i = Math.floor(t), f = t - i, a = ((i % n) + n) % n, b = (a + 1) % n; return [P[2 * a] + (P[2 * b] - P[2 * a]) * f, P[2 * a + 1] + (P[2 * b + 1] - P[2 * a + 1]) * f]; };
/* el primer cruce del contorno justo debajo de (x, y) → parámetro (índice + fracción) */
function abajo(P, x, y) {
  const n = P.length / 2; let m = null, yy = -Infinity;
  for (let i = 0; i < n; i++) { const j = (i + 1) % n, a = P[2 * i], b = P[2 * j]; if ((a > x) === (b > x)) continue; const f = (x - a) / (b - a), v = P[2 * i + 1] + (P[2 * j + 1] - P[2 * i + 1]) * f; if (v < y && v > yy) { yy = v; m = i + f; } } return m;
}
export function dentro(P, x, y) { let c = false; const n = P.length / 2; for (let i = 0, j = n - 1; i < n; j = i++) { const a = P[2 * i + 1], b = P[2 * j + 1]; if ((a > y) !== (b > y) && x < (P[2 * j] - P[2 * i]) * (y - a) / (b - a) + P[2 * i]) c = !c; } return c; }
export function aBorde(P, x, y) { let m = Infinity; const n = P.length / 2; for (let i = 0; i < n; i++) { const j = (i + 1) % n, ax = P[2 * i], ay = P[2 * i + 1], dx = P[2 * j] - ax, dy = P[2 * j + 1] - ay, l = dx * dx + dy * dy, t = l > 0 ? Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / l)) : 0; m = Math.min(m, Math.hypot(x - ax - t * dx, y - ay - t * dy)); } return m; }
/* ¿cabe el agujero con espuma alrededor? */
export const cabe = (P, h, c) => { const K = 16; for (let k = 0; k < K; k++) { const p = forma(h, 2 * Math.PI * k / K, c); if (!dentro(P, p[0], p[1]) || aBorde(P, p[0], p[1]) < PIEL) return false; } return true; };
const forma = (h, a, c) => { if (h.alto) { const s = Math.sin(a), q = Math.cos(a); return [c[0] + Math.sign(q) * Math.min(Math.abs(q) * 9, 1) * h.r, c[1] + s * h.alto / 2]; } const e = borde(h.t, h.r, a); return [c[0] + e[0], c[1] + e[1]]; };

/* H: [{a: [x, y] en la cara A, b: en la cara B, r, d, t, alto?}]. null si alguna ranura no sale bien */
export function ranuras(PA, PB, H) {
  const n = PA.length / 2, L = [];
  for (const h of H) {
    const w = h.alto ? 2 * h.r : ranura(h.d), fi = h.alto ? 0 : Math.asin(Math.min(0.95, w / 2 / h.r)), dir = [-Math.PI / 2 - fi, 1.5 * Math.PI + 0 - 2 * Math.PI + fi];
    const camino = (c) => {      // de la boca izquierda, hacia arriba, alrededor y de vuelta a la boca derecha
      if (h.alto) return [[c[0] - h.r, c[1] + h.alto / 2], [c[0] + h.r, c[1] + h.alto / 2]];
      const a0 = dir[0], a1 = dir[1] - 2 * Math.PI; return Array.from({ length: NC + 1 }, (_, k) => { const e = borde(h.t, h.r, a0 + (a1 - a0) * k / NC); return [c[0] + e[0], c[1] + e[1]]; });
    };
    const A = camino(h.a), B = camino(h.b), q = [[PA, A, h.a], [PB, B, h.b]].map(([P, C, c]) => { const y = h.alto ? c[1] : Math.min(C[0][1], C[C.length - 1][1]); return [abajo(P, C[0][0], y), abajo(P, C[C.length - 1][0], y)]; });
    if (q.flat().some((v) => v == null)) return null; for (const v of q) { if (v[1] < v[0]) v[1] += n; if (v[1] - v[0] > n / 2) return null; }
    if (Math.abs(q[1][0] - q[0][0]) > n / 2) { const s = q[0][0] > q[1][0] ? 1 : -1; q[1][0] += s * n; q[1][1] += s * n; } L.push({ A, B, a: q[0], b: q[1] });
  }
  L.sort((p, q) => p.a[0] - q.a[0]); const base = L[0], FA = [], FB = [], pon = (p, q) => { const i = FA.length - 1; if (i >= 0 && Math.hypot(p[0] - FA[i][0], p[1] - FA[i][1]) < 0.02 && Math.hypot(q[0] - FB[i][0], q[1] - FB[i][1]) < 0.02) return; FA.push(p); FB.push(q); };
  const fijos = [0, n / 2, n, 3 * n / 2, 2 * n];     // borde de fuga y de ataque (o quilla y lomo): siguen enfrentados
  for (let k = 0; k < L.length; k++) {
    const s = L[k], t = L[k + 1] || { a: base.a.map((v) => v + n), b: base.b.map((v) => v + n) }; if (t.a[0] <= s.a[1] || t.b[0] <= s.b[1]) return null;
    pon(en(PA, s.a[0]), en(PB, s.b[0])); s.A.forEach((p, i) => pon(p, s.B[i]));
    const E = [[s.a[1], s.b[1]], ...fijos.filter((f) => f > Math.max(s.a[1], s.b[1]) + 1e-6 && f < Math.min(t.a[0], t.b[0]) - 1e-6).map((f) => [f, f]), [t.a[0], t.b[0]]];
    for (let j = 0; j < E.length - 1; j++) {
      const [a0, b0] = E[j], [a1, b1] = E[j + 1], V = [0]; for (let i = Math.ceil(a0 + 1e-6); i < a1 - 1e-6; i++) V.push((i - a0) / (a1 - a0)); for (let i = Math.ceil(b0 + 1e-6); i < b1 - 1e-6; i++) V.push((i - b0) / (b1 - b0));
      V.sort((p, q) => p - q); V.forEach((v, i) => { if (!i || v - V[i - 1] > 1e-7) pon(en(PA, a0 + (a1 - a0) * v), en(PB, b0 + (b1 - b0) * v)); });
    }
    pon(en(PA, t.a[0]), en(PB, t.b[0]));
  }
  { const p = FA[0], q = FA[FA.length - 1], r = FB[0], s = FB[FB.length - 1]; if (Math.hypot(p[0] - q[0], p[1] - q[1]) < 0.02 && Math.hypot(r[0] - s[0], r[1] - s[1]) < 0.02) { FA.pop(); FB.pop(); } }
  return [Float64Array.from(FA.flat()), Float64Array.from(FB.flat())];
}

/* Triángulos de un polígono simple dado como lista de índices sobre V ([x, y]); admite puentes (dos vértices en el mismo sitio). Mejor oreja primero */
const cruz = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
/* Los puntos que están en medio de un lado recto se apartan, se corta el resto y vuelven a su lado, en abanico desde el vértice de enfrente: así no queda ningún triángulo sin área */
export function orejas(V, I) {
  const n = I.length, lejos = (p, a, b) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]); return l < 1e-9 ? 1 : Math.abs(cruz(a, b, p)) / l; }, recto = (i) => { const a = V[I[(i + n - 1) % n]], b = V[I[i]], c = V[I[(i + 1) % n]]; return lejos(b, a, c) < 3e-4 && (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0; };
  let o = 0; while (o < n && recto(o)) o++; if (o === n) return null; const S = [o], quita = [[]];      // S: posiciones que se quedan; quita[k]: las que había entre S[k] y la siguiente
  for (let k = 1; k < n; k++) { const i = (o + k) % n, a = V[I[S[S.length - 1]]], c = V[I[(i + 1) % n]], q = quita[quita.length - 1]; if (recto(i) && [...q, i].every((j) => lejos(V[I[j]], a, c) < 3e-4)) q.push(i); else { S.push(i); quita.push([]); } }
  const T = cortaOrejas(S.map((i) => V[I[i]]), S.map((_, i) => i)); if (!T) return null; const m = S.length, out = [];
  for (const t of T) {
    let F = [t.map((i) => S[i])];
    for (let e = 0; e < 3; e++) { const i = t[e], j = t[(e + 1) % 3]; if ((i + 1) % m !== j || !quita[i].length) continue; const a = S[i], b = S[j], k = F.findIndex((f) => f.some((v, x) => v === a && f[(x + 1) % 3] === b)), f = F.splice(k, 1)[0], c = f.find((v) => v !== a && v !== b), L = [a, ...quita[i], b]; for (let x = 0; x < L.length - 1; x++) F.push([L[x], L[x + 1], c]); }
    out.push(...F.map((f) => f.map((v) => I[v])));
  }
  return out;
}
function cortaOrejas(V, I) {
  let s = 0; for (let i = 0; i < I.length; i++) { const p = V[I[i]], q = V[I[(i + 1) % I.length]]; s += p[0] * q[1] - p[1] * q[0]; } const inv = s < 0, L = inv ? I.slice().reverse() : I.slice(), T = [];
  const igual = (p, q) => p[0] === q[0] && p[1] === q[1];
  const nota = (k) => {      // calidad de la oreja k (≤ 0: no es oreja)
    const n = L.length, a = V[L[(k + n - 1) % n]], b = V[L[k]], c = V[L[(k + 1) % n]], S = cruz(a, b, c), l = Math.max((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2, (c[0] - b[0]) ** 2 + (c[1] - b[1]) ** 2, (a[0] - c[0]) ** 2 + (a[1] - c[1]) ** 2); if (!(S > 1e-9 * l) || !(S > 1e-7)) return 0;
    for (let j = 0; j < n; j++) { const p = V[L[j]]; if (igual(p, a) || igual(p, b) || igual(p, c)) continue; if (cruz(a, b, p) >= -1e-12 && cruz(b, c, p) >= -1e-12 && cruz(c, a, p) >= -1e-12) return 0; } return S / l;
  };
  let Q = L.map((_, k) => nota(k));
  while (L.length > 3) {
    let m = 0, k = -1; Q.forEach((v, i) => { if (v > m) { m = v; k = i; } }); if (k < 0) return null; const n = L.length; T.push([L[(k + n - 1) % n], L[k], L[(k + 1) % n]]); L.splice(k, 1); Q.splice(k, 1); const h = L.length, i = (k + h - 1) % h, j = k % h; Q[i] = nota(i); Q[j] = nota(j);
  }
  if (!(cruz(V[L[0]], V[L[1]], V[L[2]]) > 0)) return null; T.push(L); return inv ? T.map((t) => [t[2], t[1], t[0]]) : T;
}
/* contorno P0 (índices) con agujeros (listas de índices), sobre V 2D: une cada agujero con un puente y corta orejas */
export function tapaCon(V, P0, HH) {
  const giro = (I) => { let s = 0; I.forEach((v, i) => { const p = V[v], q = V[I[(i + 1) % I.length]]; s += p[0] * q[1] - p[1] * q[0]; }); return s; }; const g = giro(P0); let I = P0.slice();
  const corta = (a, b, c, d) => { const p = cruz(a, b, c), q = cruz(a, b, d), r = cruz(c, d, a), s = cruz(c, d, b); return p * q < 0 && r * s < 0; }, resto = HH.map((h) => (giro(h) * g > 0 ? h.slice().reverse() : h.slice()));
  while (resto.length) {
    let m = null; const lados = [I, ...resto].flatMap((q) => q.map((v, i) => [V[v], V[q[(i + 1) % q.length]]]));
    const cand = []; resto.forEach((h, k) => h.forEach((v, j) => I.forEach((u, i) => cand.push([Math.hypot(V[v][0] - V[u][0], V[v][1] - V[u][1]), k, j, i])))); cand.sort((p, q) => p[0] - q[0]);
    for (const [, k, j, i] of cand) { const a = V[resto[k][j]], b = V[I[i]]; if (!lados.some(([c, d]) => corta(a, b, c, d))) { m = [k, j, i]; break; } } if (!m) return null;
    const [k, j, i] = m, h = resto.splice(k, 1)[0]; I = [...I.slice(0, i + 1), ...h.slice(j), ...h.slice(0, j + 1), ...I.slice(i)];
  }
  return orejas(V, I);
}
