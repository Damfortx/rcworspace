#!/usr/bin/env python3
"""Revisión en Chrome sin ventana, con un intermediario que apunta TODO lo que la pestaña manda al servidor.
    python3 rev/navegador.py [--raiz CARPETA] [--malos CARPETA de e1/malicia.mjs]     puertos 8250 (servidor) y 8251 (intermediario)"""
import os, re, shutil, socket, subprocess, sys, tempfile, threading, time, json, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); UP = os.path.dirname(HERE); sys.dont_write_bytecode = True; sys.path[:0] = [UP, os.path.join(UP, "e3")]
arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
root, tmp = os.path.abspath(arg("--raiz", os.path.join(UP, "../../../.."))), tempfile.mkdtemp(prefix="rev-"); os.environ.update(IMP_URL="http://127.0.0.1:8251/workshop", IMP_MUESTRAS=tmp + "/m", IMP_CAPTURAS=tmp)
import test_import                                                                 # noqa: E402
import base                                                                        # noqa: E402
from base import S, click, files, kill, load, ok, page                             # noqa: E402
SENT = []                                                                          # [(hora, bytes)] del navegador al servidor


def pipe(a, b, log):
    try:
        while True:
            d = a.recv(65536)
            if not d: break
            if log: SENT.append((time.time(), d))
            b.sendall(d)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass


def proxy():
    L = socket.socket(); L.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); L.bind(("127.0.0.1", 8251)); L.listen(64)
    def go():
        while True:
            c, _ = L.accept(); s = socket.create_connection(("127.0.0.1", 8250)); [threading.Thread(target=pipe, args=q, daemon=True).start() for q in ((c, s, True), (s, c, False))]
    threading.Thread(target=go, daemon=True).start()


def since(t): return b"".join(d for u, d in SENT if u >= t)
def lines(t): return re.findall(rb"(?:GET|POST|PUT|HEAD|DELETE) (\S+) HTTP", since(t))


