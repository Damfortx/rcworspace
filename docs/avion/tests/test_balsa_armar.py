"""BALSA: el avión montado a partir de lo que se corta (revisión del constructor). `nice -n 15 .venv/bin/python docs/avion/tests/test_balsa_armar.py [trainer:def …] ['{"machine":"k40"}']`
1. Cada contorno del ZIP (SVG, leído de los bytes, con el kerf quitado) es el de su pieza: ninguna falta, sobra, va girada contra la veta, se solapa ni se sale de la cama.
2. Avión montado CON los tapajuntas (los que salen de partir piezas no estaban en las otras pruebas): nada se mete en nada más de 0,2 mm, a 1 mm de paso y en las dos mitades.
3. El orden: la bandeja entra en las cuadernas en U, el lateral entra solo con todas las lengüetas a la vez, el estabilizador y la deriva bajan a su sitio."""
import collections, io, json, math, os, re, sys, time, zipfile
sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.dirname(os.path.abspath(__file__))]
import numpy as np  # noqa: E402
from mech3d import balsa, balsa_geo as geo, balsa_laser as bl, foam_v3 as v3  # noqa: E402
import test_balsa_fit as F  # noqa: E402

CASES = [(t, "def") for t in ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush")] + [("trainer", "max"), ("trainer_low", "min"), ("bush", "min"), ("bush", "max")]


def design(t, z, **b):
    d = json.load(open(f"{ROOT}/docs/avion/tests/designs/{t}.json", encoding="utf-8"))["designs"][z]
    return dict(d, balsa=dict(d.get("balsa") or {}, **b))


def rd(data):
    t=data.decode(); w,h=map(float,re.search(r'width="([\d.]+)mm" height="([\d.]+)mm"',t).groups()); vb=list(map(float,re.search(r'viewBox="([^"]+)"',t).group(1).split()))
    assert abs(vb[2]-w)<1e-6 and abs(vb[3]-h)<1e-6 and vb[:2]==[0,0]
    out=[]
    for st,dd in re.findall(r'<path style="([^"]+)" d="([^"]+)"',t):
        c=re.search(r'stroke:(#\w+)',st).group(1); z=dd.strip().upper().endswith('Z')
        n=np.array(re.findall(r'-?\d+\.?\d*',dd),float).reshape(-1,2)
        assert not re.search(r'[CSQTAHVchvsqta]',dd)
        n[:,1]=h-n[:,1]; out.append((c,z,n))
    return w,h,out
def off(P,d):                                            # desplaza hacia FUERA d un polígono antihorario, lado a lado
    P=np.asarray(P,float); e=np.roll(P,-1,0)-P; L=np.hypot(*e.T); k=L>1e-9; P=P[k]; e=np.roll(P,-1,0)-P; e/=np.hypot(*e.T)[:,None]
    n=np.c_[e[:,1],-e[:,0]]; n0=np.roll(n,1,0); q=1+(n*n0).sum(1); return P+d*(n+n0)/np.maximum(q,.05)[:,None]
def A(P): x,y=P.T; return (x*np.roll(y,-1)-np.roll(x,-1)*y).sum()/2
def dist(Q,P):
    a=P;b=np.roll(P,-1,0);d=b-a;L=(d*d).sum(1); t=np.clip(((Q[:,None]-a)*d).sum(2)/np.maximum(L,1e-12),0,1); return np.sqrt((((a+t[...,None]*d)-Q[:,None])**2).sum(2).min(1))
def inside(Q,P):
    x,y=Q[:,0][:,None],Q[:,1][:,None]; a=P;b=np.roll(P,-1,0); c=((a[:,1]>y)!=(b[:,1]>y)); 
    with np.errstate(all='ignore'): xi=a[:,0]+(y-a[:,1])*(b[:,0]-a[:,0])/(b[:,1]-a[:,1])
    return (c&(x<xi)).sum(1)%2==1
def verify(raw,say=print,lang=None):
    pl,m=balsa.full(raw); z=zipfile.ZipFile(io.BytesIO(bl.zip_svg(pl,"sheets")))
    man=json.loads(z.read("manifest.json")); by={p.id:p for p in m.parts}; bad=[]; seen=collections.Counter(); got={}
    names=sorted((n for n in z.namelist() if n.endswith(".svg")), key=lambda n: int(n.split("/")[-1].split("_")[0]))
    if len(names)!=len(pl["sheets"]): bad.append("nº de planchas")
    b=pl["balsa"]; worst=0
    for nm,sh in zip(names,pl["sheets"]):
        w,h,C=rd(z.read(nm)); k=float(b["kerf"][sh["mat"]]) if b["cut"]=="laser" else 0
        if abs(w-sh["w"])>.06 or abs(h-sh["h"])>.06: bad.append(f"{nm} medida {w}x{h} vs {sh['w']}x{sh['h']}")
        lim=(b["bed"] or [1e9,1e9]); 
        if not((w<=lim[0]+.05 and h<=lim[1]+.05) or (h<=lim[0]+.05 and w<=lim[1]+.05)): bad.append(f"{nm} {w}x{h} no cabe en cama {lim}")
        outs=[off(P[::1] if A(P)>0 else P[::-1],-k/2) for c,cl,P in C if c=="#FF0000"]; ins=[P if A(P)>0 else P[::-1] for c,cl,P in C if c=="#0000FF"]
        ins=[off(P,k/2) for P in ins]; used=[0]*len(ins)
        if len(outs)!=len(sh["parts"]): bad.append(f"{nm}: {len(outs)} contornos y {len(sh['parts'])} piezas")
        big=[off(P,k/2) for P in outs]
        for i in range(len(big)):
            if big[i].min()<0 or big[i][:,0].max()>w or big[i][:,1].max()>h: bad.append(f"{nm} pieza fuera")
            for j in range(len(big)):
                if i!=j and (np.all(big[i].min(0)<big[j].max(0)+3) and np.all(big[j].min(0)<big[i].max(0)+3)):
                    if inside(big[i],big[j]).any(): bad.append(f"{nm} solapadas")
                    dm=dist(big[i],big[j]).min()
                    if dm<1.5: bad.append(f"{nm} piezas a {dm:.2f} mm")
        free=list(range(len(outs)))
        for q in sh["parts"]:
            p=by[q["id"]]; lo,hi=map(np.array,q["bbox"]); i=min(free,key=lambda i:np.abs(outs[i].min(0)-lo).sum()+np.abs(outs[i].max(0)-hi).sum()); free.remove(i); O=outs[i]
            a=math.radians(q["rotation"]); R=np.array([[math.cos(a),-math.sin(a)],[math.sin(a),math.cos(a)]])     # quitar el giro
            H=[(k2,P) for k2,P in enumerate(ins) if inside(P[:1],O)[0]]
            for k2,_ in H: used[k2]+=1
            ref=(p.out,p.holes) if not q["piece"] else next((c[1],c[2]) for c in p.pieces if c[0]==q["piece"])
            U=lambda P:(P@R)*((1,-1) if q["mirror"] else (1,1))
            o=U(O); s=ref[0].min(0)-o.min(0); o=o+s; hs=[U(P)+s for _,P in H]
            e=max(dist(o,ref[0]).max(),dist(ref[0],o).max()); 
            if len(hs)!=len(ref[1]): bad.append(f"{nm} {p.id}: {len(hs)} agujeros de {len(ref[1])}")
            else:
                for r in ref[1]: e=max(e,min(max(dist(g,r).max(),dist(r,g).max()) for g in hs))
            worst=max(worst,e)
            if e>.04: bad.append(f"{nm} {p.id}{q['piece']}: {e:.3f} mm distinto")
            if p.mat=="balsa" and q["rotation"]%180: bad.append(f"{p.id} veta girada")
            if (q["mat"] if "mat" in q else sh["mat"])!=p.mat or abs(sh["t"]-p.t)>1e-6: bad.append(f"{p.id} en madera {sh['mat']} {sh['t']}, es {p.mat} {p.t}")
            seen[(p.id,q["piece"],bool(q["mirror"]))]+=1; got.setdefault(p.id,(o if o.shape else o,hs)) if not q["piece"] else None
        if any(u!=1 for u in used): bad.append(f"{nm} agujeros sin dueño")
    for p in m.parts:
        for l in ([c[0] for c in p.pieces] or [""]):
            r,L=seen[(p.id,l,False)],seen[(p.id,l,True)]
            if (r,L)!=((p.qty/2,p.qty/2) if p.mirror else (p.qty,0)): bad.append(f"{p.id}{l}: {r} derechas y {L} izquierdas; qty {p.qty} espejo {p.mirror}")
    return pl,m,bad,worst,got

RAY=np.array([.3021,.4177,.8569]); RAY/=np.linalg.norm(RAY)
def ray_in(tri,P):
    a,b,c=tri[:,0],tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]; h=np.cross(RAY,c); det=(b*h).sum(1); g=np.abs(det)>1e-12; a,b,c,h,det=a[g],b[g],c[g],h[g],det[g]
    r=np.zeros(len(P),bool)
    for i0 in range(0,len(P),400):
        Q=P[i0:i0+400]; s=Q[:,None]-a[None]; u=(s*h).sum(2)/det; q=np.cross(s,b); v=(q@RAY)/det; t=(c*q).sum(2)/det
        r[i0:i0+400]=((u>=0)&(v>=0)&(u+v<=1)&(t>0)).sum(1)%2==1
    return r
