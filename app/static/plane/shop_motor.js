// «Qué comprar»: qué motor, hélice y variador van con ESTE avión y con la batería que ya dice el taller (la de la galería, los planos y el equilibrio). La cuenta es la de tengo_calc.js, con sus márgenes:
// sólo sale lo que esa cuenta da por bueno. Primero los motores medidos; si ninguno cuadra, talla, KV y amperios sin marca; y si tampoco, otra batería.
// Baja sólo al abrir las compras (shop.js). Sin DOM: se prueba con node (docs/avion/tests/compras/listas.mjs). Textos ya en los dos idiomas.
//   filas(N, q, nivel, idioma) → { motor: [nombre, búsqueda, por qué, nota], prop: [medida, nota], amps, bat: {s, mah, g} | null } | { no: texto }        amps(edf) → A del variador de una turbina
//   pilaEdf(q, edf, idioma) → { s, mah, nota } | null: la batería de una turbina, si la del taller pesa de más
//   q = { id, span, con y fil (de qué se hace), servo, viejo (hecho con las medidas de fábrica de antes), g0 (g de motor, hélice y variador que ya cuenta el taller), M (g del avión con su plomo), n (motores), nb (baterías iguales: 2 en el avión de dos cuerpos, una por motor), cells, mah, inch (la hélice más grande que cabe), w y amps (motor y variador que ya cuenta el taller, cada uno), fw (ala volante: la hélice va en su hueco), va(A, celdas) → de cuántos amperios es el variador que se recomendaría }
import { empuje, motorAMano, pila, calcula, MOTORES, MARGEN, EDFS } from './tengo_calc.js?v=1';
import { TIPOS } from './tengo_data.js?v=1';

// los medidos (docs/avion/specs/compras_specs.json y las fichas de Flash Hobby) que se pueden recomendar: motor → [nivel, nombre, búsqueda]
const FH = (n, kv) => [[0], `Flash Hobby ${n} ${kv}KV`, `Flash Hobby ${n} ${kv}KV brushless motor`], M = (k, n) => [k, n, `${n} brushless motor`];
const REAL = {
  m1806: [[0], '1806 2300KV', '1806 2300KV brushless motor rc airplane'], mt1806: M([1, 2], 'EMAX MT1806 2280KV'),
  d2826_1400: FH('D2826', 1400), d2830_1000: FH('D2830', 1000), d2830_1300: FH('D2830', 1300), d2836_1120: FH('D2836', 1120), d3536_1000: FH('D3536', 1000), d3542_1000: FH('D3542', 1000),
  x2212_1400: M([1], 'SunnySky X2212 1400KV'), gt2215_1180: M([1], 'EMAX GT2215/09 1180KV'), x2216_1250: M([1], 'SunnySky X2216 1250KV'), x2820_800: M([1], 'SunnySky X2820 800KV'),
  at2312_1150: M([2], 'T-Motor AT2312 1150KV'), at2814_1050: M([2], 'T-Motor AT2814 1050KV'), at2820_880: M([2], 'T-Motor AT2820 880KV'),
};
// sin marca: tallas y KV corrientes, para cuando ningún medido cuadra
const SIN = [['1407', [2800, 3600, 4100]], ['1507', [2700, 3600, 4200]], ['1806', [1800, 2000, 2300, 2700]], ['2204', [1800, 2000, 2300]], ['2205', [2300, 2600]], ['2206', [1500, 1700, 1900, 2100, 2300]], ['2207', [1750, 1950, 2450, 2750]], ['2208', [1100, 1260, 1400, 1500, 1800, 2000, 2600]], ['2212', [920, 1000, 1200, 1400, 1600, 1800, 2200]], ['2216', [880, 1000, 1100, 1250, 1400, 1600, 1800, 2000]],
  ['2814', [900, 1000, 1100, 1250, 1450]], ['2820', [570, 700, 800, 920, 1100, 1250]], ['3536', [800, 910, 1000, 1250, 1450]], ['3542', [800, 1000, 1250, 1450]], ['3548', [600, 700, 790, 900, 1100]], ['3520', [520, 620, 720, 880]], ['4250', [410, 500, 600, 700, 800]]];
