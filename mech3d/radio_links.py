"""Taller de aviones RC — servos, varillas y mandos (docs/avion/specs/interfaz_radio.md).

- Catálogo de servos genéricos: app/static/plane/data/servos.json (la misma tabla que lee la página).
- Cinemática: mecanismo de 4 barras en 3D. Brazo del servo (gira alrededor de su eje), varilla de largo FIJO medido en neutro y
  cuerno en el mando (gira alrededor de su bisagra verdadera: flecha, diedro, cola en V, deriva). Todo con fórmula cerrada.
- `auto_radio(d)`: pone servos, enlaces, canales y recorridos a cualquier avión. `check(d)`: posiciones, enlaces, avisos y compras.

Marco del avión: X hacia la cola, +Y a la derecha, Z arriba, milímetros. Ángulo de un mando > 0 = borde de fuga ARRIBA (alas y colas
horizontales, también en V) o a la DERECHA (derivas). Ángulo del servo > 0 = antihorario mirando el brazo desde arriba de su eje.
La geometría (huecos de servo, bisagras, largueros) sale de aircraft.py / aircraft_ctx.py / aircraft_fw.py: aquí no se repite.
"""
import copy
import json
import math
import os
import threading
from collections import OrderedDict

import numpy as np

from mech3d import aircraft as ac
from mech3d import aircraft_ctx as cx
from mech3d import servo_pose

DATA = os.path.join(ac.ROOT, "app", "static", "plane", "data", "servos.json")
_table = {"t": None, "v": None}

SERVO_MAX = 60.0                 # giro máximo útil de un servo normal a cada lado (grados)
THETA_GOOD = 42.0                # giro que se busca con el mando a tope (aprovecha la fuerza y la precisión del servo)
MU_MIN = 0.26                    # seno mínimo entre la varilla y el brazo o el cuerno (≈ 15°): por debajo se traba
HOLE_STEP = 3.0                  # separación entre agujeros del cuerno
HORN_HOLES = 4
SURFACES = ("wing", "wing2", "wing3", "htail", "vtail")
TRAVEL = {"ail": 22.0, "ele": 20.0, "rud": 25.0, "flap": 35.0, "spoiler": 35.0}
STICKS = ("ail", "ele", "rud", "thr", "flap", "spoiler")
MIX_CAP = 1.4                    # mandos mezclados: tope = 1,4 × el mayor de sus recorridos


def table():
    """data/servos.json (se relee si cambia)."""
    t = os.path.getmtime(DATA)
    if _table["t"] != t:
        with open(DATA, encoding="utf-8") as f:
            _table.update(t=t, v=json.load(f))
    return _table["v"]


def servo_type(k):
    T = table()["types"]
    return T.get(k) or T["9g"]


# ----------------------------------------------------------------------------------------------------------- vectores
def _v(p):
    return np.asarray(p, float)


def _unit(v):
    v = _v(v)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def _r(v, n=4):
    return [round(float(x), n) for x in v]


def _my(P):
    """Espejo derecha ↔ izquierda (Y → −Y)."""
    return _v(P) * np.array([1.0, -1.0, 1.0])


def rot(v, e, a):
    """Gira el vector v el ángulo a (rad) alrededor del eje unitario e (regla de la mano derecha)."""
    v, e = _v(v), _v(e)
    return v * math.cos(a) + np.cross(e, v) * math.sin(a) + e * float(e @ v) * (1 - math.cos(a))


# ----------------------------------------------------------------------------------------------------------- cinemática (= linkgeo.js)
def circle(C0, e, P0):
    """Circunferencia que recorre P0 al girar alrededor del eje (C0, e): centro C, ejes u, v y radio. P(a) = C + r(cos a·u + sen a·v)."""
    C0, e, P0 = _v(C0), _unit(e), _v(P0)
    C = C0 + e * float((P0 - C0) @ e)
    r = float(np.linalg.norm(P0 - C))
    u = (P0 - C) / max(r, 1e-12)
    return C, u, np.cross(e, u), r


def on_circle(c, a):
    C, u, v, r = c
    return C + r * (math.cos(a) * u + math.sin(a) * v)


def solve(c, Q, ln, sg):
    """Ángulo a (rad) para que |P(a) − Q| = ln, en la rama sg (±1), o None si no llega (trabado).
    p·cos a + q·sen a = k, con D = C − Q, p = 2r u·D, q = 2r v·D, k = ln² − r² − |D|²."""
    C, u, v, r = c
    D = C - _v(Q)
    p, q, k = 2 * r * float(u @ D), 2 * r * float(v @ D), ln * ln - r * r - float(D @ D)
    m = math.hypot(p, q)
    if m < 1e-12 or abs(k) > m * (1 + 1e-12):
        return None
    a = math.atan2(q, p) + sg * math.acos(max(-1.0, min(1.0, k / m)))
    return math.atan2(math.sin(a), math.cos(a))


def branch(c, Q):
    """Rama (±1) que da a = 0 en neutro: −signo(v·(C − Q))."""
    C, u, v, r = c
    return -1.0 if float(v @ (C - _v(Q))) > 0 else 1.0


def mu(c, a, Q):
    """Seno entre la varilla y el radio (brazo o cuerno) en el ángulo a, con signo: 0 = punto muerto (trabado)."""
    C, u, v, r = c
    P = on_circle(c, a)
    t = -math.sin(a) * u + math.cos(a) * v
    d = P - _v(Q)
    return float(t @ d) / max(float(np.linalg.norm(d)), 1e-12)


class Link:
    """Enlace resuelto: servo (O, s, a0, r) + varilla + cuerno (bisagra C0-e, H0). Ángulos en GRADOS hacia fuera."""

    def __init__(self, O, s, A0, C0, e, H0):
        self.arm = circle(O, s, A0)
        self.horn = circle(C0, e, H0)
        self.A0, self.H0 = _v(A0), _v(H0)
        self.len = float(np.linalg.norm(self.H0 - self.A0))
        self.sd = branch(self.horn, self.A0)           # rama del mando
        self.st = branch(self.arm, self.H0)            # rama del servo
        ma, mh = mu(self.arm, 0.0, self.H0), mu(self.horn, 0.0, self.A0)
        # girar el servo dθ mueve el agujero del brazo r·dθ; a lo largo de la varilla se conserva: r·ma·dθ = −ρ·mh·dδ
        self.gain0 = -self.arm[3] * ma / (self.horn[3] * mh) if abs(mh) > 1e-9 and self.horn[3] > 1e-9 else 0.0      # dδ/dθ en neutro
        self.mu0 = (abs(ma), abs(mh))
        self._lim = None

    def A(self, th):
        return on_circle(self.arm, math.radians(th))

    def H(self, de):
        return on_circle(self.horn, math.radians(de))

    def delta(self, th):
        """Ángulo del mando para el ángulo th del servo (o None: trabado)."""
        a = solve(self.horn, self.A(th), self.len, self.sd)
        return None if a is None else math.degrees(a)

    def theta(self, de):
        """Ángulo del servo para el ángulo de del mando (o None: el brazo no llega)."""
        a = solve(self.arm, self.H(de), self.len, self.st)
        return None if a is None else math.degrees(a)

    def ok(self, th):
        """¿Se puede llegar a th sin pasar por un punto muerto? (varilla a más de ~15° del brazo y del cuerno)."""
        de = self.delta(th)
        if de is None:
            return False
        A, H = self.A(th), self.H(de)
        ma, mh = mu(self.arm, math.radians(th), H), mu(self.horn, math.radians(de), A)
        m0a, m0h = mu(self.arm, 0.0, self.H0), mu(self.horn, 0.0, self.A0)
        return ma * m0a > 0 and mh * m0h > 0 and abs(ma) >= MU_MIN and abs(mh) >= MU_MIN

    def _ok_many(self, th):
        """`ok` para muchos ángulos a la vez (misma fórmula, vectorizada)."""
        t = np.radians(np.asarray(th, float))[:, None]
        Ca, ua, va, ra = self.arm
        Ch, uh, vh, rh = self.horn
        A = Ca + ra * (np.cos(t) * ua + np.sin(t) * va)
        D = Ch - A
        p, q, k = 2 * rh * (D @ uh), 2 * rh * (D @ vh), self.len ** 2 - rh * rh - (D * D).sum(1)
        m = np.hypot(p, q)
        reach = np.abs(k) <= m
        a = np.arctan2(q, p) + self.sd * np.arccos(np.clip(k / np.maximum(m, 1e-12), -1, 1))
        a = a[:, None]
        R = Ch + rh * (np.cos(a) * uh + np.sin(a) * vh) - A
        R /= np.maximum(np.linalg.norm(R, axis=1), 1e-12)[:, None]
        ma = -((-np.sin(t) * ua + np.cos(t) * va) * R).sum(1)
        mh = ((-np.sin(a) * uh + np.cos(a) * vh) * R).sum(1)
        m0a, m0h = mu(self.arm, 0.0, self.H0), mu(self.horn, 0.0, self.A0)
        return reach & (ma * m0a > 0) & (mh * m0h > 0) & (np.abs(ma) >= MU_MIN) & (np.abs(mh) >= MU_MIN)

    def _limits(self):
        if self._lim is not None:
            return self._lim
        g = np.arange(0.0, 90.5, 0.5)
        lim = []
        for sg in (-1.0, 1.0):
            o = self._ok_many(sg * g)
            if not o[0]:
                lim.append(0.0)
                continue
            if o.all():
                lim.append(sg * 90.0)
                continue
            k = int(np.argmin(o))
            lo, hi = g[k - 1], g[k]
            for _ in range(5):                          # borde por bisección en abanico (≤ 1e-6°)
                f = np.linspace(lo, hi, 17)
                o = self._ok_many(sg * f)
                k = 16 if o.all() else int(np.argmin(o))
                lo, hi = f[max(k - 1, 0)], f[k]
            lim.append(sg * float(lo))
        d = [self.delta(max(-SERVO_MAX, min(SERVO_MAX, t))) or 0.0 for t in lim]
        self._lim = (lim, [min(d), max(d)])
        return self._lim

    @property
    def th_lim(self):
        """Giro del servo hasta trabarse (tope de la búsqueda: ±90°)."""
        return self._limits()[0]

    @property
    def de_lim(self):
        """Lo que el mando puede moverse con el servo hasta ±60° sin trabarse."""
        return self._limits()[1]

    def json(self):
        def ci(c, axis):
            return {"c": _r(c[0]), "u": _r(c[1], 7), "v": _r(c[2], 7), "r": round(c[3], 5), "axis": _r(axis, 7)}
        return {"arm": ci(self.arm, np.cross(self.arm[1], self.arm[2])), "horn": ci(self.horn, np.cross(self.horn[1], self.horn[2])),
                "len": round(self.len, 5), "sd": self.sd, "st": self.st, "A0": _r(self.A0), "H0": _r(self.H0),
                "gain0": round(self.gain0, 5), "th_lim": _r(self.th_lim, 2), "de_lim": _r(self.de_lim, 2)}


# ----------------------------------------------------------------------------------------------------------- el avión: mandos de verdad
LABEL = {"aileron": "Alerón", "flap": "Flap", "flaperon": "Flaperón", "elevon": "Elevón", "spoiler": "Spoiler", "elevator": "Elevador",
         "rudder": "Timón de dirección", "ruddervator": "Timón en V"}
FEM = ()                                   # todos los nombres de mandos son masculinos
WHICH = {"wing2": {"upper": "del ala superior", "lower": "del ala inferior", "middle": "del ala media", "canard": "del canard", "tandem": "del ala trasera"}}


class SurfGrid:
    """¿Qué puntos (marco plano) caen dentro de una superficie? Igual que Surf.contains pero de golpe para miles de puntos."""

    def __init__(self, s, n=41, m=33):
        self.s = s
        self.t = np.linspace(0, 1, n)
        self.xf = ac.cosine_grid(m)
        self.c = np.array([s.chord(t) for t in self.t])
        self.x = np.array([s.xle(t) for t in self.t])
        self.b = np.array([s.base(t) for t in self.t])
        up, lo = [], []
        for t in self.t:
            xs, zu, zl = s.af(t)
            up.append(np.interp(self.xf, xs, zu))
            lo.append(np.interp(self.xf, xs, zl))
        self.up, self.lo = np.array(up), np.array(lo)

    def inside(self, Pw, grow=0.0):
        s = self.s
        P = s.to_flat(_v(Pw).reshape(-1, 3))
        st, zz = (P[:, 2] - s.z0, P[:, 1]) if s.vert else (P[:, 1], P[:, 2])
        t = np.clip(st / s.L, 0, 1)
        c, x = np.interp(t, self.t, self.c), np.interp(t, self.t, self.x)
        if s.vert:
            xc, zc = P[:, 0] - x, zz
        else:
            th = np.radians(s.tw * t)
            dx, dz = P[:, 0] - x - 0.25 * c, zz - np.interp(t, self.t, self.b)
            xc, zc = dx * np.cos(th) - dz * np.sin(th) + 0.25 * c, dx * np.sin(th) + dz * np.cos(th)
        ok = (st > -grow) & (st < s.L + grow) & (xc > -grow) & (xc < c + grow)
        if not ok.any():
            return ok
        k = np.clip(np.rint(t * (len(self.t) - 1)).astype(int), 0, len(self.t) - 1)
        f = np.clip(xc / c, 0, 1)
        j = np.clip(np.searchsorted(self.xf, f) - 1, 0, len(self.xf) - 2)
        w = (f - self.xf[j]) / (self.xf[j + 1] - self.xf[j])
        u = (self.up[k, j] * (1 - w) + self.up[k, j + 1] * w) * c
        l = (self.lo[k, j] * (1 - w) + self.lo[k, j + 1] * w) * c
        return ok & (zc < u + grow) & (zc > l - grow)


class FusGrid:
    """Fuselaje muestreado: dentro / fuera de miles de puntos a la vez, con la piel metida `off` mm."""

    def __init__(self, F, wall):
        self.F, self.wall = F, wall
        self.ty = float(getattr(F, "ty", 0.0) or 0.0)            # dos cuerpos: Y del centro de cada uno (F va en el marco de uno solo)
        self.dx = max(3.0, F.Ln / 180.0)
        self.X = np.clip(np.arange(0.0, F.Ln + self.dx, self.dx), 0.02, F.Ln - 0.02)
        self.S = {}

    def polys(self, off):
        if off not in self.S:
            A = np.array([np.asarray(self.F.sec(float(x), off), float)[:, 1:3] for x in self.X])
            B = np.roll(A, -1, 1)
            with np.errstate(divide="ignore", invalid="ignore"):
                k = (B[:, :, 0] - A[:, :, 0]) / (B[:, :, 1] - A[:, :, 1])
            self.S[off] = (A[:, :, 0], A[:, :, 1], B[:, :, 1], k)      # y0, z0, z1 y pendiente de cada lado
        return self.S[off]

    def inside(self, P, off=0.0):
        P = _v(P).reshape(-1, 3)
        if self.ty:
            P = np.c_[P[:, 0], np.abs(P[:, 1]) - self.ty, P[:, 2]]
        S = self.polys(off)
        k = np.clip(np.rint(P[:, 0] / self.dx).astype(int), 0, len(self.X) - 1)
        ok = (P[:, 0] > off) & (P[:, 0] < self.F.Ln - off)
        out = np.zeros(len(P), bool)
        ii = np.where(ok)[0]
        for a in range(0, len(ii), 20000):
            i = ii[a:a + 20000]
            q = k[i]
            z0, z1 = S[1][q], S[2][q]
            y, z = P[i, 1][:, None], P[i, 2][:, None]
            c = (z0 > z) != (z1 > z)
            r, j = np.nonzero(c)                                  # sólo los lados que cruza la horizontal del punto (casi siempre 2)
            m = y[r, 0] < S[0][q[r], j] + (z[r, 0] - z0[r, j]) * S[3][q[r], j]
            out[i] = (np.bincount(r[m], minlength=len(i)) % 2) == 1
        return out


class Ctl:
    """Una superficie móvil de verdad (un lado): bisagra en el mundo, normal «arriba», y puntos de su piel."""

    def __init__(self, pl, kind, surf, c, side, n):
        self.pl, self.kind, self.surf, self.c, self.side = pl, kind, surf, c, side
        self.type = c.get("kind") or c["group"]
        t = (pl.d.get("tail") or {}).get("type")
        if kind == "htail" and surf.roll:
            self.type = "ruddervator"
        if self.type == "aileron" and pl.fw:
            self.type = "aileron"
        self.cid = c.get("cid") or {"aileron": "ailerons", "elevon": "elevons", "elevator": "elevator", "rudder": "rudder"}.get(c["group"], c["group"])
        self.id = f"{kind}.{self.cid}.{side}"
        self.sa, self.sb = float(c["sa"]), float(min(c["sb"], surf.L))
        self.spoiler = self.type == "spoiler"
        self.tail = t
        if self.spoiler:
            self._x = lambda s: c["hinge"] * surf.chord(s / surf.L)
        else:
            hf, _ = surf.hinge_fn(c["sa"], max(c["sb"], c["sa"] + 1), c["hinge"])
            self._x = lambda s: hf(s)[0] - surf.xle(s / surf.L)
            self._hf = hf
            if pl.foam is not None and surf.vert and not surf.v3:     # en los planos clásicos la bisagra de la deriva va justo a su fracción
                self._x = lambda s: c["hinge"] * surf.chord(s / surf.L)
        tl = pl.d.get("_tail") if pl.foam is not None else None
        if tl and kind == "htail" and tl["xh"] is not None:      # cola nueva de los clásicos (foam_tail): bisagra recta y corte en el centro
            if not tl["split"]:
                self._x = lambda s: tl["xh"] - surf.xle(s / surf.L)
            self.sa = min(max(self.sa, tl["horn_y"] - 7.0), 0.5 * self.sb)
        elif tl and kind == "vtail" and self.type == "rudder":
            self.sa = min(max(self.sa, tl["lift"]), 0.5 * self.sb)
        elif pl.foam is not None and pl.foam.horn.get(kind):
            lo, hi = pl.foam.horn[kind]
            self.sa = min(max(self.sa, lo - 7.0), 0.5 * self.sb)
            self.sb = max(min(self.sb, hi + 7.0), self.sa + 30.0)
        a, b = self.hinge_pt(self.sa), self.hinge_pt(self.sb)
        self.a, self.b = a, b
        e = _unit(b - a)
        if surf.vert:
            e = e if e[2] > 0 else -e
        else:
            e = e if e[1] < 0 else -e
        self.e = e                                      # +δ (mano derecha) = borde de fuga arriba / a la derecha
        m = 0.5 * (self.sa + self.sb)
        self.n = self.frame(m)[1]
        ch = surf.chord(m / surf.L)
        self.x_h = self._x(m)
        self.chord = (cx.SPOILER_W * ch) if self.spoiler else ch - self.x_h
        self.area = abs(self.sb - self.sa) * self.chord
        self.te = self.skin(m, self.x_h + self.chord * 0.98, 0)
        self.canard = surf.role == "canard"
        self.label = LABEL.get(self.type, "Mando")
        self.name = self._name()

    def _name(self):
        s = {"R": " derecho", "L": " izquierdo", "C": ""}[self.side]
        nm = self.label + s
        if self.kind in ("wing2", "wing3"):
            nm += " " + WHICH["wing2"].get(self.surf.role, "")
        elif self.kind == "wing" and any(k in self.pl.surfs for k in ("wing2", "wing3")) and self.type not in ("elevon",):
            r = {q.role for k, q in self.pl.surfs.items() if k in ("wing2", "wing3")}
            if "upper" in r:
                nm += " del ala inferior"
        return nm.strip()

    def _w(self, P):
        P = self.surf.to_world(P)
        return _my(P) if self.side == "L" else _v(P)

    def _d(self, v):
        """Dirección del marco plano → mundo."""
        v = _v(v)
        if self.surf.M is not None:
            v = self.surf.M[:3, :3] @ v
        return _my(v) if self.side == "L" else v

    def frame(self, s):
        """(cuerda, normal «arriba», envergadura hacia la punta) en el mundo, en la estación s."""
        _, ex, ey, ez = cx._frame(self.surf, s)
        return self._d(ex), self._d(ez), self._d(ey)

    def flat(self, s, x, z):
        return self.surf.place(s / self.surf.L, [[x, z]])[0]

    def thick(self, s, x):
        """(z del extradós, z del intradós) en el marco del perfil, a x mm del borde de ataque de la sección s."""
        return cx._zloc(self.surf, s, x) if self.pl.foam is None else self.pl.foam.thick(self, s, x)

    def skin(self, s, x, side):
        """Punto del mundo sobre la piel: side +1 extradós (derecha en la deriva), −1 intradós, 0 línea media."""
        zu, zl = self.thick(s, x)
        z = zu if side > 0 else zl if side < 0 else 0.5 * (zu + zl)
        return self._w(self.flat(s, x, z))

    def hinge_pt(self, s):
        """Punto del eje de la bisagra en la estación s (línea media; en foamboard, el papel que queda entero; spoiler: la piel de arriba)."""
        if self.spoiler:
            return self.skin(s, self._x(s), 1)
        if self.pl.foam is not None:                    # foamboard: la bisagra es el papel que queda entero: el de abajo o, en un mando en cuña, el de arriba
            return self.skin(s, self._x(s), 1 if self.pl.foam.wedge(self, s) else -1)
        X, q = self._hf(s)
        P = np.array([X, q, self.surf.z0 + s]) if self.surf.vert else np.array([X, s, q])
        return self._w(P)

    def gapless(self, s, side):
        """Distancia (normal) del eje de la bisagra a la piel del mando por ese lado, justo detrás de la bisagra."""
        x = self._x(s) + 1.5
        P = self.skin(s, x, side)
        return abs(float((P - self.hinge_pt(s)) @ self.frame(s)[1]))

    def piece_ids(self):
        """Ids de las piezas de /build que se mueven con este mando."""
        return self.pl.pieces_of(self)


