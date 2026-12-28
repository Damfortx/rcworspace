// Abre el modelo 3D de la persona (STL, OBJ, 3MF) sin que salga de su navegador. Es un Worker sin red (su CSP está en app/public.py) y lo maneja importmesh.js.
// El archivo no es de fiar: nada de lo que dice de sí mismo reserva memoria, todo se lee a trozos y todo tiene tope. Para parar, se mata el Worker.
//   → {id, op:'read', files, caps} · {id, op:'measure', hint}
//   ← {hello:1} · {id, step, done} · {id, ok:true, tris, unit, pos, M, note} · {id, ok:false, code}
// Justo antes de medir manda un aviso con la guía ya hecha ({id, step:'measure', early}): si la medida se eterniza, la guía no se pierde.
import * as Measure from './importmeasure.js';

export class Bad extends Error { constructor(code) { super(code); this.code = code; } }
const fail = (code) => { throw new Bad(code); };
const WINDOW = 1 << 20, LONG = 1 << 16, FAR = 1e7, SIDES = 4096;         // trozo de trabajo · línea o etiqueta más larga que se lee · coordenada máxima · lados de una cara
const TO_MM = { mm: 1, cm: 10, m: 1000, in: 25.4 };

/* un respiro entre tandas largas: así, al cancelar, el navegador suelta el Worker en el acto (en mitad de un bucle tarda unos 2 s) */
let lap = 0; const breath = async () => { if (performance.now() - lap > 40) { await new Promise((ok) => setTimeout(ok)); lap = performance.now(); } };

/* ------------------------------------------------------------------ números y listas */
const P10 = Array.from({ length: 330 }, (_, i) => +('1e' + i)), isNum = (c) => (c >= 48 && c <= 57) || c === 45 || c === 43 || c === 46;
/* número escrito en b[s, e); NaN si no lo es. Vale la coma decimal de algunos programas */
function num(b, s, e) {
  let c = b[s], neg = false, m = 0, d = 0, x = 0, any = false;
  if (c === 45 || c === 43) { neg = c === 45; s++; }
  for (; s < e && (c = b[s]) >= 48 && c <= 57; s++) { any = true; if (d < 17) { m = m * 10 + c - 48; if (m) d++; } else x++; }
  if (s < e && (c === 46 || c === 44)) for (s++; s < e && (c = b[s]) >= 48 && c <= 57; s++) { any = true; if (d < 17) { m = m * 10 + c - 48; x--; if (m) d++; } }
  if (!any) return NaN;
  if (s < e) {
    if (c !== 101 && c !== 69) return NaN;
    let en = false, v = 0; s++; if (b[s] === 45 || b[s] === 43) en = b[s++] === 45; if (s >= e) return NaN;
    for (; s < e; s++) { c = b[s] - 48; if (!(c >= 0 && c <= 9)) return NaN; if (v < 9999) v = v * 10 + c; }
    x += en ? -v : v;
  }
  if (x) m = x > 0 ? (x < 330 ? m * P10[x] : m ? Infinity : 0) : x > -330 ? m / P10[-x] : 0;
  return neg ? -m : m;
}
/* lista que crece por bloques: nunca copia lo que ya tiene */
class Big {
  constructor(T) { this.T = T; this.ch = []; this.n = 0; this.k = 1 << 18; }
  push(v) { if (this.k === 1 << 18) { this.ch.push(this.last = new this.T(1 << 18)); this.k = 0; } this.last[this.k++] = v; this.n++; }
  at(i) { return this.ch[i >> 18][i & 262143]; }
}
/* los triángulos buenos, a 9 números cada uno */
export class Soup {
  constructor(max) { this.max = max; this.n = 0; this.bad = 0; this.area = 0; this.f = 1; this.ch = []; this.k = this.cap = 0; this.lo = [Infinity, Infinity, Infinity]; this.hi = [-Infinity, -Infinity, -Infinity]; }
  add(ax, ay, az, bx, by, bz, cx, cy, cz) {
    const f = this.f; if (f !== 1) { ax *= f; ay *= f; az *= f; bx *= f; by *= f; bz *= f; cx *= f; cy *= f; cz *= f; }
    if (!(Math.abs(ax) <= FAR && Math.abs(ay) <= FAR && Math.abs(az) <= FAR && Math.abs(bx) <= FAR && Math.abs(by) <= FAR && Math.abs(bz) <= FAR && Math.abs(cx) <= FAR && Math.abs(cy) <= FAR && Math.abs(cz) <= FAR)) { this.bad++; return; }
    if (ax === bx && bx === cx && ay === by && by === cy && az === bz && bz === cz) return;                               // un punto (relleno de ceros): no se ve, pero estiraría la caja
    if (this.n >= this.max) fail('many');
    if (this.k === this.cap) { this.cap = this.ch.length ? 589824 : 36864; this.ch.push(this.last = new Float32Array(this.cap)); this.k = 0; }
    const o = this.last, k = this.k, lo = this.lo, hi = this.hi; this.k += 9; this.n++;
    o[k] = ax; o[k + 1] = ay; o[k + 2] = az; o[k + 3] = bx; o[k + 4] = by; o[k + 5] = bz; o[k + 6] = cx; o[k + 7] = cy; o[k + 8] = cz;
    for (let i = 0; i < 9; i += 3) { const x = o[k + i], y = o[k + i + 1], z = o[k + i + 2]; if (x < lo[0]) lo[0] = x; if (x > hi[0]) hi[0] = x; if (y < lo[1]) lo[1] = y; if (y > hi[1]) hi[1] = y; if (z < lo[2]) lo[2] = z; if (z > hi[2]) hi[2] = z; }
    bx -= ax; by -= ay; bz -= az; cx -= ax; cy -= ay; cz -= az; const u = by * cz - bz * cy, v = bz * cx - bx * cz, w = bx * cy - by * cx; this.area += Math.sqrt(u * u + v * v + w * w) / 2;
  }
  /* triángulos sueltos lejísimos del modelo (basura al final del archivo, una marca olvidada): con ellos la caja no sirve. Quita los pocos que un hueco enorme separa del resto */
  async tidy() {
    const NB = 2048;
    for (let round = 0, a = 0, still = 0; round < 24 && still < 3; round++, a = (a + 1) % 3) {
      const lo = this.lo[a], w = this.hi[a] - lo, S = Math.max(...this.hi.map((v, i) => v - this.lo[i])); still++; if (!(w > 0)) continue;
      const f = NB / w, on = new Int32Array(NB + 1), n = new Uint32Array(NB), bin = (v) => Math.min(NB - 1, Math.max(0, Math.floor((v - lo) * f))); let k = 0;
      for (const P of this.parts()) for (let q = a; q < P.length; q += 9) { const x = P[q], y = P[q + 3], z = P[q + 6], i = bin(Math.min(x, y, z)); on[i]++; on[bin(Math.max(x, y, z)) + 1]--; n[i]++; if (!(++k & 262143)) await breath(); }
      const G = []; for (let i = 0, c = 0, g = null; i < NB; i++) { c += on[i]; if (c > 0) { if (!g) G.push(g = { i, n: 0 }); g.j = i; g.n += n[i]; } else g = null; }
      const m = G.reduce((x, g) => (g.n > x.n ? g : x)), size = (m.j - m.i + 1) / f, need = Math.max(size, 0.2 * S) * f, few = Math.max(2, 0.005 * this.n); let i0 = m.i, i1 = m.j, out = 0;
      for (let q = G.indexOf(m); q > 0; q--) { if (i0 - G[q - 1].j > need) { const r = G.slice(0, q).reduce((t, g) => t + g.n, 0); if (r <= few) { out += r; break; } } i0 = G[q - 1].i; }
      for (let q = G.indexOf(m); q < G.length - 1; q++) { if (G[q + 1].i - i1 > need) { const r = G.slice(q + 1).reduce((t, g) => t + g.n, 0); if (r <= few && out + r <= few) { out += r; break; } } i1 = G[q + 1].j; }
      if (!out) continue; still = 0;
      const old = this.parts(), L = lo + (i0 - 0.5) / f, H = lo + (i1 + 1.5) / f, bad = this.bad + out; Object.assign(this, new Soup(this.max), { bad });
      for (const P of old) { for (let q = 0; q < P.length; q += 9) { const x = Math.min(P[q + a], P[q + a + 3], P[q + a + 6]), y = Math.max(P[q + a], P[q + a + 3], P[q + a + 6]); if (x >= L && y <= H) this.add(P[q], P[q + 1], P[q + 2], P[q + 3], P[q + 4], P[q + 5], P[q + 6], P[q + 7], P[q + 8]); } await breath(); }
    }
  }
  parts() { return this.ch.map((c, i) => (i === this.ch.length - 1 ? c.subarray(0, this.k) : c)); }
  flat() { const P = this.parts(), o = new Float32Array(this.n * 9); let k = 0; for (const p of P) { o.set(p, k); k += p.length; } return o; }
}

