// Taller de aviones RC — pestañas «Taller · Comunidad · Mis aviones» de la versión pública (diseño: comunidad_spec.md). Textos en los dos idiomas, aquí dentro.
// Sólo existe si el servidor lo ofrece (app/shared.py pone window.M3D_SHARED = {approve}). Es una capa por encima del taller: detrás todo sigue como estaba.
// Lo que escribió otra persona se pinta SIEMPRE con textContent (h()), nunca como HTML, y su diseño pasa por cleanDesign() antes de dibujarse o abrirse.
// Al abrir uno se usa el camino de los enlaces compartidos (#p= → fromLink() de simple.js): el avión propio queda guardado y se puede volver.
// Guardar sin perder nada (huella, copias, en qué paso va) es de simple.js: window.plane.simple.stash(), keep(), back()…
import { encode, cleanDesign } from './share.js?v=1';
import { fillDefaults } from './geom.js?v=3';
import { naca4, nacaCode, resample } from './airfoil.js?v=2';
import { silhouetteSvg, useAf } from './bodygeo.js?v=1';
import { catalog } from './catalog.js?v=1';
import { ic } from './icons.js?v=1';
import { compartir } from './compartir.js?v=1';

const TX = {
  en: { taller: 'Workshop', com: 'Community', mine: 'My planes', tabs: 'Sections', sort: 'Order', sortNew: 'Newest', sortTop: 'Most opened', filter: 'Filter', all: 'All planes', gMethod: 'Material', gState: 'Status',
    print3d: '3D print', foamboard: 'Foamboard', balsa: 'Balsa', idea: 'Idea', making: 'In progress', done: 'Built', flew: 'Flown', said: '(their words)', by: 'by {nick}', anon: 'Anonymous',
    share: 'Publish', shareMine: 'Publish my airplane', more: 'Show more', empty: 'Be the first to publish an airplane', yours: 'Yours here', none: 'No airplanes with that filter.', showAll: 'Show all',
    wait: 'Your airplane', theirs: '«{name}» is from the community. Make your version and change something before publishing it.',
    off: "Couldn't load the community.", offPub: 'No connection. Try again.', retry: 'Try again', loading: 'Loading…',
    open: 'Open in the workshop', opened: 'Yours stays saved.', based: 'Based on «{name}»', like: 'Like', liked: 'Liked', link: 'Share', copied: 'Copied', report: 'Report', reported: 'Reported',
    why: 'Reason', rude: 'Rude or offensive', spam: 'Spam or ad', other: 'Not an airplane', thanks: 'Report sent.', gone: 'That airplane is no longer in the community.', noOpen: "This airplane can't be opened.", goCom: 'See the community',
    back: 'Back to mine', keep: 'Make my version', pubH: 'Publish to the community', pubP: 'Preview', name: 'Airplane name', nick: 'Nickname (optional)', stateQ: 'Status',
    warn: "Anyone can see it, use it and change it. Don't use your real name.", pubGo: 'Publish my airplane', pubBusy: 'Publishing…', pubOk: 'Published', pubWait: 'Sent. It appears after review.', pubKey: 'You can remove it from My planes, in this browser only.', see: 'See it',
    now: 'In the workshop', saved: 'Saved in this browser', saved2: 'Also saved in this browser', pub: 'Published by you', save: 'Save', openIt: 'Open', del: 'Delete', delQ: 'Delete «{name}» from this browser?', unpub: 'Unpublish', unpubQ: "Remove «{name}» for everyone? This can't be undone.", unpubYes: 'Remove',
    hidden: 'Hidden while we review it', waiting: 'Waiting for review', noSaved: 'No saved airplanes', stats: 'Opens: {o} · Likes: {l}',
    close: 'Close', cancel: 'Cancel', ok: 'OK', menu: 'Publish to the community', guest: 'from the community', tName: 'Give it a name of 3 to 40 letters.', tNick: 'The nickname needs 2 to 20 letters, or leave it empty.' },
  es: { taller: 'Taller', com: 'Comunidad', mine: 'Mis aviones', tabs: 'Secciones', sort: 'Orden', sortNew: 'Nuevos', sortTop: 'Más abiertos', filter: 'Filtro', all: 'Todos', gMethod: 'Material', gState: 'Estado',
    print3d: 'Impresión 3D', foamboard: 'Foamboard', balsa: 'Balsa', idea: 'Idea', making: 'En proceso', done: 'Construido', flew: 'Volado', said: '(según su autor)', by: 'de {nick}', anon: 'Anónimo',
    share: 'Publicar', shareMine: 'Publicar mi avión', more: 'Ver más', empty: 'Sé la primera persona en publicar un avión', yours: 'Aquí el tuyo', none: 'Ningún avión con ese filtro.', showAll: 'Ver todos',
    wait: 'Tu avión', theirs: '«{name}» es de la comunidad. Haz tu versión y cámbiale algo antes de publicarla.',
    off: 'No se pudo cargar la comunidad.', offPub: 'Sin conexión. Prueba otra vez.', retry: 'Reintentar', loading: 'Cargando…',
    open: 'Abrir en el taller', opened: 'El tuyo queda guardado.', based: 'Sale de «{name}»', like: 'Me gusta', liked: 'Te gusta', link: 'Compartir', copied: 'Copiado', report: 'Reportar', reported: 'Reportado',
    why: 'Motivo', rude: 'Grosero u ofensivo', spam: 'Publicidad o engaño', other: 'No es un avión', thanks: 'Aviso enviado.', gone: 'Ese avión no está en la comunidad.', noOpen: 'Este avión no se puede abrir.', goCom: 'Ver la comunidad',
    back: 'Volver al mío', keep: 'Hacer mi versión', pubH: 'Publicar en la comunidad', pubP: 'Vista previa', name: 'Nombre del avión', nick: 'Apodo (opcional)', stateQ: 'Estado',
    warn: 'Cualquiera podrá verlo, usarlo y modificarlo. No pongas tu nombre real.', pubGo: 'Publicar mi avión', pubBusy: 'Publicando…', pubOk: 'Publicado', pubWait: 'Enviado. Sale después de la revisión.', pubKey: 'Puedes quitarlo desde Mis aviones, sólo en este navegador.', see: 'Verlo',
    now: 'En el taller', saved: 'Guardados en este navegador', saved2: 'También guardados en este navegador', pub: 'Publicados por ti', save: 'Guardar', openIt: 'Abrir', del: 'Borrar', delQ: '¿Borrar «{name}» de este navegador?', unpub: 'Quitar', unpubQ: '¿Quitar «{name}» para todos? No se puede deshacer.', unpubYes: 'Quitar',
    hidden: 'Oculto mientras lo revisamos', waiting: 'Esperando revisión', noSaved: 'Ningún avión guardado', stats: 'Abierto: {o} · Me gusta: {l}',
    close: 'Cerrar', cancel: 'Cancelar', ok: 'Entendido', menu: 'Publicar en la comunidad', guest: 'de la comunidad', tName: 'Ponle un nombre de 3 a 40 letras.', tNick: 'El apodo lleva de 2 a 20 letras, o déjalo vacío.' },
};
const L = () => ((window.i18n && window.i18n.lang()) === 'es' ? 'es' : 'en');
const t = (k, o) => { const s = TX[L()][k]; return o ? s.replace(/\{(\w+)\}/g, (_, a) => o[a]) : s; };
const STATES = ['idea', 'making', 'done', 'flew'], SI = { idea: 'idea', making: 'martillo', done: 'listo', flew: 'avion' }, METHODS = ['print3d', 'foamboard', 'balsa'], MI = { print3d: 'impresora3d', foamboard: 'foamboard', balsa: 'balsa' };
const cm = (mm, inch) => `${Math.round(mm / 10)} cm${inch ? ` (${Math.round(mm / 25.4)} in)` : ''}`;

