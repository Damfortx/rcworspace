"""Calcular en el navegador (app/static/plane/engine.js + engine_worker.js + app/browser.py).

    PORT=8172 … .venv/bin/python -m app.public                       (otra ventana; con MECH3D_THREE=carpeta de three.js para «respaldo»: corta el CDN)
    .venv/bin/python docs/avion/tests/test_engine.py 8172 [pieza…]   piezas: respuestas cancelar respaldo lento memoria perfiles visita
                                                                     balsa (los 14 que salen, contra el servidor; con «trainer:def,…», sólo ésos) balsa_visita balsa_movil
                                                                     y las piezas 3D en el navegador (minutos): cad cad_cancelar cad_respaldo cad_muerta
"""
import atexit, json, os, signal, sys, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ui_cdp
from ui_cdp import Page

BASE = f"http://127.0.0.1:{sys.argv[1] if len(sys.argv) > 1 else 8172}/"
PAGE = BASE + "workshop"                                         # (en «/» está la página de inicio, sin motor)
OUT = os.environ.get("SHOTS")
BAD, N = [], [0]


def ok(c, msg, extra=""):
    N[0] += 1
    print(("  ok   " if c else "  MAL  ") + msg, extra if extra or not c else "", flush=True)
    if not c:
        BAD.append(msg)


def design(t="trainer", **k):
    q = json.load(open(f"{HERE}/designs/{t}.json"))["designs"]["def"]
    return dict(q, build={"method": "foamboard"}, name=t, **k)


# un Worker de mentira por encima del de verdad, para simular lentitud y falta de memoria
FAKE = """(() => { const R = window.Worker, S = window.__fake = %s; S.made = 0; S.ended = 0;
  window.Worker = class extends R { constructor(u, o) { super(S.noWorker ? new URL('/nada.js', location.href) : S.noZip ? String(u).replace('engine.zip', 'nada.zip') : u, o); S.made++; this.heavy = String(u).includes('libs='); }
    terminate() { S.ended++; super.terminate(); }
    set onmessage(f) { super.onmessage = (e) => { const m = e.data;
      if (S.ready && m.ready) return setTimeout(() => f(e), S.ready);
      if (S.oom3d && m.id && this.heavy) { S.oom3d--; return f({ data: { id: m.id, error: 'MemoryError', fatal: true } }); }
      if (S.oom && m.id) { S.oom--; return f({ data: { id: m.id, error: 'MemoryError', fatal: true } }); }
      if (S.late && m.id) return setTimeout(() => f(e), S.late);
      f(e); }; } }; })();"""


def page(q="", fake=None, lang="es", block=None, ui="full"):
    real, Page.goto, popen = Page.goto, lambda self, url: None, ui_cdp.subprocess.Popen             # (primero lo que haya que preparar; después, la página)
    if block:                                                       # (los bloqueos de DevTools no llegan a los workers)
        ui_cdp.subprocess.Popen = lambda a, **k: popen(a[:-1] + [f"--host-resolver-rules=MAP {block} 127.0.0.1:9"] + a[-1:], **k)
    try:
        p = Page("about:blank", lang=lang, ui=ui)
    finally:
        Page.goto, ui_cdp.subprocess.Popen = real, popen
    atexit.register(p.p.kill)                                       # (si la prueba se cae, que no quede un Chrome suelto gastando)
    if fake is not None:
        p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=FAKE % json.dumps(fake))
    p.goto(PAGE + q)
    return p


def ask(p, path, d, name="r", abort_ms=None):
    p.js(f"""window.{name} = null; const t = performance.now(), c = new AbortController(); {f"setTimeout(() => c.abort(), {abort_ms});" if abort_ms else ""}
      fetch('/api/plane{path}', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: {json.dumps(json.dumps(d))}, signal: c.signal }})
      .then(async (r) => {{ const b = await r.arrayBuffer(); window.{name} = {{ st: r.status, n: b.byteLength, ms: Math.round(performance.now() - t), app: r.headers.get('x-app-version'), text: b.byteLength < 2000 ? new TextDecoder().decode(b) : '' }}; }})
      .catch((e) => {{ window.{name} = {{ err: e.name, ms: Math.round(performance.now() - t) }}; }});""")


