// Taller de aviones RC — superficies de mando como lista (wing.controls), huecos de servo, tipos de refuerzo y de larguero.
// Anexo 3 §A (lado página). Sin DOM ni three.js (se prueba con node) y sin imports (así nadie crea ciclos con este módulo).
// Funciones «limpias» que cambian el diseño en su sitio y devuelven {ok, msg, id?}: las usan los paneles, el menú de clic derecho
// (ctxmenu.js / props.js) y window.plane. El deshacer lo pone quien llama (plane.js hace commit() después).

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const num = (v, d = 0) => (v !== null && v !== '' && Number.isFinite(+v) ? +v : d);
const r3 = (v) => Math.round(v * 1000) / 1000;
const isFW = (d) => !!d && d.type === 'flying_wing';
const pct = (v) => `${Math.round(v * 100)} %`;

// ------------------------------------------------------------------ tipos de mando (color = el de la vista previa)
export const CTRL_TYPES = {
  aileron: { label: 'Alerón', plural: 'Alerones', group: 'aileron', color: 0xf29a3b, te: true, icon: '↕',
    help: 'Alabea (inclina) el avión para girar: uno sube y el otro baja.' },
  flap: { label: 'Flap', plural: 'Flaps', group: 'flap', color: 0x9b8cf5, te: true, icon: '⤓',
    help: 'Bajan los dos a la vez: más sustentación para despegar y aterrizar más despacio.' },
  flaperon: { label: 'Flaperón', plural: 'Flaperones', group: 'flaperon', color: 0xe86fa6, te: true, icon: '⇅',
    help: 'Alerón y flap en uno (la emisora mezcla las dos cosas). Mismo hueco que un alerón.' },
  elevon: { label: 'Elevón', plural: 'Elevones', group: 'elevon', color: 0xff8a5c, te: true, icon: '⤡',
    help: 'Alerón + elevador del ala volante (activa la mezcla ELEVON / DELTA en la emisora).' },
  elevator: { label: 'Elevador', plural: 'Elevadores', group: 'elevator', color: 0xf29a3b, te: true, icon: '⇅',   // (sólo en la alita de un canard o en el ala trasera de un tándem)
    help: 'Sube y baja el morro.' },
  spoiler: { label: 'Spoiler', plural: 'Spoilers', group: 'spoiler', color: 0xc3e65a, te: false, icon: '⊓',
    help: 'Tapa en la parte de arriba del ala que se levanta para frenar y bajar sin ganar velocidad (veleros).' },
};
export const CTRL_ORDER = ['aileron', 'flap', 'flaperon', 'elevon', 'spoiler'];
export const CTRL_GROUPS = new Set(CTRL_ORDER.map((t) => CTRL_TYPES[t].group).concat(['elevator', 'rudder']));
export const ctrlHex = (type) => '#' + ((CTRL_TYPES[type] || CTRL_TYPES.aileron).color).toString(16).padStart(6, '0');
// tipos que se ofrecen al agregar (el elevón sólo en ala volante)
export const typesFor = (d) => CTRL_ORDER.filter((t) => t !== 'elevon' || isFW(d) || !!(d && d.tail && d.tail.type === 'none'));   // (también en un delta sin cola)
export const SPOILER_W = 0.15;                   // el spoiler va de `hinge` a `hinge + 0.15` de la cuerda (en el extradós)

// ------------------------------------------------------------------ servos (anexo 3 §A.2): largo × ancho × alto (mm) + holgura
export const SERVOS = {
  '9g': { label: '9 g', dims: [23, 12.5, 22.5], ears: null, g: 9 },
  '5g': { label: '5 g', dims: [18.5, 8.5, 16], ears: null, g: 5 },
  mg90: { label: 'MG90', dims: [23, 12.5, 22.5], ears: 32, g: 13 },
};
export const SERVO_CLEAR = 0.3;
export const SERVO_DEFAULT = { on: false, size: '9g', at: 0.5 };   // (como ctrlmodel.js: el hueco se pide aparte, «Hueco para servo»)
// los de «Servos y mandos», para el hueco de los que ya están puestos: nombre, largo, ancho, alto, largo con orejas, grosor y altura de las orejas, eje (desde el centro), alto del eje, ancho y
// grosor del brazo. Son los de data/servos.json (test_servo_hueco.py comprueba que sigan iguales)
const SV_T = { '3.7g': ['3,7 g', 20, 8.6, 17, 28, 1.5, 11.5, 5, 4.5, 4, 1.4], '5g': ['5 g', 18.5, 8.5, 16, 27, 1.5, 10.5, 4.6, 4.5, 4.2, 1.5], '9g': ['9 g', 23, 12.5, 22.5, 32, 2.2, 15.8, 5.9, 5, 4.6, 1.6],
  '9g_metal': ['9 g metal', 23, 12.5, 22.5, 32, 2.2, 15.8, 5.9, 5, 4.6, 1.6], '12g': ['12 g', 23.2, 12.6, 25.5, 33, 2.2, 17.5, 5.9, 5, 5, 1.8], '17g': ['17 g', 29, 13, 30, 40, 2.5, 20.5, 7.5, 5.5, 5.5, 2],
  'std': ['estándar 40 g', 40, 20, 38, 54, 2.8, 27.5, 10, 7, 6.5, 2.4], '8mm': ['plano de 8 mm', 23.5, 8, 16.8, 23.5, 1.5, 11, 6, 4.5, 4.6, 1.6] };
