"""BALSA: motores que no van en el morro del cuerpo (docs/avion/specs/balsa_todos.md §1.2). Encargo B.

    empuje_*        el que empuja, en la cola del cuerpo: el cortafuegos lo hace la caja (balsa_caja); aquí, sus cuentas y dónde pesa
    gondolas_*      uno, dos o tres motores por ala: dos costados de contrachapado con el hueco del ala recortado, que se meten por el borde de ataque
    turbinas_*      turbinas colgadas del ala: anillos de contrachapado y un pilón de dos tablas
    pilon_*         el motor en alto, sobre el centro del ala: dos tablas de abedul que bajan por los dos lados de la costilla del centro
    Vigas           los dos tubos de cola de un cuerpo corto (los pide balsa_caja)
Todo se pega sobre el ala ya chapada: al ala sólo se le piden costillas debajo (`stations`). Sólo biblioteca estándar y numpy.
"""
import math

import numpy as np

from mech3d import balsa_calc as bc, balsa_geo as geo, balsa_mass, foam_v3 as v3

R = geo.RULES
LIP, AIR = 3.0, 0.25                                            # madera por delante del cortafuegos · aire entre el ala y su hueco
ARM = 7.0                                                       # lo mínimo que sobra del costado por encima y por debajo del ala
WIDE = 30.0                                                     # ancho por dentro de una góndola: cabe un variador de 30 A
SIDE_G = 15.0                                                   # tirón de lado de un motor suelto, en g
BACK = (0.36, 0.60)                                             # hasta dónde abraza el ala, por arriba y por abajo (parte de la cuerda)


def _z(d, S, F, SS):
    """Las góndolas del diseño, ya con sus medidas (aircraft_body.nacelles)."""
    from mech3d import aircraft_body as body
    return body.nacelles(d, F, SS)


def put_buy(ctx, n, text, kind="hardware"):
    ctx["buy"].append({"kind": kind, "mat": None, "t": None, "size": None, "qty": n, "text": text})


def pattern(d):
    return tuple(float(q) / 2 for q in str(d["engines"].get("pattern") or d["fuselage"]["firewall"]["pattern"]).split("x"))


def mount(d, y, z, room=None, r=4.0):
    """Agujeros de un motor en su cortafuegos, en (Y, Z): cuatro tornillos, el eje y, si se dice dónde, los cables."""
    a, c = pattern(d)
    sh = min(4.0, min(a, c) - 3.2)
    out = [geo.circle(y, z, sh)] + [geo.circle(y + p * a, z + q * c, 1.6) for p, q in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    return out + ([geo.circle(*room, r)] if room else [])


def tabs(p, side, y0, y1, zs, ln, X, t, J, glue="epoxi", to=None):
    """Lengüetas de una pieza en el plano YZ (cara de delante en X, grosor t) que atraviesan el costado `side`: su ranura y su unión. to(x, z) = plano del costado."""
    w = geo.slot_w(tabs.b, side.mat, t, 0.0, side.size)
    for i, z in enumerate(zs, start=1):
        f = p.feat(f"tab_{side.id}_{i}", "tab", geo.rect(min(y0, y1), z - ln / 2, max(y0, y1), z + ln / 2), ln, abs(y1 - y0))
        Q = [to(X + t / 2 + a, z + b) for a, b in ((-w / 2, -(ln + 0.2) / 2), (w / 2, -(ln + 0.2) / 2), (w / 2, (ln + 0.2) / 2), (-w / 2, (ln + 0.2) / 2))]
        side.hole(Q)
        J.append(geo.joint(p, f, side, side.feat(f"{p.id}_{i}", "slot", Q, w, side.tr), "tab", glue))


def room_for(kit, L):
    """Si una costilla pedida cae casi encima de la última que cogen las varillas, las varillas llegan un poco más allá, hasta ella, y es la misma: dos costillas pegadas no se pueden cortar."""
    z = kit.wing("wing").z
    r, P = z.get("reach"), z.get("panel")
    if not r or P is None or not z.get("rod_x"):
        return
    k = 1.0 if kit.wing("wing").id == "peine" else P.cos         # (el peine de siempre toma la Y pedida como estación, sin girarla)
    for s in sorted(q / k for q in L):
        if 0.01 < abs(s - r) < 14.0:
            to = s if s > r else s + 14.0
            web = all((x - float(P.x_spar(to))) * math.cos(math.radians(P.theta)) > z["rod_d"] / 2 + 4.5 for x in z["rod_x"])      # (con el larguero en flecha, más allá el alma se arrima al tubo)
            if not web:
                if s < r and r - s <= 4.0:                      # son casi la misma: las varillas acaban en la pedida
                    z["reach"] = r = s
                continue
            if abs(to - r) <= 4.0 or all(P.H(to, x) >= z["rod_d"] + 1 + to * P.tan for x in z["rod_x"]):
                z["reach"] = r = to


# ------------------------------------------------------------------------------------------------------------ empuje
def empuje_check(kit, comp, b, acro):
    return {"use": {}, "bad": None}


def empuje_build(d, b, SS, F, bi, ctx):
    r = bi["rear"]
    eq = [{"que": "motor", "x": r["x"] + 18.0}, {"que": "variador", "x": bi["esc_x"]}]
    if not ctx["kit"].t["booms"]:                               # el receptor, también atrás: el morro de éstos siempre pesa
        eq.append({"que": "receptor", "x": bi["esc_x"] - 5.0})
    return [], [], [], {"equipo": eq}


# ------------------------------------------------------------------------------------------------------------ góndolas de hélice
class Gondola:
    """Medidas de una góndola (la derecha): costados en y ± `off`, cortafuegos y altura."""

    def __init__(self, n, d, S, b, face):
        a, c = pattern(d)
        self.t, self.tb = geo.t_real(b, "ply", 3), geo.t_real(b, "birch", 3)
        self.n, self.y, self.z, self.x = n, n["y"], n["z"], n["x"]
        self.wi = max(WIDE, 2 * (a + 3.4))                      # por dentro
        self.off = self.wi / 2 + self.t / 2
        self.face, self.S = face, S
        self.zt = self.zb = None
        lo, hi = [], []
        for y in (self.y - self.off, self.y + self.off):
            xl, cr = self.le(y)
            g = np.linspace(xl + 1, xl + BACK[0] * cr, 40)
            hi.append(float(face(g, y, True).max()))
            lo.append(float(face(g, y, False).min()))
        r = max(n["D"] / 2 - 2, c + 6.5)
        self.zt, self.zb = max(self.z + r, max(hi) + ARM), min(self.z - r, min(lo) - ARM)

    def le(self, y):
        """(borde de ataque, cuerda) del ala en Y."""
        t = min(y / float(self.S.wpoint(1.0, 0.25)[1]), 1.0)
        a, c = float(self.S.wpoint(t, 0.0)[0]), float(self.S.wpoint(t, 1.0)[0])
        return a, c - a

    def cheek(self, y):
        """Contorno (X, Z) del costado en Y: un brazo por encima y otro por debajo del ala, con su hueco abierto por detrás."""
        xl, c = self.le(y)
        xu, xd = xl + BACK[0] * c, xl + BACK[1] * c
        s = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 30))
        gu, gd = xl + (xu - xl) * s, xl + (xd - xl) * s
        up, dn = self.face(gu, y, True) + AIR, self.face(gd, y, False) - AIR
        k = gu > xl + 0.6                                       # la nariz del hueco, redonda como el listón
        zn = (up[0] + dn[0]) / 2
        gap = np.vstack([np.c_[gu[k], up[k]][::-1], [(xl - AIR - 0.2, zn + 1.2), (xl - AIR - 0.2, zn - 1.2)], np.c_[gd[gd > xl + 0.6], dn[gd > xl + 0.6]]])
        flat = xl + 0.12 * c
        top = [(self.x, self.zt), (flat, self.zt), (xu, float(up[-1]) + 3.0)]
        bot = [(xd, float(dn[-1]) - 3.0), (flat, self.zb), (self.x, self.zb)]
        return geo.ccw(geo.tidy(np.vstack([top, gap, bot]), 0.3)), flat


