"""Prototipo 3: cuerpo, cola y mandos en números para los 7 tipos de la v1."""
import sys, os, json, math
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True; sys.path.insert(0,R); os.chdir(R)
from mech3d import aircraft as ac, foamboard as fb
import numpy as np
for typ in ("trainer","trainer_low","sport","stol","glider","motoglider","bush"):
    raw=json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"]["def"]; d=ac.normalize_design(raw); S=ac.surfaces(d); w=S["wing"]; F=ac.make_fus(d); f=d["fuselage"]
    v3=ac.is_v3(d); x0=w.x0; c=w.cr
    top=lambda X:F.zc(X)+F.ab(X)[1]; bot=lambda X:F.zc(X)-F.ab(X)[1]
    X=np.linspace(x0+.05*c,x0+.95*c,15); hz=lambda fr,s: float(w.wpoint(1e-6,fr,s)[2])
    up=max(hz(fr,1) for fr in np.linspace(.05,.95,15)); lo=min(hz(fr,-1) for fr in np.linspace(.05,.95,15))
    tm=max(map(top,X)); bm=min(map(bot,X)); H=tm-bm
    mode="alta" if tm-up<lo-bm else "baja"; dz=(max(0,tm-up) if mode=="alta" else -(lo-bm)); left=(lo+dz-bm) if mode=="alta" else (tm-(up+dz))
    warns=[]
    try: C=ac._ctrl_params("wing",d,w,F,None,warns) if not v3 else ac._ctrl_v3("wing",d,w,F,S,warns)
    except Exception as e: C=repr(e)
    h=S["htail"]; v=S["vtail"]; Xh=np.linspace(h.x0,F.Ln,12); 
    print(typ,"v3" if v3 else "clasico",f"ala {mode} mueve {dz:+.0f} queda lateral {left:.0f} de {H:.0f} | morro libre {x0:.0f} | seccion BA {2*F.ab(x0)[0]:.0f}x{2*F.ab(x0)[1]:.0f} BF {2*F.ab(x0+c)[0]:.0f}x{2*F.ab(x0+c)[1]:.0f} detras {F.Ln-x0-c:.0f} | alto lateral max {max(top(x) for x in np.linspace(0,F.Ln,50))-min(bot(x) for x in np.linspace(0,F.Ln,50)):.0f}")
    print("   cola: x",round(h.x0),"..",round(h.x0+h.cr),"L",F.Ln,"sección en x0: top %.0f bot %.0f W %.0f; final top %.0f bot %.0f W %.0f"%(top(h.x0),bot(h.x0),2*F.ab(h.x0)[0],top(F.Ln),bot(F.Ln),2*F.ab(F.Ln)[0]),"est z %.0f b%.0f c%.0f/%.0f fijo %.0f"%(h.z0,2*h.L,h.cr,h.ct,.7*h.cr),"deriva x %.0f z %.0f alto %.0f c%.0f/%.0f"%(v.x0,v.z0,v.L,v.cr,v.ct),"dih cola",round(math.degrees(h.dih)))
    print("   mandos:",json.dumps(C,default=str)[:330] if not isinstance(C,str) else C, warns, "| tapa",f.get("hatch"),"cortafuegos",f["firewall"],"tren",(d.get("gear") or {}).get("kind"),"incid",w.incidence, "radio" in raw, [ (q.get("type"),q.get("servo")) for q in (d["wing"].get("controls") or [])][:2])
