"""El recorrido entero de una persona, con la web pública de verdad y cloudflare_sim.py delante, en un teléfono (390 × 844) y con archivos que llegan al disco.
    nice -n 15 python3 docs/avion/tests/test_recorrido.py [--puertos 8206,8207] [--shots CARPETA] [parte…]
Partes: nuevo (elegir → tamaño y material → bajar, en impresora 3D, foamboard y balsa; se cuentan los toques) · manana (volver otro día y seguir) · comunidad (publicar, abrir otro, mi versión, volver)
        viejos (enlaces de antes) · avanzado · sinjs · lenta (teléfono con mala señal). Un Chrome a la vez; cada parte, alrededor de un minuto. Arranca y cierra sus servidores."""
import json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '../../..'))
sys.dont_write_bytecode = True; sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402
from zip_piezas import piezas  # noqa: E402

args, SH, PORTS = sys.argv[1:], None, '8206,8207'
for k in ('--shots', '--puertos'):
    if k in args:
        i = args.index(k); v = args[i + 1]; del args[i:i + 2]
        if k == '--shots': SH = v; os.makedirs(SH, exist_ok=True)
        else: PORTS = v
WEB, CF = PORTS.split(','); U = f'http://127.0.0.1:{CF}'; TMP = tempfile.mkdtemp(prefix='recorrido-')
good, bad = 0, []
ST = "window.plane&&window.plane.ready&&window.plane.ready()&&window.plane.simple&&document.documentElement.classList.contains('s-ready')"
HOME = "/^\\/(es)?$/.test(location.pathname)&&!!document.querySelector('#go')&&typeof own!=='undefined'"
NOW = "const d=plane.design(),s=plane.simple.state();return [(d.assist||{}).type,Math.round(d.wing.span),plane.method(),s.stage]"


def ok(name, v, more=''):
    global good
    good += bool(v)
    if not v: bad.append(name)
    print('  bien ' if v else '  MAL  ', name, '' if v else str(more)[:500], flush=True)
    return bool(v)


def person(w=390, h=844, lang=None, ui=None, region='en-US', init=''):
    """alguien que llega por primera vez; lo que baje queda en su carpeta"""
    goto, Page.goto = Page.goto, lambda *_: None
    try: p = Page('', w, h, mobile=w < 900, lang=lang, ui=ui)
    finally: Page.goto = goto
    p.dir = tempfile.mkdtemp(dir=TMP); p.taps = []; p.ws.call('Browser.setDownloadBehavior', behavior='allow', downloadPath=p.dir)
    p.ws.call('Network.setUserAgentOverride', userAgent=f"Mozilla/5.0 ({'Linux; Android 14; Pixel 8' if w < 900 else 'X11; Linux x86_64'}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 {'Mobile ' if w < 900 else ''}Safari/537.36", acceptLanguage=region)
    if init: p.ws.call('Page.addScriptToEvaluateOnNewDocument', source=init)
    return p


def go(p, path, cond=None, t=60): p.ws.call('Page.navigate', url=U + path); time.sleep(.3); return p.wait(cond or HOME, t)
def back(p, cond=HOME, t=20):
    p.js("setTimeout(()=>history.back(),0);return 1"); time.sleep(.3); r = p.wait(cond, t); time.sleep(.6)      # (el navegador todavía está poniendo la página donde estaba)
    return r
def tap(p, sel, ms=450): p.reveal(sel); p.js(f"const e=document.querySelector({json.dumps(sel)});if(e){{const b=e.getBoundingClientRect();if(b.top<0||b.bottom>innerHeight)e.scrollIntoView({{block:'center',behavior:'instant'}})}}return 1"); time.sleep(.1); p.click(sel); p.taps.append(sel); time.sleep(ms / 1000)
def where(p): return p.js("return location.pathname+location.search+location.hash")
def text(p, s): return p.js(f"const e=document.querySelector({json.dumps(s)});return e?e.innerText:''") or ''
def shot(p, n):
    try: SH and p.shot(os.path.join(SH, n + '.png'))
    except KeyError: pass                                        # (justo entre dos páginas)