def got(p, name="r", t=150):
    p.wait(f"window.{name}", t)
    return p.js(f"return window.{name}") or {}


log = lambda p, n=1: p.js(f"return planeEngine.log.slice(-{n})")
state = lambda p: p.js("return planeEngine.state()")


def respuestas():
    p = page("?engine=local")
    ok(not state(p)["worker"], "sin pedir nada no se descarga nada")
    d = design()
    for path in ("/foam", "/foam/wings", "/foam/fold", "/foam/trace", "/foam/guide?page=A4", "/foam/pdf?page=A4", "/foam/svg", "/foam/dxf", "/stats", "/radio/auto?kind=foamboard&zones=true"):
        ask(p, path, d)
        r = got(p)
        ok(r.get("st") == 200 and r["n"] > 500 and not r["app"], path, f"{r.get('n')} bytes, {r.get('ms')} ms")
    ask(p, "/foam", d)
    ok(got(p)["ms"] < 60 and log(p)[0]["by"] == "memory", "repetida: de memoria")
    ask(p, "/foam", dict(d, wing=dict(d["wing"], airfoil="no_existe-il")))
    r = got(p)
    ok(r.get("st") == 400 and "no existe" in r["text"], "un perfil que no existe: 400 con el texto de siempre", r.get("text"))
    ok(not p.errors, "sin errores de consola", p.errors[:3])
    print("      ", state(p))
    p.close()


def perfiles():
    p = page("?engine=local")
    d = design()
    d["wing"] = dict(d["wing"], airfoil="s4083-il")
    ask(p, "/foam", d)
    r = got(p)
    ok(r.get("st") == 200, "perfil que no viene incluido: se trae el archivo y se calcula aquí", r)
    p.close()


def cancelar():
    p = page("", fake={})
    d = design("biplane")
    ask(p, "/stats", d)
    got(p)
    ask(p, "/foam/trace", d, "a", abort_ms=400)
    r = got(p, "a")
    ok(r.get("err") == "AbortError" and r["ms"] < 900, "cancelar contesta en el acto", r)
    time.sleep(3.2)
    ok(p.js("return __fake.ended") == 1 and not state(p)["worker"], "y el worker se cierra de verdad", state(p))
    ask(p, "/foam/fold", d, "a", abort_ms=2500)
    ask(p, "/foam/trace", d, "b")
    ask(p, "/foam/wings", d, "c")
    p.js("return 1")
    r = got(p, "b"), got(p, "c")
    ok(all(x.get("st") == 200 for x in r) and all(x["by"] in ("local", "memory") for x in log(p, 2)), "lo que esperaba detrás sale igual", r)
    p.close()


def respaldo():
    for name, kw in (("el CDN no responde", {"block": "cdn.jsdelivr.net"}), ("el paquete no llega", {"fake": {"noZip": True}}), ("el worker no carga", {"fake": {"noWorker": True}})):
        p = page("", **kw)
        ask(p, "/foam", design())
        r = got(p)
        ok(r.get("st") == 200 and r["app"], f"{name}: contesta el servidor", f"{r.get('ms')} ms")
        ask(p, "/foam/wings", design())
        r = got(p)
        ask(p, "/stats", design())
        got(p)
        ok(r.get("st") == 200 and state(p)["unable"], "a la segunda ya no lo intenta", state(p)["unable"][:80])
        ask(p, "/balsa", balsa_design())
        r = got(p)
        ok(r.get("st") == 200 and r["n"] > 5e5 and r["app"], "la balsa también sale del servidor", r)
        p.goto(PAGE)
        ok(not state(p)["unable"], "en otra visita lo vuelve a probar")
        ok(not p.js("return !!document.getElementById('eng-pill')"), "sin avisos colgados")
        p.close()


