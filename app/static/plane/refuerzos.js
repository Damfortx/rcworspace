// Taller de aviones RC — editor de refuerzos en 2D (anexo del visor §D):
//  · perfil de la raíz con los largueros como círculos (arrastrar para moverlos, Ø en un desplegable, ＋ / ✕, aviso si no caben);
//  · tira en planta de la semiala con las costillas (clic = añadir / quitar) y los cortes; «Automáticas cada N mm».
// Al pasar el ratón por una costilla se llama a api.ribHover(kind, y) para resaltarla también en el 3D.
import { zAt } from './airfoil.js?v=2';
import { surf, chordAt, xleAt, sectionRes, ribStations, cutsOf, ctrlParams, ctrlList, axisLen, getPath, clamp, isFW, sectionRing } from './geom.js?v=3';
import { motorInfo } from './tailless.js?v=2';
import { esc, fmt } from './ui.js?v=1';
import { ic } from './icons.js?v=1';
import { tip as help } from './tips.js?v=1';
import { isStraight, isOnePiece, sparLine as straightLine, sparThrough } from './mandos.js?v=1';
import { SPAR_KINDS, SPAR_ORDER, sparKindOf, setSparKind, ctrlHex, SPOILER_W, modeOf } from './controls.js?v=1';   // anexo 3: tipos de larguero, varios mandos

export const SPAR_DS = [3, 4, 5, 6, 8, 10];
const TUBE_WALL = 1.2;                         // pared del tubo impreso alrededor del larguero (regla del anexo §D)
const r1 = (v) => Math.round(v * 10) / 10;

// ------------------------------------------------------------------ perfil con largueros
function sparFit(d, kind, sp, getAf) {
  const S = surf(d, kind), end = kind === 'wing' && isFW(d) ? clamp(+sp.end || 1, 0.05, 1) : 1, sk = sparKindOf(sp);
  // tubo / varilla: Ø + 2 paredes; pletina (ranura del 60 % del espesor) y viga impresa (de piel a piel): basta un mínimo de espesor
  if (isStraight(d, kind, sp)) { const y = straightLine(d, kind, sp, getAf).y; return { ok: y >= 15, need: (+sp.d || 0) + 2 * TUBE_WALL, th: 0, t: 0, where: 'en el centro', reach: y }; }
  const need = sk === 'strip' || sk === 'printed' ? 2 * TUBE_WALL + 3 : (+sp.d || 0) + 2 * TUBE_WALL;
  let worst = null;
  for (const t of [0, end]) {
    const res = sectionRes(d, kind, t, getAf), c = chordAt(S, t), th = (zAt(res, +sp.pos, 'up') - zAt(res, +sp.pos, 'lo')) * c;
    if (!worst || th < worst.th) worst = { th, t, where: t === 0 ? 'en la raíz' : end < 1 ? `donde termina (${fmt(t * S.L)} mm)` : 'en la punta' };
  }
  return { ok: worst.th >= need, need, ...worst };
}

