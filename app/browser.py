"""El taller dentro del navegador: las MISMAS rutas de Python (app/*_api.py) y la misma geometría (mech3d/), con Pyodide en un Web Worker.

- `pack()` (en el servidor, al arrancar o al construir la imagen): junta en un ZIP lo que el navegador necesita. No hay copias en el árbol.
- `start()` y `call()` (en el navegador, con `missing()` y los `keep_…()`, los usa app/static/plane/engine_worker.js): atienden una petición como lo haría el servidor.

Lo que no existe en el navegador se sustituye al importar: FastAPI por lo poco que usan esas rutas, y build123d/OCP por objetos que fallan
si alguien los USA (entonces ese cálculo se le pide al servidor). Si algún día se cargan de verdad, se usan los de verdad.
"""
import importlib
import inspect
import io
import json
import os
import re
import sys
import types
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APIS = ("aircraft_api", "radio_api", "trace_api", "wing_api", "balsa_api", "foam_laser_api")
DATA = "app/static/plane/data/"


# ================================================================================================ en el servidor: empaquetar
def pack():
    """ZIP siempre idéntico para el mismo código: fuentes, tablas y perfiles incluidos. Va sin comprimir porque el servidor lo manda entero en Brotli (0,65 MB)."""
    names = ["app/__init__.py", "app/browser.py", "app/browser_cad.py", "app/lang.py", *(f"app/{m}.py" for m in APIS)]
    names += sorted("mech3d/" + f for f in os.listdir(os.path.join(ROOT, "mech3d"))
                    if re.fullmatch(r"(__init__|gears|parts|tuning|export|i18n\w*|aircraft\w*|foam\w*|radio\w*|servo\w*|picasim\w*|balsa\w*)\.py", f))
    names += sorted(DATA + f for f in os.listdir(os.path.join(ROOT, DATA)) if f.endswith(".json"))
    names += sorted("data/airfoils/" + f for f in os.listdir(os.path.join(ROOT, "data", "airfoils")) if f.endswith(".dat"))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n in names:
            with open(os.path.join(ROOT, n), "rb") as f:
                z.writestr(zipfile.ZipInfo(n, (2020, 1, 1, 0, 0, 0)), f.read())
    return out.getvalue()


def pack_libs():
    """build123d y anytree (Python puro, con sus licencias) para las piezas 3D en el navegador (app/browser_cad.py). OpenCascade no: ése sale de PyPI."""
    from importlib.metadata import distribution
    from importlib.util import find_spec
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        def put(n, f):
            with open(f, "rb") as h:
                z.writestr(zipfile.ZipInfo(n, (2020, 1, 1, 0, 0, 0)), h.read())
        for m in ("anytree", "build123d"):
            top = os.path.dirname(find_spec(m).origin)
            for base, ds, fs in os.walk(top):
                ds[:] = sorted(d for d in ds if d not in ("__pycache__", "tests"))
                for f in sorted(fs):
                    if f.endswith(".py"):
                        p = os.path.join(base, f)
                        put(m + "/" + os.path.relpath(p, top).replace(os.sep, "/"), p)
            for f in sorted(str(x) for x in distribution(m).files or () if re.search(r"dist-info/.*LICEN[CS]E", str(x))):
                put(f, str(distribution(m).locate_file(f)))
        put("typing_extensions.py", find_spec("typing_extensions").origin)
    return out.getvalue()


# ================================================================================================ en el navegador: lo que allí no hay
class NeedsServer(ImportError):
    """Este cálculo usa algo que el navegador no tiene."""


_used = []                                                      # se apunta: aunque el cálculo se trague el error, su resultado no vale


