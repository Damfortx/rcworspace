"""Rayos a lo largo de X sobre una rejilla YZ: cada pieza = intervalos de material por rayo. Propio, sin usar nada del proyecto."""
import numpy as np
P=0.5; O=(0.137,0.211)
class Dex:
    def __init__(s,V,F,p=P):
        V=np.asarray(V,float).reshape(-1,3); F=np.asarray(F,int).reshape(-1,3); s.V,s.F=V,F; s.lo,s.hi=V.min(0),V.max(0); s.p=p
        A,B,C=V[F[:,0]],V[F[:,1]],V[F[:,2]]
        d=(B[:,1]-A[:,1])*(C[:,2]-A[:,2])-(B[:,2]-A[:,2])*(C[:,1]-A[:,1]); k=np.abs(d)>1e-12; A,B,C,d=A[k],B[k],C[k],d[k]
        ax=lambda i,f: f((np.stack([A[:,i],B[:,i],C[:,i]]))/p,axis=0)
        y0=np.ceil(ax(1,np.min)-O[0]).astype(int);y1=np.floor(ax(1,np.max)-O[0]).astype(int);z0=np.ceil(ax(2,np.min)-O[1]).astype(int);z1=np.floor(ax(2,np.max)-O[1]).astype(int)
        ny,nz=np.maximum(y1-y0+1,0),np.maximum(z1-z0+1,0); n=ny*nz; K=[];X=[];S=[]
        idx=np.nonzero(n)[0]; cs=np.cumsum(n[idx]); 
        for part in np.split(idx,np.searchsorted(cs,np.arange(3e6,cs[-1] if len(cs) else 0,3e6))):
            if not len(part): continue
            m=n[part]; t=np.repeat(part,m); q=np.arange(m.sum())-np.repeat(np.cumsum(m)-m,m); iy=y0[t]+q//nz[t]; iz=z0[t]+q%nz[t]; y=(iy+O[0])*p; z=(iz+O[1])*p
            wb=((y-A[t,1])*(C[t,2]-A[t,2])-(z-A[t,2])*(C[t,1]-A[t,1]))/d[t]; wc=((B[t,1]-A[t,1])*(z-A[t,2])-(B[t,2]-A[t,2])*(y-A[t,1]))/d[t]
            g=(wb>=0)&(wc>=0)&(wb+wc<=1); x=A[t,0]+wb*(B[t,0]-A[t,0])+wc*(C[t,0]-A[t,0]); K.append((iy[g].astype(np.int64)<<32)+(iz[g]+(1<<20)));X.append(x[g]);S.append(np.sign(d[t][g]))
        K=np.concatenate(K) if K else np.zeros(0,np.int64);X=np.concatenate(X) if X else np.zeros(0);S=np.concatenate(S) if S else np.zeros(0); o=np.lexsort((S,X,K)); K,X,S=K[o],X[o],S[o]
        u,i,c=np.unique(K,return_index=True,return_counts=True); s.odd=int((c%2).sum()); good=(c%2==0); g=np.repeat(good,c); K,X=K[g],X[g]; s.k,s.a,s.b=K[::2],X[::2],X[1::2]; s.rays=len(u)
    def vol(s): return float((s.b-s.a).sum()*s.p**2)
def over(A,B,tol=0.0):
    """(volumen que se pisa, profundidad máxima en X, punto) ; tol = se quitan solapes más cortos."""
    if (np.minimum(A.hi,B.hi)-np.maximum(A.lo,B.lo)<=0).any(): return 0.,0.,None
    lo=np.maximum(A.lo,B.lo);hi=np.minimum(A.hi,B.hi)
    def cut(D):
        y=((D.k>>32)+O[0])*D.p; z=((D.k&0xffffffff)-(1<<20)+O[1])*D.p; m=(D.b>=lo[0])&(D.a<=hi[0])&(y>=lo[1]-1)&(y<=hi[1]+1)&(z>=lo[2]-1)&(z<=hi[2]+1); return D.k[m],D.a[m],D.b[m]
    ka,aa,ab=cut(A);kb,ba,bb=cut(B)
    if not len(ka) or not len(kb): return 0.,0.,None
    L=np.searchsorted(kb,ka,'left');R=np.searchsorted(kb,ka,'right');n=R-L; i=np.repeat(np.arange(len(ka)),n); 
    if not len(i): return 0.,0.,None
    j=np.arange(n.sum())-np.repeat(np.cumsum(n)-n,n)+L[i]; x0=np.maximum(aa[i],ba[j]); w=np.minimum(ab[i],bb[j])-x0; m=w>tol
    if not m.any(): return 0.,0.,None
    q=np.argmax(np.where(m,w,0)); k=ka[i[q]]; return float(w[m].sum()*A.p**2),float(w[q]),(round(float(x0[q]+w[q]/2),1),round(float(((k>>32)+O[0])*A.p),1),round(float(((k&0xffffffff)-(1<<20)+O[1])*A.p),1))
def rot(V,a,e,deg):
    V=np.asarray(V,float).reshape(-1,3); a=np.asarray(a,float);e=np.asarray(e,float)/np.linalg.norm(e);t=np.radians(deg);W=V-a; return a+W*np.cos(t)+np.cross(e,W)*np.sin(t)+np.outer(W@e,e)*(1-np.cos(t))
def cyl(p0,p1,r,n=20):
    p0,p1=np.asarray(p0,float),np.asarray(p1,float); u=(p1-p0)/np.linalg.norm(p1-p0); a=np.cross(u,[0,0,1.] if abs(u[2])<.9 else [1.,0,0]); a/=np.linalg.norm(a); b=np.cross(u,a); t=np.arange(n)*2*np.pi/n+.05
    R=np.outer(np.cos(t),a)+np.outer(np.sin(t),b); V=np.vstack([p0+r*R,p1+r*R,p0,p1]); F=[]
    for i in range(n):
        j=(i+1)%n; F+=[(i,j,n+j),(i,n+j,n+i),(2*n,j,i),(2*n+1,n+i,n+j)]
    return V,np.array(F)
def box(lo,hi):
    lo,hi=np.asarray(lo,float),np.asarray(hi,float); V=np.array([[ (lo,hi)[i][0],(lo,hi)[j][1],(lo,hi)[k][2]] for i in (0,1) for j in (0,1) for k in (0,1)]); F=np.array([(0,1,3),(0,3,2),(4,6,7),(4,7,5),(0,4,5),(0,5,1),(2,3,7),(2,7,6),(0,2,6),(0,6,4),(1,5,7),(1,7,3)]); return V,F
def hueco(V,F):
    """aristas sin pareja tras soldar a 0,001."""
    V=np.asarray(V,float).reshape(-1,3); F=np.asarray(F,int).reshape(-1,3); u,i=np.unique(np.round(V,3),axis=0,return_inverse=True); F=i.ravel()[F]; F=F[(F[:,0]!=F[:,1])&(F[:,1]!=F[:,2])&(F[:,0]!=F[:,2])]; e=np.vstack([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]).astype(np.int64); n=len(u); a=np.sort(e[:,0]*n+e[:,1]); b=np.sort(e[:,1]*n+e[:,0]); return int((a!=b).sum())
if __name__=='__main__':
    V,F=box((0,0,0),(10,20,30)); D=Dex(V,F); print(D.vol(),D.odd,hueco(V,F)); C=Dex(*cyl((-5,10,15),(20,10,15),4)); print(C.vol(),np.pi*16*25,over(D,C),np.pi*160)
