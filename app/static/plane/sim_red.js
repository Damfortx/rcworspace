// Taller de aviones RC — simulador, volar con amigos: la conexión. Cada navegador calcula sólo su avión; por aquí van y vienen, 15 veces por segundo, dónde está y cómo se mueve (40 bytes).
// Todo pasa por el servidor, que sólo lo reenvía (/api/fly): nadie ve la dirección de nadie. Sin DOM ni dibujo: también corre en node (docs/avion/tests/test_sim_red.mjs pone su WebSocket y su reloj).
// Los demás se enseñan con un poco de retraso (150 ms; más si la red va a tirones) y en el reloj de quien envía: así entre dos paquetes siempre hay por dónde pasar.
export const BANDERAS = { vuela: 1, mano: 2, roto: 4, pausa: 8, tren: 16, tiro: 32 }, BYTES = 40, LARGO_NOMBRE = 16, TIRO_CADA = 120;      // ms entre disparos: sale uno de cada dos estados
const CADA = 1000 / 15, LENTO = 2000, LATIDO = 20000, RETRASO = 150, RETRASO_MAX = 450, ADELANTA = 250, VIEJO = 3000, ESPERA = [500, 1000, 2000, 4000, 8000, 16000, 30000], AVION_CADA = 2100, COLA = 4096, LETRAS = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';
const lim = (v, a, b) => Math.min(b, Math.max(a, v)), num = (v) => (Number.isFinite(+v) ? +v : 0), i8 = (v) => Math.round(lim(num(v), -1, 1) * 127), i16 = (v) => Math.round(lim(v, -32767, 32767));
/* código de sala tal como lo pega una persona (minúsculas, espacios) → 8 letras, o null */
export const limpiaSala = (s) => { const c = String(s ?? '').toUpperCase().replace(/[\s-]/g, ''); return c.length === 8 && [...c].every((x) => LETRAS.includes(x)) ? c : null; };
export const limpiaNombre = (s) => [...String(s ?? '').replace(/[\p{C}\p{Zl}\p{Zp}]/gu, '').replace(/\s+/g, ' ').trim()].slice(0, LARGO_NOMBRE).join('').trim();

// ------------------------------------------------------------------ los 40 bytes
/* E = {pos:[n,e,d] m, q:[w,x,y,z], vel:[n,e,d] m/s}; mandos −1…1 y thr 0…1 → ArrayBuffer, o null si algún número no sirve */
export function codifica(E, mandos, banderas, seq, ms) {
  const { pos: p, q, vel: v } = E || {}; if (!p || !q || !v || ![...p, ...q, ...v].every(Number.isFinite)) return null; const m = mandos || {}, l = Math.hypot(...q); if (l < 1e-6) return null;
  const b = new ArrayBuffer(BYTES), D = new DataView(b); D.setUint8(0, 1); D.setUint8(1, banderas & 255); D.setUint16(2, seq & 65535, true); D.setUint32(4, Math.floor(ms) >>> 0, true);
  for (let k = 0; k < 3; k++) { D.setFloat32(8 + 4 * k, p[k], true); D.setInt16(28 + 2 * k, i16(v[k] * 100), true); } for (let k = 0; k < 4; k++) D.setInt16(20 + 2 * k, i16(q[k] / l * 32767), true);
  D.setInt8(34, i8(m.ail)); D.setInt8(35, i8(m.ele)); D.setInt8(36, i8(m.rud)); D.setInt8(37, i8(m.flap)); D.setUint8(38, Math.round(lim(num(m.thr ?? m.gas), 0, 1) * 255)); D.setUint8(39, 0); return b;
}
/* un estado, desde su primer byte (el del tipo o, en lo que manda el servidor, el de la persona) */
export function descodifica(D, o = 0) {
  const q = [0, 1, 2, 3].map((k) => D.getInt16(o + 20 + 2 * k, true) / 32767), l = Math.hypot(...q) || 1, m = (k) => D.getInt8(o + k) / 127;
  return { banderas: D.getUint8(o + 1), seq: D.getUint16(o + 2, true), ms: D.getUint32(o + 4, true), pos: [0, 1, 2].map((k) => D.getFloat32(o + 8 + 4 * k, true)), q: q.map((v) => v / l), vel: [0, 1, 2].map((k) => D.getInt16(o + 28 + 2 * k, true) / 100), mandos: { ail: m(34), ele: m(35), rud: m(36), flap: m(37) }, gas: D.getUint8(o + 38) / 255, golpes: D.getUint8(o + 39) };
}
/* paquete del servidor → [{id, …estado}] ([] si no cuadra el largo) */
export function abrePaquete(b) { const D = new DataView(b), n = b.byteLength >= 2 && D.getUint8(0) === 2 ? D.getUint8(1) : 0; if (b.byteLength !== 2 + n * BYTES) return []; return Array.from({ length: n }, (_, k) => ({ id: D.getUint8(2 + k * BYTES), ...descodifica(D, 2 + k * BYTES) })); }

