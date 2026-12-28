// Taller de aviones RC — DOBLADO de las piezas de foamboard (docs/avion/specs/foam_fold_spec.md): matemática pura, sin DOM ni three.js
// (se prueba con node: docs/avion/tests/test_foldgeo.mjs). Las matrices son de 16 números POR FILAS, como las del contrato.
// Una pieza = caras planas unidas por pliegues (árbol desde «root»). Cada cara sólo gira: nunca se estira.

// ------------------------------------------------------------------ matrices y giros
export const I4 = () => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
export function mul(a, b) {
  const o = new Array(16);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) o[r * 4 + c] = a[r * 4] * b[c] + a[r * 4 + 1] * b[4 + c] + a[r * 4 + 2] * b[8 + c] + a[r * 4 + 3] * b[12 + c];
  return o;
}
export const apply = (m, p) => [
  m[0] * p[0] + m[1] * p[1] + m[2] * p[2] + m[3], m[4] * p[0] + m[5] * p[1] + m[6] * p[2] + m[7], m[8] * p[0] + m[9] * p[1] + m[10] * p[2] + m[11]];
export const det3 = (m) => m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8]);
export const moved = (m, d, k = 1) => { const o = m.slice(); o[3] += d[0] * k; o[7] += d[1] * k; o[11] += d[2] * k; return o; };
// inversa de un movimiento rígido (con o sin espejo)
export const inv = (m) => { const o = [m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, 0, 0, 0, 1], t = apply(o, [m[3], m[7], m[11]]); o[3] = -t[0]; o[7] = -t[1]; o[11] = -t[2]; return o; };
export const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
export const ease = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
// tramo de tiempo de la pieza número r (0..1): empieza cuando le toca y dura w
export const win = (x, r, w) => clamp01((x - r * (1 - w)) / w);

// giro de «deg» grados (mano derecha) alrededor de la recta p→q a la altura w
export function hingeRot(h, deg) {
  const dx = h.q[0] - h.p[0], dy = h.q[1] - h.p[1], L = Math.hypot(dx, dy) || 1, x = dx / L, y = dy / L;
  const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), k = 1 - c, w = h.w || 0;
  const m = [c + x * x * k, x * y * k, y * s, 0, x * y * k, c + y * y * k, -x * s, 0, -y * s, x * s, c, 0, 0, 0, 0, 1];
  const P = [h.p[0], h.p[1], w], R = apply(m, P);
  m[3] = P[0] - R[0]; m[7] = P[1] - R[1]; m[11] = P[2] - R[2];
  return m;
}
function quatOf(m) {                                                  // (m: giro propio, por filas)
  const t = m[0] + m[5] + m[10]; let q;
  if (t > 0) { const s = Math.sqrt(t + 1) * 2; q = [(m[9] - m[6]) / s, (m[2] - m[8]) / s, (m[4] - m[1]) / s, s / 4]; }
  else if (m[0] > m[5] && m[0] > m[10]) { const s = Math.sqrt(1 + m[0] - m[5] - m[10]) * 2; q = [s / 4, (m[1] + m[4]) / s, (m[2] + m[8]) / s, (m[9] - m[6]) / s]; }
  else if (m[5] > m[10]) { const s = Math.sqrt(1 + m[5] - m[0] - m[10]) * 2; q = [(m[1] + m[4]) / s, s / 4, (m[6] + m[9]) / s, (m[2] - m[8]) / s]; }
  else { const s = Math.sqrt(1 + m[10] - m[0] - m[5]) * 2; q = [(m[2] + m[8]) / s, (m[6] + m[9]) / s, s / 4, (m[4] - m[1]) / s]; }
  const n = Math.hypot(...q) || 1;
  return q.map((v) => v / n);
}
function rotOf([x, y, z, w]) {
  return [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0, 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0,
    2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0, 0, 0, 0, 1];
}
function slerp(a, b, t) {
  let d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
  if (d < 0) { b = b.map((v) => -v); d = -d; }
  let u = 1 - t, v = t;
  if (d < 0.9995) { const th = Math.acos(d), s = Math.sin(th); u = Math.sin((1 - t) * th) / s; v = Math.sin(t * th) / s; }
  const q = a.map((x, i) => x * u + b[i] * v), n = Math.hypot(...q) || 1;
  return q.map((x) => x / n);
}
const FLIP = [-1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
/* de la postura A a la B (movimientos rígidos; el espejo, si lo hay, va dentro de las dos): gira por el camino corto y el punto «c» de la
   pieza (su centro) va en línea recta. Así nunca se deforma por el camino. */
export function mixRigid(A, B, t, c = [0, 0, 0]) {
  if (t <= 0) return A.slice();
  if (t >= 1) return B.slice();
  const mir = det3(B) < 0;
  if (mir !== det3(A) < 0) return t < 0.5 ? A.slice() : B.slice();    // (mano cambiada: no hay camino rígido; ver matchHand)
  const a = mir ? mul(A, FLIP) : A, b = mir ? mul(B, FLIP) : B;
  let m = rotOf(slerp(quatOf(a), quatOf(b), t));
  if (mir) m = mul(m, FLIP);
  const pa = apply(A, c), pb = apply(B, c), r = apply(m, c);
  for (let i = 0; i < 3; i++) m[i * 4 + 3] = pa[i] + (pb[i] - pa[i]) * t - r[i];
  return m;
}
// una placa plana dada la vuelta ocupa el mismo sitio: si la plancha y el avión tienen distinta «mano», se le da la vuelta en la plancha
export function matchHand(A, B, t) {
  return det3(A) < 0 === det3(B) < 0 ? A : mul(A, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, t, 0, 0, 0, 1]);
}