export const servoT = (size) => { const [short, L, W, H, ears, ear_t, ear_z, shaft_off, shaft_h, arm_w, arm_t] = SV_T[size] || SV_T['9g']; return { short, L, W, H, ears, ear_t, ear_z, shaft_off, shaft_h, arm_w, arm_t }; };
// medidas del bolsillo (como el servidor): largo L a lo largo de la envergadura, ancho W a lo largo de la cuerda y alto H hacia
// dentro del ala (hondo; se limita al espesor que haya), todo + 0,3 mm de holgura
export function servoPocketSize(size) {
  const t = SERVOS[size] ? null : SV_T[size]; if (t) return { span: t[1] + SERVO_CLEAR, chord: t[2] + SERVO_CLEAR, depth: t[3] + SERVO_CLEAR, ears: t[4] + SERVO_CLEAR, label: t[0] };
  const S = SERVOS[size] || SERVOS['9g'], [L, W, H] = S.dims;
  return { span: L + SERVO_CLEAR, chord: W + SERVO_CLEAR, depth: H + SERVO_CLEAR, ears: S.ears ? S.ears + SERVO_CLEAR : null, label: S.label };
}

// ------------------------------------------------------------------ valores por defecto de cada tipo al agregar
const ADD_DEF = {
  aileron: { len: 0.45, hinge: 0.75, prefer: 1, side: 'out' },          // (mismos valores que ctrlmodel.js del menú de clic derecho)
  flap: { len: 0.32, hinge: 0.72, prefer: 0, side: 'in' },
  flaperon: { len: 0.6, hinge: 0.75, prefer: 0.5, side: 'mid' },
  elevon: { len: 0.75, hinge: 0.78, prefer: 1, side: 'out' },
  spoiler: { len: 0.25, hinge: 0.35, prefer: 0.5, side: 'mid' },
};
export const defaultType = (d) => (isFW(d) ? 'elevon' : 'aileron');

// tipo de bisagra: «auto» (varilla de la medida que quepa) si no se ha elegido ninguna (hinge_opts de mech3d/aircraft_mandos.py)
export const PIN_DS = [1, 1.5, 2, 3];
export function hingeOpts(c) {
  const k = c && c.hinge_kind;
  if (k === 'ca' || k === 'tape') return { hinge_kind: k };
  const v = c ? clamp(num(c.pin_d, k === 'pin' ? 2 : 0), 0, 5) : 0;
  if (!(v >= 1)) return { hinge_kind: 'auto' };                    // (menos de 1 = «Automática»; un enlace compartido lo trae como 0,5)
  return { hinge_kind: 'pin', pin_d: PIN_DS.reduce((a, q) => (Math.abs(q - v) < Math.abs(a - v) ? q : a), PIN_DS[0]) };
}
// centro del servo a lo largo de la cuerda (fracción); sin él, automático. Y cómo va: pose = 'flat' (acostado) | 'up' (de pie, también si falta); flip = el eje mira hacia delante
export const servoOpts = (s) => ({ ...(s && s.xc != null && s.xc !== '' && Number.isFinite(+s.xc) ? { xc: clamp(+s.xc, 0.15, 0.7) } : {}), ...(s && (s.pose === 'flat' || s.pose === 'up') ? { pose: s.pose, ...(s.pose === 'flat' && s.flip ? { flip: true } : {}) } : {}) });
// servo (como _servo del servidor): sin objeto → apagado; con objeto, «on» por defecto encendido
function normServo(s) {
  if (!s || typeof s !== 'object') return { ...SERVO_DEFAULT };
  return { on: s.on == null ? true : !!s.on, size: SERVOS[s.size] ? s.size : '9g', at: clamp(num(s.at, 0.5), 0, 1), ...servoOpts(s) };
}
// mando limpio con los mismos límites que normalize() del servidor (aircraft_ctx.py); no cambia el original.
// legacy = sale de ailerons / elevons: conserva chord_mm (con la lista el servidor usa sólo la fracción de bisagra)
export function normControl(c, i = 0, fw = false, legacy = false) {
  c = c && typeof c === 'object' ? c : {};
  const type = CTRL_TYPES[c.type] ? c.type : fw ? 'elevon' : 'aileron', sp = type === 'spoiler';
  const id = String(c.id == null ? '' : c.id).replace(/[^\w\-]/g, '').slice(0, 24) || `c${i + 1}`;
  const out = {
    id, type, start: clamp(num(c.start, 0.45), 0, 0.95), end: clamp(num(c.end, 0.95), 0.05, 1),
    hinge: sp ? clamp(num(c.hinge, 0.4), 0.2, 0.6) : clamp(num(c.hinge, 0.75), 0.4, 0.95),
    gap: clamp(num(c.gap, 0.8), 0.1, 5), servo: normServo(c.servo), chord_mm: null, ...(sp ? {} : hingeOpts(c)),
  };
  if (legacy) {                                                   // (los límites de siempre de ailerons / elevons)
    out.start = clamp(num(c.start, 0.45), 0, 1); out.end = clamp(num(c.end, 0.95), 0, 1);
    out.hinge = clamp(+c.hinge || (fw ? 0.78 : 0.75), 0.05, 0.98); out.gap = num(c.gap, 0);
    const cmm = c.chord_mm;
    out.chord_mm = cmm != null && Number.isFinite(+cmm) && +cmm > 0 ? +cmm : null;
    out.legacy = true;
  }
  return out;
}
// mínimo 5 % de largo, como el servidor
function minLen(c) {
  if (c.end < c.start + 0.05) { c.end = Math.min(1, c.start + 0.05); c.start = Math.min(c.start, c.end - 0.05); }
  return c;
}
const MAX_CTRL = 8;