function profileSvg(d, kind, getAf, hot = -1) {
  const S = surf(d, kind), s = d[kind], cr = S.cr, res = sectionRes(d, kind, 0, getAf), W = 300, pad = 10, k = (W - 2 * pad) / cr;
  let zmax = -Infinity, zmin = Infinity;
  res.up.forEach((z) => { zmax = Math.max(zmax, z); }); res.lo.forEach((z) => { zmin = Math.min(zmin, z); });
  const spars = s.spars || [];
  const rmax = Math.max(0, ...spars.map((sp) => (+sp.d || 0) / 2 + TUBE_WALL));
  const top = Math.max(zmax * cr, 0) + rmax + 12, H = Math.round((top - Math.min(zmin * cr, 0)) * k + 2 * pad + 6);
  const X = (xa) => pad + xa * cr * k, Z = (zmm) => pad + 12 + (top - 12 - zmm) * k;
  const P = (xa, za) => `${X(xa).toFixed(1)},${Z(za * cr).toFixed(1)}`;
  const xs = res.xs;
  let path = 'M';
  for (let i = xs.length - 1; i >= 0; i--) path += P(xs[i], res.up[i]) + ' ';
  for (let i = 1; i < xs.length; i++) path += P(xs[i], res.lo[i]) + ' ';
  path += 'Z';
  const st = s.structure || {}, shell = st.mode === 'shell' || st.mode === 'geodesic', wall = +st.wall || 0.8;
  let inner = '';
  if (shell) {
    const iu = [], il = [];
    for (let i = 0; i < xs.length; i++) {
      const th = (res.up[i] - res.lo[i]) * cr;
      if (th > 2 * wall + 0.3 && xs[i] > 0.01 && xs[i] < 0.97) { iu.push(`${X(xs[i]).toFixed(1)},${Z(res.up[i] * cr - wall).toFixed(1)}`); il.push(`${X(xs[i]).toFixed(1)},${Z(res.lo[i] * cr + wall).toFixed(1)}`); }
    }
    if (iu.length > 2) inner = `<path class="inner" d="M${iu.join(' ')} L${il.reverse().join(' ')} Z"/>`;
  }
  // bisagras de los mandos (cada una con el color de su tipo; el spoiler es una franja en el extradós)
  let hl = '', lbl = false;
  const seenH = new Set();
  for (const c of ctrlList(d, kind, getAf)) {
    const h = c.hingeAt ? c.hingeAt(0) : c.hinge, col = c.type in { aileron: 1, flap: 1, flaperon: 1, elevon: 1, spoiler: 1 } ? ctrlHex(c.type) : '#f29a3b';
    if (c.te === false) {
      const pts = []; for (let j = 0; j <= 8; j++) { const x = h + SPOILER_W * j / 8; pts.push(`${X(x).toFixed(1)},${(Z(zAt(res, x, 'up') * cr) - 1.5).toFixed(1)}`); }
      hl += `<polyline class="spoil" points="${pts.join(' ')}" style="stroke:${col}"><title>${esc(c.label)} (de ${Math.round(h * 100)} a ${Math.round((h + SPOILER_W) * 100)} % de la cuerda)</title></polyline>`;
      continue;
    }
    const key = Math.round(h * 1000);
    if (seenH.has(key)) continue;
    seenH.add(key);
    hl += `<line class="hinge" x1="${X(h)}" y1="${pad}" x2="${X(h)}" y2="${H - pad}" style="stroke:${col}"><title>Bisagra: ${esc(c.label)}</title></line>${lbl ? '' : `<text class="lbl" x="${X(h) + 3}" y="${H - pad - 2}">bisagra</text>`}`;
    lbl = true;
  }
  const circ = spars.map((sp, i) => {
    const pos = +sp.pos, cx = X(pos), cy = Z(zAt(res, pos, 'mid') * cr), r = (+sp.d || 0) / 2 * k, fit = sparFit(d, kind, sp, getAf), sk = sparKindOf(sp);
    const zu = zAt(res, pos, 'up') * cr, zl = zAt(res, pos, 'lo') * cr, th = zu - zl, f1 = (v) => v.toFixed(1);
    let shape;
    if (sk === 'strip') {                                                // pletina de canto: ranura de d × 60 % del espesor
      const hh = 0.3 * th * k;
      shape = `${shell ? `<rect class="tube" x="${f1(cx - r - TUBE_WALL * k)}" y="${f1(cy - hh - TUBE_WALL * k)}" width="${f1(2 * (r + TUBE_WALL * k))}" height="${f1(2 * (hh + TUBE_WALL * k))}"/>` : ''}<rect class="rod" x="${f1(cx - Math.max(0.8, r))}" y="${f1(cy - hh)}" width="${f1(Math.max(1.6, 2 * r))}" height="${f1(2 * hh)}"/>`;
    } else if (sk === 'printed') {                                       // viga en «I» impresa de piel a piel
      const top = Z(zu - (shell ? wall : 0)), bot = Z(zl + (shell ? wall : 0)), fw2 = Math.max(3, 1.5 * r);
      shape = `<path class="ibeam" d="M${f1(cx - fw2)} ${f1(top)}H${f1(cx + fw2)}M${f1(cx - fw2)} ${f1(bot)}H${f1(cx + fw2)}"/><rect class="rod pr" x="${f1(cx - Math.max(0.8, r))}" y="${f1(top)}" width="${f1(Math.max(1.6, 2 * r))}" height="${f1(Math.max(1, bot - top))}"/>`;
    } else {
      shape = `${shell ? `<circle class="tube" cx="${f1(cx)}" cy="${f1(cy)}" r="${f1(r + TUBE_WALL * k)}"/>` : ''}<circle class="rod" cx="${f1(cx)}" cy="${f1(cy)}" r="${f1(Math.max(1.5, r))}"/>${sk === 'tube' && r > 2.5 ? `<circle class="bore" cx="${f1(cx)}" cy="${f1(cy)}" r="${f1(r * 0.62)}"/>` : ''}`;
    }
    const ly = sk === 'strip' || sk === 'printed' ? Math.min(cy - 0.3 * th * k, Z(zu)) - 5 : cy - r - TUBE_WALL * k - 4;
    return `<g class="spg ${fit.ok ? '' : 'bad'} ${i === hot ? 'hot' : ''}">
      ${shape}
      <text class="lbl c" x="${cx.toFixed(1)}" y="${ly.toFixed(1)}">${i + 1}: ${sk === 'tube' || sk === 'rod' ? 'Ø' : ''}${fmt(sp.d, 1)}${sk === 'strip' ? ' mm' : sk === 'printed' ? ' mm alma' : ''}</text>
      <circle class="hit" data-spdrag="${i}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${Math.max(11, r + 5).toFixed(1)}"><title>Arrastra a izquierda o derecha para mover el larguero ${i + 1}</title></circle></g>`;
  }).join('');
  return { W, H, k, pad, cr, body: `<path class="prof" d="${path}"/>${inner}<line class="chord" x1="${X(0)}" y1="${Z(0)}" x2="${X(1)}" y2="${Z(0)}"/>${hl}${circ}` };
}