def memoria():
    p = page("", fake={"oom": 1})
    ask(p, "/foam", design())
    r = got(p)
    ok(r.get("st") == 200 and r["app"], "sin memoria: contesta el servidor", f"{r.get('ms')} ms")
    ok(p.js("return __fake.ended") == 1, "y ese worker se cierra")
    ask(p, "/foam/wings", design())
    r = got(p)
    ok(r.get("st") == 200 and not r["app"] and state(p)["strikes"] == 0, "la siguiente vuelve a calcularse aquí", r)
    p.close()


def lento():
    p = page("", fake={"ready": 60000})
    ask(p, "/foam", design())
    r = got(p)
    ok(r.get("st") == 200 and r["app"] and 20000 <= r["ms"] < 26000, "descarga lenta: a los 20 s contesta el servidor", r)
    ok(state(p)["worker"] and not state(p)["unable"], "y lo de aquí sigue preparándose")
    p.close()
    p = page("", fake={"oom": 9})
    for path in ("/foam", "/foam/wings"):
        ask(p, path, design())
        ok(got(p)["app"], f"sin memoria una y otra vez: {path} del servidor")
    p.goto(PAGE)
    ok(state(p)["unable"] == "MemoryError", "un equipo que no puede: se recuerda en la siguiente visita")
    p.close()


def visita():
    """Un visitante nuevo (inglés, modo sencillo): elige avión, foamboard, planos, trazado, doblado y guía. El servidor no calcula nada."""
    p = page("", lang=None, ui=None)
    shot = lambda n: OUT and p.shot(f"{OUT}/engine_{n}.png")
    def click(sel):
        p.wait(f"document.querySelector({json.dumps(sel)}) && document.querySelector({json.dumps(sel)}).getClientRects().length", 30)
        time.sleep(0.3)
        p.click(sel)
    ok(p.wait("document.querySelector('.gal[open]')", 60), "se abre la galería")
    ok(not state(p)["worker"], "mirando la galería no se descarga el motor")
    click(".gal .gfoot .big")
    p.wait("document.querySelector('#s-start').open", 60)
    click("#s-start [data-z]:last-of-type")
    click('#s-start [data-m="foamboard"]')
    seen = None
    for _ in range(300):
        x = p.js("const e = document.getElementById('eng-pill'); return e && e.innerText")
        if x and x != seen and " 1 of" not in x:
            shot("aviso")
        seen = x or seen
        if state(p)["ready"] and not state(p)["busy"]:
            break
        time.sleep(0.1)
    print("       aviso:", repr(seen))
    ok(not p.js("return !!document.getElementById('eng-pill')"), "el aviso se va al terminar")
    if p.js("return !!document.querySelector('#simple [data-s=\"next\"]')"):      # (al elegir cómo se hace, la página ya entra en «Hacerlo»)
        click('#simple [data-s="next"]')
    click('#simple [data-s="how"][data-v="pdf"]')
    ok(p.wait("window.plane.simple.state().sheets > 0", 60), "salen las planchas")
    click('#simple [data-s="sheets"]')
    time.sleep(1)
    shot("planos")
    click('#simple [data-s="how"][data-v="trace"]')
    click('#simple [data-s="trace"]')
    ok(p.wait("window.plane.trace.state().total > 0 && !window.plane.trace.state().loading", 90), "Trazar en la plancha")
    shot("trazar")
    p.key("Escape")
    time.sleep(1)
    click('#simple .s-tabs [data-v="3"]')
    click('#simple [data-s="fold"]')
    ok(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 90), "Armar por partes")
    shot("doblar")
    L = p.js("return planeEngine.log.map((x) => [x.path.slice(11), x.by, x.ms || 0, x.calc || 0, x.error || x.dead || (x.aborted ? 'cancelada' : '')])")
    for x in L:
        print("      ", x)
    ok(L and not any(x[1] == "server" for x in L), "nada se calculó en el servidor")
    ok(not p.errors and not p.failed, "sin errores", (p.errors + p.failed)[:3])
    p.close()


B14 = [(t, z) for t in ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush") for z in ("min", "def", "max") if (t, z) not in
       {("trainer", "min"), ("sport", "min"), ("stol", "min"), ("glider", "min"), ("motoglider", "min"), ("glider", "max"), ("motoglider", "max")}]