// ------------------------------------------------------------------ giros
const por = (a, b) => [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3], a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2], a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1], a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]];
/* de a a b por el camino corto (q y −q son el mismo giro); u > 1 sigue girando igual */
export function gira(a, b, u) {
  let c = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]; const s = c < 0 ? -1 : 1; c = Math.min(1, c * s); let x = 1 - u, y = u; if (c < 0.9999) { const t = Math.acos(c), n = Math.sin(t); x = Math.sin((1 - u) * t) / n; y = Math.sin(u * t) / n; }
  const r = [0, 1, 2, 3].map((k) => x * a[k] + s * y * b[k]), l = Math.hypot(...r) || 1; return r.map((v) => v / l);
}

// ------------------------------------------------------------------ lo que se sabe de otro avión
/* llega(e, t): un estado y cuándo llegó (reloj de aquí, ms). en(t): dónde enseñarlo en ese momento */
export function pista() {
  let L = [], D = [], des = null, retraso = RETRASO, visto = -Infinity, tA = null, ult = null, fuera = false, cor = null;
  const rapido = (a) => (a.banderas & 1) && !(a.banderas & 14);                  // en pausa, en la mano o roto, la velocidad que diga no mueve nada
  const minimo = () => D.reduce((m, x) => Math.min(m, x[1]), Infinity);
  return {
    llega(e, t) {
      const z = L[L.length - 1]; let ms = e.ms; if (z) { const d = (e.ms - (z.ms >>> 0)) | 0; ms = z.ms + d;      // u32: da la vuelta a los 49 días
        if (Math.abs((t - ms) - des) > 5000) { L = []; D = []; des = null; cor = null; ms = e.ms; }                    // otro reloj (volvió a abrir la página) o estuvo dormido
        else if (L.some((x) => x.seq === e.seq && Math.abs(x.ms - ms) < 30000) || ms < z.ms - 2000) return false; }
      visto = t; let i = L.length; while (i && L[i - 1].ms > ms) i--; if (i && L[i - 1].ms === ms) return false; L.splice(i, 0, { ...e, ms }); if (L.length > 45) L.shift();
      D.push([t, t - ms]); while (D.length > 1 && (D[0][0] < t - 12000 || D.length > 200)) D.shift(); const m = minimo(); if (des === null || (D.length < 8 && m < des)) des = m; return true;      // des = lo que marca el reloj de aquí menos el de allí, con el viaje más corto visto
    },
    en(t) {
      if (!L.length) return null; const dt = tA === null ? 0 : lim(t - tA, 0, 250); tA = t;
      // los relojes se separan y la red cambia: se corrige poco a poco, para que el avión no dé saltos
      const m = minimo(), orden = D.map((x) => x[1] - m).sort((a, b) => a - b), tarde = orden[Math.floor(0.95 * (orden.length - 1))] || 0, quiero = lim(tarde + CADA + 20, RETRASO, RETRASO_MAX); des += lim(m - des, -0.1 * dt, 0.02 * dt); retraso += lim(quiero - retraso, -0.03 * dt, 0.12 * dt);
      const T = t - des - retraso; while (L.length > 2 && L[1].ms < T - 1000) L.shift(); let i = L.length - 1; while (i > 0 && L[i].ms > T) i--; const a = L[i], b = L[i + 1]; let pos, q, vel = a.vel, c = a, sigue = false;
      if (!b || T <= a.ms) {                                                      // no ha llegado lo siguiente: sigue como iba un momento y luego se queda
        const s = rapido(a) ? lim(T - a.ms, 0, ADELANTA) / 1000 : 0, y = L[i - 1], fr = y && s ? escala(y, a) : 1; pos = a.pos.map((v, k) => v + a.vel[k] * fr * s); q = s && y && a.ms - y.ms < 400 ? gira(y.q, a.q, 1 + Math.min(s * 1000, 120) / (a.ms - y.ms)) : a.q; sigue = s > 0;
      } else {
        const h = (b.ms - a.ms) / 1000, u = lim((T - a.ms) / (b.ms - a.ms), 0, 1), d = Math.hypot(...b.pos.map((v, k) => v - a.pos[k])), V = Math.max(Math.hypot(...a.vel), Math.hypot(...b.vel));
        if (d > 6 + 3 * V * h) { c = u < 1 ? a : b; pos = c.pos; q = c.q; }                                              // volvió a empezar: salta, no cruza el campo
        else { const f = rapido(a) && rapido(b) && h < 1 ? escala(a, b) : null, u2 = u * u, u3 = u2 * u; pos = f === null ? a.pos.map((v, k) => v + (b.pos[k] - v) * u) : a.pos.map((v, k) => (2 * u3 - 3 * u2 + 1) * v + (u3 - 2 * u2 + u) * h * f * a.vel[k] + (3 * u2 - 2 * u3) * b.pos[k] + (u3 - u2) * h * f * b.vel[k]); q = gira(a.q, b.q, u); }
        vel = a.vel.map((v, k) => v + (b.vel[k] - v) * u); if (u > 0.5) c = b; c = { ...c, mandos: Object.fromEntries(Object.keys(a.mandos).map((k) => [k, a.mandos[k] + (b.mandos[k] - a.mandos[k]) * u])), gas: a.gas + (b.gas - a.gas) * u };
      }
      // al volver a haber noticias tras ir a ciegas, lo que falló se borra en un instante, no de golpe
      if (fuera && !sigue && ult) { const e = ult.pos.map((v, k) => v + ult.vel[k] * dt / 1000 - pos[k]); cor = Math.hypot(...e) < 15 ? { t, e, q: por(ult.q, [q[0], -q[1], -q[2], -q[3]]) } : null; } fuera = sigue;
      if (cor) { const k = Math.exp(-(t - cor.t) / 90); if (k < 0.01) cor = null; else { pos = pos.map((v, j) => v + cor.e[j] * k); q = por(gira([1, 0, 0, 0], cor.q, k), q); } }
      return (ult = { pos, q, vel, mandos: c.mandos, gas: c.gas, banderas: c.banderas, seq: c.seq, golpes: c.golpes || 0, viejo: t - visto > VIEJO });
    },
    get retraso() { return retraso; }, get des() { return des; },
  };
}
/* lo que avanzó de verdad frente a lo que dice la velocidad (a cámara lenta avanza menos) */
function escala(a, b) { const h = (b.ms - a.ms) / 1000, d = Math.hypot(...b.pos.map((v, k) => v - a.pos[k])), v = h * Math.hypot(...a.vel.map((x, k) => (x + b.vel[k]) / 2)); return v < 0.02 ? 1 : lim(d / v, 0, 1.15); }

