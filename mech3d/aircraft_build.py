"""Taller de aviones RC — construcción en paralelo y respuesta detallada de /build y /export.

La geometría (perfiles, superficies, fuselaje, juntas...) vive en aircraft.py. Este módulo:
- reparte la construcción en PROCESOS (concurrent.futures + forkserver, todos los núcleos): cada «trabajo» construye algunas
  piezas de una parte del avión (ala, cola, fuselaje...) y devuelve sólo números (mallas teseladas, volúmenes, matrices),
  nunca objetos OCC. Las piezas izquierdas son el espejo de las derechas: su malla se espeja en vez de volver a teselar;
- calcula por pieza las «features» (costillas, largueros, espigas, huecos, agujeros, cortafuegos, bisagras) como mallas en
  posición de ensamble (ayudas visuales para las vistas tipo laminador), la ficha `info` y la postura de impresión
  `print_matrix` (también girada en diagonal sobre la cama si recta no cabe);
- añade los «extras» que no se imprimen (tubos de carbono, pasadores, tubo de unión central) y arma el ZIP de exportación.

Cómo se reparte: en modo «plan» (`aircraft._JOBCTX.job = {"plan": True}`) `aircraft._components` no construye nada y sólo dice
qué partes hay (clave de caché de cada una). Cada trabajo vuelve a llamar a `_components` con `{"key", "K", "k"}`: sólo se
construye esa parte y, dentro de ella, las piezas cuyo número `slot` cumple `slot % K == k` (ver `aircraft._want`).
"""
import ctypes, gc, io, json, math, multiprocessing as mp, os, re, tempfile, threading, time, zipfile
from collections import OrderedDict
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool

import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.TopAbs import TopAbs_Orientation
from OCP.TopLoc import TopLoc_Location

from mech3d import aircraft as A, aircraft_twin as tw

PIPE_VERSION = 7
SKIN_TOL, SKIN_ANG = 0.05, 0.2           # malla de la pieza (la «piel»)
FEAT_TOL, FEAT_ANG = 0.1, 0.3            # mallas de las features
PRINT_RATE = 7.0                         # mm³/s de plástico (para el tiempo estimado) + 15 % de movimientos
WORKERS = max(1, int(os.environ.get("MECH3D_PLANE_WORKERS") or (os.cpu_count() or 4)))
KIND_NAMES = {"tenon": ("espiga (macho)", "hueco (hembra)"), "pins": ("pasadores", "pasadores"), "none": ("a tope", "a tope")}


# ----------------------------------------------------------------------------------------------------------- procesos
RECYCLE = 60                             # trabajos por proceso antes de renovarlos (libera la memoria que OCC no devuelve)
STALL_S = 900.0                          # segundos sin que acabe NINGÚN trabajo para darlo por colgado (OCC, muy de vez en cuando, no vuelve)
_pool = None
_njobs = 0                               # trabajos lanzados al reparto actual
_pool_lock = threading.Lock()
_warm_started = False


def _get_pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            pp = os.environ.get("PYTHONPATH", "")
            if A.ROOT not in pp.split(os.pathsep):        # los procesos del forkserver deben poder importar «mech3d»
                os.environ["PYTHONPATH"] = A.ROOT + (os.pathsep + pp if pp else "")
            ctx = mp.get_context("forkserver")
            ctx.set_forkserver_preload(["mech3d.aircraft_build"])
            # sin max_tasks_per_child: en Python 3.11 el reparto se cuelga cuando los hijos llegan al tope (gh-115634); se renueva en _recycle()
            _pool = ProcessPoolExecutor(max_workers=WORKERS, mp_context=ctx,
                                        initializer=_worker_init, initargs=(os.getpid(),))
        return _pool


