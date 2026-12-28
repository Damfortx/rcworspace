// Taller de aviones RC — EL EQUILIBRIO, una sola cuenta para toda la página: galería, Simple, «Datos de vuelo», «Equilibrio» y «Cálculos».
// La misma cuenta en Python: mech3d/aircraft_equilibrio.py (LEEME, planos y guía). Si cambias una, cambia la otra: docs/avion/tests/test_equilibrio.py las compara.
//   1. Lo que pesa el avión y dónde: las piezas ya hechas (peso y centro de verdad); si no, la estimación de sizing3.js corregida con las 36 hechas (CAL);
//      en foamboard, lo que dicen los planos; en balsa, mech3d/balsa_mass.py (llega ya resuelto por balsaui.js).
//   2. Motor, variador, servos, receptor y cables en su sitio (balance3 de sizing3.js; ala volante: balance de tailless.js).
//   3. La batería, donde el centro de gravedad cae en su punto, si CABE ahí (sitio()): ancho y alto por dentro, sin el ala que cruza el fuselaje.
//   4. Si ni así, plomo: cuánto y dónde.
// Sin DOM. mm y g; X desde el morro hacia la cola.
import { isFW, isOn, isV3, surf, secFrame, sectionRes, wingKinds, shapeOf, isVTail, cutsOf, stats, clamp } from './geom.js?v=3';
import { zAt } from './airfoil.js?v=2';
import { bodyOf, edfData, boomLayout, hold, useAf } from './bodygeo.js?v=1';
import { planOf } from './aero.js?v=1';
import { balance as fwBalance, enEspuma } from './tailless.js?v=2';
import { balance3, printedParts } from './sizing3.js?v=1';
import { masasServos, masasPuestas, solos, bloque, carril, aparta, quita, movidos, variador } from './equipo_servos.js?v=1';
import { electronics, typeOf } from './sizing.js?v=3';
import { rodItems, frentes } from './mandos.js?v=1';
import { conMio } from './tengo_mio.js?v=1';
import { NEW } from './twin.js?v=1';

/* Estimación sin hacer las piezas → peso de verdad: [peso ×, centro + fracción de la cuerda media]. Medido en las 36 de la galería (volumen exacto de cada pieza). */
const CAL = { wing: [1.08, 0.035], wing2: [1.02, 0.03], wing3: [1.02, 0.03], delta: [1.24, 0.005], htail: [0.95, 0.03], htail_v: [1, 0.02], htail_cut: [1.06, 0.03], vtail: [0.93, 0],
  htail_fina: [1.05, 0.03], htail_fina_eli: [1.22, 0.03], htail_fina_jet: [0.73, 0.03], htail_fina_v: [1.09, 0.02], vtail_fina: [0.97, 0],      // colas de los aviones de ahora (assist.v = 2), medidas en 40 hechos el 28-12-2026; con un corte por medio, un 11 o un 18 % más
  fuselage: [0.92, -0.06], fus_boom: [0.89, 0.13], canopy: [0.72, 0], hatch: [1.4, 0], cowl: [1.15, 0], duct: [0.9, 0], gear: [0.95, 0], wheel: [0.93, 0], nacelle: [0.9, 0], strut: [0.9, 0] };
const FW_CAL = 0.93;                                             // la vista previa del ala volante pesa un 7 % de más
export const GAP = 1;                                            // aire a cada lado de la batería

