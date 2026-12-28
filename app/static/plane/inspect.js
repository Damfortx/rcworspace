// Taller de aviones RC — clic en una pieza: resaltado + tarjeta con su información (medidas, peso, material, tiempo, juntas, largueros,
// costillas y cómo imprimirla), globo con el nombre al pasar el ratón y botones «Ver sola», «Ver en la cama», «Ocultar» y «Medir».
// Usa los datos del servidor (pieces[].info) si llegan; si no, los calcula aquí con las mismas reglas (marcados como aproximados).
import { THREE, hex, GROUP_LABEL } from './view3d.js?v=6';
import { pieceJoints, pieceRibs, pieceSpars } from './prevfeat.js?v=3';
import { esc, fmt } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip as help } from './tips.js?v=1';

const MAT = { pla: 'PLA', lwpla: 'LW-PLA', petg: 'PETG' };
const DENS = { pla: 1.24, lwpla: 0.8, petg: 1.27 };
const SURF = ['wing', 'wing2', 'wing3', 'htail', 'vtail'];
const CTRL = new Set(['aileron', 'elevator', 'rudder', 'elevon', 'flap', 'flaperon']);
const FEAT_TXT = { rib: 'costilla', spar: 'tubo del larguero', joint: 'junta', socket: 'hueco de la junta', hole: 'agujero', hinge: 'bisagra', firewall: 'cortafuegos', servo: 'hueco del servo', bore: 'agujero del larguero' };
export const fmtMin = (m) => { m = Math.max(1, Math.round(m)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`; };
const dimsTxt = (a) => (Array.isArray(a) && a.length === 3 ? a.map((v) => fmt(v)).join(' × ') + ' mm' : '—');

function orientText(pc) {
  const g = pc.group, id = pc.id || '';
  if (/_key$/.test(id)) return 'Tumbada de plano (es corta y fina): sin soportes.';
  if (g === 'wing' || g === 'wing2' || g === 'wing3' || g === 'htail') return pc.flat ? 'Tumbada: de pie no cabe en tu impresora (puede necesitar soportes bajo el borde de ataque).'
    : `De pie sobre la cara del corte más cercana al centro (sin soportes)${pc.diag ? ', girada en diagonal sobre la cama' : ''}.`;
  if (g === 'vtail') return 'De pie sobre su base (sin soportes).';
  if (CTRL.has(g)) return 'De pie sobre su extremo interior (sin soportes).';
  if (g === 'spoiler') return 'Tumbada sobre su cara de dentro (es una tapa fina y curva).';
  if (g === 'fuselage') return 'De pie sobre la cara del corte delantera (sin soportes).';
  if (g === 'hatch') return 'Boca abajo, apoyada en su cara de arriba.';
  if (g === 'winglet') return 'Tumbada sobre su cara plana (sin soportes).';
  if (g === 'pod') return 'Sobre su fondo plano (sin soportes).';
  if (g === 'canopy') return 'De pie sobre su base, en filamento transparente si tienes (a 0,1 mm de capa queda más clara).';
  if (g === 'cowl') return 'Con la cara del cortafuegos sobre la cama y la boca hacia arriba (sin soportes).';
  if (g === 'nacelle') return 'De pie, con la cara del motor sobre la cama; mejor en PETG (aguanta el calor).';
  if (g === 'strut') return 'Tumbada de plano sobre la cama (sin soportes): así las capas van a lo largo y no se parte.';
  if (g === 'wheel') return 'Tumbada de lado. El neumático queda mejor en TPU; en PLA también rueda.';
  if (g === 'float') return 'De pie sobre su corte. Usa 3 perímetros y sella la junta para que no entre agua.';
  if (g === 'gear' || g === 'boom_mount') return 'Sobre su cara más plana, con 4 perímetros: aguanta los aterrizajes.';
  if (g === 'duct') return 'De pie sobre su borde (sin soportes por dentro: el aire necesita paredes lisas).';
  if (g === 'motor_mount') return 'Plana sobre la cama; mejor en PETG (aguanta el calor del motor).';
  return 'Sobre su cara más plana.';
}

const EXTRA_T = { pin: 'Pasador', prop: 'Hélice', motor: 'Motor', edf: 'Turbina eléctrica', wire: 'Alambre de acero', axle: 'Eje de acero', tube: 'Tubo de cola de carbono' };
const EXTRA_NOTE = {
  prop: 'No se imprime: se compra. El disco translúcido marca lo que barre al girar.', motor: 'No se imprime: se atornilla al cortafuegos con 4 tornillos M3.', edf: 'No se imprime: turbina eléctrica (EDF) que se compra con su motor.',
  wire: 'No se imprime: alambre de acero («cuerda de piano») que se dobla con alicates; las medidas están en el LEEME.', axle: 'No se imprime: varilla de acero.', tube: 'No se imprime: tubo de carbono que se compra y se corta a esta medida.',
};

export function createInspector(view, ctx, hooks) {
  const root = view.el, canvas = view.renderer.domElement;
  let sel = null, measureOn = false, lastInfo = null;
  const mk = (cls, id) => { const e = document.createElement('div'); e.className = cls; e.id = id; e.hidden = true; root.append(e); return e; };
  const card = mk('vcard', 'vcard'), tip = mk('vtip', 'vtip'), chip = mk('vchip', 'vchip');
  card.setAttribute('role', 'dialog'); card.setAttribute('aria-label', 'Información de la pieza');

  // ------------------------------------------------------------------ datos de una pieza (servidor si los hay; si no, calculados)
  function info(id) {
    if (!id) return null;
    const d = ctx.getDesign(), pv = (ctx.getPreview() || {}).pieces || [], resp = ctx.getBuilt();
    const real = !!(view.isReal && resp);
    const rp = real ? resp.pieces.find((p) => p.id === id) : null, pp = pv.find((p) => p.id === id);
    if (!rp && !pp) {
      const ex = hooks.extraById(id);
      if (!ex) return null;
      return {
        id, name: ex.name || 'Varilla', extra: true, kind: ex.kind, d: ex.d, length: ex.length, source: real ? 'real' : 'preview',
        notes: EXTRA_NOTE[ex.kind] ? [EXTRA_NOTE[ex.kind], ...(Array.isArray(ex.bends) && ex.bends.length ? [`Dobleces: ${ex.bends.map((b) => (typeof b === 'object' ? `${fmt(b.angle ?? b.deg ?? b[1])}° a ${fmt(b.at ?? b[0])} mm` : `${fmt(b)}°`)).join(', ')}.`] : [])] : [ex.kind === 'pin' ? 'Pasador: trozo de filamento, palillo o varilla de madera de esta medida.' : 'No se imprime: es un tubo de carbono que se compra y se corta a esta medida.'],
      };
    }
    const base = pp || {}, si = (rp && rp.info) || {}, mk2 = (d.print || {}).material || 'pla', rho = DENS[mk2] || 1.24;
    const est = {};
    const dims = si.dims || (rp && rp.bbox ? rp.bbox[1].map((v, k) => v - rp.bbox[0][k]) : base.dims);
    const printSize = si.print_size || (rp && rp.print_size) || base.print_dims;
    const mass = si.mass_g ?? (rp ? rp.mass_g : base.mass_g);
    if (!rp) est.mass = true;
    let volume = si.volume ?? (rp ? rp.volume : null);
    if (volume == null && mass != null) { volume = mass / rho * 1000; est.volume = true; }
    let printMin = si.print_min;
    if (printMin == null && volume != null) { printMin = volume / 7 * 1.15 / 60; est.time = true; }
    const kind = base.kind, seg = base.seg, own = SURF.includes(kind) && base.group === kind && !/_key$/.test(id);
    const st = (d[kind] && d[kind].structure) || {};
    const shell = own && (st.mode === 'shell' || st.mode === 'geodesic');   // (geodésico: las costillas de las juntas; las diagonales, en las notas)
    let ribSt = si.rib_stations;
    if (!Array.isArray(ribSt)) { ribSt = shell && seg ? pieceRibs(d, kind, seg[0], seg[1]) : []; if (shell) est.ribs = true; }
    let spars = si.spars;
    if (!Array.isArray(spars)) { spars = own && seg ? pieceSpars(d, kind, seg[0], seg[1], ctx.getAf, base.side < 0).map((s) => ({ d: s.d, pos: s.pos, length: s.length })) : []; est.spars = true; }
    let joints = si.joints;
    if (!Array.isArray(joints)) { joints = pp ? pieceJoints(d, pv, pp) : []; est.joints = true; }
    const wall = si.wall ?? (shell ? +st.wall : base.group === 'fuselage' || base.group === 'hatch' ? +(d.fuselage || {}).wall : base.group === 'pod' ? +(d.pod || {}).wall || null : null);
    return {
      id, name: (rp || pp).name, group: (rp || pp).group, kind, source: real ? 'real' : 'preview',
      dims, print_size: printSize, volume, mass_g: mass, material: si.material || MAT[mk2] || mk2,
      wall, solid: own && !shell && st.mode !== 'skeleton', ribs: si.ribs ?? ribSt.length, rib_stations: ribSt, spars, joints,
      orientation: si.orientation || orientText(base.group ? base : { ...rp, id }), print_min: printMin,
      fits: rp ? !!rp.fits_bed : base.fits !== false, diag: !!base.diag, flat: !!base.flat,
      warn: (rp && rp.warn) || [], notes: si.notes || base.notes || [], estimated: est,
    };
  }

  // ------------------------------------------------------------------ tarjeta
  function colorOfSel() {
    const g = view.activeGroups().find((x) => x.userData.id === sel);
    return g ? hex(g.userData.color) : '#8b95a5';
  }
  function cardHtml(I) {
    const kv = (k, v, t = '') => `<span>${t ? `<button type="button" class="u-lab"${help(t)}>${k}</button>` : k}</span><b>${v}</b>`;
    const approx = (f) => (f ? ' <small class="muted">≈</small>' : '');
    const solo = hooks.solo() === I.id;
    const btns = `<div class="vbtns">
      <button type="button" class="u-b u-l ${solo ? 'on' : ''}" data-c="solo" aria-pressed="${solo}"${help('Esconde las demás piezas')}>${ic('ver', 's')}${solo ? 'Ver todas' : 'Ver sola'}</button>
      ${I.extra ? '' : `<button type="button" class="u-b u-l" data-c="bed"${help('Cómo va colocada en la impresora')}>${ic('cama', 's')}En la cama</button>`}
      <button type="button" class="u-b u-l" data-c="hide"${help('Para ver las de detrás')}>${ic('ocultar', 's')}Ocultar</button>
      <button type="button" class="u-b u-l ${measureOn ? 'on' : ''}" data-c="measure" aria-pressed="${measureOn}">${ic('regla', 's')}Medir</button></div>`;
    const head = `<div class="vch"><span class="sw" style="background:${colorOfSel()}"></span><b>${esc(I.name)}</b><button type="button" class="u-ib" data-c="close"${help('', { n: 'Cerrar', k: 'Esc' })}>${ic('cerrar')}</button></div>`;
    if (I.extra) {
      return `${head}<div class="vcs">${EXTRA_T[I.kind] || 'Tubo de carbono'} · no se imprime</div>
        <div class="kv2">${kv('Diámetro', `Ø${fmt(I.d, 1)} mm`)}${I.length > 0 ? kv('Largo', `${fmt(I.length)} mm`) : ''}</div>
        ${I.notes.map((n) => `<div class="help">${esc(n)}</div>`).join('')}${btns}`;
    }
    const src = `${GROUP_LABEL[I.group] ? GROUP_LABEL[I.group] + ' · ' : ''}${I.source === 'real' ? 'Pieza terminada' : 'Vista previa · datos aproximados'}`;
    let h = `${head}<div class="vcs">${src}</div><div class="kv2">
      ${kv('Medidas', dimsTxt(I.dims), 'Caja de la pieza montada en el avión: de delante a atrás × de lado a lado × alto')}
      ${kv('Impresa', `${dimsTxt(I.print_size)} ${I.fits ? '<span class="ok">cabe</span>' : '<span class="no">no cabe</span>'}`, 'Tamaño en la postura de impresión: ancho × fondo × alto')}
      ${kv('Peso', `${fmt(I.mass_g, 1)} g de ${esc(I.material)}${approx(I.estimated.mass)}`)}
      ${I.print_min != null ? kv('Tiempo', `≈ ${fmtMin(I.print_min)}`, 'Estimado: volumen / 7 mm³ por segundo + 15 % de movimientos') : ''}
      </div>${btns}<div class="kv2 more">
      ${I.volume != null ? kv('Plástico', `${fmt(I.volume / 1000, 1)} cm³${approx(I.estimated.volume)}`) : ''}
      ${I.wall ? kv('Pared', `${fmt(I.wall, 1)} mm`) : I.solid ? kv('Relleno', 'macizo') : ''}
      ${I.ribs ? kv('Costillas', `${I.ribs}${I.rib_stations.length ? ` <small class="muted">(a ${I.rib_stations.map((v) => fmt(v)).join(', ')} mm)</small>` : ''}`) : ''}
      </div>`;
    if (I.spars.length) h += `<div class="vsub">Largueros que la cruzan</div><ul>${I.spars.map((s) => `<li>Ø${fmt(s.d, 1)} mm al ${fmt(s.pos * 100)} % de la cuerda · ${fmt(s.length)} mm de tubo</li>`).join('')}</ul>`;
    if (I.joints.length) h += `<div class="vsub">Juntas</div><ul>${I.joints.map((j) => `<li><b>${esc(j.kind)}</b> con «${esc(j.with)}»${j.at ? ` · ${esc(j.at)}` : ''}${j.len ? ` · ${fmt(j.len)} mm` : ''}${j.clear != null && j.len ? `, holgura ${fmt(j.clear, 2)}` : ''}</li>`).join('')}</ul>`;
    h += `<div class="vsub">Cómo imprimirla</div><div class="help">${esc(I.orientation)}</div>`;
    if (I.notes.length) h += `<div class="vnotes">${I.notes.map((n) => `<div class="u-av info">${ic('info')}<div>${esc(n)}</div></div>`).join('')}</div>`;
    if (I.warn.length) h += `<div class="vwarn">${I.warn.map((n) => `<div class="u-av">${ic('aviso')}<div>${esc(n)}</div></div>`).join('')}</div>`;
    return h;
  }
  function renderCard() {
    const I = sel ? info(sel) : null;
    lastInfo = I;
    card.hidden = !I || !!(hooks.quiet && hooks.quiet());
    if (!card.hidden) { const st = card.scrollTop; card.innerHTML = cardHtml(I); card.scrollTop = st; }
    renderChip();
    if (hooks.updateInsets) hooks.updateInsets();
  }
  function renderChip() {
    const n = hooks.hiddenCount(), so = hooks.solo();
    if (!n && !so) { chip.hidden = true; return; }
    const nm = so ? ((info(so) || {}).name || so) : '';
    chip.innerHTML = so ? `Viendo sola: <b>${esc(nm)}</b> <button type="button" class="u-b u-l" data-c="all">Ver todas</button>`
      : `${n} ${n === 1 ? 'pieza oculta' : 'piezas ocultas'} <button type="button" class="u-b u-l" data-c="all">Mostrar todas</button>`;
    chip.hidden = false;
  }
  card.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-c]');
    if (!b || !sel) return;
    const c = b.dataset.c, id = sel;
    if (c === 'close') select(null);
    else if (c === 'solo') { hooks.toggleSolo(id); renderCard(); }
    else if (c === 'bed') { if (hooks.mode() !== 'bed') hooks.setMode('bed'); requestAnimationFrame(() => hooks.focusBed(id)); }
    else if (c === 'hide') { hooks.hide(id); select(null); }
    else if (c === 'measure') measure(!measureOn);
  });
  chip.addEventListener('click', (e) => { if (e.target.closest('[data-c="all"]')) { hooks.showAll(); renderCard(); renderChip(); } });

  // ------------------------------------------------------------------ cotas («Medir»)
  const mg = new THREE.Group(); mg.name = 'medidas'; view.G.overlay.add(mg);
  function drawMeasure() {
    view.clear(mg);
    const labels = [];
    const obj = measureOn && sel ? hooks.objectFor(sel) : null;
    if (obj) {
      obj.updateWorldMatrix(true, false);
      const box = new THREE.Box3().setFromObject(obj, true);
      if (!box.isEmpty()) {
        const mn = box.min, mx = box.max, sz = box.getSize(new THREE.Vector3()), o = Math.max(6, 0.07 * sz.length()), t = o * 0.35;
        const L = (pts, c, op = 1) => mg.add(view.lineOf(pts, c, op));
        // caja
        const C = [[mn.x, mn.y, mn.z], [mx.x, mn.y, mn.z], [mx.x, mx.y, mn.z], [mn.x, mx.y, mn.z]];
        const T = C.map((p) => [p[0], p[1], mx.z]);
        L([...C, C[0]], 0xffffff, 0.35); L([...T, T[0]], 0xffffff, 0.35);
        for (let k = 0; k < 4; k++) L([C[k], T[k]], 0xffffff, 0.35);
        const y0 = mn.y - o, x1 = mx.x + o;
        // X (de delante a atrás)
        L([[mn.x, y0, mn.z], [mx.x, y0, mn.z]], 0xff7b72); L([[mn.x, mn.y, mn.z], [mn.x, y0 - t, mn.z]], 0xff7b72); L([[mx.x, mn.y, mn.z], [mx.x, y0 - t, mn.z]], 0xff7b72);
        labels.push({ html: `X ${fmt(sz.x, 1)} mm`, cls: 'mlbl mx', pos: [(mn.x + mx.x) / 2, y0, mn.z] });
        // Y (de lado a lado)
        L([[x1, mn.y, mn.z], [x1, mx.y, mn.z]], 0x6fdc8c); L([[mx.x, mn.y, mn.z], [x1 + t, mn.y, mn.z]], 0x6fdc8c); L([[mx.x, mx.y, mn.z], [x1 + t, mx.y, mn.z]], 0x6fdc8c);
        labels.push({ html: `Y ${fmt(sz.y, 1)} mm`, cls: 'mlbl my', pos: [x1, (mn.y + mx.y) / 2, mn.z] });
        // Z (alto)
        L([[x1, y0, mn.z], [x1, y0, mx.z]], 0x79b8ff); L([[mx.x, mn.y, mx.z], [x1 + t, y0 - t, mx.z]], 0x79b8ff);
        labels.push({ html: `Z ${fmt(sz.z, 1)} mm`, cls: 'mlbl mz', pos: [x1, y0, (mn.z + mx.z) / 2] });
      }
    }
    view.setLabelSet('measure', labels);
    view.req();
  }
  function measure(on) {
    if (on != null) measureOn = !!on;
    drawMeasure(); renderCard();
    return measureOn;
  }

  // ------------------------------------------------------------------ seleccionar
  function markRows() {
    document.querySelectorAll('.pi[data-pid]').forEach((r) => r.classList.toggle('sel', r.dataset.pid === sel));
  }
  function select(id, opts = {}) {
    sel = id || null;
    view.select(sel);
    if (sel && opts.from !== 'layers') hooks.layerPiece(sel);
    renderCard(); drawMeasure(); markRows();
    return sel;
  }
  function refresh() {
    if (sel && !info(sel)) { select(null); return; }
    renderCard(); drawMeasure(); markRows();
  }
  view.on('exploded', () => { if (measureOn) drawMeasure(); });

  // ------------------------------------------------------------------ ratón: globo al pasar, clic = elegir
  const cutting = () => root.classList.contains('cutting');
  let raf = 0, lastEv = null, downAt = null;
  function hoverNow() {
    raf = 0;
    const e = lastEv;
    if (!e || cutting() || e.buttons) { tip.hidden = true; view.setHover(null); return; }
    const h = view.pick(e);
    view.setHover(h ? h.id : null);
    if (!h) { tip.hidden = true; return; }
    const I = info(h.id);
    if (!I) { tip.hidden = true; return; }
    tip.innerHTML = `<b>${esc(I.name)}</b>${h.feat && FEAT_TXT[h.feat] ? ` <span class="muted">· ${FEAT_TXT[h.feat]}</span>` : ''}${I.id === sel ? '' : '<small>clic para ver sus datos</small>'}`;
    const r = root.getBoundingClientRect();
    tip.hidden = false;
    tip.style.left = Math.min(r.width - tip.offsetWidth - 8, e.clientX - r.left + 14) + 'px';
    tip.style.top = Math.max(4, e.clientY - r.top - tip.offsetHeight - 10) + 'px';
  }
  canvas.addEventListener('pointermove', (e) => { lastEv = e; if (!raf) raf = requestAnimationFrame(hoverNow); });
  canvas.addEventListener('pointerleave', () => { lastEv = null; tip.hidden = true; view.setHover(null); });
  canvas.addEventListener('pointerdown', (e) => { downAt = [e.clientX, e.clientY, e.button]; tip.hidden = true; });
  canvas.addEventListener('pointerup', (e) => {
    if (!downAt) return;
    const moved = Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]), btn = downAt[2];
    downAt = null;
    if (moved > 5 || btn !== 0 || cutting()) return;
    const h = view.pick(e);
    select(h ? h.id : null);
  });
  // lista de piezas del panel izquierdo: clic = lo mismo que clic en la pieza
  const body = document.querySelector('#step-body');
  if (body) {
    body.addEventListener('click', (e) => {
      const row = e.target.closest('.pi[data-pid]');
      if (row && !e.target.closest('button, input, select, a')) select(row.dataset.pid === sel ? null : row.dataset.pid);
    });
    let mt = 0;
    new MutationObserver(() => { cancelAnimationFrame(mt); mt = requestAnimationFrame(markRows); }).observe(body, { childList: true, subtree: true });
  }
  // Esc = quitar la selección (antes que los demás atajos de la página)
  addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !sel) return;
    const t = e.target, tag = t && t.tagName;
    if ((tag === 'INPUT' && !/^(range|checkbox|button)$/.test(t.type)) || tag === 'TEXTAREA' || tag === 'SELECT') return;
    const dlg = document.querySelector('dialog[open]');
    if (dlg) return;
    select(null);
    e.stopImmediatePropagation(); e.preventDefault();
  }, true);

  return { select, selected: () => sel, info, refresh, measure, hooks, get last() { return lastInfo; } };
}
