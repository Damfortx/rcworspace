// Los módulos del taller en node, para rehacer y probar la tabla de «Lo que ya tengo». RAIZ = otra carpeta del proyecto (si no, la de aquí).
import { cpSync, mkdtempSync, writeFileSync, rmSync, readFileSync, readdirSync, mkdirSync, existsSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import { tmpdir } from 'node:os';

export const ROOT = process.env.RAIZ || path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..'), SRC = path.join(ROOT, 'app/static/plane');
export const OUT = process.env.TENGO_OUT || path.join(ROOT, 'build/tengo');      // lo intermedio: se puede borrar
const TMP = mkdtempSync(path.join(process.env.TMPDIR || tmpdir(), 'tengo-')); process.on('exit', () => rmSync(TMP, { recursive: true, force: true }));
for (const f of readdirSync(SRC)) if (f.endsWith('.js')) cpSync(path.join(SRC, f), path.join(TMP, f));
cpSync(path.join(SRC, 'data'), path.join(TMP, 'data'), { recursive: true, filter: (f) => !f.endsWith('i18n') });
writeFileSync(path.join(TMP, 'package.json'), '{"type":"module"}');
// cada módulo con la misma ?v= con la que lo piden los demás: si no, node carga dos copias
const vers = {}; for (const f of readdirSync(TMP)) if (f.endsWith('.js')) for (const m of readFileSync(path.join(TMP, f), 'utf8').matchAll(/'\.\/(\w+)\.js\?v=(\d+)'/g)) vers[m[1]] ??= m[2];
const mod = (k) => import(pathToFileURL(path.join(TMP, k + '.js')).href + (vers[k] ? '?v=' + vers[k] : ''));
export const A = await mod('airfoil'), g = await mod('geom'), SZ = await mod('sizing'), S3 = await mod('sizing3'), EQ = await mod('equilibrio');
export const modulo = mod, calc = () => mod('tengo_calc'), datos = async () => (await mod('tengo_data')).TIPOS;       // aparte: mientras se rehace la tabla pueden no estar

function parseDat(txt) {
  const P = []; for (const l of txt.split(/\r?\n/).slice(1)) { const m = l.trim().split(/[\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); }
  if (P.length && (P[0][0] > 1.5 || P[0][1] > 1.5)) { const n = P[0][0] | 0; return [...P.slice(1, 1 + n).reverse(), ...P.slice(2 + n)]; } return P;
}
const C = new Map();
export const getAf = (id) => { id = id || 'naca:0012'; if (!C.has(id)) { const c = A.nacaCode(id, false); C.set(id, A.resample(c ? A.naca4(c) : parseDat(readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'latin1')))); } return C.get(id); };
export const diseno = (id, span, opts = {}) => g.fillDefaults(SZ.makeDesign(id, span, opts, { getAf }));
export const bal = (d, o = {}) => EQ.equilibrio(d, { getAf, T: SZ.assistOf(d).T, pieces: g.isFW(d) && !o.items ? g.buildPreview(d, getAf).pieces : null, ...o });
export const plomoDe = (B) => (B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? -B.aft : 0);       // + en el morro, − en la cola
export const leer = (f, si = {}) => { const p = path.isAbsolute(f) ? f : path.join(OUT, f); return existsSync(p) ? JSON.parse(readFileSync(p, 'utf8')) : si; };
export const guarda = (f, o) => { mkdirSync(OUT, { recursive: true }); writeFileSync(path.join(OUT, f), JSON.stringify(o)); };
export const partes = (pre) => Object.assign({}, ...(existsSync(OUT) ? readdirSync(OUT) : []).filter((f) => f.startsWith(pre + '_') && f.endsWith('.json')).map((f) => leer(f)));

/* La rejilla de equipos: batería y morro (motor + hélice + variador, todos) como parte del peso seco */
export const GB = [0.08, 0.16, 0.3, 0.5, 0.8, 1.4], GF = [0.05, 0.13, 0.3];
export function equipo(dry, b, f, T, nm, prop = 0, nb = 1, cel = 3) {      // cel = celdas (a igual peso, una 4S es más alta que una 3S); prop = diámetro (mm) de la hélice de siempre: su peso va dentro de f; nb = baterías iguales (dos cuerpos: 2)
  const w = b * dry / nb, mAh = Math.max(200, (w - 6) / (0.028 * cel)), p = EQ.pila(cel, mAh), m = f * dry / Math.max(1, nm), M = Math.max(1, m * 0.72 - (prop ? Math.round(0.00025 * prop * prop + 2) : 0));
  return { m: [M, 100, 1000, '2212'], e: [30, m * 0.28], b: [cel, mAh, w, p.w, p.h, p.len], ...(T.prop === 0 && T.engines !== 'none' ? { edf: [64, 1300, 800, m * 0.72] } : {}) };
}
export const rejilla = (T) => GB.flatMap((b) => (T.engines === 'none' ? [0] : GF).map((f) => [b, f]));
export const cada = (a, b, k = 50) => { const L = [a]; for (let s = Math.ceil((a + 1) / k) * k; s < b; s += k) L.push(s); L.push(b); return L; };

/* El plomo «sin escalones»: cuánto haría falta para dejar el centro de gravedad justo en su punto, con la batería ya en su tope (+ morro, − cola), y desde qué parte del peso se pide de verdad.
   El taller calla mientras el centro caiga dentro de su intervalo y de golpe lo pide entero: interpolar eso daba plomos a medias. */
export function crudo(d, B) {
  const L = g.isFW(d) ? +d.wing.x + +d.wing.sweep + 0.8 * +d.wing.tip_chord : (g.isOn(d, 'fuselage') ? +d.fuselage.length : 0.8 * +d.wing.span) - 20, atras = Math.max(20, L - B.cg), k2 = (B.cg - B.cgMin) / atras;
  if (B.fw) { const b = B.fwb; return { m: b.mode === 'nose' ? b.ballast_g : b.mode === 'tail' ? -b.total_g * (B.cg - B.cgGot) / atras : 0, k1: 0.005, k2 }; }
  const v = B.cgGot - B.cg, del = Math.max(20, B.cg - (B.aft > 0.5 ? 14 : B.leadX)), k = (B.cgMax - B.cg) / del;
  return { m: Math.abs(v) < 0.02 ? 0 : v > 0 ? B.M * v / del : B.M * v / atras, k1: Math.max(0, Math.min(k, Math.max(k / 2, 0.005))), k2 };
}

/* Los planos de foamboard de la tabla son los del avión con su equipo recomendado (d0); con otro equipo (d) el taller corre el ala y la cola para equilibrarlo: sus piezas van con ellas.
   En 576 aviones con planos hechos para su equipo, el plomo calculado así se aparta como mucho un 1,5 % del peso; con las piezas quietas, hasta un 7,5 %. */
const CON = { wing: 'wing', spar: 'wing', rib: 'wing', key: 'wing', rods: 'wing', nacelle: 'wing', float: 'wing', strut: 'wing', boom: 'wing', wing2: 'wing2', wing3: 'wing3', htail: 'htail', vtail: 'vtail' }, MEDIO = { former: 0.5, gear: 0.6, wheel: 0.7 };
export const mueve = (items, d0, d) => { const D = (k) => ((d[k] || {}).x || 0) - ((d0[k] || {}).x || 0); return items.map((q) => (CON[q.k] ? { ...q, x: q.x + D(CON[q.k]) } : MEDIO[q.k] ? { ...q, x: q.x + MEDIO[q.k] * D('wing') } : q)); };
