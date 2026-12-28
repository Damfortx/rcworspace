"""BALSA: aviones que salen del agua (docs/avion/specs/balsa_todos.md §1.2). Encargo B.

    flotadores_*   dos flotadores: cajas de balsa de costados planos con cuadernas de contrachapado, fondo con escalón y una quilla de pino; se cuelgan de dos alambres de acero
    casco_*        el cuerpo hace de barco: a la caja (balsa_caja) se le pone por debajo un fondo en V con quilla de contrachapado y escalón, y dos flotadores pequeños en las puntas
Cuentas de flotar con el volumen de verdad de lo que se corta. Madera sola no aguanta el agua: fibra de 25 g y epoxi por fuera. Sólo biblioteca estándar y numpy.
"""
import math

import numpy as np

from mech3d import balsa_calc as bc, balsa_geo as geo, foam_v3 as v3
from mech3d.balsa_body import Across
from mech3d.balsa_gondola import bridge, put_buy

FLOAT = 1.8                                                     # lo que tienen que sostener los flotadores, hundidos del todo, en veces el peso
STEP = 0.54                                                     # dónde va el escalón, desde la proa
FIBER = 0.040                                                   # g/cm²: fibra de 25 g con su epoxi, dos caras de tela no: una capa


# ------------------------------------------------------------------------------------------------------------ una caja que flota
class Flotador:
    """Un flotador (el derecho): costados planos, cubierta plana, fondo con escalón. Medidas en el avión; L largo, w ancho, h alto, zd cubierta."""

    def __init__(self, pre, b, x0, y, zd, L, w, h, thin=False, name="del flotador"):
        self.pre, self.b, self.x0, self.y, self.zd, self.L, self.w, self.h, self.name = pre, b, x0, y, zd, L, w, h, name
        self.size = 2 if thin else 3
        self.t, self.tp = geo.t_real(b, "balsa", self.size), geo.t_real(b, "ply", 3)
        self.half = w / 2 - self.t                              # por dentro
        L, h = self.L, self.h
        self.xs = STEP * L
        st = max(0.09 * h, 4.0)                                 # alto del escalón
        u = np.linspace(0, 1, 13)
        self.fore = np.c_[self.xs * u, zd - h * (0.36 + 0.64 * np.minimum(1, np.sin(np.minimum(u / 0.62, 1) * np.pi / 2)))]       # la proa sube
        self.aft = np.array([(self.xs, zd - h + st), (0.5 * (self.xs + L), zd - h + st + 0.13 * h), (L, zd - 0.42 * h)])
        n = max(2, math.ceil((self.xs - 6) / 84.0))
        m = max(2, math.ceil((L - self.xs - 6) / 84.0))
        self.fx = [3.0 + (self.xs - self.tp - 3.0) * k / n for k in range(n + 1)] + [self.xs + (L - 3.0 - self.tp - self.xs) * k / m for k in range(1, m + 1)]
        self.i_step = n

    def bot(self, x, aft=None):
        x = np.asarray(x, float)
        a = x > self.xs - 0.01 if aft is None else np.full(np.shape(x), aft)
        return np.where(a, np.interp(x, *self.aft.T), np.interp(x, *self.fore.T))

    def volume(self):
        """Lo que desplaza hundido, en gramos de agua."""
        g = np.linspace(0, self.L, 200)
        return float(np.trapezoid(self.zd - self.bot(g), g)) * self.w / 1000

    def build(self, stage, mount=None):
        """(piezas, listones, uniones). mount = [(x0, x1)] tramos de cubierta de abedul, para sujetar algo."""
        b, y, X0, t, pre = self.b, self.y, self.x0, self.t, self.pre
        P, S, J, nm = [], [], [], self.name
        kw = dict(qty=2, mirror=True)
        low = [(float(x), float(z)) for x, z in self.fore] + [(float(x), float(z)) for x, z in self.aft]
        td = geo.t_real(b, "balsa", 2)
        Q = np.array(low + [(self.L, self.zd), (0.0, self.zd)])
        sides = []
        for k, n in ((-1, "de dentro"), (1, "de fuera")):
            p = geo.BPart(f"{pre}cheek_{'in' if k < 0 else 'out'}", f"Costado {n} {nm}", "nacelle", "balsa", self.size, b, geo.ccw(Q), split="butt", where="De pie, a cada lado.", how="", **kw)
            p.put(geo.frame((X0, y + k * (self.half + t / 2) + t / 2, 0), (1, 0, 0), (0, 0, 1)))
            sides.append(p)
        to = lambda x, z: (x - X0, z)
        P += sides
        # cuadernas: entre los costados, a ras de sus cantos
        for i, x in enumerate(self.fx, start=1):
            aft = i - 1 > self.i_step
            z0 = float(max(self.bot(x, aft), self.bot(x + self.tp, aft))) + 0.05
            hh = self.zd - z0
            ln = min(10.0, hh / 2 - 3) if hh > 30 else min(10.0, hh - 7)
            zs = [z0 + 0.27 * hh, self.zd - 0.27 * hh] if hh > 30 else [z0 + hh / 2]
            m, hole = 7.0, []
            if hh - 2 * m > 8 and self.half - m > 4 and i not in (1, len(self.fx)):
                hole = [geo.rect(y - self.half + m, z0 + m, y + self.half - m, self.zd - 0.05 - m)]
            p = bridge(f"{pre}frame_{i}", f"Cuaderna {i} {nm}", "ply", b, y, self.half, t, X0 + x, z0, self.zd - 0.05, zs, ln, sides, to, J, hole,
                       "La del escalón: cierra el salto del fondo." if i - 1 == self.i_step else "En la proa." if i == 1 else "En la popa." if i == len(self.fx) else "Entre los dos costados.",
                       "Deja un agujerito de aire en una de las cuadernas cerradas." if i == 1 else "")
            P.append(p)
        # cubierta y fondo: la veta va de lado a lado, en trozos que se juntan sobre las cuadernas
        mid = [x + self.tp / 2 for x in self.fx]

        def plank(key, name, X, z, w0, w1, cuts, out, mat="balsa", size=2, where=""):
            X, z = np.asarray(X, float) + X0, np.asarray(z, float)
            m = v3.Bent(X, z, "floor", out=out, v0=y)
            for i, (a, c) in enumerate(zip(cuts[:-1], cuts[1:]), start=1):
                g = np.unique(np.r_[a, [q for q in X - X0 if a + 0.05 < q < c - 0.05], c])
                s = m.u(g + X0)
                W = self.w / 2
                p = Across(f"{pre}{key}_{i}", f"{name} {nm} {i}", "nacelle", mat, size, b, geo.ccw([(W, v) for v in s] + [(-W, v) for v in s[::-1]]), split="butt" if mat == "balsa" else "no", grain="strict" if mat == "balsa" else "free",
                           where=where, how="La veta va de lado a lado.", **kw).wrap(m, w0, w1, True)
                for sg, side in ((-1, sides[0]), (1, sides[1])):
                    zz = np.interp(g + X0, X, z)
                    f = p.feat(side.id, "face", geo.rect(sg * W, s[0], sg * (W - t), s[-1]))
                    J.append(geo.joint(p, f, side, side.feat(p.id, "edge", [(float(v), float(q)) for v, q in zip(g, zz)]), "face", "epoxi"))
                P.append(p)
        cuts = [0.0] + [q for q in mid[1:-1]] + [self.L]
        tb = geo.t_real(b, "balsa", 2)
        gf = np.linspace(0, self.xs, 40)
        plank("bottom", "Fondo", gf, self.bot(gf, False), 0.0, tb, [0.0] + mid[1:self.i_step] + [self.xs], -1.0, where="Por debajo, delante del escalón.")
        plank("tail", "Fondo de detrás", [self.xs, *self.aft[1:, 0]], self.aft[:, 1], 0.0, tb, [self.xs] + mid[self.i_step + 1:-1] + [self.L], -1.0, where="Por debajo, detrás del escalón.")
        if mount:                                               # la cubierta, con sus trozos de contrachapado donde se atornilla o entra algo
            for n, (i, j) in enumerate(mount, start=1):
                a, c = cuts[i], cuts[j]
                q = geo.BPart(f"{pre}mount_{n}", f"Placa de la cubierta {n} {nm}", "nacelle", "birch", 3, b, geo.rect(-self.w / 2, -(c - 0.15), self.w / 2, -(a + 0.15)), grain="free", where="Arriba, entre dos cuadernas.", how="Con epoxi: aquí se sujeta el flotador.", **kw)
                q.put(geo.frame((X0, y, self.zd + 0.05), (0, 1, 0), (-1, 0, 0)))
                for sg, side in ((-1, sides[0]), (1, sides[1])):
                    W = self.w / 2
                    J.append(geo.joint(q, q.feat(side.id, "face", geo.rect(sg * W, -c + 0.15, sg * (W - t), -a - 0.15)), side, side.feat(q.id, "edge", [(a, self.zd), (c, self.zd)]), "face", "epoxi"))
                P.append(q)
        run, k = [], 0
        taken = sorted(mount or [])
        for i, j in [*taken, (len(cuts) - 1, None)]:
            if i > k:
                run.append((k, i))
            k = j
        for n, (i, j) in enumerate(run, start=1):
            plank(f"cover{n}", "Cubierta", [0.0, self.L], [self.zd, self.zd], 0.0, td, [cuts[q] + (0.15 if q == i and i else 0) - (0.15 if q == j and j < len(cuts) - 1 else 0) for q in range(i, j + 1)], 1.0, where="Encima.")
        # quilla de pino, por fuera
        w5 = 5.0 if b["units"] == "mm" else 4.8
        g = np.linspace(0.20 * self.L, self.xs - 1, 14)
        zb = self.bot(g, False)
        S.append(geo.Stick(f"{pre}keel", f"Quilla {nm}", "pine", np.c_[g + X0, np.full(len(g), y), zb - (tb + w5 / 2) * np.hypot(1, np.gradient(zb, g)) - 0.2], sec=[w5, w5], qty=2, both=True, wide=(0, 1.0, 0), where="Por debajo, en el centro, hasta el escalón. Humedécela para curvarla."))
        for q in [*P, *S]:
            q.stage, q.peso = stage, "Cuerpo"
        self.parts, self.cuts = {p.id: p for p in P}, cuts
        return P, S, J

    def area(self):
        g = np.linspace(0, self.L, 60)
        return 2 * float(np.trapezoid(self.zd - self.bot(g), g)) + 2 * self.w * self.L


