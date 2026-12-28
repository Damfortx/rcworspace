// ¿Aguanta la cola fina? Cuentas a mano de flexión, torsión, abolladura de la piel y flameo, con el mando a fondo a la velocidad máxima.
//   node cola_resiste.mjs [--todo]     RAIZ=<proyecto>: otra carpeta
// NO es un ensayo. Lo que es supuesto y no está medido: LW-PLA espumado a 0,8 g/cm³ con E = 1200 MPa, G = 430 MPa y 8 MPa de tracción ENTRE capas (la cola se imprime de pie:
// la flexión tira de una capa contra otra); varilla de carbono con E = 110 GPa y 600 MPa; CL máximo de la cola con el mando a fondo, 0,9; rendimiento de la hélice 0,6; CD0 = 0,035.
import { readFileSync } from 'node:fs';
import { SZ, g, diseno, bal, modulo } from './tengo/lib.mjs';
const AE = await modulo('aero'), E = 1200, G = 430, TR = 8, EC = 110000, SC = 600, todo = process.argv.includes('--todo'), RHO = 1.225; let mal = 0, n = 0;
for (const T of SZ.TYPES) for (const q of ['min', 'def', 'max']) {
  const d = diseno(T.id, T.span[q]); if (g.isFW(d)) continue; const B = bal(d), S = g.stats(d).S_mm2 / 1e6, P = B.E.P || 0, M = B.M / 1000;
  const V = P ? 0.95 * Math.cbrt(2 * 0.6 * P / (RHO * S * 0.035)) : 2.5 * Math.sqrt(2 * M * 9.81 / (RHO * S * 1.1)), Q = 0.5 * RHO * V * V / 1e6;      // N/mm²; sin motor, 2,5 veces la pérdida
  for (const k of ['htail', 'vtail']) {
    const s = d[k]; if (!g.isOn(d, k)) continue; const st = s.structure, cr = +s.root_chord, ct = +s.tip_chord, L = k === 'htail' ? +s.span / 2 : +s.height, t = st.mode === 'shell' ? +st.wall : 0.8, h = 0.09 * cr;
    const A = L * (cr + ct) / 2, F = Q * A * 0.9, y = L / 3 * (cr + 2 * ct) / (cr + ct), Mf = F * y, I = 2 * cr * t * (h / 2) ** 2 * 0.53, sp = (s.spars || [])[0], Ic = sp ? Math.PI * sp.d ** 4 / 64 : 0, kc = EC * Ic / (E * I + EC * Ic);
    const sig = Mf * (1 - kc) * (h / 2) / I, varilla = sp ? Mf * (sp.d / 2) / Ic / SC : null;      // varilla: qué parte de lo que aguanta gastaría ELLA SOLA
    const a = +st.rib_spacing || 60, b = 0.65 * cr, R = cr * cr / (4 * h), abolla = 0.904 * E * (t / b) ** 2 * (b / a + a / b) ** 2 + 0.3 * E * t / R;
    const Ac = 0.68 * h * cr, GJ = 4 * Ac * Ac * G * t / (2.04 * cr), giro = F * 0.25 * (cr + ct) / 2 * L / 2 / GJ * 57.3;
    const Js = 0.14 * cr * h ** 3, GE = GJ / Js, AR = L * L / A, lam = ct / cr, Vf = 340 * Math.sqrt(GE / (1.337 * AR ** 3 * 0.101 * (lam + 1) / (2 * (AR + 2) * 0.09 ** 3)));      // NACA TN 4197, con la rigidez de verdad del cajón
    // una piel abollada sigue llevando carga por los bordes (von Kármán): se cuenta que aguanta √(abolladura × rotura)
    const aguanta = Math.sqrt(Math.min(abolla, TR) * TR), ok = (sig < aguanta || (varilla !== null && varilla < 1)) && giro < 3 && Vf > 1.5 * V; n++; if (!ok) mal++;
    if (todo || !ok) console.log(`${ok ? '   ' : 'MAL'} ${T.id} ${T.span[q]} ${k}: ${st.mode} ${t} · raíz ${cr} · largo ${L.toFixed(0)} · ${(V * 3.6).toFixed(0)} km/h · ${F.toFixed(1)} N · ${sig.toFixed(2)} MPa de ${TR} · se abolla a ${abolla.toFixed(2)}, aguanta ${aguanta.toFixed(2)} · varilla ${sp ? sp.d + ' mm, ' + (100 * varilla).toFixed(0) + ' %' : 'no'} · gira ${giro.toFixed(2)}° · flameo ${(Vf * 3.6).toFixed(0)} km/h`);
  }
}
console.log(`${n} colas, ${mal} no llegan`); process.exit(mal ? 1 : 0);
