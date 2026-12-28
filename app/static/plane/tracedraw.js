// Taller de aviones RC — «📏 Trazar en la plancha»: DIBUJO de la plancha en SVG (sin estado ni eventos; los pone tracelab.js).
// Coordenadas de entrada: mm desde la esquina de abajo a la izquierda de la plancha (y hacia arriba), como las manda el servidor.
// Se dibuja en píxeles de pantalla (T.P) para que las letras y los grosores sean siempre nítidos, gire como gire la plancha.
import { esc } from './ui.js?v=1';

// ------------------------------------------------------------------ medidas para leer
const nf = (v, d) => (+v).toLocaleString('es-ES', { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: false });
const gcd = (a, b) => (b ? gcd(b, a % b) : a);
// «12,3 cm» · «123 mm» · «4 27/32″» (los decimales sólo si hacen falta)
export function len(mm, u = 'cm', unit = true) {
  mm = Math.round((+mm || 0) * 10) / 10;
  const whole = Math.abs(mm - Math.round(mm)) < 0.05;
  if (u === 'mm') return nf(mm, whole ? 0 : 1) + (unit ? ' mm' : '');
  if (u === 'in') {
    const n = Math.round(Math.abs(mm) / 25.4 * 32), w = Math.floor(n / 32), r = n % 32, g = gcd(r, 32) || 1;
    return (mm < 0 ? '−' : '') + (r ? `${w ? w + ' ' : ''}${r / g}/${32 / g}` : String(w)) + (unit ? '″' : '');
  }
  return nf(mm / 10, whole ? 1 : 2) + (unit ? ' cm' : '');
}

// ------------------------------------------------------------------ tipos de línea: cada uno tiene su DIBUJO, además de su color
export const KINDS = {
  cut: { t: 'Cortar del todo', s: 'Cortar', h: 'El cúter atraviesa la plancha entera. Línea continua y gruesa.', w: '#c40f2b', b: '#ff7382' },
  score: { t: 'Cortar a la mitad', s: 'A la mitad', h: 'Sólo hasta el papel de abajo, sin atravesarlo: por ahí se dobla. Línea a rayas largas.', w: '#0a55cf', b: '#74b9ff' },
  strip: { t: 'Quitar esta tira', s: 'Quitar tira', h: 'Corta a la mitad los dos lados y saca la espuma de en medio; el papel de abajo se queda. Dos líneas con rayitas.', w: '#a54b00', b: '#ffb14e' },
  bevel: { t: 'Corte inclinado (bisel)', s: 'Bisel', h: 'Con el cúter tumbado a 45°. Línea con triángulos: apuntan al lado que se rebaja.', w: '#7d1fb0', b: '#dd96ff' },
  pencil: { t: 'Sólo lápiz', s: 'Lápiz', h: 'No se corta: te dice dónde va otra pieza. Línea de puntos.', w: '#4d5866', b: '#c3ccd8' },
  edge: { t: 'Ya está cortado', s: 'Borde', h: 'Es el borde de la plancha: no hay que cortar nada.', w: '#0b7a4b', b: '#5fe3a5' },
};
export const inkOf = (board) => (board === 'black'
  ? { b: 'b', sheet: '#141517', edge: '#000', ink: '#ffffff', halo: '#141517', grid: '#ffffff', dim: '#4fe3a3', dimInk: '#04160d', done: '#5fe3a5', tint: '#ffffff', soft: '#c3ccd8' }
  : { b: 'w', sheet: '#fdfcf8', edge: '#b9b5a8', ink: '#14181d', halo: '#fdfcf8', grid: '#1d3a5f', dim: '#00734a', dimInk: '#ffffff', done: '#0b7a4b', tint: '#0a55cf', soft: '#4d5866' });
export const colorOf = (type, board) => (KINDS[type] || KINDS.pencil)[board === 'black' ? 'b' : 'w'];

