// Taller de aviones RC — vista previa del ala volante: derivas de punta (§2.2), cápsula de batería (§2.3), bancada del motor y
// hélice (§2.5); y los tubos de carbono (largueros y unión central, §2.4) para dibujarlos o listarlos.
// Sin DOM ni three.js. geom.js llama a fwParts() desde buildPreview() pasándole sus utilidades (así no hay imports circulares).
import { zAt, cosineXs, areaBetween, blendRes } from './airfoil.js?v=2';
import { isV3, runsOf, runAt, surfNames, surf as geomSurf, chordAt as geomChord, sectionRes as geomRes } from './geom.js?v=3';   // v3: varias alas, plantas por nodos, colas giradas
import { straightTo } from './twin.js?v=1';
import { podPieces } from './pod.js?v=1';
import { isStraight, sparLine, sparThrough } from './mandos.js?v=1';
import { toWorld } from './geom.js?v=3';
import { isFW, kinkOf, wingChord, wingXle, motorInfo, finsInfo, planform, joinerInfo, zlMin } from './tailless.js?v=2';

const D2R = Math.PI / 180;
const num = (v, d = 0) => (Number.isFinite(+v) && v !== null && v !== '' ? +v : d);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

function tipRes(d, getAf) {
  const w = d.wing, r = getAf(w.airfoil);
  return w.tip_airfoil && w.tip_airfoil !== w.airfoil ? blendRes(r, getAf(w.tip_airfoil), 1) : r;
}

// sección «plano-convexa» de la deriva: extradós de BF a BA y vuelta por la cara plana (za = 0). Devuelve [[xa, 2·za], …]
function finSection(fr) {
  const xs = cosineXs(39), up = [], flat = [];
  for (let k = xs.length - 1; k >= 0; k--) up.push([xs[k], Math.max(0, 2 * zAt(fr, xs[k], 'up'))]);
  for (let k = 1; k < xs.length; k++) flat.push([xs[k], 0]);
  return up.concat(flat);
}
const centroid = (ring) => { const c = [0, 0, 0]; for (const p of ring) for (let k = 0; k < 3; k++) c[k] += p[k] / ring.length; return c; };
function capped(buf, rings) {
  buf.grid(rings);
  buf.fan(centroid(rings[0]), rings[0]);
  buf.fan(centroid(rings[rings.length - 1]), rings[rings.length - 1]);
}
function boxMesh(buf, x0, x1, y0, y1, z0, z1) {
  const P = (x, y, z) => [x, y, z];
  buf.grid([[P(x0, y0, z0), P(x0, y1, z0)], [P(x0, y0, z1), P(x0, y1, z1)]]);
  buf.grid([[P(x1, y0, z0), P(x1, y1, z0)], [P(x1, y0, z1), P(x1, y1, z1)]]);
  buf.grid([[P(x0, y0, z0), P(x1, y0, z0)], [P(x0, y0, z1), P(x1, y0, z1)]]);
  buf.grid([[P(x0, y1, z0), P(x1, y1, z0)], [P(x0, y1, z1), P(x1, y1, z1)]]);
  buf.grid([[P(x0, y0, z0), P(x1, y0, z0)], [P(x0, y1, z0), P(x1, y1, z0)]]);
  buf.grid([[P(x0, y0, z1), P(x1, y0, z1)], [P(x0, y1, z1), P(x1, y1, z1)]]);
}
const solidMass = (area, vol, rho) => { const sh = Math.min(vol, area * 0.8); return (sh + 0.15 * Math.max(0, vol - sh)) * rho; };

/* Añade las piezas propias del ala volante. H = {newBuf(), finish(pc, buf, axes, extra, ex), rho, deco, nWing}.
   Piezas: «Deriva derecha/izquierda» (winglet), «Cápsula de batería» (pod), «Bancada del motor» (motor_mount). */
