// Taller de aviones RC — BALSA: las maneras de construir cada parte («familias»), en la página. Los mismos rasgos y las mismas tablas que mech3d/balsa_kit.py:
// data/balsa.json («familias», las de siempre) y data/balsa_{alas,cuerpos,colas}.json. Aquí sólo se mira si el avión SE PUEDE por su forma; si aguanta lo dice el cálculo.
// Las reglas viven en las tablas: para que un avión nuevo salga no hay que tocar este archivo. Lo comprueba docs/avion/tests/test_balsa_kit.py (página).
import { surf, chordAt, xleAt, tipLen, tipOf, shapeOf, tailType, isOn, isFW, roleOf, twinFins, wingKinds, dihKinks, fuseDims, sectionPoint, effective, D2R } from './geom.js?v=3';

const AIR = 20;                                                     // = balsa_kit.AIR
const CODE = { fw: 'family', role: 'wings', wings: 'wings', shape: 'shape', band: 'shape', breaks: 'breaks', dih: 'dihedral', dih0: 'dihedral', theta: 'sweep', seat: 'height', inc: 'tilt', tail: 'tail', fins: 'tail',
  engine: 'engine', engine_on: 'engine', motors: 'engine', body: 'body', booms: 'body', twin: 'twin', gear: 'gear', air: 'stack' };
const KINDS = ['body', 'power', 'gear', 'tail', 'link', 'control'];

function wingTraits(d, key, getAf, R, body) {
  const w = d[key], S = surf(d, key), N = S.nodes && S.nodes.length > 2 ? S.nodes : null, D = N ? N.slice(0, -1).map((n) => n.dih) : [+w.dihedral || 0];
  const cos = Math.cos((+w.dihedral || 0) * D2R), Le = (S.L - (tipOf(w) === 'round' ? tipLen(w, S.L) : 0)) / cos, t = (s) => Math.min(Math.max(s * cos / S.L, 0), 1), at = (s, f) => xleAt(S, t(s)) + f * chordAt(S, t(s));
  const a = at(0, R.spar_at), b = at(Le, R.spar_at); let band = true;
  for (let k = 0; k <= 24; k++) { const s = Le * k / 24, f = (a + (b - a) * k / 24 - at(s, 0)) / chordAt(S, t(s)); if (f < R.spar_band[0] - 1e-6 || f > R.spar_band[1] + 1e-6) band = false; }
  let seat = 'sin', air = 0;
  if (body) {
    let up = -1e9, lo = 1e9, top = -1e9, bot = 1e9;
    for (let k = 0; k < 15; k++) {
      const u = 0.05 + 0.9 * k / 14, q = fuseDims(d, S.x + u * S.cr);
      up = Math.max(up, sectionPoint(d, key, 1e-6, u, 'up', getAf)[2]); lo = Math.min(lo, sectionPoint(d, key, 1e-6, u, 'lo', getAf)[2]); top = Math.max(top, q.zc + q.b); bot = Math.min(bot, q.zc - q.b);
    }
    air = lo - top;
    seat = air > AIR ? 'aire' : Math.min(top - up, lo - bot) / Math.max(top - bot, 1e-6) > R.gap_max ? 'media' : top - up < lo - bot ? 'alta' : 'baja';
  }
  return { key, role: roleOf(d, key), shape: isFW(d) ? 'trap' : shapeOf(w), breaks: dihKinks(d, key).length, dih: D.reduce((m, v) => (Math.abs(v) > Math.abs(m) ? v : m), D[0]), dih0: D[0],
    theta: Math.abs(Math.atan2(b - a, Le)) / D2R, band, seat, air, inc: Math.abs(S.inc || 0), span: +w.span, chord: S.cr };
}