def quiet(p, t):
    p.pump(); E = [e for e in p.errors if 'cloudflareinsights' not in e and 'favicon' not in e]
    ok(f'{t}: consola limpia', not E and not p.failed, (E[:3], p.failed[:3])); p.errors.clear(); p.failed.clear()


def file(p, ext, t=60):
    """el archivo entero en el disco"""
    t0 = time.time()
    while time.time() - t0 < t:
        L = [f for f in os.listdir(p.dir) if f.lower().endswith(ext)]
        if L and not [f for f in os.listdir(p.dir) if f.endswith('.crdownload')]: return os.path.join(p.dir, max(L, key=lambda f: os.path.getmtime(os.path.join(p.dir, f))))
        p.pump(); time.sleep(.2)
    return None


def covered(p):
    """botones del pie que un aviso o una tarjeta tape"""
    return p.js("return [...document.querySelectorAll('#simple .s-foot button')].filter(e=>{const b=e.getBoundingClientRect();if(!b.width)return false;const t=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);return !(t&&(t===e||e.contains(t)))}).map(e=>e.innerText)")


def start():
    env = {**{k: v for k, v in os.environ.items() if not k.startswith('MECH3D_')}, 'PYTHONDONTWRITEBYTECODE': '1', 'HOST': '127.0.0.1', 'PORT': WEB, 'MECH3D_WORK': TMP + '/w', 'MECH3D_DATA': TMP + '/d', 'MECH3D_STATS_KEY': 'prueba-local-prueba-local-prueba', 'MECH3D_TRUST_PROXY': '1'}
    log = open(TMP + '/log', 'a'); return subprocess.Popen(['nice', '-n', '15', ROOT + '/.venv/bin/python', '-m', 'app.public'], cwd=ROOT, env=env, stdout=log, stderr=log)


def up():
    for _i in range(200):
        try: urllib.request.urlopen(U + '/healthz', timeout=2); return
        except Exception: time.sleep(.3)
    raise SystemExit(open(TMP + '/log').read()[-2000:])


def restart(): L[0].terminate(); L[0].wait(20); L[0] = start(); up()


def nuevo():
    for how, typ, foot, ext, most in [('print3d', None, '#simple .s-foot [data-s="zip"]', '.zip', 3), ('foamboard', None, '#simple .s-body [data-s="pdf"]', '.pdf', 4), ('balsa', 'trainer', '#simple [data-s="balzip"]', '.zip', 5)]:
        p = person()
        try:
            go(p, '/'); shot(p, f'{how}_1'); typ and tap(p, f'#rack [data-t={typ}]')
            tap(p, '#go'); shot(p, f'{how}_2')
            if how != 'print3d': tap(p, f'[data-how={how}]')
            tap(p, '#make', 0); ok(f'{how}: el taller abre', p.wait(ST + '&&plane.simple.state().stage===2', 60)); s = p.js(NOW); ok('  lo elegido, en el paso 2 y sin ventanas en medio', s == [typ or 'biplane', 1000, how, 2] and not p.js("return !!document.querySelector('dialog[open]')"), s)
            if how == 'balsa': p.wait("plane.balsa.state().ready", 60)
            p.wait(f"document.querySelector({json.dumps(foot)})&&!document.querySelector({json.dumps(foot)}).disabled", 30); time.sleep(.8); shot(p, f'{how}_3'); how == 'foamboard' and ok('  el PDF, a la vista sin bajar', p.js(f"const b=document.querySelector({json.dumps(foot)}).getBoundingClientRect();return b.top>0&&b.bottom<=document.querySelector('#simple .s-foot').getBoundingClientRect().top")); tap(p, foot, 300); f = file(p, ext)
            ok(f'  {len(p.taps)} toques hasta el archivo (tope {most}): {os.path.basename(f or "nada")}, {os.path.getsize(f) / 1e6 if f else 0:.1f} MB', f and len(p.taps) <= most, p.js("return [plane.simple.state(),[...document.querySelectorAll('.toast')].map(e=>e.innerText)]"))
            if f: ok('  se abre y trae lo que dice', (len(piezas(zipfile.ZipFile(f))) > 20 if how == 'print3d' else len(zipfile.ZipFile(f).namelist()) > 5) if ext == '.zip' else open(f, 'rb').read(4) == b'%PDF', ext == '.zip' and zipfile.ZipFile(f).namelist()[:9])
            log = p.js("return (window.planeEngine&&planeEngine.log||[]).filter(e=>!['ready','memory'].includes(e.by)).map(e=>[e.path,e.by,e.error||''])"); ok('  todo salió de lo ya hecho: el servidor no calculó nada', not log, log)
            ok('  «You have your…» se queda puesto', p.wait("document.querySelector('.s-got')", 10)); time.sleep(1); ok('  ningún aviso tapa los botones', not covered(p), covered(p)); shot(p, f'{how}_4'); quiet(p, how)
            ok('  «atrás» vuelve al inicio, ya con su avión', back(p) and text(p, '#go').strip() == 'Continue', where(p)); shot(p, f'{how}_5')
        finally: p.close()


