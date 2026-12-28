// Dónde se calcula cada cosa. Es el ÚNICO sitio que lo decide (docs/avion/specs/calculo_navegador_spec.md):
//   1. memoria      ya se calculó en esta visita (o en otra: lo lento queda en el disco del navegador)
//   2. ya hecho     los aviones de la galería sin tocar: un archivo (ready.js)
//   3. navegador    planos, doblado, trazado, guía, alas, balsa, servos: Python con Pyodide (engine_worker.js)
//   4. navegador 3D (beta) piezas y ZIP: además OpenCascade (engine_cad.js); sólo en computadoras con memoria de sobra y si la persona quiere
//   5. servidor     lo que nadie de los de arriba pueda o quiera hacer
// Se pone delante de window.fetch, así que el resto de la página pide a /api/plane/… como siempre y recibe la misma respuesta.
// Sólo actúa en la versión pública (window.MECH3D_PUBLIC); en la del PC no hace nada: calcula su servidor.
// Pruebas: ?engine=local (sin respaldo: si falla, se ve) · ?engine=server (todo al servidor) · window.planeEngine.log y .state().
//
// Otro calculador (piezas 3D, archivos ya hechos…): planeEngine.add('nombre', async (req) => Response | null, { before: 'local' }).
//   req = { path, query, lang, body (texto), signal, key }; null = «esto no lo hago yo» y pasa al siguiente; un fallo también pasa al siguiente.
const API = '/api/plane/', V = new URL(import.meta.url).pathname;        // (la dirección lleva la huella de la versión publicada)
const HERE = /^\/api\/plane\/(foam|foam\/(fold|trace|guide|pdf|svg|dxf|wings)|laser\/foam\/(svg|dxf)|balsa|balsa\/(fold|svg|dxf|pdf)|radio\/(auto|check)|stats)$/;      // lo que sabe hacer el worker
const DOCS = /\/(guide|pdf|svg|dxf|export|zip)$/;                 // archivos: salen en el idioma del visitante (los datos, siempre en español)
const WAIT_S = 20;            // si a este tiempo el navegador no ha contestado, se le pide TAMBIÉN al servidor y vale quien llegue antes
const LATE_S = 6;             // …pero si el motor ya lleva ese tiempo bajándose, los siguientes esperan sólo esto
const STALL_MS = 60000;       // descarga parada
const HARD_S = 120;           // y a este se corta
const GRACE_MS = 2500;        // un cálculo que ya no quiere nadie: si no acaba en este rato, se cierra el worker
const IDLE_MS = 300000;       // sin usar: se devuelve la memoria
const FULL_MB = 1200;         // un worker más gordo se renueva
const KEEP_MB = 40;
const CAD = /^\/api\/plane\/(build|export)$/;                      // piezas 3D
const CAD_GB = 8;                                                 // memoria del equipo para calcularlas aquí (dos workers gastan casi 3 GB)
const BAD = 'mech3d.plane.engine_bad';                            // este equipo no puede: { v, t, why } (se vuelve a probar a los 3 días o con otra versión)

const want = new URLSearchParams(location.search).get('engine');
const mode = !window.MECH3D_PUBLIC || want === 'server' ? 'server' : want === 'local' ? 'local' : 'auto';
const net = window.fetch.bind(window), log = [], server = (i, o) => (window.tengo ? window.tengo.sale(net, i, o) : net(i, o && typeof o.body === 'string' ? { ...o, body: o.body.replace(/"mio":\{[^{}]*\}/g, '"mio":1') } : o));      // el equipo que apunta la persona no sale del navegador (tengostart.js)
const note = (o) => { log.push(o); if (log.length > 200) log.shift(); return o; };
const abortError = () => new DOMException('Aborted', 'AbortError');
const store = { get: (k = BAD) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, set: (v, k = BAD) => { try { v ? localStorage.setItem(k, JSON.stringify(v)) : localStorage.removeItem(k); } catch { /* sin permiso */ } } };
const isBad = (k) => { const b = store.get(k); return b && b.v === V && Date.now() - b.t < 3 * 864e5 ? b.why : ''; };

