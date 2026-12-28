// Las proporciones de fábrica de los 38 aviones, en sus tres tamaños: morro, brazo de cola, hueco ala-cola, batería, sitio para ajustarla y plomo. Con LW-PLA a 0,8 y a 0,55 g/cm³.
//   node docs/avion/tests/test_proporciones.mjs [--ver]          RAIZ=<proyecto>: otra carpeta
// Todo en cuerdas medias del ala principal. Los números son reglas de aeromodelismo (morro 1–1,3; brazo 2,5–3; batería 15–22 % en eléctricos de hélice) y proporciones de aviones conocidos; no salen de un ensayo.
import { g, diseno, bal, getAf, EQ, SZ, modulo } from './tengo/lib.mjs';
const AE = await modulo('aero'), BG = await modulo('bodygeo'), AF = await modulo('airfoil'), VER = process.argv.includes('--ver'); let n = 0, mal = 0; const chk = (c, m) => { n++; if (!c) { mal++; console.log('MAL', m); } };
/* tipo: [morro mín, morro máx, brazo mín, hueco mín, batería mín %, máx %, por qué no son los normales] */
const NORMAL = [1.0, 1.3, 2.5, 1.3, 15, 23.5, ''], OTROS = {
  aero3d: [1.0, 1.3, 2.5, 1.0, 15, 23.5, 'acrobático 3D: hueco ≥ 1,0'], profile3d: [1.0, 1.3, 2.5, 1.0, 15, 23.5, 'acrobático 3D: hueco ≥ 1,0'],
  triplane: [1.0, 1.5, 2.5, 1.3, 15, 23.5, 'tres alas de cuerda corta: la cuerda de una no es la medida del avión'],
  glider: [1.3, 2.0, 3.6, 2.0, 15, 22, 'velero: ala estrecha, morro de 1,5 a 2 cuerdas'], motoglider: [1.2, 1.8, 3.2, 2.0, 15, 22, 'motovelero: igual'], sailplane_v: [1.4, 2.1, 3.9, 2.0, 15, 22, 'velero'], sailplane_t: [1.8, 2.7, 3.7, 2.0, 15, 22, 'velero sin motor: la pila hace de contrapeso'],
  easy_pusher: [1.5, 2.2, 2.6, 1.3, 15, 23, 'motor en pilón detrás del CG: la batería lo equilibra delante'], amphibian: [1.7, 2.2, 2.5, 1.3, 15, 23, 'casco: el escalón tiene que quedar justo detrás del CG, o no despega del agua'], seaplane: [1.8, 2.2, 2.5, 1.3, 15, 23, 'casco: igual'],
  twin_boom: [1.4, 2.3, 2.7, 1.3, 15, 23, 'empuje: el motor va detrás'], survey: [1.5, 2.6, 4.0, 2.5, 14.5, 23, 'empuje y ala larga'],
  twin: [1.3, 1.9, 2.6, 1.3, 15, 23, 'motores en el ala: el morro no lleva motor'], cargo: [1.5, 2.1, 2.7, 1.3, 15, 23, 'motores en el ala'], airliner: [1.8, 2.4, 2.5, 1.0, 14, 23, 'avión de pasajeros: turbinas en el ala, flecha'],
  jet_edf: [1.2, 1.85, 1.4, 0.3, 18, 31, 'reactor: turbina detrás y cola pegada'], jet_twin_tail: [1.0, 1.6, 1.4, 0.3, 18, 31, 'reactor de ala enorme'], delta_edf: [0.8, 1.25, 0, 0, 18, 31, 'delta sin cola'],
  delta_prop: [0.25, 0.5, 0, 0, 13, 20, 'delta: la cuerda es media envergadura; con más batería, en foamboard y balsa pesa el morro'], canard: [2.8, 3.5, 0, 0, 15, 22, 'el ala va detrás'], tandem: [1.0, 1.5, 0, 0, 15, 23, 'dos alas'],
};
// dónde se admite algo de plomo, hasta qué parte del peso (impreso)
const PLOMO = { biplane: 0.02 /* sólo en el de 1,40 m: ni la batería más grande de la lista llega */, fw_zagi: 0.03, fw_glider: 0.035 };          // alas volantes: sin morro del que tirar y con el peso de las puntas detrás (antes, un 10 y un 15 %)
const LWS = [0.8, 0.55];
/* La abertura de la tapa (o de la cabina que se quita): el tramo seguido más largo sin un ala en el techo ni pegada encima. La batería tiene que entrar derecha: HOLGURA mm más que su largo.
   El ancho lo mira test_tapa.py, que tiene los labios de verdad */
