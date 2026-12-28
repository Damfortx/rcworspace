// Proyecto .3mf listo para imprimir, hecho en el navegador a partir del ZIP de las piezas (STL + impresion.json, que escribe mech3d/aircraft_3mf.py).
//   project(zip, {prog: 'orca' | 'prusa' | 'otro', layer, brim, lang}) → {blob, files, plates}
// Cada pieza lleva SUS ajustes dentro del archivo; la impresora y el plástico no se tocan (no hay ni código de inicio, ni boquilla, ni temperaturas).
//
// Dos archivos distintos porque las camas no están en el mismo sitio en los dos programas y cada uno lee sus propias claves:
//   orca  (OrcaSlicer y Bambu Studio): Metadata/model_settings.config, por pieza y con las placas. Va como «published 3MF» de Orca (orca_published): desde Orca 2.5
//         abre con las placas hechas y conserva la impresora de la persona; en Bambu Studio y en Orca viejo entra como piezas con sus ajustes (falta «Organizar»).
//         NO se escribe project_settings.config: sin impresora dentro, esos programas pondrían una inventada en lugar de la de la persona.
//   prusa (PrusaSlicer): Metadata/Slic3r_PE_model.config, por pieza. Tampoco se escribe Slic3r_PE.config, por lo mismo.
// Formato comprobado en el código de OrcaSlicer 2.5.3 (bbs_3mf.cpp, Plater.cpp, PartPlate.cpp), Bambu Studio (los mismos) y PrusaSlicer 2.9.4 (3mf.cpp, MultipleBeds.cpp).
import { Zip } from './importconvzip.js?v=1';

const PLAN = 'impresion.json', rest = () => new Promise((r) => setTimeout(r)), enc = new TextEncoder(), dec = new TextDecoder();
export const LAYERS = [0.16, 0.2, 0.24];                         // con boquilla de 0,4
export const DEFAULTS = { prog: 'orca', layer: 0.2, brim: true };
const xml = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// ------------------------------------------------------------------ leer el ZIP
async function unzip(blob) {
  const b = new Uint8Array(await blob.arrayBuffer()), d = new DataView(b.buffer), out = [];
  let e = b.length - 22; while (e >= 0 && d.getUint32(e, true) !== 0x06054b50) e--;
  if (e < 0) throw new Error('ZIP incompleto');
  for (let i = 0, p = d.getUint32(e + 16, true), n = d.getUint16(e + 10, true); i < n; i++) {
    const how = d.getUint16(p + 10, true), size = d.getUint32(p + 20, true), nn = d.getUint16(p + 28, true), at = d.getUint32(p + 42, true);
    const from = at + 30 + d.getUint16(at + 26, true) + d.getUint16(at + 28, true), raw = b.subarray(from, from + size);
    out.push({ name: dec.decode(b.subarray(p + 46, p + 46 + nn)), read: async () => (how ? new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()) : raw) });
    p += 46 + nn + d.getUint16(p + 30, true) + d.getUint16(p + 32, true);
  }
  return out;
}

// ------------------------------------------------------------------ malla: los vértices iguales, una sola vez
export function weld(stl) {
  const d = new DataView(stl.buffer, stl.byteOffset, stl.byteLength), n = d.getUint32(80, true), T = new Uint32Array(3 * n), K = new Uint32Array(9 * n), F = new Float32Array(K.buffer);
  let cap = 1024; while (cap < 6 * n) cap *= 2;
  const H = new Int32Array(cap).fill(-1); let nv = 0;
  for (let t = 0; t < n; t++) for (let c = 0; c < 3; c++) {
    const o = 84 + 50 * t + 12 + 12 * c, x = d.getUint32(o, true), y = d.getUint32(o + 4, true), z = d.getUint32(o + 8, true);
    let h = (Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791)); h = (h ^ (h >>> 15)) & (cap - 1);
    for (;; h = (h + 1) & (cap - 1)) { const v = H[h]; if (v < 0) { H[h] = nv; K[3 * nv] = x; K[3 * nv + 1] = y; K[3 * nv + 2] = z; T[3 * t + c] = nv++; break; } if (K[3 * v] === x && K[3 * v + 1] === y && K[3 * v + 2] === z) { T[3 * t + c] = v; break; } }
  }
  return { V: F.slice(0, 3 * nv), T };
}
/* contorno convexo visto desde arriba, como distancia al centro en 64 direcciones: con eso se reparten las piezas en la cama (girar 45° es correr 8 sitios) */
const DIRS = 64, UX = Float64Array.from({ length: DIRS }, (_, k) => Math.cos(2 * Math.PI * k / DIRS)), UY = Float64Array.from({ length: DIRS }, (_, k) => Math.sin(2 * Math.PI * k / DIRS));
function outline({ V }) {
  const H = new Float64Array(DIRS).fill(-1e9), seen = new Set();
  for (let i = 0; i < V.length; i += 3) {
    const x = V[i], y = V[i + 1], k = Math.round(x * 10) * 65536 + Math.round(y * 10); if (seen.has(k)) continue; seen.add(k);      // (una pieza de pie repite el mismo contorno en cada capa)
    for (let d = 0; d < DIRS; d++) { const v = x * UX[d] + y * UY[d]; if (v > H[d]) H[d] = v; }
  }
  return H;
}
const span = (H) => [H[0] + H[DIRS / 2], H[DIRS / 4] + H[3 * DIRS / 4]], middle = (H) => [(H[0] - H[DIRS / 2]) / 2, (H[DIRS / 4] - H[3 * DIRS / 4]) / 2];

