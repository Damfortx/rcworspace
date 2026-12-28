"""Las alas de foam_wing.py en el resto del taller: la vista 3D de los aviones clásicos y las alas volantes (`wing3d` en /foam) y, para
PicaSim, el vuelo, la masa y el dibujo de lo que de verdad se construye (no del perfil teórico).

`wing3d` lleva las mismas entradas que `model3d` (foam_v3._model3d), sólo con las piezas del ala: la página las pone en lugar de su ala
aproximada. En las chapas de «maciza lijada» se dibuja ya lijada.
"""
import re

import numpy as np

from mech3d import foamboard as fb, foam_wing as fw


class _W:
    """Lo justo que necesitan foam_v3.Skin y compañía de un ala clásica: colocar puntos de la sección en el avión."""
    fin_slots = ()

    def __init__(self, wc):
        self.wc, self.S, self.t = wc, wc.S, wc.t

    def world(self, y, x, z):
        x = np.atleast_1d(np.asarray(x, float))
        return self.S.to_world(self.S.place(y / self.wc.L, np.c_[x, np.broadcast_to(z, x.shape)]))


def adapt(wc):
    return wc.__dict__.setdefault("_w3", _W(wc))


def add_skin(wc, p, a, kw):
    """`foam_wing._sk` en un ala clásica: la piel se guarda aparte (`p.w3`), para no cambiar nada a quien mira `p.sols`."""
    from mech3d import foam_v3 as v3
    p.__dict__.setdefault("w3", []).append(v3.Skin(adapt(wc), *a, **kw))


def _plates(wc, parts):
    """KFm y maciza: las capas, cada una hasta la bisagra, y el mando aparte."""
    from mech3d import foam_v3 as v3
    t, W = wc.t, adapt(wc)
    solid = wc.tech == "solid"
    for i, (y0, y1) in enumerate(wc._fwtr, start=1):
        by = {p.role: p for p in parts if p.id.endswith(f"_{i}") and p.__dict__.get("role") in ("skin", "step", "dbl")}
        ys = wc.stations(y0, y1, wc.extra_stations(), step=40.0)
        ends = sorted({y0, y1} | {v for c in wc.ctrls for v in (c["sa"], c["sb"]) if y0 < v < y1})
        fs = fw.step_at(wc, 0.5 * (y0 + y1))

        def z(y, k):                                         # altura del canto k (0 = cara de abajo, 1 = entre capas…)
            if solid:
                f = lambda x: fw.plate_face(wc, y, x)
                return (lambda x: f(x)[1]) if k == 0 else (lambda x: np.minimum(f(x)[1] + t, f(x)[0])) if k == 1 else (lambda x: f(x)[0])
            return lambda x: fw.plate_face(wc, y, x)[1] + k * t
        for a, b in zip(ends[:-1], ends[1:]):
            c = next((c for c in wc.ctrls if c["sa"] - 1e-6 <= a and b <= c["sb"] + 1e-6), None)
            Y = [y for y in ys if a - 1e-6 <= y <= b + 1e-6]
            if len(Y) < 2 or "skin" not in by:
                continue
            xe = (lambda y, c=c: wc.hinge_at(c, y) * wc.chord(y)) if c else wc.x_be
            v = by["skin"].__dict__.setdefault("w3", [])
            v.append(v3.Skin(W, Y, lambda y: (0.0, xe(y) - (0.4 if c else 0.0), z(y, 0), z(y, 1)), K=20))
            if c:
                Yc = [min(max(y, a + 0.8), b - 0.8) for y in Y]
                v.append(v3.Skin(W, Yc, lambda y: (xe(y) + 0.4, wc.x_be(y), z(y, 0), z(y, 1)), group="ctrl", K=6))
        for r, k in (("step", 1), ("dbl", 2)):
            if r in by:
                f = fs if r == "step" else fw.dbl_at(wc)
                by[r].__dict__.setdefault("w3", []).append(v3.Skin(W, ys, lambda y: (0.0, min(f * wc.chord(y), wc.x_be(y) - 2), z(y, k), z(y, k + 1)), K=16))


def _ribs(wc, parts):
    from mech3d import foam_v3 as v3
    W = adapt(wc)
    st = fw.rib_stations(wc)
    for p in parts:
        if p.__dict__.get("role") == "rib":
            m = re.fullmatch(r"rib_(\d+)([abc]?)", p.id)
            y = st[int(m[1]) - 1]
            O, U, V = W.world(y, [0.0], 0.0)[0], W.world(y, [1.0], 0.0)[0], W.world(y, [0.0], 1.0)[0]
            C = np.asarray(fw.rib_shapes(wc, y, *fw._tr_of(wc, y))["abc".find(m[2] or "a")], float)      # (el plano ya la tiene corrida a su esquina)
            p.w3 = [v3.Sol([C], v3.Flat(O, U - O, V - O), -wc.t / 2, wc.t / 2)]


