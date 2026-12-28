// «La fuerza del ala»: LAS CUENTAS, en vivo. Sin DOM (se prueba en node y en la página). Cada línea lleva la fórmula en símbolos (f), la misma con los números de AHORA (n) y
// el resultado (r). Los números son los mismos que usa la pantalla (salen de `x`, que arma fuerza_ui.js); n se escribe de forma que, hecha a mano, da r: así lo comprueban las pruebas.
import { T, en } from './fuerza_txt.js?v=4';

const NF = {}, num = (v, o, k) => (NF[(en() ? 'en' : 'es') + k] ||= new Intl.NumberFormat(en() ? 'en-US' : 'es-ES', { useGrouping: false, ...o })).format(v).replace('-', '−');
export const cifra = (v, k = 4) => num(Math.abs(v) < 1e-9 ? 0 : v, { maximumSignificantDigits: k }, `s${k}`);
export const fijo = (v, k = 0) => num(Math.abs(v) < 0.5 / 10 ** k ? 0 : v, { maximumFractionDigits: k, minimumFractionDigits: k }, `f${k}`);
const res = (v, k = 3) => num(Math.abs(v) < 1e-9 ? 0 : v, { maximumSignificantDigits: k, minimumSignificantDigits: k }, `r${k}`);
const g = (N) => `${fijo(N / 9.81 * 1000)} g`, resta = (v, t) => (v < 0 ? `(${t})` : t), sub = (a, b) => `${a}<sub>${b}</sub>`;
const kmh = (v) => (en() ? `${fijo(v * 3.6)} km/h, ${fijo(v * 2.23694)} mph` : `${fijo(v * 3.6)} km/h`);

/* con qué se hacen: [símbolo, valor, qué es] */
export const datos = (x) => [['ρ', `${cifra(1.225)} kg/m³`, T('peso del aire')], ['V', `${cifra(x.V)} m/s`, T('velocidad')], ['S', `${cifra(x.S)} m²`, T('superficie del ala')], ['c', `${cifra(x.c)} m`, T('ancho medio del ala')], ['AR', cifra(x.AR), T('largo entre ancho')], ['W', `${cifra(x.W)} N (${g(x.W)})`, T('peso')]];

