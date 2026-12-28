// Taller de aviones RC — «✂️ Armar paso a paso» (docs/avion/specs/foam_fold_spec.md §3): las piezas de foamboard salen de su plancha, se
// doblan por sus líneas de verdad y se pegan en el avión. Los datos son de POST /api/plane/foam/fold y la matemática, de foldgeo.js.
// Fluidez: cada pieza es UNA malla (SkinnedMesh) y cada cara, un «hueso»; al moverse sólo cambian matrices, nunca la geometría.
import { THREE, geoFrom, CREASE } from './view3d.js?v=6';
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { esc, fmt, lsGet, lsSet, errText, download, slug } from './ui.js?v=1';
import { FOAM_COLORS } from './foam3d.js?v=4';
import * as G from './foldgeo.js?v=1';
import * as BK from './foldblocks.js';                                    // armar por partes

const { clamp01, ease } = G;
export const GLUE = {                                                 // tipo de unión → [nombre, color, explicación]
  caliente: ['Pegamento caliente', 0xff8a1f, 'Cordón de silicona caliente. Aprieta un minuto.'],
  contacto: ['Cemento de contacto', 0xffd23f, 'En las dos caras. Deja secar unos minutos y junta: no se puede recolocar.'],
  blanca: ['Cola blanca', 0x6fc8ff, 'Una capa fina. Tarda en secar: sujeta con cinta o peso.'],
  cinta: ['Cinta', 0xb79bff, 'Cinta de embalar bien estirada.'],
  bisagra: ['Bisagra', 0xff6fae, 'No lleva pegamento: aquí se mueve el mando.'],
  encaje: ['Encaje (sin pegar)', 0x5fdc95, 'La pieza entra en su ranura.'],
  brocheta: ['Brocheta / varilla', 0xc99a63, 'Una varilla atraviesa las dos piezas.'],
  epoxi: ['Epoxi', 0x8fd14f, 'De dos partes. Se mezcla y agarra en unos 30 minutos.'],
  ciano: ['Cianoacrilato', 0x5bd0e6, 'Instantáneo: unas gotas. Que no toque los dedos.'],
};
const STAGES = [['Plancha', 'Piezas en su plancha'], ['Recorte', 'Piezas cortadas'], ['Doblado', 'Piezas dobladas'], ['Pegado', 'Avión montado']];
const GOING = ['Recortando…', 'Doblando…', 'Pegando…'];
const KIND = { score: 'Marca y dobla', bfold: 'Quita la tira y dobla', bevel: 'Bisela y dobla', curve: 'Se curva', hinge: 'Bisagra del mando' };
const HALF = 0.3;                                                       // doblado del ala abierta en la parada «Doblar»
const LS_DONE = 'mech3d.plane.fold.done';
const LS_VIEW = 'mech3d.plane.fold.view';                                  // velocidad y letras: se recuerdan
const SPEEDS = [[0.2, 'Muy lenta'], [0.4, 'Lenta'], [1, 'Normal'], [2, 'Rápida']];
const css = (c) => '#' + c.toString(16).padStart(6, '0');
const tri = (R, H) => THREE.ShapeUtils.triangulateShape(R.map((p) => new THREE.Vector2(...p)), H.map((h) => h.map((p) => new THREE.Vector2(...p))));
const calm = () => !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
const M4 = (m, out = new THREE.Matrix4()) => out.set(...m);

/* view = view3d; H = {design(), key(), f3 (foam3d), ready() → ¿hay algo que armar?, showPlan(idPieza), onLayer(datos)}
   Opcionales, para otras formas de hacerlo (balsa, balsa_spec.md §7): route() → ruta de los datos · guide() → ruta de la guía en PDF, o null si no hay
   · words() → textos propios {title, load, help}, y entonces sólo se va paso a paso (sin plancha, doblar ni «Por partes»); null = foamboard */