def _rods(wc):
    from mech3d import foam_v3 as v3
    W, L = adapt(wc), []
    for u, v in wc._fwtr:
        e = min(v, wc.__dict__.get("rod_end", 0.0))
        for _, dx, sg in (wc.__dict__.get("rods") or []) if e - u > 20 else ():
            q = []
            for y in (u, e):
                x = wc.spar_x(y, u, v) + dx
                f = float(fw.face(wc, y, x, sg)) if wc.method == "ft_fold" else float(fw.plate_face(wc, y, np.array([x]))[0 if sg > 0 else 1][0])
                q.append(W.world(y, [x], f - sg * (fw.ROD / 2 + 0.4))[0])
            L.append(v3.Rod(q, fw.ROD / 2))
    return L


def wing3d(wc, parts):
    """[{id, part, num, name, group, mesh, e}] del ala de un avión clásico o un ala volante con técnica nueva (después de numerar las piezas)."""
    from mech3d import foam_v3 as v3
    ps = [p for p in parts if p.__dict__.get("role") in ("skin", "top", "nose", "web", "rear", "low", "front", "rib", "step", "dbl")]
    if wc.method != "ft_fold":
        for p in ps:
            p.__dict__.pop("w3", None)
        _plates(wc, ps)
    _ribs(wc, ps)

    class Q:                                                 # (lo que mira _model3d de una pieza)
        def __init__(self, p):
            self.id, self.name, self.name_mirror, self.group, self.num, self.sols = p.id, p.name, p.name_mirror, p.group, p.num, p.__dict__.get("w3", [])
    R = _rods(wc)
    return v3._model3d([Q(p) for p in ps], [("wing_rods", "Varillas del ala (se compran)", "rod", R)] if R else [])


def mass_items(model, parts, foam, tape_g, W):
    """Lo que pesa cada cosa de foamboard y en qué X (mm) está, para el equilibrio de la página: [{k, m, x}]. `model` = model3d del avión."""
    at = {}
    for m in model:
        V, I = np.array(m["mesh"]["v"], float).reshape(-1, 3), np.array(m["mesh"]["i"], int).reshape(-1, 3)
        if len(I):
            T = V[I]
            a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
            q = at.setdefault(m["part"], [0.0, 0.0])
            q[0] += a.sum()
            q[1] += float(a @ T[:, :, 0].mean(1))
    out = {}
    for p in parts:
        if p.foam and p.group != "template" and p.id in at and at[p.id][0] > 0:
            g, x = sum(fw.part_mass(p, foam)) * p.qty, at[p.id][1] / at[p.id][0]
            k = getattr(p, "wing", None) or (p.group if p.group in ("htail", "vtail", "float", "gear", "wheel", "strut", "boom", "nacelle", "canopy", "cowl") else "fuselage")
            q = out.setdefault(k, [0.0, 0.0])
            q[0] += g
            q[1] += g * x
    tot = sum(q[0] for q in out.values()) or 1.0
    f = 1 + tape_g / tot                                     # la cinta, repartida como la espuma
    R = [{"k": k, "m": round(q[0] * f, 1), "x": round(q[1] / q[0], 1)} for k, q in out.items() if q[0] > 0]
    for k, w in W.items():
        if w.tech and w.__dict__.get("rod_g"):
            R.append({"k": "rods", "m": round(w.rod_g, 1), "x": round(float(w.xle(0.3 * w.L) + w.spar_x(0.3 * w.L, 0.0, w.L)), 1)})
    return R


# ------------------------------------------------------------------------------------------------------------ PicaSim
def fw_wing(d, foam):
    """Ala volante o clásica con la técnica que pide el diseño → wc, con sus piezas en `wc.pieces`. Con un método de antes, el ala de siempre."""
    wc, ctx = fb.WingCtx(d, foam), fb._ctx()
    fw.setup_classic(wc, d, foam)
    wc.pieces, _ = fb.wing_parts(wc, ctx)
    return wc


def built_at(wc, y):
    """(α0 en grados, cm0, grosor, curvatura) de lo construido en la estación y, en fracciones de cuerda; None si el ala es de las de antes."""
    if wc is None or not wc.tech:
        return None
    a = fw.aero(wc, min(max(y, 2.0), wc.L - 2.0))["built"]
    return a["alpha0"], a["cm0"], a["thick_pct"] / 100, a["camber_pct"] / 100


def mass_g(p, foam):
    """Gramos de una copia de una pieza sin cola ni cinta (como en los planos: sin el papel y la espuma que se quitan)."""
    return fw.part_mass(p, foam)[0]


def ring(wc, y, f0, f1, n=13):
    """Sección construida de f0 a f1 (fracciones de cuerda) en el avión, cerrada: arriba de atrás a delante y abajo de delante a atrás."""
    c = wc.chord(y)
    U, Lw, _ = fw.built_outline(wc, y)
    f = f0 + (f1 - f0) * (0.5 * (1 - np.cos(np.linspace(0, np.pi, n))) if f0 == 0 else np.linspace(0, 1, n))
    x = f * c
    P = np.r_[np.c_[x[::-1], np.interp(x[::-1], U[:, 0], U[:, 1])], np.c_[x, np.interp(x, Lw[:, 0], Lw[:, 1])]]
    return adapt(wc).world(y, P[:, 0], P[:, 1])
