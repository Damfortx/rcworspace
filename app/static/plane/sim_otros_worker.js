// Taller de aviones RC — simulador, volar con amigos: la forma del avión de otra persona, calculada fuera de la página (un avión son de 50 a 200 ms seguidos: en pleno vuelo, un tirón).
// Aquí dentro geom.js, bodygeo.js y compañía son copias propias: sus cachés y «el último lector de perfiles» (useAf) no se mezclan con los del taller. Y si un diseño ajeno
// lo dejara colgado, la escena lo cierra y dibuja una silueta. También se puede importar (navegador sin módulos en un worker, pruebas en node): hace(…) es la misma cuenta.
//   → {n, d: diseño, af: {id: perfil}, celda: mm}   ← {hola} · {n, r} · {n, e}
import { buildPreview, fillDefaults, isFW, clamp } from './geom.js?v=3';
import { designExtras } from './prevfeat.js?v=3';
import { useAf } from './bodygeo.js?v=1';
import { nacaCode, naca4, resample } from './airfoil.js?v=2';
import { cleanDesign } from './share.js?v=1';
import { assistOf } from './sizing.js?v=3';
import { equilibrio } from './equilibrio.js?v=1';
import { modelo } from './sim_modelo.js?v=1';

const MANDO = new Set(['aileron', 'elevator', 'rudder', 'elevon', 'flap', 'flaperon', 'spoiler']), EXTRA = new Set(['prop', 'edf', 'tube', 'wire', 'axle', 'motor']);
/* los perfiles que pide un diseño (la escena los trae y los manda ya leídos) */
export const limpio = (d) => fillDefaults(cleanDesign(d));
export const perfilesDe = (d) => [...new Set(['wing', 'wing2', 'wing3', 'htail', 'vtail', 'winglets', 'fin', 'fins'].flatMap((k) => (d[k] ? [d[k].airfoil, d[k].tip_airfoil] : [])).filter((x) => typeof x === 'string' && x))];

/* Varias mallas en una, con los puntos que caen en la misma casilla (celda mm) y miran al mismo lado hechos uno solo: el dibujo del taller lleva unos 90.000 triángulos por avión,
   pensados para verlo de cerca. Las aristas se quedan, porque a cada lado miran distinto. celda 0: sólo se juntan */
export function junta(mallas, celda = 0) {
  const P = [], N = [], U = [], C = [], I = [], uv = mallas.every((m) => m.uv && m.uv.length === m.v.length), donde = new Map(), T = new Set(); let n = 0;
  for (const m of mallas) {
    const v = m.v, ix = m.i, k0 = v.length / 3, nor = new Float32Array(v.length), va = new Int32Array(k0);
    for (let t = 0; t < ix.length; t += 3) { const a = 3 * ix[t], b = 3 * ix[t + 1], c = 3 * ix[t + 2], ux = v[b] - v[a], uy = v[b + 1] - v[a + 1], uz = v[b + 2] - v[a + 2], wx = v[c] - v[a], wy = v[c + 1] - v[a + 1], wz = v[c + 2] - v[a + 2], x = uy * wz - uz * wy, y = uz * wx - ux * wz, z = ux * wy - uy * wx; for (const q of [a, b, c]) { nor[q] += x; nor[q + 1] += y; nor[q + 2] += z; } }
    for (let i = 0; i < k0; i++) {
      const q = 3 * i, l = Math.hypot(nor[q], nor[q + 1], nor[q + 2]) || 1, x = nor[q] / l, y = nor[q + 1] / l, z = nor[q + 2] / l; let j;
      if (celda) { const k = `${Math.round(v[q] / celda)},${Math.round(v[q + 1] / celda)},${Math.round(v[q + 2] / celda)},${Math.round(x * 1.3)}${Math.round(y * 1.3)}${Math.round(z * 1.3)}${uv ? ',' + Math.round(m.uv[q + 2]) : ''}`; j = donde.get(k); if (j === undefined) donde.set(k, j = n); }
      else j = n;
      if (j === n) { n++; P.push(0, 0, 0); N.push(0, 0, 0); C.push(0); if (uv) U.push(m.uv[q], m.uv[q + 1], m.uv[q + 2]); }
      P[3 * j] += v[q]; P[3 * j + 1] += v[q + 1]; P[3 * j + 2] += v[q + 2]; N[3 * j] += x; N[3 * j + 1] += y; N[3 * j + 2] += z; C[j]++; va[i] = j;
    }
    for (let t = 0; t < ix.length; t += 3) { const a = va[ix[t]], b = va[ix[t + 1]], c = va[ix[t + 2]]; if (a === b || b === c || a === c) continue; if (celda && n < 131072) { const s = [a, b, c].sort((p, q) => p - q), k = (s[0] * 131072 + s[1]) * 131072 + s[2]; if (T.has(k)) continue; T.add(k); } I.push(a, b, c); }
  }
  for (let j = 0; j < n; j++) { const l = Math.hypot(N[3 * j], N[3 * j + 1], N[3 * j + 2]) || 1; for (let k = 0; k < 3; k++) { P[3 * j + k] /= C[j]; N[3 * j + k] /= l; } }
  return { v: Float32Array.from(P), n: Float32Array.from(N), ...(uv ? { uv: Float32Array.from(U) } : {}), i: n > 65535 ? Uint32Array.from(I) : Uint16Array.from(I) };
}