class _Absent(type):
    def __getattr__(cls, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return _absent(f"{cls.__name__}.{k}")

    def __call__(cls, *a, **k):
        _used.append(cls.__name__)
        raise NeedsServer(cls.__name__)


def _absent(name):
    return _Absent(name, (), {})


class _Ghost:
    """Un sólido que nadie llega a tocar: poner servos en un avión impreso los crea y sólo se queda con sus medidas (y con el eje de los tubos)."""

    def __getattr__(self, k):
        if not k.startswith(("__", "m3d_")):
            _used.append(k)
            raise NeedsServer(k)
        raise AttributeError(k)


def _ghost_cyl(p0, p1, r):
    g = _Ghost()
    g.axis_m3d = (tuple(float(v) for v in p0), tuple(float(v) for v in p1), float(r))
    return g


class _Finder:
    """Va el último de sys.meta_path: sólo actúa si el paquete de verdad no está."""
    TOPS = ("build123d", "OCP")

    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name.split(".")[0] in cls.TOPS:
            return importlib.machinery.ModuleSpec(name, cls, is_package=True)

    @staticmethod
    def create_module(spec):
        return None

    @staticmethod
    def exec_module(m):
        name = m.__name__

        def get(k):
            if k.startswith("__"):
                raise AttributeError(k)
            return _absent(f"{name}.{k}")
        m.__getattr__ = get


class HTTPException(Exception):
    def __init__(self, status_code, detail=None):
        self.status_code, self.detail = status_code, detail


class Response:
    def __init__(self, content=b"", status_code=200, headers=None, media_type=None):
        self.body = content.encode() if isinstance(content, str) else bytes(content)
        self.status_code, self.headers = status_code, {"content-type": media_type or "text/plain", **{k.lower(): v for k, v in (headers or {}).items()}}


class Request:
    def __init__(self, query, headers):
        self.query_params, self.headers = query, headers


class Depends:
    def __init__(self, fn):
        self.fn = fn


ROUTES = []


class APIRouter:
    def __init__(self, prefix=""):
        self.prefix = prefix

    def _add(self, method, path):
        def deco(fn):
            ROUTES.append((method, re.compile(re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", self.prefix + path)), fn))
            return fn
        return deco

    def get(self, path):
        return self._add("GET", path)

    def post(self, path):
        return self._add("POST", path)


def _fastapi():
    m, r = types.ModuleType("fastapi"), types.ModuleType("fastapi.responses")
    m.APIRouter, m.HTTPException, m.Request, m.Depends, m.Body = APIRouter, HTTPException, Request, Depends, lambda *a: inspect.Parameter.empty
    m.responses, r.Response = r, Response
    sys.modules.update({"fastapi": m, "fastapi.responses": r})


def start():
    """Importa el taller y deja las rutas en ROUTES."""
    sys.meta_path.append(_Finder)
    _fastapi()
    from mech3d import aircraft as ac

    def no_net(url, limit):                                     # (engine_worker.js ya dejó en data/airfoils los que existen: ver missing)
        raise ac.AirfoilError("no está en la lista")
    ac._http_get = no_net
    if isinstance(ac.Solid, _Absent):
        ac._cyl, ac._loft, ac._box = _ghost_cyl, lambda polys: _Ghost(), lambda lo, hi: _Ghost()
    for m in APIS:
        importlib.import_module("app." + m)
    from mech3d import aircraft_build
    aircraft_build.warm = lambda background=True: None


# ================================================================================================ en el navegador: atender
def _args(fn, rq, body, path):
    out = {}
    for k, p in inspect.signature(fn).parameters.items():
        if isinstance(p.default, Depends):
            out[k] = p.default.fn(rq)
        elif k == "body":
            out[k] = json.loads(body)
            if not isinstance(out[k], dict):
                raise HTTPException(400, "El diseño debe ser un objeto JSON.")
        elif k in path:
            out[k] = path[k]
        elif k in rq.query_params:
            v = rq.query_params[k]
            out[k] = v.lower() in ("1", "true", "on", "yes") if isinstance(p.default, bool) else v
    return out


def missing(body):
    """Perfiles del diseño que no vienen incluidos y hay que traer antes de calcular."""
    from mech3d import aircraft as ac
    out, todo = set(), [json.loads(body)]
    while todo:
        v = todo.pop()
        if isinstance(v, dict):
            out |= {ac.canonical_id(x) for k, x in v.items() if k in ("airfoil", "tip_airfoil") and isinstance(x, str)}
            todo += v.values()
        elif isinstance(v, list):
            todo += v
    return sorted(a for a in out if ac.ID_RE.match(a) and not ac.NACA_RE.match(a) and not os.path.exists(os.path.join(ac.AIRFOIL_DIR, a + ".dat")))[:12]


def keep_airfoil(aid, data):
    from mech3d import aircraft as ac
    with open(os.path.join(ac.AIRFOIL_DIR, aid + ".dat"), "wb") as f:
        f.write(data)


def keep_english(data):
    """El diccionario (0,8 MB) no va en el ZIP: la página en inglés ya lo ha bajado y sale de su caché."""
    from mech3d import i18n
    os.makedirs(i18n.DIR, exist_ok=True)
    with open(os.path.join(i18n.DIR, "en.json"), "wb") as f:
        f.write(data)


def call(method, path, query, headers, body):
    """(estado, cabeceras, bytes). Un fallo que no sea del diseño sale como excepción: quien llama se lo pide al servidor."""
    for m, rx, fn in ROUTES:
        hit = m == method and rx.fullmatch(path)
        if hit:
            break
    else:
        raise NeedsServer(path)
    _used.clear()
    try:
        r = fn(**_args(fn, Request(query, headers), body, hit.groupdict()))
    except HTTPException as e:
        if e.status_code >= 500:
            raise RuntimeError(e.detail) from e
        return e.status_code, {"content-type": "application/json"}, json.dumps({"detail": e.detail}, ensure_ascii=False).encode()
    if _used:
        raise NeedsServer(_used[0])
    if not isinstance(r, Response):
        r = Response(json.dumps(r, ensure_ascii=False, separators=(",", ":"), allow_nan=False), media_type="application/json")
    return r.status_code, r.headers, r.body
