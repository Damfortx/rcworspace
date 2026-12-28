// «Lo que ya tengo»: los mismos aviones con algún cambio (más pequeños, sin tren, con otro cuerpo…). De dónde salen sus pesos y cómo se cuentan. Sin DOM.
// Cada avión cambiado está calculado entero en el taller (tengo_recetas.js: 231, hasta un 25 % más pequeños que en la galería). Aquí se leen y, si alguien quita un cambio suelto, se junta el que más se parece con la diferencia medida.
import { TIPOS } from './tengo_data.js?v=1';
import { RECETAS, AB } from './tengo_recetas.js?v=1';
const IX = Object.fromEntries([...AB].map((c, i) => [c, i])), NN = AB.length, R = Math.round, VAR = new Map();
const lee = (s) => { const o = []; for (let i = 0; i < s.length;) { const c = s[i++]; if (c === '!') o.push(0); else if (c === '~') { for (let k = IX[s[i++]]; k; k--) o.push(0); } else o.push(IX[c] * NN + IX[s[i++]]); } return o; };
const interp = (X, Y, x) => { if (X.length < 2) return Y[0]; let i = 1; while (i < X.length - 1 && x > X[i]) i++; const t = Math.log(x / X[i - 1]) / Math.log(X[i] / X[i - 1]), a = Y[i - 1], b = Y[i]; return a > 0 && b > 0 ? a * (b / a) ** t : a + t * (b - a); };
const MAT = { print3d: 'lw', foamboard: 'fo', balsa: 'ba' }, tallas = (t, m) => (m === 'fo' ? t.fs : m === 'ba' ? t.bs : t.s);
export const seco = (t, make, fil, span) => { const m = MAT[make], Y = t.g[m === 'lw' && fil === 'pla' ? 'pla' : m]; return Y ? interp(tallas(t, m), Y, span) : 0; };

