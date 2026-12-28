"""«Convertir» en Chrome: qué sale por la red (página y Workers), si un Worker podría hablar con alguien, memoria de verdad, cancelar, quedarse sin memoria y un cálculo que no acaba.
   python chrome.py <raíz> <url> <modelo.stl> red|cancelar|memoria|tiempo"""
import json, os, sys, threading, time
R, U, F, Q = sys.argv[1:5]; sys.path.insert(0, os.path.join(R, "docs/avion/tests")); import ui_cdp
mal = 0
def ok(q, v, x=""):
    global mal; mal += not v; print(("  bien  " if v else "  MAL   ") + q + (f"  [{x}]" if x != "" else ""), flush=True)
class P(ui_cdp.Page):
    """además de la página, sus Workers: cada uno se para al nacer hasta que se le mira la red"""
    def espia(s): s.w, s.req, s.vivos, s.muertos = s.w, [], {}, {}; s.crudo = s.ws.recv; s.ws.recv = s.oye; s.n = 10 ** 6; s.ws.call("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=True, flatten=True)
    def manda(s, sid, m, **p): s.n += 1; s.ws.send({"id": s.n, "method": m, "params": p, "sessionId": sid}); return s.n
    def oye(s):
        m = s.crudo(); k = m.get("method")
        if k == "Target.attachedToTarget": i = m["params"]; s.vivos[i["sessionId"]] = i["targetInfo"]["url"].split("/")[-1].split("?")[0]; s.manda(i["sessionId"], "Network.enable"); s.manda(i["sessionId"], "Runtime.enable"); s.manda(i["sessionId"], "Runtime.runIfWaitingForDebugger")
        elif k == "Target.detachedFromTarget": s.muertos[m["params"]["sessionId"]] = (s.vivos.pop(m["params"]["sessionId"], "?"), time.time())
        elif k == "Network.requestWillBeSent": r = m["params"]["request"]; s.req.append((time.time(), s.vivos.get(m.get("sessionId"), "página"), r["method"], r["url"], len(r.get("postData", "")), r.get("hasPostData", False)))
        elif k and k.startswith("Network.webSocket"): s.req.append((time.time(), "ws", "WS", json.dumps(m["params"])[:80], 1, True))
        if m.get("id", 0) >= 10 ** 6: s.resp = getattr(s, "resp", {}); s.resp[m["id"]] = m
        return m
    def en(s, sid, js, t=20):
        i = s.manda(sid, "Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True); f = time.time() + t
        while time.time() < f:
            s.js("return 1")
            if i in getattr(s, "resp", {}): return s.resp[i]
            time.sleep(.05)
def ram(pid):
    """MB de verdad (PSS) de ese Chrome y todos sus hijos, y cuál es el mayor"""
    hijos, L = {}, []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try: hijos.setdefault(int(open(f"/proc/{d}/stat").read().rsplit(")", 1)[1].split()[1]), []).append(int(d))
            except OSError: pass
    q = [pid]
    while q:
        p = q.pop(); q += hijos.get(p, [])
        try: L.append(sum(int(l.split()[1]) for l in open(f"/proc/{p}/smaps_rollup") if l.startswith("Pss:")) / 1024)
        except OSError: pass
    return round(sum(L)), round(max(L or [0]))
fase = lambda p: p.js("const s = window.planeConvert && window.planeConvert.state(); return s ? s.phase : null")
def hasta(p, L, s=200):
    t = time.time()
    while time.time() - t < s:
        if fase(p) in L: return time.time() - t
        time.sleep(.05)
    return None
def sube(p): p.js("window.planeImport.open(); return 1"); p.wait("!!document.querySelector('#imp-file')", 30); r = p.ws.call("DOM.getDocument")["result"]["root"]["nodeId"]; n = p.ws.call("DOM.querySelector", nodeId=r, selector="#imp-file")["result"]["nodeId"]; p.ws.call("DOM.setFileInputFiles", files=[os.path.abspath(F)], nodeId=n); p.wait("window.planeImport.state().scr === 'A' && !window.planeImport.state().measuring", 60); p.wait("!!document.querySelector('[data-a=convert]:not([hidden])')", 20); time.sleep(.5)
p = P(U + "/workshop?t=1", 1280, 800, lang="es")
try:
    p.espia(); time.sleep(6); m0 = ram(p.p.pid); pico = [0, 0]; fin = threading.Event()
    def mira():
        while not fin.is_set(): r = ram(p.p.pid); pico[0], pico[1] = max(pico[0], r[0]), max(pico[1], r[1]); time.sleep(.25)
    n0 = len(p.req); sube(p); t0 = time.time()
    if Q == "red":
        threading.Thread(target=mira, daemon=True).start(); p.click("[data-a=convert]"); s = hasta(p, ("done", "fail")); ok("termina", fase(p) == "done", f"{s:.1f} s"); fin.set(); ok("memoria", pico[0] - m0[0] < 1500, f"antes {m0[0]} MB, pico {pico[0]} MB; el proceso mayor {pico[1]} MB")
        L = p.req[n0:]; fuera = [r for r in L if not r[3].startswith((U, "blob:", "data:"))]; con = [r for r in L if r[2] != "GET" or r[4] or r[5]]; ok("desde que se elige el archivo, ninguna petición lleva datos", not con, con[:3]); ok("ni sale de nuestra dirección", not fuera, fuera[:3]); lar = [r for r in L if len(r[3]) > 200 and r[3].startswith("http")]; ok("ni lleva nada raro en la dirección", not lar, lar[:2]); print("   peticiones:", len(L), sorted({r[3].replace(U, "").split("?")[0] for r in L if r[3].startswith("http")})[:40]); print("   al servidor (no archivos):", [(round(r[0] - t0, 1), r[1], r[3].replace(U, "")) for r in L if "/api/" in r[3]]); print("   Workers:", sorted(p.vivos.values()))
        for sid, n in list(p.vivos.items()):
            for d in (U + "/api/x", "https://example.com/x"): k = len(p.req); r = p.en(sid, f"fetch({json.dumps(d)}, {{method:'POST', body:'malla'}}).then(() => 'SALIÓ', (e) => 'no: ' + e.message)"); v = (r or {}).get("result", {}).get("result", {}).get("value"); print("   ", n, d.replace(U, ""), "→", v); (ok(f"{n} no puede hablar con {'nadie de fuera' if 'example' in d else 'nosotros'}", v is not None and v.startswith("no")) if "example" in d or n in ("importconv_worker.js", "importmesh_worker.js") else 0)
    elif Q == "cancelar":
        vueltas = []
        for k, esp in enumerate((0.15, 0.6, 2.0, 4.0, 4.0, 4.0, 4.0)):
            if k: sube(p)
            p.click("[data-a=convert]"); te = time.time()
            while time.time() - te < esp: p.js("return 1"); time.sleep(.01)
            v = [s for s, n in p.vivos.items() if n.startswith("importconv")]; f = fase(p); b = p.js("const b = [...document.querySelectorAll('#conv button')].find((e) => e.offsetParent && /cancel|stop/.test(e.dataset.a || '')); return b ? b.dataset.a : null"); t = time.time(); p.js("document.querySelector('#conv').close(); return 1"); f2 = time.time() + 5
            while any(s in p.vivos for s in v) and time.time() < f2: p.js("return 1"); time.sleep(.01)
            q = max([p.muertos[s][1] - t for s in v if s in p.muertos] or [0]); ok(f"cerrar a los {esp} s ({f}, botón {b}): mueren los {len(v)} Workers", not any(s in p.vivos for s in v) and q < .3, f"{1000 * q:.0f} ms")
            p.ws.call("HeapProfiler.collectGarbage"); time.sleep(.6); vueltas.append(ram(p.p.pid)[0])
        p.ws.call("HeapProfiler.collectGarbage"); time.sleep(2); m = ram(p.p.pid); ok("y la memoria no crece de una vez a otra", m[0] < vueltas[3] + 60, f"antes {m0[0]} MB; tras cada vuelta {vueltas}; al final {m[0]}")
    elif Q in ("memoria", "tiempo"):
        p.click("[data-a=convert]"); hasta(p, ("make",), 60); time.sleep(.3); v = [s for s, n in p.vivos.items() if n == "importconv_worker.js"]
        for s in v: p.manda(s, "Runtime.evaluate", expression="self.Float32Array = self.Int32Array = self.Uint32Array = self.Float64Array = class { constructor() { throw new RangeError('Array buffer allocation failed'); } }; 1" if Q == "memoria" else "for (;;) {}")
        if Q == "memoria":                                                  # los Workers nuevos nacen igual de mal
            viejo = p.oye
            def oye2():
                m = viejo()
                if m.get("method") == "Target.attachedToTarget" and "importconv_worker" in m["params"]["targetInfo"]["url"]: p.manda(m["params"]["sessionId"], "Runtime.evaluate", expression="setTimeout(() => { self.Float32Array = self.Int32Array = self.Uint32Array = self.Float64Array = class { constructor() { throw new RangeError('Array buffer allocation failed'); } }; }, 0); 1")
                return m
            p.ws.recv = oye2
        s = hasta(p, ("fail", "done"), 330); d = p.js("return {f: window.planeConvert.state().phase, e: window.planeConvert.state().err, t: document.querySelector('#conv').innerText.replace(/\\s+/g, ' ').slice(0, 1500), b: (document.querySelector('.cv-dl') || {getAttribute: () => 'no hay'}).getAttribute('aria-disabled')}"); print("  ", s and round(s, 1), "s", d["f"], d["e"]); ok("lo dice y no deja bajar", d["f"] == "fail" and d["b"] != "false" and d["b"] is not None, d["t"][:700])
    ok("consola limpia", not [e for e in p.errors if "Content Security" not in e and "Failed to fetch" not in e and "example.com" not in e and "/api/x" not in e], [e[:200] for e in p.errors][:3])
finally: p.close()
print("MAL:", mal); sys.exit(1 if mal else 0)