/* rasgos del avión; los mismos nombres que balsa_kit.traits() */
export function traits(d, getAf, R) {
  const fw = isFW(d), E = effective(d), f = d.fuselage || {}, eng = E.engines || {}, T = d.tail || {}, body = !fw && !!f.on, mount = (d.motor || {}).mount;
  let tail = fw ? 'none' : tailType(d); if (!fw && ['conventional', 't', 'cruciform'].includes(tail) && !(isOn(d, 'htail') && isOn(d, 'vtail'))) tail = 'parte';
  const engine = fw ? (mount === 'pusher' ? 'pusher' : mount === 'tractor' || mount === 'nose' ? 'nose' : 'none') : eng.layout || 'nose';
  const booms = (E.booms || (E.fuselage && E.fuselage.booms) || f.booms) || {}, keys = wingKinds(d);
  const o = { fw, wings: keys.length, tail, fins: fw || twinFins(d) ? 2 : 1, engine, engine_on: engine === 'pylon' ? eng.on || '' : '', motors: (eng.y || []).length, body: body ? f.kind || 'classic' : 'none', booms: !fw && !!booms.on, twin: !fw && !!(f.twin && f.twin.on), gear: (!fw && E.gear && E.gear.kind) || 'none' };
  o.alas = keys.map((k) => ({ ...o, alas: undefined, ...wingTraits(d, k, getAf, R, body) }));
  return o;
}

const isNum = (x) => typeof x === 'number';
export const misses = (cond, t) => Object.keys(cond).filter((k) => {
  const v = cond[k], q = t[k];
  if (Array.isArray(v)) return v.length === 2 && v.every(isNum) ? !(v[0] - 1e-9 <= q && q <= v[1] + 1e-9) : !v.includes(q);
  return v && typeof v === 'object' ? v.no.includes(q) : q !== v;
});
const options = (F, kind, t) => F.filter((f) => f.de === kind && f.on !== false && !misses(f.if, t).length);
function codes(F, kind, t) {
  const L = F.filter((f) => f.de === kind && f.on !== false && (f.if.fw === undefined || f.if.fw === t.fw)).map((f) => misses(f.if, t)); let best = L[0] || []; const n = (q) => q.length + (q.includes('body') ? 0.5 : 0); for (const q of L) if (n(q) < n(best)) best = q;
  const out = [...new Set(best.map((k) => CODE[k] || kind))]; return out.length ? out : [{ wing: 'shape', link: 'wings', control: 'tail' }[kind] || kind];
}

/* un ala en alto sobre su cabaña y otra apoyada en el techo (balsa_kit.high_low) */
export const highLow = (t) => t.alas.some((w) => w.seat === 'aire') && t.alas.some((w) => w.seat === 'alta' && ['main', 'lower'].includes(w.role));

/* spans: sólo con las que además admiten la envergadura de cada ala.
   {ids: [familias elegidas]} si hay una combinación que encaja; si no, {why: [códigos]}. F = todas las tablas juntas */
export function planOf(d, getAf, R, F, spans = false) {
  const t = traits(d, getAf, R), need = [...t.alas.map((w) => ['wing', w]), ...KINDS.map((k) => [k, t])].map(([k, q]) => [k, q, options(F, k, q).filter((f) => !spans || k !== 'wing' || !f.span || q.span >= f.span[0] && q.span <= f.span[1])]);
  const why = []; for (const [k, q, L] of need) if (!L.length && k !== 'control') for (const c of codes(F, k, q)) if (!why.includes(c)) why.push(c);
  if (highLow(t) && !why.includes('bajo')) why.push('bajo');
  if (why.length) return { why };
  const fits = (P) => { const have = {}; for (const f of P) (have[f.de] ||= []).push(...(f.da || [])); return P.every((f) => Object.entries(f.pide || {}).every(([k, v]) => v.some((x) => (have[k] || []).includes(x)))); };
  let n = 0; const go = (i, P) => { if (i === need.length) return ++n && fits(P) ? P : null; const L = need[i][2]; if (!L.length) return go(i + 1, P); for (const f of L) { const r = go(i + 1, [...P, f]); if (r || n > 4000) return r; } return null; };
  const P = go(0, []); return P ? { ids: P.map((f) => f.id), wing: P[0], t } : { why: ['mezcla'] };
}