export function sparEditorHtml(d, kind, getAf) {
  const s = d[kind], spars = s.spars || [], fw = kind === 'wing' && isFW(d), g = profileSvg(d, kind, getAf);
  const rows = spars.map((sp, i) => {
    const fit = sparFit(d, kind, sp, getAf);
    return `<div class="sprow ${fit.ok ? '' : 'bad'}"><span class="spn">${i + 1}</span>
      <label data-tip="Posición: % de la cuerda desde el borde de ataque"><input type="number" data-sp-pos="${i}" min="8" max="75" step="1" value="${Math.round(+sp.pos * 100)}"><i>%</i></label>
      <label${help(SPAR_KINDS[sparKindOf(sp)].help)}><select data-sp-kind="${i}" class="spk" aria-label="Tipo de larguero">${SPAR_ORDER.map((kk) => `<option value="${kk}" ${kk === sparKindOf(sp) ? 'selected' : ''}>${esc(SPAR_KINDS[kk].short)}</option>`).join('')}</select></label>
      <label data-tip="${sparKindOf(sp) === 'strip' ? 'Grosor de la pletina de carbono' : sparKindOf(sp) === 'printed' ? 'Ancho del alma de la viga impresa' : 'Diámetro del tubo o varilla de carbono'}">${SPAR_KINDS[sparKindOf(sp)].dl}<select data-sp-d="${i}">${[...new Set([...SPAR_KINDS[sparKindOf(sp)].ds, +sp.d])].sort((a, b) => a - b).map((v) => `<option value="${v}" ${v === +sp.d ? 'selected' : ''}>${fmt(v, 1)} mm</option>`).join('')}</select></label>
      ${fw ? `<label data-tip="Hasta dónde llega el tubo (desde el centro)">hasta<select data-sp-end="${i}">${[0.5, 0.6, 0.7, 0.8, 0.9, 1].map((v) => `<option value="${v}" ${Math.abs(v - (+sp.end || 1)) < 1e-6 ? 'selected' : ''}>${Math.round(v * 100)} %</option>`).join('')}${[0.5, 0.6, 0.7, 0.8, 0.9, 1].some((v) => Math.abs(v - (+sp.end || 1)) < 1e-6) ? '' : `<option value="${+sp.end}" selected>${Math.round(+sp.end * 100)} %</option>`}</select></label>` : ''}
      <button type="button" class="u-ib x" data-sp-del="${i}"${help('', { n: 'Quitar este larguero' })}>${ic('cerrar', 's')}</button>
      ${kind === 'vtail' ? '' : `<div style="flex-basis:100%;display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center"><label class="sw"><input type="checkbox" data-sp-line="${i}" ${isStraight(d, kind, sp) ? 'checked' : ''} ${kind === 'htail' && isOnePiece(d) ? 'disabled' : ''}><span class="knob"></span><span class="u-lab"${help('El tubo sale del centro y va recto, sin seguir la flecha del ala. Sin diedro, es uno solo que cruza el avión.')}>Recto</span></label>${fit.ok && fit.reach != null ? `<span class="muted">${sparThrough(d, kind, sp) ? `Un tubo de ${fmt(2 * fit.reach - 2)} mm` : `${fmt(fit.reach)} mm por lado`}</span>` : ''}${fit.ok && fit.reach != null && fit.reach < 0.6 * surf(d, kind).L ? '<div class="help" style="flex-basis:100%">Añade otro inclinado para la parte de fuera.</div>' : ''}</div>`}
      ${fit.ok ? '' : fit.reach != null ? `<div class="spw">No cabe recto: muévelo o usa uno más fino.</div>` : `<div class="spw">No cabe ${fit.where}: hay ${fmt(fit.th, 1)} mm de grueso y necesita ${fmt(fit.need, 1)} mm. Muévelo al 25–35 % o usa uno más fino.</div>`}</div>`;
  }).join('');
  return `<div class="fld speditor" data-spk="${kind}">
    <div class="fl"><label class="u-lab"${help('Arrastra los círculos. Un larguero da rigidez y alinea las piezas al pegar; va mejor donde el perfil es más grueso, al 25–30 %.')}>${{ htail: 'Largueros de la cola', vtail: 'Largueros de la deriva' }[kind] || 'Posición de los largueros'}</label></div>
    <svg class="spsvg" viewBox="0 0 ${g.W} ${g.H}" data-spk="${kind}" data-k="${g.k}" data-pad="${g.pad}" data-cr="${g.cr}">${g.body}</svg>
    <div class="splist">${rows || `<div class="muted small">${kind === 'wing' ? 'Sin largueros: el ala dobla. Añade uno.' : 'Sin largueros'}</div>`}</div>
    <div class="btnrow"><button type="button" class="u-b u-l" data-sp-add="${kind}" ${spars.length >= 3 ? 'disabled' : ''}>${ic('nuevo')}Añadir larguero</button></div>
  </div>`;
}

