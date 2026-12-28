  // «Trazar» guarda su propia plancha: se le da la del panel al entrar y, si la cambiaste allí, el panel la toma al salir
  let tracing = false;
  new MutationObserver(() => {
    const on = document.body.classList.contains('trace-on');
    if (tracing && !on && foam()) { const q = P.trace.data(), f = D().foam || {}, r = Math.round; if (q && q.sheet && q.sheet.w && (r(q.sheet.w) !== r(f.sheet[0]) || r(q.sheet.h) !== r(f.sheet[1]))) { S.sheets = null; P.set('foam.sheet', [q.sheet.w, q.sheet.h]); } if (q && +q.thickness && +q.thickness !== +f.thickness) P.set('foam.thickness', +q.thickness); }
    tracing = on;
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });

