// Taller de aviones RC — simulador: el campo de vuelo y el avión en 3D (three.js, ya incluido). Todo se dibuja por código: cielo, nubes, hierba, árboles, manga.
// Marcos: la física va en norte-este-abajo (m) y ejes del avión morro-derecha-abajo; la escena en este-norte-arriba (m); el avión, en las medidas del diseño
// (X cola, Y derecha, Z arriba, mm) dentro de un grupo a escala. No sabe nada de botones ni de textos: eso es sim_ui.js.
import * as THREE from 'three';
import { geoFrom, matOf, subMat, featMat, colorOf } from './view3d.js?v=6';
import { buildPreview } from './geom.js?v=3';
import { designExtras } from './prevfeat.js?v=3';
import { propMesh } from './bodygeo.js?v=1';
import { PAINT_GLSL, PAINT_KIND, paintOf, schemeIndex } from './paint.js?v=1';

const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), D2R = Math.PI / 180, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), mezcla = (a, b, k) => a + (b - a) * k;
const suave = (a, b, x) => { const k = clamp((x - a) / (b - a), 0, 1); return k * k * (3 - 2 * k); };
const azar = (s) => () => { s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };      // siempre el mismo campo
export const PISTA = { largo: 140, ancho: 12 }, PILOTO = { n: 0, e: -11, ojos: 1.7 };
const SOL = V(-0.52, -0.34, 0.78).normalize();                          // detrás del piloto (mira al este): el avión le queda iluminado
const lienzo = (w, h = w) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; };
const textura = (c, o = {}) => { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return Object.assign(t, o); };

// ------------------------------------------------------------------ cielo (se pinta una vez en un cubo: sirve de fondo y de reflejo en el avión)
const RUIDO = `float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
 float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
 float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<6;i++){s+=a*vn(p);p=mat2(1.6,1.2,-1.2,1.6)*p+3.1;a*=.5;}return s;}`;
function cielo(R, movil) {
  const m = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: { sol: { value: SOL } },
    vertexShader: 'varying vec3 d; void main(){ d=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `varying vec3 d; uniform vec3 sol; ${RUIDO}
      void main(){ vec3 v=normalize(d); float h=max(v.z,0.), s=max(dot(v,sol),0.);
        vec3 c=mix(vec3(.62,.74,.84),vec3(.20,.40,.70),1.-exp(-h*4.2)); c=mix(c,vec3(.085,.21,.47),smoothstep(.25,1.,h));
        c+=vec3(1.,.85,.6)*(.10*pow(s,8.)+.35*pow(s,90.));
        vec2 p=v.xy/(h+.10)*1.15; vec2 w=vec2(fbm(p*.9+7.),fbm(p*.9+19.))*.8; float n=fbm(p+w), n2=fbm(p+w+sol.xy*.16);
        float q=smoothstep(.50,.72,n)*smoothstep(.015,.16,h); float luz=clamp(.62+(n-n2)*3.2+.25*(1.-q),.0,1.15);
        vec3 nube=mix(vec3(.50,.57,.67),vec3(1.25,1.22,1.16),luz); c=mix(c,nube,q*.88);
        c=mix(vec3(.66,.76,.84),c,smoothstep(-.02,.10,h)); if(v.z<0.) c=mix(vec3(.66,.76,.84),vec3(.16,.20,.09),smoothstep(0.,.12,-v.z));
        gl_FragColor=vec4(c,1.); }` });
  const E = new THREE.Scene(), b = new THREE.Mesh(new THREE.SphereGeometry(10, 48, 32), m); E.add(b);
  const T = new THREE.WebGLCubeRenderTarget(movil ? 768 : 1536, { type: THREE.HalfFloatType, generateMipmaps: false }), cc = new THREE.CubeCamera(0.1, 100, T), tm = R.toneMapping;
  R.toneMapping = THREE.NoToneMapping; cc.update(R, E); R.toneMapping = tm;
  const pm = new THREE.PMREMGenerator(R), env = pm.fromCubemap(T.texture).texture; pm.dispose(); m.dispose(); b.geometry.dispose();
  return { fondo: T.texture, env, fin() { T.dispose(); env.dispose(); } };
}

// ------------------------------------------------------------------ hierba
function hierbaTex() {
  const n = 512, [c, g] = lienzo(n), r = azar(7); g.fillStyle = '#808080'; g.fillRect(0, 0, n, n);
  for (let k = 0; k < 15000; k++) {
    const x = r() * n, y = r() * n, a = r() * 6.283, l = 4 + r() * 13, v = Math.round(70 + r() * 125), dx = Math.cos(a) * l, dy = Math.sin(a) * l;
    g.strokeStyle = `rgba(${v + 6},${v + 4},${v - 14},.55)`; g.lineWidth = 0.7 + r() * 1.3;
    for (const ox of [0, -n, n]) for (const oy of [0, -n, n]) { if (x + ox < -16 || x + ox > n + 16 || y + oy < -16 || y + oy > n + 16) continue; g.beginPath(); g.moveTo(x + ox, y + oy); g.quadraticCurveTo(x + ox + dx * 0.5 + dy * 0.2, y + oy + dy * 0.5 - dx * 0.2, x + ox + dx, y + oy + dy); g.stroke(); }
  }
  return textura(c, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, colorSpace: THREE.NoColorSpace, anisotropy: 16 });
}
function suelo(tex) {
  const m = new THREE.MeshLambertMaterial({ color: 0xffffff }), g = new THREE.CircleGeometry(4200, 96);
  m.onBeforeCompile = (s) => {
    s.uniforms.hier = { value: tex }; s.vertexShader = 'varying vec3 vW;\n' + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vW=(modelMatrix*vec4(position,1.)).xyz;');
    s.fragmentShader = `varying vec3 vW; uniform sampler2D hier; ${RUIDO}
      vec3 campo(vec2 p){ vec2 q=mat2(.94,.34,-.34,.94)*p; q.x+=40.*vn(q*.006); float f=floor(q.y/150.); q.x+=h21(vec2(f,3.))*210.; vec2 id=vec2(floor(q.x/240.),f), u=fract(vec2(q.x/240.,q.y/150.)); float h=h21(id+11.);
        vec3 c=h<.34?vec3(.118,.165,.048):h<.56?vec3(.165,.195,.062):h<.72?vec3(.30,.255,.105):h<.86?vec3(.085,.135,.045):vec3(.20,.150,.085);
        float sur=.5+.5*sin((h<.5?q.x:q.y)*1.2); float lejos=length(fwidth(q)); c*=mix(1.,.90+.2*sur,1.-smoothstep(.8,2.6,lejos)); vec2 b=min(u,1.-u)*vec2(240.,150.); return mix(vec3(.040,.066,.024),c,smoothstep(1.5,3.5+lejos,min(b.x,b.y))); }
      ${s.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
        vec2 p=vW.xy; float d1=texture2D(hier,p/1.35).r, d2=texture2D(hier,p/7.3+.37).g, d3=texture2D(hier,p/41.).r, mac=fbm(p*.021+3.), med=vn(p*.32);
        vec3 alta=mix(vec3(.082,.128,.032),vec3(.175,.190,.062),smoothstep(.28,.72,mac)); alta=mix(alta,vec3(.215,.195,.085),.45*smoothstep(.55,.85,med)*smoothstep(.4,.7,mac));
        float x=abs(p.x), y=abs(p.y), borde=(vn(p*1.9)-.5)*.55; float pi=(1.-smoothstep(${(PISTA.ancho / 2).toFixed(1)}-.12,${(PISTA.ancho / 2).toFixed(1)}+.35,x+borde))*(1.-smoothstep(${(PISTA.largo / 2).toFixed(1)}-.2,${(PISTA.largo / 2).toFixed(1)}+.5,y+borde));
        float fr=(1.-smoothstep(16.,16.7,abs(p.x+3.)+borde))*(1.-smoothstep(84.,85.,y+borde)); vec3 seg=mix(vec3(.105,.158,.040),vec3(.135,.185,.052),smoothstep(.3,.7,mac));
        float aw=max(fwidth(p.x),1e-3), pasada=smoothstep(-.12-aw,.12+aw,sin(p.x*2.0944)); vec3 pis=mix(vec3(.128,.196,.046),vec3(.176,.246,.066),pasada); float uso=exp(-x*x/3.2)*smoothstep(.25,.75,fbm(p*vec2(.55,.12)))*(1.-smoothstep(35.,66.,y)); pis=mix(pis,vec3(.245,.205,.115),.55*uso);
        float cerca=1.-smoothstep(105.,190.,length(p-vec2(20.,0.))+30.*(vn(p*.02)-.5)); vec3 c=mix(campo(p),alta,cerca); c=mix(c,seg,fr*cerca); c=mix(c,pis,pi);
        float corta=max(pi,fr*.7); c*=mix(.42+1.16*d1,.70+.60*d1,corta)*(.62+.76*d2)*(.72+.56*d3)*(.86+.28*mac); diffuseColor.rgb=c*1.5;`)}`;
  };
  const q = new THREE.Mesh(g, m); q.matrixAutoUpdate = false; return q;
}
function matas(R, n, tiempo) {
  const [c, g] = lienzo(256, 128), r = azar(31); g.clearRect(0, 0, 256, 128);
  for (let k = 0; k < 150; k++) { const x = 18 + r() * 220, h = 45 + r() * 76, l = (r() - 0.5) * 46, v = r(); g.strokeStyle = `rgb(${Math.round(150 + 60 * v)},${Math.round(168 + 50 * v)},${Math.round(92 + 44 * v)})`; g.lineWidth = 1.5 + r() * 2.1; g.beginPath(); g.moveTo(x, 128); g.quadraticCurveTo(x + l * 0.2, 128 - h * 0.6, x + l, 128 - h); g.stroke(); }
  const geo = new THREE.BufferGeometry(), p = [], uv = [], nor = [], ix = []; for (let k = 0; k < 3; k++) { const a = k * Math.PI / 3, x = Math.cos(a) * 0.5, y = Math.sin(a) * 0.5, b = p.length / 3; p.push(-x, -y, 0, x, y, 0, x, y, 0.5, -x, -y, 0.5); uv.push(0, 0, 1, 0, 1, 1, 0, 1); for (let j = 0; j < 4; j++) nor.push(0, 0, 1); ix.push(b, b + 1, b + 2, b, b + 2, b + 3); }
  geo.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); geo.setIndex(ix);
  const m = new THREE.MeshLambertMaterial({ map: textura(c), alphaTest: 0.42, side: THREE.DoubleSide });
  m.onBeforeCompile = (s) => { s.uniforms.t = tiempo; s.vertexShader = 'uniform float t;\n' + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vec3 b0=instanceMatrix[3].xyz; transformed*=(1.-smoothstep(48.,80.,distance(cameraPosition,b0)))*(1.-smoothstep(4.,13.,cameraPosition.z)); transformed.xy+=position.z*position.z*vec2(.25,.16)*(1.+sin(t*2.3+b0.x*.7+b0.y*.45));').replace('#include <beginnormal_vertex>', 'vec3 objectNormal=vec3(0.,0.,1.);');
    s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_begin>', 'vec3 normal=normalize(vNormal); vec3 nonPerturbedNormal=normal;'); };
  const I = new THREE.InstancedMesh(geo, m, n), M = new THREE.Matrix4(), q = new THREE.Quaternion(), col = new THREE.Color(); let k = 0;
  while (k < n) {
    const a = r() * 6.283, d = 6 + 78 * Math.sqrt(r()) * (0.35 + 0.65 * r()), e = -4 + Math.cos(a) * d, nn = Math.sin(a) * d * 1.25; if (Math.abs(e + 3) < 16.6 && Math.abs(nn) < 85.5) continue; const lin = Math.min(Math.abs(Math.abs(e + 3) - 16.6), 6) / 6, s = (0.18 + 0.16 * lin) + r() * 0.24;
    q.setFromAxisAngle(V(0, 0, 1), r() * 6.283); M.compose(V(e, nn, -0.02), q, V(s, s, s * (0.55 + 0.7 * r()))); I.setMatrixAt(k, M); const w = r(); I.setColorAt(k, col.setRGB(mezcla(0.42, 0.62, w), mezcla(0.56, 0.62, w), mezcla(0.30, 0.36, w))); k++;
  }
  I.frustumCulled = false; return I;
}