export function estimadas(d, ctx) {
  const c = planOf(d, 'wing').mac, delta = shapeOf(d.wing) === 'delta', rho = ({ pla: 1.24, lwpla: 0.8, petg: 1.27 }[(d.print || {}).material] || 1.24) / 1000, B = boomLayout(d, ctx.getAf).filter((b) => b.twin);
  const fina = (k) => /^[hv]tail$/.test(k) && (d.assist || {}).v >= 2 && (d[k].structure || {}).mode === 'shell', junta = (k) => (fina(k) && cutsOf(d, k).length ? (k === 'vtail' ? 1.18 : 1.11) : 1), jet = (d.fuselage || {}).kind === 'jet';
  const name = (k) => (fina(k) ? (k === 'vtail' ? 'vtail_fina' : isVTail(d) ? 'htail_fina_v' : jet ? 'htail_fina_jet' : d.htail.shape === 'elliptic' ? 'htail_fina_eli' : 'htail_fina') : k === 'wing' && delta ? 'delta' : k === 'fuselage' && B.length ? 'fus_boom' : k === 'htail' && isVTail(d) ? 'htail_v' : k === 'htail' && !delta && cutsOf(d, 'htail').length ? 'htail_cut' : k);
  const out = printedParts(d, ctx).filter((p) => !(B.length && p.k === 'boom')).map((p) => { const [k, s] = CAL[name(p.k)] || [1, 0]; return { k: p.k, m: p.m * k * junta(p.k), x: p.x + s * c }; });
  if (ctx.getAf) out.push(...frentes(d, ctx.getAf, rho));
  for (const b of B) out.push({ k: 'boom', m: 8 * (b.xb - b.xa) * (b.d + 16) * rho, x: (b.xa + b.xb) / 2 }, { k: 'boom', m: 360 * (b.d + 26) * rho, x: b.x1 - 60 });     // los soportes: los del ala y los de la cola
  return out;
}
const centro = (p) => (Array.isArray(p.centroid) ? +p.centroid[0] : (p.box.min[0] + p.box.max[0]) / 2);
export const hechas = (pieces) => pieces.filter((p) => +p.mass_g > 0).map((p) => ({ k: p.group || 'pieza', m: +p.mass_g, x: centro(p) }));

/* Dónde cabe la batería dentro del fuselaje: [[adelante, atrás]…] (X de su centro). wall = grosor de la pared (en foamboard, el de la plancha) */
export function sitio(d, B, wall, getAf) {
  // (el fuselaje clásico tiene el morro abierto aunque no lleve cortafuegos, como sale impreso: aircraft.py)
  const N0 = bodyOf(d), N = isV3(d) || N0.fuselage.firewall.on ? N0 : bodyOf({ ...d, engines: null, fuselage: { ...d.fuselage, firewall: { ...d.fuselage.firewall, on: true } } });
  const F = N.F, L = F.Ln, e = N0.engines.layout, out = [];
  if (F.kind === 'profile') return [[30 + B.len / 2, Math.max(60, 0.5 * L)]];           // (pegada a un costado con velcro)
  const T = edfData(d), x0 = e === 'nose' && N0.fuselage.firewall.on ? 18 : 6, x1 = Math.min(e === 'pusher' ? L - 30 : 0.72 * L, T ? T.x - 12 : 1e9);
  const W = wingKinds(d).map((k) => { const S = surf(d, k), P = secFrame(S, 0), r = sectionRes(d, k, 0, getAf); return { a: P(0, 0)[0], b: P(1, 0)[0], z: (u, side) => P(u, zAt(r, u, side))[2] }; });
  const libre = (X) => hueco(X, B.w, B.h) || hueco(X, B.h, B.w);                        // plana o de canto
  const man = wall < 2.5 && NEW.includes(d.fuselage.kind) && (d.print || {}).joint === 'tenon' ? ((d.cuts || {}).fuselage || []).map(Number) : [], pared0 = wall, cua = wall > 2.5 && F.kind === 'tube_jet' ? +d.wing.x - 11 : NaN, al = man.length ? 1.5 : cua > 0 ? 2.5 : 0;      // cua: reactor de tubo en foamboard, la batería pasa por la ventana de la cuaderna de delante del ala, y justa por encima de ella
       // el manguito de cada junta estrecha el hueco (sólo en los cuerpos nuevos); al = y el asiento impreso del ala, por arriba y por abajo
  const hueco = (X, bw, bh) => {
    const wall = pared0 + (man.some((c) => c - 3 <= X && X <= c + (+d.print.tenon_len || 12) + 3) ? 2.8 : 0) + (Math.abs(X - cua) <= 5 ? 3 : 0);
    const lo0 = F.bot(X) + wall, hi0 = F.top(X) - wall; let Z = [[lo0, hi0]];
    for (const w of W) { const u = (X - w.a) / (w.b - w.a); if (u < 0 || u > 1) continue; const zl = w.z(u, 'lo') - al, zu = w.z(u, 'up') + al; Z = Z.flatMap(([a, b]) => (zu <= a || zl >= b ? [[a, b]] : [[a, zl], [zu, b]])); }
    return Z.some(([a, b]) => {
      if (b - a < bh + GAP) return false;
      const m = clamp((lo0 + hi0) / 2, a + (bh + GAP) / 2, b - (bh + GAP) / 2);     // lo más cerca posible del centro, que es donde más ancho hay
      return Math.min(F.halfW(X, m - bh / 2), F.halfW(X, m + bh / 2), F.halfW(X, m)) - wall >= bw / 2 + GAP;
    });
  };
  let a = null; const n = Math.floor((x1 - x0) / 4);
  for (let i = 0; i <= n + 1; i++) {
    const X = x0 + 4 * i, ok = i <= n && libre(X);
    if (ok && a === null) a = X;
    if (!ok && a !== null) { const b = X - 4; if (b - a >= B.len) out.push([a + B.len / 2, b - B.len / 2]); a = null; }
  }
  return out;
}
// el sitio donde cabe más cercano a x
export function cerca(Z, x) { let v = null; for (const [a, b] of Z) { const q = clamp(x, a, b); if (v === null || Math.abs(q - x) < Math.abs(v - x)) v = q; } return v; }