// ------------------------------------------------------------------ repartir en placas
const CELL = 2, GAP = 4, MAX_CM3 = 160;                          // mm por cuadro; mm entre piezas (además del borde); cm³ por placa: más o menos una noche
const FAMILY = ['wing', 'tail', 'ctl', 'body', 'gear', undefined];      // el ala con el ala, la cola con la cola…
const TURNS = [0, 90, 45, 135, 180, 270, 225, 315];
function shape(H0, turn, grow) {                                  // la pieza girada, en cuadros, con su margen: de cada fila, desde dónde hasta dónde
  const n = turn / 360 * DIRS, H = H0.map((_, d) => H0[(d - n + DIRS) % DIRS] + grow), x0 = -H[DIRS / 2], y0 = -H[3 * DIRS / 4], sx = H[0] - x0, sy = H[DIRS / 4] - y0;
  const w = Math.ceil(sx / CELL), h = Math.ceil(sy / CELL), rows = [];
  for (let j = 0; j < h; j++) {
    let a = 1e9, b = -1e9;
    for (const y of [y0 + j * CELL, y0 + (j + 0.5) * CELL, Math.min(y0 + (j + 1) * CELL, y0 + sy)]) {
      let lo = -1e9, hi = 1e9; for (let d = 0; d < DIRS; d++) { const u = UX[d]; if (u > 1e-9) hi = Math.min(hi, (H[d] - UY[d] * y) / u); else if (u < -1e-9) lo = Math.max(lo, (H[d] - UY[d] * y) / u); }
      if (lo <= hi) { a = Math.min(a, lo); b = Math.max(b, hi); }
    }
    if (a <= b) rows.push([j, Math.max(0, Math.floor((a - x0) / CELL)), Math.min(w - 1, Math.floor((b - x0) / CELL))]);
  }
  return { w, h, rows, turn, x0, y0, sx, sy };
}
class Bed {
  constructor(W, D) { this.W = W; this.D = D; this.w = Math.floor(W / CELL + 1e-6); this.d = Math.floor(D / CELL + 1e-6); this.g = new Uint8Array(this.w * this.d); this.items = []; this.cm3 = 0; if (W === 256 && D === 256) for (let j = 0; j < 14; j++) this.g.fill(1, j * this.w, j * this.w + 9); }      // (las Bambu X1 y P1 no imprimen en los 18 × 28 mm de la esquina)
  put(p, S) {
    let best = null;
    for (const s of S) {
      if (s.w > this.w || s.h > this.d) continue;
      for (let y = 0; y + s.h <= this.d; y += 2) {
        if (best && y + s.h >= best.top) break;
        let hit = false;
        for (let x = 0; x + s.w <= this.w; x += 2) {
          let ok = true; for (const [j, a, b] of s.rows) { const r = (y + j) * this.w + x; for (let i = a; i <= b; i++) if (this.g[r + i]) { ok = false; break; } if (!ok) break; }
          if (ok) { best = { s, x, y, top: y + s.h }; hit = true; break; }
        }
        if (hit) break;
      }
    }
    if (!best) return false;
    const { s, x, y } = best; for (const [j, a, b] of s.rows) this.g.fill(1, (y + j) * this.w + x + a, (y + j) * this.w + x + b + 1);
    this.items.push({ p, turn: s.turn, x: x * CELL - s.x0, y: y * CELL - s.y0, box: [x * CELL, y * CELL, x * CELL + s.sx, y * CELL + s.sy] }); this.cm3 += p.cm3; return true;
  }
  /* el conjunto, al centro de la cama */
  center() {
    const B = this.items.map((i) => i.box), dx = this.W / 2 - (Math.min(...B.map((b) => b[0])) + Math.max(...B.map((b) => b[2]))) / 2, dy = this.D / 2 - (Math.min(...B.map((b) => b[1])) + Math.max(...B.map((b) => b[3]))) / 2;
    for (const i of this.items) { i.x += dx; i.y += dy; } return this;
  }
}
/* P: [{H contorno, tall, cm3, h borde, first, m material, f no cabe}] → [Bed], la primera con las piezas de prueba */
export async function plates(P, [W, D]) {
  const kind = (p) => (p.m || '') + (p.tall > 120 ? 2 : p.tall > 50 ? 1 : 0), out = [];
  const groups = new Map([['first', P.filter((p) => p.first)]]);
  for (const p of P.filter((q) => !q.first).sort((a, b) => b.tall - a.tall)) { const k = kind(p); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(p); }
  for (const L of groups.values()) {
    const open = [];
    for (const p of L.sort((a, b) => { const A = span(a.H), B = span(b.H); return FAMILY.indexOf(KIND[a.g]) - FAMILY.indexOf(KIND[b.g]) || B[0] * B[1] - A[0] * A[1]; })) {
      const S = TURNS.map((t) => shape(p.H, t, (p.s && p.tall > 25 ? 14 : p.h) + GAP / 2));      // (los soportes en árbol se abren fuera de la pieza: medido, chocaban con la de al lado)
      const room = (b) => b.cm3 + p.cm3 <= MAX_CM3 && b.put(p, S);
      let bed = open.find(room) || (p.cm3 < 10 && !p.first && out.find((b) => !b.items.some((q) => q.p.first || q.p.m !== p.m) && room(b)));      // (una pieza chica no estrena placa si cabe en otra ya hecha)
      if (!bed) {
        bed = new Bed(W, D);
        if (!bed.put(p, S)) {                                    // tan grande que no queda sitio para el margen: sola y centrada, con el borde que quepa
          const [a, b] = span(p.H), room = Math.floor(Math.min(W - a, D - b) / 2 - 0.5); p.h = Math.max(0, Math.min(p.h, room));
          const [x, y] = middle(p.H);
          bed.items.push({ p, turn: 0, x: W / 2 - x, y: D / 2 - y, box: [0, 0, W, D] }); bed.cm3 = 1e9;
        }
        open.push(bed);
      }
      await rest();
    }
    out.push(...open);
  }
  return out.map((b) => b.center());
}