def manana():
    p = person()
    try:
        go(p, '/'); tap(p, '#go'); tap(p, '#sizes button:nth-child(3)'); tap(p, '[data-how=foamboard]'); tap(p, '#make', 0); p.wait(ST, 60); time.sleep(.8)
        p.js("plane.set('wing.dihedral',6);return 1"); time.sleep(1); tap(p, '#simple .s-tabs [data-v="3"]', 900); s = p.js(NOW); d = p.js("return JSON.stringify(plane.design())"); ok('sigue hasta armarlo', s == ['biplane', 1250, 'foamboard', 3], s)
        p.ws.call('Page.navigate', url='about:blank'); time.sleep(.4); go(p, '/'); ok('al día siguiente: «Continue», su avión y su paso', text(p, '#go').strip() == 'Continue' and text(p, '#rail .on') == 'Build it' and '125 cm' in text(p, '#mt'), (text(p, '#go'), text(p, '#rail'), text(p, '#mt'))); shot(p, 'manana')
        tap(p, '#go', 0); p.wait(ST, 60); time.sleep(.6); ok('  y el taller sigue donde estaba, idéntico', p.js(NOW) == s and p.js("return JSON.stringify(plane.design())") == d, p.js(NOW)); ok('  sin ventanas', not p.js("return !!document.querySelector('dialog[open]')"))
        back(p); tap(p, '#wall [data-t=trainer]', 900); tap(p, '[data-how=print3d]'); tap(p, '#make', 0); p.wait(ST + "&&plane.design().assist.type==='trainer'", 60); time.sleep(.6); back(p); time.sleep(.4)
        ok('empieza otro: el primero sigue en el inicio, en su paso', 'step 3' in text(p, '#bays') and '125 cm' in text(p, '#bays'), text(p, '#bays')); tap(p, '#bays a', 0); p.wait(ST + "&&plane.design().assist.type==='biplane'", 60); time.sleep(.6); ok('  y se abre igual que se dejó', p.js(NOW) == s and p.js("return plane.design().wing.dihedral") == 6, p.js(NOW))
        back(p); tap(p, '#bays a', 0); p.wait(ST + "&&plane.design().assist.type==='trainer'", 60); time.sleep(.8); ok('  y el de impresora 3D sigue siendo de impresora, aunque el último fuera de foamboard', p.js(NOW)[2] == 'print3d', p.js(NOW))
        go(p, '/my-planes', "document.querySelectorAll('#sh-page .sh-row').length"); time.sleep(.5); ok('  Mis aviones enseña los mismos dos que cuenta el inicio', p.js("return document.querySelectorAll('#sh-page .sh-row').length") == 2 and text(p, '#sh-page').count('3D print') == 1, text(p, '#sh-page')); quiet(p, 'mañana')
    finally: p.close()