/* un avión cambiado con la misma forma que los de TIPOS. b = el de siempre: de él sale la velocidad que se le pide */
export function variante(id, v) {
  const k = id + '#' + v; if (VAR.has(k)) return VAR.get(k); const F = RECETAS[id], b = TIPOS[id]; if (!F || !b || !F.v[v]) { VAR.set(k, null); return null; }
  const L = lee(F.v[v]), n = F.s.length; let i = 0; const toma = (q) => L.slice(i, i += q), un = () => L[i++], e = v[0] === 'e', fl = b.k === 'none' ? 6 : 18;
  const lw = toma(n), t = { ...b, b, v, z: [F.s[0], b.z[1], F.s[n - 1]], s: F.s, g: { lw, pla: toma(n).map((x, j) => lw[j] * x / 1000) }, q: {}, u: {}, h: {} }; for (const q of ['fs', 'bs', 'bm', 'bx']) delete t[q];
  t.S = toma(n).map((x) => x / 10); t.vs = un() / 1000; t.ns = un(); if (e) { t.nm = un(); t.in = toma(n).map((x) => x / 2); t.k = 'prop'; delete t.nb; } else t.in = F.s.map((s) => R(interp(b.s, b.in, s) * 2) / 2);
  const plomo = (m) => { const c = un(); t.h[m] = toma(c); t.u[m] = [un(), un()]; t.q[m] = Array.from({ length: c }, () => toma(fl).map((x) => { const y = x % 2000, w = 5 * (y > 800 ? 800 - y : y); return x >= 2000 ? 9000 + w : w; })); };
  plomo('lw'); if (e) plomo('lw4'); let c = un(); if (c) { t.fs = []; t.g.fo = []; for (; c; c--) { t.fs.push(un()); t.g.fo.push(un()); } plomo('fo'); if (e) plomo('fo4'); }
  c = un(); if (c) { t.bs = []; t.g.ba = []; t.bm = []; for (; c; c--) { t.bs.push(un()); t.g.ba.push(un()); t.bm.push(un()); } plomo('ba'); }
  VAR.set(k, t); return t;
}
/* qué lleva una receta: {e, g, c (0-1: qué parte de cabina y carenado), f, n} · null si pide algo que no está calculado */
/* cabina y carenado: qué parte del ahorro es de cada uno. Lo que no llega al 0,4 % del peso no se cuenta (F.r.canopy[3]): se queda puesto y no sale en la lista */
const cuenta = (F) => ['canopy', 'cowl'].filter((k) => F.r && F.r[k] && !F.r[k][3]), parteC = (F, k) => { const L = cuenta(F), s = L.reduce((a, q) => a + (F.r[q][2] ?? 1), 0); return L.includes(k) && s > 0 ? (F.r[k][2] ?? 1) / s : 0; };
const LETRA = { gear: 'g', canopy: 'c', cowl: 'c', fuselage: 'f', chord: 'n' }, MOT = { twin: 'et', nose: 'e1' };
export function letras(id, rec) {
  const F = RECETAS[id], o = { e: '', g: 0, c: 0, f: 0, n: 0 }; if (!F) return null;
  for (const { k, v } of rec) { if (k === 'span' || k === 'fil' || k === 'make') continue; if (k === 'engines') { if (!MOT[v] || !Object.keys(F.v).some((q) => q.startsWith(MOT[v]))) return null; o.e = MOT[v]; continue; } const r = F.r && F.r[k]; if (!r || String(r[0]) !== String(v)) return null; o[LETRA[k]] += LETRA[k] === 'c' ? parteC(F, k) : 1; }
  if (o.c > 0.98) o.c = 1; return o;
}
const clave = (o) => (o.e + (o.g ? 'g' : '') + (o.c ? 'c' : '') + (o.f ? 'f' : '') + (o.n ? 'n' : '')) || 'p', dentro = (v) => ({ e: v[0] === 'e' ? v.slice(0, 2) : '', g: v.includes('g') ? 1 : 0, c: v.includes('c') ? 1 : 0, f: v.includes('f') ? 1 : 0, n: v.includes('n') ? 1 : 0 });
const PASO = { g: ['p', 'g'], c: ['g', 'gc'], f: ['p', 'f'], n: ['p', 'n'] };
export function avion(id, o) {
  const F = RECETAS[id]; if (!F) return null; const nada = !cuenta(F).length, ya = o.c === 0 || o.c === 1 ? variante(id, clave(o)) || (nada ? variante(id, clave({ ...o, c: 1 })) : null) : null; if (ya) return ya;
  let best = null; for (const v of Object.keys(F.v)) { const d = dentro(v); if (d.e !== o.e) continue; if (nada) d.c = 0; const x = Math.abs(d.g - o.g) + Math.abs(d.c - o.c) * 0.7 + 1.5 * Math.abs(d.f - o.f) + 1.4 * Math.abs(d.n - o.n); if (!best || x < best[0]) best = [x, v, d]; }
  if (!best) return null; const t0 = variante(id, best[1]), t = { ...t0, g: {}, S: t0.S.slice(), aprox: true };
  for (const m of ['lw', 'pla', 'fo', 'ba']) { if (!t0.g[m]) continue; const mk = m === 'fo' ? 'foamboard' : m === 'ba' ? 'balsa' : 'print3d', X = tallas(t0, m === 'pla' ? 'lw' : m); t.g[m] = t0.g[m].map((y, i) => { for (const q of 'gcfn') { const w = o[q] - best[2][q]; if (!w) continue; const a = variante(id, PASO[q][0]) || variante(id, 'p'), b = variante(id, PASO[q][1]) || variante(id, q); if (!a || !b || !a.g[m] || !b.g[m]) continue; y += w * (seco(b, mk, m, X[i]) - seco(a, mk, m, X[i])); } return y; }); }
  const w = o.n - best[2].n; if (w) { const a = variante(id, 'p'), b = variante(id, 'n'); if (a && b) t.S = t.S.map((y, i) => y * (b.S[i] / a.S[i]) ** w); } return t;
}

// ---- lo que se prueba, de menos a más
const COSTE = { p: 0.5, g: 1, c: 0.9, f: 1.6, n: 1.8, et: 4, e1: 4.6 };
export const CMAKE = 6, CFIL = 1;      // otro material: sólo si con el suyo no sale ni con todos los cambios (4 a 5,8), o si sale por los pelos
const CAND = new Map();
export function candidatos(id) { let L = CAND.get(id); if (L) return L; const F = RECETAS[id]; const nada = F && !cuenta(F).length, keys = F ? Object.keys(F.v).filter((v) => !nada || !/c$/.test(v)) : []; L = F ? keys.map((v) => { const d = dentro(v); if (nada) d.c = 0; let c = v === 'p' ? COSTE.p : d.e ? COSTE[d.e] : 0; for (const q of 'gcfn') if (d[q]) c += COSTE[q]; return { v, c, e: !!d.e, o: d }; }).sort((a, b) => a.c - b.c) : []; CAND.set(id, L); return L; }
/* sólo más pequeño: hasta donde empieza la galería */
const PEQ = new Map(); export const pequeno = (id) => { let t = PEQ.get(id); if (t === undefined) { const v = variante(id, 'p'); t = v ? { ...v, z: [v.z[0], v.z[1], TIPOS[id].z[0]] } : null; PEQ.set(id, t); } return t; };

