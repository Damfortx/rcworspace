"""El avión de dos cuerpos y los seis cuerpos nuevos, de punta a punta y como un visitante, en Chrome de verdad: portada → tamaño y material → cuerpo, tamaño y pintura →
bajar (el archivo entero, y se mira por dentro) → armar → servos → compras → bajar otra vez con los servos (sólo dos cuerpos) → balsa (que diga por qué no) → compartir y volver a abrir.
    nice -n 15 python3 docs/avion/tests/test_twin_visita.py [http://127.0.0.1:8540] [--shots CARPETA] [twin dos observer whale barrel old_glider duster tube_jet comunidad…] [print3d|foamboard] [aqui]
No arranca servidor (MECH3D_TRUST_PROXY=1). Un Chrome a la vez; cada recorrido, entre uno y tres minutos. «aqui»: las piezas se calculan en el navegador, no en el servidor. PC en español e impresora; teléfono en inglés y foamboard."""
import json, os, re, shutil, sys, tempfile, time, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402
from zip_piezas import piezas  # noqa: E402

A, SH = sys.argv[1:], None
if '--shots' in A: i = A.index('--shots'); SH = A[i + 1]; del A[i:i + 2]; os.makedirs(SH, exist_ok=True)
SRV = 'aqui' not in A; U = next((a for a in A if a.startswith('http')), 'http://127.0.0.1:8540').rstrip('/'); TMP = tempfile.mkdtemp(prefix='visita-')
DE = {'twin': 'twin_body', 'dos': 'trainer_low', 'observer': 'twin', 'whale': 'cargo', 'barrel': 'golden_racer', 'old_glider': 'glider', 'duster': 'trainer_low', 'tube_jet': 'jet_edf'}
HOW = [a for a in A if a in ('print3d', 'foamboard')] or ['print3d', 'foamboard']; WHO = [a for a in A if a in DE or a == 'comunidad'] or [*DE, 'comunidad']
ST = "window.plane&&plane.ready&&plane.ready()&&plane.simple&&document.documentElement.classList.contains('s-ready')"
CLIP = "window.__copied='';try{Object.defineProperty(navigator,'share',{value:undefined,configurable:true});Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.__copied=t}},configurable:true})}catch(e){}"
SAME = "const c=JSON.parse(JSON.stringify(plane.design()));delete c.balanceLab;delete c.build;const o=(v)=>Array.isArray(v)?v.map(o):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,o(v[k])])):v;return plane.method()+JSON.stringify(o(c))"
ES = re.compile(r'\b(el|los|las|una|cuerpo|izquierd[oa]|derech[oa]|pieza|pegar|tubo|batería|hélice|desde|avión)\b', re.I)
good, bad = 0, []


def ok(n, v, more=''):
    global good
    good += bool(v)
    if not v: bad.append(n)
    print('  bien ' if v else '  MAL  ', n, '' if v else str(more)[:600], flush=True); return bool(v)


def person(tel, lang):
    goto, Page.goto = Page.goto, lambda *_: None
    try: p = Page('', 390 if tel else 1366, 844 if tel else 820, mobile=tel, lang=lang, ui='simple')
    finally: Page.goto = goto
    p.dir = tempfile.mkdtemp(dir=TMP); p.ws.call('Browser.setDownloadBehavior', behavior='allow', downloadPath=p.dir); p.ws.call('Page.addScriptToEvaluateOnNewDocument', source=CLIP); p.tel, p.lang = tel, lang; return p


def go(p, path, cond, t=90): p.ws.call('Page.navigate', url=path if path.startswith('http') else U + path); time.sleep(.4); return p.wait(cond, t)
def tap(p, s, ms=500): p.reveal(s); p.js(f"const e=document.querySelector({json.dumps(s)});if(e)e.scrollIntoView({{block:'center',behavior:'instant'}});return 1"); time.sleep(.12); p.click(s); time.sleep(ms / 1000)
def text(p, s): return p.js(f"const e=document.querySelector({json.dumps(s)});return e?e.innerText:''") or ''
def shot(p, n): SH and p.shot(f'{SH}/{n}.png')
def shut(p): p.js("document.querySelectorAll('dialog[open]').forEach(e=>e.close());return 1"); time.sleep(.3)


