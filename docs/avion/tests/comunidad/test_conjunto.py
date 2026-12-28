"""El recorrido entero de la comunidad con personas distintas a la vez y el panel de moderación, con clics de verdad: servidor (shared.py) y página (shared.js, shared_admin.js) juntos.
Uso: python test_conjunto.py [URL] [--shots CARPETA]      (por defecto http://127.0.0.1:8176; el servidor, con MECH3D_TRUST_PROXY=1 y la clave de prueba: pagina_lab/srv.sh)
Un solo Chrome: cada persona es un navegador en blanco dentro de él (Target.createBrowserContext), con su dirección (X-Real-IP), su idioma y su pantalla."""
import json
import os
import re
import socket
import sys
import time
import urllib.request

sys.dont_write_bytecode = True
for _d in (os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..', 'docs/avion/tests')), os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
    if os.path.exists(os.path.join(_d, "ui_cdp.py")):
        sys.path.insert(0, _d)
import ui_cdp  # noqa: E402

args, SH = sys.argv[1:], None
if "--shots" in args:
    i = args.index("--shots")
    SH = args[i + 1]
    del args[i:i + 2]
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in args if a.startswith("http")), "http://127.0.0.1:8176").rstrip("/")
KEY = os.environ.get("MECH3D_STATS_KEY", "prueba-local-prueba-local-prueba")
CARDS = "document.querySelectorAll('#sh-page .sh-card[data-id]').length"
ok = bad = 0
STAMP = int(time.time()) % 100000
NET = ".".join(str(b) for b in os.urandom(3)) + "."                  # (otra gente en cada pasada: hay 3 publicaciones por hora y persona)


def chk(c, msg):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  ✗", msg, flush=True)
    return bool(c)


def step(t):
    print("·", t, flush=True)


