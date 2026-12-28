// Taller de aviones v3 — pruebas de la geometría de la página (geom.js, bodygeo.js, aero.js, paint.js, catalog.js) con node.
//   1) paridad con el servidor: puntos de TODAS las formas de ala, colas y fuselajes (≤ 0,05 mm), cortes, mandos y datos de vuelo;
//   2) regresión: las 5 plantillas de siempre dan exactamente lo mismo que la copia de antes de v3;
//   3) sanidad: mallas sin NaN, ids sin repetir, siluetas, avisos con «Arreglar» que arreglan, y tiempos de la vista previa.
// Uso: node docs/avion/tests/test_v3_page_geo.mjs [par|reg|san|all] [--quick]    (la carpeta temporal se borra al acabar)
import { cpSync, mkdtempSync, mkdirSync, writeFileSync, rmSync, readFileSync, existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir, loadavg, cpus } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..'), WHAT = process.argv[2] && !process.argv[2].startsWith('--') ? process.argv[2] : 'all';
const base = process.env.TMP_V3 || tmpdir(); mkdirSync(base, { recursive: true });
const TMP = mkdtempSync(path.join(base, 'v3geo-'));
process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
async function load(src, name, mods) {                              // copia los módulos como paquete ES (node no acepta .js con import sin package.json)
  const dst = path.join(TMP, name); mkdirSync(dst); cpSync(src, dst, { recursive: true }); writeFileSync(path.join(dst, 'package.json'), '{"type":"module"}');
  const out = {}; for (const [k, f] of Object.entries(mods)) { const [file, q] = f.split('?'); out[k] = await import(pathToFileURL(path.join(dst, file)).href + (q ? '?' + q : '')); } return out;
}
const M = { g: 'geom.js?v=3', a: 'airfoil.js?v=2', p: 'prevfeat.js?v=3', b: 'bodygeo.js?v=1', c: 'catalog.js?v=1', s: 'paint.js?v=1' };
const N = await load(path.join(ROOT, 'app/static/plane'), 'new', M), { g, b: B } = N;
const DESIGNS = JSON.parse(readFileSync(path.join(HERE, 'v3_designs.json'), 'utf8'));
const store = (A) => { const c = new Map(); return (id) => { if (!c.has(id)) { const code = A.nacaCode(id, false), f = path.join(ROOT, 'data/airfoils', id + '.dat'); c.set(id, !code && existsSync(f) ? A.resample(parseDat(readFileSync(f, 'latin1'), A)) : A.resample(A.naca4(A.nacaCode(id, true) || '2412'))); } return c.get(id); }; };
function parseDat(txt) { const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) P.shift(); return P; }
const getAf = store(N.a);
let ok = 0, bad = 0; const fails = [];
const chk = (c, msg) => { if (c) ok++; else { bad++; if (fails.length < 60) fails.push(msg); } };