class FoamFus:
    """Fuselaje de caja (foamboard) con la interfaz mínima de Fus: secciones rectangulares."""

    def __init__(self, X, a, top, bot, F):
        self.X, self.a, self.zt, self.zb = (np.asarray(q, float) for q in (X, a, top, bot))
        self.Ln, self.W, self.H, self.nose = float(self.X[-1]), float(2 * self.a.max()), F.H, getattr(F, "nose", 0.0)
        self.ty = float(getattr(F, "ty", 0.0) or 0.0)

    def _at(self, x):
        return tuple(float(np.interp(x, self.X, q)) for q in (self.a, self.zt, self.zb))

    def ab(self, x):
        a, t, b = self._at(x)
        return a, (t - b) / 2

    def zc(self, x):
        _, t, b = self._at(x)
        return (t + b) / 2

    def sec(self, x, off=0.0):
        a, t, b = self._at(x)
        a, h = max(a - off, 0.3), max((t - b) / 2 - off, 0.15)
        m = (t + b) / 2
        return np.array([[x, a, m - h], [x, a, m + h], [x, -a, m + h], [x, -a, m - h]])


def _bare(d):
    """Diseño sin servos, nombre ni pintura: lo que decide la geometría sobre la que se ponen."""
    d0 = copy.deepcopy({k: v for k, v in d.items() if k not in ("radio", "_foam", "name", "paint")})
    for k in SURFACES:
        w = d0.get(k) or {}
        for q in [w.get(n) for n in ("ailerons", "elevons", "elevator", "rudder")] + list(w.get("controls") or []):
            if isinstance(q, dict) and isinstance(q.get("servo"), dict):
                q["servo"] = {"on": False, "size": "9g", "at": 0.5}
    return d0


class FoamBase:
    """Planos de foamboard del avión SIN servos (una vez por diseño): de ahí salen las caras, las bisagras y la caja de verdad."""

    cache = OrderedDict()

    @classmethod
    def get(cls, d):
        d0 = _bare(d)
        from mech3d import foamboard as fb
        foam = d.get("_foam") or fb.foam_params({})
        key = ac._ck(d0, foam)
        if key not in cls.cache:
            cls.cache[key] = cls(dict(d0, name="", version=1), foam)
            while len(cls.cache) > 6:
                cls.cache.popitem(last=False)
        return cls.cache[key]

    def __init__(self, d, foam):
        from mech3d import foamboard as fb
        self.d, self.params, self.t = d, foam, float(foam["thickness"])
        ctx = fb._ctx()
        self.W, self.tr, self.plate, self.box = {}, {}, {}, None
        self.horn = {}                                       # {superficie: (desde, hasta)}: donde cabe el cuerno si el mando va cortado en diagonal
        self.v3 = d.get("type") != "flying_wing" and ac.is_v3(d)
        self.one = False                                     # (v3) ¿el plano corta el elevador en una sola placa, de lado a lado?
        if self.v3:
            from mech3d import foam_v3
            parts, _, _ = foam_v3.build(d, foam, ctx)
            self.box = ctx.get("box")
            for k, wc in ctx["W"].items():
                self.W[k], self.tr[k] = wc, [(a, b) for a, b, _ in wc.tr]
            for p in parts:
                i = p.__dict__.get("info")
                if isinstance(i, dict) and "zc" in i and p.group == "htail" and "htail" not in self.plate:
                    self.plate["htail"] = float(i["zc"]) - float(ac.surfaces(d)["htail"].z0)
                    if i.get("horn"):
                        self.horn["htail"] = i["horn"]
                    self.one = any(getattr(q, "group", "") == "ctrl" and not q.both and min(u[:, 0].min() for u in q.C) < -1.0 and max(u[:, 0].max() for u in q.C) > 1.0
                                   for q in p.__dict__.get("sols", []))
                if p.group == "vtail" and "vtail" not in self.plate and p.id.startswith(("vtail", "fin")):      # derivas corridas para apoyar en su viga
                    m = next((q.m for q in p.__dict__.get("sols", []) if hasattr(q, "C") and hasattr(q.m, "O")), None)
                    if m is not None:
                        self.plate["vtail"] = float(ac.surfaces(d)["vtail"].to_flat([m.O])[0][1])
        else:
            wc = fb.WingCtx(d, foam)
            if foam.get("wing_tech"):                             # técnicas nuevas de ala: la misma que dibujan los planos
                from mech3d import foam_wing
                foam_wing.setup_classic(wc, d, foam)
            _, tr = fb.wing_parts(wc, ctx)
            self.W["wing"], self.tr["wing"] = wc, [tuple(q) for q in tr]
        self.pod = foam["fuselage_method"] == "pod"

    def method(self, k):
        wc = self.W.get(k)
        return getattr(wc, "method", None) or self.params["wing_method"]

    def fus(self, F):
        if F is None:
            return None
        if self.box is not None and not getattr(self.box, "flat", 0):
            b = self.box
            top, bot = np.asarray(b.top, float), np.asarray(b.bot, float)
            X = np.unique(np.r_[b.X, np.linspace(b.X[0], b.X[-1], 80)])
            return FoamFus(X, np.interp(X, b.X, b.a), np.interp(X, top[:, 0], top[:, 1]), np.interp(X, bot[:, 0], bot[:, 1]), F)
        if self.box is not None:                                 # tabla de capas
            n = int(getattr(self.box, "flat", 0) or 2)
            X = np.linspace(0.0, F.Ln, 160)
            from mech3d import foam_v3
            return FoamFus(X, np.full(160, n * self.t / 2 if n > 1 else self.t), [foam_v3.body_top(F, x) for x in X], [foam_v3.body_bot(F, x) for x in X], F)
        w, L = self.d["wing"], F.Ln
        if self.pod:
            L = min(F.Ln, max(w["x"] + 0.75 * w["root_chord"], F.nose + 80))
        X = np.unique(np.r_[np.linspace(0.0, L, 140), [min(getattr(F, "xte", L), L)]])
        ab = [F.ab(x) for x in X]
        return FoamFus(X, [q[0] for q in ab], [F.H / 2] * len(X), [F.H / 2 - 2 * q[1] for q in ab], F)

    def wedge(self, ctl, s):
        """Mando en cuña de las alas nuevas (`foam_wing.ctl`: bisagra ARRIBA y ranura por debajo) en la estación s, o None."""
        wc = self.W.get(ctl.kind) if ctl.kind.startswith("wing") and not ctl.spoiler else None
        if wc is None or not wc.tech or wc.method != "ft_fold":
            return None
        from mech3d import foam_wing
        c = min(wc.ctrls, key=lambda q: abs(q["sa"] - ctl.sa) + abs(q["sb"] - ctl.sb), default=None)
        return foam_wing.ctl(wc, min(max(s, c["sa"]), c["sb"]), c) if c else None

    def thick(self, ctl, s, x):
        """Caras de arriba y de abajo de la espuma en el marco del perfil: alas nuevas = lo construido; ala plegada = intradós del perfil + un grosor;
        placas = planas."""
        if ctl.kind.startswith("wing"):
            wc = self.W.get(ctl.kind)
            if wc is not None and wc.tech and wc.method == "ft_fold" and not ctl.spoiler:
                from mech3d import foam_wing
                y = min(max(s, 0.0), wc.L)
                return float(foam_wing.face(wc, y, x, 1)), float(foam_wing.face(wc, y, x, -1))
            if self.method(ctl.kind) == "ft_fold":
                zu, zl = cx._zloc(ctl.surf, s, x)
                return (zu, zl) if ctl.spoiler or x < ctl._x(s) - 2 * self.t else (zl + self.t, zl)
            return self.t, 0.0
        z = self.plate.get(ctl.kind, 0.0)
        return z + self.t / 2, z - self.t / 2

    def pocket(self, pl, ctl, T, typ, at, pose="up", flip=False):
        """Hueco del servo en espuma: en el ala, el que dibujan los planos (WingCtx.servo_slot; acostado, servo_pose.espuma); en la cola, siempre de pie, un hueco
        que atraviesa la placa."""
        s, t = ctl.surf, self.t
        a, b = ctl.sa, min(ctl.sb, s.L)
        if pose == "flat" and ctl.kind.startswith("wing"):
            return self.flat(ctl, T, typ, at, flip)
        if ctl.kind.startswith("wing"):
            wc = self.W[ctl.kind]
            c = min(wc.ctrls, key=lambda q: abs(q["sa"] - ctl.sa) + abs(q["sb"] - ctl.sb), default=None)
            if c is None:
                return None, None, "ese mando no se hace en foamboard"
            y = a + at * (ctl.sb - a)                             # el mismo sitio en mm: en espuma el mando puede acabar antes (punta aparte)
            c = dict(c, servo={"on": True, "size": typ, "bay": True, "at": min(max((y - c["sa"]) / max(c["sb"] - c["sa"], 1e-6), 0.0), 1.0)})
            wc._servo_cache.clear()
            wc.SERVO_MM.setdefault(typ, (T["L"], T["W"]))
            for _ in range(2):                                    # dos vueltas: si una unión de tramos lo corre, la cuerda se mira en su sitio final
                for tr in self.tr[ctl.kind]:
                    sl = wc.servo_slot(c, tr, self.method(ctl.kind))
                    if sl is not None:
                        break
                wc._servo_cache.clear()
                if not isinstance(sl, dict):
                    break
                c["servo"]["at"] = min(max((0.5 * (sl["ya"] + sl["yb"]) - c["sa"]) / max(c["sb"] - c["sa"], 1e-6), 0.0), 1.0)
            if not isinstance(sl, dict):
                return None, None, "el servo no cabe entre el larguero y la bisagra"
            y, xm = 0.5 * (sl["ya"] + sl["yb"]), 0.5 * (sl["xf"] + sl["xb"])
            if self.method(ctl.kind) == "ft_fold":
                q = [cx._zloc(s, y, x) for x in (sl["xf"], xm, sl["xb"])]
                zl = min(v[1] for v in q)
                top = min(min(v[0] for v in q) - t, zl + T["ear_z"])      # el hueco es del cuerpo: las orejas apoyan por fuera, en el papel
            else:
                zl, top = 0.0, t
        else:
            h = T["L"] / 2 + 5
            y = min(max(a + at * (b - a), a + h), b - h) if b - a > 2 * h else 0.5 * (a + b)
            xh, c = ctl._x(y), s.chord(y / s.L)
            xb = max(xh - 14.0, 0.15 * c + T["W"])
            if xb > xh - t - 2:
                return None, None, "la placa de la cola es demasiado estrecha para ese servo"
            xm = xb - T["W"] / 2
            zu, zl = self.thick(ctl, y, xm)
            top = zu
        ex, n, ey = ctl.frame(y)
        o = ctl._w(ctl.flat(y, xm, top))
        dep = top - zl
        m = {"y": y, "depth": round(dep, 1), "protrude": round(max(T["H"] - dep, 0.0), 1), "full": T["H"] <= dep + 0.05, "xm": xm, "foam": True}
        return Pose(T, o, ey, -n, m), m, None

    def flat(self, ctl, T, typ, at, flip):
        """Acostado en el ala: (Pose, datos, motivo). El cuerpo entra por un corte de la cara de abajo y topa con la de arriba."""
        s, wc = ctl.surf, self.W[ctl.kind]
        c = min(wc.ctrls, key=lambda q: abs(q["sa"] - ctl.sa) + abs(q["sb"] - ctl.sb), default=None)
        if c is None:
            return None, None, "ese mando no se hace en foamboard"
        y, meth = ctl.sa + at * (ctl.sb - ctl.sa), self.method(ctl.kind)
        c = dict(c, servo={"on": True, "size": typ, "bay": True, "pose": "flat", "flip": flip, "at": min(max((y - c["sa"]) / max(c["sb"] - c["sa"], 1e-6), 0.0), 1.0)})
        sl = next((q for q in (servo_pose.espuma(wc, c, tr, meth, T) for tr in self.tr[ctl.kind]) if q is not None), None)
        if not isinstance(sl, dict):
            return None, None, sl or "no cabe acostado: ahí se unen dos trozos del ala"
        y = sl["yc"]
        xm = 0.5 * (sl["xf"] + sl["xb"]) + wc.xle(y) - s.xle(y / s.L)      # (en un ala elíptica el borde de ataque de espuma va recto por tramos)
        zl, top = wc.servo_faces(sl, meth)                          # lo que hay de verdad entre las dos pieles (WingCtx)
        dep = min(T["W"], max(top - zl, 0.0))
        ex, n, ey = ctl.frame(y)
        o = ctl._w(ctl.flat(y, xm, zl + dep - T["W"] / 2)) - ey * T["H"] / 2
        m = {"y": y, "depth": round(dep, 1), "protrude": round(max(T["W"] - dep, 0.0), 1), "full": T["W"] <= dep + 0.05, "xm": xm, "foam": True, "pose": "flat", "abajo": _r(-n, 7), "slot": sl}
        return Pose(T, o, -ex if flip else ex, ey, m), m, None


class Plane:
    """Diseño normalizado + superficies + fuselaje + mandos construidos igual que las piezas reales."""

    def __init__(self, d, kind="print3d"):
        self.d, self.kind = d, kind
        self.fw = d.get("type") == "flying_wing"
        self.warns = []
        self.v3 = not self.fw and ac.is_v3(d)
        self.clear = d["print"]["clear"]
        if self.fw:
            from mech3d import aircraft_fw as fw
            self.F = None
            self.surfs = OrderedDict(wing=fw.make_surf(d, fw._airfoils(d)))
            self.cuts = {"wing": fw.wing_cuts(d)}
        else:
            self.F = ac.make_fus(d)
            self.surfs = ac.surfaces(d)                          # (F0, más abajo: el fuselaje original; en foamboard F pasa a ser la caja)
            link = ac.tail_link(d, self.surfs, self.F) if self.v3 else None
            self.cuts = {k: (ac.surf_cuts(d, k, s, link) if self.v3 else d["cuts"].get(k, [])) for k, s in self.surfs.items()}
        self.wall = (d.get("fuselage") or {}).get("wall", 0.8)
        self.foam, self.F0 = None, self.F
        F0 = self.F
        if kind == "foamboard":
            self.foam = FoamBase.get(d)
            self.F = self.foam.fus(self.F)
            self.wall = self.foam.t
        self.fg = FusGrid(self.F, self.wall) if self.F is not None else None
        self.sg = {k: SurfGrid(s) for k, s in self.surfs.items()}
        self.raw = {}
        self.ctls = OrderedDict()
        for k, s in self.surfs.items():
            self.raw[k] = self._ctrls(k, s, F0)
            for c in self.raw[k]:
                for side in (("R", "L") if s.sides == 2 else ("C",)):
                    q = Ctl(self, k, s, c, side, len(self.ctls))
                    self.ctls[q.id] = q
        self._st = None

    def _ctrls(self, k, s, F):
        d, w = self.d, []
        if k in ("wing", "wing2", "wing3") and cx.is_list(d, k):
            out = cx.wing_controls(d, s, F, w, k, self.surfs if self.v3 else None)
        elif self.fw:
            from mech3d import aircraft_fw as fw
            c = fw.elevon_ctrl(d, s, w)
            out = [c] if c else []
        elif self.v3:
            c = ac._ctrl_v3(k, d, s, F, self.surfs, w)
            out = [c] if c else []
        else:
            other = self.surfs.get({"htail": "vtail", "vtail": "htail"}.get(k, ""))
            c = ac._ctrl_params(k, d, s, F, other, w)
            out = [c] if c else []
        self.warns += w
        if self.v3 and (d.get(k) or {}).get("spars"):               # largueros reales, para los huecos (como aircraft._build_surface_v3)
            f = d.get("fuselage") or {}
            if (d.get("engines") or {}).get("layout") == "edf" or f.get("kind") == "pod_boom" and k in ("htail", "vtail"):
                fn = ac._hook("wing_tools")                         # tubos que cruzan el centro (turbina, viga): ahí empiezan los largueros de verdad
                s.passes += [it[0].axis_m3d for it in (fn({q: v for q, v in d.items() if q != "_foam"}, k, s) or []) if getattr(it[0], "m3d_pass", False)]
            w0 = []
            s.spar_runs = [(q, a, b, A_, B_) for q in d[k].get("spars", []) for a, b, A_, B_ in ac._spar_runs(s, q, self.clear, w0, k)]
        if self.foam is None:
            ac._mnd().prepare(k, d, s, out, list(self.cuts.get(k, [])), [])
        return out

    def one_piece(self, c):
        """¿Los dos lados de este elevador salen de los planos de foamboard como UNA sola placa? (un servo y ningún alambre)"""
        if self.foam is None or c.kind != "htail":
            return False
        return self.foam.one if self.foam.v3 else not (self.d.get("_tail") or {}).get("split")

    def stats(self):
        if self._st is None:
            self._st = ac.flight_stats(self.d, False)
        return self._st

    def pieces_of(self, ctl):
        """Mismo reparto y numeración que aircraft._surface_pieces / aircraft_ctx.spoiler_pieces."""
        s, k = ctl.surf, ctl.kind
        st = [0.0] + list(self.cuts.get(k, [])) + [s.L]
        num, L = {}, s.L
        sfx = k[-1] if self.v3 and k in ("wing2", "wing3") else ""
        sd = ("R" if s.sides == 2 else "") if s.vert else "_R"
        out = []
        for c in [c for c in self.raw[k] if c.get("kind") != "spoiler"] + [c for c in self.raw[k] if c.get("kind") == "spoiler"]:
            if c.get("kind") == "spoiler":
                n = cx.spoiler_count(c, st)
            else:
                lo, hi = c["sa"] + c["gap"] / 2, L if c["sb"] >= L - 0.5 else c["sb"] - c["gap"] / 2
                n = len([x for x in st[1:-1] if lo + 40 <= x <= hi - 40]) + 1
            g = c["group"]
            for _ in range(n):
                num[g] = num.get(g, 0) + 1
                if c is ctl.c:
                    pid = f"{g}{sfx}{sd}_{num[g]}" if s.vert else f"{g}{sfx}{sd}{num[g]}"
                    if ctl.side == "L":
                        pid = pid.replace("R_", "L_") if s.vert else pid.replace("_R", "_L")
                    out.append(pid)
        return out


_planes: "OrderedDict[str, Plane]" = OrderedDict()
LOCK = threading.RLock()


def plane_of(d, kind="print3d"):
    """Plane del diseño, recordado: al mover un servo o cambiar un brazo el avión es el mismo y no hay que rehacerlo."""
    key = ac._ck(kind, _bare(d), d.get("_foam"), ac.DENSITY)
    with LOCK:
        if key in _planes:
            _planes.move_to_end(key)
            return _planes[key]
        pl = _planes[key] = Plane({k: v for k, v in d.items() if k != "radio"}, kind)
        while len(_planes) > 8:
            _planes.popitem(last=False)
        return pl


# ----------------------------------------------------------------------------------------------------------- dónde queda cada servo
class Pose:
    """Servo colocado: o = centro del fondo de la caja; u = largo (hacia el eje), v = ancho, w = hacia el brazo (eje de giro)."""

    def __init__(self, T, o, u, w, meta=None):
        self.T, self.o, self.u, self.w = T, _v(o), _unit(u), _unit(w)
        self.v = np.cross(self.w, self.u)
        self.meta = meta
        self.flat = bool(meta) and meta.get("pose") == "flat"                              # acostado (servo_pose.py)
        self.O = self.o + self.u * T["shaft_off"] + self.w * (T["H"] + T["shaft_h"])       # centro del brazo, sobre el eje
        self.center = self.o + self.w * T["H"] / 2

    def pts(self, ears=True, step=6.0, grow=0.0):
        """Puntos de la superficie de la caja (y de las orejas) para comprobar si cabe."""
        T, out = self.T, []
        def box(a, b, c0, c1):
            n = [max(2, int(math.ceil(q / step)) + 1) for q in (2 * a, 2 * b, c1 - c0)]
            U, V, W = np.meshgrid(np.linspace(-a, a, n[0]), np.linspace(-b, b, n[1]), np.linspace(c0, c1, n[2]), indexing="ij")
            m = (np.abs(np.abs(U) - a) < 1e-9) | (np.abs(np.abs(V) - b) < 1e-9) | (np.abs(W - c0) < 1e-9) | (np.abs(W - c1) < 1e-9)
            return np.c_[U[m], V[m], W[m]]
        q = [box(T["L"] / 2 + grow, T["W"] / 2 + grow, -grow, T["H"] + grow)]
        if ears:
            q.append(box(T["ears"] / 2, T["W"] / 2, T["ear_z"], T["ear_z"] + T["ear_t"]))
        q = np.vstack(q)
        return self.o + q[:, :1] * self.u + q[:, 1:2] * self.v + q[:, 2:] * self.w

    def json(self):
        T = self.T
        return {"o": _r(self.o, 3), "u": _r(self.u, 6), "v": _r(self.v, 6), "w": _r(self.w, 6), "center": _r(self.center, 3),
                "shaft": {"o": _r(self.O, 3), "axis": _r(self.w, 6)},
                "box": {k: T[k] for k in ("L", "W", "H", "ears", "ear_t", "ear_z", "shaft_off", "shaft_h", "arm_w", "arm_t")}}


TURN = {"up": (0, 0, 1.0), "down": (0, 0, -1.0), "right": (0, 1.0, 0), "left": (0, -1.0, 0)}


