// Taller de aviones RC — navegadores que viven dentro de otra app (TikTok, Instagram, Reddit, Facebook…): muchos no guardan archivos y no avisan.
// Antes de que se pierda la descarga se dice, y se ofrece llevarse el avión a Safari o Chrome con un enlace. En un navegador normal este archivo no hace nada.
// Todas las descargas pasan por download() de ui.js, que toca un <a download>: aquí se escucha ese toque. Prueba: docs/avion/tests/test_inapp.py (sin probar en las apps de verdad).
export const inApp = (ua = navigator.userAgent) => {
  const m = /TikTok|musical_ly|BytedanceWebview|FBAN|FBAV|Instagram|Reddit/i.exec(ua); if (m) return m[0];
  return /Android/i.test(ua) && /;\s*wv\)/.test(ua) ? 'webview' : '';
};
const T = {
  en: { h: 'This app may not save files.', p: 'Open the page in Safari or Chrome.', how: 'Copy the link, open Safari or Chrome and paste it. Your plane comes with it.', copy: 'Copy link', ok: 'Copied. Now paste it in Safari or Chrome.', hand: 'Press and hold the link to copy it.', bad: 'The link could not be made. Open this page in Safari or Chrome from this app’s menu.', go: 'Try here anyway', did: 'If no file showed up, this app blocked it. Use the link.', gone: 'The file is no longer here. Close this and download it again.', x: 'Close', wait: 'Making the link…' },
  es: { h: 'Puede que esta app no guarde archivos.', p: 'Abre la página en Safari o Chrome.', how: 'Copia el enlace, abre Safari o Chrome y pégalo. Tu avión va dentro.', copy: 'Copiar enlace', ok: 'Copiado. Ahora pégalo en Safari o Chrome.', hand: 'Mantén pulsado el enlace para copiarlo.', bad: 'No se pudo hacer el enlace. Abre esta página en Safari o Chrome desde el menú de esta app.', go: 'Probar aquí', did: 'Si no apareció ningún archivo, esta app lo bloqueó. Usa el enlace.', gone: 'El archivo ya no está. Cierra esto y descárgalo otra vez.', x: 'Cerrar', wait: 'Haciendo el enlace…' },
};
const lang = () => ((window.i18n ? window.i18n.lang() : document.documentElement.lang) === 'es' ? 'es' : 'en');
const seen = (v) => { try { if (window.community) window.community.seen('inapp', v); } catch { /* contar nunca estorba */ } };
const css = `#inapp{box-sizing:border-box;width:min(440px,calc(100vw - 20px));max-height:calc(100dvh - 20px);overflow:auto;padding:20px;border:1px solid var(--linea);border-radius:16px;background:var(--mat);color:var(--say);font-size:16px;line-height:1.4;box-shadow:0 30px 90px #000d}
#inapp::backdrop{background:#050a11b8}#inapp h2{margin:0 0 6px;font:900 24px/1.15 var(--d)}#inapp h2:focus{outline:none}#inapp p{margin:0 0 10px}#inapp .m{color:var(--soft);font-size:15px}#inapp .s{min-height:21px;color:#ffd9bf;font-size:15px}#inapp .s.ok{color:var(--ok)}#inapp .s:empty{display:none}
#inapp button{display:block;box-sizing:border-box;width:100%;min-height:48px;margin-top:8px;border:1px solid var(--edge2);border-radius:var(--r0);background:transparent;color:var(--say);font-size:16px;font-weight:500}
#inapp .go{min-height:54px;border-color:transparent;border-radius:var(--r1);background:var(--cta);color:var(--ctaink);font:900 21px/1.1 var(--d)}#inapp [data-i=x]{border-color:transparent;text-decoration:underline;text-underline-offset:4px;font-weight:400}#inapp button:disabled{opacity:.6}
#inapp input{box-sizing:border-box;width:100%;min-height:44px;font-size:16px}#inapp input[hidden]{display:none}`;

