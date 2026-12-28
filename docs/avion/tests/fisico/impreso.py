"""impreso.py nombre… : cierran, caben, no se pisan; mandos y varillas de tope a tope; tubos y alambres. Los alambres del tren se dibujan con esquinas vivas: rozan su bloque en todos los aviones."""
import sys,os,json,gzip,math,numpy as np
from dex import *
from base import lee
def mira(n):
    r=lee(n,'b'); d,c=r['_d'],r['_check']; out=[]; bad=lambda *a: out.append(' '.join(str(x) for x in a)); ty=(d['fuselage'].get('twin') or {}).get('y',0)
    M={p['id']:p for p in r['pieces']}; X={}; vt=0; mt=0; mom=np.zeros(3)
    for k,p in M.items():
        V,F=np.array(p['mesh']['v'],float).reshape(-1,3),np.array(p['mesh']['i'],int).reshape(-1,3); X[k]=D=Dex(V,F); h=hueco(V,F); v=D.vol(); vt+=v; mt+=p['mass_g']; mom+=p['mass_g']*np.array(p['centroid'])
        if h: bad(k,'malla abierta',h)
        if D.odd>max(2,.0005*D.rays): bad(k,'rayos impares',D.odd,'de',D.rays)
        if abs(v-p['volume'])>max(60,.03*p['volume']): bad(k,'volumen',round(v),'dice',p['volume'])
        m=np.array(p['print_matrix']).reshape(4,4); Q=V@m[:3,:3]+m[3,:3]; s=np.ptp(Q,axis=0); bed=d['print']['bed']
        if (s[:2]>np.array(bed[:2])+.05).any() or s[2]>bed[2]+.05: bad(k,'NO CABE',s.round(1))
        if abs(np.linalg.det(m[:3,:3])-1)>1e-3: bad(k,'matriz de impresión no es un giro')
    ids=list(X); quieto={}
    for i,a in enumerate(ids):
        for b in ids[i+1:]:
            v,w,q=over(X[a],X[b],.03); quieto[a,b]=v
            if v>1.5 and w>.15: bad(a,'×',b,f'se pisan {v:.1f} mm³ ({w:.2f} de fondo) en',q)
    # tubos, motores, alambres, contra plástico
    for j,e in enumerate(r['extras']):
        if not e.get('mesh') or not e['mesh']['v'] : continue
        D=Dex(e['mesh']['v'],e['mesh']['i'])
        for k in ids:
            v,w,q=over(D,X[k],.05)
            if v>3 and w>.2: bad(e['kind'],e['name'][:40],'×',k,f'{v:.0f} mm³ ({w:.1f}) en',q)
    # mandos: giro entero de cada lado
    con=c['controls']; horn={}
    for l in c['links']: horn.setdefault(l['control'],[]).append('horn_'+l['control'].replace('.','_'))
    mov={}
    for q in con: mov[q['id']]=[k for k in q['pieces']+horn.get(q['id'],[]) if k in X]
    for q in con:
        R=q['range']; 
        for g in sorted({R[0],R[1],R[0]/2,R[1]/2}):
            for k in mov[q['id']]:
                D=Dex(rot(X[k].V,q['hinge']['a'],q['hinge']['e'],g),X[k].F)
                for o in ids:
                    if o in mov[q['id']] : continue
                    v,w,p=over(D,X[o],.05)
                    if v>4 and w>.3 and v>quieto.get((k,o),quieto.get((o,k),0))+3: bad(f'mando {k} a {g:+.0f}° toca {o}: {v:.0f} mm³ ({w:.1f}) en',p)
    # dos mandos distintos a la vez (timón contra elevador)
    alt=[q for q in con if q['type'] in('elevator','rudder')]
    for i,q in enumerate(alt):
        for o in alt[i+1:]:
            if q['type']==o['type']: continue
            for g in q['range']:
                for f in o['range']:
                    for a in mov[q['id']]:
                        for b in mov[o['id']]:
                            v,w,p=over(Dex(rot(X[a].V,q['hinge']['a'],q['hinge']['e'],g),X[a].F),Dex(rot(X[b].V,o['hinge']['a'],o['hinge']['e'],f),X[b].F),.05)
                            if v>2: bad(f'mandos cruzados {a} {g:+.0f}° × {b} {f:+.0f}°: {v:.0f} mm³',p)
    # varillas: rectas del brazo al cuerno, en reposo y en los topes, contra las piezas
    for l in c['links']:
        G=l.get('geo'); q=next(x for x in con if x['id']==l['control']); 
        if not G: bad('varilla',l['id'],'sin geometría'); continue
        pt=lambda K,t: np.array(K['c'])+K['r']*(math.cos(t)*np.array(K['u'])+math.sin(t)*np.array(K['v']))
        rd=l['rod']['d']/2
        for g in (q['range'][0],0,q['range'][1]):
            de=math.radians(g); Hh=pt(G['horn'],de) ; T=np.radians(np.linspace(-80,80,3201)); A=np.array([pt(G['arm'],t) for t in T]); L=np.linalg.norm(A-Hh,axis=1)-G['len']; z=np.nonzero(np.sign(L[1:])!=np.sign(L[:-1]))[0]
            if not len(z): bad('varilla',l['id'],f'no llega a {g:+.0f}°'); continue
            t=z[np.argmin(abs(T[z]))]; A0=A[t]; u=(Hh-A0)/np.linalg.norm(Hh-A0); D=Dex(*cyl(A0+u*4,Hh-u*4,rd))
            for k in ids:
                if k in mov[q['id']]: continue
                v,w,p=over(D,X[k],.1)
                if v>3: bad(f"varilla {l['id']} a {g:+.0f}° roza {k}: {v:.0f} mm³ en",p)
    # simetría de los dos cuerpos
    mL=sum(p['mass_g']*p['centroid'][1] for p in M.values()); 
    print(f"=== {n}: {len(M)} piezas, impreso {mt:.0f} g, momento lateral {mL:.0f} g·mm, material {vt/1000:.0f} cm³"); [print('   -',x) for x in out]; sys.stdout.flush(); return r,X
if __name__=='__main__':
    for n in sys.argv[1:]: mira(n)
