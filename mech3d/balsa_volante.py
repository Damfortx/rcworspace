"""BALSA: alas volantes (docs/avion/specs/balsa_todos.md §1.2). Encargo A.

    ala_*      las dos mitades en flecha de balsa_ala_tubo, con elevones y, si el motor empuja, el borde de atrás recortado junto al centro para que quepa la hélice
    cajon_*    el cuerpo: una caja corta de contrachapado y balsa, con la batería delante; por fuera se ensartan las alas en su tubo, así que se desmonta en tres trozos
    motor_*    el motor empujando, atornillado detrás del cajón (o ninguno)
    aletas_*   las derivas de las puntas: una chapa de balsa atornillada a la última costilla, que es de contrachapado
La torsión del ala sale sola: la dan los pies de las costillas, como en las demás. Nadie ha cortado ni volado nada de esto.
"""
import math

import numpy as np

from mech3d import balsa_ala as al, balsa_ala_tubo as tubo, balsa_calc as bc, balsa_geo as geo, balsa_mass
from mech3d.balsa_ala import A
from mech3d.balsa_wing import ip

R = geo.RULES
NOSE, GAP = 3.0, 8.0                                            # del morro a la primera cuaderna · aire entre la hélice y el ala, a lo ancho


def like(d):
    """El diseño con los elevones dichos como alerones, que es lo que leen las cuentas del ala."""
    from mech3d import aircraft_fw
    e = aircraft_fw._elev(d["wing"])
    h = e["hinge"] if e.get("chord_mm") is None else 1 - e["chord_mm"] / max(d["wing"]["tip_chord"], 1.0) * 0.8
    return dict(d, wing=dict(d["wing"], ailerons=dict(e, hinge=h)))


def box(d):
    """Medidas del cajón: X de delante y de detrás, medio ancho por fuera, fondo, alto delante y detrás."""
    P, w, E = d["pod"], d["wing"], balsa_mass.elec(d, None)
    push = d["motor"]["mount"] == "pusher"
    half = max(P["width"] / 2, E["batt"]["w"] / 2 + 5.0, 16.0)
    x1 = w["x"] + (d["motor"]["x_frac"] if push else 0.86) * w["root_chord"]
    return {"x0": P["x"] if P["on"] else w["x"] - 40.0, "x1": x1, "half": half, "h": max(P["height"], E["batt"]["h"] + 10.0, 30.0), "h1": 32.0 if push else 0.0, "push": push, "E": E}


# ------------------------------------------------------------------------------------------------------------ el ala
def ala_size(d, S, F, b, acro=False):
    q = like(d)
    B = box(q)
    z = tubo.size(q, S, None, b, acro, y=B["half"], x_max=B["x1"] - 12 if B["push"] else None)
    z.update(box=B, d=q)
    return z


