"""BALSA: cola de chapa plana (docs/avion/specs/balsa_spec.md §3.8). Encargo E2.

Estabilizador de una pieza sobre un rebaje plano de los laterales, deriva de pie encima con lengüetas que lo atraviesan, elevador en dos mitades
unidas por un listón y timón. `lines()` da las medidas que también necesita el cuerpo (dónde acaba, dónde va el rebaje).
"""
import math

import numpy as np

from mech3d import balsa_geo as geo

LIFT, MIN_CH, JOIN = 8.0, 12.0, 40.0                            # timón sobre el estabilizador · cuerda mínima del mando · listón dentro de cada mitad
TAB, UNDER = 15.0, 6.0                                          # lengüetas de la deriva: largo y lo que asoman por debajo del estabilizador
GAP, END = 1.0, 1.5                                             # huelgo de la bisagra y de los extremos del mando


def size(span):
    """Plancha de la cola: 3, 4 o 5 (la medida de la tabla en mm)."""
    return 3 if span <= 1000 else 4 if span <= 1300 else 5


def check(kit, comp, b, acro):
    """Que la chapa aguante: el grueso de su envergadura o, si no llega, el siguiente; y con 5 mm, una o dos varillas de carbono de 4 embutidas.
    En los aviones de siempre no cambia nada: sólo apunta la cuenta."""
    from mech3d import balsa_cola as bq
    d, S = kit.d, kit.SS
    fe = d["htail"]["elevator"]["hinge"] if d["htail"]["elevator"]["on"] else 1.0
    fr = d["vtail"]["rudder"]["hinge"] if d["vtail"]["rudder"]["on"] else 1.0
    h, v, C = S["htail"], S["vtail"], bq.load(kit, acro)
    q = [(C / 2 * 0.45 * h.L, h.xle(0.5) + fe * h.chord(0.5) - h.xle(0.0)), (0.6 * C * 0.45 * v.L, fr * v.cr)]
    n = size(d["wing"]["span"])
    if kit.classic:
        return {"size": n, "rods": [0, 0], "use": {}, "mira": {k: bq.sheet(M, c, geo.t_nom(b, n)) for k, (M, c) in zip(("estabilizador", "deriva"), q)}, "bad": None}
    return bq.thick(b, n, dict(zip(("estabilizador", "deriva"), q)))


def Lines(d, SS, b, size=None):
    """Lo que el cuerpo necesita saber de la cola (x_h, xh, t, h.z0, v_hinge): la de siempre o, si es de otra forma, la de balsa_cola."""
    if (d.get("tail") or {}).get("type", "conventional") == "conventional" and "htail" in SS and "vtail" in SS:
        return Chapa(d, SS, b, size)
    from mech3d import balsa_cola
    return balsa_cola.lines(d, SS, b)


class Chapa:
    """Planta de la cola en el avión, sin el cuerpo. size = plancha (3, 4 o 5) si no es la de su envergadura (`check`)."""

    def __init__(self, d, SS, b, n=None):
        self.h, self.v = SS["htail"], SS["vtail"]
        self.size = n or size(d["wing"]["span"])
        self.t = geo.t_real(b, "balsa", self.size)
        self.fe = d["htail"]["elevator"]["hinge"] if d["htail"]["elevator"]["on"] else None
        self.fr = d["vtail"]["rudder"]["hinge"] if d["vtail"]["rudder"]["on"] else None
        h = self.h
        self.xh = float(h.xle(0.5) + (self.fe or 1.0) * h.chord(0.5))        # bisagra del elevador: recta (§3.8)
        self.x_h = float(h.xle(0.0))                                        # borde de ataque del estabilizador en el centro

    # planta del estabilizador en Y, y de la deriva en Z (por debajo de su raíz sigue vertical)
    def h_le(self, y):
        return float(self.h.xle(min(abs(y) / self.h.L, 1.0)))

    def h_te(self, y):
        t = min(abs(y) / self.h.L, 1.0)
        return float(self.h.xle(t) + self.h.chord(t))

    def _v(self, z):
        return min(max((z - self.v.z0) / self.v.L, 0.0), 1.0)

    def v_le(self, z):
        return float(self.v.xle(self._v(z)))

    def v_te(self, z):
        return float(self.v.xle(self._v(z)) + self.v.chord(self._v(z)))

    def v_hinge(self, z):
        t = self._v(z)
        return float(self.v.xle(t) + (self.fr or 1.0) * self.v.chord(t))


