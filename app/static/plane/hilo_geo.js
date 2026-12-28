// Taller de aviones RC — «Para hilo caliente»: el avión en tramos MACIZOS que un hilo recto puede cortar. Sin DOM ni three.js (se prueba con node).
// Sale de las MISMAS secciones que la vista previa (geom.js, bodygeo.js, pod.js), que son las del servidor: test_hilo.py lo comprueba.
//   tramos(d, getAf, {nap}) → Promise<{piezas, fuera, tubos, mandos, sitios}>
// Pieza: {id, zona, lado, i, n, L, caja:[x,y,z], A, B (contornos [[x,y]…] en z = 0 y z = L), err, lija, bis:{a,b}, eje4, M, vol, stl()}
//   Ejes del STL, en mm y todo ≥ 0: X = cuerda (o ancho del cuerpo), Y = grueso, Z = largo del corte; la raíz (o el morro) en Z = 0.
//   Las dos caras son planas, paralelas y perpendiculares a Z. El diedro no va dentro del tramo: es el ángulo de la junta (bis).
//   M = [ex, ey, ez, o]: del STL a su sitio en el avión (giro puro, nunca un espejo): así la pieza derecha es derecha y la izquierda, izquierda.
import { surf, shapeOf, tipOf, chordAt, xleAt, baseZ, toWorld, surfKinds, isOn, twinFins, isWingKind, runsOf, ctrlList, fuseDims, stats, isFW } from './geom.js?v=3';
import { bodyOf, bodyKind, ringPt, hold, useAf, boomLayout, floatLayout, nacelles, edfData, STEP_DX } from './bodygeo.js?v=1';
import { podK, podKh } from './pod.js?v=1';
import { podZb, finsInfo, planform, zlMin } from './tailless.js?v=2';
import { half, twinY } from './twin.js?v=1';
import { tubosDe, ranuras, ranura, cabe, borde, orejas, tapaCon, HOLGURA } from './hilo_huecos.js?v=1';

const D2R = Math.PI / 180, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), lerp = (a, b, t) => a + (b - a) * t;
/* mm: lo más que la superficie recta se puede apartar de la del diseño. Si con la primera salen más tramos que `n`, se prueba la siguiente (alas elípticas, cuerpos muy curvos); la guía dice el error de cada pieza */
export const TOL = { ala: { mm: [0.5, 1, 1.5, 2], n: 5 }, cuerpo: { mm: [1, 1.5, 2], n: 7 } };
const escalera = (T, fn) => { let R; for (const mm of T.mm) { const Q = fn(mm); if (!R || Q.length < R.length) R = Q; if (R.length <= T.n) break; } return R; };
export const LMAX = 600, LMIN = 15;               // mm: largo de tramo que cabe en un arco normal, y el más corto que vale la pena cortar
const FINO = 0.02;                                 // mm: grueso mínimo donde el perfil se cierra antes del borde de fuga (sin él, la malla se pellizca)

/* Un contorno son dos cadenas con los extremos comunes, en Float64Array [x0,y0,x1,y1…]: 0..m por arriba (o la derecha), m+1..2m-1 de vuelta por abajo (o la izquierda) */
const mezcla = (P, Q, t) => { const R = new Float64Array(P.length); for (let i = 0; i < R.length; i++) R[i] = P[i] + (Q[i] - P[i]) * t; return R; };
function aLinea(P, Q, W, tope, N = P.length / 2) {      // lo más que un vértice de P (los N primeros) se aparta del contorno Q, mirando W lados a cada lado
  const n = Q.length / 2; let peor = 0;
  for (let i = 0; i < N; i++) {
    const x = P[2 * i], y = P[2 * i + 1]; let b = Infinity;
    for (let k = 0; k <= 2 * W && k < n && b > peor; k++) {      // del más cercano hacia fuera; en cuanto baja del peor, este punto ya no manda
      const j = (i + (k & 1 ? (k + 1) / 2 : -k / 2) + n) % n, h = (j + 1) % n, ax = Q[2 * j], ay = Q[2 * j + 1], dx = Q[2 * h] - ax, dy = Q[2 * h + 1] - ay, l = dx * dx + dy * dy, t = l > 0 ? clamp(((x - ax) * dx + (y - ay) * dy) / l, 0, 1) : 0, ex = x - ax - t * dx, ey = y - ay - t * dy, e = ex * ex + ey * ey; if (e < b) b = e;
    }
    if (b > peor) { peor = b; if (tope && peor > tope * tope) return Math.sqrt(peor); }
  }
  return Math.sqrt(peor);
}
/* igual: los dos lados son iguales (un cuerpo) y basta mirar uno */
const distancia = (P, Q, tope = 0, igual = false) => { const W = igual ? 6 : 12, n = P.length / 2, N = igual ? n / 2 + 1 : n, a = aLinea(P, Q, W, tope, N); return tope && a > tope ? a : Math.max(a, aLinea(Q, P, W, tope, N)); };

/* el error que se dice en la guía: con más secciones que para decidir */
const mide = (sec, nudos, q, sim) => { if (q.lija) return q; const A = sec(q.a), B = sec(q.b), en = nudos.filter((s) => s > q.a + 0.05 && s < q.b - 0.05); for (let k = 1; k < 14; k++) en.push(lerp(q.a, q.b, k / 14)); let e = q.err; for (const s of en) e = Math.max(e, distancia(sec(s), mezcla(A, B, (s - q.a) / (q.b - q.a)), 0, sim)); return { ...q, err: e }; };
/* Reparte [a, b] en tramos rectos: los menos posibles y, con los mismos, el de menor error. sec(s) = contorno en s.
   Un extremo demasiado redondo para un hilo sale como taco (lija: true), que se corta grande y se lija. → [{a, b, err, lija?: 'a'|'b'}] */
