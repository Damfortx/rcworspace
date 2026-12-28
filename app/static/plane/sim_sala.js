// Taller de aviones RC — simulador: volar con amigos. La sala vista por la persona: enlace, nombre, quién está, avisos, nombres sobre los aviones y flechas en el borde.
// Se baja sólo al crear una sala o al llegar con un enlace (#sala=CODIGO). La conexión es sim_red.js; los aviones ajenos los dibuja sim_escena.js (esc.otros).
import { red } from './sim_red.js?v=1';
import { tiros } from './sim_tiros.js?v=1';
import { ic } from './icons.js?v=1';
import { T } from './sim_txt.js?v=1';

const D = document, $ = (q, r) => r.querySelector(q), clamp = (v, a, b) => Math.min(b, Math.max(a, v)), CUPO = 8, MAXN = 16;
/** El código tal como se escribe en la dirección, o '' si no vale. */
export const limpia = (s) => { const c = String(s || '').trim().toUpperCase(); return /^[2-9A-HJKMNP-Z]{8}$/.test(c) ? c : ''; };
/* cada uno sale de su sitio: tres filas en la pista (12 m de ancho), a 4 m del de al lado. El primero, donde se sale siempre */
const SITIO = [[0, 0], [0, 4], [0, -4], [-6, 2], [-6, -2], [-12, 0], [-12, 4], [-12, -4]];
/** Punto de salida [norte, este, abajo] del piloto id, a partir del de siempre. */
export function sitio(id, modo, p) { const [n, e] = SITIO[id] || SITIO[0]; return modo === 'vuelo' ? [p[0] + 2 * n, p[1] + 2.5 * e, p[2] - 3 * (id % 3)] : [p[0] + n, p[1] + e, p[2]]; }
const plano = (s) => String(s || '').replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, MAXN);
const dice = (e, t) => { if (e && e.textContent !== t) e.textContent = t; };

