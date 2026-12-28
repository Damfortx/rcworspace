"""BALSA: armado paso a paso, con el contrato del taller de doblado (docs/avion/specs/balsa_spec.md §7, foam_fold_spec.md §2). Encargo E5.

No dibuja piezas nuevas: coge el Model de balsa.build() y lo cuenta con las mismas palabras que `foam_fold`, para que foldlab.js lo enseñe.
- Pieza plana = una cara. Pieza curvada (laterales) = hasta 10 franjas unidas por pliegues «curve». Lo que es una lámina curva, un listón, una varilla,
  el motor o la batería va en `extras`: la malla ya en su sitio, con su paso.
- `parts[].strips` = los PIES de costillas y alma: se cortan en el paso `parts[].trim`.
- Todo se dibuja en su sitio del avión montado: «boca abajo sobre las cunas» se cuenta en el texto y se mira desde abajo.
- `steps[].moves` = el ala entera que llega al cuerpo; `steps[].slides` = la semiala izquierda que se acerca a la derecha al unirlas.
Sólo biblioteca estándar y numpy.
"""
import json
import math
import re
import threading
from collections import OrderedDict

import numpy as np

from mech3d import balsa, balsa_geo as geo, balsa_kit, foam_fold as ff, foam_v3 as v3
from mech3d.balsa_kit import bare

TOUCH = 1.45                                                    # distancia máxima (mm) entre las dos partes de una unión
BENDS = 10                                                      # franjas de una pieza curvada, como mucho
KIND = {"blanca": "blanca", "epoxi": "epoxi", "ciano": "ciano", "bisagra": "bisagra", "seco": "encaje"}
_cache, _lock = OrderedDict(), threading.Lock()

X, Y, Z = np.eye(3)
WING = ("web", "ribs", "root", "rear", "top", "flip", "bot", "centre", "tips", "ail", "ail2")
HALF = ("web", "ribs", "root", "rear", "top", "flip", "bot")    # lo que se repite en espejo con la semiala izquierda


# ------------------------------------------------------------------------------------------------------------ en qué momento va cada pieza
# (lo primero que coincide manda; el nombre de la pieza es el `id` que le pone cada módulo)
RULES = [
    (r"^ail_top", "ail2"), (r"^ail", "ail"),                     # (lo primero: si no, `ail_rib_1` se iría con las costillas del ala)
    (r"cradle", "flip"), (r"gauge_le", "tips"),
    (r"rib_0$", "root"), (r"web_pack", "root"), (r"web", "web"), (r"rear_spar", "rear"), (r"tip|gusset", "tips"), (r"rib", "ribs"),
    (r"skin_(d0|c)_", "centre"), (r"skin_.*top", "top"), (r"skin_.*bot", "bot"), (r"servo_frame", "flip"), (r"clamp", "centre"),
    (r"side|doubler", "side"), (r"(F1|firewall).*(tri|corner|block)|tri_f1|nose_tri", "plates"), (r"wing_plate|gear", "formers"), (r"former|tray|bulk", "formers"),
    (r"deck_bot", "floor"), (r"deck|hatch", "roof"),
    (r"elev|rud", "ctrl"), (r"htail|stab", "stab"), (r"vtail|fin", "fin"),
]
STICKS = [(r"cap_top", "rear"), (r"cap_bot", "flip"), (r"^le", "rear"), (r"rod", "join"), (r"longeron", "plates"), (r"elev|join", "ctrl"), (r"dowel|pin", "plates")]
BY_GROUP = {"rib": "ribs", "web": "web", "skin": "top", "side": "side", "former": "formers", "tray": "formers", "deck": "roof", "hatch": "roof", "htail": "stab",
            "vtail": "fin", "ctrl": "ctrl", "gauge": "tips", "spar": "rear", "le": "rear", "longeron": "plates", "rod": "join"}


def stage_of(p):
    """Clave del paso donde se pone una pieza: la que lleve apuntada (`stage`) o la que diga su nombre. Las de otra ala llevan delante su prefijo: «w2_:ribs»."""
    if p.stage:
        return p.stage
    for rx, k in STICKS if isinstance(p, geo.Stick) else RULES:
        if re.search(rx, bare(p)):
            return _of(p.pre, k)
    return _of(p.pre, BY_GROUP.get(p.group, "plates"))


def core(k):
    """El paso sin el prefijo de su ala: «w2_:ribs» → «ribs»."""
    return k.rsplit(":", 1)[-1]


def lead(k):
    """El prefijo del ala de un paso, o vacío."""
    return k.rsplit(":", 1)[0] if ":" in k else ""


def _of(pre, k):
    return f"{pre}:{k}" if pre and (k in WING or k in ("left", "join", "ail_l", "mount")) else k


# ------------------------------------------------------------------------------------------------------------ copias
class Turned:
    """Superficie curvada vista con otros ejes: pos(u, v, w) = m.pos(v, k·u…). `swap` = la pieza se dibujó al través (balsa_body.Across: v es la curva)."""

    def __init__(self, m, swap):
        self.m, self.swap, self.s, self.axis = m, swap, m.s, m.axis

    def pos(self, u, v, w):
        return self.m.pos(v, u, w) if self.swap else self.m.pos(u, -np.asarray(v, float), w)

    def inv(self, P):
        q = self.m.exact(P)
        return q[:, [1, 0, 2]] if self.swap else q * (1, -1, 1)