const reparte = (sec, a, b, nudos, tol, puedeA, puedeB, sim = false, todo = b - a) => parte(sec, a, b, nudos, tol, puedeA, puedeB, sim, 0.35 * todo).map((q) => mide(sec, nudos, q, sim));
function parte(sec, a, b, nudos, tol, puedeA, puedeB, sim, taco) {      // taco: lo más largo que puede ser lo que se lija
  const memo = new Map(), S = (s) => { const k = Math.round(s * 1e4); if (!memo.has(k)) memo.set(k, sec(s)); return memo.get(k); }, T = b - a, G = Math.max(1, T / 150);
  const KN = [...new Set(nudos)].filter((s) => s > a + 0.05 && s < b - 0.05).sort((p, q) => p - q);
  const err = (p, q, corta = true) => {
    const P = S(p), Q = S(q), en = KN.filter((s) => s > p + 1e-6 && s < q - 1e-6), m = Math.max(3, Math.min(9, Math.ceil((q - p) / 25))); for (let k = 1; k < m; k++) { const s = Math.round((p + (q - p) * k / m) / G) * G; if (s > p + 0.01 && s < q - 0.01) en.push(s); }      // (en una rejilla: así casi todas las secciones ya están hechas)
    if (!en.length) en.push((p + q) / 2);
    let e = 0; for (const s of en) { e = Math.max(e, distancia(S(s), mezcla(P, Q, (s - p) / (q - p)), corta ? tol : 0, sim)); if (corta && e > tol) return e; } return e;
  };
  const igual = Math.ceil(T / LMAX - 1e-9);
  if (T < LMIN) return puedeA || puedeB ? [{ a, b, err: 0, lija: puedeB ? 'b' : 'a' }] : [{ a, b, err: err(a, b, false) }];
  { const L = Array.from({ length: igual }, (_, k) => ({ a: a + T * k / igual, b: a + T * (k + 1) / igual })); if (L.every((q) => (q.err = err(q.a, q.b)) <= tol)) return L; }
  const C = [a, b, ...KN]; for (let k = 1; k < 36; k++) C.push(a + T * k / 36);
  for (let h = LMIN; h < T / 4; h *= 1.22) C.push(a + h, b - h);
  C.sort((p, q) => p - q); const X = C.filter((s, i) => !i || s - C[i - 1] > 0.4 || KN.includes(s)), n = X.length - 1; X[n] = b;
  // camino más barato: [coste, suma de errores²]. Un taco cuesta más que un tramo: sólo sale cuando ahorra varios
  const best = X.map(() => null), pon = (j, c, e, q) => { const v = best[j]; if (!v || c < v.c - 1e-9 || c < v.c + 1e-9 && e < v.e) best[j] = { c, e, q }; };
  best[0] = { c: 0, e: 0, q: null };
  if (puedeA) for (let j = 1; j < n && X[j] - a <= taco; j++) pon(j, 2 + (X[j] - a) / 40, 0, { i: 0, lija: 'a' });
  for (let i = 0; i < n; i++) {
    if (!best[i]) continue; let fallos = 0;
    for (let j = i + 1; j <= n && fallos < 3; j++) {
      const L = X[j] - X[i]; if (L < LMIN) continue; if (L > LMAX + 1e-6) break;
      const e = err(X[i], X[j]); if (e > tol) { fallos++; continue; } pon(j, best[i].c + 1, best[i].e + e * e, { i, err: e });
    }
    if (puedeB && b - X[i] <= taco) pon(n, best[i].c + 2 + (b - X[i]) / 40, best[i].e, { i, lija: 'b' });
  }
  if (!best[n]) {                                  // ni así: tramos cortos con el error que tengan, y se dice; si es de más de 3 mm, no sale nada
    const k = Math.max(igual, Math.floor(T / 25)), L = Array.from({ length: k }, (_, q) => { const p = a + T * q / k, r = a + T * (q + 1) / k; return { a: p, b: r, err: err(p, r, false) }; }); if (L.some((q) => q.err > 3)) throw new Error('esta forma no se deja cortar en tramos rectos'); return L;
  }
  const out = []; for (let j = n; j > 0;) { const q = best[j].q; out.unshift({ a: X[q.i], b: X[j], err: q.err || 0, ...(q.lija ? { lija: q.lija } : {}) }); j = q.i; } return out;
}
/* ¿cuánto se sale P del contorno Q? */
function asoma(P, Q) {
  const n = Q.length / 2, fuera = [];
  for (let i = 0; i < P.length; i += 2) { const x = P[i], y = P[i + 1]; let c = false; for (let j = 0, k = n - 1; j < n; k = j++) { const yj = Q[2 * j + 1], yk = Q[2 * k + 1]; if ((yj > y) !== (yk > y) && x < (Q[2 * k] - Q[2 * j]) * (y - yj) / (yk - yj) + Q[2 * j]) c = !c; } if (!c) fuera.push(x, y); }
  return fuera.length ? aLinea(Float64Array.from(fuera), Q, n, 0) : 0;
}
/* Taco: la cara buena tal cual y la otra agrandada lo justo para que el tramo entero quepa dentro, con M mm de más */
function taco(sec, a, b, lado) {
  let mejor = null; for (const M of [0.6, 1.2, 2, 3, 5]) { const T = taco1(sec, a, b, lado, M); let w = 0; for (let k = 1; k <= 20; k++) w = Math.max(w, asoma(sec(lerp(a, b, k / 20)), mezcla(...T, k / 20))); if (!mejor || w < mejor.w) mejor = { w, T }; if (w < 0.05) break; }
  if (mejor.w > 0.2) throw new Error('un taco no cubre su pieza'); return mejor.T;
}
function taco1(sec, a, b, lado, M) {
  const L = b - a, buena = lado === 'b' ? sec(a) : sec(b), caja = (P) => { let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9; for (let i = 0; i < P.length; i += 2) { x0 = Math.min(x0, P[i]); x1 = Math.max(x1, P[i]); y0 = Math.min(y0, P[i + 1]); y1 = Math.max(y1, P[i + 1]); } return [x0, x1, y0, y1]; }, c = caja(buena), D = c.map((_, k) => (k & 1 ? -Infinity : Infinity));
  for (let k = 1; k <= 24; k++) { const v = k / 24, q = caja(sec(lado === 'b' ? a + L * v : b - L * v)); for (let j = 0; j < 4; j++) { const w = (q[j] - (1 - v) * c[j]) / v; D[j] = j & 1 ? Math.max(D[j], w) : Math.min(D[j], w); } }
  for (let j = 0; j < 4; j++) D[j] = j & 1 ? Math.max(D[j], lerp(c[j - 1], c[j], 0.8)) + M : Math.min(D[j], lerp(c[j], c[j + 1], 0.2)) - M;
  const otra = Float64Array.from(buena, (v, i) => { const j = i & 1 ? 2 : 0; return lerp(D[j], D[j + 1], (v - c[j]) / Math.max(c[j + 1] - c[j], 1e-9)); });
  return lado === 'b' ? [buena, otra] : [otra, buena];
}

// ------------------------------------------------------------------ agujeros de los tubos en los tramos
/* tubo del avión → sus rectas en el marco de corte de P: {A, B: [x, u, v]…, t} con v creciente */
function rectas(mundo, tubos) {
  const o = mundo(0, 0, 0), e = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((q) => mundo(...q).map((v, k) => v - o[k])), loc = (p) => e.map((x) => x.reduce((s, v, k) => s + v * (p[k] - o[k]), 0)), out = [];
  for (const T of tubos) for (let i = 0; i < T.P.length - 1; i++) { let A = loc(T.P[i]), B = loc(T.P[i + 1]), ja = i > 0, jb = i < T.P.length - 2; if (A[2] > B[2]) { [A, B] = [B, A]; [ja, jb] = [jb, ja]; } const l = Math.hypot(B[0] - A[0], B[1] - A[1], B[2] - A[2]); if (B[2] - A[2] < 0.3 * l) continue; out.push({ T, r: T.r, d: T.d, alto: T.alto, A, B, ja, jb, t: A.map((v, k) => (B[k] - v) / l) }); }
  return out;
}
const enRecta = (h, v) => { const u = (v - h.A[2]) / (h.B[2] - h.A[2]); return [h.A[0] + (h.B[0] - h.A[0]) * u, h.A[1] + (h.B[1] - h.A[1]) * u]; };
/* Reparte y agujerea. haz(cortes) → tramos con esos cortes obligados; sec(q)(v): contorno de verdad. Cada tubo que pasa por un tramo lo cruza entero (un hilo no deja agujeros ciegos);
   donde seguir de largo se saldría de la espuma o tocaría otro tubo, se corta ahí y se vuelve a repartir */
