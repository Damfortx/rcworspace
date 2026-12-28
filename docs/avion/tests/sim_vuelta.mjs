// Un vuelo entero para probar el simulador: despegar (o lanzarlo), una vuelta en cuadro, dejarlo sin velocidad arriba hasta que suelta el ala, sacarlo de ahí y aterrizar.
// El que pilota es sim_piloto.mjs; aquí sólo se le quitan las palancas un momento para la pérdida, como haría una persona: sin gas y tirando poco a poco.
import { piloto } from './sim_piloto.mjs';
export function vuelta(S, Mo, euler, o = {}) {
  const conMotor = (Mo.motores || []).length > 0, H = { despega: null, giro: 0, perdida: null, sale: null, bajo: 1e9, tope: 0, fases: [], vueltas: 0 }, h = o.h || 32;
  // el circuito de cualquier campo: por delante de quien pilota (que mira al este), dos vueltas (la primera, alta, para la pérdida; la segunda, bajando) y a la pista de cara al viento
  const vm = S.minima(), R = Math.max(22, (1.5 * vm) ** 2 / 9.81 / 0.62), P = conMotor ? [[60, 12], [70, 40 + R], [-70, 40 + R], [-75, 12], [60, 12], [75, 30 + 1.5 * R], [-80 - 4 * vm, 30 + 1.5 * R], [-90 - 5 * vm, R]] : [[40, 45], [-45, 45], [-90, 20]]; let i = 0, hecha = false;
  const guia = (e, fase) => { const [n, x] = e.pos; if (fase === 'baja' || fase === 'suelo' || i >= P.length) { const psi = euler(e.q)[2]; return { rumbo: Math.max(-0.7, Math.min(0.7, -0.045 * x - 0.03 * e.vel[1])), alto: 9, baja: Math.abs(psi) < 0.35 && Math.abs(x) < 9 || n > -45 }; } const [a, b] = P[i], d = Math.hypot(a - n, b - x); if (d < R * 0.9 || (i === P.length - 1 && conMotor && x < R + 12)) { i++; H.vueltas = i; } return { rumbo: Math.atan2(b - x, a - n), alto: i < 4 || !hecha ? h : Math.max(9, 24 - 5 * (i - 4)), baja: false }; };
  const q = piloto(S, Mo, euler, { h, guia: o.recto ? null : guia, dura: o.dura || (conMotor ? 46 : 22) });
  let fase = 'normal', t1 = 0, ele = 0, cir = null, psi0 = null, ps = 0, v0 = 0;
  const manda = (dt) => {
    const e = S.estado, t = e.t, [fi, th, psi] = euler(e.q), mos = (n) => { if (H.fases[H.fases.length - 1]?.[0] !== n) H.fases.push([n, +t.toFixed(1), +e.alt.toFixed(1)]); };
    if (!e.enSuelo && e.alt > 2.5 && H.despega == null) { H.despega = +t.toFixed(1); H.donde = Math.round(Math.hypot(e.pos[0] + (S.modo === 'pista' ? 60 : 0), e.pos[1])); }
    if (psi0 != null) { let d = psi - ps; d -= 2 * Math.PI * Math.round(d / (2 * Math.PI)); if (fase === 'normal') H.giro += d * 180 / Math.PI; } psi0 = ps = psi; H.tope = Math.max(H.tope, e.alt);
    if (q.fase === 'circuito' && cir == null) cir = t;
    if (fase === 'normal' && !hecha && cir != null && t - cir > (o.cuando ?? (conMotor ? (o.recto ? 36 : 5) : 3)) && Math.abs(fi) < 0.3 && (o.recto || !conMotor || i === 2) && e.alt > (conMotor ? 18 : 14)) { fase = 'pierde'; hecha = true; t1 = t; ele = 0; v0 = e.alt; }
    if (fase === 'pierde') { mos('sin gas y tirando'); ele = Math.min(1, ele + dt / 2.5); if (e.pierde > 0.3 && H.perdida == null) H.perdida = { V: +(e.V * 3.6).toFixed(0), alt: +e.alt.toFixed(1), aoa: Math.round(e.aoa * 57.3), t }; if (H.perdida && t - H.perdida.t > 0.7 || t - t1 > 9 || e.alt < 9) { fase = 'sale'; t1 = t; H.fiMax = 0; } return { thr: 0, ele, ail: Math.max(-1, Math.min(1, -fi * 0.8)), rud: 0 }; }
    if (fase === 'sale') { mos('saliendo'); H.bajo = Math.min(H.bajo, e.alt); H.fiMax = Math.max(H.fiMax, Math.abs(fi) * 57.3); if (e.V > 1.25 * q.vm && e.pierde < 0.1 || t - t1 > 4) { fase = 'normal'; H.sale = { t: +(t - t1).toFixed(1), baja: +(v0 - H.bajo).toFixed(1), fi: Math.round(H.fiMax) }; } return { thr: conMotor ? 0.7 : 0, ele: e.pierde > 0.1 ? -0.25 : 0, ail: Math.max(-1, Math.min(1, -fi * 1.2 - 0.15 * e.w[0])), rud: 0 }; }
    mos(q.fase); return q.manda(dt);
  };
  return { H, manda, get fase() { return fase === 'normal' ? q.fase : fase; }, vm: q.vm };
}
