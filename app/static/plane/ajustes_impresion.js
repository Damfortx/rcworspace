// Taller de aviones RC — con qué ajustes se imprime cada pieza: UNA sola función, ajustesDe(pieza, d, info, medida). La usan la vista Cama (camas.js) y su renglón.
// De dónde salen, en este orden:
//   1. pieza.ajustes o pieza.info.ajustes, si el servidor los manda (mech3d/aircraft_3mf.settings(), la que decide el .3mf: mismos nombres, k w t b r h s);
//   2. si no (vista previa, o un servidor que aún no los manda), LAS MISMAS REGLAS de aircraft_3mf.settings() con lo que dicen la ficha de la pieza y su
//      malla ya colocada (medir()). Si cambian allí, se cambian aquí: es el único sitio de la página que las tiene.
//      FALTA una: los soportes por un trozo que nace en el aire (born() de allí, que mira capa a capa). Sólo se arregla mandando info.ajustes.
// La altura de capa y «sin borde» los elige la persona (impresion.js los guarda en mech3d.plane.print).
const SUP = new Set(['wing', 'wing2', 'wing3', 'htail', 'vtail']);
const HUECAS = new Set(['fuselage', 'hatch', 'canopy', 'cowl', 'nacelle', 'duct', 'float', 'pod']);       // cuerpos de pared fina
const CASCARA = new Set(['canopy', 'cowl', 'nacelle', 'duct']);             // cáscaras sin tabiques: con una lengüeta que nace en el aire, llevan soportes (allí > 10 mm², pero su muestreo cuenta el doble en trozos tan pequeños)
const MACIZAS = /_key$|^motor_mount$|^intake_grid$|^headrest$/;
const CARGA = /_key$|^(gear_block|motor_mount|tail_mount|boom_mount|tail_skid|skid_|float_leg|tipstrut|strut|cabane|servo_tray)/;   // lo que lleva carga: una pared más
export const LINEA = 0.42;                                                  // ancho de una línea de plástico (boquilla de 0,4)

export function gustos() {
  let v = null; try { v = JSON.parse(localStorage.getItem('mech3d.plane.print')); } catch { /* sin permiso o roto */ }
  const c = v && +v.layer; return { capa: c >= 0.08 && c <= 0.32 ? c : 0.2, borde: !(v && v.brim === false) };
}

/* la pared de una pieza hueca (mm), o null si no lo es. Con las piezas de verdad la dice el servidor (info.wall) */
export function paredDe(p, d) {
  const id = p.id || '', g = p.group;
  if (p.info) return p.info.wall > 0 ? +p.info.wall : null;
  if (MACIZAS.test(id)) return null;
  if (SUP.has(p.kind)) { const s = (d[p.kind] || {}).structure || {}; return s.mode === 'shell' || s.mode === 'geodesic' ? +s.wall || 0.8 : null; }
  if (/^spat_/.test(id)) return +p.wall || 1.2;
  if (!HUECAS.has(g)) return null;
  const f = d.fuselage || {}, casco = g === 'fuselage' || g === 'hatch';
  if (casco && f.kind === 'profile') return null;
  if (g === 'pod') return +(d.pod || {}).wall || 1.2;
  return (casco ? 0 : +p.wall) || +f.wall || 1.2;
}

/* de la malla ya colocada (z = 0 es la cama), en mm² y mm, lo mismo que aircraft_3mf.measure(): lo que toca, lo que queda en voladizo visto desde la cama,
   de eso lo que es techo plano, la sombra y el alto. canto: mm² de más que tocan (la pared de una hoja abierta) */
export function medir({ pos, idx }, canto = 0) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, alto = 0, toca = canto;
  for (let k = 0; k < idx.length; k++) { const o = 3 * idx[k], x = pos[o], y = pos[o + 1], z = pos[o + 2]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; if (z > alto) alto = z; }
  const nx = Math.max(1, Math.ceil(x1 - x0)), ny = Math.max(1, Math.ceil(y1 - y0)), Z = new Float32Array(nx * ny).fill(Infinity), N = new Float32Array(nx * ny);
  for (let t = 0; t < idx.length; t += 3) {
    const a = 3 * idx[t], b = 3 * idx[t + 1], c = 3 * idx[t + 2], ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2], vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
    const n2 = ux * vy - uy * vx; if (n2 >= -1e-9) continue; const nz = n2 / Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, n2); if (nz > -1e-3) continue;
    if (nz < -0.5 && Math.max(pos[a + 2], pos[b + 2], pos[c + 2]) < 0.3) toca -= n2 / 2;
    const i0 = Math.max(0, Math.ceil(Math.min(pos[a], pos[b], pos[c]) - x0 - 0.5)), i1 = Math.min(nx - 1, Math.floor(Math.max(pos[a], pos[b], pos[c]) - x0 - 0.5)), j0 = Math.max(0, Math.ceil(Math.min(pos[a + 1], pos[b + 1], pos[c + 1]) - y0 - 0.5)), j1 = Math.min(ny - 1, Math.floor(Math.max(pos[a + 1], pos[b + 1], pos[c + 1]) - y0 - 0.5));
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const px = x0 + i + 0.5 - pos[a], py = y0 + j + 0.5 - pos[a + 1], r = (px * vy - py * vx) / n2, s = (ux * py - uy * px) / n2; if (r < 0 || s < 0 || r + s > 1) continue;
      const z = pos[a + 2] + r * uz + s * vz, o = j * nx + i; if (z < Z[o]) { Z[o] = z; N[o] = nz; }
    }
  }
  let aire = 0, techo = 0, sombra = 0; for (let o = 0; o < Z.length; o++) if (Z[o] < Infinity) { sombra++; if (Z[o] > 1) { if (N[o] < -0.766) aire++; if (N[o] < -0.97) techo++; } }
  return { toca, aire, techo, sombra: Math.max(1, sombra), alto, abierta: canto > 0 };
}

