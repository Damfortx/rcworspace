"""Pestaña abierta con una versión; se publica otra de verdad (otro servidor en la misma dirección) y se mira qué hace."""
import sys,time,os,subprocess,urllib.request,json,glob; import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '..')))
from ui_cdp import Page
R=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..')); S='/tmp/rcworkshop-scratch/ay/'; Z=R+'/app/static/plane/zz_prueba.css'; ok=lambda c,t,x='':print('  bien' if c else '  MAL ',t,'' if c else x,flush=True)
def sirve():
    e=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',MECH3D_WORK=S+'w5',MECH3D_DATA=S+'d5',MECH3D_TRUST_PROXY='1',PORT='8199',HOST='127.0.0.1'); q=subprocess.Popen([R+'/.venv/bin/python','-m','app.public'],cwd=R,env=e,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(80):
        try: return q,json.load(urllib.request.urlopen('http://127.0.0.1:8199/healthz',timeout=2))['version']
        except Exception: time.sleep(.3)
if os.path.exists(Z): os.unlink(Z)
q,v1=sirve(); P=[]
for c in ('bajar','volver','ocupado'):
    p=Page('http://127.0.0.1:8199/workshop#new=trainer',1366,768,lang='es',ui='simple'); p.wait("window.plane&&plane.ready()&&document.documentElement.classList.contains('s-ready')",60); time.sleep(1); p.js("plane.set('wing.span',1050);window.__yo=1;return 1"); time.sleep(1.2); P.append((c,p))
P[0][1].js("plane.simple.stage(2);return 1"); P[2][1].js("plane.gallery.open({});return 1")
q.terminate(); q.wait(); open(Z,'w').write(f'/* {time.time()} */'); q,v2=sirve(); print(v1,'→',v2)
try:
    for c,p in P:
        if c=='bajar': p.js("setTimeout(()=>document.querySelector('#simple .s-foot .primary').click(),30);return 1")
        else: p.js("setTimeout(()=>document.dispatchEvent(new Event('visibilitychange')),30);return 1")
        time.sleep(5)
        if c=='ocupado': ok(p.js("return !!window.__yo&&!!document.querySelector('#pub-new')"),'con una ventana abierta no se recarga de golpe: avisa'); continue
        p.wait("window.plane&&plane.ready()&&document.documentElement.classList.contains('s-ready')",60); time.sleep(.8)
        ok(p.js("return !window.__yo&&document.querySelector('meta[name=mech3d-version]').content")==v2,c+': la pestaña vieja pasa sola a la versión nueva',p.js("return [window.__yo,document.querySelector('meta[name=mech3d-version]').content]")); ok(p.js("return plane.design().wing.span")==1050,c+': y conserva el avión con sus cambios',p.js("return plane.design().wing.span"))
finally:
    [p.close() for _,p in P]; q.terminate(); os.unlink(Z)
