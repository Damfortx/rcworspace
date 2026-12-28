// Taller de aviones RC — importar un modelo propio, segunda mitad: de la medida (importmeasure.js) a un avión EDITABLE del taller.
// Se carga con import() sólo al usarlo. Sin DOM ni three.js (se prueba con node). mm y grados; X hacia la cola, +Y derecha, Z arriba.
// El avión que sale es parecido, no idéntico: las formas se miden; el perfil del ala, el peso, el motor y el equipo los pone el taller.
//   toDesign(M, {span, engine, gear, tail, wings, lang}, ctx) → {design, type, notes, frame, can}    ctx = {getAf}
//     notes (códigos; el texto lo pone importui.js): engine = el motor es una suposición · engine_no = ese motor no va con esta forma, se puso otro · tail_changed, tail_no = cola pedida, puesta o imposible ·
//     wings_added = el ala que falta la calculó el taller · fin, htail = no se vio, la puso el taller · wing_moved = el ala estaba en el aire, se bajó o subió hasta el cuerpo · size_max = alguna medida pasaba del máximo del taller · thin = alas sin espesor · body = cuerpo mal medido
//     can {engine, gear, tail}: lo que de verdad se puede elegir en este avión. Sin alas medidas lanza Error('noplane')
//   place(pos, M, span, frame) → el modelo llevado a los ejes y mm de ese avión · soup(design, getAf) → triángulos del avión
//   likeness(A, B) → [arriba, lado, frente] de 0 a 1
// Ojo con los «?v=»: tienen que ser los mismos que en plane.js, o el navegador carga dos veces cada módulo (pruebas/e2/versiones.mjs lo mira).
import * as G from './geom.js?v=3';
import { rowOf, edfData } from './bodygeo.js?v=1';
import * as SZ from './sizing.js?v=3';
import * as S3 from './sizing3.js?v=1';
import { cleanDesign } from './share.js?v=1';

const R = (v, s = 1) => Math.round(v / s) * s, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), clone = (o) => JSON.parse(JSON.stringify(o)), D2R = Math.PI / 180;
export const SPAN_MIN = SZ.SPAN_MIN, SPAN_MAX = SZ.SPAN_MAX;
const NAME = { es: 'Mi modelo', en: 'My model' };                       // nunca el nombre del archivo
const ENGINES = ['nose', 'pusher', 'pylon', 'twin', 'quad', 'edf', 'edf_pods', 'none'], GEARS = ['none', 'tricycle', 'taildragger', 'skid', 'floats'], PLAIN = ['conventional', 'biplane', 'triplane'];

// ------------------------------------------------------------------ perfil: el del taller más cercano en grosor (NO es el del modelo, y se dice)
const FOILS = [['clarky-il', 0.117], ['naca2412-il', 0.12], ['sd7037-il', 0.092], ['ag35-il', 0.087]], SYM = [6, 8, 9, 10, 12, 15];
export function foilOf(tc, cam) {
  if (!(tc > 0.03)) return null;                                        // ala sin espesor: se queda el del tipo
  if (Math.abs(cam) < 0.008) return `naca:00${String(SYM.reduce((a, b) => (Math.abs(b / 100 - tc) < Math.abs(a / 100 - tc) ? b : a))).padStart(2, '0')}`;
  return FOILS.reduce((a, b) => (Math.abs(b[1] - tc) < Math.abs(a[1] - tc) ? b : a))[0];
}

