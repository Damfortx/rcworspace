// Comprueba a mano algunas fórmulas de la especificación contra geom.js / airfoil.js de la página (sin three ni DOM).
// Uso: node formulas.mjs   — copia los módulos de app/static/plane a ./mod (con package.json type=module) y los importa.
// Si existe server_ref.json (python3 server_ref.py con el .venv del proyecto) compara además con mech3d/aircraft.py.
import { existsSync, readFileSync, mkdirSync, cpSync, writeFileSync } from 'node:fs';
const SRC = new URL('../../../app/static/plane/', import.meta.url).pathname, MOD = new URL('./mod/', import.meta.url);
mkdirSync(MOD, { recursive: true });
writeFileSync(new URL('package.json', MOD), '{"type":"module"}');
cpSync(SRC, MOD, { recursive: true });                              // todos: geom.js importa los módulos de v3 y sus tablas de data/
const { naca4, resample, nacaCode, afStats, searchAirfoils, svgPath } = await import(new URL('airfoil.js?v=2', MOD).href);
const { DEFAULT_DESIGN, fillDefaults, stats, sectionPoint, fuseDims, buildPreview, autoCuts, fitsBed, fromTemplate, TEMPLATES, clone, checks, segmentBox, ctrlParams } = await import(new URL('geom.js?v=3', MOD).href);

let fails = 0, n = 0;
const near = (name, got, exp, tol = 1e-3) => {
  n++;
  const ok = Math.abs(got - exp) <= tol;
  if (!ok) fails++;
  console.log(`${ok ? 'OK ' : 'MAL'} ${name}: ${(+got).toFixed(4)} (esperado ${(+exp).toFixed(4)} ±${tol})`);
};
const truthy = (name, v) => { n++; if (!v) fails++; console.log(`${v ? 'OK ' : 'MAL'} ${name}`); };

const cache = new Map();
const getAf = (id) => {
  if (!cache.has(id)) cache.set(id, resample(naca4(nacaCode(id, true) || '2412')));
  return cache.get(id);
};

// ---------------------------------------------------------------- datos de vuelo del diseño por defecto (cuentas a mano)
const d = fillDefaults(clone(DEFAULT_DESIGN));
const s = stats(d);
// S = 1000·(200+140)/2 = 170000 mm²; λ = 0.7
near('S (dm²)', s.S_dm2, 17.0, 1e-9);
// MAC = 2/3·200·(1+0.7+0.49)/1.7 = 171.7647
near('MAC (mm)', s.MAC, 171.7647, 1e-3);
// y_MAC = 1000/6·(1+1.4)/1.7 = 235.2941
near('y_MAC (mm)', s.y_MAC, 235.2941, 1e-3);
// X_LE_MAC = 140 + 0·… = 140 ; CG = 140 + 0.28·171.7647 = 188.0941
near('X_LE_MAC', s.x_le_MAC, 140, 1e-9);
near('CG recomendado (X)', s.cg_x, 188.0941, 1e-3);
near('CG mín 25 %', s.cg_min, 182.9412, 1e-3);
near('CG máx 33 %', s.cg_max, 196.6824, 1e-3);
near('Alargamiento', s.AR, 1000 * 1000 / 170000, 1e-9);
near('Carga alar (g/dm²)', s.loading, 900 / 17, 1e-9);
// Cola horizontal: Sh = 34200, MACh = 95.7895, y_MACh = 85.2632, X_LE_MACh = 647.1053, lh = 488.1115, Vh = 0.57169
near('MAC cola horizontal', s.MACh, 95.7895, 1e-3);
near('X_LE_MAC cola horizontal', s.x_le_MACh, 647.1053, 1e-3);
near('lh', s.lh, 488.1115, 1e-3);
near('Vh', s.Vh, 0.57169, 1e-4);
// Deriva: Sv = 14250, λ = 0.58333, MACv = 97.1930, z_MAC = 68.4211, X_LE_MACv = 648.2456, lv = 489.6027, Vv = 0.0410402
near('MAC deriva', s.MACv, 97.1930, 1e-3);
near('z_MAC deriva', s.z_MACv, 68.4211, 1e-3);
near('Vv', s.Vv, 0.0410402, 1e-6);

