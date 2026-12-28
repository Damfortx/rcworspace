"""BALSA, biplanos en la página: Chrome sin ventana y el cálculo de verdad. `.venv/bin/python docs/avion/tests/test_balsa_bi_ui.py [--shots CARPETA] [--url http://…/avion] [movil pc armar reglas]`
Sin --url arranca (y cierra) su servidor en el puerto de la variable PORT, o en el 8262.
movil: el biplano en un teléfono y en inglés, de «Balsa» a la descarga.  pc: lo mismo en Avanzado, en español.  armar: todos los pasos en móvil, con el ala de arriba que
llega sola a su sitio.  reglas: la página y Python dicen lo mismo (qué sale y por qué no) con el biplano cambiado de 24 maneras."""
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [HERE, ROOT]
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
arg = lambda k, v=None: A[A.index(k) + 1] if k in A else v
PORT = int(os.environ.get("PORT", 8262))
URL, SH = arg("--url", f"http://127.0.0.1:{PORT}/avion"), arg("--shots")
WHAT = [a for a in A if a in ("movil", "pc", "armar", "reglas")] or ["reglas", "movil", "pc", "armar"]
bad = 0


def chk(c, msg):
    global bad
    if not c:
        bad += 1
        print("  MAL", msg, flush=True)
    return bool(c)


def shot(p, n):
    if SH:
        os.makedirs(SH, exist_ok=True)
        time.sleep(0.5)
        p.shot(os.path.join(SH, n + ".png"))


def des(t, k="def"):
    return json.load(open(f"{HERE}/designs/{t}.json", encoding="utf-8"))["designs"][k]


def page(w, h, lang="es", ui="simple"):
    p = Page(URL, w, h, mobile=w < 1000, lang=lang, ui=ui)
    chk(p.wait("window.plane && window.plane.balsa", 120), "la página no carga")
    p.settle(600)
    p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); return 1")
    return p


def load(p, t, k="def"):
    p.js(f"window.plane.load({json.dumps(dict(des(t, k), build={'method': 'balsa'}))}); return 1")
    p.settle(1200)
    p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); return 1")
    return chk(p.wait("window.plane.balsa.state().ready", 90), f"{t}: no llegan las planchas: {p.js('return window.plane.balsa.state()')}")


def movil():
    for t in ("biplane", "bipe_aero"):
        p = page(390, 844, "en")
        try:
            load(p, t)
            chk(p.js("return window.plane.balsa.support().ok"), f"{t}: la página dice que no sale")
            chk(p.js("return window.plane.method()") == "balsa", "no está en balsa")
            p.settle(2500)
            shot(p, f"movil_{t}")
            p.js("window.__dl = []; const c = URL.createObjectURL; URL.createObjectURL = (b) => { window.__dl.push(b.size); return c.call(URL, b); }; window.plane.simple.stage(2); return 1")
            p.settle(1500)
            shot(p, f"movil_{t}_hacerlo")
            T = p.js("return document.body.innerText")
            chk("Beta" in T, "falta Beta")
            chk(p.js("return document.documentElement.scrollWidth <= innerWidth + 1"), f"{t}: la página se sale de lado")
            for f in ("svg", "plan"):                        # (los nombres de balsaui.js: get(f))
                p.js(f"try {{ await window.plane.balsa.get({json.dumps(f)}) }} catch (e) {{ window.__e = String(e) }} return 1")
                p.settle(600)
            chk(len(p.js("return window.__dl")) == 2, f"{t}: no bajan los dos archivos")
            print(f"  {t}: archivos de {p.js('return window.__dl')} bytes", p.js("return window.__e || ''"))
            p.js("window.plane.simple.stage(3); return 1")
            p.settle(1200)
            shot(p, f"movil_{t}_armarlo")
            chk(not p.errors, f"consola {p.errors[:3]}")
        finally:
            p.close()


def pc():
    p = page(1366, 820, "es", "full")
    try:
        load(p, "biplane")
        p.settle(2500)
        shot(p, "pc_biplane")
        for v, n in (("side", "lado"), ("front", "frente")):
            p.js(f"document.querySelector('#vbar [data-view={v}]').click(); return 1")
            p.settle(1500)
            shot(p, f"pc_{n}")
        chk(not p.errors, f"consola {p.errors[:3]}")
    finally:
        p.close()