const css = `

/* Avanzado en el computador: la barra ya iba llena (y balsa le añade un botón). El sitio sale del logotipo, del idioma y del menú, que pasan a ☰ cuando hace falta */

@media(max-width:820px),(max-height:500px) and (max-width:1000px){
 html:not(.simple) #m-tabs{grid-template-columns:repeat(3,1fr)}html:not(.simple) #m-tabs button{white-space:normal;word-spacing:100vw;line-height:1.15;font-size:12px;padding:2px 1px}}
@media(max-width:380px){html:not(.simple) #m-tabs button{font-size:11px;letter-spacing:-.2px}}

/* con la capa abierta, el menú ☰ queda sólo con lo que vale en cualquier sitio: el inicio, el idioma y Simple | Avanzado */
/* (sus reglas, y las de las pestañas, en look.css) */
/* los avisos no tapan nada: con la capa abierta, la lista termina donde empieza el aviso (toastRoom); en el taller, los de aquí salen sobre el dibujo */
html.sh-on #toasts#toasts{z-index:900;left:auto;right:12px;top:auto;bottom:8px}
@media(max-width:820px){html.sh-on #toasts#toasts{left:10px;right:10px;max-width:none}}
.s-guest.sh-one{flex-wrap:nowrap;align-items:center;padding:6px 8px 6px 16px}.s-guest.sh-one span{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.s-guest.sh-one button{flex:none}
html.sh-on #cm-ask{display:none}
#sh-page{position:fixed;left:0;right:0;bottom:0;top:56px;z-index:846;overflow:auto;overscroll-behavior:contain;background:var(--mat,var(--mat));color:var(--say);font:15px/1.4 system-ui,sans-serif;-webkit-text-size-adjust:100%}#sh-page[hidden]{display:none}
.sh-in{box-sizing:border-box;max-width:1400px;margin:0 auto;padding:0 12px calc(24px + env(safe-area-inset-bottom))}
.hub :is(button:not(.u-ib),select,input){box-sizing:border-box;min-height:44px;border-radius:var(--r0);border:1px solid var(--edge2);background:none;color:var(--say);font:500 15px/1.2 system-ui,"Noto Sans",sans-serif;padding:4px 14px}.hub select{background:var(--mat2)}.hub button{cursor:pointer}.hub button:not(.u-ib):hover{background:var(--mat2)}.hub button>*{pointer-events:none}.hub button.u-ib{--b:44px}.hub button:disabled{opacity:.6;cursor:default}
.hub button.go:not(.u-ib){background:var(--cta);border-color:var(--cta);color:var(--ctaink);font:900 18px/1.1 var(--d)}.hub button.go:not(.u-ib):hover{background:var(--cta2);border-color:var(--cta2)}.hub [aria-pressed=true]:disabled{opacity:1;background:var(--foam);border-color:var(--foam);color:var(--ink)}.hub button.sh-lk:not(.u-ib){display:inline-flex;align-items:center;gap:5px;border:0;background:none;color:var(--say,var(--say));text-align:left;padding:4px 0;font-weight:500}
.sh-bar{position:sticky;top:0;z-index:3;display:flex;gap:8px;align-items:center;padding:8px 0;background:var(--mat,var(--mat))}.sh-bar select{width:auto;min-width:0;flex:0 1 190px;padding:4px 8px;text-overflow:ellipsis}.sh-bar .go{margin-left:auto;flex:none;white-space:nowrap}
.sh-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(136px,1fr));gap:10px}
.hub .sh-card.sh-card{display:flex;flex-direction:column;align-items:stretch;gap:2px;min-width:0;padding:8px 10px 9px;text-align:left;border:0;border-radius:var(--r1);background:var(--mat2);color:var(--say);font:14px/1.3 system-ui,"Noto Sans",sans-serif}.hub button.sh-card.sh-card:hover{background:var(--mat3)}.sh-m{display:flex;align-items:center;gap:6px}.sh-m .ic{color:var(--soft)}.sh-s{color:var(--soft);font-size:13px}
.sh-card>*{flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.sh-card b{font-size:15px}.sh-card .sh-by{color:var(--soft);font-size:13px}.sh-card .sh-ft{display:flex;justify-content:space-between;gap:6px;color:var(--soft);font-size:13px}
.hub .sh-sil{display:flex;align-items:center;justify-content:center;height:104px;color:var(--soft);font-size:30px}.sh-sil>svg:not(.ic){width:100%;height:100%;display:block}.sh-sil svg g{stroke-width:1px}.sh-sil svg path{vector-effect:non-scaling-stroke}
.hub button.sh-card.sh-card.add{align-items:center;justify-content:center;gap:8px;border:2px dashed var(--edge2);min-height:150px;background:none;color:var(--say,var(--say));font-weight:600;font-size:15px}.sh-card.ph{min-height:186px;border-color:var(--linea);animation:shph 1.1s infinite alternate}@keyframes shph{to{opacity:.45}}
.sh-why{scroll-margin-bottom:16px}
.sh-more{display:flex;justify-content:center;padding:16px 0}.sh-say{display:flex;flex-direction:column;align-items:center;gap:12px;padding:26px 8px;text-align:center}.sh-say h2{margin:0;font:900 26px/1.15 var(--d,sans-serif)}.sh-say p{margin:0;color:var(--soft)}.sh-say .sh-card{width:190px}
.hub h3{margin:20px 0 8px;font:900 20px/1.15 var(--d,sans-serif)}.sh-row{display:grid;grid-template-columns:76px minmax(0,1fr);gap:4px 12px;align-items:center;padding:8px 10px;margin-bottom:8px;border-radius:var(--r1);background:var(--mat2)}.sh-row button:not(.u-ib,.go):hover{background:var(--mat3)}.sh-row .sh-sil{height:58px;grid-row:1/3;font-size:24px}.sh-row b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:15.5px}
.sh-row .in{color:var(--soft);font-size:13px}.sh-row .hid{color:var(--warn,var(--warn))}.sh-row .bt{display:flex;flex-wrap:wrap;gap:7px;margin-top:3px}.sh-row :is(button,select):not(.u-ib){padding:4px 13px;width:auto}
@media(min-width:760px){.sh-grid{grid-template-columns:repeat(auto-fill,minmax(168px,1fr))}.sh-row{grid-template-columns:96px minmax(0,1fr) auto}.sh-row .bt{grid-column:3;grid-row:1/3;margin:0;justify-content:flex-end}.sh-in{padding-left:18px;padding-right:18px}}
@media(max-width:480px){.sh-row:not(.pub) .bt button{flex:1 1 auto}.sh-row.pub .bt>*{flex:1 1 auto}.sh-row.pub .bt,.sh-row .bt{grid-column:1/3}.sh-row .sh-sil{grid-row:1/3}}
.sh-dlg{box-sizing:border-box;width:min(560px,calc(100vw - 20px));max-width:none;max-height:calc(100dvh - 20px);overflow:auto;overscroll-behavior:contain;padding:16px 18px 18px;border:1px solid var(--linea);border-radius:16px;background:var(--mat);color:var(--say);font:15px/1.4 system-ui,sans-serif}.sh-dlg::backdrop{background:#050a11b8}.sh-dlg:focus{outline:none}
.sh-dlg .hd{display:flex;gap:10px;align-items:flex-start;margin-right:-8px}.sh-dlg h2{flex:1;min-width:0;margin:9px 0 0;font:900 24px/1.15 var(--d,sans-serif);overflow-wrap:anywhere}.sh-dlg p{margin:4px 0;color:var(--soft)}.sh-dlg .bts{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.sh-dlg .bts>*{flex:1 1 auto}.sh-dlg .wide.wide:not(.u-ib){width:100%;min-height:52px;margin-top:10px;font:900 21px/1.1 var(--d,sans-serif)}
.sh-dlg .big{display:grid;gap:6px;margin:8px 0;padding:10px;border-radius:12px;background:var(--mat2)}.sh-dlg .big .sh-sil{height:min(190px,26dvh)}.sh-dlg .big .sh-sil+.sh-sil{height:min(84px,13dvh)}
.sh-dlg label{display:block;margin-top:10px;font-weight:600}.sh-dlg input[type=text]:not(.u-ib){width:100%;margin-top:4px;background:#0b1521;font-size:16px;font-weight:400;padding:8px 11px}.sh-dlg input[aria-invalid=true]{border-color:var(--bad)}
.sh-dlg .pv{display:flex;justify-content:center;margin:8px 0 2px}.sh-dlg .pv .sh-card{width:180px}.sh-dlg .pv .sh-sil{height:88px}
.sh-dlg fieldset{border:0;margin:10px 0 0;padding:0}.sh-dlg legend{padding:0;font-weight:600}.sh-st{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-top:5px}.sh-st label{position:relative;display:flex;align-items:center;justify-content:center;gap:7px;min-height:46px;margin:0;padding:2px 6px;border-radius:var(--r0);background:var(--mat2);cursor:pointer;font-size:14.5px;font-weight:500;line-height:1.15;text-align:center}.sh-st label:hover{background:var(--mat3)}.sh-st input{position:absolute;opacity:0;min-height:0}.sh-st label:has(:checked){background:var(--foam);color:var(--ink,var(--ink))}.sh-st label:has(:focus-visible){outline:3px solid var(--claro)}
.sh-dlg .sh-w{display:flex;gap:8px;margin-top:12px;color:#ffd9bf}.sh-dlg .sh-w .ic{color:var(--warn);margin-top:1px}.sh-dlg .err{color:#ffd3cd;font-weight:600}.sh-dlg .err:empty{display:none}.sh-dlg .hp{position:absolute;left:-9999px}
@media(min-width:560px){.sh-st{grid-template-columns:repeat(4,1fr)}}
@media(max-width:620px){.sh-dlg{width:100vw;margin:auto 0 0;border-width:1px 0 0;border-radius:18px 18px 0 0;padding:10px 14px calc(14px + env(safe-area-inset-bottom));max-height:calc(100dvh - 12px)}}
@media(max-width:380px){.sh-dlg h2{font-size:18px}}
@media(max-height:760px){.sh-dlg .pv .sh-sil{height:62px}.sh-dlg .pv .sh-card{padding:5px 10px 6px}.sh-dlg label,.sh-dlg fieldset{margin-top:7px}.sh-dlg .sh-w{margin-top:8px}.sh-dlg .sh-st label{margin:0}}
/* 640 px de alto: que «Publicar mi avión» se vea entero sin deslizar */
@media(max-width:620px) and (max-height:680px){#sh-pub{padding-top:4px;padding-bottom:10px}#sh-pub .pv{margin:4px 0 0}#sh-pub .pv .sh-sil{height:46px}#sh-pub label,#sh-pub fieldset{margin-top:4px}#sh-pub .sh-st{margin-top:3px;gap:6px}#sh-pub .sh-st label{margin:0}#sh-pub .sh-w{margin-top:5px;font-size:14px}#sh-pub .wide{min-height:48px;margin-top:4px}}
/* el teléfono tumbado: el dibujo a un lado y lo demás al otro, para no tener que deslizar */
@media(max-height:500px) and (min-width:621px){.sh-dlg:is(#sh-det,#sh-pub){width:min(820px,calc(100vw - 20px));padding:4px 14px 10px}.sh-dlg:is(#sh-det,#sh-pub) h2{font-size:18px}
 #sh-det[open]{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);column-gap:16px;align-content:start}#sh-det>*{grid-column:2}#sh-det>.hd{grid-column:1/3}#sh-det>.big{grid-column:1;grid-row:2/span 7;align-self:start;margin:2px 0}#sh-det .big .sh-sil{height:min(170px,42dvh)}#sh-det .big .sh-sil+.sh-sil{height:min(80px,20dvh)}#sh-det .wide{min-height:48px;margin-top:4px}
 #sh-pub form{display:grid;grid-template-columns:190px minmax(0,1fr) minmax(0,1fr);column-gap:14px}#sh-pub form>*{grid-column:2/4}#sh-pub form>p:first-child{grid-column:1;grid-row:1;margin:0;font-size:14px}#sh-pub form>.pv{grid-column:1;grid-row:2/span 5;align-self:start}#sh-pub form>label{grid-row:1/3;margin-top:0}#sh-pub form>label:nth-of-type(1){grid-column:2}#sh-pub form>label:nth-of-type(2){grid-column:3}#sh-pub .sh-w{margin:6px 0 0;font-size:14px}#sh-pub .wide{min-height:46px;margin-top:6px}}
@media(prefers-reduced-motion:reduce){.sh-card.ph{animation:none}}`;

