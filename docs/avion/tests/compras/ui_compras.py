"""«Lista de compra» en la página pública de verdad (Chrome sin ventana): qué se baja y cuándo, que lo que se ve es lo que da la cuenta, los dos idiomas, sin conexión y con equipo propio.
  python ui_compras.py [--raiz CARPETA] [--puerto 8450] [--fotos CARPETA]        (unos dos minutos; arranca y cierra su propio servidor)
Las 333 listas las recorre listas.mjs; aquí, seis aviones distintos."""
import json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.request

sys.dont_write_bytecode = True
A = sys.argv[1:]


def opt(k, d=""):
    return A[A.index(k) + 1] if k in A else d


ROOT, PORT, FOTOS = os.path.abspath(opt("--raiz", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../.."))), int(opt("--puerto", "8450")), opt("--fotos")
sys.path.insert(0, os.path.join(ROOT, "docs/avion/tests"))
from ui_cdp import Page  # noqa: E402
U, TMP, mal, bien = f"http://127.0.0.1:{PORT}", tempfile.mkdtemp(prefix="mech3d-compras-"), [], 0
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))


def chk(c, m):
    global bien
    bien += bool(c)
    if not c:
        mal.append(m)
    print("  bien " if c else "  MAL  ", m, flush=True)


with socket.socket() as q:
    if q.connect_ex(("127.0.0.1", PORT)) == 0:
        sys.exit(f"el puerto {PORT} está ocupado: --puerto otro")
py = os.path.join(ROOT, ".venv/bin/python")
srv = subprocess.Popen(["nice", "-n", "15", py if os.path.exists(py) else sys.executable, "-m", "app.public"], cwd=ROOT, stdout=open(TMP + "/srv.log", "w"), stderr=subprocess.STDOUT, start_new_session=True,
                       env={**os.environ, "PORT": str(PORT), "HOST": "127.0.0.1", "MECH3D_READY": "0", "MECH3D_WORK": TMP + "/w", "MECH3D_DATA": TMP + "/data", "PYTHONDONTWRITEBYTECODE": "1"})
p = None
SOLO = ("shop_motor.js", "tengo_calc.js", "tengo_data.js")
BAJA = "return performance.getEntriesByType('resource').map(e=>[e.name.split('/').pop().split('?')[0].replace(/^[0-9a-f]{12}\\./,''),e.encodedBodySize]).filter(e=>/shop|tengo_/.test(e[0]))"


def abre(tipo, span, extra=""):
    p.ws.call("Page.navigate", url="about:blank")
    p.ws.call("Page.navigate", url=f"{U}/workshop#new={tipo}&span={span}{extra}")
    if not p.wait("window.plane&&plane.ready&&plane.ready()&&plane.simple&&plane.simple.stage&&window.shop", 90):
        raise RuntimeError(f"{tipo}: el taller no abre")
    p.wait(f"(plane.design().assist||{{}}).type==='{tipo}'", 15)
    time.sleep(.6)


def foto(n):
    if FOTOS:
        os.makedirs(FOTOS, exist_ok=True)
        p.shot(os.path.join(FOTOS, n + ".png"))


def paso(n):
    p.js(f"document.querySelector(\".s-tabs [data-v='{n}']\").click();return 1")


