"""BALSA: cuerpo de caja (docs/avion/specs/balsa_spec.md §3.7). Encargo E2.

Dos laterales de balsa curvados sobre cuadernas de contrachapado, listones en las esquinas, techo y piso con la veta atravesada, bandejas de batería y
servos, y las placas donde se atornillan el ala y el tren. Todo lo que une dos piezas se corta en las dos con la misma cuenta (`Body.tab`).
"""
import math

import numpy as np

from mech3d import aircraft as ac, balsa_geo as geo, balsa_tail as bt, foam_v3 as v3
from mech3d.balsa_wing import ip

R = geo.RULES
LIP = 3.0                                                       # el lateral sale 3 mm por delante del cortafuegos: así sus ranuras quedan cerradas
BAY = 88.0                                                      # entre centros de cuadernas: así techo y piso, con la veta atravesada, salen de tablas de 100
WIDE = 94.0                                                     # lo más ancho que cabe en una tabla de 100 (con sus márgenes)
LEG, NOTCH = 8.0, 0.1                                           # ancho del marco de las cuadernas · holgura de la muesca del listón
TAB = R["tab_len"]
EDGE = 3.0                                                      # madera que queda entre una ranura y el borde del lateral
CLEAR = 0.05                                                    # pieza entre laterales: aire por lado
BEND = 0.5                                                      # un listón de 5 × 5 no se dobla más de medio milímetro en 30 mm (radio de 22 cm)
SEAT = 0.3                                                      # aire entre el ala y su asiento
GO = 6.0                                                        # sitio alrededor de la batería (por lado)
SERVO = {"small": (23.5, 12.8, 32.0, 17.0, 12.0), "big": (29.0, 13.5, 40.0, 21.0, 14.0)}       # hueco largo × ancho, largo con orejas, bajo y sobre la bandeja