// mandos SIN la lista: el que sale de wing.ailerons (clásico) o wing.elevons (ala volante), si está «on»
export function legacyControls(d) {
  const w = (d && d.wing) || {}, fw = isFW(d), src = fw ? w.elevons : w.ailerons;
  if (!src || !src.on) return [];
  return [normControl({ id: 'c1', type: fw ? 'elevon' : 'aileron', start: src.start, end: src.end, hinge: src.hinge, gap: src.gap, chord_mm: fw ? src.chord_mm : null, servo: src.servo, ...hingeOpts(src) }, 0, fw, true)];
}
export const hasList = (d) => !!(d && d.wing && Array.isArray(d.wing.controls));
/* Los mandos del ala, limpios (como los ve el servidor): wing.controls (máx. 8) o, sin lista, el de ailerons / elevons.
   (Sin lista el diseño sigue EXACTAMENTE como antes; la lista se crea sólo al agregar, quitar o cambiar de tipo un mando.) */
export function controlsOf(d) {
  if (!hasList(d)) return legacyControls(d);
  const w = d.wing, fw = isFW(d), b2 = num(w.span, 1000) / 2, seen = new Set();
  let lo = 0, hi = 1;
  if (fw) {
    const k = w.kink;
    if (k && k.on && +k.y > 0) lo = +k.y / b2;                        // los mandos traseros van en el tramo exterior
    if (d.winglets && d.winglets.on) hi = 1 - 3 / b2;                 // ≥ 3 mm de holgura con la deriva
  }
  return w.controls.slice(0, MAX_CTRL).map((c, i) => [c, i]).filter(([c]) => c && typeof c === 'object').map(([c, i]) => {
    const n = normControl(c, i, fw);
    while (seen.has(n.id)) n.id = `${n.id}_${i + 1}`;
    seen.add(n.id);
    if (n.type !== 'spoiler') { n.start = Math.max(n.start, lo); n.end = Math.min(n.end, hi); }
    return minLen(n);
  });
}
// ruta de los campos del mando i en el diseño (para los paneles): la lista o, sin lista, ailerons / elevons
export const ctrlBase = (d, i) => (hasList(d) ? `wing.controls.${i}` : isFW(d) ? 'wing.elevons' : 'wing.ailerons');
// cuerda del ala en la estación y (mm), con el quiebro del ala volante
function chordY(d, y) {
  const w = d.wing, b2 = num(w.span, 1000) / 2, cr = num(w.root_chord, 200), ct = num(w.tip_chord, 140), k = w.kink;
  if (isFW(d) && k && k.on && +k.y > 0 && +k.y < b2 - 20) return y <= +k.y ? cr + (num(k.chord, cr) - cr) * y / +k.y : num(k.chord, cr) + (ct - num(k.chord, cr)) * (y - +k.y) / (b2 - +k.y);
  return cr + (ct - cr) * clamp(y / b2, 0, 1);
}
// crea la lista (si aún no existe) a partir de ailerons / elevons y devuelve la lista viva del diseño
export function ensureControls(d) {
  if (!d || !d.wing) return [];
  if (hasList(d)) return d.wing.controls;
  const b2 = num(d.wing.span, 1000) / 2;
  d.wing.controls = legacyControls(d).map((c) => {
    const o = { id: 'c1', type: c.type, start: r3(clamp(c.start, 0, 0.95)), end: r3(clamp(c.end, 0.05, 1)), hinge: c.hinge, gap: Math.max(0.1, c.gap), servo: { ...c.servo }, ...hingeOpts(c) };
    if (c.chord_mm) o.hinge = r3(clamp(1 - c.chord_mm / chordY(d, (c.start + c.end) / 2 * b2), 0.4, 0.95));   // cuerda constante → bisagra media
    return o;
  });
  return d.wing.controls;
}
const newId = (list) => { let k = 1; const ids = new Set(list.map((c) => c && c.id)); while (ids.has('c' + k)) k++; return 'c' + k; };
const find = (list, id) => {
  if (id === 'ailerons' || id === 'elevons') return list.length ? 0 : -1;
  if (typeof id === 'number' || /^\d+$/.test(String(id))) { const i = +id; if (list[i]) return i; }
  return list.findIndex((c) => c && c.id === String(id));
};
const grpOf = (type) => (type === 'spoiler' ? 'spoiler' : 'trail');