// ------------------------------------------------------------------ la pieza: árbol de caras
const built = new WeakMap();
export function buildPart(part) {
  if (part && part.isBuilt) return part;
  const had = built.get(part);
  if (had) return had;
  const facets = part.facets || [], byId = new Map(facets.map((f, i) => [f.id, { f, i }]));
  const kids = new Map(), bad = [];
  for (const h of part.hinges || []) {
    if (!byId.has(h.a) || !byId.has(h.b)) { bad.push(`${h.id}: cara desconocida`); continue; }
    if (!kids.has(h.a)) kids.set(h.a, []);
    kids.get(h.a).push(h);
  }
  const root = byId.has(part.root) ? part.root : facets[0] && facets[0].id, seq = [], parent = new Map(), seen = new Set([root]), stack = [root];
  while (stack.length) {
    const id = stack.shift();
    for (const h of kids.get(id) || []) {
      if (seen.has(h.b)) { bad.push(`${h.id}: ciclo en ${h.b}`); continue; }
      seen.add(h.b); parent.set(h.b, h); seq.push(h); stack.push(h.b);
    }
  }
  for (const f of facets) if (!seen.has(f.id)) bad.push(`${f.id}: cara suelta`);
  const folds = seq.filter((h) => Math.abs(h.angle) > 1e-6), orders = [...new Set(folds.map((h) => h.order || 0))].sort((a, b) => a - b);
  const pts = [], box = [Infinity, Infinity, -Infinity, -Infinity]; let t = 0;
  facets.forEach((f, i) => {
    t = Math.max(t, f.w[1]);
    for (const [u, v] of f.outline) {
      pts.push([i, u, v, f.w[0]], [i, u, v, f.w[1]]);
      box[0] = Math.min(box[0], u); box[1] = Math.min(box[1], v); box[2] = Math.max(box[2], u); box[3] = Math.max(box[3], v);
    }
  });
  const bp = { isBuilt: true, part, byId, root, seq, parent, orders, folds, bad, pts, box, t, center: [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, t / 2], index: (id) => (byId.has(id) ? byId.get(id).i : -1) };
  built.set(part, bp);
  return bp;
}
/* cuánto lleva doblado cada pliegue (0..1). f = número: los pliegues van por turnos («order») y se solapan un poco;
   f = {idPliegue: 0..1, rest: valor de los demás}: cada uno por su cuenta */
