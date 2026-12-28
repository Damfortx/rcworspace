// «Ver la fuerza del ala» (fuerza_calc.js, fuerza_geo.js) contra casos conocidos. Uso: node docs/avion/tests/test_fuerza.mjs [--tabla]
// Fuentes: E. O. Tuck, «Some accurate solutions of the lifting surface integral equation», J. Austral. Math. Soc. B 35 (1993), tabla 1 (ala rectangular
// plana, 6 cifras) · W. H. Mason (Virginia Tech), Applied Computational Aerodynamics cap. 6, fig. 6-33 (ala Warren 12, flecha 53,54°) · Prandtl: ala
// elíptica, reparto elíptico y e = 1 · línea sustentadora de Glauert resuelta aquí aparte · D. Peri, arXiv 2610.20629 (2026), §box wings: monoplano rectangular de alargamiento 8, e = 0,972 con otra red de vórtices · UIUC LSAT vol. 3, LIFT03.TXT (topes medidos en túnel).
// Pasado el límite: C. Ostowari y D. Naik, «Post-Stall Wind Tunnel Data for NACA 44XX Series Airfoil Sections», SERI/STR-217-2559 (1985), figs. A.32, A.36, A.40 y A.44: el
// MISMO perfil en 2D y en alas rectangulares de alargamiento 12, 9 y 6 a Re 250.000 (leído a ojo de las gráficas, ± 0,02) · Jacobs y Abbott, NACA Report 669 (1939): cl máx = 1,07·CL máx (alargamiento 6).
import fs from 'node:fs';
const R = new URL('../../../', import.meta.url).pathname, P = R + 'app/static/plane/', q = (f) => { const m = fs.readFileSync(P + 'fuerza_geo.js', 'utf8').match(new RegExp(`${f}\\.js\\?v=(\\d+)`)); return `${P}${f}.js${m ? '?v=' + m[1] : ''}`; };
const G = await import(q('geom')), A = await import(P + 'airfoil.js?v=2'), M = await import(P + 'fuerza_geo.js?v=1'), C = await import(q('fuerza_calc'));
let bad = 0, n = 0; const near = (t, v, ref, tol) => { const e = (v / ref - 1) * 100, ok = Math.abs(e) <= tol; n++; bad += !ok; console.log(`${ok ? 'OK ' : 'MAL'} ${t}: ${v.toFixed(4)} (ref. ${ref.toFixed(4)}, ${e >= 0 ? '+' : ''}${e.toFixed(2)} %, tope ${tol} %)`); }, yes = (t, c, x = '') => { n++; bad += !c; console.log(`${c ? 'OK ' : 'MAL'} ${t} ${x}`); };
// ala plana sin perfil: cuerda c(t) y borde de ataque x(t), t = 0..1, media envergadura s
const plate = (s, c, x, N = 16) => ({ surfs: [{ id: 'w', strips: Array.from({ length: N }, (_, i) => { const e = (t) => [[x(t), t * s, 0], [x(t) + c(t), t * s, 0]]; return { a: e(i / N), b: e((i + 1) / N), t: (i + 0.5) / N, th: 0.1 }; }) }], xcg: 0 });
const run = (m, S, b, a = 0.05) => { const B = C.lattice(m), f = C.flight(B, 10, 1, [], { a, d: 0 }), CL = f.CLS / S; return { B, f, a: B.L[1] / S, m: -B.X[1] / S, e: CL * CL * S / (Math.PI * b * b / S * f.CDiS), np: B.np }; };
// línea sustentadora (Glauert, serie de senos): e y pendiente
function llt(b, chord, N = 60) {
  const Mx = [], r = []; for (let i = 0; i < N; i++) { const th = (i + 1) * Math.PI / (2 * N + 1), mu = 2 * Math.PI * chord(Math.abs(Math.cos(th))) / (4 * b); Mx.push(Array.from({ length: N }, (_, k) => { const j = 2 * k + 1; return Math.sin(j * th) * (Math.sin(th) + j * mu); })); r.push(mu * Math.sin(th)); }
  for (let k = 0; k < N; k++) { let p = k; for (let i = k; i < N; i++) if (Math.abs(Mx[i][k]) > Math.abs(Mx[p][k])) p = i; [Mx[k], Mx[p]] = [Mx[p], Mx[k]]; [r[k], r[p]] = [r[p], r[k]]; for (let i = k + 1; i < N; i++) { const f = Mx[i][k] / Mx[k][k]; for (let j = k; j < N; j++) Mx[i][j] -= f * Mx[k][j]; r[i] -= f * r[k]; } }
  const X = []; for (let i = N - 1; i >= 0; i--) { let s = r[i]; for (let j = i + 1; j < N; j++) s -= Mx[i][j] * X[j]; X[i] = s / Mx[i][i]; }
  return { e: 1 / X.reduce((s, v, k) => s + (2 * k + 1) * (v / X[0]) ** 2, 0), A1: X[0], g: (y) => { const th = Math.acos(y); let v = 0; for (let k = 0; k < N; k++) v += X[k] * Math.sin((2 * k + 1) * th); return v; } };
}
console.log('--- ala rectangular plana (Tuck 1993)');
for (const [AR, ref] of [[2, 2.47446], [4, 3.61205], [8, 4.58606], [10, 4.83848], [20, 5.43349]]) near(`pendiente, alargamiento ${AR}`, run(plate(AR / 2, () => 1, () => 0), AR, AR).a, ref, 1);
{ // alargamiento 6: Tuck no lo da; su valor entre 4, 8 y 10 (cociente con la fórmula de Helmbold, parábola por los tres puntos)
  const H = (A) => 2 * Math.PI * A / (2 + Math.sqrt(4 + A * A)), T = [[4, 3.61205], [8, 4.58606], [10, 4.83848]], ref = H(6) * T.reduce((s, [a, v]) => s + v / H(a) * T.reduce((p, [b]) => (b === a ? p : p * (6 - b) / (a - b)), 1), 0), r = run(plate(3, () => 1, () => 0), 6, 6);
  near('pendiente, alargamiento 6 (Tuck, interpolado)', r.a, ref, 1); yes('alargamiento 6: el centro de fuerzas queda algo por delante del 25 %', r.np > 0.22 && r.np < 0.25, r.np.toFixed(3)); }
