// Taller de aviones RC — modo FOAMBOARD de la página (anexo 5 §C): selector «🖨 Impresora 3D / 📐 Foamboard» en la barra de arriba,
// pasos 4–5 que pasan a «Método» y «Planos», planos del servidor (POST /api/plane/foam; si aún no responde, unos aproximados hechos en
// el navegador), descargas PDF/SVG/DXF, vista 3D hecha de placas (foam3d.js) y visor 2D (plans.js).
// Se engancha a plane.js con: createFoam(view, ctx) → {steps(base), onStep(S), update(), api}. ctx = {d, getAf, commit, renderAll, renderStep, update, step, setStep}
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { $, $$, esc, fmt, toast, status, download, slug, errText, lsGet, lsSet, fieldLabel } from './ui.js?v=1';
import { foamOf, methodOf, isFoam, ensureFoam, isV3Foam, localPlans, foamModel, LINES, SHEETS, MATERIALS, maxThick, wingFam, WING_TECHS } from './foamgeo.js?v=4';
import { createPlansView, summaryText } from './plans.js?v=6';
import { createFoam3D, FOAM_LEGEND, FOAM_COLORS } from './foam3d.js?v=4';
import { isFW, isOn } from './geom.js?v=3';
import { twinY } from './twin.js?v=1';
import { createFoldLab } from './foldlab.js?v=1';
import { createTraceLab, howHtml, howBox } from './tracelab.js?v=1';
import { createFoamWings } from './foamwings.js?v=1';
import { datum } from './flight.js?v=1';

const hex = (c) => '#' + c.toString(16).padStart(6, '0');
const LS_FAB = 'mech3d.plane.fab', LS_MAT = 'mech3d.plane.foammat';
const matOf = (f) => ({ thickness: f.thickness, sheet: [...f.sheet], paper: f.paper, material: f.material, page: f.page, overlap: f.overlap });   // materiales (no dependen del avión)
const massOf = (s) => s.mass_total_g ?? s.mass_g ?? s.weight_g ?? s.mass_foam_g ?? null;   // peso de la espuma (+ cola) según el resumen
const WM_TXT = {
  ft_fold: ['Ala plegada', 'Una sola lámina por lado, doblada sobre un larguero: cara de abajo, borde redondeado y cara de arriba.'],
  kfm2: ['KFm (escalón)', 'Una placa entera abajo y otra encima, desde el borde de ataque hasta la mitad. La más sencilla de cortar.'],
  flat: ['Placa plana', 'Una sola placa, sin perfil. Para alas de menos de 70 cm.'],
};
const FM_TXT = {
  box: ['Caja', 'Cuatro paneles con cuadernas dentro y el cortafuegos delante. Robusto y fácil de alinear.'],
  pod: ['Power pod + viga', 'Una caja corta para motor, batería y electrónica, y una viga hasta la cola. Más ligero.'],
};
const SP_TXT = {
  foam_box: ['Caja de espuma', 'Larguero en «U» de la misma plancha. Va en los planos.'],
  carbon: ['Tubo de carbono', 'Un tubo o pletina de carbono por dentro, más rígido. Los planos marcan su ranura.'],
  skewer: ['Brocheta', 'Brochetas de madera. Bastan en modelos pequeños.'],
};

// lo mismo en las técnicas nuevas del ala (foamwings.js)
const SP_NEW = {
  foam_box: ['', 'Una tira de espuma de pie entre las dos caras. Si hace falta más fuerza, el plano añade brochetas a su lado.'],
  carbon: ['', 'La tira de espuma y, a su lado, varillas de carbono de 3 mm. Lo más rígido.'],
  skewer: ['', 'La tira de espuma y, a su lado, brochetas de bambú de 3 mm.'],
};

