// Aviones de la galería ya hechos: piezas, ZIP, planos, doblado, trazado, guía y PDF de los 36 (y la balsa de los que salen) a su tamaño recomendado (deploy/precompute.py).
// Va antes que cualquier cálculo (engine.js: memoria → YA HECHO → navegador → servidor). Baja un archivo de /r/, que el navegador guarda para siempre,
// y si es un paquete arma aquí mismo el ZIP, el PDF o las piezas (formato: deploy/ready_pack.py). Si algo no cuadra devuelve null y se calcula como siempre.
// Sólo existe en la versión pública. La clave (keyOf) es la misma que key_of() de deploy/precompute.py: si se toca una, tocar la otra (test_ready.py).
const P = '/api/plane', DOCS = new Set([`${P}/export`, `${P}/foam/guide`, `${P}/foam/pdf`, `${P}/balsa/pdf`, `${P}/balsa/svg`]);

// ------------------------------------------------------------------ clave
const canon = (v) => (Array.isArray(v) ? `[${v.map(canon).join(',')}]`
  : v && typeof v === 'object' ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canon(v[k])}`).join(',')}}` : JSON.stringify(v));
/* sin lo que no cambia la respuesta: ver slim() en precompute.py */
const BALANCE = /\/(build|export|radio\/check|foam(\/(pdf|guide|fold|trace))?)$/;
const quien = (a) => ({ type: a.type, ...(a.v ? { v: a.v } : {}) });      // el tipo y con qué medidas de fábrica se hizo (tengo_mio.js)
function slim(path, body) {
  const zip = path === `${P}/export`, d = zip ? body.design : body;
  if (!d || typeof d !== 'object') return body;
  if (path.startsWith(`${P}/balsa`)) {                              // (del asistente, la balsa sólo mira el tipo de avión; de lo demás, nada de esto)
    const { assist: a, paint: _p, foam: _f, radio: _r, build: _b, balanceLab: _l, ...o } = d;
    if (a && a.type) o.assist = quien(a);
    return o;
  }
  const drop = new Set(['assist', 'balsa']);
  if ((zip || path === `${P}/build`) && !d.radio) { drop.add('foam'); drop.add('build'); }
  if (!zip) drop.add('paint');
  if (!BALANCE.test(path) || !((d.balanceLab || {}).servos)) drop.add('balanceLab');
  if (path === `${P}/build`) drop.add('name');
  const o = Object.fromEntries(Object.entries(d).filter(([k]) => !drop.has(k)));
  if (BALANCE.test(path) && d.assist && d.assist.type) o.assist = quien(d.assist);      // (dicen dónde va la batería, y el equipo depende del tipo de avión)
  return zip ? { ...body, design: o } : o;
}
export async function keyOf(path, query, lang, body) {
  if (((body && (body.design || body).assist) || {}).mio) return '-';      // lleva el equipo de la persona: no es ninguno de los ya hechos
  const q = ['kind', 'page', 'zones'].filter((k) => query[k] != null).map((k) => `${k}=${query[k]}`).join('&');
  const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode([path, q, DOCS.has(path) ? lang : '', body ? canon(slim(path, body)) : ''].join('\n')));
  return [...new Uint8Array(h, 0, 8)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

// ------------------------------------------------------------------ abrir un paquete
const breathe = () => new Promise((r) => { setTimeout(r); });       // (entre pieza y pieza, que la página siga viva)
function open(buf) {
  const n = new DataView(buf).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n)));
  let o = 4 + n;
  const blobs = head.b.map((len) => { const b = new Uint8Array(buf, o, len); o += len; return b; });
  if (o !== buf.byteLength) throw new Error('paquete incompleto');
  return { head, blobs };
}
function planes(b) {
  const n = b.length / 4, out = new Uint32Array(n), n2 = 2 * n, n3 = 3 * n;
  for (let i = 0; i < n; i++) out[i] = b[i] | b[i + n] << 8 | b[i + n2] << 16 | b[i + n3] << 24;
  return out;
}
const zz = (x) => (x >>> 1) ^ -(x & 1);
function indices(b) {
  const c = planes(b), out = new Int32Array(c.length);
  for (let i = 0, hi = 0; i < c.length; i++) { const v = out[i] = hi - zz(c[i]); if (v >= hi) hi = v + 1; }
  return out;
}
const PERMS = [null, [0, 2, 1], [2, 1, 0], [1, 0, 2]];