// ------------------------------------------------------------------ 1) paridad con el servidor
// perfiles: el servidor manda los suyos ya remuestreados; aquí se comparan formas con perfiles NACA (idénticos en los dos lados)
const NACA = { 'clarky-il': 'naca:4412', 'sd7037-il': 'naca:2410', 'e387-il': 'naca:2409', 'naca2412-il': 'naca:2412', 'naca4412-il': 'naca:4412', 'n0012-il': 'naca:0012' };
const naca = (d) => JSON.parse(JSON.stringify(d), (k, v) => ((k === 'airfoil' || k === 'tip_airfoil') && NACA[v] ? NACA[v] : v));
function variants() {                                               // cada forma de ala, punta, cola y fuselaje por separado, con giros e incidencias
  const V = {}, wing = { airfoil: 'naca:2412', span: 1000, root_chord: 210, tip_chord: 120, sweep: 45, dihedral: 4, twist: -2.5, x: 190, z: 20 }, h = { on: true, airfoil: 'naca:0009', span: 380, root_chord: 120, tip_chord: 80, sweep: 25, x: 660, z: 14 }, v = { on: true, airfoil: 'naca:0009', height: 150, root_chord: 130, tip_chord: 70, sweep: 55, x: 650, z: 18 };
  const P2 = [{ y: 130, chord: 200, x: 8, dihedral: 12 }, { y: 300, chord: 165, x: 30, dihedral: 0 }];
  for (const [n, o] of Object.entries({ trap: {}, panels: { shape: 'panels', panels: P2 }, panels_min: { shape: 'panels', panels: [{ y: 250 }, { y: 256, chord: 100 }, { y: 400, dihedral: -5 }] }, elliptic: { shape: 'elliptic', ell_ref: 0.4, sweep: 12 }, delta: { shape: 'delta', sweep: 300, tip_chord: 40, root_chord: 330 }, round: { tip: 'round' }, raked: { tip: 'raked' }, panels_round: { shape: 'panels', panels: P2, tip: 'round' }, panels_tip: { shape: 'panels', panels: [{ y: 480, chord: 140, dihedral: 9 }], tip: 'raked' }, inc: { incidence: 3 }, gull_inc: { shape: 'panels', panels: P2, dihedral: -9, incidence: -2.5, tip: 'round' } })) {
    V['ala_' + n] = { wing: { ...wing, ...o }, htail: { ...h, ...(o.shape !== 'delta' ? { shape: o.shape, tip: o.tip, incidence: o.incidence ? -1.5 : 0 } : {}) }, vtail: v };
  }
  for (const [n, t, x] of [['t', { type: 't' }], ['cruz', { type: 'cruciform' }], ['cruz_z', { type: 'cruciform' }, { htail: { ...h, z: 70 } }], ['v', { type: 'v', vangle: 41 }], ['v_def', { type: 'v' }], ['inv_v', { type: 'inv_v', vangle: 30 }], ['twin', { type: 'twin', fin_y: 90, cant: 18 }], ['twin_auto', { type: 'twin', cant: -12, ventral: 0.2 }], ['h', { type: 'h', ventral: 0.35 }], ['h_dih', { type: 'h' }, { htail: { ...h, dihedral: 6 } }], ['none', { type: 'none', fins: 1 }], ['none2', { type: 'none', fins: 2, fin_y: 150, cant: 10 }], ['ventral', { type: 'conventional', ventral: 0.25 }]]) V['cola_' + n] = { wing, htail: h, vtail: v, tail: t, ...(x || {}) };
  for (const k of Object.keys(N.c.catalog.fuselages)) V['fus_' + k] = { wing, htail: h, vtail: v, fuselage: { on: true, kind: k, length: k === 'pod_boom' || k === 'twin_boom' ? 360 : 820, width: k === 'profile' ? 12 : 92, height: 112, wall: 0.8, nose: 140 } };
  for (const [n, e] of [['none', 'none'], ['pusher', 'pusher'], ['edf', 'edf'], ['twin', 'twin'], ['pylon', 'pylon']]) V['motor_' + n] = { wing, htail: h, vtail: v, fuselage: { on: true, kind: 'sport', length: 820, width: 92, height: 104, wall: 0.8 }, engines: { layout: e } };
  V.motor_quad_ala_gruesa = { wing: { ...wing, airfoil: 'naca:4415', span: 1400, root_chord: 270, tip_chord: 200 }, htail: h, vtail: v, fuselage: { on: true, kind: 'cargo', length: 1000, width: 130, height: 140, wall: 0.8 }, engines: { layout: 'quad' }, gear: { kind: 'tricycle' } };
  V.motor_clasico = { wing, htail: h, vtail: v, engines: { layout: 'none' } };
  V.fus_libre = { wing, htail: h, vtail: v, fuselage: { on: true, kind: 'sport', length: 700, width: 80, height: 100, sections: [{ x: 0, w: 0.5, top: 0.2, bot: 0.3, nt: 2, nb: 3 }, { x: 0.3, w: 1, top: 0.6, bot: 0.4, nt: 3, nb: 2 }, { x: 0.6, w: 0.9, top: 0.5, bot: 0.4, nt: 2.5, nb: 2, zc: 0.05 }, { x: 0.6, w: 0.8, top: 0.5, bot: 0.3, nt: 2.5, nb: 2 }, { x: 1, w: 0.2, top: 0.2, bot: 0.05, nt: 2, nb: 2 }] } };
  for (const r of ['upper', 'lower', 'tandem', 'canard']) V['ala2_' + r] = { wing, htail: h, vtail: v, wing2: { on: true, role: r } };
  V.ala3 = { wing, htail: h, vtail: v, wing2: { on: true, role: 'upper', z: 230 }, wing3: { on: true } };
  return V;
}
async function parity() {
  const V = { ...Object.fromEntries(Object.entries(DESIGNS).map(([k, d]) => [k, naca(d)])), ...variants(), ...Object.fromEntries(g.TEMPLATES.filter((t) => t.patch.type !== 'flying_wing').map((t) => ['v2_' + t.id, naca(g.fromTemplate(t.id))])) };
  const fi = path.join(TMP, 'd.json'), fo = path.join(TMP, 'r.json'); writeFileSync(fi, JSON.stringify(V));
  console.log(execFileSync(path.join(ROOT, '.venv/bin/python'), [path.join(HERE, 'v3_ref.py'), fi, fo], { encoding: 'utf8', maxBuffer: 1 << 28 }).trim());
  const R = JSON.parse(readFileSync(fo, 'utf8')); let mS = 0, mF = 0, nS = 0, nF = 0, mC = 0, nC = 0; const worst = { S: '', F: '' };
  for (const [k, d0] of Object.entries(V)) {
    const r = R[k]; if (r.error) { chk(false, `${k}: el servidor falla: ${r.error}`); continue; }
    const d = g.fillDefaults(d0);
    chk(g.isV3(d) === r.v3, `${k}: isV3 ${g.isV3(d)} ≠ ${r.v3}`);
    const kinds = [...new Set(r.surf.map((q) => q[0]))]; chk(JSON.stringify(kinds) === JSON.stringify(g.surfKinds(d)), `${k}: superficies ${g.surfKinds(d)} ≠ ${kinds}`);
    for (const [kind, t, xa, sd, x, y, z] of r.surf) { if (!g.isOn(d, kind)) continue; const S = g.surf(d, kind), p = g.surfPoint(S, t, xa, N.a.zAt(g.sectionRes(d, kind, t, getAf), xa, sd)), e = Math.hypot(p[0] - x, p[1] - y, p[2] - z); nS++; if (e > mS) { mS = e; worst.S = `${k}/${kind} t=${t}`; } chk(e <= 0.05, `${k} ${kind} t=${t} xa=${xa} ${sd}: ${e.toFixed(3)} mm`); }
    for (const [X, a, y, z] of r.fus) { const q = g.fusePoint(g.fuseDims(d, X), a), e = Math.hypot(q[0] - y, q[1] - z); nF++; if (e > mF) { mF = e; worst.F = `${k} X=${X}`; } chk(e <= 0.05, `${k} fuselaje X=${X}: ${e.toFixed(3)} mm`); }
    for (const [kind, c] of Object.entries(r.cuts)) { const a = g.cutsOf(d, kind); chk(a.length === c.length && a.every((v, i) => Math.abs(v - c[i]) < 0.5), `${k} cortes ${kind}: ${a} ≠ ${c}`); }
    for (const [kind, c] of Object.entries(r.ctrl)) { const a = g.ctrlList(d, kind, getAf).map((q) => [q.sa, q.sb, q.hinge]); chk(a.length === c.length, `${k} mandos ${kind}: ${JSON.stringify(a)} ≠ ${JSON.stringify(c)}`); if (a.length === c.length) a.forEach((q, i) => { const e = Math.max(Math.abs(q[0] - c[i][0]), Math.abs(q[1] - c[i][1])); nC++; mC = Math.max(mC, e); chk(e <= 3.5 && Math.abs(q[2] - c[i][2]) < 0.011, `${k} mando ${kind} ${i}: ${q.map((v) => v.toFixed(1))} ≠ ${c[i]}`); }); }
    stats(k, d, r.stats);
    place(k, d, r.place || {});
  }
  console.log(`superficies: ${nS} puntos, máx ${mS.toFixed(4)} mm (${worst.S}) · fuselajes: ${nF} puntos, máx ${mF.toFixed(4)} mm (${worst.F}) · mandos: ${nC}, máx ${mC.toFixed(2)} mm`);
}
function stats(k, d, r) {
  const s = g.stats(d), T = [['wing_area_dm2', s.S_dm2, .011], ['aspect_ratio', s.AR, .011], ['mac', s.MAC, .11], ['mac_x', s.x_le_MAC, .11], ['mac_y', s.y_MAC, .11], ['cg_x', s.cg_x, .11], ['cg_min', s.cg_min, .11], ['cg_max', s.cg_max, .11], ['wing_loading', s.loading, .11], ['htail_area_dm2', s.Sh_dm2, .011], ['lh', s.lh, .11], ['vh', s.Vh, .0011], ['vtail_area_dm2', s.Sv_dm2, .011], ['lv', s.lv, .11], ['vv', s.Vv, .00011],
    ['np_x', s.np_x, .11], ['static_margin', s.static_margin, .0021], ['mac_ref', s.mac_ref, .11], ['x_ref', s.x_ref, .11], ['s_total_dm2', s.s_total_dm2, .011], ['cubic_loading', s.cubic_loading, .011], ['stall_kmh', s.stall_kmh, .11], ['vc', s.vc, .0011], ['prop_clearance', s.prop_clearance, .3]];
  for (const [n, v, tol] of T) { if (!(n in r) && v == null) continue; chk(r[n] == null ? v == null : v != null && Math.abs(v - r[n]) <= tol, `${k} stats.${n}: ${v} ≠ ${r[n]}`); }
  chk(s.layout === r.layout, `${k} layout ${s.layout} ≠ ${r.layout}`); chk(s.cubic_level === r.cubic_level, `${k} cubic_level`); chk(JSON.stringify(s.sm_range) === JSON.stringify(r.sm_range), `${k} sm_range`);
  chk((s.surfaces || []).length === r.surfaces.length, `${k} surfaces`); (s.surfaces || []).forEach((q, i) => { const w = r.surfaces[i] || {}; chk(q.kind === w.kind && q.role === w.role && Math.abs(q.S_dm2 - w.S_dm2) <= .011 && Math.abs(q.a - w.a) <= .0011 && Math.abs(q.k - w.k) <= .0011 && Math.abs(q.x25 - w.x25) <= .11, `${k} surfaces[${i}]: ${JSON.stringify(q)} ≠ ${JSON.stringify(w)}`); });
}
const PLACE = {                                                      // colocación de motores, góndolas, tren, montantes y tubos (página ≠ servidor ≤ 0,3 mm)
  nose_motor(k, d, r) { const m = B.noseMotor(d); chk(m && Math.abs(m.z - r.z) < 0.05 && Math.abs(m.prop - r.prop_x) < 0.05, `${k} nose_motor: ${JSON.stringify(m)} ≠ ${JSON.stringify(r)}`); },
  nacelles(k, d, r) { const n = B.nacelles(d, getAf).filter((q) => q.sg >= 0); chk(n.length === r.length, `${k} góndolas ${n.length} ≠ ${r.length}`); r.forEach((q, i) => n[i] && chk(n[i].id === q.id && near([n[i].Xf, n[i].N, n[i].y, n[i].z, n[i].D], [q.x, q.N, q.y, q.z, q.D]), `${k} ${q.id}: ${[n[i].Xf, n[i].N, n[i].y, n[i].z, n[i].D]} ≠ ${[q.x, q.N, q.y, q.z, q.D]}`)); },
  edf_data(k, d, r) { const t = B.edfData(d); chk(near([t.x, t.len, t.z, t.hi, t.wi, t.Xi, t.Xj], [r.x, r.len, r.z, r.hi, r.wi, r.Xi, r.Xj]), `${k} edf`); },
  gear_layout(k, d, r) {
    const G = B.gearLayout(d, getAf); chk(near([G.zg, G.cg, G.mac], [r.ground, r.cg, r.mac], 0.35), `${k} suelo ${[G.zg, G.cg, G.mac]} ≠ ${[r.ground, r.cg, r.mac]}`);
    chk(G.wheels.length === r.wheels.length && G.blocks.length === r.blocks.length, `${k} ruedas/bloques ${G.wheels.length}/${G.blocks.length} ≠ ${r.wheels.length}/${r.blocks.length}`);
    r.wheels.forEach((w, i) => { const q = G.wheels[i]; chk(near([q.x, q.y, q.z, q.D, q.w, ...q.leg.flat()], [w.x, w.y, w.z, w.D, w.w, ...w.leg.flat()], 0.35), `${k} ${w.id}: ${q.leg.flat().map((v) => v.toFixed(1))} ≠ ${w.leg.flat()}`); });
    if (r.x0 != null) chk(near([G.x0, G.x1], [r.x0, r.x1]), `${k} patín de panza: ${[G.x0, G.x1]} ≠ ${[r.x0, r.x1]}`); chk((G.skidX ?? null) === null ? r.skid_x == null : near([G.skidX], [r.skid_x]), `${k} patín de cola`);
    r.blocks.forEach((b, i) => { const q = G.blocks[i]; chk(q.id === b.id && q.host === b.host && near([q.x, q.y, q.z, q.bx, q.by, q.dep], [b.x, b.y, b.z, b.bx, b.by, b.dep], 0.35), `${k} ${b.id}: ${JSON.stringify(q)} ≠ ${JSON.stringify(b)}`); });
    const f = B.floatLayout(d, getAf); if (r.float) chk(near([f.X0, f.L, f.W, f.H, f.y, f.z], [r.float.x, r.float.L, r.float.w, r.float.h, r.float.y, r.float.zm], 0.35), `${k} flotador`); if (r.tip) chk(near([f.X0, f.L, f.W, f.H, f.y, f.z, f.zw], [r.tip.x, r.tip.L, r.tip.w, r.tip.h, r.tip.y, r.tip.zm, r.tip.zw], 0.35), `${k} flotador de punta`);
  },
  strut_data(k, d, r) { const S = B.strutLayout(d, getAf), L = [...S.wing.map((m) => [m.y, ...m.H.flat(), ...m.Lo.flat()]), ...S.cabanes.map((m) => [m.y, ...m.H.flat(), ...m.Lo.flat()]), ...(S.brace ? [[...S.brace.q, ...S.brace.p]] : [])]; chk(L.length === r.length, `${k} montantes ${L.length} ≠ ${r.length}`); r.forEach((m, i) => L[i] && chk(near(L[i], m, 0.05), `${k} montante ${i}: ${L[i].map((v) => v.toFixed(1))} ≠ ${m}`)); },
  boom_data(k, d, r) { const b = B.boomLayout(d, getAf)[0]; chk(b && near([b.y, b.z, b.d, b.x0, b.x1], [r.y, r.z, r.d, r.x0, r.x1]), `${k} tubos ${JSON.stringify(b)} ≠ ${JSON.stringify(r)}`); },
};
const near = (a, b, tol = 0.05) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) <= tol);
function place(k, d, r) { for (const [n, fn] of Object.entries(PLACE)) if (r[n] !== undefined && r[n] !== null && typeof r[n] !== 'string') fn(k, d, r[n]); }

