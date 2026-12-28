// Taller de aviones RC — «La fuerza del ala»: el aire, dibujado. NO es un simulador de fluidos: son líneas que siguen la forma de cada ala y, detrás, el
// remolino que deja cada trozo según la fuerza que YA calculó la red (fuerza_calc.js): de ahí salen la bajada del aire y el giro de las puntas. Donde un
// trozo pide más de lo que su perfil da, la línea se despega y se revuelve. Arriba va más rápido que abajo lo que dice el reparto (± cl/4).
// Todo es una sola malla de cintas: la forma se rehace al cambiar la velocidad; el movimiento lo hace la tarjeta de video.
import * as THREE from 'three';
import { suelto } from './fuerza_vivo.js?v=3';

const PI = Math.PI, NU = 11, NB = 12, ND = 32, NP = NU + NB + ND;       // puntos por línea: antes del ala, sobre ella y detrás
const lerp = (a, b, k) => a + (b - a) * k;
const VS = `attribute vec3 tg; attribute vec4 a; attribute vec2 b; uniform vec2 res; uniform float w, fase, tiempo; uniform vec3 arriba; varying float vS, vA, vK, vL;
void main(){ vec3 p = position; float t = a.z;
  p += t * (arriba * (sin(a.y * 33. - tiempo * 6. + b.y * 40.) + .35 * sin(a.y * 52. - tiempo * 9. + b.y * 90.)) + vec3(0., 1., 0.) * .8 * sin(a.y * 41. - tiempo * 7. + b.y * 70.));
  vec4 c = projectionMatrix * modelViewMatrix * vec4(p, 1.), e = projectionMatrix * modelViewMatrix * vec4(p + tg, 1.);
  vec2 q = (e.xy / e.w - c.xy / c.w) * res; float l = length(q); q = l > 1e-4 ? q / l : vec2(1., 0.);
  c.xy += vec2(-q.y, q.x) * a.x * w / res * 2. * c.w; gl_Position = c; vS = a.y - fase; vA = a.w; vK = b.x; vL = a.x; vS = vS * 2.6 + b.y * 7.; }`;
const FS = `varying float vS, vA, vK, vL;
void main(){ float q = fract(vS), h = q * q * q * smoothstep(1., .94, q); vec3 c = mix(vec3(.80, .93, 1.), vec3(1., .72, .62), vK);
  gl_FragColor = vec4(mix(c, vec3(1.), h * (1. - vK) * .7), vA * (.24 + .76 * h) * smoothstep(1., .45, abs(vL))); }`;

