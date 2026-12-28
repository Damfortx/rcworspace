"""Página de inicio en Chrome de verdad (docs/avion/diseno-inicio/ui_spec.md, 7.2). Un Chrome a la vez; cada grupo, menos de un minuto:
    nice -n 15 python3 docs/avion/tests/test_home_ui.py [solo|vuelve|raro|tallas|web|enlaces|seguir]      (sin nada: todos)
«web», «enlaces» y «seguir» arrancan la web entera (.venv, app.public, puerto 8196) con cloudflare_sim.py delante (8198) y pasan del inicio al taller; los demás sólo usan docs/avion/home/serve.py (8197)."""
import json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '../../..'))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, '../home')]
import serve
from serve import State
from shot import CHECK, D, READY, SAVED, SIZES, open_
bad, good = [], 0
KEY = 'mech3d.plane.'


def ok(name, v, more=''):
    global good
    good += bool(v)
    if not v: bad.append(name)
    print('  bien ' if v else '  MAL  ', name, '' if v else str(more)[:400], flush=True)


def txt(p, s): return p.js(f"const e=document.querySelector({json.dumps(s)});return e?e.textContent.trim():null")
def href(p, s): return p.js(f"const e=document.querySelector({json.dumps(s)});return e?e.getAttribute('href'):null")
def has(p, c): return p.js(f"return document.documentElement.classList.contains('{c}')")
def where(p): return p.js("return location.pathname+location.search+location.hash")
def nap(s=.45): time.sleep(s)
def shown(p): return p.js("return [...document.querySelectorAll('#wall li')].filter(e=>e.offsetParent).length")
def mine_errors(p, cf=False): return [e for e in p.errors if not (cf and 'cloudflareinsights' in e)]


