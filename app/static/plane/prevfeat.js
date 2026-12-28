// Taller de aviones RC — refuerzos aproximados para la vista: costillas, largueros, juntas, huecos, bisagras y varillas de carbono.
// Sin DOM ni three.js (se prueba con node). Son ayudas visuales: están donde van de verdad, pero sin la precisión del servidor.
// Se usan en la vista previa y con las piezas reales mientras el servidor no mande sus propias «features».
import { twinY, half as medio, twinId } from './twin.js?v=1';
import { surf, chordAt, surfPoint, sectionRes, cutsOf, isOn, fuseDims, fusePoint, ctrlParams, ctrlList, clamp, isWingKind, isV3, surfNames, twinFins, SURF_KINDS, instancesOf, tailLink, toWorld, secFrame, xleAt, ribStations as geomRibStations } from './geom.js?v=3';
import { zAt, cosineXs } from './airfoil.js?v=2';
import { sparTubes } from './fwgeom.js?v=2';
import { servoFeatures, latticeRibs, slab, sparGeo } from './surfprev.js?v=2';     // anexo 3: huecos de servo, celosía, pletinas y vigas
import { sparKindOf } from './controls.js?v=1';
import { front, front0, hingeRods, isStraight, sparLine as straightLine } from './mandos.js?v=1';
import { bodyFeatures, bodyJoints, bodyExtras } from './bodygeo.js?v=1';               // fuselajes nuevos, tren, góndolas… (v3)

const SURF = SURF_KINDS;
const CTRL_GROUPS = new Set(['aileron', 'elevator', 'rudder', 'elevon', 'flap', 'flaperon', 'spoiler']);

// ------------------------------------------------------------------ utilidades
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const lerp3 = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len3 = (a) => Math.hypot(a[0], a[1], a[2]);
const unit = (a) => { const l = len3(a); return l > 1e-9 ? [a[0] / l, a[1] / l, a[2] / l] : null; };

class Buf {
  constructor() { this.v = []; this.i = []; }
  get n() { return this.v.length / 3; }
  grid(rows) {
    const base = this.n, R = rows.length, C = rows[0].length;
    if (R < 2 || C < 2) return;
    for (const r of rows) for (const p of r) this.v.push(p[0], p[1], p[2]);
    for (let r = 0; r < R - 1; r++) for (let c = 0; c < C - 1; c++) {
      const a = base + r * C + c, b = a + 1, e = a + C, f = e + 1;
      this.i.push(a, e, b, b, e, f);
    }
  }
  fan(center, ring) {
    const base = this.n;
    this.v.push(center[0], center[1], center[2]);
    for (const p of ring) this.v.push(p[0], p[1], p[2]);
    for (let k = 0; k < ring.length - 1; k++) this.i.push(base, base + 1 + k, base + 2 + k);
  }
  get empty() { return !this.i.length; }
  mesh() { return { v: this.v, i: this.i }; }
}

