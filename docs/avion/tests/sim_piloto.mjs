// Piloto automático sencillo para probar sim_fisica.js: despega (o lo lanzan), sube, vuela un circuito y aterriza. Sólo mira lo que vería una persona con
// buenos instrumentos (S.estado) y sabe cuánto manda cada palanca (medido con S.prueba).
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), PI = Math.PI, ang = (a) => { while (a > PI) a -= 2 * PI; while (a < -PI) a += 2 * PI; return a; };
export function piloto(S, Mo, euler, o = {}) {
  const vm = S.minima(), I = Mo.I, V0 = o.V || Math.max(1.4 * vm, 1), base = S.prueba({ V: V0, a: S.inicio ? S.inicio.a : 0.05, mandos: S.trim }), d = 0.3, der = (f, k, i) => { const m = { ...S.trim }; m[f] += d; return (S.prueba({ V: V0, a: S.inicio ? S.inicio.a : 0.05, mandos: m }).M[k] - base.M[k]) / d / I[i]; };
  const Me = der('ele', 1, 1), Ma = der('ail', 0, 0), Mr = der('rud', 2, 2), conMotor = (Mo.motores || []).length > 0, tieneAil = Math.abs(Ma) > 3; let iz = 0, iv = S.inicio ? S.inicio.gas : 0, fase = S.modo === 'pista' ? 'rueda' : conMotor ? 'sube' : 'circuito', t0 = 0, rumbo = 0, a0 = S.inicio ? S.inicio.a : 0.05, maxA = 0, posa = false; let h0 = o.h || 22;      // o.guia(estado, fase) → {rumbo, alto, baja}: por dónde ir (sim_vuelta.mjs); sin ella, un cuadro que no vuelve a la pista
  // cuánto puede levantar el morro rodando sin dar con la cola o la hélice de atrás en el suelo
  let hueco = 0.4; if (Mo.parado) { const R = Mo.tren.filter((q) => q.rueda && q.p[0] < 0.08), x = Math.min(...R.map((q) => q.p[0])), z = Math.max(...R.map((q) => q.p[2] + q.radio)); if (R.length && Mo.parado.cabeceo < 0.06) for (const q of Mo.puntas) if (q.p[0] < x - 0.03) hueco = Math.min(hueco, 0.75 * Math.atan2(z - q.p[2], x - q.p[0])); }
  const euler0 = Mo.parado ? Math.min(Mo.parado.cabeceo, a0) : a0, colaAbajo = !!(Mo.parado && Mo.parado.cabeceo > 0.06);
  return { get fase() { return fase; }, vm, V0, der: { Me, Ma, Mr }, manda(dt) {
    const e = S.estado, [fi, th, psi] = euler(e.q), V = Math.max(e.V, 0.6 * vm), k = (V0 / V) ** 2, t = e.t, vz = -e.vel[2]; let hz, gas, fc, Vc = V0; maxA = Math.max(maxA, e.alt);
    const G = o.guia && fase !== 'rueda' ? o.guia(e, fase) : null; if (G && G.alto) h0 = G.alto;
    if (fase === 'rueda') { const listo = e.V > 1.15 * vm; if (e.alt > (Mo.parado ? Mo.parado.h : 0.2) + 1.5) { fase = 'sube'; t0 = t; } hz = null; gas = clamp(0.3 + t, 0, 1); fc = 0;
      const tc = listo ? Math.min(a0 + 0.16, hueco) : Math.min(euler0, hueco); let ele = e.V < 0.5 * vm ? (colaAbajo ? 0.5 : 0) : clamp(((tc - th) * 20 - 6 * e.w[1]) / Me * k, -1, 1); if (e.V > 1.25 * vm && e.enSuelo && th < 0.4 * tc) ele = Math.max(ele, 0.45); return { thr: gas, ele, ail: clamp((-fi * 20 - 6 * e.w[0]) / (tieneAil ? Ma : 60) * k, -1, 1), rud: clamp(-1.8 * psi - 0.5 * e.w[2] - 0.06 * e.pos[1], -1, 1) }; }
    if (fase === 'sube') { hz = clamp(0.8 * (h0 - e.alt), -1, 0.22 * V); fc = 0; if (t - t0 > 12 || e.alt > h0 - 3) { fase = 'circuito'; t0 = t; } }
    else if (fase === 'circuito') { hz = clamp(0.6 * (h0 - e.alt), -1.5, 0.2 * V); rumbo = G ? G.rumbo : Math.floor((t - t0) / 9) * PI / 2; fc = clamp(1.4 * ang(rumbo - psi), -0.6, 0.6); if ((G ? G.baja : t - t0 > (o.dura || 60)) || (!conMotor && e.alt < 9) || e.bateria < 0.08) { fase = 'baja'; t0 = t; rumbo = psi; } }
    else if (fase === 'baja') { if (G) rumbo = G.rumbo; fc = clamp(1.2 * ang(rumbo - psi), -0.35, 0.35); Vc = 1.3 * vm; const h = e.alt - (Mo.parado ? Mo.parado.h : 0.15); hz = -clamp(0.35 * h + 0.1, 0.3, 1.5); if (h < 0.8) posa = true; if (posa) hz = -0.35; if (h < 1.2) fc = clamp(0.5 * ang(rumbo - psi), -0.05, 0.05);  if (e.enSuelo && h < 0.3) { fase = 'suelo'; t0 = t; } }
    else if (e.alt > (Mo.parado ? Mo.parado.h : 0.15) + 0.35 && t - t0 < 8) { fase = 'baja'; hz = -0.35; fc = 0; }
    else return { thr: 0, ele: e.V > 0.75 * vm ? clamp(((colaAbajo ? 0.5 * euler0 : 0.02) - th) * 12 / Me * k - 6 * e.w[1] / Me * k, -0.5, 0.5) : colaAbajo ? 0.6 : 0, ail: clamp(-fi * 2, -1, 1), rud: clamp(1.5 * ang(rumbo - psi) - 0.5 * e.w[2], -1, 1), freno: colaAbajo ? 0.15 : 0.6, flap: 0 };
    if (!conMotor || (o.sinGas && fase !== 'sube')) { hz = null; }
    let tc; if (hz === null) { const Vq = fase === 'baja' ? 1.35 * vm : 1.4 * vm, h = e.alt; iz = clamp(iz + 0.02 * (V - Vq) * dt, -0.3, 0.3); tc = clamp(a0 - 0.08 + 0.06 * (V - Vq) + iz, -0.5, 0.35); if (fase === 'baja' && h < 1.6) tc = a0 + clamp((V - vm) * 0.03, 0, 0.09); gas = 0; }
    else { iz = clamp(iz + 0.05 * (hz - vz) * dt, -0.15, 0.15); tc = a0 * Math.min(2, (V0 / V) ** 2) + clamp(hz / V, -0.3, 0.3) + iz + 0.05 * (hz - vz) / Math.max(1, V / 8) + 0.1 * fi * fi * Math.min(1, V0 / V); iv = clamp(iv + 0.08 * (Vc - e.V) * dt, 0, 1); gas = clamp(iv + 0.18 * (Vc - e.V) + 1.2 * Math.max(0, hz) / V, 0, 1); }
    if (posa) gas = 0; if (e.V < 1.1 * vm && fase !== 'baja') tc = Math.min(tc, a0 + 0.1);
    const pcm = clamp(3 * (fc - fi), -1.5, 1.5), ail = tieneAil ? (pcm - e.w[0]) * 9 / Ma * k : 0, ry = 9.81 / V * Math.tan(fi) * Math.cos(th), rud = clamp((tieneAil ? 0.8 * (ry - e.w[2]) * 6 / (Math.abs(Mr) > 2 ? Mr : 60) * k : 0.9 * (fc - fi) - 0.25 * e.w[0]) + (tieneAil && Math.abs(Mr) > 2 ? 4 * e.beta / Mr * k : 0), -0.7, 0.7);
    return { thr: gas, ele: clamp(((tc - th) * 30 - 8 * (e.w[1] - ry * Math.sin(fi))) / Me * k, -1, 1), ail: clamp(ail, -1, 1), rud };
  } };
}