def comunidad():
    d = json.load(open(HERE + '/designs/trainer.json'))['designs']['def']; d = {**d, 'name': 'Lake Hopper', 'wing': {**d['wing'], 'dihedral': 9}, 'assist': {**d['assist'], 'auto': {**d['assist']['auto'], 'wing': False}}}
    rq = urllib.request.Request(U + '/api/plane/shared', json.dumps({'name': 'Lake Hopper', 'nick': 'Ana', 'state': 'idea', 'design': d}).encode(), {'Content-Type': 'application/json', 'X-Real-IP': '10.9.8.7'}); other = json.load(urllib.request.urlopen(rq))['id']
    f = f'{TMP}/d/shared/p/{other}.json'; o = json.load(open(f)) if os.path.exists(f) else None; X = 'Lake Hopper'
    if ok('el avión queda en el disco', o): o['name'] = X = 'Lake <img src=x onerror=MAL=1>'; json.dump(o, open(f, 'w')); restart()      # un nombre malo metido a mano: publicarlo no se deja (422)
    p = person()
    try:
        go(p, '/'); p.wait("document.querySelector('#shared a[href*=\"#a=\"]')", 15); ok('el inicio enseña el de otra persona como texto', X in text(p, '#shared') and not p.js("return window.MAL||document.querySelector('#shared img')"), text(p, '#shared'))
        tap(p, '#go'); tap(p, '#make', 0); p.wait(ST, 60); time.sleep(.8); p.js("plane.set('wing.dihedral',3);return 1"); time.sleep(.8)
        tap(p, '#bar .mbtn'); tap(p, '#sh-menu', 900); shot(p, 'com_1')
        p.js("const i=document.querySelector('#sh-pub input[name=plane]');i.value='My first biplane';i.dispatchEvent(new Event('input',{bubbles:true}));return 1"); tap(p, '#sh-pub .go', 1500); ok('publicar el mío', 'My first biplane' in urllib.request.urlopen(U + '/api/plane/shared?sort=new').read().decode()); shot(p, 'com_2')
        p.js("document.querySelectorAll('dialog[open]').forEach(e=>e.close());return 1"); time.sleep(.3); mine = p.js(NOW); tap(p, '#sh-tabs [data-tab=com]', 900); ok('en la Comunidad se ven los dos', p.js("return document.querySelectorAll('#sh-page .sh-card[data-id]').length") == 2); shot(p, 'com_3')
        tap(p, f'#sh-page .sh-card[data-id="{other}"]', 700); tap(p, '#sh-det .go', 900); p.wait("document.querySelector('.s-guest')", 20); time.sleep(.8); ok('abrir el de otra persona', p.js("return plane.design().wing.dihedral") == 9 and p.js(NOW)[0] == 'trainer'); shot(p, 'com_4')
        ok('  en el inicio sigue saliendo el mío, no el ajeno', go(p, '/') and 'biplane' in text(p, '#h1').lower(), text(p, '#h1')); go(p, '/workshop', ST); time.sleep(.6)
        if p.js("return !!document.querySelector('.s-guest')"):
            tap(p, '.s-guest [data-s=mine]', 1200); ok('volver al mío: igual que estaba', p.js(NOW)[:3] == mine[:3] and p.js("return plane.design().wing.dihedral") == 3, p.js(NOW))
        else: ok('al volver al taller sigue la franja del avión ajeno', False)
        go(p, '/community', "document.querySelector('#sh-page')&&!document.querySelector('#sh-page').hidden"); p.wait(f"document.querySelector('.sh-card[data-id=\"{other}\"]')", 15); time.sleep(.6); tap(p, f'#sh-page .sh-card[data-id="{other}"]', 700); tap(p, '#sh-det .go', 900); p.wait("document.querySelector('.s-guest')", 20); time.sleep(.8)
        tap(p, '.s-guest [data-s=keep]', 1200); ok('hacer mi versión: queda como mía y el mío, guardado', p.js("return plane.design().wing.dihedral") == 9 and not p.js("return !!document.querySelector('.s-guest')") and p.js("return Object.values(JSON.parse(localStorage.getItem('mech3d.plane.saved')||'{}')).some(x=>x.design.wing.dihedral===3)"))
        go(p, '/'); time.sleep(.3); ok('  el inicio cuenta los dos', p.js("return own.length") == 2, p.js("return own.map(x=>x.n)")); shot(p, 'com_5')
        tap(p, '#top [data-com]', 0); p.wait("document.querySelector('#sh-page')&&!document.querySelector('#sh-page').hidden", 60); time.sleep(.6); ok('Comunidad desde el inicio y «atrás»: el inicio', back(p), where(p)); ok('  nada del nombre ajeno se ejecutó', not p.js("return window.MAL")); quiet(p, 'comunidad')
    finally: p.close()