// cilindro cerrado de p0 a p1
function tube(buf, p0, p1, r, n = 18) {
  const a = unit(sub(p1, p0));
  if (!a || !(r > 0)) return;
  const h = Math.abs(a[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
  const u = unit(cross(a, h)), w = cross(a, u);
  const ring = (p) => Array.from({ length: n + 1 }, (_, k) => {
    const q = 2 * Math.PI * k / n, c = Math.cos(q) * r, s = Math.sin(q) * r;
    return [p[0] + u[0] * c + w[0] * s, p[1] + u[1] * c + w[1] * s, p[2] + u[2] * c + w[2] * s];
  });
  const r0 = ring(p0), r1 = ring(p1);
  buf.grid([r0, r1]); buf.fan(p0, r0); buf.fan(p1, r1);
}

// datos de una superficie (ala, cola horizontal o deriva) que usan todas las ayudas
function surfCtx(d, kind, getAf) {
  const S = surf(d, kind), s = d[kind] || {}, P = d.print || {}, st = s.structure || {};
  const ctrls = ctrlList(d, kind, getAf), ctrl = ctrls.find((c) => c.te) || null;   // (todos los mandos del borde de fuga: wing.controls)
  const tes = ctrls.filter((c) => c.te).map((c) => ({ h: c.hinge, g: 2 * front(c, (c.sa + c.sb) / 2 / S.L), lo: c.sa - c.gap / 2, hi: c.sb >= S.L - 0.5 ? S.L + 1 : c.sb + c.gap / 2 }));
  return {
    d, kind, S, s, P, ctrl, ctrls, L: S.L, getAf, mode: st.mode,
    shell: st.mode === 'shell' || st.mode === 'geodesic', wall: +st.wall || 1.2, rt: Math.max(0.6, +st.rib_t || 1.2), spacing: Math.max(5, +st.rib_spacing || 50),
    joint: P.joint || 'tenon', Lt: +P.tenon_len || 12, clear: +P.clear || 0.2, pinD: +P.pin_d || 3,
    res: (y) => sectionRes(d, kind, clamp(y / S.L, 0, 1), getAf),
    // fracción de cuerda donde acaba el ala fija en la estación y (detrás va el mando)
    xMax: (y) => { let x = 1; for (const c of tes) if (y > c.lo && y < c.hi) x = Math.min(x, c.h - c.g / 2 / Math.max(1, chordAt(S, clamp(y / S.L, 0, 1)))); return x; },
  };
}
const pt = (C, y, xa, za, mirror) => surfPoint(C.S, clamp(y / C.L, 0, 1), xa, za, mirror);

// ------------------------------------------------------------------ costillas
// estaciones de las costillas de una superficie (mm desde la raíz/base): las del usuario o automáticas cada rib_spacing
export function ribStations(d, kind) {
  const s = d[kind] || {}, st = s.structure || {};
  if (st.mode !== 'shell') return [];
  return geomRibStations(d, kind);                     // misma regla que el editor de refuerzos (geom.js)
}

// costillas de un trozo [a, b]: las de la lista + una junto a cada cara de corte (dentro del collar de la junta)
export function pieceRibs(d, kind, a, b) {
  const s = d[kind] || {}, st = s.structure || {}, P = d.print || {};
  if (st.mode !== 'shell' && st.mode !== 'geodesic') return [];          // (geodésico: sólo las de las juntas; las demás van en diagonal)
  const rt = Math.max(0.6, +st.rib_t || 1.2), wall = +st.wall || 1.2, L = kind === 'vtail' ? +s.height : +s.span / 2;
  const Lt = +P.tenon_len || 12, clear = +P.clear || 0.2;
  const collar = P.joint === 'tenon' ? Lt + clear : P.joint === 'pins' ? Lt : 0;
  const cand = ribStations(d, kind).filter((y) => y > a + rt && y < b - rt);
  const near = (y) => cand.some((v) => Math.abs(v - y) < rt * 3 + 2);
  const lo = a + (a > 0.5 || kind !== 'vtail' ? collar : 0) + rt / 2 + wall, hi = b - rt / 2 - wall;
  if (lo < b - rt && !near(lo)) cand.push(lo);
  if (b < L - 0.5 && hi > a + rt && !near(hi)) cand.push(hi);
  return cand.sort((p, q) => p - q);
}

function ribSlab(buf, C, y, mirror) {
  const { S, L, wall, rt } = C;
  const tm = clamp(y / L, 0, 1), cm = chordAt(S, tm), rm = C.res(y), x1 = C.xMax(y) - wall / cm;
  const xs = cosineXs(48).filter((xa) => xa <= x1 && (zAt(rm, xa, 'up') - zAt(rm, xa, 'lo')) * cm > 2 * wall + 0.6);
  if (xs.length < 3) return;
  const rows = [clamp(y - rt / 2, 0, L), clamp(y + rt / 2, 0, L)].map((yy) => {
    const c = chordAt(S, clamp(yy / L, 0, 1)), r = C.res(yy), U = [], W = [];
    for (const xa of xs) {
      let zu = zAt(r, xa, 'up') - wall / c, zl = zAt(r, xa, 'lo') + wall / c;
      if (zu < zl) zu = zl = (zu + zl) / 2;
      U.push(pt(C, yy, xa, zu, mirror)); W.push(pt(C, yy, xa, zl, mirror));
    }
    return { U, W };
  });
  for (const R of rows) buf.grid([R.U, R.W]);
  const ring = (R) => [...R.U, ...R.W.slice().reverse(), R.U[0]];
  buf.grid([ring(rows[0]), ring(rows[1])]);
}

// ------------------------------------------------------------------ largueros
// recta del larguero: del punto a `pos` de la cuerda (línea media) en la raíz al de la estación end·L
export function sparLine(d, kind, sp, getAf, mirror = false) {
  if (isV3(d) || isStraight(d, kind, sp)) return sparGeo(d, kind, sp, getAf, mirror) || { yEnd: -1 };
  const S = surf(d, kind), e = clamp(sp.end == null ? 1 : +sp.end, 0.05, 1), pos = clamp(+sp.pos || 0.28, 0.02, 0.98);
  const A = surfPoint(S, 0, pos, zAt(sectionRes(d, kind, 0, getAf), pos, 'mid'), mirror);
  const B = surfPoint(S, e, pos, zAt(sectionRes(d, kind, e, getAf), pos, 'mid'), mirror);
  const yEnd = e * S.L;
  return { A, B, yEnd, pos, d: +sp.d || 6, at: (y) => lerp3(A, B, clamp(y / yEnd, 0, 1.2)) };
}
// tramos de larguero dentro de un trozo [a, b] → [{d, pos, length, p0, p1}]
export function pieceSpars(d, kind, a, b, getAf, mirror = false) {
  if (kind === 'vtail') return [];
  const out = [];
  for (const sp of (d[kind] && d[kind].spars) || []) {
    const Ln = sparLine(d, kind, sp, getAf, mirror), tipEnd = Ln.yEnd >= surf(d, kind).L - 0.5;
    const y0 = Math.max(a, 0.5), y1 = Math.min(b, Ln.yEnd - (tipEnd ? 3 : 0));
    if (y1 - y0 < 1) continue;
    const p0 = Ln.at(y0), p1 = Ln.at(y1);
    out.push({ d: Ln.d, pos: Ln.pos, length: Math.round(len3(sub(p1, p0)) * 10) / 10, p0, p1, kind: sparKindOf(sp), y0, y1, sp });
  }
  return out;
}

// ------------------------------------------------------------------ juntas (espiga reducida, hueco, pasadores, manguito)
// tapón con la forma del perfil reducida (como la espiga del servidor) entre las estaciones y0 e y1; grow = holgura extra (hueco)
function tenonLoft(buf, C, y0, y1, mirror, grow = 0) {
  const yc = (y0 + y1) / 2, c = chordAt(C.S, clamp(yc / C.L, 0, 1));
  const xa0 = 0.08 - grow / c, xa1 = Math.min(0.6, C.xMax(yc) - 0.06) + grow / c, N = 20;
  if (xa1 - xa0 < 0.08) return;
  const xs = Array.from({ length: N }, (_, k) => xa0 + (xa1 - xa0) * k / (N - 1));
  const row = (y, sgn) => {
    const r = C.res(y), cc = chordAt(C.S, clamp(y / C.L, 0, 1));
    return xs.map((xa) => {
      const zm = zAt(r, xa, 'mid'), h = (zAt(r, xa, 'up') - zAt(r, xa, 'lo')) / 2 * 0.55 + grow / cc;
      return pt(C, y, xa, zm + sgn * h, mirror);
    });
  };
  const ys = [y0, y1], U = ys.map((y) => row(y, 1)), W = ys.map((y) => row(y, -1));
  buf.grid(U); buf.grid(W);
  buf.grid(ys.map((_, j) => [U[j][0], W[j][0]])); buf.grid(ys.map((_, j) => [U[j][N - 1], W[j][N - 1]]));
  buf.grid([U[0], W[0]]); buf.grid([U[1], W[1]]);
}
// pasadores: posiciones (fracción de cuerda) que caben en el perfil en la estación y
function pinSpots(C, y) {
  const c = chordAt(C.S, clamp(y / C.L, 0, 1)), r = C.res(y), lim = C.xMax(y) - 0.05;
  const spots = +C.P.pin_count === 1 ? [0.16] : +C.P.pin_count === 3 ? [0.16, 0.42, 0.6] : [0.16, 0.6];
  return spots.filter((xa) => xa < lim && (zAt(r, xa, 'up') - zAt(r, xa, 'lo')) * c > C.pinD + C.clear + 1.6);
}
function pinHole(buf, C, y0, y1, xa, mirror, r) {
  const ym = (y0 + y1) / 2, zm = zAt(C.res(ym), xa, 'mid');
  tube(buf, pt(C, y0, xa, zm, mirror), pt(C, y1, xa, zm, mirror), r, 12);
}

// manguito del fuselaje (anillo interior) entre X0 y X1
function sleeve(buf, d, X0, X1, inset, wall) {
  const N = 48, rings = (X, extra) => {
    const D = fuseDims(d, X), a = Math.max(1, D.a - inset - extra), b = Math.max(1, D.b - inset - extra);
    return Array.from({ length: N + 1 }, (_, k) => { const [y, z] = fusePoint({ ...D, a, b }, 2 * Math.PI * k / N); return [X, y, z]; });
  };
  const o0 = rings(X0, 0), o1 = rings(X1, 0), i0 = rings(X0, wall), i1 = rings(X1, wall);
  buf.grid([o0, o1]); buf.grid([i1, i0]); buf.grid([o0, i0]); buf.grid([i1, o1]);
}

// ------------------------------------------------------------------ ayudas de una pieza de la vista previa
// pc = pieza de buildPreview (id, group, kind, side, seg, index, count). Devuelve [{kind, mesh:{v,i}}] en posición de ensamble.
export function pieceFeatures(d, getAf, pc) {
  if (pc.both) return [1, -1].flatMap((side) => pieceFeatures(d, getAf, { ...pc, both: false, side }));      // estabilizador de una pieza: las dos mitades
  if (pc.ty) {                                                      // dos cuerpos: las ayudas de su pieza en «el medio» (twin.js), llevadas a su sitio
    const h = medio(d), y = Math.abs(pc.ty), sg = Math.sign(pc.ty), q = { ...pc, ty: 0, side: 0, id: pc.id.replace(/^fus_[RL]/, 'fus_').replace(/_[RL]$/, '') };
    return pieceFeatures(h, getAf, q).map((f) => ({ ...f, mesh: { ...f.mesh, v: f.mesh.v.map((v, k) => (k % 3 === 1 ? sg * (v + y) : v)) } }));
  }
  const out = [];
  const put = (kind, buf) => { if (!buf.empty) out.push({ kind, mesh: buf.mesh() }); };
  try {
    const kind = pc.kind, mirror = pc.side < 0, seg = pc.seg || [0, 0];
    if (SURF.includes(kind) && isOn(d, kind) && pc.group === kind && !/_key$/.test(pc.id)) {
      const C = surfCtx(d, kind, getAf), [a, b] = seg;
      if (!(C.L > 1)) return out;
      // costillas (geodésico: las de las juntas + la celosía en diagonal; esqueleto: ya son la pieza)
      if (C.shell) { const B = new Buf(); for (const y of pieceRibs(d, kind, a, b)) ribSlab(B, C, y, mirror); put('rib', B); }
      if (C.mode === 'geodesic') { const m = latticeRibs(d, kind, getAf, a, b, mirror, C.xMax); if (m) out.push({ kind: 'rib', mesh: m }); }
      if (C.mode === 'skeleton') {                                  // (copia en verde de las costillas del esqueleto, para Rayos X / Refuerzos)
        const B = new Buf();
        for (const y of [a + C.rt / 2, ...geomRibStations(d, kind).filter((v) => v > a + C.rt && v < b - C.rt), b - C.rt / 2]) ribSlab(B, C, y, mirror);
        put('rib', B);
      }
      // largueros: tubo alrededor (pared 1,2 mm) y hueco del tubo de carbono; pletina: ranura del 60 % del espesor; viga impresa: alma
      const sp = pieceSpars(d, kind, a, b, getAf, mirror);
      if (sp.length) {
        const T = new Buf(), H = new Buf();
        for (const s of sp) {
          const r = (s.d + C.clear) / 2;
          if (s.kind === 'strip' || s.kind === 'printed') {
            const G = sparGeo(d, kind, s.sp, getAf, mirror), t0 = G.th(s.y0), t1 = G.th(s.y1);
            if (s.kind === 'printed') slab(T, s.p0, s.p1, s.d / 2, t0 / 2 - C.wall, t1 / 2 - C.wall);
            else { slab(T, s.p0, s.p1, r + 1.2, 0.3 * t0 + 1.2, 0.3 * t1 + 1.2); slab(H, s.p0, s.p1, r, 0.3 * t0, 0.3 * t1); }
          } else { tube(T, s.p0, s.p1, r + 1.2); tube(H, s.p0, s.p1, r, 14); }
        }
        put('spar', T); put('bore', H);
      }
      // huecos de servo de los mandos (bolsillo en el intradós) y canal del cable hasta la raíz
      for (const f of servoFeatures(d, kind, getAf, a, b, mirror)) out.push(f);
      // juntas en los dos extremos del trozo
      const J = new Buf(), K = new Buf(), P = new Buf(), rp = (C.pinD + C.clear) / 2;
      const atRoot = a < 0.5, last = pc.index >= pc.count - 1;
      if (!last) {                                                   // extremo exterior: aquí sale la espiga (pieza más cercana a la raíz)
        if (C.joint === 'tenon') tenonLoft(J, C, b, Math.min(C.L, b + C.Lt), mirror);
        else if (C.joint === 'pins') for (const xa of pinSpots(C, b)) pinHole(P, C, b - C.Lt, b, xa, mirror, rp);
      }
      if (!atRoot) {                                                 // extremo interior: hueco hembra
        if (C.joint === 'tenon') tenonLoft(K, C, a, Math.min(b, a + C.Lt + C.clear), mirror, C.clear);
        else if (C.joint === 'pins') for (const xa of pinSpots(C, a)) pinHole(P, C, a, a + C.Lt, xa, mirror, rp);
      } else if (kind !== 'vtail') {                                 // raíz: hueco de la llave central o pasadores
        if (C.joint === 'tenon') tenonLoft(K, C, 0, Math.min(b, C.Lt + C.clear), mirror, C.clear);
        else if (C.joint === 'pins') for (const xa of pinSpots(C, 0.5)) pinHole(P, C, 0, C.Lt, xa, mirror, rp);
      }
      put('joint', J); put('socket', K); put('hole', P);
    } else if (CTRL_GROUPS.has(pc.group) && SURF.includes(kind)) {
      // bisagra: línea a la altura media del perfil en la línea de giro
      const C = surfCtx(d, kind, getAf), cc = (pc.ctrl && C.ctrls.find((c) => c.id === pc.ctrl)) || C.ctrls.find((c) => c.group === pc.group) || C.ctrl;
      if (cc) {
        const [u0, u1] = seg, B = new Buf(), h = cc.hinge, side = cc.te === false ? 'up' : 'mid';   // spoiler: bisagra en el extradós
        const p = (y) => pt(C, y, h, zAt(C.res(y), h, side), mirror);
        tube(B, p(u0), p(u1), 0.7, 10);
        put('hinge', B);
      }
    } else if (pc.group === 'fuselage' && isOn(d, 'fuselage')) {
      const f = d.fuselage, P = d.print || {}, wall = +f.wall || 1.2, Lt = +P.tenon_len || 12, clear = +P.clear || 0.2;
      const [a, b] = seg, last = pc.index >= pc.count - 1;
      if (pc.half > 0) return out;                    // mitad de encima del ala (print.fit): el manguito se dibuja una vez, en la de abajo
      if (!last && P.joint === 'tenon') { const J = new Buf(); sleeve(J, d, b, Math.min(+f.length, b + Lt), wall + clear, Math.max(0.8, wall)); put('joint', J); }
      if (pc.index > 0 && P.joint === 'tenon') { const K = new Buf(); sleeve(K, d, a, Math.min(b, a + Lt + clear), wall, Math.max(0.8, wall) + 2 * clear); put('socket', K); }
      if (P.joint === 'pins') {
        const H = new Buf(), r = ((+P.pin_d || 3) + clear) / 2;
        const holes = (X0, X1) => { const D = fuseDims(d, (X0 + X1) / 2); for (const s of [1, -1]) tube(H, [X0, s * (D.a - wall - r - 0.6), D.zc], [X1, s * (D.a - wall - r - 0.6), D.zc], r, 12); };
        if (!last) holes(b - Lt, b);
        if (pc.index > 0) holes(a, a + Lt);
        put('hole', H);
      }
      if (pc.index === 0 && f.firewall && f.firewall.on && !fuseDims(d, 1).sec) {
        const D = fuseDims(d, 1.5), B = new Buf(), N = 40;
        const ring = (X) => Array.from({ length: N + 1 }, (_, k) => { const [y, z] = fusePoint({ ...D, a: D.a * 0.97, b: D.b * 0.97 }, 2 * Math.PI * k / N); return [X, y, z]; });
        const r0 = ring(0), r1 = ring(3);
        B.grid([r0, r1]); B.fan([0, 0, D.zc], r0); B.fan([3, 0, D.zc], r1);
        put('firewall', B);
      }
    }
    for (const f of bodyFeatures(d, getAf, pc)) out.push(f);
  } catch (err) { /* una ayuda que falla no debe romper la vista */ if (typeof console !== 'undefined') console.warn('ayudas de', pc && pc.id, err); }
  return out;
}

// ------------------------------------------------------------------ piezas no impresas: tubos de carbono y pasadores
/* Pasadores que unen la deriva (o las dos) con el estabilizador o el ala donde se apoya: tail_link del servidor. [[P0, P1]…] del lado derecho, en el mundo */
function linkPins(d, getAf) {
  const lk0 = isV3(d) ? tailLink(d) : null, P = d.print || {}, lk = lk0 && { ...lk0 };
  if (!lk || lk.mode === 'inside' || P.joint === 'none') return [];
  const v = surf(d, 'vtail'), h = surf(d, lk.host), Lt = +P.tenon_len || 12, r = ((+P.pin_d || 3) + (+P.clear || 0)) / 2, hs = d[lk.host], [lo, hi] = lk.x;
  const th = (S, k, y, f) => { const t = y / S.L, q = sectionRes(d, k, t, getAf); return (zAt(q, f, 'up') - zAt(q, f, 'lo')) * chordAt(S, t); }, at = (y, f) => { const t = y / h.L; return secFrame(h, t)(f, zAt(sectionRes(d, lk.host, t, getAf), f, 'mid')); };
  // tailLink trabaja con la cuerda; aquí, con la línea media del perfil (la que usa el servidor)
  let s = 0.5 * v.L, f = 0.3; const kap = Math.cos(v.roll * Math.PI / 180), dr = v.drop || 0;
  for (let i = 0; i < 6; i++) { const x = xleAt(v, s / v.L) + 0.45 * chordAt(v, s / v.L); f = clamp((x - at(lk.sh, 0)[0]) / chordAt(h, lk.sh / h.L), 0.02, 0.98); s = clamp((at(lk.sh, f)[2] - (v.z + dr)) / Math.max(kap, 0.3) + dr, -200, v.L + 200); }
  const tq = th(h, lk.host, lk.sh, f); if (!(s > -tq / 2 - 0.5 && s < v.L + tq / 2 + 0.5)) return [];
  lk.s = s;
  let xm = hi; const b0 = at(lk.sh, 0)[0], b1 = at(lk.sh, 1)[0], sc = clamp(lk.s, 0, v.L), s2 = clamp(lk.s, 1, v.L - 1), xv = (f) => xleAt(v, sc / v.L) + f * chordAt(v, sc / v.L);
  for (const c of ctrlList(d, lk.host, getAf)) if (c.te && (lk.host === 'htail' || (c.sa - 3 < lk.sh && lk.sh < c.sb + 3))) xm = Math.min(xm, at(lk.sh, c.hinge)[0] - Math.max(c.gap, front0(d, lk.host, h, lk.sh, c.hinge, c, getAf)));
  const rd = d.vtail.rudder; if (rd && rd.on) xm = Math.min(xm, xv(+rd.hinge || 0.7) - Math.max(+rd.gap || 0.8, front0(d, 'vtail', v, clamp(lk.s, 0, v.L), +rd.hinge || 0.7, rd, getAf)));
  const sp = [...(hs.spars || []).map((q) => [at(isStraight(d, lk.host, q) ? 0 : lk.sh, +q.pos)[0], +q.d / 2]), ...(d.vtail.spars || []).map((q) => [xv(+q.pos), +q.d / 2])], ok = [];
  if (xm - lo > 2 * r + 5) for (let i = 0; i < 60; i++) {
    const X = lo + r + 2 + (xm - lo - 2 * r - 4) * i / 59, fv = (X - xleAt(v, s2 / v.L)) / chordAt(v, s2 / v.L), fh = (X - b0) / (b1 - b0);
    if (!(fv > 0.05 && fv < 0.92 && fh > 0.05 && fh < 0.92)) continue;
    const tv = th(v, 'vtail', s2, fv), tt = th(h, lk.host, lk.sh, fh);
    if (lk.mode === 'tip' ? tt < 2 * r + 1.6 || tv < 3.5 : tv < 2 * r + 1.4 || tt < 2) continue;
    if (!sp.some(([x, q]) => Math.abs(X - x) < q + r + 1.5)) ok.push([X, tv, tt, fh]);
  }
  if (!ok.length) return [];
  const z = ok[ok.length - 1], sel = z[0] - ok[0][0] < 2 * r + 6 ? [ok[0]] : [ok[0], z];
  return sel.map(([X, tv, tt, fh]) => {
    if (lk.mode === 'tip') { const A = at(h.L - Lt - tv / 2, fh), T = at(h.L, fh), l = Math.hypot(...[0, 1, 2].map((k) => T[k] - A[k])) || 1, Q = [0, 1, 2].map((k) => T[k] + (T[k] - A[k]) / l * (tv / 2 - 1.2)); A[0] = Q[0] = X; return [A, Q]; }
    const [a, b] = { top: [lk.s - Lt - tt / 2, lk.s + tt / 2 + 2], saddle: [lk.s - tt / 2 - 2, lk.s + Lt + tt / 2], through: [lk.s - Lt - tt / 2, lk.s + Lt + tt / 2] }[lk.mode];
    return [toWorld(v, X, 0, v.z + a), toWorld(v, X, 0, v.z + b)];
  });
}
export function designExtras(d, getAf) {
  const out = [];
  try {
    // tubos de carbono: la misma lista que la de la compra (fwgeom.sparTubes: largueros por semiala + unión central del ala volante)
    for (const kind of SURF.filter((k) => k !== 'vtail')) {
      if (!isOn(d, kind)) continue;
      sparTubes(d, getAf, kind).forEach((t, k) => {
        const B = new Buf();
        if (t.spar_kind === 'strip') slab(B, t.p0, t.p1, (+t.d || 1.5) / 2, (t.h0 || 6) / 2, (t.h1 || 6) / 2);   // pletina de canto
        else tube(B, t.p0, t.p1, (+t.d || 6) / 2, 16);
        out.push({ id: `rod_${kind}_${k + 1}`, kind: t.kind === 'joiner' ? 'joiner' : 'rod', d: +t.d, length: Math.round(t.length), side: t.side, of: kind, name: t.name, mesh: B.mesh() });
      });
    }
    for (const kind of SURF) if (isOn(d, kind)) hingeRods(d, kind, ctrlList(d, kind, getAf)).forEach((t, k) => {      // varillas de las bisagras de pasador
      const B = new Buf(); tube(B, t.p0, t.p1, t.d / 2, 12);
      out.push({ id: `rod_h_${kind}_${k + 1}`, kind: 'rod', d: t.d, length: Math.round(t.length), side: t.side, of: kind, name: t.name, mesh: B.mesh() });
    });
    const P = d.print || {};
    if (P.joint === 'pins') {
      const Lt = +P.tenon_len || 12, pd = +P.pin_d || 3;
      let n = 0;
      for (const kind of SURF) {
        if (!isOn(d, kind)) continue;
        const C = surfCtx(d, kind, getAf), st = cutsOf(d, kind);
        const spots = kind === 'vtail' ? st : [0, ...st];
        for (const y of spots) for (const mirror of kind === 'vtail' && !twinFins(d) || (y === 0 && !C.S.roll) ? [false] : [false, true]) {
          for (const xa of pinSpots(C, Math.max(0.5, y))) {
            const B = new Buf(), zm = zAt(C.res(Math.max(0.5, y)), xa, 'mid');
            const p0 = y === 0 && kind !== 'vtail' ? (C.S.roll ? pt(C, 0, xa, zm, mirror) : pt(C, Lt, xa, zm, true)) : pt(C, y - Lt, xa, zm, mirror);
            tube(B, p0, pt(C, y + Lt, xa, zm, mirror), pd / 2, 10);
            out.push({ id: `pin_${++n}`, kind: 'pin', d: pd, length: 2 * Lt, side: mirror ? -1 : 1, of: kind, name: `Pasador Ø${pd} × ${2 * Lt} mm`, mesh: B.mesh() });
          }
        }
      }
    }
    linkPins(d, getAf).forEach(([a, b], k) => { for (const sg of twinFins(d) ? [1, -1] : [1]) {
      const B = new Buf(), pd = +P.pin_d || 3, m = (q) => [q[0], sg * q[1], q[2]], ln = Math.round(Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]));
      tube(B, m(a), m(b), pd / 2, 10); out.push({ id: `pin_v${k + 1}${sg < 0 ? 'L' : ''}`, kind: 'pin', d: pd, length: ln, side: twinFins(d) ? sg : 0, of: 'vtail', name: `Pasador Ø${pd} × ${ln} mm`, mesh: B.mesh() });
    } });
    out.push(...bodyExtras(d, getAf));                              // tubos de cola, alambres, motores, turbinas y hélices (v3)
  } catch (err) { if (typeof console !== 'undefined') console.warn('varillas', err); }
  return out;
}

