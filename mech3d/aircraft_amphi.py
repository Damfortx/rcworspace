"""Hidroavión anfibio: aletas flotantes pegadas al casco y pilón carenado del motor.

Las aletas («sponsons») son dos alitas gordas y huecas a los lados del casco, a la altura del agua: sujetan el avión de lado cuando está quieto, en vez de los
flotadores de punta de ala. Medidas en app/static/plane/data/fuselages.json (fila `sponsons` del fuselaje y tabla `sponson`); MISMAS fórmulas que amphi.js.
Los datos son numpy puro (los usan los planos de foamboard, también en el navegador); los sólidos piden build123d por medio de aircraft_body.

  y0 = costado del casco (ancho / 2) · y1 = punta · v = 0…1 entre los dos · k = v^e
  cuerda c = c0·(1 − (1 − tip)·k) · borde de ataque x = x0 + sweep·(c0 − c) · altura z = z0 + dz·v · grueso h = th·(1 − (1 − tt)·k)
  sección = tabla [u, arriba, abajo] × (c, h), con rectas entre filas
"""
import math

import numpy as np

V_ST = (0.0, 0.3, 0.55, 0.75, 0.9, 1.0)
TAB_IN = 8.0                                                    # lo que entra cada espiga en el casco (mm)
WALL = 0.8


def _tab():
    from mech3d import aircraft_body as B
    return np.array(B.table()["sponson"], float)


def data(d, F):
    """Medidas de la aleta derecha, o None si ese fuselaje no las lleva."""
    s = getattr(F, "row", {}).get("sponsons") if F is not None else None
    if not s or not (d["fuselage"].get("sponsons") or {}).get("on"):
        return None
    bx, by = d["print"]["bed"][:2]                              # se imprime de pie sobre la punta: la cuerda, como mucho, la diagonal de la cama
    cap = max(max(bx, by) - 4, math.sqrt(2) * min(bx, by) - s["t"] * F.H - 6 if d["print"].get("fit_diagonal", True) else 0)
    S = {"x0": s["x"] * F.Ln, "c0": min(s["len"] * F.Ln, cap), "y0": F.W / 2, "y1": F.W / 2 + s["out"] * F.W, "z0": s["z"] * F.H, "dz": s["up"] * F.W, "th": s["t"] * F.H,
         "tip": s["tip"], "sweep": s["sweep"], "tt": s["tt"], "e": s["e"], "tabs": []}
    ten = d["print"]["tenon_len"]
    for u in s["tabs"]:                                         # dos espigas; si un corte del fuselaje pasa cerca, se corren hacia el centro o hacia fuera
        x = S["x0"] + u * S["c0"]
        for c in d["cuts"]["fuselage"]:
            if x + 10 > c - ten - 3 and x - 10 < c + 3:
                x = c - ten - 13 if (u < 0.5) == (c - ten - 13 > S["x0"] + 0.12 * S["c0"]) else c + 13
        S["tabs"].append({"x": x, "z": S["z0"] + float(mid((x - S["x0"]) / S["c0"])) * S["th"]})
    return S


def mid(u):
    T = _tab()
    return (np.interp(u, T[:, 0], T[:, 1]) + np.interp(u, T[:, 0], T[:, 2])) / 2


def _dims(S, y):
    v = min(max((y - S["y0"]) / (S["y1"] - S["y0"]), 0.0), 1.0)
    k = v ** S["e"]
    c = S["c0"] * (1 - (1 - S["tip"]) * k)
    return c, S["x0"] + S["sweep"] * (S["c0"] - c), S["z0"] + S["dz"] * v, S["th"] * (1 - (1 - S["tt"]) * k)


def ring(S, y, off=0.0):
    """Contorno (x, z) a la distancia y del centro, metido `off` mm: por arriba de atrás adelante y por debajo de vuelta."""
    c, x, z, h = _dims(S, y)
    T = _tab()
    if off:                                                     # hueco: misma forma, más corta y más fina
        k = 1.35 * off                                          # (en los bordes afilados la pared se mide en diagonal)
        up, lo = np.maximum(T[:, 1] * h - off, 0.12), np.minimum(T[:, 2] * h + off, -0.12)
        xs = x + k + T[:, 0] * (c - 3.2 * k)
        i = np.clip((xs - x) / c, 0, 1)
        up = np.minimum(up, np.interp(i, T[:, 0], T[:, 1]) * h - off)
        lo = np.maximum(lo, np.interp(i, T[:, 0], T[:, 2]) * h + off)
        m = (up + lo) / 2
        up, lo = np.maximum(up, m + 0.12), np.minimum(lo, m - 0.12)
        return np.r_[np.c_[xs, z + up][::-1], np.c_[xs, z + lo]]
    return np.r_[np.c_[x + T[:, 0] * c, z + T[:, 1] * h][::-1], np.c_[x + T[:, 0] * c, z + T[:, 2] * h]]


def tab_root(S, F, t):
    return min(F.half_w(t["x"] + a, t["z"] + b) for a in (-9, 9) for b in (-1.6, 1.6))


def hit(S, z):
    """¿Pasa un ala por el sitio de la aleta? z(x, y, cara) = altura del ala o None."""
    for v in (0.05, 0.5, 1.0):
        y = S["y0"] + v * (S["y1"] - S["y0"])
        P = ring(S, y)
        for u in (0.0, 0.25, 0.5, 0.75, 1.0):
            x = S["x0"] + u * S["c0"]
            lo, up = z(x, y, -1), z(x, y, 1)
            if lo is not None and lo < P[:, 1].max() + 3 and up > P[:, 1].min() - 3:
                return True
    return False