// ------------------------------------------------------------------ la conexión
/* alCambiar(r, {t: 'estado'|'dentro'|'entra'|'sale'|'avion'|'nombre', id, nombre, avion, otraVez}, y lo del combate tal como llega) · combate: cómo se quiere la sala al crearla (sin ponerlo, sin combate) · alLlegar([estados]) · _ = lo que ponen las pruebas */
export function red({ sala = null, nombre = '', avion = null, alCambiar, alLlegar, combate = null, _ = {} } = {}) {
  const WS = _.WebSocket || globalThis.WebSocket, reloj = _.reloj || (() => performance.now()), pon = _.pon || ((f, ms) => setTimeout(f, ms)), quita = _.quita || ((n) => clearTimeout(n)), doc = _.doc || globalThis.document || null, ven = _.win || globalThis.window || null, al = _.azar || Math.random;
  const url = _.url || `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/fly`, pistas = new Map(); let ws = null, vueltas = 0, estuvo = false, llena = 0, seq = 0, tE = -Infinity, tT = -Infinity, bE = -1, ultimo = null, avisoT = null, vuelveT = null, latT = null, avT = null, avE = -Infinity, dentroT = 0, acabado = false, atascado = 0, dicho = [];
  // al volver tras un corte, con la misma llave se recupera el sitio en vez de aparecer dos veces. Sólo en memoria: una pestaña duplicada es otra persona
  const llave = _.llave || [...crypto.getRandomValues(new Uint8Array(24))].map((x) => 'abcdefghijklmnopqrstuvwxyz234567'[x & 31]).join('');
  const oculta = () => !!(doc && doc.hidden), di = (q) => { if (alCambiar) try { alCambiar(r, q); } catch (e) { console.error(e); } }, pasa = (e, motivo = '') => { if (r.estado === e && r.motivo === motivo) return; r.estado = e; r.motivo = motivo; di({ t: 'estado' }); };
  const r = {
    estado: 'conectando', motivo: '', sala: limpiaSala(sala), yo: null, otros: new Map(), combate: null, get seq() { return (seq - 1) & 65535; },
    /* desde el bucle de vuelo, cada cuadro: aquí se decide cuándo sale de verdad → false | true | 2 = salió con un disparo (tiro: quiere disparar).
       ahora = la hora del cuadro (requestAnimationFrame), que es la de esa posición: con la de enviar, un teléfono que va justo haría temblar su avión en las otras pantallas */
    envia(E, mandos, banderas = 0, ahora, tiro = false) {
      if (acabado || !E) return false; ultimo = [E, mandos, banderas]; if (r.estado !== 'dentro' || oculta()) return false; const t = reloj(), cada = (banderas & 1) && !(banderas & 8) ? CADA : LENTO;
      if (banderas === bE && t - tE < cada - 4) return false; if (banderas !== bE && t - tE < 34) return false; const era = tE, sale = tiro && t - tT >= TIRO_CADA; if (!manda(t, banderas, sale ? BANDERAS.tiro : 0, Math.abs(ahora - t) < 1000 ? ahora : t)) return false; if (cada === CADA && t - era < 2 * CADA) tE = era + CADA; if (sale) tT = t; return sale ? 2 : true;      // (a 60 cuadros por segundo salen 15, no 12)
    },
    cambiaAvion(d) { avion = d; if (r.estado === 'dentro') mandaAvion(); },
    /* mi disparo del estado s le dio a id, que yo veía en su estado o · encender o apagar el combate (sólo quien manda) */
    dio(id, s, o) { if (r.estado === 'dentro') texto({ t: 'dio', id, s, o }); }, cambiaCombate(on) { if (r.estado === 'dentro') texto({ t: 'combate', on: !!on }); },
    cambiaNombre(s) { nombre = limpiaNombre(s); if (r.estado === 'dentro') texto({ t: 'nombre', nombre }); },
    muestra(ahora) { const t0 = reloj(), t = Math.abs(ahora - t0) < 1000 ? ahora : t0, L = []; for (const [id, p] of pistas) { const e = p.en(t); if (e) L.push({ id, ...e }); } return L; },
    /* ahora mismo, sin esperar al turno (un botón «Reintentar») */
    reintenta() { if (acabado || r.estado === 'dentro' || ws) return; quita(vuelveT); if (!intenta()) pasa('conectando'); conecta(); },
    cierra() { if (acabado) return; acabado = true; for (const n of [vuelveT, latT, avT, avisoT]) quita(n); if (doc && doc.removeEventListener) doc.removeEventListener('visibilitychange', ve); if (ven && ven.removeEventListener) ven.removeEventListener('online', hayRed); suelta(1000); pistas.clear(); r.otros.clear(); r.yo = null; pasa('fuera'); },
  };
  const intenta = () => r.estado === 'reconectando' || r.estado === 'conectando', texto = (o) => { if (ws && ws.readyState === 1) ws.send(JSON.stringify(o)); };
  function manda(t, b, mas = 0, hora = t) {
    if (!ws || ws.readyState !== 1 || !ultimo) return false; if (ws.bufferedAmount > COLA) { atascado ||= t; if (t - atascado > 15000) cae(); return false; } atascado = 0;      // la red no da abasto: no se hace cola, se manda el siguiente
    const m = codifica(ultimo[0], ultimo[1], b | mas, seq, hora); if (!m) return false; seq = (seq + 1) & 65535; ws.send(m); tE = t; bE = b; return true;
  }
  function mandaAvion() { quita(avT); avT = null; const t = reloj(), falta = AVION_CADA - (t - avE); if (falta > 0) { avT = pon(mandaAvion, falta); return; } if (r.estado !== 'dentro') return; avE = t; texto({ t: 'avion', avion }); }
  /* escondida: el navegador ya no pinta cuadros, así que nadie llama a envia(); un aviso de «en pausa» al irse y un latido cada 20 s (y a la vista, si el simulador está cargando y no manda nada) */
  function late() { quita(latT); latT = null; if (acabado) return; const t = reloj(); if (r.estado === 'dentro' && t - Math.max(tE, dentroT) >= LATIDO - 50) { if (ultimo) manda(t, ultimo[2] | (oculta() ? 8 : 0)); else { texto({ t: 'latido' }); tE = t; } } latT = pon(late, lim(LATIDO - (t - Math.max(tE, dentroT)), 1000, LATIDO)); }
  function ve() { if (acabado) return; if (oculta()) { if (r.estado === 'dentro') manda(reloj(), (ultimo ? ultimo[2] : 0) | 8); late(); } else if (!ws && intenta()) { quita(vuelveT); conecta(); } }
  const hayRed = () => { if (!acabado && !ws && intenta()) { quita(vuelveT); conecta(); } };
  function suelta(cod) { const w = ws; ws = null; if (w) { w.onopen = w.onmessage = w.onerror = w.onclose = null; try { cod ? w.close(cod) : w.close(); } catch { /* ya estaba */ } } }
  function cae() { quita(avisoT); suelta(); if (acabado) return; r.yo = null; if (estuvo && reloj() - dentroT > 10000) vueltas = 0; dentroT = Infinity; pasa('reconectando', 'red'); vuelve(); }
  function vuelve(minimo = 0) { quita(vuelveT); const e = Math.max(minimo, ESPERA[Math.min(vueltas, ESPERA.length - 1)]) * (0.75 + 0.5 * al()); vueltas++; vuelveT = pon(() => { if (oculta()) { vuelveT = null; return; } conecta(); }, e); }      // con la pestaña escondida no se insiste: al volver a mirarla, enseguida
  function noEntra(por) {
    quita(avisoT); suelta(); if (acabado) return; const e = por === 'llena' ? 'llena' : por === 'limite' ? 'limite' : 'fuera';
    if (estuvo && e !== 'fuera' && llena++ < 6) { pasa('reconectando', 'red'); vuelve(4000); return; }      // puede que el servidor aún tenga puesta mi conexión de antes
    r.otros.clear(); pistas.clear(); pasa(e, e === 'fuera' ? por : '');
  }
  function gente(o) { return { id: o.id, nombre: limpiaNombre(o.nombre), avion: o.avion && typeof o.avion === 'object' ? o.avion : null }; }
  function lee(o) {
    if (o.t === 'dentro') {
      quita(avisoT); const otraVez = estuvo; r.sala = limpiaSala(o.sala) || r.sala; r.yo = o.yo; r.combate = null; r.otros.clear(); pistas.clear(); for (const x of Array.isArray(o.otros) ? o.otros : []) if (Number.isInteger(x.id)) r.otros.set(x.id, gente(x));
      estuvo = true; llena = 0; dentroT = reloj(); avE = dentroT; tE = -Infinity; bE = -1; atascado = 0; r.estado = 'dentro'; r.motivo = ''; if (dicho[0] !== nombre) texto({ t: 'nombre', nombre }); if (dicho[1] !== avion) mandaAvion(); di({ t: 'dentro', otraVez }); late(); return;
    }
    if (o.t === 'no') { noEntra(o.por); return; }
    if (r.estado === 'dentro' && ['combate', 'toque', 'derribo', 'vida'].includes(o.t)) {      // (quien lleva la cuenta es el servidor)
      if (o.t === 'combate') { r.combate = { on: !!o.on, manda: o.manda, p: o.p || {} }; combate = r.combate.on; } else if (!r.combate) return; else if (o.t === 'derribo') Object.assign(r.combate.p, o.p); else { const p = r.combate.p[o.t === 'vida' ? r.yo : o.a]; if (p) p[0] = o.vida; } di(o); return;
    }
    if (r.estado !== 'dentro' || !Number.isInteger(o.id) || o.id === r.yo) return;
    if (o.t === 'entra') { const g = gente(o); r.otros.set(o.id, g); pistas.delete(o.id); di({ t: 'entra', ...g }); }
    else if (o.t === 'sale') { const g = r.otros.get(o.id); r.otros.delete(o.id); pistas.delete(o.id); if (g) di({ t: 'sale', ...g }); }
    else if (o.t === 'avion' || o.t === 'nombre') { const g = r.otros.get(o.id); if (!g) return; const n = gente({ ...g, ...o }); g.avion = n.avion; g.nombre = n.nombre; di({ t: o.t, ...g }); }
  }
  function conecta() {
    if (acabado || ws) return; let w; try { w = ws = new WS(url); } catch (e) { ws = null; pasa('reconectando', 'red'); vuelve(); return; } w.binaryType = 'arraybuffer';
    avisoT = pon(() => { if (ws === w && r.estado !== 'dentro') cae(); }, 12000);                                  // ni entra ni dice que no
    w.onopen = () => { if (ws !== w) return; dicho = [nombre, avion]; w.send(JSON.stringify({ t: 'hola', v: 1, sala: r.sala, llave, ...(combate == null ? {} : { tiros: 1, combate }), nombre, avion })); };
    w.onmessage = ({ data }) => {
      if (ws !== w) return; if (typeof data === 'string') { let o = null; try { o = JSON.parse(data); } catch { return; } if (o && typeof o === 'object') lee(o); return; }
      if (r.estado !== 'dentro') return; const t = reloj(), L = abrePaquete(data).filter((e) => e.id !== r.yo && r.otros.has(e.id) && e.pos.every((v) => Math.abs(v) <= 5000)); for (const e of L) { let p = pistas.get(e.id); if (!p) pistas.set(e.id, p = pista()); p.llega(e, t); } if (L.length && alLlegar) alLlegar(L); if (oculta() && t - tE >= LATIDO) late();      // (escondida, el navegador frena los relojes; los mensajes, no)
    };
    w.onerror = () => {}; w.onclose = (e) => { if (ws !== w) return; if (e && e.code === 4001) { estuvo = false; noEntra('otra'); } else cae(); };      // 4001: otra conexión con mi llave ocupa mi sitio
  }
  nombre = limpiaNombre(nombre); if (doc && doc.addEventListener) doc.addEventListener('visibilitychange', ve); if (ven && ven.addEventListener) ven.addEventListener('online', hayRed); conecta(); return r;
}