class Volante(tubo.Tubo):
    tip_mat = "ply"
    step = ("Pon las alas en el cajón", ["Mete el tubo de carbono por los dos lados del cajón. No lo pegues al ala.", "Conecta el cable del servo y ensarta cada mitad hasta que su costilla toque el cajón.",
                                         "El pasador entra en su agujero: así el ala no gira.", "Aprieta el tornillo de nailon desde dentro del cajón. Para guardar el avión, quítalo y saca las alas."])

    def __init__(self, d, b, SS, F, ctx):
        self.cut = ctx["size"]["box"]["x1"] if ctx["size"]["box"]["push"] else None      # detrás de aquí, junto al centro, gira la hélice
        super().__init__(ctx["size"]["d"], b, SS, F, ctx)

    def root_bays(self):
        r1, rv = super().root_bays()
        if self.cut:                                            # la primera costilla entera, justo donde acaba la hélice
            r1 = max(self.sa + 25.0, (self.d["motor"]["prop_d"] / 2 + GAP) / self.P.cos + self.t0)
        return r1, max(rv, r1 + A["near"]) if abs(rv - r1) < A["near"] else rv

    def ail_zone(self):
        e = self.d["wing"]["ailerons"]
        return (e["start"] * self.P.L, e["end"] * self.P.L, e["hinge"]) if e["on"] else None

    def x_end(self, r):
        if self.cut and r.i == 0:
            return self.cut - self.b3 - 0.1
        return super().x_end(r)

    def skin(self, pid, name, side, st, xa, xb, datum, where, how, root=False, te=False):
        if self.cut and pid.startswith("skin_r_"):
            xb, te = (lambda s: self.cut), False
        return super().skin(pid, name, side, st, xa, xb, datum, where, how, root, te)

    def inside(self):
        super().inside()
        if not self.cut:
            return
        P, t, r0, r1 = self.P, self.b3, self.ribs[0], self.ribs[1]      # cierra el recorte de la hélice, de la raíz a la primera costilla entera
        x = self.cut - t / 2
        a, c = r0.s + 0.1, r1.s0 - 0.1
        up = lambda s: min(float(ip(P.faces(s)[2], x + k * t / 2)) for k in (-1, 1))
        dn = lambda s: max(float(ip(P.faces(s)[3], x + k * t / 2)) for k in (-1, 1))
        p = self.part("rear_spar_0", "Cierre junto a la hélice", "web", "balsa", 3, [(0, dn(a)), (c - a, dn(c)), (c - a, up(c)), (0, up(a))], qty=2, mirror=True,
                      where="De pie, detrás de la raíz, delante de la hélice.", how="Entre la costilla de la raíz y la primera entera, a tope.")
        M = self.frame((a, x, 0.0), (1.0, 0, 0), (0, 0, 1.0))
        M[:3, 3] -= M[:3, 2] * t / 2
        p.put(M)
        self.glue(p, p.feat("end_b", "edge", [(c - a, dn(c)), (c - a, up(c))]), r1.part, r1.part.feat("rear_0", "face", [(x - r1.part.x0, dn(c)), (x - r1.part.x0, up(c))]), "edge", "blanca")
        self.add(p)


def ala_build(d, b, SS, F, ctx):
    w = Volante(d, b, SS, F, ctx)
    out = al.finish(w, ctx)
    out[3]["sin_pasos"] = ["join", "centre", "mount"]
    out[3]["_todo"] = (list(out[0]), list(out[1]))               # lo que pesa el ala, para saber hasta dónde tiene que llegar el morro
    return out


ala_resumen = tubo.media_resumen


# ------------------------------------------------------------------------------------------------------------ el cajón
def cajon_check(kit, comp, b, acro):
    z = kit.wings[0].z
    if z.get("bad") or "rod_d" not in z:
        return {"bad": None, "use": {}}
    B, W, n = z["box"], z["W"], z["n"]
    L = bc.lift(W, n)
    E = B["E"]
    nose = E["batt"]["g"] / 1000 * R["g"] * n * R["load_safe"]
    use = {"costados, apoyo del tubo": bc.crush(L / 2, z["rod_d"], 3.0, "ply"), "costados, peso de la batería": bc.rect_bend(nose * max(z["rod_x"][0] - B["x0"], 1.0), 3.0, B["h"] * 0.6, "ply", 2)}
    if B["push"]:                                               # empuje de 2 veces el peso, con la chapa apoyada en los dos costados; y el motor suelto a 15 g de lado
        T = 2 * W * R["g"] * 1.5
        use["cortafuegos"] = bc.rect_bend(T * 2 * B["half"] / 4 + 15 * R["g"] * E["motor_g"] / 1000 * 25, B["h1"] - 10, 3.0, "birch")
    return {"bad": None if max(use.values()) <= 1 else ("body", round(max(use.values()), 2)), "use": use}