// ------------------------------------------------------------------ solapes: dos mandos traseros (o dos spoilers) no comparten tramo
/* (como wing_controls del servidor, en fracciones y sin el fuselaje): el que va después en la lista se recorta a su mayor trozo libre;
   si queda en menos de 30 mm no se hace. → [{...control, s, e (fracciones finales), trimmed, dropped, why, with}] */
export function resolveControls(d) {
  const list = controlsOf(d), b2 = num(((d || {}).wing || {}).span, 1000) / 2, taken = { trail: [], spoiler: [] }, out = [];
  for (const c of list) {
    const r = { ...c, s: c.start, e: c.end, trimmed: false, dropped: false, why: null, with: null }, T = taken[grpOf(c.type)];
    let parts = [[c.start, c.end]];
    for (const t of T) {
      const next = [];
      for (const [a, b] of parts) {
        if (b <= t.s + 1e-9 || a >= t.e - 1e-9) { next.push([a, b]); continue; }
        r.with = r.with || t;
        if (a < t.s) next.push([a, t.s]);
        if (b > t.e) next.push([t.e, b]);
      }
      parts = next;
    }
    const best = parts.length ? parts.reduce((m, p) => (p[1] - p[0] > m[1] - m[0] ? p : m), parts[0]) : null;
    if (!best || (best[1] - best[0]) * b2 < 30 - 1e-6) { r.dropped = true; r.why = r.with ? 'overlap' : 'short'; out.push(r); continue; }
    if (Math.abs(best[0] - c.start) > 1e-9 || Math.abs(best[1] - c.end) > 1e-9) { r.trimmed = true; r.why = 'overlap'; }
    r.s = best[0]; r.e = best[1];
    T.push(r);
    out.push(r);
  }
  return out;
}
const nameOf = (c, list) => {
  const T = CTRL_TYPES[c.type], same = list.filter((x) => x.type === c.type);
  return same.length > 1 ? `${T.label} ${same.indexOf(c) + 1}` : T.label;
};
export const controlName = (d, id) => { const L = controlsOf(d), i = find(L, id); return i < 0 ? '' : nameOf(L[i], L); };

/* Avisos de la lista para «Datos de vuelo»: [{id, lvl 'r'|'y'|'i', msg}]
   C1 = flap en ala volante · C2 = mandos solapados (se recorta / no se hace) · C3 = final antes que el comienzo · C4 = elevón en un avión con cola */
export function controlIssues(d) {
  const out = [], R = resolveControls(d), L = controlsOf(d), raw = hasList(d) ? d.wing.controls : [];
  const nm = (id) => { const c = L.find((x) => x.id === id); return c ? nameOf(c, L) : id; };
  L.forEach((c, i) => {
    const rc = raw[i];
    if (rc && Number.isFinite(+rc.start) && Number.isFinite(+rc.end) && +rc.end <= +rc.start + 1e-9) out.push({ id: 'C3', lvl: 'y', msg: `«${nm(c.id)}»: el final (${pct(+rc.end)}) tiene que estar más hacia la punta que el comienzo (${pct(+rc.start)}).` });
  });
  for (const r of R) {
    if (r.dropped && r.why === 'overlap') out.push({ id: 'C2', lvl: 'y', msg: `«${nm(r.id)}» cae encima de «${nm(r.with.id)}»: dos mandos ${r.type === 'spoiler' ? 'spoiler' : 'del borde de fuga'} no pueden ocupar el mismo tramo, así que no se hará. Muévelo a un tramo libre.` });
    else if (r.trimmed) out.push({ id: 'C2', lvl: 'y', msg: `«${nm(r.id)}» se solapa con «${nm(r.with.id)}»: se recorta a ${pct(r.s)}–${pct(r.e)} de la semiala.` });
  }
  if (isFW(d) && L.some((c) => c.type === 'flap')) {
    out.push({ id: 'C1', lvl: 'y', msg: 'Flap en un ala volante: al bajarlo cambia el equilibrio (el ala pica el morro) y no hay cola que lo compense. Úsalo con muy poco recorrido o cámbialo por elevón.' });
  }
  if (!isFW(d) && L.some((c) => c.type === 'elevon')) out.push({ id: 'C4', lvl: 'i', msg: 'Los elevones son para alas volantes: en un avión con cola usa alerones (se construye igual que un alerón).' });
  return out;
}