// ------------------------------------------------------------------ dónde pone cada programa sus camas
/* Orca y Bambu: en cuadrícula, de izquierda a derecha y hacia abajo, a 1,2 camas (PartPlateList::compute_origin) */
const orcaAt = (i, n, [W, D]) => { const c = Math.ceil(Math.sqrt(n)); return [(i % c) * W * 1.2, -Math.floor(i / c) * D * 1.2]; };
/* PrusaSlicer 2.9: en cuadrados crecientes (BedsGrid::index2grid_coords) y con otro hueco (MultipleBeds::bed_gap) */
export const PRUSA_BEDS = 9;
export function prusaAt(i, [W, D]) {
  const a = Math.ceil(Math.sqrt(i + 1)), k = i - (a - 1) * (a - 1), [x, y] = k < a - 1 ? [a - 1, k] : k === 2 * a - 2 ? [a - 1, a - 1] : [k - (a - 1), a - 1], gap = Math.min(100, Math.hypot(W, D) * 0.3);
  return [x * (W + gap), y * (D + gap)];
}

// ------------------------------------------------------------------ ajustes: las claves de cada programa
const shells = (mm, layer) => Math.max(2, Math.ceil(mm / layer - 1e-6));
const KEYS = {
  orca: (q, layer) => ({
    layer_height: layer, wall_loops: q.w, wall_generator: 'arachne', top_shell_layers: shells(q.t, layer), bottom_shell_layers: shells(q.b, layer), top_shell_thickness: 0, bottom_shell_thickness: 0,
    sparse_infill_density: q.r + '%', sparse_infill_pattern: q.r > 99 ? 'monotonic' : 'gyroid', seam_position: 'aligned', brim_type: q.h ? 'outer_only' : 'no_brim', brim_width: q.h, ...(q.h ? { brim_object_gap: 0.1 } : {}),
    enable_support: q.s, ...(q.s ? { support_type: 'tree(auto)', support_on_build_plate_only: 1, support_threshold_angle: 30 } : {}), ...(q.z ? { outer_wall_speed: q.z, inner_wall_speed: q.z } : {}),
  }),
  prusa: (q, layer) => ({
    layer_height: layer, perimeters: q.w, perimeter_generator: 'arachne', top_solid_layers: shells(q.t, layer), bottom_solid_layers: shells(q.b, layer), top_solid_min_thickness: 0, bottom_solid_min_thickness: 0,
    fill_density: q.r + '%', fill_pattern: q.r > 99 ? 'rectilinear' : 'gyroid', seam_position: 'aligned', brim_type: q.h ? 'outer_only' : 'no_brim', brim_width: q.h, ...(q.h ? { brim_separation: 0.1 } : {}),
    support_material: q.s, ...(q.s ? { support_material_auto: 1, support_material_buildplate_only: 1, support_material_style: 'organic' } : {}), ...(q.z ? { external_perimeter_speed: q.z, perimeter_speed: q.z } : {}),
  }),
};

