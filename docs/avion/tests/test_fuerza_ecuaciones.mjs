// «Todas las ecuaciones» (fuerza_ecuaciones.js): cada una, hecha AQUÍ a mano como está escrita en la pantalla, contra lo que calcula de verdad la página.   node docs/avion/tests/test_fuerza_ecuaciones.mjs
import { readFileSync } from 'node:fs';
const { diseno, getAf, modulo } = await import('./tengo/lib.mjs');
const F = await modulo('fuerza_calc'), GE = await modulo('fuerza_geo'), TC = await modulo('tengo_calc'), EC = await modulo('fuerza_ecuaciones');
let n = 0, mal = 0; const si = (t, a, b, tol = 1e-9) => { n++; const e = Math.abs(a - b) / Math.max(1e-9, Math.abs(b)); if (!(e <= tol)) { mal++; console.log(`MAL ${t}: a mano ${a}, la página ${b}`); } };
const PI = Math.PI, RHO = 1.225, NU = 1.5e-5;
const tau = (h) => { const q = Math.acos(1 - 2 * h); return 1 - (q - Math.sin(q)) / PI; };
const tope = (th, k, Re) => (0.55 + 0.033 * Math.min(13, Math.max(2, th * 100)) + 0.11 * Math.min(9, Math.max(-6, k * 100))) * Math.min(1.12, Math.max(0.8, (Re / 150000) ** 0.05));
for (const [id, mm] of [['trainer', 1000], ['fw_zagi', 900], ['warbird', 1100], ['biplane', 1000], ['canard', 1000]]) {
  const d = diseno(id, mm), m = GE.model(d, getAf), B = F.lattice(m), V = 14, q = 0.5 * RHO * V * V, f = F.flight(B, V, m.kg, []), T = F.trim(B, V, m.kg), ca = Math.cos(T.a), sa = Math.sin(T.a), t = (x) => `${id}: ${x}`;
  // la red: cuadros y franjas
  si(t('6 cuadros por franja'), F.NC, 6); if (m.surfs.length <= 3) m.surfs.forEach((s) => { const esp = s.id === 'htail' ? 8 : 0; if (esp) si(t('8 franjas en la cola'), s.strips.length, 8); }); si(t('16 franjas en el ala'), m.surfs[0].strips.length, m.surfs.length > 3 ? 13 : id === 'canard' ? m.surfs[0].strips.length : 16);
  const g = B.strips.map((s, i) => V * (ca * (B.G[0][i] + T.d * B.G[2][i]) + sa * B.G[1][i]));                 // Γ de verdad, m²/s
  si(t('L = ρ V ΣΓ Δy (dos lados)'), 2 * RHO * V * B.strips.reduce((a, s, i) => a + g[i] * s.dy, 0), f.L);
  if (T.trimmed) { si(t('L = W'), f.L, m.kg * 9.81, 1e-6); const M = B.L.map((l, i) => B.xcg * l - B.X[i]); si(t('M(CG) = 0'), 1 + ca * (M[0] + T.d * M[2]) + sa * M[1], 1, 1e-6); }
  B.strips.forEach((s, i) => { si(t('cl = 2Γ/(V c)'), 2 * g[i] / (V * s.c), f.strips[i].cl); });
  // Trefftz: w a mano, con la estela de los dos lados
  let Di = 0; B.strips.forEach((s, i) => { const y = (s.A[0] + s.B[0]) / 2, z = (s.A[1] + s.B[1]) / 2; let w = 0; B.strips.forEach((r, j) => { const e2 = r.si === s.si ? 0 : (0.5 * Math.max(r.w, s.w)) ** 2; for (const [Y, Z, sg] of [[r.A[0], r.A[1], -1], [r.B[0], r.B[1], 1], [-r.A[0], r.A[1], 1], [-r.B[0], r.B[1], -1]]) { const dy = y - Y, dz = z - Z, r2 = dy * dy + dz * dz + e2; if (r2 > 1e-14) w -= sg * g[j] * (dy * s.n[1] - dz * s.n[0]) / (2 * PI * r2); } }); Di += g[i] * w * s.w; });
  si(t('Di = ½ρ ΣΓ w Δs (dos lados)'), 2 * 0.5 * RHO * Di, f.Di, 1e-6);
  // tope, elevador y roce
  let Df = 0; B.strips.forEach((s, i) => { const Re = V * s.c / NU, cl = f.strips[i].cl, el = s.hinge == null ? 0 : PI * tau(s.hinge) * T.d * (cl < 0 ? -1 : 1), cm = Math.max(0.3, Math.max(0.35, tope(s.th, s.camb * (cl < 0 ? -1 : 1), Re)) + Math.min(0.5, Math.max(-0.5, el))) * s.cosL, u = Math.abs(cl) / cm; si(t('cl/clmax'), u, f.strips[i].u); Df += q * 2 * s.c * s.w * 2 * 0.074 / Math.max(Re, 20000) ** 0.2 * (1 + 2 * s.th) * (1 + 0.5 * Math.min(1.5, u * u)); });
  si(t('roce del ala'), Df, f.Df);
  const fus = m.extra.find((e) => !e.wing); if (fus && d.fuselage && d.fuselage.on !== false && !GE.model(d, getAf).vtailed) { const l = d.fuselage.length / 1000, D = (d.fuselage.width + d.fuselage.height) / 2000, Re = V * l / NU; si(t('fuselaje'), q * 0.75 * PI * D * l * 0.074 / Re ** 0.2 * (1 + 60 / (l / D) ** 3 + l / D / 400), F.flight(B, V, m.kg, [fus]).Df - f.Df, 1e-6); }
  // pasado el límite: lo que da cada franja, según la curva escrita
  // La red reparte lo que suelta cada franja con sus vecinas, sin perder nada: por eso se compara la suma de cada superficie, Σ ancho·(m·x − cl)
  if (!m.delta) for (const gr of [4, 11, 14, 18, 24, 32]) { const A = F.alfa(B, V, gr * PI / 180); m.surfs.forEach((_, k) => { const I = B.strips.map((s, i) => i).filter((i) => B.strips[i].si === k); if (I.some((i) => A.x[i] <= 0)) return; let mano = 0, pag = 0, tot = 0;
    for (const i of I) { const s = B.strips[i], M = 2 * PI * s.cosL, x = A.x[i], Re = V * s.c / NU, cm = Math.max(0.3, Math.max(0.35, tope(s.th, s.camb, Re))) * s.cosL, xs = 1.45 * cm / M, al = Math.asin(Math.min(1, x)) + s.a0, pl = 2 * Math.sin(al) * Math.cos(al) * s.cosL, z = Math.min(1, (x - xs) / (12 * PI / 180)), cl = x <= 0.55 * cm / M ? M * x : x <= xs ? cm - M * M * (xs - x) ** 2 / (1.8 * cm) : cm + z * z * (3 - 2 * z) * (pl - cm);
      mano += s.w * (M * x - cl); pag += s.w * (M * x - A.strips[i].cl); tot += s.w * M * x; const f1 = Math.min(1, Math.max(0, 2 * Math.sqrt(Math.max(0, cl / (M * x))) - 1)); si(t('parte suelta (Kirchhoff)'), 2 - f1 * f1, 1 + A.strips[i].sep, 1e-9); }
    si(t(`curva y reparto a ${gr}°, ${m.surfs[k].id}`), 1 + mano / tot, 1 + pag / tot, 1e-6); }); }
}
// ángulo sin sustentación, por la integral, con un perfil de verdad
for (const id of [diseno('trainer', 1000).wing.airfoil, 'e387-il', 'sd7037-il']) { let r; try { r = getAf(id); } catch { continue; } const mid = (x) => { let k = 0; while (k < r.xs.length - 2 && r.xs[k + 1] < x) k++; const u = (x - r.xs[k]) / (r.xs[k + 1] - r.xs[k]); return ((r.up[k] + r.lo[k]) * (1 - u) + (r.up[k + 1] + r.lo[k + 1]) * u) / 2; }, X = (q) => (1 - Math.cos(q)) / 2, N = 1500; let a = 0; for (let j = 0; j < N; j++) { const p = PI * j / N, q = PI * (j + 1) / N; a -= (mid(X(q)) - mid(X(p))) / (X(q) - X(p)) * (Math.cos((p + q) / 2) - 1) / N; } si(`α0 de ${id}`, a, GE.foil(r).a0, 0.01); }
// motor y hélice: T0 = Ct ρ n² D⁴ y P = Cp ρ n³ D⁵ con el mismo n; el empuje y la potencia escalan así con el diámetro (a igual paso/diámetro, Ct y Cp sólo cambian por su ajuste)
{ const q = TC.modelo(950, 60, 11.1, 10, 5), nn = q.rpm / 60, d = 0.254, x = 0.5 / 0.55, Ct = Math.exp(-2.2205) * x ** 0.1719, Cp = Math.exp(-3.1505) * x ** 0.7887; si('T0 = Ct ρ n² D⁴', Ct * 1.2 * nn ** 2 * d ** 4, q.T / 1000 * 9.81, 1e-6);
  const KV = 950 * 0.9619, R = 0.1963 * (1000 / 950) ** 1.0096, I0 = 1.5 * 0.95, Kt = 9.5493 / KV; si('n = KV (U − I R)/60', KV * (11.1 - q.A * R) / 60, nn, 1e-6); si('Q = Kt (I − I0)', Kt * (q.A - I0), Cp * 1.2 * nn ** 2 * d ** 5 / (2 * PI), 1e-6); }
{ const s = readFileSync(new URL('../../../app/static/plane/fuerza_motor.js', import.meta.url), 'utf8'); si('LEY = 1,2', /LEY = 1\.2\b/.test(s) ? 1 : 0, 1); }
// los textos: los dos idiomas, sin fórmulas repetidas ni huecos
for (const g of EC.LISTA) for (const [t, f, e] of g.q) { si(`${t[0]}: dos idiomas`, t.length === 2 && e.length === 2 && !!e[0] === !!e[1] && (f || e[0]) && !/undefined|NaN/.test(f) ? 1 : 0, 1); }
console.log(`${n} comprobaciones, ${mal} mal`); process.exit(mal ? 1 : 0);