/* o = {getAf, T (tipo; si falta, el del asistente), method: 'print3d'|'foamboard', pieces (vista previa o hechas), real (son las hechas), items (foamboard: [{k, m, x}] de los planos),
        servos ([[g, x]…] de «Servos y mandos»; sólo cuentan si la persona los movió: solos()), wall}
   → {ok, wait, xBest, x (= xBest), bmin, bmax, cabe, ballast, aft, leadX, cg, cgGot, cgMin, cgMax, M, E, parts, src}  — la forma de balance3() */
export function equilibrio(d, o = {}) { useAf(o.getAf); if (o.servos && solos(d)) o = { ...o, servos: null, yaPuestos: true }; return isFW(d) ? volante(d, o) : hold(d, () => clasico(d, o)); }
const poco = (lead, M, cg, max) => lead > 0 && lead < 0.005 * M && cg <= max;      // menos del 0,5 % del peso y ya dentro del intervalo: la cuenta no da para pedir 1 o 2 g
function clasico(d, o) {
  const T = o.T || conMio(typeOf((d.assist || {}).type), d.assist) || {}, foam = o.method === 'foamboard', st = stats(d), M = +d.mass.target_g;
  if (foam && !(o.items && o.items.length)) return { wait: true, ok: false, cg: st.cg_x, cgMin: st.cg_min, cgMax: st.cg_max };
  const v3 = isV3(d), items = foam ? null : o.real && o.pieces ? hechas(o.pieces) : estimadas(d, o), wall = foam ? +o.wall || 5 : +d.fuselage.wall || 0.8;
  let tapa = (o.servos || {}).puestos || [];                       // lo que ocupan los servos del fuselaje: ahí no va la batería
  const place = (B, xb, W) => { const Z0 = isOn(d, 'fuselage') ? sitio(d, B, wall, o.getAf) : [], Z1 = quita(Z0, tapa, B.len), Z = Z1.length ? Z1 : Z0; return Z.length ? { x: cerca(Z, xb), bmin: Z[0][0], bmax: Z[Z.length - 1][1], cabe: true, choca: !Z1.length } : { x: clamp(xb, W[0], W[1]), bmin: W[0], bmax: W[1], cabe: !isOn(d, 'fuselage') }; };
  const con = (x) => balance3(d, T, { getAf: o.getAf, servos: o.servos ? (E) => masasPuestas(d, { foam, servo_g: E.servo_g }, o.servos) : ((E) => masasServos(d, { foam, servo_g: E.servo_g, x })), foamParts: foam ? o.items : null, items, E: v3 ? null : electronics(T.wkg === undefined ? { ...T, ...LIBRE } : T, M, +d.wing.span), place }, M);
  // la batería manda: si cae encima de los servos sueltos del fuselaje, se corren ellos y se vuelve a buscar su sitio (como mucho 4 veces)
  const S = o.servos ? null : bloque(d, foam), asienta = (x0) => {
    if (S) tapa = []; let x = x0, r = con(x), Z = null;
    for (let i = 0; S && i < 4; i++) { const v = r.cabe ? aparta(S, x, r.xBest, r.E.batt.len, Z ||= carril(S, sitio(d, S, wall, o.getAf))) : x; if (v === x) break; if (v === null) { tapa = [[x - S.a, x + S.b]]; r = con(x); break; } x = v; r = con(x); }
    if (S && !tapa.length) { tapa = [[x - S.a, x + S.b]]; if (r.cabe && aparta(S, x, r.xBest, r.E.batt.len, []) !== x) r = con(x); }
    return [x, r];
  };
  const quiere = S && !o.yaPuestos ? movidos(d, o.method).sx : null, bien = S && quiere != null ? asienta(S.x)[0] : null, [sx, R] = asienta(S ? quiere ?? S.x : null);
  R.sv = S ? { x: sx, x0: bien ?? sx, a: S.a, b: S.b } : null; R.esc = variador(R.parts, R.M);
  if (poco(R.ballast, R.M, R.cgGot, R.cgMax)) { R.ballast = 0; R.ok = true; }
  return { ...R, otra: R.ok || !(R.ballast > 0.5 || R.aft > 0.5) ? null : otra(R, place, movidos(d, o.method).alt), made: (foam ? o.items : items).reduce((a, q) => a + q.m, 0), src: foam ? 'foam' : o.real && o.pieces ? 'real' : 'est' };
}
const LIBRE = { wkg: 150, thr: 0.45, minutes: 8, prop: 0.25 };    // avión clásico sin tipo elegido: equipo normal
/* Otra batería de las que se venden que lo equilibra sin plomo: mayor si pesa la cola (hasta 1,8 veces), menor si pesa el morro (hasta la mitad y mientras no tenga que dar más de 30 veces su capacidad: DESCARGA) */
const MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000];
const DESCARGA = 30;
export function pila(cells, mAh) {
  const R = Math.round, wide = cells > 4 ? 1.35 : 1, w = R(30 + 0.002 * mAh * wide), h = R(6.5 * Math.min(cells, 4) * wide + 0.0015 * mAh);
  return { cells, mAh, g: R(0.028 * mAh * cells + 6), w, h, len: R(clamp(3800 * mAh * cells * 3.7 / 1000 / (w * h), 40, 200)) };
}
function otra(R, place, pide) {
  const b0 = R.E.batt; if (!b0.mAh || !R.cabe) return null;
  const nb = R.E.nb || 1; let m = 0, mx = 0; for (const [g, x] of R.parts) { m += g; mx += g * x; }
  const L = MAH.filter((c) => (R.ballast > 0.5 ? c > b0.mAh : c < b0.mAh)); if (!(R.ballast > 0.5)) L.reverse();
  const p = L.includes(pide) && pila(b0.cells, pide); if (p && p.g <= 1.8 * b0.g && p.g >= 0.5 * b0.g) L.unshift(pide);
  for (const c of L) {
    const b = pila(b0.cells, c); if (b.g > 1.8 * b0.g || b.g < 0.5 * b0.g || (c < b0.mAh && (R.E.P || 0) / nb / (3.7 * b0.cells * 0.9) > DESCARGA * c / 1000)) break;
    const g = nb * b.g, xb = ((m + g) * R.cg - mx) / g, P = place(b, xb, [R.bmin, R.bmax]); if (!P.cabe || P.choca) continue;
    const cg = (mx + g * P.x) / (m + g); const r1 = (v) => Math.round(v * 10) / 10; if (cg <= (c === pide ? r1(R.cgMax) : Math.max(R.cg, (R.cg + r1(R.cgMax)) / 2)) + 1e-6 && cg >= r1(R.cgMin)) return { ...b, x: P.x, menos: c < b0.mAh };      // (los bordes, redondeados a 0,1 como en Python: si no, en el borde justo cada uno decía una batería)
  }
  return null;
}
function volante(d, o) {
  if (o.method === 'foamboard') d = enEspuma(d);
  const st = stats(d), foam = o.method === 'foamboard', base = { fw: true, cg: st.cg_x, cgMin: st.cg_min, cgMax: st.cg_max, le: +d.wing.x };
  if (foam && !(o.items && o.items.length)) return { ...base, wait: true, ok: false };
  const P = foam ? o.items.map((q) => ({ mass_g: q.m, centroid: [q.x] })) : o.real ? o.pieces : (o.pieces || []).map((p) => ({ mass_g: p.mass_g * FW_CAL, centroid: [centro(p)] }));
  const b = fwBalance(d, P, st, o.servos ? masasPuestas(d, { servo_g: +d.mass.servo_g || 0 }, o.servos) : null, !foam, foam || !o.getAf ? [] : rodItems(d, o.getAf)), parts = b.items.map((q) => [q.g, q.x, KIT[q.name] || 'pieza']), L2 = +(d.mass.battery_len) / 2 || 0;
  const x = b.mode === 'nobat' ? st.cg_x : base.le + Math.round((b.x_b - base.le) * 10) / 10, mx = parts.reduce((a, q) => a + q[0] * q[1], 0) + b.battery_g * x, cgGot = mx / b.total_g, lead = b.mode === 'nose' && !poco(b.ballast_g, b.total_g, cgGot, st.cg_max) ? Math.round(b.ballast_g * 10) / 10 : 0;
  const tail = +d.wing.x + +d.wing.sweep + 0.8 * +d.wing.tip_chord, aft = b.mode === 'tail' && cgGot < st.cg_min ? b.total_g * (st.cg_x - cgGot) / Math.max(20, tail - st.cg_x) : 0;
  return { ...base, src: foam ? 'foam' : o.real ? 'real' : 'est', made: P.reduce((a, q) => a + (+q.mass_g || 0), 0), fwb: b, xb: x, xBest: x, bmin: b.x_min + L2, bmax: b.x_max - L2, cabe: b.x_max - b.x_min >= 2 * L2, ballast: lead, aft, leadX: aft ? tail : b.ballast_x ?? b.x_min, cgGot, M: b.total_g, parts, st,
    E: { batt: { g: b.battery_g, len: 2 * L2 }, total: b.total_g - parts.filter((q) => q[2] === 'pieza').reduce((a, q) => a + q[0], 0) }, ok: lead <= 0.5 && aft <= 0.5, exact: b.mode === 'ok' };
}
const KIT = { Tubos: 'tubos', Motor: 'motor', '2 servos': 'servos', Servos: 'servos', 'Receptor y variador': 'receptor' };

