// La cuenta rápida (tabla) contra el avión de verdad: mismo tipo, tamaño y equipo, con los cálculos del taller. En foamboard y balsa, con planos hechos para ese avión y ese equipo.
//   node contraste.mjs disena [cuántos de cada]     → build/tengo/contraste.json (los aviones que propone la cuenta)
//   python gen_planos.py contraste <parte> <de>     → sus planos
//   MOTOR=1: sólo los que cambian de motor · AZAR=<cuántos>[,semilla]: con equipos al azar en vez de los de equipos.mjs
//   node contraste.mjs                              → la comparación
import { SZ, g, EQ, getAf, bal, plomoDe, calc, leer, guarda, partes } from './lib.mjs'; import { EQUIPOS, JUSTOS } from './equipos.mjs'; import { modulo } from './lib.mjs'; const { aplicaReceta } = await modulo('tengo_receta'), CLAVES = ['print3d', 'foamboard', 'balsa', 'print3d+', 'foamboard+', 'balsa+'];      // + = con cambios en el avión: se abre como en la página (tamaño de la galería y aplicaReceta)
const LISTA = (C) => { if (!process.env.AZAR) return [...Object.values(EQUIPOS), ...Object.values(JUSTOS)]; let [n, s = 5] = process.env.AZAR.split(',').map(Number); const az = () => (s = (s * 1103515245 + 12345) % 2147483648) / 2147483648, de = (L) => L[Math.floor(az() * L.length)];
  return Array.from({ length: n }, () => ({ fil: de(['lw', 'lw', 'pla']), motor: az() < 0.06 ? null : az() < 0.08 ? { edf: de([50, 64, 70]) } : { id: de(C.MOTORES).id }, n: de([1, 1, 1, 2]), bat: [{ s: de([2, 3, 3, 4]), mah: de([450, 850, 1300, 1500, 2200, 3000, 4000]) }], hel: az() < 0.3 ? [de([[8, 4], [9, 6], [10, 4.5], [7, 6]])] : [], esc: de([0, 0, 30, 40]), servo: de(['', '9g', '5g']) })); };
