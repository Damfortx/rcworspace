"""El PC y la accesibilidad, con la web pública de verdad y cloudflare_sim.py delante: teclado, foco, nombres, contraste, menos movimiento, ampliación al 200 % y datos estropeados o a mala idea.
    nice -n 15 python3 docs/avion/tests/test_pc.py [--puertos 8206,8207] [--shots CARPETA] [parte…]
Partes: inicio · teclado · taller · zoom · datos · capturas. Un Chrome a la vez; cada parte, alrededor de un minuto. Arranca y cierra sus servidores."""
import json, os, re, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, HERE)
import test_recorrido as R  # noqa: E402  (lee --puertos y --shots)
from test_recorrido import HOME, ST, go, ok, person, quiet, shot, start, up  # noqa: E402

PC = [(1366, 768), (1920, 1080), (1024, 768)]


def design(t, **k): return {**json.load(open(f'{HERE}/designs/{t}.json'))['designs']['def'], **k}


SAVED = {n: {'design': design(t, name=n), 't': 1766500000000 - i * 10 ** 6, 'stage': s} for i, (t, n, s) in enumerate([('biplane', 'Weekend biplane', 2), ('trainer', 'Lake Hopper', 3), ('seaplane', 'Seaplane 100 cm', 1), ('warbird_gull', 'Blue gull', 2)])}
def put(o): return 'try{if(!sessionStorage.x){sessionStorage.x=1;' + ''.join(f'localStorage.setItem({json.dumps(k)},{json.dumps(v if isinstance(v, str) else json.dumps(v))});' for k, v in o.items()) + '}}catch(e){}'      # (about:blank no tiene memoria)


BACK = put({'mech3d.plane.saved': SAVED, 'mech3d.plane.current': SAVED['Weekend biplane']['design'], 'mech3d.plane.simple.stage': '2'})
# texto con poco contraste: 4,5:1, o 3:1 si es grande (los degradados y las fotos no se miran)
CONTRAST = r"""const P=(c)=>{const m=c.match(/[\d.]+/g)||[0,0,0,0];return [+m[0],+m[1],+m[2],m[3]===undefined?1:+m[3]]},over=(a,b)=>[0,1,2].map(i=>a[i]*a[3]+b[i]*(1-a[3])).concat(1),
lum=(c)=>{const f=c.slice(0,3).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*f[0]+.7152*f[1]+.0722*f[2]},cr=(a,b)=>{const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)},
bg=(e)=>{const S=[];for(let n=e;n;n=n.parentElement){const c=P(getComputedStyle(n).backgroundColor);if(c[3]>0)S.push(c);if(c[3]===1)break}let b=[15,26,39,1];for(const c of S.reverse())b=over(c,b);return b},out=[],W=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while(W.nextNode()){const t=W.currentNode,e=t.parentElement;if(!t.data.trim()||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})||e.closest('svg,script,style,noscript,.vh,[aria-hidden=true],:disabled,.gph'))continue;const s=getComputedStyle(e);if(e.getBoundingClientRect().width<2)continue;let op=1;for(let n=e;n;n=n.parentElement)op*=+getComputedStyle(n).opacity;const B=bg(e),f=P(s.color);f[3]*=op;const c=cr(over(f,B),B),px=parseFloat(s.fontSize);if(c<(px>=24||px>=18.66&&+s.fontWeight>=700?3:4.5))out.push([c.toFixed(2),t.data.trim().slice(0,30)])}return out"""
FOCUS = """const e=document.activeElement;if(!e||e===document.body)return null;const b=e.getBoundingClientRect(),s=getComputedStyle(e),x=Math.min(innerWidth-2,Math.max(1,b.left+b.width/2)),y=b.top+b.height/2,t=document.elementFromPoint(x,y);
return {n:(e.getAttribute('aria-label')||e.innerText||e.value||e.id||'').trim().slice(0,40),id:e.id,ring:s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>=1||e.id==='gal-q',seen:!t||t===e||e.contains(t)||t.contains(e)}"""
FIT = "const o=[];for(const e of document.querySelectorAll('button,a,h1,h2,h3,p,select')){if(!e.checkVisibility({visibilityProperty:true})||e.closest('.vh,.skip,#rack,#cats,.gcats'))continue;const r=e.getBoundingClientRect();if(r.width&&(r.right>innerWidth+1||r.left<-1))o.push((e.innerText||e.id).slice(0,24))}return [document.documentElement.scrollWidth-innerWidth,o.slice(0,5)]"


