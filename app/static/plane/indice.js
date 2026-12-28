// Taller de aviones RC — el buscador: todo lo que se puede hacer, en palabras de quien lo busca, y dónde está.
//   Computador: el campo de la barra (tecla /); si no cabe, una lupa. Teléfono: la lupa y, arriba en el menú ☰, su línea. Sin escribir, la lista entera por grupos; escribiendo, acciones y aviones, con sinónimos en los dos idiomas (indice_txt.js).
//   No hace nada por su cuenta: cada línea lleva a su sitio de siempre y señala el control un momento. Desde fuera: /workshop#ir=CLAVE (simple.js). Prueba: docs/avion/tests/indice/test_indice.py
//   window.indice.abre('batería') · .cierra() · .abierto() · .busca('texto') → [{ id, t }] · .ir(id) · .todas() · .suma([{ t, d, s: 'sinónimos', h: 'Hacerlo', i: 'icono', ir(), marca: '#selector' }])
import { ic } from './icons.js?v=1';
import { hoja } from './hoja.js?v=1';
import { TYPES } from './sizing.js?v=3';
import { AVANZADO, TELEFONO, GRUPOS, LINEAS, DETALLES, TIPOS, PARECIDOS } from './indice_txt.js?v=2';

const D = document, H = D.documentElement, $ = (q, r = D) => r.querySelector(q), $$ = (q, r = D) => [...r.querySelectorAll(q)], P = () => window.plane;
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]), espera = (ms) => new Promise((ok) => setTimeout(ok, ms));
const tel = matchMedia('(max-width:820px),(max-height:500px) and (max-width:1000px)'), simple = () => H.classList.contains('simple'), es = () => H.lang !== 'en', CM = () => window.M3D_COMMUNITY || null;
const llano = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9ñ+./-]+/g, ' ').trim();
const visto = (e) => { if (!e || !e.isConnected) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };

