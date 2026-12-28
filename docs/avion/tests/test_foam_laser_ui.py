"""Prueba en la página del láser para foamboard (laserfoam.js), con Chrome sin ventana y como un visitante nuevo.
Uso: python3 docs/avion/tests/test_foam_laser_ui.py [URL] [--shots CARPETA] [prueba…]      (no arranca ningún servidor)
Pruebas: simple · movil · ingles · avanzado. Cada una abre un Chrome y tarda alrededor de un minuto.
motor (sólo si se pide, y contra la versión pública, http://127.0.0.1:PUERTO/workshop): los archivos hechos por Pyodide dentro del navegador, sin servidor."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402

args = sys.argv[1:]
SH = None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8227/avion")
WHAT = [a for a in args if not a.startswith("http")]
ok = bad = 0
p = None


def chk(c, msg):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  ✗", msg, flush=True)
    return bool(c)


js = lambda c: p.js(c if "return" in c else "return " + c)
txt = lambda: js("document.querySelector('#simple').innerText") or ""
LASER = '#simple [data-s="how"][data-v="laser"]'


def shot(n):
    if SH:
        time.sleep(0.5)
        p.shot(os.path.join(SH, n + ".png"))


def start(w=1280, h=720, lang="es"):
    global p
    p = Page(URL, w, h, mobile=w < 700, lang=lang, ui=None)
    chk(p.wait("window.plane && window.plane.simple && document.documentElement.classList.contains('s-ready')", 90), "la página no termina de cargar")
    time.sleep(0.6)
    js("""for (const q of document.querySelectorAll('dialog[open]')) q.close(); window.plane.gallery.close();
        window.__get = []; const f = window.fetch; window.fetch = async (u, o) => { const r = await f(u, o); if (String(u).includes('/laser/')) { const c = r.clone(), b = new Uint8Array(await c.arrayBuffer()); window.__get.push([String(u), r.status, b.length, String.fromCharCode(b[0], b[1]), o.body]); } return r; }; return 1""")
    p.wait("window.plane.ready()", 60)
    js("window.plane.method('foamboard'); window.plane.simple.stage(2); return 1")
    for _ in range(4):                                          # (a un visitante nuevo se le abre la galería un poco después)
        time.sleep(0.6)
        js("for (const q of document.querySelectorAll('dialog[open]')) q.close(); window.plane.gallery.close(); return 1")
    chk(p.wait("!!document.querySelector('" + LASER.replace('"', '\\"') + "')", 20), "no sale el botón «Cortar con láser»")


def pick():
    before = js("window.plane.design().foam.sheet.map(Math.round)")
    p.click(LASER)
    chk(p.wait("document.querySelector('#lf-machine') && document.querySelector('#simple .s-big b')", 60), "no sale el panel con sus trozos")
    return before


def got(n=1):
    p.wait(f"window.__get.length >= {n}", 60)
    return js("window.__get") or []


def simple():
    start()
    chk(js("document.querySelectorAll('#simple [data-s=how]').length") == 3 and not js("document.querySelector('#lf-machine')"), "sin elegir láser sólo hay un botón más")
    shot("1_sin_laser")
    before = pick()
    d = js("window.plane.design().foam.sheet.map(Math.round)")
    want = js(f"const m = await (window.M3D_I ? M3D_I('./laserfoam.js') : import(performance.getEntriesByType('resource').find((e) => e.name.includes('laserfoam.js')).name)); return m.tile({before}, [600, 400])[0]")
    chk(d == want != before, f"la plancha del diseño es el trozo: {before} → {d}, tenía que ser {want}")
    chk(js("document.querySelector('#s-board').value") == "x".join(map(str, before)), "«Plancha» sigue enseñando la que se compra")
    t = txt()
    for q in ("se prende", "PVC", "extintor", "Beta", "corta primero la prueba"):
        chk(q in t, f"falta «{q}» en el panel")
    shot("2_laser")
    js("document.querySelector('#simple .s-body').scrollTop = 1e5; return 1")
    shot("3_laser_abajo")
    p.click('#simple .s-foot [data-s="laser"]')
    g = got()
    chk(len(g) == 1 and g[0][1] == 200 and g[0][3] == "PK" and "/laser/foam/svg?kind=sheets" in g[0][0], f"el ZIP no baja: {[q[:4] for q in g]}")
    b = json.loads(g[0][4])["foam"]
    chk(b["laser"]["machine"] == "co2_60" and [round(v) for v in b["laser"]["board"]] == before and "coupon" not in b["laser"], "lo que se pide al servidor")
    chk(p.wait("document.querySelector('#simple .s-got [data-s=laser]')", 20), "al terminar, «Descargar otra vez» baja lo de láser")
    p.click('#simple [data-lf="test"]')
    g = got(2)
    chk(len(g) == 2 and g[1][1] == 200 and "kind=test" in g[1][0], "la prueba no baja")
    # respuestas de la prueba: escribir la medida y, sin salir del campo, tocar la letra
    p.click("#lf-row")
    p.type("96,5")
    p.click('#simple [data-lf="slot"][data-v="C"]')
    chk(p.wait("(document.querySelector('#simple .bal-ok') || {}).textContent", 5), "la respuesta no se guarda")
    chk(js("JSON.parse(localStorage['mech3d.plane.foamlaser']).coupons") == {"5": ["C", 96.5]}, "cupón guardado por grosor")
    # otra máquina: borra lo medido y rehace los trozos
    js("const s = document.querySelector('#lf-machine'); s.value = 'diode40'; s.dispatchEvent(new Event('change', { bubbles: true })); return 1")
    p.wait("window.plane.design().foam.sheet.every((v) => v <= 380) && document.querySelector('#simple .s-big b')", 40)
    chk(js("Math.max(...window.plane.design().foam.sheet)") <= 380 and "diodo" in txt() and not js("document.querySelector('#simple .bal-ok')"), "al cambiar de máquina")
    chk("casi nunca atraviesa" in txt(), "aviso de los láseres de diodo")
    # recargar: sigue en láser
    p.goto(URL)
    p.wait("document.querySelector('#lf-machine') && window.plane.ready() && document.querySelector('#simple .s-big b')", 60)
    time.sleep(0.6)
    chk(js("!!document.querySelector('#lf-machine') && window.plane.simple.state().how") == "laser", "al recargar sigue elegido")
    # dejarlo: vuelve la plancha de antes
    p.click('#simple [data-s="how"][data-v="pdf"]')
    time.sleep(0.5)
    chk(js("window.plane.design().foam.sheet.map(Math.round)") == before, "al dejar el láser vuelve tu plancha")
    chk(not js("document.querySelector('#lf-machine')"), "y se va el panel")


def movil():
    start(390, 844)
    shot("m1_sin_laser")
    pick()
    shot("m2_laser")
    wide = js("[...document.querySelectorAll('#simple *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1).map((e) => e.outerHTML.slice(0, 80)).slice(0, 4)")
    chk(not wide, f"se sale de la pantalla: {wide}")
    small = js("[...document.querySelectorAll('#simple .s-body button, #simple .s-body select, #simple .s-body input')].filter((e) => { const r = e.getBoundingClientRect(); return r.height && r.height < 40; }).map((e) => e.outerHTML.slice(0, 80))")
    chk(not small, f"botones pequeños para el dedo: {small}")
    for k in (1, 2, 3):
        js(f"const b = document.querySelector('#simple .s-body'); b.scrollTop = {k} * 330; scrollTo(0, {k} * 330); return 1")
        shot(f"m{2 + k}_laser")


def ingles():
    start(1280, 900, "en")
    pick()
    for a in ("colors", "more"):
        p.click(f'#simple [data-lf="{a}"]')
        time.sleep(0.3)
    time.sleep(1)
    t = txt()
    for q in ("Laser", "catches fire", "Never laser-cut PVC", "Cut the test piece first", "Download laser files", "half cut", "Bevels"):
        chk(q.lower() in t.lower(), f"en inglés falta «{q}»")
    es = [w for w in ("plancha", "láser", "corta ", "máquina", "trozo", "cúter", "espuma", "Necesitas") if w in t]
    chk(not es, f"queda español: {es}")
    shot("en1")
    js("document.querySelector('#simple .s-body').scrollTop = 1e5; return 1")
    shot("en2")


def avanzado():
    start(1440, 900)
    js("window.plane.simple.ui('full'); window.plane.stepId('foam-plans'); return 1")
    time.sleep(1.5)
    js("const b = document.querySelector('[data-lf=go]'); if (b) b.scrollIntoView({ block: 'center' }); return 1")
    chk(js("!!document.querySelector('[data-lf=go]')"), "botón en Avanzado")
    shot("a1")
    p.click("[data-lf=go]")
    chk(p.wait("document.documentElement.classList.contains('simple') && document.querySelector('#lf-machine')", 20), "lleva al panel del láser")
    shot("a2")


def motor():
    """Los tres archivos, calculados en el navegador, contra los del servidor: mismos nombres y mismas líneas."""
    import io
    import re
    import urllib.request
    import zipfile
    global p, URL
    keep, URL = URL, URL + "?engine=local"
    try:
        start()
        d = js("window.plane.design()")
        d["foam"] = {**d["foam"], "laser": {"machine": "co2_60", "board": [508, 762], "bevel": "channel", "coupon": ["D", 97.0]}}
        for path in ("svg?kind=sheets", "dxf?kind=sheets", "svg?kind=test"):
            url = f"/api/plane/laser/foam/{path}"
            p.js("""window.__r = null; const t = performance.now(); fetch(%s, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: %s }).then(async (r) => { const b = new Uint8Array(await r.arrayBuffer());
                let s = ''; for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192)); window.__r = { st: r.status, b: btoa(s), ms: Math.round(performance.now() - t) }; }).catch((e) => { window.__r = { st: 0, e: String(e) }; });""" % (json.dumps(url), json.dumps(json.dumps(d))))
            p.wait("window.__r", 180)
            q = js("window.__r") or {}
            by = (js("window.planeEngine.log.slice(-1)") or [{}])[0].get("by")
            if not chk(q.get("st") == 200 and by == "local", f"{path}: {q.get('st')} {q.get('e')} hecho por {by}"):
                continue
            import base64
            A = zipfile.ZipFile(io.BytesIO(base64.b64decode(q["b"])))
            rq = urllib.request.Request(re.match(r"https?://[^/]+", URL)[0] + url, json.dumps(d).encode(), {"Content-Type": "application/json", "X-Lang": "es"})
            B = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(rq, timeout=120).read()))
            same = sum(A.read(n) == B.read(n) for n in A.namelist() if n in B.namelist())
            chk(sorted(A.namelist()) == sorted(B.namelist()), f"{path}: archivos {A.namelist()[:4]} {B.namelist()[:4]}")
            print(f"  {path}: {q['ms']} ms en el navegador; {same} de {len(A.namelist())} archivos idénticos a los del servidor", flush=True)
    finally:
        URL = keep


for f in (simple, movil, ingles, avanzado, motor):
    if WHAT and f.__name__ not in WHAT or not WHAT and f is motor:
        continue
    t0 = time.time()
    try:
        f()
        e = [x for x in p.errors if "favicon" not in x]
        chk(not e and not p.failed, f"consola: {e[:3]} {p.failed[:3]}")
    except Exception as e:                                      # noqa: BLE001
        chk(False, f"{f.__name__}: {type(e).__name__}: {str(e)[:300]}")
        shot(f.__name__ + "_error")
    finally:
        if p:
            p.close()
            p = None
    print(f"{f.__name__}: {time.time() - t0:.0f} s", flush=True)
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