// ------------------------------------------------------------------ el avión del taller que más se le parece: de él salen peso, motor, mandos y materiales
const roleW = (M, ...r) => M.wings.find((w) => r.includes(w.role));
/* ala volante: sin cola y sin cuerpo de verdad, o con las derivas en las puntas */
export function isFlyingWing(M) {
  if (M.layout !== 'tailless') return false;
  const w = M.wings[0], f = M.fins[0], half = w.span / 2, tipFin = f && f.y > 0.8 * half;
  return !M.body || !!M.body.weak || (M.body.L < 1.25 * w.cr && (!f || tipFin)) || !!(tipFin && f.y > 0.85 * half && w.sweep > 0.25 * half);
}
export function baseType(M, eng) {
  if (isFlyingWing(M)) return SZ.typeOf(eng === 'none' ? 'fw_glider' : 'fw_zagi');
  const w = M.wings[0], half = w.span / 2, phi = Math.atan((w.sweep + 0.25 * (w.ct - w.cr)) / half) / D2R, AR = w.span / ((w.cr + w.ct) / 2), flat = !!(M.body && M.body.flat), tubes = M.booms.length > 0, other = roleW(M, 'upper', 'lower');
  const N = w.shape === 'panels' && w.nodes && w.nodes.length > 2 ? w.nodes : null, bend = N ? (N[1].z - N[0].z) / (N[1].y - N[0].y) - (N[N.length - 1].z - N[N.length - 2].z) / (N[N.length - 1].y - N[N.length - 2].y) : 0, wingForm = bend > 0.08 ? 'gull' : bend < -0.08 && N[1].z < N[0].z ? 'invgull' : '';
  const b = M.body, up = b && b.H ? (w.z - b.zc) / b.H : 0, pos = up > 0.22 ? 'high' : up < -0.22 ? 'low' : 'mid', len = b ? b.L / 1000 : 0;
  let best = null;
  for (const T of SZ.TYPES) {
    if (!T.v3) continue;
    let s = 0;
    if (T.layout === M.layout) s += 8;
    if (T.tail === M.tail) s += 2;
    if (T.engines === eng) s += 4;
    if (M.body && flat === (T.fuselage === 'profile')) s += flat ? 6 : 1;
    if (T.fuselage === 'twin_boom') s += tubes ? 5 : -3;
    if (T.fuselage === 'flying_boat' || T.gear === 'floats') s -= 3;
    if (other && (T.id === 'parasol') !== (other.span < 0.6 * w.span)) s -= 3;
    s -= Math.abs((T.phi || Math.atan((T.sweep || 0) / 90) * 57) - phi) / 20 + Math.abs(T.AR - AR) / 4;
    if ((T.wing_shape === 'elliptic') === (w.shape === 'elliptic')) s += 1;
    if (['gull', 'invgull'].includes(T.wing_shape) || wingForm) s += T.wing_shape === wingForm ? 3 : -2;
    s += T.pos === pos ? 1.2 : 0; s -= 2 * Math.abs((T.lam || 0.7) - w.ct / w.cr) + (T.Lb && len ? 3 * Math.abs(T.Lb - len) : 0) + Math.abs((T.dih || 0) - w.dih) / 8;
    if (!best || s > best.s) best = { T, s };
  }
  return best.T;
}

// ------------------------------------------------------------------ lo que la persona corrigió, sobre una copia de la medida
function corrected(M0, o, notes) {
  const M = { ...M0, wings: M0.wings.map((w) => ({ ...w })), fins: M0.fins.map((f) => ({ ...f })), pods: M0.pods || [], booms: M0.booms || [], body: M0.body && M0.body.W > 2 && M0.body.H > 2 ? M0.body : null };
  const n = Math.round(+o.wings), stack = (w) => w.role === 'upper' || w.role === 'lower', have = M.wings.filter((w) => w.role !== 'htail').length;
  if (n >= 1 && n <= 3 && n !== have) {                                 // nº de alas (sin contar la cola)
    if (n < have) {
      const off = (w) => Math.abs(w.z - (M.body ? M.body.zc : w.z)), stacked = n === 1 && M.wings.some(stack), all = M.wings.filter((w) => w.role !== 'htail');
      const keep = all.sort((a, b) => (stacked ? off(a) - off(b) : (b.role === 'main') - (a.role === 'main')) || b.area - a.area).slice(0, n);      // de un biplano se queda la que toca el cuerpo
      if (!keep.some((w) => w.role === 'main')) keep[0].role = 'main'; M.wings.sort((a, b) => (b.role === 'main' && keep.includes(b)) - (a.role === 'main' && keep.includes(a))); M.wings = M.wings.filter((w) => w.role === 'htail' || keep.includes(w));
    }
    else { notes.push('wings_added'); M.wings = M.wings.filter((w) => !['canard', 'tandem'].includes(w.role)); }        // las que faltan van apiladas y las dibuja el taller
    const up = M.wings.filter(stack).length, H = roleW(M, 'htail');
    M.layout = n === 3 ? 'triplane' : n === 2 ? (up || n > have ? 'biplane' : M.layout) : H ? 'conventional' : 'tailless';
    if (n === 1 && !H) M.tail = 'none';
  }
  return M;
}

