// La ayuda («/help» y «/es/ayuda»): escribe app/static/plane/home/ayuda-en.html y ayuda-es.html. Uso: node ayuda.mjs   ·  textos en ayuda.datos.mjs; fotos con ayuda_fotos.py
// Colores y letra del taller (ayuda.css). Cada línea abre su sitio: /workshop#ir=CLAVE (simple.js → window.indice.ir). Falla si el Índice tiene algo que aquí no sale.
import fs from 'fs';
import { TOP, SEC, PREG, PIE } from './ayuda.datos.mjs';
const rd = (f) => fs.readFileSync(new URL(f, import.meta.url), 'utf8'), APP = '../../../app/static/plane/', OUT = new URL(APP + 'home/', import.meta.url), js = (f) => JSON.parse(rd(APP + 'data/' + f)), A = '/static/plane/home/';
const T = js('types.json'), TY = Array.isArray(T) ? T : T.types, NUM = { N: TY.length, BAL: js('balsa.json').types_ok.length, CU: js('fuselages.json').order.length };
const { LINEAS } = await import(process.env.INDICE || new URL(APP + 'indice_txt.js', import.meta.url)), IX = Object.fromEntries(LINEAS.map((l) => [l[0], l[4].replace(/^s: /, '')]));
const mias = new Set([...SEC.flatMap((s) => s.L.map((l) => l[0])), ...PREG.flatMap((p) => p[0].slice(2, 3)), ...PIE]), faltan = Object.keys(IX).filter((k) => !mias.has(k)), sobran = [...mias].filter((k) => !IX[k]);
if (faltan.length || sobran.length) throw Error(`ayuda.datos.mjs no va con el Índice. Faltan: ${faltan} · no existen: ${sobran}`);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]), tx = (s) => esc(s.replace(/\{(\w+)\}/g, (m, k) => NUM[k] ?? (() => { throw Error(k); })()));
const FL = '<svg viewBox="0 0 26 20" aria-hidden="true"><path d="M1 10h21M14 2l8.500 8-8.500 8" fill="none" stroke="currentColor" stroke-width="3"/></svg>', min = (s) => s.replace(/\/\*[^]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '').replace(/\n\s*/g, '\n').trim();
for (const L of [0, 1]) {
  const w = (a, b) => (L ? b : a), url = 'https://rcplaneworkshop.com', yo = w('/help', '/es/ayuda'), otra = w('/es/ayuda', '/help'), casa = w('/', '/es');
  const fila = ([k, ...t]) => `<li class="fila" data-s="${esc(IX[k])}"><h3>${tx(t[L][0])}</h3><p>${tx(t[L][1])}</p><a href="/workshop#ir=${k}" aria-label="${w('Open', 'Abrir')}: ${tx(t[L][0])}"><span>${w('Open', 'Abrir')}</span>${FL}</a></li>`;
  const foto = (s) => { const f = `i/ayuda-${s.f}-${w('en', 'es')}.webp`; if (!fs.existsSync(new URL(f, OUT))) { console.log('  sin foto', f); return ''; } const m = f.replace(".webp", "-tel.webp"), tel = fs.existsSync(new URL(m, OUT)) ? `<source media="(max-width:699px)" srcset="${A}${m}" width="780" height="1240">` : ""; return `<figure><picture>${tel}<img src="${A}${f}" width="1200" height="720" loading="lazy" decoding="async" alt="${w('The workshop', 'El taller')}: ${tx(s.t[L])}"></picture></figure>`; };
  const h = `<!doctype html>
<html lang="${w('en', 'es')}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>${w('Help: everything you can do', 'Ayuda: todo lo que puedes hacer')} | RC Plane Workshop</title>
<meta name="description" content="${w('What you can do in RC Plane Workshop: choose or bring a plane, change it, check the balance, and make it with a 3D printer, foamboard or balsa.', 'Lo que puedes hacer en RC Plane Workshop: elegir o traer un avión, cambiarlo, revisar el equilibrio y hacerlo con impresora 3D, foamboard o balsa.')}">
<meta name="theme-color" content="#0f1a27"><link rel="canonical" href="${url}${yo}"><link rel="alternate" hreflang="en" href="${url}/help"><link rel="alternate" hreflang="es" href="${url}/es/ayuda"><link rel="alternate" hreflang="x-default" href="${url}/help">
<meta property="og:type" content="website"><meta property="og:site_name" content="RC Plane Workshop"><meta property="og:url" content="${url}${yo}"><meta property="og:title" content="${tx(TOP.t[L])}"><meta property="og:description" content="${tx(TOP.p[L])}"><meta property="og:image" content="${url}/${w('og', 'og-es')}.jpg"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='7' fill='%231257cf'/%3E%3Cpath d='M4 17l24-9-8 18-4-7z' fill='%23ffd21f'/%3E%3C/svg%3E">
<style>${min(rd(APP + 'home/tokens.css').match(/@font-face[^}]*fira-heavy[^}]*}/)[0])}
${min(rd('ayuda.css'))}</style></head><body>
<a class="skip" href="#cuerpo">${w('Skip to the list', 'Ir a la lista')}</a>
<header id="top"><a class="logo" href="${casa}">RC Plane <br>Workshop</a><nav aria-label="${w('Main', 'Principal')}"><a class="wk" href="/workshop">${w('Workshop', 'Taller')}</a><a href="/community">${w('Community', 'Comunidad')}</a><a href="${yo}" aria-current="page">${w('Help', 'Ayuda')}</a><a class="wk" href="https://github.com/Damfortx/rcworspace" target="_blank" rel="noopener noreferrer">GitHub</a><a href="${otra}" lang="${w('es', 'en')}" hreflang="${w('es', 'en')}" data-idioma="${w('es', 'en')}">${w('Español', 'English')}</a></nav></header>
<main class="hoja"><div id="say"><h1>${tx(TOP.t[L])}</h1><p>${tx(TOP.p[L])}</p><p>${tx(TOP.q[L])}</p><p class="beta">${tx(TOP.b[L])}</p>
<div id="busca" hidden><label for="q">${w('What do you want to do?', '¿Qué quieres hacer?')}</label><input type="search" id="q" autocomplete="off" placeholder="${w('battery, laser, wings…', 'batería, láser, alas…')}"><p id="hay" role="status"></p></div></div>
<div id="cuerpo"><nav id="ir" aria-label="${w('On this page', 'En esta página')}"><ul>${[...SEC, { id: 'questions', t: ['Questions', 'Preguntas'] }].map((s) => `<li><a href="#${s.id}">${tx(s.t[L])}</a></li>`).join('')}</ul></nav>
<div>${SEC.map((s) => `<section id="${s.id}" aria-labelledby="t-${s.id}"><h2 id="t-${s.id}">${tx(s.t[L])}</h2><p>${tx(s.p[L])}</p>${foto(s)}<ul class="lista">${s.L.map(fila).join('')}</ul></section>`).join('\n')}
<section id="questions" aria-labelledby="t-questions"><h2 id="t-questions">${w('Questions', 'Preguntas')}</h2>${PREG.map((p) => { const [t, r, k, b] = p[L]; return `<details><summary>${tx(t)}</summary><p>${tx(r)}${k ? ` <a href="/workshop#feedback">${tx(b)}</a>` : ''}</p></details>`; }).join('')}</section>
<div class="fin"><a class="si" href="/workshop#aviones">${w('Choose a plane', 'Elegir un avión')}</a><a href="/workshop#feedback">${w('Feedback', 'Sugerencias')}</a><a class="don" href="/workshop#donate">${w('Donate', 'Donar')}</a><a href="https://github.com/Damfortx/rcworspace" target="_blank" rel="noopener noreferrer">${w('GitHub repository', 'Repositorio en GitHub')}</a></div></div></div></main>
<script type="application/json" id="cfg">{}</script><script>${min(rd('ayuda.js'))}
for(const a of $$('[data-idioma]'))a.addEventListener('click',()=>{try{localStorage.setItem('mech3d.plane.lang',a.dataset.idioma)}catch(e){}});${w('', "try{localStorage.setItem('mech3d.plane.lang','es')}catch(e){}")}</script>
</body></html>
`;
  fs.writeFileSync(new URL(`ayuda-${w('en', 'es')}.html`, OUT), h); console.log(w('en', 'es'), (h.length / 1024).toFixed(0), 'KB', NUM);
}
