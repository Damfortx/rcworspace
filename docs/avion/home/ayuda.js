// buscar en la ayuda y marcar en qué parte se está. Sin JavaScript se lee igual.
const $$ = (q, r = document) => [...r.querySelectorAll(q)], es = document.documentElement.lang === 'es', llano = (s) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const i = document.querySelector('#q'), hay = document.querySelector('#hay'), F = $$('.fila,details').map((e) => [e, llano(e.textContent + ' ' + (e.dataset.s || ''))]);
document.querySelector('#busca').hidden = false;
i.addEventListener('input', () => {
  const W = llano(i.value).split(/\s+/).filter(Boolean); let n = 0;
  for (const [e, t] of F) { const si = W.every((w) => t.includes(w)); e.hidden = !si; if (si) n++; }
  for (const s of $$('section')) { s.hidden = !$$('.fila,details', s).some((e) => !e.hidden); const f = s.querySelector('figure'); if (f) f.hidden = !!W.length; }
  for (const a of $$('#ir a')) a.parentElement.hidden = !!(document.querySelector(a.hash) || {}).hidden;
  hay.textContent = !W.length ? '' : n ? (es ? (n === 1 ? '1 resultado' : `${n} resultados`) : n === 1 ? '1 result' : `${n} results`) : es ? 'Nada con esas palabras. Prueba con otra, o escríbenos en Sugerencias.' : 'Nothing with those words. Try another one, or write to us in Suggestions.';
});
if ('IntersectionObserver' in window) { const o = new IntersectionObserver((L) => { for (const x of L) if (x.isIntersecting) for (const a of $$('#ir a')) { const y = a.hash === '#' + x.target.id; a.classList.toggle('aqui', y); if (y) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); } }, { rootMargin: '-20% 0px -70% 0px' }); $$('section').forEach((s) => o.observe(s)); }