def quiet(p, t):
    p.pump(); p.failed = [f for f in p.failed if not re.match('503 .*/(export|build)$', f)]      # (ordenador cargado: el servidor dice «ocupado» y la página vuelve a pedirlo sola)
    E = [e for e in p.errors if 'favicon' not in e and not ('503' in e and re.search('/(export|build)$', e))]; ok(f'{t}: consola limpia', not E and not p.failed, (E[:3], p.failed[:3])); p.errors.clear(); p.failed.clear()


def file(p, ext, t=600):
    t0 = time.time()
    while time.time() - t0 < t:
        L = [f for f in os.listdir(p.dir) if f.lower().endswith(ext)]
        if L and not [f for f in os.listdir(p.dir) if f.endswith('.crdownload')]:
            f = os.path.join(p.dir, max(L, key=lambda f: os.path.getmtime(os.path.join(p.dir, f)))); g = os.path.join(TMP, os.path.basename(f)); shutil.move(f, g); return g
        if p.js("return !!document.querySelector('.s-fail')"): return None
        q = 'document.querySelector(\'dialog[open] [data-a="%s"]\')' % ('server' if SRV else 'here')      # «¿Dónde calculamos este avión?»
        if p.js(f'return !!{q}'): p.click(q)
        time.sleep(.3)
    return None


def en(p, t, s):
    """nada en español en lo que se ve en inglés"""
    if p.lang == 'en': m = [l for l in s.splitlines() if len(ES.findall(l)) > 1]; ok(f'{t}: en inglés, sin restos de español', not m, m[:4])


