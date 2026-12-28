// Taller de aviones RC — cápsula (góndola) de batería del ala volante: formas, cortes y dibujo. Mismas cuentas que mech3d/aircraft_pod.py.
// Sin pod.shape la curva es la de siempre. Los botones del HTML de abajo los escucha fwpanels.js.
import { podZb } from './tailless.js?v=2';

// Lo que necesita el HTML del panel (esc, fmt, ic, tip) lo pone fwpanels.js: este archivo también se carga sin página (pruebas, trabajador).
let U = null;
export const podUi = (u) => { U = u; };

const num = (v, d = 0) => (Number.isFinite(+v) && v !== null && v !== '' ? +v : d), clamp = (v, a, b) => Math.min(b, Math.max(a, v));
// largo del morro, largo de la cola (fracción del largo) · ancho de cada punta (fracción del ancho)
export const POD_SHAPES = { drop: [0.35, 0.65, 0.06, 0.08], canopy: [0.30, 0.55, 0.15, 0.10], flat: [0.20, 0.25, 0.60, 0.60] };
const TOP_AT = 0.35, TIP_MM = 8, LIP = 8, SAG = 0.08;

/* pod con los campos de la forma completos y dentro de sus límites (extra de aircraft_pod.py); null = la de siempre */
export function podForm(p) {
  const S = p && typeof p.shape === 'string' && Object.hasOwn(POD_SHAPES, p.shape) ? POD_SHAPES[p.shape] : null; if (!S) return null;
  const nose = clamp(num(p.nose, S[0]), 0.15, 0.5);
  return { shape: p.shape, nose, tail: Math.min(clamp(num(p.tail, S[1]), 0.2, 0.65), 1 - nose), nose_k: clamp(num(p.nose_k, S[2]), 0.06, 0.9), tail_k: clamp(num(p.tail_k, S[3]), 0.06, 0.9) };
}
function curve(f, u, n, t) {
  const a = f.nose_k, b = f.tail_k, flat = f.shape === 'flat';
  if (u < n) { const q = u / n; return a + (1 - a) * (flat ? Math.sin(Math.PI / 2 * q) : Math.sqrt(Math.max(0, 1 - (1 - q) ** 2))); }
  if (u <= 1 - t) return 1;
  const q = (u - 1 + t) / t; return flat ? b + (1 - b) * Math.cos(Math.PI / 2 * q) : 1 - (1 - b) * (1 - Math.cos(Math.PI * q)) / 2;
}
// ancho relativo (0–1) en u = fracción del largo. podK(u) a secas = la forma de siempre
export function podK(u, p = null) {
  u = clamp(u, 0, 1); const f = podForm(p);
  if (f) return Math.max(curve(f, u, f.nose, f.tail), Math.min(1, TIP_MM / num(p.width, 60)));
  if (u < 0.25) return 0.3 + 0.7 * Math.sin(Math.PI / 2 * u / 0.25);
  return u <= 0.75 ? 1 : 1 - 0.5 * (u - 0.75) / 0.25;
}
// alto relativo: como el ancho, salvo la cabina, que sube hasta TOP_AT y cae desde ahí
export function podKh(u, p = null) {
  const f = podForm(p); if (!f || f.shape !== 'canopy') return podK(u, p);
  return Math.max(curve(f, clamp(u, 0, 1), TOP_AT, 1 - TOP_AT), Math.min(1, 0.5 * TIP_MM / num(p.height, 38)));
}
const kinks = (p) => { const f = podForm(p); return f ? [...new Set([f.nose, +(1 - f.tail).toFixed(6), ...(f.shape === 'canopy' ? [TOP_AT] : [])])].sort((a, b) => a - b) : [0.25, 0.75]; };
let memo = { key: null, xs: null };
/* X de las secciones: las justas para que la faceta no se separe más de SAG de la curva (stations de aircraft_pod.py) */
function stations(p) {
  const x0 = num(p.x), L = num(p.length), key = JSON.stringify(p); if (memo.key === key) return memo.xs;
  const K = kinks(p), X = [...new Set([...Array.from({ length: Math.ceil(L / 0.5) }, (_, i) => i * 0.5), L, ...K.map((u) => u * L)])].sort((a, b) => a - b), N = X.length;
  const Q = [X.map((x) => podK(x / L, p) * num(p.width) / 2), X.map((x) => podKh(x / L, p) * num(p.height))], near = (v) => { let b = 0; X.forEach((x, i) => { if (Math.abs(x - v) < Math.abs(X[b] - v)) b = i; }); return b; }, must = [...K.map((u) => near(u * L)), N - 1];
  const bad = (i, e) => Q.some((q) => { for (let m = i + 1; m < e; m++) if (Math.abs(q[m] - q[i] - (q[e] - q[i]) * (X[m] - X[i]) / (X[e] - X[i])) > SAG) return true; return false; });
  const out = [0]; for (let i = 0; i < N - 1;) { const end = must.find((m) => m > i); let j = i + 1; while (j < end && !bad(i, j + 1)) j++; i = j; out.push(i); }
  memo = { key, xs: out.map((i) => x0 + X[i]) }; return memo.xs;
}
export const podCuts = (d) => { const p = d.pod || {}, a = num(p.x) + 10, b = num(p.x) + num(p.length) - 10, out = []; for (const v of ((d.cuts && d.cuts.pod) || []).map(Number).filter((q) => q >= a && q <= b).sort((q, r) => q - r)) if (!out.length || v - out[out.length - 1] >= 10) out.push(v); return out; };