export function hingeAmount(part, h, f) {
  const bp = buildPart(part);
  if (f && typeof f === 'object') return f[h.id] ?? f.rest ?? 0;
  const n = bp.orders.length, k = bp.orders.indexOf(h.order || 0);
  if (f <= 0 || k < 0) return 0;
  if (f >= 1) return 1;
  const w = 1 / (1 + (n - 1) * 0.7);
  return ease((f - k * w * 0.7) / w);
}
/* matriz de cada cara en el plano de la pieza (mismo orden que part.facets). opts.move = {idPliegue: grados} para mover un mando */
export function facetMatrices(part, f = 0, opts = {}) {
  const bp = buildPart(part), out = bp.part.facets.map(() => I4());
  for (const h of bp.seq) {
    const deg = (h.angle || 0) * hingeAmount(bp, h, f) + (opts.move && opts.move[h.id] || 0), A = out[bp.index(h.a)];
    out[bp.index(h.b)] = Math.abs(deg) < 1e-9 ? A.slice() : mul(A, hingeRot(h, deg));
  }
  return out;
}
// caja (mundo) y punto más bajo de la pieza con la matriz M y sus caras ya giradas
export function poseBox(part, M, mats, box = null) {
  const bp = buildPart(part), b = box || [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity], W = mats.map((m) => mul(M, m));
  for (const [i, u, v, w] of bp.pts) {
    const p = apply(W[i], [u, v, w]);
    for (let k = 0; k < 3; k++) { if (p[k] < b[k]) b[k] = p[k]; if (p[k] > b[k + 3]) b[k + 3] = p[k]; }
  }
  return b;
}

// ------------------------------------------------------------------ dónde está cada copia
// las planchas repartidas en una rejilla sobre la mesa, centradas en «center» = [x, y] a la altura z
export function layoutSheets(sheets, center = [0, 0], z = 0, aspect = 1.6) {
  const n = sheets.length || 1, cw = Math.max(1, ...sheets.map((s) => +s.w)), ch = Math.max(1, ...sheets.map((s) => +s.h)), gap = 0.09 * Math.max(cw, ch);
  let nc = n, best = Infinity;
  for (let c = 1; c <= n; c++) {
    const r = Math.ceil(n / c), W = c * cw + (c - 1) * gap, H = r * ch + (r - 1) * gap, k = Math.max(W / aspect, H);
    if (k < best - 1e-6) { best = k; nc = c; }
  }
  const nr = Math.ceil(n / nc), W = nc * cw + (nc - 1) * gap, H = nr * ch + (nr - 1) * gap;
  return { center: center.slice(), z, w: W, h: H, at: sheets.map((s, i) => [center[0] - W / 2 + (i % nc) * (cw + gap) + (cw - s.w) / 2, center[1] + H / 2 - ch - Math.floor(i / nc) * (ch + gap) + (ch - s.h) / 2, z]) };
}
export const SPREAD = 1.32;                                           // cuánto se abren las piezas al separarlas de su plancha
export const sheetPose = (copy, L, t = 5) => matchHand(moved(copy.sheet.M, L.at[copy.sheet.i] || [L.center[0], L.center[1], L.z]), copy.M, t);
/* postura de la copia (matriz de su cara «root») según la parada: 0 plancha · 1 separada · 2 doblada · 3 pegada en el avión.
   opts: {layout, mats (caras giradas), separate 0..1, dir (por dónde entra), approach (mm), hop (mm que salta)} */
