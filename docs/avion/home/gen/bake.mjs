import fs from 'fs'; import zlib from 'zlib'; import { spawnSync } from 'child_process'; import { MeshoptSimplifier as S } from './mo/s.mjs';
await S.ready;
const ERR = +(process.env.ERR || 0.9), ids = process.argv.slice(2).length ? process.argv.slice(2) : fs.readdirSync('raw').map((f) => f.slice(0, -5));
const KIND = { wing: 1, wing2: 1, wing3: 1, htail: 1, vtail: 2, fuselage: 3, hatch: 3, float: 6, cowl: 4, nacelle: 4, duct: 3, gear: 5, strut: 5, boom_mount: 5 };
const WOOD = { b_balsa: 14, b_ctrl: 14, b_ply: 15, b_birch: 15, b_pine: 16, b_rod: 9 };
const matOf = (m) => WOOD[m.group] || (m.group === 'b_rod' ? 9 : 0) || (m.k === 'piece' ? (m.group === 'canopy' ? 7 : m.group === 'wheel' ? 8 : (m.uv && (KIND[m.kind] || KIND[m.group])) || (['vtail', 'rudder', 'winglet', 'aileron', 'elevon', 'elevator', 'flap'].includes(m.group) ? 12 : 0))
  : m.k === 'sub' ? ({ rim: 13, dark: 9, duct: 9, window: 7, glass: 7 }[m.sk] ?? 9) : m.ek === 'prop' ? 11 : ['wire', 'axle'].includes(m.ek) ? 10 : 9);
