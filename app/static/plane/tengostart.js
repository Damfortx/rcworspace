// «Lo que ya tengo»: las entradas (galería, menú, #tengo) y lo que el taller necesita saber. La ventana (tengo.js, tengo_calc.js, sus datos y tengo.css) baja al abrirla.
import { sinMio, enCompras } from './tengo_mio.js?v=1';
import { ICONOS as COMUN } from './icons.js?v=1';
const $ = (q, r = document) => r.querySelector(q), lang = () => ((window.i18n && window.i18n.lang ? window.i18n.lang() : document.documentElement.lang) === 'es' ? 'es' : 'en'), LS = 'mech3d.tengo';
const T = {
  es: { chip: 'Con lo que tengo', menu: 'Con lo que tengo…', fila: 'Con tu equipo', cambia: 'Cambiar', quita: 'Quitar', fail: 'No pude cargarlo. Mira tu conexión y prueba otra vez.', nota: 'Tu equipo no viaja en el enlace: allí sale con el recomendado.', cambios: 'Cambios para tu equipo', nc: (n) => (n > 1 ? `${n} cambios` : '1 cambio'), des: 'Deshacer', desT: 'Deshacer todos', puesto: (x) => `Adaptado a tu equipo: ${x}.` },
  en: { chip: 'With what I have', menu: 'With what I have…', fila: 'With your gear', cambia: 'Change', quita: 'Remove', fail: "I couldn't load it. Check your connection and try again.", nota: 'Your gear stays out of the link: it opens there with the recommended one.', cambios: 'Changes for your gear', nc: (n) => (n > 1 ? `${n} changes` : '1 change'), des: 'Undo', desT: 'Undo all', puesto: (x) => `Adapted to your gear: ${x}.` },
};
const icono = (n, d) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${(COMUN && COMUN[n]) || d}"/></svg>`, BAT = icono('bateria', 'M4 7h13.500v11H4z M17.500 9.500c2 0 3-1 3-3V4 M17.500 11.500c3 0 5-1.500 5-4.500V4 M8.500 7v11 M13 7v11'), UI = './tengo.js?v=1';

/* lo apuntado: en este navegador; si no deja guardar (ventana privada, sin sitio), en la memoria de esta página */
const MEM = {}; const guarda = {
  lee(k) { if (k in MEM) return MEM[k]; try { return localStorage.getItem(k); } catch { return null; } },
  pon(k, v) { try { localStorage.setItem(k, v); delete MEM[k]; return true; } catch { MEM[k] = v; return false; } },
  borra(k) { delete MEM[k]; try { localStorage.removeItem(k); } catch { /* */ } },
};
const json = (k) => { try { return JSON.parse(guarda.lee(k)); } catch { return null; } };

let U = null, tries = 0, pide = /^#tengo$/.test(location.hash);
const ui = () => (U = U || import(tries ? `${UI}&r=${tries}` : UI).catch((e) => { U = null; tries++; throw e; }));
function avisa(txt, mas = '', ms = 7000, k = 'warn') { const b = $('#toasts'); if (!b) return; const q = document.createElement('div'); q.className = `toast ${k}`; q.setAttribute('role', 'status'); q.setAttribute('data-no-i18n', ''); q.innerHTML = `<span>${txt}</span>${mas}`; b.append(q); setTimeout(() => q.remove(), ms); return q; }
async function abrir(o) { pide = true; try { const m = await ui(); m.abrir(o); cuenta('open'); } catch (e) { console.warn('tengo', e); avisa(T[lang()].fail); if (o && o.volver) o.volver(); } finally { pide = false; } }
/* contador anónimo (app/stats.py): abrir, ver aviones, hacer uno. Nunca qué equipo. La ventana puede abrirse antes que el taller: espera a que esté */
function cuenta(v, n = 0) { const c = window.community; if (c && c.seen) c.seen('tengo', v); else if (n < 60) setTimeout(cuenta, 1000, v, n + 1); }

/* lo que viaja. Enlaces y Comunidad: el mismo avión con el equipo recomendado, ni el equipo ni sus pesos.
   Al servidor (sólo si el navegador no puede calcular): las medidas y el peso total, que hacen falta para que aguante; de cada cosa, el peso recomendado, y "mio": 1 */
