// Taller de aviones RC — FOAMBOARD (anexo 5): valores por defecto, planos APROXIMADOS hechos en el navegador (mientras el servidor
// no responde a POST /api/plane/foam) y las placas de la vista 3D («el avión hecho de planchas»). Sin DOM ni three.js (se prueba con node).
// Unidades: mm. Coordenadas del avión como en geom.js (X morro → cola, Y envergadura, Z arriba). Planos: origen abajo-izquierda de cada plancha.
import { surf, chordAt, xleAt, surfPoint, sectionRes, isOn, isFW, fuseDims, ctrlParams, stats as calcStats, clamp } from './geom.js?v=3';
import * as GEOM from './geom.js?v=3';                              // (ctrlList: mandos del ala como lista, si existe)
import { zAt } from './airfoil.js?v=2';
import { motorInfo, enEspuma } from './tailless.js?v=2';

// ------------------------------------------------------------------ diseño: «build» y «foam» (anexo 5 §A)
export const FOAM_DEFAULTS = { thickness: 5, sheet: [508, 762], paper: true, material: 'generic', curve: 'scores', wing_method: 'ft_fold', fuselage_method: 'box', spar: 'foam_box', page: 'A4', overlap: 10 };
// (las técnicas nuevas y 'auto' las hace el servidor, mech3d/foam_wing.py; aquí sólo cuenta su familia: pieles o placas. Con un servidor
// que aún no las tiene, foamui.js pone auto = null: entonces vale lo de antes)
export const WING_TECHS = { auto: 'ft_fold', skin: 'ft_fold', shells: 'ft_fold', reflex: 'ft_fold', solid: 'kfm2', kfm: 'kfm2' };
export const wingFam = (d, f) => (f.wing_method in WING_TECHS ? WING_TECHS[f.wing_method] || (longChord(d) ? 'kfm2' : 'ft_fold') : f.wing_method);
export const WING_METHODS = ['ft_fold', 'kfm2', 'flat', ...Object.keys(WING_TECHS)], FUSE_METHODS = ['box', 'pod'], SPARS = ['foam_box', 'carbon', 'skewer'], PAGES = ['A4', 'Letter', 'Oficio', 'Legal', 'Pliego', 'Full'];
export const SHEETS = [[508, 762, '51 × 76 cm (20″ × 30″, la típica)'], [500, 700, '50 × 70 cm (cartón pluma)'], [700, 1000, '70 × 100 cm'], [762, 1016, '76 × 102 cm (30″ × 40″)'], [600, 1000, '60 × 100 cm (Depron)']];
export const methodOf = (d) => { const m = d && d.build && d.build.method; return m === 'foamboard' || m === 'balsa' ? m : 'print3d'; };      // ('balsa': balsaui.js)
export const isFoam = (d) => methodOf(d) === 'foamboard';
const num = (v, def) => (v != null && v !== '' && Number.isFinite(+v) ? +v : def);

// ala volante o delta (cuerdas largas): lo razonable es KFm, igual que en el servidor
const longChord = (d) => isFW(d) || !!(d && d.wing && d.wing.shape === 'delta');
// ¿avión v3 (varias alas, colas nuevas, fuselajes por secciones, góndolas, tren…)? Sus planos los hace sólo el servidor (mech3d/foam_v3.py)
export const isV3Foam = (d) => !isFW(d) && typeof GEOM.isV3 === 'function' && GEOM.isV3(d);

// valores de foam (sin tocar el diseño): los que falten, por defecto (ala volante: KFm, lo más fácil)
export function foamOf(d) {
  const src = d && d.foam && typeof d.foam === 'object' ? d.foam : {};
  const o = { ...FOAM_DEFAULTS, ...(longChord(d) ? { wing_method: 'kfm2' } : {}), ...src };
  o.thickness = clamp(num(o.thickness, 5), 1, 20);
  const sh = Array.isArray(o.sheet) && o.sheet.length === 2 ? o.sheet : FOAM_DEFAULTS.sheet;
  o.sheet = [clamp(num(sh[0], 508), 150, 3000), clamp(num(sh[1], 762), 150, 3000)];
  o.paper = o.paper !== false;
  const mat = MATERIALS.find((m) => m[0] === o.material);          // el material manda sobre el papel (como en el servidor)
  if (mat) o.paper = mat[5]; else o.material = o.paper ? 'generic' : 'depron';
  if (!(o.curve === 'peel' && o.paper)) o.curve = 'scores';
  if (!WING_METHODS.includes(o.wing_method)) o.wing_method = longChord(d) ? 'kfm2' : 'ft_fold';
  if (!FUSE_METHODS.includes(o.fuselage_method)) o.fuselage_method = 'box';
  if (!SPARS.includes(o.spar)) o.spar = 'foam_box';
  if (!PAGES.includes(o.page)) o.page = 'A4';
  o.overlap = clamp(num(o.overlap, 10), 0, 40);
  return o;
}
// rellena design.foam / design.build (al pasar a foamboard); devuelve true si cambió algo
export function ensureFoam(d, method) {
  const before = JSON.stringify([d.build, d.foam]);
  if (method) d.build = { ...(d.build && typeof d.build === 'object' ? d.build : {}), method };
  if (method === 'foamboard' && !(d.foam && d.foam.wing_method)) d.foam = { ...(d.foam || {}), wing_method: 'auto' };   // avión nuevo en foamboard: el ala, con la técnica que pida su perfil
  if (methodOf(d) === 'foamboard') d.foam = foamOf(d);
  return JSON.stringify([d.build, d.foam]) !== before;
}

// tipos de línea (iguales en PDF/SVG/DXF/página; anexo 5 §B)
export const LINES = [
  { k: 'cut', t: 'Cortar', h: 'Corta la plancha del todo, con el cúter vertical.', color: '#15171a', dash: '' },
  { k: 'score', t: 'Corte hasta el papel', h: 'Corta la espuma pero NO el papel de abajo: queda una bisagra para doblar (pliegue).', color: '#1f6fe0', dash: '6 4' },
  { k: 'bfold', t: 'Tira (pliegue B / C)', h: 'Dos cortes hasta el papel, separados uno o dos grosores: quita la espuma de en medio (zona rayada) y dobla; el papel hace de bisagra.', color: '#8c1abf', dash: '2.5 2' },
  { k: 'bevel', t: 'Bisel a 45°', h: 'Corta inclinado a 45° (bisagra de un mando o pliegue en V). La flecha dice por qué cara.', color: '#d6332b', dash: '10 3 2 3' },
  { k: 'remove', t: 'Rayado: quitar', h: 'Se quita: la espuma de una tira o ranura, o el papel de esa cara para que la plancha se curve.', color: '#9e61d1', dash: '' },
  { k: 'ref', t: 'Referencia', h: 'Marca dónde va otra pieza (no se corta). Pásala con lápiz.', color: '#8a9099', dash: '' },
  { k: 'num', t: 'Nº de pieza', h: 'El número del círculo es el de la lista de piezas y el de los pasos de armado.', color: '#2b2f36', dash: '' },
  { k: 'text', t: 'Textos', h: 'Nombre de cada pieza y notas.', color: '#4a4f57', dash: '' },
  // sólo en balsa (mismos colores que los archivos para la láser; data/balsa.json «lines»)
  { k: 'engrave', t: 'Marcar', h: 'La láser sólo dibuja: no corta.', color: '#15171a', dash: '', only: 'balsa' },
  { k: 'hole', t: 'Cortar por dentro', h: 'Ranuras y agujeros. Se cortan antes que el contorno.', color: '#1f4fff', dash: '', only: 'balsa' },
  { k: 'out', t: 'Cortar por fuera', h: 'El contorno de la pieza. Se corta al final.', color: '#e02020', dash: '', only: 'balsa' },
];

// materiales (iguales que MATERIALS de mech3d/foamboard.py): g/dm² = papel + espuma·grosor
export const MATERIALS = [
  ['generic', 'Cartón pluma', 'De papelería: ≈ 4 g/dm² a 5 mm (varía mucho: pesa una plancha).', 2.8, 0.24, true],
  ['dollar_tree', 'Ligero (Dollar Tree)', 'Adams / Readi-Board: 115 g la plancha de 20×30″. Papel fácil de quitar; algo más frágil.', 2.0, 0.19, true],
  ['rigid', 'Rígido', "Elmer's / Flipside: ≈ 6,2 g/dm², el doble de pesado y 2–3 veces más fuerte.", 5.0, 0.25, true],
  ['depron', 'Depron (sin papel)', 'Depron / XPS de 3 o 6 mm: 33–40 kg/m³. Bisagras de cinta.', 0, 0.37, false],
];

// peso por m² de la plancha: núcleo de espuma (kg/m³ · mm = g/m²) + papel de las dos caras (~100 g/m² cada una).
// 5 mm con papel ≈ 360 g/m² → una plancha de 51 × 76 cm ≈ 140 g (lo que pesa el «foamboard» de tienda); Depron 6 mm (40 kg/m³) ≈ 240 g/m²
export const arealGm2 = (f) => {
  if (+f.density > 0) return +f.density * 100;
  const m = MATERIALS.find((x) => x[0] === f.material) || MATERIALS[f.paper ? 0 : 3];
  return (m[3] + m[4] * f.thickness) * 100;
};