try:
    for _ in range(240):
        try:
            urllib.request.urlopen(U + "/workshop", timeout=5).read()
            break
        except OSError:
            time.sleep(.5)
    p = Page("about:blank", 390, 844, mobile=True, lang="es", ui=None)
    abre("trainer", 1000)
    paso(2)
    time.sleep(1)
    B = {n for n, _ in p.js(BAJA)}
    chk(not B & {"shop_motor.js", "tengo_calc.js", "tengo_data.js"}, f"una visita normal (avión y paso 2) no baja la cuenta de los motores: {sorted(B)}")
    # sin conexión justo al abrir: lo dice, no enseña ningún motor y se puede reintentar
    p.ws.call("Network.setBlockedURLs", urls=["*shop_motor.js*"])
    p.js("shop.open();return 1")
    chk(p.wait("document.querySelector('#shop .sh-m [data-shop=again]')", 15) and not p.js("return shop.kit().some(x=>['motor','prop','esc'].includes(x.cat))"), "si no baja, lo dice y no recomienda nada sin comprobar")
    foto("sin_conexion")
    p.ws.call("Network.setBlockedURLs", urls=[])
    p.pump()
    p.errors.clear(), p.failed.clear()
    p.js("document.querySelector('#shop [data-shop=again]').click();return 1")
    chk(p.wait("document.querySelector('#shop [data-v=motor]')", 15) and not p.js("return document.querySelector('#shop .sh-m')"), "«Reintentar» trae la lista")
    foto("trainer_es")
    b = {n: s for n, s in p.js(BAJA) if n in SOLO}
    chk("shop_motor.js" in b if p.js("return !!window.M3D_PLAN") else set(b) == set(SOLO), f"al abrir las compras bajan {sum(b.values()) / 1000:.0f} KB comprimidos: {b}")
    p.js("document.querySelector('#shop [data-shop=x]').click();return 1")
    for tipo, span in (("trainer", 600), ("warbird_gull", 1700), ("cargo", 2200), ("fw_zagi", 600), ("jet_twin_tail", 1200), ("glider", 900)):
        abre(tipo, span)
        paso(3)
        ok = p.wait("document.querySelector('#simple .sh [data-v=batt]')&&!document.querySelector('#simple .sh-m')", 20)
        for lang, paid in (("es", "enlace pagado"), ("en", "paid link")):
            p.js(f"i18n.set?i18n.set('{lang}'):i18n.lang('{lang}');return 1")
            time.sleep(.5)
            for k in (0, 1, 2):
                r = p.js(f"shop.tier({k});await new Promise(r=>setTimeout(r,60));const s=document.querySelector('#simple .sh');return {{t:s.textContent,a:[...s.querySelectorAll('a')].map(a=>[a.href,a.rel,a.textContent]),K:shop.kit().map(x=>[x.cat,x.name,x.why||'',x.note||''])}}")
                P = {x[0]: x for x in r["K"]}
                ok = ok and {"motor", "prop", "esc", "batt"} <= set(P) | ({"motor", "prop"} if "edf" in P else set()) and all(x[1] in r["t"] and (not x[3] or x[3].strip() in r["t"]) for x in r["K"])
                ok = ok and "As an Amazon Associate I earn from qualifying purchases." in r["t"] and len(r["a"]) == len(r["K"]) and all("tag=rcworkshop-20" in a and "sponsored" in e and f"({paid})" in t for a, e, t in r["a"]) and not re.search(r"undefined|NaN|[$€]\s?\d", r["t"])
                if k == 0:
                    print(f"      {tipo} {span} {lang}: " + " | ".join(f"{P[c][1]} · {P[c][2]}" for c in ("edf", "motor", "prop", "esc", "batt") if c in P))
            if lang == "en":
                foto(f"{tipo}_en")
        chk(ok, f"{tipo} de {span}: la lista entera en «Armarlo», en los dos idiomas y los tres niveles, con sus avisos")
        p.js("i18n.set?i18n.set('es'):i18n.lang('es');return 1")
        over = p.js("return document.documentElement.scrollWidth-innerWidth")
        chk(over <= 0, f"{tipo}: nada se sale a lo ancho en el teléfono")
    chk(not p.errors and not p.failed, f"sin errores en la consola {p.errors[:3]} {p.failed[:3]}")
finally:
    if p:
        p.close()
    os.killpg(srv.pid, signal.SIGTERM)
    srv.wait(20)
    shutil.rmtree(TMP, ignore_errors=True)
print(f"{bien} bien, {len(mal)} mal")
sys.exit(1 if mal else 0)