const HOLGURA = 8;
function abertura(d, alto) {
  const f = d.fuselage, c = f.canopy || {}, o = c.on && c.hatch ? c : f.hatch.on ? f.hatch : null; if (!o) return null;
  return BG.hold(d, () => { BG.useAf(getAf); const F = BG.bodyOf(d).F, W = o.side === 'bottom' ? [] : g.wingKinds(d).map((k) => { const S = g.surf(d, k), P = g.secFrame(S, 0), r = g.sectionRes(d, k, 0, getAf); return { a: P(0, 0)[0], b: P(1, 0)[0], z: (u, s) => P(u, AF.zAt(r, u, s))[2] }; });
    const tapado = (X) => { const top = F.top(X), h = top - F.bot(X); return W.some((w) => { const u = (X - w.a) / (w.b - w.a); if (u < 0 || u > 1) return false; const zu = w.z(u, 'up'), zl = w.z(u, 'lo'); return zl < top + 25 && zu > top - Math.max(0.175 * h, alto + 6); }); };
    let run = -1, best = 0; for (let X = +o.x0; X <= +o.x0 + +o.len + 1e-6; X++) { run = tapado(X) ? -1 : run + 1; best = Math.max(best, run); } return best; });
}
for (const T of SZ.TYPES) for (const q of ['min', 'def', 'max']) {
  const d = diseno(T.id, T.span[q]), fw = g.isFW(d), B = bal(d), k = `${T.id} ${T.span[q]}`, bg = B.E.batt.g * (B.E.nb || 1), pc = 100 * bg / B.M, st = g.stats(d), plomo = (B.ballast + B.aft) / B.M;
  chk(d.assist.v === (T.v || 2), `${k}: el diseño nuevo no dice con qué medidas se hizo`);
  { const e = JSON.parse(JSON.stringify(d)), c = SZ.applyAuto(e, { getAf }); chk(!c.length, `${k}: al abrirlo otra vez cambia ${c}`); }
  chk(B.cabe, `${k}: la batería no cabe`); chk(B.xBest >= B.bmin - 0.5 && B.xBest <= B.bmax + 0.5, `${k}: la batería se sale de su sitio`);
  chk(plomo <= (PLOMO[T.id] || 0) + 1e-9 || (B.ballast + B.aft) < 0.5, `${k}: pide ${(B.ballast + B.aft).toFixed(0)} g de plomo (${(100 * plomo).toFixed(1)} %)`);
  if (!fw) {
    { const a = abertura(d, B.E.batt.h), l = B.E.batt.len; if (a !== null) chk(a >= l + HOLGURA, `${k}: la tapa deja ${a.toFixed(0)} mm y la batería mide ${l}: no entra derecha`); }
    const [m0, m1, br, hu, b0, b1] = OTROS[T.id] || NORMAL, c = AE.planOf(d, 'wing').mac, W = ['wing', 'wing2', 'wing3'].filter((w) => g.isOn(d, w) && !['canard', 'tandem'].includes(g.roleOf(d, w))), le = W.reduce((a, w) => a + +d[w].x, 0) / W.length / c, te = Math.max(...W.map((w) => +d[w].x + +d[w].root_chord));
    chk(le >= m0 - 0.01 && le <= m1 + 0.01, `${k}: morro de ${le.toFixed(2)} cuerdas (${m0}–${m1})`);
    if (br) { const l = st.lh / st.MAC, h = (d.htail.x - te) / c; chk(l >= br - 0.01, `${k}: brazo de cola de ${l.toFixed(2)} cuerdas (≥ ${br})`); chk(h >= hu - 0.01, `${k}: hueco de ${h.toFixed(2)} cuerdas (≥ ${hu})`); chk(Math.abs(st.Vh - T.Vh) < 0.05, `${k}: Vh ${st.Vh.toFixed(2)}, y tenía que ser ${T.Vh}`); }
    if ((d.gear || {}).kind === 'hull') { const p = BG.hold(d, () => { BG.useAf(getAf); return BG.bodyOf(d).F.steps[0]; }), x = (p - B.cg) / c; chk(x > 0.08 && x < 0.34, `${k}: el escalón del casco queda ${x.toFixed(2)} cuerdas detrás del CG (0,08–0,34)`); }
    chk(pc >= b0 && pc <= b1, `${k}: batería del ${pc.toFixed(1)} % (${b0}–${b1})`);
    // sitio para ajustar, en % de cuerda de CG. En el tamaño normal, al menos 1 hacia cada lado; en los extremos puede quedar pegada a un tope, pero sin plomo
    const del = (B.xBest - B.bmin) * bg / B.M / c * 100, at = (B.bmax - B.xBest) * bg / B.M / c * 100; if (q === 'def') { chk(del >= 1, `${k}: la batería sólo puede adelantar el CG un ${del.toFixed(1)} % de cuerda`); chk(at >= 1, `${k}: la batería sólo puede atrasar el CG un ${at.toFixed(1)} % de cuerda`); }
    chk(B.st.static_margin === undefined || B.st.static_margin > 0.05, `${k}: margen estático corto`);
    for (const s of ['htail', 'vtail']) if (g.isOn(d, s)) chk(+d[s].structure.wall >= 0.45, `${k}: cola de ${d[s].structure.wall} mm: más fina que una línea de plástico`);
    // la batería da la corriente que pide el motor
    if (B.E.P) { const A = B.E.P / (B.E.nb || 1) / (3.7 * B.E.batt.cells * 0.9); chk(A <= 30 * B.E.batt.mAh / 1000, `${k}: ${A.toFixed(0)} A de una de ${B.E.batt.mAh} mAh`); }
    if (VER) console.log(`${k.padEnd(20)} morro ${le.toFixed(2)} · brazo ${br ? (st.lh / st.MAC).toFixed(2) : '—'} · batería ${B.E.batt.cells}S ${B.E.batt.mAh} ${pc.toFixed(0)} % · ajuste ${del.toFixed(1)} / ${at.toFixed(1)} · ${B.M.toFixed(0)} g`);
  }
  // LW-PLA más ligero (0,55): se equilibra moviendo la batería, sin plomo
  const P = fw ? g.buildPreview(d, getAf).pieces.map((p) => ({ mass_g: p.mass_g * 0.93, box: p.box, centroid: p.centroid })) : EQ.estimadas(d, { getAf }).map((p) => ({ group: p.k, mass_g: p.m, centroid: [p.x] }));
  for (const rho of LWS) { const C = EQ.equilibrio(d, { getAf, T: SZ.assistOf(d).T, real: true, pieces: P.map((p) => ({ ...p, mass_g: p.mass_g * rho / 0.8 })) }), x = (C.ballast + C.aft) / C.M; chk(x <= (PLOMO[T.id] || 0) + 1e-9 || (C.ballast + C.aft) < 0.5, `${k}: con LW-PLA de ${rho} g/cm³ pide ${(C.ballast + C.aft).toFixed(0)} g`); }
}
console.log(`${SZ.TYPES.length} tipos × 3 tamaños · ${n} comprobaciones · ${mal} fallos`); process.exit(mal ? 1 : 0);
