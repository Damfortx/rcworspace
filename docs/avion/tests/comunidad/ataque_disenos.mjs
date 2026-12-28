// Lo llama test_ataque.py: node ataque_disenos.mjs <app/static/plane> <casos.json>   Cada caso [nombre, diseño, crudo] se limpia, se dibuja y se monta como al abrirlo en el taller, con reloj y tope de memoria.
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { readFileSync } from 'node:fs';
if (isMainThread) {
  const [, , dir, file] = process.argv, L = JSON.parse(readFileSync(file)), slow = [], errs = {}, out = {}; let i = 0, max = 0, tight = null;
  const round = () => new Promise((ok) => {
    const w = new Worker(new URL(import.meta.url), { workerData: dir, resourceLimits: { maxOldGenerationSizeMb: 900 } }); let t;
    const fail = (why) => { clearTimeout(t); slow.push(`${L[i][0]}: ${why}`); i++; w.terminate(); ok(false); };
    const next = () => { clearTimeout(t); if (i >= L.length) { w.terminate(); return ok(true); } t = setTimeout(() => fail('colgado'), 8000); w.postMessage(L[i]); };
    w.on('message', (m) => { if (m.tight) tight = m.tight; else { max = Math.max(max, m.ms); if (m.err) errs[L[i][0]] = m.err; if (m.clean) out[L[i][0]] = m.clean; i++; } next(); });
    w.on('error', (e) => fail(e.message));
  });
  while (!(await round()));
  console.log(JSON.stringify({ n: L.length, slow, errs, max: Math.round(max), tight, out }));
} else {
  const P = 'file://' + workerData + '/', { cleanDesign } = await import(P + 'share.js?v=1'), G = await import(P + 'geom.js?v=3'), A = await import(P + 'airfoil.js?v=2'), B = await import(P + 'bodygeo.js?v=1'), V = await import(P + 'prevfeat.js?v=3');
  const foils = new Map(), af = (id) => { const c = A.nacaCode(id, true) || '2412'; if (!foils.has(c)) foils.set(c, A.resample(A.naca4(c))); return foils.get(c); };
  parentPort.on('message', ([, d0, raw]) => {
    const t = performance.now(); let err = '', clean = null;
    try { const c = cleanDesign(d0); if (raw) { clean = JSON.parse(JSON.stringify(c)); delete clean.name; } const d = G.fillDefaults(c); for (const view of ['top', 'side']) B.silhouetteSvg(d, af, { view }); G.stats(d); G.buildPreview(d, af); G.checks(d, af, []); V.designExtras(d, af); } catch (e) { err = String(e.message).slice(0, 90); }
    parentPort.postMessage({ ms: performance.now() - t, err, clean });
  });
  const x = /const TIGHT = (\{.*?\});/.exec(readFileSync(workerData + '/share.js', 'utf8')); parentPort.postMessage({ tight: x ? (0, eval)(`(${x[1]})`) : {} });
}