def nameless(p):
    p.ws.call('Accessibility.enable'); N = p.ws.call('Accessibility.getFullAXTree')['result']['nodes']
    return [n['role']['value'] for n in N if not n.get('ignored') and n.get('role', {}).get('value') in ('button', 'link', 'textbox', 'searchbox', 'combobox', 'slider', 'checkbox', 'radio', 'tab', 'dialog') and not (n.get('name') or {}).get('value', '').strip()]


def readable(p, t): c = p.js(CONTRAST); ok(f'{t}: contraste', not c, c[:6]); n = nameless(p); ok(f'{t}: todo lo que se toca tiene nombre', not n, n[:6]); ok(f'{t}: un solo título principal', p.js("return [...document.querySelectorAll('h1')].filter(e=>e.checkVisibility()).length") == 1)
def key(p, k, ms=600): p.key(k, text={'Enter': '\r', ' ': ' '}.get(k)); time.sleep(ms / 1000)
def focus(p, sel): p.js(f'document.querySelector({json.dumps(sel)}).focus();return 1')
def here(p): return (p.js(FOCUS) or {}).get('n', 'nada').replace('\n', ' ')


def inicio():
    for t, init in (('primera visita', ''), ('quien vuelve', BACK)):
        p = person(*PC[0], init=init)
        try:
            for w, h in PC:
                p.size(w, h); go(p, '/'); time.sleep(1); f = p.js(FIT); ok(f'{t} {w}×{h}: nada se sale', f == [0, []], f)
                ok('  el botón amarillo se ve entero sin bajar', p.js("const b=document.querySelector('#go').getBoundingClientRect();return b.top>0&&b.bottom<=innerHeight"))
                x = p.js("const a=document.querySelector('.wf svg').getBoundingClientRect().left;return [...document.querySelectorAll('.wf p,.wf h3,.wf button')].filter(e=>{const r=document.createRange();r.selectNodeContents(e);return e.checkVisibility()&&r.getBoundingClientRect().right>a}).length"); ok('  la plancha no tapa su texto', not x, x)
                x = p.js("const L=[...document.querySelectorAll('#wall li')].filter(e=>e.offsetParent).map(e=>{const r=document.createRange();r.selectNodeContents(e.querySelector('small'));return r.getBoundingClientRect()});return L.filter((a,i)=>L[i+1]&&Math.abs(L[i+1].top-a.top)<4&&L[i+1].left<a.right+2).length"); ok('  los niveles del catálogo no se pisan', not x, x)
            readable(p, t); quiet(p, t)
        finally: p.close()


def teclado():
    p = person(*PC[0])
    try:
        go(p, '/'); time.sleep(1); L = []
        for _ in range(20): p.key('Tab'); time.sleep(.04); L.append(p.js(FOCUS))
        ok('inicio: el tabulador pasa por todo, con el foco a la vista', all(f and f['ring'] and f['seen'] and f['n'] for f in L), [f for f in L if not (f and f['ring'] and f['seen'] and f['n'])][:4]); ok('  lo primero, saltar a los aviones', L[0]['n'].startswith('Skip'), L[0])
        focus(p, '#go'); key(p, 'Enter'); ok('Intro pregunta tamaño y material, y el foco va ahí', p.js('return asking') and here(p) == '1930s biplane', here(p)); key(p, 'Escape', 900); ok('Escape vuelve, con el foco en el botón', not p.js('return asking') and here(p) == 'Build this one', here(p))
        key(p, 'Enter'); focus(p, '#sizes button:nth-child(3)'); key(p, ' ', 300); ok('espacio elige el tamaño y no pierde el foco', p.js('return span') == 1250 and here(p).startswith('125 cm'), here(p)); focus(p, '#make'); key(p, 'Enter'); ok('Intro lleva al taller', p.wait(ST + '&&plane.design().wing.span===1250', 180)); time.sleep(.6)
        focus(p, '#simple .s-tabs [data-v="1"]'); key(p, 'Enter'); focus(p, '#simple .s-foot button'); key(p, 'Enter'); ok('«Siguiente»: el foco queda en el paso al que llegaste', p.js("return document.activeElement.matches('.s-tabs [aria-selected=true]')&&plane.simple.state().stage===2"), here(p))
        focus(p, '#sh-tabs [data-tab=com]'); key(p, 'Enter', 1200); ok('Comunidad: el foco sigue en su pestaña', here(p) == 'Community', here(p)); focus(p, '#sh-tabs [data-tab=taller]'); key(p, 'Enter', 1000)
        for n, js in (('galería', 'plane.gallery.open({})'), ('sugerencias', 'community.open()'), ('donar', 'community.donate()'), ('publicar', "document.querySelector('#sh-menu').click()")):
            focus(p, '#simple .s-foot button'); w = here(p); p.js(f"setTimeout(()=>{{{js}}},0);return 1"); time.sleep(1.3); a = p.js("const d=document.querySelector('dialog[open]');return !!d&&d.matches(':modal')&&d.contains(document.activeElement)&&!!(d.getAttribute('aria-label')||d.getAttribute('aria-labelledby'))"); n and readable(p, n); key(p, 'Escape', 700); ok(f'{n}: ventana con nombre y foco dentro; Escape la cierra y devuelve el foco', a and not p.js("return !!document.querySelector('dialog[open]')") and here(p) == w, (a, here(p)))
        quiet(p, 'teclado')
    finally: p.close()