// ------------------------------------------------------------------ árboles (planos que miran a la cámara, pintados hoja a hoja)
function arbolesTex() {
  const n = 512, [c, g] = lienzo(n * 4, n), r = azar(97);
  const copa = (x0, bolas, hojas, tono, tam) => { for (let k = 0; k < hojas; k++) {
    const b = bolas[Math.floor(r() * bolas.length)], a = r() * 6.283, d = Math.sqrt(r()), x = x0 + b[0] + Math.cos(a) * d * b[2], y = b[1] + Math.sin(a) * d * b[3];
    const luz = clamp(0.40 - 0.42 * Math.sin(a) * d - 0.20 * Math.cos(a) * d + 0.26 * (1 - y / n) + (r() - 0.5) * 0.42, 0, 1), s = tam * (0.6 + r());
    g.fillStyle = `rgb(${Math.round(mezcla(tono[0][0], tono[1][0], luz))},${Math.round(mezcla(tono[0][1], tono[1][1], luz))},${Math.round(mezcla(tono[0][2], tono[1][2], luz))})`; g.beginPath(); g.ellipse(x, y, s, s * 0.6, r() * 3.14, 0, 6.283); g.fill(); } };
  const tronco = (x, y0, w, col) => { g.fillStyle = col; g.beginPath(); g.moveTo(x - w, n); g.lineTo(x - w * 0.45, y0); g.lineTo(x + w * 0.45, y0); g.lineTo(x + w, n); g.fill(); };
  tronco(256, 250, 15, '#3c3226'); copa(0, [[256, 150, 120, 95], [165, 235, 105, 85], [345, 230, 110, 88], [256, 270, 150, 85], [215, 100, 70, 60], [310, 120, 75, 62]], 6500, [[18, 30, 13], [122, 142, 62]], 5.2);
  tronco(768, 260, 12, '#4a4033'); copa(512, [[250, 120, 82, 82], [200, 210, 95, 88], [320, 205, 88, 90], [262, 290, 118, 88], [262, 370, 86, 50]], 5600, [[24, 36, 15], [138, 150, 74]], 4.6);
  tronco(1280, 180, 9, '#3a3025'); copa(1024, [[256, 90, 34, 78], [256, 190, 50, 110], [256, 300, 56, 110], [256, 400, 44, 70]], 5000, [[20, 33, 15], [112, 134, 64]], 4.2);
  tronco(1792, 120, 9, '#33291f'); for (let k = 0; k < 17; k++) { const y = 40 + k * 26, w = 14 + k * 9.5; copa(1536, [[256, y + 14, w, 17], [256 - w * 0.4, y + 22, w * 0.5, 12], [256 + w * 0.4, y + 22, w * 0.5, 12]], 330, [[11, 24, 17], [70, 100, 60]], 4.2); }
  return textura(c, { anisotropy: 4 });
}
function arboles(n) {
  const g = new THREE.PlaneGeometry(1, 1); g.rotateX(Math.PI / 2); g.translate(0, 0, 0.5); const r = azar(5), sitio = [];
  const pon = (e, nn, h, t) => { if (Math.abs(e) < 34 + Math.abs(nn) * 0.12 && Math.abs(nn) < 420) return; sitio.push([e, nn, h, t]); };        // las dos cabeceras, despejadas
  for (let k = 0; k < n * 0.40; k++) { const s = r(); pon(150 + 26 * Math.sin(s * 9) + r() * 34 + Math.abs(s - 0.5) * 60, (s - 0.5) * 720, 8 + r() * 8, r() < 0.12 ? 3 : r() < 0.6 ? 0 : 1); }
  for (let k = 0; k < n * 0.12; k++) { const s = r(); pon(-125 - r() * 40, (s - 0.5) * 420, 8 + r() * 8, r() < 0.5 ? 0 : 1); }
  for (let j = 0; j < 7; j++) { const a = r() * 6.283, d = 230 + r() * 420, e = Math.cos(a) * d, nn = Math.sin(a) * d; for (let k = 0; k < n * 0.045; k++) pon(e + (r() - 0.5) * 90, nn + (r() - 0.5) * 60, 9 + r() * 9, r() < 0.3 ? 3 : r() < 0.6 ? 0 : 1); }
  for (let j = 0; j < 4; j++) { const e = 210 + r() * 260, n0 = -300 + r() * 600, a = r() * 3; for (let k = 0; k < 14; k++) pon(e + Math.cos(a) * k * 9, n0 + Math.sin(a) * k * 9, 13 + r() * 5, 2); }
  while (sitio.length < n) { const a = r() * 6.283, d = 330 + r() * 900; pon(Math.cos(a) * d, Math.sin(a) * d, 9 + r() * 9, Math.floor(r() * 2)); if (sitio.length > 5000) break; }
  const off = new Float32Array(sitio.length), m = new THREE.MeshBasicMaterial({ map: arbolesTex(), alphaTest: 0.45, side: THREE.DoubleSide });
  m.onBeforeCompile = (s) => {
    s.vertexShader = 'attribute float que;\n' + s.vertexShader.replace('#include <uv_vertex>', '#include <uv_vertex>\n vMapUv=vec2((fract(que)>.25?1.-uv.x:uv.x)*.25*.98+.0025+floor(que)*.25,uv.y);')
      .replace('#include <project_vertex>', `vec3 c0=instanceMatrix[3].xyz; vec2 al=normalize(cameraPosition.xy-c0.xy); float an=length(instanceMatrix[0].xyz), at=length(instanceMatrix[2].xyz);
        vec4 mvPosition=viewMatrix*vec4(c0+vec3(-al.y,al.x,0.)*position.x*an+vec3(0.,0.,position.z*at),1.); gl_Position=projectionMatrix*mvPosition;`);
  };
  const I = new THREE.InstancedMesh(g, m, sitio.length), M = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
  sitio.forEach(([e, nn, h, t], k) => { const w = h * (t === 2 ? 0.95 : 0.98 + 0.25 * r()); M.compose(V(e, nn, -0.25), q, V(w, w, h)); I.setMatrixAt(k, M); off[k] = t + (r() < 0.5 ? 0.5 : 0); const v = 0.80 + r() * 0.35; I.setColorAt(k, c.setRGB(v * (0.95 + 0.14 * r()), v, v * 0.92)); });
  g.setAttribute('que', new THREE.InstancedBufferAttribute(off, 1)); I.frustumCulled = false; return I;
}
/* lomas del horizonte: dos cintas con el perfil irregular */
function lomas(G) {
  for (const [R, h, col, s] of [[2300, 74, 0x4c6448, 3], [3300, 175, 0x5e7780, 11]]) {
    const n = 220, p = [], ix = [], f = (a) => h * (0.42 + 0.30 * Math.sin(a * 3 + s) + 0.18 * Math.sin(a * 7.3 + s * 2) + 0.10 * Math.sin(a * 17.1 + s) + 0.05 * Math.sin(a * 43 + s * 3));
    for (let k = 0; k <= n; k++) { const a = k / n * 2 * Math.PI, w = k === n ? 0 : a; p.push(Math.cos(a) * R, Math.sin(a) * R, -20, Math.cos(a) * R, Math.sin(a) * R, Math.max(6, f(w) * (0.6 + 0.4 * Math.cos(w)) + 8)); if (k < n) ix.push(2 * k, 2 * k + 2, 2 * k + 1, 2 * k + 1, 2 * k + 2, 2 * k + 3); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(ix); G.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide })));
  }
}