// ------------------------------------------------------------------ utilidades
const r1 = (v) => Math.round(v * 10) / 10;
const GAP = 5;                                                    // margen de la plancha y separación entre piezas (mm)
function interp(xs, ys, x) {
  const n = xs.length - 1;
  if (x <= xs[0]) return ys[0];
  if (x >= xs[n]) return ys[n];
  let lo = 0, hi = n;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] <= x) lo = m; else hi = m; }
  return ys[lo] + (x - xs[lo]) / (xs[hi] - xs[lo] || 1) * (ys[hi] - ys[lo]);
}
const thickAt = (res, xa) => Math.max(0, zAt(res, xa, 'up') - zAt(res, xa, 'lo'));
export function maxThick(res) { let m = 0; for (let k = 0; k < res.xs.length; k++) m = Math.max(m, res.up[k] - res.lo[k]); return m; }
const cosXs = (a, b, n) => Array.from({ length: n + 1 }, (_, k) => a + (b - a) * (1 - Math.cos(Math.PI * k / n)) / 2);
function stationsIn(a, b, brk, step = 50) {
  const s = new Set([a, b]);
  for (const v of brk) if (v > a + 0.5 && v < b - 0.5) s.add(v);
  const n = Math.max(1, Math.ceil((b - a) / step));
  for (let k = 1; k < n; k++) s.add(a + (b - a) * k / n);
  const out = [...s].sort((p, q) => p - q);
  return out.filter((v, i) => i === 0 || v - out[i - 1] > 0.3);
}
export function polyArea(pts) { let s = 0; for (let i = 0, n = pts.length; i < n; i++) { const [x0, y0] = pts[i], [x1, y1] = pts[(i + 1) % n]; s += x0 * y1 - x1 * y0; } return Math.abs(s) / 2; }
const polyLen = (pts, closed) => { let s = 0; for (let i = 1; i < pts.length; i++) s += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); if (closed && pts.length > 2) s += Math.hypot(pts[0][0] - pts[pts.length - 1][0], pts[0][1] - pts[pts.length - 1][1]); return s; };
const circle = (cx, cy, r, n = 20) => Array.from({ length: n }, (_, k) => [cx + r * Math.cos(2 * Math.PI * k / n), cy + r * Math.sin(2 * Math.PI * k / n)]);
const rect = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
const P = (type, pts, closed = false, extra = {}) => ({ type, pts, closed, ...extra });
const T = (x, y, text, size = 8, extra = {}) => ({ type: 'text', pts: [[x, y]], closed: false, text, size, ...extra });
export function bboxOf(paths) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const p of paths) {
    if (p.type === 'text') continue;
    for (const [x, y] of p.pts) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  }
  if (!Number.isFinite(x0)) { x0 = y0 = 0; x1 = y1 = 1; }
  return { x0, y0, x1, y1, w: x1 - x0, h: y1 - y0 };
}
// agujeros del cortafuegos «16x19» (cruz de 16 y 19 mm, Ø3,2) + eje central
function motorHoles(cx, cy, pattern, shaft) {
  const [a, b] = String(pattern || '16x19').split('x').map(Number);
  const out = [[cx - (a || 16) / 2, cy], [cx + (a || 16) / 2, cy], [cx, cy - (b || 19) / 2], [cx, cy + (b || 19) / 2]].map(([x, y]) => P('cut', circle(x, y, 1.6, 14), true));
  out.push(P('cut', circle(cx, cy, Math.max(2, (+shaft || 8) / 2), 22), true));
  return out;
}
function controlsOf(d, kind, getAf) {
  let c = null;
  try {
    // ala: todos los mandos del borde de fuga (alerón, flap, flaperón, elevón); los spoilers van encima y no cambian los planos
    c = kind === 'wing' && typeof GEOM.ctrlList === 'function' ? GEOM.ctrlList(d, 'wing', getAf).filter((x) => x.te !== false) : ctrlParams(d, kind, getAf);
  } catch (err) { c = null; }
  return (Array.isArray(c) ? c : c ? [c] : []).filter((x) => x && Number.isFinite(x.sa) && Number.isFinite(x.sb) && x.sb > x.sa);
}
const hingeOf = (c, t) => (c.hingeAt ? c.hingeAt(t) : c.hinge);
const ctlName = (d, kind, c) => (c && c.label) || (kind === 'htail' ? 'Elevador' : kind === 'vtail' ? 'Timón de dirección' : isFW(d) ? 'Elevón' : 'Alerón');

// ------------------------------------------------------------------ ala plegada: largo desarrollado del extradós (desde el BA)
// Sección «de fondo plano»: abajo la cuerda recta, arriba el espesor del perfil (zu − zl). Incluye el pliegue del borde de ataque
// (de ir hacia delante por abajo a subir por el extradós) y la compensación del grosor (la lámina dobla por su plano medio: t/2 · ángulo).
function devTable(res, c, t) {
  const N = 64, xs = [0], D = [0];
  let len = 0, pa = null, px = 0, pz = 0, wrap = 0;
  for (let k = 1; k <= N; k++) {
    const xa = (1 - Math.cos(Math.PI * k / N)) / 2, x = xa * c, z = thickAt(res, xa) * c;
    const dx = x - px, dz = z - pz, a = Math.atan2(dz, dx);
    if (pa == null) { wrap = (t / 2) * (Math.PI - a); len += wrap; } else len += (t / 2) * Math.abs(a - pa);
    len += Math.hypot(dx, dz); pa = a; px = x; pz = z;
    xs.push(xa); D.push(len);
  }
  return { xs, D, wrap, at: (xa) => interp(xs, D, xa) };
}

