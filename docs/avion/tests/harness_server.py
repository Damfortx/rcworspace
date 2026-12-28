"""Servidor de prueba (sólo para la página): sirve www/ y simula /api/plane/* con respuestas falsas. Guarda POST /__result en result.json."""
import io, json, math, os, sys, zipfile
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "www")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), sys.argv[2] if len(sys.argv) > 2 else "result.json")


def naca(code, n=60):
    m, p, t = int(code[0]) / 100, int(code[1]) / 10, int(code[2:]) / 100
    up, lo = [], []
    for i in range(n):
        x = 0.5 * (1 - math.cos(math.pi * i / (n - 1)))
        yt = 5 * t * (0.2969 * math.sqrt(x) - 0.126 * x - 0.3516 * x * x + 0.2843 * x ** 3 - 0.1036 * x ** 4)
        yc = (m / p ** 2 * (2 * p * x - x * x) if x < p else m / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x * x)) if m and p else 0
        up.append([x, yc + yt]); lo.append([x, yc - yt])
    return up[::-1] + lo[1:]


def box(x0, y0, z0, x1, y1, z1):
    v = [x0, y0, z0, x1, y0, z0, x1, y1, z0, x0, y1, z0, x0, y0, z1, x1, y0, z1, x1, y1, z1, x0, y1, z1]
    i = [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7]
    return {"v": v, "i": i}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/plane/airfoils"):
            items = [{"id": f"naca{c}-il", "name": f"NACA {c}"} for c in ("0006", "0009", "0012", "2412", "4412", "2415", "6409")]
            items += [{"id": "clarky-il", "name": "CLARK Y AIRFOIL"}, {"id": "s1223-il", "name": "SELIG S1223"}, {"id": "e387-il", "name": "EPPLER 387"},
                      {"id": "sd7037-il", "name": "SD7037-092-88"}, {"id": "ag35-il", "name": "AG35"}, {"id": "mh32-il", "name": "MH 32"}, {"id": "rg15-il", "name": "RG15"}]
            return self._json({"items": items, "popular": [], "source": "airfoiltools.com", "offline": False})
        if self.path.startswith("/api/plane/airfoil/"):
            aid = self.path.rsplit("/", 1)[1]
            if aid.startswith("nope"):
                return self._json({"detail": "No existe el perfil «nope» en airfoiltools.com"}, 404)
            return self._json({"id": aid, "name": aid.upper() + " (falso)", "pts": naca("4412" if "clark" in aid else "2412"), "thickness": 12, "thickness_x": 30, "camber": 4, "camber_x": 40})
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(n)
        if self.path == "/__result":
            open(OUT, "wb").write(body)
            return self._json({"ok": True})
        if self.path == "/api/plane/build":
            d = json.loads(body)
            if d.get("name") == "falla":
                return self._json({"detail": "El ala es demasiado fina para el larguero (prueba)"}, 400)
            pcs = [
                {"id": "wing_R1", "name": "Ala derecha 1 (raíz)", "group": "wing", "mesh": box(140, 0, 20, 340, 250, 45), "bbox": [[140, 0, 20], [340, 250, 45]], "volume": 9000, "mass_g": 80.5, "print_size": [200, 25, 250], "fits_bed": True, "warn": [], "explode": [0, 30, 60]},
                {"id": "wing_L1", "name": "Ala izquierda 1 (raíz)", "group": "wing", "mesh": box(140, -250, 20, 340, 0, 45), "bbox": [[140, -250, 20], [340, 0, 45]], "volume": 9000, "mass_g": 80.5, "print_size": [200, 25, 250], "fits_bed": True, "warn": [], "explode": [0, -30, 60]},
                {"id": "fus_1", "name": "Fuselaje 1 (morro)", "group": "fuselage", "mesh": box(0, -35, -40, 300, 35, 40), "bbox": [[0, -35, -40], [300, 35, 40]], "volume": 5000, "mass_g": 60, "print_size": [70, 80, 312], "fits_bed": False, "warn": ["No cabe en la cama (prueba)"], "explode": [0, 0, 0]},
            ]
            return self._json({"pieces": pcs, "warnings": ["Aviso de prueba del servidor"], "stats": {}, "time_s": 0.4})
        if self.path == "/api/plane/export":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("LEEME.txt", "prueba")
            b = buf.getvalue()
            self.send_response(200); self.send_header("Content-Type", "application/zip"); self.send_header("Content-Disposition", 'attachment; filename="prueba_avion.zip"')
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            return
        self._json({"detail": "Not Found"}, 404)


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8012), H).serve_forever()