// ---------------------------------------------------------------- punto de sección con torsión y diedro (ala NACA 0012 simétrica)
const d2 = clone(d); d2.wing.airfoil = 'naca:0012';
// t = 0.5 → c = 170, xLE = 140, y = 250, zsec = 25 + 250·tan3° = 38.10194, θ = -1°
// extradós en xa = 0.25: za = yt(0.25) = 0.0594072 → zc = 10.09922
// X = 140 + 42.5 + zc·sin(-1°) = 182.32374 ; Z = 38.10194 + zc·cos(1°) = 48.19963
let p = sectionPoint(d2, 'wing', 0.5, 0.25, 'upper', getAf);
near('ala t=0.5 xa=0.25 X', p[0], 182.32374, 0.02);
near('ala t=0.5 xa=0.25 Y', p[1], 250, 1e-9);
near('ala t=0.5 xa=0.25 Z', p[2], 48.19963, 0.02);
// borde de fuga (xa = 1, za = 0): X = 182.5 + 127.5·cos1° = 309.98058 ; Z = 38.10194 + 127.5·sin1° = 40.32713
p = sectionPoint(d2, 'wing', 0.5, 1, 'upper', getAf);
near('ala t=0.5 borde de fuga X', p[0], 309.98058, 1e-3);
near('ala t=0.5 borde de fuga Z', p[2], 40.32713, 1e-3);
// borde de ataque (xa = 0): X = 182.5 − 42.5·cos1° = 140.00647 ; Z = 38.10194 − 42.5·sin1° = 37.36021 (washout: el borde de ataque baja)
p = sectionPoint(d2, 'wing', 0.5, 0, 'lower', getAf);
near('ala t=0.5 borde de ataque X', p[0], 140.00647, 1e-3);
near('ala t=0.5 borde de ataque Z', p[2], 37.36021, 1e-3);
// ala izquierda = espejo
p = sectionPoint(d2, 'wing', 0.5, 0.25, 'upper', getAf, true);
near('ala izquierda Y', p[1], -250, 1e-9);
// deriva NACA 0009, t = 0.5, xa = 0.5: X = 650 + 47.5 = 697.5, Y = 95·0.0396461 = 3.76638, Z = 20 + 75 = 95
p = sectionPoint(d2, 'vtail', 0.5, 0.5, 'upper', getAf);
near('deriva X', p[0], 697.5, 1e-9);
near('deriva Y (espesor)', p[1], 3.76638, 0.01);
near('deriva Z', p[2], 95, 1e-9);

// ---------------------------------------------------------------- fuselaje
// X = 70 (mitad del morro): s = sin(π/4) = 0.70711 → a = (0.35 + 0.10607)·70 = 31.9246 ; b = 36.4853 ; zc = 40 − b = 3.5147
let D = fuseDims(d, 70);
near('fuselaje a(70)', D.a, 31.9246, 1e-3);
near('fuselaje b(70)', D.b, 36.4853, 1e-3);
near('fuselaje zc(70)', D.zc, 3.5147, 1e-3);
// X = 550: X_te = 340, u = 210/420 = 0.5 → a = 35 + (9 − 35)·0.5 = 22, b = 40 + (12 − 40)·0.5 = 26 ; n = 2 + 8·0.4 = 5.2
D = fuseDims(d, 550);
near('fuselaje a(550)', D.a, 22, 1e-9);
near('fuselaje b(550)', D.b, 26, 1e-9);
near('fuselaje n', D.n, 5.2, 1e-9);

// ---------------------------------------------------------------- perfiles
const st = afStats(getAf('naca:2412'));
near('NACA 2412 espesor %', st.thickness, 12, 0.15);
near('NACA 2412 combadura % (cuerda LE→TE como el servidor)', st.camber, 2, 0.15);
near('NACA 2412 combadura en %', st.camber_x, 40, 2.5);
truthy('svgPath produce un trazo', /^M[\d.,L-]+Z$/.test(svgPath(getAf('naca:2412'))));
truthy('buscador «naca 2412»', searchAirfoils([{ id: 'naca2412-il', name: 'NACA 2412' }, { id: 'clarky-il', name: 'CLARK Y' }], 'naca 24').total === 1);

