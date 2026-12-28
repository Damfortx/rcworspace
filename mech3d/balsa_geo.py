"""BALSA: las clases que comparten todos los módulos `balsa_*` (contrato: docs/avion/specs/balsa_spec.md §2 y §4.2) y las cuentas de polígonos.

Una pieza (`BPart`) es una tabla plana: contorno `out` en mm con la VETA a lo largo de x, agujeros, marcas y las uniones que lleva (`feats`).
Siempre medidas nominales, SIN kerf (el kerf lo pone balsa_laser al escribir). Ejes del avión: X hacia la cola, +Y derecha, Z arriba.
Sólo biblioteca estándar y numpy: corre igual en el navegador (Pyodide).
"""
import json
import math
import os
from types import SimpleNamespace

import numpy as np

from mech3d import aircraft as ac, foam_v3 as v3, foamboard as fb

with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "balsa.json"), encoding="utf-8") as _f:
    DATA = json.load(_f)                                        # la misma tabla que lee la página

MATS = DATA["mats"]
# Reglas de diseño [D]: se afinan aquí cuando alguien corte de verdad. Las que también usa la página están en balsa.json («rules»).
RULES = dict(DATA["rules"], **{
    "g": 9.81, "load_n": 6.0, "load_n_acro": 10.0, "load_safe": 1.5, "cap_mpa": 33.0, "cap_min_mm2": 9.0,
    "rod_mpa": 600.0, "rod_play": 0.2, "rod_skin": 0.5, "rod_cap": 1.75, "arm_ply": 40.0, "arm_birch": 35.0, "tau_ply": 5.0, "tau_birch": 6.0,
    "rib_sep": (50.0, 75.0), "rib_sep_thin": 55.0, "rib_merge": 12.0, "foot_w": 12.0, "foot_h": 8.0, "feet_at": (0.14, 0.58),
    "tab_len": 12.0, "tab_play": 0.2, "cap_play": 0.1, "servo_big": 14.0, "gap_plate": 1.0,
    "cap_gap": 3.0, "te_min": 2.0, "te_skin": 20.0, "cable_d": 10.0, "light_from": 180.0, "light_at": (0.38, 0.55), "light_edge": 6.0,
    "bay_servo": 36.0, "servo_hole": (33.0, 24.0), "servo_hole_s": (24.0, 24.0), "servo_tab": 8.0, "servo_body": 12.5, "servo_body_s": 7.8,
    "ail_gap": 1.0, "ail_end": 1.5, "ail_bevel": 27.0, "ail_rib_h": 3.0, "ail_horn_l": 12.0, "ail_sep": (55.0, 75.0), "bolt_d": 4.3, "bolt_at": 0.85, "bolt_h": 4.0, "clamp_w": 16.0,
    "cradle_at": (0.08, 0.65), "cradle_h": 15.0,
    "sheet_gap": 2.0, "sheet_gap_ply": 3.0, "sheet_margin": 3.0, "min_edge": 1.5, "buy_extra": 1.15,
})
GROUPS = ("rib", "web", "skin", "ctrl", "side", "former", "deck", "tray", "hatch", "htail", "vtail", "gauge", "coupon")
STICK_GROUPS = ("spar", "le", "longeron", "rod")
GLUES = ("blanca", "epoxi", "ciano", "bisagra", "seco")
JOINTS = ("cross", "tab", "notch", "face", "edge", "rod")
MIRROR = np.diag([1.0, -1.0, 1.0, 1.0])                         # lado derecho → izquierdo


# ------------------------------------------------------------------------------------------------------------ grosores
def key(mat, size):
    """Nombre de un grosor en `real` y `coupon`: «balsa1.5», «ply3». `size` es SIEMPRE el de la tabla en mm, también en pulgadas."""
    return f"{mat}{size:g}"


def t_nom(b, size):
    """Grosor nominal (mm) de la plancha «de 3» en las unidades de la persona: 3 en mm, 3,2 (1/8) en pulgadas."""
    return float(DATA["sizes"]["in" if b.get("units") == "in" else "mm"][DATA["sizes"]["mm"].index(size)])


