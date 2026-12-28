"""Peso y CG con las piezas de verdad + equipo en su sitio; suelo, hélices y vuelco."""
import sys,os,json,gzip,math,numpy as np
from base import DIS, lee
Z=DIS()
IMP={'wing','htail','vtail','fuselage','canopy','hatch','cowl','wheel','gear','nacelle','duct','strut','pieza','aileron','elevator','rudder'}
for n in sys.argv[1:]:
    r=lee(n,'b'); d=r['_d']; e=Z[n]; e={'eq':{**e['eq'],'parts':e['elec']['parts']},'E':{'nb':e['elec']['nb']},'batt':e['elec']['batt'],'props':e['elec']['props']}; P=r['pieces']; ty=(d['fuselage'].get('twin') or {}).get('y',0); st=r['stats']
    imp=sum(p['mass_g'] for p in P); mx=sum(p['mass_g']*p['centroid'][0] for p in P); mz=sum(p['mass_g']*p['centroid'][2] for p in P); est=sum(a for a,b,k in e['eq']['parts'] if k in IMP)
    eq=[(a,b) for a,b,k in e['eq']['parts'] if k not in IMP]; nb=e['E'].get('nb',1); eq.append((nb*e['batt']['g'],e['eq']['x'])); M=imp+sum(a for a,_ in eq); X=(mx+sum(a*b for a,b in eq))/M; zc=mz/imp
    V={p['id']:np.array(p['mesh']['v']).reshape(-1,3) for p in P}; W={k:v for k,v in V.items() if k.startswith('wheel')}; out=[]
    if W:
        g=min(v[:,2].min() for v in W.values()); sk=[v for k,v in V.items() if 'skid' in k]; ma=[v for k,v in W.items() if abs(v[:,2].min()-g)<8]
        cx={k:round((v[:,0].min()+v[:,0].max())/2) for k,v in W.items()}
        tail=len(cx) and max(cx.values())<X
        if tail:
            wx=max(cx.values()); a=math.degrees(math.atan((X-wx)/(zc-g))); out.append(f'dos ruedas delante a X={wx}: vuelco de morro {a:.0f}°')
            low=min(((v[:,2]-g)/np.maximum(v[:,0]-wx,1)).min() for k,v in V.items() if v[:,0].max()>wx+.35*(max(q[:,0].max() for q in V.values())-wx)); out.append(f'ángulo en tierra {math.degrees(math.atan(low)):.0f}°')
        else:
            ma=max(cx.values()); no=min(cx.values()); out.append(f'triciclo: principal X={ma} ({ma-X:.0f} detrás), carga en el morro {100*(ma-X)/(ma-no):.0f} %'); 
            low=min(((v[:,2]-g)/np.maximum(v[:,0]-ma,1)).min() for k,v in V.items() if v[:,0].max()>ma+20 and not k.startswith('wheel')); out.append(f'cola al rotar {math.degrees(math.atan(low)):.0f}°')
        for q in e['props']:
            if q.get('kind')=='prop': c=(q['z']-q['d']/2)-g; out.append(f"hélice Y={q['y']:.0f} a {c:.0f} del suelo") if q is e['props'][0] else 0
        ys=[abs((v[:,1].min()+v[:,1].max())/2) for v in W.values()]; out.append(f'vía {2*max(ys):.0f} mm, altura CG {zc-g:.0f}')
    pr=[q for q in e['props'] if q.get('kind')=='prop']
    if ty: out.append(f"puntas de hélice separadas {2*ty-pr[0]['d']:.0f}")
    for q in pr:
        for k,v in V.items():
            m=(abs(v[:,0]-q['x'])<9)&(np.hypot(v[:,1]-q['y'],v[:,2]-q['z'])<q['d']/2+3)
            if m.any() and not k.startswith(('cowl','nacelle')): out.append(f"HÉLICE toca {k}")
    print(f"{n}: impreso {imp:.0f} (la página estimaba {est:.0f}) + equipo = {M:.0f} g, objetivo {d['mass']['target_g']:.0f} · CG real {X:.0f}, pedido {st['cg_x']:.0f} [{st['cg_min']:.0f}–{st['cg_max']:.0f}]{'' if st['cg_min']<=X<=st['cg_max'] else ' FUERA'}, plomo {e['eq']['ballast']:.0f} ·",'; '.join(out))