/* la sombra: el avión visto desde arriba, en una cuadrícula pequeña y con el borde suave → {n, a: opacidad 0-255, x0, x1, y0, y1} mm del diseño */
export function sombra(mallas, n = 96) {
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity; for (const m of mallas) for (let i = 0; i < m.v.length; i += 3) { x0 = Math.min(x0, m.v[i]); x1 = Math.max(x1, m.v[i]); y0 = Math.min(y0, m.v[i + 1]); y1 = Math.max(y1, m.v[i + 1]); } if (!(x1 > x0 && y1 > y0)) return null;
  const mx = (x1 - x0) * 0.06, my = (y1 - y0) * 0.06; x0 -= mx; x1 += mx; y0 -= my; y1 += my; const sx = n / (x1 - x0), sy = n / (y1 - y0); let a = new Float32Array(n * n);
  for (const m of mallas) for (let t = 0; t < m.i.length; t += 3) {
    const [ax, ay, bx, by, cx, cy] = [0, 1, 2].flatMap((k) => { const q = 3 * m.i[t + k]; return [(m.v[q] - x0) * sx, (m.v[q + 1] - y0) * sy]; }), D = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay); if (Math.abs(D) < 1e-6) continue;
    const i0 = Math.max(0, Math.floor(Math.min(ax, bx, cx))), i1 = Math.min(n - 1, Math.ceil(Math.max(ax, bx, cx))), j0 = Math.max(0, Math.floor(Math.min(ay, by, cy))), j1 = Math.min(n - 1, Math.ceil(Math.max(ay, by, cy)));
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) { const px = i + 0.5, py = j + 0.5, u = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / D, w = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / D; if (u >= -0.02 && w >= -0.02 && u + w <= 1.02) a[j * n + i] = 255; }
  }
  for (const [di, dj] of [[1, 0], [0, 1]]) { const b = new Float32Array(n * n); for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { let s = 0; for (let k = -1; k <= 1; k++) { const p = i + k * di, q = j + k * dj; if (p >= 0 && p < n && q >= 0 && q < n) s += a[q * n + p]; } b[j * n + i] = s / 3; } a = b; }
  return { n, a: Uint8Array.from(a), x0, x1, y0, y1 };
}