// hélices eléctricas que se venden, de dos palas. Ninguna de paso 4,7 ni 3,8: ésas son «Slow Fly» y no aguantan tantas vueltas
const HEL = [[4, 2.5], [4, 4], [4.5, 3], [5, 3], [5, 4.3], [6, 4], [7, 4], [7, 5], [7, 6], [8, 4], [8, 4.5], [8, 6], [9, 4.5], [9, 6], [10, 5], [10, 7], [11, 5.5], [11, 7], [12, 6], [12, 8], [13, 6.5], [13, 8], [14, 7], [15, 8], [16, 8], [17, 8], [18, 8]];
const VELEROS = ['glider', 'motoglider', 'sailplane_v'], RAPIDOS = ['sport', 'warbird', 'warbird_gull', 'pylon', 'golden_racer'];      // = tengo_calc.js
const lerp = (X, Y, x) => { let i = 1; while (i < X.length - 1 && x > X[i]) i++; return Y[i - 1] * (Y[i] / Y[i - 1]) ** (Math.log(x / X[i - 1]) / Math.log(X[i] / X[i - 1])); };

/* Y el avión entero: que «Lo que ya tengo», con ese equipo apuntado como propio, no diga que hay que cambiar algo ni que así no vuela. '' = bien; si no, el porqué.
   Sólo sabe de los aviones de su tabla, a sus tamaños y con las medidas de ahora: de los demás no opina */