// ------------------------------------------------------------------ medida → diseño
export function toDesign(M0, o = {}, ctx = {}) {
  if (!M0 || !M0.wings || !M0.wings.length) throw new Error('noplane');
  const notes = [], M = corrected(M0, o, notes), span = clamp(R(+o.span || 1000), SPAN_MIN, SPAN_MAX), k = span / 1000, mm = (v) => R(v * k), w = M.wings[0], b = M.body, H = roleW(M, 'htail'); let fin = M.fins[0];
  const asked = ENGINES.includes(o.engine) ? o.engine : null; let eng = asked || M.engine || 'nose';
  const T = baseType(M, eng), d = SZ.makeDesign(T.id, span, {}, ctx);
  if (T.kind === 'flying_wing') { flyingWing(d, M, k, eng, ctx); return finish(d, M, T, notes, { dx: d.wing.x - w.x * k, dz: d.wing.z - w.z * k }, o); }
  if (!asked && !(M.engineSure >= 0.9)) notes.push('engine');
  if (G.layoutOf(d) !== M.layout) S3.setLayout(d, T, M.layout);
  if (d.struts && d.struts.kind === 'wing') delete d.struts;             // la tornapunta no se mide: no se inventa

  // ---- cuerpo: ¿la cola va más allá? entonces la sujetan uno o dos tubos
  const plain = PLAIN.includes(M.layout), offered = G.TAIL_TYPES.includes(o.tail) ? o.tail : null;
  let tail = plain ? (M.tail === 'none' ? 'conventional' : M.tail) : 'none';
  if (offered && offered !== tail) { if (plain && offered !== 'none') { tail = offered; if (offered !== M.tail) notes.push('tail_changed'); } else notes.push('tail_no'); }
  if (fin && fin.y && tail !== M.tail && ['conventional', 't', 'cruciform'].includes(tail)) fin = { ...fin, y: 0, cant: 0 };      // de dos derivas a una: al centro
  const finY = fin && fin.y ? fin.y : 0, loose = !!(b && H && H.x > b.L * 1.04), split = ['inv_v', 'twin', 'h'].includes(tail);
  let kind = null; const two = (M.booms.length || (loose && (finY || tail === 'inv_v'))) && !['t', 'cruciform', 'v'].includes(tail);
  if (two || tail === 'inv_v') kind = 'twin_boom'; else if (loose) kind = split ? 'twin_boom' : 'pod_boom';
  if (kind && plain && d.fuselage.kind !== kind) S3.setFuselage(d, T, kind);
  const slim = !!(b && b.flat) && ['conventional', 'twin', 'none'].includes(tail) && ['nose', 'none'].includes(eng);      // cuerpo de plancha
  if (!kind && ['twin_boom', 'pod_boom', 'flying_boat'].includes(d.fuselage.kind)) S3.setFuselage(d, T, 'sport');
  if (!kind && slim !== (d.fuselage.kind === 'profile')) S3.setFuselage(d, T, slim ? 'profile' : 'sport');

  // ---- cola y motor: si el taller no sabe juntar esas partes, se cambia lo dudoso y se dice
  const fins = finY || (tail === 'none' && M.layout === 'canard' && !fin) ? 2 : 1;
  if (G.tailType(d) !== tail || (tail === 'none' && (d.tail.fins >= 2) !== (fins === 2))) S3.setTail(d, T, tail, fins);
  const fits = (e) => !S3.partWhy({ ...d, engines: { ...d.engines, layout: 'nose' } }, 'engines', e) && !(e === 'edf' && ['v', 'cruciform'].includes(tail));
  if (!fits(eng)) { notes.push('engine_no'); eng = ['nose', 'pusher', 'none'].find(fits) || 'none'; }
  if (d.engines.layout !== eng) S3.setEngines(d, T, eng);
  if (eng === 'edf' && d.fuselage.kind !== 'jet') { S3.setFuselage(d, T, 'jet'); S3.setEngines(d, T, eng); }
  const gear = GEARS.includes(o.gear) && !S3.partWhy(d, 'gear', o.gear) ? o.gear : 'none', seen = M.gear && M.gear.kind === gear ? M.gear : null;      // el tren no se inventa: lo elige la persona
  S3.setGear(d, T, gear); S3.setControls(d, { ...T, flaps: false, spoiler: false });

  // ---- las formas, medidas y a mano; peso, motor y equipo los calcula el taller
  const w2 = M.wings.filter((q) => ['upper', 'lower'].includes(q.role)).sort((p, q) => q.area - p.area), ahead = roleW(M, 'canard', 'tandem');
  const Hok = !!(H && d.htail.on), Vok = !!(fin && d.vtail.on), W2ok = !d.wing2 || !!(ahead || w2[0]) && (!d.wing3 || !!w2[1]);
  d.assist.auto = { ...d.assist.auto, wing: false, wing2: !W2ok, htail: d.htail.on && !Hok, vtail: d.vtail.on && !Vok, fuselage: !b, cg: false };
  if (d.vtail.on && !Vok) notes.push('fin'); if (d.htail.on && !Hok) notes.push('htail');
  const z0 = b ? b.zc : w.z;
  wingTo(d.wing, w, mm, z0); d.assist.form = S3.formIdOf({ ...d, assist: {} }, T); d.assist.span = span;
  if (w2[0] && d.wing2) { wingTo(d.wing2, w2[0], mm, z0); d.wing2.role = w2[0].role; }
  if (w2[1] && d.wing3) { wingTo(d.wing3, w2[1], mm, z0); d.wing3.role = w2[1].role === 'lower' ? 'lower' : w2[0].role === 'upper' && w2[1].z < w2[0].z ? 'middle' : 'upper'; }
  if (ahead && d.wing2) { wingTo(d.wing2, ahead, mm, z0); d.wing2.role = ahead.role; }
  if (Hok) {
    const v = tail === 'v' || tail === 'inv_v', wasV = Math.abs(H.dih) > 18;
    wingTo(d.htail, H, mm, z0, v || wasV ? 'v' : 'flat');
    if (v) { if (wasV) d.tail.vangle = R(clamp(Math.abs(H.dih), 10, 60)); d.htail.span = mm(H.span / Math.cos((wasV ? Math.abs(H.dih) : d.tail.vangle) * D2R)); d.htail.sweep = mm(H.sweep); }
    d.htail.elevator = { ...d.htail.elevator, on: true };
  }
  if (Vok) finTo(d, M, fin, tail, b, H, mm, z0);
  if (b) { const c = noScoops(b); if (c !== b) notes.push('scoops'); bodyTo(d, c, eng, k, z0); }
  if (d.fuselage.kind === 'twin_boom') d.fuselage.booms = { on: true, y: clamp(finY ? mm(finY) : M.booms[0] ? mm(M.booms[0].y) : H ? Math.floor(H.span / 2 * k) - 4 : mm(160), 24, span / 2 - 10), d: clamp(mm(M.booms[0] ? M.booms[0].d * 0.8 : 10), 6, 16) };
  if (seen) { d.gear.wheel_d = clamp(mm(seen.d), 20, 160); d.gear.track = clamp(+(2 * seen.y / 1000).toFixed(2), 0.08, 0.6); d.assist.auto.gear = false; }
  const pods = ['twin', 'quad', 'edf_pods'].includes(eng) && M.pods.length && (eng !== 'quad' || M.pods.length > 1) ? M.pods : [];

  // un ala sola que no toca el cuerpo no se sostiene (faltan los montantes que el archivo sí traía): se acerca hasta apoyarla
  if (b && !b.weak && !d.wing2) {
    const mid = w.x + 0.35 * w.cr, r = b.rows.reduce((p, q) => (Math.abs(q.x - mid) < Math.abs(p.x - mid) ? q : p)), th = 0.5 * Math.max(w.tc, 0.06) * w.cr, z = clamp(w.z, r.zb - 0.6 * th, r.zt + 0.6 * th);
    if (Math.abs(z - w.z) > 0.5 * th + 3) { d.wing.z = mm(z - z0); notes.push('wing_moved'); }
  }

  // ---- lo que calcula el taller, con las formas ya puestas
  const wk = clone(d); S3.derive(wk, T, ctx, { ...d.assist.auto, cuts: false }); SZ.fitStructure(d, wk, T, ctx);
  const own = { y: pods.map((p) => clamp(+(p.y / (w.span / 2)).toFixed(3), 0.08, 0.92)) };
  if (pods.length && eng !== 'edf_pods') Object.assign(own, { nac_d: clamp(mm(Math.max(...pods.map((p) => p.d))), 28, 160), nac_len: clamp(mm(pods[0].x1 - pods[0].x0) || 120, 40, 500) });
  if (pods.length) d.engines.y = own.y;
  // cola cambiada a mano (o deriva puesta por el taller): el estabilizador medido va donde toca en esa cola, a la altura de la deriva
  const seat = Hok && !finY && { t: 1, cruciform: 0.45, conventional: 0.12 }[tail], put = seat && (tail !== M.tail || (!Vok && tail !== 'conventional'));
  const calc = () => {
    for (const [p, v] of Object.entries(SZ.computeAuto(d, ctx).vals)) G.setPath(d, p, clone(v));
    if (put) { const h = d.htail, v = d.vtail, c = v.root_chord + (v.tip_chord - v.root_chord) * seat; h.z = R(v.z + v.height * seat); h.x = R(v.x + v.sweep * seat + c / 2 - h.root_chord / 2); }
    if (pods.length) Object.assign(d.engines, own); if (seen) d.gear.wheel_d = clamp(mm(seen.d), 20, 160);
    if (topes(d)) notes.push('size_max');
  };
  calc(); if (pods.length) d.assist.auto.power = false;
  if (S3.fitSpars(d, ctx)) calc();
  if (d.struts) S3.fitStruts(d, ctx);
  if (b && eng === 'edf') roomForFan(d, ctx);
  S3.fitControls(d, ctx);
  return finish(d, M, T, notes, { dx: 0, dz: -z0 * k }, o);
}
/* la turbina va dentro del cuerpo: si por medida le falta un poco de sitio, se ensancha sólo ese tramo (si falta mucho, el taller lo avisa) */
function roomForFan(d, ctx) {
  const E = edfData(d, ctx.getAf), f = d.fuselage; if (!E || !f.sections) return;
  const need = E.D / 2 + 11, L = f.length; let grow = 1; for (let x = E.x - 6; x <= E.x + E.len + 6; x += 8) { const D = G.fuseDims(d, clamp(x, 0, L)); grow = Math.max(grow, need / Math.max(1, D.a), need / Math.max(1, ((D.zt ?? D.b) - (D.zb ?? -D.b)) / 2)); }
  if (grow > 1.001 && grow < 1.3) for (const s of f.sections) if (s.x > (E.x - 0.08 * L) / L && s.x < (E.x + E.len + 0.08 * L) / L) { s.w = +Math.min(1.5, s.w * grow).toFixed(4); s.top = +Math.min(1.2, s.top * grow).toFixed(4); s.bot = +Math.min(1.2, s.bot * grow).toFixed(4); }
}
/* lo que admite el servidor (mech3d/aircraft.py): lo que pase de ahí se recorta aquí, a la vista, y no luego al fabricar */
const TOPES = { wing: { root_chord: [20, 1000], tip_chord: [10, 1000], z: [-500, 500] }, wing2: { span: [100, 5000], root_chord: [20, 1000], tip_chord: [10, 1000], z: [-800, 800] }, htail: { span: [50, 3000], root_chord: [15, 800], tip_chord: [10, 800], z: [-500, 500], sweep: [-300, 1000] }, vtail: { height: [20, 1500], root_chord: [15, 800], tip_chord: [10, 800], z: [-500, 500], sweep: [-300, 1000] }, fuselage: { length: [100, 4000], width: [10, 600], height: [10, 600] } };
function topes(d) {
  let cut = false; for (const k of ['wing', 'wing2', 'wing3', 'htail', 'vtail', 'fuselage']) { const o = d[k]; if (!o || o.on === false) continue; for (const [f, [lo, hi]] of Object.entries(TOPES[k === 'wing3' ? 'wing2' : k])) if (Number.isFinite(o[f]) && (o[f] < lo || o[f] > hi)) { o[f] = clamp(o[f], lo, hi); cut = true; } }
  if (d.mass && d.mass.target_g > 50000) { d.mass.target_g = 50000; cut = true; }      // varias alas enormes: un enlace no admite un peso mayor
  return cut;
}
/* nombre neutro, limpieza (la misma por la que pasa un enlace ajeno) y qué partes se pueden elegir en este avión */
function finish(d, M, T, notes, frame, o) {
  d.name = NAME[o.lang === 'en' ? 'en' : 'es'];
  if (M.wings[0].tc < 0.03) notes.push('thin');
  if (M.body && M.body.weak || !M.body && T.kind !== 'flying_wing') notes.push('body');
  const design = G.fillDefaults(cleanDesign(d)), fw = G.isFW(design), can = { engine: fw ? ['pusher', 'none'] : [], gear: fw ? ['none'] : [], tail: [] };
  if (!fw) {
    const free = { ...design, engines: { ...design.engines, layout: 'nose' } };
    can.engine = ENGINES.filter((e) => e === design.engines.layout || !S3.partWhy(free, 'engines', e) && !(e === 'edf' && ['v', 'cruciform'].includes(G.tailType(design))));
    can.gear = GEARS.filter((g) => !S3.partWhy(design, 'gear', g)); if (PLAIN.includes(M.layout)) can.tail = G.TAIL_TYPES.filter((t) => t !== 'none');
  }
  return { design, type: T.id, notes: [...new Set(notes)], frame, can };
}

