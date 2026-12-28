"""El paquete de la versión pública: los módulos de la página juntos y reducidos, con nombre = huella del contenido (/a/<huella>.<nombre>).

Lo hace deploy/empaqueta.py al congelar, en este PC, y viaja dentro de lo que se publica (deploy/paquete/). Aquí sólo se comprueba y se sirve:
- cada archivo se guarda para siempre en el navegador, y al publicar otra versión sólo se bajan los que cambiaron;
- si el paquete falta, está hecho con otras fuentes o MECH3D_PACK=0, la página es la de siempre, con los archivos sueltos de /s/<versión>/;
- nunca se mezclan versiones: la página dice el nombre exacto de cada archivo, y uno que ya no existe responde 410.
"""
import gzip
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORMAT = 1
TYPES = {"js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "json": "application/json", "woff2": "font/woff2"}
# tablas y estilos que los módulos piden nada más arrancar: se bajan a la vez que ellos, no después
YA = [*(f"plane/data/{x}.json" for x in ("fuselages", "parts", "types", "equipo", "foam_laser", "balsa", "balsa_alas", "balsa_cuerpos", "balsa_colas")),
      *(f"plane/{x}.css" for x in ("ctrlpanel", "ctxmenu", "equipo", "sim"))]
TRAS = ["ready.json"]                                                                                      # la lista de aviones ya hechos: no hace falta para ver el avión, pero sí para volarlo
EN = "plane/data/i18n/en.json"
PERFILES = ("clarky-il", "e387-il", "n0012-il", "naca2412-il", "naca4412-il", "sd7037-il")                 # los que pide la galería al abrirse por primera vez
AVION = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23eef3f7' stroke-width='1.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M10.6 "
         "8V5.4C10.6 3.8 11.2 3 12 3s1.4.8 1.4 2.4V8H20.7a.8.8 0 0 1 .8.8v2.4a.8.8 0 0 1-.8.8h-7.5l-.5 6H15v2.6H9V18h2.3l-.5-6H3.3a.8.8 0 0 1-.8-.8V8.8a.8.8 0 0 1 .8-.8z'/%3E%3C/svg%3E\")")
# el aviso de carga antes de que llegue la hoja de estilos: igual que el de simple.css, más el avance
CSS = ("html.m3d-baja,html.m3d-baja body{background:#0f1a27;color-scheme:dark}html.m3d-baja body{margin:0}html.m3d-baja body>:not(#s-boot,noscript){visibility:hidden!important}"
       "html.m3d-baja body>#s-boot{visibility:visible!important;display:block!important;position:fixed;inset:0;margin:auto;width:min(420px,88vw);height:fit-content;z-index:50;text-align:center;font:18px/1.5 system-ui,sans-serif;color:#eef3f7}"
       f"html.m3d-baja #s-boot:not(.bad)::before{{content:\"\";display:block;height:52px;margin-bottom:10px;background:{AVION} center/52px no-repeat}}"
       "html.m3d-baja #s-boot:not(.bad)::after{content:attr(data-p);display:block;margin-top:10px;padding-top:8px;font-size:15px;min-height:1.5em;font-variant-numeric:tabular-nums;"
       "background:linear-gradient(#5aa9ff,#5aa9ff) 0 0/var(--p,0%) 3px no-repeat,linear-gradient(#ffffff2e,#ffffff2e) 0 0/100% 3px no-repeat}"
       "#s-boot button{display:block;margin:16px auto 0;min-height:48px;padding:8px 24px;font:600 16px system-ui,sans-serif;border:0;border-radius:10px;background:#5aa9ff;color:#04101f;cursor:pointer}")


def huella(b):
    return hashlib.sha256(b).hexdigest()


def nombre(k, b):
    return huella(b)[:12] + "." + k.rsplit("/", 1)[-1]


def sueltas(raw, index, carpeta):
    """{fuente: huella} de lo que hay ahora, con los mismos nombres que apuntó empaqueta.py."""
    r = {k: huella(b) for k, b in raw.items()}
    r["index.html"] = huella(index.encode())
    p = os.path.join(carpeta, "carga.js")
    if os.path.isfile(p):
        with open(p, "rb") as f:
            r["carga.js"] = huella(f.read())
    return r


