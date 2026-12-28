// Taller de aviones RC — vista «Cama» como queda impresa: piezas huecas con su pared, relleno, borde, soportes y rayas de capa, y un corte por altura que
// vale para todas las camas a la vez. Todo el corte es de la tarjeta gráfica (un plano y una tapa); aquí sólo se calcula el contorno de cada pieza a esa altura.
//   piel      la malla de la pieza, en su postura; las rayas de capa las dibuja el sombreador y se juntan al alejarse (no hacen aguas)
//   tapa      dónde hay plástico a la altura del corte: líneas de pared siguiendo el contorno, capas macizas bajo un techo o sobre un suelo, y relleno con su fondo
//   aproximada  la vista previa trae cuerpos cerrados sin pared: se abren por sus cortes, se les pone la pared del diseño y sus costillas y tubos por dentro
// Las piezas llegan como {id, color, v, i, M, H, W, ajustes(medida) → ajustesDe(…), hueca, pared, real, geo, abre: [abajo, arriba], dentro: [{kind, mesh}]}; nada de aquí sabe de aviones.
import { THREE } from './view3d.js?v=6';
import { LINEA, medir } from './ajustes_impresion.js?v=1';

// ------------------------------------------------------------------ mallas: soldar, orientar, abrir y cortar (sólo números)
/* vértices repetidos fuera; M = matriz 4×4 por columnas (o null) → {pos, idx, tri: de cada triángulo de antes, cuál es ahora (-1: se queda en nada)} */
export function soldar(v, i, M) {
  const n = v.length / 3, m = M ? M.elements : null, pos = new Float32Array(v.length), map = new Uint32Array(n);
  let cap = 16; while (cap < n * 2) cap *= 2;
  const tab = new Int32Array(cap).fill(-1), q = new Int32Array(v.length); let c = 0;
  for (let k = 0; k < n; k++) {
    const a = Math.round(v[3 * k] * 200), b = Math.round(v[3 * k + 1] * 200), d = Math.round(v[3 * k + 2] * 200);
    let h = (Math.imul(a, 73856093) ^ Math.imul(b, 19349663) ^ Math.imul(d, 83492791)) & (cap - 1), j;
    while ((j = tab[h]) >= 0 && (q[3 * j] !== a || q[3 * j + 1] !== b || q[3 * j + 2] !== d)) h = (h + 1) & (cap - 1);
    if (j < 0) {
      j = tab[h] = c++; q[3 * j] = a; q[3 * j + 1] = b; q[3 * j + 2] = d;
      const x = v[3 * k], y = v[3 * k + 1], z = v[3 * k + 2];
      if (m) { pos[3 * j] = m[0] * x + m[4] * y + m[8] * z + m[12]; pos[3 * j + 1] = m[1] * x + m[5] * y + m[9] * z + m[13]; pos[3 * j + 2] = m[2] * x + m[6] * y + m[10] * z + m[14]; } else { pos[3 * j] = x; pos[3 * j + 1] = y; pos[3 * j + 2] = z; }
    }
    map[k] = j;
  }
  const idx = new Uint32Array(i.length), tri = new Int32Array(i.length / 3).fill(-1); let w = 0;
  for (let t = 0; t < i.length; t += 3) { const a = map[i[t]], b = map[i[t + 1]], d = map[i[t + 2]]; if (a !== b && b !== d && a !== d) { tri[t / 3] = w / 3; idx[w++] = a; idx[w++] = b; idx[w++] = d; } }
  return { pos: pos.slice(0, 3 * c), idx: idx.slice(0, w), tri };
}
const claveDe = (a, b) => (a < b ? a * 4194304 + b : b * 4194304 + a);
/* de cada arista de cada triángulo, la misma en el triángulo de al lado (-1: borde) */
function vecinos(idx) {
  const m = idx.length, nb = new Int32Array(m).fill(-1), vez = new Uint8Array(m); let cap = 16; while (cap < m * 1.7) cap *= 2;
  const T = new Int32Array(cap).fill(-1);                                    // primera vez que sale cada arista, y cuántas van
  for (let e = 0; e < m; e++) {
    const a = idx[e], b = idx[e % 3 === 2 ? e - 2 : e + 1], u = a < b ? a : b, v = a < b ? b : a; let h = (Math.imul(u, 73856093) ^ Math.imul(v, 19349663)) & (cap - 1), o;
    for (; (o = T[h]) >= 0; h = (h + 1) & (cap - 1)) { const c = idx[o], d = idx[o % 3 === 2 ? o - 2 : o + 1]; if ((c === u && d === v) || (c === v && d === u)) break; }
    if (o < 0) { T[h] = e; vez[e] = 1; } else if (++vez[o] === 2) { nb[e] = o; nb[o] = e; vez[e] = 2; } else vez[e] = 9;
  }
  return { nb, vez };
}
/* hacia dónde se mete la pared en cada arista: a medio camino entre sus dos caras, para que las líneas doblen la esquina sin dejar huecos */
function ingletes(P) {
  const { pos, idx } = P, nt = idx.length / 3, { nb } = vecinos(idx), N = new Float32Array(2 * nt), I = P.ing = new Float32Array(2 * idx.length);
  for (let t = 0; t < nt; t++) {
    const a = 3 * idx[3 * t], b = 3 * idx[3 * t + 1], c = 3 * idx[3 * t + 2], ax = pos[b] - pos[a], ay = pos[b + 1] - pos[a + 1], az = pos[b + 2] - pos[a + 2], bx = pos[c] - pos[a], by = pos[c + 1] - pos[a + 1], bz = pos[c + 2] - pos[a + 2];
    const x = az * by - ay * bz, y = ax * bz - az * bx, l = Math.hypot(x, y); if (l > 1e-9) { N[2 * t] = x / l; N[2 * t + 1] = y / l; }
  }
  for (let e = 0; e < idx.length; e++) {
    const t = (e / 3) | 0, o = nb[e], u = o < 0 ? t : (o / 3) | 0, x = N[2 * t], y = N[2 * t + 1], d = x * N[2 * u] + y * N[2 * u + 1];
    if (d > -0.2 && d < 0.99999 && (N[2 * u] || N[2 * u + 1])) { I[2 * e] = (x + N[2 * u]) / (1 + d); I[2 * e + 1] = (y + N[2 * u + 1]) / (1 + d); } else { I[2 * e] = x; I[2 * e + 1] = y; }
  }
  return P;
}
/* todas las caras mirando hacia fuera, y los agujeros tapados (con tapar): la vista previa mezcla sentidos y deja bordes abiertos */
export function orientar(P, tapar = true) {
  const { pos, idx } = P, nt = idx.length / 3, { nb, vez } = vecinos(idx), flip = new Uint8Array(nt), seen = new Uint8Array(nt);
  const vol = (t, c) => {
    const a = 3 * idx[3 * t], b = 3 * idx[3 * t + 1], d = 3 * idx[3 * t + 2], ax = pos[a] - c[0], ay = pos[a + 1] - c[1], az = pos[a + 2] - c[2], bx = pos[b] - c[0], by = pos[b + 1] - c[1], bz = pos[b + 2] - c[2], dx = pos[d] - c[0], dy = pos[d + 1] - c[1], dz = pos[d + 2] - c[2];
    return ax * (by * dz - bz * dy) - ay * (bx * dz - bz * dx) + az * (bx * dy - by * dx);
  };
  for (let s = 0; s < nt; s++) {
    if (seen[s]) continue;
    const Q = [s]; seen[s] = 1; const c = [0, 0, 0];
    for (let h = 0; h < Q.length; h++) {
      const t = Q[h]; for (let k = 0; k < 3; k++) c[k] += pos[3 * idx[3 * t] + k];
      for (let e = 0; e < 3; e++) {
        const o = nb[3 * t + e]; if (o < 0) continue; const u = (o / 3) | 0; if (seen[u]) continue;
        const same = idx[3 * t + e] === idx[o];                    // recorren la arista en el mismo sentido: una de las dos está del revés
        flip[u] = same ? flip[t] ^ 1 : flip[t]; seen[u] = 1; Q.push(u);
      }
    }
    for (let k = 0; k < 3; k++) c[k] /= Q.length;
    let V = 0; for (const t of Q) V += vol(t, c) * (flip[t] ? -1 : 1);
    if (V < 0) for (const t of Q) flip[t] ^= 1;
  }
  const out = Uint32Array.from(idx);
  for (let t = 0; t < nt; t++) if (flip[t]) { out[3 * t + 1] = idx[3 * t + 2]; out[3 * t + 2] = idx[3 * t + 1]; }
  // bordes abiertos → abanicos
  const next = new Map(); let open = 0;
  for (let t = 0; t < nt; t++) for (let e = 0; e < 3; e++) if (nb[3 * t + e] < 0 && vez[3 * t + e] === 1) { const a = idx[3 * t + e], b = idx[3 * t + (e + 1) % 3]; if (flip[t]) next.set(a, b); else next.set(b, a); open++; }
  if (!open || !tapar) return { pos, idx: out, abierta: open > 0 };
  const add = [], np = [];
  while (next.size) {
    const a0 = next.keys().next().value, L = [a0]; let a = next.get(a0); next.delete(a0);
    while (a !== a0 && a !== undefined && L.length < 20000) { L.push(a); const b = next.get(a); next.delete(a); a = b; }
    if (L.length < 3) continue;
    const c = [0, 0, 0]; for (const q of L) for (let k = 0; k < 3; k++) c[k] += pos[3 * q + k] / L.length;
    const ci = pos.length / 3 + np.length / 3; np.push(...c);
    for (let k = 0; k < L.length; k++) add.push(ci, L[k], L[(k + 1) % L.length]);
  }
  const p2 = new Float32Array(pos.length + np.length); p2.set(pos); p2.set(np, pos.length);
  const i2 = new Uint32Array(out.length + add.length); i2.set(out); i2.set(add, out.length);
  return { pos: p2, idx: i2 };
}
/* quita las caras planas que tapan los cortes (abajo, arriba): por ahí la pieza de verdad está abierta */
function abrir(P, z0, z1, abajo, arriba) {
  const { pos, idx } = P, keep = [], e = 0.35;
  for (let t = 0; t < idx.length; t += 3) {
    const a = pos[3 * idx[t] + 2], b = pos[3 * idx[t + 1] + 2], c = pos[3 * idx[t + 2] + 2];
    if ((abajo && a < z0 + e && b < z0 + e && c < z0 + e) || (arriba && a > z1 - e && b > z1 - e && c > z1 - e)) continue;
    keep.push(idx[t], idx[t + 1], idx[t + 2]);
  }
  return { pos, idx: Uint32Array.from(keep) };
}
/* normales suaves con pliegue a 30°, sin índice: 3 vértices por triángulo */
function sinIndice(P) {
  const { pos, idx } = P, nt = idx.length / 3, nv = pos.length / 3, F = new Float32Array(3 * nt), A = new Float32Array(nt), p = new Float32Array(9 * nt), n = new Float32Array(9 * nt), ini = new Uint32Array(nv + 1), of = new Uint32Array(idx.length), cos = Math.cos(Math.PI / 6);
  for (let t = 0; t < nt; t++) {
    const a = 3 * idx[3 * t], b = 3 * idx[3 * t + 1], c = 3 * idx[3 * t + 2], ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2], vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
    const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = Math.hypot(x, y, z) || 1;
    F[3 * t] = x / l; F[3 * t + 1] = y / l; F[3 * t + 2] = z / l; A[t] = l;
    for (let e = 0; e < 3; e++) ini[idx[3 * t + e] + 1]++;
  }
  for (let k = 0; k < nv; k++) ini[k + 1] += ini[k];
  const at = ini.slice(); for (let k = 0; k < idx.length; k++) of[at[idx[k]]++] = (k / 3) | 0;
  for (let t = 0; t < nt; t++) for (let e = 0; e < 3; e++) {
    const w = idx[3 * t + e]; let x = 0, y = 0, z = 0;
    const fx = F[3 * t], fy = F[3 * t + 1], fz = F[3 * t + 2];
    for (let k = ini[w]; k < ini[w + 1]; k++) { const u = of[k]; if (fx * F[3 * u] + fy * F[3 * u + 1] + fz * F[3 * u + 2] >= cos) { x += F[3 * u] * A[u]; y += F[3 * u + 1] * A[u]; z += F[3 * u + 2] * A[u]; } }
    const l = Math.hypot(x, y, z) || 1, o = 9 * t + 3 * e; p[o] = pos[3 * w]; p[o + 1] = pos[3 * w + 1]; p[o + 2] = pos[3 * w + 2]; n[o] = x / l; n[o + 1] = y / l; n[o + 2] = z / l;
  }
  return { p, n };
}
/* triángulos de cada franja de altura: cortar a una altura mira sólo los suyos */
function franjas(P) {
  const { pos, idx } = P, nt = idx.length / 3; let z0 = Infinity, z1 = -Infinity;
  for (let k = 0; k < idx.length; k++) { const z = pos[3 * idx[k] + 2]; if (z < z0) z0 = z; if (z > z1) z1 = z; }
  const nb = Math.max(1, Math.min(400, Math.ceil((z1 - z0) / 1.5))), s = nb / Math.max(1e-6, z1 - z0), ini = new Uint32Array(nb + 1), lo = new Uint16Array(nt), hi = new Uint16Array(nt), b = (z) => Math.max(0, Math.min(nb - 1, Math.floor((z - z0) * s)));
  for (let t = 0; t < nt; t++) { const a = pos[3 * idx[3 * t] + 2], c = pos[3 * idx[3 * t + 1] + 2], d = pos[3 * idx[3 * t + 2] + 2]; lo[t] = b(Math.min(a, c, d)); hi[t] = b(Math.max(a, c, d)); for (let k = lo[t]; k <= hi[t]; k++) ini[k + 1]++; }
  for (let k = 0; k < nb; k++) ini[k + 1] += ini[k];
  const at = ini.slice(), of = new Uint32Array(ini[nb]);
  for (let t = 0; t < nt; t++) for (let k = lo[t]; k <= hi[t]; k++) of[at[k]++] = t;
  return Object.assign(P, { z0, z1, nb, ini, of, b, lo });
}
/* sólo las caras bastante tumbadas (las demás dejan un techo más estrecho que la propia pared) */
function llano({ pos, idx }) {
  const L = [];
  for (let t = 0; t < idx.length; t += 3) {
    const a = 3 * idx[t], b = 3 * idx[t + 1], c = 3 * idx[t + 2], ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2], vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2], nz = ux * vy - uy * vx;
    if (Math.abs(nz) > 1e-4 && Math.abs(nz) > 0.5 * Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, nz)) L.push(idx[t], idx[t + 1], idx[t + 2]);
  }
  return { pos, idx: Uint32Array.from(L) };
}
const S = new Float64Array(6);                                              // el último segmento: ax, ay, bx, by, y hacia dónde está el plástico (nx, ny)
let e0 = 0, e1 = 0;                                                          // y las dos aristas por las que cruza (sus claves)
/* ¿el triángulo t cruza la altura h? deja el segmento en S */
function cruza(P, t, h) {
  const { pos, idx } = P, a = idx[3 * t], b = idx[3 * t + 1], c = idx[3 * t + 2], za = pos[3 * a + 2] - h, zb = pos[3 * b + 2] - h, zc = pos[3 * c + 2] - h, sa = za >= 0, sb = zb >= 0, sc = zc >= 0;
  if (sa === sb && sb === sc) return false;
  let u, v, w, zu, zv, zw; if (sb === sc) { u = a; v = b; w = c; zu = za; zv = zb; zw = zc;  } else if (sa === sc) { u = b; v = c; w = a; zu = zb; zv = zc; zw = za;  } else { u = c; v = a; w = b; zu = zc; zv = za; zw = zb;  }
  const f = zu / (zu - zv), g = zu / (zu - zw), ux = pos[3 * u], uy = pos[3 * u + 1];
  S[0] = ux + (pos[3 * v] - ux) * f; S[1] = uy + (pos[3 * v + 1] - uy) * f; S[2] = ux + (pos[3 * w] - ux) * g; S[3] = uy + (pos[3 * w + 1] - uy) * g;
  const ax = pos[3 * b] - pos[3 * a], ay = pos[3 * b + 1] - pos[3 * a + 1], az = pos[3 * b + 2] - pos[3 * a + 2], bx = pos[3 * c] - pos[3 * a], by = pos[3 * c + 1] - pos[3 * a + 1], bz = pos[3 * c + 2] - pos[3 * a + 2];
  const nx = ay * bz - az * by, ny = az * bx - ax * bz, l = Math.hypot(nx, ny); if (l < 1e-9) return false;
  S[4] = -nx / l; S[5] = -ny / l; e0 = claveDe(u, v); e1 = claveDe(u, w);
  return true;
}
function porSegmento(P, h, fn) { if (h <= P.z0 || h >= P.z1) return; const k = P.b(h); for (let j = P.ini[k]; j < P.ini[k + 1]; j++) if (cruza(P, P.of[j], h)) fn(P.of[j]); }
/* contornos a la altura h: de cada segmento, a qué contorno pertenece; de cada contorno, su área con signo (< 0: es un hueco) */
function contornos(P, h) {
  const seg = [], up = [], by = new Map(), root = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  porSegmento(P, h, (t) => {
    const i = seg.length, d = (S[2] - S[0]) * S[5] - (S[3] - S[1]) * S[4] < 0;               // orden: el plástico queda a la izquierda
    seg.push(d ? { t, ax: S[2], ay: S[3], bx: S[0], by: S[1], nx: S[4], ny: S[5], e0: e1, e1: e0 } : { t, ax: S[0], ay: S[1], bx: S[2], by: S[3], nx: S[4], ny: S[5], e0, e1 });
    up.push(i); for (const e of [e0, e1]) { const o = by.get(e); if (o === undefined) by.set(e, i); else up[root(i)] = root(o); }
  });
  const area = new Map(); seg.forEach((s, i) => { s.r = root(i); area.set(s.r, (area.get(s.r) || 0) + (s.ax * s.by - s.bx * s.ay) / 2); });
  return { seg, area };
}
/* qué triángulos dan al interior de la pieza (para que por dentro se vea más oscuro). La malla se parte en superficies lisas, separadas por sus aristas vivas, y
   cada una vota: en unas cuantas alturas, ¿lo que tiene delante es la propia pieza? Así vale también para un cuerpo abierto por un lado. Las caras tumbadas no cuentan */