// ------------------------------------------------------------------ ALA (planos)
function wingParts(d, f, getAf, out, warns) {
  const S = surf(d, 'wing'), L = S.L, t = f.thickness, meth = wingFam(d, f), fw = isFW(d);
  if (!(L > 10 && S.cr > 5)) return;
  const ctls = controlsOf(d, 'wing', getAf), mi = fw ? motorInfo(d) : null, nY = mi ? Math.min(L, mi.notchY) : 0;
  const st = (y) => { const tt = clamp(y / L, 0, 1), c = chordAt(S, tt), xle = xleAt(S, tt); return { y, tt, c, xle, res: sectionRes(d, 'wing', tt, getAf) }; };
  const EPS = 1e-3;
  const ctlAt = (y, side) => ctls.find((c) => y + side * EPS > c.sa && y + side * EPS < c.sb) || null;
  const capTE = (s, side) => (nY && s.y + side * EPS < nY ? clamp((mi.Xn - s.xle) / s.c, 0.05, 1) : 1);       // hueco de la hélice (ala volante)
  const xaEnd = (s, side) => { const c = ctlAt(s.y, side); return Math.min(c ? hingeOf(c, s.tt) : 1, capTE(s, side)); };
  const brk = [0, L, ...(S.kink ? [S.kink.t * L] : []), ...ctls.flatMap((c) => [c.sa, c.sb]), ...(nY ? [nY] : [])];
  const isBrk = (y) => brk.some((b) => Math.abs(b - y) < 0.01);
  const all = stationsIn(0, L, brk).map(st);
  const Xref = Math.max(...all.map((s) => s.xle + s.c));
  const XL = (X) => Xref - X;                                         // hacia delante = +x en el plano
  const sp = (d.wing.spars || [])[0], spPos = sp ? clamp(+sp.pos || 0.28, 0.08, 0.8) : 0.28, spD = sp ? +sp.d || 6 : 6;
  const spEnd = Math.min(L - 8, (sp && sp.end != null ? clamp(+sp.end, 0.1, 1) : 1) * L - 5);
  const spW = Math.max(14, Math.round(0.1 * S.cr));
  const s0 = st(0), tRoot = maxThick(s0.res) * s0.c;
  if (meth === 'ft_fold' && tRoot < 2 * t + 2) warns.push(`El perfil es demasiado fino para un ala plegada: ${r1(tRoot)} mm de espesor en la raíz y hacen falta al menos ${r1(2 * t + 2)} mm (2 × plancha + 2). Usa KFm, una plancha más fina o un perfil más grueso.`);
  if (meth === 'flat' && +d.wing.span > 700) warns.push(`La placa plana sólo va bien en modelos pequeños (menos de 70 cm); tu ala mide ${Math.round(+d.wing.span / 10)} cm. Usa KFm o el ala plegada.`);
  const sheetL = Math.max(...f.sheet), sheetW = Math.min(...f.sheet);
  // tramos: si la semiala es más larga (o, con flecha, más ancha) que la plancha se parte (con una llave de espuma en cada unión)
  const devC = new Map(), devOf = (s) => devC.get(s.y) || (devC.set(s.y, devTable(s.res, s.c, t)), devC.get(s.y));
  const extent = (y0, y1) => {
    let lo = Infinity, hi = -Infinity;
    for (const y of stationsIn(y0, y1, brk, 25)) {
      const s = st(y);
      lo = Math.min(lo, XL(s.xle + s.c));
      hi = Math.max(hi, meth === 'ft_fold' ? XL(s.xle) + devOf(s).at(1) : XL(s.xle));
    }
    return hi - lo;
  };
  const n0 = Math.max(1, Math.ceil(L / (sheetL - 2 * GAP - 4)));
  let n = n0;
  for (let k = n0; k <= n0 + 5; k++) {
    const ok = Array.from({ length: k }, (_, j) => extent(L * j / k, L * (j + 1) / k)).every((w) => w <= sheetW - 2 * GAP - 2 || (meth !== 'ft_fold' && w <= sheetL - 2 * GAP - 2 && L / k <= sheetW - 2 * GAP - 2));
    if (ok) { n = k; break; }
  }
  const cuts = Array.from({ length: n + 1 }, (_, k) => L * k / n);
  const edge = (ys, fn, desc) => {                                    // borde con escalones (dos puntos en cada cambio de mando)
    const pts = [], seq = desc ? [...ys].reverse() : ys;
    seq.forEach((y, i) => {
      const s = st(y), first = i === 0, last = i === seq.length - 1;
      const sa = desc ? 1 : -1, sb = -sa;                              // al subir: antes = −1; al bajar: antes = +1
      if (first) { pts.push([fn(s, sb), y]); return; }
      if (last) { pts.push([fn(s, sa), y]); return; }
      const a = fn(s, sa), b = fn(s, sb);
      pts.push([a, y]);
      if (isBrk(y) && Math.abs(a - b) > 0.01) pts.push([b, y]);
    });
    return pts;
  };
  const ws = fw ? 'Ala' : 'Semiala';
  const pieceName = (base, k) => (n === 1 ? base : `${base} ${k + 1} (${k === 0 ? (fw ? 'centro' : 'raíz') : k === n - 1 ? 'punta' : 'medio'})`);
  const cg = calcStats(d).cg_x;
  for (let k = 0; k < n; k++) {
    const y0 = cuts[k], y1 = cuts[k + 1], ys = stationsIn(y0, y1, brk), sts = ys.map(st);
    const lo = (pts) => pts.map(([x, y]) => [x, y - y0]);
    const paths = [], refs = [];
    const ctlLines = () => {                                          // mandos: corte en sus extremos y bisagra en bisel
      for (const c of ctls) {
        const a = Math.max(c.sa, y0), b = Math.min(c.sb, y1);
        if (b - a < 1) continue;
        const ysC = stationsIn(a, b, brk);
        const hx = (s) => XL(s.xle + s.c * hingeOf(c, s.tt));
        for (const y of [c.sa, c.sb]) if (y > y0 + 0.5 && y < y1 - 0.5 && y < L - 0.5) { const s = st(y); paths.push(P('cut', lo([[XL(s.xle + s.c * capTE(s, 1)), y], [hx(s), y]]))); }
        paths.push(P('bevel', lo(ysC.map((y) => [hx(st(y)), y])), false, { side: -1, note: 'bisagra' }));
      }
    };
    const sparRefs = (xOf) => {
      const b = Math.min(y1, spEnd);
      if (!sp || b - y0 < 5) return;
      const yy = stationsIn(y0, b, []);
      if (f.spar === 'foam_box') for (const o of [-spW / 2, spW / 2]) refs.push(P('ref', lo(yy.map((y) => [xOf(st(y)) + o, y]))));
      else refs.push(P('ref', lo(yy.map((y) => [xOf(st(y)), y]))));
      const m = st((y0 + b) / 2);
      refs.push(T(xOf(m) + spW / 2 + 3, (b - y0) / 2, f.spar === 'foam_box' ? 'larguero' : f.spar === 'carbon' ? `tubo Ø${spD}` : 'brocheta', 6, { angle: 90 }));
    };
    const cgRef = (xOf) => { if (k === 0 && Number.isFinite(cg)) { refs.push(P('ref', [[XL(cg), 0], [XL(cg), Math.min(60, y1 - y0)]])); refs.push(T(XL(cg) + 3, Math.min(64, y1 - y0) , 'CG', 7)); } };
    if (meth === 'ft_fold') {
      const tbl = new Map(sts.map((s) => [s.y, devTable(s.res, s.c, t)]));
      const dv = (s) => tbl.get(s.y) || devTable(s.res, s.c, t);
      const teX = (s, side) => XL(s.xle + s.c * capTE(s, side));
      const topX = (s, side) => XL(s.xle) + dv(s).at(xaEnd(s, side));
      const outline = [...edge(ys, teX, false), ...edge(ys, topX, true)];
      paths.push(P('cut', lo(outline), true));
      paths.push(P('score', lo(ys.map((y) => { const s = st(y); return [XL(s.xle) + dv(s).wrap / 2, y]; })), false, { note: 'pliegue del borde de ataque' }));
      for (const xa of [0.1, 0.22]) paths.push(P('score', lo(ys.map((y) => { const s = st(y); return [XL(s.xle) + dv(s).at(xa), y]; }))));
      paths.push(P('bevel', lo(edge(ys, (s, side) => topX(s, side) - t, false)), false, { side: 1, note: 'borde de fuga' }));
      ctlLines();
      sparRefs((s) => XL(s.xle + spPos * s.c));
      cgRef();
      const m = st((y0 + y1) / 2), cx = XL(m.xle + 0.5 * m.c), ux = XL(m.xle) + dv(m).at(0.45);
      paths.push(T(cx, (y1 - y0) * 0.62, 'intradós (abajo)', 6.5, { angle: 90 }), T(ux, (y1 - y0) * 0.62, 'extradós (arriba)', 6.5, { angle: 90 }));
      out.push({ id: `wing_${k + 1}`, name: pieceName(`${ws} · lámina plegada`, k), group: 'wing', qty: 2, mirror: true, axis: 'y',
        where: `${fw ? 'Media ala' : 'Semiala'} ${n > 1 ? `(tramo ${k + 1} de ${n}) ` : ''}hecha de una sola lámina: la parte de abajo es el intradós; dóblala por las líneas azules sobre el larguero para formar el borde de ataque y el extradós, y pega el borde de fuga con el bisel. La otra semiala es igual, en espejo.`,
        paths: [...paths, ...refs] });
    } else {
      const leX = (s) => XL(s.xle), teX = (s, side) => XL(s.xle + s.c * capTE(s, side));
      paths.push(P('cut', lo([...edge(ys, leX, false), ...edge(ys, teX, true)]), true));
      ctlLines();
      if (meth === 'kfm2') refs.push(P('ref', lo(ys.map((y) => { const s = st(y); return [XL(s.xle + 0.5 * s.c), y]; }))), T(XL(st((y0 + y1) / 2).xle + 0.25 * st((y0 + y1) / 2).c), (y1 - y0) * 0.7, 'escalón', 6, { angle: 90 }));
      sparRefs((s) => XL(s.xle + spPos * s.c));
      cgRef();
      out.push({ id: `wing_${k + 1}`, name: pieceName(`${ws} · ${meth === 'kfm2' ? 'placa de abajo' : 'placa'}`, k), group: 'wing', qty: 2, mirror: true, axis: null,
        where: meth === 'kfm2' ? 'Placa entera del ala (abajo). Encima, desde el borde de ataque hasta la línea gris del 50 %, se pega el escalón KFm. La otra semiala es igual, en espejo.' : 'Ala plana de una sola placa: lija un poco el borde de ataque para redondearlo. La otra semiala es igual, en espejo.',
        paths: [...paths, ...refs] });
      if (meth === 'kfm2') {
        const half = (s) => XL(s.xle + Math.min(0.5, capTE(s, 1)) * s.c);
        out.push({ id: `wing_step_${k + 1}`, name: pieceName(`${ws} · escalón KFm (arriba)`, k), group: 'wing', qty: 2, mirror: true, axis: null,
          where: 'Escalón del ala KFm: se pega ENCIMA de la placa de abajo, con su borde recto en el borde de ataque. Ese escalón hace de perfil y le da la sustentación.',
          paths: [P('cut', lo([...edge(ys, leX, false), ...edge(ys, (s) => half(s), true)]), true)] });
      }
    }
    const lab = st((y0 + y1) / 2), lx = XL(lab.xle + 0.3 * lab.c);
    const last = out[out.length - (meth === 'kfm2' ? 2 : 1)];
    last.paths.push(T(lx, (y1 - y0) * 0.38, last.name, 8, { angle: 90, role: 'name' }), T(lx + 11, (y1 - y0) * 0.38, '×2 (una en espejo)', 6.5, { angle: 90, role: 'qty' }));
  }
  if (n > 1) {
    const c = chordAt(S, cuts[1] / L);
    out.push({ id: 'wing_key', name: 'Llave de unión del ala', group: 'wing', qty: 2 * (n - 1), mirror: false, axis: null,
      where: `Refuerzo de espuma que se pega por dentro en cada unión de tramos del ala (${n - 1} por lado), centrado en el corte.`,
      paths: [P('cut', rect(0, 0, 100, Math.max(30, 0.4 * c)), true), T(50, Math.max(30, 0.4 * c) / 2, 'llave', 7)] });
  }
  // larguero de espuma: «U» de tres tiras (dos paredes + fondo) por semiala
  if (sp && f.spar === 'foam_box') {
    if (meth === 'ft_fold') {
      const hAt = (y) => { const s = st(y); return thickAt(s.res, spPos) * s.c - 2 * t - 0.5; };
      const hR = hAt(0), hT = hAt(spEnd);
      if (hT < 4) warns.push('El ala es demasiado fina en la punta para un larguero de espuma en «U»: usa un tubo de carbono o una brocheta.');
      const hm = Math.max(hR, hT, 4), Ls = spEnd, nS = Math.max(1, Math.ceil(Ls / (sheetL - 2 * GAP - 4)));
      for (let j = 0; j < nS; j++) {
        const a = Ls * j / nS, b = Ls * (j + 1) / nS, ha = Math.max(4, hAt(a)), hb = Math.max(4, hAt(b));
        const pts = [[hm - ha, 0], [hm + spW + ha, 0], [hm + spW + hb, b - a], [hm - hb, b - a]];
        out.push({ id: `spar_${j + 1}`, name: nS > 1 ? `Larguero en U ${j + 1}` : 'Larguero en U (espuma)', group: 'spar', qty: 2, mirror: false, axis: 'y',
          where: `Larguero de espuma: dobla las dos paredes hacia arriba por las líneas azules (forma una «U» de ${spW} mm) y pégalo en el intradós entre las líneas grises «larguero», antes de cerrar el ala.`,
          paths: [P('cut', pts, true), P('score', [[hm, 0], [hm, b - a]]), P('score', [[hm + spW, 0], [hm + spW, b - a]]), T(hm + spW / 2, (b - a) / 2, 'larguero', 6, { angle: 90, role: 'name' })] });
      }
    } else {
      const hh = Math.max(3 * t, 12);
      out.push({ id: 'spar_1', name: 'Larguero (tira de espuma de canto)', group: 'spar', qty: 2, mirror: false, axis: null,
        where: 'Tira de espuma que se pega DE CANTO (de pie) sobre la placa de abajo, en la línea gris «larguero». Le da rigidez al ala.',
        paths: [P('cut', rect(0, 0, hh, spEnd), true), T(hh / 2, spEnd / 2, 'larguero', 6, { angle: 90, role: 'name' })] });
    }
  }
  // plantilla de diedro (en papel, no se corta en la espuma)
  const dih = +d.wing.dihedral || 0;
  if (Math.abs(dih) >= 0.5) {
    const B = 140, rise = B * Math.tan(Math.abs(dih) * Math.PI / 180), tip = L * Math.tan(Math.abs(dih) * Math.PI / 180);
    out.push({ id: 'dihedral', name: 'Plantilla de diedro (papel)', group: 'paper', qty: 1, mirror: false, axis: null, paper: true,
      where: `Recórtala del papel (no de la espuma) y úsala para dar el ángulo al pegar las dos semialas: ${r1(Math.abs(dih))}° por lado, o sea, levanta cada punta ${Math.round(tip)} mm sobre la mesa.`,
      paths: [P('ref', [[0, 0], [B, 0], [B, rise], [0, 0]], true), P('ref', [[0, 0], [B, 0]]), T(B * 0.55, -7, `Diedro ${r1(Math.abs(dih))}° por lado`, 6), T(B * 0.55, rise + 6, `punta: +${Math.round(tip)} mm`, 6)] });
  }
}