// ------------------------------------------------------------------ etiquetas de las juntas («Espiga 12 mm, holgura 0,2»)
const nf = (v, dec = 1) => (Math.round(v * 10 ** dec) / 10 ** dec).toLocaleString('es-ES');
export function jointText(d, kind, root = false) {
  const P = d.print || {}, Lt = +P.tenon_len || 12, cl = +P.clear || 0.2;
  if (P.joint === 'pins') return `Pasadores Ø${nf(+P.pin_d || 3)} · ${nf(Lt, 0)} mm`;
  if (P.joint === 'none') return 'A tope (sólo pegamento)';
  if (root && kind !== 'fuselage') return `Llave central 2 × ${nf(Lt, 0)} mm, holgura ${nf(cl, 2)}`;
  return `${kind === 'fuselage' ? 'Manguito' : 'Espiga'} ${nf(Lt, 0)} mm, holgura ${nf(cl, 2)}`;
}
// [{pos:[x,y,z], text, follow: id de la pieza junto a la que se dibuja}]
export function jointSpots(d, getAf) {
  const out = [];
  try {
    for (const kind of SURF) {
      if (!isOn(d, kind)) continue;
      const C = surfCtx(d, kind, getAf), st = cutsOf(d, kind);
      if (!(C.L > 1)) continue;
      const top = (y, mirror) => pt(C, y, 0.35, zAt(C.res(y), 0.35, 'up') + 0.02, mirror);
      st.forEach((y, j) => {                    // una etiqueta por corte (en el ala izquierda, la que mira a la cámara; el otro lado es igual)
        const twin = kind === 'vtail' && twinFins(d), mirror = kind !== 'vtail' || twin, side = kind === 'vtail' ? '' : 'L';
        out.push({ pos: top(y, mirror), text: jointText(d, kind), follow: `${kind}${twin ? 'L' : ''}_${side}${j + 1}`, kind });
      });
      if (kind !== 'vtail') out.push({ pos: top(0, false), text: jointText(d, kind, true), follow: `${kind}_key`, alt: `${kind}_R1`, kind });
    }
    if (isOn(d, 'fuselage')) {
      cutsOf(d, 'fuselage').forEach((X, i) => {
        const D = fuseDims(d, X);
        const ty = twinY(d); if (ty) { for (const s of ['R', 'L']) out.push({ pos: [X, s === 'R' ? ty : -ty, D.zc + D.b + 3], text: jointText(d, 'fuselage'), follow: `fus_${s}${i + 1}`, kind: 'fuselage' }); return; }
        out.push({ pos: [X, 0, D.zc + D.b + 3], text: jointText(d, 'fuselage'), follow: `fus_${i + 1}`, ...(+(d.print || {}).fit === 2 ? { alt: `fus_${i + 1}b` } : {}), kind: 'fuselage' });
      });
    }
  } catch (err) { if (typeof console !== 'undefined') console.warn('etiquetas de juntas', err); }
  return out;
}

