// 1000 equipos al azar y 20 de verdad contra una cuenta INDEPENDIENTE de tengo_calc.js (otra fórmula de hélice, otra de motor, batería recién cargada) y contra reglas de siempre del aeromodelismo.
//   node azar.mjs [cuántos] [semilla] [detalles]      REALES=1 enseña qué sale en cada uno de los 20
import { calc, datos } from './lib.mjs'; import { readFileSync } from 'node:fs'; import { otra } from './azar_modelo.mjs';
const C = await calc(), TIPOS = await datos(), N = +process.argv[2] || 1000, VER = +process.argv[4] || 4; let sem = +process.argv[3] || 7; const az = () => ((sem = (sem * 1103515245 + 12345) % 2147483648) / 2147483648), de = (L) => L[Math.floor(az() * L.length)], qz = (p) => az() < p;
/* límites publicados de motores que la persona escribe a mano, para no usar el que supone la cuenta: [talla, KV, g, celdas máx, A máx] */
const FICHAS = [['1104', 4000, 6, 3, 8], ['1306', 3100, 11, 3, 10], ['1404', 3700, 9, 4, 12], ['1806', 2300, 18, 3, 8], ['2204', 2300, 25, 3, 16], ['2205', 2300, 28, 4, 28], ['2206', 1900, 32, 4, 30], ['2207', 1750, 34, 6, 38], ['2306', 2450, 33, 4, 38], ['2207', 2550, 33, 4, 40], ['2212', 920, 56, 4, 15], ['2212', 1000, 50, 3, 12], ['2212', 2200, 50, 3, 21], ['2212', 2450, 50, 3, 24], ['2212', 930, 50, 3, 12], ['2213', 935, 55, 4, 15], ['2208', 1100, 45, 3, 13], ['2217', 950, 71, 4, 18], ['2216', 880, 66, 4, 16], ['2822', 1200, 39, 3, 16], ['2822', 1400, 39, 3, 17], ['2826', 1000, 50, 4, 15], ['2826', 2200, 50, 3, 34], ['2830', 750, 52, 4, 14], ['2836', 750, 71, 4, 16], ['2836', 1500, 71, 4, 30], ['3530', 1100, 74, 4, 21], ['3536', 910, 102, 4, 25], ['3536', 1250, 102, 4, 35], ['3542', 1250, 130, 4, 48], ['3548', 790, 156, 5, 50], ['3548', 900, 159, 5, 50], ['3548', 1100, 159, 4, 55], ['4250', 800, 199, 5, 55], ['5055', 580, 290, 6, 60], ['5065', 270, 430, 8, 60], ['6374', 170, 850, 12, 80], ['3508', 380, 100, 6, 20], ['4006', 380, 82, 6, 16], ['2430', 5800, 75, 3, 30]];
const F = (y, k) => (k.m && k.m.id === 'mano' ? y._f : null);
{ const E = JSON.parse(readFileSync(new URL('./ensayos.json', import.meta.url))), q = (L, p) => L.sort((a, b) => a - b)[Math.round(p * (L.length - 1))].toFixed(2), a = [], t = []; for (const e of E) { const [, , , kv, g, V, D, P, A, , T] = e, o = otra(kv, g, V, D, P); if (A) a.push(o.A / A); if (T) t.push(o.T / T); } console.log(`la otra cuenta contra ${a.length} ensayos (calculado ÷ medido) · corriente: p10 ${q(a, .1)}, mediana ${q(a, .5)}, p90 ${q(a, .9)} · empuje: ${q(t, .1)}, ${q(t, .5)}, ${q(t, .9)}`); }
const REGLA = {}; let n = 0, sale = 0; const mal = (k, x) => { const L = (REGLA[k] ??= []); L.push(x); };
export function mira(y, r, eq) {
  if (r.st === 'no' || !r.kit) return; sale++; const k = r.kit, t = TIPOS[r.id], c = r.cifras, f = F(y, k), x = `${eq} → ${r.st} ${r.id} ${r.make} ${r.span}: ${k.m ? `${k.m.n} ${k.m.kv} ${k.D}x${k.P} ${k.A.toFixed(1)} A ${k.T.toFixed(0)} g ${k.src}` : k.edf ? 'EDF ' + k.edf : ''} ${k.b.s}S${k.b.mah} esc${k.esc || ''} · ${c.M} g e/p ${(c.tw || 0).toFixed(2)} ${Math.round(c.min)} min vs ${Math.round(c.vs)}`;
  if (k.b.g > 0.5 * c.M) mal('batería: más de la mitad del peso', x); if (c.vs > 45) mal('velocidad mínima de más de 45 km/h', x); if (c.M > 2000 * (r.span / 1000) ** 1.5 * 2.2) mal('muy pesado para su tamaño', x);
  if (!r.nm) return;
  const I = k.A * r.nm / (t.nb || 1); if (k.esc < 1.19 * k.A) mal('variador justo', x); if (I > 25.01 * k.b.mah / 1000) mal('batería a más de 25C', x);
  if (c.min > 60) mal('más de una hora de vuelo', x);
  if (k.m) {
    const g = f ? f[2] : k.m.g, q = otra(k.m.kv, g, 3.9 * k.b.s, k.D, k.P), lim = f ? f[4] : Math.min(k.m.A, k.m.W / (3.9 * k.b.s)), cel = f ? f[3] : k.m.s[1]; q.x = q.A / lim;
    if (k.src !== 'med' && q.A > lim * 1.1) mal('quema: la otra cuenta da > 1,1 × el límite publicado', `${(q.A / lim).toFixed(2)} (${q.A.toFixed(1)} A de ${lim.toFixed(1)}) ${x}`);
    if (k.b.s > cel) mal('más celdas de las que admite', x); if (k.src !== 'med' && q.A > k.esc) mal('variador: la otra cuenta pasa de su límite', `${q.A.toFixed(1)} ${x}`); if (q.A * r.nm > 35 * k.b.mah / 1000) mal('batería: la otra cuenta pide más de 35C', x);
    if (k.src !== 'med' && q.T < 0.7 * k.T) mal('empuje: la otra cuenta da < 0,7', `${(q.T / k.T).toFixed(2)} ${x}`); if (q.T * r.nm / c.M < 0.8 * t.tw[0]) mal('empuje/peso flojo según la otra cuenta', `${(q.T * r.nm / c.M).toFixed(2)} de ${t.tw[0]} ${x}`);
    // subir de verdad: empuje a 1,4 veces la mínima menos la resistencia (planeo 1:7; 1:12 los veleros)
    const v = 1.4 * c.vs, vp = k.rpm * k.P * 0.0254 * 0.06, sube = c.tw * 0.9 * Math.max(0, 1 - v / (1.25 * vp)) - (/glid|sailplane/.test(r.id) ? 1 / 12 : 1 / 7); if (sube < 0.06) mal('apenas sube a 1,4 × la mínima', `${sube.toFixed(3)} vp ${Math.round(vp)} ${x}`);
    if (k.D * 25.4 > 0.34 * r.span / (r.nm > 2 ? 1.6 : r.nm > 1 ? 1.25 : 1)) mal('hélice enorme para su envergadura', x); if (k.m.g * r.nm > 0.4 * c.M) mal('motor de más del 40 % del peso', x);
    if (k.src === 'est' && y.motor && !f) mal('motor de la lista sin ensayos', x);
  }
}
const REALES = {
  'kit barato: A2212 1000, 3S 2200, 1045, 30 A': { con: ['print3d', 'foamboard'], motor: { id: 'a2212_1000' }, bat: [{ s: 3, mah: 2200 }], hel: [[10, 4.5]], esc: 30, servo: '9g' },
  'A2212 1400 con 8x6 y 3S 1500': { con: ['foamboard'], motor: { id: 'a2212_1400' }, bat: [{ s: 3, mah: 1500 }], hel: [[8, 6]], esc: 30, servo: '9g' },
  'A2212 2200 con 6x4 y 3S 1300': { con: ['foamboard'], motor: { talla: '2212', kv: 2200 }, _f: ['2212', 2200, 50, 3, 21], bat: [{ s: 3, mah: 1300 }], hel: [[6, 4]], esc: 30, servo: '9g' },
  'dron de carreras: 4 × 2205 2300, 4S 1500, 5x4.5': { motor: { talla: '2205', kv: 2300, s: 4, a: 28 }, _f: ['2205', 2300, 28, 4, 28], n: 4, bat: [{ s: 4, mah: 1500, c: 75 }], hel: [[5, 4.5]], esc: 30, servo: '9g' },
  'dron 6S: 4 × 2207 1750': { motor: { talla: '2207', kv: 1750, s: 6, a: 38 }, _f: ['2207', 1750, 34, 6, 38], n: 4, bat: [{ s: 6, mah: 1300, c: 100 }], hel: [[5, 4.3]], esc: 45, servo: '5g' },
  'dron F450: 4 × 2212 920, 9450, 3S 5000': { motor: { talla: '2212', kv: 920 }, _f: ['2212', 920, 56, 4, 15], n: 4, bat: [{ s: 3, mah: 5000, c: 20 }], hel: [[9.4, 5]], esc: 30, servo: '9g' },
  'micro 1104 a 1S': { con: ['foamboard'], motor: { talla: '1104', kv: 7500 }, bat: [{ s: 1, mah: 450 }], hel: [[2.5, 1.5]], servo: '5g' },
  '1S y nada más': { con: ['foamboard'], bat: [{ s: 1, mah: 600 }], servo: '5g' },
  '1806 2S 450 C25': { con: ['foamboard'], motor: { id: 'm1806' }, bat: [{ s: 2, mah: 450, c: 25 }], hel: [[5, 3]], esc: 12, servo: '5g' },
  '3S 2200 marcada 15C con X2216': { con: ['print3d'], motor: { id: 'x2216_1250' }, bat: [{ s: 3, mah: 2200, c: 15 }], esc: 40, servo: '9g' },
  '3536 910 con 12x6 y 4S': { motor: { talla: '3536', kv: 910 }, _f: ['3536', 910, 102, 4, 25], bat: [{ s: 4, mah: 3300 }], hel: [[12, 6]], esc: 40, servo: 'mg90' },
  '4250 800 5S': { con: ['print3d'], cama: '300', motor: { talla: '4250', kv: 800, s: 5, a: 55 }, _f: ['4250', 800, 199, 5, 55], bat: [{ s: 5, mah: 5000 }], hel: [[13, 8]], esc: 80, servo: 'std' },
  '5065 270 6S (monopatín)': { con: ['print3d'], motor: { talla: '5065', kv: 270 }, _f: ['5065', 270, 430, 8, 60], bat: [{ s: 6, mah: 5000 }], esc: 80, servo: 'std' },
  '2430 5800 de coche a 2S': { motor: { talla: '2430', kv: 5800 }, _f: ['2430', 5800, 75, 3, 30], bat: [{ s: 2, mah: 1500 }], esc: 25, servo: '9g' },
  'EDF 64 3S': { con: ['foamboard'], motor: { edf: 64, s: 3 }, bat: [{ s: 3, mah: 2200 }], esc: 60, servo: '9g' },
  'EDF 70 6S': { con: ['print3d'], motor: { edf: 70, s: 6 }, bat: [{ s: 6, mah: 3300 }], esc: 80, servo: 'mg90' },
  'dos EDF 50 con 4S 2200': { con: ['print3d'], motor: { edf: 50, s: 4 }, n: 2, bat: [{ s: 4, mah: 2200 }], esc: 40, servo: '9g' },
  'bimotor: dos 2822 1200 y 3S 2200': { con: ['foamboard'], motor: { talla: '2822', kv: 1200 }, _f: ['2822', 1200, 39, 3, 16], n: 2, bat: [{ s: 3, mah: 2200 }], hel: [[8, 4]], esc: 20, servo: '9g' },
  'velero: sólo servos y 2S 850': { con: ['balsa', 'foamboard'], bat: [{ s: 2, mah: 850 }], servo: '9g' },
  'variador de 20 A con X2820 y 4S 4000': { con: ['print3d'], motor: { id: 'x2820_800' }, bat: [{ s: 4, mah: 4000 }], hel: [[13, 6.5]], esc: 20, servo: 'mg90' },
};
for (const [k, y] of Object.entries(REALES)) { const L = C.calcula(y); for (const r of L) mira(y, r, k); if (process.env.REALES) { const g = (s) => L.filter((r) => r.st === s), w = {}; for (const r of g('no')) w[r.why] = (w[r.why] || 0) + 1; console.log(`## ${k}\n   ${g('si').length} salen, ${g('cambio').length} cambiando, no: ${JSON.stringify(w)}`); for (const r of [...g('si').slice(0, 4), ...g('cambio').slice(0, 2)]) { const q = r.kit, c = r.cifras; console.log(`   ${r.st} ${r.id} ${r.make} ${r.span} [${r.lo}-${r.hi}] ${c.M} g e/p ${(c.tw || 0).toFixed(2)} ${Math.round(c.min || 0)} min vs${Math.round(c.vs)} plomo ${c.lead} · ${q.m ? `${q.m.n} ${q.m.kv} ${q.D}x${q.P} ${q.A.toFixed(1)} A` : q.edf || 'sin motor'} ${q.b.s}S${q.b.mah} esc${q.esc || ''} ${q.sv} · cambia ${r.cambio} · falta ${r.falta.map((f) => f.join('×'))} ${r.tuya ? `tuya ${r.tuya.A.toFixed(1)} de ${r.tuya.lim.toFixed(1)}` : ''} ${r.avisos.map((a) => a.join(' '))}`); } } }
for (let i = 0; i < N; i++) {
  const f = qz(0.6) ? de(FICHAS) : null, y = { con: [de(['print3d', 'foamboard', 'balsa'])], cama: de(['180', '220', '256', '300']), fil: qz(0.2) ? 'pla' : 'lw', n: de([1, 1, 1, 2, 4]), _f: f };
  if (f) y.motor = { talla: f[0], kv: f[1], ...(qz(0.5) ? { s: f[3], a: f[4] } : {}) }; else { const q = az(); y.motor = q < 0.15 ? null : q < 0.35 ? { edf: de([50, 64, 70, 80, 90]), s: de([undefined, 3, 4, 6]) } : { id: de(C.MOTORES).id }; }
  y.bat = Array.from({ length: de([0, 1, 1, 1, 2]) }, () => ({ s: de([1, 2, 2, 3, 3, 3, 4, 4, 5, 6]), mah: de([300, 450, 850, 1300, 1500, 2200, 3300, 4000, 5000, 8000]), c: de([undefined, undefined, 15, 25, 45, 100]) }));
  y.hel = Array.from({ length: de([0, 0, 1, 1, 2]) }, () => { const D = de([3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 17]); return [D, Math.round(D * de([0.4, 0.5, 0.6, 0.75, 1]) * 10) / 10]; });
  y.esc = de([0, 0, 10, 20, 30, 40, 60, 80, 100]); y.servo = de(['', '5g', '9g', '9g', 'mg90', 'std']); n++;
  const { _f, ...q } = y; const L = C.calcula(q); for (const r of L) mira(y, r, JSON.stringify({ m: q.motor, n: q.n, b: q.bat.map((b) => `${b.s}S${b.mah}${b.c ? '/' + b.c + 'C' : ''}`), h: q.hel.map((h) => h.join('x')), e: q.esc, sv: q.servo }));
}
console.log(`${n} equipos al azar y ${Object.keys(REALES).length} de verdad: ${sale} propuestas`); for (const [k, L] of Object.entries(REGLA).sort((a, b) => b[1].length - a[1].length)) { L.sort((a, b) => (parseFloat(b) || 0) - (parseFloat(a) || 0)); console.log(`\n${k}: ${L.length}`); for (const x of [...L.slice(0, VER), ...(L.length > 2 * VER ? L.slice(-VER) : [])]) console.log('   ', x); }
// lo que no puede pasar nunca, y lo que la otra cuenta discute en muy pocos casos
const duro = ['variador justo', 'batería a más de 25C', 'más celdas de las que admite', 'muy pesado para su tamaño'].filter((k) => (REGLA[k] || []).length > (k === 'muy pesado para su tamaño' ? 0.001 * sale : 0)), blando = [['quema: la otra cuenta da > 1,1 × el límite publicado', 0.01], ['variador: la otra cuenta pasa de su límite', 0.002], ['empuje/peso flojo según la otra cuenta', 0.005], ['apenas sube a 1,4 × la mínima', 0.002]].filter(([k, p]) => (REGLA[k] || []).length > p * sale).map((x) => x[0]);
console.log(duro.length + blando.length ? `\nFALLOS: ${[...duro, ...blando].join('; ')}` : '\nBIEN'); process.exit(duro.length + blando.length ? 1 : 0);