// ------------------------------------------------------------------ utilidades
const H = document.documentElement, $ = (q, r = document) => r.querySelector(q);
const K = { cur: 'mech3d.plane.current', saved: 'mech3d.plane.saved', guest: 'mech3d.plane.before_link', mine: 'mech3d.plane.shared.mine', did: 'mech3d.plane.shared.did', nick: 'mech3d.plane.shared.nick', now: 'mech3d.plane.shared.now', draw: 'mech3d.plane.shared.draw' };
const get = (k, d = null) => { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v) ?? d; } catch { return d; } };
const put = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); return true; } catch { return false; } };
const M = () => window.plane.simple, obj = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : {}), clone = (o) => JSON.parse(JSON.stringify(o)), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const simple = () => H.classList.contains('simple'), seen = (v) => { if (window.community) window.community.seen('hub', v); }, small = matchMedia('(max-width:820px)');
/* un elemento: los textos entran como nodos de texto, así que nada de lo que llegue de fuera puede ser HTML */
function h(tag, o, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(o || {})) { if (v == null || v === false) continue; if (typeof v === 'function') e.addEventListener(k, v); else if (k === 'value') e.value = v; else e.setAttribute(k, v === true ? '' : v); }
  e.append(...kids.flat().filter((x) => x != null && x !== false)); return e;
}
/* un dibujo de icons.js (fijo, nunca texto de fuera) */
const svg = (n, k) => { const e = document.createElement('template'); e.innerHTML = ic(n, k); return e.content.firstChild; };
/* tx: un texto, o [icono, texto] con wi(); quien lo pulsa recibe siempre el botón, no el dibujo ni el texto de dentro */
const btn = (tx, click, cls = '', o = {}) => { const b = h('button', { type: 'button', class: cls || null, click: click && (() => click({ target: b })), ...o }, tx); return b; };
const wi = (icon, tx, k = 's') => [svg(icon, k), h('span', {}, tx)], say = (b, tx) => { (b.lastElementChild || b).textContent = tx; };
const NOI = { 'data-no-i18n': true, translate: 'no' };
function note(tx, kind = 'ok') { const e = h('div', { class: `toast sh-note ${kind}`, role: 'status', ...NOI }, h('span', {}, tx)); const box = $('#toasts'); if (box) box.append(e); setTimeout(() => e.remove(), 7000); }
const plane = async () => { for (let k = 0; !(window.plane && window.plane.design && (window.plane.simple || H.classList.contains('s-ready'))); k++) { if (k > 1200) throw new Error('sin taller'); await sleep(50); } return window.plane; };
/* los nombres que pone el taller están en español: en inglés se propone (y se enseña) su traducción. Los que escribió alguien no se tocan: «El Halcón de la Abuela» no es «the Halcón of the Abuela» */
const nameOf = (n) => { n = String(n || '').trim(); if (L() !== 'en' || !window.i18n || !window.i18n.both) return n; const E = window.i18n.engine(); if (!E || E.check(n)) return n; const b = window.i18n.both(n); return b.length > n.length ? b.slice(n.length + 1).trim() : n; };