let SZ = null; const COSAS = ['battery_g', 'battery_len', 'motor_g', 'servo_g', 'rx_esc_g'];
const limpio = (d) => { const q = sinMio(d); if (q === d) return d; const c = JSON.parse(JSON.stringify(q)); if (SZ) SZ.applyAuto(c, { getAf: SZ.perfiles }); else if (c.mass) for (const k of COSAS) delete c.mass[k]; return c; };
/* lo que hace falta sólo con un avión que ya lleva su equipo (qué sale al servidor, avisos, compras, balsa): tengo_taller.js, que baja entonces */
let X = null, XP = null; const taller = () => (XP = XP || import('./tengo_taller.js?v=1').then((m) => { X = m; m.monta(A); return m; }).catch((e) => { XP = null; throw e; }));
const vivo = () => { const d = window.plane && window.plane.live && window.plane.live(); return d && d.assist && typeof d.assist.mio === 'object' && d.assist.mio ? d : null; };
function fila() {
  const t = T[lang()]; if (!vivo()) return ''; if (X) X.revisa(); else taller().then(() => X.revisa()).catch(() => {}); const m = X && X.aviso();
  return `<div class="tg-fila" data-no-i18n translate="no">${BAT}<span>${t.fila}</span><button type="button" data-tengo="1">${t.cambia}</button><button type="button" data-tengo="no">${t.quita}</button>${X ? X.cambios() : ''}${m ? `<p role="status">${icono('aviso', 'M12 3.500 22 20.500H2z M12 10v4.500 M12 17.300v.2')}<span>${m}</span></p>` : ''}</div>`;
}
/* una petición al servidor: si el avión lleva su equipo, sale tapado. Sin poder bajar lo que lo tapa, no sale */
const sale = (net, i, o) => { const t = o && o.body; return typeof t === 'string' && (t.includes('"mio":{') || t.includes('"mass":{') && vivo()) ? taller().then((m) => net(i, { ...o, body: m.tapado(t) })) : net(i, o); };
const galeria = () => { const P = window.plane; if (P && P.gallery) P.gallery.open({}); };
let corte = '';
const A = { T, lang, avisa, guarda, json, vivo, limpio, COSAS, LS, fila };
window.tengo = {
  abrir, limpio, sale, fila, guarda, cuenta, compra: (P, L, l) => (X ? X.compra(P, L, l) : enCompras(P, L, l)), pesa: (j, d) => (d && d.assist && d.assist.mio ? taller().then((m) => m.pesa(j, d)) : j), abierta: () => pide || !!$('#tengo[open]'),
  nota: () => (vivo() ? ' ' + T[lang()].nota : ''),
  /* lo que espera en mech3d.tengo.va → opciones de makeDesign. Vale una vez, para ese avión y durante 10 minutos */
  toma(id, span) {
    const v = json(LS + '.va'); guarda.borra(LS + '.va'); guarda.borra(LS + '.no'); corte = ''; if (X) X.olvida();
    if (!v || v.id !== id || v.span !== span || !(Date.now() - v.t < 6e5)) return {}; if (v.mio) taller().catch(() => {}); const r = v.mio && v.mio.r; if (r) { delete v.mio.r; taller().then((m) => m.adapta(r)).catch(() => avisa(T[lang()].fail)); }      // los cambios se ponen en cuanto el avión está abierto
    corte = v.corte === 'cuter' ? 'knife' : v.corte === 'laser' ? 'laser' : '';
    return { ...(v.bed ? { bed: v.bed } : {}), ...(v.mio ? { mio: v.mio } : {}), ...(v.fil ? { mat: v.fil } : {}) };
  },
  /* balsa: láser o cúter, lo que dijo (balsaui.js, al estrenar un diseño) */
  corta(b) { if (corte && b) b.cut = corte; corte = ''; return b; },
};