def viejos():
    link = subprocess.run(['node', '--no-warnings', '--input-type=module', '-e', f"import fs from 'fs';const {{encode}}=await import('{ROOT}/app/static/plane/share.js');const d=JSON.parse(fs.readFileSync('{HERE}/designs/seaplane.json')).designs.def;d.wing.dihedral=7;d.assist.auto.wing=false;console.log('#p='+await encode(d))"], capture_output=True, text=True, check=True).stdout.strip()
    for a in ('/', '/workshop', '/avion', '/?lang=es', '/?ui=simple&lang=en&s=2'):
        p = person()
        try: go(p, a + link, ST); time.sleep(.6); ok(f'{a}#p=… abre ese avión' + (' en el paso 2' if 's=2' in a else ''), p.js("return [plane.design().assist.type,plane.design().wing.dihedral]") == ['seaplane', 7] and not p.js("return !!document.querySelector('dialog[open]')") and p.js(NOW)[3] == (2 if 's=2' in a else 1) and (p.js("return document.documentElement.lang") == ('es' if 'es' in a.split('#')[0] and 'lang=es' in a else 'en')), (where(p), p.js(NOW), p.js("return document.documentElement.lang"))); quiet(p, a)
        finally: p.close()


def avanzado():
    p = person(1366, 768)
    try:
        go(p, '/'); p.js("const a=document.querySelector('a[href=\"/workshop?ui=full\"]');a.scrollIntoView({block:'center'});return 1"); tap(p, 'a[href="/workshop?ui=full"]', 0); ok('«Advanced workshop» del pie', p.wait("window.plane&&plane.ready()&&plane.simple&&!document.documentElement.classList.contains('simple')", 60) and where(p).startswith('/workshop'), where(p)); time.sleep(.8)
        ok('  salen los pasos de siempre', p.js("return document.querySelectorAll('#steps button').length") >= 5); shot(p, 'avanzado_1'); p.js("document.querySelectorAll('dialog[open]').forEach(e=>e.close());return 1")
        go(p, '/'); p.js("window.scrollTo(0,0);return 1"); first = p.js("return !own.length"); tap(p, '#go' if first else '#wall [data-t=trainer]', 900); tap(p, '#make', 0); p.wait("window.plane&&plane.ready()&&plane.simple&&plane.stepId", 60); time.sleep(1); ok('  y del inicio va a la pantalla de imprimir de Avanzado', p.js("return plane.stepId()") == 'print' and not p.js("return !!document.querySelector('dialog[open]')"), p.js("return plane.stepId()")); shot(p, 'avanzado_2')
        tap(p, '#b-export-top', 300); f = file(p, '.zip'); ok('  y baja el ZIP', f); tap(p, '#bar .mbtn'); tap(p, '#bar .m-home', 0); ok('  ☰ → «Home page» vuelve al inicio', p.wait(HOME, 15), where(p)); quiet(p, 'avanzado')
    finally: p.close()


def sinjs():
    p = person()
    try:
        p.ws.call('Emulation.setScriptExecutionDisabled', value=True)
        for a, want in (('/', ['Build your own', 'biplane']), ('/es', ['avión'])):
            p.ws.call('Page.navigate', url=U + a); time.sleep(1.5); shot(p, 'sinjs' + a.replace('/', '_')); p.ws.call('DOM.enable'); root = p.ws.call('DOM.getDocument', depth=-1)['result']['root']; h = p.ws.call('DOM.getOuterHTML', nodeId=root['nodeId'])['result']['outerHTML']
            vis = p.ws.call('Accessibility.getFullAXTree')['result']['nodes']; names = [(n.get('role', {}).get('value'), (n.get('name') or {}).get('value', '')) for n in vis if not n.get('ignored')]; T = ' '.join(x for _, x in names)
            ok(f'{a} sin JavaScript: se lee', all(w.lower() in T.lower() for w in want), T[:300]); L = [m for m in re.findall(r'<a[^>]+href="([^"]+)"', h)]; ok('  y tiene enlaces de verdad', any(x.startswith('/workshop') for x in L), L[:12])
            ok('  avisa de que el taller necesita JavaScript', any('JavaScript' in x for _, x in names), T[:300])
        p.ws.call('Page.navigate', url=U + '/workshop'); time.sleep(1.5); shot(p, 'sinjs_workshop'); vis = p.ws.call('Accessibility.getFullAXTree')['result']['nodes']; T = ' '.join((n.get('name') or {}).get('value', '') for n in vis if not n.get('ignored')); ok('/workshop sin JavaScript lo dice, no se queda «cargando»', 'JavaScript' in T, T[:200])
    finally: p.close()


