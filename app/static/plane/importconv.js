// «Convertir»: reparte el trabajo entre Workers (importconv_worker.js) y guarda las piezas ya hechas. El modelo no sale del navegador.
//   start({pos, M, small}) → job      pos = triángulos en ejes del archivo · M = su medida · small = teléfono o poca memoria
//   job.plan(C, eq) → L               el siguiente cancela el anterior (code 'abort'); y para make(), que se queda con lo hecho
//   job.make({onPart(pz, hechas, total), signal}) → [Pz]   con .ok .bad .cover  (una pieza que no sale no lo hace fallar: ok:false y su why)
//   job.zip(files, {lang, onPart, signal}) → Blob          files = [{name, text}] o una función (piezas) → eso mismo, para cuando la guía necesita el peso de verdad
//   job.close()                       mata los Workers en el acto
// Errores: Error.code = 'abort' | 'time' | 'memory' | 'part' (.part, .bad) | 'broken' | 'old'
import { Zip, stlSoft, fileOf } from './importconvzip.js?v=1';
const URL_ = new URL('./importconv_worker.js?v=1', import.meta.url);
export const LIMITS = { pc: { workers: 2, h: null, part: 60e3, all: 240e3, store: 260e6 }, small: { workers: 1, h: 0.8, part: 60e3, all: 360e3, store: 0 } };
const err = (code, more = {}) => Object.assign(new Error(code), { name: code === 'abort' ? 'AbortError' : 'ConvertError', code }, more);
const idle = () => new Promise((ok) => setTimeout(ok));

/* un Worker con el modelo dentro. ask() espera su turno; kill() lo suelta en el acto */
class Hand {
  constructor(data) {
    this.wait = null; this.ver = -1; this.busy = null; this.dead = false; let up = false; this.ready = new Promise((ok, no) => { this.fail = no; try { this.w = new Worker(URL_, { type: 'module' }); } catch { no(err('old')); return; }
      const late = setTimeout(() => this.kill('old'), 30000); this.w.onerror = (e) => { if (e.preventDefault) e.preventDefault(); this.kill(up ? 'memory' : 'old', e.message); }; this.w.onmessageerror = () => this.kill('memory');
      this.w.onmessage = ({ data: d }) => { if (d.hello) { up = true; clearTimeout(late); this.send({ op: 'load', ...data }).then(() => ok(this), no); return; } const q = this.wait; if (!q || d.id !== q.id) return; this.wait = null; if (d.ok) q.ok(d); else q.no(err(d.code, { part: d.part, detail: d.msg })); }; }); this.ready.catch(() => {});
  }
  send(m) { return new Promise((ok, no) => { if (this.dead) { no(err('abort')); return; } const id = (this.n = (this.n || 0) + 1); this.wait = { id, ok, no }; this.w.postMessage({ id, ...m }); }); }
  async ask(m) { const before = this.last || this.ready, go = (async () => { try { await before; } catch { /* lo cuenta quien lo pidió */ } await this.ready; return this.send(m); })(); this.last = go; go.catch(() => {}); return go; }
  kill(code = 'abort', detail) { if (this.dead) return; this.dead = true; if (this.w) { this.w.onmessage = this.w.onerror = this.w.onmessageerror = null; this.w.terminate(); this.w = null; } const e = err(code, { detail }), q = this.wait; this.wait = null; this.fail(e); if (q) q.no(e); }
}

/* ¿cubren las piezas toda la piel? Cada una trae los puntos que toca; aquí se juntan */
export function cover(L, list) {
  const n = L.want.length, D = new Uint16Array(n).fill(65535); for (const p of list) if (p.ci) for (let i = 0; i < p.ci.length; i++) if (p.cd[i] < D[p.ci[i]]) D[p.ci[i]] = p.cd[i];
  const A = []; for (let i = 0; i < n; i++) if (L.want[i]) A.push(D[i]); A.sort((a, b) => a - b); const m = A.length; if (!m) return { half: 0, p90: 0, near: 0, far: 100, ok: false };
  const under = (v) => 100 * A.filter((q) => q <= v).length / m, near = under(50), far = 100 - under(499), at = (q) => Math.min(5, A[Math.floor(q * (m - 1))] / 100); return { half: at(0.5), p90: at(0.9), near, far, ok: near >= 88 && far <= 0.6 };
}