// ------------------------------------------------------------------ superficies
function wingTo(s, q, mm, z0, tail = '') {
  const foil = foilOf(q.tc, q.cam), v = tail === 'v'; if (foil) s.airfoil = tail ? (Math.abs(q.cam) < 0.01 ? 'naca:0009' : s.airfoil) : foil;
  Object.assign(s, { span: mm(q.span), root_chord: Math.max(20, mm(q.cr)), tip_chord: Math.max(12, mm(q.ct)), sweep: mm(q.sweep), x: mm(q.x), z: mm(q.z - z0), dihedral: v || Math.abs(q.dih) < 0.6 ? 0 : R(q.dih, 0.5), shape: 'trap', tip: q.tip });
  s.incidence = Math.abs(q.inc) > 0.7 ? clamp(R(q.inc, 0.5), -5, 6) : 0;
  if (!tail) s.twist = Math.abs(q.twist) > 0.6 ? clamp(R(q.twist, 0.5), -5, 2) : 0;
  delete s.panels;
  if (q.shape === 'elliptic') Object.assign(s, { shape: 'elliptic', tip: 'square', ell_ref: clamp(R(q.er, 0.01), 0, 1), sweep: mm(q.sw), tip_chord: Math.max(12, R(0.22 * s.root_chord)) });
  if (q.shape === 'panels' && q.nodes && q.nodes.length > 2) {
    const N = q.nodes, dih = (i) => (v ? 0 : R(Math.atan2(N[i + 1].z - N[i].z, N[i + 1].y - N[i].y) / D2R, 0.5));
    Object.assign(s, { shape: 'panels', dihedral: dih(0), panels: N.slice(1, -1).map((n, i) => ({ y: mm(n.y), chord: Math.max(12, mm(n.c)), x: mm(n.x - N[0].x), dihedral: dih(i + 1) })) });
  }
}
function finTo(d, M, f, tail, b, H, mm, z0) {
  const v = d.vtail, mid = f.x + 0.55 * f.cr, near = b ? b.rows.reduce((p, q) => (Math.abs(q.x - mid) < Math.abs(p.x - mid) ? q : p)) : null;
  // se hunde en el cuerpo lo justo para agarrar
  const sink = near && !f.y && f.z - near.zt < 0.25 * f.h && f.z > near.zb ? Math.max(4, f.z - near.zt + Math.min(0.35 * (near.zt - near.zb), 14)) : Math.min(6, 0.05 * f.h), top = tail === 't' && M.tail === 't' && H ? H.z : f.z + f.h;
  Object.assign(v, { height: mm(top - f.z + sink), root_chord: Math.max(15, mm(f.cr + (f.cr - f.ct) * sink / f.h)), tip_chord: Math.max(12, mm(f.ct)), sweep: mm(f.sweep * (1 + sink / f.h)), x: mm(f.x - f.sweep * sink / f.h), z: mm(f.z - sink - z0) });
  d.tail.ventral = 0;
  if (f.y) { d.tail.fin_y = mm(f.y); d.tail.cant = R(clamp(f.cant, -20, 45)); }
  if (tail === 'h' && H) { d.tail.ventral = M.tail === 'h' || M.tail === 'twin' ? clamp(R((H.z - f.z) / f.h, 0.01), 0, 0.5) : 0.25; v.height = mm(f.h); v.z = mm(H.z - z0); if (!f.y) d.tail.fin_y = mm(H.span / 2); }
  if (tail === 'twin' && !f.y && H) d.tail.fin_y = mm(H.span / 2);
}