// ------------------------------------------------------------------ la conexión
/* Ahorro de datos, o 3g o menos: no se baja nada que no se haya pedido. */
const poca = () => { const c = navigator.connection; return !!c && (!!c.saveData || /^(slow-2g|2g|3g)$/.test(c.effectiveType || '')); };
/* Lo que ha rendido la conexión al bajar la página, en bytes por segundo: lo recibido entre el tiempo en que se estaba recibiendo algo. 0 = no se sabe (salió de la caché). */
function velocidad() {
  try {
    const L = performance.getEntriesByType('resource').filter((e) => e.transferSize > 3000 && e.responseStart > 0).sort((a, b) => a.responseStart - b.responseStart);
    let n = 0, ms = 0, fin = 0;
    for (const e of L) { n += e.transferSize; ms += Math.max(0, e.responseEnd - Math.max(fin, e.responseStart)); fin = Math.max(fin, e.responseEnd); }
    return n > 1e5 && ms > 20 ? n / ms * 1000 : 0;
  } catch { return 0; }
}
/* ¿Salen caros los 9,8 MB del motor? Red celular o conexión pobre. El iPhone (y Safari y Firefox) no dicen qué conexión hay: en un teléfono, sí mientras no se haya medido una rápida (10 Mb/s: 8 s de motor);
   en una computadora, sólo si se midió lenta (4 Mb/s: 20 s, lo mismo que se espera antes de pedírselo al servidor). */
function cara() {
  if (poca()) return true;
  const c = navigator.connection; if (c) return c.type === 'cellular';
  const v = velocidad(), tel = /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) || /Mac/.test(navigator.platform || '') && navigator.maxTouchPoints > 1;
  return tel ? v < 1.25e6 : v > 0 && v < 5e5;
}
const espera = (ms) => new Promise((r) => { setTimeout(r, ms); });
const cortada = (e) => e instanceof TypeError;                      // fetch no llegó a contestar: se cortó la red (abortar es otra cosa)
/* Un corte corto de señal no se nota: se pide otra vez, hasta dos. */
async function insiste(pide, signal, pausas = [700, 2500]) {
  for (let k = 0; ; k++) try { return await pide(); } catch (e) { if (!cortada(e) || k >= pausas.length || signal && signal.aborted) throw e; await espera(pausas[k]); }
}
/* Los perfiles que ya vienen dentro de la página (<script type="application/json" id="m3d-perfiles">): los pide picker.js como siempre. */
let dentro = null;
function deLaPagina(path) {
  const m = /^\/api\/plane\/airfoil\/(.+)$/.exec(path); if (!m) return null;
  if (!dentro) { try { dentro = JSON.parse(document.getElementById('m3d-perfiles').textContent) || {}; } catch { dentro = {}; } }
  const id = decodeURIComponent(m[1]); return Object.hasOwn(dentro, id) ? new Response(JSON.stringify(dentro[id]), { headers: { 'Content-Type': 'application/json' } }) : null;
}
const BAJA = /^\/(r|api\/plane)\/|\/ready\.json$/;

// ------------------------------------------------------------------ memoria
const memo = new Map();
let memoN = 0;
function remember(key, r) {
  const n = r.body.byteLength;
  if (memo.has(key) || n > KEEP_MB * 1e6 / 4) return;
  memo.set(key, r); memoN += n;
  for (const [k, v] of memo) { if (memoN <= KEEP_MB * 1e6) break; memo.delete(k); memoN -= v.body.byteLength; }
}
const answer = (r) => new Response(r.body.slice(0), { status: r.status, headers: r.headers });
async function fromMemory(q) {
  let r = memo.get(q.key);
  if (r) { memo.delete(q.key); memo.set(q.key, r); } else if (r = await fromDisk(q)) remember(q.key, r);
  return r ? answer(r) : null;
}

