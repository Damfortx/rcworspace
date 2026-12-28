"""¿Se puede meter la batería por la tapa hasta su sitio? Búsqueda de camino (x, z, giro) con las piezas de verdad; el ala, quitada y puesta."""
import sys,os,json,gzip,numpy as np
from scipy.signal import fftconvolve
from scipy.ndimage import label
from dex import *
from base import DIS, lee
def ocupa(Ds,y0,bw,x0,z0,nx,nz):
    G=np.zeros((nx,nz),bool)
    for D in Ds:
        y=((D.k>>32)+O[0])*D.p; z=((D.k&0xffffffff)-(1<<20)+O[1])*D.p; m=abs(y-y0)<=bw/2
        for a,b,q in zip(D.a[m],D.b[m],z[m]):
            j=int(round(q-z0)); 
            if 0<=j<nz: G[max(0,int(np.floor(a-x0+.3))):max(0,int(np.ceil(b-x0-.3))),j]=1
    return G
def camino(G,L,h,xb,x0,z0,zi,ztop):
    nx,nz=G.shape; TH=np.arange(-90,91,5); F=np.zeros((len(TH),nx,nz),bool)
    for i,t in enumerate(TH):
        a=np.radians(t); R=int(np.hypot(L,h)/2)+2; X,Y=np.meshgrid(np.arange(-R,R+1),np.arange(-R,R+1),indexing='ij'); K=(abs(X*np.cos(a)+Y*np.sin(a))<=L/2)&(abs(-X*np.sin(a)+Y*np.cos(a))<=h/2)
        F[i]=fftconvolve(G.astype(float),K.astype(float),mode='same')<.5
    lab,n=label(F,np.ones((3,3,3))); i0=int(np.nonzero(TH==0)[0][0]); fuera=set(np.unique(lab[:,:,int(ztop-z0+max(L,h))]))-{0}
    j=[lab[i0,int(round(xb-x0)),q] for q in range(nz) if zi[0]<q+z0<zi[1]]; en=set(j)-{0}
    return bool(en),bool(en&fuera)
def mira(n):
    r=lee(n,'b'); d=r['_d']; ty=(d['fuselage'].get('twin') or {}).get('y',0); M={p['id']:p for p in r['pieces']}; e=DIS()[n]; b=e['elec']['batt']; xb=e['eq']['x']; fu=d['fuselage']
    sale=[k for k in M if k.startswith('hatch') and 'edf' not in k]+([k for k in M if k.startswith('canopy')] if fu['canopy'].get('hatch') else [])
    wing=[k for k in M if k.startswith('wing')]; lado=lambda k: not ty or not k.endswith('_L') and not k.startswith('fus_L')
    base=[k for k in M if (k.startswith(('fus_','gear_block','canopy','servo_tray','duct','headrest','rod_guide','intake')) and k not in sale) and lado(k)]
    D={k:Dex(M[k]['mesh']['v'],M[k]['mesh']['i'],1.0) for k in base+wing}; extra=[]
    for s in r['_check']['servos']:
        if s['mount']=='fuselage' and s['pos'] and (not ty or s['pos']['y']>0):
            q=s['frame'];B=q['box']; c=np.array(q['center']); V,Fq=box(-np.array([B['L'],B['W'],B['H']])/2,np.array([B['L'],B['W'],B['H']])/2); V=c+V@np.array([q['u'],q['v'],q['w']]); extra.append(Dex(V,Fq,1.0))
    F=np.array([M[k]['bbox'] for k in base if k.startswith('fus')]); zlo,zhi=F[:,0,2].min(),F[:,1,2].max(); x0=-60; z0=int(zlo)-10; nx=int(F[:,1,0].max())+120; nz=int(zhi-zlo)+2*int(b['len'])+60; res=[]
    for lab_,ks in (('ala quitada',base),('ala puesta',base+wing)):
        for w,h,o in ((b['w'],b['h'],'plana'),(b['h'],b['w'],'de canto')):
            G=ocupa([D[k] for k in ks]+extra,ty,w+.6,x0,z0,nx,nz); 
            res.append((lab_,o,)+camino(G,b['len'],h+.6,xb,x0,z0,(zlo,zhi),zhi))
    ok=any(q[3] for q in res if q[0]=='ala puesta'); print(f"{n}: batería {b['len']}×{b['w']}×{b['h']} a X={xb:.0f}, se quita {sale} →",'BIEN' if ok else 'NO ENTRA con el ala puesta',[(q[0][4:],q[1],'cabe' if q[2] else 'no cabe','entra' if q[3] else 'no entra') for q in res],flush=True)
if __name__=='__main__':
    for n in sys.argv[1:]: mira(n)
