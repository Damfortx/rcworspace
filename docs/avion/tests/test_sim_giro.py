import sys,time; import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '.')))
from ui_cdp import Page
caso,lang=sys.argv[1],sys.argv[2]; O='/tmp/rcworkshop-scratch/gir_'+caso; U='http://127.0.0.1:8196/workshop'
p=Page(U+'#new=trainer',390,844,lang=lang,ui='simple',mobile=True); p.js("localStorage.setItem('mech3d.nostats','1');return 1"); p.wait("window.plane&&plane.ready()",40); p.wait("document.querySelector('#sim-tel')",10); time.sleep(1)
def rota(w,h): p.ws.call("Emulation.setDeviceMetricsOverride",width=w,height=h,deviceScaleFactor=1,mobile=True,screenWidth=w,screenHeight=h,screenOrientation={'type':'landscapePrimary' if w>h else 'portraitPrimary','angle':90 if w>h else 0}); time.sleep(1.2)
est="const g=document.querySelector('.sm-gira'),e=simulador.ui.estado();return {f:e.f,girar:!g.hidden,llena:!!document.fullscreenElement,txt:g.innerText.replace(/\\n+/g,' | '),locks:window.__l||[],w:innerWidth,h:innerHeight}"
print(caso,'puede',p.js("return [document.fullscreenEnabled,typeof screen.orientation.lock,matchMedia('(pointer:coarse)').matches,screen.width,screen.height]"))
p.js("window.__l=[];ScreenOrientation.prototype.lock=function(q){__l.push(q);return %s};return 1"%('Promise.resolve()' if caso=='android' else "Promise.reject(new Error('no'))"))
if caso=='iphone': p.js("Object.defineProperty(document,'fullscreenEnabled',{get:()=>false});Object.defineProperty(document,'webkitFullscreenEnabled',{get:()=>false});return 1")
p.click('#sim-tel'); p.wait("window.simulador&&simulador.ui&&simulador.ui.estado().f==='antes'",40); time.sleep(1.2); print(' abre',p.js(est)); p.shot(O+'_1.png')
if caso=='asi':
    p.click('[data-a=asi]'); time.sleep(.4); print(' de pie',p.js(est),p.js("return localStorage['mech3d.sim']")); p.click('#sim .sm-panel [data-a=volar]'); time.sleep(1.5); print(' vuela',p.js(est)); p.shot(O+'_2.png')
else:
    rota(844,390); print(' girado',p.js(est)); p.shot(O+'_2.png'); p.click('#sim .sm-panel [data-a=volar]'); time.sleep(1.5); print(' vuela',p.js(est)); p.shot(O+'_3.png')
    if caso=='android': p.click('[data-a=pantalla]'); time.sleep(.8); print(' quita',p.js(est)); p.click('[data-a=pantalla]'); time.sleep(.8); print(' pone',p.js(est))
    rota(390,844); print(' se endereza volando',p.js(est)); p.shot(O+'_4.png'); rota(844,390); p.click('#sim .sm-panel [data-a=seguir]'); time.sleep(.8); print(' sigue',p.js(est))
p.js("history.back();return 1"); time.sleep(1); print(' sale',p.js("return [!!document.querySelector('#sim'),!!document.fullscreenElement,!!document.querySelector('#sim-tel')]")); p.pump(); print(' ',[str(e)[:160] for e in p.errors if 'cloudflare' not in str(e)][:3]); p.close()