// ------------------------------------------------------------------ COLA (placas con bisagra en bisel)
function tailParts(d, f, getAf, out) {
  const sheetL = Math.max(...f.sheet);
  if (isOn(d, 'htail')) {
    const S = surf(d, 'htail'), L = S.L, ctl = controlsOf(d, 'htail', getAf)[0];
    if (L > 5) {
      const ys = stationsIn(0, L, ctl ? [ctl.sa, ctl.sb] : []), st = (y) => ({ tt: y / L, c: chordAt(S, y / L), xle: xleAt(S, y / L) });
      const Xref = Math.max(...ys.map((y) => st(y).xle + st(y).c)), XL = (X) => Xref - X;
      const whole = 2 * L <= sheetL - 2 * GAP;
      const side = (sg) => ys.map((y) => [y * sg, st(y)]);
      const le = whole ? [...side(-1).reverse(), ...side(1).slice(1)] : side(1);
      const outline = [...le.map(([y, s]) => [XL(s.xle), y]), ...le.slice().reverse().map(([y, s]) => [XL(s.xle + s.c), y])];
      const sh = whole ? L : 0, paths = [P('cut', outline.map(([x, y]) => [x, y + sh]), true)];
      if (ctl) {
        const hx = (y) => { const s = st(Math.abs(y)); return XL(s.xle + s.c * ctl.hinge); };
        const ysC = stationsIn(ctl.sa, ctl.sb, []);
        for (const sg of whole ? [-1, 1] : [1]) {
          paths.push(P('bevel', ysC.map((y) => [hx(y), y * sg + sh]), false, { side: -1, note: 'bisagra' }));
          for (const y of [ctl.sa, ctl.sb]) if (y > 0.5 && y < L - 0.5) { const s = st(y); paths.push(P('cut', [[XL(s.xle + s.c), y * sg + sh], [hx(y), y * sg + sh]])); }
        }
        if (whole && ctl.sa <= 0.5) { /* timón de una pieza: la bisagra cruza el centro */ }
      }
      const m = st(L / 2), name = whole ? 'Estabilizador (cola horizontal)' : 'Estabilizador (media cola)';
      paths.push(T(XL(m.xle + 0.3 * m.c), sh + (whole ? -L * 0.5 : L * 0.5), name, 7.5, { angle: 90, role: 'name' }));
      out.push({ id: 'htail', name, group: 'htail', qty: whole ? 1 : 2, mirror: !whole, axis: null,
        where: `Cola horizontal plana${ctl ? ' con el elevador: NO lo separes; corta el bisel de la bisagra (línea roja) para que se mueva' : ''}. Se pega al final del fuselaje, bien recta.`, paths });
    }
  }
  if (isOn(d, 'vtail')) {
    const S = surf(d, 'vtail'), L = S.L, ctl = controlsOf(d, 'vtail', getAf)[0];
    if (L > 5) {
      const hs = stationsIn(0, L, ctl ? [ctl.sa, ctl.sb] : []), st = (h) => ({ c: chordAt(S, h / L), xle: xleAt(S, h / L) });
      const X0 = Math.min(...hs.map((h) => st(h).xle));
      const outline = [...hs.map((h) => [st(h).xle - X0, h]), ...hs.slice().reverse().map((h) => [st(h).xle + st(h).c - X0, h])];
      const paths = [P('cut', outline, true)];
      if (ctl) {
        const hx = (h) => { const s = st(h); return s.xle + s.c * ctl.hinge - X0; };
        paths.push(P('bevel', stationsIn(ctl.sa, ctl.sb, []).map((h) => [hx(h), h]), false, { side: 1, note: 'bisagra' }));
        for (const h of [ctl.sa, ctl.sb]) if (h > 0.5 && h < L - 0.5) { const s = st(h); paths.push(P('cut', [[s.xle + s.c - X0, h], [hx(h), h]])); }
      }
      const m = st(L * 0.35);
      paths.push(T(m.xle + 0.35 * m.c - X0, L * 0.35, 'Deriva', 7.5, { role: 'name' }));
      out.push({ id: 'vtail', name: 'Deriva (cola vertical)', group: 'vtail', qty: 1, mirror: false, axis: null,
        where: `Deriva plana${ctl ? ' con el timón de dirección unido por la bisagra en bisel' : ''}. Se pega de pie encima del final del fuselaje, en la línea de referencia.`, paths });
    }
  }
}

// ------------------------------------------------------------------ FUSELAJE: caja de 4 paneles + cuadernas, o «power pod» + viga
function wingChordZ(d, X) { const S = surf(d, 'wing'); const xa = (X - S.x) / S.cr; return xa >= 0 && xa <= 1 ? surfPoint(S, 0, xa, 0)[2] : null; }
function fuseParts(d, f, out, warns) {
  if (!isOn(d, 'fuselage')) return;
  const F = d.fuselage, L = +F.length, h = +F.height, t = f.thickness, W = d.wing;
  if (!(L > 40 && h > 10)) return;
  if (f.fuselage_method === 'pod') return podParts(d, f, out);
  const wx0 = +W.x, wx1 = +W.x + +W.root_chord, high = +W.z >= 0;
  const xs = stationsIn(0, L, [+F.nose, wx0, wx1, ...(F.hatch && F.hatch.on ? [+F.hatch.x0, +F.hatch.x0 + +F.hatch.len] : [])], 20);
  const dims = (X) => fuseDims(d, X), zt = h / 2, zb = (X) => { const D = dims(X); return D.zc - D.b; };
  const zmin = Math.min(...xs.map(zb));
  const topZ = (X) => { if (!high || X < wx0 || X > wx1) return zt; const z = wingChordZ(d, X); return z == null ? zt : clamp(z, zb(X) + 12, zt); };
  const saddle = high && xs.some((X) => topZ(X) < zt - 0.5);
  const formers = [[0, 'Cortafuegos (delante)'], [Math.max(20, wx0 - 4), 'Cuaderna delante del ala'], [Math.min(L - 25, wx1 + 4), 'Cuaderna detrás del ala']].filter((v, i, a) => i === 0 || v[0] - a[i - 1][0] > 25);
  // los paneles más largos que la plancha se parten en tramos (unión a tope con cinta + un refuerzo de espuma por dentro)
  const Lmax = Math.max(...f.sheet) - 2 * GAP - 2;
  const tramos = (a, b) => { const n = Math.max(1, Math.ceil((b - a) / Lmax)); return Array.from({ length: n }, (_, k) => [a + (b - a) * k / n, a + (b - a) * (k + 1) / n]); };
  const xsIn = (a, b) => [a, ...xs.filter((X) => X > a + 0.3 && X < b - 0.3), b];
  const tname = (base, k, n, ends = ['morro', 'cola']) => (n === 1 ? base : `${base} ${k + 1} (${k === 0 ? ends[0] : k === n - 1 ? ends[1] : 'medio'})`);
  let joints = 0;
  // laterales ×2 (uno en espejo)
  const sideT = tramos(0, L);
  sideT.forEach(([a, b], k) => {
    const q = xsIn(a, b), paths = [P('cut', [...q.map((X) => [X, topZ(X) - zmin]), ...q.slice().reverse().map((X) => [X, zb(X) - zmin])], true)];
    for (const [X] of formers.slice(1)) if (X > a + 2 && X < b - 2) paths.push(P('ref', [[X, zb(X) - zmin + t], [X, topZ(X) - zmin - t]]));
    if (!high && wx1 > a && wx0 < b) paths.push(P('ref', [[Math.max(a, wx0), +W.z - zmin], [Math.min(b, wx1), +W.z - zmin]]), T((Math.max(a, wx0) + Math.min(b, wx1)) / 2, +W.z - zmin + 4, 'ala', 6));
    if (isOn(d, 'htail')) { const z = +d.htail.z - zmin, x0 = Math.max(a, +d.htail.x), x1 = Math.min(b, +d.htail.x + +d.htail.root_chord); if (z > 0 && z < h && x1 - x0 > 5) paths.push(P('ref', [[x0, z], [x1, z]]), T(x0 + 14, z + 4, 'cola', 6)); }
    const nm = tname('Lateral del fuselaje', k, sideT.length), cx = (a + b) / 2;
    paths.push(T(cx, (zt - zmin) * 0.45, nm, 7, { role: 'name' }), T(cx, (zt - zmin) * 0.45 - 10, '×2 (una en espejo)', 6, { role: 'qty' }));
    out.push({ id: `fuse_side_${k + 1}`, name: nm, group: 'fuselage', qty: 2, mirror: true, axis: null,
      where: `Pared de la caja del fuselaje (izquierda y derecha, en espejo).${saddle && wx0 < b && wx1 > a ? ' El hueco de arriba es el asiento del ala.' : ''} Las líneas grises marcan dónde van las cuadernas${isOn(d, 'htail') ? ' y la cola' : ''}.${sideT.length > 1 ? ' Se une a tope con el tramo siguiente.' : ''}`, paths });
  });
  joints += 2 * (sideT.length - 1);
  // piso y techo (entre los laterales)
  const Wmax = Math.max(...xs.map((X) => 2 * dims(X).a));
  const strip = (x0, x1) => { const s = xsIn(x0, x1); return [...s.map((X) => [X, Wmax / 2 + dims(X).a - t]), ...s.slice().reverse().map((X) => [X, Wmax / 2 - dims(X).a + t])]; };
  const floorT = tramos(0, L);
  floorT.forEach(([a, b], k) => {
    const nm = tname('Piso del fuselaje', k, floorT.length), paths = [P('cut', strip(a, b), true), T((a + b) / 2, Wmax / 2, nm, 6.5, { role: 'name' })];
    for (const [X] of formers.slice(1)) if (X > a + 2 && X < b - 2) paths.push(P('ref', [[X, Wmax / 2 - dims(X).a + t], [X, Wmax / 2 + dims(X).a - t]]));
    out.push({ id: `fuse_floor_${k + 1}`, name: nm, group: 'fuselage', qty: 1, mirror: false, axis: null, where: 'Fondo de la caja: va pegado entre los dos laterales, por abajo.', paths });
  });
  joints += floorT.length - 1;
  const hat = F.hatch && F.hatch.on ? [clamp(+F.hatch.x0, 0, L), clamp(+F.hatch.x0 + +F.hatch.len, 0, L)] : null;
  const tops = [];
  for (const [a, b, name] of saddle ? [[0, wx0, 'Techo delantero'], [wx1, L, 'Techo trasero']] : [[0, L, 'Techo del fuselaje']]) {
    const tt = tramos(a, b);
    tt.forEach(([p, q], k) => tops.push([p, q, tname(name, k, tt.length, ['delante', 'detrás'])]));
    joints += tt.length - 1;
  }
  if (joints) out.push({ id: 'fuse_joint', name: 'Refuerzo de unión del fuselaje', group: 'fuselage', qty: joints, mirror: false, axis: null,
    where: 'Tiras que se pegan por dentro, encima de cada unión de tramos del fuselaje (laterales, piso y techo).', paths: [P('cut', rect(0, 0, 50, Math.max(20, 0.6 * h)), true), T(25, Math.max(20, 0.6 * h) / 2, 'unión', 6, { angle: 90 })] });
  tops.forEach(([a, b, name], i) => {
    if (b - a < 15) return;
    const paths = [P('cut', strip(a, b), true), T((a + b) / 2, Wmax / 2, name, 6.5, { role: 'name' })];
    if (hat && hat[0] >= a + 5 && hat[1] <= b - 5) {
      const w = Math.min(...[hat[0], hat[1]].map((X) => dims(X).a)) - t - 4;
      paths.push(P('cut', rect(hat[0], Wmax / 2 - w, hat[1], Wmax / 2 + w), true), T((hat[0] + hat[1]) / 2, Wmax / 2 + w - 8, 'tapa', 6));
      out.push({ id: 'hatch', name: 'Tapa de batería', group: 'hatch', qty: 1, mirror: false, axis: null, where: 'La tapa que sale del techo: por ahí metes la batería. Sujétala con cinta o un imán.',
        paths: [P('cut', rect(0, 0, hat[1] - hat[0], 2 * w), true), T((hat[1] - hat[0]) / 2, w, 'Tapa', 7, { role: 'name' })] });
    }
    out.push({ id: `fuse_top_${i + 1}`, name, group: 'fuselage', qty: 1, mirror: false, axis: null, where: 'Techo de la caja: se pega entre los laterales, por arriba.', paths });
  });
  // cuadernas (el cortafuegos lleva los agujeros del motor)
  formers.forEach(([X, name], i) => {
    const D = dims(X), w = i === 0 ? 2 * D.a : 2 * (D.a - t), hh = i === 0 ? topZ(X) - zb(X) : topZ(X) - zb(X) - 2 * t;
    if (w < 8 || hh < 8) return;
    const paths = [P('cut', rect(0, 0, w, hh), true), T(w / 2, hh - 7, name, 5.5, { role: 'name' })];
    const fwl = F.firewall || {};
    if (i === 0 && fwl.on !== false) paths.push(...motorHoles(w / 2, hh / 2, fwl.pattern, fwl.shaft));
    else paths.push(P('cut', circle(w / 2, hh / 2, Math.min(w, hh) * 0.22, 20), true));   // hueco para los cables
    out.push({ id: `former_${i + 1}`, name, group: 'former', qty: i === 0 ? 2 : 1, mirror: false, axis: null,
      where: i === 0 ? 'Cortafuegos: dos capas pegadas en el morro; el motor se atornilla aquí (agujeros de la cruz del motor).' : 'Cuaderna interior: mantiene la caja cuadrada. El agujero del centro es para los cables.', paths });
  });
}
function podParts(d, f, out) {
  const F = d.fuselage, W = d.wing, t = f.thickness;
  const tailEnd = Math.max(isOn(d, 'htail') ? +d.htail.x + +d.htail.root_chord : 0, isOn(d, 'vtail') ? +d.vtail.x + +d.vtail.root_chord : 0, +F.length);
  const Lp = clamp(+W.x + 0.8 * +W.root_chord, 120, +F.length), wp = Math.min(+F.width, 70), hp = Math.min(+F.height, 70);
  out.push({ id: 'pod_side', name: 'Power pod · lateral', group: 'fuselage', qty: 2, mirror: false, axis: null, where: 'Laterales de la caja corta (power pod) que lleva el motor, la batería y la electrónica.',
    paths: [P('cut', rect(0, 0, Lp, hp), true), T(Lp / 2, hp / 2, 'Power pod · lateral', 7, { role: 'name' })] });
  for (const [id, name] of [['pod_floor', 'Power pod · piso'], ['pod_top', 'Power pod · techo']]) {
    out.push({ id, name, group: 'fuselage', qty: 1, mirror: false, axis: null, where: 'Piso / techo del power pod (entre los laterales).', paths: [P('cut', rect(0, 0, Lp, wp - 2 * t), true), T(Lp / 2, (wp - 2 * t) / 2, name, 6, { role: 'name' })] });
  }
  const fwl = F.firewall || {};
  out.push({ id: 'pod_firewall', name: 'Cortafuegos del pod', group: 'former', qty: 2, mirror: false, axis: null, where: 'Dos capas pegadas al frente del pod: aquí se atornilla el motor.',
    paths: [P('cut', rect(0, 0, wp, hp), true), ...motorHoles(wp / 2, hp / 2, fwl.pattern, fwl.shaft)] });
  const Lb = Math.max(80, tailEnd - (Lp - 60));
  if (f.spar !== 'carbon') {
    out.push({ id: 'boom', name: 'Viga de cola (2 tiras pegadas)', group: 'fuselage', qty: 2, mirror: false, axis: null, where: `Las dos tiras se pegan una contra otra (espuma doble) y forman la viga de ${Math.round(Lb)} mm que va del pod a la cola.`,
      paths: [P('cut', rect(0, 0, Lb, 30), true), T(Lb / 2, 15, 'Viga de cola', 7, { role: 'name' })] });
  }
}