// ------------------------------------------------------------------ juntas de una pieza (para la tarjeta de info)
// pieces = lista de piezas de la vista previa (para saber los nombres de las vecinas)
export function pieceJoints(d, pieces, pc) {
  const out = [], P = d.print || {}, Lt = +P.tenon_len || 12, cl = +P.clear || 0.2;
  const byId = (id) => pieces.find((p) => p.id === id);
  const nameOf = (id, fb) => (byId(id) || {}).name || fb;
  const kindTxt = (male) => (P.joint === 'pins' ? 'pasadores' : P.joint === 'none' ? 'a tope' : male ? 'espiga (macho)' : 'hueco (hembra)');
  const n1 = (v) => Math.round(v);
  try {
    const kind = pc.kind, [a, b] = pc.seg || [0, 0];
    if (/_key$/.test(pc.id)) {
      const k = pc.id.replace(/(_front|_mid\d+)?_key$/, '');
      out.push({ with: nameOf(`${k}_R1`, 'lado derecho'), kind: 'espiga (macho)', at: 'raíz (centro)', len: Lt, clear: cl });
      out.push({ with: nameOf(`${k}_L1`, 'lado izquierdo'), kind: 'espiga (macho)', at: 'raíz (centro)', len: Lt, clear: cl });
      return out;
    }
    if (SURF.includes(kind) && pc.group === kind) {
      const side = kind === 'vtail' ? '' : pc.side < 0 ? 'L' : 'R', base = pc.id.replace(/_[LR]?\d+$/, ''), ax = kind === 'vtail' ? 'Z' : 'Y', j = pc.index;
      if (pc.both) { /* de una pieza: sin junta en el centro */ } else if (a < 0.5) {
        if (kind === 'vtail') { if (twinFins(d)) out.push({ with: isOn(d, 'htail') ? nameOf(`htail_${pc.side < 0 ? 'L' : 'R'}1`, 'Estabilizador') : 'Ala', kind: 'encastre en su ranura', at: 'unión', len: null, clear: cl }); else if (isOn(d, 'fuselage')) out.push({ with: 'Fuselaje', kind: 'encastre en su ranura', at: 'base', len: null, clear: cl }); }
        else if (P.joint === 'tenon') out.push({ with: nameOf(`${kind}_key`, 'Llave central'), kind: 'hueco (hembra)', at: `${ax} = 0 mm (centro)`, len: Lt, clear: cl });
        else out.push({ with: nameOf(`${kind}_${side === 'R' ? 'L' : 'R'}1`, 'el otro lado'), kind: kindTxt(false), at: `${ax} = 0 mm (centro)`, len: P.joint === 'none' ? null : Lt, clear: cl });
      } else out.push({ with: nameOf(`${base}_${side}${j}`, 'trozo anterior'), kind: kindTxt(false), at: `${ax} = ${n1(a)} mm`, len: P.joint === 'none' ? null : Lt, clear: cl });
      if (j < pc.count - 1) out.push({ with: nameOf(`${base}_${side}${j + 2}`, 'trozo siguiente'), kind: kindTxt(true), at: `${ax} = ${n1(b)} mm`, len: P.joint === 'none' ? null : Lt, clear: cl });
      for (const q of pieces) if (CTRL_GROUPS.has(q.group) && q.kind === kind && (pc.both || Math.sign(q.side || 0) === Math.sign(pc.side || 0)) && q.seg && q.seg[0] < b && q.seg[1] > a) out.push({ with: q.name, kind: 'bisagra', at: 'borde de fuga', len: null, clear: null });
      if (isWingKind(kind) && isOn(d, 'fuselage') && a < 0.5 && !(kind === 'wing2' && d.struts && d.struts.cabane && d.struts.on)) out.push({ with: 'Fuselaje', kind: 'apoyada en el asiento del ala', at: 'raíz', len: null, clear: cl });
    } else if (CTRL_GROUPS.has(pc.group)) {
      for (const q of pieces) if (q.group === q.kind && q.kind === pc.kind && (q.both || Math.sign(q.side || 0) === Math.sign(pc.side || 0)) && q.seg && pc.seg && q.seg[0] < pc.seg[1] && q.seg[1] > pc.seg[0]) out.push({ with: q.name, kind: 'bisagra', at: 'su borde delantero', len: null, clear: null });
    } else if (pc.group === 'fuselage') {
      const i = pc.index;
      if (i > 0) out.push({ with: nameOf(pc.ty ? twinId(`fus_${i}`, pc.ty > 0 ? 'R' : 'L') : `fus_${i}`, 'trozo anterior'), kind: kindTxt(false), at: `X = ${n1(a)} mm`, len: P.joint === 'none' ? null : Lt, clear: cl });
      if (i < pc.count - 1) out.push({ with: nameOf(pc.ty ? twinId(`fus_${i + 2}`, pc.ty > 0 ? 'R' : 'L') : `fus_${i + 2}`, 'trozo siguiente'), kind: kindTxt(true), at: `X = ${n1(b)} mm`, len: P.joint === 'none' ? null : Lt, clear: cl });
      const w = d.wing, inside = (x0, x1) => x0 < b && x1 > a;
      if (inside(+w.x, +w.x + +w.root_chord)) out.push({ with: 'Ala', kind: 'asiento del ala', at: `X = ${n1(+w.x)} mm`, len: null, clear: cl });
      if (isOn(d, 'htail') && inside(+d.htail.x, +d.htail.x + +d.htail.root_chord)) out.push({ with: 'Cola horizontal', kind: 'ranura', at: `X = ${n1(+d.htail.x)} mm`, len: null, clear: cl });
      if (isOn(d, 'vtail') && inside(+d.vtail.x, +d.vtail.x + +d.vtail.root_chord)) out.push({ with: 'Deriva', kind: 'ranura', at: `X = ${n1(+d.vtail.x)} mm`, len: null, clear: cl });
      const h = d.fuselage.hatch;
      if (h && h.on && inside(+h.x0, +h.x0 + +h.len)) out.push({ with: 'Tapa de batería', kind: 'abertura con tapa', at: `X = ${n1(+h.x0)} mm`, len: null, clear: null });
    } else if (pc.group === 'hatch') {
      out.push({ with: 'Fuselaje', kind: 'tapa (imanes o cinta)', at: 'techo', len: null, clear: null });
    }
    out.push(...bodyJoints(d, pieces, pc));
  } catch (err) { if (typeof console !== 'undefined') console.warn('juntas', err); }
  return out;
}
