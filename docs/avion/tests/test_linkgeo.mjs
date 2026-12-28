// Prueba de linkgeo.js (= mech3d/radio_links.py) y de la lectura de la emisora (sticks.js), con node.
//   1) ejemplos publicados por el servidor (docs/avion/tests/radio/*.json) y mecanismos al azar resueltos por radio_links.py: ≤ 0,05 mm y ≤ 0,1°;
//   2) aviones de verdad: respuestas de check() con todas las palancas, comparadas con radio_links.simulate(), y sentido de cada mando;
//   3) emisora TX16S simulada: orden «mando de juegos» (CH1 CH2 CH4 CH5 en ejes, CH3 y CH6 en gatillos 0…1) y orden crudo CH1…CH8.
// Uso: node docs/avion/tests/test_linkgeo.mjs [--quick]
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync, readdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../..'), QUICK = process.argv.includes('--quick');
const TMP = mkdtempSync(path.join(process.env.TMP_V3 || tmpdir(), 'linkgeo-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
for (const f of ['linkgeo.js', 'sticks.js']) cpSync(path.join(ROOT, 'app/static/plane', f), path.join(TMP, f));
writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
const LG = await import(pathToFileURL(path.join(TMP, 'linkgeo.js')).href), ST = await import(pathToFileURL(path.join(TMP, 'sticks.js')).href);
let ok = 0, bad = 0; const fails = [];
const chk = (c, m) => { if (c) ok++; else { bad++; if (fails.length < 40) fails.push(m); } };
const W = { mm: 0, deg: 0 };
const mm = (a, b, m) => { const e = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); W.mm = Math.max(W.mm, e); chk(e <= 0.05, `${m}: ${e.toFixed(4)} mm`); };
const deg = (a, b, m) => { if (a == null || b == null) { chk(a == null && b == null, `${m}: ${a} ≠ ${b}`); return; } const e = Math.abs(a - b); W.deg = Math.max(W.deg, e); chk(e <= 0.1, `${m}: ${e.toFixed(4)}°`); };

// ---- 1a) ejemplos publicados
for (const f of readdirSync(path.join(HERE, 'radio')).filter((x) => x.endsWith('.json'))) {
  const j = JSON.parse(readFileSync(path.join(HERE, 'radio', f), 'utf8'));
  if (!j.check || !j.cases) continue;
  const sim = LG.createSim(j.check), l = j.check.links[0], L = LG.Link.from(l.geo);
  for (const c of j.cases) {
    const r = sim.simulate(c.sticks), n = `${f} ${JSON.stringify(c.sticks)}`;
    deg(r.servos[l.servo], c.theta, n + ' θ'); deg(r.controls[l.control], c.delta, n + ' δ'); mm(r.rods[l.id][0], c.A, n + ' A'); mm(r.rods[l.id][1], c.H, n + ' H');
  }
  for (const q of j.curve || []) deg(L.delta(q.theta), q.delta, `${f} curva ${q.theta}`);
  l.geo.th_lim.forEach((v, i) => deg(L.th_lim[i], v, f + ' tope θ')); l.geo.de_lim.forEach((v, i) => deg(L.de_lim[i], v, f + ' tope δ'));
}
// ---- 1b) mecanismos al azar y 2) aviones, resueltos por el servidor
const PY = `
import json, sys, random, numpy as np, glob, os
sys.path.insert(0, ${JSON.stringify(ROOT)})
from mech3d import radio_links as R, aircraft as ac
rnd = random.Random(7); out = {"links": [], "planes": {}}
for i in range(${QUICK ? 200 : 1500}):
    u = lambda: np.array([rnd.gauss(0, 1) for _ in range(3)])
    s, e = R._unit(u()), R._unit(u())
    O, C0 = np.array([rnd.uniform(100, 900), rnd.uniform(-400, 400), rnd.uniform(-50, 80)]), None
    C0 = O + np.array([rnd.uniform(30, 500), rnd.uniform(-40, 40), rnd.uniform(-60, 60)])
    A0 = O + R._unit(np.cross(s, u())) * rnd.uniform(6, 24)
    H0 = C0 + R._unit(np.cross(e, u())) * rnd.uniform(8, 40)
    L = R.Link(O, s, A0, C0, e, H0)
    t = [rnd.uniform(-90, 90) for _ in range(6)]
    out["links"].append({"geo": L.json(), "t": t, "d": [L.delta(x) for x in t], "th": [L.theta(x / 2) for x in t], "A": [L.A(x).tolist() for x in t], "H": [L.H(x / 2).tolist() for x in t]})
ST = [dict(ail=a, ele=e, rud=r, flap=f, spoiler=f, thr=0) for a in (-1, 0, 0.6, 1) for e in (-1, 0, 0.4, 1) for r in (-1, 0, 1) for f in (0, 1)]
if hasattr(R, "check"):
    names = sorted(glob.glob(os.path.join(${JSON.stringify(HERE)}, "designs", "*.json")))
    for f in names[::${QUICK ? 6 : 1}]:
        j = json.load(open(f)); d = j["designs"]["def"]; n = j["type"]
        try:
            d = ac.normalize_design(d); r, notes = R.auto_radio(d); c = R.check(dict(d, radio=r))
            c = json.loads(json.dumps(R.strip(c)))
            sims = []
            for st in ST:
                q = R.simulate(c, st); sims.append({"st": st, "controls": q["controls"], "servos": q["servos"], "bound": sorted(set(q["bound"]))})
            out["planes"][n] = {"check": c, "sims": sims, "cg": [ac.flight_stats(d, False).get("cg_x") or 0, 0, 0]}
        except Exception as x:
            out["planes"][n] = {"error": repr(x)}
json.dump(out, open(sys.argv[1], "w"), default=float)
`;
const py = path.join(TMP, 'ref.py'), fo = path.join(TMP, 'ref.json'); writeFileSync(py, PY);
execFileSync('nice', ['-n', '15', path.join(ROOT, '.venv/bin/python'), py, fo], { stdio: 'inherit', cwd: ROOT });
const REF = JSON.parse(readFileSync(fo, 'utf8'));
REF.links.forEach((q, i) => {
  const L = LG.Link.from(q.geo);
  // (cerca de un punto muerto el ángulo es infinitamente sensible al redondeo del JSON: sólo se exige lejos de él)
  q.t.forEach((t, k) => {
    const safe = (c, a, Q) => a != null && Math.abs(LG.mu(c, a, Q)) > 0.02;
    mm(L.A(t), q.A[k], `azar ${i} A`); mm(L.H(t / 2), q.H[k], `azar ${i} H`);
    if (safe(L.horn, q.d[k], q.A[k])) deg(L.delta(t), q.d[k], `azar ${i} δ`);
    if (safe(L.arm, q.th[k], q.H[k])) deg(L.theta(t / 2), q.th[k], `azar ${i} θ`);
    const de = L.delta(t); if (de != null) chk(Math.abs(LG.len(LG.sub(L.H(de), L.A(t))) - L.len) < 1e-6, `azar ${i}: la varilla cambia de largo`);
  });
});
const planes = Object.entries(REF.planes); let withErr = 0;
for (const [n, p] of planes) {
  if (p.error) { withErr++; chk(false, `${n}: el servidor falla: ${p.error}`); continue; }
  const sim = LG.createSim(p.check);
  for (const s of p.sims) {
    const r = sim.simulate(s.st);
    for (const k in s.controls) deg(r.controls[k], s.controls[k], `${n} ${k} ${JSON.stringify(s.st)}`);
    for (const k in s.servos) deg(r.servos[k], s.servos[k], `${n} servo ${k}`);
    chk(JSON.stringify([...new Set(r.bound)].sort()) === JSON.stringify(s.bound), `${n}: topes ${r.bound} ≠ ${s.bound}`);
  }
  // sentidos: lo que hace el avión coincide con lo que pide la palanca
  const C = p.check.controls, E = (st) => { const r = sim.simulate({ ail: 0, ele: 0, rud: 0, flap: 0, spoiler: 0, ...st }), a = { ...r.controls }, w = sim.wanted({ ail: 0, ele: 0, rud: 0, flap: 0, spoiler: 0, ...st }); for (const k of sim.orphans) a[k] = w[k]; return [LG.effect(C, a, p.cg), a]; };
  const T = new Set(C.map((c) => c.type)), has = (...t) => t.some((x) => T.has(x));
  if (has('aileron', 'flaperon', 'elevon')) { chk(E({ ail: 1 })[0].roll > 0.3, `${n}: palanca a la derecha → gira a la derecha`); chk(E({ ail: -1 })[0].roll < -0.3, `${n}: izquierda`); }
  if (has('elevator', 'elevon', 'ruddervator')) { chk(E({ ele: 1 })[0].pitch > 0.3, `${n}: atrás → sube el morro (${E({ ele: 1 })[0].pitch})`); chk(E({ ele: -1 })[0].pitch < -0.3, `${n}: adelante → baja`); }
  if (has('rudder', 'ruddervator')) { chk(E({ rud: 1 })[0].yaw > 0.3, `${n}: timón derecha → morro a la derecha`); chk(E({ rud: -1 })[0].yaw < -0.3, `${n}: timón izquierda`); }
  const st = { ail: 1, ele: 0, rud: 0 }, [ef, a] = E(st), s = LG.sentence(C, a, ef, st);
  chk(!s.wrong.length, `${n}: dice que va al revés: ${s.wrong}`);
  const r2 = JSON.parse(JSON.stringify(p.check)); for (const v of r2.servos) v.reverse = !v.reverse;      // todos los servos al revés: tiene que notarlo
  const s2 = LG.createSim(r2), q = {}; Object.assign(q, s2.simulate({ ail: 1, ele: 0, rud: 0 }).controls);
  if (r2.servos.length && has('aileron', 'flaperon', 'elevon') && !sim.orphans.some((k) => /ail|wing/.test(k))) chk(LG.sentence(C, q, LG.effect(C, q, p.cg), st).wrong.length === 1, `${n}: con los servos invertidos no avisa`);
}
// ---- giro de una malla = giro del cuerno
{ const e = LG.unit([0.1, -0.99, -0.05]), c = [370, 225, 41], p = [396, 350, 46]; for (const a of [-30, 7, 25]) { const { q, t } = LG.hingePose(c, e, a), [x, y, z, w] = q, u = LG.cross([x, y, z], p).map((v, i) => v + w * p[i]), r = LG.add(LG.add(p, LG.cross([x, y, z], u), 2), t); mm(r, LG.rotAbout(p, c, e, a), 'cuaternión'); } }

// ---- 3) emisora por USB
const near = (a, b, m, tol = 0.03) => chk(a != null && Math.abs(a - b) <= tol, `${m}: ${a} ≠ ${b}`);
const ID = 'Radiomaster TX16S Joystick (Vendor: 1209 Product: 4f54)';
chk(ST.isRadio(ID) && ST.isRadio('1209-4f54-OpenTX') && !ST.isRadio('Xbox 360 Controller (STANDARD GAMEPAD Vendor: 045e Product: 028e)'), 'reconoce la TX16S');
// c = CH1…CH8 en −1…1 → lo que ve el navegador
const std = (c) => ({ id: 'STANDARD GAMEPAD ' + ID, mapping: 'standard', axes: [c[0], c[1], c[3], c[4]], buttons: Array.from({ length: 17 }, (_, i) => ({ value: i === 6 ? (c[2] + 1) / 2 : i === 7 ? (c[5] + 1) / 2 : 0 })) });
const raw = (c) => ({ id: ID, mapping: '', axes: c.slice(), buttons: [] });
const CH = (o = {}) => { const c = [0, 0, -1, 0, 0, 0, 0, 0]; for (const k in o) c[k - 1] = o[k]; return c; };
for (const [n, f] of [['mando de juegos', std], ['crudo', raw]]) {
  let r = ST.mapPad(f(CH())); near(r.thr, 0, n + ' gas abajo'); near(r.ail, 0, n + ' neutro');
  near(ST.mapPad(f(CH({ 1: 1 }))).ail, 1, n + ' CH1 derecha'); near(ST.mapPad(f(CH({ 2: -1 }))).ele, 1, n + ' CH2 atrás'); near(ST.mapPad(f(CH({ 4: 1 }))).rud, 1, n + ' CH4 derecha');
  for (const g of [-1, -0.5, 0, 0.5, 1]) near(ST.mapPad(f(CH({ 3: g }))).thr, (g + 1) / 2, `${n} gas ${g}`);
  near(ST.mapPad(f(CH({ 5: 1 }))).flap, 1, n + ' CH5');
  r = ST.mapPad(f(CH({ 3: 1 }))); near(r.ail, 0, n + ': el gas no toca los alerones'); near(r.rud, 0, n + ': el gas no toca el timón');
  // calibración con otro orden y sentidos (TAER, alerón y timón invertidos, recorrido corto)
  for (const [on, P] of [['AETR', { ail: [1, 1], ele: [2, -1], thr: [3, 1], rud: [4, 1] }], ['TAER con sentidos cambiados', { ail: [2, -1], ele: [3, 1], thr: [1, 1], rud: [4, -1] }]]) {
    let t = 0; const cal = ST.createCalibrator(null, () => t), K = 0.8;
    const pos = { ail: 0, ele: 0, rud: 0, thr: -1 }, feed = (ms) => { for (let k = 0; k < ms / 16; k++) { t += 16; const c = [0, 0, 0, 0, 0, 0, 0, 0]; for (const q in P) c[P[q][0] - 1] = pos[q] * P[q][1] * K; cal.push(ST.readChannels(f(c)).ch); } };
    const mv = (q, v) => { const a = pos[q]; for (let k = 1; k <= 12; k++) { pos[q] = a + (v - a) * k / 12; feed(16); } };
    feed(900); mv('ail', 1); feed(100); mv('ail', 0); feed(60); mv('ele', 1); mv('ele', 0); feed(60); mv('rud', 1); mv('rud', 0); feed(60); mv('thr', 1); feed(700);
    chk(cal.state().key === 'range', `${n} ${on}: paso ${cal.state().key}`);
    for (const q of ['ail', 'ele', 'rud']) { mv(q, -1); mv(q, 1); mv(q, 0); } mv('thr', -1); feed(2000);
    const S = cal.state(); chk(S.done, `${n} ${on}: la calibración termina`);
    const at = (o) => { const c = [0, 0, 0, 0, 0, 0, 0, 0], v = { ail: 0, ele: 0, rud: 0, thr: -1, ...o }; for (const q in P) c[P[q][0] - 1] = v[q] * P[q][1] * K; return ST.mapPad(f(c), S.map); };
    for (const q of ['ail', 'ele', 'rud']) { near(at({ [q]: 1 })[q], 1, `${n} ${on} ${q} +`); near(at({ [q]: -1 })[q], -1, `${n} ${on} ${q} −`); near(at({})[q], 0, `${n} ${on} ${q} 0`); }
    near(at({}).thr, 0, `${n} ${on} gas 0`); near(at({ thr: 0 }).thr, 0.5, `${n} ${on} gas medio`); near(at({ thr: 1 }).thr, 1, `${n} ${on} gas 1`);
  }
}
console.log(`mecanismos al azar: ${REF.links.length} · aviones: ${planes.length} (${withErr} con error) · peor diferencia ${W.mm.toFixed(4)} mm, ${W.deg.toFixed(4)}°`);
console.log(`${ok} bien, ${bad} mal`); for (const f of fails) console.log('  ✗', f);
process.exit(bad ? 1 : 0);