const juez = (q, yo) => {
  const t = TIPOS[q.id]; if (q.viejo || !t || !t.s || q.span < t.z[0] - 1 || q.span > t.z[2] + 1) return ''; const r = calcula({ cama: '300', con: [q.con || 'print3d'], fil: q.fil, n: q.n, ...yo, bat: [{ s: q.cells, mah: q.mah }] }, { ids: [q.id], span: q.span, receta: [] })[0];
  return r.st === 'no' ? (/^(forma|cama)$/.test(r.why) ? '' : r.why) : r.cambio.includes('bat') ? r.por || 'bat' : r.cambio.length ? r.cambio[0] : '';
};
// x: sin marca, vale cualquiera con el KV hasta un 6 % por encima o por debajo
function busca(q, nivel, x = 0.06) {
  const t = TIPOS[q.id] && TIPOS[q.id].s ? TIPOS[q.id] : null, tw = t && t.tw[1] ? t.tw : [0.55, 0.8], tope = q.inch + (q.fw ? 0.01 : 0.5), lo = /3d$/.test(q.id) ? 1.5 : RAPIDOS.includes(q.id) ? 2.2 : 1.7;
  const vs = t ? t.vs * Math.sqrt(q.M / lerp(t.s, t.S, q.span)) : 0, amp = (q.nb || 1) * MARGEN.C * q.mah / 1000, g0 = q.g0 || q.n * (11 + 0.24 * q.w + hg(q.inch) + 4 + 0.7 * q.amps), L = [];
  const mira = (m, real, D, P, pena, m1 = m, m2 = m) => {      // m1, m2: el mismo motor sin marca con el KV más bajo y el más alto que se admiten
    if (D > tope || D < 0.5 * q.inch) return; const e = empuje(m, q.cells, D, P), a = m1 === m ? e : empuje(m1, q.cells, D, P), z = m2 === m ? e : empuje(m2, q.cells, D, P); if (!e.ok || !a.ok || !z.ok) return;
    const est = e.src === 'est'; if (z.A * q.n * (est ? 1.15 : 1) > amp) return;                                      // la batería, con su margen
    const need = z.Asafe / (est ? 1.1 : 1) * MARGEN.esc;                       // el variador
    const mas = q.n * (m.g + hg(D) + 4 + 0.7 * (q.va ? q.va(Math.ceil(need - 0.01), q.cells) : need)) - g0, M = q.M + Math.max(0, mas + (q.sv || 0)), r = a.T * q.n * (e.src === 'med' ? 0.95 : MARGEN.T) / M;
    if (r < tw[0] || q.n * m.g > 0.33 * M) return;
    if (vs) { const vp = a.rpm * P * 0.0254 / 60 * 3.6, v = vs * Math.sqrt(M / q.M); if (vp < lo * v * 1.05 || r * (1 - 1.4 * v / (1.2 * vp)) - (VELEROS.includes(q.id) ? 1 / 12 : 1 / 7) < 0.06) return; }      // que corra y que suba
    const v = 1 - pena - 0.9 * Math.max(0, (tw[1] - r) / tw[1]) - 0.15 * Math.max(0, r / tw[1] - 1.4) - (real ? 0.5 * Math.max(0, e.uso - 0.85) : 0) - 2.5 * Math.max(0, Math.abs(mas) / q.M - 0.02) - 0.35 * Math.max(0, 0.85 - D / q.inch);
    L.push({ v, real, m, D, P, A: e.A, W: e.W, T: e.T, tw: r, esc: need, src: e.src, mas }); return L[L.length - 1];
  };
  for (const m of MOTORES) { const R = REAL[m.id]; if (R && q.cells >= m.s[0] && q.cells <= m.s[1]) for (const [D, P] of HEL) mira(m, R, D, P, (R[0].includes(nivel) ? 0 : 0.1) + (m.med.some((r) => r[0] === q.cells && r[1] === D && Math.abs(r[2] - P) < 0.31) ? 0 : 0.05)); }
  // de mejor a peor, el primero con el que vuela el avión entero
  const servo = q.servo, va = (r) => !(r.why = juez(q, { motor: r.real ? { id: r.m.id } : { talla: r.talla, kv: r.m.kv, s: q.cells, a: r.pide }, hel: [[r.D, r.P]], esc: q.va ? q.va(Math.ceil(r.esc - 0.01), q.cells) : 0, servo })), primero = () => { L.sort((a, b) => b.v - a.v); return L.find(va); };
  const real = primero(), duda = L[0]; if (real) return real; L.length = 0;
  for (const [talla, KV] of SIN) for (const kv of KV) for (const [D, P] of HEL) {
    if (D > tope) continue; const k1 = R10(kv * (1 - x)), k2 = R10(kv * (1 + x)), g = motorAMano({ talla, kv, s: q.cells }).g, e = empuje({ id: 'mano', kv: k2, g, s: [1, 6], med: [], est: true }, q.cells, D, P), a = Math.ceil(e.A * (D < 4.5 ? 2 : MARGEN.Amano)), V = 3.7 * q.cells;
    if (a * V > 7 * g) continue;                                                          // más vatios de los que aguanta un motor de ese tamaño: los de 18 g admiten 5 por gramo y los de 60, 6 (1,4 de margen aparte); y mejor si va holgado
    const m = (x) => ({ id: 'mano', kv: x, g, s: [1, 6], A: a, W: a * V, med: [], est: false }), r = mira(m(kv), null, D, P, 0.08 * Math.max(0, a * V / g - 3.5), m(k1), m(k2)); if (r) Object.assign(r, { talla, kvs: [k1, k2], pide: a });
  }
  return primero() || (duda || L[0] ? { ...(duda || L[0]), duda: true } : null);      // duda: la cuenta de aquí lo da por bueno y la del avión entero no
}
const hg = (D) => 0.00025 * (D * 25.4) ** 2 + 2;                                   // peso de la hélice, como en sizing.js
const R10 = (v) => Math.round(v / 10) * 10;
const MAH = [450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000];
/* con la batería del taller; si con ésa no sale ninguno, con la que más se le parezca. Y si sale pero el avión entero no vuela bien (pesa de más, no cabe…), con una que no pese más: la que mejor le vaya, sin contar con lo que ahorra de peso */
export function elige(q, nivel) {
  const b = busca(q, nivel); if (b && !b.duda) return b; const g0 = pila(q.cells, q.mah).g, E0 = q.cells * q.mah, L = [], con = (p) => { const r = busca({ ...q, cells: p.s, mah: p.mah, M: q.M + (q.nb || 1) * (b ? Math.max(0, p.g - g0) : p.g - g0) }, nivel); return r && !r.duda ? { ...r, bat: p, por: b ? b.why : '' } : null; };
  for (const s of [2, 3, 4]) for (const mah of MAH) { const p = pila(s, mah); if (s * mah >= (b ? 0.6 : 0.8) * E0 && p.g < (b ? 1.001 : 1.5) * g0 && !(s === q.cells && mah === q.mah)) L.push(p); }
  if (!b) {      // un motor medido con otra batería; si no, uno sin marca con la del taller y el KV más ajustado; si tampoco, sin marca y con otra batería
    let otro = null; for (const p of L.sort((x, y) => Math.abs(x.g - g0) - Math.abs(y.g - g0))) { const r = con(p); if (r && r.real) return r; otro = otro || r; }
    const z = busca(q, nivel, 0.04); return z && !z.duda ? z : otro || z;
  }
  const nota = (r) => r.v - (r.real ? 0 : 1) - 0.4 * Math.max(0, 1 - r.bat.s * r.bat.mah / E0); return L.map(con).filter(Boolean).sort((x, y) => nota(y) - nota(x))[0] || b;      // (los medidos, primero)
}
/* turbina: los amperios de su ficha, con el margen del variador */
export const amps = (mm, cells) => { const e = EDFS.find((x) => x[0] === mm); return e ? Math.ceil(e[2] / (3.7 * cells) * 1.05 * MARGEN.esc) : 0; };
/* y su batería: si con la del taller el avión pesa de más, la mayor de las que no; null = la del taller */
export function pilaEdf(q, mm, idioma) {
  const e = EDFS.find((x) => x[0] === mm), va = (mah) => juez({ ...q, mah }, { motor: { edf: mm, s: q.cells }, hel: [], esc: q.esc, servo: q.servo }), por = e ? va(q.mah) : ''; if (!por) return null;
  const mah = MAH.filter((m) => m < q.mah && e[2] / (3.7 * q.cells) * q.n <= (q.nb || 1) * MARGEN.C * m / 1000).reverse().find((m) => !va(m)); return mah ? { s: q.cells, mah, nota: (T[idioma] || T.en).bat(pila(q.cells, mah), q.cells, q.mah, por) } : null;
}

