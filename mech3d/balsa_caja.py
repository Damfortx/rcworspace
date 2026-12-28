"""BALSA: la caja del cuerpo para todo lo que no es «un ala apoyada, motor en el morro y cola de chapa» (docs/avion/specs/balsa_todos.md §1.2). Encargo B.

Es la misma caja de `balsa_body` (laterales, cuadernas con lengüetas, listones, bandejas, techo, piso y tapa), con otra manera de repartirla:
- las alas que se apoyan llevan cada una su asiento (`Asiento`), arriba o abajo, las que hagan falta: tándem, alita del parasol, delta que llega hasta la cola;
- las que atraviesan el cuerpo (media, en flecha) van en un tubo: el lateral sigue entero y lleva sus agujeros y, por dentro, un cofre de contrachapado
  entre dos cuadernas, que recibe la fuerza;
- el motor puede ir detrás (cortafuegos de cola); la cola dice dónde acaba el cuerpo y dónde se apoya (`needs`).
Sólo biblioteca estándar y numpy.
"""
import math

import numpy as np

from mech3d import balsa_body as bb, balsa_calc as bc, balsa_geo as geo, balsa_tail as bt, foam_v3 as v3
from mech3d.balsa_body import CLEAR, EDGE, LIP, SEAT, SERVO, TAB, WIDE, Across, Hull, WingZ, thin

R = geo.RULES
ROUND = 5.0                                                     # aire entre el tubo del ala y la cuaderna de al lado
PLAY = 0.2                                                      # holgura del tubo y del pasador en sus agujeros
BLEND = 60.0                                                    # en cuánto vuelve el cuerpo a su ancho después del ala
FAR = 1e9
STEEP = 0.13                                                    # lo más que se cierran los costados hacia el morro y la cola (mm por mm)