export function start({ pos, M, small = false }) {
  const K = small ? LIMITS.small : LIMITS.pc, data = { pos, M, h: K.h }, store = new Map(); let planner = null, hands = [], cur = null, ver = 0, job = null, closed = false, last = null, asking = 0;
  const hand = () => new Hand(data), size = (p) => (p.V ? p.V.byteLength + p.T.byteLength : 0) + 4 * p.ci.length;
  const put = (p) => { store.delete(p.key); store.set(p.key, p); let s = 0; for (const q of store.values()) s += size(q); if (K.store) for (const [k, q] of store) { if (s < K.store) break; if (cur && cur.L.parts.some((r) => r.key === k)) continue; s -= size(q); store.delete(k); } };
  const alive = () => { if (closed) throw err('abort'); };
  const stopMake = (code) => { const j = job; job = null; if (j) j.stop(code); };

  async function plan(C, eq = null) {
    alive(); const mine = ++asking; stopMake('abort');
    if (small) { if (hands[0] && hands[0].busy) { hands[0].kill(); hands = []; } planner = hands[0] && !hands[0].dead ? hands[0] : (hands[0] = hand()); }
    if (!planner || planner.dead) planner = hand(); const me = planner, w = me.turn || Promise.resolve(); let free; me.turn = new Promise((ok) => { free = ok; });
    try { await w; if (mine !== asking || closed) throw err('abort'); const late = setTimeout(() => me.kill('time'), K.part); let r; try { r = await me.ask({ op: 'plan', C, eq }); } finally { clearTimeout(late); } if (mine !== asking || closed) throw err('abort'); ver++; me.ver = ver; cur = { L: r.L, C, eq, ver }; last = null; r.L.ms = r.ms; return r.L; }
    finally { free(); }
  }

  /* todas las piezas del último plano. each(pz) se espera: así, en el teléfono, cada una se mete en el ZIP y se olvida */
  function make({ onPart = null, signal = null, each = null } = {}) {
    if (closed) return Promise.reject(err('abort')); if (!cur) return Promise.reject(err('broken', { detail: 'plan' })); if (signal && signal.aborted) return Promise.reject(err('abort')); stopMake('abort'); const { L, C, eq } = cur, v = cur.ver;
    return new Promise((yes, no) => {
      const out = new Array(L.parts.length), todo = [], solo = []; let done = 0, over = false; const total = L.parts.length;
      const end = (f, x) => { if (over) return; over = true; clearTimeout(clock); if (signal) signal.removeEventListener('abort', cancel); if (job === me) job = null; f(x); }, me = { stop: (code) => { const keep = new Set(cur ? cur.L.parts.map((p) => p.key) : []); end(no, err(code)); if (code !== 'later') for (const h of hands) if (h.busy && !keep.has(h.busy)) h.kill(); } };
      const cancel = () => { for (const h of hands) if (h.busy) h.kill(); end(no, err('abort')); }, clock = setTimeout(() => { for (const h of hands) if (h.busy) h.kill(); end(no, err('time')); }, K.all); if (signal) signal.addEventListener('abort', cancel, { once: true }); job = me;
      const give = async (i, p) => { const { id, group, side, up, base, count } = L.parts[i], r = { ...p, id, group, side: side ? 1 : 0, up, base, count }; if (each) await each(r); if (over) return; out[i] = small ? { ...r, V: null, T: null } : r; done++; if (onPart) onPart(out[i], done, total); };
      const lost = (i, why) => { const p = L.parts[i]; return give(i, { key: p.key, V: null, T: null, vol: 0, cg: [0, 0, 0], lo: p.lo, hi: p.hi, tris: 0, thin1: 0, ok: false, why, ci: new Uint16Array(0), cd: new Uint16Array(0) }); };
      const ready = async (n) => { let h = hands[n]; if (!h || h.dead) h = hands[n] = small && planner && !planner.dead ? planner : hand(); if (h.ver !== v) { await h.ask({ op: 'plan', C, eq, show: false, drop: L.drop }); h.ver = v; } return h; };
      const one = async (n, i, again) => {                                                // una pieza en el Worker n
        const part = L.parts[i]; let h, late = 0; try { h = await ready(n); if (over) return; h.busy = part.key; late = setTimeout(() => h.kill('time'), K.part); const { p } = await h.ask({ op: 'part', key: part.key }); if (!small) put(p); if (!over) await give(i, p); }
        catch (e) { if (over) return; if (e.code === 'time') await lost(i, 'time'); else if (e.code === 'memory') { if (again) await lost(i, 'memory'); else solo.push(i); if (h && !h.dead) h.kill(); } else if (e.code === 'old') throw e; else if (e.code === 'abort') { if (!again) solo.push(i); else throw e; } else { await lost(i, e.code || 'broken'); if (out[i]) out[i].detail = e.detail || String(e); } }
        finally { clearTimeout(late); if (h) h.busy = null; } };
      const line = async (n) => { while (todo.length && !over) await one(n, todo.shift(), false); };
      (async () => {
        for (let i = 0; i < total; i++) { const p = store.get(L.parts[i].key); if (p) { store.delete(p.key); store.set(p.key, p); await give(i, p); } else todo.push(i); }
        todo.sort((a, b) => L.size[b] - L.size[a]); await Promise.all(Array.from({ length: Math.min(K.workers, todo.length) }, (_, n) => line(n)));
        if (solo.length && !over) { for (const h of hands.slice(1)) h.kill(); while (solo.length && !over) await one(0, solo.shift(), true); }                  // las que no cupieron en memoria, de una en una y sin nadie al lado
        if (over) return; const c = cover(L, out), bad = out.filter((p) => !p.ok).map((p) => ({ id: p.id, why: p.why })); if (!c.ok && !bad.length) bad.push({ id: null, why: 'cover' }); last = Object.assign(out, { ok: !bad.length, bad, cover: c }); end(yes, last);
      })().catch((e) => end(no, e.code ? e : err('broken', { detail: String(e && e.stack) })));
    });
  }

  async function zip(files = [], { lang = 'en', onPart = null, signal = null } = {}) {
    const z = new Zip(), add = async (p) => { if (!p.ok) throw err('part', { part: p.id, bad: [{ id: p.id, why: p.why }] }); for (let k = 0; k < (p.split ? p.split.length : 1); k++) for (const s of p.side ? ['r', 'l'] : ['']) { await z.add(fileOf(p, s, lang, k), await stlSoft(p, s === 'l', p.split ? k : null)); await idle(); } };
    const list = await make({ onPart, signal, each: small ? add : null }); if (!list.ok) throw err('part', { part: list.bad[0].id, bad: list.bad }); if (!small) for (const p of list) { if (signal && signal.aborted) throw err('abort'); await add(p); }
    for (const f of typeof files === 'function' ? await files(list) : files) await z.add(f.name, f.text ?? f.data); return z.done();
  }
  function close() { if (closed) return; closed = true; asking++; stopMake('abort'); for (const h of hands) h.kill(); if (planner) planner.kill(); hands = []; planner = null; store.clear(); cur = last = null; }
  return { plan, make, zip, close, small, get L() { return cur && cur.L; }, get last() { return last; }, get stored() { return store.size; } };
}