/* piezas de la vista previa. H = {newBuf(), finish(pc, buf, axes, extra, ex), rho} (fwgeom.js) */
export function podPieces(d, getAf, H) {
  const p = d.pod; if (!(p && p.on && num(p.length) > 10 && num(p.width) > 4 && num(p.height) > 2)) return;
  const px = num(p.x), L = num(p.length), W = num(p.width), Hh = num(p.height), e = 2 / (2 + 8 * (1 - clamp(num(p.round, 0.7), 0, 1))), wall = num(p.wall, 1), zb = podZb(d, getAf), NP = podForm(p) ? 36 : 28;
  const ring = (X, off = 0) => {
    const u = (X - px) / L, a = Math.max(podK(u, p) * W / 2 - off, 0.4), h = Math.max(podKh(u, p) * Hh - 2 * off, 0.4), out = [];
    for (let i = 0; i <= NP; i++) { const f = Math.PI * i / NP, c = Math.cos(f), s = Math.sin(f); out.push([X, a * Math.sign(c) * Math.abs(c) ** e, zb + off + h * Math.abs(s) ** e]); }
    for (let i = 1; i < 8; i++) out.push([X, -a + 2 * a * i / 8, zb + off]);
    out.push(out[0].slice()); return out;
  };
  const plain = (a, b) => { const k = [a, b, px + 0.25 * L, px + 0.75 * L].filter((v) => v >= a && v <= b).sort((q, r) => q - r), xs = []; for (let i = 0; i < k.length - 1; i++) { const m = Math.max(1, Math.ceil((k[i + 1] - k[i]) / 6)); for (let j = 0; j < m; j++) xs.push(k[i] + (k[i + 1] - k[i]) * j / m); } return [...xs, b]; };      // la de siempre: una cada 6 mm
  const mid = (r) => [0, 1, 2].map((k) => r.reduce((s, q) => s + q[k] / r.length, 0)), solid = (buf, R) => { buf.grid(R); buf.fan(mid(R[0]), R[0]); buf.fan(mid(R[R.length - 1]), R[R.length - 1]); };
  const B = [px, ...podCuts(d), px + L], n = B.length - 1, st = stations(p), clear = num((d.print || {}).clear, 0.2);
  for (let s = 0; s < n; s++) {
    const a = B[s], b = B[s + 1], buf = H.newBuf(); solid(buf, (podForm(p) ? [a, ...st.filter((x) => x > a + 0.15 && x < b - 0.15), b] : plain(a, b)).map((x) => ring(x)));
    if (s < n - 1) solid(buf, [b, b + Math.min(LIP, 0.5 * (B[s + 2] - b))].map((x) => ring(x, wall + clear)));      // labio que entra en el trozo de detrás
    const pc = { id: n > 1 ? `pod_${s + 1}` : 'pod', name: n > 1 ? `Cápsula de batería ${s + 1}${s === 0 ? ' (delante)' : s === n - 1 ? ' (detrás)' : ''}` : 'Cápsula de batería', group: 'pod', kind: 'pod', side: 0, seg: [a, b], index: s, count: n };
    H.finish(pc, buf, s ? [0, 2] : 2, 0, [30 * s, 0, 40]);
    pc.mass_g = pc.area * wall * H.rho * 0.75;                     // ≈ la parte de dentro del ala se quita (bahía)
  }
}

