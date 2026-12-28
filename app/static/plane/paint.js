// Taller de aviones RC — esquemas de pintura (contrato v3 §1.7): sólo vista previa y guía de colores, sin insignias reales.
// SCHEMES y PALETTES para los selectores, paintOf(d) → pintura completa, schemeSvg() → miniatura, y el sombreador que usa finish.js.
// Coordenadas de pintura de cada vértice (geom.js / bodygeo.js): alas y colas (t raíz→punta, fracción de cuerda, cara ±1); cuerpos (u a lo largo, v de abajo a arriba, 0).

export const SCHEMES = [
  { id: 'solid', name: 'Liso', desc: 'Un color, con la punta de la deriva y el morro en el segundo. El más fácil de imprimir.' },
  { id: 'stripe', name: 'Franjas', desc: 'Franja a lo largo del cuerpo y banda cerca de las puntas: se ve bien desde lejos.' },
  { id: 'scallops', name: 'Ondas', desc: 'Puntas de llama en el borde de ataque, como los biplanos de los años 30.' },
  { id: 'bands', name: 'Bandas', desc: 'Bandas anchas en alas y cola: ayudan a saber cómo va orientado.' },
  { id: 'sunburst', name: 'Rayos de sol', desc: 'Rayos en la cara de arriba y liso por debajo: se distingue al momento si vuela del revés.' },
  { id: 'checker', name: 'Cuadros', desc: 'Damero en puntas, timón y morro.' },
  { id: 'camo_simple', name: 'Camuflaje', desc: 'Dos tonos por arriba y uno claro por debajo.' },
];
const byId = Object.fromEntries(SCHEMES.map((s, i) => [s.id, { ...s, i }]));
export const PALETTES = [
  { id: 'crema', name: 'Crema y rojo', c1: '#f4efe2', c2: '#c8322b', c3: '#1d2a44' },
  { id: 'cielo', name: 'Blanco y azul', c1: '#f6f8fa', c2: '#1f6fb2', c3: '#e8852a' },
  { id: 'sol', name: 'Amarillo y negro', c1: '#f3c733', c2: '#1b1d22', c3: '#f7f7f5' },
  { id: 'menta', name: 'Marfil y verde', c1: '#f7f3e8', c2: '#1f8a70', c3: '#24324a' },
  { id: 'fuego', name: 'Rojo y blanco', c1: '#c8322b', c2: '#f4f4f0', c3: '#1b1d22' },
  { id: 'noche', name: 'Azul y oro', c1: '#24406a', c2: '#e0a93b', c3: '#f2f2ea' },
  { id: 'campo', name: 'Verde y tierra', c1: '#6f7f5a', c2: '#8a7450', c3: '#b9c4cc' },
  { id: 'acero', name: 'Gris y naranja', c1: '#d5dbe2', c2: '#e8672a', c3: '#2a3342' },
];
const HEX = /^#[0-9a-f]{6}$/i;
export const PAINT_DEF = { scheme: 'solid', c1: '#e8eaee', c2: '#d8433b', c3: '#22314f' };   // (los mismos que el servidor)
export function paintOf(d) {
  const p = (d && d.paint) || {};
  return { scheme: byId[p.scheme] ? p.scheme : 'solid', c1: HEX.test(p.c1) ? p.c1 : PAINT_DEF.c1, c2: HEX.test(p.c2) ? p.c2 : PAINT_DEF.c2, c3: HEX.test(p.c3) ? p.c3 : PAINT_DEF.c3 };
}
export const schemeIndex = (id) => (byId[id] || byId.solid).i;