async function build({ head, blobs }) {
  const done = new Map();
  let work = 0;
  async function mesh([k, turn]) {
    if (!done.has(k)) {
      const c = planes(blobs[2 * k]), n = c.length / 3, v = new Array(3 * n);
      for (let a = 0; a < 3; a++) for (let i = 0, s = 0; i < n; i++) { s += zz(c[a * n + i]); v[3 * i + a] = s / 1000; }
      done.set(k, { v, i: Array.from(indices(blobs[2 * k + 1])) });
      if ((work += n) > 20000) { work = 0; await breathe(); }
    }
    const m = done.get(k);
    if (!turn) return { v: m.v, i: m.i };
    const p = PERMS[turn], i = new Array(m.i.length);
    for (let t = 0; t < i.length; t += 3) for (let q = 0; q < 3; q++) i[t + p[q]] = m.i[t + q];
    return { v: m.v.map((x, q) => (q % 3 === 1 ? -x : x)), i };
  }
  async function walk(o) {
    if (!o || typeof o !== 'object') return o;
    if (Array.isArray(o)) { for (let i = 0; i < o.length; i++) o[i] = await walk(o[i]); return o; }
    if (o.$) { const { $, ...rest } = o; return { ...rest, ...await mesh($) }; }
    for (const k in o) if (o[k] && typeof o[k] === 'object') o[k] = await walk(o[k]);
    return o;
  }
  const j = await walk(head.j), r = new Response(null, { headers: { 'Content-Type': 'application/json' } });
  r.json = async () => j;                                          // ya es un objeto: escribir 10 MB de texto para volver a leerlos no tiene sentido
  r.text = async () => JSON.stringify(j);
  return r;
}

const latin = (s) => { const b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); return b; };
const squeeze = async (data, how) => new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new CompressionStream(how))).arrayBuffer());