// ------------------------------------------------------------------ tramos libres de la semiala (fracciones)
// dónde puede ir un mando: fuera del fuselaje (clásico) o del quiebro / hueco de la hélice (ala volante) y antes de las derivas de punta
export function spanRoom(d, gap = 0.8) {
  const w = (d && d.wing) || {}, b2 = num(w.span, 1000) / 2;
  let lo = 0, hi = b2;
  if (isFW(d)) {
    const k = w.kink, m = d.motor || {};
    if (k && k.on && +k.y > 0 && +k.y < b2 - 20) lo = Math.max(lo, +k.y);
    if (m.mount === 'pusher') lo = Math.max(lo, num(m.prop_d, 127) / 2 + 8 + gap + 2);
    if (d.winglets && d.winglets.on) hi = b2 - 3;
  } else if (d && d.fuselage && d.fuselage.on) lo = num(d.fuselage.width, 70) / 2 + 1.5 * gap;
  return { lo: clamp(lo / b2, 0, 1), hi: clamp(hi / b2, 0, 1), b2 };
}
/* huecos libres [a, b] (≥ 30 mm, con gap + 2 mm de separación a los vecinos) para un mando de tipo `type` (los traseros sólo
   chocan con los traseros y los spoilers con los spoilers); exceptId = el mando que se está moviendo (y da el tipo si no se pasa) */
export function freeGaps(d, exceptId = null, type = null) {
  const R = spanRoom(d), m = 2.8 / R.b2, res = resolveControls(d);
  if (!type) { const c = exceptId != null ? res.find((x) => x.id === exceptId) : null; type = c ? c.type : 'aileron'; }
  const g = grpOf(type);
  const busy = res.filter((r) => !r.dropped && r.id !== exceptId && grpOf(r.type) === g).map((r) => [r.s - m, r.e + m]).sort((p, q) => p[0] - q[0]);
  const lo = g === 'spoiler' && isFW(d) ? 0 : R.lo, hi = g === 'spoiler' ? 1 : R.hi;
  const out = [];
  let x = lo;
  for (const [s, e] of busy) { if (s > x) out.push([x, Math.min(s, hi)]); x = Math.max(x, e); if (x >= hi) break; }
  if (x < hi) out.push([x, hi]);
  return out.filter(([a, b]) => (b - a) * R.b2 >= 30);
}
// mando que ocupa la fracción u de la semiala (para el clic derecho sobre un mando) → id o null (primero los traseros)
export function controlAt(d, u) {
  const res = resolveControls(d).filter((c) => !c.dropped && u >= c.s - 1e-6 && u <= c.e + 1e-6);
  const r = res.find((c) => c.type !== 'spoiler') || res[0];
  return r ? r.id : null;
}

// coloca un tramo de largo `len` lo más cerca posible de `near` dentro de los huecos libres → [s, e] o null
function placeIn(gaps, len, near, side) {
  let best = null;
  for (const [a, b] of gaps) {
    const l = Math.min(len, b - a);
    let s = clamp(near - l / 2, a, b - l);
    if (side === 'out' && near >= b - 1e-6) s = b - l;
    if (side === 'in' && near <= a + 1e-6) s = a;
    const dist = Math.abs(s + l / 2 - near) - l * 0.25;     // preferir huecos grandes a igual distancia
    if (!best || dist < best.dist) best = { s, e: s + l, dist };
  }
  return best ? [r3(best.s), r3(best.e)] : null;
}
// con un tramo pedido [s, e]: el hueco libre que más se solapa (o el más cercano) y recortado a él
function clipTo(gaps, s, e) {
  let best = null, ov = -Infinity;
  for (const [a, b] of gaps) { const o = Math.min(e, b) - Math.max(s, a); if (o > ov) { ov = o; best = [a, b]; } }
  if (ov <= 0) return placeIn(gaps, e - s, (s + e) / 2, null);
  return [r3(Math.max(s, best[0])), r3(Math.min(e, best[1]))];
}

