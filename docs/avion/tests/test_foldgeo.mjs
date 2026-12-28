// Pruebas de app/static/plane/foldgeo.js (doblado de las piezas de foamboard), sin navegador.
// Uso: node docs/avion/tests/test_foldgeo.mjs [respuesta.json…]      (sin archivos: las muestras de docs/avion/tests/fold/)
import { readFileSync, readdirSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { dirname, join, basename } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), src = join(here, '../../../app/static/plane/foldgeo.js');
// (node 20 no sabe que es un módulo sin package.json: se carga una copia .mjs)
const tmp = mkdtempSync(join(tmpdir(), 'foldgeo-')), copy = join(tmp, 'foldgeo.mjs');
writeFileSync(copy, readFileSync(src));
const G = await import(pathToFileURL(copy)); rmSync(tmp, { recursive: true, force: true });

let ok = 0, bad = 0;
const chk = (c, m) => { if (c) ok++; else { bad++; console.log('  ✗', m); } };
const near = (a, b, t = 1e-6) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) <= t);
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
// abanico: vale para contar superficies de las muestras (contornos convexos)
const fan = (R) => R.slice(2).map((_, i) => [0, i + 1, i + 2]);
const rigid = (m) => { for (let a = 0; a < 3; a++) for (let b = a; b < 3; b++) { const d = m[a] * m[b] + m[4 + a] * m[4 + b] + m[8 + a] * m[8 + b]; if (Math.abs(d - (a === b)) > 1e-4) return false; } return true; };        // (M llega redondeada)