def _spots(kit, b):
    d, S = kit.d, kit.SS["wing"]
    t = geo.t_real(b, "ply", 3)
    a = pattern(d)[0]
    off = max(WIDE, 2 * (a + 3.4)) / 2 + t / 2
    return [(n["y"] + k * off + t / 2) for n in _z(d, S, kit.F, kit.SS) for k in (-1, 1)]


def gondolas_stations(kit, comp, b):
    return {"wing": _spots(kit, b)}


def gondolas_check(kit, comp, b, acro):
    """Cada motor tira con su parte de dos veces el peso, y suelto pega tirones de 15 g de lado. Lo aguantan los cantos de los costados pegados al ala."""
    d, SS = kit.d, kit.SS
    L, M = _z(d, SS["wing"], kit.F, SS), d["mass"]["target_g"] / 1000
    E = balsa_mass.elec(d)
    N = sum(n["sides"] for n in L)
    use, bad = {}, None
    for n in L:
        S, t = SS["wing"], geo.t_real(b, "ply", 3)
        c = n.get("c") or S.cr
        ln = (BACK[0] + BACK[1]) * c                            # lo que toca cada costado
        T = 1.5 * 2 * M * bc.G / N
        m = (E["motor_g"] + E["prop_g"]) / N / 1000 + 0.03
        arm = float(S.wpoint(n["s"] / S.L, 0.0)[0]) - n["x"] + 0.2 * c
        side = 1.5 * SIDE_G * bc.G * m
        k = f" {n['i']}" if len(L) > 1 else ""
        use["góndola pegada" + k] = bc.glued(T + side * arm / WIDE, 2 * ln * t * 0.7, "balsa")
        use["costados de la góndola" + k] = side * arm / (2 * 20.0) / (ARM * t) / bc.LIM["ply"]["bend"]
    room_for(kit, _spots(kit, b))
    bad = next((("gondola", round(v, 2)) for v in use.values() if v > 1), None)
    for y in SS["wing"].breaks:                                 # un ala con quiebros: la góndola, entera en un tramo
        q = _spots(kit, b)
        if any(min(c) - 9.0 < y < max(c) + 9.0 for c in zip(q[::2], q[1::2])):
            bad = bad or ("quiebro", round(float(y)))
    return {"use": use, "bad": bad}