/* Lo que tardó en calcularse, y los planos (si no, al volver habría que arrancar el motor sólo por ellos), se guarda también en el disco del navegador (Cache API): volver mañana, o recargar, no lo calcula otra vez. */
const DISK = 'mech3d ', SLOW_MS = 400, disk = (q) => (CAD.test(q.path) ? [`${DISK}3d ${V}`, 8] : [`${DISK}foam ${V}`, 40]);      // [nombre, cuántos]: unas piezas ocupan hasta 10 MB; unos planos, menos de 1
const place = async (q) => '/cad/' + [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(q.key)))].map((b) => b.toString(16).padStart(2, '0')).join('');
async function fromDisk(q) {
  try {
    const r = await caches.match(await place(q), { cacheName: disk(q)[0] });
    return r ? { status: 200, headers: Object.fromEntries(r.headers), body: await r.arrayBuffer() } : null;
  } catch { return null; }                                          // (sin permiso o navegador antiguo: se calcula)
}
async function save(q, r) {
  remember(q.key, r);
  try {
    const [name, most] = disk(q);
    for (const n of await caches.keys()) if (n.startsWith(DISK) && !n.endsWith(' ' + V)) await caches.delete(n);      // de otra versión del taller
    const c = await caches.open(name), all = await c.keys();
    for (const k of all.slice(0, Math.max(0, all.length - most + 1))) await c.delete(k);
    await c.put(await place(q), answer(r));
  } catch { /* sin sitio: da igual */ }
}

// ------------------------------------------------------------------ el worker
let W = null, queue = [], now = null, strikes = 0, why = '', seq = 0, sleepT = 0, starts = [];
function unable() {
  if (why) return why;
  if (mode === 'local') return '';
  if (typeof WebAssembly !== 'object' || typeof Worker !== 'function' || typeof TransformStream !== 'function') return 'navegador antiguo';
  if (navigator.deviceMemory && navigator.deviceMemory < 2) return 'poca memoria';
  if (navigator.connection && navigator.connection.saveData) return 'ahorro de datos';
  return isBad(BAD);
}
/* Dos fallos seguidos: el resto de la visita, al servidor. Sólo se recuerda si es cosa del equipo (memoria, lentitud), no de la conexión. */
function strike(text, keep = true) {
  if (++strikes < 2 || mode === 'local') return;
  why = text;
  if (keep) store.set({ v: V, t: Date.now(), why: text });
}