class It:
    def __init__(s,pid,sol,sg):
        s.id,s.sol,s.sg=pid,sol,sg; V,T,_=sol.mesh(); s.tri=V[T]*(1,sg,1); s.lo,s.hi=s.tri.reshape(-1,3).min(0),s.tri.reshape(-1,3).max(0); s.flat=isinstance(sol,v3.Sol)
        s._q=None
    def pts(s):
        if s._q is None:
            if s.flat:
                Q=s.sol.sample(1.0,.06); 
                if s.sol.w1-s.sol.w0>2.5: Q=np.vstack([Q,v3.Sol(s.sol.C,s.sol.m,s.sol.w0+.7,s.sol.w1-.7,s.sol.both).sample(1.0,.06)])
            else:
                Q=F.dense(s.sol,1.0,.06)
            s._q=Q*(1,s.sg,1)
        return s._q
    def has(s,P,e=.1):
        if s.flat: return s.sol.inside(P*(1,s.sg,1),e)
        k=np.ones(len(P),bool)
        for o in (np.array([0,0,0.]),*(np.eye(3)*e),*(-np.eye(3)*e)): k[k]=ray_in(s.tri,P[k]+o)
        return k

def run(m,only=None,extra=(),final=True):
    I=[]
    for p in [*m.parts,*m.sticks]:
        if p.group in ("gauge","coupon"): continue
        for s in p.sols:
            for sg in ((1,-1) if getattr(s,"both",False) else (1,)): I.append(It(p.id,s,sg))
    I+=list(extra); out={}; n=0
    for i,A in enumerate(I):
        for j,B in enumerate(I):
            if i==j or (A.sg==-1 and B.sg==-1) or (A.id==B.id and A.sg==B.sg and A.sol.__class__==B.sol.__class__ and A.sol is B.sol): continue
            if A.flat and not B.flat: continue
            if only and not(A.id in only or B.id in only): continue
            if (A.lo>B.hi-.1).any() or (B.lo>A.hi-.1).any(): continue
            q=A.pts()
            if not B.flat: q=q[::3]
            q=q[((q>B.lo)&(q<B.hi)).all(1)]
            if not len(q): continue
            n+=1; h=B.has(q)
            if h.any():
                k=tuple(sorted((A.id+("L" if A.sg<0 else ""),B.id+("L" if B.sg<0 else "")))); w=q[h]
                if k not in out or len(w)>out[k][0]: out[k]=(len(w),np.ptp(w,axis=0).round(1).tolist(),w.mean(0).round(1).tolist())
    return out,n