// ------------------------------------------------------------------ de la plancha a la pantalla (girada de 90 en 90 y, si hace falta, del revés)
const TURN = ['left', 'top', 'right', 'bottom'];                      // girar a la derecha: lo de la izquierda pasa arriba, etc.
export const SIDE_TXT = { left: 'desde la izquierda', right: 'desde la derecha', top: 'desde arriba', bottom: 'desde abajo' };
export const EDGE_TXT = { left: 'izquierdo', right: 'derecho', top: 'de arriba', bottom: 'de abajo' };
export function mapper(w, h, { s = 1, ox = 0, oy = 0, rot = 0, flip = false } = {}) {
  rot = ((rot % 4) + 4) % 4;
  const P = (x, y) => {
    const u = flip ? w - x : x, v = h - y;
    const [a, b] = rot === 0 ? [u, v] : rot === 1 ? [h - v, u] : rot === 2 ? [w - u, h - v] : [v, w - u];
    return [ox + a * s, oy + b * s];
  };
  const inv = (X, Y) => {
    const a = (X - ox) / s, b = (Y - oy) / s;
    const [u, v] = rot === 0 ? [a, b] : rot === 1 ? [b, h - a] : rot === 2 ? [w - a, h - b] : [w - b, a];
    return [flip ? w - u : u, h - v];
  };
  // lado físico → lado en pantalla
  const side = (k) => { const q = flip && (k === 'left' || k === 'right') ? (k === 'left' ? 'right' : 'left') : k; return TURN[(TURN.indexOf(q) + rot) % 4]; };
  const W = rot % 2 ? h : w, H = rot % 2 ? w : h;
  return { P, inv, side, s, ox, oy, rot, flip, w, h, W, H };
}
// a qué distancia está un punto de los dos bordes de la esquina elegida, dicho como se ve en la pantalla: primero la horizontal
export function measure(T, corner, p) {
  const vx = corner[1] === 'l' ? p.x : T.w - p.x, vy = corner[0] === 'b' ? p.y : T.h - p.y;
  const a = { mm: vx, side: T.side(corner[1] === 'l' ? 'left' : 'right') }, b = { mm: vy, side: T.side(corner[0] === 'b' ? 'bottom' : 'top') };
  return a.side === 'left' || a.side === 'right' ? { h: a, v: b } : { h: b, v: a };
}
export const cornerSides = (T, corner) => ({ h: measure(T, corner, { x: 0, y: 0 }).h.side, v: measure(T, corner, { x: 0, y: 0 }).v.side });

const f1 = (v) => Math.round(v * 10) / 10;
const pt = (a) => `${f1(a[0])} ${f1(a[1])}`;
const poly = (T, pts, close) => pts.map((p, i) => (i ? 'L' : 'M') + pt(T.P(p.x ?? p[0], p.y ?? p[1]))).join('') + (close ? 'Z' : '');