/* m, B: modelo y red; pieles: [{Q}] de fuerza_geo.skin (mm, lado derecho); cg: [x, z] en mm; b: envergadura en mm */
export function aire(m, B, pieles, cg, b) {
  const u = { res: { value: new THREE.Vector2(1, 1) }, w: { value: 1.5 }, fase: { value: 0 }, tiempo: { value: 0 }, arriba: { value: new THREE.Vector3(0, 0, 1) } };
  const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false, side: THREE.DoubleSide });
  const obj = new THREE.Mesh(new THREE.BufferGeometry(), mat); obj.frustumCulled = false; obj.renderOrder = 3;
  const de = pieles.map((_, si) => B.strips.map((s, i) => (s.si === si ? i : -1)).filter((i) => i >= 0));
  let L = [], P, G, A, C, lite = false;

  // las líneas: por ala y lado, repartidas de la raíz a la punta; dos por encima (una pegada, otra más alta) y una por debajo
  function lineas(poco) {
    lite = poco; L = []; const alas = m.surfs.filter((s) => s.lift).length, n = Math.max(3, Math.round((poco ? 5 : 7) / alas ** 0.45)); let s0 = 0; const rnd = () => (s0 = (s0 + 0.618034) % 1);
    m.surfs.forEach((s, si) => { const Q = pieles[si].Q, k = s.lift ? (s.id !== 'wing' && m.layout === 'canard' ? 3 : n) : poco ? 0 : 2;
      for (const sg of [1, -1]) {
        for (let i = 0; i < k; i++) { const t = s.lift ? 0.13 + 0.82 * (i + 0.5) / k : 0.3 + 0.4 * i, z = seccion(Q, t);
          for (const [cara, h] of !s.lift ? [['up', 0.08]] : poco ? [['up', 0.05], ['lo', 0.08]] : [['up', 0.045], ['up', 0.19], ['lo', 0.08]]) L.push({ si, sg, t, cara, h, z, r: rnd() }); }
        if (s.lift) for (let i = 0; i < (poco ? 1 : 2); i++) L.push({ si, sg, t: 1, punta: true, g: i * PI, z: seccion(Q, 0.985), r: rnd() });
      } });
    const nv = L.length * NP * 2, I = new Uint32Array(L.length * (NP - 1) * 6); P = new Float32Array(nv * 3); G = new Float32Array(nv * 3); A = new Float32Array(nv * 4); C = new Float32Array(nv * 2);
    for (let l = 0, k = 0; l < L.length; l++) for (let i = 0; i < NP - 1; i++) { const v = (l * NP + i) * 2; I.set([v, v + 1, v + 2, v + 1, v + 3, v + 2], k); k += 6; }
    obj.geometry.dispose(); const g = obj.geometry = new THREE.BufferGeometry(); g.setIndex(new THREE.BufferAttribute(I, 1));
    for (const [n, a, z] of [['position', P, 3], ['tg', G, 3], ['a', A, 4], ['b', C, 2]]) g.setAttribute(n, new THREE.BufferAttribute(a, z).setUsage(THREE.DynamicDrawUsage));
  }
  function seccion(Q, t) { let k = 1; while (k < Q.length - 1 && Q[k].t < t) k++; const a = Q[k - 1], c = Q[k], f = Math.min(1, Math.max(0, (t - a.t) / (c.t - a.t || 1))), mix = (x, y) => x.map((p, i) => p.map((v, j) => lerp(v, y[i][j], f))); return { up: mix(a.up, c.up), lo: mix(a.lo, c.lo) }; }

  /* f: el vuelo; al: ángulo con que le llega el aire (rad); cae: hay trozos sueltos; k: parte de la fuerza que queda (delta, más lento que su mínima) */
  function set(f, al, cae, k0 = 1) {
    const ca = Math.cos(al), sa = Math.sin(al), W = (p, sg) => { const x = p[0] - cg[0], z = p[2] - cg[1]; return [x * ca + z * sa, sg * p[1], z * ca - x * sa]; };
    u.arriba.value.set(-sa, 0, ca);                                     // «arriba» del aire, en el marco del avión
    const cede = (q) => (q.sep != null ? (q.sep < 0.03 || !m.surfs[q.si].lift ? 0 : q.sep) : cae && m.surfs[q.si].lift && !m.delta ? suelto(q.u) : 0), alas = de.map((I) => I.map((i) => (k0 === 1 ? f.strips[i] : { ...f.strips[i], cl: f.strips[i].cl * k0 })));
    const dato = (si, t, k) => { const S = alas[si]; if (t <= S[0].t) return k(S[0]); for (let j = 1; j < S.length; j++) if (t <= S[j].t) return lerp(k(S[j - 1]), k(S[j]), (t - S[j - 1].t) / (S[j].t - S[j - 1].t)); return k(S[S.length - 1]); };
    // los remolinos que salen de cada trozo hacia atrás: entre dos trozos, la diferencia de fuerza
    const X = []; m.surfs.forEach((s, si) => { let antes = 0; const n = s.strips.length, quarter = (e) => [0, 1, 2].map((i) => (e[0][i] + (e[1][i] - e[0][i]) * 0.25) * 1000);
      for (let j = 0; j <= n; j++) { const q = alas[si][j], g = q ? q.cl * q.c / 2 * 1000 * (q.sep != null ? 1 : (1 - 0.6 * cede(q)) / (cede(q) ? q.u : 1)) : 0, p = W(quarter(j < n ? s.strips[j].a : s.strips[n - 1].b), 1); X.push(p[0], p[1], p[2], antes - g); antes = g; } });
    const e2 = (0.025 * b) ** 2, V = [0, 0], campo = (x, y, z) => { let vy = 0, vz = 0; for (let k = 0; k < X.length; k += 4) { const dx = x - X[k], dz = z - X[k + 2]; for (const sg of [1, -1]) { const dy = y - sg * X[k + 1], r2 = dy * dy + dz * dz + e2, h = sg * X[k + 3] * (1 + dx / Math.sqrt(dx * dx + r2)) / (4 * PI * r2); vy -= h * dz; vz += h * dy; } } V[0] = vy; V[1] = vz; };
    const T = Array.from({ length: NP }, () => [0, 0, 0, 0, 0, 0]);         // x, y, z (marco del aire), revuelto, visible, rapidez
    L.forEach((l, li) => {
      const sec = l.z, c = Math.hypot(...[0, 1, 2].map((i) => sec.up[14][i] - sec.up[0][i])), cl = dato(l.si, l.t, (q) => q.cl), s = l.cara === 'up' ? dato(l.si, l.t, cede) : 0, le = W(sec.up[0], l.sg), te = W(sec.up[14], l.sg), largo = b * (lite ? 0.55 : 0.75); let i0, x, y, z, pend, rap = 1;
      if (l.punta) {                                                      // la punta: el aire de abajo se cuela por fuera hacia arriba
        const vueltas = 0.5 + 2.3 * Math.min(1.4, Math.abs(cl)), sen = Math.sign(cl) || 1; let cy = te[1], cz = te[2]; const x0 = le[0] + 0.35 * (te[0] - le[0]);
        for (let i = 0; i < NP; i++) { const k = i / (NP - 1), xx = lerp(x0, te[0] + largo * 1.1, k), dx = (te[0] + largo * 1.1 - x0) / (NP - 1); if (xx > te[0]) { campo(xx, cy, cz); cy += V[0] * dx * 0.6; cz += V[1] * dx; } else cz = lerp(le[2], te[2], (xx - le[0]) / (te[0] - le[0]));
          const fi = -PI / 2 * sen + l.g + sen * k * vueltas * 2 * PI, r = b * (0.006 + 0.022 * Math.sqrt(k)) * (0.6 + 0.5 * Math.min(1.3, Math.abs(cl))); T[i] = [xx, cy + l.sg * r * Math.cos(fi), cz + r * Math.sin(fi), 0, 0.95 * Math.min(1, k * 9) * (1 - k) ** 0.8 * Math.min(1, 0.25 + Math.abs(cl)), 1]; }
      } else {
        const cara = sec[l.cara].map((p) => W(p, l.sg)), otra = sec[l.cara === 'up' ? 'lo' : 'up'].map((p) => W(p, l.sg)), nn = [0, 1, 2].map((i) => cara[7][i] - otra[7][i]), nl = Math.hypot(...nn), N = nn.map((v) => v / nl);
        rap = 1 + (l.cara === 'up' ? 1 : -1) * Math.max(-0.35, Math.min(0.4, cl / 4)) * (1 - 0.7 * s);
        // sobre el ala: pegada a ella; si ese trozo soltó, se separa desde cerca del borde de delante
        const xs = alas[l.si][0].sep != null ? Math.max(0.08, 1 - s) : lerp(0.75, 0.1, s), sale = []; for (let j = 3; j < 15; j++) sale.push(cara[j].map((v, i) => v + N[i] * l.h * c));
        const S0 = sale[0], S1 = sale[2], pin = Math.max(-0.6, Math.min(0.9, (S1[2] - S0[2]) / Math.max(1e-6, S1[0] - S0[0]))), xa = le[0] - 1.15 * c, za = S0[2] - (l.cara === 'up' ? 0.22 : 0.1) * c * Math.max(-0.5, Math.min(1.4, cl)) * (l.h > 0.1 ? 0.75 : 1), H = S0[0] - xa;
        for (let i = 0; i < NU; i++) { const k = i / NU, k2 = k * k, k3 = k2 * k; T[i] = [xa + H * k, S0[1], (2 * k3 - 3 * k2 + 1) * za + (-2 * k3 + 3 * k2) * S0[2] + (k3 - k2) * pin * H, 0, 0.9 * Math.min(1, k * 2.5), lerp(1, rap, k3)]; }
        let sep = null; for (let j = 0; j < NB; j++) { const p = sale[j], f0 = (p[0] - le[0]) / (te[0] - le[0]); let zz = p[2], rv = 0; if (s > 0.01 && f0 > xs) { sep = sep || [p[0], p[2]]; const D = p[0] - sep[0]; zz = lerp(p[2], Math.max(p[2], sep[1] + 0.16 * D), s); rv = s * Math.min(1, D / (0.6 * c)) * 0.055 * c; } T[NU + j] = [p[0], p[1], zz, rv, 0.95, rap]; }
        i0 = NU + NB; const q1 = T[i0 - 1], q0 = T[i0 - 4]; [x, y, z] = q1; pend = lerp(Math.max(-0.5, Math.min(0.5, (q1[2] - q0[2]) / (q1[0] - q0[0]))), 0.05, s); const xt = x;
        for (let i = 0; i < ND; i++) { const k = (i + 1) / ND, xx = xt + largo * (0.45 * k + 0.55 * k * k), dx = xx - x; campo(x + dx / 2, y, z); const q = Math.exp(-(x - xt) / (0.45 * c)); y += V[0] * dx; z += (V[1] * (1 - q) + pend * q) * dx; x = xx; T[i0 + i] = [x, y, z, s * c * (0.055 + 0.05 * k), 0.95 * (1 - k) ** 0.9, lerp(rap, 1, Math.min(1, 2 * k))]; }
      }
      // a la malla: de vuelta al marco del avión, con la dirección en cada punto y el recorrido (para que los destellos corran)
      let S = 0; for (let i = 0; i < NP; i++) {
        const p = T[i], n = T[Math.min(NP - 1, i + 1)], o = T[Math.max(0, i - 1)], tx = n[0] - o[0], ty = n[1] - o[1], tz = n[2] - o[2]; if (i) S += Math.hypot(p[0] - o[0], p[1] - o[1], p[2] - o[2]) / b / p[5];
        const tl = Math.hypot(tx, ty, tz) || 1; for (let k = 0; k < 2; k++) { const v = (li * NP + i) * 2 + k; P[3 * v] = p[0] * ca - p[2] * sa + cg[0]; P[3 * v + 1] = p[1]; P[3 * v + 2] = p[0] * sa + p[2] * ca + cg[1]; G[3 * v] = (tx * ca - tz * sa) / tl; G[3 * v + 1] = ty / tl; G[3 * v + 2] = (tx * sa + tz * ca) / tl; A[4 * v] = k ? 1 : -1; A[4 * v + 1] = S; A[4 * v + 2] = p[3]; A[4 * v + 3] = p[4]; C[2 * v] = p[3] > 0 ? Math.min(1, p[3] / (0.03 * c)) : 0; C[2 * v + 1] = l.r; }
      }
    });
    for (const n of ['position', 'tg', 'a', 'b']) obj.geometry.attributes[n].needsUpdate = true;
  }
  lineas(false);
  return { obj, set, lineas, get n() { return L.length; }, get lite() { return lite; }, malla: () => ({ P, A, NP, L }),
    corre(dt, v) { u.fase.value = (u.fase.value + dt * v) % (50 / 2.6); u.tiempo.value += dt * (0.5 + 0.5 * v); if (u.tiempo.value > 900) u.tiempo.value = 0; }, tam(w, h, px) { u.res.value.set(w * px, h * px); u.w.value = 1.45 * px; }, dispose() { obj.geometry.dispose(); mat.dispose(); } };
}