// ------------------------------------------------------------------ tira en planta con las costillas
function stripGeom(d, kind, getAf) {
  const S = surf(d, kind), L = S.L, ts = [0, ...(S.kink ? [S.kink.t] : []), 1];
  let x0 = Infinity, x1 = -Infinity;
  for (const t of ts) { x0 = Math.min(x0, xleAt(S, t)); x1 = Math.max(x1, xleAt(S, t) + chordAt(S, t)); }
  const W = 300, pad = 10, k = Math.min((W - 2 * pad) / L, 150 / Math.max(1, x1 - x0)), H = Math.round((x1 - x0) * k + 2 * pad + 14);
  return { S, L, ts, x0, x1, W, H, k, pad, X: (y) => pad + y * k, Y: (x) => pad + 12 + (x - x0) * k };
}

function stripSvg(d, kind, getAf, hotY = null) {
  const G = stripGeom(d, kind, getAf), { S, L, X, Y } = G;
  const le = G.ts.map((t) => `${X(t * L).toFixed(1)},${Y(xleAt(S, t)).toFixed(1)}`), te = G.ts.slice().reverse().map((t) => `${X(t * L).toFixed(1)},${Y(xleAt(S, t) + chordAt(S, t)).toFixed(1)}`);
  let out = `<polygon class="pl" points="${le.join(' ')} ${te.join(' ')}"/>`;
  // mandos (cada uno con el color de su tipo): del borde de fuga, o el spoiler como franja de hinge a hinge + 0,15
  const ctrls = ctrlList(d, kind, getAf), ctrl = ctrls.find((c) => c.te) || null;
  const teX = (y) => xleAt(S, y / L) + chordAt(S, y / L);
  const hX = (c, y) => xleAt(S, y / L) + (c.hingeAt ? c.hingeAt(y / L) : c.hinge) * chordAt(S, y / L);
  const hingeX = (y) => { let x = Infinity; for (const c of ctrls) if (c.te && y > c.sa && y < c.sb) x = Math.min(x, hX(c, y)); return Number.isFinite(x) ? x : teX(y); };
  for (const c of ctrls) {
    const ys = [c.sa, ...G.ts.map((t) => t * L).filter((y) => y > c.sa && y < c.sb), c.sb], col = ctrlHex(c.type);
    const back = (y) => (c.te ? teX(y) : hX(c, y) + SPOILER_W * chordAt(S, y / L));
    const a = ys.map((y) => `${X(y).toFixed(1)},${Y(hX(c, y)).toFixed(1)}`), b = ys.slice().reverse().map((y) => `${X(y).toFixed(1)},${Y(back(y)).toFixed(1)}`);
    out += `<polygon class="cs" points="${a.join(' ')} ${b.join(' ')}" style="fill:${col}38;stroke:${col}99"><title>${esc(c.label)}</title></polygon>`;
  }
  const mi = kind === 'wing' ? motorInfo(d) : null;
  if (mi) {
    const yn = Math.min(L, mi.notchY);
    out += `<rect class="notch" x="${X(0)}" y="${Y(mi.Xn).toFixed(1)}" width="${(yn * G.k).toFixed(1)}" height="${Math.max(0, Y(G.x1) - Y(mi.Xn)).toFixed(1)}"><title>Hueco de la hélice</title></rect>`;
  }
  for (const c of cutsOf(d, kind)) {
    const t = c / L;
    out += `<line class="cut" x1="${X(c).toFixed(1)}" y1="${(Y(xleAt(S, t)) - 4).toFixed(1)}" x2="${X(c).toFixed(1)}" y2="${(Y(xleAt(S, t) + chordAt(S, t)) + 4).toFixed(1)}"><title>Corte a ${fmt(c)} mm</title></line>`;
  }
  for (const sp of d[kind].spars || []) {
    const end = kind === 'wing' && isFW(d) ? clamp(+sp.end || 1, 0.05, 1) : 1, ye = end * L, pos = +sp.pos;
    if (isStraight(d, kind, sp)) { const g = straightLine(d, kind, sp, getAf), Yc = Y(g.A[0]).toFixed(1); out += `<line class="spl" x1="${X(0)}" y1="${Yc}" x2="${X(g.y).toFixed(1)}" y2="${Yc}"/>`; continue; }
    out += `<line class="spl" x1="${X(0)}" y1="${Y(xleAt(S, 0) + pos * chordAt(S, 0)).toFixed(1)}" x2="${X(ye).toFixed(1)}" y2="${Y(xleAt(S, end) + pos * chordAt(S, end)).toFixed(1)}"/>`;
  }
  const manual = Array.isArray((d[kind].structure || {}).rib_stations);
  for (const y of ribStations(d, kind)) {
    const t = y / L, inCS = ctrl && ctrls.some((c) => c.te && y > c.sa && y < c.sb), xe = inCS ? hingeX(y) : xleAt(S, t) + chordAt(S, t);
    out += `<line class="rib ${manual ? 'man' : 'auto'} ${hotY != null && Math.abs(hotY - y) < 0.01 ? 'hot' : ''}" x1="${X(y).toFixed(1)}" y1="${Y(xleAt(S, t)).toFixed(1)}" x2="${X(y).toFixed(1)}" y2="${Y(xe).toFixed(1)}"/>`;
  }
  out += `<text class="lbl" x="${X(0)}" y="${G.pad + 7}">centro</text><text class="lbl e" x="${X(L)}" y="${G.pad + 7}">${kind === 'vtail' ? 'arriba' : 'punta'} · ${fmt(L)} mm</text>`;
  out += `<line class="ghost" x1="-10" y1="0" x2="-10" y2="${G.H}"/><text class="lbl gtxt" x="-100" y="${G.H - 2}"></text>`;
  return { G, body: out };
}