function deDentro(P) {
  const { pos, idx } = P, nt = idx.length / 3, N = 14, F = new Float32Array(3 * nt), { nb } = vecinos(idx), de = new Int32Array(nt).fill(-1), voto = [];
  for (let t = 0; t < nt; t++) {
    const a = 3 * idx[3 * t], b = 3 * idx[3 * t + 1], c = 3 * idx[3 * t + 2], ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2], vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2], x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = Math.hypot(x, y, z) || 1;
    F[3 * t] = x / l; F[3 * t + 1] = y / l; F[3 * t + 2] = z / l;
  }
  for (let s = 0; s < nt; s++) {
    if (de[s] >= 0) continue; const k = voto.push(0) - 1, Q = [s]; de[s] = k;
    for (let h = 0; h < Q.length; h++) { const t = Q[h]; for (let e = 0; e < 3; e++) { const o = nb[3 * t + e]; if (o < 0) continue; const u = (o / 3) | 0; if (de[u] < 0 && F[3 * t] * F[3 * u] + F[3 * t + 1] * F[3 * u + 1] + F[3 * t + 2] * F[3 * u + 2] > 0.7) { de[u] = k; Q.push(u); } } }
  }
  for (let k = 0; k < N; k++) {
    const G = []; porSegmento(P, P.z0 + (P.z1 - P.z0) * (k + 0.5) / N, (t) => G.push(t, S[0], S[1], S[2], S[3], S[4], S[5]));
    const paso = 7 * Math.max(1, Math.round(G.length / 7 / 90));
    for (let i = 0; i < G.length; i += paso) {                         // un rayo hacia fuera desde el medio del segmento
      const ox = (G[i + 1] + G[i + 3]) / 2, oy = (G[i + 2] + G[i + 4]) / 2, dx = -G[i + 5], dy = -G[i + 6]; let da = 0;
      for (let j = 0; j < G.length && !da; j += 7) {
        if (j === i) continue; const ax = G[j + 1] - ox, ay = G[j + 2] - oy, bx = G[j + 3] - ox, by = G[j + 4] - oy, p = ax * dy - ay * dx, q = bx * dy - by * dx;
        if (p > 0 === q > 0) continue; const f = p / (p - q); if ((ax + (bx - ax) * f) * dx + (ay + (by - ay) * f) * dy > 0.3) da = 1;
      }
      voto[de[G[i]]] += (da ? 1 : -1) * Math.hypot(G[i + 3] - G[i + 1], G[i + 4] - G[i + 2]);
    }
  }
  const es = new Uint8Array(nt); for (let t = 0; t < nt; t++) es[t] = voto[de[t]] > 0 && Math.abs(F[3 * t + 2]) < 0.9 ? 1 : 0;
  return es;
}

