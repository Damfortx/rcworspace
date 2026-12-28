"""BALSA: un cuerpo, un motor, un tren, una cola y una unión DE MENTIRA, para probar cada encargo por separado (docs/avion/specs/balsa_todos.md §4).
Aceptan cualquier forma y no sirven para construir nada: sólo publican en su `info` lo que el contrato pide, para que alas, cuerpos y colas se puedan hacer sin esperar
unos a otros. Se usan desde balsa_repaso.py (--maniqui body,tail…). Nunca van en mech3d/ ni en las tablas de datos."""
import sys

import numpy as np

from mech3d import balsa_geo as geo, balsa_kit, balsa_mass

ALL = ("asiento", "bayoneta", "pegada", "cabana", "rebaje", "nariz", "tren", "vigas", "gondola", "pilon", "cola", "turbina", "agua", "perfil", "cajon", "deriva", "aleta")


class _F:
    """Un cuerpo liso para las alas volantes, que no tienen."""
    def __init__(self, S):
        self.Ln, self.nose, self.x = S.cr + 60.0, 30.0, S.x0 - 40.0

    def ab(self, x):
        return 30.0, 20.0

    def zc(self, x):
        return 0.0


def body_build(d, b, SS, F, wi, ctx):
    from mech3d.balsa_body import B_area, Hull
    F = F or _F(SS["wing"])
    X1 = float(F.Ln) - 12.0
    H = Hull(F, 3.0, 2.0, 0.0, X1)
    g = H.grid(0.0, X1)
    u = lambda x: float(H.side.u(x))
    side = geo.BPart("side", "Lateral de prueba", "side", "balsa", 3, b, [(u(x), H.bot(x)) for x in g] + [(u(x), H.top(x)) for x in g[::-1]], qty=2, mirror=True, split="zig", where="Prueba.")
    side.bend(H.side)
    P, J = [side], []
    for i, x in enumerate((3.0, X1 - 6.0), start=1):
        y, z0, z1 = float(H.inner(x)) - 0.1, float(H.bot_in(x)) + 0.1, float(H.top_in(x)) - 0.1
        p = geo.BPart(f"former_{i}", f"Cuaderna de prueba {i}", "former", "birch", 3, b, geo.rect(-y, z0, y, z1), grain="free", where="Prueba.")
        p.put(geo.frame((x, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
        J.append(geo.joint(p, p.feat("side", "edge", [(y, z0), (y, z1)]), side, side.feat(f"f{i}", "face", [(u(x + 1.5), z0), (u(x + 1.5), z1)]), "edge", "epoxi"))
        P.append(p)
    s = SS["wing"]
    h = SS.get("htail")
    x_h = float(h.xle(0.0)) if h is not None else X1 - 60.0
    info = {"X0": 0.0, "X1": X1, "x_h": min(x_h, X1 - 30), "zs": float(H.top(min(x_h, X1))), "ts": 3.0, "hinge_x": X1 + 3, "firewall": (3.0, 6.0), "formers": [{"id": p.id, "x": x, "t": 3.0, "kind": "solid"} for p, x in zip(P[1:], (3.0, X1 - 6))],
            "trays": {"battery": [6.0, s.x0 + 0.6 * s.cr], "phi": 0.0, "z": lambda x: H.bot(np.asarray(x, float)) + 10.0, "servo": {"x": s.x0 + 0.75 * s.cr, "z": float(H.zb.mean()) + 25, "y": 10.0, "x0": s.x0 + 0.6 * s.cr, "x1": s.x0 + s.cr, "room": 1}},
            "battery": (-400.0, F.Ln + 400.0), "gate": (99.0, 99.0), "servo_x": s.x0 + 0.75 * s.cr, "esc_x": s.x0 - 10.0, "bolt_x": s.x0 + 0.8 * s.cr, "plate_z": (0.0, 3.0), "hatch": None, "t_ply": 3.0, "x_last": X1 - 6.0,
            "half": H.half, "inner": H.inner, "ztop": H.top, "zbot": H.bot, "lon": lambda x: 0.0, "seat": [], "doublers": [], "deck_area": B_area(H), "_side": side, "_hull": H}
    return P, [], J, info


def wing_size(d, S, F, b, acro=False, kit=None, comp=None):
    """Lo mínimo que publica un ala: sus medidas, su apoyo y el tubo de la unión."""
    from mech3d import balsa_calc as bc, balsa_wing as bw
    W, n = d["mass"]["target_g"] / 1000, float(acro) if acro and acro is not True else 10.0 if acro else 6.0
    P = bw.Panel(S, 1.0)
    sit = bw.seat(S, F) if F is not None else {"mode": "alta", "dz": 0.0, "g": 0.0, "left": 40.0, "yc": 30.0, "top": 20.0, "bot": -20.0}
    Mr = bc.root_moment(W, n, d["wing"]["span"])
    x = float(P.x_at(0.0, 0.30))
    return {"W": W, "n": n, "Mr": Mr, "e": 1.0, "e_size": 1, "rib_size": 2, "panel": P, "theta": P.theta, "bad": None, "reach": 60.0, "tube": bc.tube_pick(Mr, P.H(0.0, x)) or (6, 4), "x_tube": x, "use": {}, **dict(sit, dz=0.0)}


def wing_build(d, b, SS, F, ctx):
    """Costillas sueltas ensartadas en un tubo: no aguanta nada, pero están en su sitio y dicen por dónde se une el ala (info["union"], §3.4)."""
    from mech3d.balsa_wing import ip
    z, S = ctx["size"], SS["wing"]
    P, (D, di), x = z["panel"], z["tube"], z["x_tube"]
    parts, J, out = [], [], []
    st = [z["yc"] / P.cos + 3.0, *(np.linspace(0.35, 1.0, 3) * P.Le)]
    zt = [0.5 * float(ip(P.faces(st[0])[0], x) + ip(P.faces(st[0])[1], x))]
    tube = geo.Stick("tubo", "Tubo de prueba", "tube", [P.world(st[0] - 3, x, zt[0]), P.world(st[0] + 50.0, x, zt[0])], d=D, d_in=di, qty=2, both=True, group="rod", where="Prueba.")
    for i, s in enumerate(st, start=1):
        U, L = P.faces(s)[:2]
        k = U[:, 0] < P.x_le(s) + 0.93 * P.chord(s)
        k[0] = True
        x0 = float(U[0, 0])
        p = geo.BPart(f"rib_{i}", f"Costilla de prueba {i}", "rib", "ply" if i == 1 else "balsa", 3 if i == 1 else 2, b, geo.ccw(geo.tidy(np.vstack([L[k], U[k][::-1]]) - (x0, 0))), qty=2, mirror=True, where="Prueba.")
        if i == 1 and float(ip(U, x) - ip(L, x)) > D + 2:
            C = geo.circle(x - x0, zt[0], D / 2 + 0.1)
            p.hole(C)
            J.append(geo.joint(p, p.feat("tubo", "hole", C, D), tube, None, "rod", "epoxi"))
        p.put(P.rib_frame(s, x0))
        parts.append(p)
        out.append(p)
    C = P.faces(st[0])
    raiz = P.world(st[0], np.r_[C[0][:, 0], C[1][::-1, 0]], np.r_[C[0][:, 1], C[1][::-1, 1]])
    zp = float(P.world(st[0], x, zt[0])[2])
    info = {"mode": z["mode"], "dz": 0.0, "yc": z["yc"], "e": 1.0, "x_le": S.x0, "x_te": S.x0 + S.cr, "face": lambda X, Y, up=True: np.interp(X, *(lambda A: (A[:, 0], A[:, 1] + S.z0))(P.faces(abs(Y))[0 if up else 1])),
            "seat": [], "tongue": {}, "bolts": [], "rods": [], "ribs": out, "stations": st, "panel": P, "lift": 0.0, "servo": None, "table": 0.0,
            "union": {"kind": "bayoneta", "tubo": {"x": x, "z": zp, "d": D, "d_in": di, "L": 50.0}, "pin": {"x": x + 0.35 * S.cr, "z": zp, "d": 4.0}, "tornillo": {"x": x + 0.2 * S.cr, "z": zp}, "y": z["yc"], "raiz": raiz[:, [0, 2]].tolist()}}
    return parts, [tube], J, info


def nada_build(d, b, SS, F, bi, ctx):
    return [], [], [], {}


sys.modules["mech3d.balsa_maniqui"] = sys.modules[__name__]


def put(kinds):
    """Mete el maniquí en esos huecos, por delante de lo que haya. Devuelve cómo quitarlo."""
    old = list(balsa_kit.FAMS)
    new = [{"id": "maniqui", "de": k, "mod": "balsa_maniqui", "fn": k if k in ("body", "wing") else "nada", "da": list(ALL), "if": {}, "span": [1, 9999]} for k in kinds]
    balsa_kit.FAMS[:] = new + [f for f in old if f["de"] not in kinds]
    return lambda: balsa_kit.FAMS.__setitem__(slice(None), old)


assert balsa_mass and np                                        # (los usa quien lo importa)
