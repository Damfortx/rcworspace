// Taller de aviones RC — palancas para probar los mandos («🎮 Servos y mandos» → Probar): dos palancas en pantalla (ratón y varios
// dedos a la vez), teclado y emisora real por USB (API Gamepad), con calibración corta. No sabe nada del avión: entrega
// {ail, ele, rud ∈ [-1, 1], thr, flap ∈ [0, 1]} con la convención única: ail + = palanca a la derecha, ele + = palanca hacia ATRÁS
// (sube el morro), rud + = a la derecha. La parte de arriba (lectura del mando) es pura y se prueba en node (test_linkgeo.mjs).

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const FUNCS = ['ail', 'ele', 'thr', 'rud'];
export const FUNC_NAME = { ail: 'Alerones', ele: 'Elevador', thr: 'Gas', rud: 'Timón', flap: 'Flaps' };
export const NEUTRAL = () => ({ ail: 0, ele: 0, rud: 0, thr: 0, flap: 0 });

// ------------------------------------------------------------------ emisora por USB (puro)
// ¿parece una emisora EdgeTX / OpenTX? (Chrome: «… Vendor: 1209 Product: 4f54»; Firefox: «1209-4f54-…»)
export const isRadio = (id) => /1209[^0-9a-f]+(product:\s*)?4f54|opentx|edgetx|radiomaster|tx16|jumper|frsky|flysky|taranis/i.test(String(id || ''));

/* Canales 1…8 en [-1, 1] tal como salen de la emisora. El navegador puede tomarla por un mando de juegos («standard») y entonces
   REORDENA: CH1, CH2, CH4 y CH5 son las cuatro palancas; CH3 y CH6 llegan como gatillos, que van de 0 a 1 en vez de −1 a 1.
   Sin reordenar («raw») los ejes son CH1 … CH8 en orden. */
export function readChannels(gp) {
  const a = Array.from(gp.axes || [], Number), b = gp.buttons || [], bv = (i) => { const q = b[i]; return q == null ? null : typeof q === 'object' ? +q.value : +q; };
  if (gp.mapping === 'standard') {
    const trig = (i) => { const v = bv(i); return v == null ? null : clamp(2 * v - 1, -1, 1); };
    return { kind: 'standard', ch: [a[0] ?? null, a[1] ?? null, trig(6), a[2] ?? null, a[3] ?? null, trig(7), null, null] };
  }
  return { kind: 'raw', ch: Array.from({ length: 8 }, (_, i) => (a[i] == null ? null : a[i])) };
}
/* Mapa por defecto (orden AETR). dir = signo con que el canal crudo se vuelve «nuestro» mando. En EdgeTX la palanca de elevador
   hacia delante da canal positivo: hacia atrás es negativo, de ahí el −1. Si la emisora está ajustada de otra forma, lo arregla la calibración. */
export const defaultMap = () => ({
  ail: { ch: 0, dir: 1, lo: -1, mid: 0, hi: 1 }, ele: { ch: 1, dir: -1, lo: -1, mid: 0, hi: 1 }, thr: { ch: 2, dir: 1, lo: -1, mid: 0, hi: 1 },
  rud: { ch: 3, dir: 1, lo: -1, mid: 0, hi: 1 }, flap: { ch: 4, dir: 1, lo: -1, mid: 0, hi: 1 },
});
// valor crudo → [-1, 1] pasando por el centro medido (dos rectas), con un pequeño punto muerto
export function norm(m, raw, dead = 0.02) {
  if (raw == null || !Number.isFinite(raw)) return null;
  const up = Math.max(1e-3, m.hi - m.mid), dn = Math.max(1e-3, m.mid - m.lo);
  let v = clamp(raw >= m.mid ? (raw - m.mid) / up : (raw - m.mid) / dn, -1, 1) * (m.dir < 0 ? -1 : 1);
  if (Math.abs(v) < dead) v = 0;
  return v + 0;
}
export function mapPad(gp, map = defaultMap()) {
  const { kind, ch } = readChannels(gp), out = { kind, ch };
  for (const f of ['ail', 'ele', 'rud']) out[f] = norm(map[f], ch[map[f].ch]);
  for (const f of ['thr', 'flap']) { const m = map[f], v = m && norm(m, ch[m.ch], 0); out[f] = v == null ? null : clamp((v + 1) / 2, 0, 1); }
  return out;
}

/* Calibración corta: se reconoce cada palanca por el canal que se mueve, así da igual el orden que ponga el navegador.
   push(ch) se llama en cada lectura; state() dice qué pedir. Al acabar, map trae canal, sentido y recorrido de cada mando. */