// ------------------------------------------------------------------ una línea con el dibujo de su tipo. st: 'now' | 'on' | 'past' | 'dim'
export function strokePath(d, type, board, st = 'on', k = 1) {
  const c = colorOf(type, board), now = st === 'now', w = (now ? 4.2 : st === 'dim' ? 1.2 : 2.2) * k, op = st === 'dim' ? 0.45 : 1;
  const base = `fill="none" stroke="${c}" stroke-linejoin="round" opacity="${op}"`;
  const halo = now ? `<path d="${d}" fill="none" stroke="${c}" stroke-width="${f1(w + 11 * k)}" stroke-linecap="round" stroke-linejoin="round" opacity=".2"/>` : '';
  if (type === 'score') return `${halo}<path d="${d}" ${base} stroke-width="${f1(w)}" stroke-dasharray="${f1(15 * k)} ${f1(7 * k)}"/>`;
  if (type === 'pencil') return `${halo}<path d="${d}" ${base} stroke-width="${f1(w)}" stroke-linecap="round" stroke-dasharray="0.1 ${f1(w * 2.3)}"/>`;
  if (type === 'strip') return `${halo}<path d="${d}" ${base} stroke-width="${f1(w)}" stroke-dasharray="${f1(11 * k)} ${f1(4 * k)} ${f1(2.5 * k)} ${f1(4 * k)}"/>`;
  if (type === 'edge') return `<path d="${d}" ${base} stroke-width="${f1(w * 1.5)}" stroke-linecap="butt"/>`;
  return `${halo}<path d="${d}" ${base} stroke-width="${f1(w)}" stroke-linecap="round"/>`;
}
// triángulos del bisel a lo largo de a→b (en píxeles); side: +1 izquierda del trazo, −1 derecha
function teeth(a, b, side, board, k, st) {
  const L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (L < 8) return '';
  const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, sd = side === -1 ? 1 : -1, nx = -uy * sd, ny = ux * sd, z = (st === 'now' ? 8 : 5) * k, step = z * 3.4, n = Math.max(1, Math.floor(L / step));
  let d = '';
  for (let i = 0; i < n; i++) { const t = (i + 0.5) * L / n, x = a[0] + ux * t, y = a[1] + uy * t; d += `M${f1(x - ux * z * 0.6)} ${f1(y - uy * z * 0.6)}L${f1(x + nx * z)} ${f1(y + ny * z)}L${f1(x + ux * z * 0.6)} ${f1(y + uy * z * 0.6)}Z`; }
  return `<path d="${d}" fill="${colorOf('bevel', board)}" opacity="${st === 'dim' ? 0.45 : 1}"/>`;
}
export function drawLine(T, L, board, st, k = 1) {
  const pts = L.pts, a = T.P(pts[0].x, pts[0].y), b = T.P(pts[pts.length - 1].x, pts[pts.length - 1].y), d = poly(T, pts);
  let s = '';
  if (L.type === 'strip' && L.zone && st !== 'dim') {                 // la franja que se quita, rayada
    const z = L.zone.map((p) => T.P(p[0], p[1])), id = `tz${board === 'black' ? 'b' : 'w'}`;
    s += `<path d="M${z.map(pt).join('L')}Z" fill="url(#${id})" opacity="${st === 'now' ? 1 : 0.55}"/>`;
  }
  s += strokePath(d, L.type, board, st, k);
  if (L.type === 'bevel') s += teeth(a, b, T.flip ? -(L.side || 1) : L.side || 1, board, k, st);
  return s;
}
// muestra de línea para leyendas y textos
export function sample(type, board, w = 54, h = 18) {
  const y = h / 2, d = `M3 ${y}L${w - 3} ${y}`;
  let s = strokePath(d, type, board, 'on', 1.25);
  if (type === 'bevel') s += teeth([3, y], [w - 3, y], 1, board, 1.2, 'on');
  if (type === 'strip') s = `<path d="M3 3H${w - 3}V${h - 3}H3Z" fill="url(#tz${board === 'black' ? 'b' : 'w'})"/>${strokePath(`M3 3L${w - 3} 3M3 ${h - 3}L${w - 3} ${h - 3}`, 'strip', board, 'on', 0.9)}`;
  return `<svg class="tr-smp" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="background:${inkOf(board).sheet}" aria-hidden="true">${defs()}${s}</svg>`;
}
export const defs = () => `<defs>${['white', 'black'].map((b) => `<pattern id="tz${b === 'black' ? 'b' : 'w'}" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="${colorOf('strip', b)}" opacity=".16"/><line x1="0" y1="0" x2="0" y2="7" stroke="${colorOf('strip', b)}" stroke-width="2.6"/></pattern><pattern id="tp${b === 'black' ? 'b' : 'w'}" width="11" height="11" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><line x1="0" y1="0" x2="0" y2="11" stroke="${colorOf('strip', b)}" stroke-width="1.6" opacity=".75"/></pattern>`).join('')}</defs>`;

// ------------------------------------------------------------------ textos con contorno y pastillas
const txt = (x, y, s, size, fill, o = {}) => `<text x="${f1(x)}" y="${f1(y)}" font-size="${size}" fill="${fill}" text-anchor="${o.a || 'middle'}" dominant-baseline="central" font-weight="${o.w || 700}"${o.halo ? ` stroke="${o.halo}" stroke-width="${o.hw || size * 0.28}" paint-order="stroke" stroke-linejoin="round"` : ''}${o.op ? ` opacity="${o.op}"` : ''}${o.r ? ` transform="rotate(${o.r} ${f1(x)} ${f1(y)})"` : ''}>${esc(s)}</text>`;
const pillW = (s, size) => String(s).length * size * 0.56 + size * 0.9;
function pill(x, y, s, size, bg, fg, o = {}) {
  const w = pillW(s, size), h = size * 1.5;
  return `<g${o.r ? ` transform="rotate(${o.r} ${f1(x)} ${f1(y)})"` : ''}><rect x="${f1(x - w / 2)}" y="${f1(y - h / 2)}" width="${f1(w)}" height="${f1(h)}" rx="${f1(h / 2)}" fill="${bg}"${o.st ? ` stroke="${o.st}" stroke-width="2"` : ''}/>${txt(x, y + size * 0.04, s, size, fg, { w: 800 })}</g>`;
}