def lenta():
    """3G mala: 400 ms de ida y vuelta y 50 KB/s; el PC, cuatro veces más lento"""
    p = person()
    try:
        p.ws.call('Network.emulateNetworkConditions', offline=False, latency=400, downloadThroughput=50 * 1024, uploadThroughput=25 * 1024); p.ws.call('Emulation.setCPUThrottlingRate', rate=4); t0 = time.time()
        go(p, '/', "document.querySelector('#go')&&typeof own!=='undefined'"); t1 = time.time() - t0; fp = p.js("await new Promise(r=>setTimeout(r,200));return Math.round((performance.getEntriesByName('first-contentful-paint')[0]||{}).startTime||0)"); ok(f'inicio con mala señal: primer dibujo {fp / 1000:.1f} s, se puede tocar a los {t1:.1f} s', fp < 3500 and t1 < 5, (fp, t1))
        kb = p.js("return (performance.getEntriesByType('navigation')[0].transferSize+performance.getEntriesByType('resource').filter(r=>r.responseEnd<=" + str(fp) + ").reduce((a,r)=>a+r.transferSize,0))/1024"); ok(f'  {kb:.0f} KB hasta entonces, con el HTML sin comprimir por cloudflare_sim (tope 150)', kb < 150)
        shot(p, 'lenta_1'); tap(p, '#go'); t0 = time.time(); tap(p, '#make', 0); time.sleep(1.5); shot(p, 'lenta_2'); p.wait(ST + '&&plane.simple.state().stage===2', 120); ok(f'  del toque al paso 2 listo: {time.time() - t0:.0f} s', p.js(NOW)[:3] == ['biplane', 1000, 'print3d'], p.js(NOW))
        p.wait("document.querySelector('#simple .s-foot [data-s=\"zip\"]')&&!document.querySelector('#simple .s-foot [data-s=\"zip\"]').disabled", 60); t0 = time.time(); tap(p, '#simple .s-foot [data-s="zip"]', 1500); shot(p, 'lenta_3'); f = file(p, '.zip', 150); ok(f'  el ZIP llega en {time.time() - t0:.0f} s', f, p.js("return [...document.querySelectorAll('.toast,.s-fail')].map(e=>e.innerText)")); quiet(p, 'lenta')
    finally: p.close()
    p = person()
    try:                                                         # impaciente: toca «Build this one» y «Get the parts» en cuanto se ven, y se corta la red al llegar
        go(p, '/'); tap(p, '#go'); p.ws.call('Network.emulateNetworkConditions', offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1); p.js("history.back();return 1"); time.sleep(.5); ok('sin red, el inicio sigue respondiendo', p.js("return !!document.querySelector('#go').offsetParent"))
    finally: p.close()


if __name__ == '__main__':
    P = {k: globals()[k] for k in ('nuevo', 'manana', 'comunidad', 'viejos', 'avanzado', 'sinjs', 'lenta')}
    L = [start(), subprocess.Popen([sys.executable, HERE + '/cloudflare_sim.py', WEB, CF])]
    try:
        up()
        for k in args or P:
            t = time.time(); print(k, flush=True)
            try: P[k]()
            except Exception as e: ok(f'{k}: se cortó', False, repr(e))  # noqa: BLE001
            print(f'  ({time.time() - t:.0f} s)', flush=True)
        ok('el servidor no se quejó de nada', not re.search(r'Traceback|Exception', open(TMP + '/log').read()), open(TMP + '/log').read()[-900:])
    finally:
        for q in L: q.terminate()
        for q in L: q.wait(20)
        shutil.rmtree(TMP, ignore_errors=True)
    print(f'{good} bien, {len(bad)} mal', bad); sys.exit(bool(bad))
