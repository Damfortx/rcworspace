// «Convertir»: las piezas en STL, de pie en la cama y giradas para que quepan, y el ZIP. Sin dependencias.
//   zip([{name, data}]) → Blob      new Zip() · add(name, data) · done() → Blob: de una en una, sin tenerlo todo en memoria
//   stl(pz, left) → Uint8Array · stlSoft: igual, a trozos, sin parar la página · fileOf(pz, 'r' | 'l' | '', lang) → nombre dentro del ZIP
const CRC = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[i] = c >>> 0; } return t; })();
const crc = (b, c, i, e) => { for (; i < e; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return c; };
export const crc32 = (b) => (crc(b, 0xFFFFFFFF, 0, b.length) ^ 0xFFFFFFFF) >>> 0;
const rest = () => new Promise((ok) => setTimeout(ok));                                  // la página no se queda parada: todo va a trozos
async function deflate(b) {                                                              // null si este navegador no sabe, o si no sale a cuenta
  if (typeof CompressionStream === 'undefined' || b.length < 200) return null;
  try { const z = await new Response(new Blob([b]).stream().pipeThrough(new CompressionStream('deflate-raw'))).blob(); return z.size < b.length ? z : null; } catch { return null; }
}
export class Zip {
  constructor(now = new Date()) { this.out = []; this.dir = []; this.at = 0; this.seen = new Set(); this.time = [(now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1), (Math.max(0, now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate()]; }
  async add(name, data) {
    if (this.seen.has(name)) throw new Error('twice: ' + name); this.seen.add(name); const b = typeof data === 'string' ? new TextEncoder().encode(data) : data instanceof Uint8Array ? data : new Uint8Array(data instanceof Blob ? await data.arrayBuffer() : data);
    let sum = 0xFFFFFFFF; for (let i = 0; i < b.length; i += 1 << 20) { sum = crc(b, sum, i, Math.min(b.length, i + (1 << 20))); if (b.length > 1 << 20) await rest(); } sum = (sum ^ 0xFFFFFFFF) >>> 0;
    const id = new TextEncoder().encode(name), z = await deflate(b), body = z || new Blob([b]), H = (cen) => { const d = new DataView(new ArrayBuffer(cen ? 46 : 30)); let o = 0; const u4 = (v) => { d.setUint32(o, v, true); o += 4; }, u2 = (v) => { d.setUint16(o, v, true); o += 2; }; u4(cen ? 0x02014b50 : 0x04034b50); if (cen) u2(20); u2(20); u2(0x0800); u2(z ? 8 : 0); u2(this.time[0]); u2(this.time[1]); u4(sum); u4(body.size); u4(b.length); u2(id.length); u2(0); if (cen) { u2(0); u2(0); u2(0); u4(0); u4(this.at); } return d.buffer; };
    this.dir.push(H(true), id); this.out.push(H(false), id, body); this.at += 30 + id.length + body.size;
  }
  done() { const n = this.dir.length / 2, size = this.dir.reduce((s, b) => s + (b.byteLength), 0), d = new DataView(new ArrayBuffer(22)); d.setUint32(0, 0x06054b50, true); d.setUint16(8, n, true); d.setUint16(10, n, true); d.setUint32(12, size, true); d.setUint32(16, this.at, true); return new Blob([...this.out, ...this.dir, d.buffer], { type: 'application/zip' }); }
}
export async function zip(files) { const z = new Zip(); for (const f of files) await z.add(f.name, f.data); return z.done(); }

const UP = [[1, 2, 0], [2, 0, 1], [0, 1, 2]];                                              // qué eje del avión va hacia arriba en la cama
/* la izquierda es el espejo de la derecha tal como está en la cama: las dos se apoyan en la misma cara */
export function stl(...a) { const g = stlG(...a); for (;;) { const r = g.next(); if (r.done) return r.value; } }
export async function stlSoft(...a) { const g = stlG(...a); for (;;) { const r = g.next(); if (r.done) return r.value; await rest(); } }
/* trozo: cuál de los cuerpos sueltos de la pieza (pz.split), si lleva más de uno: cada uno va en su archivo */
function* stlG({ V, T, up, turn = 0, down = 0, split = null }, left = false, trozo = null) {
  if (split && trozo !== null) { const [a, b, g, dn] = split[trozo]; down = dn; const m = new Map(), W = [], Q = new Uint32Array(b - a); for (let i = a; i < b; i++) { let v = m.get(T[i]); if (v === undefined) { m.set(T[i], v = W.length / 3); W.push(V[3 * T[i]], V[3 * T[i] + 1], V[3 * T[i] + 2]); } Q[i - a] = v; } V = Float32Array.from(W); T = Q; turn = Math.max(0, g); }      // down: boca abajo (media vuelta sobre la cama, no espejo)
  const nv = V.length / 3, n = T.length / 3, [i, j, k] = UP[up], a = turn * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), W = new Float32Array(V.length), lo = [1e9, 1e9, 1e9];
  for (let v = 0; v < nv; v++) { const x = V[3 * v], y = V[3 * v + 1], z = V[3 * v + 2], p = i === 0 ? x : i === 1 ? y : z, q = j === 0 ? x : j === 1 ? y : z, r = k === 0 ? x : k === 1 ? y : z, X = (p * c - q * s) * (left ? -1 : 1), Y = (p * s + q * c) * (down ? -1 : 1), Z = down ? -r : r; W[3 * v] = X; W[3 * v + 1] = Y; W[3 * v + 2] = Z; if (X < lo[0]) lo[0] = X; if (Y < lo[1]) lo[1] = Y; if (Z < lo[2]) lo[2] = Z; }
  yield; for (let v = 0; v < V.length; v += 3) { W[v] -= lo[0]; W[v + 1] -= lo[1]; W[v + 2] -= lo[2]; }
  const buf = new ArrayBuffer(84 + 50 * n), d = new DataView(buf), t = 'RC Plane Workshop'; for (let e = 0; e < t.length; e++) d.setUint8(e, t.charCodeAt(e)); d.setUint32(80, n, true); let o = 84;
  for (let e = 0; e < T.length; e += 3, o += 50) { if (e && !(e % 60000)) yield;
    const p = 3 * T[e], q = 3 * T[left ? e + 2 : e + 1], r = 3 * T[left ? e + 1 : e + 2], ux = W[q] - W[p], uy = W[q + 1] - W[p + 1], uz = W[q + 2] - W[p + 2], vx = W[r] - W[p], vy = W[r + 1] - W[p + 1], vz = W[r + 2] - W[p + 2], x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = Math.sqrt(x * x + y * y + z * z) || 1;
    d.setFloat32(o, x / l, true); d.setFloat32(o + 4, y / l, true); d.setFloat32(o + 8, z / l, true); let w = o + 12; for (let m = 0; m < 3; m++) { const b = m === 0 ? p : m === 1 ? q : r; d.setFloat32(w, W[b], true); d.setFloat32(w + 4, W[b + 1], true); d.setFloat32(w + 8, W[b + 2], true); w += 12; }
  }
  return new Uint8Array(buf);
}
const ES = { parts: 'piezas', body: 'cuerpo', wing: 'ala', htail: 'cola', fin: 'deriva', pod: 'gondola', hatch: 'tapa', aileron: 'aleron', elevator: 'elevador', rudder: 'timon', cradle: 'cuna', horn: 'cuerno', horns: 'cuernos', canard: 'canard', upper: 'ala-alta', lower: 'ala-baja', tandem: 'ala-trasera', tray: 'bandeja', servo: 'servo', motor: 'motor', mount: 'soporte', right: 'derecha', left: 'izquierda' }, EN = { htail: 'tail', pod: 'motor-pod', upper: 'top-wing', lower: 'bottom-wing', tandem: 'rear-wing' };
export function fileOf(p, side = '', lang = 'en', trozo = 0) {
  const D = lang === 'es' ? ES : EN, w = (s) => { const m = /^([a-z]+)(.*)$/.exec(s); return m ? (D[m[1]] || m[1]) + m[2] : s; }, n = p.id.split('_').map(w), s = side === 'r' ? w('right') : side === 'l' ? w('left') : '', c = p.count > (p.side ? 2 : 1) ? 'x' + (p.side ? p.count / 2 : p.count) : '';
  return `${w('parts')}/${[...n, trozo ? (lang === 'es' ? 'trozo' : 'piece') + (trozo + 1) : '', s, c].filter(Boolean).join('_').replace(/[^\w-]/g, '')}.stl`;
}
