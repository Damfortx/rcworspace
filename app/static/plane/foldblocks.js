// Taller de aviones RC — armar POR PARTES (pedido del usuario, 22 dic): un ala con su larguero y sus costillas, el fuselaje, una rueda…
// y luego juntar las partes ya hechas en otras más grandes. Matemática pura, sin DOM (prueba: docs/avion/tests/test_foldblocks.mjs).
// Cada parte se convierte en un «avión pequeño» con el mismo contrato que /foam/fold (foam_fold_spec.md §2), con sus pasos partidos en
// pasitos de una pieza cada uno, así que foldlab.js lo enseña con lo que ya sabe hacer.
import * as G from './foldgeo.js?v=1';

const FUSE = /^(?:primer|segundo) lateral|lateral del fuselaje|^cuadernas|^piso|^placa del tren por dentro|^quilla|^techo|^tapas|^tabla del fuselaje|^bancada|^tubo de escape/i;
const JOIN = /une las dos mitades|en su sitio/i;
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const list = (L) => (L.length < 2 ? L.join('') : `${L.slice(0, -1).join(', ')} y ${L[L.length - 1]}`);
const plain = (n) => String(n || '').split(' · ')[0].replace(/\s*\(\d+ capas\)/, '');                 // «Rueda (3 capas)» → «Rueda»: aquí las capas se cuentan una a una
const noSide = (n) => n.replace(/\s+\(?(?:derech|izquierd)[oa]\)?(?=$|[\s:,])/g, '').replace(/\s*\(espejo\)/, '');
const idle = (s) => !(s.copies || []).length && !(s.moves || []).length && !(s.folds || []).length && !(s.joints || []).length;
const ICON = (n) => (/^ala|^canard/i.test(n) ? 'ala' : /fuselaje/i.test(n) ? 'fuselaje' : /rueda|tren|flotador/i.test(n) ? 'tren' : /montante/i.test(n) ? 'varilla' : /avión/i.test(n) ? 'avion' : 'partes');
const sorted = (data) => (data.steps || []).slice().sort((a, b) => a.n - b.n);
function infoOf(data) { const m = new Map(); for (const p of data.parts || []) for (const c of p.copies || []) m.set(c.id, { p, c, aux: !!p.aux || p.group === 'template' }); return m; }
// el nombre que lleva la copia en el plano (name lo manda el servidor; así la página, el plano y la guía dicen lo mismo)
export const copyName = (p, c) => c.name || (c.side === 'L' && p.name_mirror) || p.name;

// ------------------------------------------------------------------ qué partes hay
export function blocks(data) {
  const steps = sorted(data), info = infoOf(data), out = [];
  const J = (data.joints || []).filter((j) => j.a && j.b && info.has(j.a.copy) && info.has(j.b.copy)), used = new Set(), add = (b) => { out.push(b); b.copies.forEach((c) => used.add(c)); return b; };
  // alas: cada mitad por su lado; luego, juntas. El lado es el del avión (alguna pieza lleva impreso el otro: lo dice copies[].place)
  const wings = [...new Set(steps.filter((s) => s.title.includes(':')).map((s) => s.title.split(':')[0]))], whole = new Map();
  for (const w of wings) {
    const mine = steps.filter((s) => s.title.startsWith(w + ':')), half = {};
    for (const s of mine) if (!JOIN.test(s.title)) for (const id of s.copies || []) { const sd = info.get(id).c.side || 'R'; (half[sd] = half[sd] || []).push(id); }
    const L = ['R', 'L'].filter((k) => half[k] && half[k].length).map((k) => add({ id: `${w}|${k}`, kind: 'half', name: `${w} del lado ${k === 'R' ? 'derecho' : 'izquierdo'}`, level: 1, copies: half[k], pre: [], wing: w }));
    const js = mine.find((s) => /une las dos mitades/i.test(s.title));
    if (L.length === 2 && js) { const b = add({ id: `${w}|LR`, kind: 'whole', name: `${w} complet${/^canard/i.test(w) ? 'o' : 'a'}`, level: 2, copies: (js.copies || []).filter((c) => !used.has(c)), pre: L.flatMap((x) => x.copies), from: L.map((x) => x.id), step: js, wing: w }); whole.set(w, b); }
  }
  // fuselaje. Si el ala va por una ranura cerrada, los laterales se enhebran por su punta: el fuselaje se arma alrededor del ala ya hecha
  const fu = steps.filter((s) => FUSE.test(s.title)).flatMap((s) => s.copies || []).filter((c) => !used.has(c)), th = steps.map((s) => /nh[eé]bra\S* el lateral por la punta de(?:l| la) (.+?) hasta/i.exec(s.text || '')).find(Boolean);
  const thru = th && ([...whole].find(([w]) => w.toLowerCase() === th[1].toLowerCase()) || [])[1];
  const bodies = ['R', 'L'].map((k) => fu.filter((c) => info.get(c).c.body === k)).filter((L) => L.length);      // dos cuerpos iguales: se hace uno y luego se repite
  if (fu.length > 1) add({ id: 'fuselaje', kind: 'fuse', name: bodies.length > 1 ? 'Los dos cuerpos' : 'Fuselaje', ...(bodies.length > 1 ? { comps: bodies, twins: true } : {}), level: thru ? 2 : 1, copies: fu, pre: thru ? [...thru.pre, ...thru.copies] : [], ...(thru ? { from: [thru.id], around: true } : {}) });
  // lo demás que se pega entre sí antes de ir al avión (ruedas de capas, montantes de dos capas, carenado, góndolas, flotadores…)
  for (const s of steps) {
    if (s.title.includes(':') || FUSE.test(s.title)) continue;
    const ids = (s.copies || []).filter((c) => !used.has(c) && !info.get(c).aux), set = new Set(ids), par = new Map(ids.map((c) => [c, c])), root = (x) => { while (par.get(x) !== x) x = par.get(x); return x; };
    for (const j of J) if (set.has(j.a.copy) && set.has(j.b.copy)) par.set(root(j.a.copy), root(j.b.copy));
    const comp = new Map(); for (const c of ids) { const r = root(c); if (!comp.has(r)) comp.set(r, []); comp.get(r).push(c); }
    const L = [...comp.values()].filter((v) => v.length > 1); if (!L.length || /^(estabilizador|deriva|cola|escuadras)/i.test(s.title)) continue;
    const big = L.every((v) => v.length > 3) && L.length === 2, side = (v) => info.get(v[0]).c.side, one = new Set(L.flat().map((c) => info.get(c).p.id)).size === 1;
    if (big && side(L[0]) !== side(L[1]) && !info.get(L[0][0]).c.body) L.forEach((v) => add({ id: `${s.title}|${side(v)}`, kind: 'comp', comps: [v], name: `${s.title.replace(/s de los motores$/, '').replace(/^Largueros/, 'Larguero').replace(/^(\S+?)(es|s)$/, (m, a, z) => (z === 'es' && !/tr|dr/.test(a.slice(-2)) ? a : a + z.slice(0, -1)))} ${side(v) === 'L' ? 'izquierdo' : 'derecho'}`.replace(/^(Góndola|Rueda|Pata.*|Placa.*) (derech|izquierd)o$/, '$1 $2a'), level: 1, copies: v, pre: [] }));
    else add({ id: s.title, kind: 'comp', comps: L, name: one && !/^(rueda|montante|pata)/i.test(s.title) ? noSide(plain(info.get(L[0][0]).p.name)) : s.title, level: 1, copies: L.flat(), pre: [] });
  }
  // el avión: la base (fuselaje, o el ala en un ala volante) y todo lo que va llegando
  const tops = out.filter((b) => !out.some((x) => x.from && x.from.includes(b.id))), all = [...info.keys()], base = out.find((b) => b.id === 'fuselaje') || tops[0];
  if (base) out.push({ id: 'avion', kind: 'plane', name: 'Avión completo', level: 3, copies: all.filter((c) => !used.has(c)), pre: [...used], from: tops.map((b) => b.id), base: base.id });
  for (const b of out) { b.icon = ICON(b.name); b.all = b.level === 3 ? all : [...b.pre, ...b.copies]; b.pieces = b.kind === 'whole' || b.kind === 'plane' ? b.from.length : b.copies.filter((c) => !info.get(c).aux).length; b.steps = blockData(data, b, out, true).steps.length; }
  return out;
}
export const blockOf = (B, copy) => B.find((b) => b.kind !== 'whole' && b.kind !== 'plane' && b.copies.includes(copy)) || null;