def pocket(pl, ctl, typ, at, xc=None, pose="up", flip=False):
    """Hueco del servo tal como lo hace la geometría: de pie, aircraft_ctx.servo_pocket; acostado, servo_pose.impreso. `flip` = el eje mira hacia delante (de pie,
    hacia el centro). Devuelve (Pose | None, meta | None, motivo)."""
    if pose == "flat" and ctl.spoiler:
        return None, None, "el servo de un spoiler va de pie: empuja la tapa hacia arriba"
    if pl.foam is not None:
        if ctl.spoiler:
            return None, None, "en foamboard el spoiler se deja fijo (no hay sitio para su enlace)"
        q, m, why = pl.foam.pocket(pl, ctl, servo_type(typ), typ, min(max(float(at), 0.0), 1.0), pose, flip)
        return (Pose(q.T, q.o, -q.u, q.w, m) if q is not None and flip and not q.flat else q), m, why
    s, c = ctl.surf, dict(ctl.c)
    c["servo"] = {"on": True, "size": typ, "at": min(max(float(at), 0.0), 1.0), "bay": True, **ac._mnd().servo_opts({"xc": xc})}
    w = []
    if pose == "flat":
        c["servo"].update(pose="flat", flip=flip)
        m = servo_pose.impreso(ctl.kind, pl.d, s, c, pl.raw[ctl.kind], list(pl.cuts.get(ctl.kind, [])), w)
        if m is None:
            return None, None, (w or ["no cabe acostado"])[0]
        T = servo_type(typ)
        Xf, Xb, g, H, nl, nt = m["pocket"]
        O, ex, ey, ez = cx._frame(s, m["y"])
        m["abajo"] = _r(ctl._d(-ez), 7)
        o = O + 0.5 * (Xf + Xb) * ex + (g - H / 2) * ey + (nt - T["W"] / 2) * ez      # el canto de arriba apoya en el techo del hueco
        return Pose(T, ctl._w(o), ctl._d(-ex if flip else ex), ctl._d(ey), m), m, None
    r = cx.servo_pocket(ctl.kind, pl.d, s, c, pl.raw[ctl.kind], list(pl.cuts.get(ctl.kind, [])), [], w, None)
    if r is None:
        return None, None, (w or ["no cabe"])[0]
    m = r[2]
    T = servo_type(typ)
    Xf, Xb, g, Ls, nl, nt = m["pocket"]
    O, ex, ey, ez = cx._frame(s, m["y"])
    o = O + 0.5 * (Xf + Xb) * ex + g * ey + nt * ez                 # el fondo de la caja apoya en el fondo del hueco
    q = Pose(T, ctl._w(o), ctl._d(-ey if flip else ey), ctl._d(-ez), m)
    return q, m, None


def pocket_y(ctl, P):
    """Fracción `at` del mando para un punto del mundo (lo que usa la página al arrastrar)."""
    P = _my(P) if ctl.side == "L" else _v(P)
    f = ctl.surf.to_flat(P)
    s = f[2] - ctl.surf.z0 if ctl.surf.vert else f[1]
    return min(max((float(s) - ctl.sa) / max(ctl.sb - ctl.sa, 1e-6), 0.0), 1.0)


def fuselage_pose(typ, pos, turn="up", flip=False):
    """Servo dentro del fuselaje: pos = centro de la caja; el largo va a lo largo del avión, con el eje hacia la cola (flip: hacia el morro)."""
    T = servo_type(typ)
    w = _v(TURN.get(turn, TURN["up"]))
    u = np.array([-1.0 if flip else 1.0, 0, 0])
    return Pose(T, _v(pos) - w * T["H"] / 2, u, w)


def arm_ref(pose, mount, side):
    """Dirección del brazo en neutro: a lo ancho (ala, cola: a lo largo de la envergadura; fuselaje: hacia un lado, o arriba/abajo)."""
    if pose.flat:                                                 # acostado: el brazo sale hacia abajo, por la ranura
        return _v(pose.meta["abajo"]) * side
    if mount == "fuselage":
        return pose.v * 1.0 * side if abs(pose.w[2]) > 0.5 and pose.v[1] > 0 else (-pose.v * side if abs(pose.w[2]) > 0.5 else _v([0, 0, 1.0]) * side)
    return pose.u * side


def make_link(pl, ctl, pose, mount, arm, horn):
    """Link + datos del cuerno. arm = {len, side, angle0}; horn = {h, at, x_off, side}."""
    a = arm_ref(pose, mount, 1 if arm.get("side", 1) >= 0 else -1)
    a = rot(a, pose.w, math.radians(float(arm.get("angle0") or 0.0)))
    A0 = pose.O + a * float(arm["len"])
    s = horn_s(ctl, horn.get("at"), A0)
    ex, n, ey = ctl.frame(s)
    sg = 1.0 if horn.get("side", -1) >= 0 else -1.0
    P = ctl.hinge_pt(s)
    H0 = P + n * sg * float(horn["h"]) + ex * float(horn.get("x_off") or 0.0)
    L = Link(pose.O, pose.w, A0, ctl.a, ctl.e, H0)
    return L, s


def horn_s(ctl, at, A0=None):
    """Estación (mm) del cuerno: la fracción `at` del mando o, si es None, justo detrás del agujero del brazo."""
    m = min(7.0, 0.25 * (ctl.sb - ctl.sa))
    lo, hi = ctl.sa + m, ctl.sb - m
    if getattr(ctl.pl.F, "ty", 0.0) and ctl.type == "elevator":      # dos cuerpos: el cuerno va en la punta de fuera, y su base (de 8,1 mm hacia ese lado) no puede asomar del mando
        hi = max(lo, ctl.sb - 9.5)
    if at is None:
        f = ctl.surf.to_flat(_my(A0) if ctl.side == "L" else _v(A0))
        s = float(f[2] - ctl.surf.z0 if ctl.surf.vert else f[1])
    else:
        s = ctl.sa + float(at) * (ctl.sb - ctl.sa)
    return min(max(s, lo), hi)


def pin_d(rod):
    """Diámetro de lo que entra en el agujero del cuerno: el alambre, o la punta de alambre de 1,5 mm de una varilla de carbono."""
    return 1.5 if rod["kind"] == "carbon" else rod["d"]


def horn_min(ctl, s, side):
    """Altura mínima del agujero sobre el eje de la bisagra: piel + base del cuerno + sitio para la varilla."""
    return max(ctl.gapless(s, side) + 5.5, 10.0)


# ----------------------------------------------------------------------------------------------------------- bloque `radio` del diseño
MIXES = ("auto", "normal", "flaperon")
MOUNTS = ("wing", "tail", "fuselage")


def _id(v, d):
    s = "".join(ch for ch in str(v or "") if ch.isalnum() or ch in "_-.")[:40]
    return s or d


def _num(v, d, lo, hi):
    return round(ac._f(v, d, lo, hi), 4)


def _xyz(p, lim=20000.0):
    if isinstance(p, (list, tuple)) and len(p) == 3:
        p = dict(zip("xyz", p))
    if not isinstance(p, dict):
        return None
    try:
        q = {k: round(float(p[k]), 3) for k in "xyz"}
    except (KeyError, TypeError, ValueError):
        return None
    return q if all(math.isfinite(v) and abs(v) < lim for v in q.values()) else None


def normalize(raw):
    """Bloque `radio` validado con todos sus campos, o None si el diseño no lo trae o está apagado."""
    if not isinstance(raw, dict) or not ac._b(raw.get("on"), True):
        return None
    T, out = table(), {"on": True, "mode": 1 if raw.get("mode") == 1 else 2}
    out["mix"] = raw.get("mix") if raw.get("mix") in MIXES else "auto"
    servos, seen = [], set()
    for i, s in enumerate((raw.get("servos") if isinstance(raw.get("servos"), list) else [])[:24]):
        if not isinstance(s, dict):
            continue
        sid = _id(s.get("id"), f"servo{i + 1}")
        if sid in seen:
            sid = f"{sid}_{i + 1}"
        seen.add(sid)
        ty = s.get("type") if s.get("type") in T["types"] else "9g"
        a = s.get("arm") if isinstance(s.get("arm"), dict) else {}
        q = {"id": sid, "type": ty, "mount": s.get("mount") if s.get("mount") in MOUNTS else "wing",
             "surface": s.get("surface") if s.get("surface") in SURFACES else None, "at": None if s.get("at") is None else round(ac._f(s["at"], 0.5, 0, 1), 7),
             "pos": _xyz(s.get("pos")), "side": s.get("side") if s.get("side") in ("R", "L", "C") else "C",
             "turn": s.get("turn") if s.get("turn") in TURN else "up", "flip": ac._b(s.get("flip"), False),
             "ch": int(_num(s.get("ch"), i + 1, 1, 32)), "reverse": ac._b(s.get("reverse"), False),
             "arm": {"len": _num(a.get("len"), T["types"][ty]["holes"][1], 3, 60), "side": -1 if _num(a.get("side"), 1, -1, 1) < 0 else 1,
                     "angle0": _num(a.get("angle0"), 0, -90, 90)}, "links": []}
        q.update(ac._mnd().servo_opts(s))                      # (sitio en la cuerda y postura, si vienen)
        if q["mount"] == "fuselage":                              # dentro del cuerpo, siempre de pie, atornillado a su bandeja
            q.pop("pose", None)
        elif q.get("pose") == "flat":
            q["arm"]["side"] = 1                                  # el brazo de uno acostado sólo sale hacia abajo
        H = T["types"][ty]["holes"]
        q["arm"]["hole"] = min(range(len(H)), key=lambda k: abs(H[k] - q["arm"]["len"]))
        servos.append(q)
    links, seen = [], set()
    by = {s["id"]: s for s in servos}
    for i, l in enumerate((raw.get("links") if isinstance(raw.get("links"), list) else [])[:32]):
        if not isinstance(l, dict) or l.get("servo") not in by:
            continue
        lid = _id(l.get("id"), f"link{i + 1}")
        if lid in seen:
            lid = f"{lid}_{i + 1}"
        seen.add(lid)
        r = l.get("rod") if isinstance(l.get("rod"), dict) else {}
        h = l.get("horn") if isinstance(l.get("horn"), dict) else {}
        kd = r.get("kind") if r.get("kind") in T["rods"] else "wire"
        sd = h.get("side", -1)
        sd = {"up": 1, "right": 1, "down": -1, "left": -1}.get(sd, sd) if isinstance(sd, str) else sd
        links.append({"id": lid, "servo": l["servo"], "control": _id(l.get("control"), ""), "rod": {"kind": kd, "d": _num(r.get("d"), T["rods"][kd]["d"][0], 0.4, 8)},
                      "horn": {"h": _num(h.get("h"), 14, 4, 80), "at": None if h.get("at") is None else round(ac._f(h["at"], 0.5, 0, 1), 7),
                               "x_off": _num(h.get("x_off"), 0, -15, 15), "side": -1 if ac._f(sd, -1, -1, 1) < 0 else 1,
                               "hole": int(_num(h.get("hole"), 0, 0, HORN_HOLES - 1))}})
        by[l["servo"]]["links"].append(lid)
    pair = {}
    for s in servos:                                              # ala y cola: el lado izquierdo es el espejo del derecho (mismo hueco)
        if s["mount"] != "fuselage" and s["links"]:
            c = next(l["control"] for l in links if l["id"] == s["links"][0])
            pair[c] = s
    for c, s in pair.items():
        o = pair.get(c[:-1] + "R") if c.endswith(".L") else None
        if o is not None:
            s.update(type=o["type"], at=o["at"], flip=o["flip"], mount=o["mount"],
                     pos=None if o["pos"] is None else {"x": o["pos"]["x"], "y": -o["pos"]["y"], "z": o["pos"]["z"]})
            s.pop("xc", None)
            s.pop("pose", None)
            s.update(ac._mnd().servo_opts(o))
    out["servos"], out["links"] = servos, links
    ch = raw.get("channels") if isinstance(raw.get("channels"), dict) else {}
    out["channels"] = {_id(k, "x"): int(_num(v, 1, 1, 32)) for k, v in list(ch.items())[:32]} or {"ail": 1, "ele": 2, "thr": 3, "rud": 4}
    tr = raw.get("travel") if isinstance(raw.get("travel"), dict) else {}
    out["travel"] = {k: _num(tr.get(k), v, 3, 70) for k, v in TRAVEL.items()}
    ex = raw.get("expo") if isinstance(raw.get("expo"), dict) else {}
    out["expo"] = {k: _num(ex.get(k), 0.25, 0, 0.9) for k in ("ail", "ele", "rud")}
    out["diff"] = _num(raw.get("diff"), 0.3, 0, 0.9)
    el = raw.get("electronics") if isinstance(raw.get("electronics"), dict) else {}
    out["electronics"] = {}
    for k in ("battery", "esc", "rx", "battery2", "esc2"):        # (los «2», sólo con dos cuerpos: los del izquierdo)
        p = _xyz(el.get(k))
        if p:
            g = (el[k].get("g") if isinstance(el.get(k), dict) else None)
            out["electronics"][k] = dict(p, **({"g": _num(g, 20, 0, 5000)} if g is not None else {}))
    if raw.get("solo") is True:                                   # nadie abrió «Servos y mandos»: son los que el avión enseña puestos (véase resolve)
        out["solo"] = True
    if isinstance(raw.get("auto"), str) and raw["auto"]:          # puesto por auto_radio y sin tocar: sigue al avión (véase resolve)
        out["auto"] = raw["auto"][:40]
    return out


def attach(D, o):
    """Gancho de aircraft.normalize_design: conserva `radio` y enciende el hueco de cada servo del ala o la cola (los hace aircraft_ctx)."""
    r = normalize(D.get("radio"))
    if r is None:
        return o
    o["radio"] = r
    by = {l["id"]: l for l in r["links"]}
    for s in r["servos"]:
        if s["mount"] == "fuselage" or not s["links"]:
            continue
        p = by[s["links"][0]]["control"].split(".")
        if len(p) != 3:
            continue
        w = o.get(p[0]) or {}
        dst = w.get({"ailerons": "ailerons", "elevons": "elevons", "elevator": "elevator", "rudder": "rudder"}.get(p[1], "")) \
            if not isinstance(w.get("controls"), list) else next((c for c in w["controls"] if c["id"] == p[1]), None)
        if "xc" not in s and isinstance(dst, dict):              # puesto a mano en el panel del mando y no en el del servo: vale igual (la postura no: su brazo y su cuerno son otros)
            s.update({k: v for k, v in ac._mnd().servo_opts(dst.get("servo")).items() if k == "xc"})
        if p[2] == "L":                                          # el lado izquierdo es el espejo del derecho
            continue
        if isinstance(dst, dict):
            if s["at"] is None and s["pos"] is not None:         # arrastrado en 3D: se proyecta sobre el mando
                c = Plane({k: v for k, v in o.items() if k != "radio"}).ctls.get(by[s["links"][0]]["control"])
                s["at"] = round(pocket_y(c, [s["pos"][k] for k in "xyz"]), 4) if c is not None else None
            dst["servo"] = {"on": True, "size": s["type"], "at": round(0.5 if s["at"] is None else s["at"], 7), "bay": True, **ac._mnd().servo_opts(s)}
    return o


# ----------------------------------------------------------------------------------------------------------- mezclas y simulación
def mix_of(ctl, radio):
    """Grados que pide cada palanca a tope (+1) a este mando. Palancas: ail + = derecha, ele + = atrás (morro arriba), rud + = derecha,
    flap y spoiler 0…1. `flap` baja el borde de fuga (negativo)."""
    T, k = radio["travel"], {}
    s = -1.0 if ctl.side == "L" else 1.0                        # palanca a la derecha: el alerón derecho sube y el izquierdo baja
    t = ctl.type
    if t in ("aileron", "flaperon", "elevon"):
        k["ail"] = s * T["ail"]
    if t == "flaperon" or (t == "aileron" and radio["mix"] == "flaperon"):
        k["flap"] = -0.5 * T["flap"]
    if t == "flap":
        k["flap"] = -T["flap"]
    if t == "spoiler":
        k["spoiler"] = T["spoiler"]
    if t == "elevon" or t == "ruddervator":
        k["ele"] = T["ele"]
    if t == "elevator":
        k["ele"] = -T["ele"] if ctl.canard else T["ele"]        # el canard baja su borde de fuga para levantar el morro
    if t == "rudder":
        k["rud"] = T["rud"]
    if t == "ruddervator":
        k["rud"] = math.copysign(T["rud"], ctl.n[1])            # hacia la derecha: el lado cuya normal «arriba» mira a la derecha sube
    return k


def _diff(t, diff):
    return t * (1.0 - diff) if t < 0 else t


def demand(mix, diff, rng, st):
    """Ángulo pedido (grados) para las palancas st = {ail, ele, rud, flap, spoiler}: suma de mezclas, diferencial y tope."""
    v = 0.0
    for k, g in mix.items():
        x = g * float(st.get(k, 0.0) or 0.0)
        v += _diff(x, diff) if k == "ail" else x
    return min(max(v, rng[0]), rng[1])


def mix_range(mix, diff):
    """[mínimo, máximo] del mando con todas las palancas a tope, acotado a MIX_CAP × su mayor recorrido si hay mezcla."""
    lo = hi = m = 0.0
    for k, g in mix.items():
        for x in ((g, -g) if k in ("ail", "ele", "rud") else (g,)):
            y = _diff(x, diff) if k == "ail" else x
            lo, hi = lo + min(y, 0.0), hi + max(y, 0.0)
        m = max(m, abs(g))
    cap = MIX_CAP * m if len(mix) > 1 else m
    return [round(max(lo, -cap), 4), round(min(hi, cap), 4)]


def servo_angle(L, cmd, rng, reverse):
    """Giro del servo (grados) para el ángulo pedido: la emisora manda en proporción a cada tope (lo que se ajusta en «Salidas»).
    `reverse` elige hacia dónde gira de verdad: si no coincide con lo que necesita el enlace, el mando se mueve al revés."""
    up, dn = L["th_up"], L["th_dn"]
    if cmd >= 0:
        t = up * (cmd / rng[1]) if rng[1] > 1e-9 else 0.0
    else:
        t = dn * (cmd / rng[0]) if rng[0] < -1e-9 else 0.0
    return t if (L["dir"] > 0) != bool(reverse) else -t


def simulate(res, st):
    """Ángulos de todo para una posición de palancas, a partir de la respuesta de check() → {controls: {id: δ}, servos: {id: θ}, bound: [ids]}."""
    out, sv, bound = {}, {}, []
    ctl = {c["id"]: c for c in res["controls"]}
    links = {l["id"]: l for l in res["links"]}
    for s in res["servos"]:
        for i, lid in enumerate(s["links"]):
            l = links.get(lid)
            if l is None or not l.get("ok"):
                continue
            c = ctl[l["control"]]
            L = l["_L"] if "_L" in l else link_from_json(l["geo"])
            if i == 0:
                t = servo_angle(l, demand(c["mix"], res["radio"]["diff"], c["range"], st), c["range"], s["reverse"])
                lim = l["geo"]["th_lim"]
                t2 = min(max(t, max(lim[0], -SERVO_MAX)), min(lim[1], SERVO_MAX))
                if abs(t2 - t) > 1e-6:
                    bound.append(lid)
                sv[s["id"]] = t2
            de = L.delta(sv[s["id"]])
            if de is None:
                bound.append(lid)
                de = 0.0
            out[c["id"]] = de
    for c in res["controls"]:
        f = c.get("follows")
        if f and f["id"] in out:
            out[c["id"]] = out[f["id"]] * f["ratio"]
        out.setdefault(c["id"], 0.0)
    return {"controls": out, "servos": sv, "bound": bound}


def link_from_json(g):
    a, h = g["arm"], g["horn"]
    return Link(a["c"], a["axis"], g["A0"], h["c"], h["axis"], g["H0"])


# ----------------------------------------------------------------------------------------------------------- resolver el bloque
SKEW_MAX = 18.0                  # grados fuera del plano del brazo o del cuerno que aguanta un doblez en Z o un clevis


def skew(L):
    """Cuánto se sale la varilla (grados, en neutro) del plano en que gira el brazo o del plano en que gira el cuerno: el peor de los dos."""
    u = _unit(L.H0 - L.A0)
    return max(math.degrees(math.asin(min(1.0, abs(float(u @ np.cross(c[1], c[2])))))) for c in (L.arm, L.horn))


def solve_link(L, rng):
    """Giros del servo para los topes [mín, máx] del mando y hacia dónde tiene que girar para subirlo. None = no llega."""
    up = L.theta(rng[1]) if rng[1] > 1e-9 else 0.0
    dn = L.theta(rng[0]) if rng[0] < -1e-9 else 0.0
    reach = up is not None and dn is not None
    lo, hi = L.th_lim
    for t in (up, dn):
        if t is None or not lo - 1e-6 <= t <= hi + 1e-6:
            reach = False
    d = 1 if L.gain0 >= 0 else -1
    if up is None:
        up = hi if d > 0 else lo
    if dn is None:
        dn = lo if d > 0 else hi
    return {"th_up": round(float(up), 4), "th_dn": round(float(dn), 4), "dir": d, "reach": bool(reach)}