def gondolas_build(d, b, SS, F, bi, ctx):
    tabs.b = b
    wi = ctx["kit"].wing("wing").info
    L = _z(d, SS["wing"], F, SS)
    P, B, J, eq, area, ids = [], [], [], [], [], []
    for n in L:
        i = n["i"]
        g = Gondola(n, d, SS["wing"], b, wi["face"])
        t, tb, pre, of = g.t, g.tb, f"nac{i}_", f" {i}" if len(L) > 1 else ""
        kw = dict(qty=2, mirror=True)
        sides, flats = [], []
        for k, nm in ((-1, "de dentro"), (1, "de fuera")):
            y = g.y + k * g.off
            Q, flat = g.cheek(y)
            flats.append(flat)
            p = geo.BPart(f"{pre}cheek_{'in' if k < 0 else 'out'}", f"Costado {nm} de la góndola{of}", "nacelle", "ply", 3, b, Q - (g.x, 0), grain="free",
                          where="A los lados del motor, abrazando el ala." , how="Mételo por delante hasta que el ala haga tope y pégalo con epoxi, encima de su costilla.", **kw)
            p.put(geo.frame((g.x, y + t / 2, 0), (1, 0, 0), (0, 0, 1)))
            sides.append(p)
        to = lambda x, z: (x - g.x, z)
        h = g.zt - g.zb
        yi = g.wi / 2 - 0.05

        def cross(pid, name, mat, X, z0, z1, holes, where, how, th):
            """Una pieza atravesada entre los dos costados, con dos lengüetas por lado."""
            ln = min(12.0, (z1 - z0) / 2 - 5)
            zs = [z0 + 0.26 * (z1 - z0), z1 - 0.26 * (z1 - z0)]
            Y = g.wi / 2 + t
            Q = []
            for s in (1, -1):
                E_ = [(yi, z0)] + [q for z in zs for q in ((yi, z - ln / 2), (Y, z - ln / 2), (Y, z + ln / 2), (yi, z + ln / 2))] + [(yi, z1)]
                Q += [(g.y + s * u, v) for u, v in (E_ if s > 0 else E_[::-1])]
            p = geo.BPart(pid, name, "nacelle", mat, 3, b, Q, holes=holes, grain="free", where=where, how=how, **kw)
            p.put(geo.frame((X, 0, 0), (0, 1, 0), (0, 0, 1)))
            for s, side in ((-1, sides[0]), (1, sides[1])):
                tabs(p, side, g.y + s * yi, g.y + s * Y, zs, ln, X, th, J, to=to)
            P.append(p)
            return p
        xf = g.x + LIP
        c = pattern(d)[1]
        zc = g.z - c - 9.5
        cable = (g.y, zc) if zc - 4 > g.zb + 6.3 else (g.y, g.z + c + 9.5) if g.z + c + 19.8 < g.zt else None
        P += sides
        cross(pre + "wall", f"Cortafuegos de la góndola{of}", "birch", xf, g.zb + 3.3, g.zt - 3.3, mount(d, g.y, g.z, cable), "Delante de la góndola: aquí va el motor.",
              "Pégalo con epoxi a los dos costados.", tb)
        xe = min(g.le(g.y - g.off)[0], g.le(g.y + g.off)[0])
        x2 = xe - 5.0 - t
        if x2 - xf - tb > 12:                                   # junto al ala, si hay sitio
            zm, r = (g.zt + g.zb) / 2, min(7.0, g.wi / 2 - 6)
            cross(pre + "frame", f"Cuaderna de la góndola{of}", "ply", x2, g.zb + 3.3, g.zt - 3.3, [geo.circle(g.y, zm, r)], "Justo delante del ala.",
                  "Por el agujero pasan los cables. Haz otro igual con el cúter en la chapa del ala, detrás de ella.", t)
        # tapa y piso: balsa con la veta de lado a lado, encima de los cantos de los costados
        t3 = geo.t_real(b, "balsa", 3)
        w, x0, x1 = g.wi / 2 + t, g.x, min(flats) - 0.5
        for up, nm, wh, how in ((True, "Tapa", "Encima de la góndola.", "Va suelta, con dos tornillitos o cinta: debajo queda el variador."), (False, "Piso", "Debajo de la góndola.", "Pégalo y redondea las esquinas con la lija.")):
            q = geo.BPart(pre + ("lid" if up else "floor"), f"{nm} de la góndola{of}", "nacelle", "balsa", 3, b, geo.rect(-w, -x1, w, -x0), split="butt", where=wh, how=how, **kw)
            z = g.zt + 0.05 if up else g.zb - 0.05 - t3
            q.put(geo.frame((0, g.y, z), (0, 1, 0), (-1, 0, 0)))
            for s, side in ((-1, sides[0]), (1, sides[1])):
                f = q.feat(side.id, "face", geo.rect(s * w, -x1, s * (w - t), -x0))
                zz = g.zt if up else g.zb
                J.append(geo.joint(q, f, side, side.feat(q.id, "edge", [to(x0, zz), to(x1, zz)]), "face", "seco" if up else "blanca"))
            P.append(q)
        zm = g.z
        B.append(geo.Bulk(f"motor_{i}", f"Motor{of}", "block", [v3.Rod([(g.x + LIP - 28, g.y, zm), (g.x + LIP, g.y, zm)], min(14.0, d["engines"]["motor_d"] / 2))], 0.0, (g.x - 14, g.y, zm), qty=2, both=True, group="motor", where="En su cortafuegos."))
        B[-1].prop = (g.x + LIP - 32, g.y, zm)                  # dónde gira la hélice, para dibujarla
        B[-1].stage = "gondolas_motor"
        k = 1.0 / len(L)
        eq += [{"que": "motor", "x": g.x - 14.0, "k": k}, {"que": "variador", "x": (xf + xe) / 2, "k": k}]
        area.append({"a": 2 * 2 * (h * (x1 - x0) + (g.wi + 2 * t) * 40), "x": (x0 + x1) / 2})
        ids.append(pre)
    for p in P:
        p.stage, p.peso = "gondolas", "Ala"
    N = 2 * len(L)
    put_buy(ctx, 4 * N, f"{4 * N} tornillos M3 con tuerca de garra para los motores")
    put_buy(ctx, N, f"{N} variadores, uno por motor, y cable para llegar a la batería por dentro del ala")
    txt = ["Mete cada costado por el borde de ataque, a los dos lados de donde irá el motor: el ala tiene que llegar al fondo de su hueco.",
           "Antes de pegar, encaja entre los dos el cortafuegos" + (" y la cuaderna." if any(p.id.endswith("frame") for p in P) else "."),
           "Míralo desde arriba: el cortafuegos queda a escuadra con el cuerpo.", "Pega con epoxi y repasa las juntas con el dedo.", "Abre un paso para los cables en la chapa del ala, dentro de la góndola: siguen por los agujeros de las costillas hasta el centro."]
    pasos = [{"key": "gondolas", "ala": True, "title": "Góndolas de los motores", "wait": "Epoxi: 30 minutos.", "text": txt, "after": "ail2", "dir": (-1, 0, 0), "far": (-110, 0, 0)},
             {"key": "gondolas_motor", "title": "Motores en sus góndolas", "wait": "", "text": ["Atornilla cada motor a su cortafuegos y deja el variador dentro de la góndola, donde le dé el aire.", "Mejor si las hélices de un lado giran al revés que las del otro."],
              "after": "film", "dir": (-1, 0, 0), "far": (-150, 0, 0)}]
    figs = [{"title": f"Góndola{'' if len(L) == 1 else ' ' + str(i)}, vista de lado", "note": "El morro va a la izquierda. Son iguales en las dos alas, en espejo.", "ids": [f"^nac{i}_"], "view": "lado", "solo": True} for i in range(1, len(L) + 1)]
    return P, B, J, {"equipo": eq, "lamina": area, "pasos": pasos, "figs": figs}


# ------------------------------------------------------------------------------------------------------------ cruces de tablas
def bridge(pid, name, mat, b, y, half, t, X, z0, z1, zs, ln, sides, to, J, holes=(), where="", how="", pair=True, body=None):
    """Pieza en el plano YZ entre dos tablas que van a `half` del centro `y` (cara de dentro), con lengüetas en las alturas `zs`. `body` = contorno (Y, Z) si no es un rectángulo."""
    tabs.b = b
    yi, Y = half - 0.05, half + t
    Q = []
    for s in (1, -1):
        E = [(yi, z0)] + [q for z in zs for q in ((yi, z - ln / 2), (Y, z - ln / 2), (Y, z + ln / 2), (yi, z + ln / 2))] + [(yi, z1)]
        Q += [(y + s * u, v) for u, v in (E if s > 0 else E[::-1])]
    if body is not None:
        Q = body(Q)
    p = geo.BPart(pid, name, "nacelle", mat, 3, b, Q, holes=holes, grain="free", where=where, how=how, **(dict(qty=2, mirror=True) if pair else {}))
    p.put(geo.frame((X, 0, 0), (0, 1, 0), (0, 0, 1)), both=pair)
    th = geo.t_real(b, mat, 3)
    for s, side in zip((-1, 1), sides):
        if side is not None:
            tabs(p, side, y + s * yi, y + s * Y, zs, ln, X, th, J, to=to)
    return p