def _worker_init(server_pid):
    """En cada proceso hijo: OCC con pocos hilos (los que tocan por núcleo libre; antes 16 por proceso, que se estorbaban; las mallas salen idénticas)
    y, si el servidor que lo creó desaparece (parado o matado), el hijo se cierra solo."""
    try:
        from OCP.OSD import OSD_ThreadPool
        cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 4)
        nt = 1 if cores < 8 else max(2, min(4, cores // WORKERS))
        tp = OSD_ThreadPool.DefaultPool_s(nt)
        tp.Init(nt)
        tp.SetNbDefaultThreadsToLaunch(nt)
    except Exception:
        pass

    def watch():
        while True:
            time.sleep(2.0)
            try:
                os.kill(server_pid, 0)
            except ProcessLookupError:
                os._exit(0)
            except PermissionError:
                pass
    threading.Thread(target=watch, name="plane-watchdog", daemon=True).start()


def _shutdown():
    p = _pool
    if p is not None:
        for pr in list(getattr(p, "_processes", {}).values()):    # sin esperar: que no queden procesos huérfanos
            try:
                pr.terminate()
            except Exception:
                pass


import atexit
atexit.register(_shutdown)


def _reset_pool(kill=False):
    global _pool, _njobs
    with _pool_lock:
        p, _pool, _njobs = _pool, None, 0
    if p is not None:
        for pr in list((getattr(p, "_processes", None) or {}).values()) if kill else []:
            try:
                pr.kill()
            except Exception:
                pass
        try:
            p.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass


def _recycle():
    """Renueva los procesos ENTRE construcciones (con _build_lock tomado), nunca a mitad de una."""
    if _njobs >= RECYCLE * WORKERS:
        _reset_pool()


def _noop(i):
    return os.getpid()


def warm(background=True):
    """Arranca los procesos de trabajo antes de la primera construcción (importar build123d tarda ~2 s)."""
    global _warm_started
    if _warm_started:
        return
    _warm_started = True

    def run():
        try:
            list(_get_pool().map(_noop, range(WORKERS * 2)))
        except Exception:
            pass
    if background:
        threading.Thread(target=run, name="plane-warm", daemon=True).start()
    else:
        run()


class _scope:
    """Activa un «trabajo» en aircraft (plan / construir una parte) durante el bloque `with`."""

    def __init__(self, job):
        self.job = job

    def __enter__(self):
        self.prev = getattr(A._JOBCTX, "job", None)
        A._JOBCTX.job = self.job
        return self.job

    def __exit__(self, *exc):
        A._JOBCTX.job = self.prev
        return False


# ----------------------------------------------------------------------------------------------------------- mallas
def _tess(shape, tol, ang):
    """Como Shape.tessellate de build123d (mismos vértices y triángulos) pero ~4× más rápido: sin objetos Vector."""
    shape.mesh(tol, ang)
    Vs, Ts, off = [], [], 0
    for face in shape.faces():
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if poly is None:
            continue
        n, m = poly.NbNodes(), poly.NbTriangles()
        if loc.IsIdentity():
            P = [poly.Node(i) for i in range(1, n + 1)]
        else:
            tr = loc.Transformation()
            P = [poly.Node(i).Transformed(tr) for i in range(1, n + 1)]
        Vs.append(np.array([(q.X(), q.Y(), q.Z()) for q in P], float).reshape(-1, 3))
        T = np.array([(t.Value(1), t.Value(2), t.Value(3)) for t in (poly.Triangle(i) for i in range(1, m + 1))], np.int64).reshape(-1, 3) - 1 + off
        if face.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED:
            T = T[:, [0, 2, 1]]
        Ts.append(T)
        off += n
    if not Vs:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.vstack(Vs), np.vstack(Ts)


def _mesh_json(V, T, nd):
    return '{"v":' + json.dumps(np.round(np.asarray(V, float).ravel(), nd).tolist()) + ',"i":' + json.dumps(np.asarray(T).ravel().tolist()) + "}"


def _mirror_mesh(V, T):
    return V * np.array([1.0, -1.0, 1.0]), T[:, [0, 2, 1]]


def _frame(u):
    u = np.asarray(u, float)
    u = u / np.linalg.norm(u)
    a = np.cross(u, [1.0, 0, 0]) if abs(u[0]) < 0.9 else np.cross(u, [0, 1.0, 0])
    a /= np.linalg.norm(a)
    return u, a, np.cross(u, a)


def _cyl_mesh(p0, p1, r, n=18, r_in=None):
    """Cilindro (o tubo si r_in) entre p0 y p1."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    if np.linalg.norm(p1 - p0) < 1e-6 or r <= 0:
        return None
    _, a, b = _frame(p1 - p0)
    ang = np.linspace(0, 2 * math.pi, n, endpoint=False)
    ring = np.outer(np.cos(ang), a) + np.outer(np.sin(ang), b)
    i = np.arange(n)
    j = (i + 1) % n
    if r_in is None:
        V = np.vstack([p0 + r * ring, p1 + r * ring, p0, p1])
        c0, c1 = 2 * n, 2 * n + 1
        T = np.vstack([np.c_[i, n + j, j], np.c_[i, n + i, n + j], np.c_[np.full(n, c0), j, i], np.c_[np.full(n, c1), n + i, n + j]])
        return V, T
    V = np.vstack([p0 + r * ring, p1 + r * ring, p0 + r_in * ring, p1 + r_in * ring])
    o0, o1, q0, q1 = 0, n, 2 * n, 3 * n
    T = np.vstack([np.c_[o0 + i, o1 + j, o0 + j], np.c_[o0 + i, o1 + i, o1 + j],
                   np.c_[q0 + i, q0 + j, q1 + j], np.c_[q0 + i, q1 + j, q1 + i],
                   np.c_[o0 + i, o0 + j, q0 + j], np.c_[o0 + i, q0 + j, q0 + i],
                   np.c_[o1 + i, q1 + j, o1 + j], np.c_[o1 + i, q1 + i, q1 + j]])
    return V, T


def _strip_prism(PA, PB):
    """Prisma entre dos polígonos del tipo de Surf.inner (extradós de BF a BA y vuelta por el intradós, 2M puntos)."""
    PA, PB = np.asarray(PA, float), np.asarray(PB, float)
    n = len(PA)
    M = n // 2
    i = np.arange(n)
    j = (i + 1) % n
    T = [np.c_[i, j, n + j], np.c_[i, n + j, n + i]]
    k = np.arange(M - 1)
    u0, u1, l0, l1 = M - 1 - k, M - 2 - k, M + k, M + k + 1
    T += [np.c_[u0, l0, l1], np.c_[u0, l1, u1], np.c_[n + u0, n + l1, n + l0], np.c_[n + u0, n + u1, n + l1]]
    return np.vstack([PA, PB]), np.vstack(T)


def _ring_prism(O0, I0, O1, I1):
    """Anillo entre dos contornos cerrados (exterior O, interior I) en dos estaciones."""
    n = len(O0)
    i = np.arange(n)
    j = (i + 1) % n
    o0, o1, q0, q1 = 0, n, 2 * n, 3 * n
    T = np.vstack([np.c_[o0 + i, o0 + j, o1 + j], np.c_[o0 + i, o1 + j, o1 + i],
                   np.c_[q0 + i, q1 + j, q0 + j], np.c_[q0 + i, q1 + i, q1 + j],
                   np.c_[o0 + i, q0 + j, o0 + j], np.c_[o0 + i, q0 + i, q0 + j],
                   np.c_[o1 + i, o1 + j, q1 + j], np.c_[o1 + i, q1 + j, q1 + i]])
    return np.vstack([O0, O1, I0, I1]), T


def _box_sweep(c0, c1, eu, ev, du, dv):
    """Caja fina que va de c0 a c1 con sección 2du × 2dv en los ejes eu / ev."""
    cs = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    V = np.array([np.asarray(c, float) + np.asarray(eu) * su * du + np.asarray(ev) * sv * dv for c in (c0, c1) for su, sv in cs])
    T = []
    for a in range(4):
        b = (a + 1) % 4
        T += [(a, b, 4 + b), (a, 4 + b, 4 + a)]
    T += [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7)]
    return V, np.array(T)


def _merge_meshes(items):
    items = [m for m in items if m is not None and len(m[0]) and len(m[1])]
    if not items:
        return None
    Vs, Ts, off = [], [], 0
    for V, T in items:
        Vs.append(V)
        Ts.append(np.asarray(T) + off)
        off += len(V)
    return np.vstack(Vs), np.vstack(Ts)


def _clip_axis(p0, p1, s_of, lo, hi):
    """Tramo del segmento p0→p1 cuya coordenada de envergadura queda en [lo, hi] (o None)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    a, b = s_of(p0), s_of(p1)
    if abs(b - a) < 1e-9:
        return (p0, p1) if lo - 1e-6 <= a <= hi + 1e-6 else None
    t0, t1 = (lo - a) / (b - a), (hi - a) / (b - a)
    t0, t1 = max(0.0, min(t0, t1)), min(1.0, max(t0, t1))
    if t1 - t0 < 1e-6:
        return None
    return p0 + (p1 - p0) * t0, p0 + (p1 - p0) * t1


def _axis(shape):
    return getattr(shape, "axis_m3d", None)


# ----------------------------------------------------------------------------------------------------------- features
def _feat(kind, mesh, **kw):
    if mesh is None:
        return None
    V, T = mesh
    if not len(V) or not len(T):
        return None
    f = {"kind": kind, "V": np.asarray(V, float), "T": np.asarray(T, np.int64)}
    f.update(kw)
    return f


def _occ_feat(kind, shape, **kw):
    try:
        return _feat(kind, _tess(shape, FEAT_TOL, FEAT_ANG), **kw)
    except Exception:
        return None


def _surf_features(p, fx):
    surf = fx["surf"]
    L, vert = surf.L, surf.vert
    k_s = 2 if vert else 1
    s_of = (lambda P: P[2] - surf.z0) if vert else (lambda P: P[1])
    s0, s1 = p["span"]
    out = []
    wall, stc, Lt, clear = fx["wall"], fx["stc"], fx["Lt"], fx["clear"]
    ctrl_piece = bool(p.get("ctrl_piece"))
    skel = bool(fx.get("skel"))           # esqueleto (anexo 3): costillas con el contorno entero, sin erosionar
    ew = 0.02 if skel else wall
    # mandos detrás de una bisagra (uno o una lista; el spoiler lo dibuja aircraft_ctx)
    trail = [c for c in (fx.get("ctrls") or ([fx["ctrl"]] if fx.get("ctrl") else [])) if c.get("kind") != "spoiler" and c.get("hf")]

    def x_hinge(s):                       # costillas: hasta la pared de la bisagra
        v = [surf.local_x(s, c["hf"](s)[0] - c.get("front", c["gap"] / 2), "min") - (0.0 if skel else wall) for c in trail
             if c["mlo"] - wall - 1 <= s <= c["mhi"] + wall + 1]
        return min(v) if v else None

    def slab(a, b, e, **kw):
        if b - a < 0.05:
            return None
        ss = surf.ss(a, b)
        P = [surf.inner(s / L, e, x_max=x_hinge(s))[0] for s in ss]
        if any(p is None or len(p) != len(P[0]) for p in P):
            return None
        W = [surf.place(s / L, p) for s, p in zip(ss, P)]
        return _feat("rib", _merge_meshes([_strip_prism(p, q) for p, q in zip(W[:-1], W[1:])]), **kw)

    if not ctrl_piece:
        j, nseg, J, root = p["seg"], fx["nseg"], fx["J"], fx["root"]
        jin = J[j] if j > 0 else (root if not vert else ("none", None))
        jout = J[j + 1] if j < nseg - 1 else None
        # costillas: las interiores y los tabiques macizos junto a cada corte (dentro del collar de la junta)
        if fx["shell"] or skel:
            rt = stc["rib_t"]
            for r in p.get("ribs", []):
                out.append(slab(r - rt / 2, r + rt / 2, ew, at=round(float(r), 1)))
            va, vb = p.get("void", (s0, s1))
            if j > 0 or not vert:
                a = s0 + Lt + clear if jin[0] == "tenon" else s0
                a = min(a, va - 0.8)
                out.append(slab(max(s0, a), va, ew, at=round(float(s0), 1), bulkhead=True))
            if jout is not None:
                out.append(slab(vb, s1, ew, at=round(float(s1), 1), bulkhead=True))
            # refuerzo (tubo) alrededor de cada larguero
            for tube, hole in zip(fx["tubes"], fx["holes"]):
                at, ah = _axis(tube), _axis(hole)
                if at is None or ah is None:
                    continue
                seg = _clip_axis(at[0], at[1], s_of, s0, s1)
                if seg is not None:
                    out.append(_feat("spar", _cyl_mesh(seg[0], seg[1], at[2], r_in=ah[2])))
        # agujeros de los largueros (sólidos «fantasma»)
        for hole in fx["holes"]:
            ah = _axis(hole)
            if ah is None:
                continue
            seg = _clip_axis(ah[0], ah[1], s_of, s0, s1)
            if seg is not None:
                out.append(_feat("hole", _cyl_mesh(seg[0], seg[1], ah[2])))
        # juntas: espiga (macho) hacia la punta, hueco (hembra) o pasadores hacia la raíz
        if jin[0] == "tenon":
            out.append(_occ_feat("socket", jin[1][1]))
        pin_sets = []
        if jin[0] == "pins":
            pin_sets.append((jin[1], s0, s0 + Lt))
        if jout is not None:
            if jout[0] == "tenon":
                out.append(_occ_feat("joint", jout[1][0]))
            elif jout[0] == "pins":
                pin_sets.append((jout[1], s1 - Lt, s1))
        for cyls, lo_s, hi_s in pin_sets:       # agujero del pasador + refuerzo macizo a su alrededor (pieza hueca)
            for c in cyls:
                ah = _axis(c)
                seg = _clip_axis(ah[0], ah[1], s_of, lo_s, hi_s) if ah else None
                if seg is not None:
                    out.append(_feat("hole", _cyl_mesh(seg[0], seg[1], ah[2])))
                    if fx["shell"] or skel:
                        out.append(_feat("joint", _cyl_mesh(seg[0], seg[1], ah[2] + 1.2, r_in=ah[2])))
        for c in (fx.get("xsplit") or {}).get(p["seg"], ([], []))[1]:      # pasadores que cosen los trozos partidos a lo largo
            ah = _axis(c)
            out.append(_feat("hole", _cyl_mesh(ah[0], ah[1], ah[2])))
            if fx["shell"] or skel:
                out.append(_feat("joint", _cyl_mesh(ah[0], ah[1], ah[2] + 1.2, r_in=ah[2])))
    # bisagra de cada mando: el hueco entre la superficie fija y la móvil (en un mando, sólo la suya)
    for ctrl in trail:
        if ctrl_piece and p.get("ctrl") is not None and p["ctrl"] is not ctrl:
            continue
        hf, g = ctrl["hf"], ctrl["gap"]
        sa, sb = ctrl["sa"], (L if ctrl["sb"] >= L - 0.5 else ctrl["sb"])
        a, b = max(s0, sa), min(s1, sb)
        if b - a > 1:
            pts = []
            for s in (a, b):
                X, C = hf(s)
                _, th = surf.mid(s / L, ctrl["hinge"])
                pts.append(((X, C, surf.z0 + s) if vert else (X, s, C), th))
            ev = (0, 1, 0) if vert else (0, 0, 1)
            h = max(pts[0][1], pts[1][1]) / 2 + 0.6
            out.append(_feat("hinge", _box_sweep(pts[0][0], pts[1][0], (1, 0, 0), ev, max(g / 2, 0.2), h)))
    if fx.get("ctrls") is not None and (fx.get("mode") not in (None, "shell", "solid") or any(
            c.get("servo_meta") or c.get("kind") == "spoiler" for c in fx["ctrls"]) or any(
            getattr(t, "spar_m3d", None) for t in list(fx["tubes"]) + list(fx["holes"]) if t is not None) or any(
            s.get("kind") == "printed" for s in fx["spar_info"])):
        from mech3d import aircraft_ctx         # anexo 3: servos, canales, esqueleto, geodésica, pletinas, spoiler
        out += aircraft_ctx.extra_features(p, fx)
    return [f for f in out if f is not None]


def _key_features(p, fx, V, T):
    out = [_feat("joint", (V, T))]
    if fx is not None and fx["surf"].M is not None:       # superficie girada (V, incidencia): el larguero se recorta contra la malla de la llave
        surf = fx["surf"]
        lo_, hi_ = V.min(0) - 0.5, V.max(0) + 0.5
        for hole in fx["holes"]:
            ah = _axis(hole)
            if ah is None:
                continue
            a, b = surf.to_world([ah[0], ah[1]])
            seg = _clip_axis(a, b, lambda P: P[1], 0.0, float(hi_[1]))
            if seg is None or seg[0][0] > hi_[0] or seg[0][0] < lo_[0]:
                continue
            m = _cyl_mesh(seg[0], seg[1], ah[2])
            out.append(_feat("hole", _merge_meshes([m, _mirror_mesh(*m)])))
        return [f for f in out if f is not None]
    if fx is not None:
        surf = fx["surf"]
        bb = p["shape"].bounding_box()
        for hole in fx["holes"]:
            ah = _axis(hole)
            seg = _clip_axis(ah[0], ah[1], lambda P: P[1], 0.0, bb.max.Y) if ah else None
            if seg is None or surf.vert:
                continue
            lo, hi = np.minimum(seg[0], seg[1]) - ah[2], np.maximum(seg[0], seg[1]) + ah[2]
            if lo[0] > bb.max.X or hi[0] < bb.min.X or lo[2] > bb.max.Z or hi[2] < bb.min.Z:
                continue                      # el larguero no pasa por esta llave (p. ej. llave partida por la cápsula)
            m = _cyl_mesh(seg[0], seg[1], ah[2])
            out.append(_feat("hole", _merge_meshes([m, _mirror_mesh(*m)])))
    return [f for f in out if f is not None]


def _fus_features(p, fx):
    F, J, st, n = fx["F"], fx["J"], fx["st"], fx["n"]
    wall, Lt, clear = fx["wall"], fx["Lt"], fx["clear"]
    out = []
    if p["group"] == "hatch":
        return out
    i = p["seg"]
    X0, X1 = p["span"]
    if i == 0 and fx["fw_on"]:
        try:
            plate = A._cut(A._loft([F.sec(0.0), F.sec(fx["v0"])]), fx["fw_holes"])
            out.append(_occ_feat("firewall", plate))
        except Exception:
            pass
    if p.get("sleeve") is not None:
        out.append(_occ_feat("joint", p["sleeve"]))
    if i > 0 and J.get(i) == "tenon":
        o2, o3 = wall + clear, wall + clear + 2.0
        out.append(_feat("socket", _ring_prism(F.sec(X0, o2), F.sec(X0, o3), F.sec(X0 + Lt, o2), F.sec(X0 + Lt, o3))))
    for Xc, tr, lc in fx["bands"]:             # anillos engrosados (pasadores o «a tope») a cada lado del corte
        a, b = max(X0, Xc - lc), min(X1, Xc + lc)
        if b - a > 0.5:
            out.append(_feat("joint", _ring_prism(F.sec(a, wall), F.sec(a, wall + tr), F.sec(b, wall), F.sec(b, wall + tr))))
    for k, cyls in fx["pins"].items():
        for c in cyls:
            ah = _axis(c)
            seg = _clip_axis(ah[0], ah[1], lambda P: P[0], X0, X1) if ah else None
            if seg is not None:
                out.append(_feat("hole", _cyl_mesh(seg[0], seg[1], ah[2])))
    return [f for f in out if f is not None]


def _clip_feat(f, x0, x1, ax=0):
    """Recorta la malla de una feature a x0 ≤ X ≤ x1 (o Z si ax = 2), partiendo los triángulos que cruzan los planos."""
    tri = np.asarray(f["V"], float)[f["T"]]
    for sg, x in ((1.0, x0), (-1.0, x1)):
        out = []
        for t in tri:
            d = sg * (t[:, ax] - x)
            if (d >= 0).all():
                out.append(t)
            elif (d > 0).any():
                q = []
                for i in range(3):
                    a, b, da, db = t[i], t[(i + 1) % 3], d[i], d[(i + 1) % 3]
                    if da >= 0:
                        q.append(a)
                    if da * db < 0:
                        q.append(a + (b - a) * da / (da - db))
                out += [np.array([q[0], q[i], q[i + 1]]) for i in range(1, len(q) - 1)]
        if not out:
            return None
        tri = np.array(out)
    g = dict(f)
    g.update(V=tri.reshape(-1, 3), T=np.arange(len(tri) * 3).reshape(-1, 3))
    return g


def _features(p, fx, V, T):
    fs = _features_all(p, fx, V, T)
    if p.get("zr"):                            # medio trozo de fuselaje (arriba o abajo del ala): sólo lo de su mitad
        fs = [f if f.get("kind") == "_error" else _clip_feat(f, *p["zr"], ax=2) for f in fs]
    return [f for f in fs if f is not None]


def _features_all(p, fx, V, T):
    try:
        if p["id"].endswith("_key"):
            return _key_features(p, fx, V, T)
        fxp = p.get("fx")
        if p.get("feats") is not None:         # piezas de aircraft_body: traen sus propias ayudas visuales (ya en el mundo)
            fs = p["feats"]() if callable(p["feats"]) else p["feats"]
            return [f for f in fs or [] if f is not None]
        if not fxp:
            return []
        if fxp.get("type") == "surf":
            fs = _surf_features(p, fxp)
            if p.get("both"):                  # las dos mitades en una pieza (estabilizador entero): lo de la derecha y su reflejo
                fs = [f for f in fs if f is not None]
                fs += [dict(f, **dict(zip("VT", _mirror_mesh(f["V"], f["T"])))) for f in fs]
            if p.get("xr"):                    # trozo partido a lo largo de la cuerda: sólo lo que cae en su lado
                fs = [f for f in (_clip_feat(f, *p["xr"]) for f in fs) if f is not None]
            if fxp["surf"].M is not None:
                for f in fs:
                    f["V"] = fxp["surf"].to_world(f["V"])
            return fs
        if fxp.get("type") == "fus":
            return _fus_features(p, fxp)
    except Exception as e:                    # las features son una ayuda visual: nunca deben tumbar la construcción
        return [{"kind": "_error", "msg": f"{type(e).__name__}: {e}"}]
    return []


# ----------------------------------------------------------------------------------------------------------- postura de impresión
_ANG = np.radians(np.arange(0.0, 180.0, 1.0))
_AXES = [(0, 0, -1), (0, 0, 1), (0, -1, 0), (0, 1, 0), (-1, 0, 0), (1, 0, 0)]


def _hull2(P):
    P = np.unique(np.round(np.asarray(P, float), 2), axis=0)
    if len(P) < 3:
        return P
    P = P[np.lexsort((P[:, 1], P[:, 0]))]

    def half(pts):
        h = []
        for q in pts:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(q)
        return h
    lo, up = half(P), half(P[::-1])
    return np.array(lo[:-1] + up[:-1])


def orient(V, bases, bed, fallback=True, diagonal=True):
    """Cómo apoyar la pieza: primero sobre sus caras de corte (bases, por preferencia); con fallback también tumbada.
    En planta se usa la orientación de caja mínima (recta); si no cabe y diagonal=True, cualquier giro que quepa (p. ej. 45°).
    Devuelve dict(R 3×3, t 3, size [a,b,c], fits, base: índice en bases o -1 si tumbada, diag: bool, angle °)."""
    V = np.asarray(V, float)
    Vs = V if len(V) <= 6000 else V[np.linspace(0, len(V) - 1, 6000).astype(int)]
    bx, by, bz = bed
    cands = [(b, i) for i, b in enumerate(bases)] + ([(a, -1) for a in _AXES] if fallback or not bases else [])
    first, flat = None, []
    c, s = np.cos(_ANG), np.sin(_ANG)
    for n, bi in cands:
        R = A._rot_to(n)
        W = Vs @ R.T
        dz = float(W[:, 2].max() - W[:, 2].min())
        H = _hull2(W[:, :2])
        X = np.outer(c, H[:, 0]) - np.outer(s, H[:, 1])
        Y = np.outer(s, H[:, 0]) + np.outer(c, H[:, 1])
        dx, dy = X.max(1) - X.min(1), Y.max(1) - Y.min(1)
        k0 = int(np.argmin(dx * dy))
        if dy[k0] > dx[k0]:                   # lado largo a lo largo de X de la cama
            k0 = (k0 + 90) % 180
        ok = (dx <= bx + 1e-6) & (dy <= by + 1e-6)
        kk, diag = None, False
        for k in (k0, (k0 + 90) % 180):
            if ok[k]:
                kk = k
                break
        if kk is None and diagonal and ok.any():   # recta no cabe: el giro (p. ej. 45°) que deja más margen
            idx = np.where(ok)[0]
            kk = int(idx[np.argmin(np.maximum(dx[idx] / bx, dy[idx] / by))])
            diag = True
        fits = kk is not None and dz <= bz + 1e-6
        if kk is None:
            kk = k0
        q = _ANG[kk]
        Rz = np.array([[math.cos(q), -math.sin(q), 0], [math.sin(q), math.cos(q), 0], [0, 0, 1.0]])
        item = {"R": Rz @ R, "size": [round(float(dx[kk]), 1), round(float(dy[kk]), 1), round(dz, 1)], "fits": bool(fits),
                "base": bi, "diag": diag, "angle": float(np.degrees(q))}
        if first is None:
            first = item
        if bi >= 0 and fits:
            return _finish(item, V)
        if bi < 0:
            flat.append((dz, item))
    for _, item in sorted(flat, key=lambda t: t[0]):
        if item["fits"]:
            return _finish(item, V)
    return _finish(first, V)


def _finish(item, V):
    W = V @ item["R"].T
    lo, hi = W.min(0), W.max(0)
    item["t"] = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return item


def _mat4(R, t):
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = t
    return M


def _colmajor(M):
    return [round(float(x), 6) for x in np.asarray(M).T.ravel()]


# ----------------------------------------------------------------------------------------------------------- info de la pieza
def _swap_side(pid):
    if "R_" in pid or "L_" in pid:                        # dobles derivas: vtailR_1 ↔ vtailL_1
        return pid.replace("R_", "\0").replace("L_", "R_").replace("\0", "L_")
    return pid.replace("_R", "\0").replace("_L", "_R").replace("\0", "_L")


def _ledge(p, up):
    """¿Queda un saliente en el aire al imprimir de pie esta pieza? El trozo de detrás de la bisagra, donde acaba un mando (empieza, si va boca abajo) a media pieza."""
    s0, s1 = p["span"]
    for c in p["fx"].get("ctrls") or []:
        s = c["sb"] if up else c["sa"]
        if c.get("kind") != "spoiler" and s0 + 1 < s < s1 - 2 and p["shape"].bounding_box().max.X > c["hf"](s)[0] + 3:
            return True
    return False


def _orientation_text(p, o):
    g, bi = p["group"], o["base"]
    if p.get("orient_text"):
        return p["orient_text"] + ("" if o["fits"] else ". No cabe en tu cama: añade un corte")
    if bi < 0:
        txt = "Tumbada sobre su lado más plano (puede necesitar soportes)"
    elif p["id"].endswith("_key"):
        txt = "De pie sobre una de sus puntas (sin soportes)"
    elif g == "fuselage":
        txt = "De pie sobre la cara delantera (la del cortafuegos)" if p.get("seg") == 0 else "De pie sobre la cara del corte delantero"
        txt += " (sin soportes)"
    elif g == "hatch":
        txt = "Boca abajo, apoyada sobre el techo"
    elif p.get("ctrl_piece") and g == "spoiler":
        txt = "Tumbada como va en el ala, con la cara curva hacia arriba" if bi == 0 else "Boca abajo, sobre su cara de fuera"
    elif p.get("ctrl_piece"):
        txt = "Apoyada sobre la cara de la bisagra (sin soportes)" if bi == 0 else "De pie sobre su extremo interior"
    elif p.get("fx") and p["fx"].get("type") == "surf":
        vert = p["fx"]["surf"].vert
        sf = p["fx"]["surf"]
        n = sf.M[:3, :3].T @ np.asarray(p["bases"][bi]) if sf.M is not None else np.asarray(p["bases"][bi])
        if sf.roll and not vert and p["bases"][bi] == (0.0, -1.0, 0.0):
            txt = "De pie sobre el inglete de la raíz (queda inclinada: ponle soportes o un borde ancho)"
            return txt + ("" if o["fits"] else ". No cabe en tu cama: añade un corte")
        if n[2 if vert else 1] < 0:
            txt = ("De pie sobre la cara de la base" if vert else "De pie sobre la cara de la raíz") if p.get("seg") == 0 else "De pie sobre la cara del corte interior"
        else:
            txt = "De pie sobre la cara de la punta"
        txt += ", con un soporte sólo bajo el saliente que queda donde acaba el mando" if _ledge(p, n[2 if vert else 1] < 0) else " (sin soportes)"
    else:
        txt = "Apoyada sobre su cara plana"
    if o["diag"]:
        txt += f"; girada {o['angle'] % 90:.0f}° en la cama para que quepa en diagonal"
    if not o["fits"]:
        txt += ". No cabe en tu cama: añade un corte"
    return txt


def _joints(p, fx, mirror):
    """[(with_id, tipo, texto de posición, largo, holgura)] de la pieza (para la ficha); with_id se traduce a nombre al final."""
    if not fx:
        return [dict(j) for j in p.get("joints") or []]
    out = [dict(j) for j in p.get("joints") or []]
    if fx.get("type") not in ("surf", "fus"):
        return out
    Lt, clear = fx["Lt"], fx["clear"]
    if fx.get("type") == "surf":
        kind, vert = fx["kind"], fx["surf"].vert
        J, root, nseg, st = fx["J"], fx["root"], fx["nseg"], fx["st"]
        pre = f"{kind}R_" if vert and fx["surf"].sides == 2 else f"{kind}_{'' if vert else 'R'}"
        sg = -1 if mirror else 1

        def at(s):
            return f"a {s:.0f} mm de la base" if vert else f"Y = {sg * s if round(s) else 0:.0f} mm"

        def rec(wid, t, male, s):
            return {"with_id": wid, "kind": KIND_NAMES[t][0 if male else 1], "at": at(s),
                    "len": Lt if t != "none" else None, "clear": clear if t != "none" else None}
        if p["id"].endswith("_key"):
            return [rec(f"{kind}_R1", "tenon", True, 0.0), rec(f"{kind}_L1", "tenon", True, 0.0)]
        if p.get("ctrl_piece"):
            u0, u1 = p["span"]
            for j in range(nseg):
                if st[j] < u1 - 0.5 and st[j + 1] > u0 + 0.5:
                    a, b = max(u0, st[j]), min(u1, st[j + 1])
                    txt = f"de {a:.0f} a {b:.0f} mm de la base" if vert else f"de {at(a)} a {at(b)}"
                    out.append({"with_id": pre + str(j + 1), "kind": "bisagra", "at": txt, "len": None,
                                "clear": (p.get("ctrl") or {}).get("gap", fx["g"])})
        else:
            j = p["seg"]
            if j > 0:
                out.append(rec(pre + str(j), J[j][0], False, st[j]))
            elif not vert and not p.get("both"):
                t = root[0]
                out.append(rec(f"{kind}_key" if t == "tenon" else f"{kind}_L1", t, False, 0.0))
            if j < nseg - 1:
                out.append(rec(pre + str(j + 2), J[j + 1][0], True, st[j + 1]))
        if mirror:
            for r in out:
                r["with_id"] = _swap_side(r["with_id"])
        return out
    if fx.get("type") == "fus":
        if p["group"] == "hatch":
            return []
        J, st, n, i = fx["J"], fx["st"], fx["n"], p["seg"]
        if i > 0:
            t = J[i]
            out.append({"with_id": f"fus_{i}", "kind": KIND_NAMES[t][1], "at": f"X = {st[i]:.0f} mm", "len": Lt if t != "none" else None,
                        "clear": clear if t != "none" else None})
        if i < n - 1:
            t = J[i + 1]
            out.append({"with_id": f"fus_{i + 2}", "kind": KIND_NAMES[t][0], "at": f"X = {st[i + 1]:.0f} mm", "len": Lt if t != "none" else None,
                        "clear": clear if t != "none" else None})
    return out


def _piece_spars(p, fx):
    if not fx or fx.get("type") != "surf" or p.get("ctrl_piece"):
        return []
    surf = fx["surf"]
    s_of = (lambda P: P[2] - surf.z0) if surf.vert else (lambda P: P[1])
    out = []
    for sp in fx["spar_info"]:
        if "p0" not in sp:
            continue
        if p["id"].endswith("_key"):
            bb = p["shape"].bounding_box()
            seg = _clip_axis(sp["p0"], sp["p1"], s_of, 0.0, bb.max.Y)
            ln = 2 * float(np.linalg.norm(seg[1] - seg[0])) if seg else 0.0
        else:
            seg = _clip_axis(sp["p0"], sp["p1"], s_of, *p["span"])
            ln = float(np.linalg.norm(seg[1] - seg[0])) if seg else 0.0
        if ln > 0.5:
            out.append({"d": sp["d"], "pos": sp["pos"], "length": round(ln, 1)})
            if sp.get("kind"):                     # varilla / pletina / viga impresa (anexo 3); sin «kind» = tubo
                out[-1].update(kind=sp["kind"], h=sp.get("h"))
    return out


def _info(p, d, o, vol, mass, dims, mirror_name=None, fx=None):
    fx = fx or p.get("fx")
    key = p["id"].endswith("_key")
    pr = d["print"]
    dens = _dens(p, d)
    vprint = mass / dens * 1000.0
    notes, extra_info = [], {}
    wall, ribs, rst = None, 0, []
    if fx and fx.get("type") == "surf":
        stc = fx["stc"]
        if fx["shell"] and not key:
            wall = stc["wall"]
            per = max(1, round(wall / 0.4))
            notes.append(f"Hueca: pared de {wall:g} mm = {per} perímetro(s) de 0.4 mm.")      # (con 0 % de relleno el laminador se salta los tabiques: aircraft_3mf)
            if not p.get("ctrl_piece"):
                ribs = len(p.get("ribs", []))
                rst = [round(float(r), 1) for r in p.get("ribs", [])]
                notes.append("Lleva un tabique macizo junto a cada corte (dentro del collar de la junta).")
        skel = bool(fx.get("skel"))
        if skel and not key and not p.get("ctrl_piece"):         # esqueleto: costillas a la vista (anexo 3)
            ribs = len(p.get("ribs", []))
            rst = [round(float(r), 1) for r in p.get("ribs", [])]
        if fx.get("mode") == "geodesic" and not key and not p.get("ctrl_piece"):
            ribs = len(p.get("diag", []))
        if (not fx["shell"] and not skel) or key:
            notes.append("Maciza: imprímela con 2 perímetros y 10–15 % de relleno.")
        if key:
            notes.append("Llave central: une las dos mitades por la raíz; pégala con epoxi." +
                         (f" Va doblada con el ángulo exacto de la V ({abs(fx['surf'].roll):.0f}° por lado)." if fx["surf"].roll else ""))
        if p.get("ctrl_piece") and p["group"] != "spoiler" and not (p.get("ctrl") or {}).get("trim"):      # (lo dice aircraft_mandos.note)
            notes.append(f"Superficie de mando: se une con bisagras (cinta o bisagras de CA) dejando un hueco de "
                         f"{(p.get('ctrl') or {}).get('gap', fx['g']):g} mm.")
        elif fx["surf"].vert and fx.get("root_note") and (p.get("seg") == 0 or "Se parte" in fx["root_note"] or p.get("seg") == fx["nseg"] - 1):
            notes.append(fx["root_note"])
        elif fx["surf"].vert and p.get("seg") == 0:
            notes.append("Su base se encaja en la ranura del fuselaje y se pega vertical (comprueba con una escuadra).")
        if fx.get("ctrls") is not None:
            from mech3d import aircraft_ctx         # huecos de servo, esqueleto / geodésica, spoiler (anexo 3)
            nt, servos, control = aircraft_ctx.piece_notes(p, fx, bool(mirror_name))
            notes += nt
            extra_info = {"servos": servos} if servos else {}
            if control:
                extra_info["control"] = control
            if fx.get("mode") not in (None, "shell", "solid"):
                extra_info["structure"] = fx["mode"]
    elif fx and fx.get("type") == "fus":
        wall = fx["wall"]
        if p["group"] == "hatch":
            notes.append("Tapa de batería: no se pega; sujétala con cinta o imanes de 6×2 mm.")
        else:
            notes.append(f"Hueca: pared de {wall:g} mm.")
            if p.get("seg") == 0 and fx["fw_on"]:
                notes.append("Lleva delante la placa del motor (cortafuegos) con sus agujeros.")
            h = fx.get("hatch")
            if h is not None and h["x0"] < p["span"][1] and h["x1"] > p["span"][0]:
                notes.append("Tiene la abertura de la tapa de batería en el techo.")
    elif p.get("solid_mode"):
        notes.append("Maciza: imprímela con 2 perímetros y 10–15 % de relleno.")
    if p.get("wall") is not None:
        wall = p["wall"]
    if p.get("notes"):                         # piezas de aircraft_body
        notes += [str(n) for n in p["notes"]]
    if mirror_name:
        notes.append(f"Es la pieza simétrica (espejo) de «{mirror_name}».")
    if not o["fits"]:
        notes.append(f"No cabe en tu cama ({pr['bed'][0]:g}×{pr['bed'][1]:g}×{pr['bed'][2]:g} mm): añade o mueve un corte.")
    res = {"dims": [round(float(x), 1) for x in dims], "print_size": o["size"], "volume": round(vol, 1), "mass_g": round(mass, 1),
           "material": A.MATERIAL_NAME[p.get("material") or pr["material"]], "wall": wall, "ribs": ribs, "rib_stations": rst,
           "spars": _piece_spars(p, fx), "joints": [], "orientation": _orientation_text(p, o),
           "print_min": int(round(vprint / PRINT_RATE * 1.15 / 60.0)), "notes": notes}
    if p.get("ties"):
        res["ties"] = p["ties"]                # tiritas que se cortan antes de armar (aircraft.ties): lo que ocupan dentro del hueco del ala
    res.update(extra_info)                     # servos, control, structure (anexo 3; sólo si hay algo)
    return res


def _keep_fine(p, d):
    """bounding_box() de build123d 0.14 borra la malla del sólido: a un cuerpo con ranuras de servo se le iba la fina de aircraft_body y se
    rehacía con tolerancia relativa (la piel de 0,8 mm quedaba en 0,2 por zonas). Si falta, se vuelve a hacer justo antes de leerla.
    print.mesh = "fine": más fina todavía (sólo aspecto)."""
    fn = A._hook("fine_mesh") if p["group"] in BODY_GROUPS and A.is_v3(d) and d["fuselage"].get("kind") != "profile" else None      # (la tabla es plana: no la lleva)
    if fn is None or p.get("_fina"):
        return
    if d["print"].get("mesh") == "fine":
        fn(p["shape"], 0.06, 0.3, 0.03)
        p["_fina"] = True
    elif not BRepTools.Triangulation_s(p["shape"].wrapped, 1e-3):
        fn(p["shape"])


def _dens(p, d):
    """g/cm³ de la pieza: la del filamento elegido o la suya (la pata plana del tren va siempre en PETG)."""
    return A.DENSITY[p.get("material") or d["print"]["material"]]


# ----------------------------------------------------------------------------------------------------------- un trabajo (en el proceso hijo)
def _record(p, d, fx0, src=None):
    """Datos de una pieza ya construida (sólo números). src = registro de la pieza de la que es espejo."""
    pr = d["print"]
    dens = _dens(p if src is None else src["_p"], d)
    diag = pr.get("fit_diagonal", True)
    if src is None:
        sh = p["shape"]
        fxp = fx0 if p["id"].endswith("_key") else p.get("fx")
        # validez ANTES de teselar: una arista de 0.0002 mm (p. ej. en un mando en esqueleto) deja el sólido válido, pero tras
        # teselar OCC la marca por su polígono y saldría un aviso falso (la malla sigue cerrada)
        valid, nsol = bool(sh.is_valid), len(sh.solids())
        _keep_fine(p, d)
        V, T = _tess(sh, SKIN_TOL, SKIN_ANG)
        vol, area = float(sh.volume), float(sh.area)
        if p["group"] in BODY_GROUPS and A.is_v3(d) and A._hook("exact_vol") is not None:
            vol = A._hook("exact_vol")(sh)
        try:
            c = sh.center()
            cen = [float(c.X), float(c.Y), float(c.Z)]
        except Exception:
            cen = (V.mean(0).tolist() if len(V) else [0.0, 0.0, 0.0])
        ty = np.array([0.0, p.get("ty", 0.0), 0.0])          # dos cuerpos: las ayudas se calculan en el marco de uno y se llevan a su sitio
        feats = _features(p, fxp, V - ty if ty[1] else V, T)
        for f in feats if ty[1] else ():
            if f.get("kind") != "_error":
                f["V"] = f["V"] + ty
        o = orient(V, p["bases"], pr["bed"], p["fallback"], diag)
        M = _mat4(o["R"], o["t"])
        info = _info(p, d, o, vol, A._mass({"volume": vol, "area": area, "solid_mode": p["solid_mode"]}, dens),
                     V.max(0) - V.min(0) if len(V) else [0, 0, 0], fx=fxp)
        joints = _joints(p, fxp, False)
    else:
        V, T = _mirror_mesh(src["_V"], src["_T"])
        vol, area, valid, nsol = src["_vol"], src["_area"], src["_valid"], src["_nsol"]
        cen = [src["_cen"][0], -src["_cen"][1], src["_cen"][2]]
        feats = []
        for f in src["_feats"]:
            if f.get("kind") == "_error":
                feats.append(f)
                continue
            Vm, Tm = _mirror_mesh(f["V"], f["T"])
            g = dict(f)
            g.update(V=Vm, T=Tm)
            feats.append(g)
        Mi = np.diag([1.0, -1.0, 1.0, 1.0])
        M = Mi @ src["_M"] @ Mi                  # espejo en la cama ∘ postura de la derecha ∘ espejo del avión (giro propio)
        o = dict(src["_o"])
        fxp = fx0 if src["id"].endswith("_key") else src["_p"].get("fx")
        info = _info(src["_p"], d, o, vol, src["_mass"], V.max(0) - V.min(0), mirror_name=src["name"], fx=fxp)
        joints = _joints(src["_p"], fxp, True)
    mass = A._mass({"volume": vol, "area": area, "solid_mode": p["solid_mode"]}, dens)
    info["joints"] = tw.joints(joints, p["twin"]) if p.get("twin") else joints
    warn = []
    if not o["fits"]:
        s = o["size"]
        warn.append(f"No cabe en la cama ({pr['bed'][0]:g}×{pr['bed'][1]:g}×{pr['bed'][2]:g} mm): impresa mide {s[0]:.0f}×{s[1]:.0f}×{s[2]:.0f} mm. Añade o mueve un corte.")
    if nsol > 1:
        warn.append(f"La pieza salió en {nsol} trozos sueltos: revisa cortes y posiciones.")
    if not valid:
        warn.append("La geometría tiene algún defecto: revisa la pieza en el laminador.")
    ferr = [f["msg"] for f in feats if f.get("kind") == "_error"]
    feats = [f for f in feats if f.get("kind") != "_error"]
    lo, hi = (V.min(0), V.max(0)) if len(V) else (np.zeros(3), np.zeros(3))
    head = {"id": p["id"], "name": p["name"], "group": p["group"], **({"surface": p["surface"]} if p.get("surface") else {}),
            "bbox": [[round(float(x), 2) for x in lo], [round(float(x), 2) for x in hi]],
            "volume": round(vol, 1), "mass_g": round(mass, 1), "print_size": o["size"], "fits_bed": bool(o["fits"]), "warn": warn,
            "centroid": [round(float(x), 2) for x in cen], "print_matrix": _colmajor(M), "info": info}
    if p.get("control"):                      # cuernos (radio_build): giran con ese mando
        head["control"] = p["control"]
    fj = []
    for f in feats:
        extra = {k: v for k, v in f.items() if k not in ("kind", "V", "T")}
        fj.append(json.dumps(dict({"kind": f["kind"]}, **extra))[:-1] + ',"mesh":' + _mesh_json(f["V"], f["T"], 2) + "}")
    rec = {"id": p["id"], "name": p["name"], "group": p["group"], "surface": p.get("surface"), "head": head, "explode": list(p["explode"]),
           "mesh_json": _mesh_json(V, T, 3), "feat_json": "[" + ",".join(fj) + "]", "feat_errors": ferr,
           "volume": vol, "area": area, "solid_mode": p["solid_mode"], "mass_g": mass, "valid": valid, "nsolids": nsol,
           "fits_bed": bool(o["fits"]), "print_size": o["size"], "ntris": int(len(T)),
           # privados (sólo dentro del trabajo, para espejar sin volver a calcular)
           "_V": V, "_T": T, "_vol": vol, "_area": area, "_valid": valid, "_nsol": nsol, "_cen": cen, "_feats": feats, "_M": M, "_o": o,
           "_p": p, "_mass": mass}
    return rec


def _extras(d, comp, fx):
    """Piezas que NO se imprimen: tubos de carbono de los largueros, pasadores y tubo de unión central."""
    out = []
    if not fx:
        return out
    pr = d["print"]
    Lt, pin_d = pr["tenon_len"], pr["pin_d"]
    if fx.get("type") == "surf":
        kind, surf = fx["kind"], fx["surf"]
        names = {"wing": ("ala derecha", "ala izquierda"), "htail": ("estabilizador derecho", "estabilizador izquierdo"),
                 "vtail": ("deriva", None)}.get(kind, (kind, kind + " (espejo)"))
        if fx.get("label"):                                # aviones v3: nombre según el papel de la superficie
            names = (A.surf_names(d, kind)[1].lower(), (A.surf_names(d, kind)[2] or "").lower())
        sides = [(False, names[0])] + ([] if surf.sides == 1 else [(True, names[1])])
        n0 = len(out)
        whole = tw.rods(d, kind, fx["spar_info"])          # dos cuerpos: tubos enteros de uno a otro
        for dd, ln, nm, a, b in whole or []:
            out.append({"kind": "rod", "group": kind, "name": nm, "d": dd, "length": round(ln, 1), "mesh": _cyl_mesh(np.array(a), np.array(b), dd / 2)})
        for sp in fx["spar_info"] if not whole else []:
            if "p0" not in sp:
                continue
            P0, P1 = np.asarray(sp["p0"], float), np.asarray(sp["p1"], float)
            u = (P1 - P0) / max(np.linalg.norm(P1 - P0), 1e-9)
            s1 = P1[2] - surf.z0 if surf.vert else P1[1]
            # de 1 mm fuera de la raíz hasta 1 mm antes de la punta; si el larguero acaba antes (end < 1), hasta su final
            a, b = P0 + u, (P1 - u if s1 >= surf.L - 0.5 else P1)
            ln = float(np.linalg.norm(b - a))
            sk = sp.get("kind", "tube")                    # anexo 3: sólo lo que se compra (tubo, varilla, pletina)
            if sk == "printed":
                continue
            if sp.get("through"):                          # larguero recto: un solo tubo que cruza el avión de lado a lado
                a, ln = b * np.array([1.0, -1.0, 1.0]), 2 * float(abs(b[1]))
                nm = {"wing": "ala", "htail": "estabilizador"}.get(kind, names[0]) + ", de lado a lado"
                title = f"{'Varilla' if sk == 'rod' else 'Tubo'} de carbono Ø{sp['d']:g} × {ln:.0f} mm ({nm})"
                out.append({"kind": "rod", "group": kind, "name": title, "d": sp["d"], "length": round(ln, 1), "mesh": _cyl_mesh(a, b, sp["d"] / 2), "_mir": False,
                            **({"spar_kind": sk, "h": sp.get("h")} if sk != "tube" else {})})
                continue
            for mir, nm in sides:
                if sk == "strip" and sp.get("eu") and sp.get("h"):
                    m = _box_sweep(a, b, np.asarray(sp["eu"]), np.asarray(sp["ev"]), sp["d"] / 2, sp["h"] / 2)
                    title = f"Pletina de carbono {sp['d']:g} × {sp['h']:g} × {ln:.0f} mm ({nm})"
                else:
                    m = _cyl_mesh(a, b, sp["d"] / 2)
                    title = (f"Varilla de carbono Ø{sp['d']:g} × {ln:.0f} mm ({nm})" if sk == "rod" else
                             f"Tubo de carbono Ø{sp['d']:g} × {ln:.0f} mm ({nm})")
                if mir:
                    m = _mirror_mesh(*m)
                out.append({"kind": "rod", "group": kind, "name": title, "d": sp["d"], "length": round(ln, 1), "mesh": m, "_mir": mir})
                if sk != "tube":
                    out[-1].update(spar_kind=sk, h=sp.get("h"))
        for q in fx.get("rods") or []:                     # varillas de las bisagras de pasador: puntos en el marco de la superficie, como los largueros
            m, ln = _cyl_mesh(q["p0"], q["p1"], q["d"] / 2), float(np.linalg.norm(np.subtract(q["p1"], q["p0"])))
            for mir in ((False, True) if q.get("mirror") else (False,)):
                out.append({"kind": "rod", "group": kind, "name": q["name"], "d": q["d"], "length": round(ln, 1), "mesh": _mirror_mesh(*m) if mir else m, "_mir": mir})
        pins = [c for t, cs in [fx["J"][i] for i in sorted(fx["J"])] if t == "pins" for c in cs]
        pins += [c for j in sorted(fx.get("xsplit") or {}) for c in fx["xsplit"][j][1]]
        root_pins = fx["root"][1] if fx["root"][0] == "pins" and not surf.vert else []
        for c, both in [(c, surf.sides == 2) for c in pins] + [(c, False) for c in root_pins]:
            ah = _axis(c)
            if ah is None:
                continue
            ln = float(np.linalg.norm(np.subtract(ah[1], ah[0])))
            for mir in ((False, True) if both else (False,)):
                m = _cyl_mesh(ah[0], ah[1], pin_d / 2)
                if mir:
                    m = _mirror_mesh(*m)
                out.append({"kind": "pin", "group": kind, "name": f"Pasador Ø{pin_d:g} × {ln:.0f} mm", "d": pin_d, "length": round(ln, 1), "mesh": m,
                            "_mir": mir})
        if surf.M is not None:                             # al mundo (las del lado izquierdo ya vienen espejadas en el marco plano)
            for e in out[n0:]:
                if e["mesh"] is not None:
                    V = e["mesh"][0]
                    e["mesh"] = (surf.to_world(V), e["mesh"][1]) if not e.pop("_mir", False) else (
                        surf.to_world(V * np.array([1.0, -1.0, 1.0])) * np.array([1.0, -1.0, 1.0]), e["mesh"][1])
        for a, b in fx.get("link_pins") or []:             # pasadores que unen la deriva con el estabilizador o el ala
            ln = float(np.linalg.norm(np.subtract(b, a)))
            for mir in ((False, True) if surf.sides == 2 else (False,)):
                m = _cyl_mesh(a, b, pin_d / 2)
                out.append({"kind": "pin", "group": kind, "name": f"Pasador Ø{pin_d:g} × {ln:.0f} mm", "d": pin_d, "length": round(ln, 1),
                            "mesh": _mirror_mesh(*m) if mir else m})
        for e in out:
            e.pop("_mir", None)
        jn = d["wing"].get("joiner") if kind == "wing" else None
        if isinstance(jn, dict) and jn.get("on") and d.get("type") == "flying_wing":
            try:
                ln = float(jn.get("len", 0))
                try:
                    lm = ((A.flight_stats(d) or {}).get("joiner") or {}).get("len_max")
                    if lm:
                        ln = min(ln, float(lm))
                except Exception:
                    pass
                P = surf.point(0.0, float(jn.get("pos", 0.45)))
                if ln > 2:
                    a, b = (P[0], -ln / 2, P[2]), (P[0], ln / 2, P[2])
                    out.append({"kind": "joiner", "group": kind, "name": f"Tubo de unión central Ø{float(jn.get('d', 6)):g} × {ln:.0f} mm",
                                "d": float(jn.get("d", 6)), "length": round(ln, 1), "mesh": _cyl_mesh(a, b, float(jn.get("d", 6)) / 2)})
            except Exception:
                pass
    elif fx.get("type") == "fus":
        for k in sorted(fx["pins"]):
            for c in fx["pins"][k]:
                ah = _axis(c)
                if ah is None:
                    continue
                ln = float(np.linalg.norm(np.subtract(ah[1], ah[0])))
                m, ty = _cyl_mesh(ah[0], ah[1], pin_d / 2), comp.get("twin") or 0.0
                for q in ([(m[0] + np.array([0.0, s * ty, 0.0]), m[1]) for s in (1, -1)] if ty else [m]):
                    out.append({"kind": "pin", "group": "fuselage", "name": f"Pasador Ø{pin_d:g} × {ln:.0f} mm", "d": pin_d, "length": round(ln, 1), "mesh": q})
    res = []
    for e in out:
        m = e.pop("mesh")
        e["mesh_json"] = _mesh_json(m[0], m[1], 2) if m is not None else '{"v":[],"i":[]}'
        res.append(e)
    return res


def _clean(v):
    """Datos de info de una parte → sólo tipos JSON (por si alguien guarda objetos ahí)."""
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items() if not str(k).startswith("_") and k != "fx"}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    return None


def _job_result(d, comp, k, t0):
    recs, by_id = [], {}
    fxs = [p["fx"] for p in comp["pieces"] if p.get("fx")]
    fx0 = fxs[0] if fxs else None
    for p in comp["pieces"]:
        src = by_id.get(p.get("mirror_of"))
        r = _record(p, d, fx0, src)
        by_id[p["id"]] = r
        recs.append(r)
    extras = _extras(d, comp, fx0) if k == 0 else []
    for r in recs:
        for key in [x for x in r if x.startswith("_")]:
            del r[key]
    return {"pieces": recs, "warns": list(comp.get("warns", [])), "info": _clean(comp.get("info", {})), "extras": extras,
            "time_s": round(time.time() - t0, 2), "pid": os.getpid()}


def _mirror_stl(data):
    """STL binario reflejado en Y (con los triángulos dados la vuelta)."""
    a = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), -1, 84).copy()
    a["n"][:, 1] *= -1
    a["v"][:, :, 1] *= -1
    a["v"] = a["v"][:, [0, 2, 1]]
    return data[:84] + a.tobytes()