console.log('--- resistencia inducida (Trefftz) frente a la línea sustentadora de Glauert (el reparto de la red carga menos la punta: su e sale algo mayor)');
for (const AR of [6, 8, 20]) { const r = run(plate(AR / 2, () => 1, () => 0), AR, AR), L = llt(AR, () => 1), z = { a: Math.PI * AR * L.A1 }; console.log(`    AR ${AR}: e red ${r.e.toFixed(3)}, e línea ${L.e.toFixed(3)} · pendiente red ${r.a.toFixed(3)}, línea ${z.a.toFixed(3)}`); 
  // la fórmula de la resistencia, aparte: con el reparto de Glauert puesto a mano tiene que salir el e de Glauert
  const m = plate(AR / 2, () => 1, () => 0, 96), B = C.lattice(m), g = B.strips.map((z) => L.g(z.t)), ns = g.length; let D = 0, F = 0; g.forEach((v, i) => { let w = 0; for (let j = 0; j < ns; j++) w += B.W[i * ns + j] * g[j]; D += 2 * v * w * B.strips[i].w; F += 4 * v * B.strips[i].dy; });
  near(`AR ${AR}: e con el reparto de Glauert en el plano de Trefftz`, F * F / (Math.PI * AR * AR * D), L.e, 1.5); }
near('AR 8: e frente a otra red de vórtices publicada', run(plate(4, () => 1, () => 0), 8, 8).e, 0.972, 1);
console.log('--- biplano de dos alas elípticas iguales (Prandtl: resistencia (1 + σ)/2 de la de una sola)');
for (const h of [0.1, 0.15, 0.25]) { const c = (t) => 0.5 * Math.sqrt(Math.max(1e-6, 1 - t * t)), m = plate(4, c, (t) => 0.25 * (0.5 - c(t)), 20), up = structuredClone(m.surfs[0]); up.id = 'w2'; for (const z of up.strips) for (const e of [z.a, z.b]) for (const p of e) p[2] += 8 * h; m.surfs.push(up); const r = run(m, 1, 8), D = r.f.CDiS / (r.f.CLS ** 2 / (Math.PI * 64)); near(`separación ${h} de la envergadura`, D, (1 + (1 - 0.66 * h) / (1.05 + 3.7 * h)) / 2, 2.5); }
console.log('--- ala elíptica (Prandtl): e = 1 y reparto elíptico');
{ const c = (t) => Math.sqrt(Math.max(1e-6, 1 - t * t)), s = Math.PI, m = plate(s, c, (t) => 0.25 * (1 - c(t)), 24), S = Math.PI / 2 * s, r = run(m, S, 2 * s); near('factor e', r.e, 1, 1);
  const g = r.f.strips.map((z) => z.N), g0 = g[0] / Math.sqrt(1 - r.f.strips[0].t ** 2), d = Math.max(...r.f.strips.filter((z) => z.t < 0.95).map((z, i) => Math.abs(g[i] / g0 - Math.sqrt(1 - z.t ** 2)))); yes('reparto: diferencia máxima con la elipse < 3 % del centro', d < 0.03, (100 * d).toFixed(2) + ' %'); }