export function copyMatrix(part, copy, stage, opts = {}) {
  const bp = buildPart(part), L = opts.layout, mounted = opts.separate ? moved(copy.M, copy.explode || [0, 0, 0], opts.separate) : copy.M;
  if (stage >= 3 || !L) return mounted.slice();
  const s0 = sheetPose(copy, L, bp.t);
  if (stage <= 0) return s0;
  const c0 = apply(s0, bp.center), k = ease(stage), hop = opts.hop ?? 60;
  // se levanta de la plancha y se aparta (todas las piezas se abren desde el centro: no se pisan)
  let table = moved(s0, [(c0[0] - L.center[0]) * (SPREAD - 1) * k, (c0[1] - L.center[1]) * (SPREAD - 1) * k, 0]);
  if (opts.mats) table = moved(table, [0, 0, L.z - poseBox(bp, table, opts.mats)[2]]);   // apoyada en la mesa aunque se doble hacia abajo
  if (stage < 1) table = moved(table, [0, 0, Math.sin(Math.PI * k) * hop]);
  if (stage <= 2) return table;
  return flight(bp, table, mounted, stage - 2, opts);
}
// vuelo de la mesa al avión: primero hasta delante de su sitio y al final entra recta por «dir»
export function flight(part, from, M, e, opts = {}) {
  const bp = buildPart(part);
  if (e >= 1) return M.slice();
  const d = opts.dir || [0, 0, 1], n = Math.hypot(...d) || 1, near = moved(M, d.map((v) => v / n), opts.approach ?? 120), K = 0.68;
  if (e >= K) return moved(M, d.map((v) => v / n), (opts.approach ?? 120) * (1 - ease((e - K) / (1 - K))));
  const u = ease(e / K), m = mixRigid(from, near, u, bp.center);
  m[11] += Math.sin(Math.PI * u) * (opts.hop ?? 60);
  return m;
}

// ------------------------------------------------------------------ mallas (números; la triangulación la da quien llama: three.js o la prueba)
const area = (P) => { let a = 0; for (let i = 0, j = P.length - 1; i < P.length; j = i++) a += P[j][0] * P[i][1] - P[i][0] * P[j][1]; return a / 2; };
export const cleanRing = (P) => { const o = []; for (const p of P) { const l = o[o.length - 1]; if (!l || Math.hypot(p[0] - l[0], p[1] - l[1]) > 1e-4) o.push([p[0], p[1]]); } while (o.length > 1 && Math.hypot(o[0][0] - o[o.length - 1][0], o[0][1] - o[o.length - 1][1]) <= 1e-4) o.pop(); return o; };
const distSeg = (p, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy, t = L ? clamp01(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L) : 0; return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy); };
// ¿el tramo a–b del contorno de la cara está en un pliegue suyo? → el pliegue
export function edgeHinge(bp, fid, a, b, tol = 0.12) {
  for (const h of bp.part.hinges || []) if ((h.a === fid || h.b === fid) && distSeg(a, h.p, h.q) < tol + (h.gap || 0) && distSeg(b, h.p, h.q) < tol + (h.gap || 0)) return h;
  return null;
}
export const COL = { paper: [1, 1, 1], bare: [0.98, 0.84, 0.56], inner: [0.93, 0.8, 0.58], foam: [0.95, 0.72, 0.36], cut: [0.96, 0.47, 0.2], line: [0.16, 0.18, 0.21],
  score: [0.1, 0.42, 0.95], bfold: [0.6, 0.15, 0.85], bevel: [0.88, 0.2, 0.17], curve: [0.45, 0.62, 0.85], hinge: [0.95, 0.25, 0.55] };
/* cantos a inglete que manda el servidor (`bevels`: {p, q, deg, w} = desde qué papel se abre el corte): el contorno de la cara a la altura z.
   (la V de la bisagra de un mando y la tira del borde de ataque; las mismas cuentas que part_geo de foam_guide.py) */
function ringAt(f, ring, z) {
  const P = ring.map((p) => p.slice());
  for (const b of f.bevels || []) {
    const dx = b.q[0] - b.p[0], dy = b.q[1] - b.p[1], L = Math.hypot(dx, dy) || 1; let n = [-dy / L, dx / L];
    const on = ring.map((v) => distSeg(v, b.p, b.q) < 0.3), h = ring.map((v) => (v[0] - b.p[0]) * n[0] + (v[1] - b.p[1]) * n[1]);
    if (!on.some(Boolean) || on.every(Boolean)) continue;
    if (h.reduce((a, v) => a + v, 0) < 0) { n = [-n[0], -n[1]]; h.forEach((v, i) => { h[i] = -v; }); }
    const k = Math.min(Math.tan(b.deg * Math.PI / 180) * Math.abs(z - b.w), 0.9 * Math.max(...h));
    on.forEach((v, i) => { if (v) { P[i][0] += n[0] * k; P[i][1] += n[1] * k; } });
  }
  return P;
}
/* malla de la pieza SIN doblar: {pos, nor, col, bone, paper:[…índices], foam:[…]} y líneas {lpos, lcol, lbone}. «bone» = nº de cara.
   Papel en las dos caras; el canto es espuma (naranja claro) y el canto de un pliegue abierto, más fuerte. tri(contorno, huecos) → triángulos */
