"""Taller de aviones RC v3 — cuerpos: fuselajes con forma, cabinas, carenados, góndolas, turbina, tren, flotadores y montantes.

Complementa a aircraft.py (alas, colas y juntas) y sólo actúa cuando el diseño trae campos nuevos (`fuselage.kind`, `canopy`, `cowl`,
`engines`, `gear`, `struts`, `booms`...): un diseño v1/v2 no pasa por aquí. Contrato: docs/avion/specs/plane_spec_v3.md §1.4–§1.6 y §8;
fórmulas y nombres exactos (los mismos que usa la vista previa del navegador): docs/avion/specs/interfaz_v3.md, sección S2.

Las tablas de formas viven en app/static/plane/data/fuselages.json (una sola fuente para la página y el servidor).
Coordenadas en mm: X hacia la cola, +Y = ala derecha, Z arriba. Todas las piezas salen en su posición de ensamble.
"""
import copy, json, math, os, re, time

import numpy as np
from build123d import Axis, Compound, Edge, Face, Plane, Pos, Shell, Solid, Wire

from OCP.Geom import Geom_BSplineCurve, Geom_BSplineSurface
from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.ShapeFix import ShapeFix_Solid
from OCP.TopoDS import TopoDS
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRep import BRep_Tool
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepTools import BRepTools
from OCP.Poly import Poly_Triangle
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.TopLoc import TopLoc_Location
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.Bnd import Bnd_Box
from OCP.TopAbs import TopAbs_ShapeEnum, TopAbs_State
from OCP.collections import Array1_double, Array1_gp_Pnt, Array1_int, Array2_gp_Pnt, List_TopoDS_Shape
from OCP.gp import gp_Pnt, gp_Pnt2d

from mech3d import aircraft as A, aircraft_amphi as amphi, aircraft_twin as tw

DATA = os.path.join(A.ROOT, "app", "static", "plane", "data")
BIG = 5000.0
STEP_DX = 0.5                       # largo (mm) con que se dibuja un escalón del casco
QMIN = 0.08                         # punta del morro cerrado: disco plano del 8 %
LAYOUTS = ("nose", "none", "twin", "quad", "pusher", "pylon", "edf", "edf_pods")
GEARS = ("none", "tricycle", "taildragger", "skid", "floats", "hull")
CANOPIES = ("bubble", "razorback", "cabin", "open", "glider", "airliner")
COWLS = ("none", "round", "radial", "scoop")
STRUTS = ("I", "N", "V", "X", "wing")
SCHEMES = ("solid", "stripe", "scallops", "bands", "sunburst", "checker", "camo_simple")


# ----------------------------------------------------------------------------------------------------------- tablas
_tables: dict = {}


def table(name="fuselages"):
    """JSON de app/static/plane/data (se relee si cambió en disco)."""
    path = os.path.join(DATA, name + ".json")
    mt = os.path.getmtime(path)
    c = _tables.get(name)
    if c is None or c[0] != mt:
        with open(path, encoding="utf-8") as f:
            c = (mt, json.load(f))
        _tables[name] = c
    return c[1]


def kinds():
    return table()["kinds"]


# ----------------------------------------------------------------------------------------------------------- PCHIP
def _pchip_slopes(x, y):
    n = len(x)
    h, dl = np.diff(x), np.diff(y) / np.diff(x)
    if n == 2:
        return np.array([dl[0], dl[0]])
    m = np.zeros(n)
    for k in range(1, n - 1):
        a, b = dl[k - 1], dl[k]
        if a * b > 0:
            w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / a + w2 / b)

    def edge(h0, h1, d0, d1):
        v = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if v * d0 <= 0:
            return 0.0
        if d0 * d1 <= 0 and abs(v) > 3 * abs(d0):
            return 3 * d0
        return v
    m[0], m[-1] = edge(h[0], h[1], dl[0], dl[1]), edge(h[-1], h[-2], dl[-1], dl[-2])
    return m


class Pchip:
    """Cúbica monótona de Fritsch-Carlson (igual que scipy.PchipInterpolator) para varias columnas a la vez."""

    def __init__(self, x, Y):
        self.x, self.Y = np.asarray(x, float), np.asarray(Y, float)
        self.M = np.column_stack([_pchip_slopes(self.x, self.Y[:, j]) for j in range(self.Y.shape[1])])

    def __call__(self, q):
        q = np.clip(np.atleast_1d(np.asarray(q, float)), self.x[0], self.x[-1])
        k = np.clip(np.searchsorted(self.x, q, side="right") - 1, 0, len(self.x) - 2)
        h = self.x[k + 1] - self.x[k]
        t = ((q - self.x[k]) / h)[:, None]
        h = h[:, None]
        return ((1 + 2 * t) * (1 - t) ** 2 * self.Y[k] + t * (1 - t) ** 2 * h * self.M[k]
                + t * t * (3 - 2 * t) * self.Y[k + 1] + t * t * (t - 1) * h * self.M[k + 1])


# ----------------------------------------------------------------------------------------------------------- normalizar
_f, _b = A._f, A._b
NEW_KEYS = ("engines", "gear", "struts", "canopy", "cowl", "booms", "boom", "paint")
FUS_KEYS = ("kind", "sections", "canopy", "cowl", "boom", "booms")


def is_v3(d):
    """¿El diseño trae algo de los cuerpos v3? (si no, todo sigue por el camino v1/v2)."""
    f = d.get("fuselage") if isinstance(d.get("fuselage"), dict) else {}
    if any(isinstance(d.get(k), dict) for k in NEW_KEYS if k != "paint") or tw.y_of(d):
        return True
    return any(f.get(k) is not None for k in FUS_KEYS if k != "kind") or (f.get("kind") or "classic") != "classic"


def owns_fuselage(d):
    """¿Las piezas del fuselaje las hace este módulo? (fuselage_pieces). Falso → aircraft._fuselage_pieces de siempre."""
    return bool(d["fuselage"].get("on")) and bool((d.get("fuselage") or {}).get("v3"))


def _sections(lst):
    out = []
    for s in (lst if isinstance(lst, list) else [])[:24]:
        if not isinstance(s, dict):
            continue
        o = {"x": round(_f(s.get("x"), 0, 0, 1), 5), "w": _f(s.get("w"), 1, 0.03, 1.5), "top": _f(s.get("top"), 0.5, 0.0, 1.2),
             "bot": _f(s.get("bot"), 0.5, 0.0, 1.2), "nt": _f(s.get("nt"), 2, 1.1, 12), "nb": _f(s.get("nb"), 2, 1.1, 12)}
        if s.get("zc"):
            o["zc"] = _f(s.get("zc"), 0, -1, 1)
        if o["top"] + o["bot"] < 0.04:
            o["top"] += 0.04
        out.append(o)
    out.sort(key=lambda s: s["x"])                              # estable: en un escalón se respeta el orden dado
    clean = []
    for s in out:
        same = [c for c in clean if abs(c["x"] - s["x"]) < 1e-6]
        if len(same) >= 2 or (same and s["x"] in (0.0, 1.0)):
            continue
        if clean and 1e-6 < s["x"] - clean[-1]["x"] < 0.004:
            continue
        clean.append(s)
    if len(clean) < 2:
        return None
    clean[0]["x"], clean[-1]["x"] = 0.0, 1.0
    return clean


def _color(v, d):
    return v if isinstance(v, str) and re.match(r"^#[0-9a-fA-F]{6}$", v) else d


def normalize(D, o):
    """Rellena y valida los campos de cuerpo. D = entrada mezclada con los valores por defecto; o = salida parcial.
    No añade nada si el diseño es v1/v2 (para que dé lo mismo que antes)."""
    fi = D.get("fuselage") if isinstance(D.get("fuselage"), dict) else {}
    if isinstance(D.get("paint"), dict):
        p = D["paint"]
        o["paint"] = {"scheme": p.get("scheme") if p.get("scheme") in SCHEMES else "solid", "c1": _color(p.get("c1"), "#e8eaee"),
                      "c2": _color(p.get("c2"), "#d8433b"), "c3": _color(p.get("c3"), "#22314f")}
    if not is_v3(D):
        if fi.get("kind") == "classic":
            o["fuselage"]["kind"] = "classic"
        return o
    T = kinds()
    k = fi.get("kind") if fi.get("kind") in T else "classic"
    row = T[k]
    f = o["fuselage"]
    f["kind"], f["v3"] = k, True
    L, W, H = f["length"], f["width"], f["height"]
    secs = _sections(fi.get("sections"))
    if secs:
        f["sections"] = secs
    ty = tw.y_of(D)                                             # dos cuerpos: una deriva en cada uno
    if ty:
        f["twin"] = {"on": True, "y": ty}
        o["tail"].update(fin_y=ty, cant=0.0, ventral=0.0)

    def sub(name):                                              # dentro de fuselage; también se acepta en la raíz del diseño
        v = fi.get(name)
        if not isinstance(v, dict):
            v = D.get(name) if isinstance(D.get(name), dict) else {}
        return v
    # --- motores
    e = D.get("engines") if isinstance(D.get("engines"), dict) else {}
    lay = e.get("layout") if e.get("layout") in LAYOUTS else (row.get("engine", "nose") if fi.get("kind") in T and not e else "nose")
    prop0 = 229 if o["wing"]["span"] >= 850 else 178
    ys = [_f(v, 0.3, 0.08, 0.92) for v in e.get("y")[:2]] if isinstance(e.get("y"), list) and e.get("y") else []
    if lay == "quad":
        ys = sorted(ys)
        if len(ys) < 2 or ys[1] - ys[0] < 0.12:
            ys = [0.27, 0.56]
    elif lay in ("twin", "edf_pods"):
        ys = ys[:1] or [0.3]
    small = lay in ("quad", "edf_pods")
    eng = {"layout": lay, "y": ys, "prop_d": _f(e.get("prop_d", prop0), prop0, 40, 700), "edf_d": _f(e.get("edf_d", 64), 64, 27, 130),
           "motor_d": _f(e.get("motor_d", 28), 28, 10, 80), "motor_len": _f(e.get("motor_len", 26), 26, 8, 90),
           "pattern": e.get("pattern") if re.match(r"^\d{1,2}(\.\d)?x\d{1,2}(\.\d)?$", str(e.get("pattern", ""))) else f["firewall"]["pattern"]}
    eng["nac_d"] = _f(e.get("nac_d", 34 if small else 38), 38, max(18, _mount(eng["pattern"])), 160)
    eng["nac_len"] = _f(e.get("nac_len", 120), 120, 40, 500)
    if lay == "edf_pods":
        eng["mount"] = e.get("mount") if e.get("mount") in ("wing", "tail") else "wing"
    if lay == "pylon":
        eng["on"] = e.get("on") if e.get("on") in ("fuselage", "wing") else "fuselage"
        eng["x"] = None if e.get("x") is None else _f(e.get("x"), 0, 0, L)
        eng["h"] = None if e.get("h") is None else _f(e.get("h"), 60, 15, 400)
        eng["push"] = _b(e.get("push", False), False)
        if _b(e.get("fair", bool(row.get("pylon_fair"))), False):       # pilón carenado (aircraft_amphi)
            eng["fair"] = True
    if lay == "edf":
        eng["x"] = None if e.get("x") is None else _f(e.get("x"), 0.6 * L, 0.2 * L, 0.92 * L)
        eng["edf_len"] = _f(e.get("edf_len", round(0.85 * eng["edf_d"], 1)), 55, 15, 150)
        eng["intake"] = _f(e.get("intake", 1.0), 1.0, 0.3, 2.0)
    o["engines"] = eng
    f["firewall"]["on"] = f["firewall"]["on"] and lay in ("nose", "pusher")
    # --- tubos de cola
    span = o["wing"]["span"]
    if k == "pod_boom":
        b, bt = sub("boom"), row["boom"]
        dflt = o["htail"]["x"] + o["htail"]["root_chord"] if o["htail"]["on"] else bt["x1"] * span
        f["boom"] = {"d": _f(b.get("d", bt["d"]), bt["d"], 4, 30), "x1": _f(b.get("x1", dflt), dflt, L + 30, 6000)}
        if f["boom"]["x1"] < L + 30:
            f["boom"]["x1"] = L + 30
    bb = sub("booms")
    if (k == "twin_boom" or _b(bb.get("on", False), False)) and not ty:
        bt = T["twin_boom"]["booms"]
        y0 = o["htail"]["span"] / 2 if o["htail"]["on"] else bt["y"] * span
        tl = o.get("tail") or {}
        if tl.get("type") in ("inv_v", "v") and o["htail"]["on"]:   # las puntas de la V quedan más juntas
            y0 *= math.cos(math.radians(_f(tl.get("vangle"), 38, 0, 80)))
        elif tl.get("type") in ("twin", "none") and _f(tl.get("fin_y"), 0, 0, 5000) > 20:
            y0 = float(tl["fin_y"])
        x1 = max(o["vtail"]["x"] + o["vtail"]["root_chord"] if o["vtail"]["on"] else 0,
                 o["htail"]["x"] + o["htail"]["root_chord"] if o["htail"]["on"] else 0) or bt["x1"] * span
        x0 = o["wing"]["x"] + 0.08 * o["wing"]["root_chord"]
        on = _b(bb.get("on", True), True)
        bo = {"on": on, "y": _f(bb.get("y"), y0, 20, span / 2 - 10), "d": _f(bb.get("d", bt["d"]), bt["d"], 4, 30),
              "x0": _f(bb.get("x0"), x0, -500, 6000), "x1": _f(bb.get("x1"), x1, 0, 7000), "z": None if bb.get("z") is None else _f(bb.get("z"), 0, -500, 500)}
        bo["x1"] = max(bo["x1"], bo["x0"] + 60)
        f["booms"] = bo
    # --- cabina, carenado y tapa
    c, ct = sub("canopy"), row["canopy"]
    ck = c.get("kind") if c.get("kind") in CANOPIES else ct["kind"]
    con = _b(c.get("on", ct["on"] if fi.get("kind") in T else False), False)
    if ck in ("cabin", "airliner") and "windows" not in row:
        con = False                                            # las ventanas grabadas están dibujadas para su propio fuselaje
    x0 = _f(c.get("x0"), ct["x0"] * L, 0, 0.92 * L)
    f["canopy"] = {"on": con and k != "profile", "kind": ck, "x0": round(x0, 2), "len": round(_f(c.get("len"), ct["len"] * L, 25, 0.97 * L - x0), 2),
                   "w": round(_f(c.get("w"), ct["w"] * W, 12, 1.0 * W), 2), "h": round(_f(c.get("h"), ct["h"] * H, 0, 1.5 * H), 2),
                   "hatch": _b(c.get("hatch", ct["hatch"]), False) and ck in ("bubble", "razorback", "glider")}
    g, gt = sub("cowl"), row["cowl"]
    gk = g.get("kind") if g.get("kind") in COWLS else (gt["kind"] if fi.get("kind") in T else "none")
    f["cowl"] = {"kind": gk if lay == "nose" and k != "profile" and f["firewall"]["on"] else "none",
                 "len": round(_f(g.get("len"), max(gt["len"] * W, eng["motor_len"] + 6), 12, 250), 2)}
    hi = fi.get("hatch") if isinstance(fi.get("hatch"), dict) else {}
    f["hatch"]["side"] = "bottom" if (hi.get("side") or row["hatch"]["side"]) == "bottom" else "top"
    if f["canopy"]["on"] and f["canopy"]["hatch"] or k == "profile":
        f["hatch"]["on"] = False                               # la cabina ES la tapa de batería
    if row.get("sponsons"):                                     # aletas flotantes del casco (aircraft_amphi)
        f["sponsons"] = {"on": _b(sub("sponsons").get("on", True), True)}
    # --- tren
    r = D.get("gear") if isinstance(D.get("gear"), dict) else {}
    gr = r.get("kind") if r.get("kind") in GEARS else "none"
    if ty:                                                      # dos cuerpos: una rueda en el centro de cada uno, patines o nada
        gr = {"tricycle": "taildragger", "floats": "none", "hull": "none"}.get(gr, gr)
    wd = 55 if span >= 900 else 45
    o["gear"] = {"kind": gr, "wheel_d": _f(r.get("wheel_d", wd), wd, 20, 160), "track": _f(r.get("track", 0.2), 0.2, 0.08, 0.6),
                 "wire_d": _f(r.get("wire_d", 3), 3, 1.5, 6), "spats": _b(r.get("spats", False), False) and not ty,
                 "main_x": None if r.get("main_x") is None else _f(r.get("main_x"), 0, 0, 6000),
                 "nose_x": None if r.get("nose_x") is None else _f(r.get("nose_x"), 0, 0, 6000),
                 "h": None if r.get("h") is None else _f(r.get("h"), 60, 10, 600)}
    how = (D.get("build") if isinstance(D.get("build"), dict) else {}).get("method")
    if r.get("leg") in LEGS and gr in ("tricycle", "taildragger") and how not in ("foamboard", "balsa"):      # ausente = el alambre de siempre (y en foamboard y balsa, siempre)
        o["gear"]["leg"] = r["leg"]
    if isinstance(D.get("print"), dict) and D["print"].get("mesh") == "fine":
        o["print"]["mesh"] = "fine"                            # superficie extra lisa (aircraft_build._keep_fine)
    # --- montantes
    s = D.get("struts") if isinstance(D.get("struts"), dict) else None
    if s is not None:
        sy = [_f(v, 0.62, 0.12, 0.95) for v in s["y"][:3]] if isinstance(s.get("y"), list) and s.get("y") else [0.62]
        o["struts"] = {"on": _b(s.get("on", True), True) and not ty, "kind": s.get("kind") if s.get("kind") in STRUTS else "N", "y": sorted(sy),
                       "chord": _f(s.get("chord", 14), 14, 6, 60), "t": _f(s.get("t", 4), 4, 2, 12), "cabane": _b(s.get("cabane", True), True)}
    return o


def _mount(pattern):
    """Tamaño mínimo (mm) de la cara donde se atornilla el motor: cruz de la bancada + tornillo + borde."""
    a, b = (float(v) for v in str(pattern).split("x"))
    return max(a, b) + 9.0


# ----------------------------------------------------------------------------------------------------------- superficies B-spline propias
def _knots(u):
    """Grado y nudos (cúbica «not-a-knot») para interpolar en los parámetros u."""
    n = len(u)
    deg = min(3, n - 1)
    if deg < 3:
        return deg, np.r_[[u[0]] * (deg + 1), [u[-1]] * (deg + 1)]
    return 3, np.r_[[u[0]] * 4, u[2:-2], [u[-1]] * 4]


def _basis(u, deg, U):
    n = len(U) - deg - 1
    B = np.zeros((len(u), n))
    for r, x in enumerate(u):
        k = min(max(int(np.searchsorted(U, x, side="right")) - 1, deg), n - 1)
        N = np.zeros(deg + 1)
        N[0] = 1.0
        for j in range(1, deg + 1):
            sv = 0.0
            for i in range(j):
                a, b = U[k + i + 1], U[k + 1 - j + i]
                t = N[i] / (a - b) if a > b else 0.0
                N[i], sv = sv + (a - x) * t, (x - b) * t
            N[j] = sv
        B[r, k - deg:k + 1] = N
    return B


def _interp(u, Q):
    """Polos de la curva cúbica que pasa por Q (n, …) en los parámetros u → (grado, nudos, polos)."""
    deg, U = _knots(u)
    B = _basis(u, deg, U)
    return deg, U, np.linalg.solve(B, np.asarray(Q, float).reshape(len(u), -1)).reshape(np.shape(Q))


def _arrs(U):
    k, m = np.unique(U, return_counts=True)
    K, M = Array1_double(1, len(k)), Array1_int(1, len(k))
    for i, (a, b) in enumerate(zip(k, m)):
        K.SetValue(i + 1, float(a))
        M.SetValue(i + 1, int(b))
    return K, M


def _bs_face(du, U, dv, V, P):
    """Cara B-spline con polos P (nu, nv, 3)."""
    A2 = Array2_gp_Pnt(1, P.shape[0], 1, P.shape[1])
    for i in range(P.shape[0]):
        for j in range(P.shape[1]):
            A2.SetValue(i + 1, j + 1, gp_Pnt(*map(float, P[i, j])))
    (ku, mu), (kv, mv) = _arrs(U), _arrs(V)
    return Face(BRepBuilderAPI_MakeFace(Geom_BSplineSurface(A2, ku, kv, mu, mv, du, dv), 1e-6).Face())


def _bs_edge(dv, V, P):
    A1 = Array1_gp_Pnt(1, len(P))
    for i, q in enumerate(P):
        A1.SetValue(i + 1, gp_Pnt(*map(float, q)))
    k, m = _arrs(V)
    return Edge(BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(A1, k, m, dv)).Edge())


def skin_faces(X, G, ruled=False):
    """Caras de una piel que pasa por las curvas de sección G[i][q] (m, 3) en las estaciones X[i]. ruled: recta entre estaciones."""
    G = np.asarray(G, float)                                    # (ns, nq, m, 3)
    ns, nq, m = G.shape[:3]
    v = np.linspace(0, 1, m)
    out = []
    for q in range(nq):
        dv, V, C = _interp(v, np.moveaxis(G[:, q], 1, 0))       # polos por sección: (m, ns, 3)
        C = np.moveaxis(C, 0, 1)                                # (ns, m, 3)
        if ruled or ns < 3:
            for i in range(ns - 1):
                out.append(_bs_face(1, np.array([0, 0, 1.0, 1.0]), dv, V, C[i:i + 2]))
        else:
            x = (np.asarray(X, float) - X[0]) / (X[-1] - X[0])
            du, U, P = _interp(x, C)
            out.append(_bs_face(du, U, dv, V, P))
    return out


def section_wire(g):
    """Alambre cerrado con las mismas curvas que usan las caras de skin_faces."""
    g = np.asarray(g, float)
    v = np.linspace(0, 1, g.shape[1])
    es = []
    for q in g:
        if q.shape[0] == 2:
            es.append(Edge.make_line(tuple(q[0]), tuple(q[1])))
        else:
            es.append(_bs_edge(*_interp(v, q)))
    return Wire(es)


def sew(faces, tol=2e-3):
    sw = BRepBuilderAPI_Sewing(tol)
    for f in faces:
        sw.Add(f.wrapped)
    sw.Perform()
    q = sw.SewedShape()
    shells = [Shell(TopoDS.Shell(q))] if q.ShapeType() == TopAbs_ShapeEnum.TopAbs_SHELL else Compound(q).shells()
    mk = BRepBuilderAPI_MakeSolid()
    for h in shells:
        mk.Add(TopoDS.Shell(h.wrapped))
    fx = ShapeFix_Solid(mk.Solid())
    fx.Perform()
    r = Solid(fx.Solid()) if fx.Solid().ShapeType() == TopAbs_ShapeEnum.TopAbs_SOLID else Compound(fx.Solid()).solids()[0]
    return r if r.volume > 0 else Solid(TopoDS.Solid(r.wrapped.Reversed()))


# ----------------------------------------------------------------------------------------------------------- perfil del fuselaje
class BodyFus:
    """Fuselaje por secciones con la MISMA interfaz que aircraft.Fus (ab, zc, sec, ring_point, stations, loft, side_band, Ln, W, H)
    y además top(X), bot(X) y prof(X). `off` > 0 = hacia dentro, midiendo también a lo largo (la pared no adelgaza en el morro)."""

    K = 64
    v3 = True

    def __init__(self, d):
        self.d = d
        f = d["fuselage"]
        self.f, self.kind = f, f.get("kind", "classic")
        self.ty = tw.y(d)                                       # dos cuerpos: Y del centro de cada uno (todo lo demás, en el marco de uno solo)
        self.Ln, self.W, self.H, self.nose = f["length"], f["width"], f["height"], f["nose"]
        self.row = kinds()[self.kind]
        self.eng = d.get("engines") or {"layout": "nose"}
        self.lay = self.eng["layout"]
        self.mouth = bool(self.row.get("nose_intake")) and self.lay == "edf"      # reactor con la boca en el morro
        self.closed_nose = (self.lay != "nose" or not f["firewall"]["on"]) and not self.mouth
        self.rear_fw = self.lay == "pusher"
        self.wall = f["wall"]
        self._v1 = A.Fus(f, d["wing"]) if self.kind == "classic" and not f.get("sections") else None
        self._cl = dict(self.row["nose"])
        self._tl = dict(self.row["tail"]) if self.row.get("tail") and not self.rear_fw else None
        self.segs = []
        if self._v1 is None:
            self._segments()
        else:
            self.kinks = [self._v1.xte]                         # la fórmula v1 tiene una arista donde empieza a afinarse la cola
        self._xs = None
        self.n = 2.0

    # ---- secciones con los ajustes de los extremos
    def sections(self):
        S = [dict(s) for s in (self.f.get("sections") or self.row["sections"])]
        for s in S:
            s.setdefault("zc", 0.0)

        def least(s, w, h, z=None, n=None):
            """La sección mide al menos w × h mm (centrada en su propio medio, o en z)."""
            s["w"] = max(s["w"], w / self.W)
            mid = s["zc"] + (s["top"] - s["bot"]) / 2 if z is None else z
            if (s["top"] + s["bot"]) * self.H < h:
                s["top"] = s["bot"] = h / 2 / self.H
                s["zc"] = mid
            if n:
                s["nt"], s["nb"] = max(s["nt"], n) if n > 2 else n, max(s["nb"], n) if n > 2 else n
        m = _mount(self.eng.get("pattern", "16x19"))
        if not self.closed_nose and not self.mouth and self.kind != "profile":
            least(S[0], m, m)
        if self.rear_fw:
            least(S[-1], m, m)
        if self.lay == "edf":
            t = self.eng["edf_d"] + 2 * EDF_WALL + 2 * self.wall + 2.0
            least(S[-1], t, t, n=2)
        if self.kind == "pod_boom":
            s, r = S[-1], self.f["boom"]["d"] / 2 + 3.4
            mid = s["zc"] + (s["top"] - s["bot"]) / 2
            s.update(w=2 * r / self.W, top=r / self.H, bot=r / self.H, zc=mid, nt=2, nb=2)
        return S

    def _segments(self):
        S, cur = self.sections(), []
        L = self.Ln
        for i, s in enumerate(S):
            row = [s["w"] * self.W / 2, s["zc"] * self.H, s["top"] * self.H, s["bot"] * self.H, s["nt"], s["nb"]]
            if cur and s["x"] * L <= cur[-1][0] + 1e-6:         # escalón: empieza otro tramo STEP_DX mm más atrás
                self.segs.append(cur)
                cur = [(s["x"] * L + STEP_DX, row)]
            else:
                cur.append((s["x"] * L, row))
        self.segs.append(cur)
        self.steps = [seg[0][0] - STEP_DX for seg in self.segs[1:]]
        self.segs = [(seg[0][0], seg[-1][0], Pchip([p[0] for p in seg], [p[1] for p in seg]) if len(seg) > 1 else (lambda q, r=seg[0][1]: np.tile(r, (len(np.atleast_1d(q)), 1))))
                     for seg in self.segs]

    def _raw(self, X):
        X = np.clip(np.atleast_1d(np.asarray(X, float)), 0, self.Ln)
        if self._v1 is not None:
            v, n = self._v1, self._v1.n
            out = np.empty((len(X), 6))
            for i, x in enumerate(X):
                a, b = v.ab(x)
                out[i] = (a, self.H / 2 - b, b, b, n, n)
            return out
        out = np.empty((len(X), 6))
        done = np.zeros(len(X), bool)
        prev_end = None
        for x0, x1, fn in self.segs:
            m = (X >= x0) & (X <= x1) & ~done
            if m.any():
                out[m] = fn(X[m])
                done |= m
            if prev_end is not None:                            # rampa de STEP_DX mm del escalón
                m = (X > prev_end[0]) & (X < x0) & ~done
                if m.any():
                    A0, B0 = prev_end[1], fn(np.array([x0]))[0]
                    t = ((X[m] - prev_end[0]) / (x0 - prev_end[0]))[:, None]
                    out[m] = A0 + (B0 - A0) * t
                    done |= m
            prev_end = (x1, fn(np.array([x1]))[0])
        return out

    def prof(self, X):
        """Array (n, 6): semiancho a, altura zm de la línea más ancha, alto encima ht, alto debajo hb, exponentes nt y nb."""
        X = np.clip(np.atleast_1d(np.asarray(X, float)), 0, self.Ln)
        P = self._raw(X)

        def close(P, u, c):
            q = np.maximum(QMIN, np.maximum(0.0, 1 - (1 - np.clip(u, 0, 1)) ** 2) ** c["e"])
            zn = c["z"] * self.H
            P = P.copy()
            P[:, 0] *= q
            P[:, 1] = zn + (P[:, 1] - zn) * q
            P[:, 2] *= q
            P[:, 3] *= q
            return P
        if self.closed_nose:
            P = close(P, X / (self._cl["close"] * self.Ln), self._cl)
        if self._tl:
            P = close(P, (self.Ln - X) / (self._tl["close"] * self.Ln), self._tl)
        return P

    def eroded(self, X, off):
        """prof(X) con el contorno metido `off` mm (negativo = hacia fuera), medido también a lo largo de X."""
        X = np.atleast_1d(np.asarray(X, float))
        P = self.prof(X)
        if off == 0:
            return P
        r = abs(off)
        dx = np.linspace(-r, r, 9)
        h = np.sqrt(np.maximum(0, r * r - dx * dx))
        Q = self.prof((X[:, None] + dx[None]).ravel()).reshape(len(X), 9, 6)
        ok = ((X[:, None] + dx[None]) >= -1e-9) & ((X[:, None] + dx[None]) <= self.Ln + 1e-9)
        kt = 2.0 ** np.maximum(0, 1 / P[:, 4] - 0.5)            # fondo en V (n < 2): se mete algo más para que la pared mida lo pedido
        kb = 2.0 ** np.maximum(0, 1 / P[:, 5] - 0.5)
        ka = np.maximum(kt, kb)
        zt, zb = Q[:, :, 1] + Q[:, :, 2], Q[:, :, 1] - Q[:, :, 3]
        big = 1e9
        if off > 0:
            a = np.where(ok, Q[:, :, 0] - h * ka[:, None], big).min(1)
            t = np.where(ok, zt - h * kt[:, None], big).min(1)
            b = np.where(ok, zb + h * kb[:, None], -big).max(1)
        else:
            a = np.where(ok, Q[:, :, 0] + h * ka[:, None], -big).max(1)
            t = np.where(ok, zt + h * kt[:, None], -big).max(1)
            b = np.where(ok, zb - h * kb[:, None], big).min(1)
        O = P.copy()
        mid = 0.5 * (t + b)
        t, b = np.maximum(t, mid + 0.3), np.minimum(b, mid - 0.3)
        zm = np.clip(P[:, 1], b + 0.15, t - 0.15)
        O[:, 0], O[:, 1], O[:, 2], O[:, 3] = np.maximum(a, 0.3), zm, t - zm, zm - b
        return O

    # ---- interfaz de aircraft.Fus
    def ab(self, X):
        p = self.prof(X)[0]
        return float(p[0]), float((p[2] + p[3]) / 2)

    def zc(self, X):
        p = self.prof(X)[0]
        return float(p[1] + (p[2] - p[3]) / 2)

    def top(self, X):
        p = self.prof(X)[0]
        return float(p[1] + p[2])

    def bot(self, X):
        p = self.prof(X)[0]
        return float(p[1] - p[3])

    @staticmethod
    def _pts(p, c, s):
        a, zm, ht, hb, nt, nb = p
        up = s >= 0
        n, h = np.where(up, nt, nb), np.where(up, ht, hb)
        return a * np.sign(c) * np.abs(c) ** (2 / n), zm + h * np.sign(s) * np.abs(s) ** (2 / n)

    def sec(self, X, off=0.0):
        p = self.eroded(X, off)[0]
        ph = 2 * np.pi * (np.arange(self.K) + 0.5) / self.K     # medio paso: ningún vértice en y = 0 (ver aircraft.Fus.sec)
        y, z = self._pts(p, np.cos(ph), np.sin(ph))
        return np.c_[np.full(self.K, float(X)), y, z]

    def ring_point(self, X, off, ang):
        p = self.eroded(X, off)[0]
        y, z = self._pts(p, np.array([math.cos(ang)]), np.array([math.sin(ang)]))
        return (float(X), float(y[0]), float(z[0]))

    def half_w(self, X, z, off=0.0):
        """Semiancho del cuerpo a la altura z en la estación X (0 si z queda fuera)."""
        a, zm, ht, hb, nt, nb = self.eroded(X, off)[0]
        h, n = (ht, nt) if z >= zm else (hb, nb)
        u = abs(z - zm) / max(h, 1e-6)
        return float(a * (1 - u ** n) ** (1 / n)) if u < 1 else 0.0

    def z_at(self, X, y, up=True, off=0.0):
        """Altura de la piel en (X, y), por arriba o por abajo; si y queda fuera del cuerpo, la de la línea más ancha."""
        a, zm, ht, hb, nt, nb = self.eroded(X, off)[0]
        h, n = (ht, nt) if up else (-hb, nb)
        u = min(abs(y) / max(a, 1e-6), 1.0)
        return float(zm + h * (1 - u ** n) ** (1 / n))

    def breaks(self):
        """Estaciones globales donde hay que poner sección para que el loft recto siga la curva (error < 0,12 mm)."""
        if self._xs is None:
            g = np.unique(np.r_[np.linspace(0, self.Ln, 700), np.geomspace(0.3, self.Ln, 160), self.Ln - np.geomspace(0.3, self.Ln, 160)])
            g = np.unique(np.clip(np.r_[g, [x + e for x in getattr(self, "steps", []) for e in (0, STEP_DX)]], 0, self.Ln))
            P = self.prof(g)
            F = np.column_stack([P[:, 0], P[:, 1] + P[:, 2], P[:, 1] - P[:, 3], P[:, 0] * 2 ** (-1 / P[:, 4]), P[:, 0] * 2 ** (-1 / P[:, 5])])
            keep = {0, len(g) - 1}
            stack = [(0, len(g) - 1)]
            while stack:
                i, j = stack.pop()
                if j - i < 2:
                    continue
                t = ((g[i + 1:j] - g[i]) / (g[j] - g[i]))[:, None]
                e = np.abs(F[i + 1:j] - (F[i] + (F[j] - F[i]) * t)).max(1)
                k = int(np.argmax(e))
                if e[k] > 0.12:
                    k += i + 1
                    keep.add(k)
                    stack += [(i, k), (k, j)]
            xs = [float(g[k]) for k in sorted(keep)]
            out = [xs[0]]
            for x in xs[1:]:
                if x - out[-1] > 0.45 or x == xs[-1]:
                    out.append(x)
            self._xs = out
        return self._xs

    def stations(self, X0, X1, extra=()):
        mid = sorted(set(round(x, 4) for x in list(self.breaks()) + list(extra) if X0 + 0.3 < x < X1 - 0.3))
        out = [X0]
        for x in mid:
            if x - out[-1] > 0.25:
                out.append(x)
        return out + [X1]

    # ---- sólidos: secciones de 8 curvas (una cada 45°) → pocas caras lisas, booleanas ~20× más rápidas que con polígonos
    def oct(self, X, p, m=7):
        """Curvas de la sección: (8, m, 3), una cada 45° con los puntos repartidos por igual a lo largo del arco."""
        ph = np.pi / 4 * (np.arange(8)[:, None] + np.linspace(0, 1, 49)[None])
        y, z = self._pts(p, np.cos(ph), np.sin(ph))
        ln = np.concatenate([np.zeros((8, 1)), np.cumsum(np.hypot(np.diff(y, axis=1), np.diff(z, axis=1)), 1)], 1)
        out = np.empty((8, m, 3))
        out[:, :, 0] = X
        for q in range(8):
            f = np.interp(np.linspace(0, ln[q, -1], m), ln[q], ph[q])
            f[0], f[-1] = ph[q, 0], ph[q, -1]
            c, s = np.cos(f), np.sin(f)
            c[np.abs(c) < 1e-12], s[np.abs(s) < 1e-12] = 0.0, 0.0
            out[q, :, 1], out[q, :, 2] = self._pts(p, c, s)
        for q in range(8):
            out[q, -1] = out[(q + 1) % 8, 0]
        return out

    def smooth_stations(self, X0, X1):
        """Estaciones para un loft liso: las de `breaks` sin saltos bruscos de separación."""
        L = X1 - X0
        xs = [x for x in self.breaks() if X0 + 0.6 < x < X1 - 0.6]
        out = [X0] + xs + [X1]
        for _ in range(8):
            new, ch = [out[0]], False
            gaps = np.diff(out)
            for i, g in enumerate(gaps):
                lim = min([45.0] + [2.4 * gaps[j] for j in (i - 1, i + 1) if 0 <= j < len(gaps)])
                if g > lim and g > 1.2:
                    k = 2 if g < 2.2 * lim else 3
                    new += [out[i] + g * j / k for j in range(1, k)]
                    ch = True
                new.append(out[i + 1])
            out = new
            if not ch or len(out) > 60:
                break
        return out

    def solid_p(self, rows, ruled=False):
        """Sólido entre secciones [(X, p)] (p = fila de prof)."""
        ref = sum((rows[i + 1][0] - rows[i][0]) * (self._area(rows[i][1]) + self._area(rows[i + 1][1])) / 2 for i in range(len(rows) - 1))
        G = [self.oct(X, p) for X, p in rows]
        caps = [Face(section_wire(G[0])), Face(section_wire(G[-1]))]
        for r in ([True] if ruled else [False, True]):
            try:
                sol = sew(skin_faces([X for X, _ in rows], G, r) + caps)
                if sol.is_valid and abs(sol.volume - ref) < 0.03 * ref + 5:
                    return sol
            except Exception:
                pass
        ph = 2 * np.pi * (np.arange(self.K) + 0.5) / self.K
        return A._loft([np.c_[np.full(self.K, float(X)), np.column_stack(self._pts(p, np.cos(ph), np.sin(ph)))] for X, p in rows])

    @staticmethod
    def _area(p):
        g = lambda n: math.gamma(1 + 1 / n) ** 2 / math.gamma(1 + 2 / n)
        return 2 * p[0] * (p[2] * g(p[4]) + p[3] * g(p[5]))

    def loft(self, X0, X1, off=0.0, extra=()):
        """Cuerpo entre X0 y X1 metido `off` mm. Número → superficie lisa; función X → recto entre estaciones (engrosados de las juntas)."""
        if callable(off):
            return self.solid_p([(X, self.eroded(X, off(X))[0]) for X in self.stations(X0, X1, extra)], True)
        ch = self.chain(X0, X1, off)
        if len(ch) == 1:
            return self.solid_p(*ch[0])
        faces, memo = [], [(rows, ruled, [self.oct(X, p) for X, p in rows]) for rows, ruled in ch]
        for rows, ruled, G in memo:
            faces += skin_faces([X for X, _ in rows], G, ruled)
        return sew(faces + [Face(section_wire(memo[0][2][0])), Face(section_wire(memo[-1][2][-1]))])

    def chain(self, X0, X1, off=0.0):
        """Tramos [(filas [(X, p)], recto)] de la piel metida `off` entre X0 y X1: lisos, y rectos en los escalones."""
        E = lambda X: (float(X), self.eroded(X, off)[0])
        ks = [k for k in getattr(self, "kinks", []) if X0 + 0.8 < k < X1 - 0.8]
        if ks:                                                  # quiebros (faldón del carenado): superficies separadas a cada lado
            pts = [X0] + ks + [X1]
            keep, self.kinks = self.kinks, []
            try:
                return [c for a, b in zip(pts[:-1], pts[1:]) for c in self.chain(a, b, off)]
            finally:
                self.kinks = keep
        out, a = [], X0
        for x in getattr(self, "steps", []):
            lo, hi = x - max(off, 0), x + STEP_DX + max(-off, 0)
            if hi <= X0 + 0.05 or lo >= X1 - 0.05:
                continue
            if lo - a > 0.8:
                out.append(([E(X) for X in self.smooth_stations(a, lo)], False))
            else:
                lo = a
            c, e = max(lo, X0), min(hi, X1)
            out.append(([E(X) for X in np.linspace(c, e, 3 if off else 2)], True))
            a = e
        if X1 - a > 1e-6:
            out.append(([E(X) for X in self.smooth_stations(a, X1)], X1 - a < 0.8))
        return out

    def side_band(self, X, o_out, o_in, za, zstep, zb, o_out2):
        def band(o, lo, hi, m):
            return [(self.half_w(X, z, o), z) for z in np.linspace(lo, hi, m)]
        out = band(o_out, za, zstep, 3) + band(o_out2, zstep, zb, 3)
        inn = band(o_in, zb, za, 4)
        return np.array([(X, y, z) for y, z in out + inn])

    def lip(self, Xs, *a):
        """Labio (lado derecho) a lo largo de las estaciones Xs: pocas caras lisas."""
        P = [self.side_band(X, *a) for X in Xs]
        G = np.array([[[q[k], q[(k + 1) % len(q)]] for k in range(len(q))] for q in P])
        for r in (False, True):
            try:
                q = sew(skin_faces(Xs, G, r) + [Face(section_wire(G[0])), Face(section_wire(G[-1]))])
                if q.is_valid and q.volume > 1:
                    return q
            except Exception:
                pass
        return A._loft(P)