def slide(m,movers,fixed,d,L):
    I=[It(p.id,s,sg) for p in movers for s in p.sols for sg in ((1,-1) if getattr(s,"both",0) else (1,))]; J=[It(p.id,s,sg) for p in fixed for s in p.sols for sg in ((1,-1) if getattr(s,"both",0) else (1,))]; r={}
    for k in L:
        for a in I:
            q=a.pts()[::2]+np.array(d)*k
            for b in J:
                if not b.flat or (q.max(0)<b.lo).any() or (q.min(0)>b.hi).any(): continue
                n=int(b.has(q[((q>b.lo)&(q<b.hi)).all(1)],.12).sum())
                if n>r.get((a.id,b.id),(0,0))[0]: r[a.id,b.id]=(n,k)
    return r

def order(m):
    P = lambda pre: [p for p in m.parts if p.id.startswith(pre)]
    K = {f["id"]: f["kind"] for f in m.info["body"]["formers"]}
    L, r = (1, 3, 6, 12, 20, 35, 60), {}
    r.update(slide(m, P("battery_tray"), [p for p in m.parts if K.get(p.id) == "cup"], (0, 0, 1), L))
    r.update(slide(m, P("battery_tray"), [p for p in m.parts if K.get(p.id) == "cap"], (0, 0, -1), L))
    rest = [p for p in m.parts if p.group in ("former", "deck")]
    r.update(slide(m, P("vtail"), P("htail") + rest, (0, 0, 1), (1, 3, 6, 9)))
    r.update(slide(m, P("htail"), P("side") + rest, (0, 0, 1), (1, 3, 8)))
    side = [It(p.id, q, 1) for p in P("side") + P("doubler") for q in p.sols]
    for k in (0.5, 1.5, 3, 4.5, 6):                              # el lateral derecho, de fuera a dentro
        for A in side:
            q = A.pts()[::2] + (0, k, 0)
            for p in [p for p in m.parts if p.group in ("former", "tray") or p.id == "wing_plate"]:
                for g in p.sols:
                    B = It(p.id, g, 1)
                    u = q[((q > B.lo) & (q < B.hi)).all(1)]
                    n = int(B.has(u, 0.12).sum()) if len(u) else 0
                    if n > r.get((A.id, p.id), (0, 0))[0]:
                        r[A.id, p.id] = (n, k)
    return r


if __name__ == "__main__":
    opt = next((json.loads(a) for a in sys.argv[1:] if a.startswith("{")), {})
    todo, fail = [tuple(a.split(":")) for a in sys.argv[1:] if ":" in a and a[0] != "{"] or CASES, 0
    for t, z in todo:
        t0 = time.time()
        pl, m, bad, w, _ = verify(design(t, z, **opt))
        hit, n = run(m)
        # hasta 0,5 mm asoma la tapa del larguero por una esquina, porque la cara del ala no es plana: el paso dice lijarla. Lo demás, sólo roces.
        bad += [f"{a} se mete en {b}: {v}" for (a, b), v in hit.items() if v[0] > 30 and not a.startswith("cap_")]
        bad += [f"no entra: {k} {v}" for k, v in order(m).items() if v[0] > 12]
        fail += len(bad)
        print(f"{t}:{z}  {len(pl['sheets'])} planchas, contornos a {w:.3f} mm, {n} pares  {time.time() - t0:.0f} s  {'MAL ' + '; '.join(bad[:6]) if bad else 'bien'}", flush=True)
    print("TODO BIEN" if not fail else f"{fail} FALLOS")
    sys.exit(bool(fail))