// ------------------------------------------------------------------ cuadrícula: 1 cm suave, 5 cm marcada, 10 cm con letra y número (A1, B2…), desde la esquina elegida
export function grid(T, corner, { board, step = 10, names = true, box, avoid = [] }) {
  if (!step) return '';
  const I = inkOf(board), from = (v, L, far) => (far ? L - v : v), xr = corner[1] === 'r', yt = corner[0] === 't';
  const fine = step < 10, path = [[], [], [], []], vis = (p, q) => !box || (Math.max(p[0], q[0]) >= box.x && Math.min(p[0], q[0]) <= box.x + box.w && Math.max(p[1], q[1]) >= box.y && Math.min(p[1], q[1]) <= box.y + box.h);
  const put = (v, L, vert) => {
    const k = v % 100 === 0 ? 2 : v % 50 === 0 || (fine && v % 10 === 0) ? 1 : fine && v % 5 ? 3 : 0;      // (fine: como el papel milimetrado)
    const a = vert ? T.P(from(v, L, xr), 0) : T.P(0, from(v, L, yt)), b = vert ? T.P(from(v, L, xr), T.h) : T.P(T.w, from(v, L, yt));
    if (vis(a, b)) path[k].push(`M${pt(a)}L${pt(b)}`);
  };
  const st = !fine && step * T.s < 4.2 ? Math.max(step, 50) : step;            // (de lejos, sin la de 1 cm: sería una mancha)
  for (let v = st; v < T.w; v += st) put(v, T.w, true);
  for (let v = st; v < T.h; v += st) put(v, T.h, false);
  const op = board === 'black' ? [0.13, 0.25, 0.46, 0.1] : [0.13, 0.26, 0.48, 0.1];
  let s = path.map((p, i) => (p.length ? `<path d="${p.join('')}" fill="none" stroke="${I.grid}" stroke-width="${[0.8, 1, 1.6, 0.6][i]}" opacity="${op[i]}"/>` : '')).join('');
  if (names && 100 * T.s > 34) {
    const z = Math.max(9, Math.min(20, 100 * T.s * 0.13));
    for (let i = 0; i * 100 < T.w - 25; i++) for (let j = 0; j * 100 < T.h - 25; j++) {
      const x0 = i * 100, y0 = j * 100, p = T.P(from(x0, T.w, xr), from(y0, T.h, yt)), q = T.P(from(Math.min(T.w, x0 + 100), T.w, xr), from(Math.min(T.h, y0 + 100), T.h, yt)), X = Math.min(p[0], q[0]) + z * 0.95, Y = Math.min(p[1], q[1]) + z * 0.85;
      if (avoid.some((q) => Math.abs(q[0] - X) < z * 1.9 && Math.abs(q[1] - Y) < z * 1.4)) continue;   // (ahí va el número de una pieza)
      if (!box || (X > box.x && X < box.x + box.w && Y > box.y && Y < box.y + box.h)) s += txt(X, Y, String.fromCharCode(65 + i % 26) + (j + 1), f1(z), I.grid, { op: board === 'black' ? 0.5 : 0.45, w: 700 });
    }
  }
  return s;
}