class Viejo(Exception):
    pass


class Paquete:
    def __init__(self, raw, index, carpeta=None):
        self.dir = carpeta or os.path.join(ROOT, "deploy", "paquete")
        with open(os.path.join(self.dir, "paquete.json"), encoding="utf-8") as f:
            m = self.m = json.load(f)
        if m["format"] != FORMAT:
            raise Viejo("hecho con otra versión de empaqueta.py")
        now = sueltas(raw, index, os.path.join(ROOT, "deploy"))
        three = any(k.startswith("three/") for k in raw)        # (en un PC sin three.js propio la página suelta lo pide a jsDelivr: ahí no hay con qué comparar)
        bad = sorted(k for k, h in m["src"].items() if now.get(k) != h and (three or not k.startswith("three/")))
        if bad:
            raise Viejo("cambió " + ", ".join(bad[:6]) + (f" y {len(bad) - 6} más" if len(bad) > 6 else ""))
        self.files, self.gz = {}, {}                            # nombre → (tipo, bytes, brotli o None)
        for n in m["files"]:
            with open(os.path.join(self.dir, n), "rb") as f:
                b = f.read()
            with open(os.path.join(self.dir, n + ".br"), "rb") as f:
                br = f.read()
            if huella(b)[:12] != n.split(".")[0] or huella(br)[:12] != m["files"][n]:
                raise Viejo(f"{n} no es el que se empaquetó")
            self.files[n] = (TYPES[n.rsplit(".", 1)[-1]], b, br)
        self.raw, self.u = raw, {}
        self.seal = huella(json.dumps(m, sort_keys=True).encode())

    def sirve(self, files):
        """Tablas, estilos sueltos y letras: también con nombre por contenido. files: los de Site, ya comprimidos."""
        for k, b in self.raw.items():
            ext = k.rsplit(".", 1)[-1]
            if ext not in ("json", "css", "woff2") or ext == "css" and b"/static/" in b or k in self.m["css"] or k.startswith("plane/home/") and ext != "woff2":
                continue
            n = nombre(k, b)
            if n not in self.files:
                self.files[n] = (TYPES[ext], b, files[k][3] if ext != "woff2" else None)
            br = self.files[n][2]
            self.u[k] = [n, len(br or b), len(b)]

    def file(self, n, accept):
        f = self.files.get(n)
        if not f:
            return None
        typ, b, br = f
        h = {"Content-Type": typ, "Vary": "Accept-Encoding"}
        if br and "br" in accept:
            return br, {**h, "Content-Encoding": "br"}
        if "gzip" in accept and not n.endswith(".woff2"):
            if n not in self.gz:
                self.gz[n] = gzip.compress(b, 9, mtime=0)
            return self.gz[n], {**h, "Content-Encoding": "gzip"}
        return b, h

    def letras(self, t, base):
        """Las letras del inicio, con la misma dirección que en el taller: se bajan una vez."""
        for k, x in self.u.items():
            if k.endswith(".woff2"):
                t = t.replace(base + k, "/a/" + x[0])
        return t

    def pagina(self, t, base, ready):
        """La página suelta, ya montada por Site._page → la misma con el paquete. Si algo no se reconoce, Viejo: se sirve la suelta."""
        def quita(rx, how=""):
            nonlocal t
            t, n = re.subn(rx, how, t, flags=re.S)
            return n
        js = {x[0]: x for x in self.m["js"]}
        roots = [u.split("?")[0][len(base):] for u in re.findall(r'<script type="module" src="([^"]+)"', t)]
        css = [u.split("?")[0][len(base):] for u in re.findall(r'<link rel="stylesheet" href="([^"]+)"', t)]
        ids = [r[len("plane/"):] for r in roots]
        if css != self.m["css"] or not all(r.startswith("plane/") and i in js for r, i in zip(roots, ids)) or not {"plane.js", "engine.js", "ready.js"} <= set(ids):
            raise Viejo("la página pide otros archivos: " + ", ".join(sorted({*(set(css) ^ set(self.m["css"])), *(r for r, i in zip(roots, ids) if i not in js)})))
        want = [quita(r'<link rel="stylesheet" href="[^"]+">\n?'), quita(r'<script type="module" src="[^"]+"></script>\n?')]
        quita(r'<link rel="modulepreload" href="[^"]+">')
        got = [quita(r'<script src="' + re.escape(base) + r'plane/i18n\.js[^"]*"></script>\n?'), quita(r'<script src="' + re.escape(base) + r'public\.js"></script>'),
               quita(r'<script type="importmap">.*?</script>\n?')]
        if want != [len(css), len(roots)] or got != [1, 1, 1] or t.count("<head>") != 1 or 'id="s-boot"' not in t:
            raise Viejo("index.html cambió de forma: revisa Paquete.pagina")
        plan = {"base": base, "m": self.m["js"], "css": [self.m["hoja"], *self.pesa(self.m["hoja"])], "u": self.u, "ya": [k for k in YA if k in self.u], "tras": TRAS, "en": EN,
                "raices": ids, "sim": self.m["sim"], "sala": self.m["sala"], "puertas": self.m["puertas"]}
        j = lambda x: json.dumps(x, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
        imp = {"/a/" + x[0]: "/a/" + x[1] for x in self.m["js"]}
        per = self.perfiles(ready)
        head = (f'<script type="importmap">{j({"imports": imp})}</script><style id="m3d-css">{CSS}</style><script>window.M3D_PLAN={j(plan)};{self.m["carga"]}</script>'
                f'<script>{self.m["i18n"]}</script><script>{self.m["cliente"]}</script><script>M3D_GO()</script>'
                + (f'<script type="application/json" id="m3d-perfiles">{j(per)}</script>' if per else ""))
        a, b = re.match(r"(.*?<head>(?:<meta[^>]*>)*)(.*)", t, flags=re.S).groups()
        # el cliente (deploy/client.js) lee la versión de su <meta>: tiene que ir delante de él
        meta = re.search(r'<meta name="mech3d-version" content="[^"]+">', b)
        if not meta:
            raise Viejo("falta mech3d-version")
        t = a + meta[0] + "\n" + head + b.replace(meta[0], "", 1)
        listos = cierre(self.m["js"], [*ids, "puertas.js"])
        self.pre = ["/a/" + x for x in (plan["css"][0], *(self.m["js"][i][1] for i in listos), *(self.u[k][0] for k in plan["ya"] + TRAS))]
        return t

    def adelanto(self, lang):
        """Lo que el inicio va bajando mientras se lee: lo primero que pedirá el taller, con sus mismas direcciones (y en inglés, el diccionario)."""
        return self.pre + (["/a/" + self.u[EN][0]] if lang.endswith("en") else [])

    def pesa(self, n):
        return [len(self.files[n][2]), len(self.files[n][1])]

    def perfiles(self, ready):
        """Los perfiles de la galería, dentro de la página: seis peticiones en cadena menos (engine.js contesta con ellos). Uno que falte se pide como siempre."""
        r = {}
        for a in PERFILES:
            f = ready.find("/api/plane/airfoil/" + a, {}, "es", None) if ready else None
            try:
                import brotli
                if f:
                    r[a] = json.loads(brotli.decompress(ready.read(f)))
            except (ImportError, OSError, ValueError):
                pass
        return r


def cierre(js, ids):
    """Posiciones de esos trozos y de todo lo que necesitan."""
    at, seen = {x[0]: i for i, x in enumerate(js)}, []
    todo = [at[i] for i in ids]
    while todo:
        i = todo.pop(0)
        if i not in seen:
            seen.append(i)
            todo += js[i][4]
    return seen


def abre(raw, index, log=print):
    """El paquete, o None (y entonces, los archivos sueltos)."""
    if os.environ.get("MECH3D_PACK") == "0":
        return None
    try:
        return Paquete(raw, index, os.environ.get("MECH3D_PACK_DIR"))
    except FileNotFoundError as e:
        log(f"AVISO: sin paquete ({os.path.basename(str(e.filename))}): archivos sueltos. Lo hace deploy/empaqueta.py")
    except (Viejo, ValueError, KeyError, OSError) as e:
        log(f"AVISO: el paquete no vale ({type(e).__name__}: {e}): archivos sueltos. Repite deploy/empaqueta.py")
    return None
