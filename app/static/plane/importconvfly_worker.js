// «Convertir»: las cuentas de vuelo (importconvfly.js) fuera de la página, para que girar el avión no dé tirones: buscar el gemelo son de 0,3 a 1 s seguidos. Sólo puede leer nuestras tablas (CSP en app/public.py).
//   → {id, f:'twin'|'equip'|'fly'|'settle'|'propose', a:[…]}   (un gemelo viaja como {gemelo: número}) · {id, L} contesta a un «ask»
//   ← {hello} · {id, r} · {id, e} · {id, ask:[C, eq]}
import * as F from './importconvfly.js?v=1';
const T = new Map(), W = new Map(); let n = 0;
const keep = (tw) => { let k = [...T].find(([, v]) => v === tw); if (!k) { T.set(++n, tw); k = [n]; if (T.size > 6) T.delete(T.keys().next().value); } return { gemelo: k[0], design: tw.design, frame: tw.frame }; }, real = (v) => (v && v.gemelo ? T.get(v.gemelo) : v);
self.onmessage = async ({ data: d }) => {
  if ('L' in d || d.stop) { const w = W.get(d.id); W.delete(d.id); if (w) d.stop ? w[1](new Error('abort')) : w[0](d.L); return; }
  try {
    const a = d.a.map(real); let r; if (d.f === 'settle') { r = await F.settle(a[0], a[1], (C, eq) => new Promise((ok, no) => { W.set(d.id, [ok, no]); self.postMessage({ id: d.id, ask: [C, eq] }); })); r = { ...r, L: null, tw: keep(r.tw || a[0]) }; } else { r = await F[d.f](...a); if (d.f === 'twin') r = keep(r); }
    self.postMessage({ id: d.id, r });
  } catch (e) { self.postMessage({ id: d.id, e: String((e && e.message) || e), stack: String((e && e.stack) || '') }); }
};
self.postMessage({ hello: 1 });