const PAPER={A4:'A4',Letter:'Carta',Oficio:'Oficio',Legal:'Legal',Pliego:'Pliego',Full:'Completo'}, PAPER_L = { ...PAPER, Full: 'Tamaño real' };      // (el nombre del archivo sigue diciendo «Completo»)
const DIMS={A4:'210 × 297 mm',Letter:'215,9 × 279,4 mm',Oficio:'216 × 330 mm',Legal:'215,9 × 355,6 mm',Pliego:'700 × 1000 mm',Full:'Una página por plancha'};
// «Armar paso a paso» en balsa (foldlab.js, words()): sin doblar ni planchas, sólo el orden de armado
const FOLD_WOOD = {
  title: 'Armar paso a paso', load: 'Orden de los pasos y uniones',
  help: `<p><b>Azul:</b> lo nuevo de cada paso.</p>
    <p><b>Números:</b> los grabados en las piezas. R es el lado derecho del avión y L, el izquierdo.</p>
    <p><b>Letras:</b> van juntas las piezas con la misma letra. Al tocar una pieza se ve sola y con qué se pega.</p>
    <p><b>Antes de pegar:</b> monta en seco y comprueba la escuadra.</p>
    <p><i style="background:#b06be0"></i> Pies de las costillas: apoyan en la mesa y después se cortan.</p>
    <details class="fd-gloss"><summary>Glosario</summary><p><b>Costilla:</b> la que da la forma al ala. <b>Larguero:</b> la viga que recorre el ala: un alma de pie y dos tapas, arriba y abajo. <b>Semiala:</b> cada mitad del ala. <b>Chapa:</b> lámina fina de balsa que cubre el ala. <b>Borde de ataque:</b> el de delante. <b>Cunas:</b> piezas que sujetan el ala boca abajo; no van en el avión. <b>Cuaderna:</b> pared que va cruzada dentro del cuerpo. <b>Cortafuegos:</b> la de delante, donde va el motor.</p></details>
    <p class="muted">Beta: faltan pruebas de armado.</p>`,
};
export function createFoam(view, C) {
  let guest = null, choose = null;                                    // balsaui.js: quién contesta al visor mientras el avión es de balsa, y quién decide si se puede elegir
  const f3 = createFoam3D(view);
  const pv = createPlansView(view.el, {
    // (en balsa el visor es el mismo y responde balsaui.js: guest)
    on3d: () => (guest ? guest.on3d() : setPlansOpen(false)), onRetry: () => { if (guest) { guest.onRetry(); return; } missingAt = 0; refreshPlans(true); }, onPdf: (btn) => (guest ? guest.onPdf(btn) : downloadFile('pdf', btn)),
    onHover: (id) => (guest || { onHover: (x) => markRows(x, undefined) }).onHover(id), onSelect: (id) => (guest || { onSelect: (x) => markRows(undefined, x) }).onSelect(id), onGlue: (on) => fold.layer(on),
  });
  // «Armar paso a paso» (foldlab.js): se abre con el botón grande del visor o el del paso «Planos»
  const wood = () => methodOf(C.d()) === 'balsa';
  const fold = createFoldLab(view, {
    design: () => C.d(), key: () => dKey(C.d()) + '|' + afKey(C.d()) + (wood() ? '|' + JSON.stringify(C.d().balsa || {}) : (C.d().balanceLab || {}).servos ? '|' + JSON.stringify(C.d().balanceLab) : ''), f3, ready: () => isFoam(C.d()) || wood() && !!(window.plane && window.plane.balsa && window.plane.balsa.support().ok), toast,        // (balsa que no sale: ni se pide el armado)
    route: () => (wood() ? '/api/plane/balsa/fold' : '/api/plane/foam/fold'), guide: () => (wood() ? null : '/api/plane/foam/guide'), words: () => (wood() ? FOLD_WOOD : null),
    showPlan: (id) => { api.plansView({ open: true, select: id }); }, onLayer: (L, err) => { pv.setGlue(L); if (err) toast(err, 'err'); },
  });
  const foldBtn = document.createElement('button');
  foldBtn.type = 'button'; foldBtn.id = 'fold-open'; foldBtn.className = 'fold-open'; foldBtn.innerHTML = `${ic('pasos')}<span>Armar paso a paso</span>`;
  foldBtn.dataset.tip = 'Cómo se cortan, se doblan y se pegan las piezas'; foldBtn.onclick = () => fold.open(); foldBtn.addEventListener('pointerenter', () => fold.warm());
  view.el.append(foldBtn);
  // «Trazar en la plancha» (tracelab.js): hacerlo sin imprimir planos; howBox = las dos tarjetas «¿Cómo quieres hacerlo?»
  const trace = createTraceLab({ design: () => C.d(), key: () => dKey(C.d()) + '|' + afKey(C.d()), ready: () => isFoam(C.d()), toast, fold,
    // al empezar a trazar, el avión se queda con esa plancha: así los planos, el 3D y «Armar paso a paso» son de las MISMAS piezas (el tamaño y el grosor cambian cómo se parten)
    use: (s, t) => { const d = C.d(), f = foamOf(d); if (f.sheet[0] === s[0] && f.sheet[1] === s[1] && f.thickness === t) return false; ensureFoam(d); d.foam.sheet = [...s]; d.foam.thickness = t; C.commit(); C.renderStep(); C.update(); return true; } });
  const how = howBox(view.el, { trace: () => trace.open(), print: () => api.plansView({ open: true }) });
  // «¿Cómo hacer el ala?» (foamwings.js): técnica según el perfil, corte del ala dibujado y peso de antes y de ahora
  const wings = createFoamWings(view, { d: () => C.d(), getAf: (id) => C.getAf(id), isFoam, foamOf, commit: () => C.commit(), renderStep: () => C.renderStep(), update: () => C.update(), toast, stepId: () => (C.steps()[C.step()] || {}).id });
  let plans = null, plansKey = null, meta = {}, ctl = null, debT = 0, missingAt = 0, modelKey = null, wasFoam = false, want2d = true, waiters = [], lastMat = '';
  const resIds = new WeakMap(); let resN = 0;
  const resId = (r) => { if (!r || typeof r !== 'object') return 0; if (!resIds.has(r)) resIds.set(r, ++resN); return resIds.get(r); };
  const dKey = (d) => { const { name, balsa: _b, balanceLab: _l, ...rest } = d; return JSON.stringify(rest); };
  const afKey = (d) => [d.wing.airfoil, d.wing.tip_airfoil, d.htail.airfoil, d.vtail.airfoil].map((id) => (id ? resId(C.getAf(id)) : 0)).join(',');

  // ------------------------------------------------------------------ selector de fabricación (barra de arriba)
  const inside = document.createElement('button');
  inside.id = 'foam-inside';
  inside.className = 'u-ib u-tg'; inside.innerHTML = ic('rayosx'); inside.dataset.tn = 'Interior'; inside.setAttribute('aria-label', 'Interior'); inside.setAttribute('aria-pressed', 'false');
  inside.dataset.tip = 'Los largueros y las cuadernas de dentro';
  document.querySelector('#vbar').append(inside);
  inside.onclick = () => { const on = inside.classList.toggle('on'); inside.setAttribute('aria-pressed', String(on)); f3.interior(on); };

  const bar = document.querySelector('#bar');
  const sel = document.createElement('div');
  sel.className = 'u-seg fabsel'; sel.id = 'fab-sel'; sel.setAttribute('role', 'group'); sel.setAttribute('aria-label', 'Material');
  sel.innerHTML = `<button type="button" data-fab="print3d" data-tn="Impresión 3D" data-tip="Piezas para tu impresora 3D">${ic('impresora3d')}<span>Impresión 3D</span></button><button type="button" data-fab="foamboard" data-tn="Foamboard" data-tip="Planchas de cartón pluma, cortadas con cúter">${ic('foamboard')}<span>Foamboard</span></button><button type="button" data-fab="balsa" data-tn="Balsa" data-tip="Madera ligera, cortada con láser o cúter">${ic('balsa')}<span>Balsa</span></button>`;
  const at = bar && bar.querySelector('.menu');
  if (at) at.after(sel); else if (bar) bar.append(sel);
  if (window.barra) window.barra.seat();                                // (en pantalla pequeña va dentro del menú: bar.js)
  sel.addEventListener('click', (e) => { const b = e.target.closest('[data-fab]'); if (!b) return; if (b.dataset.fab === 'balsa' && choose) { how.show(false); choose(); return; } setMethod(b.dataset.fab); how.show(b.dataset.fab === 'foamboard'); });
  const paintSel = () => { const m = methodOf(C.d()); $$('[data-fab]', sel).forEach((b) => { b.classList.toggle('on', b.dataset.fab === m); b.setAttribute('aria-pressed', String(b.dataset.fab === m)); }); };

  // leyenda de la vista 3D en foamboard
  const leg = document.createElement('div');
  leg.className = 'foamleg'; leg.id = 'foam-leg'; leg.hidden = true;
  view.el.append(leg);
  const paintLeg = () => {
    const d = C.d(), f = foamOf(d);
    if (isV3Foam(d)) {                                                 // avión v3: lo que de verdad hay en la vista
      const G = f3.groups(), txt = { rod: 'Varillas, tubos y alambres' };
      if (G.has('rib')) G.add('former');
      leg.innerHTML = `<div class="flh">Avión de foamboard <span class="muted">· ${fmt(f.thickness, 1)} mm${f3.approx() ? ' · <span class="spin sm"></span> Calculando…' : ''}</span></div>${FOAM_LEGEND.filter(([k]) => G.has(k)).map(([k, t]) => `<span><i style="background:${hex(FOAM_COLORS[k])}"></i>${esc(txt[k] || t)}</span>`).join('')}`;
      return;
    }
    const show = new Set(['wing', 'ctrl']);
    if (!isFW(d) && isOn(d, 'fuselage')) { show.add('fuselage'); show.add('former'); if (d.fuselage.hatch && d.fuselage.hatch.on && f.fuselage_method === 'box') show.add('hatch'); }
    if (isFW(d) && d.pod && d.pod.on) show.add('fuselage');
    if ((d.wing.spars || []).length) show.add(f.spar === 'foam_box' ? 'spar' : 'rod');
    if (!isFW(d) && isOn(d, 'fuselage') && f.fuselage_method === 'pod' && f.spar === 'carbon') show.add('rod');   // (viga de cola de carbono)
    leg.innerHTML = `<div class="flh">Avión de foamboard <span class="muted">· ${fmt(f.thickness, 1)} mm</span></div>${FOAM_LEGEND.filter(([k]) => show.has(k)).map(([k, t]) => `<span><i style="background:${hex(FOAM_COLORS[k])}"></i>${esc(k === 'fuselage' && isFW(d) ? 'Cápsula' : t)}</span>`).join('')}`;
  };

  // ------------------------------------------------------------------ cambiar de método
  function setMethod(m) {
    m = m === 'foamboard' || m === 'balsa' ? m : 'print3d';
    const d = C.d();
    if (methodOf(d) === m) { paintSel(); return m; }
    ensureFoam(d, m);
    lsSet(LS_FAB, m);                                                  // preferencia: las plantillas y «Nuevo» siguen con este método
    C.commit(); C.renderAll(); C.update();
    paintSel();
    return m;
  }

  // ------------------------------------------------------------------ pasos 4–5 en foamboard
  // h: la explicación, en la ayuda del nombre. Si es una función, la de lo elegido en ese momento
  const foamSeg = (p, l, opts, h, extra = {}) => { const o = { k: 'seg', p, l, opts, get: (d) => foamOf(d)[p.split('.')[1]], ...extra }; return Object.defineProperty(o, 'h', { get: typeof h === 'function' ? h : () => h, enumerable: true }); };
  const nombre = (l, h) => `<div class="fld"><div class="fl">${fieldLabel({ l, h })}</div></div>`;        // un dato con su explicación en la ayuda
  const oldWing = () => wings.missing || ['ft_fold', 'kfm2', 'flat'].includes(foamOf(C.d()).wing_method);
  const METHOD = {
    id: 'foam-method', t: 'Método', long: 'Método de construcción',
    intro: 'Cómo se hace cada parte con planchas de foamboard (cartón pluma: espuma con papel por las dos caras). Se corta con cúter y se pega con cola caliente.',
    secs: [
      { id: 'fm-wing', t: 'Ala', open: true, fields: [
        { k: 'html', when: () => !wings.missing, html: () => wings.stepHtml() },
        // (servidor sin las técnicas nuevas: el selector de antes)
        foamSeg('foam.wing_method', 'Técnica', Object.entries(WM_TXT).map(([k, v]) => [k, v[0]]), () => WM_TXT[wingFam(C.d(), foamOf(C.d()))][1], { get: (d) => wingFam(d, foamOf(d)), when: () => wings.missing }),
        { k: 'html', when: () => wings.missing, html: () => wingInfoHtml() },
        foamSeg('foam.curve', 'Curva de arriba', [['scores', 'Con marcas'], ['peel', 'Sin papel']], 'Con marcas: cortes hasta el papel cada pocos centímetros; el perfil queda en tramos rectos. Sin papel: se quita el de dentro (zona rayada en el plano) y la plancha se curva más suave.',
          { when: (d) => foamOf(d).wing_method === 'ft_fold' && foamOf(d).paper }),
      ] },
      { id: 'fm-spar', t: 'Larguero', open: true, fields: [
        foamSeg('foam.spar', 'Refuerzo', Object.entries(SP_TXT).map(([k, v]) => [k, v[0]]), () => (oldWing() ? SP_TXT : SP_NEW)[foamOf(C.d()).spar][1], { when: (d) => !twinY(d) }),
        { k: 'html', when: (d) => !!twinY(d), html: () => nombre('Dos tubos de carbono', 'Enteros, por dentro del ala: unen los dos cuerpos. Si hacen falta varillas de refuerzo, se añaden solas. Las medidas están en la lista de compra.') },
        { k: 'html', when: (d) => !twinY(d) && !(d.wing.spars || []).length, html: () => `<div class="warn warn">${ic('aviso', 's in')} Ala sin larguero. Añádelo en «Alas», «Largueros».</div>` },
      ] },
      { id: 'fm-fuse', t: 'Cuerpo', open: true, when: (d) => !isFW(d) && isOn(d, 'fuselage'), fields: [
        foamSeg('foam.fuselage_method', 'Técnica', Object.entries(FM_TXT).map(([k, v]) => [k, v[0]]), () => FM_TXT[foamOf(C.d()).fuselage_method][1], { when: (d) => !fixedFuse(d) }),
        { k: 'html', html: () => { const d = C.d(), fx = fixedFuse(d), fm = fx ? fx[0] : foamOf(d).fuselage_method; return `${fx ? nombre(fx[1], fx[2]) : ''}<div class="fdiag">${fuseSvg(fm)}</div>`; } },
      ] },
      { id: 'fm-v3', t: 'Notas', open: true, when: (d) => isV3Foam(d), fields: [
        { k: 'html', html: () => `<div id="fm-notes">${notesHtml() || ''}</div>` },
      ] },
      { id: 'fm-pod', t: 'Cápsula', open: true, when: (d) => isFW(d), fields: [
        { k: 'html', html: () => (C.d().pod && C.d().pod.on ? nombre('Caja de espuma', 'Para la batería: laterales, frente, detrás y tapa, pegada encima del ala.') + (C.d().pod.foam ? '<div class="help">Las medidas del paso 3 son las de la cápsula impresa. Ésta es más corta y va más atrás, para que equilibre sin plomo.</div>' : '') : '<div class="help">Sin cápsula. Se activa en el paso 3.</div>') },
      ] },
      { id: 'fm-sheet', t: 'Plancha', open: true, fields: [
        foamSeg('foam.material', 'Material', MATERIALS.map((m) => [m[0], m[1]]), () => { const m = MATERIALS.find((x) => x[0] === foamOf(C.d()).material); return `${m ? `${m[2]} ` : ''}El papel hace de bisagra y da rigidez. Sin papel, las bisagras son de cinta.`; }),
        foamSeg('foam.thickness', 'Grosor', [[3, '3 mm'], [5, '5 mm'], [6, '6 mm']], '5 mm: el foamboard de tienda. 6 mm: Depron o EPP, sin papel. 3 mm: modelos muy pequeños.'),
        { k: 'html', html: () => sheetPresetsHtml() },
        { k: 'num', p: 'foam.sheet.0', l: 'Ancho', u: 'mm', min: 200, max: 1200, step: 1, lo: 150, hi: 3000, get: (d) => foamOf(d).sheet[0] },
        { k: 'num', p: 'foam.sheet.1', l: 'Largo', u: 'mm', min: 200, max: 1500, step: 1, lo: 150, hi: 3000, get: (d) => foamOf(d).sheet[1], h: 'Si una pieza no cabe, el ala se parte en tramos con una llave de unión.' },
      ] },
      { id: 'fm-back', t: 'Impresión 3D', fields: [
        { k: 'html', html: () => `<div class="btnrow"><button type="button" data-fa="to-print"${tip('El diseño del avión no cambia')}>${ic('impresora3d', 's')}<span>Cambiar a impresión 3D</span></button></div>` },
      ] },
    ],
  };
  const PLANS = {
    id: 'foam-plans', t: 'Planos',
    intro: 'Se marca en la plancha con regla y lápiz, o se calca de plantillas impresas a tamaño real.',
    secs: [
      { id: 'fp-how-to', t: 'Método', open: true, fields: [{ k: 'html', html: () => howHtml() }] },
      { id: 'fp-sum', t: 'Resumen', open: true, fields: [{ k: 'html', html: () => `<div id="fp-sumbox" class="fpsum"></div>
        <div class="seg wide2 fpview"><button type="button" data-fa="view2d">${ic('plancha', 's')}<span>Planos</span></button><button type="button" data-fa="view3d">${ic('iso', 's')}<span>Avión 3D</span></button></div>
        <button type="button" class="fold-open2" data-fa="fold">${ic('pasos')}<span>Armar paso a paso</span></button>` }] },
      { id: 'fp-dl', t: 'Descarga', open: true, fields: [
        foamSeg('foam.page', 'Papel', Object.entries(PAPER_L), 'El plano sale a escala 1:1 en todos. Si no cabe en una hoja, se reparte en varias.'),
        { k:'html', html:()=>`<div class="paper-note">${DIMS[foamOf(C.d()).page]}</div>` },
        { k: 'num', p: 'foam.overlap', when:d=>foamOf(d).page!=='Full', l: 'Solape', u: 'mm', min: 0, max: 30, step: 1, get: (d) => foamOf(d).overlap, h: 'Lo que cada hoja repite de la siguiente, para alinearlas y pegarlas con cinta.' },
        { k: 'html', html: () => `<div class="btnrow wide"><button type="button" class="big" data-fa="pdf">${ic('bajar', 's')}<span>Planos (PDF)</span></button></div>
          <div class="btnrow wide"><button type="button" data-fa="guide" data-tip="Un dibujo por paso: cómo se dobla cada pieza, dónde va y con qué se pega">${ic('guia', 's')}<span>Guía de armado (PDF)</span></button></div>
          <div class="btnrow wide fpdl"><button type="button" data-fa="svg" title="ZIP con un SVG a tamaño real por plancha">SVG</button><button type="button" data-fa="dxf" title="ZIP con un DXF por plancha, para CNC. Capas CUT, SCORE, BFOLD, BEVEL, REMOVE, REF y TEXT">DXF</button></div>
          <div class="btnrow wide"><button type="button" data-lf="go" data-tip="Cada corte en su color, con prueba y ajuste a tu máquina">${ic('laser', 's')}<span>Láser (beta)</span></button></div>
          <div class="help">Imprime al <b>100 %</b>. El cuadrado de control mide <b>100 mm</b>.</div>` },
      ] },
      { id: 'fp-parts', t: 'Piezas', open: true, fields: [{ k: 'html', html: () => '<div id="fp-list" class="plist fplist"></div>' }] },
      { id: 'fp-steps', t: 'Armado', fields: [{ k: 'html', html: () => '<ol id="fp-steps" class="fpsteps"></ol><div class="help">Entre paréntesis, el número de la pieza en el plano.</div>' }] },
      { id: 'fp-warn', t: 'Avisos', open: true, fields: [{ k: 'html', html: () => '<div id="fp-warns"></div>' }] },
      { id: 'fp-how', t: 'Leyenda', fields: [{ k: 'html', html: () => `<div class="fphow">${LINES.filter((l) => !l.only).map((l) => `<div><span class="fpl" style="--c:${l.color}"><svg width="30" height="10"><line x1="1" y1="5" x2="29" y2="5" stroke="${l.color}" stroke-width="2" ${l.dash ? `stroke-dasharray="${l.dash}"` : ''}/></svg></span><b>${esc(l.t)}</b>: ${esc(l.h)}</div>`).join('')}
        <div class="help">Materiales: planchas de foamboard, cúter con hoja nueva, regla metálica, cola caliente a baja temperatura, cinta de embalar y, según el larguero, carbono o brochetas.</div><div id="fp-src"></div></div>` }] },
    ],
  };
  function steps(base) { return isFoam(C.d()) ? [...base.slice(0, 3), METHOD, PLANS] : base; }

  // fuselajes que en foamboard sólo se pueden hacer de una manera
  const KIND_FUSE = {
    profile: ['profile', 'Tabla plana', 'Capas iguales pegadas, con el contorno del avión. El ala y la cola entran en sus ranuras.'],
    pod_boom: ['pod', 'Caja corta y viga de cola', 'Motor, batería y electrónica van en la caja. La viga es una caja plegada, o un tubo si eliges carbono.'],
    twin_boom: ['twin', 'Caja corta y dos vigas de cola', 'Las vigas van pegadas bajo el ala: cajas plegadas, o tubos si eliges carbono.'],
    tube_jet: ['box', 'Caja con la boca abierta', 'Un marco en el morro deja entrar el aire de la turbina. Pega detrás una malla para que no entren piedras.'],
    amphibian: ['box', 'Casco de caja con aletas flotantes', 'Fondo plano con rediente y una aleta de caja a cada lado. Se forra con cinta de embalar para que no entre agua.'],
    flying_boat: ['box', 'Casco de caja', 'Fondo plano con rediente. Se forra con cinta de embalar para que no entre agua.'],
  };
  const fixedFuse = (d) => {
    const k = isV3Foam(d) && d.fuselage && d.fuselage.kind, lay = (d.engines || {}).layout;
    if (twinY(d)) return ['box', 'Dos cuerpos de caja', 'Iguales: laterales, piso, techo y cuadernas. Los planos traen las piezas de los dos.'];
    if (KIND_FUSE[k]) return KIND_FUSE[k];
    return isV3Foam(d) && (lay === 'edf' || lay === 'pusher') ? ['box', 'Caja', `Con ${lay === 'edf' ? 'la turbina dentro' : 'la hélice detrás'} no se puede usar «Power pod + viga».`] : null;
  };
  // lo que el servidor avisa que se hace distinto (caja en vez de redondo, turbina, flotadores…)
  function notesHtml() {
    const d = C.d();
    if (!plans || plansKey !== dKey(d) + '|' + afKey(d) || plans.source === 'local') return null;       // (aún no se sabe: se deja lo que había)
    const L = plans.warnings_detail || [];
    return L.filter((w) => w.lvl !== 'info').map((w) => `<div class="warn warn">${ic('aviso', 's in')} ${esc(w.msg)}</div>`).join('') + masHtml('Cambios en foamboard', L.filter((w) => w.lvl === 'info').map((w) => w.msg));
  }
  // datos que no son avisos: plegados, con cuántos hay
  const masHtml = (t, L, abierto) => (L.length ? `<details class="fpsources" style="margin-bottom:8px"${abierto ? ' open' : ''}><summary>${t} (${L.length})</summary>${L.map((x) => `<div>${esc(x)}</div>`).join('')}</details>` : '');
  // una sección sin nada que decir no se enseña
  const conAlgo = (e, on) => { const s = e && e.closest('.sec'); if (s) s.style.display = on ? '' : 'none'; };

  // dibujos explicativos de la sección del ala (con el perfil real de la raíz) y del fuselaje
  function wingSvg(meth) {
    const d = C.d(), res = C.getAf(d.wing.airfoil), x0 = 12, w = 196, yb = 52, k = 1.4;
    if (meth === 'ft_fold' && res && res.xs) {
      const T = (xa) => { let lo = 0, hi = res.xs.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (res.xs[m] <= xa) lo = m; else hi = m; } const u = (xa - res.xs[lo]) / (res.xs[hi] - res.xs[lo] || 1); return Math.max(0, (res.up[lo] - res.lo[lo]) + ((res.up[hi] - res.lo[hi]) - (res.up[lo] - res.lo[lo])) * u); };
      const xs = Array.from({ length: 41 }, (_, i) => (1 - Math.cos(Math.PI * i / 40)) / 2);
      const top = xs.map((xa) => `${(x0 + xa * w).toFixed(1)},${(yb - T(xa) * w * k).toFixed(1)}`);
      const pth = `M${x0 + w},${yb} L${x0},${yb} ${top.map((p) => 'L' + p).join(' ')}`;
      const sp = Math.max(0.2, Math.min(0.4, +((d.wing.spars || [])[0] || {}).pos || 0.28)), hs = T(sp) * w * k;
      return `<svg viewBox="0 0 220 64" class="fsvg"><path d="${pth}" class="sheet-o"/><path d="${pth}" class="sheet"/>
        <rect x="${x0 + sp * w - 7}" y="${yb - hs + 3}" width="14" height="${Math.max(2, hs - 6)}" class="spar"/>
        <text x="${x0 - 2}" y="${yb + 10}">pliegue</text><text x="${x0 + sp * w - 12}" y="${yb + 10}">larguero</text><text x="${x0 + w - 32}" y="${yb + 10}">bisel</text></svg>`;
    }
    if (meth === 'kfm2') return `<svg viewBox="0 0 220 64" class="fsvg"><rect x="${x0}" y="${yb - 5}" width="${w}" height="5" class="plate"/><rect x="${x0}" y="${yb - 10}" width="${w / 2}" height="5" rx="2" class="plate step"/>
      <text x="${x0}" y="${yb + 10}">placa entera</text><text x="${x0 + 6}" y="${yb - 14}">escalón hasta el 50 %</text></svg>`;
    return `<svg viewBox="0 0 220 64" class="fsvg"><rect x="${x0}" y="${yb - 5}" width="${w}" height="5" rx="2" class="plate"/><text x="${x0}" y="${yb + 10}">una sola placa</text></svg>`;
  }
  function fuseSvg(fm) {
    if (fm === 'profile') return `<svg viewBox="0 0 220 56" class="fsvg"><path d="M10 24 L60 12 H120 L196 22 L202 8 H212 V36 L120 40 H40 L10 34 Z" class="plate"/><rect x="70" y="25" width="50" height="4" class="plate step"/>
      <text x="60" y="52">2–4 capas pegadas</text></svg>`;
    if (fm === 'twin') return `<svg viewBox="0 0 220 56" class="fsvg"><rect x="16" y="20" width="74" height="16" class="plate"/><rect x="60" y="4" width="26" height="48" class="plate step"/><rect x="76" y="10" width="126" height="5" class="plate"/><rect x="76" y="41" width="126" height="5" class="plate"/><rect x="188" y="8" width="14" height="40" class="plate step"/>
      <text x="18" y="31">cuerpo</text><text x="108" y="30">vigas de cola</text></svg>`;
    if (fm === 'pod') return `<svg viewBox="0 0 220 56" class="fsvg"><rect x="10" y="20" width="70" height="22" class="plate"/><rect x="70" y="27" width="120" height="6" class="plate step"/><path d="M180 27 l18 -16 h10 v16 z" class="plate"/>
      <text x="14" y="52">pod (motor y batería)</text><text x="104" y="22">viga de cola</text></svg>`;
    return `<svg viewBox="0 0 220 56" class="fsvg"><path d="M10 18 H140 L205 26 V34 L140 42 H10 Z" class="plate"/><line x1="10" y1="18" x2="10" y2="42" class="frm"/><line x1="55" y1="18" x2="55" y2="42" class="frm"/><line x1="105" y1="18" x2="105" y2="42" class="frm"/>
      <text x="6" y="53">cortafuegos</text><text x="70" y="53">cuadernas</text><text x="108" y="12">laterales + piso + techo</text></svg>`;
  }
  function wingWarns(d, f0) {
    const f = { ...f0, wing_method: wingFam(d, f0) }, out = [], res = C.getAf(d.wing.airfoil), c = +d.wing.root_chord, t = f.thickness;
    if (f.wing_method === 'ft_fold' && res && res.xs) {
      const th = maxThick(res) * c;
      if (th < 2 * t + 2) out.push(`Perfil demasiado fino para un ala plegada: ${fmt(th, 1)} mm en la raíz, mínimo ${fmt(2 * t + 2, 1)} mm. Usa KFm o un perfil más grueso.`);
    }
    if (f.wing_method === 'flat' && +d.wing.span > 700) out.push(`Placa plana: hasta 70 cm de ala. La tuya mide ${fmt(+d.wing.span / 10)} cm.`);
    return out;
  }
  function wingInfoHtml() {
    const d = C.d(), f = { ...foamOf(d), wing_method: wingFam(d, foamOf(d)) };
    const ws = wingWarns(d, f);
    return `<div class="fdiag">${wingSvg(f.wing_method)}</div><div class="help">${esc(WM_TXT[f.wing_method][1])}</div>${ws.map((w) => `<div class="warn warn">${ic('aviso', 's in')} ${esc(w)}</div>`).join('')}`;
  }
  function sheetPresetsHtml() {
    const s = foamOf(C.d()).sheet;
    return `<div class="fld"><div class="fl"><label>Tamaño de plancha</label></div><div class="fpres">${SHEETS.map(([w, h, t]) => `<button type="button" data-fa="sheet" data-w="${w}" data-h="${h}" class="${s[0] === w && s[1] === h ? 'on' : ''}">${esc(t)}</button>`).join('')}</div></div>`;
  }

  // ------------------------------------------------------------------ planos: servidor primero; si no responde, aproximados
  function plansFor(d) {
    try { return localPlans(d, C.getAf); } catch (err) { console.error(err); return { sheets: [], parts: [], warnings: ['No se pudieron calcular los planos aproximados: ' + err.message], summary: { sheets: 0 }, source: 'local' }; }
  }
  function settle() { const w = waiters; waiters = []; for (const fn of w) fn(plans); }
  function refreshPlans(now = false) {
    const d = C.d();
    if (!isFoam(d)) return;
    const key = dKey(d) + '|' + afKey(d);
    if (plans && plansKey === key && !meta.loading) { settle(); return; }
    clearTimeout(debT);
    if (missingAt && performance.now() - missingAt < 20000) {           // el servidor no sabe hacer planos: directamente los aproximados
      plans = plansFor(d); plansKey = key; meta = { local: true, localWhy: meta.localWhy || 'el servidor todavía no genera los planos (reinicia Mech3D cuando esté actualizado)' };
      publish(); settle(); return;
    }
    meta = { ...meta, loading: true }; publish();
    debT = setTimeout(() => fetchNow(d, key), now ? 0 : 450);
  }
  async function fetchNow(d, key) {
    if (ctl) ctl.abort();
    const my = new AbortController(); ctl = my;
    const body = JSON.stringify(d);
    try {
      const r = await fetch('/api/plane/foam', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, signal: my.signal });
      if (!r.ok) {
        const msg = await errText(r), e = new Error(msg); e.status = r.status;
        throw e;
      }
      const j = await r.json();
      if (!j || !Array.isArray(j.sheets)) throw Object.assign(new Error('respuesta inesperada del servidor'), { status: 0 });
      if (ctl !== my) return;
      plans = { source: 'servidor', ...j }; plansKey = key; meta = {}; missingAt = 0;
    } catch (err) {
      if (err.name === 'AbortError' || ctl !== my) return;
      const missing = !err.status || err.status === 404 || err.status === 405;
      if (missing) missingAt = performance.now();
      plans = plansFor(C.d()); plansKey = key;
      meta = { local: true, localWhy: missing ? 'el servidor todavía no genera los planos (reinicia Mech3D cuando esté actualizado)' : `el servidor dio un error: ${err.message}` };
    } finally { if (ctl === my) ctl = null; }
    publish(); settle();
  }
  // aviones v3: la vista 3D enseña las MISMAS piezas de los planos, tal como las coloca el servidor
  function plates3d() {
    const d = C.d();
    const w3 = plans && Array.isArray(plans.wing3d) && !isV3Foam(d);  // (clásico o ala volante con técnica nueva: su ala viene del servidor; en los clásicos, también el fuselaje y la cola: body3d)
    if (!isFoam(d) || !plans || !(w3 || isV3Foam(d) && Array.isArray(plans.model3d)) || plansKey !== dKey(d) + '|' + afKey(d)) return;
    if (plates3d.of !== plans) {
      const first = !f3.count();
      plates3d.of = plans;
      try { f3.set(w3 ? [...(Array.isArray(plans.body3d) ? plans.body3d : foamModel(d, C.getAf).filter((p) => !/^(wing|rod)_/.test(p.id))), ...plans.wing3d] : plans.model3d); } catch (err) { console.error(err); status('No se pudo dibujar el avión de foamboard: ' + err.message, 'err'); }
      if (first) { const b = f3.box(); if (b) view.setView('iso', false, b); }
      if (f3.on) f3.visible(true);                                       // (avisa a la lista de piezas del inspector: ahora son otras)
    }
    paintLeg();
  }
  function publish() {
    if (!isFoam(C.d())) return;                                       // (llegó tarde: el visor y el 3D ya son de otra forma de hacerlo)
    if (!meta.loading) plates3d();
    pv.setData(plans, meta);
    fillPanel();
    const items = plansKey + JSON.stringify(massItems() || null);
    if (!meta.loading && items !== publish.items) { publish.items = items; if (C.weights) C.weights(); }
    patchStats();
  }

  // si se corrieron los servos, los planos son los mismos y sólo cambia la frase de la batería: aquí se pone la de ahora, sin volver a pedirlos
  const alDia = (s, d) => { const a = (s.balance || {}).text, B = a && (d.balanceLab || {}).servos && window.plane.balance && window.plane.balance(), b = B && B.say && B.say.lvl !== 'wait' && B.say.text, f = (L) => (L || []).map((x) => (typeof x === 'string' ? x.replace(a, () => b) : x)); return b && b !== a ? { ...s, steps: f(s.steps), notes: f(s.notes) } : s; };
  let corridos; document.addEventListener('m3d:balance', () => { const v = JSON.stringify((C.d().balanceLab || {}).servos); if (v !== corridos) { corridos = v; if (isFoam(C.d())) fillPanel(); } });

  // ------------------------------------------------------------------ panel «Planos»
  function fillPanel() {
    const nb = $('#fm-notes');                                        // (paso «Método»)
    if (nb) { const h = notesHtml(); if (h != null) nb.innerHTML = h; conAlgo(nb, !!nb.innerHTML.trim()); }
    const sb = $('#fp-sumbox');
    if (!sb) return;
    const d = C.d(), f = foamOf(d);
    const vb = $('.fpview');
    if (vb) $$('button', vb).forEach((b) => { const on = (b.dataset.fa === 'view2d') === pv.open; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); });
    if (!plans) { sb.innerHTML = '<div class="genbox"><span class="spin"></span><div><b>Calculando…</b></div></div>'; return; }
    const s = alDia(plans.summary || {}, d), n = s.sheets ?? plans.sheets.length, over = plans.sheets.filter((x) => x.over).length;
    const mass = massOf(s), infos = new Set((plans.warnings_detail || []).filter((w) => w.lvl === 'info').map((w) => w.msg)), abierto = !!sb.querySelector('.fpsources[open]');
    const ws = [...new Set([...(plans.warnings || []).map((w) => (typeof w === 'string' ? w : w.msg || JSON.stringify(w))), ...(plans.source === 'local' ? wingWarns(d, f) : [])])];
    const datos = [...ws.filter((w) => infos.has(w)), ...(s.notes || []).filter((x) => (plans.source !== 'local' || !/aproximados/.test(x)) && !/^Necesitas/.test(x))], avisos = ws.filter((w) => !infos.has(w));      // lo que pasa AHORA, en «Avisos»; lo demás son datos
    sb.innerHTML = `<div class="sum ${over ? 'bad' : 'ok'}"><b>${esc(summaryText(plans))}</b>${f.thickness ? ` · ${fmt(f.thickness, 1)} mm` : ''}${over ? ` · ${over} con piezas que no caben` : ''}</div>
      <div class="kv2 fpkv">${s.foam_area_dm2 != null ? `<span>Espuma usada</span><b>${fmt(s.foam_area_dm2, 1)} dm²</b>` : ''}${s.glue_m != null ? `<span>Pegamento</span><b>≈ ${fmt(s.glue_m, 1)} m${s.glue_sticks ? ` <small class="muted">(${s.glue_sticks} barras finas)</small>` : ''}</b>` : ''}${s.tape_m != null ? `<span>Cinta de embalar</span><b>≈ ${fmt(Math.max(1, Math.ceil(s.tape_m)))} m</b>` : ''}${mass != null ? `<span>${s.mass_tape_g != null ? `<span class="u-lab" tabindex="0"${tip('Con cola y cinta')}>Peso de la espuma</span>` : 'Peso de la espuma'}</span><b>≈ ${fmt(mass)} g</b>` : ''}${s.material_name ? `<span>Material</span><b>${esc(s.material_name)} <small class="muted">(${fmt(s.density_g_dm2, 1)} g/dm²)</small></b>` : ''}
        <span>Piezas</span><b>${(plans.parts || []).length || plans.sheets.reduce((a, x) => a + (x.parts || []).length, 0)}</b></div>
      ${plans.source === 'local' ? `<div class="fpsrc">Vista previa aproximada: ${esc(meta.localWhy || '')}.</div>` : meta.loading ? '<div class="fpsrc"><span class="spin sm"></span> Actualizando…</div>' : ''}${masHtml('Notas', datos, abierto)}`;
    const list = $('#fp-list');
    if (list) {
      const uniq = new Map();
      plans.sheets.forEach((sh, si) => (sh.parts || []).forEach((p) => { if (!uniq.has(p.id)) uniq.set(p.id, { p, sheets: new Set() }); uniq.get(p.id).sheets.add(si + 1); }));
      list.innerHTML = [...uniq.values()].map(({ p, sheets }) => {
        const [[x0, y0], [x1, y1]] = p.bbox || [[0, 0], [0, 0]];
        const I = (plans.parts || []).find((x) => x.id === p.id) || p, q = +I.qty || +p.qty || 1;
        return `<div class="fpi" data-fpid="${esc(p.id)}"><span class="pn">${p.num ? `<i class="pnum">${+p.num}</i> ` : ''}${esc(p.name)}</span><span class="pq">×${q}${I.mirror && q > 1 ? ' <small>espejo</small>' : ''}</span><span class="pd">${fmt(x1 - x0)} × ${fmt(y1 - y0)}</span><span class="ps" title="Plancha">P${[...sheets].join(',')}</span></div>`;
      }).join('') || '<div class="muted">Sin piezas.</div>';
      markRows(undefined, pv.state().selected);
    }
    const wbox = $('#fp-warns');
    if (wbox) {
      wbox.innerHTML = avisos.map((w) => `<div class="warn warn">${ic('aviso', 's in')} ${esc(w)}</div>`).join(''); conAlgo(wbox, avisos.length > 0);
    }
    const fbox = $('#fp-src');
    if (fbox) {
      const src = Array.isArray(plans.sources) && plans.sources.length ? `<details class="fpsources"><summary>Fuentes (${plans.sources.length})</summary>${plans.sources.map((x) => (typeof x === 'string' ? `<div>${esc(x)}</div>` : `<div>${x.url && /^https?:\/\//.test(x.url) ? `<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.name || x.url)}</a>` : esc(x.name || '')}</div>`)).join('')}</details>` : '';
      fbox.innerHTML = src;
    }
    const sbox = $('#fp-steps');
    if (sbox) sbox.innerHTML = (s.steps || []).map((x) => `<li>${esc(x).replace(/\((piezas? [^)]*)\)/g, '(<b>$1</b>)')}</li>`).join('') || '<li class="muted">Calculando…</li>';
  }
  // fila resaltada (ratón) y elegida en la lista de piezas; undefined = no tocar
  function markRows(hi, sel2) {
    $$('#fp-list .fpi').forEach((r) => {
      if (hi !== undefined) r.classList.toggle('hi', !!hi && r.dataset.fpid === hi);
      if (sel2 !== undefined) r.classList.toggle('sel', !!sel2 && r.dataset.fpid === sel2);
    });
  }
  function setPlansOpen(on) {
    want2d = !!on;
    const show = want2d && isFoam(C.d()) && C.steps()[C.step()] && C.steps()[C.step()].id === 'foam-plans';
    pv.show(show);
    leg.hidden = !isFoam(C.d()) || show;
    const vb = $('.fpview');
    if (vb) $$('button', vb).forEach((b) => { const on = (b.dataset.fa === 'view2d') === !!show; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); });
    if (!show && isFoam(C.d())) { const b = f3.box(); if (b) view.setView('iso', false, b); }
  }

  // ------------------------------------------------------------------ descargas (las hace el servidor)
  async function downloadFile(kind, btn) {
    const d = C.d(), f = foamOf(d);
    const url = kind === 'guide' ? `/api/plane/foam/guide?page=${encodeURIComponent(f.page)}` : kind === 'pdf' ? `/api/plane/foam/pdf?page=${encodeURIComponent(f.page)}` : `/api/plane/foam/${kind}`;
    const label = btn ? btn.innerHTML : '';
    if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spin sm"></span> Preparando…'; }
    status(`Preparando ${kind === 'guide' ? 'la guía de armado' : kind === 'pdf' ? 'el PDF' : kind === 'svg' ? 'los SVG' : 'los DXF'}…`, 'busy');
    try {
      const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) });
      if (!r.ok) {
        if (r.status === 404 || r.status === 405) throw new Error('el servidor todavía no genera este archivo (hay que actualizar y reiniciar Mech3D)');
        throw new Error(await errText(r));
      }
      const blob = await r.blob();
      // nombre con el del avión (con tildes bien quitadas) y el tamaño de hoja: «Mi_avion_planos_A4.pdf», «…_planos_Carta.pdf», «…_planos_DXF.zip»
      const fname = kind === 'guide' ? `${slug(d.name)}_guia_de_armado.pdf` : `${slug(d.name)}_planos_${kind === 'pdf' ? (PAPER[f.page]) : kind.toUpperCase()}.${kind === 'pdf' ? 'pdf' : 'zip'}`;
      download(blob, fname);
      status(`Descargado: ${fname} (${fmt(blob.size / 1024)} KB)`);
      toast(kind === 'pdf' ? `Descargado: ${fname}. Imprímelo al 100 %.` : `Descargado: ${fname}`, 'ok');
      return { ok: true, name: fname, size: blob.size };
    } catch (err) {
      toast(`No se pudo descargar: ${err.message || err}`, 'err', 10000);
      status('No se pudieron descargar los planos', 'err');
      return { ok: false, error: String(err.message || err) };
    } finally { if (btn) { btn.disabled = false; btn.innerHTML = label; } }
  }

  // ------------------------------------------------------------------ eventos (botones data-fa del panel; lista de piezas)
  const body = $('#step-body');
  body.addEventListener('click', (e) => {
    const b = e.target.closest('[data-fa]');
    if (b && !b.disabled) {
      const a = b.dataset.fa, d = C.d();
      if (a === 'sheet') { ensureFoam(d); d.foam.sheet = [+b.dataset.w, +b.dataset.h]; C.commit(); C.renderStep(); C.update(); return; }
      if (a === 'to-print') { setMethod('print3d'); return; }
      if (a === 'view2d') { setPlansOpen(true); return; }
      if (a === 'view3d') { setPlansOpen(false); return; }
      if (a === 'fold') { fold.open(); return; }
      if (a === 'trace') { trace.open(); return; }
      if (a === 'pdf' || a === 'guide' || a === 'svg' || a === 'dxf') { downloadFile(a, b); return; }
    }
    const row = e.target.closest('.fpi[data-fpid]');
    if (row) {
      if (!pv.open) setPlansOpen(true);
      const id = pv.state().selected === row.dataset.fpid ? null : row.dataset.fpid;
      pv.select(id);
      if (id) pv.zoomPart(id);
    }
  });
  body.addEventListener('mouseover', (e) => { const row = e.target.closest('.fpi[data-fpid]'); if (row) pv.highlight(row.dataset.fpid); });
  body.addEventListener('mouseout', (e) => { if (e.target.closest('.fpi[data-fpid]') && !e.relatedTarget?.closest?.('.fpi[data-fpid]')) pv.highlight(null); });
  // el botón «Exportar» de arriba descarga el PDF de los planos; «C» (modo cortar) no tiene sentido en foamboard
  document.addEventListener('click', (e) => {
    if (!isFoam(C.d()) || !e.target.closest('#b-export-top')) return;
    e.stopImmediatePropagation(); e.preventDefault();
    downloadFile('pdf', e.target.closest('#b-export-top'));
  }, true);
  addEventListener('keydown', (e) => {
    if (!isFoam(C.d()) || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target, tag = t && t.tagName;
    if ((tag === 'INPUT' && !/^(range|checkbox|button)$/.test(t.type)) || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if (e.key.toLowerCase() === 'c') { e.stopImmediatePropagation(); status('En foamboard no hay cortes: las piezas están en los planos.'); }
  }, true);

  // lo que pesa cada cosa de espuma y dónde está (sólo aviones por partes con técnica de ala nueva): para el equilibrio con la batería
  function massItems() {
    const d = C.d();
    if (!isFoam(d) || !plans || !plans.summary || !(plansKey || '').startsWith(dKey(d))) return null;      // (los de otro avión no valen ni un momento: mandaban poner plomo de más)
    return Array.isArray(plans.summary.mass_items) && plans.summary.mass_items.length ? plans.summary.mass_items : null;
  }
  // ------------------------------------------------------------------ datos de vuelo: peso de espuma en vez del peso impreso
  function patchStats() {
    const box = $('#stats');
    if (!box || !isFoam(C.d())) return;
    // (mientras llegan los planos nuevos se dejan los anteriores: así no salta entre la estimación del navegador y la del servidor)
    const d = C.d(), P = plans && ((plansKey && plansKey.startsWith(dKey(d))) || meta.loading) ? plans : plansFor(d), s = P.summary || {};
    const mass = massOf(s), n = s.sheets ?? (P.sheets || []).length, tgt = +d.mass.target_g || 1;
    for (const st of $$('.dt', box)) {                                 // (las filas son de flight.js; también si ya estaba cambiada: llegan los planos del servidor)
      const lab = (st.querySelector('.u-lab') || {}).textContent || '';
      if (/^Peso de (las piezas|la espuma)/.test(lab)) {
        const ratio = (mass || 0) / tgt;
        st.outerHTML = datum(ratio <= 0.45 ? 'g' : ratio <= 0.65 ? 'y' : 'r', 'Peso de la espuma', mass == null ? '…' : `≈ ${fmt(mass)} g`, '', mass == null ? 'Con el papel y la cola.' : `Con el papel y la cola. ${ratio <= 0.65 ? `Quedan ${fmt(tgt - mass)} g para motor, batería, servos y receptor.` : 'La espuma ya pesa mucho del total: usa plancha más fina o sube el peso objetivo.'}`);
      } else if (/^(Piezas para imprimir|Planchas de foamboard)/.test(lab)) {
        const over = (P.sheets || []).filter((x) => x.over).length;
        st.outerHTML = datum(over ? 'r' : 'b', 'Planchas de foamboard', P.pending ? '…' : n, over ? `${over} con piezas más grandes que la plancha` : '', P.pending ? 'Calculando…' : summaryText(P));
      }
    }
    wings.flight(box, s.wing_info);
  }

  // ------------------------------------------------------------------ enganches de plane.js
  function onStep(S) {
    document.body.classList.toggle('foam', isFoam(C.d()));
    wings.onStep();
    if (S && S.id === 'foam-plans') { fillPanel(); refreshPlans(); setPlansOpen(want2d); }
    else { pv.show(false); leg.hidden = !isFoam(C.d()); if (S && S.id === 'foam-method') fillPanel(); }
  }
  function update() {
    const d = C.d(), foam = isFoam(d);
    fold.sync(); trace.sync();
    document.body.classList.toggle('foam', foam);
    wings.update();
    if (wings.missing) WING_TECHS.auto = null;
    paintSel();
    if (!foam) {
      if (wasFoam) { f3.visible(false); pv.show(false); leg.hidden = true; resetTop(); f3.set([]); modelKey = null; plates3d.of = null; }      // (el 3D y el visor quedan libres para la balsa)
      wasFoam = false;
      return;
    }
    if (!wasFoam) { pv.setKind('foam'); pv.setData(plans, meta); }
    if (!d.foam || JSON.stringify(d.foam) !== JSON.stringify(foamOf(d))) ensureFoam(d);   // (sin historial: sólo completa valores)
    const mat = JSON.stringify(matOf(foamOf(d)));
    if (mat !== lastMat) { lastMat = mat; lsSet(LS_MAT, JSON.parse(mat)); }   // materiales para el próximo avión (plantillas, «Nuevo»)
    // las vistas de impresión (Capas, Cama, Rayos X…) no existen en foamboard: vista normal y nada elegido
    // (también un instante después: al cargar la página el visor se crea después de la primera actualización)
    const solid = () => {
      if (!isFoam(C.d()) || !window.plane) return;
      try { if (typeof window.plane.viewMode === 'function' && window.plane.viewMode() !== 'solid') window.plane.viewMode('solid'); } catch (err) { /* sin visor */ }
      try { if (typeof window.plane.selected === 'function' && window.plane.selected()) window.plane.select(null); } catch (err) { /* nada elegido */ }
    };
    solid();
    if (!wasFoam) setTimeout(solid, 0);
    const key = dKey(d) + '|' + afKey(d);
    if (key !== modelKey) {
      modelKey = key; plates3d.of = null;
      try { f3.setThickness(foamOf(d).thickness); f3.set(foamModel(d, C.getAf)); } catch (err) { console.error(err); status('No se pudo dibujar el avión de foamboard: ' + err.message, 'err'); }
      paintLeg();
      if (plans && plansKey === key && !meta.loading) plates3d();      // (deshacer / rehacer: ya están calculadas)
    }
    f3.visible(true);
    if (!wasFoam) { const b = f3.box(); if (b) view.setView('iso', false, b); }
    wasFoam = true;
    leg.hidden = pv.open;
    const top = $('#b-export-top');
    if (top && !top.dataset.foam) { top.dataset.foam = top.innerHTML; top.dataset.was = top.dataset.tip; top.innerHTML = `${ic('bajar')}<span>Planos</span>`; top.dataset.tip = 'PDF a tamaño real, para imprimir y cortar'; }
    refreshPlans();                                                    // (en todos los pasos: el peso y las planchas de «Datos de vuelo» salen de los planos del servidor)
    patchStats();
  }
  function resetTop() {
    const top = $('#b-export-top');
    if (top && top.dataset.foam) { top.innerHTML = top.dataset.foam; top.dataset.tip = top.dataset.was || ''; delete top.dataset.foam; delete top.dataset.was; }
  }

  // diseño que entra (plantilla, «Nuevo», archivo, asistente) sin «build»: sigue con el método elegido la última vez
  // y con los materiales que ya tienes (grosor, plancha, papel, hoja, solape); los métodos de construcción vuelven a los de su tipo
  function prepare(d) {
    if (d && !d.build && lsGet(LS_FAB, 'print3d') === 'balsa') { d.build = { method: 'balsa' }; return d; }      // (sus medidas las pone balsaui.js)
    if (d && !d.build && lsGet(LS_FAB, 'print3d') === 'foamboard') {
      const prev = C.d(), mat = prev && isFoam(prev) ? matOf(foamOf(prev)) : lsGet(LS_MAT, null);
      if (mat && typeof mat === 'object' && !(d.foam && typeof d.foam === 'object')) d.foam = { ...mat };
      ensureFoam(d, 'foamboard');
    }
    return d;
  }
  const api = {
    method(name) { if (name != null) setMethod(name); return methodOf(C.d()); },
    foamPlans() {
      return new Promise((resolve) => {
        const d = C.d();
        if (!isFoam(d)) { resolve(null); return; }
        const key = dKey(d) + '|' + afKey(d);
        if (plans && plansKey === key && !meta.loading) { resolve(plans); return; }
        waiters.push(resolve); refreshPlans(true);
      });
    },
    plansView(opts) {
      if (opts && typeof opts === 'object') {
        if (opts.open != null) { if (opts.open && C.steps()[C.step()].id !== 'foam-plans' && isFoam(C.d())) C.setStep(4); setPlansOpen(!!opts.open); }
        if (opts.legend) for (const [k, v] of Object.entries(opts.legend)) pv.legend(k, v);
        if (opts.select !== undefined) { pv.select(opts.select); if (opts.select) pv.zoomPart(opts.select); }
        if (opts.zoom != null) pv.zoom(opts.zoom);
        if (opts.hover !== undefined) pv.highlight(opts.hover);
      }
      return { ...pv.state(), view3d: f3.on && !pv.open, plates: f3.count(), summary: plans ? summaryText(plans) : null };
    },
    foamDownload: (kind) => downloadFile(kind === 'svg' || kind === 'dxf' || kind === 'guide' ? kind : 'pdf', null),
    fold, trace, foamWing: wings.api,
  };
  return { guest: (g, ask) => { guest = g; if (ask) choose = ask; }, steps, onStep, update, prepare, api, massItems, pickerExtra: (p) => wings.pickerExtra(p), plansView: pv, foam3d: f3 };
}
