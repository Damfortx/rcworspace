"""Las fotos de la ayuda: el taller de verdad, en los dos idiomas.   python3 ayuda_fotos.py http://127.0.0.1:PUERTO [en|es] [tel] [cuáles…]   → app/static/plane/home/i/ayuda-*.webp. Después, node build.mjs"""
import base64
import io
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI + "/../tests")
from PIL import Image  # noqa: E402
from ui_cdp import Page  # noqa: E402

U, IDIOMAS = sys.argv[1].rstrip("/"), [a for a in sys.argv[2:] if a in ("en", "es")] or ["en", "es"]
SALE = os.path.join(AQUI, "../../../app/static/plane/home/i")
LISTO = "window.plane&&plane.ready()&&document.documentElement.classList.contains('s-ready')&&!!plane.simple"
FOLD = "(()=>{const s=plane.fold.state();return s.open&&!s.loading&&s.copies>0})()"
CALMA = "!/Working out|Calculando|Adding up|Sumando|Laying out|Repartiendo/.test(document.body.innerText)"
# avión, modo, qué se abre, hasta cuándo se espera
QUE = {
    "aviones": ("trainer", "simple", "plane.gallery.open({})", "!!document.querySelector('#gal[open]')"),
    "avion": ("twin_body", "simple", "plane.simple.stage(1)", CALMA),
    "vuela": ("trainer", "simple", "document.querySelector('[data-fz]').click()", "!!document.querySelector('#fz h2')"),
    "hacer": ("biplane&make=foamboard", "full", "0", "!/Working out|Calculando/.test(document.querySelector('#left').innerText)"),
    "armar": ("trainer&make=foamboard", "simple", "plane.fold.open()", FOLD),
    "comunidad": ("biplane", "simple", "await window.shared.open('com')", "true"),
    "avanzado": ("sport", "full", "plane.stepId('wing')", "true"),
}
for n in [a for a in sys.argv[2:] if a in QUE] or QUE:
    tipo, ui, haz, hasta = QUE[n]
    for l, tel in [(l, m) for l in IDIOMAS for m in (("" if "tel" not in sys.argv else None), "-tel") if m is not None]:
        p = Page(f"{U}/workshop#new={tipo}", *((390, 620) if tel else (1200, 720)), mobile=bool(tel), lang=l, ui=ui)
        try:
            p.wait(LISTO, 60); time.sleep(2.5); p.js(haz + ";return 1"); p.wait(hasta, 60); time.sleep(2)
            if n == "armar": p.js("plane.fold.glue(false);plane.fold.stage(2.55);return 1"); time.sleep(2)
            p.js("const s=document.createElement('style');s.textContent='#toasts,#cm-ask,#ayuda,.toast{display:none!important}.ind-marca{outline:0!important;box-shadow:none!important}';document.head.append(s);if(document.activeElement)document.activeElement.blur();return 1"); time.sleep(.6)
            if tel: p.ws.call("Emulation.setDeviceMetricsOverride", width=390, height=620, deviceScaleFactor=2, mobile=True); time.sleep(1.2)
            b = base64.b64decode(p.ws.call("Page.captureScreenshot", format="png")["result"]["data"])
            Image.open(io.BytesIO(b)).convert("RGB").save(f"{SALE}/ayuda-{n}-{l}{tel}.webp", quality=80, method=6)
            print(n, l, tel, os.path.getsize(f"{SALE}/ayuda-{n}-{l}{tel}.webp") // 1024, "KB", flush=True)
        finally:
            p.close()