QUARTER = np.array([[0, 1.0, 0, 0], [-1.0, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])      # dibujo al través (x, y) → (y, −x): la curva, a lo largo de u


def solids(p):
    """Los sólidos de tabla de una pieza, con sus pies, siempre con el contorno tal como está dibujado (x = veta)."""
    if hasattr(p, "curve"):
        m, w0, w1, both = p.curve
        return [v3.Sol([p.out, *p.holes], Turned(m, True), w0, w1, both)]
    return [q for q in p.solids(feet=True) if isinstance(q, v3.Sol)]


class Copy:
    """Una copia de una pieza en su sitio. `s` = su sólido (foam_v3.Sol); side = R, L o "" (centro). La izquierda es el espejo de la derecha."""

    def __init__(self, fp, s, side, k):
        self.fp, self.p, self.s, self.side, self.k = fp, fp.p, s, side, k
        self.id = self.p.id + (f"_{side}" if side else "") + (f".{k}" if k > 1 else "")
        self.sg = np.array([1.0, -1.0, 1.0]) if side == "L" else np.ones(3)
        self.M = (geo.MIRROR if side == "L" else np.eye(4)) @ fp.M[k - 1]
        self.stage = self.step = None
        self.dir = Z

    def pos(self, Q):
        """(u, v, w) del dibujo → avión. w de s.w0 a s.w1."""
        Q = np.asarray(Q, float)
        return self.s.m.pos(Q[:, 0], Q[:, 1], Q[:, 2]) * self.sg

    def loc(self, P):
        return self.s.m.inv(np.asarray(P, float) * self.sg)

    def local(self, P):
        """Puntos del avión → (cara, puntos en el plano de la pieza), en la cara donde caen."""
        q = self.loc(P)
        f = self.fp.face_at(float(q[:, 0].mean()), float(q[:, 1].mean()))
        W = self.M @ self.fp.T[f["id"]]
        return f["id"], (np.asarray(P, float) - W[:3, 3]) @ W[:3, :3]


class FoldPart:
    """La pieza en el formato del taller: caras, pliegues, tiras (los pies) y la matriz de cada sólido derecho."""

    def __init__(self, p, sols):
        self.p, self.sols = p, sols
        s = sols[0]
        self.t = s.w1 - s.w0
        self.err, self.hinges, self.strips, self.trim = 0.0, [], [], None
        C = [np.asarray(c, float) for c in s.C]
        if isinstance(s.m, Turned):                              # se dobla como las demás en un dibujo girado un cuarto de vuelta, y luego se gira todo
            q = v3.Sol([c @ QUARTER[:2, :2].T for c in C], Turned(s.m.m, False), s.w0, s.w1, s.both)
            self._bent([np.asarray(c, float) for c in q.C], q)
            for f in self.facets:
                f["C"] = [np.asarray(c, float) @ QUARTER[:2, :2] for c in f["C"]]
            for h in self.hinges:
                h["p"], h["q"] = ((np.asarray(h[k][:2], float) @ QUARTER[:2, :2]).tolist() for k in "pq")
            self.T = {k: QUARTER.T @ T @ QUARTER for k, T in self.T.items()}
            self.M = [M @ QUARTER for M in self.M]
        elif isinstance(s.m, v3.Bent):
            self._bent(C, s)
        else:
            self.facets = [{"id": "f0", "C": C}]
            self.T, self.root = {"f0": np.eye(4)}, "f0"
            self.M = [self._flat(q) for q in sols]
            if p.group in ("rib", "web"):
                self._feet()

    @staticmethod
    def _hand(s, u, v):
        """(+1 si u × v apunta hacia donde crece w; la cara w = 0 de la página, en el dibujo)."""
        a, b, c, d = s.m.pos([u, u + 0.5, u, u], [v, v, v + 0.5, v], [s.w0, s.w0, s.w0, s.w1])
        return 1 if np.cross(b - a, c - a) @ (d - a) > 0 else -1

    def _flat(self, s):
        g = self._hand(s, 0.0, 0.0)
        O = s.m.pos(0.0, 0.0, s.w0 if g > 0 else s.w1)
        return geo.frame(O, s.m.pos(1.0, 0.0, s.w0) - s.m.pos(0.0, 0.0, s.w0), s.m.pos(0.0, 1.0, s.w0) - s.m.pos(0.0, 0.0, s.w0))

    def _bent(self, C, s):
        """Franjas rectas que siguen la curva, sin partir ranuras. Se dobla por la cara w = 0 de la página."""
        lo, hi = C[0].min(0), C[0].max(0)
        g = self._hand(s, float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2)
        w = s.w0 if g > 0 else s.w1
        U = np.linspace(lo[0], hi[0], 400)
        P = s.m.pos(U, 0.0, w)
        free = np.ones(len(U), bool)
        for c in C[1:]:
            free &= (U < c[:, 0].min() - 1.5) | (U > c[:, 0].max() + 1.5)
        for f in () if isinstance(s.m, Turned) else self.p.feats:      # ranuras abiertas y escalones
            if f.kind in ("slot", "notch"):
                free &= (U < f.pts[:, 0].min() - 1.5) | (U > f.pts[:, 0].max() + 1.5)
        free[[0, -1]] = True

        def dev(i, j):
            d = P[j] - P[i]
            return float(np.linalg.norm(np.cross(P[i:j + 1] - P[i], d / np.linalg.norm(d)), axis=1).max())
        ok = np.where(free)[0]
        tol = 0.15
        while True:
            cut, a = [0], 0
            while a < len(U) - 1:
                b = next((int(j) for j in ok[::-1] if j > a and (j == len(U) - 1 or j - a > 4) and dev(a, int(j)) <= tol), None)
                a = b if b is not None else int(next(j for j in ok if j > a + 4) if (ok > a + 4).any() else len(U) - 1)
                cut.append(a)
            if len(cut) - 1 <= BENDS:
                break
            tol *= 1.08
        A = [math.degrees(math.atan2(P[j][1 if s.m.axis == "side" else 2] - P[i][1 if s.m.axis == "side" else 2], P[j][0] - P[i][0])) for i, j in zip(cut[:-1], cut[1:])]
        n = np.cross(s.m.pos(U[1], 0.0, w) - P[0], s.m.pos(U[0], 1.0, w) - P[0])      # normal de la página
        k = (1 if n[1] > 0 else -1) if s.m.axis == "side" else (1 if n[2] > 0 else -1)
        lines = [ff._line((U[i], lo[1]), (U[i], hi[1]), k * (A[n_ + 1] - A[n_]), "curve", 1, "No se corta: cúrvala con las manos, poco a poco.") for n_, i in enumerate(cut[1:-1])]
        # la línea va hacia +v: el lado de +u queda a su derecha; split_line quiere que el siguiente quede a la izquierda
        for ln in lines:
            ln["a"], ln["b"] = ln["b"], ln["a"]
        root = int(np.argmax(np.diff(cut)))
        ch = ff.Chain(C, lines, root)
        # colocación: la franja raíz sobre su cuerda
        i, j = cut[root], cut[root + 1]
        eu = (P[j] - P[i]) / np.linalg.norm(P[j] - P[i])
        ev = s.m.pos(U[i], 1.0, w) - P[i]
        um = (U[i] + U[j]) / 2
        M = geo.frame((P[i] + P[j]) / 2 - um * eu, eu, ev)
        corr = [(q, np.c_[np.repeat(U[[cut[q], cut[q + 1]]], 2), np.tile([lo[1], hi[1]], 2), np.zeros(4)], None) for q in range(len(cut) - 1)]
        corr = [(q, a, s.m.pos(a[:, 0], a[:, 1], np.full(4, w))) for q, a, _ in corr]
        M, _ = ch.fit(corr, M=M, stiff=0.05)
        pc = ff.Piece(self.p, self.t)
        pc.from_chain(ch)
        self.facets, self.root = pc.facets, pc.root
        self.hinges = pc.hinges
        self.T = ff.facet_mats({"id": self.p.id, "root": pc.root, "hinges": pc.hinges})
        self.M = [M] * len(self.sols)
        for f in self.facets:                                    # lo que se aparta el dibujo a franjas de la pieza curva
            q = np.asarray(f["C"][0], float)
            W = M @ self.T[f["id"]]
            for h, wr in ((0.0, w), (self.t, s.w0 + s.w1 - w)):
                e = np.c_[q, np.full(len(q), h)] @ W[:3, :3].T + W[:3, 3] - s.m.pos(q[:, 0], q[:, 1], np.full(len(q), wr))
                self.err = max(self.err, float(np.linalg.norm(e, axis=1).max()))

    def _feet(self):
        """Pies que apoyan en la mesa: fuera del contorno, como tira que se quita. Son los tramos del borde que llegan a la cota más baja."""
        P = self.facets[0]["C"][0]
        n, m = len(P), P[:, 1].min()
        low = P[:, 1] < m + 0.06
        if low.all() or low.sum() < 2:
            return
        keep, feet = np.ones(n, bool), []
        for i in range(n):
            if low[i] and not low[i - 1]:
                j = i
                while low[(j + 1) % n]:
                    j += 1
                a, b = P[i - 1], P[(j + 1) % n]
                R = np.vstack([a, *(P[k % n] for k in range(i, j + 1)), b])
                wide = np.ptp(R[1:-1, 0])
                if not 6 <= wide <= 20 or min(a[1], b[1]) - m < 0.5 or abs(a[0] - R[1, 0]) > 0.5 or abs(b[0] - R[-2, 0]) > 0.5:
                    return                                       # (no son pies: la pieza es así)
                feet.append(R)
                for k in range(i, j + 1):
                    keep[k % n] = False
        if len(feet) < 2:
            return
        self.facets[0]["C"] = [P[keep] if self.p.final is None else np.asarray(self.p.final, float), *self.facets[0]["C"][1:]]
        self.strips = feet

    def face_at(self, u, v):
        if len(self.facets) == 1:
            return self.facets[0]
        return min(self.facets, key=lambda f: (max(f["C"][0][:, 0].min() - u, u - f["C"][0][:, 0].max(), 0.0), max(f["C"][0][:, 1].min() - v, v - f["C"][0][:, 1].max(), 0.0)))


# ------------------------------------------------------------------------------------------------------------ uniones
def _cut_mid(c, f, other):
    """Tramo donde la ranura o lengüeta `f` de la copia c cruza el plano medio de la otra pieza: puntos del avión."""
    w = (c.s.w0 + c.s.w1) / 2
    P = c.pos(np.c_[f.pts, np.full(len(f.pts), w)])
    q = other.loc(P)[:, 2] - (other.s.w0 + other.s.w1) / 2
    out = []
    for i in range(len(P)):
        a, b = q[i - 1], q[i]
        if a * b <= 0 and abs(a - b) > 1e-9:
            out.append(P[i - 1] + (P[i] - P[i - 1]) * a / (a - b))
    return out


def _far(P):
    P = np.asarray(P)
    D = np.linalg.norm(P[:, None] - P[None], axis=2)
    i, j = np.unravel_index(int(np.argmax(D)), D.shape)
    return np.array([P[i], P[j]])


def _onto(P, c, f=None):
    """Los puntos P llevados a la superficie de la copia c: a su cara más cercana o, si están a la altura de su canto, a su borde."""
    q = c.loc(P)
    lo, hi = c.s.w0, c.s.w1
    mid = float(np.median(q[:, 2]))
    if lo + 0.3 < mid < hi - 0.3 and f is not None and f.kind == "edge":
        a, b = f.pts[:-1], f.pts[1:]
        r = []
        for p in q[:, :2]:
            d = b - a
            k = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
            z = a + d * k[:, None]
            r.append(z[int(np.argmin(np.hypot(*(z - p).T)))])
        q[:, :2] = r
        q[:, 2] = np.clip(q[:, 2], lo, hi)
    elif not lo + 0.3 < mid < hi - 0.3:
        q[:, 2] = lo if abs(mid - lo) < abs(mid - hi) else hi
    return c.pos(q)


def _meet(j, a, fa, b, fb_):
    """Dónde se tocan dos copias: (puntos en a, puntos en b, zona, separación en mm) en el avión, o None."""
    k = j["kind"]
    if k in ("cross", "tab", "notch"):
        L = _cut_mid(a, fa, b) + (_cut_mid(b, fb_, a) if k == "cross" else [])
        if len(L) < 2:
            L = _cut_mid(b, fb_, a)
        if len(L) >= 2:
            P = _far(L)
            q = b.loc(P)
            slack = 3.5 if k == "cross" else 1.0                  # (la boca de la ranura asoma hasta el borde de la pieza)
            return P, P, False, float(max(0.0, *(np.maximum(b.s.w0 - q[:, 2], q[:, 2] - b.s.w1)), *(_out(q[:, :2], b) - slack)))
        return None
    # caras y cantos: la zona o la línea de `a` (o de `b`, si es la que la tiene más concreta), llevada a la otra
    best = None
    A = lambda f: abs(geo.area(f.pts)) if f.kind != "edge" else -1.0
    for (p, fp, q, fq, turn) in ((a, fa, b, fb_, False), (b, fb_, a, fa, True)):
        area = fp.kind != "edge" and len(fp.pts) >= 3 and A(fp) > 1
        for w in ((p.s.w0, p.s.w1) if area else ((p.s.w0 + p.s.w1) / 2,)):
            P = p.pos(np.c_[fp.pts, np.full(len(fp.pts), w)])
            Q = _onto(P, q, fq)
            if not area and fq.kind == "edge":                   # dos cantos: sólo el tramo que comparten
                P = _onto(Q, p, fp)
            if not area and len(P) == 2:                         # (sin salirse de ninguna de las dos)
                t = np.linspace(0, 1, 61)[:, None]
                U, V = P[0] + (P[1] - P[0]) * t, Q[0] + (Q[1] - Q[0]) * t
                k_ = np.where((_out(q.loc(V)[:, :2], q) < 0.8) & (_out(p.loc(U)[:, :2], p) < 0.8))[0]
                if len(k_) > 2:
                    P, Q = U[[k_[0], k_[-1]]], V[[k_[0], k_[-1]]]
            gap = float(np.linalg.norm(P - Q, axis=1).max()) + 0.5 * float(np.max(_out(q.loc(Q)[:, :2], q)))
            key = (gap > TOUCH, gap if gap > TOUCH else 0.0, A(fp) if A(fp) > 0 else 1e9)
            if best is None or key < best[0]:
                best = (key, (Q, P, area, gap) if turn else (P, Q, area, gap))
    return best[1]


def _out(Q, c):
    """Cuánto se salen los puntos Q (u, v) del contorno de la pieza."""
    P = c.s.C[0]
    return np.where(geo.inside(Q, P), 0.0, ff._bdist(Q, P))


def _touch(c, e, tol=1.3):
    """Línea por la que el canto de la copia plana `e` toca una cara de `c`, o None."""
    P = e.s.C[0]
    A, B = P, np.roll(P, -1, 0)
    n = np.maximum(1, np.ceil(np.hypot(*(B - A).T) / 2)).astype(int)
    Q = np.vstack([a + (b - a) * (np.arange(k) / k)[:, None] for a, b, k in zip(A, B, n)])
    W = e.pos(np.c_[Q, np.full(len(Q), (e.s.w0 + e.s.w1) / 2)])
    q = c.loc(W)
    k = (np.minimum(np.abs(q[:, 2] - c.s.w0), np.abs(q[:, 2] - c.s.w1)) < tol) & (_out(q[:, :2], c) < 0.5)
    return _far(W[k]) if k.sum() > 4 and np.linalg.norm(np.diff(_far(W[k]), axis=0)) > 8 else None


def _stick_at(j, a, fa):
    """Unión de una pieza con un listón, una varilla o una lámina (que no son copias): se marca en la pieza."""
    c, (w0, w1) = fa.pts.mean(0), (a.s.w0, a.s.w1)
    if fa.kind == "edge":
        return a.pos(np.c_[fa.pts, np.full(len(fa.pts), (w0 + w1) / 2)])
    if fa.kind == "face":
        lo, hi = fa.pts.min(0), fa.pts.max(0)
        k = int(np.argmax(hi - lo))
        e = np.array([lo, hi])
        e[:, 1 - k] = c[1 - k]
        return a.pos(np.c_[e, np.full(2, w1)])
    return a.pos(np.c_[np.tile(c, (2, 1)), [w0, w1]])


# ------------------------------------------------------------------------------------------------------------ nombres para las uniones
NOUN = [                                                        # (patrón, una, varias)
    (r"^cable_", "la funda del mando", "las fundas de los mandos"),
    (r"rib_0$", "la costilla del centro", "las costillas del centro"), (r"^ail_top", "la chapa de arriba del alerón", "la chapa de arriba del alerón"), (r"^ail_bot", "la chapa de abajo del alerón", "la chapa de abajo del alerón"),
    (r"^ail_spar", "el listón del alerón", "el listón del alerón"), (r"^ail", "la costillita del alerón", "las costillitas del alerón"), (r"web_pack", "el refuerzo del alma", "los refuerzos del alma"), (r"web_splice", "el tapajuntas del alma", "los tapajuntas del alma"),
    (r"^web", "el alma", "el alma"), (r"rear_spar", "el larguero de atrás", "el larguero de atrás"), (r"tip_rib", "la tapa de la punta", "la tapa de la punta"), (r"rib", "la costilla", "las costillas"), (r"cap_top", "la tapa de arriba", "la tapa de arriba"),
    (r"cap_bot", "la tapa de abajo", "la tapa de abajo"), (r"^le", "el listón del borde de ataque", "el listón del borde de ataque"), (r"rod", "la varilla de carbono", "las varillas de carbono"),
    (r"skin_.*top", "la chapa de arriba", "las chapas de arriba"), (r"skin_.*bot", "la chapa de abajo", "las chapas de abajo"), (r"servo_frame", "el marco del servo", "el marco del servo"),
    (r"clamp", "la placa de los tornillos", "la placa de los tornillos"), (r"wing_plate", "la placa de las tuercas", "la placa de las tuercas"), (r"gear", "la placa del tren", "las placas del tren"),
    (r"gusset", "el cartabón de la punta", "los cartabones de la punta"), (r"tip", "la punta del ala", "la punta del ala"),
    (r"side_splice", "el tapajuntas del lateral", "los tapajuntas del lateral"), (r"doubler", "el refuerzo del lateral", "el refuerzo del lateral"), (r"side", "el lateral", "los laterales"),
    (r"tri|corner|block", "el triángulo de refuerzo", "los triángulos de refuerzo"), (r"former_1b", "la segunda capa del cortafuegos", "la segunda capa del cortafuegos"), (r"former_1$|firewall", "el cortafuegos", "el cortafuegos"), (r"former|bulk", "la cuaderna", "las cuadernas"), (r"battery", "la bandeja de la batería", "la bandeja de la batería"),
    (r"servo_tray", "la bandeja de los servos", "la bandeja de los servos"), (r"longeron", "el listón de la esquina", "los listones de las esquinas"), (r"deck_splice", "el tapajuntas", "los tapajuntas"), (r"deck_bot", "el piso", "el piso"),
    (r"deck", "el techo", "el techo"), (r"hatch_tab", "la lengüeta de la tapa", "la lengüeta de la tapa"), (r"hatch_rest", "el apoyo de la tapa", "el apoyo de la tapa"), (r"hatch", "la tapa del cuerpo", "la tapa del cuerpo"), (r"elev.*(join|stick)|join", "el listón del elevador", "el listón del elevador"), (r"elev", "el elevador", "el elevador"),
    (r"rud", "el timón", "el timón"), (r"htail|stab", "el estabilizador", "el estabilizador"), (r"vtail|fin", "la deriva", "la deriva"),
]


SAME = {r"gear": "las capas de la placa del tren, una sobre otra", r"rib": "las dos costillas del quiebro, una contra otra"}


def _noun(p, many, ribs=False):
    """(familia, nombre con artículo). ribs = la costilla del centro cuenta como una más."""
    if p.name.startswith("Cuaderna de delante"):                 # (la primera, en un cuerpo sin motor en el morro)
        return ("former_1", "la cuaderna de delante")
    for rx, a, b in [q for q in NOUN if q[0] != r"rib_0$"] if ribs else NOUN:
        if re.search(rx, bare(p)):
            return (rx, b if many else a)
    n = p.name
    return (p.id, n[:1].lower() + n[1:])


LA = "segunda cuaderna cruceta cubierta cuña tabla placa tapa trampilla escuadra quilla pata varilla funda chapa viga lengüeta punta turbina deriva alita lámina capa cara".split()


def _el(n):
    """El nombre de una pieza de familia, con su artículo y sin el apellido del ala: «cruceta 1 de la cola» → «la cruceta 1 de la cola»."""
    n = n.split(" · ")[0]
    if re.match(r"(el|la|los|las) ", n):
        return n
    return ("la " if n.split()[0].strip(",") in LA else "el ") + n


# ------------------------------------------------------------------------------------------------------------ por dónde entra cada pieza
def _dir(stage, c, info, mother=None):
    """Lado DESDE el que llega la copia, para el lado derecho o el centro (el izquierdo, en espejo)."""
    i, own = bare(mother or c.p), stage
    if own in info["pasos"]:                                    # un paso de una familia: la pieza llega por donde él diga
        v = info["pasos"][own].get("dir", (0, 0, 1))
        return np.array(v(c) if callable(v) else v, float)
    info, stage = info["de"].get(lead(stage), info), core(stage)
    if stage == "ribs":
        return Z
    if stage == "root":
        if "web_pack" in i:                                      # por la cara del alma a la que va pegado
            m = c.pos(np.c_[c.s.C[0], np.full(len(c.s.C[0]), (c.s.w0 + c.s.w1) / 2)]).mean(0)
            return X if m[0] > info["x_spar"](abs(m[1])) else -X
        return -Y
    if stage == "rear":
        return Z if i.startswith("rib") else X
    if stage == "flip":
        return Z if "cradle" in i else -Z
    if stage in ("bot", "floor"):
        return -Z
    if stage == "centre":
        return -Z
    if stage == "tips":
        return Y
    if stage in ("ail", "ail2"):                                 # se hace sobre la mesa, de abajo arriba
        return Z
    if stage == "side":                                         # (lo que refuerza un lateral va por dentro; el segundo llega ya con lo suyo pegado)
        return -Y if i != "side" and c.side == "R" else Y
    if stage == "formers":
        return -Y
    if stage == "stab":
        return X if info.get("stab_back") else Z
    if stage == "ctrl":
        return X
    return Z


AWAY = {"web": (0, 0, 0), "ribs": (0, 0, 0), "root": (0, 0, 0), "rear": (70, 0, 0), "top": (0, 0, 90), "flip": (0, 0, -60), "bot": (0, 0, -90), "centre": (0, 0, -120), "tips": (0, 70, 0),
        "ail": (110, 0, 0), "ail2": (110, 0, 0), "side": (0, 90, 0), "formers": (0, 0, 0), "plates": (0, 0, 0), "floor": (0, 0, -90), "roof": (0, 0, 90), "stab": (90, 0, 30), "fin": (90, 0, 110), "ctrl": (170, 0, 30)}


def _explode(c, stage, info):
    own = info["pasos"].get(stage)
    if own:
        return np.array(own.get("far", (0, 0, 60)), float) * (1, 0 if c.side == "" else -1 if c.side == "L" else 1, 1)
    info, stage = info["de"].get(lead(stage), info), core(stage)
    e = np.array(AWAY.get(stage, (0, 0, 0)), float)
    if "web_pack" in c.p.id:
        e = np.array(c.dir, float) * 30 * (1, 0, 1)
    if stage in WING:
        e = e + np.array([0, 0, info["up"] * 190.0])
    if c.p.id.startswith("rud"):
        e[2] = 110
    if "splice" in c.p.id and stage == "side":
        e[1] = 50
    if c.side == "":
        e[1] = 0
    return e * (1, -1 if c.side == "L" else 1, 1)


# ------------------------------------------------------------------------------------------------------------ textos
def _nums(L):
    """[2, 3, 4, 7] → «2 a 4 y 7»."""
    L, R = sorted(set(q for q in L if q)), []
    for n in L:
        if R and n == R[-1][1] + 1:
            R[-1][1] = n
        else:
            R.append([n, n])
    T = [t for a, b in R for t in ([str(a)] if a == b else [str(a), str(b)] if b == a + 1 else [f"{a} a {b}"])]
    return T[0] if len(T) == 1 else ", ".join(T[:-1]) + " y " + T[-1] if T else ""


STEPS = [                                                       # (clave, título, pausa)
    ("web", "Prepara las piezas y el alma del larguero", "Cola blanca: 1 hora."),
    ("ribs", "Semiala derecha: costillas", "Cola blanca: 1 hora."),
    ("root", "Semiala derecha: refuerzos y costilla del centro", "Epoxi: 30 minutos."),
    ("rear", "Semiala derecha: listones", "Cola blanca: 1 hora."),
    ("top", "Semiala derecha: chapas de arriba", "Toda la noche."),
    ("flip", "Semiala derecha: dale la vuelta sobre las cunas", ""),
    ("bot", "Semiala derecha: chapas de abajo", "Toda la noche."),
    ("left", "Semiala izquierda: igual, en espejo", "Igual que antes."),
    ("join", "Une las dos semialas", "Epoxi: un día entero."),
    ("centre", "Cierra el centro del ala", "Cola blanca: 1 hora."),
    ("tips", "Puntas y lijado", ""),
    ("ail", "Alerón derecho: por dentro", "Cola blanca: 1 hora."),
    ("ail_l", "Alerón izquierdo: igual, en espejo", "Igual que antes."),
    ("ail2", "Alerones: ciérralos y ponlos", "Cola blanca: 1 hora."),
    ("side1", "Cuerpo: el primer lateral", ""),
    ("formers", "Cuerpo: cuadernas y bandejas", ""),
    ("side2", "Cuerpo: el otro lateral", "Cola blanca: 1 hora."),
    ("plates", "Cuerpo: listones y refuerzos", "Epoxi: 30 minutos."),
    ("floor", "Cuerpo: piso", "Cola blanca: 1 hora."),
    ("roof", "Cuerpo: techo y tapa", "Cola blanca: 1 hora."),
    ("mount", "Prueba el ala en su sitio", ""),
    ("stab", "Cola: el estabilizador", "Cola blanca: 1 hora."),
    ("fin", "Cola: la deriva", "Cola blanca: 1 hora."),
    ("ctrl", "Cola: los mandos", ""),
    ("film", "Forra el avión", ""),
    ("gear", "Servos, motor y batería", ""),
    ("balance", "Equilibra", ""),
]


def _plan_steps(m):
    """[(clave, título, pausa)] del avión: STEPS, con los del ala repetidos para cada ala y los que añaden las familias (info["pasos"]) en su sitio.
    Un paso nuevo: {key, title, wait, text: [frases], after: clave (o «start»), dir, far, quiet}."""
    W, new = m.info.get("wings") or [], balsa_kit.extra(m, "pasos")
    if m.info.get("kit") is None and not new:
        return STEPS, {}
    name = lambda w, t: t if len(W) < 2 else f"{(w['tag'].replace(' · ', '') or 'ala principal').capitalize()} · {t[:1].lower() + t[1:]}"
    pre = lambda w, k: f"{w['pre']}:{k}" if w["pre"] else k
    tramos = any(w["tag"].startswith(" · tramo") for w in W)     # (un ala de varios tramos se prueba entera)
    a = [k for k, *_ in STEPS].index("side1")
    out = [(pre(w, k), name(w, t), p) for w in W for k, t, p in STEPS[:a]]
    for k, t, p in STEPS[a:]:
        if k == "balance" and m.info.get("kit") is not None:
            out.append(("mandos", "Comprueba los mandos", ""))
        out += [(pre(w, k), t if tramos else name(w, t), p) for w in W] if k == "mount" else [(k, t, p)]
    todo = list(new)
    while todo:
        q = todo.pop(0)
        at = [k for k, *_ in out]
        if q["after"] != "start" and q["after"] not in at:
            assert any(r["key"] == q["after"] for r in todo), f"paso «{q['key']}»: no existe «{q['after']}»"
            todo.append(q)
            continue
        i = 0 if q["after"] == "start" else at.index(q["after"]) + 1
        out.insert(i, (q["key"], q["title"], q.get("wait", "")))
    return out, {q["key"]: q for q in new}


def _text(key, K):
    """Texto del paso. K = {ids, cop, d, info, split, cg, tip_up}. Frases cortas; una idea en cada una."""
    own, key = K["pasos"].get(key), core(key)
    if own:
        return list(own["text"])
    ids, has = K["ids"], lambda *q: any(re.search(r, i) for r in q for i in K["ids"])
    n = geo.num
    kit = K.get("kit")                                           # sólo en los aviones de familias: lo de siempre no cambia ni una letra
    eng = K.get("eng", "nose")                                   # dónde va el motor en un avión de familias: nose | rear (detrás del cuerpo) | "" (en el ala, en un pilón, una turbina o ninguno)
    if key == "web":
        if K.get("otra"):                                        # (la segunda ala o el tramo de fuera: lo mismo, más corto)
            T = ["Busca sus piezas por el nombre."] + (["Pega primero los trozos con letra (a, b…), de canto."] if K["split"] else [])
        else:
            T = ["Separa las piezas por su número."] + (["Las que llevan letra (a, b…) son trozos: pégalos ahora, de canto, sobre una mesa plana."] if K["split"] else [])
        return T + ["Pon el alma de pie sobre el plano, con las ranuras hacia arriba: es la viga del ala y apoya en sus pies."]
    if key == "ribs":
        return ["Mete cada costilla desde arriba, en su ranura, sin pegamento.", "Todos los pies tocan la mesa.", "Comprueba la escuadra y pega."]
    if key == "root":
        T = ["Pega con epoxi los refuerzos a las dos caras del alma: por aquí pasa toda la fuerza del ala."] if has("web_pack") else []
        return T + ["Pega la costilla del centro contra el extremo inclinado del alma."]
    if key == "rear":
        T = ["Las costillas que no llevan ranura van de pie sobre el plano, en su sitio: las sujetan los listones."] if has(r"^rib_\d") else []
        T += ["Pega la tapa de arriba: el listón que va encima del alma, en las muescas.", "Lija a ras lo que asome.", "Delante va el listón del borde de ataque."]
        return T + (["Detrás, donde irá el alerón, pega el larguero de atrás."] if has("rear_spar") else [])
    if key == "top":
        return ["Humedece la cara de fuera de las chapas para que se curven.", "Pégalas y sujétalas con alfileres o cinta.", "No la levantes de la mesa hasta que seque."]
    if key == "flip":
        T = ["Pon el ala boca abajo sobre las cunas: le guardan la forma (aquí la ves desde abajo).", "Corta los pies por la línea marcada.", "Pega la tapa de abajo del larguero y líjala a ras de las costillas."]
        return T + (["Pega el marco del servo y pasa su cable."] if has("servo_frame") else [])
    if key == "bot":
        return ["Sin sacar el ala de las cunas, pega las chapas de abajo.", "Junto al centro se deja abierto, para las varillas.", "Déjala secar en ellas: aquí queda fija la forma del ala."]
    if key == "left":
        return ["Repite los pasos anteriores con las piezas que llevan la letra L.", "Todo va al revés, como en un espejo.", "Las cunas son las mismas, dándoles la vuelta."]
    if key == "join":
        T = ["Prueba sin pegamento.", "Luego pega con epoxi las varillas, también a lo largo de los refuerzos, y las dos costillas del centro."]
        return T + ([f"Con una mitad plana en la mesa, la otra punta queda a {n(round(K['tip_up']))} mm de altura."] if K["tip_up"] > 1 else ["Las dos mitades quedan en línea, planas."])
    if key == "centre":
        T = ["Pega la placa de los tornillos.", "Luego, las chapas que faltaban en el centro."] if has("clamp") else ["Pega las chapas que faltaban en el centro."]
        T += ["Debajo, pega las placas del tren."] if has("gear") else []
        return T + ["Rodea la unión con una tira de fibra de vidrio de 4 cm y epoxi: ayuda a que el ala no se parta por el medio."]
    if key == "tips":
        T = ["Antes de cerrar las puntas, pega con epoxi, por dentro de cada tapa, las dos tuercas de su deriva."] if "aletas" in K["pasos"] else []
        return T + (["Pega las puntas del ala."] if has("tip") else []) + ["Lija redondo el borde de ataque y compruébalo con sus plantillas.", "Deja fino el borde de atrás."]
    if key == "ail":
        T = ["Pon la chapa de abajo sobre la mesa, con las líneas hacia arriba.", "Pega las costillitas en sus líneas."] + (["La de contrachapado es la del cuerno."] if has("^ail_horn") else [])
        return T + ["Pega el listón de delante, apoyado en los frentes inclinados.", "Cuando seque, lija a ras su canto de arriba."]
    if key == "ail_l":
        return ["Repite el paso anterior, en espejo, con la chapa que lleva la letra L.", "Las costillitas y el listón valen para los dos lados: basta con darles la vuelta."]
    if key == "ail2" and has("^ail_bot"):                        # alerón fino, sin costillitas: todo en un paso
        return ["Pega el listón de delante en su línea, inclinado: arriba sale más que abajo.", "Cuando seque, lija a ras su canto de arriba y fino el borde de atrás.",
                "Pega la chapa de arriba, con peso encima.", "Ponlos con cinta de tela por arriba: tienen que bajar 25° sin tocar.", "El cuerno va por debajo, con epoxi."]
    if key == "ail2":
        return ["Lija fino, por dentro, el borde de atrás de la chapa de abajo.", "Pega la chapa de arriba, con peso encima.", "Cuando seque, lija a ras el frente y los extremos.",
                "Ponlos con cinta de tela por arriba: la ranura queda por debajo.", "Cada uno tiene que bajar 25° sin tocar."]
    if key == "side1":
        T = ["Pon un lateral sobre la mesa, con la cara de dentro hacia arriba."]
        return T + (["Pega por dentro el tapajuntas en la unión de los trozos."] if has("side_splice") else []) + (["Pega también el refuerzo del lateral."] if has("doubler") else [])
    if key == "formers":
        # las patas de las cuadernas en U entran en las muescas de la bandeja: con las cuadernas ya metidas en el lateral, la bandeja no puede entrar
        T = ["Primero encaja la bandeja de la batería en las cuadernas en forma de U: después ya no entra."] if has("battery_tray") else []
        T += ["Mete las lengüetas de las cuadernas en las ranuras del lateral, sin pegamento."]
        T += ["Antes de poner el cortafuegos, clávale por dentro las tuercas de garra del motor."] if kit and eng and K["motor"] else []
        return T + (["Mete también las bandejas y las placas."] if has("tray") else []) + ["La de delante del todo es el cortafuegos: ahí va el motor y se pega con epoxi." if eng == "nose" else
                                                                                                    "La de detrás del todo es el cortafuegos: ahí va el motor y se pega con epoxi." if eng else "La de delante del todo se pega con epoxi."]
    if key == "side2":
        return ["Pon el otro lateral y haz entrar todas las lengüetas.", "Míralo desde arriba: tiene que quedar recto.", "Comprueba la escuadra, pega y sujeta con pinzas o cinta."]
    if key == "plates":
        T = ["Pega los listones en las cuatro esquinas."] if has("longeron") else []
        return T + ["Repasa el cortafuegos con epoxi por dentro." if eng else "Repasa la cuaderna de delante con epoxi por dentro."] + (["Refuérzalo con los triángulos de balsa en las esquinas."] if has("tri|corner|block") else [])
    if key == "floor":
        return ["Pega el piso por debajo.", "La veta va atravesada: así el cuerpo no se aplasta."] + ([] if K["gear"] or K.get("agua") else ["Pega una cinta con fibra a lo largo: este avión aterriza de panza, en hierba."])
    if key == "roof":
        return ["Pega el techo."] + (["La tapa no se pega: se quita para cambiar la batería.", "Lleva una lengüeta delante y dos imanes detrás." if has("hatch_tab") or "eng" not in K else "Sujétala con dos imanes o con cinta."] if has("hatch") else ["Este cuerpo no lleva tapa: la batería se cambia quitando el ala."] if kit and kit["alas"][0]["seat"] == "alta" else [])
    if key == "mount":
        return ["Mete la lengüeta del ala en la cuaderna de delante y apoya la parte de atrás.", "Atorníllala con los tornillos de nailon.", "De cada punta a la cola tiene que haber la misma distancia."]
    if key == "stab":
        return ["Pega el estabilizador en su asiento.", "Mira el avión desde atrás: tiene que quedar paralelo al ala."]
    if key == "fin":
        return ["Mete las lengüetas de la deriva en las ranuras del estabilizador.", "Comprueba con la escuadra que queda a 90° y pega."]
    if key == "ctrl":
        return ["Une las dos mitades del elevador con su listón.", "Pon el elevador y el timón con cinta de tela, para que se muevan.", "Muévelos a los dos lados: no tienen que tocarse."]
    if key == "film":
        return ["Lija todo suave y limpia el polvo." if K.get("fija") else "Quita el ala, lija todo suave y limpia el polvo.", "Pega la lámina con una plancha: primero por abajo y luego por arriba."]
    if key == "gear":
        T = ["Pon los servos en sus huecos y conecta los mandos con las varillas.", "Atornilla el motor al cortafuegos."] if K["motor"] and eng else ["Pon los servos en sus huecos y conecta los mandos con las varillas."]
        T += {**dict.fromkeys(("flat", "plano"), ["El del alerón entra acostado, desde abajo: envuélvelo en cinta de papel y pégalo por los cantos a su marco con epoxi."]),
              "up": ["El del alerón entra de pie, desde abajo, y se atornilla por las orejas a su marco."]}.get(K.get("servo"), [])
        if kit and kit["gear"] in ("tricycle", "taildragger"):
            T += ["Dobla el alambre del tren, sujétalo a su placa con las abrazaderas y pon las ruedas.", "Tienen que girar libres y mirar al frente."] + (["La hélice queda a 2 cm del suelo o más."] if eng == "nose" and K["motor"] else [])
        if K.get("agua"):
            T += [f"Tapa con cinta la junta {'de la tapa' if K['tapa'] else 'del ala'} y las salidas de los mandos: que no entre agua."]
        x = K["cg"].get("battery_from_firewall")
        return T + ([f"El centro de la batería va a {n(round(x))} mm " + ("de la cuaderna de delante." if K["cg"].get("from") == "frente" else "del cortafuegos.")] if x else ["El sitio de tu batería sale en el taller, en «Armarlo»."] if K["cg"].get("own") else [])
    if key == "mandos":
        return _mandos(K)
    x = K["cg"].get("from_le")
    if kit and x:
        two, lead = kit["wings"] > 1, K["cg"].get("lead_g") or 0
        T = [f"Marca en el cuerpo un punto a {n(round(x))} mm del borde de delante del ala principal: queda detrás de ella, entre las dos alas."] if x > 0.95 * kit["alas"][0]["chord"] else [
            f"Marca bajo el ala principal un punto a {n(round(x))} mm de su borde de delante, a cada lado del cuerpo." if two else f"Marca bajo el ala un punto a {n(round(x))} mm del borde de delante, a cada lado del cuerpo."]
        T += [f"Pon unos {n(math.ceil(lead))} g de plomo en {'el morro' if K['cg'].get('lead_at') == 'morro' else 'la cola'}."] if lead > 0.5 else []
        return T + ["Levanta el avión con dos dedos ahí: tiene que quedar nivelado.", "Si no, mueve la batería.", "Beta: es un modelo nuevo y faltan pruebas de vuelo. Revisa que el ala aguanta antes de volar y cuéntanos cómo te fue."]
    return ([f"Marca bajo el ala un punto a {n(round(x))} mm del borde de delante, a cada lado del cuerpo."] if x else []) + [
        "Levanta el avión con dos dedos ahí: tiene que quedar nivelado.", "Si no, mueve la batería.", "Beta: es un modelo nuevo y faltan pruebas de vuelo. Revisa que el ala aguanta antes de volar y cuéntanos cómo te fue."]


def _mandos(K):
    """Hacia dónde va cada mando antes de volar (lo mismo que pregunta «Probar» en la emisora, radiolab.js GUIDE)."""
    t = K["kit"]
    T = ["Con el motor desconectado, enciende la emisora y el avión."] if t["engine"] != "none" else ["Enciende la emisora y el avión."]
    if balsa_kit.elevones(t):
        T += ["Activa en la emisora la mezcla de ala volante; a veces se llama elevón o delta.", "Palanca hacia ti: los dos elevones suben.", "Palanca a la derecha: sube el derecho y baja el izquierdo."]
    else:
        roles = [w["role"] for w in t["alas"]]
        T += ["Activa en la emisora la mezcla de cola en V.", "Palanca hacia ti: las dos mitades de la cola suben."] if t["tail"] in ("v", "inv_v") else [
            "Palanca hacia ti: los mandos de la alita de delante bajan, al revés que en una cola normal."] if "canard" in roles else ["Palanca hacia ti: el elevador del ala de atrás sube."] if "tandem" in roles else ["Palanca hacia ti: el elevador sube."]
        T += ["Palanca a la derecha: sube el alerón derecho y baja el izquierdo."] if K["ail"] else []
    if t["tail"] in ("v", "inv_v"):
        T += ["Timón a la derecha: los bordes de atrás de la cola van hacia la derecha."]
    elif K["rud"]:
        T += ["Timón a la derecha: se mueve hacia la derecha."]
    return T + ["Si alguno va al revés, inviértelo en la emisora."]


# ------------------------------------------------------------------------------------------------------------ todo junto
def _sheets(pl, cop, warn):
    """`sheet` de cada copia: en qué plancha está y la matriz plano → plancha (de un trozo «a» si la pieza va partida)."""
    by = {}
    for i, sh in enumerate(pl["sheets"]):
        for q in sh["parts"]:
            if q["piece"] in ("", "a"):
                by.setdefault((q["id"], bool(q["mirror"])), []).append((q["copy"], i, q))
    for c in cop:
        L = sorted(by.get((c.p.id, c.side == "L"), []) or by.get((c.p.id, c.side != "L"), []), key=lambda q: q[0])
        out = next((q[1] for q in c.p.pieces if q[0] == "a"), None)
        out = c.p.out if out is None else out
        if not L:
            if pl["sheets"]:
                warn.append(f"{c.id}: no está en ninguna plancha")
            c.sheet = (0, np.diag([1.0, -1.0, 1.0, 1.0]) if c.side == "L" else np.eye(4))
            continue
        _, i, q = L[min(c.k - 1, len(L) - 1)]
        a = math.radians(q["rotation"])
        R = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        A = np.diag([1.0, -1.0 if q["mirror"] else 1.0]) @ R      # fila · A, como balsa_geo.sheet_part
        M = np.eye(4)
        M[:2, :2] = A.T
        M[:2, 3] = np.array(q["bbox"][0]) - (np.asarray(out) @ A).min(0)
        c.sheet = (i, M)


def fold(pl, m, raw=None):
    """Respuesta de POST /api/plane/balsa/fold a partir de los planos (`balsa.full`) y su Model. raw = el diseño, para las medidas del motor y la batería."""
    if "bi" in m.info:
        from mech3d import balsa_bi_fold
        return balsa_bi_fold.fold(pl, m, raw)
    warn = []
    spar = next((s for s in m.sticks if s.id.startswith("cap_top")), None)
    xs = (lambda y: float(np.interp(y, *(lambda A: (A[:, 1], A[:, 0]))(spar.P[np.argsort(spar.P[:, 1])])))) if spar is not None else lambda y: 0.0
    winfo = m.info.get("wing", {})
    zw = [q for p in m.parts if p.group == "rib" for s in p.sols[:1] for q in s.mesh()[0][:, 2]]
    zb = [q for p in m.parts if p.group == "side" for s in p.sols[:1] for q in s.mesh()[0][:, 2]]
    high = winfo["mode"] == "alta" if winfo.get("mode") else not zb or np.mean(zw) > np.mean(zb)
    info = {"up": 1 if high else -1, "x_spar": xs, "de": {}, "winfo": winfo}
    STEPS, info["pasos"] = _plan_steps(m)
    for w in (m.info.get("wings") or [])[1:]:                    # las otras alas: cada una con su larguero y su lado
        q = next((s for s in m.sticks if s.pre == w["pre"] and bare(s).startswith("cap_top")), None)
        o = m.info[w["key"]]
        info["de"][w["pre"]] = dict(info, winfo=o, up=1 if o.get("mode", "alta") == "alta" else -1, x_spar=(lambda y, A=q.P[np.argsort(q.P[:, 1])]: float(np.interp(y, A[:, 1], A[:, 0]))) if q is not None else lambda y: 0.0)
    # --- copias (sólidos planos o curvados) y mallas sueltas (láminas, listones, varillas)
    P, cop, loose = [], [], []
    for p in m.parts:
        S = solids(p)
        if not S:
            if p.sols:
                loose.append(p)
            elif p.group not in ("gauge", "coupon"):
                warn.append(f"{p.id}: sin sitio en el avión")
            continue
        fp = FoldPart(p, S)
        fp.aux = p.group == "gauge"
        P.append(fp)
        for k, s in enumerate(S, start=1):
            for side in ("R", "L") if s.both else ("",):
                cop.append(Copy(fp, s, side, k))
    loose += [s for s in m.sticks if s.sols]
    other = {}                                                   # un tapajuntas va con la pieza que une, y llega ya pegado a ella
    for j in m.joints:
        for a, b in ((j["a"]["part"], j["b"]["part"]), (j["b"]["part"], j["a"]["part"])):
            if "splice" in a and "splice" not in b:
                other.setdefault(a, next((p for p in m.parts if p.id == b), None))
    for c in cop:
        k = stage_of(other.get(c.p.id) or c.p)
        if "gear" in c.p.id and c.p.mirror and c.side and not c.p.stage:
            k = "centre"                                         # (tren bajo el ala baja: sus placas van en el ala)
        if core(k) == "ribs" and not any(f.id == "web" for f in c.p.feats):
            k = _of(c.p.pre, "rear")                             # (las de la punta, donde ya no llega el alma: las sujetan los listones)
        c.part_stage = k
        c.stage = {"side": "side2" if c.side == "L" else "side1"}.get(k, _of(lead(k), "left") if c.side == "L" and core(k) in HALF else _of(lead(k), "ail_l") if c.side == "L" and core(k) == "ail" else k)
    order = [k for k, *_ in STEPS]
    at = {}
    for q in loose:
        at[q.id] = stage_of(q)
        if core(at[q.id]) == "ail" and not any(c.part_stage == at[q.id] for c in cop):
            at[q.id] = _of(q.pre, "ail2")                        # (sin costillitas son tres piezas: un solo paso)
    use = {_of(q.pre, "ail_l") for q in loose if core(at[q.id]) == "ail"} | {c.stage for c in cop} | set(at.values()) | {"film", "gear", "balance"} | ({"join", "mount"} if any(c.part_stage in WING for c in cop) and any(c.part_stage == "side" for c in cop) else set())
    use |= {_of(pre, k) for pre in info["de"] for k in ("join", "mount") if any(lead(c.part_stage) == pre for c in cop)} | {k for k, q in info["pasos"].items() if q.get("always")}
    for w in m.info.get("wings") or []:                          # un ala que no se une por el centro o que no se monta así lo dice: info["sin_pasos"]
        use -= {_of(w["pre"], k) for k in m.info[w["key"]].get("sin_pasos") or ()}
    use |= {"mandos"} if "mandos" in order else set()
    num = {k: n for n, k in enumerate([k for k in order if k in use], start=1)}
    step_of = lambda k, side="": num[_of(lead(k), "left")] if side == "L" and core(k) in HALF else num[_of(lead(k), "ail_l")] if side == "L" and core(k) == "ail" else num[k]
    for c in cop:
        c.step = num[c.stage]
        d = np.asarray(_dir(c.part_stage, c, info, other.get(c.p.id)), float)
        if core(c.stage) == "left":
            d = Y                                                # (en espejo: llega desde la punta izquierda)
        c.dir = d * c.sg if c.side == "L" else d
        c.explode = _explode(c, c.part_stage, info)
    _sheets(pl, cop, warn)
    by = {}
    for c in cop:
        by.setdefault(c.p.id, []).append(c)
    # --- uniones
    J, src = [], {p.id: p for p in [*m.parts, *m.sticks]}
    loose_id = {q.id for q in loose}
    for j in m.joints:
        pa, pb = src.get(j["a"]["part"]), src.get(j["b"]["part"])
        if pa is None or pb is None:
            warn.append(f"unión {j['id']}: pieza que no existe")
            continue
        if j["a"]["part"] in loose_id or isinstance(pa, geo.Stick):
            pa, pb, j = pb, pa, dict(j, a=j["b"], b=j["a"])
        if pa.id not in by:
            continue                                             # (lámina con listón: ninguna es una copia)
        get = lambda p, fid: next((f for f in getattr(p, "feats", ()) if f.id == fid), None)
        fa, f2 = get(pa, j["a"]["feat"]), get(pb, j["b"]["feat"])
        if fa is None:
            continue
        kind = KIND.get(j["glue"], "blanca")
        A = [c for c in by[pa.id] if c.side != "L"]
        if pb.id not in by:                                      # listón, varilla o lámina: se marca en la pieza
            for c in A:
                Q = _stick_at(j, c, fa)
                two = pb.sols[0].both
                for e, sd in ([(c, "R"), (c, "L")] if c.side == "" and two else [(q, q.side) for q in by[pa.id] if q.k == c.k]):
                    R = Q * (1, -1 if sd == "L" else 1, 1)
                    J.append({"kind": kind, "a": e, "b": e, "pa": R, "pb": R, "area": False, "pp": (pa, pb), "with": pb, "side": sd if two else "", "step": max(e.step, step_of(at[pb.id], sd))})
            continue
        if f2 is None:
            continue
        if pa is pb:                                             # las dos mitades, a tope por el centro
            for c in A:
                o = next((q for q in by[pa.id] if q.side == "L" and q.k == c.k), None)
                if o:
                    w = min((c.s.w0, c.s.w1), key=lambda w: abs(float(c.pos(np.c_[fa.pts, np.full(len(fa.pts), w)])[:, 1].mean())))
                    Q = c.pos(np.c_[fa.pts, np.full(len(fa.pts), w)])
                    J.append({"kind": kind, "a": c, "b": o, "pa": Q, "pb": Q * (1, -1, 1), "area": True, "pp": (pa, pb), "step": num.get(_of(pa.pre, "join"), max(c.step, o.step))})
            continue
        got = []
        for c in A:
            for e in (q for q in by[pb.id] if q.side != "L"):
                r = _meet(j, c, fa, e, f2)
                if r is not None:
                    got.append((r[3], c, e, r))
        if kind == "bisagra":                                    # la cinta cruza el hueco: se marca en el medio
            got = [(g / 2, c, e, ((a + b_) / 2, (a + b_) / 2, z, g)) for g, c, e, (a, b_, z, _) in got if len(a) == len(b_)]
        else:                                                    # (una curva contra una plana: donde se separan un poco, la marca va en medio)
            got = [(g / 2, c, e, ((a + b_) / 2, (a + b_) / 2, z, g)) if TOUCH < g < 2.6 and len(a) == len(b_) else (g, c, e, (a, b_, z, g)) for g, c, e, (a, b_, z, _) in got]
        good = [q for q in got if q[0] <= (2.0 if kind == "bisagra" else TOUCH)]
        if not good:
            warn.append(f"unión {j['id']}: " + (f"las dos piezas quedan a {min(q[0] for q in got):.1f} mm" if got else "no se tocan"))
            continue
        for _, c, e, (Pa, Pb, area, _) in good:
            both = c.side == "R" or e.side == "R"
            pairs = [(c, e, np.ones(3))]
            if both:
                mir = lambda q: q if q.side == "" else next(r for r in by[q.p.id] if r.side == "L" and r.k == q.k)
                pairs.append((mir(c), mir(e), np.array([1.0, -1.0, 1.0])))
            for a, b_, sg in pairs:
                J.append({"kind": kind, "a": a, "b": b_, "pa": Pa * sg, "pb": Pb * sg, "area": area, "pp": (pa, pb), "step": max(a.step, b_.step)})
    # pieza sin ninguna unión en los planos: se pega a lo que toca
    for c in [c for c in cop if not c.fp.aux and not any(c in (q["a"], q["b"]) for q in J)]:
        for e in cop:
            if e is not c and e.p is not c.p and not e.fp.aux and e.step <= c.step and (core(e.part_stage) in WING) == (core(c.part_stage) in WING):
                t = _touch(c, e)
                if t is not None:
                    J.append({"kind": "epoxi", "a": c, "b": e, "pa": t, "pb": t, "area": False, "pp": (c.p, e.p), "step": max(c.step, e.step)})
        if c.k > 1 and not any(c in (q["a"], q["b"]) for q in J):      # …a su otra capa
            e = next(q for q in by[c.p.id] if q.side == c.side and q.k == c.k - 1)
            f = min((c.s.w0, c.s.w1), key=lambda h: abs(float(e.loc(c.pos([[0, 0, h]]))[0, 2]) - (e.s.w0 + e.s.w1) / 2))
            t = c.pos(np.c_[c.s.C[0], np.full(len(c.s.C[0]), f)])
            J.append({"kind": "epoxi", "a": c, "b": e, "pa": t, "pb": _onto(t, e), "area": True, "pp": (c.p, e.p), "step": max(c.step, e.step)})
        if not any(c in (q["a"], q["b"]) for q in J):            # …o a una lámina (la placa del tren bajo el ala baja)
            for q in (q for q in loose if isinstance(q, geo.BPart) and "top" not in q.id and (core(at[q.id]) in WING) == (core(c.part_stage) in WING)):
                for sd in ("R", "L") if q.sols[0].both else ("",):
                    V = q.sols[0].mesh()[0] * (1, -1 if sd == "L" else 1, 1)
                    w = c.loc(V)
                    f = min((c.s.w0, c.s.w1), key=lambda h: float(np.abs(w[:, 2] - h).min()))
                    k = np.abs(w[:, 2] - f) < 2.5
                    if sd in ("", c.side) and k.sum() > 1 and step_of(at[q.id], sd) <= c.step:
                        t = _far(V[k])
                        t = c.pos(np.c_[np.clip(c.loc(t)[:, :2], c.s.C[0].min(0), c.s.C[0].max(0)), [f, f]])
                        if np.linalg.norm(t[1] - t[0]) > 4:
                            J.append({"kind": "epoxi", "a": c, "b": c, "pa": t, "pb": t, "area": False, "pp": (c.p, q), "with": q, "side": sd, "step": c.step})
    for q in (q for q in loose if isinstance(q, geo.Stick) and q.group == "longeron" and not any(j.get("with") is q for j in J)):
        for c in (c for c in cop if c.p.id == "side" and c.side):       # listón que en los planos no dice con qué va: por dentro del lateral
            t = _onto(q.P[[0, -1]] * c.sg, c)
            J.append({"kind": "blanca", "a": c, "b": c, "pa": t, "pb": t, "area": False, "pp": (c.p, q), "with": q, "side": c.side, "step": max(c.step, num[at[q.id]])})
    # lo que se pega al unir las dos mitades o al montar, en su paso
    for q in J:
        ka, kb = q["a"].part_stage, q["b"].part_stage
        if "with" not in q and (core(ka) in WING) != (core(kb) in WING):     # el ala con el cuerpo: no se pega, se atornilla
            q["kind"] = "encaje"
            q["step"] = num.get(_of(lead(ka) or lead(kb), "mount"), q["step"])
        elif "with" not in q and "quiebro" in num and lead(ka) != lead(kb) and core(ka) in WING:      # un tramo del ala con el siguiente
            q["step"] = num["quiebro"]
    # letras: una por familia de uniones (todas las costillas con el alma son la misma)
    fam = {}
    for q in J:
        pa, pb = q["pp"]
        ks = [_noun(p, 0, "with" in q)[0] for p in (pa, pb)]
        if (q["kind"], ks[1], ks[0]) in fam and ks[0] != ks[1]:  # (la misma familia, dicha al revés)
            q.update(a=q["b"], b=q["a"], pa=q["pb"], pb=q["pa"], pp=(pb, pa))
            ks = ks[::-1]
        q["key"] = (q["kind"], *ks)
        fam.setdefault(q["key"], []).append(q)
    J.sort(key=lambda q: (q["step"], q["kind"] == "bisagra"))
    let, joints = {}, []
    said = _el if m.info.get("kit") is not None else lambda n: n
    for q in J:
        pa, pb = q["pp"]
        key, w = q["key"], "with" in q
        L = let.setdefault(key, ff._letter(len(let)))
        A, B = ({x["pp"][i].id for x in fam[key]} for i in (0, 1))
        what = "las dos mitades del ala, una contra otra" if pa is pb and q["a"].side != q["b"].side else SAME[key[1]] if key[1] == key[2] and key[1] in SAME else f"{said(_noun(pa, len(A) > 1, w)[1])} con {said(_noun(pb, len(B) > 1, w)[1])}"
        if m.info.get("kit") is not None:
            el = balsa_kit.elevones(m.info["kit"].t)
            what = balsa_kit.mando(what, "elevón") if el else balsa_kit.mando(what, "elevador") if " · ala de atrás" in pa.name else what
            what = what.replace("las varillas de carbono", "los alambres").replace("la varilla de carbono", "el alambre") if "steel" in (getattr(pa, "mat", ""), getattr(pb, "mat", "")) else what
        ln = float(np.linalg.norm(np.diff(q["pa"], axis=0), axis=1).sum())
        side = {}
        for k in "ab":
            Q = q["p" + k]
            if q["area"]:
                Q = np.vstack([Q, Q[:1]])
            f, L2 = q[k].local(Q)
            side[k] = {"copy": q[k].id, "facet": f, "pts": ff._r(L2, 2)}
        o = {"id": f"j{len(joints) + 1}", "letter": L, "kind": q["kind"], "len_mm": round(ln / 2 if q["area"] else ln) if "with" not in q else 0, "step": q["step"], "what": what, **side}
        if q["area"]:
            o["area"] = True
        if "with" in q:
            o["with"] = "x_" + q["with"].id + (f"_{q['side']}" if q["side"] else "")
        joints.append(o)
    # --- lo que no es una copia: láminas (se cortan), listones y varillas (se compran), motor y batería
    ex = _extras(pl, m, loose, at, cop, by, num, step_of, info, J, raw)
    # --- pasos
    is_wing = lambda k: core(k) in WING
    for fp in P:
        if fp.strips:
            fp.trim = num.get(_of(fp.p.pre, "flip"))
    wing = {w: [c.id for c in cop if (is_wing(c.part_stage) and lead(c.part_stage) == w or w == "" and info["pasos"].get(c.part_stage, {}).get("ala")) and not c.fp.aux] for w in ("", *info["de"])}      # («ala»: lo que se pega al ala y llega con ella: góndolas, pilón)
    d = m.info.get("d") or {}
    sg = _dihedral(by)
    span = 2 * max((float(abs(c.pos(np.c_[c.s.C[0], np.zeros(len(c.s.C[0]))])[:, 1]).max()) for c in cop if core(c.part_stage) in WING), default=0.0)
    ids = {}
    for c in cop:
        ids.setdefault(c.step, set()).add(c.p.id)
    for q in loose:
        for s in ("R", "L") if q.sols[0].both else ("",):
            ids.setdefault(step_of(at[q.id], s), set()).add(q.id)
    plain = {q.id: bare(q) for q in [*m.parts, *m.sticks]}
    split = [p for p in m.parts if p.pieces]
    K = {"split": split, "cg": pl["summary"].get("cg") or {}, "tip_up": winfo.get("lift", span * sg), "motor": any(e["group"] == "motor" for e in ex), "gear": any(re.search("gear", p.id) for p in m.parts), "d": d, "pasos": info["pasos"],
         "servo": next(("up" if p.servo["pose"] == "up" else "plano" if p.servo["tipo"] == "8mm" else "flat" for p in m.parts if isinstance(getattr(p, "servo", None), dict)), None)}
    kit = m.info.get("kit")
    TAN = {w["pre"] for w in m.info.get("wings") or [] if " ala de atrás" in w["tag"]} if kit is not None else set()      # (los mandos de esa ala son el elevador)
    if kit is not None:
        K.update(eng=kit.front, agua=kit.t["gear"] in ("hull", "floats"), fija=any((c.info.get("union") or {}).get("kind") == "pasante" for c in kit.wings), kit=kit.t, tapa=any(p.id.startswith("hatch") for p in m.parts),
                 ail=any(re.match(r"ail_", bare(p)) and lead(stage_of(p)) not in TAN for p in m.parts), rud=any("rudder" in p.id for p in m.parts))
    steps = []
    for key, title, wait in STEPS:
        if key not in num:
            continue
        n = num[key]
        mine = [c for c in cop if c.step == n]
        ns = [c.p.num for c in mine] + [src[i].num for i in ids.get(n, ()) if i in loose_id and isinstance(src[i], geo.BPart)]
        ck, wi = core(key), info["de"].get(lead(key), info)
        if ck == "ail2" and _of(lead(key), "ail") not in num:
            title = title.replace("lerones: ciérralos y ponlos", "lerones")
        T = _text(key, dict(K, otra=kit is not None and bool(lead(key)), ids={plain[i] for i in ids.get(n, ())}, **({"tip_up": wi["winfo"].get("lift", 0.0)} if lead(key) else {})))
        own = (wi["winfo"].get("textos") or {}).get(ck) if key not in info["pasos"] else None
        T = list(own) if own else T
        if kit is not None and key not in info["pasos"]:
            tr = lead(key) and any(w["pre"] == lead(key) and w["tag"].startswith(" · tramo") for w in m.info["wings"])
            title = title.replace("costilla del centro", "costilla del quiebro") if tr else title
            wire = any(s.mat == "steel" and s.pre == lead(key) and s.group == "rod" for s in m.sticks)      # (varillas de acero dobladas: son alambres)
            if tr and ck == "bot":
                T = ["Junto al quiebro se deja abierto, para los alambres." if q.startswith("Junto al centro") else q for q in T]
            elif wire and ck in ("bot", "join"):
                T = [q.replace("las varillas", "los alambres") for q in T]
            if key == "gear":                                    # (el motor de un pilón, una góndola o una turbina ya llegó en su paso)
                L = ["Servos"] + (["motor"] if K["motor"] and kit.front else []) + ["batería"] + (["tren"] if kit.t["gear"] in ("tricycle", "taildragger") else [])
                title = f"{', '.join(L[:-1])} y {L[-1]}"
            if lead(key) in TAN or balsa_kit.elevones(kit.t):
                to = "elevador" if lead(key) in TAN else "elevón"
                title, T = balsa_kit.mando(title, to), [balsa_kit.mando(q, to) for q in T]
        lone = any(isinstance(src[i], geo.BPart) for i in ids.get(n, ()) if i in loose_id)
        if ck not in ("left", "web") and (len(set(ns)) > 3 or lone):      # (hasta tres, la página pone los números en grande; las chapas curvas no los llevan)
            T.insert(0, ("Piezas " if len(set(ns)) > 1 else "Pieza ") + _nums(ns) + ".")
        dr = next((c.dir for c in mine if c.side != "L"), mine[0].dir if mine else {"bot": -Z, "flip": -Z, "top": Z, "rear": Z, "mount": Z * wi["up"]}.get(ck, Z))
        if ck == "flip":
            dr = -Z                                              # (lo que se pega va por abajo: se mira desde abajo)
        s = {"n": n, "key": key, "title": title, "text": " ".join(T), "copies": [c.id for c in mine], "folds": [fp.p.id for fp in P if fp.hinges and any(c.fp is fp for c in mine)],
             "joints": [o["id"] for o in joints if o["step"] == n], "dir": ff._r(dr), "wait": wait, "nums": sorted(set(ns)), "plan": 0}
        if ck in ("left", "ail_l") or info["pasos"].get(key, {}).get("quiet"):
            s["quiet"] = True
        if ck == "join":
            s["slides"] = [{"copies": [c.id for c in cop if c.stage == _of(lead(key), "left")], "dir": [0.0, -1.0, 0.0]}]
        if ck == "mount":
            tag = next((w["tag"].replace(" · ", "") for w in (m.info.get("wings") or [])[1:] if w["pre"] == lead(key)), "ala") or "ala"
            s["moves"] = [{"name": tag, "copies": wing[lead(key)], "dir": [0.0, 0.0, float(wi["up"])]}]
        if key.startswith("alas_puestas"):                       # las dos mitades se ensartan en el tubo, cada una por su lado
            mine2 = set(wing[key[12:].lstrip("_") + "_" if key[12:] else ""])
            tag = next((w["tag"].replace(" · ", "") for w in m.info["wings"] if w["pre"] and set(wing[w["pre"]]) == mine2), "") if key[12:] else ""
            s["moves"] = [{"name": f"{tag}, {nm[4:]}" if tag else nm, "copies": L, "dir": [0.0, sg_, 0.0]} for nm, sd, sg_ in (("ala derecha", "R", 1.0), ("ala izquierda", "L", -1.0)) for L in [[c.id for c in cop if c.id in mine2 and c.side == sd]] if L]
        if key == "quiebro":                                     # los tramos de fuera se arriman a los de dentro
            s["slides"] = [{"copies": [c.id for c in cop if core(c.part_stage) in WING and lead(c.part_stage) and c.side == sd and not c.fp.aux], "dir": [0.0, sg_, 0.0]} for sd, sg_ in (("R", 1.0), ("L", -1.0))]
        if kit is not None and not mine and not s.get("moves") and not s.get("slides") and any(e["step"] == n for e in ex):
            s["look"] = True                                     # sólo llega algo que se compra (turbina, conducto, motor, batería): lo demás, en tenue
        steps.append(s)
    parts = []
    for fp in P:
        p = fp.p
        parts.append({"id": p.id, "num": p.num, "name": p.name, "name_mirror": p.name_mirror, "group": "template" if fp.aux else geo.color(p), "foam": True, "aux": fp.aux, "root": fp.root,
                      "facets": [{"id": f["id"], "outline": ff._r(f["C"][0]), "holes": [ff._r(h) for h in f["C"][1:]], "w": ff._r([0.0, fp.t])} for f in fp.facets],
                      "hinges": [{**h, "p": ff._r(h["p"]), "q": ff._r(h["q"]), "angle": round(h["angle"], 4), "miter": 0} for h in fp.hinges],
                      "strips": [{"outline": ff._r(q), "what": "foam", "hinge": ""} for q in fp.strips], **({"trim": fp.trim} if fp.trim else {}),
                      **({"until": num.get(_of(p.pre, "bot"), num[stage_of(p)])} if "cradle" in p.id else {}),
                      "copies": [{"id": c.id, "side": c.side, "M": ff._r(c.M.ravel(), 6), "sheet": {"i": c.sheet[0], "M": ff._r(c.sheet[1].ravel(), 4)}, "explode": ff._r(c.explode, 1), "step": c.step,
                                  "dir": ff._r(c.dir), **({"split": True} if p.pieces else {}), "name": p.name_mirror if c.side == "L" else p.name} for c in cop if c.fp is fp]})
    notes = [balsa.DATA["beta"], "Las piezas se ven ya en su sitio del avión, también cuando se trabaja con el ala boca abajo.", "En los pies de las costillas y del alma, lo morado es lo que se corta después."]
    if any(fp.hinges for fp in P):
        notes.append("Los laterales curvos se dibujan en franjas rectas: es una aproximación. La madera de verdad se curva suave.")
    res = {"version": 1, "method": "balsa", "t": 3, "hash": pl["hash"], "sheets": [{"w": s["w"], "h": s["h"]} for s in pl["sheets"]], "parts": parts, "joints": joints, "steps": steps,
           "extras": ex, "notes": notes}
    if warn:
        res["debug"] = warn
    return res


def _dihedral(by):
    """sen γ, medido en la primera costilla de fuera (su plano está inclinado el diedro)."""
    c = next((q[0] for i, q in sorted(by.items()) if re.fullmatch(r"rib_[1-9]\d*", i)), None)
    return abs(float(c.M[2, 2])) if c is not None else 0.0


def _extras(pl, m, loose, at, cop, by, num, step_of, info, J, raw):
    """Mallas ya en su sitio: chapas curvas, listones, varillas, motor y batería. `with` = la copia con la que se mueven; `made` = se corta de una plancha."""
    out, src = [], {q.id: q for q in loose}
    host = {}
    for q in J:                                                  # cada una viaja con la primera pieza a la que va pegada
        if "with" in q:
            host.setdefault((q["with"].id, q["side"]), q["a"].id)
    first = lambda side, pre="": next((c.id for c in cop if c.p.id == pre + "rib_1" and c.side == side), None)
    for e in pl["model3d"]:
        q = src.get(e["part"])
        if q is None:
            continue
        side = "R" if e["id"].endswith("_R") or "_R_" in e["id"] else "L" if e["id"].endswith("_L") or "_L_" in e["id"] else ""
        own, k, i = info["pasos"].get(at[q.id]), at[q.id], bare(q)
        w = host.get((q.id, side)) or (first(side or "R", q.pre) if core(k) in WING or core(k) == "join" else None)
        if not w and own and own.get("ala"):                     # (lo que se pega al ala viaja con ella: la quilla de un flotador de punta quedaba sola en el aire)
            w = next((c.id for c in cop if c.part_stage == k and c.side in (side, "")), None)
        if own:                                                  # un paso de una familia: por donde él diga
            d = own.get("dir", (0, 0, 1))
            d = np.array((0, 0, 1) if callable(d) else d, float) * (1, -1 if side == "L" else 1, 1)
            far = np.array(own.get("far", (0, 0, 60)), float) * (1, -1 if side == "L" else 1, 1)
            out.append({"id": "x_" + e["id"], "name": (f"{q.num} · " if getattr(q, "num", None) else "") + e["name"], "group": e["group"], "mesh": e["mesh"], "step": num[k], "explode": ff._r(d * 100, 1),
                        **({"with": w} if w else {}), **({"made": True} if isinstance(q, geo.BPart) else {}), "far": ff._r(far, 1)})
            continue
        n_, k = step_of(k, side), core(k)
        d = -X if re.match("le", i) else -Y if k == "join" else {"top": Z, "bot": -Z, "rear": Z, "flip": -Z, "centre": Z if "top" in i else -Z, "tips": Y, "ctrl": X}.get(k, Z)
        if k == "plates" and "longeron" in i:
            d = Z if "top" in i or np.asarray(q.P)[:, 2].mean() > np.mean([c.M[2, 3] for c in cop if c.part_stage == "side"] or [0]) else -Z
        if side == "L":
            d = -Y if k in HALF else d * (1, -1, 1)
        far = np.array(AWAY.get(k, (0, 0, 0)), float) if k != "join" else np.zeros(3)
        if k in ("ail", "ail2"):                                 # en capas: la chapa de abajo, lo de dentro y la chapa de arriba
            o = next((c for c in cop if c.id == w), None)         # (con qué va)
            far = np.array([110.0 - (float(o.explode[0]) if o else 0.0) - 25.0 * ("spar" in i), 0, {"ail_bot": -45.0, "ail_top": 45.0}.get(i, 0.0)])
        far = np.array([0, 0, 90.0 * d[2]]) if k == "centre" else np.array([-50.0, 0, 0]) if re.match("le", i) else np.array([0, 0, 45.0]) if "cap_top" in i else np.array([0, 0, -45.0]) if "cap_bot" in i else far
        out.append({"id": "x_" + e["id"], "name": (f"{q.num} · " if getattr(q, "num", None) else "") + e["name"], "group": e["group"], "mesh": e["mesh"], "step": n_, "explode": ff._r(d * 100, 1),
                    **({"with": w} if w else {}), **({"made": True} if isinstance(q, geo.BPart) else {}), **({"far": ff._r(far, 1)} if np.any(far) else {}), **({"first": True} if k == "join" or i == "ail_bot" else {})})
    for i, name, g, s, d in _bought(pl, m, raw):
        V, T, _ = s.mesh()
        out.append({"id": "x_" + i, "name": name, "group": g, "mesh": {"v": np.round(V, 1).ravel().tolist(), "i": np.asarray(T).ravel().tolist()}, "step": num["gear"], "explode": ff._r(d, 1)})
    return out


def _bought(pl, m, raw):
    """Motor, hélice, batería y servos, sólo para verlos en su sitio: (id, nombre, grupo, sólido, por dónde llega). Sin `raw` no salen."""
    q, cg, out = m.info.get("body", {}), pl["summary"].get("cg") or {}, []
    kit = m.info.get("kit")
    if raw is None or "trays" not in q and kit is None:
        return out
    from mech3d import aircraft as ac, balsa_mass
    E = balsa_mass.elec(ac.normalize_design(raw), raw)
    box = lambda x, y, z, a, b, c: geo.Bar([(x - a / 2, y, z), (x + a / 2, y, z)], c, b, wide=(0, 1.0, 0), both=False)      # largo, ancho, alto
    X0, up = q["X0"], (0, 0, 100)
    for s in m.sticks if kit is not None and E["motor_g"] else ():      # la hélice de cada motor que pone su familia (góndolas, pilón)
        if getattr(s, "prop", None):
            (x, y, z), r = s.prop, float((kit.d.get("engines") or {}).get("prop_d") or E["prop_mm"]) / 2
            out += [(f"prop_{s.id}{e}", "Hélice", "prop", v3.Rod([(x - 1, sg * y, z), (x + 1, sg * y, z)], r, both=False), (-100, 0, 0)) for e, sg in ((("_R", 1), ("_L", -1)) if s.sols[0].both else (("", 1),))]
    if E["motor_g"] and kit is not None and kit.front == "rear" and (q.get("thrust") or q.get("rear")):
        x, z = q["thrust"] if q.get("thrust") else (q["rear"]["x"], q["rear"]["z"])
        out.append(("motor", "Motor", "motor", v3.Rod([(x, 0, z), (x + 26, 0, z)], min(14.0, float(q["half"](x)) - 1), both=False), (100, 0, 0)))
        out.append(("prop", "Hélice", "prop", v3.Rod([(x + 30, 0, z), (x + 32, 0, z)], float((kit.d.get("motor") or {}).get("prop_d") or E["prop_mm"]) / 2 if kit.t["fw"] else E["prop_mm"] / 2, both=False), (100, 0, 0)))
    elif E["motor_g"] and not any(k.get("que") == "motor" for k in balsa_kit.extra(m, "equipo")):      # (los que no van en el morro ya salen con su familia)
        z = float(q["ztop"](X0) + q["zbot"](X0)) / 2
        r = min(14.0, float(q["half"](X0)) - 1)
        out.append(("motor", "Motor", "motor", v3.Rod([(X0 - 26, 0, z), (X0, 0, z)], r, both=False), (-100, 0, 0)))
        out.append(("prop", "Hélice", "prop", v3.Rod([(X0 - 32, 0, z), (X0 - 30, 0, z)], E["prop_mm"] / 2, both=False), (-100, 0, 0)))
    x, B, t = cg.get("battery_x"), E["batt"], q["t_ply"]
    if x:
        by_, bz_, wy_, hz_ = q["bat_box"](x) if "bat_box" in q else (0.0, None, B["w"], B["h"])      # (por fuera de una plancha: a un lado)
        z = bz_ - hz_ / 2 if bz_ is not None else q["bat_z"](x) if "bat_z" in q else float(q["trays"]["z"](x)) + t + 0.5
        out.append(("battery", "Batería", "motor", box(x, by_, z + hz_ / 2, B["len"], wy_, hz_), up if bz_ is None else (0, 100, 0)))
    for k, v in enumerate(pl["summary"].get("servos") or []):     # todos los servos, donde quedan de verdad: el mismo marco que dibuja la página
        if v["mount"] == "tail":                                # (los de la cola ya salen con ella)
            continue
        F, B = v["frame"], v["frame"]["box"]
        o, u, w = (np.array(F[i], float) for i in ("o", "u", "w"))
        low = -w if v["mount"] == "fuselage" else np.array([0, 0, 1.0])      # (del ala: entra desde abajo)
        out.append((f"servo_{k + 1}", "Servo", "motor", geo.Bar([o, o + w * B["H"]], B["W"], B["L"], wide=u, both=False), tuple(-100 * low)))
    return out


def fold_json(raw):
    """`fold()` ya serializado, con caché por diseño. raw = el diseño CRUDO; si el avión no sale en balsa, ValueError."""
    pl, m = balsa.full(raw)
    if m is None:
        raise ValueError(" ".join([balsa.MSG["no"] + ".", *(w["msg"] for w in pl["support"]["why"])]))
    with _lock:
        if pl["hash"] in _cache:
            _cache.move_to_end(pl["hash"])
            return _cache[pl["hash"]]
    s = json.dumps(fold(pl, m, raw), ensure_ascii=False, separators=(",", ":"))
    with _lock:
        _cache[pl["hash"]] = s
        while len(_cache) > 8:
            _cache.popitem(last=False)
    return s
