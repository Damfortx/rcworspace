// «La fuerza del ala», en vivo (fuerza_vivo.js): qué se dice y qué postura toma el avión a cada velocidad, en todos los tipos de avión. Uso: node docs/avion/tests/test_fuerza_vivo.mjs
import fs from 'node:fs';
const R = new URL('../../../', import.meta.url).pathname, P = R + 'app/static/plane/', src = fs.readFileSync(P + 'fuerza_geo.js', 'utf8'), q = (f) => `${P}${f}.js${(src.match(new RegExp(`${f}\\.js(\\?v=\\d+)`)) || ['', ''])[1]}`;
const G = await import(q('geom')), A = await import(P + 'airfoil.js?v=2'), M = await import(P + 'fuerza_geo.js?v=1'), C = await import(q('fuerza_calc')), V = await import(P + 'fuerza_vivo.js?v=3');
let n = 0, bad = 0; const yes = (t, c, x = '') => { n++; bad += !c; console.log(`${c ? 'OK ' : 'MAL'} ${t} ${x}`); };
const memo = new Map(), getAf = (id) => { if (!memo.has(id)) { const c = A.nacaCode(id); memo.set(id, A.resample(c ? A.naca4(c) : fs.readFileSync(`${R}data/airfoils/${id}.dat`, 'utf8').split('\n').slice(1).map((l) => l.trim().split(/\s+/).map(Number)).filter((z) => z.length === 2 && z.every(Number.isFinite) && Math.abs(z[0]) <= 1.5))); } return memo.get(id); };
const dir = R + 'docs/avion/tests/designs/', casos = [], mal = { escala: [], angulo: [], frase: [], salto: [], lado: [], roto: [], resto: [] }, como = {};
for (const f of fs.readdirSync(dir).sort()) for (const z of ['min', 'def', 'max']) {
  const id = `${f.slice(0, -5)} ${z}`, m = M.model(G.fillDefaults(JSON.parse(fs.readFileSync(dir + f, 'utf8')).designs[z]), getAf), r = C.analyse(m), uno = V.primero(m, r.zones), F = (k) => C.flight(r.B, r.vs * k, m.kg, m.extra), fs1 = F(1), at = (k) => V.vivo(m, uno, F(k), fs1, r.vs, r.B); (como[uno.como] ||= []).push(id); casos.push(id);
  const orden = ['rapido', 'comodo', 'justo', 'borde'], L = []; for (let k = 2.6; k > 0.85; k -= 0.01) L.push(at(k));
  let i = 0; for (const v of L) { if (!v.cae) { const j = orden.indexOf(v.k); if (j < i) mal.escala.push(id); i = j; } if (!v.cae && v.pose.pitch !== v.a - (m.inc || 0)) mal.angulo.push(id); }
  for (let j = 1; j < L.length; j++) { const a = L[j - 1], b = L[j]; if (Math.abs(a.pose.pitch - b.pose.pitch) > 4.5 || Math.abs(a.pose.roll - b.pose.roll) > 5) mal.salto.push(`${id} ${b.r.toFixed(2)}`); if (!b.cae && b.a < a.a - 1e-6) mal.angulo.push(id); if (b.roto < a.roto - 1e-9) mal.roto.push(id); }
  if (at(1.4).k !== 'comodo' || at(2).k !== 'rapido' || at(1.01).k !== 'borde' || !at(0.95).cae || at(1.01).cae) mal.frase.push(id);
  // lo primero que suelta en la cuenta es lo que dice la frase
  const z1 = C.zones(r.B, r.vs * 0.985, m.kg, m.extra).filter((s) => s.lift), mx = Math.max(...z1.map((s) => s.top)), suya = z1.find((s) => s.id === uno.id), donde = { centro: 0, media: 1, punta: 2 }[uno.como]; if (!m.delta && (suya.top < 0.99 * mx || (donde != null && suya.z[donde] < 0.99 * mx))) mal.lado.push(id);
  const p = at(0.86).pose; if (uno.como === 'punta' ? !(p.roll > 15) : uno.como === 'detras' ? !(p.pitch > fs1.a * 57.3) : uno.como !== 'nose' && !(p.pitch < 0)) mal.resto.push(id);
  // pasado el límite las flechas ya no suman el peso (por eso se hunde); antes, sí
  const suma = (k) => { const w = F(k), v = at(k); return 2 * w.strips.reduce((s, z, j) => s + z.N * V.dibuja(m, v, z) * r.B.strips[j].dy, 0) / (m.kg * C.G9); }; if (Math.abs(suma(1.2) - 1) > 0.01 || suma(0.9) >= 0.999) mal.roto.push(id + ' suma');
}
console.log(`    ${casos.length} diseños · primero suelta: ${Object.entries(como).map(([k, v]) => `${k} ${v.length}`).join(', ')}`);
yes('al frenar las frases van en orden: rápido, cómodo, justo, al límite', !mal.escala.length, mal.escala.join(', ')); yes('en vuelo el avión lleva el ángulo de la cuenta, y sube al frenar', !mal.angulo.length, [...new Set(mal.angulo)].join(', '));
yes('las marcas «cómoda» y «rápida» dicen eso, y justo antes y después de la mínima cambia la frase', !mal.frase.length, mal.frase.join(', ')); yes('sin saltos: menos de 4,5° por cada 1 % de velocidad', !mal.salto.length, mal.salto.slice(0, 6).join(', '));
yes('la zona y el ala que nombra la frase son las primeras que pasan de su límite (a menos de un 1 %)', !mal.lado.length, mal.lado.join(', ')); yes('lo soltado sólo crece al frenar, y entonces las flechas suman menos que el peso', !mal.roto.length, mal.roto.join(', ')); yes('caída: de un ala si suelta la punta; el morro abajo o arriba, según el reparto', !mal.resto.length, mal.resto.join(', '));
// «Ángulo de ataque»: en el ángulo de vuelo recto da lo mismo que flight(); la curva sube, llega a un máximo y cae; los deltas, sin máximo
{ const mal = { igual: [], curva: [], recta: [], peso: [], frase: [] }, W = []; let ms = 0, k0 = 0;
  for (const f of fs.readdirSync(dir).sort()) for (const z of ['min', 'def', 'max']) {
    const id = `${f.slice(0, -5)} ${z}`, m = M.model(G.fillDefaults(JSON.parse(fs.readFileSync(dir + f, 'utf8')).designs[z]), getAf), r = C.analyse(m), v = r.vs * 1.4, g = C.flight(r.B, v, m.kg, m.extra), p = V.puesto(C, m, r.B, v, g.a), t0 = performance.now(), c = V.curva(C, m, r.B, v), S = r.B.Sref, D1 = 57.29577951, i = m.inc || 0; ms = Math.max(ms, performance.now() - t0); k0++;
    if (g.trimmed && (Math.abs(p.L / (m.kg * C.G9) - 1) > 0.01 || Math.abs(p.D / (g.Di + g.Df) - 1) > 0.02)) mal.igual.push(`${id} ${(p.L / (m.kg * C.G9)).toFixed(3)}`);
    if (Math.abs(c.cla * (g.a * D1 + i - c.a0) / (g.CLS / S) - 1) > 0.03) mal.recta.push(id);
    if (m.delta) { if (c.aMax !== null || V.angulo(m, r.B, p, c, m.kg, r.vs).tope !== null) mal.curva.push(id); continue; }
    const P = c.pts.filter((q) => q[0] > c.a0), a = P.filter((q) => q[0] <= c.aMax), b = P.filter((q) => q[0] >= c.aMax); if (!(c.aMax > 9 && c.aMax < 30) || a.some((q, j) => j && q[1] < a[j - 1][1]) || (b.length > 3 && b[3][1] >= c.CLmax) || c.pts.some((q) => !q.every(Number.isFinite))) mal.curva.push(`${id} ${c.aMax.toFixed(1)}`);
    const vm = Math.sqrt(2 * m.kg * C.G9 / (C.RHO * S * V.curva(C, m, r.B, r.vs).CLmax)); W.push(vm / r.vs); if (vm > r.vs * 1.06) mal.peso.push(`${id} ${(vm / r.vs).toFixed(2)}`);
    const q = (x) => V.angulo(m, r.B, V.puesto(C, m, r.B, v, (x - i) / D1), c, m.kg, r.vs); if (q(c.aMax).tope !== 'max' || q(c.aMax - 2).tope !== 'antes' || q(c.aMax + 2).tope !== 'pasado' || q(g.a * D1 + i).k !== 'justo') mal.frase.push(id);
  }
  yes('en el ángulo de vuelo recto, la misma fuerza (1 %) y el mismo freno (2 %) que en «Vuelo recto»', !mal.igual.length, mal.igual.join(', ')); yes('la recta de «Las cuentas» pasa por ahí (3 %)', !mal.recta.length, mal.recta.join(', '));
  yes('la fuerza sube hasta un máximo y luego cae; los deltas, sin máximo', !mal.curva.length, mal.curva.join(', ')); yes('lo más lento posible no pasa de donde empieza a soltar', !mal.peso.length, `${Math.min(...W).toFixed(2)}–${Math.max(...W).toFixed(2)} ${mal.peso.join(', ')}`); yes('antes, en el máximo y pasado: se dice lo que toca', !mal.frase.length, mal.frase.join(', ')); console.log(`    ${k0} diseños · la curva más lenta, ${ms.toFixed(0)} ms`); }