// ------------------------------------------------------------------ cosas del campo: manga de viento, marcas, cobertizo, cerca
function manga() {
  const G = new THREE.Group(), palo = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.05, 4.6, 10), new THREE.MeshLambertMaterial({ color: 0xd9dcdd })); palo.rotation.x = Math.PI / 2; palo.position.z = 2.3; G.add(palo);
  const giro = new THREE.Group(); giro.position.z = 4.5; G.add(giro); const aro = new THREE.Mesh(new THREE.TorusGeometry(0.26, 0.015, 6, 20), new THREE.MeshLambertMaterial({ color: 0x555555 })); aro.rotation.y = Math.PI / 2; giro.add(aro);
  const tramos = []; let p = giro; for (let k = 0; k < 5; k++) { const r0 = 0.26 - k * 0.032, r1 = r0 - 0.032, t = new THREE.Group(); t.position.x = k ? 0.42 : 0; p.add(t); const g = new THREE.CylinderGeometry(r1, r0, 0.42, 18, 1, true); g.rotateZ(-Math.PI / 2); g.translate(0.21, 0, 0); t.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: k % 2 ? 0xf3f1ea : 0xe8571f, side: THREE.DoubleSide }))); tramos.push(t); p = t; }
  G.position.set(13, -13, 0);
  return { G, mueve(v, de, t) { giro.rotation.z = -(de + 180) * D2R + Math.PI / 2 + 0.10 * Math.sin(t * 0.9) + 0.05 * Math.sin(t * 2.3); const caida = mezcla(1.30, 0.06, suave(0.2, 7, v)); tramos.forEach((q, k) => { q.rotation.y = (k ? 0.18 : 1) * (k ? caida : caida * 0.62) + (0.02 + 0.012 * v) * Math.sin(t * (5 + v) - k * 1.1); }); } };
}
function cosas(G) {
  const blanco = new THREE.MeshLambertMaterial({ color: 0xf1f0ea }), naranja = new THREE.MeshLambertMaterial({ color: 0xe2571c }), g = new THREE.BoxGeometry(0.09, 0.62, 0.2), M = new THREE.Matrix4(), q = new THREE.Quaternion(), L = [];
  for (let n = -70; n <= 70; n += 10) for (const s of [-1, 1]) if (!(s < 0 && Math.abs(n) < 25)) L.push([s * (PISTA.ancho / 2 + 0.35), n]);
  const I = new THREE.InstancedMesh(g, blanco, L.length); L.forEach(([e, n], k) => I.setMatrixAt(k, M.compose(V(e, n, 0.09), q, V(1, 1, 1)))); I.frustumCulled = false; G.add(I);
  const cono = new THREE.ConeGeometry(0.17, 0.46, 14); cono.rotateX(Math.PI / 2); cono.translate(0, 0, 0.23); for (const n of [-71, 71]) for (const e of [-6.4, -3.2, 3.2, 6.4]) { const c = new THREE.Mesh(cono, naranja); c.position.set(e, n, 0); G.add(c); }
  // cerca de madera detrás del piloto y un cobertizo: dan la medida de las cosas desde el aire
  const mad = new THREE.MeshLambertMaterial({ color: 0x8a7558 }), poste = new THREE.BoxGeometry(0.1, 0.1, 1.15), P = []; for (let n = -48; n <= 48; n += 3) P.push(n);
  const Q = new THREE.InstancedMesh(poste, mad, P.length); P.forEach((n, k) => Q.setMatrixAt(k, M.compose(V(-20, n, 0.55), q, V(1, 1, 1)))); Q.frustumCulled = false; G.add(Q); for (const z of [0.55, 0.98]) { const v = new THREE.Mesh(new THREE.BoxGeometry(0.05, 96, 0.1), mad); v.position.set(-19.95, 0, z); G.add(v); }
  const [c, x] = lienzo(256), r = azar(3); for (let k = 0; k < 16; k++) { const v = 96 + r() * 34; x.fillStyle = `rgb(${v + 14},${v - 4},${v - 24})`; x.fillRect(k * 16, 0, 15, 256); x.fillStyle = 'rgba(20,14,8,.55)'; x.fillRect(k * 16 + 15, 0, 1, 256); } const tab = new THREE.MeshLambertMaterial({ map: textura(c) });
  const casa = (e, n, w, l, h, giro, tejado) => { const H = new THREE.Group(), b = new THREE.Mesh(new THREE.BoxGeometry(w, l, h), tab); b.position.z = h / 2; H.add(b); const t = new THREE.Shape([new THREE.Vector2(-w / 2 - 0.4, 0), new THREE.Vector2(w / 2 + 0.4, 0), new THREE.Vector2(0, w * 0.34)]), g2 = new THREE.ExtrudeGeometry(t, { depth: l + 0.8, bevelEnabled: false }); g2.rotateX(Math.PI / 2); g2.translate(0, l / 2 + 0.4, h); H.add(new THREE.Mesh(g2, new THREE.MeshLambertMaterial({ color: tejado }))); const p = new THREE.Mesh(new THREE.BoxGeometry(0.06, l * 0.28, h * 0.78), new THREE.MeshLambertMaterial({ color: 0x33291f })); p.position.set(w / 2 + 0.02, 0, h * 0.39); H.add(p); H.position.set(e, n, 0); H.rotation.z = giro; G.add(H); };
  casa(-44, 34, 7, 11, 3.2, 0.12, 0x6d3f33); casa(205, 120, 10, 18, 5, 1.1, 0x59606a); casa(225, 96, 8, 10, 4, 0.7, 0x6d3f33);
}