// ---- 1. giro: mano derecha sobre p→q
{
  const h = { id: 'h', a: 'a', b: 'b', p: [0, 0], q: [10, 0], w: 0, angle: 90 };
  chk(near(G.apply(G.hingeRot(h, 90), [3, 1, 0]), [3, 0, 1]), 'girar +90° sobre +u sube la cara de +v');
  chk(near(G.apply(G.hingeRot({ ...h, w: 5 }, 90), [3, 0, 5]), [3, 0, 5]), 'el eje no se mueve (a la altura w)');
  chk(near(G.apply(G.hingeRot(h, -90), [3, -1, 0]), [3, 0, 1]), 'girar −90° sube la cara de −v');
}
// ---- 2. caja en «U» con tiras (bfold): sube hacia el corte y no se mete en sí misma
{
  const t = 5, F = (id, y0, y1, w = [0, t]) => ({ id, outline: [[0, y0], [100, y0], [100, y1], [0, y1]], holes: [], w });
  const part = { id: 'u', root: 'f', facets: [F('f', 40, 80), F('s', 85, 120)], hinges: [{ id: 'h', a: 'f', b: 's', p: [0, 85], q: [100, 85], w: 0, angle: 90, kind: 'bfold', gap: 5, order: 1 }], strips: [], copies: [] };
  const M = G.facetMatrices(part, 1), b = G.poseBox({ ...part, facets: part.facets }, G.I4(), M), s = G.apply(M[1], [0, 100, 0]), i = G.apply(M[1], [0, 100, 5]);
  chk(Math.abs(b[5] - 35) < 1e-9 && Math.abs(b[2]) < 1e-9, 'la pared sube 35 mm');
  chk(Math.abs(s[1] - 85) < 1e-9 && Math.abs(i[1] - 80) < 1e-9, 'la pared queda pegada al canto del piso (80–85)');
}
// ---- 3. orden de los pliegues, mandos y pliegue suelto
{
  const F = (id, y) => ({ id, outline: [[0, y], [9, y], [9, y + 10], [0, y + 10]], holes: [], w: [0, 5] }), H = (id, a, b, y, order) => ({ id, a, b, p: [0, y], q: [9, y], w: 0, angle: 90, kind: 'score', gap: 0, order });
  const part = { id: 'o', root: 'a', facets: [F('a', 0), F('b', 10), F('c', 20), F('d', 30)], hinges: [H('1', 'a', 'b', 10, 1), H('2', 'b', 'c', 20, 2), { ...H('m', 'c', 'd', 30, 3), kind: 'hinge', angle: 0 }] };
  const at = (f) => part.hinges.map((h) => G.hingeAmount(part, h, f));
  chk(at(0).every((v) => v === 0) && at(1)[0] === 1 && at(1)[1] === 1, 'doblado 0 y 1 exactos');
  chk(at(0.4)[0] > at(0.4)[1], 'primero el pliegue 1 y luego el 2');
  let mono = true; for (let k = 1, p = at(0); k <= 100; k++) { const q = at(k / 100); if (q[0] < p[0] - 1e-12 || q[1] < p[1] - 1e-12) mono = false; p = q; }
  chk(mono, 'el doblado nunca va hacia atrás');
  const one = G.facetMatrices(part, { 1: 1, rest: 0 });
  chk(near(G.apply(one[1], [0, 20, 0]), [0, 10, 10]) && near(one[1], one[2]), '{pliegue: 1} dobla sólo ése (y arrastra lo que cuelga)');
  const mv = G.facetMatrices(part, 0, { move: { m: 20 } });
  chk(near(mv[2], G.I4()) && !near(mv[3], G.I4()), 'un mando se mueve aunque su ángulo final sea 0');
  chk(G.buildPart({ ...part, hinges: [...part.hinges, H('x', 'c', 'a', 5, 9)] }).bad.length === 1, 'se detecta un ciclo');
}
// ---- 4. viaje de la mesa al avión: siempre rígido, y con los extremos exactos
{
  const A = [1, 0, 0, 20, 0, 1, 0, 30, 0, 0, 1, 0, 0, 0, 0, 1], s = Math.SQRT1_2, B = [0, -s, s, 300, 1, 0, 0, 10, 0, s, s, 50, 0, 0, 0, 1];
  const mir = (m) => G.mul(m, [-1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  for (const [a, b, n] of [[A, B, 'normal'], [mir(A), mir(B), 'espejo']]) {
    let r = true, side = true; for (let k = 0; k <= 20; k++) { const m = G.mixRigid(a, b, k / 20, [5, 5, 0]); r = r && rigid(m); side = side && (G.det3(m) < 0) === (n === 'espejo'); }
    chk(r && side, `camino rígido (${n})`);
    chk(near(G.mixRigid(a, b, 0), a) && near(G.mixRigid(a, b, 1), b), `extremos exactos (${n})`);
  }
  const f = G.matchHand(A, mir(B), 5);
  chk(G.det3(f) < 0 && near(G.apply(f, [7, 8, 0]), G.apply(A, [7, 8, 5])), 'una placa plana dada la vuelta ocupa el mismo sitio');
}
// ---- 4b. cara a la que ya se le quitó el papel (facets[].bare): se pinta de espuma sólo por el lado dibujado
{
  const F = { id: 'a', outline: [[0, 0], [10, 0], [10, 10], [0, 10]], holes: [], w: [0, 5] }, mk = (f) => G.partMesh({ id: 'b', root: 'a', facets: [f], hinges: [], strips: [], copies: [] }, fan), a = mk({ ...F }), b = mk({ ...F, bare: true });
  const top = (m) => m.pos.reduce((o, z, i) => (i % 3 === 2 && z === 5 && m.nor[i] === 1 ? [...o, m.col.slice(i - 2, i + 1)] : o), []), low = (m) => m.pos.reduce((o, z, i) => (i % 3 === 2 && z === 0 && m.nor[i] === -1 ? [...o, m.col.slice(i - 2, i + 1)] : o), []);
  chk(top(a).every((c) => near(c, G.COL.paper)) && top(b).every((c) => near(c, G.COL.bare)) && low(b).every((c) => near(c, G.COL.paper)), 'cara pelada: espuma por dentro, papel por fuera');
  chk(b.bare.length === 6 && !a.bare.length && b.paper.length === a.paper.length - 6, 'y sus triángulos van aparte, con el material de la cara pelada');
}
// ---- 5. respuestas del servidor (o muestras)
const files = process.argv.slice(2).length ? process.argv.slice(2) : readdirSync(join(here, 'fold')).filter((f) => f.endsWith('.json')).map((f) => join(here, 'fold', f));
for (const fn of files) {
  let data; try { data = JSON.parse(readFileSync(fn)); } catch (e) { chk(false, `${basename(fn)}: ${e.message}`); continue; }
  if (!Array.isArray(data.parts) || !data.parts[0] || !data.parts[0].facets) continue;          // (otro tipo de muestra)
  const n = basename(fn), T = G.selfTest(data), L = G.layoutSheets(data.sheets, [100, 0], -40);
  chk(T.ok, `${n}: ${T.bad.slice(0, 6).join(' · ')}${T.bad.length > 6 ? ` (+${T.bad.length - 6})` : ''}`);
  let jump = 0, low = 0, tris = 0, rig = true, sheetOff = 0;
  for (const part of data.parts) {
    const bp = G.buildPart(part), mesh = G.partMesh(part, fan);
    tris += (mesh.paper.length + mesh.foam.length + mesh.bare.length) / 3;
    chk(mesh.bone.length * 3 === mesh.pos.length && Math.max(...mesh.paper, ...mesh.foam) < mesh.bone.length && mesh.pos.every(Number.isFinite), `${n} ${part.id}: malla correcta`);
    for (const c of part.copies) {
      const st = data.steps.find((s) => s.copies.includes(c.id)) || {}, opt = (f) => ({ layout: L, mats: G.facetMatrices(bp, f), dir: st.dir });
      sheetOff = Math.max(sheetOff, dist(G.apply(G.copyMatrix(bp, c, 0, opt(0)), bp.center), G.apply(G.sheetPose(c, L, bp.t), bp.center)));
      let prev = null;
      for (let k = 0; k <= 300; k++) {                                // barra maestra entera: sin saltos ni deformaciones
        const s = k / 100, f = s <= 1 ? 0 : s >= 2 ? 1 : s - 1, o = opt(f), M = G.copyMatrix(bp, c, s, o), p = G.apply(M, bp.center);
        rig = rig && rigid(M);
        if (prev) jump = Math.max(jump, dist(p, prev) / Math.max(200, dist(G.apply(c.M, bp.center), G.apply(G.sheetPose(c, L, bp.t), bp.center))));
        if (s >= 1 && s <= 2) low = Math.max(low, Math.abs(G.poseBox(bp, M, o.mats)[2] - L.z));
        prev = p;
      }
      chk(near(G.copyMatrix(bp, c, 3, opt(1)), c.M, 1e-9), `${n} ${c.id}: pegado = M del servidor`);
      const sep = G.apply(G.copyMatrix(bp, c, 3, { ...opt(1), separate: 1 }), [0, 0, 0]), m0 = G.apply(c.M, [0, 0, 0]);
      chk(near(sep, m0.map((v, i) => v + c.explode[i]), 1e-9), `${n} ${c.id}: separar = M + explode`);
    }
  }
  chk(rig, `${n}: todo el recorrido es rígido`);
  chk(sheetOff < 1e-9, `${n}: parada 0 = la plancha`);
  chk(jump < 0.12, `${n}: sin saltos (mayor paso ${(jump * 100).toFixed(1)} % del recorrido)`);
  chk(low < 1e-6, `${n}: al doblar siempre se apoya en la mesa (${low.toFixed(4)} mm)`);
  console.log(`${n}: ${T.stats.parts} piezas, ${T.stats.copies} copias, ${T.stats.hinges} pliegues, ${T.stats.joints} uniones · estirado ${T.stats.stretch.toExponential(1)} · pliegue abierto ${T.stats.open.toExponential(1)} mm · uniones a ≤ ${T.stats.joint.toFixed(2)} mm · ${tris} triángulos${T.warn.length ? ` · avisos ${T.warn.length}: ${T.warn[0]}` : ''}`);
}
console.log(`${ok} bien, ${bad} mal`);
process.exit(bad ? 1 : 0);