/* las reglas: k clase · w paredes · t, b mm cerrados arriba y abajo · r % de relleno · h mm de borde · s soportes */
function reglas(p, d, info, m) {
  const id = p.id || '', g = p.group, si = p.info || {}, dicho = `${si.orientation || (info && info.orientation) || ''} ${(si.notes || p.notes || (info && info.notes) || []).join(' ')}`;
  const q = /^horn_/.test(id) ? { k: 'maciza', w: 3, t: 0.8, b: 0.8, r: 100 } : id === 'gear_leg' ? { k: 'fuerte', w: 6, t: 1.2, b: 1.2, r: 40 }
    : CARGA.test(id) ? { k: 'fuerte', w: 3, t: 0.8, b: 0.8, r: 15 } : g === 'wheel' ? { k: 'rueda', w: 2, t: 0.8, b: 0.8, r: 15 } : paredDe(p, d) != null ? { k: 'hueca', w: Math.min(8, Math.max(2, Math.round(paredDe(p, d) / 0.4 - 0.1))), t: 0.6, b: 0.6, r: 15 }
      : (si.structure || ((d[p.kind] || {}).structure || {}).mode) === 'skeleton' ? { k: 'esqueleto', w: 2, t: 0.8, b: 0.8, r: 15 } : { k: 'maciza', w: 2, t: 0.8, b: 0.8, r: 15 };
  if (!m) return { ...q, s: null, h: null };                              // sin medir la malla no se sabe si lleva borde o soportes
  const fina = q.k === 'hueca' || q.k === 'esqueleto', inglete = dicho.includes('inglete');      // (de pie sobre un inglete: nace inclinada)
  q.s = m.alto > 3 && (m.toca < Math.max(6, 0.12 * m.alto) || (dicho.includes('ponle soportes') && (!inglete || m.aire > 150)) || (!fina && m.aire > 200 && m.aire > 0.25 * m.sombra) || (g === 'fuselage' && m.techo > 3500) || (CASCARA.has(g) && m.techo > (/^canopy/.test(id) ? 40 : 5))) ? 1 : 0;
  // (vista previa: las piezas de verdad llevan un pie que aquí no está; si la malla pide soportes y la ficha no, no se sabe: no se dice ni se dibujan)
  if (q.s && !p.info && !dicho.includes('ponle soportes')) q.s = null;
  q.h = inglete ? 8 : q.s || (m.alto >= 40 && m.toca < 6 * m.alto) ? 5 : 0;
  if (!p.info && (!m.abierta || p.kind === 'vtail')) q.h = null;          // (ni si lleva borde: eso sólo se sabe de los trozos de ala y de cuerpo que van de pie)
  return q;
}

/* → {clase, hueca, pared (mm o null), capa (mm), paredes, relleno (0–1), patron, techo, suelo (capas macizas), borde (mm), soportes (sí/no)}; borde y soportes, null = no se sabe */
export function ajustesDe(p, d, info = null, medida = null) {
  const srv = p.ajustes || (p.info && p.info.ajustes), q = srv && srv.w ? srv : reglas(p, d, info, medida), G = gustos(), pared = paredDe(p, d);
  const capas = (mm) => Math.max(2, Math.ceil(mm / G.capa - 1e-6));
  return {
    clase: q.k, hueca: q.k === 'hueca' || p.group === 'pod', pared, capa: G.capa, paredes: +q.w, relleno: q.r / 100, patron: q.r > 99 ? 'lineas' : 'giroide', techo: capas(q.t), suelo: capas(q.b),
    borde: q.h == null ? null : G.borde ? +q.h : 0, soportes: q.s == null ? null : !!+q.s,
  };
}
export const pideMedida = (p) => !(p.ajustes || (p.info && p.info.ajustes));

/* lo que hay que saber de una pieza, en trozos: ['Hueca', '2 paredes', 'sin soportes', '34 g', 'aprox. 1 h 10 min'] */
export function renglonDe(a, info, fmt, fmtMin) {
  const L = [a.hueca ? 'Hueca' : a.clase === 'esqueleto' ? 'En esqueleto' : 'Maciza',        // (la cápsula es un cajón de pared fina, aunque su clase de impresión sea «maciza»)
     `${fmt(a.paredes)} paredes`];
  if (!a.hueca) L.push(`${fmt(a.relleno * 100)} % de relleno`);
  if (a.borde > 0) L.push(`borde de ${fmt(a.borde)} mm`);
  if (a.soportes != null) L.push(a.soportes ? 'con soportes' : 'sin soportes');
  if (info && info.mass_g > 0) L.push(`${info.estimated && info.estimated.mass ? 'aprox. ' : ''}${fmt(info.mass_g, info.mass_g < 10 ? 1 : 0)} g`);
  if (info && info.print_min > 0) L.push(`aprox. ${fmtMin(info.print_min)}`);
  return L;
}
