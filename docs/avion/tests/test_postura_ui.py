"""Servos del ala acostados o de pie, como una persona: al abrir «Servos» salen acostados y su varilla llega al cuerno; «De pie» cambia el dibujo y el plano en los dos
lados; deshacer, rehacer y volver dejan todo igual que al principio; las palancas los mueven. En balsa, si no cabe de pie, lo dice y no cambia nada.
    .venv/bin/python docs/avion/tests/test_postura_ui.py http://127.0.0.1:PUERTO/avion trainer,biplane print3d,foamboard,balsa [CARPETA DE FOTOS]"""
import sys, os, json, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui_cdp import Page
U = sys.argv[1]; types = sys.argv[2].split(","); mats = sys.argv[3].split(","); CAP = sys.argv[4].rstrip("/") + "/" if len(sys.argv) > 4 else ""
RR = "window.plane.radio"; bad = 0
def ok(q, v, d=""):
    global bad; bad += not v; print(("  bien  " if v else "  MAL   ") + q + (f"  [{str(d)[:300]}]" if d != "" else ""), flush=True)
H = """const h0=window.plane.radio.check();const h=(a)=>{let x=2166136261;for(let i=0;i<a.length;i++){x^=Math.round(a[i]*50);x=Math.imul(x,16777619);}return x>>>0;};
const v=window.plane._view,g=v.altOn?v.G.alt:v.G.preview,o={};let n=0;g.traverse((m)=>{if(m.isMesh&&m.geometry&&m.geometry.attributes.position){const k=(m.userData.id||(m.parent&&m.parent.userData.id)||'?')+'#'+(n++);o[k]=h(m.geometry.attributes.position.array);}});if(v.altOn&&h0)o.servos=JSON.stringify(h0.servos.map((s)=>[s.pose,s.frame||s.pos,s.shaft]));return o;"""
SV = f"const c={RR}.check();return c&&c.servos.map((s)=>({{id:s.id,m:s.mount,pose:s.pose,type:s.type,ok:s.ok,pr:s.poses&&s.poses[s.pose]&&s.poses[s.pose].protrude,best:s.poses&&s.poses.best,up:s.poses&&s.poses.up&&s.poses.up.fits,fl:s.poses&&s.poses.flat&&s.poses.flat.fits}}))"
RODS = f"""const R={RR},res=R.check(),G=R._rig(),T=window.plane._view.camera.position.constructor;let w=0,n=0,sin=[];for(const l of res.links){{if(!l.ok){{sin.push(l.id);continue}}const rod=G.rods.get(l.id),arm=G.arms.get(l.servo),s=res.servos.find(q=>q.id===l.servo),h=G.horns.find(q=>q.userData.link===l.id);if(!rod||!arm||!h){{sin.push(l.id+'?');continue}}
const tip=new T(s.arm.len,0,0).applyQuaternion(arm.quaternion).add(arm.position),ho=new T(+l.horn.x_off||0,l.horn.h,0).applyQuaternion(h.quaternion).add(h.position),e=new T(0,0,l.geo.len).applyQuaternion(rod.quaternion).add(rod.position);n++;w=Math.max(w,tip.distanceTo(rod.position),ho.distanceTo(e));}}return [n,w,sin]"""
def foto(p, n):
    if CAP: p.shot(n)
def plan(p, m):
    if m == "balsa": return p.js("const b=await window.plane.balsa.plans();return b?JSON.stringify(b).length+':'+(()=>{const s=JSON.stringify(b);let x=0;for(let i=0;i<s.length;i++)x=(Math.imul(x,31)+s.charCodeAt(i))|0;return x})():null")
    if m == "foamboard": return p.js("const {hash:_h,summary:_s,...b}=await window.plane.foamPlans();const s=JSON.stringify(b)||'';let x=0;for(let i=0;i<s.length;i++)x=(Math.imul(x,31)+s.charCodeAt(i))|0;return s.length+':'+x")
    return "-"
def quiet(p, m):
    p.settle(400)
    if m != "balsa": p.js(f"await {RR}.settled(); return 1", raise_=False)
    p.wait(f"!{RR}.state().busy", 40); r = plan(p, m); p.settle(300); time.sleep(.3); return r