// listo para volar, con su plomo, de 10 en 10 g (0 si aún no se sabe)
export const pesoVuelo = (B) => (B && !B.wait && B.M ? 10 * Math.round((B.M + (B.wood ? 0 : (B.ballast > 0.5 ? B.ballast : 0) + (B.aft > 0.5 ? B.aft : 0))) / 10) : 0);
// el mismo avión con ese peso: para la carga alar y la velocidad mínima (el «peso previsto» sólo sirve para elegir medidas y motor)
export const conPeso = (d, B) => { const g = pesoVuelo(B); return g ? { ...d, mass: { ...d.mass, target_g: g } } : d; };
const n = (v) => 5 * Math.round((v - 0.2) / 5), g = (v) => (v < 10 ? Math.max(1, Math.round(v)) : 5 * Math.round(v / 5));      // de 5 en 5: la cuenta no da para más (el 0,2: muchas medidas acaban justo en ,5 y Python y JavaScript no las redondean igual)
/* Lo que se dice, igual en todos los sitios: {lvl: 'ok'|'warn'|'wait', short, text, g (gramos de plomo, si pide), breve}. text es la larga: va al LEEME, a la guía y a las ayudas (igual en Python). En pantalla, breve */
export function decir(B) { const s = larga(B); return s && { ...s, breve: breve(B) }; }
/* La frase corta de la pantalla: {bateria: dónde va su centro, plomo: cuánto y dónde ('' si no pide), sin: cómo ahorrarse el plomo ('' si no hay cómo), texto: batería + plomo, para armar} */
function breve(B) {
  const v = (bateria, plomo = '', sin = '') => ({ bateria, plomo, sin, texto: `${bateria}${bateria && plomo ? ' + ' : ''}${plomo}.` });
  if (B.wood) { const m = Math.round(B.desde || 0), p = Math.round(B.ballast || B.aft || 0), pb = `≈ ${p} g de plomo`; return !m && !p ? v('Equilibrado sin plomo') : v(!m ? '' : `Batería a ${m} mm ${B.frente ? 'de la primera cuaderna' : 'del cortafuegos'}`, p > 0 ? pb + (B.ballast ? ' en el morro' : ' en la cola') : ''); }
  if (B.wait) return { bateria: '', plomo: '', sin: '', texto: 'Calculando…' };
  if (!B.cabe) return { bateria: '', plomo: '', sin: '', texto: 'La batería no cabe: agranda el cuerpo o usa una más pequeña.' };
  const at = (x) => (!B.fw ? `a ≈ ${n(x)} mm del morro` : x < B.le - 0.5 ? `a ≈ ${n(B.le - x)} mm por delante del borde de ataque, en la raíz` : `a ≈ ${n(x - B.le)} mm por detrás del borde de ataque, en la raíz`), dos = !!(B.E && B.E.nb === 2), o = B.otra, a = B.alt, p = B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0;
  const bat = a ? (dos ? 'Dos baterías' : 'Batería') + ` ${a.cells}S ${a.mAh} mAh, centro ` + at(B.xBest) : (dos ? 'Centro de cada batería ' : 'Centro de la batería ') + at(B.xBest), sitio = B.ballast > 0.5 ? (dos ? ', la mitad en cada morro' : B.fw ? ' en el morro' : ' en la punta') : dos ? ', la mitad en cada cola' : ' en la cola';
  if (!p || a) return v(bat);
  const pb = `≈ ${g(p)} g de plomo`; return v(bat, pb + sitio, o ? 'Sin plomo: ' + (dos ? 'dos de ' : '') + `${o.cells}S ${o.mAh} mAh, centro ` + at(o.x) + '.' : p > 0.1 * B.M ? 'Demasiado plomo: prueba otro tamaño.' : '');
}
function larga(B) {
  if (!B) return null;
  if (B.wood) return decirBalsa(B);
  if (B.wait) return { lvl: 'wait', short: '', text: 'El equilibrio sale al terminar los planos: depende de lo que pesan.' };
  const at = (x) => (!B.fw ? `≈ ${n(x)} mm de la punta del morro` : x < B.le - 0.5 ? `≈ ${n(B.le - x)} mm por delante del borde delantero del ala, en el centro` : `≈ ${n(x - B.le)} mm por detrás del borde delantero del ala, en el centro`);
  const mucho = !B.otra && Math.max(B.ballast, B.aft) > 0.1 * B.M ? ' Es mucho peso muerto: mejor otro tamaño u otra forma de hacerlo.' : '';
  const e = B.esc, corre = e ? e.k / B.E.batt.g : 0, esc = e ? ` Calculado con ${e.n > 1 ? 'los variadores' : 'el variador'} a ${at(e.x)}: si ${e.n > 1 ? 'van junto a los motores' : 'va junto al motor'}, ${B.aft > 0.5 ? 'hará falta menos plomo en la cola' : B.ballast > 0.5 || B.xBest - corre < B.bmin ? 'hará falta más plomo en el morro' : `la batería va unos ${n(corre)} mm más adelante`}.` : '';
  const mejor = (!B.otra ? mucho : ` O, sin plomo: cambia la batería por una ${B.otra.cells}S de ${B.otra.mAh} mAh (≈ ${B.otra.g} g), con su centro a ${at(B.otra.x)}.${B.otra.menos ? ' Volará menos rato.' : ''}`) + esc;
  if (B.alt && !(B.E && B.E.nb === 2)) return { lvl: 'ok', short: 'Se equilibra sin plomo', text: `Con una batería ${B.alt.cells}S de ${B.alt.mAh} mAh se equilibra sin plomo, con su centro a ${at(B.xBest)}.${B.alt.menos ? ' Volará menos rato.' : ''}${esc}` };      // (la que se está probando: equipo.js)
  if (B.cabe && B.E && B.E.nb === 2) {                              // dos cuerpos: una batería en cada uno y el plomo a medias (_decir2 de aircraft_equilibrio.py)
    const o = B.otra, alt = o ? ` O, sin plomo: cambia las dos baterías por otras de ${o.cells}S y ${o.mAh} mAh (≈ ${o.g} g cada una), con su centro a ${at(o.x)}.${o.menos ? ' Volará menos rato.' : ''}` : mucho;
    if (B.alt) return { lvl: 'ok', short: 'Se equilibra sin plomo', text: `Con dos baterías ${B.alt.cells}S de ${B.alt.mAh} mAh, una en cada cuerpo, se equilibra sin plomo, con su centro a ${at(B.xBest)}.${B.alt.menos ? ' Volará menos rato.' : ''}` };
    if (B.ballast > 0.5) return { lvl: 'warn', g: g(B.ballast), short: `Pide unos ${g(B.ballast)} g de plomo: la mitad en cada morro`, text: [`Pon cada batería lo más adelante que cabe en su cuerpo, con su centro a ${at(B.xBest)}, y añade unos ${g(B.ballast)} g de plomo: la mitad en cada morro.`, alt].join('') };
    if (B.aft > 0.5) return { lvl: 'warn', g: g(B.aft), short: `Pide unos ${g(B.aft)} g de plomo: la mitad en cada cola`, text: [`Pon cada batería lo más atrás que cabe en su cuerpo, con su centro a ${at(B.xBest)}, y añade unos ${g(B.aft)} g de plomo: la mitad en cada cola.`, alt].join('') };
    return { lvl: 'ok', short: 'Se equilibra sin plomo', text: `Se equilibra sin plomo con una batería en cada cuerpo, las dos con su centro a ${at(B.xBest)}.` };
  }
  if (!B.cabe) return { lvl: 'warn', short: 'La batería propuesta no cabe', text: 'La batería propuesta no cabe dentro: haz el cuerpo más ancho o más alto, o usa una más pequeña.' };
  if (B.ballast > 0.5) return { lvl: 'warn', g: g(B.ballast), short: `Pide unos ${g(B.ballast)} g de plomo en el morro`, text: [`Pon la batería lo más adelante que cabe, con su centro a ${at(B.xBest)}, y añade unos ${g(B.ballast)} g de plomo en la punta del morro.`, mejor].join('') };
  if (B.aft > 0.5) return { lvl: 'warn', g: g(B.aft), short: `Pide unos ${g(B.aft)} g de plomo en la cola`, text: [`Pon la batería lo más atrás que cabe, con su centro a ${at(B.xBest)}, y añade unos ${g(B.aft)} g de plomo en la cola.`, mejor].join('') };
  return { lvl: 'ok', short: 'Se equilibra sin plomo', text: `Se equilibra sin plomo con el centro de la batería a ${at(B.xBest)}.${esc}` };
}
// balsa: lo resuelve mech3d/balsa_mass.py y se mide desde el cortafuegos, como en el plano (el morro va más corto)
function decirBalsa(B) {
  const f = (v) => String(Math.round(v)), at = B.desde && B.frente ? `La batería va a ${f(B.desde)} mm de la cuaderna de delante, la primera del cuerpo.` : B.desde ? `La batería va a ${f(B.desde)} mm del cortafuegos, la pieza del morro donde se atornilla el motor.` : '', g = B.ballast || B.aft;
  return g > 0.5 ? { lvl: 'warn', g: Math.round(g), short: `Pide unos ${f(g)} g de plomo en ${B.ballast ? 'el morro' : 'la cola'}`, text: `${at} Hacen falta unos ${f(g)} g de plomo en ${B.ballast ? 'el morro' : 'la cola'}.`.trim() } : { lvl: 'ok', short: 'Se equilibra sin plomo', text: at || 'Se equilibra sin plomo.' };
}