/* ------------------------------------------------------------------ leer a trozos */
async function* slices(file, from = 0, to = file.size, step = 1 << 21) { for (let a = from; a < to; a += step) yield new Uint8Array(await file.slice(a, Math.min(to, a + step)).arrayBuffer()); }
/* parse(b, n, last) mira b[0, n) y dice cuánto ha consumido; lo que sobra vuelve al principio en la vuelta siguiente */
async function pump(chunks, parse, seen) {
  const b = new Uint8Array(WINDOW); let n = 0;
  for await (const c of chunks) {
    for (let k = 0; k < c.length;) {
      const t = Math.min(c.length - k, WINDOW - n); b.set(k || t < c.length ? c.subarray(k, k + t) : c, n); n += t; k += t;
      if (n === WINDOW) { const u = parse(b, n, false); if (!u) fail('broken'); b.copyWithin(0, u, n); n -= u; }
    }
    if (seen) seen(c.length);
  }
  parse(b, n, true);
}

/* ------------------------------------------------------------------ STL */
const isWord = (b, s, e, w) => { if (e - s !== w.length) return false; for (let i = 0; i < w.length; i++) if ((b[s + i] | 32) !== w.charCodeAt(i)) return false; return true; };
const latin = (b, s = 0, e = b.length) => { let t = ''; for (let i = s; i < e; i++) t += String.fromCharCode(b[i]); return t; };
/* algunos programas apuntan la unidad en la cabecera o en un comentario */
function unitIn(t) { const m = /\bunits?\b[^a-z0-9]{1,8}(millimet|mm\b|centimet|cm\b|inch|in\b|met(?:er|re)|m\b)/i.exec(t.slice(0, 300)); if (!m) return null; const u = m[1].toLowerCase(); return u[0] === 'i' ? 'in' : u[0] === 'c' ? 'cm' : u === 'mm' || u.startsWith('milli') ? 'mm' : 'm'; }

async function stl(file, head, T, info, seen) {
  const n = Math.floor((file.size - 84) / 50), said = head.length >= 84 ? new DataView(head.buffer, head.byteOffset).getUint32(80, true) : -1, exact = said >= 0 && file.size === 84 + 50 * said;
  if (exact || head.subarray(0, 4096).includes(0)) {                     // binario: si las cuentas cuadran, da igual que empiece por «solid»
    if (file.size < 84) fail('broken');
    if (n < 1) { if (file.size > 84) info.cut = true; return; }
    if (T.n + n > T.max) fail('many');
    if (!exact && !(said > 0 && said <= n)) info.cut = true;              // (lo que sobra al final no es un corte)
    info.unit = unitIn(latin(head, 0, 80));
    for await (const c of slices(file, 84, 84 + 50 * n, 50 * 40000)) {
      const D = new DataView(c.buffer, c.byteOffset, c.length);
      for (let o = 12; o + 36 <= c.length; o += 50) T.add(D.getFloat32(o, true), D.getFloat32(o + 4, true), D.getFloat32(o + 8, true), D.getFloat32(o + 12, true), D.getFloat32(o + 16, true), D.getFloat32(o + 20, true), D.getFloat32(o + 24, true), D.getFloat32(o + 28, true), D.getFloat32(o + 32, true));
      seen(c.length);
    }
    return;
  }
  info.unit = unitIn(latin(head, 0, Math.min(300, head.length)));
  const v = new Float64Array(9); let k = 0, need = 0, name = false, drop = false, any = false, end = false;
  await pump(slices(file), (b, m, last) => {
    let i = 0;
    for (;;) {
      if (drop) { while (i < m && b[i] > 32) i++; if (i === m) return m; drop = false; }
      while (i < m && b[i] <= 32) i++;
      let e = i; while (e < m && b[e] > 32) e++;
      if (e === m && !last) { if (m - i > LONG) { drop = true; if (need) { v[k++] = NaN; need--; } return m; } return i; }
      if (e === i) return m;
      const c = b[i] | 32;
      if (need) { v[k++] = num(b, i, e); if (!--need && k === 9) { T.add(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8]); k = 0; } } else if (c === 102 && isWord(b, i, e, 'facet')) { name = false; any = true; end = false; k = 0; }
      else if (name) { /* el nombre de la pieza puede decir cualquier cosa */ } else if (c === 118 && isWord(b, i, e, 'vertex')) { need = 3; } else if (c === 111 && isWord(b, i, e, 'outer')) k = 0;
      else if (c === 115 && isWord(b, i, e, 'solid')) name = true; else if (c === 101 && isWord(b, i, e, 'endsolid')) name = end = true;
      i = e;
    }
  }, seen);
  if (!any) fail(/^\s*solid\b/i.test(latin(head, 0, Math.min(64, head.length))) ? 'empty' : 'broken');
  if (!end) info.cut = true;
}

/* ------------------------------------------------------------------ OBJ */
/* cara de n lados → triángulos. En abanico si es convexa; si no, cortando orejas: el contorno de una costilla o de una plancha en abanico taparía lo que no es. P: x, y, z de cada punto */
const EAR = { left: 0 };                                                 // comprobaciones que quedan en todo el archivo: pasadas, abanico
function polygon(P, n, out) {
  const fan = () => { for (let k = 2; k < n; k++) out(0, k - 1, k); }; if (n < 4) { fan(); return; }
  let nx = 0, ny = 0, nz = 0; for (let i = 0, j = n - 1; i < n; j = i++) { const a = 3 * j, b = 3 * i; nx += (P[a + 1] - P[b + 1]) * (P[a + 2] + P[b + 2]); ny += (P[a + 2] - P[b + 2]) * (P[a] + P[b]); nz += (P[a] - P[b]) * (P[a + 1] + P[b + 1]); }
  const X = Math.abs(nx), Y = Math.abs(ny), Z = Math.abs(nz), u = Z >= X && Z >= Y ? 0 : X >= Y ? 1 : 2, v = (u + 1) % 3, s = (u === 0 ? nz : u === 1 ? nx : ny) < 0 ? -1 : 1, turn = (a, b, c) => s * ((P[3 * b + u] - P[3 * a + u]) * (P[3 * c + v] - P[3 * a + v]) - (P[3 * b + v] - P[3 * a + v]) * (P[3 * c + u] - P[3 * a + u]));
  let bent = false; for (let i = 0; i < n && !bent; i++) bent = turn(i, (i + 1) % n, (i + 2) % n) < 0; if (!bent || !(X + Y + Z > 0)) { fan(); return; }
  const next = Array.from({ length: n }, (_, i) => (i + 1) % n), prev = Array.from({ length: n }, (_, i) => (i + n - 1) % n), same = (a, b) => P[3 * a + u] === P[3 * b + u] && P[3 * a + v] === P[3 * b + v]; let left = n, i = 0, idle = 0;
  while (left > 3) {
    const a = prev[i], c = next[i], t = turn(a, i, c); let ear = t >= 0;
    if (t > 0 && EAR.left > 0) for (let q = next[c]; q !== a; q = next[q]) { EAR.left--; if (turn(a, i, q) >= 0 && turn(i, c, q) >= 0 && turn(c, a, q) >= 0 && !same(q, a) && !same(q, i) && !same(q, c)) { ear = false; break; } }
    if (ear || idle > left) { if (t !== 0) out(a, i, c); next[a] = c; prev[c] = a; left--; idle = 0; i = a; } else { idle++; i = c; }
  }
  out(prev[i], i, next[i]);
}
async function obj(file, T, info, seen) {
  const V = new Big(Float32Array), F = new Float64Array(SIDES), C = new Float64Array(3 * SIDES), cap = 9 * T.max; EAR.left = 4e7; let skip = false, nl = 0, notes = 0;
  const vert = (x, y, z) => { if (V.n >= cap) fail('many'); V.push(x); V.push(y); V.push(z); };
  const line = (b, s, e, whole) => {
    while (s < e && b[s] <= 32) s++;
    const c = b[s]; if (c === 35 && notes < 60) { notes++; info.unit = info.unit || unitIn(latin(b, s, Math.min(e, s + 200))); return; }
    if (e - s < 2 || b[s + 1] > 32) return;
    if (c === 118) {                                                     // v x y z: aunque esté rota cuenta, o las caras apuntarían a otra
      const p = [NaN, NaN, NaN]; if (whole) for (let k = 0, i = s + 1; k < 3; k++) { while (i < e && b[i] <= 32) i++; const a = i; while (i < e && b[i] > 32) i++; p[k] = a < i ? num(b, a, i) : NaN; } vert(p[0], p[1], p[2]);
    } else if (c === 102) {
      if (!whole) { T.bad++; return; }
      let n = 0, i = s + 1; const nv = V.n / 3;
      for (;;) {
        while (i < e && b[i] <= 32) i++; if (i >= e) break;
        let neg = false, q = 0, dg = 0; if (b[i] === 45) { neg = true; i++; } while (i < e && b[i] >= 48 && b[i] <= 57) { q = q * 10 + b[i++] - 48; dg++; }
        if (!dg || (i < e && b[i] > 32 && b[i] !== 47)) { T.bad++; return; } while (i < e && b[i] > 32) i++;
        q = neg ? nv - q : q - 1; if (n === SIDES || q < 0 || q >= nv) { T.bad++; return; } F[n++] = q;
      }
      if (n < 3) { if (n) T.bad++; return; }
      for (let k = 0; k < n; k++) for (let j = 0; j < 3; j++) C[3 * k + j] = V.at(3 * F[k] + j);
      polygon(C, n, (a, p, r) => { a *= 3; p *= 3; r *= 3; T.add(C[a], C[a + 1], C[a + 2], C[p], C[p + 1], C[p + 2], C[r], C[r + 1], C[r + 2]); });
    }
  };
  await pump(slices(file), (b, m, last) => {
    const B = m < b.length ? b.subarray(0, m) : b; let i = 0; if (!nl) nl = B.includes(10) || !B.includes(13) ? 10 : 13;
    while (i < m) {
      let e = B.indexOf(nl, i);
      if (skip) { if (e < 0) return m; skip = false; i = e + 1; continue; }
      while (e > i && (b[i] === 118 || b[i] === 102)) { let q = e - 1; while (q > i && b[q] === 13) q--; if (b[q] !== 92 || e - i > LONG) break; b.fill(32, q, e + 1); e = B.indexOf(nl, e + 1); }      // «\» al final: la línea sigue abajo
      if (e < 0) { if (!last) { if (m - i <= LONG) return i; line(b, i, m, false); skip = true; return m; } e = m; }
      line(b, i, e, e - i <= LONG); i = e + 1;
    }
    return m;
  }, seen);
}

