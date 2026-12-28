// «Lo que ya tengo» no puede llevar la contraria a «Qué comprar»: lo que shop.js recomienda para cada avión, a tres tamaños y tres niveles, se apunta como equipo propio.
//   node tienda.mjs [cuántos detalles]
import { SZ, EQ, bal, diseno, calc, modulo, getAf } from './lib.mjs'; const { aplicaReceta } = await modulo('tengo_receta'); const VER = +process.argv[2] || 12;
const nada = () => ({ textContent: '', style: {}, append() {}, addEventListener() {}, setAttribute() {}, dataset: {} });
const P = {}; globalThis.addEventListener ??= () => {}; globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { head: nada(), body: nada(), documentElement: nada(), addEventListener() {}, dispatchEvent() {}, createElement: nada }; globalThis.CustomEvent = Event; globalThis.window = globalThis; window.plane = P; window.i18n = { lang: () => 'en' };
const shop = await modulo('shop'), M = await modulo('tengo_mio'), C = await calc();
if (shop.load) await shop.load();      // (el motor se elige con shop_motor.js, que baja al abrir las compras)
const abre = (d) => { const T = SZ.assistOf(d).T, B = bal(d); Object.assign(P, { design: () => d, calcs: () => [{ g: 'elec', now: SZ.summary(d, T).elecText }], method: () => 'print3d', stats: () => ({}), balance: () => ({ ...B, say: EQ.decir(B) }), balsa: null }); };
const num = (s, re) => { const m = re.exec(s); return m ? m.slice(1).map((x) => +x) : null; }, NM = (n) => n.replace(/^(Flash Hobby|EMAX) /, '').replace(/ \d+KV$/, '');
const gen = []; let n = 0, mal = 0, medidos = 0, casos = {}, det = []; const cuenta = (k, x) => { casos[k] = (casos[k] || 0) + 1; if (det.length < VER && !/· sale/.test(k)) det.push(`${k}: ${x}`); };
for (const T of SZ.TYPES) for (const span of [T.span.min, T.span.def, T.span.max]) for (const k of [0, 1, 2]) {
  abre(diseno(T.id, span)); const L = shop.kit(k), de = (c) => L.find((x) => x.cat === c), N = shop.need(), yo = { con: ['print3d'], cama: '300', n: N.n || 1, bat: [], hel: [] }; n++;
  const b = num(de('batt').q, /(\d)S (\d+)mAh/); yo.bat = [{ s: b[0], mah: b[1] }]; yo.servo = N.servo; const x0 = `${T.id} ${span}`; let q = null, tipo = 'medido';
  if (N.edf) yo.motor = { edf: N.edf, s: b[0] };
  else if (N.n) {
    const mo = de('motor'), pr = num(de('prop').q, / (\d+(?:\.\d+)?)x(\d+(?:\.\d+)?) /), kv = num(mo.q, /(\d+)KV/)[0], own = !/≈/.test(mo.name) && C.MOTORES.find((m) => m.kv === kv && m.n.endsWith(NM(mo.name)));
    if (!/≈/.test(mo.name) && !own) { mal++; console.log('MAL: shop.js recomienda un motor que no está en la tabla:', mo.name); continue; }
    yo.motor = own ? { id: own.id } : { talla: (/\d{4}/.exec(mo.name) || ['1806'])[0], kv, s: b[0], a: (/≥ (\d+) A/.exec(mo.why) || [])[1] }; if (!own) { tipo = 'genérico'; const e = C.modelo(kv, 12 + 0.23 * N.w, 3.7 * b[0], ...pr); gen.push([e.W / N.w, x0 + ` ${mo.name} ${pr.join('x')} ${b[0]}S: ≥ ${N.w} W, estimo ${Math.round(e.W)} W`]); } yo.hel = [pr];
    if (own) { medidos++; q = C.empuje(own, b[0], ...pr); if (!q.ok) { mal++; console.log(`MAL: shop.js recomienda ${mo.name} ${pr.join('x')} ${b[0]}S y la cuenta lo rechaza (${q.why}, ${q.A.toFixed(1)} A de ${q.lim.toFixed(1)})`); } }
  }
  if (N.n) { const e = num(de('esc').name, /(\d+)A?\b(?!.*\d+A)/); yo.esc = e ? e[0] : 0; }
  const r = C.calcula(yo, { receta: [], ids: [T.id], span })[0], x = `${T.id} ${span} nivel ${k}: ${N.n ? `${de('motor') ? de('motor').name : 'EDF ' + N.edf} ${yo.hel.join() || ''} ${yo.esc}A ` : ''}${b.join('S ')} → ${r.st} ${r.why || ''}${r.kit && r.cifras.tw ? ` empuje/peso ${r.cifras.tw.toFixed(2)}, ${r.kit.D}x${r.kit.P}` : ''}`;
  cuenta(tipo + ' · ' + (r.st === 'si' ? (r.cambio.includes('hel') ? 'sale, con otra hélice' : 'sale') : r.st === 'cambio' ? 'cambiando ' + r.cambio.filter((c) => c !== 'hel') : 'no: ' + r.why), x);
}
console.log(`${n} listas de shop.js (${medidos} con motor medido) · ${mal} recomendaciones que la cuenta rechaza`); console.log(casos); gen.sort((a, b) => b[0] - a[0]); console.log('motores genéricos («≈ KV») · vatios que estimo ÷ los que pide la lista: mediana', gen[gen.length >> 1][0].toFixed(2), 'más de 1,5:', gen.filter((x) => x[0] > 1.5).length, 'menos de 0,7:', gen.filter((x) => x[0] < 0.7).length, 'de', gen.length, '\n  ', gen[0][1], '\n  ', gen.at(-1)[1]);
for (const d of det.filter((x) => /^medido/.test(x))) console.log('  ', d);