class Res:
    """Bloque `radio` resuelto sobre el avión: poses, enlaces y mandos."""

    def __init__(self, pl, radio):
        self.pl, self.radio = pl, radio
        self.pose, self.link, self.fail, self.at, self.ls = {}, {}, {}, {}, {}
        by = {l["id"]: l for l in radio["links"]}
        for s in radio["servos"]:
            ls = [by[i] for i in s["links"] if i in by]
            ctl = pl.ctls.get(ls[0]["control"]) if ls else None
            try:
                self._servo(s, ls, ctl)
            except Exception as e:                              # un dato raro no debe tumbar la respuesta: se dice y se sigue
                self.fail[s["id"]] = f"no se pudo calcular ({type(e).__name__})"
        self.follow = {}
        used = {l["control"] for l in radio["links"] if l["id"] in self.link}
        for c in pl.ctls.values():
            if c.id in used:
                continue
            o = c.id[:-1] + ("L" if c.side == "R" else "R")
            if c.type == "elevator" and o in used:
                one = pl.one_piece(c)
                self.follow[c.id] = {"id": o, "ratio": 1.0, "how": "una sola pieza" if one else "varilla en U"}
                if not one:
                    ss = [self.ls[l["id"]] for l in radio["links"] if l["control"] == o and l["id"] in self.ls]
                    w, why = u_wire(pl, Space(pl), c, ss, mix_range(mix_of(c, radio), radio["diff"]))
                    self.follow[c.id].update(wire=w, why=why)

    def _servo(self, s, ls, ctl):
        pl = self.pl
        if s["mount"] == "fuselage":
            if s["pos"] is None:
                self.fail[s["id"]] = "falta decir dónde va dentro del fuselaje"
                return
            q = fuselage_pose(s["type"], [s["pos"][k] for k in "xyz"], s["turn"], s["flip"])
        else:
            if ctl is None:
                self.fail[s["id"]] = "no está unido a ningún mando"
                return
            at = s["at"]
            if at is None and s["pos"] is not None:
                at = pocket_y(ctl, [s["pos"][k] for k in "xyz"])
            at = 0.5 if at is None else at
            q, m, why = pocket(pl, ctl, s["type"], at, s.get("xc"), s.get("pose"), s["flip"])
            if q is None:
                self.fail[s["id"]] = why
                return
            self.at[s["id"]] = round((m["y"] - ctl.sa) / (ctl.sb - ctl.sa), 7)
        self.pose[s["id"]] = q
        for l in ls:
            c = pl.ctls.get(l["control"])
            if c is None:
                self.fail[l["id"]] = "ese mando no existe en este avión"
                continue
            L, st = make_link(pl, c, q, s["mount"], s["arm"], l["horn"])
            self.link[l["id"]] = L
            self.ls[l["id"]] = st

    def json(self):
        pl, R = self.pl, self.radio
        ctls, servos, links = [], [], []
        for c in pl.ctls.values():
            m = mix_of(c, R)
            ctls.append({"id": c.id, "surface": c.kind, "cid": c.cid, "side": c.side, "type": c.type, "name": c.name, "pieces": c.piece_ids(),
                         "hinge": {"a": _r(c.a, 3), "b": _r(c.b, 3), "e": _r(c.e, 7)}, "n": _r(c.n, 5), "te": _r(c.te, 3), "chord": round(c.chord, 2),
                         "area_mm2": round(c.area, 1), "span": [round(c.sa, 2), round(c.sb, 2)], "mix": {k: round(v, 3) for k, v in m.items()},
                         "range": mix_range(m, R["diff"]), "follows": self.follow.get(c.id)})
        rng = {c["id"]: c["range"] for c in ctls}
        for s in R["servos"]:
            q = self.pose.get(s["id"])
            T = servo_type(s["type"])
            j = dict(copy.deepcopy(s), ok=q is not None, why=self.fail.get(s["id"]), name=T["name"], g=T["g"], holes=T["holes"])
            if q is not None:
                j["pos"] = {k: round(float(v), 3) for k, v in zip("xyz", q.center)}
                if s["mount"] != "fuselage":
                    j["at"] = self.at[s["id"]]
                    j["pocket"] = {"depth": q.meta["depth"], "protrude": q.meta["protrude"], "full": q.meta["full"], "xc": q.meta.get("xc")}
                    j["pose"] = "flat" if q.flat else "up"
                j["frame"] = q.json()
            servos.append(j)
        for l in R["links"]:
            L = self.link.get(l["id"])
            j = dict(copy.deepcopy(l), ok=L is not None, why=self.fail.get(l["id"]) or self.fail.get(l["servo"]))
            if L is not None:
                j.update(solve_link(L, rng[l["control"]]))
                j["geo"], j["len"], j["_L"] = L.json(), round(L.len, 2), L
                c = pl.ctls[l["control"]]
                j["horn"]["s"] = round(self.ls[l["id"]], 3)
                j["horn"]["at"] = round((self.ls[l["id"]] - c.sa) / (c.sb - c.sa), 7)
                ex, n, ey = c.frame(self.ls[l["id"]])
                j["horn"]["frame"] = {"o": _r(c.hinge_pt(self.ls[l["id"]]), 3), "x": _r(ex, 6), "n": _r(n * l["horn"]["side"], 6), "y": _r(ey, 6)}
                h0 = min(l["horn"]["h"], horn_min(c, self.ls[l["id"]], l["horn"]["side"]))
                base = max(l["horn"]["h"] - HOLE_STEP * l["horn"]["hole"], h0)
                j["horn"]["holes"] = [round(base + HOLE_STEP * i, 2) for i in range(HORN_HOLES)]
            links.append(j)
        return {"radio": R, "controls": ctls, "servos": servos, "links": links}


def strip(o):
    """Quita lo interno (claves con _) para mandarlo por JSON."""
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if not (isinstance(k, str) and k.startswith("_"))}
    if isinstance(o, (list, tuple)):
        return [strip(v) for v in o]
    if isinstance(o, np.generic):
        return o.item()
    return o


# ----------------------------------------------------------------------------------------------------------- ¿cabe? ¿choca algo?
def rod_size(ln, kind=None):
    """Varilla para ese largo: alambre si es corta, carbono si es larga."""
    if kind != "carbon" and ln <= 230:
        return {"kind": "wire", "d": 1.2 if ln <= 120 else 1.5}
    return {"kind": "carbon", "d": 2.0 if ln <= 330 else 3.0 if ln <= 640 else 4.0}


def rod_free(rod):
    """Largo máximo sin guía (mm) para que no se doble al empujar."""
    f = table()["rods"][rod["kind"]]["free"]
    k = min(f, key=lambda q: abs(float(q) - rod["d"]))
    return float(f[k])


class Space:
    """Lo que ocupa sitio en el avión: fuselaje, superficies, turbina, tubos de cola y hélices. Para miles de puntos a la vez."""

    def __init__(self, pl):
        self.pl = pl
        d, F = pl.d, pl.F0                                       # turbina, tubos y motores salen del fuselaje original (la caja de espuma no los sabe)
        self.cyl, self.disc, self.boom = [], [], []            # (p0, p1, r) macizos dentro / tubos de cola; discos de hélice (centro, r)
        if pl.v3 and F is not None and getattr(F, "v3", False):
            from mech3d import aircraft_body as bd
            g = bd.edf_data(d, F)
            if g:
                self.cyl.append((_v([g["Xi"] - 5, 0, g["z"]]), _v([F.Ln + 5, 0, g["z"]]), g["D"] / 2 + 3.5, "la turbina y su tubo"))
            try:
                b = bd.boom_data(d, F, pl.surfs)
                if b:
                    for sg in ((1, -1) if b["sides"] == 2 else (0,)):
                        y = b["y"] * sg
                        self.boom.append((_v([b["x0"], y, b["z"]]), _v([b["x1"], y, b["z"]]), b["d"] / 2 + 1.0, "el tubo de la cola"))
                for m in bd.motors(d, F, pl.surfs):
                    if m.get("prop_x") is None:
                        continue
                    n = m.get("n") or {}
                    D = n.get("prop_d") or (d.get("engines") or {}).get("prop_d") or 200.0
                    for sg in ((1, -1) if m["sides"] == 2 else (1,)):
                        self.disc.append((float(m["prop_x"]), m["y"] * sg, m["z"], D / 2 + 6))
            except Exception:
                pass
        elif pl.fw and d["motor"]["mount"] == "pusher":
            w = d["wing"]
            self.disc.append((w["x"] + d["motor"]["x_frac"] * w["root_chord"] + 30, 0.0, w["z"], d["motor"]["prop_d"] / 2 + 6))
        self.free = pl.surfs

    def surf_hit(self, P, grow, skip=()):
        """Máscara de puntos dentro de alguna superficie + nombre de la primera."""
        P = _v(P).reshape(-1, 3)
        out, name = np.zeros(len(P), bool), None
        for k, g in self.pl.sg.items():
            if k in skip:
                continue
            m = g.inside(P, grow)
            if g.s.sides == 2:
                m |= g.inside(_my(P), grow)
            if m.any() and name is None:
                name = k
            out |= m
        return out, name

    def cyl_hit(self, P, lst, grow=0.0):
        P = _v(P).reshape(-1, 3)
        out, name = np.zeros(len(P), bool), None
        for a, b, r, nm in lst:
            u = b - a
            L = float(np.linalg.norm(u))
            u = u / max(L, 1e-9)
            t = (P - a) @ u
            q = np.linalg.norm(P - a - t[:, None] * u, axis=1)
            m = (t > -grow) & (t < L + grow) & (q < r + grow)
            if m.any() and name is None:
                name = nm
            out |= m
        return out, name

    def disc_hit(self, A, B):
        """¿El segmento A→B atraviesa el disco de una hélice?"""
        for x, y, z, r in self.disc:
            if (A[0] - x) * (B[0] - x) < 0:
                t = (x - A[0]) / (B[0] - A[0])
                Q = A + (B - A) * t
                if math.hypot(Q[1] - y, Q[2] - z) < r:
                    return True
        return False


SNAME = {"wing": "el ala", "wing2": "la otra ala", "wing3": "la tercera ala", "htail": "el estabilizador", "vtail": "la deriva"}


def rod_check(sp, L, mount, r, thetas=(0.0,), n=0, detail=True):
    """Recorrido de la varilla: {'hits': [nombres], 'exit': {p, dir, len} | None, 'cross': nº de veces que cruza la piel del fuselaje}."""
    pl = sp.pl
    hits, ex, cross = [], None, 0
    for th in thetas:
        de = L.delta(th)
        if de is None:
            continue
        A, H = L.A(th), L.H(de)
        k = n or int(min(max(L.len / 2.5, 24), 260))
        t = np.linspace(0.0, 1.0, k)
        P = A + (H - A) * t[:, None]
        m, nm = sp.surf_hit(P, r + 0.4)
        if m.any() and SNAME.get(nm, nm) not in hits:
            hits.append(SNAME.get(nm, nm))
        m, nm = sp.cyl_hit(P, sp.boom, r + 0.5)
        if m.any() and nm not in hits:
            hits.append(nm)
        if sp.disc_hit(A, H) and "la hélice" not in hits:
            hits.append("la hélice")
        if pl.fg is not None:
            m, nm = sp.cyl_hit(P, sp.cyl, r)
            i = pl.fg.inside(P)
            if (m & i).any() and nm not in hits:
                hits.append(nm)
            c = int(np.abs(np.diff(i.astype(int))).sum())
            cross = max(cross, c)
            if mount == "fuselage":
                if not i[0] and "el fuselaje" not in hits:
                    hits.append("el fuselaje")
                if c != 1 and "el fuselaje" not in hits:
                    hits.append("el fuselaje")
                if c == 1 and th == 0.0:
                    j = int(np.argmin(i))
                    lo, hi = t[max(j - 1, 0)], t[j]
                    for _ in range(12):
                        q = 0.5 * (lo + hi)
                        lo, hi = (q, hi) if pl.fg.inside(A + (H - A) * q)[0] else (lo, q)
                    ii = pl.fg.inside(P, pl.wall + 1.0)
                    a = int(np.argmin(ii)) if not ii.all() else j
                    ex = {"p": A + (H - A) * hi, "dir": _unit(H - A), "len": float((t[j] - t[max(a - 1, 0)]) * L.len), "t": float(hi)}
            elif c or i.any():
                if "el fuselaje" not in hits:
                    hits.append("el fuselaje")
    return {"hits": hits, "exit": ex, "cross": cross}


NOSE_X = 3.0                     # grados de más que se dejan libres en cada tope
NOSE_M = 0.15                    # holgura del bisel (mm)


def nose_x(ctl, z, side, rng, gap=None):
    """Cuánto detrás del eje de la bisagra (mm, a lo largo de la cuerda) tiene que empezar el mando a la altura z de ese lado para girar hasta su
    tope sin tocar la parte fija, que acaba medio hueco por delante del eje."""
    g = 2 * ctl.c.get("front", ctl.c["gap"] / 2) if gap is None else gap
    de = math.radians(min((rng[1] if side > 0 else -rng[0]) + NOSE_X, 75.0))
    cs = max(abs(float(ctl.e @ ctl.frame(0.5 * (ctl.sa + ctl.sb))[2])), 0.5)      # coseno de la flecha de la bisagra
    return (abs(z) * math.tan(de) + NOSE_M) / cs - g / 2 / math.cos(de)


def hinge_slope(ctl, s):
    """Lo que se retrasa la bisagra (mm de X) por cada mm hacia la punta."""
    d, ey = ctl.b - ctl.a, ctl.frame(s)[2]
    return float(d[0]) / max(abs(float(d @ ey)), 1e-6)


U_WIRES = (1.5, 2.0, 2.5, 3.0)
U_TWIST = 4.0                    # giro propio admisible del alambre (grados): si se tuerce más, la mitad de allá va por detrás
G_STEEL = 79e3                   # N/mm²


def u_wire(pl, sp, ctl, horn_at=(), rng=None):
    """Alambre que une las dos mitades de un elevador: va por el EJE de la bisagra (al girar sólo rueda dentro de su agujero) y acaba en dos patas
    dobladas hacia atrás, una metida en cada mitad. Devuelve (datos, None) o (datos o None, motivo) si no puede ir.
    horn_at: estaciones de los cuernos, para no pinchar su lengüeta."""
    if ctl.side != "R":
        ctl = pl.ctls.get(ctl.id[:-1] + "R", ctl)
    P = ctl.hinge_pt(ctl.sa)
    y0 = float(P[1])
    rng = rng or [-TRAVEL["ele"], TRAVEL["ele"]]
    ang = math.degrees(math.acos(min(1.0, abs(float(ctl.e[1])))))
    line = np.c_[np.full(41, P[0]), np.linspace(-y0, y0, 41), np.full(41, P[2])]
    why = None
    m, nm = sp.cyl_hit(line, sp.cyl + sp.boom, 2.0)
    if m.any():
        why = f"por el medio pasa {nm}"
    elif ang > 20.0:
        why = "las dos bisagras hacen demasiado ángulo entre sí"
    q = 0.5 * 1.225 * vmax_ms(pl) ** 2
    M = q * 0.010 * max(abs(rng[0]), abs(rng[1])) * ctl.area * 1e-6 * ctl.chord        # N·mm de una mitad (la misma estimación que la fuerza del servo)
    best = None
    for d in U_WIRES:
        r = d / 2
        yl = next((v for v in np.arange(r + 2.5, 22.0, 0.5) if all(abs(ctl.sa + v - s) > 1.2 + r + 0.8 for s in horn_at)), r + 2.5)
        yl = min(yl, 0.4 * (ctl.sb - ctl.sa))
        ln = 2 * (y0 + yl)
        tw = math.degrees(M * ln / (G_STEEL * math.pi * d ** 4 / 32))
        leg = min(max(0.45 * ctl.chord, 8.0), 22.0)
        best = {"d": d, "s": float(ctl.sa + yl), "y": round(y0 + yl, 2), "x": round(float(P[0]), 2), "z": round(float(P[2]), 2), "leg": round(leg, 1),
                "span": round(ln, 1), "len": round(ln + 2 * leg, 1), "twist": round(tw, 1), "ang": round(ang, 1)}
        if tw <= U_TWIST:
            break
    if why is None and best["twist"] > 2 * U_TWIST:
        why = "están tan separadas que el alambre se torcería"
    return best, why


def horn_hits(sp, ctl, s, side, L, rng):
    """¿El cuerno choca con el fuselaje u otra superficie al moverse? Puntos del mástil en neutro y en los dos topes."""
    base = ctl.hinge_pt(s) + ctl.frame(s)[1] * side * ctl.gapless(s, side)
    H0 = L.H0 + _unit(L.H0 - base) * 2.0
    P = []
    for de in (rng[0], 0.0, rng[1]):
        a = math.radians(de)
        for q in np.linspace(0.15, 1.0, 6):
            X = base + (H0 - base) * q
            P.append(ctl.a + rot(X - ctl.a, ctl.e, a))
    P = np.array(P)
    out = []
    if sp.pl.fg is not None and sp.pl.fg.inside(P, 0.0).any():
        out.append("el fuselaje")
    m, nm = sp.surf_hit(P, 0.5, skip=(ctl.kind,))
    if m.any():
        out.append(SNAME.get(nm, nm))
    return out


def near_joint(pl, X, half):
    """¿Pisa una unión del fuselaje impreso? (corte ± espiga)."""
    if pl.foam is not None:
        return False
    m = half + pl.d["print"]["tenon_len"] + 1
    return any(abs(X - c) < m for c in (pl.d.get("cuts") or {}).get("fuselage") or [])


def body_hits(sp, q, mount, ctl=None):
    """Lista de con qué choca la caja del servo (vacía = cabe)."""
    pl, out = sp.pl, []
    P = q.pts()
    if mount == "fuselage":
        if pl.fg is None:
            return ["no hay fuselaje"]
        if pl.F.W < q.T["W"] + 4 and abs(q.w[1]) > 0.5:          # tabla (avión 3D de perfil): el servo atraviesa la tabla
            C = q.o + q.w * q.T["ear_z"]
            K = np.array([C + q.u * a + _v([0, 0, 1.0]) * b for a in (-q.T["ears"] / 2, 0, q.T["ears"] / 2) for b in (-q.T["W"] / 2 - 3, 0, q.T["W"] / 2 + 3)])
            K[:, 1] = 0.0
            if not pl.fg.inside(K, 2.0).all():
                out.append("el borde de la tabla del fuselaje")
            if near_joint(pl, float(q.center[0]), q.T["ears"] / 2 + 3):
                out.append("la unión de dos trozos del fuselaje")
        else:
            if not pl.fg.inside(P, pl.wall + 0.4).all():
                out.append("la pared del fuselaje")
        m, nm = sp.cyl_hit(P, sp.cyl, 0.5)
        if m.any():
            out.append(nm)
        m, nm = sp.surf_hit(P, 1.0)
        if m.any():
            out.append(SNAME.get(nm, nm))
    else:
        if pl.fg is not None and pl.fg.inside(P).any():
            out.append("el fuselaje")
        m, nm = sp.surf_hit(P, 0.0, skip=(ctl.kind,) if ctl is not None else ())
        if m.any():
            out.append(SNAME.get(nm, nm))
    return out


def vmax_ms(pl):
    """Velocidad máxima ESTIMADA del diseño (m/s): 3 veces la de sostenerse con toda el ala a CL 1,2 (o 1,0) (4 en reactores y alas volantes rápidas).
    Aquí no vale la velocidad mínima de «Datos de vuelo»: un ala que cede antes no hace que el avión corra más ni que sus servos aguanten más."""
    st = pl.stats()
    S = st.get("s_total_dm2") or st.get("wing_area_dm2") or 20.0
    cl = 1.0 if pl.d["wing"].get("shape") == "delta" or st.get("layout") in ("canard", "tailless") else 1.2
    k = round(3.6 * math.sqrt(2 * pl.d["mass"]["target_g"] / 1000 * 9.81 / (1.225 * S / 100 * cl)), 1)
    lay = (pl.d.get("engines") or {}).get("layout")
    return float(k) / 3.6 * (4.0 if lay in ("edf", "edf_pods") else 3.0)


def torque2(pl, L, sol, rng, area, chord, T):
    """El peor de los dos topes."""
    return max((torque(pl, L, t, d, area, chord, T) for t, d in ((sol["th_up"], rng[1]), (sol["th_dn"], rng[0]))), key=lambda q: q["need"])


def torque(pl, L, th, de, area, chord, T):
    """Par que pide el mando al servo a la velocidad máxima (kg·cm, ESTIMADO) y porcentaje del servo.
    Momento de bisagra M = q·Ch·S·c con Ch ≈ 0,010 por grado (mando sin compensar); se pasa al servo por trabajo virtual."""
    q = 0.5 * 1.225 * vmax_ms(pl) ** 2
    M = q * 0.010 * abs(de) * area * 1e-6 * chord * 1e-3          # N·m
    h = 0.25
    a, b = L.delta(th - h), L.delta(th + h)
    g = abs(b - a) / (2 * h) if a is not None and b is not None else abs(L.gain0)
    need = M * g / 0.85 * 10.197
    return {"need": round(need, 2), "have": T["torque"], "pct": round(100 * need / T["torque"], 0)}


# ----------------------------------------------------------------------------------------------------------- poner servos solo
def pick_types(m, tail=False):
    """Tamaños de servo que se prueban, por orden, según el peso del avión (g)."""
    T = ["3.7g", "5g", "9g", "9g_metal", "12g", "17g", "std"]
    k = 0 if m < 250 else 1 if m < 650 else 2 if m < 1500 else 3 if m < 2300 else 4 if m < 3500 else 5 if m < 6000 else 6
    if tail:                                                      # huecos en colas finas: mejor pequeño
        k = min(k, 3)
        return ([T[max(k - 1, 0)], T[k], "3.7g", "5g"] if k > 1 else [T[k], "3.7g", "5g"]) + [T[k + 1], "12g", "17g"]
    return [T[k]] + ([T[k + 1]] if k < 6 else []) + T[max(k - 1, 0):k][::-1] + (["5g"] if k > 2 else []) + T[k + 2:k + 4]      # al final, más fuertes


