// Enlace para compartir: #p=1.<base64url(deflate-raw(JSON del diseño))>. El avión va entero en el enlace y después de «#», que el navegador NO manda al servidor.
// «0.» = sin comprimir (navegadores sin CompressionStream). Todo lo que llega de un enlace o de un .json se limpia con cleanDesign() antes de usarse.
const MAX_LINK = 24000, MAX_JSON = 200000;
const b64 = (u) => { let s = ''; for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
const unb64 = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
async function pipe(bytes, tr, max) {
  const w = tr.writable.getWriter(); w.write(bytes).catch(() => {}); w.close().catch(() => {});
  const r = tr.readable.getReader(), out = []; let n = 0;
  for (;;) { const { done, value } = await r.read(); if (done) break; n += value.length; if (n > max) { r.cancel().catch(() => {}); throw new Error('demasiado grande'); } out.push(value); }
  const u = new Uint8Array(n); let i = 0; for (const x of out) { u.set(x, i); i += x.length; } return u;
}
export async function encode(design) {
  const { balanceLab: _b, ...d } = design, u = new TextEncoder().encode(JSON.stringify(d));       // (lo pesado y personal del laboratorio de equilibrio no viaja)
  if (typeof CompressionStream === 'undefined') return '0.' + b64(u);
  return '1.' + b64(await pipe(u, new CompressionStream('deflate-raw'), 1e6));
}
export async function readHash(hash) {
  const m = /^#p=([01])\.([\w-]+)$/.exec(hash || ''); if (!m || hash.length > MAX_LINK) throw new Error('enlace no válido');
  const u = m[1] === '1' ? await pipe(unb64(m[2]), new DecompressionStream('deflate-raw'), MAX_JSON) : unb64(m[2]);
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(u));
}
/* Sólo datos: números finitos, sí/no, null y textos cortos sin <>"'`&\ ; sin claves raras; con tope de profundidad y de cantidad. */
export function cleanDesign(o) {
  if (!o || typeof o !== 'object' || Array.isArray(o) || !(o.wing && typeof o.wing === 'object')) throw new Error('no es un avión');
  let n = 0;
  const go = (v, d) => {
    if (++n > 6000 || d > 9) throw new Error('demasiado grande');
    if (v === null || typeof v === 'boolean') return v;
    if (typeof v === 'number') { if (!Number.isFinite(v) || Math.abs(v) > 1e6) throw new Error('número no válido'); return v; }
    if (typeof v === 'string') return v.replace(/[<>"'`&\\\u0000-\u001f]/g, '').slice(0, 80);
    if (Array.isArray(v)) { if (v.length > 200) throw new Error('lista muy larga'); return v.map((x) => go(x, d + 1)); }
    if (typeof v === 'object') { const r = {}; for (const k of Object.keys(v)) { if (!/^\w{1,40}$/.test(k) || /^(__proto__|constructor|prototype)$/.test(k)) continue; r[k] = go(v[k], d + 1); } return r; }
    throw new Error('dato no válido');
  };
  return go(o, 0);
}
