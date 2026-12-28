"""El paquete de la versión pública (deploy/empaqueta.py, app/paquete.py, deploy/carga.js).
    test_paquete.py [--port 8243] [huella trozos viejo servidor cortes simulador]      (sin nombres: todo; cada parte va sola y se pueden correr a la vez con puertos distintos)
huella, trozos   el mismo código da el mismo paquete, y tocar UN archivo cambia UN trozo
viejo      un paquete de otras fuentes, roto o sin una entrada no se usa y la construcción falla
servidor  cabeceras, 410, 304, política de seguridad y la salida de emergencia          cortes     red que se corta: reintentos, «Reintentar», avión a salvo, versión publicada a mitad
simulador #sim con cortes, un solo three.js y un solo catálogo
Usa puertos del que se diga en adelante (4). three.js: MECH3D_THREE, o el de la imagen mech3d-release."""
import base64, gzip, hashlib, json, os, re, select, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
PY = os.path.join(ROOT, ".venv", "bin", "python"); A = sys.argv[1:]; PORT = int(A[A.index("--port") + 1]) if "--port" in A else 8243
if "--port" in A: del A[A.index("--port"):A.index("--port") + 2]
TODAS = ["huella", "trozos", "viejo", "servidor", "cortes", "simulador"]; QUE = A or TODAS; MAL, TMP, PROC = [], tempfile.mkdtemp(prefix="paquete_"), []


def chk(ok, what, extra=""):
    print("  bien" if ok else "  MAL ", what, "" if ok else str(extra)[:600], flush=True)
    if not ok: MAL.append(what)
    return ok


def three():
    global THREE
    d = os.environ.get("MECH3D_THREE")
    if not d:
        sys.path.insert(0, ROOT)
        from deploy import empaqueta
        d = empaqueta.busca_three(None, TMP)
    THREE = d
    return d


def arbol(n):
    """Copia de lo que hace falta (sin deploy/ready, que va por enlace)."""
    d = os.path.join(TMP, n); os.makedirs(d + "/deploy"); shutil.copytree(ROOT + "/app", d + "/app", ignore=shutil.ignore_patterns("__pycache__")); shutil.copytree(ROOT + "/mech3d", d + "/mech3d", ignore=shutil.ignore_patterns("__pycache__"))
    for f in os.listdir(ROOT + "/deploy"):
        if os.path.isfile(f"{ROOT}/deploy/{f}"): shutil.copy(f"{ROOT}/deploy/{f}", f"{d}/deploy/{f}")
    for x in ("data", "deploy/ready", ".venv"): os.symlink(os.path.realpath(f"{ROOT}/{x}"), f"{d}/{x}")
    return d


def haz(d, ok=True):
    r = subprocess.run([PY, d + "/deploy/empaqueta.py", "--three", THREE], capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if ok and r.returncode: raise SystemExit("empaqueta falló:\n" + r.stdout + r.stderr)
    return r


mapa = lambda d: json.load(open(d + "/deploy/paquete/paquete.json"))


def toca(d, f, t):
    with open(f"{d}/{f}", "a", encoding="utf-8") as h: h.write(t)


def sirve(d, port, **env):
    with socket.socket() as q:
        if q.connect_ex(("127.0.0.1", port)) == 0: raise SystemExit(f"el puerto {port} ya está ocupado")
    w = tempfile.mkdtemp(dir=TMP); log = open(w + "/log", "w")
    e = {**os.environ, "MECH3D_THREE": THREE, "MECH3D_WORK": w, "MECH3D_DATA": w + "/d", "MECH3D_TRUST_PROXY": "1", "PORT": str(port), "HOST": "127.0.0.1", "PYTHONDONTWRITEBYTECODE": "1", "MECH3D_STATS_KEY": "clave-de-prueba-local-000000", **env}
    p = subprocess.Popen([PY, "-m", "app.public"], cwd=d, env=e, stdout=log, stderr=log, start_new_session=True); PROC.append(p); p.log = w + "/log"
    for _ in range(400):
        try: urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz").read(); return p
        except OSError:
            if p.poll() is not None: break
            time.sleep(.15)
    raise SystemExit("no arranca: " + open(p.log).read()[-1500:])


def para(p):
    if p.poll() is None: os.killpg(p.pid, signal.SIGTERM); p.wait(15)


def pide(port, path, **h):
    rq = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={k.replace("_", "-"): v for k, v in h.items()})
    try: r = urllib.request.urlopen(rq)
    except urllib.error.HTTPError as e: r = e
    return r.status if hasattr(r, "status") else r.code, r.read(), {k.lower(): v for k, v in r.headers.items()}


