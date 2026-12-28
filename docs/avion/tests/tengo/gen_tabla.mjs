// 3 de 3 · Junta lo del taller y los planos → app/static/plane/tengo_data.js y tengo_sil.js.   node gen_tabla.mjs
import { ROOT, SRC, OUT, SZ, EQ, getAf, diseno, crudo, equipo, rejilla, partes, guarda, mueve } from './lib.mjs';
import fs from 'node:fs'; import path from 'node:path';
const [solo, parte, de] = process.argv.slice(2);
const G = partes('taller'), PF = partes('plomofo'), FO = partes('foam'), BA = partes('balsa'), R = Math.round, r3 = (v) => R(v * 1000) / 1000, out = {}, faltan = [];
// empuje ÷ peso que pide cada tipo: [mínimo, bueno]. Los 3D vuelan como un acrobático desde 0,85 (así salen con lo que ya da «Qué comprar»); por debajo de 1,2 se avisa de que no se cuelgan de la hélice
const TW = { trainer: [.5, .75], trainer_low: [.6, .85], easy_pusher: [.4, .6], stol: [.55, .8], bush: [.55, .8], biplane: [.55, .8], bipe_aero: [.9, 1.2], triplane: [.6, .9], parasol: [.5, .7], gull: [.55, .75], golden_racer: [.65, .9], glider: [.35, .5], motoglider: [.4, .55], sailplane_v: [.35, .5], sailplane_t: [0, 0], sport: [.7, 1], warbird: [.65, .9], warbird_gull: [.65, .9], pylon: [.7, 1], aero3d: [.85, 1.5], profile3d: [.85, 1.5], jet_edf: [.6, .8], delta_edf: [.6, .8], jet_twin_tail: [.6, .8], canard: [.6, .85], tandem: [.55, .8], twin_boom: [.5, .7], twin_body: [.55, .75], delta_prop: [.65, .9], fw_zagi: [.55, .8], fw_glider: [0, 0], twin: [.55, .75], cargo: [.45, .6], airliner: [.45, .6], amphibian: [.65, .85], seaplane: [.6, .8], floatplane: [.65, .85], survey: [.4, .55] };
/* los tamaños que hacen falta para que la recta (en logaritmos) no se aparte más de `tol`: así la tabla pesa poco */
function elige(P, tol) {
  const at = (K, s) => { let i = 1; while (i < K.length - 1 && s > K[i][0]) i++; const [a, u] = K[i - 1], [b, v] = K[i]; return Math.exp(Math.log(u) + Math.log(s / a) / Math.log(b / a) * Math.log(v / u)); };
  if (P.length < 3) return P; let K = [P[0], P.at(-1)];
  for (;;) { let w = tol, m = null; for (const p of P) { const e = Math.abs(at(K, p[0]) / p[1] - 1); if (e > w) { w = e; m = p; } } if (!m) return K; K = [...K, m].sort((a, b) => a[0] - b[0]); }
}
/* lo mismo para el plomo: de los tamaños calculados, los que hacen falta para no apartarse más de 25 ‰ del peso seco en ninguna casilla de la rejilla */
function pocos(L) {
  if (L.length < 3) return L; let K = [L[0], L.at(-1)];
  for (;;) { let w = 40, m = null; for (const p of L) { let i = 1; while (i < K.length - 1 && p.s > K[i].s) i++; const a = K[i - 1], b = K[i], u = Math.log(p.s / a.s) / Math.log(b.s / a.s); p.L.forEach((q, j) => { const e = Math.abs((1 - u) * a.L[j][2] / a.dry + u * b.L[j][2] / b.dry - q[2] / p.dry) * 1000; if (e > w) { w = e; m = p; } }); } if (!m) return K; K = [...K, m].sort((a, b) => a.s - b.s); }
}
const cinco = (L) => { const n = L.length; return n <= 5 ? L : [0, 1, 2, 3, 4].map((i) => L[R(i * (n - 1) / 4)]); };
// ‰ del peso seco, de 5 en 5: + morro, − cola; se le suma 9000 si la batería no cabe
const pack = (L, dry) => L.map(([, , m, cabe]) => { const v = Math.max(-4000, Math.min(4000, 5 * R(m / dry * 200))); return cabe ? v : 9000 + v; });
const media = (V) => R(V.reduce((a, b) => a + b, 0) / V.length * 1e4);

