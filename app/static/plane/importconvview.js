// Taller de aviones RC — «Convertir»: la vista 3D. Primero la piel del modelo pintada por piezas con sus cortes; cada pieza de verdad la sustituye al llegar.
//   createStage(box, {THREE, Orbit}) → {skin(P, L), part(pz, i), stale(Set de i), bad(Set), mode('model'|'joint'|'apart'|'inside'), gear(L, eq, F), scale(k), look, turn, handles, dispose}
// Milímetros del avión: x hacia atrás, y a la derecha, z arriba. Sin textos. Nada queda vivo después de dispose().
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const TONE = { body: [0xe4e8ec, 0xbccad6], wing: [0x6db3ea, 0x9bcdf2], canard: [0x6db3ea, 0x9bcdf2], htail: [0x86cf8f, 0xaee0b4], fin: [0xbb9be0, 0xd3bdee], pod: [0xe8b563, 0xf0cd93] }, MOVE = 0xff8f6b, HATCH = 0x5fd0c8, BAD = 0xff5a4d, OWN = 0xff8cc6;
export const GEAR = { tube: '#c2f04a', motor: '#ff9d5c', batt: '#ffd21f', servo: '#ff6fa8', cg: '#ffffff', own: '#ff8cc6', off: '#ff5a4d' };
const LOOSE = /horn/;                                                    // piezas que se pegan después: no nacen de la piel, sólo se enseñan aparte
export const toneOf = (p, n) => (p.move || /aileron|elevator|rudder|horn/.test(p.id) ? MOVE : /hatch|cradle/.test(p.id) ? HATCH : (TONE[Object.keys(TONE).find((k) => (p.group || p.id).startsWith(k))] || TONE.wing)[n % 2]);