def solo(U):
    """Primera visita."""
    State.seen.clear(); State.asked.clear()
    p = open_(U, 390, 844, init="Object.defineProperty(navigator,'webdriver',{get:()=>false});")
    try:
        ok('el 3D aparece solo', p.wait(READY, 30))
        n = p.js("return [performance.getEntriesByType('navigation')[0].transferSize,...performance.getEntriesByType('resource').filter(r=>!/api/.test(r.name)).map(r=>r.transferSize)]"); kb = sum(n) / 1024
        ok(f'hasta el 3D girando: {kb:.0f} KB y {len(n)} archivos (topes 120 y 6)', kb < 120 and len(n) <= 6, n)
        ok('no pide three.js, ni el taller, ni las imágenes de abajo', not [a for a in State.asked if re.search(r'three|\.js|webp|og', a)], State.asked)
        ok('comunidad vacía de verdad', 'No planes here yet' in txt(p, '#shared') and p.js("return document.querySelectorAll('#shared li').length") == 1 and p.js("return document.querySelector('#comall').hidden"))
        ok('nada de «soon» ni de la maqueta', not re.search(r'coming soon|mockup|maqueta|próximamente', p.js("return document.documentElement.outerHTML"), re.I) and not p.js("return 'hangar' in window"))
        ok('se dice que es una beta y que faltan pruebas de vuelo', 'In beta' in p.js("return document.querySelector('#note').innerText") and 'still need flight testing' in p.js("return document.querySelector('#first').innerText"))
        p.click('[data-d="1"]'); nap(); ok('la flecha cambia de avión', txt(p, '#nm') == 'High-wing trainer', txt(p, '#nm'))
        p.click('#rack [data-t=biplane]'); nap(); ok('la tira cambia de avión', txt(p, '#nm') == '1930s biplane')
        a = p.js("return rig.S.az"); r = p.rect('#stage'); p.touch_drag(r[0], r[1], r[0] + 90, r[1]); ok('se gira con el dedo', abs(p.js("return rig.S.az") - a) > 20)
        p.click('#go'); nap(); ok('«Build this one» pregunta tamaño y material ahí mismo', has(p, 'asking') and txt(p, '#an') == '1930s biplane' and where(p) == '/')
        ok('el taller se adelanta ahora', p.wait("performance.getEntriesByName(location.origin+'/pre/a.js').length", 5)); n = json.load(open(HERE + '/../home/facts.json'))['biplane']['pieces']; ok(f'{n} piezas, dato de deploy/ready', f'{n} parts' in txt(p, '#gets'), txt(p, '#gets'))
        ok('balsa encendida en el biplano', p.js("return !document.querySelector('[data-how=balsa]').disabled")); p.click('#sizes button:nth-child(3)'); p.click('[data-how=foamboard]'); nap(.2)
        ok('enlace al taller', href(p, '#make') == '/workshop#new=biplane&span=1250&make=foamboard', href(p, '#make'))
        p.js("history.back();return 1"); nap(); ok('«atrás» cierra la pregunta', not has(p, 'asking') and where(p) == '/' and p.js("return document.querySelector('#pick').offsetParent!==null"))
        ok('«All 36» se ve sin deslizar la tira', p.js("const b=document.querySelector('#rack .all').getBoundingClientRect(),t=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);return b.right<=innerWidth+1&&t.className==='all'"))
        p.click('#more'); nap(.2); ok('los 36', shown(p) == 38); p.click('#cats [data-c="5"]'); nap(.2); ok('filtro de reactores', 0 < shown(p) < 10); p.click('#wall [data-t=jet_edf]'); nap(.7)
        ok('del catálogo va directo a tamaño, arriba', has(p, 'asking') and txt(p, '#an') == 'Single-EDF jet' and p.js("return scrollY") < 5, p.js("return scrollY"))
        p.click('#back'); nap(); p.click('#rack [data-t=biplane]'); p.click('#go'); nap(); p.click('#make'); ok('«Get the parts» va al taller', p.wait("location.pathname==='/workshop'", 8) and where(p).startswith('/workshop#new=biplane&span=1000&make='), where(p))
        p.js("history.back();return 1"); ok('«atrás» desde el taller: el inicio, sin la pregunta abierta', p.wait("location.pathname==='/'&&document.querySelector('#go')", 8) and not has(p, 'asking'))
        nap(.4); v = [(x.get('e'), x.get('v')) for x in State.seen]; ok('contador: una visita y los pasos, sin repetir', v.count(('open', None)) == 1 and {('home', 'pick'), ('home', 'size'), ('home', 'go')} <= set(v) and len([x for x in v if x == ('home', 'go')]) == 1, v)
        ok('consola limpia', not p.errors, p.errors)
    finally: p.close()
    p = open_(U + '?lang=en', 390, 844, {'plane.lang': 'es'})
    try: ok('/?lang=en manda sobre lo guardado', where(p) == '/?lang=en' and p.js("return localStorage.getItem('mech3d.plane.lang')") == 'en'); p.click('#lang'); ok('«ES» lleva a /es y se recuerda', p.wait("location.pathname==='/es'&&document.documentElement.lang==='es'", 8) and p.js("return localStorage.getItem('mech3d.plane.lang')") == 'es')
    finally: p.close()
    for h, to in [('#p=0.abc', '/workshop#p=0.abc'), ('#a=q1w2', '/workshop#a=q1w2'), ('#community', '/workshop#community'), ('#mine', '/workshop#mine')]:
        p = open_('about:blank', 390, 844)
        try: p.ws.call('Page.navigate', url=U + h); ok(f'/{h} llega al taller', p.wait("location.pathname==='/workshop'", 8) and where(p) == to, where(p))
        finally: p.close()