// ---- y cómo se cuenta
const CUERPO = { glider: ['Cuerpo de velero, más fino', 'Slim glider body'], sport: ['Cuerpo deportivo, más fino', 'Slimmer sport body'], old_glider: ['Cuerpo de velero antiguo, más fino', 'Slimmer vintage glider body'], classic: ['Cuerpo sencillo de cajón', 'Plain box body'], flying_boat: ['Casco sin aletas', 'Hull without sponsons'], tube_jet: ['Cuerpo de tubo, de reactor clásico', 'Classic tube jet body'] };
const cm = (s) => String(R(s) / 10).replace('.', ','), cinco = (g) => (Math.abs(g) < 20 ? Math.max(1, R(Math.abs(g))) : 5 * R(Math.abs(g) / 5)), pesa = (g) => [`Unos ${cinco(g)} g ${g >= 0 ? 'menos' : 'más'}`, `About ${cinco(g)} g ${g >= 0 ? 'lighter' : 'heavier'}`];
/* x = {make, fil, make0, fil0, span, span0, o (letras)} → [{k, v, a, t, d, te, de, g}]: g es lo que baja el avión pelado al hacer cada cambio detrás del anterior, así que suman lo que se quita en total */
export function receta(id, x) {
  const F = RECETAS[id] || { v: {} }, T = TIPOS[id], L = [], ac = { e: '', g: 0, c: 0, f: 0, n: 0 }; let make = x.sinb ? x.make : x.make0, fil = x.sinb ? x.fil : x.fil0, span = x.span0;      // (si en su material este avión no sale, se compara ya en el otro)
  const pes = () => { const vacia = !ac.e && !ac.g && !ac.c && !ac.f && !ac.n, t = vacia && span >= T.z[0] ? T : avion(id, ac); return t ? seco(t, make, fil, span) : 0; };
  const PARA = { plomo: ['Así se equilibra con menos plomo', 'Balances with less lead'], cabe: ['Así cabe tu batería', 'Your battery fits'] }, para = (k) => (k === 'engines' ? (/^edf/.test(F.e) ? ['Así vale tu motor de hélice', 'Your propeller motor works'] : x.nm === 1 ? ['Vuela con un solo motor', 'Flies on a single motor'] : ['Vuela con dos motores', 'Flies on two motors']) : PARA[(x.para || {})[LETRA[k]] === 'cabe' ? 'cabe' : (x.para || {})[LETRA[k]] ? 'plomo' : '']);
  let m = pes(); const pon = (k, v, a, t, te, extra) => { const n = pes(), g = m && n ? R(m - n) : 0, P0 = para(k), [d, de] = g < 3 && P0 ? P0 : pesa(g); m = n || m; L.push({ k, v, a, t, d: extra && extra[0] ? `${d}. ${extra[0]}` : d, te, de: extra && extra[1] ? `${de}. ${extra[1]}` : de, g }); };
  if (x.span < x.span0) { span = x.span; pon('span', x.span, x.span0, `Más pequeño: ${cm(span)} cm`, `Smaller: ${R(span) / 10} cm`); }
  if (x.fil !== x.fil0) { fil = x.fil; pon('fil', fil, x.fil0, 'Con LW-PLA, el plástico que se espuma', 'In LW-PLA, the foaming filament'); }
  if (x.make !== x.make0) { make = x.make; const N = { foamboard: ['En foamboard', 'In foamboard'], print3d: ['Impreso en 3D', '3D printed'], balsa: ['En balsa', 'In balsa'] }[make]; pon('make', make, x.make0, ...N); if (x.sinb) { const c = L.at(-1), b = { foamboard: ['foamboard', 'foamboard'], print3d: ['impresión 3D', '3D printing'], balsa: ['balsa', 'balsa'] }[x.make0]; c.d = `En ${b[0]} este avión no se puede hacer aquí`; c.de = `This plane can’t be made in ${b[1]} here`; } }
  const o = x.o; if (o.e) { ac.e = o.e; const n = o.e === 'et' ? 2 : 1, tur = /^edf/.test(F.e), t = n === 2 ? (tur ? ['Dos hélices en vez de turbinas', 'Two propellers instead of fans'] : ['Dos motores en vez de cuatro', 'Two motors instead of four']) : tur ? ['Hélice delante en vez de turbina', 'Front propeller instead of a fan'] : ['Un solo motor, delante', 'A single motor at the front']; pon('engines', o.e === 'et' ? 'twin' : 'nose', F.e, ...t); const c = L.at(-1); if (c.g >= 3) { const q = para('engines'); c.d = `${q[0]}. ${c.d}`; c.de = `${q[1]}. ${c.de}`; } }
  const r = F.r || {}; if (o.f) { ac.f = 1; pon('fuselage', ...r.fuselage.slice(0, 2), ...(CUERPO[r.fuselage[0]] || ['Cuerpo más ligero', 'Lighter body'])); }
  if (o.g) { ac.g = 1; pon('gear', 'none', r.gear[1], 'Sin tren', 'No landing gear', ['Se lanza a mano y aterriza sobre la panza', 'Hand launch, belly landing']); }
  if (o.c) for (const [k, t, te] of [['canopy', 'Sin cabina', 'No canopy'], ['cowl', 'Sin carenado del motor', 'No cowl']]) { const q = r[k]; if (!q || q[3] || (x.solo && !x.solo.includes(k))) continue; ac.c = Math.min(1, ac.c + parteC(F, k)); if (ac.c > 0.98) ac.c = 1; pon(k, 'none', q[1], t, te); }
  if (o.n) { ac.n = 1; pon('chord', r.chord[0], 1, `Ala un ${R((1 - r.chord[0]) * 100)} % más estrecha`, `Wing ${R((1 - r.chord[0]) * 100)}% narrower`); }
  return L;
}
// el pariente más parecido, por orden
export const PARIENTE = { trainer: ['stol', 'motoglider', 'glider', 'fw_zagi'], trainer_low: ['trainer', 'parasol', 'stol'], easy_pusher: ['motoglider', 'trainer', 'glider'], stol: ['trainer', 'bush', 'motoglider'], bush: ['stol', 'parasol', 'trainer'], biplane: ['parasol', 'tandem', 'stol', 'trainer'], bipe_aero: ['biplane', 'parasol', 'sport'], triplane: ['biplane', 'parasol', 'tandem'], parasol: ['stol', 'trainer', 'glider'], gull: ['parasol', 'stol', 'trainer'], golden_racer: ['sport', 'pylon', 'trainer_low'], glider: ['motoglider', 'sailplane_v', 'fw_glider'], motoglider: ['glider', 'sailplane_v', 'fw_glider'], sailplane_v: ['glider', 'motoglider', 'sailplane_t'], sailplane_t: ['glider', 'sailplane_v', 'fw_glider'], sport: ['trainer_low', 'pylon', 'trainer'], warbird: ['golden_racer', 'sport', 'trainer_low', 'trainer'], warbird_gull: ['warbird', 'golden_racer', 'gull', 'trainer_low'], pylon: ['sport', 'golden_racer', 'fw_zagi'], aero3d: ['profile3d', 'sport', 'stol', 'trainer'], profile3d: ['aero3d', 'sport', 'stol', 'trainer'], jet_edf: ['delta_edf', 'jet_twin_tail', 'delta_prop', 'canard', 'fw_zagi'], delta_edf: ['delta_prop', 'jet_edf', 'jet_twin_tail', 'fw_zagi'], jet_twin_tail: ['jet_edf', 'delta_edf', 'delta_prop', 'fw_zagi'], canard: ['delta_prop', 'fw_zagi', 'tandem'], tandem: ['biplane', 'stol', 'trainer'], twin_boom: ['easy_pusher', 'motoglider', 'trainer'], twin_body: ['twin', 'twin_boom', 'trainer_low'], delta_prop: ['fw_zagi', 'delta_edf', 'canard'], fw_zagi: ['delta_prop', 'fw_glider', 'glider', 'delta_edf'], fw_glider: ['sailplane_t', 'glider', 'fw_zagi'], twin: ['twin_boom', 'trainer_low', 'trainer'], cargo: ['twin', 'bush', 'stol', 'trainer'], airliner: ['jet_edf', 'twin', 'cargo', 'motoglider'], amphibian: ['seaplane', 'floatplane', 'bush', 'stol'], seaplane: ['amphibian', 'floatplane', 'stol'], floatplane: ['bush', 'seaplane', 'stol'], survey: ['twin_boom', 'easy_pusher', 'motoglider'] };