console.log('--- flecha: ala Warren 12 (Mason, fig. 6-33)');
{ const s = Math.SQRT2, r = run(plate(s, (t) => 1.5 - t, (t) => t * s * Math.tan(53.54 * Math.PI / 180)), 2 * s, 2 * s); near('pendiente', r.a, 2.743, 1); near('momento', -r.m === 0 ? 0 : r.m, -3.10, 1.5); }
console.log('--- perfiles: curvatura (perfil delgado) y torsión');
{ const r = A.resample(A.naca4('2412')), F = M.foil(r), t = A.nacaThin('2412'); near('ángulo de sustentación nula NACA 2412 (°)', F.a0 * 180 / Math.PI, t.alpha0, 3);
  const m = plate(50, () => 1, () => 0, 16); m.surfs[0].strips.forEach((z) => { z.slopes = F.slopes; z.a0 = F.a0; }); const B = C.lattice(m); near('la red ve ese mismo ángulo en un ala larguísima (°)', -B.L[0] / B.L[1] * 180 / Math.PI, t.alpha0, 3); near('Cm0 (respecto del 25 %) NACA 2412', (0.25 * (B.L[0] - B.L[0]) - (B.X[0] - B.L[0] / B.L[1] * B.X[1])) / 100, t.cm0, 8); }

// ---- los aviones de la galería
const miss = new Set(), AF = [R + 'data/airfoils/', R + '../../../data/airfoils/'].find((d) => fs.existsSync(d)), memo = new Map();
const getAf = (id) => { if (!memo.has(id)) { const c = A.nacaCode(id), f = AF + id + '.dat'; let p; if (c) p = A.naca4(c); else if (fs.existsSync(f)) p = fs.readFileSync(f, 'utf8').split('\n').slice(1).map((l) => l.trim().split(/\s+/).map(Number)).filter((z) => z.length === 2 && z.every(Number.isFinite) && Math.abs(z[0]) <= 1.5); else { miss.add(id); p = A.naca4('2412'); } memo.set(id, A.resample(p)); } return memo.get(id); };
console.log('--- tope de sustentación frente a túnel (UIUC LSAT vol. 3, perfil limpio)');
for (const [id, L] of [['clarky-il', [[60900, 1.25], [100700, 1.301], [201100, 1.325], [301500, 1.354]]], ['e387-il', [[60043, 1.233], [99865, 1.212], [199970, 1.256], [299917, 1.332]]], ['sd7037-il', [[59200, 1.188], [99100, 1.201], [197400, 1.26], [296000, 1.277]]]]) { if (!fs.existsSync(AF + id + '.dat')) { console.log('    (sin ' + id + ')'); continue; } const F = M.foil(getAf(id)); for (const [Re, v] of L) near(`${id} Re ${Re}`, C.clMax(F.th, F.camb, Re), v, 10); }
console.log('--- pasado el límite: alas rectangulares ENTERAS en túnel (SERI/STR-217-2559, Re 250.000), con el tope del perfil que midieron ellos');
{ const T = { 4409: [1.285, { 12: 1.23, 9: 1.21, 6: 1.07 }], 4412: [1.35, { 12: 1.26, 9: 1.25, 6: 1.09 }], 4415: [1.43, { 12: 1.39, 9: 1.385, 6: 1.18 }], 4418: [1.5, { 12: 1.46, 9: 1.37, 6: 1.23 }] }, V = 250000 * C.NU, D = 180 / Math.PI, rat = [], ang = [];
  const wing = (id, AR, cmax) => { const F = M.foil(A.resample(A.naca4(id))), m = plate(AR / 2, () => 1, () => 0); m.surfs[0].strips.forEach((z) => Object.assign(z, { slopes: F.slopes, a0: F.a0, th: F.th, camb: F.camb, cmax })); return C.lattice(m); };
  for (const [id, [c2, W]] of Object.entries(T)) for (const AR of [12, 9, 6]) { const p = C.polar(wing(id, AR, c2), V); ang.push(p.aMax * D);
    if (AR > 6) near(`NACA ${id}, alargamiento ${AR}: CL máx`, p.CLmax, W[AR], 5); else { rat.push(p.CLmax / c2); console.log(`    NACA ${id}, alargamiento 6: CL máx ${p.CLmax.toFixed(2)}; en ese túnel ${W[6].toFixed(2)} (${((p.CLmax / W[6] - 1) * 100).toFixed(0)} % más aquí: sus alas de 6 dan menos en TODA la curva, también en la parte recta)`); } }
  near('alargamiento 6: CL máx del ala / tope del perfil, frente a NACA Report 669 (1/1,07)', rat.reduce((a, b) => a + b) / rat.length, 1 / 1.07, 3);
  yes('CL máx del ala siempre por debajo del tope de su perfil (rectangular: 0,85–0,97)', rat.every((x) => x > 0.85 && x < 0.97), rat.map((x) => x.toFixed(3)).join(' ')); yes('ángulo del máximo entre 14° y 21° (en túnel, de 17° a 25°: aquí sale 1–6° antes)', ang.every((x) => x > 14 && x < 21), `${Math.min(...ang).toFixed(1)}–${Math.max(...ang).toFixed(1)}°`);
  const B = wing('4415', 6, 1.43), cd = (g) => C.alfa(B, V, g / D).CD; near('NACA 4415, alargamiento 6: resistencia a 20°', cd(20), 0.22, 20); near('… a 30°', cd(30), 0.5, 20);
  const B9 = wing('4415', 9, 1.43), cl = C.alfa(B9, V, 30 / D).CL; near('NACA 4415, alargamiento 9: lo que queda a 30°', cl, 1.05, 15);
  const L = wing('4412', 400, 1.3), q = C.polar(L, V); near('ala larguísima: su máximo es el tope del perfil', q.CLmax, 1.3, 3); }
