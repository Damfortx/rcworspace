// «La fuerza del ala»: lo que se añade al panel — la gráfica del ángulo, la del motor, «Motor, hélice y batería» y la banda de «Las cuentas, en vivo». Sólo dibuja y avisa de lo que
// toca la persona: los números llegan hechos de fuerza_ui.js (fuerza_calc.js, fuerza_vivo.js y fuerza_motor.js).
import { T, en } from './fuerza_txt.js?v=4';
import { cuentas, datos, GRUPOS, cifra, fijo } from './fuerza_cuentas.js?v=1';
import * as M from './fuerza_motor.js?v=1';
import { A0 } from './fuerza_vivo.js?v=3';
import { tip } from './tips.js?v=1';

const W = 360, tx = (x, y, s, k = '', a = 'middle') => `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${a}" class="${k}">${s}</text>`, clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const camino = (P) => P.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('');
const kmh = (v) => `${fijo(v * 3.6)} km/h${en() ? ` (${fijo(v * 2.23694)}\u00a0mph)` : ''}`, NG = {}, mil = (v) => (NG[en()] ||= new Intl.NumberFormat(en() ? 'en-US' : 'es-ES', { maximumFractionDigits: 0 })).format(v), gr = (N) => `${mil(N / 9.81 * 1000)} g`;

/* fuerza según el ángulo: se arrastra. pon({C: curva, a, CL, pide: CL que hace falta para el peso, recto: ángulo de vuelo recto o null, fin, delta}) */
export function grafAla(el, mueve) {
  const H = 178, y0 = H - 24, y1 = 24; let fin = 25, C0 = null, X, Y;
  el.innerHTML = `<div class="fz-gt">${T('Fuerza según el ángulo')}</div><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${T('Fuerza según el ángulo')}"><g class="fijo"></g><g class="pide"></g><g class="aqui"><line class="hilo"/><circle r="8"/></g></svg>`;
  const svg = el.querySelector('svg'), F = svg.querySelector('.fijo'), N = svg.querySelector('.pide'), A = svg.querySelector('.aqui'); let tira = false;
  const de = (e) => { const r = svg.getBoundingClientRect(); return clamp(A0 + ((e.clientX - r.left) / r.width * W - 12) / (W - 24) * (fin - A0), A0, fin); };
  // con el dedo se espera a ver si arrastra de lado o si sólo quería bajar por el panel (entonces el navegador avisa con pointercancel y el ángulo no se toca)
  let x0 = null; const coge = (e) => { x0 = null; tira = true; svg.setPointerCapture(e.pointerId); mueve(de(e)); };
  svg.onpointerdown = (e) => { if (e.pointerType === 'touch') { x0 = e.clientX; return; } coge(e); e.preventDefault(); }; svg.onpointermove = (e) => { if (tira) mueve(de(e)); else if (x0 != null && Math.abs(e.clientX - x0) > 6) coge(e); };
  svg.onpointerup = (e) => { if (x0 != null) mueve(de(e)); x0 = null; tira = false; }; svg.onpointercancel = () => { x0 = null; tira = false; };
  let kn = '';
  return { pon(q) {
    if (q.C !== C0 || q.fin !== fin) {
      C0 = q.C; fin = q.fin; const P = C0.pts.filter((p) => p[0] >= A0 && p[0] <= fin), mx = Math.max(...P.map((p) => p[1])) * 1.06, mn = Math.min(0, ...P.map((p) => p[1])) * 1.05; X = (a) => 12 + (a - A0) / (fin - A0) * (W - 24); Y = (c) => y0 - (c - mn) / (mx - mn) * (y0 - y1);
      const G = []; for (let a = 0; a <= fin; a += 5) G.push(`<line x1="${X(a)}" x2="${X(a)}" y1="${y1}" y2="${y0}" class="reja"/>`, tx(X(a), H - 7, `${a}°`)); let s = G.join('') + `<line x1="12" x2="${W - 12}" y1="${Y(0)}" y2="${Y(0)}" class="cero"/>`;
      if (C0.aMax != null) { const i = P.findIndex((p) => p[0] > C0.aMax), cima = [X(C0.aMax), Y(C0.CLmax)], izq = [...P.slice(0, i).map((p) => [X(p[0]), Y(p[1])]), cima], der = [cima, ...(i < 0 ? [] : P.slice(i).map((p) => [X(p[0]), Y(p[1])]))];
        s += `<path d="${camino(izq)}" class="sube"/><path d="${camino(der)}" class="cae"/><line x1="${cima[0]}" x2="${cima[0]}" y1="${cima[1]}" y2="${y0}" class="tope"/><circle cx="${cima[0]}" cy="${cima[1]}" r="4" class="cima"/>${tx(clamp(cima[0], 50, W - 50), cima[1] - 9, T('máximo: {}°', fijo(C0.aMax)), 'ctope')}`;
      } else s += `<path d="${camino(P.map((p) => [X(p[0]), Y(p[1])]))}" class="sube"/>`;
      F.innerHTML = s; kn = '';
    }
    const llega = q.recto != null, yp = clamp(Y(q.pide), y1 - 8, y0), k = `${yp.toFixed(0)}|${llega}|${llega ? q.recto.toFixed(1) : ''}`;
    if (k !== kn) { kn = k; N.innerHTML = `<line x1="12" x2="${W - 12}" y1="${yp}" y2="${yp}" class="falta${llega ? '' : ' no'}"/>${llega ? `<circle cx="${X(q.recto)}" cy="${yp}" r="4.5" class="recto"/>` : ''}${yp - y1 > 26 || !llega ? !llega ? tx(14, y1 + 8, T('tan lento no aguanta el peso'), 'cno', 'start') : q.recto < 0.45 * fin ? tx(W - 14, yp - 6, T('aquí aguanta el peso'), 'cfalta', 'end') : tx(14, yp - 6, T('aquí aguanta el peso'), 'cfalta', 'start') : tx(14, yp + 14, T('aquí aguanta el peso'), 'cfalta', 'start')}`; }
    const x = X(q.a), y = Y(q.CL), c = A.querySelector('circle'), l = A.querySelector('line'); c.setAttribute('cx', x); c.setAttribute('cy', y); l.setAttribute('x1', x); l.setAttribute('x2', x); l.setAttribute('y1', y); l.setAttribute('y2', y0); A.setAttribute('class', `aqui${C0.aMax != null && q.a > C0.aMax + 0.6 ? ' mal' : ''}`);
  } };
}