function workerUrl(more) {
  const u = new URL('./engine_worker.js', import.meta.url), i18n = document.querySelector('script[src*="i18n.js"]');
  u.search = new URLSearchParams({ src: new URL('./engine.zip', import.meta.url).href, en: new URL('data/i18n/en.json' + (i18n ? new URL(i18n.src).search : ''), new URL('./', import.meta.url)).href, ...more });
  return u;
}
function wake() {
  clearTimeout(sleepT);
  if (W) return W;
  const me = W = { w: new Worker(workerUrl(), { type: 'module' }), ready: false, t0: performance.now(), seen: performance.now(), heap: 0 };
  me.w.onerror = (e) => { if (e.preventDefault) e.preventDefault(); broken(me, 'no arranca: ' + (e.message || 'worker')); };
  me.w.onmessage = ({ data: m }) => {
    if (W !== me) return;
    me.seen = performance.now();
    if (m.progress) return progress(m.progress, m.of, me);
    if (m.dead) return broken(me, m.dead);
    if (m.heap) me.heap = m.heap;
    if (m.ready) { me.ready = true; starts.push(Math.round(performance.now() - me.t0)); progress(); return next(); }
    const j = now;
    if (!j || j.id !== m.id) return;
    now = null; clearTimeout(j.hard); clearTimeout(j.grace);
    if (m.error) { if (m.fatal) { stop(); if (!j.gone) strike(m.error); } j.no(new Error(m.error)); } else { strikes = 0; if (store.get()) store.set(null); j.ok({ status: m.status, headers: m.headers, body: m.body, ms: m.ms }); }
    if (W && me.heap > FULL_MB && !queue.length) stop();
    next();
  };
  return me;
}
/* Cierra el worker de verdad: es la única forma de parar un cálculo, y devuelve su memoria. */
function stop() { if (W) W.w.terminate(); W = null; progress(); }
function broken(me, text) {
  if (W !== me) return;
  note({ dead: text });
  stop(); strike(text, false);
  const all = [now, ...queue].filter(Boolean);
  now = null; queue = [];
  for (const j of all) { clearTimeout(j.hard); clearTimeout(j.grace); j.no(new Error(text)); }
}
function next() {
  if (now) return;
  if (!queue.length) { clearTimeout(sleepT); sleepT = setTimeout(() => { if (!now && !queue.length) stop(); }, IDLE_MS); return; }
  const me = wake();
  if (!me.ready) return;
  const j = now = queue.shift();
  j.t1 = performance.now();
  j.hard = setTimeout(() => { if (now !== j) return; now = null; stop(); strike('demasiado lento'); j.no(new Error('demasiado lento')); next(); }, HARD_S * 1000);
  me.w.postMessage({ id: j.id, path: j.q.path, query: j.q.query, headers: { 'x-lang': j.q.lang }, body: j.q.body, ...j.more });
}
function drop(j) {                                                 // ya no lo quiere nadie
  j.gone = true;
  const i = queue.indexOf(j);
  if (i >= 0) { queue.splice(i, 1); return; }
  if (now === j && !j.keep) j.grace = setTimeout(() => { if (now === j) { now = null; clearTimeout(j.hard); stop(); next(); } }, GRACE_MS);
}
const jobs = new Map();                                             // pedidos iguales a la vez: un solo cálculo
function compute(q, more = null) {
  let j = jobs.get(q.key);
  if (!j || j.gone) {
    j = { id: ++seq, q, more, users: 0 };
    j.done = new Promise((ok, no) => { j.ok = ok; j.no = no; });
    j.done.then((r) => { if (r.status === 200 && !more) r.ms > SLOW_MS || /\/(foam|balsa)/.test(q.path) ? save(q, r) : remember(q.key, r); }, () => {}).finally(() => { if (jobs.get(q.key) === j) jobs.delete(q.key); });
    jobs.set(q.key, j); queue.push(j); wake(); next();
  }
  return j;
}
async function fromHere(q) {
  if (!HERE.test(q.path) || unable()) return null;
  const j = compute(q);
  j.users++;
  let left = false;
  const leave = () => { if (!left) { left = true; if (!--j.users) drop(j); } };
  let timer, bye;
  try {
    const me = W, wait = me && !me.ready ? Math.max(LATE_S, WAIT_S - (performance.now() - me.t0) / 1000) : WAIT_S;
    const slow = new Promise((ok) => { if (mode !== 'local') timer = setTimeout(ok, wait * 1000, 'slow'); });
    const gone = new Promise((_, no) => { if (q.signal) { bye = () => no(abortError()); q.signal.addEventListener('abort', bye, { once: true }); } });
    let r = await Promise.race([j.done, slow, gone]);
    if (r === 'slow') {                                             // conexión o equipo lentos: también el servidor, y vale el primero
      if (me && !me.ready && performance.now() - me.seen > STALL_MS) broken(me, 'descarga parada');
      const stop2 = new AbortController(), other = server(q.input, { ...q.init, signal: stop2.signal }).then((x) => ({ x }));
      if (q.signal) q.signal.addEventListener('abort', () => stop2.abort(), { once: true });
      r = await Promise.race([j.done.catch(() => other), other.catch(() => j.done), gone]);
      if (!r.x) stop2.abort();
      // balsa en un teléfono: contestó el servidor, pero lo de aquí acaba (si se cerrara, cada archivo volvería a empezar de cero: 20 s cada uno)
      if (r.x && q.path.includes('/balsa')) j.keep = true;
      if (r.x) { note({ path: q.path, by: 'server', slow: true }); if (j.t1 && performance.now() - j.t1 > WAIT_S * 1000) strike('demasiado lento'); return r.x; }     // (lo de aquí sigue descargándose para la próxima)
    }
    q.ms = r.ms;
    return answer(r);
  } finally {
    clearTimeout(timer);
    if (q.signal && bye) q.signal.removeEventListener('abort', bye);
    leave();
  }
}