function conTubos(haz, sec, H, v0, v1) {
  const J = 3, no = [], prueba = (C) => { try { return haz(C.slice().sort((a, b) => a - b)); } catch (e) { return null; } }; let cortes = [], T = haz([]); const hs = H.map((h) => ({ ...h, a: h.A[2] < v0 + J ? -Infinity : h.A[2], b: h.B[2] > v1 - J ? Infinity : h.B[2] })).filter((h) => h.b > v0 + J && h.a < v1 - J).sort((p, q) => q.B[2] - q.A[2] - p.B[2] + p.A[2]);
  for (let vuelta = 0; ; vuelta++) {
    const out = []; let otra = false; for (const h of hs) h.mal = 0;
    vueltas: for (const q of T) {
      const si = [], toca = (h, v) => hs.some((o) => o !== h && (si.includes(o) || v > o.a && v < o.b) && Math.abs(enRecta(o, v)[0] - enRecta(h, v)[0]) < o.r + h.r + 0.8), ok = (h, a, b) => [0, 0.25, 0.5, 0.75, 1].every((k) => { const v = lerp(a, b, k); return cabe(sec(q)(v), h, enRecta(h, v)) && !toca(h, v); });
      for (const h of hs) {
        const a = Math.max(q.a, h.a), b = Math.min(q.b, h.b); if (b - a < J) continue; const ta = a > q.a + 1e-6, tb = b < q.b - 1e-6;
        if (!ok(h, a, b)) { h.mal += b - a; continue; }
        if ((!ta || !h.ja && ok(h, q.a, a)) && (!tb || !h.jb && ok(h, b, q.b))) { si.push(h); continue; }
        for (const c of [ta && a, tb && b]) if (c !== false && vuelta < 16) for (const w of [c, tb && c === b ? Math.min(c, q.b - LMIN) : Math.max(c, q.a + LMIN)]) if (w - q.a >= LMIN - 1e-6 && q.b - w >= LMIN - 1e-6 && Math.abs(w - c) < LMIN  && ![...cortes, ...no].some((x) => Math.abs(x - w) < 1)) {      // vale la pena si no deshace el reparto (una punta muy redonda no admite un tramo recto hasta el final del tubo)
          const N = prueba([...cortes, w]); if (N && N.length <= T.length + 2) { cortes = [...cortes, w]; T = N; otra = true; break vueltas; } no.push(w);
        }
        h.mal += b - a;
      }
      out.push(si.length ? { ...q, H: si } : q);
    }
    if (otra) continue; for (const h of hs) h.T.mano = Math.max(h.T.mano || 0, h.mal), h.T.falta = h.T.falta || h.mal > 0.5 * (Math.min(h.b, v1) - Math.max(h.a, v0)); return out;
  }
}
const aTrozos = (a, b, cortes, fn) => { const L = [a, ...cortes, b]; return L.slice(1).flatMap((v, i) => fn(L[i], v, i === 0, i === L.length - 2)); };
/* contornos de un tramo con sus agujeros, y lo que la piel se aparta por recolocar las rectas */
function conRanuras(q, A, B, sec) {
  if (!q.H) return { A, B, H: [], err: 0 }; const M = q.H.map((h) => ({ h, r: h.r, d: h.d, alto: h.alto, t: h.t, a: enRecta(h, q.a), b: enRecta(h, q.b) })); let R = ranuras(A, B, M), H = M;
  if (!R) { H = []; for (const m of M) { const Q = ranuras(A, B, [...H, m]); if (Q) { H.push(m); R = Q; } else m.h.T.falta = true; } } if (!R) return { A, B, H: [], err: 0 };
  let err = 0; if (!q.lija) for (let k = 1; k < 8; k++) { const S = sec(lerp(q.a, q.b, k / 8)), Q = mezcla(R[0], R[1], k / 8), F = []; for (let i = 0; i < S.length; i += 2) if (!H.some((m) => Math.abs(S[i] - lerp(m.a[0], m.b[0], k / 8)) < ranura(m.d) + m.r * (m.alto ? 1 : 0) && S[i + 1] < lerp(m.a[1], m.b[1], k / 8))) F.push(S[i], S[i + 1]); err = Math.max(err, aLinea(Float64Array.from(F), Q, Q.length / 2, 0)); }
  for (const m of H) m.h.T.va = true; return { A: R[0], B: R[1], H, err };
}

// ------------------------------------------------------------------ pieza, malla y STL
const area = (P) => { let s = 0; for (let i = 0, n = P.length / 2; i < n; i++) { const j = (i + 1) % n; s += P[2 * i] * P[2 * j + 1] - P[2 * j] * P[2 * i + 1]; } return s / 2; };
/* triángulos [a, b, c] de dos contornos iguales de n puntos (0..n-1 abajo, n..2n-1 arriba): costados y tapas en tiras entre las dos cadenas */
function caras(n, recto0) {
  const T = [], m = n / 2, tapa = (o, inv) => {
    const t = (a, b, c) => T.push(inv ? [o + c, o + b, o + a] : [o + a, o + b, o + c]); let i0 = 1, i1 = m - 1;
    if (recto0) { t(0, 1, 2); t(0, 2, n - 2); t(0, n - 2, n - 1); i0 = 2; } else t(0, 1, n - 1);      // fondo plano: el primer punto está en medio de un lado recto
    for (let i = i0; i < i1; i++) { t(i, i + 1, n - i - 1); t(i, n - i - 1, n - i); } if (i1 >= i0) t(m - 1, m, m + 1);
  };
  for (let i = 0; i < n; i++) { const j = (i + 1) % n; T.push([i, j, n + j], [i, n + j, n + i]); }
  tapa(0, true); tapa(n, false); return T;
}
/* las mismas caras, con agujeros: las tapas no van en tiras */
function carasCon(a, b) {
  const n = a.length, T = []; for (let i = 0; i < n; i++) { const j = (i + 1) % n; T.push([i, j, n + j], [i, n + j, n + i]); } const I = a.map((_, i) => i), p = orejas(a, I), q = orejas(b, I); if (!p || !q) throw new Error('una cara con agujeros no se deja cerrar');
  for (const t of p) T.push([t[2], t[1], t[0]]); for (const t of q) T.push(t.map((i) => i + n)); return T;
}
/* A, B: contornos en el marco del tramo; L: largo; W(x, y, s) → punto del avión (con s desde el principio del tramo); espejo: el STL lleva la X al revés */
function pieza(o, A, B, L, W, sec = null) {
  const n = A.length / 2; let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const P of [A, B]) for (let i = 0; i < n; i++) { x0 = Math.min(x0, P[2 * i]); x1 = Math.max(x1, P[2 * i]); y0 = Math.min(y0, P[2 * i + 1]); y1 = Math.max(y1, P[2 * i + 1]); }
  // ¿el marco (x, y, s) es de mano derecha en el avión? Si no, X al revés: la pieza es la misma, mirada desde el otro lado
  const p0 = W(0, 0, 0), eje = (q) => q.map((v, k) => v - p0[k]), ex = eje(W(1, 0, 0)), ey = eje(W(0, 1, 0)), ez = eje(W(0, 0, 1)), det = ex[0] * (ey[1] * ez[2] - ey[2] * ez[1]) - ex[1] * (ey[0] * ez[2] - ey[2] * ez[0]) + ex[2] * (ey[0] * ez[1] - ey[1] * ez[0]), inv = det < 0;
  const f = Math.fround, U = (P) => Array.from({ length: n }, (_, i) => [f(inv ? x1 - P[2 * i] : P[2 * i] - x0), f(P[2 * i + 1] - y0)]), a = U(A), b = U(B), l = f(L);
  const M = [inv ? ex.map((v) => -v) : ex, ey, ez, W(inv ? x1 : x0, y0, 0)];
  const tri = () => { const V = [...a.map((p) => [p[0], p[1], 0]), ...b.map((p) => [p[0], p[1], l])], T = o.hoyos && o.hoyos.length ? carasCon(a, b) : caras(n, [a, b].some((P) => Math.abs((P[1][0] - P[0][0]) * (P[n - 1][1] - P[0][1]) - (P[1][1] - P[0][1]) * (P[n - 1][0] - P[0][0])) < 1e-4)); let v6 = 0; for (const [i, j, k] of T) { const p = V[i], q = V[j], r = V[k]; v6 += p[0] * (q[1] * r[2] - q[2] * r[1]) - p[1] * (q[0] * r[2] - q[2] * r[0]) + p[2] * (q[0] * r[1] - q[1] * r[0]); } if (v6 < 0) for (const t of T) t.reverse(); return { V, T, vol: Math.abs(v6) / 6 }; };
  const P = { ...o, hoyos: (o.hoyos || []).map((m) => ({ d: m.d, r: m.r, alto: m.alto || 0, w: m.alto ? 2 * m.r : ranura(m.d), a: [inv ? x1 - m.a[0] : m.a[0] - x0, m.a[1] - y0], b: [inv ? x1 - m.b[0] : m.b[0] - x0, m.b[1] - y0] })), L, caja: [f(x1 - x0), f(y1 - y0), l], A: a, B: b, M, inv, vol: tri().vol, bis: o.bis || {}, eje4: !encoge(a, b), par: confunde(a, b, l) };
  // para lijar un taco: su contorno de planta (X, Z) y de lado (Y, Z), en las mismas coordenadas que el STL
  if (o.lija && sec) { const C = Array.from({ length: 41 }, (_, k) => { const S = sec(L * k / 40), q = [1e9, -1e9, 1e9, -1e9]; for (let i = 0; i < S.length; i += 2) { const x = inv ? x1 - S[i] : S[i] - x0, y = S[i + 1] - y0; q[0] = Math.min(q[0], x); q[1] = Math.max(q[1], x); q[2] = Math.min(q[2], y); q[3] = Math.max(q[3], y); } return [L * k / 40, q]; }), vuelta = (j) => [...C.map(([z, q]) => [q[j], z]), ...C.slice().reverse().map(([z, q]) => [q[j + 1], z])]; P.planta = vuelta(0); P.perfil = vuelta(2); }
  P.stl = () => { const { V, T } = tri(), bf = new ArrayBuffer(84 + 50 * T.length), dv = new DataView(bf); new Uint8Array(bf).set(new TextEncoder().encode('RC Plane Workshop - mm').slice(0, 79)); dv.setUint32(80, T.length, true);
    T.forEach((t, k) => { const [p, q, r] = t.map((i) => V[i]), u = q.map((v, j) => v - p[j]), w = r.map((v, j) => v - p[j]), N = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], h = Math.hypot(...N) || 1; [...N.map((v) => v / h), ...p, ...q, ...r].forEach((v, j) => dv.setFloat32(84 + 50 * k + 4 * j, v, true)); });
    return new Uint8Array(bf); };
  revisa(P); return P;
}
/* ¿la punta es la raíz encogida (y corrida)? Entonces todas las rectas pasan por un punto y vale una máquina de pivote fijo */
function encoge(a, b) {
  const lim = (P) => P.reduce((q, p) => [Math.min(q[0], p[0]), Math.max(q[1], p[0]), Math.min(q[2], p[1]), Math.max(q[3], p[1])], [1e9, -1e9, 1e9, -1e9]), p = lim(a), q = lim(b), k = (q[1] - q[0]) / (p[1] - p[0]); if (!(k < 0.97)) return false;
  const cx = (q[0] + q[1]) / 2 - k * (p[0] + p[1]) / 2, cy = (q[2] + q[3]) / 2 - k * (p[2] + p[3]) / 2; return a.every((v, i) => Math.hypot(v[0] * k + cx - b[i][0], v[1] * k + cy - b[i][1]) < 0.3);
}
/* Wirepath corta entre las dos caras planas y paralelas MÁS SEPARADAS que encuentra. En un tramo corto y casi recto, dos costados pueden estar más lejos que las caras del corte:
   entonces hay que decirle cuáles son (en la guía). Comprobado con él el 27 dic 2026 */