// ------------------------------------------------------------------ 1 · ir a cada sitio
const clic = (q) => { const b = $(q); if (!b || b.disabled) return false; b.click(); return true; };
const fw = () => P().type() === 'flying_wing', con = (m) => P().method() === m, planchas = () => !con('print3d');
function di(t) { const e = D.createElement('div'); e.className = 'toast'; e.setAttribute('role', 'status'); e.innerHTML = `<span>${t}</span>`; $('#toasts').append(e); setTimeout(() => e.remove(), 6000); }
/* deja el taller a la vista: cierra Comunidad, las ventanas y las pantallas enteras */
async function libre() {
  const p = P(), eq = $('#equipo.open .eq-h'); if (H.classList.contains('sh-on') && window.shared) await window.shared.close();
  for (const [c, f] of [['trace-on', () => p.trace.close()], ['fold-on', () => p.fold.close()], ['radio-on', () => p.radio.close()]]) if (D.body.classList.contains(c)) f();
  for (const d of $$('dialog[open]')) if (d.id === 'smd') d.dispatchEvent(new Event('cancel', { cancelable: true })); else d.close(); if (p.parts.isOpen()) p.parts.close(); if (planchas() && $('#view.plans-on')) p.plansView({ open: false }); if (tel.matches && eq) eq.click();
  if (p.simple.suelta) await p.simple.suelta();
}
/* un paso de Simple (1 Tu avión · 2 Hacerlo · 3 Armarlo) */
const pantalla = async (n) => { await libre(); if (!simple()) { P().simple.ui('simple'); di('Esto está en Modo simple.'); await espera(120); } P().simple.stage(n); await espera(60); };
const avanzado = async () => { await libre(); if (simple()) { P().simple.ui('full'); di('Esto está en Modo avanzado.'); await espera(120); } };
/* Avanzado: un paso y, dentro, su sección abierta */
const paso = async (id, sec) => { await avanzado(); P().stepId(id); P().rail.step(); await espera(60); const e = sec && $(`#step-body [data-sec="${sec}"]`); if (e && !e.open) { const s = $('summary', e); if (s) s.click(); else e.open = true; } };
/* Avanzado: el panel de la derecha (piezas · equilibrio · datos). En el teléfono son pestañas */
const dato = async (k) => { await avanzado(); if (tel.matches) P().rail.show(k); else { P().panel('right', { folded: false }); clic(`#inspect-tabs [data-ins=${k}]`); } await espera(60); };
const parte = (id) => async () => { await libre(); if (simple()) await pantalla(1); P().parts.open(id); };
/* con qué se hace. No se cambia: se enseña dónde */
const metodo = async () => { await libre(); if (simple()) return pantalla(1); if (tel.matches) P().rail.show('partes'); };
/* si ya es el elegido, lo siguiente: bajarlo */
const con1 = (m) => ({ ir: () => (con(m) ? baja() : metodo()), marca: () => (con(m) ? BAJA : ELIGE(m)), h: () => (con(m) ? (simple() ? 'Hacerlo' : m === 'print3d' ? 'Imprimir' : 'Planos') : '') });
const baja = () => (simple() ? pantalla(2) : paso(con('balsa') ? 'balsa-files' : con('foamboard') ? 'foam-plans' : 'print')), BAJA = ['#simple .s-got', '#simple .s-foot .primary', '#b-export-top', '#s-down'];
const ELIGE = (m) => [`#simple [data-s="${m}"]`, `#fab-sel [data-fab="${m}"]`, `#m-partes [data-m="${m}"]`];
/* lo que sólo hay con un material: si el avión va con otro, se señala dónde se cambia */
const solo = (M, m, fn, marca) => ({ ir: () => (M.split(' ').includes(P().method()) ? fn() : metodo().then(() => di('Para eso, elige primero este material.'))), marca: () => (M.split(' ').includes(P().method()) ? marca : ELIGE(m)) });
const planos = (sec, sB) => async () => { if (simple()) return pantalla(2); return con('balsa') ? paso('balsa-files', sB || 'bf-cut') : paso('foam-plans', sec); };
/* la tarjeta del equilibrio, abierta, sobre el avión */
async function balanza() {
  await libre(); P().explode(false); if (D.body.classList.contains('wg-on')) P().stepId('wing'); if (tel.matches && !simple()) P().rail.step();
  for (let k = 0; k < 80; k++) { const h = $('#equipo .eq-h'); if (visto(h)) { if ($('#equipo.open')) return; h.click(); } await espera(100); }      // (mientras cuenta aún no tiene botón)
}
/* un campo de los mandos del ala, con su tarjeta abierta */
const mando = (sel) => async () => { await (fw() ? paso('fwctrl', 'fw-elev') : paso('wing', 'w-ail')); const c = $('#step-body .ccard[open]') || $('#step-body .ccard'); if (c) c.open = true; await espera(40); const e = c && $(sel, c); return e && (e.closest('.fld') || e); };
const hayMotor = () => { const d = P().design(); return fw() ? (d.motor || {}).mount === 'pusher' : !['none', 'edf', 'edf_pods'].includes(P().parts.current('engines')); };
const compra = (cat) => async () => { await libre(); window.shop.open(); if (cat) { await espera(80); const e = $(`dialog[open] [data-shop=have][data-v="${cat}"]`); return e && e.closest('li'); } };
const servos = (t) => async () => { await libre(); P().radio.open(t); };
const comunidad = (v) => async () => { await libre(); await window.shared.open(v); }, galeria = (o) => async () => { await libre(); P().gallery.open(o || {}); };
const NO_BALSA = () => !con('balsa'), CLASICO = () => !fw(), DEDO = () => matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600;
/* el menú del avión, abierto. sel: un <details> suyo que se despliega */
const menuDe = (sel) => async () => { await libre(); await espera(30); $('.menu').classList.add('open'); const d = sel && $(sel); if (d) d.open = true; };
/* i: icono · ir: adónde · marca: el primero que se vea · si(): cuándo sale · h(): dónde está, si depende · buscar(): sale al buscarlo aunque no esté en la lista */
const HACE = {
  partes: { i: 'partes', ir: async () => { await libre(); if (simple()) return pantalla(1); if (tel.matches) P().rail.show('partes'); }, marca: ['#simple .ptiles', '#simple .pfw', '#parts .prow', '#parts .ptog', '#m-partes .u-cuatro', '#m-partes button'] },
  tamano: { i: 'escala', ir: () => (simple() ? pantalla(1) : paso('wing', fw() ? 'fw-size' : 'w-size')), marca: ['.s-size', '[data-sec=w-size]', '[data-sec=fw-size]'] },
  ...Object.fromEntries([['alas', 'layout', 'ala'], ['forma', 'form', 'forma'], ['cuerpo', 'fuselage', 'fuselaje'], ['cola', 'tail', 'cola'], ['tren', 'gear', 'tren'], ['cabina', 'canopy', 'cabina'], ['colores', 'paint', 'pintura']].map(([k, p, i]) => [k, { i, ir: parte(p), marca: ['#partes .u-hoja-h', '#gal .gq'], si: CLASICO }])),
  motor: { i: 'motor', ir: () => (fw() ? paso('fwpod', 'fw-motor') : parte('engines')()), marca: ['#partes .u-hoja-h', '[data-sec=fw-motor]'] },
  dentro: { i: 'rayosx', ir: async () => { if (simple()) { await pantalla(1); const b = $('#s-view [data-s=inside]'); if (b && b.getAttribute('aria-pressed') !== 'true') b.click(); return; } await libre(); if (planchas()) clic('#foam-inside:not(.on)'); else P().viewMode('xray'); }, marca: ['#s-view [data-s=inside]', '#vmodes [data-mode=xray]', '#foam-inside', '#v-tel'] },
  separar: { i: 'separar', ir: async () => { await (simple() ? pantalla(1) : libre()); P().explode(true); }, marca: ['#s-view [data-s=apart]', '#v-explode', '#v-tel'], si: () => simple() || !planchas() },
  vuela: { i: 'equilibrio', ir: balanza, marca: ['#equipo .eq-h'] }, bateria: { i: 'bateria', ir: balanza, marca: ['#equipo .eq-r', '#equipo .eq-h'] }, plomo: { i: 'equilibrio', ir: balanza, marca: ['#equipo .eq-fx:not(:empty)', '#equipo .eq-f', '#equipo .eq-h'] },
  cg: { i: 'equilibrio', ir: () => (simple() ? pantalla(3) : dato('datos')), marca: ['#simple .s-cg', '#right .cgcard', '#stats'] }, peso: { i: 'bloque', ir: balanza, marca: ['#equipo .eq-num', '#equipo .eq-h'] }, datos: { i: 'datos', ir: () => dato('datos'), marca: ['#stats .dts', '#stats'] },
  fuerza: { i: 'fuerza', ir: async () => { await libre(); window.fuerza.open(); }, marca: ['#fz-h'], si: () => !!window.fuerza },
  imprimir: { i: 'impresora3d', ...con1('print3d') }, foamboard: { i: 'foamboard', ...con1('foamboard') }, balsa: { i: 'balsa', ...con1('balsa') },
  cama: { i: 'cama', ...solo('print3d', 'print3d', () => (simple() ? pantalla(2) : paso('cuts', 'c-bed')), ['#s-bed', '[data-sec=c-bed]']) },
  regla: { i: 'regla', ...solo('foamboard', 'foamboard', planos('fp-how-to'), ['#simple [data-s=how][data-v=trace]', '#step-body [data-sec=fp-how-to]']) },
  plantillas: { i: 'papel', ...solo('foamboard balsa', 'foamboard', planos('fp-dl'), ['#simple [data-s=how][data-v=pdf]', '#simple [data-bal=cut][data-v=knife]', '#step-body [data-fa=pdf]', '#step-body [data-bal=cut][data-v=knife]']) },
  laser: { i: 'laser', ...solo('foamboard balsa', 'balsa', planos('fp-dl'), ['#simple [data-s=how][data-v=laser]', '#simple [data-bal=cut][data-v=laser]', '#step-body [data-lf=go]', '#step-body [data-bal=cut][data-v=laser]']) },
  cuter: { i: 'cuter', ...solo('foamboard balsa', 'balsa', planos('fp-how-to'), ['#simple [data-bal=cut][data-v=knife]', '#simple [data-s=how]', '#step-body [data-bal=cut][data-v=knife]', '#step-body [data-sec=fp-how-to]']) },
  bajar: { i: 'bajar', ir: async () => baja(), marca: BAJA },
  comprar: { i: 'comprar', ir: compra(), marca: ['#shop-h'], si: () => !!window.shop }, comprabat: { i: 'bateria', ir: compra('batt'), marca: ['#shop-h'], si: () => !!window.shop }, compramotor: { i: 'motor', ir: compra('motor'), marca: ['#shop-h'], si: () => !!window.shop },
  pc: { i: 'computador', ir: async () => { await libre(); window.community.pc(); }, marca: ['dialog[open] h3', 'dialog[open]'], si: () => !!(CM() && window.community) && DEDO(), buscar: () => !!(CM() && window.community) },
  armar: { i: 'pasos', ir: () => (simple() || con('print3d') ? pantalla(3) : con('balsa') ? paso('balsa-files', 'bf-get') : paso('foam-plans', 'fp-sum')), marca: () => (con('print3d') ? ['#simple .s-body .s-sec'] : ['#simple .s-foot .primary', '#step-body [data-fa=fold]', '#step-body [data-bal=fold]']), h: () => (simple() ? '' : con('balsa') || con('foamboard') ? 'Planos' : 'Modo simple') },
  antes: { i: 'listo', ir: () => pantalla(3), marca: ['#simple .s-sec:has(.s-cg)', '#simple .s-cg'] },
  servos: { i: 'servo', ir: servos('place'), marca: () => ['#radio-panel .rtabs', '#radio-panel'] }, cables: { i: 'enchufe', ir: servos('wire'), marca: () => (con('balsa') ? ['#radio-panel'] : ['#radio-panel [data-tab=wire]', '#radio-panel']), si: NO_BALSA }, probar: { i: 'mandos', ir: servos('test'), marca: () => (con('balsa') ? ['#radio-panel'] : ['#radio-panel [data-tab=test]', '#radio-dock']), si: NO_BALSA },
  archivo: { i: 'lapiz', ir: menuDe(), marca: ['#m-panel .m-nom'] }, guardar: { i: 'guardar', ir: async () => { await libre(); clic('#f-save'); }, marca: ['.menu .mbtn'] }, copia: { i: 'copiar', ir: async () => { await libre(); const s = P().simple; s.saveCopy(P().design(), s.stageOf()); }, marca: ['.menu .mbtn'] },
  json: { i: 'bajar', ir: () => clic('#f-download'), marca: [] }, abrir: { i: 'abrir', ir: () => clic('#f-upload'), marca: [] }, deshacer: { i: 'deshacer', ir: async () => { await libre(); P().undo(); }, marca: ['#b-undo'], no: () => ($('#b-undo') || {}).disabled }, rehacer: { i: 'rehacer', ir: async () => { await libre(); P().redo(); }, marca: ['#b-redo', '.menu .mbtn'], si: () => !($('#b-redo') || {}).disabled },
  aviones: { i: 'avion', ir: galeria(), marca: ['#gal .gq', '#gal'], h: () => String(TYPES.length) }, tengo: { i: 'bateria', ir: async () => { await libre(); window.tengo.abrir({}); }, marca: ['#tengo #tg-h', '#tengo h2', '#tengo'], si: () => !!window.tengo }, modelo: { i: 'modelo', ir: async () => { await libre(); window.planeImport.open(); }, marca: ['#imp-t', '#imp'], si: () => !!window.planeImport },
  mios: { i: 'piezas', ir: () => (window.shared && window.M3D_SHARED ? comunidad('mine')() : menuDe('.m-mios')()), marca: ['#sh-page h3', '.m-mios summary'], h: () => { const n = Object.keys(P().simple.savedAll()).length; return n ? String(n) : ''; } },
  nuevo: { i: 'nuevo', ir: galeria({ fromNew: true }), marca: ['#gal .gq', '#gal'] }, plantillas5: { i: 'solido', ir: menuDe('.tplbox'), marca: ['.tplbox summary'] }, volante: { i: 'volante', ir: async () => { await avanzado(); P().convert(); }, marca: ['.typeask'], t: () => (fw() ? 'Convertir en un avión con cola' : 'Convertir en ala volante') },
  comunidad: { i: 'personas', ir: comunidad('com'), marca: ['#sh-page h1', '#sh-page h2', '#sh-page .sh-card:not(.ph)'], si: () => !!(window.shared && window.M3D_SHARED) }, publicar: { i: 'enviar', ir: async () => { await libre(); window.shared.publish(); }, marca: ['#sh-pub h2', '#sh-pub'], si: () => !!(window.shared && window.M3D_SHARED) },
  compartir: { i: 'compartir', ir: async () => { await libre(); clic('#b-share'); }, marca: ['#h-compartir [data-k=cp]'] }, sugerir: { i: 'comentar', ir: async () => { await libre(); window.community.open(); }, marca: ['#cm textarea'], si: () => !!(CM() && CM().feedback && window.community) }, donar: { i: 'donar', ir: async () => { await libre(); window.community.donate(); }, marca: ['dialog[open] h3', 'dialog[open]'], si: () => !!(CM() && (CM().wallets || CM().donate) && window.community) },
  ayuda: { i: 'ayuda', ir: () => { location.href = es() ? '/es/ayuda' : '/help'; }, marca: [], si: () => !!CM() },
  idioma: { i: 'idioma', ir: () => window.i18n && window.i18n.set(es() ? 'en' : 'es'), marca: [], t: () => (es() ? 'English' : 'Español'), crudo: true }, modo: { i: 'mandos', ir: async () => { await libre(); P().simple.ui(simple() ? 'full' : 'simple'); }, marca: ['#ui-sw', '#ui-tel'], t: () => (simple() ? 'Modo avanzado' : 'Modo simple'), d: () => (simple() ? 'Todas las medidas, en el mismo avión' : 'Tres pasos: elegir, hacer y armar') },
  simulador: { i: 'emisora', ir: async () => { await libre(); for (let k = 0; !window.simulador && k < 50; k++) await espera(100); if (window.simulador) await window.simulador.abre(); }, marca: ['#sim [class*=gir] .u-b', '#sim .sm-panel .u-cta', '#sim .sm-panel button', '#sim'], si: () => !!window.simulador }, inicio: { i: 'inicio', ir: () => { const a = $('.m-home'); if (a) location.href = a.href; }, marca: [], si: () => !!$('.m-home') },
  // ---- Avanzado
  perfil: { i: 'perfil', ir: () => paso('wing', fw() ? 'fw-af' : 'w-af'), marca: ['[data-sec=w-af]', '[data-sec=fw-af]'] }, alerones: { i: 'flap', ir: () => (fw() ? paso('fwctrl', 'fw-elev') : paso('wing', 'w-ail')), marca: ['[data-sec=w-ail]', '[data-sec=fw-elev]'] }, angulos: { i: 'girar', ir: () => paso('wing', fw() ? 'fw-ang' : 'w-ang'), marca: ['[data-sec=w-ang]', '[data-sec=fw-ang]'] },
  largueros: { i: 'varilla', ir: () => paso('wing', 'w-spar'), marca: ['[data-sec=w-spar]', '#step-body'] }, estructura: { i: 'refuerzos', ir: () => paso('wing', 'w-str'), marca: ['[data-sec=w-str]', '#step-body'] }, soporteservo: { i: 'servo', ir: mando('.cserv>.chkf'), marca: ['[data-sec=w-ail]', '[data-sec=fw-elev]', '#step-body'] }, bisagras: { i: 'flap', ir: mando('[data-p$=hinge_kind]'), marca: ['[data-sec=w-ail]', '[data-sec=fw-elev]', '#step-body'] },
  bancada: { i: 'motor', ir: () => (fw() ? paso('fwpod', 'fw-motor') : paso(planchas() ? 'fuse' : 'power', 'm-mount')), marca: ['[data-sec=m-mount]', '[data-sec=fw-motor]', '#step-body'], si: hayMotor, h: () => (simple() ? '' : fw() ? 'Cápsula' : planchas() ? 'Cuerpo' : 'Motor') },
  derivas: { i: 'flap', ir: () => paso('fwctrl', 'fw-fins'), marca: ['[data-sec=fw-fins]', '#step-body'], si: fw },
  seccion: { i: 'forma', ir: () => paso('fuse', 'f-kind'), marca: ['#step-body .fxs', '[data-sec=f-kind]', '#step-body'], si: CLASICO },
  otraala: { i: 'ala', ir: () => paso('wing'), marca: ['.wtabs .add', '.wtabs'], si: CLASICO },
  medcola: { i: 'cola', ir: () => paso('tail', 'h-main'), marca: ['[data-sec=h-main]', '#step-body'], si: CLASICO }, medcuerpo: { i: 'fuselaje', ir: () => (fw() ? paso('fwpod', 'fw-pod') : paso('fuse', 'f-size')), marca: ['[data-sec=f-size]', '[data-sec=fw-pod]', '#step-body'] }, tapa: { i: 'bateria', ir: () => paso('fuse', 'f-hatch'), marca: ['[data-sec=f-hatch]', '#step-body'], si: CLASICO },
  cortes: { i: 'cortar', ...solo('print3d', 'print3d', () => paso('cuts', 'c-cuts'), ['[data-sec=c-cuts]']), si: () => con('print3d') }, juntas: { i: 'juntas', ...solo('print3d', 'print3d', () => paso('cuts', 'c-joint'), ['[data-sec=c-joint]']), si: () => con('print3d') }, step: { i: 'documento', ...solo('print3d', 'print3d', async () => { if (!simple()) return paso('print', 'p-exp'); await pantalla(2); const b = $('#simple [data-s=prog][data-v=otro]'); if (b && !b.classList.contains('on') && b.getAttribute('aria-pressed') !== 'true') { b.click(); await espera(80); } }, ['#simple [data-s=fmt][data-v=step]', '[data-sec=p-exp]']), si: () => con('print3d') },
  pesos: { i: 'equilibrio', ir: async () => { await dato('equilibrio'); const d = $('#balance-lab [data-lab=masas]'); if (d && !d.open) $('summary', d).click(); }, marca: ['#balance-lab [data-lab=masas]', '#balance-lab'] }, piezas: { i: 'piezas', ir: () => dato('piezas'), marca: ['#assembly .filter', '#assembly'] }, vistas: { i: 'ver', ir: async () => { await avanzado(); if (tel.matches) P().rail.step(); }, marca: ['#vtop', '#v-tel'] },
};

