import { DEFAULT_DESIGN } from './geom.js?v=3';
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
  const { balanceLab: _b, ...d } = globalThis.tengo ? globalThis.tengo.limpio(design) : { ...design, assist: design.assist && { ...design.assist, mio: undefined } }, u = new TextEncoder().encode(JSON.stringify(d));       // (lo pesado y personal del laboratorio de equilibrio no viaja)
  if (typeof CompressionStream === 'undefined') return '0.' + b64(u);
  return '1.' + b64(await pipe(u, new CompressionStream('deflate-raw'), 1e6));
}
export async function readHash(hash) {
  const m = /^#p=([01])\.([\w-]+)$/.exec(hash || ''); if (!m || hash.length > MAX_LINK) throw new Error('enlace no válido');
  const u = m[1] === '1' ? await pipe(unb64(m[2]), new DecompressionStream('deflate-raw'), MAX_JSON) : unb64(m[2]);
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(u));
}
/* Sólo datos: números finitos, sí/no, null y textos cortos sin <>"'`&\= ; sin claves raras; con tope de profundidad y de cantidad.
   Y con la forma de un avión: donde el diseño normal lleva un número, una lista o un grupo, otra cosa se descarta (entra el valor de siempre), y las medidas
   tienen tope para que un enlace hecho a mala idea no deje la página sin responder. file: un .json propio puede traer fechas y listas más largas. */
const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v), lim = (v, a, b) => Math.min(b, Math.max(a, v));
const LIM = { span: [100, 5000], height: [10, 2000], root_chord: [10, 2000], tip_chord: [5, 2000], length: [30, 5000], width: [5, 1000], rib_spacing: [10, 1000], wall: [0.2, 20], d: [0.5, 60] };
function shape(o, ref) {
  for (const k of Object.keys(o)) {
    const v = o[k], r = ref && ref[k];
    if (typeof r === 'number' && typeof v !== 'number' || typeof r === 'boolean' && typeof v !== 'boolean' || typeof r === 'string' && typeof v !== 'string' || Array.isArray(r) && !Array.isArray(v) || isObj(r) && !isObj(v)) { delete o[k]; continue; }
    if (typeof v === 'number' && LIM[k]) o[k] = lim(v, ...LIM[k]);
    if (isObj(v)) shape(v, isObj(r) ? r : null); else if (Array.isArray(v)) v.forEach((x) => { if (isObj(x)) shape(x, null); });
  }
  return o;
}
function tidy(d) {
  const ref = { ...DEFAULT_DESIGN, wing2: DEFAULT_DESIGN.wing, wing3: DEFAULT_DESIGN.wing };
  shape(d, ref);
  for (const k of ['wing2', 'wing3']) if (d[k] && !(Number.isFinite(d[k].span) && Number.isFinite(d[k].root_chord))) delete d[k];
  for (const w of [d.wing, d.wing2, d.wing3, d.htail, d.vtail]) if (w && w.spars) w.spars = w.spars.filter((s) => isObj(s) && Number.isFinite(s.pos) && Number.isFinite(s.d)).slice(0, 8);
  if (d.cuts) for (const k of Object.keys(d.cuts)) d.cuts[k] = Array.isArray(d.cuts[k]) ? d.cuts[k].filter(Number.isFinite).slice(0, 40) : [];
  if (d.print && d.print.bed) d.print.bed = d.print.bed.length === 3 && d.print.bed.every(Number.isFinite) ? d.print.bed.map((v) => lim(v, 50, 1000)) : [220, 220, 250];
  if (typeof d.name === 'string') d.name = d.name.slice(0, 60);
  return d;
}
export function cleanDesign(o, { file = false } = {}) {
  if (!isObj(o) || !(isObj(o.wing) || file && isObj(o.fuselage))) throw new Error('no parece un diseño de avión');
  let n = 0;
  const go = (v, d) => {
    if (++n > (file ? 40000 : 6000) || d > 9) throw new Error('demasiado grande');
    if (v === null || typeof v === 'boolean') return v;
    if (typeof v === 'number') { if (!Number.isFinite(v) || Math.abs(v) > (file ? 1e15 : 1e5)) throw new Error('número no válido'); return v; }
    if (typeof v === 'string') return v.replace(/[<>"'`&\\=\u0000-\u001f]/g, '').slice(0, 200);
    if (Array.isArray(v)) { if (v.length > (file ? 5000 : 200)) throw new Error('lista muy larga'); return v.map((x) => go(x, d + 1)); }
    if (typeof v === 'object') { const r = {}; for (const k of Object.keys(v)) { if (!/^(\w{1,40}|balsa\d\.\d)$/.test(k) || /^(__proto__|constructor|prototype)$/.test(k)) continue; r[k] = go(v[k], d + 1); } return r; }
    throw new Error('dato no válido');
  };
  return file ? tidy(go(o, 0)) : tight(tidy(go(o, 0)));
}
/* Lo que viene de otra persona (un enlace, la comunidad): cada medida, dentro de lo que admite el servidor (mech3d/aircraft*.py). Un número absurdo gastaba 4 GB y tumbaba la pestaña, y otra vez al volver.
   Y ningún código que sea un nombre propio de JavaScript («constructor»): el taller busca esos códigos en sus tablas. La misma lista que TIGHT en app/shared.py (test_ataque.py lo comprueba). */
const TIGHT = { sweep: [-500, 1500], dihedral: [-45, 60], twist: [-20, 20], incidence: [-20, 20], cant: [-20, 90], vangle: [0, 80], x: [-1000, 6000], z: [-1000, 1000], x0: [-500, 6000], x1: [-500, 7000], x_off: [-500, 1500], y: [-2500, 2500], fin_y: [0, 2500], chord: [5, 2000], chord_mm: [5, 600], len: [0, 4000], nose: [0, 4000], tail_w: [2, 600], tail_h: [2, 600], h: [0, 1000], w: [0, 1000], t: [0.4, 40], hinge: [0, 1], start: [0, 1], end: [0, 1], pos: [0, 1], round: [0, 1], ell_ref: [0, 1], x_frac: [0, 2], track: [0, 2], ventral: [0, 1], static_margin: [-1, 1], cl_design: [-2, 3], gap: [0, 5], rib_t: [0.4, 10], clear: [0, 2], tenon_len: [0, 80], pin_d: [0.5, 12], shaft: [0, 40], wheel_d: [5, 400], wire_d: [0.5, 20], prop_d: [20, 700], edf_d: [20, 200], motor_d: [5, 100], motor_len: [0, 300], nac_d: [10, 200], nac_len: [20, 600], battery_len: [0, 600], target_g: [0, 1e5], battery_g: [0, 1e5], motor_g: [0, 1e5], servo_g: [0, 1e5], rx_esc_g: [0, 1e5] };
function tight(o) {
  for (const k of Object.keys(o)) {
    const v = o[k]; if (typeof v === 'number') { if (!LIM[k]) o[k] = lim(v, ...(!Array.isArray(o) && TIGHT[k] || [-6000, 6000])); }
    else if (typeof v === 'string') { if (k !== 'name' && v in {}) delete o[k]; } else if (v && typeof v === 'object') { tight(v); if (Array.isArray(v)) o[k] = v.filter((x) => x !== undefined); }
  }
  return o;
}