/* mm seguidos donde cabe la batería a lo ancho y a lo alto (bat_room de aircraft_pod.py) */
export function podBatRoom(d) {
  const p = d.pod, m = d.mass || {}, bw = Math.sqrt(1.35 * num(m.battery_g, 150) / (0.002 * Math.max(num(m.battery_len, 70), 5))), N = 400; let best = 0, run = 0;
  for (let i = 0; i < N; i++) { const u = (i + 0.5) / N, ok = podK(u, p) * num(p.width) - 2 * num(p.wall, 1) >= bw + 4 && podKh(u, p) * num(p.height) - num(p.wall, 1) >= bw / 1.35 + 1; run = ok ? run + num(p.length) / N : 0; best = Math.max(best, run); }
  return best;
}

// ------------------------------------------------------------------ dónde cortarla
/* ¿cabe un rectángulo a × b en la cama, recto o girado? */
export function fitsFlat(a, b, bed, diag = true) {
  for (let q = 0; q < 180; q += diag ? 1 : 90) { const t = q * Math.PI / 180, c = Math.abs(Math.cos(t)), s = Math.abs(Math.sin(t)); if (a * c + b * s <= +bed[0] + 1e-6 && a * s + b * c <= +bed[1] + 1e-6) return true; }
  return false;
}
/* «Cortar solo»: parte la cápsula si tumbada sobre su fondo no cabe. Escribe design.cuts.pod (X del avión) y lo devuelve. */
export function podAutoCuts(d) {
  const p = d.pod; if (!d.cuts) d.cuts = {};
  if (!p || !p.on || d.type !== 'flying_wing') return d.cuts.pod || (d.cuts.pod = []);
  const bed = (d.print && d.print.bed) || [220, 220, 250], L = num(p.length), W = num(p.width), ok = (l) => fitsFlat(l, W, bed, (d.print || {}).fit_diagonal !== false); let n = 1;
  if (!ok(L) && ok(20)) for (n = 2; n < 12 && !ok(L / n + LIP); n++);
  return (d.cuts.pod = Array.from({ length: n - 1 }, (_, k) => Math.round(10 * (num(p.x) + L * (k + 1) / n)) / 10));
}
/* Fila «Cápsula» de «Dónde cortar». Se guarda la X del avión y se enseñan los mm desde su morro (campo virtual cuts.pod.@i, fwpanels.js). */
export function podCutRow(d) {
  const p = d.pod; if (!U || d.type !== 'flying_wing' || !p || !p.on) return '';
  const { fmt, ic, tip } = U, cs = podCuts(d), L = num(p.length), B = [0, ...cs.map((c) => c - num(p.x)), L], parts = B.slice(1).map((b, i) => fmt(b - B[i])).join(' + ');
  return `<div class="cutk"><div class="ch"><b class="u-lab"${tip(`Largos: ${parts} mm`)}>Cápsula</b><span class="muted">${cs.length + 1} ${cs.length ? 'trozos' : 'trozo'}</span>
      <button type="button" class="u-ib" data-act="pod-cut-add"${tip('En el trozo más largo', { n: 'Añadir un corte' })}>${ic('nuevo', 's')}</button></div>
      ${cs.map((c, i) => { const v = Math.round(10 * (c - num(p.x))) / 10, m = `min="10" max="${Math.round(L - 10)}" step="1" value="${v}" data-k="1"`; return `<div class="crow fld" style="margin:0" data-p="cuts.pod.@${i}"><input type="number" class="num" ${m} aria-label="Corte ${i + 1} de la cápsula, en milímetros desde su morro"><input type="range" class="rng" ${m} style="display:none" tabindex="-1" aria-hidden="true"><i>mm de su morro</i>
      <button type="button" class="u-ib" data-act="pod-cut-del" data-i="${i}"${tip('', { n: 'Quitar este corte' })}>${ic('cerrar', 's')}</button></div>`; }).join('')}</div>`;
}
/* corte i a v mm del morro de la cápsula, sin pasar por encima de sus vecinos */
export function setPodCut(d, i, v) {
  const p = d.pod, cs = podCuts(d); if (!(i in cs)) return;
  const x = num(p.x), lo = i ? cs[i - 1] + 10 : x + 10, hi = i < cs.length - 1 ? cs[i + 1] - 10 : x + num(p.length) - 10; cs[i] = Math.round(10 * clamp(x + v, lo, Math.max(lo, hi))) / 10; d.cuts.pod = cs;
}
/* botones del panel (fwAct de fwpanels.js): true si cambió algo */
export function podAct(act, t, d) {
  const p = d.pod;
  if (act === 'pod-shape') { for (const k of ['shape', 'nose', 'tail', 'nose_k', 'tail_k']) delete p[k]; const S = POD_SHAPES[t.dataset.v]; if (S) { Object.assign(p, { shape: t.dataset.v, nose: S[0], tail: S[1], nose_k: S[2], tail_k: S[3] }); if (p.shape === 'flat') p.round = 0.3; } return true; }
  if (!d.cuts) d.cuts = {};
  const cs = podCuts(d);
  if (act === 'pod-cut-add') { const B = [num(p.x), ...cs, num(p.x) + num(p.length)]; let k = 0; for (let i = 1; i < B.length - 1; i++) if (B[i + 1] - B[i] > B[k + 1] - B[k]) k = i; if (B[k + 1] - B[k] < 24 || cs.length > 10) return false; d.cuts.pod = [...cs, Math.round((B[k] + B[k + 1]) / 2)].sort((a, b) => a - b); return true; }
  if (act === 'pod-cut-del') { cs.splice(+t.dataset.i, 1); d.cuts.pod = cs; return true; }
  return false;
}