def size_of(b, t):
    """Al revés: 3,2 → 3. Vale para cualquier grosor nominal del sistema de la persona."""
    T = DATA["sizes"]["in" if b.get("units") == "in" else "mm"]
    return DATA["sizes"]["mm"][int(np.argmin([abs(q - t) for q in T]))]


def t_real(b, mat, size):
    """Grosor de verdad: lo medido, o lo que dijo el cupón; si no, el nominal."""
    return float((b.get("t_real") or {}).get(key(mat, size), t_nom(b, size)))


def slot_w(b, mat, t_in, theta=0.0, size=3):
    """Ancho NOMINAL de una ranura en una pieza de `mat` (plancha «de `size`») donde entra otra de grosor real `t_in`, cruzada `theta` grados."""
    th = math.radians(abs(theta))
    s = t_in + MATS[mat].get("hol", 0.0)
    return s if th < 1e-9 else t_in / math.cos(th) + t_real(b, mat, size) * math.tan(th) + MATS[mat].get("hol", 0.0)


# ------------------------------------------------------------------------------------------------------------ polígonos
def arr(P):
    return np.asarray(P, float).reshape(-1, 2)


def area(P):
    """Con signo: positiva si va antihorario."""
    x, y = arr(P).T
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def ccw(P):
    P = arr(P)
    return P if area(P) >= 0 else P[::-1]


def cw(P):
    return ccw(P)[::-1]


def clean(P, tol=0.02, closed=True):
    """Sin puntos repetidos (lados < tol). Los vértices alineados se quedan."""
    out = []
    for p in arr(P):
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > tol:
            out.append(p)
    while closed and len(out) > 3 and math.hypot(*(out[0] - out[-1])) <= tol:
        out.pop()
    return arr(out)


