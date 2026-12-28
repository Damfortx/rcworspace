// Taller de aviones RC — «Compartir»: a la comunidad, copiar el enlace o a Reddit. En el teléfono, además, el menú de compartir del propio teléfono (WhatsApp, correo…).
//   compartir({ by: boton, u: enlace, name: nombre, com: () => …|null, ok: () => {} })      com = publicar en la comunidad (sin él, no sale); ok = se compartió algo
import { hoja } from './hoja.js?v=1';
import { ic } from './icons.js?v=1';
const T = {
  en: { t: 'Share', com: 'Community', comP: 'Everyone here can see it and open it', cp: 'Copy link', cpP: 'Whoever opens it sees this same plane', ok: 'Link copied', rd: 'Reddit', rdP: 'Opens a post for you to finish', mas: 'More apps', masP: 'WhatsApp, email…', man: 'Copy it from here', post: 'My RC plane: {n}' },
  es: { t: 'Compartir', com: 'Comunidad', comP: 'Aquí todos pueden verlo y abrirlo', cp: 'Copiar enlace', cpP: 'Quien lo abra ve este mismo avión', ok: 'Enlace copiado', rd: 'Reddit', rdP: 'Abre una publicación para que la termines', mas: 'Más aplicaciones', masP: 'WhatsApp, correo…', man: 'Cópialo de aquí', post: 'Mi avión RC: {n}' } };
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
export const reddit = (u, title) => `https://www.reddit.com/submit?${new URLSearchParams({ url: u, title })}`;
export function compartir({ by, u, name = '', com = null, ok = () => {} }) {
  const t = T[document.documentElement.lang === 'es' ? 'es' : 'en'], tel = !!navigator.share && matchMedia('(pointer: coarse)').matches;
  const fila = (k, i, a, b, href) => `<${href ? `a href="${esc(href)}" target="_blank" rel="noopener noreferrer"` : 'button type="button"'} class="u-mi cmp-f" data-k="${k}">${ic(i)}<span><b>${a}</b><small>${b}</small></span></${href ? 'a' : 'button'}>`;
  const d = hoja({ id: 'h-compartir', t: t.t, by, w: 330, cls: 'cmp', html: `<div data-no-i18n>${com ? fila('com', 'personas', t.com, t.comP) : ''}${fila('cp', 'enlace', t.cp, t.cpP)}${fila('rd', 'externo', t.rd, t.rdP, reddit(u, t.post.replace('{n}', () => name)))}${tel ? fila('mas', 'compartir', t.mas, t.masP) : ''}<span class="cmp-ok" role="status"></span></div>` });
  d.querySelector('.u-hoja-h h2').setAttribute('data-no-i18n', ''); d.querySelector('.u-hoja-h h2').textContent = t.t;
  d.querySelector('.u-hoja-c>div').onclick = async (e) => {
    const b = e.target.closest('[data-k]'); if (!b) return; const k = b.dataset.k;
    if (k === 'com') { d.close(); com(); }
    else if (k === 'rd') { ok(); setTimeout(() => d.close(), 0); }
    else if (k === 'mas') { try { await navigator.share({ title: name, url: u }); ok(); d.close(); } catch { /* cerró el menú */ } }
    else {
      try { await navigator.clipboard.writeText(u); b.querySelector('b').textContent = t.ok; b.classList.add('si'); d.querySelector('.cmp-ok').textContent = t.ok; ok(); setTimeout(() => { if (d.open && b.isConnected) d.close(); }, 1100); }
      catch { const i = document.createElement('input'); i.type = 'text'; i.readOnly = true; i.value = u; i.setAttribute('aria-label', t.man); b.replaceWith(i); i.focus(); i.select(); }
    }
  };
  return d;
}