def balsa_design(t="trainer", z="def", **k):
    return dict(json.load(open(f"{HERE}/designs/{t}.json"))["designs"][z], build={"method": "balsa"}, name=t, **k)


def server_says(path, d):
    rq = urllib.request.Request(f"{BASE}api/plane{path}", json.dumps(d).encode(), {"Content-Type": "application/json", "X-Lang": "es"})
    with urllib.request.urlopen(rq, timeout=200) as r:
        return r.read()


def differ(a, b, at="", out=None, tol=0.011):
    """Dónde no dicen lo mismo dos respuestas (números a 0,01)."""
    out = [] if out is None else out
    if len(out) > 5:
        return out
    if isinstance(a, dict) and isinstance(b, dict) and set(a) == set(b):
        for k in a:
            differ(a[k], b[k], f"{at}.{k}", out, tol)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            differ(x, y, f"{at}[{i}]", out, tol)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if abs(a - b) > tol:
            out.append(f"{at}: {a} ≠ {b}")
    elif a != b:
        out.append(f"{at}: {str(a)[:60]} ≠ {str(b)[:60]}")
    return out


class Slow:
    """El navegador de esa página, k veces más lento: se paran y siguen sus procesos de página a ratos (DevTools no sabe frenar un worker). Va con «with»."""

    def __init__(self, p, k):
        me, kids = p.p.pid, {}
        for f in os.listdir("/proc"):
            if f.isdigit():
                try:
                    kids.setdefault(int(open(f"/proc/{f}/stat").read().rsplit(")", 1)[1].split()[1]), []).append(int(f))
                except OSError:
                    pass
        todo, self.pids = [me], []
        while todo:
            q = todo.pop()
            todo += kids.get(q, [])
            if "--type=renderer" in open(f"/proc/{q}/cmdline").read():
                self.pids.append(q)
        self.k, self.on = k, True

    def _all(self, s):
        for q in self.pids:
            try:
                os.kill(q, s)
            except OSError:
                pass

    def _run(self):
        while self.on:
            self._all(signal.SIGCONT)
            time.sleep(0.02)
            self._all(signal.SIGSTOP)
            time.sleep(0.02 * (self.k - 1))
        self._all(signal.SIGCONT)

    def __enter__(self):
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()
        return self

    def __exit__(self, *a):
        self.on = False
        self.t.join()


SPIN = "const t = performance.now(); let x = 0; for (let i = 0; i < 1.5e8; i++) x += i % 7; return performance.now() - t"


def balsa(cases=None):
    """Los 14 aviones que salen, en Pyodide de verdad: lo mismo que el servidor, y cuánto tarda. Y los archivos, uno de cada."""
    p = still(page("?engine=local"))
    slow = []
    for t, z in cases or [tuple(x.split(":")) for x in os.environ.get("CASOS", "").split(",") if x] or B14:
        d = balsa_design(t, z)
        for path, top in (("/balsa", 15000), ("/balsa/fold", 15000)):
            b = json.dumps(d)
            r = p.js(f"const r = await fetch('/api/plane{path}', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: {json.dumps(b)} }}); return [r.status, r.headers.get('x-app-version'), await r.text()]")
            L = log(p)[0]
            dif = differ(json.loads(r[2]), json.loads(server_says(path, d))) if r[0] == 200 else [r[2][:300]]
            slow.append((L.get("calc") or 0, t, z, path))
            ok(r[0] == 200 and not r[1] and L["by"] == "local" and not dif, f"{t} {z} {path}: igual que el servidor · {L.get('calc')} ms", dif[:3])
            ok((L.get("calc") or 0) < top, f"{t} {z} {path}: menos de {top / 1000:.0f} s", L)
    print("       el más lento:", max(slow), "· media", round(sum(x[0] for x in slow) / len(slow)), "ms")
    d = balsa_design()
    for path, head in (("/balsa/svg?kind=sheets", 0x4b50), ("/balsa/svg?kind=test", 0x4b50), ("/balsa/pdf?kind=plan&page=A4", 0x5025), ("/balsa/pdf?kind=templates&page=Letter", 0x5025), ("/balsa/dxf?kind=sheets", 0x4b50)):
        ask(p, path, d)
        r = got(p)
        ok(r.get("st") == 200 and r["n"] > 3000 and not r["app"], path, f"{r.get('n')} bytes, {r.get('ms')} ms")
    ask(p, "/balsa/svg", __import__("balsa_repaso").no_sale())
    r = got(p)
    ok(r.get("st") == 409 and "todavía no sale" in r["text"], "uno que no sale: 409 con el motivo", r)
    ask(p, "/balsa", __import__("balsa_repaso").no_sale())
    ok(got(p).get("st") == 200, "y en /balsa, 200 con el motivo dentro")
    ok(not p.errors, "sin errores de consola", p.errors[:3])
    print("      ", state(p))
    p.close()