/* o: {codigo: null = crear, op, guarda(), alSitio(): ya se sabe desde dónde sale, sal(), crea(), volar(): salir otra vez, dir(codigo): la dirección de la página} */
export function sala(u, o) {
  const capa = D.createElement('div'), lista = D.createElement('div'), marcas = new Map(), pilotos = new Map(); let R = null, pedido = o.codigo, codigo = '', yo = null, forma = '', dib = '', tA = 0, tN = 0, tAv = 0, tMira = 0, muerta = false, copiado = 0, calla = 0, era = '', aMano = false, caja = null, ult = null, TI = null, vistos = [];
  capa.className = 'sl-capa'; capa.setAttribute('aria-hidden', 'true'); $('.sm-3d', u.el).after(capa);
  lista.className = 'sl-lista'; lista.hidden = true; lista.innerHTML = `<button type="button" data-sl="lista">${ic('personas')}<b></b></button><ul></ul><p role="status"></p>`; capa.after(lista);
  const mal = pedido != null && !(pedido = limpia(pedido)), quien = (id, n) => plano(n) || T('sl_pil', id + 1), dibujo = () => u.d || u.d0;
  const estado = () => (mal ? 'mala' : R ? R.estado : 'conectando'), dentro = () => estado() === 'dentro' || (estado() === 'reconectando' && !!codigo), url = () => `${location.origin}${location.pathname}#sala=${codigo}`;

  // ---------------- conexión
  function conecta() { yo = null; R = red({ sala: codigo || pedido || null, nombre: plano(o.op.nombre), avion: dibujo(), combate: o.op.combate !== false, alCambiar: (r, q) => { if (TI && ['combate', 'toque', 'derribo', 'vida'].includes(q.t)) { TI.oye(q); if (q.t === 'toque' || q.t === 'vida') return; } if (q.t === 'dentro' && q.otraVez) baraja(r); mira(); } }); if (!TI && u.esc && u.esc.S) TI = tiros(u, { red: () => R, nombre: (id) => (pilotos.get(id) || {}).n || T('sl_pil', id + 1), avisa, op: o.op, volar: o.volar }); dib = JSON.stringify(dibujo()); mira(); const q = u.esc && u.esc.otros; if (q && q.calienta && !u.salaCal) { u.salaCal = true; Promise.resolve(q.calienta()).catch(() => {}); } }
  function suelta() { const r = R; R = null; if (r) r.cierra(); for (const id of [...pilotos.keys()]) quita(id); }
  function quita(id) { pilotos.delete(id); const m = marcas.get(id); if (m) { m.remove(); marcas.delete(id); } if (u.esc && u.esc.otros) u.esc.otros.quita(id); }
  /* lo que dice la red contra lo que hay puesto: así da igual en qué orden lleguen las noticias */
  function mira() {
    if (muerta || !R) return; const e = R.estado; if (e === 'reconectando') calla = Infinity; else if (e === 'dentro' && calla === Infinity) calla = performance.now() + 6000; if (e === 'dentro') {
      const nueva = R.sala && R.sala !== codigo, otro = R.yo != null && R.yo !== yo, primera = yo == null; if (nueva) { codigo = R.sala; o.dir(codigo); }
      for (const id of [...pilotos.keys()]) if (!R.otros.has(id)) { const n = pilotos.get(id).n; quita(id); avisa(T('sl_sale', n)); }
      for (const [id, q] of R.otros) { const n = quien(id, q.nombre), p = pilotos.get(id); if (!p) { pilotos.set(id, { n, avion: null }); if (!primera) avisa(T('sl_entra', n)); } else p.n = n; const z = pilotos.get(id); if (z.avion !== q.avion) { z.avion = q.avion; const s = JSON.stringify(q.avion); if (z.s !== s) { z.s = s; pon(id, q.avion); } } }
      if (otro) { yo = R.yo; o.alSitio(); }
    }
    if (e !== era) { era = e; if (['llena', 'limite', 'fuera'].includes(e)) { calla = 0; for (const id of [...pilotos.keys()]) quita(id); avisa(frase(e)); } } D.documentElement.classList.toggle('sala-on', dentro()); pinta(); pintaLista();
  }
  /* tras un corte los números se reparten otra vez: el 1 puede ser ahora otra persona. Que nadie salga un momento con el avión de otro */
  function baraja(r) { for (const [id, p] of [...pilotos]) { const q = r.otros.get(id); if (q && p.s !== JSON.stringify(q.avion)) quita(id); } }
  function pon(id, d) { if (!u.esc || !u.esc.otros) return; try { u.esc.otros.pon(id, d); } catch (e) { console.warn('simulador: no se pudo dibujar un avión de la sala', e); } }
  const frase = (e) => T({ conectando: pedido ? 'sl_ent' : 'sl_creando', reconectando: 'sl_rec', llena: 'sl_llena', limite: 'sl_lim', mala: 'sl_mala' }[e] || { version: 'sl_vieja', mala: 'sl_avn' }[R && R.motivo] || 'sl_sin');      // (el código ya se miró aquí: si el servidor dice «mala», es el avión)
  function avisa(t) { if (performance.now() < calla) return; clearTimeout(tAv); dice($('p', lista), t); tAv = setTimeout(() => dice($('p', lista), ''), 4500); }

  // ---------------- la fila del panel. Los nombres, siempre con textContent
  const btn = (a, t, c = 'u-l', i = '') => `<button type="button" class="u-b ${c}" data-sl="${a}">${i ? ic(i) : ''}<span>${T(t)}</span></button>`;
  function pinta(donde) {
    if (donde) { caja = donde; forma = ''; } if (!caja || !caja.isConnected) return; const e0 = estado(), en = dentro(), e = e0 === 'reconectando' && !en ? 'conectando' : e0, chica = u.f !== 'antes' && u.f !== 'carga', gu = en && !chica && R && R.combate, f = [en ? 'en' : e, chica, copiado > 0, aMano, gu && [gu.on, TI && TI.manda]].join();
    if (f !== forma) {
      const act = caja.contains(D.activeElement) ? D.activeElement.dataset.sl : ''; forma = f; const tc = T(copiado ? 'sl_ok' : 'sl_copia'), copia = `${chica ? `<button type="button" class="u-b u-l${copiado ? ' si' : ''}" data-sl="copia" aria-label="${tc}" title="${tc}">${ic(copiado ? 'listo' : 'enlace')}</button>` : btn('copia', copiado ? 'sl_ok' : 'sl_copia', copiado ? 'u-l si' : 'u-l', copiado ? 'listo' : 'enlace')}${navigator.share && !chica ? `<button type="button" class="u-b u-l" data-sl="comparte" aria-label="${T('sl_comp')}" title="${T('sl_comp')}">${ic('compartir')}</button>` : ''}`;
      caja.innerHTML = `<div class="sl-fila${en ? ' en' : ''}${chica ? ' chica' : ''}"><i>${ic(en || e === 'conectando' ? 'personas' : 'aviso')}</i><div><b>${T('amigos')}</b><span class="sl-est" role="status"></span></div>${en && chica ? copia : ''}${en || e === 'conectando' ? btn('sale', 'sl_sal') : e === 'fuera' || e === 'limite' ? btn('otra', 'reint') : btn('crea', 'sl_crea')}
        ${en && !chica ? `<div class="sl-enl"><input type="text" readonly data-sl="url" aria-label="${T('sl_enl')}">${copia}</div>${aMano ? `<small>${T('sl_man')}</small>` : ''}<label class="sl-nom"><span>${T('sl_nom')}</span><input type="text" data-sl="nombre" maxlength="${MAXN}" autocomplete="nickname" spellcheck="false" enterkeyhint="done"></label>${gu ? `<div class="sl-com"><span>${T('tb_combate')} <small>${T(matchMedia('(pointer:coarse)').matches ? 'tb_ay' : 'tb_ay_t')}</small></span>${TI && TI.manda ? `<button type="button" class="u-b u-l" role="switch" data-sl="combate" aria-label="${T('tb_combate')}" aria-checked="${gu.on}"><i></i>${T(gu.on ? 'si' : 'no')}</button>` : `<b>${T(gu.on ? 'si' : 'no')}</b>`}</div>` : ''}` : en && aMano ? `<div class="sl-enl"><input type="text" readonly data-sl="url" aria-label="${T('sl_enl')}"></div><small>${T('sl_man')}</small>` : ''}</div>`;
      const n = $('[data-sl=nombre]', caja); if (n) { n.value = o.op.nombre || ''; } const l = $('[data-sl=url]', caja); if (l) l.value = corta(); if (act) { const b = $(`[data-sl="${act === 'crea' || act === 'otra' || act === 'sale' ? (en ? 'copia' : act) : act}"]`, caja); if (b) b.focus({ preventScroll: true }); }
    }
    const nn = $('[data-sl=nombre]', caja); if (nn) nn.placeholder = yo == null ? '' : T('sl_pil', yo + 1);
    dice($('.sl-est', caja), e === 'dentro' ? (pilotos.size ? T('sl_n', pilotos.size + 1, CUPO) + ': ' + [T('sl_tu'), ...[...pilotos.values()].map((p) => p.n)].join(', ') : T('sl_solo')) : e0 !== e ? T('sl_sin') : frase(e));
  }
  /* en la caja se ve el final, que es lo que cambia; al tocarla sale entero y marcado */
  const corta = () => `…#sala=${codigo}`;
  function enlace(e) { const i = e.target; if (!i.dataset || i.dataset.sl !== 'url') return; if (e.type === 'focusin') { i.value = url(); i.select(); } else i.value = corta(); }
  /* 2 = lista y flechas, 1 = sólo flechas (teléfono, donde la lista estorba), 0 = nada */
  const chico = () => innerWidth < 821 || innerHeight < 500, ver = () => { const v = o.op.lista; return v === 0 || v === 1 && chico() || v === 2 ? v : chico() ? 1 : 2; };
  function pintaLista() {
    const e = estado(), en = dentro(), b = $('button', lista), L = $('ul', lista), n = pilotos.size + 1, v = ver(), on = v === 2; lista.hidden = !R || !(u.f === 'vuela' || u.f === 'antes' && chico()); b.hidden = !en;      // (en el teléfono la fila queda más abajo: el número se ve ya antes de volar)
    dice($('b', b), String(n)); b.setAttribute('aria-expanded', String(on)); const t = T(['sl_ve', 'sl_ve2', 'sl_oculta'][v ? v : chico() ? 0 : 1]); if (b.title !== t) { b.title = t; b.setAttribute('aria-label', `${T('sl_gente', n)}. ${t}`); }
    L.hidden = !on || !en || !pilotos.size; const N = [...pilotos].map(([id, p]) => p.n + (TI ? TI.marca(id) : '')); while (L.children.length > N.length) L.lastChild.remove(); while (L.children.length < N.length) L.append(D.createElement('li')); N.forEach((x, k) => dice(L.children[k], x));
    const q = $('p', lista), x = e === 'reconectando' || e === 'conectando' ? 'sl_rec' : ''; if (x) { clearTimeout(tAv); tAv = 0; q.dataset.fijo = 1; dice(q, T(x)); } else if (q.dataset.fijo) { delete q.dataset.fijo; dice(q, ''); }
  }

  // ---------------- botones de la sala
  async function copia() {
    let bien = false; try { await navigator.clipboard.writeText(url()); bien = true; } catch { const i = $('[data-sl=url]', caja || u.el); if (i) { i.focus(); try { bien = D.execCommand('copy'); } catch { /* a mano */ } } }
    if (muerta) return; if (bien) { clearTimeout(copiado); copiado = setTimeout(() => { copiado = 0; pinta(); }, 2500); aMano = false; } else aMano = true; pinta(); if (aMano) { const i = $('[data-sl=url]', caja); if (i) { i.blur(); i.focus(); } }
  }
  function toca(e) {
    const b = e.target.closest('[data-sl]'); if (!b || b.tagName !== 'BUTTON') return; const a = b.dataset.sl;
    if (a === 'copia') copia(); else if (a === 'combate') { if (R && R.combate) { R.combate.on = o.op.combate = !R.combate.on; o.guarda(); R.cambiaCombate(R.combate.on); pinta(); } } else if (a === 'comparte') navigator.share({ title: T('sl_ven'), url: url() }).catch(() => {}); else if (a === 'lista') { const v = ver(); o.op.lista = v === 2 ? 0 : v === 1 ? 2 : chico() ? 1 : 2; o.guarda(); b.blur(); pintaLista(); }
    else if (a === 'sale') o.sal(); else if (a === 'crea') o.crea(); else if (a === 'otra') { suelta(); if (dibujo()) conecta(); }
  }
  function escribe(e) { if (e.target.dataset.sl !== 'nombre') return; o.op.nombre = plano(e.target.value); clearTimeout(tN); tN = setTimeout(() => { o.guarda(); if (R) R.cambiaNombre(o.op.nombre); }, 600); }
  u.el.addEventListener('click', toca); u.el.addEventListener('input', escribe); for (const k of ['focusin', 'focusout']) u.el.addEventListener(k, enlace);

  // ---------------- nombres sobre los aviones; el que no se ve, con una flecha en el borde
  const TAPA = '.sm-panel,.sm-hud,.sm-bot,.sm-lupa,.sm-grita,.sm-guia>*,.smd-pal>*,.smd-pal>*>span,.sl-lista>*,.tb-boton,.fp-ir>*', choca = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3]; let tapan = [], tT = 0;
  function mide(now) { if (now - tT < 300) return; tT = now; const c = capa.getBoundingClientRect(); tapan = [...u.el.querySelectorAll(TAPA)].map((e) => e.getBoundingClientRect()).filter((b) => b.width && b.height).map((b) => [b.left - c.left - 4, b.top - c.top - 4, b.right - c.left + 4, b.bottom - c.top + 4]); }
  /* el sitio libre más cercano: un nombre no se pone encima de los números, los botones, las palancas ni otra flecha */
  function hueco(x, y, w, h, ocupa, W, H) {
    const caja = (q) => [q[0], q[1], q[0] + w, q[1] + h], cabe = (q) => q[0] >= 2 && q[1] >= 2 && q[0] + w <= W - 2 && q[1] + h <= H - 2; let L = [[x, y]];
    for (let v = 0; v < 4; v++) { L.sort((a, b) => Math.hypot(a[0] - x, a[1] - y) - Math.hypot(b[0] - x, b[1] - y)); const sig = []; for (const q of L) { const b = ocupa.find((o) => choca(caja(q), o)); if (!b) return q; for (const z of [[b[0] - w - 1, q[1]], [b[2] + 1, q[1]], [q[0], b[1] - h - 1], [q[0], b[3] + 1]]) if (cabe(z)) sig.push(z); } if (!sig.length) break; L = sig.slice(0, 12); } return [x, y];
  }
  function rotula(now) {
    if (!R || !u.esc.otros) return; if (TI) TI.rotula(); const W = capa.clientWidth, H = capa.clientHeight, fl = u.f === 'vuela' && ver() > 0; mide(now); const ocupa = [...tapan];
    const L = [...pilotos].map(([id, p]) => [id, p, u.esc.otros.pantalla(id)]).sort((a, b) => !!(b[2] && b[2].dentro) - !!(a[2] && a[2].dentro));      // (primero los que se ven: las flechas se apartan de sus nombres)
    for (const [id, p, q] of L) {
      let m = marcas.get(id); if (!m) { m = D.createElement('div'); m.className = 'sl-m'; m.innerHTML = '<i><svg viewBox="0 0 12 12"><path d="M2 1l9 5-9 5z"/></svg></i><span></span>'; m.hidden = true; capa.append(m); marcas.set(id, m); }
      const ve = !!q && q.dentro, borde = !!q && !ve && fl; if (!ve && !borde) { if (!m.hidden) m.hidden = true; continue; } if (m.hidden) m.hidden = false; const pon = (c, v) => { if (m.classList.contains(c) !== v) m.classList.toggle(c, v); }; dice(m.lastChild, p.n); pon('borde', borde); pon('viejo', !!p.viejo); pon('escudo', !!p.escudo); pon('apunta', !!TI && TI.blanco === id && o.op.camara === 'avion');
      const a = p.n + borde; if (p.a !== a) { p.a = a; p.w = m.offsetWidth; p.h = m.offsetHeight; }      // (se mide sólo cuando cambia)
      let x = clamp(q.x - p.w / 2, 2, W - p.w - 2), y = clamp(ve ? q.y - p.h - 4 : q.y - p.h / 2, 2, H - p.h - 2); if (borde) { pon('d', q.x > W / 2); x = clamp(x, 10, W - p.w - 10); y = clamp(y, 10, H - p.h - 10); [x, y] = hueco(x, y, p.w, p.h, ocupa, W, H); ocupa.push([x - 1, y - 2, x + p.w + 1, y + p.h + 2]); m.firstChild.style.transform = `rotate(${Math.round(q.ang * 180 / Math.PI)}deg)`; }
      else { if (tapan.some((o) => choca([x, y, x + p.w, y + p.h], o))) [x, y] = hueco(x, y, p.w, p.h, tapan, W, H); ocupa.push([x - 1, y - 2, x + p.w + 1, y + p.h + 2]); }      // (encima de la lupa parecería el nombre del avión de uno)
      m.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    }
  }

  /* un fallo dibujando a los demás no puede parar el vuelo de uno */
  let fallo = false; const cuida = (f) => (...a) => { try { f(...a); } catch (e) { if (!fallo) { fallo = true; console.error('simulador: la sala falló', e); } } };
  return {
    get codigo() { return codigo || pedido || ''; }, get mala() { return mal; }, estado: () => ({ estado: estado(), codigo, yo, n: pilotos.size + (dentro() ? 1 : 0), nombres: [...pilotos.values()].map((p) => p.n) }), dentro, pinta, sitio: (modo, p) => (yo == null ? p : sitio(yo, modo, p)),
    /* el avión está listo o quizá cambió (otro, otro color, otra hélice): el servidor admite un cambio cada dos segundos */
    avion() { if (muerta || mal || !dibujo()) return; if (!R) { conecta(); return; } clearTimeout(tA); tA = setTimeout(() => { const s = JSON.stringify(dibujo()); if (!R || s === dib) return; if (R.estado === 'fuera' && R.motivo === 'mala') { suelta(); conecta(); } else { dib = s; R.cambiaAvion(dibujo()); } }, 2100); },
    /* cada cuadro, antes de pintar: lo mío sale y lo de los demás se coloca. Los mandos van con el compensador, que es como están de verdad las superficies (en un ala volante, varios grados) */
    cuadro: cuida((pose, m, now) => {
      if (!R) return; ult = [pose, m]; if (now - tMira > 250) { tMira = now; if (R.estado !== 'dentro' || R.otros.size !== pilotos.size) mira(); pintaLista(); }
      const E = u.E, tr = (u.f !== 'antes' && !u.enMano && u.S && u.S.trim) || {}, palo = (c) => clamp((m[c] || 0) + (tr[c] || 0), -1, 1), vuela = u.f === 'vuela' || u.f === 'fin', quieto = !vuela || u.enMano, k = u.lenta ? 0.35 : 1, mia = { pos: pose.pos, q: pose.q, vel: quieto ? [0, 0, 0] : pose.vel.map((v) => v * k) }, salio = R.envia(mia, { ail: palo('ail'), ele: palo('ele'), rud: palo('rud'), flap: m.flap || 0, thr: vuela && u.k0 && !(E && E.helice === false) && u.f !== 'fin' ? m.thr || 0 : 0 },
        (u.f === 'vuela' && !u.enMano ? 1 : 0) | (u.enMano ? 2 : 0) | (E && E.roto ? 4 : 0) | (u.f === 'pausa' ? 8 : 0) | (m.tren !== 0 ? 16 : 0), now, !!TI && TI.quiere(m, now));
      const L = vistos = R.muestra(now); for (const q of L) { const p = pilotos.get(q.id); if (p) { p.viejo = q.viejo; p.escudo = !!TI && TI.escudo(q); } } if (TI) TI.cuadro(mia, salio === 2, L, now); if (u.esc.otros) u.esc.otros.mueve(L);      // (deploy/client.js mira las clases sala-on y sim-vuela para no recargar en pleno vuelo)
    }),
    /* el más cercano que esté volando, para la vista FPV: {n, pos} o null */
    cerca(E) { let r = null, m = Infinity; for (const q of vistos) { const p = pilotos.get(q.id); if (!p || q.viejo || !(q.banderas & 1)) continue; const d = Math.hypot(q.pos[0] - E.pos[0], q.pos[1] - E.pos[1], q.pos[2] - E.pos[2]); if (d < m) { m = d; r = { n: p.n, pos: q.pos }; } } return r; }, get tiros() { return TI; },
    /* la pestaña se esconde: que los demás sepan que está en pausa */
    esconde() { if (ult) this.cuadro(ult[0], ult[1], performance.now()); },
    rotula: cuida(rotula), idioma() { forma = ''; if (TI) TI.idioma(); lista.querySelector('button').title = ''; for (const [id, p] of pilotos) { const q = R && R.otros.get(id); if (q) p.n = quien(id, q.nombre); } pinta(); pintaLista(); },
    cierra() { muerta = true; if (TI) { TI.fin(); TI = null; } for (const t of [tA, tN, tAv, copiado]) clearTimeout(t); u.el.removeEventListener('click', toca); u.el.removeEventListener('input', escribe); for (const k of ['focusin', 'focusout']) u.el.removeEventListener(k, enlace); suelta(); D.documentElement.classList.remove('sala-on'); capa.remove(); lista.remove(); },
  };
}
