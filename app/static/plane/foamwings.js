// Taller de aviones RC — «¿Cómo hacer el ala?» de FOAMBOARD (docs/avion/specs/foam_wings_spec.md §4; contrato: interfaz_wings.md).
// Tres sitios: las tarjetas del paso «Método», el corte grande del ala sobre el avión («#wg-dock») y el corte pequeño de la ventana de perfiles.
// El dibujo sale al momento con foamwinggeo.js; peso, resistencia y elección los da el servidor (POST /api/plane/foam/wings).
// createFoamWings(view, H): H = {d, getAf, isFoam, foamOf, commit, renderStep, update, toast, stepId}
// Pruebas y otros módulos: window.plane.foamWing = {methods(), recommend(), set(id, ala), improve(), dock(on), mode('now'|'before'), pick(ala), state()}
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
import { datum } from './flight.js?v=1';
import { esc, fmt, lsGet, lsSet, errText } from './ui.js?v=1';
import { station, recommend as localRec, localCut, fitOf, NEW, FAMILY } from './foamwinggeo.js?v=1';
import { wingKinds, kindLabel } from './geom.js?v=3';

const URL_ = '/api/plane/foam/wings', LS_V = 'mech3d.plane.wingcut';
// nombres por si el servidor aún no ha contestado (los buenos vienen en cada opción)
const NAME = { skin: 'Piel ligera', shells: 'Dos conchas', reflex: 'Reflex', solid: 'Maciza lijada', kfm: 'KFm ligera', ft_fold: 'Ala plegada', kfm2: 'KFm-2', flat: 'Placa plana' };
const WHY = {
  flat: 'Tu perfil tiene el fondo plano.', semi: 'Tu perfil es un poco curvo por debajo.', symmetric: 'Tu perfil es igual por arriba y por abajo.',
  hollow: 'Tu perfil es hueco por debajo.', reflex: 'Tu perfil levanta la cola.',
};
const LEVEL = ['', 'Fácil', 'Media', 'Difícil'];
const OLD = ['ft_fold', 'kfm2', 'flat'];
const isOld = (id) => OLD.includes(id);
const hasCtl = (d, k) => { const w = (d && d[k]) || {}; return Array.isArray(w.controls) ? w.controls.length > 0 : !!((w.ailerons && w.ailerons.on) || (w.elevons && w.elevons.on)); };

// ------------------------------------------------------------------ el dibujo del corte
const C = { foam: '#f4f0e6', paper: '#c07a2c', nose: '#ffe2a8', spar: '#6fce83', rod: '#2b2f36', ctrl: '#cfe4ff', rib: '#a493f5', af: '#35c3ff', far: '#ff5a4f' };
const FILL = { skin_low: C.foam, skin_up: C.foam, base: C.foam, step: '#ece2cb', dbl: '#e0d3b4', nose: C.nose, spar: C.spar, rod: C.rod, ctrl: C.ctrl, low: C.ctrl, front: C.spar };
const LEG = [['foam', 'Espuma', C.foam], ['paper', 'Papel', C.paper], ['spar', 'Larguero', C.spar], ['rib', 'Costilla', C.rib], ['af', 'Tu perfil', C.af], ['far', 'Diferencia', C.far]];
const TAG = { skin_up: 'Cara de arriba', skin_low: 'Cara de abajo', nose: 'Borde redondo', spar: 'Larguero', rib: 'Costilla', rod: 'Varilla', ctrl: 'Mando', low: 'Cara de abajo del mando', front: 'Frente del mando', base: 'Placa de abajo', step: 'Capa de arriba', dbl: 'Refuerzo' };