// ------------------------------------------------------------------ cuerpo por secciones (las que lee BodyFus)
/* tomas de aire a los lados: el cuerpo se ensancha de golpe y vuelve a afinarse. Hechas cuerpo salen como una campana: se sigue la línea que traía, y se dice */
function noScoops(b) {
  const R = b.rows, n = R.length; let out = b;
  for (let i = 3; i < n - 3; i++) {
    const A = R[i - 1], j0 = [i, i + 1].find((j) => R[j].a > 1.5 * A.a && R[j].a - A.a > 9); if (j0 === undefined || A.x < 0.12 * b.L || A.x > 0.7 * b.L || A.a < 0.15 * b.H) continue;
    let j = j0; while (j < n - 1 && R[j].a > 1.3 * A.a && R[j].x - A.x < 0.42 * b.L) j++; if (R[j].a > 1.3 * A.a || j - i < 3) continue;
    const Z = R[j], top = Math.min(A.zt, Z.zt), rows = R.map((r, q) => { if (q < i || q >= j) return r; const u = (r.x - A.x) / (Z.x - A.x), mix = (key) => A[key] + (Z[key] - A[key]) * u, zt = r.zt < top ? mix('zt') : r.zt, zb = r.zb > Math.max(A.zb, Z.zb) ? mix('zb') : r.zb; return { ...r, a: mix('a'), zt, zb, zm: mix('zm'), nt: mix('nt'), nb: mix('nb') }; });
    out = { ...b, rows, W: 2 * Math.max(...rows.map((r) => r.a)) }; break;
  }
  return out;
}
function bodyTo(d, b, eng, k, z0) {
  const f = d.fuselage, L = b.L, W = b.W, Hh = b.H, mm = (v) => R(v * k), slim = f.kind === 'profile', row = rowOf(f.kind), nose = eng === 'nose' ? null : row.nose;
  Object.assign(f, { length: Math.max(100, mm(L)), width: slim ? clamp(mm(W), 10, 14) : Math.max(26, mm(W)), height: Math.max(26, mm(Hh)), canopy: { on: false, kind: (f.canopy && f.canopy.kind) || 'bubble' }, cowl: { kind: 'none' } });
  // (menos de 26 mm no deja sitio dentro de una caja de foamboard)
  // con el morro cerrado el taller lo afila solo: se descuenta para no afilarlo dos veces
  const q = (u) => { if (!nose) return 1; const t = clamp(u / nose.close, 0, 1); return Math.max(0.08, Math.max(0, 1 - (1 - t) ** 2) ** nose.e); }, zn = nose ? nose.z * Hh : 0;
  const tip = nose && b.rows.map((r) => ({ ...r, s: q(r.x / L) })).find((r) => r.s >= 0.3);
  const all = [{ ...b.rows[0], x: 0 }, ...b.rows, { ...b.rows[b.rows.length - 1], x: L }].map((r) => {
    const u = r.x / L, s = q(u), zm = r.zm - z0;
    if (s < 0.3 && tip) r = { ...r, a: tip.a * s / tip.s, zt: r.zm + (tip.zt - tip.zm) * s / tip.s, zb: r.zm - (tip.zm - tip.zb) * s / tip.s };      // en la misma punta dividir se dispara y salía un aro: sigue la curva del taller desde la primera fila buena
    return { x: u, w: clamp(2 * r.a / W / s, 0.03, 1.5), top: clamp((r.zt - r.zm) / Hh / s, 0, 1.2), bot: clamp((r.zm - r.zb) / Hh / s, 0, 1.2), nt: clamp(r.nt, 1.3, 8), nb: clamp(r.nb, 1.3, 8), zc: clamp((zn + (zm - zn) / s) / Hh, -1, 1) };
  });
  // las filas que hacen falta y no más: se añade siempre la que peor sale
  const pick = [0, all.length - 1], err = (a, c, e) => { const t = (e.x - a.x) / (c.x - a.x || 1); return Math.max(...['w', 'top', 'bot', 'zc'].map((key) => Math.abs(e[key] - a[key] - (c[key] - a[key]) * t))) + 0.01 * Math.abs(e.nt - a.nt - (c.nt - a.nt) * t); };
  while (pick.length < 18) {
    let m = 0, at = -1;
    for (let i = 1; i < pick.length; i++) for (let j = pick[i - 1] + 1; j < pick[i]; j++) { const a = all[pick[i - 1]], c = all[pick[i]]; if (all[j].x - a.x < 0.012 || c.x - all[j].x < 0.012) continue; const e = err(a, c, all[j]); if (e > m) { m = e; at = j; } }
    if (m < 0.012) break;
    pick.push(at); pick.sort((a, c) => a - c);
  }
  f.sections = pick.map((i) => Object.fromEntries(Object.entries(all[i]).map(([key, v]) => [key, +v.toFixed(4)])));
  f.nose = mm(0.2 * L); f.hatch = { ...f.hatch, on: !slim, x0: mm(0.1 * L), len: clamp(mm(0.18 * L), 15, 140), side: 'top' };
}

