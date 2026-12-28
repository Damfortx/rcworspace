"""Ataques vistos desde el navegador (un Chrome, alrededor de un minuto):  nice -n 15 .venv/bin/python build/comunidad/pruebas/test_ataque_ui.py [--root CARPETA]
Arranca la web en un puerto libre con aviones hostiles (los que el servidor deja pasar, llevados al extremo) y, en otra página, un servidor «tomado» que contesta con código en todos los campos."""
import copy
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else os.path.join(os.path.dirname(HERE), "obra")
TESTS = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..', 'docs/avion/tests'))
TMP = tempfile.mkdtemp(prefix="ataque-ui-")
sys.dont_write_bytecode = True
os.environ.update(MECH3D_DATA=TMP + "/data", MECH3D_STATS_KEY="prueba-local-prueba-local-prueba")
sys.path[:0] = [ROOT, TESTS]
from app import shared as S  # noqa: E402
from ui_cdp import Page  # noqa: E402

ok = bad = 0
X = '"><img src=x onerror="window.__xss=1"><script>window.__xss=1</script>'


def chk(c, t):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  ✗", t, flush=True)
    return c


def base(n):
    return json.load(open(f"{TESTS}/designs/{n}.json"))["designs"]["def"]


def edit(n, **kv):
    d = copy.deepcopy(base(n))
    for k, v in kv.items():
        o, *p = [d, *k.split("__")]
        for q in p[:-1]:
            o = o.setdefault(q, {})
        o[p[-1]] = v
    return d


HARD = {"Enorme": edit("triplane", wing__span=5000, wing2__span=5000, wing3__span=5000, wing__structure={"mode": "ribs", "wall": 0.2, "rib_spacing": 10, "rib_t": 0.1}, wing__root_chord=2000, wing__tip_chord=5, fuselage__length=5000,
                    cuts={"wing": [k * 60 for k in range(40)], "fuselage": [k * 120 for k in range(40)], "htail": [], "vtail": []}),
        "Diminuto": edit("trainer", wing__span=100, wing__root_chord=10, wing__tip_chord=5, fuselage__length=30, fuselage__width=5, fuselage__height=10, wing__x=-100000, htail__x=100000, print__bed=[50, 50, 50]),
        "Torcido": edit("biplane", wing__dihedral=90, wing__sweep=100000, wing__twist=100000, wing2__z=100000, vtail__sweep=-100000, wing__spars=[{"pos": -100000, "d": 60}] * 8, mass__target_g=100000),
        "Vacío": {"wing": {"span": 1000, "root_chord": 200}}}
ids = {n: json.loads(S.publish({"name": n if n != "Vacío" else "Pelado", "state": "idea", "design": d}, f"9.9.{k}.1"))["id"] for k, (n, d) in enumerate(HARD.items())}
S.flush()

port = next(p for p in range(8174, 8180) if socket.socket().connect_ex(("127.0.0.1", p)))
URL = f"http://127.0.0.1:{port}"
srv = subprocess.Popen([sys.executable, "-m", "app.public"], cwd=ROOT, env={**os.environ, "MECH3D_WORK": TMP + "/work", "MECH3D_TRUST_PROXY": "1", "PYTHONDONTWRITEBYTECODE": "1", "HOST": "127.0.0.1", "PORT": str(port)},
                       stdout=open(TMP + "/log.txt", "w"), stderr=subprocess.STDOUT)
p = None


def new(path, before=""):
    global p
    if p:
        p.close()
        p = None
    goto, Page.goto = Page.goto, lambda *_: None
    try:
        p = Page("", 390, 844, mobile=True, lang=None, ui=None)
    finally:
        Page.goto = goto
    if before:
        p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=before)
    p.goto(URL + path)


