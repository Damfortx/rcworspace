import sys,json
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../tests')))
from ui_cdp import Page
p=Page('http://127.0.0.1:8206/',900,600,lang='en',ui='full')
try:
    print(p.js("""
 const base=[...document.querySelectorAll('script[type=module]')].map(s=>s.src);
 const imp=[...document.querySelectorAll('script[type=importmap]')].map(s=>s.textContent.slice(0,200));
 return {base,imp,res:performance.getEntriesByType('resource').map(r=>r.name).filter(n=>/geom|bodygeo|prevfeat|sizing\\.|gallery/.test(n))}"""))
finally: p.close()
