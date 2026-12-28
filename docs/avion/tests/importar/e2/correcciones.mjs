// Todas las correcciones de la ventana sobre los 36 aviones y los ajenos: motor, tren, cola y nº de alas. node e2/correcciones.mjs i/n <salida.jsonl>
// Cada una tiene que dar un diseño limpio (cleanDesign no lo cambia), sin números raros, y con lo que se pidió o una nota que diga que no se puede.
import { appendFileSync } from 'node:fs'; import * as Gn from '../gen.mjs'; import { mod, ctx, G, getAf, B } from '../lib.mjs';
const { measure } = await mod('importmeasure.js?v=1'), C = await mod('importfit.js?v=1'), { cleanDesign } = await mod('share.js?v=1'), [i, n] = process.argv[2].split('/').map(Number), out = process.argv[3];
const J = [...Gn.IDS.map((id) => () => Gn.workshop(id)), ...Gn.FOREIGN.map((f) => () => Gn.foreign(f))], OPT = [...['nose', 'pusher', 'pylon', 'twin', 'quad', 'edf', 'edf_pods', 'none'].map((engine) => ({ engine })), ...['none', 'tricycle', 'taildragger', 'skid', 'floats'].map((gear) => ({ gear })), ...G.TAIL_TYPES.map((tail) => ({ tail })), ...[1, 2, 3].map((wings) => ({ wings })), { span: 400 }, { span: 2500 }, { span: 1, lang: 'en' }, { engine: 'xx', gear: null, tail: 5, wings: NaN, span: 'a' }];
for (let j = i; j < J.length; j += n) {
  const m = J[j](), M = measure(m.pos), frozen = JSON.stringify(M);
  for (const o of OPT) {
    const what = JSON.stringify(o), id = `${m.id} ${what}`; const bad = [];
    try {
      const t = performance.now(), D = C.toDesign(M, { span: 1000, ...o }, ctx), ms = performance.now() - t, d = D.design, fw = G.isFW(d); if (JSON.stringify(M) !== frozen) bad.push('cambia la medida'); if (JSON.stringify(cleanDesign(d)) !== JSON.stringify(d)) bad.push('cleanDesign lo cambia');
      if (/null/.test(JSON.stringify([d.wing.span, d.wing.root_chord, d.fuselage, d.htail.x])) && !fw && JSON.stringify([d.wing.span, d.wing.root_chord, d.htail.x]).includes('null')) bad.push('número raro');
      const P = C.soup(d, getAf); if (!P.length || P.some((v) => !Number.isFinite(v))) bad.push('malla rara');
      const got = fw ? {} : { engine: d.engines.layout, gear: d.gear.kind, tail: G.tailType(d) };
      if (!fw && o.engine && o.engine !== 'xx' && got.engine !== o.engine && !D.notes.includes('engine_no')) bad.push('motor callado ' + got.engine); if (!fw && o.engine && got.engine !== o.engine && D.can.engine.includes(o.engine)) bad.push('«can» promete un motor que no pone');
      if (!fw && o.gear && got.gear !== o.gear && D.can.gear.includes(o.gear)) bad.push('«can» promete un tren que no pone'); if (!fw && typeof o.tail === 'string' && got.tail !== o.tail && D.can.tail.includes(o.tail)) bad.push('«can» promete una cola que no pone: ' + got.tail);
      if (o.wings === 2 && !['biplane', 'canard', 'tandem'].includes(G.layoutOf(d)) && !fw || o.wings === 3 && G.layoutOf(d) !== 'triplane' && !fw) bad.push('alas ' + G.layoutOf(d));
      const w = G.checks(d, getAf, []).filter((c) => ['bad', 'err', 'error'].includes(c.lvl)); if (w.length) bad.push('error del taller: ' + w[0].msg);
      if (d.name !== (o.lang === 'en' ? 'My model' : 'Mi modelo')) bad.push('nombre'); console.log(JSON.stringify({ id, bad, ms: Math.round(ms), notes: D.notes, fw })); if (out) appendFileSync(`${out}.${i}`, JSON.stringify({ id, design: d }) + '\n');
    } catch (e) { console.log(JSON.stringify({ id, bad: ['EXC ' + String(e.stack).split('\n').slice(0, 2).join(' ')] })); }
  }
}
void B;
