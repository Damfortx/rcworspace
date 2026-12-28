"""Revisión: peso completo y sitio de la batería, pieza a pieza según el §3, en números."""
import sys,json,math; Q="/tmp/rcworkshop-scratch/balsa"; sys.path.insert(0,Q)
import proto2 as p, numpy as np
from mech3d import aircraft as ac
trap=lambda f,a,b,n=80:(lambda x:float(np.trapezoid(f(x),x)))(np.linspace(a,b,n))

T={t["id"]:t for t in (lambda j:j if isinstance(j,list) else j["types"])(json.load(open("app/static/plane/data/types.json")))}
MAH=[300,450,650,800,1000,1300,1500,1800,2200,2700,3300,4000,5000]; ESC=[6,10,12,20,30,40,50,60,80,100]
def elec(t,M,b):
    P=M/1000*t["wkg"]; cells=2 if P<90 else 3 if P<450 else 4; V=3.7*cells; need=P*t["thr"]*t["minutes"]/60/V/.8*1000
    mAh=next((v for v in MAH if v>=need*.92),5000); prop=max(4,min(18,round(t["prop"]*b/25.4*2)/2))*25.4
    esc=4+.7*next(a for a in ESC if a>=P/(V*.9)*1.3); bw=30+.002*mAh; bh=6.5*cells+.0015*mAh
    return dict(P=P,cells=cells,mAh=mAh,bat=.028*mAh*cells+6,blen=max(40,min(200,3800*mAh*V/1000/(bw*bh))),bw=bw,bh=bh,mot=(12+.25*P)+(.00025*prop**2+2),esc=esc,srv=(7.5 if M<=450 else 11.5 if M<=2000 else 15.4),cable=.03*M)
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
    E=elec(T[typ],W,b); xr=xw-.4*S.cr; c=S.cr; cg=ac.flight_stats(d)["cg_x"]; xt=h.x0+.45*h.cr
    front=(2*trap(H,0,xc0)*ts*130e-6+4*xc0*25*130e-6+2*trap(Wd,0,xc0)*2*130e-6)/xc0; res=[]
    def solve(X0,aft):
        L=[(wing/1.06,xw)]+[(float(q[1]),float(q[2]) if q[0]!="cortafuegos" else X0) for q in it]+[(-front*X0,X0/2),(tail,xt),(glue,xw),(film,xw*.75+xt*.25),(hw,xw),(8+E["cable"],xw),(E["mot"],X0-18),(E["esc"],X0+45 if not aft else xc0-10),(2*E["srv"],xw),(2*E["srv"],xc1+30 if aft else xw+.15*c)]
        M=sum(q[0] for q in L); Mx=sum(q[0]*q[1] for q in L); t=M+E["bat"]; return t,(cg*t-Mx)/E["bat"],M,Mx
    t,xb,M,Mx=solve(0,False); t2,xb2,M2,Mx2=solve(0,True)
    hi=xc0+.60*c-E["blen"]/2; best=None
    for X0 in range(0,int(min(.45*xc0,xc0-.6*c))+1,5):
        q=solve(X0,True)
        if q[1]<=hi-10: best=(X0,round(q[1]),round(q[0])); break
    if not best:
        q=solve(X0,True); pl=max(0,(cg*q[0]-q[3]-E["bat"]*hi)/(xt+.5*h.cr-cg)); best=(X0,round(q[1]),round(q[0]),f"plomo cola {pl:.0f} g")
    print(f"{typ:11s}{z:4s} W{W:.0f} estr {struct:.0f} motor+hel {E['mot']:.0f} esc {E['esc']:.0f} bat {E['bat']:.0f}g {E['cells']}S{E['mAh']} {E['blen']:.0f}x{E['bw']:.0f}x{E['bh']:.0f} total {t:.0f} ({t/W-1:+.0%}) {t/(Swing/1e4):.0f}g/dm2 estr/total {struct/t:.0%}| cg {cg:.0f} BA {xc0:.0f} | spec tray fin {xc0-E['blen']/2:.0f}, pide x={xb:.0f} | atrasado: x={xb2:.0f}, tope {hi:.0f} | morro corto X0, x, total: {best}  morro queda {(xc0-best[0])/c:.2f}c")