// ------------------------------------------------------------------ ALA VOLANTE: derivas, cápsula, bancada
function fwParts(d, f, out) {
  const w = d.wing, b2 = +w.span / 2, wl = d.winglets || {};
  if (wl.on) {
    const cr = +wl.root_chord, ct = +wl.tip_chord, H = +wl.height, sw = +wl.sweep || 0, hd = 0.08 * +w.tip_chord;
    if (cr > 5 && H > 5) {
      const outline = [[0, 0], [cr, 0], [sw + ct, H + hd], [sw, H + hd]];
      out.push({ id: 'winglet', name: 'Deriva de punta', group: 'winglet', qty: 2, mirror: true, axis: null,
        where: 'Derivas verticales de las puntas (una en espejo). Se pegan contra el borde de la punta del ala, con el borde de fuga alineado.',
        paths: [P('cut', outline, true), P('ref', [[0, hd], [cr, hd]]), T((sw + cr) / 2, (H + hd) * 0.5, 'Deriva', 7, { role: 'name' }), T(cr * 0.5, hd + 5, 'borde del ala', 5)] });
    }
  }
  const p = d.pod || {};
  if (p.on) {
    const L = +p.length, Wd = +p.width, Hh = +p.height, t = f.thickness;
    if (L > 20 && Wd > 10 && Hh > 8) {
      out.push({ id: 'pod_side', name: 'Cápsula · lateral', group: 'pod', qty: 2, mirror: false, axis: null, where: 'Paredes de la cajita de la cápsula (batería y electrónica), encima del ala.',
        paths: [P('cut', [[0, 0], [L, 0], [L, Hh * 0.7], [L * 0.85, Hh], [L * 0.2, Hh], [0, Hh * 0.55]], true), T(L / 2, Hh / 2, 'Cápsula', 7, { role: 'name' })] });
      out.push({ id: 'pod_top', name: 'Cápsula · tapa', group: 'pod', qty: 1, mirror: false, axis: null, where: 'Tapa de la cápsula: se sujeta con cinta o imanes.', paths: [P('cut', rect(0, 0, L * 0.65, Wd - 2 * t), true), T(L * 0.32, (Wd - 2 * t) / 2, 'Tapa', 7, { role: 'name' })] });
      for (const [id, name, ww] of [['pod_front', 'Cápsula · frente', Hh * 0.55], ['pod_back', 'Cápsula · detrás', Hh * 0.7]]) {
        out.push({ id, name, group: 'pod', qty: 1, mirror: false, axis: null, where: 'Cierra la cápsula por delante / por detrás.', paths: [P('cut', rect(0, 0, Wd - 2 * t, ww), true), T((Wd - 2 * t) / 2, ww / 2, name, 5, { role: 'name' })] });
      }
    }
  }
  const mi = motorInfo(d), m = d.motor || {};
  if (mi) {
    out.push({ id: 'motor_mount', name: 'Bancada del motor', group: 'former', qty: 2, mirror: false, axis: null, where: 'Dos capas pegadas en la cara delantera del hueco de la hélice; el motor (empujador) se atornilla aquí.',
      paths: [P('cut', rect(0, 0, 40, 40), true), ...motorHoles(20, 20, m.pattern, m.shaft)] });
  }
}

// ------------------------------------------------------------------ acomodo en planchas (estantes, giro de 90°, 5 mm entre piezas)
function placeAll(parts, sheet, warns) {
  const [SW, SH] = sheet, longY = SH >= SW;
  const inst = [];
  for (const p of parts) {
    const b = bboxOf(p.paths);
    for (let k = 1; k <= Math.max(1, p.qty | 0); k++) {
      let rot;
      const fit0 = b.w <= SW - 2 * GAP && b.h <= SH - 2 * GAP, fit90 = b.h <= SW - 2 * GAP && b.w <= SH - 2 * GAP;
      if (p.axis === 'y') {                                           // pliegues paralelos al lado largo de la plancha (si cabe así)
        rot = longY ? 0 : 90;
        if (!(rot ? fit90 : fit0) && (rot ? fit0 : fit90)) {
          rot = rot ? 0 : 90;
          if (k === 1) warns.push(`«${p.name}» no cabe con los pliegues a lo largo de la plancha: va girada (pliegues a lo ancho). Si puedes, usa una plancha más grande.`);
        }
      } else {
        const pref = (b.h >= b.w) === longY ? 0 : 90;
        rot = (pref === 0 ? fit0 : fit90) ? pref : fit0 ? 0 : fit90 ? 90 : pref;
      }
      inst.push({ p, k, mir: !!p.mirror && k % 2 === 0, rot, w: rot ? b.h : b.w, h: rot ? b.w : b.h, b });
    }
  }
  inst.sort((a, b) => b.h - a.h || b.w - a.w);
  const sheets = [];
  const newSheet = (w, h, over = false) => { const s = { w, h, over, shelves: [], parts: [] }; sheets.push(s); return s; };
  const put = (s, it, x, y) => {
    const { p, b } = it;
    const tf = ([px, py]) => { let qx = px - b.x0, qy = py - b.y0; if (it.mir) qx = b.w - qx; if (it.rot) { const t = qx; qx = b.h - qy; qy = t; } return [r1(x + qx), r1(y + qy)]; };
    const paths = p.paths.map((q) => {
      const o = { ...q, pts: q.pts.map(tf) };
      if (q.type === 'text') { o.angle = ((q.angle || 0) + (it.rot ? 90 : 0)) % 180; if (q.role === 'qty' && it.mir) o.text = 'esta: en espejo'; }
      return o;
    });
    const cuts = p.paths.filter((q) => q.type === 'cut' && q.closed);
    const area = p.paper || !cuts.length ? 0 : Math.max(0, polyArea(cuts[0].pts) - cuts.slice(1).reduce((a, q) => a + polyArea(q.pts), 0));
    s.parts.push({ id: p.id, name: p.name, qty: p.qty, mirror: !!p.mirror, copy: it.k, mirrored: it.mir, group: p.group, where: p.where, paper: !!p.paper,
      paths, bbox: [[r1(x), r1(y)], [r1(x + it.w), r1(y + it.h)]], area_mm2: Math.round(area) });
  };
  for (const it of inst) {
    if (it.w > SW - 2 * GAP + 0.01 || it.h > SH - 2 * GAP + 0.01) {
      if (it.k === 1) warns.push(`«${it.p.name}» mide ${Math.round(it.b.w)} × ${Math.round(it.b.h)} mm y no cabe en la plancha de ${SW} × ${SH} mm: usa una plancha más grande${it.p.group === 'wing' ? ' o el método KFm' : ''}.`);
      put(newSheet(Math.max(SW, it.w + 2 * GAP), Math.max(SH, it.h + 2 * GAP), true), it, GAP, GAP);
      continue;
    }
    let done = false;
    for (const s of sheets) {
      if (s.over) continue;
      for (const sh of s.shelves) if (sh.x + it.w <= s.w - GAP + 0.01 && it.h <= sh.h + 0.01) { put(s, it, sh.x, sh.y); sh.x += it.w + GAP; done = true; break; }
      if (done) break;
      const last = s.shelves[s.shelves.length - 1], y = last ? last.y + last.h + GAP : GAP;
      if (y + it.h <= s.h - GAP + 0.01) { const sh = { y, h: it.h, x: GAP }; s.shelves.push(sh); put(s, it, sh.x, sh.y); sh.x += it.w + GAP; done = true; break; }
    }
    if (!done) { const s = newSheet(SW, SH); const sh = { y: GAP, h: it.h, x: GAP }; s.shelves.push(sh); put(s, it, GAP, GAP); sh.x += it.w + GAP; }
  }
  return sheets.map(({ w, h, over, parts: ps }) => ({ w, h, over, parts: ps }));
}