// al revés: lo que propone la cuenta llega tal cual a «Qué comprar»
let m2 = 0, n2 = 0; for (const yo of [{}, { bat: [{ s: 3, mah: 2200 }] }, { motor: { id: 'a2212_1000' }, bat: [{ s: 3, mah: 2200 }] }, { motor: { edf: 64 } }, { servo: '9g', esc: 30 }]) for (const r of C.calcula({ ...yo, servo: yo.servo || '9g' })) {
  if (r.st === 'no' || !r.kit) continue; const mio = C.paraDiseno(r, { ...yo, servo: yo.servo || '9g' }); { const d = diseno(r.id, Math.max(SZ.typeOf(r.id).span.min, r.span), { mio }); abre(r.receta.length ? aplicaReceta(d, r.receta, { getAf }) : d); } const es = [0, 1, 2].map((k) => M.enCompras(P, shop.kit(k), 'es')); n2++;
  for (const L of es) { const f = (c) => L.find((x) => x.cat === c), t = (o, c) => { if (!o) { m2++; if (m2 < 8) console.log('MAL compras', r.id, r.span, c, JSON.stringify(mio), L.map((x) => x.name).join(' | ')); } }, own = mio.own; if (own.includes('batt') || f('batt').q.includes(`${mio.b[0]}S ${mio.b[1]}mAh`) || /Smart/.test(f('batt').name)); else t(false, 'batería'); if (mio.p) t(own.includes('prop') || f('prop').q.includes(` ${mio.p[0]}x${mio.p[1]} `), 'hélice'); if (mio.m) t(own.includes('motor') || f('motor').q.includes(`${mio.m[2]}KV`), 'motor'); if (mio.e) { const a = num(f('esc').q, /(\d+)A/) || num(f('esc').name, /(\d+)/); t(own.includes('esc') || (a && a[0] >= mio.e[0] / 1.25), 'variador'); } }
}
console.log(`${n2} aviones con lo que propone la cuenta: ${m2} filas de «Qué comprar» que no coinciden`); process.exit(mal + m2 ? 1 : 0);
