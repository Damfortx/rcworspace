// Taller de aviones RC — visor de PLANOS 2D para foamboard (anexo 5 §C): las planchas lado a lado con sus piezas (SVG a escala en mm),
// zoom con la rueda, arrastrar para mover, doble clic = encajar; leyenda de líneas con casillas; al pasar el ratón se resalta la pieza
// y su nombre; clic = tarjeta con medidas, cantidad y dónde va. Formato de los datos: respuesta de POST /api/plane/foam.
import { ic } from './icons.js?v=1';
import { tip as ayuda } from './tips.js?v=1';
import { esc, fmt, lsGet, lsSet } from './ui.js?v=1';
import { LINES } from './foamgeo.js?v=4';

const LS_LEG = 'mech3d.plane.planslegend';
const SNS = 'http://www.w3.org/2000/svg';
const SHEET_GAP = 70;                    // mm entre planchas
const LINE_TXT = { cut: ['corte', 'cortes'], score: ['corte hasta el papel', 'cortes hasta el papel'], bfold: ['línea de tira', 'líneas de tira'], bevel: ['bisel', 'biseles'], remove: ['zona rayada', 'zonas rayadas'], ref: ['referencia', 'referencias'], engrave: ['marca', 'marcas'], hole: ['corte por dentro', 'cortes por dentro'], out: ['corte por fuera', 'cortes por fuera'] };
// qué enseña el visor según cómo se haga el avión. Sin llamar a setKind() es el de foamboard, como siempre
const KINDS = {
  foam: { t: 'Planos', note: '', lines: (l) => !l.only, pdf: 'PDF', pdfT: 'Planos a tamaño real, para imprimir', d3: 'El avión hecho de placas' },
  balsa: { t: 'Planchas', note: 'Orden de la láser: marcar, cortar por dentro, cortar por fuera.', lines: (l) => l.only === 'balsa' || l.k === 'ref' || l.k === 'text', pdf: 'Archivos', pdfT: 'Archivos para cortar', d3: 'La estructura en 3D' },
};