# ------------------------------------------------------------------------------------------------------------ turbinas colgadas del ala
POD_W = 20.0                                                    # entre las dos tablas del pilón


def turbinas_stations(kit, comp, b):
    t = geo.t_real(b, "ply", 3)
    if kit.d["engines"].get("mount") == "tail":
        return {}
    return {"wing": [n["y"] + k * (POD_W + t) / 2 + t / 2 for n in _z(kit.d, kit.SS["wing"], kit.F, kit.SS) for k in (-1, 1)]}


def turbinas_check(kit, comp, b, acro):
    """Las dos turbinas empujan juntas lo que pesa el avión; cada una, suelta, pega tirones de 15 g de lado. Las sujetan los cantos de las dos tablas del pilón, pegados al ala."""
    d, M, E = kit.d, kit.d["mass"]["target_g"] / 1000, balsa_mass.elec(kit.d)
    n = _z(d, kit.SS["wing"], kit.F, kit.SS)[0]
    if n.get("mount") == "tail":
        return {"use": {}, "bad": ("turbina_cola", 0)}
    t, T, h = geo.t_real(b, "ply", 3), 1.5 * M * bc.G / 2, n["D"] / 2 + 19
    m, ln = E["motor_g"] / 2 / 1000 + 0.03, 0.5 * n["c"]
    side = 1.5 * SIDE_G * bc.G * m
    use = {"pilón de la turbina pegado": bc.glued(T + 4 * T * h / ln + 2 * side * h / POD_W, 2 * ln * t, "balsa"),
           "tablas del pilón": bc.rect_bend(side * h / 2, 0.6 * ln, t, "ply", 2)}
    room_for(kit, turbinas_stations(kit, comp, b).get("wing") or [])
    return {"use": use, "bad": next((("gondola", round(v, 2)) for v in use.values() if v > 1), None)}


def turbinas_build(d, b, SS, F, bi, ctx):
    face = ctx["kit"].wing("wing").info["face"]
    n, S = _z(d, SS["wing"], F, SS)[0], SS["wing"]
    t, tb, D, e = geo.t_real(b, "ply", 3), geo.t_real(b, "birch", 3), n["D"], d["engines"]["edf_d"]
    P, J, half = [], [], POD_W / 2
    g = Gondola.__new__(Gondola)
    g.S = S
    y = n["y"]
    xl, c = g.le(y)
    x0, xe = n["x"], n["x"] + n["N"]
    dn = lambda X, Y: float(np.min(face(np.atleast_1d(np.asarray(X, float)), Y, False)))
    x1, x2 = max(xl + 0.06 * c, x0 + 6), xl + 0.60 * c
    lo = min(dn(np.linspace(x1, x2, 20), y + k * half) for k in (-1, 1))
    z = min(n["z"], lo - D / 2 - 19)
    zr, to = z + D / 2 + 1.0, lambda x, zz: (x - x0, zz)
    sides = []
    for k, nm in ((-1, "de dentro"), (1, "de fuera")):
        Y = y + k * (half + t / 2)
        gx = np.linspace(x1, x2, 25)
        top = np.minimum(face(gx, Y - t / 2, False), face(gx, Y + t / 2, False)) - AIR
        Q = [(x0 - 1.5, zr), (xe + 7.0, zr), (x2, top[-1] - 4.0), *np.c_[gx, top][::-1], (x1 - 3, top[0] - 6), (x0 - 1.5, zr + 14)]
        p = geo.BPart(f"pod_board_{'in' if k < 0 else 'out'}", f"Tabla {nm} del pilón", "nacelle", "ply", 3, b, geo.ccw(geo.tidy(np.array(Q) - (x0, 0), 0.3)), qty=2, mirror=True, grain="free",
                      where="Entre la turbina y el ala, debajo de una costilla.", how="Pega su canto a la chapa del ala con epoxi y repasa la junta con un cordón.")
        p.put(geo.frame((x0, Y + t / 2, 0), (1, 0, 0), (0, 0, 1)))
        sides.append(p)
    P += sides
    r = e / 2 + 1.3
    spots = [x0 + 3.0, (x0 + xe) / 2 - tb / 2, xe - 3.0 - tb]
    z1, zt = zr + 12.0, zr + 7.5

    ring = lambda Q: _ring(y, z, D / 2, half - 0.05, half + t, zt, 7.0, z1)      # el aro, con su cabeza cuadrada
    for i, x in enumerate(spots, start=1):
        p = bridge(f"pod_ring_{i}", f"Aro de la turbina {i}", "birch", b, y, half, t, x, zr, z1, [zt], 7.0, sides, to, J, [geo.circle(y, z, r)], "Alrededor de la turbina.",
                   "Lija redondo el borde de delante: por ahí entra el aire." if i == 1 else "Aquí se atornillan las orejas de la turbina." if i == 2 else "", body=ring)
        P.append(p)
    fan = geo.Bulk("turbina", "Turbina", "block", [v3.Rod([(x0 + 14, y, z), (x0 + 14 + 0.85 * e, y, z)], e / 2)], 0.0, (x0 + 14 + 0.4 * e, y, z), qty=2, both=True, group="motor", where="Dentro de los aros.")
    gap = 2 * math.asin(min((half + 1.5) / (D / 2), 0.9))        # la hoja llega de un lado al otro del pilón
    skin = geo.Bulk("pod_funda", "Funda de lámina de la turbina", "block", [], 2 * math.pi * D * n["N"] * 0.35 * 1.38e-3 / 2, (x0 + n["N"] / 2, y, z), qty=2, both=True, where="Enrollada sobre los aros.",
                    buy=f"Funda de la turbina: hoja de poliéster de 0,35 mm de {geo.num(math.ceil(n['N']))} × {geo.num(math.floor((2 * math.pi - gap) * D / 2))} mm, enrollada")
    skin.shape = [geo.Shell(*_tube(x0, xe, y, z, D / 2 + 0.2, 0.35, gap=gap))]
    for p in [*P, fan, skin]:
        p.stage, p.peso = "turbinas", "Ala"
    fan.stage = "turbinas_motor"
    put_buy(ctx, 2, f"2 turbinas eléctricas de {geo.num(e)} mm con sus variadores")
    pasos = [{"key": "turbinas", "ala": True, "title": "Góndolas de las turbinas", "wait": "Epoxi: 30 minutos.", "text": ["Mete los tres aros entre las dos tablas del pilón, sin pegar.", "Pasa la turbina por los aros para que queden en línea y pega.",
                                                                                                     "Pega el pilón debajo del ala, con las tablas justo debajo de sus dos costillas. Míralo desde delante: tiene que colgar a plomo.", "Dobla la hoja de plástico alrededor de los aros, de un lado del pilón al otro, y pégala a ellos."],
              "after": "ail2", "dir": (0, 0, -1), "far": (0, 0, -90)},
             {"key": "turbinas_motor", "title": "Turbinas en sus góndolas", "wait": "", "text": ["Atornilla las orejas de cada turbina al aro del medio.", "Los cables suben por el pilón y siguen por los agujeros de las costillas."], "after": "film", "dir": (1, 0, 0), "far": (120, 0, 0)}]
    x = x0 + 14 + 0.4 * e
    return P, [fan, skin], J, {"equipo": [{"que": "motor", "x": x}, {"que": "variador", "x": xl + 0.2 * c}], "pasos": pasos,
                               "figs": [{"title": "Góndola de la turbina, vista de lado", "note": "El morro va a la izquierda. Son iguales en las dos alas, en espejo.", "ids": ["^pod_"], "view": "lado", "solo": True}]}