let table = null;
function crc32(b) {
  if (!table) table = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
  let c = ~0;
  for (let i = 0; i < b.length; i++) c = table[(c ^ b[i]) & 255] ^ (c >>> 8);
  return ~c >>> 0;
}
function stl(file, tris) {
  const n = tris.length / 9, out = new Uint8Array(84 + 50 * n), dv = new DataView(out.buffer);
  out.fill(file.p.charCodeAt(0), 0, 80); out.set(latin(file.h), 0); dv.setUint32(80, n, true);
  for (let t = 0, o = 84; t < n; t++, o += 50) {
    const a = 9 * t, x = tris[a], y = tris[a + 1], z = tris[a + 2], ux = tris[a + 3] - x, uy = tris[a + 4] - y, uz = tris[a + 5] - z, vx = tris[a + 6] - x, vy = tris[a + 7] - y, vz = tris[a + 8] - z;
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, l = Math.sqrt(nx * nx + ny * ny + nz * nz) || 1;
    dv.setFloat32(o, nx / l, true); dv.setFloat32(o + 4, ny / l, true); dv.setFloat32(o + 8, nz / l, true);
    for (let k = 0; k < 9; k++) dv.setFloat32(o + 12 + 4 * k, tris[a + k], true);
  }
  return out;
}
async function zip({ head, blobs }, lang) {
  const parts = [], dir = [], enc = new TextEncoder(), done = new Map(), now = new Date(), stamp = new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16).replace('T', ' ');
  let at = 0, small = true;
  try { new CompressionStream('deflate-raw'); } catch { small = false; }     // (navegador antiguo: el ZIP sale igual, sin comprimir)
  for (const f of head.files) {
    let data;
    if (f.t) data = enc.encode(f.t[lang].replace(/^(Fecha|Date): \d{4}-\d\d-\d\d \d\d:\d\d$/m, `$1: ${stamp}`));      // (la fecha del LÉEME es la de hoy)
    else {
      const [k, mirror] = f.s;
      if (!done.has(k)) {
        const w = planes(blobs[2 * k]), xyz = new Float32Array(w.buffer), n = w.length / 3, ix = indices(blobs[2 * k + 1]), T = new Float32Array(3 * ix.length);
        for (let i = 0; i < ix.length; i++) for (let a = 0; a < 3; a++) T[3 * i + a] = xyz[a * n + ix[i]];
        done.set(k, T);
      }
      let T = done.get(k);
      if (mirror) {
        const M = new Float32Array(T.length);
        for (let t = 0; t < T.length; t += 9) for (let c = 0; c < 3; c++) { const s = t + 3 * (c && 3 - c), d = t + 3 * c; M[d] = T[s]; M[d + 1] = -T[s + 1]; M[d + 2] = T[s + 2]; }
        T = M;
      }
      data = stl(f, T);
    }
    const crc = crc32(data), z = small ? await squeeze(data, 'deflate-raw') : data, name = enc.encode(f.n[lang]);
    const h = new DataView(new ArrayBuffer(30)), c = new DataView(new ArrayBuffer(46));
    h.setUint32(0, 0x04034b50, true); c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true);
    for (const [v, o] of [[h, 4], [c, 6]]) {
      v.setUint16(o, 20, true); v.setUint16(o + 2, 0x800, true); v.setUint16(o + 4, small ? 8 : 0, true); v.setUint16(o + 6, now.getHours() << 11 | now.getMinutes() << 5 | now.getSeconds() >> 1, true); v.setUint16(o + 8, (now.getFullYear() - 1980) << 9 | (now.getMonth() + 1) << 5 | now.getDate(), true);
      v.setUint32(o + 10, crc, true); v.setUint32(o + 14, z.length, true); v.setUint32(o + 18, data.length, true); v.setUint16(o + 22, name.length, true);
    }
    c.setUint32(42, at, true);
    parts.push(h.buffer, name, z); dir.push(c.buffer, name);
    at += 30 + name.length + z.length;
    await breathe();
  }
  const size = dir.reduce((a, b) => a + b.byteLength, 0), e = new DataView(new ArrayBuffer(22)), n = head.files.length;
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, n, true); e.setUint16(10, n, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
  return new Response(new Blob([...parts, ...dir, e.buffer], { type: 'application/zip' }), { headers: { 'Content-Type': 'application/zip', 'Content-Disposition': head.cd[lang] } });
}
async function pdf({ head, blobs }, lang) {
  const doc = head.docs[lang], parts = [], offs = [], made = new Map();
  let at = 0;
  const put = (b) => { if (typeof b === 'string') b = latin(b); parts.push(b); at += b.length; };
  put(doc.a);
  for (const [i, o] of doc.o.entries()) {
    offs.push(at);
    put(`${i + 1} 0 obj\n`);
    if (typeof o === 'string') put(o);
    else {
      if (!made.has(o[1])) made.set(o[1], await squeeze(blobs[o[1]], 'deflate'));
      const z = made.get(o[1]);
      put(o[0] + z.length + o[2]); put(z); put('\nendstream');
    }
    put('\nendobj\n');
  }
  const x = at;
  put(`xref\n0 ${offs.length + 1}\n0000000000 65535 f \n${offs.map((v) => `${String(v).padStart(10, '0')} 00000 n \n`).join('')}${doc.z}startxref\n${x}\n%%EOF\n`);
  return new Response(new Blob(parts, { type: 'application/pdf' }), { headers: { 'Content-Type': 'application/pdf' } });
}
/* bytes de un paquete → la respuesta que habría dado el servidor */
export const unpack = async (buf, lang) => { const p = open(buf); return { build, zip, pdf }[p.head.k](p, lang); };

// ------------------------------------------------------------------ buscar
let index = null;
const list = () => index || (index = fetch(new URL('../ready.json', import.meta.url)).then((r) => (r.ok ? r.json() : {})).catch(() => { index = null; return {}; }));
export async function ready({ path, query, lang, body, signal }) {
  if (!globalThis.crypto || !crypto.subtle || typeof CompressionStream !== 'function') return null;
  const [all, key] = await Promise.all([list(), keyOf(path, query, lang, JSON.parse(body))]), f = all[key];
  if (!f) return null;
  const r = await fetch('/r/' + f, { signal });
  if (!r.ok) return null;                                           // (se publicó otra versión con la página abierta)
  return f.includes('.m3d') ? unpack(await r.arrayBuffer(), lang) : r;
}
const E = window.planeEngine;
if (E && E.mode === 'auto') E.add('ready', ready, { before: 'local' });      // (?engine=local y ?engine=server son para probar los otros dos)
