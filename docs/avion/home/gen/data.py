import json,re,os
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..', 'app/static/plane/data/'))
en=json.load(open(R+'i18n/en.json'))
def tr(s):
    if s in en and isinstance(en[s],str): return en[s]
    for v in en.values():
        if isinstance(v,dict) and s in v: return v[s]
    return s
ids=[t['id'] for t in (lambda d:d if isinstance(d,list) else d['types'])(json.load(open(R+'types.json')))]
FL={'biplane':'#1257cf','trainer':'#0b7a6f','seaplane':'#006fae','jet_twin_tail':'#cb3d13','triplane':'#2b3467','sailplane_t':'#6a1fb0','warbird_gull':'#c4430f','canard':'#c2174a','pylon':'#17795a','cargo':'#a8480d',
'trainer_low':'#c2174a','easy_pusher':'#1257cf','stol':'#1257cf','bush':'#0b7a6f','bipe_aero':'#0b7a6f','parasol':'#c4430f','gull':'#6a1fb0','golden_racer':'#1257cf','glider':'#006fae','motoglider':'#c4430f','sailplane_v':'#0b7a6f','sport':'#1257cf','warbird':'#c4430f','aero3d':'#c2174a','profile3d':'#6a1fb0','jet_edf':'#006fae','delta_edf':'#c2174a','tandem':'#0b7a6f','twin_boom':'#0b7a6f','delta_prop':'#c2174a','fw_zagi':'#6a1fb0','fw_glider':'#c4430f','twin':'#c4430f','airliner':'#006fae','floatplane':'#0b7a6f','survey':'#1257cf'}
BALSA={'trainer','trainer_low','sport','stol','glider','motoglider','bush'}
SCH=['solid','stripe','scallops','bands','sunburst','checker','camo_simple']
SLOT={'#2a3038':'d'}
def path(d):
    out=[]
    for sub in re.findall(r'M[^M]*',d):
        P=[(float(a),float(b)) for a,b in re.findall(r'(-?[\d.]+)[ ,](-?[\d.]+)',sub)]
        Q=[(round(x),round(y)) for x,y in P]; q=[Q[0]]
        for a in Q[1:]:
            if a!=q[-1]: q.append(a)
        # quita puntos en línea
        ch=True
        while ch and len(q)>4:
            ch=False
            for i in range(1,len(q)-1):
                (x0,y0),(x1,y1),(x2,y2)=q[i-1],q[i],q[i+1]; L=((x2-x0)**2+(y2-y0)**2)**.5 or 1
                if abs((x2-x0)*(y1-y0)-(x1-x0)*(y2-y0))/L<.7 and L<400: del q[i]; ch=True; break
        s='M%d %d'%q[0]+'l'; p=q[0]; t=[]
        for a in q[1:]:
            t.append('%d %d'%(a[0]-p[0],a[1]-p[1])); p=a
        out.append(s+' '.join(t).replace(' -','-')+'z')
    return ''.join(out)
P=[];S={}
for i in ids:
    r=json.load(open(f'raw/{i}.json')); svg=r['top']; pt=r['paint']; vb=[round(float(x)) for x in re.search(r'viewBox="([^"]+)"',svg).group(1).split()]
    L=[]
    for m in re.finditer(r'<path class="p-([\w-]+)" d="([^"]+)" fill="([^"]+)"',svg):
        k,d,f=m.groups(); sl='p' if k=='prop' else 'd' if 'dark' in f else 'g' if 'glass' in f else 'a' if f==pt['c1'] else 'b' if f==pt['c2'] else 'c' if f==pt['c3'] else 'a'
        sl='A' if sl=='a' and k in('wing','wing2','wing3','htail') else sl; L.append(sl+path(d))
    b=json.load(open('/dev/stdin')) if False else None
    sp=r['span']; P.append([i,tr(r['name']),r['name'],r['cat'],'gbyr'.index(r['lvl']),sp['min'],sp['def'],sp['max'],[pt['c1'],pt['c2'],pt['c3']],SCH.index(pt.get('scheme','solid')),FL[i],1 if i in BALSA else 0]); S[i]=[vb,L]
json.dump(P,open('P.json','w'),ensure_ascii=False,separators=(',',':')); json.dump(S,open('S.json','w'),separators=(',',':'))
import gzip
print(len(open('P.json').read()),len(open('S.json').read()),len(gzip.compress(open('S.json','rb').read())), {i:len(gzip.compress(json.dumps(S[i]).encode())) for i in ['biplane','trainer','cargo']})
for p in P: print(p[0],p[1],'|',p[2],p[5:8])
# plancha de foamboard de verdad (Entrenador 1 m, plancha 2 de 3)
F=json.load(open('foam_trainer.json'))['sheets'][1]; import numpy as np
def rdp(P,e):
    if len(P)<3: return P
    a,b=np.array(P[0]),np.array(P[-1]); v=b-a; n=np.hypot(*v); q=np.array(P)-a; d=np.abs(v[0]*q[:,1]-v[1]*q[:,0])/n if n>1e-6 else np.hypot(q[:,0],q[:,1]); i=int(d.argmax())
    return P if False else (rdp(P[:i+1],e)[:-1]+rdp(P[i:],e) if d[i]>e else [P[0],P[-1]])
cut='';fold='';ref=''
for a in F['parts']:
    for q in a['paths']:
        if q['type'] not in('cut','bfold','bevel','score','ref') or not q.get('pts'): continue
        T=rdp([tuple(x) for x in q['pts']],.8); s='M'+'L'.join('%d %d'%(round(y),round(x)) for x,y in T)+('z' if q['type']=='cut' else '')
        if q['type']=='cut': cut+=s
        elif q['type']=='ref': ref+=s
        else: fold+=s
json.dump([F['h'],F['w'],cut,fold,ref],open('foam.json','w')); print('foam',len(cut),len(fold),len(ref),F['parts'][0]['paths'][0].keys())
