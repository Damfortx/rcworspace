"""Comprueba el tamaño sugerido y las varillas por fuera de las tapas."""
import sys,json,math; Q="/tmp/rcworkshop-scratch/balsa"; sys.path.insert(0,Q)
import proto2 as p, numpy as np
from mech3d import aircraft as ac
for typ in ("trainer","trainer_low","sport","stol","glider","motoglider","bush"):
    for z in ("min","def","max"):
        d=ac.normalize_design(json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"][z]); S=ac.surfaces(d)["wing"]; w=d["wing"]; b=w["span"]; Le=S.L-(ac.tip_len(w) if w.get("tip")=="round" else 0)
        a=ac.get_airfoil(w["airfoil"]); tc=float((a["zu"]-a["zl"]).max()); e=1.0 if b<=1000 or tc<.105 and b<=1700 else 1.5
        T=[S.thick_at(q,.3) for q in (0,Le/S.L)]; s=min(1600,max(800,math.ceil(b*(11+2*e)/(T[0]-.35*(T[0]-T[1]))/50)*50))
        r=p.wing(typ,z); r=r if isinstance(r,dict) else r[0]
        yc=ac.make_fus(d).ab(S.x0+.4*S.cr)[0]; msg=""
        if r.get("varilla"):
            dr,lim,k=r["varilla"]; wc=int(r["tapa"].split("x")[1]); hc=int(r["tapa"].split("x")[0]); g=S.dih; h=1e9
            for sg in(1,-1):
                for y in (0,lim):
                    t=y/S.L; U,L=p.panel(S,t); xs=S.xle(0)+.3*S.cr+sg*(max(3,wc)/2+1.5+dr/2); Ui,Li=p.off(U,e,1),p.off(L,e,-1)
                    h=min(h,p.ip(Ui,xs)-p.ip(Li,xs))
            need=dr+1+lim*math.tan(g); msg=f"varilla Ø{dr} alcance {lim} (R1 en {yc:.0f}+3: {'sí' if lim>=yc+3 else 'NO'}) alto libre {h:.1f} pide {need:.1f}"
        ok=800<=b<=1600 and "peine" in r and float(r["peine"][:-1])>=35
        print(f"{typ:12s}{z} b{b:.0f} {'sale' if ok else 'no'} sugerido {s} | {msg}")