export const CAL_STEPS = [
  ['rest', 'Palancas sueltas y gas abajo', 'Un segundo sin tocarlas.'],
  ['ail', 'Mueve los alerones a la derecha', 'Hasta el tope y suelta.'],
  ['ele', 'Tira del elevador hacia atrás', 'Hasta el tope y suelta.'],
  ['rud', 'Mueve el timón a la derecha', 'Hasta el tope y suelta.'],
  ['thr', 'Sube el gas del todo', 'Un segundo arriba.'],
  ['range', 'Haz círculos con las dos palancas', 'Por todos los topes; al final, gas abajo.'],
];
export function createCalibrator(old = null, now = () => performance.now()) {
  let i = 0, rest = null, still = null, t0 = now(), hold = 0, done = false, map = defaultMap(), lo = null, hi = null, cand = null;
  const used = () => FUNCS.filter((f) => map[f].set).map((f) => map[f].ch), notes = [];
  const next = () => { i++; cand = null; hold = 0; t0 = now(); };
  function push(ch) {
    if (done) return;
    const t = now(), step = CAL_STEPS[i][0];
    if (lo) ch.forEach((v, k) => { if (v != null) { lo[k] = Math.min(lo[k], v); hi[k] = Math.max(hi[k], v); } });
    if (step === 'rest') {
      if (!still || ch.some((v, k) => v != null && Math.abs(v - still[k]) > 0.04)) { still = ch.slice(); t0 = t; return; }
      if (t - t0 > 700) { rest = ch.slice(); lo = ch.map((v) => v ?? 0); hi = ch.map((v) => v ?? 0); next(); }
      return;
    }
    if (step === 'range') {
      const wide = FUNCS.every((f) => hi[map[f].ch] - lo[map[f].ch] > 1.2 * Math.abs(map[f].peak - rest[map[f].ch]) || f === 'thr');
      const back = Math.abs(ch[map.thr.ch] - rest[map.thr.ch]) < 0.12;
      if ((wide && back && t - t0 > 1500) || t - t0 > 20000) finish();
      return;
    }
    // la palanca pedida = el canal libre que más se aleja de su reposo
    const free = ch.map((v, k) => (v == null || used().includes(k) ? -1 : Math.abs(v - rest[k]))), k = free.indexOf(Math.max(...free));
    if (!cand && free[k] > 0.45) cand = { k, peak: ch[k] };
    if (!cand) return;
    if (Math.abs(ch[cand.k] - rest[cand.k]) > Math.abs(cand.peak - rest[cand.k])) { cand.peak = ch[cand.k]; hold = t; }
    if (!hold) hold = t;
    const d = Math.abs(ch[cand.k] - rest[cand.k]), top = Math.abs(cand.peak - rest[cand.k]);
    if (step === 'thr' ? d > 0.9 * top && t - hold > 500 : d < 0.25 * top) {
      map[step] = { ch: cand.k, dir: cand.peak > rest[cand.k] ? 1 : -1, peak: cand.peak, set: true };
      next();
    }
  }
  function finish() {
    for (const f of FUNCS) {
      const m = map[f], a = lo[m.ch], b = hi[m.ch];
      let mid = f === 'thr' ? (a + b) / 2 : rest[m.ch];
      // si sólo se movió hacia un lado, el otro se supone igual de largo
      let L = Math.min(a, f === 'thr' ? a : mid - 0.6 * (b - mid)), H = Math.max(b, f === 'thr' ? b : mid + 0.6 * (mid - a));
      if (f !== 'thr') { L = Math.max(-1, L); H = Math.min(1, H); }
      map[f] = { ch: m.ch, dir: m.dir, lo: L, mid, hi: H };
      if (b - a < 1.4) notes.push(`${FUNC_NAME[f]}: el recorrido llega corto (${Math.round((b - a) * 50)} %). Se ha estirado para usarlo entero.`);
    }
    const taken = FUNCS.map((f) => map[f].ch), fl = [4, 5, 6, 7, 0, 1, 2, 3].find((k) => !taken.includes(k));
    map.flap = { ch: fl, dir: 1, lo: -1, mid: 0, hi: 1 };
    done = true;
  }
  return {
    push, skip: () => { if (i < CAL_STEPS.length - 1 && i > 0) { map[CAL_STEPS[i][0]] = { ...(old || defaultMap())[CAL_STEPS[i][0]], set: true, peak: 1 }; next(); } else if (i) finish(); },
    state: () => ({ i, n: CAL_STEPS.length, key: CAL_STEPS[Math.min(i, CAL_STEPS.length - 1)][0], title: CAL_STEPS[Math.min(i, CAL_STEPS.length - 1)][1], help: CAL_STEPS[Math.min(i, CAL_STEPS.length - 1)][2], done, map, notes }),
  };
}

