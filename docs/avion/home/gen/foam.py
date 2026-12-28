import sys,json
D='/tmp/rcworkshop-scratch/inicio/hangar/tmp/'
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../tests')))
from ui_cdp import Page
p=Page('http://127.0.0.1:8206/',1200,800,lang='en',ui='full')
try:
    p.js("plane.chooseType('trainer'); plane.method('foamboard'); return 1"); p.settle(800)
    r=p.js("const q=await plane.foamPlans(); return q")
    json.dump(r,open(D+'foam_trainer.json','w'))
    print(list(r.keys()), len(r['sheets'])); print(json.dumps(r['sheets'][0])[:1500])
    r=p.js("return Object.fromEntries(plane.gallery.model('trainer')?[['w',plane.gallery.model('trainer').wing],['h',plane.gallery.model('trainer').htail],['f',plane.gallery.model('trainer').fuselage]]:[])")
    print(json.dumps(r)[:1500])
finally: p.close()
