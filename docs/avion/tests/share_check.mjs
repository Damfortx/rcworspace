// Enlaces para compartir (share.js) sin navegador: los 111 diseños de muestra van y vuelven iguales, y los enlaces hechos a mala idea no pasan. Lo llama test_simple_ui.py enlaces.
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const T = path.dirname(fileURLToPath(import.meta.url)), PL = path.join(T, '../../../app/static/plane');
const { encode, readHash, cleanDesign } = await import(path.join(PL, 'share.js'));
const { fillDefaults, stats } = await import(path.join(PL, 'geom.js') + '?v=3');
let ok = 0, bad = 0, max = 0;
const chk = (c, m) => { if (c) ok++; else { bad++; console.log('  ✗', m); } };
for (const f of fs.readdirSync(path.join(T, 'designs')).filter((f) => f.endsWith('.json'))) {
  for (const [k, d] of Object.entries(JSON.parse(fs.readFileSync(path.join(T, 'designs', f))).designs)) {
    const h = '#p=' + await encode(d); max = Math.max(max, h.length);
    const { balanceLab: _b, ...e } = d; chk(JSON.stringify(cleanDesign(await readHash(h))) === JSON.stringify(e), `${f} ${k} cambia al compartirlo`);
  }
}
chk(max < 4000, `enlace demasiado largo: ${max}`);
const base = () => JSON.parse(fs.readFileSync(path.join(T, 'designs/trainer.json'))).designs.def, mut = (fn) => { const d = base(); fn(d); return d; };
// lo que entra raro sale como un avión normal: sin marcas de HTML y con todas sus medidas
const X = '"><img src=x onerror=alert(1)>', odd = [(d) => { d.name = X; d.wing.airfoil = X; d.extra = { a: [X] }; }, (d) => { d.wing.span = 'x onload=alert(1)'; }, (d) => { d.wing.spars = 'zz'; }, (d) => { d.wing.spars = Array(150).fill({ pos: 0.2, d: 5 }); }, (d) => { d.wing.spars = [null, 3, {}, { pos: 'a', d: 1 }]; },
  (d) => { d.cuts = { wing: 5, htail: [{}], vtail: [null] }; }, (d) => { d.cuts = 7; }, (d) => { d.fuselage = []; }, (d) => { d.print = { bed: [1] }; }, (d) => { d.wing = {}; }, (d) => { d.wing.span = 99999; d.wing.structure.rib_spacing = 0.0001; }, (d) => { d.wing2 = { span: 1 }; }, (d) => { d.mass = null; }];
for (const [i, f] of odd.entries()) {
  try {
    const c = cleanDesign(JSON.parse(JSON.stringify(mut(f)))), s = JSON.stringify(c); chk(!/[<>=`]/.test(s), `raro ${i}: pasan marcas de HTML`);
    const d = fillDefaults(c); chk(Number.isFinite(d.wing.span) && d.wing.span <= 5000 && d.wing.structure.rib_spacing >= 10 && Array.isArray(d.wing.spars) && d.wing.spars.length <= 8 && d.print.bed.length === 3, `raro ${i}: medidas`); chk(Number.isFinite(stats(d).cg_from_le ?? 0), `raro ${i}: sin cálculo`);
  } catch (e) { chk(false, `raro ${i}: ${e.message}`); }
}
const b64 = (s) => Buffer.from(s).toString('base64url');
const deep = '{"wing":{"a":' + '['.repeat(40) + ']'.repeat(40) + '}}', proto = cleanDesign(JSON.parse('{"wing":{"span":900},"__proto__":{"x":1},"constructor":{"y":1}}'));
chk(proto.x === undefined && !Object.hasOwn(proto, 'constructor') && ({}).x === undefined, 'claves peligrosas');
for (const [n, h] of Object.entries({ vacio: '#p=', roto: '#p=1.zzzz', cortado: ('#p=' + await encode(base())).slice(0, 300), letras: '#p=0.%%%', otro: '#p=0.' + b64('{}'), lista: '#p=0.' + b64('[]'), infinito: '#p=0.' + b64('{"wing":{"span":1e999}}'), hondo: '#p=0.' + b64(deep), enorme: '#p=0.' + 'A'.repeat(30000),
  bomba: '#p=1.' + Buffer.from(await new Response(new Blob([' '.repeat(3e6)]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer()).toString('base64url') })) {
  let e = null; try { cleanDesign(await readHash(h)); } catch (x) { e = x; } chk(e, `el enlace «${n}» no debería abrirse`);
}
console.log(JSON.stringify({ ok, bad, largo: max })); process.exit(bad ? 1 : 0);