/* ------------------------------------------------------------------ 3MF: un ZIP con XML dentro */
const u16 = (b, o) => b[o] | (b[o + 1] << 8), u32 = (b, o) => (u16(b, o) | (u16(b, o + 2) << 16)) >>> 0, u64 = (b, o) => u32(b, o) + u32(b, o + 4) * 4294967296;
const bytes = async (file, a, z) => { if (!(a >= 0 && a < z && z <= file.size)) fail('broken'); return new Uint8Array(await file.slice(a, z).arrayBuffer()); };
async function unzip(file) {
  const t0 = Math.max(0, file.size - 65557), t = await bytes(file, t0, file.size); let e = t.length - 22; while (e >= 0 && u32(t, e) !== 0x06054b50) e--; if (e < 0) fail('broken');
  let size = u32(t, e + 12), at = u32(t, e + 16);
  if ((size === 0xffffffff || at === 0xffffffff || u16(t, e + 10) === 0xffff) && e >= 20 && u32(t, e - 20) === 0x07064b50) { const z = u64(t, e - 12), h = await bytes(file, z, z + 56); if (u32(h, 0) !== 0x06064b50) fail('broken'); size = u64(h, 40); at = u64(h, 48); }
  if (size > 8e6) fail('big'); const d = await bytes(file, at, at + size), out = new Map(), dec = new TextDecoder();
  for (let o = 0; o + 46 <= d.length && u32(d, o) === 0x02014b50;) {
    const nn = u16(d, o + 28), x = u16(d, o + 30), k = u16(d, o + 32), f = { flag: u16(d, o + 8), how: u16(d, o + 10), size: u32(d, o + 20), at: u32(d, o + 42) }, name = dec.decode(d.subarray(o + 46, o + 46 + nn)), X = d.subarray(o + 46 + nn, o + 46 + nn + x), raw = u32(d, o + 24);
    for (let q = 0; q + 4 <= X.length; q += 4 + u16(X, q + 2)) if (u16(X, q) === 1) { let w = q + 4 + (raw === 0xffffffff ? 8 : 0); if (f.size === 0xffffffff && w + 8 <= X.length) { f.size = u64(X, w); w += 8; } if (f.at === 0xffffffff && w + 8 <= X.length) f.at = u64(X, w); }
    out.set(name.replace(/^\/+/, '').toLowerCase(), f); o += 46 + nn + x + k;
  }
  return out;
}
/* el contenido de una entrada, a medida que sale. Se alimenta de 16 en 16 KB: descomprimido, cada bocado son 16 MB como mucho */
async function* inflate(file, f) {
  const h = await bytes(file, f.at, f.at + 30); if (u32(h, 0) !== 0x04034b50 || f.flag & 1) fail('broken');
  const a = f.at + 30 + u16(h, 26) + u16(h, 28), z = Math.min(file.size, a + f.size); if (f.how === 0) { yield* slices(file, a, z); return; } if (f.how !== 8) fail('broken');
  let D; try { D = new DecompressionStream('deflate-raw'); } catch { fail('old'); }
  const w = D.writable.getWriter(), r = D.readable.getReader(), no = () => {};
  (async () => { for await (const c of slices(file, a, z, 1 << 20)) for (let k = 0; k < c.length; k += 16384) await w.write(c.subarray(k, k + 16384)); await w.close(); })().catch((e) => w.abort(e).catch(no));
  try { for (;;) { let q; try { q = await r.read(); } catch { fail('broken'); } if (q.done) return; yield q.value; } } finally { r.cancel().catch(no); }
}
/* etiquetas de un XML a medida que llega. Sin entidades, sin DOCTYPE y sin árbol: open(b, s, e, cerrada) y close(nombre) */
const AT = new Int32Array(4 * 32);
function attrs(b, i, e) {                                                // → cuántos; AT = [nombre desde, hasta, valor desde, hasta]…, el nombre sin prefijo
  let n = 0;
  while (i < e && n < 32) {
    while (i < e && (b[i] <= 32 || b[i] === 47)) i++; let s = i; while (i < e && b[i] !== 61 && b[i] > 32) { if (b[i] === 58) s = i + 1; i++; } const z = i;
    while (i < e && b[i] <= 32) i++; if (b[i] !== 61) continue; i++; while (i < e && b[i] <= 32) i++;
    const q = b[i]; if (q !== 34 && q !== 39) continue; const v = ++i; while (i < e && b[i] !== q) i++; AT[4 * n] = s; AT[4 * n + 1] = z; AT[4 * n + 2] = v; AT[4 * n + 3] = i++; n++;
  }
  return n;
}
function xml(open, close) {
  let till = null;
  return (b, m, last) => {
    const B = m < b.length ? b.subarray(0, m) : b; let i = 0;
    for (;;) {
      if (till) { for (;;) { i = B.indexOf(62, i); if (i < 0) return till.length > 2 && !last ? Math.max(1, m - 2) : m; i++; if (i >= till.length && b[i - 2] === till[till.length - 2] && (till.length < 3 || b[i - 3] === till[0])) break; } till = null; }
      const s = B.indexOf(60, i); if (s < 0) return m; if (m - s < 9 && !last) return s;
      if (b[s + 1] === 33) { if (b[s + 2] === 45) till = [45, 45, 62]; else if (b[s + 2] === 91) till = [93, 93, 62]; else fail('broken'); i = s + (b[s + 2] === 45 ? 4 : 9); if (i > m) return m; continue; }
      if (b[s + 1] === 63) { till = [63, 62]; i = s + 2; continue; }
      let e = s + 1, q = 0; for (; e < m; e++) { const c = b[e]; if (q) { if (c === q) q = 0; } else if (c === 34 || c === 39) q = c; else if (c === 62) break; }
      if (e - s > LONG) fail('broken'); if (e === m) return last ? m : s;
      let a = s + 1; const shut = b[a] === 47; if (shut) a++; let n = a; while (n < e && b[n] > 32 && b[n] !== 47) { if (b[n] === 58) a = n + 1; n++; }
      if (shut) close(b, a, n); else open(b, a, n, e, b[e - 1] === 47);
      i = e + 1;
    }
  };
}
const ONE = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], times = (A, B) => { const o = new Array(12); for (let r = 0; r < 4; r++) for (let c = 0; c < 3; c++) o[3 * r + c] = A[3 * r] * B[c] + A[3 * r + 1] * B[3 + c] + A[3 * r + 2] * B[6 + c] + (r === 3 ? B[9 + c] : 0); return o; };
async function mf3(file, T, info, caps, tell) {
  const Z = await unzip(file); let left = caps.open * 1e6, root = '3d/3dmodel.model';
  const read = async (name, onTag, offTag, max = Infinity) => { const f = Z.get(name); if (!f) fail('broken'); let n = 0; await pump(inflate(file, f), xml(onTag, offTag), (k) => { n += k; left -= k; if (left < 0 || n > max) fail('big'); tell(k); }); };
  const val = (b, k, max = 512) => { if (AT[4 * k + 3] - AT[4 * k + 2] > max) fail('broken'); return latin(b, AT[4 * k + 2], AT[4 * k + 3]); }, bag = (b, s, e) => { const o = Object.create(null), n = attrs(b, s, e); for (let k = 0; k < n; k++) if (AT[4 * k + 1] - AT[4 * k] < 24) o[latin(b, AT[4 * k], AT[4 * k + 1]).toLowerCase()] = k; return o; };
  const clean = (p) => p.replace(/^\/+/, '').toLowerCase();
  if (Z.has('_rels/.rels')) await read('_rels/.rels', (b, s, n, e) => { if (!isWord(b, s, n, 'relationship')) return; const o = bag(b, n, e); if ('type' in o && 'target' in o && /\/3dmodel$/i.test(val(b, o.type))) { const p = clean(val(b, o.target)); if (Z.has(p)) root = p; } }, () => {}, 1e6);
  if (!Z.has(root)) { root = [...Z.keys()].find((k) => k.endsWith('.model')); if (!root) fail('nothing'); }

  const V = new Big(Float32Array), I = new Big(Uint32Array), O = new Map(), items = [], todo = [root], known = new Set(todo), used = new Set(); let links = 0, objs = 0, unit = 'millimeter';
  const matrix = (b, k) => { const o = []; let i = AT[4 * k + 2]; const e = AT[4 * k + 3]; while (i < e && o.length < 13) { while (i < e && b[i] <= 32) i++; const s = i; while (i < e && b[i] > 32) i++; if (i > s) o.push(num(b, s, i)); } if (o.length !== 12 || !o.every(Number.isFinite)) fail('broken'); return o; };
  while (todo.length) {
    const here = todo.shift(); let cur = null, sec = 0, mesh = false, build = false;
    const link = (o, b, id) => { if (++links > 2e5) fail('many'); let p = here; if ('path' in o) { p = clean(val(b, o.path)); if (!known.has(p)) { if (known.size > 5000) fail('many'); known.add(p); todo.push(p); } } return { id: p + '#' + val(b, id, 64), m: 'transform' in o ? matrix(b, o.transform) : null }; };
    await read(here, (b, s, n, e, shut) => {
      const L = n - s;
      if (sec === 1 && L === 6 && b[s] === 118) {                        // <vertex x y z/>
        const c = attrs(b, n, e); let x = NaN, y = NaN, z = NaN; for (let k = 0; k < c; k++) if (AT[4 * k + 1] - AT[4 * k] === 1) { const v = num(b, AT[4 * k + 2], AT[4 * k + 3]), w = b[AT[4 * k]]; if (w === 120) x = v; else if (w === 121) y = v; else if (w === 122) z = v; }
        if (V.n >= 9 * T.max) fail('many'); V.push(x); V.push(y); V.push(z); cur.nv++; return;
      }
      if (sec === 2 && L === 8 && b[s] === 116) {                        // <triangle v1 v2 v3/>
        const c = attrs(b, n, e); let p = NaN, q = NaN, r = NaN; for (let k = 0; k < c; k++) { const a = AT[4 * k]; if (AT[4 * k + 1] - a === 2 && b[a] === 118) { const v = num(b, AT[4 * k + 2], AT[4 * k + 3]), w = b[a + 1]; if (w === 49) p = v; else if (w === 50) q = v; else if (w === 51) r = v; } }
        if (I.n >= 3 * T.max) fail('many'); for (const v of [p, q, r]) I.push(v >= 0 && v < 4294967295 && v === Math.floor(v) ? v : 4294967295); cur.nt++; return;
      }
      if (L > 12) return; const t = latin(b, s, n);
      if (t === 'vertices') sec = mesh && !shut ? 1 : 0; else if (t === 'triangles') sec = mesh && !shut ? 2 : 0; else if (t === 'mesh') mesh = !!cur && !shut;
      else if (t === 'object') { const o = bag(b, n, e); if (!('id' in o)) fail('broken'); if (++objs > 2e4) fail('many'); const type = 'type' in o ? val(b, o.type, 64) : 'model'; cur = { v0: V.n, nv: 0, i0: I.n, nt: 0, kids: [], off: /support/.test(type) }; O.set(here + '#' + val(b, o.id, 64), cur); if (shut) cur = null; }
      else if (t === 'component' && cur) { const o = bag(b, n, e); if (!('objectid' in o)) fail('broken'); const k = link(o, b, o.objectid); used.add(k.id); cur.kids.push(k); }
      else if (t === 'build') build = !shut; else if (t === 'item' && build && here === root) { const o = bag(b, n, e); if (!('objectid' in o)) fail('broken'); items.push(link(o, b, o.objectid)); }
      else if (t === 'model' && here === root) { const o = bag(b, n, e); if ('unit' in o) unit = val(b, o.unit, 32); }
    }, (b, s, n) => { const L = n - s; if (L < 4 || L > 9) return; const t = latin(b, s, n); if (t === 'vertices' || t === 'triangles') sec = 0; else if (t === 'mesh') { mesh = false; sec = 0; } else if (t === 'object') { cur = null; mesh = false; sec = 0; } else if (t === 'build') build = false; });
  }
  const U = { micron: ['mm', 0.001], millimeter: ['mm', 1], centimeter: ['cm', 1], inch: ['in', 1], foot: ['in', 12], meter: ['m', 1] }[unit.toLowerCase()] || ['mm', 1]; info.unit = U[0]; T.f *= info.scale(U[0]) * U[1];
  // se cuentan antes de multiplicar: una pieza que se contiene a sí misma o que se repite millones de veces no llega a existir
  const count = new Map(), many = (id, d, way) => { const o = O.get(id); if (!o) return 0; if (count.has(id)) { const c = count.get(id); if (d + c.deep > 8) fail('broken'); return c.n; } if (d > 8 || way.has(id)) fail('broken'); way.add(id); let n = o.off ? 0 : o.nt, deep = 0; for (const k of o.kids) { n += many(k.id, d + 1, way); if (n > T.max) fail('many'); const c = count.get(k.id); if (c) deep = Math.max(deep, c.deep + 1); } way.delete(id); count.set(id, { n, deep }); return n; };
  const list = items.length ? items : [...O.keys()].filter((k) => !used.has(k)).map((id) => ({ id, m: null })); let n = T.n; for (const k of list) { n += many(k.id, 1, new Set()); if (n > T.max) fail('many'); }
  for (const [id, o] of O) if (count.has(id)) o.kids = o.kids.filter((k) => (count.get(k.id) || { n: 0 }).n);
  tell(0, 'join'); const heap = list.filter((k) => count.has(k.id) && count.get(k.id).n).map((k) => [O.get(k.id), k.m || ONE]).reverse();
  for (let step = 0; heap.length;) {
    const [o, m] = heap.pop(); if (!(++step & 1023)) await breath();
    if (!o.off) for (let t = 0; t < o.nt; t++) {
      if (!(t & 65535)) await breath();
      const k = o.i0 + 3 * t, a = I.at(k), b = I.at(k + 1), c = I.at(k + 2); if (a >= o.nv || b >= o.nv || c >= o.nv) { T.bad++; continue; }
      const g = (q, j) => { const w = o.v0 + 3 * q; return V.at(w) * m[j] + V.at(w + 1) * m[3 + j] + V.at(w + 2) * m[6 + j] + m[9 + j]; };
      T.add(g(a, 0), g(a, 1), g(a, 2), g(b, 0), g(b, 1), g(b, 2), g(c, 0), g(c, 1), g(c, 2));
    }
    for (let q = o.kids.length; q--;) { const k = o.kids[q]; heap.push([O.get(k.id), k.m ? times(k.m, m) : m]); }
  }
}

