"""Revisión: las reglas corregidas (unión, lengüeta, tornillos, borde de salida, bisagra) en los 14 casos + biplano."""
import sys,json,math; Q="/tmp/rcworkshop-scratch/balsa"; sys.path.insert(0,Q)
import proto2 as p, numpy as np
from mech3d import aircraft as ac
C=[("trainer","def"),("trainer","max"),("trainer_low","min"),("trainer_low","def"),("trainer_low","max"),("sport","def"),("sport","max"),("stol","def"),("stol","max"),("glider","def"),("motoglider","def"),("bush","min"),("bush","def"),("bush","max"),("biplane","def")]
for typ,z in C:
    d=ac.normalize_design(json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"][z]); SS=ac.surfaces(d); F=ac.make_fus(d); S=SS["wing"]; w=d["wing"]; b=w["span"]; W=d["mass"]["target_g"]/1000
    r=p.wing(typ,z)[0]; e=r["e"]; dr=r["varilla"][0]; hc,wc=map(int,r["tapa"].split("x")); yc=F.ab(S.x0+.4*S.cr)[0]; Mr=1.5*(10 if typ=="sport" else 6)*W*9.81*b/8; g=S.dih
    def H(t,q,inn=1,abs_=False):
        U,L=p.panel(S,t)
        if inn: U,L=p.off(U,e,1),p.off(L,e,-1)
        x=q if abs_ else S.xle(t)+q*S.chord(t); return p.ip(U,x)-p.ip(L,x)
    off=max(1.5+3.2,wc/2+1.5)+dr/2; xs=S.xle(0)+.3*S.cr
    fits=lambda l:min(H(y/S.L,xs+sg*off,1,True) for sg in(1,-1) for y in(0,l))>=dr+1+l*math.tan(g)
    geom=max(l for l in range(20,300) if fits(l)); want=max(.075*b,yc+max(50,.045*b)+3); re=min(geom,want); a=re-3-yc; hw=H(0,.3)-2*hc
    Fz=Mr/a; tau=1.5*Fz/(9*hw)
    tong=min(10,H(0,max(5,.035*S.cr)/S.cr)-1); le=max(5,.035*S.cr)
    qb=next(q for q in np.arange(.85,.5,-.01) if H(0,q)>=4)
    ail=w["ailerons"]; hh=ail["hinge"]; sa,sb=ail["start"],ail["end"]
    mid=(sa+sb)/2; ts=[H(t,.42) for t in np.linspace(sa,sb,8)]
    print(f"{typ:11s}{z:4s} alcance {re:.0f}/{geom} brazo {a:.0f} F {Fz:.0f} N tau alma+refuerzos {tau:.1f} (sin refuerzo, en ranura {1.5*Fz/(3*hw/2):.0f}) hueco varilla-refuerzo {off-dr/2-4.5:.1f} | lengüeta {tong:.1f} alto, larga {le+8:.1f} (12 deja {12-le-4:+.1f}) | tornillo al {qb:.0%} | bisagra alerón interior {H(sa,hh):.1f}→{H(sb,hh):.1f} | servo {H(mid,.42):.1f} máx {max(ts):.1f}")
    h=SS["htail"]; hf=d["htail"]["elevator"]["hinge"]; f=lambda t:h.xle(t)+hf*h.chord(t); xm=f(.5); te=lambda t:h.xle(t)+h.chord(t)
    print(f"      elevador: bisagra {f(0):.0f}→{f(1):.0f}, recta en {xm:.0f}; cuerda del mando raíz {te(0)-xm:.0f} punta {te(1)-xm:.0f} (antes {te(0)-f(0):.0f}/{te(1)-f(1):.0f}); error a 25° sin corregir {abs(f(1)-f(0))*math.sin(math.radians(25)):.1f} mm")
