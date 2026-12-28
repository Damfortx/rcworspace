"""Lo que cuesta traducir: tiempo hasta poder usar la página y milisegundos por fotograma, en inglés y en español. Uso: python3 perf.py [URL]"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ui_cdp import Page  # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8142/avion"
D = json.load(open(os.path.join(HERE, "..", "designs", "trainer.json")))["designs"]["def"]
p = Page(URL + "?lang=es", 1366, 768, lang=None)
T = {"es": [], "en": []}
for i in range(3):
    for g in ("es", "en"):
        t0 = time.time()
        p.goto(f"{URL}?lang={g}")
        T[g].append(round(time.time() - t0, 2))
        s = p.js("return JSON.stringify(i18n.stats())")
print("hasta poder usarla (s):", T, "\n último inglés:", s)
FR = """
const a = i18n.stats(), t0 = performance.now(); let n = 0, worst = 0, last = t0;
await new Promise((ok) => { const f = () => { const t = performance.now(); worst = Math.max(worst, t - last); last = t; n++; if (t - t0 > 6000) ok(); else requestAnimationFrame(f); }; requestAnimationFrame(f); });
const b = i18n.stats(); return { fotogramas: n, ms_por_fotograma: +(6000 / n).toFixed(1), traducir_ms_por_fotograma: +((b.ms - a.ms) / n).toFixed(3), nodos: b.nodes - a.nodes, peor: Math.round(worst) };
"""
for g in ("en", "es", "en", "es"):
    p.js(f"await i18n.set('{g}'); window.plane.load({json.dumps(D)}); window.plane.method('print3d'); return 1")
    p.settle(400)
    print(g, "quieta      ", p.js(FR))
    p.js("window.plane.radio.open(); await window.plane.radio.auto(); await window.plane.radio.settled(); window.plane.radio.tab('test'); window.plane.radio.test('all'); return 1")
    time.sleep(0.5)
    print(g, "moviendo mandos", p.js(FR))
    p.js("window.plane.radio.close(); return 1")
p.close()