class Person(ui_cdp.Page):
    """una persona: contexto propio dentro del mismo Chrome"""

    def __init__(self, name, ip, w, h, region, main, cport):
        ctx = main.call("Target.createBrowserContext")["result"]["browserContextId"]
        tid = main.call("Target.createTarget", url="about:blank", browserContextId=ctx, width=w, height=h)["result"]["targetId"]
        ws = next(t["webSocketDebuggerUrl"] for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{cport}/json/list")) if t["id"] == tid)
        self.name, self.ws, self.errors, self.failed, self.main, self.ctx = name, ui_cdp.WS(ws), [], [], main, ctx
        for m in ("Page.enable", "Runtime.enable", "Log.enable", "Network.enable"):
            self.ws.call(m)
        self.size(w, h, w < 700)
        self.ws.call("Page.addScriptToEvaluateOnNewDocument", source="Object.defineProperty(navigator, 'webdriver', { get: () => false })")      # (el contador de visitas no cuenta robots)
        self.ws.call("Network.setExtraHTTPHeaders", headers={"X-Real-IP": ip})
        self.ws.call("Network.setUserAgentOverride", userAgent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36", acceptLanguage=region)

    def go(self, path):
        self.ws.call("Page.navigate", url=URL + path)
        chk(self.wait("window.plane && window.plane.simple && window.shared && document.documentElement.classList.contains('s-ready')", 90), f"{self.name}: la página no termina de cargar")
        time.sleep(.7)
        self.modo()

    def modo(self):
        """la página pregunta en cada visita cómo se quiere trabajar; aquí, todos contestan «Modo simple»"""
        if self.js("return !!document.querySelector('#s-modo[open]')"):
            self.tap("#s-modo [data-q=simple]", 900)

    def val(self, c):
        return self.js("return " + c)

    def tap(self, sel, ms=450):
        """sel: un selector, o «selector|texto» para el que lleve ese texto"""
        q, _, tx = sel.partition("|")
        self.reveal(q)
        r = self.js(f"""let e; for (let k = 0; k < 40 && !(e && e.isConnected); k++) {{ e = [...document.querySelectorAll({json.dumps(q)})].find((x) => x.getClientRects().length && x.innerText.includes({json.dumps(tx)})); if (e) e.scrollIntoView({{ block: 'nearest' }}); await new Promise((r) => setTimeout(r, 80)); }}      // (la galería rehace sus botones al dibujar: se busca otra vez)
            if (!e) return null;
            const b = e.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, t = document.elementFromPoint(x, y); return [x, y, !!t && (e === t || e.contains(t)), t && t.outerHTML.slice(0, 140)];""")
        if chk(r and r[2], f"{self.name}: no se puede tocar {sel}: {r}"):
            self.click_xy(r[0], r[1])
        time.sleep(ms / 1000)

    def write(self, sel, text):
        self.tap(sel, 100)
        self.js(f"document.querySelector({json.dumps(sel)}).select()")
        self.ws.call("Input.insertText", text=text)

    def text(self, sel):
        return self.val(f"(document.querySelector({json.dumps(sel)}) || {{}}).innerText || ''")

    def shot2(self, n):
        if SH:
            time.sleep(.4)
            self.shot(os.path.join(SH, f"{n}.png"))

    def quiet(self, allow=()):
        self.pump()
        e = [x for x in self.errors if "favicon" not in x and not any(a in x for a in allow)]
        chk(not e, f"{self.name}: errores en la consola: {e[:3]}")
        self.errors.clear()

    def newcomer(self, typ, method):
        """como alguien que llega al taller por primera vez: un avión de la galería → cómo se hace"""
        self.go("/workshop")
        chk(self.wait("document.querySelector('#gal[open] #gal-grid .gc')", 15), f"{self.name}: no sale la galería")
        self.js("document.querySelector('#gal [data-cat=todos]').click(); await new Promise((r) => setTimeout(r, 200))")
        self.tap(f'#gal-grid .gc[data-id="{typ}"]', 500)
        self.tap('#gal-det [data-g="use"]', 700)
        self.wait("document.querySelector('#s-start[open] [data-m]')", 10)
        self.tap(f'#s-start [data-m="{method}"]', 900)
        for _ in range(3):
            self.js("document.querySelectorAll('dialog[open]').forEach((d) => { d.dispatchEvent(new Event('cancel')); d.close(); })")
            time.sleep(.3)
        self.wait("window.plane.ready()", 30)
        time.sleep(1)
        chk(self.val("window.plane.design().assist.type") == typ, f"{self.name}: no quedó el avión elegido")

    def find(self, name):
        self.wait(CARDS + " > 0", 10)
        chk(self.val(f"[...document.querySelectorAll('#sh-page .sh-card[data-id] b')].some((b) => b.innerText === {json.dumps(name)})"), f"{self.name}: no ve «{name}» en la lista")
        self.tap(f"#sh-page .sh-card[data-id]|{name}", 600)
        chk(self.text("#sh-det h2") == name, f"{self.name}: la ficha es de otro avión")

    def end(self):
        self.main.call("Target.disposeBrowserContext", browserContextId=self.ctx)


def tour(main, cport):
    ana = Person("Ana (móvil, inglés)", NET + "1", 390, 844, "en-US,en", main, cport)
    beto = Person("Beto (PC, español)", NET + "2", 1366, 768, "es-ES,es", main, cport)
    A, B = f"Lake Skimmer {STAMP}", f"Gaviota de Beto {STAMP}"

    step("Ana llega de nuevas, elige un avión y lo publica desde ☰")
    ana.newcomer("biplane", "foamboard")
    chk(ana.val("document.documentElement.lang") == "en", "Ana no ve la página en inglés")
    ana.tap("#bar .mbtn", 350)
    ana.tap("#sh-menu", 600)
    ana.write("#sh-pub input[name=plane]", A)
    ana.write("#sh-pub input[name=nick]", "SkyAna")
    ana.tap("#sh-pub .sh-st label|In progress", 200)
    card = ana.text("#sh-pub .sh-card")
    ana.shot2("1_ana_publicar")
    ana.tap("#sh-pub .go", 1500)
    chk("Published" in ana.text("#sh-pub h2"), "Ana no consigue publicar: " + ana.text("#sh-pub")[:300])
    ana.tap("#sh-pub .bts .go", 1300)
    chk(ana.text("#sh-det h2") == A, "«See it» no enseña el avión de Ana")
    aid = ana.val("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.shared.mine')))[0]")
    ana.tap("#sh-det .x", 600)
    now = ana.val(f"document.querySelector('.sh-card[data-id=\"{aid}\"]').innerText")
    chk(now.replace(" ", "").replace("\n", "").startswith(card.replace(" ", "").replace("\n", "")), f"la tarjeta publicada no es la que se enseñó antes: {card!r} / {now!r}")
    ana.shot2("2_ana_lista")

    step("Beto tiene su avión, encuentra el de Ana, le gusta y lo abre")
    beto.newcomer("trainer", "print3d")
    chk(beto.val("document.documentElement.lang") in ("es", "en"), "idioma")
    if beto.val("document.documentElement.lang") != "es":
        beto.tap(".langsw [data-l=es]", 900)
    beto.js("window.plane.set('wing.span', 1130)")
    time.sleep(2)
    own = beto.val("JSON.stringify(window.plane.design())")
    beto.tap("#sh-tabs [data-tab=com]", 700)
    beto.find(A)
    chk("En proceso" in beto.text("#sh-det") and "de SkyAna" in beto.text("#sh-det"), "la ficha no sale en español: " + beto.text("#sh-det")[:200])
    beto.shot2("3_beto_ficha")
    beto.tap("#sh-det .bts button|Me gusta", 600)
    beto.tap("#sh-det .go", 900)
    chk(beto.wait(f"(window.plane.live().assist || {{}}).origin === '{aid}'", 20), "no se abre el avión de Ana")
    time.sleep(1.5)
    chk(beto.val("window.plane.method()") == "foamboard", "el avión de Ana se abre con otra forma de hacerlo")
    chk(A in beto.text(".s-guest"), "la franja no dice de quién es")
    beto.shot2("4_beto_abierto")
    beto.tap(".s-guest [data-s=mine]", 1200)
    beto.wait("window.plane.ready()", 20)
    time.sleep(1)
    chk(beto.val("JSON.stringify(window.plane.design())") == own, "el avión de Beto no vuelve idéntico")

    step("Beto hace su versión y la publica: recuerda de cuál salió")
    beto.tap("#sh-tabs [data-tab=com]", 700)
    beto.find(A)
    beto.tap("#sh-det .go", 900)
    beto.wait("document.querySelector('.s-guest')", 20)
    time.sleep(1.5)
    beto.tap(".s-guest [data-s=keep]", 900)
    beto.js("window.plane.set('wing.span', Math.round(window.plane.live().wing.span * 1.04))")
    time.sleep(1.5)
    beto.tap("#sh-tabs [data-tab=mine]", 700)
    chk(beto.val("Object.values(JSON.parse(localStorage.getItem('mech3d.plane.saved')))[0].design.wing.span") == 1130, "«Hacer mi versión» no guardó el avión de Beto")
    beto.tap("#sh-page .sh-row .go", 600)
    beto.write("#sh-pub input[name=plane]", B)
    beto.tap("#sh-pub .go", 1500)
    chk("Publicado" in beto.text("#sh-pub h2"), "Beto no consigue publicar: " + beto.text("#sh-pub")[:300])
    beto.tap("#sh-pub .bts .go", 1300)
    chk(f"Sale de «{A}»" in beto.text("#sh-det"), "no dice de cuál salió: " + beto.text("#sh-det")[:300])
    beto.shot2("5_beto_su_version")
    bid = beto.val("Object.keys(JSON.parse(localStorage.getItem('mech3d.plane.shared.mine')))[0]")
    beto.tap("#sh-det .x", 500)

    step("Ana ve cuántos lo abrieron y dice que ya voló; Beto lo ve")
    ana.tap("#sh-tabs [data-tab=mine]", 900)
    ana.wait("/open/.test((document.querySelector('.sh-row.pub .in') || {}).innerText)", 8)
    chk(re.search(r"Opens: 1\b.*Likes: 1", ana.text(".sh-row.pub .in")), "a Ana no le salen 1 apertura y 1 me gusta: " + ana.text(".sh-row.pub .in"))
    ana.shot2("6_ana_mis_aviones")
    ana.js("const s = document.querySelector('.sh-row.pub select'); s.value = 'flew'; s.dispatchEvent(new Event('change', { bubbles: true }))")
    time.sleep(.8)
    beto.go(f"/p/{aid}")
    chk(beto.wait(f"(window.plane.live().assist || {{}}).origin === '{aid}'", 20), "/p/<id> no abre el avión")
    chk(beto.val("fetch('/api/plane/shared?sort=new&page=0').then((r) => r.json()).then((j) => j.items.length)") > 0, "lista vacía")
    beto.ws.call("Network.setCacheDisabled", cacheDisabled=True)              # (la lista vale 30 s en el navegador; aquí no se espera)
    beto.go("/workshop#community")
    beto.find(A)
    chk("Te gusta · 1" in beto.text("#sh-det"), "su «me gusta» sale como 0")
    beto.ws.call("Network.setCacheDisabled", cacheDisabled=False)
    chk("Volado (según su autor)" in beto.text("#sh-det"), "Beto no ve el estado nuevo: " + beto.text("#sh-det")[:200])
    chk(beto.val(f"fetch('/api/plane/shared/{bid}/delete', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify({{ key: 'x'.repeat(24) }}) }}).then((r) => r.status)") == 403
        and beto.val(f"fetch('/api/plane/shared/{aid}/delete', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify({{ key: Object.values(JSON.parse(localStorage.getItem('mech3d.plane.shared.mine')))[0].key }}) }}).then((r) => r.status)") == 403, "Beto puede borrar el avión de Ana con su llave")

    step("Tres personas distintas lo reportan y se oculta solo")
    beto.tap("#sh-det .bts button|Reportar", 300)
    beto.tap(".sh-why button|No es un avión", 800)
    chk("Aviso enviado" in beto.text(".sh-why"), "reportar no dice que se envió")
    chk(ana.val(f"fetch('/api/plane/shared/{aid}', {{ cache: 'no-store' }}).then((r) => r.status)") == 200, "un solo aviso ya lo oculta")
    for k, why in ((3, "Rude"), (4, "Not an")):
        x = Person(f"Visitante {k}", NET + str(k), 360, 640, "en-GB,en", main, cport)
        x.go("/workshop#community")
        x.find(A)
        x.tap("#sh-det .bts button|Report", 300)
        x.tap(f".sh-why button|{why}", 800)
        chk("Report sent" in x.text(".sh-why"), "reportar no dice que se envió (en)")
        x.quiet()
        x.end()
    chk(ana.val(f"fetch('/api/plane/shared/{aid}', {{ cache: 'no-store' }}).then((r) => r.status)") == 404, "con tres avisos de personas distintas no se oculta")
    ana.tap("#sh-tabs [data-tab=taller]", 500)
    ana.tap("#sh-tabs [data-tab=mine]", 900)
    ana.wait("/Hidden/.test((document.querySelector('.sh-row.pub .in') || {}).innerText)", 8)
    chk("Hidden while we review it" in ana.text(".sh-row.pub"), "Ana no se entera de que está oculto: " + ana.text(".sh-row.pub"))
    ana.shot2("7_ana_oculto")
    x = Person("Visitante 6", NET + "6", 390, 844, "es-ES,es", main, cport)      # (quien lo acaba de ver puede abrirlo hasta 30 s más: lo tiene en la memoria de su navegador)
    x.go(f"/p/{aid}")
    chk(x.wait("document.querySelector('#sh-ask[open]')", 10) and re.search("no longer in|no está en la comunidad", x.text("#sh-ask")), "un enlace a un avión oculto no se explica: " + x.text("#sh-ask"))
    x.quiet(("404",))
    x.end()

    step("Quien lleva la web entra en /stats con su clave y modera (en el móvil)")
    me = Person("Moderación (móvil)", NET + "9", 390, 844, "es-ES,es", main, cport)
    me.ws.call("Page.navigate", url=URL + "/stats/comunidad")
    chk(me.wait("location.pathname === '/stats' && document.querySelector('input')", 15), "sin clave no manda a /stats")
    me.write("#k", KEY)
    me.tap("#in .go", 600)
    chk(me.wait("[...document.querySelectorAll('a')].some((a) => a.innerText.includes('Ver y moderar') && a.getClientRects().length)", 15), "en /stats no sale «Ver y moderar»")
    card = me.val("[...document.querySelectorAll('a')].find((a) => a.innerText.includes('Ver y moderar')).parentElement.innerText")
    num = {k: int(v) for k, v in re.findall(r"(Publicaron|Reportaron|Abrieron un avión)\s*(\d+)", card)}                      # (se suman las pasadas de hoy)
    chk(num.get("Publicaron", 0) >= 2 and num.get("Reportaron", 0) >= 3 and num.get("Abrieron un avión", 0) >= 1, "la tarjeta de números no cuenta bien: " + card)
    me.shot2("8_stats")
    me.tap("a|Ver y moderar", 1200)
    row = f"[...document.querySelectorAll('.it')].find((e) => e.innerText.includes({json.dumps(A)}))"
    chk(me.wait(row, 10), "el avión reportado no está en «Por revisar»")
    chk("Se ocultó solo" in me.val(row + ".innerText") and "3 avisos" in me.val(row + ".innerText"), "el panel no dice por qué: " + str(me.val(row + ".innerText")))
    me.shot2("9_panel")

    def press(what):
        r = me.js(f"const b = [...{row}.querySelectorAll('button')].find((x) => x.innerText === {json.dumps(what)}); if (!b) return null; b.scrollIntoView({{ block: 'center' }}); await new Promise((r) => setTimeout(r, 80)); const q = b.getBoundingClientRect(); return [q.left + q.width / 2, q.top + q.height / 2, q.height]")
        if chk(r and r[2] >= 43.5, f"panel: no está el botón «{what}», o es pequeño: {r}"):
            me.click_xy(r[0], r[1])
        time.sleep(1.1)

    status = lambda: ana.val(f"fetch('/api/plane/shared/{aid}', {{ cache: 'no-store' }}).then((r) => r.status)")
    press("Restaurar")
    chk(status() == 200, "«Restaurar» no lo devuelve a la lista")
    me.tap("#tabs button|Visibles", 900)
    press("Ocultar")
    chk(status() == 404, "«Ocultar» no lo oculta")
    me.tap("#tabs button|Ocultos", 900)
    press("Borrar")
    chk(status() == 404, "«Borrar» no lo quita")
    me.tap("#tabs button|Papelera", 900)
    chk(me.val("!!" + row), "lo borrado no está en la papelera")
    me.size(1280, 800)
    me.shot2("10_panel_papelera_pc")
    press("Restaurar")
    chk(status() == 200, "no se puede sacar de la papelera")
    x = Person("Visitante 5", NET + "5", 360, 640, "en-GB,en", main, cport)
    x.go("/workshop#community")
    x.find(A)
    x.end()
    me.quiet(("401",))

    step("Ana lo quita; la versión de Beto sigue, ya sin enlace al original")
    ana.tap("#sh-tabs [data-tab=taller]", 500)
    ana.tap("#sh-tabs [data-tab=mine]", 1000)
    ana.tap(".sh-row.pub button|Unpublish", 500)
    ana.tap("#sh-ask .go", 1000)
    chk(status() == 404 and not ana.val("!!document.querySelector('.sh-row.pub')"), "Ana no puede quitar su avión")
    j = ana.val(f"fetch('/api/plane/shared/{bid}', {{ cache: 'no-store' }}).then((r) => r.json())")
    chk(j["name"] == B and j["from"] is None, "la versión de Beto se perdió, o enlaza a un avión que ya no está")
    ana.tap("#sh-tabs [data-tab=taller]", 700)
    chk(ana.val("window.plane.design().assist.type") == "biplane", "publicar y borrar tocó el avión de Ana")
    ana.quiet(("404",))
    beto.quiet(("404", "403"))


def main():
    with socket.socket() as q:
        q.bind(("127.0.0.1", 0))
        cport = q.getsockname()[1]
    goto, ui_cdp.Page.goto = ui_cdp.Page.goto, lambda *_: None
    try:
        chrome = ui_cdp.Page("", 390, 844, cport=cport, lang=None, ui=None)
    finally:
        ui_cdp.Page.goto = goto
    try:
        tour(ui_cdp.WS(json.load(urllib.request.urlopen(f"http://127.0.0.1:{cport}/json/version"))["webSocketDebuggerUrl"]), cport)
    except Exception as e:  # noqa: BLE001
        chk(False, f"{type(e).__name__}: {str(e)[:600]}")
    finally:
        chrome.close()
    print(f"{ok} bien, {bad} mal")
    sys.exit(1 if bad else 0)


main()