/* → [{g: grupo, k, t: qué es, f: símbolos (HTML), n: números, v: valor, r: resultado, e: explicación, x: aviso o ''}] */
export function cuentas(x) {
  const c = cifra, CL = sub('C', 'L'), CLm = sub('C', 'Lmáx').replace('máx', en() ? 'max' : 'máx'), CDi = sub('C', 'Di'), CDf = sub('C', 'Df'), CD = sub('C', 'D'), Vm = sub('V', en() ? 'min' : 'mín'), L = [], pon = (...a) => { const [gr, k, t, f, n, v, r, e, av = ''] = a; L.push({ g: gr, k, t, f, n, v, r, e, x: av }); };
  pon('aire', 'q', T('Presión del aire'), 'q = ½ · ρ · V²', `½ · ${c(1.225)} · ${c(x.V)}²`, x.q, `${res(x.q)} N/m²`, T('El doble de rápido empuja cuatro veces más.'));
  pon('aire', 'Re', T('Número de Reynolds'), 'Re = V · c / ν', `${c(x.V)} · ${c(x.c)} / ${c(0.000015)}`, x.Re, c(x.Re, 3), T('Tamaño por velocidad. Cuanto más bajo, antes suelta el ala.'));
  const recta = x.R * (x.a - x.a0), dif = Math.abs(recta - x.CL) > Math.max(0.006, 0.012 * Math.abs(recta));
  pon('ala', 'CL', T('Cuánto levanta'), `${CL} = ${sub('C', 'Lα')} · (α − ${sub('α', '0')})`, `${c(x.R)} · (${c(x.a)} − ${resta(x.a0, c(x.a0))})`, recta, x.pide || !dif ? res(recta) : `${res(recta)}; ${T('real {}', res(x.CL))}`, T('α es el ángulo del ala en grados; α₀, el ángulo en el que no levanta nada.'),
    x.pide ? T('El ala no puede dar tanto: su tope es {}.', res(x.CLmax)) : dif ? (x.suelto ? T('En línea recta daría {}. El aire ya se suelta y da {}.', res(recta), c(x.CL)) : T('En línea recta daría {}. La cuenta completa da {}.', res(recta), c(x.CL))) : '');
  pon('ala', 'L', T('Fuerza del ala'), `L = q · S · ${CL}`, `${c(x.q)} · ${c(x.S)} · ${resta(x.CL, c(x.CL))}`, x.L, `${res(x.L)} N = ${g(x.L)}`, x.pide ? T('Es la fuerza que haría falta para volar recto.') : x.recto ? T('En vuelo recto es igual al peso: {}.', g(x.W)) : T('El avión pesa {}.', g(x.W)));
  if (x.CLmax) pon('lento', 'Vmin', T('Lo más lento'), `${Vm} = √(2 · W / (ρ · S · ${CLm}))`, `√(2 · ${c(x.W)} / (${c(1.225)} · ${c(x.S)} · ${c(x.CLmax)}))`, x.Vmin, `${res(x.Vmin)} m/s (${fijo(x.Vmin * 3.6)} km/h)`, T('Con el ala entera en su máximo. El primer trozo empieza a soltar antes, a {}.', kmh(x.vs)));
  const e = x.CL ** 2 / (Math.PI * x.AR * x.CDi), va = x.CDi > 1e-5 && Math.abs(x.CL) > 0.05 && e > 0.2 && e < 3;
  pon('freno', 'CDi', T('Freno por sostenerse'), `${CDi} = ${CL}² / (π · AR · e)`, va ? `${resta(x.CL, c(x.CL))}² / (${c(Math.PI)} · ${c(x.AR)} · ${c(e)})` : c(x.CDi), x.CDi, res(x.CDi), T('e dice lo bien repartida que va la fuerza por el ala. Sale de la red de cálculo.'), !va ? T('Casi sin fuerza la fórmula no sirve: el número sale directo de la red.') : x.varias ? T('Con varias alas, AR y e son las de todas juntas.') : '');
  pon('freno', 'CD', T('Freno total'), `${CD} = ${CDi} + ${CDf}`, `${c(x.CDi)} + ${c(x.CDf)}`, x.CDi + x.CDf, res(x.CDi + x.CDf), x.suelto ? T('El segundo es el roce, y ahora también el aire suelto.') : T('El segundo es el roce del aire con el avión.'));
  pon('freno', 'D', T('Lo que frena'), `D = q · S · ${CD}`, `${c(x.q)} · ${c(x.S)} · ${c(x.CDi + x.CDf)}`, x.D, `${res(x.D)} N = ${g(x.D)}`, T('Es lo que tiene que empujar el motor para no perder velocidad.'));
  const m = x.motor;
  if (m) {
    pon('motor', 'T', T('Empuje a tope'), `T = ${sub('T', '0')} · (1 − V / (1${en() ? '.' : ','}2 · ${sub('V', 'p')}))`, `${c(m.T0)} · (1 − ${c(x.V)} / (${c(1.2)} · ${c(m.Vp)}))`, m.T, `${res(m.T)} N = ${g(m.T)}`, T(m.edf ? 'Parado da T₀. Vp sale de lo rápido que sopla la turbina. Es una estimación.' : 'Parado da T₀. Vp es lo que avanza la hélice: vueltas por paso.'), m.T <= 0 ? T('Tan rápido, la hélice ya no empuja.') : '');
    pon('motor', 'sube', T('Lo que sube'), 'v = (T − D) · V / W', `(${c(m.T)} − ${c(x.D)}) · ${c(x.V)} / ${c(x.W)}`, m.sube, `${res(m.sube)} m/s`, m.sube >= 0 ? T('A todo gas, el empuje que sobra se vuelve altura.') : T('Falta empuje: baja o pierde velocidad aunque vaya a todo gas.'), !x.recto && x.L < 0.97 * x.W ? T('Pero a este ángulo el ala no sostiene el peso: primero se hunde.') : m.T - x.D > x.W ? T('Empuja más de lo que pesa: podría ir recto hacia arriba.') : '');
    if (m.gas) {
      pon('pila', 'P', T('Vatios que gasta'), `P = ${sub('P', '0')} · (n / ${sub('n', '0')})³`, `${c(m.W0)} · ${c(m.nn)}³`, m.gas.W, `${res(m.gas.W)} W (${c(m.gas.A, 2)} A)`, m.gas.rpm ? T('n son las vueltas de la hélice: ahora, {} por minuto.', fijo(m.gas.rpm)) : T('n son las vueltas de la turbina; n₀, a todo gas.'));
      pon('pila', 'min', T('Minutos de batería'), `t = 60 · 0${en() ? '.' : ','}8 · E / P`, `60 · ${c(0.8)} · ${c(m.Wh)} / ${c(m.gas.W)}`, m.gas.min, `${res(m.gas.min)} min`, T('Gastando el 80 % de la batería ({} Wh), siempre así.', c(m.Wh, 3)));
    } else pon('pila', 'P', T('Vatios que gasta'), `P = ${sub('P', '0')} · (n / ${sub('n', '0')})³`, '', null, '—', T('Ni a todo gas empuja lo que frena el aire.'));
  } else if (x.D > 0 && x.L > 0) {
    pon('motor', 'LD', T('Planeo'), 'L / D', `${c(x.L)} / ${c(x.D)}`, x.L / x.D, `${res(x.L / x.D)} : 1`, T('Metros que avanza por cada metro que baja.'));
    if (x.recto) pon('motor', 'baja', T('Lo que baja'), 'v = D · V / W', `${c(x.D)} · ${c(x.V)} / ${c(x.W)}`, x.D * x.V / x.W, `${res(x.D * x.V / x.W)} m/s`, T('En aire quieto, sin térmicas ni viento.'));
  }
  return L;
}
export const GRUPOS = (motor) => [['aire', 'El aire'], ['ala', 'Lo que sostiene'], ['lento', 'El límite'], ['freno', 'Lo que frena'], ['motor', motor ? 'El motor' : 'Sin motor'], ...(motor ? [['pila', 'La batería']] : [])];