def vuelve(U):
    """Quien ya tiene aviones, y guardados estropeados."""
    p = open_(U, 390, 844, {'plane.saved': SAVED})
    try:
        p.wait(READY, 30); ok('su avión arriba con «Continue»', txt(p, '#h1') == 'Paper Baron' and txt(p, '#go') == 'Continue' and href(p, '#go') == '/workshop#open=Paper%20Baron', href(p, '#go'))
        ok('material, tamaño y paso', txt(p, '#mt') == 'Foamboard · 120 cm (47 in)' and txt(p, '#rail .on') == 'Build it', txt(p, '#mt')); ok('sus otros aviones, con nombre en inglés', 'High-wing trainer 100 cm3D print · step 2: Make it' in txt(p, '#bays') and 'Flying wing 90 cm' in txt(p, '#bays'), txt(p, '#bays'))
        ok('orden: lo suyo, comunidad, catálogo', p.js("return [...document.querySelectorAll('main>section')].filter(e=>e.offsetParent).map(e=>e.id).join()") == 'hero,mine,com,all,first'); ok('cuenta 3', txt(p, '#many') == '3')
        ok('el 3D lleva su pintura', p.js("return rig.S.paint.c.join()") == '#e9c22d,#20242a,#f7f7f5')
        p.click('#wall [data-t=biplane]'); nap(.7); ok('otro del catálogo: pregunta tamaño', has(p, 'asking') and txt(p, '#an') == '1930s biplane'); p.click('#back'); nap(); ok('«Change plane» devuelve el suyo', txt(p, '#go') == 'Continue' and txt(p, '#h1') == 'Paper Baron')
        p.click('#wall [data-t=biplane]'); nap(.7); p.js("history.back();return 1"); nap(); ok('«atrás» también', txt(p, '#h1') == 'Paper Baron'); ok('consola limpia', not p.errors, p.errors)
    finally: p.close()
    X = '<img src=x onerror=window.MAL=1>'; B = {'type': 'trainer'}
    sv = {X: {'design': D('trainer', X, 1000, 'foamboard', c1='red;}</style><script>MAL=1</script>', c2='#112233', c3='#445566'), 't': 5, 'stage': 3}, 'raro': {'design': {**D('constructor', {'toString': 1}, 'xx', '__proto__'), 'paint': 7}, 't': 3, 'stage': 'x'}, 'roto': {'design': 7}, 'nulo': None, 'lista': []}
    for name, store, n, h1 in [('nombre con HTML, colores y tipos rotos', {'plane.saved': sv}, 2, X), ('guardados que no son JSON', {'plane.saved': '{{{', 'plane.current': 'x', 'plane.simple.stage': '3'}, 0, 'Build your own RC plane'), ('guardados que son una lista', {'plane.saved': [1, 'a', None]}, 0, 'Build your own RC plane'),
                             ('entrar a mirar no cuenta', {'plane.current': D('trainer', 'Mirando', 1000, 'print3d'), 'plane.simple.stage': 1}, 0, 'Build your own RC plane'), ('en el paso 2 sí', {'plane.current': D('trainer', 'Mío', 1000, 'print3d'), 'plane.simple.stage': 2}, 1, 'Mío'), ('en Avanzado sí', {'plane.current': D('trainer', 'Mío', 1000, 'print3d'), 'plane.ui': '"full"'}, 1, 'Mío'),
                             ('viendo el de otra persona: sale el suyo', {'plane.current': D('jet_edf', 'Ajeno', 900, 'print3d'), 'plane.before_link': D('trainer', 'Mío', 1000, 'print3d'), 'plane.simple.stage': 3}, 1, 'Mío')]:
        p = open_(U, 390, 844, store)
        try:
            p.wait(READY, 30); ok(name, txt(p, '#h1') == h1 and p.js("return own.length") == n and has(p, 'back') == bool(n) and not p.js("return window.MAL||document.querySelector('img[src=x]')") and not p.errors, (txt(p, '#h1'), p.js("return own.length"), p.errors))
            if n == 1: ok('  y sigue donde estaba', href(p, '#go') == '/workshop#open')
        finally: p.close()