# ------------------------------------------------------------------
def trozos(L=("plane.js", "geom.js", "foldlab.js", "catalog.js", "engine.js"), n="t"):
    d = arbol(n); haz(d); m0 = mapa(d)
    todos = {x[1]: x for x in m0["js"]}; kb = lambda m, L: round(sum(x[2] for x in m["js"] if x[1] in L) / 1000)
    P = "app/static/plane/"
    for f in L:
        src = open(f"{d}/{P}{f}", encoding="utf-8").read(); toca(d, P + f, "\nwindow.__prueba = 1;\n"); haz(d); m = mapa(d)
        n = [x[1] for x in m["js"] if x[1] not in todos]; chk(len(n) == 1 and m["hoja"] == m0["hoja"] and len(m["js"]) == len(m0["js"]), f"tocar {f}: cambia un trozo ({kb(m, n)} KB de {kb(m0, set(todos))})", n)
        open(f"{d}/{P}{f}", "w", encoding="utf-8").write(src)
    return d, m0


def huella():
    d, m0 = trozos(("icons.js", "shared.js", "sim_ui.js"), "h"); haz(d); chk(mapa(d) == m0, "hacerlo otra vez da lo mismo"); P = "app/static/plane/"
    toca(d, P + "look.css", "\n#zz{color:red}\n"); haz(d); m = mapa(d); chk(m["js"] == m0["js"] and m["hoja"] != m0["hoja"], "tocar un estilo: cambia sólo la hoja")
    t = open(d + "/deploy/paquete/" + m0["hoja"], "rb").read() if os.path.exists(d + "/deploy/paquete/" + m0["hoja"]) else None; chk(t is None, "lo viejo no se queda en la carpeta")


def viejo():
    d = arbol("v"); haz(d); sys.path.insert(0, d); P = "app/static/plane/"
    rev = lambda: subprocess.run([PY, d + "/deploy/empaqueta.py", "--check", "--three", THREE], capture_output=True, text=True)
    chk(rev().returncode == 0, "--check: recién hecho, vale")
    for f, t in ((P + "icons.js", "\n//x\n"), (P + "look.css", "\n/*x*/"), (P + "index.html", "\n"), (P + "data/i18n/en.json", " "), ("deploy/client.js", "\n//x\n"), ("deploy/carga.js", "\n//x\n"), (P + "i18n.js", "\n//x\n")):
        s = open(f"{d}/{f}", encoding="utf-8").read(); toca(d, f, t); r = rev(); chk(r.returncode and os.path.basename(f).replace("client.js", "public.js") in r.stderr, f"--check: cambió {f} después", r.stderr); open(f"{d}/{f}", "w", encoding="utf-8").write(s)
    n = mapa(d)["js"][5][1]; b = open(f"{d}/deploy/paquete/{n}", "rb").read(); open(f"{d}/deploy/paquete/{n}", "wb").write(b + b" "); r = rev(); chk(r.returncode and n in r.stderr, "--check: un trozo estropeado", r.stderr); open(f"{d}/deploy/paquete/{n}", "wb").write(b)
    t3 = os.path.join(TMP, "three_otro"); shutil.copytree(THREE, t3); toca(t3, "build/three.module.js", "\n//x\n"); r = subprocess.run([PY, d + "/deploy/empaqueta.py", "--check", "--three", t3], capture_output=True, text=True); chk(r.returncode and "three" in r.stderr, "--check: otro three.js", r.stderr)
    # el servidor: con fuentes cambiadas, los archivos sueltos y un aviso
    toca(d, P + "icons.js", "\n//x\n"); p = sirve(d, PORT); s, b, _ = pide(PORT, "/workshop"); t = b.decode()
    chk(s == 200 and "/a/" not in re.sub(r"M3D_COMMUNITY.*?</script>", "", t) and t.count("modulepreload") > 60 and "plane/plane.js" in t and "AVISO: el paquete no vale" in open(p.log).read(), "paquete viejo: el servidor sirve los archivos sueltos y avisa", open(p.log).read()[-500:]); para(p)
    # lo que tiene que parar la construcción
    for what, f, t, busca in (("un import() con variable sin entrada", "tengo.js", "\nexport const zz = (q) => import(q.nombre);\n", "no sé qué archivo pide"), ("una dirección de la versión suelta", "ui.js", "\nwindow.zz = '/static/plane/zz.js';\n", "versión suelta"), ("un módulo que no existe", "ui.js", "\nwindow.zz = () => import('./nohay.js?v=1');\n", "nohay")):
        s = open(f"{d}/{P}{f}", encoding="utf-8").read(); toca(d, P + f, t); r = haz(d, False); chk(r.returncode and busca in r.stderr, f"la construcción falla: {what}", r.stderr); open(f"{d}/{P}{f}", "w", encoding="utf-8").write(s)