def visita(who, how):
    typ, twin, tel = DE[who], who in ('twin', 'dos'), how == 'foamboard'; k = f'{who}_{how}'; print(f'== {k}', flush=True); p = person(tel, 'en' if tel else 'es')
    try:
        # --- portada: buscarlo en el muro, tamaño y material
        ok('la portada abre', go(p, '/' if tel else '/es', "document.querySelector('#go')&&typeof own!=='undefined'")); tap(p, '#more', 700)
        tap(p, f'#wall [data-t={typ}]', 1500); shot(p, k + '_1portada')
        if who == 'twin': ok('  dice cómo se llama y que es Beta', re.search('Twin-fuselage|dos cuerpos', text(p, '#nm')) and 'Beta' in text(p, '#mt'), (text(p, '#nm'), text(p, '#mt')))
        if not p.js("return document.documentElement.classList.contains('asking')"): tap(p, '#go')
        n = p.js("return document.querySelectorAll('#sizes button').length"); tap(p, f'#sizes button:nth-child({n})'); span = int(p.js("return document.querySelector('#sizes [aria-pressed=true]').dataset.z"))
        if who == 'twin': ok('  en balsa, apagado y dicho', p.js("return document.querySelector('[data-how=balsa]').disabled") and len(text(p, '[data-how=balsa] small')) > 5, text(p, '[data-how=balsa]'))
        tap(p, f'[data-how={how}]'); shot(p, k + '_2tamano'); tap(p, '#make', 0); ok('el taller abre', p.wait(ST, 90)); time.sleep(1.2)
        ok('  con lo elegido', p.js("const d=plane.design();return [d.assist.type,Math.round(d.wing.span),plane.method()]") == [typ, span, how], p.js("const d=plane.design();return [d.assist.type,d.wing.span,plane.method()]"))
        # --- cuerpo, pintura y tamaño
        tap(p, '#simple .s-tabs [data-v="1"]', 700)
        if who == 'dos':                                          # «Dos iguales» en otro avión; volver a uno lo deja como estaba
            uno = p.js(SAME); B = lambda v: f'#partes [data-set="bodies"][data-val="{v}"]'; tap(p, '#simple .ptile[data-part="fuselage"]', 600)
            for v in ('two', 'one', 'two'): p.wait('plane.parts.isOpen()&&!plane.parts.busy()', 90); tap(p, B(v), 900); p.wait('plane.ready()&&!plane.parts.busy()', 90); v == 'one' and ok('  volver a un cuerpo lo deja igual', p.js(SAME) == uno, [(a, b) for a, b in zip(re.split(r'(?=[,{])', uno), re.split(r'(?=[,{])', p.js(SAME))) if a != b][:5])
            shot(p, k + '_3cuerpo'); p.js("plane.parts.close();return 1"); time.sleep(.4)
        if not twin:
            tap(p, '#simple .ptile[data-part="fuselage"]', 600); p.wait("plane.parts.isOpen()&&!plane.parts.busy()", 90); tap(p, f'#partes [data-val="{who}"]', 900); p.wait('plane.ready()&&!plane.parts.busy()', 90); shot(p, k + '_3cuerpo')
            ok('  el cuerpo elegido queda puesto', p.js("return plane.design().fuselage.kind") == who, text(p, '.pwhy')); en(p, 'hoja de cuerpos', text(p, '#partes')); p.js("plane.parts.close();return 1"); time.sleep(.4)
        else: ok('  lleva dos cuerpos', p.js("return plane.design().fuselage.twin.on"))
        tap(p, '#simple .ptile[data-part="paint"]', 700); tap(p, '#partes [data-pal]:nth-of-type(4)', 500); tap(p, '#partes [data-scheme]:nth-of-type(3)', 500); col = p.js("return plane.design().paint"); p.js("plane.parts.close();return 1"); time.sleep(.4)
        w0 = p.js("return plane.design().wing.span"); p.js("const e=document.querySelector('#s-span');e.value=Math.max(+e.min,+e.value-60);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 1"); time.sleep(.6); p.wait('plane.ready()', 60); time.sleep(.6)
        ok('  tamaño cambiado y la pintura sigue', p.js("return plane.design().wing.span") < w0 and p.js("return plane.design().paint") == col); shot(p, k + '_4listo')
        W = p.js("return plane.warnings().filter(w=>w.lvl==='warn').map(w=>w.msg)"); print('       avisos:', W); en(p, 'paso 1', text(p, '#simple'))
        # --- bajar
        tap(p, '#simple .s-tabs [data-v="2"]', 900); ok('  todo cabe', how != 'print3d' or not p.js("return plane.stats().not_fitting"), p.js("return plane.pieces().filter(q=>!q.fits_bed)"))
        if tel: tap(p, '[data-s=how][data-v=pdf]', 500)
        p.wait("document.querySelector('.s-big b')", 120); num = int(re.sub(r'\D', '', text(p, '.s-big b') or '0') or 0); shot(p, k + '_5hacer'); en(p, 'paso 2', text(p, '#simple'))
        go_ = '#simple .s-foot [data-s=zip]' if how == 'print3d' else '#simple [data-s=pdf]'; t0 = time.time(); tap(p, go_, 200); f = file(p, '.zip' if how == 'print3d' else '.pdf')
        if ok(f'  baja {os.path.basename(f or "nada")}, {os.path.getsize(f) / 1e6 if f else 0:.1f} MB en {time.time() - t0:.0f} s', f, text(p, '.s-fail')): mira(p, f, num, twin)
        ok('  «Piezas descargadas» se queda puesto', p.wait("document.querySelector('.s-got')", 15))
        # --- armar
        tap(p, '#simple .s-tabs [data-v="3"]', 900); t3 = text(p, '#simple .s-body'); en(p, 'paso 3', t3); shot(p, k + '_6armar')
        if twin: ok('  avisa de las dos baterías y del motor parado', re.search('dos baterías|both batteries|two batteries', t3) and re.search('se para un motor|motor stops|motor quits', t3), t3)
        if how == 'print3d': tap(p, '#simple .s-foot [data-s=apart]', 1800); shot(p, k + '_7piezas'); tap(p, '#simple .s-foot [data-s=apart]', 500)
        else:
            tap(p, '#simple .s-foot [data-s=fold]', 500); ok('  «Armar» abre', p.wait("plane.fold&&plane.fold.state().open&&!plane.fold.state().loading", 180)); time.sleep(1.2); shot(p, k + '_7partes'); en(p, 'partes del armado', text(p, '#fd-parts'))
            r = p.js("const L=plane.fold.parts(),o=[];for(const b of L){plane.fold.block(b.id);await new Promise(r=>setTimeout(r,60));const s=plane.fold.state();o.push([b.name||b.id,s.total||s.steps||0])}return o"); ok(f'  se abren todas las partes ({len(r)})', r and len(r) > 3, r)
            p.js("plane.fold.showAll&&plane.fold.showParts(false);plane.fold.step(9999);return 1"); time.sleep(1.5); shot(p, k + '_7armado'); en(p, 'armado', text(p, '#fd-bottom')); p.js("plane.fold.close();return 1"); time.sleep(.6)
        # --- servos
        tap(p, '#simple [data-s=servos]', 600); p.wait("plane.radio.state().ready", 180); time.sleep(1.2); s = p.js("return [plane.radio.state().servos,plane.radio.warnings().filter(w=>w.level==='red').map(w=>w.code+' '+(w.text||w.msg||''))]"); shot(p, k + '_8servos')
        ok(f'  {s[0]} servos puestos y ningún aviso rojo', s[0] >= (5 if twin else 2) and not s[1], s); en(p, 'servos', p.js("return document.querySelector('#left').innerText")); p.js("plane.radio.close();return 1"); time.sleep(.7)
        # --- compras
        tap(p, '#simple [data-shop=open]' if p.js("return !!document.querySelector('#simple [data-shop=open]')") else '#simple [data-shop]', 700); b = p.js("return [...document.querySelectorAll('dialog[open] .sh-i,#simple .sh-i')].map(e=>e.innerText.replace(/\\n+/g,' · '))"); shot(p, k + '_9compras'); B = ' | '.join(b)
        ok(f'  compras: {len(b)} renglones', len(b) >= 5, B)
        if twin: ok('  dos motores, hélice inversa, dos baterías y cable', all(re.search(q, B, re.I) for q in (r'2 ?× ?\w*.*motor|motor.*2 ?×|2 ×', 'invers|reverse|CCW|counter', 'bater|battery', r'cable|wire|lead')), B)
        en(p, 'compras', '\n'.join(b)); shut(p)
        # --- con los servos puestos, otra vez el archivo
        if twin:
            tap(p, '#simple .s-tabs [data-v="2"]', 900); p.js("const e=document.querySelector('.s-got');return 1"); p.wait("document.querySelector('.s-big b')", 120); num = int(re.sub(r'\D', '', text(p, '.s-big b') or '0') or 0); tap(p, go_, 200); f = file(p, '.zip' if how == 'print3d' else '.pdf')
            if ok('  baja también con los servos puestos', f, text(p, '.s-fail')): mira(p, f, num, twin, True)      # (con servos hay más: bandejas, guías y tapas)
        # --- balsa: que lo diga bien
        tap(p, '#simple .s-tabs [data-v="1"]', 700); tap(p, '#simple [data-s=balsa]', 900); t = text(p, '#simple .s-body') + '\n' + p.js("return [...document.querySelectorAll('dialog[open]')].map(e=>e.innerText).join()"); shot(p, k + '_10balsa')
        sale = p.js("return plane.balsa.support().ok"); ok('  en balsa sale, o dice que no y por qué', (not twin and not re.search('no sale en balsa|be built in balsa yet', t)) if sale else re.search('dos cuerpos|two bodies' if twin else 'cuerpo tiene otra|body has a different|body is a different|cola|tail|motor|balsa', t), t[:500]); en(p, 'balsa', t); print('       ', ' / '.join(t.split('\n')[:40])[-420:]); shut(p)
        tap(p, f'#simple [data-s={how}]', 700); ok('  y se vuelve sin perder nada', p.js("return plane.method()") == how)
        # --- compartir y volver a abrir; recargar
        time.sleep(1); want = p.js(SAME); tap(p, '#b-share', 500); p.wait("!!document.querySelector('#h-compartir[open]')", 20); p.js("document.querySelector('#h-compartir [data-k=cp]').click();return 1"); p.wait('window.__copied', 20); u = p.js('return window.__copied'); ok(f'  el enlace mide {len(u or "")}', u and '#p=1.' in u and len(u) < 6000, u)
        go(p, '/workshop', ST); time.sleep(1); ok('  al recargar sigue igual', p.js(SAME) == want); quiet(p, k)
    finally: p.close()
    q = person(not tel, 'es' if tel else 'en')
    try:
        ok('otra persona abre el enlace', go(q, u, ST)); time.sleep(1.2); g = q.js(SAME); ok('  y ve el mismo avión', g == want, [(a, b) for a, b in zip(re.split(r'(?=[,{])', want), re.split(r'(?=[,{])', g)) if a != b][:4]); shot(q, k + '_11enlace'); quiet(q, k + ' enlace')
    finally: q.close()


