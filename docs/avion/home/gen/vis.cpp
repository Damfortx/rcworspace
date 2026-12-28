// triángulos visibles desde fuera: z-buffer desde N direcciones, armado y separado. stdin: nT, luego 9 float + 1 int32 (pieza) por triángulo; stdout: nT bytes
#include <cstdio>
#include <vector>
#include <cmath>
#include <array>
using namespace std; typedef array<float,3> V;
int main(){ int n; if(fread(&n,4,1,stdin)!=1) return 1; vector<float> P(n*9); vector<int> pc(n); fread(P.data(),4,n*9,stdin); fread(pc.data(),4,n,stdin);
 int np=0; for(int p:pc) np=max(np,p+1); vector<char> vis(n,0); vector<float> seen(n,0),all(n,0); V lo={1e9,1e9,1e9},hi={-1e9,-1e9,-1e9}; vector<V> pl(np,lo),ph(np,hi);
 for(int t=0;t<n;t++)for(int k=0;k<9;k++){float x=P[t*9+k];int a=k%3;lo[a]=min(lo[a],x);hi[a]=max(hi[a],x);pl[pc[t]][a]=min(pl[pc[t]][a],x);ph[pc[t]][a]=max(ph[pc[t]][a],x);}
 float R=0; for(int a=0;a<3;a++) R+=(hi[a]-lo[a])*(hi[a]-lo[a]); R=sqrt(R)/2; const int S=1400; vector<float> Z(S*S); vector<int> I(S*S);
 for(int ex=0;ex<1;ex++){ float K=ex?.55f:0; float RR=R*(1+K); for(int d=0;d<90;d++){ float z=1-2*(d+.5f)/90,r=sqrt(1-z*z),a=d*2.399963f; V D={r*cosf(a),r*sinf(a),z},U=fabs(z)>.9?V{1,0,0}:V{0,0,1},X={U[1]*D[2]-U[2]*D[1],U[2]*D[0]-U[0]*D[2],U[0]*D[1]-U[1]*D[0]}; float l=sqrt(X[0]*X[0]+X[1]*X[1]+X[2]*X[2]); for(auto&q:X)q/=l; V Y={D[1]*X[2]-D[2]*X[1],D[2]*X[0]-D[0]*X[2],D[0]*X[1]-D[1]*X[0]};
  fill(Z.begin(),Z.end(),-1e9f); fill(I.begin(),I.end(),-1);
  for(int t=0;t<n;t++){ float x[3],y[3],w[3]; for(int k=0;k<3;k++){ float q[3]; for(int a=0;a<3;a++){ float c=(lo[a]+hi[a])/2,m=(pl[pc[t]][a]+ph[pc[t]][a])/2; q[a]=P[t*9+k*3+a]-c+K*(m-c);} x[k]=(q[0]*X[0]+q[1]*X[1]+q[2]*X[2])/RR*S/2+S/2; y[k]=(q[0]*Y[0]+q[1]*Y[1]+q[2]*Y[2])/RR*S/2+S/2; w[k]=q[0]*D[0]+q[1]*D[1]+q[2]*D[2]; }
   float A=(x[1]-x[0])*(y[2]-y[0])-(x[2]-x[0])*(y[1]-y[0]); if(fabs(A)<1e-4)continue; int x0=max(0,(int)floor(min(x[0],min(x[1],x[2])))),x1=min(S-1,(int)ceil(max(x[0],max(x[1],x[2])))),y0=max(0,(int)floor(min(y[0],min(y[1],y[2])))),y1=min(S-1,(int)ceil(max(y[0],max(y[1],y[2]))));
   for(int j=y0;j<=y1;j++)for(int i=x0;i<=x1;i++){ float px=i+.5f,py=j+.5f; float b=((px-x[0])*(y[2]-y[0])-(x[2]-x[0])*(py-y[0]))/A,c=((x[1]-x[0])*(py-y[0])-(px-x[0])*(y[1]-y[0]))/A; if(b<-.001f||c<-.001f||b+c>1.001f)continue; float q=w[0]+b*(w[1]-w[0])+c*(w[2]-w[0]); all[t]+=1; if(q>Z[j*S+i]+.02f){Z[j*S+i]=q;I[j*S+i]=t;} } }
  for(int q:I) if(q>=0) seen[q]+=1; } } for(int t=0;t<n;t++) vis[t]=seen[t]>.13f*all[t]&&seen[t]>0;
 fwrite(vis.data(),1,n,stdout); }