// ------------------------------------------------------------------ 2) regresión contra la copia de antes de v3
const NUM = /-?\d+(?:\.\d+|,\d+(?= ))?(?:e-?\d+)?/g, casi = (x, y, tol) => { if (!x || !y || x.replace(NUM, '#') !== y.replace(NUM, '#')) return false; const f = (s) => s.match(NUM).map((v) => +v.replace(',', '.')), a = f(x), b = f(y); return a.every((v, i) => Math.abs(v - b[i]) <= tol); };
async function regression() {
  const old = path.join(TMP, 'oldsrc'); mkdirSync(old); execFileSync('tar', ['xzf', path.join(ROOT, 'docs/avion/snapshot-2026-12-22-antes-v3.tar.gz'), '-C', old]);
  const O = await load(path.join(old, 'app/static/plane'), 'old', { g: M.g, a: M.a, p: M.p }), gb = store(O.a), n0 = bad;
  for (const t of O.g.TEMPLATES) for (const mut of [null, 'skeleton', 'geodesic', 'cuts', 'pins', 'list', 'solid']) {
    const mk = (G) => { const d = G.fromTemplate(t.id); delete d.print.fit;     // (como un avión guardado: print.fit sólo lo llevan los nuevos)
      if (['skeleton', 'geodesic', 'solid'].includes(mut)) d.wing.structure.mode = mut; if (mut === 'pins') d.print.joint = 'pins'; if (mut === 'list') d.wing.controls = [{ id: 'a', type: 'flap', start: 0, end: 0.4, servo: { on: true } }, { id: 'b', type: 'aileron', start: 0.3, end: 0.95, hinge: 0.75 }, { id: 's', type: 'spoiler', start: 0.3, end: 0.6, hinge: 0.4 }]; return d; };
    const dn = mk(g), dd = mk(O.g), // (26 dic 2026: el hueco del servo de pie mide la piel como la pieza, con el diedro y el giro del ala; antes salía hasta 0,2 mm menos hondo y, en «sport», 1,5 mm más adelante. En «list», que lleva uno, los números pueden variar eso)
      same = (n, a, b) => { const x = JSON.stringify(a), y = JSON.stringify(b); let i = 0; if (mut === 'list' && x !== y && casi(x, y, n === 'ayudas' ? 1.6 : 0.25)) return ok++; if (x !== y) while (x[i] === y[i]) i++; chk(x === y, `regresión ${t.id}/${mut} ${n}: ${x && x.slice(Math.max(0, i - 40), i + 40)} ≠ ${y && y.slice(Math.max(0, i - 10), i + 40)}`); };
    same('diseño', dn, dd);
    for (const k of ['wing', 'wing2', 'wing3', 'htail', 'vtail']) for (const c of [...['ailerons', 'elevons', 'elevator', 'rudder'].map((q) => (dn[k] || {})[q]), ...((dn[k] || {}).controls || [])]) if (c) c.hinge_kind = 'tape';     // (25 dic 2026: de serie, frente redondo con varilla; con cinta la vista sigue siendo la de siempre)
    if (mut === 'cuts') { const c = g.autoCuts(dn, getAf), c2 = O.g.autoCuts(dd, gb); same('autoCuts', c, c2); Object.assign(dn.cuts, c.cuts); Object.assign(dd.cuts, c2.cuts); }
    const a = g.buildPreview(dn, getAf), b = O.g.buildPreview(dd, gb);
    same('piezas', a.pieces.map((p) => [p.id, p.name]), b.pieces.map((p) => [p.id, p.name])); b.pieces.forEach((p, i) => same(p.id, a.pieces[i], p)); same('adornos', a.deco, b.deco);
    const sa = g.stats(dn), sb = O.g.stats(dd); same('datos de vuelo', Object.fromEntries(Object.keys(sb).map((k) => [k, sa[k]])), sb);
    same('avisos', g.checks(dn, getAf, a.pieces), O.g.checks(dd, gb, b.pieces));
    same('ayudas', a.pieces.map((p) => N.p.pieceFeatures(dn, getAf, p)), b.pieces.map((p) => O.p.pieceFeatures(dd, gb, p)));
    same('varillas', N.p.designExtras(dn, getAf), O.p.designExtras(dd, gb)); same('etiquetas', N.p.jointSpots(dn, getAf), O.p.jointSpots(dd, gb));
    same('juntas', a.pieces.map((p) => N.p.pieceJoints(dn, a.pieces, p)), b.pieces.map((p) => O.p.pieceJoints(dd, b.pieces, p)));
  }
  console.log(`regresión: ${O.g.TEMPLATES.length} plantillas × 7 variantes, ${bad - n0} diferencias`);
}