def scripts_ok(t, csp):
    H = ["'sha256-" + base64.b64encode(hashlib.sha256(x.encode()).digest()).decode() + "'" for a, x in re.findall(r"<script([^>]*)>(.*?)</script>", t, flags=re.S) if "src=" not in a and "application/json" not in a and x.strip()]
    return bool(H) and all(h in csp for h in H)


def servidor():
    p = sirve(ROOT, PORT); q = sirve(ROOT, PORT + 1, MECH3D_PACK="0"); s, b, h = pide(PORT, "/workshop"); t = b.decode(); m = mapa(ROOT)
    chk("AVISO" not in "".join(x for x in open(p.log) if "paquete" in x), "el paquete del árbol está al día (si no: deploy/empaqueta.py)", open(p.log).read()[-400:])
    sin = re.sub(r"(<script[^>]*>).*?(</script>)", r"\1\2", t, flags=re.S)
    chk(s == 200 and "M3D_PLAN" in t and not re.search(r'<script type="module"|rel="stylesheet"|modulepreload|<script[^>]* src=', sin), "la página no espera a nada de fuera para pintar")
    chk(scripts_ok(t, h["content-security-policy"]) and h["cache-control"] == "no-cache" and pide(PORT, "/workshop", if_none_match=h["etag"])[0] == 304, "política de seguridad, y se revalida")
    F = [x[1] for x in m["js"]] + [m["hoja"]]; malos = []
    for n in F:
        s, b, h = pide(PORT, "/a/" + n); g = pide(PORT, "/a/" + n, accept_encoding="gzip"); r = pide(PORT, "/a/" + n, accept_encoding="br")
        if not (s == 200 and hashlib.sha256(b).hexdigest()[:12] == n[:12] and gzip.decompress(g[1]) == b and r[2].get("content-encoding") == "br" and len(r[1]) < len(b) + 20 and "immutable" in h["cache-control"] and h["vary"] == "Accept-Encoding"): malos.append(n)
    chk(not malos, f"{len(F)} archivos: el nombre es su huella, para siempre, y las tres formas dicen lo mismo", malos)
    for u in ("/a/000000000000.plane.js", "/a/nada", "/a/paquete.json"): s, b, h = pide(PORT, u); chk(s == 410 and h["cache-control"] == "no-store", f"410: {u}", (s, h))
    pre = json.loads(re.search(r'id="cfg">(.*?)</script>', pide(PORT, "/")[1].decode())[1])["pre"]; es = json.loads(re.search(r'id="cfg">(.*?)</script>', pide(PORT, "/es")[1].decode())[1])["pre"]
    chk(all(pide(PORT, x)[0] == 200 for x in pre) and any("en.json" in x for x in pre) and not any("en.json" in x for x in es) and not any("sim_ui" in x for x in pre), "el inicio adelanta lo del taller (y el diccionario, sólo en inglés)")
    s, b, h = pide(PORT + 1, "/workshop"); t = b.decode(); v = re.search(r"/s/(\w+)/", t)[1]
    chk("M3D_PLAN" not in t and t.count("modulepreload") > 60 and f"/s/{v}/public.js" in t and "M3D_" not in re.sub(r"M3D_(COMMUNITY|SHARED|SHOP)", "", t) and pide(PORT + 1, "/a/" + F[0])[0] == 410, "MECH3D_PACK=0: la página de siempre, y nada en /a/")
    chk(pide(PORT, "/healthz")[1] != pide(PORT + 1, "/healthz")[1], "con y sin paquete son versiones distintas: las pestañas abiertas se enteran")
    base = os.environ.get("MECH3D_BASE")                         # la página de emergencia frente a la del árbol de partida
    if base:
        r = sirve(base, PORT + 2, MECH3D_READY=ROOT + "/deploy/ready"); a = pide(PORT + 2, "/workshop")[1].decode(); norm = lambda x: re.sub(r'<link rel="modulepreload"[^>]*>', "", re.sub(r"/s/\w{12}/", "/s/V/", re.sub(r'(mech3d-version" content=")\w+', r"\1V", x)))
        chk(norm(a) == norm(t), "MECH3D_PACK=0: idéntica a la del árbol de partida (salvo versión y qué módulos nuevos se adelantan)"); para(r)
    para(p); para(q)