// ------------------------------------------------------------------ palancas en pantalla
const LS_MODE = 'mech3d.plane.radio.mode', LS_CAL = 'mech3d.plane.radio.cal';
const lsGet = (k, f) => { try { const s = localStorage.getItem(k); return s == null ? f : JSON.parse(s); } catch { return f; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* ventana privada */ } };
// qué lleva cada palanca: [izquierda x, izquierda y, derecha x, derecha y]
const MODES = { 1: ['rud', 'ele', 'ail', 'thr'], 2: ['rud', 'thr', 'ail', 'ele'] };
/* cada palanca lleva arriba el nombre de lo que mueve: «Gas · Timón» */

/* host = dónde se ponen; opts = {mode, has: {flap, thr}, onInput(v, fuente), onPad(estado)}.
   Devuelve {el, value(), set(v, fuente), setMode(m), setHas(h), center(), pad(), calibrate(), cancelCal(), tick(dt), start(), stop()} */
export function createSticks(host, opts = {}) {
  let mode = +(opts.mode || lsGet(LS_MODE, 2)) === 1 ? 1 : 2, has = { flap: false, thr: true, ...(opts.has || {}) }, on = false;
  const val = NEUTRAL(), drag = [null, null], keys = new Set();
  let source = '', cal = null, pad = null, padArmed = false, padLast = null, padT = 0, lowT = 0;
  const el = document.createElement('div');
  el.className = 'rsticks';
  const side = (i) => `<div class="rstk" data-i="${i}" role="application" tabindex="0"><span class="rt"></span><i class="cx"></i><i class="cy"></i><b class="knob"></b></div>`;
  el.innerHTML = `${side(0)}<div class="rmidc"><div class="rrowc"><button type="button" class="rcen" data-tip="Todo a neutro" data-key="Espacio">Centrar</button>
    <label class="rflap" hidden><span>Flaps</span><input type="range" min="0" max="1" step="0.01" value="0" aria-label="Flaps"></label></div></div>${side(1)}`;
  host.append(el);
  const pads = [...el.querySelectorAll('.rstk')], flap = el.querySelector('.rflap input');

  const fx = (i) => MODES[mode][i * 2], fy = (i) => MODES[mode][i * 2 + 1];
  // mando ↔ posición de la palanca (x derecha +, y arriba +): elevador atrás = abajo; gas 0…1 = abajo…arriba
  const toY = (f, v) => (f === 'thr' ? 2 * v - 1 : -v), fromY = (f, y) => (f === 'thr' ? (y + 1) / 2 : -y);
  function labels() {
    pads.forEach((p, i) => {
      p.querySelector('.rt').textContent = `${FUNC_NAME[fy(i)]} · ${FUNC_NAME[fx(i)]}`;
      p.classList.toggle('nothr', fy(i) === 'thr' && !has.thr);
      p.setAttribute('aria-label', `Palanca ${i ? 'derecha' : 'izquierda'}: ${FUNC_NAME[fx(i)].toLowerCase()} y ${FUNC_NAME[fy(i)].toLowerCase()}`);
    });
    el.querySelector('.rflap').hidden = !has.flap;
  }
  function paint() {
    pads.forEach((p, i) => {
      const x = val[fx(i)], y = toY(fy(i), val[fy(i)]), k = p.querySelector('.knob');
      k.style.transform = `translate(${(x * 38).toFixed(2)}cqw, ${(-y * 38).toFixed(2)}cqw)`;
    });
    if (document.activeElement !== flap || source !== 'dedo') flap.value = String(val.flap);
  }
  function put(v, src) {
    let ch = false;
    for (const k of Object.keys(val)) if (v[k] != null && Number.isFinite(+v[k])) { const q = clamp(+v[k], k === 'thr' || k === 'flap' ? 0 : -1, 1); if (q !== val[k]) { val[k] = q; ch = true; } }
    if (src) source = src;
    if (ch) { paint(); if (opts.onInput) opts.onInput(val, source); }
  }
  // ---- ratón y dedos (cada palanca con su propio puntero: se pueden mover las dos a la vez)
  pads.forEach((p, i) => {
    const move = (e) => {
      const r = p.getBoundingClientRect(), q = 0.38 * r.width;
      const x = clamp((e.clientX - r.left - r.width / 2 - drag[i].dx) / q, -1, 1), y = clamp(-(e.clientY - r.top - r.height / 2 - drag[i].dy) / q, -1, 1);
      const snap = (v) => (Math.abs(v) < 0.045 ? 0 : Math.abs(v) > 0.985 ? Math.sign(v) : v);
      put({ [fx(i)]: snap(x), [fy(i)]: fy(i) === 'thr' ? fromY('thr', y) : snap(fromY(fy(i), y)) }, 'dedo');
    };
    p.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      e.preventDefault(); p.setPointerCapture(e.pointerId); p.focus({ preventScroll: true });
      // si se agarra el pomo, no salta; si se toca fuera, va a donde se tocó
      const kr = p.querySelector('.knob').getBoundingClientRect(), dx = e.clientX - (kr.left + kr.width / 2), dy = e.clientY - (kr.top + kr.height / 2);
      drag[i] = Math.hypot(dx, dy) < kr.width * 0.6 ? { id: e.pointerId, dx, dy } : { id: e.pointerId, dx: 0, dy: 0 };
      p.classList.add('on'); if (opts.onGrab) opts.onGrab(); move(e);
    });
    p.addEventListener('pointermove', (e) => { if (drag[i] && drag[i].id === e.pointerId) move(e); });
    const up = (e) => { if (drag[i] && drag[i].id === e.pointerId) { drag[i] = null; p.classList.remove('on'); } };
    p.addEventListener('pointerup', up); p.addEventListener('pointercancel', up); p.addEventListener('lostpointercapture', up);
  });
  flap.addEventListener('input', () => { if (opts.onGrab) opts.onGrab(); put({ flap: +flap.value }, 'dedo'); });
  el.querySelector('.rcen').onclick = () => { if (opts.onGrab) opts.onGrab(); center(); };
  // ---- teclado: W A S D = palanca izquierda, flechas = derecha, espacio = centrar
  const KEY = { a: [0, 'x', -1], d: [0, 'x', 1], w: [0, 'y', 1], s: [0, 'y', -1], arrowleft: [1, 'x', -1], arrowright: [1, 'x', 1], arrowup: [1, 'y', 1], arrowdown: [1, 'y', -1] };
  const typing = (t) => t && ((t.tagName === 'INPUT' && !/^(checkbox|button|radio)$/.test(t.type)) || /^(TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);
  function onKey(e) {
    if (!on || e.ctrlKey || e.metaKey || e.altKey || typing(e.target) || document.querySelector('dialog[open]')) return;
    const k = e.key.toLowerCase(), space = k === ' ';
    if (space && e.target.closest && e.target.closest('button, summary, a')) return;
    if (!KEY[k] && !space) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (e.type === 'keyup') { keys.delete(k); return; }
    if (space) { if (opts.onGrab) opts.onGrab(); center(); return; }
    if (!keys.has(k) && opts.onGrab) opts.onGrab();
    keys.add(k); source = 'teclado';
  }
  addEventListener('keydown', onKey, true); addEventListener('keyup', onKey, true);
  const drop = () => keys.clear();
  addEventListener('blur', drop);

  function center() { keys.clear(); put({ ail: 0, ele: 0, rud: 0, thr: 0, flap: 0 }, 'centrar'); }

  // ---- emisora por USB
  function findPad() {
    const list = navigator.getGamepads ? [...navigator.getGamepads()].filter((g) => g && g.connected !== false) : [];
    return list.find((g) => isRadio(g.id)) || list.find((g) => (g.axes || []).length >= 4) || null;
  }
  function readPad() {
    const gp = findPad(), was = pad && pad.id;
    if (!gp) { if (pad) { pad = null; cal = null; padLast = null; padArmed = false; if (source === 'usb') center(); } return tellPad(); }
    if (was !== gp.id) { const c = (lsGet(LS_CAL, {}) || {})[gp.id]; pad = { id: gp.id, map: c || defaultMap(), calibrated: !!c }; padArmed = false; padLast = null; padT = performance.now(); lowT = 0; }
    const r = mapPad(gp, pad.map); pad.radio = isRadio(gp.id); pad.kind = r.kind; pad.ch = r.ch; pad.now = r;
    if (cal) {
      cal.push(r.ch);
      const S = cal.state();
      if (S.done) { pad.map = S.map; pad.calibrated = true; pad.notes = S.notes; const all = lsGet(LS_CAL, {}) || {}; all[gp.id] = S.map; lsSet(LS_CAL, all); cal = null; padLast = null; }
      return tellPad();
    }
    // el gas no «salta»: primero hay que verlo abajo un momento (al conectar, el navegador da ceros que aún no son de verdad)
    const T = performance.now();
    if (r.thr == null || r.thr >= 0.06 || T - padT < 350) lowT = 0; else if (!lowT) lowT = T; else if (T - lowT > 250) padArmed = true;
    pad.armed = padArmed;
    // una emisora quieta tiembla un poco: sólo toma el mando si alguna palanca se mueve de verdad desde donde estaba
    const keysOn = ['ail', 'ele', 'rud', 'thr', 'flap'];
    if (!padLast || T - padT < 350) padLast = { ...r };
    else if (source !== 'usb' && !drag[0] && !drag[1] && keysOn.some((k) => r[k] != null && Math.abs(r[k] - (padLast[k] ?? 0)) > 0.12)) { if (opts.onGrab) opts.onGrab(); source = 'usb'; }
    if (source === 'usb') padLast = { ...r };
    if (source === 'usb' && !drag[0] && !drag[1]) put({ ail: r.ail, ele: r.ele, rud: r.rud, thr: padArmed ? r.thr : 0, ...(has.flap ? { flap: r.flap } : {}) }, 'usb');
    return tellPad();
  }
  let padKey = '';
  function tellPad() {
    if (!opts.onPad) return;
    const c = cal && cal.state(), k = JSON.stringify([pad && pad.id, pad && pad.kind, pad && pad.calibrated, pad && pad.armed, c && c.i, source === 'usb']);
    if (k !== padKey || (pad && opts.live)) { padKey = k; opts.onPad(padState()); }
  }
  const padState = () => ({ supported: !!navigator.getGamepads, secure: window.isSecureContext !== false, pad: pad ? { ...pad } : null, cal: cal ? cal.state() : null, using: source === 'usb' });
  const wake = () => { readPad(); };
  addEventListener('gamepadconnected', wake); addEventListener('gamepaddisconnected', wake);

  // un paso (dt en s): vuelta al centro con muelle, teclas y emisora
  function tick(dt) {
    if (!on) return;
    if (source !== 'usb' || cal) {
      const v = {}, K = {};
      for (const k of keys) { const [i, ax, s] = KEY[k]; const f = ax === 'x' ? fx(i) : fy(i), q = `${f}`; K[q] = (K[q] || 0) + (ax === 'y' && f !== 'thr' ? -s : s); }
      const e = 1 - Math.exp(-dt * 16), rate = dt * 3.2;
      pads.forEach((_, i) => {
        if (drag[i]) return;
        for (const f of [fx(i), fy(i)]) {
          if (f === 'thr') { if (K.thr) v.thr = clamp(val.thr + K.thr * dt * 0.8, 0, 1); continue; }
          if (K[f]) v[f] = clamp(val[f] + K[f] * rate, -1, 1);
          else if ((source === 'dedo' || source === 'teclado') && val[f]) { const n = val[f] * (1 - e); v[f] = Math.abs(n) < 0.004 ? 0 : n; }
        }
      });
      if (Object.keys(v).length) put(v);
    }
    readPad();
  }
  labels(); paint();
  return {
    el, tick, center, value: () => ({ ...val }), get source() { return source; }, get mode() { return mode; },
    set: (v, src = 'programa') => put(v, src),
    setMode(m) { mode = +m === 1 ? 1 : 2; lsSet(LS_MODE, mode); labels(); paint(); return mode; },
    setHas(h) { has = { ...has, ...h }; labels(); },
    pad: padState, busy: () => !!(drag[0] || drag[1] || keys.size),
    calibrate() { if (pad) { cal = createCalibrator(pad.map); padKey = ''; tellPad(); } return !!pad; },
    skipCal() { if (cal) cal.skip(); }, cancelCal() { cal = null; padKey = ''; tellPad(); },
    resetCal() { if (pad) { const all = lsGet(LS_CAL, {}) || {}; delete all[pad.id]; lsSet(LS_CAL, all); pad.map = defaultMap(); pad.calibrated = false; padKey = ''; tellPad(); } },
    flip(f) { if (pad && pad.map[f]) { pad.map[f].dir *= -1; const all = lsGet(LS_CAL, {}) || {}; all[pad.id] = pad.map; lsSet(LS_CAL, all); } },
    start() { on = true; padKey = ''; readPad(); tellPad(); }, stop() { on = false; cal = null; drag[0] = drag[1] = null; keys.clear(); source = ''; Object.assign(val, NEUTRAL()); paint(); },
    destroy() { removeEventListener('keydown', onKey, true); removeEventListener('keyup', onKey, true); removeEventListener('blur', drop); removeEventListener('gamepadconnected', wake); removeEventListener('gamepaddisconnected', wake); el.remove(); },
  };
}