def taller():
    p = person(*PC[0], init=BACK)
    try:
        go(p, '/workshop', ST, 180); time.sleep(.8)
        for s in (1, 2, 3): p.js(f'plane.simple.stage({s});return 1'); time.sleep(.6); readable(p, f'paso {s}')
        for k in ('com', 'mine'): p.click(f'#sh-tabs [data-tab={k}]'); time.sleep(1.2); readable(p, k)
        ok('Mis aviones: cada «Open» dice cuál', p.js("const L=[...document.querySelectorAll('#sh-page button')].map(b=>b.getAttribute('aria-label')||b.innerText).filter(t=>/^Open/.test(t));return L.length>2&&new Set(L).size===L.length"))
        p.click('#ui-sw [data-ui=full]'); time.sleep(2.5); readable(p, 'Avanzado'); quiet(p, 'taller')
    finally: p.close()


def zoom():
    for t, init in (('primera visita', ''), ('quien vuelve', BACK)):
        p = person(683, 384, init=init)
        try:                                                     # un PC de 1366×768, 1024×768 y 1920×1080 ampliado al 200 %, y 320 px (el 400 %)
            p.size(683, 384); p.ws.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
            for w, h in ((683, 384), (512, 384), (960, 540), (320, 256)):
                p.size(w, h); go(p, '/'); time.sleep(.7); a = p.js(FIT); p.js("want('trainer');return 1"); time.sleep(.4); b = p.js(FIT); ok(f'{t} {w}×{h}: nada se sale, ni eligiendo tamaño', a == b == [0, []], (a, b))
            if init: continue
            a = p.js('return rig&&rig.S.az'); time.sleep(.8); ok('con «menos movimiento» el avión no gira', a == p.js('return rig&&rig.S.az')); p.size(683, 384); go(p, '/workshop#new=trainer', ST, 180); ok('  ni la hélice en el taller', p.js('return plane._view.propSpin') is False)
            for w, h in ((683, 384), (512, 384), (960, 540)):
                p.size(w, h); time.sleep(.6); a = p.js(FIT); c = p.js("const n=document.querySelector('.s-tabs').getBoundingClientRect();return [...document.querySelectorAll('.s-tabs button')].filter(b=>b.getBoundingClientRect().right>n.right||b.scrollWidth>b.clientWidth+1).length"); ok(f'taller {w}×{h}: nada se sale y los tres pasos caben', a == [0, []] and not c, (a, c))
            quiet(p, t)
        finally: p.close()