// ------------------------------------------------------------------ por dónde entra una pieza sin atravesar lo que ya está puesto
export const inRing = (R, x, y) => { let c = false; for (let i = 0, j = R.length - 1; i < R.length; j = i++) if (R[i][1] > y !== R[j][1] > y && x < (R[j][0] - R[i][0]) * (y - R[i][1]) / (R[j][1] - R[i][1]) + R[i][0]) c = !c; return c; };
function solidOf(q, open) {                                            // caras de una copia en su sitio: matriz inversa para preguntar «¿este punto está dentro?», y puntos de muestra
  const bp = G.buildPart(q.p), k = open ? 'open' : 'shut'; if (q[k]) return q[k];
  const ms = G.facetMatrices(bp, open ? 0 : 1), F = [], P = [];
  q.p.facets.forEach((f, i) => {
    const M = G.mul(q.c.M, ms[i]), H = f.holes || [], n = f.outline.length, c = f.outline.reduce((a, p) => [a[0] + p[0] / n, a[1] + p[1] / n], [0, 0]), w = (f.w[0] + f.w[1]) / 2;
    if (f.w[1] - f.w[0] > 2.9) F.push({ m: G.inv(M), f });
    const step = Math.max(1, Math.floor(n / 10)); for (const p of [c, ...f.outline.filter((_, j) => j % step === 0).flatMap((p) => [0.45, 0.85].map((e) => [c[0] + (p[0] - c[0]) * e, c[1] + (p[1] - c[1]) * e]))]) if (inRing(f.outline, p[0], p[1]) && !H.some((h) => inRing(h, p[0], p[1]))) P.push(G.apply(M, [p[0], p[1], w]));
  });
  return (q[k] = { F, P });
}
const inside = (F, p) => F.some(({ m, f }) => { const q = G.apply(m, p); return q[2] > f.w[0] + 1.2 && q[2] < f.w[1] - 1.2 && inRing(f.outline, q[0], q[1]) && !(f.holes || []).some((h) => inRing(h, q[0], q[1])); });
/* parte (0..1) de los puntos de «ids» que tropiezan al venir por «d» con lo ya puesto. open(id) = ¿esa lámina sigue abierta? */
export function bump(info, ids, here, d, open = () => false) {
  const P = ids.flatMap((c) => solidOf(info.get(c), open(c)).P), F = [...here].flatMap((c) => solidOf(info.get(c), open(c)).F), keep = P.length > 260 ? P.filter((_, i) => i % Math.ceil(P.length / 260) === 0) : P;
  const free = keep.filter((p) => !inside(F, p)); if (!free.length) return 0; let worst = 0;
  for (const k of [3, 5, 7, 9, 12, 18, 30, 50, 85, 120]) worst = Math.max(worst, free.filter((p) => inside(F, [p[0] + d[0] * k, p[1] + d[1] * k, p[2] + d[2] * k])).length / free.length);
  return worst;
}
const unit = (d) => { const n = Math.hypot(...d) || 1; return d.map((v) => v / n); };
const AXES = [[0, 0, 1], [0, 0, -1], [-1, 0, 0], [1, 0, 0], [0, 1, 0], [0, -1, 0]];
const LIMIT = 0.15;
function clearDir(info, ids, here, d, open, whole = false) {          // (en un conjunto grande, pocos puntos bastan: un ala entera sólo cruza el fuselaje por el centro)
  d = unit(d); const lim = whole ? 0.02 : LIMIT; let best = d, bs = bump(info, ids, here, d, open); if (bs <= lim) return d;
  const m = [0, 1, 2].sort((i, j) => Math.abs(d[j]) - Math.abs(d[i]))[0], back = [0, 1, 2].map((i) => (i === m ? -Math.sign(d[m]) : 0));      // (lo primero, justo del otro lado)
  for (const a of [back, ...AXES]) { const s = bump(info, ids, here, a, open); if (s < (whole ? bs * 0.5 : bs - 0.1)) { bs = s; best = a; } }
  return best;
}
const FROM = (d) => { const [x, y, z] = unit(d); return Math.abs(z) > 0.6 ? (z > 0 ? 'por arriba' : 'por abajo') : Math.abs(y) > Math.abs(x) ? 'por el costado' : x < 0 ? 'por delante' : 'por detrás'; };

