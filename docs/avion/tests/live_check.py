import sys,json,time
sys.path.insert(0,'docs/avion/tests')
from ui_cdp import Page
import inspect
U='https://rcplaneworkshop.com/'
kw={k:v for k,v in {'lang':None,'ui':None}.items() if k in inspect.signature(Page.__init__).parameters}
p=Page(U,**kw) if 'url' in inspect.signature(Page.__init__).parameters or True else None
time.sleep(5); print(json.dumps(p.js("return {t:document.title,lang:document.documentElement.lang,gal:!!document.querySelector('#gal[open]'),ready:!!(window.plane&&plane.design)}")))
try: p.shot(sys.argv[1])
except Exception as e: print('shot',e)
print('console',getattr(p,'errors',getattr(p,'logs',None)) and str(getattr(p,'errors',p.__dict__.get('logs')))[:400])
p.close()