// ------------------------------------------------------------------ sombreadores
const U = { uH: { value: 1e6 }, uCapa: { value: 0.2 } };
/* rayas de capa sin aguas: al alejarse se dibuja una de cada 2, 4, 8… (siempre a más de unos píxeles) y cada vez más flojas, hasta desaparecer */
const RAYAS = `
float bSurco( float x, float w ) { x = abs( fract( x ) - 0.5 ) * 2.0; return smoothstep( 0.62 - w, 1.0 + w * 0.5, x ); }
float bRaya( float u ) {
  float fw = max( fwidth( u ), 1e-5 ), k = max( 0.0, log2( fw * 4.5 ) ), k0 = floor( k ), p = exp2( k0 );
  return mix( bSurco( u / p, fw / p ), bSurco( u / ( 2.0 * p ), fw / ( 2.0 * p ) ), k - k0 ) * mix( 1.0, 0.5, min( 1.0, k / 3.0 ) ) * ( 1.0 - smoothstep( 4.5, 7.5, k ) );
}`;
function materialPiel(color, H, W, hoja) {
  const m = new THREE.MeshStandardMaterial({ color, roughness: 0.62, metalness: 0, envMapIntensity: 0.8, side: THREE.DoubleSide, alphaToCoverage: true });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U, { uP: { value: new THREE.Vector3(H, W, hoja ? 1 : 0) } });
    sh.vertexShader = 'attribute float aIn;\nvarying float vIn;\nvarying vec3 vBW, vBN;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n\tvIn = aIn; vBW = ( modelMatrix * vec4( position, 1.0 ) ).xyz; vBN = mat3( modelMatrix ) * normal;');
    sh.fragmentShader = 'uniform float uH, uCapa;\nuniform vec3 uP;\nvarying float vIn;\nvarying vec3 vBW, vBN;\n' + sh.fragmentShader
      .replace('#include <common>', '#include <common>\n' + RAYAS)
      // el corte, suave: el píxel que queda a medias se cubre a medias (el recorte de three es de sí o no, y el canto salía a dientes)
      .replace('#include <clipping_planes_fragment>', 'float bCanto = clamp( ( uH + 0.001 - vBW.z ) / max( fwidth( vBW.z ), 1e-5 ) + 0.5, 0.0, 1.0 ); if ( bCanto <= 0.0 ) discard;')
      .replace('#include <dithering_fragment>', '#include <dithering_fragment>\n\tgl_FragColor.a = bCanto;')
      .replace('#include <color_fragment>', `#include <color_fragment>
	float bPlano = smoothstep( 0.8, 0.95, abs( normalize( vBN ).z ) ), bZ = vBW.z / uCapa;
	float bLado = mod( floor( bZ + 0.37 ), 2.0 ) < 1.0 ? vBW.x + vBW.y : vBW.x - vBW.y;
	float bR = mix( bRaya( bZ ), 0.6 * bRaya( bLado * 0.7071 / ${LINEA.toFixed(2)} ), bPlano );
	float bDentro = max( vIn, uP.z * ( gl_FrontFacing ? 0.0 : 1.0 ) ), bHondo = max( 0.0, min( uH, uP.x ) - vBW.z );
	diffuseColor.rgb *= ( 1.0 - 0.34 * bR ) * mix( 1.0, 0.3 + 0.62 * exp( - bHondo / uP.y ), bDentro ) * mix( 0.72, 1.0, smoothstep( 0.0, 5.0, vBW.z ) );`)
      .replace('#include <normal_fragment_begin>', `#include <normal_fragment_begin>
	normal = normalize( normal + ( viewMatrix * vec4( 0.0, 0.0, ( fract( bZ ) - 0.5 ) * 0.7 * ( 1.0 - smoothstep( 0.2, 0.5, fwidth( bZ ) ) ) * ( 1.0 - bPlano ), 0.0 ) ).xyz );`);
  };
  m.customProgramCacheKey = () => 'cama-piel';
  return m;
}
/* la tapa del corte. aK = [qué es, a, b]: 0 relleno [separación, 1 = giroide] · 1 capa maciza · 2 pared [distancia al contorno, ancho de línea] · 3 borde [distancia] */
function materialTapa(o = {}) {
  const m = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.62, metalness: 0, envMapIntensity: 0.8, side: THREE.DoubleSide, depthWrite: false, ...o });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = 'attribute vec2 aL;\nattribute vec3 aK, aC;\nvarying vec2 vL;\nvarying vec3 vK, vC, vBW;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n\tvL = aL; vK = aK; vC = aC; vBW = ( modelMatrix * vec4( position, 1.0 ) ).xyz;');
    sh.fragmentShader = 'uniform float uH, uCapa;\nvarying vec2 vL;\nvarying vec3 vK, vC, vBW;\n' + sh.fragmentShader
      .replace('#include <common>', `#include <common>
${RAYAS}
vec2 bGiro( vec2 p, float z, float q ) {
  float x = p.x * q, y = p.y * q; z *= q;
  float f = sin( x ) * cos( y ) + sin( y ) * cos( z ) + sin( z ) * cos( x );
  vec2 g = vec2( cos( x ) * cos( y ) - sin( z ) * sin( x ), cos( y ) * cos( z ) - sin( x ) * sin( y ) ) * q;
  return vec2( abs( f ) / max( length( g ), 0.25 * q ), f );
}
/* 1 = línea de relleno a esta altura; si no, lo que se ve al fondo: la pared de la celda, más oscura cuanto más abajo */
float bRelleno( vec2 p, float S, float giro ) {
  float ha = ${(LINEA / 2).toFixed(3)}, px = max( length( fwidth( p ) ), 1e-4 ); vec3 d = normalize( vBW - cameraPosition ); vec2 s = d.xy / max( 0.08, - d.z );
  float lin, fondo;
  if ( giro > 0.5 ) {
    float q = 6.28319 / S; lin = bGiro( p, vBW.z, q ).x; fondo = vBW.z; float h0 = bGiro( p, vBW.z, q ).y;
    if ( px < 0.6 * S ) for ( int k = 1; k <= 12; k ++ ) { float t = float( k ) * S * 0.09; if ( t > vBW.z ) break; float f = bGiro( p + s * t, vBW.z - t, q ).y; if ( f * h0 < 0.0 ) { fondo = t; break; } }
  } else {
    vec2 c = vec2( p.x + p.y, p.x - p.y ) * 0.70711 / S + 0.5, cs = vec2( s.x + s.y, s.x - s.y ) * 0.70711, f = fract( c ), n = min( f, 1.0 - f ) * S; lin = min( n.x, n.y );
    vec2 t = ( mix( f, 1.0 - f, step( 0.0, cs ) ) * S - ha ) / max( abs( cs ), 1e-4 ); fondo = min( min( t.x, t.y ), vBW.z );
  }
  float hoyo = 0.10 + 0.42 * exp( - fondo / min( 0.9 * S, 9.0 ) ), z = ( vBW.z - fondo ) / uCapa;
  float nitido = mix( hoyo * ( 1.0 - 0.3 * bRaya( z ) ), 1.0, 1.0 - smoothstep( ha - 0.6 * px, ha + 0.6 * px, lin ) );
  return mix( nitido, 0.36, smoothstep( 0.22 * S, 0.6 * S, px ) );
}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
	float bC = 1.0, bPar = mod( floor( uH / uCapa + 0.5 ), 2.0 ) < 1.0 ? vL.x + vL.y : vL.x - vL.y;
	if ( vK.x < 0.5 ) bC = bRelleno( vL, vK.y, vK.z );
	else if ( vK.x < 1.5 ) bC = 0.95 - 0.3 * bRaya( bPar * 0.70711 / ${LINEA.toFixed(2)} );
	else if ( vK.x < 2.5 ) bC = 1.08 - 0.42 * bRaya( vK.y / vK.z );
	else bC = 0.78 - 0.4 * bRaya( vK.y / ${LINEA.toFixed(2)} );
	diffuseColor.rgb = mix( vC, vec3( 1.0 ), 0.08 ) * bC * 0.84;`)
      .replace('#include <normal_fragment_begin>', 'vec3 normal = normalize( ( viewMatrix * vec4( 0.0, 0.0, 1.0, 0.0 ) ).xyz ), nonPerturbedNormal = normal;');
  };
  m.customProgramCacheKey = () => 'cama-tapa';
  return m;
}