def _ring(y, z, r, hy, Y, zt, ln, z1):
    """Aro de radio r con una cabeza de ancho 2·hy hasta z1 y dos lengüetas en zt que llegan a ±Y."""
    a = math.acos(min(hy / r, 0.98))
    A = np.linspace(math.pi - a, 2 * math.pi + a, 60)
    low = [(y + r * math.cos(v), z + r * math.sin(v)) for v in A]
    right = [(y + hy, zt - ln / 2), (y + Y, zt - ln / 2), (y + Y, zt + ln / 2), (y + hy, zt + ln / 2), (y + hy, z1)]
    left = [(y - hy, z1), (y - hy, zt + ln / 2), (y - Y, zt + ln / 2), (y - Y, zt - ln / 2), (y - hy, zt - ln / 2)]
    return geo.ccw(low + right + left)


def _tube(xa, xb, y, z, r, t, r2=None, n=48, m=2, gap=0.0):
    """Las dos caras (estaciones × puntos) de una hoja enrollada de xa a xb; r2 = radio al final; gap = lo que queda abierto por arriba (radianes)."""
    a = np.linspace(math.pi / 2 + gap / 2, 2.5 * math.pi - gap / 2, n)
    X = np.linspace(xa, xb, m)
    f = lambda q: np.array([np.c_[np.full(n, x), y + (r + (0 if r2 is None else (r2 - r) * (x - xa) / (xb - xa)) + q) * np.cos(a), z + (r + (0 if r2 is None else (r2 - r) * (x - xa) / (xb - xa)) + q) * np.sin(a)] for x in X])
    return f(t), f(0.0)


# ------------------------------------------------------------------------------------------------------------ motor en alto, sobre el centro del ala
def _pilon(kit):
    n = next(q for q in _z(kit.d, kit.SS["wing"], kit.F, kit.SS) if q["kind"] == "pylon")
    return n, bool(n.get("push")), n["z"] - n["zb"]


def pilon_check(kit, comp, b, acro):
    """El motor tira (o empuja) en lo alto del pilón: lo aguantan las lengüetas, pegadas a la costilla doble del centro. De lado, las dos tablas y sus escuadras."""
    d, S, M = kit.d, kit.SS["wing"], kit.d["mass"]["target_g"] / 1000
    if kit.wings[0].t["seat"] != "alta":
        return {"use": {}, "bad": ("pilon_bajo", 0)}
    n, push, h = _pilon(kit)
    E, tb = balsa_mass.elec(d), geo.t_real(b, "birch", 3)
    c, H = S.cr, float(S.thick_at(0.0, 0.45)) if hasattr(S, "thick_at") else 0.12 * S.cr
    T, side = 1.5 * 2 * M * bc.G, 1.5 * SIDE_G * bc.G * (E["motor_g"] + E["prop_g"] + 15) / 1000
    base, tong = 0.42 * c, 0.24 * c                             # lo que apoya sobre el ala y lo que entra en ella
    deep = max(0.5 * H, 5.0)
    lever = max(float(kit.wing("wing").z.get("yc") or 0) - 3, 25.0)
    one = bc.glued(side * h / lever, 2 * 22.0 * tb, "balsa")    # con una capa en cada sitio
    layers = min(max(2, math.ceil(one)), 4)
    use = {"pilón a flexión": bc.rect_bend(T * h, tb, 0.8 * base, "birch", 2), "lengüetas del pilón": bc.glued(T + T * h / (0.6 * tong), 2 * tong * deep, "wood"),
           "pilón de lado": side * h * (3 + tb) / (2 * (base * tb ** 3 / 12 + base * tb * (3 + tb / 2) ** 2)) / bc.LIM["birch"]["bend"],
           "escuadras del pilón": one / layers}
    return {"layers": layers, "use": use, "bad": next((("pilon", round(v, 2)) for v in use.values() if v > 1), None)}