export function fwParts(d, getAf, H) {
  if (!isFW(d)) return;
  const w = d.wing, b2 = num(w.span) / 2, x = num(w.x), z = num(w.z), cr = num(w.root_chord), ct = num(w.tip_chord);
  const tdh = Math.tan(num(w.dihedral) * D2R);
  // ---- derivas de punta
  const f = d.winglets;
  if (f && f.on && num(f.height) > 1 && num(f.root_chord) > 1) {
    const pf = planform(d), fi = finsInfo(d, pf), fr = getAf(f.airfoil || 'naca:0008'), sec = finSection(fr);
    const crf = num(f.root_chord), ctf = Math.max(0.5, num(f.tip_chord)), hgt = num(f.height), swf = num(f.sweep), kap = clamp(num(f.cant), -30, 45) * D2R;
    const X0 = fi.X0, Z0 = z + b2 * tdh;
    const hDown = (-zlMin(tipRes(d, getAf)) + 0.75 * Math.abs(Math.sin(num(w.twist) * D2R))) * ct + 1;
    const areaSec = areaBetween(fr) * 1;                      // área del perfil simétrico = área de la sección plano-convexa
    for (const sg of [1, -1]) {
      const buf = H.newBuf(), Y0 = sg * b2;
      const low = [Z0 - hDown, Z0].map((Z) => sec.map(([xa, t]) => [X0 + xa * crf, Y0 + sg * t * crf, Z]));
      capped(buf, low);
      const NS = 8, up = [];
      for (let j = 0; j <= NS; j++) {
        const s = j / NS, h = s * hgt, c = crf + (ctf - crf) * s, xle = X0 + swf * s;
        const O = [xle, Y0 + sg * h * Math.sin(kap), Z0 + h * Math.cos(kap)], n = [0, sg * Math.cos(kap), -Math.sin(kap)];
        up.push(sec.map(([xa, t]) => [O[0] + xa * c, O[1] + t * c * n[1], O[2] + t * c * n[2]]));
      }
      capped(buf, up);
      const vol = areaSec * (crf * crf * hDown + hgt * (crf * crf + crf * ctf + ctf * ctf) / 3);
      const pc = { id: sg > 0 ? 'winglet_R' : 'winglet_L', name: sg > 0 ? 'Deriva derecha' : 'Deriva izquierda', group: 'winglet', kind: 'winglet', side: sg, seg: [0, hgt], index: 0, count: 1 };
      H.finish(pc, buf, 1, 0, [0, sg * (30 * (H.nWing + 1) + 25), 0]);
      pc.mass_g = solidMass(pc.area, vol, H.rho);
    }
  }
  // ---- cápsula de batería (media cápsula con fondo plano), partida en cuts.pod si hace falta
  podPieces(d, getAf, H);                                           // formas, cortes y secciones: pod.js
  // ---- motor empujador: bancada (pieza, PETG), motor y disco de la hélice (adornos)
  const mi = motorInfo(d);
  if (mi) {
    const m = d.motor, zm = z + zAt(getAf(w.airfoil), num(m.x_frac, 0.75), 'mid') * cr;
    const buf = H.newBuf();
    boxMesh(buf, mi.Xn, mi.Xn + 3, -20, 20, zm - 20, zm + 20);
    const pc = { id: 'motor_mount', name: 'Bancada del motor', group: 'motor_mount', kind: 'motor', side: 0, seg: [mi.Xn, mi.Xn + 3], index: 0, count: 1 };
    H.finish(pc, buf, 0, 0, [50, 0, 0]);
    pc.mass_g = 40 * 40 * 3 * 1.27e-3;
    // motor (cilindro oscuro) y círculo de la hélice
    const mb = H.newBuf(), R = 13.5, NS = 24, x0 = mi.Xn + 3, x1 = Math.max(x0 + 6, mi.Xp - 4);
    const circ = (X, r) => Array.from({ length: NS + 1 }, (_, k) => [X, r * Math.cos(2 * Math.PI * k / NS), zm + r * Math.sin(2 * Math.PI * k / NS)]);
    capped(mb, [circ(x0, R), circ(x1, R), circ(x1, 3), circ(mi.Xp + 6, 3)]);
    const disc = Array.from({ length: 73 }, (_, k) => [mi.Xp, mi.R * Math.cos(2 * Math.PI * k / 72), zm + mi.R * Math.sin(2 * Math.PI * k / 72)]);
    const blade = [[mi.Xp, -mi.R * 0.96, zm - 2], [mi.Xp, mi.R * 0.96, zm + 2]];
    H.deco.push({ kind: 'motor', mesh: { v: mb.v, i: mb.i }, lines: [disc, blade] });
  }
}

/* Tubos de carbono (no se imprimen): largueros (uno por semiala en el ala volante, §2.4) y unión central recta.
   → [{kind:'rod'|'joiner', name, d, length, p0:[x,y,z], p1:[x,y,z], side}] en posición de ensamble. */