export function createPlansView(root, hooks = {}) {
  const mk = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const box = mk('div', 'plans'); box.id = 'plans'; box.hidden = true;
  box.innerHTML = `
    <div class="pl-bar">
      <b class="pl-t">Planos</b><span class="pl-sum" id="pl-sum"></span><span class="grow"></span>
      <select id="pl-sheet" aria-label="Plancha"></select>
      <button data-pl="tiles" hidden type="button">Mosaico</button>
      <button data-pl="expand" type="button" class="u-ib"${ayuda('', { n: 'Ampliar' })}>${ic('escala')}</button>
      <span class="pl-zoom" id="pl-zoom" title="Escala en pantalla"></span>
      <button type="button" data-pl="zout" class="u-ib"${ayuda('', { n: 'Alejar' })}>${ic('alejar')}</button><button type="button" data-pl="zin" class="u-ib"${ayuda('', { n: 'Acercar' })}>${ic('acercar')}</button>
      <button type="button" data-pl="fit" class="u-ib"${ayuda('Todas las planchas a la vista', { n: 'Encajar' })}>${ic('encuadrar')}</button>
      <button type="button" data-pl="3d" class="pl-3d" data-tip="El avión hecho de placas">${ic('iso', 's')}<span>Ver en 3D</span></button>
      <button type="button" data-pl="pdf" class="pl-pdf" data-tip="Planos a tamaño real, para imprimir">${ic('bajar', 's')}<span>PDF</span></button>
    </div>
    <div class="pl-stage" id="pl-stage"><svg id="pl-svg" xmlns="${SNS}" aria-label="Planchas con las piezas para cortar"></svg>
      <div class="pl-empty" id="pl-empty" hidden></div></div>
    <div class="pl-legend" id="pl-legend"></div>
    <div class="pl-card" id="pl-card" hidden></div>
    <div class="pl-tip" id="pl-tip" hidden></div>
    <div class="pl-note" id="pl-note" hidden></div>`;
  root.append(box);
  const $ = (q) => box.querySelector(q);
  const svg = $('#pl-svg'), stage = $('#pl-stage'), tip = $('#pl-tip'), card = $('#pl-card'), note = $('#pl-note'), empty = $('#pl-empty');
  const expandido = (b, on) => { const t = on ? 'Reducir' : 'Ampliar'; b.dataset.tn = t; b.setAttribute('aria-label', t); b.classList.toggle('on', on); };
  let kind = 'foam', LN = LINES.filter(KINDS.foam.lines);
  const gapOf = () => (kind === 'balsa' ? 34 : SHEET_GAP), labOf = (W) => (kind === 'balsa' ? Math.min(26, ...data.sheets.map((s, i) => 1.75 * s.w / nameOf(s, i).length)) : Math.max(14, Math.min(40, W / 60)));
  // en balsa, cada plancha se llama por su madera: «5 · Balsa 2 mm» (el tramo sólo importa en la etiqueta entera)
  const nameOf = (s, i) => (kind === 'balsa' && s.label ? `${i + 1} · ${s.short || s.label.split(' · ')[0]}` : `Plancha ${i + 1}`);
  const legend = Object.fromEntries(LINES.map((l) => [l.k, true]));
  const saved = lsGet(LS_LEG, {}) || {};
  for (const k of Object.keys(legend)) if (typeof saved[k] === 'boolean') legend[k] = saved[k];

  let data = null, open = false, view = { x: 0, y: 0, s: 1 }, bounds = null, hiId = null, selId = null, fitted = false, meta = {};
  let sheetX = [], sheetY = [], cols = 0, sig = '';                  // posición de cada plancha en el dibujo (en filas si caben mejor), columnas, firma
  const sigOf = (p) => (p && Array.isArray(p.sheets) ? p.sheets.map((s) => `${+s.w}x${+s.h}`).join(',') : '');
  // cuántas columnas de planchas aprovechan mejor la pantalla (1 fila con pocas planchas; rejilla con muchas)
  function bestCols() {
    const n = data ? data.sheets.length : 0, w = stage.clientWidth, h = stage.clientHeight - legendPx();   // (el mismo hueco que usa fit)
    if (n < 2 || !w || !(h > 0)) return Math.max(1, n);
    const sw = Math.max(...data.sheets.map((s) => +s.w || 1)), sh = Math.max(...data.sheets.map((s) => +s.h || 1));
    let best = n, bs = 0;
    for (let c = n; c >= 1; c--) {                                    // de una sola fila hacia más filas
      const r = Math.ceil(n / c), W = c * sw + (c - 1) * gapOf(), lab = labOf(W) * 1.6, H = r * (sh + lab) + (r - 1) * gapOf();
      const s = Math.min((w - 52) / W, (h - 52) / H);
      if (s > bs * 1.04) { bs = s; best = c; }                        // (más filas sólo si se ve claramente más grande)
    }
    return best;
  }

  // ------------------------------------------------------------------ leyenda de líneas
  function lineSample(l) {
    if (l.k === 'text') return `<svg width="26" height="12" viewBox="0 0 26 12"><text x="2" y="10" font-size="10" fill="${l.color}" font-family="system-ui">Aa</text></svg>`;
    if (l.k === 'remove') return `<svg width="26" height="12" viewBox="0 0 26 12"><rect x="1" y="2" width="24" height="8" fill="url(#pl-hatch-leg)" stroke="none"/><defs><pattern id="pl-hatch-leg" width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="3" stroke="${l.color}" stroke-width="1"/></pattern></defs></svg>`;
    if (l.k === 'bfold') return `<svg width="26" height="12" viewBox="0 0 26 12"><line x1="1" y1="3" x2="25" y2="3" stroke="${l.color}" stroke-width="1.6" stroke-dasharray="${l.dash}"/><line x1="1" y1="9" x2="25" y2="9" stroke="${l.color}" stroke-width="1.6" stroke-dasharray="${l.dash}"/></svg>`;
    if (l.k === 'num') return `<svg width="26" height="12" viewBox="0 0 26 12"><circle cx="13" cy="6" r="5" fill="#fff" stroke="#222" stroke-width="1"/><text x="13" y="9" font-size="8" text-anchor="middle" font-weight="700" fill="#222" font-family="system-ui">7</text></svg>`;
    return `<svg width="26" height="12" viewBox="0 0 26 12"><line x1="1" y1="6" x2="25" y2="6" stroke="${l.color}" stroke-width="${l.k === 'ref' ? 1.2 : 2}" ${l.dash ? `stroke-dasharray="${l.dash}"` : ''}/>${l.k === 'bevel' ? '<path d="M13 6 l0 -4 m-2 2 l2 -2 l2 2" stroke="#d6332b" fill="none" stroke-width="1.2"/>' : ''}</svg>`;
  }
  let glueOn = false, glueL = null;                                  // capa «pegamento y letras» (foldlab.js); empieza apagada
  let legOpen = lsGet(LS_LEG + 'open', true) !== false;              // la leyenda se puede plegar (no tapa las planchas)
  function renderLegend() {
    $('#pl-legend').classList.toggle('closed', !legOpen);
    $('#pl-legend').innerHTML = `<button type="button" class="pl-lh" data-pl="leg" aria-expanded="${legOpen}">Leyenda <span class="fa">${ic('abajo', 's')}</span></button>${legOpen ? `${LN.map((l) => `<label class="pl-li" title="${esc(l.h)}"><input type="checkbox" data-line="${l.k}" ${legend[l.k] ? 'checked' : ''}>${lineSample(l)}<span>${esc(l.t)}</span></label>`).join('')}
      ${kind === 'balsa' ? '' : `<label class="pl-li pl-gl" title="Dónde se pega cada pieza. Las dos de una unión llevan la misma letra"><input type="checkbox" data-glue ${glueOn ? 'checked' : ''}><i></i>Pegamento y letras</label>`}
      ${KINDS[kind].note ? `<div class="pl-lnote">${KINDS[kind].note}</div>` : ''}` : ''}`;
    for (const l of LINES) svg.classList.toggle('no-' + l.k, !legend[l.k] && LN.includes(l));
  }
  $('#pl-legend').addEventListener('change', (e) => {
    if ('glue' in e.target.dataset) { glueOn = e.target.checked; if (hooks.onGlue) hooks.onGlue(glueOn); return; }
    const k = e.target.dataset.line;
    if (!k) return;
    legend[k] = e.target.checked; lsSet(LS_LEG, legend);
    svg.classList.toggle('no-' + k, !legend[k]);
  });

  // ------------------------------------------------------------------ dibujo
  const sx = (si, x) => sheetX[si] + x;                              // plancha → dibujo (Y hacia abajo)
  const sy = (si, y) => sheetY[si] + +data.sheets[si].h - y;
  const pathD = (si, pts, closed) => pts.map(([x, y], i) => `${i ? 'L' : 'M'}${sx(si, x).toFixed(2)} ${sy(si, y).toFixed(2)}`).join('') + (closed ? 'Z' : '');
  function bevelArrow(si, q) {
    const pts = q.pts;
    if (pts.length < 2) return '';
    // flecha en el centro del bisel, perpendicular, hacia la cara que se bisela (side: +1 izquierda del sentido del trazo, −1 derecha)
    let tot = 0; const seg = [];
    for (let i = 1; i < pts.length; i++) { const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(l); tot += l; }
    let acc = 0, k = 0;
    while (k < seg.length - 1 && acc + seg[k] < tot / 2) { acc += seg[k]; k++; }
    const u = seg[k] ? (tot / 2 - acc) / seg[k] : 0, a = pts[k], b = pts[k + 1] || pts[k];
    const mx = a[0] + (b[0] - a[0]) * u, my = a[1] + (b[1] - a[1]) * u, L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const sd = q.side === -1 ? -1 : 1, nx = -(b[1] - a[1]) / L * sd, ny = (b[0] - a[0]) / L * sd, len = 7;
    const tx = mx + nx * len, ty = my + ny * len, hx = -nx * 2.4, hy = -ny * 2.4, px = -ny * 1.8, py = nx * 1.8;
    return `<path class="ln bevel arw" d="M${sx(si, mx).toFixed(2)} ${sy(si, my).toFixed(2)}L${sx(si, tx).toFixed(2)} ${sy(si, ty).toFixed(2)}M${sx(si, tx + hx + px).toFixed(2)} ${sy(si, ty + hy + py).toFixed(2)}L${sx(si, tx).toFixed(2)} ${sy(si, ty).toFixed(2)}L${sx(si, tx + hx - px).toFixed(2)} ${sy(si, ty + hy - py).toFixed(2)}"/>`;
  }
  const isPaper = (p) => !!p.paper || p.foam === false;            // (plantillas de papel: no se cortan en la espuma)
  const boxArea = (pts) => { let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity; for (const [x, y] of pts) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } return (x1 - x0) * (y1 - y0); };
  let arrowFlag = false;                                             // el servidor marca con «arrow» los biseles que llevan flecha
  const typeOf = (q) => (kind === 'balsa' && q.type === 'cut' ? (q.hole ? 'hole' : 'out') : LINES.some((l) => l.k === q.type) ? q.type : 'ref');
  function partSvg(si, pi, p) {
    const out = [];
    const outline = (p.paths || []).filter((q) => q.type === 'cut' && q.closed && !q.hole && q.pts && q.pts.length > 2).sort((a, b) => boxArea(b.pts) - boxArea(a.pts))[0];
    if (outline) out.push(`<path class="hit" d="${pathD(si, outline.pts, true)}"/>`);
    else if (p.bbox) { const [[x0, y0], [x1, y1]] = p.bbox; out.push(`<rect class="hit" x="${sx(si, x0)}" y="${sy(si, y1)}" width="${x1 - x0}" height="${y1 - y0}"/>`); }
    for (const q of p.paths || []) {
      if (!q || !Array.isArray(q.pts) || !q.pts.length) continue;
      const type = typeOf(q);
      if (type === 'text') {
        const [x, y] = q.pts[0], ang = +q.angle || 0;
        let fs = +q.size > 0 ? +q.size : 8;
        if (p.bbox && q.text) {                                       // que el nombre no se salga de su pieza (letra más pequeña si hace falta)
          const [[bx0, by0], [bx1, by1]] = p.bbox, vert = Math.abs(Math.sin(ang * Math.PI / 180)) > 0.7;
          const avail = (vert ? by1 - by0 : bx1 - bx0) * 0.94;
          fs = Math.max(2, Math.min(fs, avail / (0.58 * String(q.text).length)));
        }
        const X = sx(si, x).toFixed(2), Y = sy(si, y).toFixed(2);
        if (q.role === 'num' && kind !== 'balsa') {                                         // nº de pieza en un círculo (el de la lista y los pasos)
          const r = +q.r > 0 ? +q.r : fs;
          out.push(`<g class="tx nb"><circle cx="${X}" cy="${Y}" r="${r}"/><text x="${X}" y="${Y}" font-size="${+q.size || fs}" text-anchor="middle" dominant-baseline="central"${ang ? ` transform="rotate(${-ang} ${X} ${Y})"` : ''}>${esc(q.text || '')}</text></g>`);
          continue;
        }
        out.push(`<text${kind === 'balsa' ? ' data-no-i18n translate="no"' : ''} class="tx${q.role === 'name' ? ' nm' : ''}" x="${X}" y="${Y}" font-size="${fs}" text-anchor="middle" dominant-baseline="middle"${ang ? ` transform="rotate(${-ang} ${X} ${Y})"` : ''}>${esc(q.text || '')}</text>`);
        continue;
      }
      if (type === 'remove') { out.unshift(`<path class="ln remove${q.what === 'paper' ? ' paper' : ''}" d="${pathD(si, q.pts, true)}"/>`); continue; }   // (debajo de las líneas)
      out.push(`<path class="ln ${type}" d="${pathD(si, q.pts, !!q.closed)}"/>`);
      if (type === 'bevel' && (arrowFlag ? q.arrow : true)) out.push(bevelArrow(si, q));
    }
    return `<g class="pp${isPaper(p) ? ' paper' : ''}" data-id="${esc(p.id)}" data-k="${si}:${pi}">${out.join('')}</g>`;
  }
  function render() {
    if (!data || !Array.isArray(data.sheets) || !data.sheets.length) { svg.innerHTML = ''; bounds = null; return; }
    // planchas en una fila, o en una rejilla si así se ven más grandes (celdas del tamaño de la plancha más grande)
    const selector = $('#pl-sheet');
    const current = selector.value;
    selector.innerHTML='<option value="">Todas</option>'+data.sheets.map((sh,i)=>`<option value="${i}">${esc(nameOf(sh, i))}</option>`).join('');
    if(current && data.sheets[current])selector.value=current;
    cols = bestCols();
    const n = data.sheets.length, cw = Math.max(...data.sheets.map((s) => +s.w || 0)), ch = Math.max(...data.sheets.map((s) => +s.h || 0));
    const nc = Math.min(cols, n), W = nc * cw + (nc - 1) * gapOf();
    const fsLab = labOf(W), rowH = ch + fsLab * 1.6 + gapOf();
    sheetX = data.sheets.map((s, si) => (si % nc) * (cw + gapOf()));
    sheetY = data.sheets.map((s, si) => Math.floor(si / nc) * rowH);
    const H = (Math.ceil(n / nc) - 1) * rowH + ch;
    arrowFlag = data.sheets.some((s) => (s.parts || []).some((p) => (p.paths || []).some((q) => q && q.type === 'bevel' && 'arrow' in q)));
    const parts = [];
    parts.push(`<defs><pattern id="pl-grid" width="50" height="50" patternUnits="userSpaceOnUse"><path d="M50 0H0V50" fill="none" stroke="#e7e3d8" stroke-width="0.6"/></pattern><pattern id="pl-hatch" width="2.2" height="2.2" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="2.2" stroke="#9e61d1" stroke-width="0.35"/></pattern><pattern id="pl-hatch2" width="2.2" height="2.2" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><line x1="0" y1="0" x2="0" y2="2.2" stroke="#9e61d1" stroke-width="0.35"/></pattern></defs>`);
    data.sheets.forEach((s, si) => {
      const ox = sheetX[si], oy = sheetY[si];
      parts.push(`<g class="pl-board" data-board="${si}">`);
      parts.push(`<g class="sheet${s.over ? ' over' : ''}" data-s="${si}"><rect class="sh" x="${ox}" y="${oy}" width="${s.w}" height="${s.h}"/><rect class="shg" x="${ox}" y="${oy}" width="${s.w}" height="${s.h}" fill="url(#pl-grid)"/>
        <text class="shl" x="${ox}" y="${oy - fsLab * 0.55}" font-size="${fsLab}">${kind === 'balsa' ? esc(nameOf(s, si)) : `Plancha ${si + 1} de ${n} · ${fmt(s.w)} × ${fmt(s.h)} mm`}${s.over ? ' · pieza más grande que la plancha' : ''}</text></g>`);
      (s.parts || []).forEach((p, pi) => parts.push(partSvg(si, pi, p)));
      parts.push("</g>");
    });
    const layout=data.print_layout;
    const grid=$('[data-pl="tiles"]');
    grid.hidden=!layout;
    if(layout){
      grid.textContent=`${layout.pages} hojas`;
      grid.title='Reparto en hojas y solapes, sin contar la portada';
      data.sheets.forEach((sh,i)=>{
        const [cols,rows]=layout.tiles[i];
        for(let r=0;r<rows;r++) for(let c=0;c<cols;c++){
          const x=c*(layout.win_w-layout.ov),y=r*(layout.win_h-layout.ov);
          parts.push(`<g class="print-tile" data-board="${i}"><rect x="${sheetX[i]+x}" y="${sheetY[i]+y}" width="${Math.min(sh.w-x,layout.win_w)}" height="${Math.min(sh.h-y,layout.win_h)}"/><text x="${sheetX[i]+x+9}" y="${sheetY[i]+y+26}">${String.fromCharCode(65+r)}${c+1}</text></g>`);
        }
      });
    }
    svg.innerHTML = parts.join('');
    bounds = { x0: -20, y0: -fsLab * 1.6, x1: W + 20, y1: H + 20 };
    drawGlue();
    restyle();
    for(const board of svg.querySelectorAll('[data-board]'))if(selector.value && board.dataset.board!==selector.value)board.style.display='none';
    buildIndex();
  }
  // marcas de pegado: L = [{si, pts, zone, at, letter, color, title}] en mm de la plancha; null = sin capa
  function drawGlue() {
    svg.querySelectorAll('.pg').forEach((g) => g.remove());
    if (!glueL || !data) return;
    data.sheets.forEach((s, si) => {
      const L = glueL.filter((q) => q.si === si);
      if (!L.length) return;
      const g = document.createElementNS(SNS, 'g');
      g.setAttribute('class', 'pg'); g.setAttribute('data-board', si);
      if ($('#pl-sheet').value !== '' && $('#pl-sheet').value !== String(si)) g.style.display = 'none';
      g.innerHTML = L.map((q) => `<path class="${q.zone ? 'z' : ''}" d="${pathD(si, q.pts, q.zone)}" stroke="${q.color}"${q.zone ? ` style="fill:${q.color}"` : ''}/>`).join('')
        + L.map((q) => `<circle cx="${sx(si, q.at[0]).toFixed(1)}" cy="${sy(si, q.at[1]).toFixed(1)}" r="6.5" fill="${q.color}"/><text x="${sx(si, q.at[0]).toFixed(1)}" y="${sy(si, q.at[1]).toFixed(1)}">${esc(q.letter)}</text>`).join('');
      svg.append(g);
    });
  }
  function setGlue(L) { glueL = L || null; glueOn = !!glueL; const c = $('[data-glue]'); if (c) c.checked = glueOn; drawGlue(); }
  const index = mk('div','plan-index');
  box.append(index);
  function buildIndex(){
    index.replaceChildren();
    if (!data) return;
    data.sheets.forEach((sh,i)=>{
      const head=mk('button','',`${esc(nameOf(sh, i))} · ${sh.parts.length} ${kind === 'balsa' && sh.parts.length === 1 ? 'pieza' : 'piezas'}`);
      head.onclick=()=>{$('#pl-sheet').value=String(i);select(null);fitSheet();};
      index.append(head);
      sh.parts.forEach((p,j)=>{
        const [[x,y],[x1,y1]]=p.bbox;
        const b=mk('button','entry',`${p.num ? `<i class="pnum">${+p.num}</i> ` : ''}${esc(p.name || p.id)}<small>${fmt(x1-x)} × ${fmt(y1-y)} mm</small>`);
        b.onclick=()=>{select(p.id,i+':'+j);zoomPart(p.id);};
        index.append(b);
      });
    });
  }
  // ------------------------------------------------------------------ zoom y arrastre (viewBox en mm)
  function applyView() {
    const w = stage.clientWidth || 800, h = stage.clientHeight || 500;
    svg.setAttribute('viewBox', `${view.x.toFixed(2)} ${view.y.toFixed(2)} ${(w / view.s).toFixed(2)} ${(h / view.s).toFixed(2)}`);
    $('#pl-zoom').textContent = `${fmt(view.s * 100 / 3.78, 0)} %`;   // 100 % ≈ tamaño real en una pantalla de 96 ppp
    $('#pl-zoom').title = 'Escala en pantalla. 100 % ≈ tamaño real';
  }
  // rightPx = hueco a la derecha que no se usa (la tarjeta de la pieza)
  function legendPx() { const lg = $('#pl-legend'); return Math.max(0, (lg && lg.offsetHeight ? lg.offsetHeight + 8 : 0) - 16); }   // (que la leyenda no tape las planchas)
  function fit(box2, rightPx = 0) {
    const b = box2 || bounds;
    if(!box2) $('#pl-sheet').value='';
    for(const board of svg.querySelectorAll('[data-board]')){
      const id=$('#pl-sheet').value;
      board.style.display=id!=='' && board.dataset.board!==id?'none':'';
    }
    if (!b) return;
    const bottomPx = box2 ? 0 : Math.min(legendPx(),38);
    const W = stage.clientWidth || 800, h = Math.max(120, (stage.clientHeight || 500) - bottomPx), pad = 26, w = Math.max(120, W - rightPx);
    const s = Math.min((w - 2 * pad) / Math.max(1, b.x1 - b.x0), (h - 2 * pad) / Math.max(1, b.y1 - b.y0));
    view.s = Math.max(0.02, Math.min(40, s));
    view.x = (b.x0 + b.x1) / 2 - w / view.s / 2; view.y = (b.y0 + b.y1) / 2 - h / view.s / 2;
    applyView(); tip.hidden = true;
  }
  function fitSheet(){
    const v=$('#pl-sheet').value;
    if(v==='' || !data?.sheets[v]) return fit();
    const sh=data.sheets[v], x=sheetX[v], y=sheetY[v];
    fit({x0:x,y0:y-24,x1:x+ +sh.w,y1:y+ +sh.h+8});
  }
  $('#pl-sheet').onchange=()=>{select(null);fitSheet();};
  box.addEventListener('keydown',e=>{
    if(e.key==='Escape' && !selId && box.classList.contains('expanded')) $('[data-pl="expand"]').click();
  });
  function zoomAt(k, px, py) {
    const w = stage.clientWidth || 800, h = stage.clientHeight || 500;
    if (px == null) { px = w / 2; py = h / 2; tip.hidden = true; }
    const wx = view.x + px / view.s, wy = view.y + py / view.s;
    view.s = Math.max(0.02, Math.min(40, view.s * k));
    view.x = wx - px / view.s; view.y = wy - py / view.s;
    applyView();
  }
  stage.addEventListener('wheel', (e) => {
    e.preventDefault();
    const r = stage.getBoundingClientRect();
    zoomAt(Math.exp(-Math.sign(e.deltaY) * Math.min(Math.abs(e.deltaY), 120) / 500), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  let drag = null;
  stage.addEventListener('pointerdown', (e) => {
    if (e.button > 2) return;
    drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false, id: e.pointerId };
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', (e) => {
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) > 4) { drag.moved = true; stage.classList.add('grab'); hover(null); }
      if (drag.moved) { view.x = drag.vx - dx / view.s; view.y = drag.vy - dy / view.s; applyView(); }
      return;
    }
    const g = partAt(e);
    hover(g ? g.dataset.id : null, e, g ? g.dataset.k : null);
  });
  stage.addEventListener('pointerup', (e) => {
    const d = drag; drag = null; stage.classList.remove('grab');
    try { stage.releasePointerCapture(e.pointerId); } catch (err) { /* ya liberado */ }
    if (!d || d.moved || e.button !== 0) return;
    const g = partAt(e);
    // balsa: son muchas planchas pequeñas; el primer toque acerca la plancha y el siguiente ya elige la pieza
    if (kind === 'balsa' && $('#pl-sheet').value === '' && data && data.sheets.length > 1) { const q = document.elementFromPoint(e.clientX, e.clientY), bd = q && q.closest && q.closest('#pl-svg [data-board]'); if (bd) { $('#pl-sheet').value = bd.dataset.board; select(null); fitSheet(); return; } }
    select(g ? (g.dataset.id === selId ? null : g.dataset.id) : null, g ? g.dataset.k : null);
  });
  stage.addEventListener('pointerleave', () => { if (!drag) hover(null); });
  stage.addEventListener('dblclick', (e) => { e.preventDefault(); fit(); });
  stage.addEventListener('contextmenu', (e) => e.preventDefault());
  function partAt(e) {
    const el = document.elementFromPoint(e.clientX, e.clientY);
    return el && el.closest ? el.closest('#pl-svg .pp') : null;
  }
  // al cambiar el tamaño: si otra distribución de planchas aprovecha mejor la pantalla, se redibuja y se encaja
  function relayout() { if (data && bestCols() !== cols) { render(); fitted = false; } }
  new ResizeObserver(() => { if (open) { relayout(); if (!fitted || box.classList.contains("expanded")) { fitSheet(); fitted = true; } else applyView(); } }).observe(stage);

  // ------------------------------------------------------------------ resaltado, globo y tarjeta
  function restyle() {
    svg.querySelectorAll('.pp').forEach((g) => { g.classList.toggle('hi', g.dataset.id === hiId); g.classList.toggle('sel', g.dataset.id === selId); });
  }
  function partsById(id) {
    const out = [];
    if (!data) return out;
    data.sheets.forEach((s, si) => (s.parts || []).forEach((p) => { if (p.id === id) out.push({ p, si }); }));
    return out;
  }
  // datos de la pieza (no de una copia): lista «parts» de la respuesta; cantidad y espejo valen para todas sus copias
  const infoOf = (id) => (data && (data.parts || []).find((x) => x.id === id)) || {};
  const qtyOf = (id) => { const I = infoOf(id), list = partsById(id), p = list[0] ? list[0].p : {}; return { q: +I.qty || +p.qty || list.length || 1, mir: !!(I.mirror ?? list.some((x) => x.p.mirror)) }; };
  function hover(id, e, key) {
    if (id !== hiId) { hiId = id; restyle(); if (hooks.onHover) hooks.onHover(id); }
    if (!id || !e) { tip.hidden = true; return; }
    const list = partsById(id), one = (key && list.find(({ si, p }) => `${si}:${data.sheets[si].parts.indexOf(p)}` === key)) || list[0], p = one.p;
    const { q, mir } = qtyOf(id);
    tip.innerHTML = `<b>${esc(p.name)}</b>${q > 1 ? ` <span class="muted">×${q}${mir ? ' (una en espejo)' : ''}</span>` : ''}`;
    const r = box.getBoundingClientRect();
    tip.hidden = false;
    tip.style.left = Math.min(r.width - tip.offsetWidth - 8, e.clientX - r.left + 14) + 'px';
    tip.style.top = Math.max(40, e.clientY - r.top - tip.offsetHeight - 10) + 'px';
  }
  function lineCounts(p) {
    const n = {};
    for (const q of p.paths || []) if (q.type !== 'text') { const k = typeOf(q); n[k] = (n[k] || 0) + 1; }
    return Object.entries(n).filter(([k]) => LINE_TXT[k]).map(([k, c]) => {
      const l = LINES.find((x) => x.k === k);
      return `<span class="pl-chip"><i style="background:${l ? l.color : '#888'}"></i>${c} ${LINE_TXT[k][c === 1 ? 0 : 1]}</span>`;
    }).join('');
  }
  function renderCard() {
    const list = selId ? partsById(selId) : [];
    if (!list.length) { card.hidden = true; return; }
    const one = (selKey && list.find(({ si, p }) => `${si}:${data.sheets[si].parts.indexOf(p)}` === selKey)) || list[0], p = one.p;
    const [[x0, y0], [x1, y1]] = p.bbox || [[0, 0], [0, 0]];
    const info = infoOf(p.id), { q, mir } = qtyOf(p.id);
    const dims = Array.isArray(info.dims) && info.dims.length === 2 ? info.dims.map(Number) : [x1 - x0, y1 - y0];
    const [w, h] = dims[0] >= dims[1] ? dims : [dims[1], dims[0]];
    const where = info.where || p.where || info.desc || p.desc || info.note || p.note || '', how = info.how || p.how || '';
    const sheetsOf = [...new Set(list.map((x) => x.si + 1))];
    const names = [...new Set(list.map((x) => x.p.name))];
    card.innerHTML = `<div class="pl-ch"><b title="${esc(p.name)}">${p.num ? `<i class="pnum">${+p.num}</i> ` : ''}${esc(p.name)}</b><button type="button" class="x" data-pl="close"${ayuda('', { n: 'Cerrar', k: 'Esc' })}>${ic('cerrar')}</button></div>
      <div class="kv2">
        <span>Medidas</span><b>${fmt(w)} × ${fmt(h)} mm</b>
        <span>Cantidad</span><b>${q}${mir && q > 1 ? ' <small>(una en espejo)</small>' : ''}</b>
        ${p.area_mm2 ? `<span>Superficie</span><b>${fmt(p.area_mm2 / 100, 0)} cm² <small class="muted">cada una</small></b>` : ''}
        <span>${sheetsOf.length > 1 ? 'Planchas' : 'Plancha'}</span><b>${sheetsOf.join(', ')}</b>
      </div>
      ${names.length > 1 ? `<div class="pl-where muted">${names.map(esc).join(' · ')}</div>` : ''}
      ${where ? `<div class="pl-sub">Lugar</div><div class="pl-where">${esc(where)}</div>` : ''}
      ${how ? `<div class="pl-sub">Construcción</div><div class="pl-where">${esc(how)}</div>` : ''}
      ${isPaper(p) ? '<div class="pl-where muted">De papel: no se corta en la espuma</div>' : ''}
      <div class="pl-sub">Líneas</div><div class="pl-chips">${lineCounts(p) || '<span class="muted">—</span>'}</div>
      <div class="pl-btns"><button type="button" data-pl="zoompart">${ic('acercar', 's')}<span>Acercar</span></button></div>`;
    card.hidden = false;
  }
  let selKey = null;                                                 // copia elegida («plancha:pieza»), para «Acercar»
  function select(id, key) {
    if (id && !partsById(id).length) id = null;                       // (pieza que ya no está en los planos)
    selId = id || null; selKey = selId ? key || null : null; restyle(); renderCard();
    if (hooks.onSelect) hooks.onSelect(selId);
    return selId;
  }
  function zoomPart(id) {
    let list = partsById(id);
    if (!list.length) return;
    const one = selKey && list.find(({ si, p }) => `${si}:${data.sheets[si].parts.indexOf(p)}` === selKey);
    list = [one || list[0]];
    $('#pl-sheet').value=String(list[0].si);
    let b = null;
    for (const { p, si } of list) {
      const [[x0, y0], [x1, y1]] = p.bbox;
      const r = { x0: sx(si, x0), x1: sx(si, x1), y0: sy(si, y1), y1: sy(si, y0) };
      b = b ? { x0: Math.min(b.x0, r.x0), x1: Math.max(b.x1, r.x1), y0: Math.min(b.y0, r.y0), y1: Math.max(b.y1, r.y1) } : r;
    }
    const pad = 20;
    fit({ x0: b.x0 - pad, y0: b.y0 - pad, x1: b.x1 + pad, y1: b.y1 + pad }, card.hidden ? 0 : 292);
  }
  box.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pl]');
    if (!b) return;
    const a = b.dataset.pl;
    if (a === 'zin') zoomAt(1.35);
    else if (a === 'zout') zoomAt(1 / 1.35);
    else if (a === 'fit') { $('#pl-sheet').value='';select(null);fit(); }
    else if(a==='tiles') b.classList.toggle('on',svg.classList.toggle('show-tiles'));
    else if (a === 'expand') {
      expandido(b, box.classList.toggle('expanded'));
      requestAnimationFrame(()=>{relayout();fitSheet();});
    }
    else if (a === '3d') { if (hooks.on3d) hooks.on3d(); }
    else if (a === 'pdf') { if (hooks.onPdf && !b.disabled) hooks.onPdf(b); }
    else if (a === 'close') select(null);
    else if (a === 'zoompart' && selId) zoomPart(selId);
    else if (a === 'retry' && hooks.onRetry) hooks.onRetry();
    else if (a === 'leg') { legOpen = !legOpen; lsSet(LS_LEG + 'open', legOpen); renderLegend(); }
  });
  addEventListener('keydown', (e) => {
    if (!open || e.key !== 'Escape' || !selId) return;
    const tag = e.target && e.target.tagName;
    if (tag === 'INPUT' && !/^(range|checkbox|button)$/.test(e.target.type)) return;
    if (document.querySelector('dialog[open]')) return;
    select(null); e.stopImmediatePropagation(); e.preventDefault();
  }, true);

  // ------------------------------------------------------------------ API
  function setData(plans, m = {}) {
    const first = !data;
    data = plans && Array.isArray(plans.sheets) ? plans : null; meta = m || {};
    const sg = sigOf(data);
    if (sg !== sig) { sig = sg; fitted = false; }                      // otras planchas (número o tamaño): se vuelve a encajar todo
    render();
    const sm = data && data.summary ? data.summary : null;
    $('#pl-sum').textContent = data ? summaryText(data) : '';
    if (selId && !partsById(selId).length) selId = null;
    renderCard();
    empty.hidden = !!(data && data.sheets.length);
    empty.innerHTML = meta.loading ? '<span class="spin"></span> Calculando…' : meta.error ? `${ic('aviso', 's')} ${esc(meta.error)}` : 'Sin piezas';
    note.hidden = !(meta.loading || meta.local || meta.stale);
    note.innerHTML = meta.loading && data ? '<span class="spin sm"></span> Actualizando…'
      : meta.local ? `<b>Vista previa aproximada</b>: ${esc(meta.localWhy || 'el servidor no contesta')}. <button type="button" data-pl="retry">Reintentar</button>`
        : meta.stale ? 'Actualizando…' : '';
    if (open && (first || !fitted) && data) { fitSheet(); fitted = true; }
    void sm;
  }
  function setKind(k) {
    if (!KINDS[k] || k === kind) return;
    kind = k; LN = LINES.filter(KINDS[k].lines).sort((a, b) => !!b.only - !!a.only); box.classList.toggle('k-balsa', k === 'balsa');
    $('.pl-t').textContent = KINDS[k].t; $('.pl-pdf span').textContent = KINDS[k].pdf; $('.pl-pdf').dataset.tip = KINDS[k].pdfT; $('.pl-3d').dataset.tip = KINDS[k].d3;
    data = null; selId = null; setGlue(null); renderLegend(); render(); renderCard();
  }
  function show(on) {
    if(!on){box.classList.remove('expanded');expandido($('[data-pl="expand"]'), false);}
    open = !!on;
    box.hidden = !open;
    root.classList.toggle('plans-on', open);
    if (open) { requestAnimationFrame(() => { relayout(); if (!fitted && data) { fit(); fitted = true; } else applyView(); }); }
    else { tip.hidden = true; }
  }
  renderLegend();
  return {
    show, setData, setKind, select, fit, zoomPart, setGlue,
    highlight(id) { hiId = id || null; restyle(); },
    get open() { return open; },
    legend(k, v) { if (k == null) return { ...legend }; if (v != null && k in legend) { legend[k] = !!v; lsSet(LS_LEG, legend); renderLegend(); } return legend[k]; },
    zoom(k) { if (k === 'fit') fit(); else if (Number.isFinite(+k) && +k > 0) zoomAt(+k / view.s); return view.s; },
    state: () => ({ open, sheets: data ? data.sheets.length : 0, parts: data ? data.sheets.reduce((a, s) => a + (s.parts || []).length, 0) : 0, zoom: Math.round(view.s * 1000) / 1000,
      legend: { ...legend }, hovered: hiId, selected: selId, card: !card.hidden, source: data ? data.source || 'servidor' : null, loading: !!meta.loading, local: !!meta.local }),
  };
}

// «3 planchas de 51 × 76 cm»
export function summaryText(p) {
  if (p.type === 'balsa') { const n = p.sheets.length, t = ((p.summary || {}).by || []).reduce((a, g) => a + (+g.tables || 0), 0); return n ? `${n} ${n === 1 ? 'plancha' : 'planchas'} en ${t} ${t === 1 ? 'tabla' : 'tablas'}` : ''; }
  const s = p.summary || {}, n = s.sheets ?? (p.sheets || []).length;
  const sh = Array.isArray(s.sheet) ? s.sheet : p.sheets && p.sheets[0] ? [p.sheets[0].w, p.sheets[0].h] : null;
  const cm = (v) => fmt(Math.round(v / 10), 0);                      // en cm enteros, como se venden (508 × 762 mm → 51 × 76 cm)
  return `${n} ${n === 1 ? 'plancha' : 'planchas'}${sh ? ` de ${cm(sh[0])} × ${cm(sh[1])} cm` : ''}`;
}