// ------------------------------------------------------------------ escribir
const num = (v) => { const r = Math.round(v * 1e4) / 1e4; return r === 0 ? '0' : String(r); };
async function meshXml({ V, T }, out) {
  let s = '<mesh><vertices>\n';
  for (let i = 0; i < V.length; i += 3) { s += `<vertex x="${num(V[i])}" y="${num(V[i + 1])}" z="${num(V[i + 2])}"/>\n`; if (s.length > 1 << 20) { out.push(enc.encode(s)); s = ''; await rest(); } }
  s += '</vertices><triangles>\n';
  for (let i = 0; i < T.length; i += 3) { s += `<triangle v1="${T[i]}" v2="${T[i + 1]}" v3="${T[i + 2]}"/>\n`; if (s.length > 1 << 20) { out.push(enc.encode(s)); s = ''; await rest(); } }
  out.push(enc.encode(s + '</triangles></mesh>'));
}
const matrix = (turn, x, y) => { const a = turn * Math.PI / 180, c = +Math.cos(a).toFixed(9), s = +Math.sin(a).toFixed(9); return [c, s, 0, -s, c, 0, 0, 0, 1, x.toFixed(3), y.toFixed(3), 0].join(' ').replace(/-0(?= |$)/g, '0'); };
const TYPES = `<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n</Types>\n`;
const RELS = `<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n`;