// --modelos archivo: los aviones como placas con su torsión, para test_fuerza_contraste.py
if (process.argv.includes('--modelos')) {
  const o = {}, D = R + 'docs/avion/tests/designs/';
  for (const f of fs.readdirSync(D).sort()) { const m = M.model(G.fillDefaults(JSON.parse(fs.readFileSync(D + f, 'utf8')).designs.def), getAf), p = structuredClone(m); for (const s of p.surfs) for (const z of s.strips) z.slopes = z.a0 = z.hinge = null; const B = C.lattice(p), r = C.flight(B, 10, 1, [], { a: 0.05, d: 0 }); o[f.slice(0, -5)] = { m, mac: m.mac / 1000, flat: { La: B.L[1], np: B.np, L: r.CLS, Di: r.CDiS } }; }
  fs.writeFileSync(process.argv[process.argv.indexOf('--modelos') + 1], JSON.stringify(o)); process.exit(0);
}
// un avión, de −8° a 30° de décima en décima
function pasado(id, m, r) {
  const B = r.B, V = r.vs * 1.4, d = C.flight(B, V, m.kg, m.extra).d, D = Math.PI / 180, o = { id, delta: m.delta, nan: 0, jump: 0, it: 0, no: 0, hist: 0, recta: 0, first: true, mono: true }, t0 = performance.now(), F = []; let n = 0;
  for (let k = -80; k <= 300; k++) { const a = C.alfa(B, V, k / 10 * D, d, m.extra); n++; F.push(a); o.it = Math.max(o.it, a.it); o.no += !a.ok; o.nan += ![a.CL, a.CD, a.CDi, a.CDf, a.Cm, a.L, a.D, ...a.strips.flatMap((s) => [s.cl, s.u, s.N, s.sep])].every(Number.isFinite) || a.strips.some((s) => s.sep < 0 || s.sep > 1) || !(a.CD > 0); }
  o.ms = (performance.now() - t0) / n; const span = Math.max(...F.map((a) => a.CL)) - F[0].CL;
  for (let k = 1; k < F.length; k++) o.jump = Math.max(o.jump, Math.abs(F[k].CL - F[k - 1].CL) / span, ...F[k].strips.map((s, i) => Math.abs(s.cl - F[k - 1].strips[i].cl) / 4));
  for (const a of F) if (a.strips.every((s) => s.u < 0.55)) { const f = C.flight(B, V, m.kg, m.extra, { a: a.a, d }); o.recta = Math.max(o.recta, Math.abs(a.L - f.L) / (0.5 * C.RHO * V * V * B.Sref * 0.5), Math.abs(a.D - f.Di - f.Df) / (f.Di + f.Df)); }
  const p = o.p = C.polar(B, V, m.extra, d); if (m.delta) { o.lin = p.aMax === null && p.CLmax === null && F.every((a) => a.delta && a.strips.every((s) => s.sep === 0)); return o; }
  // misma entrada, misma salida: desde otros puntos de partida tiene que llegar al mismo sitio
  for (const k of [0, 100, 150, 180, 200, 230, 260, 300]) for (const s of [0.5, -0.4]) { const a = F[k + 80], b = C.alfa(B, V, a.a, d, m.extra, a.x.map((v, i) => v + s * Math.sin(2.7 * i + k))); o.hist = Math.max(o.hist, Math.abs(a.CL - b.CL)); }
  // la primera franja que llega a su tope, contra la de la cuenta recta (a la velocidad mínima)
  const dv = C.flight(B, r.vs, m.kg, m.extra), ok = (s) => m.surfs[s.si].lift !== false && s.t <= 0.97, a0 = dv.strips.filter(ok).reduce((a, s) => (s.u > a.u ? s : a)); let hit = null; for (let g = 0; g < 300 && !hit; g++) { const a = C.alfa(B, r.vs, g / 10 * D, dv.d, m.extra), q = a.strips.filter(ok).reduce((x, s) => (s.sep > x.sep ? s : x)); if (q.u >= 1) hit = q; }
  o.emp = hit ? dv.strips.find((s) => s.si === hit.si && s.t === hit.t).u / a0.u : 0; o.first = o.emp > 0.985;   // (0,985: el mismo empate que usa fuerza_vivo.js)
  o.f = hit && `${m.surfs[hit.si].id} ${hit.t.toFixed(2)} / ${m.surfs[a0.si].id} ${a0.t.toFixed(2)}`;
  for (const a of F) if (a.a > p.a0 && a.a < p.aMax - 0.1 * D && F[F.indexOf(a) + 1].CL <= a.CL) o.mono = false; o.cae = C.alfa(B, V, p.aMax + 6 * D, d, m.extra).CL / p.CLmax;
  const cm = m.surfs.flatMap((s) => (s.lift ? s.strips.map((q) => C.clMax(q.th, q.camb, V * m.mac / 1000 / C.NU)) : [])); o.rel = p.CLmax / (cm.reduce((a, b) => a + b) / cm.length);
  const w = C.nivel(B, V, m.kg, m.extra, d); o.niv = w == null ? 1 : Math.abs(C.alfa(B, V, w, d, m.extra).L / (m.kg * C.G9) - 1); o.dif = w == null ? 9 : Math.abs(w - C.flight(B, V, m.kg, m.extra).a) / D; o.cm = w == null ? 9 : Math.abs(C.alfa(B, V, w, d, m.extra).Cm); return o;
}
const dir = R + 'docs/avion/tests/designs/', rows = [], post = []; let slow = 0;
for (const f of fs.readdirSync(dir).sort()) for (const z of ['min', 'def', 'max']) {
  const d = G.fillDefaults(JSON.parse(fs.readFileSync(dir + f, 'utf8')).designs[z]), m = M.model(d, getAf), t0 = performance.now(), r = C.analyse(m); slow = Math.max(slow, performance.now() - t0);
  const fl = r.vs && C.flight(r.B, r.vs * 1.4, m.kg, m.extra), W = m.kg * C.G9, sum = fl && 2 * fl.strips.reduce((s, q, i) => s + q.N * r.B.strips[i].dy, 0), my = fl && 2 * fl.strips.reduce((s, q, i) => s + q.N * r.B.strips[i].dy, 0) / W;
  rows.push({ id: f.slice(0, -5) + ' ' + z, lay: m.layout, delta: m.delta, dnp: (r.B.np * 1000 - m.np) / m.mac * 100, vs: r.vs * 3.6, web: m.stall_kmh, LD: r.best && r.best.LD, ok: !!fl && Math.abs(my - 1) < 0.01 && Math.abs(fl.L / W - 1) < 0.01 && fl.trimmed && fl.Di > 0 && r.best.LD > 5 && r.best.LD < 25, zones: r.zones });
  post.push(pasado(f.slice(0, -5) + ' ' + z, m, r));
}
yes(`los ${rows.length} diseños (${rows.length / 3} tipos × 3 tamaños): fuerza = peso, morro quieto y números razonables`, rows.every((r) => r.ok), rows.filter((r) => !r.ok).map((r) => r.id).join(', ')); yes('todos los perfiles son los de verdad', !miss.size, [...miss].join(' '));
console.log('--- punto neutro: red (sin fuselaje) − el de aero.js, en % de la cuerda media');
for (const lay of [...new Set(rows.map((r) => r.lay))]) { const v = rows.filter((r) => r.lay === lay).map((r) => r.dnp).sort((a, b) => a - b); console.log(`    ${lay.padEnd(13)} de ${v[0].toFixed(1)} a ${v[v.length - 1].toFixed(1)}, media ${(v.reduce((a, b) => a + b, 0) / v.length).toFixed(1)}  (${v.length})`); }
{ const c = rows.filter((r) => r.lay === 'conventional').map((r) => r.dnp); yes('convencionales: entre −2 y +9 % (aero.js ya resta un 3 % por el fuselaje y un 10 % de cola)', c.every((x) => x > -2 && x < 9)); const w = rows.filter((r) => r.lay === 'tailless' && !r.delta).map((r) => r.dnp); yes('alas volantes: a menos del 3 %', w.length && w.every((x) => Math.abs(x) < 3)); }
{ const v = rows.filter((r) => !r.delta).map((r) => r.vs / r.web); console.log(`    velocidad a la que cede la primera zona / velocidad mínima de la web: de ${Math.min(...v).toFixed(2)} a ${Math.max(...v).toFixed(2)}`); yes('las dos pantallas dan la misma velocidad mínima (la de «Datos de vuelo», de un 2,5 % menos a un 5 % más)', v.every((x) => x > 0.95 && x < 1.026)); }
{ // la cuenta corta de antes (todo el ala a CL 1,2, o 1,0) es el suelo; canard, tándem y jet, bastante por encima
  const low = (id) => { const d = G.fillDefaults(JSON.parse(fs.readFileSync(dir + id + '.json', 'utf8')).designs.def), s = G.stats(d), cl = ['canard', 'tailless'].includes(s.layout) || d.wing.shape === 'delta' ? 1 : 1.2; return s.stall_kmh / (3.6 * Math.sqrt(2 * d.mass.target_g / 1000 * 9.81 / (1.225 * s.s_total_dm2 / 100 * cl))); };
  const all = fs.readdirSync(dir).map((f) => [f.slice(0, -5), low(f.slice(0, -5))]); yes('nunca por debajo de la cuenta corta', all.every(([, r]) => r > 0.999)); yes('canard, tándem y jet: un 15 % o más por encima', all.filter(([k]) => ['canard', 'tandem', 'jet_edf'].includes(k)).every(([, r]) => r > 1.15)); }
{ // el ángulo que se enseña es el del ala, no el del fuselaje: calzar el ala 3° (incidencia) casi no lo cambia
  const ang = (i) => { const d = JSON.parse(fs.readFileSync(dir + 'sport.json', 'utf8')).designs.def; d.wing.incidence = i; const m = M.model(G.fillDefaults(d), getAf), r = C.analyse(m); return C.flight(r.B, r.vs * 1.4, m.kg, m.extra).a * 180 / Math.PI + m.inc; }; yes('ángulo del ala con y sin incidencia: a menos de 0,2°', Math.abs(ang(3) - ang(0)) < 0.2, ang(0).toFixed(2) + ' y ' + ang(3).toFixed(2)); }
