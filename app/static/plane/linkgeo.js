// Taller de aviones RC — servos y varillas: matemática pura, la MISMA que mech3d/radio_links.py (docs/avion/specs/interfaz_radio.md §3–4).
// Mecanismo real de 4 barras en 3D: brazo del servo + varilla de largo fijo + cuerno en el mando, con la bisagra en su eje verdadero.
// Sin DOM ni three.js (se prueba con node: docs/avion/tests/test_linkgeo.mjs).
// Marco: X hacia la cola, +Y a la derecha, Z arriba, mm y grados. δ > 0 = borde de fuga arriba (o a la derecha en las derivas).

export const SERVO_MAX = 60;            // giro máximo útil del servo a cada lado
export const MU_MIN = 0.26;             // seno mínimo varilla–brazo o varilla–cuerno (≈ 15°): por debajo se traba
export const MIX_CAP = 1.4;             // mandos mezclados: tope = 1,4 × el mayor recorrido
const RAD = Math.PI / 180;

// ------------------------------------------------------------------ vectores
export const add = (a, b, k = 1) => [a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = (a) => Math.hypot(a[0], a[1], a[2]);
export const unit = (a) => { const l = Math.max(len(a), 1e-12); return [a[0] / l, a[1] / l, a[2] / l]; };
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// gira el punto p los grados deg alrededor de la recta (c, e) (e unitario, mano derecha)
export function rotAbout(p, c, e, deg) {
  const a = deg * RAD, v = sub(p, c), ca = Math.cos(a), sa = Math.sin(a), x = cross(e, v), k = dot(e, v) * (1 - ca);
  return [c[0] + v[0] * ca + x[0] * sa + e[0] * k, c[1] + v[1] * ca + x[1] * sa + e[1] * k, c[2] + v[2] * ca + x[2] * sa + e[2] * k];
}
// el mismo giro como posición + cuaternión, para mover una malla sin tocar su geometría: p' = q·p + t
export function hingePose(c, e, deg) {
  const h = deg * RAD / 2, s = Math.sin(h), q = [e[0] * s, e[1] * s, e[2] * s, Math.cos(h)];
  return { q, t: rotAbout([0, 0, 0], c, e, deg) };
}

// ------------------------------------------------------------------ mecanismo
// circunferencia que recorre P0 al girar alrededor de (C0, e)
export function circle(C0, e, P0) {
  e = unit(e);
  const c = add(C0, e, dot(sub(P0, C0), e)), d = sub(P0, c), r = len(d), u = r > 1e-12 ? [d[0] / r, d[1] / r, d[2] / r] : [0, 0, 0];
  return { c, u, v: cross(e, u), r, axis: e };
}
export function onCircle(k, deg) {
  const a = deg * RAD, ca = k.r * Math.cos(a), sa = k.r * Math.sin(a), { c, u, v } = k;
  return [c[0] + ca * u[0] + sa * v[0], c[1] + ca * u[1] + sa * v[1], c[2] + ca * u[2] + sa * v[2]];
}
// ángulo (grados) para que |P(a) − Q| = ln en la rama sg, o null si la varilla no llega (trabado)
export function solve(k, Q, ln, sg) {
  const D = sub(k.c, Q), p = 2 * k.r * dot(k.u, D), q = 2 * k.r * dot(k.v, D), w = ln * ln - k.r * k.r - dot(D, D), m = Math.hypot(p, q);
  if (m < 1e-12 || Math.abs(w) > m * (1 + 1e-12)) return null;
  const a = Math.atan2(q, p) + sg * Math.acos(clamp(w / m, -1, 1));
  return Math.atan2(Math.sin(a), Math.cos(a)) / RAD;
}
export const branch = (k, Q) => (dot(k.v, sub(k.c, Q)) > 0 ? -1 : 1);
// seno entre la varilla y el radio en el ángulo deg, con signo: 0 = punto muerto
export function mu(k, deg, Q) {
  const a = deg * RAD, P = onCircle(k, deg), s = -Math.sin(a), c = Math.cos(a), d = sub(P, Q);
  return ((s * k.u[0] + c * k.v[0]) * d[0] + (s * k.u[1] + c * k.v[1]) * d[1] + (s * k.u[2] + c * k.v[2]) * d[2]) / Math.max(len(d), 1e-12);
}

export class Link {
  // O, s = centro y eje del brazo; A0 = agujero del brazo; C0, e = bisagra; H0 = agujero del cuerno (todo en neutro)
  constructor(O, s, A0, C0, e, H0) {
    this.arm = circle(O, s, A0); this.horn = circle(C0, e, H0); this.A0 = A0; this.H0 = H0;
    this.len = len(sub(H0, A0));
    this.sd = branch(this.horn, A0); this.st = branch(this.arm, H0);
    this.m0a = mu(this.arm, 0, H0); this.m0h = mu(this.horn, 0, A0);
    this.gain0 = Math.abs(this.m0h) > 1e-9 && this.horn.r > 1e-9 ? -this.arm.r * this.m0a / (this.horn.r * this.m0h) : 0;
    this._limits();
  }
  static from(g) { return new Link(g.arm.c, g.arm.axis, g.A0, g.horn.c, g.horn.axis, g.H0); }
  A(th) { return onCircle(this.arm, th); }
  H(de) { return onCircle(this.horn, de); }
  delta(th) { return solve(this.horn, this.A(th), this.len, this.sd); }
  theta(de) { return solve(this.arm, this.H(de), this.len, this.st); }
  ok(th) {
    const de = this.delta(th);
    if (de == null) return false;
    const a = mu(this.arm, th, this.H(de)), h = mu(this.horn, de, this.A(th));
    return a * this.m0a > 0 && h * this.m0h > 0 && Math.abs(a) >= MU_MIN && Math.abs(h) >= MU_MIN;
  }
  _limits() {
    const lim = [], ok0 = this.ok(0);
    for (const sg of [-1, 1]) {
      let lo = 0, hi = null;
      if (ok0) for (let k = 1; k <= 180; k++) { if (!this.ok(sg * k * 0.5)) { hi = k * 0.5; break; } lo = k * 0.5; }
      if (hi != null && lo < hi && ok0) for (let i = 0; i < 20; i++) { const m = 0.5 * (lo + hi); if (this.ok(sg * m)) lo = m; else hi = m; }
      lim.push(sg * lo);
    }
    this.th_lim = lim;
    const d = lim.map((t) => this.delta(clamp(t, -SERVO_MAX, SERVO_MAX)) || 0);
    this.de_lim = [Math.min(...d), Math.max(...d)];
  }
}

// ------------------------------------------------------------------ de la palanca al movimiento
export const expo = (s, e) => s * (1 - e) + e * s * s * s;
// las palancas tal como salen de la mano → lo que manda la emisora (expo sólo en alerón, elevador y timón)
export const shaped = (st, radio) => { const e = (radio && radio.expo) || {}, o = { ...st }; for (const k of ['ail', 'ele', 'rud']) if (o[k]) o[k] = expo(o[k], +e[k] || 0); return o; };
const diffOf = (t, diff) => (t < 0 ? t * (1 - diff) : t);
export function demand(mix, diff, rng, st) {
  let v = 0;
  for (const k in mix) { const x = mix[k] * (+st[k] || 0); v += k === 'ail' ? diffOf(x, diff) : x; }
  return Math.min(Math.max(v, rng[0]), rng[1]);
}
export function servoAngle(l, cmd, rng, reverse) {
  const t = cmd >= 0 ? (rng[1] > 1e-9 ? l.th_up * (cmd / rng[1]) : 0) : (rng[0] < -1e-9 ? l.th_dn * (cmd / rng[0]) : 0);
  return (l.dir > 0) !== !!reverse ? t : -t;
}
/* Prepara la respuesta de /api/plane/radio/check para simular muchas veces por segundo.
   simulate(st) → {controls: {id: δ}, servos: {id: θ}, rods: {idEnlace: [A, H]}, bound: [idEnlace]} (los objetos se reutilizan) */
export function createSim(res) {
  const ctl = new Map(res.controls.map((c) => [c.id, c])), diff = +((res.radio || {}).diff) || 0, links = new Map();
  for (const l of res.links) if (l.ok && l.geo && ctl.has(l.control)) links.set(l.id, { l, L: Link.from(l.geo), c: ctl.get(l.control) });
  const jobs = res.servos.map((s) => ({ s, ls: (s.links || []).map((id) => links.get(id)).filter(Boolean) })).filter((j) => j.ls.length);
  const driven = new Set(jobs.flatMap((j) => j.ls.map((q) => q.c.id)));
  const out = { controls: {}, servos: {}, rods: {}, bound: [] };
  function simulate(st) {
    out.bound.length = 0;
    for (const c of res.controls) out.controls[c.id] = 0;
    for (const { s, ls } of jobs) {
      ls.forEach(({ l, L, c }, i) => {
        if (i === 0) {
          const t = servoAngle(l, demand(c.mix, diff, c.range, st), c.range, s.reverse), lim = l.geo.th_lim || L.th_lim;
          const t2 = Math.min(Math.max(t, Math.max(lim[0], -SERVO_MAX)), Math.min(lim[1], SERVO_MAX));
          if (Math.abs(t2 - t) > 1e-6) out.bound.push(l.id);
          out.servos[s.id] = t2;
        }
        let de = L.delta(out.servos[s.id]);
        if (de == null) { out.bound.push(l.id); de = 0; }
        out.controls[c.id] = de;
        out.rods[l.id] = [L.A(out.servos[s.id]), L.H(de)];
      });
    }
    for (const c of res.controls) if (c.follows && driven.has(c.follows.id)) out.controls[c.id] = out.controls[c.follows.id] * c.follows.ratio;
    return out;
  }
  // mandos que hoy no mueve ningún servo (la página los enseña moverse «como quedarían», y lo dice)
  const orphans = res.controls.filter((c) => !driven.has(c.id) && !(c.follows && driven.has(c.follows.id))).map((c) => c.id);
  const wanted = (st) => Object.fromEntries(res.controls.map((c) => [c.id, demand(c.mix, diff, c.range, st)]));
  return { simulate, wanted, orphans, driven, links, res };
}

// ------------------------------------------------------------------ qué hace el avión
/* Momentos de giro de verdad, a partir de lo que se mueve cada mando (no de lo que se pidió): cada superficie empuja en contra de su
   borde de fuga, con su área y su brazo hasta el centro de gravedad. → {roll + = a la derecha, pitch + = morro arriba, yaw + = morro a la
   derecha} en −1…1 (1 ≈ mandos a tope), y flap / spoiler 0…1. Es para saber el SENTIDO, no cuánto gira. */
const ROLLS = new Set(['aileron', 'flaperon', 'elevon']), PITCHES = new Set(['elevator', 'elevon', 'ruddervator']), YAWS = new Set(['rudder', 'ruddervator']);
export function effect(controls, ang, cg) {
  const S = { roll: 0, pitch: 0, yaw: 0 }, M = { roll: 1e-9, pitch: 1e-9, yaw: 1e-9 };
  let flap = 0, nf = 0, sp = 0, ns = 0;
  for (const c of controls) {
    const de = +ang[c.id] || 0, a = c.hinge.a, n = unit(cross(c.hinge.e, sub(c.te, a))),        // hacia dónde va el borde de fuga con δ > 0
       b = c.hinge.b, k = c.area_mm2 || 1;
    const r = [(a[0] + b[0]) / 2 - cg[0], (a[1] + b[1]) / 2 - cg[1], (a[2] + b[2]) / 2 - cg[2]], m = cross(r, n);   // fuerza = −n·k·δ
    const top = Math.max(Math.abs(c.range[0]), Math.abs(c.range[1]), 1);
    const put = (key, v) => { S[key] += v * k * de; M[key] += Math.abs(v) * k * top; };
    if (ROLLS.has(c.type) && !(c.type === 'aileron' && c.side === 'C')) put('roll', m[0]);
    if (PITCHES.has(c.type)) put('pitch', -m[1]);
    if (YAWS.has(c.type)) put('yaw', m[2]);
    if (c.type === 'flap' || c.type === 'flaperon' || (c.mix && c.mix.flap)) { flap += -de / Math.max(1, Math.abs((c.mix || {}).flap || top)); nf++; }
    if (c.type === 'spoiler') { sp += de / top; ns++; }
  }
  return { roll: clamp(S.roll / M.roll, -1, 1), pitch: clamp(S.pitch / M.pitch, -1, 1), yaw: clamp(S.yaw / M.yaw, -1, 1), flap: nf ? clamp(flap / nf, -1, 1) : 0, spoiler: ns ? clamp(sp / ns, 0, 1) : 0 };
}
const PLURAL = { aileron: 'alerones', flaperon: 'flaperones', elevon: 'elevones', flap: 'flaps', spoiler: 'spoilers', rudder: 'timones de dirección' };
const lower = (s) => s.charAt(0).toLowerCase() + s.slice(1);
const dirOf = (c, de) => (c.type === 'rudder' ? (de > 0 ? 'a la derecha' : 'a la izquierda') : de > 0 ? 'arriba' : 'abajo');
/* Frase sencilla: {what: 'alerón derecho arriba, izquierdo abajo', does: 'gira a la derecha', wrong: [mandos al revés]} */
export function sentence(controls, ang, eff, st, min = 1) {
  const moving = controls.filter((c) => Math.abs(ang[c.id] || 0) >= min), done = new Set(), what = [];
  // varios iguales a la vez (biplanos, flaps, dos derivas): en plural y una sola vez
  for (const t in PLURAL) {
    const L = moving.filter((c) => c.type === t); if (L.length < 2) continue;
    const by = (s) => new Set(L.filter((c) => c.side === s).map((c) => dirOf(c, ang[c.id]))), R = by('R'), I = by('L'), all = new Set([...R, ...I]);
    if (all.size === 1) what.push(`${PLURAL[t]} ${[...all][0]}`);
    else if (L.length > 2 && R.size === 1 && I.size === 1) what.push(`${PLURAL[t]} derechos ${[...R][0]}, izquierdos ${[...I][0]}`);
    else continue;
    L.forEach((c) => done.add(c.id));
  }
  for (const c of moving) {
    if (done.has(c.id)) continue;
    const o = c.side === 'C' ? null : moving.find((q) => q !== c && q.surface === c.surface && q.cid === c.cid), d = dirOf(c, ang[c.id]);
    done.add(c.id);
    if (!o) { what.push(`${lower(c.name)} ${d}`); continue; }
    done.add(o.id);
    const d2 = dirOf(o, ang[o.id]), nm = lower(c.name), base = nm.replace(/ (derecho|izquierdo)(?= |$)/, '');
    if (d === d2) what.push(`${base} ${d}`);
    else { const [R, L] = c.side === 'R' ? [c, o] : [o, c]; what.push(`${lower(R.name)} ${dirOf(R, ang[R.id])}, izquierdo ${dirOf(L, ang[L.id])}`); }
  }
  const does = [], w = 0.06;
  if (Math.abs(eff.roll) > w) does.push(`se inclina y gira a la ${eff.roll > 0 ? 'derecha' : 'izquierda'}`);
  if (Math.abs(eff.pitch) > w) does.push(eff.pitch > 0 ? 'sube el morro' : 'baja el morro');
  if (Math.abs(eff.yaw) > w) does.push(`apunta el morro a la ${eff.yaw > 0 ? 'derecha' : 'izquierda'}`);
  if (eff.flap > 0.08) does.push('vuela más lento y con más sustentación');
  if (eff.spoiler > 0.08) does.push('pierde altura sin acelerarse');
  // ¿al revés de lo que pide la palanca?
  const wrong = [];
  const cmp = (s, e, t) => { if (Math.abs(+s || 0) > 0.15 && Math.abs(e) > w && Math.sign(s) !== Math.sign(e)) wrong.push(t); };
  cmp(st.ail, eff.roll, 'los alerones'); cmp(st.ele, eff.pitch, 'el elevador'); cmp(st.rud, eff.yaw, 'el timón');
  return { what: what.join('; '), does, wrong };
}

// ------------------------------------------------------------------ a qué mando pertenece cada trozo de malla
/* Placas de foamboard y vista previa: un triángulo es del mando cuya bisagra tiene delante (dentro de su largo y de su cuerda).
   Devuelve una función (x, y, z) → índice del mando, o −1. keep(c) = mandos candidatos. */
export function classifier(controls, keep = null) {
  const Q = controls.map((c, i) => {
    const { a, b } = c.hinge, L = len(sub(b, a)), s = unit(sub(b, a)), n = unit(c.n), t0 = sub(c.te, a), t = unit(add(t0, s, -dot(t0, s)));   // s a lo largo de la bisagra, t hacia el borde de fuga
    return { i, a, L, s, n, t, ch: Math.max(c.chord, 1), ok: !keep || !!keep(c) };
  }).filter((q) => q.ok);
  return (x, y, z) => {
    let best = -1, bd = Infinity;
    for (const q of Q) {
      const dx = x - q.a[0], dy = y - q.a[1], dz = z - q.a[2];
      const u = dx * q.s[0] + dy * q.s[1] + dz * q.s[2], w = dx * q.t[0] + dy * q.t[1] + dz * q.t[2], h = Math.abs(dx * q.n[0] + dy * q.n[1] + dz * q.n[2]);
      // distancia fuera de la caja (largo × 1,6 cuerdas × grosor)
      const o = Math.max(0, -u, u - q.L) + Math.max(0, -w, w - 1.6 * q.ch) + Math.max(0, h - 0.35 * q.ch - 6) * 2;
      if (o < bd) { bd = o; best = q.i; }
    }
    return bd < 60 ? best : -1;
  };
}
/* Una malla con uno o varios mandos → a cuál va cada triángulo. Cada trozo suelto (triángulos que comparten puntos) va ENTERO a un mando: el
   que gana por superficie, para no romper una placa que asoma más allá de su bisagra. pos = [x, y, z…], index = null o índices. */
export function splitByControl(pos, index, cls) {
  const n = (index ? index.length : pos.length / 3) / 3, at = (k) => (index ? index[k] : k), ids = new Map(), par = [];
  const key = (v) => `${Math.round(pos[3 * v] * 10)},${Math.round(pos[3 * v + 1] * 10)},${Math.round(pos[3 * v + 2] * 10)}`;
  const id = (v) => { const k = key(v); let i = ids.get(k); if (i == null) { i = par.length; par.push(i); ids.set(k, i); } return i; };
  const root = (i) => { while (par[i] !== i) { par[i] = par[par[i]]; i = par[i]; } return i; };
  const T = new Int32Array(n);
  for (let t = 0; t < n; t++) { const a = root(id(at(3 * t))), b = root(id(at(3 * t + 1))); par[b] = a; par[root(id(at(3 * t + 2)))] = a; T[t] = a; }
  const votes = new Map();
  for (let t = 0; t < n; t++) {
    const [a, b, c] = [0, 1, 2].map((k) => { const v = at(3 * t + k) * 3; return [pos[v], pos[v + 1], pos[v + 2]]; }), r = root(T[t]);
    const i = cls((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3), w = len(cross(sub(b, a), sub(c, a))) + 1e-9;
    if (!votes.has(r)) votes.set(r, new Map()); const m = votes.get(r); m.set(i, (m.get(i) || 0) + w);
  }
  const win = new Map(); for (const [r, m] of votes) { let best = -1, bw = -1; for (const [i, w] of m) if (w > bw) { bw = w; best = i; } win.set(r, best); }
  return { who: Array.from(T, (r) => win.get(root(r))), of: (x, y, z) => { const i = ids.get(`${Math.round(x * 10)},${Math.round(y * 10)},${Math.round(z * 10)}`); return i == null ? cls(x, y, z) : win.get(root(i)); } };
}
// alargador: camino del servo al receptor siguiendo la estructura (a lo ancho, luego a lo largo), con holgura
export function cableRun(p, rx, slack = 40) { return Math.abs(p[1] - rx[1]) + Math.abs(p[0] - rx[0]) + Math.abs(p[2] - rx[2]) + slack; }
export function extensionFor(need, have) { if (need <= have) return 0; const m = need - have; return [100, 150, 200, 300, 400, 500, 600, 800, 1000, 1200, 1500, 2000].find((v) => v >= m) || Math.ceil(m / 500) * 500; }