// ------------------------------------------------------------------ ala volante: su propia plantilla. La torsión (twist_auto) y la cápsula las pone el taller: de ellas depende que vuele equilibrada
function flyingWing(d, M, k, eng, ctx) {
  const w = M.wings[0], mm = (v) => R(v * k), W = d.wing, f = M.fins[0], N = w.nodes;
  Object.assign(W, { span: mm(w.span), root_chord: Math.max(20, mm(w.cr)), tip_chord: Math.max(12, mm(w.ct)), sweep: mm(w.sweep), dihedral: Math.abs(w.dih) < 0.6 ? 0 : clamp(R(w.dih, 0.5), -15, 20), kink: { ...W.kink, on: false } });
  if (w.shape === 'panels' && N && N.length > 2) {                      // el taller admite un quiebro: el que menos se aparta de los medidos
    const Z = N[N.length - 1], on = (a, c, y) => { const t = (y - a.y) / (c.y - a.y || 1); return [a.x + (c.x - a.x) * t, a.c + (c.c - a.c) * t]; }, off = (q) => N.reduce((e, n) => { const [x, c] = n.y <= q.y ? on(N[0], q, n.y) : on(q, Z, n.y); return Math.max(e, Math.abs(x - n.x), Math.abs(x + c - n.x - n.c)); }, 0), q = N.slice(1, -1).reduce((m, n) => (off(n) < off(m) ? n : m));
    W.kink = { on: true, y: mm(q.y), chord: mm(q.c), sweep: mm(q.x - N[0].x) };
  }
  if (f && f.y > 0.8 * w.span / 2) Object.assign(d.winglets, { on: true, height: mm(f.h), root_chord: mm(f.cr), tip_chord: Math.max(10, mm(f.ct)), sweep: mm(f.sweep) }); else d.winglets.on = false;
  void eng; d.assist.auto = { ...d.assist.auto, wing: false, vtail: false }; d.assist.span = W.span;
  for (const [p, v] of Object.entries(SZ.computeAuto(d, ctx).vals)) G.setPath(d, p, clone(v));
}