// ------------------------------------------------------------------ piezas 3D (beta)
const CAD_BAD = BAD + '.cad', CAD_ASK = 'mech3d.plane.engine_cad';
let cadWhy = '', cadMiss = 0;
function cadUnable() {
  if (mode === 'local') return '';
  const u = navigator.userAgent, gone = unable() || cadWhy || isBad(CAD_BAD);
  if (gone) return gone;
  if (/Mobi|Android|iPhone|iPad/i.test(u) || navigator.userAgentData && navigator.userAgentData.mobile) return 'móvil o tableta';
  if (!(navigator.deviceMemory >= CAD_GB)) return 'memoria del equipo';            // (Firefox y Safari no la dicen, y ahí no está probado)
  return '';
}
/* Lo que engine_cad.js necesita de aquí. */
const kit = {
  mode, workerUrl, abortError, note, bubble, tell: busyText,
  libs: () => new URL('./engine3d.zip', import.meta.url).href,
  choice: () => (mode === 'local' ? 'here' : store.get(CAD_ASK)),
  choose(what) { if (what === 'here') store.set('here', CAD_ASK); else { store.set(null, CAD_ASK); cadWhy = 'lo prefiere así'; } },        // («servidor» vale para esta visita)
  /* Un fallo de la geometría puede ser de ese avión: a la segunda se deja de intentar en esta visita. Si es de la computadora, se recuerda 3 días. */
  failed(text, machine) { if (!machine && ++cadMiss < 2) return; cadWhy = text; if (machine) store.set({ v: V, t: Date.now(), why: text }, CAD_BAD); },
  /* Un paso en el worker de siempre: planear o juntar (no necesita OpenCascade). */
  async step(q, more, key) {
    const j = compute({ ...q, key: key + '\n' + q.key }, more);
    let bye;
    j.users++;
    try {
      return await Promise.race([j.done, new Promise((_, no) => { if (q.signal) { bye = () => no(abortError()); q.signal.addEventListener('abort', bye, { once: true }); } })]);
    } finally { if (bye) q.signal.removeEventListener('abort', bye); if (!--j.users) drop(j); }
  },
};
async function from3d(q) {
  if (!CAD.test(q.path) || cadUnable()) return null;
  const r = await (await import('./engine_cad.js')).run(q, kit);
  if (!r) return null;
  if (r.status === 200) save(q, r);
  return answer(r);
}
/* La ventana «Generando piezas…» dice lo que de verdad va a tardar. */
function busyText(text) { const e = document.getElementById('busy-s'); if (e) e.textContent = text; }