BODY_GROUPS = {"fuselage", "hatch", "canopy", "cowl", "nacelle", "boom_mount", "gear", "wheel", "float", "strut", "duct"}


def _mesh_stl(V, T, M):
    """STL binario de una malla llevada a su postura de impresión (M = 4×4)."""
    P = (np.asarray(V, float) @ M[:3, :3].T + M[:3, 3])[np.asarray(T)]
    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(N, axis=1)
    Q = P.astype("<f4")                           # sólo sobran los que tienen dos vértices iguales (quitar otros abriría la malla)
    k = (Q[:, 0] != Q[:, 1]).any(1) & (Q[:, 1] != Q[:, 2]).any(1) & (Q[:, 0] != Q[:, 2]).any(1)
    a = np.zeros(int(k.sum()), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    a["n"], a["v"] = N[k] / np.maximum(ln[k, None], 1e-12), Q[k]
    return b"Mech3D".ljust(80, b" ") + int(len(a)).to_bytes(4, "little") + a.tobytes()


def _sew(data):
    """OCC escribe a veces el mismo punto con una millonésima de diferencia en dos caras vecinas, y el laminador ve la malla abierta. Si pasa, se igualan (cada eje por su lado,
    lo que dista menos de 0,00002 mm); si la malla ya está cerrada, sale tal cual."""
    a = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), -1, 84)

    def is_open(v):
        u, i = np.unique(v.reshape(-1, 3), axis=0, return_inverse=True)
        t = i.reshape(-1, 3).astype(np.int64)
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
        e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        return (np.sort(e[:, 0] * len(u) + e[:, 1]) != np.sort(e[:, 1] * len(u) + e[:, 0])).any()
    if not len(a) or not is_open(a["v"]):
        return data
    v = a["v"].copy()
    for k in range(3):
        u, i = np.unique(v[:, :, k], return_inverse=True)
        g = np.r_[0, np.cumsum(np.diff(u.astype(float)) > 2e-5)]
        v[:, :, k] = u[np.unique(g, return_index=True)[1]][g][i].reshape(-1, 3)
    if is_open(v):
        return data
    b = a.copy()
    b["v"] = v
    b = b[(v[:, 0] != v[:, 1]).any(1) & (v[:, 1] != v[:, 2]).any(1) & (v[:, 0] != v[:, 2]).any(1)]
    return data[:80] + int(len(b)).to_bytes(4, "little") + b.tobytes()


