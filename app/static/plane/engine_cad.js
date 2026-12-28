// Piezas 3D y su ZIP calculados en la computadora de quien visita (beta). Sólo lo usa engine.js, que decide cuándo; la parte de Python es app/browser_cad.py.
//   1. el worker de siempre dice qué trabajos hay (plan)            2. uno o dos workers con OpenCascade los hacen (job), primero los largos
//   3. el de siempre los junta con la ruta normal del taller        4. los pesados se cierran: devuelven sus 2–3 GB
// Los trabajos hechos se quedan aquí: el ZIP después de las piezas sale en un segundo y, si sólo cambia el ala, sólo se rehace el ala.
const KEEP_MB = 160;              // trabajos guardados
const HARD_MS = 12 * 60000;       // más de esto: que lo haga el servidor
const FULL_MB = 2200;             // un worker más gordo se renueva antes de otro trabajo (su límite son 4 GB)
const WEIGHT = { fuselage: 2, wing: 1.2 };

const parts = new Map();          // huella del trabajo → { fmts, bytes }
let size = 0, turn = Promise.resolve();
function keep(jk, fmts, bytes) {
  if (parts.has(jk)) size -= parts.get(jk).bytes.length;
  parts.delete(jk); parts.set(jk, { fmts, bytes }); size += bytes.length;
}
function trim(mine) {
  for (const [k, p] of parts) { if (size <= KEEP_MB * 1e6) break; if (!mine.has(k)) { parts.delete(k); size -= p.bytes.length; } }
}
const saved = () => { try { return JSON.parse(localStorage.getItem('mech3d.plane.fmt')); } catch { return null; } };
const asked = (f) => (f === 'both' ? ['stl', 'step'] : f === 'step' ? ['step'] : ['stl']);

/* Si la pestaña se queda sin memoria, el navegador la cierra y nadie lo puede contar: queda esta señal (al salir por las buenas se quita). El candado dice si es de otra
   pestaña que sigue calculando. La próxima vez lo hace el servidor. */
const RUN = 'mech3d.plane.engine_cad_run', unmark = () => { try { localStorage.removeItem(RUN); } catch { /* sin permiso */ } };
async function crashed() {
  try { return !!localStorage.getItem(RUN) && (!navigator.locks || await navigator.locks.request(RUN, { ifAvailable: true }, (l) => !!l)); } catch { return false; }
}
function mark() {
  let end;
  const over = new Promise((ok) => { end = ok; });
  try { localStorage.setItem(RUN, '1'); } catch { /* sin permiso */ }
  if (navigator.locks) navigator.locks.request(RUN, { mode: 'shared' }, () => over).catch(() => {});
  addEventListener('pagehide', unmark);
  return () => { removeEventListener('pagehide', unmark); unmark(); end(); };
}

/* Las piezas o el ZIP de este avión, o null si la persona prefiere el servidor. De uno en uno. */
export function run(q, kit) {
  const mine = turn.then(() => go(q, kit));
  turn = mine.catch(() => {});
  return mine;
}
async function go(q, kit) {
  if (q.signal && q.signal.aborted) throw kit.abortError();
  const zip = q.path.endsWith('/export'), want = asked(zip ? JSON.parse(q.body).format : 'stl');
  const plan = JSON.parse(new TextDecoder().decode((await kit.step(q, { plan: true }, 'plan')).body));
  const all = new Set(plan.map((j) => j[0]));
  const todo = plan.filter(([k]) => !parts.has(k) || !want.every((f) => parts.get(k).fmts.includes(f)));
  if (todo.length) {
    if (await crashed()) { unmark(); kit.failed('se quedó sin memoria', true); return null; }
    let how = kit.choice();
    if (how !== 'here') { how = await ask(q, kit); kit.choose(how); }
    if (how !== 'here') return null;
    const fmts = [...new Set([...want, ...(zip ? [] : asked(saved()))])];         // (si suele bajar STEP, se hace ya)
    const done = mark();
    try { if (!await work(q, kit, todo, fmts)) return null; } finally { done(); }
  }
  const r = await kit.step(q, { parts: plan.map(([k]) => [k, parts.get(k).bytes]) }, 'junto');
  for (const k of all) { const p = parts.get(k); parts.delete(k); parts.set(k, p); }
  trim(all);
  return r;
}