// cut = CORTE del contrato; o = {w, h (máx.), names, stale}. A escala: 1 mm mide lo mismo a lo largo y a lo alto (el papel se dibuja más gordo para que se vea)
export function cutSvg(cut, o = {}) {
  const w = o.w || 290, big = w > 420, names = !!o.names, padX = big ? 16 : 7, c = cut.chord, all = [...cut.airfoil, ...(cut.built || []), ...(cut.pieces || []).flatMap((p) => p.poly)];
  let z0 = Infinity, z1 = -Infinity, x0 = 0, x1 = c;
  for (const [x, z] of all) { z0 = Math.min(z0, z); z1 = Math.max(z1, z); x0 = Math.min(x0, x); x1 = Math.max(x1, x); }
  const top = names ? 30 : big ? 10 : 5, bot = names ? 30 : big ? 10 : 5, k = Math.min((w - 2 * padX) / (x1 - x0), ((o.h || 1e4) - top - bot) / (z1 - z0)), ox = (w - (x1 - x0) * k) / 2 - x0 * k, h = top + bot + (z1 - z0) * k;
  const X = (x) => +(ox + x * k).toFixed(1), Z = (z) => +(top + (z1 - z) * k).toFixed(1), path = (P, close) => 'M' + P.map(([x, z]) => `${X(x)},${Z(z)}`).join('L') + (close ? 'Z' : '');
  const pw = Math.max(1.3, Math.min(3.2, 0.6 * k)), P = cut.pieces || [], out = [];
  for (const p of P) if (p.what === 'rib') out.push(`<path d="${path(p.poly, 1)}" fill="${C.rib}" fill-opacity=".42" data-what="rib"/>`);
  for (const p of P) {
    if (p.what === 'rib') continue;
    out.push(`<path d="${path(p.poly, 1)}" fill="${FILL[p.what] || C.foam}" stroke="#0c0f14" stroke-width="${big ? 0.8 : 0.5}" data-what="${esc(p.what)}"${p.what === 'rod' ? ' style="stroke:#fff"' : ''}/>`);
    for (const l of p.paper || []) out.push(`<path d="${path(l)}" fill="none" stroke="${C.paper}" stroke-width="${pw}" stroke-linejoin="round" data-what="paper"/>`);
  }
  // lo que queda entre los dos contornos (dentro de uno y fuera del otro) = donde el ala se separa del perfil
  if (cut.built && cut.built.length) out.push(`<path d="${path(cut.airfoil, 1)} ${path(cut.built, 1)}" fill="${C.far}" fill-opacity=".55" fill-rule="evenodd" data-what="far"/>`);
  out.push(`<path d="${path(cut.airfoil, 1)}" fill="none" stroke="${C.af}" stroke-width="${big ? 1.7 : 1}"${big ? ' stroke-dasharray="9 5"' : ''} data-what="af"/>`);
  let lab = '';
  if (names && P.length) {
    const seen = new Set(), up = [], dn = [];
    for (const p of P) {
      if (seen.has(p.what) || !TAG[p.what]) continue;
      // de las costillas se nombra el trozo más largo; de lo demás, la primera pieza
      const same = P.filter((q) => q.what === p.what), len = (q) => Math.max(...q.poly.map((a) => a[0])) - Math.min(...q.poly.map((a) => a[0])), q = same.sort((a, b) => len(b) - len(a))[0];
      seen.add(p.what);
      const a = Math.min(...q.poly.map((v) => v[0])), b = Math.max(...q.poly.map((v) => v[0])), above = ['skin_up', 'spar', 'ctrl', 'step', 'dbl'].includes(p.what);
      const f = { skin_up: 0.72, skin_low: 0.78, nose: 0.5, spar: 0.5, rib: 0.35, low: 0.6, front: 0.5, ctrl: 0.6, step: 0.75, dbl: 0.5, base: 0.7 }[p.what] ?? 0.5, x = a + (b - a) * f;
      const near = q.poly.filter((v) => Math.abs(v[0] - x) <= Math.max(1.5, (b - a) * 0.12)), zs = (near.length ? near : q.poly).map((v) => v[1]);
      (above ? up : dn).push({ t: TAG[p.what], x: X(x), y: Z((Math.max(...zs) + Math.min(...zs)) / 2) });
    }
    const row = (L, y, dir) => {
      L.sort((a, b) => a.x - b.x);
      const W = (s) => s.t.length * 6.7 + 12; let px = 4;
      L.forEach((s) => { s.lx = Math.max(px, s.x - W(s) / 2); px = s.lx + W(s) + 4; });
      let lim = w - 4; for (const s of [...L].reverse()) { s.lx = Math.min(s.lx, lim - W(s)); lim = s.lx - 4; }
      return L.map((s) => { const m = s.lx + W(s) / 2; return `<g class="wg-lb"><path d="M${m.toFixed(1)},${y + (dir > 0 ? 4 : -12)}L${s.x},${s.y}"/><circle cx="${s.x}" cy="${s.y}" r="2.6"/><text x="${m.toFixed(1)}" y="${y}" text-anchor="middle">${esc(s.t)}</text></g>`; }).join('');
    };
    lab = row(up, 15, 1) + row(dn, h - 8, -1);
  }
  return `<svg class="wg-cut${o.stale ? ' stale' : ''}" viewBox="0 0 ${w} ${h.toFixed(0)}" width="${w}" height="${h.toFixed(0)}" role="img" aria-label="Ala cortada: ${esc(o.name || '')}">${out.join('')}${lab}</svg>`;
}