def fiber(ctx, g):
    put_buy(ctx, 1, f"Tela de fibra de vidrio de 25 g/m² y epoxi para sellar por fuera: unos {geo.num(math.ceil(g / 1e4))} dm²")


# ------------------------------------------------------------------------------------------------------------ dos flotadores
def _layout(kit):
    from mech3d import aircraft_body as body
    return body.gear_layout(v3._NoLoop(kit.d), kit.F, kit.SS)


def _floats(kit, b):
    f = _layout(kit)["float"]
    return Flotador("flo_", b, f["x"], f["y"], f["zm"] + 0.46 * f["h"], f["L"], f["w"], f["h"]), f


def flotadores_check(kit, comp, b, acro):
    """Flotar: los dos, hundidos, 1,8 veces el peso. Amerizar: 3 g repartidos entre las cuatro patas de alambre, a flexión."""
    d, M = kit.d, kit.d["mass"]["target_g"] / 1000
    k, f = _floats(kit, b)
    D = max(d["gear"]["wire_d"], 3.0)
    x = f["x"] + 0.30 * f["L"]
    arm = f["y"] - 0.45 * float(kit.F.ab(min(max(x, 30), kit.F.Ln - 30))[0])
    F = 1.5 * 3 * M * bc.G / 4
    while bc.round_bend(F * arm / 2, D, mat="steel") > 1 and D < 5:
        D += 1.0
    use = {"flotar": FLOAT * M * 1000 / (2 * k.volume()), "alambres de los flotadores": bc.round_bend(F * arm / 2, D, mat="steel")}
    return {"use": use, "wire": D, "bad": next((("agua", round(v, 2)) for v in use.values() if v > 1), None)}


