// Taller de aviones RC — LÁSER para FOAMBOARD: la tercera forma de pasar las piezas a la plancha («Hacerlo», en Simple). Los archivos los hace mech3d/foam_laser.py.
// simple.js sólo coloca los trozos: option() (el botón), top() y rest() (el panel); lo demás pasa aquí. Quien no elige láser no ve nada más que ese botón.
// Al elegirlo, la plancha del diseño pasa a ser el TROZO que entra en la máquina (así planchas, guía y armado llevan los mismos números); al dejarlo, vuelve la de antes.
// Archivos sin probar en una máquina: el aviso «Beta» y los de fuego no se quitan.
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { $, esc, fmt, toast, status, download, slug, errText, lsGet, lsSet } from './ui.js?v=1';

const KEY = 'mech3d.plane.foamlaser';
export const ICON = '<svg viewBox="0 0 24 24" width="1.3em" height="1.3em" style="display:block" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6.5 3.5h11 M8.5 3.5v3.7l2 2h3l2-2V3.5 M12 9.5v8 M7 12.5l2 2 M17 12.5l-2 2 M5.5 17.5H8 M16 17.5h2.5 M3.5 20.8h17"/></svg>';      // «laser» del juego de iconos nuevo (iconos.js)
let DATA = null;
try { const r = await fetch(new URL('./data/foam_laser.json', import.meta.url)); if (r.ok) DATA = await r.json(); } catch { /* sin láser: no sale el botón */ }
const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
const saved = () => { const q = lsGet(KEY); return isObj(q) ? q : {}; };
export const laserOn = () => !!DATA && !!saved().on;

/* [[ancho, largo] del trozo, cuántos salen de una plancha]: la misma cuenta que foam_laser.tile() */
export function tile(board, bed) {
  let best = null;
  for (const [w, h] of [[board[0], board[1]], [board[1], board[0]]]) for (let nx = 1; nx < 13; nx++) for (let ny = 1; ny < 13; ny++) {
    const a = Math.floor(Math.min(w / nx, bed[0]) + 1e-6), b = Math.floor(Math.min(h / ny, bed[1]) + 1e-6), q = a * b * a * b * nx * ny;
    if (!best || q > best.q || q === best.q && a > best.t[0]) best = { q, t: [a, b], n: nx * ny };
  }
  return [best.t, best.n];
}

