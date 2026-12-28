"""Todas las formas de entrar al taller como alguien nuevo, con la ventana «Modo» (Avanzado o Simple).   python entradas.py URL [caso…]"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page as _P  # noqa: E402

mal = 0


class Page(_P):
    def goto(s, u):
        s.ws.call("Page.navigate", url=u)
        return s.wait("document.readyState==='complete'", 30)


def ok(q, v, x=""):
    global mal
    mal += not v
    print("bien" if v else "MAL ", q, x if not v else "", flush=True)


E = "return [!!document.querySelector('#s-modo[open]'),document.documentElement.classList.contains('simple')?'simple':'full',[...document.querySelectorAll('dialog[open]')].map(d=>d.id).join(),[...document.querySelectorAll('#ui-sw button,#ui-tel')].filter(b=>b.offsetParent).map(b=>b.innerText).join()]"
W = "/workshop#new=biplane&span=1000&make=foamboard"
C = {"nuevo": ("/workshop", "full", 1366, 768, "es"), "simple": ("/workshop", "simple", 1366, 768, "es"), "cierra": ("/workshop", "esc", 1366, 768, "es"), "portada": (W, "full", 1366, 768, "es"),
     "portada_simple": (W, "simple", 1366, 768, "es"), "comunidad": ("/workshop#community", None, 1366, 768, "es"), "tengo": ("/workshop#tengo", None, 1366, 768, "es"),
     "tel": ("/workshop", "full", 390, 844, "en"), "tel_simple": ("/workshop#new=trainer&make=print3d", "simple", 360, 740, "es")}
B = sys.argv[1].rstrip("/")
for n in sys.argv[2:] or C:
    u, q, w, h, lang = C[n]
    p = Page(B + u, w, h, mobile=w < 700, lang=lang, ui=None, ask=True)
    p.wait("window.plane&&window.plane.simple&&document.documentElement.classList.contains('s-ready')", 60)
    time.sleep(2.5)
    s = p.js(E)
    ok(f"{n}: {'pregunta' if q else 'no pregunta todavía'}, y detrás está Avanzado", s[0] == bool(q) and s[1] == "full", s)
    if q:
        p.key("Escape") if q == "esc" else p.click(f"#s-modo [data-q={q}]")
        time.sleep(3)
        s, m = p.js(E), "simple" if q == "simple" else "full"
        ok(f"{n}: queda en {m} y el botón dice a cuál se cambia", not s[0] and s[1] == m and bool(s[3]), s)
        ok(f"{n}: {'sigue con la galería' if u == '/workshop' else 'abre el avión pedido'}", ("gal" in s[2]) == (u == "/workshop"), s)
        p.js("const g=document.querySelector('#gal[open]'); if(g) window.plane.gallery.close(); return 1")
        time.sleep(1)
        p.js("location.reload();return 1")
        time.sleep(1)
        p.wait("window.plane&&window.plane.simple&&document.documentElement.classList.contains('s-ready')", 60)
        time.sleep(2)
        s = p.js(E)
        ok(f"{n}: al recargar no pregunta y sigue igual", not s[0] and s[1] == m, s)
        c = p.js("const c=window.plane.design().cuts;return (c.wing||[]).length+(c.fuselage||[]).length")
        ok(f"{n}: el avión sigue cortado", c > 0 or "foamboard" in u, c)
    p.pump()
    e = [x for x in p.errors if "cloudflareinsights" not in x]
    ok(f"{n}: consola limpia", not e, e[:2])
    p.close()
print("mal:", mal)
sys.exit(mal > 0)
