// Los escritores de muestras.mjs (STL, OBJ, 3MF, ZIP) sin que escriba nada
import { readFileSync } from 'node:fs'; const src = readFileSync(new URL('../muestras.mjs', import.meta.url), 'utf8').split('const w = (n, b)')[0].replace(/^const OUT.*$/m, '').replace("'./gen.mjs'", `'${new URL('../gen.mjs', import.meta.url)}'`);
export const { zip, model3, stlBin, stlTxt, obj } = await import('data:text/javascript,' + encodeURIComponent(src));