const T = {
  en: { mide: 'Calculated: check the current with a watt meter before flying.', sin: (t, kv) => `${t} motor, ≈ ${kv} KV`, vale: (a, b, s, A, g) => `Any brand from ${a} to ${b} KV, ≈ ${g} g, for ${s}S and ≥ ${A} A.`, pide: (W, A, s) => `≈ ${W} W · ≥ ${A} A · ${s}S`, por: { pesado: 'with that one the airplane is too heavy and lands too fast', cabe: 'that one leaves almost no room to slide it and balance the airplane', plomo: 'with that one it needs too much ballast' }, bat: (b, s, m, w) => `Not the ${s}S ${m} mAh: ${T.en.por[w] || 'with that one, no motor has enough thrust without burning'}. This one weighs ≈ ${b.g} g.`,
    no: 'No motor on the list suits this airplane. Make it lighter or change its size.' },
  es: { mide: 'Calculado: comprueba la corriente con un vatímetro antes de volar.', sin: (t, kv) => `Motor ${t}, ≈ ${kv} KV`, vale: (a, b, s, A, g) => `Cualquier marca de ${a} a ${b} KV, ≈ ${g} g, para ${s}S y ≥ ${A} A.`, pide: (W, A, s) => `≈ ${W} W · ≥ ${A} A · ${s}S`, por: { pesado: 'con ésa el avión pesa de más y aterriza muy rápido', cabe: 'ésa casi no deja sitio para moverla y equilibrar el avión', plomo: 'con ésa pide demasiado plomo' }, bat: (b, s, m, w) => `No la ${s}S de ${m} mAh: ${T.es.por[w] || 'con ésa, ningún motor empuja bastante sin quemarse'}. Ésta pesa ≈ ${b.g} g.`,
    no: 'Ningún motor de la lista sirve para este avión. Aligéralo o cambia su tamaño.' },
};
export function filas(q, nivel, idioma) {
  const t = T[idioma] || T.en, r = elige(q, nivel); if (!r) return { no: t.no }; const s = r.bat ? r.bat.s : q.cells, A = Math.round(r.A), cifras = `≈ ${Math.round(r.W)} W · ${A} A · ${s}S`;
  return { motor: r.real ? [r.real[1], r.real[2], cifras, r.src === 'med' ? '' : t.mide] : [t.sin(r.talla, r.m.kv), `${r.talla} ${r.m.kv}KV brushless motor rc airplane`, t.pide(Math.round(r.W), r.pide, s), `${t.vale(r.kvs[0], r.kvs[1], s, r.pide, 5 * Math.max(1, Math.round(r.m.g / 5)))} ${t.mide}`],
    prop: `${r.D}x${r.P}`, D: r.D, amps: Math.ceil(r.esc - 0.01), mah: r.A * q.n * (r.src === 'est' ? 1.15 : 1) / MARGEN.C * 1000 / (q.nb || 1), bat: r.bat ? { s, mah: r.bat.mah, nota: t.bat(r.bat, q.cells, q.mah, r.por) } : null, r };
}
