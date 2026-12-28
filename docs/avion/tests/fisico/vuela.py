"""Cuentas propias, sobre el papel: margen de estabilidad y guiñada con los cuerpos de verdad (Multhopp con el flujo del ala calculado con una red de vórtices; de lado, Munk × 0,7),
comparadas con los aviones de siempre, y el tubo del ala. Son estimaciones: sirven para comparar unos con otros, no para prometer nada."""
import glob, json, math, os, sys
import numpy as np
from base import DIS, H
from mech3d import aircraft as A, aircraft_aero as AE, aircraft_twin as tw


def outline(s,b2):
    P=[(0,0,s['root_chord'],0)]; z=0
    for p in s.get('panels') or [] if s.get('shape')=='panels' else []:
        z+=(p['y']-P[-1][0])*math.tan(math.radians(0)); P.append((p['y'],p['x'],p['chord'],z))
    P.append((b2,s['sweep'],s['tip_chord'],z+(b2-P[-1][0])*math.tan(math.radians(s.get('dihedral') or 0)))); return np.array(P)
def lattice(P,x0,z0,ny,nx,vert=False,y0=0):
    y=np.linspace(P[0,0],P[-1,0],ny+1); f=lambda v,i: np.interp(v,P[:,0],P[:,i]); Q=[]
    for a,b in zip(y,y[1:]):
        for j in range(nx):
            m=(a+b)/2; X=lambda v,t: x0+f(v,1)+f(v,2)*(j+t)/nx
            g=(lambda X,v:(X,y0,z0+v)) if vert else (lambda X,v:(X,v,z0+f(v,3)))
            A,B,C=g(X(a,.25),a),g(X(b,.25),b),g(X(m,.75),m); area=(b-a)*f(m,2)/nx
            Q.append((A,B,C,area,(b-a)))
    return Q
def vor(A,B,C):
    def seg(P,Q):
        r1,r2=C-P,C-Q; c=np.cross(r1,r2); n=(c*c).sum(-1); l1,l2=np.linalg.norm(r1,axis=-1),np.linalg.norm(r2,axis=-1); r0=Q-P
        k=np.where(n>1e-4,((r0*r1).sum(-1)/l1-(r0*r2).sum(-1)/l2)/np.maximum(n,1e-4),0)/(4*np.pi); return c*k[...,None]
    far=np.array([20000.,0,0]); return seg(A+far,A)+seg(A,B)+seg(B,B+far)
def solve(pan,normal,rhs):
    A=np.array([p[0] for p in pan],float);B=np.array([p[1] for p in pan],float);C=np.array([p[2] for p in pan],float)
    V=vor(A[None],B[None],C[:,None]); M=(V*normal[:,None]).sum(-1); return np.linalg.solve(M,rhs)