export function ribStripHtml(d, kind, getAf) {
  const st = d[kind].structure || {}, manual = Array.isArray(st.rib_stations), n = ribStations(d, kind).length;
  const { G, body } = stripSvg(d, kind, getAf);
  const side = kind === 'vtail' ? 'en total' : 'por lado';
  return `<div class="fld ribeditor" data-rbk="${kind}">
    <div class="fl"><label class="u-lab"${help('Toca el dibujo para añadir o quitar una. Pon más cerca del centro que de la punta. En los cortes (línea discontinua) la costilla va incluida.')}>${{ htail: 'Costillas de la cola', vtail: 'Costillas de la deriva' }[kind] || 'Costillas'}</label></div>
    <svg class="rbsvg" viewBox="0 0 ${G.W} ${G.H}" data-rbk="${kind}">${body}</svg>
    <div class="rbinfo">${manual ? `<b>${n}</b> ${side}, a mano` : `<b>${n}</b> ${side}, cada ${fmt(st.rib_spacing || 70)} mm`}</div>
    <div class="btnrow">${manual ? `<button type="button" class="u-b u-l" data-rb-auto="${kind}"${help('Las reparte según la separación')}>${ic('automatico', 's')}Automáticas</button>` : ''}<button type="button" class="u-b u-t" data-rb-clear="${kind}" ${n ? '' : 'disabled'}>Quitar todas</button></div>
  </div>`;
}

