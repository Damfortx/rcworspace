"""Revisión: lo que el spec da por supuesto, medido en los 7 tipos + biplano."""
import sys,json,math; Q="/tmp/rcworkshop-scratch/balsa"; sys.path.insert(0,Q)
import proto2 as p, numpy as np
from mech3d import aircraft as ac
np.set_printoptions(precision=1,suppress=True)
CASES=[("trainer","def"),("trainer","max"),("trainer_low","min"),("trainer_low","def"),("trainer_low","max"),("sport","def"),("sport","max"),("stol","def"),("stol","max"),("glider","def"),("motoglider","def"),("bush","min"),("bush","def"),("bush","max"),("biplane","def")]
for typ,z in CASES:
    d=ac.normalize_design(json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"][z]); SS=ac.surfaces(d); F=ac.make_fus(d)
    for wn in ("wing","wing2"):
        if wn not in SS: continue
        S=SS[wn]; w=d[wn]; b=w["span"]; Le=S.L-(ac.tip_len(w) if w.get("tip")=="round" else 0); W=d["mass"]["target_g"]/1000
        a=ac.get_airfoil(w["airfoil"]); tc=float((a["zu"]-a["zl"]).max()); e=1.0 if b<=1000 or tc<.105 and b<=1700 else 1.5
        n=10 if typ=="sport" else 6; Mr=1.5*n*W*9.81*b/8*(.55 if "wing2" in SS else 1)
        yc=F.ab(S.x0+.4*S.cr)[0]
        def H(t,x,inn=0):
            U,L=p.panel(S,t); 
            if inn: U,L=p.off(U,e,1),p.off(L,e,-1)
            return p.ip(U,x)-p.ip(L,x)
        out=[]
        for t in (0,Le/S.L):
            c=S.chord(t); x0=S.xle(t); le=max(5,.035*c)
            g=np.linspace(.4,.995,240); ext=np.array([H(t,x0+q*c) for q in g])
            f=lambda h: g[max([i for i,v in enumerate(ext) if v>=h] or [0])]
            hin=.75 if w["ailerons"]["on"] else .75; hin=w["ailerons"]["hinge"]
            out.append(dict(c=round(c),le=round(le,1),frente=round(H(t,x0+le,1),1),rib_fin=round(f(2+2*e),2),falta_BS=round((1-f(2+2*e))*c),bis_ext=round(H(t,x0+hin*c),1),h85=round(H(t,x0+.85*c,1),1),h78=round(H(t,x0+.78*c,1),1),servo=round(H(t,x0+.42*c,1),1)))
        print(typ,z,wn,f"b{b:.0f} e{e} W{W:.2f} yc{yc:.0f} Mr{Mr:.0f} z0 {S.z0:.0f}"); [print("    ",o) for o in out]
        r=p.wing(typ,z)[0] if wn=="wing" else None
        if r:
            dr,_,_=r["varilla"]; hc,wc=map(int,r["tapa"].split("x")); g=S.dih
            # alcance geometrico con dos definiciones
            for off_ in (max(3,wc)/2+1.5+dr/2, max(1.5+3.2,wc/2+1.5)+dr/2):
                def fits(l):
                    h=min(H(y/S.L,S.xle(0)+.3*S.cr+sg*off_,1) for sg in(1,-1) for y in (0,l)); return h>=dr+1+l*math.tan(g)
                lim=max([l for l in range(20,300) if fits(l)] or [0])
                nec=max(.075*b,yc+50); re=min(lim,nec); arm=min(re,.075*b)-yc; arm2=re-3-yc
                print(f"     varilla Ø{dr} x±{off_:.1f} tope geom {lim} | 0.075b={.075*b:.0f} -> brazo R1-fin {arm:.0f} F={Mr/max(arm,1):.0f}N ; yc+50 -> alcance {re:.0f} brazo {arm2:.0f} F={Mr/max(arm2,1):.0f}N")
    # cola: linea de bisagra
    for k in ("htail","vtail"):
        S=SS[k]; q=d[k]; hh=(q.get("elevator") or q.get("rudder"))["hinge"]
        xr=S.xle(0)+hh*S.chord(0); xt=S.xle(1)+hh*S.chord(1); print(f"   {k} bisagra raiz {xr:.0f} punta {xt:.0f} angulo {math.degrees(math.atan2(xt-xr,S.L)):.1f}° cr{S.cr:.0f} L{S.L:.0f}")