def datos():
    X = '<img src=x onerror="window.MAL=1">'; evil = design('trainer', name=X, paint={'scheme': X, 'c1': '"><img src=x onerror=window.MAL=2>', 'c2': 'url(javascript:1)', 'c3': 'red"onload="MAL=3'})
    odd = {'nulo': None, 'num': 5, 'roto': {'design': {'wing': None}, 't': 'zz'}, 'constructor': {'design': design('biplane'), 't': 5, 'stage': -4}, X: {'design': evil, 't': 1, 'stage': '9e9'}, '\ud800': {'design': design('trainer'), 't': 1}}
    CLEAN = 'return !window.MAL&&!document.querySelector("img[src=x]")'
    p = person(*PC[0], init=put({'mech3d.plane.saved': odd, 'mech3d.plane.current': evil, 'mech3d.plane.shared.did': '{"bad":5,"like":7}', 'mech3d.plane.shared.mine': '{"abcdefghij":null}', 'mech3d.home.make': '"constructor"'}))
    try:
        for path, c in (('/', HOME), ('/workshop', ST), ('/my-planes', ST), ('/community', ST), ('/workshop?ui=full', ST)): r = go(p, path, c, 180); time.sleep(1.2); ok(f'{path} arranca con guardados estropeados o a mala idea, y nada entra como HTML', r and p.js(CLEAN)); quiet(p, path)
        go(p, '/')      # (fuera del taller, que guarda solo)
        for v in ('"hola"', '7', 'null', '[1,2]', '{{{'):
            p.js(f"localStorage.setItem('mech3d.plane.saved',{json.dumps(v)});localStorage.setItem('mech3d.plane.current',{json.dumps(v)});return 1"); ok(f'guardados = {v}: el inicio sale', go(p, '/', HOME, 60) and p.js('return own.length') == 0)
        go(p, '/workshop?ui=simple', ST, 180); ok('  y el taller también', p.js('return !!plane.design().wing.span')); quiet(p, 'estropeados')
        for h, want in (('#new=__proto__', None), ('#new=trainer&span=1e9&make=constructor', ['trainer', 1350, 'print3d', 2]), ('#open=__proto__', None), ('#open=%E0%A4%A', None), ('#p=AAAA', None), ('#a=%3Cscript%3E', None)):
            p.ws.call('Page.navigate', url='about:blank'); r = go(p, '/workshop' + h, ST, 180); time.sleep(.5); s = p.js("return [(plane.design().assist||{}).type,plane.design().wing.span,plane.method(),plane.simple.state().stage]"); ok(f'{h}: no rompe nada', r and p.js(CLEAN) and (want is None or s == want), s)
        p.ws.call('Page.navigate', url='about:blank'); go(p, '/workshop#new=biplane', ST, 180); ok('el avión nuevo queda guardado en cuanto se abre', p.js("return JSON.parse(localStorage.getItem('mech3d.plane.current')).assist.type") == 'biplane'); quiet(p, 'direcciones')
    finally: p.close()


def capturas():
    for w, h in PC:
        p = person(w, h)
        try:
            go(p, '/'); time.sleep(2.4); shot(p, f'pc_{w}_inicio'); p.click('#go'); time.sleep(1.2); shot(p, f'pc_{w}_tamano'); p.click('#make'); p.wait(ST, 180); time.sleep(2); shot(p, f'pc_{w}_taller')
            p.click('#sh-tabs [data-tab=com]'); time.sleep(1.2); shot(p, f'pc_{w}_comunidad'); p.click('#sh-tabs [data-tab=mine]'); time.sleep(1.2); shot(p, f'pc_{w}_mis_aviones'); quiet(p, str(w))
        finally: p.close()
        p = person(w, h, init=BACK)
        try: go(p, '/'); time.sleep(2.4); shot(p, f'pc_{w}_vuelve')
        finally: p.close()


if __name__ == '__main__':
    P = {k: globals()[k] for k in ('inicio', 'teclado', 'taller', 'zoom', 'datos', 'capturas')}; L = [start(), subprocess.Popen([sys.executable, HERE + '/cloudflare_sim.py', R.WEB, R.CF])]
    try:
        up()
        for k in R.args or [k for k in P if k != 'capturas' or R.SH]:
            t = time.time(); print(k, flush=True)
            try: P[k]()
            except Exception as e: ok(f'{k}: se cortó', False, repr(e))  # noqa: BLE001
            print(f'  ({time.time() - t:.0f} s)', flush=True)
        ok('el servidor no se quejó de nada', not re.search(r'Traceback|Exception', open(R.TMP + '/log').read()), open(R.TMP + '/log').read()[-900:])
    finally:
        for q in L: q.terminate()
        for q in L: q.wait(20)
        shutil.rmtree(R.TMP, ignore_errors=True)
    print(f'{R.good} bien, {len(R.bad)} mal', R.bad); sys.exit(bool(R.bad))