def armar():
    for t, w, h, lang in (("bipe_aero", 1280, 800, "es"), ("biplane", 390, 844, "en")):
        p = page(w, h, lang)
        F = "window.plane.fold."
        try:
            load(p, t)
            p.js(f"{F}open(); return 1")
            chk(p.wait(f"{F}state().steps > 0 && !{F}state().loading", 90), f"no abre: {p.js(f'return {F}state().error')}")
            S = p.js(f"return {F}data().steps.map((s) => [s.n, s.key, s.title, s.text])")
            print(f"  {t}: {len(S)} pasos")
            for n, key, title, text in S:
                if key not in ("ribs", "tips", "ail2", "up_web", "up_tips", "roof", "cabane", "mount", "ctrl", "upper", "film", "balance"):
                    continue
                p.js(f"{F}step({n}); return 1")
                p.settle(2600)
                chk(p.js(f"return {F}state().visible") > 0, f"paso {n} ({key}): no se ve nada")
                shot(p, f"armar_{t}_{n:02d}_{key}")
            chk(not p.errors, f"consola {p.errors[:3]}")
        finally:
            p.close()


def reglas():
    from mech3d import balsa
    import test_balsa_bi as T
    L = [(tag, t, mod) for tag, t, b, mod in T.RAROS]
    L += [("pegadas", "biplane", {"wing2": {"z": "-70"}}), ("muy separadas", "biplane", {"wing2": {"z": "+220"}}), ("muy corridas", "biplane", {"wing2": {"x": "+150"}}), ("muy adelantada", "biplane", {"wing2": {"x": "-90"}}),
          ("mucha incidencia", "biplane", {"wing2": {"incidence": 5}}), ("mucho diedro", "biplane", {"wing2": {"dihedral": 12}}), ("flecha", "bipe_aero", {"wing2": {"sweep": 160}}), ("arriba enorme", "biplane", {"wing2": {"span": 1700}}),
          ("arriba mínima", "biplane", {"wing2": {"span": 500}}), ("ala elíptica", "biplane", {"wing2": {"shape": "elliptic"}}), ("de papel", "triplane", {}), ("parasol", "parasol", {}), ("tándem", "tandem", {}), ("pequeño", "biplane", {"scale": 0.7})]
    p = page(1000, 700, "es", "full")
    n = 0
    try:
        for tag, t, mod in L:
            d = T.change(T.des(t, "def"), mod)
            got = p.js(f"""const D = {json.dumps(d)}; const G = await import('/static/plane/geom.js?v=3'), d = G.fillDefaults(D); let r;
                for (let k = 0; k < 60; k++) {{ r = window.plane.balsa.check(d); const A = [d.wing, d.wing2].map((w) => window.plane.airfoil(w.airfoil)); if (A.every((a) => a.status !== 'loading' && !('approx' in a))) break; await new Promise((q) => setTimeout(q, 100)); }}
                r = window.plane.balsa.check(d); return r;""")
            want = balsa.support(d)
            a, b = (sorted(w["code"] for w in q["why"]) for q in (got, want))
            n += got["ok"]
            chk(a == b, f"[{tag}] {t}: página {a}, Python {b}")
            print(f"  [{tag}] {t}: {b or 'sale'}")
        print(f"  reglas: {len(L)} aviones comparados, salen {n}")
    finally:
        p.close()


if __name__ == "__main__":
    srv = None
    if "--url" not in A:
        srv = subprocess.Popen([sys.executable, "-B", "-m", "uvicorn", "app.server:app", "--port", str(PORT), "--log-level", "warning"], cwd=ROOT)
        for _ in range(120):
            try:
                urllib.request.urlopen(URL, timeout=2)
                break
            except OSError:
                time.sleep(0.5)
    try:
        for w in WHAT:
            t0 = time.time()
            globals()[w]()
            print(f"{w}: {time.time() - t0:.0f} s", flush=True)
    finally:
        if srv:
            srv.terminate()
    print("TODO BIEN" if not bad else f"{bad} FALLOS")
    sys.exit(bool(bad))