def inner(P, p, m=1.5):
    """Los trozos del contorno cerrado P que caen dentro de la pieza p, a más de `m` de sus bordes y agujeros: lo que se puede grabar."""
    if len(P) < 4:
        return []
    P = np.vstack([P, P[:1]])
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    t = np.arange(0, L[-1], 1.0)
    Q = np.c_[np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])]

    def far(C):
        a, d = np.asarray(C), np.roll(C, -1, 0) - C
        k = np.clip(((Q[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
        return np.hypot(*np.moveaxis(a + k[..., None] * d - Q[:, None], 2, 0)).min(1) > m
    ok = geo.inside(Q, p.out) & far(p.out)
    for h in p.holes:
        ok &= ~geo.inside(Q, h) & far(h)
    out = [q for q in np.split(np.arange(len(Q)), np.where(np.diff(ok.astype(int)) != 0)[0] + 1) if ok[q[0]] and len(q) > 6]
    return [geo.simplify(Q[q], 0.05) for q in out]


class Perfil:
    """El cuerpo del diseño, con el ancho cambiado en algunos tramos: [(X0, X1, medio ancho)] recto ahí y suave alrededor. `least`: [(X0, X1, a, b)] mínimos;
    `hold`: [(X0, X1, z abajo, z arriba)] lo que tiene que quedar dentro del cuerpo de alto."""

    def __init__(self, F, zones=(), least=(), hold=()):
        self.F, self.zones, self.least, self.hold = F, list(zones), list(least), list(hold)
        self.Ln, self.nose, self.xte, self._t = F.Ln, F.nose, getattr(F, "xte", F.Ln), None

    def __call__(self, x):
        """(medio ancho, techo, piso) en X."""
        x = float(x)
        q = min(max(x, 0.0), self.Ln)
        seen = self.F.__dict__.setdefault("_medido", {})        # (el mismo cuerpo se mide muchas veces: una por cada morro que se prueba)
        if q not in seen:
            seen[q] = (*map(float, self.F.ab(q)), float(self.F.zc(q)))
        a, B, zc = seen[q]
        near = lambda x0, x1, d: (lambda k: k * k * (3 - 2 * k))(min(max(1 - max(x0 - x, x - x1, 0.0) / max(BLEND, 11.5 * abs(d)), 0.0), 1.0))
        for x0, x1, a0, b0 in self.least:
            a, B = max(a, a + (a0 - a) * near(x0, x1, a0 - a)), max(B, B + (b0 - B) * near(x0, x1, b0 - B))
        for x0, x1, y in self.zones:
            a += (y - a) * near(x0, x1, y - a)
        top, bot = zc + B, zc - B
        for x0, x1, z0, z1 in self.hold:
            top, bot = max(top, top + (z1 - top) * near(x0, x1, z1 - top)), min(bot, bot + (z0 - bot) * near(x0, x1, z0 - bot))
        return a, top, bot

    def table(self):
        """Todo de 2 en 2 mm, con los costados sin cerrarse de golpe hacia las puntas: con más cuesta, las lengüetas bailan en sus ranuras."""
        if self._t is None:
            g = np.unique(np.r_[np.arange(0, self.Ln, 2.0), self.Ln])
            V = np.array([self(x) for x in g])
            a = V[:, 0].copy()
            for i in range(1, len(g)):
                a[i] = max(a[i], a[i - 1] - STEEP * (g[i] - g[i - 1]))
            for i in range(len(g) - 2, -1, -1):
                a[i] = max(a[i], a[i + 1] - STEEP * (g[i + 1] - g[i]))
            for x0, x1, y in self.zones:                        # donde se pega un ala manda el ala, y el cuerpo llega a su ancho poco a poco
                away = np.maximum(np.maximum(x0 - g, g - x1), 0.0)
                a = np.where(away <= 0, y, np.minimum(a, y + 0.15 * away))
            self._t = (g, a, V[:, 1], V[:, 2])
        return self._t

    def ab(self, x):
        g, a, top, bot = self.table()
        return float(np.interp(x, g, a)), float(np.interp(x, g, top) - np.interp(x, g, bot)) / 2

    def zc(self, x):
        g, _, top, bot = self.table()
        return float(np.interp(x, g, top) + np.interp(x, g, bot)) / 2


class Asiento:
    """Un ala que se apoya en el cuerpo. Lo mismo que `Body` guarda de la suya: `Caja.use()` se lo pone cuando toca."""

    def __init__(self, c, S, H, ts, tp):
        self.key, self.wi, self.z, self.S = c.key, c.info, c.z, S
        self.high, self.xa, self.xb = c.info["mode"] == "alta", S.x0, S.x0 + S.cr
        self.x2, self.x3 = self.xa - 1 - tp, self.xb + 1.5
        W = self.W = c.info.get("face") or WingZ(c.z, S)
        self.wx = self.xa + S.cr * (1 - np.cos(np.linspace(0, np.pi, 81))) / 2
        g = np.r_[self.xa - 8, self.wx, self.xb + 8]
        y = H.half(g) - ts / 2                                  # (la misma curva de Body.__init__: la cara del ala en el medio del grosor del lateral)
        Y = np.linspace(y.min(), y.max() + 1e-3, 4)
        Zs = np.array([W(g, q, not self.high) for q in Y])
        k = np.clip((y - Y[0]) / (Y[1] - Y[0]), 0, 2.999)
        i = k.astype(int)
        z = Zs[i, np.arange(len(g))] * (1 - k + i) + Zs[i + 1, np.arange(len(g))] * (k - i) + (-SEAT if self.high else SEAT)
        self.seat_z = lambda x: np.interp(x, g, z)
        self.tongue = bb.tongue(c.z, S, c.info)
        q = (c.info.get("bolts") or [{}])[0]
        self.bolt, self.bolt_y = float(q.get("X") or bb.bolt_x(c.z, S)), abs(float(q.get("Y") or c.z["yc"] / 2))


class Caja(bb.Body):
    curvy, xs_min, airway = True, 0.0, False                    # airway: por encima de la batería pasa el aire de una turbina, así que va lo más abajo posible
    KEYS = ("wi", "z", "S", "high", "xa", "xb", "x2", "x3", "W", "wx", "seat_z", "tongue", "bolt", "bolt_y")

    def __init__(self, d, b, SS, F, ctx):
        from mech3d import balsa_mass
        kit = self.kit = ctx["kit"]
        self.d, self.b, self.ctx, self.SS, self.F0 = d, b, ctx, SS, F
        self.E = E = balsa_mass.elec(d, ctx.get("raw"))
        eng, span = kit.t["engine"], d["wing"]["span"]
        self.motor, self.rear = E["P"] > 0 and eng == "nose", E["P"] > 0 and eng == "pusher"
        self.ss = 2 if span < 1000 else 3
        self.ts, self.td, self.tp, self.tb = geo.t_real(b, "balsa", self.ss), geo.t_real(b, "balsa", 2), geo.t_real(b, "ply", 3), geo.t_real(b, "birch", 3)
        self.ln = 5.0 if b["units"] == "mm" else 4.8
        self.dbl = geo.t_real(b, "balsa", 3) if span > 1200 else 0.0
        self.nf = 2 if d["mass"]["target_g"] > 1000 else 1
        self.X0 = float(ctx.get("X0") or 0.0)
        self.parts, self.sticks, self.J, self.D, self.formers, self.lons = [], [], [], [], [], []
        # --- alas: las que se apoyan y las que atraviesan
        self.tubes, self.across, seated, zones, least = [], [], [], [], []
        for c in kit.wings:
            u = c.info.get("union") or {}
            k = u.get("kind") or ("asiento" if (c.info.get("tongue") or {}).get("part") is not None else None)
            S, q = SS[c.key], (c.z or {}).get("paso")
            if q:                                               # una alita de una pieza que atraviesa los laterales por una ranura
                self.across.append((float(q[0]) - 2, float(q[1]) + 2, float(c.z["z"]) - 2, float(c.z["z"]) + float(c.z.get("t", 5.0)) + 2))
            if k in ("aire", "cabana"):                         # las placas de la cabaña van pegadas a los laterales: ahí, rectos
                x = np.linspace(S.x0 - 6, S.x0 + S.cr + 6, 25)
                least.append((float(x[0]), float(x[-1]), max(float(F.ab(min(max(q_, 0.0), F.Ln))[0]) for q_ in x), 0.0))
            if k == "bayoneta":
                T, pin, sc = u["tubo"], u.get("pin"), u.get("tornillo")
                self.tubes.append({"c": c, "S": S, "x": float(T["x"]), "z": float(T["z"]), "d": float(T["d"]), "pin": pin, "sc": sc, "cable": u.get("cable"), "y": float(u["y"]), "raiz": u.get("raiz") or [],
                                   "xa": S.x0, "xb": S.x0 + S.cr})
                zones.append((S.x0 - 6, S.x0 + S.cr + 6, float(u["y"])))
            elif k == "asiento":
                seated.append((c, S))
                q = (c.info.get("bolts") or [{}])[0]
                if q.get("X"):                                  # los tornillos caben entre los laterales
                    y = abs(float(q["Y"])) + 6.0 + self.ts + self.dbl
                    if float(F.ab(q["X"])[0]) < y - 0.5:
                        least.append((q["X"] - 12, q["X"] + 12, y, 0.0))
                        ctx["warn"]("info", f"El cuerpo va {geo.num(round(2 * (y - float(F.ab(q['X'])[0]))))} mm más ancho bajo el ala que en el dibujo, para que quepan los tornillos.")
        self.vigas = kit.one("body").z.get("vigas") if kit.t["booms"] else None
        if self.vigas is not None:
            self.vigas.kit = kit
            S = SS["wing"]
            self.tubes.append(self.vigas.place(S.x0 + S.cr + 1.5 + self.tp))
        fw = d["fuselage"]["firewall"]
        self.bolt_ac = a, c = tuple(float(q) / 2 for q in str(fw["pattern"]).split("x"))
        if self.rear:
            least.append((F.Ln - 14, F.Ln + 60, a + 3.8 + self.ts + CLEAR, c + 3.8 + self.td + CLEAR))
        hold = [(x - w - 8, x + w + 8, z - w - 8 - self.td, z + w + 8 + self.td) for t in self.tubes for x, z, w in self.bores(t)]
        self.prepare(least, hold)
        self.P = P = Perfil(self.shape(F), zones, least, hold)
        # --- dónde acaba y dónde se apoya la cola
        self.need, self.T = self.tail_needs(P), None
        self.X1 = float(self.need.get("X1") or F.Ln)
        if self.vigas is not None and self.rear:                # detrás del ala tienen que caber el tubo de través y el cortafuegos
            v = self.vigas
            self.X1 = max(self.X1, v.xc + v.cross[0] / 2 + ROUND + self.nf * self.tb + LIP + 1.0)
        rb = self.need.get("rebaje")
        self.step = rb is not None
        nose = min([s.x0 for _, s in seated] + [t["xa"] for t in self.tubes] + [0.45 * F.Ln])
        self.H = H = Hull(P, self.ts, self.td, self.X0, self.X1, 0.0 if self.motor else nose)
        self.x_h = float(rb["x0"]) if rb else self.X1
        self.xz = self.X1 - EDGE - self.tp if not self.rear else self.X1 - LIP - self.nf * self.tb       # última cuaderna, o cara de delante del cortafuegos de atrás
        self.zs = min(max(float(rb["z"]), self.least_zs(self.x_h)), float(H.top(H.grid(self.x_h, self.X1)).min())) if rb else float(H.top(self.X1))
        self.xf = self.X0 + LIP
        self.xk = self.xf + self.nf * self.tb
        self.seats = sorted((Asiento(c, S, H, self.ts, self.tp) for c, S in seated), key=lambda s: s.xa)
        self.use(None)

    def shape(self, F):
        """El cuerpo del que sale la caja (un casco le sube el piso)."""
        return F

    def prepare(self, least, hold):
        """Otros mínimos del cuerpo (una turbina)."""

    def least_zs(self, x0):
        return -FAR

    # ------------------------------------------------------------------ lo que cambia de un ala a otra
    def use(self, s):
        """Pone como «el ala» de las funciones de Body el asiento s; con None no hay ala: el cuerpo sigue entero."""
        if s is None:
            c = self.kit.wings[0]
            self.wi, self.z, self.S, self.high, self.W = c.info, c.z, self.SS["wing"], True, lambda X, y, up: np.full(np.shape(X), FAR if not up else -FAR)
            self.xa = self.xb = self.x2 = self.x3 = FAR
            self.wx, self.seat_z, self.tongue, self.bolt, self.bolt_y = np.array([]), lambda x: np.full(np.shape(x), FAR), (0.0, FAR), FAR, 0.0
        else:
            for k in self.KEYS:
                setattr(self, k, getattr(s, k))
        return s

    def at_seat(self, x):
        """El asiento donde cae la cuaderna x (su cara de delante), contando la de delante y la de detrás del ala."""
        return next((s for s in self.seats if s.x2 - 0.01 <= x <= s.x3 + 0.01), None)

    def tail_needs(self, F):
        kit, d = self.kit, self.d
        q = kit.call(kit.one("tail"), "needs", kit, kit.one("tail"), self.b)
        if q is not None:
            return q
        if kit.t["tail"] != "conventional":
            return {}
        T = self.T = bt.Lines(d, self.SS, self.b)               # la cuenta de siempre (Body.__init__)
        zs = T.h.z0
        for _ in range(3):
            X1 = min(T.xh, T.v_hinge(zs + T.t + bt.LIFT)) - 3
            zs = max(T.h.z0, float(F.zc(X1)) - max(float(F.ab(X1)[1]), 10.0) + 10.0)
        return {"X1": X1, "rebaje": {"x0": T.x_h, "z": zs}}

    def gaps(self, up):
        return [(s.x2, s.x3) for s in self.seats if s.high == up]

    def dbl_at(self, x):
        return next((k["w"] for k in self.D if k["x0"] - 5.0 <= x <= k["x1"] + 5.0), 0.0)

    # ------------------------------------------------------------------ lateral
    def make_side(self):
        H, g = self.H, self.H.grid
        u = lambda x: float(H.side.u(x))
        end = self.x_h if self.step else self.X1

        def edge(up, last):
            f, out, x = H.top if up else H.bot, [], self.X0
            for s in [s for s in self.seats if s.high == up]:
                xl, xr = s.xa - SEAT, min(s.xb + SEAT, last)
                xs = np.unique(np.r_[xl, s.wx[s.wx < xr], xr])
                z = np.minimum(s.seat_z(xs), f(xs)) if up else np.maximum(s.seat_z(xs), f(xs))
                k = thin(np.c_[xs, z], 0.03)
                s.seat = [(xs[i], z[i]) for i in k]
                out += [(u(q), f(q)) for q in g(x, xl)[:-1]] + [(u(xl), f(xl))] + [(u(q), v) for q, v in s.seat]
                x = xr
                if xr < last - 1:
                    out.append((u(xr), f(xr)))
            return out + [(u(q), f(q)) for q in g(x, last)[1:]] if x > self.X0 and x < last - 1 else out if x > self.X0 else [(u(q), f(q)) for q in g(x, last)]
        low, up = edge(False, self.X1), edge(True, end)
        if self.step:
            up += [(u(self.x_h), self.zs), (u(self.X1), self.zs)]
        how = "Haz uno derecho y uno izquierdo."
        if len(self.seats) == 1:
            how = ("El hueco de arriba" if self.seats[0].high else "El hueco de abajo") + " es el asiento del ala. " + how
        elif self.seats:
            how = "Los huecos grandes son los asientos de las alas. " + how
        elif self.tubes:
            how = "Los agujeros grandes son del tubo del ala. " + how
        p = geo.BPart("side", "Lateral", "side", "balsa", self.ss, self.b, geo.tidy(low + up[::-1]), qty=2, mirror=True, split="zig", where="A cada lado del cuerpo.", how=how)
        p.bend(H.side)
        if self.step:
            p.feat("tail", "edge", [(u(self.x_h), self.zs), (u(self.X1), self.zs)])
        self.side, self.u = p, u
        self.parts.append(p)
        for t in self.tubes:
            for x, z, r in self.bores(t):
                p.hole(self.bore(x, z, r, 0.0, geo.t_real(self.b, "balsa", self.ss)))
            Q = np.array([(u(x), z) for x, z in t["raiz"]]) if t["raiz"] else np.zeros((0, 2))
            for i in (int(np.argmin(Q[:, 0])), int(np.argmax(Q[:, 0]))) if len(Q) else ():       # dónde empiezan y acaban las alas: dos rayitas
                for q in inner([(Q[i, 0] - 5, Q[i, 1]), (Q[i, 0] + 5, Q[i, 1]), (Q[i, 0] + 5, Q[i, 1] + 0.01), (Q[i, 0] - 5, Q[i, 1] + 0.01)], p):
                    p.mark(q[[0, -1]])

    def bore(self, x, z, r, w0, w1):
        """Agujero para una varilla a escuadra con el avión en una pared de w0 a w1 (curva H.side): donde la pared va en cuesta, un ojal que la deja pasar."""
        m = self.H.side
        u = [float(m.u(x - w * float(np.interp(m.u(x), m.s, m.nx)))) for w in (w0, w1)]
        d = abs(u[1] - u[0])
        return geo.circle(self.u(x), z, r) if d < 0.05 else geo.oval(z, sum(u) / 2, 2 * r, 2 * r + d)[:, ::-1]

    @staticmethod
    def bores(t):
        """Agujeros (X, Z, radio) del lateral y del cofre para un ala con tubo: el tubo, el pasador y el tornillo."""
        out = [(t["x"], t["z"], (t["d"] + PLAY) / 2)]
        if t["pin"]:
            out.append((float(t["pin"]["x"]), float(t["pin"]["z"]), (float(t["pin"]["d"]) + PLAY) / 2))
        if t["sc"]:
            out.append((float(t["sc"]["x"]), float(t["sc"]["z"]), R["bolt_d"] / 2))
        if t["cable"]:
            out.append((float(t["cable"]["x"]), float(t["cable"]["z"]), float(t["cable"]["d"]) / 2))
        return out

    # ------------------------------------------------------------------ reparto de cuadernas
    def layout(self):
        """Bandejas y cuadernas obligadas: hasta dónde llega la batería (xm), dónde van los servos (sv) y las cuadernas del tubo de cada ala."""
        from mech3d import balsa_mass
        t, E = self.tp, self.E
        fix, self.mode = [], {}
        for s in self.seats:
            fix += [s.x2] + ([s.x3] if s.x3 < self.xz - 12 else [])
        for q in self.tubes:                                    # los cofres: cada grupo de agujeros, entre dos cuadernas
            Z = []
            for x, _, r in sorted(self.bores(q)):
                if Z and x - r - Z[-1][1] < 45:
                    Z[-1][1] = max(Z[-1][1], x + r)
                else:
                    Z.append([x - r, x + r])
            q["zones"] = [(max(a - ROUND - t, self.xk + 6), e + ROUND) for a, e in Z]
            q["t0"], q["te"] = next((a, e) for a, e in q["zones"] if a < q["x"] < e)
            fix += [v for z in q["zones"] for v in z]
        first = next(iter(sorted([*((s.xa, s, None) for s in self.seats), *((q["xa"], None, q) for q in self.tubes if not q.get("aux"))], key=lambda q: q[0])), None)
        sv = SERVO["big" if self.d["mass"]["target_g"] > 1500 else "small"]
        self.n_sv = self.servos()
        at = first[1].xb if first and first[1] else first[2]["te"] + 45 if first else 0.5 * self.X1
        self.row = self.n_sv > 1 and float(self.H.inner(at)) - self.dbl < sv[1] + 3.5      # no caben uno al lado del otro: en fila
        self.want = wanted(self.kit, self.b, self.ctx)
        room = sv[2] * (2 if self.row else 1) + (8.0 if self.row else 5.0) if self.n_sv else 32.0
        self.sv_len = room + t
        mid = self.plan_power()                                 # (motor detrás o turbina: la batería va delante del ala)
        if first is None:
            self.xm = 0.5 * self.X1
            self.sv = (self.xm, self.xm + room + t)
        elif first[1] is not None:
            s = first[1]
            self.xm = s.xa + 0.605 * min(s.S.cr, 300.0)
            self.sv = (self.xm, s.x3 if s.x3 - self.xm < 2.6 * room and s.x3 < self.xz - 12 else self.xm + room + t)
        else:
            q = first[2]
            self.xm = q["te"]
            far = balsa_mass.cg_target(self.d) + E["batt"]["len"] + 40.0      # más atrás no hace falta que llegue
            if far + room + t < q["t0"]:
                self.xm = next((a for a, e in q["zones"] if a - t < far < e + t), far)
            self.sv = (self.xm, self.xm + room + t)
            over = [k for k in ("bajo", "sobre") if self.fits(q, k)] if not mid and self.sv[1] < self.xz - 10 else []
            if over:
                self.mode[id(q)] = over[0]
            else:                                               # no pasa ni por encima ni por debajo: batería y servos, delante del tubo
                stop, split = q["t0"], None
                if q["zones"][0][0] < stop - 1:                 # con el pasador delante del tubo: por encima del pasador o, si tampoco, antes de él
                    self.xm = stop - room - t
                    self.mode[id(q)] = "sobre"
                    self.hatch_hi = self.xm
                    self.start()                                # (con el morro en punta, la bandeja no empieza en la punta)
                    self.set_tray()
                    g = np.linspace(self.xs0, self.xm, 60)
                    if self.airway or not (np.asarray(self.tray_z(g)) + t + E["batt"]["h"] + 2 <= self.H.top_in(g)).all():
                        self.mode.pop(id(q))
                        self.set_tray()
                        a, e = q["zones"][0]
                        pin, L = [k for k in self.obstacles(q) if k[1] < q["t0"]], E["batt"]["len"]
                        z = lambda x: float(self.tray_z(x))
                        want = min(self.want if self.want is not None else a - L, self.xm - L / 2 - 4)
                        flat = all(z((u + v) / 2) + t + 0.6 < z0 or z((u + v) / 2) > z1 + 0.6 for u, v, z0, z1 in pin)      # la bandeja, sin tocarlo
                        under = all(z((u + v) / 2) + t + E["batt"]["h"] + 0.8 <= z0 for u, v, z0, _ in pin)
                        if under or flat and (want + L / 2 + 6 < a or want - L / 2 - 6 > e):
                            pass                                # la batería cabe por debajo del pasador, o cae a un lado
                        elif want > (a + e) / 2 and self.xm - e - t > L + 14:
                            self.xs_min = e + t                 # entre el pasador y el tubo
                        elif a - t > self.xk + L + 20 and want > a - L / 2 - room and q["t0"] - e >= self.sv_len - 1:
                            stop, split = a, (a, (e, q["t0"]))      # la batería, hasta el pasador; los servos, entre él y el tubo
                        elif a - room - t > self.xk + L + 20:
                            stop = a
                        elif self.xm - e - t > L + 14:
                            self.xs_min = e + t
                self.xm, self.sv = split or (stop - room - t, (stop - room - t, stop))
        back = None if self.want is None or mid else self.want + E["batt"]["len"] / 2 + 40.0
        if back and self.motor and first:                       # si equilibra con la batería más atrás, mejor que cortar el morro: hasta donde acaba el ala
            behind = next((s for s in self.seats if first[1] and s.xa > first[1].xb), None)      # (en un tándem, hasta cerca del ala de atrás)
            if behind is None or back < first[1].x3 + 25:
                back = min(back, first[1].x3 if first[1] else first[2]["xb"] + 20)
                back = first[1].x3 if first[1] and back > first[1].x3 - 45 else back
            else:
                back = min(back, behind.x2 - room - 30)
        if back and back > self.xm + 15 and (first is None or first[1] is not None or self.mode):
            self.xm = min(back, 0.87 * self.xz - room, (self.x_h if self.step else FAR) - room - 20)
            self.sv = (self.xm, self.xm + room + t)
        g = np.arange(self.xk, self.xm, 2.0)                    # la bandeja, sólo donde cabe la batería entre las patas de las cuadernas
        B = E["batt"]
        slim = lambda w: self.H.inner(g) - self.dbl - self.leg >= w / 2 + 0.5
        reach = lambda ok: float(g[len(ok) - 1 - int(np.argmax(ok[::-1]))]) if ok.any() else self.xk
        if len(g) and self.want is not None and self.want + B["len"] / 2 > reach(slim(B["w"])) - 5 and not slim(B["w"])[-1]:
            self.leg = 5.5                                      # hace falta llegar más atrás: patas más finas
        run = lambda q: 2 * max((len(k) for k in "".join("x" if v else " " for v in q).split()), default=0)      # mm seguidos donde pasa
        if len(g) and self.leg > 5.5 and run(slim(B["w"])) < B["len"] + 6:
            self.leg = 5.5                                      # cuerpo estrecho: patas más finas
        ok = slim(B["w"])
        side = slim(B["h"]) & (self.H.top_in(g) - self.H.bot(g) >= 12 + self.tp + B["w"])
        if len(g) and not ok[-1] and B["h"] < B["w"] and self.want is not None and self.want + B["len"] / 2 > reach(ok) - 5 and reach(side) > reach(ok) + 15:
            self.E = E = dict(E, batt=dict(B, w=B["h"], h=B["w"]))      # más atrás el cuerpo es estrecho: la batería, de canto
            self.ctx["warn"]("info", "La batería va de canto: ahí el cuerpo es estrecho.")
            B, ok = E["batt"], side
        if ok.any() and not ok[-1]:
            self.xm = max(reach(ok), min(self.xm, float(g[int(np.argmax(ok))]) + B["len"] + 45))
            if self.xm < self.sv[0] - room - 40:                # los servos, justo detrás de la batería, si no pisan el ala
                s0 = next((s.x2 for s in self.seats if s.x2 < self.xm + room + 2 * t < s.x3 + 40), None)
                self.sv = (self.xm, self.xm + room + t) if s0 is None else self.sv
        if self.sv[1] > self.xz - 12:
            self.sv = (self.sv[0], self.xz)
        past = [s for s in self.seats if s.high and self.want is not None and s.xb < min(self.want, self.xm - 60)]      # la batería va detrás de un ala alta: la tapa, entre esa ala y la siguiente
        self.hatch_hi = min([self.xm] + [s.x2 for s in self.seats if s.high and s not in past])
        self.start()
        if past:
            self.hatch_lo = max(self.hatch_lo, max(s.xb for s in past) + 10.0)
        fix += [self.xm, self.sv[1]] + ([self.xs0 - t] if self.xs0 > self.xk + 1 else [])
        return fix

    def more_frames(self):
        return []

    def start(self):
        """Dónde empieza la bandeja: con el morro en punta, donde ya cabe la batería. La tapa, donde el techo es ancho para sus imanes."""
        H, B, x = self.H, self.E["batt"], np.arange(self.xk, self.xm - 30, 1.0)
        self.xs0 = self.xk
        if not len(x):
            return
        if not self.motor:
            ok = (H.top_in(x) - H.bot(x) >= 10 + self.tp + min(B["h"], 24)) & (H.inner(x) >= B["w"] / 2 + 1.5)
            flat = ok & (np.abs(H.half(x + 8) - H.half(x - 1)) / 9 <= 0.145)      # y mejor donde el morro ya no se cierra tanto: ahí las lengüetas no bailan
            if flat.any() and (self.want is None or x[int(np.argmax(flat))] < self.want - B["len"] / 2 - 6):
                ok = flat
            if ok.any() and not ok[0]:
                self.xs0 = max(float(x[int(np.argmax(ok))]), self.xk + 9 + self.tp)
        L = B["len"]                                            # y no más larga de lo que hace falta: pesa
        if self.want is not None:
            x0 = min(max(self.want - L / 2 - 60 - 1.3 * self.X0, self.xs0), self.xm - L - 90)
            self.xs0 = x0 if x0 > self.xs0 + 30 else self.xs0
        self.xs0 = max(self.xs0, self.xs_min)
        ok = H.inner(x) - self.ln >= 12.8
        i = int(np.argmax(ok))
        j = i + int(np.argmin(np.r_[ok[i:], False]))
        self.hatch_lo = max(float(x[i]) + 8, self.xs0 + 9.0 if self.xs0 > self.xk else 0.0) if ok.any() else 1e6
        self.hatch_hi = min(self.hatch_hi, float(x[min(j, len(x) - 1)]) + 2 if j < len(x) else 1e6)

    def servos(self):
        """Servos de la cola que van en el cuerpo: en T o en cruz el del elevador va dentro de la deriva."""
        d, t = self.d, self.kit.t["tail"]
        n = sum(bool(k in self.SS and d[k]["on"] and d[k][c]["on"]) for k, c in (("htail", "elevator"), ("vtail", "rudder")))
        if self.kit.t["booms"]:
            return 0                                            # (con vigas, los servos de la cola van en la propia cola)
        return 2 if t in ("v", "inv_v") else min(n, 1) if t in ("t", "cruciform") else n

    def plan_power(self):
        return self.rear

    def obstacles(self, q):
        """Lo que cruza el cuerpo de lado a lado: (X0, X1, Z0, Z1) del tubo y del pasador."""
        out = [(q["x"] - q["d"] / 2, q["x"] + q["d"] / 2, q["z"] - q["d"] / 2, q["z"] + q["d"] / 2)]
        if q["pin"]:
            p = q["pin"]
            out.append((p["x"] - p["d"] / 2, p["x"] + p["d"] / 2, p["z"] - p["d"] / 2, p["z"] + p["d"] / 2))
        return out

    def fits(self, q, how):
        """¿Pasa la batería por debajo o por encima del tubo de esa ala?"""
        self.mode[id(q)], h = how, self.E["batt"]["h"] + 2.0
        self.set_tray()
        g = np.linspace(self.xs0 or self.xk, self.xm, 60)
        top = np.asarray(self.tray_z(g)) + self.tp
        ok = bool((top + h <= self.H.top_in(g)).all()) if how == "sobre" else all(float(np.max(self.tray_z(np.array([a, e])))) + self.tp + h <= z0 - 0.5 for a, e, z0, _ in self.obstacles(q))
        self.mode.pop(id(q))
        return ok

    def floor_at(self, g, lb):
        for s in self.seats:
            if not s.high and s.xa < self.xm:
                self.use(s)
                lb = super().floor_at(g, lb)
                if self.xm > s.bolt - 12:                       # por encima de la placa de los tornillos y de sus tuercas
                    x, k = np.linspace(s.bolt - 10, s.bolt + 10, 9), np.abs(g - s.bolt) < 14
                    top = max(float(s.W(x, 0.0, True).max()), float(s.W(x, self.H.inner(s.bolt) - self.dbl, True).max()), float(s.seat_z(x).max()) + 2.0) + 1.0 + self.tb
                    lb[k] = np.maximum(lb[k], top + 3.5)
        self.use(None)
        for q in self.tubes:
            if self.mode.get(id(q)) == "sobre":
                for a, e, _, z1 in self.obstacles(q):
                    k = (g >= a - 6) & (g <= e + 6)
                    lb[k] = np.maximum(lb[k], z1 + 1.5)
        return lb

    def plan(self, gear):
        """Dónde van las cuadernas (cara de delante) y de qué clase es cada una (`kinds`)."""
        t = self.tp
        fix = self.layout()
        if self.step and self.x_h - EDGE - t > self.sv[1] + 20:
            fix.append(self.x_h - EDGE - t)
        fix += [self.xz, *(x for x in self.more_frames())] + [float(x) - t / 2 for x in self.need.get("cuadernas") or [] if self.xk + 20 < x < self.xz - 6]
        fix = self.merge(fix)
        if self.xs0 > self.xk + 1:                              # la bandeja empieza en la cuaderna que quedó
            self.xs0 = min((x for x in fix if x < self.xm - 40), key=lambda x: abs(x + t - self.xs0), default=self.xs0 - t) + t
            q = next((s.x2 for s in self.seats if self.xs0 - 1 < s.x2 <= self.xs0 + 20), None)
            self.xs0 = q + t if q is not None else self.xs0     # con la cuaderna del ala justo detrás: empieza en ella
            self.hatch_lo = max(self.hatch_lo, self.xs0 + 9.0)
        for q in self.tubes:                                    # cada cofre, de cuaderna a cuaderna
            q["zones"] = [(max((x for x in fix if x <= a + 1), default=a), min((x for x in fix if x >= e - 1), default=e)) for a, e in q["zones"]]
        self.bays = []
        for x in gear:
            x, ends, was = max(x, self.xk + 28), [], list(fix)
            x = next((e + 24.0 for a, e, *_ in self.across if a - 5 < x + 20 and x - 20 < e + 5), x)      # (la rueda de morro, detrás de la alita)
            for q in (x - 20, x + 20):
                q = min(max(q, self.xk + 6), self.xz + t / 2)
                near = min(fix, key=lambda f: abs(f + t / 2 - q))
                if abs(near + t / 2 - q) > 14 or ends and near + t / 2 <= ends[0] + 1:
                    near = self.dodge(q - t / 2 if not ends else max(q, ends[0] + 30) - t / 2)
                    if self.sv[0] < near < self.sv[1] - 0.1 or any(abs(f - near) < 6 for f in fix):       # no en medio de la bandeja de los servos
                        near = min((f for f in fix if not ends or f + t / 2 > ends[0] + 18), key=lambda f: abs(f + t / 2 - q))
                    else:
                        fix.append(near)
                ends.append(near + t / 2)
            inside = sorted(f + t / 2 for f in fix if ends[0] + 1 < f + t / 2 < ends[1] - 1)
            if inside:                                          # la placa va de una cuaderna a la siguiente, sin otra en medio
                P = [ends[0], *inside, ends[1]]
                a, e = max(zip(P[:-1], P[1:]), key=lambda q: q[1] - q[0])
                if e - a < 28:
                    a = P[-2]
                    e = next((f + t / 2 for f in sorted(fix) if f + t / 2 >= a + 28), a + 34)
                    if e - a > 60:
                        e = self.dodge(a + 34 - t / 2) + t / 2
                        if self.sv[0] < e - t / 2 < self.sv[1] - 0.1:      # (nunca en medio de la bandeja de los servos)
                            e = self.sv[1] + t / 2
                        else:
                            fix.append(e - t / 2)
                ends = [a, e]
                fix = [f for f in fix if any(abs(f - q) < 0.01 for q in was) or any(abs(f + t / 2 - q) < 0.01 for q in ends)]      # sin las que ya no hacen falta
            self.bays.append(tuple(ends))
        self.hatch_hi = min(self.hatch_hi, self.xm)
        self.hatch_at = self._hatch_zone()
        if self.hatch_at is None and not self.seats and self.sv[1] > self.xm:      # ala ensartada en un tubo: quitarla no abre el cuerpo. La tapa, hasta encima de los servos
            hi, self.hatch_hi = self.hatch_hi, min(self.sv[1], self.x_h if self.step else FAR)
            self.hatch_at = self._hatch_zone()
            self.hatch_hi = hi if self.hatch_at is None else self.hatch_hi
        if self.hatch_at and self.want is not None:             # la tapa, encima de la batería: si no, habría que empujarla a ciegas por dentro del cuerpo
            L = self.E["batt"]["len"]
            far = lambda z: max(z[0] - (self.want + L / 2), (self.want - L / 2) - z[1], -15.0)
            hi, tries = self.hatch_hi, [self.hatch_at]
            for k in (120.0, 80.0, 45.0) if far(self.hatch_at) > 0 else ():
                self.hatch_hi = min(hi, self.want + L / 2 + k)
                z = self._hatch_zone()
                tries += [z] if z else []
            self.hatch_hi, self.hatch_at = hi, min(tries, key=lambda z: round((far(z) + 3.0 * max(L + 4.0 - (z[1] - z[0]), 0.0)) / 10.0))      # (y que la batería pase por ella)
        if self.hatch_at:
            for q in (self.hatch_at[0] - 10, self.hatch_at[1] + 10):
                q = self.dodge(q - t / 2) + t / 2
                if self.d["mass"]["target_g"] > 2000 and any(a - 2 < q < e + 2 for a, e in self.bays):
                    continue
                if self.xk + 25 < q < self.hatch_hi - 15 and min(abs(f + t / 2 - q) for f in fix) > 12:
                    fix.append(q - t / 2)
        for a, e, *_ in self.across:                            # y ninguna de las de relleno cae en medio
            fix += [x for x in (a - t - 1, e + 1) if self.xk + 9 < x and all(abs(x - q) > t + 6 for q in fix)]
        fix, xs, last = sorted(fix), [], self.xf + self.tb / 2 - t / 2
        for x in fix:
            n = max(1, math.ceil((x - last) / bb.BAY - 1e-6)) if not (abs(last - self.sv[0]) < 0.1 and abs(x - self.sv[1]) < 0.1) else 1
            mas = [self.dodge(last + (x - last) * k / n) for k in range(1, n)]
            xs += [q for q in mas if last + t + 2 < q < x - t - 2] + [x]        # (al apartarse de la alita, una de relleno podía caer encima de la siguiente)
            last = x
        self.fx = xs
        return xs

    def _hatch_zone(self):
        """La de siempre, pero sin acabar en un quiebro del techo (el parabrisas de una cabina), donde el apoyo de la tapa quedaría separado, ni con su lengüeta o su apoyo
        encima de una cuaderna cerrada: la de delante de un ala baja, por ejemplo."""
        f, t, shut = self.H.top_in, self.tp, [s.x2 for s in self.seats if not s.high]
        ends, best = (self.hatch_lo, self.hatch_hi), None
        cuts = [ends[0], *sorted(x for x in shut if ends[0] < x < ends[1]), ends[1]]
        for lo, hi in [ends] * (len(cuts) > 2) + [(a + (t + 9 if i else 0), e) for i, (a, e) in enumerate(zip(cuts[:-1], cuts[1:]))]:
            self.hatch_lo, self.hatch_hi = lo, hi
            for _ in range(8):
                z = super()._hatch_zone()
                if z is None:
                    break
                a, e = z
                k = (f(e) - f(a)) / (e - a)
                if max(abs(f(e + 9) - f(e) - 9 * k), abs(f(a - 8) - f(a) + 8 * k)) < 1.2:
                    if not any(q < x + t and x < v for x in shut for q, v in ((a - 8, a + 15), (e - 11, e + 10))) and (best is None or e - a > best[1] - best[0] + 15):
                        best = z
                    break
                self.hatch_hi = e
        self.hatch_lo, self.hatch_hi = ends
        return best

    def dodge(self, x):
        """Una cuaderna de relleno, corrida lo justo para no pisar los agujeros del tubo, del pasador, del tornillo o del cable."""
        no = [(q - w - 5.0 - self.tp, q + w + 5.0) for t in self.tubes for q, _, w in self.bores(t)] + [(s.bolt - 12.0 - self.tp, s.bolt + 12.0) for s in self.seats]
        no += [(a - self.tp - 0.5, e + 0.5) for a, e, *_ in self.across]
        g = np.arange(x - 60, x + 60.1, 0.5)
        ok = np.all([(g <= a) | (g >= e) for a, e in no], axis=0) if no else np.ones(len(g), bool)
        return float(g[ok][np.argmin(np.abs(g[ok] - x))]) if ok.any() else x

    def merge(self, fix):
        """Sin dos cuadernas pegadas: si caen a menos de 9 mm, se queda la que manda (la primera de la lista)."""
        out = []
        own = [v for s in self.seats for v in (s.x2, s.x3)] + [self.xz]
        for x in fix:
            x = x if x in own else self.dodge(x)
            if any(a - self.tp - 1 < x < e + 1 for a, e, *_ in self.across) and x < self.xz:      # la alita de delante cruza por aquí: la cuaderna, delante o detrás
                a, e = next((a, e) for a, e, *_ in self.across if a - self.tp - 1 < x < e + 1)
                x = a - self.tp - 1 if x - a < e - x and a - self.tp - 1 > self.xk + 9 else e + 1
            if self.xk + 8 < x <= self.xz + 0.01 and all(abs(x - q) > self.tp + 6 for q in out):
                out.append(x)
        if not any(abs(q - self.xz) < 0.01 for q in out):
            out = [q for q in out if abs(q - self.xz) > self.tp + 6] + [self.xz]
        for k in ("xm",):                                       # la bandeja acaba en la cuaderna que quedó
            v = getattr(self, k)
            setattr(self, k, min(out, key=lambda q: abs(q - v)))
        out = sorted(out)                                       # los servos, en el primer hueco entre cuadernas donde caben, desde donde tocaba
        need, want = self.sv_len, min(out, key=lambda q: abs(q - self.sv[0]))
        low = lambda a, e: any(a < q["x"] < e and float(self.H.top_in(q["x"]) - self.H.bot_in(q["x"])) < 74.0 for q in self.tubes)       # (con el tubo del ala por medio no caben)
        good = [(a, e) for a, e in zip(out[:-1], out[1:]) if e - a >= need - 1.0 and not low(a, e)]
        gaps = [q for q in good if q[0] >= want - 0.1]
        if not gaps:                                            # detrás no queda sitio: delante, y la bandeja de la batería acaba antes
            gaps = [q for q in good if self.xs0 + self.E["batt"]["len"] + 20 < q[0] < want][-1:]
            self.xm = gaps[0][0] if gaps else self.xm
        if gaps:
            a, e = gaps[0]
            if e - a > 1.7 * need:
                k = next((v for v in np.arange(a + need, e - 12.0, 0.5) if abs(self.dodge(v) - v) < 0.01), None)
                if k is not None:
                    e = float(k)
                    out = sorted([*out, e])
            self.sv = (a, e)
        else:
            self.sv = tuple(min(out, key=lambda q: abs(q - v)) for v in self.sv)
            if self.sv[1] - self.sv[0] < 20:
                i = max(out.index(self.sv[0]), 1)
                self.sv = (out[i - 1], out[i])
        return out

    def kind_at(self, x):
        s = self.at_seat(x)
        if x > self.xz - 0.01:
            return "solid"
        if s is not None and abs(x - s.x2) < 0.01:
            return "F2"
        if s is not None and x < s.x3 - 0.01:
            return "cap" if not s.high else "cup" if self.H.inner(x) >= self.leg + 4 else "frame"
        if self.H.inner(x) - self.dbl_at(x) < self.leg + 4:
            return "frame"                                      # (demasiado estrecho para una U)
        return "cup" if self.xs0 - 0.01 <= x < self.xm - 0.01 else "frame"

    def frames(self):
        """Todas las cuadernas menos el cortafuegos, cada una con el ala que le toca."""
        for i, x in enumerate(self.fx, start=2):
            k, s = self.kind_at(x), self.use(self.at_seat(x))
            w = {"F2": "Justo delante del ala.", "solid": "En la cola: cierra el cuerpo."}.get(k) or (
                "Justo detrás del ala." if s is not None and abs(x - s.x3) < 0.01 else "Debajo del ala." if s is not None and s.high else "Encima del ala." if s is not None else f"A {x / 10:.0f} cm del morro.")
            tray, xm = self.tray_z, self.xm
            if k in ("F2", "cap") and x > self.xm - 0.01:    # más atrás de la batería: sin bandeja que la atraviese
                z = float(self.H.bot_in(x)) + self.leg
                self.tray_z = lambda q, z=z: np.full(np.shape(q), z - self.tp)
            if self.rear and k == "solid":
                self.rear_firewall(f"former_{i}")
            else:
                self.make_former(f"former_{i}", f"Cuaderna {i}", x, k, where=w)
            self.tray_z, self.xm = tray, xm
        self.use(None)

    def make_former(self, pid, name, x, kind, *a, **k):
        x_h = self.x_h
        if not self.step:                                       # sin rebaje, la última cuaderna llega al techo como las demás
            self.x_h = FAR
        elif x < x_h < x + geo.t_real(self.b, a[0] if a else k.get("mat", "ply"), 3) + 0.3:
            self.x_h = x                                        # a caballo del escalón de la cola: hasta el asiento, no hasta el techo
        gate = getattr(self, "gate", None)
        p = super().make_former(pid, name, x, kind, *a, **k)
        if gate is not None:
            self.gate = gate
        self.x_h = x_h
        s = self.at_seat(x)
        if kind == "F2" and s is not None:
            s.crest = self.crest
        return p

    def make_firewall(self):
        super().make_firewall()
        if not self.motor:                                      # sin motor en el morro no es un cortafuegos: sólo cierra el cuerpo por delante
            for p in self.parts:
                if p.id in ("former_1", "former_1b"):
                    p.name = p.name_mirror = "Cuaderna de delante" + (", segunda capa" if p.id == "former_1b" else "")
                    if p.id == "former_1b":
                        p.where = "Pegada detrás de la de delante."

    def mount_holes(self, z, yi, z0, z1):
        """Agujeros de la bancada, del eje y del paso de cables en un cortafuegos."""
        a, c = self.bolt_ac
        four = ((1, 0), (-1, 0), (0, 1), (0, -1))
        sh = min(self.d["fuselage"]["firewall"]["shaft"] / 2, min(a, c) - 3.1)
        out = ([geo.circle(0, z, sh)] if sh > 0.5 else []) + [geo.circle(p * a, z + q * c, 1.6) for p, q in four]
        if a + 3.1 > yi or z + c + 3.1 > z1 or z - c - 3.1 < z0:
            self.ctx["warn"]("warn", "La bancada del motor no cabe entera en el cortafuegos: usa una más pequeña.")
        Y, Z = (q.ravel() for q in np.meshgrid(np.linspace(0, yi, 25), np.linspace(z0, z1, 60)))
        far = np.min([*(np.hypot(Y - p * a, Z - z - q * c) - 1.6 for p, q in four), np.hypot(Y, Z - z) - max(sh, 0.0), yi - np.abs(Y), z1 - Z, Z - z0, np.maximum(yi - np.abs(Y), np.minimum(Z - z0, z1 - Z)) - self.ln - 0.7], 0) - 4.0      # (ni en las esquinas, que son de los listones)
        for rad in (4.0, 3.0):                                  # el sitio más centrado y más bajo donde cabe
            k = np.where(far >= 2.6 + rad - 4.0)[0]
            if len(k):
                q = k[np.lexsort((Z[k], Y[k]))[0]]
                out.append(geo.circle(float(Y[q]), float(Z[q]), rad))
                break
        return out

    def rear_firewall(self, pid):
        """El cortafuegos de un motor que empuja: abedul, detrás del todo, con una segunda capa por delante si el avión pasa de 1 kg."""
        H, t, n = self.H, self.tb, self.nf
        x = self.X1 - LIP - t
        X = (x, x - t) if n > 1 else (x,)                       # (los agujeros, dentro de las dos capas)
        yi, z0, z1 = min(H.inner(v) for v in X), max(H.bot_in(v) for v in X) + 0.1, min(H.top_in(v) for v in X) - 0.1
        zm = min(max(float(self.F0.zc(self.F0.Ln)), z0 + self.bolt_ac[1] + 3.2), z1 - self.bolt_ac[1] - 3.2)
        holes = self.mount_holes(zm, yi, z0, z1)
        p = self.make_former(pid, "Cortafuegos", x, "solid", "birch", "Detrás del todo: aquí va el motor.", "Pégalo con epoxi, con un triángulo de balsa delante en cada lado y dos palillos por lateral.", holes)
        if n > 1:
            y, a, c = float(min(H.inner(x), H.inner(x - t))) - CLEAR, float(max(H.bot_in(x), H.bot_in(x - t))) + CLEAR, float(min(H.top_in(x), H.top_in(x - t))) - CLEAR
            m = self.ln + 0.6
            Q = [(-y + m, a), (y - m, a), (y - m, a + m), (y, a + m), (y, c - m), (y - m, c - m), (y - m, c), (-y + m, c), (-y + m, c - m), (-y, c - m), (-y, a + m), (-y + m, a + m)]
            k = geo.BPart(pid + "b", "Cortafuegos, segunda capa", "former", "birch", 3, self.b, Q, holes=holes, grain="free", where="Pegada delante del cortafuegos.",
                          how="Pega las dos capas con epoxi, con los agujeros a la vez.")
            k.put(geo.frame((x - t, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
            self.parts.append(k)
            self.J.append(geo.joint(k, k.feat("face", "face", k.out), p, p.feat("back", "face", k.out), "face", "epoxi"))
        self.rear_z, self.rear_x = zm, x

    # ------------------------------------------------------------------ refuerzo del lateral y cofre del tubo
    def doublers(self):
        """Por dentro del lateral, un paño por hueco entre cuadernas: de contrachapado en el cofre de un ala con tubo; de balsa con la veta de pie en los aviones de más de 1,2 m."""
        H, t = self.H, self.tp
        last = max([s.x3 for s in self.seats] + [e for q in self.tubes for _, e in q["zones"]] + [self.xm])
        ends = [self.xk] + [q for x in self.fx if x < min(last + 0.01, self.xz + 0.01) for q in (x, x + t)]
        n = 0
        last = max([s.x3 for s in self.seats] + [self.xm])       # hasta aquí llega el refuerzo de balsa
        first = 0.0 if self.motor else min([s.xa for s in self.seats] + [q["xa"] for q in self.tubes], default=0.0) - 90.0      # sin motor en el morro, ahí no hace falta: pesa
        for a, e in zip(ends[0::2], ends[1::2]):
            q = next((q for q in self.tubes if any(z0 - 0.1 <= a and e <= z1 + 0.1 for z0, z1 in q["zones"])), None)
            if e - a < 8 or not (q or self.dbl and first < e < last + 1):
                continue
            s = self.use(next((s for s in self.seats if s.x2 < (a + e) / 2 < s.x3), None))
            cut = [(a, e)]
            if not q and e - a > WIDE - 1:                      # hueco ancho: dos paños, con la junta lejos de la ranura de la placa del ala
                c, m = (a + e) / 2, TAB / 2 + 3.0
                if abs(c - self.bolt) < m:
                    c = min((self.bolt - m, self.bolt + m), key=lambda v: abs(v - (a + e) / 2))
                cut = [(a, c + 0.3), (c - 0.3, e)]
            for a, e in cut:
                n += 1
                lean = lambda x: (t if q else self.dbl) * abs(H.half(x + 1.5) - H.half(x - 1.5)) / 3      # con el lateral en cuesta, el paño, por dentro, se corre
                a, e = a + 0.3 + lean(a), e - 0.3 - lean(e)
                g = H.grid(a, e, np.linspace(a, e, 14))
                sec = lambda f, k: self.lon_at(k, g) * np.hypot(1.0, (f(g + 1.5) - f(g - 1.5)) / 3)
                lo, hi = H.bot_in(g) + sec(H.bot_in, "bot") + 0.3, H.top_in(g) - sec(H.top_in, "top") - 0.3
                if s is not None:
                    lo, hi = (lo, self.seat_z(g) - 0.5) if s.high else (self.seat_z(g) + 0.5, hi)
                if self.step and e > self.x_h - 0.5:            # bajo la cola: hasta su asiento
                    hi = np.minimum(hi, self.zs - max(self.lon_at("seat", [max(e - 1, self.x_h + 1)])[0], 0.0) - 0.3)
                if (hi - lo).min() < 6:
                    n -= 1
                    continue
                kl, kh = thin(np.c_[g, lo]), thin(np.c_[g, hi])
                Q = [(lo[k], self.u(g[k])) for k in kl] + [(hi[k], self.u(g[k])) for k in kh[::-1]]
                w = t if q else self.dbl
                p = Across(f"doubler_{n}", f"Cofre del tubo {n}" if q else f"Refuerzo del lateral {n}", "side", "ply" if q else "balsa", 3, self.b, geo.ccw(Q), qty=2, mirror=True,
                           split="no" if q else "butt", grain="free" if q else "strict", where="Por dentro del lateral, entre dos cuadernas.",
                           how="Con epoxi: recibe la fuerza del ala. Mete el tubo antes de que seque, para que los agujeros queden en línea." if q else "La veta va de pie, cruzada con la del lateral.").wrap(H.side, -w, 0.0)
                for x, z, r in self.bores(q) if q else ():
                    if a + r + 1 < x < e - r - 1:
                        p.hole(self.bore(x, z, r, -w, 0.0)[:, ::-1])
                f = p.feat("face", "face", p.out)
                self.J.append(geo.joint(p, f, self.side, self.side.feat(f"doubler_{n}", "face", p.out[:, ::-1]), "face", "epoxi" if q else "blanca"))
                self.parts.append(p)
                self.D.append({"part": p, "x0": a, "x1": e, "w": w, "mat": "ply" if q else "balsa"})
        self.use(None)

    def lon_at(self, key, g):
        return np.array([self.ln if any(k == key and a - 0.01 <= x <= c + 0.01 for k, a, c in self.lons) else 0.0 for x in np.atleast_1d(g)])

    # ------------------------------------------------------------------ bandejas
    def battery_trays(self, E):
        q = self.tp * abs(math.sin(self.phi)) + 0.05
        from mech3d.balsa_sheets import usable
        room = max(usable(self.b, "ply")) - 1.0
        stops = [f for f in self.formers if f["kind"] == "F2" and self.xs0 + 14 < f["x"] < self.xm]       # las cuadernas enteras: la bandeja va a trozos
        xs = [self.xs0 + 0.05] + [v for f in stops for v in (f["x"], f["x"] + f["t"])] + [self.xm]
        spans = [(a + q + 0.05, e - q) for a, e in zip(xs[0::2], xs[1::2])]
        cups = [f for f in self.formers if f["kind"] in ("cup", "cap")]
        i = 0
        while i < len(spans):                                   # no cabe en la máquina: se parte donde hay una cuaderna que apoya las dos puntas
            a, e = spans[i]
            f = min((f for f in cups if a + 30 < f["x"] < e - 30 and e - f["x"] - f["t"] <= room), key=lambda f: f["x"], default=None) if e - a > room else None
            if f is not None:
                spans[i:i + 1] = [(a, f["x"] - q), (f["x"] + f["t"] + q, e)]
            i += 1 if f is None or spans[i][1] - spans[i][0] <= room else 0
        self.trays = []
        for i, (a, e) in enumerate(spans, start=1):
            if e - a < 14:
                continue
            nm = "Bandeja de la batería" + (f" {i}" if len(spans) > 1 else "")
            self.avoid = [(x - w - 2, x + w + 2) for k in self.tubes for x, z, w in self.bores(k) if abs(z - float(self.tray_z(x)) - self.tp / 2) < w + self.tp / 2 + 3.5]
            g = np.arange(a, e, 1.0)                            # con el lateral muy en cuesta la lengüeta baila en su ranura: mejor donde va más recto
            k = np.abs(self.H.half(g + 1.5) - self.H.half(g - 1.5)) / 3 > 0.14
            if k.any() and (~k).sum() > 40:
                self.avoid = self.avoid + [(float(v), float(v)) for v in g[k]]
            cs = self.tab_spots(a, e)
            p, legs, loc = self.make_tray(f"battery_tray_{i}", nm, a, e, self.phi, float(self.tray_z(a)), cs,
                                          dict(where="Dentro del cuerpo, desde el cortafuegos." if i == 1 else "Dentro del cuerpo, a continuación de la otra.",
                                               how="La batería se sujeta con una correa por las ranuras: así se puede mover para equilibrar."))
            ymax = min(float(self.H.inner(np.array([a, e])).min()) - max(self.dbl_at(a + 2), self.dbl_at(e - 2), self.dbl_at((a + e) / 2)),
                       min((f["yi"] - self.leg for f in cups if a < f["x"] < e), default=99)) - 4.0
            y, x = min(E["batt"]["w"] / 2 + 3.0, ymax), a + 6.0
            while x + 20 <= e - 4 and y > 5:
                hit = next((k for k in legs if k[0] - 3 < x + 20 and k[1] + 3 > x), None)
                if hit:
                    x = hit[1] + 3.0
                    continue
                for s in (1, -1):
                    p.hole(geo.rect(loc(x), s * y - 1.5, loc(x + 20), s * y + 1.5))
                x += 25.0
            self.trays.append(p)

    def servo_tray(self):
        """Entre las dos cuadernas de `sv`, a la altura donde caben los servos sin tocar el ala, el tubo ni el pasador."""
        H, t = self.H, self.tp
        ln, wd, ears, under, over = SERVO["big" if self.d["mass"]["target_g"] > 1500 else "small"]
        x0, x1 = self.sv[0] + t + 0.05, self.sv[1] - 0.05
        xc = x0 + 2.0 + ears / 2
        if self.n_sv and xc + ears / 2 + 1 > x1:
            self.ctx["warn"]("warn", "La bandeja de los servos es corta: usa servos más pequeños o ponlos de lado.")
            xc = (x0 + x1) / 2
        g = np.linspace(x0, x1, 15)
        yi = float(min(H.inner(xc - ln / 2), H.inner(xc + ln / 2))) - self.dbl_at(xc)
        lo, hi, cut = float(H.bot_in(g).max()) + 1.0, float(H.top_in(g).min()) - 1.0, []
        for s in self.seats:
            k = g[(g > s.xa - 1) & (g < s.xb + 1)]
            if len(k):
                near = self.tb + 4.0 if x0 - 12 < s.bolt < x1 + 12 else 1.0
                if s.high:
                    hi = min(hi, float(min(s.W(k, 0.0, False).min(), s.W(k, yi, False).min())) - near)
                else:
                    lo = max(lo, float(max(s.W(k, 0.0, True).max(), s.W(k, yi, True).max())) + near)
        cut += [(z0, z1) for a, e, z0, z1 in self.across if e > x0 - 1 and a < x1 + 1]
        for q in self.tubes:
            cut += [(z0 - 1.0, z1 + 1.0) for a, e, z0, z1 in self.obstacles(q) if e > x0 - 1 and a < x1 + 1]
        free, a = [], lo
        for z0, z1 in sorted(cut):
            free.append((a, z0))
            a = max(a, z1)
        free.append((a, hi))
        a, e = next((q for q in free if q[1] - q[0] >= under + over), max(free, key=lambda q: q[1] - q[0]))
        room = e - a - under - over                             # `under` y `over`, desde la cara de arriba de la bandeja
        if room < -0.5:
            self.ctx["warn"]("warn", "Los servos del cuerpo van justos de alto: usa servos planos o bájalos con brazos cortos.")
        z = a + under + min(max(room, 0.0), 12.0) / 2 - t
        self.avoid = [(x - w - 2, x + w + 2) for k in self.tubes for x, z_, w in self.bores(k) if abs(z_ - z - t / 2) < w + t / 2 + 3.5]
        p, _, loc = self.make_tray("servo_tray", "Bandeja de los servos" if self.n_sv else "Bandeja del receptor", x0, x1, 0.0, z, self.tab_spots(x0, x1, legs=False),
                                   dict(where="Dentro del cuerpo, detrás de la batería.", how="Lleva los servos de la cola." if self.n_sv else "Para el receptor: los servos de la cola van en la propia cola."), notch=False)
        n = min(2, self.n_sv)
        if n > 1:                                               # uno al lado del otro si caben; si no, en fila
            self.row = yi < wd + 3.5 and x1 - x0 >= 2 * ears + 5
            if self.row:
                yi = float(min(H.inner(x0 + 2), H.inner(x1 - 2))) - self.dbl_at(xc)
        y = 0.0 if n < 2 or self.row else max(min(yi / 2, wd / 2 + 7.0), wd / 2 + 1.5)
        if y + wd / 2 + 2 > yi:
            self.ctx["warn"]("warn", "Los servos del cuerpo no caben uno al lado del otro: usa servos más estrechos.")
        pos = [(xc, y), (xc, -y)] if y else [(xc, 0.0)] * (n > 0) + [(xc + ears + 3.0, 0.0)] * (n > 1)
        for x, y_ in pos:
            p.hole(geo.rect(loc(x - ln / 2), y_ - wd / 2, loc(x + ln / 2), y_ + wd / 2))
            for q in (x - ln / 2 - 2.2, x + ln / 2 + 2.2):
                p.mark([(loc(q) - 1, y_), (loc(q) + 1, y_)])
        self.servo = {"pos": pos, "x": xc, "z": z + t, "y": y, "x0": x0, "x1": x1, "room": room}

    # ------------------------------------------------------------------ techo y piso
    def decks(self):
        H, mid = self.H, [f["x"] + f["t"] / 2 for f in self.formers[1:]]
        self.nd, self.spl = {}, {}

        def run(key, name, up, a, e, where):
            q = [a] + [x for x in mid if a + 12 < x < e - 12] + [e]
            m = H.roof if up else H.floor
            for i in [i for i, (c0, c1) in enumerate(zip(q, q[1:])) if m.u(c1) - m.u(c0) > WIDE - 1][::-1]:
                x = (q[i] + q[i + 1]) / 2
                self.splice(up, x)
                q.insert(i + 1, x)
            for c0, c1 in zip(q, q[1:]):
                self.nd[key] = n = self.nd.get(key, 0) + 1
                self.deck(f"{key}_{n}", f"{name} {n}", up, c0, c1, where)

        def free(up, end):
            out, a = [], self.X0
            for s in [s for s in self.seats if s.high == up]:
                out.append((a, s.x2 + (self.tp if up and not getattr(s, "crest", 0.0) else -0.05), s))
                a = s.x3
            return [q for q in [*out, (a, end, None)] if q[1] - q[0] > 1]
        self.nib = self.bite = None
        for a, e, s in free(True, self.x_h if self.step else self.X1):
            self.use(s)
            self.nib = self.bite = None
            if s is not None:
                h, zt = self.tongue
                x = float((s.wi.get("tongue") or {}).get("x0", s.x2 - 4.0))
                tip = zt + h / 2 - float(H.top_in(np.array([x, e])).min())
                self.nib, self.bite = x if tip > -self.tp - 4.0 else None, x - 0.5 if x < e and tip > -0.3 else None
                self.hatch_nib = self.nib if self.hatch_at and a <= self.hatch_at[0] < e else getattr(self, "hatch_nib", None)
            H0 = self.hatch_at if self.hatch_at and a <= self.hatch_at[0] and self.hatch_at[1] <= e else None
            for c0, c1 in [(a, H0[0] - 0.3), (H0[1] + 0.3, e)] if H0 else [(a, e)]:
                self.no_deck(run, "deck_top", "Techo", True, c0, c1, "Arriba, entre los laterales y sobre los listones.")
        self.use(None)
        self.bite = None
        for a, e, s in free(False, self.X1):
            self.use(s)
            self.bite = None
            if s is not None:                                   # la lengüeta del ala baja asoma por delante de su cuaderna, casi a ras del piso
                h, zt = self.tongue
                x = float((s.wi.get("tongue") or {}).get("x0", s.x2 - 4.0))
                self.bite = x - 0.5 if x < e and zt - h / 2 < float(H.bot_in(np.array([x, e])).max()) + 0.3 else None
            for g0, g1 in sorted(self.bays):
                if a <= g0 and g1 <= e + self.tp:
                    self.no_deck(run, "deck_bot", "Piso", False, a, g0, "Abajo, entre los laterales y sobre los listones.")
                    a = g1
            if e - a > 1:
                self.no_deck(run, "deck_bot", "Piso", False, a, e, "Abajo, entre los laterales y sobre los listones.")
        self.use(None)
        self.bite = None
        self.nib = getattr(self, "hatch_nib", None)

    def no_deck(self, run, key, name, up, a, e, where):
        """Un tramo de techo o piso (la turbina le quita su trampilla)."""
        if e - a > 1:
            run(key, name, up, a, e, where)

    # ------------------------------------------------------------------ todo, en orden
    def make(self):
        from mech3d import aircraft_body as body, aircraft as ac
        d, F, SS, E = self.d, self.F0, self.SS, self.E
        m = body.motors(d, F, SS) if ac.is_v3(d) and self.motor else []
        self.zm = float(m[0]["z"]) if m else float(F.zc(0.0))
        G, self.belly, self.under = None, [], []
        if (d.get("gear") or {}).get("kind", "none") not in ("none", "hull", "floats"):
            G = body.gear_layout(v3._NoLoop(d), F, SS)
            low = next((s for s in self.seats if not s.high), None)
            for q in G["blocks"]:
                (self.under if low and low.xa - 10 < q["x"] < low.xb + 10 else self.belly).append(q)
        if (d.get("gear") or {}).get("kind") == "floats":       # los alambres de los flotadores van a dos placas de la panza, como un tren
            f = body.gear_layout(v3._NoLoop(d), F, SS)["float"]
            G = {"blocks": [], "wheels": []}
            self.belly = [{"id": f"gear_block_F{i}", "x": min(max(f["x"] + u * f["L"], self.xk + 30), F.Ln - 40), "host": "fuselage"} for i, u in enumerate((0.30, 0.62), start=1)]
            for q, sg in zip(self.belly, (-1, 1)):              # con el ala por debajo, delante y detrás de ella
                for s in self.seats:
                    if not s.high and s.xa - 28 < q["x"] < s.xb + 28:
                        q["x"] = s.xa - 32.0 if sg < 0 else s.xb + 32.0
        self.make_side()
        self.plan([q["x"] for q in self.belly])
        self.set_tray()
        self.x2 = self.x3 = FAR
        self.make_longerons()
        self.doublers()
        self.make_firewall()
        self.frames()
        self.battery_trays(E)
        self.servo_tray()
        self.plates = []
        for i, s in enumerate(self.seats):
            self.use(s)
            self.wing_plate(*(() if i == 0 else (f"wing_plate_{i + 1}", "del ala de atrás")))
            self.plates.append((s.bolt, self.plate_z))
        self.use(next((s for s in self.seats if not s.high), None))
        if G:
            self.gear(G)
        self.use(None)
        if self.hatch_at:                                       # la lengüeta de la tapa asoma 7 mm por delante: que no caiga en una cuaderna
            a, e = self.hatch_at
            for f in sorted(self.formers, key=lambda f: f["x"]):
                if f["kind"] != "cup" and f["x"] < a + 14.5 and f["x"] + f["t"] > a - 7.5:
                    a = f["x"] + f["t"] + 7.6
            self.hatch_at = (a, e) if e - a > 60 else self.hatch_at
        self.decks()
        self.hatch()
        self.close(G)
        return self.parts, self.sticks, self.J, self.info()

    def close(self, G):
        """Avisos, lista de la compra y salidas de las varillas."""
        d, E, warn, H = self.d, self.E, self.ctx["warn"], self.H
        if self.T is not None:                                  # cola de chapa: por dónde salen las varillas (se abre con el cúter)
            x, zt = self.x_h, H.top
            for z in ([(self.zs + self.T.t + zt(x)) / 2] if zt(x) - self.zs - self.T.t >= 8 else []) + [(self.zs + H.bot(x)) / 2]:
                self.side.mark(geo.rect(self.u(x - 42), z - 2, self.u(x - 14), z + 2), True)
        for s in self.seats:
            if abs(s.z["dz"]) > 3:
                warn("info", f"El ala va {abs(s.z['dz']):.0f} mm más {'arriba' if s.z['dz'] > 0 else 'abajo'} que en el dibujo, para quedar a ras del cuerpo.")
        if self.X0 >= 5:
            warn("info", f"En balsa el morro va {geo.num(round(self.X0 / 10, 1))} cm más corto, para que equilibre sin añadir peso.")
        hw = lambda n, s, kind="hardware": self.ctx["buy"].append({"kind": kind, "mat": None, "t": None, "size": None, "qty": n, "text": s})
        if not G and (d.get("gear") or {}).get("kind") not in ("hull", "floats"):
            warn("info", "Sin tren: aterriza en hierba.")
            hw(1, "Cinta con fibra para reforzar la panza")
        w, h = getattr(self, "gate", (99.0, 99.0))
        if w < E["batt"]["w"] + 4 or h < E["batt"]["h"] + 2:
            warn("warn", f"Por la cuaderna del ala pasa una batería de hasta {w - 2:.0f} × {h - 1:.0f} mm: escoge una más plana.")
        if self.motor or self.rear:
            hw(4, "4 tornillos M3 con tuerca de garra para el motor")
        hw(1, "1 correa de velcro para la batería")
        for s in ("Cola blanca para madera", "Epoxi de 30 minutos", "Pegamento de cianoacrilato"):
            hw(1, s, "glue")

    def bay(self):
        """Entre qué dos X puede estar el centro de la batería: el tramo de la bandeja donde cabe entera entre los laterales, entre las patas de las cuadernas y debajo del techo."""
        B, H, L = self.E["batt"], self.H, self.E["batt"]["len"]
        x0, x1 = max(self.X0 + 15, self.xs0 + 4), self.xm - 3
        for a in (x0, max(min(x0, self.xk + 2.0), self.xs0 - self.tp)):
            g = np.arange(a, x1 + 0.01, 0.5)
            wide = 2 * (H.inner(g) - self.dbl) - 0.6            # lo que cabe de ancho y de alto en cada X
            tall = H.top_in(g) - np.asarray(self.tray_z(g)) - self.tp - 0.8
            for f in self.formers:
                if a < f["x"] + f["t"] and f["x"] < x1 - 1:
                    k = (g > f["x"] - 0.3) & (g < f["x"] + f["t"] + 0.3)
                    wide[k] = np.minimum(wide[k], 2 * (float(H.inner(f["x"] + f["t"] / 2)) - self.dbl_at(f["x"]) - self.leg) - 0.6)
            for less in (0.0, 1.5, 3.0):                        # (hasta 3 mm menos que la de siempre: las hay, y se dice)
                ok = (wide >= B["w"] - less) & (tall >= B["h"] - less)
                e = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
                runs = [(float(g[i]) + L / 2, float(g[j - 1]) - L / 2) for i, j in zip(e[::2], e[1::2]) if g[j - 1] - g[i] >= L]
                if runs:
                    w = self.want if self.want is not None else x1
                    out = min(runs, key=lambda q: max(q[0] - w, w - q[1], 0.0))
                    if less:
                        self.ctx["warn"]("warn", f"En la bandeja cabe una batería de hasta {B['w'] - less:g} × {B['h'] - less:g} mm: escoge una más plana.".replace(".0 ", " "))
                    return out
        self.no_bat = True
        return x0 + L / 2, x1 - L / 2

    no_bat = False

    def info(self):
        E, H = self.E, self.H
        ln = E["batt"]["len"]
        s = self.seats[0] if self.seats else None
        bolt, pz = self.plates[0] if self.plates else (self.tubes[0]["x"] if self.tubes else self.xm, (-FAR, -FAR))
        info = {"X0": self.X0, "X1": self.X1, "x_h": self.x_h, "zs": self.zs, "ts": self.ts, "hinge_x": self.T.xh if self.T else self.X1 + 3, "firewall": (self.xf, self.xk),
                "formers": [{k: f[k] for k in ("id", "x", "t", "kind")} for f in self.formers], "trays": {"battery": [self.xs0, self.xm], "phi": math.degrees(self.phi), "z": self.tray_z, "servo": self.servo},
                "battery": self.bay(), "gate": getattr(self, "gate", (99.0, 99.0)), "servo_x": self.servo["x"], "bolt_x": bolt, "plate_z": pz,
                "esc_x": self.X1 - 40.0 if self.rear else (s.xa if s else self.tubes[0]["xa"] if self.tubes else self.xm) - 10.0,
                "hatch": self.hatch_at, "t_ply": self.tp, "x_last": self.xz, "half": H.half, "inner": H.inner, "ztop": H.top, "zbot": H.bot, "lon": lambda x: self.lon("seat" if self.step else "top", x) and self.ln,
                "seat": s.seat if s else [], "belly": [q["x"] for q in self.belly], "bays": self.bays, "doublers": [(k["x0"], k["x1"]) for k in self.D], "deck_area": bb.B_area(H), "_side": self.side, "_hull": H}
        info["no_bat"] = self.no_bat or not self.hatch_at and not self.seats      # la batería no cabe, o no hay por dónde meterla: con un tubo, quitar las alas no abre el cuerpo
        if self.rear:
            info["rear"] = {"x": self.X1 - LIP, "z": self.rear_z}
        return info


def wanted(kit, b, ctx):
    """Dónde haría falta el centro de la batería para que el avión equilibre, a ojo: con todo hecho una vez.
    Sirve para poner la bandeja donde toca; la cuenta buena es la de balsa_mass. None mientras se hace esa primera vez."""
    if hasattr(kit, "bat_x"):
        return kit.bat_x
    from mech3d import balsa_mass as bm
    kit.bat_x, keep = None, [c.info for c in kit.comps]
    m = geo.Model()
    m.info["kit"] = kit
    kit.rest(m, b, dict(ctx, X0=0.0, warn=lambda *a: None, warns=[], buy=[], prueba=True))
    A = []                                                      # lo que pesan las alas: se hacen otra vez, sólo para pesarlas
    for c in kit.wings:
        d, S = kit.view(c)
        w, st, *_ = c.fn("build")(d, b, S, kit.F, kit.ctx(c, dict(ctx, warn=lambda *a: None, warns=[], buy=[])))
        A += [tuple(q) for q in bm.wood_of([*w, *st]).values()]
    its, E = bm.items(m, kit.d, kit.SS, kit.F, ctx.get("raw"), [sum(q[0] for q in A), sum(q[1] for q in A)])
    x = kit.bat_x = float(bm.balance(its, E, bm.cg_target(kit.d), (0.0, FAR))[0])
    for _ in range(3):                                          # al mover la bandeja cambia el peso: se repite hasta que casa
        m = geo.Model()
        m.info["kit"] = kit
        kit.rest(m, b, dict(ctx, X0=0.0, warn=lambda *a: None, warns=[], buy=[], prueba=True))
        its, E = bm.items(m, kit.d, kit.SS, kit.F, ctx.get("raw"), [sum(q[0] for q in A), sum(q[1] for q in A)])
        new = float(bm.balance(its, E, bm.cg_target(kit.d), (0.0, FAR))[0])
        if abs(new - x) < 25:
            break
        x = kit.bat_x = (x + new) / 2 if abs(new - x) < 300 else new
    for c, i in zip(kit.comps, keep):
        if c.kind != "wing":
            c.info = i
    return kit.bat_x


def build(d, b, SS, F, wi, ctx):
    if not hasattr(ctx["kit"], "bat_x"):
        wanted(ctx["kit"], b, ctx)
    B = Caja(d, b, SS, F, ctx)
    P, S, J, info = B.make()
    if B.vigas is not None:
        p, s, j, i = B.vigas.build(ctx)
        P, S, J, info = P + p, S + s, J + j, dict(info, **i)
    return P, S, J, info


# ------------------------------------------------------------------------------------------------------------ cuentas
def check(kit, comp, b, acro):
    """El cuerpo a flexión, el cofre del tubo y los cortafuegos: {familia: parte de lo que aguanta}. Todo a rotura (balsa_calc)."""
    d, SS, F, W = kit.d, kit.SS, kit.F, kit.wings[0].z
    if not W or "n" not in W:
        return {"use": {}, "bad": None}
    M, n, span = d["mass"]["target_g"] / 1000, W["n"], d["wing"]["span"]
    use, L = {}, bc.lift(M, n)
    vigas = None
    if kit.t["booms"]:
        from mech3d.balsa_gondola import Vigas
        vigas = Vigas(kit, b)
        use.update(vigas.use)
        from mech3d.balsa_gondola import room_for
        room_for(kit, vigas.ribs)
    ts, tp = geo.t_real(b, "balsa", 2 if span < 1000 else 3), geo.t_real(b, "ply", 3)
    # --- flexión del cuerpo: la carga de la cola (0,25 L) con brazo hasta el ala, en la cuaderna de detrás del ala; aguantan los dos laterales de canto
    cg = float(SS["wing"].x0 + 0.3 * SS["wing"].cr)
    S = next((SS[k] for k in ("htail", "wing2") if k in SS and SS[k].x0 > SS["wing"].x0), None)
    for c in kit.wings:
        z, S1 = c.z, SS[c.key]
        if z.get("mode") in ("alta", "baja") and "dz" in z and S is not None and not vigas and c.key == "wing" and S is not S1:
            x = min(S1.x0 + S1.cr, F.Ln - 5)
            hx = 2 * float(F.ab(x)[1])
            arm = max(float(S.x0 + 0.25 * S.cr) - x, 10.0)
            use["cuerpo detrás del ala"] = bc.rect_bend(0.25 * L * arm, ts, hx, "balsa", 2)
        t = z.get("tube") or (z.get("rod_d") and "bayoneta" in (c.f.get("da") or []) and (z["rod_d"], z.get("rod_in", 0.0)))
        if t:                                                   # el tubo es entero: a cada lateral le llega la mitad de lo que tira el ala; el cofre lo reparte
            V = 0.5 * L * c.share
            use[f"cofre del tubo ({c.key})" if len(kit.wings) > 1 else "cofre del tubo"] = bc.crush(V, t[0], tp, "ply")
            use["cofre pegado" if c.key == "wing" else f"cofre pegado ({c.key})"] = bc.glued(V, 40.0 * 0.6 * 2 * float(F.ab(z.get("x_tube", cg))[1]), "balsa")
    eng = kit.t["engine"]
    if eng in ("nose", "pusher"):
        T = 1.5 * 2 * M * bc.G                                  # tirón del motor: dos veces el peso
        x = 3.0 if eng == "nose" else F.Ln - 5
        a, B = (float(q) for q in F.ab(x))
        use["cortafuegos pegado"] = bc.glued(T, 2 * (2 * a + 2 * B) * 0.6 * geo.t_real(b, "birch", 3), "balsa")
    bad = next((("cuerpo", round(v, 2)) for v in use.values() if v > 1), None)
    return {"use": use, "bad": bad, "vigas": vigas}


def finish(kit, comp, m, b, ctx):
    """En el alma del ala, una raya donde se pega cada costado de una viga: se ve dónde va, y el alma no se parte por ahí (balsa_sheets salta las bahías con marcas)."""
    from mech3d.balsa_sheets import _cross_y
    v, web = comp.z.get("vigas"), next((p for p in m.parts if p.id == "web"), None)
    if v is None or web is None:
        return
    P = kit.wing("wing").info["panel"]
    P0 = web.final if web.final is not None else web.out
    for k in (-1, 1):
        u = (v.y + k * (v.half + v.t / 2)) / P.cos / math.cos(math.radians(P.theta))
        y = _cross_y(np.asarray(P0), u)
        if len(y) >= 2 and y[-1] - y[0] > 6:
            web.mark([(u, y[0] + 1.6), (u, (y[0] + y[-1]) / 2), (u, y[-1] - 1.6)])


def stations(kit, comp, b):
    """Las costillas que piden las vigas de cola."""
    return {"wing": list(comp.z["vigas"].ribs)} if comp.z.get("vigas") else {}