def mira(p, f, num, twin, servos=False):      # (el servidor parte en «delante» y «detrás» los trozos de ala muy anchos: salen algunas piezas más de las que dice la página, también en los aviones de siempre; y los servos salen ya puestos, con sus bandejas, guías y tapas)
    if f.endswith('.zip'):
        z = zipfile.ZipFile(f); N = z.namelist(); S = piezas(z); q = sum(c for _, c, _ in S); ok(f'  {len(S)} piezas ({num} dice la página), ninguno vacío', num and 0 <= q - num <= 16 and all(b > 684 for _, _, b in S), (len(S), q, N[:80]))
        L = next((z.read(n).decode('utf-8', 'replace') for n in N if re.search('leeme|readme', n, re.I)), ''); ok('  con su LEEME', len(L) > 1500); SH and open(f'{SH}/leeme_{os.path.basename(f)}.txt', 'w').write(L)
        if twin: ok('  el LEEME habla de los dos cuerpos', re.search('dos cuerpos|segundo cuerpo|two bodies|both bodies', L, re.I), L[:400])
    else:
        b = open(f, 'rb').read(); ok(f'  PDF de {max(map(int, re.findall(rb"/Count (\d+)", b)) or [0])} páginas', b[:4] == b'%PDF' and b.rstrip().endswith(b'%%EOF')); SH and shutil.copy(f, f'{SH}/{os.path.basename(f)}')


