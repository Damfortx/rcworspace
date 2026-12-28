// Taller de aviones RC — «🛩 Volar en PicaSim» (contrato: docs/avion/specs/servos_picasim_spec.md §5).
// Pone su propio botón junto a «Exportar» (vale para impreso y foamboard) y un diálogo. El trabajo lo hace el servidor: /api/plane/picasim/…
// Enganche en la página: una sola línea <script> en index.html. Prueba: window.picasim = {open, state}.
import { ic } from './icons.js?v=1';
import { $, esc, fmt, toast, status, download, errText, slug } from './ui.js?v=1';

const CSS = `
dialog.pica{width:min(520px,calc(100vw - 24px));max-height:calc(100vh - 32px);overflow:auto;padding:0;border:1px solid var(--line);border-radius:12px;background:var(--p);color:var(--t);box-shadow:0 18px 60px #000c}
dialog.pica::backdrop{background:#050a11b8}
.pica-h{display:flex;align-items:center;gap:10px;padding:14px 16px 10px;border-bottom:1px solid var(--line)}
.pica-h b{font-size:16px;flex:1}.pica-h button{min-width:40px;min-height:40px}
.pica-b{padding:12px 16px 16px;font-size:14px;line-height:1.5}
.pica-b ol{margin:0 0 12px;padding-left:22px}.pica-b li{margin:3px 0}
.pica-note{background:var(--p2);border-left:3px solid var(--y);border-radius:6px;padding:8px 10px;margin:10px 0;font-size:13px}
.pica-note.ok{border-color:var(--g)}.pica-note.bad{border-color:var(--r)}
.pica-btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.pica-btns button{min-height:44px;padding:8px 14px;font-size:14px}.pica-btns .grow{flex:1 1 auto}
.pica-where{font-size:15px;line-height:1.6}.pica-where kbd{background:var(--p2);border:1px solid var(--line);border-radius:5px;padding:1px 7px;color:var(--t);font:inherit}
.pica details{margin-top:10px;font-size:13px}.pica summary{cursor:pointer;min-height:32px;color:var(--m)}
.pica ul{margin:4px 0;padding-left:18px}
.pica-wait{display:flex;align-items:center;gap:12px;padding:18px 0}`;

