"""Prototipo 2: costillas y alma en peine con polígonos de verdad, varillas, planchas y peso para los 7 tipos de la v1 (y tamaños)."""
import sys, os, json, math, time
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../..'))
sys.dont_write_bytecode=True; sys.path.insert(0,R); os.chdir(R)
from mech3d import aircraft as ac
import numpy as np
exec(open("/tmp/rcworkshop-scratch/balsa/proto_ala.py").read().split("for typ in")[0].split("T={t")[0].split("import numpy as np")[1])
CAPS=[(2,5),(2,8),(2,10),(3,3),(3,5),(3,8),(3,10),(4,10),(5,10),(6,12)]
exec("def panel"+open("/tmp/rcworkshop-scratch/balsa/proto_ala.py").read().split("def panel")[1].split("for typ in")[0])
RODS=[3,4,5,6,8]
area=lambda P:(lambda x,y:.5*abs(float(np.sum(x*np.roll(y,-1)-np.roll(x,-1)*y))))(*np.asarray(P).T)
def wing(typ,size,verbose=False):
    d=ac.normalize_design(json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"][size]); S=ac.surfaces(d)["wing"]; w=d["wing"]
    b=w["span"]; Lr=S.L-(ac.tip_len(w) if w.get("tip")=="round" else 0); W=d["mass"]["target_g"]/1000
    a=ac.get_airfoil(w["airfoil"]); tc=float((a["zu"]-a["zl"]).max())
    e=1.0 if b<=1000 or tc<.105 and b<=1700 else 1.5 if b<=1900 else 2.0
    tr=2.0 if S.cr<240 else 3.0; tw=3.0; n=10 if typ in("sport",) else 6; Mr=1.5*n*W*9.81*b/8
    xsp=lambda y:(S.xle(0)+.30*S.cr)+y*((S.xle(Lr/S.L)+.30*S.chord(Lr/S.L))-(S.xle(0)+.30*S.cr))/Lr
    N=math.ceil(Lr/min(max(40+.02*b,50),55 if e<=1 else 75)); ys=np.linspace(0,Lr,N+1)
    C=[]
    for y in ys:
        U,Lo=panel(S,y/S.L); C.append((U,Lo,off(U,e,1),off(Lo,e,-1),xsp(y)))
    Hi=[ip(c[2],c[4])-ip(c[3],c[4]) for c in C]
    cand=[]
    for hc,wc in CAPS:
        h=Hi[0]-hc; need=max(Mr/(33*h)-.25*e*.3*S.cr,9)
        cand.append((hc*wc>=need and Hi[0]-2*hc>=7, hc,wc,need))
    ok=[c for c in cand if c[0]]
    # la que deja alma ≥ 7 mm más lejos; a igualdad, la de menos madera
    def reach(hc): 
        k=[y for y,h in zip(ys,Hi) if h-2*hc>=7]; return max(k) if k else 0
    best=max(ok,key=lambda c:(round(min(reach(c[1])/Lr,.6),2),-c[1]*c[2])) if ok else None
    if not best: return dict(typ=typ,size=size,b=b,bad="sin larguero",H=Hi[0])
    _,hc,wc,_=best; hw=[h-2*hc for h in Hi]; comb=reach(hc)/Lr
    capend=max([y for y,h in zip(ys,hw) if h>=3] or [0])/Lr
    # varillas: dos, una a cada lado del alma
    dn=(32*Mr/(2*math.pi*600))**(1/3); dr=next((q for q in RODS if q>=dn-.05),None); rod=None
    if dr:
        g=S.dih; lim=min(.075*b, (Hi[0]-dr-1.0)/max(math.tan(g),1e-6))
        k=max(i for i,y in enumerate(ys) if y+tr<=lim+.01) if lim>=ys[1]+tr else 0
        rod=(dr,round(lim),k)
    # polígonos
    ribs=[];wb=[]
    for i,(y,c) in enumerate(zip(ys,C)):
        U,Lo,Ue,Le,xs=c; ch=S.chord(y/S.L); le=max(5,.035*ch); x0=S.xle(y/S.L)+le; x1=S.xle(y/S.L)+.75*ch
        full=y<=max(.06*b,ys[1])
        xt=x1-20
        def edge(P,Pe,sg):
            xq=np.unique(np.r_[np.linspace(x0,x1,60)]); o=[]
            f=lambda x:ip(Pe,x) if full or x<xs+wc/2 or x>xt else ip(P,x)
            pts=[(x,f(x)) for x in xq if abs(x-xs)>wc/2+.05 and abs(x-xt)>.05]
            z=ip(Pe,xs); pts+=[(xs-wc/2,ip(Pe,xs-wc/2)),(xs-wc/2,z-sg*hc)]; q=[(xs+wc/2,z-sg*hc),(xs+wc/2,ip(Pe if full else P,xs+wc/2))]
            if not full: q2=[(xt,ip(P,xt)),(xt,ip(Pe,xt))]
            else: q2=[]
            L=sorted([p for p in pts if p[0]<=xs-wc/2],key=lambda p:p[0]); L=[p for p in L if p!=(xs-wc/2,z-sg*hc)]+[(xs-wc/2,z-sg*hc)]
            Rr=[p for p in pts if p[0]>xs+wc/2]; A=[p for p in Rr if p[0]<xt]; B=[p for p in Rr if p[0]>xt]
            return L+q+A+q2+B
        up=edge(U,Ue,1); lo=edge(Lo,Le,-1)
        if hw[i]>=7:                       # ranura del alma desde abajo hasta la mitad
            zb=ip(Le,xs)+hc; zm=zb+hw[i]/2
            j=next(k for k,p in enumerate(lo) if abs(p[0]-(xs+wc/2))<1e-6 and abs(p[1]-zb)<1e-6)
            lo=lo[:j]+[(xs-tw/2,zb),(xs-tw/2,zm),(xs+tw/2,zm),(xs+tw/2,zb)]+lo[j:]
        P=np.array(up+lo[::-1]); ribs.append(P)
    Aribs=sum(map(area,ribs))
    nply=(rod[2]+1) if rod else 1
    m_r=2*(sum(area(P) for P in ribs[nply:])*tr*130e-6+sum(area(P) for P in ribs[:nply])*3*400e-6)
    A_web=sum((hw[i]+hw[i+1])/2*(ys[i+1]-ys[i]) for i in range(N) if hw[i+1]>=7); m_w=2*A_web*3*400e-6*.93
    m_c=2*2*capend*Lr*hc*wc*480e-6
    c0,c1=S.cr,S.chord(Lr/S.L); Sw=2*Lr*(c0+c1)/2; yc=max(.06*b,ys[1])
    A_sk=2*2*((.31*(c0+c1)/2)*Lr*1.06+20*Lr+ (.75-.31)*c0*yc); m_s=A_sk*e*130e-6
    m_le=2*Lr*max(5,.035*c0)*.055*c0*130e-6*.75
    a_c=.25*(c0+c1)/2; hh=np.interp(.75,a["xs"],a["zu"]-a["zl"])*(c0+c1)/2; m_a=2*Lr*a_c*hh*.55*130e-6
    m_rod=2*math.pi/4*dr**2*2*(rod[1] if rod else 0)*1500e-6 if dr else 0
    m=dict(costillas=m_r,alma=m_w,tapas=m_c,chapa=m_s,BA=m_le,BF_y_mandos=m_a,varillas=m_rod); tot=sum(m.values())*1.06
    big=max(np.ptp(P[:,1]) for P in ribs)
    return dict(typ=typ,size=size,b=b,W=W,e=e,tr=tr,tapa=f"{hc}x{wc}",ribs=2*len(ribs),alma=f"{hw[0]:.1f}→{hw[-1]:.1f}",peine=f"{comb:.0%}",tapa_hasta=f"{capend:.0%}",varilla=rod,peso_ala=round(tot),gdm2=round(tot/(Sw/1e4),1),pct=f"{tot/W/10:.0f}%",detalle={k:round(v) for k,v in m.items()}), ribs
if __name__=="__main__":
    for t in ("trainer","trainer_low","sport","stol","glider","motoglider","bush"):
        for z in ("min","def","max"):
            try: r=wing(t,z)
            except Exception as ex: print(t,z,"ERR",type(ex).__name__,ex); continue
            print(r if isinstance(r,dict) else r[0])
    r,P=wing("trainer","def"); from numpy import array
    print(np.round(P[3],2).tolist()[:6], len(P[3]))
