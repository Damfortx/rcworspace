// Taller de aviones RC — simulador, volar con amigos: los disparos (de pintura). Trazadoras, manchas, humo, la mira, el botón del teléfono y lo que pasa cuando te derriban.
// Cada disparo sale justo con un estado de vuelo (sim_red.js, bandera 32): el servidor sabe desde dónde y hacia dónde, y los demás lo dibujan sin otro mensaje. Si le da a quien se VE, lo dice quien dispara; vida, derribos y
// caídas los lleva el servidor (app/combate.py), que comprueba si es creíble. Marco: norte, este, abajo (m), como la física; sólo al pintar se pasa a la escena. Todo va en listas de tamaño fijo: nada se crea al disparar.
import * as MA from './sim_mando.js?v=1';
import { FPV } from './sim_escena.js?v=1';
import { T } from './sim_txt.js?v=1';
export const VIDA = 6, BALA = 140, DURA = 1.1;
const G = 9.81, AGUANTA = 22, ENFRIA = 3, BAJO = 1.5, NB = 96, NH = 256, INC = FPV.grados * Math.PI / 180, D = document, lim = (v, a, b) => Math.min(b, Math.max(a, v));
const COLOR = [0xffd21f, 0x2fd3ff, 0xff4fa3, 0x7dff4f, 0xff8a1f, 0xb57bff, 0xff4a3d, 0xffffff], PUNTO = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2v5M12 17v5M2 12h5M17 12h5"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="1.200"/></svg>';
/* hacia dónde apunta la mira de un avión con giro q = [w, x, y, z] → o */
export function mira(q, o) { const [w, x, y, z] = q, c = Math.cos(INC), s = -Math.sin(INC); o[0] = c * (1 - 2 * (y * y + z * z)) + s * 2 * (x * z + w * y); o[1] = c * 2 * (x * y + w * z) + s * 2 * (y * z - w * x); o[2] = c * 2 * (x * z - w * y) + s * (1 - 2 * (x * x + y * y)); return o; }