const cos = Math.cos(42 * Math.PI / 180);
function soup(m) {           // → esquinas únicas con normal suavizada en la malla original
  const V = m.v, I = m.i, nT = I.length / 3, pid = new Map(), P = new Int32Array(V.length / 3);
  for (let i = 0; i < P.length; i++) { const k = `${Math.round(V[i * 3] * 10)},${Math.round(V[i * 3 + 1] * 10)},${Math.round(V[i * 3 + 2] * 10)}`; let q = pid.get(k); if (q == null) pid.set(k, q = pid.size); P[i] = q; }
  const F = new Float64Array(nT * 3), A = new Float64Array(nT), at = Array.from({ length: pid.size }, () => []);
  for (let t = 0; t < nT; t++) { const [a, b, c] = [I[t * 3] * 3, I[t * 3 + 1] * 3, I[t * 3 + 2] * 3], u = [0, 1, 2].map((k) => V[b + k] - V[a + k]), w = [0, 1, 2].map((k) => V[c + k] - V[a + k]);
    const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]], l = Math.hypot(...n); A[t] = l; if (l > 1e-6) for (let k = 0; k < 3; k++) F[t * 3 + k] = n[k] / l; for (let k = 0; k < 3; k++) at[P[I[t * 3 + k]]].push(t); }
  const pos = [], att = [], idx = [], seen = new Map();
  for (let t = 0; t < nT; t++) { if (A[t] < 1e-6) continue; const a = P[I[t * 3]], b = P[I[t * 3 + 1]], c = P[I[t * 3 + 2]]; if (a === b || b === c || a === c) continue;
    for (let k = 0; k < 3; k++) { const v = I[t * 3 + k]; let n = [0, 0, 0]; for (const q of at[P[v]]) { if (F[q * 3] * F[t * 3] + F[q * 3 + 1] * F[t * 3 + 1] + F[q * 3 + 2] * F[t * 3 + 2] > cos) for (let j = 0; j < 3; j++) n[j] += F[q * 3 + j] * A[q]; }
      const l = Math.hypot(...n) || 1; n = n.map((x) => x / l); const uv = m.uv ? [m.uv[v * 3], m.uv[v * 3 + 1], m.uv[v * 3 + 2]] : [0, 0, 0];
      let W = seen.get(P[v]); if (!W) seen.set(P[v], W = []); let o = W.find((q) => att[q * 6] * n[0] + att[q * 6 + 1] * n[1] + att[q * 6 + 2] * n[2] > .93 && Math.abs(att[q * 6 + 3] - uv[0]) < .02 && Math.abs(att[q * 6 + 4] - uv[1]) < .02 && Math.abs(att[q * 6 + 5] - uv[2]) < .5); if (o == null) { W.push(o = pos.length / 3); pos.push(V[v * 3], V[v * 3 + 1], V[v * 3 + 2]); att.push(...n, ...uv); } idx.push(o); } }
  return { pos: new Float32Array(pos), att: new Float32Array(att), idx: new Uint32Array(idx) };
}
function propMesh(p) {       // hélice de dos palas para los tipos antiguos, que no la traen (sólo dibujo)
  const v = [], i = [], R = p.d / 2, n = 9; for (const s of [1, -1]) for (const f of [0, 1]) { const o = v.length / 3; for (let k = 0; k <= n; k++) { const u = .08 + .92 * k / n, w = R * .11 * (Math.sin(Math.PI * Math.min(1, .25 + u * .72)) + .1), a = .9 - .65 * u; for (const e of [-1, 1]) v.push(p.x + e * w * Math.sin(a) + (f ? .8 : -.8), p.y + e * w * Math.cos(a) * s, p.z + s * u * R); } for (let k = 0; k < n; k++) { const a = o + k * 2; f ? i.push(a, a + 1, a + 2, a + 1, a + 3, a + 2) : i.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); } }
  const o = v.length / 3, h = R * .11; v.push(p.x - h * 1.5, p.y, p.z); for (let k = 0; k < 10; k++) v.push(p.x + h * .6, p.y + h * Math.cos(k * Math.PI / 5), p.z + h * Math.sin(k * Math.PI / 5)); for (let k = 0; k < 10; k++) i.push(o, o + 1 + (k + 1) % 10, o + 1 + k); return { k: 'extra', ek: 'prop', v, i, at: [p.x, p.y, p.z], dir: -1 };
}
const tot = [];
for (const id of ids) {
  const r = JSON.parse(fs.readFileSync(`raw/${id}.json`)); if (r.prop) { r.M.push(propMesh(r.prop)); const p = r.prop, x0 = p.x, x1 = r.fw ? p.x - 26 : 0, v = [], i = []; for (const x of [x0, x1]) { const o = v.length / 3; v.push(x, p.y, p.z); for (let k = 0; k < 14; k++) v.push(x, p.y + 14 * Math.cos(k * Math.PI / 7), p.z + 14 * Math.sin(k * Math.PI / 7)); for (let k = 0; k < 14; k++) i.push(o, o + 1 + k, o + 1 + (k + 1) % 14); } for (let k = 0; k < 14; k++) { const a = 1 + k, b = 1 + (k + 1) % 14; i.push(a, b, a + 15, b, b + 15, a + 15); } r.M.push({ k: 'extra', ek: 'motor', v, i, at: [x1, 0, 0] }); }
  const pcs = new Map(), PV = [], pend = [], out = { pos: [], nor: [], uv: [], mat: [], pc: [], idx: [] }; let mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9], T0 = 0;
  { const names = new Map(), tri = [], pn = []; for (const m of r.M) { const g = m.id || 'x' + (m.at || [0]).map(Math.round); if (!names.has(g)) names.set(g, names.size); for (let t = 0; t < m.i.length; t++) { const v = m.i[t] * 3; tri.push(m.v[v], m.v[v + 1], m.v[v + 2]); if (t % 3 === 0) pn.push(names.get(g)); } }
    const o = spawnSync('./vis', { input: Buffer.concat([Buffer.from(new Int32Array([pn.length]).buffer), Buffer.from(new Float32Array(tri).buffer), Buffer.from(new Int32Array(pn).buffer)]), maxBuffer: 1e8 }).stdout; let k = 0; for (const m of r.M) { const I = []; for (let t = 0; t < m.i.length; t += 3) if (o[k++]) I.push(m.i[t], m.i[t + 1], m.i[t + 2]); m.i = I; } }
  const bb = (m) => { let a = 1e9, b = -1e9; for (let i = 1; i < m.v.length; i += 3) { a = Math.min(a, m.v[i]); b = Math.max(b, m.v[i]); } return [a, b]; }, mir = new Set(), skip = new Set();
  for (const m of r.M) if (m.id && /_L/.test(m.id)) { const o = r.M.find((x) => x.k === m.k && x.sk === m.sk && x.id === m.id.replace('_L', '_R')); if (o) { const A = bb(m), B = bb(o); if (Math.abs(A[0] + B[1]) < .6 && Math.abs(A[1] + B[0]) < .6) { skip.add(m); mir.add(o.id); } } }
  r.M = r.M.filter((m) => !skip.has(m));
  for (const m of r.M) {
    const q = soup(m), M = matOf(m); T0 += q.idx.length / 3; if (!q.idx.length) continue;
    const e = ERR * (M === 8 || M === 13 ? 1.6 : M === 10 || M === 9 ? 2 : 1), ex = S.getScale(q.pos, 3), w = (m.uv ? [5, 5, 5, 45, 30, 8] : [4, 4, 4, 0, 0, 0]).map((x) => x / ex);
    let [ix] = S.simplifyWithAttributes(q.idx, q.pos, 3, q.att, 6, w, null, Math.min(12, q.idx.length), e, ['ErrorAbsolute', 'Prune']);
    const g = m.k === 'extra' && m.ek === 'prop' ? 'prop' + PV.length : (m.id || 'x' + (m.at || [0]).map(Math.round));
    if (m.k === 'extra' && m.ek === 'prop') { const at = m.at; PV.push([pcs.size, ...at]); }
    if (!pcs.has(g)) pcs.set(g, { i: pcs.size, mn: [1e9, 1e9, 1e9], mx: [-1e9, -1e9, -1e9], gr: m.group || m.ek }); const pc = pcs.get(g), map = new Map(); 
    if (m.k === 'piece' && m.uv) { const E = new Map(), kp = (v) => [0, 1, 2].map((k) => Math.round(q.pos[v * 3 + k] * 4)).join(); for (let t = 0; t < ix.length; t += 3) for (const [a, b] of [[ix[t], ix[t + 1]], [ix[t + 1], ix[t + 2]], [ix[t + 2], ix[t]]]) { const A = kp(a), B = kp(b), k = A < B ? A + '|' + B : B + '|' + A; const e = E.get(k); if (e) e[2]++; else E.set(k, [a, b, 1]); }
      const L = [...E.values()].filter((e) => e[2] === 1), deg = new Map(), nb = new Map(); for (const e of L) for (const v of [kp(e[0]), kp(e[1])]) { if (!nb.has(v)) nb.set(v, []); nb.get(v).push(e); }
      const done = new Set(); for (const e0 of L) { if (done.has(e0)) continue; const Q = [e0], C = []; done.add(e0); while (Q.length) { const e = Q.pop(); C.push(e); for (const v of [kp(e[0]), kp(e[1])]) for (const f of nb.get(v)) if (!done.has(f)) { done.add(f); Q.push(f); } }
        let len = 0; for (const e of C) len += Math.hypot(...[0, 1, 2].map((k) => q.pos[e[0] * 3 + k] - q.pos[e[1] * 3 + k])); if (len > r.span.def * .06) for (const e of C) pend.push([e[0], e[1], map]); } }
    for (const v of ix) { let o = map.get(v); if (o == null) { map.set(v, o = out.pos.length / 3); const p = [q.pos[v * 3], q.pos[v * 3 + 1], q.pos[v * 3 + 2]]; for (let k = 0; k < 3; k++) { mn[k] = Math.min(mn[k], p[k]); mx[k] = Math.max(mx[k], p[k]); pc.mn[k] = Math.min(pc.mn[k], p[k]); pc.mx[k] = Math.max(pc.mx[k], p[k]); }
        out.pos.push(...p); const a = q.att.subarray(v * 6, v * 6 + 6), s = Math.abs(a[0]) + Math.abs(a[1]) + Math.abs(a[2]) || 1; let ox = a[0] / s, oy = a[1] / s; if (a[2] < 0) [ox, oy] = [(1 - Math.abs(oy)) * (ox < 0 ? -1 : 1), (1 - Math.abs(ox)) * (oy < 0 ? -1 : 1)];
        out.nor.push(Math.round((ox * .5 + .5) * 255), Math.round((oy * .5 + .5) * 255)); out.uv.push(Math.max(0, Math.min(255, Math.round(a[3] * 255))), Math.max(0, Math.min(255, Math.round(a[4] * 255)))); out.mat.push(M + (a[5] < 0 ? 128 : 0)); out.pc.push(pc.i); } out.idx.push(o); }
  }
  const lin = pend.flatMap(([a, b, M]) => [M.get(a), M.get(b)]), nV = out.mat.length, nI = out.idx.length, ext = Math.max(mx[0] - mn[0], mx[2] - mn[2], 2 * Math.max(mx[1], -mn[1])), sc = ext / 16000, c = mn.map((x, k) => (x + mx[k]) / 2);
  if (mir.size) { mx[1] = Math.max(mx[1], -mn[1]); mn[1] = -mx[1]; c[1] = 0; }
  // orden: por bloques (planos de bytes) y con diferencias, para que gzip lo apriete
  const B = []; const zz = (x) => (x << 1) ^ (x >> 31), w16 = (L) => { const lo = [], hi = []; for (const x of L) { const z = zz(x) & 0xffff; lo.push(z & 255); hi.push(z >> 8); } for (const x of lo) B.push(x); for (const x of hi) B.push(x); };
  for (let k = 0; k < 3; k++) { let p = 0; const L = []; for (let i = 0; i < nV; i++) { const q = Math.round((out.pos[i * 3 + k] - c[k]) / sc); L.push(q - p); p = q; } w16(L); }
  const d8 = (A, n) => { for (let k = 0; k < n; k++) { let p = 0; for (let i = k; i < A.length; i += n) { B.push((A[i] - p) & 255); p = A[i]; } } }; d8(out.nor, 2); d8(out.uv, 2); d8(out.mat, 1); d8(out.pc, 1);
  { let hw = 0; const L = []; for (const v of out.idx) { L.push(hw - v); if (v === hw) hw++; } w16(L); } { let p = 0; const L = []; for (const v of lin) { L.push(v - p); p = v; } w16(L); }
  const R = (x) => Math.round(x * 10) / 10, head = { v: nV, i: nI, l: lin.length, s: +sc.toPrecision(6), c: c.map(R), b: [mn.map(R), mx.map(R)], m: [...mir].map((x) => pcs.get(x).i), g: r.gz == null ? null : R(r.gz), p: PV.map((x) => x.map(R)), o: [...pcs.values()].map((q) => q.mn.map((x, k) => R((x + q.mx[k]) / 2))), sp: r.span.def };
  let h = JSON.stringify(head); while ((h.length + 2) % 4) h += ' '; const buf = Buffer.concat([Buffer.from([h.length & 255, h.length >> 8]), Buffer.from(h), Buffer.from(B)]);
  fs.writeFileSync(`../m/${id}.bin`, buf); const gz = zlib.gzipSync(buf, { level: 9 }).length; tot.push(gz); console.log(id, 'tris', T0, '→', nI / 3, 'verts', nV, 'raw', buf.length, 'gz', gz);
}
console.log('total', tot.reduce((a, b) => a + b, 0), 'max', Math.max(...tot));