function entradas() {
  const cats = $('#gal .gcats'), up = $('#f-model') || $('#f-upload'), boton = (id, v) => { const b = document.createElement('button'); b.type = 'button'; b.id = id; b.dataset.tengo = v; if (v === 'menu') b.className = 'u-mi'; b.innerHTML = `${BAT}<span></span>`; b.setAttribute('data-no-i18n', ''); b.setAttribute('translate', 'no'); b.setAttribute('aria-haspopup', 'dialog'); return b; };
  if (cats && !$('#gal-tengo')) cats.prepend(boton('gal-tengo', 'gal')); if (up && !$('#f-tengo')) up.after(boton('f-tengo', 'menu')); nombres();
}
const nombres = () => { for (const [q, k] of [['#gal-tengo span', 'chip'], ['#f-tengo span', 'menu']]) { const e = $(q); if (e) e.textContent = T[lang()][k]; } };
document.head.append(Object.assign(document.createElement('style'), { textContent: '#gal-tengo{display:inline-flex!important;align-items:center;gap:7px}#gal-tengo{background:none!important;color:#f4f3ee!important;box-shadow:inset 0 0 0 1.5px #f4f3ee!important}#gal-tengo svg,.tg-fila svg{width:19px;height:19px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linejoin:round;stroke-linecap:round}.tg-fila{display:flex;flex-wrap:wrap;align-items:center;gap:0 8px;min-height:44px}.tg-fila>span{flex:1}.tg-fila button,.toast [data-tengo]{min-height:44px;padding:0 4px;background:none;border:0;color:inherit;text-decoration:underline;text-underline-offset:4px;cursor:pointer}.tg-cb{flex:1 0 100%;display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:0 0 10px}.tg-cb small{flex:1 0 100%;font-size:15px;opacity:.8}.tg-cb.tg-cb button{display:inline-flex;align-items:center;gap:7px;padding:0 12px;border-radius:12px;background:#ffffff17;text-decoration:none}.tg-cb svg{width:17px;height:17px}#tg-av{display:none}html:not(.simple) body:not(.radio-on,.fold-on,.trace-on) #tg-av:not(:empty){display:block;flex:none;padding:0 14px;border-bottom:1px solid #ffffff1f}#tg-av summary{display:flex;align-items:center;gap:8px;min-height:44px;cursor:pointer;list-style:none}#tg-av summary::-webkit-details-marker{display:none}#tg-av summary>span{flex:1;font-size:14.5px;white-space:nowrap}#tg-av summary::after{content:"";width:8px;height:8px;margin:0 4px;border:solid;border-width:0 1.8px 1.8px 0;transform:translateY(-2px) rotate(45deg)}#tg-av[open] summary::after{transform:translateY(2px) rotate(225deg)}#tg-av svg{width:19px;height:19px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linejoin:round;stroke-linecap:round}#tg-av .tg-fila>:is(svg,span){display:none}.tg-fila p{display:flex;gap:8px;flex:1 0 100%;margin:0 0 6px;color:#ffb27a}' }));
document.addEventListener('click', (e) => { const b = e.target.closest && e.target.closest('[data-tengo]'); if (!b) return; const v = b.dataset.tengo; if (/^des/.test(v)) { taller().then((m) => m.deshace(b.dataset.k)).catch(() => avisa(T[lang()].fail)); return; } if (v === 'no') { taller().then((m) => m.quita()).catch(() => avisa(T[lang()].fail)); return; } const g = v === 'gal'; if (g) { try { window.plane.gallery.close(); } catch { /* */ } } abrir({ ver: v === '1', volver: g ? galeria : null }); });
/* quien llega de la portada y cierra sin elegir vuelve a ella; con el enlace suelto, quien es nuevo cae en la galería y quien ya tenía un avión se queda con él */
const portada = () => { try { const u = new URL(document.referrer); return u.origin === location.origin && /^\/(en|es)?\/?$/.test(u.pathname) && history.length > 1; } catch { return false; } };
function pedido(alEntrar) { if (!/^#tengo$/.test(location.hash)) return; history.replaceState(null, '', location.pathname + location.search); abrir({ volver: alEntrar === true && portada() ? () => history.back() : guarda.lee('mech3d.plane.current') == null ? galeria : null }); }
addEventListener('hashchange', pedido); addEventListener('mech3d-lang', nombres); pedido(true);
(async () => { for (let k = 0; k < 2400 && !(window.plane && window.plane.radio && $('#gal .gcats')); k++) await new Promise((r) => setTimeout(r, 50)); setTimeout(entradas, 60); SZ = await import('./sizing.js?v=3'); if (vivo()) taller().catch(() => {}); })();
