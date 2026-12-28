"""Piezas de los 36 tipos con foam_v3.build / _plans: numero de cuadernas, laterales, etc. y tiempos (sin OCC)."""
import sys, os, json, time, glob
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True; sys.path.insert(0,R); os.chdir(R)
from app import browser as B
class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy","PIL","fastapi","ezdxf"): raise ModuleNotFoundError(name, name=name)
sys.meta_path.insert(0, B._Finder); sys.meta_path.insert(0, Block); B.start()
from mech3d import aircraft as ac, foamboard as fb, foam_v3 as v3, aircraft_fw as fw
import collections
for f in sorted(glob.glob("docs/avion/tests/designs/*.json")):
    typ=os.path.basename(f)[:-5]; raw=json.load(open(f))["designs"]["def"]
    raw=dict(raw,build={"method":"foamboard"},foam={"thickness":3,"sheet":[100,1000],"paper":False,"material":"depron"})
    t=time.time(); B._used.clear()
    try:
        d,foam=fb.design_and_foam(raw); ctx=fb._ctx()
        if ac.is_v3(d):
            parts,tr,info=v3.build(d,foam,ctx); c=collections.Counter(p.group for p in parts); print(typ,"%.1fs"%(time.time()-t),dict(c),"usa" if B._used else "",len([w for w in ctx["warns"] if w["lvl"]=="bad"]),"malos")
        else:
            wc=fb.WingCtx(d,foam); P,_=(fb.fuselage_parts(d,wc,foam,ctx) if d["fuselage"]["on"] else ([],None)); print(typ,"clasico",dict(collections.Counter(p.group for p in P)))
    except Exception as e: print(typ,"ERROR",type(e).__name__,str(e)[:90])