def una(raw,cg=None):
    raw=dict(raw)
    d=A.normalize_design(raw); an=AE.analyse(d); st=A.flight_stats(d); F=A.make_fus(d)
    if F is None or d['fuselage'].get('kind') in ('twin_boom','pod_boom','profile') or not hasattr(F,'prof'): return None
    w=d['wing']; mac=an['mac']; S=an['S']; b=an['b']; n=2 if tw.y(d) else 1; cg=cg or st['cg_x']
    X=np.linspace(.5,F.Ln-.5,200); P=F.prof(X); W=2*P[:,0]; Hh=P[:,2]+P[:,3]; dx=X[1]-X[0]
    Pw=outline(w,w['span']/2); q=lattice(Pw,w['x'],w['z'],20,5); q+= [((B[0],-B[1],B[2]),(a[0],-a[1],a[2]),(C[0],-C[1],C[2]),s,o) for a,B,C,s,o in q]
    N=np.tile([0.,0,1],(len(q),1)); G=solve(q,N,np.full(len(q),-1.)); Aa=np.array([p[0] for p in q],float);Bb=np.array([p[1] for p in q],float)
    zc=P[:,1]; ty=tw.y(d); C=np.c_[X,np.full(200,ty+1.),zc]; vz=(vor(Aa[None],Bb[None],C[:,None])[...,2]*G).sum(1)
    c0=float(np.interp(ty,Pw[:,0],Pw[:,2])); x0=w['x']+float(np.interp(ty,Pw[:,0],Pw[:,1])); be=np.clip(1+vz,0,2.5); be[(X>x0)&(X<x0+c0)]=0
    sh=n*math.pi/2*(W**2*be).sum()*dx/(S*mac)/an.get('a',4.6 if 'a' not in an else 1)          # en MAC
    nac=(d.get('engines') or {}).get('layout') in('twin','quad'); o=tw.new; tw.new=lambda _:False; raw=AE.analyse(d)['np']+(.05 if nac else .03)*mac; tw.new=o
    sm=(raw-cg)/mac-sh
    Sv=(st.get('vtail_area_dm2') or 0)*1e4; lv=(st.get('lv') or 0)+an['x25']-cg; v=d['vtail']; ar=v['height']*2/(v['root_chord']+v['tip_chord'])*1.5
    a=2*math.pi*ar/(2+math.sqrt(4+ar*ar)); nf=a*.9*Sv*lv/(S*b); nb=.7*n*math.pi/2*(Hh**2).sum()*dx/(S*b)
    pr=(d['engines'] or {}).get('prop_d',0) if (d['engines'] or {}).get('layout')=='nose' else 0; npz=n*.12*math.pi/4*pr*pr*cg/(S*b)
    return sh,sm,nf,nb,npz,nf-nb-npz,st['vv']
def tubo(d, M, ty):
    """Tubo gordo del ala de dos cuerpos: MPa a 4 g y cayendo sobre un solo cuerpo a 3 g, todo a él (pared 1 mm) y sin contar la piel."""
    w=d['wing']; y=ty/1000; L=w['span']/2000; D0=w['spars'][0]['d']; Z=math.pi/32*(D0**4-(D0-2)**4)/D0; mw=.32*M; mb=(M-mw)/2; s=np.linspace(0,L,4001); y1=w['panels'][0]['y']/1000
    c=np.where(s<y1,w['root_chord'],w['root_chord']+(w['tip_chord']-w['root_chord'])*(s-y1)/(L-y1)); e=np.sqrt(1-(s/L)**2); p=4*9.81*(M/2*(.5*c/np.trapezoid(c,s)+.5*e/np.trapezoid(e,s))-mw/2*c/np.trapezoid(c,s))
    Mo=lambda a: np.trapezoid(np.where(s>=a,p*(s-a),0),s)-(4*9.81*mb*(y-a) if a<y else 0)
    return D0, max(abs(Mo(0)),Mo(y))*1000/Z, 3*9.81*(mb*2*y+mw*y)*1000/Z
if __name__=='__main__':
    def di(n,r,mas=''): print(f"{n:28s} margen {r[1]*100:5.1f} % (los cuerpos quitan {r[0]*100:4.1f}) · guiñada {r[5]:+.3f} = deriva {r[2]:.3f} − cuerpo {r[3]:.3f} − hélice {r[4]:.3f}{mas}")
    B=[]
    for f in sorted(glob.glob(H+'/../designs/*.json')):
        n=os.path.basename(f)[:-5]; r=None if n=='twin_body' else una(json.load(open(f))['designs']['def'])
        if r: B.append(r); 'todos' in sys.argv and di(n,r)
    B=np.array([[x or 0 for x in r] for r in B]); print(f'LOS DE SIEMPRE ({len(B)}): margen mínimo {B[:,1].min()*100:.1f} %, guiñada mínima {B[:,5].min():+.3f}, la del medio {np.median(B[:,5]):+.3f}\n'); mal=0
    for n,j in DIS().items():
        r=una(j['design'])
        if not r: continue
        t=tubo(j['design'],j['eq']['mass_g']/1000,j['ty']) if j['ty'] else None; no=r[1]<.09 or r[5]<.005 or bool(t and max(t[1:])>350); mal+=no
        di(n,r,(f' · tubo Ø{t[0]:g}: {t[1]:.0f} MPa a 4 g, {t[2]:.0f} sobre un cuerpo' if t else '')+('  << MAL' if no else ''))
    print(mal,'mal'); sys.exit(bool(mal))
