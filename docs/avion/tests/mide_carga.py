"""Mide la carga con red de teléfono, alternando variantes, y da medianas.
    mide_carga.py taller|sim 4g|lento PASADAS nombre=URL [nombre=URL…] [--en] [--spki HUELLA]
La red de los workers también se limita (red4g.py no lo hace) y se cuentan bytes y peticiones de verdad (lo que sale de la caché, no).
fcp: primer contenido · plano: existe el avión · listo: plane.ready() · sim: el simulador deja despegar. KB y peticiones: hasta «listo» (o «sim») y a los 3 s."""
import json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ui_cdp
from ui_cdp import Page
A = [x for x in sys.argv[1:] if not x.startswith("--")]
if "--spki" in sys.argv:
    h = sys.argv[sys.argv.index("--spki") + 1]; A.remove(h); ui_cdp.GL.append("--ignore-certificate-errors-spki-list=" + h)
que, perf, n = A[0], A[1], int(A[2]); V = [x.split("=", 1) for x in A[3:]]; lang = "en" if "--en" in sys.argv else "es"
P = {"4g": (100, 4e6 / 8, 1.5e6 / 8, 2), "lento": (300, 1.2e6 / 8, .5e6 / 8, 4)}[perf]
Page.goto = lambda s, u: None
Page.pump = lambda s: None
SRC = """try{localStorage.setItem('mech3d.nostats','1')}catch(e){}window.__m={};{const t=setInterval(()=>{const m=window.__m,n=Math.round(performance.now());try{
if(!m.plano&&window.plane&&plane.radio)m.plano=n;if(!m.listo&&window.plane&&plane.ready&&plane.ready())m.listo=n;const U=window.simulador&&simulador.ui&&simulador.ui.estado();if(!m.sim&&U&&U.f==='antes')m.sim=n}catch(e){}},25)}"""


def una(url):
    p = Page("about:blank", 390, 844, lang=lang, ui="simple", mobile=True); W = p.ws; w = W.call
    net = dict(offline=False, latency=P[0], downloadThroughput=P[1], uploadThroughput=P[2]); R0, req, fin, wk = W.recv, {}, [], [0]
    def rec():
        m = R0(); k = m.get("method"); q = m.get("params", {})
        if k == "Target.attachedToTarget":
            for me, a in (("Network.enable", {}), ("Network.emulateNetworkConditions", net), ("Runtime.runIfWaitingForDebugger", {})):
                W.id += 1; W.send({"id": W.id, "method": me, "params": a, "sessionId": q["sessionId"]})
            wk[0] += 1
        elif k == "Network.requestWillBeSent": req[q["requestId"]] = q["request"]["url"]
        elif k == "Network.requestServedFromCache": req.pop(q["requestId"], None)
        elif k == "Network.responseReceived" and (q["response"].get("fromDiskCache") or q["response"].get("fromPrefetchCache")): req.pop(q["requestId"], None)
        elif k == "Network.loadingFinished" and q["requestId"] in req and not req[q["requestId"]].startswith(("data:", "blob:")): fin.append((time.time(), q["encodedDataLength"], req[q["requestId"]]))
        return m
    W.recv = rec
    w("Network.enable"); w("Network.setCacheDisabled", cacheDisabled=False); w("Network.emulateNetworkConditions", **net); w("Emulation.setCPUThrottlingRate", rate=P[3])
    w("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=True, flatten=True); w("Page.addScriptToEvaluateOnNewDocument", source=SRC)
    t = time.time(); w("Page.navigate", url=url + ("#sim" if que == "sim" else "")); meta = "sim" if que == "sim" else "listo"; t1 = None
    while time.time() - t < 80:
        if p.js(f"return !!window.__m.{meta}", raise_=False) is True: t1 = time.time(); break
        time.sleep(.1)
    k1 = len(fin), sum(x[1] for x in fin); t2 = time.time() + 3
    while time.time() < t2: p.js("return 1", raise_=False); time.sleep(.1)
    m = p.js("const f=performance.getEntriesByName('first-contentful-paint')[0];return {...window.__m,fcp:f?Math.round(f.startTime):null,log:((window.planeEngine||{}).log||[]).map(x=>[x.path,x.by])}")
    p.close(); m.update(top=[f"{b//1000} {u[21:80]}" for _, b, u in sorted(fin, key=lambda x: -x[1])[:22]], pet=k1[0], KB=round(k1[1] / 1000), pet3=len(fin), KB3=round(sum(x[1] for x in fin) / 1000), workers=wk[0]); return m


R = {k: [] for k, _ in V}
for i in range(n):
    for k, u in (V if i % 2 == 0 else V[::-1]):
        r = una(u); R[k].append(r); print(" ", i, k, {x: y for x, y in r.items() if x not in ("log", "top") or "--top" in sys.argv}, "carga", os.getloadavg()[0], flush=True)
for k in R:
    med = {x: statistics.median([r[x] for r in R[k] if r.get(x) is not None] or [0]) for x in ("fcp", "plano", "listo", "sim", "pet", "KB", "pet3", "KB3", "workers")}
    print(que, perf, lang, k, "MEDIANA", json.dumps(med), "n", len(R[k]), flush=True)