/* un .3mf con estas placas. names: cómo se llama cada una */
async function write(prog, beds, bed, { layer, title, names, lw }) {
  const prusa = prog === 'prusa', out = [], meta = [['Title', title]], cfg = ['<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'], items = [], plate = [];
  if (prusa) meta.push(['slic3rpe:Version3mf', '1']);
  else {                                                         // el «published 3MF» de Orca: estos ajustes generales se ponen encima de los de la persona, y nada más
    const all = { layer_height: layer, ...(lw ? { reduce_crossing_wall: 1 } : {}) };
    meta.push(['orca_published', '1'], ['orca_published_keys', JSON.stringify(Object.keys(all))], ['orca_published_material_keys', '[]'], ['orca_published_config', Object.entries(all).map(([k, v]) => `${k} = ${v}\n`).join('')]);
  }
  out.push(enc.encode(`<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"${prusa ? ' xmlns:slic3rpe="http://schemas.slic3r.org/3mf/2017/06"' : ''}>\n${meta.map(([k, v]) => ` <metadata name="${k}">${xml(v)}</metadata>\n`).join('')} <resources>\n`));
  let id = 0;
  for (const [b, B] of beds.entries()) {
    const [ox, oy] = prusa ? prusaAt(b, bed) : orcaAt(b, beds.length, bed), here = [];
    for (const { p, turn, x, y } of B.items) {
      const mesh = p.mesh || weld(await p.read()), K = Object.entries(KEYS[prog](p, layer)), nt = mesh.T.length / 3, kv = (t, k, v) => `${t}<metadata ${prusa ? 'type="object" ' : ''}key="${k}" value="${xml(v)}"/>\n`;
      id++; out.push(enc.encode(`<object id="${id}" type="model">`)); await meshXml(mesh, out); out.push(enc.encode('</object>\n'));
      if (prusa) cfg.push(` <object id="${id}" instances_count="1">\n${[['name', p.name], ...K].map(([k, v]) => kv('  ', k, v)).join('')}  <volume firstid="0" lastid="${nt - 1}">\n   <metadata type="volume" key="name" value="${xml(p.name)}"/>\n   <metadata type="volume" key="volume_type" value="ModelPart"/>\n  </volume>\n </object>\n`);
      else {                                                     // en Orca y Bambu, la pieza es un objeto que contiene una malla
        const part = id++; out.push(enc.encode(`<object id="${id}" type="model"><components><component objectid="${part}"/></components></object>\n`));
        cfg.push(`  <object id="${id}">\n${[['name', p.name], ['extruder', 1], ...K].map(([k, v]) => kv('    ', k, v)).join('')}    <part id="${part}" subtype="normal_part">\n      <metadata key="name" value="${xml(p.name)}"/>\n      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n    </part>\n  </object>\n`);
      }
      items.push(`  <item objectid="${id}" transform="${matrix(turn, x + ox, y + oy)}" printable="1"/>\n`); here.push(id); await rest();
    }
    if (!prusa) plate.push(`  <plate>\n    <metadata key="plater_id" value="${b + 1}"/>\n    <metadata key="plater_name" value="${xml(names[b])}"/>\n    <metadata key="locked" value="false"/>\n${here.map((i) => `    <model_instance>\n      <metadata key="object_id" value="${i}"/>\n      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="${i}"/>\n    </model_instance>\n`).join('')}  </plate>\n`);
  }
  out.push(enc.encode(` </resources>\n <build>\n${items.join('')} </build>\n</model>\n`)); cfg.push(...plate, '</config>\n');
  const z = new Zip(); await z.add('[Content_Types].xml', TYPES); await z.add('_rels/.rels', RELS); await z.add('3D/3dmodel.model', new Uint8Array(await new Blob(out).arrayBuffer()));
  await z.add(prusa ? 'Metadata/Slic3r_PE_model.config' : 'Metadata/model_settings.config', cfg.join('')); return z.done();
}

// ------------------------------------------------------------------ todo junto
const WORDS = {
  es: { first: 'Prueba primero', plate: 'Placa', and: ' y ', small: 'Piezas pequeñas', wing: 'Ala', tail: 'Cola', body: 'Fuselaje', ctl: 'Mandos', gear: 'Tren', file: 'ABRE_ESTO', part: 'parte', list: 'PLACAS', many: 'Son {n} archivos, porque PrusaSlicer enseña 9 camas como mucho. Abre primero el que termina en «_1».' },
  en: { first: 'Print this first', plate: 'Plate', and: ' and ', small: 'Small parts', wing: 'Wing', tail: 'Tail', body: 'Fuselage', ctl: 'Control surfaces', gear: 'Landing gear', file: 'OPEN_THIS', part: 'part', list: 'PLATES', many: 'There are {n} files, because PrusaSlicer shows 9 beds at most. Open the one ending in “_1” first.' },
};
const KIND = { wing: 'wing', wing2: 'wing', wing3: 'wing', winglet: 'wing', htail: 'tail', vtail: 'tail', aileron: 'ctl', elevator: 'ctl', rudder: 'ctl', elevon: 'ctl', flap: 'ctl', flaperon: 'ctl', spoiler: 'ctl', gear: 'gear', wheel: 'gear', fuselage: 'body', canopy: 'body', cowl: 'body', hatch: 'body', nacelle: 'body', duct: 'body', pod: 'body', float: 'body' };
function nameOf(B, i, W) {
  if (B.items.some((q) => q.p.first)) return W.first;
  const C = {}; for (const { p } of B.items) { const k = p.tall < 50 && p.cm3 < 45 && KIND[p.g] !== 'gear' && KIND[p.g] !== 'ctl' ? 'small' : KIND[p.g] || 'small'; C[k] = (C[k] || 0) + p.cm3; }
  const L = Object.entries(C).sort((a, b) => b[1] - a[1]).slice(0, 2).filter((e, k, A) => !k || e[1] > 0.1 * A[0][1]).map((e, k) => (k ? W[e[0]].toLowerCase() : W[e[0]])), m = B.items[0].p.m; return L.join(W.and) + (m ? ` (${m.toUpperCase()})` : '');
}
const drop = (txt, L) => { const a = txt.indexOf(L.otro[0]), z = txt.indexOf(L.otro.at(-1), a); return a < 0 || z < 0 ? null : [txt.slice(0, a), txt.slice(z + L.otro.at(-1).length)]; };