// ------------------------------------------------------------------ reglas en los cuatro bordes; se quedan pegadas a la ventana al ampliar
export function rulers(T, corner, { units = 'cm', V, band = 26, marks = [], board }) {
  const A = T.P(0, 0), B = T.P(T.w, T.h), x0 = Math.min(A[0], B[0]), x1 = Math.max(A[0], B[0]), y0 = Math.min(A[1], B[1]), y1 = Math.max(A[1], B[1]);
  const at = { left: Math.max(V.x, x0 - band), right: Math.min(V.x + V.w - band, x1), top: Math.max(V.y, y0 - band), bottom: Math.min(V.y + V.h - band, y1) };
  const c = cornerSides(T, corner), I = inkOf(board), inch = units === 'in', u = inch ? 25.4 : 10, fs = band * 0.46;
  let s = '';
  const horizL = Math.round((x1 - x0) / T.s * 10) / 10, vertL = Math.round((y1 - y0) / T.s * 10) / 10;
  const one = (side) => {
    const hz = side === 'top' || side === 'bottom', L = hz ? horizL : vertL, start = hz ? (c.h === 'left' ? x0 : x1) : (c.v === 'top' ? y0 : y1), dir = hz ? (c.h === 'left' ? 1 : -1) : (c.v === 'top' ? 1 : -1);
    const lo = hz ? Math.max(V.x, x0) : Math.max(V.y, y0), hi = hz ? Math.min(V.x + V.w, x1) : Math.min(V.y + V.h, y1), p = at[side];
    const main = side === c.v || side === c.h;                        // las dos reglas de la esquina de donde se mide
    s += hz ? `<rect x="${f1(lo)}" y="${f1(p)}" width="${f1(Math.max(0, hi - lo))}" height="${band}" fill="${main ? '#ffe9a8' : '#d8dee6'}"/>` : `<rect x="${f1(p)}" y="${f1(lo)}" width="${band}" height="${f1(Math.max(0, hi - lo))}" fill="${main ? '#ffe9a8' : '#d8dee6'}"/>`;
    const inn = side === 'left' || side === 'top' ? p + band : p, sg = side === 'left' || side === 'top' ? -1 : 1, d = [[], []];
    const fine = inch ? (u / 8 * T.s > 4 ? 8 : u / 4 * T.s > 4 ? 4 : u / 2 * T.s > 4 ? 2 : 1) : (T.s > 3.4 ? 10 : 5 * T.s > 4 ? 2 : 1);
    const lab = [1, 2, 5, 10, 20].find((k) => k * u * T.s > fs * (units === 'mm' ? 2.5 : 1.9)) || 50, tick1 = u * T.s < 4 ? 5 : 1;
    for (let i = 0; i * u / fine <= L + 0.01; i++) {
      const whole = i % fine === 0, n = i / fine; if (whole ? n % tick1 : tick1 > 1) continue;
      const q = start + dir * i * u / fine * T.s; if (q < lo - 0.5 || q > hi + 0.5) continue;
      const big = whole && n % lab === 0, t = whole ? (big ? 0.42 : n % 5 === 0 ? 0.34 : 0.24) : i % (fine / 2) === 0 ? 0.18 : 0.11, e = inn + sg * band * t;
      d[big ? 1 : 0].push(hz ? `M${f1(q)} ${f1(inn)}V${f1(e)}` : `M${f1(inn)} ${f1(q)}H${f1(e)}`);
      if (big && q > lo + (n ? fs * 0.4 : -1) && q < hi - (n ? fs * 0.4 : -1) && n) { const v = inch ? String(n) : units === 'mm' ? String(n * 10) : String(n), m = inn + sg * band * 0.71; s += txt(hz ? q : m, hz ? m : q, v, f1(units === 'mm' ? fs * 0.86 : fs), '#1a1d22', { w: n % 10 === 0 ? 800 : 600, r: hz ? 0 : units === 'mm' ? -90 : 0 }); }
    }
    s += `<path d="${d[0].join('')}" stroke="#4c5561" stroke-width="1"/><path d="${d[1].join('')}" stroke="#1a1d22" stroke-width="1.7"/>`;
    s += hz ? `<path d="M${f1(lo)} ${f1(inn)}H${f1(hi)}" stroke="#1a1d22"/>` : `<path d="M${f1(inn)} ${f1(lo)}V${f1(hi)}" stroke="#1a1d22"/>`;
    if (main) for (const m of marks) {                                // dónde caen en la regla los puntos de este paso
      const mm = hz ? m.h : m.v; if (mm == null) continue; const q = start + dir * mm * T.s, z = band * 0.34; if (q < lo - 1 || q > hi + 1) continue;
      s += hz ? `<path d="M${f1(q)} ${f1(inn)}l${f1(-z)} ${f1(sg * z * 1.7)}h${f1(2 * z)}Z" fill="${'#00734a'}" stroke="#fff" stroke-width="1.5"/>` : `<path d="M${f1(inn)} ${f1(q)}l${f1(sg * z * 1.7)} ${f1(-z)}v${f1(2 * z)}Z" fill="#00734a" stroke="#fff" stroke-width="1.5"/>`;
    }
  };
  ['top', 'bottom', 'left', 'right'].forEach(one);
  // la esquina de donde se mide: un «0» que no se confunde
  const cx = c.h === 'left' ? x0 : x1, cy = c.v === 'top' ? y0 : y1, sx = c.h === 'left' ? 1 : -1, sy = c.v === 'top' ? 1 : -1, z = band * 0.62;
  if (cx >= V.x - 1 && cx <= V.x + V.w + 1 && cy >= V.y - 1 && cy <= V.y + V.h + 1) {
    const r = band * 0.75;
    s += `<path d="M${f1(cx)} ${f1(cy)}h${f1(sx * r)}A${f1(r)} ${f1(r)} 0 0 ${sx * sy > 0 ? 1 : 0} ${f1(cx)} ${f1(cy + sy * r)}Z" fill="${I.dim}" opacity=".9"/><circle cx="${f1(cx - sx * band / 2)}" cy="${f1(cy - sy * band / 2)}" r="${f1(z)}" fill="#00734a" stroke="#fff" stroke-width="2"/>${txt(cx - sx * band / 2, cy - sy * band / 2, '0', f1(band * 0.7), '#fff', { w: 800 })}`;
  }
  return s;
}

