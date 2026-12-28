// Taller de aviones RC — las entradas de «abrir un modelo 3D» (STL, OBJ, 3MF, GLB, ZIP): menú, galería, «Abrir un archivo» y soltarlo en la página.
// Es lo único que baja en una visita normal. La ventana, la guía y lo demás (importui.js y los suyos) se piden al usarlos, o si este navegador tenía una guía guardada.
const UI = './importui.js?v=1';
import { ic } from './icons.js?v=1';
const $ = (q, r = document) => r.querySelector(q), lang = () => ((window.i18n && window.i18n.lang ? window.i18n.lang() : document.documentElement.lang) === 'es' ? 'es' : 'en');
const T = { es: { menu: 'Importar modelo 3D', gal: 'Importar modelo 3D', tip: 'Tu STL, OBJ, 3MF o GLB: convertido en piezas, de guía o como base de uno parecido', conv: 'Tu modelo convertido', fail: 'No pude cargarlo. Mira tu conexión y prueba otra vez.' }, en: { menu: 'Import a 3D model', gal: 'Import a 3D model', tip: 'Your STL, OBJ, 3MF or GLB: turned into parts, as a guide, or as the base for a similar one', conv: 'Your converted model', fail: "I couldn't load it. Check your connection and try again." } };
const MODEL = /\.(stl|obj|3mf|glb|gltf|zip|step|stp)$/i;
const nap = (ms) => new Promise((r) => setTimeout(r, ms)), ready = (async () => { for (let k = 0; !(window.plane && window.plane.radio); k++) { if (k > 2400) throw new Error('taller'); await nap(50); } })();
let U = null, tries = 0;
/* un import() que falla queda fallado para siempre en algunos navegadores: al reintentar se pide con otra dirección */
const ui = () => (U = U || ready.then(() => import(tries ? `${UI}&r=${tries}` : UI)).catch((e) => { U = null; tries++; throw e; }));
async function open(files) { let m; try { m = await ui(); } catch (e) { console.warn('importar', e); say(T[lang()].fail); return; } await m.open(files); }
function say(msg) { const box = $('#toasts'); if (!box) return; const e = document.createElement('div'); e.className = 'toast warn'; e.setAttribute('role', 'status'); e.setAttribute('data-no-i18n', ''); e.setAttribute('translate', 'no'); e.textContent = msg; box.append(e); setTimeout(() => e.remove(), 7000); }
const closeGallery = () => { try { window.plane.gallery.close(); } catch { const g = $('#gal[open]'); if (g) g.close(); } };

const NAMES = [['f-model', 'menu'], ['gal-model', 'gal']], names = () => { converted(); for (const [id, k] of [...NAMES, ['f-conv', 'conv'], ['gal-conv', 'conv']]) { const s = $(`#${id} span`); if (s) s.textContent = T[lang()][k]; if (s && k !== 'conv') s.parentElement.dataset.tip = T[lang()].tip; } };
function opener(id) { const b = document.createElement('button'); b.type = 'button'; b.id = id; b.setAttribute('data-no-i18n', ''); b.setAttribute('translate', 'no'); b.innerHTML = `${ic('modelo')}<span></span>`; if (id === 'f-model') b.className = 'u-mi'; b.onclick = () => open(); return b; }
function converted() {
  let on = false; try { on = !!localStorage.getItem('mech3d.conv'); } catch { /* sin permiso: no hay nada guardado */ }
  for (const [id, by] of [['f-conv', 'f-model'], ['gal-conv', 'gal-model']]) { const a = $(`#${by}`), b = $(`#${id}`); if (!on) { if (b) b.remove(); } else if (a && !b) { const c = opener(id); c.className = a.className.replace('imp-wait', ''); c.onclick = () => ready.then(() => import('./importconvui.js?v=1')).then((m) => m.open()).catch((e) => { console.warn('convertir', e); say(T[lang()].fail); }); a.after(c); } }
}
function entries() {
  const up = $('#f-upload'), g = $('#gal .gmain'), st = document.createElement('style'); if (up && !$('#f-model')) up.after(opener('f-model')); if (g && !$('#gal-model')) g.before(opener('gal-model')); names();
  st.textContent = '#gal-model,#gal-conv{display:flex;align-items:center;gap:10px;min-height:44px;margin:8px 16px;padding:8px 12px;flex:none;border:0;border-radius:var(--r0);background:var(--mat2);color:var(--say);font-size:15px;text-align:left}#gal-model:hover{background:var(--mat3)}#gal-model .ic{color:var(--claro)}#gal-model.imp-wait{border:2px solid var(--claro);font-weight:600}'; document.head.append(st);
}
function drops() {
  const ours = (e) => e.dataTransfer && [...e.dataTransfer.types].includes('Files'), blocked = () => !!$('dialog[open]:not(#imp):not(#gal):not(#s-start)'), imp = () => !!$('#imp[open]'), hint = (on) => { if (on || U) ui().then((m) => m.hint(on)).catch(() => {}); };
  let last = 0; addEventListener('dragover', (e) => { if (!ours(e)) return; e.preventDefault(); const no = blocked(); e.dataTransfer.dropEffect = no ? 'none' : 'copy'; last = no ? 0 : performance.now(); if (!no) ui().then((m) => { if (performance.now() - last < 400) m.hint(true); }).catch(() => {}); else hint(false); });
  addEventListener('drop', (e) => {
    if (!ours(e)) return; e.preventDefault(); last = 0; hint(false); if (blocked()) return; const F = [...e.dataTransfer.files]; if (!F.length) return; const i = $('#file-in');
    if (F.length === 1 && /\.json$/i.test(F[0].name) && i && !imp()) { try { const d = new DataTransfer(); d.items.add(F[0]); i.files = d.files; i.dispatchEvent(new Event('change', { bubbles: true })); closeGallery(); } catch { /* navegador sin DataTransfer() */ } return; }      // un diseño guardado: por el camino de siempre
    open(F);
  });
  const i = $('#file-in'); if (i && matchMedia('(pointer: fine)').matches) i.accept += ',.stl,.obj,.3mf,.glb,.gltf,.zip';
  document.addEventListener('change', (e) => { if (e.target.id !== 'file-in') return; const F = [...e.target.files].filter((f) => MODEL.test(f.name)); if (!F.length) return; e.stopImmediatePropagation(); e.target.value = ''; open(F); }, true);
}
/* ¿hay una guía guardada aquí? Si no existe la base, se mira sin crearla */
const kept = () => new Promise((ok) => {
  let r; try { r = indexedDB.open('mech3d-import', 1); } catch { ok(false); return; } r.onupgradeneeded = () => r.transaction.abort(); r.onerror = (e) => { e.preventDefault(); ok(false); }; r.onblocked = () => ok(false);
  r.onsuccess = () => { const d = r.result; try { const q = d.transaction('guide').objectStore('guide').count(); q.onsuccess = () => { d.close(); ok(q.result > 0); }; q.onerror = () => { d.close(); ok(false); }; } catch { d.close(); ok(false); } };
});
window.planeImport = { open, state: () => ({ open: false, scr: null }), guide: () => null };      // (importui.js pone el suyo al llegar)
ready.then(async () => { entries(); drops(); for (const e of ['mech3d-lang', 'mech3d-import-names', 'mech3d-conv']) addEventListener(e, names); if (await kept()) await ui(); }).catch((e) => console.warn('importar', e));