export function createFoldLab(view, H) {
  const root = new THREE.Group(); root.name = 'foldlab'; root.visible = false; view.scene.add(root);
  const S = { open: false, loading: false, error: '', data: null, key: null, mode: 'master', stage: 0, stageTo: 0, playing: false, speed: 0.4, step: 1, u: 1, uTo: 1, sep: 0, sepTo: 0,
    glue: true, letters: false, lettersStep: true, chain: false, piece: null, v: 0, vTo: 0, solo: null, picked: null, joint: null, hidden: new Set(), camAuto: true, moving: false, layerOn: false };
  let W = null;                                                       // lo dibujado: {copies, byId, joints, extras, sheets, layout, box…}
  let cache = null, ctl = null;                                       // respuesta del servidor guardada: {key, data}

  const words = () => (H.words ? H.words() : null);                   // null = foamboard, como siempre
  // ------------------------------------------------------------------ materiales (compartidos por color y estilo)
  const mats = new Map();
  function matOf(group, style) {
    const k = group + '|' + style;
    if (mats.has(k)) return mats.get(k);
    const base = new THREE.Color(FOAM_COLORS[group] ?? 0xeeeeee).lerp(new THREE.Color(0xffffff), /^b_/.test(group) ? 0.12 : 0.45), foam = new THREE.Color(0xffffff);
    const o = { vertexColors: true, roughness: 0.86, metalness: 0, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, envMapIntensity: 0.55 };
    let emis = 0x000000;
    if (style === 'dim' || style === 'ghost') { Object.assign(o, { transparent: true, opacity: style === 'dim' ? 0.2 : 0.09, depthWrite: false }); base.lerp(new THREE.Color(0x9db6d6), 0.6); foam.lerp(new THREE.Color(0x9db6d6), 0.6); }
    if (style === 'hov') emis = 0x22303f;
    if (style === 'sel') { emis = 0x0d3560; base.lerp(new THREE.Color(0x66b2ff), 0.45); }
    if (style === 'new') { base.lerp(new THREE.Color(0x7cc7ff), 0.62); emis = 0x061a2b; }             // lo que toca en este paso
    const mk = (c, x) => new THREE.MeshStandardMaterial({ ...o, ...x, color: c, emissive: emis });
    mats.set(k, [mk(base), mk(foam, { polygonOffsetFactor: 2, polygonOffsetUnits: 8 }), mk(foam)]);     // (donde el papel doblado toca el canto, gana el papel)
    return mats.get(k);
  }
  const lineMat = { n: new THREE.LineBasicMaterial({ vertexColors: true }), dim: new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.3, depthWrite: false }) };
  lineMat.ghost = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.12, depthWrite: false });
  const glueMat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, toneMapped: false });
  const hotMat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, toneMapped: false, depthTest: false, transparent: true, opacity: 0.95 });
  const stripMat = { foam: new THREE.MeshStandardMaterial({ color: 0xb06be0, roughness: 0.8, side: THREE.DoubleSide, transparent: true }), paper: new THREE.MeshStandardMaterial({ color: 0xd9b7f2, roughness: 0.9, side: THREE.DoubleSide, transparent: true }) };

  // ------------------------------------------------------------------ construir la escena (una vez por diseño)
  function skinGeo(o, bones) {
    const g = new THREE.BufferGeometry(), n = bones.length, si = new Uint16Array(n * 4), sw = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) { si[i * 4] = bones[i]; sw[i * 4] = 1; }
    for (const [k, v] of Object.entries(o)) g.setAttribute(k, new THREE.Float32BufferAttribute(v, 3));
    g.setAttribute('skinIndex', new THREE.BufferAttribute(si, 4)); g.setAttribute('skinWeight', new THREE.BufferAttribute(sw, 4));
    g.computeBoundingSphere(); g.computeBoundingBox();
    return g;
  }
  const linArr = (a) => a.map((v) => v ** 2.2);
  function skinned(obj, sk) {                                         // (LineSegments también sirve: el sombreador de líneas sabe de huesos)
    obj.isSkinnedMesh = true; obj.bindMode = 'detached'; obj.skeleton = sk; obj.bindMatrix = new THREE.Matrix4(); obj.bindMatrixInverse = new THREE.Matrix4();
    obj.frustumCulled = false; obj.matrixAutoUpdate = false;
    return obj;
  }
  function build(data) {
    const t0 = performance.now(), copies = [], byId = new Map(), stepOf = new Map(), t = +data.t || 5;
    const steps = (data.steps || []).slice().sort((a, b) => a.n - b.n);
    steps.forEach((s, i) => { s.i = i; for (const c of s.copies || []) stepOf.set(c, i); }); for (const c of data.pre || []) stepOf.set(c, -1);      // (-1: ya venía armada en otra parte)
    const span = new THREE.Box3(), glueOf = new Map(), ctx = new Set(data.context || []);      // (context: lo que sólo acompaña, en tenue)
    for (const j of data.joints || []) for (const s of ['a', 'b']) if (j[s]) { if (!glueOf.has(j[s].copy)) glueOf.set(j[s].copy, []); glueOf.get(j[s].copy).push([j, s]); }
    for (const part of data.parts || []) {
      const bp = G.buildPart(part), full = G.facetMatrices(bp, 1);
      for (const c of part.copies || []) {
        const C = { id: c.id, c, part, bp, group: part.group, tool: part.group === 'template', name: BK.copyName(part, c), place: c.place || '', ctx: ctx.has(c.id), step: stepOf.get(c.id) ?? 0, ov: null, ovTo: null, pull: 0, pullTo: 0, blend: null, style: '', M: null, joints: glueOf.get(c.id) || [] };
        const b = G.poseBox(bp, c.M, full); C.mount = b; if (!C.tool && !C.ctx) span.union(new THREE.Box3(new THREE.Vector3(b[0], b[1], b[2]), new THREE.Vector3(b[3], b[4], b[5])));
        copies.push(C); byId.set(C.id, C);
      }
    }
    if (span.isEmpty()) span.set(new THREE.Vector3(0, -100, 0), new THREE.Vector3(200, 100, 50));
    // en una parte, la plantilla de ángulo descansa en la mesa, al lado (no flota delante del morro)
    if (data.block) for (const C of copies) if (C.tool && !C.joints.length && /gauge/.test(C.id)) { C.c = { ...C.c, M: G.moved(C.c.M, [span.min.x - 45 - C.mount[3], 0, span.min.z - C.mount[2]]) }; C.mount = G.poseBox(C.bp, C.c.M, G.facetMatrices(C.bp, 1)); }
    const diag = span.getSize(new THREE.Vector3()).length(), R = Math.min(2.8, Math.max(1.1, diag / 750));
    copies.sort((a, b) => a.step - b.step); copies.forEach((C, i) => { C.r = copies.length > 1 ? i / (copies.length - 1) : 0; });
    // paso en que se dobla (el ala se pega abierta y se cierra más tarde, con el larguero y las costillas ya dentro)
    for (const C of copies) {
      C.fold = C.step;
      if (C.step >= 0 && C.bp.folds.length) { const later = steps.findIndex((s, i) => i >= C.step && (s.folds || []).includes(C.part.id)); if (later > C.step) C.fold = later; }
      if (C.fold > C.step) { let k = 0; copies.forEach((q, i) => { if (q.step < C.fold) k = i; }); C.rf = Math.min(1, k / Math.max(1, copies.length - 1) + 0.43); }
    }
    for (const j of data.joints || []) { const i = Math.max(0, steps.findIndex((s) => s.n === j.step)); for (const e of ['a', 'b']) { const C = j[e] && byId.get(j[e].copy); if (C) { (C.steps = C.steps || new Set()).add(i); if (j.kind === 'bisagra') (C.wig = C.wig || new Set()).add(i); } } }
    // alas, flotadores… se arman aparte y llegan ENTEROS en un paso posterior (steps[].moves); un taco viaja con la cara a la que va pegado (copies[].on)
    steps.forEach((s, i) => (s.moves || []).forEach((m, k) => { const n = Math.hypot(...m.dir) || 1; for (const id of m.copies) { const C = byId.get(id); if (C) Object.assign(C, { arr: i, grp: i + ':' + k, gname: m.name, adir: m.dir.map((v) => v / n) }); } }));
    for (const C of copies) if (C.c.on && byId.has(C.c.on[0])) { const H0 = byId.get(C.c.on[0]), k = H0.bp.index(C.c.on[1]); if (k >= 0) C.host = { C: H0, k, back: G.mul(G.inv(G.facetMatrices(H0.bp, 1)[k]), G.inv(H0.c.M)) }; }
    const focus = steps.map((s, i) => new Set(copies.filter((C) => C.arr > i && C.step <= i && (C.step === i || C.fold === i || (C.steps && C.steps.has(i)))).map((C) => C.grp)));
    const idle = new Set(steps.map((s, i) => i).filter((i) => !(steps[i].copies || []).length && !(steps[i].folds || []).length && !(steps[i].joints || []).length));
    copies.sort((a, b) => (a.host ? 1 : 0) - (b.host ? 1 : 0) || a.step - b.step);      // (primero quien lleva y luego lo que va encima)
    // (balsa) steps[].slides: algo que ya se ve se acerca a lo que tiene al lado (la semiala izquierda, al unirlas)
    steps.forEach((s, i) => (s.slides || []).forEach((m) => { for (const id of m.copies) { const C = byId.get(id); if (C) C.slide = { i, dir: m.dir }; } }));
    // mallas: una geometría por pieza, compartida por sus copias
    for (const part of data.parts || []) {
      const mine = copies.filter((C) => C.part === part); if (!mine.length) continue;
      const m = G.partMesh(part, tri), geo = skinGeo({ position: m.pos, normal: m.nor, color: linArr(m.col) }, m.bone);
      geo.setIndex([...m.paper, ...m.foam, ...m.bare]); geo.addGroup(0, m.paper.length, 0); geo.addGroup(m.paper.length, m.foam.length, 1); if (m.bare.length) geo.addGroup(m.paper.length + m.foam.length, m.bare.length, 2);      // (bare: cara ancha sin papel)
      const lg = skinGeo({ position: m.lpos, color: linArr(m.lcol) }, m.lbone);
      const sg = (part.strips || []).map((s) => stripGeo(s, part, part.trim ? part.facets[0].w[1] : t)).filter(Boolean);
      for (const C of mine) {
        const n = part.facets.length;
        C.mat = Array.from({ length: n }, () => new THREE.Matrix4());
        const sk = new THREE.Skeleton(C.mat.map((mw) => ({ matrixWorld: mw })), C.mat.map(() => new THREE.Matrix4()));
        const upd = sk.update; sk.dirty = true; sk.update = function () { if (this.dirty) { this.dirty = false; upd.call(this); } };   // (sólo se sube a la gráfica lo que cambió)
        C.sk = sk;
        const g = new THREE.Group(); g.matrixAutoUpdate = false; C.g = g;
        C.mesh = skinned(new THREE.SkinnedMesh(geo, matOf(C.group, 'n')), sk); C.mesh.castShadow = true; C.mesh.userData = { copy: C.id, part: 'fold' };
        C.line = skinned(new THREE.LineSegments(lg, lineMat.n), sk); C.line.raycast = () => {};
        g.add(C.mesh, C.line);
        if (C.joints.length) {
          const o = { pos: [], bone: [], col: [], idx: [] }; C.gr = new Map();                      // por pasos: cada paso, un tramo de la malla
          for (const [j, s] of C.joints.slice().sort((a, b) => a[0].step - b[0].step)) { const i0 = o.idx.length, k = steps.findIndex((q) => q.n === j.step); addGlue(o, j, j[s], bpIndex(C, j[s].facet), R, t); const g0 = C.gr.get(k); if (g0) g0[1] = o.idx.length - g0[0]; else C.gr.set(k, [i0, o.idx.length - i0]); }
          C.glue = skinned(glueMesh(o, glueMat), sk); C.glue.raycast = () => {}; g.add(C.glue);
        }
        C.strips = sg.map((s) => { const x = new THREE.Mesh(s.geo, stripMat[s.what].clone()); x.matrixAutoUpdate = false; x.raycast = () => {}; x.userData = { hinge: s.hinge, bone: s.bone }; g.add(x); return x; });
        root.add(g);
      }
    }
    // lo que se compra (motor, hélice, varillas…): entra en su paso
    const extras = (data.extras || []).filter((e) => e.mesh && e.mesh.i && e.mesh.i.length).map((e) => {
      const prop = e.group === 'prop', geo = geoFrom(e.mesh, CREASE);
      const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: FOAM_COLORS[e.group] ?? 0x8a929c, roughness: 0.5, metalness: 0.15, side: prop ? THREE.FrontSide : THREE.DoubleSide, ...(prop ? { transparent: true, opacity: 0.16, depthWrite: false } : {}) }));
      m.castShadow = !prop; m.matrixAutoUpdate = false; m.userData = { extra: e.id, name: e.name, prop, made: e.made }; root.add(m);
      const i = steps.findIndex((s) => s.n === e.step), own = e.with && byId.get(e.with); if (!prop) span.union(geo.boundingBox);
      return { e, m, step: e.step === 0 ? -1 : i < 0 ? steps.length - 1 : i, own, ride: own && rideOf(own, e.mesh.v) };      // (paso 0: ya venía puesto)
    });
    const joints = (data.joints || []).filter((j) => j.a && j.b && byId.has(j.a.copy) && byId.has(j.b.copy)).map((j) => ({ j, step: Math.max(0, steps.findIndex((s) => s.n === j.step)), ends: ['a', 'b'].map((s) => ({ C: byId.get(j[s].copy), bone: bpIndex(byId.get(j[s].copy), j[s].facet), mid: G.midPoint(j[s].pts), pos: [0, 0, 0] })) }));
    const c = span.getCenter(new THREE.Vector3()), floor = view.shadowPlane.position.z + 0.4, tall = Math.min(420, Math.max(120, diag * 0.28));
    W = { focus, idle, busy: new Set(copies.flatMap((C) => [C.step, C.fold])), data, t, steps, copies, byId, joints, extras, span, diag, R, floor, tall, approach: Math.min(220, Math.max(70, diag * 0.13)), hop: Math.min(260, diag * 0.2) };
    // cuánto baja el suelo para que nada quede enterrado: al separar del todo y en cada paso con piezas que llegan desde abajo
    const deep = (z) => Math.max(0, floor - z + 6);
    W.sepDrop = deep(Math.min(floor, ...copies.map((C) => C.mount[2] + ((C.c.explode || [])[2] || 0))));
    W.stepDrop = steps.map((s, i) => deep(Math.min(floor, ...copies.filter((C) => C.step === i || C.arr === i).map((C) => C.mount[2] + Math.min(0, C.step === i ? dirOf(C)[2] * stepAway(C) : C.adir[2] * comeAway())))));
    W.layout = G.layoutSheets(data.sheets || [], [c.x, c.y], floor, aspect());
    W.sheets = (data.sheets || []).map((s, i) => sheetObj(s, i)); W.sheets.forEach((s) => root.add(s));
    const r = (C) => { const a = W.layout.at[C.c.sheet.i] || [0, 0]; return a[0] + C.c.sheet.M[3] * 0.6 - (a[1] + C.c.sheet.M[7]); }, ord = copies.slice().sort((a, b) => r(a) - r(b));
    ord.forEach((C, i) => { C.rs = ord.length > 1 ? i / (ord.length - 1) : 0; });
    proxy.geometry.boundingBox = span.clone(); if (proxy.parent !== view.G.alt) view.G.alt.add(proxy);
    W.ms = performance.now() - t0;
  }
  // ¿en qué cara de su pieza va una varilla? Con el ala abierta, viaja con esa cara
  function rideOf(C, v) {
    const full = G.facetMatrices(C.bp, 1); let k = 0, best = -1;
    C.part.facets.forEach((f, i) => { const m = G.inv(G.mul(C.c.M, full[i])); let n = 0; for (let j = 0; j < v.length; j += 3) { const q = G.apply(m, [v[j], v[j + 1], v[j + 2]]); if (q[2] > f.w[0] - 2.5 && q[2] < f.w[1] + 2.5 && BK.inRing(f.outline, q[0], q[1])) n++; } if (n > best) { best = n; k = i; } });
    return { k, back: G.mul(G.inv(full[k]), G.inv(C.c.M)) };
  }
  const bpIndex = (C, f) => Math.max(0, C.bp.index(f));
  function glueMesh(o, mat) { const g = skinGeo({ position: o.pos, color: o.col }, o.bone); g.setIndex(o.idx); const m = new THREE.SkinnedMesh(g, mat); m.renderOrder = 2; return m; }
  function addGlue(o, j, end, bone, r, t) {
    const col = new THREE.Color((GLUE[j.kind] || GLUE.caliente)[1]).toArray();
    if (!G.isZone(end.pts)) return G.gluePath(o, end.pts, r, col, bone);
    const P = end.pts.slice(0, -1), w = P[0][2], off = w > t / 2 ? 0.5 : -0.5, k = o.bone.length;                // zona: mancha de pegamento con su borde
    P.forEach((p) => { o.pos.push(p[0], p[1], p[2] + off); o.col.push(...col.map((v) => v * 0.8)); o.bone.push(bone); });
    for (const f of tri(P.map((p) => [p[0], p[1]]), [])) o.idx.push(k + f[0], k + f[1], k + f[2]);
    return G.gluePath(o, end.pts, r * 0.55, col, bone);
  }
  function stripGeo(s, part, t) {
    const R = G.cleanRing(s.outline || []); if (R.length < 3) return null;
    const sh = new THREE.Shape(R.map((p) => new THREE.Vector2(...p))), paper = s.what === 'paper', geo = new THREE.ExtrudeGeometry(sh, { depth: paper ? 0.5 : t - 0.35, bevelEnabled: false }), h = (part.hinges || []).find((x) => x.id === s.hinge);
    const low = !h || (h.w || 0) < t / 2;                             // la espuma sale por el lado contrario al papel que queda
    geo.translate(0, 0, paper ? (low ? t : -0.5) : low ? 0.35 : 0);
    const cx = R.reduce((a, p) => a + p[0], 0) / R.length, cy = R.reduce((a, p) => a + p[1], 0) / R.length;
    let bone = h ? part.facets.findIndex((f) => f.id === h.a) : -1;
    if (bone < 0) bone = Math.max(0, part.facets.findIndex((f) => { const u = f.outline.map((p) => p[0]), v = f.outline.map((p) => p[1]); return cx >= Math.min(...u) && cx <= Math.max(...u) && cy >= Math.min(...v) && cy <= Math.max(...v); }));
    geo.userData.up = low ? 1 : -1;
    return { geo, what: paper ? 'paper' : 'foam', hinge: s.hinge || null, bone };
  }
  // la plancha: cartón con las huellas de las piezas que salieron de ella
  function sheetObj(s, i) {
    const g = new THREE.Group(), [x, y, z] = W.layout.at[i], t = W.t, h = t * 0.72;
    const slab = new THREE.Mesh(new THREE.BoxGeometry(s.w, s.h, h), new THREE.MeshStandardMaterial({ color: 0xcfc6b2, roughness: 0.92, transparent: true }));
    slab.position.set(x + s.w / 2, y + s.h / 2, z + h / 2); slab.receiveShadow = true; slab.raycast = () => {};
    const fm = new THREE.MeshBasicMaterial({ color: 0x5b5445, side: THREE.DoubleSide, transparent: true }), feet = [];       // cada huella aparece cuando su pieza sale
    for (const C of W.copies) if (C.c.sheet.i === i) {
      const V = [], I = [];
      for (const f of [...C.part.facets, ...(C.part.strips || []).filter((q) => q.what === 'foam')]) {
        const R = G.cleanRing(f.outline), k = V.length / 3; if (R.length < 3) continue;
        const hs = (f.holes || []).map(G.cleanRing);
        for (const p of [...R, ...hs.flat()]) { const q = G.apply(C.c.sheet.M, [p[0], p[1], 0]); V.push(q[0] + x, q[1] + y, z + h + 0.25); }
        for (const T of tri(R, hs)) I.push(k + T[0], k + T[1], k + T[2]);
      }
      const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(V, 3)); fg.setIndex(I);
      const m = new THREE.Mesh(fg, fm); m.raycast = () => {}; m.renderOrder = 1; m.userData.C = C; feet.push(m); g.add(m);
    }
    g.add(slab); g.userData = { slab, feet, fm, i, pos: [x + s.w / 2, y + s.h + 6, z + h] };
    return g;
  }
  // caja invisible en el grupo «alt»: con ella view3d.js encuadra la sombra sobre lo que de verdad se ve
  const proxy = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ visible: false })); proxy.raycast = () => {}; proxy.name = 'fold-proxy';
  proxy.geometry.dispose = () => {};                                  // (foam3d.js vacía el grupo cuando cambia el avión: esta caja sigue sirviendo)
  function clearScene() {
    if (!W) return;
    const seen = new Set();
    for (const C of W.copies) { C.sk.dispose(); for (const x of [C.mesh, C.line, C.glue, ...C.strips]) if (x && !seen.has(x.geometry)) { seen.add(x.geometry); x.geometry.dispose(); } C.strips.forEach((x) => x.material.dispose()); }
    for (const x of W.extras) { x.m.geometry.dispose(); x.m.material.dispose(); }
    for (const s of W.sheets) { const { slab, feet, fm } = s.userData; slab.geometry.dispose(); slab.material.dispose(); feet.forEach((m) => m.geometry.dispose()); fm.dispose(); }
    ground(0); dropHot(); root.clear(); W = null;
  }

  // ------------------------------------------------------------------ postura de cada copia
  const amounts = (C, f) => { const o = {}; for (const h of C.bp.seq) o[h.id] = G.hingeAmount(C.bp, h, f); return o; };
  const stepNow = () => W.steps[S.step - 1] || W.steps[0];
  const hasStrip = (C, hid) => (C.part.strips || []).some((s) => s.hinge === hid);
  // «h» de la mesa de una pieza: primero sale la tira y luego gira
  const afterStrip = (C, h) => { const o = {}; for (const k of Object.keys(h)) o[k] = hasStrip(C, k) ? clamp01((h[k] - 0.18) / 0.82) : h[k]; return o; };
  // lado por el que llega la copia (si el servidor sólo da el del paso, en el lado izquierdo va en espejo)
  const dirOf = (C) => { if (!C.dir) { const s = (W.steps[C.step] || {}).dir || [0, 0, 1], d = C.c.dir || (C.c.side === 'L' ? [s[0], -s[1], s[2]] : s), n = Math.hypot(...d) || 1; C.dir = d.map((v) => v / n); } return C.dir; };
  const waits = (C, cur) => C.arr > cur && !W.focus[cur].has(C.grp);     // ya armada y apartada en la mesa hasta el paso en que llega al avión
  // sitio de la copia en el avión; si va pegada a una cara que sigue abierta (el extradós), viaja con ella
  function home(C) { const h = C.host; if (h && S.block && S.mode === 'step' && h.C.step === S.step - 1 && C.step < h.C.step && h.C.M && h.C.fm) return G.mul(G.mul(h.C.M, h.C.fm[h.k]), G.mul(h.back, C.c.M)); if (!h || !h.C.fm || h.C.bp.folds.every((x) => ((h.C.a || {})[x.id] || 0) > 0.9999)) return C.c.M; return G.mul(G.mul(h.C.c.M, h.C.fm[h.k]), G.mul(h.back, C.c.M)); }
  function want(C) {                                                  // → {M, a (giros), strip 0..1 | función, show, style}
    const o = { layout: W.layout, hop: W.hop, approach: W.approach, dir: dirOf(C) }, H0 = C.host ? home(C) : C.c.M;
    const expl = S.sep || C.pull || C.host ? { ...C.c, M: G.moved(G.moved(H0, C.c.explode || [0, 0, 0], S.sep), pullDir(C), C.pull) } : C.c;
    if (S.solo) {
      if (S.solo.id !== C.id) return { show: false };
      const a = afterStrip(C, S.solo.h); let M = soloPose(C);
      const m = G.facetMatrices(C.bp, a, { move: S.solo.move });
      M = G.moved(M, [0, 0, W.floor - G.poseBox(C.bp, M, m)[2]]);
      return { M, a, m, strip: (hid) => (hid ? clamp01((S.solo.h[hid] || 0) / 0.18) : S.solo.cut), show: true, style: 'n' };
    }
    if (S.hidden.has(C.id)) return { show: false };
    if (S.mode === 'piece') {                                           // sólo se mueve la elegida; el avión, tenue y ya armado, espera arriba
      const up = [0, 0, W.tall], T = { ...C.c, M: G.moved(C.c.M, up) }; if (C.id !== S.piece) return C.tool ? { show: false } : { M: T.M, a: amounts(C, 1), strip: () => 1, show: true, style: 'dim' };
      const v = S.v; if (v <= 1) return { M: G.copyMatrix(C.bp, T, v, o), a: amounts(C, 0), strip: () => 0, show: true, style: 'n' };
      const g = clamp01(v - 1), a = amounts(C, clamp01((g - 0.18) / 0.82)), m = G.facetMatrices(C.bp, a);
      return { M: G.copyMatrix(C.bp, T, v <= 2 ? 1 : C.tool ? 2 : v, { ...o, mats: m }), a, m, strip: () => clamp01(g / 0.18), show: true, style: 'n' };
    }
    if (S.mode === 'step') {
      const cur = S.step - 1, st = W.steps[cur]; if (st.focus && !st.focus.includes(C.id)) return { show: false };       // (de varias ruedas o montantes, sólo el que se está haciendo)
      if (st.bench && st.bench.includes(C.id)) return { M: expl.M, a: amounts(C, 1), strip: () => 1, show: true, style: 'n' };      // cara suelta en la mesa, para pegarle sus varillas
      if (C.host && C.host.C.step > cur && !(st.bench && st.bench.includes(C.host.C.id))) return { show: false };      // (el taco va en una cara que aún no llegó)
      if (C.step > cur || (C.tool && C.step < cur && !toolStays(C, cur)) || waits(C, cur)) return { show: false };
      const late = C.fold > C.step, mine = C.step === cur, bend = C.fold === cur, slide = C.slide && C.slide.i === cur, trim = C.part.trim, tail = !late && (C.bp.folds.length > 0 || (!trim && (C.part.strips || []).length > 0)), comes = C.arr === cur || slide, u = S.u, d = slide ? C.slide.dir : comes ? C.adir : dirOf(C);
      let f = cur > C.fold || (cur === C.fold && u >= 1) ? 1 : 0, g = cur > C.step ? 1 : 0, e = 1;
      if (mine) { g = clamp01(u / (tail ? 0.09 : 0.3)); e = tail ? clamp01((u - 0.6) / 0.4) : clamp01((u - (late ? 0.35 : 0)) / (late ? 0.65 : 1)); }
      if (bend) f = late ? clamp01(u / 0.92) : clamp01((clamp01(u / 0.58) - 0.15) / 0.85);
      if (C.ov != null) f = C.ov;
      const a = amounts(C, f), touch = C.steps && C.steps.has(cur), wig = C.wig && C.wig.has(cur) && u < 1 ? Object.fromEntries(C.bp.seq.filter((h) => h.kind === 'hinge').map((h) => [h.id, 20 * Math.sin(u * 4 * Math.PI)])) : null;
      const alone = !W.busy.has(cur) && !(st.moves || []).length, far = comes ? comeAway() * (1 - ease(slide ? clamp01((u - 0.5) / 0.5) : comeK(cur, u))) : mine ? stepAway(C) * (1 - ease(e)) : 0;                                   // paso sin piezas nuevas ni dobleces: en color las que se unen
      return { M: G.moved(expl.M, d, far), a, move: wig, strip: () => (!trim ? g : st.n === trim ? clamp01(u / 0.35) : st.n > trim ? 1 : 0),      // (trim: los pies de una costilla se cortan en otro paso)
         show: true, style: C.ctx ? 'dim' : W.idle.has(cur) ? 'n' : mine || bend || comes ? 'new' : alone && touch ? 'new' : S.block ? (S.see && S.see.has(C.id) ? 'dim' : 'n') : 'dim', glue: touch && !st.quiet ? C.gr.get(cur) : null };
    }
    const s = C.tool ? Math.min(2, S.stage) : S.stage; if (C.tool && S.stage > 2.9) return { show: false };      // (una plantilla ayuda a medir, pero no vuela)
    const lift = W.tall * (1 - ease((s - 2.86) / 0.14)), T = { ...expl, M: s < 3 ? G.moved(expl.M, [0, 0, lift]) : expl.M };
    if (s <= 1) { const a = G.win(s, C.rs, 0.5); return { M: G.copyMatrix(C.bp, T, a, { ...o, mats: C.ov ? G.facetMatrices(C.bp, C.ov) : null }), a: amounts(C, C.ov ?? 0), strip: () => 0, show: true, style: 'n' }; }
    const g = s <= 2 ? G.win(s - 1, C.r, 0.45) : 1; let f = clamp01((g - 0.18) / 0.82);
    if (C.fold > C.step) f = f * HALF + (s > 2 ? G.win(s - 2, C.rf, 0.3) * (1 - HALF) : 0);     // a medio cerrar hasta que lo de dentro esté pegado
    if (C.ov != null) f = C.ov;
    const a = amounts(C, f), m = G.facetMatrices(C.bp, a), e = s <= 2 ? 0 : G.win(s - 2, C.r, 0.3);
    return { M: G.copyMatrix(C.bp, T, 1 + (s <= 2 ? 0 : 1 + e), { ...o, mats: m }), a, m, strip: () => (C.ov === 0 ? 1 : clamp01(g / 0.18)), show: true, style: 'n' };
  }
  const pullDir = (C) => { const x = C.c.explode || [0, 0, 0]; return Math.hypot(...x) > 1 ? x : dirOf(C).map((v) => v * W.approach); };
  const toolStays = (C, cur) => (C.part.until ? C.step >= 0 && W.steps[cur].n <= C.part.until : false) || !!S.block && C.step >= 0 && (/cradle/.test(C.id) || W.steps[cur].src === W.steps[C.step].src);      // las cunas y la plantilla siguen puestas mientras ayudan
  const comeAway = () => W.diag * (S.block ? 0.13 : 0.2), comeK = (cur, u) => ((W.steps[cur].copies || []).length ? clamp01((u - 0.6) / 0.4) : clamp01((u - 0.12) / 0.88));     // el subconjunto llega cuando las piezas nuevas ya están
  const stepAway = (C) => (S.block ? (C.step === 0 ? Math.min(30, W.diag * 0.12) : Math.min(W.diag * 0.32, W.approach)) : Math.max(W.approach, 0.55 * Math.min(C.bp.box[2] - C.bp.box[0], C.bp.box[3] - C.bp.box[1]) + 40));
  function soloPose(C) {                                              // sola en el centro de la mesa, con el lado largo a lo ancho
    let M = G.sheetPose(C.c, W.layout, C.bp.t);
    const b = G.poseBox(C.bp, M, C.part.facets.map(() => G.I4()));
    if (b[4] - b[1] > (b[3] - b[0]) * 1.15) M = G.mul([0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], M);
    // lo que se levanta al doblar va al fondo: si queda delante, tapa la pieza y parece plana
    if (C.back == null) { let zy = 0, zz = 0; if (C.bp.folds.length) { const m = G.facetMatrices(C.bp, 0.35), R0 = C.bp.pts.filter((q) => q[0] === C.bp.index(C.bp.root)), c0 = G.apply(M, [1, 2].map((k) => R0.reduce((t, q) => t + q[k], 0) / R0.length).concat(0)); for (const [i, u, v, w] of C.bp.pts) { const q = G.apply(G.mul(M, m[i]), [u, v, w]), z = Math.max(0, q[2] - c0[2]); zz += z; zy += z * (q[1] - c0[1]); } } C.back = zz > 0 && zy / zz < -2; }
    if (C.back) M = G.mul([-1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], M);
    const c = G.apply(M, C.bp.center);
    return G.moved(M, [W.layout.center[0] - c[0], W.layout.center[1] - c[1], 0]);
  }
  // el suelo baja y vuelve con las piezas (si el avión cambia, view3d.js lo pone en su sitio y se parte de ahí)
  let gDrop = 0, gZ = null;
  function ground(d) {
    if (gZ != null && Math.abs(view.shadowPlane.position.z - gZ) > 1e-6) gDrop = 0;
    if (d !== gDrop) { view.grid.position.z += gDrop - d; view.shadowPlane.position.z += gDrop - d; gDrop = d; }
    gZ = view.shadowPlane.position.z;
  }
  function apply() {
    if (!W) return;
    ground(S.solo || S.mode === 'piece' ? 0 : S.block && S.mode === 'step' ? blockDrop() : Math.max(S.sep * W.sepDrop, S.mode === 'step' ? W.stepDrop[S.step - 1] || 0 : 0));
    const hot = S.joint && W.joints.find((x) => x.j.id === S.joint), near = hot ? new Set(hot.ends.map((e) => e.C.id)) : null;
    for (const C of W.copies) {
      const p = want(C), show = p.show !== false;
      if (near && !S.solo && show) p.style = near.has(C.id) ? 'n' : 'ghost';
      C.g.visible = show;
      if (!show) { C.M = null; continue; }
      let M = p.M, a = p.a;
      if (C.blend && S.blendK > 0) {                                  // transición suave desde la postura anterior
        const k = ease(S.blendK), b = C.blend; M = G.mixRigid(M, b.M, k, C.bp.center); a = {};
        for (const h of C.bp.seq) a[h.id] = (p.a[h.id] || 0) * (1 - k) + (b.a[h.id] || 0) * k;
        p.m = null;
      } else C.blend = null;
      const key = C.bp.seq.length ? C.bp.seq.map((h) => (a[h.id] || 0).toFixed(5)).join() + (S.solo ? JSON.stringify(S.solo.move) : p.move ? JSON.stringify(p.move) : '') : '';
      if (key !== C.akey || !C.fm) {
        C.akey = key; C.fm = p.m || G.facetMatrices(C.bp, a, { move: S.solo ? S.solo.move : p.move });
        C.fm.forEach((m, i) => M4(m, C.mat[i])); C.sk.dirty = true; C.mesh.boundingSphere = C.mesh.boundingBox = null;
      }
      C.a = a; C.M = M; M4(M, C.g.matrix); C.g.matrixWorldNeedsUpdate = true;
      let style = p.style; const lit = style === 'n' || style === 'new'; if (lit && C.id === S.picked && !S.solo) style = 'sel'; else if (lit && C.id === S.hover) style = 'hov';
      if (style !== C.style) { C.style = style; C.mesh.material = matOf(C.group, style); C.mesh.castShadow = style !== 'dim' && style !== 'ghost'; C.line.material = lineMat[style] || lineMat.n; C.mesh.renderOrder = style === 'dim' || style === 'ghost' ? 1 : 0; }
      if (C.glue) {
        const st = S.mode === 'step' && !S.solo; C.glue.visible = S.glue && !hot && (st ? !!p.glue : S.solo || (S.mode === 'piece' ? C.id === S.piece && S.v > 0.75 : S.stage > 0.75));
        if (C.glue.visible) C.glue.geometry.setDrawRange(st ? p.glue[0] : 0, st ? p.glue[1] : Infinity);
      }
      for (const x of C.strips) {
        const k = p.strip ? p.strip(x.userData.hinge) : 1; x.visible = k < 0.999 && (style !== 'dim' || !!C.part.trim) && style !== 'ghost';
        if (!x.visible) continue;
        x.material.opacity = (1 - ease(k)) * (style === 'dim' && stepNow().n !== C.part.trim ? 0.3 : 1); const up = x.geometry.userData.up * ease(k) * 46;
        M4(G.mul(C.fm[x.userData.bone], [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, up, 0, 0, 0, 1]), x.matrix); x.matrixWorldNeedsUpdate = true;
      }
    }
    for (const x of W.extras) {
      const ex = x.e.explode || [0, 0, 0], en = Math.hypot(...ex), d = en > 1 ? ex.map((v) => v / en) : (W.steps[x.step] || {}).dir || [0, 0, 1], own = x.own, held = own && own.M && own.fm; let e = 1, on = !S.solo && !S.hidden.has(x.e.id) && !(own && !held), z = 0;
      if (S.mode === 'step') { on = on && x.step <= S.step - 1; if (x.step === S.step - 1) e = x.e.first ? clamp01(S.u / 0.45) : clamp01((S.u - 0.5) / 0.5); } else if (S.mode === 'piece') z = W.tall; else { const r = W.steps.length > 1 ? x.step / (W.steps.length - 1) : 1; e = S.stage <= 2 ? 0 : G.win(S.stage - 2, r, 0.3); z = W.tall * (1 - ease((S.stage - 2.86) / 0.14)); on = on && e > 0.02; }
      const k = W.approach * (1 - ease(e)), X = held ? G.mul(G.mul(own.M, own.fm[x.ride.k]), x.ride.back) : [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, z, 0, 0, 0, 1]; x.m.visible = on;
      let T = G.moved(X, d, k); if (x.e.far && S.sep > 0) T = G.moved(T, x.e.far, S.sep);      // (chapas y listones también se apartan al despiezar)
       if (x.from && S.blendK > 0 && on) { const b = ease(S.blendK); T = T.map((v, i) => v * (1 - b) + x.from[i] * b); } else x.from = null;
      x.M = on ? T : null; M4(T, x.m.matrix); x.m.matrixWorldNeedsUpdate = true;
      const faint = !!hot || S.mode === 'piece' || (S.mode === 'step' && !S.block && x.step < S.step - 1 && !W.idle.has(S.step - 1)); if (x.faint !== faint && !x.m.userData.prop) { x.faint = faint; Object.assign(x.m.material, { transparent: faint, opacity: faint ? 0.18 : 1, depthWrite: !faint }); x.m.material.needsUpdate = true; }
    }
    const pc = S.mode === 'piece' && W.byId.get(S.piece), so = S.solo ? 0 : S.mode === 'master' ? 1 - ease((S.stage - 0.62) / 0.33) : pc ? 1 - ease((S.v - 0.62) / 0.33) : 0;
    for (const s of W.sheets) { s.visible = so > 0.01 && (!pc || s.userData.i === pc.c.sheet.i); s.userData.slab.material.opacity = so; s.userData.fm.opacity = so * 0.9; if (s.visible) for (const m of s.userData.feet) m.visible = pc ? m.userData.C === pc && S.v > 0.03 : G.win(S.stage, m.userData.C.rs, 0.5) > 0.03; }
    if (hot) paintHot(hot); else dropHot();
    if (S.solo) paintFoldMark();
    if (ui) legendOff();
    labels();
  }

  // ------------------------------------------------------------------ unión elegida (brilla en las dos piezas, por encima de todo)
  let hotG = null, hotId = null, mark = null;
  function dropHot() { if (hotG) { hotG.forEach((m) => { m.parent && m.parent.remove(m); m.geometry.dispose(); }); hotG = null; hotId = null; } if (mark && (!S.solo || !W)) { mark.parent && mark.parent.remove(mark); mark.geometry.dispose(); mark = null; } }
  function paintHot(x) {
    if (hotId === x.j.id) { hotG.forEach((m, i) => { m.visible = x.ends[i].C.g.visible; }); return; }
    dropHot(); hotId = x.j.id;
    hotG = x.ends.map((e, i) => { const o = { pos: [], bone: [], col: [], idx: [] }; addGlue(o, x.j, x.j[i ? 'b' : 'a'], e.bone, W.R * 1.9, W.t); const m = skinned(glueMesh(o, hotMat), e.C.sk); m.raycast = () => {}; m.renderOrder = 8; e.C.g.add(m); return m; });
  }
  // el pliegue que toca doblar, en la mesa de una pieza
  function paintFoldMark() {
    const C = W.byId.get(S.solo.id), g = S.solo.groups[S.solo.active], key = g ? C.id + ':' + S.solo.active : null;
    if (mark && mark.userData.key === key) return;
    if (mark) { mark.parent && mark.parent.remove(mark); mark.geometry.dispose(); mark = null; }
    if (!g) return;
    const o = { pos: [], bone: [], col: [], idx: [] };
    for (const h of g.hinges) G.gluePath(o, [[...h.p, h.w || 0], [...h.q, h.w || 0]], W.R * 0.6, new THREE.Color(0x38a0ff).toArray(), bpIndex(C, h.a));
    mark = skinned(glueMesh(o, hotMat), C.sk); mark.raycast = () => {}; mark.renderOrder = 7; mark.userData.key = key; C.g.add(mark);
  }

  // ------------------------------------------------------------------ letras y números en 3D (posiciones que se actualizan sin rehacer nada)
  let labSig = '', labUse = [];
  const lettersOn = () => (S.mode === 'master' && !S.solo ? S.letters : S.lettersStep);       // en el avión entero estorban: salen sólo si se piden
  function labels() {
    const L = []; labUse = [];
    const world = (C, bone, p, out) => { const q = G.apply(G.mul(C.M, C.fm[bone]), p); out[0] = q[0]; out[1] = q[1]; out[2] = q[2]; };
    const all = lettersOn(), only = !S.solo && (S.mode === 'piece' ? S.piece : S.mode === 'master' && !all ? S.picked : null), showGlue = S.solo ? S.glue && all : S.mode === 'piece' ? S.glue && all && S.v > 0.95 : S.mode === 'step' ? S.glue && all : S.stage > 0.95 && (all ? S.glue : !!only);
    for (const x of W.joints) {
      const hot = S.joint === x.j.id; if (!(hot || (showGlue && !S.joint))) continue;
      if (S.mode === 'step' && !S.solo && !hot && (x.step !== S.step - 1 || W.steps[x.step].quiet)) continue;
      if (only && !hot && !x.ends.some((e) => e.C.id === only)) continue;
      x.ends.forEach((e, i) => { if (e.C.M && !(S.mode === 'piece' && !S.solo && !hot && e.C.id !== S.piece && S.v < 2)) L.push({ sig: x.j.id + i + (hot ? '!' : S.stage >= 3 && S.sep < 0.05 ? 'f' : ''), end: e, joint: x, cls: 'fl fl-j' + (hot ? ' hot' : S.mode === 'master' && !only && !S.solo && W.joints.length > 30 ? (S.stage >= 3 && S.sep < 0.05 ? ' sm far' : ' sm') : ''), html: `<b style="--k:${css((GLUE[x.j.kind] || GLUE.caliente)[1])}">${esc(x.j.letter || '•')}</b>` }); });
    }
    if (S.solo) { const C = W.byId.get(S.solo.id), at = (i) => 0.16 + 0.11 * (i % 7), N = []; S.solo.groups.forEach((g, i) => { const h = g.hinges[Math.floor(g.hinges.length / 2)]; N[i === S.solo.active ? 'unshift' : 'push']({ sig: 'h' + i + (i === S.solo.active ? '!' : '') + (g.done ? 'd' : ''), end: { C, bone: bpIndex(C, h.a), mid: [h.p[0] + (h.q[0] - h.p[0]) * at(i), h.p[1] + (h.q[1] - h.p[1]) * at(i), h.w || 0], pos: g.pos }, cls: `fl fl-h${i === S.solo.active ? ' on' : ''}${g.done ? ' done' : ''}`, html: `<b>${i + 1}</b>` }); }); L.unshift(...N); }
    if (S.mode === 'master' && !S.solo && S.stage < 0.6) for (const s of W.sheets) L.push({ sig: 's' + s.userData.i, end: { pos: s.userData.pos, fixed: true }, cls: 'fl fl-s', html: `Plancha ${s.userData.i + 1}` });
    for (const l of L) if (!l.end.fixed) world(l.end.C, l.end.bone, l.end.mid, l.end.pos);
    if (occ && !S.solo) { for (const l of L) if (l.joint && occ.has(l.sig)) { l.hid = true; l.key = l.sig; l.sig += '-'; l.cls += ' hid'; } L.sort((a, b) => (a.hid ? 1 : 0) - (b.hid ? 1 : 0)); }
    labUse = L; const sig = L.map((l) => l.sig).join();
    if (sig !== labSig) { labSig = sig; view.setLabelSet('fold', L.map((l) => ({ html: l.html, cls: l.cls, pos: l.end.pos })), { declutter: true }); }
  }

  // letras tapadas por otra pieza: se ven tenues y dejan sitio a las de delante (se mira al parar, no en cada fotograma)
  let occ = null, occT = 0;
  const later = () => { clearTimeout(occT); if (S.open) occT = setTimeout(findHidden, 140); };
  function findHidden() {
    if (!S.open || !W || S.moving || S.solo) return; const eye = view.camera.position.toArray(), set = new Set(), F = [];
    for (const C of W.copies) if (C.M && C.style !== 'dim' && C.style !== 'ghost') C.part.facets.forEach((f, i) => { if (!f.ring) f.ring = [f.outline, ...(f.holes || [])]; const m = G.inv(G.mul(C.M, C.fm[i])), e = G.apply(m, eye); F.push({ m, e, f, w: (f.w[0] + f.w[1]) / 2 }); });
    const inR = (R, x, y) => { let c = false; for (let i = 0, j = R.length - 1; i < R.length; j = i++) if (R[i][1] > y !== R[j][1] > y && x < (R[j][0] - R[i][0]) * (y - R[i][1]) / (R[j][1] - R[i][1]) + R[i][0]) c = !c; return c; };
    for (const l of labUse) if (l.joint && S.joint !== l.joint.j.id) {
      const p = l.end.pos, D = Math.hypot(p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]), lim = 1 - (W.t * 1.7) / D;      // (lo que está pegado a la propia unión no la tapa)
      for (const q of F) { const b2 = q.m[8] * p[0] + q.m[9] * p[1] + q.m[10] * p[2] + q.m[11], k = (q.w - q.e[2]) / ((b2 - q.e[2]) || 1e-9); if (k <= 0 || k >= lim) continue; const b = G.apply(q.m, p), x = q.e[0] + (b[0] - q.e[0]) * k, y = q.e[1] + (b[1] - q.e[1]) * k; if (inR(q.f.ring[0], x, y) && !q.f.ring.slice(1).some((h) => inR(h, x, y))) { set.add(l.key || l.sig); break; } }
    }
    const same = occ && occ.size === set.size && [...set].every((v) => occ.has(v)); if (same) return; occ = set; labels(); view.req();
  }
  view.orbit.addEventListener('change', () => { if (S.open && !S.moving) later(); });
  view.orbit.addEventListener('end', () => { if (S.open && !S.camAuto && lookThrough()) refresh(); });

  // ------------------------------------------------------------------ cámara: acompaña sola hasta que el usuario la mueve
  const aspect = () => { const f = freeRect(); return Math.max(0.5, f.w / Math.max(1, f.h)); };
  function freeRect() {                                               // hueco del visor que no tapan los paneles
    const w = view.el.clientWidth || 800, h = view.el.clientHeight || 600, r = { l: 14, t: 14, r: w - 14, b: h - 14 };
    if (!ui) return { x: 0, y: 0, w, h, W: w, H: h };
    const R0 = view.el.getBoundingClientRect(), box = (e) => (e && !e.hidden && e.offsetParent !== null ? e.getBoundingClientRect() : null), a = box(ui.top), b = box(ui.bottom), c = S.solo ? box(ui.side) : null;   // (la tarjeta de una pieza flota encima: la cámara no salta al tocar)
    if (a) r.t = Math.max(r.t, a.bottom - R0.top + 8); if (S.glue && ui.legend.innerHTML) r.t += ui.legend.offsetHeight + 4; if (b) r.b = Math.min(r.b, S.block && S.mode === 'step' && W && W.barH ? h - W.barH - 20 : b.top - R0.top - 8);      // (en una parte se cuenta con el panel más alto: la vista no baila)
    if (c) { if (c.width < w * 0.6) r.r = Math.min(r.r, c.left - R0.left - 8); else r.b = Math.min(r.b, c.top - R0.top - 8); }
    return { x: r.l, y: r.t, w: Math.max(80, r.r - r.l), h: Math.max(80, r.b - r.t), W: w, H: h };
  }
  const corners = (b, out = []) => { for (let i = 0; i < 8; i++) out.push(new THREE.Vector3(b[i & 1 ? 3 : 0], b[i & 2 ? 4 : 1], b[i & 4 ? 5 : 2])); return out; };
  const boxPts = (b) => corners([b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z]);
  function framing(pts, dir) {                                        // cámara para que esos puntos llenen justo el hueco libre
    const F = freeRect(), d = new THREE.Vector3(...dir).normalize(), right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 0, 1), d).normalize(), u = new THREE.Vector3().crossVectors(d, right);
    const tan = Math.tan(view.camera.fov * Math.PI / 360), kx = tan * F.w / F.H * 0.96, ky = tan * F.h / F.H * 0.96, box = new THREE.Box3().setFromPoints(pts), c = box.getCenter(new THREE.Vector3()), v = new THREE.Vector3();
    let near = 0; for (const p of pts) near = Math.max(near, v.copy(p).sub(c).dot(d));
    let D = box.getSize(v).length() * 1.6 + 60; const mx = 2 * tan / F.H * (F.x + F.w / 2 - F.W / 2), my = 2 * tan / F.H * (F.H / 2 - F.y - F.h / 2);      // centro del hueco libre
    for (let it = 0; it < 30; it++) {
      let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
      for (const p of pts) { v.copy(p).sub(c); const w = Math.max(D * 0.05, D - v.dot(d)), x = v.dot(right) / w, y = v.dot(u) / w; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
      c.addScaledVector(right, ((x0 + x1) / 2 - mx) * D).addScaledVector(u, ((y0 + y1) / 2 - my) * D);
      D = Math.max(60, near * 1.15 + 20, D * Math.max((x1 - x0) / 2 / kx, (y1 - y0) / 2 / ky));
    }
    return { q: c, p: c.clone().addScaledVector(d, D) };
  }
  const DIR = { bed: [-0.12, -0.72, 1], fold: [-0.3, -0.95, 0.85], iso: [-0.95, -1, 0.82], under: [-0.95, -1, -0.45], solo: [-0.5, -1, 0.72] };
  function sheetPts() { const o = [], L = W.layout; (W.data.sheets || []).forEach((s, i) => { const [x, y, z] = L.at[i]; corners([x, y, z, x + +s.w, y + +s.h + 24, z + 6], o); }); return o.length ? o : boxPts(W.span); }
  function tablePts(bent) {                                           // piezas en la mesa, planas o ya dobladas
    const k = bent ? 'usedB' : 'used'; if (W[k]) return W[k]; W[k] = [];
    for (const C of W.copies) { const mats = G.facetMatrices(C.bp, bent ? (C.fold > C.step ? HALF : 1) : 0), q = G.poseBox(C.bp, G.copyMatrix(C.bp, C.c, 1, { layout: W.layout, mats }), mats); q[5] += bent ? 8 : 45; corners(q, W[k]); }
    return W[k];
  }
  function mountPts(up = 0) { const o = [], k = S.sepTo; for (const C of W.copies) if (!C.tool) { const e = C.c.explode || [0, 0, 0], m = C.mount; corners([m[0] + e[0] * k, m[1] + e[1] * k, m[2] + e[2] * k + up, m[3] + e[0] * k, m[4] + e[1] * k, m[5] + e[2] * k + up], o); } for (const x of W.extras) { const b = x.m.geometry.boundingBox; if (!x.m.userData.prop) corners([b.min.x, b.min.y, b.min.z + up, b.max.x, b.max.y, b.max.z + up], o); } return o; }
  function masterCam(s) {
    const key = [view.el.clientWidth, view.el.clientHeight, S.sepTo].join(); if (!W.keys || W.keys.key !== key) W.keys = { key, k: [framing(sheetPts(), DIR.bed), framing(tablePts(), DIR.bed), framing(tablePts(true), DIR.fold), framing([...tablePts(), ...mountPts(W.tall), ...W.copies.filter((C) => !C.tool).flatMap((C) => { const d = dirOf(C), k = W.approach * 0.8, m = C.mount; return corners([m[0] + d[0] * k, m[1] + d[1] * k, m[2] + d[2] * k + W.tall, m[3] + d[0] * k, m[4] + d[1] * k, m[5] + d[2] * k + W.tall]); })], [-0.6, -1, 0.8]), framing(mountPts(), DIR.iso)] };
    const v = s <= 2 ? s : 2 + (s - 2) * 2, i = Math.min(3, Math.floor(v)), t = i === 3 ? ease((s - 2.84) / 0.16) : ease((v - i) * [1.7, 1, 3.4][i]), a = W.keys.k[i], b = W.keys.k[i + 1];
    return { p: a.p.clone().lerp(b.p, t), q: a.q.clone().lerp(b.q, t) };
  }
  function stepBox() {
    const b = new THREE.Box3();
    const cur = S.step - 1, own = W.busy.has(cur);
    for (const C of W.copies) if (own ? C.step === cur : C.steps && C.steps.has(cur)) b.expandByPoint(new THREE.Vector3(...C.mount.slice(0, 3))).expandByPoint(new THREE.Vector3(...C.mount.slice(3)));
    for (const C of W.copies) if (C.step === cur || C.fold === cur) { const k = stepAway(C), flat = G.poseBox(C.bp, G.moved(C.c.M, dirOf(C), C.step === cur ? k : 0), C.part.facets.map(() => G.I4())); for (const q of [C.mount, flat]) b.expandByPoint(new THREE.Vector3(q[0], q[1], q[2])).expandByPoint(new THREE.Vector3(q[3], q[4], q[5])); }
    for (const C of W.copies) if (C.arr === cur) for (const k of [0, comeAway()]) b.expandByPoint(new THREE.Vector3(...C.mount.slice(0, 3).map((v, i) => v + C.adir[i] * k))).expandByPoint(new THREE.Vector3(...C.mount.slice(3).map((v, i) => v + C.adir[i] * k)));
    for (const x of W.extras) if (x.step === cur) b.union(x.m.geometry.boundingBox);
    if (b.isEmpty() || W.idle.has(cur)) return b.union(W.span).expandByScalar(W.diag * 0.02);
    const min = W.diag * 0.13, s = b.getSize(new THREE.Vector3()); return b.expandByVector(new THREE.Vector3(Math.max(0, min - s.x / 2), Math.max(0, min - s.y / 2), Math.max(0, min * 0.4 - s.z / 2))).expandByScalar(W.diag * 0.02);
  }
  /* armando una parte la vista no se mueve de un pasito a otro: el encuadre abarca todo lo que va a pasar. Sólo cambia si toca otra cosa (otra
     rueda, otro montante) o si lo nuevo va por debajo y desde arriba no se vería */
  function posePts(C, M, mats, out) { C.part.facets.forEach((f, i) => { const m = G.mul(M, mats[i]), k = Math.max(1, Math.floor(f.outline.length / 18)); if (!f.tips) { f.tips = new Set(); for (const g of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) f.tips.add(f.outline.reduce((b, p, j) => (p[0] * g[0] + p[1] * g[1] > f.outline[b][0] * g[0] + f.outline[b][1] * g[1] ? j : b), 0)); } f.outline.forEach((p, j) => { if (j % k === 0 || f.tips.has(j)) out.push(new THREE.Vector3(...G.apply(m, [p[0], p[1], f.w[1]]))); }); }); return out; }
  // una caja sin doblar puede ser mucho más larga que la parte: ese pasito se mira desde más lejos y los demás, de cerca
  const isLong = (C) => { if (C.long == null) { const d = (b) => Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]); C.long = C.bp.folds.some((h) => Math.abs(h.angle) > 40) && C.step >= 0 && C.fold === C.step && d(G.poseBox(C.bp, C.c.M, C.part.facets.map(() => G.I4()))) > 1.3 * W.diag; } return C.long; };
  const viewKey = (cur) => { const fo = W.steps[cur].frame || W.steps[cur].focus; return (fo ? fo.join() : '') + (W.copies.some((C) => C.step === cur && isLong(C)) ? '|' + cur : '') + (underAt(cur) ? '|u' : ''); };
  function blockPts(cur) {
    const fo = W.steps[cur].frame || W.steps[cur].focus, key = (fo ? fo.join() : '') + (W.copies.some((C) => C.step === cur && isLong(C)) ? '|' + cur : ''); W.bp = W.bp || new Map(); if (W.bp.has(key)) return W.bp.get(key); const P = [], away = (L, C, d, k) => { for (const p of L) P.push(p, p.clone().add(new THREE.Vector3(d[0] * k, d[1] * k, d[2] * k))); };
    for (const C of W.copies) {
      if (C.ctx || (fo && !fo.includes(C.id))) continue; const on = posePts(C, C.c.M, G.facetMatrices(C.bp, 1), []); if (C.host && C.step >= 0) posePts(C, homeAt(C, C.step), G.facetMatrices(C.bp, 1), on);
      if (C.arr != null) away(on, C, C.adir, comeAway()); else if (C.step >= 0) { if (C.bp.folds.length && C.fold === C.step && (!isLong(C) || C.step === cur)) for (const f of C.bp.folds.some((h) => Math.abs(h.angle) > 40) ? [0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9] : [0]) posePts(C, C.c.M, G.facetMatrices(C.bp, f), on); away(on, C, dirOf(C), stepAway(C)); } else P.push(...on);      // (también plana y a medio doblar)
      if (C.step >= 0 && C.fold > C.step) away(posePts(C, C.c.M, C.part.facets.map(() => G.I4()), []), C, dirOf(C), stepAway(C));
      if (C.step >= 0 && C.fold > C.step) for (const f of [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.85]) posePts(C, C.c.M, G.facetMatrices(C.bp, f), P);
    }
    for (const x of W.extras) if (!x.m.userData.prop && !(fo && !(x.own && fo.includes(x.own.id)))) { const ex = x.e.explode || [0, 0, 0], n = Math.hypot(...ex); away(boxPts(x.m.geometry.boundingBox), null, n > 1 && x.step >= 0 ? ex.map((v) => v / n) : [0, 0, 0], W.approach); }
    W.bp.set(key, P); return P;
  }
  const blockDrop = () => { const cur = S.step - 1, fo = W.steps[cur].frame || W.steps[cur].focus, key = fo ? fo.join() : ''; W.bdrop = W.bdrop || new Map(); if (!W.bdrop.has(key)) { let z = Infinity; W.steps.forEach((s, i) => { const f = s.frame || s.focus; if ((f ? f.join() : '') === key) for (const p of blockPts(i)) z = Math.min(z, p.z); }); W.bdrop.set(key, W.floor - 0.4 - z + 6); } return W.bdrop.get(key); };      // el suelo, justo debajo de la parte
  function measureBar() { const n = S.step, m = S.mode; let h = 0; S.mode = 'step'; for (let i = 1; i <= W.steps.length; i++) { S.step = i; paintBar(true); h = Math.max(h, ui.bottom.offsetHeight); } S.step = n; S.mode = m; W.barH = h; W.barW = view.el.clientWidth; }
  // sitio de una pieza en el pasito «cur»: si va pegada a una cara todavía abierta (un taco del extradós), allí
  const homeAt = (C, cur) => (C.host && C.host.C.fold > cur && C.host.C.step <= cur ? G.mul(G.mul(C.host.C.c.M, G.facetMatrices(C.host.C.bp, 0)[C.host.k]), G.mul(C.host.back, C.c.M)) : C.c.M);
  function blockCam() { const cur = S.step - 1, k = [cur, view.el.clientWidth, view.el.clientHeight, freeRect().h | 0].join(); if (!W.bcam || W.bcam.k !== k) W.bcam = { k, v: framing(blockPts(cur), DIR[underAt(cur) ? 'under' : 'iso']) }; return W.bcam.v; }
  /* ¿se ve lo nuevo desde «eye»? parte visible (0..1) y qué piezas lo tapan. Se mira ya puesto en su sitio */
  function sight(cur, eye) {
    const st = W.steps[cur], N = W.copies.filter((C) => (C.step === cur || C.arr === cur) && !C.ctx), F = [], P = []; if (!N.length) return null; const mine = new Set(N);
    for (const C of W.copies) { if (mine.has(C) || C.ctx || C.step > cur || (st.focus && !st.focus.includes(C.id)) || (C.tool && !toolStays(C, cur)) || waits(C, cur)) continue; const ms = G.facetMatrices(C.bp, cur >= C.fold ? 1 : 0); C.part.facets.forEach((f, i) => { const m = G.inv(G.mul(homeAt(C, cur), ms[i])); F.push({ C, m, e: G.apply(m, eye), f, w: (f.w[0] + f.w[1]) / 2 }); }); }
    for (const C of N) { const ms = G.facetMatrices(C.bp, cur >= C.fold ? 1 : 0); C.part.facets.forEach((f, i) => { const m = G.mul(homeAt(C, cur), ms[i]), n = f.outline.length, c = f.outline.reduce((a, p) => [a[0] + p[0] / n, a[1] + p[1] / n], [0, 0]), k = Math.max(1, Math.floor(n / 6)); for (const p of [c, ...f.outline.filter((_, j) => j % k === 0).map((p) => [c[0] + (p[0] - c[0]) * 0.75, c[1] + (p[1] - c[1]) * 0.75])]) if (BK.inRing(f.outline, p[0], p[1])) P.push(G.apply(m, [p[0], p[1], (f.w[0] + f.w[1]) / 2])); }); }
    const q0 = P.length > 220 ? P.filter((_, i) => i % Math.ceil(P.length / 220) === 0) : P, by = q0.map((p) => { const D = Math.hypot(p[0] - eye[0], p[1] - eye[1], p[2] - eye[2]), lim = 1 - W.t * 1.7 / D, o = new Set(); for (const q of F) { const b = G.apply(q.m, p), k = (q.w - q.e[2]) / ((b[2] - q.e[2]) || 1e-9); if (k <= 0 || k >= lim || o.has(q.C.id)) continue; const x = q.e[0] + (b[0] - q.e[0]) * k, y = q.e[1] + (b[1] - q.e[1]) * k; if (BK.inRing(q.f.outline, x, y) && !(q.f.holes || []).some((h) => BK.inRing(h, x, y))) o.add(q.C.id); } return o; });
    const frac = (see) => by.filter((o) => [...o].every((id) => see.has(id))).length / Math.max(1, by.length), see = new Set(), f0 = frac(see);
    if (f0 < 0.5) for (let it = 0; it < 14 && frac(see) < 0.75; it++) { const n = new Map(); for (const o of by) for (const id of o) if (!see.has(id)) n.set(id, (n.get(id) || 0) + 1 / o.size); if (!n.size) break; see.add([...n].sort((a, b) => b[1] - a[1])[0][0]); }
    return { frac: f0, see, now: frac(see) };
  }
  function underAt(cur) {                                             // desde abajo sólo si de verdad hace falta
    W.und = W.und || new Map(); if (W.und.has(cur)) return W.und.get(cur); const st = W.steps[cur], d = st.dir || [0, 0, 1]; let v = !!st.bench || (d[2] < -0.5 && ![st.copies, st.moves, st.folds].some((q) => (q || []).length));      // (los servos: ninguna pieza, y se meten por debajo)
    if (!v && d[2] < -0.5) { const P = blockPts(cur), a = sight(cur, framing(P, DIR.iso).p.toArray()), b = a && a.frac < 0.35 && sight(cur, framing(P, DIR.under).p.toArray()); v = !!b && b.frac > a.frac + 0.35; }
    W.und.set(cur, v); return v;
  }
  function lookThrough() { const was = S.see; S.see = null; if (W && S.block && S.mode === 'step' && !S.solo) { const q = sight(S.step - 1, (S.camAuto ? wantCam().p : view.camera.position).toArray()); if (q && q.see.size) S.see = q.see; } return (was ? [...was].join() : '') !== (S.see ? [...S.see].join() : ''); }
  function pieceCam(v) {                                              // plancha → mesa → mesa y avión → su sitio
    const C = W.byId.get(S.piece); if (!C) return masterCam(3); const key = [C.id, view.el.clientWidth, view.el.clientHeight].join();
    if (!W.pk || W.pk.key !== key) {
      const T = { ...C.c, M: G.moved(C.c.M, [0, 0, W.tall]) }, o = { layout: W.layout }, table = [], box = (M, m) => corners(G.poseBox(C.bp, M, m), table), flat = C.part.facets.map(() => G.I4());
      box(G.copyMatrix(C.bp, T, 1, { ...o, mats: flat }), flat); for (const f of [0.5, 1]) { const m = G.facetMatrices(C.bp, f); box(G.copyMatrix(C.bp, T, 1, { ...o, mats: m }), m); }
      const b = C.mount, big = Math.max(b[3] - b[0], b[4] - b[1], b[5] - b[2]), pad = Math.max(big * 0.35, W.diag * 0.12), at = corners([b[0] - pad, b[1] - pad, b[2] - pad * 0.5 + W.tall, b[3] + pad, b[4] + pad, b[5] + pad * 0.5 + W.tall]);
      const i = C.c.sheet.i, s = (W.data.sheets || [])[i], L = W.layout.at[i], bed = s && L ? corners([L[0], L[1], L[2], L[0] + +s.w, L[1] + +s.h + 24, L[2] + 6]) : table;
      W.pk = { key, k: [framing(bed, DIR.bed), framing(table, DIR.fold), framing([...table, ...at], [-0.6, -1, 0.8]), framing(at, dirOf(C)[2] < -0.5 ? DIR.under : DIR.iso)] };
    }
    const k = W.pk.k, mix = (a, b, t) => ({ p: a.p.clone().lerp(b.p, t), q: a.q.clone().lerp(b.q, t) });
    return v <= 1 ? mix(k[0], k[1], ease(v)) : v <= 2 ? mix(k[1], k[1], 0) : v <= 2.5 ? mix(k[1], k[2], ease((v - 2) / 0.45)) : mix(k[2], k[3], ease((v - 2.5) / 0.45));
  }
  function wantCam() {
    if (S.solo) { const C = W.byId.get(S.solo.id), M = soloPose(C), b = new THREE.Box3(); for (const f of [0, 0.25, 0.5, 0.75, 1]) { const m = G.facetMatrices(C.bp, f), q = G.poseBox(C.bp, M, m), z = W.floor - q[2]; b.expandByPoint(new THREE.Vector3(q[0], q[1], W.floor)).expandByPoint(new THREE.Vector3(q[3], q[4], q[5] + z)); } return framing(boxPts(b.expandByScalar(6)), DIR.solo); }
    if (S.mode === 'step' && S.block) return blockCam();
    if (S.mode === 'step') { const d = stepNow().dir || [0, 0, 1]; return framing(boxPts(stepBox()), d[2] < -0.5 ? DIR.under : DIR.iso); }
    return S.mode === 'piece' ? pieceCam(S.v) : masterCam(S.stage);
  }
  let fly = null;
  function aim(ms = 520) { if (!W || !S.camAuto) return; view.cancelFlight(); fly = calm() || !ms ? null : { t: 0, ms, p: view.camera.position.clone(), q: view.orbit.target.clone() }; if (!fly) setCam(wantCam()); kick(); }
  function setCam(k) { view.camera.position.copy(k.p); view.orbit.target.copy(k.q); view.orbit.update(); }
  function camTick(dt) {
    if (!S.camAuto) { fly = null; return; }
    if (fly) { fly.t += dt * 1000; const u = ease(fly.t / fly.ms), k = wantCam(); setCam({ p: fly.p.clone().lerp(k.p, u), q: fly.q.clone().lerp(k.q, u) }); if (fly.t >= fly.ms) fly = null; } else if (S.mode !== 'step' && !S.solo) setCam(wantCam());
  }
  const mine = () => { if (S.open) { S.camAuto = false; fly = null; } };                // el usuario mueve la cámara: deja de acompañar
  view.renderer.domElement.addEventListener('wheel', mine, { passive: true });

  // ------------------------------------------------------------------ animación (el bucle sólo corre mientras algo se mueve)
  let raf = 0, last = 0, boxT = 0;
  function kick() { if (!raf && S.open) { last = performance.now(); raf = requestAnimationFrame(tick); } }
  const toward = (v, to, d) => (Math.abs(to - v) <= d ? to : v + Math.sign(to - v) * d);
  function tick(now) {
    raf = 0; if (!S.open || !W) return;
    const dt = Math.max(0, Math.min(0.06, (now - last) / 1000)), fast = calm(); last = now; let on = false;
    const go = (o, k, to, rate) => { if (o[k] === to) return; o[k] = fast ? to : toward(o[k], to, rate * dt); on = true; };
    if (S.mode === 'master' && (S.playing || S.stage !== S.stageTo)) { go(S, 'stage', S.stageTo, 0.36 * S.speed / (S.stage > 2 || (S.stage === 2 && S.stageTo > 2) ? Math.max(1, W.steps.length / 7) : S.stage >= 1 && S.stageTo > 1 ? Math.max(1, W.steps.length / 16) : 1)); if (S.stage === S.stageTo) S.playing = false; paintBar(); }
    if (S.v !== S.vTo) { go(S, 'v', S.vTo, 0.5 * S.speed); paintBar(); }
    if (S.u !== S.uTo) { go(S, 'u', S.uTo, (S.block ? 0.42 : 0.32) * S.speed); paintBar(); }
    else if (S.autoStep) { S.hold = (S.hold || 0) + dt; on = true; if (S.hold > 1.1 / S.speed) { S.hold = 0; if (S.step < W.steps.length) gotoStep(S.step + 1, true); else { S.autoStep = false; paintBar(); } } }
    if (S.sep !== S.sepTo) go(S, 'sep', S.sepTo, 2.2);
    if (S.blendK > 0) go(S, 'blendK', 0, 1.7);
    for (const C of W.copies) { if (C.ovTo != null) { go(C, 'ov', C.ovTo, 0.75 * S.speed); if (C.ov === C.ovTo) { C.ovTo = null; if (C.ovEnd) { C.ov = null; C.ovEnd = false; } } } if (C.pull !== C.pullTo) go(C, 'pull', C.pullTo, 2.2); }
    if (S.solo) {
      for (const k of Object.keys(S.solo.to)) { go(S.solo.h, k, S.solo.to[k], 0.85 * S.speed); if (S.solo.h[k] === S.solo.to[k]) delete S.solo.to[k]; }
      go(S.solo, 'cut', S.solo.cutTo, 1.6);
      if (S.solo.seq && !Object.keys(S.solo.to).length) { S.solo.wait = (S.solo.wait || 0) + dt; on = true; if (S.solo.wait > 0.45 / S.speed) { S.solo.wait = 0; if (!foldNext()) { S.solo.seq = false; paintSide(); } } }
      soloSync();
    }
    if (fly) on = true;
    apply(); camTick(dt);
    if (now - boxT > 240 || !on) { boxT = now; shadow(); }
    view.req(); S.moving = on;
    if (on) { occ = null; raf = requestAnimationFrame(tick); } else { paintBar(); later(); }
  }
  function refresh() { if (S.open && W) { apply(); shadow(); view.req(); kick(); } }
  function shadow() {
    const b = proxy.geometry.boundingBox.makeEmpty(), q = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
    for (const C of W.copies) if (C.M && !C.ctx) G.poseBox(C.bp, C.M, C.fm, q);
    if (q[0] < q[3]) b.set(new THREE.Vector3(q[0], q[1], q[2]), new THREE.Vector3(q[3], q[4], q[5])); else b.copy(W.span);
    if (proxy.parent !== view.G.alt) view.G.alt.add(proxy);
    view.fitShadow();
  }
  function blendFrom() { if (!W || calm()) return; for (const C of W.copies) C.blend = C.M ? { M: C.M, a: C.a } : null; for (const x of W.extras) x.from = x.M || null; S.blendK = 1; }

  // ------------------------------------------------------------------ acciones
  const loose = () => W.copies.some((C) => C.ov != null || C.pull);        // ¿hay algo movido a mano?
  const home0 = () => { for (const C of W.copies) { C.ov = null; C.ovTo = null; C.ovEnd = false; C.pull = C.pullTo = 0; } };      // cada pieza, a lo que le toca (la transición la hace blendFrom)
  function setStage(s, animate = false) {
    s = Math.max(0, Math.min(3, +s || 0)); if (S.solo) closeSolo(true);
    if (S.mode !== 'master') { S.mode = 'master'; blendFrom(); paintAll(); }
    if (loose()) blendFrom(); S.joint = null; S.playing = false; S.stageTo = s; if (!animate || calm()) S.stage = s; home0();
    paintBar(); paintCard(); refresh();
  }
  function play() {
    if (S.mode === 'piece') { if (S.v !== S.vTo) S.vTo = S.v; else if (S.v >= 3) gotoPiece(S.piece); else { S.camAuto = true; if (calm()) S.v = S.vTo = Math.floor(S.v + 1.0001); else S.vTo = 3; } paintBar(); refresh(); return; }
    if (S.mode === 'step' && !S.chain) { S.autoStep = false; if (S.u !== S.uTo) S.uTo = S.u; else if (S.u >= 1) { gotoStep(S.step); return; } else S.uTo = 1; paintBar(); kick(); return; }      // sólo este paso
    if (S.mode === 'step') { S.autoStep = !S.autoStep; S.hold = 0; if (S.autoStep) { if (S.step >= W.steps.length && S.u >= 1) gotoStep(1, true); else if (S.u >= 1) gotoStep(S.step + 1, true); } paintBar(); kick(); return; }
    if (S.playing || S.stage !== S.stageTo) { S.playing = false; S.stageTo = S.stage; paintBar(); return; }
    if (calm()) { setStage(S.stage >= 3 ? 0 : Math.floor(S.stage + 1.0001)); return; }
    if (S.stage >= 3) S.stage = 0;
    if (loose()) blendFrom(); home0();
    S.joint = null; S.camAuto = true; S.stageTo = Math.min(3, Math.floor(S.stage + 1.0001)); S.playing = true; paintBar(); paintCard(); kick();      // hasta la próxima parada («Armar todo» va hasta el final)
  }
  function gotoStep(n, animate = true) {
    if (S.solo) closeSolo(true);
    if (!W.steps.length) return;
    const was = S.mode; S.mode = 'step'; S.step = Math.max(1, Math.min(W.steps.length, Math.round(n) || 1)); S.joint = null; S.picked = null; S.moreJ = false;
    if (was !== 'step' || animate) blendFrom(); home0(); if (was !== 'step') paintAll();      // (siempre con transición: al pulsar «Siguiente» a medias nada salta)
    S.uTo = 1; S.u = animate && !calm() ? 0 : 1; S.camAuto = true; lookThrough(); keepAt(); paintBar(); paintCard(); aim(was === 'step' ? 620 : 700); refresh();
  }
  // una pieza, la que se quiera: de la plancha a su sitio
  const order = () => W.order || (W.order = W.copies.slice().sort((a, b) => a.step - b.step || (a.part.num || 0) - (b.part.num || 0)));
  function gotoPiece(id, animate = true) {
    const C = W.byId.get(id) || W.copies.find((c) => c.part.id === id) || order().find((c) => !c.tool) || order()[0]; if (!C) return null; if (S.solo) closeSolo(true);
    blendFrom(); S.mode = 'piece'; S.piece = C.id; S.playing = S.autoStep = false; S.joint = null; S.picked = null; S.hidden.delete(C.id); home0();
    S.v = 0; S.vTo = animate && !calm() ? 3 : 0; S.camAuto = true; paintAll(); aim(700); refresh(); return C.id;
  }
  function nextPiece(d) { const L = order(), i = L.findIndex((c) => c.id === S.piece); gotoPiece(L[(i + d + L.length) % L.length].id); }
  function setLetters(on) { if (S.mode === 'master' && !S.solo) S.letters = !!on; else S.lettersStep = !!on; saveView(); paintLetters(); refresh(); }
  function saveView() { lsSet(LS_VIEW, { speed: S.speed, letters: S.letters, lettersStep: S.lettersStep, chain: S.chain }); }
  function loadView() { const v = lsGet(LS_VIEW, null); if (!v) return; if (SPEEDS.some((x) => x[0] === v.speed)) S.speed = v.speed; S.letters = !!v.letters; S.lettersStep = v.lettersStep !== false; S.chain = !!v.chain; }
  function setMode(m) { if (m === S.mode) return; S.autoStep = false; if (m === 'step') gotoStep(S.step, true); else if (m === 'piece') gotoPiece(S.picked || S.piece); else { if (S.solo) closeSolo(true); S.mode = 'master'; S.joint = null; blendFrom(); S.stage = S.stageTo = 3; S.playing = false; S.camAuto = true; paintAll(); aim(700); refresh(); } }
  function setSep(x, animate = false) { S.sepTo = clamp01(+x || 0); if (!animate || calm()) S.sep = S.sepTo; if (S.sepTo > 0 && S.mode === 'master' && !S.solo && S.stage < 3) { S.stage = S.stageTo = 3; S.playing = false; paintBar(); } ui.sep.value = Math.round(S.sepTo * 100); paintSep(); refresh(); }
  function setGlue(on) { S.glue = !!on; ui.glue.classList.toggle('on', S.glue); ui.glue.setAttribute('aria-pressed', S.glue); ui.legend.hidden = !S.glue; refresh(); }
  // unión elegida: enciende las dos piezas y lo dice
  function pickJoint(id) {
    const x = id && W.joints.find((q) => q.j.id === id); S.joint = x ? x.j.id : null;
    if (x) { if (S.solo) closeSolo(true); S.picked = null; if (ui.wood) { if (x.step !== S.step - 1) { const q = x.j.id; gotoStep(x.step + 1); S.joint = q; } } else if (S.mode === 'step' && x.step > S.step - 1) { S.mode = 'master'; S.stage = S.stageTo = 3; paintAll(); } else if (S.mode === 'master' && S.stage < 1) { S.stage = S.stageTo = 1; } for (const e of x.ends) S.hidden.delete(e.C.id); }
    paintBar(); paintCard(); refresh();
  }
  const jointText = (j) => `${j.letter}: ${j.what}, ${(GLUE[j.kind] || [j.kind])[0].toLowerCase()}${j.len_mm > 0 ? `, ${fmt(j.len_mm)} mm` : ''}`;
  function pickCopy(id) { S.picked = id && W.byId.has(id) ? id : null; if (S.picked) S.joint = null; paintCard(); refresh(); }
  const isFlat = (C) => (C.ov != null ? C.ov : S.mode === 'master' && S.stage < 1.5 ? 0 : 1) < 0.5;
  function foldCopy(C, f, animate = true) { if (!C.bp.folds.length) return; const auto = S.mode === 'master' && S.stage < 1.5 ? 0 : 1; if (C.ov == null) C.ov = auto; C.ovEnd = f === auto; if (animate && !calm()) C.ovTo = f; else { C.ov = C.ovEnd ? null : f; C.ovTo = null; } paintCard(); refresh(); }
  function pullCopy(C, on) { C.pullTo = on ? 1 : 0; if (calm()) C.pull = C.pullTo; paintCard(); paintBar(); refresh(); }
  function hide(id) { S.hidden.add(id); if (S.picked === id) S.picked = null; paintCard(); paintBar(); refresh(); }
  function showAll() { S.hidden.clear(); for (const C of W.copies) C.pullTo = 0; S.joint = null; paintCard(); paintBar(); refresh(); }

  // ------------------------------------------------------------------ mesa de trabajo de UNA pieza
  function groupsOf(C) {                                              // pliegues por turnos: los del mismo «order» van juntos
    const m = new Map(); for (const h of C.bp.seq.slice().sort((a, b) => (a.order || 0) - (b.order || 0))) { const k = h.kind === 'hinge' ? 'm' + h.id : h.order || 0; if (!m.has(k)) m.set(k, { hinges: [], pos: [0, 0, 0] }); m.get(k).hinges.push(h); }
    return [...m.values()].map((g) => ({ ...g, kind: g.hinges[0].kind, angle: g.hinges.reduce((a, h) => a + Math.abs(h.angle || 0), 0) / (g.hinges[0].kind === 'curve' ? 1 : g.hinges.length), move: g.hinges[0].kind === 'hinge' }));
  }
  function openSolo(id) {
    const C = W.byId.get(id) || W.copies.find((c) => c.part.id === id); if (!C) return null;
    if (S.solo && S.solo.id === C.id) return C.id;
    S.playing = false; S.autoStep = false; S.stageTo = S.stage; S.uTo = S.u; blendFrom();
    const h = {}; for (const x of C.bp.seq) h[x.id] = 0;
    S.solo = { id: C.id, h, to: {}, move: {}, groups: groupsOf(C), active: 0, cut: 0, cutTo: 0 }; S.joint = null; S.picked = null; S.hidden.delete(C.id); S.camBack = S.camAuto; S.camAuto = true;
    soloSync(); paintAll(); aim(650); refresh(); return C.id;
  }
  function closeSolo(quiet) { if (!S.solo) return; blendFrom(); const id = S.solo.id; S.solo = null; dropHot(); S.camAuto = true; S.picked = quiet ? null : id; paintAll(); if (!quiet) aim(650); refresh(); }
  const soloF = () => { const L = S.solo.groups.filter((g) => !g.move); return L.length ? L.reduce((a, g) => a + (S.solo.h[g.hinges[0].id] || 0), 0) / L.length : 0; };
  function soloSync() {
    const s = S.solo; let ch = false;
    s.groups.forEach((g) => { const d = !g.move && g.hinges.every((h) => s.h[h.id] >= 0.999); if (d !== !!g.done) { g.done = d; ch = true; } });
    if (ui && ui.sf) { ui.sf.value = soloF(); rng(ui.sf); const o = ui.side.querySelector('#fd-sfv'); if (o) o.textContent = `${Math.round(soloF() * 100)} %`; }
    if (ch && ui) paintRows();
  }
  function soloFold(f, animate = false) {                             // deslizador propio: los pliegues van por turnos
    const s = S.solo, L = s.groups.filter((g) => !g.move), n = L.length; s.seq = false; s.to = {};
    L.forEach((g, i) => { const v = clamp01(f * n - i); for (const h of g.hinges) if (animate && !calm()) s.to[h.id] = v; else s.h[h.id] = v; });
    if (n) { s.cutTo = clamp01(f * n / 0.18); if (!animate) s.cut = s.cutTo; }
    const k = L.findIndex((g, i) => clamp01(f * n - i) < 0.999); s.active = k < 0 ? -1 : s.groups.indexOf(L[k]); soloSync(); paintRows(); refresh();
  }
  function foldNext() {
    const s = S.solo, i = s.groups.findIndex((g) => !g.move && g.hinges.some((h) => (s.to[h.id] ?? s.h[h.id]) < 0.999)); if (i < 0) { s.active = -1; paintRows(); return false; }
    s.active = i; s.cutTo = 1; for (const h of s.groups[i].hinges) { if (calm()) s.h[h.id] = 1; else s.to[h.id] = 1; } soloSync(); paintRows(); refresh(); return true;
  }
  function toggleGroup(i) { const s = S.solo, g = s.groups[i]; if (!g) return; s.active = i; s.seq = false; if (!g.move) { const v = g.hinges.every((h) => (s.to[h.id] ?? s.h[h.id]) > 0.5) ? 0 : 1; for (const h of g.hinges) if (calm()) s.h[h.id] = v; else s.to[h.id] = v; } soloSync(); paintRows(); refresh(); }

  // ------------------------------------------------------------------ interfaz
  let ui = null;
  const rng = (r) => r.style.setProperty('--pct', `${((+r.value - +r.min) / ((+r.max - +r.min) || 1) * 100).toFixed(1)}%`);
  function buildUi() {
    const el = document.createElement('div'); el.className = 'fold'; el.id = 'foldlab'; el.hidden = true;
    el.innerHTML = `
      <div class="fd-top"><b class="fd-t">Armar paso a paso</b>
        <button type="button" data-f="blocks" id="fd-blocks" ${tip('Un ala, el cuerpo… y al final se juntan')} aria-label="Conjuntos">${ic('bloque')}<span>Conjuntos</span></button><div class="fd-seg" role="group" aria-label="Modo"><button type="button" data-f="master" ${tip('De las planchas al avión montado')} aria-label="Avión">${ic('avion')}<span data-s="Avión">Avión</span></button><button type="button" data-f="piece" ${tip('Cómo se hace una sola pieza')} aria-label="Piezas">${ic('doblar')}<span data-s="Piezas">Piezas</span></button><button type="button" data-f="step" ${tip('El orden de armado, de uno en uno')} aria-label="Pasos">${ic('pasos')}<span data-s="Pasos">Pasos</span></button></div><span class="grow"></span>
        <label class="fd-sep" data-tip="Despiece: aleja las piezas montadas">${ic('separar')}<span class="vh">Despiece</span><input type="range" id="fd-sep" min="0" max="100" step="1" value="0" aria-label="Despiece"><output>0 %</output></label>
        <button type="button" data-f="glue" id="fd-glue" aria-label="Pegamento" class="on" aria-pressed="true" data-tn="Pegamento" data-tip="Dónde se pega cada pieza">${ic('pegamento')}<span>Pegamento</span></button>
        <button type="button" data-f="letters" id="fd-letters" aria-label="Letras" aria-pressed="false" data-tn="Letras" data-tip="Van juntas las dos piezas con la misma letra">${ic('letras')}<span>Letras</span></button>
        <button type="button" data-f="fit" ${tip('', { n: 'Encuadrar' })}>${ic('encuadrar')}</button>
        <button type="button" data-f="guide" ${tip('Un dibujo por paso, para imprimir', { n: 'Guía de armado (PDF)' })}>${ic('guia')}<span>Guía de armado (PDF)</span></button>
        <button type="button" data-f="help" ${tip('', { n: 'Ayuda' })}>${ic('ayuda')}</button>
        <button type="button" data-f="close" class="fd-x" ${tip('Vuelve al taller', { n: 'Salir', k: 'Esc' })}>${ic('cerrar')}<span>Salir</span></button></div>
      <div class="fd-legend" id="fd-legend"></div>
      <div class="fd-side" id="fd-side" hidden></div>
      <div class="fd-help" hidden></div>
      <div class="fd-parts" id="fd-parts" hidden></div>
      <div class="fd-bottom" id="fd-bottom"></div>
      <div class="fd-menu" id="fd-menu" role="menu" hidden></div>
      <div class="fd-tip" hidden></div>
      <div class="fd-load" hidden></div>`;
    view.el.append(el); const q = (s) => el.querySelector(s);
    ui = { el, top: q('.fd-top'), bottom: q('.fd-bottom'), side: q('.fd-side'), legend: q('.fd-legend'), menu: q('.fd-menu'), tip: q('.fd-tip'), load: q('.fd-load'), help: q('.fd-help'), sep: q('#fd-sep'), glue: q('#fd-glue'), letters: q('#fd-letters'), parts: q('#fd-parts'), blocks: q('#fd-blocks') }; loadView();
    ui.help.innerHTML = `<div class="fd-h"><b>Ayuda</b><button type="button" class="x" data-f="help" aria-label="Cerrar">${ic('cerrar')}</button></div>
      <p><b>Conjuntos:</b> un ala con su larguero y sus costillas, el cuerpo, una rueda… Al final se juntan.</p>
      <p><b>Avión:</b> la barra de abajo va de la plancha al avión montado.</p>
      <p><b>Piezas</b>: cómo se hace una sola. <b>Pasos:</b> el orden de armado.</p>
      <p><b>Letras:</b> van juntas las dos piezas con la misma letra. Apagadas, salen sólo las de la pieza que toques.</p>
      <p><b>Tocar una pieza:</b> verla sola, desdoblarla o saber con qué se pega. Clic derecho o dedo mantenido: menú.</p>
      <p><i style="background:#f4f1ea"></i> papel <i style="background:#f0b25a"></i> espuma <i style="background:#f07a34"></i> corte abierto <i style="background:#b06be0"></i> tira que se quita</p>
      <p><b>Líneas:</b> <i style="background:#1f6fe0"></i> marca y dobla <i style="background:#8c1abf"></i> tira <i style="background:#d6332b"></i> bisel, como en el plano.</p>
      <details class="fd-gloss"><summary>Glosario</summary><p><b>Cuaderna:</b> pared que va cruzada dentro del cuerpo. <b>Costilla:</b> la que da la forma al ala por dentro. <b>Larguero:</b> la viga que recorre el ala. <b>Borde de ataque:</b> el de delante. <b>Cara de abajo (intradós)</b> y <b>cara de arriba (extradós)</b>. <b>Horn o cuerno:</b> la palanquita que mueve un mando. <b>Matar el canto a 45°:</b> cortar en diagonal el borde de la espuma.</p></details>
      <details class="fd-gloss" id="fd-notes" hidden></details>
      <p class="muted">La piel curva del ala se dibuja en franjas rectas. La real se curva suave.</p>`;
    ui.foamHelp = ui.help.innerHTML;
    el.addEventListener('click', onClick); el.addEventListener('input', onInput); el.addEventListener('change', onChange);
    el.addEventListener('contextmenu', (e) => e.preventDefault());
    el.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.closest('[data-j],[data-hg]')) e.target.click(); });
    new ResizeObserver(() => { legendAt(); if (S.open && W) { W.keys = null; W.bdrop = W.bp = W.bcam = null; if (S.block && W.barW !== view.el.clientWidth) measureBar(); if (S.camAuto) aim(0); refresh(); } }).observe(view.el);
  }
  // cada forma de hacer el avión, con sus botones: en balsa sólo se va paso a paso
  function dress() {
    const T = words(), w = !!T; ui.guide = H.guide ? H.guide() : '/api/plane/foam/guide'; ui.wood = w; ui.el.classList.toggle('wood', w);
    ui.el.querySelector('.fd-t').textContent = w ? T.title : 'Armar paso a paso'; ui.blocks.hidden = w; ui.el.querySelector('.fd-seg').hidden = w; ui.top.querySelector('[data-f=guide]').hidden = !ui.guide;
    const h = w ? `<div class="fd-h"><b>Ayuda</b><button type="button" class="x" data-f="help" aria-label="Cerrar">${ic('cerrar')}</button></div>${T.help}<details class="fd-gloss" id="fd-notes" hidden></details>` : ui.foamHelp;
    if (ui.dressed !== h) { ui.dressed = h; ui.help.innerHTML = h; }
  }
  function onClick(e) {
    const j = e.target.closest('[data-j]'); if (j) { pickJoint(j.dataset.j === S.joint ? null : j.dataset.j); return; }
    const hg = e.target.closest('[data-hg]'); if (hg && !e.target.closest('input')) { toggleGroup(+hg.dataset.hg); return; }
    const b = e.target.closest('[data-f]'); if (!b || b.disabled) return;
    const a = b.dataset.f, C = W && W.byId.get(b.dataset.id || S.picked || (S.solo && S.solo.id));
    if (!ui.menu.hidden && ui.menu.contains(b)) closeMenu();
    if (a === 'close') close(); else if (a === 'retry') load(true); else if (a === 'help') ui.help.hidden = !ui.help.hidden;
    if (!W || S.loading) return;
    if (a === 'blocks') { showParts(ui.parts.hidden); return; }
    if (a === 'block') { openBlock(b.dataset.b || null); return; }
    if (a === 'whole') { openBlock(null); return; }
    if (a === 'finish') { finishBlock(); return; }
    if (a === 'master' || a === 'step' || a === 'piece') setMode(a);
    else if (a === 'letters') setLetters(!lettersOn());
    else if (a === 'watch' && C) gotoPiece(C.id);
    else if (a === 'more-j') { S.moreJ = true; paintBar(true); }
    else if (a === 'together') { for (const c of W.copies) c.pullTo = 0; paintCard(); paintBar(); refresh(); }
    else if (a === 'restart') { S.resumed = 0; gotoStep(1); }
    else if (a === 'chain') { S.chain = !S.chain; S.autoStep = false; saveView(); paintBar(true); }
    else if (a === 'glue') setGlue(!S.glue);
    else if (a === 'fit') { S.camAuto = true; W.keys = null; aim(450); refresh(); }
    else if (a === 'guide') guide(b);
    else if (a === 'play') play();
    else if (a === 'speed') { S.speed = SPEEDS[(SPEEDS.findIndex((x) => x[0] === S.speed) + 1) % SPEEDS.length][0]; saveView(); paintBar(); if (S.solo) paintSide(); }
    else if (a === 'stop') { S.camAuto = true; if (S.mode === 'piece') { S.vTo = +b.dataset.n; if (calm()) S.v = S.vTo; paintBar(); refresh(); } else setStage(+b.dataset.n, true); }
    else if (a === 'unfold-all') { S.camAuto = true; setSep(0, true); setStage(1, true); }
    else if (a === 'build-all') { S.camAuto = true; setStage(3, true); }
    else if (S.mode === 'piece' && (a === 'prev' || a === 'next')) nextPiece(a === 'next' ? 1 : -1);
    else if (a === 'prev') { S.autoStep = false; gotoStep(S.step - 1); } else if (a === 'next') { S.autoStep = false; gotoStep(S.step + 1); } else if (a === 'again') gotoStep(S.step);
    else if (a === 'showall') showAll();
    else if (a === 'unjoint') pickJoint(null);
    else if (a === 'unpick') pickCopy(null);
    else if (a === 'solo' && C) openSolo(C.id);
    else if (a === 'back') closeSolo();
    else if (a === 'fold' && C) foldCopy(C, isFlat(C) ? 1 : 0);
    else if (a === 'pull' && C) pullCopy(C, !C.pullTo);
    else if (a === 'mates' && C) { S.mates = true; pickCopy(C.id); }
    else if (a === 'plan' && C) { const id = C.part.id; close(); H.showPlan(id); }
    else if (a === 'hide' && C) hide(C.id);
    else if (a === 'one') { S.solo.seq = false; if (!foldNext()) { soloFold(0); foldNext(); } }
    else if (a === 'auto') { const s = S.solo; if (s.seq) s.seq = false; else { if (soloF() >= 0.999) soloFold(0); s.seq = true; s.wait = 1; } paintSide(); kick(); }
    else if (a === 'flat') soloFold(0, true);
    else if (a === 'cut') { S.solo.cutTo = S.solo.cutTo ? 0 : 1; if (calm()) S.solo.cut = S.solo.cutTo; paintSide(); refresh(); }
  }
  function onInput(e) {
    const t = e.target; if (t.type !== 'range' || !W) return; rng(t);
    if (t.id === 'fd-sep') setSep(+t.value / 100); else if (t.id === 'fd-v') { S.v = S.vTo = +t.value; paintBar(); refresh(); } else if (t.id === 'fd-stage') setStage(+t.value); else if (t.id === 'fd-u') { S.autoStep = false; S.u = S.uTo = +t.value; refresh(); }
    else if (t.id === 'fd-sf') soloFold(+t.value); else if (t.dataset.mv) { S.solo.move[t.dataset.mv] = +t.value; refresh(); }
  }
  function onChange(e) { const t = e.target; if (t.id === 'fd-psel') gotoPiece(t.value); else if (t.id === 'fd-done') setDone(S.step, t.checked); else if (t.id === 'fd-stepsel') { S.autoStep = false; gotoStep(+t.value); } }

  // pasos hechos: se recuerdan en el navegador por diseño
  const doneSet = () => new Set((lsGet(LS_DONE, {}) || {})[doneKey()] || []), doneKey = () => String(W.data.hash || S.key);
  function setDone(n, on) { const all = lsGet(LS_DONE, {}) || {}, s = doneSet(); if (on) s.add(n); else s.delete(n); delete all[doneKey()]; all[doneKey()] = [...s].sort((a, b) => a - b); const ks = Object.keys(all); while (ks.length > 40) delete all[ks.shift()]; lsSet(LS_DONE, all); paintBar(true); }

  function paintLetters() { const on = lettersOn(); ui.letters.classList.toggle('on', on); ui.letters.setAttribute('aria-pressed', on); }
  const legendAt = () => { if (ui && ui.top.offsetHeight) ui.legend.style.top = ui.top.offsetHeight + 7 + 'px'; };      // la barra de arriba puede ocupar dos filas
  function paintAll() { if (!ui) return; ui.el.dataset.m = S.solo ? 'solo' : S.mode; paintBlock(); legendAt(); paintLetters(); ui.el.querySelectorAll('.fd-seg button').forEach((b) => b.classList.toggle('on', b.dataset.f === S.mode)); paintLegend(); paintSide(); paintBar(true); }
  function paintSep() { ui.sep.parentElement.querySelector('output').textContent = `${Math.round(S.sepTo * 100)} %`; rng(ui.sep); }
  function paintLegend() { const k = [...new Set(W.joints.map((x) => x.j.kind))]; ui.legend.innerHTML = k.length ? `<b>Uniones</b>${Object.keys(GLUE).filter((x) => k.includes(x)).map((x) => `<span title="${esc(GLUE[x][2])}"><i style="background:${css(GLUE[x][1])}"></i>${esc(GLUE[x][0])}</span>`).join('')}` : ''; ui.legend.hidden = !S.glue || !k.length; legendOff(); }
  const legendOff = () => ui.legend.classList.toggle('off', S.mode === 'master' && !S.solo && S.stage <= 0.75);     // (sin pegamento a la vista no hace falta; guarda su sitio)
  const chip = (x, same) => `<button type="button" class="fd-j${S.joint === x.j.id ? ' on' : ''}" data-j="${esc(x.j.id)}" title="${esc(jointText(x.j))}"><b style="--k:${css((GLUE[x.j.kind] || GLUE.caliente)[1])}">${esc(x.j.letter || '•')}</b><span>${esc(chipText(x, same))}</span></button>`;
  // en un paso basta decir con qué se pega lo nuevo; si no hay nada nuevo (o las dos lo son), la frase entera
  const low = (t) => String(t).split(' · ')[0].replace(/^(.)/, (m) => m.toLowerCase());
  function chipText(x, same) { if (ui.wood) return x.j.what; const [a, b] = x.ends.map((e) => e.C), cur = S.step - 1, nu = (C) => C.step === cur || C.arr === cur; if (a === b) return x.j.what; if (nu(a) !== nu(b)) return `con ${low((nu(a) ? b : a).name)}`; return same ? x.j.what.slice(x.j.what.indexOf(' con ') + 1) : x.j.what; }
  let barSig = '';
  function paintBar(force) {                                          // barra de abajo (lo que cambia en cada fotograma se toca sin rehacer el HTML)
    if (!ui || !W) return;
    const run = S.mode === 'step' ? !!S.autoStep || S.u !== S.uTo : S.mode === 'piece' ? S.v !== S.vTo : S.playing || S.stage !== S.stageTo;
    const sig = [S.mode, S.solo ? 's' : '', S.mode === 'step' ? S.step : S.mode === 'piece' ? S.piece : '', run, S.speed, S.chain, S.hidden.size, W.copies.some((C) => C.pullTo)].join('|');
    ui.bottom.hidden = !!S.solo; if (S.solo) { barSig = ''; return; }
    if (force || sig !== barSig) {
      barSig = sig; const pl = `<button type="button" class="fd-play" data-f="play" aria-label="${run ? 'Pausa' : 'Reproducir'}">${ic(run ? 'pausa' : 'reproducir')}</button>`, sp = `<button type="button" data-f="speed" class="fd-sp" data-tip="Velocidad">${ic('rapido', 's')}<span>${(SPEEDS.find((x) => x[0] === S.speed) || SPEEDS[1])[1]}</span></button>`;
      ui.v = null;
      const hid = S.hidden.size ? `<button type="button" data-f="showall">${ic('ver', 's')}<span>Mostrar ocultas (${S.hidden.size})</span></button>` : W.copies.some((C) => C.pullTo) ? `<button type="button" data-f="together">${ic('juntar', 's')}<span>Juntar apartadas</span></button>` : '';
      if (S.mode === 'step') {
        const st = stepNow(), narrow = view.el.clientWidth < 620, done = doneSet(), js = W.joints.filter((x) => x.step === S.step - 1), uniq = st.quiet ? [] : [...new Map(js.map((x) => [x.j.letter + x.j.what, x])).values()], same = uniq.length > 1 && new Set(uniq.map((x) => x.j.what.split(' con ')[0])).size === 1, fit = !ui.wood || !narrow ? 4 : view.el.clientHeight < 700 ? 1 : 2, few = S.moreJ || uniq.length <= fit ? uniq : uniq.slice(0, Math.min(3, fit)), nums = [...new Set([...(st.copies || []), ...(st.bench || [])].map((id) => W.byId.get(id).part.num))], pl_ = placeOf([...(st.copies || []), ...(st.bench || [])].map((id) => W.byId.get(id))), total = W.steps.length;
        if (!nums.length) for (const id of st.folds || []) { const q = W.data.parts.find((p) => p.id === id); if (q) nums.push(q.num); }
        ui.bottom.innerHTML = `<div class="fd-row"><button type="button" class="fd-nav" data-f="prev" ${S.step <= 1 ? 'disabled' : ''} aria-label="Paso anterior">${ic('anterior')}</button>
          <div class="fd-st"><div class="fd-sh"><span class="fd-n">Paso ${S.step} de ${total}</span>${nums.length && nums.length < 4 ? nums.filter(Boolean).map((k) => `<i class="pnum" title="Número en el plano">${+k}</i>`).join('') : ''}<b>${esc(st.title)}</b></div><div class="fd-tx">${pl_ ? `<span class="fd-place">${esc(pl_)}</span> ` : ''}${esc(st.text || '')}${st.wait ? ` <em>${ic('reloj', 's in')} ${esc(st.wait)}</em>` : ''}${asideText()}</div></div>
          ${S.block && S.step >= W.steps.length ? `<button type="button" class="fd-nav primary done" data-f="finish">${ic('listo')}<b>Terminar</b></button>` : `<button type="button" class="fd-nav primary" data-f="next" ${S.step >= W.steps.length ? 'disabled' : ''} aria-label="Paso siguiente"><span>Siguiente</span>${ic('siguiente')}</button>`}</div>
          ${uniq.length ? `<div class="fd-js${S.moreJ ? ' all' : ''}"${ui.wood && narrow ? ' style="flex-wrap:wrap"' : ''}>${few.map((x) => chip(x, same)).join('')}${few.length < uniq.length ? `<button type="button" class="fd-more" data-f="more-j">y ${uniq.length - few.length} más</button>` : ''}</div>` : ''}
          <div class="fd-row fd-ctl">${pl}<input type="range" id="fd-u" min="0" max="1" step="0.002" aria-label="Avance del paso">${S.block ? (S.resumed === S.step && S.step > 1 ? `<button type="button" data-f="restart">${ic('repetir', 's')}<span>Volver al paso 1</span></button>` : '') : `<label class="fd-done"><input type="checkbox" id="fd-done" ${done.has(S.step) ? 'checked' : ''}> Hecho</label>`}
          <select id="fd-stepsel" aria-label="Ir a un paso">${W.steps.map((s, i) => `<option value="${i + 1}" ${i + 1 === S.step ? 'selected' : ''}>${i + 1} · ${esc(s.title)}${done.has(i + 1) ? ' (hecho)' : ''}</option>`).join('')}</select><button type="button" data-f="chain" class="${S.chain ? 'on' : ''}" aria-pressed="${S.chain}" data-tip="Pasa solo al paso siguiente">${ic('automatico', 's')}<span>Automático</span></button>${sp}${hid}</div>
          ${S.block ? `<div class="fd-prog"><i style="width:${(100 * S.step / total).toFixed(1)}%"></i></div>` : `<div class="fd-prog" title="${done.size} de ${total} pasos hechos"><i style="width:${(100 * [...done].filter((n) => n <= total).length / total).toFixed(1)}%"></i></div>`}`;
        ui.u = ui.bottom.querySelector('#fd-u'); ui.stage = null;
      } else if (S.mode === 'piece') {
        const C = W.byId.get(S.piece), st = W.steps[C.step] || {}, nm = (c) => `${c.part.num ? `${+c.part.num} · ` : ''}${esc(c.name)}${c.place ? ` → lado ${/derecho/.test(c.place) ? 'derecho' : 'izquierdo'}` : ''}`;
        ui.bottom.innerHTML = `<div class="fd-row"><button type="button" class="fd-nav" data-f="prev" aria-label="Pieza anterior">${ic('anterior')}</button>
          <div class="fd-st"><select id="fd-psel" aria-label="Elegir la pieza">${order().map((c) => `<option value="${esc(c.id)}" ${c === C ? 'selected' : ''}>${nm(c)}</option>`).join('')}</select><div class="fd-tx">${partHint(C)}${st.title ? ` Paso ${C.step + 1}: ${esc(st.title)}.` : ''}${C.place ? ` <span class="fd-place">${esc(placeOf([C]))}</span>` : ''}</div></div>
          <button type="button" class="fd-nav primary" data-f="next" aria-label="Pieza siguiente"><span>Siguiente</span>${ic('siguiente')}</button></div>
          <div class="fd-row">${pl}<div class="fd-track"><input type="range" id="fd-v" min="0" max="3" step="0.004" aria-label="De la plancha a su sitio"><div class="fd-stops">${STAGES.map((s, i) => `<button type="button" data-f="stop" data-n="${i}">${s[0]}</button>`).join('')}</div></div></div>
          <div class="fd-row fd-ctl"><span class="fd-say"></span><button type="button" data-f="solo" data-id="${esc(C.id)}">${ic('acercar', 's')}<span>Pliegues</span></button>${sp}</div>`;
        ui.v = ui.bottom.querySelector('#fd-v'); ui.stage = ui.u = null;
      } else {
        ui.bottom.innerHTML = `<div class="fd-row">${pl}<div class="fd-track"><input type="range" id="fd-stage" min="0" max="3" step="0.004" aria-label="De la plancha al avión"><div class="fd-stops">${STAGES.map((s, i) => `<button type="button" data-f="stop" data-n="${i}" title="${esc(s[1])}">${s[0]}</button>`).join('')}</div></div></div>
          <div class="fd-row fd-ctl"><span class="fd-say"></span>${hid}<button type="button" data-f="unfold-all">${ic('desdoblar', 's')}<span>Desdoblar todo</span></button><button type="button" data-f="build-all" class="primary">${ic('avion', 's')}<span>Armar todo</span></button>${sp}</div>`;
        ui.stage = ui.bottom.querySelector('#fd-stage'); ui.u = null;
      }
    }
    if (ui.stage) { if (document.activeElement !== ui.stage || S.playing || S.stage !== S.stageTo) ui.stage.value = S.stage; rng(ui.stage); const k = Math.round(S.stage); ui.bottom.querySelectorAll('.fd-stops button').forEach((b, i) => b.classList.toggle('on', i === k)); const say = ui.bottom.querySelector('.fd-say'), tx = Math.abs(S.stage - k) < 0.02 ? STAGES[k][1] : GOING[Math.floor(S.stage)]; if (say.textContent !== tx) say.textContent = tx; }
    if (ui.v) { ui.v.value = S.v; rng(ui.v); const k = Math.round(S.v), C = W.byId.get(S.piece), bends = C.bp.folds.length > 0; ui.bottom.querySelectorAll('.fd-stops button').forEach((b, i) => b.classList.toggle('on', i === k)); const say = ui.bottom.querySelector('.fd-say'), tx = Math.abs(S.v - k) < 0.02 ? ['En su plancha', 'Cortada', bends ? 'Doblada' : 'No se dobla', 'En su sitio'][k] : ['Recortando…', bends ? 'Doblando…' : 'No se dobla', 'A su sitio…'][Math.floor(S.v)]; if (say.textContent !== tx) say.textContent = tx; }
    if (ui.u) { ui.u.value = S.u; rng(ui.u); }
  }
  // piezas que en el plano llevan escrito el otro lado: se dice dónde van de verdad (lo sabe el servidor: copies[].place)
  function placeOf(L) {
    const q = [...new Map(L.filter((C) => C && C.place).map((C) => [C.name, C])).values()], sd = (C) => (/derecho/.test(C.place) ? 'derecho' : 'izquierdo'); if (!q.length) return '';
    if (q.length === 1) return `En el plano, «${q[0].name}»: ${q[0].place}.`;
    if (q.length === 2 && sd(q[0]) !== sd(q[1])) return `«${q[0].name}» va en el lado ${sd(q[0])} y «${q[1].name}», en el ${sd(q[1])}.`;
    return `En el plano dicen «${/izquierd/.test(q[0].name) ? 'izquierda' : 'derecha'}», pero van en el lado ${sd(q[0])} del avión${q.some((C) => sd(C) !== sd(q[0])) ? ', y al revés' : ''}.`;
  }
  // lo que ya está armado y espera en la mesa
  function asideText() { if (S.block) return ''; const cur = S.step - 1, k = new Map(); for (const C of W.copies) if (C.step <= cur && waits(C, cur)) k.set(C.grp, C); if (!k.size) return ''; const t = [...new Set([...k.values()].map((C) => C.gname || String(W.steps[C.step].title).split(':')[0].toLowerCase()))]; return ` <small class="fd-aside">Aparte: ${esc(t.join(', '))}.</small>`; }
  const paintCard = () => paintSide();
  function matesOf(C) { const seen = new Set(); return C.joints.map(([j, s]) => { const x = W.joints.find((q) => q.j === j); if (!x || seen.has(j.id)) return null; seen.add(j.id); return { x, mate: x.ends[s === 'a' ? 1 : 0].C }; }).filter(Boolean); }      // (una unión de la pieza consigo misma sale una vez)
  const cap = (t) => String(t).charAt(0).toUpperCase() + String(t).slice(1);
  const mateRows = (C) => { const L = matesOf(C); return L.length ? L.map(({ x, mate }) => `<button type="button" class="fd-m${S.joint === x.j.id ? ' on' : ''}" data-j="${esc(x.j.id)}"><b style="--k:${css((GLUE[x.j.kind] || GLUE.caliente)[1])}">${esc(x.j.letter || '•')}</b><span>${mate === C ? (x.j.kind === 'bisagra' ? 'Aquí se mueve el mando' : 'Consigo misma') : esc(mate.name)}<small>${mate === C && x.j.kind !== 'bisagra' ? `${esc(cap(x.j.what))} · ` : ''}${esc((GLUE[x.j.kind] || [x.j.kind])[0])}${x.j.len_mm > 0 ? ` · ${fmt(x.j.len_mm)} mm` : ''}</small></span></button>`).join('') : '<div class="muted">Sin pegar: va encajada o suelta</div>'; };
  const partHead = (C) => `<div class="fd-h">${C.part.num ? `<i class="pnum">${+C.part.num}</i>` : ''}<b>${esc(C.name)}</b>`, sideNote = (C) => (C.place ? `<div class="fd-place">${esc(placeOf([C]))}</div>` : '');
  function paintSide() {
    if (!ui || !W) return; const C = W.byId.get(S.solo ? S.solo.id : S.picked), x = S.joint && W.joints.find((q) => q.j.id === S.joint); ui.sf = null; ui.side.classList.toggle('solo', !!S.solo);
    ui.el.classList.toggle('has-side', !!(S.solo || x || C));
    if (S.solo) {
      const n = S.solo.groups.filter((g) => !g.move).length;
      ui.side.innerHTML = `${partHead(C)}<button type="button" class="x" data-f="back"${tip('', { n: 'Volver al avión', k: 'Esc' })}>${ic('cerrar')}</button></div>
        <div class="fd-scroll">${sideNote(C)}${n ? `<label class="fd-big"><span>Doblado <output id="fd-sfv">0 %</output></span><input type="range" id="fd-sf" min="0" max="1" step="0.002" value="${soloF()}" aria-label="Doblar esta pieza"></label>
        <div class="fd-btns"><button type="button" class="primary" data-f="one">${ic('doblar', 's')}<span>Doblar siguiente</span></button><button type="button" data-f="auto" aria-label="${S.solo.seq ? 'Pausa' : 'Reproducir'}">${ic(S.solo.seq ? 'pausa' : 'reproducir', 's')}</button><button type="button" data-f="flat">Aplanar</button><button type="button" data-f="speed" class="fd-sp" data-tip="Velocidad">${ic('rapido', 's')}<span>${(SPEEDS.find((x) => x[0] === S.speed) || SPEEDS[1])[1]}</span></button></div>` : `<div class="fd-note">No se dobla: se corta${S.solo.groups.length ? ' y se mueve por su bisagra' : ''}.</div>${(C.part.strips || []).length ? `<div class="fd-btns"><button type="button" class="primary" data-f="cut">${ic(S.solo.cutTo ? 'deshacer' : 'tiras', 's')}<span>${S.solo.cutTo ? 'Poner lo rayado' : 'Quitar lo rayado'}</span></button></div>` : ''}`}
        ${partHint(C, true)}<div class="fd-rows"></div><h5>Uniones</h5><div class="fd-ms">${mateRows(C)}</div></div>
        <div class="fd-btns"><button type="button" data-f="plan">${ic('plancha', 's')}<span>Ver en el plano</span></button><button type="button" data-f="back">${ic('avion', 's')}<span>Volver al avión</span></button></div>`;
      ui.side.hidden = false; ui.sf = ui.side.querySelector('#fd-sf'); paintRows(); soloSync(); return;
    }
    if (x) {
      const j = x.j, g = GLUE[j.kind] || GLUE.caliente;
      ui.side.innerHTML = `<div class="fd-h"><b class="fd-let" style="--k:${css(g[1])}">${esc(j.letter || '•')}</b><b>${esc(g[0])}</b><button type="button" class="x" data-f="unjoint" aria-label="Cerrar">${ic('cerrar')}</button></div>
        <p class="fd-jt">${esc(jointText(j))}.</p><p class="muted">${esc(g[2])}</p><div class="fd-btns col">${[...new Set(x.ends.map((e) => e.C))].map((c) => ({ C: c })).map((e) => `<button type="button" data-f="solo" data-id="${esc(e.C.id)}">${ic('acercar', 's')}<span>${e.C.part.num ? `${+e.C.part.num} · ` : ''}${esc(e.C.name)}</span></button>`).join('')}</div>`;
      ui.side.hidden = false; return;
    }
    if (C) {
      const can = C.bp.folds.length > 0;
      ui.side.innerHTML = `${partHead(C)}<button type="button" class="x" data-f="unpick" aria-label="Cerrar">${ic('cerrar')}</button></div>${sideNote(C)}
        <div class="fd-btns col">${ui.wood ? '' : `<button type="button" class="primary" data-f="watch">${ic('reproducir', 's')}<span>Ver cómo se hace</span></button>`}${partHint(C, true)}<button type="button" data-f="solo">${ic('acercar', 's')}<span>Ver sola</span></button></div>
        <div class="fd-btns">${ui.wood ? '' : `<button type="button" data-f="fold" ${can ? '' : 'disabled title="No se dobla"'}>${ic(isFlat(C) && can ? 'doblar' : 'desdoblar', 's')}<span>${isFlat(C) && can ? 'Doblar' : 'Desdoblar'}</span></button>`}<button type="button" data-f="pull">${ic(C.pullTo ? 'juntar' : 'separar', 's')}<span>${C.pullTo ? 'Volver a su sitio' : 'Apartar'}</span></button>
        <button type="button" data-f="plan">${ic('plancha', 's')}<span>En el plano</span></button><button type="button" data-f="hide">${ic('ocultar', 's')}<span>Ocultar</span></button></div>
        <details class="fd-mates" ${S.mates ? 'open' : ''}><summary>Uniones <small>(${matesOf(C).length})</small></summary><div class="fd-ms">${mateRows(C)}</div></details>`;
      S.mates = false; ui.side.hidden = false; return;
    }
    ui.side.hidden = true; ui.side.innerHTML = '';
  }
  // qué hacer en un grupo de pliegues, en una frase (en el mismo grupo puede haber franjas con línea azul y franjas sin ella)
  function howOf(g) {
    const n = g.hinges.length, bare = g.hinges.some((h) => /^Sin marca/.test(h.how || '')), cut = g.hinges.some((h) => h.kind === 'score');
    if (bare) return cut ? 'Marca sólo las líneas azules (corta la espuma, no el papel de abajo) y curva el resto con las manos.' : 'No se corta: cúrvala con las manos, poco a poco.';
    return [...new Set(g.hinges.map((h) => (n > 1 ? String(h.how || '').replace(/\s*\(\d+([.,]\d+)?°\)/g, '').replace(/ dobla \d+([.,]\d+)?° /, ' dobla un poco ') : h.how)).filter(Boolean))].slice(0, 2).join(' ');
  }
  function paintRows() {
    if (!ui || !S.solo) return; const box = ui.side.querySelector('.fd-rows'); if (!box) return; const C = W.byId.get(S.solo.id), s = S.solo;
    const html = s.groups.map((g, i) => {
      const n = g.hinges.length, how = howOf(g), st = g.hinges.some((h) => hasStrip(C, h.id));
      const flat = !g.move && g.hinges.every((h) => Math.abs(h.angle || 0) < 0.05), deg = g.move ? 'se mueve' : flat ? '' : `${fmt(g.angle)}°`, tt = flat ? 'Sin doblar' : n > 1 && g.hinges.some((h) => h.kind === 'curve') && !g.hinges.some((h) => h.kind === 'bfold') ? `Se curva (${n} franjas)` : KIND[g.kind] || 'Dobla';
      return `<div class="fd-hg${i === s.active ? ' on' : ''}${g.done ? ' done' : ''}" data-hg="${i}" tabindex="0" role="button"><i>${g.done ? ic('listo', 's') : i + 1}</i><div><b>${esc(tt)}</b> <span class="fd-deg">${deg}</span>${how ? `<p>${esc(how)}</p>` : ''}${st && !/tira/i.test(how) ? '<p>Antes, quita la tira rayada (morada).</p>' : ''}${g.move ? `<input type="range" data-mv="${esc(g.hinges[0].id)}" min="-25" max="25" step="1" value="${s.move[g.hinges[0].id] || 0}" aria-label="Mover el mando">` : ''}</div></div>`;
    }).join('');
    if (box.dataset.sig !== html) { box.dataset.sig = html; box.innerHTML = html ? `<h5>Pliegues, en orden</h5>${html}` : ''; box.querySelectorAll('input').forEach(rng); const on = box.querySelector('.fd-hg.on'); if (on) { const sc = ui.side.querySelector('.fd-scroll'); if (on.offsetTop < sc.scrollTop || on.offsetTop + on.offsetHeight > sc.scrollTop + sc.clientHeight) sc.scrollTop = Math.max(0, on.offsetTop - 60); } }
  }

  // ------------------------------------------------------------------ menú de una pieza (clic derecho o dedo quieto)
  function openMenu(C, x, y) {
    const can = C && C.bp.folds.length > 0, it = (f, i, t, dis) => `<button type="button" role="menuitem" data-f="${f}" ${C ? `data-id="${esc(C.id)}"` : ''} ${dis ? 'disabled' : ''}>${ic(i)}<span>${t}</span></button>`;
    ui.menu.innerHTML = C ? `<div class="fd-mh">${C.part.num ? `<i class="pnum">${+C.part.num}</i> ` : ''}${esc(C.name)}</div>${ui.wood ? '' : it('watch', 'reproducir', 'Ver cómo se hace esta')}${partOf(C) ? `<button type="button" role="menuitem" data-f="block" data-b="${esc(partOf(C).id)}">${ic('bloque')}<span>Armar: ${esc(partOf(C).name)}</span></button>` : ''}${it('solo', 'acercar', 'Ver sola')}${ui.wood ? '' : it('fold', isFlat(C) && can ? 'doblar' : 'desdoblar', isFlat(C) && can ? 'Doblar' : 'Desdoblar', !can)}${it('pull', C.pullTo ? 'juntar' : 'separar', C.pullTo ? 'Volver a su sitio' : 'Apartar')}${it('mates', 'pegamento', '¿Con qué se pega?')}${it('plan', 'plancha', 'Ver en el plano')}${it('hide', 'ocultar', 'Ocultar')}${it('showall', 'ver', 'Mostrar todas')}` : `${it('showall', 'ver', 'Mostrar todas')}${it('fit', 'encuadrar', 'Encuadrar')}`;
    ui.menu.hidden = false; const R = view.el.getBoundingClientRect(), w = ui.menu.offsetWidth, h = ui.menu.offsetHeight;
    ui.menu.style.left = Math.max(6, Math.min(R.width - w - 6, x - R.left + 4)) + 'px'; ui.menu.style.top = Math.max(6, Math.min(R.height - h - 6, y - R.top + 4)) + 'px';
    if (C && !S.solo) { S.picked = C.id; S.joint = null; paintCard(); refresh(); }
  }
  const closeMenu = () => { if (ui) ui.menu.hidden = true; };

  // ------------------------------------------------------------------ ratón y dedo sobre el avión
  const cv = view.renderer.domElement, ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function hitAt(x, y) {
    if (!W) return null; const r = cv.getBoundingClientRect(); ndc.set((x - r.left) / r.width * 2 - 1, 1 - (y - r.top) / r.height * 2); ray.setFromCamera(ndc, view.camera); root.updateMatrixWorld();
    const L = W.copies.filter((C) => C.g.visible && C.style !== 'ghost').map((C) => C.mesh); for (const x2 of W.extras) if (x2.m.visible) L.push(x2.m);
    const hits = ray.intersectObjects(L, false), solid = hits.find((h) => { const C = W.byId.get(h.object.userData.copy); return !C || C.style !== 'dim'; }) || hits[0];
    return solid ? solid.object.userData : null;
  }
  function jointAt(x, y) {                                            // la letra más cercana al dedo
    if (!W) return null; const r = cv.getBoundingClientRect(), v = new THREE.Vector3(); let best = null, bd = 20;
    const els = view.el.querySelectorAll('#labels .fl'); labUse.forEach((l, i) => { if (!l.joint || (els[i] && els[i].style.display === 'none')) return; v.set(...l.end.pos).project(view.camera); if (v.z > 1) return; const d = Math.hypot((v.x + 1) / 2 * r.width + r.left - x, (1 - v.y) / 2 * r.height + r.top - y); if (d < bd) { bd = d; best = l.joint.j.id; } });
    return best;
  }
  let down = null, hovRaf = 0, hovE = null;
  cv.addEventListener('pointerdown', (e) => {
    if (!S.open) return; closeMenu(); ui.tip.hidden = true;
    if (down) { clearTimeout(down.timer); down.far = 99; mine(); if (!e.isPrimary) return; }
    down = { x: e.clientX, y: e.clientY, b: e.button, far: 0, t: performance.now(), held: false, type: e.pointerType };
    if (e.pointerType !== 'mouse') { const d = down; d.timer = setTimeout(() => { if (down === d && d.far < 9 && W) { d.held = true; const u = hitAt(d.x, d.y); openMenu(u && u.copy ? W.byId.get(u.copy) : null, d.x, d.y); } }, 520); }
  });
  cv.addEventListener('pointermove', (e) => {
    if (!S.open) return;
    if (down) { down.far = Math.max(down.far, Math.hypot(e.clientX - down.x, e.clientY - down.y)); if (down.far >= 6) mine(); if (down.far >= 9) clearTimeout(down.timer); return; }
    if (e.pointerType === 'mouse') { hovE = e; if (!hovRaf) hovRaf = requestAnimationFrame(hoverNow); }
  });
  cv.addEventListener('pointerup', (e) => {
    if (!S.open || !down) return; const d = down; down = null; clearTimeout(d.timer);
    if (d.held || d.far > (d.type === 'mouse' ? 5 : 9) || !W || S.loading) return;
    if (d.b === 2) { const u = hitAt(e.clientX, e.clientY); openMenu(u && u.copy ? W.byId.get(u.copy) : null, e.clientX, e.clientY); return; }
    if (d.b !== 0) return;
    const j = jointAt(e.clientX, e.clientY); if (j) { pickJoint(j === S.joint ? null : j); return; }
    if (S.solo) return;
    const u = hitAt(e.clientX, e.clientY); if (S.mode === 'piece' && !S.joint) { if (u && u.copy && u.copy !== S.piece) gotoPiece(u.copy); return; }
    if (S.joint) { S.joint = null; pickCopy(u && u.copy); paintBar(); return; }
    pickCopy(u && u.copy && u.copy !== S.picked ? u.copy : null);
  });
  cv.addEventListener('pointercancel', () => { if (down) { clearTimeout(down.timer); down = null; } });
  cv.addEventListener('pointerleave', () => { if (S.open) setHover(null); });
  function setHover(u, e) {
    const id = u ? u.copy || null : null; ui.tip.hidden = !u; cv.style.cursor = u ? 'pointer' : '';
    if (u) { const C = W.byId.get(u.copy); ui.tip.innerHTML = C ? `<b>${C.part.num ? `${+C.part.num} · ` : ''}${esc(C.name)}</b>${C.place ? `<small>${esc(C.place)}</small>` : ''}` : `<b>${esc(u.name)}</b><small>${u.made ? 'se corta de la plancha' : 'esto se compra'}</small>`; const R = view.el.getBoundingClientRect(); ui.tip.style.left = Math.min(R.width - ui.tip.offsetWidth - 8, e.clientX - R.left + 14) + 'px'; ui.tip.style.top = Math.max(4, e.clientY - R.top - ui.tip.offsetHeight - 10) + 'px'; }
    if (id !== (S.hover || null)) { S.hover = id; if (!S.moving) refresh(); }
  }
  function hoverNow() { hovRaf = 0; if (!S.open || !W || down || S.moving || !ui.menu.hidden) return; setHover(hitAt(hovE.clientX, hovE.clientY), hovE); }
  function onKey(e) {                                                 // el teclado del taller descansa mientras se arma
    if (!S.open || document.querySelector('dialog[open]')) return; const k = e.key;
    if (e.ctrlKey || e.metaKey || e.altKey) { if (/^[zy]$/i.test(k)) { e.stopImmediatePropagation(); e.preventDefault(); } return; }
    const t = e.target, range = t && t.type === 'range', form = t && (t.tagName === 'SELECT' || t.type === 'checkbox');
    if (k === 'Tab' || k === 'Enter') return;
    e.stopImmediatePropagation();
    if (k === 'Escape') { e.preventDefault(); if (!ui.menu.hidden) closeMenu(); else if (!ui.parts.hidden) showParts(false); else if (!ui.help.hidden) ui.help.hidden = true; else if (S.solo) closeSolo(); else if (S.joint) pickJoint(null); else if (S.picked) pickCopy(null); else if (S.block) { openBlock(null); showParts(true); } else close(); return; }
    if (form || !W || S.loading) return;
    if (k === ' ' && !(t && t.tagName === 'BUTTON')) { e.preventDefault(); if (S.solo) foldNext(); else play(); }
    if (!range && S.mode === 'step' && !S.solo && (k === 'ArrowRight' || k === 'ArrowLeft')) { e.preventDefault(); gotoStep(S.step + (k === 'ArrowRight' ? 1 : -1)); }
    if (!range && S.mode === 'piece' && !S.solo && (k === 'ArrowRight' || k === 'ArrowLeft')) { e.preventDefault(); nextPiece(k === 'ArrowRight' ? 1 : -1); }
  }
  addEventListener('keydown', onKey, true);

  // ------------------------------------------------------------------ datos del servidor
  function getData(force) {                                           // → la respuesta (de la memoria si el avión no cambió)
    const key = H.key(); if (!force && cache && cache.key === key) return Promise.resolve(cache.data);
    if (ctl && ctl.key === key) return ctl.p; if (ctl) ctl.abort.abort();
    const abort = new AbortController(), my = { key, abort };
    my.p = (async () => {
      const r = await fetch(H.route ? H.route() : '/api/plane/foam/fold', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(H.design()), signal: abort.signal });
      if (!r.ok) throw new Error(r.status === 404 || r.status === 405 ? 'El servidor no tiene esta función.' : words() ? await errText(r) : `El servidor no pudo preparar el doblado: ${await errText(r)}`);
      const j = await r.json().catch(() => { throw new Error('Respuesta incompleta. Prueba otra vez.'); }); if (!j || !Array.isArray(j.parts) || !j.parts.length) throw new Error('El servidor no mandó ninguna pieza para armar.');
      cache = { key, data: j }; return j;
    })().finally(() => { if (ctl === my) ctl = null; });
    ctl = my; return my.p;
  }
  let slowT = 0, warmT = 0;
  const CANCEL = '<button type="button" data-f="close">Cancelar</button>';
  function loadMsg(html) { ui.load.hidden = !html; ui.load.innerHTML = html || ''; }
  async function load(force) {
    const key = H.key(); S.loading = true; S.error = ''; clearTimeout(slowT);
    loadMsg(`<div><span class="spin"></span><p><b>Preparando las piezas…</b><br>${(words() || {}).load || 'Pliegues y uniones'}</p>${CANCEL}</div>`);
    const t0 = performance.now(), slow = () => { if (!S.loading || !S.open) return; if (!ui.load.querySelector('.fd-secs')) loadMsg(`<div><span class="spin"></span><p><b>Preparando las piezas…</b><br>Son muchas: hasta medio minuto. <span class="fd-secs"></span></p>${CANCEL}</div>`); ui.load.querySelector('.fd-secs').textContent = `Van ${Math.round((performance.now() - t0) / 1000)} s.`; slowT = setTimeout(slow, 1000); };
    slowT = setTimeout(slow, 4000);
    try { const d = await getData(force); if (!S.open) return false; if (H.key() !== key) { clearTimeout(slowT); return load(false); } show(d, key); return true; }      // (el avión cambió mientras llegaba: se pide el de ahora)
    catch (err) {
      if (err.name === 'AbortError') { if (S.open && H.key() !== key) { clearTimeout(slowT); return load(false); } return false; } S.error = String(err.message || err); if (/Failed to fetch|NetworkError|Load failed/i.test(S.error)) S.error = 'Sin conexión con el servidor.';
      if (S.open) { clearScene(); ['bottom', 'side', 'legend'].forEach((k) => { ui[k].hidden = true; }); loadMsg(`<div class="err"><p><b>No se pudo preparar el armado</b><br>${esc(S.error)}</p><div class="fd-btns"><button type="button" class="primary" data-f="retry">Reintentar</button><button type="button" data-f="close">Volver</button></div></div>`); }
      return false;
    } finally { if (H.key() === key || !S.open) { S.loading = false; clearTimeout(slowT); } }
  }
  function show(d, key, inner) {
    dress();
    if (!inner) { S.full = d; S.parts = null; }
    const keep = !inner && !S.block && S.key && W ? { mode: S.mode, step: S.step, stage: S.stage } : null; clearScene(); S.key = key; S.data = d; if (!inner) { S.block = null; if (ui.parts) ui.parts.hidden = true; }
    Object.assign(S, { mode: 'master', piece: null, v: 0, vTo: 0, stage: 0, stageTo: 0, playing: false, autoStep: false, step: 1, u: 1, uTo: 1, sep: 0, sepTo: 0, solo: null, picked: null, joint: null, hover: null, blendK: 0, camAuto: true, moving: false }); S.hidden.clear(); labSig = '';
    const nt = ui.help.querySelector('#fd-notes'), N = (S.full || d).notes || []; nt.hidden = !N.length; nt.innerHTML = `<summary>Notas de este avión (${N.length})</summary>${N.map((t) => `<p>${esc(t)}</p>`).join('')}`;
    build(d); loadMsg(''); if (keep) { S.mode = keep.mode === 'piece' ? 'master' : keep.mode; S.stage = S.stageTo = keep.stage; S.step = Math.min(keep.step, W.steps.length) || 1; }
    if (ui.wood) { S.mode = 'step'; S.lettersStep = false; }          // (balsa: empieza en el primer paso y sin letras; el botón 🔤 las pone)
    ui.sep.value = 0; paintSep(); paintAll(); ui.bottom.hidden = false; aim(0); setCam(wantCam()); refresh();
  }

  // ------------------------------------------------------------------ POR PARTES: un ala, el fuselaje, una rueda… y luego se juntan (foldblocks.js)
  const LS_PARTS = 'mech3d.plane.fold.parts', LS_AT = 'mech3d.plane.fold.at';
  const planeKey = () => String((S.full || {}).hash || S.key), atOf = (id) => ((lsGet(LS_AT, {}) || {})[planeKey()] || {})[id] || 1;      // en qué pasito quedó cada parte
  function keepAt() { if (!S.block) return; const all = lsGet(LS_AT, {}) || {}, k = planeKey(), o = all[k] || {}; delete all[k]; all[k] = { ...o, [S.block]: S.step }; const ks = Object.keys(all); while (ks.length > 40) delete all[ks.shift()]; lsSet(LS_AT, all); }
  function parts() { if (!S.parts && S.full && !ui.wood) { try { S.parts = BK.blocks(S.full); } catch (err) { console.warn('partes', err); S.parts = []; } } return S.parts || []; }
  const partOf = (C) => { if (S.block || !C) return null; const b = BK.blockOf(parts(), C.id); return b && b.pieces > 1 ? b : null; };
  // aviso en una pieza que lleva otras dentro (al doblar sólo la piel del ala no se ve que va el larguero)
  function partHint(C, btn) { const b = partOf(C); if (!b) return ''; const n = b.pieces - 1; return `${btn ? '<div class="fd-hint">' : ''}Se arma con ${n === 1 ? 'otra' : `otras ${n}`}. <button type="button" class="fd-link" data-f="block" data-b="${esc(b.id)}">${ic('bloque', 's')}<span>Armar «${esc(b.name)}»</span></button>${btn ? '' : '<br>'}${btn ? '</div>' : ''}`; }
  const doneParts = () => new Set((lsGet(LS_PARTS, {}) || {})[String((S.full || {}).hash || S.key)] || []);
  function setPart(id, on) { const all = lsGet(LS_PARTS, {}) || {}, k = String((S.full || {}).hash || S.key), s = doneParts(); if (on) s.add(id); else s.delete(id); delete all[k]; all[k] = [...s]; const ks = Object.keys(all); while (ks.length > 40) delete all[ks.shift()]; lsSet(LS_PARTS, all); }
  function openBlock(id, fresh) {
    const L = parts(), b = id ? L.find((x) => x.id === id) : null; if (id && !b) return null;
    if (S.solo) closeSolo(true); S.block = b ? b.id : null; S.blockName = b ? b.name : ''; ui.parts.hidden = true; ui.help.hidden = true;
    show(b ? BK.blockData(S.full, b, L) : S.full, S.key, true); S.openPart = b ? b.level : 0;
    if (b) { const at = fresh || doneParts().has(b.id) ? 1 : atOf(b.id), go = at < W.steps.length ? at : 1; S.lettersStep = true; measureBar(); S.resumed = go > 1 ? go : 0; gotoStep(go, true); for (const C of W.copies) C.blend = null; S.blendK = 0; aim(0); setCam(wantCam()); refresh(); } else { S.stage = S.stageTo = 3; paintAll(); aim(0); refresh(); }      // (lo ya hecho aparece hecho, sin volar desde la plancha)
    return S.block;
  }
  function finishBlock() { const L = parts(), b = L.find((x) => x.id === S.block); if (!b) return; for (let n = 1; n <= W.steps.length; n++) if (!doneSet().has(n)) setDone(n, true); setPart(b.id, true); toastPart(b); showParts(true); }
  function toastPart(b) { S.just = b.id; }
  function paintBlock() {
    if (!ui.blocks) return; const b = S.block && parts().find((x) => x.id === S.block); ui.blocks.innerHTML = `${ic('bloque')}<span>${b ? esc(b.name) : 'Conjuntos'}</span>${b ? ic('abajo', 's') : ''}`; ui.blocks.classList.toggle('on', !!b); ui.el.classList.toggle('in-part', !!b); ui.el.classList.toggle('in-join', !!b && b.level > 1);
  }
  function showParts(on) {
    if (!on) { ui.parts.hidden = true; return; } const L = parts(), done = doneParts(), left = L.filter((b) => !done.has(b.id)), can = (b) => !b.from || b.from.every((x) => done.has(x)), next = left.find((b) => can(b)) || left[0];
    const card = (b) => { const ok = done.has(b.id), wait = b.from && !can(b) && !ok, at = ok ? 1 : atOf(b.id); return `<button type="button" class="fd-card${ok ? ' ok' : ''}${b === next ? ' next' : ''}${wait ? ' wait' : ''}${b.id === S.block ? ' cur' : ''}" data-f="block" data-b="${esc(b.id)}">${b.svg || (b.svg = BK.thumb(S.full, b.all))}<b>${esc(b.name)}</b><small>${b.kind === 'whole' || b.kind === 'plane' ? '' : `${b.pieces} piezas · `}${b.steps} ${b.steps === 1 ? 'paso' : 'pasos'}</small>${ok ? `<i>${ic('listo', 's')}Listo</i>` : at > 1 && at < b.steps ? `<i class="at">En el paso ${at}</i>` : b === next ? `<i>${done.size ? 'Siguiente' : 'Primero'}</i>` : wait ? '<i>Faltan otros</i>' : ''}</button>`; };
    const sec = (t, X) => (X.length ? `<h4>${t}</h4><div class="fd-cards">${X.map(card).join('')}</div>` : '');
    ui.parts.innerHTML = `<div class="fd-h"><b>Conjuntos</b><span class="fd-count">${done.size} de ${L.length} listos</span><button type="button" class="x" data-f="blocks" aria-label="Cerrar">${ic('cerrar')}</button></div>${S.just ? `<div class="fd-just">${ic('listo', 's in')} «${esc((L.find((b) => b.id === S.just) || {}).name || '')}»: listo.${next ? ` Sigue «${esc(next.name)}».` : ' Avión completo.'}${!next && window.M3D_COMMUNITY && (window.M3D_COMMUNITY.wallets || window.M3D_COMMUNITY.donate) ? `<br><button type="button" class="cm-b cm-d cm-end">${ic('donar', 's')}<span>Ayúdanos a comprar una impresora 3D</span></button>` : ''}</div>` : ''}<div class="fd-scroll">
      ${sec('1 · Sueltos', L.filter((b) => b.level === 1))}${sec('2 · Unidos', L.filter((b) => b.level === 2))}${sec('3 · Avión', L.filter((b) => b.level === 3))}</div>
      <div class="fd-btns"><button type="button" data-f="whole">${ic('avion', 's')}<span>Ver avión entero</span></button></div>`;
    S.just = null; ui.parts.hidden = false; const n = ui.parts.querySelector('.fd-card.next'), sc = ui.parts.querySelector('.fd-scroll'); if (n && sc) sc.scrollTop = Math.max(0, n.offsetTop - sc.offsetTop - 70);
  }

  // ------------------------------------------------------------------ abrir y cerrar (al salir todo queda como estaba)
  let before = null, quietT = 0;
  // el avión montado puede terminar de llegar con el taller ya abierto: se esconde también (y al salir vuelve)
  function hush() { if (ui.wood && !view.altOn) view.setAlt(true); let n = 0;      // (balsa: sin sus planos listos, el visor seguiría con el avión de siempre)
    for (const o of view.scene.children) if (o.isGroup && o !== root && o.visible && !Object.values(view.G).includes(o)) { const g = before.groups.find((x) => x[0] === o); if (g) g[1] = true; else before.groups.push([o, true]); o.visible = false; n++; } if (n) view.req(); }
  async function open(data) {
    if (!H.ready()) return false; if (S.open && !data) return true;
    if (!ui) buildUi(); dress();
    if (!S.open) {
      if (view.resetPart) view.resetPart(); view.cancelFlight();
      before = { p: view.camera.position.clone(), q: view.orbit.target.clone(), groups: [] }; hush(); clearInterval(quietT); quietT = setInterval(hush, 300);
      S.open = true; document.body.classList.add('fold-on'); ui.el.hidden = false; root.visible = true; H.f3.suspend(true); view.setMuted({ markers: true, cuts: true }); cv.style.opacity = '1';
      setGlue(S.glue); ui.legend.hidden = true; ui.bottom.hidden = true; ui.help.hidden = true; S.key = null; S.loading = true; await new Promise((r) => setTimeout(r, 0));
    }
    if (data) { S.loading = false; show(data, H.key()); return true; }
    return load(false);
  }
  function close() {
    if (!S.open) return; S.open = false; S.loading = false; cancelAnimationFrame(raf); raf = 0; fly = null; clearTimeout(slowT); closeMenu(); clearScene(); S.solo = null; S.joint = null; S.picked = null; S.hover = null; S.playing = false; S.autoStep = false; S.moving = false;
    view.setLabelSet('fold', []); labSig = ''; if (proxy.parent) proxy.parent.remove(proxy); root.visible = false; ui.el.hidden = true; ui.side.hidden = true; ui.tip.hidden = true; cv.style.cursor = ''; document.body.classList.remove('fold-on');
    clearInterval(quietT); before.groups.forEach(([o, v]) => { o.visible = v; }); H.f3.suspend(false); view.setMuted({}); cv.style.opacity = ''; if (ui.wood && view.altOn !== H.f3.on) view.setAlt(H.f3.on);
    view.camera.position.copy(before.p); view.orbit.target.copy(before.q); view.orbit.update(); view.fitShadow(); view.req();
  }
  // el avión cambió (foamui.js): si el taller está abierto, se vuelve a pedir; si no, la memoria ya no sirve
  function sync() {
    if (S.open) hush();
    if (!S.open && H.ready() && !(cache && cache.key === H.key())) { clearTimeout(warmT); warmT = setTimeout(() => { if (!S.open && H.ready() && !document.hidden) getData(false).catch(() => {}); }, 5000); }      // (con el avión quieto se van pidiendo los datos: los grandes tardan)
    if (S.open && !H.ready()) { close(); return; } if (S.open && S.key && S.key !== H.key() && !S.loading) load(false); if (S.layerOn && !(cache && cache.key === H.key())) layer(true); }

  // ------------------------------------------------------------------ capa «pegamento y letras» del plano 2D (plans.js)
  function layerData(d) {
    const out = [], cp = new Map(); for (const p of d.parts) for (const c of p.copies || []) cp.set(c.id, c);
    for (const j of d.joints || []) for (const s of ['a', 'b']) { const e = j[s], c = e && cp.get(e.copy); if (!c || c.split) continue; const P = e.pts.map((p) => G.apply(c.sheet.M, [p[0], p[1], 0]).slice(0, 2)); out.push({ si: c.sheet.i, pts: P, zone: G.isZone(e.pts), at: G.apply(c.sheet.M, G.midPoint(e.pts)).slice(0, 2), letter: j.letter || '', color: css((GLUE[j.kind] || GLUE.caliente)[1]), title: jointText(j) }); }
    return out;
  }
  async function layer(on) { S.layerOn = !!on; if (!on) { H.onLayer(null); return true; } try { const d = await getData(false); if (S.layerOn) H.onLayer(layerData(d)); return true; } catch (err) { if (err.name === 'AbortError') return false; S.layerOn = false; H.onLayer(null, String(err.message || err)); return false; } }

  async function guide(btn) {                                         // PDF de armado (lo hace el servidor)
    const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spin sm"></span> <span>Preparando…</span>';
    try {
      const d = H.design(), r = await fetch(`${ui.guide}?page=${encodeURIComponent((d.foam && d.foam.page) || 'A4')}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) });
      if (!r.ok) throw new Error(r.status === 404 || r.status === 405 ? 'el servidor no tiene esta función' : await errText(r));
      download(await r.blob(), `${slug(d.name)}_guia_de_armado.pdf`); H.toast('Guía de armado descargada', 'ok');
    } catch (err) { H.toast(`No se pudo descargar la guía: ${err.message || err}`, 'err'); } finally { btn.disabled = false; btn.innerHTML = old; }
  }

  // ------------------------------------------------------------------ ganchos de prueba (window.plane.fold)
  const state = () => ({ open: S.open, loading: S.loading, error: S.error, mode: S.mode, stage: S.stage, step: S.step, steps: W ? W.steps.length : 0, u: S.u, separate: S.sep, glue: S.glue, letters: lettersOn(), block: S.block || null, view: S.block && S.mode === 'step' && W ? viewKey(S.step - 1) : null, speed: S.speed, piece: S.mode === 'piece' ? S.piece : null, v: S.v, solo: S.solo ? S.solo.id : null, soloFold: S.solo ? soloF() : null, soloActive: S.solo ? S.solo.active : null, folds: S.solo ? S.solo.groups.length : null,
    picked: S.picked, joint: S.joint, hidden: [...S.hidden], playing: S.playing || !!S.autoStep || (S.mode === 'piece' && S.v !== S.vTo), moving: S.moving, camAuto: S.camAuto, parts: W ? W.data.parts.length : 0, copies: W ? W.copies.length : 0, joints: W ? W.joints.length : 0, extras: W ? W.extras.length : 0, tools: W ? W.copies.filter((C) => C.tool).length : 0, visible: W ? W.copies.filter((C) => C.g.visible).length : 0, labels: labUse.length, done: W ? [...doneSet()] : [], buildMs: W ? Math.round(W.ms) : 0 });
  const need = () => { if (!W) throw new Error('El armado no está abierto'); };
  const api = {
    open, close, state, sync, layer, warm: () => { if (!S.open && H.ready()) getData(false).catch(() => {}); },    // (al pasar por el botón se van pidiendo los datos)
    showAll: () => { need(); showAll(); return state(); },
    stage: (s, animate = false) => { need(); setStage(s, animate); return state(); },
    step: (n, animate = false) => { need(); gotoStep(n, animate); return state(); },
    separate: (x) => { need(); setSep(x > 1 ? x / 100 : x); return state(); },
    glue: (on) => { need(); setGlue(on); return state(); }, joint: (id) => { need(); pickJoint(id); return state(); },
    showLetters: (on) => { need(); setLetters(on); return state(); }, speed: (v) => { S.speed = +v || 0.4; if (ui && W) paintBar(); return S.speed; },
    piece: (id, v) => { need(); gotoPiece(id, v == null); if (v != null) { S.v = S.vTo = Math.max(0, Math.min(3, +v)); W.pk = null; aim(0); paintBar(); refresh(); } return state(); },
    parts: () => { need(); return parts().map(({ svg, ...b }) => b); }, block: (id) => { need(); openBlock(id, true); return state(); }, showParts: (on = true) => { need(); showParts(on); return !ui.parts.hidden; },
    solo: (id) => { need(); if (id == null) closeSolo(); else openSolo(id); return state(); },
    foldPart: (id, f) => { need(); if (S.solo && (S.solo.id === id || W.byId.get(S.solo.id).part.id === id)) soloFold(clamp01(f)); else for (const C of W.copies) if (C.id === id || C.part.id === id) foldCopy(C, clamp01(f), false); return state(); },
    play: () => { need(); play(); return state(); },
    data: () => (W ? W.data : cache && cache.data),
    test: () => { need(); return G.selfTest(W.data); },
    pose: (id) => { need(); const C = W.byId.get(id); return C && C.M ? { M: C.M, facets: C.fm } : null; },
    /* punto de pantalla donde se ve la copia (para tocarla en las pruebas) */
    screen: (id) => { need(); const C = W.byId.get(id); if (!C || !C.M) return null; const r = cv.getBoundingClientRect(), v = new THREE.Vector3(); for (const f of C.part.facets.keys()) { const o = C.part.facets[f].outline, c = o.reduce((a, p) => [a[0] + p[0] / o.length, a[1] + p[1] / o.length], [0, 0]); for (const w of C.part.facets[f].w) { v.set(...G.apply(G.mul(C.M, C.fm[f]), [c[0], c[1], w])).project(view.camera); const x = (v.x + 1) / 2 * r.width + r.left, y = (1 - v.y) / 2 * r.height + r.top, h = hitAt(x, y), top = document.elementFromPoint(x, y); if (h && h.copy === id && top === cv) return [x, y]; } } return null; },
    /* rectángulo de pantalla que ocupan las piezas y hueco libre entre los paneles: [x0, y0, x1, y1] */
    bounds: () => { need(); const F = freeRect(), v = new THREE.Vector3(), b = [1e9, 1e9, -1e9, -1e9]; view.camera.updateMatrixWorld(); for (const C of W.copies) if (C.M && C.style !== 'dim') { C.fm.forEach((m, i) => { const q = G.mul(C.M, m), f = C.part.facets[i]; for (const p of f.outline) { v.set(...G.apply(q, [p[0], p[1], f.w[1]])).project(view.camera); const x = (v.x + 1) / 2 * F.W, y = (1 - v.y) / 2 * F.H; b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y); } }); } return { pieces: b, free: [F.x, F.y, F.x + F.w, F.y + F.h] }; },
    /* ¿se ve lo nuevo del pasito? {frac: parte visible, now: con lo que tapa en tenue, see: qué se puso tenue, under: vista desde abajo} */
    sight: () => { need(); const q = S.block && S.mode === 'step' ? sight(S.step - 1, view.camera.position.toArray()) : null; return q && { frac: q.frac, now: q.now, see: [...q.see], dim: S.see ? [...S.see] : [], under: underAt(S.step - 1) }; },
    letters: () => labUse.filter((l) => l.joint).map((l) => ({ id: l.joint.j.id, letter: l.joint.j.letter, copy: l.end.C.id, pos: l.end.pos.slice(), hidden: !!l.hid })),
    frame: () => { need(); const t = performance.now(); apply(); return performance.now() - t; },
  };
  return api;
}
