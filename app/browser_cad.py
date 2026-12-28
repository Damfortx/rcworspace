"""Piezas 3D (build123d + OpenCascade) dentro del navegador de cada visitante, con el mismo código del servidor. Ver docs/avion/specs/motor_3d_navegador.md.

El reparto que en el servidor hacen los procesos de mech3d/aircraft_build.py lo hacen aquí los workers de app/static/plane/engine_cad.js:
- el Python normal de la página (engine_worker.js, sin OpenCascade) dice qué trabajos hay (`plan`) y al final junta los resultados (`give` + la ruta de siempre);
- los pesados (engine_worker.js con `libs=`) hacen los trabajos (`start`, `job`). Cada uno devuelve sólo números y los archivos ya colocados para imprimir.
No hay copias: sólo se sustituye, desde fuera, el sitio donde aircraft_build lanza sus procesos (`_run`).
"""
import importlib.machinery
import json
import pickle
import sys
import types

from app import browser
from app.browser import call, keep_airfoil, keep_english, missing  # noqa: F401  (los usa engine_worker.js)

# build123d los importa al cargar y el camino de los aviones no los usa: vacíos, para no descargar 20 MB más.
EMPTY = {"scipy", "svgpathtools", "svgwrite", "svgelements", "ezdxf", "IPython", "requests", "threejs_materials", "fontTools", "ocpsvg", "lib3mf", "pygltflib",
         "ocp_gordon", "PIL", "bd_materials", "webcolors", "trianglesolver"}
_live = False                                                   # ya cargado: a partir de aquí, usar algo vacío es un error (y ese cálculo se le pide al servidor)
_parts, _comp = {}, {}


class _Any(type):
    def __getattr__(cls, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return _empty(f"{cls.__name__}.{k}")

    def __or__(cls, other):
        return cls

    __ror__ = __or__


def _empty(name):
    def init(self, *a, **k):
        if _live:
            raise browser.NeedsServer(name)
    return _Any(name, (), {"__init__": init})


class _Empties:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in EMPTY:
            return importlib.machinery.ModuleSpec(name, _Empties, is_package=True)

    @staticmethod
    def create_module(spec):
        return None

    @staticmethod
    def exec_module(m):
        def get(k):
            if k.startswith("__"):
                raise AttributeError(k)
            v = _empty(f"{m.__name__}.{k}")
            setattr(m, k, v)
            return v
        m.__getattr__ = get


def _tree():
    """Lo único de scipy que hace falta: cKDTree(P).query_pairs(r), con el que build123d une las aristas de un alambre."""
    import numpy as np

    class cKDTree:
        def __init__(self, P):
            self.P = np.asarray(P, float)

        def query_pairs(self, r):
            P, out = self.P, set()
            for a in range(0, len(P), 1024):
                d = ((P[a:a + 1024, None] - P[None]) ** 2).sum(2)
                i, j = np.nonzero(d <= r * r)
                i = i + a
                k = i < j
                out.update(zip(i[k].tolist(), j[k].tolist()))
            return out
    m = types.ModuleType("scipy.spatial")
    m.cKDTree = cKDTree
    m.__getattr__ = lambda k: _empty("scipy.spatial." + k)
    sys.modules["scipy.spatial"] = m


# ================================================================================================ en los dos tipos de worker
def _hold():
    """aircraft_build pide sus trabajos: aquí ya están hechos."""
    from app import aircraft_api
    from mech3d import aircraft_build as ab

    def run(d, plan, mode="build", mats=None, fmts=("stl",)):
        out = {}
        for name, key, K, inline in plan:
            for k in range(K) if key else ():
                r, files = _parts[ab._jkey(d, key, K, k)]
                out[(key, k)] = r if mode == "build" else {p: {t: f[t] for t in fmts} for p, f in files.items()}
        return out
    ab._run = run
    aircraft_api._run = lambda fn, *a: fn(*a)                   # (allí es un hilo aparte; aquí no hay hilos)


def _body(path, body):
    b = json.loads(body)
    return b.get("design") if path.endswith("/export") and isinstance(b, dict) else b


def plan(path, body):
    """[[huella, parte, clave, K, k], …] de los trabajos que hacen falta. Un diseño no válido: []; la ruta de siempre dirá qué le pasa."""
    from app import aircraft_api
    from mech3d import aircraft as A, aircraft_build as ab
    try:
        d = aircraft_api._design(_body(path, body))
        return json.dumps([[ab._jkey(d, key, K, k), name, key, K, k] for name, key, K, inline in ab._plan(d) if key for k in range(K)])
    except (browser.HTTPException, A.AirfoilError, AttributeError):
        return "[]"


def give(jk, data):
    """Un trabajo ya hecho, para juntarlo con los demás."""
    _parts[jk] = pickle.loads(data)


def clear():
    """Antes y después de juntar un avión."""
    from mech3d import aircraft_build as ab
    _hold()
    _parts.clear()
    ab._res_cache.clear()


# ================================================================================================ sólo en los pesados
def start():
    global _live
    sys.meta_path.insert(0, _Empties)
    _tree()
    browser.start()
    from mech3d import aircraft as A, aircraft_body, aircraft_build as ab, aircraft_ctx, radio_build  # noqa: F401
    if not hasattr(A.Solid, "wrapped") and isinstance(A.Solid, browser._Absent):
        raise RuntimeError("falta OpenCascade")
    res0 = ab._job_result

    def job_result(d, comp, k, t0):
        _comp["pieces"] = comp["pieces"]
        return res0(d, comp, k, t0)
    ab._job_result = job_result
    _live = True


def job(path, body, key, K, k, fmts):
    """Un trabajo: las piezas y, en la misma pasada, sus archivos en la postura de imprimir (en el servidor el ZIP las vuelve a leer o a construir)."""
    from app import aircraft_api
    from mech3d import aircraft as A, aircraft_build as ab
    from OCP.BRepTools import BRepTools
    d = aircraft_api._design(_body(path, body))
    v3, tess = A.is_v3(d), ab._tess
    try:
        r = ab._work(d, key, K, k)
        # Igual que app/public_worker.py (_solids): las piezas de cuerpo salen con la malla que se ve; las demás se teselan de cero, con su propia finura.
        seen = {id(p["shape"]): tess(p["shape"], ab.SKIN_TOL, ab.SKIN_ANG) for p in _comp["pieces"] if v3 and p["group"] in ab.BODY_GROUPS}
        for p in _comp["pieces"]:
            BRepTools.Clean_s(p["shape"].wrapped)
        ab._tess = lambda s, tol, ang: seen.get(id(s)) or tess(s, tol, ang)
        files = ab._export_files(_comp["pieces"], {p["id"]: p["head"]["print_matrix"] for p in r["pieces"]}, tuple(fmts), v3)
    finally:
        ab._tess = tess
        _comp.clear()
    return pickle.dumps((r, files), 5)