def _body(S, ya, off=0.0, end=0.0):
    """Sólido entre y = ya y la punta (menos `end`)."""
    from mech3d import aircraft as A
    y0, y1 = S["y0"], S["y1"] - end
    ys = [ya] + [y0 + v * (S["y1"] - y0) for v in V_ST if y0 + v * (S["y1"] - y0) < y1 - 0.5] + [y1]
    return A._loft([np.array([(x, y, z) for x, z in ring(S, y, off)]) for y in ys])


def _near(S, F, off):
    """Trozo del casco junto a la aleta, metido `off` mm (negativo = hacia fuera)."""
    return F.loft(max(1.0, S["x0"] - 12), min(F.Ln - 1, S["x0"] + S["c0"] + 12), off)


def piece(d, F, S):
    """Aleta derecha: cáscara cerrada con dos nervios que salen por la raíz como espigas."""
    from mech3d import aircraft_body as B
    ya = 0.45 * S["y0"]
    out = B._keep_main(B.cut(_body(S, ya), [_near(S, F, -0.05)]), 0.0)
    void = B.cut(_body(S, ya, WALL, 1.2), [_near(S, F, -0.05 - 1.2)])
    void = [q for q in void.solids() if q.volume > 30]
    ribs = [B.A._box((t["x"] - 0.8, 0.0, t["z"] - 60), (t["x"] + 0.8, S["y1"] + 5, t["z"] + 60)) for t in S["tabs"]]
    core = []                                                   # la espiga sigue por dentro y se afila hasta el nervio: sale sin soportes
    for t in S["tabs"]:
        x, h = t["x"], tab_root(S, F, t)
        core.append(B.prism([(x - 9, h - 1), (x + 9, h - 1), (x + 9, h + 6), (x + 0.7, h + 30), (x - 0.7, h + 30), (x - 9, h + 6)], "z", t["z"] - 1.6, t["z"] + 1.6))
    void = [q for v in void for q in B.cut(v, ribs + core).solids()]
    s = B.cut(out, void)
    tabs = [B.A._box((t["x"] - 9, tab_root(S, F, t) - TAB_IN, t["z"] - 1.6), (t["x"] + 9, tab_root(S, F, t) + 2, t["z"] + 1.6)) for t in S["tabs"]]
    return B._keep_main(B.fuse(s, tabs), 0.02)


def slots(d, F, S):
    """Ranuras del costado derecho del casco donde entran las espigas."""
    from mech3d import aircraft as A
    c = d["print"]["clear"]
    out = []
    for t in S["tabs"]:
        h = tab_root(S, F, t)
        out.append(A._box((t["x"] - 9 - c, h - TAB_IN - 3, t["z"] - 1.6 - c), (t["x"] + 9 + c, h + 6, t["z"] + 1.6 + c)))
    return out


# ----------------------------------------------------------------------------------------------------------- pilón carenado
def pylon_base(xs, cp, tp, N):
    """Centro, cuerda y grueso de la base: más ancha y más adelantada que la unión con la góndola."""
    return {"xb": xs - 0.375 * cp - 0.24 * N, "cb": 1.75 * cp, "tb": 1.3 * tp}


def pylon_at(n, z):
    """Centro, semicuerda y semigrueso a la altura z."""
    f = min(max((z - n["zb"]) / max(n["zt"] - n["zb"], 1.0), 0.0), 1.0)
    return n["xb"] + (n["xt"] - n["xb"]) * f, (n["cb"] + (n["ct"] - n["cb"]) * f) / 2, (n["tb"] + (n["tt"] - n["tb"]) * f) / 2


def pylon_solid(n, k, z0, z1):
    """Columna entre z0 y z1, engordada k mm."""
    from mech3d import aircraft_body as B
    zs = sorted({z0, min(max(n["zb"], z0), z1), min(max(n["zt"], z0), z1), z1})
    zs = [z for i, z in enumerate(zs) if i == 0 or z - zs[i - 1] > 0.05]
    out = []
    for a, b in zip(zs[:-1], zs[1:]):
        P = [np.array([(x, y, z) for x, y in B.ell2(*(lambda q: (q[0], 0.0, q[1] + k, q[2] + k))(pylon_at(n, z)), 2.0, 32)]) for z in (a, b)]
        out.append(B.A._loft(P))
    return out[0] if len(out) == 1 else B.fuse(out[0], out[1:])


def volume(S):
    """mm³ de plástico de una aleta (estimado, igual que sponsonMass de la página)."""
    a = 0.0
    P = [ring(S, S["y0"] + v * (S["y1"] - S["y0"])) for v in V_ST]
    ln = [float(np.linalg.norm(p - np.roll(p, -1, 0), axis=1).sum()) for p in P]
    for i in range(1, len(V_ST)):
        a += (ln[i - 1] + ln[i]) / 2 * (V_ST[i] - V_ST[i - 1]) * (S["y1"] - S["y0"])
    n = len(S["tabs"])
    return 1.05 * (0.8 * a + n * 1.3 * S["th"] * (S["y1"] - S["y0"])) + n * 1300 + 1.2 * S["th"] * S["c0"]