LOADED = "window.plane && window.plane.simple && window.shared && document.documentElement.classList.contains('s-ready')"
try:
    for _ in range(150):
        try:
            urllib.request.urlopen(URL + "/healthz", timeout=3)
            break
        except OSError:
            time.sleep(0.2)
    print("· un servidor que contesta código en todos los campos", flush=True)
    evil = {**base("trainer"), "name": X, "paint": {"c1": X, "c2": "url(//evil.com/x)", "c3": "red\" onload=\"window.__xss=1"}, "assist": {"type": X, "origin": X}}
    evil["wing"]["airfoil"] = X
    item = {"id": "a" * 10, "name": X, "nick": X, "state": X, "method": X, "type": X, "span": X, "at": X, "opens": X, "likes": X, "from": {"id": "b" * 10, "name": X}, "design": evil}
    items = [item, {**item, "id": X}, {**item, "id": "c" * 10, "design": X}, None, 5, {**item, "id": "d" * 10, "state": "constructor", "method": "__proto__", "from": X}]
    new("/workshop#community", "const F=window.fetch;window.fetch=(u,o)=>String(u).startsWith('/api/plane/shared')?Promise.resolve(new Response(JSON.stringify(%s),{status:200,headers:{'Content-Type':'application/json'}})):F(u,o);" % json.dumps({"items": items, "page": X, "more": X, "total": X}).replace("</", "<\\/"))
    chk(p.wait("document.querySelectorAll('#sh-page .sh-card[data-id] svg').length >= 1", 60), "la lista no sale")
    n = p.js("return document.querySelectorAll('#sh-page .sh-card[data-id]').length")
    chk(n == 3, f"salen las tres con dirección válida, sin romper la lista ({n})")
    p.js("document.querySelector('#sh-page .sh-card[data-id]').click(); await new Promise((r) => setTimeout(r, 900));")
    chk(p.js("return !!document.querySelector('#sh-det[open]')"), "la ficha se abre")
    r = p.js("return [window.__xss || 0, document.querySelectorAll('#sh-page img,#sh-page script,.sh-dlg img,.sh-dlg script').length, [...document.querySelectorAll('#sh-page *,.sh-dlg *')].filter((e) => [...e.attributes].some((a) => /^on/i.test(a.name) || /evil/.test(a.value))).length, document.querySelector('#sh-det h2').textContent.includes('<img')]")
    chk(r[:3] == [0, 0, 0] and r[3], f"todo entra como texto: {r}")
    p.js("document.querySelector('#sh-det .go').click(); await new Promise((r) => setTimeout(r, 3500));")
    r = p.js("return [window.__xss || 0, [...document.querySelectorAll('img')].filter((e) => e.getAttribute('src') === 'x').length, !!document.querySelector('.s-guest img')]")
    chk(r == [0, 0, False], f"y al abrirlo en el taller tampoco se ejecuta: {r}")
    print("· abrir los aviones más raros que el servidor admite", flush=True)
    for n, i in ids.items():
        t0 = time.time()
        new("/workshop#a=" + i)
        up = p.wait(LOADED + f" && (window.plane.live().assist || {{}}).origin === '{i}' || {LOADED} && window.plane.live().name === '{n if n != 'Vacío' else 'Pelado'}'", 50)
        chk(up, f"«{n}» no llega a abrirse")
        time.sleep(1.5)
        t1, lag = time.time(), p.js("const t = performance.now(); let m = 0, a = t; for (let k = 0; k < 40; k++) { await new Promise((r) => setTimeout(r, 25)); const b = performance.now(); m = Math.max(m, b - a); a = b; } return m")
        p.pump()
        E = [e for e in p.errors if not any(x in e for x in ("422", "400", "404", "429", "503", "favicon"))]
        chk(lag < 4000, f"«{n}» deja la página sin responder {lag:.0f} ms")
        chk(not E, f"«{n}» da errores: {E[:2]}")
        print(f"  {n}: abierto en {t1 - t0:.1f} s, parón más largo {lag:.0f} ms", flush=True)
finally:
    if p:
        p.close()
    srv.send_signal(signal.SIGTERM)
    srv.wait(20)
    log = open(TMP + "/log.txt").read()
    chk("Traceback" not in log, "el servidor falló: " + log[-400:])
    shutil.rmtree(TMP, ignore_errors=True)
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