def fit_link(pl, ctl, pose, mount, arm_side, horn_side, at, rng, x_off=0.0, least=0.0):
    """Busca el agujero del brazo y la altura del cuerno: con el mando a tope el servo gira ~42° y nada se traba. least = brazo más corto que vale.
    Devuelve (Link, estación, arm, horn, sol) o None."""
    T, best = pose.T, None
    s0 = horn_s(ctl, at, pose.O + arm_ref(pose, mount, arm_side) * T["holes"][1])
    if ctl.spoiler:
        zu, zl = ctl.thick(s0, ctl._x(s0) + 2)
        h0 = math.ceil(((zu - zl) + 3.0) / math.cos(math.radians(max(rng))) + 1.0)    # cuelga por debajo del ala también con la tapa abierta
    else:
        h0 = math.ceil(horn_min(ctl, s0, horn_side) * 2) / 2
    deep = pl.foam is not None and horn_side < 0 and pl.foam.wedge(ctl, s0) is not None      # (mando en cuña: su eje está en la cara de arriba, lejos del brazo)
    one = rng[0] > -1e-9 or rng[1] < 1e-9                         # flap o spoiler: sólo va a un lado, el brazo puede salir ya girado
    short = max(least, servo_pose.brazo_min(T, pose.meta["protrude"]) if pose.flat else 0.0)      # acostado: que el brazo salga de la piel
    for k, i, a0 in [(k, i, a) for k in range(HORN_HOLES) for i in range(len(T["holes"])) if T["holes"][i] >= short - 0.3 for a in ((0.0, 15.0, -15.0, 28.0, -28.0) if one else (0.0,))]:
        h, r = h0 + HOLE_STEP * k, T["holes"][i]
        arm = {"len": r, "hole": i, "side": arm_side, "angle0": a0}
        horn = {"h": h, "hole": k, "side": horn_side, "at": at, "x_off": x_off}
        L, s = make_link(pl, ctl, pose, mount, arm, horn)
        tt = [L.theta(v) for v in rng]
        if None in tt:
            continue
        t = max(abs(v) for v in tt)
        sc = abs(t - THETA_GOOD) + (0.5 if deep else 1.5) * k + 0.2 * abs(a0) + 20 * max(0.0, 0.8 - min(L.mu0)) + (40 if t > 55 else 0)
        if deep:                                                  # que el agujero baje hasta el brazo: si no, la varilla sube muy inclinada
            sc += 0.8 * max(0.0, skew(L) - 14.0)
        if best is not None and sc >= best[0]:
            continue
        sol = solve_link(L, rng)
        if sol["reach"]:
            best = (sc, L, s, arm, horn, sol)
    return best


def _presets(ty, canard):
    """(recorridos, diferencial) recomendados según los mandos que lleva el avión."""
    t, diff = dict(TRAVEL), 0.3
    if "elevon" in ty:                                            # el mismo mando hace alabeo y cabeceo: menos recorrido y sin diferencial
        t.update(ail=18.0, ele=15.0)
        diff = 0.0
    if "ruddervator" in ty:
        t.update(ele=16.0, rud=18.0)
    if canard:
        t["ele"] = 16.0
    return t, diff


def _own_travel(old):
    """¿Recorridos o diferencial cambiados a mano? (no son ninguno de los que se ponen solos)"""
    return not any(old["travel"] == t and abs(old["diff"] - f) < 1e-9 for t, f in (
        _presets(ty, c) for ty in ((), ("elevon",), ("ruddervator",), ("elevon", "ruddervator")) for c in (False, True)))


def new_radio(pl, old=None):
    r = {"on": True, "mode": 2, "mix": "auto", "servos": [], "links": [], "channels": {},
         "expo": {"ail": 0.25, "ele": 0.25, "rud": 0.2}, "electronics": {}}
    r["travel"], r["diff"] = _presets({c.type for c in pl.ctls.values()}, any(c.canard for c in pl.ctls.values()))
    for k in ("mode", "mix", "expo"):
        if isinstance(old, dict) and old.get(k):
            r[k] = copy.deepcopy(old[k])
    return r


NAMES = {"aileron": "ail", "flap": "flap", "flaperon": "flaperon", "elevon": "elevon", "spoiler": "spoiler", "elevator": "ele", "rudder": "rud",
         "ruddervator": "vt"}


def servo_id(pl, ctl):
    s = NAMES.get(ctl.type, ctl.type)
    same = [c for c in pl.ctls.values() if c.type == ctl.type and c.side == ctl.side]
    if len(same) > 1:
        i = same.index(ctl)
        s += str(i + 1) if i else ""
    return s + ("" if ctl.side == "C" else "_" + ctl.side)


def can_flat(pl, ctl):
    """¿Se puede acostar el servo de este mando? En el ala, y en la cola impresa. No: el del spoiler (empuja hacia arriba) ni los que atraviesan una placa de espuma."""
    return not ctl.spoiler and (ctl.kind.startswith("wing") or pl.foam is None)


def pose_pref(d, ctl):
    """La postura que la persona eligió para este mando (`<ala>.<mando>.servo.pose`), o None."""
    w = d.get(ctl.kind) or {}
    c = next((x for x in w["controls"] if x["id"] == ctl.cid), None) if isinstance(w.get("controls"), list) else w.get(ctl.cid)
    return ((c or {}).get("servo") or {}).get("pose")


def _pocket_try(pl, sp, ctl, types, radio, at=None, area=1.0, pose=None):
    """Mejor hueco en el ala o la cola para el mando del lado derecho (o único), y su postura (regla: servo_pose.mejor). Devuelve dict o (None, motivo)."""
    ok = lambda b: isinstance(b, dict) and b["sc"] < 1000
    if pose != "up" and can_flat(pl, ctl):
        types, n = list(dict.fromkeys(types)), servo_type(types[0])["g"]
        a = _pose_try(pl, sp, ctl, types[:1], radio, at, area, "flat")
        out = lambda b: b["pose"].meta["protrude"] if ok(b) and b["tq"]["pct"] <= 100 else None
        if out(a) is None:                                        # el suyo no cabe: uno más pequeño, si tiene fuerza de sobra; si le falta fuerza, los siguientes
            for ty in sorted((t for t in types[1:] if servo_type(t)["g"] < n), key=lambda t: -servo_type(t)["g"]):
                b = _pose_try(pl, sp, ctl, [ty], radio, at, area, "flat")
                if ok(b) and b["tq"]["pct"] <= 60 and out(b) <= servo_pose.ASOMA:
                    return b
            for ty in (t for t in types[1:] if servo_type(t)["g"] >= n) if ok(a) and a["tq"]["pct"] > 100 else ():
                b = _pose_try(pl, sp, ctl, [ty], radio, at, area, "flat")
                if out(b) is not None and out(b) <= servo_pose.ASOMA:
                    return b
        if out(a) is not None and out(a) <= servo_pose.ASOMA or pose == "flat" and ok(a):
            return a
        b = _pose_try(pl, sp, ctl, types, radio, at, area, "up")
        return a if ok(a) and servo_pose.mejor(out(a), out(b)) == "flat" else b
    return _pose_try(pl, sp, ctl, types, radio, at, area, "up")


def _pose_try(pl, sp, ctl, types, radio, at, area, pose):
    rng = mix_range(mix_of(ctl, radio), radio["diff"])
    best, why = None, None
    ats = [at] if at is not None else [0.5, 0.35, 0.65, 0.2, 0.8]
    for i, ty in enumerate(dict.fromkeys(types)):
        T = servo_type(ty)
        for j, a in enumerate(ats):
            q, m, w = pocket(pl, ctl, ty, a, None, pose)
            if q is None:
                why = why or w
                continue
            bh = body_hits(sp, q, "wing", ctl)
            for flip in (False, True):
                p = q if not flip else pocket(pl, ctl, ty, a, None, pose, True)[0] if q.flat else Pose(T, q.o, -q.u, q.w, m)
                hs = [None]
                if abs(hinge_slope(ctl, 0.5 * (ctl.sa + ctl.sb))) > 0.15 and not ctl.spoiler:      # bisagra en flecha: el cuerno, donde la varilla la cruza en ángulo recto
                    hs.append("perp")
                for side, h_ in ((s_, h) for s_ in ((1,) if q.flat else (1, -1)) for h in hs):
                    if h_ is not None:
                        A_ = p.O + arm_ref(p, "wing", side) * T["holes"][1]
                        sp_ = float((A_ - ctl.a) @ _unit(ctl.b - ctl.a)) / max(float(np.linalg.norm(ctl.b - ctl.a)), 1e-6)
                        if not 0.0 < sp_ < 1.0:
                            continue
                        h_ = round(sp_, 4)
                    f = fit_link(pl, ctl, p, "wing", side, -1, h_, rng)
                    if f is None:
                        continue
                    sc, L, s, arm, horn, sol = f
                    rc = rod_check(sp, L, "wing", 0.8, (sol["th_dn"], 0.0, sol["th_up"]))
                    r_ = arm["len"]
                    while q.flat and rc["hits"]:                 # la varilla roza la piel: el agujero siguiente del brazo, que la aparta
                        f = fit_link(pl, ctl, p, "wing", side, -1, h_, rng, 0.0, r_ + 0.5)
                        if f is None:
                            break
                        rc2 = rod_check(sp, f[1], "wing", 0.8, (f[5]["th_dn"], 0.0, f[5]["th_up"]))
                        r_ = f[3]["len"]
                        if not rc2["hits"]:
                            sc, L, s, arm, horn, sol = f
                            rc = rc2
                    hh = horn_hits(sp, ctl, s, -1, L, rng)
                    tq = torque2(pl, L, sol, rng, ctl.area * area, ctl.chord, T)
                    miss = abs(float((L.H0 - L.A0) @ ctl.e))         # varilla torcida respecto a la bisagra
                    sc += 1000 * (len(rc["hits"]) + len(hh) + len(bh)) + 6 * i + 3 * j + 0.8 * m["protrude"] + 0.6 * miss + (4 if flip and not q.flat else 0) + 0.8 * max(0.0, skew(L) - 14.0)
                    sc += max(0.0, tq["pct"] - 60) * 1.5 + max(0.0, (servo_pose.VARILLA if q.flat else 14.0) - L.len) * 4
                    if best is None or sc < best["sc"]:
                        best = {"sc": sc, "type": ty, "at": a, "flip": flip, "arm": arm, "horn": dict(horn), "L": L, "sol": sol, "pose": p, "tq": tq,
                                "hits": rc["hits"] + hh + bh, "mount": "tail" if ctl.kind in ("htail", "vtail") else "wing", "s": s}
            if best is not None and best["sc"] < 20:
                break
        if best is not None and best["sc"] < 40 + 6 * i:
            break
    return best if best is not None else (None, why or "no hay forma de unirlo sin que se trabe")


def _put_pocket(pl, radio, ctl, b, ch):
    """Añade servo y enlace al bloque, con su gemelo del lado izquierdo si lo hay."""
    twins = [ctl] + ([pl.ctls[ctl.id[:-1] + "L"]] if ctl.side == "R" else [])
    for i, c in enumerate(twins):
        sid = servo_id(pl, c)
        # el izquierdo es un espejo: su servo gira al revés para lo mismo (en dos derivas no: «a la derecha» también se espeja)
        mir = i == 1
        d = b["sol"]["dir"] * (-1 if mir and not c.surf.vert else 1)
        arm = dict(b["arm"], angle0=-b["arm"]["angle0"] if mir else b["arm"]["angle0"])
        radio["servos"].append({"id": sid, "type": b["type"], "mount": b["mount"], "surface": c.kind, "side": c.side, "at": b["at"], "pos": None,
                                "turn": "up", "flip": b["flip"], "pose": "flat" if b["pose"].flat else "up", "ch": ch[i], "reverse": d < 0, "arm": arm, "links": ["l_" + sid]})
        radio["links"].append({"id": "l_" + sid, "servo": sid, "control": c.id, "rod": rod_size(b["L"].len), "horn": dict(b["horn"])})


def _fus_search(pl, sp, wants, types, radio, y0=0.0, avoid=(), near=None):
    """`_fus_find`, empezando por alrededor de `near` (X donde ya se sabe que caben: mucho más rápido) y, si ahí no, por todo el fuselaje."""
    if near is not None:
        r, why = _fus_find(pl, sp, wants, types, radio, y0, avoid, near)
        if r is not None and max(q["tq"]["pct"] for q in r) <= 100:
            return r, why
    return _fus_find(pl, sp, wants, types, radio, y0, avoid)


def _fus_find(pl, sp, wants, types, radio, y0=0.0, avoid=(), near=None):
    """Servos dentro del fuselaje para los mandos de la cola: mismos X y Z (una sola bandeja), cada uno a su lado. y0 = centro del cuerpo y avoid = servos que ya lleva (avión de dos cuerpos).
    wants = [(nombre, [mandos posibles])]. Devuelve [{...}] en el mismo orden, o (None, motivo)."""
    F = pl.F
    if F is None or pl.fg is None:
        return None, "no hay fuselaje"
    prof = F.W < 20                                               # tabla: servo tumbado que atraviesa la tabla
    cano = pl.d["fuselage"].get("canopy") or {}
    cano = (cano["x0"], cano["x0"] + cano["len"]) if cano.get("on") and cano.get("len") and cano.get("kind") != "open" else None
    cg = pl.stats().get("cg_x") or 0.35 * F.Ln
    can = any(c.canard for _, cs in wants for c in cs)
    xh = min(float(c.a[0]) for _, cs in wants for c in cs)
    lo, hi = (xh + 20, min(xh + 260, F.Ln - 25)) if can else (max(cg - 40, 30), min(xh - 60, F.Ln - 25))
    if hi - lo < 10 or near is not None and not lo <= near <= hi:
        return None, "el fuselaje no llega hasta allí"
    xm = cg + 40 if not y0 or pl.foam is None else cg + 45 + 0.5 * float(pl.d["mass"].get("battery_len") or 80)      # (dos cuerpos en foamboard: la batería acaba casi en el CG; los servos, detrás de ella)
    xm = xm if near is None else near
    caja, placa = pl.foam.box if y0 and pl.foam is not None else None, []
    if caja is not None:                                          # dos cuerpos en foamboard: la placa de la rueda, pegada al piso, y las cuadernas
        from mech3d import aircraft_body as bd
        placa = [b["x"] for b in (bd.gear_layout(pl.d, pl.F0, pl.surfs) or {}).get("blocks", [])]
    out, tried = None, set()
    wants_n = {c.id: cs for _, cs in wants for c in cs}
    for ty in dict.fromkeys(types):
        T = servo_type(ty)
        if out is not None and not isinstance(out, list) and (T["L"], T["W"], T["H"]) in tried:
            continue                                              # misma caja que otro que ya no cabía
        tried.add((T["L"], T["W"], T["H"]))
        lane = T["W"] / 2 + 1.5
        cands, zmid = [], {}
        for X in np.arange(lo, hi, 16.0) if near is None else np.array([v for v in near + np.arange(-24.0, 25.0, 8.0) if lo <= v <= hi]):
            a, b = F.ab(float(X))
            zmid[float(X)] = zc = float(F.zc(float(X)))
            zs = [zc + f * b for f in (0.0, -0.3, 0.3, -0.5, 0.5)]
            if prof:
                poses = [(X, 0.0, z, "right", fl) for z in zs[:3] for fl in (False, True)]
            else:
                ys = (y0,) if len(wants) == 1 else (y0 + lane, y0 - lane)
                poses = [(X, y, z, "up", fl) for z in zs for y in ys for fl in (False, True)]
            for X_, y, z, turn, fl in poses:
                pos = [float(X_), y if not prof else F.W / 2 - T["ear_z"] + T["H"] / 2, float(z)]     # tabla: las orejas apoyan en su cara derecha
                q = fuselage_pose(ty, pos, turn, fl)
                cands.append((X_, y, z, turn, fl, pos, q))
        if not cands:
            continue
        # ¿cabe la caja? (todas a la vez)
        if prof:
            ok = np.array([not body_hits(sp, c[6], "fuselage") for c in cands])
        else:
            P = np.array([c[6].pts() for c in cands])         # los mismos puntos que mira `body_hits` al comprobar: si no, elige sitios que luego salen en rojo
            n = P.shape[1]
            Q = P.reshape(-1, 3)
            m = pl.fg.inside(Q, pl.wall + 0.4) & ~sp.surf_hit(Q, 1.0)[0] & ~sp.cyl_hit(Q, sp.cyl, 0.5)[0]
            ok = m.reshape(-1, n).all(1)
        cands = [c for c, k in zip(cands, ok) if k and not any(_boxes(c[6], a["pose"]) for a in avoid)]
        for x in placa:
            cands = [c for c in cands if abs(c[0] - x) > T["ears"] / 2 + 26 or c[6].pts()[:, 2].min() > F._at(x)[2] + 3 * pl.wall + 1]
        if not cands:
            out = out or (None, "el servo no cabe dentro del fuselaje")
            continue
        opts = [[] for _ in wants]
        for i, (_, cs) in enumerate(wants):
            segs, meta = [], []
            for ctl in cs:
                rng = mix_range(mix_of(ctl, radio), radio["diff"])
                sides = (-1, 1)
                span = ctl.sb - ctl.sa
                for hs in sides:
                    for ds in (7.0, 15.0, 32.0):
                        if ds > 0.6 * span:
                            continue
                        s = ctl.sb - ds if y0 and ctl.type == "elevator" else ctl.sa + ds      # (dos cuerpos: el elevador va entre ellos; el cuerno, junto al suyo)
                        h = math.ceil(horn_min(ctl, s, hs) * 2) / 2
                        H = ctl.hinge_pt(s) + ctl.frame(s)[1] * hs * (h + HOLE_STEP)
                        for c in cands:
                            for side in (1, -1):
                                A = c[6].O + arm_ref(c[6], "fuselage", side) * T["holes"][min(2, len(T["holes"]) - 1)]
                                segs.append((A, H))
                                meta.append((ctl, hs, (s - ctl.sa) / span if y0 else ds / span, c, side, rng))
            if not segs:
                continue
            S = np.array(segs)
            K = 40
            t = np.linspace(0, 1, K)[None, :, None]
            P = S[:, None, 0] * (1 - t) + S[:, None, 1] * t
            Q = P.reshape(-1, 3)
            ins = pl.fg.inside(Q).reshape(-1, K)
            cr = np.abs(np.diff(ins.astype(int), axis=1)).sum(1)
            pre = np.ones(len(S), bool) if prof else (cr == 1) & ins[:, 0] & ~ins[:, -1]
            S, P, ins, cr = S[pre], P[pre], ins[pre], cr[pre]    # sólo sigue lo que sale una vez del fuselaje
            meta = [meta[k_] for k_ in np.where(pre)[0]]
            if not len(S):
                continue
            Q = P.reshape(-1, 3)
            deep = pl.fg.inside(Q, pl.wall + 1.0).reshape(-1, K)
            bad = (sp.surf_hit(Q, 1.6)[0] | sp.cyl_hit(Q, sp.boom, 1.5)[0]).reshape(-1, K)
            bad |= sp.cyl_hit(Q, sp.cyl, 1.0)[0].reshape(-1, K) & ins
            D = S[:, 1] - S[:, 0]
            ln = np.linalg.norm(D, axis=1)
            skin = (ins & ~deep).sum(1) / K * ln                 # tramo que va «dentro» de la pared: ranura larga
            good = ~bad.any(1)
            if prof:
                good = ~bad.any(1)
                skin = skin * 0
            lat = np.hypot(D[:, 1], D[:, 2]) / ln
            good &= lat < 0.45                                    # más torcida no es un enlace razonable
            for j in np.where(good)[0]:
                ctl, hs, at, c, side, rng = meta[j]
                X = c[0]
                sc = (0.03 if near is None else 0.3) * abs(X - xm) + 0.10 * skin[j] + 60 * lat[j] + 0.004 * ln[j] + 4 * (1 - at if y0 and ctl.type == "elevator" else at) + (1.5 if c[4] else 0) + 0.05 * abs(c[2] - zmid[float(X)])
                if caja is not None and any(q["x"] - T["ears"] / 2 - 6 < X < q["x"] + pl.wall + T["ears"] / 2 + 6 for q in caja.formers):
                    sc += 4.0
                if y0 and pl.foam is None and cano:                   # dos cuerpos: que la varilla no salga por la junta de la cabina
                    Pe = P[j, max(int(ins[j].sum()) - 1, 0)]
                    sc += 25.0 if cano[0] - 6 < Pe[0] < cano[1] + 8 and Pe[2] > zmid[min(zmid, key=lambda v: abs(v - Pe[0]))] + 4 else 0.0
                if pl.foam is not None and not prof:                  # caja de espuma: salir por una arista obliga a recortar dos piezas
                    Pe = P[j, max(int(ins[j].sum()) - 1, 0)]
                    a_, zt_, zb_ = F._at(Pe[0])
                    sc += 10.0 * max(0.0, 1 - max(a_ - abs(Pe[1] - y0), min(zt_ - Pe[2], Pe[2] - zb_)) / (pl.wall + 5.0))
                sc += 9.0 if near_joint(pl, float(X), T["ears"] / 2 + 5) else 0.0      # mejor que la bandeja no cruce una unión
                sc += 3.0 if side * (1 if c[1] >= y0 else -1) < 0 and c[1] != y0 else 0.0      # los brazos, mejor hacia fuera
                opts[i].append((sc, j, meta[j]))
        if any(not o for o in opts):
            k = next(i for i, o in enumerate(opts) if not o)
            out = (None, f"ninguna varilla recta llega desde el fuselaje hasta {wants[k][0]} sin chocar")
            continue
        # combinaciones con la misma X y Z
        groups = {}
        for i, o in enumerate(opts):
            for sc, j, me in o:
                key = (round(me[3][0], 1), round(me[3][2], 1)) if not prof else (0, 0)
                g = groups.setdefault(key, [[] for _ in wants])
                g[i].append((sc, me))
        combos = []
        for key, g in groups.items():
            if any(not q for q in g):
                continue
            for q in g:
                q.sort(key=lambda e: e[0])
            if len(g) == 1:
                combos += [(e[0], [e[1]]) for e in g[0][:6]]
            else:
                n_ = 0
                for ea in g[0][:14]:
                    for eb in g[1][:14]:
                        ca, cb = ea[1][3], eb[1][3]
                        if prof:
                            if abs(ca[0] - cb[0]) < T["ears"] + 6:
                                continue
                        elif ca[1] == cb[1]:
                            continue
                        combos.append((ea[0] + eb[0], [ea[1], eb[1]]))
                        n_ += 1
        combos.sort(key=lambda e: e[0])
        memo = {}

        def one(me):
            """Un enlace comprobado de verdad (recorrido entero), o None. Se recuerda: sale en muchas combinaciones."""
            k = id(me)
            if k in memo:
                return memo[k]
            ctl, hs, at, c, side, rng = me
            memo[k] = None
            f = fit_link(pl, ctl, c[6], "fuselage", side, hs, at, rng)
            if f is None:
                return None
            _, L, s, arm, horn, sol = f
            rc = rod_check(sp, L, "fuselage" if not prof else "wing_", rod_size(L.len, "carbon")["d"] / 2, (sol["th_dn"], 0.0, sol["th_up"]))
            hits = [h for h in rc["hits"] if not (prof and h == "el fuselaje")]
            if prof and _profile_cross(pl, L):
                hits.append("el fuselaje")
            hits += horn_hits(sp, ctl, s, hs, L, rng)
            if y0 and caja is not None and rc["exit"] and (rc["exit"]["len"] > 85 or rc["exit"]["p"][0] > caja.Xq - 5):      # dos cuerpos estrechos en foamboard: rajaría el costado a lo largo, o daría con la quilla; mejor el servo en la propia cola
                return None
            if hits or _arm_out(pl, c[6], L, sol, prof):
                return None
            a2 = 2.0 if len(wants_n[ctl.id]) == 2 or (y0 and ctl.type == "elevator") else 1.0
            tq = torque2(pl, L, sol, rng, ctl.area * a2, ctl.chord, T)
            memo[k] = {"type": ty, "pos": dict(zip("xyz", [round(v, 2) for v in c[5]])), "turn": c[3], "flip": c[4], "arm": arm, "horn": horn, "L": L, "sol": sol,
                        "pose": c[6], "tq": tq, "ctl": ctl, "mount": "fuselage", "exit": rc["exit"], "s": s}
            if any(_cross(memo[k], a) for a in avoid):
                memo[k] = None
            return memo[k]
        for sc, ms in combos[:80]:
            res = []
            for me in ms:
                g = one(me)
                if g is None:
                    break
                res.append(g)
            if len(res) == len(ms) and not (len(res) == 2 and _cross(res[0], res[1])):
                if any(r["tq"]["pct"] > 85 for r in res) and ty != list(dict.fromkeys(types))[-1]:
                    out = out or res
                    break
                return res, None
        else:
            out = out or (None, "las varillas chocan entre ellas o con otra pieza")
    if isinstance(out, list):
        return out, None
    return out or (None, "no cabe")