def flotadores_build(d, b, SS, F, bi, ctx):
    kit, D = ctx["kit"], ctx["comp"].z["wire"]
    k, f = _floats(kit, b)
    X = bi["belly"]                                             # donde el cuerpo lleva sus dos placas
    # en la cubierta, un trozo de abedul debajo de cada pata
    cuts = [0.0] + [q + k.tp / 2 for q in k.fx[1:-1]] + [k.L]
    ends = []
    for x, sg in zip(X, (1, -1)):                               # las patas doblan hacia el centro del flotador
        u = min(max(x - k.x0, 25.0), k.L - 25.0)
        i = max(i for i in range(len(cuts) - 1) if cuts[i] <= u)
        ends.append((i, i + 1))
    if ends[0] == ends[1]:
        ends[1] = (ends[0][1], ends[0][1] + 1)
    P, S, J = k.build("flotadores", ends)
    zt = k.zd + 0.05 + geo.t_real(b, "birch", 3) + D / 2 + 0.1
    legs = []
    for n, (x, (i, j)) in enumerate(zip(X, ends), start=1):
        zb = min(float(bi["zbot"](q)) for q in (x - 20, x, x + 20)) - 2.0 - D / 2
        yi = max(0.6 * float(bi["half"](x)), 12.0)
        a, c = cuts[i] + k.x0, cuts[j] + k.x0
        xe = min(max(x, a + 6), c - 6)
        far = c - 6 if c - xe > xe - a else a + 6
        L = [(far, f["y"], zt), (xe, f["y"], zt), (x, yi, zb), (x, -yi, zb), (xe, -f["y"], zt), (far, -f["y"], zt)]
        s = geo.Stick(f"float_leg_{n}", f"Alambre {'de delante' if n == 1 else 'de detrás'} de los flotadores", "steel", L, d=D, qty=1, group="rod", where="Pasa por debajo del cuerpo, de un flotador al otro, doblado en las dos puntas.")
        legs.append((s, x, yi, zb, xe))
        S.append(s)
    (_, x1, y1, z1, _), (_, _, _, _, x2) = legs
    S.append(geo.Stick("float_brace", "Tirante de los flotadores", "steel", [(x1, y1, z1 - D), (x2, f["y"], zt + D)], d=2.0, qty=2, both=True, group="rod", where="En diagonal, de la pata de delante al pie de la de detrás: evita que los flotadores se vayan hacia atrás."))
    for q in S:
        if q.mat == "steel":
            q.stage, q.peso = "flotadores_patas", "Cuerpo"
    A = 2 * k.area()
    fiber(ctx, A)
    put_buy(ctx, 8, "8 abrazaderas para los alambres, con tornillos M3")
    g = A / 100 * FIBER / 10
    xm = k.x0 + k.L / 2
    pasos = [{"key": "flotadores", "title": "Los flotadores", "wait": "Epoxi: un día entero.", "after": "roof", "dir": (0, 0, -1), "far": (0, 0, -120),
              "text": ["Mete las cuadernas entre los dos costados, sin pegar, y míralo desde arriba: tiene que quedar recto.", "Pega todo con epoxi: la cola blanca no aguanta el agua.", "Pon el fondo y la cubierta. La cuaderna del escalón cierra el salto.",
                       "Pega la quilla, lija y sella por fuera con fibra y epoxi. Prueba en la bañera que no entra agua."]},
             {"key": "flotadores_patas", "title": "Cuelga los flotadores", "wait": "", "after": "film", "dir": (0, 0, -1), "far": (0, 0, -160),
              "text": ["Dobla los alambres con el dibujo delante: los dos tienen que quedar iguales.", "Sujétalos al cuerpo y a los flotadores con abrazaderas.", "Los flotadores van paralelos entre sí y al cuerpo. El escalón queda justo detrás del centro de gravedad."]}]
    figs = [{"title": "Flotador, visto de lado", "note": "El morro va a la izquierda. Son dos, en espejo.", "ids": ["^flo_cheek_out", "^flo_frame", "^flo_mount"], "view": "lado", "solo": True},
            {"title": "Alambres de los flotadores, de frente", "note": "Para doblarlos.", "ids": ["^float_"], "view": "frente"}]
    return P, S, J, {"pasos": pasos, "figs": figs, "herrajes": [{"g": g, "x": xm}, {"g": 12.0, "x": (X[0] + X[1]) / 2}]}