class Red:
    """Chrome con un corte a la carta: falla(url, n) decide qué peticiones se caen."""
    def __init__(self, falla, lang="es", ui="simple", antes=""):
        from ui_cdp import Page
        class P(Page):
            def goto(self, u): pass
        self.p = p = P("about:blank", 390, 844, lang=lang, ui=ui, mobile=True); self.falla, self.vistas, self.cortadas, W, R0 = falla, {}, 0, p.ws, p.ws.recv
        def rec():
            m = R0()
            if m.get("method") == "Fetch.requestPaused":
                i, u = m["params"]["requestId"], m["params"]["request"]["url"]; k = self.vistas[u] = self.vistas.get(u, 0) + 1; f = self.falla(u, k); W.id += 1; self.cortadas += bool(f)
                W.send({"id": W.id, "method": "Fetch.fulfillRequest" if f == 410 else "Fetch.failRequest" if f else "Fetch.continueRequest", "params": {"requestId": i, **({"responseCode": 410} if f == 410 else {"errorReason": "ConnectionReset"} if f else {})}})
            return m
        W.recv = rec; W.call("Fetch.enable", patterns=[{"urlPattern": "*"}])
        if antes: W.call("Page.addScriptToEvaluateOnNewDocument", source=antes)
    def va(self, u):
        self.p.ws.id += 1; self.p.ws.send({"id": self.p.ws.id, "method": "Page.navigate", "params": {"url": u}}); return self
    def espera(self, c, t=40): return self.p.wait(c, t)
    def js(self, c): return self.p.js(c, raise_=False)


LISTO = "window.plane&&plane.ready&&plane.ready()&&window.M3D_CARGA&&M3D_CARGA.t.puesto"


def cortes():
    p = sirve(ROOT, PORT); U = f"http://127.0.0.1:{PORT}/workshop"; m = mapa(ROOT); n_js = lambda x: next(y[1] for y in m["js"] if y[0] == x)
    casos = [("el primer intento de TODO lo de /a/", "es", lambda u, k: "/a/" in u and k == 1), ("dos cortes en la hoja de estilos", "es", lambda u, k: "taller.css" in u and k <= 2), ("dos cortes en las tablas", "es", lambda u, k: "/a/" in u and ".json" in u and k <= 2),
             ("dos cortes en el diccionario, en inglés", "en", lambda u, k: "en.json" in u and k <= 2), ("tres cortes en plane.js", "en", lambda u, k: "plane.js" in u and k <= 3)]
    for what, lang, f in casos:
        r = Red(f, lang); r.va(U); ok = r.espera(LISTO); est = r.js("return {c:M3D_CARGA.cortes,h:getComputedStyle(document.querySelector('#bar')).position,l:document.documentElement.lang,v:!!document.querySelector('#sim-tel'),bar:document.querySelector('#bar').innerText.slice(0,80)}")
        chk(ok and r.cortadas and est["l"] == lang and est["v"], f"{what} → el taller carga entero ({r.cortadas} cortes)", (est, r.p.errors[:3])); r.p.close()
    # sin red de verdad: mensaje, botón, y sigue donde estaba, con el avión de antes
    cae = {"on": True}; r = Red(lambda u, k: cae["on"] and "view3d" not in u and any(n_js(x) in u for x in ("plane.js", "engine.js")), antes="setTimeout=((f)=>(g,t,...a)=>f(g,t>=300&&t<=8000?t/8:t,...a))(setTimeout);if(!localStorage.getItem('mech3d.plane.current'))localStorage.setItem('zz','1')")
    cae["on"] = False; r.va(U); r.espera(LISTO); r.js("plane.set?.('name','Avión de prueba');const d=plane.design();d.name='Avión de prueba';localStorage.setItem('mech3d.plane.current',JSON.stringify(d));return 1"); cae["on"] = True
    r.p.ws.call("Network.clearBrowserCache"); r.va(U); time.sleep(.5); b = r.espera("document.querySelector('#s-boot button')", 30); txt = r.js("const e=document.querySelector('#s-boot'),q=e.querySelector('button').getBoundingClientRect();return [e.innerText,q.height,getComputedStyle(e).visibility,e.getAttribute('role')]")
    chk(b and "Reintentar" in txt[0] and "guardado" in txt[0] and txt[1] >= 44 and txt[2] == "visible" and txt[3] == "alert", "no hay manera de bajar dos módulos: frase corta y «Reintentar»", txt); ya = dict(r.vistas)
    cae["on"] = False; q = r.js("const q=document.querySelector('#s-boot button').getBoundingClientRect();return [q.x+q.width/2,q.y+q.height/2]"); r.p.click_xy(*q); ok = r.espera(LISTO); otra = [u for u in r.vistas if r.vistas[u] > ya.get(u, 0) and "/a/" in u and ".js" in u and n_js("plane.js") not in u and n_js("engine.js") not in u]
    chk(ok and r.js("return plane.design().name") == "Avión de prueba", "«Reintentar»: carga, y el avión es el que tenías", r.js("return plane.design().name")); r.p.close()
    # un import() de más tarde
    f_ui = n_js("fuerza_ui.js"); r = Red(lambda u, k: f_ui in u and k <= 2).va(U); r.espera(LISTO); r.js("window.__f=fuerza.open();return 1"); ok = r.espera("document.querySelector('[data-fz-css]')", 25); chk(ok and r.cortadas == 2, "una herramienta que se abre después también reintenta", (r.cortadas, r.p.errors[:3])); r.p.close()
    # se publicó otra versión: a mitad de la bajada, recarga sola una vez; con la pestaña abierta, avisa
    r = Red(lambda u, k: 410 if n_js("plane.js") in u and k == 1 else 0).va(U); ok = r.espera(LISTO); chk(ok and r.js("return performance.getEntriesByType('navigation')[0].type") == "reload", "410 a mitad de la bajada: recarga sola", r.vistas.get(U)); r.p.close()
    r = Red(lambda u, k: 410 if f_ui in u else 0).va(U); r.espera(LISTO); r.js("fuerza.open();return 1"); chk(r.espera("document.querySelector('#pub-new')", 8), "410 con la pestaña abierta: «Hay una versión nueva»"); r.p.close(); para(p)