function confunde(a, b, L) {
  const n = a.length, F = []; for (let i = 0; i < n; i++) { const p = a[i], q = a[(i + 1) % n], r = b[i], ux = q[0] - p[0], uy = q[1] - p[1], vx = r[0] - p[0], vy = r[1] - p[1], N = [uy * L, -ux * L, ux * vy - uy * vx], h = Math.hypot(...N); if (h > 5) F.push([N[0] / h, N[1] / h, N[2] / h, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2]); }
  return F.some((f, i) => F.some((g, j) => j > i && f[0] * g[0] + f[1] * g[1] + f[2] * g[2] < -0.999 && Math.abs((g[3] - f[3]) * f[0] + (g[4] - f[4]) * f[1]) > L));
}
function revisa(P) {                               // nunca un archivo malo: si algo no cuadra, se dice y no sale nada
  const mal = (t) => { throw new Error(`${P.id}: ${t}`); };
  if (!(P.L > 1) || P.caja.some((v) => !(v > 0.2 && v < 5000))) mal('medidas imposibles');
  for (const Q of [P.A, P.B]) { const n = Q.length; if (Q.some((p) => !Number.isFinite(p[0] + p[1]))) mal('puntos sin valor'); if (new Set(Q.map((p) => `${p[0]},${p[1]}`)).size !== n) mal('puntos repetidos');
    if (area(Float64Array.from(Q.flat())) === 0) mal('cara sin área'); }
  if (!(P.vol > 1)) mal('sin volumen');
}