/* el plomo en foamboard: la cuenta de la página sobre los planos de cada tamaño. Es lo lento: tabla.py lo reparte con «plomo <parte> <de>» */
function foam(T) {
  const rows = G[T.id].rows, nm = rows[0].nm, F = Object.entries(FO).filter(([k, v]) => k.startsWith(T.id + '|') && v.items).map(([k, v]) => [+k.split('|')[1], v]).sort((a, b) => a[0] - b[0]); if (F.length < 3) return null;
  const suyo = new Map(), mk = (s, f, mio) => { const d = diseno(T.id, s, mio ? { mio } : {}); return [d, EQ.equilibrio(d, { getAf, T: SZ.assistOf(d).T, method: 'foamboard', items: mio ? mueve(f.items, suyo.get(s) || suyo.set(s, diseno(T.id, s)).get(s), d) : f.items, wall: f.wall })]; };
  const seco = F.map(([s, f]) => { const [, B] = mk(s, f); return [s, B.M - B.E.total]; }), pr = (s) => { let r = rows[0]; for (const q of rows) if (Math.abs(q.s - s) < Math.abs(r.s - s)) r = q; return r.prop * s / r.s; };
  return { seco, L: cinco(F).map(([s, f]) => { const dry = seco.find((x) => x[0] === s)[1]; return { s, dry, L: rejilla(T).map(([b, q]) => { const [d, B] = mk(s, f, equipo(dry, b, q, T, nm, pr(s), rows[0].nb)), c = crudo(d, B); return [b, q, c.m, B.cabe ? 1 : 0, c.k1, c.k2]; }) }; }) };
}
if (solo === 'plomo') { const o = {}; SZ.TYPES.forEach((T, i) => { if (i % +de === +parte) o[T.id] = foam(T); }); guarda(`plomofo_${parte}.json`, o); process.exit(0); }

