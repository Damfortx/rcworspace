// node haz.mjs entrada.zip salida.zip programa idioma capa borde  → {placas, nombres, archivos}: lo mismo que hace la página al pulsar «Bajar piezas»
import fs from 'node:fs';
const { project } = await import(new URL('../../../../app/static/plane/print3mf.js', import.meta.url));
const [,, src, dst, prog, lang, layer, brim] = process.argv, r = await project(new Blob([fs.readFileSync(src)]), { prog, lang, layer: +layer, brim: brim === '1' });
fs.writeFileSync(dst, Buffer.from(await r.blob.arrayBuffer())); console.log(JSON.stringify({ plates: r.plates, names: r.names || [], files: r.files }));