// planos aproximados (mismo formato que POST /api/plane/foam; source: 'local')
export function localPlans(d, getAf) {
  d = enEspuma(d);
  const f = foamOf(d), parts = [], warns = [];
  if (isV3Foam(d)) return { sheets: [], parts: [], warnings: ['Los planos de este avión los calcula el servidor de Mech3D (aquí no hay versión aproximada).'], source: 'local', pending: true,
    summary: { sheets: 0, sheet: f.sheet.slice(), thickness: f.thickness, mass_g: null, notes: [] } };
  wingParts(d, f, getAf, parts, warns);
  if (isFW(d)) fwParts(d, f, parts);
  else { tailParts(d, f, getAf, parts); fuseParts(d, f, parts, warns); }
  const sheets = placeAll(parts, f.sheet, warns);
  let area = 0, cutLen = 0;
  for (const s of sheets) for (const p of s.parts) { area += p.area_mm2; for (const q of p.paths) if (q.type === 'cut') cutLen += polyLen(q.pts, q.closed); }
  const list = parts.map((p) => { const b = bboxOf(p.paths); return { id: p.id, name: p.name, qty: p.qty, mirror: !!p.mirror, group: p.group, where: p.where, size: [r1(b.w), r1(b.h)], paper: !!p.paper }; });
  const mass = area / 1e6 * arealGm2(f) * 1.12;                     // + ~12 % de cola caliente y cinta
  return {
    sheets, parts: list, warnings: warns, source: 'local',
    summary: { sheets: sheets.length, sheet: f.sheet.slice(), thickness: f.thickness, foam_area_dm2: r1(area / 1e4), glue_m: r1(cutLen * 0.35 / 1000), mass_g: Math.round(mass),
      notes: ['Planos aproximados hechos en el navegador: el servidor dará los definitivos (con las medidas exactas y el PDF).'] },
  };
}

// ------------------------------------------------------------------ VISTA 3D: el avión hecho de placas (mallas {v, i})
function MB() {
  const v = [], i = [];
  return {
    v, i,
    add(p) { v.push(p[0], p[1], p[2]); return v.length / 3 - 1; },
    tri(a, b, c) { i.push(a, b, c); },
    quad(a, b, c, e) { i.push(a, b, c, a, c, e); },
  };
}
// banda con grosor: secs[j] = {o: [pts3], i: [pts3]} (mismo número de puntos) → sólido cerrado con las caras en el mismo sentido
function bandLoft(M, secs) {
  if (secs.length < 2) return;
  const n = secs[0].o.length, m = 2 * n, ring = secs.map((s) => [...s.o, ...s.i.slice().reverse()].map((p) => M.add(p)));
  for (let j = 0; j < ring.length - 1; j++) for (let k = 0; k < m; k++) M.quad(ring[j][k], ring[j][(k + 1) % m], ring[j + 1][(k + 1) % m], ring[j + 1][k]);
  const r0 = ring[0], r1_ = ring[ring.length - 1];
  for (let k = 0; k < n - 1; k++) {
    M.quad(r0[k], r0[m - 1 - k], r0[m - 2 - k], r0[k + 1]);
    M.quad(r1_[k], r1_[k + 1], r1_[m - 2 - k], r1_[m - 1 - k]);
  }
}
// tubo (varilla de carbono / brocheta) por una lista de centros
function tubeLoft(M, centers, r, nSeg = 10) {
  if (centers.length < 2) return;
  const rings = centers.map((c) => Array.from({ length: nSeg }, (_, k) => M.add([c[0] + r * Math.cos(2 * Math.PI * k / nSeg), c[1], c[2] + r * Math.sin(2 * Math.PI * k / nSeg)])));
  for (let j = 0; j < rings.length - 1; j++) for (let k = 0; k < nSeg; k++) M.quad(rings[j][k], rings[j][(k + 1) % nSeg], rings[j + 1][(k + 1) % nSeg], rings[j + 1][k]);
  for (const [rg, flip] of [[rings[0], true], [rings[rings.length - 1], false]]) for (let k = 1; k < nSeg - 1; k++) {
    if (flip) M.tri(rg[0], rg[k + 1], rg[k]); else M.tri(rg[0], rg[k], rg[k + 1]);
  }
}
const plate2 = (x0, x1, z0, z1) => ({ o: [[x0, z1], [x1, z1]], i: [[x0, z0], [x1, z0]] });

