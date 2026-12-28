// Lee un modelo 3D de la persona en un Worker (importmesh_worker.js) y lo mide. El archivo no sale del navegador: el Worker no tiene red.
//   readModel(files, {onProgress(step, done), signal}) → {tris, view, unit, M, note}   (falla con Error.code: ver CODES)
//   remeasure({R}) → M con el giro de la persona · close() suelta la memoria · limits() · kindOf(file)
export const CODES = ['empty', 'type', 'step', 'big', 'many', 'files', 'zip', 'packed', 'bin', 'old1', 'broken', 'nothing', 'old', 'memory', 'time', 'cancel'];
const err = (code) => Object.assign(new Error(code), { name: code === 'cancel' ? 'AbortError' : 'ImportError', code });
const URL_ = new URL('./importmesh_worker.js?v=1', import.meta.url);
const PC = { small: false, files: 100, mb: 120, tris: 4e6, measure: 8e5, view: 1.5e5, open: 600, ms: 60000 }, SMALL = { small: true, files: 100, mb: 50, tris: 1.2e6, measure: 3e5, view: 6e4, open: 200, ms: 60000 };

/* topes de este equipo. Los iPad dicen ser un Mac, y sólo Chrome cuenta su memoria */
export function limits() {
  const n = navigator, phone = /Mobi|Android|iPhone|iPad/i.test(n.userAgent) || (n.userAgentData && n.userAgentData.mobile) || (/Macintosh/.test(n.userAgent) && n.maxTouchPoints > 1);
  return { ...(phone || (n.deviceMemory && n.deviceMemory <= 4) ? SMALL : PC) };
}
/* por el nombre, para decidir si el archivo es cosa nuestra: 'stl' | 'obj' | '3mf' | 'glb' | 'gltf' | 'bin' | 'zip' | 'step' | null */
export function kindOf(file) { const m = /\.(stl|obj|3mf|glb|gltf|bin|zip|step|stp)$/i.exec((file && file.name) || ''); return m ? m[1].toLowerCase().replace('stp', 'step') : null; }

let W = null, job = null, seq = 0;                                       // un Worker y un encargo a la vez
function drop() { if (W) { W.onmessage = W.onerror = W.onmessageerror = null; W.terminate(); W = null; } }
function stop(code) { const j = job; job = null; drop(); if (j) { j.off(); j.no(err(code)); } }
/* el Worker ya cargado: el archivo no se toca hasta que él contesta, y después ya no se pide nada a la red */
function boot() {
  let w; try { w = new Worker(URL_, { type: 'module' }); } catch { stop('old'); return; }
  W = w; let up = false;
  w.onerror = (e) => { e.preventDefault(); stop(up ? 'memory' : 'old'); }; w.onmessageerror = () => stop('memory');
  w.onmessage = ({ data: d }) => {
    if (d.hello) { up = true; if (job) w.postMessage(job.msg); return; }
    if (!job || d.id !== job.id) return; const j = job;
    if (d.early) { j.early = d.early; j.clock(Math.min(j.left(), 25000)); }
    if (d.step) { if (j.tell) j.tell(d.step, d.done); return; }
    job = null; j.off(); if (d.ok) j.yes(d); else { drop(); j.no(err(d.code)); }
  };
}
function run(msg, ms, { onProgress = null, signal = null } = {}) {
  return new Promise((yes, no) => {
    const end = performance.now() + ms; let timer = 0; const cancel = () => { if (job === j) stop('cancel'); };
    const late = () => { if (job !== j) return; const e = j.early; if (!e) { stop('time'); return; } job = null; j.off(); drop(); yes({ ok: true, ...e }); };      // no acabó de medir: la guía sí está
    const j = { id: ++seq, msg: { ...msg, id: seq }, yes, no, tell: onProgress, early: null, left: () => Math.max(0, end - performance.now()), clock: (t) => { clearTimeout(timer); timer = setTimeout(late, t); }, off: () => { clearTimeout(timer); if (signal) signal.removeEventListener('abort', cancel); } };
    if (signal && signal.aborted) { no(err('cancel')); return; }
    job = j; j.clock(ms); if (signal) signal.addEventListener('abort', cancel, { once: true });
    if (W) W.postMessage(j.msg); else boot();
  });
}

export async function readModel(files, opt = {}) {
  stop('cancel');                                                        // empezar otro suelta el anterior, con su memoria
  const list = [...files], caps = limits(), total = list.reduce((s, f) => s + f.size, 0);
  if (!list.length) throw err('empty'); if (list.length > caps.files) throw err('files'); if (total > caps.mb * 1e6) throw err('big');
  const d = await run({ op: 'read', files: list, caps }, caps.ms, opt);
  return { tris: d.tris, view: d.pos, unit: d.unit, M: d.M, note: d.note };
}
export async function remeasure(hint, opt = {}) { if (!W) throw err('time'); if (job) { if (job.msg.op === 'read') throw err('cancel'); const j = job; job = null; j.off(); j.no(err('cancel')); } return (await run({ op: 'measure', hint }, 25000, opt)).M; }
export function close() { stop('cancel'); }
