"""Mini cliente CDP (sin dependencias) para hacer capturas de la página en Chromium sin ventana.
Uso: python3 cdp.py URL salida_prefijo 'js1' 'js2' ...  → tras cada JS (que puede devolver una promesa) guarda salida_prefijo_N.png
"""
import base64, json, os, socket, struct, subprocess, sys, tempfile, time, urllib.request, shutil

CH = os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")
PORT = 9339


class WS:
    def __init__(self, url):
        assert url.startswith("ws://")
        hostport, path = url[5:].split("/", 1)
        host, port = hostport.split(":")
        self.s = socket.create_connection((host, int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        self.rest = buf.split(b"\r\n\r\n", 1)[1]
        self.id = 0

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
        hdr = bytes([0x81])
        n = len(data)
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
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
        self.send({"id": self.id, "method": method, "params": params})
        while True:
            m = self.recv()
            if m.get("id") == self.id:
                return m


def main():
    url, prefix, scripts = sys.argv[1], sys.argv[2], sys.argv[3:]
    prof = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
    p = subprocess.Popen(["nice", "-n", "15", CH, "--no-sandbox", f"--user-data-dir={prof}", "--window-size=1280,720", "--hide-scrollbars",
                          "--use-angle=swiftshader", "--enable-unsafe-swiftshader", f"--remote-debugging-port={PORT}", "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                tg = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list"))
                pages = [t for t in tg if t["type"] == "page"]
                if pages:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        ws = WS(pages[0]["webSocketDebuggerUrl"])
        ws.call("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
        ws.call("Page.enable")
        ws.call("Page.navigate", url=url)
        r = ws.call("Runtime.evaluate", expression="new Promise(async (ok) => { for (let i = 0; i < 300; i++) { if (window.plane && window.plane.ready()) return ok('listo'); await new Promise((r) => setTimeout(r, 100)); } ok('sin ready'); })", awaitPromise=True, returnByValue=True)
        print("carga:", r.get("result", {}).get("result", {}).get("value"))
        for k, js in enumerate(scripts):
            r = ws.call("Runtime.evaluate", expression=f"(async () => {{ {js} ; await new Promise((r) => setTimeout(r, 900)); return 'ok'; }})()", awaitPromise=True, returnByValue=True)
            res = r.get("result", {})
            if "exceptionDetails" in res:
                print(k, "EXCEPCIÓN:", json.dumps(res["exceptionDetails"])[:500])
            shot = ws.call("Page.captureScreenshot", format="png")
            fn = f"{prefix}_{k}.png"
            open(fn, "wb").write(base64.b64decode(shot["result"]["data"]))
            print(k, fn, res.get("result", {}).get("value"))
    finally:
        p.terminate()
        try:
            p.wait(5)
        except Exception:
            p.kill()
        shutil.rmtree(prof, ignore_errors=True)


main()