def _profile_cross(pl, L):
    """Avión de tabla: la varilla corre al lado de la tabla; choca si la atraviesa (salvo pegada a los extremos)."""
    P = L.A0 + (L.H0 - L.A0) * np.linspace(0.03, 0.97, 80)[:, None]
    return bool(pl.fg.inside(P).any())


def _arm_out(pl, q, L, sol, prof):
    """¿La punta del brazo toca la pared del fuselaje al girar?"""
    if prof:
        return False
    A = np.array([L.A(t) for t in np.linspace(min(sol["th_dn"], sol["th_up"]), max(sol["th_dn"], sol["th_up"]), 7)])
    C = q.O
    A = C + (A - C) * (1 + 3.0 / np.linalg.norm(A[0] - C))
    return not pl.fg.inside(A, pl.wall + 0.5).all()


def seg_dist(A, B, C, D):
    """Distancia mínima entre los segmentos AB y CD."""
    n = 60
    t = np.linspace(0, 1, n)[:, None]
    P, Q = A + (B - A) * t, C + (D - C) * t
    return float(np.sqrt(((P[:, None] - Q[None]) ** 2).sum(2)).min())


def _cross(a, b):
    """¿Se tocan los dos conjuntos servo-varilla en neutro o en sus topes?"""
    for ta in (a["sol"]["th_dn"], 0.0, a["sol"]["th_up"]):
        for tb in (b["sol"]["th_dn"], 0.0, b["sol"]["th_up"]):
            la, lb = a["L"], b["L"]
            Aa, Ha, Ab, Hb = la.A(ta), la.H(la.delta(ta) or 0), lb.A(tb), lb.H(lb.delta(tb) or 0)
            if seg_dist(Aa, Ha, Ab, Hb) < 3.5 or seg_dist(a["pose"].O, Aa, Ab, Hb) < 5.0 or seg_dist(b["pose"].O, Ab, Aa, Ha) < 5.0 \
                    or seg_dist(a["pose"].O, Aa, b["pose"].O, Ab) < 6.0:
                return True
    return False


def _existing(d, ctl):
    """Hueco `servo` que el diseño ya trae para ese mando: (tipo, at) o None."""
    w = d.get(ctl.kind) or {}
    src = next((c for c in w["controls"] if c["id"] == ctl.cid), None) if isinstance(w.get("controls"), list) else \
        w.get({"ailerons": "ailerons", "elevons": "elevons", "elevator": "elevator", "rudder": "rudder"}.get(ctl.cid, "")) 
    s = (src or {}).get("servo") or {}
    if not s.get("on"):
        return None
    return {"mg90": "9g_metal"}.get(s.get("size"), s.get("size") or "9g"), float(s.get("at", 0.5))


def auto_radio(d, kind="print3d", pl=None, old=None, keep_travel=False, near=None):
    """Pone servos, varillas, cuernos, canales y recorridos a un diseño YA normalizado y sin `radio`. → (radio, notas).
    near = {x, f}: X donde ya se sabe que caben los de la cola y las superficies que se mueven desde el cuerpo (de la tabla de su tipo: ahorra casi toda la búsqueda)."""
    pl = pl or Plane(d, kind)
    sp = Space(pl)
    radio, notes = new_radio(pl, old), []
    if keep_travel and old and _own_travel(old):
        radio["travel"], radio["diff"] = dict(old["travel"]), old["diff"]
    m = float(d["mass"]["target_g"])
    C = pl.ctls
    chn = _Channels()
    # --- mandos del ala (y elevadores que van en un ala)
    wing = [c for c in C.values() if c.kind.startswith("wing") and c.side == "R"]
    can = [c for c in wing if c.canard and c.type == "elevator"]
    done = set()

    def u_ok(c):
        """¿Pueden ir las dos mitades unidas y movidas por un solo servo?"""
        if pl.one_piece(c):
            return True                                           # en espuma es una sola pieza
        return u_wire(pl, sp, c)[1] is None
    for c in can:                                                 # canard: un servo en el morro y las dos mitades unidas con una varilla
        if _existing(d, c) or not u_ok(c):                       # (sin sitio para unir las dos mitades: un servo en cada una, más abajo)
            continue
        r, why = _fus_search(pl, sp, [("el canard", [c, C[c.id[:-1] + "L"]])], pick_types(m), radio)
        if r:
            _put_fus(pl, radio, r, [("ele",)], chn)
            done.add(c.id)
            notes.append("El canard se mueve con un servo dentro del morro.")
    for c in wing:
        if c.id in done:
            continue
        ex = _existing(d, c)
        b = _pocket_try(pl, sp, c, [ex[0]] if ex else pick_types(m), radio, ex[1] if ex else None, pose=pose_pref(d, c))
        if isinstance(b, tuple):
            notes.append(f"{c.name}: {b[1]}")
            continue
        if ex:
            notes.append(f"{c.name}: se usó el hueco de servo que ya tenía el diseño.")
        _put_pocket(pl, radio, c, b, chn.pair(c.type))
    # --- cola: primero un servo dentro del fuselaje con varilla recta; si no llega, un servo pequeño en la propia cola
    ht = [c for c in C.values() if c.kind == "htail"]
    vt = [c for c in C.values() if c.kind == "vtail"]
    groups = []
    if ht:
        if ht[0].type == "ruddervator":
            groups += [("la cola en V", [c]) for c in ht]
        else:
            groups.append(("el elevador", ht))
    if vt:
        groups += [("el timón", [c]) for c in vt]
    free = []
    for nm, cs in groups:
        ex = _existing(d, cs[0])
        if ex:
            one = len(cs) == 2 and u_ok(cs[0])                    # (sin sitio para el alambre que une las dos mitades: un servo en cada una)
            b = _pocket_try(pl, sp, cs[0], [ex[0]], radio, ex[1], 2 if one else 1, pose_pref(d, cs[0]))
            if cs[0].side != "L" and not isinstance(b, tuple):
                if one:
                    _put_one(pl, radio, cs[0], b, chn.one("elevator"))
                else:
                    _put_pocket(pl, radio, cs[0], b, chn.pair(cs[0].type))
                notes.append(f"{cs[0].name}: se usó el hueco de servo que ya tenía el diseño.")
            continue
        if len(cs) == 2 and not u_ok(cs[0]):                      # sin sitio para unir las dos mitades (turbina en medio): un servo en cada una
            b = _pocket_try(pl, sp, cs[0], pick_types(m, True), radio, pose=pose_pref(d, cs[0]))
            if not isinstance(b, tuple) and not b["hits"]:
                _put_pocket(pl, radio, cs[0], b, chn.pair(cs[0].type))
                notes.append("El elevador lleva dos servos, uno por mitad: por el centro no puede pasar el alambre que las uniría.")
                continue
        free.append((nm, cs))
    r, weak = None, {}
    if free and pl.F is not None and getattr(pl.F, "ty", 0.0):    # dos cuerpos: elevador y su timón en el izquierdo, el otro timón en el derecho
        from mech3d import radio_twin
        free = radio_twin.tail(pl, sp, free, pick_types(m), radio, chn)
    rest, x0 = [g for g in free if near and g[1][0].kind not in near["f"]], near["x"] if near else None
    free = [g for g in free if g not in rest]
    if free and len(free) <= 2 and not (pl.F is not None and getattr(pl.F, "ty", 0.0)):
        r, why = _fus_search(pl, sp, free, pick_types(m), radio, near=x0)
        if r is not None and max(q["tq"]["pct"] for q in r) > 100:    # llega, pero sin fuerza: se intenta antes en la propia cola
            weak = {q["ctl"].id: q for q in r}
            r = None
        elif r is not None:
            _put_fus(pl, radio, r, [(NAMES.get(cs[0].type),) for _, cs in free], chn)
            free = []
        if r is None and not weak and len(free) == 2 and free[0][1][0].kind != free[1][1][0].kind:       # al menos uno de los dos desde el fuselaje
            for i in (0, 1):
                r, _ = _fus_search(pl, sp, [free[i]], pick_types(m), radio, near=x0)
                if r is not None:
                    _put_fus(pl, radio, r, [(NAMES.get(free[i][1][0].type),)], chn)
                    free = [free[1 - i]]
                    break
    for nm, cs in free + rest:
        c = cs[0]
        if c.side == "L":
            continue
        b = _pocket_try(pl, sp, c, pick_types(m, True), radio, None, len(cs), pose_pref(d, c))
        w_ = weak.get(c.id)
        if w_ is not None and (isinstance(b, tuple) or b["hits"] or b["tq"]["pct"] >= w_["tq"]["pct"]):
            _put_fus(pl, radio, [w_], [(NAMES.get(c.type),)], chn)  # no hay nada mejor: el del fuselaje, aunque vaya justo
            continue
        if isinstance(b, tuple):
            notes.append(f"{c.name}: {b[1]}")
            continue
        if len(cs) == 2 and b["tq"]["pct"] > 90:                  # un solo servo se queda corto: uno para cada mitad
            b2 = _pocket_try(pl, sp, c, pick_types(m, True), radio, pose=pose_pref(d, c))
            if not isinstance(b2, tuple) and not b2["hits"] and b2["tq"]["pct"] < b["tq"]["pct"]:
                _put_pocket(pl, radio, c, b2, chn.pair(c.type))
                notes.append("El elevador lleva dos servos, uno por mitad: con uno solo faltaba fuerza.")
                continue
        if len(cs) == 2:                                          # elevador: un servo para las dos mitades
            _put_one(pl, radio, c, b, chn.one("elevator"))
        else:
            _put_pocket(pl, radio, c, b, chn.pair(c.type))
    if any(s["mount"] == "tail" for s in radio["servos"]):
        notes.append("Desde el fuselaje no llega una varilla recta a toda la cola: hay servos pequeños en la propia cola.")
    radio["channels"] = chn.names()
    radio["electronics"] = electronics(pl, radio)
    return normalize(radio), notes


class _Channels:
    """Reparto de canales en orden AETR: 1 alerón, 2 elevador, 3 gas, 4 timón, y los segundos servos y extras desde el 5."""

    def __init__(self):
        self.used, self.nm = {3}, OrderedDict(thr=3)

    def _take(self, pref, name):
        c = pref
        if c in self.used:
            c = next(i for i in range(5, 33) if i not in self.used)
        self.used.add(c)
        base, i = name, 2
        while name in self.nm:
            name, i = f"{base}{i}", i + 1
        self.nm[name] = c
        return c

    def one(self, typ):
        return self._take({"aileron": 1, "flaperon": 1, "elevon": 1, "elevator": 2, "ruddervator": 2, "rudder": 4}.get(typ, 5), NAMES.get(typ, typ))

    def pair(self, typ):
        a = self.one(typ)
        b = self._take({"elevon": 2, "ruddervator": 4}.get(typ, 5), NAMES.get(typ, typ))
        return [a, b]

    def names(self):
        o = OrderedDict(self.nm)
        for k, c in (("ail", 1), ("ele", 2), ("rud", 4)):
            if k not in o and c not in self.used:
                o[k] = c
        return dict(o)


def _put_one(pl, radio, ctl, b, ch):
    sid = servo_id(pl, ctl).rsplit("_", 1)[0]
    radio["servos"].append({"id": sid, "type": b["type"], "mount": b["mount"], "surface": ctl.kind, "side": ctl.side, "at": b["at"], "pos": None, "turn": "up",
                            "flip": b["flip"], "pose": "flat" if b["pose"].flat else "up", "ch": ch, "reverse": b["sol"]["dir"] < 0, "arm": dict(b["arm"]), "links": ["l_" + sid]})
    radio["links"].append({"id": "l_" + sid, "servo": sid, "control": ctl.id, "rod": rod_size(b["L"].len), "horn": dict(b["horn"])})


def _put_fus(pl, radio, rs, names, chn):
    for r, (nm,) in zip(rs, names):
        c = r["ctl"]
        sid = nm + (f"_{c.side}" if c.side != "C" and c.type != "elevator" else "")
        ch = chn.one(c.type) if not (c.type == "ruddervator" and any(s["id"].startswith("vt") for s in radio["servos"])) else chn._take(4, "vt")
        radio["servos"].append({"id": sid, "type": r["type"], "mount": "fuselage", "surface": c.kind, "side": c.side, "at": None, "pos": r["pos"], "turn": r["turn"],
                                "flip": r["flip"], "ch": ch, "reverse": r["sol"]["dir"] < 0, "arm": dict(r["arm"]), "links": ["l_" + sid]})
        radio["links"].append({"id": "l_" + sid, "servo": sid, "control": c.id, "rod": rod_size(r["L"].len, "carbon"), "horn": dict(r["horn"])})


def electronics(pl, radio):
    """Sitio orientativo de batería, variador y receptor (centros): el taller de equilibrio manda."""
    F, d = pl.F, pl.d
    out = {}
    if F is None:
        P = d.get("pod") or {}
        w = d["wing"]
        x0 = P["x"] if P.get("on") else w["x"]
        ln = P["length"] if P.get("on") else 0.6 * w["root_chord"]
        z = float(w["z"]) + 4
        for k, f in (("battery", 0.35), ("esc", 0.72), ("rx", 0.85)):
            out[k] = {"x": round(x0 + f * ln, 1), "y": 0.0, "z": round(z, 1)}
        return out
    ht = d["fuselage"].get("hatch") or {}
    xb = ht["x0"] + ht["len"] / 2 if ht.get("on") else 0.2 * F.Ln
    sx = [s["pos"]["x"] for s in radio["servos"] if s["pos"]]
    xr = (min(sx) - 45) if sx else pl.stats().get("cg_x", 0.35 * F.Ln)
    for k, x in (("battery", xb), ("esc", max(0.08 * F.Ln, 35.0)), ("rx", max(xr, xb + 30))):
        x = min(max(x, 10.0), F.Ln - 20)
        out[k] = {"x": round(float(x), 1), "y": 0.0, "z": round(float(F.zc(float(x))) - 0.25 * float(F.ab(float(x))[1]), 1)}
    if getattr(F, "ty", 0.0):                                     # dos cuerpos: batería y variador en cada uno; el receptor, en el derecho
        from mech3d import radio_twin
        out = radio_twin.electronics(out, F.ty)
    return out


# ----------------------------------------------------------------------------------------------------------- comprobar todo y avisar
STICK_TXT = {"ail": "alabeo (palanca derecha a los lados)", "ele": "cabeceo (palanca derecha arriba y abajo)", "rud": "guiñada (palanca izquierda a los lados)",
             "thr": "gas", "flap": "flaps (interruptor)", "spoiler": "spoilers (interruptor)"}


def _n(v, k=0):
    """Número en español (coma decimal)."""
    return f"{v:.{k}f}".replace(".", ",")


class _Warn(list):
    def put(self, level, code, text, servo=None, link=None, control=None, fix=None, label="Arreglar", auto=False):
        f = None
        if fix or auto:
            f = {"label": label, "set": fix or []}
            if auto:
                f["auto"] = True
        self.append({"id": f"{code}:{link or servo or control or ''}:{len(self)}", "level": level, "code": code, "text": text, "servo": servo, "link": link,
                     "control": control, "fix": f})


def _better(pl, sp, ctl, s, l, q, rng):
    """Brazo y cuerno mejores para este enlace sin mover el servo: parches para el botón «Arreglar» (o None)."""
    best = None
    for hs in (l["horn"]["side"], -l["horn"]["side"]):
        for side in (1,) if q.flat else (s["arm"]["side"], -s["arm"]["side"]):
            f = fit_link(pl, ctl, q, s["mount"], side, hs, l["horn"]["at"], rng)
            if f is None:
                continue
            sc, L, st, arm, horn, sol = f
            hit = rod_check(sp, L, s["mount"], l["rod"]["d"] / 2, (0.0,))["hits"]
            sc += 1000 * len(hit) + (0 if hs == l["horn"]["side"] else 8) + (0 if side == s["arm"]["side"] else 4)
            if best is None or sc < best[0]:
                best = (sc, arm, horn, sol)
        if best is not None and best[0] < 60:
            break
    if best is None or best[0] >= 1000:
        return None
    _, arm, horn, sol = best
    return [{"kind": "servo", "id": s["id"], "set": {"arm": arm, "reverse": sol["dir"] < 0}},
            {"kind": "link", "id": l["id"], "set": {"horn": {k: horn[k] for k in ("h", "hole", "side", "at", "x_off")}}}]


def _poses(pl, sp, ctl, s, radio, area):
    """Las dos posturas de un servo del ala o de la cola (lado derecho), ya medidas para que al tocar un botón no haya que calcular nada:
    {flat: {fits, protrude, why, set}, up: {…}, best, small?: {type, short, set}}. `set` = brazo, cuerno y giro que van con esa postura (para los dos lados)."""
    twins = [ctl] + ([pl.ctls[ctl.id[:-1] + "L"]] if ctl.side == "R" and ctl.id[:-1] + "L" in pl.ctls else [])
    by = {l["control"]: l for l in radio["links"]}
    xc = s.get("xc")

    def one(ty, pose):
        q, m, why = pocket(pl, ctl, ty, s["at"], xc, pose)
        if q is None:
            return {"fits": False, "protrude": None, "why": why, "set": None}, None
        o = {"fits": True, "protrude": m["protrude"], "why": None, "set": None}
        b = _pose_try(pl, sp, ctl, [ty], radio, s["at"], area, pose)
        if not isinstance(b, dict):
            return dict(o, fits=False, why="no hay forma de unirlo a su mando sin que se trabe"), None
        out = []
        for i, c in enumerate(twins):
            l = by.get(c.id)
            if l is None:
                continue
            mir = i == 1
            out += [{"kind": "servo", "id": l["servo"], "set": {"pose": pose, "flip": b["flip"], "type": ty, "arm": dict(b["arm"], angle0=-b["arm"]["angle0"] if mir else b["arm"]["angle0"]),
                                                                "reverse": b["sol"]["dir"] * (-1 if mir and not c.surf.vert else 1) < 0}},
                    {"kind": "link", "id": l["id"], "set": {"rod": rod_size(b["L"].len), "horn": dict(b["horn"])}}]
        return dict(o, set=out), b
    if not can_flat(pl, ctl):
        q = pocket(pl, ctl, s["type"], s["at"], xc, "up")
        return {"up": {"fits": q[0] is not None, "protrude": q[1] and q[1]["protrude"], "why": q[2], "set": None}, "best": "up"}
    o = {k: one(s["type"], k)[0] for k in ("flat", "up")}
    o["best"] = servo_pose.mejor(o["flat"]["protrude"] if o["flat"]["fits"] else None, o["up"]["protrude"] if o["up"]["fits"] else None) if o["flat"]["fits"] or o["up"]["fits"] else "flat"
    if not o["flat"]["fits"] or o["flat"]["protrude"] > servo_pose.ASOMA:      # uno más pequeño que sí se acuesta entero, con fuerza de sobra
        g = servo_type(s["type"])["g"]
        for ty in sorted((t for t in ("3.7g", "5g", "9g") if servo_type(t)["g"] < g), key=lambda t: -servo_type(t)["g"]):
            v, b = one(ty, "flat")
            if v["fits"] and v["protrude"] <= servo_pose.ASOMA and b["tq"]["pct"] <= 60 and not b["hits"]:
                o["small"] = {"type": ty, "short": servo_type(ty)["short"], "protrude": v["protrude"], "set": v["set"]}
                break
    return o