async function call(path, body, { ms = 15000, fresh = false } = {}) {
  const ac = new AbortController(), tm = setTimeout(() => ac.abort(), ms);
  try {
    const r = await fetch('/api/plane/shared' + path, { method: body ? 'POST' : 'GET', headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined, signal: ac.signal, cache: fresh ? 'no-cache' : 'default' });
    if (r.status === 204) return {};
    const j = await r.json().catch(() => null);
    if (!r.ok) throw Object.assign(new Error((j && j.detail) || ''), { status: r.status, code: j && j.code, field: j && j.field, said: !!(j && typeof j.detail === 'string') });
    if (!j) throw new Error('respuesta rara'); return j;
  } finally { clearTimeout(tm); }
}
const ID = /^[a-z2-7]{10}$/, int = (v) => Math.max(0, Math.round(+v || 0));
/* un avión del servidor, con la forma esperada (la lista va hasta un minuto por detrás: tu propio «me gusta» cuenta ya); si el diseño no sirve queda design: null (se ve la tarjeta, no se abre) */
function read(x) {
  if (!x || !ID.test(x.id)) return null; let design = null; try { design = cleanDesign(x.design); delete design.balanceLab; } catch { /* sin silueta */ }
  return { id: x.id, name: String(x.name || '').slice(0, 60), nick: String(x.nick || '').slice(0, 40), state: STATES.includes(x.state) ? x.state : 'idea', method: METHODS.includes(x.method) ? x.method : 'print3d', span: int(x.span), at: /^\d{4}-\d\d-\d\d$/.test(x.at) ? x.at : '', opens: int(x.opens), likes: Math.max(int(x.likes), arr(obj(get(K.did)).like).includes(x.id) ? 1 : 0), from: x.from && ID.test(x.from.id) ? { id: x.from.id, name: String(x.from.name || '').slice(0, 60) } : null, design };
}

// ------------------------------------------------------------------ siluetas: las dibuja este navegador, por tandas cortas y sin pedir perfiles
const foils = new Map(), af = (id) => { const c = nacaCode(id, true) || '2412'; if (!foils.has(c)) foils.set(c, resample(naca4(c))); return foils.get(c); };
const HEX = /^#[0-9a-f]{3,8}$/i;
function silhouettes(design, views) {
  const d = fillDefaults(design), T = catalog.types.find((x) => x.id === (d.assist || {}).type); if (!d.paint && T && T.paint) d.paint = T.paint;
  if (d.paint) d.paint = Object.fromEntries(Object.entries(d.paint).filter(([k, v]) => !/^c\d$/.test(k) || HEX.test(v)));
  const was = useAf(); try { return views.map((view) => silhouetteSvg(d, af, { view })); } finally { if (was) useAf(was); }       // (el taller de detrás sigue con sus perfiles de verdad)
}
let queue = [], working = false;
/* si un diseño ajeno dejara la página colgada al dibujarlo, al recargar no se vuelve a dibujar */
const arr = (v) => (Array.isArray(v) ? v : []), bad = new Set(arr(get(K.did, {}).bad));
{ const x = get(K.draw); if (x) { bad.add(x); put(K.did, { ...obj(get(K.did)), bad: [...bad].slice(-50) }); put(K.draw, null); } }
function sil(design, view = 'top', id = '') { const e = h('span', { class: 'sh-sil', 'aria-hidden': 'true' }, svg('avion', 'l')); if (design && !bad.has(id)) { queue.push({ e, design, view, id }); work(); } return e; }
function work() {
  if (working || !queue.length) return; working = true;
  setTimeout(() => {
    const t0 = performance.now(); working = false;
    while (queue.length && performance.now() - t0 < 40) {
      const q = queue.shift(); if (q.id) put(K.draw, q.id);
      try { const b = document.createElement('template'); [b.innerHTML] = silhouettes(q.design, [q.view]); q.e.replaceChildren(b.content); } catch (err) { console.warn('silueta', q.id, err.message); }
      if (q.id) put(K.draw, null);
    }
    work();
  }, 16);
}

// ------------------------------------------------------------------ la tarjeta (la misma en la lista, al publicar y en la página vacía)
function card(it, o = {}) {
  const e = h(o.click ? 'button' : 'div', { class: 'sh-card', type: o.click ? 'button' : null, click: o.click || null, 'data-id': it.id || null }, o.sil || sil(it.design, 'top', it.id), h('b', { dir: 'auto' }, it.name), h('span', { class: 'sh-by', dir: 'auto' }, it.nick ? t('by', { nick: it.nick }) : t('anon')), h('span', { class: 'sh-s sh-m' }, svg(SI[it.state], 's'), h('span', {}, t(it.state))),
    h('span', { class: 'sh-ft' }, h('span', { class: 'sh-m', title: t(it.method) }, svg(MI[it.method], 's'), cm(it.span)), o.plain ? null : h('span', { class: 'sh-m', title: t('like') }, svg('gusta', 's'), String(it.likes))));
  return e;
}
function travel(d) { d = clone(window.tengo ? window.tengo.limpio(d) : d); delete d.balanceLab; if (!(d.build && d.build.method)) d.build = { ...(d.build || {}), method: 'print3d' }; return d; }
const local = (d, name) => ({ id: '', name: name || nameOf(d.name) || 'RC', nick: '', state: 'idea', method: METHODS.includes((d.build || {}).method) ? d.build.method : 'print3d', span: int((d.wing || {}).span), likes: 0, design: d });

// ------------------------------------------------------------------ pestañas y capa
let tab = '', arriving = null, moving = Promise.resolve(), spin = null;
const nav = h('nav', { id: 'sh-tabs', ...NOI }), page = h('section', { id: 'sh-page', class: 'hub', hidden: true, tabindex: '-1', ...NOI });
const BEHIND = ['#view', '#simple', '#left', '#right', '#foot', '#m-tabs'];
function tabs() {
  const had = nav.contains(document.activeElement);
  nav.setAttribute('aria-label', t('tabs'));
  nav.replaceChildren(...[['', 'taller'], ['com', 'com'], ['mine', 'mine']].map(([k, n]) => h('button', { type: 'button', 'data-tab': k || 'taller', 'aria-current': tab === k ? 'page' : null, click: () => (k ? open(k) : close()) }, k ? svg(k === 'com' ? 'personas' : 'piezas') : null, h('span', {}, t(n)))));
  if (had) $('[aria-current]', nav).focus({ preventScroll: true });
}
/* las pestañas: junto al logotipo; en pantalla pequeña, dentro del menú del avión, y con la capa abierta en la barra (es la vuelta al taller) */
const tight = matchMedia('(max-width:1000px)');
function place() { const inMenu = tight.matches && !tab, at = $(inMenu ? '#m-mas' : tight.matches ? '#bar .menu' : '#bar .logo'); if (!at) return; if (inMenu) { if (at.firstChild !== nav) at.prepend(nav); } else if (at.nextElementSibling !== nav) at.after(nav); }
/* mientras hay un aviso, la lista acaba justo encima de él */
function toastRoom() { const n = $('#toasts'), b = n && tab ? n.offsetHeight : 0; page.style.borderBottom = b ? `${b + 16}px solid var(--mat)` : ''; }
function edge() { const b = $('#bar'); if (b) page.style.top = `${Math.round(b.getBoundingClientRect().bottom)}px`; }
/* lo que manda es el historial: {sh: pestaña} y, con una ficha abierta, {sh, d: id}. «Atrás» cierra primero la ficha y luego la capa.
   root: se llegó aquí directamente (desde el inicio o con un enlace). «Atrás» vuelve a esa página, y al cerrar la capa uno se queda en el taller. */