// ------------------------------------------------------------------ 3) sanidad y tiempos
// aristas que no comparten un número par de triángulos (soldando vértices iguales): 0 = malla cerrada
function openEdges({ v, i }) {
  const id = new Map(), W = new Int32Array(v.length / 3); for (let k = 0; k < W.length; k++) { const s = `${Math.round(v[3 * k] * 20000)},${Math.round(v[3 * k + 1] * 20000)},${Math.round(v[3 * k + 2] * 20000)}`; if (!id.has(s)) id.set(s, id.size); W[k] = id.get(s); }
  const E = new Map(); for (let k = 0; k < i.length; k += 3) { const a = W[i[k]], b = W[i[k + 1]], c = W[i[k + 2]]; if (a === b || b === c || a === c) continue; for (const [p, q] of [[a, b], [b, c], [c, a]]) { const s = p < q ? p * 1e6 + q : q * 1e6 + p; E.set(s, (E.get(s) || 0) + 1); } }
  let n = 0; for (const c of E.values()) if (c % 2) n++; return n;
}
function sanity() {
  const V = { ...DESIGNS, ...variants() }; let tmax = 0, who = '', tot = 0, n = 0;
  const T = {};
  for (const [k, d0] of Object.entries(V)) {
    const d = g.fillDefaults({ ...d0, paint: { scheme: 'stripe' } }); let r;
    try { r = g.buildPreview(d, getAf); } catch (err) { chk(false, `${k}: buildPreview ${err.stack.split('\n').slice(0, 2).join(' ')}`); continue; }
    let t = Infinity; for (let i = 0; i < 5; i++) { const t0 = performance.now(); g.buildPreview(d, getAf); t = Math.min(t, performance.now() - t0); }
    T[k] = t; tot += t; n++; if (t > tmax) { tmax = t; who = k; }
    const ids = r.pieces.map((p) => p.id); chk(new Set(ids).size === ids.length, `${k}: ids repetidos ${ids.filter((x, i) => ids.indexOf(x) !== i)}`);
    for (const p of r.pieces) {
      chk(p.mesh.v.every(Number.isFinite), `${k} ${p.id}: NaN en la malla`); chk(p.mesh.i.every((i) => i >= 0 && i < p.mesh.v.length / 3), `${k} ${p.id}: índices fuera`);
      chk(p.mass_g > 0 && p.mass_g < 1500, `${k} ${p.id}: masa ${p.mass_g}`); chk(!p.mesh.uv || p.mesh.uv.length === p.mesh.v.length, `${k} ${p.id}: uv`); for (const q of p.sub || []) chk(q.mesh.v.every(Number.isFinite), `${k} ${p.id}/${q.kind}: NaN`);
      if (!['hatch', 'duct'].includes(p.group) && !(p.group === 'fuselage' && !B.hasBody(d))) { const e = openEdges(p.mesh); chk(e === 0, `${k} ${p.id}: malla abierta (${e} aristas sueltas; el modo Corte saldría mal)`); }
      const o = p.id.match(/^(.*?)(_?)R(\d*)(_\d+)?$/) && r.pieces.find((q) => q.id === p.id.replace(/R(\d*(_\d+)?)$/, 'L$1'));
      if (o) chk(Math.abs(o.box.max[1] + p.box.min[1]) < 0.02 && Math.abs(o.box.min[1] + p.box.max[1]) < 0.02, `${k} ${p.id}: su pareja izquierda no es simétrica`);
    }
    for (const p of r.pieces) for (const f of N.p.pieceFeatures(d, getAf, p)) chk(f.mesh.v.every(Number.isFinite), `${k} ${p.id} ayuda ${f.kind}: NaN`);
    for (const e of N.p.designExtras(d, getAf)) chk(e.mesh.v.every(Number.isFinite) && e.name, `${k} extra ${e.id}`);
    const s = B.silhouette(d, getAf); for (const w of ['top', 'side', 'front']) chk(s[w].d.length > 50 && !/NaN|undefined|Infinity/.test(s[w].vb + s[w].d), `${k} silueta ${w}`);
    chk(!/NaN|undefined/.test(B.silhouetteSvg(d, getAf, { view: 'side' })), `${k} silhouetteSvg`);
    for (const c of g.checks(d, getAf, r.pieces)) if (c.fix && c.id) { const e = g.clone(d); for (const [p, v] of Object.entries(c.fix.set)) g.setPath(e, p, v); const e2 = g.fillDefaults(e); let left; try { left = g.checks(e2, getAf, []).filter((q) => q.id === c.id && q.lvl === 'warn'); } catch (err) { left = [{ msg: err.message }]; } chk(c.lvl !== 'warn' || !left.length, `${k}: «${c.fix.label}» no arregla: ${c.msg} → ${left.map((q) => q.msg)}`); }
    const a = g.autoCuts(d, getAf); Object.assign(d.cuts, a.cuts); if (!a.notes.length) { const q = g.buildPreview(d, getAf).pieces.filter((p) => !p.fits && g.KINDS.includes(p.group)); chk(!q.length, `${k}: tras autoCuts no caben ${q.map((p) => p.id + ' ' + p.print_dims.map(Math.round))}`); }
    const pr = g.fuseProfile ? 0 : B.fuseProfile(d); if (pr) chk(pr.plan.length > 20 && pr.side.top.every((q, i) => q[1] >= pr.side.bot[i][1]), `${k} fuseProfile`);
  }
  console.log(`vista previa: ${n} diseños, media ${(tot / n).toFixed(1)} ms, peor ${tmax.toFixed(1)} ms (${who})`); if (loadavg()[0] < cpus().length) chk(tmax < 60, `vista previa lenta: ${who} ${tmax.toFixed(1)} ms`); else console.log(`   (máquina cargada, carga ${loadavg()[0].toFixed(0)}: el límite de 60 ms no se comprueba)`);
  chk(N.s.SCHEMES.length === 7, 'SCHEMES'); for (const q of N.s.SCHEMES) chk(/<svg/.test(N.s.schemeSvg(q.id, '#ffffff', '#ff0000', '#000000')), 'schemeSvg ' + q.id);
  const p = N.c.listOf('fuselages'); chk(p.length >= 14 && p.every((q) => q.id && q.name && q.desc), 'catálogo de fuselajes'); for (const q of ['tails', 'engines', 'gears', 'canopies', 'cowls', 'struts', 'wing_shapes']) chk(N.c.listOf(q).length > 2, 'catálogo ' + q);
}
if (WHAT === 'all' || WHAT === 'reg') await regression();
if (WHAT === 'all' || WHAT === 'par') await parity();
if (WHAT === 'all' || WHAT === 'san') sanity();
for (const f of fails) console.log('MAL', f);
console.log(`${ok} comprobaciones bien, ${bad} mal`);
process.exitCode = bad ? 1 : 0;