def balsa_visita(k=1, w=390, h=844):
    """Un visitante nuevo que elige balsa en un teléfono: planchas, ZIP, prueba, plano y armado. El servidor no calcula nada."""
    p = page("", lang=None, ui=None)
    try:
        p.size(w, h, True)
        p.js("localStorage.clear(); return 1")                    # (la galería sólo se abre sola la primera vez)
        p.goto(PAGE)
        shot = lambda n: OUT and p.shot(f"{OUT}/balsa_{n}.png")

        def click(sel):
            ok(p.wait(f"document.querySelector({json.dumps(sel)}) && document.querySelector({json.dumps(sel)}).getClientRects().length", 60), f"está {sel}")
            time.sleep(0.4)
            p.js(f"document.querySelector({json.dumps(sel)}).scrollIntoView({{block:'center'}})")
            p.click(sel)
        click(".gal .gfoot .big")
        p.wait("document.querySelector('#s-start').open", 60)
        time.sleep(0.5)
        free = p.js(SPIN)
        t0 = time.time()
        with Slow(p, k):
            if k > 1:
                print(f"       freno pedido {k}×, medido {p.js(SPIN) / free:.1f}×")
                t0 = time.time()
            p.js("document.querySelector('#s-start [data-m=balsa]').click()")
            ok(p.wait("window.plane.balsa.state().ready", 170), "sale la estructura")
            t1 = time.time() - t0
            shot("planchas")
            for f in ("test", "svg", "plan"):
                t0 = time.time()
                r = p.js(f"return await window.plane.balsa.get({json.dumps(f)})")
                ok(r.get("ok") and r["size"] > 3000, f"baja {f}", f"{r} {time.time() - t0:.1f} s")
            t0 = time.time()
            ok(p.js("return await window.plane.balsa.fold()"), "se abre el armado", f"{time.time() - t0:.1f} s")
            shot("armado")
        L = p.js("return planeEngine.log.map((x) => [(x.path || '').slice(11), x.by, x.ms || 0, x.calc || 0, x.error || x.dead || (x.aborted ? 'cancelada' : '')])")
        for x in L:
            print("      ", x)
        print(f"       desde que elige «Balsa» hasta ver la estructura: {t1:.1f} s · motor {state(p)['starts']} ms")
        n = [x[0] for x in L if x[1] == "server" and x[0].startswith("balsa")]
        if k == 1:
            ok(not n, "0 peticiones de balsa al servidor", n)
        else:
            print("       al servidor (tras 20 s de espera):", n)
        ok(not p.errors and not p.failed, "sin errores", (p.errors + p.failed)[:3])
        return t1, L
    finally:
        p.close()