export function createStage(box, { THREE, Orbit }) {
  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true }), cv = R.domElement; R.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); box.prepend(cv); cv.setAttribute('aria-hidden', 'true');
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, 5, 60000), sun = new THREE.DirectionalLight(0xffffff, 2.1), root = new THREE.Group(), inner = new THREE.Group(), floor = new THREE.GridHelper(6000, 60, 0x35506a, 0x223648);
  cam.up.set(0, 0, 1); floor.rotation.x = Math.PI / 2; scene.add(new THREE.HemisphereLight(0xffffff, 0x51657a, 1.4), sun, sun.target, floor, root); root.add(inner);
  const orbit = new Orbit(cam, cv); orbit.enablePan = false; orbit.enableDamping = false;
  let dead = false, raf = 0, base = 1000, mode = 'joint', ex = 0, want = 0, last = 0, lines = null, bb = new THREE.Box3(), lost = false, first = true, drawn = [], orig = [], raw = null;
  let G = [];                                                             // por pieza: {p, off, objs:[mallas de la piel], real:[mallas hechas], tone, stale, bad}
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const free = (o) => o.traverse((n) => { if (n.geometry && !n.userData.shared) n.geometry.dispose(); if (n.material) n.material.dispose(); });
  function frame() {
    raf = 0; if (dead || lost) return; const t = performance.now(), dt = Math.min(60, t - last); last = t;
    if (ex !== want) { ex = still.matches || Math.abs(want - ex) < 0.01 ? want : ex + (want - ex) * (1 - Math.exp(-dt / 90)); place(); if (ex !== want) draw(); }
    sun.position.copy(cam.position).add(new THREE.Vector3(0, 0, base * 0.8)); sun.target.position.copy(orbit.target); sun.target.updateMatrixWorld(); R.render(scene, cam); for (const f of drawn) f();
  }
  const draw = () => { if (!dead && !raf) raf = requestAnimationFrame(frame); };
  const size = () => { const w = box.clientWidth, h = box.clientHeight; if (!w || !h || dead) return; R.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); fit(); draw(); }, ro = new ResizeObserver(size); ro.observe(box); orbit.addEventListener('change', draw);
  cv.addEventListener('webglcontextlost', (e) => { e.preventDefault(); lost = true; }); cv.addEventListener('webglcontextrestored', () => { lost = false; draw(); });

  /* rayado de «se está rehaciendo»: encima del color de la pieza, sin texturas */
  function material(tone, striped) {
    const m = new THREE.MeshLambertMaterial({ color: tone, flatShading: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
    if (striped) { m.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace('#include <dithering_fragment>', '#include <dithering_fragment>\n if (mod(gl_FragCoord.x + gl_FragCoord.y, 16.0) < 6.0) gl_FragColor.rgb *= 0.55;'); }; m.customProgramCacheKey = () => 'rayas'; } return m;
  }
  const see = (m) => { const x = mode === 'inside'; m.transparent = x; m.opacity = x ? 0.16 : 1; m.depthWrite = !x; };
  function paint(g) { for (const m of [...g.objs, ...g.real]) { m.material.dispose(); m.material = material(g.bad ? BAD : m.userData.skin ? g.base : g.tone, g.stale); see(m.material); } }
  const mine = () => { if (!raw || orig.length) return; const { own, ow } = raw; for (const off of [false, true]) { let c = 0; for (const v of ow) if ((v === 254) === off) c++; if (!c) continue; const A = new Float32Array(9 * c); c = 0; for (let t = 0; t < ow.length; t++) if ((ow[t] === 254) === off) A.set(own.subarray(9 * t, 9 * t + 9), 9 * c++); const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(A, 3)); const m = new THREE.Mesh(geo, material(off ? BAD : OWN, false)); m.userData.gone = off; orig.push(m); root.add(m); } };      // su modelo, tal como vino; en rojo, lo que se quitó. Sólo se arma al pedir «Original»
  function place() { if (mode === 'model') mine(); const was = mode === 'model' && orig.length > 0; for (const m of orig) m.visible = was; for (const g of G) { for (const m of g.objs) m.visible = !was && !g.real.length; for (const m of g.real) m.visible = !was; } for (const g of G) for (const m of [...g.objs, ...g.real]) m.position.set(g.off[0] * ex, g.off[1] * ex * (m.userData.left ? -1 : 1), g.off[2] * ex); for (const g of G) if (LOOSE.test(g.p.id)) for (const m of g.real) m.visible = mode === 'apart'; if (lines) lines.visible = ex < 0.02 && mode === 'joint'; }
  /* cuánto se aparta cada pieza: lo que hay de su centro al del avión, más un empujón a lo que se mueve o se abre */
  function offsets(L) {
    const c = bb.getCenter(new THREE.Vector3()), S = bb.getSize(new THREE.Vector3()).length() || 1000;
    for (const g of G) { const p = g.p, m = [0, 1, 2].map((i) => (p.lo[i] + p.hi[i]) / 2).map((v, i) => (Number.isFinite(v) ? v : c.getComponent(i))), o = [0.34 * (m[0] - c.x), p.side ? 0.34 * m[1] + 0.03 * S : 0, 0.3 * (m[2] - c.z)]; if (toneOf(p, 0) === MOVE) o[0] += 0.05 * S; if (/hatch/.test(p.id)) o[2] += 0.09 * S; else if (/cradle/.test(p.id)) o[2] -= 0.12 * S; else if (p.group === 'fin') o[2] += 0.05 * S; else if (p.group === 'pod') { o[2] -= 0.07 * S; o[0] -= 0.03 * S; } g.off = o; }
  }
  const need = () => {
    const w = cam.position.clone().sub(orbit.target).normalize(), u = new THREE.Vector3().crossVectors(cam.up, w), tv = Math.tan(16 * Math.PI / 180) * 0.88, th = tv * cam.aspect; if (u.lengthSq() < 1e-9) u.set(0, -1, 0); u.normalize(); const up = new THREE.Vector3().crossVectors(w, u), v = new THREE.Vector3(), k = root.scale.x; let d = 60;
    for (const g of G) for (const m of g.objs) { const A = m.geometry.attributes.position, st = Math.max(1, Math.floor(A.count / 160)), o = [g.off[0], g.off[1] * (m.userData.left ? -1 : 1), g.off[2]]; for (let i = 0; i < A.count; i += st) { v.set((A.array[3 * i] + o[0] * want) * k, (A.array[3 * i + 1] + o[1] * want) * k, (A.array[3 * i + 2] + o[2] * want) * k).sub(orbit.target); d = Math.max(d, v.dot(w) + Math.max(Math.abs(v.dot(u)) / th, Math.abs(v.dot(up)) / tv)); } } return d;
  };
  function fit(keep = true) { if (!G.length) return; const d = cam.position.clone().sub(orbit.target), l = d.length(), z = keep ? clamp(l / base, 0.25, 1) : 1; base = need(); if (l > 0) cam.position.copy(orbit.target).addScaledVector(d, base * z / l); orbit.minDistance = base * 0.12; orbit.maxDistance = base * 2.2; orbit.update(); }
  const DIR = { iso: [-1, -0.95, 0.75], top: [-0.001, 0, 1], side: [0, -1, 0.02], front: [-1, 0, 0.02], cuts: [-0.55, -0.35, 1] };
  function look(n) { orbit.target.copy(bb.getCenter(new THREE.Vector3()).multiplyScalar(root.scale.x)); cam.position.copy(orbit.target).addScaledVector(new THREE.Vector3(...DIR[n]).normalize(), 1000); fit(false); draw(); }

  const api = {
    el: box, draw, box3: () => bb,
    /* P = triángulos en mm del avión; L.owner dice de quién es cada uno. Devuelve la x del morro ya sin lo quitado */
    skin(P, L, done = new Map()) {
      const own = P, ow = L.owner; if (L.skin) P = L.skin.P;
      for (const m of [...orig, ...G.flatMap((g) => [...g.objs, ...g.real])]) { root.remove(m); m.geometry.dispose(); m.material.dispose(); } orig = []; G = []; if (lines) { root.remove(lines); lines.geometry.dispose(); lines.material.dispose(); lines = null; }
      const n = P.length / 9, W = L.skin ? L.skin.O : ow, k = L.parts.length, cnt = new Uint32Array(2 * k), side = (t) => P[9 * t + 1] + P[9 * t + 4] + P[9 * t + 7] < 0; bb.makeEmpty(); let a = [1e9, 1e9, 1e9], b = [-1e9, -1e9, -1e9];
      for (let t = 0; t < n; t++) if (W[t] < k) cnt[2 * W[t] + (side(t) ? 1 : 0)]++; const buf = Array.from(cnt, (c) => new Float32Array(9 * c)), at = new Uint32Array(2 * k);
      for (let t = 0; t < n; t++) { if (!(W[t] < k)) continue; const i = 2 * W[t] + (side(t) ? 1 : 0), B = buf[i]; let o = at[i]; for (let q = 9 * t; q < 9 * t + 9; q++) { const v = P[q], j = q % 3; B[o++] = v; if (v < a[j]) a[j] = v; if (v > b[j]) b[j] = v; } at[i] = o; }
      if (a[0] > b[0]) { a = [0, 0, 0]; b = [1, 1, 1]; } bb.min.set(...a); bb.max.set(...b); const num = {};
      raw = L.skin ? { own, ow } : null;
      G = L.parts.map((p, i) => {
        const w = p.group || 'x', g = { p, objs: [], real: [], off: [0, 0, 0], stale: true, bad: false, tone: 0, base: (TONE[w] || TONE.wing)[0] }; num[w] = (num[w] ?? -1) + 1; g.tone = toneOf(p, num[w]);
        for (const s of [0, 1]) { const B = buf[2 * i + s]; if (!B.length) continue; const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(B, 3)); const m = new THREE.Mesh(geo, material(g.base, false)); m.userData.left = !!(p.side && s); m.userData.skin = true;      // (de un solo tono: los triángulos grandes caen a los dos lados de un corte y saldría a dientes; el corte exacto lo dicen las líneas)
          see(m.material); g.objs.push(m); root.add(m); } return g;
      });
      offsets(L); if (L.lines && L.lines.length) { const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(L.lines, 3)); lines = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: 0x0b1420, toneMapped: false })); lines.renderOrder = 3; root.add(lines); }
      L.parts.forEach((p, i) => { const z = done.get(p.key); if (z) api.part(z, i, true); else G[i].stale = false; }); root.scale.setScalar(1); floor.position.z = a[2] - 2; place(); if (first) { first = false; look('iso'); } else { orbit.target.copy(bb.getCenter(new THREE.Vector3())); fit(); } draw(); return a[0];
    },
    /* la pieza de verdad: la piel de esa pieza se esconde (sigue ahí para medir el encuadre) */
    part(z, i, quiet) {
      const g = G[i]; if (!g) return; g.stale = false; g.bad = !z.ok; if (!z.V || !z.V.length) { paint(g); if (!quiet) draw(); return; } for (const m of g.real) { root.remove(m); m.geometry.dispose(); m.material.dispose(); } g.real = [];
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(z.V, 3)); geo.setIndex(new THREE.BufferAttribute(z.T, 1)); const mk = (left) => { const h = left ? geo.clone() : geo; if (left) h.scale(1, -1, 1); const m = new THREE.Mesh(h, material(g.bad ? BAD : g.tone, false)); m.userData.left = left; see(m.material); root.add(m); g.real.push(m); }; mk(false); if (g.p.side) mk(true);
      for (const m of g.objs) m.visible = false; if (!quiet) { place(); draw(); }
    },
    stale(S) { G.forEach((g, i) => { const v = S.has(i); if (v !== g.stale) { g.stale = v; paint(g); } }); draw(); },
    mode(m) { if (m === mode) return; mode = m; want = m === 'apart' ? 1 : 0; for (const g of G) for (const o of [...g.objs, ...g.real]) see(o.material); for (const g of G) for (const o of [...g.objs, ...g.real]) o.material.needsUpdate = true; inner.visible = m === 'inside'; place(); fit(); last = performance.now(); draw(); },
    /* lo de dentro, dibujado con sus medidas: tubos, motor, batería, servos y el punto de equilibrio */
    gear(L, eq, F) {
      free(inner); inner.clear(); inner.visible = mode === 'inside'; const mat = (c) => new THREE.MeshLambertMaterial({ color: c }), add = (geo, c, p, side, q) => { for (const s of side ? [1, -1] : [1]) { const m = new THREE.Mesh(s < 0 ? geo.clone() : geo, mat(c)); m.position.set(p[0], s * p[1], p[2]); if (q) m.quaternion.copy(s < 0 ? new THREE.Quaternion(-q.x, q.y, -q.z, q.w) : q); inner.add(m); } }, Y = new THREE.Vector3(0, 1, 0), ok = (...v) => v.every(Number.isFinite);
      for (const t of L.tubes || []) { if (!t.a || !t.b || !ok(...t.a, ...t.b)) continue; const a = new THREE.Vector3(...t.a), b = new THREE.Vector3(...t.b), v = b.clone().sub(a); add(new THREE.CylinderGeometry(t.d / 2, t.d / 2, v.length(), 14), GEAR.tube, a.add(b).multiplyScalar(0.5).toArray(), t.side !== 0, new THREE.Quaternion().setFromUnitVectors(Y, v.normalize())); }
      for (const m of L.motors || []) if (ok(m.x, m.y || 0, m.z || 0)) { const e = /^edf/.test(m.kind), r = e ? (m.d || 40) / 2 : 14, q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2); add(new THREE.CylinderGeometry(r, r, e ? 0.8 * (m.d || 40) : 26, 28, 1, false), GEAR.motor, [m.x, m.y || 0, m.z || 0], !!m.side, q); }
      for (const s of L.servos || []) if (ok(s.x, s.y, s.z)) { const v = (eq && eq.servo) || { l: 23, w: 12, h: 23 }; add(new THREE.BoxGeometry(v.l, v.h > 20 ? 12 : v.w, 10), GEAR.servo, [s.x, s.y, s.z], !!s.side); }
      const B = L.batt; if (B && ok(B.x, B.l, B.w, B.h)) add(new THREE.BoxGeometry(B.l, B.w, B.h), GEAR.batt, [B.x, 0, B.z || 0], false); const c = F && F.cg && F.cg[1]; if (ok(c)) { const s = Math.max(5, 0.009 * (bb.max.y - bb.min.y)); add(new THREE.SphereGeometry(s, 20, 14), GEAR.cg, [c, 0, B && B.z || bb.getCenter(new THREE.Vector3()).z], false); }
      draw();
    },
    scale(k) { root.scale.setScalar(k); orbit.target.copy(bb.getCenter(new THREE.Vector3()).multiplyScalar(k)); floor.position.z = bb.min.z * k - 2; fit(); draw(); },
    look, turn(a, b, z = 1) { const S = new THREE.Spherical(), m = new THREE.Matrix4(), d = cam.position.clone().sub(orbit.target).applyMatrix4(m.makeRotationX(-Math.PI / 2)); S.setFromVector3(d); S.theta += a; S.phi = clamp(S.phi + b, 0.02, Math.PI - 0.02); S.radius = clamp(S.radius * z, orbit.minDistance, orbit.maxDistance); cam.position.copy(orbit.target).add(d.setFromSpherical(S).applyMatrix4(m.makeRotationX(Math.PI / 2))); orbit.update(); draw(); },
    /* punto del avión → píxeles de la vista, y cuántos píxeles mide un milímetro en esa dirección (para arrastrar un corte) */
    at(p) { const v = new THREE.Vector3(...p).multiplyScalar(root.scale.x).project(cam); return [(v.x + 1) / 2 * box.clientWidth, (1 - v.y) / 2 * box.clientHeight, v.z < 1]; },
    onDraw(f) { drawn = f ? [f] : []; draw(); },
    /* dónde poner el tirador de un corte: lo más alto de su línea sobre la piel */
    top(ax, v) { if (!lines) return null; const A = lines.geometry.attributes.position.array; let b = null; for (let i = 0; i < A.length; i += 3) if (Math.abs(A[i + ax] - v) < 1.5 && (ax || Math.abs(A[i + 1]) < 0.25 * (bb.max.y - bb.min.y)) && (!b || A[i + 2] > b[2])) b = [A[i], A[i + 1], A[i + 2]]; return b; },
    stats: () => ({ parts: G.length, real: G.filter((g) => g.real.length).length, orig: orig.filter((m) => m.visible).length, off: orig.some((m) => m.userData.gone), stale: G.filter((g) => g.stale).length, bad: G.filter((g) => g.bad).length, ex, mode, inner: inner.children.length, geos: R.info.memory.geometries, calls: R.info.render.calls }),
    dispose() { if (dead) return; dead = true; cancelAnimationFrame(raf); ro.disconnect(); orbit.dispose(); free(scene); G = []; drawn = []; R.dispose(); R.forceContextLoss(); cv.remove(); },
  };
  size(); return api;
}