/* lo que empuja el motor y lo que frena el aire, según la velocidad: donde se cruzan, lo más rápido */
function grafMotor(el) {
  const H = 172, y0 = H - 24, y1 = 14; let J = null, q0 = null, X, Y, v1 = 1;
  el.innerHTML = `<div class="fz-gt">${T('Empuje y freno según la velocidad')}</div><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${T('Empuje y freno según la velocidad')}"><g class="fijo"></g><g class="aqui"><line class="hilo"/><circle r="5" class="ce"/><circle r="5" class="cf"/></g></svg>`;
  const F = el.querySelector('.fijo'), A = el.querySelector('.aqui'), [ce, cf] = A.querySelectorAll('circle'), l = A.querySelector('line');
  return { pon(j, V, Tn, Dn) {
    if (j !== J) {
      J = j; const Q = j.curva, v0 = Q[0].V; v1 = Q[Q.length - 1].V; const mx = Q[0].T * 1.12 || 1; X = (v) => 12 + (v - v0 * 0.85) / (v1 - v0 * 0.85) * (W - 24); Y = (n) => y0 - n / mx * (y0 - y1); const paso = v1 * 3.6 > 160 ? 50 : v1 * 3.6 > 70 ? 20 : 10, G = [], D = Q.filter((q) => q.D <= mx);
      for (let k = Math.ceil(v0 * 0.85 * 3.6 / paso) * paso; k <= v1 * 3.6; k += paso) G.push(`<line x1="${X(k / 3.6)}" x2="${X(k / 3.6)}" y1="${y1}" y2="${y0}" class="reja"/>`, X(k / 3.6) < W - 44 && X(k / 3.6) > 16 ? tx(X(k / 3.6), H - 7, k) : '');
      const uno = Q[Math.round(Q.length * 0.2)], ult = D[Math.round(D.length * 0.45)];
      F.innerHTML = `${G.join('')}${tx(W - 2, H - 7, 'km/h', '', 'end')}<line x1="12" x2="${W - 12}" y1="${y0}" y2="${y0}" class="cero"/><path d="${camino(Q.map((q) => [X(q.V), Y(q.T)]))}" class="empuja"/><path d="${camino(D.map((q) => [X(q.V), Y(q.D)]))}" class="frena"/>${tx(X(uno.V) + 8, Y(uno.T) - 4, T('empuja el motor'), 'cemp', 'start')}${tx(Math.max(96, X(ult.V)), Y(ult.D) - 8 < Y(uno.T) + 30 ? Y(ult.D) + 16 : Y(ult.D) - 9, T('frena el aire'), 'cfre', 'end')}${j.vmax ? ((q) => `<circle cx="${X(q.V)}" cy="${Y(q.y)}" r="4" class="cima"/>${tx(clamp(X(q.V), 60, W - 64), Math.max(11, Y(q.y) - 26), T('lo más rápido'), 'ctope')}${tx(clamp(X(q.V), 60, W - 64), Math.max(25, Y(q.y) - 11), `${fijo(q.V * 3.6)} km/h`, 'ctope')}`)({ V: j.vmax, y: M.empujeA(q0, j.vmax) }) : ''}`;
    }
    const x = X(clamp(V, 0, v1)), dentro = V <= v1 * 1.001, e = Y(Tn), f = clamp(Y(Dn), y1 - 6, y0); A.style.display = dentro && x > 6 ? '' : 'none'; l.setAttribute('x1', x); l.setAttribute('x2', x); l.setAttribute('y1', Math.min(e, f)); l.setAttribute('y2', y0); ce.setAttribute('cx', x); ce.setAttribute('cy', e); cf.setAttribute('cx', x); cf.setAttribute('cy', f);
  }, con(G) { q0 = G; J = null; } };
}

