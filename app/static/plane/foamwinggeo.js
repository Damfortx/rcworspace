// Taller de aviones RC — alas de FOAMBOARD nuevas: el corte del ala calculado EN EL NAVEGADOR, para que al cambiar de perfil el dibujo
// responda al instante; en cuanto contesta el servidor (POST /api/plane/foam/wings, mech3d/foam_wing.py) mandan sus números y su dibujo.
// Son las mismas cuentas que `classify`, `recommend`, `_raw`, `ctl`, `plate_face`, `cut` y `fidelity` de ese archivo: si allí cambian, aquí también
// (test_foamwings_ui.py geo compara los dos cortes). Sin DOM ni three.js. mm; x del borde de ataque a la cola, z hacia arriba.
import { surf, chordAt, xleAt, sectionRes, ctrlList, shapeOf, tipLen, isFW } from './geom.js?v=3';

export const FAMILY = { skin: 'ft_fold', shells: 'ft_fold', reflex: 'ft_fold', solid: 'kfm2', kfm: 'kfm2', ft_fold: 'ft_fold', kfm2: 'kfm2', flat: 'flat' };
export const NEW = ['skin', 'shells', 'reflex', 'solid', 'kfm'];
const FEATHER = 0.8, ROD = 3, MARGIN = 5;
const teMin = (c) => Math.min(1.5, Math.max(0.8, 0.012 * c));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

function interp(x, X, Y) {
  const n = X.length - 1;
  if (x <= X[0]) return Y[0];
  if (x >= X[n]) return Y[n];
  let lo = 0, hi = n;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (X[m] <= x) lo = m; else hi = m; }
  return Y[lo] + (x - X[lo]) / (X[hi] - X[lo] || 1) * (Y[hi] - Y[lo]);
}
const uniq = (a) => [...a].sort((p, q) => p - q).filter((v, i, s) => i === 0 || v - s[i - 1] > 1e-9);
const line = (P) => {                                                  // recta por mínimos cuadrados: [pendiente, ordenada]
  let sx = 0, sy = 0, xx = 0, xy = 0; const n = P.length;
  for (const [x, y] of P) { sx += x; sy += y; xx += x * x; xy += x * y; }
  const m = (n * xy - sx * sy) / (n * xx - sx * sx || 1);
  return [m, (sy - m * sx) / n];
};
const median = (a) => { const s = [...a].sort((p, q) => p - q), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };

// ------------------------------------------------------------------ qué clase de perfil es (por su forma, no por su nombre)
export function classify(res) {
  const N = 401, g = Array.from({ length: N }, (_, i) => i / (N - 1)), zu = g.map((x) => interp(x, res.xs, res.up)), zl = g.map((x) => interp(x, res.xs, res.lo));
  const th = g.map((_, i) => zu[i] - zl[i]), m = g.map((_, i) => (zu[i] + zl[i]) / 2);
  const T = Math.max(...th), cam = m.reduce((a, v) => (Math.abs(v) > Math.abs(a) ? v : a), 0);
  const P = g.map((x, i) => [x, zl[i]]).filter(([x]) => x >= 0.25 && x <= 0.95), a = line(P), dev = Math.max(...P.map(([x, z]) => Math.abs(z - a[0] * x - a[1])));
  const i0 = g.findIndex((x) => x >= 0.12), i1 = g.findIndex((x) => x >= 0.98);
  let hollow = -1; for (let i = i0; i < i1; i++) hollow = Math.max(hollow, zl[i] - (zl[i0] + (zl[i1] - zl[i0]) * (g[i] - g[i0]) / (g[i1] - g[i0])));
  const slope = (lo, hi) => line(g.map((x, i) => [x, m[i]]).filter(([x]) => x > lo && x < hi))[0], sTe = slope(0.9, 1.01), sMid = slope(0.6, 0.8);
  const c = Math.abs(cam) < 0.004 ? 'symmetric' : sTe - sMid > 0.012 && cam < 0.03 ? 'reflex' : hollow > 0.012 ? 'hollow' : dev < 0.0012 && Math.abs(a[0]) < 0.045 ? 'flat' : 'semi';
  return { class: c, thick_pct: 100 * T, camber_pct: 100 * cam };
}