// ------------------------------------------------------------------ 2 · las entradas
const suma = [], E = new Map();
for (const [id, t, d, h, s] of [...LINEAS, ...DETALLES]) { const x = HACE[id]; if (!x) { console.error('indice: falta ' + id); continue; } E.set(id, { id, s, ...x, t, d, h, tf: x.t, df: x.d, hf: x.h }); }
const NIVEL = { g: 'Fácil', b: 'Medio', y: 'Exigente', r: 'Experto' };
for (const T of TYPES) E.set('tipo:' + T.id, { id: 'tipo:' + T.id, tipo: T, i: T.kind === 'flying_wing' ? 'volante' : 'avion', t: T.name, d: NIVEL[T.lvl] || '', h: 'Avión', s: TIPOS[T.id] || '', ir: galeria({ type: T.id }), marca: [`#gal .gc[data-id="${T.id}"]`, '#gal'] });
const saleEn = (e) => { try { return !e.si || !!e.si(); } catch { return false; } }, tit = (e) => (e.tf ? e.tf() : e.t), det = (e) => (e.df ? e.df() : e.d);
const donde = (e) => {
  const x = e.hf && e.hf(); if (x) return x; if (tel.matches && TELEFONO[e.id] && !(simple() && e.h === 'Tu avión')) return TELEFONO[e.id];
  const w = simple() || !(e.id in AVANZADO) ? e.h || '' : AVANZADO[e.id]; return w === 'Partes' && !tel.matches ? 'Cambiar partes' : w;      // (como se llama su botón en cada pantalla)
};