def pilon_build(d, b, SS, F, bi, ctx):
    kit = ctx["kit"]
    wi, S = kit.wing("wing").info, SS["wing"]
    face, W = wi["face"], kit.wing("wing").z
    n, push, h = _pilon(kit)
    a, c = pattern(d)
    tb, tp = geo.t_real(b, "birch", 3), geo.t_real(b, "ply", 3)
    y0 = tp + 0.05                                              # la costilla del centro mide `tp` a cada lado
    ym = y0 + tb / 2
    up = lambda x: np.maximum(face(np.atleast_1d(np.asarray(x, float)), y0, True), face(np.atleast_1d(np.asarray(x, float)), y0 + tb, True)) + 0.15
    bolt = (wi.get("bolts") or [{}])[0].get("X") or S.x0 + 0.85 * S.cr
    rods = [q["x"] + q["d"] / 2 for q in wi.get("rods") or []] or [S.x0 + 0.4 * S.cr]
    xs = min(rods) - 4
    xA, xB = max(S.x0 + 0.24 * S.cr, xs - 14), min(bolt - 12.0, S.x0 + 0.78 * S.cr)
    tA, tB = max(rods) + 3.0, xB - 3.0                          # la lengüeta, detrás de las varillas y delante de los tornillos
    sg = 1 if push else -1
    xm = n["x"] + (n["N"] if push else 0.0)                     # cara del cortafuegos
    xm = max(xm, xB + 8.0 - 31.0) if push else min(xm, xA - 8.0 + 31.0)      # la hélice gira a 31 mm de ahí: el pie del pilón y sus escuadras, a 8 mm de ella por lo menos
    z = float(up([min(max(n["xs"], xA), xB)])[0]) + h
    hh = c + 16.5                                               # medio alto del cortafuegos
    xf = xm - (tb if push else 0.0)                            # cara de delante del cortafuegos
    e_ = xf if push else xf + tb                                # canto de las tablas contra él
    g = np.linspace(xA, xB, 25)
    deep = lambda x: float(face(np.array([x]), ym, True)[0] - max(0.62 * (face(np.array([x]), ym, True)[0] - face(np.array([x]), ym, False)[0]), 5.0))
    tongue = [(tB, float(up([tB])[0])), (tB, deep(tB)), (tA, deep(tA)), (tA, float(up([tA])[0]))]
    bottom = [(x, float(v)) for x, v in zip(g, up(g)) if x < tA - 0.5] + tongue[::-1] + [(x, float(v)) for x, v in zip(g, up(g)) if x > tB + 0.5]
    back = e_ - sg * 50.0
    ztab = [z - c - 9.0, z + c + 9.0]
    tab = lambda q: [(e_, q - 4), (e_ + sg * tb, q - 4), (e_ + sg * tb, q + 4), (e_, q + 4)]
    end = [(e_, z - hh)] + tab(ztab[0]) + [(e_, z - c - 4.6), (e_ - sg * 9, z - c - 4.6), (e_ - sg * 9, z + c + 4.6), (e_, z + c + 4.6)] + tab(ztab[1]) + [(e_, z + hh), (back, z + hh), (back, z + 4)]
    Q = np.array(bottom + (end if push else end[::-1]))
    side = geo.BPart("pylon_board", "Tabla del pilón", "nacelle", "birch", 3, b, geo.ccw(geo.tidy(Q - (xA, 0), 0.3)), qty=2, mirror=True, grain="free", where="Sobre el centro del ala, una a cada lado de la costilla doble.",
                     how="Las lengüetas entran por las ranuras de la chapa y se pegan con epoxi a la costilla del centro.")
    side.put(geo.frame((xA, y0 + tb, 0), (1, 0, 0), (0, 0, 1)))
    # relleno entre las dos: dos capas de chopo, con el hueco de las tuercas libre
    lo = np.array([(x, float(v) + 1.0) for x, v in zip(g, up(g))])
    K = [(e_ - sg * 14, z - hh + 1), (e_ - sg * 14, z + hh - 1), (back + sg, z + hh - 1), (back + sg, z + 4)]
    K = np.vstack([lo, K if push else K[::-1]])
    core = geo.BPart("pylon_core", "Relleno del pilón", "nacelle", "ply", 3, b, geo.ccw(geo.tidy(K - (xA, 0), 0.3)), qty=2, grain="free", where="Entre las dos tablas del pilón, dos capas.", how="Separa las tablas justo lo que mide la costilla del centro.")
    core.put(geo.frame((xA, 0, 0), (1, 0, 0), (0, 0, 1)), both=False).put(geo.frame((xA, tp, 0), (1, 0, 0), (0, 0, 1)), both=False)
    I = geo.arr(K)
    m = I.mean(0)
    big = m + (I - m) * 0.55
    if np.ptp(big, axis=0).min() > 14:
        core.hole(big - (xA, 0))
    wy = max(a + 6.5, y0 + tb + 6.0)
    w = geo.slot_w(b, "birch", tb)
    holes = mount(d, 0.0, z)
    wall = geo.BPart("pylon_wall", "Cortafuegos del pilón", "nacelle", "birch", 3, b, geo.rect(-wy, z - hh, wy, z + hh), holes=holes, grain="free", where="En lo alto del pilón, " + ("detrás." if push else "delante."),
                     how="Pégalo con epoxi: las lengüetas de las dos tablas lo atraviesan. Pon las tuercas de garra antes.")
    wall.put(geo.frame((xf, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
    P, J = [side, core, wall], []
    for i, q in enumerate(ztab, start=1):
        f = side.feat(f"tab_{i}", "tab", np.array(tab(q)) - (xA, 0), 8.0, tb)
        for s in (1, -1):
            H = geo.rect(s * ym - w / 2, q - 4.1, s * ym + w / 2, q + 4.1)
            wall.hole(H)
            if s > 0:
                J.append(geo.joint(side, f, wall, wall.feat(f"side_{i}", "slot", H, w, tb), "tab", "epoxi"))
    J.append(geo.joint(core, core.feat("face", "face", core.out), side, side.feat("core", "face", core.out), "face", "epoxi"))
    # escuadras a los lados, sobre la chapa del ala
    yo = max(float(W.get("yc") or 25) + tp, y0 + tb + 20)
    N = ctx["comp"].z.get("layers", 2)
    for i, x in enumerate((xA + 6, xB - 6 - N * tb), start=1):
        base = [y0 + tb + 0.05, *np.linspace(y0 + tb + 4, yo, 4)]
        zb = [float(max(face(np.array([x]), q, True)[0], face(np.array([x + N * tb]), q, True)[0])) + 0.15 for q in base]
        ht = min(0.45 * h, 42.0)
        G = [(q, v) for q, v in zip(base, zb)] + [(yo, zb[-1] + 3.0), (base[0] + 3.0, zb[0] + ht), (base[0], zb[0] + ht)]
        p = geo.BPart(f"pylon_brace_{i}", f"Escuadra del pilón {i}", "nacelle", "birch", 3, b, geo.ccw(G), qty=2 * N, mirror=True, grain="free", where="A los lados del pilón, de pie sobre el ala: " + ("dos", "tres", "cuatro")[N - 2] + " capas en cada sitio.", how="Con epoxi: que no se mueva de lado.")
        for j in range(N):
            p.put(geo.frame((x + j * tb, 0, 0), (0, 1, 0), (0, 0, 1)))
        x_ = x + tb / 2 - xA
        J.append(geo.joint(p, p.feat("side", "edge", [G[0], G[-1]]), side, side.feat(f"brace_{i}", "face", [(x_, G[0][1]), (x_, G[-1][1])]), "edge", "epoxi"))
        P.append(p)
    for p in P:
        p.stage, p.peso = "pilon", "Ala"
    r = min(14.0, d["engines"]["motor_d"] / 2)
    mot = geo.Bulk("motor_alto", "Motor", "block", [v3.Rod([(xm, 0, z), (xm + sg * 28, 0, z)], r, both=False)], 0.0, (xm + sg * 14, 0, z), group="motor", where="En lo alto del pilón.")
    mot.stage, mot.prop = "pilon_motor", (xm + sg * 32, 0, z)
    put_buy(ctx, 4, "4 tornillos M3 con tuerca de garra para el motor")
    pasos = [{"key": "pilon", "ala": True, "title": "El pilón del motor", "wait": "Epoxi: un día entero.", "after": "ail2", "dir": (0, 0, 1), "far": (0, 0, 110),
              "text": ["Pega las tuercas de garra en el cortafuegos.", "Pega las dos tablas a los dos lados del relleno y mételas en el cortafuegos.", "Mete las lengüetas por las ranuras de la chapa del centro, hasta que las tablas apoyen en el ala.",
                       "Mira desde delante que queda a plomo y pega con epoxi. Luego pega las escuadras."]},
             {"key": "pilon_motor", "title": "El motor, en su pilón", "wait": "", "after": "film", "dir": (sg, 0, 0), "far": (sg * 120, 0, 0), "text": ["Atornilla el motor.", "Sus cables bajan pegados al pilón y entran en el cuerpo por delante del ala.",
                                                                                                                                     "Gíralo con la mano: la hélice no puede tocar nada."]}]
    info = {"equipo": [{"que": "motor", "x": xm + sg * 16.0}], "pasos": pasos, "slots": (tA - 0.2, tB + 0.2, y0 - 0.05, y0 + tb + 0.1), "lamina": [{"a": 2 * 60 * h, "x": (xA + xB) / 2}],
            "figs": [{"title": "Pilón del motor, visto de lado", "note": "El morro va a la izquierda. En gris, la costilla del centro.", "ids": ["^pylon_"], "ghost": ["^rib_0$"], "view": "lado", "solo": True}]}
    return P, [mot], J, info


def pilon_finish(kit, comp, m, b, ctx):
    """Las dos ranuras de las lengüetas en la chapa del centro, por arriba."""
    x0, x1, ya, yb = comp.info["slots"]
    n = 0
    for p in m.parts:
        if hasattr(p, "at") and p.id.startswith("skin_") and "top" in p.id and p.span[0] < ya + 1 and p.span[1] > yb:
            a, c = max(x0, float(p.x_ab[0](yb)) + 1.6), min(x1, float(p.x_ab[1](yb)) - 1.6)
            if c - a > 8:
                p.hole([p.at(y, x) for y, x in ((ya, a), (ya, c), (yb, c), (yb, a))])
                n += 1
    if not n:
        ctx["warn"]("info", "Abre tú, con el cúter, las dos ranuras del pilón en la chapa del centro del ala.")


# ------------------------------------------------------------------------------------------------------------ vigas: los dos tubos de cola de un cuerpo corto
class Vigas:
    """Las dos vigas de cola: cada una va entre dos costados de abedul, agarrada por dos tacos. Los costados se pegan al alma y a dos costillas del ala, y por detrás
    los une un tubo que cruza el cuerpo: entre el alma y ese tubo se llevan el tirón de la cola, y el ala no se retuerce."""

    def __init__(self, kit, b):
        from mech3d import aircraft_body as body
        d, SS, F = kit.d, kit.SS, kit.F
        self.kit, self.b, B = kit, b, body.boom_data(d, F, SS)
        S = self.S = SS["wing"]
        self.t = geo.t_real(b, "birch", 3)
        self.y, self.x1 = B["y"], min(float(B["x1"]), (kit.call(kit.one("tail"), "needs", kit, kit.one("tail"), b) or {}).get("tubo", 1e9))
        M, n = d["mass"]["target_g"] / 1000, kit.wings[0].z["n"]
        self.x_c0 = S.x0 + S.cr + 12.0                          # el tubo de través, más o menos (lo afina `place`)
        T = SS.get("htail")
        xt = float(T.x0 + 0.25 * T.cr) if T is not None else self.x1 - 40
        self.F = bc.tail_load(M, n) / 2
        self.arm = xt - self.x_c0
        self.M = self.F * self.arm
        low = lambda q: self.F * self.arm ** 3 / (3 * bc.LIM["tube"]["E"] * bc.I_round(*q)) / (0.04 * self.arm)
        self.tube = next((q for q in bc.TUBES if max(bc.round_bend(self.M, *q), low(q)) <= 1 and q[0] >= B["d"] - 3), bc.TUBES[-1])
        self.use = {"viga a flexión": bc.round_bend(self.M, *self.tube), "viga: lo que baja": low(self.tube)}
        self.D, self.half = self.tube[0], self.tube[0] / 2 + 4.0
        th = self.half + self.t + 0.05
        t = geo.t_real(b, "ply", 3)
        gap = 0.25 + 5.0 * abs(kit.wings[0].z["panel"].tan) if kit.wings[0].id not in ("peine", "peine_largo") else 0.25 + 0.1 * S.cr * abs(kit.wings[0].z["panel"].tan)      # (con más diedro, la costilla va más inclinada junto al costado)
        self.ribs = [self.y - th - gap, self.y + th + gap + t]
        # el tubo de través: cada lado aguanta F·brazo/(alma → tubo) en voladizo desde el cuerpo
        self.lever = self.x_c0 - (S.x0 + 0.32 * S.cr)
        self.R = self.M / self.lever + self.F
        m = self.R * max(self.y - float(F.ab(min(self.x_c0, F.Ln))[0]), 10.0)
        self.cross = next((q for q in bc.TUBES if bc.round_bend(m, *q) <= 1), bc.TUBES[-1])
        self.use["tubo de través"] = bc.round_bend(m, *self.cross)
        self.use["costados de la viga"] = bc.rect_bend(self.M, self.t, self.D + 10.0, "birch", 2)
        self.use["costados pegados al alma"] = bc.glued(self.M / self.lever, 2 * 45.0 * 8.0 * 0.5 + 2 * 12 * self.t * 3, "balsa")

    def place(self, x_after):
        """Coloca la viga con el ala ya hecha: (X, Z) del tubo de través, detrás de la cuaderna de detrás del ala (x_after = su cara de detrás)."""
        wi, S = self.kit.wing("wing").info, self.S
        self.face = wi["face"]
        c = S.cr
        P = wi["panel"]
        s = self.y / P.cos
        self.xs = max(float(P.x_spar((self.y + k_ * (self.half + self.t)) / P.cos)) for k_ in (-1, 0, 1))      # (larguero al sesgo: donde más atrás queda, entre los dos costados)
        w = self.kit.wing("wing").z
        self.wc = w["cap"][1]
        self.xt = float(P.x_le(s) + P.chord(s)) - R["te_skin"] - 6.0
        near = sorted(zip(wi["stations"], wi["ribs"]), key=lambda q: abs(q[0] - s))[:2]      # la chapa de atrás empieza 20 mm antes de donde acaban las costillas: el costado termina ahí, sin tocarla
        self.xt = min(self.xt, *(q.x0 + float(q.out[:, 0].max()) - R["te_skin"] - 1.5 for _, q in near))
        g = np.linspace(self.xs, float(P.x_le(s) + P.chord(s)) - 1, 40)
        k = [self.y - self.half - self.t, self.y + self.half + self.t]
        self.dn = lambda x: np.minimum(*(self.face(np.atleast_1d(np.asarray(x, float)), q, False) for q in k))
        self.up = lambda x: np.minimum(*(self.face(np.atleast_1d(np.asarray(x, float)), q, True) for q in k))
        self.z = float(self.dn(g).min()) - self.D / 2 - 5.0
        dc = self.cross[0]
        self.xc, self.zc = x_after + 5.0 + dc / 2, self.z - (self.D + dc) / 2 - 0.5
        self.x0 = self.xs + self.wc / 2 + 5.0
        assert c > 0
        return {"c": None, "aux": True, "S": S, "x": self.xc, "z": self.zc, "d": float(dc), "pin": None, "sc": None, "cable": None, "y": 0.0, "raiz": [], "xa": self.xc, "xb": self.xc}

    def build(self, ctx):
        b, t, D = self.b, self.t, self.D
        P, J, stk = [], [], []
        dc, xc, zc, z, y = self.cross[0], self.xc, self.zc, self.z, self.y
        w = self.kit.wing("wing").z
        e, hc = w["e"], w["cap"][0]
        xA, xB, x2 = self.xs + geo.t_real(b, "ply", 3) / 2 + 0.3, self.xt, xc + dc / 2 + 7.0
        xm = self.xs + self.wc / 2 + 0.6
        g = np.linspace(xm, xB, 14)
        lo, hi = self.dn(g), self.up(g)
        top = lo + np.maximum(0.62 * (hi - lo), 4.0)            # por dentro del ala, pegado a la costilla
        top = np.minimum(top, hi - e - 1.5)
        l0 = float(self.dn([xm])[0]) + e + hc + 0.6
        out = np.linspace(xB, x2, 8)[1:]
        x_te = float(self.S.x0 + self.S.cr)
        under = [(float(x), float(self.dn([min(x, x_te - 2)])[0]) - 0.6) for x in out]
        zb, zd = z - D / 2 - 5.5, zc - dc / 2 - 6.0
        Q = [(xm, zb), (xc - dc / 2 - 14, zb), (xc - dc / 2 - 6, zd), (x2, zd), *under[::-1], (xB, under[0][1]), *[(x, v) for x, v in zip(g, top)][::-1], (xA, float(top[0])), (xA, l0), (xm, l0)]
        sides, to = [], lambda x, zz: (x - xA, zz)
        for k, nm in ((-1, "de dentro"), (1, "de fuera")):
            Y = y + k * (self.half + t / 2)
            p = geo.BPart(f"boom_cheek_{'in' if k < 0 else 'out'}", f"Costado {nm} de la viga", "nacelle", "birch", 3, b, geo.ccw(geo.tidy(np.array(Q) - (xA, 0), 0.3)), qty=2, mirror=True, grain="free",
                          where="Debajo del ala, a los lados de la viga.", how="El borde de delante se pega al alma; la cara, a la costilla de al lado. Con epoxi.")
            p.put(geo.frame((xA, Y + t / 2, 0), (1, 0, 0), (0, 0, 1)))
            p.hole(geo.circle(xc - xA, zc, dc / 2 + 0.1))
            sides.append(p)
        P += sides
        x_b = xc - dc / 2 - 8.0 - t
        for i, x in enumerate((xm + 6.0, x_b), start=1):
            P.append(bridge(f"boom_taco_{i}", f"Taco de la viga {i}", "birch", b, y, self.half, t, x, z - D / 2 - 4.5, z + D / 2 + 4.0, [z], 10.0, sides, to, J, [geo.circle(y, z, D / 2 + 0.1)],
                            "Entre los dos costados: por él pasa la viga.", "Pega con epoxi, con la viga puesta para que queden en línea."))
        xe = max(self.x1, x_b + 60)
        boom = geo.Stick("boom", "Viga de cola", "tube", [(xm + 2.0, y, z), (xe, y, z)], d=D, d_in=self.tube[1], qty=2, both=True, group="rod", where="Debajo del ala, hacia la cola.")
        yo = y + self.half + t + 1.5
        cross = geo.Stick("boom_cross", "Tubo de través", "tube", [(xc, -yo, zc), (xc, yo, zc)], d=dc, d_in=self.cross[1], qty=1, group="rod", where="Cruza el cuerpo y une las dos vigas, detrás del ala.")
        for q, f in ((boom, None), (cross, None)):
            stk.append(q)
        for i in (1, 2):
            p = next(q for q in P if q.id == f"boom_taco_{i}")
            J.append(geo.joint(p, p.feat("boom", "hole", p.holes[0], D), boom, None, "rod", "epoxi"))
        for p in sides:
            J.append(geo.joint(p, p.feat("cross", "hole", p.holes[0], dc), cross, None, "rod", "epoxi"))
        for p in P:
            p.stage, p.peso = "vigas", "Ala"
        for q in stk:
            q.stage, q.peso = "vigas_tubos", "Cola"
        pasos = [{"key": "vigas", "ala": True, "title": "Los soportes de las vigas", "wait": "Epoxi: 30 minutos.", "after": "ail2", "dir": (0, 0, -1), "far": (0, 0, -80),
                  "text": ["Encaja los dos tacos entre los dos costados y pasa la viga por ellos, para que queden en línea.", "Mete los costados por debajo del ala, por detrás del alma, uno pegado a cada costilla. Pega con epoxi."]},
                 {"key": "vigas_tubos", "title": "Las vigas y el tubo de través", "wait": "Epoxi: un día entero.", "after": "mount", "dir": (1, 0, 0), "far": (160, 0, 0),
                  "text": ["Con el ala atornillada, pasa el tubo de través por el cuerpo y por los costados de las dos vigas: así todo queda a escuadra.", "Mete las vigas y mide de cada punta del ala al final de su viga: las dos medidas, iguales.",
                           "Pega las vigas a sus tacos con epoxi. El tubo de través, sólo a los costados: así el ala se puede quitar con las vigas."]}]
        figs = [{"title": "Soporte de la viga, visto de lado", "note": "El morro va a la izquierda. Son iguales en las dos alas, en espejo.", "ids": ["^boom_"], "view": "lado", "solo": True}]
        return P, stk, J, {"pasos": pasos, "figs": figs, "vigas": {"y": y, "z": z, "d": D, "d_in": self.tube[1], "x0": xm + 2.0, "x1": xe, "sides": 2}}