/* ------------------------------------------------------------------ juntar vértices por celdas, con su media. Suelda y simplifica a la vez */
async function cluster(parts, nt, lo, hi, cell, maxC, tri = new Uint32Array(nt * 3)) {
  let cap = 1 << 16, K = new Float64Array(cap), X = new Float32Array(cap * 3), N = new Uint32Array(cap), E = new Uint8Array(cap), bits = 18, H = new Int32Array(1 << bits), n = 0, nk = 0; const q = [0, 0, 0], [ox, oy, oz] = lo, f = 1 / cell;
  const slot = (x, y, z) => Math.imul(Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791), 0x9E3779B1) >>> (32 - bits);
  const grow = () => { cap *= 2; const k = new Float64Array(cap), x = new Float32Array(cap * 3), m = new Uint32Array(cap), e = new Uint8Array(cap); k.set(K); x.set(X); m.set(N); e.set(E); K = k; X = x; N = m; E = e; bits++; H = new Int32Array(1 << bits); const mask = H.length - 1; for (let i = 0; i < n; i++) { const v = K[i], a = v % 65536, r = (v - a) / 65536, b = r % 65536, c = (r - b) / 65536; let h = slot(a, b, c); while (H[h]) h = (h + 1) & mask; H[h] = i + 1; } };
  for (const P of parts) for (let t = 0; t < P.length; t += 9) {
    if (!(t % 294912)) await breath();
    for (let j = 0; j < 3; j++) {
      const w = t + 3 * j, x = P[w], y = P[w + 1], z = P[w + 2], a = Math.floor((x - ox) * f), b = Math.floor((y - oy) * f), c = Math.floor((z - oz) * f), k = (c * 65536 + b) * 65536 + a, mask = H.length - 1; let h = slot(a, b, c), i;
      while ((i = H[h]) && K[i - 1] !== k) h = (h + 1) & mask;
      if (i) { i--; const m = ++N[i], g = 3 * i; X[g] += (x - X[g]) / m; X[g + 1] += (y - X[g + 1]) / m; X[g + 2] += (z - X[g + 2]) / m; } else { if (n >= maxC) return null; i = n++; H[h] = n; K[i] = k; N[i] = 1; X[3 * i] = x; X[3 * i + 1] = y; X[3 * i + 2] = z; if (n >= cap) grow(); }
      if (x === ox) E[i] |= 1; else if (x === hi[0]) E[i] |= 2; if (y === oy) E[i] |= 4; else if (y === hi[1]) E[i] |= 8; if (z === oz) E[i] |= 16; else if (z === hi[2]) E[i] |= 32;
      q[j] = i;
    }
    if (q[0] !== q[1] && q[1] !== q[2] && q[0] !== q[2]) { tri[nk++] = q[0]; tri[nk++] = q[1]; tri[nk++] = q[2]; }
  }
  for (let i = 0; i < n; i++) { const e = E[i]; if (e) for (let j = 0; j < 3; j++) { if (e & (1 << (2 * j))) X[3 * i + j] = lo[j]; else if (e & (2 << (2 * j))) X[3 * i + j] = hi[j]; } }      // la media no puede encoger el modelo
  // caras repetidas, miren a donde miren
  let hb = 10; while ((1 << hb) < nk) hb++; const S = new Int32Array(1 << hb), mask = S.length - 1; let m = 0;
  for (let t = 0; t < nk; t += 3) {
    if (!(t % 196608)) await breath();
    const a = tri[t], b = tri[t + 1], c = tri[t + 2], u = Math.min(a, b, c), w = Math.max(a, b, c), v = a + b + c - u - w; let h = Math.imul(Math.imul(u, 73856093) ^ Math.imul(v, 19349663) ^ Math.imul(w, 83492791), 0x9E3779B1) >>> (32 - hb), i, same = false;
    while ((i = S[h])) { i = 3 * (i - 1); const d = tri[i], e = tri[i + 1], g = tri[i + 2], l = Math.min(d, e, g), r = Math.max(d, e, g); if (l === u && r === w && d + e + g - l - r === v) { same = true; break; } h = (h + 1) & mask; }
    if (same) continue; tri[m] = a; tri[m + 1] = b; tri[m + 2] = c; m += 3; S[h] = m / 3;
  }
  const out = new Float32Array(3 * m); for (let i = 0; i < m; i++) { const g = 3 * tri[i]; out[3 * i] = X[g]; out[3 * i + 1] = X[g + 1]; out[3 * i + 2] = X[g + 2]; } return out;
}
/* T = {parts, n, lo, hi, area} → como mucho «max» triángulos */
export async function thin(T, max) {
  let wide = 0; for (const P of T.parts) for (let q = 0; q < P.length; q += 576) for (let j = 0; j < 3; j++) wide += Math.max(P[q + j], P[q + 3 + j], P[q + 6 + j]) - Math.min(P[q + j], P[q + 3 + j], P[q + 6 + j]);
  const S = Math.max(...T.hi.map((v, i) => v - T.lo[i])), good = Math.sqrt(2 * T.area / max), mess = wide * 64 / S > 5e5, tri = mess ? null : new Uint32Array(3 * T.n);
  for (let cell = Math.min(S / 60, Math.max(S / 4000, good * 0.8)), k = 0, was = Infinity; !mess && k < 9; k++) { const P = await cluster(T.parts, T.n, T.lo, T.hi, cell, 1.25 * max, tri); if (P && P.length <= 9 * max) return P; if (P && P.length > 0.93 * was) break; was = P ? P.length : Infinity; cell *= P ? Math.max(1.12, Math.min(1.7, Math.sqrt(P.length / 9 / max) * 1.05)) : 2.4; }
  const out = new Float32Array(9 * max), step = T.n / max; let t = 0, base = 0, k = 0; for (const P of T.parts) { const n = P.length / 9; for (; k < max && Math.floor(t) < base + n; k++, t += step) { const o = 9 * (Math.floor(t) - base); out.set(P.subarray(o, o + 9), 9 * k); } base += n; } return out.subarray(0, 9 * k);      // un enjambre de triángulos enormes: uno de cada tantos
}

