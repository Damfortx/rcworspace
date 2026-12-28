"""Revisión: peso completo y sitio de la batería, pieza a pieza según el §3, en números."""
import sys,json,math; Q="/tmp/rcworkshop-scratch/balsa"; sys.path.insert(0,Q)
import proto2 as p, numpy as np
from mech3d import aircraft as ac
trap=lambda f,a,b,n=80:(lambda x:float(np.trapezoid(f(x),x)))(np.linspace(a,b,n))
CASES=[("trainer","def"),("trainer","max"),("trainer_low","min"),("trainer_low","def"),("trainer_low","max"),("sport","def"),("sport","max"),("stol","def"),("stol","max"),("glider","def"),("motoglider","def"),("bush","min"),("bush","def"),("bush","max"),("biplane","def")]
for typ,z in CASES:
    d=ac.normalize_design(json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"][z]); SS=ac.surfaces(d); F=ac.make_fus(d); S=SS["wing"]; b=d["wing"]["span"]; W=d["mass"]["target_g"]; m=d["mass"]
    A=np.vectorize(lambda x:F.ab(x)[0]); B=np.vectorize(lambda x:F.ab(x)[1])
    wing=0
    r=p.wing(typ,z); wing=r[0]["peso_ala"]+W/740*4
    Swing=2*S.L*(S.chord(0)+S.chord(1))/2
    if "wing2" in SS: S2=SS["wing2"]; A2=2*S2.L*(S2.chord(0)+S2.chord(1))/2; wing*=1+A2/Swing; Swing+=A2
    xw=S.x0+.4*S.cr
    h,v=SS["htail"],SS["vtail"]; X1=h.x0+d["htail"]["elevator"]["hinge"]*h.cr-3; ts=2 if b<1000 else 3; tq=3 if b<=1000 else 4 if b<=1300 else 5
    xc0,xc1=S.x0,S.x0+S.cr
    it=[]
    H=lambda x:np.maximum(2*B(x),20); Wd=lambda x:np.maximum(2*A(x),2*ts+3)
    side=2*trap(H,0,X1); cut=2*S.cr*.1*S.cr*.7
    it.append(("lat",(side-cut)*ts*130e-6,X1*.42))
    it.append(("largueros",4*(X1-S.cr*.5)*25*130e-6,X1*.45))
    deck=trap(Wd,0,xc0)+trap(Wd,xc1,X1)+trap(Wd,0,X1); it.append(("pisos",deck*2*130e-6,X1*.38))
    nf=max(4,math.ceil(X1/110)); it.append(("cuadernas",sum((2*(H(x)+Wd(x))*8)*3*400e-6 for x in np.linspace(80,X1,nf)),X1*.5))
    it.append(("cortafuegos",H(0.)*Wd(0.)*3*680e-6*(2 if W>1000 else 1),0))
    it.append(("bandejas",(xc0*Wd(xc0/2)*.9+90*Wd(xw))*3*400e-6,xc0*.6)); it.append(("placas",40*Wd(xw)*3*680e-6*1.5,xw))
    if b>1200: it.append(("dobl",2*trap(H,0,xc1)*3*130e-6*.8,xc1/2))
    Sh=2*h.L*(h.cr+h.chord(1))/2; Sv=v.L*(v.cr+v.chord(1))/2
    tail=(Sh+Sv)*tq*130e-6+10
    body=sum(float(q[1]) for q in it)
    film=(36 if b<900 else 50 if b<=1300 else 70)*1e-6*(2.06*(Swing+Sh+Sv)+side+deck)
    wood=wing/1.06+body+tail; glue=.06*wood; hw=12+(.05*W if (d.get("gear")or{}).get("kind") not in(None,"none") else 0)
    struct=wood+glue+film+hw
    mot,bat=.19*W,.17*W; ns=4 if W<2500 else 4; srv=ns*(14 if W>1500 else 9); rx=8+15  # cable
    tot=struct+mot+bat+srv+rx
    cg=ac.flight_stats(d)["cg_x"]
    xt=h.x0+.45*h.cr; Mx=wing/1.06*xw+sum(float(q[1])*float(q[2]) for q in it)+tail*xt+glue*xw+film*(xw*.75+xt*.25)+hw*xw+mot*-10+srv*xw+rx*(xc0*.8)
    xb=(cg*tot-Mx)/bat
    print(f"{typ:11s}{z:4s} meta {W:.0f} | ala {wing:.0f} cuerpo {body:.0f} cola {tail:.0f} lam {film:.0f} peg {glue:.0f} herr {hw:.0f} = estructura {struct:.0f} ({struct/W:.0%}) | total {tot:.0f} ({tot/W-1:+.0%}) carga {tot/(Swing/1e4):.0f} g/dm2 | cg {cg:.0f} bateria x={xb:.0f} (bandeja 0..{xc0:.0f}, mitad bateria ±35)", "" if 40<=xb<=xc0-40 else "<<< FUERA", {q[0]:round(float(q[1])) for q in it} if typ in("trainer","glider","biplane") else "")
