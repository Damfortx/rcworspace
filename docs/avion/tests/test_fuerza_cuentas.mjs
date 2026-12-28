// «Las cuentas, en vivo» (fuerza_cuentas.js), rehechas a mano con los números que enseña cada línea. Uso: node docs/avion/tests/test_fuerza_cuentas.mjs
// Los 38 tipos con su equipo y con otra batería, en «Vuelo recto» y en «Ángulo de ataque», de 0,86 a 2,6 veces la mínima y de −5° a 25°, en los dos idiomas. (Los de la pantalla de verdad: test_fuerza_ui.py cuentas)
let lang = 'es'; globalThis.window = { i18n: { lang: () => lang } }; globalThis.document = { documentElement: { lang } };
const { SZ, EQ, g, bal, diseno, modulo, getAf } = await import('./tengo/lib.mjs');
const X = await modulo('fuerza_motor'), C = await modulo('fuerza_calc'), M = await modulo('fuerza_geo'), V_ = await modulo('fuerza_vivo'), Q = await modulo('fuerza_cuentas');
const num = (s) => s.replace(/−/g, '-').replace(/,/g, '.'), hace = (n) => { const t = num(n).replace(/½/g, '0.5').replace(/·/g, '*').replace(/²/g, '**2').replace(/³/g, '**3').replace(/√/g, 'Math.sqrt'); if (!/^[\d.()*/+\-\sMathsqr]+$/.test(t)) throw new Error(n); return Function('return ' + t)(); };
const mal = [], D = 180 / Math.PI, vistas = {}; let k = 0;
for (const T of SZ.TYPES) {
  const d = diseno(T.id, T.span.def), B0 = bal(d), e = X.equipo(d, { B: B0 }), casos = [[EQ.conPeso(d, B0), e]];
  if (e) { const b = X.baterias(e).filter((z) => z.va).at(-1), k2 = { ...e, s: b.s, mah: b.mah }; casos.push([X.pesa(d, k2, { getAf, B: B0, pieces: g.isFW(d) ? g.buildPreview(d, getAf).pieces : null }).d, k2]); }
  for (const [dd, eq] of casos) { const m = M.model(dd, getAf), { B, vs, zones } = C.analyse(m), G = eq && X.grupo(eq); if (!vs) continue; const c0 = V_.curva(C, m, B, vs), inc = m.inc || 0, S = B.Sref, W = m.kg * C.G9;
    for (const r of [0.86, 0.95, 1.02, 1.4, 2.6]) for (const an of [null, -5, 0, 4, 9, c0.aMax ?? 12, 25]) { lang = k % 2 ? 'es' : 'en'; const V = vs * r, q = 0.5 * C.RHO * V * V, f1 = C.flight(B, V, m.kg, m.extra); let f = f1, w;
      if (an === null) w = V_.vivo(m, V_.primero(m, zones), f1, C.flight(B, vs, m.kg, m.extra), vs, B); else { f = V_.puesto(C, m, B, V, (an - inc) / D); w = V_.angulo(m, B, f, V_.curva(C, m, B, V), m.kg, vs); Object.assign(f, { Di: f.CDi * q * S, Df: f.CDf * q * S }); }
      const Dr = f.Di + f.Df, Tn = G && (G.edf ? X.empujeA(G, V) : G.T0 * (1 - V / (X.LEY * G.Vp))), ga = G && !w.cae ? X.gas(G, V, Dr) : null;      // (como lineas() de fuerza_ui.js)
      const x = { V, q, S, b: m.b, c: B.mac, AR: m.b * m.b / S, W, Re: V * B.mac / C.NU, recto: an === null, R: c0.cla, a0: c0.a0, a: f.a * D + inc, L: f.L, CL: f.L / q / S, CDi: f.Di / q / S, CDf: f.Df / q / S, D: Dr, CLmax: c0.CLmax, Vmin: c0.CLmax ? Math.sqrt(2 * W / (C.RHO * S * c0.CLmax)) : null, vs, varias: false, suelto: w.roto > 0.02, motor: G ? { T0: G.T0, Vp: G.Vp, T: Math.max(0, Tn), sube: (Math.max(0, Tn) - Dr) * V / W, W0: G.W0, Wh: G.Wh, gas: ga, nn: ga && ga.gas, edf: G.edf } : null };
      for (const l of Q.cuentas(x)) { if (!l.n) continue; k++; vistas[l.k] = (vistas[l.k] || 0) + 1; const a = l.k === 'T' ? Math.max(0, hace(l.n)) : hace(l.n), b = parseFloat(num(l.r)), tol = Math.max(0.006 * Math.abs(l.v), l.k === 'sube' ? 0.0015 * (x.motor.T + Dr) * V / W : l.k === 'T' ? 0.0012 * x.motor.T0 : l.k === 'CL' ? 0.004 : 1e-9);
        if (!(Math.abs(a - l.v) <= tol)) mal.push(`${T.id} ${l.k}: ${l.n} = ${a.toPrecision(4)}, dice ${l.r}`); if (!(Math.abs(b - l.v) <= 0.0055 * Math.abs(l.v) + 1e-3)) mal.push(`${T.id} ${l.k}: escribe ${l.r} y es ${l.v}`); } } }
}
const ok = !mal.length && k > 20000 && Object.keys(vistas).length === 14; console.log(`${ok ? 'OK ' : 'MAL'} ${k} líneas rehechas con sus propios números dan lo que dicen`, JSON.stringify(vistas), mal.slice(0, 8).join('\n')); process.exit(ok ? 0 : 1);