// ------------------------------------------------------------------ cotas: de los dos bordes de la esquina hasta el punto
function arrow(x, y, dx, dy, z, c) { return `<path d="M${f1(x)} ${f1(y)}L${f1(x - dx * z - dy * z * 0.5)} ${f1(y - dy * z + dx * z * 0.5)}L${f1(x - dx * z + dy * z * 0.5)} ${f1(y - dy * z - dx * z * 0.5)}Z" fill="${c}"/>`; }
export function dims(T, corner, pts, { units, board, size = 17, V, avoid = [] }) {
  const I = inkOf(board), A = T.P(0, 0), B = T.P(T.w, T.h), c = cornerSides(T, corner);
  const ex = c.h === 'left' ? Math.min(A[0], B[0]) : Math.max(A[0], B[0]), ey = c.v === 'top' ? Math.min(A[1], B[1]) : Math.max(A[1], B[1]);
  let lines = '', tags = ''; const used = avoid.map((u) => [u[0], u[1], u[2] * 2, u[2] * 2]), seenH = new Set(), seenV = new Set();
  const free = (x, y, w, h) => !used.some((r) => Math.abs(r[0] - x) < (r[2] + w) / 2 && Math.abs(r[1] - y) < (r[3] + h) / 2);
  const place = (a, b, s) => {                                       // pastilla sobre la cota, sin pisar otra ni salirse
    const w = pillW(s, size) + 6, h = size * 1.5 + 4;
    for (const t of [0.5, 0.38, 0.62, 0.28, 0.72, 0.18, 0.82]) { const x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t, X = Math.max(ax0 + w / 2, Math.min(ax1 - w / 2, x)), Y = Math.max(ay0 + h / 2, Math.min(ay1 - h / 2, y)); if (free(X, Y, w, h)) { used.push([X, Y, w, h]); return [X, Y]; } }
    return null;                                                      // (sin sitio: el número ya está en grande al lado)
  };
  for (const p of pts) { const [X, Y] = T.P(p.x, p.y); used.push([X, Y, size * 1.6, size * 1.6]); }
  const ax0 = Math.max(V.x, Math.min(A[0], B[0])), ax1 = Math.min(V.x + V.w, Math.max(A[0], B[0])), ay0 = Math.max(V.y, Math.min(A[1], B[1])), ay1 = Math.min(V.y + V.h, Math.max(A[1], B[1]));
  for (const p of pts) {
    const [X, Y] = T.P(p.x, p.y), m = measure(T, corner, p);
    const who = pts.length > 1 ? `${p.id}: ` : '';               // (dos puntos a la vez: cada medida dice de quién es)
    const go = (a, b, mm, dx, dy) => { const L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (L < 3) return; const z = Math.min(size * 0.6, L / 3); lines += `<path d="M${pt(a)}L${pt(b)}" stroke="${I.halo}" stroke-width="5" opacity=".7"/><path d="M${pt(a)}L${pt(b)}" stroke="${I.dim}" stroke-width="2.4"/>${arrow(b[0], b[1], dx, dy, z, I.dim)}${arrow(a[0], a[1], -dx, -dy, z, I.dim)}`; const q = place(a, b, who + len(mm, units)); if (q) tags += pill(q[0], q[1], who + len(mm, units), size, I.dim, I.dimInk, { st: I.halo }); };
    const kh = `${Math.round(m.h.mm * 2)}`, kv = `${Math.round(m.v.mm * 2)}`;
    // (dos puntos en la misma vertical comparten la medida horizontal, y al revés: basta con una línea fina que lo enseñe)
    if (!seenH.has(kh)) go([ex, Y], [X, Y], m.h.mm, X >= ex ? 1 : -1, 0); else lines += `<path d="M${pt([ex, Y])}L${pt([X, Y])}" stroke="${I.dim}" stroke-width="1.4" stroke-dasharray="4 5"/>`;
    if (!seenV.has(kv)) go([X, ey], [X, Y], m.v.mm, 0, Y >= ey ? 1 : -1); else lines += `<path d="M${pt([X, ey])}L${pt([X, Y])}" stroke="${I.dim}" stroke-width="1.4" stroke-dasharray="4 5"/>`;
    seenH.add(kh); seenV.add(kv);
  }
  return { lines, tags };
}