// lo que se compra y va dentro de una parte (varilla de un montante, alambre del tren): de qué pieza es
function ownerOf(e, info, steps) {
  if (e.with) return e.with; if (e.group !== 'rod' || !e.mesh) return null; const s = steps.find((q) => q.n === e.step), L = ((s && s.copies) || []).filter((c) => info.has(c) && !info.get(c).aux); let best = null, bs = -1e9; const v = e.mesh.v;
  for (const id of L) { const q = info.get(id), b = q.box || (q.box = G.poseBox(q.p, q.c.M, G.facetMatrices(q.p, 1))); let far = 0; for (let i = 0; i < v.length; i += 3) { const o = [0, 1, 2].reduce((a, k) => a + Math.max(0, b[k] - v[i + k], v[i + k] - b[k + 3]), 0); far += o; } const sc = -far; if (sc > bs) { bs = sc; best = id; } }
  return best;
}

// ------------------------------------------------------------------ textos cortos de cada pasito
const FEM = (n) => /(a|as|ción|llave|base)$/i.test(n.split(/[\s:,(]/)[0]) && !/^(parabrisas|apoyacabezas|portab)/i.test(n);
const VERB = { encaje: 'Encája', cinta: 'Sujéta', brocheta: 'Ensárta' };
function verb(J, n, f = true) { const k = [...new Set(J.map((j) => j.kind))], v = (k.length === 1 && VERB[k[0]]) || 'Péga', pl = `l${f ? 'a' : 'o'}${n > 1 ? 's' : ''}`; return `${v}${pl}${v === 'Sujéta' ? ' con cinta' : ''}`; }
const letters = (J) => { const L = [...new Set(J.map((j) => j.letter).filter(Boolean))]; return !L.length ? 'en su sitio' : L.length > 5 ? 'donde coinciden las letras' : L.length > 1 ? `donde coinciden las letras ${list(L)}` : `donde coincide la letra ${L[0]}`; };
// cómo se pone en el avión una parte ya armada (el paso del servidor cuenta también cómo se arma: eso ya está hecho)
const PUT = [[/^carenado/i, 'Sujétalo con cinta: tiene que poder quitarse.'], [/^ruedas/i, 'Mete un tubito en el centro de cada rueda y pásala por la punta del alambre, con un prisionero a cada lado.'],
  [/^montantes de los flotadores/i, 'Pega cada uno bien vertical: luego el flotador sube y encaja en él.'], [/^montantes/i, 'Mete los extremos de las varillas en sus agujeros.'], [/^cápsula/i, 'Sujétala con cinta.']];

// ------------------------------------------------------------------ una parte como si fuera un avión pequeño
/* Devuelve el contrato de /foam/fold con pasitos de una pieza. Campos de más: pre (copias que ya vienen hechas), context (las que sólo acompañan, en
   tenue), steps[].src (paso del servidor), steps[].focus (lo único que se mira en ese pasito) y steps[].quiet (sin letras: ya se pegó igual antes). */
export function blockData(data, b, B, fast = false) {
  const steps = sorted(data), info = infoOf(data), idx = new Map(steps.map((s, i) => [s.n, i]));
  const own = new Set(b.copies), set = new Set([...b.pre, ...b.copies]), J = (data.joints || []).filter((j) => j.a && j.b && set.has(j.a.copy) && set.has(j.b.copy));
  const link = new Map(); for (const j of J) if (j.a.copy !== j.b.copy) for (const [x, y] of [[j.a.copy, j.b.copy], [j.b.copy, j.a.copy]]) { if (!link.has(x)) link.set(x, new Set()); link.get(x).add(y); }
  const sub = b.kind === 'plane' ? b.from.map((id) => B.find((x) => x.id === id)) : [], subOf = new Map(), whole = (x) => [...x.pre, ...x.copies], come = new Set(); sub.forEach((x) => whole(x).forEach((c) => subOf.set(c, x)));
  const halves = b.kind === 'whole' ? b.from.map((id) => B.find((x) => x.id === id)) : []; halves.forEach((x) => x.copies.forEach((c) => subOf.set(c, x))); if (b.around) b.pre.forEach((c) => subOf.set(c, b));
  // uniones de aquí: las que no quedaron ya hechas dentro de una de las partes que llegan
  const joints = J.filter((j) => { const x = subOf.get(j.a.copy); return !(x && x === subOf.get(j.b.copy)); });
  const micro = [], here = new Set(), at = new Map(), dirs = new Map(), shut = new Set(), wrapped = new Set(b.pre), late = new Set();
  for (const s of steps) for (const id of s.folds || []) for (const c of (data.parts.find((p) => p.id === id) || { copies: [] }).copies) if (own.has(c.id) && !(s.copies || []).includes(c.id)) late.add(c.id);
  const open = (c) => late.has(c) && !shut.has(c), partSteps = (p, sd, bd) => p.copies.filter((c) => c.side === sd && c.body === bd).length, laid = new Map();
  const nameOf = (id) => plain(copyName(info.get(id).p, info.get(id).c)), fuse = B.some((x) => x.kind === 'fuse');
  const push = (m) => {
    m.n = micro.length + 1; m.copies = m.copies || []; m.folds = m.folds || []; m.joints = []; const d0 = m.dir || [0, 0, 1];
    if (!fast) {                                                        // cambió el orden, así que la entrada se comprueba otra vez
      if (m.moves) { for (const v of m.moves) v.dir = clearDir(info, v.copies, here, v.dir, open, true); m.dir = m.moves[0].dir; }
      else if (m.copies.length && !here.size) for (const c of m.copies) dirs.set(c, [0, 0, 1]);      // (lo primero se posa en la mesa)
      else if (m.copies.length) for (const c of m.copies) { const q = info.get(c), s = q.c.dir || (q.c.side === 'L' ? [d0[0], -d0[1], d0[2]] : d0); dirs.set(c, clearDir(info, [c], here, s, open)); }
      if (m.copies.length) m.dir = dirs.get(m.copies[0]);
    }
    micro.push(m); m.copies.forEach((c) => here.add(c)); (m.moves || []).forEach((v) => v.copies.forEach((c) => here.add(c))); for (const id of m.folds) for (const c of here) if (info.get(c).p.id === id) shut.add(c);
    return m;
  };
  // un taco que sólo toca la cara de arriba, si ésta llega más tarde: se pega en la mesa a esa cara suelta y viaja con ella
  const rides = new Map(), looseTop = (id) => { if (b.kind !== 'half' || !/^taco/i.test(info.get(id).p.name)) return null; for (const j of J) for (const [x, y] of [[j.a, j.b], [j.b, j.a]]) if (x.copy === id && own.has(y.copy) && !here.has(y.copy) && info.get(y.copy).p.group === 'wing') return [y.copy, y.facet]; return null; };
  const jointsOf = (ids) => joints.filter((j) => (ids.includes(j.a.copy) && here.has(j.b.copy)) || (ids.includes(j.b.copy) && here.has(j.a.copy)));
  // una parte ya armada llega entera
  const arrive = (x, s, dir, title) => {
    if (!x || come.has(x)) return; come.add(x); const hole = s && x.wing && /hueco de (abajo|arriba)/i.exec(s.text || ''); if (hole) dir = [0, 0, /abajo/i.test(hole[1]) ? -1 : 1]; const v = whole(x).filter((c) => set.has(c)), JJ = jointsOf(v), t0 = s ? s.title : '', put = x.wing ? (/^montantes/i.test(t0) ? `Bája${/^canard/i.test(x.name) ? 'lo' : 'la'} sobre los montantes: cada varilla entra en su agujero.` : null) : (PUT.find(([r]) => r.test(t0)) || [])[1], own_ = s && /en su sitio/i.test(s.title), one = /[aeo]s$/.test(x.name.split(' ')[0]) && !/^(apoyacabezas|parabrisas)/i.test(x.name) ? 's' : '', fem = FEM(x.name);
    const extra = s && /carenado va por encima/i.test(s.text || '') ? ' El carenado va por encima, pegado al alambre.' : s && /plantillas dan la distancia/i.test(s.text || '') ? ' Las plantillas dan la distancia entre las alas.' : '';
    const how = put ? put + extra : `${verb(JJ, one ? 2 : 1, fem)} ${letters(JJ)}.`, sides = b.level === 3 && Math.abs(dir[1]) > 0.05 && v.some((c) => info.get(c).c.side === 'L') && v.some((c) => info.get(c).c.side === 'R');
    push({ i: s ? steps.indexOf(s) : steps.length - 1, src: s && s.n, title: title || `${x.name}: en su sitio`, text: own_ ? s.text : `Trae «${x.name}», que ya tienes hech${fem ? 'a' : 'o'}${one}. ${how}`, dir,
      moves: sides ? [{ copies: v.filter((c) => info.get(c).c.side !== 'L'), dir }, { copies: v.filter((c) => info.get(c).c.side === 'L'), dir: [dir[0], -dir[1], dir[2]] }] : [{ copies: v, dir }] });      // (cada lado llega por su lado)
  };
  if (b.kind === 'whole') { come.add(halves[0]); halves[0].copies.forEach((c) => here.add(c)); }
  if (b.around) b.pre.forEach((c) => here.add(c));
  if (b.kind === 'plane') { const q = B.find((x) => x.id === b.base); come.add(q); whole(q).forEach((c) => here.add(c)); }

  const gone = (s, i, mine) => {                                       // ¿este paso sin piezas (servos, varillas del ala, equilibrio) toca en esta parte?
    if (!idle(s) || s.whole) return false; const w = s.title.includes(':') ? s.title.split(':')[0] : null;
    return w ? b.kind === 'half' && b.wing === w : i === steps.length - 1 ? b.kind === 'plane' : fuse ? b.kind === 'fuse' : b.kind === 'plane';
  };
  // la gemela se enseña en la mesa, al lado de la primera (su sitio de verdad se ve al montar el avión): la vista no tiene que saltar
  const boxOf = (L) => { const o = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]; for (const c of L) { const q = info.get(c); G.poseBox(q.p, q.c.M, G.facetMatrices(q.p, 1), o); } return o; };
  const table = new Map(), VIEW = [-0.62, -0.66, 0.43];                   // copia → cómo se coloca en la mesa; VIEW: hacia la cámara
  // si las capas van llegando por detrás no se ven: media vuelta a lo que se arma
  function spin(v, M) {
    const D = M.slice(1).flatMap((m) => m.copies.map((c) => dirs.get(c)).filter(Boolean)); if (!D.length || D.reduce((a, d) => a + (Math.abs(d[2]) > 0.6 ? 0 : d[0] * VIEW[0] + d[1] * VIEW[1]), 0) > -0.1) return;
    const b = boxOf(v), cx = (b[0] + b[3]) / 2, cy = (b[1] + b[4]) / 2, T = [-1, 0, 0, 2 * cx, 0, -1, 0, 2 * cy, 0, 0, 1, 0, 0, 0, 0, 1]; for (const c of v) { table.set(c, T); if (dirs.has(c)) { const d = dirs.get(c); dirs.set(c, [-d[0], -d[1], d[2]]); } } for (const m of M) if (m.dir) m.dir = [-m.dir[0], -m.dir[1], m.dir[2]];
  }
  // a la derecha de la primera, según se mira
  function beside(v, x, k) { const a = boxOf(v), c = boxOf(x), side = Math.SQRT1_2, w = ((a[3] - a[0]) + (a[4] - a[1])) * side, g = k * (w + Math.max(20, 0.25 * w)) * side, d = [a[0] - c[0] + g, a[1] - c[1] - g, a[2] - c[2]]; for (const id of x) table.set(id, [1, 0, 0, d[0], 0, 1, 0, d[1], 0, 0, 1, d[2], 0, 0, 0, 1]); }
  // las cunas, debajo del ala y tocándola (el servidor las deja aparte, delante del morro): u = 0 es el borde de ataque y v = 0, la mesa
  function cradles(L) {
    const skins = b.copies.filter((c) => /^wing\d?_\d+_[RL]$/.test(c)); if (!skins.length) return; const S = []; let y0 = 1e9, y1 = -1e9;
    for (const c of skins) { const q = info.get(c), ms = G.facetMatrices(q.p, 1); q.p.facets.forEach((f, i) => { const M = G.mul(q.c.M, ms[i]); for (const w of f.w) { const R = f.outline.map((p) => G.apply(M, [p[0], p[1], w])); S.push(R); for (const p of R) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); } } }); }
    for (const c of L) {
      const far = /_2$/.test(c), right = y1 + y0 > 0, k = far === right ? 0.93 : 0.07, y = y0 + (y1 - y0) * k, cut = []; for (const R of S) { const X = []; R.forEach((p, i) => { const n = R[(i + 1) % R.length]; if ((p[1] - y) * (n[1] - y) < 0) { const t = (y - p[1]) / (n[1] - p[1]); X.push([p[0] + (n[0] - p[0]) * t, p[2] + (n[2] - p[2]) * t]); } }); if (X.length === 2) cut.push(X.sort((a, e) => a[0] - e[0])); }
      if (!cut.length) continue; const x0 = Math.min(...cut.map((e) => e[0][0])), q = info.get(c), top = q.p.facets[0].outline.filter((p) => p[1] > 1); let z = 1e9;
      for (const [u, v] of top) for (const [a, e] of cut) if (a[0] <= x0 + u && e[0] >= x0 + u && e[0] > a[0]) z = Math.min(z, a[1] + (e[1] - a[1]) * (x0 + u - a[0]) / (e[0] - a[0]) - v);
      if (z < 1e8) table.set(c, G.mul([1, 0, 0, x0, 0, 0, -1, y + (data.t || 5) / 2, 0, 1, 0, z, 0, 0, 0, 1], G.inv(q.c.M)));
    }
  }
  function run(P, comp, from = micro.length, was = new Set(here)) {                                              // P = copias de esta tanda; comp = una pieza suelta de varias (rueda, montante…)
    const m0 = from, before = was, inP = joints.filter((j) => (P.has(j.a.copy) || here.has(j.a.copy) || subOf.has(j.a.copy)) && (P.has(j.b.copy) || here.has(j.b.copy) || subOf.has(j.b.copy)) && !at.has(j));
    const single = comp && new Set([...P].map((c) => info.get(c).p.id)).size === 1;
    steps.forEach((s, i) => {
      const mine = (s.copies || []).filter((c) => P.has(c)), tail = s.title.includes(':') ? cap(s.title.split(':').slice(1).join(':').trim()) : s.title, J0 = inP.filter((j) => idx.get(j.step) === i), base = { i, src: s.n };
      const some = b.kind === 'plane' && mine.length < (s.copies || []).length, folds = new Set((s.folds || []).filter((id) => [...P].some((c) => info.get(c).p.id === id)));      // (el resto del paso ya venía armado: el nombre del paso no vale)
      let text = (b.kind === 'half' ? String(s.text || '').replace(/ en cada mitad/g, '').replace(/^(Pega 1 .*?): van hundidas/, '$1: va hundida') : b.twins ? String(s.text || '').replace(/^Ahora, dos cuerpos iguales: [^.]*\./, 'Empieza por un cuerpo: el otro es igual y se hace después.') : s.text) || '';
      // de una en una, y cada una tocando algo que ya esté puesto; las plantillas, antes que lo que miden
      const units = []; for (const id of mine) { const q = info.get(id), ly = !/^taco/i.test(q.p.name) && J.some((j) => j.a.copy !== j.b.copy && info.get(j.a.copy).p === q.p && info.get(j.b.copy).p === q.p && info.get(j.a.copy).c.side === info.get(j.b.copy).c.side) ? (/\.(\d+)$/.exec(id) || [0, '1'])[1] : '', u = units.find((x) => x.p === q.p && x.ly === ly); if (u) u.ids.push(id); else units.push({ p: q.p, ly, ids: [id], aux: q.aux }); }
      const ctx = (u) => (b.around && /lateral/i.test(s.title) && u.ids.some((id) => [...(link.get(id) || [])].some((o) => b.pre.includes(o))) ? 1 : 0); units.sort((x, y) => (y.aux ? 1 : 0) - (x.aux ? 1 : 0) || ctx(y) - ctx(x)); let k = 0; const many = units.length;
      const touches = (id) => [...(link.get(id) || [])].some((o) => here.has(o));
      const lay = () => {
        let n = units.findIndex((u) => u.aux || u.ids.some(touches)); if (n < 0) n = 0; const u = units.splice(n, 1)[0]; let ids = u.ids;
        const yes = ids.filter(touches); if (!u.aux && ids.length > 1) { if (yes.length && yes.length < ids.length) { ids = yes; units.push({ ...u, ids: u.ids.filter((c) => !yes.includes(c)) }); } else if (!yes.length && comp) { ids = ids.slice(0, 1); units.push({ ...u, ids: u.ids.slice(1) }); } }
        const top = !u.aux && !ids.some(touches) && looseTop(ids[0]); if (top) ids.forEach((c) => rides.set(c, top)); const f = (s.folds || []).includes(u.p.id); folds.delete(u.p.id); const q0 = info.get(ids[0]), tot = partSteps(u.p, q0.c.side, q0.c.body) > ids.filter((c) => info.get(c).c.side === q0.c.side).length ? partSteps(u.p, q0.c.side, q0.c.body) : 1, lk = u.p.id + (q0.c.side || '') + (q0.c.body || ''), nth = (laid.get(lk) || 0) + 1; ids.forEach((c) => { const z = u.p.id + (info.get(c).c.side || '') + (info.get(c).c.body || ''); laid.set(z, (laid.get(z) || 0) + 1); });
        const sides = new Set(ids.map((c) => info.get(c).c.side)).size > 1, nm = (sides ? noSide(nameOf(ids[0])) : nameOf(ids[0])) + (tot > 1 ? `, ${u.ly ? 'capa ' : ''}${nth} de ${tot}` : ''), first = k === 0 && !some && !u.aux && !(comp > 1), n_ = ids.length > 1 ? ` (${ids.length})` : '';
        const keep = many === 1 && !some && !comp && /^(prepara|cierra|une )/i.test(tail);
        const m = push({ ...base, title: `${keep ? tail.replace(/^prepara las láminas/i, ids.length > 1 ? 'Prepara las láminas' : 'Prepara la lámina') : nm}${n_}`, dir: s.dir, wait: null, copies: ids, folds: f ? [u.p.id] : [], ...(top ? { bench: [top[0]], focus: [top[0], ...ids] } : {}) }); if (!u.aux) k++;
        m.say = { top, first, text, nm, ids, f, aux: u.aux, nth, tot: u.ly ? tot : 1, single, curved: f && u.p.hinges.every((h) => h.kind === 'curve' || h.kind === 'hinge' || Math.abs(h.angle || 0) < 16), start: here.size === ids.length }; m.waitS = s.wait;
      };
      while (units.length && units[0].aux) lay();
      if (b.kind === 'plane') {                                          // las partes que en este paso llegan al avión
        const moved = new Set(); (s.moves || []).forEach((m) => { const x = subOf.get(m.copies[0]); if (x) moved.add(x); });
        for (const c of s.copies || []) { const x = subOf.get(c); if (x && !come.has(x) && !moved.has(x) && (J0.some((j) => subOf.get(j.a.copy) === x || subOf.get(j.b.copy) === x) || !joints.some((j) => subOf.get(j.a.copy) === x || subOf.get(j.b.copy) === x))) arrive(x, s, info.get(c).c.dir || s.dir || [0, 0, 1]); }
        const waitsOwn = (x) => x.wing && steps.some((q, k) => k > i && q.title.startsWith(x.wing + ':') && /en su sitio/i.test(q.title));      // (un ala llega en su propio paso, no al pegar el costado que la toca)
        for (const m of s.moves || []) { const x = subOf.get(m.copies[0]); if (x && !waitsOwn(x)) arrive(x, s, m.dir); }
        for (const j of J0) for (const e of [j.a, j.b]) { const x = subOf.get(e.copy); if (x && !come.has(x) && here.size && !waitsOwn(x)) arrive(x, s, s.dir || [0, 0, 1]); }
      }
      // en el ala de dos conchas, las varillas de la cara de arriba se le pegan antes de bajarla
      const up = b.kind === 'half' && /cierra/i.test(tail) ? [...new Set((data.extras || []).filter((e) => e.step === s.n && mine.includes(e.with) && !here.has(e.with)).map((e) => e.with))] : [];
      if (up.length) push({ ...base, title: 'Varillas de la cara de arriba', text: `Pega ${/(\d+ (?:brocheta|varilla)[^,.;:()]*)/i.exec(text) ? RegExp.$1.trim() : 'las varillas'} por dentro de la cara de arriba, en sus ranuras (líneas moradas). Hazlo en la mesa, antes de cerrar el ala.`, dir: [0, 0, -1], wait: s.wait, bench: up, focus: up });
      if (up.length) text = text.replace(/Antes de colocar la cara de arriba, [^.]*\.\s*/, '');
      while (units.length) lay();
      if (micro.length && micro[micro.length - 1].i === i) micro[micro.length - 1].wait = s.wait;
      if (folds.size) push({ ...base, title: tail, text, dir: s.dir, wait: s.wait, folds: [...folds] });
      // varillas de una cara que aún no llegó: se pegan en la mesa, con esa cara suelta
      const hold = b.kind === 'half' && /varillas/i.test(tail) ? [...new Set((data.extras || []).filter((e) => e.step === s.n && P.has(e.with) && !here.has(e.with)).map((e) => e.with))] : [];
      const bench = () => push({ ...base, title: 'Varillas de la cara de arriba', text: `${(/Pega (.*?), \d+ en la cara de arriba/.exec(text) || /Pega (.*?), en la cara de arriba/.exec(text) || [])[0] ? 'Pégalas en las ranuras de la cara de arriba (líneas moradas).' : text} Hazlo en la mesa, antes de cerrar el ala.`, dir: [0, 0, -1], wait: s.wait, bench: hold, focus: hold });
      if (gone(s, i)) { if (hold.length) { bench(); micro[micro.length - 1].text = text.replace(/, en la cara de arriba: van? hundidas? en su ranura/, ' en la ranura de la cara de arriba') + ' Hazlo en la mesa, antes de cerrar el ala.'; } else push({ ...base, title: tail, text, dir: s.dir, wait: s.wait }); return; }
      // cada unión, en el primer pasito en que ya están las dos piezas; si el paso sólo pega (bisagras…), tiene el suyo
      const M = micro.slice(m0).filter((m) => m.i === i), rest = [];
      for (const j of J0) {
        const seen = new Set(before); for (const m of micro) { if (m.i === i && micro.indexOf(m) >= m0) break; m.copies.forEach((c) => seen.add(c)); (m.moves || []).forEach((v) => v.copies.forEach((c) => seen.add(c))); }
        const closes = (m) => m.folds.length && !m.copies.length; let hit = null;
        if (M.some(closes) && !(s.copies || []).some((c) => P.has(c))) hit = M.find(closes);
        else for (const m of M) { m.copies.forEach((c) => seen.add(c)); (m.moves || []).forEach((v) => v.copies.forEach((c) => seen.add(c))); if (seen.has(j.a.copy) && seen.has(j.b.copy)) { hit = m; break; } }
        if (hit) at.set(j, hit); else rest.push(j);
      }
      const ready = rest.filter((j) => here.has(j.a.copy) && here.has(j.b.copy)); for (const j of rest) if (!ready.includes(j)) at.set(j, null);
      if (ready.length) { const m = push({ ...base, title: /en su sitio/i.test(tail) ? s.title : tail, text, dir: s.dir, wait: s.wait }); ready.forEach((j) => at.set(j, m)); }
      if (hold.length) bench();
    });
    // uniones que esperaban a una pieza posterior
    for (const [j, m] of at) if (!m) { const seen = new Set(before); for (const q of micro) { q.copies.forEach((c) => seen.add(c)); (q.moves || []).forEach((v) => v.copies.forEach((c) => seen.add(c))); if (seen.has(j.a.copy) && seen.has(j.b.copy)) { at.set(j, q); break; } } }
  }
  if (b.kind === 'whole') {
    const T = steps.find((s) => s.whole && s.title.startsWith(b.wing + ':')); if (T) push({ i: steps.indexOf(T), src: T.n, title: cap(T.title.split(':')[1].trim()), text: T.text, dir: [0, -1, 0], wait: null });      // dos cuerpos: primero, los tubos enteros
    arrive(halves[1], b.step, [0, -1, 0], 'Junta las dos mitades'); const m = micro[micro.length - 1]; m.i = steps.indexOf(b.step); m.text = T ? 'Ensarta la mitad izquierda en los tubos y arrímala a la derecha por el centro, sin dejar hueco. No las sueltes: sigue la llave que las une.' : 'Arrima la mitad izquierda a la derecha por el centro, sin dejar hueco. No las sueltes: sigue la llave que las une.';
  }
  if (b.comps) {                                                       // ruedas, montantes…: se hace una; las iguales se repiten y llegan hechas
    const kinds = new Map(); for (const v of b.comps) { const k = v.map((c) => info.get(c).p.id).sort().join(); if (!kinds.has(k)) kinds.set(k, []); kinds.get(k).push(v); }
    let turn = 0; for (const [v, ...more] of kinds.values()) {
      const m0 = micro.length, ids = more.flat(), frame = [...v, ...ids]; here.clear(); run(new Set(v), ++turn); if (!fast) spin(v, micro.slice(m0)); micro.slice(m0).forEach((m) => { m.focus = v; m.frame = frame; });
      if (!more.length) continue; more.forEach((x, k) => { if (!fast) beside(v, x, k + 1); }); const i = micro[micro.length - 1].i, nm = noSide(plain(info.get(v[0]).p.name)).split(':')[0]; here.clear(); v.forEach((c) => here.add(c)); ids.forEach((c) => wrapped.add(c));
      const par = more.length === 1 && !!info.get(v[0]).c.body;      // avión de dos cuerpos: una para cada uno
      const m = b.twins ? push({ i, src: steps[i].n, title: 'Otro igual: el segundo cuerpo', text: 'Repite los mismos pasos. Deja los dos cuerpos a la misma altura y con el mismo peso.', dir: [0, 0, 1], moves: more.map((x) => ({ copies: x, dir: [0, 0, 1] })), focus: frame, frame, quiet: true }) : par ? push({ i, src: steps[i].n, title: { Cabina: 'Otra igual: la segunda cabina', Carenado: 'Otro igual: el segundo carenado' }[b.name] || `Otr${FEM(nm) ? 'a' : 'o'} igual: ${nm.charAt(0).toLowerCase() + nm.slice(1)}`, text: 'Repite los mismos pasos para el otro cuerpo.', dir: [0, 0, 1], moves: more.map((x) => ({ copies: x, dir: [0, 0, 1] })), focus: frame, frame, quiet: true }) : push({ i, src: steps[i].n, title: `${more.length > 1 ? `Otr${FEM(nm) ? 'a' : 'o'}s ${more.length} iguales` : `Otr${FEM(nm) ? 'a' : 'o'} igual`}: ${nm.charAt(0).toLowerCase() + nm.slice(1)}`, text: `Repite los mismos pasos${more.length > 1 ? ` ${more.length} veces más` : ''}${more.length === 1 && info.get(more[0][0]).c.side === 'L' ? ', para el otro lado del avión' : ''}.`, dir: [0, 0, 1], moves: more.map((x) => ({ copies: x, dir: [0, 0, 1] })), focus: frame, frame, quiet: true });
      const Z = new Set(ids); for (const j of joints) if (Z.has(j.a.copy) && Z.has(j.b.copy)) at.set(j, m);
    }
  } else if (b.kind === 'whole') run(new Set(b.copies), false, 0, new Set(halves[0].copies));
  else { if (b.kind === 'half' && !fast) cradles(b.copies.filter((c) => /cradle/.test(c))); run(new Set(b.copies), false); }
  if (b.kind === 'plane') for (const x of sub) if (!come.has(x)) arrive(x, null, [0, 0, 1]);
  for (const [j, m] of at) if (m) m.joints.push(j.id);
  // textos: el del paso en la primera pieza y uno corto, con sus letras, en las demás
  const byId = new Map(joints.map((j) => [j.id, j]));
  for (const m of micro) {
    const q = m.say; delete m.say; delete m.waitS; if (!q) continue; const JJ = m.joints.map((id) => byId.get(id)).filter((j) => j.a.copy !== j.b.copy), n = q.ids.length, later = micro.some((x) => x.n > m.n && x.joints.some((id) => { const j = byId.get(id); return q.ids.includes(j.a.copy) || q.ids.includes(j.b.copy); })), la = `l${FEM(q.nm) ? 'a' : 'o'}${n > 1 ? 's' : ''}`;
    const fold = q.f ? `${q.curved ? 'Cúrva' : 'Dóbla'}${la} primero. ` : '', go = JJ.length ? `Entra${n > 1 ? 'n' : ''} ${FROM(m.dir || [0, 0, 1])}. ${verb(JJ, n, FEM(q.nm))} ${letters(JJ)}.` : later ? `Pon${la} en su sitio: se ${n > 1 ? 'pegan' : 'pega'} con lo que viene ahora.` : `Pon${la} en su sitio.`;
    m.text = q.top ? `Pega${la} en la cara de arriba, que sigue suelta en la mesa, donde va el agujero de la varilla.` : q.aux ? (/cuna/i.test(q.nm) ? 'Apoyo de restos: sostiene el ala mientras la armas. No va en el avión.' : 'Plantilla: da la medida mientras pegas y luego se quita. No va en el avión.')
      : /capa con ranura/i.test(q.nm) ? 'Quita la espuma rayada y pega la varilla en esa ranura.' : q.single && q.tot > 1 ? (q.nth === 1 ? 'Pon la primera capa sobre la mesa.' : 'Pega esta capa encima, con los bordes bien iguales.')
        : q.first ? q.text : (q.start ? `${fold}Empieza por aquí: déja${la} sobre la mesa.` : fold + go);
  }
  const pre = [...wrapped], sheets = [...new Set([...set].map((c) => info.get(c).c.sheet.i))].sort((x, y) => x - y), map = new Map(sheets.map((i, k) => [i, k]));
  const extras = []; for (const e of data.extras || []) {                // varillas y alambres, con la parte que los lleva; motor y hélice, al final
    const o = ownerOf(e, info, steps), i = idx.has(e.step) ? idx.get(e.step) : steps.length - 1; if (o ? !set.has(o) || (b.around && !own.has(o)) || (e.whole && b.kind === 'half') : b.kind !== 'plane') continue;
    const mv = o && table.get(o), w = o && (!e.with || mv) ? { ...e, with: o, ...(mv ? { mesh: { ...e.mesh, v: e.mesh.v.map((_, k, V) => { const j = k % 3, q = k - j; return mv[j * 4] * V[q] + mv[j * 4 + 1] * V[q + 1] + mv[j * 4 + 2] * V[q + 2] + mv[j * 4 + 3]; }) } } : {}) } : e; if (o && b.pre.includes(o) && !(e.whole && b.kind === 'whole')) { extras.push({ ...w, step: 0 }); continue; }               // (paso 0: ya venía puesto)
    const mine = micro.filter((m) => m.i === i && !(m.focus && o && !m.focus.includes(o))), has = (q) => q.copies.includes(o) || (q.bench || []).includes(o) || (q.moves || []).some((v) => v.copies.includes(o)), m = (o && mine.find(has)) || (o && b.twins && micro.find(has)) || (o && mine.filter((q) => !q.bench).pop()) || mine[mine.length - 1] || [...micro].reverse().find((q) => q.i <= i) || micro[0]; extras.push({ ...w, step: m.n });
  }
  for (const e of extras) { const m = micro.find((q) => q.n === e.step); if (m && m.copies.length && e.group === 'rod' && !/varilla|brocheta|alambre/i.test(m.text)) m.text += ((n) => (/^alambre/.test(n) ? ` Ata a ella el ${n} con hilo o bridas.` : ` Pega también su ${n}.`))(String(e.name).split(' · ')[0].replace(/\s*\(.*\)/, '').replace(/^./, (c) => c.toLowerCase())); }
  return {
    ...data, hash: `${data.hash || ''}:${b.id}`, block: b.id, pre, context: b.around ? b.pre.slice() : [], sheets: sheets.map((i) => data.sheets[i]),
    parts: data.parts.filter((p) => (p.copies || []).some((c) => set.has(c.id))).map((p) => ({ ...p, copies: p.copies.filter((c) => set.has(c.id)).map((c) => ({ ...c, ...(dirs.has(c.id) ? { dir: dirs.get(c.id) } : {}), ...(rides.has(c.id) ? { on: rides.get(c.id) } : {}), ...(table.has(c.id) ? { M: G.mul(table.get(c.id), c.M) } : {}), sheet: { ...c.sheet, i: map.get(c.sheet.i) } })) })),
    joints: joints.filter((j) => at.get(j)).map((j) => ({ ...j, step: at.get(j).n })), steps: micro.map(({ i, ...m }) => m), extras,
  };
}