/* ------------------------------------------------------------------ quitar triángulos donde no se notan: aristas que se cierran, primero las que menos mueven la forma (error cuadrático).
   A diferencia de juntar por celdas, no mezcla las dos caras de una pared fina ni ensucia los planos. Vale para la guía; null si se pasa de tiempo o no llega */
export async function melt(P, lo, hi, max, ms) {
  const t0 = performance.now(), S = Math.max(...hi.map((v, i) => v - lo[i])), g = 1000 / S, hb = Math.ceil(Math.log2(P.length / 3 + 2)) + 1, H = new Int32Array(1 << hb), mask = H.length - 1, late = () => performance.now() - t0 > ms; let nt = P.length / 9, nv = 0;
  const T = new Int32Array(3 * nt), src = new Int32Array(3 * nt);        // soldar lo que está en el mismo sitio
  for (let i = 0; i < 3 * nt; i++) {
    const q = 3 * i, a = Math.round((P[q] - lo[0]) * g * 50), b = Math.round((P[q + 1] - lo[1]) * g * 50), c = Math.round((P[q + 2] - lo[2]) * g * 50); let h = Math.imul(Math.imul(a, 73856093) ^ Math.imul(b, 19349663) ^ Math.imul(c, 83492791), 0x9E3779B1) >>> (32 - hb), v;
    while ((v = H[h])) { const w = 3 * src[v - 1]; if (Math.round((P[w] - lo[0]) * g * 50) === a && Math.round((P[w + 1] - lo[1]) * g * 50) === b && Math.round((P[w + 2] - lo[2]) * g * 50) === c) break; h = (h + 1) & mask; }
    if (!v) { src[nv++] = i; v = H[h] = nv; } T[i] = v - 1; if (!(i & 262143)) await breath();
  }
  const X = new Float64Array(3 * nv), Q = new Float64Array(10 * nv), N = new Float64Array(3 * nt), E = new Float64Array(4 * nt), at = new Int32Array(nv), cnt = new Int32Array(nv), edge = new Uint8Array(nv), gone = new Uint8Array(nt), dirty = new Uint8Array(nt); let R = new Int32Array(4 * 3 * nt), nr = 0, live = nt;
  for (let v = 0; v < nv; v++) for (let j = 0; j < 3; j++) X[3 * v + j] = (P[3 * src[v] + j] - lo[j]) * g;
  const links = () => { cnt.fill(0, 0, nv); for (let i = 0; i < 3 * nt; i++) cnt[T[i]]++; let s = 0; for (let v = 0; v < nv; v++) { at[v] = s; s += cnt[v]; cnt[v] = 0; } for (let i = 0; i < 3 * nt; i++) { const v = T[i]; R[at[v] + cnt[v]++] = i; } nr = s; };
  const pack = () => { let k = 0; for (let t = 0; t < nt; t++) if (!gone[t]) { if (k !== t) { for (let j = 0; j < 3; j++) { T[3 * k + j] = T[3 * t + j]; N[3 * k + j] = N[3 * t + j]; } for (let j = 0; j < 4; j++) E[4 * k + j] = E[4 * t + j]; } k++; } nt = k; gone.fill(0, 0, nt); links(); };
  for (let t = 0; t < nt; t++) if (T[3 * t] === T[3 * t + 1] || T[3 * t + 1] === T[3 * t + 2] || T[3 * t] === T[3 * t + 2]) { gone[t] = 1; live--; } pack(); await breath();
  const p = [0, 0, 0], q = new Float64Array(10), cost = () => q[0] * p[0] * p[0] + 2 * q[1] * p[0] * p[1] + 2 * q[2] * p[0] * p[2] + 2 * q[3] * p[0] + q[4] * p[1] * p[1] + 2 * q[5] * p[1] * p[2] + 2 * q[6] * p[1] + q[7] * p[2] * p[2] + 2 * q[8] * p[2] + q[9];
  const best = (a, b) => {                                               // el punto que menos mueve la forma al cerrar a–b: lo deja en p
    for (let j = 0; j < 10; j++) q[j] = Q[10 * a + j] + Q[10 * b + j]; const A = 3 * a, B = 3 * b, m0 = q[4] * q[7] - q[5] * q[5], m1 = q[1] * q[7] - q[5] * q[2], m2 = q[1] * q[5] - q[4] * q[2], d = q[0] * m0 - q[1] * m1 + q[2] * m2;
    if (Math.abs(d) > 1e-3 && !(edge[a] && edge[b])) { const x = -q[3], y = -q[6], z = -q[8]; p[0] = (x * m0 - q[1] * (y * q[7] - q[5] * z) + q[2] * (y * q[5] - q[4] * z)) / d; p[1] = (q[0] * (y * q[7] - z * q[5]) - x * m1 + q[2] * (q[1] * z - y * q[2])) / d; p[2] = (q[0] * (q[4] * z - y * q[5]) - q[1] * (q[1] * z - y * q[2]) + x * m2) / d; const l = Math.hypot(X[A] - X[B], X[A + 1] - X[B + 1], X[A + 2] - X[B + 2]); if (Math.hypot(p[0] - X[A], p[1] - X[A + 1], p[2] - X[A + 2]) < 2 * l) return Math.abs(cost()); }
    let e = Infinity, k = 0; for (let c = 0; c < 3; c++) { for (let j = 0; j < 3; j++) p[j] = c === 0 ? (X[A + j] + X[B + j]) / 2 : c === 1 ? X[A + j] : X[B + j]; const v = Math.abs(cost()); if (v < e - 1e-12) { e = v; k = c; } } for (let j = 0; j < 3; j++) p[j] = k === 0 ? (X[A + j] + X[B + j]) / 2 : k === 1 ? X[A + j] : X[B + j]; return e;
  };
  const price = (t) => { const a = T[3 * t], b = T[3 * t + 1], c = T[3 * t + 2], o = 4 * t; E[o] = best(a, b); E[o + 1] = best(b, c); E[o + 2] = best(c, a); E[o + 3] = Math.min(E[o], E[o + 1], E[o + 2]); };
  const face = (t) => { const a = 3 * T[3 * t], b = 3 * T[3 * t + 1], c = 3 * T[3 * t + 2], ux = X[b] - X[a], uy = X[b + 1] - X[a + 1], uz = X[b + 2] - X[a + 2], vx = X[c] - X[a], vy = X[c + 1] - X[a + 1], vz = X[c + 2] - X[a + 2], x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = Math.sqrt(x * x + y * y + z * z); if (l > 1e-12) { N[3 * t] = x / l; N[3 * t + 1] = y / l; N[3 * t + 2] = z / l; } };
  for (let t = 0; t < nt; t++) {
    face(t); const a = 3 * T[3 * t], x = N[3 * t], y = N[3 * t + 1], z = N[3 * t + 2], d = -(x * X[a] + y * X[a + 1] + z * X[a + 2]);
    for (let j = 0; j < 3; j++) { const w = 10 * T[3 * t + j]; Q[w] += x * x; Q[w + 1] += x * y; Q[w + 2] += x * z; Q[w + 3] += x * d; Q[w + 4] += y * y; Q[w + 5] += y * z; Q[w + 6] += y * d; Q[w + 7] += z * z; Q[w + 8] += z * d; Q[w + 9] += d * d; } if (!(t & 131071)) await breath();
  }
  { const see = new Int32Array(nv).fill(-1), many = new Uint8Array(nv); for (let v = 0; v < nv; v++) { for (let k = at[v]; k < at[v] + cnt[v]; k++) { const t = 3 * Math.floor(R[k] / 3); for (let j = 0; j < 3; j++) { const o = T[t + j]; if (o === v) continue; if (see[o] !== v) { see[o] = v; many[o] = 1; } else if (many[o] < 9) many[o]++; } } for (let k = at[v]; k < at[v] + cnt[v]; k++) { const t = 3 * Math.floor(R[k] / 3); for (let j = 0; j < 3; j++) { const o = T[t + j]; if (o !== v && many[o] === 1) edge[o] = edge[v] = 1; } } if (!(v & 131071)) await breath(); } }
  for (let t = 0; t < nt; t++) { price(t); if (!(t & 65535)) await breath(); }
  /* ¿se daría la vuelta algún triángulo de a al moverlo a p? De paso apunta los que desaparecen */
  const flips = (a, b, bye) => { for (let k = 0; k < cnt[a]; k++) { const r = R[at[a] + k], t = (r / 3) | 0; if (gone[t]) continue; const s = r - 3 * t, v = T[3 * t + (s + 1) % 3], w = T[3 * t + (s + 2) % 3]; if (v === b || w === b) { bye[k] = 1; continue; } bye[k] = 0; let ax = X[3 * v] - p[0], ay = X[3 * v + 1] - p[1], az = X[3 * v + 2] - p[2], bx = X[3 * w] - p[0], by = X[3 * w + 1] - p[1], bz = X[3 * w + 2] - p[2]; const la = Math.sqrt(ax * ax + ay * ay + az * az) || 1, lb = Math.sqrt(bx * bx + by * by + bz * bz) || 1; ax /= la; ay /= la; az /= la; bx /= lb; by /= lb; bz /= lb; if (Math.abs(ax * bx + ay * by + az * bz) > 0.999999) return true; const x = ay * bz - az * by, y = az * bx - ax * bz, z = ax * by - ay * bx, l = Math.sqrt(x * x + y * y + z * z) || 1; if ((x * N[3 * t] + y * N[3 * t + 1] + z * N[3 * t + 2]) / l < 0.2) return true; } return false; };
  const B0 = new Uint8Array(4096), B1 = new Uint8Array(4096), shift = (a, v, bye) => { for (let k = 0; k < cnt[v]; k++) { const r = R[at[v] + k], t = (r / 3) | 0; if (gone[t]) continue; if (bye[k]) { gone[t] = 1; live--; continue; } T[r] = a; dirty[t] = 1; face(t); price(t); R[nr++] = r; } };
  for (let round = 0; round < 60 && live > max; round++) {
    if (round % 4 === 0 && round) pack(); dirty.fill(0, 0, nt); const top = 1e-9 * Math.pow(round + 3, 7);
    for (let t = 0; t < nt && live > max; t++) {
      if (!(t & 16383)) { await breath(); if (late()) return null; }
      if (gone[t] || dirty[t] || E[4 * t + 3] > top) continue;
      for (let j = 0; j < 3; j++) if (E[4 * t + j] < top) {
        const a = T[3 * t + j], b = T[3 * t + (j + 1) % 3]; if (edge[a] !== edge[b] || cnt[a] > 4000 || cnt[b] > 4000) continue; best(a, b); const x = p[0], y = p[1], z = p[2]; if (flips(a, b, B0) || flips(b, a, B1)) continue;
        if (nr + cnt[a] + cnt[b] > R.length) { const n = new Int32Array(R.length * 2); n.set(R); R = n; }
        X[3 * a] = x; X[3 * a + 1] = y; X[3 * a + 2] = z; for (let i = 0; i < 10; i++) Q[10 * a + i] += Q[10 * b + i]; const s = nr; shift(a, a, B0); shift(a, b, B1); at[a] = s; cnt[a] = nr - s; break;
      }
    }
  }
  if (live > max) return null; const out = new Float32Array(9 * live); let k = 0; for (let t = 0; t < nt; t++) if (!gone[t]) for (let j = 0; j < 3; j++) { const v = 3 * T[3 * t + j]; out[k++] = X[v] / g + lo[0]; out[k++] = X[v + 1] / g + lo[1]; out[k++] = X[v + 2] / g + lo[2]; } return out;
}