function sync() {
  const s = history.state || {}; if (!s.d && det && det.open) det.close(); if (s.d && !(det && det.open)) history.replaceState({ sh: s.sh, root: s.root }, '');
  if (s.sh && s.sh !== tab) { if (!leaving) show(s.sh); } else if (!s.sh && tab) hide();
}
const unwind = (ok) => (moving = moving.then(async () => { for (let k = 0; k < 3 && !ok(history.state || {}); k++) { if (history.state.root && !history.state.d) { history.replaceState(null, ''); sync(); return; } const p = new Promise((r) => { addEventListener('popstate', r, { once: true }); setTimeout(r, 900); }); history.back(); await p; } }));
async function open(k, root = false) { await plane(); await moving; if (tab === k) return; const s = history.state || {}; if (s.sh || root) history.replaceState({ sh: k, root: root || s.root }, ''); else history.pushState({ sh: k }, ''); show(k); }
/* salir de la capa entera: al pasar por {sh} de camino, sync() no debe volver a abrirla (llegando desde el inicio se quedaba encima del avión recién abierto) */
let leaving = 0; const leave = async () => { leaving++; try { await unwind((s) => !s.sh); } finally { leaving--; } };
async function close() { if (!tab) return; hide(); await leave(); }
function show(k) {
  const first = !tab; tab = k; H.classList.add('sh-on'); page.hidden = false; tabs(); place(); edge(); toastRoom(); page.setAttribute('aria-label', t(k)); page.scrollTop = 0;
  for (const q of BEHIND) { const e = $(q); if (e) e.inert = true; }
  const v = window.plane._view; if (first && v) { spin = v.propSpin; v.setPropSpin(false); }
  seen(k === 'com' ? 'see' : 'mine'); if (k === 'com') community(); else mine();
}
function hide() {
  tab = ''; H.classList.remove('sh-on'); page.hidden = true; page.replaceChildren(); queue = []; tabs(); place(); if (det && det.open) det.close();
  for (const q of BEHIND) { const e = $(q); if (e) e.inert = false; }
  if (spin != null) { window.plane._view.setPropSpin(spin); spin = null; }
  const go = arriving; arriving = null; if (go) go();
}

// ------------------------------------------------------------------ Comunidad
const F = { sort: 'new', method: '', state: '' }, R = { items: [], page: 0, more: false, n: 0, bad: false, busy: false, stale: false, until: 0, at: 0 };
/* publicaste, cambiaste o quitaste algo: durante un rato no vale la lista que guardó el navegador (dura 30 s), tampoco la de otro filtro */
const changed = () => { R.stale = true; R.until = Date.now() + 4e4; };
const pick = (label, value, opts, on) => h('select', { 'aria-label': label, change: (e) => on(e.target.value) }, opts.map((o) => (Array.isArray(o[1]) ? h('optgroup', { label: o[0] }, o[1].map(([v, x]) => h('option', { value: v, selected: v === value }, x))) : h('option', { value: o[0], selected: o[0] === value }, o[1]))));
const methods = () => METHODS.filter((m) => m !== 'balsa' || $('[data-fab=balsa]') || R.items.some((x) => x.method === m));
function community() {
  const M = methods().map((m) => ['m:' + m, t(m)]), S = STATES.map((s) => ['s:' + s, t(s)]), set = (o) => { Object.assign(F, o); load(); community.bar(); };
  const bar = h('div', { class: 'sh-bar' }), grid = h('div', { class: 'sh-list' });
  community.bar = () => bar.replaceChildren(pick(t('sort'), F.sort, [['new', t('sortNew')], ['top', t('sortTop')]], (v) => set({ sort: v })),
    ...(small.matches ? [pick(t('filter'), F.method ? 'm:' + F.method : F.state ? 's:' + F.state : '', [['', t('all')], [t('gMethod'), M], [t('gState'), S]], (v) => set({ method: v[0] === 'm' ? v.slice(2) : '', state: v[0] === 's' ? v.slice(2) : '' }))]
      : [pick(t('gMethod'), F.method && 'm:' + F.method, [['', t('gMethod')], ...M], (v) => set({ method: v.slice(2) })), pick(t('gState'), F.state && 's:' + F.state, [['', t('gState')], ...S], (v) => set({ state: v.slice(2) }))]),
    btn(wi('nuevo', t('share')), () => publish(), 'go'));
  community.list = () => list(grid); community.bar(); page.replaceChildren(h('div', { class: 'sh-in' }, bar, grid));
  if (R.items.length && !R.stale && Date.now() - R.at < 6e4) community.list(); else load();
}
async function load(next = false) {
  const n = ++R.n, pg = next ? R.page + 1 : 0, q = new URLSearchParams({ sort: F.sort, page: pg }); if (F.method) q.set('method', F.method); if (F.state) q.set('state', F.state);
  R.busy = true; R.bad = false; if (!next) { R.items = []; R.more = false; } paintList();
  try {
    const j = await call(`?${q}`, null, { fresh: R.stale || Date.now() < R.until }); if (n !== R.n) return;
    const have = new Set(R.items.map((x) => x.id)); R.items.push(...(Array.isArray(j.items) ? j.items : []).map(read).filter((x) => x && !have.has(x.id))); R.page = pg; R.more = !!j.more; R.stale = false; R.at = Date.now();
  } catch (e) { if (n !== R.n) return; console.warn('comunidad', e.message); R.bad = true; }
  R.busy = false; paintList();
}
const paintList = () => { if (tab === 'com' && community.list) community.list(); };
function list(box) {
  const filtered = F.method || F.state, G = () => h('div', { class: 'sh-grid' }), kids = [], top = page.scrollTop, had = document.activeElement && box.contains(document.activeElement) ? document.activeElement.dataset.id || 'more' : '';
  if (R.items.length) { const g = G(); g.append(...R.items.map((it) => card(it, { click: () => detail(it) }))); if (!R.more && !R.busy && !filtered && R.items.length < 6) g.append(btn(wi('nuevo', t('yours'), ''), () => publish(), 'sh-card add')); kids.push(g); }
  else if (R.busy) { const g = G(); g.setAttribute('role', 'status'); g.setAttribute('aria-label', t('loading')); for (let k = 0; k < 6; k++) g.append(h('div', { class: 'sh-card ph' })); kids.push(g); }
  if (R.bad) kids.push(h('div', { class: 'sh-say', role: 'alert' }, h('p', {}, t('off')), btn(t('retry'), () => load(R.items.length > 0), 'go')));
  else if (!R.items.length && !R.busy) {
    if (filtered) kids.push(h('div', { class: 'sh-say' }, h('p', {}, t('none')), btn(t('showAll'), () => { F.method = F.state = ''; community.bar(); load(); }, 'go')));
    else { const d = travel(window.plane.design()); kids.push(h('div', { class: 'sh-say' }, h('h2', {}, t('empty')), card(local(d), { plain: true }), btn(t('shareMine'), () => publish(), 'go'))); }
  } else if (R.more || (R.busy && R.items.length)) kids.push(h('div', { class: 'sh-more' }, btn(R.busy ? t('loading') : t('more'), () => load(true), '', { disabled: R.busy, 'data-id': 'more' })));
  box.replaceChildren(...kids); page.scrollTop = top; if (had) { const e = box.querySelector(`[data-id="${had}"]`); if (e) e.focus({ preventScroll: true }); }
}