export function createFoamLaser({ P, S, paint, phone }) {
  const en = () => (window.i18n ? window.i18n.lang() : 'es') === 'en', num = (v) => { const n = parseFloat(String(v ?? '').replace(',', '.')); return Number.isFinite(n) ? n : null; };
  const dec = (s) => (en() ? String(s).replace(',', '.') : s);                   // (lo que va dentro de un campo no lo traduce i18n.js)
  const size = ([a, b]) => { const [x, y] = a >= b ? [a, b] : [b, a]; return `${fmt(x / 10, 1)} × ${fmt(y / 10, 1)} cm${en() ? ` (${fmt(x / 25.4, 1)} × ${fmt(y / 25.4, 1)} in)` : ''}`; };
  const foam = () => P.design().foam || {}, isFoam = () => P.method() === 'foamboard', active = () => !!DATA && S.how === 'laser';
  const T = { row: null, slot: null, more: false, colors: false };
  let plan = null, err = '', key = '';

  // ------------------------------------------------------------------ ajustes (de esta persona, no del avión)
  function q() {
    const s = saved(), m = DATA.machines.find((x) => x.id === s.machine) || DATA.machines.find((x) => x.id === DATA.default), ok = (v) => Array.isArray(v) && v.length === 2 && v.every((x) => Number.isFinite(+x) && +x > 0);
    return { ...s, machine: m.id, m, bed: m.bed || (ok(s.bed) ? s.bed.map(Number) : [600, 400]), coupons: isObj(s.coupons) ? s.coupons : {}, bevel: s.bevel === 'channel' ? 'channel' : 'hand' };
  }
  const write = (o) => lsSet(KEY, { ...saved(), ...o });
  const thick = () => String(+foam().thickness || 5), coupon = () => q().coupons[thick()] || null;

  // ------------------------------------------------------------------ la plancha del diseño ↔ el trozo que entra en la máquina
  const same = (a, b) => !!a && !!b && Math.abs(a[0] - b[0]) < 0.6 && Math.abs(a[1] - b[1]) < 0.6;
  function use(board) {
    const [t] = tile(board, q().bed); write({ on: true, board: board.map(Number), tile: t });
    if (!same(foam().sheet, t)) { S.sheets = null; P.set('foam.sheet', t); }
  }
  function sync() {                                                // otro avión, o un cambio en Avanzado: lo que traiga pasa a ser «tu plancha»
    if (!active() || !isFoam()) return; const s = saved(), now = foam().sheet; if (!now) return;
    if (!s.board || !s.tile) use(now); else if (!same(now, s.tile)) use(now.map(Number));
  }
  /* cambiar de forma de pasar las piezas (simple.js pone después S.how) */
  function how(v) {
    if (!DATA || v === S.how) return;
    if (v === 'laser') use((foam().sheet || [508, 762]).map(Number));
    else if (S.how === 'laser') { const s = saved(); write({ on: false }); if (s.board && same(foam().sheet, s.tile)) { S.sheets = null; P.set('foam.sheet', s.board); } }
  }
  const view = (f) => (active() && saved().board && same(f.sheet, saved().tile) ? { ...f, sheet: saved().board } : f);      // lo que enseña «Tu plancha»: la que se compra
  const sheet = (b) => { if (active()) use(b); else P.set('foam.sheet', b); };

  // ------------------------------------------------------------------ planchas
  function ask(force) {
    const { name: _n, paint: _p, balanceLab: _l, ...d } = P.design(), k = JSON.stringify(d); if (!force && k === key) return; key = k; plan = null; err = '';
    P.foamPlans().then((p) => { if (key !== k) return; plan = p && p.sheets && p.sheets.length ? p : null; if (!plan) err = 'No se pudieron calcular las planchas.'; }, (e) => { if (key === k) err = String(e.message || e); }).then(() => { if (key === k && active()) paint(true); });
  }
  const over = () => (plan ? plan.sheets.filter((s) => s.over) : []), good = () => (plan ? plan.sheets.filter((s) => !s.over && (s.parts || []).some((p) => !/^(windscreen|duct_sheet)$/.test(p.id))).length : 0);      // (el parabrisas y el tubo de escape no son de espuma: no van a la láser)

  // ------------------------------------------------------------------ trozos de panel
  const sec = (h, x, c = '') => `<section class="s-sec ${c}">${h ? `<h3>${h}</h3>` : ''}${x}</section>`;
  const option = () => !!DATA;                                       // (¿se puede ofrecer? El botón lo escribe simple.js)
  function top() {
    if (!active()) return ''; setTimeout(sync, 0); const s = q();
    return sec('', `<div class="s-warn"><p>${ic('aviso', 's in')} <b>La espuma se prende con facilidad.</b> No dejes la máquina sola y ten un extintor a mano. Muchos talleres no dejan cortarla: pregunta antes.</p><p>Nunca cortes PVC con láser: suelta un gas venenoso. Si no sabes de qué es tu plancha, no la cortes.</p></div>`)
      + sec('Máquina', `<select id="lf-machine" data-lff="machine" aria-label="Máquina">${DATA.machines.map((m) => `<option value="${m.id}" ${m.id === s.machine ? 'selected' : ''}>${esc(m.name)}</option>`).join('')}</select>
        ${s.m.bed ? '' : `<div class="bal-pair">${['Ancho', 'Largo'].map((t, i) => `<label>${t}<input type="number" id="lf-bed${i}" data-lff="bed.${i}" inputmode="numeric" min="${DATA.bed[0]}" max="${DATA.bed[1]}" step="1" value="${Math.round(s.bed[i])}"> mm</label>`).join('')}</div>`}
        ${s.m.kind === 'diode' ? `<p class="bal-w">${ic('aviso', 's in')} Un láser de diodo casi nunca atraviesa la espuma blanca. Haz antes la prueba.</p>` : ''}`);
  }
  const COLORS = [['#000000', 'Negro', 'Grabado de números y marcas'], ['#FF00FF', 'Magenta', 'Papel de arriba'], ['#00E000', 'Verde', 'Medio corte: papel de arriba y espuma'], ['#0000FF', 'Azul', 'Corte entero, por dentro'], ['#FF0000', 'Rojo', 'Corte entero, por fuera']];
  const NOPAPER = 'El láser necesita foamboard con papel por las dos caras. Elige otro material o corta con cúter.', bare = () => foam().paper === false;      // Depron y parecidas
  function count() {
    if (bare()) return `<div class="s-warn"><p>${ic('aviso', 's in')} ${NOPAPER}</p></div>`;
    if (err) return `<div class="s-warn"><p>${ic('aviso', 's in')} ${esc(err)}</p><button type="button" data-lf="again">Reintentar</button></div>`;
    if (!plan) return '<div class="s-big" aria-live="polite"><span class="spin"></span><span>Calculando…</span></div>';
    const n = good(), s = saved(), per = tile(s.board, q().bed)[1], boards = Math.ceil(n / per), no = [...new Map(over().flatMap((x) => x.parts || []).map((p) => [p.num, p.name])).entries()];
    return `<div class="s-big" aria-live="polite"><b>${n}</b><span>${n === 1 ? 'trozo' : 'trozos'} de ${size(s.tile)}</span><button type="button" data-s="sheets">Ver</button></div>
      <p class="s-help">${per > 1 ? `${boards} ${boards === 1 ? 'plancha' : 'planchas'}, ${per} trozos de cada una` : `${boards} ${boards === 1 ? 'plancha' : 'planchas'}`}</p>
      ${no.length ? `<div class="s-warn"><p>${ic('aviso', 's in')} No caben en tu máquina. Córtalas con cúter:</p><ul class="s-buy">${no.map(([k, t]) => `<li>${k} · ${esc(t)}</li>`).join('')}</ul></div>` : ''}`;
  }
  function test() {
    if (q().m.kind === 'service') return `<p class="bal-help">Dile al taller que las medidas van sin compensar y que no cambien la escala.</p><button type="button" data-lf="test">${ic('bajar', 's')}<span>Descargar prueba</span></button>`;
    const c = coupon(), row = T.row ?? (c ? fmt(c[1], 1) : ''), slot = T.slot ?? (c ? c[0] : ''), v = num(row), C = DATA.coupon, out = row !== '' && (v == null || v < C.row_min || v > C.row);
    return `<ol class="bal-test"><li><span>Córtala en un trozo de 17 × 11 cm. Los ajustes de cada color están en el LEEME del ZIP.</span><button type="button" data-lf="test">${ic('bajar', 's')}<span>Descargar prueba</span></button></li>
      <li><span>Dobla la tira por cada raya numerada. Medio corte: la potencia más alta que no rompe el papel de abajo.</span></li>
      <li><label for="lf-row">Medida de los 10 cuadros juntos</label><div class="bal-mm"><input type="text" inputmode="decimal" id="lf-row" data-lff="row" maxlength="6" autocomplete="off" placeholder="${dec('97,0')}" value="${esc(dec(row))}"><span>mm</span></div>${out ? '<p class="bal-bad" role="alert">Tiene que estar entre 90 y 100 mm. Mide otra vez.</p>' : ''}</li>
      <li><span id="lf-slot-h">Ranura donde la pieza suelta entra justa, de canto</span><div class="bal-slots" role="group" aria-labelledby="lf-slot-h">${[...C.letters].map((l) => `<button type="button" data-lf="slot" style="align-content:center" data-v="${l}" aria-pressed="${l === slot}"><b>${l}</b></button>`).join('')}</div></li></ol>
      ${c ? `<p class="bal-ok" role="status">${ic('listo', 's in')} Piezas ajustadas a tu máquina</p><button type="button" class="bal-link" data-lf="untest">Borrar ajuste</button>` : '<p class="bal-help">Sin ajustar: ancho de corte de partida</p>'}`;
  }
  function rest() {
    if (!active()) return ''; ask(); const s = q();
    return count() + sec('Prueba de corte', `<p class="bal-beta">${ic('aviso')}Beta: corta primero la prueba.${window.M3D_COMMUNITY && window.M3D_COMMUNITY.feedback ? `<button type="button" class="bal-fb" data-cm="fb">${ic('comentar', 's')}<span>Enviar opinión</span></button>` : ''}</p>${test()}`, 'bal-card')
      + sec('', `<button type="button" class="s-link" data-lf="colors" aria-expanded="${T.colors}">${T.colors ? 'Ocultar colores' : 'Colores'}</button>${T.colors ? `<ul class="bal-by">${COLORS.map(([c, a, b]) => `<li><span style="white-space:nowrap"><i aria-hidden="true" style="display:inline-block;width:14px;height:14px;border-radius:3px;border:1px solid #fff8;vertical-align:-2px;margin-right:8px;background:${c}"></i>${a}</span><b style="white-space:normal;text-align:right">${b}</b></li>`).join('')}</ul>` : ''}
        <button type="button" class="s-link" data-lf="more" aria-expanded="${T.more}">${T.more ? 'Ocultar opciones' : 'Más opciones'}</button>${T.more ? `<label class="s-inline"><span class="u-lab"${tip('El láser no corta en diagonal. El canal ahorra el cúter y deja bien las esquinas, pero la bisagra queda más floja.')}>Biseles</span> <select id="lf-bevel" data-lff="bevel"><option value="hand" ${s.bevel === 'hand' ? 'selected' : ''}>Con cúter</option><option value="channel" ${s.bevel === 'channel' ? 'selected' : ''}>Canal del láser</option></select></label><button type="button" class="s-wide" data-lf="dxf" ${good() && !bare() ? '' : 'disabled'}>${ic('bajar', 's')}<span>Descargar DXF</span></button>` : ''}`)
      + (phone ? `<p class="s-help">Los programas de láser son de computador.</p>${window.M3D_COMMUNITY ? '<button type="button" class="s-wide" data-s="topc">' + ic('computador', 's') + '<span>Mandar a mi computador</span></button>' : ''}` : '');
  }

  // ------------------------------------------------------------------ descargas
  const GET = { svg: ['svg?kind=sheets', 'foamboard_laser_svg.zip', 'los archivos para la láser'], dxf: ['dxf?kind=sheets', 'foamboard_laser_dxf.zip', 'los archivos para la láser'], test: ['svg?kind=test', 'foamboard_prueba_svg.zip', 'la prueba'] };
  const getting = new Set();
  const body = () => { const s = q(), d = P.design(); return { ...d, foam: { ...d.foam, laser: { machine: s.machine, bed: s.bed, board: saved().board || d.foam.sheet, bevel: s.bevel, ...(coupon() ? { coupon: coupon() } : {}) } } }; };
  async function get(kind, btn) {
    const g = GET[kind]; if (!g || getting.has(kind)) return { ok: false }; getting.add(kind);
    const label = btn ? btn.innerHTML : '', name = `${slug(P.design().name)}_${g[1]}`;
    if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spin sm"></span> Preparando…'; } status(`Preparando ${g[2]}…`, 'busy');
    try {
      const r = await fetch(`/api/plane/laser/foam/${g[0]}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body()) });
      if (!r.ok) { const m = await errText(r); if (r.status === 400) { err = m; setTimeout(() => active() && paint(true), 0); } throw new Error(m); }      // (400: algo que la persona puede arreglar; se queda en el panel)
      const blob = await r.blob(); download(blob, name); status(`Descargado: ${name} (${fmt(blob.size / 1024)} KB)`);
      toast(kind === 'test' ? 'Prueba descargada. Lee primero el LEEME.' : 'Archivos descargados. Corta primero la prueba.', 'ok', 5000);
      return { ok: true, name, size: blob.size };
    } catch (e) { toast(`No se pudo descargar: ${e.message || e}`, 'err', 8000); status('No se pudo descargar', 'err'); return { ok: false, error: String(e.message || e) }; } finally { getting.delete(kind); if (btn && btn.isConnected) { btn.disabled = false; btn.innerHTML = label; } }
  }

  // ------------------------------------------------------------------ botones y campos
  function answer() {
    const c = coupon(), v = num(T.row ?? (c && c[1])), s = T.slot ?? (c && c[0]);
    if (v != null && v >= DATA.coupon.row_min && v <= DATA.coupon.row && s) { write({ coupons: { ...q().coupons, [thick()]: [s, v] } }); T.row = T.slot = null; }
    paint(true);
  }
  document.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('[data-lf]'); if (!b || b.disabled) return; const a = b.dataset.lf;
    if (a === 'go') { P.simple.ui('simple'); P.simple.stage(2); if (!active()) P.simple.act('how', 'laser'); return; }      // desde Avanzado
    if (a === 'test' || a === 'dxf') get(a, b); else if (a === 'slot') { T.slot = b.dataset.v; answer(); } else if (a === 'again') { ask(true); paint(true); }
    else if (a === 'untest') { const { [thick()]: _x, ...r } = q().coupons; write({ coupons: r }); T.row = T.slot = null; paint(true); }
    else if (a === 'more') { T.more = !T.more; paint(true); } else if (a === 'colors') { T.colors = !T.colors; paint(true); }
  });
  document.addEventListener('input', (e) => { if (e.target.dataset && e.target.dataset.lff === 'row') T.row = e.target.value; });
  // un campo se da por cambiado al tocar OTRO botón: si se repinta en ese momento, el toque se pierde. Se espera a que el dedo se levante
  let down = false; addEventListener('pointerdown', () => { down = true; }, true); for (const ev of ['pointerup', 'pointercancel']) addEventListener(ev, () => { down = false; }, true);
  document.addEventListener('change', (e) => {
    const t = e.target, f = t.dataset && t.dataset.lff; if (!f) return;
    const go = () => {
      if (down) { setTimeout(go, 40); return; }
      if (f === 'row') { answer(); return; }
      if (f === 'bevel') write({ bevel: t.value });
      else {
        const board = saved().board || foam().sheet;
        if (f === 'machine') { write({ machine: t.value, coupons: {} }); T.row = T.slot = null; }                          // otra máquina: lo que se midió con la de antes ya no vale
        else { const B = [...q().bed], n = num(t.value); if (n != null) B[+f.slice(4)] = Math.round(Math.min(DATA.bed[1], Math.max(DATA.bed[0], n))); write({ bed: B }); }
        use(board);
      }
      paint(true);
    };
    setTimeout(go, 30);
  });
  return { option, top, rest, how, view, sheet, sync, get, ready: () => good() > 0 && !bare(), state: () => ({ ...q(), on: active(), tile: saved().tile, plan: plan && plan.sheets.length, over: over().length }), $ };
}