// ------------------------------------------------------------------ dibujito de la parte montada (SVG, en perspectiva isométrica)
export function thumb(data, ids, w = 150, h = 92) {
  const set = new Set(ids), F = [], d = [-0.62, -0.62, 0.48], r = [0.707, -0.707, 0], u = [0.34, 0.34, 0.877], dot = (a, p) => a[0] * p[0] + a[1] * p[1] + a[2] * p[2];
  for (const p of data.parts) { const L = p.copies.filter((c) => set.has(c.id)); if (!L.length || p.group === 'template') continue; const bp = G.buildPart(p), m1 = G.facetMatrices(bp, 1); for (const c of L) p.facets.forEach((f, i) => { const M = G.mul(c.M, m1[i]), P = f.outline.map((q) => G.apply(M, [q[0], q[1], (f.w[0] + f.w[1]) / 2])), n = [M[2], M[6], M[10]], z = P.reduce((s, q) => s + dot(d, q), 0) / P.length; F.push({ z, s: Math.abs(dot(d, n)), P: P.map((q) => [dot(r, q), -dot(u, q)]) }); }); }
  if (!F.length) return ''; F.sort((a, b) => a.z - b.z); let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9; for (const f of F) for (const [x, y] of f.P) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  const k = Math.min((w - 8) / (x1 - x0 || 1), (h - 8) / (y1 - y0 || 1)), ox = (w - (x1 - x0) * k) / 2 - x0 * k, oy = (h - (y1 - y0) * k) / 2 - y0 * k;
  return `<svg viewBox="0 0 ${w} ${h}" aria-hidden="true">${F.map((f) => { const g = Math.round(168 + 74 * f.s); return `<path d="M${f.P.map(([x, y]) => `${(x * k + ox).toFixed(1)} ${(y * k + oy).toFixed(1)}`).join('L')}Z" fill="rgb(${g},${g - 3},${g - 12})" stroke="#5b6675" stroke-width=".5"/>`; }).join('')}</svg>`;
}