// ------------------------------------------------------------------ los workers pesados
class Heavy {
  constructor(kit, told) {
    this.w = new Worker(kit.workerUrl({ libs: kit.libs() }), { type: 'module' });
    this.heap = 0; this.id = 0; this.wait = new Map();
    this.ready = new Promise((ok, no) => { this.ok = ok; this.no = no; });
    this.got = new Promise((ok) => { this.gotit = ok; });
    this.ready.catch(() => {});
    this.w.onerror = (e) => { if (e.preventDefault) e.preventDefault(); this.die('no arranca: ' + (e.message || 'worker')); };
    this.w.onmessage = ({ data: m }) => {
      if (m.progress) return told(this, m.progress, m.of);
      if (m.got) return this.gotit();
      if (m.dead) return this.die(m.dead);
      if (m.heap) this.heap = m.heap;
      if (m.ready) return this.ok();
      const p = this.wait.get(m.id);
      this.wait.delete(m.id);
      if (p) m.error ? p[1](Object.assign(new Error(m.error), { fatal: m.fatal })) : p[0](m);
    };
  }
  ask(m) { return new Promise((ok, no) => { const id = ++this.id; this.wait.set(id, [ok, no]); this.w.postMessage({ id, ...m }); }); }
  die(text) {
    const e = Object.assign(new Error(text), { fatal: true });
    this.dead = true;
    this.w.terminate(); this.no(e); this.gotit();
    for (const p of this.wait.values()) p[1](e);
    this.wait.clear();
  }
}
const rank = (n) => (n === 'fuselage' ? 0 : n === 'wing' ? 1 : 2), weigh = (j) => WEIGHT[j[1]] || 1;

/* Hace los trabajos; true = hechos, false = «mejor el servidor». */
async function work(q, kit, list, fmts) {
  const todo = [...list].sort((a, b) => rank(a[1]) - rank(b[1]) || b[4] - a[4]), total = todo.reduce((s, j) => s + weigh(j), 0), t0 = performance.now();
  const many = Math.min((navigator.hardwareConcurrency || 4) < 4 ? 1 : 2, todo.length), live = new Set(), tries = new Map();
  let done = 0, count = 0, t1 = 0, over = null, failed = null, quit;
  const ended = new Promise((ok) => { quit = (why) => { if (!over) { over = why; ok(); } }; });
  const ui = panel(kit, () => quit('server'));
  const bye = () => quit('abort');
  if (q.signal) { q.signal.addEventListener('abort', bye, { once: true }); if (q.signal.aborted) bye(); }
  const hard = setTimeout(() => { failed = new Error('demasiado lento'); quit('failed'); }, HARD_MS);
  let eta = 0;                                                       // cuándo acabará, a ojo; no se le hace subir por poco (unos trabajos tardan el triple que otros)
  const show = () => {
    const now = performance.now(), e = t1 && done > total / 4 ? now + (now - t1) * (total - done) / done : 0;
    if (e && (!eta || e < eta || e > eta + 45000)) eta = e;
    ui.jobs(count, list.length, eta ? Math.max(1, eta - now) : 0);
  };
  const tick = setInterval(() => { if (t1) show(); }, 5000);

  async function one(first) {
    if (first) { await first.got; if (first.dead) return; }           // el segundo espera a que la descarga esté en la caché
    let w = null;
    while (todo.length && !over) {
      if (w && w.heap > FULL_MB) { w.w.terminate(); live.delete(w); w = null; }
      if (!w) { w = new Heavy(kit, (me, n, of) => { if (!first && !t1) ui.down(n, of); }); live.add(w); if (!first) lead.ok(w); }
      let j = null;
      try {
        await w.ready;
        if (!t1) { t1 = performance.now(); show(); }
        j = todo.shift();
        if (!j || over) break;
        const m = await w.ask({ path: q.path, query: {}, headers: { 'x-lang': 'es' }, body: q.body, job: [j[2], j[3], j[4]], fmts });
        keep(j[0], fmts, new Uint8Array(m.body));
        kit.note({ job: `${j[1]} ${j[4]}`, ms: m.ms, heapMB: w.heap });
        done += weigh(j); count++; show();
        j = null;
      } catch (e) {
        if (over) return;
        const n = j ? (tries.get(j) || 0) + 1 : 9;
        if (j && e.fatal && n < 2) { tries.set(j, n); todo.unshift(j); }      // se quedó sin memoria o murió: otra vez, en uno nuevo
        else if (!j && live.size > 1) { live.delete(w); return; }           // el segundo no arrancó: sigue el primero solo
        else { failed = e; return quit('failed'); }
        w.w.terminate(); live.delete(w); w = null;
        if (live.size) return;                                                // con uno basta: menos memoria
      }
    }
    if (w && !over) { w.w.terminate(); live.delete(w); }              // ya no hay más para éste: devuelve su memoria
  }
  const lead = {}; lead.w = new Promise((ok) => { lead.ok = ok; });
  let crew = [one(null)];
  if (many > 1) crew.push(lead.w.then((w) => one(w)));
  while (crew) {
    await Promise.race([Promise.all(crew), ended]);
    crew = todo.length && !over ? [one(null)] : null;               // (el trabajo que dejó a medias uno que murió cuando el otro ya había terminado)
  }
  clearTimeout(hard); clearInterval(tick);
  if (q.signal) q.signal.removeEventListener('abort', bye);
  for (const w of live) w.w.terminate();
  ui.close();
  kit.note({ cad: over || 'ok', jobs: count, of: list.length, s: Math.round((performance.now() - t0) / 1000) });
  if (over === 'abort') throw kit.abortError();
  if (over === 'server') { kit.choose('server'); return false; }
  if (!over && list.some((j) => !parts.has(j[0]))) { failed = new Error('faltan trabajos'); over = 'failed'; }
  if (over === 'failed') { kit.failed(String(failed.message).slice(-200), !!failed.fatal || failed.message === 'demasiado lento'); throw failed; }
  return true;
}