def comunidad():
    """publicar uno de dos cuerpos en la Comunidad (la del servidor de pruebas), verlo en su tarjeta y abrirlo"""
    print('== comunidad'); p = person(False, 'es')
    try:
        d = json.load(open(HERE + '/designs/twin_body.json'))['designs']['def']
        go(p, '/workshop#new=twin_body', ST); time.sleep(1); tap(p, '#bar .mbtn', 400) if not p.js("const e=document.querySelector('#sh-menu');return !!(e&&e.getClientRects().length)") else None; tap(p, '#sh-menu', 1200); shot(p, 'com_1'); nm = f'Doble de prueba {int(time.time()) % 100000}'
        p.js(f"const i=document.querySelector('#sh-pub input[name=plane]');i.value={json.dumps(nm)};i.dispatchEvent(new Event('input',{{bubbles:true}}));return 1"); tap(p, '#sh-pub .go', 2000); L = json.load(urllib.request.urlopen(U + '/api/plane/shared?sort=new')); it = next((x for x in (L.get('items') or L.get('planes') or []) if x['name'] == nm), None)
        if not ok('se publica', it, str(L)[:400]): shot(p, 'com_mal'); return
        want = p.js("return JSON.stringify(plane.design().fuselage)"); shut(p); go(p, '/community', f"document.querySelector('.sh-card[data-id=\"{it['id']}\"]')", 60); time.sleep(1.2); shot(p, 'com_2')
        c = p.js(f"const e=document.querySelector('.sh-card[data-id=\"{it['id']}\"]');return [e.innerText,e.querySelectorAll('svg path').length]"); ok('  su tarjeta trae dibujo', c[1] > 3, c); tap(p, f'.sh-card[data-id="{it["id"]}"]', 900); shot(p, 'com_3'); quiet(p, 'comunidad')
    finally: p.close()
    q = person(True, 'en')
    try: go(q, f'/workshop#a={it["id"]}', ST); ok('  otra persona lo abre', q.wait(ST + "&&plane.design().fuselage.twin", 60)); time.sleep(.8); ok('  con el mismo cuerpo', q.js("return JSON.stringify(plane.design().fuselage)") == want); shot(q, 'com_4'); quiet(q, 'comunidad, el otro')
    finally: q.close()


try:
    for w in WHO:
        for h in (HOW if w != 'comunidad' else ['']):
            try: comunidad() if w == 'comunidad' else visita(w, h)
            except Exception as e: ok(f'{w} {h}: se corta', False, repr(e))
finally: shutil.rmtree(TMP, ignore_errors=True)
print(f'{good} bien, {len(bad)} mal', *bad, sep='\n  '); sys.exit(bool(bad))