def raro(U):
    """Comunidad con gente, Cloudflare, sin 3D, sin red, sin almacenamiento."""
    it = lambda **k: {'id': 'abc123', 'name': 'Red one', 'nick': 'Ana', 'state': 'making', 'type': 'gull', 'design': {'paint': {'c1': '#ff0000', 'c2': '#00ff00', 'c3': '#0000ff', 'scheme': 'stripe'}}, **k}
    State.items = [it(name='<img src=x onerror=window.MAL=1>', nick='<b>x</b>', design={'paint': {'c1': '"onload=MAL=1 x="', 'c2': '#111111', 'c3': '#222222'}}), it(type='constructor', state='toString', design=None), it(), it(), it()]; State.cloudflare = True
    p = open_(U, 1366, 768)
    try:
        p.wait(READY, 30); p.wait("document.querySelectorAll('#shared li').length===4", 5)
        ok('lo de otras personas sale como texto', p.js("return document.querySelectorAll('#shared li').length") == 4 and '<b>x</b>' in txt(p, '#shared') and not p.js("return window.MAL||document.querySelector('#shared img,#shared b b')"), txt(p, '#shared'))
        ok('tipo y colores sólo si son de verdad', 'onload' not in p.js("return document.querySelector('#shared').innerHTML") and 'native code' not in txt(p, '#shared')); ok('enlace al suyo', href(p, '#shared li:nth-child(3) a') == '/workshop#a=abc123')
        ok('Cloudflare: su script bloqueado no cambia nada', any('cloudflareinsights' in e for e in p.errors) and not mine_errors(p, True), p.errors); p.click('#go'); nap(); ok('  y se sigue igual', has(p, 'asking'))
    finally: p.close()
    State.cloudflare = False
    State.items = []
    for name, init, act in [('sin WebGL2', "const g=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(t,...a){return t==='webgl2'?null:g.call(this,t,...a)};", 0), ('con ahorro de datos', "Object.defineProperty(navigator,'connection',{get:()=>({saveData:true})});", 0),
                            ('sin permiso para guardar', "Object.defineProperty(window,'localStorage',{get(){throw new DOMException('no','SecurityError')}});", 0), ('con la API caída', '', 500), ('sin el archivo del avión', '', 'bin'), ('con la Comunidad apagada', '', 'off')]:
        State.api = 500 if act == 500 else 200; State.slow = {'biplane.bin': 'no'} if act == 'bin' else {}; State.cfg = {**State.cfg, 'shared': act != 'off'}; State.asked.clear()
        p = open_(U, 390, 844, init=init)
        try:
            nap(1.2); r = [has(p, 'gl'), p.js("const s=document.querySelector('#sil');return !!s&&(+getComputedStyle(s).opacity>.9)")]
            if act != 500 and act != 'off' and 'guardar' not in name: ok(f'{name}: queda el dibujo', r == [False, True], r)
            if act == 'bin': p.click('[data-d="1"]'); ok('  y el siguiente sí sale en 3D', p.wait(READY, 15)); p.click('[data-d="-1"]'); nap(1); ok('  y al volver, el dibujo del biplano, no el avión anterior', not has(p, 'gl') and txt(p, '#nm') == '1930s biplane')
            if act == 'off': ok(f'{name}: no sale ni se pide', not p.js("return document.querySelector('[data-com]')") and not any('/shared' in a for a in State.asked))
            if 'datos' in name: ok('  y no se baja el 3D', not any('.bin' in a for a in State.asked), State.asked)
            p.click('#go'); nap(); p.click('#make'); ok(f'{name}: se llega al taller', p.wait("location.pathname==='/workshop'", 8))
            errs = [e for e in p.errors if not re.search(r'50[03]', e)]; ok('  sin errores propios', not errs, errs)
        finally: p.close()
    State.api, State.slow, State.cfg = 200, {}, {**State.cfg, 'shared': True}
    p = open_(U, 390, 844)
    try: p.wait(READY, 30); p.js("rig.g.getExtension('WEBGL_lose_context').loseContext();return 1"); nap(.6); ok('si el teléfono quita el 3D, vuelve el dibujo', not has(p, 'gl')); p.click('[data-d="1"]'); nap(); ok('  y se puede seguir', txt(p, '#nm') == 'High-wing trainer' and not [e for e in p.errors if 'EXC' in e], p.errors)
    finally: p.close()


