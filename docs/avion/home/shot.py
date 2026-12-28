"""Capturas del inicio en los siete tamaños, con y sin aviones guardados. Uso: nice -n 15 python3 shot.py [carpeta] [nombre…]     (nombre: m390_en, d1366_es_mine, m390_en_ask…)"""
import base64, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '../tests')); sys.path.insert(0, HERE)
from ui_cdp import Page
import serve
WEB = serve.WEB; READY = "document.documentElement.classList.contains('gl') && M && !from && !out"      # (rig, M, from, out: de page.js y rig.js; se ven desde aquí, no desde otras páginas)
D = lambda t, name, sp, m, **p: {'name': name, 'wing': {'span': sp}, 'assist': {'type': t}, 'build': {'method': m}, 'paint': p}
SAVED = {'Paper Baron': {'design': D('bush', 'Paper Baron', 1200, 'foamboard', c1='#e9c22d', c2='#20242a', c3='#f7f7f5', scheme='stripe'), 't': 9, 'stage': 3},
         'Entrenador 1 m': {'design': D('trainer', 'Entrenador 1 m', 1000, 'print3d', c1='#ffd23e', c2='#1d4fa3', c3='#14243a', scheme='stripe'), 't': 5, 'stage': 2},
         'Ala volante 0,9 m': {'design': D('fw_zagi', 'Ala volante 0,9 m', 900, 'print3d'), 't': 3}}
SIZES = {'m390': (390, 844), 'm360': (360, 640), 'm320': (320, 640), 't820': (820, 1180), 'l844': (844, 390), 'd1366': (1366, 768), 'd1920': (1920, 1080)}


class Pg(Page):
    def goto(s, u): s.ws.call('Page.navigate', url=u); return u == 'about:blank' or s.wait("document.readyState==='complete' && !!document.querySelector('#hero')", 30)


def open_(url, w, h, store=None, still=True, init=''):
    """Una página nueva con lo guardado que se diga, puesto en localStorage antes de que arranque."""
    p = Pg('about:blank', w, h, mobile=w < 900, lang=None, ui=None)
    if still: p.ws.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    put = ''.join(f"localStorage.setItem({json.dumps('mech3d.' + k)},{json.dumps(v if isinstance(v, str) else json.dumps(v))});" for k, v in (store or {}).items())
    p.ws.call('Page.addScriptToEvaluateOnNewDocument', source=f"try{{if(!sessionStorage.t){{sessionStorage.t=1;{put}}}}}catch(e){{}};{init}")
    p.goto(url); return p


CHECK = """const V=(e)=>e.offsetParent&&!e.closest('[hidden]'),r=(s)=>{const e=document.querySelector(s);return e&&V(e)?Math.round(e.getBoundingClientRect().bottom):null};
return {h:innerHeight,go:r('#go'),make:r('#make'),stage:Math.round(document.querySelector('#stage').getBoundingClientRect().height),ancho:Math.max(document.documentElement.scrollWidth,innerWidth)-screen.width,menu:Math.round(document.querySelector('#top nav').getBoundingClientRect().left-(()=>{const g=document.createRange();g.selectNodeContents(document.querySelector('.logo'));return g.getBoundingClientRect().right})()),
bajos:[...document.querySelectorAll('button,a')].filter(e=>V(e)&&(e.getBoundingClientRect().height<43.5||e.getBoundingClientRect().width<43.5)).map(e=>(e.id||e.className||e.textContent.trim().slice(0,14))+':'+Math.round(e.getBoundingClientRect().width)+'x'+Math.round(e.getBoundingClientRect().height)).slice(0,8),
fuera:[...document.querySelectorAll('main *,header *')].filter(e=>V(e)&&(e.getBoundingClientRect().right>innerWidth+1||e.getBoundingClientRect().left<-1)&&!e.closest('#rack,#cats,svg,.ways,#first img')).slice(0,5).map(e=>e.id||e.className||e.tagName)}"""


def full(p, f, w):
    hh = p.js('return document.documentElement.scrollHeight')
    for y in range(0, hh, 500): p.js(f'scrollTo(0,{y})'); time.sleep(.12)
    p.js("scrollTo({top:0,behavior:'instant'});await new Promise(r=>setTimeout(r,400));return 1"); x = p.ws.call('Page.captureScreenshot', format='png', captureBeyondViewport=True, clip={'x': 0, 'y': 0, 'width': w, 'height': hh, 'scale': 1}); open(f, 'wb').write(base64.b64decode(x['result']['data']))


if __name__ == '__main__':
    out = sys.argv[1]; U = serve.start(); os.makedirs(out, exist_ok=True)
    for n in sys.argv[2:]:
        q = n.split('_'); w, h = SIZES[q[0]]; p = open_(U + ('es' if 'es' in q else ''), w, h, {'plane.saved': SAVED, 'plane.lang': 'es' if 'es' in q else 'en'} if 'mine' in q else None)
        try:
            p.wait(READY, 30)
            if 'ask' in q: p.click('#go' if 'mine' not in q else '#wall [data-t=glider]'); time.sleep(.8); p.wait(READY, 20)
            time.sleep(.4); full(p, f'{out}/{n}.png', w) if 'full' in q else p.shot(f'{out}/{n}.png'); print(n, p.js(CHECK), p.errors[:3], p.failed[:3], flush=True)
        finally: p.close()