// al mover la velocidad se mezclan curvas ya hechas (curvaYa): tienen que dar lo mismo que la entera
{ const e = [0, 0, 0], mal = [], casi = []; let k0 = 0;
  for (const f of fs.readdirSync(dir).sort()) for (const z of ['min', 'def', 'max']) {
    const m = M.model(G.fillDefaults(JSON.parse(fs.readFileSync(dir + f, 'utf8')).designs[z]), getAf), r = C.analyse(m), B2 = { ...r.B }, antes = V.curvaYa(r.B, r.vs); if (antes !== null) mal.push(`${f} no estaba vacía`); k0++;
    const sigue = V.adelanta(C, m, r.B, r.vs * 0.85, r.vs * 2.6, r.vs * 1.4); let v = 0; while (sigue(4)) if (++v > 9999) break;
    for (const k of [0.85, 1.07, 1.4, 1.93, 2.6]) { const a = V.curvaYa(r.B, r.vs * k); if (!a) { mal.push(`${f} ${z} falta ${k}`); continue; } const b = V.curva(C, m, B2, r.vs * k); if (!m.delta) { const w = 1.03 ** Math.round(Math.log(r.vs * k) / Math.log(1.03)), t = V.puesto(C, m, B2, w, (a.aMax - (m.inc || 0)) / 57.29578).CL; e[0] = Math.max(e[0], 1 - t / b.CLmax); if (Math.abs(a.aMax - b.aMax) > 0.2) casi.push(`${f.slice(0, -5)} ${z} ${k}: ${a.aMax.toFixed(1)}/${b.aMax.toFixed(1)}`); e[1] = Math.max(e[1], Math.abs(a.CLmax / b.CLmax - 1)); } a.pts.forEach((p, i) => { e[2] = Math.max(e[2], Math.abs(p[1] - b.pts[i][1])); }); }
  }
  yes('la curva mezclada es la entera (en su máximo, a menos del 0,3 % del de verdad; CL a 0,01), y están todas las velocidades', !mal.length && casi.length < 12 && e[0] < 0.003 && e[1] < 0.005 && e[2] < 0.01, `${k0} · ${e.map((x) => x.toFixed(4)).join(' · ')} ${mal.slice(0, 5).join(', ')} · cimas planas, el ángulo a más de 0,2°: ${casi.join(', ') || 'ninguna'}`); }
// los repartos que la galería no tiene: se ponen a mano
{ const z = (id, a, b, c) => ({ id, lift: true, z: [a, b, c], top: Math.max(a, b, c) }), T = [['conventional', [z('wing', 1, 1, 0.99)], 'todo'], ['conventional', [z('wing', 0.9, 1, 0.9)], 'media'], ['conventional', [z('wing', 0.9, 0.95, 1)], 'punta'], ['canard', [z('wing', 1, 0.9, 0.8), z('wing2', 0.8, 0.8, 0.7)], 'detras'], ['tandem', [z('wing', 0.9, 0.9, 0.8), z('wing2', 1, 0.8, 0.7)], 'detras'], ['canard', [z('wing', 0.9, 0.9, 0.8), z('wing2', 1, 0.8, 0.7)], 'delante']];
  yes('repartos puestos a mano', T.every(([layout, zz, r]) => V.primero({ layout }, zz).como === r)); }
console.log(`${n - bad} bien, ${bad} mal`); process.exit(bad ? 1 : 0);