def tallas(U, only=None):
    """Siete tamaños, dos idiomas, con y sin aviones, y con la pregunta abierta."""
    long = {**SAVED, 'Nombre larguísimo': {'design': D('cargo', 'ElAviónDeCarga_' * 4, 1600, 'balsa'), 't': 99, 'stage': 2}}
    for k in SIZES:
        w, h = SIZES[k]
        for lang in ('', 'es'):
            for store in (None, {'plane.saved': long, 'plane.lang': lang or 'en'}):
                p = open_(U + lang, w, h, store)
                try:
                    if not store and w < 400: q = p.js("const L=[];for(let i=0;i<10;i++){document.querySelector('[data-d=\"1\"]').click();const g=document.querySelector('#go').getBoundingClientRect(),r=document.querySelector('#rack').getBoundingClientRect();if(document.querySelector('.ar').getBoundingClientRect().right>screen.width||innerWidth>screen.width||r.bottom>innerHeight+1||g.bottom>innerHeight)L.push([cur,innerWidth,g.bottom,r.bottom])}return L"); ok(f'{k} {lang or "en"}: los diez de la tira caben', not q, q)
                    if lang == '':
                        q = p.js("const L=[];document.querySelector('#more').click();for(const c of [0,3,7,5]){document.querySelector(`#cats [data-c=\"${c}\"]`).click();const R=[...document.querySelectorAll('#wall li')].filter(e=>e.offsetParent).map(e=>[e.querySelector('button').dataset.t,e.querySelector('svg').getBoundingClientRect(),e.getBoundingClientRect()]);R.forEach((x,i)=>{const n=R[i+1];if(x[1].left<0||x[1].right>screen.width||n&&n[2].left>x[2].left&&n[1].left<x[1].right-1)L.push(c+':'+x[0]+'>'+(n||[])[0])})}if(innerWidth>screen.width)L.push('ancho '+innerWidth);document.querySelector('#cats [data-c=\"0\"]').click();return L")
                        ok(f"{k} {'con' if store else 'sin'}: los 36 a la misma escala, sin salirse ni pisarse", not q, q)
                    a = p.js(CHECK); p.click('#go' if not store else '#wall [data-t=biplane]'); nap(.3); b = p.js(CHECK); n = f"{k} {lang or 'en'} {'con' if store else 'sin'} aviones"
                    ok(n, a['go'] and a['go'] <= h and a['ancho'] <= 0 and a['menu'] >= 0 and not a['bajos'] and not a['fuera'] and b['make'] and b['make'] <= h and b['ancho'] <= 0 and not b['bajos'] and not b['fuera'] and not p.errors, (a, b, p.errors))
                finally: p.close()