def check(d, kind="print3d", zones=False, pl=None):
    """Diseño normalizado CON `radio` → respuesta completa de /api/plane/radio/check (con lo interno en claves «_»: usa strip())."""
    radio = d.get("radio")
    if not radio:
        return None
    pl = pl or plane_of(d, kind)
    sp = Space(pl)
    rs = Res(pl, radio)
    res = rs.json()
    W = _Warn()
    by_s, by_c = {s["id"]: s for s in res["servos"]}, {c["id"]: c for c in res["controls"]}
    ends = {}

    def twin(s):
        """El servo y su gemelo del otro lado (en ala y cola comparten hueco en espejo: el tamaño se cambia en los dos)."""
        c = next((l["control"] for l in res["links"] if l["servo"] == s["id"]), "")
        o = c[:-1] + {"R": "L", "L": "R"}.get(c[-1:], "?")
        return [s["id"]] + ([l["servo"] for l in res["links"] if l["control"] == o and by_s[l["servo"]]["mount"] != "fuselage"] if s["mount"] != "fuselage" else [])
    # --- servos
    for s in res["servos"]:
        q = rs.pose.get(s["id"])
        if q is None:
            fx, lab = None, "Buscarle sitio"
            c0 = pl.ctls.get(next((l["control"] for l in res["links"] if l["servo"] == s["id"]), ""))
            if s.get("pose") == "flat" and c0 is not None and s["mount"] != "fuselage":      # acostado no cabe: uno más pequeño o, si tampoco, de pie
                o = _poses(pl, sp, pl.ctls.get(c0.id[:-1] + "R", c0) if c0.side == "L" else c0, dict(s, at=0.5 if s["at"] is None else s["at"]), radio, 1)
                fx, lab = (o["small"]["set"], f"Usar uno de {o['small']['short']}") if o.get("small") else (o["up"]["set"], "Ponerlo de pie") if o["up"]["set"] else (None, lab)
            W.put("red", "no_fit", f"{sname(s, res)}: {s['why']}.", servo=s["id"], fix=fx, auto=fx is None, label=lab)
            continue
        l0 = next((l for l in res["links"] if l["servo"] == s["id"]), None)
        ctl = pl.ctls.get(l0["control"]) if l0 else None
        h = body_hits(sp, q, s["mount"], ctl)
        for o in res["servos"]:
            p = rs.pose.get(o["id"])
            if o["id"] > s["id"] and p is not None and _boxes(q, p):
                h.append(sname(o, res).lower())
        if h:
            W.put("red", "servo_hits", f"{sname(s, res)}: choca con {' y '.join(dict.fromkeys(h))}. Muévelo un poco.", servo=s["id"], auto=True, label="Buscarle sitio")
        if s["mount"] != "fuselage" and q.meta["protrude"] > 0.5:
            p = q.meta["protrude"]
            W.put("yellow" if p > 16 and pl.foam is None else "info", "protrude", f"{sname(s, res)}: asoma {_n(p)} mm fuera de la piel. Vuela igual; tápalo con un carenado o cinta.",
                  servo=s["id"])
        if s["mount"] == "fuselage" and pl.F is not None and pl.F.W >= 20 and near_joint(pl, float(q.center[0]), q.T["ears"] / 2 + 5):
            W.put("yellow", "near_joint", f"{sname(s, res)}: queda encima de una unión del fuselaje; la bandeja habría que meterla con los dos trozos ya pegados. "
                  "Muévelo unos centímetros si puedes.", servo=s["id"])
        if s["ch"] > 16:
            W.put("red", "no_channel", f"{sname(s, res)}: usa el canal {s['ch']} y tu receptor llega como mucho al 16.", servo=s["id"], auto=True)
        if not s["links"]:
            W.put("yellow", "spare", f"{sname(s, res)}: no está unido a ningún mando.", servo=s["id"])
        mv = (q.meta or {}).get("xc_moved") if s["mount"] != "fuselage" else None
        if mv and mv[0] > 3:                                      # servo.xc: puesto a mano a lo largo de la cuerda
            W.put("info", "xc", f"{sname(s, res)}: lo dejo al {_n(q.meta['xc'] * 100)} % de la cuerda: ahí está {'la' if mv[1] == 'bisagra' else 'el'} {mv[1]}.", servo=s["id"])
    # --- enlaces
    for l in res["links"]:
        L = l.get("_L")
        s, c = by_s[l["servo"]], by_c.get(l["control"])
        if L is None or c is None:
            if s["ok"]:
                W.put("red", "no_fit", f"{sname(s, res)}: {l['why']}.", servo=s["id"], link=l["id"], auto=True)
            continue
        ctl, rng, q = pl.ctls[l["control"]], c["range"], rs.pose[s["id"]]
        nm = c["name"]
        first = s["links"][0] == l["id"]
        if first and (l["dir"] < 0) != s["reverse"]:
            W.put("red", "reversed", f"{nm}: se mueve al revés. Hay que invertir el canal {s['ch']} en la emisora.", servo=s["id"], link=l["id"], control=c["id"],
                  fix=[{"kind": "servo", "id": s["id"], "set": {"reverse": not s["reverse"]}}], label="Invertir")
        hmin = horn_min(ctl, rs.ls[l["id"]], l["horn"]["side"])
        if ctl.spoiler:
            zu, zl = ctl.thick(rs.ls[l["id"]], ctl._x(rs.ls[l["id"]]))
            hmin = ((zu - zl) + 3.0) / math.cos(math.radians(max(rng)))
        t = max(abs(l["th_up"]), abs(l["th_dn"]))
        fx = None
        if not l["reach"] or l["horn"]["h"] < hmin - 1.0 or t > 57 or t < 14:
            fx = _better(pl, sp, ctl, s, l, q, rng)
        if not l["reach"]:
            W.put("red", "bind", f"{nm}: el enlace se traba antes de llegar al recorrido pedido (llega a {_n(max(0, l['geo']['de_lim'][1]))}° / {_n(min(0, l['geo']['de_lim'][0]))}°). "
                  "Cambia el agujero del brazo o del cuerno.", servo=s["id"], link=l["id"], control=c["id"], fix=fx, auto=fx is None)
        elif t > SERVO_MAX:
            W.put("red", "short_arm", f"{nm}: el brazo es demasiado corto; el servo tendría que girar {_n(t)}° y sólo gira unos 60°.", servo=s["id"], link=l["id"], control=c["id"], fix=fx)
        elif t > 57:
            W.put("yellow", "short_arm", f"{nm}: brazo corto; el servo gira {_n(t)}°, casi al límite.", servo=s["id"], link=l["id"], control=c["id"], fix=fx)
        elif t < 14:
            W.put("yellow", "short_horn", f"{nm}: el servo casi no gira ({_n(t)}°): poca fuerza y poca precisión. Usa un agujero más corto en el brazo o más alto en el cuerno.",
                  servo=s["id"], link=l["id"], control=c["id"], fix=fx)
        if l["horn"]["h"] < hmin - 1.0:
            W.put("red", "short_horn", f"{nm}: el cuerno es demasiado corto; la varilla rozaría la piel.", servo=s["id"], link=l["id"], control=c["id"], fix=fx or
                  [{"kind": "link", "id": l["id"], "set": {"horn": {"h": math.ceil(hmin * 2) / 2}}}])
        prof = s["mount"] == "fuselage" and pl.F is not None and pl.F.W < 20
        ths = [max(min(x, L.th_lim[1]), L.th_lim[0]) for x in (l["th_dn"], 0.0, l["th_up"])]
        rc = rod_check(sp, L, "wing_" if prof else s["mount"], l["rod"]["d"] / 2, ths)
        hits = rc["hits"]
        if prof:
            hits = [h for h in hits if h != "el fuselaje"] + (["el fuselaje"] if _profile_cross(pl, L) else [])
        hits = list(dict.fromkeys(hits + horn_hits(sp, ctl, rs.ls[l["id"]], l["horn"]["side"], L, rng)))
        if hits:
            W.put("red", "rod_hits", f"{nm}: la varilla atraviesa {' y '.join(hits)}. Cambia el lado del cuerno o mueve el servo.", servo=s["id"], link=l["id"], control=c["id"], auto=True,
                  label="Buscar otro camino")
        l["skew"] = round(skew(L), 1)
        if l["skew"] > SKEW_MAX:
            W.put("yellow", "skew", f"{nm}: la varilla trabaja torcida ({_n(l['skew'])}°) y un doblez en Z se atascaría. Ponle una rótula (ball link) en cada punta: ya están en la lista de compra.",
                  servo=s["id"], link=l["id"], control=c["id"])
        x = rc["exit"]
        l["exit"] = None if x is None else {"p": _r(x["p"], 3), "dir": _r(x["dir"], 6), "len": round(x["len"], 1), "t": round(x["t"], 5)}
        area = c["area_mm2"] * (2 if any((o.get("follows") or {}).get("id") == c["id"] for o in res["controls"]) else 1)
        l["torque"] = tq = torque2(pl, L, l, rng, area, c["chord"], servo_type(s["type"]))
        if tq["pct"] > 70:
            T = table()["order"]
            up = next((k for k in T[T.index(s["type"]) + 1:] if servo_type(k)["torque"] * 0.6 > tq["need"]), None)
            W.put("red" if tq["pct"] > 110 else "yellow", "torque", f"{nm}: el servo va justo de fuerza (estimado: pide {_n(tq['need'], 1)} de {_n(tq['have'], 1)} kg·cm a unos "
                  f"{_n(vmax_ms(pl) * 3.6)} km/h).", servo=s["id"], link=l["id"], control=c["id"],
                  fix=[{"kind": "servo", "id": i, "set": {"type": up}} for i in twin(s)] if up else None, label=f"Usar {servo_type(up)['short']}" if up else "Arreglar")
        l["_want"] = l["guides"] = guides(l, x, L, rod_free(l["rod"])) if s["mount"] == "fuselage" and pl.foam is None else 0
        ends[l["id"]] = [(L.A(t), L.H(L.delta(t) or 0.0)) for t in ths]
    placed = None
    if any(l.get("_want") for l in res["links"]):       # guías que de verdad tienen sitio
        from mech3d import radio_build
        placed = radio_build.rod_guides({k: v for k, v in d.items() if k != "radio"}, dict(res, _pl=pl, _rs=rs))
    for l in res["links"]:
        if l["id"] not in ends:
            continue
        s, c, L, x = by_s[l["servo"]], by_c[l["control"]], l["_L"], l["exit"]
        inside = x["t"] * L.len if x else 0.0
        if placed is not None:
            l["guides"] = sum(1 for _, ls in placed if any(q["id"] == l["id"] for q in ls))
        span = max(L.len - inside, inside / (l["guides"] + 1)) if x else L.len
        if span > rod_free(l["rod"]) * 1.1:
            r2 = {"kind": "carbon", "d": 3.0 if l["rod"]["kind"] == "wire" or l["rod"]["d"] < 3 else 4.0}
            W.put("yellow", "long_rod", f"{c['name']}: la varilla tiene {_n(span)} mm sin apoyo y se puede doblar al empujar. Ponla más gruesa.", servo=s["id"], link=l["id"],
                  control=c["id"], fix=[{"kind": "link", "id": l["id"], "set": {"rod": r2}}] if l["rod"] != r2 else None, label=f"Carbono de {_n(r2['d'])} mm")
    ids = list(ends)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if min(np.abs(ends[a][1][0] - ends[b][1][0]).sum(), np.abs(ends[a][1][1] - ends[b][1][1]).sum()) > 900:
                continue
            if min(seg_dist(*p, *q) for p in ends[a] for q in ends[b]) < 3.0:
                W.put("yellow", "rods_cross", "Dos varillas se tocan al moverse: separa los servos o cambia el lado de un brazo.", link=a, auto=True)
    # --- mandos sin servo
    have = {l["control"] for l in res["links"] if l.get("_L") is not None}
    for c in res["controls"]:
        if c["id"] in have or c["follows"]:
            continue
        opt = c["type"] in ("flap", "spoiler")
        W.put("yellow" if opt else "red", "no_servo", f"{c['name']}: no tiene servo" + (". Puede volar igual si lo dejas pegado en su sitio." if opt else "."), control=c["id"],
              auto=True, label="Poner servos automáticamente")
    for c in res["controls"]:
        if c["follows"]:
            o = by_c[c["follows"]["id"]]
            u, why = c["follows"].get("wire"), c["follows"].get("why")
            W.put("yellow" if why else "info", "follows", f"{c['name']}: se mueve junto con {o['name'].lower()}" + (
                ": en espuma es una sola pieza." if c["follows"]["how"] != "varilla en U" else
                f", unido con un alambre, pero {why}. Mejor un servo en cada mitad." if why else
                f" gracias a un alambre en U de {_n(u['d'], 1)} mm que va por la bisagra y une las dos mitades."), control=c["id"], auto=bool(why))
    for c in res["controls"]:                                     # la bisagra impresa (frente redondo y canal) tiene tope
        top, h = max(abs(v) for v in c["range"]), pl.ctls[c["id"]].c.get("rnd")
        if pl.foam is None and h and top > h["top"]:
            W.put("yellow", "hinge_max", f"{c['name']}: le pides {_n(top)}° y la bisagra impresa llega a {_n(h['top'])}°. Baja su recorrido.", control=c["id"])
    res["channels"] = channel_table(pl, res, W)
    res["tx"] = tx_steps(pl, res)
    order = {"red": 0, "yellow": 1, "info": 2}
    res["warnings"] = sorted(W, key=lambda w: order[w["level"]])
    res["buy"] = shopping(pl, res)
    res["masses"] = masses(pl, res)
    res["mass_g"] = round(sum(m["g"] for m in res["masses"]), 1)
    res["ok"], res["kind"] = not any(w["level"] == "red" for w in W), kind
    res["vmax_kmh"] = round(vmax_ms(pl) * 3.6)
    if zones:
        res["zones"] = _zones(pl, sp, rs, res)
        P = {}
        for l in res["links"]:                                    # las dos posturas de cada uno: el izquierdo, las del derecho
            s, c = by_s[l["servo"]], pl.ctls.get(l["control"])
            if s["mount"] == "fuselage" or c is None or s["at"] is None:
                continue
            k = c.id[:-1] + "R" if c.side == "L" else c.id
            if k not in P:
                P[k] = _poses(pl, sp, pl.ctls[k], s, radio, 2 if any((o.get("follows") or {}).get("id") == c.id for o in res["controls"]) else 1)
            s["poses"] = P[k]
    r = copy.deepcopy(radio)                                      # sitio resuelto: es lo que conviene guardar
    for a in r["servos"]:
        b = by_s[a["id"]]
        a["pos"], a["at"] = b["pos"], b["at"]
    for a in r["links"]:
        b = next(l for l in res["links"] if l["id"] == a["id"])
        if b.get("_L") is not None:
            a["horn"]["at"], a["len"] = b["horn"]["at"], b["len"]
    res["radio"] = r
    res["_pl"], res["_rs"] = pl, rs
    return res


def guides(l, x, L, free):
    """Guías interiores que hacen falta para que ningún tramo dentro del fuselaje pase del largo libre."""
    if x is None:
        return 0
    return min(int(math.ceil(x["t"] * L.len / free)) - 1 + (1 if L.len > free * 0.75 else 0), 3)


def cname(c, res):
    """Nombre del mando de una varilla: sin «derecho/izquierdo» cuando también arrastra a su otra mitad."""
    n = c["name"]
    return n.replace(" derecho", "").replace(" izquierdo", "") if any((q["follows"] or {}).get("id") == c["id"] for q in res["controls"]) else n


def sname(s, res):
    c = next((l["control"] for l in res["links"] if l["servo"] == s["id"]), None)
    n = next((cname(q, res) for q in res["controls"] if q["id"] == c), None)
    return f"Servo de {n.lower()}" if n else f"Servo «{s['id']}»"


def _boxes(a, b):
    """¿Se pisan las cajas de dos servos? (ejes separadores; caja sin orejas + orejas)."""
    def parts(p):
        T = p.T
        return [(p.o + p.w * T["H"] / 2, (T["L"] / 2, T["W"] / 2, T["H"] / 2)), (p.o + p.w * (T["ear_z"] + T["ear_t"] / 2), (T["ears"] / 2, T["W"] / 2, T["ear_t"] / 2))]
    if np.linalg.norm(a.center - b.center) > 90:
        return False
    A, B = np.array([a.u, a.v, a.w]), np.array([b.u, b.v, b.w])
    ax = list(A) + list(B) + [c for c in (np.cross(p, q) for p in A for q in B) if np.linalg.norm(c) > 1e-6]
    for ca, ha in parts(a):
        for cb, hb in parts(b):
            if all(abs((cb - ca) @ n) < sum(abs(A[i] @ n) * ha[i] + abs(B[i] @ n) * hb[i] for i in range(3)) - 1e-6 for n in ax):
                return True
    return False


SRC_TXT = {"ail": "Alerón", "ele": "Elevador", "rud": "Timón", "flap": "Flaps", "spoiler": "Spoilers"}


def tx_line(c, diff):
    """Lo que se pone en la emisora para el mando c, con los signos de EdgeTX (palanca de elevador hacia DELANTE = +).
    Devuelve (líneas de Mezclas, [grados a −100 %, grados a +100 %]).
    Con una sola palanca, la línea va al ±100 % y los grados de cada lado se ajustan en Salidas (mínimo y máximo): así sale solo el diferencial.
    Con varias, los dos topes valen lo mismo y cada palanca lleva su parte."""
    m, r = c["mix"], c["range"]
    one = len(m) == 1
    M = max(abs(r[0]), abs(r[1]), 1e-6)
    out = []
    for k, g in m.items():
        w = math.copysign(100.0, g) if one else 100.0 * g / M
        if k == "ele":
            w = -w
        w = int(round(w))
        q = {"src": k, "weight": w, "text": f"{SRC_TXT[k]} {w:+d} %".replace("-", "−")}
        if k in ("flap", "spoiler"):                              # interruptor o rueda: −100…+100; con peso y compensación a la mitad, arriba = recto
            h = int(round(w / 2))
            q.update(weight=h, offset=h, text=f"{SRC_TXT[k]}: peso {h:+d} %, compensación (Offset) {h:+d}".replace("-", "−"))
        elif k == "ail" and not one and diff > 0.005:
            q.update(dif=int(round(100 * diff)))
            q["text"] += f", diferencial (Dif.) {q['dif']}"
        out.append(q)
    return out, ([r[0], r[1]] if one else [-M, M])


def tx_deg(row, st):
    """Grados del mando que daría la emisora ajustada como dice la fila de la tabla (para comprobarla contra `demand`). st = nuestras palancas."""
    x = 0.0
    for i in row["inputs"]:
        k = i["src"]
        v = float(st.get(k, 0.0) or 0.0)
        v = -v if k == "ele" else 2 * v - 1 if k in ("flap", "spoiler") else v
        y = i["weight"] * v
        if i.get("dif") and y < 0:
            y *= 1 - i["dif"] / 100
        x += y + i.get("offset", 0)
    x = min(max(x / 100, -1.0), 1.0)
    return x * row["full"][1] if x >= 0 else -x * row["full"][0]


def tx_steps(pl, res):
    """Cómo dejar lista la emisora, paso a paso: [{t: título, x: texto}]. Lo enseñan la página, la hoja impresa y el LEEME."""
    R, rows = res["radio"], res["channels"]
    inv = [f"CH{r['ch']}" for r in rows if r["reverse"]]
    ex = int(round(100 * float((R.get("expo") or {}).get("ail") or 0)))
    fl = any("offset" in i for r in rows for i in r["inputs"])
    ne = n_esc(pl) if any(r["name"].startswith("Gas") for r in rows) else 0
    out = [("Receptor", "Compra uno que hable el mismo idioma (protocolo) que el módulo de radio de tu emisora: ELRS, Multiprotocolo… Lo dice la etiqueta o el manual de tu TX16S."),
           ("Modelo nuevo", "Con la tecla MDL llegas a la lista de modelos y a sus ajustes. Crea uno de tipo avión. El orden de canales es AETR: alerón, elevador, gas, timón."),
           ("Enlaza el receptor", "En los ajustes del modelo enciende el módulo de radio (RF interno) con el protocolo de tu receptor. Pon el receptor en modo enlace como diga su manual y pulsa «Enlazar» (Bind) en la "
            "emisora. Cuando su luz quede fija, ya hablan entre ellos. Se hace una sola vez."),
           ("Entradas (Inputs)", "Una línea por palanca, con peso 100" + (f" y expo {ex} para que sea suave cerca del centro" if ex else "") + ". El gas, sin expo."),
           ("Mezclas (Mixes)", "En cada canal copia lo que dice la tabla, con sus signos." + (" Para los flaps o spoilers usa un interruptor: con él arriba tienen que quedar rectos." if fl else "")),
           ("Salidas (Outputs)", (f"Pon la dirección en INV en {', '.join(inv)}." if inv else "Deja todas las direcciones en normal.") + " Después, con cada palanca a tope, ajusta el mínimo y el máximo hasta que el mando "
            "se mueva los grados de la tabla. Algunos servos giran al lado contrario: si un mando va al revés, cambia ahí su dirección."),
           ("Corte de gas", "En Funciones especiales (Special Functions) elige un interruptor, la función «Override» (anular) sobre CH3 con valor −100, y actívala. Con ese interruptor puesto el motor no arranca aunque subas el gas."),
           ("Si se pierde la señal (failsafe)", "Tiene que quedar el gas a cero y los mandos centrados. Según el receptor se ajusta en la emisora o en el propio receptor. Pruébalo sin hélice: apaga la emisora y el motor debe pararse."),
           ("Antes de cada vuelo", "Enciende primero la emisora y luego el avión; al terminar, al revés. La primera vez, siempre sin hélice.")]
    if ne > 1:
        out.insert(3, ("Varios motores", f"Los {ne} variadores van juntos al canal del gas con un cable en Y. Si cada uno trae BEC (los 5 V del cable rojo), deja sólo uno conectado al receptor y saca el "
                       "pin rojo de los demás, salvo que su manual diga que se pueden unir. Calibra todos a la vez para que arranquen igual."))
    if ne == 0:
        out = [q for q in out if q[0] != "Corte de gas"]
    out.append(("Palancas: modo " + str(R["mode"]), "El modo (qué lleva cada palanca) es un ajuste general de la emisora, no del modelo: tecla SYS, ajustes de la radio. En modo " + (
        "1 el gas va en la palanca derecha." if R["mode"] == 1 else "2 el gas va en la palanca izquierda.")))
    return [{"t": a, "x": b} for a, b in out]