def balsa_movil():
    """Lo mismo con el navegador frenado como un teléfono normal (4 veces más lento que este PC) y como uno barato (6). Primero, sin servidor: cuánto tarda de verdad."""
    p = still(page("?engine=local"))
    free = p.js(SPIN)
    for k in (4, 6):
        with Slow(p, k):
            real = p.js(SPIN) / free
            for t, z in (("trainer", "def"), ("glider", "def"), ("trainer_low", "max")):
                ask(p, "/balsa", balsa_design(t, z, notes=k))
                r = got(p)
                print(f"       {real:.1f}× más lento, sin servidor: {t} {z} {log(p)[0].get('calc')} ms de cálculo, {r.get('ms')} con el arranque; motor {state(p)['starts']} ms")
        p.js("planeEngine.stop()")
    p.close()
    for k in (4, 6):
        balsa_visita(k)


def changed(t="fw_zagi", **k):
    """Un avión de la galería al que se le cambió la impresora: ya no está entre los hechos."""
    d = json.load(open(f"{HERE}/designs/{t}.json"))["designs"]["def"]
    return dict(d, name=t, print=dict(d["print"], **(k or {"infill": 17})))


def still(p):
    """Con la galería cerrada (es una ventana modal: nada de fuera se puede apretar) y sin dibujar: el avión que gira en la galería gasta aquí 4 núcleos (Chrome sin tarjeta gráfica) y falsea los tiempos."""
    p.js("for (const k of ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced']) WebGL2RenderingContext.prototype[k] = () => {}; const g = document.querySelector('.gal[open]'); if (g) g.close();")
    return p


def text3d(p):
    return p.js("const e = document.getElementById('eng-cad') || document.getElementById('eng-pill'); return e && e.innerText")


def answer3d(p, what="here"):
    """Contesta la pregunta «¿Dónde calculamos este avión?»."""
    ok(p.wait("document.querySelector('#eng-ask[open]')", 60), "pregunta dónde calcularlo")
    time.sleep(0.3)
    p.click(f'#eng-ask [data-a="{what}"]')


def cad():
    """Piezas y ZIP de un avión cambiado: el servidor no calcula nada, el ZIP sale de lo ya hecho y al volver sigue ahí."""
    p = page("", lang=None)
    d = changed()
    ok(state(p)["cad"] == "sí", "este equipo puede", state(p)["cad"])
    ask(p, "/build", d)
    ok(p.wait("document.querySelector('#eng-ask[open]')", 60), "pregunta dónde calcularlo")
    if not OUT:
        still(p)
    if OUT:
        time.sleep(0.4)
        p.shot(f"{OUT}/cad_pregunta.png")
    print("       ", repr(p.js("return document.querySelector('#eng-ask').innerText")))
    answer3d(p)
    seen, t0 = [], time.time()
    while time.time() - t0 < 600 and not p.js("return !!window.r"):
        x = text3d(p)
        if x and x not in seen:
            seen.append(x)
            if OUT and len(seen) in (2, 8):
                p.shot(f"{OUT}/cad_{len(seen)}.png")
        time.sleep(0.25)
    for x in seen:
        print("       ", repr(x))
    r = got(p)
    ok(r.get("st") == 200 and r["n"] > 1e6 and log(p)[0]["by"] == "cad", "las piezas se calculan aquí", r)
    ok(not p.js("return !!document.querySelector('#eng-cad, #eng-pill, #eng-ask')"), "sin avisos colgados")
    ask(p, "/export", {"design": d, "format": "stl"})
    r = got(p)
    ok(r.get("st") == 200 and r["ms"] < 8000 and log(p)[0]["by"] == "cad", "el ZIP sale de lo ya hecho", r)
    ask(p, "/export", {"design": dict(d, name="otro nombre"), "format": "stl"})
    ok(got(p)["ms"] < 8000 and not p.js("return !!document.querySelector('#eng-cad')"), "y con otro nombre también")
    p.goto(PAGE)
    ask(p, "/build", d)
    r = got(p)
    ok(r.get("st") == 200 and r["ms"] < 1500 and log(p)[0]["by"] == "memory" and not state(p)["worker"], "al volver otro día sigue ahí, sin calcular", r)
    ask(p, "/build", changed(infill=-5, material="???"))
    r = got(p)
    print("        diseño raro:", r)
    ok(not p.errors, "sin errores de consola", p.errors[:3])
    p.close()


