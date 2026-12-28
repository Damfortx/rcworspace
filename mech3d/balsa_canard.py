"""BALSA: la alita de delante de un canard y el ala de atrás de un tándem (docs/avion/specs/balsa_todos.md §1.2). Encargo C.

    alita   una chapa de balsa de una pieza que atraviesa el cuerpo por una ranura en cada lateral, con un mando a cada lado y su servo pegado por debajo
    tandem  el ala de siempre (balsa_wing): su «elevador» se hace como un alerón, y los dos se mueven a la vez
"""
import numpy as np

from mech3d import balsa_calc as bc, balsa_cola as bq, balsa_geo as geo, balsa_wing as bw

ALA_PASOS = ("web", "ribs", "root", "rear", "top", "flip", "bot", "left", "join", "centre", "tips", "ail", "ail_l", "ail2", "mount")


# ------------------------------------------------------------------------------------------------------------ ala de atrás
def _elev(d):
    """El diseño visto con ese ala como única, y su elevador contado como alerón."""
    w = dict(d["wing"])
    q = next((c for c in w.get("controls") or [] if c.get("type") != "flap"), None)
    if q:
        w["ailerons"] = dict(w.get("ailerons") or {}, on=True, **{k: q[k] for k in ("hinge", "start", "end", "gap", "servo") if k in q})
        w["controls"] = None
    return dict(d, wing=w)


def tandem_size(d, S, F, b, acro=False):
    z = bw.size(_elev(d), S, F, b, acro, firm=True)
    if z["bad"]:                                                # no le basta el pino: tapas de carbono, como las alas largas
        from mech3d import balsa_ala
        q = balsa_ala.largo_size(_elev(d), S, F, b, acro)
        if not q["bad"]:
            z = dict(q, largo=True)
    z.setdefault("use", {})
    return z


def tandem_build(d, b, SS, F, ctx):
    from mech3d import balsa_ala
    P, S, J, info = (balsa_ala.largo_build if ctx["size"].get("largo") else bw.build)(_elev(d), b, SS, F, ctx)
    for p in [*P, *S]:
        for a, e in (("Alerón", "Elevador"), ("alerón", "elevador")):
            p.name = p.name.replace(a, e)
            if hasattr(p, "name_mirror"):
                p.name_mirror = p.name_mirror.replace(a, e)
    return P, S, J, info


# ------------------------------------------------------------------------------------------------------------ alita de delante
def _planta(d, S, half=20.0):
    """La planta de la alita con la bisagra corrida hacia delante lo justo para que el mando tenga 13 mm de cuerda hasta el 70 % de la punta."""
    q = next((c for c in d["wing"].get("controls") or [] if c.get("type") == "elevator"), None)
    H = bq.Hor(S, q["hinge"] if q else None)
    if not q:
        return H, 0.0
    y0 = min(half + 4.0, 0.5 * H.L)                              # donde empieza el mando, por fuera del cuerpo
    x = min(H.xh, min(H.te(0.70 * H.L), H.te(y0)) - bq.GAP - bq.MIN_CH - 1.0)
    moved, H.xh = H.xh - x, x
    g = np.linspace(y0, H.L, 400)
    ok = np.array([H.te(y) - x - bq.GAP >= bq.MIN_CH and x - H.le(y) >= 10 for y in g])
    H.ye = float(g[-1] if ok.all() else g[max(int(np.argmin(ok)) - 1, 0)])
    return H, moved


def alita_size(d, S, F, b, acro=False, kit=None, comp=None):
    C = bq.load(kit, acro)
    half = max(float(F.ab(x)[0]) for x in (float(S.xle(0.0)), float(S.xle(0.5) + 0.76 * S.chord(0.5))))
    H, moved = _planta(d, S, half)
    M = C / 2 * 0.45 * H.L
    z = bq.thick(b, 3, {"alita": (M, H.xh - H.le(half))}, "alita")
    t = geo.t_nom(b, z["size"])
    z["use"]["apoyo en los laterales"] = bc.crush(M / max(2 * half, 10.0) + C / 2, 0.6 * (H.xh - H.le(half)), 2.0, "balsa")      # el canto de la ranura, a lo largo
    if z["use"]["apoyo en los laterales"] > 1:
        z["bad"] = z["bad"] or ("alita", round(z["use"]["apoyo en los laterales"], 2))
    z.update(H=H, moved=moved, half=half, z=float(S.z0), t=t, paso=[H.le(0.0) - 2.0, H.xh + 2.0], left=99.0, W=d["mass"]["target_g"] / 1000, mode="media", dz=0.0, panel=bw.Panel(S, 1.0), yc=half)
    return z