def simulador():
    p = sirve(ROOT, PORT); U = f"http://127.0.0.1:{PORT}/workshop"; ANTES = "window.simulador&&simulador.ui&&simulador.ui.estado()&&simulador.ui.estado().f==='antes'"
    r = Red(lambda u, k: "/a/" in u and "sim_" in u and k <= 2).va(U + "#sim"); ok = r.espera(ANTES, 60)
    chk(ok and r.cortadas >= 6, f"#sim con dos cortes en cada trozo del simulador ({r.cortadas})", (r.cortadas, r.p.errors[:3]))
    d = r.js("const n=performance.getEntriesByType('resource').map((e)=>e.name).filter((x)=>/\\/a\\/.*\\.js/.test(x)),u=[...new Set(n.map((x)=>x.split('?')[0].split('.').slice(1).join('.')))],v=[...new Set(n.map((x)=>x.split('?')[0]))];return [u.length,v.length,performance.getEntriesByType('resource').filter((e)=>/\\/s\\/.*\\.js/.test(e.name)).map((e)=>e.name)]")
    chk(d and d[0] == d[1] and not d[2], "cada módulo, una vez, y ninguno suelto", d)
    c = r.js("const a=await M3D_I('./view3d.js?v=6'),b=await M3D_I('./view3d.js?v=999&r=2'),v=plane._view;return [a===b,v.scene instanceof a.THREE.Scene]"); chk(c == [True, True], "el three.js de una herramienta es el mismo que el del taller", c)
    n = sum(r.vistas.values()); r.falla = lambda u, k: 1; c = r.js("const L=M3D_PLAN.puertas,m=await Promise.all(L.map((x)=>M3D_I('./'+x)));return [L.length,m.every((x)=>x&&Object.keys(x).length)]"); chk(c and c[0] > 15 and c[1] and sum(r.vistas.values()) == n, "lo que el taller ya trae no se vuelve a pedir: vale sin señal", (c, sum(r.vistas.values()) - n)); r.p.close()
    r = Red(lambda u, k: 0).va(U); r.espera(LISTO); time.sleep(1); s = [u for u in r.vistas if "sim_ui" in u or "sim_modelo" in u]; chk(not s, "sin pedirlo, el simulador no se baja", s); L = r.js("return M3D_SIM"); chk(len(L) > 3 and all(x[0] not in " ".join(r.vistas) and x[1] > 0 for x in L), "M3D_SIM: sólo lo que falta", L); r.p.close(); para(p)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))      # (con un timeout también se cierran los servidores)
    three()
    try:
        for q in QUE: print(q, flush=True); globals()[q]()
    finally:
        [para(p) for p in PROC]
        shutil.rmtree(TMP, ignore_errors=True)
    print("TODO BIEN" if not MAL else f"{len(MAL)} FALLOS: " + " | ".join(MAL)); sys.exit(bool(MAL))