for t in types:
    for m in mats:
        print(f"== {t} {m}", flush=True); t0 = time.time()
        p = Page(U, 1366, 768)
        try:
            p.js(f"await window.plane.chooseType('{t}'); return 1"); p.settle(500)
            p.js("document.querySelectorAll('dialog[open]').forEach((x)=>x.close());return 1")
            if m != "print3d":
                p.js(f"window.plane.method('{m}'); return 1", raise_=False); p.settle(600)
                if p.js("return window.plane.method()") != m: p.js(f"document.querySelector('#fab-sel [data-fab={m}]').click();return 1"); p.settle(600)
            ok("método", p.js("return window.plane.method()") == m, p.js("return window.plane.method()"))
            quiet(p, m)
            p.click("[data-rail=servos]"); p.wait(f"{RR}.state().ready", 60); a0 = quiet(p, m)
            if m != "balsa": p.js(f"{RR}.tab('place');return 1")
            s0 = p.js(SV) or []; ala = [s for s in s0 if s.get("m") == "wing"]
            ok("servos del ala acostados", ala and all(s.get("pose") == "flat" for s in ala), [(s["id"], s.get("pose"), s.get("type"), s.get("pr")) for s in s0])
            if m != "balsa":
                r = p.js(RODS); ok("varilla del brazo a su cuerno", r[1] < .05 and not r[2], r)
            h0 = p.js(H)
            p.js("const b=document.querySelector('#radio-cams [data-cam=below]');b&&b.click();return 1", raise_=False); time.sleep(.6); foto(p, f"{CAP}{t}_{m}_1acostado.png")
            if not ala: continue
            sid = next((s["id"] for s in ala if s["id"].endswith("R")), ala[0]["id"])
            p.click(f'[data-servo="{sid}"]'); time.sleep(.5)
            ok("dibujitos Acostado / De pie", p.js("return document.querySelectorAll('.rpose [data-pose]').length") == 2, p.js("const e=document.querySelector('.rposay');return e&&e.innerText"))
            if not next(s for s in s0 if s["id"] == sid)["up"]:
                p.click('.rpose [data-pose=up]'); time.sleep(.6); print("   no cabe de pie:", p.js("return document.querySelector('.rposay').innerText")); a1 = quiet(p, m)
                ok("si no cabe, no cambia", p.js(SV) == s0 and a1 == a0); foto(p, f"{CAP}{t}_{m}_2depie.png"); continue
            p.click('.rpose [data-pose=up]'); time.sleep(.3); a1 = quiet(p, m); s1 = p.js(SV); h1 = p.js(H)
            two = [s.get("pose") for s in s1 if s["id"][:-1] == sid[:-1]]
            ok("De pie en los dos lados", two and all(x == "up" for x in two), two)
            if m != "print3d": ok("cambia el plano", a1 != a0, (a0, a1))
            cambia = [k for k in h1 if h0.get(k) != h1[k]]; ok("cambia el dibujo", bool(cambia), cambia[:8])
            if m != "balsa":
                r = p.js(RODS); ok("de pie: varilla a su cuerno", r[1] < .05 and not r[2], r)
            red = p.js(f"return {RR}.warnings().filter(w=>w.level==='red').map(w=>w.text)"); ok("sin avisos rojos", not red, red)
            foto(p, f"{CAP}{t}_{m}_2depie.png")
            p.js("window.plane.undo();return 1"); a2 = quiet(p, m); s2 = p.js(SV); h2 = p.js(H)
            ok("deshacer vuelve a acostado", s2 == s0 and a2 == a0, (a0, a2) if a2 != a0 else [(x, y) for x, y in zip(s0, s2) if x != y])
            ok("deshacer: mismo dibujo", h2 == h0, [k for k in set(h0) | set(h2) if h0.get(k) != h2.get(k)][:8])
            p.js("window.plane.redo();return 1"); quiet(p, m); ok("rehacer: de pie", [s.get("pose") for s in p.js(SV)] == [s.get("pose") for s in s1])
            if not p.js("return !!document.querySelector('.rpose')"): p.click(f'[data-servo="{sid}"]'); time.sleep(.4)
            p.click('.rpose [data-pose=flat]'); time.sleep(.3); a3 = quiet(p, m); s3 = p.js(SV); h3 = p.js(H)
            ok("volver a Acostado: igual que al principio", s3 == s0 and a3 == a0 and h3 == h0, dict(s=[(x, y) for x, y in zip(s0, s3) if x != y], plan=(a0, a3) if a0 != a3 else 0, dib=[k for k in set(h0) | set(h3) if h0.get(k) != h3.get(k)][:5]))
            if m != "balsa":
                p.js(f"{RR}.tab('test');return 1"); time.sleep(.4)
                p.js(f"return {RR}.stick({{ail:1,ele:.6}})"); r = p.js(RODS); w = p.js(f"return {RR}.angles().controls"); ok("palancas: mueven y la varilla sigue", r[1] < .05 and any(abs(v) > 3 for v in w.values()), (r, w)); time.sleep(.3)
                foto(p, f"{CAP}{t}_{m}_3palancas.png")
        except Exception as e:
            ok("EXC", False, repr(e)); foto(p, f"{CAP}{t}_{m}_EXC.png")
        finally:
            ok("consola limpia", not p.errors and not p.failed, (p.errors[:2], p.failed[:2])); p.close(); print(f"   {time.time()-t0:.0f}s", flush=True)
print("MAL:", bad); sys.exit(1 if bad else 0)
