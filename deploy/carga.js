// Arranque de la versión pública con el paquete (app/paquete.py lo escribe dentro del HTML; en la aplicación local no existe).
// La página llega casi vacía y este script baja lo demás: cada archivo se vuelve a pedir si se corta, el porcentaje es de datos que han llegado de verdad,
// y sólo cuando está todo lo necesario se ponen los módulos, en el mismo orden que en index.html. Si no hay manera: una frase y «Reintentar».
//   M3D_U(ruta)  dirección con nombre por contenido de una tabla o una hoja de estilos (o la de /s/<versión>/, si no la tiene)
//   M3D_I(ruta)  import() que antes baja, con reintentos, el módulo y todo lo que él necesita
//   M3D_SIM      lo que el simulador necesita y el taller no trae: [["/a/…", bytes], …] (sim_carga.js)
// P = {base, m: [[id, archivo, bytes en la red, bytes, [de quién depende]]], css, u: {ruta: [archivo, en la red, bytes]}, ya: [rutas], tras: [rutas], en, raices, sim, sala, puertas: [módulos que ya vienen y también se piden con import()]}
(() => {
  'use strict';
  const P = window.M3D_PLAN, D = document, H = D.documentElement, A = '/a/', PAUSAS = [400, 800, 1600, 3200, 6400], QUIETO = 20000;
  const real = window.fetch.bind(window), espera = (ms) => new Promise((r) => { setTimeout(r, ms); }), $boot = () => D.getElementById('s-boot');
  const es = () => (H.lang || 'en').toLowerCase().startsWith('es');
  window.M3D_BASE = `${location.origin}${P.base}plane/x.js`;
  H.classList.add('m3d-baja');

  // ------------------------------------------------------------------ bajar
  const num = new Map(P.m.map((x, i) => [x[0], i])), vivas = new Set(), jsYa = new Set(), datos = new Map(), enCamino = new Map();
  const mide = new Map(), hecho = new Map(); let total = 0, ult = Date.now();      // (bytes en la red que cuentan para el porcentaje)
  setInterval(() => { if (vivas.size && Date.now() - ult > QUIETO) { ult = Date.now(); for (const c of vivas) c.abort(); } }, 2000);      // nada de nada en 20 s: se corta y se pide otra vez
  const vieja = (f) => Object.assign(new TypeError(`Failed to fetch dynamically imported module: ${A}${f}`), { vieja: true });
  async function una(f, n, tam) {
    const c = new AbortController(); vivas.add(c); if (vivas.size === 1) ult = Date.now();
    try {
      const r = await real(A + f, { signal: c.signal }); ult = Date.now();
      if (r.status === 410 || r.status === 404) throw vieja(f);
      if (!r.ok) throw new TypeError(`${f}: ${r.status}`);
      const l = r.body && r.body.getReader(), T = []; let k = 0; if (!l) return await r.arrayBuffer();
      for (;;) { const q = await l.read(); if (q.done) break; ult = Date.now(); T.push(q.value); k += q.value.length; if (mide.has(f)) { hecho.set(f, mide.get(f) * Math.min(1, k / tam)); pinta(); } }
      const b = new Uint8Array(k); let o = 0; for (const t of T) { b.set(t, o); o += t.length; } return b.buffer;
    } finally { vivas.delete(c); }
  }
  /* un archivo entero. Los .js quedan en la caché del navegador, de donde los saca luego import(); lo demás se guarda hasta que lo pidan */
  function baja(f, tam) {
    if (jsYa.has(f)) return Promise.resolve(); if (datos.has(f)) return Promise.resolve(datos.get(f)); if (enCamino.has(f)) return enCamino.get(f);
    const p = (async () => {
      for (let n = 0; ; n++) try { const b = await una(f, n, tam); if (/\.js$/.test(f)) { jsYa.add(f); adelanta(); } else datos.set(f, b); return b; } catch (e) {
        if (e.vieja || n >= PAUSAS.length || n > 1 && navigator.onLine === false) throw e;
        M3D_CARGA.cortes++; await espera(PAUSAS[n] * (0.8 + 0.4 * Math.random()));
      }
    })().finally(() => enCamino.delete(f));
    enCamino.set(f, p); return p;
  }
  const cierre = (L) => { const S = new Set(), va = (i) => { if (S.has(i)) return; S.add(i); P.m[i][4].forEach(va); }; L.forEach((id) => va(num.get(id))); return [...S]; };
  const trozo = (i) => baja(P.m[i][1], P.m[i][3]);
  /* que el navegador vaya leyendo cada módulo, pero sólo cuando ya está todo de lo que depende: un módulo que él no encuentre queda fallado para siempre */
  const puesto = new Set();
  function adelanta() { for (let i = 0; i < P.m.length; i++) if (!puesto.has(i) && jsYa.has(P.m[i][1]) && cierre([P.m[i][0]]).every((k) => jsYa.has(P.m[k][1]))) { puesto.add(i); const l = D.createElement('link'); l.rel = 'modulepreload'; l.href = A + P.m[i][1]; D.head.append(l); } }

  // ------------------------------------------------------------------ lo que usan los módulos
  const clave = (x) => new URL(x, 'http://x/plane/').pathname.slice(1), tabla = new Map(Object.values(P.u).map((x) => [x[0], x]));
  window.M3D_U = (x) => { const q = P.u[clave(x)]; return q ? location.origin + A + q[0] : new URL(x, window.M3D_BASE).href; };
  window.M3D_I = async (x) => {
    const id = x.split(/[?#]/)[0].split('/').pop(), i = num.get(id); if (P.puertas.includes(id)) return (await window.M3D_I('./puertas.js')).P[id]; if (i === undefined) throw new TypeError(`módulo sin entrada en el paquete: ${x}`);
    try { await Promise.all(cierre([id]).map(trozo)); } catch (e) { if (e.vieja) dispatchEvent(new Event('mech3d-old')); throw e.vieja ? e : new TypeError(`no llegó ${x}`); }      // (con otras palabras: client.js toma las del navegador por «hay una versión nueva»)
    return import(A + P.m[i][1]);
  };
  /* las tablas y el diccionario que piden los módulos: lo que ya llegó, o con los mismos reintentos */
  window.fetch = (u, o) => {
    const s = typeof u === 'string' ? u : u instanceof URL ? u.href : '', m = /^(?:https?:\/\/[^/]+)?\/a\/([\w.-]+)$/.exec(s), f = m && tabla.get(m[1]); if (!f || new URL(s, location.href).origin !== location.origin || o && (o.method || o.signal)) return real(u, o);
    return baja(f[0], f[2]).then((b) => { const r = new Response(b.slice(0), { headers: { 'Content-Type': /css$/.test(f[0]) ? 'text/css' : 'application/json' } }); return r; });
  };
  const deCasa = new Set(cierre([...P.raices, 'puertas.js'])), quiere = location.hash.replace(/^#/, ''), sala = /^sala=/i.test(quiere) ? P.sala : [], sim = /^(sim$|sala=)/i.test(quiere) ? [...P.sim, ...sala] : /^sim-mando$/i.test(quiere) ? P.sim.filter((x) => /mando/.test(x)) : [];
  window.M3D_SIM = cierre([...P.sim, ...sala]).filter((i) => !deCasa.has(i)).map((i) => [A + P.m[i][1], P.m[i][2]]);

  // ------------------------------------------------------------------ avance y corte
  let pend = 0; const M3D_CARGA = window.M3D_CARGA = { cortes: 0, t: {}, pide: (L) => Promise.all(cierre(L).map(trozo)) };
  const cifra = () => { let k = 0; for (const x of hecho.values()) k += x; return Math.min(100, Math.floor(100 * k / total)); };
  function pinta() { if (pend) return; pend = requestAnimationFrame(() => { pend = 0; const b = $boot(); if (b && total && H.classList.contains('m3d-baja')) { const n = cifra(); b.dataset.p = es() ? `${n} %` : `${n}%`; b.style.setProperty('--p', `${n}%`); } }); }
  const cuerpo = new Promise((r) => { const v = () => { if (D.readyState !== 'loading') r(); }; v(); D.addEventListener('readystatechange', v); });
  async function avisa(e) {
    await cuerpo; const b = $boot(); if (!b) return; H.classList.add('m3d-baja');
    if (e.vieja) { try { if (sessionStorage.getItem('mech3d.vieja') !== P.base) { sessionStorage.setItem('mech3d.vieja', P.base); location.reload(); return; } } catch { /* sin permiso: que lo haga la persona */ } }      // se publicó otra versión a mitad de la bajada: una vez, sola
    const antes = b.textContent, t = D.createElement('button'); t.type = 'button'; b.className = 'bad'; b.setAttribute('role', 'alert');
    let hay = false; try { hay = !!localStorage.getItem('mech3d.plane.current'); } catch { /* sin permiso */ }
    b.textContent = (navigator.onLine === false ? es() ? 'Sin conexión.' : 'No connection.' : es() ? 'No llegó todo.' : "Some files didn't arrive.") + (hay ? es() ? ' Tu avión está guardado.' : ' Your airplane is saved.' : ''); t.textContent = es() ? 'Reintentar' : 'Try again'; b.append(t);
    await new Promise((ok) => { t.onclick = ok; addEventListener('online', ok, { once: true }); });
    if (e.vieja || e.recarga) { location.reload(); return new Promise(() => {}); }
    b.className = ''; b.setAttribute('role', 'status'); b.textContent = antes; pinta();
  }
  async function insiste(fn) { for (;;) try { return await fn(); } catch (e) { console.warn('carga:', e.message); await avisa(e); } }

  // ------------------------------------------------------------------ poner
  const hoja = () => new Promise((ok, no) => { const l = D.createElement('link'); l.rel = 'stylesheet'; l.href = A + P.css[0]; l.onload = ok; l.onerror = () => { l.remove(); no(new TypeError('css')); }; const s = D.getElementById('m3d-css'); s.after(l); });
  /* hay módulos que esperan al aviso «load» para ordenar lo que pusieron los demás (bar.js, indice.js): para ellos llega cuando están todos, como en la página suelta */
  let todos = false, paso = false; const nativo = Object.getOwnPropertyDescriptor(Document.prototype, 'readyState').get;
  addEventListener('load', (e) => { if (!todos) { paso = true; e.stopImmediatePropagation(); } }, true);
  Object.defineProperty(D, 'readyState', { configurable: true, get() { const s = nativo.call(D); return s === 'complete' ? 'interactive' : s; } });
  function acaba() { if (todos) return; todos = true; delete D.readyState; if (paso) dispatchEvent(new Event('load')); }
  /* en orden, como los <script type="module"> de la página */
  function mete(ids) {
    return Promise.all(ids.map((id) => new Promise((ok, no) => { const s = D.createElement('script'); s.type = 'module'; s.async = false; s.src = A + P.m[num.get(id)][1]; s.onload = ok; s.onerror = () => no(Object.assign(new TypeError(id), { recarga: true })); D.body.append(s); })));
  }
  window.M3D_GO = async () => {
    const T = M3D_CARGA.t, uno = cierre([...P.raices, 'puertas.js', ...sim]), ya = [...P.ya, ...(sim.length ? P.tras : []), ...(es() ? [] : [P.en])].map((k) => P.u[k]).filter(Boolean);
    for (const i of uno) mide.set(P.m[i][1], P.m[i][2]); for (const x of [P.css, ...ya]) mide.set(x[0], x[1]); for (const x of mide.values()) total += x;
    const todo = () => Promise.all([baja(P.css[0], P.css[2]), ...ya.map((x) => baja(x[0], x[2])), ...uno.map(trozo)]);
    await insiste(todo); T.bajado = Math.round(performance.now()); await cuerpo; await insiste(hoja);
    H.classList.remove('m3d-baja'); for (const k of P.tras) baja(P.u[k][0], P.u[k][2]).catch(() => {}); await mete(P.raices).catch(avisa); acaba(); datos.clear(); T.puesto = Math.round(performance.now());
  };
})();