// ------------------------------------------------------------------ lo que ve la persona
function panel(kit, onServer) {
  const e = kit.bubble('eng-cad'), [a, b, c] = e.children, k = document.createElement('button');
  k.type = 'button'; k.textContent = 'Que lo haga el servidor';
  k.style.cssText = 'margin-top:10px;min-height:36px;padding:4px 14px;font:600 13px system-ui,sans-serif;border:1px solid #ffffff40;border-radius:8px;background:none;color:#fff;cursor:pointer;pointer-events:auto';
  k.onclick = onServer;
  if (kit.mode !== 'local') e.append(k);
  const set = (t, u, part) => { if (a.dataset.t !== t) { a.dataset.t = t; a.textContent = t; } if (b.dataset.t !== u) { b.dataset.t = u; b.textContent = u; } c.firstChild.style.width = `${(100 * part).toFixed(1)}%`; };
  const mb = (kb) => Math.round(kb / 1000);
  kit.tell('Lo calcula tu computadora. Deja esta pestaña abierta.');
  set('Preparando el cálculo 3D en tu navegador', 'Unos segundos', 0);
  return {
    down(n, of) { if (n < of - 1) set(`Preparando el cálculo 3D en tu navegador · ${mb(n)} de ${mb(of)} MB`, 'Se descarga sólo la primera vez', n / of); else set('Preparando el cálculo 3D en tu navegador', 'Unos segundos', 1); },
    jobs(n, of, left) {
      const m = Math.round(left / 60000);
      set(`Calculando las piezas en tu computadora · ${n} de ${of}`, !left ? 'Suele tardar entre 1 y 5 minutos' : left < 40000 ? 'Queda menos de un minuto' : m <= 1 ? 'Queda alrededor de 1 minuto' : `Quedan unos ${m} minutos`, n / of);
    },
    close() { try { e.hidePopover(); } catch { /* ya estaba cerrado */ } e.remove(); },
  };
}

/* «¿Dónde lo calculamos?»: sólo la primera vez que hace falta. */
function ask(q, kit) {
  return new Promise((ok, no) => {
    const d = document.createElement('dialog');
    d.id = 'eng-ask';
    d.style.cssText = 'border:0;border-radius:14px;padding:20px 22px;max-width:min(460px,calc(100vw - 32px));box-sizing:border-box;color:var(--say,#f4f3ee);background:var(--mat,#0f1a27);box-shadow:0 12px 48px #000a;font:15px/1.5 system-ui,sans-serif';
    const big = 'display:block;width:100%;min-height:48px;margin-top:10px;padding:8px 16px;border-radius:10px;font:600 15px system-ui,sans-serif;cursor:pointer;';
    d.innerHTML = `<h3 style="margin:0 0 8px;font:900 22px/1.15 var(--d,system-ui)">¿Dónde calculamos este avión?</h3>
      <p style="margin:0 0 8px">No es exactamente uno de la galería, así que hay que calcular sus piezas. Tu computadora puede hacerlo.</p>
      <ul style="margin:0 0 6px;padding-left:20px"><li>Tarda entre 1 y 5 minutos.</li><li>La primera vez descarga unos 25 MB.</li><li>Mientras calcula usa unos 3 GB de memoria.</li></ul>
      <p style="margin:0 0 6px;opacity:.75;font-size:13px">Es una función nueva (beta). Si algo falla, lo hace nuestro servidor.</p>
      <button type="button" data-a="here" style="${big}border:0;background:var(--cta,#ffd21f);color:var(--ink,#16181d)">Calcular en mi computadora</button>
      <button type="button" data-a="server" style="${big}border:1px solid #ffffff40;background:none;color:inherit">Que lo haga el servidor</button>
      <button type="button" data-a="" style="${big}border:0;background:none;color:inherit;font-weight:400;opacity:.8">Cancelar</button>`;
    const end = (a) => { if (q.signal) q.signal.removeEventListener('abort', gone); d.close(); d.remove(); a ? ok(a) : no(kit.abortError()); }, gone = () => end('');
    d.addEventListener('click', (e) => { const b = e.target.closest('[data-a]'); if (b) end(b.dataset.a); });
    d.addEventListener('cancel', (e) => { e.preventDefault(); end(''); });
    if (q.signal) q.signal.addEventListener('abort', gone, { once: true });
    document.body.append(d);
    d.showModal();
  });
}