export function partMesh(part, tri) {
  const bp = buildPart(part), o = { pos: [], nor: [], col: [], bone: [], paper: [], foam: [], bare: [], lpos: [], lcol: [], lbone: [] };
  const vert = (p, n, c, b) => { o.pos.push(...p); o.nor.push(...n); o.col.push(...c); o.bone.push(b); return o.bone.length - 1; };
  const line = (a, b, c, k) => { o.lpos.push(...a, ...b); o.lcol.push(...c, ...c); o.lbone.push(k, k); };
  bp.part.facets.forEach((f, fi) => {
    let R = cleanRing(f.outline); if (R.length < 3) return;
    if (area(R) < 0) R = R.reverse();
    const H = (f.holes || []).map(cleanRing).filter((h) => h.length > 2).map((h) => (area(h) > 0 ? h.reverse() : h)), [w0, w1] = f.w, thin = w1 - w0 < 1.01;
    const all = [...R, ...H.flat()], T = tri(R, H), cut = f.bevels && f.bevels.length && !thin, lift = (z) => (cut ? [...ringAt(f, R, z), ...H.flat()] : all), A0 = lift(w0), A1 = lift(w1);
    for (const [w, nz, c] of [[w1, 1, f.bare ? COL.bare : thin && w1 < bp.t - 0.5 ? COL.inner : COL.paper], [w0, -1, thin && w0 > 0.5 ? COL.inner : COL.paper]]) {
      const base = o.bone.length;
      for (const [u, v] of w === w1 ? A1 : A0) vert([u, v, w], [0, 0, nz], c, fi);
      for (let [a, b, d] of T) {
        const s = (all[b][0] - all[a][0]) * (all[d][1] - all[a][1]) - (all[b][1] - all[a][1]) * (all[d][0] - all[a][0]);
        if (s * nz < 0) [b, d] = [d, b];
        (f.bare && nz > 0 ? o.bare : o.paper).push(base + a, base + b, base + d);      // (bare: a esa cara ya se le quitó el papel; se ve la espuma)
      }
    }
    for (const ring of [R, ...H]) for (let i = 0; i < ring.length; i++) {
      const a = ring[i], b = ring[(i + 1) % ring.length], z = ring[(i + ring.length - 1) % ring.length], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, n = [(b[1] - a[1]) / L, -(b[0] - a[0]) / L, 0];
      const h = ring === R ? edgeHinge(bp, f.id, a, b) : null, c = thin ? COL.paper : h ? COL.cut : COL.foam, m = (i + 1) % ring.length, on = ring === R && cut;
      const a0 = on ? A0[i] : a, b0 = on ? A0[m] : b, a1 = on ? A1[i] : a, b1 = on ? A1[m] : b;          // (canto a inglete: arriba y abajo no caen en el mismo sitio)
      if (on) { const u = [b0[0] - a0[0], b0[1] - a0[1]], g = [a1[0] - a0[0], a1[1] - a0[1], w1 - w0], q = [u[1] * g[2], -u[0] * g[2], u[0] * g[1] - u[1] * g[0]], l = Math.hypot(...q); if (l > 1e-6) { n[0] = q[0] / l; n[1] = q[1] / l; n[2] = q[2] / l; } }
      const k = vert([a0[0], a0[1], w0], n, c, fi);
      vert([b0[0], b0[1], w0], n, c, fi); vert([b1[0], b1[1], w1], n, c, fi); vert([a1[0], a1[1], w1], n, c, fi);
      (thin ? o.paper : o.foam).push(k, k + 1, k + 2, k, k + 2, k + 3);
      if (h) {                                                        // la línea del pliegue, del color de los planos, en el papel que queda entero
        const hw = Math.abs(h.w - w0) <= Math.abs(h.w - w1) ? w0 : w1, hc = COL[h.kind] || COL.score;
        const E = [[...a0, w0], [...b0, w0]], F = [[...a1, w1], [...b1, w1]], [P, Q] = hw === w0 ? [E, F] : [F, E];
        line(P[0], P[1], hc, fi);
        if (!thin) line(Q[0], Q[1], hc, fi);
      } else { line([a0[0], a0[1], w0], [b0[0], b0[1], w0], COL.line, fi); if (!thin) line([a1[0], a1[1], w1], [b1[0], b1[1], w1], COL.line, fi); }
      const d0 = [a[0] - z[0], a[1] - z[1]], l0 = Math.hypot(...d0) || 1, cs = (d0[0] * (b[0] - a[0]) + d0[1] * (b[1] - a[1])) / l0 / L;
      if (!thin && cs < 0.9) line([a0[0], a0[1], w0], [a1[0], a1[1], w1], COL.line, fi);
    }
  });
  return o;
}
// cordón de pegamento: tubo cuadrado de radio r a lo largo de pts (3D); se añade a {pos, bone, col, idx}
export function gluePath(o, pts, r, col, bone) {
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], b = pts[i + 1], d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L = Math.hypot(...d);
    if (L < 1e-6) continue;
    const u = d.map((v) => v / L), h = Math.abs(u[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
    let n = [u[1] * h[2] - u[2] * h[1], u[2] * h[0] - u[0] * h[2], u[0] * h[1] - u[1] * h[0]]; const l = Math.hypot(...n); n = n.map((v) => v / l);
    const m = [u[1] * n[2] - u[2] * n[1], u[2] * n[0] - u[0] * n[2], u[0] * n[1] - u[1] * n[0]], k = o.bone.length;
    for (const [q, s] of [[a, -1], [b, 1]]) for (const [x, y] of [[1, 1], [-1, 1], [-1, -1], [1, -1]]) {
      for (let j = 0; j < 3; j++) o.pos.push(q[j] + u[j] * s * r * 0.5 + (n[j] * x + m[j] * y) * r);
      o.col.push(...col); o.bone.push(bone);
    }
    for (let j = 0; j < 4; j++) { const e = (j + 1) % 4; o.idx.push(k + j, k + e, k + 4 + e, k + j, k + 4 + e, k + 4 + j); }
    o.idx.push(k, k + 2, k + 1, k, k + 3, k + 2, k + 4, k + 5, k + 6, k + 4, k + 6, k + 7);
  }
  return o;
}
export const isZone = (pts) => pts.length > 3 && Math.hypot(pts[0][0] - pts[pts.length - 1][0], pts[0][1] - pts[pts.length - 1][1], pts[0][2] - pts[pts.length - 1][2]) < 0.01;
// punto medio de una línea (o centro de una zona): ahí va la letra
export function midPoint(pts) {
  if (isZone(pts)) { const n = pts.length - 1, s = [0, 0, 0]; for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) s[k] += pts[i][k] / n; return s; }
  let L = 0; const l = [];
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], pts[i][2] - pts[i - 1][2]); l.push(d); L += d; }
  let a = L / 2;
  for (let i = 0; i < l.length; i++) { if (a <= l[i] || i === l.length - 1) { const t = l[i] ? a / l[i] : 0; return pts[i].map((v, k) => v + (pts[i + 1][k] - v) * t); } a -= l[i]; }
  return pts[0].slice();
}