// ------------------------------------------------------------------ alas, colas y derivas
const curva = (g, i) => g.r.up[i] + (g.t ? (g.t.up[i] - g.r.up[i]) * g.k : 0), curvb = (g, i) => g.r.lo[i] + (g.t ? (g.t.lo[i] - g.r.lo[i]) * g.k : 0);
/* La superficie entre dos quiebros de diedro, en su marco plano, vista por planos perpendiculares a su propio eje. Fuera de [ya, yb] sigue recta: las juntas en ángulo piden ese pico */
function panel(d, kind, S, getAf, ya, yb) {
  const s = d[kind], r = getAf(s.airfoil), t = s.tip_airfoil && s.tip_airfoil !== s.airfoil ? getAf(s.tip_airfoil) : null, L = S.L, V = S.vertical, dentro = Math.min(3, (yb - ya) / 4);
  const z = (y) => (V ? 0 : baseZ(S, y)), base = (y) => { const q = y / L; return [chordAt(S, q), xleAt(S, q), z(y)]; }, B0 = base(ya), B1 = base(yb), I0 = base(ya + dentro), I1 = base(yb - dentro);
  const en = (y) => (y < ya ? B0.map((v, k) => v + (I0[k] - v) * (y - ya) / dentro) : y > yb ? B1.map((v, k) => v + (v - I1[k]) * (y - yb) / dentro) : base(y));
  const del = V ? 0 : Math.atan2(B1[2] - B0[2], yb - ya), cd = Math.cos(del), sd = Math.sin(del), xs = r.xs, m = xs.length - 1, n = 2 * m;
  const punto = (i, y) => {                        // punto i del contorno (0 = borde de fuga, m = borde de ataque) en la estación y → [x, z]
    const [c, xl, zb] = en(y), q = i <= m ? m - i : i - m, g = { r, t, k: clamp(y / L, 0, 1) }; let za = i <= m ? curva(g, q) : curvb(g, q);
    if (q > 0 && q < m) { const h = (curva(g, q) - curvb(g, q)) * c; if (h < FINO) za += (i <= m ? 1 : -1) * (FINO - h) / 2 / c; }
    const th = S.twist * y / L * D2R, xc = (xs[q] - 0.25) * c, zc = za * c; return [xl + 0.25 * c + xc * Math.cos(th) + zc * Math.sin(th), zb - xc * Math.sin(th) + zc * Math.cos(th)];
  };
  const sec = (v) => {
    const P = new Float64Array(2 * n), y0 = ya + v * cd;
    for (let i = 0; i < n; i++) { let y = y0, p = punto(i, y); if (sd) for (let k = 0; k < 4; k++) { y += (v - ((y - ya) * cd + (p[1] - B0[2]) * sd)) * cd; p = punto(i, y); } P[2 * i] = p[0]; P[2 * i + 1] = V ? p[1] : -(y - ya) * sd + (p[1] - B0[2]) * cd; }
    return P;
  };
  const llano = (x, u, v) => (V ? [x, u, S.z + ya + v] : [x, ya + v * cd - u * sd, B0[2] + v * sd + u * cd]);
  const anillo = (y) => Array.from({ length: n }, (_, i) => { const [x, u] = punto(i, y); return V ? (S.simple ? [x, u, S.z + y] : toWorld(S, x, u, S.z + y)) : S.simple ? [x, y, u] : toWorld(S, x, y, u); });
  return { anillo, sec, del, largo: (yb - ya) / cd, dev: (y) => (y - ya) / cd, llano, mundo: (x, u, v) => (S.simple ? llano(x, u, v) : toWorld(S, ...llano(x, u, v))) };
}
/* La junta de la cara s0 con un plano (n·p = c): cuánto se aparta el plano de la cara en cada punto del contorno → [mín, máx] y cuántos grados */
function junta(P, s0, plano) {
  const f = (x, u) => { const a = plano(P.mundo(x, u, s0)), b = plano(P.mundo(x, u, s0 + 1)); return a / (a - b); }, R = P.sec(s0); let lo = 0, hi = 0;
  for (let i = 0; i < R.length; i += 2) { const v = f(R[i], R[i + 1]); lo = Math.min(lo, v); hi = Math.max(hi, v); }
  return { lo, hi, deg: Math.atan(f(0, 1) - f(0, 0)) / D2R, sesgo: Math.atan(f(1, 0) - f(0, 0)) / D2R };
}
/* EL AVIÓN ENTERO, para verlo o para otro programa: cada parte de una pieza, en su sitio, con la forma de verdad (sin partir, sin tacos). anillos = contornos iguales de n puntos en el avión */
let ENTERAS = null, TUBOS = [];
function entera(zona, lado, anillos, huecos = [], dos = null) {      // huecos: [{R: [anillo…] del principio al final, abre0, abre1}]; dos(p): el plano de las tapas
  if (!ENTERAS) return; const n = anillos[0].length, R = anillos.length, V = anillos.flat(), cien = V.map((p) => p.map(Math.fround)), T = [];
  for (let k = 0; k < R - 1; k++) for (let i = 0; i < n; i++) { const j = (i + 1) % n, a = k * n; T.push([a + i, a + j, a + n + j], [a + i, a + n + j, a + n + i]); }
  const [a, b, c] = [anillos[0][0], anillos[0][1], anillos[0][n - 1]], u = b.map((v, k) => v - a[k]), w = c.map((v, k) => v - a[k]), recto = Math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]) < 1e-4, C = caras(n, recto).slice(2 * n);
  const HH = []; for (const { R: Q, abre0, abre1 } of huecos) {      // paredes mirando hacia dentro y fondo donde no sale a la cara
    const m = Q[0].length, o = V.length; for (const P of Q) for (const p of P) { V.push(p); cien.push(p.map(Math.fround)); }
    for (let k = 0; k < Q.length - 1; k++) for (let i = 0; i < m; i++) { const j = (i + 1) % m, a = o + k * m; T.push([a + m + j, a + j, a + i], [a + m + i, a + m + j, a + i]); }
    const fondo = (P, b, inv) => { const c = V.length, g = [0, 1, 2].map((k) => P.reduce((s, p) => s + p[k], 0) / m); V.push(g); cien.push(g.map(Math.fround)); for (let i = 0; i < m; i++) { const j = (i + 1) % m; T.push(inv ? [c, b + j, b + i] : [c, b + i, b + j]); } }; if (!abre0) fondo(Q[0], o, false); if (!abre1) fondo(Q[Q.length - 1], o + (Q.length - 1) * m, true);
    HH.push({ a: abre0 ? Array.from({ length: m }, (_, i) => o + i) : null, b: abre1 ? Array.from({ length: m }, (_, i) => o + (Q.length - 1) * m + i) : null });
  }
  const tapa = (o, L, inv) => { const D = cien.map(dos), Q = tapaCon(D, Array.from({ length: n }, (_, i) => o + i), L); if (!Q) throw new Error(`${zona}: una cara con agujeros no se deja cerrar`); for (const t of Q) T.push(inv ? [t[2], t[1], t[0]] : t); }, h0 = HH.map((h) => h.a).filter(Boolean), h1 = HH.map((h) => h.b).filter(Boolean);
  for (const t of C) { const fin = t[0] >= n; if (fin ? h1.length : h0.length) continue; T.push(t.map((i) => (i < n ? i : i + (R - 2) * n))); } if (h0.length) tapa(0, h0, true); if (h1.length) tapa((R - 1) * n, h1, false);
  let v6 = 0; for (const [i, j, k] of T) { const p = cien[i], q = cien[j], z = cien[k]; v6 += p[0] * (q[1] * z[2] - q[2] * z[1]) - p[1] * (q[0] * z[2] - q[2] * z[0]) + p[2] * (q[0] * z[1] - q[1] * z[0]); } if (v6 < 0) for (const t of T) t.reverse();
  if (!(Math.abs(v6) > 6) || cien.some((p) => p.some((v) => !Number.isFinite(v)))) throw new Error(`${zona}: modelo entero sin volumen`); ENTERAS.push({ zona, lado, V: cien, T, vol: Math.abs(v6) / 6 });
}
/* agujeros del modelo entero: anillos del tubo en planos paralelos a la cara (origen o, ejes x, y, normal n), abiertos donde llegan a ella. an0 / an1: contorno de la primera y la última cara */
function huecosDe(tubos, o, ex, ey, n, largo, an0, an1) {
  const D = (a, b) => a.reduce((s, v, k) => s + v * b[k], 0), loc = (p) => { const q = p.map((v, k) => v - o[k]); return [D(q, ex), D(q, ey), D(q, n)]; }, mu = (x, y, v) => o.map((c, k) => c + x * ex[k] + y * ey[k] + v * n[k]), P2 = (R) => Float64Array.from(R.flatMap((p) => loc(p).slice(0, 2))), F0 = P2(an0), F1 = P2(an1), out = [];
  for (const T of tubos) {
    let Q = T.P.map(loc); if (Q[0][2] > Q[Q.length - 1][2]) Q.reverse(); const dir = (i) => { const a = Q[Math.max(0, i)], b = Q[Math.min(Q.length - 1, i + 1)], l = Math.hypot(...a.map((v, k) => b[k] - v)); return a.map((v, k) => (b[k] - v) / l); }, m = Q.length - 1; if (Q.some((q, i) => i && !(q[2] - Q[i - 1][2] > 1))) continue;
    const corre = (i, t, v) => { const q = Q[i], k = (v - q[2]) / t[2]; return [q[0] + t[0] * k, q[1] + t[1] * k, v]; }, t0 = dir(0), t1 = dir(m - 1), R = [];
    let abre0 = Q[0][2] < 3, abre1 = Q[m][2] > largo - 3; const f0 = corre(0, t0, 0), f1 = corre(m, t1, largo); if (abre0 && !cabe(F0, { ...T, t: t0 }, f0)) abre0 = false; if (abre1 && !cabe(F1, { ...T, t: t1 }, f1)) abre1 = false;
    const q0 = abre0 ? f0 : corre(0, t0, Math.max(Q[0][2], 1)), q1 = abre1 ? f1 : corre(m, t1, Math.min(Q[m][2], largo - 1)); Q = [q0, ...Q.slice(1, -1), q1]; if (!(q1[2] - q0[2] > 2)) continue;
    { const Z = []; Q.forEach((q, i) => { if (i === 0) Z.push([q, t0]); else if (i === m) Z.push([q, t1]); else { const p = dir(i - 1), n = dir(i), g = Math.min(2, (q[2] - Q[i - 1][2]) / 3, (Q[i + 1][2] - q[2]) / 3); Z.push([corre(i, p, q[2] - g), p], [corre(i, n, q[2] + g), n]); } }); Q = Z; }      // (en un quiebro, cada recta llega con su propio giro)
    Q.forEach(([q, t]) => { const l = Math.hypot(...t), u = t.map((v) => v / l), N = 24; R.push(T.alto ? [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => mu(q[0] + a * T.r, q[1] + b * T.alto / 2, q[2])) : Array.from({ length: N }, (_, k) => { const e = borde(u, T.r, 2 * Math.PI * k / N); return mu(q[0] + e[0], q[1] + e[1], q[2]); })); });
    out.push({ R, abre0, abre1 });
  }
  return out;
}
/* → STL binario de una o varias partes, cada una cerrada */
export function stlDe(L) {
  const N = L.reduce((a, q) => a + q.T.length, 0), bf = new ArrayBuffer(84 + 50 * N), dv = new DataView(bf); new Uint8Array(bf).set(new TextEncoder().encode('RC Plane Workshop - mm').slice(0, 79)); dv.setUint32(80, N, true); let o = 84;
  for (const { V, T } of L) for (const t of T) { const [p, q, r] = t.map((i) => V[i]), u = q.map((v, j) => v - p[j]), w = r.map((v, j) => v - p[j]), M = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], h = Math.hypot(...M) || 1; for (const v of [M[0] / h, M[1] / h, M[2] / h, ...p, ...q, ...r]) { dv.setFloat32(o, v, true); o += 4; } o += 2; }
  return new Uint8Array(bf);
}
const coseno = (a, b, n) => Array.from({ length: n + 1 }, (_, k) => a + (b - a) * (1 - Math.cos(Math.PI * k / n)) / 2);
function superficie(d, kind, getAf) {
  const S = surf(d, kind), L = S.L, N = S.nodes, ys = N ? N.map((q) => q.y) : S.kink ? [0, S.kink.t * L, L] : [0, L], cortes = [0], out = [], two = !S.vertical || twinFins(d), tubos = tubosDe(d, getAf, kind); TUBOS.push(...tubos.map((T) => Object.assign(T, { zona: kind })));
  if (N) for (let i = 1; i < N.length - 1; i++) if (Math.abs(N[i].dih - N[i - 1].dih) >= 1 - 1e-9) cortes.push(N[i].y); cortes.push(L);
  const Y = (y) => (q) => { let p = q; if (!S.simple) { p = plano(S, q); } return p[1] - y; }, piezas = [];
  for (let k = 0; k < cortes.length - 1; k++) {
    const ya = cortes[k], yb = cortes[k + 1], P = panel(d, kind, S, getAf, ya, yb), ult = k === cortes.length - 2, nada = { lo: 0, hi: 0, deg: 0, sesgo: 0 };
    let ja = S.vertical ? nada : junta(P, 0, k === 0 && S.roll ? (p) => p[1] : Y(ya)), jb = S.vertical ? nada : junta(P, P.largo, Y(yb));
    const hace = (j) => j.hi - j.lo > 0.4; if (!hace(ja)) ja = nada; const corto = ult && (jb.hi - jb.lo <= 1.2 || tipOf(d[kind]) !== 'square' || shapeOf(d[kind]) === 'elliptic'), cola = corto ? Math.max(jb.hi, -jb.lo) : 0; if (corto || !hace(jb)) jb = nada;      // (la cara de la punta va suelta: un bisel de 1 mm, o en una punta redonda, no merece lijarse; se cuenta en el error)
    const a = ja.lo, b = P.largo + jb.hi, memo = new Map(), T = conTubos((C) => aTrozos(a, b, C, (p, q, _, fin) => { const k = `${p}|${q}`; if (!memo.has(k)) memo.set(k, escalera(TOL.ala, (mm) => reparte(P.sec, p, q, ys.map(P.dev), mm, false, fin && ult && jb === nada, false, b - a))); return memo.get(k); }), () => P.sec, rectas(P.mundo, tubos), k ? 0 : Math.max(a, 0), k < cortes.length - 2 ? P.largo : b);
    T.forEach((q, i) => piezas.push({ P, ...q, cola: ult && i === T.length - 1 ? cola : 0, bis: { ...(i === 0 && ja !== nada ? { a: ja } : {}), ...(i === T.length - 1 && jb !== nada ? { b: jb } : {}) }, y: [ya + q.a * Math.cos(P.del), ya + q.b * Math.cos(P.del)], une: k > 0 && i === 0 ? ja.deg : null }));
  }
  { const redonda = shapeOf(d[kind]) === 'elliptic' || tipOf(d[kind]) !== 'square', E = [...new Set([...ys, ...(redonda ? coseno(0, L, 60).map((y) => 0.5 * y + 0.5 * L * Math.sin(Math.PI / 2 * y / L)) : coseno(0, L, 12))].map((y) => Math.round(y * 1e3) / 1e3))].sort((a, b) => a - b).filter((y, i, Q) => !i || y - Q[i - 1] > 0.05), P0 = panel(d, kind, S, getAf, 0, L);
    const W0 = (x, y, z) => (S.simple ? [x, y, z] : toWorld(S, x, y, z)), O = S.vertical ? W0(0, 0, S.z) : W0(0, 0, 0), eje = (q) => q.map((v, k) => v - O[k]), ex = eje(S.vertical ? W0(1, 0, S.z) : W0(1, 0, 0)), ey = eje(S.vertical ? W0(0, 1, S.z) : W0(0, 0, 1)), en = eje(S.vertical ? W0(0, 0, S.z + 1) : W0(0, 1, 0)), AN = E.map((y) => P0.anillo(y)), HU = huecosDe(tubos, O, ex, ey, en, L, AN[0], AN[AN.length - 1]), dosD = (p) => [ex[0] * p[0] + ex[1] * p[1] + ex[2] * p[2], ey[0] * p[0] + ey[1] * p[1] + ey[2] * p[2]];
    for (const lado of two ? ['R', 'L'] : ['']) { const m = ([x, v, z]) => [x, lado === 'L' ? -v : v, z]; entera(kind, lado, AN.map((A) => A.map(m)), HU.map((h) => ({ ...h, R: h.R.map((A) => A.map(m)) })), (p) => dosD(m(p))); } }
  for (const lado of two ? ['R', 'L'] : ['']) piezas.forEach((q, i) => {
    const { A, B, H, err: eh } = (q.K = q.K || conRanuras(q, ...(q.lija ? taco(q.P.sec, q.a, q.b, q.lija) : [q.P.sec(q.a), q.P.sec(q.b)]), q.P.sec)), sg = lado === 'L' ? -1 : 1, W = (x, u, v) => { const p = q.P.mundo(x, u, q.a + v); return [p[0], sg * p[1], p[2]]; }, t = [q.y[0] / L, clamp(q.y[1] / L, 0, 1)];
    out.push(pieza({ id: `${kind}${lado}${i + 1}`, zona: kind, lado, i: i + 1, n: piezas.length, hoyos: H, err: Math.max(q.err, q.cola, eh), lija: q.lija || '', bis: q.bis, cuerdas: t.map((v) => chordAt(S, Math.max(v, 0))), dxf: true, y: q.y, dosPerfiles: !!d[kind].tip_airfoil && d[kind].tip_airfoil !== d[kind].airfoil }, A, B, q.b - q.a, W, (v) => q.P.sec(q.a + v)));
  });
  return out;
}
const plano = (S, q) => { let [X, Y, Z] = q; Y -= S.y0; if (S.roll) { const a = -S.roll * D2R, dz = Z - S.zp, y = Y; Y = y * Math.cos(a) - dz * Math.sin(a); Z = S.zp + y * Math.sin(a) + dz * Math.cos(a); } return [X, Y, Z]; };      // (la incidencia gira alrededor de Y: no la cambia)

