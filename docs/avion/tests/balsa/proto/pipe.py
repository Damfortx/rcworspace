import sys, os, json, time, glob
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True
sys.path.insert(0,R); os.chdir(R)
from app import browser as B
class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy","PIL","fastapi"): raise ModuleNotFoundError(name, name=name)
sys.meta_path.insert(0, B._Finder); sys.meta_path.insert(0, Block)
B.start()
from mech3d import aircraft as ac, foamboard as fb, foam_v3 as v3, aircraft_fw as fw
import numpy as np
MODS=lambda: sorted(m for m in sys.modules if m.startswith("mech3d."))
print(MODS())
what=sys.argv[1]
if what=="routes":
    for typ in ("trainer","biplane","jet_edf","fw_zagi","profile3d","twin_boom"):
        raw=json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"]["def"]
        raw=dict(raw,build={"method":"foamboard"}); body=json.dumps(raw)
        for p in ("/foam","/foam/svg","/foam/dxf"):
            t=time.time(); st,h,b=B.call("POST","/api/plane"+p,{},{},body); print(typ,p,st,len(b),"%.2fs"%(time.time()-t))
if what=="nest":                                    # costillas de balsa de verdad con Part + layout tal cual
    for typ in ("trainer","biplane","cargo","fw_zagi"):
        raw=json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"]["def"]; d=ac.normalize_design(raw)
        if fw.is_fw(d):
            afs={a:ac.get_airfoil(a) for a in {d["wing"]["airfoil"], d["wing"]["tip_airfoil"] or d["wing"]["airfoil"]}}
            S={"wing":fw.make_surf(d,afs)}
        else: S=ac.surfaces(d)
        parts=[]
        for k,s in S.items():
            ys=np.linspace(2,s.L-2,max(2,int(s.L/50)+1))
            for i,y in enumerate(ys):
                p=fb.Part(f"rib_{k}_{i+1}",f"Costilla {i+1}","rib",qty=s.sides,grain=True); P=s.outline(y/s.L,-1.5)
                p.add("cut",P,closed=True); p.num=len(parts)+1; p.label(); p.v3=True; parts.append(p)
        t=time.time(); [ (p.clip(),p.place_label(),p.normalize()) for p in parts]; t1=time.time()-t
        for sheet in ([100,1000],[300,600]):
            for p in parts: p.__dict__.pop("sheets",None)
            ctx=fb._ctx(); t=time.time(); sh=fb.layout(parts,{"sheet":sheet},ctx); dt=time.time()-t
            A=sum(p.area()*p.qty for p in parts); print(typ,sheet,"piezas",len(parts),"copias",sum(p.qty for p in parts),"planchas",len(sh),ctx["packing"],"uso %.0f%%"%(100*A/(len(sh)*sheet[0]*sheet[1])),"etiquetas %.2fs layout %.2fs"%(t1,dt),[w["msg"][:60] for w in ctx["warns"]][:2])