// ------------------------------------------------------------------ ventanas
let det = null;
function dialog(id, title, ...kids) {
  const old = document.getElementById(id); if (old) old.remove();
  const d = h('dialog', { id, class: 'hub sh-dlg', tabindex: '-1', 'aria-labelledby': id + '-h', ...NOI }, h('div', { class: 'hd' }, h('h2', { id: id + '-h', dir: 'auto' }, title), btn(svg('cerrar'), () => d.close(), 'x u-ib', { 'aria-label': t('close'), 'data-tn': t('close'), 'data-key': 'Esc' })), ...kids);
  d.addEventListener('click', (e) => { if (e.target === d && !d.dataset.keep) d.close(); }); d.addEventListener('close', () => d.remove()); document.body.append(d); return d;
}
/* pregunta corta: true si dicen que sí */
const sure = (text, yes, no = t('cancel')) => new Promise((ok) => { let v = false; const d = dialog('sh-ask', text, h('div', { class: 'bts' }, no ? btn(no, () => d.close()) : null, btn(yes, () => { v = true; d.close(); }, 'go'))); d.addEventListener('close', () => ok(v)); d.showModal(); d.focus(); });
const copyLink = (it, b) => compartir({ by: b.closest('button') || b, u: `${location.origin}/p/${it.id}`, name: nameOf(it.name), ok: () => { if (window.community) window.community.seen('share'); } });
async function detail(it) {
  await moving; const own = !!obj(get(K.mine))[it.id], did = obj(get(K.did)), has = (k) => (did[k] || []).includes(it.id), mark = (k) => { const m = obj(get(K.did)); m[k] = [...(m[k] || []).filter((x) => x !== it.id), it.id].slice(-500); put(K.did, m); };
  const like = btn('', async () => { if (has2()) return; mark('like'); it.likes++; face(); seen('like'); try { await call(`/${it.id}/like`, {}); } catch { /* se queda marcado aquí */ } paintList(); }), has2 = () => arr(obj(get(K.did)).like).includes(it.id);
  const face = () => { const on = has2(); like.replaceChildren(...wi('gusta', `${t(on ? 'liked' : 'like')} · ${it.likes}`)); like.setAttribute('aria-pressed', String(on)); like.disabled = on; }; face();
  const why = h('div', { class: 'sh-why', hidden: true }, h('h3', {}, t('why')), h('div', { class: 'bts' }, ['rude', 'spam', 'other'].map((k) => btn(t(k), async () => {
    why.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    try { await call(`/${it.id}/report`, { why: k }); mark('report'); seen('report'); why.replaceChildren(h('p', { role: 'status' }, t('thanks'))); say(rep, t('reported')); rep.disabled = true; } catch (e) { if (e.status === 404) return lost(it.id); why.querySelectorAll('button').forEach((b) => { b.disabled = false; }); err.textContent = e.said ? e.message : t('offPub'); }
  })))), err = h('p', { class: 'err', role: 'alert' });
  const rep = btn(wi('avisar', has('report') ? t('reported') : t('report')), () => { why.hidden = !why.hidden; if (!why.hidden) { why.scrollIntoView({ block: 'nearest' }); $('button', why).focus({ preventScroll: true }); } }, '', { disabled: has('report') });
  const day = it.at ? new Date(it.at + 'T12:00:00Z').toLocaleDateString(L(), { dateStyle: 'medium', timeZone: 'UTC' }) : '';
  const d = dialog('sh-det', it.name, h('p', { dir: 'auto' }, `${it.nick ? t('by', { nick: it.nick }) : t('anon')} · ${t(it.state)}${it.state === 'flew' ? ' ' + t('said') : ''}`),
    h('div', { class: 'big' }, sil(it.design, 'top', it.id), sil(it.design, 'side', it.id)), h('p', {}, `${t(it.method)} · ${cm(it.span, L() === 'en')}${day ? ' · ' + day : ''}`),
    it.from ? btn([h('span', {}, t('based', { name: it.from.name })), svg('derecha', 's')], async (e) => { e.target.disabled = true; try { const o = R.items.find((x) => x.id === it.from.id) || await one(it.from.id); d.close(); await sleep(0); detail(o); } catch (x) { e.target.disabled = false; err.textContent = x.status === 404 ? t('gone') : t('offPub'); } }, 'sh-lk') : null,
    btn(t('open'), async (e) => { e.target.disabled = true; if (!(await use(it))) e.target.disabled = false; }, 'go wide', { disabled: !it.design, 'data-tip': it.design && get(K.cur) ? t('opened') : null }), it.design ? null : h('p', { class: 'err' }, t('noOpen')),
    h('div', { class: 'bts' }, own ? null : like, btn(wi('compartir', t('link')), (e) => copyLink(it, e.target)), own ? null : rep), why, err);
  det = d; d.addEventListener('close', () => { if (det === d) det = null; if ((history.state || {}).d === it.id) unwind((s) => !s.d); });
  if (tab) history.pushState({ sh: tab, d: it.id }, ''); d.showModal(); d.focus();
}
const one = async (id, ms) => { const x = read(await call(`/${id}`, null, { ms })); if (!x) throw Object.assign(new Error('gone'), { status: 404 }); return x; };
function lost(id) { R.items = R.items.filter((x) => x.id !== id); if (det) det.close(); paintList(); note(t('gone'), 'warn'); }