export function sparTubes(d, getAf, kind = 'wing') {
  const s = d[kind];
  if (!s || (kind !== 'wing' && !s.on && !isV3(d))) return [];
  if (isV3(d)) return sparTubesV3(d, getAf, kind);
  const out = [], b2 = num(s.span) / 2, x = num(s.x), z = num(s.z), tdh = Math.tan(num(s.dihedral) * D2R), cr = num(s.root_chord), ct = num(s.tip_chord);
  const fw = kind === 'wing' && isFW(d);
  const chord = (y) => (kind === 'wing' ? wingChord(d, y) : cr + (ct - cr) * clamp(y / b2, 0, 1));
  const xle = (y) => (kind === 'wing' ? wingXle(d, y) : x + num(s.sweep) * clamp(y / b2, 0, 1));
  const r0 = getAf(s.airfoil), rt = s.tip_airfoil && s.tip_airfoil !== s.airfoil ? getAf(s.tip_airfoil) : r0;
  const resY = (y) => (rt === r0 ? r0 : blendRes(r0, rt, clamp(y / b2, 0, 1)));
  const pt = (y, pos, sg) => { const c = chord(y); return [xle(y) + pos * c, sg * y, z + y * tdh + zAt(resY(y), pos, 'mid') * c]; };
  const label = kind === 'wing' ? 'ala' : 'estabilizador';
  for (const sp of s.spars || []) {
    const sk = ['rod', 'strip', 'printed'].includes(sp.kind) ? sp.kind : 'tube';   // anexo 3 §A.4: la viga impresa no se compra
    if (sk === 'printed') continue;
    const pos = num(sp.pos, 0.28), dd = num(sp.d, 6), yEnd = clamp(num(sp.end, 1), 0.05, 1) * b2, y0 = fw ? 1 : 0;
    const th = (y) => (zAt(resY(y), pos, 'up') - zAt(resY(y), pos, 'lo')) * chord(y);
    if (isStraight(d, kind, sp)) { out.push(...straightTubes(d, kind, sp, getAf, sk, label)); continue; }
    for (const sg of [1, -1]) {
      const p0 = pt(y0, pos, sg), p1 = pt(yEnd, pos, sg);
      const len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]), side = `${label} ${sg > 0 ? 'derecha' : 'izquierda'}`;
      const h0 = 0.6 * th(y0), h1 = 0.6 * th(yEnd);
      const ds = dd.toLocaleString('es-ES');
      const name = sk === 'strip' ? `Pletina de carbono ${ds} × ${Math.round(Math.max(h0, h1))} × ${Math.round(len)} mm (${side})`
        : sk === 'rod' ? `Varilla de carbono Ø${ds} × ${Math.round(len)} mm (${side})` : `Tubo de carbono Ø${dd} × ${Math.round(len)} mm (${side})`;
      out.push({ kind: 'rod', spar_kind: sk, name, d: dd, length: len, p0, p1, side: sg, pos, h0, h1 });
    }
  }
  if (fw) {
    const j = joinerInfo(d, getAf);
    if (j) {
      const L = Math.min(j.len, Math.max(0, j.len_max));
      if (L > 1) out.push({ kind: 'joiner', name: `Unión central Ø${j.d} × ${Math.round(L)} mm`, d: j.d, length: L, p0: [j.x, -L / 2, j.z], p1: [j.x, L / 2, j.z], side: 0, pos: j.pos });
    }
  }
  return out;
}

// larguero recto (mandos.js): un solo tubo que cruza el avión o, con diedro, uno por lado
function straightTubes(d, kind, sp, getAf, sk, label, W = (p) => p) {
  const G = sparLine(d, kind, sp, getAf), dd = num(sp.d, 6), ds = dd.toLocaleString('es-ES'), h = num(sp.h, 6), nm = { strip: `Pletina de carbono ${ds} × ${Math.round(h)}`, rod: `Varilla de carbono Ø${ds}`, tube: `Tubo de carbono Ø${ds}` }[sk];
  if (G.y < 15) return [];
  const m = (p, sg) => { const q = W(p); return [q[0], sg * q[1], q[2]]; }, mk = (p0, p1, side, tag) => { const len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]); return { kind: 'rod', spar_kind: sk, name: `${nm} × ${Math.round(len)} mm (${tag})`, d: dd, length: len, p0, p1, side, pos: num(sp.pos, 0.28), h0: h, h1: h, straight: true }; };
  const tip = [G.B[0], G.B[1] - 1, G.B[2]], in0 = [G.A[0], 1, G.A[2]];
  if (sparThrough(d, kind, sp)) return [mk(m(tip, -1), m(tip, 1), 0, `${label}, de lado a lado`)];
  return [1, -1].map((sg) => mk(m(in0, sg), m(tip, sg), sg, `${label} ${sg > 0 ? 'derecha' : 'izquierda'}`));
}