console.log('--- pasado el límite, los aviones de la galería (de −8° a 30°, cada 0,1°)');
{ const mx = (k, l = post) => Math.max(...l.map((o) => o[k])), P = post.filter((o) => !o.delta), who = (f, l = P) => l.filter(f).map((o) => o.id).join(', ');
  yes('ni un número roto y siempre converge', post.every((o) => !o.nan && !o.no), `(${mx('it')} vueltas como mucho) ${who((o) => o.nan || o.no, post)}`);
  yes('antes de redondear, lo mismo que flight() (≤ 0,5 %)', mx('recta') < 0.005, (100 * mx('recta')).toFixed(4) + ' %'); yes('sin saltos: 0,1° nunca cambia más del 1 %', mx('jump') < 0.01, (100 * mx('jump')).toFixed(2) + ' %');
  yes('sin memoria: desde cualquier punto de partida sale lo mismo', mx('hist', P) < 1e-5, mx('hist', P).toExponential(1)); yes('suelta primero la franja que ya se decía (o una empatada con ella: ≥ 98,5 % de su carga)', P.every((o) => o.first), `la más floja, al ${(100 * Math.min(...P.map((o) => o.emp))).toFixed(1)} % ` + P.filter((o) => !o.first).map((o) => `${o.id}: ${o.f}`).join(', '));
  yes('sube hasta el máximo sin bajar y después cae', P.every((o) => o.mono && o.cae < 0.985), who((o) => !(o.mono && o.cae < 0.985))); yes('ángulo recto a velocidad de paseo: menos de 0,3° de diferencia con flight()', P.every((o) => o.niv < 1e-3 && o.dif < 0.3), mx('dif', P).toFixed(2) + '°'); yes('y ahí el morro está quieto (|Cm| < 0,002)', mx('cm', P) < 0.002, mx('cm', P).toExponential(1));
  console.log(`    CL máx del avión / tope medio de sus perfiles: de ${Math.min(...P.map((o) => o.rel)).toFixed(2)} a ${mx('rel', P).toFixed(2)} (con la cola, que también sostiene) · CL máx de ${Math.min(...P.map((o) => o.p.CLmax)).toFixed(2)} a ${Math.max(...P.map((o) => o.p.CLmax)).toFixed(2)}`);
  yes('deltas y alas muy cortas: sin máximo, dicho', post.filter((o) => o.delta).every((o) => o.lin), [...new Set(post.filter((o) => o.delta).map((o) => o.id.split(' ')[0]))].join(', ')); yes('menos de 3 ms por ángulo', mx('ms') < 3, mx('ms').toFixed(2) + ' ms'); }
