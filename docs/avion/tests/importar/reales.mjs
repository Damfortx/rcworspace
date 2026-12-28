// Piezas de verdad (OpenCascade: huecos, costillas, encajes, tubos) ya calculadas en deploy/ready, montadas en su sitio. Sólo se leen. → {id, pos, truth}
import { readFileSync, writeFileSync } from 'node:fs'; import { brotliDecompressSync } from 'node:zlib'; import path from 'node:path'; import { ROOT, TREE, HERE, design } from './lib.mjs'; import { truthOf } from './gen.mjs';
const R = path.join(ROOT, 'deploy/ready'), IX = JSON.parse(readFileSync(path.join(R, 'index.json'), 'utf8')).results;
const src = readFileSync(path.join(TREE, 'app/static/plane/ready.js'), 'utf8'), i = src.indexOf('// ------------------------------------------------------------------ abrir un paquete'), j = src.indexOf('\nasync function zip(');
const { open, build } = await import('data:text/javascript,' + encodeURIComponent(src.slice(i, j) + '\nexport { open, build };'));
export async function real(id) {
  const e = Object.values(IX).find((v) => v.what === `${id} /build`); if (!e) return null; const b = brotliDecompressSync(readFileSync(path.join(R, 'r', e.f))), ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.length); let J;
  if (e.f.includes('.json')) J = JSON.parse(b.toString()); else { const r = await build(open(ab)); J = r instanceof Response ? await r.json() : r; }
  const M = J.pieces.map((p) => p.mesh).filter(Boolean); let n = 0; for (const m of M) n += m.i.length; const pos = new Float32Array(3 * n); let k = 0; for (const m of M) for (const q of m.i) { pos[k++] = m.v[3 * q]; pos[k++] = m.v[3 * q + 1]; pos[k++] = m.v[3 * q + 2]; }
  return { id: `real/${id}`, pos, truth: truthOf(design(id, 'def')), pieces: M.length };
}
void writeFileSync; void HERE;