let dlg = null, seen = { stage: 'closed' }, busy = false, ctl = null;
const design = () => window.plane.design();
const kindOf = (d) => (d.build && d.build.method === 'foamboard' ? 'foamboard' : 'print3d');
const post = (path, body, signal) => fetch('/api/plane/picasim/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });

function show(stage, html) {
  seen = { ...seen, stage };
  $('.pica-b', dlg).innerHTML = html;
  const b = $('.pica-b button.primary', dlg);
  if (b) b.focus();
}

function wait(txt) {
  show('busy', `<div class="pica-wait"><span class="spin"></span><div><b>${esc(txt)}</b><div class="muted">Tarda unos segundos.</div></div></div><div class="pica-btns"><button type="button" data-pica="close">Cancelar</button></div>`);
}

const APPROX = '<div class="pica-note">Es una simulación <b>aproximada</b>: sirve para practicar y comparar. El avión de verdad no volará exactamente igual.</div>';

async function open() {
  if (!dlg) build();
  if (!dlg.open) dlg.showModal();
  const d = design();
  seen = { stage: 'open' };
  show('ask', '<div class="pica-wait"><span class="spin"></span> Mirando si PicaSim está en este PC…</div>');
  let c;
  try {
    const r = await post('check', { design: d, kind: kindOf(d) });
    if (!r.ok) throw new Error(await errText(r));
    c = await r.json();
  } catch (e) { return fail(e); }
  seen = { ...seen, check: c };
  if (!dlg.open) return undefined;
  const what = kindOf(d) === 'foamboard' ? 'tu avión de foamboard, con las planchas de los planos' : 'tu avión impreso';
  const steps = `<ol><li>Mech3D convierte <b>${esc(c.menu)}</b> (${what}) en un avión de PicaSim, el simulador gratis de vuelo RC.</li>
    <li>${c.local && c.ready ? 'Lo copia en la carpeta de PicaSim de este PC. No toca ningún otro avión ni tu configuración.' : 'Te da un ZIP con dos carpetas para copiar, y un LEEME que explica dónde.'}</li>
    <li>Abres PicaSim, lo eliges en la pestaña <b>User</b> y a volar.</li></ol>${APPROX}`;
  const zip = '<button type="button" data-pica="zip">' + ic('bajar', 's') + '<span>ZIP para otro PC</span></button>';
  if (!c.local || !c.ready) {
    return show('ask', `${steps}${c.local ? '<div class="pica-note">No encuentro PicaSim en este PC (o todavía no lo has abierto ninguna vez).</div>' : ''}
      <div class="pica-btns"><button type="button" class="primary grow" data-pica="zip">${ic('bajar', 's')}<span>Descargar ZIP</span></button></div>`);
  }
  if (c.status === 'ours') {
    return show('ask', `${steps}<div class="pica-note"><b>Ya tienes este avión en PicaSim.</b> ¿Qué hago?</div>
      <div class="pica-btns"><button type="button" class="primary grow" data-pica="replace">Reemplazar</button><button type="button" class="grow" data-pica="new">Guardar como otro</button>${zip}</div>`);
  }
  if (c.status === 'foreign') {
    return show('ask', `${steps}<div class="pica-note">En PicaSim hay un avión con ese nombre que no hizo Mech3D. No lo voy a tocar: guardo este con otro nombre.</div>
      <div class="pica-btns"><button type="button" class="primary grow" data-pica="new">Guardar como otro</button>${zip}</div>`);
  }
  return show('ask', `${steps}<div class="pica-btns"><button type="button" class="primary grow" data-pica="install">${ic('avion', 's')}<span>Ponerlo en PicaSim</span></button>${zip}</div>`);
}

function fail(e) {
  if (e && e.name === 'AbortError') return;
  show('error', `<div class="pica-note bad"><b>No se pudo.</b> ${esc(e.message || e)}</div><div class="pica-btns"><button type="button" class="primary" data-pica="again">Volver a intentar</button><button type="button" data-pica="close">Cerrar</button></div>`);
  status('No se pudo preparar el avión para PicaSim', 'err');
}

const notes = (r) => (r.notes || []).map((n) => `<li>${esc(n)}</li>`).join('');

async function install(mode) {
  const d = design();
  busy = true; ctl = new AbortController();
  wait('Preparando el avión para PicaSim…');
  try {
    const r = await post('install', { design: d, kind: kindOf(d), mode }, ctl.signal);
    if (r.status === 409) { busy = false; return void open(); }
    if (!r.ok) throw new Error(await errText(r));
    const j = await r.json(), p = j.report;
    seen = { ...seen, result: j };
    const tr = p.trim ? `, elevador trimado ${fmt(p.trim.elevator_deg, 1)}°` : '';
    show('done', `<div class="pica-note ok"><b>¡Listo!</b> ${j.replaced ? 'Reemplazado' : 'Guardado'} en PicaSim.</div>
      <p class="pica-where">En PicaSim: elige avión → pestaña <kbd>User</kbd> → <kbd>${esc(j.menu)}</kbd></p>
      <p class="muted">${fmt(p.mass_g)} g, centro de gravedad a ${fmt(p.cg_x)} mm del origen (el del taller)${tr}. Si PicaSim ya estaba abierto, vuelve a entrar en la lista de aviones.</p>
      ${notes(p) ? `<details><summary>Bueno saber</summary><ul>${notes(p)}</ul></details>` : ''}
      <div class="pica-btns">${j.program ? '<button type="button" class="primary grow" data-pica="launch">' + ic('reproducir', 's') + '<span>Abrir PicaSim</span></button>' : ''}<button type="button" class="grow" data-pica="close">Cerrar</button></div>`);
    status('Avión copiado a PicaSim', 'ok');
  } catch (e) { fail(e); } finally { busy = false; }
}

async function zip() {
  const d = design();
  busy = true; ctl = new AbortController();
  wait('Preparando el ZIP para PicaSim…');
  try {
    const r = await post('zip', { design: d, kind: kindOf(d) }, ctl.signal);
    if (!r.ok) throw new Error(await errText(r));
    const name = `${slug(d.name)}_picasim.zip`;
    download(await r.blob(), name);
    seen = { ...seen, file: name };
    show('zip', `<div class="pica-note ok"><b>Listo: ${esc(name)}.</b></div>
      <ol><li>Abre el ZIP y lee <b>LEEME.txt</b>: dice qué carpeta es en Windows, Linux y Mac.</li><li>Copia ahí las carpetas <b>UserData</b> y <b>UserSettings</b>.</li>
      <li>En PicaSim: elige avión → pestaña <b>User</b> → <b>${esc((seen.check || {}).menu || d.name)}</b>.</li></ol><div class="pica-btns"><button type="button" class="primary" data-pica="close">Entendido</button></div>`);
  } catch (e) { fail(e); } finally { busy = false; }
}

async function launch(btn) {
  btn.disabled = true;
  try {
    const r = await post('open', {});
    if (!r.ok) throw new Error(await errText(r));
    toast('Abriendo PicaSim…', 'ok');
  } catch (e) { toast(`No se pudo abrir PicaSim: ${e.message || e}`, 'err'); }
  setTimeout(() => { btn.disabled = false; }, 4000);                     // (que un doble clic no lo abra dos veces)
}

function build() {
  dlg = document.createElement('dialog');
  dlg.className = 'pica'; dlg.id = 'pica'; dlg.setAttribute('aria-labelledby', 'pica-t');
  dlg.innerHTML = '<div class="pica-h"><b id="pica-t">Volar en PicaSim</b><button type="button" class="x u-ib" data-pica="close" aria-label="Cerrar">' + ic('cerrar') + '</button></div><div class="pica-b" aria-live="polite"></div>';
  document.body.append(dlg);
  dlg.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pica]');
    if (!b) { if (e.target === dlg && !busy) dlg.close(); return; }
    const a = b.dataset.pica;
    if (a === 'close') dlg.close();
    else if (a === 'again') open();
    else if (a === 'zip') zip();
    else if (a === 'launch') launch(b);
    else install(a === 'install' ? '' : a);
  });
  dlg.addEventListener('close', () => { if (ctl) ctl.abort(); ctl = null; seen = { ...seen, stage: 'closed' }; });
  dlg.addEventListener('keydown', (e) => e.stopPropagation());            // los atajos del taller no se cuelan
}

const css = document.createElement('style');
css.textContent = CSS;
document.head.append(css);
const mas = $('#m-mas');
if (mas) {
  const b = document.createElement('button');
  b.type = 'button'; b.id = 'b-picasim'; b.className = 'u-mi'; b.dataset.tip = 'Prueba tu avión en el simulador PicaSim antes de construirlo';
  // EN PAUSA (usuario, 22 dic): sólo «Próximamente». Para reactivarlo: SOON = false
  const SOON = true;
  b.innerHTML = `${ic('mandos')}<span>Simulador</span>${SOON ? '<small>pronto</small>' : ''}`;
  if (SOON) { b.disabled = true; b.dataset.tip = 'Volar tu avión en un simulador: próximamente'; }
  else b.onclick = () => (window.plane ? open() : toast('El taller todavía se está cargando.', 'warn'));
  if (!SOON) mas.append(b);                                    // (en pausa no sale: el taller ya tiene su propio simulador, sim.js)
}
window.picasim = { open, close: () => dlg && dlg.close(), state: () => ({ ...seen, busy }) };