// ------------------------------------------------------------------ abrir un avión de la comunidad sin perder el que había
const mark = (d) => M().mark(d), isSaved = (m) => !!M().isSaved(m), savedAll = () => M().savedAll();
/* ¿lo que hay en el taller se puede soltar? Sí, si es un avión de la comunidad sin tocar o si ya está igual en «Mis aviones» */
const loose = () => { const now = get(K.now), m = mark(window.plane.design()); return !!(now && now.h === m) || isSaved(m); };
/* el avión de otra persona, tal como lo publicó: no se vuelve a publicar sin hacerlo tuyo */
const theirs = () => { const now = get(K.now); return !!(now && now.name && !now.own && ours(now) && (now.h == null || now.h === mark(window.plane.design()))) && now; };
/* «Hacer mi versión»: el tuyo queda en «Mis aviones» y éste ya es tuyo */
function keepIt() { const now = get(K.now); if (!M().keepMine()) return false; if (now) put(K.now, { ...now, h: '' }); panel(); return true; }
function goBack() { if (M().back()) close(); }
function makeRoom() {
  if (get(K.cur) == null) return true;                                   // nunca tocó nada: es el avión de muestra
  if (loose()) { const now = get(K.now); if (!simple() || (now && now.h === mark(window.plane.design()) && !get(K.guest))) put(K.cur, null); return true; }       // fromLink() guarda lo que encuentre aquí: lo que no hace falta guardar, se quita
  return !get(K.guest) || M().keep(window.plane.design(), M().stageOf());              // un avión de otra persona con cambios tuyos: fromLink() ya tiene ocupado el sitio del «mío»
}
/* con el nombre que le pone el taller (en español) valen los archivos ya hechos de /r/; si alguien lo publicó traducido, aquí vuelve al original */
const ownName = (d, name) => { try { const g = window.plane.gallery.model(d.assist.type, +d.wing.span).name; return nameOf(g) === name ? g : name; } catch { return name; } };
async function hashFor(it) { const d = clone(it.design); d.name = ownName(d, it.name); if (d.assist && d.assist.type) d.assist.origin = it.id; return `#p=${await encode(d)}`; }
function opened(it) {
  put(K.now, { id: it.id, name: it.name, nick: it.nick, own: !!obj(get(K.mine))[it.id] }); seen('open'); call(`/${it.id}/open`, {}).catch(() => {});
  (async () => { const P = await plane(); await sleep(700); for (let k = 0; k < 300 && !(P.ready() && !/^#p=/.test(location.hash)); k++) await sleep(100); await sleep(500); const now = get(K.now); if (now && now.h == null && now.id === it.id && ours(now)) { put(K.now, { ...now, h: mark(P.design()) }); } })();
}
async function use(it) {
  const hash = await hashFor(it); if (!makeRoom()) { M().noRoom(); return false; }
  const go = arriving; arriving = null; hide(); await leave();
  history.replaceState(null, '', location.pathname + location.search + hash); opened(it);
  if (go) go(); else dispatchEvent(new HashChangeEvent('hashchange'));
  return true;
}
const ours = (now) => { const d = window.plane.live ? window.plane.live() : window.plane.design(), a = d.assist || {}; return a.type ? a.origin === now.id : nameOf(d.name) === nameOf(now.name); };
/* la franja «avión de otra persona» de simple.js; vacía si no vino de la comunidad */
export function strip() {
  const now = get(K.now); if (!now || !now.name || !window.plane || !ours(now)) return ''; const who = h('span', { dir: 'auto' }, h('b', {}, now.name), ` ${now.nick ? t('by', { nick: now.nick }) : t('guest')}`);
  if (!get(K.guest)) return theirs() ? h('div', { class: 's-guest sh-one', ...NOI }, who, btn(t('com'), null, '', { 'data-s': 'com' })).outerHTML : '';       // llegó por un enlace y no tenía avión: no hay «mío» al que volver
  const e = h('div', { class: 's-guest', ...NOI }, who, btn(t('back'), null, '', { 'data-s': 'mine' }), btn(t('keep'), null, '', { 'data-s': 'keep' }));
  return e.outerHTML;                                                     // (outerHTML escapa los textos)
}

/* ¿este nombre lo escribió alguien? Entonces el panel Simple no lo traduce */
export const raw = (n) => { const E = L() === 'en' && window.i18n && window.i18n.engine(); return E && n && E.check(String(n)) ? ' translate="no"' : ''; };

// ------------------------------------------------------------------ publicar
export async function publish(design) {
  const P = await plane(), of = design ? null : theirs();
  if (of) { if (!(await sure(t('theirs', { name: of.name }), t('keep'), t('close'))) || !keepIt()) return; return close(); }
  const d = travel(design || P.design()), nick0 = String(get(K.nick) || ''); seen('form');
  const it = { ...local(d), nick: nick0 }; it.name = nameOf(d.name).slice(0, 40); let busy = false, face = sil(d);
  const pv = h('div', { class: 'pv' }), draw = () => pv.replaceChildren(card({ ...it, name: it.name.trim() || '…', nick: it.nick.trim() }, { plain: true, sil: face })); draw();
  const name = h('input', { type: 'text', name: 'plane', maxlength: 40, required: true, autocomplete: 'off', value: it.name, input: () => { it.name = name.value; name.removeAttribute('aria-invalid'); err.textContent = ''; draw(); } });
  const nick = h('input', { type: 'text', name: 'nick', maxlength: 20, autocomplete: 'off', value: nick0, input: () => { it.nick = nick.value; nick.removeAttribute('aria-invalid'); err.textContent = ''; draw(); } });
  const err = h('p', { class: 'err', role: 'alert' }), go = h('button', { type: 'submit', class: 'go wide' }, t('pubGo')), trap = h('input', { class: 'hp', type: 'text', name: 'site', tabindex: '-1', autocomplete: 'off', 'aria-hidden': 'true' });
  const fail = (e, x) => { err.textContent = x; if (e) e.closest('label').append(err); else go.before(err); if (e) { e.setAttribute('aria-invalid', 'true'); e.focus(); } else err.scrollIntoView({ block: 'nearest' }); };
  const f = h('form', { novalidate: true, submit: async (e) => {
    e.preventDefault(); if (busy) return; const n = name.value.trim(), k = nick.value.trim();
    if (n.length < 3) return fail(name, t('tName')); if (k.length === 1) return fail(nick, t('tNick'));
    busy = true; err.textContent = ''; go.disabled = true; go.textContent = t('pubBusy');
    try {
      const j = await call('', { name: n, nick: k, state: it.state, design: { ...cleanDesign(d), name: n }, site: trap.value }), r = read(j.item) || { ...it, id: j.id, name: n, nick: k };
      put(K.nick, k || null); const M = obj(get(K.mine)); M[j.id] = { key: j.key, t: Date.now(), name: r.name, state: r.state, method: r.method, span: r.span, design: r.design || d }; const kept = put(K.mine, M); changed(); seen('pub'); done(j, r, kept);
    } catch (x) { console.warn('publicar', x.message); fail(x.field === 'nick' ? nick : x.field === 'name' ? name : null, x.said ? x.message : t('offPub')); go.disabled = false; go.textContent = t('pubGo'); } finally { busy = false; }
  } }, h('p', {}, t('pubP')), pv, h('label', {}, t('name'), name), h('label', {}, t('nick'), nick), trap,
  h('fieldset', {}, h('legend', {}, t('stateQ')), h('div', { class: 'sh-st' }, STATES.map((s) => h('label', {}, h('input', { type: 'radio', name: 'state', value: s, checked: s === it.state, change: () => { it.state = s; draw(); } }), svg(SI[s], 's'), h('span', {}, t(s)))))), h('p', { class: 'sh-w' }, svg('aviso', 's'), h('span', {}, t('warn'))), err, go);
  const dlg = dialog('sh-pub', t('pubH'), f); dlg.dataset.keep = '1'; dlg.addEventListener('cancel', (e) => { if (busy) e.preventDefault(); });
  function done(j, r, kept) {
    const wait = j.status === 'waiting'; $('h2', dlg).textContent = wait ? t('pubWait') : t('pubOk'); face = sil(r.design || d);
    f.replaceWith(h('div', {}, h('div', { class: 'pv' }, card(r, { plain: true, sil: face })), kept ? h('p', { style: 'text-align:center' }, t('pubKey')) : null, h('div', { class: 'bts' }, wait ? btn(t('close'), () => dlg.close(), 'go') : [btn(wi('compartir', t('link')), (e) => copyLink(r, e.target)), btn(t('see'), async () => { dlg.close(); if (tab === 'com') load(); else await open('com'); detail(r); }, 'go')])));
    if (tab) (tab === 'com' ? load : mine)();
  }
  dlg.showModal(); if (matchMedia('(hover:hover)').matches) name.select(); else dlg.focus();
}

// ------------------------------------------------------------------ Mis aviones
function openSaved(n) { const r = M().openSaved(n); if (r === 'ok') close(); else if (!r) mine(); }        // (lo que había en el taller queda guardado, y éste se abre en su paso)
function row(d, name, info, buttons, cls = '') { return h('div', { class: `sh-row ${cls}` }, sil(d), h('b', { dir: 'auto' }, name), h('span', { class: 'in' }, info), h('div', { class: 'bt' }, buttons)); }
const facts = (d) => { const x = local(d); return `${t(x.method)} · ${cm(x.span)}`; };
const valid = (d) => { try { return cleanDesign(d, { file: true }); } catch { return null; } };
function mine() {
  const P = window.plane, now = travel(P.design()), all = savedAll(), names = Object.keys(all).filter((n) => all[n] && all[n].design).sort((a, b) => (all[b].t || 0) - (all[a].t || 0)), pub = h('div'), top = page.scrollTop, of = theirs(), g = get(K.guest), kept = isSaved(mark(P.design())), same = !of && kept ? names.find((n) => mark(all[n].design) === mark(P.design())) : '', rest = names.filter((n) => n !== same);      // el que está abierto y ya guardado sale una sola vez, arriba: así el inicio y esta página cuentan los mismos
  const drop = (n) => btn(svg('borrar'), async () => { if (!(await sure(t('delQ', { name: nameOf(n) }), t('del')))) return; const A = savedAll(); delete A[n]; put(K.saved, A); M().menuList(); mine(); }, 'u-ib', { 'aria-label': `${t('del')}: ${nameOf(n)}`, 'data-tn': t('del') });
  page.replaceChildren(h('div', { class: 'sh-in' }, h('h3', {}, t('now')), of ? row(now, of.name, `${of.nick ? t('by', { nick: of.nick }) : t('guest')} · ${facts(now)}`, [btn(t('keep'), () => { if (keepIt()) close(); }, g ? '' : 'go')])
    : row(now, nameOf(now.name) || 'RC', facts(now), same ? [btn(t('openIt'), () => close(), 'go'), btn(wi('enviar', t('share')), () => publish()), drop(same)] : [kept ? null : btn(wi('guardar', t('save')), () => { if (M().keep(P.design(), M().stageOf())) mine(); else M().noRoom(); }), btn(wi('enviar', t('share')), () => publish(), 'go')]),
    g ? [h('h3', {}, t('wait')), row(valid(g), nameOf(g.name) || 'RC', facts(travel(valid(g) || {})), [btn(t('back'), goBack, 'go')])] : null,
    same && !rest.length ? null : h('h3', {}, t(same ? 'saved2' : 'saved')), rest.length ? rest.map((n) => { const d = valid(all[n].design); return row(d, nameOf(n), d ? facts(travel(d)) : '', [d && btn(wi('abrir', t('openIt')), () => openSaved(n), '', { 'aria-label': `${t('openIt')}: ${nameOf(n)}` }), d && btn(wi('enviar', t('share')), () => publish(d), '', { 'aria-label': `${t('share')}: ${nameOf(n)}` }), drop(n)]); }) : same ? null : h('p', { class: 'in' }, t('noSaved')), pub));
  page.scrollTop = top; published(pub);
}
async function published(box) {
  const M = obj(get(K.mine)), ids = Object.keys(M).filter((i) => ID.test(i) && M[i]).sort((a, b) => (M[b].t || 0) - (M[a].t || 0)); if (!ids.length) return;
  let S = published.last || {}, off = false;
  const paint = () => box.replaceChildren(h('h3', {}, t('pub')), ...(off ? [h('div', { class: 'sh-say', role: 'alert' }, h('p', {}, t('off')), btn(t('retry'), () => published(box)))] : []), ...ids.map((id) => {
    const m = M[id], s = S[id] || {}, st = STATES.includes(s.state) ? s.state : m.state || 'idea', it = { id, name: m.name || 'RC' }, gone = s.status === 'gone';
    const info = gone ? t('gone') : s.status === 'hidden' ? t('hidden') : s.status === 'waiting' ? t('waiting') : s.status ? t('stats', { o: int(s.opens), l: int(s.likes) }) : '…';
    const forget = () => { const A = obj(get(K.mine)); delete A[id]; put(K.mine, A); mine(); }, sel = pick(t('stateQ'), st, STATES.map((x) => [x, t(x)]), async (v) => {
      sel.disabled = true; try { await call(`/${id}/state`, { key: m.key, state: v }); const A = obj(get(K.mine)); if (A[id]) { A[id].state = v; put(K.mine, A); } m.state = v; if (S[id]) S[id].state = v; changed(); } catch (e) { sel.value = st; note(e.said ? e.message : t('offPub'), 'err'); } sel.disabled = false; });
    const r = row(valid(m.design), it.name, info, gone ? [btn(t('ok'), forget)] : [sel, s.status === 'live' ? btn(wi('compartir', t('link')), (e) => copyLink(it, e.target)) : null, btn(t('unpub'), async (e) => {
      if (!(await sure(t('unpubQ', { name: it.name }), t('unpubYes')))) return; e.target.disabled = true;
      try { await call(`/${id}/delete`, { key: m.key }); } catch (x) { if (x.status !== 404) { e.target.disabled = false; return note(x.said ? x.message : t('offPub'), 'err'); } }
      changed(); forget(); })], 'pub'); if (['hidden', 'waiting', 'gone'].includes(s.status)) $('.in', r).classList.add('hid'); return r;
  }));
  paint();
  try { const out = {}; for (let k = 0; k < ids.length; k += 20) { const j = await call('/mine', { items: ids.slice(k, k + 20).map((id) => ({ id, key: M[id].key })) }); for (const x of j.items || []) out[x.id] = x; } S = published.last = out; } catch (e) { console.warn('mis publicados', e.message); off = true; }
  if (box.isConnected) paint();
}

// ------------------------------------------------------------------ llegar con /#a=<id>, /#community o /#mine
const WAY = /^#(a=|community$|mine$)/, clear = () => history.replaceState(null, '', location.pathname + location.search);
/* simple.js la llama antes de mirar si hay un enlace, para que la bienvenida no salga encima. Termina con «#p=…» puesto, o cuando la persona vuelve al taller. */
export async function arrive(late = false) {
  await plane(); const hash = location.hash, m = /^#a=([a-z2-7]{10})$/.exec(hash); clear();
  if (/^#a=/.test(hash)) {
    try { if (!m) throw Object.assign(new Error('gone'), { status: 404 }); const it = await one(m[1], 6000); if (!it.design) throw new Error('diseño'); if (late) { await use(it); return false; } if (!makeRoom()) throw new Error('sin sitio'); history.replaceState(null, '', location.pathname + location.search + await hashFor(it)); opened(it); return false; }
    catch (e) { console.warn('comunidad', e.message); if (!(await sure(e.status === 404 ? t('gone') : t('off'), t('goCom'), t('close')))) return false; }
  }
  const back = late ? null : new Promise((ok) => { arriving = ok; }); await open(hash === '#mine' ? 'mine' : 'com', true); await back; return false;
}

// ------------------------------------------------------------------ arranque
function menu() {                                                        // «Publicar en la comunidad», arriba del todo en el menú ☰
  const box = $('#m-mas'), old = $('#sh-menu'); if (old) old.remove(); if (!box) return;
  const add = (b) => (nav.parentElement === box ? nav.after(b) : box.prepend(b));      // (detrás de las pestañas, si están aquí)
  add(btn(t('menu'), () => { document.querySelectorAll('.menu.open').forEach((m) => m.classList.remove('open')); publish(); }, 'u-mi', { id: 'sh-menu', ...NOI })); $('#sh-menu').replaceChildren(svg('enviar'), h('span', {}, t('menu')));
  const mt = $('#m-tabs'), o = $('#m-tabs [data-sh]'); if (o) o.remove(); if (mt) mt.append(btn(t('com'), () => open('com'), '', { 'data-sh': 'com', ...NOI }));
}
/* el panel Simple se vuelve a pintar: al arrancar lo hizo antes de que este archivo llegara, y la franja lleva sus textos dentro */
const panel = () => { const S = window.plane.simple; if (S && S.act && simple()) S.act('how', S.state().how); };
function repaint() { tabs(); menu(); panel(); if (tab) { page.setAttribute('aria-label', t(tab)); if (tab === 'com') community(); else mine(); } }
if (window.M3D_SHARED && $('#bar')) {
  document.head.append(h('style', {}, css)); document.body.append(page); tabs(); place(); tight.addEventListener('change', place); small.addEventListener('change', () => { if (tab === 'com') community.bar(); });
  new ResizeObserver(edge).observe($('#bar')); if ($('#toasts')) new ResizeObserver(toastRoom).observe($('#toasts')); addEventListener('popstate', sync);
  addEventListener('hashchange', () => { if (H.classList.contains('s-ready') && !arriving && WAY.test(location.hash)) arrive(true).catch((e) => console.warn('comunidad', e)); });
  document.addEventListener('click', (e) => {
    const c = e.target.closest && e.target.closest('#ui-sw [data-ui],.s-guest [data-s]'); if (!c) return; const s = c.dataset.s;
    if (!s) { if (tab) close(); return; }
    if (s === 'keep') keepIt(); else if (s === 'com') open('com'); else return;       // («mine» es de simple.js)
    e.stopPropagation(); e.preventDefault();
  }, true);
  /* las teclas del taller (cortar, deshacer, borrar…) no se enteran de lo que se escribe aquí */
  addEventListener('keydown', (e) => { const w = $('dialog.hub[open]'); if (!tab && !w) return; e.stopImmediatePropagation(); if (e.key === 'Escape' && !w && !$('dialog[open]')) close(); }, true);
  let was = L(); const lang = () => { if (was !== L()) { was = L(); repaint(); } }; addEventListener('mech3d-lang', lang); new MutationObserver(lang).observe(H, { attributes: true, attributeFilter: ['lang'] });
  plane().then(async () => {
    for (let k = 0; !$('#m-tabs') && k < 200; k++) await sleep(50); menu(); setTimeout(menu, 1500); if (window.i18n) await window.i18n.ready; if (get(K.now) || window.plane.design().name) panel();
    if ((history.state || {}).sh) { if (WAY.test(location.hash)) history.replaceState(null, '', location.href); else { history.replaceState({ sh: history.state.sh, root: history.state.root }, ''); show(history.state.sh); } }      // se recargó la página con la capa abierta
  }).catch(() => {});
}
window.shared = { arrive, strip, raw, open, close, publish, nameOf };