def simplify(P, tol=0.01):
    """Quita los puntos que se apartan menos de `tol` mm de la línea abierta P (Douglas-Peucker). Los extremos se quedan."""
    P = arr(P)
    keep = np.zeros(len(P), bool)
    keep[[0, -1]] = True
    todo = [(0, len(P) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        d = P[j] - P[i]
        Q = P[i + 1:j] - P[i]
        t = np.clip(Q @ d / max(float(d @ d), 1e-12), 0, 1)
        r = np.hypot(*(Q - t[:, None] * d).T)
        k = int(np.argmax(r))
        if r[k] > tol:
            keep[i + 1 + k] = True
            todo += [(i, i + 1 + k), (i + 1 + k, j)]
    return P[keep]


def tidy(P, least=0.06):
    """Contorno cerrado sin lados de menos de `least` mm: de los dos extremos de un lado corto se quita el que menos cambia el dibujo."""
    P = clean(P)
    while len(P) > 4:
        L = np.hypot(*(np.roll(P, -1, 0) - P).T)
        i = int(np.argmin(L))
        if L[i] >= least:
            break
        n = len(P)

        def off_line(k):
            a, b, q = P[k - 1], P[(k + 1) % n], P[k]
            d = b - a
            return abs(d[0] * (q - a)[1] - d[1] * (q - a)[0]) / max(math.hypot(*d), 1e-9)
        P = np.delete(P, min((i, (i + 1) % n), key=off_line), axis=0)
    return P


def rect(x0, y0, x1, y1):
    return np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)


def circle(cx, cy, r, n=None):
    n = n or max(16, int(math.ceil(math.pi / math.acos(max(1 - 0.03 / r, 0.0)))))       # error de cuerda ≤ 0,03 mm
    a = 2 * np.pi * np.arange(n) / n
    return np.c_[cx + r * np.cos(a), cy + r * np.sin(a)]


def oval(cx, cy, w, h, n=12):
    """Ojal vertical: ancho w, alto h ≥ w."""
    r, k = w / 2, max(h - w, 0.0) / 2
    a = np.linspace(0, np.pi, n)
    return np.vstack([np.c_[cx + r * np.cos(a), cy + k + r * np.sin(a)], np.c_[cx - r * np.cos(a), cy - k - r * np.sin(a)]])


def split_poly(P, line):
    """Corta el polígono P por la quebrada `line`, que lo cruza justo dos veces. Devuelve los dos trozos [izquierda de la línea, derecha]."""
    P, L = ccw(P), arr(line)
    hits = []
    n = len(P)
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        for k in range(len(L) - 1):
            c, d = L[k], L[k + 1]
            r, s = b - a, d - c
            den = r[0] * s[1] - r[1] * s[0]
            if abs(den) < 1e-12:
                continue
            t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
            u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
            if 0 <= t < 1 and 0 <= u < 1:
                hits.append((k + u, i + t, a + t * r))
    if len(hits) != 2:
        raise ValueError(f"la línea de corte cruza la pieza {len(hits)} veces")
    (k0, i0, p0), (k1, i1, p1) = sorted(hits, key=lambda q: q[0])
    mid = [L[k] for k in range(int(math.floor(k0)) + 1, int(math.ceil(k1)))]

    def walk(i, j):                                             # vértices de P entre las posiciones i → j, en antihorario
        out, k = [], int(math.floor(i)) + 1
        end = j if j > i else j + n
        while k <= end:
            out.append(P[k % n])
            k += 1
        return out
    A = [p0, *mid, p1, *walk(i1, i0)]                            # recorre la línea hacia delante: el trozo queda a su izquierda
    B = [p1, *mid[::-1], p0, *walk(i0, i1)]
    return [clean(A), clean(B)]


def inside(Q, P):
    """¿Qué puntos Q (n, 2) caen dentro del polígono P?"""
    return fb._pip_many(arr(Q), arr(P))


def length(P, closed=False):
    P = arr(P)
    if closed:
        P = np.vstack([P, P[:1]])
    return float(np.hypot(*np.diff(P, axis=0).T).sum())


# ------------------------------------------------------------------------------------------------------------ 3D
def frame(O, U, V):
    """Matriz 4×4 local (u, v, w) → avión: origen y ejes; w = U × V (hacia donde crece el grosor)."""
    O, U, V = (np.asarray(q, float) for q in (O, U, V))
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = U, V, np.cross(U, V), O
    return M


def flat(M):
    return v3.Flat(M[:3, 3], M[:3, 0], M[:3, 1], M[:3, 2])


def at(M, P):
    """Puntos locales (n, 3) → avión."""
    return np.asarray(P, float) @ M[:3, :3].T + M[:3, 3]


class Shell:
    """Chapa curva: rejilla de estaciones × puntos con grosor. A = cara de fuera, B = cara de dentro, las dos (estaciones, puntos, 3) en el avión."""

    def __init__(self, A, B, both=True, group=None):
        self.A, self.B, self.both, self.group = np.asarray(A, float), np.asarray(B, float), both, group

    def mesh(self):
        n, m = self.A.shape[:2]
        ring = 2 * m
        V = np.vstack([np.vstack([self.A[i], self.B[i][::-1]]) for i in range(n)])
        T, E = [], []
        for i in range(n - 1):
            a, b = i * ring, (i + 1) * ring
            for k in range(ring):
                q = (k + 1) % ring
                T += [(a + k, b + k, b + q), (a + k, b + q, a + q)]
            for R in (self.A, self.B):
                E += [np.r_[R[i][k], R[i + 1][k]] for k in (0, m - 1)]
        for i, turn in ((0, False), (n - 1, True)):
            a = i * ring
            for k in range(m - 1):
                q = (a + k, a + k + 1, a + ring - 2 - k, a + ring - 1 - k)
                T += [(q[0], q[2], q[1]), (q[0], q[3], q[2])] if turn else [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
            for R in (self.A, self.B):
                E += [np.r_[R[i][k], R[i][k + 1]] for k in range(m - 1)]
            E += [np.r_[self.A[i][k], self.B[i][k]] for k in (0, m - 1)]
        T = np.array(T)
        c = V.mean(0)
        if np.einsum("ij,ij->i", V[T[:, 0]] - c, np.cross(V[T[:, 1]] - c, V[T[:, 2]] - c)).sum() < 0:      # caras siempre hacia fuera
            T = T[:, ::-1]
        return V, T, np.array(E)

    def sample(self, step=6.0, e=0.0):
        return np.vstack([(self.A + (self.B - self.A) * f).reshape(-1, 3) for f in (0.0, 0.5, 1.0)])


class Bar:
    """Listón de sección a (alto) × b (ancho) por los puntos P; `wide` = hacia dónde va el ancho. P es el eje del listón."""

    def __init__(self, P, a, b, wide=(1.0, 0, 0), both=True, group=None):
        self.P, self.a, self.b, self.wide, self.both, self.group = np.asarray(P, float).reshape(-1, 3), float(a), float(b), np.asarray(wide, float), both, group

    def mesh(self):
        V, T, E = [], [], []
        D = np.gradient(self.P, axis=0) if len(self.P) > 1 else np.zeros_like(self.P)
        for p, d in zip(self.P, D):
            d = d / max(np.linalg.norm(d), 1e-9)
            w = self.wide - d * (self.wide @ d)
            w /= max(np.linalg.norm(w), 1e-9)
            h = np.cross(d, w)
            V += [p + sx * w * self.b / 2 + sz * h * self.a / 2 for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        n = len(self.P)
        for i in range(n - 1):
            a, b = 4 * i, 4 * i + 4
            for k in range(4):
                q = (k + 1) % 4
                T += [(a + k, b + q, b + k), (a + k, a + q, b + q)]
                E.append(np.r_[V[a + k], V[b + k]])
        z = 4 * (n - 1)
        T += [(0, 2, 1), (0, 3, 2), (z, z + 1, z + 2), (z, z + 2, z + 3)]
        for a in (0, z):
            E += [np.r_[V[a + k], V[a + (k + 1) % 4]] for k in range(4)]
        return np.array(V), np.array(T), np.array(E)


# ------------------------------------------------------------------------------------------------------------ piezas, listones y modelo
class Feat:
    """Dónde encaja una pieza con otra. `pts` = la ranura, lengüeta, muesca o agujero, en el plano de la pieza (nominal). `w` = ancho; `depth` = fondo."""
    KINDS = ("slot", "tab", "notch", "hole", "face", "edge")     # face y edge: zonas de pegado (cara o canto), sin corte

    def __init__(self, fid, kind, pts, w=0.0, depth=0.0, mate="", joint=""):
        self.id, self.kind, self.pts, self.w, self.depth, self.mate, self.joint = fid, kind, arr(pts), float(w), float(depth), mate, joint


class BPart:
    """Pieza de tabla. Contrato de §4.2: `out` antihorario con la veta en x; `holes` horarios; `marks` se graban; `refs` nunca van al láser."""

    def __init__(self, pid, name, group, mat, size, b, out=None, holes=(), qty=1, mirror=False, name_mirror=None, where="", how="",
                 split="no", grain="strict"):
        """size = plancha «de N» (1, 1.5, 2, 3, 4 o 5: la tabla en mm). `t` y `tr` salen de ahí y de `b` (balsa_params)."""
        self.id, self.name, self.group, self.mat, self.size = pid, name, group, mat, size
        self.name_mirror = name_mirror or name
        self.t, self.tr = t_nom(b, size), t_real(b, mat, size)   # grosor nominal (peso) y real (encajes y 3D)
        self.qty, self.mirror, self.where, self.how = int(qty), bool(mirror), where, how
        self.split, self.grain = split, grain if mat != "balsa" else "strict"
        self.num = None                                         # lo pone balsa.build()
        self.out = ccw(clean(out)) if out is not None else np.zeros((0, 2))
        self.holes = [cw(clean(h)) for h in holes]
        self.marks, self.refs, self.feats, self.pieces = [], [], [], []
        self.notes = []                                         # [(punto, otra pieza)]: su número, grabado junto a la línea donde va
        self.place, self.frames, self.extra = [], [], []
        self.final = None                                       # contorno ya montado, si cambia: costillas y alma sin sus pies. `out` es lo que se corta
        self.cut_ok = None                                      # tramos (u0, u1) por donde se deja partir (alma); None = por donde sea
        self.sheets = []                                        # planchas donde cae (lo rellena layout)
        self.pre, self.stage, self.peso = "", None, None        # ala a la que pertenece (balsa_kit.PRE) · paso del armado, si no es el de su nombre · «Ala», «Cuerpo» o «Cola» en el peso, si no es el de su grupo

    # --- dibujo
    def hole(self, P):
        self.holes.append(cw(clean(P)))
        return self.holes[-1]

    def mark(self, P, closed=False):
        self.marks.append((arr(P), bool(closed)))

    def ref(self, P, closed=False):
        self.refs.append((arr(P), bool(closed)))

    def feat(self, *a, **k):
        self.feats.append(Feat(*a, **k))
        return self.feats[-1]

    def get(self, fid):
        return next(f for f in self.feats if f.id == fid)

    # --- medidas
    def area(self):
        return abs(area(self.out)) - sum(abs(area(h)) for h in self.holes)

    def mass(self):
        """g de UNA copia: área × grosor nominal × densidad."""
        return self.area() * self.t * MATS[self.mat]["rho"] * 1e-6

    def bbox(self):
        return self.out.min(0), self.out.max(0)

    # --- 3D
    def put(self, M, both=None):
        """Pieza plana en el avión. both (por defecto, si lleva espejo): también a la izquierda. En `place` queda («R», M) y («L», espejo·M), o («», M)."""
        both = self.mirror if both is None else both
        M = np.asarray(M, float)
        self.place += [("R", M), ("L", MIRROR @ M)] if both else [("", M)]
        self.frames.append((flat(M), both))
        return self

    def bend(self, m, both=None):
        """Pieza curvada (foam_v3.Bent): sin matriz, así que no sale en `place`."""
        self.frames.append((m, self.mirror if both is None else both))
        return self

    @property
    def sols(self):
        """Sólidos en el avión terminado (sin pies), siempre con el contorno y los agujeros de ahora mismo."""
        return self.solids()

    def solids(self, feet=False):
        """feet = como sale de la plancha, con los pies de apoyo puestos."""
        P = self.out if feet or self.final is None else self.final
        return [v3.Sol([P, *self.holes], m, 0.0, self.tr, both) for m, both in self.frames] + list(self.extra)


class Stick:
    """Listón o varilla que se compra: sección [alto, ancho] o diámetro `d`; `P` = su eje en el avión (lado derecho si both)."""

    def __init__(self, sid, name, mat, P, sec=None, d=None, length=None, qty=1, both=False, group="spar", where="", wide=(1.0, 0, 0), shape=None, d_in=0.0):
        """shape = sólidos para la vista 3D cuando ya lijado no es un prisma (borde de ataque). d_in = hueco, si es un tubo."""
        self.pre, self.stage, self.peso, self.d_in = "", None, None, float(d_in)
        self.id, self.name, self.mat, self.sec, self.d, self.group, self.where = sid, name, mat, sec, d, group, where
        self.P = np.asarray(P, float).reshape(-1, 3)
        self.length = float(length if length is not None else np.linalg.norm(np.diff(self.P, axis=0), axis=1).sum())
        self.qty, self.both, self.wide, self.shape = int(qty), bool(both), wide, shape

    def mass(self):
        """g de UNA unidad."""
        A = math.pi / 4 * (self.d ** 2 - self.d_in ** 2) if self.d else self.sec[0] * self.sec[1]
        return A * self.length * MATS[self.mat]["rho"] * 1e-6

    @property
    def sols(self):
        if self.shape:
            return list(self.shape)
        return [v3.Rod(self.P, self.d / 2, self.both) if self.d else Bar(self.P, self.sec[0], self.sec[1], self.wide, self.both)]


class Bulk(Stick):
    """Algo que no sale de una plancha ni es un listón: un bloque de balsa que se talla, un conducto de lámina enrollada, una turbina, una rueda. Se ve en 3D, pesa y
    se compra (`buy` = la línea de la lista; None = no se compra). `shape` = sus sólidos (geo.Shell, foam_v3.Rod…); at = su centro en el avión."""

    def __init__(self, bid, name, mat, shape, g, at, buy=None, qty=1, both=False, group="bulk", where=""):
        super().__init__(bid, name, mat, [at, at], sec=[0.0, 0.0], length=0.0, qty=qty, both=both, group=group, where=where, shape=shape)
        self.g, self.buy = float(g), buy

    def mass(self):
        return self.g


class Model:
    def __init__(self, parts=(), sticks=(), joints=(), info=None, warns=None):
        self.parts, self.sticks, self.joints = list(parts), list(sticks), list(joints)
        self.info, self.warns = info if info is not None else {}, warns if warns is not None else []

    def add(self, name, res):
        """Suma lo que devuelve un `build()`: (parts, sticks, joints, info). Devuelve info."""
        P, S, J, info = res
        self.parts += P
        self.sticks += S
        self.joints += J
        self.info[name] = info
        return info

    def part(self, pid):
        return next(p for p in self.parts if p.id == pid)


def joint(a, fa, b, fb_, kind="cross", glue="blanca", theta=0.0):
    """Une dos piezas por sus dos `Feat` ya creados y rellena `mate` y `joint` en los dos. a, b = BPart (b puede ser Stick, con fb_ = None)."""
    jid = f"{a.id}.{fa.id}+{b.id}" + (f".{fb_.id}" if fb_ is not None else "")
    fa.mate, fa.joint = b.id, jid
    if fb_ is not None:
        fb_.mate, fb_.joint = a.id, jid
    return {"id": jid, "kind": kind, "a": {"part": a.id, "feat": fa.id}, "b": {"part": b.id, "feat": fb_.id if fb_ is not None else ""},
            "theta": round(float(theta), 2), "glue": glue}


# ------------------------------------------------------------------------------------------------------------ salida (§4.3)
def _pts(P, nd=3):
    return np.round(arr(P), nd).tolist()


def color(p):
    """Grupo de color de la vista 3D (FOAM_COLORS de foam3d.js)."""
    if isinstance(p, Stick):
        return "b_rod" if p.mat in ("carbon", "tube", "steel") else "b_pine" if p.mat == "pine" else "b_balsa"
    return {"skin": "b_skin", "ctrl": "b_ctrl"}.get(p.group) or "b_" + p.mat


def tip(p):
    """Globo de la vista 3D: «Costilla 4 — balsa de 2 mm» (el número lo pone la página)."""
    if isinstance(p, Bulk):
        return p.name
    if isinstance(p, Stick):
        return f"{p.name} — {MATS[p.mat]['name'].lower()} de {num(p.d) + ' mm' if p.d else num(p.sec[0]) + ' × ' + num(p.sec[1]) + ' mm'}"
    return f"{p.name} — {MATS[p.mat]['name'].lower()} de {num(p.t)} mm"


def num(v):
    return f"{v:g}".replace(".", ",")


def model3d(m):
    """[{id, part, num, name, group, mesh, e, kind, mat, tip}] para foam3d.js. `group` es el color (b_…); `kind`, el grupo de la pieza."""
    src = {p.id: p for p in [*m.parts, *m.sticks]}
    ps = [SimpleNamespace(id=p.id, name=p.name, name_mirror=getattr(p, "name_mirror", p.name), group=color(p), num=getattr(p, "num", None), sols=p.sols)
          for p in src.values() if p.sols and p.group not in ("gauge", "coupon")]
    out = v3._model3d(ps, [])
    for q in out:
        p = src[q["part"]]
        q.update(kind=p.group, mat=p.mat, tip=tip(p))
    return out


def part_json(p):
    lo, hi = p.bbox()
    return {"id": p.id, "num": p.num, "name": p.name, "name_mirror": p.name_mirror, "group": p.group, "mat": p.mat, "t": p.t, "t_real": round(p.tr, 3), "grain": "x",
            "outline": _pts(p.out), "holes": [_pts(h) for h in p.holes], "engrave": [{"pts": _pts(q), "closed": c} for q, c in p.marks],
            "refs": [{"pts": _pts(q), "closed": c} for q, c in p.refs], "qty": p.qty, "mirror": p.mirror,
            "size": [round(float(hi[0] - lo[0]), 1), round(float(hi[1] - lo[1]), 1)], "mass_g": round(p.mass(), 2),
            "feats": [{"id": f.id, "kind": f.kind, "w": round(f.w, 3), "depth": round(f.depth, 3), "mate": f.mate, "joint": f.joint, "pts": _pts(f.pts)} for f in p.feats],
            "joints": sorted({f.joint for f in p.feats if f.joint}), "pieces": [k[0] for k in p.pieces], "sheets": sorted(set(p.sheets)),
            "where": p.where, "how": p.how}


def stick_json(s):
    return {"id": s.id, "name": s.name, "mat": s.mat, "sec": list(s.sec) if s.sec else None, "d": s.d, "length": round(s.length, 1), "qty": s.qty,
            "group": s.group, "mass_g": round(s.mass(), 2), "where": s.where}


NOTE = 3.0                                                      # alto (mm) de esos números


def clear_marks(p, near=0.05):
    """Las marcas de la pieza sin los trozos que van justo encima (a menos de `near` mm) de un borde o de un agujero."""
    A = np.vstack([p.out, *p.holes])
    e = np.vstack([np.roll(q, -1, 0) - q for q in (p.out, *p.holes)])
    L = np.hypot(*e.T)
    A, e, L = A[L > 1e-9], e[L > 1e-9] / L[L > 1e-9][:, None], L[L > 1e-9]
    out = []
    for P, closed in p.marks:
        Q = np.vstack([P, P[:1]]) if closed else P
        runs, cur, cut = [], [Q[0]], False
        for a, c in zip(Q[:-1], Q[1:]):
            q = np.stack([a - A, c - A])
            off = np.abs(q[..., 0] * e[:, 1] - q[..., 1] * e[:, 0]).max(0)
            s = np.sort((q * e).sum(-1), axis=0)
            if ((off < near) & (np.minimum(s[1], L) - np.maximum(s[0], 0) > 0.02)).any():
                cut = True
                runs.append(cur)
                cur = [c]
            else:
                cur.append(c)
        runs.append(cur)
        out += [(arr(r), False) for r in runs if len(r) > 1] if cut else [(P, closed)]
    return out


def notes(p, out):
    """[(punto, texto, media caja)] de los números de `p.notes` que caen enteros en el trozo `out`, a más de 1 mm del borde."""
    res = []
    for q, o in p.notes:
        txt = str(o.num)
        h = np.array([NOTE * (0.85 * len(txt) - 0.25), NOTE]) / 2
        if inside(rect(*(q - h - 1), *(q + h + 1)), out).all():
            res.append((np.asarray(q, float), txt, h))
    return res


def sheet_part(p, x, y, rotation=0, piece="", copy=1, left=False, label=None, size=4.0, text=None):
    """Una copia puesta en la plancha: (x, y) = esquina inferior izquierda de su caja, después de girar y hacer espejo. `label` = punto (en la pieza) del número."""
    out, holes, marks = next((q[1:] for q in p.pieces if q[0] == piece), None) if piece else (p.out, p.holes, p.marks)
    a = math.radians(rotation)
    R = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])

    def turn(P):
        P = arr(P) * ((1, -1) if left else (1, 1))               # el espejo no cambia la veta: sigue en x
        return P @ R
    lo = turn(out).min(0)
    put = lambda P: turn(P) - lo + (x, y)
    fix = lambda P, up: put(P) if (area(put(P)) > 0) == up else put(P)[::-1]
    paths = [{"type": "cut", "closed": True, "pts": _pts(fix(out, True))}]
    paths += [{"type": "cut", "closed": True, "hole": True, "pts": _pts(fix(h, False))} for h in holes]
    paths += [{"type": "engrave", "closed": bool(c), "pts": _pts(put(q))} for q, c in marks]
    if not piece:
        paths += [{"type": "ref", "closed": bool(c), "pts": _pts(put(q))} for q, c in p.refs]
    paths += [{"type": "text", "role": "note", "closed": False, "pts": _pts(put([q])), "text": t, "size": NOTE} for q, t, _ in notes(p, out)]
    if label is not None:
        paths.append({"type": "text", "role": "num", "closed": False, "pts": _pts(put([label])), "text": text or f"{p.num}{piece}" + (("L" if left else "R") if p.mirror else ""), "size": size})
    P = arr(paths[0]["pts"])
    return {"id": p.id, "num": p.num, "piece": piece, "name": p.name_mirror if left else p.name, "qty": p.qty, "mirror": bool(left), "copy": copy, "group": p.group, "rotation": rotation,
            "paths": paths, "bbox": [np.round(P.min(0), 3).tolist(), np.round(P.max(0), 3).tolist()],
            "area_mm2": round(abs(area(P)) - sum(abs(area(q["pts"])) for q in paths if q.get("hole")), 1)}
