import sys,json,time
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../tests')))
from ui_cdp import Page
p=Page('http://127.0.0.1:8206/',900,600,lang='en',ui='full')
try:
    print(p.js("return Object.keys(window.plane).join(' ')"))
    r=p.js("""
 const B=performance.getEntriesByType('resource').map(r=>r.name).find(n=>/plane\\/geom\\.js/.test(n)).replace(/geom\\.js.*/,'');
 const [G,BG,PF,SZ]=await Promise.all([import(B+'geom.js?v=3'),import(B+'bodygeo.js?v=1'),import(B+'prevfeat.js?v=3'),import(B+'sizing.js?v=3')]);
 const out={};
 for(const t of SZ.TYPES){ const d=plane.gallery.model(t.id); const af=plane.getAf||null; out[t.id]={af:!!af,pub:Object.keys(d).length}; break;}
 return out""",raise_=False)
    print(r)
finally: p.close()