/* → {piezas, extras, cg, medio (mm), sombra, tri}. Cada pieza, como las de buildPreview (id, group, kind, side, ctrl, mesh, sub), con lo quieto ya junto por grupos; un mando trae q: su parte del modelo de vuelo (para pide()) */
export function hace(diseño, af, celda = 0) {
  const d = limpio(diseño), M = new Map(), getAf = (id) => { id = id || 'naca:0012'; if (af && Object.hasOwn(af, id)) return af[id]; if (!M.has(id)) M.set(id, resample(naca4(nacaCode(id) || nacaCode(id, true) || '2412'))); return M.get(id); };
  const antes = useAf(); try {
    const pv = buildPreview(d, getAf).pieces, P = pv.filter((p) => p.mesh && p.mesh.i.length && !/_key$/.test(p.id || '')); if (!P.length) throw new Error('sin piezas');
    let cg = [+d.wing.x + 60, 0, +d.wing.z || 0], Q = {}; try { const Mo = modelo(d, { getAf, balance: equilibrio(d, { getAf, T: (assistOf(d) || {}).T, pieces: isFW(d) ? pv : null }) }); if (Mo && Mo.cg.every(Number.isFinite)) { cg = [Mo.cg[0], Mo.cg[1] || 0, Mo.cg[2] || 0]; Q = Mo.mandos || {}; } } catch { /* sin modelo: se dibuja igual, con los mandos quietos */ }
    const ids = Object.keys(Q), de = (c) => { const l = c.side > 0 ? 'R' : c.side < 0 ? 'L' : 'C', f = c.ctrl || c.group; return [`${c.kind}.${f}.${l}`, `${c.kind}.${f}.C`, `${c.kind}.${f}.R`].find((x) => Q[x]) || ids.find((x) => x.startsWith(c.kind + '.') && x.endsWith('.' + l) && Q[x].tipo === c.group) || ids.find((x) => x.startsWith(c.kind + '.') && x.endsWith('.' + l)) || ids.find((x) => x.startsWith(c.kind + '.')); };      // (como gradosDe en sim_ui.js)
    const quietas = new Map(), sub = new Map(), piezas = [];
    for (const p of P) {
      if (MANDO.has(p.group)) { const q = Q[de(p)]; piezas.push({ id: p.id, group: p.group, kind: p.kind, side: p.side || 0, ctrl: p.ctrl || null, mesh: junta([p.mesh], celda), sub: (p.sub || []).map((x) => ({ kind: x.kind, mesh: junta([x.mesh], celda) })), q: q ? { mix: q.mix, diff: q.diff, rango: q.rango, tabla: q.tabla, eje: q.bisagra && q.bisagra.a && q.bisagra.e ? { a: [...q.bisagra.a], e: [...q.bisagra.e] } : null } : null }); continue; }
      const k = `${p.group}|${p.kind}|${!!(p.mesh.uv && p.mesh.uv.length === p.mesh.v.length)}`; if (!quietas.has(k)) quietas.set(k, { p, L: [] }); quietas.get(k).L.push(p.mesh); for (const x of p.sub || []) { if (!sub.has(x.kind)) sub.set(x.kind, []); sub.get(x.kind).push(x.mesh); }
    }
    let uno = true; for (const { p, L } of quietas.values()) { piezas.push({ id: p.group, group: p.group, kind: p.kind, side: 0, ctrl: null, mesh: junta(L, celda), sub: uno ? [...sub].map(([kind, m]) => ({ kind, mesh: junta(m, celda) })) : [] }); uno = false; }
    const EX = designExtras(d, getAf).filter((e) => EXTRA.has(e.kind) && e.mesh && e.mesh.i.length), fijo = new Map(), extras = [];
    for (const e of EX) if (e.kind === 'prop') extras.push({ kind: 'prop', x: +e.x || 0, y: +e.y || 0, z: +e.z || 0, d: +e.d || 0, prop_d: +e.prop_d || 0, dir: +e.dir || -1, mesh: junta([e.mesh]) }); else { if (!fijo.has(e.kind)) fijo.set(e.kind, []); fijo.get(e.kind).push(e.mesh); }
    for (const [kind, L] of fijo) extras.push({ kind, mesh: junta(L, celda / 2) });
    const mallas = piezas.map((p) => p.mesh).filter((m) => m.i.length); let y1 = +d.wing.span / 2 || 500; for (const m of mallas) for (let i = 1; i < m.v.length; i += 3) y1 = Math.max(y1, Math.abs(m.v[i]));
    return { d, piezas: piezas.filter((p) => p.mesh.i.length), extras, cg, medio: clamp(y1, 50, 5000), sombra: sombra(mallas), tri: [...mallas, ...extras.map((e) => e.mesh)].reduce((a, m) => a + m.i.length / 3, 0) };
  } finally { if (antes) useAf(antes); }
}

if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  self.onmessage = ({ data: { n, d, af, celda } }) => {
    try { const r = hace(d, af, celda), T = []; for (const m of [...r.piezas.flatMap((p) => [p.mesh, ...p.sub.map((x) => x.mesh)]), ...r.extras.map((e) => e.mesh)]) T.push(m.v.buffer, m.n.buffer, m.i.buffer, ...(m.uv ? [m.uv.buffer] : [])); if (r.sombra) T.push(r.sombra.a.buffer); self.postMessage({ n, r }, T); }
    catch (e) { self.postMessage({ n, e: String((e && e.message) || e) }); }
  };
  self.postMessage({ hola: 1 });
}
