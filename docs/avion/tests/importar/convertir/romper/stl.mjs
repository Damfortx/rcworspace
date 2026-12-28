// node stl.mjs <n.º> <salida.stl>
import { writeFileSync } from 'node:fs'; import { make } from './modelos30.mjs'; const p = make(+process.argv[2]).pos, n = p.length / 9, b = Buffer.alloc(84 + 50 * n); b.writeUInt32LE(n, 80); for (let t = 0; t < n; t++) for (let k = 0; k < 9; k++) b.writeFloatLE(p[9 * t + k], 84 + 50 * t + 12 + 4 * k); writeFileSync(process.argv[3], b);