// lo que hace falta de un ala para cortarla: cuerda, perfil y mando en el 40 % de la semiala (donde corta el servidor)
export function station(d, kind, getAf, f, airfoil = null) {
  const D = airfoil ? { ...d, [kind]: { ...d[kind], airfoil } } : d, S = surf(D, kind), ell = shapeOf(D[kind]) === 'elliptic' && !isFW(D), o = f.wing_opts || {}, sp = (D[kind].spars || [])[0];
  let ctl = []; try { ctl = (ctrlList(D, kind, getAf) || []).filter((c) => c.te !== false); } catch { ctl = []; }
  const at = (y, straight) => {
    const u = y / S.L; let hinge = null;
    for (const c of ctl) if (c.sa <= y && y <= c.sb) hinge = Math.min(hinge ?? 1, c.hingeAt ? c.hingeAt(u) : c.hinge);
    const c = straight && ell ? (u < 0.5 ? chordAt(S, 0) + (chordAt(S, 0.5) - chordAt(S, 0)) * u / 0.5 : chordAt(S, 0.5) + (chordAt(S, 0.82) - chordAt(S, 0.5)) * (u - 0.5) / 0.32) : chordAt(S, u);
    return { y, c, hinge, res: sectionRes(D, kind, u, getAf) };
  };
  // con pieles, la punta curva va en una placa aparte (el ala elíptica, además, con bordes rectos por tramos); las placas llegan hasta la punta
  // el mando que corta la estación, en 13 sitios de extremo a extremo: con ellos se decide si va en cuña y dónde empieza su cara de abajo
  const mando = (y, end) => {
    const k = ctl.filter((c) => c.sa <= y && y <= c.sb).map((c) => ({ c, h: c.hingeAt ? c.hingeAt(y / S.L) : c.hinge })).sort((a, b) => a.h - b.h)[0]; if (!k) return null;
    const sa = k.c.sa, sb = Math.min(k.c.sb, end);
    return { sa, sb, at: Array.from({ length: 13 }, (_, i) => { const v = sa + (sb - sa) * i / 12, u = v / S.L, p = at(v, true), xh = (k.c.hingeAt ? k.c.hingeAt(u) : k.c.hinge) * p.c; return { y: v, c: p.c, res: p.res, xh, X: xleAt(S, u) + xh }; }) };
  };
  const tip = isFW(D) ? 0 : ell ? 0.18 * S.L : tipLen(D[kind], S.L), Lw = tip >= 12 ? S.L - tip : S.L;
  return { ...at(0.4 * Lw, true), ctl: mando(0.4 * Lw, Lw), plate: at(0.4 * S.L, false), nose: at(0.66 * Lw, true), root: chordAt(S, 0), cmax: Math.max(chordAt(S, 0), chordAt(S, 0.5), chordAt(S, 1)), L: S.L, sheet: f.sheet, rootRes: getAf(D[kind].airfoil),
    t: +f.thickness, paper: !!f.paper, peel: o.peel !== false && !!f.paper, spar: sp ? clamp(+sp.pos || 0.28, 0.08, 0.8) : 0.28, foamSpar: f.spar === 'foam_box' };
}

// técnica recomendada (la misma regla del servidor)
export function recommend(q) {
  const k = classify(q.rootRes); let T = 0; q.rootRes.xs.forEach((_, i) => { T = Math.max(T, q.rootRes.up[i] - q.rootRes.lo[i]); });
  const [lo, hi] = q.sheet.map((v) => v - 2 * MARGIN).sort((a, b) => a - b), n = (w) => (w <= lo ? Math.ceil(q.L / hi) : w <= hi ? Math.ceil(q.L / lo) : 99);   // (trozos por semiala según el ancho de la pieza)
  const id = T * q.root < 2 * q.t + 0.3 ? 'solid' : k.class === 'reflex' ? 'reflex' : k.class === 'symmetric' || n(2.03 * q.cmax) > n(1.06 * q.cmax) ? 'shells' : 'skin';
  return { id, class: k.class };
}