/* derivas de punta del ala volante: cara de dentro plana, parte baja recta que tapa la punta y parte alta inclinada (winglet_shape del servidor) */
function puntas(d, getAf) {
  const f = d.winglets; if (!isFW(d) || !f || !f.on || !(+f.height > 1) || !(+f.root_chord > 1)) return [];
  const w = d.wing, r = getAf(f.airfoil || 'naca:0008'), xs = r.xs, m = xs.length - 1, n = 2 * m, cr = +f.root_chord, ct = Math.max(0.5, +f.tip_chord), H = +f.height, sw = +f.sweep || 0, kap = clamp(+f.cant || 0, -30, 45) * D2R, X0 = finsInfo(d, planform(d)).X0, Y0 = +w.span / 2, Z0 = +w.z + Y0 * Math.tan((+w.dihedral || 0) * D2R);
  const af = getAf(w.tip_airfoil || w.airfoil), hd = (-zlMin(af) + 0.75 * Math.abs(Math.sin((+w.twist || 0) * D2R))) * +w.tip_chord + 1;
  const sec = (h) => { const u = Math.max(h, 0) / H, c = lerp(cr, ct, u), x = X0 + sw * u, P = new Float64Array(2 * n); for (let i = 0; i < n; i++) { const q = i <= m ? m - i : i - m; P[2 * i] = x + xs[q] * c; P[2 * i + 1] = i <= m && q > 0 && q < m ? Math.max(2 * r.up[q] * c, FINO) : 0; } return P; };
  const eje = (k) => (x, u, v) => [x, Y0 + v * Math.sin(k) + u * Math.cos(k), Z0 + v * Math.cos(k) - u * Math.sin(k)], uno = Math.abs(kap) < 1e-6, T = [];
  const gr = Math.max(...Array.from({ length: m }, (_, q) => 2 * r.up[q] * cr));
  { const j = { lo: Math.min(0, -gr * Math.tan(-kap)), hi: Math.max(0, gr * Math.tan(kap)), deg: kap / D2R, sesgo: 0 }; const l0 = Math.max(hd, 20); T.push({ a: -l0, b: 0, err: 0, W: eje(0), bis: {}, sobra: l0 - hd }); reparte(sec, j.lo, H, [0], TOL.ala.mm[0], false, true).forEach((q, i) => T.push({ ...q, W: eje(kap), bis: i || uno ? {} : { a: j } })); }      // (el faldón es recto: se corta de 20 mm y se recorta a su alto)
  for (const sg of [1, -1]) { const an = (h, k) => { const P = sec(h), W = eje(k); return Array.from({ length: n }, (_, i) => { const p = W(P[2 * i], P[2 * i + 1], h); return [p[0], sg * p[1], p[2]]; }); }; entera('winglet', sg > 0 ? 'R' : 'L', [an(-hd, 0), ...coseno(0, H, 8).map((h) => an(h, kap))]); }
  return ['R', 'L'].flatMap((lado) => T.map((q, i) => { const sg = lado === 'L' ? -1 : 1, [A, B] = q.lija ? taco(sec, q.a, q.b, q.lija) : [sec(q.a), sec(q.b)]; return pieza({ id: `winglet${lado}${i + 1}`, zona: 'winglet', lado, i: i + 1, n: T.length, err: q.err, lija: q.lija || '', sobra: q.sobra || 0, bis: q.bis, cuerdas: [q.a, q.b].map((h) => lerp(cr, ct, Math.max(h, 0) / H)), dxf: true }, A, B, q.b - q.a, (x, u, v) => { const p = q.W(x, u, q.a + v); return [p[0], sg * p[1], p[2]]; }, (v) => sec(q.a + v)); }));
}