// ------------------------------------------------------------------ comprobación de una respuesta del servidor
const segDist = (p, P) => { let m = Infinity; if (P.length === 1) return Math.hypot(p[0] - P[0][0], p[1] - P[0][1], p[2] - P[0][2]); for (let i = 0; i + 1 < P.length; i++) { const a = P[i], b = P[i + 1], d = [0, 1, 2].map((k) => b[k] - a[k]), L = d[0] ** 2 + d[1] ** 2 + d[2] ** 2, t = L ? clamp01(((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1] + (p[2] - a[2]) * d[2]) / L) : 0; m = Math.min(m, Math.hypot(...[0, 1, 2].map((k) => p[k] - a[k] - t * d[k]))); } return m; };
export function selfTest(data) {
  const bad = [], warn = [], st = { parts: 0, copies: 0, hinges: 0, joints: (data.joints || []).length, stretch: 0, plan: 0, open: 0, mount: 0, joint: 0 };
  const copies = new Map();
  for (const part of data.parts || []) {
    const bp = buildPart(part); st.parts++; st.hinges += bp.seq.length;
    for (const b of bp.bad) bad.push(`${part.id} ${b}`);
    const zero = facetMatrices(bp, 0), id = I4();
    for (const m of zero) for (let i = 0; i < 16; i++) st.plan = Math.max(st.plan, Math.abs(m[i] - id[i]));
    for (const f of [0.2, 0.5, 0.8, 1]) {
      const M = facetMatrices(bp, f);
      M.forEach((m) => { for (let a = 0; a < 3; a++) for (let b = a; b < 3; b++) { const d = m[a] * m[b] + m[4 + a] * m[4 + b] + m[8 + a] * m[8 + b]; st.stretch = Math.max(st.stretch, Math.abs(d - (a === b ? 1 : 0))); } });
      for (const h of bp.seq) for (const p of [h.p, h.q]) { const x = [p[0], p[1], h.w || 0], A = apply(M[bp.index(h.a)], x), B = apply(M[bp.index(h.b)], x); st.open = Math.max(st.open, Math.hypot(A[0] - B[0], A[1] - B[1], A[2] - B[2])); }
    }
    for (const c of part.copies || []) {
      st.copies++; if (copies.has(c.id)) bad.push(`copia repetida ${c.id}`);
      const mats = facetMatrices(bp, 1), W = copyMatrix(bp, c, 3); copies.set(c.id, { bp, c, mats });
      for (let i = 0; i < 16; i++) st.mount = Math.max(st.mount, Math.abs(W[i] - c.M[i]));
      if (Math.abs(Math.abs(det3(c.M)) - 1) > 1e-3) bad.push(`${c.id}: M no es rígida`);
      if (det3(c.M) < 0 !== det3(c.sheet.M) < 0) (bp.folds.length ? bad : warn).push(`${c.id}: en la plancha y en el avión no tiene la misma mano`);
    }
  }
  for (const j of data.joints || []) {
    const P = ['a', 'b'].map((s) => { const e = j[s], C = e && copies.get(e.copy); if (!C || C.bp.index(e.facet) < 0) { bad.push(`${j.id}: ${s} no existe`); return null; } const M = mul(C.c.M, C.mats[C.bp.index(e.facet)]); return e.pts.map((p) => apply(M, p)); });
    if (P[0] && P[1]) { const d = Math.max(...P[0].map((p) => segDist(p, P[1])), ...P[1].map((p) => segDist(p, P[0]))); st.joint = Math.max(st.joint, d); if (d > 1.5) bad.push(`${j.id} (${j.letter}): las dos partes quedan a ${d.toFixed(1)} mm`); }
  }
  const seen = new Map();
  for (const s of data.steps || []) for (const c of s.copies || []) { if (!copies.has(c)) bad.push(`paso ${s.n}: ${c} no existe`); seen.set(c, (seen.get(c) || 0) + 1); }
  for (const c of copies.keys()) if (seen.get(c) !== 1) bad.push(`${c} sale en ${seen.get(c) || 0} pasos`);
  if (st.plan > 1e-9) bad.push('doblado 0 no es el plano');
  if (st.stretch > 1e-9) bad.push('alguna cara se estira');
  if (st.open > 1e-6) bad.push(`un pliegue se abre ${st.open.toFixed(3)} mm`);
  return { ok: !bad.length, bad, warn, stats: st };
}