// ------------------------------------------------------------------ las dos pieles
function noseLayers({ c, res }, t) {
  let T = 0; res.xs.forEach((_, i) => { T = Math.max(T, c * (res.up[i] - res.lo[i])); });
  const at = c * (interp(t / c, res.xs, res.up) - interp(t / c, res.xs, res.lo));
  return (Math.min(2 * t, T) - at) / 2 <= 0.009 * c || 2 * t > 0.17 * c ? 1 : 2;
}
function rawSec(res, c, t, nl) {
  const n = 321, g = uniq([...Array.from({ length: n }, (_, i) => c * (1 - Math.cos(Math.PI * i / (n - 1))) / 2), t, Math.min(2 * t, 0.3 * c)]);
  const zu = g.map((x) => c * interp(x / c, res.xs, res.up)), zl = g.map((x) => c * interp(x / c, res.xs, res.lo)), T = g.map((_, i) => zu[i] - zl[i]);
  let im = 0; T.forEach((v, i) => { if (v > T[im]) im = i; });
  const miss = Math.max(0, 2 * t - T[im]), pad = Math.min(miss, 0.01 * c), need = miss ? T[im] + pad : 2 * t;
  const grow = (x) => Math.max(0, need - interp(x, g, T)) / 2, xn = nl * t;
  const e = g.map((x, i) => {
    if (x < xn) return grow(xn) * Math.sqrt(Math.max(x, 0) / xn);
    if (i > im) return miss ? pad / 2 * clamp(1 - (x - g[im]) / Math.max(0.45 * c, 1), 0, 1) : 0;
    return Math.max(need - T[i], 0) / 2;
  });
  const up = zu.map((z, i) => z + e[i]), lo = zl.map((z, i) => z - e[i]), B = up.map((z, i) => z - lo[i]);
  const cross = (h) => { for (let i = im + 1; i < g.length; i++) if (B[i] <= h) return g[i - 1] + (g[i] - g[i - 1]) * clamp((B[i - 1] - h) / Math.max(B[i - 1] - B[i], 1e-9), 0, 1); return c; };
  const xf = Math.min(cross(t + FEATHER), c - 2);
  const tl = g.map((x, i) => (x < xn ? 0 : x <= xf ? Math.min(t, B[i]) : Math.min(t, Math.max(B[i], teMin(c))))), tu = g.map((x, i) => (x < xn ? 0 : clamp(B[i] - t, FEATHER, t)));
  let xw = Math.min(cross(2 * t - 0.05), xf);
  if (miss > pad) xw = Math.min(xw, g[im]);
  return { g, zu, zl, up, lo, tu, tl, xn, xf, xw: Math.min(xw, xf), thin: miss > pad };
}

// mando en cuña (`_ctl_info` y `ctl` de foam_wing.py): null si es tan fino que la cara de abajo sola ya tiene la forma del ala
function wedge(q, t, nl, r, xh) {
  if (!q.ctl || xh == null) return null;
  const K = q.ctl.at, n = K.length, raws = K.map((k) => rawSec(k.res, k.c, t, nl));
  if (Math.max(...K.map((k, i) => raws[i].xf - k.xh)) < 1.5) return null;
  const grad = (f, i) => (i === 0 ? f(1) - f(0) : i === n - 1 ? f(n - 1) - f(n - 2) : (f(i + 1) - f(i - 1)) / 2);
  const need = K.map((k, i) => {
    const h = interp(k.xh, raws[i].g, raws[i].up.map((z, j) => z - raws[i].lo[j])), dy = grad((j) => K[j].y, i), dx = grad((j) => K[j].X, i);
    return Math.max(0.5 * h + 0.5, (0.47 * h + 0.3) * Math.hypot(dy, dx) / dy);
  });
  const up = (v) => Math.ceil(2 * v - 1e-6) / 2, d0 = up(need[0]), d1 = up(need[n - 1]), more = up(Math.max(0, Math.max(...need.map((v, i) => v - (d0 + (d1 - d0) * i / (n - 1)))) - 0.25));
  const f = clamp((q.y - q.ctl.sa) / Math.max(q.ctl.sb - q.ctl.sa, 1e-6), 0, 1), xb = q.c;
  return { xh, xb, xl: xh + d0 + more + (d1 - d0) * f, xt: Math.max(Math.min(Math.max(r.xf, xh + 10), xb - 3), Math.min(xh + 2, xb)) };
}

