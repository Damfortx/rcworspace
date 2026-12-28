"""Lo común a las pruebas de la ventana (E3): Chrome sin ventana con ui_cdp.Page. Servidor: armar.sh CARPETA; uvicorn app.server:app --port 8249."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "../../../../.."))
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(ROOT, "docs/avion/tests"))
from ui_cdp import Page                                                          # noqa: E402
URL = os.environ.get("IMP_URL", "http://127.0.0.1:8249/avion"); M = os.environ.get("IMP_MUESTRAS", "/tmp/muestras"); SH = os.environ.get("IMP_CAPTURAS", "/tmp")
good, bad = 0, []
if os.environ.get("IMP_GPU"): from ui_gpu import on_gpu; on_gpu()                    # con la tarjeta gráfica: con la máquina llena, dibujar por programa tarda minutos


class Pg(Page):
    def goto(self, url): return True if url == "about:blank" else super().goto(url)


def ok(name, v, more=""):
    global good
    good += bool(v)
    if not v: bad.append(name)
    print("  bien " if v else "  MAL  ", name, "" if v else str(more)[:500], flush=True)
    return v


def page(w=1280, h=800, ui="simple", lang="en", first=False, type_="trainer", span=1000, url=None):
    p = Pg("about:blank", w, h, mobile=w < 700, lang=lang, ui=ui)
    if not first:
        p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=f"try{{localStorage.setItem('mech3d.plane.assist.seen','1');localStorage.getItem('mech3d.plane.ui')||localStorage.setItem('mech3d.plane.ui','\"{ui}\"')}}catch(e){{}}")
    p.goto(url or URL); assert p.wait("window.plane&&window.plane.simple&&document.documentElement.classList.contains('s-ready')&&document.querySelector('#f-model')", 90)
    if not first:
        p.js(f"window.plane.gallery.close();window.plane.chooseType('{type_}',{span});return 1"); p.wait("window.plane.ready()", 60); time.sleep(.6)
    return p


def S(p): return p.js("return window.planeImport.state()")
def G(p): return p.js("return window.planeImport.guide()")


def files(p, names, sel="#imp-file"):
    p.ws.call("DOM.enable"); r = p.ws.call("DOM.getDocument", depth=0)["result"]["root"]["nodeId"]
    n = p.ws.call("DOM.querySelector", nodeId=r, selector=sel)["result"]["nodeId"]
    return p.ws.call("DOM.setFileInputFiles", nodeId=n, files=[x if x.startswith("/") else os.path.join(M, x) for x in names])


def seen(p, sel):
    return p.js(f"""const e=document.querySelector({json.dumps(sel)});if(!e)return false;e.scrollIntoViewIfNeeded&&e.scrollIntoViewIfNeeded();const b=e.getBoundingClientRect();if(b.width<1||b.height<1)return false;
      const t=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);return !!t&&(e===t||e.contains(t))""")


def click(p, sel):
    if not seen(p, sel): ok(f"se puede pulsar {sel}", False, p.js(f"const e=document.querySelector({json.dumps(sel)});return e?JSON.stringify(e.getBoundingClientRect()):'no está'")); return
    r = p.rect(sel)
    for t, b, n in (("mouseMoved", "none", 0), ("mousePressed", "left", 1), ("mouseReleased", "left", 1)): p.ws.call("Input.dispatchMouseEvent", type=t, x=r[0], y=r[1], button=b, buttons=int(t == "mousePressed"), clickCount=n)
    time.sleep(.25)


def key(p, k, code=0, mods=0, text=""):
    for t in ("keyDown", "keyUp"): p.ws.call("Input.dispatchKeyEvent", type=t, key=k, code=k, windowsVirtualKeyCode=code, modifiers=mods, **({"text": text} if text and t == "keyDown" else {}))
    time.sleep(.12)


def load(p, names, how="menu"):
    if how == "menu": p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')", 20)
    files(p, names); return p.wait("['A','B'].includes(window.planeImport.state().scr)||document.querySelector('#imp .ie')", 90)


def ver_guia(p):
    """recién hecho el avión, el modelo queda guardado pero oculto; se enciende como lo haría una persona (en el teléfono sólo hay un botón)"""
    ok("recién hecho se ve el avión, sin el modelo encima", G(p) and not G(p)["visible"], G(p)); tel = not p.js("const e=document.querySelector('#imp-chip [data-c=eye]');return !!e&&e.getBoundingClientRect().width>0")
    click(p, "#imp-chip [data-c=more]" if tel else "#imp-chip [data-c=eye]"); ok("«Tu modelo» lo enseña", p.wait("window.planeImport.guide().visible", 5), G(p))
    if tel: click(p, "#imp-chip [data-c=more]")


def shot(p, n): time.sleep(.5); return p.shot(os.path.join(SH, n + ".png"))


def kill(p):
    try: p.close()
    except Exception: p.p.kill()


def end():
    print(f"{good} bien, {len(bad)} mal", *bad, sep="\n   "); sys.exit(bool(bad))