def _export_files(pieces, mats, fmts, mirror=False, d=None):
    """Archivos de cada pieza en su postura. mirror (v3): las piezas de cuerpo (paredes curvas y finas) salen con la MISMA malla que se ve en pantalla,
    ya comprobada contra su volumen, y las izquierdas son el reflejo de su pareja: teselarlas otra vez perdía hasta un 5 % del volumen."""
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        for p in pieces:
            M = mats.get(p["id"])
            if M is None:
                continue
            rows = np.asarray(M, float).reshape(4, 4).T
            U, _, Vt = np.linalg.svd(rows[:3, :3])       # la matriz viene redondeada: OCC exige un giro exacto
            rows[:3, :3] = U @ Vt
            sh = p["shape"].transform_shape(A.Matrix(rows.tolist()))
            files = {}
            src = out.get(p.get("mirror_of"), {}).get("stl") if mirror else None
            for t in fmts:
                if t == "stl" and src:                   # postura izquierda = espejo ∘ postura derecha ∘ espejo (ver _record)
                    files[t] = _mirror_stl(src)
                    continue
                if t == "stl" and mirror and p["group"] in BODY_GROUPS:
                    if d is not None:                    # (public_worker y browser_cad no lo pasan: traen ya la malla que salió de _record)
                        _keep_fine(p, d)
                    files[t] = _mesh_stl(*_tess(p["shape"], SKIN_TOL, SKIN_ANG), rows)
                    continue
                path = os.path.join(tmp, f"x.{t}")
                if t == "stl":
                    A.export_stl(sh, path, tolerance=0.02, angular_tolerance=0.15)
                else:
                    A.export_step(sh, path)
                with open(path, "rb") as f:
                    files[t] = f.read()
                if t == "stl":
                    files[t] = _sew(files[t])
            out[p["id"]] = files
    return out