// ------------------------------------------------------------------ puntos con su letra (la letra se pone hacia fuera de la pieza y sin pisar a las demás)
export function points(T, pts, { board, center, now = new Set(), cur = null, size = 15, avoid = [], box = null, quiet = false, taken = null, bare = false, share = null }) {      // share: [x, y, radio] de lo ya escrito por otras piezas; aquí se apunta también lo de ésta
  const I = inkOf(board), used = share || avoid.slice(), C = center ? T.P(center[0], center[1]) : null; let s = '';
  const all = pts.map((p) => ({ p, X: T.P(p.x, p.y), on: now.has(p.id) })).sort((a, b) => b.on - a.on);
  if (!share) for (const q of all) used.push([q.X[0], q.X[1], 9]);
  for (const { p, X, on } of all) {
    const z = on ? size * 1.25 : size * 0.8, r = on ? 7 : 3.4;
    let a0 = C && Math.hypot(X[0] - C[0], X[1] - C[1]) > 2 ? Math.atan2(X[1] - C[1], X[0] - C[0]) : -Math.PI / 4, best = null;
    for (const da of [0, 0.6, -0.6, 1.2, -1.2, 1.9, -1.9, 2.6, -2.6, Math.PI]) for (const R of [z * 1.25, z * 1.9, z * 2.8]) {
      const x = X[0] + Math.cos(a0 + da) * R, y = X[1] + Math.sin(a0 + da) * R, hit = 1.6 * used.reduce((n, u) => n + Math.max(0, u[2] + z * 0.75 - Math.hypot(u[0] - x, u[1] - y)), 0) + Math.abs(da) + (R > z * 2 ? 5 : R > z * 1.5 ? 1 : 0) + (box ? 2 * Math.max(0, box.x + z * 0.8 - x, x - box.x - box.w + z * 0.8, box.y + z * 0.8 - y, y - box.y - box.h + z * 0.8) : 0);
      if (!best || hit < best.hit) best = { x, y, hit };
    }
    if (bare && on) { s += `<circle cx="${f1(X[0])}" cy="${f1(X[1])}" r="9" fill="none" stroke="${I.dim}" stroke-width="3"/><circle cx="${f1(X[0])}" cy="${f1(X[1])}" r="4" fill="${I.ink}"/>`; continue; }   // (las letras ya están en la lupa)
    if (!on && (quiet || best.hit > z * 0.9)) { s += `<circle cx="${f1(X[0])}" cy="${f1(X[1])}" r="${r}" fill="${I.ink}"/>`; continue; }
    used.push([best.x, best.y, z * 0.75]); if (taken && on) taken.push([best.x, best.y, z * 0.85]);
    if (on && Math.hypot(best.x - X[0], best.y - X[1]) > z * 2) s += `<path d="M${pt(X)}L${pt([best.x, best.y])}" stroke="${I.ink}" stroke-width="2"/>`;
    if (on) s += `<circle cx="${f1(X[0])}" cy="${f1(X[1])}" r="${r + 5}" fill="none" stroke="${I.dim}" stroke-width="3"${p.id === cur ? ' class="tr-pulse"' : ''}/><circle cx="${f1(X[0])}" cy="${f1(X[1])}" r="${r}" fill="${I.ink}" stroke="${I.halo}" stroke-width="2"/><circle cx="${f1(best.x)}" cy="${f1(best.y)}" r="${f1(z * 0.82)}" fill="${I.ink}" stroke="${I.halo}" stroke-width="2"/>${txt(best.x, best.y, p.id, f1(z * (String(p.id).length > 1 ? 0.82 : 1.05)), I.halo, { w: 800 })}`;
    else s += `<circle cx="${f1(X[0])}" cy="${f1(X[1])}" r="${r}" fill="${I.ink}"/>${txt(best.x, best.y, p.id, f1(z), I.ink, { halo: I.halo, w: 700 })}`;
  }
  return s;
}

