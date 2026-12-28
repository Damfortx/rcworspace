"""Prototipo de las reglas del ala de balsa (sólo números): alturas de larguero, alma, unión, peso. No es el código final."""
import sys, os, json, math
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True; sys.path.insert(0,R); os.chdir(R)
from mech3d import aircraft as ac
import numpy as np
T={t["id"]:t for t in (lambda j: j if isinstance(j,list) else j["types"])(json.load(open("app/static/plane/data/types.json")))}
CAPS=[(3,3),(3,5),(2,8),(3,8),(3,10),(4,10),(5,10),(6,12)]      # (alto, ancho)
def panel(S,t):
    """Extradós e intradós (x, n) en el marco del panel (con torsión, sin diedro)."""
    xs,zu,zl=S.af(t); c=S.chord(t); th=math.radians(S.tw*t); x0=S.xle(t)
    def r(z):
        a,b=xs*c-.25*c,z*c
        return np.c_[x0+.25*c+a*math.cos(th)+b*math.sin(th), -a*math.sin(th)+b*math.cos(th)]
    return r(zu),r(zl)
def off(P,e,sg):
    d=np.gradient(P,axis=0); n=np.c_[d[:,1],-d[:,0]]*sg; n/=np.maximum(np.linalg.norm(n,axis=1),1e-9)[:,None]
    return ac._mono(P+e*n)
ip=lambda P,x: float(np.interp(x,P[:,0],P[:,1]))
for typ in ("trainer","trainer_low","sport","stol","glider","motoglider","bush"):
  des=json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"]
  for size in ("min","def","max"):
    if size not in des: continue
    d=ac.normalize_design(des[size]); S=ac.surfaces(d)["wing"]; F=ac.make_fus(d); st=ac.flight_stats(d)
    b=d["wing"]["span"]; L=S.L; W=(d["mass"]["target_g"] if d.get("mass") else st["target_g"])/1000
    e=1.0 if b<=1000 else 1.5
    acro=typ in("sport","aero3d"); n=10 if acro else 6; M1=W*9.81*b/8
    f0=.30
    # tapa: la más pequeña que cumple en la raíz y cuyo núcleo cabe en la punta
    U,Lo=panel(S,0.0); x=S.xle(0)+f0*S.chord(0); H0=ip(off(U,e,1),x)-ip(off(Lo,e,-1),x)
    pick=None
    for hc,wc in CAPS:
        h=H0-hc; A=1.5*n*M1/(33*h)-.25*e*.3*S.chord(0)
        if hc*wc>=max(A,9): pick=(hc,wc); break
    hc,wc=pick or CAPS[-1]
    sep=min(max(40+.02*b,50),75)
    if e<=1: sep=min(sep,55)
    N=math.ceil((L-ac.tip_len(d["wing"]))/sep); ys=np.linspace(0,L-ac.tip_len(d["wing"]),N+1)
    hw=[]
    for y in ys:
        t=y/L; U,Lo=panel(S,t); x=S.xle(t)+f0*S.chord(t); hw.append(ip(off(U,e,1),x)-ip(off(Lo,e,-1),x)-2*hc)
    hw=np.array(hw); g=math.degrees(S.dih)
    # cuerda delante: angulo de la linea del 30 %
    xs30=[S.xle(y/L)+f0*S.chord(y/L) for y in ys]; ang=math.degrees(math.atan2(xs30[-1]-xs30[0],ys[-1]))
    dj=(32*1.5*n*M1/(math.pi*600))**(1/3); lj=0.075*b
    drop=lj*math.tan(S.dih); hj=H0+2*hc*0-2*hc
    xb=5.; tU=panel(S,ys[-1]/L); xq=S.xle(ys[-1]/L)+max(5,.03*S.chord(1)); hle=ip(tU[0],xq)-ip(tU[1],xq)
    te=.75; q=S.xle(.7)+te*S.chord(.7); hh=ip(panel(S,.7)[0],q)-ip(panel(S,.7)[1],q)
    U,Lo=panel(S,0.0); uz=ip(U,x if 0 else S.xle(0)+.3*S.cr); lz=ip(Lo,S.xle(0)+.3*S.cr)
    print(f"{typ:12s}{size:4s} b{b:.0f} W{W:.2f} c{S.cr:.0f}/{S.chord(ys[-1]/L):.0f} e{e} tapa{hc}x{wc}{'' if pick else '!!'} costillas/lado {len(ys)} sep{ys[1]:.0f} alma raíz{hw[0]:.1f} punta{hw[-1]:.1f} (>=7 hasta {sum(hw>=7)}/{len(ys)}) ang{ang:.1f}° dih{g:.1f} union Ø{dj:.1f} cae{drop:.1f} en {H0-2*hc:.1f}  BA punta {hle:.1f} bisagra {hh:.1f} | cuerpo top{F.H/2:.0f} ala z {S.z0+uz:.0f}/{S.z0+lz:.0f} bot {F.zc(S.x0+S.cr/2)-F.ab(S.x0+S.cr/2)[1]:.0f} W{2*F.ab(S.x0+S.cr/2)[0]:.0f} cola W{2*F.ab(F.Ln-1)[0]:.0f} H{2*F.ab(F.Ln-1)[1]:.0f} morro {2*F.ab(0)[0]:.0f}x{2*F.ab(0)[1]:.0f} xw{S.x0:.0f} h z0 {ac.surfaces(d)['htail'].z0:.0f}@{ac.surfaces(d)['htail'].x0:.0f}+{ac.surfaces(d)['htail'].cr:.0f} b{d['htail']['span']:.0f} v{ac.surfaces(d)['vtail'].z0:.0f} L{F.Ln:.0f}")
print(json.dumps({k:v for k,v in ac.normalize_design(json.load(open("docs/avion/tests/designs/trainer.json"))["designs"]["def"]).items() if k in("fuselage","htail","vtail","mass","print")},ensure_ascii=False)[:2600])