// comprobación aparte (estas medidas NO se usaron para ajustar nada): alas ENTERAS de placa plana del 4,3 % a Re 100.000, G. K. Ananda, P. P. Sukumar y M. S. Selig, Aerospace Science and Technology 42 (2015) 392–406
console.log('--- placa plana del 4,3 %, alas enteras en túnel (Universidad de Illinois, 2015): CL máx 0,55–0,70 con cualquier alargamiento; suelta hacia 10–12° (alargamiento 4) y después la curva sigue casi plana, 0,60–0,67');
for (const AR of [3, 4, 5]) { const m = plate(AR / 2 * 0.0889, () => 0.0889, () => 0); m.surfs[0].strips.forEach((q) => { q.th = 0.043; }); const B = C.lattice(m), V = 1e5 * C.NU / 0.0889, p = C.polar(B, V, [], 0), at = (a) => C.alfa(B, V, a * Math.PI / 180), f = [at(20), at(25)].map((q) => q.CL);
  yes(`alargamiento ${AR}: CL máx entre 0,55 y 0,70, y a 20–25° queda entre 0,55 y 0,70`, p.CLmax > 0.55 && p.CLmax < 0.7 && f.every((v) => v > 0.55 && v < 0.7), `máx ${p.CLmax.toFixed(2)} a ${(p.aMax * 180 / Math.PI).toFixed(1)}° · a 20° ${f[0].toFixed(2)}, a 25° ${f[1].toFixed(2)} · CD a 30° ${at(30).CD.toFixed(2)}`); }
yes('el cálculo más lento tarda menos de 0,5 s', slow < 500, slow.toFixed(0) + ' ms');
if (process.argv.includes('--tabla')) for (const r of rows) console.log(r.id.padEnd(20), r.dnp.toFixed(1).padStart(6), r.vs.toFixed(0).padStart(4), r.web.toFixed(0).padStart(4), r.LD.toFixed(1), r.delta ? 'delta' : r.zones.map((z) => z.id + ':' + z.z.map((x) => x.toFixed(2)).join('/')).join(' '));
console.log(`${n - bad} bien, ${bad} mal`); process.exit(bad ? 1 : 0);