def build(d, b, S, F, body_info, ctx):
    """Estabilizador, deriva y mandos. Devuelve (parts, sticks, joints, info) con info: hinge_x, zs, t, y_elev, rudder (línea de bisagra), tabs."""
    L, bi = Lines(d, S, b, (ctx["comp"].z or {}).get("size") if ctx.get("comp") is not None else None), body_info
    h, v, t, zs = L.h, L.v, L.t, bi["zs"]
    side = bi["_side"]
    parts, sticks, J, horns = [], [], [], {}
    xh, x0 = L.xh, bi["x_h"]
    ys = sorted({0.0, *(n[0] for n in h.nodes), h.L})
    # --- hasta dónde llega el elevador: le quedan 12 mm de cuerda, o la punta
    ye = h.L
    if L.fe:
        g = np.linspace(20, h.L, 400)
        ok = np.array([L.h_te(y) - xh - GAP >= MIN_CH for y in g])
        ye = float(g[-1] if ok.all() else g[max(int(np.argmin(ok)) - 1, 0)])
        if ye < 60:
            ctx["warn"]("warn", "El elevador queda muy corto: esta cola es muy pequeña para balsa.")
    out_tip = L.fe and h.L - ye - END >= 6                       # trocito de estabilizador por fuera del elevador
    U = lambda P: np.array([(y, -x) for y, x in P])              # local: x = Y (veta de punta a punta), y = −X, grosor hacia arriba
    R = [(y, L.h_le(y)) for y in ys]
    if out_tip:
        R += [(h.L, L.h_te(h.L))] + [(y, L.h_te(y)) for y in ys[::-1] if ye + END + 0.5 < y < h.L] + [(ye + END, L.h_te(ye + END)), (ye + END, xh)]
    else:
        R += [(h.L, xh)] if L.fe else [(y, L.h_te(y)) for y in ys[::-1]]
    ring = R + [(-y, x) for y, x in R[::-1]]
    stab = geo.BPart("htail", "Estabilizador", "htail", "balsa", L.size, b, geo.ccw(U(ring)), split="butt", where="Detrás, tumbado sobre los laterales y a escuadra con el ala.",
                     how="Mide de cada punta a la misma cuaderna del morro: las dos medidas tienen que ser iguales.")
    stab.put(geo.frame((0, 0, zs), (0, 1, 0), (-1, 0, 0)), both=False)
    parts.append(stab)
    seat = stab.feat("seat", "face", geo.rect(-bi["half"](bi["X1"]), -bi["X1"], bi["half"](bi["X1"]), -x0))
    J.append(geo.joint(stab, seat, side, side.get("tail"), "face", "blanca"))

    # --- deriva: la base sigue el escalón (techo delante, estabilizador detrás)
    zb, ztop = zs + t, bi["ztop"]
    z1 = v.z0 + v.L
    zr = zb + LIFT                                              # base del timón
    zz = [z for z in (v.z0,) if zb < z < z1]
    X_ = lambda z: L.v_hinge(z)
    front = []                                                  # borde delantero, de abajo arriba
    x_le = L.v_le(max(ztop(x0), zb))
    if x0 - x_le >= 8 and ztop(x0) > zb - t:                      # la deriva empieza sobre el techo
        g = np.linspace(x_le, x0, 25)
        xa = float(next((x for x in g if L.v_le(ztop(x) + 0.1) <= x), x0))
        front = [(x0 + 0.3, zb)] + [(float(x), float(ztop(x)) + 0.05) for x in np.linspace(x0 + 0.3, xa, 12)]
        front[1] = (x0 + 0.3, max(ztop(x0), zb) + 0.05)
        zc = front[-1][1]
    else:                                                       # no llega al techo: empieza en el estabilizador, sin tocar el escalón del cuerpo
        zc = max(float(ztop(x0)), zb) + 0.3
        xa = max(x0 + 0.3, L.v_le(zb))
        if L.v_le(zc) < xa:                                      # por encima del techo vuelve a su línea
            front = [(xa, zb), (xa, zc)]
        else:                                                   # sube recto hasta encontrar el borde del diseño
            g = np.linspace(zb, z1, 800)
            zc = float(g[int(np.argmax(np.array([L.v_le(z) for z in g]) >= xa))])
            front = [(xa, zb)]
    front += [(L.v_le(z), z) for z in sorted({zc, *zz, z1}) if z >= zc and math.hypot(L.v_le(z) - front[-1][0], z - front[-1][1]) > 0.06]
    if L.fr:
        back = [(X_(z), z) for z in sorted({zr, *zz, z1}, reverse=True) if z >= zr]
    else:
        back = [(L.v_te(z), z) for z in sorted({zr, *zz, z1}, reverse=True) if z >= zr]
    xb = back[-1][0]
    over = xb > xh + GAP - 0.2                                    # por detrás de la bisagra del elevador la base va levantada: por debajo pasa el listón
    back += [(xh - 0.2, zr), (xh - 0.2, zb)] if over else [(xb, zb)]
    x_end = min(xb, xh - 0.2)
    # lengüetas: atraviesan el estabilizador entre los listones y asoman por debajo para pegar los triángulos
    lo, hi = max(xa, x0) + 3, min(x_end, bi["x_last"] - 1) - 2
    n = 2 if hi - lo >= 2 * TAB + 8 else 1
    ln = min(TAB, max(hi - lo, 6.0))
    tabs = [lo + ln / 2 + (hi - lo - ln) * k for k in ([0.0, 1.0] if n == 2 else [0.5])]
    if ctx.get("kit") is not None and not ctx["kit"].classic:    # sin que una lengüeta caiga encima de una cuaderna
        F_ = [(f["x"] - 0.5 - ln / 2, f["x"] + f["t"] + 0.5 + ln / 2) for f in bi["formers"]]
        free = [x for x in np.arange(lo + ln / 2, hi - ln / 2 + 0.01, 0.5) if all(x <= a or x >= e for a, e in F_)]
        tabs = sorted({float(min(free, key=lambda x: abs(x - c))) for c in tabs}) if free else tabs
    room = min(bi["inner"](x) - bi["lon"](x) for x in (lo, hi))
    deep = t + (UNDER if room >= t / 2 + 0.6 and not bi.get("turbina") else 0.0)      # (con turbina, el conducto pasa justo por debajo)
    base = []
    for c in sorted(tabs, reverse=True):
        base += [(c + ln / 2, zb), (c + ln / 2, zb - deep), (c - ln / 2, zb - deep), (c - ln / 2, zb)]
    V = lambda P: np.array([(z - zb, -x) for x, z in P])         # local: x = Z (veta hacia arriba), y = −X
    fin = geo.BPart("vtail", "Deriva", "vtail", "balsa", L.size, b, geo.ccw(V(front + back + base)), split="butt", where="De pie sobre el estabilizador, a 90°.",
                    how="Mete las lengüetas en el estabilizador y pega un triángulo de balsa a cada lado, por debajo.")
    fin.put(geo.frame((0, t / 2, zb), (0, 0, 1), (-1, 0, 0)), both=False)
    parts.append(fin)
    w = geo.slot_w(b, "balsa", t)
    q = [x0 + 2, *(c + k * (ln / 2 + 2) for c in tabs for k in (-1, 1)), xh - 2]       # línea del centro, entre las ranuras: ahí va la deriva
    for a, c in zip(q[0::2], q[1::2]):
        if c - a > 4:
            stab.mark(U([(0, a), (0, c)]))
    for i, c in enumerate(tabs, start=1):
        H = geo.rect(-w / 2, -c - ln / 2 - 0.1, w / 2, -c + ln / 2 + 0.1)
        stab.hole(H)
        J.append(geo.joint(fin, fin.feat(f"tab_{i}", "tab", V([(c - ln / 2, zb), (c + ln / 2, zb), (c + ln / 2, zb - deep), (c - ln / 2, zb - deep)]), ln, deep),
                           stab, stab.feat(f"fin_{i}", "slot", H, w, t), "tab", "blanca"))

    rods = (ctx["comp"].z or {}).get("rods") or [0, 0] if ctx.get("comp") is not None else [0, 0]
    if any(rods):                                               # con 5 mm no basta: varillas de carbono embutidas
        from mech3d import balsa_cola as bq
        bq.embed(b, stab, rods[0], (0.0, -x0 - 6, -xh + 6), 0.55 * h.L, [H for H in stab.holes], sticks, J)
        bq.embed(b, fin, rods[1], (0.0, -max(xa, x0) - 8, -x_end + 6), 0.55 * v.L, [], sticks, J, half=True)

    # --- elevador: dos mitades con el borde de dentro a 30°, y el listón que las une encajado en su borde de delante
    if L.fe:
        lt = 5.0 if b["units"] == "mm" else 4.8
        x1, m = xh + GAP, lt + 0.1
        tan = math.tan(math.radians(30))
        y0 = max(4.0, math.tan(math.radians(25)) * (x1 - X_(zr)) + t / 2 + 1.5) if L.fr else 4.0       # que el timón, girado, no lo toque
        yi = lambda x: y0 + (x - x1) * tan
        yj = min(y0 + JOIN, 0.6 * ye)
        k = next(y for y in np.linspace(y0, ye, 600) if x1 + (y - y0) / tan >= L.h_te(y))        # donde el corte a 30° llega al borde de salida
        P = [(yi(x1 + m), x1 + m), (yj, x1 + m), (yj, x1), (ye, x1)] + [(ye, L.h_te(ye))] + [(y, L.h_te(y)) for y in ys[::-1] if k + 0.5 < y < ye - 0.5] + [(k, L.h_te(k))]
        el = geo.BPart("elevator", "Elevador", "ctrl", "balsa", L.size, b, geo.ccw(U(P)), qty=2, mirror=True, split="butt", where="Detrás del estabilizador, una mitad a cada lado.",
                       how="Pega el listón en los rebajes de las dos mitades, bien rectas, y ponlo con cinta de tela para que se mueva.")
        el.put(geo.frame((0, 0, zs), (0, 1, 0), (-1, 0, 0)))
        parts.append(el)
        J.append(geo.joint(el, el.feat("hinge", "edge", U([(yj, x1), (ye, x1)])), stab, stab.feat("hinge", "edge", U([(yj, xh), (ye, xh)])), "edge", "bisagra"))
        st = geo.Stick("elevator_joiner", "Listón que une el elevador", "pine", [(x1 + lt / 2, -yj, zs + t / 2), (x1 + lt / 2, yj, zs + t / 2)], sec=[lt, lt], qty=1, group="spar",
                       where="En el borde de delante de las dos mitades del elevador.")
        sticks.append(st)
        J.append(geo.joint(el, el.feat("joiner", "notch", U([(yi(x1), x1), (yj, x1), (yj, x1 + m), (yi(x1 + m), x1 + m)]), m, m), st, None, "notch", "epoxi"))
        yq = min(max(bi["half"](bi["X1"]) + 12, yi(x1 + 34)), yj + 0.2 * (ye - yj))
        horns["elevator"] = [x1 + 9.0, yq, zs - 12.0]
        el.mark(U([(yq, x1 + m + 3), (yq, min(x1 + m + 23, L.h_te(yq) - 4))]))        # sitio del cuerno
    if L.fr:
        P = [(L.v_hinge(z) + GAP, z) for z in sorted({zr, *zz, z1}) if z >= zr] + [(L.v_te(z), z) for z in sorted({zr, *zz, z1}, reverse=True) if z >= zr]
        ru = geo.BPart("rudder", "Timón", "ctrl", "balsa", L.size, b, geo.ccw(V(P)), split="butt", where="Detrás de la deriva.", how="Va con cinta de tela, para que se mueva.")
        ru.put(geo.frame((0, t / 2, zb), (0, 0, 1), (-1, 0, 0)), both=False)
        parts.append(ru)
        zq = min(zr + 12, z1 - 5)
        horns["rudder"] = [X_(zq) + GAP + 9.0, -(t / 2 + 12.0), zq]
        ru.mark(V([(X_(zq) + GAP + 3, zq), (min(X_(zq) + GAP + 23, L.v_te(zq) - 4), zq)]))
        e = [(X_(zr), zr), (X_(z1), z1)]
        J.append(geo.joint(ru, ru.feat("hinge", "edge", V([(x + GAP, z) for x, z in e])), fin, fin.feat("hinge", "edge", V(e)), "edge", "bisagra"))
    n = bool(L.fe) + bool(L.fr)
    if n:
        ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": n, "text": f"{n} cuernos y varillas de mando para la cola"})
        tape = "Cinta de tela para las bisagras"
        if not any(isinstance(q, dict) and q.get("text") == tape for q in ctx["buy"]):         # el ala ya la pide si lleva alerones
            ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 1, "text": tape})
    ctx["buy"].append({"kind": "hardware", "mat": "balsa", "t": None, "size": [1000, 10], "qty": 1, "text": "1 listón triangular de balsa de 10 mm"})
    from mech3d import balsa_mass
    ctx["buy"].append({"kind": "cover", "mat": None, "t": None, "size": None, "qty": 1,
                       "text": f"Lámina para forrar, unos {math.ceil(balsa_mass.film_area(d, S, bi, 'kit' in ctx) * 1.15 / 1e5) * 10:.0f} dm²"})
    info = {"hinge_x": xh, "zs": zs, "t": t, "y_elev": ye, "rudder": [(X_(zr), zr), (X_(z1), z1)], "tabs": tabs, "size": L.size, "cuernos": horns}
    if ctx.get("comp") is not None and not ctx["kit"].classic:   # dónde van servos y cuernos: sólo lo usa balsa_mandos cuando el avión lleva sus varillas (turbina)
        from mech3d import balsa_cola as bq
        by = {p.id: p for p in parts}
        info["mandos"] = bq.chapa_mandos(d, L, by, bi, zs, zb, zr if L.fr else zb, yi if L.fe else None, lt + 1 if L.fe else 0.0)
    return parts, sticks, J, info