let file = null, dlg = null, pass = false, after = null, link = '';      // file = {name, blob: promesa}: ui.js borra la dirección blob: a los 8 s, así que se lee en el momento
async function address() {                                   // la misma página con este avión dentro, abierta en el paso 2
  const h = document.documentElement.classList.contains('simple') ? 'simple' : 'full';
  return `${location.origin}${location.pathname}?lang=${lang()}&ui=${h}&s=2${await window.plane.simple.link()}`;
}
async function copy(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch { /* muchas de estas apps no dejan: a la antigua */ }
  const i = dlg.querySelector('input'); i.hidden = false; i.value = t; i.focus(); i.setSelectionRange(0, t.length);
  try { return document.execCommand('copy'); } catch { return false; }
}
function save(blob, name) {
  const a = document.createElement('a'), u = URL.createObjectURL(blob); a.href = u; a.download = name; document.body.append(a);
  pass = true; try { a.click(); } finally { pass = false; a.remove(); }
  setTimeout(() => URL.revokeObjectURL(u), 120000);
}
function ask() {
  const t = T[lang()], back = document.activeElement; if (dlg) dlg.remove(); link = '';
  dlg = document.createElement('dialog'); dlg.id = 'inapp'; dlg.setAttribute('aria-labelledby', 'inapp-h'); dlg.setAttribute('data-no-i18n', ''); dlg.setAttribute('translate', 'no');
  dlg.innerHTML = `<h2 id="inapp-h" tabindex="-1" autofocus>${t.h}</h2><p>${t.p}</p><p class="m">${t.how}</p><input type="text" readonly hidden aria-label="${t.copy}"><p class="s" role="status"></p>
    <button type="button" class="go" data-i="copy" disabled>${t.wait}</button><button type="button" data-i="go">${t.go}</button><button type="button" data-i="x">${t.x}</button>`;
  const me = dlg, q = (s) => me.querySelector(s), say = (m, ok) => { const s = q('.s'); s.textContent = m; s.classList.toggle('ok', !!ok); }, cp = q('[data-i=copy]');
  address().then((u) => { link = u; cp.textContent = t.copy; cp.disabled = false; }, () => { cp.remove(); say(t.bad); });      // se hace antes: si se espera después del toque, Safari ya no deja copiar
  me.addEventListener('click', async (e) => {
    const b = e.target.closest('button'), i = b && b.dataset.i; if (i === 'x') me.close();
    else if (i === 'copy') { seen('copy'); const ok = await copy(link); say(ok ? t.ok : t.hand, ok); }
    else if (i === 'go') { seen('try'); const f = file; try { save(await f.blob, f.name); } catch { say(t.gone); return; } say(t.did); if (after) { after(); after = null; } }
  });
  me.addEventListener('keydown', (e) => e.stopPropagation());
  me.addEventListener('close', () => { me.remove(); if (dlg !== me) return; dlg = file = after = null; if (back && back.isConnected) back.focus({ preventScroll: true }); });
  document.body.append(me); me.showModal(); seen('see');
}
function onClick(e) {
  const a = !pass && e.target.closest && e.target.closest('a[download]'); if (!a || !/^blob:/.test(a.href)) return;
  e.preventDefault(); e.stopImmediatePropagation();          // (va en window, antes que el contador de community.js: esto todavía no es una descarga)
  const p = fetch(a.href).then((r) => r.blob()); p.catch(() => {}); file = { name: a.download, blob: p }; after = null;
  const box = document.getElementById('toasts'), old = new Set(box ? box.children : []); setTimeout(() => { if (box) for (const t of [...box.children]) if (!old.has(t) && t.classList.contains('ok')) t.remove(); }, 0);      // el «Descargado…» que sale a continuación no es verdad
  ask();
}
if (inApp()) {
  document.head.append(Object.assign(document.createElement('style'), { textContent: css }));
  window.addEventListener('click', onClick, true);
  // held(fn): ¿la descarga que se acaba de pedir está esperando respuesta? Si es así, fn se llama cuando la persona diga «probar aquí»
  window.inapp = { held: (fn) => { if (!file) return false; after = fn || null; return true; } };
}
