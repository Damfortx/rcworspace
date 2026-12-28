"""Revisión: de qué a qué tamaño sale cada tipo con las reglas corregidas (diseño normal escalado)."""
import sys,json,math,copy; Q="/tmp/rcworkshop-scratch/balsa"; sys.path.insert(0,Q)
import proto2 as p, numpy as np
from mech3d import aircraft as ac
CAPS=[(2,5),(2,8),(2,10),(3,3),(3,5),(3,8),(3,10),(4,10),(5,10),(6,12)]
for typ in("trainer","trainer_low","sport","stol","glider","motoglider","bush"):
    raw=json.load(open(f"docs/avion/tests/designs/{typ}.json"))["designs"]["def"]; b0=raw["wing"]["span"]; out=[]
    for b in range(800,1601,50):
        k=b/b0; q=copy.deepcopy(raw); q["cuts"]={}
        for s in("wing",):
            for f in("span","root_chord","tip_chord","sweep"): q[s][f]=raw[s][f]*k
        d=ac.normalize_design(q); w=d["wing"]; S=ac.surfaces(d)["wing"]; W=raw["mass"]["target_g"]/1000*k*k; yc=ac.make_fus(ac.normalize_design(raw)).ab(raw["wing"]["x"]+.4*S.cr/k)[0]*k
        a=ac.get_airfoil(w["airfoil"]); tc=float((a["zu"]-a["zl"]).max()); e=1.0 if b<=1000 or tc<.105 else 1.5
        Mr=1.5*(10 if typ=="sport" else 6)*W*9.81*b/8; Le=S.L-(ac.tip_len(w) if w.get("tip")=="round" else 0)
        cs={}
        def H(y,x):
            t=y/S.L
            if t not in cs: U,L=p.panel(S,t); cs[t]=(p.off(U,e,1),p.off(L,e,-1))
            U,L=cs[t]; return p.ip(U,x)-p.ip(L,x)
        ys=np.linspace(0,Le,21); xs=lambda y:S.xle(y/S.L)+.3*S.chord(y/S.L); Hi=[H(y,xs(y)) for y in ys]
        best=None
        for hc,wc in CAPS:
            h=Hi[0]-hc
            if h<=0 or hc*wc<max(Mr/(33*h)-.25*e*.3*S.cr,9) or Hi[0]-2*hc<7: continue
            re=max([y for y,h in zip(ys,Hi) if h-2*hc>=7]); key=(round(min(re/Le,.6),2),-hc*wc)
            if best is None or key>best[0]: best=(key,hc,wc,re/Le)
        if not best or best[3]<.35: out.append(f"{b}:larguero"); continue
        _,hc,wc,_=best; dn=(32*Mr/(2*math.pi*600))**(1/3); dr=next((x for x in(3,4,5,6,8) if x>=dn),None)
        if not dr: out.append(f"{b}:varilla"); continue
        o=max(4.7,wc/2+1.5)+dr/2; X=xs(0); ok=lambda l:min(H(y,X+sg*o) for sg in(1,-1) for y in(0,l))>=dr+1+l*math.tan(S.dih)
        g=max([l for l in range(20,260,2) if ok(l)] or [0]); re=min(g,max(.075*b,yc+3+max(50,.045*b))); arm=re-3-yc; tau=1.5*Mr/max(arm,1)/(9*(Hi[0]-2*hc))
        out.append(f"{b}:{'SI' if arm>=40 and tau<=5 else 'NO'}(Ø{dr} {hc}x{wc} a{arm:.0f} t{tau:.1f})")
    print(typ,*out)
