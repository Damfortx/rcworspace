"""Exportar piezas a STL/STEP y generar un visor 3D HTML autocontenido."""
import base64, json, os
from build123d import export_stl, export_step, Compound, Location


def export_parts(parts: dict, outdir: str = "build"):
    """parts: {nombre: Part orientado como se imprime}. Escribe STL + STEP por pieza."""
    os.makedirs(outdir, exist_ok=True)
    for name, p in parts.items():
        export_stl(p, f"{outdir}/{name}.stl")
        export_step(p, f"{outdir}/{name}.step")
    return list(parts)


def export_assembly(assembly: dict, outdir: str = "build", name: str = "assembly"):
    """assembly: {nombre: Part ya posicionado}. Un STEP con todo + visor HTML."""
    os.makedirs(outdir, exist_ok=True)
    export_step(Compound(list(assembly.values())), f"{outdir}/{name}.step")
    items = []
    for n, p in assembly.items():
        path = f"{outdir}/.{n}.tmp.stl"
        export_stl(p, path, tolerance=0.02, angular_tolerance=0.2)
        items.append({"name": n, "stl": base64.b64encode(open(path, "rb").read()).decode()})
        os.remove(path)
    html = _VIEWER.replace("__DATA__", json.dumps(items))
    open(f"{outdir}/{name}.html", "w").write(html)


_VIEWER = """<!doctype html><meta charset=utf-8><title>Vista 3D</title>
<style>html,body{margin:0;height:100%;background:#1b1e23;font:13px system-ui;color:#ddd}
#l{position:absolute;top:8px;left:8px;background:#0008;padding:8px;border-radius:6px}
label{display:block;cursor:pointer}</style><div id=l></div>
<script type=importmap>{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>
<script type=module>
import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {STLLoader} from 'three/addons/loaders/STLLoader.js';
const data=__DATA__;
const sc=new T.Scene(),cam=new T.PerspectiveCamera(45,innerWidth/innerHeight,.1,5000);
const r=new T.WebGLRenderer({antialias:true});r.setSize(innerWidth,innerHeight);document.body.append(r.domElement);
sc.add(new T.HemisphereLight(0xffffff,0x334455,1.1));const d=new T.DirectionalLight(0xffffff,1.6);d.position.set(60,-80,120);sc.add(d);
const g=new T.Group();g.rotation.x=-Math.PI/2;sc.add(g);
const ld=new STLLoader(),pal=[0xe5a53b,0x5aa9e6,0x7bc87b,0xd9686b,0xb48ad9,0x4fc9c0,0xcfcfcf,0xe08a4a];
data.forEach((it,i)=>{const b=Uint8Array.from(atob(it.stl),c=>c.charCodeAt(0));
 const m=new T.Mesh(ld.parse(b.buffer),new T.MeshStandardMaterial({color:pal[i%pal.length],metalness:.1,roughness:.55}));g.add(m);
 const l=document.createElement('label');l.innerHTML='<input type=checkbox checked> '+it.name;l.firstChild.onchange=e=>m.visible=e.target.checked;document.getElementById('l').append(l)});
const bx=new T.Box3().setFromObject(g),c=bx.getCenter(new T.Vector3()),s=bx.getSize(new T.Vector3()).length();
cam.position.set(c.x+s*.7,c.y+s*.5,c.z+s*.8);const o=new OrbitControls(cam,r.domElement);o.target.copy(c);
(function a(){requestAnimationFrame(a);o.update();r.render(sc,cam)})();
</script>"""