// ------------------------------------------------------------------ cuerpos: X del avión = largo del corte, del morro a la cola
const NF = 720;                                    // puntos de media sección antes de quitar los que sobran
/* media(X)(k) → [y, z], de abajo (k = 0, y = 0) arriba (k = NF, y = 0). Los que se quedan son los mismos en las dos caras */
function cuerpo(d, o, media, x0, x1, saltos, sitio, tubos = []) {
  const haz = (C) => { const T = [], lim = [x0, ...[...saltos.filter((x) => x > x0 + 1 && x < x1 - 1), ...C].sort((a, b) => a - b), x1];
  for (let k = 0; k < lim.length - 1; k++) {      // en un escalón del casco (rediente) se parte: la cara de atrás es la de después del escalón
    const a = lim[k], b = lim[k + 1], ve = (f) => (X) => f(clamp(X, a + (saltos.includes(a) ? STEP_DX : 0), b)); T.push(...escalera({ mm: TOL.cuerpo.mm, n: TOL.cuerpo.n / (lim.length - 1) }, (mm) => reparte(ve(grueso), a, b, o.nudos || [], mm, k === 0, k === lim.length - 2, true, saltos.length ? b - a : x1 - x0)).map((q) => ({ ...q, ve })));
  } return T; };
  const N1 = 60, anillo = (idx) => (X) => { const h = media(X), m = idx.length - 1, P = new Float64Array(4 * m); idx.forEach((k, i) => { const [y, z] = h(k); P[2 * i] = y; P[2 * i + 1] = z; if (i && i < m) { const j = 2 * m - i; P[2 * j] = -y; P[2 * j + 1] = z; } }); return P; };
  const grueso = anillo(Array.from({ length: N1 + 1 }, (_, k) => k * NF / N1));
  { const fino = anillo(Array.from({ length: 73 }, (_, k) => k * NF / 72)), X = [...new Set([...coseno(x0, x1, 90), ...(o.nudos || []).filter((x) => x > x0 && x < x1), ...saltos.flatMap((x) => [x, x + STEP_DX])].map((x) => Math.round(x * 1e3) / 1e3))].filter((x) => x >= x0 && x <= x1).sort((a, b) => a - b).filter((x, i, Q) => !i || x - Q[i - 1] > 1e-3);
    const AN = X.map((s) => { const P = fino(s); return Array.from({ length: P.length / 2 }, (_, i) => [s, P[2 * i], P[2 * i + 1]]); }), HU = tubos.length ? huecosDe(tubos, [x0, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0], x1 - x0, AN[0], AN[AN.length - 1]) : [];
    for (const { lado, x = 0, y = 0, z = 0 } of sitio) { const m = (p) => [p[0] + x, p[1] + y, p[2] + z]; entera(o.zona, lado, AN.map((A) => A.map(m)), HU.map((h) => ({ ...h, R: h.R.map((A) => A.map(m)) })), (p) => [p[1], p[2]]); } }
  const piezas = conTubos(haz, (q) => q.ve(grueso), rectas((u, v, s) => [s, u, v], tubos), x0, x1).map((q) => {
    const M = q.ve(media), [ha, hb] = [q.a, q.b].map((x) => { const h = M(x); return Array.from({ length: NF + 1 }, (_, k) => h(k)); }), keep = new Set([0, NF]), pila = [[0, NF]];
    while (pila.length) { const [i, j] = pila.pop(); let w = 0.04, kb = -1; for (const h of [ha, hb]) { const [ax, ay] = h[i], dx = h[j][0] - ax, dy = h[j][1] - ay, l = Math.hypot(dx, dy); for (let k = i + 1; k < j; k++) { const e = l > 1e-9 ? Math.abs((h[k][0] - ax) * dy - (h[k][1] - ay) * dx) / l : Math.hypot(h[k][0] - ax, h[k][1] - ay); if (e > w) { w = e; kb = k; } } } if (kb > 0) { keep.add(kb); pila.push([i, kb], [kb, j]); } }
    if (keep.size < 4) for (const k of [NF / 4, NF / 2, 3 * NF / 4]) keep.add(k);
    const sec = q.ve(anillo([...keep].sort((a, b) => a - b))), { A, B, H, err: eh } = conRanuras(q, ...(q.lija ? taco(sec, q.a, q.b, q.lija) : [sec(q.a), sec(q.b)]), sec); return { q, A, B, sec, H, eh };
  });
  return sitio.flatMap(({ lado, x = 0, y = 0, z = 0 }) => piezas.map(({ q, A, B, sec, H, eh }, i) => pieza({ ...o, hoyos: H, id: `${o.zona}${lado}${i + 1}`, lado, i: i + 1, n: piezas.length, err: q.lija ? 0 : Math.max(q.err, eh) + 0.04, lija: q.lija || '', x: [q.a, q.b] }, A, B, q.b - q.a, (u, v, s) => [x + q.a + s, y + u, z + v], (s) => sec(q.a + s))));
}
const mediaDe = (prof) => (X) => { const p = prof(X); return (k) => { const q = ringPt(p, -Math.PI / 2 + Math.PI * k / NF); return [k && k < NF ? Math.max(q[0], 1e-3) : 0, q[1]]; }; };
/* fuselaje de tabla: el contorno de lado, cortado en una plancha del grueso del cuerpo. X = largo, Y = alto, Z = grueso */
function tabla(F) {
  const n = Math.ceil(F.Ln / LMAX), W = F.W, XS = F.breaks(), out = [];
  { const X = [0, ...XS.filter((x) => x > 0.3 && x < F.Ln - 0.3), F.Ln]; entera('fuselage', '', X.map((x) => [[x, -W / 2, F.bot(x)], [x, 0, F.bot(x)], [x, W / 2, F.bot(x)], [x, W / 2, F.top(x)], [x, 0, F.top(x)], [x, -W / 2, F.top(x)]])); }
  for (let k = 0; k < n; k++) {
    const a = F.Ln * k / n, b = F.Ln * (k + 1) / n, X = [a, ...XS.filter((x) => x > a + 0.3 && x < b - 0.3), b], m = X.length, P = new Float64Array(4 * m), pon = (i, x, z) => { P[2 * i] = x; P[2 * i + 1] = z; };
    pon(0, a, F.bot(a)); X.forEach((x, i) => { pon(i + 1, x, F.top(x)); if (i) pon(2 * m - i, x, F.bot(x)); });
    let err = 0; for (const x of X) { const p = F.prof(x), zc = p[1] + (p[2] - p[3]) / 2, h = (p[2] + p[3]) / 2; for (let j = 1; j < 90; j++) { const q = ringPt(p, Math.PI / 2 * j / 90); err = Math.max(err, Math.min(W / 2 - q[0], zc + h - q[1])); } }
    out.push(pieza({ id: `fuselage${k + 1}`, zona: 'fuselage', lado: '', i: k + 1, n, err, lija: '', tabla: true, dxf: true, x: [a, b] }, P, P, W, (x, z, s) => [x, s - W / 2, z]));
  }
  return out;
}
function fuselaje(d) {
  const f = d.fuselage, ty = twinY(d), h = ty ? half(d) : d, sitio = ty ? [{ lado: 'R', y: ty }, { lado: 'L', y: -ty }] : [{ lado: '' }], cola = isOn(h, 'fuselage') ? boomLayout(h).filter((b) => !b.twin).map((b) => ({ zona: 'fuselage', cola: true, d: b.d, r: (b.d + HOLGURA) / 2, P: [[b.x0, b.y, b.z], [bodyOf(h).F.Ln, b.y, b.z]] })) : []; TUBOS.push(...cola);
  return hold(h, () => {
    if (bodyKind(h) !== 'classic') { const { F } = bodyOf(h); if (F.kind === 'profile') return tabla(F); return cuerpo(h, { zona: 'fuselage', nudos: F.knots || [] }, mediaDe((X) => F.prof(X)), 0, F.Ln, F.steps, sitio, cola); }
    const D = (X) => { const q = fuseDims(h, X); return [q.a, q.zc, q.b, q.b, q.n, q.n]; }, xte = Math.min(Math.max(+d.wing.x + +d.wing.root_chord, +f.nose + 1), +f.length - 1); return cuerpo(h, { zona: 'fuselage', nudos: [+f.nose, xte] }, mediaDe(D), 0, +f.length, [], sitio);
  });
}
function capsula(d, getAf) {                       // cápsula del ala volante: media cúpula de fondo plano (pod.js)
  const p = d.pod; if (!isFW(d) || !p || !p.on || !(+p.length > 30) || !(+p.width > 4) || !(+p.height > 2)) return [];
  const x0 = +p.x || 0, L = +p.length, W = +p.width, H = +p.height, e = 2 / (2 + 8 * (1 - clamp(Number.isFinite(+p.round) && p.round != null ? +p.round : 0.7, 0, 1))), zb = podZb(d, getAf), Q = NF / 4;
  const media = (X) => { const u = clamp((X - x0) / L, 0, 1), a = Math.max(podK(u, p) * W / 2, 0.4), h = Math.max(podKh(u, p) * H, 0.4); return (k) => { if (k <= Q) return [a * k / Q, zb]; const t = Math.PI / 2 * (k - Q) / (NF - Q); return [k < NF ? Math.max(a * Math.abs(Math.cos(t)) ** e, 1e-3) : 0, zb + h * Math.sin(t) ** e]; }; };
  return cuerpo(d, { zona: 'pod', nudos: [x0 + 0.25 * L, x0 + 0.75 * L] }, media, x0, x0 + L, [], [{ lado: '' }]);
}
function flotadores(d, getAf) {
  if (isFW(d)) return []; const G = floatLayout(d, getAf); if (!G || G.tip) return [];
  const F = G.F, z = G.z != null ? G.z : 0; return cuerpo(d, { zona: 'float', nudos: F.knots }, mediaDe((X) => F.prof(X)), 0, F.Ln, F.steps, [{ lado: 'R', x: G.X0, y: G.y, z }, { lado: 'L', x: G.X0, y: -G.y, z }]);
}

