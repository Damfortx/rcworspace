// Sin equipo apuntado, el taller tiene que decir lo mismo que antes: huella de los 37 aviones a tres tamaños (diseño, electrónica y equilibrio).
//   node igual.mjs            RAIZ=<otra carpeta del proyecto> node igual.mjs      → las dos huellas, iguales
import { SZ, EQ, bal, diseno } from './lib.mjs'; import crypto from 'node:crypto';
const h = crypto.createHash('sha1'), ver = process.argv[2] === 'ver'; for (const T of SZ.TYPES) for (const s of Object.values(T.span)) { const d = diseno(T.id, s), x = JSON.stringify(d) + SZ.summary(d, T).elecText + EQ.decir(bal(d)).text; h.update(x); if (ver) console.log(T.id, s, crypto.createHash('sha1').update(x).digest('hex').slice(0, 10), EQ.decir(bal(d)).text.slice(0, 160)); }
console.log(h.digest('hex'));