/* modelo 3D: [{id, name, group, mesh:{v,i}}]. group: wing, ctrl, spar, rod, htail, vtail, fuselage, hatch, former, winglet, pod */
export function foamModel(d, getAf) {
  d = enEspuma(d);
  const f = foamOf(d), t = f.thickness, plates = [];
  if (isV3Foam(d)) return shapeModel(d, getAf);
  const out = (id, name, group, M) => { if (M.i.length) plates.push({ id, name, group, mesh: { v: M.v, i: M.i } }); };
  // superficie (ala / cola): secFn(s, ctl) → {clave: banda 2D en (xa, z mm)} ; se hace un loft por tramo y por clave
  function surfacePlates(kind, secFn, names, mirrorList) {
    const S = surf(d, kind), L = S.L;
    if (!(L > 5 && S.cr > 3)) return;
    const ctls = controlsOf(d, kind, getAf), fw = kind === 'wing' && isFW(d), mi = fw ? motorInfo(d) : null, nY = mi ? Math.min(L, mi.notchY) : 0;
    const brk = [0, L, ...(S.kink ? [S.kink.t * L] : []), ...ctls.flatMap((c) => [c.sa, c.sb]), ...(nY ? [nY] : [])].filter((v) => v >= 0 && v <= L).sort((a, b) => a - b);
    const segs = [];
    for (let k = 0; k < brk.length - 1; k++) if (brk[k + 1] - brk[k] > 0.5) segs.push([brk[k], brk[k + 1]]);
    for (const mir of mirrorList) {
      const Ms = {};
      for (const [a, b] of segs) {
        const mid = (a + b) / 2, ctl = ctls.find((c) => mid > c.sa && mid < c.sb) || null, notch = nY && mid < nY;
        const secs = {};
        for (const y of stationsIn(a, b, [], S.twist ? 30 : 80)) {
          const tt = y / L, c = chordAt(S, tt), res = kind === 'vtail' || kind === 'htail' ? null : sectionRes(d, kind, tt, getAf);
          const cap = notch ? clamp((mi.Xn - xleAt(S, tt)) / c, 0.05, 1) : 1;
          const front = ctls.length ? Math.min(...ctls.map((q) => hingeOf(q, tt))) : null;       // la bisagra más adelantada de toda el ala
          const bands = secFn({ tt, c, res, cap, front, hinge: ctl ? hingeOf(ctl, tt) : null, gap: ctl ? ctl.gap || 0.8 : 0 });
          if (bands.ctrl && ctl && ctl.label) { bands[`ctrl:${ctl.label}`] = bands.ctrl; delete bands.ctrl; }   // un mando por tipo (alerón, flap…)
          for (const [key, bd] of Object.entries(bands)) {
            if (!bd) continue;
            const map = (p) => surfPoint(S, tt, p[0], p[1] / c, mir);
            (secs[key] = secs[key] || []).push({ o: bd.o.map(map), i: bd.i.map(map) });
          }
        }
        for (const [key, list] of Object.entries(secs)) {
          if (list.length < 2 || list.some((s) => s.o.length !== list[0].o.length)) continue;
          bandLoft(Ms[key] = Ms[key] || MB(), list);
        }
      }
      const sd = S.vertical ? '' : mir ? 'L' : 'R';
      for (const [key, M] of Object.entries(Ms)) {
        if (key.startsWith('ctrl:')) { out(`${kind}_ctrl_${key.slice(5)}_${sd}`, `${key.slice(5)}${S.vertical ? '' : mir ? ' izquierdo' : ' derecho'} (bisagra de papel)`, 'ctrl', M); continue; }
        const nm = names[key];
        if (nm) out(`${kind}_${key}_${sd}`, typeof nm === 'function' ? nm(mir) : nm, nm.group || (key === 'ctrl' ? 'ctrl' : key === 'spar' ? 'spar' : kind), M);
      }
    }
  }
  const side = (mir) => (mir ? 'izquierda' : 'derecha'), sideM = (mir) => (mir ? 'izquierdo' : 'derecho');
  // ---- ala
  const meth = wingFam(d, f), sp = (d.wing.spars || [])[0], spPos = sp ? clamp(+sp.pos || 0.28, 0.08, 0.8) : 0.28;
  // técnicas que siguen el perfil hasta atrás (todas las nuevas menos KFm): el mando es una cuña cerrada con la bisagra arriba
  const shaped = f.wing_method !== 'kfm' && !!WING_TECHS[f.wing_method];
  const ctlLabel = isFW(d) ? 'Elevón' : 'Alerón';
  const wingNames = {
    main: (m) => `Ala ${side(m)} (${meth === 'ft_fold' ? 'lámina plegada' : meth === 'kfm2' && !shaped ? 'placa de abajo' : 'placa'})`,
    step: (m) => `Escalón KFm ${side(m)}`, wall: (m) => `Cierre del ala ${side(m)}`, ctrl: (m) => `${ctlLabel} ${sideM(m)} (bisagra de papel)`,
    spar: (m) => `Larguero de espuma ${sideM(m)}`,
  };
  wingNames.step.group = 'wing'; wingNames.wall.group = 'wing';
  const K = 26;
  surfacePlates('wing', ({ c, res, cap, front, hinge, gap }) => {
    const B = {}, T0 = (xa) => thickAt(res, xa) * c;
    if (shaped) {                                                      // (mientras Python calcula las piezas: las mismas formas, sobre fondo plano)
      const T = (xa) => (xa < 0.3 ? T0(xa) : Math.max(T0(xa), 1.5)), xe = Math.min(hinge != null ? hinge - 0.2 / c : 1, cap), xs = cosXs(0, xe, K), bot = xs.slice().reverse(), top = xs.slice(1);
      B.main = {
        o: [...bot.map((x) => [x, 0]), ...top.map((x) => [x, T(x)])],
        i: [...bot.map((x) => [x + (x < 0.02 ? t / c : 0), Math.min(t, T(x) / 2)]), ...top.map((x) => [x + (x < 0.02 ? t / c : 0), Math.max(T(x) - t, T(x) / 2)])],
      };
      if (hinge != null && xe < cap && T(xe) > 2 * t + 2.5) B.wall = plate2(xe - t / c, xe, t, T(xe) - t);      // larguerillo: cierra el ala fija delante de la bisagra
      if (sp && f.spar === 'foam_box') { const hz = T(spPos) - t; if (hz > 2 * t) B.spar = plate2(spPos - t / c / 2, spPos + t / c / 2, t, hz); }
      if (hinge != null && hinge + 0.03 < cap) {
        const x0 = hinge + 0.2 / c, x1 = Math.min(hinge + (0.5 * T(hinge) + 0.5) / c, cap - 0.01), at = (a) => Array.from({ length: 11 }, (_, k) => a + (cap - a) * k / 10);
        B.ctrl = { o: at(x0).map((x) => [x, T(x)]), i: at(x1).map((x) => [x, 0]) };
      }
      return B;
    }
    const xe = Math.min(hinge != null ? hinge - gap / 2 / c : 1, cap);
    if (meth === 'ft_fold') {
      // la plegada de antes: arriba baja en recta desde lo más grueso hasta quedar en dos capas, acaba en bisel delante de la bisagra más adelantada (en toda
      // la envergadura) y detrás sigue sólo la capa de abajo, de la que salen los mandos (fold_section y x_top_end de foamboard.py)
      const xt = front != null ? Math.min(Math.max(front - (t + 2) / c, Math.min(0.5, front - 2 / c)), cap) : cap, z1 = 2 * t;
      let xm = 0; for (const x of cosXs(0, 1, 60)) if (T0(x) > T0(xm)) xm = x;
      const xr = Math.max(xm, spPos + Math.min(Math.max(0.15 * c, 3 * t), 45) / 2 / c), zr = Math.max(T0(xr), z1), ramp = xt < 1 - 0.5 / c && xt > xr + 5 / c && T0(xt) > z1 + 0.3;
      const U = (x) => { const z = x < xm ? T0(x) : Math.max(T0(x), z1); return ramp && x > xr ? Math.max(z1, Math.min(z, zr + (z1 - zr) * (x - xr) / (xt - xr))) : z; };
      const xs = cosXs(0, xe, K), bot = xs.slice().reverse(), xb = Math.max(xt - t / c, 0.4), top = cosXs(0, xb, K).slice(1), li = (x) => Math.min(t, x < xm ? T0(x) / 2 : t);
      B.main = {
        o: [...bot.map((x) => [x, 0]), ...top.map((x) => [x, U(x)]), [xt, t + 0.2]],
        i: [...bot.map((x) => [x + (x < 0.02 ? t / c : 0), li(x)]), ...top.map((x) => [x + (x < 0.02 ? t / c : 0), Math.max(U(x) - t, U(x) / 2)]), [xt, t]],
      };
      if (sp && f.spar === 'foam_box') { const w = Math.max(14, 0.1 * c) / c / 2, hz = U(spPos) - t; if (hz > 2 * t) B.spar = { o: [[spPos - w, hz], [spPos + w, hz]], i: [[spPos - w, t], [spPos + w, t]] }; }
    } else {
      B.main = plate2(0, xe, 0, t);
      if (meth === 'kfm2') B.step = plate2(0, Math.min(0.5, xe), t, 2 * t);
      if (sp && f.spar === 'foam_box') B.spar = plate2(spPos - t / c / 2, spPos + t / c / 2, meth === 'kfm2' ? 2 * t : t, (meth === 'kfm2' ? 2 * t : t) + Math.max(3 * t, 12));
    }
    if (hinge != null) B.ctrl = plate2(hinge + gap / 2 / c, Math.max(hinge + gap / 2 / c + 0.01, cap), 0, t);
    return B;
  }, wingNames, [false, true]);
  // varilla de carbono o brocheta por el larguero
  if (sp && f.spar !== 'foam_box') {
    const S = surf(d, 'wing'), L = S.L, yEnd = (sp.end != null ? clamp(+sp.end, 0.1, 1) : 1) * L - 5, r = f.spar === 'carbon' ? (+sp.d || 6) / 2 : 1.5;
    for (const mir of [false, true]) {
      const M = MB(), cs = stationsIn(0, yEnd, [], 40).map((y) => {
        const tt = y / L, c = chordAt(S, tt), res = sectionRes(d, 'wing', tt, getAf);
        const z = meth === 'ft_fold' ? thickAt(res, spPos) * c / 2 : meth === 'kfm2' ? t + r : t + r;
        return surfPoint(S, tt, spPos, z / c, mir);
      });
      tubeLoft(M, cs, r);
      out(`rod_${mir ? 'L' : 'R'}`, f.spar === 'carbon' ? `Tubo de carbono Ø${+sp.d || 6}` : 'Palito de brocheta', 'rod', M);
    }
  }
  if (isFW(d)) fwModel(d, f, out);
  else {
    // ---- cola (placas planas centradas en su cuerda)
    const tailSec = ({ c, hinge, gap }) => {
      const xe = hinge != null ? hinge - gap / 2 / c : 1, B = { main: plate2(0, xe, -t / 2, t / 2) };
      if (hinge != null) B.ctrl = plate2(hinge + gap / 2 / c, 1, -t / 2, t / 2);
      return B;
    };
    if (isOn(d, 'htail')) surfacePlates('htail', tailSec, { main: (m) => `Estabilizador ${sideM(m)}`, ctrl: (m) => `Elevador ${sideM(m)}` }, [false, true]);
    if (isOn(d, 'vtail')) surfacePlates('vtail', tailSec, { main: () => 'Deriva', ctrl: () => 'Timón de dirección' }, [false]);
    if (isOn(d, 'fuselage')) (f.fuselage_method === 'pod' ? podModel : boxModel)(d, f, out);
  }
  return plates;
}

// avión v3 mientras llegan sus placas del servidor (model3d): la forma del avión con los colores del foamboard
const SHAPE_GROUP = { wing: 'wing', wing2: 'wing', wing3: 'wing', htail: 'htail', vtail: 'vtail', fuselage: 'fuselage', hatch: 'hatch', canopy: 'canopy', cowl: 'cowl', nacelle: 'nacelle',
  boom_mount: 'boom', strut: 'strut', gear: 'gear', wheel: 'wheel', float: 'float', duct: 'duct' };
function shapeModel(d, getAf) {
  const out = [];
  for (const p of GEOM.buildPreview(d, getAf).pieces) {
    if (!p.mesh || !p.mesh.i || !p.mesh.i.length || /_key$/.test(p.id)) continue;
    const g = p.control || /aileron|flap|elevator|rudder|elevon|spoiler/.test(p.group || '') || p.kind === 'control' ? 'ctrl' : SHAPE_GROUP[p.group] || SHAPE_GROUP[p.kind] || SHAPE_GROUP[p.surface];
    if (g) out.push({ id: p.id, name: p.name, group: g, mesh: { v: p.mesh.v, i: p.mesh.i }, shape: true });
  }
  return out;
}

