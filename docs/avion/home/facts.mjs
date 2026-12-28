// Piezas, planchas y hojas de los 36 para la portada: se leen de deploy/ready.   node docs/avion/home/facts.mjs && node docs/avion/home/build.mjs
// Hay que repetirlo después de cada precompute que cambie planos o piezas (test_home.py avisa si no cuadra).
import fs from 'fs'; import path from 'path'; import z from 'zlib'; import { fileURLToPath } from 'url';
const H = path.dirname(fileURLToPath(import.meta.url)), R = path.join(H, '../../../deploy/ready'), OUT = path.join(H, 'facts.json');
const ix = JSON.parse(fs.readFileSync(R + '/index.json')).results, F = {}, raw = (f) => z.brotliDecompressSync(fs.readFileSync(R + '/r/' + f));
for (const v of Object.values(ix)) {
  const [t, ...r] = v.what.split(' '), w = r.join(' '), o = F[t] ??= {};
  if (w === '/build') { const b = raw(v.f); o.k3 = JSON.parse(b.subarray(4, 4 + b.readUInt32LE(0))).j.pieces.length; }
  else if (w === '/foam') { const j = JSON.parse(raw(v.f)); (o.b ??= [])[j.foam.page === 'Letter' ? 0 : 1] = j.sheets.length; }
  else if (/^\/foam\/pdf (Letter|A4) en$/.test(w)) (o.q ??= [])[w.includes('Letter') ? 0 : 1] = +/\/Count (\d+)/.exec(raw(v.f).toString('latin1'))[1];
}
const old = JSON.parse(fs.readFileSync(OUT)); let n = 0;
for (const [t, o] of Object.entries(old)) {
  const f = F[t]; if (!f) throw Error('falta ' + t);
  for (const [k, v] of Object.entries({ pieces: f.k3, sheetsUS: f.b[0], sheetsA4: f.b[1], pagesUS: f.q[0], pagesA4: f.q[1] })) if (o[k] !== v) { if (!(k in o)) throw Error(t + ': facts.json no tiene ' + k); o[k] = v; n++; }
}
fs.writeFileSync(OUT, JSON.stringify(old)); console.log(n, 'datos cambiados');