/* cuánto se parece: cada palabra escrita tiene que casar con alguna del título o de los sinónimos; el título pesa más, y el principio de palabra más que el medio */
const letras = (a, b) => { if (Math.abs(a.length - b.length) > 1) return 9; for (let i = 0; i + 1 < a.length; i++) if (a.length === b.length && a.slice(0, i) + a[i + 1] + a[i] + a.slice(i + 2) === b) return 1; const n = a.length, m = b.length; let p = Array.from({ length: m + 1 }, (_, i) => i); for (let i = 1; i <= n; i++) { const q = [i]; for (let j = 1; j <= m; j++) q[j] = Math.min(p[j] + 1, q[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); p = q; } return p[m]; };
const junto = (t) => new Set(t.split(' ')), PALABRAS_VACIAS = junto('el la lo le los las un una de del que con y o a e en mi mis tu su se me es esta estan sea no mas para por como donde cuanto cuanta cuantos cuantas the an of to my your with for and or in on is are it i do does how what where which much many too cual cuales quiero quisiera want would like');
/* si hay algo más que buscar, éstas sólo ayudan a ordenar («poner la batería», «change color») */
const FLOJAS = junto('cambiar cambio poner pongo pone puedo puede hacer hago hace haga usar uso tener necesito necesita debo ir va van otra otro muy vez change put make makes get set use need can should go goes have am this that avion aviones plane planes airplane airplanes aeroplane');
const ingles = (t) => { try { return window.i18n && window.i18n.t ? window.i18n.t(t) : ''; } catch { return ''; } };
const comun = (a, b) => { let k = 0; while (k < a.length && a[k] === b[k]) k++; return k; };      // («imprimo» e «imprimir», «pesa» no llega)
function toca(w, dt, ds, T, S) {
  let v = 0; for (const x of dt) v = Math.max(v, x === w ? 10 : x.startsWith(w) ? 8 : w.length > 3 && w.startsWith(x) && x.length > 3 ? 6 : 0); for (const x of ds) v = Math.max(v, x === w ? 7 : x.startsWith(w) ? 5 : w.length > 4 && w.startsWith(x) && x.length > 3 ? 3 : 0);
  if (!v && w.length > 5 && [...dt, ...ds].some((x) => { const k = comun(w, x); return k > 4 && w.length - k < 4 && x.length - k < 4; })) v = 3;
  if (!v && w.length > 3 && (T.includes(w) || S.includes(w))) v = 2; if (!v && w.length > 4 && [...dt, ...ds].some((x) => x.length > 3 && letras(w, x) <= 1)) v = 2; return v;
}
/* [cuántas palabras casan, puntos] */
function nota(e, W, F, frase) {
  const t = tit(e), en = es() ? '' : ingles(t), T = llano(en || t), S = llano(`${String(e.s || '').replace(/^s: /, '')} ${en ? t : ''}`), dt = T.split(' '), ds = S.split(' '); let n = 0, k = 0;
  for (const w of W) { const v = toca(w, dt, ds, T, S); if (v) { k++; n += v; } } if (!k) return [0, 0];
  for (const w of F) n += 0.4 * toca(w, dt, ds, T, S);
  if (e.id === 'ayuda' && /^(how( to)?|como|que|what)$/.test(frase)) n += 15; const j = W.join(' '); if (frase.includes(' ') && ` ${S} `.includes(` ${frase} `) || W.length > 1 && ` ${S} `.includes(` ${j} `)) n += 9; if (!e.tipo && T.startsWith(j)) n += 4; const i = ds.indexOf(W[0]); if (i >= 0) n += Math.max(0, 3 - i * 0.5);
  if (e.tipo) n -= 0.5; else if (simple() && e.h === 'Modo avanzado') n *= 0.8; return [k, n];      // (a igualdad, primero lo que está en este modo)
}
/* Todas las palabras tienen que casar. Si con todas no sale nada, las que haya: «quitar el plomo del morro que no sé» */
function busca(q, max = 9) {
  const frase = llano(q), A = frase.replace(/[./]+(?= |$)/g, '').split(' ').filter(Boolean); if (!A.length) return []; const B = A.filter((w) => !PALABRAS_VACIAS.has(w)), C = B.filter((w) => !FLOJAS.has(w)), W = C.length ? C : B.length ? B : A, F = C.length ? B.filter((w) => FLOJAS.has(w)) : [];
  let R = []; for (const e of [...E.values(), ...suma]) { if (!saleEn(e) && !(e.buscar && e.buscar())) continue; const [k, n] = nota(e, W, F, frase); if (k) R.push([n, R.length, e, k]); } if (!R.length) return [];
  const K = Math.max(...R.map((x) => x[3])), L = raro(W); if (L && (K < W.length || !R.some((x) => llano(`${tit(x[2])} ${x[2].s || ''}`).split(' ').includes(W[0])))) return [];      // (lo que no hay, aunque se parezca a algo: «winglets» no es «wing»)
  R = R.filter((x) => x[3] === K); R.sort((a, b) => b[0] - a[0] || a[1] - b[1]); return R.filter((x) => x[0] >= 0.4 * R[0][0]).slice(0, max).map((x) => x[2]);
}
/* lo que no hacemos (helicópteros, barcos…) */
const raro = (W) => (Object.entries(PARECIDOS).find(([k]) => k.slice(3).split(' ').some((x) => W.some((w) => w === x || w.length > 4 && x.startsWith(w) || x.length > 4 && w.startsWith(x)))) || [])[1];
/* sin resultados: tres que se parezcan */
function parecidos(q) {
  const w = llano(q), L = raro(w.split(' ')) || (Object.entries(PARECIDOS).find(([k]) => k.slice(3).split(' ').some((x) => x.startsWith(w) && w.length > 2)) || [])[1]; if (L) return L.map((t) => E.get('tipo:' + t) || E.get(t)).filter((e) => e && saleEn(e));
  const par = (s) => new Set([...s].map((_, i) => s.slice(i, i + 2)).filter((x) => x.length > 1 && !x.includes(' '))), A = par(w), R = [...E.values()].filter(saleEn).map((e) => { let m = 0; for (const x of llano(`${tit(e)} ${String(e.s || '').replace(/^s: /, '')}`).split(' ')) { const B = par(x); let c = 0; for (const y of B) if (A.has(y)) c++; m = Math.max(m, 2 * c / (A.size + B.size || 1)); } return [m, e]; }).sort((a, b) => b[0] - a[0]);
  return R[0] && R[0][0] > 0.34 ? R.slice(0, 3).map((x) => x[1]) : ['trainer', 'biplane', 'fw_zagi'].map((t) => E.get('tipo:' + t)).filter(Boolean);
}

// ------------------------------------------------------------------ 3 · cómo se ve
const nom = (e) => (e.crudo ? `<span data-no-i18n translate="no">${esc(tit(e))}</span>` : esc(tit(e)));
const fila = (e, larga) => { const d = larga && det(e), h = donde(e); return `<button type="button" class="u-mi" data-i="${esc(e.id)}"${e.no && e.no() ? ' disabled' : ''}>${ic(e.i || 'derecha')}<span>${nom(e)}${d ? `<small>${esc(d)}</small>` : ''}</span>${h ? `<small>${esc(h)}</small>` : ''}</button>`; };
const lista = () => `<div class="ind-g">${GRUPOS.map(([g, L]) => [g, L.map((id) => E.get(id)).filter((e) => e && saleEn(e))]).filter((x) => x[1].length).map(([g, L]) => `<section><h3>${g}</h3>${L.map((e) => fila(e)).join('')}</section>`).join('')}</div>`;
function resultados(q) {
  const R = busca(q); if (R.length) return R.map((e) => fila(e, 1)).join(''); const s = E.get('sugerir');
  return `<p class="ind-no"><b><span>No hay</span> <span data-no-i18n translate="no">${es() ? '«' : '“'}${esc(q.trim())}${es() ? '»' : '”'}</span></b><span>Lo más parecido:</span></p>${parecidos(q).map((e) => fila(e, 1)).join('')}${s && saleEn(s) ? `<button type="button" class="u-mi" data-i="sugerir">${ic('comentar')}<span>Pedir lo que falta</span></button>` : ''}`;
}

// ------------------------------------------------------------------ 4 · señalar
let tM = 0, tocado = 0; for (const n of ['pointerdown', 'wheel']) addEventListener(n, () => { tocado++; }, { capture: true, passive: true });
function senala(M, dado) {
  clearInterval(tM); for (const x of $$('.ind-marca')) x.classList.remove('ind-marca'); let k = 0; const yo = tocado;
  const otra = () => { const e = dado && visto(dado) ? dado : M.map((q) => $$(q).find(visto)).find(Boolean); return e && e.tagName === 'DETAILS' && $('summary', e) || e; };
  return new Promise((ok) => {
    const ve = () => {
      if (tocado !== yo) return ok(null); const e0 = otra();                                    // (ya está en otra cosa: no se le mueve la página)
      if (!(e0 && (e0 === dado || k > 6 || $$(M[0]).some((x) => x.contains(e0))))) { if (k++ < 80) return void setTimeout(ve, 80); if (!e0) return ok(null); }      // (el primero de la lista puede tardar un poco más que los otros)
      let e = e0; e.scrollIntoView({ block: e.offsetHeight > 0.3 * innerHeight || e.tagName === 'SUMMARY' ? 'start' : 'center', behavior: 'instant' }); e.classList.add('ind-marca'); const t0 = Date.now(); ok(e);
      tM = setInterval(() => { if (Date.now() - t0 > 2400) { clearInterval(tM); e.classList.remove('ind-marca'); } else if (!e.isConnected && otra()) { e = otra(); e.classList.add('ind-marca'); } }, 120);      // (si se vuelve a pintar, sigue señalado)
    };
    ve();
  });
}
let turno = 0;
async function ir(id) {
  const e = E.get(id) || suma.find((x) => x.id === id); if (!e || e.no && e.no()) return null; const yo = ++turno; cierra(); await espera(20); if (P().simple.suelta) await P().simple.suelta();      // («atrás», en su sitio antes de abrir lo siguiente)
  const M = [].concat((typeof e.marca === 'function' ? e.marca() : e.marca) || []), r = await e.ir(), dado = r instanceof Element ? r : null; if (yo !== turno) return null; return dado || M.length ? senala(M, dado) : true;
}

// ------------------------------------------------------------------ 5 · la ventana: una sola. En el computador, encima del campo; en el teléfono, desde abajo
const CAMPO = 'Costillas, servos, CG…', g = $('#bar > .grow'), puerta = D.createElement('button');
puerta.type = 'button'; puerta.id = 'ind-b'; puerta.className = 'u-b'; puerta.setAttribute('aria-label', 'Buscar'); puerta.setAttribute('aria-haspopup', 'dialog'); puerta.dataset.key = '/';
puerta.innerHTML = `${ic('buscar', 's')}<span class="n1">${CAMPO}</span><span class="n2">Buscar</span><kbd aria-hidden="true" data-no-i18n translate="no">/</kbd>`; if (g) g.prepend(puerta); puerta.onclick = () => abre();
let v = null; const abierto = () => !!(v && v.open && D.body.classList.contains('ind-on')), Q = () => $('#ind-q');
function pinta() { const c = $('.u-hoja-c', v), q = Q().value; c.innerHTML = q.trim() ? resultados(q) : lista(); c.scrollTop = 0; }
const filas = () => $$('[data-i]:not(:disabled)', v);
function teclas(e) {
  if (e.key === 'Escape' && Q().value) { Q().value = ''; pinta(); Q().focus(); }                                              // (la primera borra; la segunda, la de hoja.js, cierra)
  else if (e.key === 'Enter' && e.target === Q()) { const b = Q().value.trim() && filas()[0]; if (b && !e.isComposing) ir(b.dataset.i); }
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { const L = [Q(), ...filas()], k = L.indexOf(D.activeElement); L[(Math.max(0, k) + (e.key === 'ArrowDown' ? 1 : -1) + L.length) % L.length].focus(); }
  else return; e.preventDefault(); e.stopPropagation();
}
function sitio() { if (!v || !v.open || tel.matches) return; const r = (visto(puerta) ? puerta : g).getBoundingClientRect(), W = v.offsetWidth; v.style.left = `${Math.round(Math.max(8, Math.min(r.left + r.width / 2 - W / 2, innerWidth - W - 8)))}px`; v.style.top = '8px'; }
function abre(texto = '') {
  if (!P() || !P().simple) return; if (!abierto()) {
    const nueva = !v; v = hoja({ id: 'ind', t: 'Buscar', by: puerta, w: 1000, cls: 'ind', close: () => D.body.classList.remove('ind-on') });
    $('.u-hoja-h h2', v).insertAdjacentHTML('afterend', `<label class="ind-q">${ic('buscar', 's')}<input type="search" id="ind-q" placeholder="${CAMPO}" aria-label="Buscar" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go"></label>`);
    Q().addEventListener('input', pinta); if (nueva) { v.addEventListener('keydown', teclas, true); v.addEventListener('click', (e) => { const b = e.target.closest('[data-i]'); if (b && !b.disabled) ir(b.dataset.i); }); }
    D.body.classList.add('ind-on');
  }
  Q().value = texto; pinta(); sitio(); if (!tel.matches || texto) Q().focus(); else $('[data-cierra]', v).focus({ preventScroll: true });      // (en el teléfono, primero la lista: el teclado sale al tocar el campo)
}
/* al ir a un sitio el foco se va con uno: no vuelve al campo */
function cierra() { D.body.classList.remove('ind-on'); if (v && v.open) { v._by = null; v.close(); } }
/* «/» desde cualquier sitio donde no se esté escribiendo */
addEventListener('keydown', (e) => { if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || /^(TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.tagName === 'INPUT' && !/^(range|checkbox|button|radio)$/.test(e.target.type) || e.target.isContentEditable || $('dialog:modal') || !visto(puerta)) return; e.preventDefault(); e.stopImmediatePropagation(); abre(); }, true);
addEventListener('resize', sitio); tel.addEventListener('change', cierra); addEventListener('mech3d-lang', () => { if (abierto()) pinta(); });
{ const b = $('#m-ind'); if (b) b.onclick = () => abre(); }
/* «Ayuda»: en la barra y en el menú, sólo en la versión pública */
{ const pon = () => { for (const a of $$('#n-ay,#m-ay')) { a.hidden = !CM(); a.href = es() ? '/es/ayuda' : '/help'; } }; pon(); addEventListener('mech3d-lang', pon); addEventListener('load', pon); }

/* lo que otros suman sin decir qué señalar (sim.js). «sim» es la línea «simulador» de aquí */
const SENAL = { 'sim-mando': ['#smd h2', '#smd'] };
window.indice = { abre, cierra, abierto, busca: (q) => busca(q).map((e) => ({ id: e.id, t: tit(e) })), ir, senala, todas: () => [...E.values(), ...suma].filter(saleEn).map((e) => e.id),
  suma: (L) => { for (const x of L) { if (x.id === 'sim') continue; const id = x.id || `mas:${llano(x.t)}`, k = suma.findIndex((y) => y.id === id), e = { d: '', s: '', h: '', marca: SENAL[id] || [], ...x, id }; if (k >= 0) suma[k] = e; else suma.push(e); } if (abierto()) pinta(); } };