/* Agregar un mando. type: aileron|flap|flaperon|elevon|spoiler. start/end (fracciones de la semiala, opcionales):
   - los dos → se usa ese tramo (recortado al hueco libre más cercano);
   - sólo start → «cerca de aquí» (p. ej. donde se hizo clic): se pone con su largo normal en el tramo libre más cercano;
   - ninguno → el sitio típico del tipo (alerón y elevón hacia la punta, flap junto al centro, spoiler en medio).
   → {ok, id, control, msg} */
export function addControl(d, type, start = null, end = null, props = null) {
  type = CTRL_TYPES[type] ? type : defaultType(d);
  if (controlsOf(d).length >= MAX_CTRL) return { ok: false, msg: `Como mucho ${MAX_CTRL} mandos por ala.` };
  const D = ADD_DEF[type], gaps = freeGaps(d, null, type), b2 = spanRoom(d).b2;
  if (!gaps.length) return { ok: false, msg: type === 'spoiler' ? 'No queda sitio para otro spoiler: acorta o quita uno.' : 'No queda ningún tramo libre en el borde de fuga: acorta o quita otro mando primero.' };
  let se = null;
  const s0 = start == null || start === '' ? null : clamp(+start, 0, 1), e0 = end == null || end === '' ? null : clamp(+end, 0, 1);
  if (s0 != null && e0 != null && e0 > s0 + 0.02) se = clipTo(gaps, s0, e0);
  else if (s0 != null) se = placeIn(gaps, D.len, s0, null);
  else se = placeIn(gaps, D.len, D.prefer, D.side);
  if (!se || (se[1] - se[0]) * b2 < 30 - 1e-6) return { ok: false, msg: 'No cabe ahí: no hay un tramo libre de al menos 30 mm.' };
  const list = ensureControls(d);
  const c = normControl({ ...(props || {}), id: newId(list), type, start: se[0], end: se[1], hinge: (props && props.hinge) ?? D.hinge, gap: (props && props.gap) ?? 0.8, servo: (props && props.servo) || SERVO_DEFAULT }, list.length, isFW(d));
  delete c.chord_mm;
  list.push(c);
  const T = CTRL_TYPES[type];
  return { ok: true, id: c.id, control: { ...c }, msg: `${T.label} añadido, en los dos lados` };
}
// quitar: sin lista apaga ailerons / elevons (el diseño sigue como antes); con lista lo saca de ella
export function removeControl(d, id) {
  if (!hasList(d)) {
    const L = legacyControls(d);
    if (!L.length || find(L, id) < 0) return { ok: false, msg: 'Ese mando ya no existe.' };
    (isFW(d) ? d.wing.elevons : d.wing.ailerons).on = false;
    return { ok: true, id: L[0].id, msg: `${CTRL_TYPES[L[0].type].label} quitado` };
  }
  const list = d.wing.controls, i = find(list, id);
  if (i < 0) return { ok: false, msg: 'Ese mando ya no existe.' };
  const [c] = list.splice(i, 1);
  return { ok: true, id: c.id, msg: `${(CTRL_TYPES[c.type] || CTRL_TYPES.aileron).label} quitado` };
}
// cambiar de tipo (alerón ↔ flap ↔ flaperón ↔ elevón ↔ spoiler): crea la lista si hace falta; ajusta la bisagra al pasar a / desde spoiler
export function setControlType(d, id, type) {
  if (!CTRL_TYPES[type]) return { ok: false, msg: `Tipo de mando desconocido: ${type}` };
  const cur = controlsOf(d), j = find(cur, id);
  if (j < 0) return { ok: false, msg: 'Ese mando ya no existe.' };
  if (cur[j].type === type) return { ok: true, id: cur[j].id, msg: '' };
  const list = ensureControls(d), i = find(list, id) >= 0 ? find(list, id) : j, c = list[i], was = CTRL_TYPES[c.type] ? c.type : 'aileron';
  c.type = type;
  if ((was === 'spoiler') !== (type === 'spoiler')) c.hinge = ADD_DEF[type].hinge;
  delete c.chord_mm;
  return { ok: true, id: c.id, msg: `${CTRL_TYPES[was].label} → ${CTRL_TYPES[type].label}.` };
}
/* Cambiar propiedades: props = {type, start, end, hinge, gap, chord_mm, servo: {on, size, at}} (sólo las que se pasen).
   Sin lista (y sin cambiar el tipo) se cambian wing.ailerons / wing.elevons, así el diseño no deja de ser el de siempre. */