// ------------------------------------------------------------------ comparar: las tres siluetas
/* sombra de un montón de triángulos por un eje: mapa de bits */
export function shadow(P, U, V, box, n = 220) {
  const s = Math.max(box.hi[U] - box.lo[U], box.hi[V] - box.lo[V]) / n || 1, W = Math.ceil((box.hi[U] - box.lo[U]) / s) + 2, H = Math.ceil((box.hi[V] - box.lo[V]) / s) + 2, M = new Uint8Array(W * H);
  for (let q = 0; q < P.length; q += 9) {
    const x = [0, 3, 6].map((i) => (P[q + i + U] - box.lo[U]) / s + 0.5), y = [0, 3, 6].map((i) => (P[q + i + V] - box.lo[V]) / s + 0.5), y0 = Math.max(0, Math.floor(Math.min(...y))), y1 = Math.min(H - 1, Math.floor(Math.max(...y)));
    for (let r = y0; r <= y1; r++) {
      let a = Infinity, b = -Infinity;
      for (let e = 0; e < 3; e++) {
        const j = (e + 1) % 3; let ya = y[e], yb = y[j], xa = x[e], xb = x[j]; if (ya > yb) { [ya, yb, xa, xb] = [yb, ya, xb, xa]; } if (yb < r || ya > r + 1) continue;
        for (const c of [Math.max(ya, r), Math.min(yb, r + 1)]) { const X = yb - ya > 1e-9 ? xa + (xb - xa) * (c - ya) / (yb - ya) : xa; a = Math.min(a, X); b = Math.max(b, X); }
        if (yb - ya <= 1e-9) { a = Math.min(a, xa, xb); b = Math.max(b, xa, xb); }
      }
      for (let i = Math.max(0, Math.floor(a)); i <= Math.min(W - 1, Math.floor(b)); i++) M[r * W + i] = 1;
    }
  }
  return M;
}
const iou = (A, C) => { let i = 0, u = 0; for (let k = 0; k < A.length; k++) { i += A[k] & C[k]; u += A[k] | C[k]; } return u ? i / u : 0; };
/* parecido de 0 a 1 [arriba, lado, frente]. A y B en los mismos ejes y mm */
export function likeness(A, B) {
  const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (const P of [A, B]) for (let i = 0; i < P.length; i++) { const j = i % 3; if (P[i] < lo[j]) lo[j] = P[i]; if (P[i] > hi[j]) hi[j] = P[i]; }
  const box = { lo, hi }; return [[0, 1], [0, 2], [1, 2]].map(([u, v]) => iou(shadow(A, u, v, box), shadow(B, u, v, box)));
}
export function soup(design, getAf) {
  const P = G.buildPreview(design, getAf); let n = 0; for (const p of P.pieces) n += p.mesh.i.length;
  const out = new Float32Array(3 * n); let k = 0; for (const { mesh: { v, i: I } } of P.pieces) for (let t = 0; t < I.length; t += 3) {
    const at = k; for (let e = 0; e < 3; e++) { const i = 3 * I[t + e]; out[k++] = v[i]; out[k++] = v[i + 1]; out[k++] = v[i + 2]; }
    for (let e = at; e < at + 9; e++) if (!Number.isFinite(out[e])) { k = at; break; }      // un triángulo roto no estropea la comparación
  }
  return k === out.length ? out : out.slice(0, k);
}
/* el modelo importado, llevado a los ejes y mm del avión (frame = lo que devuelve toDesign). pos: triángulos o puntos sueltos, en los ejes del archivo */
export function place(pos, M, span, frame = { dx: 0, dz: 0 }) {
  const k = M.k * span / 1000, ox = (M.x0 || 0) * span / 1000, [a, b, c] = M.R, P = new Float32Array(pos.length);
  for (let q = 0; q < pos.length; q += 3) {
    const x = pos[q] - M.c[0], y = pos[q + 1] - M.c[1], z = pos[q + 2] - M.c[2];
    P[q] = (a[0] * x + a[1] * y + a[2] * z) * k + frame.dx - ox; P[q + 1] = (b[0] * x + b[1] * y + b[2] * z) * k; P[q + 2] = (c[0] * x + c[1] * y + c[2] * z) * k + frame.dz;
  }
  return P;
}