/* «Motor, hélice y batería». api = {k0, k, cambia(k), pon()} */
const nomM = (m) => `${m.n} · ${m.kv ? `${m.kv} KV · ` : ''}${fijo(m.g)} g`, hel = (D, P) => `${cifra(D)} × ${cifra(P)}`;
export function corto(k) { const m = k.motor.edf ? null : M.motorK(k); return `${k.motor.edf ? `EDF ${k.motor.edf} mm` : `${m ? `${m.n} ${m.kv} KV` : '?'} · ${hel(k.D, k.P)}`} · ${k.s}S ${k.mah}`; }
export function equipoUI(el, api) {
  const { k0 } = api; let k = api.k, otro = !!(k.motor.talla && !k.motor.fab && !k.motor.id), mano = otro ? { talla: k.motor.talla, kv: k.motor.kv } : { talla: '', kv: '' };
  const mk = (m) => JSON.stringify(m.id ? { id: m.id } : m.edf ? { edf: +m.edf } : m.fab ? { fab: 1 } : m), igual = () => JSON.stringify([mk(k.motor), k.s, k.mah, k.D, k.P]) === JSON.stringify([mk(k0.motor), k0.s, k0.mah, k0.D, k0.P]);
  el.innerHTML = `<label class="fz-ch fz-ancho"><span>${T(k0.motor.edf ? 'Turbina' : 'Motor')}</span><select class="fz-sm"></select></label>
    <div class="fz-ch fz-otro" hidden><label><span>${T('Medida')}</span><input class="fz-ta" inputmode="numeric" maxlength="6" placeholder="2212" value="${mano.talla}"></label><label><span>KV</span><input class="fz-kv" inputmode="numeric" maxlength="5" placeholder="1000" value="${mano.kv}"></label><p class="fz-help"></p></div>
    <label class="fz-ch fz-ph"${k0.motor.edf ? ' hidden' : ''}><span>${T('Hélice (pulgadas)')}</span><select class="fz-sh"></select></label><label class="fz-ch${k0.motor.edf ? ' fz-ancho' : ''}"><span>${T('Batería')}</span><select class="fz-sb"></select></label>
    <p class="fz-ojo" role="status"></p>
    <div class="fz-res"><div><b class="e1"></b><span class="e2"></span></div><div><b class="v1"></b><span>${T('Velocidad máxima')}</span></div><div><b class="s1"></b><span class="s2"></span></div><div><b class="g1"></b><span class="g2"></span></div></div>
    <p class="fz-help fz-kg"></p><div class="fz-graf fz-gm"></div>
    <div class="fz-bk"><button type="button" class="fz-pon"${tip(T('Recoloca ala y cola para equilibrarlo: los números pueden cambiar un poco.'))}>${T('Ponerlo en mi avión')}</button><button type="button" class="fz-vuelve">${T('Volver al de antes')}</button></div><p class="fz-help fz-src"></p>`;
  const $ = (c) => el.querySelector(c), sm = $('.fz-sm'), sh = $('.fz-sh'), sb = $('.fz-sb'), G1 = grafMotor($('.fz-gm')); let rato = 0, LM = [], LH = [], LB = [];
  const op = (v, t, on) => `<option value="${v}"${on ? ' selected' : ''}>${t}</option>`;
  function listas() {
    LM = M.motores(k).filter((m) => !m.pesado || mk(m.motor) === mk(k.motor) || mk(m.motor) === mk(k0.motor)); const y0 = mk(k0.motor), f = k0.motor.fab ? op('fab', T('El de tu avión: {}', nomM(M.motorK(k0))), mk(k.motor) === y0) : '', yo = mk(k.motor);
    sm.innerHTML = f + LM.map((m, i) => op(i, (mk(m.motor) === y0 ? T('El de tu avión: {}', nomM(m)) : nomM(m)) + (m.va ? '' : ` · ${T('no va con {}S', k.s)}`), !otro && mk(m.motor) === yo)).join('') + (k0.motor.edf ? '' : op('otro', T('Otro: medida y KV…'), otro)); $('.fz-otro').hidden = !otro;
    LH = M.helices(k); sh.innerHTML = LH.map((h, i) => op(i, hel(h.D, h.P) + (h.ok ? '' : ` · ${T('se pasa')}`), h.D === k.D && h.P === k.P)).join('');
    LB = M.baterias(k); if (!LB.some((b) => b.s === k.s && b.mah === k.mah)) LB.unshift({ s: k.s, mah: k.mah, g: M.grupo(k)?.g.bat || 0, va: true }); sb.innerHTML = LB.map((b, i) => op(i, `${b.s}S · ${b.mah} mAh · ${fijo(b.g)} g${b.va ? '' : ` · ${T('no va')}`}`, b.s === k.s && b.mah === k.mah)).join('');
    $('.fz-bk').hidden = igual();
  }
  const ve = (n) => { k = n; listas(); api.cambia(igual() ? null : k); };
  const aMano = () => { const q = { talla: $('.fz-ta').value.replace(/\D/g, ''), kv: +$('.fz-kv').value.replace(/\D/g, '') }, m = q.talla && q.kv ? M.aMano(q) : null, p = $('.fz-otro p'); p.textContent = m ? T('Estimado: ≈ {} g, máximo ≈ {} A.', fijo(m.g), fijo(m.A)) : T('Faltan los cuatro números del motor o los KV.'); if (m) ve(M.conMotor(k, q)); };
  sm.onchange = () => { otro = sm.value === 'otro'; $('.fz-otro').hidden = !otro; if (otro) { aMano(); $('.fz-ta').focus(); return; } ve(M.conMotor(k, sm.value === 'fab' ? k0.motor : LM[+sm.value].motor)); };
  $('.fz-ta').onchange = $('.fz-kv').onchange = aMano; el.querySelectorAll('.fz-otro input').forEach((i) => { i.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); aMano(); } }; });
  sh.onchange = () => { const h = LH[+sh.value]; ve({ ...k, D: h.D, P: h.P }); }; sb.onchange = () => { const b = LB[+sb.value]; ve({ ...k, s: b.s, mah: b.mah }); };
  $('.fz-vuelve').onclick = () => { otro = false; ve(k0); }; $('.fz-pon').onclick = () => api.pon(k); listas();
  const cor = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  /* al cambiar el equipo: j = vuelos(), G = grupo(), p = {kg, antes, plomo, xb, cabe} */
  function fijos(G, j, p) {
    rato = p.rato;     const u = G.uno, L = [];
    if (G.why === 'A') L.push(u.A > u.lim ? T('Este equipo quema el motor: pide {} A y aguanta {}.', fijo(u.A), fijo(u.lim)) : T('El motor va al límite: pide {} A y aguanta {}. En vuelo, con calor, se puede quemar.', fijo(u.A), fijo(u.lim)));
    if (G.why === 'S') L.push(G.quema ? T('Este equipo quema el motor: no admite {}S.', G.s) : T('Ese motor necesita más celdas: con {}S va muy flojo.', G.s)); if (G.why === 'rpm') L.push(T('La hélice giraría demasiado deprisa: se puede romper.'));
    if (G.batFloja) L.push(T('La batería se queda corta: el motor pide {} A y ella da unos {}.', fijo(G.A0), fijo(G.Abat)));
    if (j.por === 'empuje') L.push(T('Con este equipo no llega a volar recto: le falta empuje.')); if (!p.cabe) L.push(T('Esa batería no cabe dentro del avión.'));
    const o = $('.fz-ojo'); cor(o, L.join(' ')); o.hidden = !L.length;
    cor($('.e1'), gr(G.T0)); cor($('.e2'), T('Empuje parado: {} × su peso', fijo(j.tw, j.tw < 1 ? 2 : 1))); cor($('.v1'), j.vmax ? kmh(j.vmax) : '—');
    cor($('.s1'), j.sube && j.sube.v > 0 ? `${fijo(j.sube.v, 1)} m/s` : '—'); cor($('.s2'), j.sube && j.sube.v > 0 ? (j.sube.vertical ? T('Ascenso, en vertical') : T('Ascenso, a {} km/h', fijo(j.sube.V * 3.6))) : T('Ascenso'));
    const dif = Math.round(p.kg * 1000) - Math.round(p.antes * 1000);
    cor($('.fz-kg'), [dif ? T('Peso: {} g ({} g)', mil(p.kg * 1000), (dif > 0 ? '+' : '−') + Math.abs(dif)) : T('Peso: {} g', mil(p.kg * 1000)), p.cg ? T('CG: {} mm', fijo(p.cg)) : '', p.xb ? T('Batería: {} mm', fijo(p.xb)) : '', Math.abs(p.plomo) > 0.5 ? T(p.plomo > 0 ? 'Plomo: {} g en el morro' : 'Plomo: {} g en la cola', fijo(Math.abs(p.plomo))) : '', j.crucero && !(p.rato > j.crucero.min) ? T('Vuelo más largo: {} min a {} km/h', fijo(j.crucero.min), fijo(j.crucero.V * 3.6)) : ''].filter(Boolean).join(' · '));
    cor($('.fz-src'), T(G.src === 'med' ? 'Empuje medido en banco.' : G.src === 'cal' ? 'Empuje calculado con medidas de este motor.' : 'Empuje estimado: puede fallar un 15 % o más.')); G1.con(G); $('.fz-gm').hidden = !!j.por; el.classList.toggle('mal', !G.ok);
  }
  return { fijos, corto: () => corto(k), pon(j, V, Tn, Dn, gas, lento, ang) {
    if (!j.por) G1.pon(j, V, Tn, Dn); cor($('.g1'), lento || !gas ? '—' : `${fijo(gas.min)} min`);
    const g2 = $('.g2'), det = !lento && gas ? T('{} % de vueltas, {} A, {} W.', fijo(gas.gas * 100), fijo(gas.A, 1), fijo(gas.W)) : ''; g2.classList.toggle('u-lab', !!det); if (det) { if (g2.dataset.tip !== det) g2.dataset.tip = det; } else delete g2.dataset.tip;
    cor(g2, lento ? T('No vuela recto') : gas ? `${T('Batería, a {} km/h.', fijo(V * 3.6))} ${T('Vuelo normal: ≈ {} min.', fijo(rato))}` : T(ang ? 'A este ángulo no basta todo el gas' : 'A {} km/h no basta todo el gas', fijo(V * 3.6)));
  } };
}