export function createFoamWings(view, H) {
  const O = { names: true, open: true, ...(lsGet(LS_V, null) || {}) }, S = { kind: 'wing', only: false, mode: 'now', more: false, opts: false, loading: false, error: null, missing: false, ms: 0, told: null };
  const cache = new Map();                                             // respuestas del servidor por diseño (las últimas 16)
  let ctl = null, debT = 0, last = null, lastAf = null, want = null, pickT = 0, pickCtl = null;
  const saveO = () => lsSet(LS_V, O);

  // ------------------------------------------------------------------ el diseño
  const kinds = () => { const k = wingKinds(H.d()); return k.length ? k : ['wing']; };
  const kind = () => (kinds().includes(S.kind) ? S.kind : 'wing');
  const methodOf = (d, k) => { const f = H.foamOf(d); return (f.wing_methods && f.wing_methods[k]) || f.wing_method; };
  // lo que se manda (la técnica elegida no cambia la respuesta: vienen todas, así cambiar de técnica es inmediato)
  const bodyOf = (d) => { const { name, paint, assist, balanceLab, ...r } = d, { wing_methods, ...f } = H.foamOf(d); return JSON.stringify({ ...r, foam: { ...f, wing_method: 'auto' } }); };
  const keyOf = (d) => bodyOf(d);
  const surfOf = (j, k) => j && j.surfaces.find((s) => s.kind === k);
  // la respuesta de ESTE diseño, y si no ha llegado, la última (con fresh = false: los números se enseñan apagados)
  const answer = () => { const j = cache.get(keyOf(H.d())); return { j: j || last, fresh: !!j }; };

  // lo que se sabe del ala k ahora mismo, mezclando servidor y cuentas del navegador
  function info(k = kind()) {
    const d = H.d(), { j, fresh } = answer(), s = surfOf(j, k), q = station(d, k, H.getAf, H.foamOf(d)), loc = localRec(q), m = methodOf(d, k);
    const rec = fresh && s ? s.recommended : loc.id, chosen = m === 'auto' ? rec : m, opt = s && (s.options.find((o) => o.id === chosen) || (s.before.id === chosen ? s.before : null));
    return { k, d, s, fresh, q, rec, chosen, manual: m !== 'auto', opt, before: s && s.before, why: fresh && s ? s.why : WHY[loc.class] || '', cls: fresh && s ? s.airfoil.class : loc.class };
  }
  // el corte de una técnica: el del servidor si es de este diseño; si no, el del navegador
  function cutOf(I, id) {
    const o = I.s && (I.s.options.find((x) => x.id === id) || (I.s.before.id === id ? I.s.before : null));
    if (I.fresh && o && o.section) return o.section;
    return localCut(I.q, id, o && o.rods) || (o && o.section ? { ...o.section, old: true } : null);
  }
  const nameOf = (I, id) => { const o = I.s && (I.s.options.find((x) => x.id === id) || (I.s.before.id === id ? I.s.before : null)); return (o && o.name) || NAME[id] || id; };

  // ------------------------------------------------------------------ servidor
  async function post(body, signal) {
    const r = await fetch(URL_, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, signal });
    if (!r.ok) throw Object.assign(new Error(await errText(r)), { status: r.status });
    const j = await r.json();
    if (!j || !Array.isArray(j.surfaces)) throw new Error('respuesta inesperada del servidor');
    return j;
  }
  const keep = (key, j) => { cache.delete(key); cache.set(key, j); while (cache.size > 16) cache.delete(cache.keys().next().value); };
  function ask(now = false) {
    if (S.missing || !H.isFoam(H.d())) return;
    const key = keyOf(H.d());
    if (cache.has(key)) { if (ctl) { ctl.abort(); ctl = null; } clearTimeout(debT); want = null; S.loading = false; S.error = null; last = cache.get(key); return; }
    if (want === key) return;
    want = key; S.loading = true; S.error = null; clearTimeout(debT);
    if (ctl) { ctl.abort(); ctl = null; }
    debT = setTimeout(async () => {
      const my = ctl = new AbortController(), t0 = performance.now();
      try {
        const j = await post(key, my.signal);
        if (ctl !== my) return;
        S.ms = Math.round(performance.now() - t0); keep(key, j); last = j; S.error = null;
      } catch (err) {
        if (err.name === 'AbortError' || ctl !== my) return;
        if (err.status === 404 || err.status === 405) S.missing = true;                  // servidor sin actualizar: queda el selector de antes
        S.error = String(err.message || err);
      }
      ctl = null; want = null; S.loading = false;
      if (S.missing) H.renderStep(); else { advise(); paint(); }
    }, now ? 0 : 220);
  }

  // ------------------------------------------------------------------ elegir
  function set(id, k = null) {
    const d = H.d();
    if (id !== 'auto' && !NEW.includes(id) && !isOld(id)) return state();
    const f = { ...H.foamOf(d) }, many = kinds().length > 1;
    if (many && (k || S.only)) f.wing_methods = { ...(f.wing_methods || {}), [k || kind()]: id };
    else { f.wing_method = id; delete f.wing_methods; }
    d.foam = f; S.told = null; S.mode = 'now';
    H.commit(); H.renderStep(); H.update(); paint();
    return state();
  }
  function setOpt(name, v) { const d = H.d(), f = { ...H.foamOf(d) }; f.wing_opts = { ...(f.wing_opts || {}), [name]: v }; d.foam = f; H.commit(); H.update(); paint(); }

  // cambió el perfil: si la técnica es automática, cambia sola y se dice; si se eligió a mano, no se toca y se avisa
  function advise() {
    const d = H.d(); if (!H.isFoam(d)) { lastAf = null; return; }
    const now = kinds().map((k) => { const I = info(k); return { k, af: d[k].airfoil, rec: I.rec, chosen: I.chosen, manual: I.manual, fresh: I.fresh, name: nameOf(I, I.rec), why: I.why }; });
    if (!now.every((x) => x.fresh)) return;                            // (se decide con lo que diga el servidor)
    const id = d.name + '|' + kinds().join();
    if (lastAf && lastAf.id === id) {
      for (const x of now) {
        const p = lastAf.now.find((y) => y.k === x.k);
        if (!p || p.af === x.af || p.rec === x.rec) continue;
        if (!x.manual) H.toast(`Técnica del ala: «${x.name}»`, 'ok', 5000);
        else if (x.chosen !== x.rec) { S.told = x.k; H.toast(`Para este perfil conviene «${x.name}»`, '', 6000); }
        break;
      }
    }
    lastAf = { id, now };
  }

  // ------------------------------------------------------------------ trozos de interfaz
  const dots = (n) => `<span class="wg-lv l${n}" data-tip="Dificultad"><i></i><i></i><i></i> ${LEVEL[n] || ''}</span>`;
  const like = (p) => `<span class="wg-fit ${p >= 90 ? 'g' : p >= 70 ? 'y' : 'r'}">${fmt(p)} % <small>parecido</small></span>`;
  const g = (v) => `${fmt(Math.round(v))} g`;
  function cardHtml(I, id, w) {
    const o = (I.s && (I.s.options.find((x) => x.id === id) || (I.s.before.id === id ? I.s.before : null))) || { name: NAME[id] }, on = I.chosen === id, rec = I.rec === id, cut = cutOf(I, id), fit = I.fresh ? o.fit : cut && cut.built && !cut.old ? fitOf(cut) : null;
    const weak = I.fresh && o.strength && !o.strength.ok, porque = [on || rec ? o.short : o.reason, rec ? I.why : ''].filter(Boolean).map((t) => String(t).replace(/([^.!?…])$/, '$1.')).join(' ');
    return `<button type="button" class="wg-card${on ? ' on' : ''}${rec ? ' rec' : ''}" data-wg="set" data-id="${id}" aria-pressed="${on}"${tip(porque)}>
      <span class="wg-h"><b>${esc(o.name || NAME[id])}</b>${rec && !on ? '<em class="rc">Recomendada</em>' : ''}${on ? `<em class="ok">${ic('listo', 's')}${rec ? 'Recomendada' : 'Elegida'}</em>` : ''}</span>
      ${cut ? cutSvg(cut, { w, h: 74, name: o.name, stale: !!cut.old }) : ''}
      <span class="wg-n${I.fresh ? '' : ' wait'}"><b>${o.mass_g ? g(o.mass_g) : '…'}</b>${o.level ? dots(o.level) : ''}${fit ? like(fit.pct) : ''}</span>
      ${weak ? `<span class="wg-weak">${ic('aviso', 's in')} ${esc(o.strength.text || 'Poca resistencia (estimada)')}</span>` : ''}</button>`;
  }
  // el peso y lo que se ahorra frente a la técnica de antes (todas las alas juntas)
  function massHtml() {
    const L = kinds().map((k) => info(k)), was = L.reduce((a, I) => a + (I.before ? I.before.mass_g : 0), 0), now = L.reduce((a, I) => a + (I.opt && I.opt.mass_g ? I.opt.mass_g : NaN), 0);
    if (!(was > 0)) return '';
    if (!Number.isFinite(now)) return '';
    const p = Math.round(100 * (1 - now / was)), mx = Math.max(was, now), same = L.every((I) => I.before && I.chosen === I.before.id);
    if (same) return `<div class="wg-mass"><div><span>Peso</span><i style="--w:100%"></i><b>${g(was)}</b></div></div>`;
    return `<div class="wg-mass${L[0].fresh ? '' : ' wait'}"><div class="now" style="grid-template-columns:auto 1fr auto"><span class="u-lab" tabindex="0"${tip(`Espuma, papel, varillas y cola ${L.length > 1 ? 'de todas las alas' : 'del ala entera'}, sin servos. Con «${NAME[L[0].before.id]}» son ${g(was)}.`)}>Peso</span><i style="--w:${(100 * now / mx).toFixed(0)}%"></i><b>${g(now)}${p ? ` · ${p > 0 ? '−' : '+'}${fmt(Math.abs(p))} %` : ''}</b></div></div>`;
  }
  const varillas = (o) => [o.rods && o.rods.n ? `Lleva ${o.rods.text}.` : '', o.rods && o.rods.tubes ? o.rods.tubes : ''].filter(Boolean).join(' ');
  function tabsHtml() {
    const ks = kinds(); if (ks.length < 2) return '';
    return `<div class="seg wg-tabs">${ks.map((k) => `<button type="button" data-wg="kind" data-id="${k}" class="${k === kind() ? 'on' : ''}" aria-pressed="${k === kind()}">${esc(kindLabel(H.d(), k))}</button>`).join('')}</div>`;
  }
  function stepHtml() { return `<div id="wg-step">${stepBody()}</div>`; }
  function stepBody() {
    const I = info(), s = I.s, w = 272, opts = s ? s.options : NEW.map((id) => ({ id, ok: true })), old = isOld(I.chosen), can = opts.filter((o) => o.ok), no = opts.filter((o) => !o.ok && !(o.id === I.chosen)), f = H.foamOf(I.d), wo = f.wing_opts || {};
    const first = [...new Set([I.rec, I.chosen])], rest = can.map((o) => o.id).filter((id) => !first.includes(id)), oldRest = OLD.filter((id) => !first.includes(id));
    const ro = s && s.options.find((o) => o.id === I.rec), best = old && ro && s.before && I.chosen === s.before.id && ro.mass_g < s.before.mass_g;
    const up = old ? `<div class="wg-up"><b>${ic('mejorar', 's in')} ${best ? `«${esc(ro.name)}»: ${g(s.before.mass_g)} → ${g(ro.mass_g)}` : `Recomendada: «${esc(nameOf(I, I.rec))}»`}</b><button type="button" data-wg="improve"${tip(`Usa la técnica recomendada para tu perfil.${I.chosen === 'ft_fold' && hasCtl(I.d, I.k) ? ' El mando deja de ser una sola capa y sigue la forma del ala.' : ''}`)}>Mejorar el ala</button></div>`
      : I.manual && I.chosen !== I.rec ? `<div class="wg-tip"><button type="button" class="mini" data-wg="set" data-id="auto"${tip(I.why)}>Usar la recomendada</button></div>` : '';
    return `${tabsHtml()}${up}
      <div class="wg-cards">${(old ? [I.chosen, I.rec] : first).map((id) => cardHtml(I, id, w)).join('')}</div>
      ${massHtml()}
      ${I.fresh && I.opt && I.opt.strength ? `<p class="wg-str ${I.opt.strength.ok ? 'g' : 'r'}">${ic(I.opt.strength.ok ? 'listo' : 'aviso', 's in')} ${I.opt.strength.ok ? `<span class="u-lab" tabindex="0"${tip([I.opt.strength.text, varillas(I.opt)].join(' '))}>Resistencia suficiente (estimada)</span>` : `${esc(I.opt.strength.text)}${varillas(I.opt) ? ` ${esc(varillas(I.opt))}` : ''}`}</p>` : ''}
      ${S.error && !I.fresh ? `<p class="wg-str r">No se pudo calcular el peso: ${esc(S.error)} <button type="button" class="mini" data-wg="retry">Reintentar</button></p>` : S.loading ? '<p class="wg-load"><span class="spin sm"></span> Calculando…</p>' : ''}
      ${kinds().length > 1 ? `<label class="wg-chk"><input type="checkbox" data-wg-only ${S.only ? 'checked' : ''}> Sólo esta ala</label>` : ''}
      <button type="button" class="wg-more" data-wg="more" aria-expanded="${S.more}"><span>${S.more ? 'Menos' : `Otras técnicas (${rest.length + oldRest.length})`}</span><span class="fa">${ic('abajo', 's')}</span></button>
      ${S.more ? `<div class="wg-cards">${rest.map((id) => cardHtml(I, id, w)).join('')}</div>
        ${no.length ? `<div class="wg-no"><b>No disponibles</b>${no.map((o) => `<div><b${o.reason ? ` class="u-lab" tabindex="0"${tip(o.reason)}` : ''}>${esc(o.name || NAME[o.id])}</b></div>`).join('')}</div>` : ''}
        <div class="wg-old"><b>Anteriores</b>${oldRest.map((id) => `<button type="button" class="mini" data-wg="set" data-id="${id}">${esc(NAME[id])}</button>`).join('')}</div>` : ''}
      ${old || FAMILY[I.chosen] === 'kfm2' && I.chosen === 'solid' || !f.paper ? '' : `<details class="wg-opt" ${S.opts ? 'open' : ''}><summary>Aligerado<span class="fa">${ic('abajo', 's')}</span></summary>
        <label class="wg-chk"><input type="checkbox" data-wg-opt="peel" ${wo.peel !== false ? 'checked' : ''}> <span class="u-lab"${tip('Pesa menos y se curva sola')}>Quitar el papel de dentro</span></label>
        ${FAMILY[I.chosen] === 'ft_fold' ? `<label class="wg-chk"><span>Ventanas tapadas con cinta</span><select data-wg-opt="windows">${[['null', 'Automático'], ['true', 'Sí'], ['false', 'No']].map(([v, t]) => `<option value="${v}" ${String(wo.windows ?? null) === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>` : ''}</details>`}`;
  }

  // ------------------------------------------------------------------ el corte grande, sobre el avión
  const dock = document.createElement('section'); dock.id = 'wg-dock'; dock.hidden = true; dock.setAttribute('aria-label', 'Corte del ala'); view.el.append(dock);
  const showing = () => H.isFoam(H.d()) && !S.missing && (H.stepId() === 'foam-method' || S.peek);
  function paintDock() {
    const on = showing(); dock.hidden = !on; document.body.classList.toggle('wg-on', on && O.open);
    if (!on) return;
    dock.classList.toggle('min', !O.open);
    if (!O.open) { dock.innerHTML = '<button type="button" class="wg-pill" data-wg="dock">' + ic('seccion', 's') + '<span>Corte del ala</span></button>'; return; }
    const I = info(), W = Math.max(260, Math.min(940, dock.offsetWidth || view.el.clientWidth - 20)), was = S.mode === 'before' && I.before, id = was ? I.before.id : I.chosen, cut = was ? I.before.section : cutOf(I, id), o = was ? I.before : I.opt;
    const fit = cut && (was || I.fresh ? o && o.fit : cut.built && !cut.old ? fitOf(cut) : null), has = new Set((cut ? cut.pieces : []).map((p) => p.what)), leg = LEG.filter(([k]) => (k === 'spar' || k === 'rib' ? has.has(k) : k === 'paper' ? cut && cut.pieces.some((p) => p.paper.length) : true));
    const canCmp = I.before && I.chosen !== I.before.id, narrow = W < 520; dock.classList.toggle('estrecho', narrow);
    dock.innerHTML = `<header><b>${esc(nameOf(I, id))}</b>${kinds().length > 1 ? `<span class="muted">${esc(kindLabel(I.d, I.k))}</span>` : ''}
        ${fit ? `<span class="wg-big ${fit.pct >= 90 ? 'g' : fit.pct >= 70 ? 'y' : 'r'}"><span class="u-lab" tabindex="0"${tip(`Parecido con tu perfil. Se separa ${fmt(fit.max_mm, 1)} mm como mucho.`)}>${fmt(fit.pct)} %</span></span>` : ''}<span class="grow"></span>
        ${canCmp ? `<span class="seg wg-cmp"><button type="button" data-wg="mode" data-id="before" class="${was ? 'on' : ''}" aria-pressed="${!!was}">Antes</button><button type="button" data-wg="mode" data-id="now" class="${was ? '' : 'on'}" aria-pressed="${!was}">Ahora</button></span>` : ''}
        <button type="button" class="wg-i${O.names ? ' on' : ''}"${narrow ? ' hidden' : ''} data-wg="names"${tip('', { n: 'Nombres' })} aria-pressed="${O.names}">${ic('letras', 's')}</button><button type="button" class="wg-i" data-wg="dock"${tip('', { n: 'Ocultar el corte' })}>${ic('cerrar', 's')}</button></header>
      ${cut ? cutSvg(cut, { w: W - 22, h: Math.max(view.el.clientHeight < 240 ? 60 : 120, Math.min(270, view.el.clientHeight * 0.42)), names: O.names && !narrow, name: nameOf(I, id), stale: !!cut.old }) : '<p class="muted">Calculando…</p>'}
      <footer>${leg.map(([k, t, c]) => `<span><i class="k-${k}" style="--c:${c}"></i>${t}</span>`).join('')}</footer>`;
  }
  function paint() {
    const b = document.querySelector('#wg-step');
    if (b) { const o = b.querySelector('.wg-opt'); if (o) S.opts = o.open; b.innerHTML = stepBody(); }
    paintChip(); paintDock();
  }
  // en el paso del ala, bajo el perfil: con qué técnica se hará en foamboard
  function paintChip() {
    const af = document.querySelector('[data-af="wing.airfoil"],[data-af="wing2.airfoil"],[data-af="wing3.airfoil"]'), box = af && af.closest('#step-body') && af.closest('.body');
    let e = document.querySelector('#wg-chip');
    if (!box || !H.isFoam(H.d()) || S.missing) { if (e) e.remove(); return; }
    if (!e || !box.contains(e)) { if (e) e.remove(); e = document.createElement('div'); e.id = 'wg-chip'; af.closest('.fld').after(e); }
    const k = af.dataset.af.split('.')[0]; if (kinds().includes(k)) S.kind = k;
    const I = info(k), cut = cutOf(I, I.chosen), fit = I.fresh && I.opt ? I.opt.fit : cut && cut.built && !cut.old ? fitOf(cut) : null;
    e.innerHTML = `<span>En foamboard: <b>${esc(nameOf(I, I.chosen))}</b>${fit ? ` · ${fmt(fit.pct)} % parecida` : ''}${I.fresh && I.opt && I.opt.mass_g ? ` · ${g(I.opt.mass_g)}` : ''}</span><button type="button" class="mini" data-wg="peek">${S.peek ? 'Ocultar el corte' : 'Ver el corte'}</button>
      ${I.manual && I.chosen !== I.rec ? `<small>Recomendada: «${esc(nameOf(I, I.rec))}» <button type="button" class="mini" data-wg="set" data-id="auto">Usarla</button></small>` : ''}`;
  }

  // ------------------------------------------------------------------ ventana de perfiles: cómo quedaría con ese perfil
  function pickerExtra(path) {
    const m = /^(wing[23]?)\.airfoil$/.exec(path || ''); if (!m || !H.isFoam(H.d()) || S.missing) return null;
    const k = m[1];
    return (id, e) => {
      if (!e || e.approx) return '';
      const d = H.d(), D = { ...d, [k]: { ...d[k], airfoil: id } }, q = station(D, k, H.getAf, H.foamOf(d)), rec = localRec(q), mth = methodOf(d, k), j = cache.get(keyOf(D)), s = surfOf(j, k), r = s ? s.recommended : rec.id, o = s && s.options.find((x) => x.id === r), cut = (o && o.section) || localCut(q, r), fit = o ? o.fit : fitOf(cut);
      if (!j) {                                                        // el peso, si te quedas un momento en ese perfil
        const key = keyOf(D); clearTimeout(pickT); if (pickCtl) pickCtl.abort();
        pickT = setTimeout(async () => { const my = pickCtl = new AbortController(); try { keep(key, await post(key, my.signal)); const box = document.querySelector('#wg-pick'); if (box && box.dataset.id === id) box.outerHTML = pickerExtra(path)(id, e); } catch { /* sin peso: queda el dibujo */ } }, 350);
      }
      return `<div id="wg-pick" data-id="${esc(id)}"><b>En foamboard: ${esc((o && o.name) || NAME[r])}</b>${cutSvg(cut, { w: 300, h: 90, name: NAME[r] })}
        <span class="wg-n">${like(fit.pct)}<b>${o ? g(o.mass_g) : '<span class="spin sm"></span>'}</b>${o ? dots(o.level) : ''}</span><small>${esc(s ? s.why : WHY[rec.class] || '')}</small>
        ${mth !== 'auto' && mth !== r ? `<small class="wg-keep">Se queda «${esc(NAME[mth])}», elegida a mano</small>` : ''}</div>`;
    };
  }

  // ------------------------------------------------------------------ eventos
  function act(e) {
    const b = e.target.closest('[data-wg]'); if (!b) return;
    const a = b.dataset.wg, id = b.dataset.id;
    e.stopPropagation();
    if (a === 'set') { if (id !== methodOf(H.d(), kind())) set(id === info().rec ? 'auto' : id); }        // (la recomendada queda en automático: si cambia el perfil, cambia con él)
    else if (a === 'improve') improve();
    else if (a === 'more') { S.more = !S.more; paint(); }
    else if (a === 'kind') { S.kind = id; paint(); }
    else if (a === 'mode') { S.mode = id; paintDock(); }
    else if (a === 'names') { O.names = !O.names; saveO(); paintDock(); }
    else if (a === 'dock') { if (S.peek && O.open) S.peek = false; if (H.stepId() === 'foam-method') O.open = !O.open; else if (!O.open) O.open = true; saveO(); paint(); }
    else if (a === 'peek') { S.peek = !S.peek; if (S.peek) O.open = true; paint(); }
    else if (a === 'retry') { ask(true); paint(); }
  }
  const body = document.querySelector('#step-body');
  body.addEventListener('click', act); dock.addEventListener('click', act);
  dock.addEventListener('pointerdown', (e) => e.stopPropagation()); dock.addEventListener('wheel', (e) => e.stopPropagation());
  body.addEventListener('change', (e) => {
    const t = e.target;
    if (t.dataset.wgOpt) { e.stopPropagation(); setOpt(t.dataset.wgOpt, t.dataset.wgOpt === 'windows' ? JSON.parse(t.value) : t.checked); }
    else if (t.hasAttribute('data-wg-only')) { e.stopPropagation(); S.only = t.checked; }
  });
  if (window.ResizeObserver) { let w = 0; new ResizeObserver(() => { const n = view.el.clientWidth; if (n !== w) { w = n; if (!dock.hidden) paintDock(); } }).observe(view.el); }

  // ------------------------------------------------------------------ enganches de foamui.js
  function improve() { S.only = false; const r = set('auto'); H.toast(`Técnica del ala: «${nameOf(info(), info().chosen)}»`, 'ok', 5000); return r; }
  function update() { if (!H.isFoam(H.d())) { dock.hidden = true; document.body.classList.remove('wg-on'); paintChip(); return; } ask(); advise(); paint(); }
  function onStep() { if (S.peekAt !== H.stepId()) S.peek = false; S.peekAt = H.stepId();   // (el corte abierto desde el paso del ala sólo vive en ese paso)
    paintChip(); paintDock(); }
  function state() {
    const I = info(), cut = H.isFoam(H.d()) ? cutOf(I, I.chosen) : null;
    return { kind: I.k, method: methodOf(H.d(), I.k), chosen: I.chosen, recommended: I.rec, manual: I.manual, why: I.why, fresh: I.fresh, loading: S.loading, error: S.error, missing: S.missing, ms: S.ms, cls: I.cls,
      mass_g: I.opt ? I.opt.mass_g ?? null : null, before_g: I.before ? I.before.mass_g : null, fit: I.fresh && I.opt ? I.opt.fit : cut && cut.built ? fitOf(cut) : null, local: !!(cut && cut.local), dock: !dock.hidden && O.open, names: O.names, mode: S.mode, more: S.more };
  }
  // «Datos de vuelo»: con qué perfil vuela de verdad (lo construido, no el elegido) y su velocidad mínima. info = summary.wing_info de /foam
  function flight(box, info) {
    const old = box.querySelector('.wg-fly'); if (old) old.remove();
    const L = Object.entries(info || {}).filter(([, I]) => I && I.aero && I.fit);
    if (!L.length) return;
    const [k, I] = L.reduce((a, b) => (b[1].fit.pct < a[1].fit.pct ? b : a)), { built: B, chosen: A } = I.aero, dg = (v) => `${fmt(v, 1)}°`.replace('-', '−');
    const q = L.reduce((m, [, e]) => Math.min(m, e.aero.built.cl_max / Math.max(e.aero.chosen.cl_max, 0.1)), 9), up = Math.max(1, Math.sqrt(1 / q));      // (nunca la baja: que el perfil hecho de espuma parezca sustentar más no es para fiarse)
    const st = [...box.querySelectorAll('.dt')], vm = st.find((e) => /^Velocidad mínima/.test((e.querySelector('.u-lab') || {}).textContent || ''));
    if (vm && Math.abs(up - 1) > 0.012) {                               // la de siempre sale del perfil elegido: se corrige por lo que sustenta el construido
      const v = vm.querySelector('b'), v0 = v.dataset.v0 || (v.textContent.match(/[\d.,]+/) || [''])[0];
      v.dataset.v0 = v0;
      const n = +v0.replace(',', '.'); if (n) v.textContent = `≈ ${fmt(n * up)} km/h`;
    }
    const q0 = document.createElement('div'); q0.innerHTML = datum(I.fit.pct >= 90 ? 'g' : I.fit.pct >= 80 ? 'y' : 'r', `${L.length > 1 ? `${esc(kindLabel(H.d(), k))} · ` : ''}Parecido del perfil`, `${fmt(I.fit.pct)} %`, '', `Estimado con el ala ya hecha de espuma. Grueso: ${fmt(B.thick_pct, 1)} %, y el del perfil elegido, ${fmt(A.thick_pct, 1)} %. Deja de sustentar a ${dg(B.alpha0)}, y el elegido, a ${dg(A.alpha0)}.`);
    const e = q0.firstElementChild; e.classList.add('wg-fly');
    const at = st.find((s) => /^Peso de la espuma/.test((s.querySelector('.u-lab') || {}).textContent || ''));
    if (at) at.after(e); else box.append(e);
  }
  const api = {
    methods: () => { const I = info(); return I.s ? I.s.options.map(({ section, ...o }) => o) : NEW.map((id) => ({ id, name: NAME[id] })); },
    recommend: () => { const I = info(); return { id: I.rec, name: nameOf(I, I.rec), why: I.why, fresh: I.fresh }; },
    set, improve, state,
    dock: (on) => { if (on != null) { O.open = !!on; if (H.stepId() !== 'foam-method') S.peek = !!on; paint(); } return !dock.hidden && O.open; },
    mode: (m) => { if (m) { S.mode = m; paintDock(); } return S.mode; }, pick: (k) => { S.kind = k; paint(); return kind(); },
    cut: (id) => { const I = info(); return cutOf(I, id || I.chosen); }, local: (id, k) => { const I = info(k || kind()); return localCut(I.q, id || I.chosen, I.opt && I.opt.rods); }, localRec: (k) => localRec(info(k || kind()).q),
  };
  return { stepHtml, update, onStep, pickerExtra, flight, api, get missing() { return S.missing; } };
}
