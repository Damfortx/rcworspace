import sys,json,time,base64,gzip
D='/tmp/rcworkshop-scratch/inicio/hangar/tmp/'
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../tests')))
from ui_cdp import Page
p=Page('http://127.0.0.1:8206/',900,600,lang='en',ui='full')
try:
    ids=p.js("""
 const B=performance.getEntriesByType('resource').map(r=>r.name).find(n=>/plane\\/geom\\.js/.test(n)).replace(/geom\\.js.*/,'');
 const [G,BG,PF,SZ,PK]=await Promise.all([import(B+'geom.js?v=3'),import(B+'bodygeo.js?v=1'),import(B+'prevfeat.js?v=3'),import(B+'sizing.js?v=3'),import(B+'picker.js?v=2')]);
 window.X={G,BG,PF,SZ,st:PK.createAfStore()};
 for(const t of SZ.TYPES) for(const k of [t.airfoil]) if(k) X.st.res(k);
 for(const t of SZ.TYPES){ const d=plane.gallery.model(t.id); for(const q of ['wing','wing2','wing3','htail','vtail']) if(d[q]){ if(d[q].airfoil)X.st.res(d[q].airfoil); if(d[q].tip_airfoil)X.st.res(d[q].tip_airfoil);} }
 return SZ.TYPES.map(t=>t.id)""")
    p.wait("X.st.pending()===0",60)
    print(len(ids), p.js("return X.st.pending()"))
    for i in ids:
        r=p.js("""const {G,BG,PF,SZ,st}=X, id=%s, t=SZ.TYPES.find(q=>q.id===id), getAf=(a)=>st.res(a);
 const d=SZ.makeDesign(id,t.span.def,{bed:[220,220,250]},{getAf}); const v=d.paint||!t.paint?d:{...d,paint:t.paint};
 const sum=SZ.summary(d,t,{getAf}), E=sum.elec, pv=G.buildPreview(v,getAf);
 const M=[]; const add=(k,m,o={})=>{ if(m&&m.i&&m.i.length) M.push({k,v:Array.from(m.v,x=>Math.round(x*50)/50),uv:m.uv?Array.from(m.uv,x=>Math.round(x*1000)/1000):null,i:Array.from(m.i),...o}); };
 for(const q of pv.pieces){ add('piece',q.mesh,{id:q.id,group:q.group,kind:q.kind,side:q.side}); for(const s of q.sub||[]) add('sub',s.mesh,{id:q.id,sk:s.kind}); }
 for(const e of PF.designExtras(v,getAf)) if(['prop','edf','tube','wire','axle','motor'].includes(e.kind)) add('extra',e.mesh,{ek:e.kind,own:!!e.own,at:[e.x||0,e.y||0,e.z||0],dir:e.dir||0,d:e.d||0});
 const old=!G.isV3(d)&&!G.isFW(d), f=d.fuselage;
 const prop=old&&f.firewall&&f.firewall.on?{x:-34,y:0,z:f.height*.15,d:E.prop_mm}:G.isFW(d)&&d.motor.mount==='pusher'?{x:+d.wing.x+(+d.motor.x_frac||.75)*+d.wing.root_chord+(+d.motor.len||32),y:0,z:0,d:+d.motor.prop_d}:null;
 let gz=null; try{ gz=G.isFW(d)?null:BG.groundOf(d,getAf);}catch(e){}
 return {id,paint:v.paint,span:t.span,lvl:t.lvl,cat:t.cat,name:t.name,who:t.who,mass:sum.numbers.mass_g,v3:G.isV3(d),fw:G.isFW(d),prop,gz,pieces:pv.pieces.length,M,
  top:BG.silhouetteSvg(v,getAf,{view:'top'}),side:BG.silhouetteSvg(v,getAf,{view:'side'}),front:BG.silhouetteSvg(v,getAf,{view:'front'})}"""%json.dumps(i))
        json.dump(r,open(D+'raw/'+i+'.json','w'))
        print(i,r['mass'],'v3' if r['v3'] else 'old','tris',sum(len(m['i'])//3 for m in r['M']),'verts',sum(len(m['v'])//3 for m in r['M']),'extras',[m['ek'] for m in r['M'] if m['k']=='extra'],r['prop'],r['gz'],len(r['top']),flush=True)
    print(p.errors[:4],p.failed[:4])
finally: p.close()