for (const T of SZ.TYPES) {
  const o = G[T.id]; if (!o) { faltan.push(T.id); continue; }
  const rows = o.rows, def = rows.find((r) => r.s === T.span.def), nm = def.nm, M = def.lwpla + def.std;
  const e = out[T.id] = { l: { g: 0, b: 1, y: 2, r: 3 }[T.lvl], z: [T.span.min, T.span.def, T.span.max], s: rows.map((r) => r.s), nm, ...(def.nb ? { nb: def.nb } : {}), ns: def.ns, k: T.engines === 'none' ? 'none' : T.prop === 0 ? 'edf' : 'prop', tw: TW[T.id], wk: R((T.wkg || 0) * (T.thr || 0)), min: T.minutes || 0,
    S: rows.map((r) => R(r.S * 10) / 10), in: rows.map((r) => R(r.prop / 12.7) / 2), vs: r3(def.stall / Math.sqrt(M / def.S)), M: R(M), g: { lw: rows.map((r) => R(r.lwpla)), pla: rows.map((r) => R(r.pla)) }, q: {}, u: {}, h: {} };
  const no = {}; for (const r of rows) for (const [b, v] of Object.entries(r.fit)) if (v) no[b] = Math.min(no[b] || 9999, r.s); if (Object.keys(no).length) e.bed = no;
  const plomo = (mat, L0) => { const L = pocos(L0); e.h[mat] = L.map((q) => q.s); e.q[mat] = L.map((q) => pack(q.L, q.dry)); const Z = L.flatMap((q) => q.L); e.u[mat] = [media(Z.map((z) => z[4])), media(Z.map((z) => z[5]))]; };
  plomo('lw', o.lead);
  // foamboard: el peso de los planos a cada tamaño; el plomo, con la cuenta de la página sobre esos planos
  const f = PF[T.id] || foam(T); if (f) { const K = elige(f.seco, 0.012); e.fs = K.map((x) => x[0]); e.g.fo = K.map((x) => R(x[1])); plomo('fo', f.L); }
  // balsa: ya viene con su plomo (mech3d/balsa_mass.py lo pide entero, sin intervalo)
  const W = Object.entries(BA).filter(([k, v]) => k.startsWith(T.id + '|') && v.dry).map(([k, v]) => [+k.split('|')[1], v]).sort((a, b) => a[0] - b[0]);
  if (W.length) {
    const K0 = W.length > 1 ? elige(W.map(([s, v]) => [s, v.dry]), 0.012) : [[W[0][0], W[0][1].dry], [W[0][0] + 1, W[0][1].dry * 1.002]], B2 = new Set([...K0, ...(W.length > 1 ? elige(W.map(([s, v]) => [s, v.tope]), 0.02) : [])].map((x) => x[0])), K = W.length > 1 ? W.filter((x) => B2.has(x[0])).map(([s, v]) => [s, v.dry]) : K0, tp = (s) => (W.find((x) => x[0] === s) || W[0])[1].tope; e.bs = K.map((x) => x[0]); e.bm = K.map((x) => tp(x[0])); e.g.ba = K.map((x) => R(x[1]));
    const X = W.filter((x) => x[1].L); plomo('ba', (X.length > 1 ? X : [X[0], X[0]]).map(([s, v], i) => ({ s: X.length > 1 ? s : s + i, dry: v.dry, L: v.L.map(([b, f, m]) => [b, f, m, 1, 0, 0]) })));
    const hay = new Set(W.map((x) => x[0])), no = []; for (let s = Math.ceil(W[0][0] / 50) * 50; s < W.at(-1)[0]; s += 50) if (!hay.has(s)) no.push(s); if (no.length) e.bx = no;      // tamaños de en medio que en balsa no salen
  }
}
if (faltan.length || !Object.keys(FO).length || !Object.keys(BA).length) { console.error('faltan datos:', faltan.join() || 'planos', '· mira', OUT); process.exit(2); }
const igual = (a, b) => a && b && a.join() === b.join(); for (const e of Object.values(out)) for (const m of ['lw', 'fo', 'ba']) if (igual(e.h[m], m === 'lw' ? e.s : m === 'fo' ? e.fs : e.bs)) delete e.h[m];
fs.writeFileSync(path.join(SRC, 'tengo_data.js'), '// Hecho por docs/avion/tests/tengo/tabla.py con los mismos cálculos del taller. No editar a mano.\nexport const TIPOS = ' + JSON.stringify(out).replace(/"(\w+)":/g, '$1:') + ';\n');
// siluetas de la portada (S.json) con el dibujo de draw.js y los nombres de P.json: para enseñar los aviones sin cargar el taller
const HM = path.join(ROOT, 'docs/avion/home'), lee = (f) => fs.readFileSync(path.join(HM, f), 'utf8'), S = JSON.parse(lee('S.json')), P = JSON.parse(lee('P.json'));
fs.writeFileSync(path.join(SRC, 'tengo_sil.js'), '// Hecho por docs/avion/tests/tengo/tabla.py desde docs/avion/home (S.json, P.json, draw.js). No editar a mano.\nconst S = ' + JSON.stringify(S) + ';\nexport const by = ' + JSON.stringify(Object.fromEntries(P.map(([id, en, es, c, l, , , , col, s]) => [id, { en, es, l, c: col, s }]))) + ';\n' + lee('draw.js').replace(/id="k\$/g, 'id="tgk$').replace(/url\(#k\$/g, 'url(#tgk$').replace(/id="w\$/g, 'id="tgw$').replace(/url\(#w\$/g, 'url(#tgw$') + '\nexport { svg };\n');
console.log(Object.keys(out).length, 'aviones ·', fs.statSync(path.join(SRC, 'tengo_data.js')).size, 'bytes · sin foamboard:', Object.entries(out).filter(([, e]) => !e.g.fo).map((x) => x[0]).join() || 'ninguno', '· en balsa:', Object.entries(out).filter(([, e]) => e.g.ba).map((x) => x[0]).join());