// varillas: [distancia al alma, +1 arriba / −1 abajo], las que llegan hasta este corte
function rodsAt(r, y, a) {
  if (!r || !r.kind || !r.n || !(y < r.len_mm)) return [];
  const up = r.up ?? Math.ceil(r.n / 2);
  return [...[-a, a].slice(0, up).map((dx) => [dx, 1]), ...[-a, a].slice(0, r.n - up).map((dx) => [dx, -1])];
}
const rodName = (r) => (r.kind === 'carbon' ? 'Varilla de carbono Ø3' : 'Brocheta de bambú Ø3');
const disc = (x, z) => Array.from({ length: 14 }, (_, i) => [x + ROD / 2 * Math.cos(i * Math.PI / 7), z + ROD / 2 * Math.sin(i * Math.PI / 7)]);
const R = (P) => P.map(([x, z]) => [Math.round(x * 100) / 100, Math.round(z * 100) / 100]);

// corte (el mismo formato CORTE del servidor); null si esa técnica sólo la dibuja el servidor (las de antes)
export function localCut(q, tech, rods = null) {
  if (!NEW.includes(tech) || !q.res) return null;
  if (FAMILY[tech] !== 'ft_fold') q = { ...q, ...q.plate };
  const { c, t, res, paper, peel } = q, out = { y: q.y, chord: c, local: true }, P = [];
  const add = (what, name, poly, pap = []) => P.push({ what, name, poly: R(poly), paper: pap.filter((p) => p.length > 1).map(R) });
  const g0 = Array.from({ length: 161 }, (_, i) => c * (1 - Math.cos(Math.PI * i / 160)) / 2), AU = g0.map((x) => [x, c * interp(x / c, res.xs, res.up)]), AL = g0.map((x) => [x, c * interp(x / c, res.xs, res.lo)]);
  out.airfoil = R([...AU].reverse().concat(AL.slice(1)));
  let U, L;
  if (FAMILY[tech] === 'ft_fold') {
    const nl = noseLayers(q.nose, t), r = rawSec(res, c, t, nl), g = r.g, xh = q.hinge != null ? q.hinge * c : null, W_ = wedge(q, t, nl, r, xh);
    const top_ = W_ && W_.xt > r.xf ? g.map((x, i) => (x > r.xf && x <= W_.xt + 0.5 ? Math.max(r.up[i], r.lo[i] + r.tl[i] + FEATHER) : r.up[i])) : r.up;      // (la cara de arriba del mando, siempre una pizca por encima de la de abajo)
    const k0 = g.findIndex((x) => x >= r.xn), gn = g.slice(k0), up = (x) => interp(x, g, top_), lo = (x) => interp(x, g, r.lo), tu = (x) => interp(x, gn, r.tu.slice(k0)), tl = (x) => interp(x, gn, r.tl.slice(k0));
    const xfix = Math.min(xh == null ? r.xf : Math.min(r.xf, xh - (W_ ? 0.5 : 1.5)), c), xt = W_ ? W_.xt : xfix;
    if (xh != null) { out.slot = W_ ? [xh - 0.5, W_.xl] : [xh - 1.5, xh]; out.slot_side = W_ ? -1 : 1; }
    const face = (x) => (x <= xt ? up(x) : lo(x) + (x < r.xn ? t : interp(x, g, r.tl)));
    U = g0.map((x) => [x, face(x)]); L = g0.map((x) => [x, lo(x)]); U[0][1] = L[0][1] = (r.up[0] + r.lo[0]) / 2;
    const gx = (a, b) => uniq([a, ...g.filter((x) => x > a && x < b).filter((_, i) => i % 3 === 0), b]);
    const layer = (what, name, a, b, top, inner) => {
      if (b - a < 1) return;
      const x = gx(a, b), z0 = (v) => (top ? up(v) : lo(v)), z1 = (v) => (top ? up(v) - tu(v) : lo(v) + tl(v)), pap = [];
      if (paper) pap.push(x.map((v) => [v, z0(v)]));
      if (paper && inner && inner[1] - inner[0] > 1 && inner[0] < b && inner[1] > a) pap.push(gx(Math.max(inner[0], a), Math.min(inner[1], b)).map((v) => [v, z1(v)]));
      add(what, name, [...x.map((v) => [v, z0(v)]), ...[...x].reverse().map((v) => [v, z1(v)])], pap);
    };
    const ins = peel ? null : [r.xn, r.xw];
    const gap = (x) => interp(x, g, r.up.map((z, i) => z - r.tu[i])) - interp(x, g, r.lo.map((z, i) => z + r.tl[i]));
    const post = (what, name, x, h) => { const z = lo(x) + tl(x); add(what, name, [[x - t / 2, z], [x + t / 2, z], [x + t / 2, z + h], [x - t / 2, z + h]], paper ? [-1, 1].map((k) => [[x + k * t / 2, z], [x + k * t / 2, z + h]]) : []); };
    layer('skin_low', 'Cara de abajo', r.xn, xh != null ? xh - (W_ ? 0.5 : 0.4) : c, false, ins);
    layer('skin_up', 'Cara de arriba', r.xn, W_ ? xh - 0.2 : xt, true, ins);
    if (W_) {                                                          // el mando en cuña: la misma cara de arriba, con su V, y su cara de abajo
      const x = uniq([...gx(xh + 0.2, xt), Math.min(xh + tu(xh), xt)]), o = x.map((v) => [v, up(v)]);
      add('ctrl', 'Mando', [...o, ...[...x].reverse().map((v) => [v, up(v) - Math.min(tu(v), v - xh)])], paper ? [o] : []);
      if (W_.xb - W_.xl > 3) {
        layer('low', 'Cara de abajo del mando', W_.xl, W_.xb, false, [W_.xl, r.xf]);
        if (gap(W_.xl) >= 3) post('front', 'Frente del mando', W_.xl + t / 2, gap(W_.xl + t / 2));
      }
    } else if (xh != null && xh < c - 5) layer('ctrl', 'Mando', xh + 0.4, c, false, [xh, r.xw > xh + 3 ? r.xw : xh + 0.3 * (c - xh)]);
    const rear = xh != null && gap(xfix - t / 2) >= 3;
    if (rear) post('spar', 'Larguerillo', xfix - t / 2, gap(xfix - t / 2));      // cierra el ala delante de la bisagra
    const nx = uniq([0, ...g.filter((x) => x < r.xn).filter((_, i) => i % 2 === 0), r.xn]), nose = [...nx.map((x) => [x, up(x)]).reverse(), ...nx.map((x) => [x, lo(x)]).slice(1)];
    add('nose', 'Tira del borde de ataque', nose, paper && tech !== 'shells' ? [nose] : []);
    const xs = q.spar * c, W = [xs].filter((x) => gap(x) >= 3);
    for (const x of W) post('spar', 'Alma', x, gap(x));
    for (const [dx, sg] of rodsAt(rods, q.y, t / 2 + ROD / 2 + 1.5)) add('rod', rodName(rods), disc(xs + dx, sg > 0 ? up(xs + dx) - ROD / 2 - 0.4 : lo(xs + dx) + ROD / 2 + 0.4));
    const E = [r.xn + 0.3, ...W.flatMap((x) => [x - t / 2 - 0.3, x + t / 2 + 0.3]), xfix - (rear ? t + 0.5 : 0)];
    for (let i = 0; i + 1 < E.length; i += 2) {
      if (E[i + 1] - E[i] <= 6) continue;
      const x = gx(E[i], E[i + 1]).filter((v) => gap(v) >= 1.5);
      if (x.length < 3 || x[x.length - 1] - x[0] < 10 || Math.max(...x.map(gap)) < 4) continue;
      add('rib', 'Costilla', [...x.map((v) => [v, lo(v) + interp(v, g, r.tl)]), ...[...x].reverse().map((v) => [v, up(v) - interp(v, g, r.tu)])]);
    }
  } else {
    const n = 81, x = Array.from({ length: n }, (_, i) => c * i / (n - 1)), zu = (v) => c * interp(v / c, res.xs, res.up), zl = (v) => c * interp(v / c, res.xs, res.lo), h1 = q.hinge ?? 1;
    if (tech === 'solid') {
      const r = rawSec(res, c, t, noseLayers(q.nose, t)), fs = Math.max(0.35, Math.min(r.thin ? 0.92 : r.xf / c, h1 - 0.03)), H = 2 * t, mid = (v) => (zu(v) + zl(v)) / 2, m0 = mid(0), m1 = mid(c), base = (v) => m0 + (m1 - m0) * v / c, zb = median(g0.map((v) => mid(v) - base(v)));
      const half = (v) => Math.max(Math.min((zu(v) - zl(v)) / 2, H / 2), v > 0.02 * c ? teMin(c) / 2 : 0), up = (v) => Math.min(mid(v) + half(v), zb + base(v) + H / 2), lo = (v) => Math.min(Math.max(mid(v) - half(v), zb + base(v) - H / 2), up(v) - 0.2);
      U = g0.map((v) => [v, up(v)]); L = g0.map((v) => [v, lo(v)]);
      // (el papel de fuera se salva del lijado donde el ala mide casi las dos capas)
      const join = (v) => (v <= fs * c ? (up(v) + lo(v)) / 2 : up(v)), xb = x.filter((v) => v <= fs * c + 1e-6), pap = (z) => (paper ? [x.filter((v) => up(v) - lo(v) >= 2 * t - 0.8 && (z === lo || v <= fs * c)).map((v) => [v, z(v)])] : []);
      add('base', 'Placa de abajo', [...x.map((v) => [v, lo(v)]), ...[...x].reverse().map((v) => [v, join(v)])], pap(lo));
      add('step', 'Capa de arriba', [...xb.map((v) => [v, join(v)]), ...[...xb].reverse().map((v) => [v, up(v)])], pap(up));
      const xs = q.spar * c; for (const [dx, sg] of rodsAt(rods, q.y, ROD + 1)) add('rod', rodName(rods), disc(xs + dx, sg > 0 ? up(xs + dx) - 2 : lo(xs + dx) + 2));
    } else {
      const lay = [1, Math.min(0.5, h1 - 0.08), ...(q.foamSpar ? [0.3] : [])], top = (v) => t * lay.filter((f) => v <= f * c + 1e-6).length;
      const fitZ = (X) => { const b = line(X.filter((v) => v > 0.1 * c && v < 0.95 * c).map((v) => [v, (zu(v) + zl(v)) / 2 - top(v) / 2])); return (v) => b[0] * v + b[1]; }, z0_ = fitZ(g0), z = fitZ(x);
      U = g0.map((v) => [v, z0_(v) + top(v)]); L = g0.map((v) => [v, z0_(v)]);
      lay.forEach((f, i) => {
        const v = x.filter((a) => a <= f * c + 1e-6), z0 = v.map((a) => [a, z(a) + i * t]), z1 = v.map((a) => [a, z(a) + (i + 1) * t]);
        add(['base', 'step', 'dbl'][i], ['Placa de abajo', 'Capa de arriba', 'Refuerzo'][i], [...z0, ...[...z1].reverse()], paper ? [...(i === 0 || !peel ? [z0] : []), ...(i === lay.length - 1 || !peel ? [z1] : [])] : []);
      });
    }
  }
  out.built = R([...U].reverse().concat(L));
  out.pieces = P;
  return out;
}