/* ------------------------------------------------------------------ medir, sin que un modelo raro se coma la memoria */
let kept = null;                                                         // la malla de medir, para volver a medirla con el giro de la persona
const none = (T, why) => ({ ok: false, why, sure: 0, sym: 0, R: [[1, 0, 0], [0, 1, 0], [0, 0, 1]], c: T.lo.map((v, i) => (v + T.hi[i]) / 2), k: 1000 / Math.max(...T.hi.map((v, i) => v - T.lo[i])), x0: 0, warn: [], wings: [], fins: [], pods: [], booms: [], body: null, layout: 'conventional', tail: 'none', engine: null, engineSure: 0 });
export function gauge(T, hint) {
  const P = T.pos, S = Math.max(...T.hi.map((v, i) => v - T.lo[i])); let n = 0;
  for (let q = 0; q < P.length; q += 9) for (let j = 0; j < 3; j++) { const a = P[q + j], b = P[q + 3 + j], c = P[q + 6 + j]; n += Math.max(a, b, c) - Math.min(a, b, c); }
  if (n / S * 90 > 9e6) return none(T, 'dense');                         // cada triángulo cruza muchos cortes: no es una superficie, y medirlo no cabría
  try { const M = Measure.measure(P, hint || undefined); return M && M.R && M.c && M.k > 0 && Number.isFinite(M.k) ? M : none(T, M && M.why || 'empty'); } catch (e) { return none(T, 'error'); }
}