// ------------------------------------------------------------------ el avión
const CTRL = new Set(['aileron', 'elevator', 'rudder', 'elevon', 'flap', 'flaperon', 'spoiler']);
/* eje de la bisagra, sacado de la malla: el borde de delante en los dos extremos. +giro = borde de atrás ARRIBA (o a la DERECHA en la deriva): interfaz_radio.md §1 */
function bisagra(v) {
  const n = v.length / 3, c = [0, 0, 0]; for (let i = 0; i < v.length; i++) c[i % 3] += v[i] / n;
  let yy = 0, zz = 0, yz = 0; for (let i = 0; i < n; i++) { const y = v[3 * i + 1] - c[1], z = v[3 * i + 2] - c[2]; yy += y * y; zz += z * z; yz += y * z; }
  const th = 0.5 * Math.atan2(2 * yz, yy - zz), s = [Math.cos(th), Math.sin(th)]; let lo = Infinity, hi = -Infinity; const u = new Float32Array(n);
  for (let i = 0; i < n; i++) { u[i] = (v[3 * i + 1] - c[1]) * s[0] + (v[3 * i + 2] - c[2]) * s[1]; lo = Math.min(lo, u[i]); hi = Math.max(hi, u[i]); }
  const cabo = (a, b) => { let x0 = Infinity, x1 = -Infinity; for (let i = 0; i < n; i++) if (u[i] >= a && u[i] <= b) { x0 = Math.min(x0, v[3 * i]); x1 = Math.max(x1, v[3 * i]); } const w = [0, 0, 0]; let m = 0; const t = x0 + 0.10 * (x1 - x0); for (let i = 0; i < n; i++) if (u[i] >= a && u[i] <= b && v[3 * i] <= t) { w[0] += v[3 * i]; w[1] += v[3 * i + 1]; w[2] += v[3 * i + 2]; m++; } return w.map((q) => q / Math.max(1, m)); };
  const L = hi - lo, A = cabo(lo - 1, lo + 0.08 * L), B = cabo(hi - 0.08 * L, hi + 1), e = V(B[0] - A[0], B[1] - A[1], B[2] - A[2]); if (e.length() < 1) e.set(0, 1, 0); e.normalize();
  const w = V().crossVectors(e, V(1, 0, 0)); if (Math.abs(e.z) > Math.abs(e.y) ? w.y < 0 : w.z < 0) e.negate();
  return { a: V(...A), e: e.clone(), vertical: Math.abs(e.z) > Math.abs(e.y) };
}
function discoTex() {
  const n = 256, [c, g] = lienzo(n), gr = g.createRadialGradient(128, 128, 0, 128, 128, 127); gr.addColorStop(0, 'rgba(30,32,36,.0)'); gr.addColorStop(0.1, 'rgba(30,32,36,.34)'); gr.addColorStop(0.8, 'rgba(34,36,40,.20)'); gr.addColorStop(0.93, 'rgba(190,176,130,.16)'); gr.addColorStop(1, 'rgba(214,190,120,0)'); g.fillStyle = gr; g.fillRect(0, 0, n, n);
  g.globalCompositeOperation = 'destination-out'; for (let k = 0; k < 2; k++) for (let j = 0; j < 26; j++) { g.fillStyle = 'rgba(0,0,0,.035)'; g.beginPath(); g.moveTo(128, 128); const a = k * Math.PI + 0.55 + j * 0.045; g.arc(128, 128, 128, a, a + 1.25 - j * 0.0); g.fill(); } return textura(c);
}
const muestra = () => { const v = window.plane && window.plane.finish; return v && v.sample ? v.sample() : null; };
/* una malla ya preparada por sim_otros_worker.js (con sus normales) o una del taller */
const geoDe = (m) => { if (!m.n) return geoFrom(m, 0); const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(m.v, 3)); g.setAttribute('normal', new THREE.BufferAttribute(m.n, 3)); if (m.uv) g.setAttribute('paintUv', new THREE.BufferAttribute(m.uv, 3)); g.setIndex(new THREE.BufferAttribute(m.i, 1)); g.computeBoundingBox(); g.computeBoundingSphere(); return g; };
/* o: sólo para el avión de otra persona → hecho (lo que devuelve hace() de sim_otros_worker.js: no se calcula nada aquí ni se mira el taller), disco (textura compartida, no se libera) */
export function hazAvion(d, getAf, prop, o = {}) {
  const hecho = o.hecho || null;
  const raiz = new THREE.Group(), G = new THREE.Group(), pinta = !!d.paint && d.type !== 'flying_wing', P = paintOf(d), U = { uPaintOn: { value: true }, uC1: { value: new THREE.Color() }, uC2: { value: new THREE.Color() }, uC3: { value: new THREE.Color() }, uScheme: { value: schemeIndex(P.scheme) }, uSpan: { value: +d.wing.span / 2 } };
  for (const k of ['1', '2', '3']) { const c = U['uC' + k].value.set(P['c' + k]), h = c.getHSL({}); c.setHSL(h.h, Math.min(1, h.s * 1.12), h.l * (h.s > 0.25 ? 0.8 : 0.93)); }
  raiz.add(G); const mandos = [], helices = [], sueltas = [], esp = {};
  const piel = (kind) => (esp[kind] ||= (() => { const m = matOf(0xffffff); m.customProgramCacheKey = () => 'simp' + kind; m.onBeforeCompile = (s) => { Object.assign(s.uniforms, U); s.vertexShader = 'attribute vec3 paintUv; varying vec3 vPaint; varying vec3 vPos;\n' + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvPaint=paintUv; vPos=position;'); s.fragmentShader = PAINT_GLSL + '\n' + s.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>\nif(uPaintOn) diffuseColor.rgb=paintAt(${kind});`); }; return m; })());
  // sin pintura propia, los adornos de muestra del taller (finish.js): blanco, azul oscuro y el color de muestra
  const FRANJA = (g) => (['wing', 'wing2', 'wing3', 'htail', 'winglet', 'vtail'].includes(g) ? 1 : ['fuselage', 'pod', 'hatch', 'cowl', 'nacelle', 'float'].includes(g) ? 2 : CTRL.has(g) && !['flap', 'flaperon', 'spoiler'].includes(g) ? 3 : 0), tinta = { value: new THREE.Color(0xff5209) }; try { const v = !hecho && muestra(); if (v) tinta.value.set(v); } catch { /* el de siempre */ }
  const franjas = (k) => (esp['f' + k] ||= (() => { const m = matOf(0xffffff); m.customProgramCacheKey = () => 'simf' + k; m.onBeforeCompile = (s) => { Object.assign(s.uniforms, { tinta, medio: { value: +d.wing.span / 2 } }); s.vertexShader = 'varying vec3 lP;\n' + s.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nlP=position;');
    s.fragmentShader = 'varying vec3 lP; uniform vec3 tinta; uniform float medio;\n' + s.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
      vec3 ink=vec3(.006,.025,.061), b=vec3(.85,.90,.94); float u=(abs(lP.y)+lP.x*.18)/medio, t=(lP.z-lP.x*.028)/medio;
      ${k === 1 ? 'if(u>.77&&u<.81||u>.84&&u<.96||u>1.06) b=ink; if(u>.96&&u<1.06||u>.70&&u<.74) b=tinta; if(lP.z>medio*.18&&abs(lP.y)<medio*.09) b=mod(floor(lP.x*40./medio)+floor(lP.z*40./medio),2.)<1.?ink:vec3(.85,.90,.94);' : k === 2 ? 'b=t>.022?b:ink; if(abs(t-.014)<.011||lP.x<medio*.048) b=tinta; if(abs(t+.009)<.003) b=vec3(.85,.90,.94);' : 'b=tinta;'} diffuseColor.rgb=b;`); }; return m; })());
  const c1 = new THREE.Color(P.c1), c2 = new THREE.Color(P.c2);
  (hecho ? hecho.piezas : buildPreview(d, getAf).pieces).forEach((p, i) => {
    if (!p.mesh || !p.mesh.i.length || /_key$/.test(p.id || '')) return; const kind = PAINT_KIND[p.kind] || PAINT_KIND[p.group] || 0, geo = geoDe(p.mesh); let m;
    if (p.group === 'canopy') { m = matOf(0x8fc4e0); m.transparent = true; m.opacity = 0.55; m.roughness = 0.08; } else if (p.group === 'wheel') { m = matOf(0x17191d); m.roughness = 0.85; }
    else if (pinta && kind && geo.attributes.paintUv) m = piel(kind); else if (!pinta && FRANJA(p.group)) m = franjas(FRANJA(p.group)); else { m = matOf(0xffffff); m.color.copy(pinta ? (CTRL.has(p.group) || p.group === 'vtail' || p.group === 'winglet' ? c2 : c1) : new THREE.Color(colorOf(p, i, 'group'))); }
    const q = new THREE.Group(), s = new THREE.Mesh(geo, m); s.castShadow = !hecho && p.group !== 'canopy'; s.receiveShadow = !hecho; q.add(s); for (const x of p.sub || []) { const o = new THREE.Mesh(geoDe(x.mesh), subMat(x.kind)); q.add(o); }
    q.userData = { id: p.id, group: p.group, kind: p.kind, side: p.side || 0 };
    if (CTRL.has(p.group)) { const h = p.q && p.q.eje ? { a: V(...p.q.eje.a), e: V(...p.q.eje.e).normalize() } : bisagra(p.mesh.v); mandos.push({ q: p.q || null, o: q, h, group: p.group, sup: p.kind, side: p.side || 0, ctrl: p.ctrl || null, id: p.id, g: 0 }); }
    if (!geo.boundingBox) geo.computeBoundingBox(); q.userData.c = geo.boundingBox.getCenter(V()); sueltas.push(q); G.add(q);
  });
  const EX = (hecho ? hecho.extras : designExtras(d, getAf)).filter((e) => ['prop', 'edf', 'tube', 'wire', 'axle', 'motor'].includes(e.kind) && e.mesh && e.mesh.i.length), palas = (x, y, z, D, dir) => { const b = { v: [], i: [], grid(R) { const o = this.v.length / 3, C = R[0].length; for (const r of R) for (const p of r) this.v.push(p[0], p[1], p[2]); for (let r = 0; r < R.length - 1; r++) for (let c = 0; c < C - 1; c++) { const a = o + r * C + c; this.i.push(a, a + C, a + 1, a + 1, a + C, a + C + 1); } }, fan(c, r) { const o = this.v.length / 3; this.v.push(...c.slice(0, 3)); for (const p of r) this.v.push(p[0], p[1], p[2]); for (let k = 0; k < r.length - 1; k++) this.i.push(o, o + 1 + k, o + 2 + k); } }; propMesh(b, { x: 0, y: 0, z: 0, d: D, dir }); return { kind: 'prop', x, y, z, d: D, dir, mesh: b, own: true }; };
  let L = EX; const hay = L.filter((e) => e.kind === 'prop'); if (prop && prop.length && (!hay.length || prop.some((q) => q.D && Math.abs(q.D - +(hay[0].prop_d || hay[0].d)) > 3))) L = [...L.filter((e) => e.kind !== 'prop'), ...prop.map((q, k) => { const h = hay[k] || hay[0]; return palas(h && hay[k] ? h.x : q.x, h && hay[k] ? h.y || 0 : q.y, h && hay[k] ? h.z || 0 : q.z, q.D || +(h.prop_d || h.d), q.dir || (h && h.dir) || -1); })];
  const dt = o.disco || discoTex();
  const extra = (e) => {
    const geo = geoDe(e.mesh), pr = e.kind === 'prop', o = new THREE.Mesh(geo, pr ? matOf(0x23272e) : featMat(e.kind)); o.castShadow = !pr && !hecho; const q = new THREE.Group(); q.userData = { id: e.id, group: 'extra', c: V(+e.x || 0, +e.y || 0, +e.z || 0) }; q.add(o);
    if (pr) { if (!e.own) geo.translate(-e.x, -(e.y || 0), -(e.z || 0)); o.position.set(+e.x, +e.y || 0, +e.z || 0); const D = +(e.prop_d || e.d), dm = new THREE.MeshBasicMaterial({ map: dt, transparent: true, depthWrite: false, side: THREE.DoubleSide, opacity: 0 }), dk = new THREE.Mesh(new THREE.PlaneGeometry(D, D), dm); dk.rotation.order = 'YXZ'; dk.rotation.y = Math.PI / 2; dk.position.copy(o.position); q.add(dk); o.material.transparent = true; helices.push({ o, dk, dir: +e.dir || -1, a: 0, D }); }
    sueltas.push(q); G.add(q);
  }; L.forEach(extra);
  const bb = new THREE.Box3().setFromObject(G);
  return { raiz, G, mandos, helices, sueltas, caja: bb, vano: Math.max(+d.wing.span || 1000, bb.max.y - bb.min.y) / 1000,
    /* grados(mando) → + = arriba / derecha */
    mueve(grados) { for (const m of mandos) { const g = +grados(m) || 0; if (Math.abs(g - m.g) < 0.02) continue; m.g = g; const q = m.o.quaternion.setFromAxisAngle(m.h.e, g * D2R); m.o.position.copy(m.h.a).sub(V().copy(m.h.a).applyQuaternion(q)); } },
    helice(rpm, dt) { for (const h of helices) { const w = Math.min(rpm * 6 * D2R, 95); h.a = (h.a + w * dt) % 6.2832; h.o.rotation.x = h.a * h.dir; h.dk.rotation.x = 0; const k = suave(500, 2600, rpm); h.dk.material.opacity = k * 0.95; h.o.material.opacity = 1 - 0.86 * k; h.o.visible = k < 0.999; h.dk.rotation.z = h.a * h.dir * 0.13; } },
    /* otra hélice sin rehacer el avión: [{x, y, z, D, dir}] en las medidas del diseño. Va donde iba la que había */
    otraHelice(prop) {
      if (!prop.length || prop.every((q, k) => helices[k] && Math.abs(helices[k].D - q.D) < 0.5)) return; const sitio = helices.map((h) => ({ x: h.o.position.x, y: h.o.position.y, z: h.o.position.z, dir: h.dir, a: h.a }));
      for (const h of helices.splice(0)) { const q = h.o.parent; G.remove(q); sueltas.splice(sueltas.indexOf(q), 1); q.traverse((n) => { if (n.geometry) n.geometry.dispose(); if (n.material) n.material.dispose(); }); }
      prop.forEach((q, k) => { const h = sitio[k] || q; extra(palas(h.x, h.y || 0, h.z || 0, q.D, h.dir || q.dir || -1)); if (sitio[k]) helices[helices.length - 1].a = sitio[k].a; });
    },
    fin() { raiz.traverse((n) => { if (n.geometry) n.geometry.dispose(); if (n.material && !(n.material.userData && n.material.userData.keep)) { n.material.dispose(); } }); if (!o.disco) dt.dispose(); } };
}

// ------------------------------------------------------------------ los aviones de los demás (volar con amigos)
/* mientras llega su forma, o si no se puede dibujar: ala, cuerpo y cola con sus medidas */
function silueta(d) {
  const n = (v, a, b, x) => clamp(Number.isFinite(+v) ? +v : x, a, b), w = (d && d.wing) || {}, f = (d && d.fuselage) || {}, b = n(w.span, 200, 5000, 1000), c = n(w.root_chord, 30, 1500, b * 0.18), L = f.on === false ? c * 1.2 : n(f.length, 100, 5000, b * 0.75), raiz = new THREE.Group(), G = new THREE.Group(), m = new THREE.MeshLambertMaterial({ color: 0xd5dade, side: THREE.DoubleSide });
  const caja = (x, y, z, X, Z = 0) => { const q = new THREE.Mesh(new THREE.BoxGeometry(x, y, z), m); q.position.set(X, 0, Z); G.add(q); }; caja(c, b, c * 0.09, 0); caja(L, b * 0.07, b * 0.07, L * 0.5 - c * 1.1); if (f.on !== false) { caja(c * 0.5, b * 0.34, c * 0.06, L - c * 1.4); caja(c * 0.5, c * 0.06, b * 0.14, L - c * 1.4, b * 0.08); }
  raiz.add(G); return { raiz, G, mandos: [], medio: b / 2, mueve() {}, helice() {}, fin() { raiz.traverse((q) => { if (q.geometry) q.geometry.dispose(); }); m.dispose(); } };
}
/* pon / quita / mueve / pantalla. La forma la calcula sim_otros_worker.js, de uno en uno; aquí sólo se suben las mallas, en una pausa del navegador y con los programas de la tarjeta ya compilados */
function losOtros({ R, S, cam, movil, medida, coloca }) {
  const T = new Map(), cola = []; let w = null, hola = false, sinTaller = false, ahora = null, num = 0, muerto = false, disco = null, reposo = 0, pide = null, tAnt = 0, almacen = null;
  const plano = new THREE.PlaneGeometry(1, 1), mA = new THREE.Matrix4(), mP = new THREE.Matrix4(), v = V(), espera = (ms) => new Promise((r) => setTimeout(r, ms)), pausa = () => new Promise((r) => (window.requestIdleCallback ? requestIdleCallback(() => r(), { timeout: 700 }) : setTimeout(r, 40)));
  const ALTO = 0.014; mP.set(1, 0, -SOL.x / SOL.z, SOL.x / SOL.z * ALTO, 0, 1, -SOL.y / SOL.z, SOL.y / SOL.z * ALTO, 0, 0, 0, ALTO, 0, 0, 0, 1);      // aplasta contra el suelo siguiendo al sol
  import('./sim_modelo.js?v=1').then((m) => { pide = m.pide; }).catch(() => {});
  /* los perfiles, con el mismo almacén de la página pero uno propio. Si no llegan en 6 s, el parecido */
  async function perfiles(d, getAf) {
    const ids = [...new Set(['wing', 'wing2', 'wing3', 'htail', 'vtail'].flatMap((k) => (d && d[k] ? [d[k].airfoil, d[k].tip_airfoil] : [])).filter((x) => typeof x === 'string' && /^[a-z0-9][a-z0-9_.:-]{0,60}$/i.test(x)))], af = {};
    try { getAf = await getAf; if (!getAf) { almacen ||= (await import('./picker.js?v=2')).createAfStore(); for (const id of ids) almacen.get(id); for (let k = 0; k < 60 && !muerto && ids.some((id) => almacen.get(id).status === 'loading'); k++) await espera(100); getAf = almacen.res; } for (const id of ids) { const r = getAf(id); if (r && r.xs) af[id] = { xs: r.xs, up: r.up, lo: r.lo }; } } catch (e) { console.warn('simulador: sin perfiles', e); }
    return af;
  }
  const cierra = () => { clearTimeout(reposo); if (w) { w.terminate(); w = null; hola = false; } };
  const enTaller = (d, af, celda) => new Promise((ok, no) => {
    clearTimeout(reposo); if (!w) { try { w = new Worker(new URL('./sim_otros_worker.js?v=1', import.meta.url), { type: 'module' }); } catch (e) { sinTaller = true; no(e); return; } }
    const n = ++num, vence = () => { const e = hola; cierra(); if (!e) sinTaller = true; no(new Error('tarda demasiado')); }; let tope = setTimeout(vence, hola ? 12000 : 25000); const fin = (f, x) => { clearTimeout(tope); reposo = setTimeout(cierra, 15000); f(x); };
    w.onerror = (e) => { if (!hola) sinTaller = true; cierra(); clearTimeout(tope); no(new Error('taller: ' + ((e && e.message) || 'no arranca'))); };
    w.onmessage = ({ data: q }) => { if (q.hola) { hola = true; clearTimeout(tope); tope = setTimeout(vence, 12000); w.postMessage(manda); return; } if (q.n !== n) return; if (q.r) fin(ok, q.r); else fin(no, new Error(q.e)); }; const manda = { n, d, af, celda }; if (hola) w.postMessage(manda);      // antes de que salude, el mensaje se perdería (sus módulos esperan al catálogo)
  });
  async function forma(t) {
    const af = await perfiles(t.d, t.getAf), b = clamp(+((t.d || {}).wing || {}).span || 1000, 100, 5000), celda = b / (movil ? 130 : 450); let r = null; if (muerto || t.fuera) return null;
    if (!sinTaller) { try { r = await enTaller(t.d, af, celda); } catch (e) { if (!sinTaller) throw e; } }
    if (!r && !muerto && !t.fuera) { const m = await import('./sim_otros_worker.js?v=1'); await pausa(); r = m.hace(t.d, af, celda); }      // navegador sin módulos en un worker: aquí mismo, en una pausa
    return r;
  }
  function sombraDe(s) {
    const px = new Uint8Array(s.n * s.n * 4); for (let i = 0; i < s.a.length; i++) { px[4 * i] = 12; px[4 * i + 1] = 20; px[4 * i + 2] = 8; px[4 * i + 3] = s.a[i]; } const x = new THREE.DataTexture(px, s.n, s.n); x.colorSpace = THREE.SRGBColorSpace; x.magFilter = x.minFilter = THREE.LinearFilter; x.needsUpdate = true;
    const o = new THREE.Mesh(plano, new THREE.MeshBasicMaterial({ map: x, transparent: true, depthWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })); o.renderOrder = 2; o.matrixAutoUpdate = false; o.frustumCulled = false; o.visible = false; return { o, s, x, fin() { S.remove(o); x.dispose(); o.material.dispose(); } };
  }
  /* Los programas de la tarjeta que puede pedir un avión cualquiera, de uno en uno y en las pausas: compilarlos cuando ya se está volando para la imagen (hasta medio segundo). Se guardan hasta el final */
  let tibio = null; const muestras = []; const calienta = () => (tibio ||= (async () => {
    disco ||= discoTex(); const mesh = () => ({ v: new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0]), n: new Float32Array([0, 0, 1, 0, 0, 1, 0, 0, 1]), uv: new Float32Array(9), i: new Uint16Array([0, 1, 2]) }), pz = (group, kind = group) => ({ id: group, group, kind, side: 1, mesh: mesh() });
    const wing = { span: 1000 }, extras = ['prop', 'motor', 'wire', 'tube', 'axle', 'edf'].map((kind) => ({ kind, x: 0, y: 0, z: 0, d: 200, mesh: mesh() }));
    muestras.push(hazAvion({ type: 'x', wing }, null, null, { disco, hecho: { piezas: [...['wing', 'fuselage', 'strut', 'canopy'].map((k) => pz(k)), pz('aileron', 'wing')], extras: [] } }), hazAvion({ type: 'x', wing, paint: {} }, null, null, { disco, hecho: { piezas: [...['wing', 'vtail', 'fuselage', 'cowl', 'gear', 'float', 'wheel'].map((k) => pz(k)), { ...pz('strut'), sub: ['window', 'dark', 'duct', 'rim'].map((kind) => ({ kind, mesh: mesh() })) }], extras } })); const s = sombraDe({ n: 1, a: [0] }); s.o.visible = true; muestras.push({ raiz: { children: [{ children: [s.o] }] }, fin: () => s.fin() });
    for (const A of muestras) for (const q of [...(A.G || A.raiz.children[0]).children]) { if (muerto) return; await pausa(); if (muerto) return; try { await Promise.race([R.compileAsync(q, cam, S), espera(3000)]); } catch (e) { console.warn(e); } }
  })().catch((e) => console.warn('simulador: sin calentar', e)));
  const cuelga = (t, A, cg) => { if (t.A) { S.remove(t.A.raiz); t.A.fin(); } A.raiz.scale.setScalar(0.001); if (cg) A.G.position.set(-cg[0], -cg[1], -cg[2]); A.raiz.visible = false; S.add(A.raiz); t.A = A; if (t.e) situa(t, t.e, 0); };
  async function sigue() {
    if (ahora || muerto) return; const t = ahora = cola.shift(); if (!t) return;
    try {
      const [r] = await Promise.all([forma(t), calienta()]); if (r && !muerto && !t.fuera) {
        await pausa(); if (muerto || t.fuera) return; disco ||= discoTex(); const A = hazAvion(r.d, null, null, { hecho: r, disco }); A.medio = r.medio;
        try { if (R.compileAsync) await Promise.race([R.compileAsync(A.raiz, cam, S), espera(4000)]); } catch (e) { console.warn(e); }
        if (muerto || t.fuera) { A.fin(); return; } await pausa(); if (muerto || t.fuera) { A.fin(); return; }
        cuelga(t, A, r.cg); t.tri = r.tri; t.cg = r.cg; if (t.som) t.som.fin(); t.som = r.sombra ? sombraDe(r.sombra) : null; if (t.som) S.add(t.som.o); t.lista = true; if (t.e) situa(t, t.e, 0);
      }
    } catch (e) { console.warn('simulador: no se pudo dibujar un avión, va la silueta', e); t.mal = true; }
    finally { t.hecho(); ahora = null; sigue(); }
  }
  function situa(t, e, dt) {
    const A = t.A; t.e = e; A.raiz.visible = true; coloca(A.raiz, e.pos, e.q); const vivo = (e.banderas & 1) && !(e.banderas & 12), gas = e.gas || 0; t.rpm = mezcla(t.rpm || 0, vivo ? (gas > 0.02 ? 900 + 6000 * gas : 500) : 0, dt ? 1 - Math.exp(-dt / 0.15) : 1);
    A.helice(t.rpm, dt); if (pide) A.mueve((c) => (c.q ? pide(c.q, e.mandos) : 0));
    const s = t.som; if (s) { const z = A.raiz.position.z, d = s.s; s.o.visible = z < 160; if (s.o.visible) { mA.makeScale(d.x1 - d.x0, d.y1 - d.y0, 1).setPosition((d.x0 + d.x1) / 2 - t.cg[0], (d.y0 + d.y1) / 2 - t.cg[1], 0); A.raiz.updateMatrix(); s.o.matrix.copy(mP).multiply(A.raiz.matrix).multiply(mA); s.o.matrixWorldNeedsUpdate = true; s.o.material.opacity = mezcla(0.62, 0.3, suave(3, 60, z)); } }
  }
  const quita = (id) => { const t = T.get(id); if (!t) return; T.delete(id); t.fuera = true; const i = cola.indexOf(t); if (i >= 0) { cola.splice(i, 1); t.hecho(); } if (t.A) { S.remove(t.A.raiz); t.A.fin(); } if (t.som) t.som.fin(); };
  return {
    /* → promesa: ya tiene su forma de verdad (o la silueta, si no se pudo). El mismo diseño otra vez no hace nada */
    pon(id, d, getAf) {
      const clave = JSON.stringify(d), v0 = T.get(id); if (muerto) return Promise.resolve(); if (v0 && v0.clave === clave) return v0.p;
      const t = { id, d, getAf, clave, e: v0 ? v0.e : null }; t.p = new Promise((r) => { t.hecho = r; }); if (v0) { v0.fuera = true; const i = cola.indexOf(v0); if (i >= 0) cola.splice(i, 1); v0.hecho(); t.A = v0.A; t.som = v0.som; t.cg = v0.cg; t.lista = v0.lista; }      // cambió de avión: el de antes sigue hasta que esté el nuevo
      T.set(id, t); if (!t.A) cuelga(t, silueta(d)); cola.push(t); sigue(); return t.p;
    },
    quita,
    /* al entrar en una sala, antes de despegar (pon() también lo hace, pero entonces quizá ya se está volando) */
    calienta,
    /* la lista de red.muestra(): cada cuadro, ANTES de pinta() */
    mueve(lista) { const n = performance.now(), dt = tAnt ? Math.min(0.1, (n - tAnt) / 1000) : 0; tAnt = n; for (const t of T.values()) t.va = false; for (const e of lista) { const t = T.get(e.id); if (t) { t.va = true; situa(t, e, dt); } } for (const t of T.values()) if (!t.va && t.A.raiz.visible) { t.A.raiz.visible = false; if (t.som) t.som.o.visible = false; t.e = null; } },
    /* DESPUÉS de pinta(). px de .sm-3d. Dentro: el punto justo encima del avión; fuera: el punto del borde por donde está, y ang hacia dónde (rad, 0 = derecha, + = abajo) */
    pantalla(id) {
      const t = T.get(id); if (!t || !t.e) return null; const [w0, h0] = medida(), p = t.A.raiz.position, dist = p.distanceTo(cam.position), f = 1 / Math.tan(cam.fov * D2R / 2), alto = Math.max(80, h0), px = (t.A.medio || 500) / 500 / Math.max(0.1, dist) * f * alto / 2;
      v.copy(p).applyMatrix4(cam.matrixWorldInverse); const delante = v.z < -cam.near; let x = 0, y = 0; if (delante) { v.applyMatrix4(cam.projectionMatrix); x = (v.x + 1) / 2 * w0; y = (1 - v.y) / 2 * h0; }
      if (delante && x >= 0 && x <= w0 && y >= 0 && y <= h0) return { x, y: Math.max(0, y - Math.min(0.22 * px + 6, h0 * 0.3)), dentro: true, lejos: px < 12, dist, ang: 0 };
      let dx = delante ? x - w0 / 2 : v.x, dy = delante ? y - h0 / 2 : -v.y; if (Math.abs(dx) + Math.abs(dy) < 1e-6) dy = 1; const k = Math.min(w0 / 2 / Math.max(1e-6, Math.abs(dx)), h0 / 2 / Math.max(1e-6, Math.abs(dy))); return { x: w0 / 2 + dx * k, y: h0 / 2 + dy * k, dentro: false, lejos: px < 12, dist, ang: Math.atan2(dy, dx) };
    },
    info: () => [...T.values()].map((t) => ({ id: t.id, lista: !!t.lista, mal: !!t.mal, tri: t.tri || 0, taller: !sinTaller })),
    avion: (id) => { const t = T.get(id); return t ? t.A : null; },      // (sólo las pruebas: test_sim_multi.py mide dónde y cómo se ha dibujado)
    fin() { muerto = true; for (const id of [...T.keys()]) quita(id); cierra(); for (const A of muestras) A.fin(); plano.dispose(); if (disco) disco.dispose(); },
  };
}

// ------------------------------------------------------------------ la escena entera
export const CAMARAS = ['piloto', 'detras', 'avion'];
/* 'avion' = FPV: en el morro, por delante de todo lo suyo (no se ve el avión por dentro). grados: la cámara, y la mira, respecto al morro (app/combate.py usa los mismos); ancho: lo que abarca de lado a lado */
export const FPV = { grados: -3, ancho: 104 };
export function escena(caja, { movil = false, lupa = null } = {}) {
  const R = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' }), S = new THREE.Scene(), cam = new THREE.PerspectiveCamera(45, 1, 0.08, 9000); cam.up.set(0, 0, 1);
  const tope = Math.min(movil ? 1.5 : 2, devicePixelRatio || 1); let dens = tope, lento = 0, rapido = 0; R.setPixelRatio(dens); R.toneMapping = THREE.ACESFilmicToneMapping; R.toneMappingExposure = 1.0; R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFShadowMap; caja.prepend(R.domElement);
  const C = cielo(R, movil), t = { value: 0 }; S.background = C.fondo; S.environment = C.env;
  S.add(new THREE.HemisphereLight(0xcfe2f5, 0x6f7a45, 1.25)); const sol = new THREE.DirectionalLight(0xfff1d8, 3.1); sol.castShadow = true; sol.shadow.mapSize.set(movil ? 1024 : 2048, movil ? 1024 : 2048); sol.shadow.bias = -0.0006; sol.shadow.normalBias = 0.004; sol.shadow.radius = 2.6; S.add(sol, sol.target);
  const tex = hierbaTex(), F = new THREE.Group(); F.add(suelo(tex)); lomas(F); const hierbas = matas(R, movil ? 2600 : 11000, t); F.add(arboles(movil ? 420 : 1100), hierbas); cosas(F); S.add(F); const M = manga(); S.add(M.G);
  // la sombra: un trozo de suelo que va con el avión (así es nítida a cualquier altura)
  const som = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.55, color: 0x0c1408, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })); som.receiveShadow = true; som.renderOrder = 2; S.add(som);
  // la niebla iguala el horizonte: su color se lee del propio cielo ya pintado (three la mezcla después de ajustar el tono)
  S.fog = new THREE.FogExp2(0xb4c4d2, 0.00042);
  { const T = new THREE.WebGLRenderTarget(4, 4), px = new Uint8Array(64), vis = [...S.children].map((o) => [o, o.visible]); vis.forEach(([o]) => { o.visible = false; }); R.setSize(4, 4, false); cam.aspect = 1; cam.fov = 1; cam.position.set(0, 0, 0); cam.lookAt(10, 3, 0.05); cam.updateProjectionMatrix(); R.render(S, cam); const gl = R.getContext(); gl.readPixels(0, 0, 4, 4, gl.RGBA, gl.UNSIGNED_BYTE, px); if (px[0] + px[1] + px[2] > 60) S.fog.color.setRGB(px[20] / 255, px[21] / 255, px[22] / 255, THREE.SRGBColorSpace); T.dispose(); vis.forEach(([o, v]) => { o.visible = v; }); }
  const B2D = new THREE.Matrix4().set(-1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1), N2S = new THREE.Matrix4().set(0, 1, 0, 0, 1, 0, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1), mq = new THREE.Matrix4(), QW = new THREE.Quaternion();
  let A = null, cual = 'piloto', w = 0, h = 0, primera = true, restos = null, giroM = 0, mg = [0, 0]; const mira = V(), pos = V(), vel = V(), ade = V(), arr = V(), cp = V(), tmp = V(), tmp2 = V(), rumbo = V(0, 1, 0);
  const tam = () => { const a = caja.clientWidth, b = caja.clientHeight; if (!a || !b || (a === w && b === h)) return; w = a; h = b; R.setSize(w, h); lente(); };
  const lente = () => { const [x, y] = mg, W = Math.max(80, w - x), A2 = Math.max(80, h - y); cam.aspect = W / A2; if (x || y) cam.setViewOffset(W, A2, -x, 0, w, h); else cam.clearViewOffset(); cam.updateProjectionMatrix(); };
  const ro = new ResizeObserver(tam); ro.observe(caja); tam();
  function camara(dt, E) {
    const b = A.vano, k = (T) => (primera ? 1 : 1 - Math.exp(-dt / T)); let fov = 45;
    if (cual === 'muestra') { giroM += dt * 0.05; const a = -0.72 + 0.16 * Math.sin(giroM * 2), r = b * (cam.aspect < 1 ? 1.9 : 1.55) * (restos ? 1.7 : 1) + 0.25; mira.copy(pos); mira.z -= b * 0.02; cp.set(pos.x - Math.cos(a) * r, pos.y - Math.sin(a) * r * 1.0, pos.z + r * 0.30); cam.position.copy(cp); cam.up.set(0, 0, 1); cam.lookAt(mira); fov = 40; }
    else if (cual === 'piloto') {
      cp.set(PILOTO.e, PILOTO.n, PILOTO.ojos); const dist = Math.max(1, tmp.copy(pos).sub(cp).length()), alto = Math.max(0, pos.z), ver = Math.min(1, cam.aspect);
      let q = 2 * Math.atan(b / dist / 2) / D2R / 0.19 / ver; q = clamp(q, movil ? 10 : 9.5, 52);
      // que se vea el suelo mientras se pueda: cerca de la pista entran el avión y su sombra; más arriba, al menos el horizonte (el avión queda por encima del centro)
      const plano = Math.hypot(pos.x - cp.x, pos.y - cp.y), abajo = Math.atan2(alto, plano) / D2R, junto = 1 - suave(5, 14, alto), hor = (Math.atan2(pos.z - cp.z, plano) / D2R + 1.8) / 0.8, g = 1 - suave(20, 31, hor);
      fov = Math.max(q, junto * Math.min(50, abajo * 1.75 + 5), g * hor); const baja = g * suave(1, 6, hor) * (h < 500 ? 0.22 : 0.3) * fov * D2R; tmp2.copy(pos); tmp2.z -= Math.max(junto * alto * 0.42, dist * Math.tan(baja)); const kk = k(0.09); if (primera) mira.copy(tmp2); else mira.lerp(tmp2, kk); cam.position.copy(cp); cam.up.set(0, 0, 1); cam.lookAt(mira); fov = mezcla(cam.fov, fov, k(0.5));
    } else if (cual === 'detras') {
      const v = Math.hypot(vel.x, vel.y); tmp.set(v > 2 ? vel.x / v : ade.x, v > 2 ? vel.y / v : ade.y, 0).normalize(); rumbo.lerp(tmp, k(0.28)).normalize(); tmp2.copy(pos).addScaledVector(rumbo, -b * 2.5).add(tmp.set(0, 0, b * 0.72)); tmp2.z = Math.max(0.28, tmp2.z); if (primera) cp.copy(tmp2); else { cp.addScaledVector(vel, dt); cp.lerp(tmp2, k(0.16)); } cp.z = Math.max(0.28, cp.z); cam.position.copy(cp); cam.up.set(0, 0, 1); mira.copy(pos).addScaledVector(rumbo, b * 1.2); mira.z += b * 0.16; cam.lookAt(mira); fov = cam.aspect < 1 ? 66 : 50;
    } else { cam.position.copy(pos).addScaledVector(ade, 0.03 - (A.caja.min.x + A.G.position.x) / 1000).addScaledVector(arr, b * 0.06); cam.position.z = Math.max(0.12, cam.position.z); cam.up.copy(arr); cam.lookAt(tmp.copy(cam.position).addScaledVector(ade, 10).addScaledVector(arr, 10 * Math.tan(FPV.grados * D2R))); fov = clamp(2 * Math.atan(Math.tan(FPV.ancho * D2R / 2) / cam.aspect) / D2R, 56, 84); }
    if (Math.abs(cam.fov - fov) > 0.01) { cam.fov = fov; cam.updateProjectionMatrix(); } primera = false;
  }
  const coloca = (raiz, p, q) => { mq.copy(N2S).multiply(tmpM.makeRotationFromQuaternion(QW.set(q[1], q[2], q[3], q[0]))).multiply(B2D); raiz.position.set(p[1], p[0], -p[2]); raiz.quaternion.setFromRotationMatrix(mq); };
  const api = {
    R, S, cam, THREE, otros: losOtros({ R, S, cam, movil, medida: () => [w, h], coloca }),
    avion(d, getAf, cg, prop) { if (A) { S.remove(A.raiz); A.fin(); } A = hazAvion(d, getAf, prop); restos = null; A.G.position.set(-cg[0], -(cg[1] || 0), -(cg[2] || 0)); A.raiz.scale.setScalar(0.001); S.add(A.raiz); primera = true; return A; },
    /* el centro de gravedad se movió dentro del avión: el dibujo se cuelga del punto nuevo (el avión no se mueve en el campo) */
    centro(cg) { if (A) A.G.position.set(-cg[0], -(cg[1] || 0), -(cg[2] || 0)); },
    /* el avión de verdad, de lado (o desde arriba), sin hélice, con el morro a la izquierda y fondo transparente (al preparar el avión: en vuelo daría un tirón) → {c: lienzo, x0, x1, z0, z1} mm del diseño. arriba: en vertical va Y, recortado a ±tope mm */
    retrato(ancho, { arriba = false, tope = 1e9 } = {}) {
      if (!A) return null; const G = A.G, vis = [], luz = new THREE.Group(), p0 = A.raiz.position.clone(), q0 = A.raiz.quaternion.clone(), hel = A.helices.map((h) => h.o.parent), b = new THREE.Box3(), t3 = V(); for (const q of G.children) if (!hel.includes(q)) for (const m of q.children) if (m.geometry) { m.geometry.boundingBox || m.geometry.computeBoundingBox(); b.union(tmpB.copy(m.geometry.boundingBox).translate(t3.copy(m.position))); }
      const v = arriba ? [Math.max(b.min.y, -tope), Math.min(b.max.y, tope)] : [b.min.z, b.max.z], x0 = b.min.x - 4, x1 = b.max.x + 4, z0 = v[0] - 4, z1 = v[1] + 4, W = Math.max(8, Math.round(ancho)), H = Math.max(8, Math.round(ancho * (z1 - z0) / (x1 - x0)));
      const T = new THREE.WebGLRenderTarget(W, H, { samples: 4, type: THREE.HalfFloatType, colorSpace: THREE.LinearSRGBColorSpace }), px = new Uint16Array(W * H * 4), c = new THREE.OrthographicCamera(x0, x1, z1, z0, 1, 1e5), fondo = S.background, niebla = S.fog, som = R.shadowMap.enabled;
      for (const o of S.children) if (o !== A.raiz) { vis.push([o, o.visible]); if (!o.isLight) o.visible = false; } S.background = null; S.fog = null; R.shadowMap.enabled = false; const sp = sol.position.clone(), st = sol.target.position.clone(); sol.position.set(-2, arriba ? -2 : -5, 5); sol.target.position.set(0, 0, 0); sol.target.updateMatrixWorld();
      for (const h of hel) h.visible = false; A.raiz.position.set(0, 0, 0); A.raiz.quaternion.identity(); A.raiz.scale.setScalar(1); const g0 = G.position.clone(); G.position.set(0, 0, 0);
      if (arriba) { c.position.set(0, 0, 5e4); c.up.set(0, 1, 0); } else { c.position.set(0, -5e4, 0); c.up.set(0, 0, 1); } c.lookAt(0, 0, 0); c.updateMatrixWorld();
      const cl0 = R.getClearColor(new THREE.Color()), ca = R.getClearAlpha(); let bien = true; try { R.setRenderTarget(T); R.setClearColor(0, 0); R.clear(); R.render(S, c); R.readRenderTargetPixels(T, 0, 0, W, H, px); } catch (e) { bien = false; console.warn('simulador: sin retrato', e); } R.setRenderTarget(null); R.setClearColor(cl0, ca); T.dispose();
      A.raiz.scale.setScalar(0.001); A.raiz.position.copy(p0); A.raiz.quaternion.copy(q0); G.position.copy(g0); for (const h of hel) h.visible = true; for (const [o, v2] of vis) o.visible = v2; S.background = fondo; S.fog = niebla; R.shadowMap.enabled = som; sol.position.copy(sp); sol.target.position.copy(st); sol.target.updateMatrixWorld();
      if (!bien) return null; const [cv, g] = lienzo(W, H), D = g.createImageData(W, H), f = THREE.DataUtils.fromHalfFloat, tono = (u) => { u = Math.max(0, u); u = u * (2.51 * u + 0.03) / (u * (2.43 * u + 0.59) + 0.14); return 255 * (u <= 0.0031308 ? 12.92 * u : 1.055 * Math.min(1, u) ** (1 / 2.4) - 0.055); };      // el mismo aire que la escena: sin esto sale quemado
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const a = 4 * (y * W + x), k = 4 * ((H - 1 - y) * W + x), al = f(px[a + 3]); if (!(al > 0)) continue; for (let j = 0; j < 3; j++) D.data[k + j] = tono(0.75 * f(px[a + j]) / al); D.data[k + 3] = Math.min(255, 255 * al); } g.putImageData(D, 0, 0); return { c: cv, x0, x1, z0, z1 };
    },
    get a() { return A; }, camara(c) { if (c && c !== cual) { cual = c; primera = true; } return cual; }, corte() { primera = true; },
    /* E = {pos:[n,e,d], q:[w,x,y,z] (avión→mundo), vel:[n,e,d], rpm, viento:{v,de}} ; dt en segundos de los de la película */
    pinta(E, dt) {
      if (!A || !w) return; t.value += dt; pos.set(E.pos[1], E.pos[0], -E.pos[2]); vel.set(E.vel[1], E.vel[0], -E.vel[2]); mq.copy(N2S).multiply(tmpM.makeRotationFromQuaternion(QW.set(E.q[1], E.q[2], E.q[3], E.q[0]))); ade.setFromMatrixColumn(mq, 0); arr.setFromMatrixColumn(mq, 2).negate(); mq.multiply(B2D); A.raiz.position.copy(pos); A.raiz.quaternion.setFromRotationMatrix(mq);
      A.helice(E.rpm || 0, dt); if (restos) cae(dt); M.mueve(E.viento ? E.viento.v : 0, E.viento ? E.viento.de : 0, t.value);
      const r = A.vano * 0.78, k = sol.shadow.camera, alto = Math.max(0, pos.z), L = alto / SOL.z; sol.target.position.copy(pos); sol.position.copy(pos).addScaledVector(SOL, r * 2.5); k.left = k.bottom = -r; k.right = k.top = r; k.near = r * 0.4; k.far = r * 5 + L * 1.05 + 2; k.updateProjectionMatrix(); sol.target.updateMatrixWorld();
      som.position.set(pos.x - SOL.x * L, pos.y - SOL.y * L, 0.012); som.scale.setScalar(r * 4); som.material.opacity = mezcla(0.60, 0.34, suave(3, 45, alto)); som.visible = L < 260;
      camara(dt, E); R.render(S, cam); aumenta();
    },
    /* al romperse, cada pieza sale por su lado y se queda en la hierba */
    rompe(v) { if (restos || !A) return; const r = azar(17), inv = A.raiz.quaternion.clone().invert(), f = clamp(v / 12, 0.25, 1.3); restos = A.sueltas.map((o) => ({ o, v: V((r() - 0.5) * 2.4, (r() - 0.5) * 2.4, 0.7 + r() * 2.1).multiplyScalar(f).addScaledVector(vel, 0.10 + 0.22 * r()), w: V(r() - 0.5, r() - 0.5, r() - 0.5).multiplyScalar(9 * f), p: V(), q: new THREE.Quaternion(), inv })); },
    margen(izq, abajo) { if (mg[0] === izq && mg[1] === abajo) return; mg = [izq, abajo]; if (w) lente(); },
    restaura() { if (!restos) return; for (const q of restos) { q.o.position.set(0, 0, 0); q.o.quaternion.identity(); } for (const m of A.mandos) m.g = 999; restos = null; },
    /* calidad: si el equipo no llega, menos puntos por pantalla (nunca menos cosas de golpe) */
    ritmo(ms) { if (ms > 24) { lento++; rapido = 0; } else { lento = Math.max(0, lento - 0.5); if (ms < 17.5) rapido++; } if (lento > 40 && dens > 0.7) { dens = Math.max(0.7, dens * 0.8); lento = 0; R.setPixelRatio(dens); w = 0; tam(); } else if (rapido > 1500 && dens < tope) { dens = Math.min(tope, dens * 1.15); rapido = 0; R.setPixelRatio(dens); w = 0; tam(); } return dens; },
    info: () => ({ llamadas: R.info.render.calls, tri: R.info.render.triangles, dens, fov: cam.fov, camara: cual }), tam,
    fin() { ro.disconnect(); api.otros.fin(); if (A) A.fin(); F.traverse((n) => { if (n.geometry) n.geometry.dispose(); if (n.material) { if (n.material.map) n.material.map.dispose(); n.material.dispose(); } }); tex.dispose(); C.fin(); R.dispose(); R.forceContextLoss && R.forceContextLoss(); R.domElement.remove(); },
  };
  /* la lupa: visto desde el suelo y lejos, un avión de un metro son cuatro puntos en la pantalla y no se sabe hacia dónde va. Un recuadro lo enseña de cerca, desde el mismo sitio
     (los ojos ven más fino que la pantalla: es lo que se vería allí). El recuadro lo pone la página; aquí sólo se pinta dentro */
  const cl = new THREE.PerspectiveCamera(5, 1.5, 1, 9000); cl.up.set(0, 0, 1); let hayLupa = false;
  function aumenta() {
    if (!lupa) return; const d = pos.distanceTo(cam.position), px = A.vano / d / (2 * Math.tan(cam.fov * D2R / 2)) * h; hayLupa = cual === 'piloto' && !restos && d > 12 && px < (hayLupa ? 105 : 85); if (lupa.hidden === hayLupa) lupa.hidden = !hayLupa; if (!hayLupa) return;
    const a = lupa.offsetWidth, b = lupa.offsetHeight, x = lupa.offsetLeft, y = h - lupa.offsetTop - b; if (!a || !b) return; cl.position.copy(cam.position); cl.lookAt(pos); cl.aspect = a / b; cl.fov = 2 * Math.atan(A.vano * 0.62 / cl.aspect / d) / D2R; cl.near = d * 0.3; cl.updateProjectionMatrix();
    const au = R.shadowMap.autoUpdate; R.shadowMap.autoUpdate = false; hierbas.visible = false; R.setScissorTest(true); R.setScissor(x, y, a, b); R.setViewport(x, y, a, b); R.render(S, cl); R.setScissorTest(false); R.setViewport(0, 0, w, h); hierbas.visible = true; R.shadowMap.autoUpdate = au;
  }
  const tmpM = new THREE.Matrix4(), tmpB = new THREE.Box3(), qd = new THREE.Quaternion(), eje = V(), rel = V();
  function cae(dt) {
    for (const q of restos) { if (q.fin) continue; q.v.z -= 9.8 * dt; rel.copy(q.o.userData.c).add(A.G.position).multiplyScalar(0.001).applyQuaternion(A.raiz.quaternion); const alt = pos.z + rel.z + q.p.z; q.p.addScaledVector(q.v, dt); if (alt + q.v.z * dt < 0.03 && q.v.z < 0) { q.p.z = 0.03 - pos.z - rel.z; if (Math.abs(q.v.z) < 0.6) q.fin = true; q.v.set(q.v.x * 0.45, q.v.y * 0.45, -q.v.z * 0.25); q.w.multiplyScalar(0.4); }
      const g = q.w.length() * dt; if (g > 1e-5) { eje.copy(q.w).normalize(); q.q.premultiply(qd.setFromAxisAngle(eje, g)); } rel.copy(q.o.userData.c); q.o.quaternion.copy(q.q); q.o.position.copy(rel).sub(tmp.copy(rel).applyQuaternion(q.q)).add(tmp2.copy(q.p).applyQuaternion(q.inv).multiplyScalar(1000)); }
  }
  return api;
}