def thin(P, tol=0.03):
    """Quita los puntos de una línea abierta que no cambian su forma más de `tol` (Douglas-Peucker). La primera columna es el avance."""
    P = np.asarray(P, float)
    keep, stack = {0, len(P) - 1}, [(0, len(P) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        f = ((P[i + 1:j, 0] - P[i, 0]) / max(P[j, 0] - P[i, 0], 1e-9))[:, None]
        e = np.abs(P[i + 1:j, 1:] - (P[i, 1:] + (P[j, 1:] - P[i, 1:]) * f)).max(1)
        k = int(np.argmax(e))
        if e[k] > tol:
            k += i + 1
            keep.add(k)
            stack += [(i, k), (k, j)]
    return sorted(keep)


class Across(geo.BPart):
    """Pieza curvada dibujada al través: la VETA (x local) va a escuadra con el cuerpo e y local es el largo desarrollado de la curva."""

    def wrap(self, m, w0, w1, both=None):
        self.curve = (m, w0, w1, self.mirror if both is None else both)
        return self

    @property
    def sols(self):
        m, w0, w1, both = self.curve
        return [v3.Sol([q[:, ::-1] for q in (self.out, *self.holes)], m, w0, w1, both)]


class Hull:
    """Medidas del cuerpo por estación X, ya con los mínimos (§3.7): half, inner (cara de dentro), top, bot y las caras de dentro de techo y piso."""

    def __init__(self, F, ts, td, X0, X1, blunt=0.0):
        g = np.unique(np.r_[np.linspace(X0, X1, max(60, int((X1 - X0) / 2.0))), [q for q in (F.nose, getattr(F, "xte", X1)) if X0 < q < X1]])
        if hasattr(F, "prof"):
            P = F.prof(g)
            a, B, zc = P[:, 0], (P[:, 2] + P[:, 3]) / 2, P[:, 1] + (P[:, 2] - P[:, 3]) / 2
        else:
            q = np.array([F.ab(x) for x in g])
            a, B, zc = q[:, 0], q[:, 1], np.array([F.zc(x) for x in g])
        a, B = np.maximum(a, ts + 1.5), np.maximum(B, 10.0)
        zt, zb = zc + B, zc - B
        if blunt:                                               # morro en punta (sin motor): una caja no se cierra así; se afina como mucho 3 mm cada 10 hasta X = blunt
            for i in range(int(np.searchsorted(g, blunt)) - 1, -1, -1):
                q = 0.3 * (g[i + 1] - g[i])
                a[i], zt[i], zb[i] = max(a[i], a[i + 1] - 0.55 * q), max(zt[i], zt[i + 1] - q), min(zb[i], zb[i + 1] + q)
        k = thin(np.c_[g, a, zt, zb])
        self.X, self.a, self.zt, self.zb = g[k], a[k], zt[k], zb[k]
        self.ts, self.td, self.X0, self.X1 = ts, td, X0, X1
        sec = lambda z: np.hypot(1.0, np.gradient(z, self.X))
        self.ti, self.bi = self.zt - td * sec(self.zt), self.zb + td * sec(self.zb)
        self.side = v3.Bent(self.X, self.a - ts, "side")          # w: 0 cara de dentro … ts cara de fuera
        self.roof = v3.Bent(self.X, self.ti, "floor")
        self.floor = v3.Bent(self.X, self.bi, "floor", out=-1.0)

    def _f(self, y):
        return lambda x: np.interp(x, self.X, y) if np.ndim(x) else float(np.interp(x, self.X, y))

    half = property(lambda s: s._f(s.a))
    inner = property(lambda s: s._f(s.a - s.ts))
    top = property(lambda s: s._f(s.zt))
    bot = property(lambda s: s._f(s.zb))
    top_in = property(lambda s: s._f(s.ti))
    bot_in = property(lambda s: s._f(s.bi))

    def grid(self, a, b, extra=()):
        """Estaciones de a a b: los extremos y los vértices del cuerpo que caen en medio."""
        return np.unique(np.r_[a, [x for x in np.r_[self.X, extra] if a + 0.05 < x < b - 0.05], b])


def bolt_x(z, S):
    """X de los tornillos del ala: el punto más atrasado (hasta el 85 % de cuerda) con 4 mm interiores. Lo usan la placa del cuerpo y la del ala."""
    P = z["panel"]
    for q in np.arange(0.85, 0.5, -0.01):
        x = S.x0 + q * S.cr
        if P.H(0.0, x) >= 4.0:
            return float(x)
    return float(S.x0 + 0.6 * S.cr)


def tongue(z, S, info=None):
    """(alto, Z del centro) de la lengüeta delantera de R0, en el avión: lo que diga el ala, o la misma cuenta de §3.3."""
    q = (info or {}).get("tongue")
    if isinstance(q, dict) and "h" in q and "z" in q:
        return float(q["h"]), float(q["z"])
    P = z["panel"]
    U, L = P.faces(0.0)[2:]
    x = P.x_le(0.0) + max(5.0, 0.035 * P.chord(0.0))
    u, l = float(ip(U, x)), float(ip(L, x))
    return max(4.0, min(10.0, u - l - 1)), S.z0 + z["dz"] + (u + l) / 2


class WingZ:
    """Altura de las caras del ala (con dz y diedro) sobre el cuerpo."""

    def __init__(self, z, S):
        self.P, self.z0 = z["panel"], S.z0 + z["dz"]

    def __call__(self, X, y, up):
        P, X = self.P, np.asarray(X, float)
        s, n = abs(y) / P.cos, 0.0
        for _ in range(2):
            f = P.faces(max(s, 0.0))[0 if up else 1]
            n = np.interp(X, f[:, 0], f[:, 1])
            s = (abs(y) + float(np.mean(n)) * P.sin) / P.cos
        return self.z0 + s * P.sin + n * P.cos


def window(y0, z0, y1, z1, c=3.0):
    c = min(c, (y1 - y0) / 3, (z1 - z0) / 3)
    return np.array([(y0 + c, z0), (y1 - c, z0), (y1, z0 + c), (y1, z1 - c), (y1 - c, z1), (y0 + c, z1), (y0, z1 - c), (y0, z0 + c)])


class Body:
    """Va creando las piezas del cuerpo. `tab()` corta a la vez la lengüeta y su ranura en el lateral (y en el refuerzo, si lo hay)."""

    under_tray = 10.0                                           # de la panza a la bandeja de la batería
    curvy = False                                               # las placas del tren siguen la panza aunque sea curva
    avoid = []                                                  # tramos (X0, X1) del lateral donde no caben lengüetas de bandeja: hay otro agujero a esa altura
    leg = LEG                                                   # ancho de las patas de las cuadernas en U y de los marcos
    xs0 = None                                                  # dónde empieza la bandeja de la batería, si no es en el cortafuegos
    hatch_lo, hatch_hi = 0.0, None                              # desde dónde y hasta dónde puede ir la tapa, si no es hasta el ala

    def __init__(self, d, b, SS, F, wi, ctx, motor=True):
        self.d, self.b, self.ctx, self.z, self.wi = d, b, ctx, ctx["size"], wi
        z, S = self.z, SS["wing"]
        self.S, self.high, span = S, z["mode"] == "alta", d["wing"]["span"]
        self.ss = 2 if span < 1000 else 3
        self.ts, self.td, self.tp = geo.t_real(b, "balsa", self.ss), geo.t_real(b, "balsa", 2), geo.t_real(b, "ply", 3)
        self.ln = 5.0 if b["units"] == "mm" else 4.8              # listón de las esquinas
        self.T = T = bt.Lines(d, SS, b)
        self.X0 = float(ctx.get("X0") or 0.0)
        rough = lambda x: float(F.zc(x)) - max(float(F.ab(x)[1]), 10.0)
        zs = T.h.z0
        for _ in range(3):                                      # el final del cuerpo y la altura de la cola dependen uno de otro
            self.X1 = min(T.xh, T.v_hinge(zs + T.t + bt.LIFT)) - 3
            zs = max(T.h.z0, rough(self.X1) + 10.0)
        self.motor = motor
        self.H = H = Hull(F, self.ts, self.td, self.X0, self.X1, 0.0 if motor else S.x0)
        self.x_h = T.x_h                                        # aquí empieza el rebaje del estabilizador
        self.xz = self.X1 - EDGE - self.tp                        # última cuaderna
        self.zs = min(zs, float(H.top(H.grid(self.x_h, self.X1)).min()))
        self.xa, self.xb = S.x0, S.x0 + S.cr                      # el ala
        self.W = (wi or {}).get("face") or WingZ(z, S)      # Z de la cara de fuera del ala en (X, Y)
        self.x2 = self.xa - 1 - self.tp                           # F2: su cara trasera, a 1 mm del ala
        self.x3 = self.xb + 1.5                                  # F3
        self.dbl = geo.t_real(b, "balsa", 3) if span > 1200 else 0.0
        self.tb = geo.t_real(b, "birch", 3)
        self.nf = 2 if d["mass"]["target_g"] > 1000 else 1        # capas del cortafuegos
        self.xf = self.X0 + LIP                                  # cara de delante del cortafuegos
        self.xk = self.xf + self.nf * self.tb                     # y la de atrás
        self.parts, self.sticks, self.J, self.D = [], [], [], []   # D = refuerzos del lateral
        # asiento: la cara del ala en el medio del grosor del lateral, que en planta es una curva
        self.wx = self.xa + S.cr * (1 - np.cos(np.linspace(0, np.pi, 81))) / 2       # apretadas en los bordes, donde el perfil gira
        g = np.r_[self.xa - 8, self.wx, self.xb + 8]
        y = H.half(g) - self.ts / 2
        Y = np.linspace(y.min(), y.max() + 1e-3, 4)
        Zs = np.array([self.W(g, q, not self.high) for q in Y])
        k = np.clip((y - Y[0]) / (Y[1] - Y[0]), 0, 2.999)
        i = k.astype(int)
        zs_ = Zs[i, np.arange(len(g))] * (1 - k + i) + Zs[i + 1, np.arange(len(g))] * (k - i) + (-SEAT if self.high else SEAT)
        self.seat_z = lambda x: np.interp(x, g, zs_)

    def dbl_at(self, x):
        return self.dbl if self.dbl and self.xk < x < self.x3 else 0.0

    # ------------------------------------------------------------------ lateral
    def make_side(self):
        H, g = self.H, self.H.grid
        u = lambda x: float(H.side.u(x))
        xl, xr = self.xa - SEAT, self.xb + SEAT
        low = [(u(x), H.bot(x)) for x in g(self.X0, self.X1)]
        lim = lambda x: H.top(x) if self.high else H.bot(x)
        xs = np.unique(np.r_[xl, self.wx, xr])
        z = self.seat_z(xs)
        z = np.minimum(z, H.top(xs)) if self.high else np.maximum(z, H.bot(xs))
        k = thin(np.c_[xs, z], 0.03)
        seat = [(xs[i], z[i]) for i in k]
        hole = [(u(xl), lim(xl))] + [(u(x), q) for x, q in seat] + [(u(xr), lim(xr))]
        if self.high:
            up = [(u(x), H.top(x)) for x in g(self.X0, xl)[:-1]] + hole + [(u(x), H.top(x)) for x in g(xr, self.x_h)[1:]]
        else:
            low = [(u(x), H.bot(x)) for x in g(self.X0, xl)[:-1]] + hole + [(u(x), H.bot(x)) for x in g(xr, self.X1)[1:]]
            up = [(u(x), H.top(x)) for x in g(self.X0, self.x_h)]
        up += [(u(self.x_h), self.zs), (u(self.X1), self.zs)]
        self.seat = seat
        p = geo.BPart("side", "Lateral", "side", "balsa", self.ss, self.b, low + up[::-1], qty=2, mirror=True, split="zig", where="A cada lado del cuerpo.",
                      how=("El hueco de arriba" if self.high else "El hueco de abajo") + " es el asiento del ala. Haz uno derecho y uno izquierdo.")
        p.bend(H.side)
        p.feat("tail", "edge", [(u(self.x_h), self.zs), (u(self.X1), self.zs)])
        self.side, self.u = p, u
        self.parts.append(p)

    # ------------------------------------------------------------------ uniones con el lateral
    def tab(self, p, ft, X, Z, length, t, phi=None, glue="blanca"):
        """Corta la ranura de la lengüeta `ft` de `p`, que atraviesa el lateral en (X, Z), y la del refuerzo si lo hay; y anota las uniones.
        phi = None: cuaderna de grosor `t`, lengüeta de pie. Si no: bandeja inclinada phi, lengüeta tumbada."""
        H, half = self.H, self.H.half
        th = math.atan((half(X + 1.5) - half(X - 1.5)) / 3.0)      # el lateral va inclinado: la ranura se abre lo justo
        todo = [(self.side, 0.0, self.ts, self.ss, "balsa")] + [(k["part"], -k.get("w", self.dbl), 0.0, 3, k.get("mat", "balsa")) for k in self.D if k["x0"] < X < k["x1"]]
        for part, w0, w1, size, mat in todo[::-1]:
            u, v, _ = H.side.inv(np.array([[X, H.inner(X) + (w0 + w1) / 2 / math.cos(th), Z]]))[0]
            if phi is None:
                w = geo.slot_w(self.b, mat, t, math.degrees(th), size)
                a, e, c, s = w / 2, (length + R["tab_play"]) / 2, 1.0, 0.0
            else:
                w = geo.slot_w(self.b, mat, t, 0.0, size)
                a, e, c, s = (length / math.cos(th) + (w1 - w0) * abs(math.tan(th)) + R["tab_play"]) / 2, w / 2, math.cos(phi), math.sin(phi)
            Q = np.array([(u + x * c - y * s, v + x * s + y * c) for x, y in ((-a, -e), (a, -e), (a, e), (-a, e))])
            Q = Q if part is self.side else Q[:, ::-1]
            part.hole(Q)
            self.J.append(geo.joint(p, ft, part, part.feat(f"{p.id}_{ft.id}", "slot", Q, w, w1 - w0), "tab", glue, math.degrees(th) if phi is None else 0.0))

    # ------------------------------------------------------------------ listones de las esquinas: dónde los hay
    def make_longerons(self):
        H, L = self.H, self.ln
        g = np.arange(self.xk, self.xz + 0.01, 1.0)
        wide, tall = H.inner(g) >= 7.0, H.top_in(g) - H.bot_in(g) >= 2 * L + 3
        self.lons = []

        def run(key, name, a, c, z, ok):
            k = np.where((g >= a - 1e-6) & (g <= c + 1e-6))[0]
            if not len(k) or not ok[k].any():
                return
            if not ok[k].all():                                 # el tramo más largo donde cabe
                q = np.split(k, np.where(np.diff(ok[k].astype(int)) != 0)[0] + 1)
                q = max((w for w in q if ok[w[0]]), key=len)
                a, c = max(a, float(g[q[0]])), min(c, float(g[q[-1]]))
            if c - a < 25:
                return
            xs = H.grid(a, c)
            tilt = np.hypot(1.0, (H.half(xs + 1.5) - H.half(xs - 1.5)) / 3) if self.curvy else 1.0       # (con el lateral muy en cuesta, medio listón mide más hacia dentro)
            y = H.inner(xs) - L / 2 * tilt
            if self.curvy and self.ctx.get("kit") is not None and not self.ctx["kit"].classic:      # donde sube o baja deprisa, la esquina del listón cae más adelante o más atrás, y ahí el lateral puede ser más estrecho
                k = (z(xs + 1.5) - z(xs - 1.5)) / 3
                off = 0.5 * L * np.abs(k) / np.hypot(1.0, k)
                y = np.minimum(y, np.minimum(H.inner(xs - off), H.inner(xs + off)) - L / 2 * tilt - 0.05 * (off > 0.6))
            P = np.c_[xs, y, z(xs)]
            self.lons.append((key.split("_")[0], a, c))
            i = np.array([(q - 15, q, q + 15) for q in np.arange(a + 15, c - 14.9, 3.0)] or [(a, (a + c) / 2, c)])       # flecha de cada tramo de 30 mm
            zz = z(i)
            sag = float(np.hypot(zz[:, 1] - (zz[:, 0] + zz[:, 2]) / 2, H.inner(i[:, 1]) - (H.inner(i[:, 0]) + H.inner(i[:, 2])) / 2).max())
            how = " Donde el cuerpo hace una curva cerrada, el listón se parte: córtalo ahí y pega los dos trozos." if sag > BEND else ""
            self.sticks.append(geo.Stick("longeron_" + key, name, "balsa", P, sec=[L, L], qty=2, both=True, group="longeron", where="Por dentro, en las esquinas del cuerpo." + how, wide=(0, 1.0, 0)))
        lean = lambda f: lambda x: L / 2 * np.hypot(1.0, (f(np.asarray(x, float) + 1.5) - f(np.asarray(x, float) - 1.5)) / 3)        # en cuesta, medio listón a plomo mide más
        top, bot, ok = lambda x: H.top_in(x) - lean(H.top_in)(x), lambda x: H.bot_in(x) + lean(H.bot_in)(x), wide & tall
        for key, name, z, end in (("top", "arriba", top, self.x_h), ("bot", "abajo", bot, self.xz)):
            a, cut = self.xk, [q for q in self.gaps(key == "top") if q[0] + self.tp < end]
            for i, (x2, x3) in enumerate([*cut, (end - self.tp, None)], start=1):
                where = "" if not cut else ", delante" if i == 1 else ", detrás" if i > len(cut) else ", en medio"
                run(key + (f"_{i}" if cut else ""), f"Listón de {name}{where}", a, min(x2 + self.tp, end), z, ok)
                a = x3
                if a is None or a >= end:
                    break
        run("seat", "Listón del asiento de la cola", self.x_h, self.xz, lambda x: np.full(np.shape(x), self.zs - L / 2),
            (H.inner(g) >= 8.5) & (self.zs - H.bot_in(g) >= 2 * L + 0.5))

    def gaps(self, up):
        """Tramos (cara de delante de la cuaderna de delante, cara de la de detrás) donde el ala ocupa el techo (up) o el piso."""
        return [(self.x2, self.x3)] if up == self.high else []

    def lon(self, key, x):
        """Ancho de la muesca del listón «top», «bot» o «seat» en la estación x (0 si no hay)."""
        return self.ln + NOTCH if any(k == key and a - 0.01 <= x <= c + 0.01 for k, a, c in self.lons) else 0.0

    def steep(self, key, x):
        """Lo que crece a plomo esa muesca porque ahí el listón va en cuesta."""
        f = {"top": self.H.top_in, "bot": self.H.bot_in}.get(key)
        return self.ln * (math.hypot(1.0, (f(x + 1.5) - f(x - 1.5)) / 3) - 1) if f and self.lon(key, x) else 0.0

    # ------------------------------------------------------------------ cuadernas
    def plan(self, gear):
        """Dónde van las cuadernas: [(x de la cara de delante, tipo)]. Las fijas primero; el resto, a partes iguales."""
        t, c = self.tp, self.S.cr
        self.xm = self.xa + 0.605 * c                            # hasta aquí llega la bandeja de la batería (60 % de la cuerda)
        fix = [self.x2, self.xm, self.x3, self.x_h - EDGE - t, self.xz]
        self.bays = []                                          # huecos de las placas del tren: (centro de una cuaderna, centro de otra)
        for x in gear:
            x, ends = max(x, self.xk + 28), []                   # con el morro más corto, la rueda de morro se corre hacia atrás
            for q in (x - 20, x + 20):
                q = max(q, self.xk + 6)
                near = min(fix, key=lambda f: abs(f + t / 2 - q))
                if abs(near + t / 2 - q) > 14:
                    near = q - t / 2
                    fix.append(near)
                ends.append(near + t / 2)
            self.bays.append(tuple(ends))
        self.hatch_at = self._hatch_zone()
        if self.hatch_at:
            for q, back in ((self.hatch_at[0] - 10, False), (self.hatch_at[1] + 10, True)):
                if self.d["mass"]["target_g"] > 2000 and any(a - 2 < q < e + 2 for a, e in self.bays):      # ahí va la placa del tren, con dos capas
                    continue
                if self.xk + 25 < q < self.x2 - 15 and min(abs(f + t / 2 - q) for f in fix) > 12:
                    fix.append(q - t / 2)
        fix = sorted(fix)
        xs, last = [], self.xf + self.tb / 2 - t / 2
        for x in fix:
            n = max(1, math.ceil((x - last) / BAY - 1e-6)) if x != self.x3 else 1       # detrás de la batería no: ahí van los servos y la placa del ala
            xs += [last + (x - last) * k / n for k in range(1, n + 1)]
            last = x
        self.fx = xs
        return xs

    def kind_at(self, x):
        t = self.tp
        if abs(x - self.x2) < 0.01:
            return "F2"
        if x < self.x2:
            return "cup"
        if x < self.x3 - 0.01:
            return "cup" if self.high else "cap"
        return "solid" if x > self.xz - 0.01 else "frame"

    def make_former(self, pid, name, x, kind, mat="ply", where="", how="Prueba primero las lengüetas, sin pegamento.", holes=()):
        H, t = self.H, geo.t_real(self.b, mat, 3)
        xm, xs = x + t / 2, np.array([x, x + t / 2, x + t])
        yi = float(H.inner(xs).min()) - CLEAR
        zlo, zhi = float(H.bot_in(xs).max()) + CLEAR, float(H.top_in(xs).min()) - CLEAR
        if x > self.x_h - 0.01:
            zhi = self.zs - CLEAR
        wingz = self.x2 + t < x < self.x3 - 0.01
        tk, bk = self.lon("top", xm), self.lon("bot", xm)
        tv, bv = tk + self.steep("top", xm), bk + self.steep("bot", xm)       # alto de la muesca: en cuesta, el listón ocupa más a plomo
        if x > self.x_h - 0.01:
            tk = tv = self.lon("seat", xm)
        if wingz and self.high:
            zhi, tk, tv = float(self.seat_z(xs).min()) - 2, 0.0, 0.0
        if wingz and not self.high:
            zlo, bk, bv = float(self.seat_z(xs).max()) + 2, 0.0, 0.0
        if kind == "cup" and tk:
            zhi, tk, tv = zhi - tv, 0.0, 0.0                              # el listón de arriba descansa en la punta de la pata
        kb = bv
        if kind == "F2" and not self.high:                       # la ventana de la lengüeta cae muy abajo: F2 llega hasta la cara de fuera del piso
            q = float(H.bot(xs).max()) + CLEAR
            zlo, kb = q, bv + zlo - q if bk else 0.0
        corner = lambda z, k, up, v: ([(yi - k, z), (yi - k, z + v), (yi, z + v)] if not up else [(yi, z - v), (yi - k, z - v), (yi - k, z)]) if k else [(yi, z)]
        # lengüetas
        a, c = zlo + max(kb, 1.0), zhi - max(tv, 1.0)
        if kind == "F2" or abs(x - self.x3) < 0.01:              # junto al escalón del asiento: la ranura, 3 mm lejos de su esquina
            q = float(self.seat_z(self.xa if kind == "F2" else self.xb))
            a, c = (a, min(c, q - 3.0)) if self.high else (max(a, q + 3.0), c)
        n = 2 if c - a >= 36 else 1
        ln = min(TAB, (c - a) / n - 3)
        cs = [(a + c) / 2] if n == 1 else [a + 0.24 * (c - a), a + 0.76 * (c - a)]
        cs = [q for q in cs if ln >= 4]
        Y = H.half(xm)
        tabs = [q for z in cs for q in ((yi, z - ln / 2), (Y, z - ln / 2), (Y, z + ln / 2), (yi, z + ln / 2))]
        low, top = corner(zlo, bk, False, kb), corner(zhi, tk, True, tv)
        if kind == "F2":                                        # con madera de sobra alrededor de la lengüeta: con ala alta, es lo que la sujeta en vuelo
            h, zt = self.tongue
            up, dn, wc = zt + h / 2 + 0.2 + 4.0, zt - h / 2 - 0.2 - 2.4, min(self.tp + 10.0, yi - max(tk, bk) - 1.0)
            self.crest = max(up - zhi, 0.0) if self.high else 0.0
            if self.high and up > zhi:
                top += [(wc + 2, zhi), (wc, up)]
            if not self.high and dn < zlo:
                low = [(wc, dn), (wc + 2, zlo)] + low
        if kind == "cup":
            s = float(self.tray_z(xs).min()) - CLEAR if x < self.xm - 0.01 else zlo + self.leg
            s = max(s, zlo + 5.0)
            q = 0.0 if x < self.xm - 0.01 else 3.0                # donde apoya la bandeja, esquina viva
            top = [(yi, zhi), (yi - self.leg, zhi), (yi - self.leg, s + q)] + [(yi - self.leg - 3, s)] * (q > 0)
        if kind == "cap":
            s = zhi - self.leg
            low = [(yi - self.leg - 3, s), (yi - self.leg, s - 3), (yi - self.leg, zlo), (yi, zlo)]
        P = low + tabs + top
        p = geo.BPart(pid, name, "former", mat, 3, self.b, P + [(-y, z) for y, z in P[::-1]], grain="free", where=where, how=how)
        for q in holes:
            p.hole(q)
        if kind == "F2":
            h, zt = self.tongue
            w = 2 * self.tp + 0.3
            T = geo.rect(-w / 2, zt - h / 2 - 0.2, w / 2, zt + h / 2 + 0.2)
            p.hole(T)
            f = p.feat("tongue", "slot", T, w, t)
            q = (self.wi or {}).get("tongue") or {}
            if q.get("part") is not None:                       # va suelta: el ala se quita
                self.J.append(geo.joint(q["part"], q["part"].get(q["feat"]), p, f, "tab", "seco"))
            s = float(self.tray_z(xs).max()) + self.tp
            z0, z1 = (s, zt - h / 2 - 5.2) if self.high else (max(s, zt + h / 2 + 5.2), zhi - self.leg)
            if self.high and z1 > zhi - 2.4:                   # ala alta sobre un lomo en cuesta (la avioneta, con el ala más adelante): la lengüeta queda por encima de la cuaderna y la ventana se salía de ella
                z1 = zhi - self.leg
            p.hole(window(-yi + self.leg, z0, yi - self.leg, z1, 2.0))
            self.gate = (2 * (yi - self.leg), z1 - z0)                 # hueco por donde pasa la batería
        if kind == "frame":
            m = self.leg
            if yi - m >= 5 and zhi - zlo - 2 * m >= 9:
                m0, m1 = m, m                            # con una muesca de listón honda (techo o panza en cuesta), la ventana se aparta: que quede madera entre las dos
                if self.ctx.get("kit") is not None and not self.ctx["kit"].classic:
                    m0, m1 = max(m, kb + 1.8 if bk and bk > m - 1.8 else m), max(m, tv + 1.8 if tk and tk > m - 1.8 else m)
                m0, m1 = (m0, m1) if zhi - zlo - m0 - m1 >= 9 else (m, m)
                p.hole(window(-yi + m, zlo + m0, yi - m, zhi - m1))
            else:
                hh, k = (zhi - zlo) / 2, max(tk, bk)
                r = min(yi - 3.0, hh - 3.0, math.hypot(yi - k, hh - k) - 2.0 if k else 99.0)
                if r >= 2.5:
                    p.hole(geo.circle(0, (zlo + zhi) / 2, r))
        p.put(geo.frame((x, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
        for i, z in enumerate(cs, start=1):
            self.tab(p, p.feat(f"tab_{i}", "tab", geo.rect(yi, z - ln / 2, Y, z + ln / 2), ln, Y - yi), xm, z, ln, t, None, "epoxi" if mat == "birch" else "blanca")
        for st in self.sticks:                                  # muescas de los listones
            key = st.id.split("_")[1]
            up = key != "bot"
            k = tk if up else bk
            if not k or key == "seat" and x < self.x_h - 0.01 or key == "top" and x > self.x_h - 0.01 or not st.P[0, 0] - 0.01 <= xm <= st.P[-1, 0] + 0.01:
                continue
            Q = [(yi - k, zhi - tv), (yi, zhi - tv), (yi, zhi), (yi - k, zhi)] if up else [(yi - k, zlo), (yi, zlo), (yi, zlo + kb), (yi - k, zlo + kb)]
            self.J.append(geo.joint(p, p.feat(st.id, "notch", Q, k, k), st, None, "notch", "blanca"))
        self.parts.append(p)
        self.formers.append({"id": pid, "x": x, "t": t, "kind": kind, "yi": yi, "z": (zlo, zhi), "part": p})
        return p

    def make_firewall(self):
        H, t, x = self.H, self.tb, self.xf
        fw = self.d["fuselage"]["firewall"]
        zc = self.zm
        a, c = (float(q) / 2 for q in str(fw["pattern"]).split("x"))
        yi, z0, z1 = H.inner(x), H.bot_in(x), H.top_in(x)
        holes = []
        if self.motor:
            holes = [geo.circle(sx * a, zc + sz * c, 1.6) for sx, sz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            if fw["shaft"] > 0:
                holes.insert(0, geo.circle(0, zc, min(fw["shaft"] / 2, min(a, c) - 1.6 - 1.5)))
            if a + 1.6 + 1.5 > yi or zc + c + 3.1 > z1 or zc - c - 3.1 < z0:
                self.ctx["warn"]("warn", "La bancada del motor no cabe entera en el cortafuegos: usa una más pequeña.")
            Y, Z = (q.ravel() for q in np.meshgrid(np.linspace(0, yi, 25), np.linspace(z0, z1, 60)))
            far = np.min([*(np.hypot(Y - sx * a, Z - zc - sz * c) - 1.6 for sx, sz in ((1, 0), (-1, 0), (0, 1), (0, -1))), np.hypot(Y, Z - zc) - fw["shaft"] / 2,
                          yi - np.abs(Y), z1 - Z, Z - z0], 0) - 4.0
            k = np.where(far >= 2.5)[0]                          # el sitio más centrado y más bajo donde cabe
            q = k[np.lexsort((Z[k], Y[k]))[0]] if len(k) else None
            if q is not None:
                holes.append(geo.circle(float(Y[q]), float(Z[q]), 4.0))         # paso de los cables del motor
        n = self.nf
        p = self.make_former("former_1", "Cortafuegos", x, "solid", "birch", "Delante del todo: aquí va el motor." if self.motor else "Delante del todo.",
                             "Pégalo con epoxi, con un triángulo de balsa detrás en cada lado y dos palillos por lateral.", holes)
        if n > 1:
            f = self.formers[-1]
            xs = np.array([x + t, x + 2 * t])
            y, a_, c_ = float(H.inner(xs).min()) - CLEAR, float(H.bot_in(xs).max()) + CLEAR, float(H.top_in(xs).min()) - CLEAR
            k = geo.BPart("former_1b", "Cortafuegos, segunda capa", "former", "birch", 3, self.b, geo.rect(-y, a_, y, c_), holes=holes, grain="free", where="Pegada detrás del cortafuegos.",
                          how="Pega las dos capas con epoxi, con los agujeros a la vez.")
            k.put(geo.frame((x + t, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
            self.parts.append(k)
            self.J.append(geo.joint(k, k.feat("face", "face", k.out), p, p.feat("back", "face", k.out), "face", "epoxi"))
            f["back"] = x + 2 * t
        for z in (0.3, 0.7):                                    # sitio de los palillos
            q = z0 + z * (z1 - z0)
            for P in ([(-1.5, 0), (1.5, 0)], [(0, -1.5), (0, 1.5)]):
                self.side.mark([(self.u(self.xk + 5) + s, q + r) for s, r in P])

    # ------------------------------------------------------------------ bandejas
    def set_tray(self):
        """Plano de la bandeja de la batería (cara de abajo): la recta más baja que pasa a 10 mm de la panza y, con ala baja, a 3 mm del ala."""
        H, x0, x1 = self.H, self.xs0 or self.xk, self.xm
        g = np.unique(np.r_[np.linspace(x0, x1, 60), self.x2, self.x2 + self.tp])
        lb = self.floor_at(g, H.bot(g) + self.under_tray)
        i, j = np.triu_indices(len(g), 1)
        m = (lb[j] - lb[i]) / (g[j] - g[i])
        Z = lb[i][:, None] + m[:, None] * (g[None] - g[i][:, None])
        ok = (Z >= lb[None] - 1e-6).all(1) & (np.abs(m) <= math.tan(math.radians(9)))
        if ok.any():
            k = np.where(ok)[0][int(np.argmin(Z[ok].mean(1)))]
            m, c = float(m[k]), float(lb[i[k]] - m[k] * g[i[k]])
        else:
            m, c = 0.0, float(lb.max())
        self.phi = math.atan(m)
        self.tray_z = lambda x: m * np.asarray(x, float) + c

    def floor_at(self, g, lb):
        """Lo más bajo que puede ir la bandeja de la batería en las estaciones g: con ala baja, a 3 mm del ala."""
        if not self.high:
            k = g >= self.xa
            y = self.H.inner(self.xa + 0.3 * self.S.cr) - self.dbl
            lb[k] = np.maximum(lb[k], np.maximum(self.W(g[k], 0.0, True), self.W(g[k], y, True)) + 3.0)
            k = (g >= self.x2 - 0.01) & (g <= self.x2 + self.tp + 0.01)
            lb[k] = np.maximum(lb[k], self.tongue[1] + self.tongue[0] / 2 + 5.2 - self.tp)
        return lb

    def make_tray(self, pid, name, x0, x1, phi, z0, centers, group_kw, notch=True):
        """Bandeja de x0 a x1 (cara de abajo en z0 + tan phi·(x − x0)), con lengüetas en `centers` y muescas para las patas de las cuadernas."""
        H, t = self.H, self.tp
        c = math.cos(phi)
        y = lambda x: H.inner(x) - self.dbl_at(x) - CLEAR
        seg = [(q - TAB / 2, q + TAB / 2, "tab", None) for q in centers]
        legs = [f for f in self.formers if f["kind"] in ("cup", "cap") and x0 + 1 < f["x"] < x1 - 1] if notch else []
        for f in legs:
            e = (geo.slot_w(self.b, "ply", f["t"], math.degrees(phi)) - f["t"]) / 2
            seg.append((f["x"] - e, f["x"] + f["t"] + e, "leg", f))
        P, feats = [], []
        cut = sorted(seg, key=lambda q: q[0])
        for x in H.grid(x0, x1):
            if not any(a - 0.3 < x < e + 0.3 for a, e, *_ in cut):
                P.append((x, y(x)))
        for a, e, k, f in cut:
            q = H.half((a + e) / 2) if k == "tab" else f["yi"] - self.leg - 0.15
            Q = [(a, y(a)), (a, q), (e, q), (e, y(e))]
            P += Q
            feats.append((k, f, (a + e) / 2, Q, e - a, abs(q - y((a + e) / 2))))
        idx = {id(p): i for i, p in enumerate(P)}
        P.sort(key=lambda p: (round(p[0], 6), idx[id(p)]))
        loc = lambda Q: np.array([((x - x0) / c, yy) for x, yy in Q])
        p = geo.BPart(pid, name, "tray", "ply", 3, self.b, geo.ccw(np.vstack([loc(P), loc(P)[::-1] * (1, -1)])), grain="free", **group_kw)
        p.put(geo.frame((x0, 0, z0), (c, 0, math.sin(phi)), (0, 1, 0)), both=False)
        n = 0
        for k, f, xc, Q, w, dep in feats:
            if k == "tab":
                n += 1
                zc = z0 + (xc - x0) * math.tan(phi) + t / 2 / c
                self.tab(p, p.feat(f"tab_{n}", "tab", loc(Q), w / c, dep), xc, zc, w / c, t, phi)
            else:
                self.J.append(geo.joint(p, p.feat(f["id"], "notch", loc(Q), w / c, dep), f["part"], f["part"].feat(p.id, "edge", [(f["yi"] - self.leg, z0), (f["yi"] - self.leg, z0 + t)]), "notch", "blanca"))
        self.parts.append(p)
        return p, [(a, e) for a, e, k, _ in cut if k == "leg"], lambda x: (x - x0) / c

    def tab_spots(self, a, e, legs=True):
        """Centros de las lengüetas de una bandeja que va de `a` a `e`: cerca de las dos puntas (o una en medio si es corta), pero sin pisar la pata de una
        cuaderna ni la junta entre dos paños del refuerzo: ahí la ranura quedaría abierta."""
        no = [(f["x"], f["x"] + f["t"]) for f in self.formers if f["kind"] in ("cup", "cap") and a + 1 < f["x"] < e - 1] if legs else []
        no += [(q, q) for k in self.D for q in (k["x0"], k["x1"]) if a + 1 < q < e - 1] + self.avoid
        g = np.arange(a + TAB / 2 + 2.0, e - TAB / 2 - 1.99, 0.5)
        g = g[[all(x + TAB / 2 + 2.0 < p or x - TAB / 2 - 2.0 > q for p, q in no) for x in g]] if len(g) else g
        if not len(g):
            return [(a + e) / 2]
        if e - a < 50:
            return [float(g[np.argmin(np.abs(g - (a + e) / 2))])]
        i, j = (float(g[np.argmin(np.abs(g - q))]) for q in (a + 9.0, e - 9.0))
        return [i, j] if j - i >= TAB + 4 else [i]

    def battery_trays(self, E):
        q = self.tp * abs(math.sin(self.phi)) + 0.05             # va inclinada: el canto también
        x0, x1 = self.xk + 0.15 + q, self.x2 - q
        x2, x3 = self.x2 + self.tp + q, self.xm - q
        self.trays = []
        from mech3d.balsa_sheets import usable
        room, front = max(usable(self.b, "ply")) - 1.0, [(x0, x1)]
        cups = [f for f in self.formers if f["kind"] == "cup" and x0 + 30 < f["x"] < x1 - 30]
        while cups and front[0][1] - front[0][0] > room:         # no cabe en la máquina: se parte donde hay una cuaderna que apoya las dos puntas
            a, e = front[0]
            f = min((f for f in cups if a + 20 < f["x"] < e - 20 and e - f["x"] - f["t"] <= room), key=lambda f: f["x"], default=None)
            if f is None:
                break
            front[:1] = [(a, f["x"] - q), (f["x"] + f["t"] + q, e)]
        for i, (a, e, nm, wh) in enumerate([(a, e, "Bandeja de la batería, delante" + (f" {k}" if len(front) > 1 else ""), "Desde el cortafuegos hasta la cuaderna del ala.")
                                            for k, (a, e) in enumerate(front, start=1)] +
                                           [(x2, x3, "Bandeja de la batería, detrás", "Debajo del ala." if self.high else "Encima del ala.")], start=1):
            cs = self.tab_spots(a, e)
            p, legs, loc = self.make_tray(f"battery_tray_{i}", nm, a, e, self.phi, float(self.tray_z(a)), cs,
                                          dict(where=wh, how="La batería se sujeta con una correa por las ranuras: así se puede mover para equilibrar."))
            ymax = min(float(self.H.inner(np.array([a, e])).min()) - self.dbl, min((f["yi"] - self.leg for f in self.formers if f["kind"] in ("cup", "cap") and a < f["x"] < e), default=99)) - 4.0
            y = min(E["batt"]["w"] / 2 + 3.0, ymax)
            x = a + 6.0
            while x + 20 <= e - 4 and y > 5:
                hit = next((q for q in legs if q[0] - 3 < x + 20 and q[1] + 3 > x), None)
                if hit:
                    x = hit[1] + 3.0
                    continue
                for s in (1, -1):
                    p.hole(geo.rect(loc(x), s * y - 1.5, loc(x + 20), s * y + 1.5))
                x += 25.0
            self.trays.append(p)

    def servo_tray(self):
        H, t, W = self.H, self.tp, self.W
        ln, wd, ears, under, over = SERVO["big" if self.d["mass"]["target_g"] > 1500 else "small"]
        x0, x1 = self.xm + t + 0.05, self.x3 - 0.05
        xc = x0 + 2.0 + ears / 2
        if xc + ears / 2 + 1 > x1:
            self.ctx["warn"]("warn", "La bandeja de los servos es corta: usa servos más pequeños o ponlos de lado.")
            xc = (x0 + x1) / 2
        g = np.linspace(x0, x1, 15)
        near = abs(xc - self.bolt) < ln / 2 + 11
        yi = H.inner(xc) - self.dbl_at(xc)
        if self.high:
            z = float(H.bot_in(g).max()) + under + 1.0
            room = float(min(W(g, 0.0, False).min(), W(g, yi, False).min())) - (1.0 + self.tb if near else 0.0) - (z + t + over)
            z += min(max(room, 0.0), 6.0) / 2
        else:
            z = float(max(W(g, 0.0, True).max(), W(g, yi, True).max())) + 1.0 + (self.tb + 1.0 if near else 0.0) + under
            if near:                                            # sitio para la punta de los tornillos del ala, si lo hay
                z += min(max(float(H.top_in(g).min()) - (z + t + over), 0.0), 7.0)
            room = float(H.top_in(g).min()) - (z + t + over)
        if room < -0.5:
            self.ctx["warn"]("warn", "Los servos del cuerpo van justos de alto: usa servos planos o bájalos con brazos cortos.")
        z -= t                                                 # `under` y `over` se miden desde la cara de arriba (ahí apoyan las orejas)
        cs = self.tab_spots(x0, x1, legs=False)
        p, _, loc = self.make_tray("servo_tray", "Bandeja de los servos", x0, x1, 0.0, z, cs, dict(where="Debajo del ala, detrás de la batería." if self.high else "Encima del ala, detrás de la batería.",
                                   how="Un servo mueve el elevador y el otro el timón."), notch=False)
        y = max(min(yi / 2, wd / 2 + 7.0), wd / 2 + 1.5)
        for s in (1, -1):
            p.hole(geo.rect(loc(xc - ln / 2), s * y - wd / 2, loc(xc + ln / 2), s * y + wd / 2))
            for q in (xc - ln / 2 - 2.2, xc + ln / 2 + 2.2):
                p.mark([(loc(q) - 1, s * y), (loc(q) + 1, s * y)])
        self.servo = {"x": xc, "z": z + t, "y": y, "x0": x0, "x1": x1, "room": room}

    # ------------------------------------------------------------------ placas
    def wing_plate(self, pid="wing_plate", of="del ala"):
        H, xb, tb = self.H, self.bolt, self.tb
        g, yi = np.linspace(xb - 10, xb + 10, 9), H.inner(xb) - self.dbl_at(xb)
        edge = self.seat_z(np.linspace(xb - 7, xb + 7, 7))
        if self.ctx.get("kit") is not None and not self.ctx["kit"].classic:      # en un cuerpo muy curvo, ahí el lateral puede acabar antes de llegar al ala
            q = np.linspace(xb - 8, xb + 8, 9)
            edge = np.r_[edge, np.minimum(self.seat_z(q), H.top(q)) if self.high else np.maximum(self.seat_z(q), H.bot(q))]
        if self.high:
            z = min(float(self.W(g, 0.0, False).min()), float(self.W(g, yi, False).min())) - R["gap_plate"] - tb
            z = min(z, float(edge.min()) - 3.0 - tb)
        else:
            z = max(float(self.W(g, 0.0, True).max()), float(self.W(g, yi, True).max())) + R["gap_plate"]
            z = max(z, float(edge.max()) + 3.0)
        y = lambda x: H.inner(x) - self.dbl_at(x) - CLEAR
        a, e, Y = xb - 10, xb + 10, H.half(xb)
        P = [(-10, y(a)), (-6, y(xb - 6)), (-6, Y), (6, Y), (6, y(xb + 6)), (10, y(e))]
        yb = self.bolt_y
        p = geo.BPart(pid, f"Placa de los tornillos {of}", "deck", "birch", 3, self.b, geo.ccw(P + [(x, -q) for x, q in P[::-1]]), grain="free",
                      holes=[geo.circle(0, s * yb, 2.8) for s in (1, -1)], where="Entre los laterales, junto al borde de atrás del ala.",
                      how="Clava las dos tuercas de garra por el lado contrario al ala y pega la placa con epoxi.")
        p.put(geo.frame((xb, 0, z), (1, 0, 0), (0, 1, 0)), both=False)
        self.tab(p, p.feat("tab_1", "tab", [(-6, y(xb - 6)), (6, y(xb + 6)), (6, Y), (-6, Y)], TAB, Y - y(xb)), xb, z + tb / 2, TAB, tb, 0.0, "epoxi")
        self.parts.append(p)
        self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 2, "text": "2 tornillos de nailon M4 con tuerca de garra" + ("" if of == "del ala" else f", para la placa {of}")})
        self.plate_z = (z, z + tb)

    def gear(self, G):
        """Placas de abedul del tren. En la panza, entre dos cuadernas; con ala baja, el tren principal va bajo el centro del ala."""
        d, H, tb = self.d, self.H, self.tb
        two = d["mass"]["target_g"] > 2000
        kw = dict(grain="free", how="Pégala con epoxi. El alambre del tren se sujeta con abrazaderas y tornillos.")
        for (a, e), bl in zip(self.bays, self.belly):
            e = min(e, self.x2 - 0.05) if not self.high and a < self.x2 < e else e
            nose = bl["id"].endswith("_N")
            pid, nm = ("gear_plate_nose", "Placa de la rueda de morro") if nose else ("gear_plate", "Placa del tren")
            if "_F" in bl["id"]:                                # (los dos alambres de unos flotadores)
                pid, nm = "gear_plate_" + bl["id"][-1], "Placa del alambre " + ("de delante" if bl["id"][-1] == "1" else "de detrás")
            za, ze = H.bot_in(a) - tb, H.bot_in(e) - tb
            if self.curvy:                                      # panza curva (morro cerrado): la placa, recta, baja lo justo para no pisar los listones
                g = np.linspace(a, e, 15)
                q = max(float((za + tb + (ze - za) * (g - a) / (e - a) - H.bot_in(g)).max()), 0.0) + 0.05
                za, ze = za - q, ze - q
            ph = math.atan2(ze - za, e - a)
            if self.curvy and self.ctx.get("kit") is not None and not self.ctx["kit"].classic:      # (en cuesta, el grueso de la placa mide más a plomo)
                q = tb * (1 / math.cos(ph) - 1)
                za, ze = za - q, ze - q
            q = tb * abs(math.sin(ph)) + 0.05
            a, e, za, ze = a + q, e - q, za + q * math.tan(ph), ze - q * math.tan(ph)
            c = math.hypot(e - a, ze - za)
            ys = [(k * c, H.inner(a + (e - a) * k) - CLEAR) for k in (0, 0.5, 1)]
            p = geo.BPart(pid, nm, "deck", "birch", 3, self.b, geo.ccw(ys + [(x, -y) for x, y in ys[::-1]]), where="En la panza, entre dos cuadernas.", **kw)
            M = geo.frame((a, 0, za), (math.cos(ph), 0, math.sin(ph)), (0, 1, 0))
            p.put(M, both=False)
            for f in self.formers:
                if min(abs(f["x"] + f["t"] / 2 - q) for q in (a, e)) < f["t"] / 2 + 0.2:
                    q = min(max((f["x"] + f["t"] / 2 - a) / math.cos(ph), 0.0), c)
                    y = f["yi"] - self.ln - 1
                    self.J.append(geo.joint(p, p.feat(f["id"], "face", [(q, -y), (q, y)]), f["part"], f["part"].feat(pid, "edge", [(-y, f["z"][0]), (y, f["z"][0])]), "edge", "epoxi"))
            self.parts.append(p)
            if two:
                m = self.tp / 2 + 0.3 + tb * abs(math.sin(ph)) * self.curvy
                y = min(H.inner(a), H.inner(e)) - self.ln - 0.4
                m0, m1 = m, c - m
                for f in self.formers:                          # si por medio cae otra cuaderna, la segunda capa va en el lado más largo
                    f0, f1 = (f["x"] - a) / math.cos(ph) - 0.3, (f["x"] + f["t"] - a) / math.cos(ph) + 0.3
                    if m0 < f0 and f1 < m1:
                        m0, m1 = (m0, f0) if f0 - m0 > m1 - f1 else (f1, m1)
                q = geo.BPart(pid + "_2", nm + ", segunda capa", "deck", "birch", 3, self.b, geo.rect(m0, -y, m1, y), where="Encima de la otra, por dentro.", **kw)
                M2 = M.copy()
                M2[:3, 3] += M[:3, 2] * tb
                q.put(M2, both=False)
                self.J.append(geo.joint(q, q.feat("face", "face", q.out), p, p.feat("second", "face", q.out), "face", "epoxi"))
                self.parts.append(q)
        kit = self.ctx.get("kit")
        for w in kit.wings if kit is not None and not kit.classic else ():      # la lengüeta del ala asoma por su cuaderna: si llega a la placa, una muesca
            tg = w.info.get("tongue") or {}
            if not tg.get("h"):
                continue
            for p in [q for q in self.parts if q.id.startswith("gear_plate")]:
                (_, M), = p.place
                lo, hi = p.bbox()
                x = (tg["x0"] - M[0, 3]) / M[0, 0]
                z = [float(geo.at(M, [[min(max(x, 0.0), hi[0]), 0.0, k]])[0, 2]) for k in (0.0, tb)]
                if lo[0] + 8 < x - 1 < hi[0] and tg["x1"] > M[0, 3] and z[1] > tg["z"] - tg["h"] / 2 - 0.3 and z[0] < tg["z"] + tg["h"] / 2 + 0.3:
                    e, y = p.out[:, 0].max(), tg["w"] / 2 + 0.6
                    i = next(i for i in range(len(p.out)) if p.out[i, 0] > e - 0.01 and p.out[i - 1, 0] > e - 0.01)
                    p.out = geo.ccw(np.insert(p.out, i, [(e, -y), (x - 1, -y), (x - 1, y), (e, y)], axis=0))
        for bl in self.under:
            P, x, y1 = self.z["panel"], bl["x"], self.z["yc"] + self.tp
            x = min(max(x, self.xa + 25), self.xb - 25)
            g = np.linspace(x - 20, x + 20, 9)
            n = ip(P.faces(y1 / 2)[1], g)
            m = (n[-1] - n[0]) / 40
            n0 = float(min((n - m * (g - g[0])).min(), *[(ip(P.faces(s)[1], g) - m * (g - g[0])).min() for s in (0.3, y1)])) - 0.05
            s0 = 0.3
            if self.curvy:                                      # (si el ala baja hacia las puntas, que las dos placas no se pisen en el centro)
                s0 += max(0.0, 0.3 - min(float(P.world(0.3, q, n0 - (2 if two else 1) * tb - 40 * abs(m))[1]) for q in (x - 20, x + 20))) / P.cos
            O = P.world(s0, x - 20, n0) + (0, 0, self.z["dz"])
            U, V = P.world(s0, x + 20, n0 + 40 * m) + (0, 0, self.z["dz"]) - O, P.world(s0 + 1, x - 20, n0) - P.world(s0, x - 20, n0)
            c = float(np.linalg.norm(U))
            p = geo.BPart("gear_plate", "Placa del tren", "deck", "birch", 3, self.b, geo.rect(0, 0, c, y1 - s0), qty=4 if two else 2, mirror=True,
                          where="Por debajo del centro del ala, de la costilla del centro a la primera, una a cada lado." + (" Van dos, una sobre otra." if two else ""), **kw)
            M = geo.frame(O, U / c, V)
            for k in range(2 if two else 1):
                M2 = M.copy()
                M2[:3, 3] -= M[:3, 2] * tb * (k + 1)
                p.put(M2)
            self.parts.append(p)
        g = d["gear"]
        w = [q for q in G["wheels"] if q["id"] == "wheel_R"]
        dia = geo.num(round(g["wheel_d"]))
        hw = lambda n, s: self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": n, "text": s})
        if w:
            hw(2, f"2 ruedas de {dia} mm")
        if any(q["id"] == "wheel_N" for q in G["wheels"]):
            hw(1, f"1 rueda de morro de {round(0.85 * g['wheel_d'])} mm")
        hw(1, f"Alambre de acero de {geo.num(g['wire_d'])} mm para el tren, con abrazaderas y tornillos")

    # ------------------------------------------------------------------ refuerzos, techo, piso y tapa
    def doublers(self):
        """Refuerzo por dentro del lateral (b > 1200), de F1 a F3: un paño por hueco entre cuadernas y listones, con la veta de pie."""
        H, L = self.H, self.ln
        ends = [self.xk] + [q for x in self.fx if x < self.x3 + 0.01 for q in (x, x + self.tp)]
        bays = [(a, e) for a, e in zip(ends[0::2], ends[1::2])]

        def two(a, e):                                          # hueco ancho: dos paños, con la junta lejos de la ranura de la placa del ala
            c, m = (a + e) / 2, TAB / 2 + 3.0
            if abs(c - self.bolt) < m:
                c = min((q for q in (self.bolt - m, self.bolt + m)), key=lambda q: abs(q - (a + e) / 2))
            return [(a, c + 0.3), (c - 0.3, e)]
        bays = [q for a, e in bays for q in ([(a, e)] if e - a <= WIDE - 1 else two(a, e))]
        for i, (a, e) in enumerate(bays, start=1):
            a, e = a + 0.3, e - 0.3
            g = H.grid(a, e, np.linspace(a, e, 14))
            sec = lambda f: L * np.hypot(1.0, (f(g + 1.5) - f(g - 1.5)) / 3)       # el listón, en cuesta, ocupa más a plomo
            lo, hi = H.bot_in(g) + sec(H.bot_in) + 0.3, H.top_in(g) - sec(H.top_in) - 0.3
            wing = a > self.x2
            if wing and self.high:
                hi = self.seat_z(g) - 0.5
            if wing and not self.high:
                lo = self.seat_z(g) + 0.5
            kl, kh = thin(np.c_[g, lo]), thin(np.c_[g, hi])
            Q = [(lo[k], self.u(g[k])) for k in kl] + [(hi[k], self.u(g[k])) for k in kh[::-1]]
            p = Across(f"doubler_{i}", f"Refuerzo del lateral {i}", "side", "balsa", 3, self.b, geo.ccw(Q), qty=2, mirror=True, split="butt", where="Por dentro del lateral, entre dos cuadernas.",
                       how="La veta va de pie, cruzada con la del lateral.").wrap(H.side, -self.dbl, 0.0)
            f = p.feat("face", "face", p.out)
            self.J.append(geo.joint(p, f, self.side, self.side.feat(f"doubler_{i}", "face", p.out[:, ::-1]), "face", "blanca"))
            self.parts.append(p)
            self.D.append({"part": p, "x0": a, "x1": e})

    def deck(self, pid, name, up, a, e, where):
        H, m = self.H, self.H.roof if up else self.H.floor
        g = H.grid(a, e)
        s = m.u(g)
        y = H.inner(g) - CLEAR
        ys = thin(np.c_[g, y], 0.02)
        P = [(y[k], s[k]) for k in ys]
        if (up or self.curvy) and getattr(self, "bite", None) and abs(e - self.x2) < self.tp + 1:
            q = float(m.u(self.bite))
            P += [(self.tp + 0.5, s[-1]), (self.tp + 0.5, q)]
        p = Across(pid, name, "deck", "balsa", 2, self.b, geo.ccw(P + [(-q, r) for q, r in P[::-1]]), split="butt", where=where,
                   how="La veta va de lado a lado del cuerpo.").wrap(m, 0.0, self.td, False)
        k = "top" if up else "bot"
        cs = [f for f in self.formers if a - 0.1 <= f["x"] + f["t"] / 2 <= e + 0.1 and (f["kind"] not in ("cup",) or not up) and (f["kind"] != "cap" or up)]
        for f in cs[:1] + cs[-1:] if len(cs) > 1 else cs:
            z = f["z"][1 if up else 0]
            if abs(z - float((H.top_in if up else H.bot_in)(f["x"] + f["t"] / 2))) > 4.0:      # (una cuaderna que ahí no llega: debajo de un ala o en el escalón de la cola)
                continue
            q = float(m.u(min(max(f["x"] + f["t"] / 2, a), e)))
            w = f["yi"] - self.ln - 1
            if w > 1:
                self.J.append(geo.joint(p, p.feat(f["id"], "face", [(-w, q), (w, q)]), f["part"], f["part"].feat(pid, "edge", [(-w, z), (w, z)]), "edge", "blanca"))
        for x, q in self.spl.items():
            if min(abs(x - a), abs(x - e)) < 0.01:
                r = float(m.u(x))
                w = float(q.out[:, 0].max())
                Q = geo.rect(-w, r, w, r + 10) if abs(x - a) < 0.01 else geo.rect(-w, r - 10, w, r)
                self.J.append(geo.joint(q, q.feat(pid, "face", Q), p, p.feat(q.id, "face", Q), "face", "blanca"))
        if not cs or not any(j["a"]["part"] == pid for j in self.J):
            uv = self.side.feat(pid, "edge", [(self.u(a), H.top(a) if up else H.bot(a)), (self.u(e), H.top(e) if up else H.bot(e))])
            self.J.append(geo.joint(p, p.feat("side", "edge", [P[0], P[-1]]), self.side, uv, "edge", "blanca"))
        self.parts.append(p)
        return p

    def splice(self, up, x):
        """Tapajuntas de techo o piso: tira de balsa por dentro, entre los listones, donde no hay cuaderna."""
        m = self.H.roof if up else self.H.floor
        self.nd["splice"] = k = self.nd.get("splice", 0) + 1
        y, s = float(self.H.inner(np.array([x - 10, x + 10])).min()) - self.ln - 0.6, float(m.u(x))
        self.spl[x] = p = Across(f"deck_splice_{k}", f"Tapajuntas del {'techo' if up else 'piso'}", "deck", "balsa", 2, self.b, geo.rect(-y, s - 10, y, s + 10),
                                 where="Por dentro, sobre la unión de dos piezas.").wrap(m, -self.td, 0.0, False)
        self.parts.append(p)

    def decks(self):
        H = self.H
        mid = [f["x"] + f["t"] / 2 for f in self.formers[1:]]

        def run(key, name, up, a, e, where):
            q = [a] + [x for x in mid if a + 12 < x < e - 12] + [e]
            m = H.roof if up else H.floor
            wide = [i for i, (c0, c1) in enumerate(zip(q, q[1:])) if m.u(c1) - m.u(c0) > WIDE - 1]
            for i in wide[::-1]:                                # hueco ancho (el de los servos): dos piezas y un tapajuntas
                x = (q[i] + q[i + 1]) / 2
                self.splice(up, x)
                q.insert(i + 1, x)
            for c0, c1 in zip(q, q[1:]):
                self.nd[key] = n = self.nd.get(key, 0) + 1
                self.deck(f"{key}_{n}", f"{name} {n}", up, c0, c1, where)
        self.nd, self.spl = {}, {}
        X0, x2, x3, X1 = self.X0, self.x2 + self.tp, self.x3, self.X1
        if self.crest or not self.high:                         # F2 los atraviesa: acaban en su cara de delante
            x2 = self.x2 - 0.05
        top = [(X0, x2), (x3, self.x_h)] if self.high else [(X0, self.x_h)]
        tg = (self.wi or {}).get("tongue") or {}
        h, zt = self.tongue
        x = float(tg.get("x0", self.x2 - 4.0))
        tip = zt + h / 2 - float(H.top_in(np.array([x, x2])).min())
        self.nib = x if self.high and tip > -self.tp - 4.0 else None
        self.bite = x - 0.5 if self.high and x < x2 and tip > -0.3 else None       # la lengüeta asoma por delante de F2, a la altura del techo
        if self.hatch_at:
            a, e = self.hatch_at
            top = [(X0, a - 0.3), (e + 0.3, top[0][1])] + top[1:]
        for a, e in top:
            run("deck_top", "Techo", True, a, e, "Arriba, entre los laterales y sobre los listones.")
        bot = [(X0, X1)] if self.high else [(X0, x2), (x3, X1)]
        for a, e in bot:
            for g0, g1 in sorted(self.bays):
                if a <= g0 and g1 <= e + self.tp:
                    run("deck_bot", "Piso", False, a, g0, "Abajo, entre los laterales y sobre los listones.")
                    a = g1
            if e - a > 1:
                run("deck_bot", "Piso", False, a, e, "Abajo, entre los laterales y sobre los listones.")

    def _hatch_zone(self):
        """Tramo de la tapa: lo más largo (70 a 240 mm) donde el techo es casi recto, entre el cortafuegos y F2; mejor, pegado al ala."""
        H, lo, hi = self.H, max(self.xk + 10.0, self.xf + 13.0, self.hatch_lo), (self.hatch_hi or self.x2) - 10.0
        if hi - lo < 40:
            return None
        g = np.linspace(lo, hi, max(12, int((hi - lo) / 5)))
        z = H.top_in(g)
        for least, tol in ((70.0, 0.8), (50.0, 1.5)):
            best = None
            for j in range(len(g) - 1, 0, -2):
                for i in range(0, j, 2):
                    ln = g[j] - g[i]
                    if ln < min(least, hi - lo - 0.5) or ln > 240 or best and (round(min(ln, 160.0) / 20), g[j], ln) <= best[0]:
                        continue
                    if np.abs(z[i] + (z[j] - z[i]) * (g[i:j + 1] - g[i]) / ln - z[i:j + 1]).max() <= tol:
                        q = (round(min(ln, 160.0) / 20), g[j], ln)
                        if best is None or q > best[0]:
                            best = (q, float(g[i]), float(g[j]))
            if best:
                return best[1:]
        return None

    def hatch(self):
        if not self.hatch_at:
            self.ctx["warn"]("info", "Sin tapa: la batería se cambia quitando el ala.")
            return
        H, (a, e), td = self.H, self.hatch_at, self.td
        g = H.grid(a, e)
        za, ze = H.top_in(a), H.top_in(e)
        lift = max(float((H.top_in(g) - (za + (ze - za) * (g - a) / (e - a))).max()), 0.0)      # recta sobre un techo casi recto: que no pise los listones
        za, ze = za + lift, ze + lift
        low = lambda x0, x1: max(float((za + (ze - za) * (np.linspace(x0, x1, 9) - a) / (e - a) - H.top_in(np.linspace(x0, x1, 9))).max()), 0.0) + 0.05
        c, ph = math.hypot(e - a, ze - za), math.atan2(ze - za, e - a)
        x = H.grid(a, e)
        y = H.inner(x) - 0.4
        k = thin(np.c_[x, y], 0.02)
        P = [((x[i] - a) / math.cos(ph), y[i]) for i in k]
        p = geo.BPart("hatch", "Tapa", "hatch", "balsa", 2, self.b, geo.ccw(P + [(u, -v) for u, v in P[::-1]]), split="butt", where="Arriba, delante del ala. Se quita para cambiar la batería.",
                      how="Va suelta: entra por delante con la lengüeta y se cierra detrás con los imanes.")
        O, U, V = np.array([a, 0, za]), np.array([math.cos(ph), 0, math.sin(ph)]), np.array([0, 1.0, 0])
        N = np.cross(U, V)
        p.put(geo.frame(O, U, V), both=False)
        tp, w = self.tp, float(H.inner(np.array([a - 8, e + 8])).min()) - self.ln - 0.6
        wt, wr = min(w, 18.0), min(8.5, self.nib - 0.5 - e if self.nib else 8.5)       # sin pisar la lengüeta del ala
        tab = geo.BPart("hatch_tab", "Lengüeta de la tapa", "hatch", "ply", 3, self.b, geo.rect(-7.0, -wt, 14.0, wt), grain="free", where="Pegada debajo de la tapa, delante.",
                        how="Asoma 7 mm: entra debajo del techo.")
        d1, d2 = low(a - 8, a), low(e, e + 9)
        tab.put(geo.frame(O - N * (tp + d1), U, V), both=False)
        for f in self.formers:                                  # sin meterse en la cuaderna que cierre el hueco por detrás
            f0 = f["x"] - e + c - 0.3
            if f["kind"] != "cup" and c + 2.0 < f0 < c + wr:
                wr = f0 - c
        rest = geo.BPart("hatch_rest", "Apoyo de la tapa", "hatch", "ply", 3, self.b, geo.rect(c - 10, -w, c + wr, w), grain="free", where="Debajo del techo, detrás de la tapa.",
                         how="Pega aquí dos imanes y los otros dos en la tapa. Comprueba antes que se atraen.")
        rest.put(geo.frame(O - N * (tp + d2), U, V), both=False)
        for q, dd in ((tab, d1), (rest, d2)):
            if dd > 0.35:
                q.how += f" Pon en medio una tirita de balsa de {geo.num(round(dd, 1))} mm."
        ym = max(min(w - 7.0, 14.0), 5.0)
        for s in (1, -1):
            for q in (p, rest):
                q.hole(geo.circle(c - 5.0, s * ym, 3.05))
        self.J.append(geo.joint(tab, tab.feat("face", "face", geo.rect(0, -wt, 14, wt)), p, p.feat("tab", "face", geo.rect(0, -wt, 14, wt)), "face", "blanca"))
        self.J.append(geo.joint(p, p.feat("rest", "face", geo.rect(c - 10, -w, c, w)), rest, rest.feat("hatch", "face", geo.rect(c - 10, -w, c, w)), "face", "seco"))
        self.parts += [p, tab, rest]
        d2 = next((q for q in self.parts if q.id.startswith("deck_top") and isinstance(q, Across) and abs(q.out[:, 1].min() - float(H.roof.u(e + 0.3))) < 0.5), None)
        if d2 is not None:
            s0 = float(H.roof.u(e + 0.3))
            self.J.append(geo.joint(rest, rest.feat("deck", "face", geo.rect(c + 0.3, -w, c + wr, w)), d2, d2.feat("rest", "face", geo.rect(-w, s0, w, s0 + 8)), "face", "blanca"))
        self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 4, "text": "4 imanes de 6 × 2 mm"})


def check(kit, comp, b, acro):
    """Las cuentas del cuerpo cuando algo del avión no es de los de siempre (balsa_caja.check); en los de siempre no hay nada que añadir."""
    if kit.classic:
        return {}
    from mech3d import balsa_caja
    return balsa_caja.check(kit, comp, b, acro)


def build(d, b, S, F, wing_info, ctx):
    """Laterales, cuadernas, bandejas, techo, piso, tapa y placas. S = ac.surfaces(d); ctx["X0"] = cortafuegos (balsa_mass.nose).
    Devuelve (parts, sticks, joints, info) con info: X0, X1, x_h, zs, ts, hinge_x, formers, trays, battery (zona), servo_x, bolt_x… (§4.3, precisiones [E2])."""
    if ctx.get("kit") is not None and not ctx["kit"].classic:    # con otras alas, colas o motores: la caja con todo lo demás
        from mech3d import balsa_caja
        return balsa_caja.build(d, b, S, F, wing_info, ctx)
    from mech3d import aircraft_body as body, balsa_mass
    E, warn = balsa_mass.elec(d, ctx.get("raw")), ctx["warn"]
    B = Body(d, b, S, F, wing_info, ctx, E["P"] > 0)
    m = body.motors(d, F, S) if ac.is_v3(d) else []
    B.zm = float(m[0]["z"]) if m else float(F.zc(0.0))
    B.tongue = tongue(B.z, B.S, wing_info)
    q = ((wing_info or {}).get("bolts") or [{}])[0]
    B.bolt, B.bolt_y = float(q.get("X") or bolt_x(B.z, B.S)), abs(float(q.get("Y") or B.z["yc"] / 2))
    # --- tren: bloques de la panza y, con ala baja, los que caen bajo el ala
    G, B.belly, B.under = None, [], []
    if (d.get("gear") or {}).get("kind", "none") != "none":
        G = body.gear_layout(v3._NoLoop(d), F, S)
        for q in G["blocks"]:
            low = not B.high and B.xa - 10 < q["x"] < B.xb + 10
            (B.under if low or q["host"] != "fuselage" else B.belly).append(q)
    B.formers = []
    B.make_side()
    B.plan([q["x"] for q in B.belly])
    B.set_tray()
    B.make_longerons()
    if B.dbl:
        B.doublers()
    B.make_firewall()
    for i, x in enumerate(B.fx, start=2):
        k = B.kind_at(x)
        w = {"F2": "Justo delante del ala.", "solid": "En la cola: cierra el cuerpo."}.get(k) or ("Justo detrás del ala." if abs(x - B.x3) < 0.01 else "Debajo del ala." if k == "cup" and x > B.x2 else
                                                                                       "Encima del ala." if k == "cap" else f"A {x / 10:.0f} cm del morro." if x < B.x2 else "Entre el ala y la cola.")
        B.make_former(f"former_{i}", f"Cuaderna {i}", x, k, where=w)
    B.battery_trays(E)
    B.servo_tray()
    B.wing_plate()
    if G:
        B.gear(G)
    B.decks()
    B.hatch()
    # --- por dónde salen las varillas de mando (se abre con el cúter)
    x, zt = B.x_h, B.H.top
    for z in ([(B.zs + B.T.t + zt(x)) / 2] if zt(x) - B.zs - B.T.t >= 8 else []) + [(B.zs + B.H.bot(x)) / 2]:
        B.side.mark(geo.rect(B.u(x - 42), z - 2, B.u(x - 14), z + 2), True)
    # --- avisos
    if abs(B.z["dz"]) > 3:
        warn("info", f"El ala va {abs(B.z['dz']):.0f} mm más {'arriba' if B.z['dz'] > 0 else 'abajo'} que en el dibujo, para quedar a ras del cuerpo.")
    if B.X0 >= 5:
        warn("info", f"En balsa el morro va {geo.num(round(B.X0 / 10, 1))} cm más corto, para que equilibre sin añadir peso.")
    if not G:
        warn("info", "Sin tren: aterriza en hierba.")
        ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 1, "text": "Cinta con fibra para reforzar la panza"})
    w, h = B.gate
    if w < E["batt"]["w"] + 4 or h < E["batt"]["h"] + 2:
        warn("warn", f"Por la cuaderna del ala pasa una batería de hasta {w - 2:.0f} × {h - 1:.0f} mm: escoge una más plana.")
    hw = lambda n, s, kind="hardware": ctx["buy"].append({"kind": kind, "mat": None, "t": None, "size": None, "qty": n, "text": s})
    if B.motor:
        hw(4, "4 tornillos M3 con tuerca de garra para el motor")
    hw(1, "1 correa de velcro para la batería")
    hw(1, "Cola blanca para madera", "glue")
    hw(1, "Epoxi de 30 minutos", "glue")
    hw(1, "Pegamento de cianoacrilato", "glue")
    c, ln = B.S.cr, E["batt"]["len"]
    H = B.H
    info = {"X0": B.X0, "X1": B.X1, "x_h": B.x_h, "zs": B.zs, "ts": B.ts, "hinge_x": B.T.xh, "firewall": (B.xf, B.xk),
            "formers": [{k: f[k] for k in ("id", "x", "t", "kind")} for f in B.formers], "trays": {"battery": [B.xk, B.xm], "phi": math.degrees(B.phi), "z": B.tray_z, "servo": B.servo},
            "battery": (B.X0 + 15 + ln / 2, B.xa + 0.60 * c - ln / 2), "gate": B.gate, "servo_x": B.servo["x"], "esc_x": B.xa - 10.0, "bolt_x": B.bolt, "plate_z": B.plate_z,
            "hatch": B.hatch_at, "t_ply": B.tp, "x_last": B.xz, "half": H.half, "inner": H.inner, "ztop": H.top, "zbot": H.bot, "lon": lambda x: B.lon("seat", x) and B.ln, "seat": B.seat,
            "doublers": [(k["x0"], k["x1"]) for k in B.D], "deck_area": B_area(H), "_side": B.side, "_hull": H}
    return B.parts, B.sticks, B.J, info


def B_area(H):
    """Superficie de fuera del cuerpo (mm²): dos laterales, techo y piso. Para la lámina."""
    g = np.linspace(H.X0, H.X1, 80)
    return float(2 * np.trapezoid(H.top(g) - H.bot(g), g) + 4 * np.trapezoid(H.half(g), g))