def ends_txt(c):
    """«sube 22° · baja 15°» (o a la derecha / izquierda en los timones)."""
    lo, hi = c["range"]
    a, b = ("derecha", "izquierda") if c["type"] == "rudder" else ("arriba", "abajo")
    return " · ".join(f"{t} {_n(abs(v))}°" for t, v in ((a, hi), (b, lo)) if abs(v) > 0.5)


def n_esc(pl):
    """Cuántos variadores lleva (uno por motor)."""
    n = 1
    if pl.F0 is not None and pl.v3:
        try:
            from mech3d import aircraft_body as bd
            n = sum(m["sides"] for m in bd.motors(pl.d, pl.F0, pl.surfs)) or 1
        except Exception:
            pass
    return n


def channel_table(pl, res, W=None):
    """Qué poner en cada canal de la emisora (orden AETR) + avisos de canales repetidos."""
    by_c = {c["id"]: c for c in res["controls"]}
    links = {l["id"]: l for l in res["links"]}
    rows = OrderedDict()
    thr = res["radio"]["channels"].get("thr", 3)
    if (pl.d.get("engines") or {}).get("layout") != "none" and not (pl.fw and pl.d["motor"]["mount"] == "none"):
        ne = n_esc(pl)
        rows[thr] = {"ch": thr, "name": "Gas (variador)" if ne == 1 else f"Gas ({ne} variadores)", "servos": [], "inputs": [{"src": "thr", "weight": 100, "text": "Gas +100 %"}],
                     "reverse": False, "full": None, "ends": "",
                     "note": ("Conecta aquí el cable de señal del variador." if ne == 1 else f"Une los cables de señal de los {ne} variadores con un cable en Y y conéctalo aquí.")
                     + " Quita la hélice para las pruebas."}
    for s in sorted(res["servos"], key=lambda s: s["ch"]):
        c = by_c.get(links[s["links"][0]]["control"]) if s["links"] and s["links"][0] in links else None
        if c is None:
            continue
        inp, full = tx_line(c, res["radio"]["diff"])
        row = {"ch": s["ch"], "name": c["name"], "servos": [s["id"]], "inputs": inp, "reverse": bool(s["reverse"]), "note": "", "full": full, "ends": ends_txt(c)}
        if s["ch"] in rows:
            o = rows[s["ch"]]
            if not o["servos"]:
                if W is not None:
                    W.put("red", "same_channel", f"El canal {s['ch']} es el del gas y también el de {c['name'].lower()}.", servo=s["id"], auto=True)
                continue
            # cable en Y: la señal es la misma para los dos servos
            p = next(q for q in res["servos"] if q["id"] == o["servos"][0])
            cp = by_c[links[p["links"][0]]["control"]]
            same = [c["mix"].get(k, 0) * cp["mix"].get(k, 0) for k in set(c["mix"]) | set(cp["mix"])]
            opp = all(v < 0 for v in same)
            if not (opp or all(v > 0 for v in same)):
                if W is not None:
                    W.put("red", "same_channel", f"{c['name']} y {cp['name'].lower()} no pueden compartir el canal {s['ch']}: hacen cosas distintas.", servo=s["id"], auto=True,
                          label="Dar otro canal")
            elif (p["reverse"] != s["reverse"]) != opp and W is not None:
                W.put("red", "same_channel", f"{c['name']} comparte el canal {s['ch']} con {cp['name'].lower()} (cable en Y) y uno de los dos giraría al revés. Usa otro canal o "
                      "cambia de lado el brazo.", servo=s["id"], auto=True, label="Dar otro canal")
            o["servos"].append(s["id"])
            o["note"] = "Dos servos con un cable en Y."
            o["name"] += f" + {c['name'].lower()}"
            continue
        rows[s["ch"]] = row
    for r in rows.values():
        srcs = {i["src"] for i in r["inputs"]}
        t = []
        if len(srcs) > 1:
            t.append("Dos palancas en el mismo canal: pon una línea por cada una en Mezclas.")
            if "ele" in srcs:
                t.append("Prueba primero los alerones" if "ail" in srcs else "Prueba primero el timón")
                t[-1] += ": si este mando va al revés, invierte este canal. Si después sólo falla el cabeceo, cambia el signo del peso del Elevador en los dos canales; no los inviertas."
        elif "ele" in srcs:
            t.append("El peso va en negativo porque en EdgeTX la palanca hacia delante cuenta como positiva.")
        if any(i.get("dif") for i in r["inputs"]):
            t.append("El diferencial hace que el que baja se mueva menos: si ves lo contrario, ponlo con el otro signo.")
        r["note"] = " ".join([r["note"]] * bool(r["note"]) + t)
    return [rows[k] for k in sorted(rows)]


def shopping(pl, res):
    """Lista de compra: servos, varillas, terminales, alargadores y receptor."""
    out, cnt = [], OrderedDict()
    for s in res["servos"]:
        cnt[s["type"]] = cnt.get(s["type"], 0) + 1
    for k, n in cnt.items():
        T = servo_type(k)
        out.append({"what": T["name"], "qty": n, "group": "servo", "detail": f"≈ {_n(T['L'], 1)} × {_n(T['W'], 1)} × {_n(T['H'], 1)} mm, {_n(T['torque'], 1)} kg·cm. Mide el tuyo antes de {'imprimir' if pl.foam is None else 'cortar'}."})
    for l in res["links"]:
        if not l["ok"]:
            continue
        s = next(q for q in res["servos"] if q["id"] == l["servo"])
        c = next(q for q in res["controls"] if q["id"] == l["control"])
        R = table()["rods"][l["rod"]["kind"]]
        out.append({"what": f"{R['name']} de {_n(l['rod']['d'], 1)} mm", "qty": 1, "group": "rod", "link": l["id"],
                    "detail": f"{cname(c, res)}: {_n(l['len'], 1)} mm entre agujeros. Brazo a {_n(s['arm']['len'])} mm, cuerno a {_n(l['horn']['h'], 1)} mm de la bisagra."})
    n = sum(1 for l in res["links"] if l["ok"])
    k = sum(1 for l in res["links"] if l["ok"] and (l.get("skew") or 0) > SKEW_MAX)
    if n - k:
        out.append({"what": "Clevis o tope ajustable", "qty": n - k, "group": "rod", "detail": "Uno por varilla, para ajustar el neutro."})
    if k:
        out.append({"what": "Rótula (ball link) para varilla", "qty": 2 * k, "group": "rod",
                    "detail": "Una en cada punta de las varillas que trabajan torcidas: " + ", ".join(cname(next(q for q in res["controls"] if q["id"] == l["control"]), res).lower()
                                                                                                  for l in res["links"] if l["ok"] and (l.get("skew") or 0) > SKEW_MAX) + ". También ajustan el neutro."})
    if any((c["follows"] or {}).get("how") == "varilla en U" for c in res["controls"]):
        for c in res["controls"]:
            u = (c["follows"] or {}).get("wire")
            if u:
                out.append({"what": f"Alambre de acero de {_n(u['d'], 1)} mm (en U)", "qty": 1, "group": "rod",
                            "detail": f"{_n(u['len'] + 10)} mm de largo. Une las dos mitades del elevador: {_n(u['span'])} mm rectos por la bisagra y una pata de {_n(u['leg'])} mm doblada hacia atrás en cada punta."})
    for q in (h for k, s in pl.surfs.items() for h in ac._mnd().info(s, pl.raw[k])) if pl.foam is None else ():      # varillas de las bisagras de pasador
        if q["kind"] == "pin":
            out.append({"what": f"Varilla recta de {_n(q['d'], 1)} mm (bisagra)", "qty": q["sides"], "group": "rod",
                        "detail": f"{q['label']}: {_n(q['len'])} mm de largo, de carbono (de acero pesa más). El mando gira sobre ella."})
        elif q["kind"] == "ca":
            out.append({"what": f"Bisagra de lámina de {_n(ac._mnd().CA_L)} mm", "qty": q["sides"] * q["n"], "group": "rod",
                        "detail": f"{q['label']}: {_n(ac._mnd().CA_L)} × {_n(2 * q['depth'])} mm. Se pegan con cianoacrilato fluido."})
    rx = (res["radio"]["electronics"] or {}).get("rx")
    for s in res["servos"]:
        if rx is None or s["pos"] is None:
            continue
        p = s["pos"]
        need = abs(p["x"] - rx["x"]) + abs(p["y"] - rx["y"]) + abs(p["z"] - rx["z"]) + 40
        have = servo_type(s["type"])["cable"]
        s["cable_mm"] = round(need)
        s["extension_mm"] = 0
        if need > have:
            e = next((q for q in (100, 150, 200, 300, 450, 600, 900, 1200) if q >= need - have), 1500)
            s["extension_mm"] = e
            out.append({"what": f"Alargador de servo de {e} mm", "qty": 1, "group": "cable", "servo": s["id"], "detail": f"{sname(s, res)}: el cable tiene que recorrer unos {_n(need)} mm."})
    ne = n_esc(pl)
    if ne > 1:
        out.append({"what": f"Cable en Y para {ne} variadores", "qty": ne - 1, "group": "cable", "detail": "Junta los cables de señal de los variadores en el canal del gas (CH3)."})
    ch = max([s["ch"] for s in res["servos"]] + [3])
    out.append({"what": f"Receptor de {next((q for q in (4, 6, 8, 12, 16) if q >= ch), 16)} canales o más", "qty": 1, "group": "rx", "detail": f"Se usan canales hasta el {ch}. Tiene que hablar el mismo idioma que tu emisora."})
    return out


def masses(pl, res):
    """Pesos con su sitio (g, mm) para el equilibrio: servos, varillas y cuernos."""
    out = []
    for s in res["servos"]:
        if s["pos"]:
            out.append({"id": s["id"], "what": sname(s, res), "g": s["g"], **{k: round(s["pos"][k], 1) for k in "xyz"}})
    for l in res["links"]:
        if not l["ok"]:
            continue
        r = l["rod"]["d"] / 2
        g = math.pi * r * r * l["len"] * (7.85e-3 if l["rod"]["kind"] != "carbon" else 1.6e-3) + (0.8 if l["rod"]["kind"] == "carbon" else 0.0)
        A, H = _v(l["geo"]["A0"]), _v(l["geo"]["H0"])
        M = (A + H) / 2
        out.append({"id": l["id"], "what": "Varilla de mando", "g": round(g, 1), "x": round(float(M[0]), 1), "y": round(float(M[1]), 1), "z": round(float(M[2]), 1)})
        out.append({"id": "horn_" + l["id"], "what": "Cuerno", "g": 0.8, "x": round(float(H[0]), 1), "y": round(float(H[1]), 1), "z": round(float(H[2]), 1)})
    for c in res["controls"]:
        u = (c["follows"] or {}).get("wire")
        if u:
            out.append({"id": "u_" + c["id"], "what": "Alambre en U", "g": round(math.pi * u["d"] ** 2 / 4 * u["len"] * 7.85e-3, 1), "x": u["x"], "y": 0.0, "z": u["z"]})
    return out


def _zones(pl, sp, rs, res):
    """Zonas donde cabe cada servo, para arrastrarlo (verde / rojo)."""
    out = {}
    for s in res["servos"]:
        q = rs.pose.get(s["id"])
        l = next((l for l in res["links"] if l["servo"] == s["id"]), None)
        c = pl.ctls.get(l["control"]) if l else None
        if s["mount"] != "fuselage" and c is not None:
            if c.side == "L":
                z = out.get(s["id"][:-1] + "R")
                if z:
                    out[s["id"]] = dict(z, a=_r(_my(z["a"]), 2), b=_r(_my(z["b"]), 2))
                    continue
            n, pts, ok = 13, [], []
            for t in np.linspace(0, 1, n):
                p, m, _ = pocket(pl, c, s["type"], float(t), s.get("xc"), s.get("pose"), s["flip"])
                if p is not None:
                    pts.append((round((m["y"] - c.sa) / (c.sb - c.sa), 4), p.center))
                    ok.append(not body_hits(sp, p, "wing", c))
            if len(pts) > 1:
                a, b = pts[0], pts[-1]
                k = (b[1] - a[1]) / max(b[0] - a[0], 1e-6)
                out[s["id"]] = {"kind": "line", "a": _r(a[1] - k * a[0], 2), "b": _r(a[1] + k * (1 - a[0]), 2), "ok": _runs([p[0] for p in pts], ok)}
        elif q is not None and pl.fg is not None:
            z = {"kind": "box"}
            for i, ax in enumerate("xyz"):
                r = np.arange(-240, 241, 8.0) if ax == "x" else np.arange(-60, 61, 2.0)
                good = [0.0]
                for sg in (1, -1):
                    for v in (r[r > 0] if sg > 0 else -r[r > 0]):
                        o = q.o.copy()
                        o[i] += v
                        if body_hits(sp, Pose(q.T, o, q.u, q.w), "fuselage"):
                            break
                        good.append(float(v))
                z[ax] = [round(float(q.center[i]) + min(good), 1), round(float(q.center[i]) + max(good), 1)]
            out[s["id"]] = z
    return out


def _runs(ts, ok):
    out, a = [], None
    for i, (t, k) in enumerate(zip(ts, ok)):
        if k and a is None:
            a = t
        if a is not None and (not k or i == len(ts) - 1):
            out.append([a, t if k else ts[i - 1]])
            a = None
    return out


def merge(a, b):
    """Mezcla profunda (como hace la página con `fix.set`)."""
    out = dict(a)
    for k, v in b.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def apply_fix(radio, fix):
    """Aplica un arreglo de `warnings[].fix` a un bloque radio."""
    r = copy.deepcopy(radio)
    for f in fix["set"]:
        if f["kind"] == "radio":
            r = merge(r, f["set"])
            continue
        lst = r["servos" if f["kind"] == "servo" else "links"]
        for i, e in enumerate(lst):
            if e["id"] == f["id"]:
                lst[i] = merge(e, f["set"])
    return r


# ----------------------------------------------------------------------------------------------------------- respuestas de la API
def foam_of(raw, d):
    """Los datos de foamboard con los que se hacen de verdad los planos: con dos cuerpos, foam_twin.params manda en el ala y en el fuselaje."""
    from mech3d import foamboard as fb
    foam = fb.foam_params(raw)
    if ac._twin().y(d):
        from mech3d import foam_twin
        foam = foam_twin.params(d, foam, raw)
    return foam


def _design(body, kind):
    d = ac.normalize_design(body)
    if kind == "foamboard":
        from mech3d import aircraft_fw
        d = aircraft_fw.en_espuma(d, body)
        d["_foam"] = foam_of(body, d)
        from mech3d import foam_tail
        d = foam_tail.seat(d, d["_foam"])                       # (clásicos con técnica nueva: la cola donde va de verdad en espuma)
    return d


def signature(d, kind):
    """Firma del avión (normalizado y sin `radio`) y del modo de construirlo para los que se colocaron los servos.
    («postura», 25 dic 2026: los puestos solos se vuelven a colocar, acostados donde caben.)"""
    if kind == "foamboard" and (d.get("_foam") or {}).get("wing_tech"):
        kind = "foamboard, bisagra arriba"                       # (23 dic 2026: los mandos en cuña giran sobre la cara de arriba; lo colocado antes se vuelve a colocar)
    return ac._ck("radio", "postura", kind, {k: v for k, v in d.items() if k not in ("radio", "name", "paint")})


_resolved = OrderedDict()


def _sin_huecos(body):
    """El diseño sin `radio` y sin los huecos que `attach` encendió por él (los marca con `bay`); None si no trae ninguno."""
    o, n = copy.deepcopy({k: v for k, v in body.items() if k != "radio"}), 0
    for k in SURFACES:
        w = o.get(k) if isinstance(o.get(k), dict) else {}
        L = w.get("controls") if isinstance(w.get("controls"), list) else []
        for c in [w.get(q) for q in ("ailerons", "elevons", "elevator", "rudder")] + L:
            if isinstance(c, dict) and isinstance(c.get("servo"), dict) and c["servo"].get("bay"):
                del c["servo"]
                n += 1
    return o if n else None


def _near(d, raw, kind):
    """X de los servos del fuselaje: donde la persona los movió o donde los dibuja la página (aircraft_servos: la tabla de su tipo); None si no lleva."""
    from mech3d import aircraft_servos as sv
    try:
        tubos = bool((d["fuselage"].get("booms") or {}).get("on"))
        F = sv.filas(d, raw, kind == "foamboard", tubos)
        x, q = sv._medio(d, F), sv.movido(raw, kind)
        return {"x": None if x is None else round(float(x if q is None else q), 1), "f": sorted({sv._sup(r) for r in F if r[0] == "f"})}
    except (KeyError, TypeError, ValueError):
        return None


def resolve(body, kind="print3d"):
    """Los servos puestos solos y sin tocar a mano (`radio.auto`) siguen al avión: si cambió, o si ahora se construye de la otra manera
    (impreso ↔ foamboard), se colocan de nuevo para esta respuesta. El diseño guardado no se toca (así deshacer sigue valiendo).
    Un diseño que no dice nada de servos (`radio` no está) lleva los que el avión enseña puestos, con `radio.solo`; `radio: {on: false}` = sin huecos.
    Con cualquier cambio a mano la página quita `radio.auto` y los servos se quedan donde los puso el usuario."""
    old = body.get("radio") if isinstance(body, dict) else None
    solo = isinstance(body, dict) and old is None                 # ni puestos ni quitados: los que el avión enseña, con sus huecos
    if solo:
        old = {"auto": "-"}
    if not isinstance(old, dict) or not isinstance(old.get("auto"), str) or not old["auto"]:
        return body
    old = normalize(old)
    if old is None:
        return body
    d = _design({k: v for k, v in body.items() if k != "radio"}, kind)
    sg, near = signature(d, kind), _near(d, body, kind) if solo else None
    if sg == old["auto"]:
        return body
    lim = _sin_huecos(body)                                       # el diseno.json del ZIP trae ya encendidos los huecos que puso attach: sin ellos, ¿es el mismo avión?
    if lim is not None and signature(_design(lim, kind), kind) == old["auto"]:
        return body
    key = ac._ck(sg, near, {k: old[k] for k in ("mode", "mix", "expo", "travel", "diff")} if not solo else None)
    with LOCK:                                                    # (los planos de espuma guardan medidas intermedias: de uno en uno)
        radio = _resolved.get(key)
        if radio is None:
            try:
                pl = plane_of(d, kind)
                radio, _ = auto_radio(d, kind, pl, None if solo else old, keep_travel=not solo, near=near)
                radio = dict(check(dict(d, radio=radio), kind, pl=pl)["radio"], auto=sg, **({"solo": True} if solo else {}))
            except Exception:
                if not solo:
                    raise
                return body                                       # sin servos puestos no hay por qué quedarse sin avión
            _resolved[key] = radio
            while len(_resolved) > 32:
                _resolved.popitem(last=False)
        else:
            _resolved.move_to_end(key)
    return dict(body, radio=copy.deepcopy(radio))


def auto_response(body, kind="print3d"):
    old = body.get("radio") if isinstance(body, dict) else None
    base = {k: v for k, v in body.items() if k != "radio"}        # sin los huecos que puso un `radio` anterior
    d = _design(base, kind)
    with LOCK:                                                    # (los planos de espuma guardan medidas intermedias: de uno en uno)
        pl = plane_of(d, kind)
        radio, notes = auto_radio(d, kind, pl, old)
        radio["auto"] = signature(d, kind)
        res = check(dict(d, radio=radio), kind, pl=pl)
    return {"radio": res["radio"], "check": res, "notes": notes}


def check_response(body, kind="print3d", zones=False):
    d = _design(resolve(body, kind), kind)
    if not d.get("radio"):
        raise ValueError("el diseño no lleva servos todavía: pulsa «Poner servos automáticamente»")
    with LOCK:
        return check(d, kind, zones)


def mass_items(d):
    """[(g, X)] de servos, varillas y cuernos del bloque radio, en su sitio de verdad (equilibrio del ala volante)."""
    try:
        res = check(d, "foamboard" if d.get("_foam") else "print3d")
        return [(m["g"], m["x"]) for m in res["masses"]] if res else []
    except Exception:
        return []


def foam_at(d, foam):
    """Gancho de foamboard.design_and_foam: `servo.at` pasa a la fracción del mando tal como se corta en espuma (mismo sitio en mm)."""
    if ac._twin().y(d) and "twin" not in foam:
        from mech3d import foam_twin
        foam = foam_twin.params(d, foam, {"foam": {"wing_method": foam.get("wing_tech") or "auto", "wing_methods": foam.get("wing_methods"), "wing_opts": foam.get("wing_opts")}})
    try:
        pl = plane_of(dict(d, _foam=foam), "foamboard")
    except Exception:
        return d
    by = {l["id"]: l["control"] for l in d["radio"]["links"]}
    for s in d["radio"]["servos"]:
        c = pl.ctls.get(by.get((s["links"] or [""])[0], ""))
        if c is None or s["mount"] == "fuselage" or c.side == "L" or not c.kind.startswith("wing"):
            continue
        q, m, _ = pocket(pl, c, s["type"], 0.5 if s["at"] is None else s["at"], s.get("xc"), s.get("pose"), s["flip"])
        wc = pl.foam.W[c.kind]
        e = min(wc.ctrls, key=lambda e: abs(e["sa"] - c.sa) + abs(e["sb"] - c.sb), default=None)
        w = d[c.kind]
        dst = next((x for x in w["controls"] if x["id"] == c.cid), None) if isinstance(w.get("controls"), list) else w.get(c.cid)
        if not isinstance(dst, dict) or e is None:
            continue
        if m is None:
            dst["servo"] = {"on": False, "size": "9g", "at": 0.5}
        else:
            dst["servo"]["at"] = round(min(max((m["y"] - e["sa"]) / max(e["sb"] - e["sa"], 1e-6), 0.0), 1.0), 7)
        wc.SERVO_MM.setdefault(s["type"], (servo_type(s["type"])["L"], servo_type(s["type"])["W"]))
    return d
