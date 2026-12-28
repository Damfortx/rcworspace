// Simulador: traerlo con una conexión de teléfono. Baja los módulos sin esperar a que el taller esté listo, vuelve a pedir lo que se corte, dice en qué va y,
// si no llega, deja «Reintentar» sin tocar el avión. Mientras el simulador tapa el taller, el 3D del taller no se dibuja.
// La lista exacta de archivos la pone la página empaquetada (window.M3D_SIM = ['/ruta.js' | ['/ruta.js', bytes], …]: lo que el taller no baja). Con los archivos sueltos se siguen sus import.
// Siempre se bajan con fetch ANTES de importar: el navegador (Chrome también) recuerda un import() que falló y ya no vuelve a pedirlo.
import { T, pct } from './sim_txt.js?v=1';
import { ic } from './icons.js?v=1';
const D = document, H = D.documentElement, $ = (q, r = D) => r.querySelector(q), espera = (ms) => new Promise((r) => { setTimeout(r, ms); });
const PAUSAS = [500, 1000, 2000, 4000, 8000], QUIETO_MS = 30000, SITIO = /^#(sim$|sala=)/i;

// ------------------------------------------------------------------ bajar
/* espera a volver a intentarlo; si el teléfono dice que no hay red, hasta que vuelva */
const pausa = async (ms) => { if (navigator.onLine === false) await Promise.race([new Promise((r) => { addEventListener('online', r, { once: true }); }), espera(15000)]); else await espera(ms); };
/* fn con reintentos. Un archivo que ya no existe (se publicó otra versión) no se vuelve a pedir */
export async function insiste(fn, alCortar) {
  for (let k = 0; ; k++) try { return await fn(); } catch (e) { if (k >= PAUSAS.length || e.vieja || !(e instanceof TypeError || e.name === 'AbortError' || e.red)) throw e; if (alCortar) alCortar(true); await pausa(PAUSAS[k]); }
}
/* un archivo entero, a la caché del navegador; import() lo saca luego de ahí. Si deja de llegar, se corta y se pide otra vez */
async function baja(u, texto) {
  const c = new AbortController(); let t = 0; const vivo = () => { clearTimeout(t); t = setTimeout(() => c.abort(), QUIETO_MS); }; vivo();
  try {
    const r = await fetch(u, { signal: c.signal }); if (!r.ok) throw Object.assign(new Error(`${u}: ${r.status}`), { vieja: r.status === 404 || r.status === 410, red: r.status >= 500 || r.status === 429 });
    if (texto) return await r.text(); const l = r.body && r.body.getReader(); if (l) for (;;) { const q = await l.read(); if (q.done) break; vivo(); } else await r.arrayBuffer();
  } finally { clearTimeout(t); }
}
const lista = () => (Array.isArray(window.M3D_SIM) ? window.M3D_SIM : []).map((x) => (Array.isArray(x) ? x : [x, 1]));
const importa = () => Promise.all([import('./sim_ui.js?v=1'), import('./sim_modelo.js?v=1'), import('./sim_fisica.js?v=1'), import('./sim_mando_ui.js?v=1').catch((e) => { if (e instanceof TypeError) throw e; console.warn('simulador: sin la pantalla del control', e); })]);