def _trim():
    """Devuelve al sistema la memoria que OCC deja reservada (hasta 2–4 GB por proceso tras una pieza difícil)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:                         # otro sistema (macOS, musl): sin efecto
        pass


def _work(d, key, K, k, mode="build", mats=None, fmts=("stl",)):
    try:
        return _work_run(d, key, K, k, mode, mats, fmts)
    finally:
        _trim()


def _work_run(d, key, K, k, mode, mats, fmts):
    """Trabajo de un proceso hijo: construye las piezas `slot % K == k` de la parte `key`."""
    t0 = time.time()
    with _scope({"key": key, "K": K, "k": k}):
        comps = A._components(d)
    comp = next((c for _, c in comps if c.get("_key") == key and not c.get("_skip")), None)
    if comp is None:
        raise RuntimeError("no se encontró la parte del avión a construir")
    if mode == "export":
        return _export_files(comp["pieces"], mats or {}, fmts, A.is_v3(d), d)
    return _job_result(d, comp, k, t0)


# ----------------------------------------------------------------------------------------------------------- plan y montaje (proceso principal)
def _split(name, d):
    c = d.get("cuts", {})
    if name == "wing" and not A.is_v3(d):
        w = d["wing"]
        n = len(c.get("wing", [])) + 1 + (1 if d.get("type") == "flying_wing" and isinstance(w.get("kink"), dict) and w["kink"].get("on") else 0)
        return max(1, min(n, 6))
    if name in ("wing2", "wing3") or name == "wing":
        return max(1, min(len(c.get(name, [])) + 1 + len(((d.get(name) or {}).get("panels")) or []), 6))
    if name in ("htail", "vtail"):
        n = len(c.get(name, [])) + 1
        return 1 if n < 3 else min(n, 3)
    fn = A._hook("split") if A.is_v3(d) else None
    n = fn(name, d) if fn is not None else None
    if n:
        return max(1, min(int(n), 8))
    if name == "fuselage":
        return max(1, min(len(c.get("fuselage", [])) + 2, 8))
    if name == "radio":                                     # cuernos, bandejas y guías (radio_build)
        return 2
    return 1


def _plan(d):
    with _scope({"plan": True}):
        comps = A._components(d)
    return [(name, c.get("_key"), _split(name, d), None if c.get("_key") else c) for name, c in comps]


_job_cache: "OrderedDict[str, dict]" = OrderedDict()
_res_cache: "OrderedDict[str, tuple]" = OrderedDict()
_lock = threading.Lock()
_build_lock = threading.Lock()


class _Stalled(Exception):
    """Ningún trabajo ha terminado en STALL_S segundos."""


def _jkey(d, key, K, k):
    return A._ck("job", PIPE_VERSION, key, K, k, d["print"], d.get("type"), SKIN_TOL, FEAT_TOL)


def _run(d, plan, mode="build", mats=None, fmts=("stl",)):
    """Lanza los trabajos que falten y devuelve {(clave, k): resultado}. Reintenta una vez si un proceso murió o se quedó colgado."""
    global _njobs
    for attempt in range(2):
        out, todo = {}, []
        for name, key, K, inline in plan:
            if key is None:
                continue
            for k in range(K):
                jk = _jkey(d, key, K, k)
                if mode == "build":
                    with _lock:
                        if jk in _job_cache:
                            _job_cache.move_to_end(jk)
                            out[(key, k)] = _job_cache[jk]
                            continue
                w = (0 if name == "fuselage" else 1 if name == "wing" else 2, k)
                todo.append((w, name, key, K, k, jk))
        if not todo:
            return out
        todo.sort(key=lambda t: (t[4], t[0]))
        pool = _get_pool()
        try:
            futs = {pool.submit(_work, d, key, K, k, mode, mats, fmts): (key, k, jk) for _, name, key, K, k, jk in todo}
            _njobs += len(futs)
            err, pending = None, set(futs)
            while pending:
                done, pending = wait(pending, timeout=STALL_S, return_when=FIRST_COMPLETED)
                if not done:
                    raise _Stalled
                for f in done:
                    key, k, jk = futs[f]
                    try:
                        r = f.result()
                    except BrokenProcessPool:
                        raise
                    except Exception as e:
                        err = err or e
                        continue
                    out[(key, k)] = r
                    if mode == "build":
                        with _lock:
                            _job_cache[jk] = r
                            while len(_job_cache) > 160:
                                _job_cache.popitem(last=False)
            if err is not None:
                raise err
            return out
        except _Stalled:
            _reset_pool(kill=True)
            if attempt:
                raise RuntimeError("la construcción se quedó colgada dos veces en la misma pieza")
        except BrokenProcessPool:
            _reset_pool()
            if attempt:
                raise RuntimeError("un proceso de construcción se cerró de golpe (¿falta memoria?)")
    return {}


_ID_RE = re.compile(r"^([a-z_]+?[23]?)(?:_(R|L)?|(R|L)_)(\d+)([a-f])?$")


def _rank(cname, rid, pos):
    m = _ID_RE.match(rid)
    if not m:
        return (3, 0, 0, ("",) + tuple(pos))
    g, side, side2, n, part = m.groups()
    side = side or side2
    main = g in (cname, "fus") or (cname == "fuselage" and g == "fus")
    return (1 if side == "L" else 0, 0 if main else 1, int(n), (part or "",) + tuple(pos))


def _collect(d, plan, results, t0):
    pieces, warns, info, extras = [], [], {}, []
    for name, key, K, inline in plan:
        if key is None:                         # parte construida fuera del sistema de trabajos: se prepara aquí mismo
            r = _job_result(d, inline, 0, time.time())
            parts = [r]
        else:
            parts = [results[(key, k)] for k in range(K) if (key, k) in results]
        seen, recs = set(), []
        for kk, r in enumerate(parts):
            for w in r["warns"]:
                if w not in warns:
                    warns.append(w)
            if name not in info and r["info"]:
                info[name] = r["info"]
            extras += r["extras"]
            for i, rec in enumerate(r["pieces"]):
                if rec["id"] in seen:
                    continue
                seen.add(rec["id"])
                recs.append((_rank(name, rec["id"], (kk, i)), rec))
        pieces += [rec for _, rec in sorted(recs, key=lambda t: t[0])]
    return pieces, warns, info, extras


def _body_extras(d):
    """Lo que no se imprime y aporta aircraft_body: hélices, motores, ruedas compradas, tubos, alambres… (mismo formato que _extras)."""
    fn = A._hook("extras") if A.is_v3(d) else None
    if fn is None:
        return []
    res = []
    for e in fn(d, A.make_fus(d), A.surfaces(d)) or []:
        e = dict(e)
        m = e.pop("mesh", None)
        e["mesh_json"] = _mesh_json(m[0], m[1], 2) if m is not None else '{"v":[],"i":[]}'
        e.setdefault("length", 0)
        res.append(_clean(e))
    return res


def build_data(d):
    """Construye (en paralelo, con caché por parte) → (piezas, avisos, info por parte, extras, segundos)."""
    t0 = time.time()
    with _build_lock:
        _recycle()
        plan = _plan(d)
        results = _run(d, plan)
        pieces, warns, info, extras = _collect(d, plan, results, t0)
        extras += _body_extras(d)
        for w in A.v3_warnings(d):
            if w not in warns:
                warns.append(w)
    return pieces, warns, info, extras, time.time() - t0, plan


def build_json(d):
    """Respuesta de POST /api/plane/build (texto JSON), cacheada por hash del diseño."""
    key = A.design_hash(d)
    with _lock:
        if key in _res_cache:
            _res_cache.move_to_end(key)
            return _res_cache[key][0]
    pieces, warns, info, extras, dt, plan = build_data(d)
    names = {r["id"]: r["name"] for r in pieces}
    for r in pieces:                          # trozos partidos a lo largo (wing_R1a, wing_R1b): los vecinos citan «wing_R1»
        if r["id"][-1:] in "abcdef" and r["id"][-2:-1].isdigit():
            names.setdefault(r["id"][:-1], r["name"].rsplit(",", 1)[0])
    if "htail_1" in names:                    # estabilizador en una sola pieza: elevador, soportes y tubos lo citan por sus mitades
        names.setdefault("htail_R1", names["htail_1"])
        names.setdefault("htail_L1", names["htail_1"])
    nfus = sum(1 for r in pieces if r["group"] == "fuselage")
    total, too_big, out = 0.0, 0, []
    for r in pieces:
        h = dict(r["head"])
        h["info"] = dict(h["info"])
        h["info"]["joints"] = [dict({k: v for k, v in j.items() if k != "with_id"}, **{"with": names.get(j["with_id"], j["with_id"])})
                               for j in h["info"]["joints"]]
        h["explode"] = A._final_explode({"explode": r["explode"], "group": r["group"], "surface": r.get("surface")}, d, nfus)
        total += r["mass_g"]
        too_big += 0 if r["fits_bed"] else 1
        out.append(json.dumps(h, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"mesh":' + r["mesh_json"] + ',"features":' + r["feat_json"] + "}")
    if too_big:
        warns.append(f"{too_big} pieza(s) no caben en tu impresora: usa «Cortar automático» o añade cortes.")
    if total > d["mass"]["target_g"]:
        warns.append(f"Las piezas impresas pesan unos {total:.0f} g, más que el peso objetivo del avión ({d['mass']['target_g']:.0f} g): "
                     "usa pared más fina, modo hueco o LW-PLA.")
    stats = A.flight_stats(d)
    stats.update(print_mass_g=round(total, 1), pieces=len(out), pieces_too_big=too_big,
                 spars={k: v["spars"] for k, v in info.items() if isinstance(v, dict) and v.get("spars")},
                 extras={"rods": sum(1 for e in extras if e["kind"] == "rod"), "pins": sum(1 for e in extras if e["kind"] == "pin"),
                         "rod_total_mm": round(sum(e.get("length") or 0 for e in extras if e["kind"] in ("rod", "joiner")), 1)},
                 print_min=sum(r["head"]["info"]["print_min"] for r in pieces))
    ctl = {k: v["controls"] for k, v in info.items() if isinstance(v, dict) and v.get("controls")}
    if ctl:                                   # anexo 3: mandos tal como se construyeron (recortes, servos) por superficie
        stats["controls"] = ctl
    if d.get("radio"):
        from mech3d import radio_build
        stats["radio"] = radio_build.stats(d)
    post = getattr(A, "build_post", None)     # gancho de aircraft.py (p. ej. ala volante: largueros en V + equilibrado con masas reales)
    res = {"warnings": warns, "stats": stats, "time_s": round(dt, 2), "workers": WORKERS,
           "jobs": sum(K for _, key, K, _ in plan if key)}
    if callable(post):
        try:
            post(d, [dict(r["head"], explode=r["explode"]) for r in pieces], res)
        except Exception as e:                # un fallo en datos extra no debe impedir ver las piezas
            import sys
            print(f"[aircraft_build] build_post falló: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    ex = [json.dumps({k: v for k, v in e.items() if k != "mesh_json"}, ensure_ascii=False)[:-1] + ',"mesh":' + e["mesh_json"] + "}" for e in extras]
    txt = ('{"pieces":[' + ",".join(out) + '],"extras":[' + ",".join(ex) + "]," +
           json.dumps(res, ensure_ascii=False, separators=(",", ":"))[1:])
    with _lock:
        _res_cache[key] = (txt,)
        while len(_res_cache) > 6:
            _res_cache.popitem(last=False)
    return txt


def export_zip(d, fmt="stl", raw=None):
    """ZIP con cada pieza en su postura de impresión (la misma print_matrix de /build) + LEEME.txt + diseno.json."""
    fmts = ("stl", "step") if fmt == "both" else ((fmt,) if fmt in ("stl", "step") else ("stl",))
    pieces, warns, info, extras, _, plan = build_data(d)
    mats = {}
    for r in pieces:
        M = np.asarray(r["head"]["print_matrix"], float)
        mats[r["id"]] = M.tolist()
    with _build_lock:
        files = _run(d, plan, "export", mats, fmts)
    allf = {}
    for v in files.values():
        allf.update(v)
    buf = io.BytesIO()
    names = []
    light = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, r in enumerate(pieces, 1):
            base = A._fname(i, r["name"])
            fs = allf.get(r["id"])
            if fs is None:
                raise RuntimeError(f"no se pudo exportar «{r['name']}»")
            for t in fmts:
                z.writestr(f"{base}.{t}", fs[t])
            names.append(f"{base}.{fmts[0]}")
            light.append({"id": r["id"], "name": r["name"], "group": r["group"], "print_size": r["print_size"], "fits_bed": r["fits_bed"],
                          "mass_g": r["mass_g"], "volume": r["volume"], "area": r["area"], "solid_mode": r["solid_mode"],
                          "centroid": r["head"].get("centroid")})
        txt = A.readme(d, light, names, info, raw)
        if sum(p["group"] == "pod" for p in light) > 1:      # cápsula partida: sus trozos sí se pegan
            txt = txt.replace("Cápsula de batería: NO se pega; sujétala", "Cápsula de batería: pega sus trozos entre sí por el labio. Al ala NO se pega; sujétala")
        if d.get("radio"):
            from mech3d import radio_build
            txt += radio_build.readme(d)
        pl = None
        try:                                                 # con qué ajustes se imprime cada pieza (aircraft_3mf): con eso la página hace el proyecto .3mf
            from mech3d import aircraft_3mf
            pl = aircraft_3mf.plan(d, pieces, allf)
            txt = aircraft_3mf.readme(txt, pl) if pl else aircraft_3mf.advice(txt)
        except Exception as e:                               # sin plan, el ZIP de siempre
            import sys
            pl = None
            print(f"[aircraft_build] plan de impresión: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        z.writestr("LEEME.txt", txt)
        z.writestr("diseno.json", json.dumps(d, ensure_ascii=False, indent=1))
        if pl:
            z.writestr(aircraft_3mf.FILE, json.dumps(pl, ensure_ascii=False, separators=(",", ":")))
    return buf.getvalue()