export async function project(zip, { prog = DEFAULTS.prog, layer = DEFAULTS.layer, brim = DEFAULTS.brim, lang = 'es', bed = null } = {}) {
  const F = await unzip(zip), pf = F.find((f) => f.name === PLAN); if (!pf) return null;      // (sin plan: un ZIP de STEP o de una versión vieja; se baja tal cual)
  const pl = JSON.parse(dec.decode(await pf.read())), W = WORDS[lang] || WORDS.en, parts = F.filter((f) => /\.stl$/i.test(f.name)), others = F.filter((f) => f !== pf && !parts.includes(f)), z = new Zip();
  if (prog === 'otro') { for (const f of F) if (f !== pf) await z.add(f.name, await f.read()); return { blob: z.done(), files: [], plates: 0 }; }
  if (parts.length !== pl.piezas.length) throw new Error('el plan no es de estas piezas');
  const size = bed || pl.cama, P = [];
  for (const [i, q] of pl.piezas.entries()) {
    const mesh = weld(await parts[i].read()), H = outline(mesh); let tall = 0, vol = 0; const { V, T } = mesh;
    for (let k = 2; k < V.length; k += 3) if (V[k] > tall) tall = V[k];
    for (let t = 0; t < T.length; t += 3) { const a = 3 * T[t], b = 3 * T[t + 1], c = 3 * T[t + 2]; vol += V[a] * (V[b + 1] * V[c + 2] - V[b + 2] * V[c + 1]) - V[a + 1] * (V[b] * V[c + 2] - V[b + 2] * V[c]) + V[a + 2] * (V[b] * V[c + 1] - V[b + 1] * V[c]); }
    vol = Math.abs(vol) / 6000; const thin = q.k === 'hueca' || q.k === 'esqueleto';
    P.push({ ...q, h: brim ? q.h : 0, H, tall, cm3: thin ? vol : vol * Math.max(0.35, q.r / 100), first: pl.primero.includes(q.n), name: parts[i].name.replace(/\.stl$/i, '').replace(/_/g, ' '), read: parts[i].read }); await rest();
  }
  const beds = await plates(P, size), leeme = others.find((f) => /\.txt$/.test(f.name)), base = leeme ? (/^(?:Diseño|Design): (.+?)\r?$/m.exec(dec.decode(await leeme.read())) || [])[1] : '', title = base || 'RC plane';
  const slug = title.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^\w-]+/g, '_').replace(/^_+|_+$/g, '') || 'avion', names = beds.map((b, i) => nameOf(b, i, W)), seen = {}, files = [];
  [...names].forEach((n, i, all) => { seen[n] = (seen[n] || 0) + 1; if (all.indexOf(n) !== all.lastIndexOf(n)) names[i] = `${n} ${seen[n]}`; });
  const per = prog === 'prusa' ? PRUSA_BEDS : 36, chunks = Math.ceil(beds.length / per);       // (PrusaSlicer enseña 9 camas; Orca, 36)
  for (let c = 0; c < chunks; c++) {
    const f = `${W.file}_${slug}${chunks > 1 ? `_${W.part}_${c + 1}` : ''}.3mf`, B = beds.slice(c * per, (c + 1) * per);
    await z.add(f, new Uint8Array(await (await write(prog, B, size, { layer, title: slug.replace(/_/g, ' '), names: names.slice(c * per), lw: pl.mat === 'lwpla' })).arrayBuffer())); files.push(f);
  }
  for (const f of others) {
    let d = await f.read();
    if (/\.txt$/.test(f.name)) {
      let t = dec.decode(d); const cut = drop(t, pl.leeme), list = beds.map((b, i) => `   ${i + 1}. ${names[i]}: ${b.items.map((q) => q.p.name.slice(0, 2)).sort().join(', ')}`);
      if (cut) t = cut[0] + [...pl.leeme[prog], '', W.list, ...(chunks > 1 ? [`   ${W.many.replace('{n}', chunks)}`] : []), ...list].join('\r\n') + cut[1];
      d = enc.encode(t.replace(/(\d\d_[\w-]+)\.stl/g, '$1'));    // (aquí las piezas no son archivos sueltos: van dentro del .3mf con ese nombre)
    }
    await z.add(f.name, d);
  }
  return { blob: z.done(), files, plates: beds.length, names, beds };
}