def cajon_build(d, b, SS, F, wi, ctx):
    """El cajón, con el morro lo largo que haga falta para que equilibre con la batería dentro y sin plomo: de 10 en 10 mm, hasta 160 más que el del diseño. Si lo que pesa es
    el morro (un velero sin motor), al revés: la batería y el receptor pasan atrás, por encima del tubo, y el morro se acorta."""
    kit, c = ctx["kit"], ctx["comp"]
    cg, W = balsa_mass.cg_target(d), d["winglets"]
    fin = {"g": 0.0, "x": 0.0}
    if W["on"]:
        fin = {"g": 1.6 * W["height"] * (W["root_chord"] + W["tip_chord"]) / 2 * 4e-6 * geo.MATS["balsa"]["rho"], "x": d["wing"]["x"] + d["wing"]["sweep"] + 0.6 * d["wing"]["tip_chord"]}
    ps, ss = wi["_todo"]

    def off(more, over):
        out = cajon(d, b, SS, wi, ctx, more, over)
        c.info = out[3]
        m = geo.Model([*ps, *out[0]], ss, [], {"kit": kit, "wing": wi, "body": out[3]})
        its, E = balsa_mass.items(m, d, SS, F, ctx["raw"])
        return balsa_mass.balance([*its, fin], E, cg, out[3]["battery"])[1], out
    v, out = off(0, False)
    if v < 0:
        todo = [(k, False) for k in range(10, 170, 10)]
    else:
        front = float(np.array(wi["union"]["raiz"])[:, 0].min()) - 12.0      # por delante del ala tiene que quedar algo de morro
        todo = [(-k, True) for k in range(0, int(max(front - kit.wings[0].z["box"]["x0"], 0.0)) + 1, 10)]
    for more, over in todo if v else ():
        v, out = off(more, over)
        if not v or v > 0 and not over:
            break
    return out


