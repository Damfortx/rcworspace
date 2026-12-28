"""Foamboard: piezas en 3D que se pisan, mandos que chocan, tubos y varillas, batería por la tapa y planchas (nada se pisa ni se sale)."""
import sys,os,json,gzip,math,numpy as np
from PIL import Image,ImageDraw
from dex import *; import bateria as BT
from base import DIS, lee
def mira(n):
    P=lee(n,'f'); d=P['_raw']; out=[]; bad=lambda *a: out.append(' '.join(str(x) for x in a)); M={m['id']:m for m in P['model3d'] if m['mesh']['v']}; X={}; REF=set()
    for k,m in M.items():
        X[k]=D=Dex(m['mesh']['v'],m['mesh']['i'])
        if D.odd>max(4,.01*D.rays): bad(k,'malla abierta: rayos impares',D.odd,'de',D.rays)
    ids=list(X); q0={}
    for i,a in enumerate(ids):
        for b in ids[i+1:]:
            if M[a]['part']==M[b]['part'] : continue
            v,w,q=over(X[a],X[b],.3); q0[a,b]=q0[b,a]=v
            if v>60 and w>.8 and 'prop' not in M[a]['group']+M[b]['group'] and not any(q in a+b for q in ('_rods_','web','wing_tube','wire','wing_tip','key_','wing_low','horn_wing')): bad(a,'×',b,f'{v:.0f} mm³ ({w:.1f}) en',q)
    for c in P['_check']['controls']:
        kd,cid,sd=c['id'].split('.'); mv=[k for k in ids if k.startswith('horn_'+kd+'_'+cid) and k.endswith('_'+sd)]
        for k in ids:
            if not k.endswith('ctrl') : continue
            if kd[:4] in('wing',) and k.startswith(kd) and f'_{sd}_ctrl' in k: 
                V=X[k].V; ya,yb=sorted(abs(c['hinge'][s][1]) for s in 'ab'); m=abs(V[:,1]); 
                if m.min()>ya-12 and m.max()<yb+12: mv.append(k)
            if kd=='htail' and k.startswith('htail') and sd!='R' : mv.append(k)
            if kd=='vtail' and k.startswith('vtail') and (f'_{sd}_ctrl' in k or sd=='C'): mv.append(k)
        for g in c['range']:
            for k in mv:
                D=Dex(rot(X[k].V,c['hinge']['a'],c['hinge']['e'],g),X[k].F)
                for o in ids:
                    if o in mv or (kd=='htail' and o.startswith('horn_htail')): continue
                    v,w,p=over(D,X[o],.3)
                    if v>30 and w>.8 and v>q0.get((k,o),0)+25 and not (o.split('_ctrl')[0]==k.split('_ctrl')[0] or M[o]['part']==M[k]['part']): bad(f'mando {k} a {g:+.0f}° toca {o}: {v:.0f} mm³ ({w:.1f}) en',p)
    for l in P['_check']['links']:
        G=l.get('geo'); c=next(x for x in P['_check']['controls'] if x['id']==l['control'])
        if not G: bad('varilla',l['id'],'sin geometría',l.get('why')); continue
        pt=lambda K,t: np.array(K['c'])+K['r']*(math.cos(t)*np.array(K['u'])+math.sin(t)*np.array(K['v'])); T=np.radians(np.linspace(-80,80,1601)); A=np.array([pt(G['arm'],t) for t in T])
        for g in (c['range'][0],0,c['range'][1]):
            h=pt(G['horn'],math.radians(g)); L=np.linalg.norm(A-h,axis=1)-G['len']; z=np.nonzero(np.sign(L[1:])!=np.sign(L[:-1]))[0]
            if not len(z): bad('varilla',l['id'],f'no llega a {g:+.0f}'); continue
            a=A[z[np.argmin(abs(T[z]))]]; u=(h-a)/np.linalg.norm(h-a); D=Dex(*cyl(a+u*5,h-u*5,l['rod']['d']/2))
            for k in ids:
                if M[k]['group'] in('ctrl','prop') or k.startswith('horn_'): continue
                v,w,p=over(D,X[k],.3)
                if v>12:
                    pt_=next((q for q in P['parts'] if q['id']==M[k]['part']),{'paths':[]}); 
                    if any('varilla' in str(q.get('name','')) for q in pt_['paths']): REF.add((l['id'],k)); continue
                    bad(f"varilla {l['id']} a {g:+.0f}° atraviesa {k}: {v:.0f} mm³ en",p)
    # planchas: cada pieza en su sitio, a 0,5 mm; ninguna pisa a otra; cuántas hay de cada una
    from collections import Counter
    C=Counter(); k2=2
    for s in P['sheets']:
        W,Hh=int(s['w']*k2),int(s['h']*k2); acc=np.zeros((Hh,W),np.uint8)
        for p in s['parts']:
            C[p['id']]+=1; im=Image.new('L',(W,Hh)); dr=ImageDraw.Draw(im); cuts=[q['pts'] for q in p['paths'] if q['type']=='cut' and len(q['pts'])>2]
            if not cuts: continue
            A=[abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(c,c[1:]+c[:1])))/2 for c in cuts]; c=cuts[int(np.argmax(A))]; E=np.array(c)
            if E.min()<-.01 or E[:,0].max()>s['w']+.01 or E[:,1].max()>s['h']+.01: bad('plancha',s['index'],p['id'],'se sale',E.min(0),E.max(0))
            dr.polygon([(x*k2,y*k2) for x,y in c],fill=1); m=np.asarray(im); ov=int((acc&m).sum())
            if ov>300: bad('plancha',s['index'],p['id'],f'pisa a otra: {ov/4:.0f} mm²')
            acc|=m
    for p in P['parts']:
        if p.get('foam',True) and C[p['id']]!=p['qty']: bad('piezas en planchas de',p['id'],C[p['id']],'y hacen falta',p['qty'])
    # batería
    ty=(d['fuselage'].get('twin') or {}).get('y',0); b=DIS()[n]['elec']['batt']; B=P['summary']['balance'] or {}; xb=B.get('battery_x') if isinstance(B,dict) else None; tap=[k for k in ids if M[k]['group']=='hatch' or 'quitable' in M[k]['name']]; ob=[Dex(X[k].V,X[k].F,1.0) for k in ids if k not in tap and M[k]['group'] not in('prop','motor','ctrl')]
    for s in P['_check']['servos']:
        if s['mount']=='fuselage' and s['pos'] and (not ty or s['pos']['y']>0): q=s['frame'];K=q['box'];V,Fq=box(-np.array([K['L'],K['W'],K['H']])/2,np.array([K['L'],K['W'],K['H']])/2); ob.append(Dex(np.array(q['center'])+V@np.array([q['u'],q['v'],q['w']]),Fq,1.0))
    res=[]
    if xb:
        F=np.vstack([X[k].V for k in ids if M[k]['group']=='fuselage']); zl,zh=F[:,2].min(),F[:,2].max(); x0=-60; z0=int(zl)-10; nx=int(F[:,0].max())+120; nz=int(zh-zl)+2*int(b['len'])+60
        for w,h,o in ((b['w'],b['h'],'plana'),(b['h'],b['w'],'de canto')): res.append((o,)+BT.camino(BT.ocupa(ob,ty,w+.6,x0,z0,nx,nz),b['len'],h+.6,xb,x0,z0,(zl,zh),zh))
        if not any(q[2] for q in res): bad('BATERÍA',b['len'],b['w'],b['h'],'en X',xb,'no entra',res,tap)
    S=P['summary']; print(n,'ranuras con marca «recorta aquí el borde»:',sorted(REF)) if REF else 0; print(f"=== {n}: {len(P['parts'])} piezas, {S['sheets']} planchas, {S['mass_total_g']:.0f} g; batería X={xb}, {str(B.get('text'))[:160]}"); [print('   -',x) for x in out[:60]]; sys.stdout.flush()
if __name__=='__main__':
    for n in sys.argv[1:]: mira(n)