// ------------------------------------------------------------------ aviso de la descarga (sólo la primera vez)
let pill = null, tell = 0, last = null;
function progress(done, of, me) {
  last = done && done < of - 1 ? { done, of } : null;
  if (!last) { clearTimeout(tell); tell = 0; if (pill) { try { pill.hidePopover(); } catch { /* ya estaba cerrado */ } pill.remove(); pill = null; } return; }
  if (pill) return paint();
  if (!tell && me) tell = setTimeout(() => { tell = 0; if (last && W === me) paint(); }, 700);      // de la caché sale en menos: no se enseña nada
}
/* Un cartelito encima de todo (también de una ventana abierta), con dos líneas y una barra. */
function bubble(id) {
  const e = document.createElement('div');
  e.id = id; e.setAttribute('role', 'status');
  e.style.cssText = 'position:fixed;inset:auto;left:50%;top:64px;transform:translateX(-50%);margin:0;border:0;z-index:100000;padding:10px 18px 12px;border-radius:14px;color:#fff;background:#23314a;box-shadow:0 6px 24px #0009;font:600 15px/1.35 system-ui,sans-serif;pointer-events:none;width:max-content;max-width:calc(100vw - 32px);text-align:center';
  e.innerHTML = '<div></div><div style="font-weight:400;font-size:13px;opacity:.8"></div><div style="height:4px;margin-top:8px;border-radius:4px;background:#ffffff26;overflow:hidden"><i style="display:block;height:100%;width:0;background:#5aa9ff"></i></div>';
  document.body.append(e);
  if (e.showPopover) { e.popover = 'manual'; try { e.showPopover(); } catch { /* se ve igual */ } }
  return e;
}
function paint() {
  if (!document.body) return;
  if (!pill) pill = bubble('eng-pill');
  const [a, b, c] = pill.children, mb = (kb) => Math.round(kb / 1000);
  const t = `Preparando el taller en tu navegador · ${mb(last.done)} de ${mb(last.of)} MB`;
  if (a.dataset.t !== t) { a.dataset.t = t; a.textContent = t; }
  if (!b.firstChild) b.textContent = 'Sólo la primera vez';
  c.firstChild.style.width = `${(100 * last.done / last.of).toFixed(1)}%`;
}