/* ------------------------------------------------------------------ glTF: GLB (todo en un archivo) o .gltf con sus .bin */
const COMP = { 5120: [1, 'getInt8', 127], 5121: [1, 'getUint8', 255], 5122: [2, 'getInt16', 32767], 5123: [2, 'getUint16', 65535], 5125: [4, 'getUint32', 0], 5126: [4, 'getFloat32', 0] };
const whole = (v, top = 2 ** 40) => { if (v === undefined) return 0; if (!Number.isInteger(v) || v < 0 || v > top) fail('broken'); return v; };
const mul4 = (A, B) => { const o = new Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[4 * c + r] = A[r] * B[4 * c] + A[4 + r] * B[4 * c + 1] + A[8 + r] * B[4 * c + 2] + A[12 + r] * B[4 * c + 3]; return o; };
const nums = (v, n, d) => { if (v === undefined) return d; if (!Array.isArray(v) || v.length !== n || !v.every(Number.isFinite)) fail('broken'); return v; };
function place(n) {                                                      // la matriz de un nodo (por columnas): la suya, o mover · girar · escalar
  if (n.matrix) return nums(n.matrix, 16); const [x, y, z, w] = nums(n.rotation, 4, [0, 0, 0, 1]), [a, b, c] = nums(n.scale, 3, [1, 1, 1]), [p, q, r] = nums(n.translation, 3, [0, 0, 0]);
  return [(1 - 2 * (y * y + z * z)) * a, 2 * (x * y + z * w) * a, 2 * (x * z - y * w) * a, 0, 2 * (x * y - z * w) * b, (1 - 2 * (x * x + z * z)) * b, 2 * (y * z + x * w) * b, 0, 2 * (x * z + y * w) * c, 2 * (y * z - x * w) * c, (1 - 2 * (x * x + y * y)) * c, 0, p, q, r, 1];
}
async function gltf(file, T, caps, side, seen) {
  const h = await bytes(file, 0, Math.min(12, file.size)); let txt, own = null;
  if (u32(h, 0) === 0x46546c67) {
    if (u32(h, 4) !== 2) fail('old1'); let at = 12, js = null;
    for (let k = 0; at + 8 <= file.size && k < 16; k++) { const c = await bytes(file, at, at + 8), n = u32(c, 0), t = u32(c, 4), z = Math.min(file.size, at + 8 + n); if (t === 0x4e4f534a && !js) js = [at + 8, z]; else if (t === 0x004e4942 && !own) own = file.slice(at + 8, z); at += 8 + n + ((4 - (n % 4)) % 4); }
    if (!js) fail('broken'); if (js[1] - js[0] > 24e6) fail('big'); txt = new TextDecoder().decode(await bytes(file, js[0], js[1]));
  } else { if (file.size > 90e6) fail('big'); txt = await file.text(); }
  let J; try { J = JSON.parse(txt); } catch { fail('broken'); } txt = null; if (!J || typeof J !== 'object' || !J.asset) fail('broken'); if (!/^2/.test(String(J.asset.version))) fail('old1');
  const list = (k) => (Array.isArray(J[k]) ? J[k] : []), N = list('nodes'), M = list('meshes'), A = list('accessors'), V = list('bufferViews'), B = list('buffers'); if (N.length > 2e5 || M.length > 2e5 || A.length > 6e5) fail('many');
  if (/draco|meshopt/i.test(JSON.stringify(J.extensionsRequired || []))) fail('packed');
  const bufs = new Map(), buffer = async (i) => {
    if (!bufs.has(i)) { const b = B[i]; if (!b) fail('broken'); let f = null;
      if (b.uri === undefined) f = i === 0 ? own : null;
      else if (/^data:/i.test(b.uri)) { const c = b.uri.indexOf(','); if (c < 0 || !/;base64$/i.test(b.uri.slice(0, c))) fail('broken'); let s; try { s = atob(b.uri.slice(c + 1).replace(/\s/g, '')); } catch { fail('broken'); } const u = new Uint8Array(s.length); for (let k = 0; k < s.length; k++) u[k] = s.charCodeAt(k); f = new Blob([u]); b.uri = ''; }
      else { let n = String(b.uri).split(/[\\/]/).pop(); try { n = decodeURIComponent(n); } catch { /* tal cual */ } f = side.get(n.toLowerCase()) || null; if (!f) fail('bin'); }
      if (!f) fail('broken'); bufs.set(i, f); }
    return bufs.get(i);
  };
  /* los números de un accessor (n por elemento) en una lista plana; las texturas y los colores ni se miran */
  const load = async (i, n, want) => {
    const a = A[i]; if (!a || a.type !== want) fail('broken'); const c = COMP[a.componentType]; if (!c) fail('broken'); const count = whole(a.count, 5e7); if (a.sparse || a.bufferView === undefined) fail(a.sparse ? 'packed' : 'broken');
    const v = V[whole(a.bufferView)]; if (!v) fail('broken'); if (v.extensions && Object.keys(v.extensions).some((k) => /meshopt/i.test(k))) fail('packed');
    const st = whole(v.byteStride, 65536) || c[0] * n, from = whole(v.byteOffset) + whole(a.byteOffset), len = count ? (count - 1) * st + c[0] * n : 0; if (st < c[0] * n || count > 3 * caps.tris * 3) fail(count > 9 * caps.tris ? 'many' : 'broken');
    const o = n === 1 ? new Uint32Array(count) : new Float32Array(count * n); if (!count) return o; const b = await bytes(await buffer(whole(v.buffer)), from, from + len), D = new DataView(b.buffer, b.byteOffset, b.byteLength), get = c[1], g = a.normalized && c[2] ? 1 / c[2] : 1;
    for (let k = 0; k < count; k++) { for (let j = 0; j < n; j++) o[k * n + j] = D[get](k * st + j * c[0], true) * g; if (!(k & 262143)) await breath(); } return o;
  };
  let held = 0, steps = 0; const kept = new Map(), shape = async (m) => {              // un mismo dibujo puede salir muchas veces (las ruedas, por ejemplo): se lee una
    if (kept.has(m)) return kept.get(m); const me = M[m], L = []; if (!me || !Array.isArray(me.primitives)) fail('broken');
    for (const p of me.primitives.slice(0, 20000)) {
      const mode = p.mode === undefined ? 4 : p.mode; if (mode < 4 || mode > 6) continue; if (p.extensions && Object.keys(p.extensions).some((k) => /draco|meshopt/i.test(k))) fail('packed'); if (!p.attributes || p.attributes.POSITION === undefined) continue;
      const P = await load(p.attributes.POSITION, 3, 'VEC3'), I = p.indices === undefined ? null : await load(p.indices, 1, 'SCALAR'); L.push({ P, I, mode }); held += P.byteLength + (I ? I.byteLength : 0);
    }
    if (held < 9e7) kept.set(m, L); else held = 0; return L;
  };
  const draw = async (m, X) => {
    for (const { P, I, mode } of await shape(m)) {
      const n = I ? I.length : P.length / 3, nv = P.length / 3, tris = mode === 4 ? Math.floor(n / 3) : Math.max(0, n - 2); if ((steps += tris) > 4 * caps.tris) fail('many');
      const at = (k) => (I ? I[k] : k), x = (v) => X[0] * P[3 * v] + X[4] * P[3 * v + 1] + X[8] * P[3 * v + 2] + X[12], y = (v) => X[1] * P[3 * v] + X[5] * P[3 * v + 1] + X[9] * P[3 * v + 2] + X[13], z = (v) => X[2] * P[3 * v] + X[6] * P[3 * v + 1] + X[10] * P[3 * v + 2] + X[14];
      for (let t = 0; t < tris; t++) {
        const a = mode === 4 ? at(3 * t) : mode === 6 ? at(0) : at(t), b = mode === 4 ? at(3 * t + 1) : mode === 6 ? at(t + 1) : at(t + 1 + (t & 1)), c = mode === 4 ? at(3 * t + 2) : mode === 6 ? at(t + 2) : at(t + 2 - (t & 1));
        if (a >= nv || b >= nv || c >= nv) { T.bad++; continue; } if (a === b || b === c || a === c) continue;
        T.add(x(a), y(a), z(a), x(b), y(b), z(b), x(c), y(c), z(c)); if (!(t & 65535)) await breath();
      }
    }
    seen(Math.min(file.size, steps * 36));
  };
  const S = list('scenes')[whole(J.scene)] || list('scenes')[0], kid = new Set(N.flatMap((n) => (n && Array.isArray(n.children) ? n.children : []))), roots = S && Array.isArray(S.nodes) && S.nodes.length ? S.nodes : N.map((_, i) => i).filter((i) => !kid.has(i)); let walk = 0;
  const go = [...roots].reverse().map((i) => [i, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], 0]);
  if (!N.length) for (let m = 0; m < M.length; m++) await draw(m, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  while (go.length) {
    const [i, X, deep] = go.pop(), n = N[i]; if (!n || typeof n !== 'object') fail('broken'); if (deep > 200 || ++walk > 2e5) fail(deep > 200 ? 'broken' : 'many'); if (!(walk & 255)) await breath();
    const Y = mul4(X, place(n)); if (n.mesh !== undefined) await draw(whole(n.mesh), n.skin === undefined ? Y : [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
    if (Array.isArray(n.children)) for (const c of n.children) go.push([whole(c), Y, deep + 1]);
  }
}

/* ------------------------------------------------------------------ un ZIP descargado: dentro vienen los modelos (y fotos, licencias…, que no se miran) */
const KINDS = ['stl', '3mf', 'glb', 'gltf', 'obj'];
async function open(F, caps) {
  const out = []; let raw = 0;
  for (const f of F) {
    const h = f.size >= 4 ? await bytes(f, 0, 4) : null; if (!h || u32(h, 0) !== 0x04034b50 || EXT(f) === '3mf') { out.push(f); continue; }
    const Z = await unzip(f); if ([...Z.keys()].some((n) => n === '[content_types].xml' || /^3d\/.*\.model$/.test(n))) { out.push(f); continue; }
    const by = {}; for (const [n, e] of Z) { if (/(^|\/)(__macosx\/|\.)/.test(n)) continue; const x = EXT({ name: n }); (by[x] = by[x] || []).push([n, e]); }
    const kind = KINDS.filter((k) => by[k]).sort((a, b) => by[b].length - by[a].length || KINDS.indexOf(a) - KINDS.indexOf(b))[0]; if (!kind) fail(by.step || by.stp ? 'step' : 'zip');      // el mismo avión suele venir en varios formatos: sólo uno
    for (const [n, e] of [...by[kind], ...(kind === 'gltf' ? by.bin || [] : [])]) {
      if (out.length >= caps.files) fail('files'); const P = []; for await (const c of inflate(f, e)) { if ((raw += c.length) > 2.5e6 * caps.mb) fail('big'); P.push(c); }
      const b = new Blob(P); Object.defineProperty(b, 'name', { value: n.split('/').pop() }); out.push(b);
    }
  }
  return out;
}

/* ------------------------------------------------------------------ el encargo entero */
const EXT = (f) => (/\.([a-z0-9]+)$/i.exec(f.name || '') || ['', ''])[1].toLowerCase();
export async function read(files, caps, tell = () => {}) {
  let F = await open([...files], caps); const side = new Map(F.filter((f) => EXT(f) === 'bin').map((f) => [f.name.toLowerCase(), f])), mine = F.filter((f) => !/^(mtl|png|jpe?g|bmp|tga|txt|bin)$/.test(EXT(f))); if (!mine.length) fail(F.length ? 'type' : 'empty'); F = mine;
  if (F.length > caps.files) fail('big'); const total = F.reduce((s, f) => s + f.size, 0); if (total > caps.mb * 1e6 && [...files].reduce((s, f) => s + f.size, 0) > caps.mb * 1e6) fail('big'); if (!total) fail('empty');
  const T = new Soup(caps.tris); let done = 0, unit = null, cut = false, any = false;
  for (const f of F) {
    if (!f.size) continue; any = true;
    const head = new Uint8Array(await f.slice(0, 65536).arrayBuffer()), t = latin(head, 0, Math.min(64, head.length)), ext = EXT(f), info = { unit: null, cut: false, scale: (u) => (unit ? TO_MM[u] / TO_MM[unit] : 1) }, was = [T.n, T.bad]; T.f = 1;
    let part = 0; const seen = (k) => { part = Math.min(f.size, part + k); tell('read', (done + part) / total); };
    if (/^\s*ISO-10303-21/.test(t) || /^(step|stp)$/.test(ext)) fail('step');
    const zip = u32(head, 0) === 0x04034b50;
    if (zip || ext === '3mf') { if (!zip) fail('broken'); let q = 0; await mf3(f, T, info, caps, (k, step) => { if (step) tell(step, 0); else { q += k; part = f.size * (1 - 1 / (1 + q / (5 * f.size))); tell('read', (done + part) / total); } }); }
    else if (u32(head, 0) === 0x46546c67 || /^(glb|gltf)$/.test(ext)) await gltf(f, T, caps, side, seen);
    else if (ext === 'obj') { await obj(f, T, info, seen); }
    else if (ext === 'stl' || (f.size >= 84 && f.size === 84 + 50 * u32(head, 80)) || /^\s*solid\s[^]*facet/i.test(latin(head, 0, Math.min(4096, head.length)))) await stl(f, head, T, info, seen);
    else fail('type');
    if (T.bad - was[1] > 4 * (T.n - was[0]) && T.bad > was[1]) fail('broken');
    if (info.unit && info.unit !== unit) { if (!unit) unit = info.unit; else if (T.f === 1 && !zip) { const g = info.scale(info.unit); T.rescale(was[0], g); } }
    if (info.cut) cut = true; done += f.size;
  }
  if (!any || !T.n) fail('empty'); await T.tidy(); const size = T.hi.map((v, i) => v - T.lo[i]).sort((a, b) => b - a); if (!(size[0] > 1e-9 && size[1] > 1e-6 * size[0])) fail('nothing');
  const tris = T.n, note = []; if (cut) note.push('cut'); if (T.bad) note.push('bad');
  tell('thin', 0); let pos, area = T.area; const box = { lo: T.lo, hi: T.hi };
  if (tris > caps.measure) { pos = await thin({ parts: T.parts(), n: tris, area, ...box }, caps.measure); note.push('thin'); } else pos = T.flat();
  T.ch = []; T.last = null; if (!pos.length) fail('nothing'); tell('thin', 0.5);
  const one = { parts: [pos], n: pos.length / 9, area, ...box }; let view = null;
  if (one.n > caps.view) {                                               // si ya se juntó por celdas, afinarla no la limpia
    view = (tris <= caps.measure && await melt(pos, T.lo, T.hi, caps.view, 8000)) || (await thin(one, caps.view)); if (!note.includes('thin')) note.push('thin');
  } else view = await cluster(one.parts, one.n, T.lo, T.hi, size[0] / 5e4, Infinity);
  if (!view.length) fail('nothing');
  tell('thin', 1); return { tris, unit, note, view, mesh: { pos, ...box } };
}
/* un archivo que decía su unidad cuando otro ya había dicho otra */
Soup.prototype.rescale = function (from, g) { const lo = this.lo = [Infinity, Infinity, Infinity], hi = this.hi = [-Infinity, -Infinity, -Infinity]; let t = 0; for (const P of this.parts()) for (let q = 0; q < P.length; q += 9, t++) for (let k = q; k < q + 9; k++) { if (t >= from) P[k] *= g; const j = (k - q) % 3, v = P[k]; if (v < lo[j]) lo[j] = v; if (v > hi[j]) hi[j] = v; } };
export const codeOf = (e) => (e instanceof Bad ? e.code : e instanceof RangeError ? (/call stack/i.test(e.message) ? 'broken' : 'memory') : /memory|allocation/i.test(e && e.message) ? 'memory' : 'broken');

if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  self.onmessage = async ({ data: { id, op, files, caps, hint } }) => {
    let at = 0, was = ''; const tell = (step, done) => { const t = performance.now(); if (step === was && done < 1 && t - at < 80) return; at = t; was = step; self.postMessage({ id, step, done }); };
    try {
      if (op === 'measure') { if (!kept) fail('empty'); tell('measure', 0); self.postMessage({ id, ok: true, M: gauge(kept, hint) }); return; }
      kept = null; tell('read', 0); const r = await read(files, caps, tell); kept = r.mesh;
      self.postMessage({ id, step: 'measure', done: 0, early: { tris: r.tris, unit: r.unit, pos: r.view, note: r.note, M: none(kept, 'time') } });
      const M = gauge(kept, hint); self.postMessage({ id, ok: true, tris: r.tris, unit: r.unit, pos: r.view, M, note: r.note }, [r.view.buffer]);
    } catch (e) { self.postMessage({ id, ok: false, code: codeOf(e) }); }
  };
  self.postMessage({ hello: 1 });
}