def cajon(d, b, SS, wi, ctx, more=0.0, over=False):
    kit = ctx["kit"]
    z = kit.wings[0].z
    B, u = z["box"], wi["union"]
    tp, tb, t2, t3 = geo.t_real(b, "ply", 3), geo.t_real(b, "birch", 3), geo.t_real(b, "balsa", 2), geo.t_real(b, "balsa", 3)
    raiz = np.array(u["raiz"])
    y1, y0 = B["half"], B["half"] - tp                          # cara de fuera y de dentro del costado
    X0, X1 = B["x0"], B["x1"]
    X0 -= more
    near = raiz[raiz[:, 0] < X1 + 1]
    zb = float(near[:, 1].min()) - 1.0                          # panza plana, 1 mm por debajo del ala
    zu = lambda x: float(near[near[:, 0] < x + 3][:, 1].max()) if (near[:, 0] < x + 3).any() else zb
    E = B["E"]
    top = max(zb + B["h"], zu(X1) + 1.0, u["tubo"]["z"] + u["tubo"]["d"] / 2 + E["batt"]["h"] + t2 + 4.0 if over else -1e9)      # (over: la batería pasa por encima del tubo)
    xa = X0 + 0.28 * (X1 - X0 - max(more, 0.0))
    zr = zb + (B["h1"] if B["push"] else 0.0)
    back = raiz[np.abs(raiz[:, 0] - X1) < 12]
    zr = max(zr, float(back[:, 1].max()) + 1.0 if len(back) else zb + 12.0, zb + 14.0)
    xs_ = max(float(near[np.argmax(near[:, 1]), 0]), xa) + 10
    xt = X1 - 14.0 if over else min(max(xs_, u["tubo"]["x"] + 6), X1 - 25.0)
    ztop = lambda x: np.interp(x, [X0, xa, xt, X1], [zb + 0.62 * (top - zb), top, top, zr])
    P, J = [], []

    def part(pid, name, group, mat, size, out, **k):
        p = geo.BPart(pid, name, group, mat, size, b, out, **k)
        P.append(p)
        return p
    grid = [X0, xa, xt, X1]
    side = part("side", "Costado del cajón", "side", "ply", 3, [(X0, zb), (X1, zb)] + [(x, float(ztop(x))) for x in grid[::-1]], qty=2, mirror=True, grain="free", split="no",
                where="A cada lado del cajón: contra él apoya el ala.", how="Los agujeros son para el tubo de las alas, el pasador, el tornillo y el cable. La línea marcada es la raíz del ala.")
    side.put(geo.frame((0, y1, 0), (1, 0, 0), (0, 0, 1)))        # (w crece hacia −Y: hacia dentro)
    for k, more in (("tubo", 0.2), ("pin", 0.2), ("tornillo", 0.0), ("cable", 0.0)):
        q = u.get(k)
        if q:
            side.hole(geo.circle(q["x"], q["z"], (q["d"] + more) / 2))
    C = raiz[(raiz[:, 0] < X1 - 1.5)]
    cut = np.where(np.abs(np.diff(C[:, 0])) > 20)[0]
    side.mark(C if not len(cut) else np.vstack([C[cut[0] + 1:], C[:cut[0] + 1]]))
    # --- cuadernas, con lengüetas a los costados
    busy = [(q["x"] - q["d"] / 2 - 4, q["x"] + q["d"] / 2 + 4) for q in (u["tubo"], u.get("pin"), u.get("tornillo")) if q]

    def former(pid, name, x, mat, t, tall=None, holes=(), where="", how=""):
        """Tabique a escuadra en [x, x + t]."""
        z0, z1 = zb + t3 + 0.05, float(min(ztop(x), ztop(x + t))) - 0.1 - t2 * math.hypot(1.0, float(ztop(x + t) - ztop(x)) / t)
        tl = min(R["tab_len"], (z1 - z0) - 8)
        zm = (z0 + z1) / 2
        half = [(y0 - 0.05, z0), (y0 - 0.05, zm - tl / 2), (y1, zm - tl / 2), (y1, zm + tl / 2), (y0 - 0.05, zm + tl / 2), (y0 - 0.05, z1)]
        p = part(pid, name, "former", mat, 3, np.array(half + [(-y, v) for y, v in half[::-1]]), grain="free", where=where, how=how)
        for h in holes:
            p.hole(h(z0, z1))
        p.put(geo.frame((x, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
        w = geo.slot_w(b, "ply", t)
        Q = geo.rect(x + t / 2 - w / 2, zm - tl / 2 - R["tab_play"] / 2, x + t / 2 + w / 2, zm + tl / 2 + R["tab_play"] / 2)
        side.hole(Q)
        J.append(geo.joint(p, p.feat("tab_1", "tab", geo.rect(y0 - 0.05, zm - tl / 2, y1, zm + tl / 2), tl, tp), side, side.feat(pid, "slot", Q, w, tp), "tab", "epoxi" if mat == "birch" else "blanca"))
        return p, z0, z1
    ring = lambda m: lambda z0, z1: _win(y0 - m, z0 + m, z1 - m)
    former("former_1", "Cuaderna de delante", X0 + NOSE, "ply", tp, where="Delante del todo.", how="Pega delante un taco de balsa o de espuma redondeado: es lo que toca el suelo primero.")
    clear = lambda x: all(x + tp < a or x > c for a, c in busy)
    mid = next((x for x in np.arange(u["tubo"]["x"] - z["rod_d"] / 2 - tp - 5, xa, -1.0) if clear(x)), None)
    X = [X0 + NOSE]
    if mid is not None and mid - X0 > 60 and not over:
        former("former_2", "Cuaderna de en medio", mid, "ply", tp, holes=[ring(6.0)], where="Justo delante del tubo de las alas.", how="Por su hueco pasan los cables.")
        X.append(mid)
    if B["push"]:
        fl, z0, z1 = former("former_3", "Cortafuegos", X1 - tb - NOSE, "birch", tb, where="Detrás del todo: ahí va el motor, empujando.", how="Pégalo con epoxi. Los agujeros son del motor: ponle tornillos M3 con tuerca de garra.")
        zm = (z0 + z1) / 2
        pa, pb = (float(v) / 2 for v in str(d["motor"]["pattern"]).split("x"))
        for y, v in ((pa * 0.7071, pa * 0.7071), (-pa * 0.7071, -pa * 0.7071), (pb * 0.7071, -pb * 0.7071), (-pb * 0.7071, pb * 0.7071)):
            fl.hole(geo.circle(y, zm + v, 1.6))
        fl.hole(geo.circle(0, zm, 4.0))
        X.append(X1 - tb - NOSE)
        thr = (X1 - NOSE, zm)
    else:
        former("former_3", "Cuaderna de detrás", X1 - tp - NOSE, "ply", tp, where="Detrás del todo.", how="Cierra el cajón por detrás.")
        X.append(X1 - tp - NOSE)
        thr = None
    # --- piso y tapas: entre los costados, a ras
    fl = part("deck_bot", "Piso del cajón", "deck", "balsa", 3, geo.rect(X0, -y0 + 0.05, X1, y0 - 0.05), split="butt", where="Por abajo, entre los dos costados.", how="Pega por fuera una tira de cinta con fibra: es la panza.")
    fl.put(geo.frame((0, 0, zb), (1, 0, 0), (0, 1, 0)), both=False)
    J.append(geo.joint(fl, fl.feat("side", "edge", [(X0 + 1, y0 - 0.05), (X1 - 1, y0 - 0.05)]), side, side.feat("floor", "face", [(X0 + 1, zb + t3 / 2), (X1 - 1, zb + t3 / 2)]), "edge", "blanca"))
    slope = lambda x, k: float(ztop(x + k) - ztop(x)) / k
    bend = lambda x: 0.15 + 0.6 * t2 * abs(math.atan(slope(x, 1.0)) - math.atan(slope(x, -1.0)))       # donde el techo cambia de pendiente, las dos tapas no se tocan por dentro
    for pid, nm, a, c, how in (("deck_top_1", "Tapa del morro", X0, xa - bend(xa), "Pégala."), ("hatch", "Tapa de la batería", xa + bend(xa), xt - bend(xt), "No se pega: se quita para cambiar la batería. Sujétala con dos imanes o con cinta."), ("deck_top_2", "Tapa de detrás", xt + bend(xt), X1, "Pégala.")):
        za, zc = float(ztop(a)), float(ztop(c))
        L = math.hypot(c - a, zc - za)
        if c - a < 12:
            continue
        p = part(pid, nm, "hatch" if pid == "hatch" else "deck", "balsa", 2, geo.rect(0, -y0 + 0.05, L, y0 - 0.05), where="Por arriba, entre los dos costados, a ras.", how=how, split="no")
        ex = np.array([c - a, 0, zc - za]) / L
        nz = np.array([-ex[2], 0, ex[0]])
        p.put(geo.frame(np.array([a, 0, za]) - nz * t2, ex, (0, 1, 0)), both=False)
        q = [(a + 1.5, float(ztop(a + 1.5)) - t2 / 2), (c - 1.5, float(ztop(c - 1.5)) - t2 / 2)]
        J.append(geo.joint(p, p.feat("side", "edge", [(1.5, y0 - 0.05), (L - 1.5, y0 - 0.05)]), side, side.feat(pid, "face", q), "edge", "seco" if pid == "hatch" else "blanca"))
    # --- dónde va cada cosa
    lo, hi = X0 + NOSE + tp + 1 + E["batt"]["len"] / 2, (mid if mid is not None and mid - X0 > 60 else xt) - 1 - E["batt"]["len"] / 2
    if over:
        hi = X[-1] - 2 - E["batt"]["len"] / 2
    wall = 2 * (X1 - X0) * (B["h"] + 2 * y1)
    xm = 0.5 * (X0 + X1)
    info = {"X0": X0, "X1": X1, "x_h": X1, "zs": zr, "half": lambda x: y1 + 0 * np.asarray(x, float), "inner": lambda x: y0 + 0 * np.asarray(x, float), "ztop": ztop, "zbot": lambda x: zb + 0 * np.asarray(x, float), "lon": lambda x: 0.0,
            "front": X0 + NOSE, "bat_z": lambda x: (u["tubo"]["z"] + u["tubo"]["d"] / 2 if over else zb + t3) + 1.0,
            "firewall": (X1 - NOSE - tb, X1 - NOSE) if B["push"] else (X0 + NOSE, X0 + NOSE + tp), "formers": [{"id": f"former_{i + 1}", "x": x, "t": tp, "kind": "solid"} for i, x in enumerate(X)], "battery": (lo - 3, max(hi, lo) + 3), "bolt_x": xm, "esc_x": xt, "servo_x": xm,
            "t_ply": tp, "deck_area": wall, "doublers": [], "thrust": thr, "_side": side, "z": (zb, top), "over": over,
            "equipo": [{"que": "receptor", "x": X[-1] - 22.0 if over else 0.5 * (xa + xt)}, *([{"que": "motor", "x": X1 + 16.0}, {"que": "variador", "x": X1 - 30.0}] if B["push"] else [])],
            "herrajes": [{"g": 4.0, "x": X0 + 5.0}]}
    return P, [], J, info


def _win(y, z0, z1):
    c = min(4.0, (z1 - z0) / 3)
    return np.array([(-y + c, z0), (y - c, z0), (y, z0 + c), (y, z1 - c), (y - c, z1), (-y + c, z1), (-y, z1 - c), (-y, z0 + c)])


# ------------------------------------------------------------------------------------------------------------ el motor
def motor_check(kit, comp, b, acro):
    return {"bad": None, "use": {}}


def motor_build(d, b, SS, F, bi, ctx):
    """El motor lo coge el cajón. Aquí, lo que se compra para acabar el avión: en los demás lo piden el cuerpo de caja y la cola, que éste no tiene."""
    if bi.get("thrust"):
        comprar(ctx, 4, "4 tornillos M3 con tuerca de garra para el motor")
    comprar(ctx, 1, "1 correa de velcro para la batería")
    comprar(ctx, 1, "Cinta con fibra para reforzar la panza")
    for s in ("Cola blanca para madera", "Epoxi de 30 minutos", "Pegamento de cianoacrilato"):
        comprar(ctx, 1, s, "glue")
    a = balsa_mass.film_area(d, SS, bi, every=True) + (aletas_area(d) if d["winglets"]["on"] else 0.0)
    comprar(ctx, 1, f"Lámina para forrar, unos {math.ceil(a * 1.15 / 1e5) * 10:.0f} dm²", "cover")
    return [], [], [], {}


def comprar(ctx, n, text, kind="hardware"):
    ctx["buy"].append({"kind": kind, "mat": None, "t": None, "size": None, "qty": n, "text": text})


def aletas_area(d, p=None):
    """Lo que se forra de las dos derivas (mm²), por las dos caras."""
    W = d["winglets"]
    return 2 * 2 * (abs(geo.area(p.out)) if p is not None else W["height"] * (W["root_chord"] + W["tip_chord"]) / 2) * 1.03


# ------------------------------------------------------------------------------------------------------------ las derivas de las puntas
def aletas_check(kit, comp, b, acro):
    d = kit.d
    if not d["winglets"]["on"]:
        return {"bad": None, "use": {}, "t": 0}
    W, z = d["winglets"], kit.wings[0].z
    load = bc.tail_load(z["W"], z["n"]) * 0.6 / 2               # la mitad de lo que se le cuenta a una deriva, en cada una
    M = load * 0.45 * W["height"]
    t = next((t for t in (3, 4, 5) if bc.rect_bend(M, W["root_chord"], geo.t_nom(b, t), "balsa") <= 1), 5)
    use = {"chapa de la deriva": bc.rect_bend(M, W["root_chord"], geo.t_nom(b, t), "balsa"), "tornillos": bc.crush(M / 0.35 / W["root_chord"] + load / 2, 3.0, 3.0, "ply")}
    return {"bad": None if max(use.values()) <= 1 else ("tail", round(max(use.values()), 2)), "use": use, "t": t}


def aletas_build(d, b, SS, F, bi, ctx):
    c = ctx["comp"]
    if not d["winglets"]["on"]:
        return [], [], [], {}
    kit = ctx["kit"]
    from mech3d import aircraft_fw as fw
    W = d["winglets"]
    tip = kit.wings[0].info["tip"]                              # la tapa de la punta: contrachapado, a plomo
    M = tip.place[0][1]
    Q = geo.at(M, np.c_[tip.out, np.zeros(len(tip.out))])
    x0, y = fw.winglet_x0(d), float(Q[:, 1].max())
    zl = float(Q[:, 2].min()) - 2.0
    zm = float(np.median(Q[:, 2]))
    H, cr, ct, sw = W["height"], W["root_chord"], W["tip_chord"], W["sweep"]
    top, r = zm + H, min(0.35 * ct, 14.0)
    a, e = np.array([x0 + cr, zm]), np.array([x0 + sw + ct, top])                  # borde de atrás: de la raíz a la punta
    q = [(x0, zl + 3), (x0 + 3, zl), (x0 + cr - 3, zl), (x0 + cr, zl + 3), (x0 + cr, zm), tuple(e + (a - e) * r / np.hypot(*(a - e))), tuple(e + (-0.35 * r, -0.2 * r)), tuple(e + (-r, 0))]
    q += [(x0 + sw + r, top), (x0 + sw + 0.35 * r, top - 0.2 * r), (x0 + sw, top - 0.6 * r), (x0, zm)]
    t = c.z["t"]
    p = geo.BPart("fin_tip", "Deriva de la punta", "vtail", "balsa", t, b, geo.ccw(geo.tidy(np.array(q) - (x0, 0))), qty=2, mirror=True, split="butt", where="Una en cada punta del ala, por fuera.",
                  how="Lija redondos los cantos. Se atornilla a la tapa de la punta con dos tornillos de nailon de 3 mm: así se quita para guardar el ala.")
    if cr > 0:                                                  # la veta, a lo largo de la deriva
        g = math.pi / 2 - math.atan2(sw + (ct - cr) / 2, H)
        cs, sn = math.cos(g), math.sin(g)
        T = np.eye(4)
        T[:2, :2] = [[cs, -sn], [sn, cs]]
        p.out = geo.ccw(p.out @ T[:2, :2])
        lo = p.out.min(0)
        p.out = p.out - lo
        T[:2, 3] = T[:2, :2] @ lo
    F0 = geo.frame((x0, y + 0.05 + p.tr, 0), (1, 0, 0), (0, 0, 1)) @ T
    p.put(F0)
    inv, back = np.linalg.inv(F0), np.linalg.inv(M)
    X = [q for q in np.linspace(max(x0, Q[:, 0].min()) + 14, min(x0 + cr, Q[:, 0].max()) - 14, 40)]
    lohi = lambda x: [f(k[2] for k in _cross(Q, x)) for f in (min, max)]
    ok = [x for x in X if lohi(x)[1] - lohi(x)[0] >= 6.8]
    J = []
    for x in (ok[0], ok[-1]) if len(ok) > 1 else ():
        zc = sum(lohi(x)) / 2
        for k, I in ((p, inv), (tip, back)):
            u = (I @ np.array([x, y, zc, 1.0]))[:2]
            k.hole(geo.circle(*u, 1.6))
    f = p.feat("wing", "face", (np.c_[Q, np.ones(len(Q))] @ inv.T)[:, :2])
    J.append(geo.joint(p, f, tip, tip.feat("fin", "face", tip.out), "face", "seco"))
    p.stage = "aletas"
    comprar(ctx, 4, "4 tornillos de nailon M3 de 12 mm con tuerca para las derivas")
    area = aletas_area(d, p)
    return [p], [], J, {"lamina": [{"a": area, "x": x0 + 0.5 * cr}], "pasos": [{"key": "aletas", "title": "Las derivas de las puntas", "wait": "", "after": "film", "dir": (0, 1.0, 0), "far": (0, 60, 0),
                        "text": ["Fórralas aparte.", "Atornilla cada una a la punta del ala, en las tuercas que pegaste por dentro de la tapa.", "Tienen que quedar a plomo y mirando hacia delante, paralelas al cajón."]}]}


def _cross(Q, x):
    """Puntos del contorno Q donde corta la vertical x."""
    out = []
    for a, c in zip(Q, np.roll(Q, -1, 0)):
        if (a[0] > x) != (c[0] > x):
            out.append(a + (c - a) * (x - a[0]) / (c[0] - a[0]))
    return out or [Q[0]]