GAP = "window.__g=0;let a=performance.now();const m=new MessageChannel();m.port1.onmessage=()=>{const t=performance.now();window.__g=Math.max(window.__g,t-a);a=t;m.port2.postMessage(0)};m.port2.postMessage(0);return 1"
B_READY = test_import.B_READY
try:
    subprocess.run(["node", HERE + "/hacer.mjs", tmp + "/m"], check=True); srv = test_import.server(root, 8250, tmp); proxy()
    for _ in range(300):
        try: urllib.request.urlopen("http://127.0.0.1:8250/workshop", timeout=2); break
        except Exception: time.sleep(.2)
    # 1. nada del archivo sale
    for f in ("normal.stl", "normal.obj", "normal.3mf"):
        p = page()
        try:
            p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')"); time.sleep(1); t = time.time(); files(p, [f]); ok(f"{f}: se abre", p.wait("window.planeImport.state().scr==='A'", 60), S(p)); time.sleep(.5)
            ok("  con el archivo abierto sólo se piden piezas de la página", all(re.match(rb"/(static|s/\w+)/plane/import\w+\.js", x) for x in lines(t)), lines(t))
            W = next(x.decode() for x in lines(t) if b"importmesh_worker" in x)
            click(p, "#imp [data-a=like]"); p.wait(B_READY, 60); p.wait("document.querySelector('#imp [data-a=use]').getAttribute('aria-disabled')!=='true'", 60); click(p, "#imp [data-a=use]"); ok("  se usa", p.wait("window.planeImport.guide()&&!window.planeImport.state().open", 30), (S(p), p.js("return document.querySelector('#imp .ibody')?.innerText?.slice(0,200)"))); p.wait("window.plane.ready()", 60); p.js("window.plane.set('wing.dihedral',4);return 1"); time.sleep(2); link = p.js("return await window.plane.simple.link()"); time.sleep(1); ok("  el enlace de compartir no lo lleva", "MARCASECRETA" not in link and len(link) < 9000, len(link))
            raw = since(t); big = [len(x) for x in raw.split(b"\r\n\r\n")]; ok("  ni la marca ni el nombre en ningún byte enviado", b"MARCASECRETA" not in raw and b"normal." not in raw and b"import-guide" not in raw); ok(f"  {len(raw)} bytes en total hacia el servidor (el archivo tiene {os.path.getsize(tmp + '/m/' + f)})", len(raw) < 120000, (len(raw), sorted(big)[-3:])); print("    pedidos:", sorted({x.split(b'?')[0].decode() for x in lines(t)}))
            other = [u for u in p.js("return performance.getEntriesByType('resource').map(r=>r.name)") if not u.startswith(("http://127.0.0.1:8251/", "blob:", "data:", "https://cdn.jsdelivr.net/npm/three@0.160.0/"))]; ok("  ningún otro dominio (three.js viene de donde siempre)", not other, other); p.pump(); ok("  consola limpia, sin avisos de la CSP", not p.errors and not p.failed and p.js("return window.__pwn===undefined"), (p.errors[:3], p.failed[:3]))
        finally: kill(p)
    # 2. el Worker de verdad no tiene red, ni con un módulo suyo que lo intente
    r = urllib.request.urlopen("http://127.0.0.1:8250" + W); ok("CSP del Worker sin red", r.headers.get("Content-Security-Policy", "").startswith("default-src 'none'"), r.headers.get("Content-Security-Policy"))
    # 3. nombres a mala idea
    p = page()
    try:
        for n in sorted(os.listdir(tmp + "/m")):
            if n.startswith(("normal", "millon")): continue
            load(p, [n]); time.sleep(.3); a = p.js("return [window.__pwn===undefined,window.planeImport.state().scr,document.documentElement.outerHTML.includes('__pwn'),document.querySelectorAll('img[src=x]').length]"); ok(f"nombre {n[:40]!r}", a[0] and a[1] == "A" and not a[2] and not a[3], a); p.js("document.querySelector('#imp [data-a=close]')?.click();return 1"); time.sleep(.3)
    finally: kill(p)
    # 4. un millón de triángulos: la pestaña sigue viva, y se puede cancelar
    p = page()
    try:
        p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')"); time.sleep(1); p.js(GAP); t = time.time(); files(p, ["millon.stl"]); time.sleep(.5); p.js("window.__g=0;return 1"); c = p.wait("window.planeImport.state().scr==='wait'", 5); q = p.wait("window.planeImport.state().scr==='A'", 60); ok(f"1 010 304 triángulos en {time.time() - t:.1f} s, {S(p)['M']['layout'] if q else ''}; parón más largo {p.js('return Math.round(window.__g)')} ms", q and p.js("return window.__g") < 400, S(p).get("scr"))
        p.js("document.querySelector('#imp [data-a=close]')?.click();return 1"); time.sleep(.5)
        for w in (.15, .6, 1.2):
            p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')"); files(p, ["millon.stl"]); time.sleep(w); t = time.time(); p.js("(document.querySelector('#imp [data-a=cancel]')||document.querySelector('#imp [data-a=close]')).click();return 1"); ok(f"cancelar a los {w} s", p.wait("window.planeImport.state().scr!=='wait'", 5) and time.time() - t < 1.5, (S(p), time.time() - t)); p.js("document.querySelector('#imp[open] [data-a=close]')?.click();return 1"); time.sleep(.4)
    finally: kill(p)
    # 5. archivos maliciosos por la ventana de verdad
    D = arg("--malos", "")
    if D:
        p = page()
        try:
            for n in sorted(os.listdir(D)):
                p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')"); p.js(GAP); t = time.time(); files(p, [os.path.join(D, n)]); r = p.wait("window.planeImport.state().scr==='A'||document.querySelector('#imp .ie')", 90); s = S(p); g = p.js("return Math.round(window.__g)"); msg = p.js("return (document.querySelector('#imp .ie')||{}).innerText||''"); ok(f"{n} → {s.get('scr')} «{msg[:60].strip()}» {time.time() - t:.1f} s, parón {g} ms", r and (n.startswith("BIEN") <= (s.get("scr") == "A")) and g < 1000, s); p.js("document.querySelector('#imp[open] [data-a=close]')?.click();return 1"); time.sleep(.2)
            p.pump(); ok("consola limpia", not p.errors, p.errors[:4])
        finally: kill(p)
finally:
    srv.terminate(); srv.wait(20); shutil.rmtree(tmp, ignore_errors=True)
base.end()