export function setControlProps(d, id, props = {}) {
  if (props.type) { const r = setControlType(d, id, props.type); if (!r.ok) return r; }
  if (!hasList(d)) {
    const L = legacyControls(d);
    if (!L.length || find(L, id) < 0) return { ok: false, msg: 'Ese mando ya no existe.' };
    const src = isFW(d) ? d.wing.elevons : d.wing.ailerons;
    for (const k of ['start', 'end', 'hinge', 'gap']) if (k in props) src[k] = +props[k];
    if ('chord_mm' in props && isFW(d)) src.chord_mm = props.chord_mm == null ? null : +props.chord_mm;
    if (props.servo && typeof props.servo === 'object') src.servo = { ...normServo(src.servo), ...props.servo };
    return { ok: true, id: L[0].id, control: legacyControls(d)[0], msg: '' };
  }
  const list = d.wing.controls, i = find(list, id);
  if (i < 0) return { ok: false, msg: 'Ese mando ya no existe.' };
  const c = list[i];
  for (const k of ['start', 'end', 'hinge', 'gap']) if (k in props) c[k] = +props[k];
  if (props.servo && typeof props.servo === 'object') c.servo = { ...normServo(c.servo), ...props.servo };
  return { ok: true, id: c.id, control: controlsOf(d)[i], msg: '' };
}

// al cambiar entre «clásico» y «ala volante» (sólo si hay lista; sin ella ya se usan ailerons / elevons según el tipo):
// alerones / flaperones ↔ elevones, y si en el ala volante no queda ningún elevón se agrega uno con los datos de wing.elevons
export function retypeControls(d) {
  if (!hasList(d)) return controlsOf(d);
  const list = d.wing.controls, fw = isFW(d);
  if (fw) {
    for (const c of list) if (c && (c.type === 'aileron' || c.type === 'flaperon')) c.type = 'elevon';
    if (!list.some((c) => c && c.type === 'elevon')) {
      const e = (d.wing && d.wing.elevons) || {};
      const r = addControl(d, 'elevon', num(e.start, 0.17), num(e.end, 0.96), { hinge: num(e.hinge, 0.78), gap: num(e.gap, 0.8) });
      if (!r.ok) list.push({ id: newId(list), type: 'elevon', start: 0.17, end: 0.96, hinge: 0.78, gap: 0.8, servo: { ...SERVO_DEFAULT } });
    }
  } else for (const c of list) if (c && c.type === 'elevon') c.type = 'aileron';
  return controlsOf(d);
}

/* Compatibilidad: quien todavía cambie wing.ailerons.* / wing.elevons.* (pruebas, código viejo) CON la lista ya creada mueve el
   mando equivalente. Se llama DESPUÉS de poner el valor en su sitio (wing.ailerons/elevons se conservan). → true si tocó la lista. */
export function syncLegacy(d, path) {
  const m = /^wing\.(ailerons|elevons)\.(on|start|end|hinge|gap)$/.exec(String(path));
  if (!m || !hasList(d)) return false;
  const fw = isFW(d), src = d.wing[m[1]];
  if ((m[1] === 'elevons') !== fw) return false;              // el bloque que no corresponde a este tipo de avión se ignora
  const type = fw ? 'elevon' : 'aileron', list = d.wing.controls;
  const i = list.findIndex((c) => c && c.type === type);
  if (m[2] === 'on') {
    if (!src.on) { d.wing.controls = list.filter((c) => !c || c.type !== type); return true; }
    if (i >= 0) return false;
    return addControl(d, type, num(src.start, 0.45), num(src.end, 0.95), { hinge: src.hinge, gap: src.gap }).ok;
  }
  if (i < 0) return false;
  list[i][m[2]] = +src[m[2]];
  return true;
}

/* Copia del diseño para mandarla al servidor: con lista, wing.ailerons / wing.elevons llevan además el primer alerón (o elevón),
   para que un servidor que aún no entienda la lista genere igual el mando principal. Sin lista, el diseño tal cual. */
export function withLegacy(d) {
  const o = JSON.parse(JSON.stringify(d)), w = o && o.wing;
  if (!w || !Array.isArray(w.controls)) return o;
  const fw = isFW(o), key = fw ? 'elevons' : 'ailerons', L = controlsOf(o);
  const c = L.find((x) => x.type === (fw ? 'elevon' : 'aileron')) || L.find((x) => x.type === 'flaperon' || x.type === 'aileron' || x.type === 'elevon');
  w[key] = { ...(w[key] || {}), on: !!c };
  if (c) Object.assign(w[key], { start: c.start, end: c.end, hinge: c.hinge, gap: c.gap }, fw ? { chord_mm: null } : {});
  return o;
}