// ------------------------------------------------------------------ montón de cuadriláteros (11 números por vértice)
const PASO = 11;
class Tiras {
  constructor(mat, orden) {
    this.d = new Float32Array(PASO * 4 * 256); this.n = 0; this.cap = 256; this.geo = new THREE.BufferGeometry(); this.armar();
    this.mesh = new THREE.Mesh(this.geo, mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = orden; this.mesh.raycast = () => {}; this.mesh.userData = { part: 'stencil' };
  }
  armar() {
    this.geo.dispose();
    const B = this.buf = new THREE.InterleavedBuffer(this.d, PASO).setUsage(THREE.DynamicDrawUsage), I = new Uint32Array(6 * this.cap);
    for (let q = 0; q < this.cap; q++) I.set([4 * q, 4 * q + 1, 4 * q + 2, 4 * q, 4 * q + 2, 4 * q + 3], 6 * q);
    for (const [k, n, o] of [['position', 3, 0], ['aL', 2, 3], ['aK', 3, 5], ['aC', 3, 8]]) this.geo.setAttribute(k, new THREE.InterleavedBufferAttribute(B, n, o));
    this.geo.setIndex(new THREE.BufferAttribute(I, 1));
  }
  /* un cuadrilátero: 4 puntos [x, y] (o triángulo con el último repetido), a = segundo dato de aK en cada punto */
  quad(it, z, x0, y0, x1, y1, x2, y2, x3, y3, k, a0, a1, b) {
    if (this.n === this.cap) { const d = new Float32Array(this.d.length * 2); d.set(this.d); this.d = d; this.cap *= 2; this.crece = true; }
    const d = this.d, cx = it.cx, cy = it.cy, r = it.r, g = it.g, c = it.b, o = this.n++ * 4 * PASO, p = o + PASO, q = p + PASO, s = q + PASO;
    d[o] = x0 + cx; d[o + 1] = y0 + cy; d[o + 3] = x0; d[o + 4] = y0; d[p] = x1 + cx; d[p + 1] = y1 + cy; d[p + 3] = x1; d[p + 4] = y1;
    d[q] = x2 + cx; d[q + 1] = y2 + cy; d[q + 3] = x2; d[q + 4] = y2; d[s] = x3 + cx; d[s + 1] = y3 + cy; d[s + 3] = x3; d[s + 4] = y3;
    d[o + 6] = d[p + 6] = a0; d[q + 6] = d[s + 6] = a1;
    for (let j = o; j <= s; j += PASO) { d[j + 2] = z; d[j + 5] = k; d[j + 7] = b; d[j + 8] = r; d[j + 9] = g; d[j + 10] = c; }
  }
  listo() {
    if (this.crece) { this.crece = false; this.armar(); }
    this.buf.clearUpdateRanges(); this.buf.addUpdateRange(0, this.n * 4 * PASO); this.buf.needsUpdate = true; this.geo.setDrawRange(0, 6 * this.n); this.mesh.visible = this.n > 0;
  }
}
const LADO = 2.0;                                                            // (cuánto se alarga una esquina al ensanchar el borde)

// ------------------------------------------------------------------ la vista
/* crearCamas(view, G, {escritor}) → {montar(piezas, antes, hecho), corte(capa), animar(), parar(), quitar(), n, i, capa, alto…} */
export function crearCamas(view, G, { escritor }) {
  const plano = new THREE.Plane(new THREE.Vector3(0, 0, -1), 1e6), matEsc = escritor([plano]);
  const st = { stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc, stencilFail: THREE.KeepStencilOp, stencilZFail: THREE.KeepStencilOp, stencilZPass: THREE.KeepStencilOp };
  const keep = (m) => { m.userData.keep = true; return m; };
  const matMacizo = keep(materialTapa(st)), matHoja = keep(materialTapa({ clippingPlanes: [plano] })), matBorde = keep(materialTapa());
  const matSop = keep(new THREE.MeshStandardMaterial({ color: 0x8fa08c, roughness: 0.85, metalness: 0, side: THREE.DoubleSide, clippingPlanes: [plano] }));
  const T = {}, it = new Map(); let n = 1, i = 1, capa = 0.2, H = 1, raf = 0, alAnimar = null, turno = 0, espera = 0;
  /* las líneas de pared, del contorno hacia el plástico: anchas x.w en t y, si se da `filo`, además la primera sola en él. Es lo que más se repite al bajar las capas:
     aquí no se calcula nada que no se dibuje (por eso no usa cruza()) */
  function pared(P, h, t, z, x, filo = null) {
    if (h <= P.z0 || h >= P.z1) return;
    const { pos, idx, ing: I, of, ini } = P, w = x.w, k = P.b(h);
    for (let j = ini[k], j1 = ini[k + 1]; j < j1; j++) {
      const e = 3 * of[j], a = 3 * idx[e], b = 3 * idx[e + 1], c = 3 * idx[e + 2], za = pos[a + 2] - h, zb = pos[b + 2] - h, zc = pos[c + 2] - h, sa = za >= 0, sb = zb >= 0, sc = zc >= 0;
      if (sa === sb && sb === sc) continue;
      let u, v, q, zu, zv, zq, m, n; if (sb === sc) { u = a; v = b; q = c; zu = za; zv = zb; zq = zc; m = e; n = e + 2; } else if (sa === sc) { u = b; v = c; q = a; zu = zb; zv = zc; zq = za; m = e + 1; n = e; } else { u = c; v = a; q = b; zu = zc; zv = za; zq = zb; m = e + 2; n = e + 1; }
      const f = zu / (zu - zv), g = zu / (zu - zq), ux = pos[u], uy = pos[u + 1], x0 = ux + (pos[v] - ux) * f, y0 = uy + (pos[v + 1] - uy) * f, x1 = ux + (pos[q] - ux) * g, y1 = uy + (pos[q + 1] - uy) * g;
      const ax = I[2 * m], ay = I[2 * m + 1], bx = I[2 * n], by = I[2 * n + 1];
      t.quad(x.it, z, x0, y0, x1, y1, x1 + bx * w, y1 + by * w, x0 + ax * w, y0 + ay * w, 2, 0, w, x.lw);
      if (filo) filo.quad(x.it, z, x0, y0, x1, y1, x1 + bx * LINEA, y1 + by * LINEA, x0 + ax * LINEA, y0 + ay * LINEA, 2, 0, LINEA, x.lw);
    }
  }
  /* techos y suelos: lo que tiene una cara a menos de `t` por encima (o por debajo) se imprime macizo */
  const P2 = new Float64Array(24), P3 = new Float64Array(24);
  function macizo(P, h, x, t) {
    if (!P.idx.length || h + x.techo < P.z0 || h - x.suelo > P.z1) return;
    const a = P.b(h - x.suelo), b = P.b(h + x.techo), { pos, idx } = P;
    for (let k = a; k <= b; k++) for (let j = P.ini[k]; j < P.ini[k + 1]; j++) {
      const q = P.of[j]; if (P.lo[q] !== k && k !== a) continue;          // (cada triángulo, una sola vez)
      const A = 3 * idx[3 * q], B = 3 * idx[3 * q + 1], C = 3 * idx[3 * q + 2], nz = (pos[B] - pos[A]) * (pos[C + 1] - pos[A + 1]) - (pos[B + 1] - pos[A + 1]) * (pos[C] - pos[A]);
      if (Math.abs(nz) < 1e-4) continue;
      const z0 = nz > 0 ? h : h - x.suelo, z1 = nz > 0 ? h + x.techo : h; let m = 3, src = P2, dst = P3;
      const za = pos[A + 2], zb = pos[B + 2], zc = pos[C + 2]; if (Math.max(za, zb, zc) < z0 || Math.min(za, zb, zc) > z1) continue;
      src.set([pos[A], pos[A + 1], za, pos[B], pos[B + 1], zb, pos[C], pos[C + 1], zc]);
      for (const [lim, sg] of [[z0, 1], [z1, -1]]) {
        let c = 0;
        for (let u = 0; u < m; u++) {
          const v = (u + 1) % m, du = (src[3 * u + 2] - lim) * sg, dv = (src[3 * v + 2] - lim) * sg;
          if (du >= 0) { dst[3 * c] = src[3 * u]; dst[3 * c + 1] = src[3 * u + 1]; dst[3 * c++ + 2] = src[3 * u + 2]; }
          if (du * dv < 0) { const f = du / (du - dv); for (let r = 0; r < 3; r++) dst[3 * c + r] = src[3 * u + r] + (src[3 * v + r] - src[3 * u + r]) * f; c++; }
        }
        m = c; [src, dst] = [dst, src]; if (m < 3) break;
      }
      for (let u = 1; u < m - 1; u++) t.quad(x.it, h, src[0], src[1], src[3 * u], src[3 * u + 1], src[3 * u + 3], src[3 * u + 4], src[3 * u + 3], src[3 * u + 4], 1, 0, 0, 0);
    }
  }
  function cortar() {
    const top = i >= n, h = top ? H : i * capa;
    U.uH.value = top ? 1e6 : h; plano.constant = top ? 1e6 : h + 1e-3;
    if (!T.macizo) return; T.macizo.n = T.hoja.n = 0;
    if (!top) for (const x of it.values()) {
      const on = x.H > h + 1e-3; if (x.esc) x.esc.visible = on; if (!on) continue;
      const hh = h + 1e-4;
      if (x.cerrado) {
        const c = x.cerrado, b = c.caja; T.macizo.quad(x, h, b[0], b[1], b[2], b[1], b[2], b[3], b[0], b[3], 0, x.paso, x.paso, x.giro);
        macizo(c.llano, hh, c, T.macizo); pared(c, hh, T.macizo, h, c, T.hoja);       // (la primera línea, además, sin plantilla: la plantilla es de sí o no por píxel y de lejos un canto de 0,8 mm salía a trozos)
      }
      for (const s of x.hojas) pared(s, hh, T.hoja, h, s);
    } else for (const x of it.values()) if (x.esc) x.esc.visible = false;
    T.macizo.listo(); T.hoja.listo();
    view.req();
  }
  const corte = (k) => { i = Math.max(1, Math.min(n, Math.round(+k) || n)); cortar(); return i; };
  function parar() { if (raf) cancelAnimationFrame(raf); raf = 0; }
  /* crecen todas a la vez, capa a capa, y se para */
  function animar(ms = 1500) {
    parar(); let u = 0, antes = 0;                                     // (por cuadros, no por reloj: en un equipo lento, el primer tirón se la comía entera)
    const paso = (now) => { u = Math.min(1, u + (antes ? Math.min(60, Math.max(0, now - antes)) : 16) / ms); antes = now; const e = 1 - (1 - u) ** 2.2; corte(u >= 1 ? n : Math.max(1, Math.floor(n * e))); if (alAnimar) alAnimar(i); raf = u < 1 ? requestAnimationFrame(paso) : 0; };
    corte(1); if (alAnimar) alAnimar(i); raf = requestAnimationFrame(paso);
  }
  function borde(x, P, t) {
    const C = contornos(P, Math.min(0.12, P.z1 * 0.5)), por = new Map(), w = x.a.borde;
    for (const s of C.seg) { if (C.area.get(s.r) <= 0) { s.no = true; continue; } for (const e of [s.e0, s.e1]) { const o = por.get(e); if (o) o.push(s); else por.set(e, [s]); } }
    const esq = (e, s) => { const L = por.get(e), o = L.find((q) => q !== s) || s, mx = -(s.nx + o.nx), my = -(s.ny + o.ny), l = Math.hypot(mx, my); if (l < 1e-3) return [-s.nx * w, -s.ny * w]; const k = Math.min(LADO, 2 / l) * w / l; return [mx * k, my * k]; };
    for (const s of C.seg) { if (s.no) continue; const p = esq(s.e0, s), q = esq(s.e1, s); t.quad(x, 0.02, s.ax, s.ay, s.bx, s.by, s.bx + q[0], s.by + q[1], s.ax + p[0], s.ay + p[1], 3, 0, w, 0); }
  }
  /* soportes de árbol, sólo desde la cama: puntas bajo cada voladizo de más de 50° que se ve desde abajo; bajan y se van juntando en troncos */
  function soportes(x, P, V) {
    const { pos, idx } = P, c = 2.5, b = P.caja, nx = Math.ceil((b[2] - b[0]) / c) + 1, ny = Math.ceil((b[3] - b[1]) / c) + 1, Z = new Float32Array(nx * ny).fill(Infinity), O = new Uint8Array(nx * ny);
    for (let t = 0; t < idx.length; t += 3) {
      const A = 3 * idx[t], B = 3 * idx[t + 1], C = 3 * idx[t + 2], ux = pos[B] - pos[A], uy = pos[B + 1] - pos[A + 1], uz = pos[B + 2] - pos[A + 2], vx = pos[C] - pos[A], vy = pos[C + 1] - pos[A + 1], vz = pos[C + 2] - pos[A + 2];
      const n0 = uy * vz - uz * vy, n1 = uz * vx - ux * vz, n2 = ux * vy - uy * vx; if (n2 > -1e-6) continue; const cae = n2 < -0.64 * Math.hypot(n0, n1, n2);
      const i0 = Math.max(0, Math.ceil((Math.min(pos[A], pos[B], pos[C]) - b[0]) / c)), i1 = Math.min(nx - 1, Math.floor((Math.max(pos[A], pos[B], pos[C]) - b[0]) / c)), j0 = Math.max(0, Math.ceil((Math.min(pos[A + 1], pos[B + 1], pos[C + 1]) - b[1]) / c)), j1 = Math.min(ny - 1, Math.floor((Math.max(pos[A + 1], pos[B + 1], pos[C + 1]) - b[1]) / c));
      for (let j = j0; j <= j1; j++) for (let k = i0; k <= i1; k++) {
        const px = b[0] + k * c - pos[A], py = b[1] + j * c - pos[A + 1], r = (px * vy - py * vx) / n2, s = (ux * py - uy * px) / n2; if (r < -1e-3 || s < -1e-3 || r + s > 1.001) continue;
        const z = pos[A + 2] + r * uz + s * vz; if (z < Z[j * nx + k]) { Z[j * nx + k] = z; O[j * nx + k] = cae ? 1 : 0; }
      }
    }
    let L = []; for (let paso = 3; paso < 12; paso++) { L = []; for (let j = 0; j < ny; j++) for (let k = 0; k < nx; k++) if (O[j * nx + k] && Z[j * nx + k] > 0.8 && (j % paso === 0) && ((k + (j / paso & 1) * (paso >> 1)) % paso === 0)) L.push({ x: b[0] + k * c, y: b[1] + j * c, z: Z[j * nx + k] - 0.2, r: 0.45 }); if (L.length < 140) break; }
    L.sort((p, q) => q.z - p.z); const viva = [], dz = 2; let h = L.length ? L[0].z : 0, sig = 0;
    const tubo = (p, q, r0, r1) => { for (let k = 0; k < 6; k++) { const a = k * Math.PI / 3, e = a + Math.PI / 3, X = (o, r, g) => [o.x + x.cx + r * Math.cos(g), o.y + x.cy + r * Math.sin(g), o.z], p0 = X(p, r0, a), p1 = X(p, r0, e), q0 = X(q, r1, a), q1 = X(q, r1, e); V.push(...q0, ...q1, ...p1, ...q0, ...p1, ...p0); } };
    while (h > 0 && (viva.length || sig < L.length)) {
      while (sig < L.length && L[sig].z >= h - 1e-6) { const p = L[sig++]; p.a = { ...p }; viva.push(p); }
      const z = Math.max(0, h - dz), m = (h - z) * 0.7;
      for (const p of viva) { let o = null, d = 45; for (const q of viva) if (q !== p) { const e = Math.hypot(q.x - p.x, q.y - p.y); if (e < d) { d = e; o = q; } } p.t = o && d > 1e-6 ? [(o.x - p.x) / d * Math.min(m, d / 2), (o.y - p.y) / d * Math.min(m, d / 2)] : [0, 0]; }
      for (const p of viva) { p.x += p.t[0]; p.y += p.t[1]; p.z = z; }
      for (let i = 0; i < viva.length; i++) { const p = viva[i]; for (let j = viva.length - 1; j > i; j--) { const q = viva[j]; if (Math.hypot(p.x - q.x, p.y - q.y) < 1.2) { tubo(q.a, q, q.a.r, q.r); p.r = Math.min(3.2, Math.hypot(p.r, q.r)); viva.splice(j, 1); } } }
      for (const p of viva) { p.r = Math.min(3.4, p.r + 0.012 * dz); if (z <= 0 || p.a.z - z >= 6) { tubo(p.a, p, p.a.r, z <= 0 ? p.r + 1.2 : p.r); p.a = { x: p.x, y: p.y, z: p.z, r: p.r }; } }
      h = z;
    }
  }
  const cajaDe = (P) => { const b = [Infinity, Infinity, -Infinity, -Infinity]; for (let k = 0; k < P.pos.length; k += 3) { const x = P.pos[k], y = P.pos[k + 1]; if (x < b[0]) b[0] = x; if (x > b[2]) b[2] = x; if (y < b[1]) b[1] = y; if (y > b[3]) b[3] = y; } return b; };
  const pon = (g, k, a, w) => g.setAttribute(k, new THREE.BufferAttribute(a, w));

  /* prepara la malla de una pieza: lo que se ve (geo, matriz), lo cerrado que se corta con relleno y las hojas que se cortan sólo con su pared */
  function preparar(p) {
    const lw = LINEA, x = { id: p.id, a: null, H: p.H, W: p.W, hojas: [], cerrado: null, cx: p.x, cy: p.y, color: p.color }, C = new THREE.Color(p.color); x.r = C.r; x.g = C.g; x.b = C.b;
    const cierra = (P, a) => { franjas(ingletes(P)); P.llano = franjas(llano(P)); P.caja = cajaDe(P); P.it = x; P.w = lw * a.paredes; P.lw = lw; P.techo = a.techo * a.capa; P.suelo = a.suelo * a.capa; return P; };
    if (p.real || !p.hueca) {
      const W = soldar(p.v, p.i, p.M), Q0 = p.real ? W : orientar(W, false), P = Q0.abierta ? orientar(W) : Q0;      // (con agujeros: se ve tal cual y se corta con ellos tapados)
      x.a = p.ajustes(p.mide ? medir(P) : null); x.cerrado = cierra(P, x.a);
      if (p.real) {                                                    // la malla de siempre (compartida), con su «por dentro»
        x.geo = p.geo; x.M = p.M;
        if (!p.geo.attributes.aIn) {
          const Q = p.geo.attributes.position.count, a = new Float32Array(Q);
          if (p.hueca && Q === p.i.length) { const D = W.tri, inr = deDentro(P); for (let t = 0; t < Q / 3; t++) if (D[t] >= 0 && inr[D[t]]) a[3 * t] = a[3 * t + 1] = a[3 * t + 2] = 1; }
          pon(p.geo, 'aIn', a, 1);
        }
      } else { const s = sinIndice(Q0); x.geo = new THREE.BufferGeometry(); pon(x.geo, 'position', s.p, 3); pon(x.geo, 'normal', s.n, 3); pon(x.geo, 'aIn', new Float32Array(s.p.length / 3), 1); x.propia = true; }
      if (Q0.abierta) { x.geoEsc = new THREE.BufferGeometry(); pon(x.geoEsc, 'position', P.pos, 3); x.geoEsc.setIndex(new THREE.BufferAttribute(P.idx, 1)); x.escPropia = true; } else x.geoEsc = x.geo;
    } else {                                                           // hueca de la vista previa: una hoja con la pared del diseño, y dentro sus costillas y sus tubos
      const todo = [], macizos = [];
      const hoja = (P, w, dentro) => { franjas(ingletes(P)); P.it = x; P.w = w; P.lw = w / Math.max(1, Math.round(w / lw)); P.dentro = dentro; x.hojas.push(P); todo.push(P); };
      const P0 = orientar(soldar(p.v, p.i, p.M), false); hoja(p.abre[0] || p.abre[1] ? abrir(P0, 0, p.H, p.abre[0], p.abre[1]) : P0, p.pared, 0);
      for (const f of p.dentro || []) {
        const Q = orientar(soldar(f.mesh.v, f.mesh.i, p.M)); if (!Q.idx.length) continue;
        if (f.kind === 'spar') hoja(abrir(Q, 0, p.H, true, true), 1.2, 1); else { Q.dentro = 1; macizos.push(Q); todo.push(Q); }
      }
      { const h = x.hojas[0]; let c = 0; if (p.abre[0]) porSegmento(h, h.z0 + 0.1, () => { c += Math.hypot(S[2] - S[0], S[3] - S[1]); }); x.a = p.ajustes(p.mide ? medir(h, c * p.pared) : null); }
      const L = todo.map((P) => ({ ...sinIndice(P), d: P.dentro })), N = L.reduce((s, q) => s + q.p.length, 0), g = x.geo = new THREE.BufferGeometry(), a = new Float32Array(N), b = new Float32Array(N), c = new Float32Array(N / 3); let o = 0;
      for (const q of L) { a.set(q.p, o); b.set(q.n, o); if (q.d) c.fill(1, o / 3, (o + q.p.length) / 3); o += q.p.length; }
      pon(g, 'position', a, 3); pon(g, 'normal', b, 3); pon(g, 'aIn', c, 1); x.propia = true;
      if (macizos.length) {                                            // costillas y tabiques: macizos, con sus capas de techo y suelo
        const C = juntar(macizos); x.cerrado = cierra(C, x.a); x.geoEsc = new THREE.BufferGeometry(); pon(x.geoEsc, 'position', C.pos, 3); x.geoEsc.setIndex(new THREE.BufferAttribute(C.idx, 1)); x.escPropia = true;
      }
    }
    const den = Math.max(0, Math.min(1, x.a.relleno)); x.giro = x.a.patron === 'giroide' ? 1 : 0;
    x.paso = den > 0.005 ? (x.giro ? 3.0915 : 2) * lw / den : 1e4;       // separación entre líneas para ese relleno
    if (!x.geo.boundingBox) x.geo.computeBoundingBox(); if (!x.geo.boundingSphere) x.geo.computeBoundingSphere();
    return x;
  }
  const juntar = (L) => { const pos = new Float32Array(L.reduce((s, q) => s + q.pos.length, 0)), idx = new Uint32Array(L.reduce((s, q) => s + q.idx.length, 0)); let a = 0, b = 0; for (const q of L) { pos.set(q.pos, a); for (let k = 0; k < q.idx.length; k++) idx[b + k] = q.idx[k] + a / 3; a += q.pos.length; b += q.idx.length; } return { pos, idx }; };
  const soltar = (x) => { if (x.propia) x.geo.dispose(); if (x.escPropia) x.geoEsc.dispose(); if (x.mat) x.mat.dispose(); };
  function vaciar() {
    parar(); for (const x of it.values()) soltar(x);
    it.clear(); for (const k of ['macizo', 'hoja', 'arriba', 'borde']) if (T[k]) { T[k].geo.dispose(); G.remove(T[k].mesh); T[k] = null; }
    if (T.sop) { T.sop.geometry.dispose(); G.remove(T.sop); T.sop = null; }
  }
  function quitar() { turno++; clearTimeout(espera); espera = 0; vaciar(); }
  /* piezas = [{id, color, v, i, M, H, W, a, real, geo, abre, dentro, x, y (centro de su cama)}]. Se preparan a ratos, sin parar la página; cuando están todas,
     sustituyen a las de antes: antes() y, ya puestas, hecho(Map de piezas) */
  function montar(piezas, antes, hecho) {
    const mia = ++turno, L = []; clearTimeout(espera); let k = 0;
    const rato = () => {
      if (mia !== turno) { for (const x of L) soltar(x); return; }
      const t0 = performance.now();
      while (k < piezas.length && performance.now() - t0 < 14) { const p = piezas[k++]; try { const x = preparar(p); x.p = p; L.push(x); } catch (err) { console.warn('cama de', p.id, err); } }
      if (k < piezas.length) espera = setTimeout(rato, 0); else { espera = 0; antes(); poner(piezas, L); hecho(it); }
    };
    rato();
  }
  function poner(piezas, L) {
    const era = n > 1 && i < n && it.size ? i * capa : null; vaciar();
    capa = L.length ? L[0].a.capa : 0.2; U.uCapa.value = capa; H = Math.max(capa, ...piezas.map((p) => p.H)); n = Math.max(1, Math.ceil(H / capa - 1e-6));
    T.macizo = new Tiras(matMacizo, 2); T.hoja = new Tiras(matHoja, 2); T.arriba = new Tiras(matHoja, 2); T.borde = new Tiras(matBorde, -1); const V = [];
    for (const x of L) {
      const p = x.p, m = x.mat = materialPiel(p.color, p.H, Math.max(12, 0.7 * p.W), x.hojas.length > 0); m.clippingPlanes = [plano]; m.userData.keep = true; x.p = null;
      const mesh = x.mesh = new THREE.Mesh(x.geo, m); if (x.M) { mesh.matrixAutoUpdate = false; mesh.matrix.copy(x.M); }
      mesh.userData = { id: p.id, kind: p.kind, group: p.group, sharedGeo: true, part: 'bed' }; it.set(p.id, x);
      if (x.geoEsc) { const w = x.esc = new THREE.Mesh(x.geoEsc, matEsc); if (x.M) { w.matrixAutoUpdate = false; w.matrix.copy(x.M); } w.renderOrder = 1; w.visible = false; w.userData = { part: 'stencil', sharedGeo: true }; w.raycast = () => {}; }
      for (const s of x.hojas) pared(s, Math.min(p.H, s.z1) - 0.03, T.arriba, Math.min(p.H, s.z1), s);        // el canto de arriba, ya abierto
      if (x.a.borde > 0) borde(x, x.cerrado && !x.hojas.length ? x.cerrado : x.hojas[0], T.borde);
      if (x.a.soportes) { const P = x.hojas[0] || x.cerrado; P.caja = P.caja || cajaDe(P); soportes(x, P, V); }
    }
    T.macizo.mesh.onAfterRender = (r) => r.clearStencil();
    T.arriba.listo(); T.borde.listo();
    if (V.length) { const g = new THREE.BufferGeometry(); pon(g, 'position', new Float32Array(V), 3); g.computeVertexNormals(); T.sop = new THREE.Mesh(g, matSop); T.sop.raycast = () => {}; T.sop.userData = { part: 'stencil', sharedGeo: true }; G.add(T.sop); }
    for (const k of ['macizo', 'hoja', 'arriba', 'borde']) { T[k].mesh.userData.sharedGeo = true; G.add(T[k].mesh); }
    corte(era != null ? era / capa : n);
  }
  return {
    montar, corte, animar, parar, quitar, plano, get n() { return n; }, get i() { return i; }, get capa() { return capa; }, get alto() { return H; }, get anima() { return raf > 0; }, get espera() { return !!espera; },
    alAnimar: (fn) => { alAnimar = fn; },
  };
}