/* archivos sueltos: esos módulos y todo lo que importan de forma estática, menos lo que ya bajó la página (la misma expresión que Site._graph de app/public.py). En el PC de casa no hace falta */
const IMP = /(?:^|[\n;}])\s*(?:import|export)\b[^'"()`;]*?['"](\.\/[^'"]+)['"]/g;
async function sigue(entradas, alCortar) {
  if (!window.MECH3D_PUBLIC) return; const ya = new Set([...D.querySelectorAll('link[rel=modulepreload],script[type=module][src]')].map((e) => e.href || e.src));
  const pide = async (u) => { if (ya.has(u)) return; ya.add(u); const t = await insiste(() => baja(u, true), alCortar); await Promise.all([...t.matchAll(IMP)].map((m) => pide(new URL(m[1], u).href))); };
  await Promise.all(entradas.map((k) => pide(new URL(`./${k}.js?v=1`, import.meta.url).href)));
}

const va = { hecho: false, cual: 'cg_baja', n: 0, de: 0, corte: false, pinta() {} };
let bajando = null; const llego = new Set();
function modulos() {
  if (bajando) return bajando;
  bajando = (async () => {
    const L = lista(); va.de = L.reduce((s, x) => s + x[1], 0); va.n = L.reduce((s, x) => s + (llego.has(x[0]) ? x[1] : 0), 0); va.corte = false; va.pinta();
    const corta = () => { va.corte = true; va.pinta(); };
    await Promise.all(L.map(async ([u, z]) => { if (llego.has(u)) return; await insiste(() => baja(u), corta); llego.add(u); va.n += z; va.corte = false; va.pinta(); }));
    if (!L.length) { await sigue(['sim_ui', 'sim_modelo', 'sim_fisica', 'sim_mando_ui'], corta); va.corte = false; va.pinta(); }
    /* con todo en la caché, un import que falla no es la red: el navegador recuerda un fallo de antes, y sólo se arregla recargando */
    await importa().catch(async () => { await espera(300); return importa(); }).catch((e) => { throw Object.assign(e, { recarga: e instanceof TypeError }); });
    va.hecho = true;
  })();
  bajando.catch(() => { bajando = null; });
  return bajando;
}
/* la pantalla del control sola (#sim-mando) */
export const pantallaMando = () => (lista().length ? Promise.resolve() : sigue(['sim_mando_ui'])).then(() => import('./sim_mando_ui.js?v=1')).catch((e) => {
  const c = $('#toasts'), t = D.createElement('div'); t.className = 'toast err'; t.setAttribute('data-no-i18n', ''); t.innerHTML = '<span></span><button type="button" class="u-b u-l"></button>'; t.firstChild.textContent = T(e instanceof TypeError ? 'cg_no' : 'mal'); t.lastChild.textContent = T('reint');
  t.lastChild.onclick = () => { t.remove(); location.hash = ''; location.hash = '#sim-mando'; }; if (c) { c.append(t); setTimeout(() => t.remove(), 15000); } throw e;
});

// ------------------------------------------------------------------ el 3D del taller, quieto mientras no se ve
let quieto = null, tapado = false;
function taller() {
  const on = tapado || H.classList.contains('sim-on'); if (on === !!quieto) return;
  if (!on) { const q = quieto; quieto = null; if (q.R.render === q.nada) q.R.render = q.antes; q.v.req(); return; }
  const v = window.plane && window.plane._view, R = v && v.renderer; if (!R) return;
  const antes = R.render, nada = function (e, c) { if (e !== v.scene || R.getRenderTarget()) return antes.call(R, e, c); }; quieto = { v, R, antes, nada }; R.render = nada;
}
new MutationObserver(taller).observe(H, { attributes: true, attributeFilter: ['class'] });

// ------------------------------------------------------------------ la espera
/* en el mismo sitio que la de sim_ui.js, con el fondo oscuro del aviso de carga del taller. Estilo aquí: sim.css es de lo que viene después */
const CSS = '#sim.sm-carga{background:var(--mat);display:grid;place-items:center;align-content:center;gap:22px;padding:24px;text-align:center}.sm-carga p{display:flex;flex-direction:column;align-items:center;gap:16px;margin:0;font-size:17px}.sm-carga p i{display:contents}.sm-carga p .ic{width:34px;height:34px;color:var(--cta)}.sm-carga .n{display:block;min-height:1.4em;color:var(--soft);font-variant-numeric:tabular-nums}.sm-carga .u-cta{min-width:220px}';
function capa(alSalir) {
  const e = D.createElement('section'); e.id = 'sim'; e.className = 'sm-carga'; e.dataset.f = 'carga'; e.setAttribute('data-no-i18n', ''); e.setAttribute('translate', 'no'); e.setAttribute('aria-label', T('tab'));
  const GIRA = '<span class="spin"></span>'; e.innerHTML = `<style>${CSS}</style><p><i>${GIRA}</i><span><span role="status"></span><span class="n" aria-hidden="true"></span></span></p><button type="button" class="u-b u-t" data-c="sal"></button>`;
  const pon = (q, t) => { if (q.textContent !== t) q.textContent = t; }, sal = $('[data-c=sal]', e), dibujo = $('p i', e); let otra = null;
  const api = {
    e, pinta(k, n = '') { const b = $('[data-c=otra]', e); if (b) b.remove(); if (!$('.spin', dibujo)) dibujo.innerHTML = GIRA; pon($('[role=status]', e), T(k)); pon($('.n', e), n); pon(sal, T('volver')); },
    /* no llegó: qué pasa y el botón que lo arregla */
    falla: (k) => new Promise((r) => { api.pinta(k); dibujo.innerHTML = ic('aviso'); const b = D.createElement('button'); b.type = 'button'; b.className = 'u-b u-cta u-g'; b.dataset.c = 'otra'; b.textContent = T('reint'); sal.before(b); b.focus({ preventScroll: true }); otra = () => { otra = null; r(); }; }),
  };
  e.addEventListener('click', (q) => { const b = q.target.closest('[data-c]'); if (b) { if (b.dataset.c === 'sal') alSalir(); else if (otra) otra(); } });
  D.body.append(e); return api;
}
/* recargar sólo si el avión quedó guardado tal como está */
function recarga() { let ok = false; try { ok = localStorage.getItem('mech3d.plane.current') === JSON.stringify(window.plane.design()); } catch { /* sin permiso */ } if (ok) location.reload(); return ok; }

/* Trae el simulador y espera al taller. true = se puede abrir; false = la persona se fue antes. Un error que no es de la red sale tal cual */
export async function trae() {
  const P = () => window.plane, listo = () => !!(P() && P().ready && P().ready()); if (va.hecho && listo()) return true;
  let fuera = false, hecho = false, c = null, sal; const salio = new Promise((r) => { sal = () => { fuera = true; r(false); }; }), h0 = location.hash;
  const cambia = () => { if (location.hash !== h0 && !SITIO.test(location.hash)) sal(); }, toca = (e) => { if (e.target.closest && e.target.closest('#sh-tabs [data-tab]:not([data-tab=sim]),#sim-tabs [data-tab]:not([data-tab=sim]),#bar .logo')) sal(); };
  const pinta = va.pinta = () => { if (!c || c.mal) return; if (va.hecho) c.pinta('cg_avion'); else c.pinta(va.corte ? 'cg_corte' : 'cg_baja', va.de && !va.corte ? pct(Math.floor(100 * va.n / va.de)) : ''); };
  /* hasta que el taller no está, su propio aviso de carga es el que se ve */
  const abreCapa = (async () => { if (!SITIO.test(h0)) await espera(150); while (!P() && !fuera) await espera(50); if (!fuera && !c && !hecho) { c = capa(sal); tapado = true; taller(); pinta(); } })();
  addEventListener('popstate', cambia); addEventListener('hashchange', cambia); D.addEventListener('click', toca, true);
  const tarea = (async () => {
    for (;;) {
      try { await modulos(); break; } catch (e) {
        if (fuera) return false; if (!(e instanceof TypeError || e.name === 'AbortError' || e.red || e.vieja || e.recarga)) throw e; console.warn('simulador: no llegó', e); await abreCapa; if (fuera) return false;
        c.mal = true; await c.falla(e.vieja ? 'cg_vieja' : e.recarga ? 'mal' : 'cg_no'); c.mal = false; if ((e.vieja || e.recarga) && recarga()) await new Promise(() => {}); pinta();
      }
    }
    pinta(); while (!P() && !fuera) await espera(50); for (let k = 0; !fuera && !listo() && k < 400; k++) await espera(50); return !fuera;
  })();
  let bien = false;
  try { bien = await Promise.race([tarea, salio]); return bien; } finally {
    hecho = true; tarea.catch(() => {}); va.pinta = () => {}; removeEventListener('popstate', cambia); removeEventListener('hashchange', cambia); D.removeEventListener('click', toca, true);
    if (!bien) { if (SITIO.test(location.hash)) history.replaceState(null, '', location.pathname + location.search); if (c) c.e.remove(); tapado = false; taller(); }
    else if (c) { const q = c.e, fin = () => { o.disconnect(); clearTimeout(t); q.remove(); tapado = false; taller(); }, o = new MutationObserver((L) => { if (L.some((m) => [...m.addedNodes].some((n) => n.id === 'sim'))) fin(); }), t = setTimeout(fin, 4000); o.observe(D.body, { childList: true }); }      // se quita cuando sim_ui.js pone la suya
  }
}