// ------------------------------------------------------------------ elegir la forma
const icon = (p) => { const X = Array.from({ length: 41 }, (_, i) => i / 40), up = X.map((u) => `${(4 + 80 * u).toFixed(1)} ${(34 - 26 * podKh(u, p)).toFixed(1)}`); return `<svg viewBox="0 0 88 40" aria-hidden="true"><path d="M4 34 L${up.join(' L')} L84 34 Z" fill="var(--sil-dark,#9fb2c6)"/></svg>`; };
export function podShapeHtml(d) {
  const { esc, fmt, ic, tip } = U, p = d.pod, now = (podForm(p) || {}).shape || '', L = [['', 'Normal', 'Morro redondo y cola recta'], ['drop', 'Gota', 'Punta fina delante y cola larga: la que menos frena sobre el papel'], ['canopy', 'Cabina', 'Alta delante y cayendo hacia la cola, como la de un planeador'], ['flat', 'Plana', 'Una caja con las esquinas suaves: la que más sitio deja']];
  const room = now ? podBatRoom(d) : 0, need = num((d.mass || {}).battery_len, 70);
  return `<div class="fld"><div class="fl"><label>Forma</label></div><div class="u-cuatro" role="group" aria-label="Forma de la cápsula">${L.map(([v, t, h]) => `<button type="button" class="u-tc" data-act="pod-shape" data-v="${v}" aria-pressed="${v === now}"${tip(h)}><span class="si">${icon({ width: 60, height: 38, ...(v ? { shape: v } : {}) })}</span><span>${esc(t)}</span></button>`).join('')}</div></div>${now && room < need - 0.5 ? `<div class="u-av">${ic('aviso')}<div>Con esta forma, la batería tiene ${fmt(room)} mm de sitio y mide ${fmt(need)}: haz la cápsula más larga, más ancha o más alta.</div></div>` : ''}`;
}