// ------------------------------------------------------------------ lo que va en la guía y no en un STL
const r1 = (v) => Math.round(v * 10) / 10;
function datos(d, getAf) {
  const tubos = [], mandos = [], sitios = [], fuera = [], F = isOn(d, 'fuselage') && !isFW(d), ty = twinY(d);
  for (const k of surfKinds(d)) {
    const S = surf(d, k), xl = (y) => xleAt(S, clamp(y / S.L, 0, 1)), c = (y) => chordAt(S, clamp(y / S.L, 0, 1));
    for (const sp of d[k].spars || []) { const q = sp.kind || 'tube', R = isFW(d) && sp.line !== 'straight' ? [{ sa: 0, sb: clamp(+sp.end || 1, 0.05, 1) * S.L, fw: true }] : runsOf(d, k, sp, getAf); if (q === 'printed') continue; const pos = +sp.pos || 0.28; for (const r of R) { const x = (y, P) => (r.fw ? pos * c(y) : P[0] - xl(y)); tubos.push({ zona: k, tipo: q, d: +sp.d || 6, y: [r1(r.sa), r1(r.sb)], x: [r1(x(r.sa, r.A)), r1(x(r.sb, r.B))] }); } }
    for (const m of ctrlList(d, k, getAf) || []) { const en = (y) => { const t = clamp(y / S.L, 0, 1), h = m.hingeAt ? m.hingeAt(t) : m.hinge; return r1((1 - h) * c(y)); }; mandos.push({ zona: k, tipo: m.type, y: [r1(m.sa), r1(m.sb)], bf: [en(m.sa), en(m.sb)], te: m.te !== false }); }
    if (F && !(ty && isWingKind(k))) { const p = S.vertical ? [S.x, 0, S.z] : S.simple ? [S.x, 0, S.z] : toWorld(S, S.x, 0, S.z), X = clamp(p[0], 0, +d.fuselage.length), q = fuseDims(ty ? half(d) : d, X); if (p[0] < +d.fuselage.length) sitios.push({ zona: k, x: r1(p[0]), z: r1(p[2] - (q.zb != null ? q.zb : q.zc - q.b)), inc: r1(S.inc || 0) }); }
  }
  const B = isFW(d) ? null : bodyOf(ty ? half(d) : d);
  if (B && F) {
    for (const b of boomLayout(d)) fuera.push({ que: 'boom', d: r1(b.d), L: Math.round(b.x1 - b.x0), n: b.twin ? 2 : 1 });
    if (B.fuselage.canopy.on) fuera.push({ que: 'canopy' }); if (B.fuselage.cowl.kind !== 'none') fuera.push({ que: 'cowl' });
    if (edfData(d, getAf)) fuera.push({ que: 'duct', d: r1(edfData(d, getAf).D) }); if (B.fuselage.sponsons && B.fuselage.sponsons.on) fuera.push({ que: 'sponson' });
  }
  if (!isFW(d)) { const n = nacelles(d, getAf).length; if (n) fuera.push({ que: 'nacelle', n }); }
  return { tubos, mandos, sitios, fuera };
}

/* Todo el avión. nap(): se llama entre partes para no parar la página */
export async function tramos(d, getAf, { nap = null } = {}) {
  useAf(getAf); const piezas = [], enteras = ENTERAS = [], tub = TUBOS = [], haz = [() => surfKinds(d).filter(isWingKind).flatMap((k) => superficie(d, k, getAf)), () => surfKinds(d).filter((k) => !isWingKind(k)).flatMap((k) => superficie(d, k, getAf)), () => puntas(d, getAf), () => (isOn(d, 'fuselage') && !isFW(d) ? fuselaje(d) : []), () => capsula(d, getAf), () => flotadores(d, getAf)];
  for (const f of haz) { piezas.push(...hold(d, () => { useAf(getAf); ENTERAS = enteras; TUBOS = tub; return f(); })); if (nap) await nap(); }
  if (!piezas.length) throw new Error('no hay nada que cortar');
  ENTERAS = null; piezas.forEach((p, i) => { p.num = i + 1; });
  const D = hold(d, () => datos(d, getAf)); for (const T of tub) if (T.corte) for (const t of D.tubos) if (t.zona === T.zona && t.d === T.d && t.y[1] > T.corte + 1) { t.x[1] = r1(t.x[0] + (t.x[1] - t.x[0]) * (T.corte - t.y[0]) / (t.y[1] - t.y[0])); t.y[1] = r1(T.corte); }
  const s = stats(d); return { piezas, enteras, huecos: tub.map((T) => ({ zona: T.zona, d: T.d, cola: !!T.cola, ...(T.union ? { union: true, L: 2 * Math.floor(T.P[T.P.length - 1][1]), x: r1(T.P[0][0] - (+d.wing.x || 0)) } : {}),  va: !!T.va, falta: !!T.falta, mano: T.va ? Math.round(T.mano || 0) : 0 })), ...D, cg: { x: s.cg_x, le: s.cg_from_le } };
}