// parecido (%) y separación máxima de un corte con el perfil elegido, sin contar la ranura de la bisagra
export function fitOf(cut) {
  const A = cut.airfoil, B = cut.built, c = cut.chord, dist = (p, Q) => {
    let m = Infinity;
    for (let i = 1; i < Q.length; i++) { const [ax, az] = Q[i - 1], dx = Q[i][0] - ax, dz = Q[i][1] - az, u = clamp(((p[0] - ax) * dx + (p[1] - az) * dz) / (dx * dx + dz * dz || 1), 0, 1), ex = p[0] - ax - u * dx, ez = p[1] - az - u * dz, q = ex * ex + ez * ez; if (q < m) m = q; }
    return Math.sqrt(m);
  };
  let s = 0, n = 0, mx = 0;
  const run = (P, Q) => { const h = Math.floor(P.length / 2); P.forEach((p, i) => { if (cut.slot && (cut.slot_side === -1 ? i > h : i <= h) && p[0] > cut.slot[0] - 0.5 && p[0] < cut.slot[1] + 0.5) return; const v = dist(p, Q); s += v * v; n++; mx = Math.max(mx, v); }); };
  run(A, B); run(B, A);
  return { pct: Math.round(Math.max(0, 100 - 30 * 100 * Math.sqrt(s / n) / c)), max_mm: Math.round(mx * 10) / 10 };
}