/* o: {red(): la conexión, nombre(id), avisa(texto), op, volar()} */
export function tiros(u, o) {
  const { S, THREE, cam } = u.esc, A = u.el, crea = (c, h = '', t = 'div') => { const e = D.createElement(t); e.className = c; e.innerHTML = h; return e; }, dice = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  // ---------------- la página
  const capa = crea('tb', `<div class="tb-golpe"></div><div class="tb-mira" hidden><s></s><svg viewBox="-20 -20 40 40"><path d="M-13-13l7 7M13-13l-7 7M-13 13l7-7M13 13l-7-7"/></svg></div><div class="tb-ade" hidden></div><p class="tb-dice" role="status"></p>`), celda = crea('tb-c', `<b>${'<i></i>'.repeat(VIDA)}</b><s><i></i></s><small></small>`), boton = crea('tb-boton', PUNTO, 'button');
  capa.hidden = celda.hidden = boton.hidden = true; boton.type = 'button'; A.querySelector('.sm-hud').before(capa); A.querySelector('.sm-hud').append(celda); A.querySelector('.sm-dedos').after(boton); const [golpe, mir, ade, texto] = capa.children, puntos = [...celda.firstChild.children], barra = celda.children[1].firstChild, marca = celda.lastChild;
  let dedo = null; const suelta = (e) => { if (e && e.pointerId !== dedo) return; dedo = null; MA.fuego(false); boton.classList.remove('si'); };
  boton.addEventListener('pointerdown', (e) => { e.preventDefault(); if (dedo != null) return; dedo = e.pointerId; try { boton.setPointerCapture(dedo); } catch { /* fingido */ } MA.fuego(true); boton.classList.add('si'); }); for (const k of ['pointerup', 'pointercancel', 'lostpointercapture']) boton.addEventListener(k, suelta); boton.addEventListener('contextmenu', (e) => e.preventDefault());
  // ---------------- las balas y las nubes, en la escena
  const bp = new Float64Array(3 * NB), bv = new Float64Array(3 * NB), bt = new Float32Array(NB).fill(9), bd = new Int8Array(NB), bs = new Int32Array(NB), mias = new Uint8Array(NB); let ib = 0, ih = 0;
  const M = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ toneMapped: false, fog: false }), NB), mm = M.instanceMatrix.array, mc = new Float32Array(3 * NB); M.instanceColor = new THREE.InstancedBufferAttribute(mc, 3); M.instanceMatrix.setUsage(THREE.DynamicDrawUsage); M.instanceColor.setUsage(THREE.DynamicDrawUsage); M.count = 0; M.frustumCulled = false; for (let k = 0; k < NB; k++) mm[16 * k + 15] = 1;
  const hp = new Float32Array(3 * NH), hc = new Float32Array(4 * NH), hs = new Float32Array(NH), hv = new Float32Array(3 * NH), ht = new Float32Array(NH).fill(9), hd = new Float32Array(NH).fill(1), h0 = new Float32Array(NH), h1 = new Float32Array(NH), ha = new Float32Array(NH), g = new THREE.BufferGeometry(); for (const [n, a, k] of [['position', hp, 3], ['c', hc, 4], ['s', hs, 1]]) g.setAttribute(n, new THREE.BufferAttribute(a, k).setUsage(THREE.DynamicDrawUsage));
  const P = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { k: { value: 500 } }, vertexShader: 'attribute vec4 c; attribute float s; uniform float k; varying vec4 vC; void main(){ vC=c; vec4 p=modelViewMatrix*vec4(position,1.); gl_Position=projectionMatrix*p; gl_PointSize=c.a>0.?clamp(k*s/max(.1,-p.z),1.,260.):0.; }', fragmentShader: 'varying vec4 vC; void main(){ float d=length(gl_PointCoord-.5)*2.; if(d>1.||vC.a<=0.) discard; gl_FragColor=vec4(vC.rgb,vC.a*(1.-d*d*d)); #include <colorspace_fragment>\n }'.replace('#include', '\n#include') })); P.frustumCulled = false; P.renderOrder = 5; S.add(M, P);
  const col = COLOR.map((c) => new THREE.Color(c)), HUMO = [new THREE.Color(0xb9bec4), new THREE.Color(0x33363a)], POLVO = new THREE.Color(0xb7a98a), eje = [0, 0, 0], v3 = new THREE.Vector3(), azar = () => Math.random() - 0.5;
  /* una nubecilla: dónde, a qué velocidad, color, tamaño al nacer y al irse (m), cuánto dura (s), opacidad */
  function nube(n, e, d, vn, ve, vd, c, s0, s1, dura, a) { const k = ih, j = 3 * k; ih = (ih + 1) % NH; hp[j] = e; hp[j + 1] = n; hp[j + 2] = -d; hv[j] = ve; hv[j + 1] = vn; hv[j + 2] = -vd; hc[4 * k] = c.r; hc[4 * k + 1] = c.g; hc[4 * k + 2] = c.b; ha[k] = a; h0[k] = s0; h1[k] = s1; hd[k] = dura; ht[k] = 0; }
  const mancha = (n, e, d, c, k) => { for (let i = 0; i < k; i++) nube(n + azar() * 0.4, e + azar() * 0.4, d + azar() * 0.4, azar() * 6, azar() * 6, azar() * 6, c, 0.15, 0.55, 0.3 + 0.25 * Math.random(), 0.75); };
  function bala(de, pos, q, vel, mia, seq) { const k = ib, j = 3 * k; ib = (ib + 1) % NB; mira(q, eje); for (let i = 0; i < 3; i++) { bv[j + i] = vel[i] + BALA * eje[i]; bp[j + i] = pos[i]; } bt[k] = 0; bd[k] = de; mias[k] = mia ? 1 : 0; bs[k] = seq; }

  // ---------------- el sonido: dos pitidos cortos, sólo con el sonido puesto
  let X = null; const pita = (a, b, s, v, t = 'square') => { if (!o.op.sonido) return; try { X ||= new (window.AudioContext || window.webkitAudioContext)(); if (X.state !== 'running') X.resume(); const y = X.currentTime, z = X.createOscillator(), w = X.createGain(); z.type = t; z.frequency.setValueAtTime(a, y); z.frequency.exponentialRampToValueAtTime(b, y + s); w.gain.setValueAtTime(v, y); w.gain.exponentialRampToValueAtTime(0.0008, y + s); z.connect(w); w.connect(X.destination); z.start(y); z.stop(y + s); } catch { /* sin sonido */ } };

  // ---------------- estado
  let calor = 0, quemado = false, listo = false, era = null, nace = 0, ant = 0, escudo = 0, tD = 0, cae = null, L = [], mio = null, on = false, blanco = null, firma = '', nMia = 0, ancho = 1, alto = 1, tP = 0; const visto = new Int32Array(8).fill(-1), humo = new Float32Array(9);
  const guerra = () => { const R = o.red(); return R && R.estado === 'dentro' && R.combate && R.combate.on ? R.combate : null; }, yo = () => { const c = guerra(); return c ? c.p[o.red().yo] || null : null; };
  const anuncia = (t, ms = 2600) => { clearTimeout(tD); dice(texto, t); tD = setTimeout(() => dice(texto, ''), ms); }, marcaDe = (id) => { const c = guerra(), p = c && c.p[id]; return p ? ` · ${p[1]}–${p[2]}` : ''; }, parpadea = (e) => { e.classList.remove('si'); void e.offsetWidth; e.classList.add('si'); };
  function deja() { if (!cae) return; cae = null; u.abatido = null; A.classList.remove('abatido'); }

  return {
    /* lo que dice el servidor (sim_red.js) */
    oye(q) {
      const R = o.red(), y = R.yo; if (q.t === 'combate') { if (era !== null && era !== !!q.on) o.avisa(T(q.on ? 'tb_si' : 'tb_no')); era = !!q.on; }
      else if (q.t === 'toque') { if (q.a === y) { parpadea(golpe); pita(170, 70, 0.16, 0.16, 'sawtooth'); if (navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) try { navigator.vibrate(45); } catch { /* sin permiso */ } } else if (q.de === y) { parpadea(mir); pita(1500, 2100, 0.07, 0.07, 'sine'); } }
      else if (q.t === 'vida') escudo = q.escudo ? performance.now() + 1000 * q.escudo : 0;
      else if (q.t === 'derribo') {
        if (q.a === y) { if (q.de != null) anuncia(T('tb_te', o.nombre(q.de)), 5000); if (u.f === 'vuela' && u.E && !u.E.roto && !u.enMano) { cae = { t: performance.now(), S: u.S, fin: 0 }; u.abatido = { thr: 0, ail: Math.random() < 0.5 ? -0.55 : 0.55, ele: -0.25, rud: 0, flap: 0 }; A.classList.add('abatido'); pita(420, 60, 0.7, 0.12, 'sawtooth'); } }
        else if (q.de === y) { anuncia(T('tb_diste', o.nombre(q.a))); pita(700, 1500, 0.25, 0.08, 'triangle'); } else o.avisa(q.de == null ? T('tb_solo', o.nombre(q.a)) : T('tb_otro', o.nombre(q.de), o.nombre(q.a)));
      }
    },
    /* ¿se quiere disparar ahora? (antes de mandar el estado) */
    quiere(m, now) {
      if (u.S !== mio) { mio = u.S; nace = now; listo = false; } if (u.enMano) { nace = now; listo = false; } if (!m.fuego) listo = true; const p = yo(), E = u.E;
      return !!(m.fuego && listo && p && p[0] > 0 && u.f === 'vuela' && !u.enMano && !u.abatido && E && !E.roto && -E.pos[2] > BAJO && now - nace > 1000 && !quemado);
    },
    /* cada cuadro, antes de pintar. e = lo que se mandó {pos, q, vel}; salio: con un disparo; lista = los demás tal como se ven */
    cuadro(e, salio, lista, now) {
      const dt = ant ? Math.min(0.1, (now - ant) / 1000) : 0, R = o.red(), c = guerra(), p = yo(); ant = now; L = lista; on = !!p;
      calor = Math.max(0, calor - ENFRIA / AGUANTA * dt); if (quemado && calor < 0.4) quemado = false; if (salio) { bala(R.yo, e.pos, e.q, e.vel, true, R.seq); nMia++; calor += 1 / AGUANTA; if (calor >= 1) quemado = true; escudo = 0; pita(900, 260, 0.08, 0.05); }
      for (const q of L) { const v = c && c.p[q.id]; if (v) v[0] = VIDA - (q.golpes & 15); if (q.banderas & 32 && visto[q.id] !== q.seq) { bala(q.id, q.pos, q.q, q.vel, false, 0); visto[q.id] = q.seq; } }
      // las balas vuelan; las mías miran si le dan a alguien donde se le VE
      let n = 0; const ce = cam.position.x, cn = cam.position.y, cz = cam.position.z;
      for (let k = 0; k < NB; k++) {
        if (bt[k] > DURA) continue; const j = 3 * k, x = bp[j], y = bp[j + 1], z = bp[j + 2]; bt[k] += dt; bv[j + 2] += G * dt; const nx = bp[j] = x + bv[j] * dt, ny = bp[j + 1] = y + bv[j + 1] * dt, nz = bp[j + 2] = z + bv[j + 2] * dt;
        if (nz > 0) { bt[k] = 9; nube(nx, ny, -0.05, 0, 0, -1.2, POLVO, 0.2, 0.9, 0.5, 0.7); continue; }
        if (mias[k] && c && dt) { let dio = false; for (const q of L) { const v = c.p[q.id]; if (!v || !(v[0] > 0) || q.viejo || !(q.banderas & 1) || q.banderas & 14 || -q.pos[2] <= BAJO) continue; const dx = nx - x, dy = ny - y, dz = nz - z, s = lim(((q.pos[0] - x) * dx + (q.pos[1] - y) * dy + (q.pos[2] - z) * dz) / (dx * dx + dy * dy + dz * dz), 0, 1), a = Math.hypot(x + dx * s - q.pos[0], y + dy * s - q.pos[1], z + dz * s - q.pos[2]), av = u.esc.otros.avion(q.id);
          if (a < radio(av)) { bt[k] = 9; dio = true; if (q.golpes & 16) nube(q.pos[0], q.pos[1], q.pos[2], 0, 0, 0, col[1], 0.8, 3, 0.35, 0.5); else { mancha(q.pos[0], q.pos[1], q.pos[2], col[R.yo & 7], 5); R.dio(q.id, bs[k], q.seq); } break; } } if (dio) continue; }
        // una barrita a lo largo de su camino, que de lejos no se queda en nada
        const ve = Math.hypot(bv[j], bv[j + 1], bv[j + 2]), fx = bv[j + 1] / ve, fy = bv[j] / ve, fz = -bv[j + 2] / ve, h = Math.hypot(fx, fy) || 1, lx = -fy / h, ly = fx / h, w = lim(0.0055 * Math.hypot(ny - ce, nx - cn, -nz - cz), 0.04, 0.6), l = Math.min(3, 0.4 + ve * bt[k] * 0.6), i = 16 * n, t = col[bd[k] & 7];
        mm[i] = lx * w; mm[i + 1] = ly * w; mm[i + 2] = 0; mm[i + 4] = -fz * ly * w; mm[i + 5] = fz * lx * w; mm[i + 6] = (fx * ly - fy * lx) * w; mm[i + 8] = fx * l; mm[i + 9] = fy * l; mm[i + 10] = fz * l; mm[i + 12] = ny; mm[i + 13] = nx; mm[i + 14] = -nz - 0.12; mc[3 * n] = t.r; mc[3 * n + 1] = t.g; mc[3 * n + 2] = t.b; n++;
      }
      if (n || M.count) { M.count = n; M.instanceMatrix.needsUpdate = M.instanceColor.needsUpdate = true; }
      // humo según el daño
      if (c) { if (p && u.f !== 'antes' && !(u.f === 'fin' && u.E.roto && cae === null)) echa(8, e.pos, e.vel, u.abatido ? VIDA : VIDA - p[0], dt); for (const q of L) echa(q.id, q.pos, q.vel, c.p[q.id] ? q.golpes & 15 : 0, dt); }
      let vivas = false; for (let k = 0; k < NH; k++) { if (ht[k] >= hd[k]) { if (hc[4 * k + 3]) { hc[4 * k + 3] = 0; vivas = true; } continue; } vivas = true; ht[k] += dt; const s = Math.min(1, ht[k] / hd[k]), j = 3 * k; hp[j] += hv[j] * dt; hp[j + 1] += hv[j + 1] * dt; hp[j + 2] += hv[j + 2] * dt; hs[k] = h0[k] + (h1[k] - h0[k]) * Math.sqrt(s); hc[4 * k + 3] = s < 1 ? ha[k] * (1 - s) : 0; }
      if (vivas) { for (const a of ['position', 'c', 's']) g.attributes[a].needsUpdate = true; } P.material.uniforms.k.value = u.esc.R.domElement.height / 2 * cam.projectionMatrix.elements[5];
      // derribado: cae sin mando hasta el suelo, y al rato sale otra vez
      if (cae) { if (u.S !== cae.S || u.f === 'antes' || u.f === 'carga') deja(); else { if (u.f === 'fin' && !cae.fin) cae.fin = now; if (u.f === 'vuela' && now - cae.t > 10000 || cae.fin && now - cae.fin > 2600 && now - cae.t > 3300) { deja(); o.volar(); } } }
      pinta(p, now);
    },
    /* después de pintar: la mira y, delante del rival, el punto adonde hay que apuntar */
    rotula() {
      const E = u.E, cual = o.op.camara, si = on && u.f === 'vuela' && !u.enMano && !u.abatido && cual !== 'piloto' && E; if (mir.hidden === !!si) mir.hidden = !si; blanco = null; if (!si) { if (!ade.hidden) ade.hidden = true; return; }
      mira(E.q, eje); let mejor = 0.82, bt0 = 0, ax = 0, ay = 0, az = 0; const c = guerra();
      for (const q of L) { const v = c && c.p[q.id]; if (!v || !(v[0] > 0) || q.viejo || !(q.banderas & 1) || q.banderas & 14) continue; const rx = q.pos[0] - E.pos[0], ry = q.pos[1] - E.pos[1], rz = q.pos[2] - E.pos[2], d = Math.hypot(rx, ry, rz), cs = (rx * eje[0] + ry * eje[1] + rz * eje[2]) / (d || 1); if (cs < mejor || d > 170) continue; let t = d / BALA, x = rx, y = ry, z = rz; for (let k = 0; k < 4; k++) { x = rx + (q.vel[0] - E.vel[0]) * t; y = ry + (q.vel[1] - E.vel[1]) * t; z = rz + (q.vel[2] - E.vel[2]) * t - G * t * t / 2; t = Math.hypot(x, y, z) / BALA; } if (t > DURA) continue; mejor = cs; blanco = q; bt0 = t; ax = x; ay = y; az = z; }
      const lejos = blanco ? Math.hypot(ax, ay, az) : 60; pon(mir, E.pos, eje[0] * lejos, eje[1] * lejos, eje[2] * lejos); if (ade.hidden === !!blanco) ade.hidden = !blanco;
      if (blanco) { pon(ade, E.pos, ax, ay, az); const r = radio(u.esc.otros.avion(blanco.id)), fuera = Math.acos(lim((ax * eje[0] + ay * eje[1] + az * eje[2]) / lejos, -1, 1)), ya = fuera < r / lejos; if (ade.classList.contains('ya') !== ya) ade.classList.toggle('ya', ya); }
    },
    marca: marcaDe, escudo: (q) => !!(on && q.golpes & 16 && q.banderas & 1), get blanco() { return blanco && blanco.id; }, get manda() { const R = o.red(); return !!(R && R.combate && R.combate.manda === R.yo); }, idioma() { firma = ''; },
    estado: () => ({ on, yo: yo(), calor, quemado, abatido: !!cae, disparos: nMia, vivas: M.count, blanco: blanco && blanco.id, escudo: performance.now() < escudo, p: guerra() && guerra().p }),
    fin() { deja(); suelta(); clearTimeout(tD); capa.remove(); celda.remove(); boton.remove(); S.remove(M, P); M.geometry.dispose(); M.material.dispose(); M.dispose(); g.dispose(); P.material.dispose(); if (X) X.close().catch(() => {}); X = null; },
  };
  function radio(av) { return lim((av && av.medio ? av.medio : 500) / 1000, 0.5, 2) + 0.35; }
  /* el propio (8), más tenue: se vuela justo detrás de él */
  function echa(id, pos, vel, d, dt) { if (d < 2) return; humo[id] += dt * (d < 4 ? 9 : 18); while (humo[id] >= 1) { humo[id]--; nube(pos[0] + azar() * 0.2, pos[1] + azar() * 0.2, pos[2] + azar() * 0.2, vel[0] * 0.15 + azar(), vel[1] * 0.15 + azar(), vel[2] * 0.15 - 0.8, HUMO[d < 4 ? 0 : 1], 0.3, d < 4 ? 1.1 : 1.8, d < 4 ? 0.9 : 1.4, (d < 4 ? 0.4 : 0.5) * (id === 8 ? 0.4 : 1)); } }
  function pon(e, p, n, es, d) { v3.set(p[1] + es, p[0] + n, -(p[2] + d)).project(cam); const s = e.style; if (v3.z > 1) { s.opacity = 0; return; } s.opacity = 1; s.transform = `translate(${((v3.x + 1) / 2 * ancho).toFixed(1)}px,${((1 - v3.y) / 2 * alto).toFixed(1)}px)`; }
  function pinta(p, now) {
    if (now - tP < 90) { mir.style.setProperty('--c', calor.toFixed(2)); return; } tP = now; ancho = capa.clientWidth || A.clientWidth; alto = capa.clientHeight || A.clientHeight; if (capa.hidden === !!p) capa.hidden = celda.hidden = !p; const d = A.querySelector('.sm-dedos'), b = !!p && u.f === 'vuela' && !!d && !d.hidden; if (boton.hidden === b) { boton.hidden = !b; if (!b) suelta(); } if (!p) return;
    const m = MA.palanca(MA.modo(), 'thr')[0], f = [p, quemado, now < escudo, m, T('tb_fuego')].join(); barra.style.transform = `scaleX(${calor.toFixed(2)})`; if (f === firma) return; firma = f; puntos.forEach((e, k) => e.classList.toggle('no', k >= p[0])); celda.classList.toggle('calor', quemado); mir.classList.toggle('calor', quemado); boton.classList.toggle('calor', quemado); boton.classList.toggle('der', m === 'R'); boton.setAttribute('aria-label', T('tb_fuego'));
    celda.title = T('tb_marca', p[1], p[2]); dice(marca, now < escudo ? T('tb_prot') : quemado ? T('tb_calor') : `${p[1]} – ${p[2]}`);
  }
}
