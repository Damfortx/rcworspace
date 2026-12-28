// Prueba de «Por partes» (foldblocks.js): node test_foldblocks.mjs [-v] carpeta_con_json_de_/foam/fold | archivo.json …
// Además de que no falte ni sobre nada: cada pieza nueva toca algo que ya está puesto (nada flota), entra sin atravesar lo hecho, se llama
// como en el plano, y ningún paso del servidor se queda sin su sitio (servos, varillas…).
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const here = path.dirname(fileURLToPath(import.meta.url)), B = await import(path.join(here, '../../../app/static/plane/foldblocks.js')), G = await import(path.join(here, '../../../app/static/plane/foldgeo.js'));
let args = process.argv.slice(2).filter((a) => a !== '-v'); const v = process.argv.includes('-v'); if (!args.length) args = [path.join(here, 'fold')];
const files = args.flatMap((a) => (fs.statSync(a).isDirectory() ? fs.readdirSync(a).filter((f) => f.endsWith('.json')).map((f) => path.join(a, f)) : [a])); let ok = 0, bad = 0, micros = 0; const worst = [];
const chk = (c, t) => { if (c) ok++; else { bad++; console.log('  ✗', t); } };
for (const f of files) {
  const d = JSON.parse(fs.readFileSync(f)); if (!d.steps || /^mini_/.test(path.basename(f))) continue; const n = path.basename(f, '.json'), L = B.blocks(d), all = d.parts.flatMap((p) => p.copies.map((c) => c.id)), seen = new Map(), J = new Map(), F = new Map(), src = new Set(), X = new Map();
  if (v) console.log(n, L.map((b) => `${b.name}[${b.level}] ${b.pieces}p/${b.steps}s`).join(' · '));
  for (const b of L) {
    const q = B.blockData(d, b, L), t = `${n} · ${b.name}`, pre = new Set(q.pre), ctx = new Set(q.context), arr = new Map(), at = new Map(), info = new Map(); for (const p of q.parts) for (const c of p.copies) info.set(c.id, { p, c });
    chk(q.steps.length === b.steps, `${t}: la tarjeta dice ${b.steps} pasitos y son ${q.steps.length}`); micros += q.steps.length;
    q.steps.forEach((s, i) => { if (s.src) src.add(s.src); s.copies.forEach((c) => { chk(!at.has(c), `${t}: ${c} sale dos veces`); at.set(c, i); }); (s.moves || []).forEach((m) => m.copies.forEach((c) => { chk(pre.has(c) && !arr.has(c), `${t}: ${c} llega mal`); arr.set(c, i); })); if (!s.copies.length) s.folds.forEach((x) => { const k = b.id + x; F.set(k, (F.get(k) || 0) + 1); }); });
    b.copies.forEach((c) => { seen.set(c, (seen.get(c) || 0) + 1); chk(at.has(c) || arr.has(c), `${t}: ${c} no sale en ningún pasito`); }); const when = (c) => (pre.has(c) ? arr.get(c) ?? -1 : at.get(c));
    q.joints.forEach((j) => { J.set(j.id, (J.get(j.id) || 0) + 1); chk(when(j.a.copy) <= j.step - 1 && when(j.b.copy) <= j.step - 1, `${t}: la unión ${j.id} (${j.letter}) antes de tener sus piezas`); });
    chk(q.steps.every((s) => s.title && s.text && !/undefined|null|NaN|en cada mitad/.test(s.title + s.text)), `${t}: texto de un paso ${JSON.stringify(q.steps.find((s) => !s.title || !s.text || /undefined|null|NaN|en cada mitad/.test(s.title + s.text)))}`); chk(q.steps.length > 0, `${t}: sin pasos`); chk(!q.sheets.includes(undefined), `${t}: plancha`);
    if (b.level === 1) { const T = G.selfTest(q); chk(!T.bad.some((x) => /no existe|sale en/.test(x) && !/sale en 0/.test(x)), `${t}: ${T.bad.slice(0, 3)}`); }
    chk(B.thumb(d, b.all).includes('<path'), `${t}: dibujo`);
    // nada flota: lo nuevo se une a algo que ya está (salvo lo primero de cada tanda, las plantillas y las láminas de un ala de varios tramos, que se unen al final)
    const link = new Map(); for (const j of [...q.joints]) for (const [x, y] of [[j.a.copy, j.b.copy], [j.b.copy, j.a.copy]]) { if (!link.has(x)) link.set(x, new Set()); link.get(x).add(y); }
    const now = new Set([...pre].filter((c) => !arr.has(c))), ever = new Set([...info.keys()].filter((c) => (link.get(c) || new Set()).size)); let group = null, closed = new Set(), last = new Map(); for (const [x] of info) { const p = info.get(x).p; q.steps.forEach((s, i) => { if (s.folds.includes(p.id) && (s.copies.includes(x) || !s.copies.length)) last.set(x, i); }); }
    q.steps.forEach((s, i) => {
      const g = (s.focus || []).join(); if (s.focus && g !== group && !s.quiet) { if (!s.bench) now.clear(); group = g; }
      const nu = [...s.copies, ...(s.moves || []).flatMap((m) => m.copies)], aux = (c) => info.get(c).p.aux || info.get(c).p.group === 'template';
      if (nu.length && !s.quiet && [...now].some((c) => !ctx.has(c))) for (const c of s.copies) if (!aux(c) && ever.has(c)) chk([...(link.get(c) || [])].some((o) => now.has(o) || nu.includes(o)) || info.get(c).p.group === 'wing' || (s.bench || []).some((o) => (link.get(c) || new Set()).has(o)), `${t} ${i + 1} «${s.title}»: ${c} queda flotando`);
      // entra sin atravesar lo que ya está
      if (now.size && nu.length && !s.quiet) { const open = (c) => at.get(c) < i && last.get(c) > i; for (const [ids, dir] of s.moves ? s.moves.map((m) => [m.copies, m.dir]) : s.copies.map((c) => [[c], info.get(c).c.dir || s.dir])) { const k = B.bump(info, ids, [...now], dir, open); if (k > 0.3) worst.push([k, `${t} ${i + 1} «${s.title}» por ${dir.map((x) => x.toFixed(1))}`]); chk(k <= 0.6, `${t} ${i + 1} «${s.title}»: atraviesa lo ya puesto (${(100 * k).toFixed(0)} %)`); } }
      nu.forEach((c) => now.add(c));
    });
    q.extras.forEach((e) => { if (e.step) X.set(e.id, (X.get(e.id) || 0) + 1); chk(!e.with || info.has(e.with), `${t}: ${e.id} va con una pieza que no está`); });
  }
  all.forEach((c) => chk(seen.get(c) === 1, `${n}: ${c} está en ${seen.get(c) || 0} partes`)); d.joints.filter((j) => j.a && j.b).forEach((j) => chk(J.get(j.id) === 1, `${n}: la unión ${j.id} (paso ${j.step}, ${j.a.copy}–${j.b.copy}) sale ${J.get(j.id) || 0} veces`)); chk([...F.values()].every((x) => x === 1), `${n}: algo se dobla dos veces`);
  d.steps.forEach((s) => chk(src.has(s.n) || s.copies.length || s.joints.length || (s.moves || []).length || s.folds.length, `${n}: el paso ${s.n} «${s.title}» no está en ninguna parte`));
  (d.extras || []).forEach((e) => chk(X.get(e.id) === 1, `${n}: ${e.id} llega ${X.get(e.id) || 0} veces`));
  // la página dice lo mismo que el plano
  for (const p of d.parts) for (const c of p.copies) { chk(!c.name || B.copyName(p, c) === c.name, `${n}: nombre de ${c.id}`); const b = L.find((x) => x.kind === 'half' && x.copies.includes(c.id)), sd = /del lado (derecho|izquierdo)/.exec((b || {}).name || ''); if (sd && c.side) chk((sd[1] === 'derecho') === (c.side === 'R') && (!c.place || c.place.includes(sd[1])), `${n}: ${c.id} en «${b.name}» pero ${c.place}`); }
}
worst.sort((a, b) => b[0] - a[0]); if (v) for (const [k, t] of worst.slice(0, 25)) console.log(`  roza ${(100 * k).toFixed(0)} % ${t}`);
console.log(`${files.length} archivos, ${micros} pasitos: ${ok} bien, ${bad} mal`); process.exit(bad ? 1 : 0);
