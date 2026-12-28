"""Chrome sin ventana manejado por CDP con ratón y teclado DE VERDAD (Input.dispatch*), errores de consola y peticiones fallidas.
Lo usa test_v3_ui.py. Uso interactivo: ver la clase Page."""
import base64, json, os, shutil, socket, struct, subprocess, tempfile, time, urllib.request

CH = os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


# el 3D, con la tarjeta de video: con SwiftShader (por programa) cada Chrome se come uno o dos núcleos. MECH3D_SW=1 vuelve a lo de antes
GL = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if os.environ.get("MECH3D_SW") else ["--use-angle=gl-egl", "--ignore-gpu-blocklist"]


def _die():                                                  # PDEATHSIG: si la prueba muere (un timeout), su Chrome también
    import ctypes
    ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, 9)


class WS:
    def __init__(self, url):
        hostport, path = url[5:].split("/", 1)
        host, port = hostport.split(":")
        self.s = socket.create_connection((host, int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.rest = buf.split(b"\r\n\r\n", 1)[1]
        self.id = 0
        self.events = []

    def _recv(self, n):
        while len(self.rest) < n:
            c = self.s.recv(1 << 20)
            if not c:
                raise EOFError
            self.rest += c
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send(self, obj):
        data = json.dumps(obj).encode()
        n = len(data)
        hdr = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b""
        while True:
            b0, b1 = self._recv(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._recv(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._recv(8))[0]
            msg += self._recv(n)
            if b0 & 0x80:
                return json.loads(msg)

    def call(self, method, **params):
        self.id += 1
        me = self.id
        self.send({"id": me, "method": method, "params": params})
        while True:
            m = self.recv()
            if m.get("id") == me:
                return m
            if "method" in m:
                self.events.append(m)


class Page:
    def __init__(self, url, w=1280, h=720, cport=None, mobile=False, lang="es", ui="full", ask=False):
        if cport is None:                                   # un puerto libre: con uno fijo, dos pruebas a la vez manejaban el mismo Chrome
            with socket.socket() as q:
                q.bind(("127.0.0.1", 0))
                cport = q.getsockname()[1]
        self.prof = tempfile.mkdtemp(prefix="p2chrome_")
        self.p = subprocess.Popen(["nice", "-n", "15", CH, "--no-sandbox", f"--user-data-dir={self.prof}", f"--window-size={w},{h}", "--hide-scrollbars", *GL,
                                   f"--remote-debugging-port={cport}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=_die)
        pages = []
        for _ in range(200):
            try:
                pages = [t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{cport}/json/list")) if t["type"] == "page"]
                if pages:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        self.ws = WS(pages[0]["webSocketDebuggerUrl"])
        self.errors, self.failed = [], []
        self.size(w, h, mobile)
        for m in ("Page.enable", "Runtime.enable", "Log.enable", "Network.enable"):
            self.ws.call(m)
        if lang:                                                # las pruebas leen los textos en español; la página sale en inglés si no se dice nada (i18n.js)
            self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=f"try {{ localStorage.getItem('mech3d.plane.lang') || localStorage.setItem('mech3d.plane.lang', '{lang}'); }} catch (e) {{}}")
        if ui:                                                  # las pruebas de siempre usan «Todas las opciones»; la página abre en Sencillo (simple.js). ui=None: como un visitante nuevo
            self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=f"try {{ localStorage.getItem('mech3d.plane.ui') || localStorage.setItem('mech3d.plane.ui', '\"{ui}\"'); localStorage.setItem('mech3d.plane.ui.asked', '1'); }} catch (e) {{}}")
        if ask is not True:                                     # la página pregunta «¿Avanzado o Modo simple?» en cada visita: aquí ya está contestado (ask=True: que pregunte)
            self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=f"try {{ sessionStorage.getItem('mech3d.ui.visit') || sessionStorage.setItem('mech3d.ui.visit', '{ui or 'simple'}'); }} catch (e) {{}}")
        self.goto(url)

    def size(self, w, h, mobile=False):
        self.w, self.h = w, h
        self.ws.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        self.ws.call("Emulation.setTouchEmulationEnabled", enabled=bool(mobile))

    def goto(self, url):
        self.ws.call("Page.navigate", url=url)
        return self.wait("!!(window.plane && window.plane.ready && window.plane.ready())", 90)

    def pump(self):
        for e in self.ws.events:
            m, p = e["method"], e["params"]
            if m == "Runtime.exceptionThrown":
                d = p["exceptionDetails"]
                self.errors.append("EXC " + ((d.get("exception") or {}).get("description") or d.get("text", ""))[:600])
            elif m == "Runtime.consoleAPICalled" and p["type"] in ("error", "assert"):
                self.errors.append("CON " + " ".join(str(a.get("value", a.get("description", "")))[:400] for a in p["args"]))
            elif m == "Log.entryAdded" and p["entry"]["level"] == "error":
                self.errors.append("LOG " + p["entry"]["text"][:300] + " " + p["entry"].get("url", ""))
            elif m == "Network.responseReceived" and p["response"]["status"] >= 400:
                self.failed.append(f'{p["response"]["status"]} {p["response"]["url"]}')
        self.ws.events.clear()

    def js(self, code, raise_=True):
        r = self.ws.call("Runtime.evaluate", expression=f"(async () => {{ {code} }})()", awaitPromise=True, returnByValue=True)
        self.pump()
        res = r.get("result", {})
        if "exceptionDetails" in res:
            msg = (res["exceptionDetails"].get("exception") or {}).get("description") or json.dumps(res["exceptionDetails"])
            if raise_:
                raise RuntimeError(msg[:900])
            return {"error": msg[:900]}
        return res.get("result", {}).get("value")

    def wait(self, cond, t=30):
        t0 = time.time()
        while time.time() - t0 < t:
            if self.js(f"return !!({cond})", raise_=False) is True:
                return True
            time.sleep(0.08)
        return False

    def settle(self, ms=350):
        time.sleep(ms / 1000)
        self.wait("window.plane && window.plane.ready()", 30)

    def shot(self, fn, clip=None):
        kw = {"clip": {"x": clip[0], "y": clip[1], "width": clip[2], "height": clip[3], "scale": clip[4] if len(clip) > 4 else 1}} if clip else {}
        r = self.ws.call("Page.captureScreenshot", format="png", **kw)
        self.pump()
        open(fn, "wb").write(base64.b64decode(r["result"]["data"]))
        return fn

    def reveal(self, sel):
        """si está dentro del menú del avión (o de algo plegado en él), lo abre como lo haría una persona"""
        q = sel if sel.startswith("document") else f"document.querySelector({json.dumps(sel)})"
        if self.js(f"""const e = {q}, m = e && e.closest('#bar .mpanel'); if (!m) return false; const was = e.getClientRects().length;
            if (!m.parentElement.classList.contains('open')) m.parentElement.querySelector('.mbtn').click(); const d = e.closest('details'); if (d && !e.closest('summary')) d.open = true; await Promise.race([Promise.all(m.getAnimations().map((x) => x.finished.catch(() => 0))), new Promise((r) => setTimeout(r, 6000))]); return !was;""", raise_=False) is True:
            time.sleep(0.3)

        # una sección plegada de un panel de Avanzado: se toca su título
        if self.js(f"""const e = {q}, d = e && e.closest('#step-body details:not([open]),#balance-lab details:not([open])'); if (!d || e.closest('summary') && e.closest('summary').parentElement === d) return false; d.querySelector('summary').click(); return true;""", raise_=False) is True:
            time.sleep(0.2)

    def rect(self, sel):
        """centro visible de un elemento (lo desplaza a la vista si hace falta)"""
        self.reveal(sel)
        s = json.dumps(sel)
        return self.js(f"""const e = {sel if sel.startswith('document') else f'document.querySelector({s})'}; if (!e) return null; if (e.scrollIntoViewIfNeeded) e.scrollIntoViewIfNeeded(); else e.scrollIntoView({{block:'center'}});
            await new Promise((r) => setTimeout(r, 40)); const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, b.width, b.height, b.left, b.top];""")

    def mouse(self, kind, x, y, button="none", buttons=0, clicks=0, **kw):
        self.ws.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button=button, buttons=buttons, clickCount=clicks, **kw)

    def click_xy(self, x, y, button="left", clicks=1):
        self.mouse("mouseMoved", x, y)
        b = 2 if button == "right" else 1
        for k in range(1, clicks + 1):
            self.mouse("mousePressed", x, y, button, b, k)
            self.mouse("mouseReleased", x, y, button, 0, k)
        self.pump()

    def click(self, sel, button="left", clicks=1):
        r = self.rect(sel)
        if not r or r[2] < 1:
            raise RuntimeError("no se ve para hacer clic: " + sel)
        top = self.js(f"const e = document.elementFromPoint({r[0]}, {r[1]}); const q = {sel if sel.startswith('document') else f'document.querySelector({json.dumps(sel)})'}; return !!e && (q === e || q.contains(e) || e.contains(q)) ? '' : (e ? e.outerHTML.slice(0, 160) : 'nada');")
        if top:
            raise RuntimeError(f"tapado: {sel} por {top}")
        self.click_xy(r[0], r[1], button, clicks)

    def drag(self, x0, y0, x1, y1, n=10, button="left"):
        self.mouse("mouseMoved", x0, y0)
        self.mouse("mousePressed", x0, y0, button, 1, 1)
        for k in range(1, n + 1):
            self.mouse("mouseMoved", x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, button, 1)
            time.sleep(0.015)
        self.mouse("mouseReleased", x1, y1, button, 0, 1)
        self.pump()

    def touch_drag(self, x0, y0, x1, y1, n=10):
        self.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x0, "y": y0}])
        for k in range(1, n + 1):
            self.ws.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": x0 + (x1 - x0) * k / n, "y": y0 + (y1 - y0) * k / n}])
            time.sleep(0.02)
        self.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        self.pump()

    def key(self, key, code=None, mods=0, text=None):
        """mods: 1 alt, 2 ctrl, 4 meta, 8 mayús"""
        vk = {"Escape": 27, "Enter": 13, "Delete": 46, "Tab": 9, "ArrowDown": 40, "ArrowUp": 38, "ArrowLeft": 37, "ArrowRight": 39}.get(key) or (ord(key.upper()) if len(key) == 1 else 0)
        kw = dict(key=key, code=code or (f"Key{key.upper()}" if len(key) == 1 and key.isalpha() else key), modifiers=mods, windowsVirtualKeyCode=vk)
        if text or (len(key) == 1 and not mods):
            self.ws.call("Input.dispatchKeyEvent", type="keyDown", text=text or key, **kw)
        else:
            self.ws.call("Input.dispatchKeyEvent", type="rawKeyDown", **kw)
        self.ws.call("Input.dispatchKeyEvent", type="keyUp", **kw)
        self.pump()

    def type(self, text):
        for c in text:
            self.key(c)

    def close(self):
        try:
            self.p.terminate()
            self.p.wait(5)
        except Exception:
            self.p.kill()
        shutil.rmtree(self.prof, ignore_errors=True)
