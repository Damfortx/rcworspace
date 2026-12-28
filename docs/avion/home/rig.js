// Sin «flat» y con las líneas en su propio búfer: Firefox en Windows (ANGLE/D3D11) resuelve «flat» con un shader de geometría, y ahí las líneas acababan todas en el mismo vértice (captura de un visitante, 24 dic).
// Visor 3D mínimo (WebGL2, sin librerías). Dibuja las mallas de m/*.bin, sacadas del mismo programa que hace las piezas.
const VS = `#version 300 es
precision highp float;precision highp int;
in vec3 P;in vec2 N;in vec2 T;in vec2 K;
uniform mat4 V;uniform vec4 O[128];uniform vec3 C;uniform float S,A,G;uniform vec3 L;uniform mat3 R;
out vec3 n;out vec3 w;out vec3 vPos;out vec3 vPaint;out float vM;
void main(){int k=int(K.y+.5);vec3 p=P*S;vec2 f=N*2.-1.;vec3 q=vec3(f,1.-abs(f.x)-abs(f.y));if(q.z<0.)q.xy=(1.-abs(q.yx))*vec2(q.x<0.?-1.:1.,q.y<0.?-1.:1.);q=normalize(q);
int M=int(K.x+.5);vPaint=vec3(T,M>127?-1.:1.);if(M>127)M-=128;vM=float(M);vPos=p+C;
if(M==11){float c=cos(A),s=sin(A);p.yz=mat2(c,s,-s,c)*p.yz;q.yz=mat2(c,s,-s,c)*q.yz;}else p+=C;
p+=O[k].xyz;p=R*p;q=R*q;if(G>-9e3){p-=L*((p.z-G)/L.z);p.z=G;}n=q;w=p;gl_Position=V*vec4(p,1.);}`;
const FS = `#version 300 es
precision highp float;precision highp int;
in vec3 n;in vec3 w;in vec3 vPos;in vec3 vPaint;in float vM;out vec4 o;int m;
uniform vec3 uC1,uC2,uC3,E,L,F;uniform int uScheme,Q;uniform float uSpan;
/*PAINT*/
void main(){m=int(vM+.5);if(Q>0){o=vec4(0.,.02,.06,Q==1?.42:.5);return;}
vec3 c=uC1;float gl=.35,al=1.;
if(m>0&&m<7)c=paintAt(m);else if(m==7){c=vec3(.55,.78,.92);gl=1.;al=.62;}else if(m==8){c=vec3(.075,.08,.09);gl=.1;}else if(m==9)c=vec3(.12,.14,.17);else if(m==10){c=vec3(.7,.74,.78);gl=.8;}else if(m==11)c=vec3(.1,.11,.13);else if(m==12)c=uC2;else if(m==13)c=vec3(.92);else if(m==14)c=vec3(.95,.83,.62);else if(m==15)c=vec3(.75,.53,.3);else if(m==16)c=vec3(.88,.68,.42);
vec3 e=normalize(E-w),q=normalize(n);if(dot(q,e)<0.)q=-q;c=pow(c,vec3(2.2));
float d=max(dot(q,L),0.),h=q.z*.5+.5;vec3 H=normalize(L+e);float s=pow(max(dot(q,H),0.),46.)*gl,fr=pow(1.-max(dot(q,e),0.),4.)*.16;
float d2=d*d;vec3 r=c*(d*.3+d2*.46+mix(vec3(.1,.12,.17)+F*.22,vec3(.34,.38,.45),h))+s*.5+fr*(F*.6+.25);
r*=1.02;o=vec4(pow(r,vec3(1./2.2)),1.)*al;}`;
const GV = `#version 300 es
precision highp float;in vec2 P;uniform mat4 V;uniform float G,S;uniform vec2 U;out vec2 p;void main(){p=P*S;gl_Position=V*vec4(p+U,G,1.);}`;
const GF = `#version 300 es
precision highp float;in vec2 p;out vec4 o;uniform float S;uniform float K;void main(){vec2 q=p/100.,f=fwidth(q)*1.1,a=abs(fract(q-.5)-.5)/f;float l=1.-min(min(a.x,a.y),1.);vec2 q5=p/500.,f5=fwidth(q5)*1.4,b=abs(fract(q5-.5)-.5)/f5;float l5=1.-min(min(b.x,b.y),1.);float d=1.-smoothstep(.25,.98,length(p)/S);o=vec4(0.,.02,.08,1.)*max(l*.13,l5*.24)*d*K;}`;
const CACHE = {};
const load = (id) => CACHE[id] || (CACHE[id] = fetch(`m/${id}.bin`).then((r) => { if (!r.ok) throw Error(r.status); return r.arrayBuffer(); }).then(unpack).catch((e) => { delete CACHE[id]; throw e; }));
function unpack(buf) {                                                       // bloques de bytes con diferencias → vértices; la mitad izquierda se saca de la derecha
  const B = new Uint8Array(buf), hl = B[0] | B[1] << 8, h = JSON.parse(new TextDecoder().decode(B.subarray(2, 2 + hl))), n = h.v; let o = 2 + hl;
  const r16 = (c) => { const L = new Int32Array(c); for (let i = 0; i < c; i++) { const z = B[o + i] | B[o + c + i] << 8; L[i] = (z >>> 1) ^ -(z & 1); } o += 2 * c; return L; }, d8 = (k, A) => { for (let j = 0; j < k; j++) { let p = 0; for (let i = 0; i < n; i++) A[i * k + j] = p = (p + B[o++]) & 255; } return A; };
  const pos = [0, 1, 2].map(() => { const L = r16(n); let p = 0; return L.map((x) => (p += x)); }), nor = d8(2, new Uint8Array(n * 2)), uv = d8(2, new Uint8Array(n * 2)), mat = d8(1, new Uint8Array(n)), pc = d8(1, new Uint8Array(n));
  let hw = 0; const idx = Array.from(r16(h.i), (c) => { const v = hw - c; if (v === hw) hw++; return v; });
  let lp = 0; const lin = Array.from(r16(h.l), (d) => (lp += d));
  const twin = new Map(h.m.map((k, i) => [k, h.o.length + i])), prop = new Map(h.p.map((q) => [q[0], q.slice(1)])), at = new Map(), V = []; for (let i = 0; i < n; i++) V.push(i); for (let i = 0; i < n; i++) if (twin.has(pc[i])) { at.set(i, V.length); V.push(~i); }
  const N = V.length, ab = new ArrayBuffer(N * 16), I = new Int16Array(ab), U = new Uint8Array(ab), off = h.o.map((q) => q.slice());
  for (const k of h.m) off.push([h.o[k][0], -h.o[k][1], h.o[k][2]]);
  V.forEach((v, j) => { const M = v < 0; if (M) v = ~v; let p = [0, 1, 2].map((k) => pos[k][v]); const pv = prop.get(pc[v]); if (pv) p = p.map((x, k) => x - Math.round((pv[k] - h.c[k]) / h.s)); if (M) p[1] = -p[1];
    I.set(p, j * 8); U.set([nor[v * 2], M ? 255 - nor[v * 2 + 1] : nor[v * 2 + 1], uv[v * 2], uv[v * 2 + 1], mat[v], M ? twin.get(pc[v]) : pc[v]], j * 16 + 8); });
  const all = idx.slice(); for (let i = 0; i < idx.length; i += 3) if (at.has(idx[i])) all.push(at.get(idx[i]), at.get(idx[i + 1]), at.get(idx[i + 2]));
  const ln = lin.slice(); for (let i = 0; i < lin.length; i += 2) if (at.has(lin[i])) ln.push(at.get(lin[i]), at.get(lin[i + 1]));
  const glass = [], solid = []; for (let i = 0; i < all.length; i += 3) (U[all[i] * 16 + 12] === 7 ? glass : solid).push(all[i], all[i + 1], all[i + 2]);
  const pts = []; for (let j = 0; j < N; j += Math.ceil(N / 500)) { const pv = prop.get(U[j * 16 + 13]) || h.c; pts.push([0, 1, 2].map((k) => I[j * 8 + k] * h.s + pv[k])); }
  return { h, ab, idx: new Uint16Array(solid.concat(glass)), lin: new Uint16Array(ln), nL: ln.length, nS: solid.length, nG: glass.length, off, prop, pts, mid: [0, 1, 2].map((k) => (h.b[0][k] + h.b[1][k]) / 2) };
}
const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255), RAD = Math.PI / 180, TF = Math.tan(13 * RAD);
function Rig(cv) {
  const g = cv.getContext('webgl2', { alpha: true, antialias: true, stencil: true, premultipliedAlpha: true }); if (!g) return null;
  const prog = (v, f) => { const p = g.createProgram(); for (const [t, s] of [[g.VERTEX_SHADER, v], [g.FRAGMENT_SHADER, f]]) { const x = g.createShader(t); g.shaderSource(x, s); g.compileShader(x); if (!g.getShaderParameter(x, g.COMPILE_STATUS)) throw Error(g.getShaderInfoLog(x)); g.attachShader(p, x); } g.linkProgram(p); const u = {}; for (let i = 0; i < g.getProgramParameter(p, g.ACTIVE_UNIFORMS); i++) { const a = g.getActiveUniform(p, i).name.replace('[0]', ''); u[a] = g.getUniformLocation(p, a); } return { p, u }; };
  const A = prog(VS, FS), B = prog(GV, GF), qb = g.createBuffer(); g.bindBuffer(g.ARRAY_BUFFER, qb); g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), g.STATIC_DRAW);
  const gv = g.createVertexArray(); g.bindVertexArray(gv); let l = g.getAttribLocation(B.p, 'P'); g.enableVertexAttribArray(l); g.vertexAttribPointer(l, 2, g.FLOAT, false, 0, 0);
  const L = [-.36, -.48, .8], ll = Math.hypot(...L); L.forEach((x, i) => (L[i] = x / ll)); let D = null; const gpu = new Map();
  const S = { az: -128, el: 32, zoom: 1, k: 0, x: 0, roll: 0, spin: 0, grid: 1, paint: null, scale: 1, floor: 1 };
  function up(m) { if (gpu.has(m)) return gpu.get(m); const v = g.createVertexArray(); g.bindVertexArray(v); g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, m.ab, g.STATIC_DRAW); g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ELEMENT_ARRAY_BUFFER, m.idx, g.STATIC_DRAW);
    const at = () => { for (const [n, c, t, z, o] of [['P', 4, g.SHORT, false, 0], ['N', 2, g.UNSIGNED_BYTE, true, 8], ['T', 2, g.UNSIGNED_BYTE, true, 10], ['K', 2, g.UNSIGNED_BYTE, false, 12]]) { const a = g.getAttribLocation(A.p, n); if (a < 0) continue; g.enableVertexAttribArray(a); g.vertexAttribPointer(a, c, t, z, 16, o); } }; at(); const w = g.createVertexArray(), vb = g.getParameter(g.ARRAY_BUFFER_BINDING); g.bindVertexArray(w); g.bindBuffer(g.ARRAY_BUFFER, vb); at(); g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ELEMENT_ARRAY_BUFFER, m.lin, g.STATIC_DRAW); const q = [v, w]; gpu.set(m, q); return q; }
  const basis = () => { const a = S.az * RAD, e = S.el * RAD; return { d: [Math.cos(e) * Math.cos(a), Math.cos(e) * Math.sin(a), Math.sin(e)], r: [-Math.sin(a), Math.cos(a), 0], u: [-Math.sin(e) * Math.cos(a), -Math.sin(e) * Math.sin(a), Math.cos(e)] }; }, dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  // distancia para que quepa en la caja (w×h) desde los ángulos por los que va a pasar
  function fit(m, w, h, angs, k = 0, u = 1) { let px = 1e9; const z = [S.az, S.el]; for (const [a, e] of angs) { S.az = a; S.el = e; const b = basis(), pr = []; let x = 0, y = 0; for (const p of m.pts) { const q = p.map((t, i) => (t - m.mid[i]) * (1 + k * 1.25)); pr.push([dot(q, b.r), dot(q, b.u), dot(q, b.d)]); } let s = Math.min(w, h) / 1000; for (let i = 0; i < 6; i++) { const D = cv.clientHeight / (2 * TF * s); x = y = 0; for (const [a, c, d] of pr) { const f = D / Math.max(D * .2, D - d); x = Math.max(x, Math.abs(a) * f); y = Math.max(y, Math.abs(c) * f); } s = Math.min(w / 2 / x, h / 2 / y); } px = Math.min(px, s); } [S.az, S.el] = z; return px * u; }
  function draw(m, box, px) {                                                // box: centro del avión en px css del lienzo; px: píxeles css por mm
    const q_ = S.scale, W = cv.width, H = cv.height, h = cv.clientHeight, dist = h / (2 * TF * px), b = basis(), c = m.mid.map((x) => x * q_), eye = c.map((x, i) => x + b.d[i] * dist), n = dist * .05, f = dist * 9, sy = 1 / TF, sx = sy * H / W;
    const jx = 1 - 2 * box[0] / cv.clientWidth, jy = 2 * box[1] / h - 1, z = b.d, R = b.r, U = b.u, t = [-dot(R, eye), -dot(U, eye), -dot(z, eye)];
    const row = [[R[0], R[1], R[2], t[0]], [U[0], U[1], U[2], t[1]], [z[0], z[1], z[2], t[2]]], M = new Float32Array(16);
    for (let k = 0; k < 4; k++) { M[k * 4] = sx * row[0][k] + jx * row[2][k]; M[k * 4 + 1] = sy * row[1][k] + jy * row[2][k]; M[k * 4 + 2] = -(f + n) / (f - n) * row[2][k] - (k === 3 ? 2 * f * n / (f - n) : 0); M[k * 4 + 3] = -row[2][k]; }
    g.viewport(0, 0, W, H); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT | g.STENCIL_BUFFER_BIT); g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE_MINUS_SRC_ALPHA);
    const span = q_ * Math.max(m.h.b[1][0] - m.h.b[0][0], m.h.b[1][1] - m.h.b[0][1]), z0 = q_ * m.h.b[0][2], low = m.h.g == null ? z0 - span * .1 : Math.min(q_ * m.h.g, z0), G = low - S.k * span * .22;
    g.disable(g.DEPTH_TEST); if (S.grid > 0) { g.useProgram(B.p); g.bindVertexArray(gv); g.uniformMatrix4fv(B.u.V, false, M); g.uniform1f(B.u.G, G); g.uniform2f(B.u.U, c[0], c[1]); g.uniform1f(B.u.S, dist * 1.6); g.uniform1f(B.u.K, S.grid); g.drawArrays(g.TRIANGLE_STRIP, 0, 4); }
    g.useProgram(A.p); const [va, vl] = up(m); g.bindVertexArray(va); const u = A.u, O = new Float32Array(512), kk = S.k, cx = c; m.off.forEach((q, i) => { const e = [0, 1, 2].map((a) => (q[a] * q_ - cx[a]) * kk * [1.25, .8, 1.5][a]), p = m.prop.get(i); if (p) { e[0] -= kk * span * .12; for (let a = 0; a < 3; a++) e[a] += p[a] * q_; } e[0] += S.x; O.set(e, i * 4); });
    const cr = Math.cos(S.roll), sr = Math.sin(S.roll); g.uniformMatrix3fv(u.R, false, [1, 0, 0, 0, cr, sr, 0, -sr, cr]);
    g.uniformMatrix4fv(u.V, false, M); g.uniform4fv(u.O, O); g.uniform3fv(u.C, m.h.c.map((x) => x * q_)); g.uniform1f(u.S, m.h.s * q_); g.uniform1f(u.A, S.spin); g.uniform3fv(u.L, L); g.uniform3fv(u.E, eye); g.uniform1f(u.uSpan, q_ * m.h.sp / 2);
    const P = S.paint || { c: ['#eeeeee', '#888888', '#333333'], s: 0, f: '#1257cf' }; ['uC1', 'uC2', 'uC3'].forEach((q, i) => g.uniform3fv(u[q], hex(P.c[i]))); g.uniform1i(u.uScheme, P.s); g.uniform3fv(u.F, hex(P.f).map((x) => x ** 2.2));
    if (S.floor > 0) { g.enable(g.STENCIL_TEST); g.stencilFunc(g.EQUAL, 0, 255); g.stencilOp(g.KEEP, g.KEEP, g.INCR); g.uniform1i(u.Q, 1); g.uniform1f(u.G, G); g.drawElements(g.TRIANGLES, m.nS, g.UNSIGNED_SHORT, 0); g.disable(g.STENCIL_TEST); }
    g.enable(g.DEPTH_TEST); g.uniform1i(u.Q, 0); g.uniform1f(u.G, -1e4); g.enable(g.POLYGON_OFFSET_FILL); g.polygonOffset(1.5, 2); g.drawElements(g.TRIANGLES, m.nS, g.UNSIGNED_SHORT, 0); g.disable(g.POLYGON_OFFSET_FILL); if (m.nL) { g.uniform1i(u.Q, 2); g.bindVertexArray(vl); g.drawElements(g.LINES, m.nL, g.UNSIGNED_SHORT, 0); g.bindVertexArray(va); g.uniform1i(u.Q, 0); } if (m.nG) { g.depthMask(false); g.drawElements(g.TRIANGLES, m.nG, g.UNSIGNED_SHORT, m.nS * 2); g.depthMask(true); }
  }
  const size = () => { const r = Math.min(2, devicePixelRatio || 1), w = Math.round(cv.clientWidth * r), h = Math.round(cv.clientHeight * r); if (w && h && (cv.width !== w || cv.height !== h)) { cv.width = w; cv.height = h; } };
  return { S, fit, draw, size, g };
}