// distancia entre dos puntos (comprobación o largo de la raya): cota paralela con su número
export function span(T, a, b, text, { board, size = 16, type = null, off = 0, box = null, used = null }) {
  const I = inkOf(board), A = T.P(a.x, a.y), B = T.P(b.x, b.y), L = Math.hypot(B[0] - A[0], B[1] - A[1]) || 1, n = [-(B[1] - A[1]) / L * off, (B[0] - A[0]) / L * off];
  const c = type ? colorOf(type, board) : board === 'black' ? '#ffd84d' : '#8a5a00', fg = board === 'black' ? '#141517' : '#fff';
  const P = [A[0] + n[0], A[1] + n[1]], Q = [B[0] + n[0], B[1] + n[1]];
  const w = pillW(text, size) / 2 + 3, h = size * 0.75 + 3, line = type ? '' : `<path d="M${pt(P)}L${pt(Q)}" stroke="${I.halo}" stroke-width="6" opacity=".7"/><path d="M${pt(P)}L${pt(Q)}" stroke="${c}" stroke-width="3" stroke-dasharray="2 5" stroke-linecap="round"/>`;
  if (used) {                                                        // (used: [x, y, medio ancho, medio alto] de lo ya escrito) sobre la línea, y si no cabe, al lado; si tampoco, el número está en grande en el texto
    const nx = -(Q[1] - P[1]) / L, ny = (Q[0] - P[0]) / L, d = Math.abs(nx) * w + Math.abs(ny) * h + 5;
    for (const o of [0, d, -d, d * 1.7, -d * 1.7]) for (const t of [0.5, 0.38, 0.62, 0.26, 0.74, 0.16, 0.84]) {
      const x = P[0] + (Q[0] - P[0]) * t + nx * o, y = P[1] + (Q[1] - P[1]) * t + ny * o;
      if (box && (x - w < box.x || x + w > box.x + box.w || y - h < box.y || y + h > box.y + box.h) || used.some((u) => Math.abs(u[0] - x) < u[2] + w && Math.abs(u[1] - y) < u[3] + h)) continue;
      used.push([x, y, w, h]); return line + pill(x, y, text, size, c, fg, { st: I.halo });
    }
    return line;
  }
  const mid = (i, lo, hi) => { const v = (P[i] + Q[i]) / 2; return box && hi > lo ? Math.max(lo, Math.min(hi, v)) : v; }, mx = mid(0, box && box.x + w, box && box.x + box.w - w), my = mid(1, box && box.y + h, box && box.y + box.h - h);
  return `${line}${pill(mx, my, text, size, c, fg, { st: I.halo })}`;
}
export { txt, pill, poly, pt, f1 };