// caja de 4 paneles + cuadernas (pod = true: la misma caja, corta, con la cuaderna trasera del pod, como el servidor)
function boxModel(d, f, out, pod = false) {
  const F = d.fuselage, h = +F.height, t = f.thickness, W = d.wing;
  const L = pod ? podLen(d) : +F.length;
  const wx0 = +W.x, wx1 = +W.x + +W.root_chord, high = +W.z >= 0;
  const hat = F.hatch && F.hatch.on ? [clamp(+F.hatch.x0, 0, L), clamp(+F.hatch.x0 + +F.hatch.len, 0, L)] : null;
  const xs = stationsIn(0, L, [+F.nose, wx0, wx1, ...(hat || [])], 20);
  const D = (X) => fuseDims(d, X), zt = h / 2, zb = (X) => { const q = D(X); return q.zc - q.b; };
  const topZ = (X) => { if (!high || X < wx0 || X > wx1) return zt; const z = wingChordZ(d, X); return z == null ? zt : clamp(z, zb(X) + 12, zt); };
  for (const sg of [1, -1]) {
    const M = MB();
    bandLoft(M, xs.map((X) => { const a = D(X).a; return { o: [[X, sg * a, zb(X)], [X, sg * a, topZ(X)]], i: [[X, sg * (a - t), zb(X)], [X, sg * (a - t), topZ(X)]] }; }));
    out(`fuse_side_${sg > 0 ? 'R' : 'L'}`, `Lateral ${sg > 0 ? 'derecho' : 'izquierdo'} del fuselaje`, 'fuselage', M);
  }
  const strip = (x0, x1, top) => {
    const q = [x0, ...xs.filter((X) => X > x0 + 0.3 && X < x1 - 0.3), x1];
    return q.map((X) => { const a = D(X).a - t, z0 = top ? zt - t : zb(X), z1 = top ? zt : zb(X) + t; return { o: [[X, -a, z1], [X, a, z1]], i: [[X, -a, z0], [X, a, z0]] }; });
  };
  let M = MB(); bandLoft(M, strip(0, L, false)); out('fuse_floor', 'Piso del fuselaje', 'fuselage', M);
  const saddle = high && xs.some((X) => topZ(X) < zt - 0.5);
  const spans = saddle ? [[0, wx0], [wx1, L]] : [[0, L]];
  for (const [a, b] of spans) {
    if (b - a < 2) continue;
    const parts = hat && hat[0] > a && hat[1] < b ? [[a, hat[0], 0], [hat[0], hat[1], 1], [hat[1], b, 0]] : [[a, b, 0]];
    for (const [p, q, isHat] of parts) { if (q - p < 1) continue; M = MB(); bandLoft(M, strip(p, q, true)); out(isHat ? 'hatch' : `fuse_top_${Math.round(p)}`, isHat ? 'Tapa de batería' : 'Techo del fuselaje', isHat ? 'hatch' : 'fuselage', M); }
  }
  const formers = pod ? [0, ...(wx0 - 12 > 3 * t + 15 ? [wx0 - 12] : []), L - t / 2 - 1] : [0, Math.max(20, wx0 - 4), Math.min(L - 25, wx1 + 4)];
  formers.forEach((X, k) => {
    if (k > 0 && X - formers[k - 1] < 25) return;
    const q = D(X), a = k === 0 ? q.a : q.a - t, z0 = k === 0 ? zb(X) : zb(X) + t, z1 = k === 0 ? topZ(X) : topZ(X) - t, x0 = k === 0 ? -t : X - t / 2, x1 = k === 0 ? 0 : X + t / 2;
    M = MB(); bandLoft(M, [{ o: [[x0, -a, z1], [x0, a, z1]], i: [[x0, -a, z0], [x0, a, z0]] }, { o: [[x1, -a, z1], [x1, a, z1]], i: [[x1, -a, z0], [x1, a, z0]] }]);
    out(`former_${k + 1}`, k === 0 ? 'Cortafuegos' : pod && k === formers.length - 1 ? 'Cuaderna trasera del pod' : 'Cuaderna', 'former', M);
  });
  // (para la viga del pod: centro de la cuaderna trasera)
  return { zMid: (zb(L) + topZ(L)) / 2, zTop: topZ(L), zBot: zb(L), L };
}
// largo del «power pod»: hasta detrás del larguero del ala (igual que foamboard.py)
const podLen = (d) => Math.min(+d.fuselage.length, Math.max(+d.wing.x + 0.75 * +d.wing.root_chord, +d.fuselage.nose + 80));
// «power pod» + viga de cola
// (igual que foamboard.py: el pod es la caja del fuselaje, corta; la viga va de X = ala + 25 % de la cuerda hasta el final de la cola,
//  caja cuadrada de espuma de lado 0,3·alto (16–30 mm) o tubo de carbono de Ø8 (Ø10 si la envergadura ≥ 1 m) con su soporte de cola)
function podModel(d, f, out) {
  const F = d.fuselage, W = d.wing, t = f.thickness, carbon = f.spar === 'carbon';
  const P = boxModel(d, f, out, true);
  const x0 = +W.x + 0.25 * +W.root_chord;
  const x1 = Math.max(isOn(d, 'htail') ? +d.htail.x + +d.htail.root_chord : 0, isOn(d, 'vtail') ? +d.vtail.x + +d.vtail.root_chord : 0, +F.length);
  if (!(x1 - x0 > 20)) return;
  const b = clamp(0.3 * +F.height, 16, 30), r = (+W.span >= 1000 ? 10 : 8) / 2;
  const half = carbon ? r : b / 2;
  // altura: entra por la cuaderna trasera del pod (arriba si es tubo) y llega justo debajo del estabilizador (o de su soporte)
  const zA = carbon ? P.zMid + 0.25 * (P.zTop - P.zBot) : P.zMid;
  const zTail = isOn(d, 'htail') ? +d.htail.z - t / 2 - (carbon ? t : 0) - half : zA;
  const zAt2 = (X) => zA + (zTail - zA) * clamp((X - P.L) / Math.max(1, x1 - P.L), 0, 1);
  const M = MB();
  if (carbon) tubeAlong(M, [[x0, 0, zAt2(x0)], [P.L, 0, zAt2(P.L)], [x1, 0, zAt2(x1)]], r);
  else bandLoft(M, [x0, P.L, x1].map((X) => { const z = zAt2(X); return { o: [[X, -b / 2, z + b / 2], [X, b / 2, z + b / 2]], i: [[X, -b / 2, z - b / 2], [X, b / 2, z - b / 2]] }; }));
  out('boom', carbon ? `Viga de cola (tubo de carbono Ø${2 * r})` : 'Viga de cola (caja de espuma)', carbon ? 'rod' : 'fuselage', M);
  if (carbon && isOn(d, 'htail')) {                                   // soporte de cola: placa de 90 × 40 encima del final del tubo
    const xe = x1 - 4, xs = xe - 90, zt = zTail + r, S = MB();
    bandLoft(S, [xs, xe].map((X) => ({ o: [[X, -20, zt + t], [X, 20, zt + t]], i: [[X, -20, zt], [X, 20, zt]] })));
    out('tail_mount', 'Soporte de cola', 'fuselage', S);
  }
}
// tubo recto por tramos en cualquier dirección (viga de cola de carbono)
function tubeAlong(M, centers, r, nSeg = 14) {
  if (centers.length < 2) return;
  const a = centers[0], z = centers[centers.length - 1], dv = [z[0] - a[0], z[1] - a[1], z[2] - a[2]], L = Math.hypot(...dv) || 1;
  const dn = dv.map((v) => v / L), u0 = [-dn[2], 0, dn[0]], lu = Math.hypot(...u0) || 1, u = u0.map((v) => v / lu);
  const w = [dn[1] * u[2] - dn[2] * u[1], dn[2] * u[0] - dn[0] * u[2], dn[0] * u[1] - dn[1] * u[0]];
  const rings = centers.map((c) => Array.from({ length: nSeg }, (_, k) => {
    const ca = Math.cos(2 * Math.PI * k / nSeg) * r, sa = Math.sin(2 * Math.PI * k / nSeg) * r;
    return M.add([c[0] + u[0] * ca + w[0] * sa, c[1] + u[1] * ca + w[1] * sa, c[2] + u[2] * ca + w[2] * sa]);
  }));
  for (let j = 0; j < rings.length - 1; j++) for (let k = 0; k < nSeg; k++) M.quad(rings[j][k], rings[j][(k + 1) % nSeg], rings[j + 1][(k + 1) % nSeg], rings[j + 1][k]);
  for (const [rg, flip] of [[rings[0], true], [rings[rings.length - 1], false]]) for (let k = 1; k < nSeg - 1; k++) {
    if (flip) M.tri(rg[0], rg[k + 1], rg[k]); else M.tri(rg[0], rg[k], rg[k + 1]);
  }
}
// ala volante: derivas de punta, cápsula y bancada
function fwModel(d, f, out) {
  const w = d.wing, t = f.thickness, b2 = +w.span / 2, wl = d.winglets || {};
  const zTip = +w.z + b2 * Math.tan((+w.dihedral || 0) * Math.PI / 180);
  if (wl.on) {
    const cr = +wl.root_chord, ct = +wl.tip_chord, H = +wl.height, sw = +wl.sweep || 0, k = (+wl.cant || 0) * Math.PI / 180;
    const xoff = wl.x_off != null && Number.isFinite(+wl.x_off) ? +wl.x_off : +w.tip_chord - cr, X0 = +w.x + +w.sweep + xoff, hd = 0.08 * +w.tip_chord;
    for (const sg of [1, -1]) {
      const M = MB();
      const sec = (hh) => { const s = clamp(hh / H, 0, 1), c = cr + (ct - cr) * s, xl = X0 + sw * s, oy = b2 + Math.max(0, hh) * Math.sin(k), oz = zTip + hh * Math.cos(k), ny = Math.cos(k), nz = -Math.sin(k);
        return { o: [[xl, sg * (oy + t * ny), oz + t * nz], [xl + c, sg * (oy + t * ny), oz + t * nz]], i: [[xl, sg * oy, oz], [xl + c, sg * oy, oz]] }; };
      bandLoft(M, [sec(-hd), sec(0), sec(H)]);
      out(`winglet_${sg > 0 ? 'R' : 'L'}`, `Deriva de punta ${sg > 0 ? 'derecha' : 'izquierda'}`, 'winglet', M);
    }
  }
  const p = d.pod || {};
  if (p.on && +p.length > 20) {
    const x0 = +p.x, x1 = x0 + +p.length, wd = +p.width / 2, z0 = +w.z + 2 * t, z1 = z0 + +p.height * 0.8;
    for (const [id, name, ya, yb, za, zb2] of [['pod_side_R', 'Cápsula (lateral)', wd - t, wd, z0, z1], ['pod_side_L', 'Cápsula (lateral)', -wd, -wd + t, z0, z1], ['pod_top', 'Cápsula (tapa)', -wd, wd, z1, z1 + t]]) {
      const M = MB();
      bandLoft(M, [x0, x1].map((X) => ({ o: [[X, ya, zb2], [X, yb, zb2]], i: [[X, ya, za], [X, yb, za]] })));
      out(id, name, 'pod', M);
    }
    for (const [X, id] of [[x0, 'pod_front'], [x1 - t, 'pod_back']]) {
      const M = MB();
      bandLoft(M, [X, X + t].map((x) => ({ o: [[x, -wd + t, z1], [x, wd - t, z1]], i: [[x, -wd + t, z0], [x, wd - t, z0]] })));
      out(id, 'Cápsula (frente / detrás)', 'pod', M);
    }
  }
  const mi = motorInfo(d);
  if (mi) {
    const M = MB(), z = +w.z + t;
    bandLoft(M, [mi.Xn - 2 * t, mi.Xn].map((x) => ({ o: [[x, -20, z + 20], [x, 20, z + 20]], i: [[x, -20, z - 20], [x, 20, z - 20]] })));
    out('motor_mount', 'Bancada del motor', 'former', M);
  }
}