// ------------------------------------------------------------------ tipos de refuerzo (structure.mode) y de larguero (spars[].kind)
export const STRUCT_MODES = {
  solid: { label: 'Macizo', help: 'El relleno lo pones en tu laminador. Lo más simple de imprimir, pero pesa mucho más.' },
  shell: { label: 'Piel + costillas', help: 'Piel fina por fuera y costillas rectas por dentro: ligero y fuerte.' },
  skeleton: { label: 'Esqueleto', help: 'Costillas, bordes y largueros, sin piel. Para forrar con film termoadhesivo.' },
  geodesic: { label: 'Geodésico', help: 'Piel fina con las costillas en diagonal (celosía a ±45°): muy rígido a la torsión con poco peso.' },
};
export const STRUCT_ORDER = ['solid', 'shell', 'skeleton', 'geodesic'];
export const modeOf = (d, kind) => { const m = (((d || {})[kind] || {}).structure || {}).mode; return STRUCT_MODES[m] ? m : 'solid'; };
export const hasWall = (d, kind) => ['shell', 'geodesic'].includes(modeOf(d, kind));        // piel fina (grosor de pared)
export const hasRibs = (d, kind) => ['shell', 'skeleton', 'geodesic'].includes(modeOf(d, kind));
export const straightRibs = (d, kind) => ['shell', 'skeleton'].includes(modeOf(d, kind));  // costillas que se editan en la tira
export function setStructureMode(d, surface, mode) {
  surface = surface === 'cola' ? 'htail' : surface === 'deriva' ? 'vtail' : surface || 'wing';
  if (!d || !d[surface]) return { ok: false, msg: `Superficie desconocida: ${surface}` };
  if (!STRUCT_MODES[mode]) return { ok: false, msg: `Tipo de refuerzo desconocido: ${mode} (usa ${STRUCT_ORDER.join(', ')})` };
  const s = d[surface];
  s.structure = s.structure && typeof s.structure === 'object' ? s.structure : {};
  s.structure.mode = mode;
  if (mode !== 'solid') {
    if (!(+s.structure.wall > 0)) s.structure.wall = 0.8;
    if (!(+s.structure.rib_spacing > 0)) s.structure.rib_spacing = 70;
    if (!(+s.structure.rib_t > 0)) s.structure.rib_t = 0.8;
  }
  return { ok: true, msg: `${{ wing: 'Ala', wing2: 'Segunda ala', wing3: 'Tercera ala', htail: 'Cola horizontal', vtail: 'Deriva' }[surface] || surface}: ${STRUCT_MODES[mode].label.toLowerCase()}.` };
}

export const SPAR_KINDS = {
  tube: { label: 'Tubo de carbono', short: 'Tubo', buy: true, ds: [3, 4, 5, 6, 8, 10], d: 6, dl: 'Ø', help: 'Tubo hueco de carbono: el más rígido para su peso.' },
  rod: { label: 'Varilla maciza', short: 'Varilla', buy: true, ds: [2, 3, 4, 5, 6, 8], d: 4, dl: 'Ø', help: 'Varilla maciza de carbono (o madera): más pesada que un tubo, muy fácil de encontrar.' },
  strip: { label: 'Pletina plana', short: 'Pletina', buy: true, ds: [1, 1.5, 2, 3], d: 1.5, dl: 'grosor', help: 'Pletina plana de carbono puesta de canto (en vertical): muy rígida a la flexión. Va en una ranura del 60 % del espesor.' },
  printed: { label: 'Viga impresa', short: 'Impresa', buy: false, ds: [1.2, 2, 3, 4], d: 2, dl: 'alma', help: 'Viga en «I» impresa dentro del ala, de piel a piel: sin carbono que comprar (algo menos rígida).' },
};
export const SPAR_ORDER = ['tube', 'rod', 'strip', 'printed'];
export const sparKindOf = (sp) => (sp && SPAR_KINDS[sp.kind] ? sp.kind : 'tube');
export function setSparKind(d, surface, index, kind) {
  surface = surface || 'wing';
  const s = d && d[surface];
  if (!s || !Array.isArray(s.spars) || !s.spars[+index]) return { ok: false, msg: 'Ese larguero no existe.' };
  if (!SPAR_KINDS[kind]) return { ok: false, msg: `Tipo de larguero desconocido: ${kind} (usa ${SPAR_ORDER.join(', ')})` };
  const sp = s.spars[+index], was = sparKindOf(sp), K = SPAR_KINDS[kind];
  sp.kind = kind;
  if (!K.ds.includes(+sp.d) || (was !== kind && (was === 'strip' || kind === 'strip' || was === 'printed' || kind === 'printed'))) sp.d = K.d;
  return { ok: true, msg: `Larguero ${+index + 1}: ${K.label.toLowerCase()}.` };
}