def alita_build(d, b, SS, F, ctx):
    z, S, J = ctx["size"], SS["wing"], []
    H, t = z["H"], geo.t_real(b, "balsa", z["size"])
    M = geo.frame((0, 0, z["z"]), (0, 1, 0), (-1, 0, 0))
    R_ = H.fixed()
    p = bq.plate("alita", "Alita de delante", "htail", z["size"], b, R_ + [(-u, x) for u, x in R_[::-1]], M, stage="alita", where="Delante, atravesando los dos laterales.",
                 how="Lija redondo el borde de delante y fino el de atrás. Mide de cada punta al ala: las dos medidas tienen que ser iguales.")
    parts, sticks, mandos = [p], [], []
    bq.embed(b, p, z["rods"][0], (0, -H.le(0.3 * H.L) - 5, -H.xh + 5), 0.55 * H.L, [], sticks, J)
    if H.hinge:
        y0, x1 = float(F.ab(H.xh)[0]) + 4.0, H.xh + bq.GAP
        if H.ye - y0 >= 25:
            P = [(y0, x1), (H.ye, x1), (H.ye, H.te(H.ye))] + [(y, H.te(y)) for y in H.ys[::-1] if y0 + 0.5 < y < H.ye - 0.5] + [(y0, H.te(y0))]
            el = bq.plate("elevator", "Elevador", "ctrl", z["size"], b, P, M, both=True, stage="alita_mandos", where="Detrás de la alita, uno a cada lado del cuerpo.", how="Va con cinta de tela, para que se mueva.")
            J.append(geo.joint(el, el.feat("hinge", "edge", bq.UV([(y0, x1), (H.ye, x1)])), p, p.feat("hinge", "edge", bq.UV([(y0, H.xh), (H.ye, H.xh)])), "edge", "bisagra"))
            parts.append(el)
            dp = bq._deep(d)
            u = min(y0 + 8.0 + dp / 2, H.ye - dp / 2 - 4.0)
            q = bq.flat_servo(d, p, el, "elevator", u, H.le(u + dp / 2), H.xh, x1, "R", face=-1)
            q["_no"], q["de_cola"], q["paso"] = [p], True, "alita_mandos"
            mandos.append(q)
        else:
            ctx["warn"]("warn", "La alita es tan pequeña que su mando no cabe en madera: va fija.")
    if z["moved"] > 1 and mandos:
        ctx["warn"]("info", f"El mando de la alita es {geo.num(round(z['moved']))} mm más ancho que en el dibujo, para que la madera aguante.")
    face = lambda X, Y, up=True: np.full(np.shape(X), z["z"] + (t if up else 0.0)) if np.ndim(X) else z["z"] + (t if up else 0.0)
    pasos = [{"key": "alita", "title": "La alita de delante", "wait": "", "after": "formers", "dir": (0, 0, 1), "far": (-60, 0, 60),
              "text": ["Lija la alita antes de ponerla: borde de delante redondo y borde de atrás fino.", "Métela por la ranura del lateral, desde dentro, hasta que quede centrada.", "El otro lateral entra después por la otra punta. No la pegues todavía: cuando el cuerpo esté cerrado, céntrala y pega con epoxi."]},
             {"key": "alita_mandos", "title": "La alita: los mandos", "wait": "", "after": "side2", "dir": (1, 0, 0), "far": (60, 0, 0),
              "text": ["Pon los dos mandos con cinta de tela.", "Pega los dos servos por debajo, en las huellas marcadas, y pasa sus cables al cuerpo.", "Los dos mandos se mueven a la vez y hacia el mismo lado."]}]
    info = {"mode": "media", "dz": 0.0, "yc": z["half"], "x_le": H.le(0.0), "x_te": H.te(0.0), "face": face, "ribs": [], "stations": [], "seat": [], "union": {"kind": "pegada", "x": z["paso"], "z": [z["z"], z["z"] + t]}, "lift": 0.0, "panel": z["panel"],
            "sin_pasos": list(ALA_PASOS), "pasos": pasos, "mandos": mandos, "servo": None}
    return parts, sticks, J, info


def alita_finish(kit, comp, m, b, ctx):
    """La ranura en los laterales, a la medida de la alita."""
    z, bi = comp.z, kit.one("body").info
    p, side, H = m.part(comp.pre + "alita"), bi["_side"], bi["_hull"]
    P, t, u = z["H"], p.tr, H.side.u
    x0, x1 = P.le(float(H.inner(P.le(0.0)))) - 0.2, P.xh + 0.2
    zz = (z["z"] - 0.1, z["z"] + t + 0.1)
    G = np.linspace(x0, x1, 9)
    Q = np.array([(float(u(x)), zz[0]) for x in G] + [(float(u(x)), zz[1]) for x in G[::-1]])
    ok = bool(geo.inside(Q, side.out).all())
    if not ok:
        ctx["warn"]("bad", "La alita de delante no cabe en los laterales.")
        return
    side.hole(geo.tidy(Q))
    a, e = float(H.inner(x0)) - 1.0, float(H.half(x0)) + 1.0
    f = p.feat("side", "notch", bq.UV([(a, x0 + 1), (e, x0 + 1), (e, x1 - 0.4), (a, x1 - 0.4)]), t, e - a)
    m.joints.append(geo.joint(p, f, side, side.feat("alita", "slot", Q, t + 0.2, side.tr), "notch", "epoxi"))