// aviones v3: un tubo por tramo recto y por lado, ya en el mundo (con el diedro, la incidencia y el giro de la superficie)
function sparTubesV3(d, getAf, kind) {
  const out = [], S = geomSurf(d, kind), names = surfNames(d, kind), y1 = straightTo(d), T = [];
  // dos cuerpos: tubos enteros de uno a otro (rods de aircraft_twin.py): 1 m centrado y, si falta, las puntas con empalme
  if (y1 && (kind === 'wing' || kind === 'htail')) for (const sp of (d[kind] && d[kind].spars) || []) { const R = runsOf(d, kind, sp, getAf)[0]; T.push(!sp.kind || sp.kind === 'tube' || sp.kind === 'rod' ? [sp, R] : null); }
  if (T.length && T.every((q) => q && q[1] && q[1].sa < 1 && Math.abs(q[1].A[2] - q[1].B[2]) < 1.5 && Math.abs(q[1].A[0] - q[1].B[0]) < 1.5)) {
    for (const [sp, R] of T) {
      const L = R.sb - 1, m = Math.max(500, y1 + 20), dd = num(sp.d, 6), lab = kind === 'wing' ? 'ala' : 'estabilizador', at = (y) => runAt(R, Math.abs(y), y < 0);
      for (const [a, b] of L <= m + 70 ? [[-Math.min(L, m), Math.min(L, m)]] : [[-m, m], [m, L], [-L, -m]]) out.push({ kind: 'rod', spar_kind: sp.kind || 'tube', name: `${sp.kind === 'rod' ? 'Varilla' : 'Tubo'} de carbono Ø${dd.toLocaleString('es-ES')} × ${Math.round(b - a)} mm (${lab}, ${a < 0 && b > 0 ? 'entero de lado a lado' : `punta ${a > 0 ? 'derecha' : 'izquierda'}, con empalme`})`, d: dd, length: b - a, p0: at(a), p1: at(b), side: a < 0 && b > 0 ? 0 : Math.sign(a), pos: num(sp.pos, 0.28), h0: 0, h1: 0 });
    }
    return out;
  }
  for (const sp of (d[kind] && d[kind].spars) || []) {
    const sk = ['rod', 'strip', 'printed'].includes(sp.kind) ? sp.kind : 'tube';
    if (sk === 'printed') continue;
    if (isStraight(d, kind, sp) && sparThrough(d, kind, sp) && !(runsOf(d, kind, sp, getAf)[0] || {}).sa) { out.push(...straightTubes(d, kind, sp, getAf, sk, names[2], (p) => (S.simple ? p : toWorld(S, p[0], p[1], p[2])))); continue; }
    const pos = num(sp.pos, 0.28), dd = num(sp.d, 6), runs = runsOf(d, kind, sp, getAf);
    const th = (y) => { const t = clamp(y / S.L, 0, 1), r = geomRes(d, kind, t, getAf); return (zAt(r, pos, 'up') - zAt(r, pos, 'lo')) * geomChord(S, t); };
    runs.forEach((R, i) => {
      for (const sg of [1, -1]) {
        const c0 = Math.hypot(...R.A.map((v, k) => R.B[k] - v)) || 1, u = (R.sb - R.sa) / c0;   // 1 mm libre en cada punta, como el servidor
        const p0 = runAt(R, R.sa + u, sg < 0), p1 = runAt(R, R.sb >= S.L - 0.5 ? R.sb - u : R.sb, sg < 0), len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]), h0 = 0.6 * th(R.sa), h1 = 0.6 * th(R.sb);
        const side = `${names[sg > 0 ? 0 : 1].toLowerCase()}${runs.length > 1 ? `, tramo ${i + 1}` : ''}`, ds = dd.toLocaleString('es-ES');
        const name = sk === 'strip' ? `Pletina de carbono ${ds} × ${Math.round(Math.max(h0, h1))} × ${Math.round(len)} mm (${side})`
          : sk === 'rod' ? `Varilla de carbono Ø${ds} × ${Math.round(len)} mm (${side})` : `Tubo de carbono Ø${ds} × ${Math.round(len)} mm (${side})`;
        out.push({ kind: 'rod', spar_kind: sk, name, d: dd, length: len, p0, p1, side: sg, pos, h0, h1 });
      }
    });
  }
  return out;
}

// ¿el elevón entra en el hueco de la hélice? (para recortar la vista previa)
export function notchY(d) { const mi = motorInfo(d); return mi ? mi.notchY : 0; }
export { kinkOf };