/* «Las cuentas, en vivo»: en pantalla ancha, una banda debajo del dibujo; en el teléfono, plegada en el panel */
const LS = 'mech3d.plane.fuerza.cuentas', lee = () => { try { return localStorage.getItem(LS); } catch { return null; } }, ancha = matchMedia('(min-width:1200px) and (min-height:700px)'), corta = matchMedia('(min-width:1200px) and (max-width:1699px) and (min-height:700px),(min-width:1200px) and (min-height:700px) and (max-height:859px)');       // corta: como en fuerza.css, donde la explicación va recogida
export function banda(dlg, hueco, motor, alAbrir) {
  dlg.querySelectorAll('.fz-ctas').forEach((e) => e.remove()); const D = document, el = D.createElement('details'); el.className = 'fz-ctas'; el.open = ancha.matches ? lee() !== '0' : false;
  el.innerHTML = `<summary${tip(T('Toca una cuenta para ver qué es.'))}><span>${T('Cuentas')}</span><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9.5l6 6 6-6"/></svg></summary><div class="fz-cu"><div class="fz-datos"></div><div class="fz-cols">${GRUPOS(motor).map(([g, t]) => `<section data-g="${g}"><h3>${T(t)}</h3></section>`).join('')}</div></div>`;
  /* todas las ecuaciones, también las que no cambian con el avión: se bajan al pedirlas */
  const todas = D.createElement('button'); todas.type = 'button'; todas.className = 'u-b fz-todas'; todas.textContent = en() ? 'All the equations' : 'Todas las ecuaciones'; todas.onclick = async () => { todas.disabled = true; try { (await import('./fuerza_ecuaciones.js?v=1')).abre(); } catch (e) { console.error(e); } todas.disabled = false; };
  const pone = () => { if (ancha.matches) dlg.querySelector('.fz-panel').before(el); else hueco.append(el); hueco.append(todas); }; pone(); ancha.addEventListener('change', pone);
  let x0 = null, clave = '', filas = null, K = null; const cor = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  function pinta() {
    if (!el.open || !x0) return; const L = cuentas(x0), k = L.map((q) => q.k).join() + en(), Q = datos(x0);
    if (k !== clave) {
      clave = k; el.querySelectorAll('.fz-c').forEach((e) => e.remove()); filas = new Map(); el.querySelector('.fz-datos').innerHTML = Q.map(([s, , t]) => `<span${corta.matches ? ` title="${t}"` : ''}><i>${s}</i> = <b></b> <em>${t}</em></span>`).join(''); K = [...el.querySelectorAll('.fz-datos b')];
      for (const q of L) { const e = D.createElement('div'); e.className = 'fz-c'; e.dataset.k = q.k; e.innerHTML = '<div class="t"><span></span><b></b></div><div class="f"><div class="s"></div><div class="n"></div></div><p class="e"></p><p class="x"></p>'; el.querySelector(`[data-g=${q.g}]`).append(e); filas.set(q.k, { c: e, t: e.querySelector('.t span'), r: e.querySelector('.t b'), s: e.querySelector('.s'), n: e.querySelector('.n'), e: e.querySelector('.e'), x: e.querySelector('.x'), f: '' }); }
    }
    Q.forEach((q, i) => cor(K[i], q[1])); for (const q of L) { const f = filas.get(q.k); cor(f.t, q.t); cor(f.r, q.r); if (f.f !== q.f) { f.f = q.f; f.s.innerHTML = q.f; } cor(f.n, q.n ? `= ${q.n}` : ''); const ti = corta.matches ? q.e : ''; if (f.c.title !== ti) f.c.title = ti; cor(f.e, q.e); cor(f.x, q.x); if (f.x.hidden === !!q.x) f.x.hidden = !q.x; }
  }
  el.addEventListener('click', (e) => { const c = e.target.closest('.fz-c'); if (c) c.classList.toggle('ver'); const d = e.target.closest('.fz-datos'); if (d && getComputedStyle(d).position === 'absolute') el.open = !el.open; });          // (en portátil o tableta la explicación está recogida: al tocar la cuenta, sale)
  el.addEventListener('toggle', () => { if (ancha.matches) { try { localStorage.setItem(LS, el.open ? '1' : '0'); } catch { /* sin guardar */ } } pinta(); if (alAbrir) alAbrir(); });
  return { pon(x) { x0 = x; pinta(); }, quita() { ancha.removeEventListener('change', pone); el.remove(); todas.remove(); } };
}