def web(_, part=1):
    """Del inicio al taller con la web de verdad y Cloudflare delante."""
    tmp = tempfile.mkdtemp(prefix='inicio-'); env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PORT': '8196', 'MECH3D_WORK': tmp + '/w', 'MECH3D_DATA': tmp + '/d', 'MECH3D_STATS_KEY': 'prueba-local-prueba-local-prueba'}
    log = open(tmp + '/log', 'w'); L = [subprocess.Popen(['nice', '-n', '15', ROOT + '/.venv/bin/python', '-m', 'app.public'], cwd=ROOT, env=env, stdout=log, stderr=log), subprocess.Popen([sys.executable, HERE + '/cloudflare_sim.py', '8196', '8198'])]; U = 'http://127.0.0.1:8198'
    WS = "window.plane&&window.plane.ready&&window.plane.ready()&&window.plane.simple"
    st = lambda p: p.js("const d=plane.design();return [d.assist.type,Math.round(d.wing.span),plane.method(),plane.simple.state().stage]")
    try:
        for _i in range(150):
            try: urllib.request.urlopen(U + '/', timeout=2); break
            except Exception: time.sleep(.3)
        for how, pick in [('print3d', 'biplane'), ('foamboard', 'trainer'), ('balsa', 'trainer')] if part == 1 else []:
            p = open_(U + '/', 390, 844)
            try:
                p.wait(READY, 30)
                if pick != 'biplane': p.click(f'#rack [data-t={pick}]')
                p.click('#go'); nap(); 
                if how != 'print3d': p.click(f'[data-how={how}]')
                p.click('#make'); p.wait(WS, 60); p.wait("plane.simple.state().stage===2", 15); s = st(p); ok(f'{how}: del inicio al paso 2 del taller', s == [pick, 1000, how, 2] and not p.js("return !!document.querySelector('dialog[open]')"), (s, p.js("return [...document.querySelectorAll('dialog[open]')].map(e=>e.id)")))
                if how == 'print3d':
                    p.js("window.__dl=[];document.addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[download]');if(a)__dl.push(a.download)},true);return 1"); p.wait("!document.querySelector('.s-foot .primary').disabled", 30); p.click('.s-foot .primary'); ok('  tercer toque: el ZIP', p.wait("__dl.some(n=>/zip$/.test(n))", 40), p.js("return __dl"))
                    p.js("history.back();return 1"); ok('  «atrás»: inicio, y ahora con su avión', p.wait("location.pathname==='/'&&document.querySelector('#go')&&document.querySelector('#go').textContent.trim()==='Continue'", 15), where(p))
                    p.click('#wall [data-t=trainer]'); nap(.7); p.click('#make'); p.wait(WS, 60); p.wait("plane.simple.state().stage===2&&plane.design().assist.type==='trainer'", 15); sv = p.js("return Object.values(JSON.parse(localStorage.getItem('mech3d.plane.saved')||'{}')).map(x=>[x.design.assist.type,x.stage])"); ok('  empezar otro: el primero queda guardado en su paso', ['biplane', 2] in sv, sv)
                ok('  sin errores propios', not mine_errors(p, True), mine_errors(p, True))
            finally: p.close()
        for a, to in [('/?ui=full', '/workshop?ui=full'), ('/avion', '/workshop'), ('/#community', '/workshop'), ('/my-planes', '/workshop'), ('/p/' + 'a' * 10, '/workshop'), ('/p/no-vale', '/')] if part == 2 else []:
            p = open_('about:blank', 1366, 768)
            try: p.ws.call('Page.navigate', url=U + a); ok(f'{a} lleva a {to}', p.wait(WS if to != '/' else READY, 60) and where(p).startswith(to), where(p))
            finally: p.close()
        if part == 3:
            p = open_(U + '/', 390, 844, {'plane.saved': SAVED})
            try:
                p.wait(READY, 30); p.click('#go'); p.wait(WS, 60); p.wait("plane.simple.state().stage===3", 15); s = st(p); ok('«Continue» abre ese avión en su paso', s == ['bush', 1200, 'foamboard', 3], s)
                p.js("history.back();return 1"); ok('«atrás»: el inicio', p.wait("location.pathname==='/'&&!!document.querySelector('#go')", 15), where(p))
                p.click('#top [data-com]'); p.wait(WS, 60); nap(1); ok('Comunidad desde el menú', where(p).startswith('/workshop'), where(p)); p.js("history.back();return 1"); ok('  «atrás»: el inicio, no un taller que nadie abrió', p.wait("location.pathname==='/'&&!!document.querySelector('#go')", 15), where(p))
                ok('sin errores propios', not mine_errors(p, True), mine_errors(p, True))
            finally: p.close()
    finally:
        for q in L: q.terminate()
        for q in L: q.wait(20)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    G = {'solo': solo, 'vuelve': vuelve, 'raro': raro, 'tallas': tallas, 'web': web, 'enlaces': lambda u: web(u, 2), 'seguir': lambda u: web(u, 3)}; do = sys.argv[1:] or list(G); U = serve.start() if set(do) - {'web', 'enlaces', 'seguir'} else ''
    for g in do: t = time.time(); print(g, flush=True); G[g](U); print(f'  ({time.time() - t:.0f} s)', flush=True)
    print(f'{good} bien, {len(bad)} mal', bad); sys.exit(bool(bad))