// ------------------------------------------------------------------ miniatura (planta de un avión con el esquema)
let uid = 0;
export function schemeSvg(scheme, c1, c2, c3, { w = 96, h = 64, cls = 'scheme-svg' } = {}) {
  const id = `sch${++uid}`, wing = 'M4 30 L44 22 H56 L96 30 V38 Q96 42 91 42 H9 Q4 42 4 38 Z', tail = 'M34 66 L47 61 H53 L66 66 V72 H34 Z', fus = 'M50 4 Q56 6 56 20 L55 48 L52 74 H48 L45 48 L44 20 Q44 6 50 4 Z';
  const R = (x, y, ww, hh, c) => `<rect x="${x}" y="${y}" width="${ww}" height="${hh}" fill="${c}"/>`, both = (x, ww, c, y = 18, hh = 60) => R(x, y, ww, hh, c) + R(100 - x - ww, y, ww, hh, c);
  let W = '', B = '', T = '';
  if (scheme === 'stripe') { W = both(14, 9, c2) + both(25, 1.8, c3); T = both(38, 4, c2, 58, 20); B = R(48, 0, 4, 80, c2); }
  else if (scheme === 'scallops') { for (let k = 0; k < 8; k++) { const x = 4 + k * 11.5; W += `<path d="M${x} 18 H${x + 11.5} V33 Q${x + 11.5} 27 ${x + 5.75} 26 Q${x} 27 ${x} 33 Z" fill="${c2}" stroke="${c3}" stroke-width="1"/>`; } B = R(40, 0, 20, 14, c2); T = R(30, 58, 40, 5.5, c2); }
  else if (scheme === 'bands') { W = both(18, 6, c2) + both(28, 6, c2) + both(0, 9, c3); B = R(40, 52, 20, 4, c2) + R(40, 59, 20, 4, c2) + R(40, 0, 20, 9, c3); T = both(34, 4, c2, 58, 20); }
  else if (scheme === 'sunburst') { for (const s of [1, -1]) for (let k = 0; k < 4; k++) { const a = (k * 2) * 11.25 * Math.PI / 180, b = (k * 2 + 1) * 11.25 * Math.PI / 180; W += `<path d="M50 44 L${50 + s * 70 * Math.cos(a)} ${44 - 70 * Math.sin(a)} L${50 + s * 70 * Math.cos(b)} ${44 - 70 * Math.sin(b)} Z" fill="${c2}"/>`; } B = R(40, 0, 20, 12, c2); T = both(34, 5, c2, 58, 20); }
  else if (scheme === 'checker') { for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) if ((i + j) % 2) W += both(i * 4.2, 4.2, c2, 21 + j * 4.2, 4.2); W += both(25.4, 1.4, c3); B = R(40, 0, 20, 10, c2); T = both(34, 5, c2, 58, 20); }
  else if (scheme === 'camo_simple') { W = `<path d="M0 20 Q14 26 10 34 T26 46 L0 46Z M34 18 Q30 30 40 36 T52 48 L70 48 Q62 34 70 26 T62 18Z M84 18 Q80 32 90 36 T100 30 V18Z" fill="${c2}"/>`; B = `<path d="M40 14 Q52 20 48 30 T60 44 V60 Q46 58 48 48 T40 34Z" fill="${c2}"/>`; T = R(34, 60, 13, 14, c2); }
  else { B = R(40, 0, 20, 9, c2); T = ''; W = ''; }
  return `<svg class="${cls}" viewBox="0 0 100 78" width="${w}" height="${h}" aria-hidden="true"><defs><clipPath id="${id}w"><path d="${wing}"/></clipPath><clipPath id="${id}t"><path d="${tail}"/></clipPath><clipPath id="${id}f"><path d="${fus}"/></clipPath></defs>
    <g stroke="rgba(0,0,0,.35)" stroke-width="1.2"><path d="${tail}" fill="${c1}"/><g clip-path="url(#${id}t)" stroke="none">${T}</g><path d="${wing}" fill="${c1}"/><g clip-path="url(#${id}w)" stroke="none">${W}</g><path d="${fus}" fill="${c1}"/><g clip-path="url(#${id}f)" stroke="none">${B}</g><path d="${tail} ${wing} ${fus}" fill="none" stroke-opacity=".55"/></g></svg>`;
}

