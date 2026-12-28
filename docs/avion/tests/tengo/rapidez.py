"""Cuánto tarda la cuenta de «Lo que ya tengo» en Chrome, en el PC y con el procesador frenado como en un teléfono modesto.
  python docs/avion/tests/tengo/rapidez.py http://127.0.0.1:8625/ [freno, por defecto 5]"""
import json
import os
import re
import sys
import urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402


class Pg(Page):
    def goto(s, u):
        s.ws.call("Page.navigate", url=u)
        return u == "about:blank" or s.wait("document.readyState==='complete'", 40)


U = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8625/"
F = float(sys.argv[2]) if len(sys.argv) > 2 else 5
MOT = [{"id": "a2212_1400"}, {"id": "a2212_1000"}, {"id": "m1806"}, {"id": "d2836_1120"}, {"id": "x2216_1250"}, {"talla": "2205", "kv": 2300}, {"edf": 64}, {"id": "d3542_1000"}]
YO = [dict(m and {"motor": m}, con=c, fil=f, bat=b) for m in MOT for c, f in ((["print3d"], "lw"), (["print3d"], "pla"), (["foamboard"], "lw"), (["print3d", "foamboard"], "lw")) for b in ([{"s": 3, "mah": 2200}], [])]
JS = """window.R=null;(async()=>{const m=await import('@BASE@tengo_calc.js?v=1');const Y=%s,o=[];for(const y of Y){const t=performance.now();m.calcula(y);o.push(performance.now()-t)}window.R=o})().catch(e=>{window.R=String(e.stack||e)});return 1""" % json.dumps(YO)
BASE = re.search(r"/s/\w+/plane/", urllib.request.urlopen(U).read().decode())
JS = JS.replace("@BASE@", BASE.group(0) if BASE else "/static/plane/")
mal = 0
for nombre, freno, tope in (("PC", 1, 150), (f"teléfono (procesador entre {F:g})", F, 500)):
    p = Pg("about:blank", 390, 844, mobile=freno > 1, lang=None, ui=None)
    try:
        p.goto(U + "workshop")          # (la portada no deja cargar módulos)
        p.wait("window.plane&&plane.ready&&plane.ready()", 60)
        p.wait("document.readyState==='complete'", 40)
        p.ws.call("Emulation.setCPUThrottlingRate", rate=freno)
        p.js(JS)
        p.wait("window.R", 100)
        r = p.js("return window.R")
        if isinstance(r, str):
            sys.exit(r)
        s = sorted(r)
        k = max(range(len(r)), key=lambda i: r[i])
        print(f"{nombre}: la primera {r[0]:.0f} ms; las demás, mediana {s[len(s) // 2]:.0f}, p90 {s[int(len(s) * .9)]:.0f}, peor {s[-1]:.0f} ms ({json.dumps(YO[k])}); tope {tope}")
        mal += s[-1] > tope
    finally:
        p.close()
sys.exit(1 if mal else 0)