// ------------------------------------------------------------------ eventos (delegados en el panel; una sola vez)
/* api = { design(): diseño actual, getAf(id), commit(), update(): redibuja 3D, rerender(): redibuja el paso, ribHover(kind, y|null), status(msg) } */
export function bindReinforce(root, api) {
  let drag = null, hotRib = null;
  const svgPt = (svg, ev) => { const p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY; return p.matrixTransform(svg.getScreenCTM().inverse()); };
  const sparsOf = (kind) => { const d = api.design(); if (!Array.isArray(d[kind].spars)) d[kind].spars = []; return d[kind].spars; };
  const redrawProfile = (kind, hot = -1) => {
    const svg = root.querySelector(`svg.spsvg[data-spk="${kind}"]`);
    if (svg) svg.innerHTML = profileSvg(api.design(), kind, api.getAf, hot).body;
  };
  const redrawStrip = (kind) => {
    const svg = root.querySelector(`svg.rbsvg[data-rbk="${kind}"]`);
    if (svg) svg.innerHTML = stripSvg(api.design(), kind, api.getAf, hotRib && hotRib.kind === kind ? hotRib.y : null).body;
  };
  const done = (msg) => { api.commit(); api.update(); api.rerender(); if (msg) api.status(msg); };

  root.addEventListener('pointerdown', (ev) => {
    const h = ev.target.closest && ev.target.closest('[data-spdrag]');
    if (!h || ev.button !== 0) return;
    const svg = h.ownerSVGElement, kind = svg.dataset.spk;
    drag = { svg, kind, i: +h.dataset.spdrag, moved: false };
    try { svg.setPointerCapture(ev.pointerId); } catch { /* puntero sintético */ }
    ev.preventDefault();
  });
  root.addEventListener('pointermove', (ev) => {
    if (drag) {
      const p = svgPt(drag.svg, ev), k = +drag.svg.dataset.k, pad = +drag.svg.dataset.pad, cr = +drag.svg.dataset.cr;
      const pos = Math.round(clamp((p.x - pad) / (k * cr), 0.08, 0.75) * 200) / 200;
      const sp = sparsOf(drag.kind)[drag.i];
      if (sp && sp.pos !== pos) { sp.pos = pos; drag.moved = true; redrawProfile(drag.kind, drag.i); api.update(); }
      return;
    }
    const svg = ev.target.closest && ev.target.closest('svg.rbsvg');
    if (svg) stripHover(svg, ev);
  });
  const endDrag = (ev) => {
    if (!drag) return;
    try { drag.svg.releasePointerCapture(ev.pointerId); } catch { /* ya suelto */ }
    const { kind, i, moved } = drag;
    drag = null;
    if (moved) { const sp = sparsOf(kind)[i]; done(`Larguero ${i + 1} al ${Math.round(sp.pos * 100)} % de la cuerda.`); }
  };
  root.addEventListener('pointerup', endDrag);
  root.addEventListener('pointercancel', endDrag);

  function nearestRib(kind, y, tol) {
    let best = null;
    for (const r of ribStations(api.design(), kind)) if (Math.abs(r - y) <= tol && (!best || Math.abs(r - y) < Math.abs(best - y))) best = r;
    return best;
  }
  function stripHover(svg, ev) {
    const kind = svg.dataset.rbk, d = api.design(), G = stripGeom(d, kind, api.getAf), p = svgPt(svg, ev);
    const y = clamp((p.x - G.pad) / G.k, 0, G.L), near = nearestRib(kind, y, 4 / G.k);
    const ghost = svg.querySelector('.ghost'), txt = svg.querySelector('.gtxt');
    const prev = hotRib && hotRib.kind === kind ? hotRib.y : null;
    if (near != null) {
      if (ghost) { ghost.setAttribute('x1', -10); ghost.setAttribute('x2', -10); }
      if (prev !== near) { hotRib = { kind, y: near }; redrawStrip(kind); api.ribHover(kind, near); }
      const t1 = svg.querySelector('.gtxt');
      if (t1) { t1.textContent = `quitar la costilla de ${fmt(near)} mm`; t1.setAttribute('x', Math.min(G.W - 130, G.X(near) + 4)); }
      return;
    }
    if (txt) txt.textContent = '';
    if (prev != null) { hotRib = null; redrawStrip(kind); api.ribHover(kind, null); }
    const g2 = svg.querySelector('.ghost'), t2 = svg.querySelector('.gtxt');
    const ok = y > 3 && y < G.L - 3;
    if (g2) { g2.setAttribute('x1', ok ? G.X(y) : -10); g2.setAttribute('x2', ok ? G.X(y) : -10); }
    if (t2) { t2.textContent = ok ? `＋ costilla a ${fmt(y)} mm` : ''; t2.setAttribute('x', Math.min(G.W - 110, G.X(y) + 4)); }
  }
  root.addEventListener('mouseout', (ev) => {
    const svg = ev.target.closest && ev.target.closest('svg.rbsvg');
    if (!svg || (ev.relatedTarget && svg.contains(ev.relatedTarget))) return;
    const kind = svg.dataset.rbk;
    const g = svg.querySelector('.ghost'), t = svg.querySelector('.gtxt');
    if (g) { g.setAttribute('x1', -10); g.setAttribute('x2', -10); }
    if (t) t.textContent = '';
    if (hotRib && hotRib.kind === kind) { hotRib = null; redrawStrip(kind); api.ribHover(kind, null); }
  });

  root.addEventListener('click', (ev) => {
    const svg = ev.target.closest && ev.target.closest('svg.rbsvg');
    if (svg) {
      const kind = svg.dataset.rbk, d = api.design(), G = stripGeom(d, kind, api.getAf), p = svgPt(svg, ev);
      const y = clamp((p.x - G.pad) / G.k, 0, G.L), near = nearestRib(kind, y, 4 / G.k), st = d[kind].structure;
      const list = Array.isArray(st.rib_stations) ? st.rib_stations.map(Number) : ribStations(d, kind);
      if (near != null) {
        st.rib_stations = list.filter((v) => Math.abs(v - near) > 0.01);
        hotRib = null; api.ribHover(kind, null);
        done(`Costilla quitada (${fmt(near)} mm)`);
      } else if (y > 3 && y < G.L - 3) {
        st.rib_stations = [...list, r1(y)].sort((a, b) => a - b);
        done(`Costilla añadida a ${fmt(y)} mm del ${kind === 'vtail' ? 'pie' : 'centro'}.`);
      }
      return;
    }
    const b = ev.target.closest && ev.target.closest('button');
    if (!b || b.disabled) return;
    const d = api.design();
    if (b.dataset.spAdd) {
      const arr = sparsOf(b.dataset.spAdd);
      if (arr.length >= 3) return;
      const last = arr[arr.length - 1];
      const sp = { pos: last ? Math.min(0.65, +last.pos + 0.25) : 0.28, d: last ? Math.min(+last.d, last.pos > 0.4 ? +last.d : 4) : 6 };
      if (b.dataset.spAdd === 'wing' && isFW(d)) sp.end = last ? +last.end || 0.9 : 0.9;
      arr.push(sp);
      done(`Larguero ${arr.length} añadido`);
    } else if (b.dataset.spDel != null) {
      const kind = b.closest('[data-spk]').dataset.spk;
      sparsOf(kind).splice(+b.dataset.spDel, 1);
      done('Larguero quitado');
    } else if (b.dataset.rbAuto) {
      d[b.dataset.rbAuto].structure.rib_stations = null;
      done('Costillas automáticas');
    } else if (b.dataset.rbClear) {
      d[b.dataset.rbClear].structure.rib_stations = [];
      done('Quedan las costillas de las juntas');
    }
  });
  root.addEventListener('change', (ev) => {
    const t = ev.target, box = t.closest && t.closest('[data-spk]');
    if (!box || !t.matches('[data-sp-pos], [data-sp-d], [data-sp-end], [data-sp-kind], [data-sp-line]')) return;
    if (t.dataset.spLine != null) { const q = sparsOf(box.dataset.spk)[+t.dataset.spLine]; if (!q) return; if (t.checked) q.line = 'straight'; else delete q.line; done(t.checked ? 'Larguero recto.' : 'El larguero sigue la forma del ala.'); return; }
    const sp = sparsOf(box.dataset.spk)[+(t.dataset.spPos ?? t.dataset.spD ?? t.dataset.spEnd ?? t.dataset.spKind)];
    if (!sp) return;
    if (t.dataset.spKind != null) { const r = setSparKind(api.design(), box.dataset.spk, +t.dataset.spKind, t.value); done(r.msg); return; }   // (anexo 3 §A.4)
    if (t.dataset.spPos != null) sp.pos = clamp((parseFloat(t.value) || 28) / 100, 0.08, 0.75);
    else if (t.dataset.spD != null) sp.d = +t.value;
    else sp.end = clamp(+t.value, 0.05, 1);
    done();
  });
}

// anillos (contorno 3D) de una costilla, para resaltarla en la vista: [[x,y,z]…] (y su espejo en el ala y la cola)
export function ribRings(d, kind, y, getAf) {
  if (y == null) return [];
  const L = axisLen(d, kind), st = clamp(y, 0, L), out = [sectionRing(d, kind, st, getAf)];
  if (kind !== 'vtail') out.push(sectionRing(d, kind, st, getAf, true));
  return out;
}
export { getPath };
