"""Aletas flotantes del hidroavión anfibio en foamboard: una cajita por lado (dos caras, tres cantos y dos costillas) ensartada en dos varillas que atraviesan
el casco de costado a costado. Misma planta y mismo sitio que las impresas (aircraft_amphi); el grueso es parejo, con los cantos lijados. Python puro."""
import math

import numpy as np

from mech3d import aircraft_amphi as amphi, foamboard as fb
from mech3d.foam_v3 import ROD, Flat, Part, Rod, Sol, _arr, _put

WHERE = "Aletas flotantes, una a cada lado del casco."


def parts(d, foam, F, box, ctx):
    S = amphi.data(d, F)
    if not S or box is None or getattr(box, "flat", 0):
        return []
    t = foam["thickness"]
    c1, x1, _, _ = amphi._dims(S, S["y1"])
    H = max(0.8 * S["th"], 2 * t + ROD + 8)                     # alto de la caja
    y1 = S["y1"]
    ya = lambda x: box.half(min(max(x, box.X0), box.X1)) + 0.3
    q = math.atan2(S["dz"], y1 - S["y0"])                       # sube un poco hacia la punta
    cq, sq = math.cos(q), math.sin(q)
    U, V, N = np.array([1.0, 0, 0]), np.array([0, cq, sq]), np.array([0, -sq, cq])
    O = np.array([0.0, S["y0"], S["z0"]]) - N * (H / 2)
    s_ = lambda y: (y - S["y0"]) / cq
    s1 = s_(y1)
    A, D, B, C = (S["x0"], 0.0), (S["x0"] + S["c0"], 0.0), (x1, s1), (x1 + c1, s1)
    le = lambda s: A[0] + (B[0] - A[0]) * s / s1
    te = lambda s: D[0] + (C[0] - D[0]) * s / s1
    root = lambda x, z=0.0: s_(ya(x)) + abs(z) * math.tan(q) + 0.2
    out = []
    # caras de arriba y de abajo: la raíz sigue el costado del casco
    X = np.linspace(A[0], D[0], 13)
    P = np.array([(x, root(x, H)) for x in X] + [C, B])
    for pid, nm, w in (("sponson_top", "cara de arriba", H - t), ("sponson_bot", "cara de abajo", 0.0)):
        p = Part(pid, "Aleta flotante: " + nm, "float", qty=2, mirror=True, name_mirror=f"Aleta flotante: {nm} (izquierda)", where=WHERE,
                 how="Pégala sobre los cantos y las costillas" + (", al final, y redondea el canto de delante con lija." if w else ", sobre la mesa."))
        p.add("cut", P - P.min(0), closed=True)
        p.glue_mm = 2 * float(np.abs(np.diff(np.vstack([P, P[:1]]), axis=0)).sum())
        p.label()
        out.append(_put(p, Sol([P], Flat(O + N * w, U, V, N), 0, t)))
    h = H - 2 * t - 0.2
    base = O + N * (t + 0.1)

    def strip(pid, nm, p, r, side, how, qty=2):
        """Tira de pie entre los puntos p y r de la planta (cara de fuera); side = hacia dónde queda el grosor."""
        p, r = np.array(p), np.array(r)
        u = r - p
        ln = float(np.hypot(*u))
        u = u / ln
        n = np.array([-u[1], u[0]]) * side
        a = Part(pid, "Aleta flotante: " + nm, "float", qty=qty, where=WHERE, how=how)
        R = _arr(fb._rect(0, 0, ln, h))
        a.add("cut", R, closed=True)
        a.glue_mm = 2 * ln
        a.label()
        m = Flat(base + U * p[0] + V * p[1], U * u[0] + V * u[1], N, U * n[0] + V * n[1])
        _put(a, Sol([R], m, 0, t))
        return a
    e = 0.3
    out.append(strip("sponson_tip", "canto de la punta", (B[0] + e, s1 - e), (C[0] - e, s1 - e), -1, "De pie entre las dos caras, en la punta."))
    s2 = s1 - e - t - 0.2                                       # los otros cantos acaban en el de la punta
    for pid, nm, f, sg in (("sponson_front", "canto de delante", le, 1), ("sponson_back", "canto de atrás", te, -1)):
        k = abs((f(s1) - f(0)) / s1)
        x0 = f(0) + sg * e
        a, b = root(x0) + t * k + 0.4, s2
        out.append(strip(pid, nm, (f(a) + sg * e, a), (f(b) + sg * e, b), -sg, "De pie entre las dos caras" + (": lija en punta redonda por fuera." if sg > 0 else ".")))
    # costillas con su varilla: la varilla pasa por el casco y llega a la otra aleta
    for i, T in enumerate(S["tabs"], 1):
        x = T["x"]
        lim = [s2]
        for f, sg in ((le, 1), (te, -1)):                       # hasta donde el canto se cruza con la costilla
            k = (f(s1) - f(0)) / s1
            if sg * k > 1e-6:
                lim.append((x - sg * (t / 2 + ROD + 1) - f(0) - sg * (e + t * math.hypot(1, k) + 0.4)) / k)
        a, b = max(root(x - t), root(x + t)) + 0.1, min(lim)
        if b - a < 22:
            continue
        rb = strip(f"sponson_rib_{i}", f"costilla {i}", (x + t / 2, a), (x + t / 2, b), 1, "De pie entre las dos caras, con la varilla pegada a su lado.")
        out.append(rb)
        xr = x - t / 2 - ROD / 2 - 0.2                          # la varilla va recta de lado a lado, por delante de la costilla
        z = S["z0"]
        ye = S["y0"] + b * cq - 3
        drop = abs(z - (O + V * b + N * (H / 2))[2])
        if drop > h / 2 - ROD / 2 - 0.5:                        # si la aleta sube mucho, la varilla acaba antes de tocar la cara de abajo
            ye = S["y0"] + (h / 2 - ROD / 2 - 0.5) / max(math.tan(q), 1e-6)
        box.marks.append(("hole", [xr, z, ROD / 2 + 0.15], "varilla de las aletas"))
        ctx.setdefault("rods", []).append((ROD, 2 * ye, 1, "las aletas flotantes (atraviesan el casco)"))
        ctx["extra3d"].append((f"sponson_rod_{i}", "Varilla Ø3 (aletas flotantes)", "rod", [Rod([(xr, -ye, z), (xr, ye, z)], ROD / 2, both=False)]))
    ctx["warn"]("info", "El casco en foam lleva el fondo plano con su rediente (en vez de en V), y las aletas flotantes son cajas. Forra toda la panza y las aletas con cinta de embalar y sella las juntas con cola.")
    return out
