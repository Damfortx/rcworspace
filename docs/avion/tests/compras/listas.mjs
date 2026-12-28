// «Qué comprar», las 333 listas (37 aviones × 3 tamaños × 3 niveles) en los dos idiomas: ninguna puede recomendar algo que la cuenta de «Lo que ya tengo» rechace.
//   node listas.mjs [--ver] [--parte i n] [--foam]        RAIZ=<proyecto>: otra carpeta. --ver: una línea por lista. --foam: el juez también en foamboard y balsa
// Dos comprobaciones: la directa (corriente, batería, variador y empuje, con sus márgenes) y calcula(), que juzga el avión entero sin saber cómo se eligió. Además: lo que dice «Equilibrio», los textos y las reglas de Amazon.
import { readFileSync } from 'node:fs';
import { SZ, EQ, bal, diseno, calc, modulo, datos, plomoDe } from '../tengo/lib.mjs';
const V = process.argv, VER = V.includes('--ver'), pi = V.indexOf('--parte'), [PI, PN] = pi > 0 ? [+V[pi + 1], +V[pi + 2]] : [0, 1], CON = V.includes('--foam') ? ['print3d', 'foamboard', 'balsa'] : ['print3d'];
const nada = () => ({ textContent: '', style: {}, append() {}, addEventListener() {}, setAttribute() {}, dataset: {} });
const P = {}; let L = 'es'; globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { documentElement: nada(), head: nada(), body: nada(), addEventListener() {}, dispatchEvent() {}, createElement: nada }; globalThis.CustomEvent = Event; globalThis.addEventListener ??= () => {}; globalThis.window = globalThis; window.plane = P; window.i18n = { lang: () => L };
const VAR = JSON.parse(readFileSync(new URL('../../specs/compras_specs.json', import.meta.url))).escs;
const shop = await modulo('shop'), C = await calc(), TI = await datos(), m = { n: 0, mal: 0, medido: 0, exacto: 0, sin: 0, bat: 0, edf: 0, planeador: 0, otro: 0 }, malas = [], dif = [], juez = {}, casos = {}, gal = [];
const mal = (x, q) => { m.mal++; malas.push(`${x}: ${q}`); }, num = (s, re) => { const r = re.exec(s); return r ? r.slice(1).map((x) => +x.replace(',', '.')) : null; }, NM = (n) => n.replace(/^(Flash Hobby|EMAX) /, '').replace(/ \d+KV$/, '');
let ES = '';
const abre = (d) => { const T = SZ.assistOf(d).T, B = bal(d); ES = SZ.summary(d, T).elecText; Object.assign(P, { design: () => d, calcs: () => [{ g: 'elec', now: ES }], method: () => 'print3d', stats: () => ({}), balance: () => ({ ...B, say: EQ.decir(B) }), balsa: null }); return B; };
// sin la cuenta cargada no se recomienda ningún motor
abre(diseno('trainer', 1000)); { const K = shop.kit(0); if (!K.msg || K.some((x) => ['motor', 'prop', 'esc', 'edf'].includes(x.cat))) mal('antes de cargar', 'enseña un motor sin comprobar'); } await shop.load();
const lista = SZ.TYPES.filter((_, i) => i % PN === PI);
for (const T of lista) for (const span of [T.span.min, T.span.def, T.span.max]) {
  const d = diseno(T.id, span), B0 = abre(d), E = SZ.summary(d, SZ.assistOf(d).T).elec, N = shop.need(), M = Math.max(N.g, B0.M + (B0.ballast || 0) + (B0.aft || 0));
  if (E.P && !E.edf) { const nm = E.nm || 1, W = C.modelo(E.kv, E.motor_g, 3.7 * E.cells, E.propIn, E.propIn * 0.53).W / (E.P / nm); gal.push(W); if (W < 0.8 || W > 1.3) mal(`${T.id} ${span}`, `la galería dice ${E.kv} KV y ${Math.round(E.P / nm)} W con ${E.propIn}″: gastaría ${W.toFixed(2)} veces eso`); }
  for (const k of [0, 1, 2]) {
    const x = `${T.id} ${span} nivel ${k}`; m.n++; let K = null, H = '';
    for (L of ['en', 'es']) {      // (al salir se queda en español)
      const q = shop.kit(k); window.shop.tier(k); H = shop.html(); if (q.msg) { mal(x, `sin motor: ${q.msg}`); break; }
      if (/undefined|NaN|null|\[object/.test(H)) mal(x, 'texto roto'); if (!H.includes('As an Amazon Associate I earn from qualifying purchases.')) mal(x, 'sin el aviso de Amazon');
      const A = H.match(/<a [^>]*>.*?<\/a>/g) || [], paid = L === 'es' ? '(enlace pagado)' : '(paid link)'; if (A.length !== q.length || !A.every((a) => a.includes(paid) && /tag=rcworkshop-20/.test(a) && /rel="sponsored nofollow noopener"/.test(a))) mal(x, 'enlaces'); if (/<img|[$€]\s?\d/.test(H)) mal(x, 'precio o foto');
      if (K && K.map((r) => r.q + r.qty).join() !== q.map((r) => r.q + r.qty).join()) mal(x, 'no es la misma lista en los dos idiomas'); K = q;
    }
    if (!K || K.msg) continue; const de = (c) => K.find((r) => r.cat === c), b = num(de('batt').q, /(\d)S (\d+)mAh/), swap = b[0] !== E.cells || Math.abs(b[1] / E.mAh - 1) > 0.17; if (swap) { m.bat++; if (!/^No la /.test(de('batt').note)) mal(x, `cambia la batería sin decirlo: ${b.join('S ')} en vez de ${E.cells}S ${E.mAh}`); }
    if (!N.n) { m.planeador++; continue; }
    const esc = num(de('esc').q, /(\d+)(?:A| ESC| V2)/)[0], ve = VAR.find((e) => e.name.replace(/ \d.*/, '').split(' ').at(-1) === de('esc').name.replace(/FlyDragon Lite /, '').replace(/ \d.*/, '').split(' ').at(-1) && e.name.includes(`${esc}`)), yo = { cama: '300', n: N.n, bat: [{ s: b[0], mah: b[1] }], hel: [], esc, servo: N.servo === '9g' && M > 1400 ? 'mg90' : N.servo };      // (los de «9–14 g» de la lista son de engranajes de metal, de la talla del MG90)
    if (ve && (b[0] < ve.cells_min || b[0] > ve.cells_max)) mal(x, `${ve.name} no admite ${b[0]}S`); if (!ve && b[0] === 2) mal(x, `variador sin ficha a 2S: ${de('esc').name}`); casos[ve ? 'variador con ficha' : de('esc').name] = (casos[ve ? 'variador con ficha' : de('esc').name] || 0) + 1;
    const front = E.edf ? 0 : (E.nm || 1) * (E.motor_g + E.prop_g + E.esc_g); let A, txt;
    if (N.edf) { m.edf++; const f = C.EDFS.find((e) => e[0] === N.edf); A = f[2] / (3.7 * b[0]); yo.motor = { edf: N.edf, s: b[0] }; txt = `EDF ${N.edf}`; if (A * N.n > 25 * (N.nb || 1) * b[1] / 1000) mal(x, 'la batería no da para la turbina'); if (esc < 1.2 * A) mal(x, `variador de ${esc} A para ${A.toFixed(0)} A`); }
    else {
      const mo = de('motor'), pr = num(de('prop').q, / (\d+(?:\.\d+)?)x(\d+(?:\.\d+)?) /), kv = num(mo.q, /(\d+)KV/)[0], sin = /≈/.test(mo.name), own = !sin && C.MOTORES.find((q) => q.kv === kv && q.n.endsWith(NM(mo.name))); let a = 0; yo.hel = [pr];
      if (sin) { m.sin++; a = num(mo.why, /≥ (\d+) A/)[0]; if (/Flash|Sunny|T-Motor|EMAX/i.test(mo.name + mo.q)) mal(x, 'marca en un motor sin comprobar'); yo.motor = { talla: /\d{4}/.exec(mo.name)[0], kv, s: b[0], a }; } else if (own) { m.medido++; yo.motor = { id: own.id }; } else { mal(x, `motor que no está en la tabla: ${mo.name}`); continue; }
      const KV = sin ? num(mo.note, /de (\d+) a (\d+) KV/) : [kv]; let e = null;      // sin marca, vale para cualquier KV del intervalo que se dice
      for (const z of [...KV, kv]) { const mt = own || C.motorAMano({ ...yo.motor, kv: z }); e = C.empuje(mt, b[0], ...pr); const f = e.src === 'med' ? 0.95 : C.MARGEN.T, tw = e.T * N.n * f / (M + Math.max(0, N.n * (mt.g + 2 + 0.00025 * (25.4 * pr[0]) ** 2 + 4 + 0.7 * esc) - front));
        if (!e.ok) mal(x, `${mo.name} ${pr.join('x')} ${b[0]}S a ${z} KV: ${e.why}, ${e.A.toFixed(1)} A de ${e.lim.toFixed(1)}`); if (e.A * N.n * (e.src === 'est' ? 1.15 : 1) > 25 * (N.nb || 1) * b[1] / 1000) mal(x, `batería de ${b[1]} para ${(e.A * N.n).toFixed(0)} A`); if (esc < 1.2 * e.A) mal(x, `variador de ${esc} A para ${e.A.toFixed(1)}`); if (tw < TI[T.id].tw[0] - 0.005) mal(x, `empuje/peso ${tw.toFixed(2)}, mínimo ${TI[T.id].tw[0]}`); }
      if (pr[0] > N.inch + 0.51 || (N.fw && pr[0] > N.inch + 0.01)) mal(x, `hélice de ${pr[0]}″ donde caben ${N.inch}`); if (own && e.src === 'med') m.exacto++; if (own && !(k === 0 ? /^(Flash|1806)/ : k === 1 ? /^(EMAX|Sunny)/ : /^(T-Motor|EMAX MT)/).test(mo.name)) m.otro++; A = e.A; txt = `${mo.name} ${pr.join('x')}`;
      // «Equilibrio» rehecho con ese motor, esa hélice y ese variador: cuánto cambia el plomo que dice el taller
      const mt = own || C.motorAMano(yo.motor), B1 = bal(diseno(T.id, span, { mio: { m: [Math.round(mt.g), Math.round(e.W), kv, '2212'], p: pr, e: [esc, Math.round(4 + 0.7 * esc)] } })); dif.push([(plomoDe(B1) - plomoDe(B0)) / M, `${x} ${txt}: ${Math.round(plomoDe(B0))} → ${Math.round(plomoDe(B1))} g de ${Math.round(M)}`, B1.M / B0.M - 1]);
    }
    for (const con of CON) { const r = C.calcula({ ...yo, con: [con] }, { ids: [T.id], span })[0], v = r.st === 'si' && !r.cambio.length ? 'sale' : r.st === 'no' ? 'no: ' + r.why : 'cambiando ' + r.cambio + (r.por ? ` (${r.por})` : ''); juez[con + ' · ' + v] = (juez[con + ' · ' + v] || 0) + 1; if (v !== 'sale' && !(con !== 'print3d' && v === 'cambiando servo') && !(r.st === 'no' && ['forma', 'cama', 'plomo', 'cabe', 'pesado'].includes(r.why)) && r.por !== 'plomo') mal(x, `el juez (${con}) dice «${v}»: ${txt}, ${esc} A, ${b.join('S ')}`); else if (v !== 'sale' && VER) console.log('   ', x, con, v); }
    if (VER) console.log(`${x}: ${txt} · ${A.toFixed(1)} A · variador ${esc} · ${b.join('S ')}${swap ? ` (el taller: ${E.cells}S ${E.mAh})` : ''}`);
  }
}
console.log(`${m.n} listas × 2 idiomas · ${m.medido} con motor de la tabla (${m.exacto} medidos con esa misma hélice o casi, ${m.otro} de otro nivel) · ${m.sin} sin marca · ${m.edf} con turbina · ${m.planeador} sin motor · ${m.bat} cambian la batería`); console.log('juez:', juez, casos);
dif.sort((a, b) => Math.abs(b[0]) - Math.abs(a[0])); if (dif.length) { const a = dif.map((q) => Math.abs(q[0])), w = dif.map((q) => Math.abs(q[2])).sort((p, q) => p - q); console.log(`equilibrio con ese equipo: el plomo no cambia en ${a.filter((q) => q < 0.005).length} de ${a.length} (menos del 0,5 % del peso); más del 2 %: ${a.filter((q) => q > 0.02).length}; peso total: mediana ${(100 * w[w.length >> 1]).toFixed(1)} %, máximo ${(100 * w.at(-1)).toFixed(1)} %`); for (const q of dif.slice(0, VER ? 25 : 5)) console.log('   ', q[1]); }
gal.sort((a, b) => a - b); if (gal.length) console.log(`galería: el motor que dice gastaría entre ${gal[0].toFixed(2)} y ${gal.at(-1).toFixed(2)} veces los vatios que dice`);
for (const q of malas.slice(0, 60)) console.log('MAL', q); console.log(m.mal ? `${m.mal} FALLOS` : 'TODO BIEN'); process.exit(m.mal ? 1 : 0);