// ---------------------------------------------------------------- vista previa, cama y cortes automáticos
const pv = buildPreview(d2, getAf);
console.log('piezas de la vista previa:', pv.pieces.map((q) => `${q.name} [${q.print_dims.map((v) => v.toFixed(0)).join('×')}] ${q.fits ? 'cabe' : 'NO cabe'} ${q.mass_g.toFixed(0)} g`).join(' | '));
truthy('vista previa: 4 trozos de ala + 2 alerones + llave + 2 estab. + 2 timones + llave + deriva + timón + 3 fuselaje + tapa = 18', pv.pieces.length === 18);
truthy('fitsBed 210×200×240 cabe', fitsBed([210, 200, 240], [220, 220, 250], 2).ok);
truthy('fitsBed 250×40×10 cabe en diagonal (plana)', fitsBed([250, 40, 10], [220, 220, 250]).diag);
truthy('fitsBed 260 de alto no cabe de pie (sólo tumbada)', fitsBed([100, 260, 30], [220, 220, 250], 1).flat === true);
const ac = autoCuts(d2, getAf);
console.log('cortes automáticos:', JSON.stringify(ac.cuts), ac.notes);
const d3 = clone(d2); d3.cuts = ac.cuts;
const pv3 = buildPreview(d3, getAf);
truthy('tras cortar automático todo cabe (salvo superficies de mando)', pv3.pieces.filter((q) => !q.fits && !['aileron', 'elevator', 'rudder'].includes(q.group)).length === 0);
const bx = segmentBox(d2, 'wing', 0, 250, getAf);
near('caja trozo raíz: largo en Y', bx.dims[1], 250, 1e-6);
for (const t of TEMPLATES) {
  const dt = fromTemplate(t.id), sx = stats(dt);
  console.log(`plantilla ${t.name}: S=${sx.S_dm2.toFixed(2)} dm² AR=${sx.AR.toFixed(1)} carga=${sx.loading.toFixed(1)} Vh=${sx.Vh == null ? '—' : sx.Vh.toFixed(2)} Vv=${sx.Vv == null ? '—' : sx.Vv.toFixed(3)} CG=${sx.cg_x.toFixed(0)} avisos=${checks(dt, getAf).map((c) => c.msg).join(' / ') || 'ninguno'}`);
  if (sx.Vh != null) truthy(`plantilla ${t.id}: Vh en 0.35–0.6`, sx.Vh >= 0.35 && sx.Vh <= 0.6);
  if (sx.Vv != null) truthy(`plantilla ${t.id}: Vv en 0.02–0.05`, sx.Vv >= 0.02 && sx.Vv <= 0.05);
  const bad = buildPreview(dt, getAf).pieces.filter((q) => !q.fits).map((q) => q.name);
  truthy(`plantilla ${t.id}: todas las piezas caben en 220×220×250 ${bad.join(', ')}`, !bad.length);
}

// ---------------------------------------------------------------- comparación con el servidor (server_ref.json, de server_ref.py)
const refPath = new URL('./server_ref.json', import.meta.url);
if (existsSync(refPath)) {
  const R = JSON.parse(readFileSync(refPath, 'utf8'));
  console.log('\n— comparación con mech3d/aircraft.py —');
  for (const code of ['2412', '0009', '0012']) {
    const js = getAf('naca:' + code), sv = R['naca' + code];
    let dx = 0, du = 0, dl = 0;
    sv.xs.forEach((x, k) => { dx = Math.max(dx, Math.abs(x - js.xs[k])); du = Math.max(du, Math.abs(sv.zu[k] - js.up[k])); dl = Math.max(dl, Math.abs(sv.zl[k] - js.lo[k])); });
    truthy(`perfil NACA ${code}: mismos ${sv.xs.length} puntos (página ${js.xs.length})`, sv.xs.length === js.xs.length);
    near(`perfil NACA ${code}: máx. diferencia z (cuerda 1)`, Math.max(dx, du, dl), 0, 1e-9);
  }
  const ds = fillDefaults(R.design), sj = stats(ds), ss = R.stats;
  near('servidor MAC', sj.MAC, ss.mac, 0.06); near('servidor CG', sj.cg_x, ss.cg_x, 0.06); near('servidor Vh', sj.Vh, ss.vh, 6e-4); near('servidor Vv', sj.Vv, ss.vv, 6e-5);
  near('servidor carga alar', sj.loading, ss.wing_loading, 0.06); near('servidor y_MAC', sj.y_MAC, ss.mac_y, 0.06);
  let maxd = 0;
  for (const q of R.points) { const p = sectionPoint(ds, q.kind, q.t, q.xa, q.side, getAf); maxd = Math.max(maxd, Math.hypot(p[0] - q.p[0], p[1] - q.p[1], p[2] - q.p[2])); }
  near(`servidor: ${R.points.length} puntos de sección (ala con torsión+diedro, deriva), distancia máx. mm`, maxd, 0, 1e-6);
  let fd = 0;
  for (const q of R.fus) { const D = fuseDims(ds, q.X); fd = Math.max(fd, Math.abs(D.a - q.ab[0]), Math.abs(D.b - q.ab[1]), Math.abs(D.zc - q.zc)); }
  near('servidor: secciones del fuselaje, diferencia máx. mm', fd, 0, 1e-9);
  for (const k of ['wing', 'htail', 'vtail']) {
    const c = ctrlParams(ds, k, getAf), r = R.ctrl[k];
    truthy(`servidor: ${k} superficie de mando ${r ? `${r.sa.toFixed(2)}–${r.sb.toFixed(2)}` : 'ninguna'} / página ${c ? `${c.sa.toFixed(2)}–${c.sb.toFixed(2)}` : 'ninguna'}`,
      (!c && !r) || (c && r && Math.abs(c.sa - r.sa) < 0.05 && Math.abs(c.sb - r.sb) < 0.05));
  }
}

console.log(`\n${n - fails}/${n} comprobaciones bien`);
process.exit(fails ? 1 : 0);