// ------------------------------------------------------------------ decidir
const steps = [{ name: 'memory', run: fromMemory }, { name: 'local', run: fromHere }, { name: 'cad', run: from3d }];
function add(name, run, { before = 'local' } = {}) {
  const i = steps.findIndex((s) => s.name === before);
  steps.splice(i < 0 ? steps.length : i, 0, { name, run });
}
async function decide(url, input, init) {
  const query = Object.fromEntries(url.searchParams), english = !(document.documentElement.lang || 'en').toLowerCase().startsWith('es');
  const lang = DOCS.test(url.pathname) && (query.lang === 'en' || !query.lang && english) ? 'en' : 'es';
  const q = { path: url.pathname, query, lang, body: init.body, signal: init.signal, input, init, key: [url.pathname, new URLSearchParams([...url.searchParams].sort()), lang, init.body].join('\n') };
  const t = performance.now();
  const lejos = init.ligero && window.MECH3D_PUBLIC && mode === 'auto' && !(W && W.ready) && cara();      // cuenta pequeña (≈ 1 s) y conexión cara: antes el servidor que bajar el motor
  const poco = init.poco && window.MECH3D_PUBLIC;                  // «sólo si sale barato»: de lo ya hecho, o si el motor de aquí ya está en marcha. Si no, 204
  for (const s of steps) {
    if (lejos && (s.name === 'local' || s.name === 'cad')) continue;
    if (poco && (s.name === 'cad' || s.name === 'local' && !(W && W.ready))) continue;
    if (q.signal && q.signal.aborted) throw abortError();
    try {
      const r = await s.run(q);
      if (r) { note({ path: q.path, by: s.name, ms: Math.round(performance.now() - t), calc: q.ms, status: r.status }); return r; }
    } catch (e) {
      if (e && e.name === 'AbortError') { note({ path: q.path, by: s.name, aborted: true }); throw e; }
      note({ path: q.path, by: s.name, error: String(e && e.message || e) });
      console.warn(`engine: ${s.name} ${q.path}: ${e && e.message || e}`);
      if (mode === 'local' && s.name !== 'memory') throw e;
    }
  }
  if (poco) return new Response(null, { status: 204 });
  if (lejos) return delServidor(q, t);
  if (CAD.test(q.path)) busyText('Lo calcula nuestro servidor. Suele tardar entre 1 y 3 minutos.');
  const r = await server(input, init);
  note({ path: q.path, by: 'server', ms: Math.round(performance.now() - t), status: r.status });
  if (CAD.test(q.path) && r.status === 200) {                        // que no haya que pedírselo dos veces
    const all = { status: 200, headers: Object.fromEntries([...r.headers].filter(([k]) => /^content-(type|disposition)$/.test(k))), body: await r.arrayBuffer() };
    save(q, all);
    return answer(all);
  }
  return r;
}
/* Primero el servidor. Si contesta que no puede o no contesta en LEJOS_S, lo calcula el navegador (con ahorro de datos, no: unable()). Sin red no hay de dónde bajar el motor: falla ya. */
const LEJOS_S = 30;
async function delServidor(q, t) {
  let r = null, fallo = null;
  const corta = new AbortController(), fin = setTimeout(() => corta.abort(), LEJOS_S * 1000), bye = () => corta.abort();
  if (q.signal) q.signal.addEventListener('abort', bye, { once: true });
  try { r = await insiste(() => server(q.input, { ...q.init, signal: corta.signal }), corta.signal); if (r.ok) r = { status: r.status, headers: Object.fromEntries([...r.headers].filter(([k]) => /^content-type$/.test(k))), body: await r.arrayBuffer() }; } catch (e) { r = null; fallo = e; }
  finally { clearTimeout(fin); if (q.signal) q.signal.removeEventListener('abort', bye); }
  if (q.signal && q.signal.aborted) { note({ path: q.path, by: 'server', aborted: true }); throw abortError(); }
  note({ path: q.path, by: 'server', lejos: true, ms: Math.round(performance.now() - t), ...(r ? { status: r.status } : { error: String(fallo && fallo.message || fallo) }) });
  if (r && r.body instanceof ArrayBuffer) { remember(q.key, r); return answer(r); }
  if (r && r.status < 500 && r.status !== 429 && r.status !== 408) return r;      // (un error de verdad: aquí saldría el mismo)
  if (fallo && cortada(fallo)) throw fallo;
  const aqui = await fromHere(q); if (!aqui) { if (r) return r; throw fallo; }
  note({ path: q.path, by: 'local', lejos: true, ms: Math.round(performance.now() - t), calc: q.ms, status: aqui.status }); return aqui;
}
if (mode === 'server' && window.MECH3D_PUBLIC) window.fetch = server;      // (?engine=server: también tapado)
if (mode !== 'server') {
  window.fetch = (input, init = {}) => {
    if (init && init.method === 'POST' && typeof init.body === 'string' && (typeof input === 'string' || input instanceof URL)) {
      const url = new URL(input, location.href);
      if (url.origin === location.origin && url.pathname.startsWith(API) && !/\/(feedback|cancel)$/.test(url.pathname)) return decide(url, input, init);
    }
    if (window.MECH3D_PUBLIC && (!init || !init.method || init.method === 'GET') && (typeof input === 'string' || input instanceof URL)) {
      const url = new URL(input, location.href);
      if (url.origin === location.origin && BAJA.test(url.pathname)) { const r = deLaPagina(url.pathname); return r ? Promise.resolve(r) : insiste(() => server(input, init), init && init.signal); }
    }
    return server(input, init);
  };
}
window.planeEngine = {
  mode, add, log, stop, poca, cara, velocidad, warm: () => { if (mode !== 'server' && !unable() && !poca()) wake(); },
  state: () => ({ mode, unable: unable(), cad: cadUnable() || 'sí', worker: !!W, ready: !!(W && W.ready), heapMB: W ? W.heap : 0, busy: !!now, waiting: queue.length, starts, memoMB: +(memoN / 1e6).toFixed(1), strikes }),
};