// ------------------------------------------------------------------ sombreador (three.js, MeshPhysicalMaterial): patrón según el esquema
export const PAINT_KIND = { wing: 1, wing2: 1, wing3: 1, htail: 1, vtail: 2, fuselage: 3, hatch: 3, float: 6, cowl: 4, nacelle: 4, duct: 3, gear: 5, strut: 5, boom_mount: 5 };
export const PAINT_GLSL = `
  varying vec3 vPaint; varying vec3 vPos;
  uniform bool uPaintOn; uniform vec3 uC1; uniform vec3 uC2; uniform vec3 uC3; uniform int uScheme; uniform float uSpan;
  float pAA(float e, float x) { float w = max(fwidth(x) * .75, 1e-5); return smoothstep(e - w, e + w, x); }
  float pBand(float a, float b, float x) { return pAA(a, x) * (1. - pAA(b, x)); }
  float pHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float pNoise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(pHash(i), pHash(i + vec2(1., 0.)), f.x), mix(pHash(i + vec2(0., 1.)), pHash(i + vec2(1., 1.)), f.x), f.y); }
  float pCheck(vec2 q) { vec2 g = fwidth(q) + 1e-5; vec2 a = 2. * (abs(fract((q - .5 * g) * .5) - .5) - abs(fract((q + .5 * g) * .5) - .5)) / g; return .5 - .5 * a.x * a.y; }
  vec3 paintAt(int kind) {
    float u = vPaint.x, v = vPaint.y, side = vPaint.z, tau = 6.2831853;
    vec3 c = uC1;
    if (kind == 5) return mix(uC3, uC1, .12);
    if (kind == 4 && uScheme != 6 && uScheme != 5) return mix(uC2, uC3, uScheme == 1 ? pBand(.40, .46, v) : 0.);
    if (kind == 6) { c = mix(uC1, uC2, 1. - pAA(.42, v)); return c; }
    if (uScheme == 0) { if (kind == 2) c = mix(c, uC2, pAA(.70, u)); }
    else if (uScheme == 1) {
      if (kind == 1) { c = mix(c, uC2, pBand(.64, .80, u)); c = mix(c, uC3, pBand(.82, .845, u)); }
      else if (kind == 2) { c = mix(c, uC2, pBand(.46, .72, u)); c = mix(c, uC3, pBand(.75, .79, u)); }
      else { float s = v + .10 * smoothstep(.55, 1., u); c = mix(c, uC2, pBand(.42, .58, s)); c = mix(c, uC3, pBand(.345, .385, s)); }
    } else if (uScheme == 2) {
      if (kind == 3) { float s = abs(fract(v * 2.) * 2. - 1.), e = .10 + .20 * pow(s, 1.7); c = mix(c, uC3, 1. - pAA(e + .014, u)); c = mix(c, uC2, 1. - pAA(e, u)); }
      else { float n = kind == 1 ? 4.5 : 1.5, s = abs(fract(u * n) * 2. - 1.), e = .13 + .46 * pow(s, 2.0); c = mix(c, uC3, 1. - pAA(e + .035, v)); c = mix(c, uC2, 1. - pAA(e, v)); }
    } else if (uScheme == 3) {
      if (kind == 1) { c = mix(c, uC2, max(pBand(.40, .52, u), pBand(.60, .72, u))); c = mix(c, uC3, pAA(.86, u)); }
      else if (kind == 2) { float r = pAA(.0, fract(u * 3.5) - .5); c = mix(c, uC2, r * pAA(.60, v)); }
      else { c = mix(c, uC2, max(pBand(.66, .71, u), pBand(.745, .795, u))); c = mix(c, uC3, 1. - pAA(.09, u)); }
    } else if (uScheme == 4) {
      if (kind == 3) { c = mix(c, uC3, 1. - pAA(.115, u)); c = mix(c, uC2, 1. - pAA(.10, u)); }
      else { float a = atan(1.12 - v, max(u, 1e-3) * (kind == 1 ? 3.2 : 1.6)) / 1.5707963 * (kind == 1 ? 9. : 7.), r = pAA(0., abs(fract(a * .5) * 2. - 1.) - .5); if (side >= 0. || kind == 2) c = mix(c, uC2, r); else c = mix(c, uC2, pAA(.80, u)); }
    } else if (uScheme == 5) {
      float s = uSpan * .045;
      if (kind == 1) { c = mix(c, uC2, pAA(.62, u) * pCheck(vec2(abs(vPos.y), vPos.x) / s)); c = mix(c, uC3, pBand(.595, .62, u)); }
      else if (kind == 2) c = mix(c, uC2, pAA(.42, u) * pCheck(vec2(vPos.z, vPos.x) / (s * .8)));
      else if (kind == 4) c = mix(uC1, uC2, pCheck(vec2(floor(v * 6.) + .5 + (fract(v * 6.) - .5), u * 4.)));
      else { c = mix(uC3, c, pAA(.27, v)); c = mix(c, uC2, pBand(.27, .30, v)); }
    } else {
      vec2 q = (kind == 1 ? vPos.xy : vPos.xz + vec2(0., 300.)) / (uSpan * .17);
      float n = pNoise(q) * .65 + pNoise(q * 2.1 + 7.) * .35;
      c = mix(uC1, uC2, pAA(.5, n));
      if (kind == 1) { if (side < 0.) c = uC3; } else if (kind != 2) c = mix(uC3, c, pAA(.30 + .05 * sin(vPos.x * .05), v));
    }
    return c;
  }`;