if (process.argv[2] === 'disena') {
  const C = await calc(), max = +process.argv[3] || 200, L = Object.fromEntries(CLAVES.map((k) => [k, []])), ya = new Set();
  for (const make of CLAVES.slice(0, 3)) for (const y of LISTA(C)) for (const r of C.calcula({ ...y, con: [make], cama: '300' })) {
    if (r.st === 'no' || !r.kit || (process.env.MOTOR && !r.receta.some((c) => c.k === 'engines'))) continue; const rec = r.receta.filter((c) => c.k !== 'fil'), hoy = rec.length ? '+' : '', z = SZ.typeOf(r.id).span; const mio = C.paraDiseno(r, y), k = `${r.id}|${r.make}|${r.span}|${JSON.stringify(mio)}|${rec.map((c) => c.k + c.v)}`; if (ya.has(k)) continue; ya.add(k);
    const pla = make === 'print3d' && y.fil === 'pla' && !r.cambio.includes('fil'), T = SZ.typeOf(r.id), haz = () => { const was = T.material; if (pla) T.material = 'pla'; let d = g.fillDefaults(SZ.makeDesign(r.id, Math.max(z.min, r.span), { mio }, { getAf })); if (rec.length) d = aplicaReceta(d, r.receta, { getAf }); T.material = was; return d; };
    L[r.make + hoy].push({ k, id: r.id, make: r.make, que: r.make + hoy, rec: r.receta.map((c) => c.k + ' ' + c.v).join(', '), M: r.cifras.M, lead: r.cifras.lead, vs: r.cifras.vs, span: r.span, d: haz, fil: pla ? 'pla' : 'lw', kit: r.kit, bat: `${r.kit.b.s}S${r.kit.b.mah}` });
  }
  // repartidos: uno de cada tantos, para que salgan todos los tipos y equipos
  const O = Object.values(L).flatMap((X) => (X.length <= max ? X : Array.from({ length: max }, (_, i) => X[Math.floor(i * X.length / max)]))); for (const o of O) o.d = o.d(); guarda('contraste.json', O); console.log(Object.entries(L).map(([k, X]) => `${k} ${X.length}`).join(', '), '→', O.length); process.exit(0);
}
const O = leer('contraste.json', []), P = partes('contraste'), R = Object.fromEntries(CLAVES.map((k) => [k, []])), malos = [], VER = []; let sin = 0;
for (const o of O) {
  let M, lead, cabe = true; const p = P[o.k];
  if (o.make !== 'print3d' && (!p || p.err)) { sin++; if (p) malos.push([o.id, o.span, o.make, 'no sale:', p.err].join(' ')); continue; }
  if (o.make === 'balsa') { M = p.tot; lead = p.lead; if (Math.abs(lead) > 0.1 * (M - Math.abs(lead))) VER.push([o, `Así no: plomo ${Math.round(lead)}`]); } else { const B = bal(o.d, o.make === 'foamboard' ? { method: 'foamboard', items: p.items, wall: p.wall } : {}); M = EQ.pesoVuelo(B); lead = plomoDe(B); cabe = B.cabe; const g1 = (EQ.decir(B) || {}).g || 0, v = !B.cabe ? 'la batería no cabe' : g1 > 0.1 * B.M ? `pide ≈ ${g1} g de plomo` : ''; if (v) VER.push([o, 'Así no: ' + v]); }      // = frase() de veredicto.js; los avisos los mira avisos.mjs
  if (Math.abs(o.d.wing.span - o.span) > 1) malos.push(`${o.id}: abre a ${o.d.wing.span} y prometía ${o.span}`);
  R[o.que].push([(o.M / M - 1) * 100, (o.lead - lead) / M * 100, `${o.id} ${o.span} ${o.make} ${o.bat} [${o.rec}]: tabla ${o.M} g, plomo ${o.lead}; de verdad ${Math.round(M)} g, plomo ${Math.round(lead)}`]);
  if (Math.abs(lead) > 0.15 * M) malos.push(`${o.id} ${o.span} ${o.make} ${o.bat}: pide ${Math.round(lead)} g de plomo de ${Math.round(M)} (tabla ${o.lead})`);
}
const q = (L, p) => (L.length ? L[Math.round(p * (L.length - 1))].toFixed(1) : '-'); let mal = malos.length;
for (const [k, X] of [...Object.entries(R), ['todos', Object.values(R).flat()]]) { const a = X.map((x) => Math.abs(x[0])).sort((x, y) => x - y), l = X.map((x) => Math.abs(x[1])).sort((x, y) => x - y); console.log(`${k}: ${X.length} · peso: mediana ${q(a, .5)} %, p90 ${q(a, .9)} %, máx ${q(a, 1)} % · plomo (del peso): mediana ${q(l, .5)} %, p90 ${q(l, .9)} %, máx ${q(l, 1)} %`); if (X.length && k !== 'todos' && (+q(a, .5) > 3 || +q(a, .9) > 6 || +q(a, 1) > 15)) { mal++; console.log('  MAL: pasa del tope (3, 6 y 15 %)'); } }
const nn = {}; for (const [o] of VER) nn[o.que] = (nn[o.que] || 0) + 1; console.log('el taller diría «Así no»:', VER.length, JSON.stringify(nn)); for (const [o, t] of VER.slice(0, +process.env.VER || 12)) console.log(`   ${o.id} ${o.span} ${o.make} ${o.bat} [${o.rec}] ficha ${o.M} g, plomo ${o.lead}: «${t}»`); if (VER.length > 0.02 * O.length) { mal++; console.log('  MAL: más de un 2 %'); }
if (sin) console.log('sin planos:', sin); for (const x of Object.values(R).flat().sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])).slice(0, 8)) console.log('  ', x[0].toFixed(1) + ' %', x[2]); if (malos.length) console.log('MALOS', malos.length, '\n  ' + malos.join('\n  ')); process.exit(mal ? 1 : 0);