# ------------------------------------------------------------------------------------------------------------ el casco
def unroll(A, B):
    """Desarrolla en plano la superficie reglada entre las quebradas A y B (n, 3): dos filas de puntos (n, 2). Triángulo a triángulo: las medidas son las de verdad."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    d = lambda p, q: float(np.linalg.norm(p - q))

    def third(p, q, dp, dq, side):                              # el punto a dp de p y dq de q, al lado `side` de la recta p → q
        v = q - p
        L = float(np.hypot(*v))
        x = (dp * dp - dq * dq + L * L) / (2 * L)
        y = math.sqrt(max(dp * dp - x * x, 0.0))
        e = v / L
        return p + e * x + np.array([-e[1], e[0]]) * y * side
    a, b = [np.array([0.0, 0.0])], [np.array([d(A[0], B[0]), 0.0])]
    for i in range(1, len(A)):
        a.append(third(a[-1], b[-1], d(A[i - 1], A[i]), d(B[i - 1], A[i]), 1))
        b.append(third(b[-1], a[-1], d(B[i - 1], B[i]), d(A[i], B[i]), -1))
    return np.array(a), np.array(b)


def _step(F):
    """(X del escalón del casco, su alto)."""
    S = F.sections()
    for p, q in zip(S[:-1], S[1:]):
        if abs(q["x"] - p["x"]) < 1e-6:
            x = p["x"] * F.Ln
            return x, float(F.bot(x + 1.0) - F.bot(x - 1.0))
    return 0.5 * F.Ln, 0.1 * F.H


class Piso:
    """El cuerpo del diseño con el piso de la caja: delante del escalón, tantos milímetros más alto como mide la V que se le pone por debajo."""

    def __init__(self, F, xs, hv, st):
        self.F, self.xs, self.hv, self.st = F, xs, hv, st
        self.Ln, self.nose = F.Ln, F.nose

    def lift(self, x):
        k = min(max(x / (0.22 * self.Ln), 0.0), 1.0)
        return max(self.hv * k * (2 - k), 3.2) if x <= self.xs else max(self.hv - self.st, 0.0) * max(1 - (x - self.xs) / 120.0, 0.0)

    def low(self, x):
        """El fondo del diseño, sin el escalón de golpe."""
        F = self.F
        return float(F.bot(min(x, self.xs - 1.0))) if x <= self.xs else float(F.bot(max(x, self.xs + 1.0)))

    def ab(self, x):
        t, b = float(self.F.top(x)), self.low(x) + self.lift(x)
        return float(self.F.ab(x)[0]), (t - b) / 2

    def zc(self, x):
        t, b = float(self.F.top(x)), self.low(x) + self.lift(x)
        return (t + b) / 2


def _barco():
    from mech3d.balsa_caja import Caja

    class Barco(Caja):
        def shape(self, F):
            q = F.__dict__.get("_piso")                         # (el casco se hace varias veces hasta colocar la batería: el dibujo se mide una)
            if q is None:
                xs, st = _step(F)
                q = F.__dict__["_piso"] = Piso(F, xs, max(st, 10.0), st)
            self.xs, self.hv = q.xs, q.hv
            return q

        def more_frames(self):
            return [self.xs - self.tp]

        def vee(self):
            """El fondo en V, por debajo de la caja, hasta el escalón: quilla, cuñas debajo de las cuadernas y dos filas de tablas."""
            H, b, P, J = self.H, self.b, [], []
            F = self.P.F
            tk, tn = geo.t_real(b, "ply", 3), geo.t_real(b, "balsa", 3)
            x0 = self.X0 + 1.0
            step = min((f["x"] for f in self.formers), key=lambda q: abs(q + self.tp - self.xs)) + self.tp      # el escalón cae justo en su cuaderna
            st = sorted({x0} | {f["x"] + self.tp / 2 for f in self.formers if x0 + 25 < f["x"] < step - self.tp - 25} | {step - tk / 2})
            full = [st[0]]
            for a, c in zip(st[:-1], st[1:]):                   # ni un tramo de más de 88
                n = math.ceil((c - a) / 88.0 - 1e-6)
                full += [a + (c - a) * k / n for k in range(1, n + 1)]
            st = full
            y0 = tk / 2 + 0.05
            ap = lambda x: float(H.bot(x)) - F.lift(min(x, self.xs))          # el vértice de la V, por dentro de las tablas
            slope = lambda x: F.lift(min(x, self.xs)) / float(H.half(x))
            g = H.grid(x0, step, np.linspace(x0, step, 40))
            low = np.array([ap(x) - tn * math.hypot(1, slope(x)) - 0.4 for x in g])
            from mech3d.balsa_sheets import usable
            room, cuts = max(usable(b, "ply")) - 2, [x0]
            while step - cuts[-1] > room:                       # la quilla, a trozos si no cabe: se juntan en una cuña
                cuts.append(max([x for x in st if cuts[-1] + 30 < x < cuts[-1] + room], default=cuts[-1] + room))
            cuts.append(step)
            keels = []
            for i, (a, c) in enumerate(zip(cuts[:-1], cuts[1:]), start=1):
                q = np.unique(np.r_[a, g[(g > a + 0.5) & (g < c - 0.5)], c])
                Q = np.vstack([np.c_[q, np.interp(q, g, low)], np.c_[q, H.bot(q) - 0.05][::-1]])
                p = geo.BPart(f"hull_keel_{i}" if len(cuts) > 2 else "hull_keel", "Quilla" + (f" {i}" if len(cuts) > 2 else ""), "nacelle", "ply", 3, b, geo.ccw(geo.tidy(Q - (a, 0), 0.3)), grain="free", where="Debajo del cuerpo, en el centro, de la proa al escalón.",
                              how="Pégala de canto al piso, bien recta.")
                p.put(geo.frame((a, tk / 2, 0), (1, 0, 0), (0, 0, 1)), both=False)
                keels.append((p, a, c))
                P.append(p)
            for i, x in enumerate(st[1:], start=1):             # cuñas
                last = i == len(st) - 1
                X = x - tk / 2
                xx = np.array([X, X + tk])
                zf = float(H.bot(xx).min()) - 0.06
                a, h = float(H.half(xx).min()), min(zf - ap(v) for v in xx)
                m = h / a
                ye = a - 1.2 / m
                w = geo.BPart(f"hull_wedge_{i}", "Cuña del escalón" if last else f"Cuña del fondo {i}", "nacelle", "ply" if last else "balsa", 3, b, geo.ccw([(y0, zf), (ye, zf), (ye, zf - 1.2 + 0.15), (y0, zf - h + m * y0 + 0.15)]), qty=2, mirror=True,
                              grain="free" if last else "strict", where="Debajo del piso, a los lados de la quilla." + (" Cierra el escalón." if last else ""), how="Las tablas del fondo apoyan en su canto inclinado.")
                w.put(geo.frame((X, 0, 0), (0, 1, 0), (0, 0, 1)))
                k = next(q for q, u, v in keels if u - 1 <= x <= v + 1)
                xk = x - next(u for q, u, v in keels if q is k)
                J.append(geo.joint(w, w.feat("keel", "edge", [(y0, zf - 0.1), (y0, zf - h + m * y0 + 0.3)]), k, k.feat(w.id, "face", [(xk, zf - 0.1), (xk, zf - h + m * y0 + 0.3)]), "edge", "epoxi"))
                P.append(w)
            for i, (a, c) in enumerate(zip(st[:-1], st[1:]), start=1):     # tablas: la veta, de la quilla al costado
                a, c = a if i == 1 else a + 0.15, step if i == len(st) - 1 else c - 0.15
                q = np.linspace(a, c, 7)
                inn = np.array([(x, y0, ap(x) + slope(x) * y0) for x in q])
                out = np.array([(x, float(H.half(x)) - 0.1, float(H.bot(x)) - 0.1 * slope(x) - 0.02) for x in q])
                f, e = unroll(inn, out)
                R2 = np.vstack([f, e[::-1]])                    # x = de la quilla al costado; y = a lo largo
                p = geo.BPart(f"hull_plank_{i}", f"Tabla del fondo {i}", "nacelle", "balsa", 3, b, geo.ccw(geo.tidy(R2 - R2.min(0), 0.2)), qty=2, mirror=True, split="butt", where=f"En el fondo, de la quilla al costado, la {i}.ª desde la proa.",
                              how="Con epoxi. La veta va de la quilla al costado. Lija el canto de fuera a ras del lateral.")
                T = np.linspace(0, 1, 5)
                B_ = np.array([[u + (v - u) * k for k in T] for u, v in zip(inn, out)])
                n = np.cross(np.gradient(B_, axis=0), np.gradient(B_, axis=1))
                n *= np.sign(-n[..., 2:3]) / np.linalg.norm(n, axis=2, keepdims=True)
                A_ = B_ + n * tn
                A_[:, 0, 1] = np.maximum(A_[:, 0, 1], y0)       # contra la quilla
                p.extra.append(geo.Shell(A_, B_))
                lo = R2.min(0)
                for w, x, k in ((next((w for w in P if w.id == f"hull_wedge_{i - 1}"), None), a, 0), (next(w for w in P if w.id == f"hull_wedge_{i}"), c, -1)):
                    if w is None:
                        continue
                    o = w.out
                    s = sorted(map(tuple, o), key=lambda v: v[1])[:2]
                    J.append(geo.joint(w, w.feat(p.id, "edge", sorted(s)), p, p.feat(w.id, "face", [f[k] - lo, e[k] - lo]), "edge", "epoxi"))
                P.append(p)
            for p in P:
                p.stage, p.peso = "casco", "Cuerpo"
            self.step_x = step
            return P, J
    return Barco


def _wet(F, M):
    """Altura del agua (Z) con el avión parado, con la forma del casco, y lo que queda hasta el techo de delante del ala."""
    g = np.linspace(1, F.Ln - 1, 160)
    a, bot = np.array([F.ab(x)[0] for x in g]), np.array([F.bot(x) for x in g])
    lo, hi = float(bot.min()), float(bot.min()) + 200
    for _ in range(40):
        z = (lo + hi) / 2
        V = float(np.trapezoid(1.7 * a * np.maximum(z - bot, 0), g))      # (0,85 del rectángulo: el fondo es una V)
        lo, hi = (z, hi) if V < M * 1e6 else (lo, z)
    return z


def casco_check(kit, comp, b, acro):
    """Lo de la caja y que flote alto: el agua, al menos 25 mm por debajo de la tapa de la batería."""
    from mech3d import balsa_caja
    o = balsa_caja.check(kit, comp, b, acro)
    F, M = kit.F, kit.d["mass"]["target_g"] / 1000
    z = _wet(F, M)
    top = min(float(F.top(x)) for x in np.linspace(0.15 * F.Ln, 0.4 * F.Ln, 12))
    o["use"]["agua hasta la tapa"] = 25.0 / max(top - z, 1.0)
    if kit.wings[0].t["seat"] != "alta":                        # la V de la quilla ocupa la panza
        o["bad"] = ("casco_bajo", 0)
    o["bad"] = o["bad"] or next((("agua", round(v, 2)) for k, v in o["use"].items() if v > 1 and "agua" in k), None)
    o["water"] = z
    return o


def casco_build(d, b, SS, F, wi, ctx):
    from mech3d.balsa_caja import wanted
    if not hasattr(ctx["kit"], "bat_x"):
        wanted(ctx["kit"], b, ctx)
    B = _barco()(d, b, SS, F, ctx)
    P, S, J, info = B.make()
    p, j = B.vee()
    A = info["deck_area"] * 0.7
    fiber(ctx, A)
    ctx["warn"]("info", "Séllalo por dentro y por fuera: la madera mojada pesa y se despega. Usa epoxi en todo el casco, no cola blanca.")
    pasos = [{"key": "casco", "title": "El fondo del casco", "wait": "Epoxi: un día entero.", "after": "roof", "dir": (0, 0, -1), "far": (0, 0, -110),
              "text": ["Dale la vuelta al cuerpo y pega la quilla en el centro del piso.", "Pega las cuñas a los dos lados, debajo de las cuadernas. La última cierra el escalón.", "Cubre con las tablas, de la proa hacia atrás.",
                       "Lija los cantos y sella todo por fuera con fibra y epoxi. Prueba en la bañera que no entra agua."]}]
    figs = [{"title": "Quilla y fondo del casco, vistos de lado", "note": "El morro va a la izquierda.", "ids": ["^hull_"], "ghost": ["^side$"], "view": "lado", "solo": True}]
    return P + p, S, J + j, dict(info, pasos=pasos, figs=figs, herrajes=[{"g": A / 100 * FIBER / 10, "x": 0.4 * F.Ln}], step=B.step_x, water=ctx["comp"].z.get("water"))


def casco_stations(kit, comp, b):
    return {}


# ------------------------------------------------------------------------------------------------------------ flotadores de punta
def _tip(kit, b):
    """El flotador de la punta derecha y dónde cuelga: las medidas del diseño o, si lleva aletas en el casco, las de un hidro normal."""
    d, F, S = kit.d, kit.F, kit.SS["wing"]
    g = _layout(kit) or {}
    q = g.get("tip")
    if not q:
        ln = 0.17 * d["wing"]["span"]
        w = S.wpoint(0.74, 0.35, -1)
        q = {"L": ln, "w": 0.24 * ln, "h": 0.26 * ln, "y": float(w[1]), "x": float(w[0]) - 0.45 * ln, "zm": min(F.bot(x) for x in np.linspace(0, F.Ln, 60)) + 0.28 * F.H + 0.52 * 0.26 * ln, "zw": float(w[2])}
    h = max(q["h"], 34.0)
    return Flotador("wfl_", b, q["x"], q["y"], min(q["zm"] + 0.5 * h, q["zw"] - 16.0), q["L"], max(q["w"], 34.0), h, True, "de la punta"), q


def puntas_stations(kit, comp, b):
    k, q = _tip(kit, b)
    return {"wing": [k.y + geo.t_real(b, "birch", 3) / 2]}


def puntas_check(kit, comp, b, acro):
    """Un flotador de punta hundido del todo, de lado: lo aguanta su pata, una tabla de abedul pegada debajo de una costilla."""
    k, q = _tip(kit, b)
    F = 1.5 * k.volume() / 1000 * bc.G
    h, ln, t = q["zw"] - k.zd + 10, 0.30 * k.L, geo.t_real(b, "birch", 3)
    use = {"pata del flotador de punta": bc.rect_bend(0.5 * F * h, ln, t, "birch"), "pata pegada al ala": bc.glued(F, ln * t, "balsa"),
           "sostener el ala": 0.10 * kit.d["mass"]["target_g"] / k.volume()}
    return {"use": use, "bad": next((("agua", round(v, 2)) for v in use.values() if v > 1), None)}


def puntas_build(d, b, SS, F, bi, ctx):
    kit = ctx["kit"]
    k, q = _tip(kit, b)
    face, t = kit.wing("wing").info["face"], geo.t_real(b, "birch", 3)
    cuts = [0.0] + [v + k.tp / 2 for v in k.fx[1:-1]] + [k.L]
    want = 0.45 * k.L
    i = min(range(1, len(cuts) - 2), key=lambda j: abs((cuts[j] + cuts[j + 1]) / 2 - want))
    P, S, J = k.build("puntas", [(i, i + 1)])
    plate = k.parts["wfl_mount_1"]
    a, c = k.x0 + cuts[i] + k.tp / 2 + 5, k.x0 + cuts[i + 1] - k.tp / 2 - 5
    z0 = k.zd + 0.05                                            # cara de abajo de la placa
    g = np.linspace(a - 4, c + 10, 9)
    top = np.minimum(face(g, k.y - t / 2, False), face(g, k.y + t / 2, False)) - 0.2
    Q = [(a, z0), (c, z0), (c, z0 + t + 0.1), (c + 4, z0 + t + 0.1), *np.c_[g, top][::-1], (a - 4, z0 + t + 0.1), (a, z0 + t + 0.1)]
    p = geo.BPart("wfl_strut", "Pata del flotador de punta", "nacelle", "birch", 3, b, geo.ccw(geo.tidy(np.array(Q) - (a, 0), 0.2)), qty=2, mirror=True, grain="free", where="De pie, entre el flotador y el ala.", how="Entra en la ranura de la placa de abedul. Arriba se pega a la chapa del ala, debajo de una costilla.")
    p.put(geo.frame((a, k.y + t / 2, 0), (1, 0, 0), (0, 0, 1)))
    w = geo.slot_w(b, "birch", t)
    U = lambda x0, y0, x1, y1: geo.rect(y0, -x1, y1, -x0)
    H = U(a - k.x0 - 0.1, -w / 2, c - k.x0 + 0.1, w / 2)
    plate.hole(H)
    J.append(geo.joint(p, p.feat("tab", "tab", [(0, z0), (c - a, z0), (c - a, z0 + t), (0, z0 + t)], c - a, t), plate, plate.feat("strut", "slot", H, w, t), "tab", "epoxi"))
    P.append(p)
    for v in [*P, *S]:
        v.stage, v.peso = "puntas", "Ala"
    A = 2 * k.area()
    fiber(ctx, A)
    if not (_layout(kit) or {}).get("tip"):
        ctx["warn"]("info", "En balsa lleva dos flotadores en las puntas en vez de las aletas del casco.")
    pasos = [{"key": "puntas", "ala": True, "title": "Flotadores de las puntas", "wait": "Epoxi: 30 minutos.", "after": "ail2", "dir": (0, 0, -1), "far": (0, 0, -90),
              "text": ["Mete las cuadernas entre los dos costados y pega con epoxi.", "Antes de poner la cubierta, pega la pata en la placa de abedul y repasa la junta por debajo.", "Cierra, lija y sella con fibra y epoxi.", "Pega cada pata debajo de su costilla, a plomo y mirando al frente."]}]
    figs = [{"title": "Flotador de la punta, visto de lado", "note": "El morro va a la izquierda. Son dos, en espejo.", "ids": ["^wfl_cheek_out", "^wfl_frame", "^wfl_strut", "^wfl_mount"], "view": "lado", "solo": True}]
    return P, S, J, {"pasos": pasos, "figs": figs, "herrajes": [{"g": A / 100 * FIBER / 10, "x": k.x0 + k.L / 2}]}