EDF_WALL = 1.2                      # pared del tubo de escape de la turbina
LIP_T = 2.4                         # grueso del labio de la boca del reactor


def make_fus(d):
    """Objeto fuselaje del diseño normalizado: BodyFus si es v3 (aunque sea `classic`), aircraft.Fus si no."""
    if not d["fuselage"].get("on"):
        return None
    if d["fuselage"].get("v3"):
        return BodyFus(d)
    F = A.Fus(d["fuselage"], d["wing"])
    F.top = lambda X, F=F: F.H / 2
    F.bot = lambda X, F=F: F.H / 2 - 2 * F.ab(X)[1]
    return F


# ----------------------------------------------------------------------------------------------------------- geometría auxiliar
def _vol(s):
    try:
        return float(s.volume)
    except Exception:
        return 0.0


def _bb(s):
    b = s.bounding_box()
    return np.array([b.min.X, b.min.Y, b.min.Z]), np.array([b.max.X, b.max.Y, b.max.Z])


def boolean(op, shape, tools):
    """Booleana de OCC en un solo hilo y con cajas orientadas: con varios procesos a la vez, los hilos de OCC se estorban (×5)."""
    b = {"cut": BRepAlgoAPI_Cut, "fuse": BRepAlgoAPI_Fuse, "common": BRepAlgoAPI_Common}[op]()
    la, lt = List_TopoDS_Shape(), List_TopoDS_Shape()
    la.Append(shape.wrapped)
    for t in tools:
        lt.Append(t.wrapped)
    b.SetArguments(la)
    b.SetTools(lt)
    b.SetRunParallel(False)
    b.SetUseOBB(True)
    b.Build()
    if not b.IsDone():
        raise RuntimeError("booleana sin resultado")
    return Compound(b.Shape())


def _good(s):
    try:
        return s is not None and _vol(s) > 1e-3 and s.is_valid
    except Exception:
        return False


class _Cls:
    """Clasificador dentro/fuera de una forma (se carga una vez por sólido: Shape.is_inside lo recarga en cada punto)."""

    def __init__(self, shape):
        self.c = [BRepClass3d_SolidClassifier(q.wrapped) for q in shape.solids()]

    def __call__(self, p, tol=1e-3):
        for c in self.c:
            c.Perform(gp_Pnt(float(p[0]), float(p[1]), float(p[2])), tol)
            if c.State() == TopAbs_State.TopAbs_IN:
                return True
        return False


def _bbq(s):
    """Caja rápida (algo holgada)."""
    b = Bnd_Box()
    BRepBndLib.Add_s(s.wrapped, b, False)
    if b.IsVoid():
        return np.full(3, 1e9), np.full(3, -1e9)
    p, q = b.CornerMin(), b.CornerMax()
    return np.array([p.X(), p.Y(), p.Z()]), np.array([q.X(), q.Y(), q.Z()])


def _touch(a, b, m=0.0):
    p, q = _bbq(a), _bbq(b)
    return bool((p[0] <= q[1] + m).all() and (q[0] <= p[1] + m).all())


_PROBE_D = [np.array(u) for u in ((.12, 0, 0), (-.12, 0, 0), (0, .12, 0), (0, -.12, 0), (0, 0, .12), (0, 0, -.12))]


class _MCls:
    """Clasificador dentro/fuera con una malla gruesa de la forma, para muchos puntos a la vez (paridad de cruces de un rayo). Sólo orienta: el error es
    el de la malla (~0,1 mm). El de OCC (_Cls) tarda 10–30 ms POR PUNTO en las superficies curvas."""

    def __init__(self, shape):
        from mech3d import aircraft_build as AB
        cp = Compound(BRepBuilderAPI_Copy(shape.wrapped, False, False).Shape())     # copia: la malla de prueba no se queda en la pieza
        BRepMesh_IncrementalMesh(cp.wrapped, 0.1, False, 0.4, False)
        V, T = AB._tess(cp, 0.1, 0.4)
        d = np.array([1.0, 0.01234, 0.00711])
        self.d = d / np.linalg.norm(d)
        self.a, self.e1, self.e2 = V[T[:, 0]], V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
        self.h = np.cross(self.d, self.e2)
        q = (self.e1 * self.h).sum(1)
        k = np.abs(q) > 1e-12
        self.a, self.e1, self.e2, self.h, self.f = self.a[k], self.e1[k], self.e2[k], self.h[k], 1.0 / q[k]

    def __call__(self, P):
        out = np.zeros(len(P), bool)
        for i in range(0, len(P), 64):
            s = P[i:i + 64][:, None, :] - self.a[None]
            u = self.f * (s * self.h).sum(2)
            q = np.cross(s, self.e1[None])
            v, t = self.f * (q * self.d).sum(2), self.f * (q * self.e2[None]).sum(2)
            out[i:i + 64] = ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)).sum(1) % 2 == 1
        return out


def _probe(tool, shape, n=24):
    """¿Queda material de `shape` dentro de `tool`? Puntos de prueba (barato; la booleana de comprobación costaba más que el corte). Con las mallas se
    eligen los puntos que parecen estar dentro de las dos y OCC sólo tiene que confirmar esos."""
    (a, b), (c, e) = _bbq(tool), _bbq(shape)
    lo, hi = np.maximum(a, c), np.minimum(b, e)
    if (hi - lo < 1e-3).any():
        return False
    rng = np.random.default_rng(7)
    P = lo + (hi - lo) * rng.random((160, 3))
    try:
        P = P[_MCls(tool)(P)]
        if not len(P):
            return False
        P = np.vstack([P[_MCls(shape)(P)], P[:3]])              # + 3 puntos al azar, por si la malla gruesa engaña
    except Exception:
        pass                                                    # sin malla: se clasifican todos con OCC, como siempre
    ct, cs, k = _Cls(tool), _Cls(shape), 0
    for q in P:
        if ct(q) and all(ct(q + u) for u in _PROBE_D):
            k += 1
            if cs(q):
                return True
            if k >= n:
                break
    return False


def cut(shape, tools):
    """Resta herramientas; si el resultado sale raro (OCC a veces se salta una en silencio o rompe el sólido), de una en una."""
    tools = [t for t in tools if t is not None and _touch(shape, t)]
    if not tools:
        return shape
    try:
        r = A._single(boolean("cut", shape, tools))
        if _good(r) and _vol(r) <= _vol(shape) * (1 + 4e-3) and not any(_probe(t, r) for t in tools):
            return r
    except Exception:
        pass
    r = shape
    for t in tools:
        for grow in (0.0, 0.013, -0.017):                       # un pelo de giro deshace las coincidencias que confunden a OCC
            try:
                tt = t if not grow else Pos(grow, 0.6 * grow, 0.8 * grow) * t
                q = A._single(boolean("cut", r, [tt]))
                if _good(q) and _vol(q) <= _vol(r) * (1 + 4e-3) and not _probe(tt, q):
                    r = q
                    break
            except Exception:
                continue
    return r


def fuse(shape, adds):
    adds = [a for a in adds if a is not None]
    if not adds:
        return shape
    want = max([_vol(shape)] + [_vol(a) for a in adds])
    try:
        r = A._single(boolean("fuse", shape, adds))
        if _good(r) and _vol(r) >= want * (1 - 4e-3):
            return r
    except Exception:
        pass
    r = shape
    for a in adds:
        for g in (0.0, 0.011, -0.015):
            try:
                q = A._single(boolean("fuse", r, [a if not g else Pos(g, 0.6 * g, 0.8 * g) * a]))
                if _good(q) and _vol(q) >= max(_vol(r), _vol(a)) * (1 - 4e-3):
                    r = q
                    break
            except Exception:
                continue
    return r


def common(a, b):
    return A._single(boolean("common", a, [b]))


def _keep_main(shape, frac=0.03):
    """El sólido principal, sin migas."""
    s = sorted(shape.solids(), key=lambda q: -q.volume)
    if not s:
        return shape
    keep = [q for q in s if q.volume >= frac * s[0].volume]
    return keep[0] if len(keep) == 1 else Compound(keep)


def prism(P, axis, lo, hi):
    """Prisma recto de un polígono 2D. axis = 'x' (P = (y, z)), 'y' (P = (x, z)) o 'z' (P = (x, y))."""
    P = np.asarray(P, float)

    def at(v):
        if axis == "x":
            return np.c_[np.full(len(P), v), P]
        if axis == "y":
            return np.c_[P[:, 0], np.full(len(P), v), P[:, 1]]
        return np.c_[P, np.full(len(P), v)]
    return A._loft([at(lo), at(hi)])


