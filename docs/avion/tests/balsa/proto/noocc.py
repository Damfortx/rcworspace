"""Simula Pyodide: mismo arranque que app/browser.py con build123d/OCP/scipy/PIL ausentes. Que rutinas de geometria corren en los 36 tipos."""
import sys, os, json, time, glob
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True
sys.path.insert(0,R); os.chdir(R)
class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy","PIL","fastapi"): raise ModuleNotFoundError(name, name=name)
from app import browser as B
sys.meta_path.insert(0, B._Finder)      # build123d/OCP fantasma aunque esten instalados
sys.meta_path.insert(0, Block)
t=time.time(); B.start(); print("start %.1fs"%(time.time()-t))
print("build123d real cargado:", hasattr(sys.modules.get("build123d"),"__file__") and sys.modules["build123d"].__file__)
from mech3d import aircraft as ac, aircraft_body as body, aircraft_ctx as cx, aircraft_fw as fw, foamboard as fb, foam_v3 as v3
import numpy as np
fails={}; okc={}; tm={}
def tryf(name, fn, typ):
    B._used.clear(); t=time.time()
    try:
        r=fn(); bad=list(B._used)
        if bad: fails.setdefault(name,[]).append((typ,"usa "+bad[0]))
        else: okc[name]=okc.get(name,0)+1
        return r
    except Exception as e:
        fails.setdefault(name,[]).append((typ,f"{type(e).__name__}: {str(e)[:70]}")); return None
    finally: tm[name]=tm.get(name,0)+time.time()-t
fs=sorted(glob.glob("docs/avion/tests/designs/*.json"))
for f in fs:
    typ=os.path.basename(f)[:-5]; q=json.load(open(f))
    raw=q["designs"]["def"]
    d=tryf("normalize_design",lambda:ac.normalize_design(raw),typ)
    if d is None: continue
    tryf("flight_stats",lambda:ac.flight_stats(d),typ)
    if fw.is_fw(d):
        afs={a:ac.get_airfoil(a) for a in {d["wing"]["airfoil"], d["wing"]["tip_airfoil"] or d["wing"]["airfoil"]}}
        S=tryf("fw.make_surf",lambda:fw.make_surf(d,afs),typ)
        tryf("fw.Surf.outline+place",lambda:[S.place(t,S.outline(t)) for t in np.linspace(0,1,20)],typ)
        tryf("fw.Surf.inner(1.5)",lambda:[S.inner(t,1.5) for t in np.linspace(0,1,20)],typ)
        tryf("fw.wing_cuts",lambda:fw.wing_cuts(d),typ); tryf("fw.spar_data",lambda:fw.spar_data(d["wing"]),typ)
        tryf("fw.fins",lambda:fw.fins(d,fw.planform(d["wing"])),typ)
        tryf("fw.elevon_ctrl",lambda:fw.elevon_ctrl(d,S,[]),typ)
        tryf("fw.pod_sec",lambda:fw.pod_sec(d["pod"],50.0,fw.pod_zb(d)),typ)
        continue
    surfs=tryf("surfaces",lambda:ac.surfaces(d),typ); F=tryf("make_fus",lambda:ac.make_fus(d),typ)
    for k,S in surfs.items():
        tryf("Surf.outline+place+to_world",lambda:[S.to_world(S.place(t,S.outline(t))) for t in np.linspace(0,1,20)],typ)
        tryf("Surf.inner(1.5mm)",lambda:[S.inner(t,1.5) for t in np.linspace(0,1,20)],typ)
        if k in ac.WING_KINDS:
            w=[]
            if isinstance(d[k].get("controls"),list): tryf("ctx.wing_controls",lambda:cx.wing_controls(d,S,F,w,k,surfs),typ)
            else: tryf("ac._ctrl_v3",lambda:ac._ctrl_v3(k,d,S,F,surfs,w),typ)
        tryf("ac.surf_cuts",lambda:ac.surf_cuts(d,k,S),typ)
        tryf("ac._rib_positions",lambda:ac._rib_positions(d[k]["structure"],S.L),typ)
        if k in ("wing","wing2","wing3","htail"): tryf("ac._spar_runs",lambda:[ac._spar_runs(S,sp,0.2,[], "x") for sp in d[k].get("spars",[])],typ)
        tryf("body.ctrl_blocks",lambda:body.ctrl_blocks(d,k,S),typ)
    if F is not None:
        tryf("Fus.sec",lambda:[F.sec(x) for x in np.linspace(1,F.Ln-1,30)],typ)
        if getattr(F,"v3",False): tryf("Fus.prof",lambda:F.prof(np.linspace(0,F.Ln,50)),typ)
        if getattr(F,"v3",False): tryf("Fus.eroded",lambda:F.eroded(F.Ln/2,3.0),typ)
        for n in ("nose_motor","canopy_dome","cockpit","window_polys","edf_data"):
            if ac.is_v3(d): tryf("body."+n,lambda:getattr(body,n)(d,F),typ)
        if ac.is_v3(d):
            for n in ("nacelles","motors","gear_layout","strut_data","boom_data"): tryf("body."+n,lambda:getattr(body,n)(d,F,surfs),typ)
            tryf("body.fuselage_slots",lambda:body.fuselage_slots(d),typ)
    tryf("ac.tail_link",lambda:ac.tail_link(d,surfs,F),typ)
print("OK:",json.dumps(okc,indent=0).replace("\n"," "))
print("FALLA:"); 
for k,v in fails.items(): print(" ",k,len(v),v[:4])
print({k:round(v,2) for k,v in tm.items() if v>.3})