def cad_cancelar():
    p = still(page("", fake={}, lang=None))
    d = changed()
    ask(p, "/build", d, "a")
    answer3d(p, "")
    ok(got(p, "a").get("err") == "AbortError", "«Cancelar» en la pregunta cancela")
    p.js("window.__c = new AbortController(); window.b = null; fetch('/api/plane/build', { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: __c.signal, body: %s }).catch((e) => { window.b = e.name; })" % json.dumps(json.dumps(d)))
    answer3d(p)
    ok(p.wait("(document.getElementById('eng-cad') || {}).innerText && planeEngine.log.some((x) => x.job)", 300), "está calculando")
    p.js("window.__n = __fake.ended; __c.abort()")
    ok(p.wait("window.b === 'AbortError' && __fake.ended > __n && !document.getElementById('eng-cad')", 3), "cancelar cierra los workers en el acto")
    ask(p, "/build", d)
    ok(p.wait("document.querySelector('#eng-cad button')", 60), "a la segunda ya no pregunta")
    p.click("#eng-cad button")
    r = got(p, t=300)
    ok(r.get("st") == 200 and log(p)[0]["by"] == "server", "«Que lo haga el servidor» lo pasa al servidor", r)
    p.close()


def cad_respaldo():
    p = still(page("", fake={"oom3d": 1}, lang=None))
    ask(p, "/build", changed())
    answer3d(p)
    r = got(p, t=600)
    ok(r.get("st") == 200 and log(p)[0]["by"] == "cad", "un worker sin memoria: se repite ese trabajo y termina aquí", r)
    p.close()
    p = still(page("", fake={"oom3d": 99}, lang=None))
    ask(p, "/build", changed())
    answer3d(p)
    r = got(p, t=600)
    ok(r.get("st") == 200 and r["app"] is None and log(p)[0]["by"] == "server", "sin memoria una y otra vez: lo hace el servidor", (r, log(p)))
    p.goto(PAGE)
    ok(state(p)["cad"] == "MemoryError", "y se recuerda en la siguiente visita", state(p)["cad"])
    p.close()
    p = still(page("", block="files.pythonhosted.org", lang=None))
    ask(p, "/build", changed(infill=18))
    answer3d(p)
    r = got(p, t=600)
    ok(r.get("st") == 200 and log(p)[0]["by"] == "server", "PyPI no responde: lo hace el servidor", r)
    p.close()


def cad_muerta():
    """La pestaña se quedó sin memoria calculando (el navegador la cierra sin avisar): queda la señal y la vez siguiente lo hace el servidor. Si es otra pestaña que sigue en ello, no."""
    p = still(page("", lang=None))
    p.js("localStorage.setItem('mech3d.plane.engine_cad_run', '1'); localStorage.setItem('mech3d.plane.engine_cad', '\"here\"'); navigator.locks.request('mech3d.plane.engine_cad_run', { mode: 'shared' }, () => new Promise((ok) => { window.__free = ok; }))")
    ask(p, "/build", changed(infill=21), "a", abort_ms=20000)
    ok(p.wait("(document.getElementById('eng-cad') || {}).innerText", 18), "otra pestaña está calculando: aquí también se puede")
    got(p, "a")
    p.js("__free(); await new Promise((r) => setTimeout(r, 300)); localStorage.setItem('mech3d.plane.engine_cad_run', '1')")
    ask(p, "/build", changed(infill=22))
    r = got(p, t=300)
    ok(r.get("st") == 200 and log(p)[0]["by"] == "server" and state(p)["cad"] == "se quedó sin memoria", "murió la vez anterior: lo hace el servidor y se recuerda", (r, state(p)["cad"]))
    p.close()


if __name__ == "__main__":
    if not hasattr(Page, "close"):
        Page.close = lambda self: self.p.kill()
    for n in sys.argv[2:] or ("respuestas", "perfiles", "cancelar", "respaldo", "memoria", "lento", "visita"):
        print(n, flush=True)
        globals()[n]()
    print(f"{N[0]} comprobaciones, {len(BAD)} mal", BAD)
    sys.exit(bool(BAD))