def bar2(p, q, w, ext=0.0):
    """Rectángulo 2D (polígono) de ancho w que une p y q, alargado ext en cada punta."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    u = (q - p) / max(np.linalg.norm(q - p), 1e-9)
    n = np.array([-u[1], u[0]]) * w / 2
    p, q = p - u * ext, q + u * ext
    return np.array([p - n, q - n, q + n, p + n])


def ell2(cx, cy, a, b, n=2.0, K=40):
    ph = 2 * np.pi * (np.arange(K) + 0.5) / K
    c, s = np.cos(ph), np.sin(ph)
    return np.c_[cx + a * np.sign(c) * np.abs(c) ** (2 / n), cy + b * np.sign(s) * np.abs(s) ** (2 / n)]


def exact_vol(shape):
    """Volumen con integración adaptativa. El de build123d (Shape.volume) usa pocos puntos por cara y en las caras lisas y largas de los cuerpos
    se equivoca hasta un 7 % (parecía que fallaba la malla y era el volumen)."""
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape.wrapped, g, 1e-3)
    return float(g.Mass())


def _mesh_error(shape):
    """Diferencia (mm³) entre lo que encierra la malla y el volumen del sólido."""
    from mech3d import aircraft_build as AB
    V, T = AB._tess(shape, AB.SKIN_TOL, AB.SKIN_ANG)
    if not len(T):
        return 1e9
    return abs(float(np.einsum("ij,ij->i", V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]])).sum() / 6) - exact_vol(shape))


def _refine_face(face, tol):
    """Afina la malla de una cara curva donde se aleja más de `tol` de su superficie (parte aristas interiores por la mitad, en UV).
    OCC, cuando el borde de la cara tiene una arista diminuta, sólo tesela el contorno y deja el centro plano."""
    loc = TopLoc_Location()
    tr = BRep_Tool.Triangulation_s(face, loc)
    if tr is None or not tr.HasUVNodes():
        return 0
    surf = BRep_Tool.Surface_s(face, TopLoc_Location())
    if surf.DynamicType().Name() == "Geom_Plane":
        return 0
    val = surf.Value
    n0 = tr.NbNodes()
    P = [(q.X(), q.Y(), q.Z()) for q in (tr.Node(i) for i in range(1, n0 + 1))]
    U = [(q.X(), q.Y()) for q in (tr.UVNode(i) for i in range(1, n0 + 1))]
    T = [(t.Value(1) - 1, t.Value(2) - 1, t.Value(3) - 1) for t in (tr.Triangle(i) for i in range(1, tr.NbTriangles() + 1))]
    tol2, known, changed = tol * tol, {}, False
    for _ in range(7):
        cnt = {}
        for t in T:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                k = (a, b) if a < b else (b, a)
                cnt[k] = cnt.get(k, 0) + 1
        mid = {}
        for k, c in cnt.items():
            if c != 2:
                continue                                        # borde de la cara: lo comparte la cara vecina, no se toca
            if k not in known:
                a, b = k
                u, v = (U[a][0] + U[b][0]) / 2, (U[a][1] + U[b][1]) / 2
                q = val(u, v)
                X = (q.X(), q.Y(), q.Z())
                e = sum((X[i] - (P[a][i] + P[b][i]) / 2) ** 2 for i in range(3))
                ln = sum((P[a][i] - P[b][i]) ** 2 for i in range(3))
                if e > 0.16 * ln + 1.0:
                    return 0                                    # el UV de esta cara no es de fiar (costura, borde raro): se deja como está
                known[k] = (e > tol2 and ln > 1.4, X, (u, v))
            if known[k][0]:
                mid[k] = len(P)
                P.append(known[k][1])
                U.append(known[k][2])
        if not mid:
            break
        changed = True
        new = []
        for t in T:
            m = [mid.get((a, b) if a < b else (b, a)) for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))]
            k = sum(x is not None for x in m)
            if k == 0:
                new.append(t)
            elif k == 3:
                new += [(t[0], m[0], m[2]), (m[0], t[1], m[1]), (m[2], m[1], t[2]), (m[0], m[1], m[2])]
            else:
                r = next(i for i in range(3) if m[i] is not None and (k == 1 or m[i - 1] is None))      # gira para que el primer lado partido sea el 0
                a, b, c = t[r], t[(r + 1) % 3], t[(r + 2) % 3]
                p, q = m[r], m[(r + 1) % 3]
                if k == 1:
                    new += [(a, p, c), (p, b, c)]
                else:                                           # partidos a-b (p) y b-c (q)
                    new += [(p, b, q), (a, p, q), (a, q, c)]
        T = new
        if len(T) > 9000:
            break
    if not changed:
        return 0
    tr.ResizeNodes(len(P), True)                                # en el mismo objeto: las aristas guardan su polígono referido a él
    for i in range(n0, len(P)):
        tr.SetNode(i + 1, gp_Pnt(*P[i]))
        tr.SetUVNode(i + 1, gp_Pnt2d(*U[i]))
    tr.ResizeTriangles(len(T), False)
    for i, t in enumerate(T, 1):
        tr.SetTriangle(i, Poly_Triangle(t[0] + 1, t[1] + 1, t[2] + 1))
    return len(T)


def _ease_edges(shape):
    """La marca «ya es bastante fina» (1e-6) de fine_mesh también es la distancia que OCC admite entre la arista y su polígono: en unas pocas
    aristas no llega y daba la pieza por mala, así que se tiraba la malla fina y salía la basta. En ésas se sube lo justo (hasta 0,01 mm)."""
    F = [(f, BRep_Tool.Triangulation_s(f.wrapped, TopLoc_Location())) for f in shape.faces()]
    for v in (1e-5, 1e-4, 1e-3, 1e-2):
        out = [e.wrapped for e in shape.edges() if not BRepCheck_Analyzer(e.wrapped).IsValid()]
        if not out:
            return
        for f, q in F:
            for e in f.edges() if q is not None else ():
                if any(e.wrapped.IsSame(b) for b in out):
                    for w in (e.wrapped, e.wrapped.Reversed()):
                        g = BRep_Tool.PolygonOnTriangulation_s(TopoDS.Edge(w), q, TopLoc_Location())
                        if g is not None:
                            g.Deflection(v)


def _mesh_open(shape):
    """Aristas de la malla (soldada a 0,001 mm) que no tienen su contraria: 0 = STL cerrado."""
    from mech3d import aircraft_build as AB
    V, T = AB._tess(shape, AB.SKIN_TOL, AB.SKIN_ANG)
    u, i = np.unique(np.round(V, 3), axis=0, return_inverse=True)
    T = i.ravel()[T]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]).astype(np.int64)
    return int((np.sort(e[:, 0] * len(u) + e[:, 1]) != np.sort(e[:, 1] * len(u) + e[:, 0])).sum())


def fine_mesh(shape, tol=0.12, ang=0.5, fine=0.08):
    """Deja la pieza ya teselada con flecha ABSOLUTA: el teselado de build123d es relativo al tamaño de cada arista y en caras lisas y
    largas se alejaba 0,2–0,3 mm de la forma. /build y /export reutilizan esta malla. Después afina las caras que OCC deja a medias."""
    try:
        ok0 = shape.is_valid
        best, k = None, 0
        tries = [(tol, ang, False), (0.06, 0.3, False), (0.2, 0.6, False), (0.035, 0.2, False)] + [(tol, ang, True), (0.09, 0.4, False), (0.15, 0.45, False), (0.045, 0.25, True)]
        while k < len(tries):                                   # (además, la malla tiene que salir cerrada; si ninguna lo está, la que menos)
            t, a, rescue = tries[k]
            k += 1
            BRepTools.Clean_s(shape.wrapped, True)
            BRepMesh_IncrementalMesh(shape.wrapped, t, False, a, False)
            for f in shape.faces():
                _refine_face(f.wrapped, fine)
                q = BRep_Tool.Triangulation_s(f.wrapped, TopLoc_Location())
                if q is not None:
                    q.Deflection(1e-6)                          # «ya es bastante fina»: que nadie la vuelva a teselar
                    for e in f.edges():
                        for w in (e.wrapped, e.wrapped.Reversed()):
                            g = BRep_Tool.PolygonOnTriangulation_s(TopoDS.Edge(w), q, TopLoc_Location())
                            if g is not None:
                                g.Deflection(1e-6)
            if ok0 and not shape.is_valid:
                _ease_edges(shape)                              # sólo por la marca de las aristas: se afloja en las que protestan
            if rescue and ok0 and not shape.is_valid:           # último intento: esa arista diminuta, con su flecha de verdad (OCC compara su polígono con la curva)
                an = BRepCheck_Analyzer(shape.wrapped)
                for f in shape.faces():
                    q = BRep_Tool.Triangulation_s(f.wrapped, TopLoc_Location())
                    for e in f.edges() if q is not None else ():
                        if not an.IsValid(e.wrapped):
                            for w in (e.wrapped, e.wrapped.Reversed()):
                                g = BRep_Tool.PolygonOnTriangulation_s(TopoDS.Edge(w), q, TopLoc_Location())
                                if g is not None:
                                    g.Deflection(t)
            # una arista diminuta mal partida haría dar por defectuosa una pieza buena
            if not (ok0 and not shape.is_valid) and _mesh_error(shape) < 0.012 * shape.area + 20:
                q = _mesh_open(shape)
                if not q or best and best[1] is None:
                    return shape
                if best is None or q < best[0]:
                    best = [q, (t, a, rescue)]
            if best and k == len(tries) and best[1] is not None:
                tries.append(best[1])
                best[1] = None
        if ok0 and not shape.is_valid:
            BRepTools.Clean_s(shape.wrapped, True)
    except Exception:
        pass
    return shape


def _merge(items):
    from mech3d import aircraft_build as AB
    return AB._merge_meshes(items)


def _tube_mesh(p0, p1, r, r_in=None, n=20):
    from mech3d import aircraft_build as AB
    return AB._cyl_mesh(p0, p1, r, n, r_in)


def _mirror_m(m):
    return m[0] * np.array([1.0, -1.0, 1.0]), np.asarray(m[1])[:, [0, 2, 1]]


def screw_holes(pattern, x0, x1, y, z, shaft=8.0, d=3.2):
    """Agujeros de la bancada (cruz AxB, M3) y del eje, a lo largo de X."""
    a, b = (float(v) for v in str(pattern).split("x"))
    out = [A._cyl((x0, y + dy, z + dz), (x1, y + dy, z + dz), d / 2) for dy, dz in ((a / 2, 0), (-a / 2, 0), (0, b / 2), (0, -b / 2))]
    if shaft > 0:
        out.append(A._cyl((x0, y, z), (x1, y, z), shaft / 2))
    return out


def chain_solid(F, outer, inner):
    """Sólido hueco SIN booleanas: cadena de tramos exteriores e interiores [(filas [(X, p)], recto)], ordenados en X, cosidos con sus
    tapas planas. Si los dos extremos coinciden en X, la tapa es un anillo; si no (punta cerrada), dos discos."""
    faces, memo = [], {}

    def G(X, p):
        k = (round(float(X), 5),) + tuple(round(float(v), 6) for v in p)
        if k not in memo:
            memo[k] = [F.oct(X, p), None]
        return memo[k]

    def wire(e):
        c = G(*e)
        if c[1] is None:
            c[1] = section_wire(c[0])
        return c[1]

    def ring(a, b):
        """Anillo plano entre dos secciones (en la misma X)."""
        if F._area(a[1]) < F._area(b[1]):
            a, b = b, a
        return Face(wire(a), [wire(b)])

    def same(a, b):
        return abs(a[0] - b[0]) < 1e-6 and np.allclose(a[1], b[1], atol=1e-6)

    ends, vol = [], 0.0
    for sg, ch in ((1, outer), (-1, inner)):
        for k, (rows, ruled) in enumerate(ch):
            faces += skin_faces([r[0] for r in rows], [G(*r)[0] for r in rows], ruled)
            vol += sg * sum((v[0] - u[0]) * (F._area(u[1]) + F._area(v[1])) / 2 for u, v in zip(rows[:-1], rows[1:]))
            if k and not same(ch[k - 1][0][-1], rows[0]):
                faces.append(ring(ch[k - 1][0][-1], rows[0]))
        ends.append((ch[0][0][0], ch[-1][0][-1]))
    for q in (0, 1):
        a, b = ends[0][q], ends[1][q]
        if abs(a[0] - b[0]) < 1e-6:
            faces.append(ring(a, b))
        else:
            faces += [Face(wire(a)), Face(wire(b))]
    r = sew(faces)
    r.want_m3d = vol
    return r


# ----------------------------------------------------------------------------------------------------------- cúpulas y cabina
def shape_table(group, name):
    T = table()[group][name]
    return Pchip([r[0] for r in T], [r[1:] for r in T])


def dome_row(F, kind):
    """Fila de canopy_shapes: un fuselaje puede traer su propia burbuja (`dome` en fuselages.json)."""
    return F.row.get("dome") or kind if kind == "bubble" else kind


class Dome:
    """Cúpula sobre el lomo: ver «Cabina» en interfaz_v3.md. kind = fila de canopy_shapes."""

    def __init__(self, F, kind, x0, ln, w, h):
        self.F, self.x0, self.ln, self.w, self.h = F, x0, ln, w, h
        self.tab = shape_table("canopy_shapes", dome_row(F, kind))

    def base_top(self, X):
        """(aw, zb, zt, n) en la estación X."""
        u = min(max((X - self.x0) / self.ln, 0.0), 1.0)
        hh, ww, n = self.tab(u)[0]
        a, zm, ht, hb, nt, nb = self.F.prof(X)[0]
        aw = min(self.w / 2 * ww, 0.985 * a)
        zb = zm + ht * (1 - (aw / a) ** nt) ** (1 / nt)
        return float(aw), float(zb), float(zm + ht + self.h * hh), float(n)

    def eroded(self, X, off):
        if off <= 0:
            aw, zb, zt, n = self.base_top(X)
            return aw - off, zb, zt - off, n
        xs = np.linspace(-off, off, 7)
        aw, zb, zt, n = self.base_top(X)
        a, t = 1e9, 1e9
        for dx in xs:
            if not self.x0 <= X + dx <= self.x0 + self.ln:
                continue
            q = self.base_top(X + dx)
            h = math.sqrt(max(0.0, off * off - dx * dx))
            a, t = min(a, q[0] - h), min(t, q[2] - h)
        return max(a, 0.4), zb, max(t, zb + 0.2), n

    def quads(self, X, z_low, off=0.0, m=9):
        """Media sección de arriba (2 curvas) + faldón vertical hasta z_low (3 rectas): (5, m, 3)."""
        aw, zb, zt, n = self.eroded(X, off)
        zb -= 0.8                                               # la unión con el faldón queda bajo la piel (sin aristas coincidentes)
        z_low = min(z_low, zb - 0.3)
        out = []
        for q in (0, 1):
            ph = np.pi / 2 * (q + np.linspace(0, 1, 61))
            c, s = np.cos(ph), np.sin(ph)
            c[np.abs(c) < 1e-12] = 0.0
            out.append(_resample(np.c_[np.full(61, X), aw * np.sign(c) * np.abs(c) ** (2 / n), zb + (zt - zb) * np.abs(s) ** (2 / n)], m))
        K = [(X, aw, zb), (X, -aw, zb), (X, -aw, z_low), (X, aw, z_low)]
        out += [_resample(np.array(e, float), m) for e in ((K[1], K[2]), (K[2], K[3]), (K[3], K[0]))]
        return np.array(out)

    def stations(self, X0, X1):
        us = [0, .05, .11, .18, .27, .37, .48, .60, .72, .83, .92, 1]
        xs = [self.x0 + u * self.ln for u in us]
        return [X0] + [x for x in xs if X0 + 1.5 < x < X1 - 1.5] + [X1]

    def loft(self, X0, X1, z_low, off=0.0):
        Xs = self.stations(X0, X1)
        G = np.array([self.quads(X, z_low, off) for X in Xs])
        for r in (False, True):
            q = sew(skin_faces(Xs, G, r) + [Face(section_wire(G[0])), Face(section_wire(G[-1]))])
            if q.is_valid and q.volume > 0:
                return q
        return q

    def z_base_min(self):
        return min(self.base_top(self.x0 + u * self.ln)[1] for u in np.linspace(0, 1, 41))


def canopy_dome(d, F):
    c = d["fuselage"].get("canopy") or {}
    if not c.get("on") or c["kind"] not in ("bubble", "razorback", "glider"):
        return None
    return Dome(F, c["kind"], c["x0"], c["len"], c["w"], c["h"])


def cockpit(d, F):
    """Datos de la cabina abierta: hueco, apoyacabezas y parabrisas."""
    c = d["fuselage"].get("canopy") or {}
    if not c.get("on") or c["kind"] != "open":
        return None
    x0, ln, w, h = c["x0"], c["len"], c["w"], max(c["h"], 8.0)
    hx = x0 + ln + 3
    end = 0.97 * F.Ln
    if d["vtail"]["on"] and (d.get("tail") or {}).get("fins", 1) != 2 and d["vtail"]["x"] > hx:      # que no se meta en la deriva
        end = min(end, d["vtail"]["x"] - 4.0)
    return {"x0": x0, "len": ln, "cx": x0 + ln / 2, "w": w, "h": h,
            "head": (hx, max(20.0, min(1.7 * ln, end - hx)), 0.56 * w, 0.8 * h)}


def window_polys(d, F):
    """[(polígono (x, z) mm)] de los costados y parabrisas {x0, x1, polys [(y, z)]} en mm, o ([], None)."""
    c = d["fuselage"].get("canopy") or {}
    wn = kinds()[F.kind].get("windows") if getattr(F, "v3", False) else None
    if not wn or not c.get("on") or c["kind"] not in ("cabin", "airliner"):
        return [], None
    L, W, H = F.Ln, F.W, F.H
    side = [np.array([(x * L, z * H) for x, z in P]) for P in wn.get("side", [])]
    r = wn.get("row")
    if r:
        k = 0
        while r["x0"] + k * r["pitch"] <= r["x1"] + 1e-9:
            x = r["x0"] + k * r["pitch"]
            a, b, h, z = x * L, (x + r["w"]) * L, r["h"] * H / 2, r["z"] * H
            q = 0.22 * min(b - a, 2 * h)                        # rectángulo con las esquinas matadas
            side.append(np.array([(a + q, z - h), (b - q, z - h), (b, z - h + q), (b, z + h - q), (b - q, z + h), (a + q, z + h), (a, z + h - q), (a, z - h + q)]))
            k += 1
    fr = wn.get("front")
    if fr:
        P, s = np.array(fr["poly"], float), fr.get("split", 0) / 2
        halves = []
        for sg in (1, -1):                                      # dos cristales con un montante en medio
            Q = P.copy()
            Q[:, 0] = np.where(Q[:, 0] * sg > 0, Q[:, 0], sg * s)
            halves.append(np.c_[Q[:, 0] * W, Q[:, 1] * H])
        fr = {"x0": fr["x0"] * L, "x1": fr["x1"] * L, "polys": halves}
    return side, fr


def _window_tools(d, F, X0, X1, depth=0.4):
    """Herramientas de grabado (0,4 mm de hondo) de las ventanas que tocan [X0, X1]."""
    side, fr = window_polys(d, F)
    out = []
    if not side and not fr:
        return out
    lo = min([p[:, 0].min() for p in side] + ([fr["x0"]] if fr else []))
    hi = max([p[:, 0].max() for p in side] + ([fr["x1"]] if fr else []))
    a, b = max(X0 - 1, lo - 2, 0.0), min(X1 + 1, hi + 2, F.Ln)
    if b - a < 2:
        return out
    core = F.loft(a, b, depth)
    raw = []
    for P in side:
        if P[:, 0].max() < X0 or P[:, 0].min() > X1:
            continue
        q = prism(P, "y", 1.0, F.W)
        raw += [q, q.mirror(Plane.XZ)]
    front = []
    if fr and fr["x0"] < X1 and fr["x1"] > X0:
        front = [prism(P, "x", max(fr["x0"], a + 0.1), min(fr["x1"], b - 0.1)) for P in fr["polys"]]
    out = []
    for grp in ([raw] if raw else []) + ([front] if front else []):     # por separado: dentro de un grupo no se solapan entre sí
        try:
            out += [q for q in boolean("cut", Compound(grp), [core]).solids() if q.volume > 0.05]
        except Exception:
            out += [cut(q, [core]) for q in grp]
    return out


def engrave(shape, tools):
    """Graba ventanas: una sola booleana; si no ha quitado casi todo lo esperado, se deja la pieza sin grabar antes que rota."""
    tools = [t for t in tools if _touch(shape, t)]
    if not tools:
        return shape
    for ts in (tools, [Pos(0.011, 0, 0.007) * t for t in tools]):
        try:
            r = _keep_main(boolean("cut", shape, ts), 0.05)
            if _good(r) and len(r.solids()) == 1 and _vol(r) < _vol(shape) - 0.2:
                return r
        except Exception:
            pass
    return shape


# ----------------------------------------------------------------------------------------------------------- turbina interior (EDF)
def edf_data(d, F):
    """Colocación de la turbina interior, sus tomas y el tubo de escape (o None)."""
    e = d.get("engines") or {}
    if e.get("layout") != "edf" or F is None:
        return None
    L, D, ln = F.Ln, e["edf_d"], e["edf_len"]
    w = d["wing"]
    p = F.prof(L)[0]
    z = float(p[1] + (p[2] - p[3]) / 2)
    x = e.get("x")
    if x is None:
        x = min(max(0.60 * L, w["x"] + w["root_chord"] + 8), L - ln - 0.12 * L)
    afan = math.pi / 4 * D * D
    if getattr(F, "mouth", False):                              # el aire entra por el morro: sin tomas a los lados
        q = F.prof(0.0)[0]
        return {"x": float(x), "len": ln, "D": D, "z": z, "hi": 0.0, "wi": 0.0, "Xi": float(x), "Xj": float(x), "mouth": True, "afan": afan,
                "a_in": math.pi * float((q[0] - LIP_T) * ((q[2] + q[3]) / 2 - LIP_T)), "r_t": D / 2 + 0.8, "r_e": 0.94 * D / 2}
    hi = 0.56 * F.H
    wi = e["intake"] * 0.5 * afan * 1.05 / (0.86 * (hi - 2.4)) + 2.4
    Xj = x - 0.04 * L
    zc = float(F.prof(w["x"])[0][1]) - 0.03 * F.H
    for s in wings_of(A.surfaces(d)):                       # un ala a la altura de la toma la taparía: la toma va entera delante de ella
        t = min(F.W / 2 + 4, s.L) / s.L
        le, te = float(s.wpoint(t, 0.0)[0]), float(s.wpoint(t, 1.0)[0])
        if le < Xj and te > 0.24 * L and float(s.wpoint(t, 0.3, -1)[2]) < zc + hi / 2 + 2 and float(s.wpoint(t, 0.3, 1)[2]) > zc - hi / 2 - 2:
            Xj = le - 6.0
    Xi = max(Xj - min(0.30 * L, d["print"]["bed"][2] - 12.0), min(0.24 * L, Xj - 80.0))
    return {"x": float(x), "len": ln, "D": D, "z": z, "hi": hi, "wi": wi, "Xi": Xi, "Xj": Xj, "afan": afan,
            "a_in": 2 * 0.86 * (hi - 2.4) * (wi - 2.4), "r_t": D / 2 + 0.8, "r_e": 0.94 * D / 2}


def _intake_sec(F, g, X, off=0.0, base=8.0, K=22):
    """Sección (lado derecho) de la toma lateral: semisuperelipse que sale del costado."""
    v = min(max((X - g["Xi"]) / (g["Xj"] - g["Xi"]), 0.0), 1.0)
    p = max(1 - v * v * (3 - 2 * v), 0.02)
    a, zm = F.prof(X)[0][:2]
    zc = zm - 0.03 * F.H
    out, hh = g["wi"] * p - off, g["hi"] / 2 * (1 - 0.40 * v * v) - off
    out = max(out, -base + 1.0)
    ph = np.linspace(-np.pi / 2, np.pi / 2, K)
    c, s = np.maximum(np.cos(ph), 0), np.sin(ph)
    y = (a - base) + (out + base) * c ** (2 / 3.4)
    z = zc + hh * np.sign(s) * np.abs(s) ** (2 / 3.4)
    y[0] = y[-1] = a - base
    return np.c_[np.full(K, X), y, z]


def _intake_window(F, g, grow=0.0):
    """Hueco del costado del fuselaje por donde entra el aire (prisma en Y, lado derecho)."""
    xa, xb = g["Xi"] + 9 - grow, g["Xi"] + 0.72 * (g["Xj"] - g["Xi"]) + grow
    zc = float(F.prof((xa + xb) / 2)[0][1]) - 0.03 * F.H
    h0, h1 = g["hi"] / 2 - 5 + grow, 0.79 * g["hi"] / 2 - 5 + grow      # se estrecha como la toma
    q = min(8.0, 0.3 * h1)
    P = np.array([(xa + q, zc - h0), (xb - q, zc - h1), (xb, zc - h1 + q), (xb, zc + h1 - q), (xb - q, zc + h1), (xa + q, zc + h0), (xa, zc + h0 - q), (xa, zc - h0 + q)])
    return prism(P, "y", 0.30 * F.W, F.W + g["wi"])


# ----------------------------------------------------------------------------------------------------------- piezas del fuselaje
COWL_WALL, COWL_LIP = 1.2, 8.0


def _cone_p(F, X, off, front=None, rear=None):
    """Sección interior: la erosionada, y además sin techos de más de ~45° cerca de un morro o una cola cerrados (imprime sin soportes)."""
    p = F.eroded(X, off)[0].copy()
    lim = 1e9
    if front is not None:
        lim = min(lim, 1.15 * (X - front) + 0.8)
    if rear is not None:
        lim = min(lim, 1.15 * (rear - X) + 0.8)
    big = max(p[0], (p[2] + p[3]) / 2)
    if big > lim:
        k = lim / big
        mid = p[1] + (p[2] - p[3]) / 2
        p[1] = mid + (p[1] - mid) * k
        p[[0, 2, 3]] *= k
    return p


def _hatches(d, F, v0, v1, st, wall, clear, Lt, warns):
    """Tapas del fuselaje: batería (techo o panza) y turbina (panza)."""
    f, out = d["fuselage"], []
    want = []
    ht = f["hatch"]
    if ht["on"]:
        want.append(("hatch", "Tapa de batería", ht["x0"], ht["x0"] + ht["len"], ht.get("side", "top"), None))
    g = edf_data(d, F)
    if g:
        want.append(("hatch_edf", "Tapa de la turbina", g["x"] - 6, g["x"] + g["len"] + 8, "bottom", g["D"] / 2 + 3.5))
    for pid, name, hx0, hx1, side, half in want:
        hx0, hx1 = max(hx0, v0 + 2), min(hx1, v1 - 2)
        if hx1 - hx0 < 15:
            warns.append(f"{name}: no cabe con ese largo; no se genera.")
            continue
        Xs = np.linspace(hx0, hx1, 17)
        P = F.prof(Xs)
        bmin = float(((P[:, 2] + P[:, 3]) / 2).min())
        up = side == "top"
        z = float((P[:, 1] + P[:, 2]).min()) - 0.6 * bmin if up else float((P[:, 1] - P[:, 3]).max()) + 0.6 * bmin
        if half is not None:                                    # la turbina tiene que pasar por el hueco
            for z in np.linspace(float((P[:, 1] - P[:, 3]).max()) + 4, float(P[:, 1].min()), 25):
                if min(F.half_w(X, z, wall) for X in Xs[::4]) >= half + 2.6:
                    break
            else:
                warns.append("La turbina casi no cabe por su tapa: haz el cuerpo más ancho o usa una turbina más pequeña.")
        s = 1 if up else -1
        h = {"id": pid, "name": name, "x0": hx0, "x1": hx1, "z": z, "up": up, "lips": []}
        lo, hi = (z, F.H * 1.5 + 60) if up else (-F.H * 1.5 - 60, z)
        h["open"] = A._box((hx0, -BIG, lo), (hx1, BIG, hi))
        h["lid"] = A._box((hx0 + clear, -BIG, lo + (clear if up else 0)), (hx1 - clear, BIG, hi - (0 if up else clear)))
        segs = [(hx0 + 5, hx1 - 5)]
        for Xc in st[1:-1]:
            nxt = []
            for p, q in segs:
                a, b = Xc - Lt - 4, Xc + Lt + 4
                nxt += [(p, min(q, a)), (max(p, b), q)] if a < q and b > p else [(p, q)]
            segs = nxt
        for p, q in segs:
            if q - p < 8 or min(F.half_w(X, z + 4 * s, wall + clear + 1.6) for X in np.linspace(p, q, 7)) < 4:
                continue
            right = F.lip(F.smooth_stations(p, q), wall - 0.4, wall + clear + 1.6, z - 6 * s, z - clear * s, z + 4 * s, wall + clear)
            h["lips"].append((p, q, right))
        out.append(h)
    return out


def _canopy_data(d, F, wall, clear, st, Lt):
    """Cabina que se quita: abertura, labios y plano de corte (mismo sistema que la tapa de batería)."""
    dome = canopy_dome(d, F)
    if dome is None:
        return None
    x0, x1 = dome.x0, dome.x0 + dome.ln
    z = dome.z_base_min() - 1.5
    top = F.H * 2 + dome.h + 60
    h = {"id": "canopy", "x0": x0, "x1": x1, "z": z, "up": True, "lips": [], "dome": dome,
         "open": A._box((x0, -BIG, z), (x1, BIG, top)), "lid": A._box((x0 + clear, -BIG, z + clear), (x1 - clear, BIG, top))}
    segs = [(x0 + 4, x1 - 4)]
    for Xc in st[1:-1]:
        nxt = []
        for p, q in segs:
            a, b = Xc - Lt - 4, Xc + Lt + 4
            nxt += [(p, min(q, a)), (max(p, b), q)] if a < q and b > p else [(p, q)]
        segs = nxt
    for p, q in segs:                                           # labio: sólo donde el lomo sube lo bastante por encima del corte
        xs = F.smooth_stations(p, q)
        run = []
        for X in xs + [None]:
            ok = X is not None and F.half_w(X, z + 2.2, wall + clear + 1.6) > 3 and dome.base_top(X)[0] > 0
            if ok:
                run.append(X)
            else:
                if len(run) >= 2 and run[-1] - run[0] >= 8:
                    h["lips"].append((run[0], run[-1], F.lip(run, wall - 0.4, wall + clear + 1.6, z - 6, z - clear, z + 2.2, wall + clear)))
                run = []
    return h


def _tongue(d, F, h, wall, clear):
    """Lengüeta delantera de la cabina: (X de la punta, ancho, Z de su cara de arriba), o None si no cabe."""
    x0, z = h["x0"] + clear, h["z"] + clear
    zt = min(F.top(x0), F.top(h["x0"] - 7)) - wall - clear      # entra bajo la piel por delante
    wt = min(14.0, 1.1 * F.half_w(x0, zt - 1.6, wall + clear))
    if wt >= 6:                                                 # la piel baja hacia los lados: la lengüeta cabe entera debajo
        zt = min(F.z_at(X, wt / 2, True, wall) for X in (x0, max(h["x0"] - 6, 0.0))) - clear
    Lt = d["print"]["tenon_len"]
    if any(Xc - Lt - 3 < h["x0"] < Xc + Lt + 1 for Xc in d["cuts"]["fuselage"]):      # el manguito de una junta pasa justo por ahí: la lengüeta va debajo de él
        zt -= clear + 2.0 + clear
    xt = max([h["x0"] - 6] + [Xc + d["print"]["tenon_len"] + 0.5 for Xc in d["cuts"]["fuselage"] if Xc < h["x0"]])     # sin pisar el manguito
    top = h["x1"] - d["print"]["clear"] - d["print"]["bed"][2] + 0.3      # de pie no cabe por un par de milímetros: lengüeta más corta, mejor que tumbada con soportes
    xt = top if xt < top <= h["x0"] - 3.0 else xt
    return (xt, wt, zt) if wt >= 6 and h["x0"] > 12 and zt - 1.8 > z + 0.5 and h["x0"] - xt > 2.5 else None


def _tongue_ribs(F, dome, x0, x1, z, wt, zt, wc):
    """Tres nervios finos a 45° bajo la lengüeta: la cabina se imprime de pie sobre su cola y la lengüeta, sin ellos, nacía en el aire a 11–23 cm de la cama."""
    a, za = x0 + 9.0, zt - 1.8                                  # donde nace la lengüeta y su cara de abajo
    for m in (1.0, 1.25, 1.6):                                  # (parabrisas muy tumbado: el nervio tiene que ir algo más inclinado para llegar a la piel)
        k = next((k for k in np.arange(2.0, 46.0, 1.0) if za + k * m > dome.base_top(a + k)[2] - 0.5 * wc), None)
        if k:
            break
    else:
        return []
    if a + k > x1 - 5:
        return []
    top = F.H * 2 + dome.h + 60
    P = [(x0 + 3.0, za + 0.3), (a - 0.3, za), (a + k + 2, za + (k + 2) * m), (a + k + 2, top), (x0 + 3.0, top)]
    room = _keep_main(fuse(F.loft(x0, x1, 0.35), [dome.loft(x0, x1, z - 6, 0.35)]))
    out = []
    for y in (0.0, wt / 2 - 0.65, 0.65 - wt / 2):
        r = common(prism(P, "y", y - 0.6, y + 0.6), room)
        if _vol(r) > 1:
            out.append(_keep_main(r))
    return out


def _canopy_lid(d, F, h, wall, clear):
    """Pieza de la cabina: franja de lomo + cúpula hueca + lengüeta delantera."""
    dome, x0, x1, z = h["dome"], h["x0"] + clear, h["x1"] - clear, h["z"] + clear
    wc = max(wall, 1.0)
    deck = common(F.loft(x0, x1), h["lid"])
    best = None
    for sink in (0.0, 0.3, -0.25, 0.6, -0.5):
        out = _keep_main(fuse(deck, [_shift_dome(dome, sink).loft(x0, x1, z)]))
        inn = _keep_main(fuse(F.loft(x0 - 0.6, x1 + 0.6, wall), [_shift_dome(dome, sink).loft(x0 - 0.0, x1 + 0.0, z - 6, wc)]))
        lid = _keep_main(cut(out, [inn]))
        if _good(lid) and len(lid.solids()) == 1 and _vol(lid) < 0.5 * _vol(out) and abs(lid.center().Y) < 0.06:   # simétrica = bien cortada
            best = lid
            break
        if best is None or _vol(lid) < _vol(best):
            best = lid
    lid = best
    tg = _tongue(d, F, h, wall, clear)
    if tg:
        xt, wt, zt = tg
        t1 = A._box((xt, -wt / 2, zt - 1.8), (x0 + 9, wt / 2, zt))
        t2 = common(A._box((x0 + 0.6, -wt / 2, zt - 0.6), (x0 + 9, wt / 2, F.top(x0 + 5) + 20)), F.loft(max(0, x0 - 3), x0 + 14, 0.35))    # calza paralela a la piel
        q = _keep_main(fuse(lid, [_keep_main(fuse(t1, [t2]))]))
        ribs = _tongue_ribs(F, dome, x0, x1, z, wt, zt, wc) if x1 - xt <= d["print"]["bed"][2] else []      # (si no cabe de pie, se imprime tumbada y no hacen falta)
        if ribs:
            r = _keep_main(fuse(q, ribs))
            q = r if _good(r) and len(r.solids()) == 1 and 0 < _vol(r) - _vol(q) < 1500 else q
        if _good(q) and len(q.solids()) == 1 and _mesh_error(fine_mesh(q)) < 0.02 * q.area + 20:
            lid = q
    return lid


def _shift_dome(dome, dy):
    if not dy:
        return dome
    q = copy.copy(dome)
    q.w = dome.w + 2 * dy
    return q


def _cockpit_tools(d, F, ck):
    """(hueco, borde en relieve) de la cabina abierta."""
    zlo = min(F.z_at(X, ck["w"] / 2 * 0.98) for X in (ck["x0"], ck["cx"], ck["x0"] + ck["len"])) - 5
    top = F.H * 2
    P = ell2(ck["cx"], 0, ck["len"] / 2, ck["w"] / 2, 2.6, 44)
    Q = ell2(ck["cx"], 0, ck["len"] / 2 + 2.5, ck["w"] / 2 + 2.5, 2.6, 44)
    hole = prism(P, "z", zlo, top)
    a, b = ck["x0"] - 4, ck["x0"] + ck["len"] + 4
    rim = common(prism(Q, "z", zlo + 1, top), cut(F.loft(a, b, -2.0), [F.loft(a - 0.5, b + 0.5, 0.35)]))
    return hole, cut(rim, [prism(P, "z", zlo - 5, top + 5)])


def _headrest(d, F, ck):
    x, ln, w, h = ck["head"]
    dome = Dome(F, "headrest", x, ln, w, h)
    zlo = min(dome.z_base_min(), min(F.top(X) for X in (x, x + ln))) - 3
    s = _keep_main(cut(dome.loft(x, x + ln, zlo), [F.loft(max(x - 2, 0), min(x + ln + 2, F.Ln), -0.05)]), 0.2)
    return s, dome


def _windscreen(d, F, ck):
    """Parabrisas: lámina curva de 1,2 mm inclinada hacia atrás, con una pestaña que entra en una ranura del lomo."""
    x0, w, h = ck["x0"], ck["w"], ck["h"]
    zt = F.top(x0) + h
    zb = F.z_at(x0, 0.46 * w) - 2
    ax, ay, xc = 0.36 * w, 0.46 * w, x0 + 0.10 * ck["len"]
    ph = np.linspace(-0.42 * np.pi, 0.42 * np.pi, 17)

    def arc(z, off):
        u = (z - F.top(x0)) / h
        k = 1 - 0.18 * max(u, -0.4)
        cx = xc + 0.55 * h * u
        out = np.c_[cx - (ax * k) * np.cos(ph), (ay * k) * np.sin(ph), np.full(len(ph), z)]
        inn = np.c_[cx - (ax * k - 1.2) * np.cos(ph), (ay * k - 1.2) * np.sin(ph), np.full(len(ph), z)]
        return np.vstack([out, inn[::-1]])
    plate = A._loft([arc(z, 0) for z in (zb, zt)])
    body = F.loft(max(0, x0 - ax - 8), x0 + ck["len"], -0.05)
    plate = _keep_main(cut(plate, [body]), 0.2)
    xt = xc - ax                                                # pestaña central
    z0 = F.top(xt)
    tab = A._box((xt - 0.05, -5, z0 - 4), (xt + 1.25, 5, z0 + 2.0))
    piece = _keep_main(fuse(plate, [tab]))
    c = d["print"]["clear"]
    slot = A._box((xt - 0.05 - c, -5 - c, z0 - 6), (xt + 1.25 + c, 5 + c, z0 + 3))
    return piece, slot


def fuselage_pieces(d, F, seats, warns):
    """Piezas del fuselaje v3 (sustituye a aircraft._fuselage_pieces): trozos huecos con sus juntas, tapas y cabina."""
    if not getattr(F, "v3", False):
        return A._fuselage_pieces(d, F, seats, warns)
    if F.kind == "profile":
        return _profile_pieces(d, F, seats, warns)
    f, pr = d["fuselage"], d["print"]
    seats = smooth_seats(d, F, seats)
    joint, clear, Lt, pin_d = pr["joint"], pr["clear"], pr["tenon_len"], pr["pin_d"]
    wall, L = f["wall"], F.Ln
    fw_nose, fw_tail = not F.closed_nose and not F.mouth, F.rear_fw
    edf = edf_data(d, F)
    st = [0.0] + list(d["cuts"]["fuselage"]) + [L]
    n = len(st) - 1
    cowl = f["cowl"]["kind"] != "none" and fw_nose
    v0 = max(3.0, wall) if fw_nose else -1.0 if F.mouth else 1.5
    boom = f.get("boom") if F.kind == "pod_boom" else None
    v1 = L - 3.0 if fw_tail else (L + 1.0 if edf else (L - 12.0 if boom else L - wall))
    J, bands = {}, []
    for i in range(1, n):
        Xc = st[i]
        a = min(F.ab(Xc - Lt)[0], F.ab(Xc + Lt)[0])
        b = min(F.ab(Xc - Lt)[1], F.ab(Xc + Lt)[1])
        jt = joint
        if jt == "tenon" and min(a, b) - (wall + clear + 2.0) < 4.0:
            warns.append(f"Fuselaje: en el corte a {Xc:.0f} mm no cabe el manguito: se usan pasadores.")
            jt = "pins"
        if jt == "pins" and min(a, b) - (wall + pin_d + 2.4) < 4.0:
            warns.append(f"Fuselaje: en el corte a {Xc:.0f} mm no caben pasadores: esa junta solo se pega.")
            jt = "none"
        J[i] = jt
        if jt == "pins":
            bands.append((Xc, pin_d + 2.4, Lt + 3.0))
        elif jt == "none":
            bands.append((Xc, 3.0, 5.0))
    lip_t = COWL_WALL + clear + 1.6                             # rebaje del carenado: la piel se engrosa por dentro
    bx = list(bands) + ([(0.0, max(0.0, lip_t + 0.4 - wall), COWL_LIP + 1.5)] if cowl else [])
    if F.mouth:                                                 # labio de la boca: la piel, tres veces más gruesa
        bx.append((0.0, LIP_T - wall, 5.0))

    def off_fn(X):
        o = 0.0
        for Xc, tr, lc in bx:
            dx = abs(X - Xc)
            o = max(o, tr if dx <= lc else max(0.0, tr - (dx - lc)))
        return wall + o
    extra = [x for Xc, tr, lc in bx for x in (Xc - lc - tr, Xc - lc, Xc + lc, Xc + lc + tr) if 0 < x < L]
    front = v0 if F.closed_nose else None
    rear = v1 if F._tl else None
    E = lambda X, o: (float(X), F.eroded(X, o)[0])
    o2, o3, tap = wall + clear, wall + clear + 2.0, 2.6

    def inner(a, b):
        """Cadena del hueco interior entre a y b: lisa en lo posible; recta por tramos junto a los engrosados de las juntas."""
        lo, hi = max(a, v0), min(b, v1, L)
        zones = [(Xc - lc - tr - 0.5, Xc + lc + tr + 0.5, True) for Xc, tr, lc in bx]          # engrosados: recto por tramos
        if front is not None:                                                                   # puntas cerradas: liso, con cono interior
            zones.append((0.0, v0 + min(0.6 * max(F.W, F.H) + 8, 0.45 * L), False))
        if rear is not None:
            zones.append((v1 - min(0.6 * max(F.W, F.H) + 8, 0.45 * L), L, False))
        if F.mouth and a == 0.0:                                # por dentro, el labio también va redondeado
            first = ([(0.0, F.eroded(0.0, 1.9)[0]), (0.5, F.eroded(0.5, 2.2)[0]), (1.2, F.eroded(1.2, LIP_T)[0])], True)
            lo = 1.2
        else:
            first = None
        marks = sorted({lo, hi} | {round(min(max(v, lo), hi), 3) for z in zones for v in z[:2]})
        marks = [m for k, m in enumerate(marks) if m in (lo, hi) or (m - lo > 0.8 and hi - m > 0.8 and m - marks[k - 1] > 0.8)]
        out = [first] if first else []
        for p, q in zip(marks[:-1], marks[1:]):
            z = [z for z in zones if z[0] - 0.01 <= (p + q) / 2 <= z[1] + 0.01]
            if z:
                ruled = any(k[2] for k in z)
                Xs = F.stations(p, q, extra) if ruled else F.smooth_stations(p, q)
                out.append(([(x, _cone_p(F, x, off_fn(x), front, rear)) for x in Xs], ruled))
            else:
                out += F.chain(p, q, wall)
        return out

    def shell(a, b, male=False, lip=False):
        """Trozo hueco de a a b, sin booleanas: piel, hueco, manguito macho y rebaje del carenado."""
        if lip:
            t = COWL_WALL + clear
            out = [([E(X, t) for X in F.smooth_stations(a, COWL_LIP + 0.2)], False)] + F.chain(COWL_LIP + 0.2, b)
        elif F.mouth and a == 0.0:                              # labio redondeado de 2 mm: se imprime de pie sobre su corona plana
            out = [([E(X, o) for X, o in ((0.0, 0.7), (0.4, 0.3), (1.0, 0.1), (2.0, 0.0))], True)] + F.chain(2.0, b)
        else:
            out = F.chain(a, b)
        if male:
            out.append(([E(b, o2), E(b + Lt / 2, o2), E(b + Lt - 1, o2), E(b + Lt, o2 + 0.8)], True))
            c = b - Lt - tap
            inn = inner(a, c)
            inn.append(([inn[-1][0][-1], E(b - Lt, o3)], True))
            inn.append(([E(X, o3) for X in F.smooth_stations(b - Lt, b + Lt)], False))
        else:
            inn = inner(a, b)
        s = chain_solid(F, out, inn)
        if _good(s) and abs(_vol(s) - s.want_m3d) < 0.04 * s.want_m3d + 200:
            return s
        body = F.loft(a, b)                                     # plan B: con booleanas
        if male:
            body = fuse(body, [F.solid_p(out[-1][0], True)])
        return cut(body, [F.solid_p([(X, p) for X, p in rows], r) for rows, r in inn])

    hs = _hatches(d, F, v0, v1, st, wall, clear, Lt, warns)
    can = _canopy_data(d, F, wall, clear, st, Lt)
    lids = hs + ([can] if can else [])
    ck = cockpit(d, F)
    # cortafuegos
    fw_holes = []
    e = d["engines"]
    if fw_nose:
        zt = F.zc(0.0)
        a0, b0 = F.ab(0.0)
        if _mount(e["pattern"]) / 2 > min(a0, b0) + 0.05:
            warns.append(f"Cortafuegos: la bancada {e['pattern']} no cabe en el morro ({2 * a0:.0f}×{2 * b0:.0f} mm).")
        fw_holes = screw_holes(e["pattern"], -1, v0 + 1, 0, zt, f["firewall"]["shaft"])
    tail_holes = screw_holes(e["pattern"], v1 - 1, L + 1, 0, F.zc(L), f["firewall"]["shaft"]) if fw_tail else []

    def sleeve(Xc):
        """El manguito suelto (sólo para la vista «Juntas»)."""
        return chain_solid(F, [([E(Xc - Lt, wall), E(Xc, wall)], True), ([E(Xc, o2), E(Xc + Lt - 1, o2), E(Xc + Lt, o2 + 0.8)], True)],
                           [([E(Xc - Lt, o3), E(Xc, o3), E(Xc + Lt, o3)], True)])

    def fus_pins(Xc, tr):
        out = []
        for ang in (45, 135, 225, 315, 0, 180, 90, 270):
            phi = math.radians(ang)
            a, b = F.ring_point(Xc - Lt, wall + tr / 2, phi), F.ring_point(Xc + Lt, wall + tr / 2, phi)
            cyl = A._cyl(a, b, (pin_d + clear) / 2)
            m = F.ring_point(Xc, wall + tr / 2, phi)
            if any(h["x0"] - 3 < Xc < h["x1"] + 3 and (m[2] - h["z"]) * (1 if h["up"] else -1) > -pin_d for h in lids):
                continue
            if any(A._bb_overlap(cyl, s, 1.0) for s in seats):
                continue
            out.append(cyl)
            if len(out) == 4:
                break
        return out
    pins = {i: fus_pins(st[i], next(tr for Xc, tr, lc in bands if Xc == st[i])) for i in J if J[i] == "pins"}
    for i in list(pins):
        if len(pins[i]) < 2:
            warns.append(f"Fuselaje: en el corte a {st[i]:.0f} mm solo caben {len(pins[i])} pasadores.")
    names = A._seg_names("Fuselaje", n)
    if F.kind in ("pod_boom", "twin_boom"):
        names = ["Góndola"] if n == 1 else [f"Góndola {i + 1}" for i in range(n)]
    if n > 1:
        names[0] = names[0].split(" (")[0] + " (morro)"
        names[-1] = names[-1].split(" (")[0] + (" (detrás)" if F.kind in ("pod_boom", "twin_boom") else " (cola)")
    fxh = next((h for h in hs if h["id"] == "hatch"), None)
    fx = {"type": "fus", "F": F, "J": J, "bands": bands, "pins": pins, "st": st, "n": n, "wall": wall, "v0": v0, "fw_holes": fw_holes,
          "fw_on": fw_nose, "Lt": Lt, "clear": clear, "hatch": fxh}
    ck_tools = _cockpit_tools(d, F, ck) if ck else None
    ws_slot = _windscreen(d, F, ck)[1] if ck else None
    tg = _tongue(d, F, can, wall, clear) if can else None      # paso para la lengüeta de la cabina en el engrosado de una junta de pasadores
    if tg and not any(tg[0] - lc - tr < Xc < can["x0"] + lc + tr for Xc, tr, lc in bands if J[st.index(Xc)] == "pins"):
        tg = None
    tg_slot = A._box((tg[0] - 0.6, -tg[1] / 2 - clear, tg[2] - 1.8 - 8), (can["x0"] + 0.5, tg[1] / 2 + clear, tg[2] + clear)) if tg else None
    pieces = []
    for i in range(n):
        if not A._want(i):
            continue
        X0, X1 = st[i], st[i + 1]
        box = A._box((X0, -BIG, -BIG), (X1, BIG, BIG))
        adds, notes = [], []
        male = i < n - 1 and J[i + 1] == "tenon"
        slv = sleeve(X1) if male else None
        shape = shell(X0, X1, male, cowl and i == 0)
        if i == n - 1 and boom:                                 # casquillo del tubo de cola
            zb, r = F.zc(L), (boom["d"] + clear) / 2
            ls = min(55.0, 0.8 * (X1 - X0))
            tube = A._cyl((L - ls, 0, zb), (L - 1, 0, zb), r + 2.0)
            web = F.loft(L - ls, L - ls + 2.4, wall - 0.3)
            adds.append(_keep_main(fuse(tube, [web])))
            notes.append(f"Lleva dentro el casquillo del tubo de cola: mete el tubo Ø{boom['d']:g} unos {ls - 3:.0f} mm con epoxi.")
        if edf and X0 <= edf["x"] - 1.5 < X1:                   # asiento de la turbina
            xs0 = max(edf["x"] - 3, X0)
            plate = F.loft(xs0, edf["x"], wall - 0.3)
            hole = [A._cyl((xs0 - 1, 0, edf["z"]), (edf["x"] + 1, 0, edf["z"]), edf["D"] / 2 + 0.5)]
            rs = (edf["D"] / 2 + 5.0) * math.sqrt(0.5)
            hole += [A._cyl((xs0 - 1, sy * rs, edf["z"] + sz * rs), (edf["x"] + 1, sy * rs, edf["z"] + sz * rs), 1.3) for sy in (1, -1) for sz in (1, -1)]
            adds.append(_keep_main(cut(plate, hole)))
            notes.append("Lleva el asiento de la turbina: 4 tornillos M3 × 8 a la chapa impresa.")
        pre = [h["open"] for h in lids if h["x0"] < X1 + Lt + 1 and h["x1"] > X0]
        shape = fuse(shape, adds)
        if ck and ck["x0"] - 4 < X1 and ck["x0"] + ck["len"] + 4 > X0:
            rim = common(ck_tools[1], box)
            if _vol(rim) > 1:
                shape = fuse(shape, [rim])
            pre.append(ck_tools[0])
        shape = _keep_main(cut(shape, pre), 0.05)
        lp = []
        for h in lids:
            for p, q, l in h["lips"]:
                if X0 < p and q < X1:
                    lp += [l, l.mirror(Plane.XZ)]
        if lp:
            shape = fuse(shape, lp)
        tools = []
        if i == 0:
            tools += fw_holes
            if cowl:                                            # tornillos del carenado
                tools += [_radial_hole(F, 4.0, a, 0.85, 7.0) for a in (45, 135, 225, 315)]
        if i == n - 1:
            tools += tail_holes
            if boom:
                tools.append(A._cyl((L - min(55.0, 0.8 * (X1 - X0)) + 2.0, 0, F.zc(L)), (L + 2, 0, F.zc(L)), (boom["d"] + clear) / 2))
                tools.append(A._cyl((L - min(55.0, 0.8 * (X1 - X0)) - 1, 0, F.zc(L)), (L - 5, 0, F.zc(L)), boom["d"] / 2 - 1.5))
        if edf and not edf.get("mouth"):
            wt = _intake_window(F, edf)
            tools += [wt, wt.mirror(Plane.XZ)]
        if ws_slot is not None:
            tools.append(ws_slot)
        if tg_slot is not None:
            tools.append(tg_slot)
        for k in (i, i + 1):
            tools += pins.get(k, [])

        def done(seats_, shape=shape, tools=tools, X0=X0, X1=X1):
            q = engrave(_keep_main(cut(shape, list(seats_) + tools), 0.05), _window_tools(d, F, X0, X1))
            return A._drop_crumbs(q, 0.12)[0] if len(q.solids()) > 1 else q      # la cama de un ala deja a veces una tira del techo suelta
        shape, nt, vt = A.ties(done, seats, F, wall, shape, -1 if i == 0 and F.closed_nose else 1)
        bases = [(-1, 0, 0)] if not (i == 0 and F.closed_nose) else [(1, 0, 0), (-1, 0, 0)]
        pc = A._piece(f"fus_{i + 1}", names[i], "fuselage", shape, bases, (40 * i, 0, 0), solid_mode=False, seg=i, fx=fx, span=(X0, X1), sleeve=slv,
                      fallback=False)
        if i == 0 and F.closed_nose:
            pc["orient_text"] = "De pie, con el morro hacia arriba (sin soportes; pon un borde «brim»)"
        if notes:
            pc["notes"] = notes
        pieces.append(A.tie_note(pc, nt, vt))
    slot = n
    bx = [q for q in bx if J.get(st.index(q[0])) != "pins"]     # la tapa no lleva pasadores: sin su engrosado, que pisaba los labios del cuerpo
    for h in hs:
        if A._want(slot):
            x0, x1 = h["x0"], h["x1"]
            lid = shell(x0, x1)
            lid = engrave(cut(_keep_main(common(lid, h["lid"])), list(seats)), _window_tools(d, F, x0, x1))
            k = max(i for i in range(n) if st[i] <= x0)
            s = 1 if h["up"] else -1
            pc = A._piece(h["id"], h["name"], "hatch", _keep_main(lid), [(-1, 0, 0), (1, 0, 0), (0, 0, s)], (40 * k, 0, 45 * s), solid_mode=False, fallback=True,
                          fx=fx if h["id"] == "hatch" else None, span=(x0, x1))
            pc["wall"] = wall
            pc["orient_text"] = "De pie sobre uno de sus extremos (sin soportes)"
            if h["id"] == "hatch_edf":
                pc["notes"] = ["Se apoya en los labios de la panza: sujétala con cinta o 4 imanes de 6×2 mm. Por aquí entra la turbina."]
            pieces.append(pc)
        slot += 1
    if can:
        if A._want(slot):
            lid = _canopy_lid(d, F, can, wall, clear)
            lid = _keep_main(cut(lid, list(seats)))
            k = max(i for i in range(n) if st[i] <= can["x0"])
            hatch = f["canopy"]["hatch"]
            pc = A._piece("canopy", "Cabina" + (" (tapa de batería)" if hatch else ""), "canopy", lid, [(1, 0, 0), (-1, 0, 0)], (40 * k, 0, 55),
                          solid_mode=False, fallback=True, span=(can["x0"], can["x1"]))
            pc["wall"] = max(wall, 1.0)
            pc["orient_text"] = "De pie sobre el extremo trasero (sin soportes; borde «brim» de 5 mm)"
            pc["notes"] = [("Es la tapa de la batería: mete la lengüeta delantera bajo la piel y sujeta detrás con un imán de 6×2 mm o cinta."
                            if hatch else "Se apoya en los labios del fuselaje y se pega."), "Queda bonita en filamento transparente o pintada de negro brillante."]
            pc["joints"] = [{"with_id": f"fus_{k + 1}", "kind": "labio y lengüeta", "at": f"X = {can['x0']:.0f}–{can['x1']:.0f} mm", "len": None, "clear": clear}]
            pieces.append(pc)
        slot += 1
    if ck:
        if A._want(slot):
            hr, _ = _headrest(d, F, ck)
            hr = _keep_main(cut(hr, list(seats)))
            pc = A._piece("headrest", "Apoyacabezas", "canopy", hr, [(-1, 0, 0)], (0, 0, 60), solid_mode=True, fallback=True)
            pc["notes"] = ["Se pega sobre el lomo, justo detrás de la cabina."]
            pc["joints"] = [{"with_id": "fus_1", "kind": "superficie de pegado", "at": f"X = {ck['head'][0]:.0f} mm", "len": None, "clear": 0.05}]
            pieces.append(pc)
            scr, _ = _windscreen(d, F, ck)
            # con el ala alta o de gaviota el parabrisas puede rozarla, aunque el ala no llegue a tocar el fuselaje
            near = [q for s_ in wings_of(A.surfaces(d)) for q in s_.seats(min(s_.L, F.W), clear)]
            scr = _keep_main(cut(scr, near))
            pc = A._piece("windscreen", "Parabrisas", "canopy", scr, [(0, 0, 1)], (-15, 0, 60), solid_mode=False, fallback=True)
            pc["wall"] = 1.2
            pc["orient_text"] = "Boca abajo, sobre el borde de arriba"
            pc["notes"] = ["Mejor en filamento transparente. Su pestaña entra en la ranura del lomo; pégalo con una gota de cianoacrilato."]
            pieces.append(pc)
        slot += 1
    for p in pieces:
        fine_mesh(p["shape"])
    return pieces, {"joints": [J[i] for i in range(1, n)], "hatch_z": fxh["z"] if fxh else None}


def _foil_wire(P):
    """Perfil (polígono TE → extradós → LE → intradós) como dos curvas lisas + el borde de fuga."""
    P = np.asarray(P, float)
    n = len(P)
    k = n // 2
    i = int(np.argmin(((P - P[0]) ** 2).sum(1) * -1))           # el punto más lejano del borde de fuga = borde de ataque
    k = i if n // 4 < i < 3 * n // 4 else k
    up, lo = P[:k + 1].copy(), np.vstack([P[k:], P[:1]])
    n = up[1] - lo[-2]                                          # borde de fuga romo (0,6 mm): una punta afilada en la piel de otra pieza
    n = n / max(np.linalg.norm(n), 1e-9)                        # hacía que OCC teselara mal toda esa cara
    up[0], lo[-1] = up[0] + 0.3 * n, lo[-1] - 0.3 * n

    def thin(Q):
        idx = np.unique(np.r_[np.linspace(0, len(Q) - 1, 40).round().astype(int)])
        return [tuple(map(float, Q[j])) for j in idx]
    return Wire([Edge.make_spline(thin(up)), Edge.make_spline(thin(lo)), Edge.make_line(tuple(map(float, lo[-1])), tuple(map(float, up[0])))])


def smooth_seats(d, F, seats):
    """Cambia los asientos poligonales de las superficies por otros iguales de caras lisas (la booleana baja de ~5 s a ~0,5 s)."""
    try:
        S = A.surfaces(d)
    except Exception:
        return seats
    out = list(seats)
    boxes = [_bb(s) for s in out]
    for s in S.values():
        for side in (1, -1):
            for k, (lo, hi) in enumerate(boxes):
                if getattr(out[k], "smooth_m3d", False) or len(out[k].faces()) < 60:
                    continue
                q = _smooth_seat(s, out[k], lo, hi, side)
                if q is not None:
                    q.smooth_m3d = True
                    out[k] = q
    return out


def _smooth_seat(s, old, lo, hi, side):
    """Versión lisa del asiento `old` si es de la superficie s: se reconstruye con sus mismas secciones (vértices)."""
    V = np.array([(v.X, v.Y, v.Z) for v in (w.center() for w in old.vertices())])
    if len(V) < 100:
        return None
    flat = V if side > 0 else V * np.array([1, -1, 1.0])
    flat = s.to_flat(flat)
    c = flat[:, 2] if s.vert else flat[:, 1]
    lv = np.unique(np.round(c, 3))
    keep = [lv[0]]
    for v in lv[1:]:
        if v - keep[-1] > 0.05:
            keep.append(v)
    if not 2 <= len(keep) <= 6:
        return None
    n = int(np.sum(np.abs(c - keep[0]) < 0.05))
    if n < 60 or any(int(np.sum(np.abs(c - v) < 0.05)) != n for v in keep):
        return None
    base = s.outline(0.0, 0.0)
    if n != len(base):
        return None
    # holgura con que se hizo: la que reproduce la sección
    ws = []
    for v in keep:
        P = flat[np.abs(c - v) < 0.05]
        t = max(v - s.z0, 0.0) / s.L if s.vert else abs(v) / s.L
        best = None
        for off in (d_off for d_off in (0.2, 0.0, 0.1, 0.15, 0.25, 0.3, 0.4, 0.5)):
            Q = s.place(t, s.outline(t, off))
            if abs(Q[:, 0].min() - P[:, 0].min()) < 0.02 and abs(Q[:, 0].max() - P[:, 0].max()) < 0.02:
                best = Q
                break
        if best is None:
            return None
        Q = best.copy()
        Q[:, 2 if s.vert else 1] = v
        W = s.to_world(Q)
        ws.append(_foil_wire(W if side > 0 else W * np.array([1, -1, 1.0])))
    try:
        r = Solid.loft(ws, ruled=True)
        return r if r.is_valid and abs(r.volume - old.volume) < 0.02 * old.volume else None
    except Exception:
        return None


def fuselage_slots(d):
    """Cuántas piezas (slots de aircraft._want) tiene el fuselaje: trozos + tapas + cabina."""
    f = d["fuselage"]
    c = f.get("canopy") or {}
    return len(d["cuts"]["fuselage"]) + 1 + (1 if f["hatch"]["on"] else 0) + (1 if (d.get("engines") or {}).get("layout") == "edf" else 0) + \
        (1 if c.get("on") and c.get("kind") not in ("cabin", "airliner") else 0)


def split(name, d):
    if name == "fuselage":
        return max(1, min(fuselage_slots(d), 8))
    return {"nacelle": 2, "float": 2}.get(name, 1)


def _radial_hole(F, X, ang, r, depth):
    """Agujero radial (tornillo del carenado) en la estación X, a `ang` grados."""
    phi = math.radians(ang)
    p, c = np.array(F.ring_point(X, 0, phi)), np.array([X, 0, F.zc(X)])
    u = (p - c) / np.linalg.norm(p - c)
    return A._cyl(p + 6 * u, p - depth * u, r)


# ----------------------------------------------------------------------------------------------------------- perfil plano (3D)
def _profile_pieces(d, F, seats, warns):
    """Fuselaje de tabla: silueta maciza aligerada con triángulos, a media madera en los cortes, y bancada de motor en U."""
    pr = d["print"]
    clear, Lt = pr["clear"], pr["tenon_len"]
    W, L = F.W, F.Ln
    st = [0.0] + list(d["cuts"]["fuselage"]) + [L]
    n = len(st) - 1
    sb = [_bb(s) for s in seats]
    motor = not F.closed_nose
    x0 = 34.0 if motor else 22.0
    # triángulos de aligerado, alternando arriba / abajo como una viga
    tris, x, k = [], x0, 0
    while x < L - 40:
        ht = F.top(x) - F.bot(x)
        cell = float(np.clip(0.75 * ht, 26, 75))
        xb = min(x + cell, L - 16)
        for p, q in [(x, xb)]:
            m = 7.5
            T = lambda X: F.top(X) - m
            B = lambda X: F.bot(X) + m
            mid = (p + q) / 2
            tri = [(p, B(p)), (q, B(q)), (mid, T(mid))] if k % 2 == 0 else [(p, T(p)), (mid, B(mid)), (q, T(q))]
            tri = _inset(np.array(tri), 1.5)
            if tri is None:
                continue
            lo, hi = tri.min(0), tri.max(0)
            if any(abs((lo[0] + hi[0]) / 2 - c) < Lt + 6 + (hi[0] - lo[0]) / 2 for c in st[1:-1]):
                continue
            if any(b[0][0] - 7 < hi[0] and b[1][0] + 7 > lo[0] and b[0][2] - 7 < hi[1] and b[1][2] + 7 > lo[1] for b in sb):
                h2 = _clip_tri(p, p + 0.62 * cell + 1.0, F, sb, m)                  # el asiento del ala parte la tabla: hueco sólo donde queda sitio
                tris += [h for h in h2 if h is not None]
                continue
            tris.append(tri)
        x += cell * 0.62
        k += 1
    holes = [prism(t, "y", -W, W) for t in tris if t is not None]
    names = A._seg_names("Fuselaje", n)
    if n > 1:
        names[0], names[-1] = "Fuselaje 1 (morro)", f"Fuselaje {n} (cola)"
    zf = F.zc(0.0)
    bolts = [A._cyl((X, -W, zf + dz), (X, W, zf + dz), 1.6) for X, dz in ((10, 8), (10, -8), (24, 0))] if motor else []
    pieces = []
    for i in range(n):
        if not A._want(i):
            continue
        X0, X1 = st[i], st[i + 1]
        a, b = X0 - (Lt if i else 0), X1 + (Lt if i < n - 1 else 0)
        s = A._loft([F.sec(X) for X in F.stations(a, b)])
        tools = []
        side = -1 if i % 2 == 0 else 1                          # mitad que conserva en las medias maderas (alterna: así no hay voladizos)
        ya, yb = (-W, clear / 2) if side > 0 else (-clear / 2, W)
        if i:
            tools.append(A._box((a - 1, ya, -BIG), (X0 + Lt, yb, BIG)))
        if i < n - 1:
            tools.append(A._box((X1 - Lt, ya, -BIG), (b + 1, yb, BIG)))
        tools += list(seats) + [h for h in holes if A._bb_overlap(s, h)] + (bolts if i == 0 else [])
        s = _keep_main(cut(s, tools))
        pc = A._piece(f"fus_{i + 1}", names[i], "fuselage", s, [(0, side, 0), (0, -side, 0)], (40 * i, 0, 0), solid_mode=True, fallback=True, span=(X0, X1), seg=i)
        pc["orient_text"] = "Tumbada de lado, plana sobre la cama (sin soportes)"
        pc["notes"] = ["Tabla maciza aligerada: 2 perímetros y 15 % de relleno; mejor aún en LW-PLA."] + \
                      ([f"Los trozos se solapan {2 * Lt:g} mm a media madera: pégalos con epoxi sobre una mesa plana."] if n > 1 else [])
        pieces.append(pc)
    if motor and A._want(n):
        m = _mount(d["engines"]["pattern"])
        g = W / 2 + clear / 2
        plate = A._box((-3.2, -m / 2, zf - m / 2), (-0.1, m / 2, zf + m / 2))
        cheeks = [prism(np.array([(-0.2, zf - m / 2), (30, zf - 9), (30, zf + 9), (-0.2, zf + m / 2)]), "y", s * g, s * (g + 3.2)) for s in (1, -1)]
        q = fuse(plate, cheeks)
        q = cut(q, screw_holes(d["engines"]["pattern"], -5, 2, 0, zf, d["fuselage"]["firewall"]["shaft"]) + bolts)
        pc = A._piece("motor_mount", "Bancada del motor", "cowl", _keep_main(q), [(-1, 0, 0)], (-35, 0, 0), solid_mode=True, fallback=True)
        pc["notes"] = ["Abraza el morro de la tabla: 3 tornillos M3 × 25 con tuerca y un poco de epoxi."]
        pc["orient_text"] = "De pie sobre la cara del motor (sin soportes)"
        pieces.append(pc)
    return pieces, {"joints": ["lap"] * (n - 1), "hatch_z": None}


def _inset(P, r):
    """Triángulo metido r mm hacia dentro y con las puntas matadas; None si queda muy pequeño."""
    c = P.mean(0)
    area = 0.5 * abs(np.cross(P[1] - P[0], P[2] - P[0]))
    per = sum(np.linalg.norm(P[k] - P[k - 1]) for k in range(3))
    rin = 2 * area / max(per, 1e-9)
    k = 1 - (r + 2.5) / max(rin, 1e-6)
    if k < 0.3:
        return None
    Q = c + (P - c) * k
    out = []
    for i in range(3):
        a, b, e = Q[i], Q[i - 1], Q[(i + 1) % 3]
        for t in (b, e):
            u = (t - a) / np.linalg.norm(t - a)
            out.append(a + u * min(3.0, 0.2 * np.linalg.norm(t - a)))
    return np.array(out)


def _clip_tri(p, q, F, sb, m):
    """Huecos rectangulares por encima y por debajo de un asiento de ala que cruza la tabla."""
    out = []
    for up in (True, False):
        zs = [b[1][2] if up else b[0][2] for b in sb if b[0][0] - 7 < q and b[1][0] + 7 > p]
        if not zs:
            continue
        x0, x1 = p + 4, q - 4
        if up:
            z0, z1 = max(zs) + 8, min(F.top(x0), F.top(x1)) - m
        else:
            z0, z1 = max(F.bot(x0), F.bot(x1)) + m, min(zs) - 8
        if z1 - z0 > 9 and x1 - x0 > 9:
            c = 2.5
            out.append(np.array([(x0 + c, z0), (x1 - c, z0), (x1, z0 + c), (x1, z1 - c), (x1 - c, z1), (x0 + c, z1), (x0, z1 - c), (x0, z0 + c)]))
    return out


# ----------------------------------------------------------------------------------------------------------- cuerpos auxiliares
class TabBody(BodyFus):
    """Cuerpo suelto (góndola, carenado, flotador, gota) con la maquinaria de BodyFus: fn(X local) → filas (a, zm, ht, hb, nt, nb)."""

    def __init__(self, Ln, fn, W, H, steps=()):
        self.Ln, self.fn, self.W, self.H, self.steps = float(Ln), fn, W, H, list(steps)
        self._xs, self.kind, self.n = None, "", 2.0

    def prof(self, X):
        return self.fn(np.clip(np.atleast_1d(np.asarray(X, float)), 0, self.Ln))


def round_body(Ln, D, tab):
    """Cuerpo de sección circular: tabla [u, r, dz] (fracciones de D/2 y D)."""
    q = Pchip([r[0] for r in tab], [r[1:] for r in tab])

    def fn(X):
        v = q(X / Ln)
        r = np.maximum(v[:, 0] * D / 2, 0.6)
        return np.column_stack([r, v[:, 1] * D, r, r, np.full(len(X), 2.0), np.full(len(X), 2.0)])
    return TabBody(Ln, fn, D, D)


def foil_solid(s, s0, s1, off=0.0):
    """Tramo de ala o cola entre las estaciones s0 y s1 (lado derecho, mundo) engordado `off`, con caras lisas."""
    lo, hi = max(min(s0, s1), -60.0), min(max(s0, s1), s.L + 1.0)
    ss = s.ss(lo, hi)
    ws = [_foil_wire(s.to_world(s.place(v / s.L, s.outline(v / s.L, off)))) for v in ss]
    parts = []
    for a, b in zip(ws[:-1], ws[1:]):
        q = Solid.loft([a, b], ruled=True)
        parts.append(q)
    r = fuse(parts[0], parts[1:]) if len(parts) > 1 else parts[0]
    return r if _good(r) else s.wsolid(lo, hi, off)


def foil_both(s, ext, off=0.0):
    """Las dos semialas (o la única deriva) hasta la estación ext, en mundo."""
    r = foil_solid(s, 0.0, ext, off)
    if s.sides == 1:
        return [r]
    return [r, r.mirror(Plane.XZ)]


def surf_z(s, X, y, side):
    """Altura de la piel de un ala en el punto (X, y) del mundo: side −1 intradós, +1 extradós, 0 media. None si X cae fuera de la cuerda."""
    st = min(max(s.station_at(abs(y)), 0.0), s.L)
    t = st / s.L
    a, b = s.wpoint(t, 0.0)[0], s.wpoint(t, 1.0)[0]
    fr = (X - a) / max(b - a, 1e-6)
    if fr < -0.001 or fr > 1.001:
        return None
    return float(s.wpoint(t, min(max(fr, 0.0), 1.0), side)[2])


def wings_of(surfs):
    return [s for k, s in surfs.items() if k in ("wing", "wing2", "wing3")]


def _wall(d):
    return max(0.8, d["fuselage"]["wall"])


def _pc(pid, name, group, shape, bases, explode, notes=(), orient=None, wall=None, joints=(), solid=False, fallback=True):
    p = A._piece(pid, name, group, shape, bases, explode, solid_mode=solid, fallback=fallback)
    fine_mesh(p["shape"])
    if notes:
        p["notes"] = list(notes)
    if orient:
        p["orient_text"] = orient
    if wall:
        p["wall"] = wall
    if joints:
        p["joints"] = list(joints)
    return p


def _pair(p, right="derech", left="izquierd"):
    """[pieza derecha, su espejo]: ids _R → _L y nombres derecho/a → izquierdo/a."""
    q = A._mirror_piece(p, p["id"].replace("_R", "_L"), p["name"].replace(right, left))
    if getattr(A._JOBCTX, "job", None) is None:                 # en /build la izquierda espeja la malla de la derecha
        fine_mesh(q["shape"])
    return [p, q]


def _jn(wid, kind, at, ln=None, clear=None):
    return {"with_id": wid, "kind": kind, "at": at, "len": ln, "clear": clear}


# ----------------------------------------------------------------------------------------------------------- carenado del motor
def nose_motor(d, F):
    """Motor del morro o empujador: {'face','dir','z','prop_x'} o None."""
    e = d.get("engines") or {}
    if F is None or not d["fuselage"]["firewall"]["on"] or e.get("layout") not in ("nose", "pusher"):
        return None
    if e["layout"] == "nose":
        c = d["fuselage"].get("cowl") or {}
        ln = max(e["motor_len"], c.get("len", 0) if c.get("kind", "none") != "none" else 0)
        off = 3.2 if F.kind == "profile" else 0.0
        return {"face": -off, "dir": -1, "y": 0.0, "z": F.zc(0.0), "prop_x": -(ln + 5.0 + off)}
    return {"face": F.Ln, "dir": 1, "y": 0.0, "z": F.zc(F.Ln), "prop_x": F.Ln + e["motor_len"] + 5.0}


def _cowl_body(d, F):
    c = d["fuselage"]["cowl"]
    ln, zf, p0 = c["len"], F.zc(0.0), F.prof(0.0)[0]
    tab = shape_table("cowl_shapes", c["kind"])

    def fn(X):
        out = np.empty((len(X), 6))
        s = np.clip((ln - X) / ln, 0, 1)
        q = tab(s)[:, 0]
        out[:, 0], out[:, 2], out[:, 3] = p0[0] * q, p0[2] * q, p0[3] * q
        out[:, 1] = zf + (p0[1] - zf) * q
        out[:, 4], out[:, 5] = p0[4], p0[5]
        m = X > ln
        if m.any():
            out[m] = F.prof(X[m] - ln)
        return out
    b = TabBody(ln + COWL_LIP, fn, 2 * p0[0], p0[2] + p0[3])
    b.kinks = [ln]
    return b, ln, zf, p0


def cowl_piece(d, F):
    c = d["fuselage"]["cowl"]
    C, ln, zf, p0 = _cowl_body(d, F)
    w = COWL_WALL
    o, L = C.chain(0.0, C.Ln), C.Ln
    shape = chain_solid(C, o, C.chain(1.8, L, w))
    a, h = C.prof(0.0)[0][0], (C.prof(0.0)[0][2] + C.prof(0.0)[0][3]) / 2
    tools = []
    if c["kind"] == "scoop":                                    # toma inferior: semielipse que asoma por debajo
        rows, inn = [], []
        for s in (0.0, 0.12, 0.3, 0.5, 0.75, 1.0):
            X = ln * (1 - s)
            p = C.prof(X)[0]
            k = 0.45 * p[3]
            drop = 0.34 * p0[0] * math.sin(math.pi / 2 * min(1.0, s / 0.6))
            zc = p[1] - p[3] + k
            rows.append((X, 0, zc, 0.42 * p0[0], k + drop))
            inn.append((X - (3 if s == 1.0 else 0), 0, zc, 0.42 * p0[0] - w, k + drop - w))
        chin, ci = _smooth_round(rows), _smooth_round(inn)
        shape = fuse(shape, [cut(chin, [C.loft(0.0, L, 0.4)])])
        shape = cut(shape, [common(ci, A._box((-10, -BIG, -BIG), (0.93 * ln, BIG, BIG)))])
    if c["kind"] == "radial":
        P = C.oct(0.0, [v * 0.80 if i in (0, 2, 3) else v for i, v in enumerate(C.prof(0.0)[0])], 7)[:, :-1].reshape(-1, 3)
        P[:, 2] = zf + (P[:, 2] - zf)
        tools.append(prism(P[:, 1:], "x", -2, 3))
    else:
        rc = 0.42 * min(a, h)
        tools.append(A._cyl((-2, 0, zf), (3, 0, zf), rc))
        for sg in (1, -1):
            ph = np.radians(np.linspace(-48, 48, 13))
            out = np.c_[sg * 0.84 * a * np.cos(ph), zf + 0.84 * h * np.sin(ph)]
            inn = np.c_[sg * (rc + 2.6) * np.cos(ph), zf + (rc + 2.6) * np.sin(ph)]
            if 0.84 * a - rc - 2.6 > 2.0:
                tools.append(prism(np.vstack([out, inn[::-1]]), "x", -2, 3))
    zb = p0[1] - p0[3]
    tools.append(A._box((ln - 11, -0.45 * p0[0], zb - 40), (ln - 3, 0.45 * p0[0], zb + 0.35 * p0[3])))   # salida del aire caliente
    shape = _keep_main(cut(shape, tools))
    shape = Pos(-ln, 0, 0) * shape
    return cut(shape, [_radial_hole(F, 4.0, g, 1.15, 7.0) for g in (45, 135, 225, 315)])


def _smooth_round(rows, m=9):
    """Sólido liso de secciones elípticas: filas (X, y, z, ry, rz)."""
    G = []
    for X, y, z, ry, rz in rows:
        ph = np.pi / 2 * (np.arange(4)[:, None] + np.linspace(0, 1, m)[None])
        G.append(np.stack([np.full(ph.shape, float(X)), y + ry * np.cos(ph), z + rz * np.sin(ph)], -1))
        for q in range(4):
            G[-1][q, -1] = G[-1][(q + 1) % 4, 0]
    return sew(skin_faces([r[0] for r in rows], G, len(rows) < 3) + [Face(section_wire(G[0])), Face(section_wire(G[-1]))])


# ----------------------------------------------------------------------------------------------------------- góndolas, pilón y turbinas colgadas
def nacelles(d, F, surfs):
    """Lista de góndolas (lado derecho o centradas) con su colocación. Fórmulas en interfaz_v3.md."""
    e = d.get("engines") or {}
    lay, out = e.get("layout"), []
    ws = surfs.get("wing")
    T = table()["nacelle_shapes"]
    if lay in ("twin", "quad") and ws is not None:
        for i, y in enumerate(e["y"]):
            t = y
            c = float(ws.wpoint(t, 1.0)[0] - ws.wpoint(t, 0.0)[0])
            N = min(e["nac_len"], 0.82 * c / 0.58)
            q = ws.wpoint(t, 0.25)
            x0 = float(ws.wpoint(t, 0.0)[0]) - 0.42 * N
            D = max(e["nac_d"], 1.25 * ws.thick_at(t, 0.25) + 10)   # más gorda que el ala: así abraza el perfil por arriba y por abajo
            out.append({"id": f"nacelle_R{i + 1}", "kind": "prop", "i": i + 1, "s": t * ws.L, "surf": ws, "D": D, "N": N, "x": x0,
                        "y": float(q[1]), "z": float(q[2]) - 0.12 * D, "body": round_body(N, D, T["prop"]),
                        "prop_x": x0 - e["motor_len"] - 5.0, "sides": 2, "c": c})
    elif lay == "edf_pods":
        D, N = e["edf_d"] + 9.0, 1.5 * e["edf_d"]
        if e.get("mount") == "tail" and F is not None:
            x0 = 0.70 * F.Ln
            z = F.top(0.78 * F.Ln) - 0.30 * F.H
            y = F.half_w(0.78 * F.Ln, z) + 10 + D / 2
            out.append({"id": "nacelle_R1", "kind": "edf", "i": 1, "D": D, "N": N, "x": x0, "y": y, "z": z, "body": round_body(N, D, T["edf"]),
                        "sides": 2, "mount": "tail"})
        elif ws is not None:
            t = e["y"][0]
            lo = ws.wpoint(t, 0.35, -1)
            c = float(ws.wpoint(t, 1.0)[0] - ws.wpoint(t, 0.0)[0])
            out.append({"id": "nacelle_R1", "kind": "edf", "i": 1, "s": t * ws.L, "surf": ws, "D": D, "N": N, "x": float(ws.wpoint(t, 0.0)[0]) - 0.30 * N,
                        "y": float(lo[1]), "z": float(lo[2]) - D / 2 - 12, "body": round_body(N, D, T["edf"]), "sides": 2, "mount": "wing", "c": c})
    elif lay == "pylon":
        D = max(_mount(e["pattern"]), e["motor_d"] + 6)
        N = 2.1 * D
        w = d["wing"]
        x = e["x"] if e.get("x") is not None else w["x"] + (0.62 if e.get("fair") else 0.35) * w["root_chord"]
        xs = x - 0.3 * N + 0.45 * N                             # estación del pilón
        bp = amphi.pylon_base(xs, 0.62 * N, 0.34 * D, N) if e.get("fair") else None
        xt, xs = xs, bp["xb"] if bp else xs
        zs = [(F.top(xs), "fuselage")] if F is not None and 0 <= xs <= F.Ln else []
        for s in wings_of(surfs):
            z = surf_z(s, xs, 0.0, 1)
            if z is not None and (F is None or z > F.bot(min(max(xs, 0), F.Ln)) or e["on"] == "wing"):
                zs.append((z, s.kind))
        zb, on = max(zs) if zs else (0.0, "fuselage")
        h = e["h"] if e.get("h") is not None else e["prop_d"] / 2 + 15
        x0 = x - 0.3 * N
        push = e.get("push")
        out.append({"id": "nacelle_1", "kind": "pylon", "i": 1, "D": D, "N": N, "x": x0, "y": 0.0, "z": zb + h, "zb": zb, "on": on, "xs": xs,
                    "cp": 0.62 * N, "tp": 0.34 * D, "body": round_body(N, D, T["prop"]), "sides": 1, "push": push,
                    "prop_x": x0 + N + e["motor_len"] + 5 if push else x0 - e["motor_len"] - 5})
        if bp:                                                  # cp y tp = los de la base; ct, tt, xt = donde se une a la góndola
            out[-1].update(bp, cp=bp["cb"], tp=bp["tb"], fair=True, xt=xt, ct=0.62 * N, tt=0.34 * D, zt=zb + h - 0.5 * D)
    return out


def _nac_world(n):
    """Función que lleva un sólido local de la góndola al mundo."""
    if n.get("push"):                                           # empujador: la góndola va mirando hacia atrás
        return lambda s: Pos(n["x"] + n["N"], n["y"], n["z"]) * s.rotate(Axis.Z, 180)
    return lambda s: Pos(n["x"], n["y"], n["z"]) * s


def _prop_nacelle(d, n):
    """Góndola de hélice hueca: cortafuegos delante, cola cerrada y silla que abraza el ala."""
    b, e, w, c = n["body"], d["engines"], _wall(d), d["print"]["clear"]
    N = b.Ln
    vend = N - 2.0
    Xs = b.smooth_stations(3.0, vend)
    shape = chain_solid(b, b.chain(0.0, N), [([(X, _cone_p(b, X, w, None, vend)) for X in Xs], False)])
    P = _nac_world(n)
    shape = P(cut(shape, screw_holes(e["pattern"], -1, 4, 0, b.zc(0.0), 8.0)))
    if n["kind"] == "prop":
        s = n["surf"]
        y0, y1 = max(0.0, n["s"] - n["D"]), min(s.L, n["s"] + n["D"])
        saddle = common(P(b.loft(0.5, N - 0.5, 0.3)), foil_solid(s, y0, y1, 2.2))
        shape = _keep_main(cut(fuse(shape, [saddle]), [foil_solid(s, y0, y1, c)]), 0.05)
        if len(shape.solids()) > 1:
            shape = _keep_main(shape, 0.9)
    return shape


def _prop_nacelle_wing(d, n, prev=None):
    """Lo que se quita del ala por una góndola: paso de cables del borde de ataque al hueco y a lo largo del ala hasta la raíz.
    prev = góndola de más adentro (cuatrimotor): el cable de la de fuera sigue por el canal de ésa (dos taladros casi iguales dejaban astillas)."""
    s = n["surf"]
    t = n["s"] / s.L
    rad = lambda m: min(3.2, (s.thick_at(m["s"] / s.L, 0.13) - 3.2) / 2, (s.thick_at(1e-6, 0.13) - 3.2) / 2)
    r = rad(n) if prev is None else min(rad(n), rad(prev) - 0.4)
    if r < 1.2:
        return []
    a, b = s.wpoint(t, 0.0), s.wpoint(t, 0.15)
    out = [(A._cyl((a[0] - 3, a[1], b[2]), (b[0] + r, b[1], b[2]), r), A._cyl((a[0] - 4, a[1], b[2]), (b[0] + r + 1, b[1], b[2]), r + 1.0))]
    s0 = prev["s"] if prev is not None else 0.0
    ys = [s0] + [v for v in s.breaks if s0 + 3 < v < n["s"] - 3] + [n["s"]]
    for u, v in zip(ys[:-1], ys[1:]):
        p, q = s.wpoint(max(u, 1e-6) / s.L, 0.13), s.wpoint(v / s.L, 0.13)
        k = (q - p) / np.linalg.norm(q - p)
        out.append((A._cyl(p - 2 * k, q + 1 * k, r), None))
    return out


def _edf_pod(d, n, F):
    """Turbina en góndola: tubo con asiento para la turbina y pilón con espiga."""
    b, e, c = n["body"], d["engines"], d["print"]["clear"]
    R, N = e["edf_d"] / 2, b.Ln
    circ = lambda X, r: (float(X), np.array([r, 0.0, r, r, 2.0, 2.0]))
    ro = lambda X: float(b.prof(X)[0][0])
    xs = 0.52 * N
    Rh = R + 1.6                                                # carcasa de la turbina
    inn = [([circ(0, ro(0) - 1.0), circ(0.05 * N, Rh + 0.8), circ(0.13 * N, Rh), circ(xs, Rh)], True),
           ([circ(xs, R), circ(xs + 3, R)], True), ([circ(xs + 3, R), circ(xs + 7, Rh - 0.3), circ(N, ro(N) - 1.4)], True)]
    pod = chain_solid(b, b.chain(0.0, N), inn)
    pod = Pos(n["x"], n["y"], n["z"]) * pod
    core = Pos(n["x"], n["y"], n["z"]) * b.loft(0.0, N, 0.9)
    xa, xb = n["x"] + 0.30 * N, n["x"] + 0.92 * N
    if n["mount"] == "wing":
        s = n["surf"]
        z1 = max(surf_z(s, x, n["y"], -1) or -1e9 for x in np.linspace(xa, xb + 8, 9)) + 3
        ply = prism(np.array([(xa, n["z"]), (xb, n["z"]), (xb + 6, z1), (xa + 14, z1)]), "y", n["y"] - 3, n["y"] + 3)
        st = n["s"]
        ply = _keep_main(cut(ply, [core, foil_solid(s, max(0, st - 14), min(s.L, st + 14), 0.05)]))
        tab, _ = _pod_tab(d, n)
        ply = fuse(ply, [tab])
        slot = A._box((xa + 24, n["y"] - 1.5, n["z"] + R + 2), (xa + 38, n["y"] + 1.5, z1 + 30))
        ply = cut(ply, [slot])
        shape = fuse(pod, [ply])
        shape = cut(shape, [A._box((xa + 24, n["y"] - 1.5, n["z"] + R - 1), (xa + 38, n["y"] + 1.5, n["z"] + R + 6))])
    else:
        yb = min(F.half_w(X, n["z"]) for X in np.linspace(xa, xb, 5)) - 3
        ply = prism(np.array([(xa, n["y"]), (xb, n["y"]), (xb, yb), (xa, yb)]), "z", n["z"] - 3, n["z"] + 3)
        ply = _keep_main(cut(ply, [core, F.loft(max(0, xa - 5), min(F.Ln, xb + 5), -0.05)]))
        tab, _ = _pod_tab(d, n, F)
        shape = fuse(pod, [fuse(ply, [tab])])
        shape = cut(shape, [A._box((xa + 24, yb - 8, n["z"] - 1.5), (xa + 38, n["y"] - R + 1, n["z"] + 1.5))])
    holes = [A._cyl((n["x"] + xs - 8, n["y"], n["z"]), (n["x"] + xs - 8, n["y"], n["z"] - R - 12), 1.25)] if n["mount"] == "wing" else \
            [A._cyl((n["x"] + xs - 8, n["y"], n["z"]), (n["x"] + xs - 8, n["y"] + R + 12, n["z"]), 1.25)]
    return _keep_main(cut(shape, holes))


def _pod_tab(d, n, F=None):
    """(espiga del pilón, herramienta con holgura)."""
    c, N = d["print"]["clear"], n["N"]
    x0, x1 = n["x"] + 0.30 * N + 18, n["x"] + 0.30 * N + 44
    if n["mount"] == "wing":
        s = n["surf"]
        zl = min(surf_z(s, x, n["y"], -1) for x in (x0, (x0 + x1) / 2, x1))
        zh = max(surf_z(s, x, n["y"], -1) for x in (x0, (x0 + x1) / 2, x1))
        dep = min(7.0, 0.55 * s.thick_at(n["s"] / s.L, 0.4))
        lo, hi = (x0, n["y"] - 2.2, zl - 1.5), (x1, n["y"] + 2.2, zh + dep)
    else:
        ys = [F.half_w(X, n["z"]) for X in (x0, x1)]
        lo, hi = (x0, min(ys) - 6, n["z"] - 2.2), (x1, max(ys) + 1.5, n["z"] + 2.2)
    g = lambda k: A._box(tuple(v - k for v in lo), tuple(v + k for v in hi))
    return A._box(lo, hi), (g(c), g(c + 1.2))


def _pylon_parts(d, n, F, surfs):
    """(góndola, pilón) del motor en alto."""
    c = d["print"]["clear"]
    pod = _prop_nacelle(d, n)
    b = n["body"]
    a, t = n["cp"] / 2, n["tp"] / 2
    E = lambda k: ell2(n["xs"], 0.0, a + k, t + k, 2.0, 32)
    zpod = n["z"] + (b.zc(n["N"] * 0.55 if n.get("push") else n["N"] * 0.45) - n["D"] / 2)
    ztop = zpod + 8.0
    Et = (lambda k: ell2(n["xt"], 0.0, n["ct"] / 2 + k, n["tt"] / 2 + k, 2.0, 32)) if n.get("fair") else E
    P = _nac_world(n)
    sock = common(P(b.loft(1.0, n["N"] - 1, 0.3)), prism(Et(1.8), "z", zpod - 5, ztop + 1.6))
    pod = fuse(pod, [sock])
    pod = _keep_main(cut(pod, [prism(Et(c), "z", zpod - 20, ztop + c), prism(Et(-1.8), "z", zpod, ztop + 6)]))
    zlow = _pylon_low(d, n, F, surfs)
    base = F.loft(max(0, n["xs"] - a - 12), min(F.Ln, n["xs"] + a + 12), -0.05) if n["on"] == "fuselage" else foil_two(surfs[n["on"]], 0.6 * n["D"] + 12, 0.05)
    base2 = F.loft(max(0, n["xs"] - a - 12), min(F.Ln, n["xs"] + a + 12), -2.2) if n["on"] == "fuselage" else foil_two(surfs[n["on"]], 0.6 * n["D"] + 12, 2.2)
    sit = [base]                                                # sobre el ala, el lomo puede asomar un poco delante o detrás: la zapata también se ajusta a él
    if n["on"] != "fuselage" and F is not None and n["xs"] - a - 12 < F.Ln and n["xs"] + a + 12 > 0:
        sit.append(F.loft(max(0, n["xs"] - a - 12), min(F.Ln, n["xs"] + a + 12), -0.05))
    under = []
    if n["on"] == "fuselage" and n.get("fair"):                 # y al revés: la base ancha puede asomar por encima de un ala que sale del lomo
        under = [foil_two(s, 0.6 * n["D"] + 12, 0.05) for s in wings_of(surfs) if surf_z(s, n["xs"], 0.0, 1) is not None]
        sit += under
    foot = _keep_main(cut(common(prism(E(5.0), "z", zlow - 2, n["zb"] + 6), base2), sit), 0.2)
    col = amphi.pylon_solid(n, 0.0, zlow, ztop - 0.3) if n.get("fair") else prism(E(0), "z", zlow, ztop - 0.3)
    col = cut(fuse(col, [foot]), [amphi.pylon_solid(n, -1.4, zlow - 2, ztop + 2) if n.get("fair") else prism(E(-1.4), "z", zlow - 2, ztop + 2)] + under)
    return pod, _keep_main(col)


def _pylon_low(d, n, F, surfs):
    a = n["cp"] / 2
    if n["on"] == "fuselage":
        low = min(F.z_at(min(max(x, 0), F.Ln), n["tp"] / 2) for x in (n["xs"] - a, n["xs"], n["xs"] + a)) - 5
        for s in wings_of(surfs) if n.get("fair") else ():      # base ancha: si justo debajo del lomo va un ala, no la toca
            zz = [z for z in (surf_z(s, x, 0.0, 1) for x in (n["xs"] - a, n["xs"], n["xs"] + a)) if z is not None]
            if zz and max(zz) < n["zb"]:
                low = max(low, min(max(zz) + 1.5, n["zb"] - 0.5))
        return low
    s = surfs[n["on"]]
    zz = [surf_z(s, x, 0.0, 1) for x in (n["xs"] - a, n["xs"], n["xs"] + a)]
    return min(z for z in zz if z is not None) - 5


def foil_two(s, ext, off):
    """Centro del ala (las dos mitades en un sólido) hasta ±ext."""
    ws = [_foil_wire(s.to_world(s.place(v / s.L, s.outline(v / s.L, off)))) for v in s.ss(0.0, min(ext, s.L))]
    left = [_foil_wire(s.to_world(s.place(v / s.L, s.outline(v / s.L, off))) * np.array([1, -1, 1.0])) for v in s.ss(0.0, min(ext, s.L))[1:]]
    return Solid.loft(left[::-1] + ws, ruled=True)


def _pylon_tool(d, n, F, surfs, k):
    a, t = n["cp"] / 2, n["tp"] / 2
    return prism(ell2(n["xs"], 0.0, a + k, t + k, 2.0, 32), "z", _pylon_low(d, n, F, surfs) - k, n["zb"] + 30)


# ----------------------------------------------------------------------------------------------------------- tomas y tubo de la turbina interior
def _resample(P, m):
    P = np.asarray(P, float)
    ln = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    u = np.linspace(0, ln[-1], m)
    return np.column_stack([np.interp(u, ln, P[:, k]) for k in range(P.shape[1])])


def _intake_solid(F, g, off, x0, x1, base=8.0, m=8):
    G, Xs = [], np.unique(np.r_[np.linspace(x0, x1, 11)])
    for X in Xs:
        P = _intake_sec(F, g, min(max(X, g["Xi"]), g["Xj"]), off, base, 121)
        P[:, 0] = X
        R = _resample(P, 4 * (m - 1) + 1)
        q = [R[k * (m - 1):(k + 1) * (m - 1) + 1] for k in range(4)]
        q.append(_resample(np.array([P[-1], P[0]]), m))
        G.append(q)
    G = np.array(G)
    return sew(skin_faces(Xs, G) + [Face(section_wire(G[0])), Face(section_wire(G[-1]))])


def intake_piece(d, F, g, surfs=None):
    out = _intake_solid(F, g, 0.0, g["Xi"], g["Xj"])
    inn = _intake_solid(F, g, 1.2, g["Xi"] - 1, g["Xj"] - 6, 9.5)
    a, b = max(0, g["Xi"] - 4), min(F.Ln, g["Xj"] + 4)
    skin = F.loft(a, b, -0.05)
    shell = cut(out, [inn, skin])
    fl = _keep_main(cut(common(out, F.loft(a, b, -1.4)), [skin, _intake_window(F, g)]), 0.05)
    r = _keep_main(fuse(_keep_main(shell, 0.01), [fl]), 0.02)
    cl = [foil_solid(s, 0.0, min(s.L, F.W / 2 + g["wi"] + 12), d["print"]["clear"]) for s in wings_of(surfs or {})]
    return _keep_main(cut(r, cl), 0.9)                          # si el ala pasa por encima, la toma se ajusta a ella


def grid_bars(p):
    """Barras de la rejilla: [(y0, y1, z0, z1)] de 0,8 mm cada 8, recortadas al hueco p (gridBars de bodygeo.js)."""
    zc, h, a, w = p[1] + (p[2] - p[3]) / 2, (p[2] + p[3]) / 2, p[0], 0.4
    out = []
    for k in range(-int((a - 2) // 8), int((a - 2) // 8) + 1):
        q = h * math.sqrt(1 - (8 * k / a) ** 2) - 0.8
        if q > 1:
            out.append((8 * k - w, 8 * k + w, zc - q, zc + q))
    for k in range(-int((h - 2) // 8), int((h - 2) // 8) + 1):
        q = a * math.sqrt(1 - (8 * k / h) ** 2) - 0.8
        if q > 1:
            out.append((-q, q, zc + 8 * k - w, zc + 8 * k + w))
    return out


def intake_grid(F, x0=1.4, x1=2.6):
    """Rejilla de la boca del reactor: marco de 1,6 mm y malla de 8 mm, de 1,2 de grueso, por dentro del labio."""
    p, q = (F.eroded(2.0, LIP_T + o)[0] for o in (0.15, 1.75))
    ring = cut(F.solid_p([(x0, p), (x1, p)], True), [F.solid_p([(x0 - 1, q), (x1 + 1, q)], True)])
    return _keep_main(fuse(ring, [A._box((x0, a, c), (x1, b, e)) for a, b, c, e in grid_bars(p)]))


def duct_tails(d, F, g):
    """Tubo de escape, partido en dos si no cabe de pie en la cama: [(id, nombre, sólido)]."""
    x0, x1 = g["x"] + g["len"] + 1.0, F.Ln + 2.0
    s = duct_tail(d, F, g, x0)
    if x1 - x0 <= d["print"]["bed"][2] - 2:
        return [("duct_tail", "Tubo de escape", s)]
    xm = (x0 + x1) / 2
    a = common(s, A._box((x0 - 5, -BIG, -BIG), (xm, BIG, BIG)))
    b = common(s, A._box((xm, -BIG, -BIG), (x1 + 5, BIG, BIG)))
    return [("duct_tail_1", "Tubo de escape 1 (turbina)", a), ("duct_tail_2", "Tubo de escape 2 (tobera)", b)]


def duct_tail(d, F, g, x0):
    L, z = F.Ln, g["z"]
    C = lambda X, r: (float(X), np.array([r, z, r, r, 2.0, 2.0]))
    p = F.prof(L)[0]
    f = lambda X: g["r_t"] + (g["r_e"] - g["r_t"]) * np.clip((X - x0) / (L + 2 - x0), 0, 1) ** 2
    Xs = np.linspace(x0, L, 6)
    out = [([C(X, f(X) + 1.0) for X in Xs], False), ([(L, p), (L + 2.0, p)], True)]
    return chain_solid(F, out, [([C(X, f(X)) for X in np.linspace(x0, L + 2, 6)], False)])


def edf_tunnel(g, F, k=0.0):
    r = g["r_t"] + 1.0 + 0.5 + k
    return A._cyl((g["x"] - 8, 0, g["z"]), (F.Ln + 4, 0, g["z"]), r)


# ----------------------------------------------------------------------------------------------------------- tren de aterrizaje
def _stats(d):
    try:
        st = A.flight_stats(d, clearance=False)              # sin prop_clearance: esa cuenta vuelve a llamar a gear_layout
        return float(st["cg_x"]), float(st.get("mac_ref") or st.get("mac") or 150.0)
    except Exception:
        w = d["wing"]
        return w["x"] + 0.3 * w["root_chord"], w["root_chord"]


def motors(d, F, surfs):
    """Motores del avión: {'x': cara, 'dir', 'y', 'z', 'prop_x', 'sides', 'kind'} (lado derecho si sides = 2)."""
    out = []
    m = nose_motor(d, F)
    if m:
        ty = getattr(F, "ty", 0.0)
        out.append({"x": m["face"], "dir": m["dir"], "y": ty, "z": m["z"], "prop_x": m["prop_x"], "sides": 2 if ty else 1, "kind": "prop"})
    for n in nacelles(d, F, surfs):
        if n["kind"] == "edf":
            out.append({"x": n["x"], "dir": -1, "y": n["y"], "z": n["z"], "prop_x": None, "sides": 2, "kind": "edf", "n": n})
        else:
            push = n.get("push")
            out.append({"x": n["x"] + (n["N"] if push else 0), "dir": 1 if push else -1, "y": n["y"], "z": n["z"], "prop_x": n["prop_x"],
                        "sides": n["sides"], "kind": "prop", "n": n})
    return out


def gear_layout(d, F, surfs):
    """Colocación del tren: suelo, ruedas, bloques y puntos del alambre (o None)."""
    r = d.get("gear") or {}
    kind = r.get("kind", "none")
    if kind == "none" or F is None:
        return None
    L, D, wd = F.Ln, r["wheel_d"], r["wire_d"]
    cg, mac = _stats(d)
    half = r["track"] * d["wing"]["span"] / 2
    pd = d["engines"]["prop_d"]
    zp = [m["z"] for m in motors(d, F, surfs) if m["kind"] == "prop"]
    Xs = np.linspace(0, L, 60)
    belly = min(F.bot(x) for x in Xs)
    g = {"kind": kind, "wheels": [], "blocks": [], "belly": belly, "cg": cg, "mac": mac}
    if kind == "taildragger" and (d["fuselage"].get("twin") or d["fuselage"].get("half")):      # dos cuerpos: una rueda en el centro de cada uno, y un patín en cada cola
        zg = min([belly - 0.75 * D] + [z - pd / 2 - 25 for z in zp])
        xm = r["main_x"] if r.get("main_x") is not None else cg - min(max(math.tan(math.radians(17)) * (-zg), 0.12 * mac), 0.18 * mac)
        xm = min(max(xm, 25.0), L - 25)
        zb = F.bot(xm)
        zg = min(zg, zb - D - 14)                               # la rueda cabe entera bajo su bloque
        if r.get("h") is not None:
            zg = zb - r["h"]
        w, za = min(max(0.28 * D, 8.0), 30.0), zg + D / 2
        g["blocks"].append({"id": "gear_block_N", "host": "fuselage", "x": xm, "y": 0.0, "z": zb, "bx": 26.0, "by": min(24.0, 1.3 * F.ab(xm)[0]), "dep": 14.0})
        g["wheels"].append({"id": "wheel_N", "x": xm, "y": 0.0, "z": za, "D": D, "w": w,
                            "leg": [(xm, 0, zb + 11), (xm, 0, za + D / 2 + 8), (xm, w / 2 + 4, za + D / 2 + 3), (xm, w / 2 + 4, za), (xm, -w / 2 - 6, za)]})
        g.update(skid_x=0.93 * L, ground=zg)
    elif kind in ("tricycle", "taildragger"):
        zg = min([z - pd / 2 - 25 for z in zp] + [belly - 0.75 * D])
        for n in nacelles(d, F, surfs):
            zg = min(zg, n["z"] - n["D"] / 2 - 15)
        if r.get("main_x") is not None:
            xm = r["main_x"]
        elif kind == "tricycle":
            xm = cg + 0.08 * mac
        else:
            xm = cg - min(max(math.tan(math.radians(17)) * (-zg), 0.12 * mac), 0.18 * mac)
        xm = min(max(xm, 25.0), L - 25)
        if kind == "tricycle":                                  # la rueda de morro cabe entera bajo su bloque
            nx = min(max(r["nose_x"] if r.get("nose_x") is not None else max(0.12 * L, 30.0), 22.0), xm - 60)
            zg = min(zg, F.bot(nx) - 0.85 * D - 14)
        if r.get("h") is not None:
            zg = F.bot(xm) - r["h"]
        # ¿la panza está libre en xm, o la ocupa un ala?
        host, zb = None, F.bot(xm)
        for s in wings_of(surfs):
            for x in (xm - 16, xm, xm + 16):
                lo, hi = surf_z(s, x, 0.0, -1), surf_z(s, x, 0.0, 1)
                if lo is not None and hi > zb - 1 and lo < zb + 13:
                    host = s
        if host is not None:
            yb = max(half - 4, F.ab(xm)[0] + 16)
            st = min(max(host.station_at(yb), 14.0), host.L - 14)
            t = st / host.L
            xm = _avoid_spars(host, t, xm, 12 + 1.5, -1 if kind == "taildragger" else 1)
            xf = float(host.wpoint(1e-6, 0.0)[0]) - 18.0         # biplano: si en el ala quedarían pegadas al CG, el bloque va en la panza, delante del ala
            if kind == "taildragger" and r.get("main_x") is None and xm > cg - 0.10 * mac and xf > max(30.0, cg - 0.6 * mac):
                host, xm = None, xf
                zb = F.bot(xm)
        if tw.new(d) and r.get("spats") and r.get("h") is None:      # cuerpos nuevos, algunos con la panza muy baja: el carenado entero, por debajo del bloque o de la placa
            zg = min(zg, ((surf_z(host, xm, yb, -1) or zb) if host is not None else zb) - 1.12 * D - 14)
        if host is not None:
            zl = surf_z(host, xm, yb, -1) or float(host.wpoint(t, 0.3, -1)[2])
            g["blocks"].append({"id": "gear_block_R", "host": host.kind, "x": xm, "y": yb, "z": zl, "bx": 24.0, "by": 24.0, "st": st,
                                "dep": max(3.0, min([10.0] + [(surf_z(host, x, y, 1) or zl) - max(zl, surf_z(host, x, y, -1) or zl) - 2.4 for x in (xm - 12, xm + 12) for y in (yb - 12, yb + 12)]))})
            leg = [(xm, yb - 8, zl + g["blocks"][-1]["dep"] - 3), (xm, yb - 8, zl), (xm, yb + 8, zl), (xm, half, zg + D / 2)]
        else:
            by = min(40.0, max(24.0, 1.5 * F.ab(xm)[0] * 0.62))
            g["blocks"].append({"id": "gear_block", "host": "fuselage", "x": xm, "y": 0.0, "z": zb, "bx": 26.0, "by": by, "dep": 9.0})
            leg = [(xm, 5.0, zb + 6), (xm, 5.0, zb), (xm, by / 2 + 5, zb), (xm, half, zg + D / 2)]
        wb = min(max(0.28 * D, 8.0), 30.0)
        half = max(half, F.half_w(xm, max(zg + D, belly)) + wb / 2 + 4 if zg + D > belly else 0)
        if tw.new(d) and zg + 1.15 * D > belly:                 # cuerpos nuevos, algunos muy anchos: ni la rueda ni su carenado rozan el costado, tampoco el de la caja de espuma
            half = max(half, F.ab(xm)[0] + (wb + 9) / 2 + 3 if r.get("spats") else F.ab(xm)[0] + wb / 2 + 4)
        leg[-1] = (xm, half - wb / 2 - 3, zg + D / 2)
        leg.append((xm, half + wb / 2 + 7, zg + D / 2))
        yo = F.W / 2 + 4 if F.kind == "profile" else leg[-3][1]  # por aquí baja la pata: si no es más adentro que la rueda, la atravesaba
        if half - wb / 2 - 3 < yo - 1e-6:                       # la pata baja recta y la rueda va por fuera de ella (y de su carenado)
            half = yo + wb / 2 + (5.5 + wd / 2 if r["spats"] else max(3.0, 1.5 + wd / 2))
            leg[-2:] = [(xm, yo, zg + D / 2), (xm, half + wb / 2 + 7, zg + D / 2)]
        g["wheels"].append({"id": "wheel_R", "x": xm, "y": half, "z": zg + D / 2, "D": D, "w": wb, "leg": leg})
        if kind == "tricycle":
            nx = r["nose_x"] if r.get("nose_x") is not None else max(0.12 * L, 30.0)
            nx = min(max(nx, 22.0), xm - 60)
            Dn = 0.85 * D
            wn = min(max(0.28 * Dn, 8.0), 30.0)
            zb = F.bot(nx)
            g["blocks"].append({"id": "gear_block_N", "host": "fuselage", "x": nx, "y": 0.0, "z": zb, "bx": 26.0, "by": min(24.0, 1.3 * F.ab(nx)[0]), "dep": 14.0})
            za = zg + Dn / 2
            g["wheels"].append({"id": "wheel_N", "x": nx, "y": 0.0, "z": za, "D": Dn, "w": wn,
                                "leg": [(nx, 0, zb + 11), (nx, 0, za + Dn / 2 + 8), (nx, wn / 2 + 4, za + Dn / 2 + 3), (nx, wn / 2 + 4, za), (nx, -wn / 2 - 6, za)]})
        else:
            g["skid_x"] = 0.93 * L
            if F.kind == "pod_boom" or (d["fuselage"].get("booms") or {}).get("on"):
                g["skid_x"] = None
        g["ground"] = zg
        if r.get("leg"):
            _legs(d, F, surfs, g)
    elif kind == "skid":
        g["ground"] = min(F.bot(x) for x in np.linspace(0.14 * L, 0.56 * L, 20)) - 9.0
        g["x0"], g["x1"] = 0.14 * L, 0.14 * L + min(0.42 * L, 1.28 * min(d["print"]["bed"][:2]))
        for s in wings_of(surfs):                               # con ala baja, la quilla acaba delante del ala
            a = float(s.wpoint(0.0, 0.0)[0])
            z = surf_z(s, a + 0.3 * s.cr, 0.0, -1)
            if z is not None and z < F.bot(min(max(a + 0.3 * s.cr, 0), L)) + 8 and a < g["x1"]:
                g["x1"] = max(a - 6, g["x0"] + 40)
    elif kind == "floats":
        Lf = 0.80 * max(L, 0.75 * d["wing"]["span"])
        V = 950.0 * d["mass"]["target_g"]
        wf = min(max(math.sqrt(V / (0.56 * Lf)), 30.0), 160.0)
        hf = 0.95 * wf
        yf = max(half, wf / 2 + 12)
        zd = min([belly - 0.45 * wf] + [z - pd / 2 - 12 for z in zp])
        x0 = cg + 0.05 * mac - 0.54 * Lf
        g.update(ground=zd - hf, float={"x": x0, "L": Lf, "w": wf, "h": hf, "y": yf, "zd": zd, "zm": zd - 0.46 * hf - 0.02 * hf})
    elif kind == "hull" and F.row.get("sponsons"):              # las aletas flotantes van en el casco: aquí sólo la altura del agua
        g["ground"] = belly
    elif kind == "hull":
        s = surfs.get("wing")
        ln = 0.17 * d["wing"]["span"]
        wf, hf = 0.24 * ln, 0.26 * ln
        t = 0.74
        q = s.wpoint(t, 0.35, -1)
        zbot = belly + 0.28 * F.H
        g.update(ground=belly, tip={"L": ln, "w": wf, "h": hf, "y": float(q[1]), "x": float(q[0]) - 0.45 * ln, "zm": zbot + 0.52 * hf, "zw": float(q[2]), "st": t * s.L})
    return g


LEGS = ("brace", "plate")          # patas del tren principal además del alambre: dos alambres en V · pata plana impresa


def leg_load(d):
    """Fuerza en una rueda (N) en un aterrizaje de 3 g con las dos ruedas: la carga de las cuentas del tren."""
    return 1.5 * d["mass"]["target_g"] / 1000 * 9.81


def _legs(d, F, surfs, g):
    """Segunda pata (brace) o pata plana (plate) en el tren ya colocado. Si no se puede, se queda el alambre y g["leg_why"] dice por qué."""
    r = d["gear"]
    if F.kind == "profile":
        g["leg_why"] = "En el avión de tabla el tren es siempre un alambre por lado."
        return
    (_brace if r["leg"] == "brace" else _plate)(d, F, surfs, g)


def _brace_spot(d, F, surfs, g, b, x):
    """El segundo bloque en X (dict), o None si ahí estorba algo."""
    fx, q = b["bx"] / 2 + 4, dict(b, id=b["id"].replace("block", "block2"), x=x)
    hit = lambda a, e, m=0.0: x - fx - m < e and x + fx + m > a
    if b["host"] != "fuselage":
        s, y = surfs[b["host"]], b["y"]
        t = b["st"] / s.L
        a, c, h = float(s.wpoint(t, 0)[0]), s.chord(t), b["bx"] / 2 + 1.5
        if not a + 0.10 * c + h <= x <= a + 0.72 * c - h or any(abs(x - a - sp["pos"] * c) < h + sp["d"] / 2 for sp in s.p.get("spars", []) or []):
            return None
        z = surf_z(s, x, y, -1)
        if z is None:
            return None
        q["z"], q["dep"] = z, min([10.0] + [(surf_z(s, u, v, 1) or z) - max(z, surf_z(s, u, v, -1) or z) - 2.4 for u in (x - 12, x + 12) for v in (y - 12, y + 12)])
        return q if q["dep"] >= 4 else None
    f, L, z = d["fuselage"], F.Ln, F.bot(x) if 0 <= x <= F.Ln else 0.0
    if x - fx < 8 or x + fx > L - 8 or F.ab(x)[0] < 14 or abs(F.bot(x + fx) - F.bot(x - fx)) > 12:
        return None
    if any(hit(v, v, 4.0) for v in d["cuts"]["fuselage"]) or any(hit(v, v, 3.0) for v in getattr(F, "steps", None) or ()):
        return None
    if any(hit(n["x"] - 17, n["x"] + 17, 2.0) for n in g["blocks"] if n["id"] == "gear_block_N") or g.get("skid_x") and hit(g["skid_x"] - 22, g["skid_x"] + 12, 2.0):
        return None
    h = f.get("hatch") or {}
    if h.get("on") and h.get("side") == "bottom" and hit(h["x0"], h["x0"] + h["len"], 3.0):
        return None
    e = edf_data(d, F)
    if e and x + fx > e["x"] - 10 and z + b["dep"] + 3 > e["z"] - e["r_t"] - 2:
        return None
    for s in wings_of(surfs):                                   # un ala que ocupa ahí la panza
        for u in (x - 16, x, x + 16):
            lo, hi = surf_z(s, u, 0.0, -1), surf_z(s, u, 0.0, 1)
            if lo is not None and hi > z - 1 and lo < z + 13:
                return None
    q.update(z=z, by=min(40.0, max(24.0, 0.93 * F.ab(x)[0])))
    return q


def _brace(d, F, surfs, g):
    """Dos patas en V: otro bloque detrás (o delante) y otro alambre hasta el pie del primero. El par del frenazo pasa a tirón y empuje."""
    b, w, wd = g["blocks"][0], g["wheels"][0], d["gear"]["wire_d"]
    A0, E = np.array(w["leg"][-3], float), np.array(w["leg"][-2], float)
    dx0 = min(max(0.45 * (b["z"] - E[2]), 35.0), 70.0)
    for sg in (1, -1):
        for dx in sorted({dx0, *range(35, 71)}, key=lambda v: (abs(v - dx0), v)):
            q = _brace_spot(d, F, surfs, g, b, b["x"] + sg * dx)
            if q is None:
                continue
            g["blocks"].insert(1, q)
            u, o = (E - A0) / np.linalg.norm(E - A0), np.array([sg * wd, 0, 0])
            x, z = q["x"], q["z"]
            top = [(x, 5.0, z + 6), (x, 5.0, z), (x, q["by"] / 2 + 5, z)] if q["host"] == "fuselage" else [(x, q["y"] - 8, z + q["dep"] - 3), (x, q["y"] - 8, z), (x, q["y"] + 8, z)]
            w["leg2"] = top + [tuple(E - 18 * u + o), tuple(E - 4 * u + o)]      # los últimos 14 mm van pegados al primer alambre: ahí se atan
            g.update(leg="brace", dx=sg * dx)
            return
    g["leg_why"] = "No hay sitio para la segunda pata del tren: se queda una por lado."


def fits_flat(a, b, bed, diag=True):
    """¿Cabe un rectángulo a × b en la cama, recto o girado?"""
    for t in np.radians(np.arange(0, 180, 1)) if diag else (0.0, np.pi / 2):
        c, s = abs(math.cos(t)), abs(math.sin(t))
        if a * c + b * s <= bed[0] + 1e-6 and a * s + b * c <= bed[1] + 1e-6:
            return True
    return False


def _plate(d, F, surfs, g):
    """Pata plana en U, impresa tumbada de lado. Medidas en g["plate"]."""
    b, w, r = g["blocks"][0], g["wheels"][0], d["gear"]
    if b["host"] != "fuselage":
        g["leg_why"] = "La pata plana se atornilla a la panza, y aquí la tapa el ala: se queda el alambre."
        return
    x, za = b["x"] + 5.0, w["z"]                               # 30 mm de ancho arriba y 20 abajo con la cara de atrás recta: el bloque se corre 5
    zt = min(F.z_at(min(max(u, 0), F.Ln), 0, False) for u in (x - 17, x, x + 17)) - 2.65
    yo, yb = w["y"] - w["w"] / 2 - (5.2 if r["spats"] else 1.6), b["by"] / 2 + 4
    P = leg_load(d)
    t = 5.0
    for _ in range(3):
        lat = yo - t / 2 - yb
        t = max(5.0, math.ceil(math.sqrt(6 * P * max(lat, 0) / (30 * 15.0)) - 1e-9))
    zk = za + 14.0
    if lat < 8 or zt - t - zk < 8:
        g["leg_why"] = "La pata plana no cabe entre la panza y la rueda: sepáralas más o sube el avión. Se queda el alambre."
        return
    wide, tall = 2 * yo, zt - za + 10
    if not fits_flat(wide, tall, d["print"]["bed"], d["print"].get("fit_diagonal", True)):
        g["leg_why"] = f"La pata plana mide {wide:.0f} × {tall:.0f} mm y no cabe en tu cama: se queda el alambre."
        return
    L = math.hypot(lat, zt - t / 2 - zk)
    b["x"], b["z"], b["plain"] = x, F.bot(x), True
    w["axle"] = 4.0
    need = t + w["w"] + (15.5 if r["spats"] else 8.5)
    g.update(leg="plate", plate={"t": t, "xa": x - 15, "yb": yb, "yo": yo, "zt": zt, "zk": zk, "za": za, "wide": wide, "tall": tall,
                                 "bolt": next((v for v in (16, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80) if v >= need), 100), "screw": 16 if t < 9 else 20,
                                 "sag": P * L * lat * lat / (3 * 2000 * 25 * t ** 3 / 12)})


def plate_path(p, n=7):
    """Línea media (y, z) de la mitad derecha de la pata, con las esquinas redondeadas."""
    t = p["t"]
    Q = np.array([(0, p["zt"] - t / 2), (p["yb"], p["zt"] - t / 2), (p["yo"] - t / 2, p["zk"]), (p["yo"] - t / 2, p["za"] - 10)], float)
    out = [Q[0]]
    for a, b, c in zip(Q[:-2], Q[1:-1], Q[2:]):
        u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
        half = math.acos(np.clip(u @ v, -1, 1)) / 2
        k = min(2.5 * t / math.tan(half), 0.45 * np.linalg.norm(a - b), 0.45 * np.linalg.norm(c - b))      # distancia de la esquina al arco
        R, m = k * math.tan(half), (u + v) / np.linalg.norm(u + v)
        o = b + m * k / math.cos(half)
        p0, p1 = b + u * k - o, b + v * k - o
        a0, a1 = math.atan2(p0[1], p0[0]), math.atan2(p1[1], p1[0])
        a1 = a0 + (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [o + R * np.array([math.cos(q), math.sin(q)]) for q in np.linspace(a0, a1, n)]
    return np.array(out + [Q[-1]])


def plate_piece(d, g):
    """La pata plana con sus agujeros: 4 M3 al bloque y un M4 de eje a cada lado."""
    p, b, w = g["plate"], g["blocks"][0], g["wheels"][0]
    H, t, xa = plate_path(p), p["t"], p["xa"]
    q = np.diff(H, axis=0)
    q = q / np.linalg.norm(q, axis=1)[:, None]
    q = np.vstack([(1.0, 0.0), q[:-1] + q[1:], (0.0, -1.0)])    # las dos puntas, a escuadra
    N = np.c_[-q[:, 1], q[:, 0]] / np.linalg.norm(q, axis=1)[:, None] * t / 2
    out, inn = H + N, H - N
    m = np.array([-1.0, 1.0])
    s = prism(np.vstack([out, inn[::-1], (inn[1:] * m), (out[1:] * m)[::-1]]), "x", xa, xa + 30)
    z0, z1 = p["zt"] - t - 4, p["za"] + 10
    far = 4 * p["yo"]
    tools = [prism([(xa + 30, z0), (xa + 20, z1), (xa + 20, p["za"] - 40), (xa + 60, p["za"] - 40), (xa + 60, z0)], "y", -far, far)]
    lo = p["za"] - 10
    tools += [prism([(xa + v - 1 * k, lo - 1), (xa + v + 6 * k, lo - 1), (xa + v - 1 * k, lo + 6)], "y", -far, far) for v, k in ((0, 1), (20, -1))]
    tools += [A._cyl((xa + 10, sg * (p["yo"] + 2), p["za"]), (xa + 10, sg * (p["yo"] - t - 2), p["za"]), 2.15) for sg in (1, -1)]
    tools += [A._cyl((u, v, p["zt"] + 2), (u, v, p["zt"] - t - 2), 1.7) for u, v in _screws(b)]
    return _keep_main(cut(s, tools))


def _screws(b):
    return [(b["x"] + sx * (b["bx"] / 2 - 3.5), b["y"] + sy * (b["by"] / 2 - 4.5)) for sx in (1, -1) for sy in (1, -1)]


def _avoid_spars(s, t, X, half, prefer=0):
    """Corre X (mm) hacia atrás o adelante para no pisar los largueros del ala en la estación t."""
    a, c = float(s.wpoint(t, 0)[0]), s.chord(t)
    for sp in s.p.get("spars", []) or []:
        xs, r = a + sp["pos"] * c, sp["d"] / 2
        if abs(X - xs) < half + r:
            back, fwd = xs + half + r, xs - half - r
            can_fwd = fwd >= a + 0.10 * c + half
            X = fwd if can_fwd and (prefer < 0 or prefer == 0 and abs(fwd - X) < abs(back - X)) else back
    return min(max(X, a + 0.10 * c + half), a + 0.72 * c - half)


def _block_tools(d, F, surfs, b):
    """(hueco en la piel, engordado) para el bloque de anclaje."""
    c = d["print"]["clear"]
    g = lambda k: A._box((b["x"] - b["bx"] / 2 - k, b["y"] - b["by"] / 2 - k, b["z"] - 12), (b["x"] + b["bx"] / 2 + k, b["y"] + b["by"] / 2 + k, b["z"] + b["dep"] + k + 0.3))
    return g(c), g(c + 1.2)


def _block_piece(d, F, surfs, b, wire):
    """Bloque con ranura para el alambre y su tapita (4 tornillos M3)."""
    c = d["print"]["clear"]
    x, y, z, hx, hy = b["x"], b["y"], b["z"], b["bx"] / 2, b["by"] / 2
    fx, fy = hx + 4, hy + 4
    if b["host"] == "fuselage":
        zl = min(F.z_at(X, 0, False) for X in (x - fx, x, x + fx)) - 2.6
        body = F.loft(max(0, x - fx - 3), min(F.Ln, x + fx + 3), -0.05)
        zh = max(F.z_at(X, min(fy, 0.97 * F.ab(X)[0]), False) for X in (x - fx, x, x + fx)) + 1
    else:
        s = surfs[b["host"]]
        zz = [surf_z(s, X, Y, -1) or z for X in (x - fx, x + fx) for Y in (y - fy, y + fy)]
        zl, zh = min(zz + [z]) - 2.6, max(zz) + 1
        body = foil_solid(s, max(0, b["st"] - 1.4 * fy - 4), min(s.L, b["st"] + 1.4 * fy + 4), 0.05)
    flange = _keep_main(cut(A._box((x - fx, y - fy, zl), (x + fx, y + fy, zh)), [body]), 0.2)
    plug = A._box((x - hx, y - hy, zl), (x + hx, y + hy, z + b["dep"]))
    q = _keep_main(fuse(plug, [flange]), 0.5)
    r = (wire + c) / 2
    tools = []
    if b["id"] == "gear_block_N":
        tools.append(A._cyl((x, 0, zl - 1), (x, 0, z + b["dep"] - 2), r))
        scr = [(x + sx * 9, y + sy * (hy - 4)) for sx in (1, -1) for sy in (1, -1)]
        tools.append(A._cyl((x - fx - 1, 0, zl + 3.6), (x, 0, zl + 3.6), 1.25))          # prisionero
        cap = None
    elif b.get("plain"):                                        # la pata plana va atornillada directamente: ni ranura ni tapita
        tools = [A._cyl((u, v, zl - 1), (u, v, z + b["dep"] - 1.2), 1.25) for u, v in _screws(b)]
        cap = None
    else:
        sides = (1, -1) if b["host"] == "fuselage" else (1,)
        for sg in sides:
            y0 = y + sg * 5 if b["host"] == "fuselage" else y - 8
            tools.append(A._cyl((x, y0, zl - 1), (x, y0, z + b["dep"] - 1.5), r))
            tools.append(A._box((x - r, min(y0 - sg * r, y + sg * (fy + 2)), zl - 1), (x + r, max(y0 - sg * r, y + sg * (fy + 2)), zl + wire + 0.2)))
        scr = [(x + sx * (hx - 3.5), y + sy * (hy - 4.5)) for sx in (1, -1) for sy in (1, -1)]
        cap = A._box((x - fx, y - fy, zl - 2.4), (x + fx, y + fy, zl - 0.02))
        cap = cut(cap, [A._cyl((u, v, zl - 4), (u, v, zl + 1), 1.65) for u, v in scr])
        tools += [A._cyl((u, v, zl - 1), (u, v, z + b["dep"] - 1.2), 1.25) for u, v in scr]
    return _keep_main(cut(q, tools)), cap


def wheel_solid(D, w, bore):
    """Rueda de una pieza: neumático redondeado, llanta rebajada con agujeros y cubo."""
    R, h, hub = D / 2, w / 2, max(bore + 2.6, 0.11 * D)
    rw = 0.70 * R
    P = [(bore, -h - 0.6), (hub, -h - 0.6), (hub + 0.8, -1.6), (rw - 1.2, -1.6), (rw, -0.78 * h), (0.80 * R, -h), (0.92 * R, -0.74 * h), (0.985 * R, -0.34 * h),
         (R, 0), (0.985 * R, 0.34 * h), (0.92 * R, 0.74 * h), (0.80 * R, h), (rw, 0.78 * h), (rw - 1.2, 1.6), (hub + 0.8, 1.6), (hub, h + 0.6), (bore, h + 0.6)]
    face = Face(Wire.make_polygon([(r, 0, z) for r, z in P], close=True))
    s = Solid.revolve(face, 360, Axis.Z)
    n, rm = 6, (hub + rw) / 2
    rh = min(0.32 * (rw - hub) + 1.0, rm * math.sin(math.pi / n) - 1.6)
    if rh > 1.5:
        s = cut(s, [A._cyl((rm * math.cos(a), rm * math.sin(a), -4), (rm * math.cos(a), rm * math.sin(a), 4), rh) for a in np.linspace(0, 2 * np.pi, n, endpoint=False)])
    return s.rotate(Axis.X, 90)


def spat_piece(d, w):
    """Carenado de rueda: gota hueca abierta por abajo (se imprime sobre esa abertura)."""
    D, B, x, y, z = w["D"], w["w"] + 9.0, w["x"], w["y"], w["z"]
    Lg = 1.75 * D
    T = [[0, 0.10, 0], [0.06, 0.52, 0], [0.18, 0.86, 0], [0.34, 1.0, 0], [0.55, 0.90, 0], [0.80, 0.50, 0], [1, 0.08, 0]]
    q = Pchip([r[0] for r in T], [r[1:] for r in T])
    zc, ht, hb = -0.02 * D, 0.64 * D, 0.42 * D

    def fn(X):
        v = q(X / Lg)[:, 0]
        k = np.minimum(1.0, v * 1.06) ** 0.7
        return np.column_stack([np.maximum(B / 2 * k, 0.8), np.full(len(X), zc), np.maximum(ht * v, 1.0), np.maximum(hb * v, 1.0), np.full(len(X), 2.2), np.full(len(X), 2.6)])
    b = TabBody(Lg, fn, B, ht + hb)
    s = chain_solid(b, b.chain(0, Lg), b.chain(2.5, Lg - 3.0, 1.2))
    s = Pos(x - 0.40 * Lg, y, z) * s
    r = (w.get("axle", d["gear"]["wire_d"]) + 0.3) / 2
    boss = A._cyl((x, y - B / 2 - 1, z), (x, y - w["w"] / 2 - 1.6, z), r + 2.6)
    boss2 = A._cyl((x, y + w["w"] / 2 + 1.6, z), (x, y + B / 2 + 1, z), r + 2.6)
    env = Pos(x - 0.40 * Lg, y, z) * b.loft(0.5, Lg - 0.5, 0.0)
    s = fuse(s, [common(boss, env), common(boss2, env)])
    cutp = A._box((x - Lg, y - B, z - 2 * D), (x + 2 * Lg, y + B, z - 0.24 * D))
    return _keep_main(cut(s, [cutp, A._cyl((x, y - B, z), (x, y + B, z), r)]))


def _tail_skid(d, F, g):
    """(patín, ranura) bajo la cola."""
    X, c = g["skid_x"], d["print"]["clear"]
    zb = F.bot(X)
    h = 14.0
    P = np.array([(X - 22, zb + 6), (X + 8, zb + 6), (X + 12, zb - h + 3), (X + 7, zb - h), (X - 1, zb - h), (X - 12, zb - 4)])
    s = prism(P, "y", -3, 3)
    s = _keep_main(cut(s, [F.loft(max(0, X - 40), min(F.Ln, X + 30), -0.05)]))
    lo = max(F.bot(X - 14), F.bot(X))
    dep = min(5.0, 0.5 * (F.top(X) - F.bot(X)))
    box = lambda k: A._box((X - 14 - k, -1.6 - k, min(F.bot(X - 14), F.bot(X)) - 2.0), (X + k, 1.6 + k, lo + dep + k))
    return fuse(s, [box(0)]), box(c)


def _skid(d, F, g):
    """(quilla de panza, [ranuras])."""
    x0, x1, c = g["x0"], g["x1"], d["print"]["clear"]
    Xs = np.linspace(x0, x1, 15)
    u = (Xs - x0) / (x1 - x0)
    drop = 9.0 * np.clip(np.minimum(u / 0.16, (1 - u) / 0.22), 0.0, 1.0) ** 0.6 + 0.8
    zb = np.array([F.bot(x) for x in Xs])
    zb = np.minimum(zb, np.interp(Xs, [x0, x1], [zb[0], zb[-1]]) + 50)
    P = np.vstack([np.c_[Xs, zb - drop], np.c_[Xs[::-1], zb[::-1] + 6]])
    s = _keep_main(cut(prism(P, "y", -3, 3), [F.loft(max(0, x0 - 5), min(F.Ln, x1 + 5), -0.05)]))
    slots, tabs = [], []
    for v in (0.22, 0.78):
        X = x0 + v * (x1 - x0)
        a, b = F.bot(X - 9), F.bot(X + 9)
        box = lambda k: A._box((X - 9 - k, -1.6 - k, min(a, b) - 2.5), (X + 9 + k, 1.6 + k, max(a, b) + 5 + k))
        tabs.append(box(0))
        slots.append(box(c))
    return fuse(s, tabs), slots


# ----------------------------------------------------------------------------------------------------------- flotadores
def float_body(Lf, wf, hf):
    row = table()["float"]
    d = {"fuselage": {"length": Lf, "width": wf, "height": hf, "nose": 0.2 * Lf, "wall": 0.8, "sections": row["sections"], "firewall": {"on": False}},
         "engines": {"layout": "none"}, "wing": {"x": 0, "root_chord": 0}}
    b = BodyFus.__new__(BodyFus)
    b.d, b.f, b.kind = d, d["fuselage"], "float"
    b.Ln, b.W, b.H, b.nose, b.row, b.eng, b.lay = Lf, wf, hf, 0.2 * Lf, row, d["engines"], "none"
    b.closed_nose, b.rear_fw, b.wall, b._v1, b._tl, b._cl, b.segs, b._xs, b.n = True, False, 0.8, None, None, dict(row["nose"]), [], None, 2.0
    b._segments()
    return b


def float_cuts(d, Lf):
    """Cortes del flotador para que cada trozo quepa de pie en la cama."""
    hz = min(d["print"]["bed"][2] - 4, 240.0) - d["print"]["tenon_len"]
    n = max(1, int(math.ceil(Lf / hz)))
    cs = [Lf * k / n for k in range(1, n)]
    st = 0.54 * Lf
    return [c + (22 if c >= st else -22) if abs(c - st) < 20 else c for c in cs]


def float_legs(d, F, g):
    """Patas de los flotadores (lado derecho): perfil en el plano YZ extruido 16 mm en X. [(id, X0, X1, polígono, [cajas de espiga])]."""
    f, out = g["float"], []
    b = float_body(f["L"], f["w"], f["h"])
    for i, u in enumerate((0.30, 0.62)):
        xl = u * f["L"]
        X = min(max(f["x"] + xl, 30.0), F.Ln - 30)
        xl = X - f["x"]
        z_in, z_deck = F.bot(X), f["zm"] + b.top(xl)
        yi = 0.45 * F.ab(X)[0]
        zi = max(F.z_at(X - 8, yi, False), F.z_at(X + 8, yi, False))
        out.append({"id": f"float_leg_R{i + 1}", "X": X, "xl": xl, "yi": yi, "zi": F.z_at(X, yi, False), "zit": zi + 6, "yo": f["y"], "zo": z_deck, "belly": z_in})
    return out, b


def _leg_poly(l, t=5.0):
    """Barra inclinada con los extremos verticales: del fuselaje (yi) al techo del flotador (yo)."""
    p, q = np.array([l["yi"], l["zi"] - 1.0]), np.array([l["yo"], l["zo"] + 5.0])
    return [bar2(p, q, t, t * 0.35), np.array([(l["yo"] - 9, l["zo"] - 1.5), (l["yo"] + 9, l["zo"] - 1.5), (l["yo"] + t / 2, l["zo"] + 7), (l["yo"] - t / 2, l["zo"] + 7)]),
            np.array([(l["yi"] - 7, l["zit"] - 5.5), (l["yi"] + 7, l["zit"] - 5.5), (l["yi"] + t / 2, l["zi"] - 5), (l["yi"] - t / 2, l["zi"] - 5)])]


def float_leg_piece(d, F, g, l, b):
    f, X, h = g["float"], l["X"], 8.0
    s = [prism(P, "x", X - h, X + h) for P in _leg_poly(l)]
    s = fuse(s[0], s[1:])
    fl = Pos(f["x"], f["y"], f["zm"]) * b.loft(max(0, l["xl"] - 30), min(b.Ln, l["xl"] + 30), -0.05)
    s = _keep_main(cut(s, [F.loft(max(0, X - 25), min(F.Ln, X + 25), -0.05), fl]))
    return fuse(s, [t for t in _leg_tabs(d, l, 0.0)])


def _leg_tabs(d, l, k):
    """(espiga al fuselaje, espiga al flotador) engordadas k."""
    X = l["X"]
    return [A._box((X - 6 - k, l["yi"] - 1.6 - k, l["zi"] - 3.5), (X + 6 + k, l["yi"] + 1.6 + k, l["zit"] + k)),
            A._box((X - 6 - k, l["yo"] - 1.6 - k, l["zo"] - 6 - k), (X + 6 + k, l["yo"] + 1.6 + k, l["zo"] + 2.5))]


def _float_pieces(d, F, g, slot0=0):
    f, pr = g["float"], d["print"]
    legs, b = float_legs(d, F, g)
    c, Lt, w = pr["clear"], pr["tenon_len"], 0.8
    st = [0.0] + float_cuts(d, f["L"]) + [f["L"]]
    n, out = len(st) - 1, []
    P = Pos(f["x"], f["y"], f["zm"])
    E = lambda X, o: (float(X), b.eroded(X, o)[0])
    v1 = f["L"] - w
    for i in range(n):
        if not A._want(slot0 + i):
            continue
        a, e = st[i], st[i + 1]
        o = b.chain(a, e)
        i0 = 1.5 if i == 0 else a
        if i < n - 1:
            o.append(([E(e, w + c), E(e + Lt - 1, w + c), E(e + Lt, w + c + 0.8)], True))
            q = e - Lt - 2.6
            inn = [([(X, _cone_p(b, X, w, 1.5)) for X in b.smooth_stations(i0, min(q, i0 + 0.3 * f["L"]))], False)] if i == 0 else []
            x = inn[-1][0][-1][0] if inn else i0
            inn += b.chain(x, q, w) if q - x > 0.5 else []
            inn += [([inn[-1][0][-1], E(e - Lt, w + c + 1.8)], True), ([E(X, w + c + 1.8) for X in (e - Lt, e, e + Lt)], True)]
        else:
            inn = b.chain(i0, v1, w) if i else [([(X, _cone_p(b, X, w, 1.5)) for X in b.smooth_stations(1.5, v1)], False)]
        s = P * chain_solid(b, o, inn)
        tools = [t for l in legs for t in [_leg_tabs(d, l, c)[1]]]
        s = _keep_main(cut(s, tools))
        nm = "Flotador derecho" + ("" if n == 1 else f" {i + 1}" + (" (proa)" if i == 0 else " (popa)" if i == n - 1 else ""))
        p = _pc(f"float_R{i + 1}", nm, "float", s, [(1, 0, 0), (-1, 0, 0)] if i == 0 else [(-1, 0, 0)], (30 * i, 40, -90),
                notes=["Hueco y cerrado: sella las juntas con epoxi y dale una mano de barniz para que no entre agua."],
                orient="De pie, con la proa hacia arriba" if i == 0 else "De pie sobre la cara del corte delantero (sin soportes)", wall=w, fallback=False,
                joints=([_jn(f"float_R{i}", "hueco (hembra)", f"X = {f['x'] + a:.0f} mm", Lt, c)] if i else []) +
                       ([_jn(f"float_R{i + 2}", "espiga (macho)", f"X = {f['x'] + e:.0f} mm", Lt, c)] if i < n - 1 else []))
        out += _pair(p)
    return out, n


# ----------------------------------------------------------------------------------------------------------- montantes
FA, FB, FV = 0.14, 0.60, 0.40


def _foot_frac(s, t, fr, half=7.0):
    """Fracción de cuerda del pie de un montante, corrida si cae sobre un larguero."""
    X = float(s.wpoint(t, fr)[0])
    a, c = float(s.wpoint(t, 0)[0]), s.chord(t)
    for sp in s.p.get("spars", []) or []:
        xs, r = a + sp["pos"] * c, sp["d"] / 2 + 1.6
        if abs(X - xs) < half + r:
            X = xs + (half + r) * (1 if X >= xs else -1)
    X = min(max(X, a + half + 3), a + 0.70 * c - half)
    return (X - a) / c


def _clear_y(d, surfs, y):
    """Corre la estación y (mm) de un montante para que no caiga en un corte ni en un quiebro. Devuelve y."""
    Lt = d["print"]["tenon_len"]
    bad = []
    for k, s in surfs.items():
        if k in ("wing", "wing2", "wing3"):
            bad += list(d["cuts"].get(k, [])) + list(s.breaks)
    L = min(s.L for s in wings_of(surfs))
    cand = [y] + [y + sg * v for v in range(2, 60, 2) for sg in (-1, 1)]
    for q in cand:
        if 12 < q < L - 12 and all(abs(q - b) > Lt + 7 for b in bad):
            return float(q)
    return float(y)


def strut_data(d, F, surfs):
    """Montantes: [{'id','kind','lo','hi','y',…}] entre pares de alas apiladas, tornapuntas y cabaña."""
    s = d.get("struts") or {}
    if not s.get("on"):
        return []
    out = []
    W = [surfs[k] for k in ("wing", "wing3", "wing2") if k in surfs and surfs[k].role in ("main", "middle", "upper", "lower")]
    W.sort(key=lambda q: q.wpoint(0, 0.25)[2])
    if s["kind"] == "wing":
        w = surfs.get("wing")
        if w is None or F is None:
            return []
        y = _clear_y(d, surfs, s["y"][0] * w.L)
        t = y / w.L
        fr = _foot_frac(w, t, 0.35, s["chord"] / 2 + 1)
        q, r = w.wpoint(t, fr, -1), w.wpoint(1e-6, 0.35)
        X = float(r[0])
        Xb = min(max(X, 20.0), F.Ln - 20)
        zb = F.bot(Xb) + 0.14 * F.H
        if q[2] - zb < 25:
            return []
        out.append({"id": "strut_R1", "kind": "wing", "surf": w, "st": y, "t": t, "frac": fr, "top": (float(q[0]), float(q[1]), float(q[2])),
                    "bot": (Xb, F.half_w(Xb, zb), zb)})
        return out
    if len(W) >= 2:
        for i, fy in enumerate(s["y"]):
            y = _clear_y(d, surfs, fy * min(q.L for q in W))
            for j, (lo, hi) in enumerate(zip(W[:-1], W[1:])):
                k = i * (len(W) - 1) + j + 1
                # en el ala de en medio (triplano) entra un montante por cada cara, uno frente a otro: espigas más cortas para que no se encuentren
                out.append({"id": f"strut_R{k}", "kind": s["kind"], "lo": lo, "hi": hi, "y": y, "short": {"hi": j < len(W) - 2, "lo": j > 0}, "move": y - fy * min(q.L for q in W)})
        if s.get("cabane") and F is not None:                   # cabaña: del lomo a la primera ala que queda por encima, y de ésa a la siguiente
            lo, n = None, 0
            for hi in W:
                x0 = float(hi.wpoint(0, 0.0)[0])
                zt = F.top(min(max(x0 + 0.3 * hi.cr, 0), F.Ln))
                zh = float(hi.wpoint(0, 0.3, -1)[2])
                if zh <= zt + 1:
                    if float(hi.wpoint(0, 0.3, 1)[2]) > zt + 1:
                        lo = hi                                 # medio enterrada en el lomo: la cabaña se apoya en ella
                    continue
                y = 0.36 * F.W
                c = d["fuselage"].get("canopy") or {}
                if lo is None and c.get("on") and c["kind"] in ("bubble", "razorback", "glider") and x0 - 5 < c["x0"] + c["len"] and x0 + 0.70 * hi.cr > c["x0"]:
                    y = max(y, min(c["w"] / 2 + s["t"] / 2 + 2.0, 0.46 * F.W))      # abraza la cúpula por fuera
                zb = zt if lo is None else float(lo.wpoint(0, 0.3, 1)[2])
                if zh - zb > 12:
                    n += 1
                    out.append({"id": "cabane_R" if n == 1 else f"cabane{n}_R", "kind": "N", "lo": lo, "hi": hi, "y": max(y, 7.0), "cabane": True})
                lo = hi
    return out


def _strut_feet(d, F, m):
    """Pies de un montante plano: dict 'lo'/'hi' → [(X, z de la piel, fracción)] delante y detrás."""
    y, out = m["y"], {}
    hi, lo = m["hi"], m["lo"]
    th = hi.station_at(y) / hi.L
    fr = (0.18, 0.56) if m["kind"] == "I" else (FA, FB)
    half = 6.0
    fh = [_foot_frac(hi, th, f, half + 1) for f in fr]
    out["hi"] = [(float(hi.wpoint(th, f)[0]), float(hi.wpoint(th, f, -1)[2])) for f in fh]
    out["thi"] = [hi.thick_at(th, f) for f in fh]
    if lo is None:                                              # cabaña: al techo del fuselaje
        X = [min(max(x, 14.0), F.Ln - 14) for x, _ in out["hi"]]
        out["lo"] = [(x, F.z_at(x, y)) for x in X]
        out["tlo"] = [8.0, 8.0]
    else:
        tl = lo.station_at(y) / lo.L
        fl = [_foot_frac(lo, tl, f, half + 1) for f in fr]
        out["lo"] = [(float(lo.wpoint(tl, f)[0]), float(lo.wpoint(tl, f, 1)[2])) for f in fl]
        out["tlo"] = [lo.thick_at(tl, f) for f in fl]
        if m["kind"] == "V":
            f = _foot_frac(lo, tl, FV, half + 1)
            q = (float(lo.wpoint(tl, f)[0]), float(lo.wpoint(tl, f, 1)[2]))
            out["lo"], out["tlo"] = [q], [lo.thick_at(tl, f)]
    return out


def _strut_tabs(d, F, m, k=0.0):
    """Espigas (cajas) de un montante: {'hi': [...], 'lo': [...]} engordadas k."""
    f, t = _strut_feet(d, F, m), d["struts"]["t"] / 2
    y = m["y"]
    tt = min(t, 2.0)
    out = {"hi": [], "lo": []}
    fr = {q: 0.40 if (m.get("short") or {}).get(q) else 0.55 for q in out}
    for x, z, th in [(x, z, th) for (x, z), th in zip(f["hi"], f["thi"])]:
        dep = min(7.0, fr["hi"] * th)
        out["hi"].append(A._box((x - 5 - k, y - tt - k, z - 3.5), (x + 5 + k, y + tt + k, z + dep + k)))
    for x, z, th in [(x, z, th) for (x, z), th in zip(f["lo"], f["tlo"])]:
        dep = min(7.0, fr["lo"] * th)
        out["lo"].append(A._box((x - 5 - k, y - tt - k, z - dep - k), (x + 5 + k, y + tt + k, z + 3.5)))
    return out


def strut_piece(d, F, m):
    """Montante plano entre dos alas (o del fuselaje al ala alta)."""
    s = d["struts"]
    c, t, y = s["chord"], s["t"], m["y"]
    f = _strut_feet(d, F, m)
    H = [np.array(p) for p in f["hi"]]
    Lo = [np.array(p) for p in f["lo"]]
    ext = 3.0
    bars = []
    up = lambda p: p + np.array([0, ext])
    dn = lambda p: p - np.array([0, ext])
    cb = c * (0.62 if m.get("cabane") else 1.0)
    if m["kind"] == "I":
        a, b, e, g = up(H[0]), up(H[1]), dn(Lo[1]), dn(Lo[0])
        mid = lambda p, q, r: p + (q - p) * r
        w = 0.24
        P = np.array([g - [6, 0], e + [6, 0], mid(e, b, .3) + (mid(g, a, .3) - mid(e, b, .3)) * w, mid(e, b, .7) + (mid(g, a, .7) - mid(e, b, .7)) * w, b + [6, 0], a - [6, 0],
                      mid(a, g, .3) + (mid(b, e, .3) - mid(a, g, .3)) * w, mid(a, g, .7) + (mid(b, e, .7) - mid(a, g, .7)) * w])
        shape = prism(P, "y", y - t / 2, y + t / 2)
    else:
        if m["kind"] == "V":
            bars = [(dn(Lo[0]), up(H[0])), (dn(Lo[0]), up(H[1]))]
        elif m["kind"] == "X":
            bars = [(dn(Lo[0]), up(H[1])), (dn(Lo[1]), up(H[0]))]
        else:
            bars = [(dn(Lo[0]), up(H[0])), (dn(Lo[1]), up(H[1])), (Lo[1] + [0, cb * 0.3], H[0] - [0, cb * 0.3])]
        polys = [bar2(p, q, cb if k < 2 else cb * 0.6) for k, (p, q) in enumerate(bars)]
        for q, sg in [(p, 1) for p in H] + [(p, -1) for p in Lo]:   # zapatas: ensanchan el apoyo contra la piel
            polys.append(np.array([(q[0] - 10, q[1] + sg * ext), (q[0] + 10, q[1] + sg * ext), (q[0] + cb * 0.4, q[1] - sg * 8), (q[0] - cb * 0.4, q[1] - sg * 8)]))
        ps = [prism(P if _ccw(P) else P[::-1], "y", y - t / 2, y + t / 2) for P in polys]
        shape = fuse(ps[0], ps[1:])
    tools = []
    for q in (m["hi"], m["lo"]):
        if q is not None:
            st = q.station_at(y)
            tools.append(foil_solid(q, max(0.0, st - 12), min(q.L, st + 12), 0.05))
    if m["lo"] is None:
        xs = [p[0] for p in Lo]
        tools.append(F.loft(max(0, min(xs) - 30), min(F.Ln, max(xs) + 30), -0.05))
    shape = _keep_main(cut(shape, tools), 0.9)
    tb = _strut_tabs(d, F, m)
    return fuse(shape, tb["hi"] + tb["lo"])


def _ccw(P):
    x, y = P[:, 0], P[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)) > 0


def _wing_strut_tabs(d, m, k=0.0):
    c, t = d["struts"]["chord"] / 2, min(d["struts"]["t"], 4.0) / 2
    X, y, z = m["top"]
    Xb, yb, zb = m["bot"]
    dep = min(7.0, 0.55 * m["surf"].thick_at(m["t"], m["frac"]))
    return (A._box((X - c + 1.5 - k, y - t - k, z - 3.5), (X + c - 1.5 + k, y + t + k, z + dep + k)),
            A._box((Xb - c + 1.5 - k, yb - 6 - k, zb - t - k), (Xb + c - 1.5 + k, yb + 3.5, zb + t + k)))


def wing_strut_piece(d, F, m):
    """Tornapunta de ala alta: barra de sección chord × t del costado del fuselaje al intradós, con zapatas y espigas."""
    c, t = d["struts"]["chord"] / 2, d["struts"]["t"]
    X, y, z = m["top"]
    Xb, yb, zb = m["bot"]
    def sweepx(P):
        """El perfil YZ se inclina en X siguiendo la barra (de Xb abajo a X arriba)."""
        f = lambda yy: Xb + (X - Xb) * (yy - yb) / max(y - yb, 1e-6)
        lo = np.array([(f(q[0]) - c, q[0], q[1]) for q in P])
        return A._loft([lo, lo + np.array([2 * c, 0, 0])])
    p, q = np.array([yb, zb]), np.array([y, z])
    polys = [bar2(p - (q - p) / np.linalg.norm(q - p) * 3, q + (q - p) / np.linalg.norm(q - p) * 3, t),
             np.array([(y - 9, z + 2.5), (y - t / 2, z - 7), (y + t / 2, z - 7), (y + 9, z + 2.5)]),
             np.array([(yb - 3, zb - 8), (yb + 7, zb - t / 2), (yb + 7, zb + t / 2 + 1), (yb - 3, zb + 8)])]
    ps = [sweepx(P if _ccw(P) else P[::-1]) for P in polys]
    s = fuse(ps[0], ps[1:])
    w = m["surf"]
    s = _keep_main(cut(s, [foil_solid(w, max(0, m["st"] - 16), min(w.L, m["st"] + 16), 0.05), F.loft(max(0, Xb - 25), min(F.Ln, Xb + 25), -0.05)]), 0.9)
    return fuse(s, list(_wing_strut_tabs(d, m)))


# ----------------------------------------------------------------------------------------------------------- tubos de cola
def boom_data(d, F, surfs):
    """Tubos de cola: {'d','y','z','x0','x1','sides','mounts':(xa, xb)} o None."""
    f = d["fuselage"]
    if F is not None and getattr(F, "kind", "") == "pod_boom":
        b = f["boom"]
        return {"d": b["d"], "y": 0.0, "z": F.zc(F.Ln), "x0": F.Ln - 52, "x1": b["x1"], "sides": 1}
    b = f.get("booms") or {}
    if not b.get("on"):
        return None
    s = surfs.get("wing")
    y = min(b["y"], s.L - 15)
    t = s.station_at(y) / s.L
    a, e = s.wpoint(t, 0.06), s.wpoint(t, 0.80)
    zs = [float(s.wpoint(t, q, -1)[2]) for q in np.linspace(0.06, 0.80, 12)]
    z = b["z"] if b.get("z") is not None else min(zs) - b["d"] / 2 - 2.4
    return {"d": b["d"], "y": y, "z": z, "x0": b["x0"], "x1": b["x1"], "sides": 2, "xa": float(a[0]), "xb": float(e[0]), "t": t, "surf": s}


def _boom_tabs(d, b, k=0.0):
    s, out = b["surf"], []
    for fr in (0.16, 0.56):
        fr = _foot_frac(s, b["t"], fr, 9.0)
        p = s.wpoint(b["t"], fr, -1)
        dep = min(7.0, 0.55 * s.thick_at(b["t"], fr))
        out.append(A._box((p[0] - 8 - k, b["y"] - 2 - k, p[2] - 3), (p[0] + 8 + k, b["y"] + 2 + k, p[2] + dep + k)))
    return out


def boom_mount_piece(d, b):
    """Soporte bajo el ala: túnel para el tubo con dos espigas al ala y 2 tornillos prisioneros."""
    c, r, s = d["print"]["clear"], b["d"] / 2, b["surf"]
    zt = max(float(s.wpoint(b["t"], q, -1)[2]) for q in np.linspace(0.06, 0.80, 12)) + 4
    w = r + 3.0
    P = [(-w, b["z"] - 0.4 * r), (-0.62 * w, b["z"] - r - 2.4), (0.62 * w, b["z"] - r - 2.4), (w, b["z"] - 0.4 * r), (w, zt), (-w, zt)]
    P = np.array([(b["y"] + u, v) for u, v in P])
    body = prism(P, "x", b["xa"], b["xb"])
    st = b["t"] * s.L
    body = _keep_main(cut(body, [foil_solid(s, max(0, st - 2 * w - 6), min(s.L, st + 2 * w + 6), 0.05)]), 0.5)
    body = fuse(body, _boom_tabs(d, b))
    hole = A._cyl((b["xa"] - 5, b["y"], b["z"]), (b["xb"] + 5, b["y"], b["z"]), r + c / 2)
    scr = [A._cyl((x, b["y"], b["z"]), (x, b["y"], b["z"] - r - 6), 1.25) for x in (b["xa"] + 14, b["xb"] - 14)]
    return _keep_main(cut(body, [hole] + scr))


def tail_mount_piece(d, F, surfs, b):
    """Soporte de la cola abrazado al tubo: bloque con túnel y ranuras para el estabilizador y la deriva."""
    c, r = d["print"]["clear"], b["d"] / 2
    tails = [surfs[k] for k in ("htail", "vtail") if k in surfs]
    y0 = b["y"]
    w = r + 3.0
    xs, zs, cutters = [], [b["z"]], []
    for s in tails:
        if s.vert:
            q = s.wpoint(0.0, 0.0)
            if abs(q[1] - y0) > w + 4:
                continue
            a, e, zq = float(q[0]), float(s.wpoint(0.0, 1.0)[0]), float(q[2])
            ext = min(s.L, max(12.0, b["z"] + r + 16 - zq))
            cutters.append(foil_solid(s, 0.0, ext, c))
            zs.append(zq + 6)
            w = max(w, float(s.thick_at(0.0, 0.3)) / 2 + 2.4)
        else:
            st = min(max(s.station_at(y0), 0.0), s.L)
            if y0 > abs(s.wpoint(1.0, 0.4)[1]) + w:
                continue
            t = st / s.L
            a, e = float(s.wpoint(t, 0.0)[0]), float(s.wpoint(t, 1.0)[0])
            hi, lo = float(s.wpoint(t, 0.3, 1)[2]), float(s.wpoint(t, 0.3, -1)[2])
            zs += [hi + 2.6, lo - 2.6]
            if y0 > w + 6:
                qs = [foil_solid(s, max(0.0, st - 1.8 * w - 8), min(s.L + c, st + 1.8 * w + 8), c)]
            else:                                               # cola en V: las dos mitades con su inglete, como las hace aircraft.Surf
                qs = s.seats(min(s.L, w + 8), c) if s.roll else foil_both(s, min(s.L, w + 8), c)
            for q in qs:
                cutters.append(q)
        xs += [a, e]
    if not xs:
        return None
    xa = min(xs) - 9.0                                          # por delante queda macizo: une lo de arriba con lo de abajo
    xb = min([a + 0.64 * (e - a) for a, e in zip(xs[0::2], xs[1::2])] + [b["x1"] + 2])      # y por detrás no llega a los timones
    if xb - xa < 25:
        return None
    zl, zh = min(b["z"] - r - 2.4, min(zs)), max(b["z"] + r + 2.4, max(zs))
    k = min(3.0, 0.4 * w)
    P = np.array([(y0 - w, zl + k), (y0 - w + k, zl), (y0 + w - k, zl), (y0 + w, zl + k), (y0 + w, zh - k), (y0 + w - k, zh), (y0 - w + k, zh), (y0 - w, zh - k)])
    body = prism(P, "x", xa, xb)
    hole = A._cyl((xa - 5, y0, b["z"]), (xb + 5, y0, b["z"]), r + c / 2)
    body = cut(body, cutters)
    body = cut(body, [hole])
    body = cut(body, [A._cyl((x, y0, b["z"]), (x, y0, zl - 1), 1.25) for x in (xa + 8, xb - 8)])
    return _keep_main(body, 0.08)


# ----------------------------------------------------------------------------------------------------------- ganchos que llama aircraft.py
def _plan(d, F, surfs):
    """Todo lo que cuelga del avión, colocado (barato: sin sólidos)."""
    return {"nac": nacelles(d, F, surfs), "gear": gear_layout(d, F, surfs), "struts": strut_data(d, F, surfs), "boom": boom_data(d, F, surfs) if F is not None else None,
            "edf": edf_data(d, F) if getattr(F, "v3", False) else None}


def ctrl_blocks(d, kind, surf):
    """Tramos (mm de semiala) sin mandos: detrás de una góndola que llega cerca del borde de fuga."""
    if kind != "wing" or not d.get("engines"):
        return []
    out = []
    for n in nacelles(d, None, {"wing": surf}):
        if n["kind"] == "prop":
            h = 0.30 * n["D"] + 2
            if n["x"] + n["N"] > float(surf.wpoint(n["s"] / surf.L, 0.70)[0]):
                out.append((n["s"] - h, n["s"] + h))
    return out


def wing_tools(d, kind, surf):
    """Lo que hay que quitar de un ala o cola (mundo, lado derecho): [(herramienta, engordada | None)]."""
    if not (d["fuselage"].get("v3") or d.get("struts") or d.get("gear") or d.get("engines")):
        return []
    surfs = A.surfaces(d)
    surfs[kind] = surf
    F = make_fus(d)
    P, out = _plan(d, F, surfs), []
    c = d["print"]["clear"]
    if kind in ("wing", "wing2", "wing3"):
        for i, n in enumerate(P["nac"]):
            if n["kind"] == "prop" and kind == "wing":
                out += _prop_nacelle_wing(d, n, P["nac"][i - 1] if i else None)
            elif n["kind"] == "edf" and n["mount"] == "wing" and kind == "wing":
                out.append(_pod_tab(d, n)[1])
            elif n["kind"] == "pylon" and n["on"] == kind:
                out.append((_pylon_tool(d, n, F, surfs, c), _pylon_tool(d, n, F, surfs, c + 1.2)))
        for m in P["struts"]:
            if m["kind"] == "wing":
                if kind == "wing":
                    out.append((_wing_strut_tabs(d, m, c)[0], _wing_strut_tabs(d, m, c + 1.2)[0]))
                continue
            for side, w in (("hi", m["hi"]), ("lo", m["lo"])):
                if w is not None and w.kind == kind:
                    out += list(zip(_strut_tabs(d, F, m, c)[side], _strut_tabs(d, F, m, c + 1.2)[side]))
        g = P["gear"]
        for b in (g or {}).get("blocks", []):
            if b["host"] == kind:
                out.append(_block_tools(d, F, surfs, b))
        if g and g.get("tip") and kind == "wing":
            out.append((_tip_tab(g, c), _tip_tab(g, c + 1.2)))
        b = P["boom"]
        if b and b["sides"] == 2 and kind == "wing":
            out += list(zip(_boom_tabs(d, b, c), _boom_tabs(d, b, c + 1.2)))
    if kind == "wing" and tw.y(d):
        out += twin_wires(d, surf)
    b = P["boom"]
    if kind in ("htail", "vtail") and b:                        # el tubo pasa a través de la cola si se cruzan
        y0 = b["y"]
        h = lambda k: A._cyl((b["x0"], y0, b["z"]), (b["x1"] + 2, y0, b["z"]), b["d"] / 2 + c / 2 + k)
        out.append((h(0), h(1.2)))
        out[-1][0].m3d_pass = y0 < 1                             # tubo central: los largueros de la cola empiezan a su lado
    if P["edf"]:
        out.append((edf_tunnel(P["edf"], F), edf_tunnel(P["edf"], F, 1.2)))
        out[-1][0].m3d_pass = True
    if kind in ("htail", "vtail"):
        for n in P["nac"]:
            if n["kind"] == "edf" and n["mount"] == "tail":
                e = d["engines"]["edf_d"] / 2 + 6
                out.append((A._cyl((n["x"] - 3, n["y"], n["z"]), (n["x"] + n["N"] + 3, n["y"], n["z"]), e), None))
    return [(a, g) for a, g in out if a is not None]


def twin_wires(d, s):
    """Dos cuerpos: paso de cables por dentro del ala, de uno al otro, entre los dos tubos (Ø8, atraviesa costillas y llave), con una salida Ø12 hacia abajo en el centro de cada cuerpo."""
    y, xs = tw.y(d), sorted(q["pos"] for q in s.p.get("spars") or [])
    f = next(((a + b) / 2 for a, b in zip(xs[:-1], xs[1:]) if 0.25 < (a + b) / 2 < 0.6), 0.45 if not xs or abs(xs[0] - 0.45) > 0.1 else 0.55)
    r = min(4.0, (s.thick_at(1e-6, f) - 2 * (s.p["structure"]["wall"] + 0.6)) / 2)
    if r < 2.4:
        return []
    p, q, lo = s.wpoint(1e-6, f), s.wpoint(y / s.L, f), s.wpoint(y / s.L, f, -1)
    return [(A._cyl((p[0], -d["print"]["tenon_len"] - 3.0, p[2]), (q[0], y + 5.0, q[2]), r), None), (A._cyl((q[0], y, q[2]), (q[0], y, lo[2] - 3), 6.0), None)]


def seats(d, surfs):
    """Lo que hay que quitar del fuselaje, además de las superficies: bloques del tren, montantes, pilón, patines, patas de flotador."""
    F = make_fus(d)
    if F is None or not getattr(F, "v3", False):
        return []
    P, out, c = _plan(d, F, surfs), [], d["print"]["clear"]
    both = lambda s: [s, s.mirror(Plane.XZ)]
    if F.kind == "profile":
        g = P["gear"]
        return [_profile_leg_slot(d, F, g, c)] if g and g["kind"] in ("tricycle", "taildragger") else []
    for n in P["nac"]:
        if n["kind"] == "pylon":                                # aunque se apoye en el ala: donde el lomo asoma por encima, la columna lo atraviesa
            out.append(_pylon_tool(d, n, F, surfs, c))
        elif n["kind"] == "edf" and n["mount"] == "tail":
            out += both(_pod_tab(d, n, F)[1][0])
    for m in P["struts"]:
        if m["kind"] == "wing":
            out += both(_wing_strut_tabs(d, m, c)[1])
        elif m["lo"] is None:
            for t in _strut_tabs(d, F, m, c)["lo"]:
                out += both(t)
    sp = amphi.data(d, F)
    if sp:
        for s in amphi.slots(d, F, sp):
            out += both(s)
    g = P["gear"]
    if g:
        out += [_block_tools(d, F, surfs, b)[0] for b in g["blocks"] if b["host"] == "fuselage"]
        if g.get("skid_x"):
            out.append(_tail_skid(d, F, g)[1])
        if g["kind"] == "skid":
            out += _skid(d, F, g)[1]
        if g["kind"] == "floats":
            for l in float_legs(d, F, g)[0]:
                out += both(_leg_tabs(d, l, c)[0])
    return out


def _profile_leg_slot(d, F, g, c):
    w = g["wheels"][0]
    r = (d["gear"]["wire_d"] + c) / 2
    z = F.bot(w["x"]) + 7
    return A._cyl((w["x"], -F.W, z), (w["x"], F.W, z), r)


def _tip_tab(g, k):
    t = g["tip"]
    x = t["x"] + 0.45 * t["L"]
    return A._box((x - 9 - k, t["y"] - 1.6 - k, t["zw"] - 3), (x + 9 + k, t["y"] + 1.6 + k, t["zw"] + 6 + k))


def _tip_float(d, F, surfs, g):
    """(flotador de punta, montante)."""
    t, c, s = g["tip"], d["print"]["clear"], surfs["wing"]
    b = float_body(t["L"], t["w"], t["h"])
    P = Pos(t["x"], t["y"], t["zm"])
    v1 = t["L"] - 0.8
    body = P * chain_solid(b, b.chain(0, t["L"]), [([(X, _cone_p(b, X, 0.8, 1.5)) for X in b.smooth_stations(1.5, v1)], False)])
    x = t["x"] + 0.45 * t["L"]
    zd = t["zm"] + b.top(0.45 * t["L"])
    pole = prism(ell2(x, t["y"], 12, 3.0, 2.0, 28), "z", zd - 5, t["zw"] + 8)
    shoe = prism(ell2(x, t["y"], 17, 7.0, 2.0, 28), "z", t["zw"] - 4, t["zw"] + 8)
    st = g["tip"]["st"]
    pole = _keep_main(cut(fuse(pole, [shoe]), [foil_solid(s, max(0, st - 16), min(s.L, st + 16), 0.05)]), 0.9)
    pole = fuse(pole, [_tip_tab(g, 0.0)])
    env = P * b.loft(1, t["L"] - 1, 0.3)
    sock = common(env, prism(ell2(x, t["y"], 13.6, 4.6, 2.0, 28), "z", zd - 7, zd + 5))
    body = _keep_main(cut(fuse(body, [sock]), [prism(ell2(x, t["y"], 12 + c, 3.0 + c, 2.0, 28), "z", zd - 5 - c, zd + 20)]))
    return body, pole


def components(d, F, surfs):
    """[(nombre, comp)] con las piezas de cuerpo que no son superficies ni fuselaje (mismo formato que aircraft._components)."""
    if F is None and not d.get("engines"):
        return []
    v3 = bool(getattr(F, "v3", False))
    P = _plan(d, F, surfs)
    c, pr = d["print"]["clear"], d["print"]
    comps = []
    base = A._ck("body", 5, {k: v for k, v in d.items() if k not in ("name", "paint")})

    def add(name, fn):
        def run():
            t0, w = time.time(), []
            ps = fn(w)
            return {"pieces": ps, "warns": w, "info": {"time_s": round(time.time() - t0, 2)}}
        comps.append((name, A._memo(A._comp_cache, A._ck(name, base), run, 24)))

    if v3 and d["fuselage"]["cowl"]["kind"] != "none" and not F.closed_nose and F.kind != "profile":
        def f_cowl(w):
            nm = {"round": "Carenado del motor", "radial": "Carenado radial", "scoop": "Carenado con toma"}[d["fuselage"]["cowl"]["kind"]]
            return [_pc("cowl", nm, "cowl", cowl_piece(d, F), [(-1, 0, 0), (1, 0, 0)], (-45, 0, 0), wall=COWL_WALL,
                        orient="De pie sobre la boca (sin soportes)", joints=[_jn("fus_1", "faldón con 4 tornillos", "X = 0–8 mm", 8, c)],
                        notes=["Encaja en el rebaje del morro y se sujeta con 4 tornillos M2 × 6 autorroscantes.", "Tiene entradas de aire delante y salida abajo para enfriar el motor."])]
        add("cowl", f_cowl)
    for n in P["nac"]:
        def f_nac(w, n=n):
            if n["kind"] == "pylon":
                pod, col = _pylon_parts(d, n, F, surfs)
                on = "ala" if n["on"] != "fuselage" else "fuselaje"
                return [_pc("nacelle_1", "Góndola del motor", "nacelle", pod, [(1, 0, 0) if n["push"] else (-1, 0, 0)], (0, 0, 130), wall=_wall(d),
                            orient="De pie sobre la cara del motor (sin soportes)", joints=[_jn("pylon", "hueco (hembra)", "abajo", 8, c)],
                            notes=["El motor se atornilla a la cara delantera; los cables bajan por dentro del pilón."]),
                        _pc("pylon", "Pilón del motor", "nacelle", col, [(0, 0, -1), (0, 0, 1)], (0, 0, 90), wall=1.4, orient="De pie sobre su zapata",
                            joints=[_jn("nacelle_1", "espiga (macho)", "arriba", 8, c)], notes=[f"Hueco para los cables. Entra 5 mm en el {on} y se pega por la zapata con epoxi."])]
            if n["kind"] == "edf":
                p = _pc(n["id"], "Góndola de turbina derecha", "nacelle", _edf_pod(d, n, F), [(-1, 0, 0), (1, 0, 0)], (0, 40, -40), solid=False, wall=1.6,
                        orient="De pie sobre la boca (sin soportes)", joints=[_jn("wing_R1" if n["mount"] == "wing" else "fus_1", "espiga del pilón", "arriba" if n["mount"] == "wing" else "al costado", 7, c)],
                        notes=[f"Mete la turbina de {d['engines']['edf_d']:g} mm por delante hasta el tope y sujétala con un tornillo M3. Los cables salen por el pilón."])
                return _pair(p)
            num = f" {n['i']}" if len(P["nac"]) > 1 else ""
            p = _pc(n["id"], f"Góndola derecha{num}", "nacelle", _prop_nacelle(d, n), [(-1, 0, 0)], (-60, 30, 0), wall=_wall(d),
                    orient="De pie sobre el cortafuegos (sin soportes)", joints=[_jn("wing_R1", "silla de pegado", f"Y = {n['y']:.0f} mm", None, c)],
                    notes=["Se desliza por el borde de ataque y se pega al ala con epoxi. Los cables pasan por el agujero del ala hasta el fuselaje."])
            return _pair(p)
        add("nacelle" if n["i"] == 1 else f"nacelle{n['i']}", f_nac)
    if P["edf"]:
        def f_edf(w):
            g = P["edf"]
            r = None if g.get("mouth") else _pc("intake_R", "Toma de aire derecha", "duct", intake_piece(d, F, g, surfs), [(-1, 0, 0), (1, 0, 0)], (0, 40, 0), wall=1.2, orient="De pie sobre la boca (sin soportes)",
                    joints=[_jn("fus_2", "superficie de pegado", f"X = {g['Xi']:.0f} mm", None, 0.05)], notes=["Se pega al costado, centrada en el hueco del fuselaje, con epoxi por todo el borde."])
            ts = duct_tails(d, F, g)
            grid = [_pc("intake_grid", "Rejilla de la boca", "duct", intake_grid(F), [(-1, 0, 0), (1, 0, 0)], (-35, 0, 0), solid=True, orient="Plana sobre la cama (sin soportes)",
                        joints=[_jn("fus_1", "superficie de pegado", "dentro del labio", 1.2, 0.15)],
                        notes=["Para que no entren piedras ni césped en la turbina: se pega por dentro del labio, a ras. Quita algo de empuje."])] if g.get("mouth") else []
            return (grid if g.get("mouth") else _pair(r)) + [_pc(i, nm, "duct", q, [(1, 0, 0), (-1, 0, 0)], (90 + 40 * k, 0, 0), wall=1.0, orient="De pie sobre su borde trasero (sin soportes)",
                                   joints=[_jn(f"fus_{len(d['cuts']['fuselage']) + 1}", "pestaña de pegado", f"X = {F.Ln:.0f} mm", 2, 0.4)] if k == len(ts) - 1 else [],
                                   notes=["Entra por detrás hasta tocar la turbina y se pega por la pestaña de la tobera."] +
                                         (["Une las dos mitades del tubo a tope con cinta de aluminio."] if len(ts) > 1 else [])) for k, (i, nm, q) in enumerate(ts)]
        add("duct", f_edf)
    g = P["gear"]
    if g:
        if g["wheels"]:
            def f_gear(w):
                return _gear_pieces(d, F, surfs, g, w)
            add("gear", f_gear)
        elif g["kind"] == "skid":
            add("gear", lambda w: [_pc("skid_1", "Patín de panza", "gear", _skid(d, F, g)[0], [(0, 1, 0)], (0, 0, -40), solid=True, orient="Tumbado de lado (sin soportes)",
                                       joints=[_jn("fus_1", "2 espigas", "panza", 5, c)], notes=["Se pega bajo la panza; ponle una tira de cinta para que resbale."])])
        elif g["kind"] == "floats":
            def f_legs(w):
                legs, b = float_legs(d, F, g)
                out = []
                for i, l in enumerate(legs):
                    out += _pair(_pc(l["id"], f"Pata derecha del flotador {i + 1}", "strut", float_leg_piece(d, F, g, l, b), [(-1, 0, 0)], (0, 25, -50), solid=True,
                                     orient="Tumbada sobre su perfil (sin soportes)", joints=[_jn("fus_1", "espiga (macho)", "panza", 6, c), _jn("float_R1", "espiga (macho)", "techo del flotador", 6, c)],
                                     notes=["Pega primero las cuatro patas al fuselaje y luego los flotadores, comprobando que queden paralelos."]))
                return out
            add("float", lambda w: _float_pieces(d, F, g)[0])
            add("float_legs", f_legs)
        elif g.get("tip"):
            def f_tip(w):
                b, pole = _tip_float(d, F, surfs, g)
                return _pair(_pc("tipfloat_R", "Flotador de punta derecho", "float", b, [(1, 0, 0), (-1, 0, 0)], (0, 60, -50), wall=0.8, orient="De pie, con la proa hacia arriba",
                                 joints=[_jn("tipstrut_R", "hueco (hembra)", "techo", 5, c)], notes=["Hueco y cerrado: séllalo con epoxi o barniz."])) + \
                    _pair(_pc("tipstrut_R", "Montante derecho del flotador", "strut", pole, [(0, 0, 1), (0, 1, 0)], (0, 60, -20), solid=True,
                              joints=[_jn("tipfloat_R", "espiga (macho)", "abajo", 5, c), _jn("wing_R1", "espiga (macho)", "intradós", 6, c)], orient="De pie sobre la zapata"))
            add("float", f_tip)
    sp = amphi.data(d, F) if v3 else None
    if sp:
        add("sponson", lambda w: _pair(_pc("sponson_R", "Aleta flotante derecha", "float", amphi.piece(d, F, sp), [(0, 1, 0)], (0, 60, -30), wall=0.8,
                                           orient="De pie sobre la punta, con las espigas hacia arriba (sin soportes)", joints=[_jn("fus_2", "2 espigas y pegado", "costado del casco", 8, c)],
                                           notes=["Hueca y cerrada: séllala con epoxi o barniz y ponle una vuelta de cola por todo el borde, que ahí toca el agua."])))
    if P["struts"]:
        def f_st(w):
            out = []
            for m in P["struts"]:
                if m["kind"] == "wing":
                    out += _pair(_pc(m["id"], "Tornapunta derecho", "strut", wing_strut_piece(d, F, m), [(0, -(m["top"][2] - m["bot"][2]), m["top"][1] - m["bot"][1]), (-1, 0, 0)], (0, 25, -30), solid=True,
                                     orient="Tumbado sobre su cara ancha", joints=[_jn("fus_1", "espiga (macho)", "costado", 6, c), _jn("wing_R1", "espiga (macho)", f"Y = {m['top'][1]:.0f} mm", 7, c)],
                                     notes=["Pega primero la espiga del fuselaje y después la del ala."]))
                    continue
                cab = m.get("cabane")
                nm = "Montante de cabaña derecho" + (" (alto)" if m["id"] != "cabane_R" else "") if cab else "Montante derecho" + (f" {m['id'].split('_R')[1]}" if sum(1 for q in P["struts"] if not q.get("cabane")) > 1 else "")
                out += _pair(_pc(m["id"], nm, "strut", strut_piece(d, F, m), [(0, 1, 0)], (0, 10 if cab else 30, 30), solid=True, orient="Tumbado, plano sobre la cama (sin soportes)",
                                 joints=[_jn("fus_1" if m["lo"] is None else f"{m['lo'].kind}_R1", "2 espigas", "abajo", 7, c), _jn(f"{m['hi'].kind}_R1", "2 espigas", "arriba", 7, c)],
                                 notes=["Sus espigas entran en los huecos del ala: fija solas la separación y el decalaje."]))
            return out
        add("struts", f_st)
    b = P["boom"]
    if b:
        def f_b(w):
            out = []
            if b["sides"] == 2:
                out += _pair(_pc("boom_mount_R", "Soporte derecho del tubo de cola", "boom_mount", boom_mount_piece(d, b), [(-1, 0, 0)], (0, 20, -45), solid=True,
                                 orient="De pie sobre su cara delantera (sin soportes)", joints=[_jn("wing_R1", "2 espigas y pegado", f"Y = {b['y']:.0f} mm", 7, c)],
                                 notes=["Se pega bajo el ala; el tubo entra apretado y se fija con 2 tornillos M3 × 6."]))
            t = tail_mount_piece(d, F, surfs, b)
            if t is None:
                w.append("El tubo de cola no llega a la cola: alárgalo o acerca la cola para poder montarla.")
            else:
                nm = "Soporte de la cola"
                p = _pc("tail_mount_R" if b["sides"] == 2 else "tail_mount", nm + (" derecho" if b["sides"] == 2 else ""), "boom_mount", t, [(-1, 0, 0)], (60, 0, -25), solid=True,
                        orient="De pie sobre su cara delantera (sin soportes)", notes=["Abraza el tubo de carbono: alinéalo con el ala y fíjalo con 2 tornillos M3 × 6 y una gota de epoxi."],
                        joints=[_jn("htail_R1", "ranura", "cola", None, c), _jn("vtail_1", "ranura", "cola", None, c)])
                out += _pair(p) if b["sides"] == 2 else [p]
            return out
        add("boom_mount", f_b)
    return comps


def _gear_pieces(d, F, surfs, g, w):
    c, r = d["print"]["clear"], d["gear"]
    out, prof = [], F.kind == "profile"
    for b in g["blocks"]:
        if prof:
            continue                                            # en la tabla el alambre atraviesa un agujero reforzado
        q, cap = _block_piece(d, F, surfs, b, r["wire_d"])
        side = b["id"].endswith("_R")
        nm = {"gear_block": "Bloque del tren principal", "gear_block_R": "Bloque del tren derecho", "gear_block_N": "Bloque de la rueda de morro",
              "gear_block2": "Segundo bloque del tren principal", "gear_block2_R": "Segundo bloque del tren derecho"}[b["id"]]
        p = _pc(b["id"], nm, "gear", q, [(0, 0, -1)], (0, 0, -35), solid=True, orient="Sobre su cara plana de abajo (sin soportes)",
                joints=[_jn("fus_1" if b["host"] == "fuselage" else f"{b['host']}_R1", "tapón con pestaña", f"X = {b['x']:.0f} mm", b["dep"], c)],
                notes=["Se mete desde fuera y se pega con epoxi: la pestaña reparte el golpe del aterrizaje."] +
                      ([] if b.get("plain") else ["El alambre se fija con un prisionero M3 por delante."] if cap is None else []))
        out += _pair(p) if side else [p]
        if cap is not None:
            p = _pc(b["id"].replace("block", "cap"), nm.replace("Bloque", "Tapita").replace("Segundo bloque", "Segunda tapita"), "gear", cap, [(0, 0, -1)], (0, 0, -50), solid=True, orient="Plana sobre la cama",
                    joints=[_jn(b["id"], "4 tornillos", "abajo", None, None)], notes=["Sujeta el alambre en su ranura con 4 tornillos M3 × 10."])
            out += _pair(p) if side else [p]
    if g.get("plate"):
        q = _pc("gear_leg", "Pata plana del tren", "gear", plate_piece(d, g), [(-1, 0, 0)], (0, 0, -60), solid=True, orient="Tumbada de lado, para que se doble dentro de la capa (sin soportes)",
                joints=[_jn("gear_block", "4 tornillos", "abajo", None, None)],
                notes=["Imprímela en PETG, con 6 perímetros: el LW-PLA y el PLA se pueden partir aquí.", f"4 tornillos M3 × {g['plate']['screw']} la sujetan al bloque; el eje de cada rueda es un tornillo M4 × {g['plate']['bolt']} con tuerca de freno.",
                       "Repartir el golpe entre dos patas es una cuenta: faltan pruebas."])
        q["material"] = "petg"
        out.append(q)
    for q in g["wheels"]:
        s = Pos(q["x"], q["y"], q["z"]) * wheel_solid(q["D"], q["w"], (q.get("axle", r["wire_d"]) + 0.3) / 2)
        main = q["id"] == "wheel_R"
        p = _pc(q["id"], "Rueda derecha" if main else "Rueda de morro", "wheel", s, [(0, 1, 0)], (0, 25 if main else 0, -70), solid=True, orient="Tumbada, plana sobre la cama",
                notes=["Neumático y llanta en una pieza. En TPU rebota mejor; si no, pega una junta tórica o cinta de goma alrededor."])
        out += _pair(p) if main else [p]
        if r["spats"] and main:
            p = _pc("spat_R", "Carenado de rueda derecho", "gear", spat_piece(d, q), [(0, 0, -1)], (0, 40, -60), wall=1.2, orient="Sobre su abertura de abajo (sin soportes)",
                    notes=["El eje lo atraviesa de lado a lado; una gota de cianoacrilato en el alambre evita que gire."])
            out += _pair(p)
    if g.get("skid_x") and not prof:
        s, _ = _tail_skid(d, F, g)
        out.append(_pc("tail_skid", "Patín de cola", "gear", s, [(0, 1, 0)], (30, 0, -40), solid=True, orient="Tumbado de lado (sin soportes)", joints=[_jn("fus_1", "espiga (macho)", f"X = {g['skid_x']:.0f} mm", 5, c)]))
    return out


# ----------------------------------------------------------------------------------------------------------- lo que se compra
def _poly_tube(P, r):
    P = [np.asarray(p, float) for p in P]
    return _merge([_tube_mesh(a, b, r, None, 12) for a, b in zip(P[:-1], P[1:]) if np.linalg.norm(b - a) > 0.05])


def _bends(P):
    """Largo total y ángulos de doblado (grados que se dobla el alambre) de una línea quebrada."""
    P = [np.asarray(p, float) for p in P]
    seg = [b - a for a, b in zip(P[:-1], P[1:])]
    ang = [math.degrees(math.acos(np.clip(float(u @ v) / (np.linalg.norm(u) * np.linalg.norm(v)), -1, 1))) for u, v in zip(seg[:-1], seg[1:])]
    return float(sum(np.linalg.norm(s) for s in seg)), [round(a) for a in ang], [round(float(np.linalg.norm(s)), 1) for s in seg]


def extras(d, F, surfs):
    """Hélices, motores, turbinas, tubos, alambres y ejes (no se imprimen), en el mundo."""
    if not (d["fuselage"].get("v3") or d.get("engines")):
        return []
    P, out, e = _plan(d, F, surfs), [], d.get("engines") or {}

    def put(kind, group, name, mesh, both, **kw):
        out.append(dict(kind=kind, group=group, name=name, mesh=mesh, **kw))
        if both:
            q = dict(kw)
            for k in ("y",):
                if k in q:
                    q[k] = -q[k]
            out.append(dict(kind=kind, group=group, name=name, mesh=_mirror_m(mesh), **q))
    for m in motors(d, F, surfs):
        two = m["sides"] == 2
        grp = "nacelle" if m.get("n") else "fuselage"
        if m["kind"] == "prop":
            x1 = m["x"] + m["dir"] * e["motor_len"]
            put("motor", grp, f"Motor eléctrico Ø{e['motor_d']:g} × {e['motor_len']:g} mm (bancada {e['pattern']})", _tube_mesh((m["x"], m["y"], m["z"]), (x1, m["y"], m["z"]), e["motor_d"] / 2, None, 24),
                two, d=e["motor_d"], length=e["motor_len"], x=round(m["x"], 1), y=round(m["y"], 1), z=round(m["z"], 1))
            put("prop", grp, f"Hélice de {e['prop_d'] / 25.4:.0f} pulgadas (Ø{e['prop_d']:g} mm)", _tube_mesh((m["prop_x"] - 1, m["y"], m["z"]), (m["prop_x"] + 1, m["y"], m["z"]), e["prop_d"] / 2, None, 48),
                two, d=e["prop_d"], length=2, x=round(m["prop_x"], 1), y=round(m["y"], 1), z=round(m["z"], 1), dir=m["dir"])
        else:
            n = m["n"]
            a, b = n["x"] + 0.14 * n["N"], n["x"] + 0.52 * n["N"]
            put("edf", grp, f"Turbina EDF de {e['edf_d']:g} mm", _tube_mesh((a, n["y"], n["z"]), (b, n["y"], n["z"]), e["edf_d"] / 2 + 1.2, None, 32), True, d=e["edf_d"], length=round(b - a, 1),
                x=round(a, 1), y=round(n["y"], 1), z=round(n["z"], 1))
    g = P["edf"]
    if g:
        put("edf", "duct", f"Turbina EDF de {g['D']:g} mm", _tube_mesh((g["x"] + 0.2, 0, g["z"]), (g["x"] + g["len"], 0, g["z"]), g["D"] / 2 + 1.2, None, 32), False, d=g["D"], length=g["len"],
            x=round(g["x"], 1), y=0.0, z=round(g["z"], 1))
    b = P["boom"]
    if b:
        ln = b["x1"] - b["x0"]
        put("tube", "boom_mount", f"Tubo de carbono Ø{b['d']:g} × {ln:.0f} mm (cola)", _tube_mesh((b["x0"], b["y"], b["z"]), (b["x1"], b["y"], b["z"]), b["d"] / 2, max(b["d"] / 2 - 1, 0.5), 24), b["sides"] == 2,
            d=b["d"], length=round(ln, 1), y=round(b["y"], 1), z=round(b["z"], 1))
    r = P["gear"]
    if r and r["wheels"]:
        wd = d["gear"]["wire_d"]
        for q in r["wheels"]:
            if q.get("axle"):                                   # pata plana: el eje es un tornillo
                y = q["y"] - q["w"] / 2 - (5.2 if d["gear"]["spats"] else 1.6) - r["plate"]["t"]
                put("axle", "wheel", f"Tornillo M4 × {r['plate']['bolt']} mm con tuerca de freno (eje)", _tube_mesh((q["x"], y - 2.5, q["z"]), (q["x"], y + r["plate"]["bolt"], q["z"]), 2.0, None, 16), True, d=4, length=r["plate"]["bolt"])
                continue
            if q.get("leg2"):
                ln, ang, seg = _bends(q["leg2"])
                put("wire", "gear", f"Alambre de acero Ø{wd:g} × {ln:.0f} mm (segunda pata del tren)", _poly_tube(q["leg2"], wd / 2), True, d=wd, length=round(ln, 1), bends=ang, segments=seg)
            leg = _profile_leg(F, q) if F.kind == "profile" else q["leg"]
            ln, ang, seg = _bends(leg)
            nm = "tren principal" if q["id"] == "wheel_R" else "rueda de morro"
            ty = getattr(F, "ty", 0.0)
            if ty:
                nm = "una rueda en cada cuerpo"
                leg = [(p[0], p[1] + ty, p[2]) for p in leg]
            put("wire", "gear", f"Alambre de acero Ø{wd:g} × {ln:.0f} mm ({nm})", _poly_tube(leg, wd / 2), q["id"] == "wheel_R" or bool(ty), d=wd, length=round(ln, 1), bends=ang, segments=seg)
            y = q["y"] + q["w"] / 2 + 3
            put("axle", "wheel", f"Prisionero con agujero de Ø{wd:g} mm", _tube_mesh((q["x"], y if q["id"] == "wheel_R" else ty - q["w"] / 2 - 5, q["z"]), (q["x"], (y + 3) if q["id"] == "wheel_R" else ty - q["w"] / 2 - 2, q["z"]), wd / 2 + 2.2, wd / 2, 16),
                q["id"] == "wheel_R" or bool(ty), d=wd, length=3)
    if r and r["kind"] == "floats":
        f = r["float"]
        for l in float_legs(d, F, r)[0]:
            put("wire", "float", f"Varilla de carbono Ø4 × {2 * l['yo']:.0f} mm (entre flotadores)", _tube_mesh((l["X"] + 14, -l["yo"], f["zm"]), (l["X"] + 14, l["yo"], f["zm"]), 2.0, None, 14), False, d=4, length=round(2 * l["yo"], 1))
    return out


def _profile_leg(F, q):
    z = F.bot(q["x"]) + 7
    x, y, za = q["x"], q["y"], q["z"]
    return [(x, 0, z), (x, F.W / 2 + 4, z), q["leg"][-2], q["leg"][-1]]


# ----------------------------------------------------------------------------------------------------------- comprobaciones
def prop_clearance(d, F, surfs):
    """mm libres entre la punta de la hélice más baja y el suelo (o la línea de panza si no hay tren); None sin hélices."""
    if F is None:
        return None
    g = gear_layout(d, F, surfs)
    ps = [m for m in motors(d, F, surfs) if m["kind"] == "prop"]
    if not ps:
        return None
    ground = g["ground"] if g else None
    if ground is None:
        return None
    return round(min(m["z"] for m in ps) - d["engines"]["prop_d"] / 2 - ground, 1)


def checks(d, F, surfs):
    """Avisos de holguras y encajes (en español, con la medida que falta)."""
    if F is None:
        return []
    P, out, e = _plan(d, F, surfs), [], d.get("engines") or {}
    ps = [m for m in motors(d, F, surfs) if m["kind"] == "prop"]
    R = e.get("prop_d", 0) / 2
    g = P["gear"]
    cl = prop_clearance(d, F, surfs)
    if cl is not None and cl < 10 and g["kind"] != "skid":
        out.append(f"La hélice queda a {cl:.0f} mm del {'agua' if g['kind'] in ('floats', 'hull') else 'suelo'}: alarga el tren {12 - cl:.0f} mm o usa una hélice más pequeña.")
    for m in ps:
        x = m["prop_x"]
        if m["sides"] == 2:
            gap = m["y"] - R - (F.ab(min(max(x, 0), F.Ln))[0] if -5 <= x <= F.Ln else 0)
            if -5 <= x <= F.Ln and gap < 8:
                out.append(f"Las hélices casi tocan el cuerpo ({gap:.0f} mm libres): separa los motores {8 - gap:.0f} mm o baja el diámetro.")
        elif 0 < x < F.Ln:
            gap = m["z"] - R - F.top(x)
            if gap < 5:
                out.append(f"La hélice del pilón toca el cuerpo: sube el pilón {5 - gap:.0f} mm.")
        for s in surfs.values():
            if s.vert:
                q = s.wpoint(0.0, 0.0)
                if abs(q[1]) - m["y"] < R and float(s.wpoint(0, 0)[0]) - 6 < x < float(s.wpoint(0, 1)[0]) + 6 and q[2] < m["z"] + R:
                    out.append("La hélice toca la deriva: aleja el motor o la cola.")
                continue
            t = min(max(s.station_at(max(m["y"], 0.0)), 0), s.L) / s.L
            a, b, z = float(s.wpoint(t, 0)[0]), float(s.wpoint(t, 1)[0]), float(s.wpoint(t, 0.3)[2])
            if a - 5 < x < b + 5 and abs(z - m["z"]) < R + 6:
                nm = {"wing": "el ala", "wing2": "la segunda ala", "wing3": "la tercera ala", "htail": "el estabilizador"}[s.kind]
                out.append(f"La hélice toca {nm}: mueve el motor o usa una hélice más pequeña.")
    two = sorted(m["y"] for m in ps if m["sides"] == 2)
    if len(two) == 2 and two[1] - two[0] < 2 * R + 8:
        out.append(f"Las hélices de cada lado se tocan entre sí: hacen falta {2 * R + 8 - (two[1] - two[0]):.0f} mm más entre góndolas (o hélices más pequeñas).")
    if tw.y(d) and 2 * tw.y(d) < 2 * R + 40:
        out.append(f"Las hélices casi se tocan: separa los cuerpos {2 * R + 40 - 2 * tw.y(d):.0f} mm o usa hélices más pequeñas.")
    if tw.y(d) and tw.one_leg(d) > tw.S_C:
        out.append(f"El tubo que cabe dentro del ala (Ø{tw.tube_d(d):g} mm) se queda corto si el avión cae sobre un solo cuerpo.")
    if not tw.y(d) and two and 2 * two[0] < 2 * R + 8:
        out.append("Las hélices izquierda y derecha se tocan en el centro: separa las góndolas.")
    n = P["edf"]
    if n:
        if n.get("mouth") and n["a_in"] < 0.9 * n["afan"]:
            out.append(f"La boca del morro es pequeña para la turbina ({100 * n['a_in'] / n['afan']:.0f} % de su área; hace falta un 90 %): haz el cuerpo más ancho y más alto.")
        elif n["a_in"] < 0.9 * n["afan"]:
            out.append(f"Las tomas de aire son pequeñas ({n['a_in'] / 100:.0f} cm², la turbina pide {0.9 * n['afan'] / 100:.0f}): súbelas en «Tomas» o usa una turbina menor.")
        if min(F.ab(n["x"])) < n["D"] / 2 + 6:
            out.append(f"La turbina de {n['D']:g} mm no cabe en el cuerpo: hazlo al menos {n['D'] + 16:.0f} mm de ancho y de alto.")
        for s in wings_of(surfs):
            for x in np.linspace(n["x"], min(n["x"] + n["len"], F.Ln), 5):
                a, b = surf_z(s, x, 0, -1), surf_z(s, x, 0, 1)
                if a is not None and a < n["z"] + n["D"] / 2 + 2 and b > n["z"] - n["D"] / 2 - 2:
                    out.append("El ala cruza la turbina: súbela, bájala o mueve la turbina hacia atrás.")
                    break
        for cx in d["cuts"]["fuselage"]:
            if n["x"] - 4 - d["print"]["tenon_len"] < cx < n["x"] + 1:
                out.append(f"Un corte del cuerpo (X = {cx:.0f}) cae justo en el asiento de la turbina: muévelo unos 20 mm.")
    if g and g["wheels"]:
        w = g["wheels"][0]
        if g["kind"] == "taildragger" and w["x"] > g["cg"] - 0.08 * g["mac"]:
            out.append("Las ruedas quedan muy cerca del CG: el avión puede volcar de morro al frenar.")
        if g.get("leg_why"):
            out.append(g["leg_why"])
        if len(g["wheels"]) > 1 and w["x"] < g["cg"] + 0.03 * g["mac"]:
            out.append("El tren principal queda por delante del CG: el avión se sentaría de cola.")
    f = d["fuselage"]
    can, ht = f.get("canopy") or {}, f["hatch"]
    fk = getattr(F, "kind", "classic")
    if fk != "profile":
        for s in wings_of(surfs):
            a, b = float(s.wpoint(0, 0)[0]), float(s.wpoint(0, 1)[0])
            for nm, on, x0, x1 in (("La cabina", can.get("on") and can.get("kind") not in ("cabin", "airliner"), can.get("x0", 0), can.get("x0", 0) + can.get("len", 0)),
                                   ("La tapa de batería", ht["on"] and ht.get("side", "top") == "top", ht["x0"], ht["x0"] + ht["len"])):
                if on and min(x1, b) - max(x0, a) > 22:
                    xm = (max(x0, a) + min(x1, b)) / 2
                    z = surf_z(s, xm, 0, 1)
                    lo = surf_z(s, xm, 0, -1)
                    room = max(can.get("h", 0), 20.0) if can.get("kind") == "open" and nm == "La cabina" else 0.0       # el piloto necesita sitio por encima
                    if z is not None and z > F.top(xm) - 0.35 * F.ab(xm)[1] and lo < F.top(xm) + room:
                        out.append(f"{nm} se cruza con el ala: muévela hacia delante o hacia atrás.")
    for m in P["struts"]:
        if m.get("cabane"):
            for x, z in (_strut_feet(d, F, m)["lo"] if m["lo"] is None else []):
                for on, x0, x1 in ((can.get("on") and can.get("kind") not in ("cabin", "airliner") and m["y"] < can.get("w", 0) / 2 + 2, can.get("x0", 0), can.get("x0", 0) + can.get("len", 0)), (ht["on"] and ht.get("side", "top") == "top", ht["x0"], ht["x0"] + ht["len"])):
                    if on and x0 - 7 < x < x1 + 7:
                        out.append("Un montante de cabaña apoya sobre la cabina o la tapa: mueve la tapa o el decalaje del ala alta.")
                        break
        elif abs(m.get("move", 0)) > 3:
            out.append(f"El montante se corrió {abs(m['move']):.0f} mm para no caer en un corte del ala.")
    if tw.y(d):                                                 # dos cuerpos: el ala, recta hasta pasarlos, y tiene que llegar la cola
        y1, w0 = tw.straight_to(d), surfs["wing"]
        if any(b < y1 - 1 for b in w0.breaks) or w0.tw or abs(w0.chord(y1 / w0.L) - w0.cr) > 2 or abs(w0.xle(y1 / w0.L) - w0.x0) > 2:
            out.append("El ala tiene que ser recta hasta pasar los cuerpos: sin torsión, sin quiebros y con la misma cuerda.")
        if d["htail"]["span"] / 2 < tw.y(d) + 10:
            out.append(f"El estabilizador no llega a los dos cuerpos: hazlo de al menos {2 * tw.y(d) + 70:.0f} mm.")
    s = d.get("struts") or {}
    if s.get("on") and s["kind"] == "wing" and not P["struts"]:
        out.append("La tornapunta no cabe: hace falta un ala alta, bien por encima de la panza.")
    sp = amphi.data(d, F)
    for st in F.steps if sp else ():
        for cx in d["cuts"]["fuselage"]:
            if st - d["print"]["tenon_len"] - 2 < cx < st + 3:
                out.append(f"Un corte del cuerpo (X = {cx:.0f}) cae en el escalón del casco: muévelo unos {d['print']['tenon_len'] + 8:.0f} mm.")
    if sp and any(amphi.hit(sp, lambda x, y, side, s=s: surf_z(s, x, y, side)) for s in wings_of(surfs)):
        out.append("El ala choca con las aletas flotantes del casco: súbela.")
    if d.get("gear", {}).get("kind") == "hull" and not getattr(F, "row", {}).get("hull"):
        out.append("El tren «casco» sólo flota con el cuerpo «Casco de hidroavión»: elige ese cuerpo o pon flotadores.")
    return list(dict.fromkeys(out))


# ----------------------------------------------------------------------------------------------------------- LEEME
def readme_shopping(d):
    """Qué comprar para los cuerpos v3."""
    if not (d["fuselage"].get("v3") or d.get("engines")):
        return []
    surfs, F = A.surfaces(d), make_fus(d)
    L, seen = [], {}
    for x in extras(d, F, surfs):
        seen[x["name"]] = (seen.get(x["name"], (0,))[0] + 1, x)
    for nm, (n, x) in seen.items():
        t = f"{n} × {nm}"
        if x.get("bends"):
            t += ". Tramos " + " / ".join(f"{v:.0f}" for v in x["segments"]) + " mm; se dobla " + ", ".join(f"{a}°" for a in x["bends"]) + " en cada unión."
        L.append(t)
    f = d["fuselage"]
    if (f.get("cowl") or {}).get("kind", "none") != "none":
        L.append(f"{8 if tw.y(d) else 4} × tornillo M2 × 6 autorroscante (carenado)")
    g = gear_layout(d, F, surfs) if F is not None else None
    if g and g["blocks"]:
        k = sum((2 if b["id"].endswith("_R") else 1) for b in g["blocks"] if not b["id"].endswith("_N"))
        L.append(f"4 × tornillo M3 × {g['plate']['screw']} (pata plana del tren)" if g.get("plate") else f"{4 * k} × tornillo M3 × 10 (tapitas del tren)") if k or not tw.y(d) else L.append("2 × prisionero M3 × 5 (sujetan el alambre de cada rueda en su bloque)")
    if (d.get("engines") or {}).get("layout") == "edf":
        L.append("4 × tornillo M3 × 8 (asiento de la turbina)")
    if (f.get("canopy") or {}).get("hatch") and f["canopy"]["on"]:
        L.append(f"{4 if tw.y(d) else 2} × imán de 6 × 2 mm (cierre de la cabina)")
    if tw.y(d):
        L.append("Una de las dos hélices, inversa (gira al revés que la otra). Si no la encuentras, sirven dos iguales.")
        L.append("2 × variador y 2 × batería iguales, una en cada cuerpo, y 1 × cable en Y para dar el mismo gas a los dos variadores.")
    return L


def readme_steps(d):
    """Pasos de montaje de los cuerpos v3."""
    if not (d["fuselage"].get("v3") or d.get("engines")):
        return []
    L, f, e, g, s = [], d["fuselage"], d.get("engines") or {}, d.get("gear") or {}, d.get("struts") or {}
    lay = e.get("layout")
    b = f.get("booms") or {}
    if tw.y(d):
        L.append("Motores: uno en cada morro, girando al revés el uno del otro. Cada cuerpo lleva su variador y su batería; el receptor, en el derecho. Lleva el gas a los dos variadores "
                 "con un cable en Y y quita el hilo rojo de UNO de ellos. Los cables pasan de un cuerpo al otro por dentro del ala.")
    if f.get("kind") == "pod_boom":
        L.append("Tubo de cola: líjalo un poco, mételo en el casquillo de la góndola con epoxi y desliza detrás el soporte de la cola. Alinea la cola con el ala antes de que seque.")
    if b.get("on"):
        L.append("Tubos de cola: pega los dos soportes bajo el ala (sus espigas los centran), mete los tubos y, detrás, los soportes de la cola. Mide que los dos tubos salgan lo mismo.")
    if s.get("on"):
        L.append("Tornapuntas: con el ala ya puesta, pega primero la espiga del fuselaje y luego la del ala." if s["kind"] == "wing" else
                 "Montantes: presenta el ala de arriba en seco sobre los montantes, comprueba que las dos alas queden paralelas vistas de frente y pega las espigas.")
    if lay in ("twin", "quad"):
        L.append("Góndolas: pasa los cables por el agujero del ala hasta el fuselaje, desliza cada góndola por el borde de ataque y pégala. Haz girar las hélices de cada lado en sentidos contrarios.")
    elif lay == "pylon":
        L.append("Pilón: pega la zapata, pasa los cables por dentro, encaja la góndola encima y atornilla el motor.")
    elif lay == "edf":
        L.append("Turbina: métela por la tapa de la panza, atorníllala a su asiento, y mete el tubo de escape por detrás hasta tocarla. " +
                 ("El aire entra por la boca del morro: deja libre el paso por dentro y pega la rejilla si vas a despegar de pista." if (kinds().get(f.get("kind")) or {}).get("nose_intake") else "Pega las tomas de aire a los costados."))
    elif lay == "edf_pods":
        L.append("Turbinas: mete cada una por la boca de su góndola hasta el tope, pasa el cable por el pilón y pega la espiga.")
    if (f.get("cowl") or {}).get("kind", "none") != "none":
        L.append("Carenado: con el motor ya puesto, encájalo en el rebaje del morro y ponle sus 4 tornillos. La hélice va delante, sin rozar.")
    c = f.get("canopy") or {}
    if c.get("on"):
        if c["kind"] == "open":
            L.append("Cabina abierta: pega el parabrisas en su ranura y el apoyacabezas detrás del hueco. Un piloto de juguete queda muy bien.")
        elif c["kind"] in ("cabin", "airliner"):
            L.append("Ventanas: están grabadas 0,4 mm; píntalas con rotulador acrílico negro o azul siguiendo el borde.")
        elif c["hatch"]:
            L.append("Cabina: es la tapa de la batería. Mete la lengüeta delantera y ciérrala detrás con un imán o cinta.")
        else:
            L.append("Cabina: apóyala en sus labios y pégala con poco pegamento." + (" Que no quede floja: aquí la batería entra por la tapa del morro." if ((kinds().get(f.get("kind")) or {}).get("canopy") or {}).get("fix") else ""))
    k, sp = g.get("kind"), (f.get("sponsons") or {}).get("on")
    if k in ("tricycle", "taildragger"):
        lg = (gear_layout(d, make_fus(d), A.surfaces(d)) or {}).get("leg") if g.get("leg") else None
        L.append("Tren: una rueda debajo de cada cuerpo. Pega los bloques desde fuera, dobla el alambre con las medidas de la lista, mételo en su agujero y fíjalo con el prisionero." if tw.y(d) else
                 "Tren: pega el bloque desde fuera y atornilla debajo la pata plana. Imprímela en PETG, con 6 perímetros: el LW-PLA y el PLA se pueden partir aquí. Pon cada rueda en su tornillo M4 con una tuerca de freno, sin apretar del todo, para que gire."
                 + (" La rueda de morro va con alambre, como siempre." if k == "tricycle" else "") if lg == "plate" else "Tren: pega los bloques desde fuera, dobla el alambre con las medidas de la lista, colócalo en la ranura y atornilla la tapita. Pon la rueda y un prisionero a cada lado." +
                 (" Ata el segundo alambre al pie del primero con hilo de cobre fino y epoxi, o suéldalos. Repartir el golpe entre dos patas es una cuenta: faltan pruebas." if lg == "brace" else ""))
        if k == "taildragger":
            L.append("Patín de cola: pégalo en su ranura bajo la cola.")
    elif k == "skid":
        L.append("Patín de panza: pégalo en sus dos ranuras y cúbrelo con cinta para que resbale.")
    elif k == "floats":
        L.append("Flotadores: une los trozos con epoxi, barnízalos, pega las patas al fuselaje y luego los flotadores, paralelos entre sí y con el rediente bajo el CG.")
    elif k == "hull" and not sp:
        L.append("Hidroavión: sella por dentro las juntas del casco con epoxi y barniz, y pega los flotadores de punta con sus montantes.")
    if sp:
        L.append("Anfibio: sella por dentro las juntas del casco con epoxi y barniz. Aletas flotantes (los flotadores de los lados): mete las espigas de cada una en su costado, pégala con cola por todo el borde y mira de frente que las dos queden a la misma altura. Pruébalo primero en agua en calma y sin viento: estas aletas sujetan menos que unos flotadores en las puntas del ala.")
        if k in ("tricycle", "taildragger"):
            L.append("Con ruedas fijas, úsalo desde pista: en el agua las ruedas frenan y lo pueden volcar.")
    if f.get("kind") == "profile" and lay == "nose" and f["firewall"]["on"]:
        L.append("Bancada del motor: mete sus dos mejillas a los lados de la tabla, pégalas con epoxi y atornilla el motor cuando haya secado.")
    if f.get("kind") == "profile":
        L.append("Fuselaje de tabla: pega los trozos a media madera sobre una mesa plana, pasa el ala por su ranura y refuerza las uniones con epoxi.")
    return L
