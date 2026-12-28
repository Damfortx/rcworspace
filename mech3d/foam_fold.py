"""Taller de doblado del foamboard: `POST /api/plane/foam/fold` (contrato: docs/avion/specs/foam_fold_spec.md, §2).

No dibuja piezas nuevas: vuelve a construir las MISMAS de los planos (mech3d/foamboard.py y mech3d/foam_v3.py) y de sus trazos (marcas, tiras,
biseles, cortes) saca las caras rígidas y las líneas de doblez; de sus sólidos y de las fórmulas del ala saca dónde va cada una en el avión.

Plano local de una pieza = el del plano 2D, en mm. La cara dibujada (la que se corta y se marca) es la de ARRIBA, w = grosor; el papel que queda
entero en un pliegue es el de abajo, w = 0: por ahí pasa el eje de cada bisagra. Girar con ángulo positivo sobre p→q sube lo que queda a su izquierda,
o sea, cierra el corte. Si el corte se cierra, la espuma de las dos caras chocaría en la esquina: `miter` dice cuántos grados hay que biselar cada
canto (medio ángulo). Una pieza de verdad no se puede reflejar: la copia que en la plancha está en espejo es la que va al avión con matriz reflejada.
"""
import hashlib, json, math, re, sys, threading
from collections import OrderedDict

import numpy as np

from mech3d import aircraft as ac, foam_fold_wings as fold_w, foam_twin as ft, foam_wing as fw, foamboard as fb, foam_v3 as v3

STIFF = 8.0                    # mm por radián: cuánto cuesta apartar un ángulo del de la sección al ajustar la lámina
PAPER = 0.3                    # grosor con el que se dibuja el papel suelto (tira del borde de ataque, solapas)
TOL_CURVE = 0.45               # flecha máxima (mm) de una franja plana respecto de la curva
TOUCH = 1.45                   # distancia máxima (mm) entre las dos partes de una unión
YM = np.diag([1.0, -1.0, 1.0, 1.0])
_ME = sys.modules[__name__]

_cache, _lock = OrderedDict(), threading.Lock()


# ------------------------------------------------------------------------------------------------------------ polígonos
def _arr(P):
    return np.asarray(P, float).reshape(-1, 2)


def _tidy(P, e=0.004):
    P = _arr(P)
    k = np.hypot(*(P - np.roll(P, 1, 0)).T) > e
    return P[k] if k.sum() >= 3 else P[:0]


def _bdist(Q, P):
    """Distancia de los puntos Q al borde del polígono P."""
    return ac._seg_dist(_arr(Q), _arr(P), np.roll(_arr(P), -1, 0))


def split_line(C, a, b):
    """Corta un polígono con agujeros C = [fuera, agujero…] por la recta a→b. → (trozos a la izquierda, trozos a la derecha)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u = (b - a) / np.hypot(*(b - a))
    n = np.array([-u[1], u[0]])
    X, arcs, whole = [], ([], []), ([], [])
    for i, P in enumerate(C):
        P = _arr(P)
        s = (P - a) @ n
        s = np.where(np.abs(s) < 2e-3, 2e-3, s)
        pos = s > 0
        if pos.all() or not pos.any():
            whole[0 if pos[0] else 1].append((i, P))
            continue
        m = len(P)
        k0 = next(k for k in range(m) if pos[k] != pos[k - 1])
        cur, side, kin = [], pos[k0], None
        for j in range(m + 1):
            k = (k0 + j) % m
            if pos[k] != pos[k - 1]:
                q = P[k - 1] + (P[k] - P[k - 1]) * s[k - 1] / (s[k - 1] - s[k])
                if j < m:
                    X.append(float((q - a) @ u))
                    idx = len(X) - 1
                else:
                    idx = first
                if j == 0:
                    first = idx
                else:
                    arcs[0 if side else 1].append((kin, idx, [pin] + cur + [q]))
                kin, pin, cur, side = idx, q, [], pos[k]
            if j < m:
                cur.append(P[k])
    order = np.argsort(X)
    mate = {}
    for i in range(0, len(order) - 1, 2):
        mate[int(order[i])], mate[int(order[i + 1])] = int(order[i + 1]), int(order[i])
    out = ([], [])
    for sd in (0, 1):
        start = {k: (e, pts) for k, e, pts in arcs[sd]}
        while start:
            k = next(iter(start))
            loop = []
            while k in start:
                e, pts = start.pop(k)
                loop += pts
                k = mate[e]
            P = _tidy(loop)
            if len(P) >= 3 and abs(fb._area(P)) > 0.1:
                out[sd].append([P])
        for i, P in whole[sd]:
            if i == 0:
                out[sd].append([P])
        for i, P in whole[sd]:
            if i:
                q = P.mean(0)[None]
                h = next((c for c in out[sd] if fb._pip_many(q, c[0])[0]), None) or (out[sd][0] if out[sd] else None)
                if h is not None:
                    h.append(P)
    return out


def split_path(C, path):
    """Corta C por un camino abierto cuyos extremos están en el borde de fuera. → [trozo a la izquierda, trozo a la derecha] o None."""
    P, W = _arr(C[0]), [np.asarray(q, float) for q in path]
    A, B = P, np.roll(P, -1, 0)
    at = []
    for q in (W[0], W[-1]):
        d = B - A
        k = np.clip(((q - A) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        r = np.hypot(*(A + d * k[:, None] - q).T)
        i = int(np.argmin(r))
        if r[i] > 1.2:
            return None
        at.append((i + k[i], A[i] + d[i] * k[i]))
    (sa, qa), (sb, qb) = at
    W = [qa] + W[1:-1] + [qb]
    m = len(P)

    def ring(s0, s1):                                        # vértices del borde de s0 a s1, hacia delante
        out, k = [], int(math.floor(s0)) + 1
        end = s1 if s1 > s0 else s1 + m
        while k < end - 1e-9:
            out.append(P[k % m])
            k += 1
        return out
    L, R = _tidy(W + ring(sb, sa)), _tidy(W[::-1] + ring(sa, sb))
    if len(L) < 3 or len(R) < 3 or abs(fb._area(L)) < 2 or abs(fb._area(R)) < 2:
        return None
    out = [[L], [R]]
    for h in C[1:]:
        out[0 if fb._pip_many(_arr(h).mean(0)[None], L)[0] else 1].append(h)
    return out


def _inner(P):
    """Un punto bien dentro del polígono."""
    P = _arr(P)
    lo, hi = P.min(0), P.max(0)
    g = np.stack(np.meshgrid(np.linspace(lo[0], hi[0], 17)[1:-1], np.linspace(lo[1], hi[1], 17)[1:-1]), -1).reshape(-1, 2)
    g = g[fb._pip_many(g, P)]
    return g[int(np.argmax(_bdist(g, P)))] if len(g) else P.mean(0)


def _on_line_z(P, x):
    """Tramos [(z0, z1)…] del polígono P = [(x, z)…] sobre la vertical de x."""
    A, B = _arr(P), np.roll(_arr(P), -1, 0)
    k = (A[:, 0] - x) * (B[:, 0] - x) < 0
    z = np.sort(A[k, 1] + (B[k, 1] - A[k, 1]) * (x - A[k, 0]) / (B[k, 0] - A[k, 0]))
    return list(zip(z[::2], z[1::2])) or [(float(A[:, 1].min()), float(A[:, 1].max()))]


def _on_line(P, a, b, e=0.02):
    """Tramos [(t0, t1)…] del borde de P que van sobre la recta a→b (en mm desde a)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u = (b - a) / np.hypot(*(b - a))
    n = np.array([-u[1], u[0]])
    P = _arr(P)
    s, t = np.abs((P - a) @ n), (P - a) @ u
    j = np.roll(np.arange(len(P)), -1)
    k = (s < e) & (s[j] < e) & (np.abs(t - t[j]) > 0.05)
    return [(min(x, y), max(x, y)) for x, y in zip(t[k], t[j][k])]


# ------------------------------------------------------------------------------------------------------------ giros
def rot(p, q, w, deg):
    """Matriz 4×4 del giro de `deg` grados (mano derecha) sobre el eje p→q a la altura w."""
    o = np.array([p[0], p[1], w], float)
    d = np.array([q[0] - p[0], q[1] - p[1], 0.0])
    d /= np.linalg.norm(d)
    a = math.radians(deg)
    K = np.array([[0, -d[2], d[1]], [d[2], 0, -d[0]], [-d[1], d[0], 0]])
    R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, o - R @ o
    return T


def facet_mats(piece, f=1.0):
    """{cara: matriz en el plano local} con todos los pliegues a la fracción f."""
    T, H = {piece["root"]: np.eye(4)}, list(piece["hinges"])
    while H:
        rest = []
        for h in H:
            if h["a"] in T:
                T[h["b"]] = T[h["a"]] @ rot(h["p"], h["q"], h["w"], h["angle"] * f)
            else:
                rest.append(h)
        if len(rest) == len(H):
            raise ValueError(f"pliegues sin raíz en {piece['id']}")
        H = rest
    return T


def _kabsch(P, Q):
    """Movimiento propio (sin reflejar) que lleva P a Q por mínimos cuadrados."""
    a, b = P.mean(0), Q.mean(0)
    U, _, Vt = np.linalg.svd((P - a).T @ (Q - b))
    R = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0]) @ U.T
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, b - R @ a
    return M


# ------------------------------------------------------------------------------------------------------------ pieza que se dobla en franjas
class Chain:
    """Pieza partida en franjas por líneas (de menor a mayor «lado izquierdo»). Cada línea = {a, b, ang, kind, order, how, gap}."""

    def __init__(self, C, lines, root):
        self.lines, self.root = lines, root
        rest, self.strips = [C], []
        for ln in lines:
            nxt, here = [], []
            for c in rest:
                L, R = split_line(c, ln["a"], ln["b"])
                nxt += L
                here += R
            self.strips.append(here)
            rest = nxt
        self.strips.append(rest)

    def mats(self):
        """Matriz de cada franja respecto de la raíz."""
        n, r = len(self.strips), self.root
        T = [np.eye(4) for _ in range(n)]
        for i in range(r + 1, n):
            ln = self.lines[i - 1]
            T[i] = T[i - 1] @ rot(ln["a"], ln["b"], 0.0, ln["ang"])
        for i in range(r - 1, -1, -1):
            ln = self.lines[i]
            T[i] = T[i + 1] @ rot(ln["a"], ln["b"], 0.0, -ln["ang"])
        return T

    def fit(self, corr, free=None, it=8, M=None, base=None, stiff=STIFF):
        """Ajusta la colocación y los ángulos (todos, o los de `free`) a los puntos corr = [(franja, local (n, 3), mundo (n, 3))].
        M y base = colocación de la que se parte y ángulos de los que no hay que alejarse (si no, los de ahora). → (M propia, error máximo)."""
        if M is None:
            own = [c for c in corr if c[0] == self.root]
            M = _kabsch(np.vstack([c[1] for c in own]), np.vstack([c[2] for c in own]))
        F = [i for i in range(len(self.lines)) if free is None or i in free]
        idx = np.concatenate([np.full(len(c[1]), c[0]) for c in corr])
        P, Q = np.vstack([c[1] for c in corr]), np.vstack([c[2] for c in corr])
        P1 = np.c_[P, np.ones(len(P))]
        ww = np.repeat(np.concatenate([np.full(len(c[1]), 1.0) if len(c) < 4 else c[3] for c in corr]), 3)
        th0 = [math.radians(self.lines[i]["ang"] if base is None else base[i]) for i in F]
        err = 0.0
        for k in range(it + 1):
            W = [M @ T for T in self.mats()]
            X = np.einsum("nij,nj->ni", np.array(W)[idx], P1)[:, :3]
            E = Q - X
            err = float(np.sqrt((E ** 2).sum(1)).max())
            if k == it:
                break
            c = X.mean(0)
            J = [np.broadcast_to(e, X.shape) for e in np.eye(3)] + [np.cross(e, X - c) for e in np.eye(3)]
            for i in F:
                ln = self.lines[i]
                p, q = ((W[i] @ [*z, 0.0, 1.0])[:3] for z in (ln["a"], ln["b"]))
                d = (q - p) / np.linalg.norm(q - p)
                v = np.cross(d, X - p)
                J.append(np.where((idx > i)[:, None], v, 0.0) if i >= self.root else np.where((idx <= i)[:, None], -v, 0.0))
            A = np.stack([j.ravel() for j in J], 1)
            A = A * ww[:, None]
            reg = np.zeros((len(F), A.shape[1]))             # los ángulos no se van lejos de los de la sección si no hace falta
            reg[np.arange(len(F)), 6 + np.arange(len(F))] = stiff
            dv = np.array([math.radians(self.lines[i]["ang"]) - a for i, a in zip(F, th0)])
            x = np.linalg.lstsq(np.vstack([A, reg]), np.r_[E.ravel() * ww, -stiff * dv], rcond=None)[0]
            r = x[3:6]
            th = np.linalg.norm(r)
            D = np.eye(4)
            if th > 1e-12:
                n = r / th
                K = np.array([[0, -n[2], n[1]], [n[2], 0, -n[0]], [-n[1], n[0], 0]])
                D[:3, :3] = np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K
            D[:3, 3] = c - D[:3, :3] @ c + x[:3]
            M = D @ M
            for i, a in zip(F, x[6:]):
                self.lines[i]["ang"] += math.degrees(a)
            if np.abs(x).max() < 1e-6:
                it = k
                break
        return M, err


HOW = {
    "score90": "Corta hasta el papel de abajo, corta en diagonal (45°) el borde de la espuma a los dos lados del corte y dobla {a}° hasta que los dos biseles se junten. El papel de abajo queda por fuera.",
    "open": "Corta hasta el papel de abajo y dobla {a}°: el corte se abre.",
    "close": "Corta hasta el papel de abajo y dobla {a}° hacia el corte: la espuma cede un poco.",
    "curve": "Sin marca en el plano: aquí la pieza sólo se curva ({a}°). El doblez se reparte en franjas para poder dibujarlo.",
    "le1": "Quita la espuma de la tira rayada (deja el papel de abajo) y sube el papel {a}°: es el borde de ataque.",
    "le2": "Pasa la cara de arriba (extradós) por encima del larguero ({a}°) hasta que apoye.",
    "flap": "Solapa: quita la espuma y deja sólo el papel; dobla {a}° y pégala por fuera de la primera cara (corta también en diagonal, a 45°, el borde de esa cara).",
    "hinge": "Bisagra del mando: corta la espuma en diagonal (45°) por la línea roja, sin tocar el papel de abajo, y mueve el mando arriba y abajo.",
    "hinge_up": "Bisagra del mando: antes de curvar la pieza, corta la espuma en V (45°) por la línea roja, sin tocar el papel de fuera. Ese papel, con una cinta por arriba, es la bisagra.",
}


def _how(key, ang):
    return HOW[key].format(a=f"{abs(ang):.0f}" if abs(ang) >= 1 else f"{abs(ang):.1f}")


def _line(a, b, ang, kind="score", order=1, how=None, gap=0.0):
    return {"a": np.asarray(a, float), "b": np.asarray(b, float), "ang": float(ang), "kind": kind, "order": order, "how": how, "gap": gap}


class Piece:
    """Pieza lista para el JSON: caras, bisagras, tiras, copias."""

    def __init__(self, p, t):
        self.p, self.t, self.id = p, t, p.id
        self.facets, self.hinges, self.strips, self.places = [], [], [], []
        self.root, self.err, self.notes, self.ctrl = None, 0.0, [], set()
        self.selfj = []                                      # uniones de la pieza consigo misma: (kind, qué, cara a, pts a, cara b, pts b)

    # --- montar caras
    def facet(self, C, w=None, fid=None):
        n = max([int(q["id"][1:]) + 1 for q in self.facets if q["id"][1:].isdigit()] + [len(self.facets), self.__dict__.get("_nf", 0)])      # (al quitar astillas, su número no se reutiliza)
        self._nf = n + 1
        f = {"bev": [], "id": fid or f"f{n}", "C": [_arr(c) for c in C], "w": list(w or (0.0, self.t))}
        self.facets.append(f)
        return f

    def hinge(self, a, b, p, q, ang, kind, order, how, gap=0.0):
        """p→q orientada para que `b` quede a su izquierda no hace falta: el signo de `ang` ya vale para esta p→q."""
        self.hinges.append({"id": f"h{len(self.hinges) + 1}", "a": a, "b": b, "p": [float(v) for v in p], "q": [float(v) for v in q], "w": 0.0, "angle": float(ang),
                            "kind": kind, "gap": float(gap), "order": int(order), "how": how})
        return self.hinges[-1]

    def from_chain(self, ch, w=None, ids=None):
        """Vuelca una Chain: caras por franja y árbol de bisagras desde la franja raíz. w = {franja: (w0, w1)}."""
        F = []
        for i, L in enumerate(ch.strips):
            F.append([self.facet(c, (w or {}).get(i)) for c in sorted(L, key=lambda c: -abs(fb._area(c[0])))])
        if self.root is None:
            self.root = F[ch.root][0]["id"]
        E = []
        for i, ln in enumerate(ch.lines):
            u = (ln["b"] - ln["a"]) / np.hypot(*(ln["b"] - ln["a"]))
            for A in F[i]:
                for B in F[i + 1]:
                    for x0, x1 in _on_line(A["C"][0], ln["a"], ln["b"]):
                        for y0, y1 in _on_line(B["C"][0], ln["a"], ln["b"]):
                            lo, hi = max(x0, y0), min(x1, y1)
                            if hi - lo > 0.05:               # (hasta la lengüeta de medio milímetro que deja un mando en la punta)
                                E.append((hi - lo, i, A["id"], B["id"], ln["a"] + u * lo, ln["a"] + u * hi))
        seen, todo = {F[ch.root][0]["id"]}, sorted(E, key=lambda e: (abs(e[1] + 0.5 - ch.root), -e[0]))
        while True:
            e = next((e for e in todo if (e[2] in seen) != (e[3] in seen)), None)
            if e is None:
                break
            _, i, A, B, p, q = e
            ln = ch.lines[i]
            fwd = A in seen
            ang = ln["ang"] if fwd else -ln["ang"]
            self.hinge(A if fwd else B, B if fwd else A, p, q, ang, ln["kind"], ln["order"], ln["how"], ln["gap"])
            seen |= {A, B}
        # una franja que en ese sitio se queda sin ancho (dos líneas que casi se juntan) no hace de puente: el trozo se une a la siguiente, con los
        # giros de las dos sumados
        cum = np.r_[0.0, np.cumsum([ln["ang"] for ln in ch.lines])]
        more = True
        while more:
            more = False
            for i, L in enumerate(F):
                for f in (f for f in L if f["id"] not in seen):
                    best = None
                    for j in (j for j in (i - 1, i) if 0 <= j < len(ch.lines)):
                        a, b = ch.lines[j]["a"], ch.lines[j]["b"]
                        u = (b - a) / np.hypot(*(b - a))
                        for t0, t1 in _on_line(f["C"][0], a, b):
                            g = np.linspace(t0, t1, max(3, int((t1 - t0) / 0.5)))
                            for k in (range(j, -1, -1) if j < i else range(j + 1, len(F))):
                                for h in (h for h in F[k] if h["id"] in seen):
                                    ok = g[_bdist(a + u * g[:, None], h["C"][0]) < 0.3]
                                    if len(ok) > 1 and (best is None or ok[-1] - ok[0] > best[0] + 0.1):
                                        best = (ok[-1] - ok[0], h["id"], a + u * ok[0], a + u * ok[-1], cum[i] - cum[k], ch.lines[j])
                    if best:
                        _, h, p, q, ang, ln = best
                        self.hinge(h, f["id"], p, q, ang, ln["kind"], ln["order"], ln["how"], ln["gap"])
                        seen.add(f["id"])
                        more = True
        lost = [f["id"] for L in F for f in L if f["id"] not in seen]
        if lost:                                             # astillas sueltas que no tocan a nadie: se quitan
            big = [f for f in self.facets if f["id"] in lost and abs(fb._area(f["C"][0])) > 4]
            if big:
                self.notes.append(f"{len(big)} trozo(s) sin bisagra")
            self.facets = [f for f in self.facets if f["id"] not in lost]
        return F

    def cut_ctrl(self, paths, name, up=False):
        """Separa un mando: `paths` = camino (corte · bisagra · corte); hl = (p, q) de la bisagra. up = sale de la cara de arriba (la bisagra queda arriba)."""
        W, hl = paths
        W = [np.asarray(q, float) for q in W]
        m = np.asarray(hl[2], float)                         # (la bisagra de un estabilizador en flecha hace un pico en el centro)
        for f in sorted(self.facets, key=lambda f: float(_bdist(m[None], f["C"][0])[0]) if not fb._pip_many(m[None], f["C"][0])[0] else -1.0):
            if f["id"] in self.ctrl or f["w"][1] < 1:
                continue
            r = split_path(f["C"], W)
            if r is None:
                continue
            L, R = r                                         # el mando es el lado que queda más allá de la bisagra visto desde la raíz
            d = np.asarray(hl[1], float) - np.asarray(hl[0], float)
            n = np.array([-d[1], d[0]]) / np.hypot(*d)
            hf = name[1]                                     # +1: el mando queda a la izquierda de p→q; −1: a la derecha
            ref = m + n * hf * 1.0
            mv, fx = (L, R) if fb._pip_many(ref[None], L[0])[0] else (R, L)
            f["C"] = [_arr(c) for c in fx]
            g = self.facet(mv)
            self.ctrl.add(g["id"])
            if up:
                g["bev"].append({"p": [float(v) for v in hl[0]], "q": [float(v) for v in hl[1]], "deg": 45.0, "w": 0.0})      # (la V, por el lado del mando)
            self.hinge(f["id"], g["id"], hl[0], hl[1], 0.0, "hinge", 90, HOW["hinge_up" if up else "hinge"])
            self.selfj.append(("bisagra", f"la bisagra del {name[0]} (el papel de {'fuera' if up else 'abajo'} y cinta)", f["id"], [[*hl[0], 0.0], [*hl[1], 0.0]], g["id"], [[*hl[0], 0.0], [*hl[1], 0.0]]))
            return g
        self.notes.append(f"mando sin separar: {name[0]}")
        return None

    def island(self, P, hl, name):
        """Mando rodeado de piel por los cuatro lados (spoiler)."""
        P = fb_ccw(P)
        for f in self.facets:
            if f["id"] in self.ctrl or not fb._pip_many(P, f["C"][0]).all():
                continue
            f["C"].append(P[::-1])
            g = self.facet([P])
            self.ctrl.add(g["id"])
            self.hinge(f["id"], g["id"], hl[0], hl[1], 0.0, "hinge", 90, HOW["hinge"])
            self.selfj.append(("bisagra", f"la bisagra del {name} (el papel de abajo y cinta)", f["id"], [[*hl[0], 0.0], [*hl[1], 0.0]], g["id"], [[*hl[0], 0.0], [*hl[1], 0.0]]))
            return g
        self.notes.append(f"mando sin separar: {name}")
        return None

    def json_like(self):
        return {"id": self.id, "root": self.root, "hinges": self.hinges}

    @property
    def folded(self):
        return any(abs(h["angle"]) > 0.05 for h in self.hinges)

    @property
    def marked(self):
        """¿Tiene algo que obligue a que la cara dibujada quede hacia un lado?"""
        return bool(self.hinges or self.strips)

    def outline_flip(self):
        H, self.hinges = self.hinges, []
        try:
            return self.flip()
        finally:
            self.hinges = H

    def flip(self):
        """Reflexión del plano local que deja la pieza igual (contorno, agujeros y pliegues), o None."""
        O = _arr(self.p.outline())
        hi = O.max(0)
        mids = [(0.5 * (np.array(h["p"]) + h["q"]), abs(h["angle"])) for h in self.hinges]
        for s, o in (((1, -1), (0, hi[1])), ((-1, 1), (hi[0], 0))):
            R = lambda Q: _arr(Q) * s + o
            if _bdist(R(O), O).max() > 0.25:
                continue
            if not all(any(np.abs(R(c).mean(0) - _arr(k).mean(0)).max() < 0.3 for k in self._holes()) for c in self._holes()):
                continue
            if not all(any(np.hypot(*(R(m)[0] - n)) < 1.5 and abs(a - b) < 1.0 for n, b in mids) for m, a in mids):
                continue
            M = np.diag([s[0], s[1], 1.0, 1.0]).astype(float)
            M[:2, 3] = o
            return M
        return None

    def _holes(self):
        return [q["pts"] for q in self.p.paths if q["type"] == "cut" and q["closed"] and q.get("hole") and not q.get("plan")]

    def place(self, M, both, right=True):
        """Copia(s) a partir de una colocación propia o reflejada M del lado derecho (o central si both = False)."""
        p = self.p
        det = np.linalg.det(M[:3, :3])
        if not both:
            self.places.append(("", M if det > 0 else self._other(M)))
            return
        ML = YM @ M
        if p.mirror:
            self.places += [("R", M), ("L", ML)]
            return
        self.places += [("R", M if det > 0 else self._other(M)), ("L", ML if det < 0 else self._other(ML))]

    def _other(self, M):
        """La misma colocación con la mano contraria: del revés si la pieza no tiene marcas; si las tiene, por su simetría."""
        if not self.marked:
            F = np.diag([1.0, 1.0, -1.0, 1.0])
            F[2, 3] = self.facets[0]["w"][1] + self.facets[0]["w"][0]
            return M @ F
        F = self.flip()
        if F is None:
            if any(h["kind"] != "curve" for h in self.hinges) or self.outline_flip() is None:
                self.notes.append("queda reflejada")
            return M                                         # sólo se curva: la plancha se da la vuelta sin más (`_sheet_M` la refleja allí)
        r = next(f for f in self.facets if f["id"] == self.root)["C"][0]      # la raíz reflejada cae en otra cara (o en ella misma)
        c = (_inner(r) * np.diag(F)[:2] + F[:2, 3])[None]
        k = next((f["id"] for f in self.facets if fb._pip_many(c, f["C"][0])[0]), self.root)
        return M @ facet_mats(self.json_like())[k] @ F


def fb_ccw(P):
    P = _arr(P)
    return P if fb._area(P) >= 0 else P[::-1]


# ------------------------------------------------------------------------------------------------------------ trazos de la pieza
def _holes(p, plan=True):
    """Agujeros de la pieza. plan=False: sin los que sólo salen al ponerle los servos (`_from_plan`), que sus sólidos no tienen."""
    return [_arr(q["pts"]) for q in p.paths if q["type"] == "cut" and q["closed"] and q.get("hole") and (plan or not q.get("plan"))]


def _contours(p):
    """Contorno (antihorario) y agujeros. Un agujero que muerde el borde se recorta de la cara (caja abierta)."""
    O = _tidy(fb_ccw(p.outline()))
    H = [_tidy(fb_ccw(h))[::-1] for h in _holes(p)]
    return [O] + [h for h in H if len(h) >= 3]


def _scores(p):
    return [np.asarray(q["pts"], float) for q in p.paths if q["type"] == "score"]


def _ctrl_paths(p, pick=lambda P: True):
    """Mandos de la pieza: bisagra (bisel sin flecha ni letrero) + los cortes de sus extremos → [(camino, (p, q))]."""
    O = _arr(p.outline())
    cuts = [np.asarray(q["pts"], float) for q in p.paths if q["type"] == "cut" and not q["closed"]]
    out = []
    for q in p.paths:
        if q["type"] != "bevel" or q.get("arrow") or q.get("label") or q["closed"]:
            continue
        H = np.asarray(q["pts"], float)
        if not pick(H) or np.hypot(*(H[-1] - H[0])) < 8:
            continue
        W = [h for h in H]
        for end in (0, -1):
            e = W[end]
            if _bdist(e[None], O)[0] < 0.4:
                continue
            best = None
            for c in cuts:
                L = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
                g = np.linspace(0, L[-1], max(2, int(L[-1] / 0.25)))
                Q = np.c_[np.interp(g, L, c[:, 0]), np.interp(g, L, c[:, 1])]
                r = np.hypot(*(Q - e).T)
                i = int(np.argmin(r))
                if r[i] > 1.0 or best and r[i] >= best[0]:
                    continue
                ends = [_bdist(c[k][None], O)[0] for k in (0, -1)]
                k = int(np.argmin(ends))
                tail = [c[j] for j in range(len(c)) if (L[j] > g[i] + 0.3 if k == 1 else L[j] < g[i] - 0.3)]
                best = (r[i], tail if k == 1 else tail[::-1])
            if best:
                W = W + best[1] if end == -1 else best[1][::-1] + W
        L = np.r_[0, np.cumsum(np.hypot(*np.diff(H, axis=0).T))]
        out.append((W, (H[0], H[-1], np.array([np.interp(L[-1] / 2, L, H[:, 0]), np.interp(L[-1] / 2, L, H[:, 1])]))))
    return out


# ------------------------------------------------------------------------------------------------------------ ala plegada
def _world(wc, y, x, z):
    if hasattr(wc, "tr"):
        return wc.world(y, x, z)
    x = np.atleast_1d(np.asarray(x, float))
    return wc.S.place(y / wc.L, np.c_[x, np.broadcast_to(z, x.shape)])


def _worldn(wc, y, x, z, at=None):
    """Como `_world`, pero con la altura medida perpendicular al panel (el plano 2D no sabe de diedros: la sección va a escuadra con la lámina)."""
    x = np.atleast_1d(np.asarray(x, float))
    y_ = min(max(y if at is None else at, 0.6), wc.L - 0.6)      # (`at`: estación del panel; justo en un quiebro no se sabe de cuál es)
    K = wc.__dict__.setdefault("_ffn", {})
    k = (round(float(y), 3), round(float(y_), 3))
    if k not in K:
        A, B = _world(wc, y_ - 0.5, [0.25 * wc.chord(y_ - 0.5)], 0.0)[0], _world(wc, y_ + 0.5, [0.25 * wc.chord(y_ + 0.5)], 0.0)[0]
        O, Z = _world(wc, y, [0.0], 0.0)[0], _world(wc, y, [0.0], 1.0)[0]
        e = np.array([0.0, B[1] - A[1], B[2] - A[2]])
        e /= np.linalg.norm(e)
        n = Z - O
        n = n - e * (n @ e)
        K[k] = n / np.linalg.norm(n)
    return _world(wc, y, x, 0.0) + np.broadcast_to(z, x.shape)[:, None] * K[k]


def _breaks(curves, forced, f1, wid, tol=TOL_CURVE, fmin=0.0):
    """Fracciones donde partir una curva en franjas planas: con las marcas del plano dentro y flecha ≤ tol en todas las secciones.
    curves = [(f, X, Z)…] (mm) con la misma f; wid = cuerda menor (mm)."""
    f = curves[0][0]
    forced = sorted(q for q in forced if fmin < q < f1)
    forced = [q for i, q in enumerate(forced) if i == 0 or (q - forced[i - 1]) * wid > 2.5]        # dos marcas pegadas son un solo pliegue
    out, a = [], fmin
    stop = forced + [f1]
    gap = 5.0 / wid
    while a < f1 - 1e-6:
        lim = next(q for q in stop if q > a + 1e-6)
        k = np.where((f > a + gap) & (f < lim - gap))[0]
        b = lim
        if len(k):
            def bad(e):
                m = (f >= a) & (f <= e)
                if m.sum() < 3:
                    return 0.0
                r = 0.0
                for _, X, Z in curves:
                    P0, P1 = (np.array([np.interp(q, f, X), np.interp(q, f, Z)]) for q in (a, e))
                    d = (P1 - P0) / max(np.hypot(*(P1 - P0)), 1e-9)
                    r = max(r, float(np.abs((X[m] - P0[0]) * d[1] - (Z[m] - P0[1]) * d[0]).max()))
                return r
            if bad(lim) > tol:
                lo, hi = 0, len(k) - 1
                while lo < hi:
                    m = (lo + hi + 1) // 2
                    if bad(f[k[m]]) <= tol:
                        lo = m
                    else:
                        hi = m - 1
                b = float(f[k[lo]])
        if b < f1 - 1e-6:
            out.append((b, any(abs(b - q) < 1e-6 for q in forced)))
        a = b
    return out


def wing_skin(pc, wc, y0, y1):
    """Lámina plegada: intradós (raíz) · tira de papel del borde de ataque · extradós, en franjas."""
    p, t = pc.p, pc.t
    fr = fb.Frame(wc, y0, y1)
    ym = 0.5 * (y0 + y1)
    S = {y: fb.fold_section(wc, y, fr.cosL) for y in (y0, ym, y1)}
    lo = p.lo0
    vl, vu = (lambda s, x: fb._v_low(s, x)), (lambda s, x: fb._v_up(s, x))
    dev = lambda y, x, sg: np.array([fr.a(y, x), (vl if sg < 0 else vu)(S[y], x)]) - lo
    c0, c1 = S[y0]["c"], S[y1]["c"]
    a0 = {y: fr.a(y, 0.0) for y in S}                        # (la coordenada a lo largo del borde de ataque es lineal en x: a0 + x·e)
    g = np.unique(np.r_[0.5 * (1 - np.cos(np.linspace(0, np.pi, 161)))])

    def curve(key):
        return [(g, g * s["c"], np.interp(g * s["c"], s["g"], s[key])) for s in S.values()]
    # marcas del plano → fracción de cuerda (por su punto de la raíz)
    fu, fl = [], []
    v_le = dev(y0, 0.0, 1)[1], dev(y0, 0.0, -1)[1]
    for q in _scores(p):
        v = q[0][1] + lo[1]
        if v < 0:
            fu.append(float(np.interp(-v - t, S[y0]["s_up"], S[y0]["g"])) / c0)
        else:
            fl.append(float(np.interp(v - t, S[y0]["s_low"], S[y0]["g"])) / c0)
    eu = min(s["x_te"] / s["c"] for s in S.values())
    el = min([s["x_be"] / s["c"] for s in S.values()] + [wc.hinge_at(c, y) for c in wc.ctrls for y in S if c["sb"] > y0 + 1 and c["sa"] < y1 - 1])
    sp = [(c["hinge"] - 0.01, c["hinge"] + 0.16) for c in wc.spoilers if c["sb"] > y0 + 1 and c["sa"] < y1 - 1]
    wid = min(c0, c1)
    bu = [q for q in _breaks(curve("up"), fu, eu, wid) if not any(a < q[0] < b for a, b in sp)]       # (por un spoiler no puede pasar un pliegue)
    bl = _breaks(curve("zl"), fl, el, wid)
    bl = [q for q in bl if q[1] or q[0] < el - 12.0 / wid]
    head = lambda key, a, b: math.degrees(math.atan2(np.interp(b, g * 1.0, curve(key)[1][2]) - np.interp(a, g, curve(key)[1][2]), (b - a) * S[ym]["c"]))
    E = [0.0] + [b for b, _ in bu] + [eu]
    hu = [head("up", a, b) for a, b in zip(E[:-1], E[1:])]
    G = [0.0] + [b for b, _ in bl] + [el]
    hl = [head("zl", a, b) for a, b in zip(G[:-1], G[1:])]
    pos = wc.spar_x(y0, y0, y1) / c0

    def chain(diag):
        """Franjas de menor a mayor v: extradós (del borde de fuga al de ataque) · tira · intradós. Con `diag`, cada franja ancha lleva además un pliegue
        en diagonal: así la lámina también toma la torsión del ala. → (Chain, puntos de ajuste, nº de la línea del borde de ataque)."""
        L, R = [], []                                        # líneas y franjas [(a, b, lado, 0 entera | 1 delante de la diagonal | 2 detrás)]
        for i in range(len(E) - 2, -1, -1):
            a, b = E[i], E[i + 1]
            if diag and (b - a) * wid > 14 and not any(a < v and u < b for u, v in sp):
                L.append(_line(dev(y0, a * c0, 1), dev(y1, min(b * c1, S[y1]["x_te"]), 1), 0.0, "curve", 4))
                R += [(a, b, 1, 2), (a, b, 1, 1)]
            else:
                R.append((a, b, 1, 0))
            if i:                                            # al avanzar hacia delante el giro es el contrario del que se hace hacia la cola
                L.append(_line(dev(y0, a * c0, 1), dev(y1, a * c1, 1), hu[i - 1] - hu[i], "score" if bu[i - 1][1] else "curve", 4))
        k_le = len(L)
        L.append(_line(dev(y0, 0.0, 1), dev(y1, 0.0, 1), 90 - hu[0], "bfold", 2))
        R.append(None)
        L.append(_line(dev(y0, 0.0, -1), dev(y1, 0.0, -1), 90 + hl[0], "bfold", 1))
        root = 0
        for i in range(len(G) - 1):
            a, b = G[i], G[i + 1]
            if a <= pos:
                root = len(R)
            if diag and (b - a) * wid > 14:
                L.append(_line(dev(y0, a * c0, -1), dev(y1, b * c1 - (3.0 if b == el and el < 0.999 else 0.0), -1), 0.0, "curve", 3))
                R += [(a, b, -1, 1), (a, b, -1, 2)]
            else:
                R.append((a, b, -1, 0))
            if i < len(G) - 2:
                L.append(_line(dev(y0, b * c0, -1), dev(y1, b * c1, -1), hl[i + 1] - hl[i], "score" if bl[i][1] else "curve", 3))
        # la cara de papel de fuera (w = 0) de cada franja, en el lado IZQUIERDO (ahí la lámina entra sin reflejar)
        corr = []
        for i, r in enumerate(R):
            P, Q, w_ = [], [], []
            for n, y in enumerate(S):
                s = S[y]
                if r is None:
                    za, zb = float(np.interp(0, s["g"], s["zl"])), float(np.interp(0, s["g"], s["up"]))
                    for k in (0.0, 1.0):
                        P.append([fr.a(y, 0.0) - lo[0], t * (1 - 2 * k) - lo[1], 0.0])
                        Q.append(_worldn(wc, y, 0.0, za + (zb - za) * k, ym)[0])
                        w_.append(0.0)
                    continue
                a, b, sg, half = r
                if b == eu and sg > 0:
                    b = s["x_te"] / s["c"]
                f = 0.5 * n
                k0, k1 = (0.0, 1.0) if not half else (0.0, f) if half == 1 else (f, 1.0)
                x = (a + (b - a) * (np.linspace(k0, k1, 3) if k1 > k0 else np.array([k0]))) * s["c"]
                te_ = [0.0] * len(x)
                if r[1] == eu and sg > 0 and half != 1 and k1 >= 1:
                    te_[-1] = 1.0                            # el borde de atrás del extradós…
                if r[1] == el and sg < 0 and half != 1:      # …donde apoya en el intradós, y el borde de fuga de éste
                    x = np.r_[x, s["x_te"], s["x_be"]]
                    te_ += [1.0, 0.0]
                w_ += te_
                v = -(t + np.interp(x, s["g"], s["s_up"])) if sg > 0 else t + np.interp(x, s["g"], s["s_low"])
                P += [[a0[y] + x_ * fr.e[0] - lo[0], v_ - lo[1], 0.0] for x_, v_ in zip(x, v)]
                Q += list(_worldn(wc, y, x, np.interp(x, s["g"], s["up" if sg > 0 else "zl"]), ym))
            te = 1.0 + np.array(w_)
            corr.append((i, np.array(P), np.array(Q) * (1, -1, 1), te))
        return Chain(_contours(p), L, root), corr, k_le
    def shut(ch, M, corr):
        """Hueco (mm) que queda entre el borde de atrás del extradós y el intradós con la lámina cerrada."""
        T = ch.mats()
        m = len(ch.strips) - 1
        X = np.array([[*dev(y, S[y]["x_te"], 1), 0.0, 1.0] for y in S])
        Y = np.array([[*dev(y, S[y]["x_te"], -1), 0.0, 1.0] for y in S])
        a = X @ (M @ T[0]).T
        r = 0.0
        for k, y in enumerate(S):
            j = m - 1 if y == y1 and corr[-1][3].sum() > len(corr[-1][3]) and len(corr[m - 1][1]) == 6 else m       # (con diagonal, en la punta el apoyo cae delante de ella)
            r = max(r, abs(float((a[k] - (M @ T[j]) @ Y[k])[:3] @ (M @ T[j])[:3, 2]) - 2 * t))
        return r
    ch, corr, k_le = chain(False)
    ML, pc.err = ch.fit(corr)
    if pc.err > 1.0 or shut(ch, ML, corr) > 1.0:
        ch, corr, k_le = chain(True)
        ML, pc.err = ch.fit(corr, it=12)
        for k in (2.8, 4.0, 6.0, 9.0):                                # el borde de atrás manda: es donde se pega
            if shut(ch, ML, corr) <= 1.25:
                break
            ML, pc.err = ch.fit([(*c[:3], np.where(c[3] > 1, k, 1.0)) for c in corr], it=12)
    for i, ln in enumerate(ch.lines):
        ln["how"] = _how("le2" if i == k_le else "le1" if i == k_le + 1 else "curve" if ln["kind"] == "curve" else "close" if ln["ang"] > 0 else "open", ln["ang"])
    F = pc.from_chain(ch, {k_le + 1: (0.0, PAPER)})
    le = F[k_le + 1][0]["id"]
    pc.up = {f["id"] for L_ in F[:k_le + 1] for f in L_}
    for q in p.paths:
        if q["type"] == "remove":
            foam = q.get("what") == "foam"
            pc.strips.append({"outline": q["pts"], "what": q.get("what", "foam"), "hinge": next((h["id"] for h in pc.hinges if le in (h["a"], h["b"]) and (foam or h["order"] == 2)), "")})
    # mandos
    for W, hl_ in _ctrl_paths(p, lambda H: H[:, 1].mean() + lo[1] > 0):
        pc.cut_ctrl((W, hl_), (_ctl_name(wc, fr, hl_, lo), 1))
    for q in p.paths:                                        # spoiler: bisagra en bisel + corte en U
        if q["type"] == "cut" and not q["closed"] and np.mean([v for _, v in q["pts"]]) + lo[1] < 0:
            H = next((np.asarray(b["pts"], float) for b in p.paths if b["type"] == "bevel" and not b.get("arrow") and np.hypot(*np.subtract(b["pts"][0], q["pts"][0])) < 0.5), None)
            if H is not None:
                P = np.vstack([np.asarray(q["pts"], float), H[1:-1][::-1]])
                pc.island(P, (H[0], H[-1]), "spoiler")
    # el borde de detrás del extradós, pegado sobre el intradós
    pc.places += [("R", YM @ ML), ("L", ML)]
    te = []
    for y in np.linspace(y0, y1, 9):                         # el borde de atrás del extradós, estación a estación (la planta puede hacer codo)
        s = S.get(y) or fb.fold_section(wc, y, fr.cosL)
        te.append([fr.a(y, s["x_te"]) - lo[0], fb._v_up(s, s["x_te"]) - lo[1]])
    pc.te = (F[0][0]["id"], np.array(te))


def _ctl_name(wc, fr, hl, lo):
    m = 0.5 * (np.asarray(hl[0]) + np.asarray(hl[1])) + lo
    y = fr.y0 + (m[0] - fr.a(fr.y0, 0)) / max(fr.a(fr.y1, 0) - fr.a(fr.y0, 0), 1e-6) * (fr.y1 - fr.y0)
    c = min(wc.ctrls, key=lambda c: abs(0.5 * (max(c["sa"], fr.y0) + min(c["sb"], fr.y1)) - y), default=None)
    return c["name"][0].lower() + c["name"][1:] if c else "mando"


def _sec(wc, y, cosL=1.0):
    k = "_ffsec"
    D = wc.__dict__.setdefault(k, {})
    q = round(float(y), 3)
    if q not in D:
        D[q] = fb.fold_section(wc, y, cosL)
    return D[q]


def _low(wc, y, x):
    if hasattr(wc, "tr"):
        return np.asarray(wc.low(y, x), float)
    if wc.foam["wing_method"] != "ft_fold":
        return np.zeros_like(np.asarray(x, float))
    s = _sec(wc, y)
    return np.interp(x, s["g"], s["zl"])


def _upp(wc, y, x):
    """Cara de arriba de lo que se construye (con sus capas)."""
    if hasattr(wc, "tr"):
        return np.asarray(wc.upp(y, x), float)
    x = np.asarray(x, float)
    if wc.tech and wc.method == "ft_fold":
        return np.asarray(fw.face(wc, y, x, 1), float)
    if wc.foam["wing_method"] == "ft_fold":
        s = _sec(wc, y)
        return np.where(x <= s["x_te"], np.interp(x, s["g"], s["up"]), np.interp(x, s["g"], s["zl"]) + wc.t)
    z = np.full_like(x, wc.t)
    for f in getattr(wc, "layers_f", []):
        z = z + np.where(x <= f(y) * wc.chord(y), wc.t, 0.0)
    return z


def spar_u(pc, wc, y0, y1):
    """Larguero en U: la franja del centro arriba, las dos paredes hacia abajo; el papel que queda entero, por fuera."""
    p, t = pc.p, pc.t
    ya, yb = p.span
    O = _arr(p.outline())
    vs = sorted(q[:, 1].mean() for q in _scores(p))
    vm = 0.5 * (vs[0] + vs[1])
    ln = O[:, 0].max()
    L = []
    for q in sorted(_scores(p), key=lambda q: q[:, 1].mean()):
        q = q if q[0][0] < q[-1][0] else q[::-1]
        L.append(_line(q[0], q[-1], 90, "score", len(L) + 1, _how("score90", 90)))
    ch = Chain(_contours(p), L, 1)
    P, Q, ax, cx, ww = [], [], [], [], []
    for y, u in ((ya, 0.0), (yb, ln)):
        xs = wc.spar_x(y, y0, y1)
        s = wc.sec(y) if hasattr(wc, "tr") else _sec(wc, y)
        w, h = fb.spar_box_dims(wc, s, xs / s["c"] if hasattr(wc, "tr") else wc.spar_pos)
        c = _worldn(wc, y, xs, float(_low(wc, y, xs)) + t + h, 0.5 * (y0 + y1))[0]
        ax.append(c)
        cx.append(_world(wc, y, 1.0, 0.0)[0] - _world(wc, y, 0.0, 0.0)[0])
        P += [[u, vm + k * w, 0.0] for k in (-0.5, 0.5)]
        ww.append(w)
    e = (ax[1] - ax[0]) / np.linalg.norm(ax[1] - ax[0])      # el larguero se corta a escuadra: su ancho va perpendicular a su eje
    for c, x, w in zip(ax, cx, ww):
        n = x - e * (x @ e)
        Q += [c + n / np.linalg.norm(n) * k * w for k in (-0.5, 0.5)]
    M = _kabsch(np.array(P), np.array(Q))
    X = (M @ np.c_[P, np.ones(4)].T).T[:, :3]
    pc.err = float(np.linalg.norm(X - Q, axis=1).max())
    pc.from_chain(ch)
    pc.place(M, True)


def key_piece(pc, wc, u0, half, x_at, v0):
    """Llave por debajo del ala: u a lo largo de la envergadura (el centro en u0), v hacia la cola. Se curva con el intradós y, si lleva marca, se dobla
    con el diedro. Su cara marcada mira hacia abajo, así que con diedro positivo el corte se abre."""
    p, t = pc.p, pc.t
    center = u0 is None
    C = _contours(p)
    O = C[0]
    W, H = O.max(0)
    um = 0.5 * W
    y_of = (lambda u: abs(u - um) * wc.cosd) if center else (lambda u: u0 + (u - um) * _cosd(wc, u0, u - um))

    def world(u, v):
        """Puntos (u, v[…]) de la cara que se pega, en el avión (una sola u: toda la línea de una vez)."""
        y = y_of(u)
        x = x_at(y) + np.atleast_1d(np.asarray(v, float)) - v0(u)
        q = _worldn(wc, y, x, _low(wc, y, np.clip(x, 0.0, wc.chord(y))), y + (6.0 if center or u >= um else -6.0))
        return q * (1, -1, 1) if center and u < um else q
    sc = _scores(p)
    # franjas a lo largo de la cuerda: por líneas de cuerda constante (en un ala con flecha no son paralelas a los cantos de la llave)
    cy = lambda u: wc.chord(y_of(u))
    f_of = lambda u, v: (x_at(y_of(u)) + v - v0(u)) / cy(u)
    fa, fb_ = max(min(f_of(u, v0(u)) for u in (0.0, um, W)), 0.0), max(f_of(u, v0(u) + (H if v0(0.0) == v0(um) else H - abs(v0(0.0) - v0(um)))) for u in (0.0, um, W))
    v_at = lambda u, f: f * cy(u) - x_at(y_of(u)) + v0(u)
    g = np.linspace(0, 1, 81)
    cur = []
    for u in (0.02 * W, um - 0.01, um + 0.01, 0.98 * W):
        Q = world(u, v_at(u, g))
        cur.append((g, Q[:, 0], Q[:, 2]))
    br = [b for b, _ in _breaks(cur, [], fb_, cy(um), tol=0.6, fmin=fa)]
    halves = split_line(C, (um, 0), (um, 1))                 # izquierda de la recta hacia +v = u menor
    if not (sc or br and center):
        halves = None
    lines = lambda a, b: [_line([a, v_at(a, f)], [b, v_at(b, f)], 0.0, "curve", 2) for f in br]

    def corr(ch, ulo, uhi):
        E = [fa] + br + [fb_]
        out = []
        for i in range(len(E) - 1):
            K = E[i] + (E[i + 1] - E[i]) * np.array([0.03, 0.5, 0.97])
            U = np.linspace(ulo, uhi, 3)
            out.append((i, np.vstack([np.c_[np.full(3, u), v_at(u, K), np.zeros(3)] for u in U]), np.vstack([world(u, v_at(u, K)) for u in U])))
        return out
    E = np.clip([v_at(um, f) for f in [fa] + br + [fb_]], v0(um), v0(um) + H)       # la raíz: la franja que más toca la línea del centro
    rt = int(np.argmax(np.diff(E)))
    if halves is None:
        ch = Chain(C, lines(0.0, W), rt)
        M, pc.err = ch.fit(corr(ch, 0.02 * W, 0.98 * W))
        for ln in ch.lines:
            ln["how"] = _how("curve", ln["ang"])
        pc.from_chain(ch)
    else:
        res = []
        for hv, a, b, sg in ((halves[1][0], um + 0.01, 0.98 * W, 1), (halves[0][0], 0.02 * W, um - 0.01, -1)):
            ch = Chain(hv, lines(a, b), rt)
            Mh, e = ch.fit(corr(ch, a, b))
            for ln in ch.lines:
                ln["how"] = _how("curve", ln["ang"])
            res.append((ch, Mh, corr(ch, a, b)))
            pc.err = max(pc.err, e)
        (cR, MR, KR), (cL, ML, KL) = res
        FR = pc.from_chain(cR)
        root = pc.root
        pc.root = None
        FL = pc.from_chain(cL)
        lr = pc.root
        pc.root = root
        # giro de la mitad de u menor respecto de la otra sobre la línea del centro
        D = np.linalg.inv(MR) @ ML
        a = math.degrees(math.atan2(D[0, 2], D[0, 0]))       # giro sobre +v: x→ cos, z → −sen ; aquí D lleva la mitad L al marco de R
        fr_ = next(f for f in pc.facets if f["id"] == root)
        ov = [q for q in _on_line(fr_["C"][0], (um, 0), (um, 1), 0.05)] or [(0, H)]
        fl_ = next(f for f in pc.facets if f["id"] == lr)
        ol = [q for q in _on_line(fl_["C"][0], (um, 0), (um, 1), 0.05)] or ov
        v_a, v_b = max(((max(x[0], y[0]), min(x[1], y[1])) for x in ov for y in ol), key=lambda q: q[1] - q[0])
        ang = _best_angle(D, um)
        pc.hinge(root, lr, (um, v_a), (um, v_b), ang, "score" if sc else "curve", 1, _how("curve" if not sc else "open" if ang > 0 else "close", ang))
        T = facet_mats(pc.json_like())                       # y el conjunto ya doblado, bien asentado en las dos semialas a la vez
        P, Q = [], []
        for F_, K in ((FR, KR), (FL, KL)):
            for i, p_, q_ in K:
                if F_[i]:
                    A = T[F_[i][0]["id"]]
                    P.append(p_ @ A[:3, :3].T + A[:3, 3])
                    Q.append(q_)
        M = _kabsch(np.vstack(P), np.vstack(Q))
    pc.place(M, not center)


def _cosd(wc, u0, du):
    if hasattr(wc, "tr"):
        return math.cos(wc.S.dih_at(u0 + (0.5 if du >= 0 else -0.5))) if wc.S.multi else wc.cosd
    return wc.cosd


def _best_angle(D, um):
    """Ángulo del giro sobre la recta u = um, hacia +v, más parecido al movimiento D."""
    R = D[:3, :3]
    return math.degrees(math.atan2(R[0, 2] - R[2, 0], R[0, 0] + R[2, 2]))


# ------------------------------------------------------------------------------------------------------------ placas planas
def _fit2d(p, S):
    """Movimiento del dibujo a las coordenadas (u, v) del sólido: matriz 2×2 A y desplazamiento b. S = contornos del sólido."""
    O = _arr(p.outline())
    V = np.vstack([_arr(c) for c in S])
    if getattr(p, "info", None) and "X0" in p.info:          # estabilizadores: el sólido ya está en las coordenadas del dibujo sin mover
        return np.eye(2), p.lo0
    best = None
    A0 = [np.array(a, float) for a in ([[1, 0], [0, 1]], [[1, 0], [0, -1]], [[-1, 0], [0, 1]], [[-1, 0], [0, -1]], [[0, 1], [1, 0]], [[0, -1], [1, 0]], [[0, 1], [-1, 0]], [[0, -1], [-1, 0]])]
    H = _holes(p, False)
    for A in A0:
        Q = O @ A.T
        b = V.min(0) - Q.min(0)
        r = np.min([_bdist(Q + b, c) for c in S], axis=0).max()
        for h in H:                                          # los agujeros rompen el empate de las piezas simétricas
            c = (h @ A.T + b).mean(0)
            r = max(r, min((float(np.hypot(*(_arr(k).mean(0) - c))) for k in S), default=0.0) * 0.5)
        if best is None or r < best[0] - 0.05:
            best = (r, A, b)
    p.__dict__["fit2d"] = float(best[0])
    return best[1], best[2]


def _flat_M(A, b, m, w0, w1, up):
    """Matriz de una placa: dibujo → sólido (A, b) → mundo (m). up = +1: la cara dibujada mira hacia +N."""
    M = np.eye(4)
    M[:3, 0] = m.U * A[0, 0] + m.V * A[1, 0]
    M[:3, 1] = m.U * A[0, 1] + m.V * A[1, 1]
    M[:3, 2] = m.N * up
    M[:3, 3] = m.pos(b[0], b[1], w0 if up > 0 else w1)
    M[:3, 0] /= np.linalg.norm(M[:3, 0])
    M[:3, 1] -= M[:3, 0] * (M[:3, 0] @ M[:3, 1])             # (alguna placa de punta trae los ejes con décimas de grado de más)
    M[:3, 1] /= np.linalg.norm(M[:3, 1])
    n = np.cross(M[:3, 0], M[:3, 1])
    M[:3, 2] = n * (1 if n @ M[:3, 2] > 0 else -1)
    return M


def _bodies(p):
    """Sólidos principales de la pieza agrupados por placa: [(m, w0, w1, both, contornos)] (los mandos y las lengüetas van con su placa)."""
    out = []
    for s in p.sols:
        o = np.asarray(s.m.pos(0.0, 0.0, 0.5 * (s.w0 + s.w1)))
        for q in out:
            if np.linalg.norm(q["o"] - o) < 0.05 and q["both"] == s.both and np.abs(q["m"].N - s.m.N).max() < 1e-6:
                q["C"] += s.C
                break
        else:
            out.append({"o": o, "m": s.m, "w0": s.w0, "w1": s.w1, "both": s.both, "C": list(s.C)})
    return out


def flat_piece(pc):
    """Placa plana (con sus mandos en bisagra y, si es un estabilizador con diedro, su marca del centro)."""
    p, t = pc.p, pc.t
    B = _bodies(p)
    nl = max(1, round(p.qty / sum(2 if b["both"] else 1 for b in B)))
    A, b = _fit2d(p, B[0]["C"])
    th = (B[0]["w1"] - B[0]["w0"]) / nl
    if abs(th - t) > 0.3:
        pc.notes.append(f"capa de {th:.1f} mm en vez de {t:g}")
    C = _contours(p)
    sc = _scores(p)
    vee = len(sc) == 1 and p.qty == 1 and B[0]["both"]
    grooves(pc)
    if vee:                                                  # estabilizador entero con diedro: dos mitades dobladas por la marca del centro
        q = sc[0] if sc[0][0][1] < sc[0][-1][1] else sc[0][::-1]
        m = B[0]["m"]
        a = math.degrees(math.asin(np.clip(m.U[2], -1, 1)))
        ln = _line((q[0][0], 0), (q[0][0], 1), 2 * a, "score", 1, _how("close" if a > 0 else "open", 2 * a))
        ch = Chain(C, [ln], 0)                               # a la izquierda de +v queda u menor: la raíz es la mitad derecha
        pc.from_chain(ch)
        M = _flat_M(A, b, m, B[0]["w0"], B[0]["w1"], 1)
        M[1, 3] -= t / 2 * math.sin(math.radians(a))
        pc.places.append(("", M))
        hinge_ctrls(pc)
        return
    pc.root = pc.facet(C, (0.0, th))["id"]
    hinge_ctrls(pc)
    groove = bool(pc.strips) and p.group == "strut"
    for q in p.paths:                                        # canto a inglete (cola en V)
        if q["type"] == "bevel" and q.get("label"):
            O = _arr(p.outline())
            e = np.asarray(q["pts"], float)
            k = _bdist(e, O)
            u = (e[-1] - e[0]) / np.hypot(*(e[-1] - e[0]))
            n = np.array([-u[1], u[0]]) * float(k.mean())
            s_ = min((1, -1), key=lambda s: float(_bdist(e + n * s, O).max()))
            up = "arriba" in " ".join(r.get("text", "") for r in p.paths if r["type"] == "text" and "inglete" in r.get("text", ""))
            pc.facets[0]["bev"].append({"p": (e[0] + n * s_).tolist(), "q": (e[-1] + n * s_).tolist(), "deg": float(q["label"].rstrip("°")), "w": 0.0 if up else t})
    for q in B:
        for k in range(nl):
            w0, w1 = q["w0"] + k * th, q["w0"] + (k + 1) * th
            up = 1
            if not groove and np.linalg.det(_flat_M(A, b, q["m"], w0, w1, 1)[:3, :3]) < 0:
                up = -1
            pc.place(_flat_M(A, b, q["m"], w0, w1, up), q["both"])


def grooves(pc):
    """Tiras de espuma que se quitan sin doblar (ranuras para varillas y tubos)."""
    for q in pc.p.paths:
        if q["type"] == "remove":
            pc.strips.append({"outline": q["pts"], "what": q.get("what", "foam"), "hinge": ""})


CTRL_NAME = {"htail": "elevador", "vtail": "timón de dirección", "winglet": "timón"}


def hinge_ctrls(pc, name=None):
    aft = np.array([1.0, 0.0]) if pc.p.group == "vtail" else np.array([0.0, -1.0])     # hacia la cola en el dibujo: los mandos van detrás de su bisagra
    for W, hl in _ctrl_paths(pc.p):
        d = np.subtract(hl[1], hl[0])
        s = 1 if np.array([-d[1], d[0]]) @ aft > 0 else -1
        pc.cut_ctrl((W, hl), (name(hl) if name else CTRL_NAME.get(pc.p.group, "mando"), s))


def plate_piece(pc, wc, y0, y1, zf, up=1, name=True):
    """Placa del ala (KFm o plana), escalón o refuerzo: dibujo [y desarrollada, −x] → superficie del ala a la altura zf(y, x)."""
    p, t = pc.p, pc.t
    D = fb._plate_P(wc, y0)
    P, Q = [], []
    for y in np.linspace(y0, y1, 5):
        e = min(wc.chord(y), 1e9)
        for x in (0.0, 0.25 * e, 0.5 * e):
            P.append([*(np.array(D(y, x)) - p.lo0), 0.0])
            Q.append(_worldn(wc, y, x, zf(y, x), 0.5 * (y0 + y1))[0])
    P, Q = np.array(P), np.array(Q)
    M = _kabsch(P, Q)
    pc.err = float(np.linalg.norm((M @ np.c_[P, np.ones(len(P))].T).T[:, :3] - Q, axis=1).max())
    grooves(pc)
    if pc.err > 0.8:                                         # con torsión: un pliegue suave en diagonal, por delante de los mandos
        f1 = min([1.0] + [wc.hinge_at(c, y1) for c in wc.ctrls])
        O = _arr(p.outline())
        f1 = min(f1, (O[np.abs(O[:, 0] - O[:, 0].max()) < 1][:, 1].max() - O[np.abs(O[:, 0] - O[:, 0].max()) < 1][:, 1].min()) / wc.chord(y1))
        a_, b_ = np.array(D(y0, 0.0)) - p.lo0, np.array(D(y1, f1 * wc.chord(y1))) - p.lo0
        ch = Chain(_contours(p), [_line(a_, b_, 0.0, "curve", 1)], 0)
        n = np.array([-(b_ - a_)[1], (b_ - a_)[0]])
        c = []
        for i in (0, 1):
            R, T = [], []
            for y in np.linspace(y0, y1, 5):
                for k in np.linspace(0, 1, 7):
                    x = k * wc.chord(y) * f1
                    q = np.array(D(y, x)) - p.lo0
                    s_ = float((q - a_) @ n)
                    if (s_ >= -1e-6) if i else (s_ <= 1e-6):
                        R.append([*q, 0.0])
                        T.append(_worldn(wc, y, x, zf(y, x), 0.5 * (y0 + y1))[0])
            c.append((i, np.array(R), np.array(T)))
        M, pc.err = ch.fit(c)
        ch.lines[0]["how"] = _how("curve", ch.lines[0]["ang"])
        pc.from_chain(ch)
    else:
        pc.root = pc.facet(_contours(p))["id"]
    if name:
        hinge_ctrls(pc, lambda hl: _plate_ctl(wc, y0, hl, p))
    if up < 0:                                               # la ranura mira hacia abajo: se usa la pieza en espejo, dada la vuelta
        F = np.diag([1.0, 1.0, -1.0, 1.0])
        F[2, 3] = t
        M = M @ F
    pc.place(M, True)


def _plate_ctl(wc, y0, hl, p):
    u = 0.5 * (hl[0][0] + hl[1][0]) + p.lo0[0]
    c = min(wc.ctrls, key=lambda c: abs(0.5 * (wc.yp(c["sa"]) + wc.yp(c["sb"])) - wc.yp(y0) - u), default=None)
    return "mando" if c is None else c["name"][0].lower() + c["name"][1:]


def corner_piece(pc, sols):
    """Rectángulo pegado a una cara del ala: por sus cuatro esquinas (sólidos Skin)."""
    p, t = pc.p, pc.t
    O = _arr(p.outline()).max(0)
    pc.root = pc.facet(_contours(p))["id"]
    for s in sols:
        A_ = np.array([s._ring(i, s.Z0) for i in range(len(s.Y))])                     # (estación, cuerda, xyz)
        a = (s.Y - s.Y[0]) / np.ptp(s.Y)
        c = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(A_.mean(0), axis=0), axis=1))]
        c = c / c[-1]
        Q = A_.reshape(-1, 3)
        best = None
        for sw in (0, 1):
            for fu in (0, 1):
                for fv in (0, 1):
                    U, V = (np.repeat(a, len(c)), np.tile(c, len(a))) if not sw else (np.tile(c, len(a)), np.repeat(a, len(c)))
                    P = np.c_[(1 - U if fu else U) * O[0], (1 - V if fv else V) * O[1], np.zeros(len(U))]
                    M = _kabsch(P, Q)
                    e = float(np.linalg.norm((M @ np.c_[P, np.ones(len(P))].T).T[:, :3] - Q, axis=1).max())
                    up = M[:3, 2] @ (s._ring(0, s.Z1)[0] - s._ring(0, s.Z0)[0]) > 0
                    if best is None or (e, not up) < (best[0] - 1e-6, not best[2]):
                        best = (e, M, up)
        M = best[1]
        if not best[2]:                                      # la cara w = 0 quedó arriba: se baja un grosor
            M = M @ np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, -t], [0, 0, 0, 1.0]])
        pc.err = max(pc.err, best[0])
        pc.place(M, s.both)


def flat_spar(pc, wc, y0, y1):
    p, t = pc.p, pc.t
    ya, yb = p.span
    O = _arr(p.outline()).max(0)
    P, Q, ax, cx, ww = [], [], [], [], []
    for y, u in ((ya, 0.0), (yb, O[0])):
        w = min(max(0.16 * wc.chord(y), 14.0), 45.0) / 2
        x = wc.spar_x(y, y0, y1)
        P += [[u, O[1] / 2 + k * w, t] for k in (-1, 0, 1)]  # cara de abajo: u hacia la punta y v hacia la cola → w mira hacia abajo
        z = [float(_low(wc, y, x + k * w)) + t for k in (-1, 0, 1)]
        ax.append(_worldn(wc, y, x, z[1], 0.5 * (y0 + y1))[0])
        cx.append(_worldn(wc, y, x + w, z[2], 0.5 * (y0 + y1))[0] - _worldn(wc, y, x - w, z[0], 0.5 * (y0 + y1))[0])
        ww.append(w)
    e = (ax[1] - ax[0]) / np.linalg.norm(ax[1] - ax[0])
    for c, x, w in zip(ax, cx, ww):
        n = x - e * (x @ e)
        Q += [c + n / np.linalg.norm(n) * k * w for k in (-1, 0, 1)]
    P, Q = np.array(P), np.array(Q)
    M = _kabsch(P, Q)
    pc.err = float(np.linalg.norm((M @ np.c_[P, np.ones(len(P))].T).T[:, :3] - Q, axis=1).max())
    pc.root = pc.facet(_contours(p))["id"]
    pc.place(M, True)


# ------------------------------------------------------------------------------------------------------------ piezas curvadas en una dirección
def bent_piece(pc):
    """Costados, pisos, techos…: la plancha sigue la curva de su `Bent`, repartida en franjas; las marcas del plano son pliegues."""
    p, t = pc.p, pc.t
    s = p.sols[0]
    A, b = _fit2d(p, s.C)
    O = _arr(p.outline())
    W, H = O.max(0)
    out = max(s.w0, s.w1) if abs(max(s.w0, s.w1)) < 0.01 or s.w0 < -0.01 else s.w0       # la cara de papel de fuera (w = 0 local)
    inn = s.w0 if out == s.w1 else s.w1

    def world(u, v, m, w):
        q = np.array([u, v]) @ A.T + b
        return np.asarray(m.pos(q[0], q[1], w))

    def many(P, m, w):                                       # (como `world`, de una vez)
        q = P @ A.T + b
        return np.asarray(m.pos(q[:, 0], q[:, 1], np.full(len(q), w)))
    c = 0.5 * H
    ex = world(W / 2 + 1, c, s.m, out) - world(W / 2 - 1, c, s.m, out)
    ey, ez = world(W / 2, c + 1, s.m, out) - world(W / 2, c - 1, s.m, out), world(W / 2, c, s.m, inn) - world(W / 2, c, s.m, out)
    if not s.both and np.cross(ex, ey) @ ez < 0:             # pieza suelta dibujada por fuera: es simétrica, se usa reflejada en v
        A, b = A @ np.diag([1.0, -1.0]), b + A @ np.array([0.0, H])
    g = np.linspace(0, 1, 241)
    Q = many(np.c_[g * W, np.full(len(g), c)], s.m, out)
    h = 1 if np.ptp(Q[:, 1]) > np.ptp(Q[:, 2]) else 2
    fs = [q[:, 0].mean() / W for q in _scores(p) if np.ptp(q[:, 0]) < 0.5]
    br = _breaks([(g, Q[:, 0], Q[:, h])], fs, 1.0, W, tol=TOL_CURVE)
    L = [_line((f * W, 1), (f * W, 0), 0.0, "score" if k else "curve", 1) for f, k in br]
    root = int(np.argmax(np.diff([0.0] + [f for f, _ in br] + [1.0])))
    E = [0.0] + [f for f, _ in br] + [1.0]
    done = False
    for s in p.sols:
        ch = Chain(_contours(p), [dict(q) for q in L], root)
        ex = world(W / 2 + 1, c, s.m, out) - world(W / 2 - 1, c, s.m, out)
        ey, ez = world(W / 2, c + 1, s.m, out) - world(W / 2, c - 1, s.m, out), world(W / 2, c, s.m, inn) - world(W / 2, c, s.m, out)
        sg = 1.0 if np.cross(ex, ey) @ ez > 0 else -1.0
        corr = []
        for i in range(len(E) - 1):
            P = np.array([[(E[i] + (E[i + 1] - E[i]) * k) * W, v, 0.0] for k in (0.0, 0.25, 0.5, 0.75, 1.0) for v in (0.0, H)])
            corr.append((i, P, many(P[:, :2], s.m, out) * (1, sg, 1)))
        M, e = ch.fit(corr)
        pc.err = max(pc.err, e)
        if not done:
            for ln in ch.lines:
                ln["how"] = _how("curve" if ln["kind"] == "curve" else "close" if ln["ang"] > 0 else "open", ln["ang"])
            pc.from_chain(ch)
            done = True
        pc.place(M if sg > 0 else YM @ M, s.both)


# ------------------------------------------------------------------------------------------------------------ cajas y «U» dobladas
def prism_piece(pc, M0=None):
    """Caja (4 marcas + solapa) o U (2 marcas): pliegues de 90° que cierran el corte; las medidas del plano son las de fuera."""
    p, t = pc.p, pc.t
    S = sorted(_scores(p), key=lambda q: q[:, 1].mean())
    L = []
    for i, q in enumerate(S):
        q = q if q[0][0] < q[-1][0] else q[::-1]
        L.append(_line(q[0], q[-1], 90, "score", i + 1, _how("score90", 90)))
    n = len(L)
    root = 1 if n == 2 else 0
    flap = n == 4
    if flap:
        L[-1]["how"], L[-1]["kind"] = _how("flap", 90), "score"
    ch = Chain(_contours(p), L, root)
    F = pc.from_chain(ch, {4: (0.0, PAPER)} if flap else None)
    vs = [0.0] + [q[:, 1].mean() for q in S] + [_arr(p.outline())[:, 1].max()]
    if flap:
        f = F[4][0]
        W = _arr(p.outline())[:, 0].max()                    # el canto libre de la primera cara también va a inglete: en esa esquina se cierra la caja
        F[0][0]["bev"].append({"p": [0.0, 0.0], "q": [float(W), 0.0], "deg": 45.0, "w": 0.0})
        pc.strips.append({"outline": f["C"][0], "what": "foam", "hinge": pc.hinges[-1]["id"] if pc.hinges[-1]["b"] == f["id"] else next(h["id"] for h in pc.hinges if h["b"] == f["id"])})
        w = 0.5 * (vs[5] - vs[4])
        W = _arr(p.outline())[:, 0].max()
        pc.selfj.append(("caliente", "la solapa de papel con la primera cara", f["id"], [[0.03 * W, vs[4] + w, 0.0], [0.97 * W, vs[4] + w, 0.0]], F[0][0]["id"], [[0.03 * W, w, 0.0], [0.97 * W, w, 0.0]]))
    if M0 is not None:
        for sd, M in M0:
            pc.places.append((sd, M))
        return
    k = len(p.sols) // 2 if getattr(p, "twin", False) else len(p.sols)      # (dos cuerpos: la primera mitad, en uno; la segunda, en el otro)
    for S_ in (p.sols[i:i + k] for i in range(0, len(p.sols), k)):
        B = [s for s in S_ if abs(s.m.N[2]) > 0.9]
        s = min(B, key=lambda s: float(s.m.pos(0.0, 0.0, s.w0)[2]))
        lo, hi = s.C[0].min(0), s.C[0].max(0)
        M = np.eye(4)
        M[:3, 3] = s.m.pos(lo[0], 0.5 * (lo[1] + hi[1]), s.w0) - np.array([0.0, 0.5 * (vs[root] + vs[root + 1]), 0.0])
        pc.place(M, s.both)


def curl_piece(pc, M, W, ang, n, w1=PAPER, ids=None):
    """Lámina fina que se enrolla o se curva: n franjas iguales con el giro total repartido (W = largo que se curva)."""
    p = pc.p
    L = [_line((W * (i + 1) / n, 1), (W * (i + 1) / n, 0), ang / n, "curve", 1, _how("curve", ang / n)) for i in range(n - 1)]
    ch = Chain(_contours(p), L, (n - 1) // 2)
    pc.from_chain(ch, {i: (0.0, w1) for i in range(n)})
    pc.places.append(("", M))


# ------------------------------------------------------------------------------------------------------------ aviones clásicos y alas volantes
def _curve_map(X, q, x0):
    """Los planos clásicos dibujan costados y pisos con la X del avión, sin desarrollar: al curvar la plancha acorta un pelo. Aquí el largo del dibujo es
    el de la plancha y el acortamiento se reparte a los dos lados de x0."""
    X, q = np.asarray(X, float), np.asarray(q, float)
    c = np.r_[0.0, np.cumsum(np.sqrt(np.maximum(np.diff(X) ** 2 - np.diff(q) ** 2, 1e-6)))]
    return c - np.interp(x0, X, c) + x0


class _BentX(v3.Bent):
    """Bent cuyo parámetro u es la X del dibujo (medida desde `u0`)."""

    def __init__(self, X, q, axis, x0, u0=0.0, v0=0.0):
        super().__init__(_curve_map(X, q, x0), q, axis, v0=v0)
        self.s = np.asarray(X, float) - u0


def classic_sols(parts, wc, d, foam, finfo, tramos):
    """Coloca en el avión las piezas de los planos clásicos (los de v3 ya traen sus sólidos). Mismas medidas que `foamboard.py`, y donde los planos dicen
    otra cosa que el diseño (la cola «sobre el fuselaje»), mandan los planos."""
    t, w = foam["thickness"], d["wing"]
    by = {p.id: p for p in parts}
    Sol, Flat = v3.Sol, v3.Flat
    method = foam["wing_method"]
    wc.layers_f = []
    for i, (y0, y1) in enumerate(tramos):
        if f"wing_step_{i + 1}" in by and i == 0:
            wc.layers_f.append((lambda y: fw.step_at(wc, y)) if wc.tech else (lambda y: _f_step(wc, tramos, y)))
        if f"wing_dbl_{i + 1}" in by and i == 0:
            wc.layers_f.append(lambda y: 0.3 if method == "kfm2" else min(wc.spar_pos + 0.12, 0.45))
    if wc.tech and method == "ft_fold":                      # técnicas nuevas: costillas en trozos (rib_2a, rib_2b…)
        for j, y in enumerate(fw.rib_stations(wc), start=1):
            for p in (q for q in parts if q.id == f"rib_{j}" or q.id[:-1] == f"rib_{j}" and q.id[-1] in "abc"):
                O, U, V = (_world(wc, y, a, b)[0] for a, b in ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0)))
                p.sols = [Sol([_arr(p.outline()) + p.lo0], Flat(O, U - O, V - O, (0, 1, 0)), -t / 2, t / 2)]
    elif method == "ft_fold":                                # costillas: de pie en la dirección del vuelo
        L = wc.L
        st = [0.0, L - t]
        if foam["spar"] != "foam_box":
            st = sorted(set([0.0] + [round(u, 2) for u, _ in tramos[1:]] + [L - t] + [round(0.5 * (u + v), 2) for u, v in tramos if v - u > 250]))
        for j, y in enumerate(st):
            p = by.get(f"rib_{j + 1}")
            if p is not None:
                yc = min(max(y, 0.0), L - t) + t / 2
                O, U, V = (_world(wc, yc, a, b)[0] for a, b in ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0)))
                C = [_arr(p.outline()) + p.lo0] + [h + p.lo0 for h in _holes(p)]
                p.sols = [Sol(C, Flat(O, U - O, V - O, (0, 1, 0)), -t / 2, t / 2)]
    rect = lambda p: [_arr(p.outline())] + _holes(p)
    fz, F = None, None
    if not wc.isfw and d["fuselage"]["on"]:
        fz, F = _classic_box(by, wc, d, foam, finfo, Sol, Flat)
    if not wc.isfw:
        # cola: sobre el lomo (caja), sobre la viga o su soporte (pod); sin fuselaje, donde dice el diseño
        h, v = d["htail"], d["vtail"]
        zt = (finfo or {}).get("_top")
        z = zt + t / 2 if zt is not None else h["z"]
        p = by.get("htail") or by.get("htail_half")
        if d.get("_tail"):                                   # cola nueva (foam_tail): sus piezas ya traen su sitio
            return
        if p is not None:
            half = p.id == "htail_half"
            p.sols = [Sol([_arr(p.outline()) + p.lo0], Flat((h["x"], 0, z), (0, 1, 0), (-1, 0, 0), (0, 0, 1)), -t / 2, t / 2, half)]
        if "vtail" in by:
            p = by["vtail"]
            over = min(v["x"] + v["root_chord"], h["x"] + h["root_chord"] * (h["elevator"]["hinge"] if h["elevator"]["on"] else 1.0)) - max(v["x"], h["x"])      # ¿pisa el estabilizador, o va directa sobre el lomo?
            zb = z + t / 2 if h["on"] and over > 15 else (zt if zt is not None else v["z"])
            p.sols = [Sol([_arr(p.outline()) + p.lo0], Flat((v["x"], 0, zb), (1, 0, 0), (0, 0, 1), (0, 1, 0)), -t / 2, t / 2, False)]
        return
    # ala volante: derivas de punta, cápsula y soporte del motor
    L = wc.L
    if "winglet" in by:
        p, W = by["winglet"], d["winglets"]
        s = np.linspace(0, wc.chord(L), 40)
        z0 = float(_world(wc, L, s, _upp(wc, L, s))[:, 2].max())
        X = wc.xle(L) + wc.chord(L) - W["root_chord"]
        p.sols = [Sol([_arr(p.outline()) + p.lo0], Flat((X, L, z0), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0.0, t, True)]
    top = lambda xa, xb, hw: max([float(np.interp(X, q[:, 0], q[:, 2])) for y in np.linspace(0, hw, 4) for q in [_face(wc, y)] for X in np.linspace(xa, xb, 12) if q[0, 0] <= X <= q[-1, 0]] or
                                 [float(_face(wc, 0)[:, 2].max())])
    P = d["pod"]
    if "pod_box" in by:
        p, Hp, Wp = by["pod_box"], P["height"], P["width"]
        z0 = top(P["x"], P["x"] + P["length"], Wp / 2)
        M = np.array([[1, 0, 0, P["x"]], [0, -1, 0, Hp + Wp / 2], [0, 0, -1, z0 + Hp], [0, 0, 0, 1.0]])
        p.prism = [("", M)]
        q = by["pod_cap"]
        C = [_arr(q.outline()) - [Wp / 2 - t, 0]]
        q.sols = [Sol(C, Flat((x, 0, z0), (0, 1, 0), (0, 0, 1), (1, 0, 0)), 0, t, False) for x in (P["x"], P["x"] + P["length"] - t)]
    if "power_pod" in by:
        p, s = by["power_pod"], 40.0
        Lp = _arr(p.outline())[:, 0].max()
        Xn = wc.notch[0] if wc.notch else w["x"] + d["motor"]["x_frac"] * w["root_chord"]
        z0 = top(Xn - 2 * t - Lp, Xn, s / 2)
        p.prism = [("", np.array([[1, 0, 0, Xn - 2 * t - Lp], [0, 1, 0, -1.5 * s], [0, 0, 1, z0], [0, 0, 0, 1.0]]))]
        q = by["pp_firewall"]
        q.sols = [Sol([_arr(q.outline()) + q.lo0] + [h + q.lo0 for h in _holes(q)], Flat((Xn - 2 * t, 0, z0), (0, 1, 0), (0, 0, 1), (1, 0, 0)), 0, 2 * t, False)]


def _face(wc, y):
    x = np.linspace(0, wc.x_be(y), 60)
    return _world(wc, y, x, _upp(wc, y, x))


def _f_step(wc, tramos, y):
    u, v = next(((u, v) for u, v in tramos if u - 1e-6 <= y <= v + 1e-6), tramos[-1])
    return min(0.5, (wc.hinge(0.5 * (u + v)) - 0.08) if wc.ctrl["on"] else 0.5)


def _classic_box(by, wc, d, foam, finfo, Sol, Flat):
    """Caja clásica (o «power pod» con su viga)."""
    t, w = foam["thickness"], d["wing"]
    F = ac.Fus(d["fuselage"], w)
    Lf, ztop, zmin = finfo["_Lf"], F.H / 2, finfo["zmin"]
    X = np.unique(np.r_[np.linspace(0, Lf, 200), F.nose, min(F.xte, Lf)])
    a = np.array([F.ab(x)[0] for x in X])
    zb = np.array([ztop - 2 * F.ab(x)[1] for x in X])
    xm = min(max(w["x"] + 0.5 * w["root_chord"], 0.0), Lf)
    span = lambda p: tuple(float(v) for v in p.where.split("X = ")[1].split(" mm")[0].split(" a "))
    half = lambda x: float(np.interp(x, X, a))
    bot = lambda x: float(np.interp(x, X, zb))
    Xm = _curve_map(X, a, xm)
    at = lambda x: float(np.interp(x, X, Xm))
    cuts = []
    for k in sorted(q for q in by if q.startswith("side_") and not q.startswith("side_key")):
        p = by[k]
        cuts.append(float(p.lo0[0]))
        p.sols = [Sol([_arr(p.outline()) + p.lo0] + [h + p.lo0 for h in _holes(p)], _BentX(X, a, "side", xm, 0.0, zmin), -t, 0.0)]
    for k, p in by.items():
        g = k.rsplit("_", 1)[0]
        if g in ("floor", "top") and p.group == "fuselage":
            u0, u1 = span(p)
            L = _arr(p.outline())[:, 0].max()
            u0 = _exact(u0, L, cuts, wc, d, Lf)
            hw = _arr(p.outline())[:, 1].max() / 2
            C = [_arr(p.outline()) - [0, hw]]
            if g == "floor":
                k_ = (X > u0 - 30) & (X < u0 + L + 30)
                p.sols = [Sol(C, _BentX(X[k_], zb[k_], "floor", u0 + L / 2, u0), 0.0, t, False)]
                p.sols[0].m.X += at(u0 + L / 2) - (u0 + L / 2)
            else:
                p.sols = [Sol(C, Flat((at(u0 + L / 2) - L / 2, 0, ztop - t), (1, 0, 0), (0, 1, 0)), 0.0, t, False)]
        elif g == "former":
            fire = p.qty == 2
            x = 0.0 if fire else (Lf - t - 1 if "pod" in p.name else float(p.where.split("X = ")[1].split(" mm")[0]))
            if not fire and "pod" not in p.name:
                x = w["x"] - 12 if "delante" in p.name else w["x"] + w["root_chord"] + 12
            hw = _arr(p.outline())[:, 0].max() / 2
            C = [_arr(p.outline()) - [hw, 0]] + [h - [hw, 0] for h in _holes(p)]
            z = bot(x) + t
            p.sols = [Sol(C, Flat((at(x), 0, z), (0, 1, 0), (0, 0, 1), (1, 0, 0)), 0.0, (2 if fire else 1) * t, False)]
            if "trasera del pod" in p.name:
                finfo["_rear"] = (z, _arr(p.outline())[:, 1].max())
        elif g == "side_key":
            xs = cuts[int(k.rsplit("_", 1)[1])]
            z = max(bot(xs - 30), bot(xs + 30)) + t + 0.5
            p.sols = [Sol([_arr(p.outline()) + [xs - 30, 0]], _BentX(X, a, "side", xm, 0.0, z), -2 * t, -t)]
        elif g == "floor_key":
            xs = float(p.where.split("X = ")[1].split(" mm")[0])
            hh = _arr(p.outline())[:, 1].max() / 2
            s = (bot(xs + 30) - bot(xs - 30)) / 60
            U = np.array([1.0, 0, s]) / math.hypot(1, s)
            p.sols = [Sol([_arr(p.outline()) - [30, hh]], Flat((at(xs), 0, bot(xs) + t), U, (0, 1, 0), (-U[2], 0, U[0])), 0.0, t, False)]
    finfo["_top"] = ztop
    if foam["fuselage_method"] == "pod":
        x0 = w["x"] + 0.25 * w["root_chord"]
        z, hh = finfo.get("_rear", (0.0, 20.0))
        if "tail_mount" in by:
            dd = finfo["d"]
            zc = z + 0.5 * hh + 0.25 * hh
            p = by["tail_mount"]
            x1 = x0 + finfo["length"]
            p.sols = [Sol([_arr(p.outline())], Flat((x1 - 90, -20, zc + dd / 2), (1, 0, 0), (0, 1, 0)), 0, t, False)]
            finfo["_top"] = zc + dd / 2 + t
            finfo["_tube"] = ((x0, 0, zc), (x1, 0, zc), dd / 2)
        elif "boom_1" in by:
            b, zc = finfo["side"], z + 0.5 * hh
            x = x0
            for k in sorted(q for q in by if q.startswith("boom_") and not q.startswith("boom_key")):
                p = by[k]
                p.prism = [("", np.array([[1, 0, 0, x], [0, 1, 0, -b / 2], [0, 0, 1, zc - b / 2], [0, 0, 0, 1.0]]))]
                x += _arr(p.outline())[:, 0].max()
                key = by.get(k.replace("boom_", "boom_key_"))
                if key is not None:
                    s = _arr(key.outline())[:, 1].max()
                    h = min(2 * t, s)
                    key.sols = [Sol([_arr(key.outline()) - [40, s / 2]], Flat((x, 0, zc), (1, 0, 0), (0, 1, 0)), -h / 2, h / 2, False)]
            finfo["_top"] = zc + b / 2
    return finfo["_top"], F


def _exact(u0, L, cuts, wc, d, Lf):
    """La X exacta donde empieza un piso o un techo (su descripción la da redondeada al mm)."""
    f, w = d["fuselage"], d["wing"]
    c = [0.0] + list(cuts) + [w["x"], w["x"] + w["root_chord"]] + ([f["hatch"]["x0"], f["hatch"]["x0"] + f["hatch"]["len"]] if f["hatch"]["on"] else []) + [Lf - L]
    k = [v for v in c if abs(v - u0) <= 0.51]
    return min(k, key=lambda v: abs(v - u0)) if k else u0


# ------------------------------------------------------------------------------------------------------------ piezas sin sólido en los planos
def _axes(ex, ey, ez, o):
    M = np.eye(4)
    for i, e in enumerate((ex, ey, ez)):
        e = np.asarray(e, float)
        M[:3, i] = e / np.linalg.norm(e)
    M[:3, 3] = o
    return M


def pad_piece(pc, G):
    """Tacos de los montantes: por dentro de la piel (o por la otra cara de la placa), centrados en cada agujero."""
    t, p = pc.t, pc.p
    pc.root = pc.facet(_contours(p))["id"]
    pc.tags = {}
    for kind, side, P in G["ctx"].get("rod_holes", []):
        wc = G["W"][kind]
        s, x, _ = (float(v[0]) for v in wc.S.local(wc.S.to_flat(np.array([P]))))
        q, m = wc.mark(s, side)
        far = 1                                              # en qué cara de esa plancha va: la de arriba del dibujo (w = grosor) o la de abajo
        if wc.method != "ft_fold":
            L = wc.layers(s, x)
            q, far = (L[-1], 1) if side < 0 else (L[0], 0)
        sk = G["done"][id(q)]
        c = np.array(m(x)) - q.lo0
        f = min((f for f in sk.facets if f["w"][1] > 1), key=lambda f: 0.0 if fb._pip_many(c[None], f["C"][0])[0] else float(_bdist(c[None], f["C"][0])[0]))
        M = next(M for sd, M in sk.places if sd == "R") @ facet_mats(sk.json_like())[f["id"]]
        Z = M[:3, 2] * (1 if far else -1)
        X = M[:3, 1]
        O = M[:3, :3] @ np.array([*c, t if far else 0.0]) + M[:3, 3]
        Y = np.cross(Z, X)
        n = len(pc.places)
        pc.place(_axes(X, Y, Z, O - X * 15 - Y * 12), True)
        lim = min([float(wc.world(v, [wc.hinge_at(q, v) * wc.chord(v)], 0.0)[0, 0]) - 2.5 for q in wc.ctrls for v in np.linspace(s - 16, s + 16, 5) if q["sa"] <= v <= q["sb"]] or [1e9])
        for k in range(n, len(pc.places)):
            pc.tags[k] = kind
            if G["skin"].get(id(q), (0, 0, ""))[2] == "top":  # la cara de arriba es otra pieza: el taco va pegado a ella antes de cerrarla
                pc.__dict__.setdefault("tops", set()).add(k)
            pc.__dict__.setdefault("limits", {})[k] = lim        # hasta qué X puede llegar: detrás está la bisagra de un mando
            if f["id"] in getattr(sk, "up", ()):
                pc.__dict__.setdefault("rides", {})[k] = (sk.id, f["id"])


def _wing_lift(G, O, sg, w, t):
    """Cuánto hay que subir una escuadra apoyada en O para que no se clave en el ala que tiene debajo (0 si no hay ala)."""
    P = np.array([O + [a, sg * b, 0.0] for a in (0.0, t) for b in (0.0, w / 2, w)])
    up = 0.0
    for wc in G["W"].values():
        for q in P:
            s, x, z = (float(v[0]) for v in wc.S.local(wc.S.to_flat(np.array([q * [1, 1 if q[1] >= 0 else -1, 1]]))))
            if 0 <= s <= wc.L and 0 <= x <= float(wc.chord(s)):
                h = float(_upp(wc, s, x)) - z
                if 0 < h < 45 and z > float(_low(wc, s, x)) - 12:
                    up = max(up, h)
    return up


def gusset_piece(pc, G):
    """Escuadras de la cola: en el rincón entre la deriva y el estabilizador (o el lomo)."""
    p, t = pc.p, pc.t
    pc.root = pc.facet(_contours(p))["id"]
    fins = [q for q in G["parts"] if getattr(q, "fin", None) is not None]
    tl = G["ctx"].get("tail", {})
    n = p.qty
    if not fins:
        return
    # la que se apoya en el estabilizador (o en su asiento); en una cola en T, por debajo de él
    q = fins[0]
    f, both = q.fin, n == 4
    m = f.map
    under = tl.get("mode") == "t"
    seat = None
    for h in G["parts"]:
        if h.group == "htail" and hasattr(h, "info") and h.id != "vee":
            seat = h
    if seat is not None and not both and not under and tl.get("mode") != "cross" and min(f.zl, f.zr) > seat.info["zc"] + t / 2 + 6:
        seat = None                                          # la deriva va en el lomo, lejos del estabilizador: ahí van las escuadras
    if seat is not None:
        zp = seat.info["zc"]
        z = zp - t / 2 if under else zp + t / 2
        X0 = seat.info["X0"]
        x0 = max(X0, f.xl(z)) + 8
        x1 = min(float(np.interp(z, [w[1] for w in f.hinge], [w[0] for w in f.hinge])) if f.hinge else f.xr(z), f.xr(z))
        c = abs(m.V[2])
        zf = z
        if both:                                             # alto en el plano de la deriva
            B = np.linalg.inv(np.column_stack([m.U, m.V, m.N])) @ (np.array([X0, f.S.y0 or 0.0, z]) - m.O)
            zf = float(B[1])
        X = min(x0 + 0.35 * max(x1 - x0, 0), max(x1 - t - 3, x0))
    else:
        X = f.xl(f.zl) + 0.3 * (f.xr(f.zl) - f.xl(f.zl))
        zf = float(np.interp(X, *np.array(sorted(tuple(v) for v in f.bottom)).T)) if len(f.bottom) else f.zl
        zf = f.zl + (f.zr - f.zl) * 0.3 if abs(f.zr - f.zl) < 20 else zf
        if G["box"] is not None and not G["B"]:
            zf = max(G["box"].z("top", X + k) for k in (0, t))
    up = np.array([0, 0, -1.0 if under else 1.0])
    sides = [1, -1]
    tip = tl.get("fin_host") == "tip"
    for sg in sides:
        if tip:                                              # deriva en la punta: las dos van por dentro, encima y debajo
            O = m.pos(X, zf + (0 if sg > 0 else -t), -t / 2)
            M = _axes((0, -1, 0), (0, 0, sg), (1, 0, 0), O)
        else:
            O = m.pos(X, zf, sg * t / 2)
            if not under:
                O = O + np.array([0.0, 0.0, _wing_lift(G, O, sg, _arr(p.outline()).max(0)[0], t)])
            M = _axes((0, sg, 0), up, (1, 0, 0), O)
        pc.place(M, both)


def film_piece(pc, G):
    """Láminas que no son de espuma: el tubo de escape (enrollado) y el parabrisas (curvado)."""
    p = pc.p
    O = _arr(p.outline()).max(0)
    if p.id == "duct_sheet":
        g = G["box"].edf
        n, r = 24, g["r_e"]
        W = 2 * math.pi * r
        s = W / n
        x1 = g["x"] + g["len"]
        # la franja central abajo, con la cara dibujada hacia dentro
        k = (n - 1) // 2
        M = _axes((0, 1, 0), (-1, 0, 0), (0, 0, 1), (0.0, -(k + 0.5) * s, 0.0))
        M[:3, 3] = [x1 + O[1], -(k + 0.5) * s, g["z"] - r * math.cos(math.pi / n)]
        curl_piece(pc, M, W, 360.0, n)
        return
    ck = G["box"].pit[0] if getattr(G["box"], "pit", None) else None
    x = ck["x0"] if ck else 0.0
    n = 9
    s = O[0] / n
    a = math.radians(24.0)
    M = _axes((0, -1, 0), (math.sin(a), 0, math.cos(a)), (math.cos(a), 0, -math.sin(a)), (x - 14, O[0] / 2, G["box"].z("top", x - 14) - 4))
    curl_piece(pc, M, O[0], 110.0, n)
    if getattr(p, "twin", False):                            # (dos cuerpos: uno en cada cabina)
        ty = G["ctx"]["twin"]
        pc.places = [("", np.block([[M[:3, :3], M[:3, 3:] + [[0], [k * ty], [0]]], [np.zeros((1, 3)), np.ones((1, 1))]])) for k in (1, -1)]


def aux_piece(pc, G, k):
    """Plantillas: no van en el avión. La de decalaje, en su sitio; las demás, delante del morro, de pie sobre la mesa."""
    p, t = pc.p, pc.t
    pc.root = pc.facet(_contours(p))["id"]
    pc.aux = True
    O = _arr(p.outline()).max(0)
    if getattr(p, "jig", None):
        lo = np.asarray(p.jig["contour"]).min(0)
        pc.place(_axes((1, 0, 0), (0, 0, 1), (0, -1, 0), (lo[0], p.jig["y"] + t / 2, lo[1])), True)
        return
    if "cradle" in p.id:                                     # cunas: debajo del ala derecha y tocándola (u = 0 es el borde de ataque; v = 0, la mesa)
        wc = G["W"].get(getattr(p, "wing", None) or "wing")
        s = wc.L * (0.93 if p.id.endswith("_2") else 0.07)
        C = np.array([q for q in _arr(p.outline()) if q[1] > 1])
        P = _world(wc, s, np.clip(C[:, 0], 0, wc.chord(s)), _low(wc, s, np.clip(C[:, 0], 0, wc.chord(s))))
        o = _world(wc, s, [0.0], 0.0)[0]
        pc.places.append(("", _axes((1, 0, 0), (0, 0, 1), (0, -1, 0), (o[0], o[1] + t / 2, float((P[:, 2] - C[:, 1]).min())))))
        return
    x, y, z = G["park"]
    for i in range(p.qty):
        pc.places.append(("" if p.qty == 1 else "RL"[i % 2], _axes((0, 1, 0), (0, 0, 1), (1, 0, 0), (x - 40 * (k + 1), y - O[0] / 2 + (0 if p.qty == 1 else (1 - 2 * i) * (O[0] / 2 + 8)), z))))


# ------------------------------------------------------------------------------------------------------------ todas las piezas
def _rebuild(d, foam):
    """Las piezas de los planos con todo lo que `plans()` no guarda (sólidos, alas, contexto)."""
    ctx = fb._ctx()
    v = ac.is_v3(d)
    if v:
        parts, tramos, finfo = v3.build(d, foam, ctx)
        W = ctx["W"]
    else:
        wc = fb.WingCtx(d, foam)
        if foam.get("wing_tech"):                            # (igual que foamboard._plans)
            foam = dict(foam, wing_method=fw.setup_classic(wc, d, foam).foam["wing_method"])
        parts, tramos = fb.wing_parts(wc, ctx)
        finfo = None
        pod = foam["fuselage_method"] == "pod"
        if not wc.isfw:
            parts += fb.tail_parts(d, foam, pod_boom=pod, tail_w=d["fuselage"]["tail_w"] if d["fuselage"]["on"] and not pod else 0.0)
            if d["fuselage"]["on"]:
                fp, finfo = fb.fuselage_parts(d, wc, foam, ctx, pod=pod)
                parts += fp
                finfo["_Lf"] = finfo["length"]             # (con viga, «length» pasa a ser el largo de la viga)
                if pod:
                    bp, bi = fb.boom_parts(d, foam, ctx, finfo["length"])
                    parts += bp
                    finfo.update(bi)
        else:
            parts += fb.fw_parts(d, wc, foam, ctx)
        W = {"wing": wc}
        if wc.tech:
            foam["wing_method"] = wc.method
        ctx.update(extra3d=[], box=None)
    for i, p in enumerate(parts, start=1):
        p.num = i
        p.clip()
        p.lo0 = np.array(p.bbox()[0], float)
        p.normalize()
        # (paths_equal lo comprueba build_all contra los planos de verdad)
    G = {"v3": v, "d": d, "foam": foam, "ctx": ctx, "parts": parts, "tramos": tramos, "finfo": finfo, "W": W, "box": ctx.get("box"), "B": ctx.get("boom")}
    skin = {}
    for k, wc in W.items():
        if v:
            for y0, y1, ps in wc.tr:
                for q, p in ps.items():
                    skin[id(p)] = (k, wc, q, y0, y1)
        else:
            for i, (y0, y1) in enumerate(tramos):
                for pre, q in (("wing_step_", "step"), ("wing_dbl_", "dbl"), ("wing_top_", "top"), ("wing_", "skin"), ("spar_", "spar")):
                    p = next((p for p in parts if p.id == f"{pre}{i + 1}"), None)
                    if p is not None:
                        skin[id(p)] = (k, wc, q, y0, y1)
        if wc.tech:
            for p, q, y0, y1 in fold_w.parts_of(wc, wc.tr if v else tramos, parts, k):
                skin[id(p)] = (k, wc, q, y0, y1)
    G["skin"] = skin
    if not v:
        for p in parts:
            p.wing = "wing" if p.group in ("wing", "spar", "rib", "key") and not p.id.startswith(("side_key", "floor_key", "boom_key")) else None
        classic_sols(parts, W["wing"], d, foam, finfo, tramos)
    return G


def _build_piece(p, G, naux):
    t = G["foam"]["thickness"]
    pc = Piece(p, t)
    pc.aux, pc.kind = False, "plate"
    sk = G["skin"].get(id(p))
    sols = getattr(p, "sols", None) or []
    if sk:
        k, wc, q, y0, y1 = sk
        m = wc.method if G["v3"] else G["foam"]["wing_method"]
        if wc.tech and m == "ft_fold" and q in ("skin", "top"):
            two = any(r[0] == k and r[2] == "top" and r[3] == y0 for r in G["skin"].values())
            fold_w.skin(_ME, pc, wc, y0, y1, q, two)
        elif q in ("web", "nose", "rear", "front"):
            fold_w.upright(_ME, pc, wc, y0, y1, q, (fold_w.split_id(p.id) or (0, 0, 0))[2], fold_w.host(G, k, y0))
        elif q == "low":
            fold_w.low(_ME, pc, wc, y0, y1, fold_w.split_id(p.id)[2], fold_w.host(G, k, y0))
        elif q == "skin" and m == "ft_fold":
            pc.kind = "skin"
            wing_skin(pc, wc, y0, y1)
        elif q == "spar":
            if getattr(p, "flat", False):
                flat_spar(pc, wc, y0, y1)
            else:
                pc.kind = "spar"
                spar_u(pc, wc, y0, y1)
        else:
            n = {"skin": 0, "step": 1, "dbl": 2 if m == "kfm2" else 1}[q]
            face_up = -1 if q in ("step", "dbl") and any(r["type"] == "remove" for r in p.paths) else 1
            plate_piece(pc, wc, y0, y1, lambda y, x: n * t, face_up, q == "skin")
        return pc
    wing = getattr(p, "wing", None)
    if "key_center" in p.id and wing:
        wc = G["W"][wing]
        pc.kind = "key"
        O = _arr(p.outline())
        um = O[:, 0].max() / 2
        v_c = min(O[np.abs(O[:, 0] - um) < 0.5][:, 1], default=0.0)
        v_e = min(O[O[:, 0] < 0.5][:, 1], default=0.0)
        x0 = 0.08 * wc.chord(0) if G["v3"] and wc.method == "ft_fold" else 0.0
        X = max(wc.xle(0), wc.xle(um))
        key_piece(pc, wc, None, um, (lambda y: x0) if G["v3"] else (lambda y: X - wc.xle(y)), lambda u: v_c + (v_e - v_c) * abs(u - um) / um)
        return pc
    if wing and p.group == "key" and "key_" in p.id:
        wc = G["W"][wing]
        pc.kind = "key"
        j = int(p.id.rsplit("_", 1)[1])
        u = wc.tr[j][0] if G["v3"] else G["tramos"][j][0]
        x0 = 0.08 * wc.chord(u) if G["v3"] and wc.method == "ft_fold" else 0.0
        h_ = _arr(p.outline())[:, 0].max() / 2
        X = max(wc.xle(u) + x0, wc.xle(u + h_))              # es un rectángulo: con flecha se atrasa lo justo para no asomar por delante
        key_piece(pc, wc, u, _arr(p.outline())[:, 0].max() / 2, lambda y: X - wc.xle(y), lambda q: 0.0)
        return pc
    if p.id == "strut_pad":
        pad_piece(pc, G)
        return pc
    if p.id == "tail_gusset" and G["v3"]:
        gusset_piece(pc, G)
        return pc
    if p.id in ("duct_sheet", "windscreen"):
        pc.kind = "film"
        film_piece(pc, G)
        return pc
    if p.group == "template":
        aux_piece(pc, G, naux)
        return pc
    if getattr(p, "prism", None):
        pc.kind = "prism"
        prism_piece(pc, p.prism)
        return pc
    if not sols:
        raise ValueError(f"la pieza «{p.id}» no tiene sitio en el avión")
    if isinstance(sols[0], v3.Skin):
        corner_piece(pc, sols)
        return pc
    if isinstance(sols[0].m, (v3.Bent, v3._Shift)):
        pc.kind = "bent"
        bent_piece(pc)
        return pc
    if len(_scores(p)) >= 2:
        pc.kind = "prism"
        prism_piece(pc)
        return pc
    flat_piece(pc)
    return pc


def _from_plan(G, plan):
    """Lleva a las piezas lo que los planos les añaden al ponerles los servos (ranuras de varillas y cuernos, huecos de la cola), y las deja en las mismas coordenadas (una
    marca que asoma del borde corre el dibujo)."""
    by = {q["id"]: q for q in plan}
    for p in G["parts"]:
        q = by.get(p.id)
        O = q and next((r["pts"] for r in q["paths"] if r["type"] == "cut" and r["closed"]), None)
        if not O or len(O) != len(p.outline()):
            continue
        off = np.subtract(O[0], p.outline()[0])
        if np.abs(_arr(O) - _arr(p.outline()) - off).max() > 0.002:
            continue
        if np.abs(off).max() > 0:
            for i, r in enumerate(p.paths):
                r["pts"] = [[round(x + off[0], 3), round(y + off[1], 3)] for x, y in r["pts"]]
            p.lo0 = p.lo0 - off
            next(r for r in p.paths if r["type"] == "cut" and r["closed"])["pts"] = [list(v) for v in O]
        mine = [c.mean(0) for c in _holes(p)]
        for r in q["paths"]:
            if r["type"] == "cut" and r["closed"] and r.get("hole") and not any(np.abs(_arr(r["pts"]).mean(0) - c).max() < 0.05 for c in mine):
                p.paths.append(dict(r, plan=True))


def pieces(d, foam, plan=None):
    """→ (contexto, [Piece]). plan = las piezas de los planos completos, si el avión lleva servos."""
    G = _rebuild(d, foam)
    if plan:
        _from_plan(G, plan)
    P, naux = [], 0
    G["park"] = (0.0, 0.0, 0.0)
    late = []
    G["done"] = {}
    for p in G["parts"]:
        if p.group == "template" and not getattr(p, "jig", None):
            late.append(p)
            P.append(None)
            continue
        P.append(_build_piece(p, G, 0))
        G["done"][id(p)] = P[-1]
    X = [M @ [*c, 0.0, 1.0] for q in P if q is not None for _, M in q.places for c in q.facets[0]["C"][0]]
    lo = np.min(X, axis=0) if X else np.zeros(4)
    G["park"] = (float(lo[0]) - 30, 0.0, float(lo[2]))
    for p in late:
        P[G["parts"].index(p)] = _build_piece(p, G, naux)
        naux += 1
    return G, P


# ------------------------------------------------------------------------------------------------------------ dónde se pega cada cosa
class Body:
    """Una cara de una copia, colocada en el avión, con sus muestras del canto y de las dos caras."""

    def __init__(self, ci, f, W):
        self.ci, self.fid, self.W = ci, f["id"], W
        self.C, (self.w0, self.w1) = f["C"], f["w"]
        self.R = W[:3, :3]
        self.o = W[:3, 3]
        E, N, K, S = [], [], [], []
        wm = 0.5 * (self.w0 + self.w1)
        for i, P in enumerate(self.C):
            D = np.roll(P, -1, 0) - P
            L = np.hypot(*D.T)
            k = L >= 0.05
            p, D, L = P[k], D[k], L[k]
            n = np.maximum(1, np.ceil(L / 6.0)).astype(int)
            r = np.repeat(np.arange(len(n)), n)
            f_ = (np.arange(len(r)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[r]
            q = np.full((len(r), 3), wm)
            q[:, :2] = p[r] + D[r] * f_[:, None]
            m = np.zeros((len(r), 3))                        # hacia fuera de la espuma (fuera antihorario, agujeros horario)
            m[:, 0], m[:, 1] = D[r, 1] / L[r], -D[r, 0] / L[r]
            E.append(q)
            N.append(m)
            K.append(np.full(len(r), i))
            S.append(L[r] / n[r])
        self.E, self.N, self.K, self.S = np.vstack(E), np.vstack(N), np.concatenate(K), np.concatenate(S)
        lo, hi = self.C[0].min(0), self.C[0].max(0)
        self.step = st = max(5.0, min(16.0, math.sqrt(max(np.prod(hi - lo), 1.0)) / 11))
        g = np.stack(np.meshgrid(np.arange(lo[0] + st / 2, hi[0], st), np.arange(lo[1] + st / 2, hi[1], st)), -1).reshape(-1, 2)
        k = fb._pip_many(g, self.C[0]) if len(g) else np.zeros(0, bool)
        for h in self.C[1:]:
            k = k & ~fb._pip_many(g, h) if len(g) else k
        self.F = g[k]
        self.lab = 0
        P = np.zeros((2 * len(self.C[0]), 3))
        P[:, :2] = np.vstack([self.C[0], self.C[0]])
        P[:, 2] = np.repeat([self.w0, self.w1], len(self.C[0]))
        X = self.world(P)
        self.lo, self.hi = X.min(0), X.max(0)
        self.XE, self.NE = self.world(self.E), self.N @ self.R.T
        self.XF = []
        for w in (self.w0, self.w1):
            q = np.full((len(self.F), 3), w)
            q[:, :2] = self.F
            self.XF.append(self.world(q))

    def world(self, P):
        return np.asarray(P, float) @ self.R.T + self.o

    def local(self, X):
        return (np.asarray(X, float) - self.o) @ self.R          # (R es ortogonal, con o sin reflejo)

    def on(self, uv, grow=0.0):
        """¿Dentro del contorno (y fuera de los agujeros), con `grow` mm de margen?"""
        r = fb._pip_many(uv, self.C[0])
        for h in self.C[1:]:
            r &= ~fb._pip_many(uv, h)
        if grow and not r.all():
            k = np.where(~r)[0]
            r[k] = np.min([_bdist(uv[k], c) for c in self.C], axis=0) <= grow
        return r


def _nearest(uv, P):
    """Punto más cercano del borde de P y normal hacia fuera de ese lado."""
    A, B = P, np.roll(P, -1, 0)
    D = B - A
    L2 = np.maximum((D * D).sum(1), 1e-12)
    k = np.clip(((uv[:, None] - A[None]) * D[None]).sum(2) / L2, 0, 1)
    Q = A[None] + D[None] * k[..., None]
    d = np.hypot(*(uv[:, None] - Q).transpose(2, 0, 1))
    i = d.argmin(1)
    r = np.arange(len(uv))
    n = np.c_[D[i, 1], -D[i, 0]] / np.sqrt(L2[i])[:, None]
    return Q[r, i], n, d[r, i]


def _edge_touch(a, b, tol=TOUCH):
    """Muestras del canto de `a` que tocan `b`. → (índices, puntos en b (n, 3), 'face' | 'edge' | 'hole')."""
    X = a.XE
    k = np.flatnonzero(((X > b.lo - tol) & (X < b.hi + tol)).all(1))
    if not len(k):
        return []
    q = b.local(X[k])
    n = a.NE[k] @ b.R
    out = []
    for w, s in ((b.w0, 1.0), (b.w1, -1.0)):
        j = (np.abs(q[:, 2] - w) <= tol) & (n[:, 2] * s > 0.5)
        if j.any():
            j = np.where(j)[0]
            j = j[b.on(q[j, :2], 1.0)]
            if len(j):
                out.append((k[j], np.c_[q[j, :2], np.full(len(j), w)], "face"))
    j = np.where((q[:, 2] > b.w0 - 0.3) & (q[:, 2] < b.w1 + 0.3) & (np.abs(n[:, 2]) < 0.6))[0]
    if len(j):
        for i, P in enumerate(b.C):
            Q, m, d = _nearest(q[j, :2], P)
            g = (d <= tol) & ((m * n[j, :2]).sum(1) < -0.55)
            if g.any():
                out.append((k[j[g]], np.c_[Q[g], np.clip(q[j[g], 2], b.w0, b.w1)], "hole" if i or a.K[k[j[g]]].min() > 0 else "edge"))
    return out


def _simple(P, e=0.35):
    """Polilínea con los puntos justos (Douglas-Peucker)."""
    P = np.asarray(P, float)
    if len(P) < 3:
        return P
    a, b = P[0], P[-1]
    d = b - a
    L = np.linalg.norm(d)
    r = np.linalg.norm(P - a - np.outer((P - a) @ d / max(L * L, 1e-9), d), axis=1) if L > 1e-6 else np.linalg.norm(P - a, axis=1)
    i = int(np.argmax(r))
    if r[i] <= e:
        return np.array([a, b])
    return np.vstack([_simple(P[:i + 1], e)[:-1], _simple(P[i:], e)])


def _hull(P):
    P = sorted(set(map(tuple, np.round(P, 3))))
    if len(P) < 3:
        return np.array(P)
    H = []
    for S in (P, P[::-1]):
        L = []
        for q in S:
            while len(L) > 1 and (L[-1][0] - L[-2][0]) * (q[1] - L[-2][1]) - (L[-1][1] - L[-2][1]) * (q[0] - L[-2][0]) <= 1e-9:
                L.pop()
            L.append(q)
        H += L[:-1]
    return np.array(H)


def contacts(BA, BB, tol=TOUCH):
    """Contactos entre dos copias: [{len, area, how, a: (cara, pts), b: (cara, pts), n: normal en el mundo de A hacia B}]."""
    out = []
    for a in BA:
        for b in BB:
            if (a.lo > b.hi + tol).any() or (b.lo > a.hi + tol).any():
                continue
            for x, y, sw in ((a, b, False), (b, a, True)):   # canto contra cara / canto contra canto
                for idx, Q, how in _edge_touch(x, y, tol):
                    if sw and how != "face":
                        continue                             # (canto con canto: ya visto desde el otro lado)
                    o = np.argsort(idx)
                    idx, Q = idx[o], Q[o]
                    cut = np.where((np.diff(idx) > 1) | (np.diff(x.K[idx]) != 0))[0] + 1
                    runs = np.split(np.arange(len(idx)), cut)
                    if len(runs) > 1 and idx[0] == 0 and idx[-1] == len(x.E) - 1 and x.K[idx[0]] == x.K[idx[-1]]:      # el contorno da la vuelta
                        runs = [np.r_[runs[-1], runs[0]]] + runs[1:-1]
                    for r in runs:
                        ln = float(x.S[idx[r]].sum())
                        if ln < 3.0:
                            continue
                        P, R_ = x.E[idx[r]], Q[r]
                        if len(r) == 1:                      # un solo punto: medio paso a cada lado
                            t_ = np.array([-x.N[idx[r[0]]][1], x.N[idx[r[0]]][0], 0.0]) * 0.5 * x.S[idx[r[0]]]
                            P = np.array([P[0] - t_, P[0] + t_])
                            R_ = np.array([R_[0] + y.local(x.world(p)) - y.local(x.world(0.5 * (P[0] + P[1]))) for p in P])
                        out.append(_contact(x, P, y, R_, ln, 0.0, how, sw, x.N[idx[r]].mean(0) @ x.R.T))
            g, h, sw = (a, b, False) if a.step <= b.step else (b, a, True)       # (se muestrea la cara más pequeña)
            for wa, na, X in ((g.w0, -1.0, g.XF[0]), (g.w1, 1.0, g.XF[1])):       # cara contra cara
                if not len(g.F):
                    break
                nz = float((g.R[:, 2] * na) @ h.R[:, 2])
                if abs(nz) < 0.85:
                    break
                k = np.where(((X > h.lo - tol) & (X < h.hi + tol)).all(1))[0]
                if len(k) < 2:
                    continue
                q = h.local(X[k])
                for wb, s in ((h.w0, 1.0), (h.w1, -1.0)):
                    if nz * s < 0.85:
                        continue
                    j = np.where(np.abs(q[:, 2] - wb) <= tol)[0]
                    if len(j) < 2:
                        continue
                    j = j[h.on(q[j, :2])]
                    ar = len(j) * g.step ** 2
                    if len(j) < 3 or ar < 60:
                        continue
                    u = _hull(g.F[k[j]])
                    if len(u) < 3:
                        continue
                    u = _simple(np.vstack([u, u[:1]]), 1.0)
                    P = np.c_[u, np.full(len(u), wa)]
                    R_ = h.local(g.world(P))
                    R_[:, 2] = wb
                    out.append(_contact(g, P, h, R_, ar / 30.0, ar, "area", sw, g.R[:, 2] * na))
    return out


def _contact(x, P, y, Q, ln, area, how, sw, n):
    if how != "area":
        k = _keep(P)
        P, Q = P[k], Q[k]
        if how == "face" and np.linalg.norm(x.world(P) - y.world(Q), axis=1).max() > 1.0:       # una cara inclinada toca por una arista del canto, no por el medio
            for w in (x.w0, x.w1):
                P2 = np.c_[P[:, :2], np.full(len(P), w)]
                q = y.local(x.world(P2))
                Q2 = np.c_[q[:, :2], np.full(len(q), Q[0, 2])]
                if np.linalg.norm(x.world(P2) - y.world(Q2), axis=1).max() < np.linalg.norm(x.world(P) - y.world(Q), axis=1).max() - 0.2 and y.on(Q2[:, :2], 1.5).all():
                    P, Q = P2, Q2
    c = {"len": ln, "area": area, "how": how, "a": (x.fid, P), "b": (y.fid, Q), "n": np.asarray(n) / max(np.linalg.norm(n), 1e-9)}
    if sw:
        c["a"], c["b"], c["n"] = c["b"], c["a"], -c["n"]
    c["gap"] = float(np.linalg.norm(x.world(P) - y.world(Q), axis=1).max())
    return c


def _keep(P):
    S = _simple(P)
    return [int(np.argmin(np.linalg.norm(P - s, axis=1))) for s in S]


FEM = {"costilla", "placa", "semiala", "llave", "cuaderna", "tapa", "deriva", "escuadra", "punta", "góndola", "viga", "quilla", "rueda", "boca", "cubierta", "cola", "tabla", "bancada", "zapata", "pata",
       "cuña", "aleta", "tornapunta", "cápsula", "caja", "tira", "capa", "cara", "cuna"}


def _the(name, face=None):
    """«Costilla de raíz» → «la costilla de raíz»."""
    if ": " in name and name.lower().startswith(("ala", "semiala", "canard")):      # «Semiala derecha: cara de abajo» → «la cara de abajo de la semiala»
        base, what = name.split(": ", 1)
        return _the(base, _the(what.replace(" kfm", "")))
    s = name.split(" (")[0] if "(" in name and not name.split(" (")[0].endswith(("Ala", "Tapa")) else name
    for q in (" derecho", " derecha"):
        s = s.replace(q, "")
    w = s.split()[0].lower().rstrip(",:")
    s = s[0].lower() + s[1:]
    if w == "ala":
        s = "el " + s
    else:
        s = ("la " if w in FEM else "el ") + s
    return f"{face} de {s}".replace(" de el ", " del ") if face else s


def _letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def joints_of(cop, P, G):
    """Uniones entre copias por contacto real en el avión montado. cop = [{id, pc, W: {cara: matriz}, step, …}]."""
    B = []
    for i, c in enumerate(cop):
        pc = c["pc"]
        if pc.aux:
            B.append([])
            continue
        B.append([Body(i, f, c["M"] @ c["T"][f["id"]]) for f in pc.facets if f["id"] not in pc.ctrl and f["w"][1] - f["w"][0] > (0.9 if pc.kind != "film" else 0.0)])
    bb = [(np.min([b.lo for b in L], axis=0), np.max([b.hi for b in L], axis=0)) if L else None for L in B]
    J = []
    # la mitad izquierda es el espejo de la derecha: sus contactos son los mismos, cara a cara (se calculan una vez)
    at, twin, seen = {}, {}, {}
    for i, c in enumerate(cop):
        at.setdefault((id(c["pc"]), c["side"]), []).append(i)
    for i, c in enumerate(cop):
        if c["side"] == "L":
            twin[i] = next((j for j in at.get((id(c["pc"]), "R"), []) if np.abs(YM @ cop[j]["M"] - c["M"]).max() < 1e-6), None)
    for i in range(len(cop)):
        for j in range(i + 1, len(cop)):
            if not B[i] or not B[j] or (bb[i][0] > bb[j][1] + TOUCH).any() or (bb[j][0] > bb[i][1] + TOUCH).any():
                continue
            k = (twin.get(i), twin.get(j))
            if None not in k and k in seen:
                C = [{**c, "n": c["n"] * (1, -1, 1)} for c in seen[k]]
            else:
                C = contacts(B[i], B[j])
                if cop[i]["side"] == cop[j]["side"] == "R":
                    seen[(i, j)] = C
            if C:
                J += _pair_joints(i, j, C, cop, G)
    return J, B


def _pair_joints(i, j, C, cop, G):
    a, b = cop[i]["pc"].p, cop[j]["pc"].p
    slot = [c for c in C if c["how"] == "hole"]
    rest = [c for c in C if c["how"] != "hole"]
    out = []
    g = {a.group, b.group}
    ids = {a.id, b.id}
    if rest:
        lid = "hatch" in g or cop[i].get("lid") or cop[j].get("lid") or any("quitable" in p.name or p.id in ("cowl_box", "cowl_front") and "cowl" not in (g - {"cowl"}) and len(g) > 1 for p in (a, b))
        kind = "caliente"
        if lid or "cowl" in g and len(g) > 1:
            kind = "cinta"
        elif "strut" in g and g & {"wing", "fuselage", "float", "key"} and "strut_pad" not in ids:
            kind = "brocheta"
        elif G and all(G["skin"].get(id(p), (0, 0, ""))[2] in ("skin", "step", "dbl", "top", "nose") for p in (a, b)) and all(c["how"] == "edge" for c in rest) and (
                a is b or G["skin"][id(a)][3] != G["skin"][id(b)][3] or not G["skin"][id(a)][1].tech):
            kind = "cinta"                                   # tramos o semialas a tope: los sujetan la llave y la cinta
        out.append((i, j, kind, rest))
    if slot and sum(c["len"] for c in slot) >= 6:
        out.append((i, j, "encaje", slot))
    return out


# ------------------------------------------------------------------------------------------------------------ pasos
def _stages(G, cop, P):
    """Orden de armado (el de los pasos de `/foam`, más menudo): [{title, text, pick(copia), …}]. Cada copia va al primer paso que la pide."""
    d, W, foam, ctx = G["d"], G["W"], G["foam"], G["ctx"]
    box, paper = G["box"], foam["paper"]
    S = []
    sk = lambda c: G["skin"].get(id(c["p"]), (None, None, None))
    ofw = lambda c, k: getattr(c["p"], "wing", None) == k

    def add(title, text, pick, **kw):
        S.append(dict(title=title, text=text, pick=pick, **kw))
    many = len(W) > 1
    for k, wc in W.items():
        lab = wc.label if many else "Ala"
        m = wc.method if G["v3"] else foam["wing_method"]
        rods, has = G["rods"].get(k), {r[2] for r in G["skin"].values() if r[0] == k}
        crad = lambda c, k=k: "cradle" in c["p"].id and (getattr(c["p"], "wing", None) or "wing") == k
        servo = "Primero pasa por dentro el cable del servo hasta el centro del ala: con el ala cerrada ya no entra. " if wc.ctrls else ""
        if wc.tech:
            wc._has_cradle = any(crad(c) for c in cop)
            fold_w.stages(add, wc, k, lab, m, has, rods, crad, sk, ofw, servo, paper, any(c["tag"] == k and c["top"] for c in cop),
                          any(ofw(c, k) and c["p"].group == "rib" for c in cop), any(ofw(c, k) and getattr(c["p"], "bead", None) for c in cop))
        elif m == "ft_fold":
            add(f"{lab}: prepara las láminas", ("Corta las láminas y quita la espuma de la tira rayada del borde de ataque, sin romper el papel de abajo. " if paper else
                "Corta las láminas y quita la espuma de la tira rayada hasta 1 mm del fondo. ") + "Déjalas abiertas sobre la mesa, con las marcas hacia arriba: la mitad donde van el larguero y las costillas es la cara de abajo (intradós) y la otra, la de arriba (extradós).", lambda c, k=k: sk(c)[0] == k and sk(c)[2] == "skin")
            add(f"{lab}: tacos de los montantes", "Pega un taco por dentro en cada agujero de varilla, antes que el larguero. Si uno roza o llega a la bisagra de un mando, córrelo hacia delante o recórtalo: el mando tiene que quedar libre. Si no cabe (ahí va el larguero o el ala es muy fina), no hace falta: ya hay espuma maciza.", lambda c, k=k: c.get("tag") == k)
            add(f"{lab}: larguero", "Dobla las dos paredes y pega el larguero boca abajo sobre las líneas grises de la cara de abajo." if any(sk(c)[2] == "spar" and not getattr(c["p"], "flat", False) and sk(c)[0] == k for c in cop) else
                "Pega el larguero plano sobre las líneas grises de la cara de abajo.", lambda c, k=k: sk(c)[0] == k and sk(c)[2] == "spar")
            add(f"{lab}: larguero de varilla", rods["text"] if rods else "", None, rod=k)
            add(f"{lab}: costillas", "Pega las costillas de pie sobre la cara de abajo, en la dirección del vuelo.",
                lambda c, k=k: ofw(c, k) and c["p"].group == "rib")
            inn = (["el larguero"] if "spar" in has else []) + (["la varilla" if len(rods["L"]) == 1 else "las varillas"] if rods else []) + (["las costillas"] if any(ofw(c, k) and c["p"].group == "rib" for c in cop) else []) + ["el borde de atrás"]
            add(f"{lab}: cierra la cara de arriba", servo + "Pon cola en " + ", en ".join(inn[:-1]) + (" y en " if len(inn) > 1 else "") + inn[-1] + ". Dobla el borde de ataque, pasa la cara de arriba por encima y aprieta contra la mesa."
                + ("" if "spar" in has or rods else " Ojo: aquí el perfil es demasiado fino para un larguero y el ala queda sin él. En «Método» elige una forma de ala nueva o el tubo de carbono."), None, close=k)
        else:
            add(f"{lab}: placa", "Corta las placas del ala y déjalas sobre la mesa.", lambda c, k=k: sk(c)[0] == k and sk(c)[2] == "skin")
            add(f"{lab}: capa del escalón", "Pega la capa del escalón encima, alineada con el borde de ataque.", lambda c, k=k: sk(c)[0] == k and sk(c)[2] == "step")
            add(f"{lab}: larguero de varilla", rods["text"] if rods else "", None, rod=k)
            add(f"{lab}: refuerzo", "Pega el refuerzo encima, alineado con el borde de ataque. Luego lija el borde de ataque redondo.", lambda c, k=k: sk(c)[0] == k and sk(c)[2] == "dbl")
            add(f"{lab}: tacos de los montantes", "Pega un taco en cada agujero de varilla. Si uno no cabe porque ahí ya hay otra pieza, no hace falta.", lambda c, k=k: c.get("tag") == k)
        if G.get("servos"):
            from mech3d import foam_servo
            if k in foam_servo.by_wing(G["servos"]):
                add(f"{lab}: servos", foam_servo.text(G["servos"], k, [q["num"] for q in G["cards"] if q["id"].startswith(f"servo_fairing_{k}_")]), None, servos=k)
        add(f"{lab}: puntas", "Mete la lengüeta de cada punta entre las dos pieles, pégala y lija el canto redondo.", lambda c, k=k: ofw(c, k) and c["p"].id.endswith("tip") and c["p"].group == "wing")
        g = lambda c: c["p"].group == "template" and "gauge" in c["p"].id
        add(f"{lab}: une los tramos", "Junta los tramos de cada semiala y pega sus llaves por debajo, mitad en cada uno. Donde el ala se quiebra, usa la plantilla de ángulo.",
            lambda c, k=k: ofw(c, k) and (c["p"].group == "key" and "center" not in c["p"].id or g(c) and not c["p"].id.endswith("dihedral_gauge")), tram=k)
        add(f"{lab}: une las dos mitades", "Junta las dos semialas por el centro, pega la llave por debajo y pon cinta por arriba y por abajo." + (" La plantilla da el ángulo justo." if any(g(c) for c in cop) else ""),
            lambda c, k=k: (ofw(c, k) or not G["v3"]) and (c["p"].id.endswith("key_center") or g(c)), center=k)
    add("Bisagras de los mandos", "Corta la espuma en diagonal (45°, un «bisel») por cada línea roja, sin tocar el papel de abajo: ese papel es la bisagra. Lija 1 mm en los dos extremos de cada mando (2 mm si el ala va en flecha) para que no rocen: tiene que girar unos 25° arriba y abajo. Luego pon cinta a lo largo, sin cola." if paper else
        "Sin papel: corta cada mando del todo con bisel de 45°, lija 1 mm en sus dos extremos (2 mm si el ala va en flecha) para que no rocen y únelo con cinta por las dos caras. Tiene que girar unos 25° arriba y abajo.", None, hinges=True)
    if any(r[2] == "low" for r in G["skin"].values()):       # mandos en cuña: su V ya se abrió al preparar el ala
        only = not any(q[0] == "bisagra" and "papel de fuera" not in q[1] for c in cop for q in c["pc"].selfj)
        tape = "Pon una cinta a lo largo de la bisagra, por arriba, y mueve el mando: tiene que bajar 25° sin tocar. Si roza, lija sus dos extremos."
        S[-1]["text"] = tape if only else "Los mandos del ala ya tienen su corte. " + tape + " Los demás mandos, cuando les toque, van así. " + S[-1]["text"]
    if G["v3"]:                                              # planos guardados con un método de antes: qué recortar para que los mandos giren
        from mech3d import foam_tail
        S[-1]["text"] = " ".join([S[-1]["text"]] + foam_tail.old_warning_v3(d, foam, ctx))
    side = lambda c: c["p"].id.startswith("side_")
    flat = getattr(box, "flat", 0) if box else 0
    fus = lambda c: c["p"].group == "fuselage" and "quitable" not in c["p"].name
    modes = {c["wc"].kind: c["mode"] for c in box.cross} if box else {}
    thread = any(m == "slot" for m in modes.values()) and not flat or G.get("thread", False)
    over = [W[k].label for k, v in modes.items() if v == "slot"] if box and not flat else []
    tip = "la punta del ala" if not many or not over else "la punta " + " y la ".join("del " + q[0].lower() + q[1:] for q in over)
    pod = "del pod" if any("del pod" in c["p"].name for c in cop) else "del fuselaje"
    add(f"Primer lateral {pod}", (f"Enhebra el lateral por {tip} hasta el centro: después ya no entra. " if thread else "") + (G["no_slot"] + " " if G["no_slot"] else "") + "Déjalo con las líneas grises a la vista: marcan dónde va todo.",
        lambda c: side(c) and c["side"] == "R")
    add("Cuadernas", "Mete las lengüetas de cada cuaderna en las ranuras del lateral y pégala a escuadra. El cortafuegos lleva dos capas.", lambda c: c["p"].id.startswith("former_"))
    add("Piso", "Pega el piso sobre la línea gris de abajo.", lambda c: fus(c) and c["p"].id.startswith("floor") or c["p"].id.startswith("floor_key"))
    add("Placa del tren por dentro", "Pégala ahora, con el fuselaje todavía abierto: luego ya no entra la mano. " + ("Dobla el alambre del tren con las medidas de la lista, pásalo por sus agujeros y átalo YA a la placa con hilo fuerte o bridas." if G["ctx"].get("extra3d") and any(e[0].startswith("wire") for e in G["ctx"]["extra3d"]) else
        "Haz los agujeros del alambre."), lambda c: c.get("indoor"))
    add(f"Segundo lateral {pod}", ("Enhébralo por la otra punta, encaja las lengüetas y pégalo. " if thread else "Encaja las lengüetas y pégalo. ") + "Mira desde arriba que quede recto.", side)
    add("Quilla de cola", "Pégala entre los dos laterales, donde ya no cabe el piso.", lambda c: c["p"].id == "tail_keel")
    tail_ctl = any(c["pc"].ctrl and c["p"].group in ("htail", "vtail", "tail") for c in cop)
    if any(side(c) for c in cop):
        add("Servos y varillas", ("Con el fuselaje aún abierto, coloca los servos de la cola, el receptor y la batería para ver que caben. " + (
            "Pasa ahora las varillas de mando (o sus tubitos) desde los servos hasta donde empieza la viga de la cola: con el techo puesto ya no llega la mano. El resto se coloca al pegar la viga, antes de la cola." if G["B"] or not G["v3"] and foam["fuselage_method"] == "pod" else
            "Pasa ahora las varillas de mando (o sus tubitos) desde los servos hasta la cola: con el techo puesto ya no llega la mano.") if tail_ctl else
            "Con el fuselaje aún abierto, coloca el receptor y la batería para ver que caben, y pasa los cables.") + (" Su bandeja está dibujada en los planos: esta vista no la enseña." if G.get("radio") else ""), None, note="fuselaje")
    lids = [c for c in cop if c.get("lid")]
    add("Techo", "Pega el techo sobre la línea gris de arriba. Curva las franjas azules con la mano.", lambda c: fus(c) and c["p"].id.startswith("top") and not c.get("lid"))
    add("Tapas", "Las tapas no se pegan: sujétalas con imanes o cinta." + (f" «{lids[0]['p'].name}» (pieza {lids[0]['p'].num}) es la tapa de la batería: déjala sin pegar aunque el plano la llame techo." if lids else ""), lambda c: c["p"].group == "hatch" or "quitable" in c["p"].name or c.get("lid"))
    add("Tabla del fuselaje", "Pega las capas una sobre otra encima de una mesa plana.", lambda c: c["p"].id.startswith("profile_"))
    add("Bancada del motor", "Pega la bancada y sus dos escuadras.", lambda c: c["p"].id in ("motor_mount", "mount_gusset"))
    where = {"saddle": "Asienta el ala en el hueco de arriba, centrada.", "bottom": "Encaja el ala en el hueco de abajo, centrada.", "slot": "Centra el ala en su ranura.", None: "Asienta el ala en su sitio, centrada."}
    if box or (G["finfo"] and not G["v3"]):
        for k, wc in W.items():
            lab = wc.label if many else "Ala"
            it = lambda q: q.replace(" el ala ", " el canard ").replace("centrada", "centrado") if lab.lower().startswith("canard") else q
            add(f"{lab}: en su sitio", it(where.get("slot" if G.get("thread") else modes.get(k))) + (" Antes, mete en el fuselaje los cables de los servos del ala." if wc.ctrls and not lab.lower().startswith("canard") else " Antes, mete en el fuselaje el cable de su servo." if wc.ctrls else "") + " Mide que las dos puntas queden a la misma distancia de la cola antes de pegar." + (" No la pegues: sujétala con gomas cruzadas o cinta. Así la quitas para llegar al receptor y a los servos (si prefieres pegarla, hazlo al final, con todo probado)." if k in G["loose_wing"] else ""), None, seat=k)
    B = G["B"]
    add("Montantes", "Quita la espuma rayada, pega ahí la varilla, ciérrala con la tapa y mete los extremos en sus agujeros." + (" Las plantillas dan la distancia entre las alas." if any("stagger" in c["p"].id for c in cop) else ""),
        lambda c: c["p"].group == "strut" and "float" not in c["p"].id or "stagger" in c["p"].id)
    add("Viga de cola" if not (B and B["sides"] == 2) else "Largueros de cola", "Dobla cada caja por las líneas azules, pega la solapa y métela en su sitio." if any(c["p"].id.startswith("boom_1") for c in cop) else ("Pega cada tubo de carbono en su sitio, los dos bien paralelos" if B and B["sides"] == 2 else "Mete el tubo de carbono en su sitio del fuselaje, recto visto desde arriba y desde el lado, y pégalo") + ". Luego pega el soporte de la cola encima de la punta.",
        lambda c: c["p"].group == "boom" and c["p"].id not in ("tail_riser", "tail_bridge") or c["p"].id.startswith("boom_key"))
    add("Apoyo de la cola", "Pega las piezas que levantan o unen la cola." + (f" Al travesaño, pégale por debajo la varilla Ø3, cortada a {G['bridge_rod']:.0f} mm: entra justa entre los dos largueros." if G.get("bridge_rod") else ""), lambda c: c["p"].id in ("tail_riser", "tail_bridge", "v_wedge"))
    typ = d.get("tail", {}).get("type") if G["v3"] else None
    H = ("Estabilizador", "Pégalo centrado y recto: míralo desde atrás." if typ != "t" else "Encájalo en las lengüetas de la deriva, a 90°.", lambda c: c["p"].group == "htail" or c["p"].id == "vtail_jig")
    V = ("Deriva" if not (G["v3"] and d["tail"].get("fins", 1) == 2) else "Derivas", ("Mete las lengüetas de cada una en sus ranuras y pégalas a 90° con una escuadra." if d["tail"].get("fins", 1) == 2 else "Mete las lengüetas en sus ranuras y pégala a 90° con una escuadra.") if G["v3"] else "Pégala de pie en el centro, a 90° con una escuadra.",
         lambda c: c["p"].group == "vtail" and c["p"].id != "vtail_top")
    if any(c["p"].id == "vee" for c in cop):
        H = ("Cola en V", "Apoya las dos mitades en sus plantillas, pega el centro a inglete y luego asienta la cola, igual de inclinada a los dos lados.", H[2])
    elif any(c["p"].id == "htail_half" for c in cop) and G["ctx"].get("tail", {}).get("mode") == "halves":
        H = ("Estabilizador, las dos mitades", "Mete las lengüetas de cada mitad en la ranura de su costado y pégala recta.", H[2])
    if G.get("tail_rod"):
        H = (H[0], (G["tail_rod"]["text"] + " " + H[1]).strip(), H[2])
    if not G["v3"]:                                          # clásicos: hasta dónde se pega la cola para que el elevador y el timón se muevan
        from mech3d import foam_tail
        H = (H[0], " ".join(q for q in (H[1], foam_tail.note(d, foam, "htail"), foam_tail.old_warning(d, foam)) if q), H[2])
        V = (V[0], " ".join(q for q in (V[1], foam_tail.note(d, foam, "vtail")) if q), V[2])
    for q in ((V, H) if typ in ("t", "cruciform") else (H, V)):
        add(*q)
    add("Deriva, parte de arriba", "Pégala sobre el estabilizador, alineada con la de abajo.", lambda c: c["p"].id == "vtail_top")
    add("Escuadras de la cola", "Una a cada lado de la deriva: mantienen el ángulo de 90°.", lambda c: c["p"].id == "tail_gusset")
    add("Derivas de punta", "Pega una en cada punta del ala, de pie, con el borde de atrás alineado.", lambda c: c["p"].group == "winglet")
    nac = lambda c: c["p"].group == "nacelle" or c["p"].id.startswith(("nacelle_", "pylon", "pod_ring"))
    add("Soporte del motor" if any(c["p"].id.startswith("pylon") for c in cop) else "Góndolas de los motores", "Dobla la caja por las líneas azules, pega dentro sus cuadernas y ponla en su sitio." if any(c["p"].id.startswith(("nacelle_u", "pod_box")) for c in cop) else
        "Pega las capas, el cortafuegos y sus escuadras.", nac)
    add("Cápsula de la batería", "Dobla la U por las líneas azules, pega las dos tapas por dentro y sujétala con cinta.", lambda c: c["p"].id in ("pod_box", "pod_cap"))
    add("Soporte del motor", "Dobla la U por las líneas azules y pega detrás las dos capas del cortafuegos.", lambda c: c["p"].id in ("power_pod", "pp_firewall"))
    add("Tubo de escape", "Enrolla la lámina fina, ciérrala con cinta de aluminio y métela detrás de la turbina.", lambda c: c["p"].id == "duct_sheet")
    add("Carenado", "Dobla la caja, pega la solapa y la boca, y sujétalo con cinta: tiene que poder quitarse.", lambda c: c["p"].group == "cowl")
    add("Cabina", "Pega los costados y los cierres, y encima la cubierta curvada.", lambda c: c["p"].group == "canopy")
    add("Montantes de los flotadores de punta", "Pega las dos capas de cada montante con la varilla Ø3 en medio, hundida en la espuma: asoma 9 mm por cada extremo. Pincha el de arriba en el ala y pega el montante bien vertical: luego el flotador sube y encaja en el de abajo.", lambda c: c["p"].id.startswith("tipfloat_strut"))
    add("Aletas flotantes", "Pasa las dos varillas por los agujeros del casco, de lado a lado. Arma cada aleta sobre ellas: cara de abajo, cantos y costillas, y al final la cara de arriba. Sella todas las juntas: no debe entrar agua.", lambda c: c["p"].id.startswith("sponson"))
    add("Flotadores", "Pega costados, fondo, techo y tapas. Sella todas las juntas: no debe entrar agua.", lambda c: c["p"].group == "float")
    add("Patas de los flotadores", "Mete la varilla, cierra cada pata con su tapa y pégalas.", lambda c: c["p"].group == "strut")
    wired = lambda n: any(q["wire_n"] == n for q in G["wires_at"])
    add("Tren", lambda mine, n: ("Pega la placa en su sitio. " if any(c["p"].id.startswith("gear_plate") for c in mine) else "") + ("Dobla el alambre con las medidas de la lista y átalo a su placa con hilo fuerte o bridas, por los agujeros. " if wired(n) else "")
        + ("Pega las capas del patín y luego pégalo debajo de la cola." if any("skid" in c["p"].id for c in mine) else "Pega estas piezas en su sitio." if not any(c["p"].id.startswith("gear_plate") for c in mine) else ""), lambda c: c["p"].group == "gear" and not c["p"].id.startswith("spat"))
    add("Ruedas", lambda mine, n: ("Dobla el alambre con las medidas de la lista y átalo a su placa con hilo fuerte o bridas. " if wired(n) else "") + "Pega las capas de cada rueda, mete un tubito en el centro y pásala por la punta del alambre, con un prisionero a cada lado."
        + (" El carenado va por encima, pegado al alambre." if any(c["p"].id.startswith("spat") for c in mine) else ""), lambda c: c["p"].group in ("wheel", "gear"))
    add("Otras piezas", "Pega estas piezas en su sitio.", lambda c: True)
    add("Motor, batería y equilibrio", ("Mete la turbina por su tapa" if getattr(box, "edf", None) else "Monta los motores" if len(ctx.get("motors", [])) > 1 or any(m.get("both") for m in ctx.get("motors", [])) else "Monta el motor") + ", conecta los servos con sus varillas y pega los cuernos (las palanquitas de los mandos). El avión debe quedar horizontal apoyado en la marca «CG».", None, last=True)
    if ctx.get("twin"):
        ft.fold_steps(G, S)
    return S


def _cited(txt):
    """Números de pieza que cita un paso de los planos."""
    import re
    out = set()
    for q in re.findall(r"piezas? ([\d–, y]+)", txt):
        for a, b in re.findall(r"(\d+)(?:–(\d+))?", q):
            out |= set(range(int(a), int(b or a) + 1))
    return out


ZONE = {"fuselage": (0, 0, 0), "tail": (90, 0, 70), "gear": (0, 0, -110), "wheel": (0, 0, -150), "float": (0, 0, -150), "nacelle": (-70, 0, -50), "cowl": (-110, 0, 0), "canopy": (0, 0, 130), "boom": (70, 0, 0),
        "pod": (0, 0, 230), "strut": (0, 0, 0)}


def _zone(p):
    w = getattr(p, "wing", None)
    if w:
        return w
    if p.group == "winglet":
        return "wing"
    if p.group in ("htail", "vtail") or p.id in ("tail_gusset", "tail_riser", "tail_bridge", "v_wedge"):
        return "tail"
    if p.id.startswith(("nacelle", "pylon", "pod_ring", "pod_pylon")):
        return "nacelle"
    if p.id.startswith("pp_") or p.group == "pod":
        return "pod"
    if p.id.startswith("boom"):
        return "boom"
    return p.group if p.group in ZONE else "fuselage"


def _box_dir(c):
    """El fuselaje de caja se abre como un libro: laterales a los lados, piso hacia abajo, techo hacia arriba. → (por dónde entra, separación)."""
    i, sg = c["p"].id, {"R": 1.0, "L": -1.0}.get(c["side"], 0.0)
    v = lambda x, y, z: np.array([x, y, z], float)
    if i.startswith("side_key"):
        return v(0, sg, 0), v(0, 45 * sg, 0)                 # (va pegada por dentro de su lateral: llega con él)
    if i.startswith("side_"):
        return v(0, sg, 0), v(0, 95 * sg, 0)
    if i.startswith("floor_key"):
        return v(0, 0, 1), v(0, 0, -45)
    if i.startswith("floor"):
        return v(0, 0, -1), v(0, 0, -90)
    if i.startswith("top"):
        lid = c["p"].group == "hatch" or "quitable" in c["p"].name
        return v(0, 0, 1), v(0, 0, 135 if lid else 90)
    if i.startswith("former_") or i == "tail_keel":
        fire = "ortafuegos" in c["p"].name or "Tapa del morro" in c["p"].name
        k = 1 if ".2" in c["id"] else 0
        return v(0, -1, 0), v(((55 + 25 * (1 - k)) * (1 if "trasero" in c["p"].name else -1)) if fire else 0, 0, 0)
    return None


def _explode(G, cop, J, order):
    """Hacia dónde y cuánto se aparta cada copia: su grupo se aleja del fuselaje y, dentro del grupo, cada pieza se separa de la que la sujeta."""
    box = G["box"]
    off = {k: np.array(v, float) for k, v in ZONE.items()}
    zf = 0.5 * (float(box.top[:, 1].max()) + float(box.bot[:, 1].min())) if box else 0.0
    zs = sorted(G["W"], key=lambda k: float(_world(G["W"][k], 0.0, [0.0], 0.0)[0, 2]))
    for i, k in enumerate(zs):
        z = float(_world(G["W"][k], 0.0, [0.0], 0.0)[0, 2])
        off[k] = np.array([0.0, 0.0, (1 if z >= zf else -1) * (110.0 + 40 * i)]) if len(zs) == 1 else np.array([0.0, 0.0, 170.0 * (i - 0.5 * (len(zs) - 1)) + (40 if z >= zf else -40)])
    link = {}
    for i, j, kind, C in J:
        D = [c for c in C if not any(cop[q]["pc"].kind == "skin" and c[k][0] in cop[q]["pc"].up for q, k in ((i, "a"), (j, "b")))]
        if not D:                                            # el extradós se cierra después: no manda en cómo entra lo de dentro
            continue
        C = D
        n = max(C, key=lambda c: c["len"])["n"]
        ln = sum(c["len"] for c in C)
        m = sum(c["n"] * c["len"] for c in C) / max(ln, 1e-9)
        if np.linalg.norm(m) < 0.55:                         # encajada por lados opuestos (una tapa dentro de su caja): sale por su propia cara
            small = max((i, j), key=lambda q: -np.ptp(cop[q]["X"], axis=0).max())
            v = cop[small]["M"][:3, 2]
            v = v * (1 if v @ (cop[small]["X"].mean(0) - cop[i + j - small]["X"].mean(0)) >= 0 else -1)
            n = v if small == j else -v
        link.setdefault(i, []).append((j, ln, -n))           # normal de j hacia i: hacia ahí se aparta i
        link.setdefault(j, []).append((i, ln, n))
    done = {}
    for i in order:
        c = cop[i]
        z = _zone(c["p"])
        L = [q for q in link.get(i, []) if q[0] in done and _zone(cop[q[0]]["p"]) == z]
        sg = {"R": 1.0, "L": -1.0}.get(c["side"], 0.0)
        fx = _box_dir(c) if z == "fuselage" else None
        if fx is not None:
            c["dir"], e = fx
        elif not L:
            e = off[z] + np.array([0.0, sg * (45.0 if z in G["W"] else 60.0), 0.0])
            c["dir"] = np.array([0.0, 0.0, 1.0])
            A = [] if c["pc"].kind == "skin" else [q for q in link.get(i, []) if q[0] in done]
            if A:
                c["dir"] = max(A, key=lambda q: q[1])[2]
        else:
            j, _, n = max(L, key=lambda q: q[1])
            c["dir"] = n
            X = c["X"]
            D = min(max(35.0 + 0.25 * float(np.ptp(X @ n)), 40.0), 120.0)
            e = done[j] + n * D
        f = getattr(c["p"], "fin", None)
        if f is not None:                                    # una deriva baja sobre sus lengüetas, o entra de lado si va en la punta
            n = c["M"][:3, :3] @ np.array([0.0, 1.0, 0.0])
            n = np.array([0.0, sg, 0.0]) if G["ctx"].get("tail", {}).get("fin_host") == "tip" else n
            e = e - c["dir"] * (c["dir"] @ e) + n * abs(float(c["dir"] @ e)) if L else e
            c["dir"] = n
        done[i] = e
        c["explode"] = e


# ------------------------------------------------------------------------------------------------------------ por dónde entra cada pieza
SWEEP = np.r_[3.0, 5.0, np.arange(8.0, 162.0, 3.0)]                          # distancias a las que se mira si la pieza choca al entrar (menos que el grosor de una lámina)


def _foam_of(c):
    """Caras de espuma de una copia ya montada, listas para preguntar «¿este punto está dentro?»."""
    if "foam" not in c:
        c["foam"] = []
        for f in c["pc"].facets:
            if f["w"][1] - f["w"][0] > 1:
                W, O = c["M"] @ c["T"][f["id"]], _arr(f["C"][0])
                V = np.vstack([np.c_[O, np.full(len(O), w)] for w in f["w"]]) @ W[:3, :3].T + W[:3, 3]
                c["foam"].append((f, W, V.min(0), V.max(0), c["pc"].kind == "skin" and f["id"] in c["pc"].up))
    return c["foam"]


def _probe(c, n=22):
    """Unos cuantos puntos del corazón de la espuma de una copia (en el plano de cada cara, para poder moverla)."""
    if c.get("probe_n") != n:
        c["probe_n"] = n
        Q = []
        A = sum(abs(fb._area(_arr(f["C"][0]))) for f, *_ in _foam_of(c)) or 1.0
        for f, W, *_ in _foam_of(c):
            O = _arr(f["C"][0])
            lo, hi = O.min(0), O.max(0)
            h = max(2.5, math.sqrt(A / n / 9))               # rejilla fina…
            m = np.maximum(1, np.ceil((hi - lo) / h)).astype(int)
            u, v = (lo[i] + (hi[i] - lo[i]) * (np.arange(m[i]) + 0.5) / m[i] for i in (0, 1))
            P = np.c_[np.repeat(u, len(v)), np.tile(v, len(u))]
            k = fb._pip_many(P, O) & (_bdist(P, O) > 1.5)
            for H in f["C"][1:]:
                k &= ~fb._pip_many(P, _arr(H))
            P = np.c_[P[k], np.full(int(k.sum()), 0.5 * sum(f["w"]))]
            T = c["T"][f["id"]]
            Q.append(P @ T[:3, :3].T + T[:3, 3])
        Q = np.vstack(Q) if Q else np.zeros((0, 3))
        m = min(len(Q), int(n * 1.3))                        # …y de ella, unos pocos bien salteados (en fila se cuela una pared de 5 mm)
        c["probe"] = Q[np.unique(((np.arange(m) * 0.6180339887 + 0.13) % 1.0 * len(Q)).astype(int))] if m else Q
    return c["probe"]


def _inside(P, c, opened=False, e=1.0):
    """¿Qué puntos caen dentro de la espuma de la copia c? `opened` = el extradós aún no se ha cerrado."""
    r = np.zeros(len(P), bool)
    for f, W, lo, hi, up in _foam_of(c):
        if opened and up:
            continue
        k = np.where(~r & (P > lo).all(1) & (P < hi).all(1))[0]
        if not len(k):
            continue
        Y = (P[k] - W[:3, 3]) @ W[:3, :3]
        q = (Y[:, 2] > f["w"][0] + e) & (Y[:, 2] < f["w"][1] - e)
        k, Y = k[q], Y[q, :2]
        if not len(k):
            continue
        q = fb._pip_many(Y, _arr(f["C"][0]))
        for H in f["C"][1:]:
            q &= ~fb._pip_many(Y, _arr(H))
        if q.any():
            q[q] = _bdist(Y[q], f["C"][0]) > e
        r[k[q]] = True
    return r


def _blocked(P, d, others):
    """Parte de la pieza (0..1) que atravesaría espuma ya puesta si llega desde el lado `d`."""
    if not len(P):
        return 0.0
    n = len(P)
    r = np.zeros(n, bool)                                    # (lo que ya montado pisa a otra pieza es un choque del plano, venga por donde venga)
    lo, hi = P.min(0), P.max(0)
    for c, opened in others:
        if (c["lo"] < hi).all() and (c["hi"] > lo).all():
            r |= _inside(P, c, opened, min(1.0, 0.2 * c["pc"].t))
    P = P[~r]
    if not len(P):
        return 0.0
    k = (np.arange(len(P)) * 0.6180339887) % 1.0 * 3.0       # (cada punto a distancias algo distintas: una placa plana no se salta otra)
    Q = (P[None] + (SWEEP[:, None] + k)[:, :, None] * np.asarray(d, float)).reshape(-1, 3)
    lo, hi = Q.min(0), Q.max(0)
    r = np.zeros(len(Q), bool)
    for c, opened in others:
        if (c["lo"] < hi).all() and (c["hi"] > lo).all():
            r |= _inside(Q, c, opened, min(1.0, 0.2 * c["pc"].t))
    return float(r.reshape(len(SWEEP), -1).any(0).sum()) / n


def _way(P, d, others, cand, blocked=None):
    """La dirección de siempre si está libre; si no, la más libre de las candidatas (a igualdad, la primera)."""
    d = np.asarray(d, float) / max(np.linalg.norm(d), 1e-9)
    blocked = blocked or _blocked
    b = blocked(P, d, others)
    if b <= 0.05:
        return d
    best = (b - 0.02, d)
    for n, q in enumerate(cand):
        q = np.asarray(q, float)
        v = blocked(P, q, others) + 0.01 * n
        if v < best[0]:
            best = (v, q)
        if v < 0.01 * n + 1e-9:
            break
    return best[1]


def _arrivals(G, cop, Q):
    """Alas, flotadores y góndolas se arman aparte y llegan ENTEROS al avión en el paso que los une al fuselaje. → {copia: (paso, subconjunto)}."""
    zone = [c["tag"] or _zone(c["p"]) for c in cop]          # (un taco es de su ala)
    if "fuselage" not in zone or not G["v3"] and not G["finfo"]:      # (un ala volante no llega a ningún sitio: la cápsula y el motor llegan a ella)
        return {}
    box = G["box"]
    thread = {c["wc"].kind for c in box.cross if c["mode"] == "slot"} if box and not getattr(box, "flat", 0) else set(G["W"]) if G.get("thread") else set()
    sub = [not c["pc"].aux and (z in G["W"] and z not in thread or z in ("float", "nacelle")) for c, z in zip(cop, zone)]
    up = list(range(len(cop) + 1))                           # (el último nodo es el avión)

    def find(i):
        while up[i] != i:
            i = up[i]
        return i
    core = len(cop)
    for i, s in enumerate(sub):
        if not s:
            up[i] = core
    at = {id(c): i for i, c in enumerate(cop)}
    out, done = {}, set()
    for n in sorted({q["step"] for q in Q}):
        before = {i: find(i) for i, s in enumerate(sub) if s}
        for q in Q:
            if q["step"] == n:
                a, b = find(at[id(q["a"])]), find(at[id(q["b"])])
                if a != b:
                    up[a if a != core else b] = b if a != core else core
        for i in before:
            if i not in done and cop[i]["step"] <= n and find(i) == core:
                done.add(i)
                if cop[i]["step"] < n:
                    out[i] = (n, before[i])
    return out


def _entries(G, cop, Q, close):
    """Ajusta `dir` de cada copia para que no atraviese lo ya puesto, y busca por dónde llega cada subconjunto. → [{paso, copias, dir}]"""
    arr = _arrivals(G, cop, Q)
    for c in cop:
        c["lo"], c["hi"] = c["X"].min(0), c["X"].max(0)
    solid = [c["p"].foam and not c["pc"].aux for c in cop]

    def there(n, mine, me=()):
        """Lo que ya está puesto justo antes del paso n para quien pertenece al subconjunto `mine` (None = el avión)."""
        L = []
        for j, c in enumerate(cop):
            g = arr.get(j)
            if not solid[j] or c["p"].group == "hatch" or j in me or c["step"] >= n or (g if g and g[0] >= n else None) != mine:
                continue
            L.append((c, c["pc"].kind == "skin" and close.get(getattr(c["p"], "wing", None) or "wing", 0) > n - 1e-6 and n != close.get(getattr(c["p"], "wing", None) or "wing")))
        return L
    twin = {}
    Y = np.array([1.0, -1.0, 1.0])
    for i in sorted(range(len(cop)), key=lambda i: cop[i]["side"] == "L"):
        c = cop[i]
        if not solid[i] or c["pc"].kind == "skin" or c["p"].id.startswith("side_"):      # (un lateral entra siempre por su lado, aunque haya que enhebrarlo en el ala)
            continue
        k = c["id"].replace("_L", "_R")
        if c["side"] == "L" and k in twin:                   # las dos semialas, igual
            c["dir"] = twin[k] * Y
            continue
        g = arr.get(i)
        P = _probe(c) @ c["M"][:3, :3].T + c["M"][:3, 3]
        sg = -1.0 if c["side"] == "L" or not c["side"] and c["X"][:, 1].mean() < -2 else 1.0
        if c["p"].group == "canopy" and c["dir"][2] < -0.5:
            c["dir"] = np.array([0.0, 0.0, 1.0])             # (la cabina va encima)
        if c["p"].group == "wheel" or c["p"].id.startswith("spat"):
            c["dir"] = np.array([0.0, sg, 0.0])
        if getattr(c["p"], "role", None) in ("low", "front"):
            c["dir"] = np.array([0.0, 0.0, -1.0])            # (el mando se cierra con el ala boca abajo)
        Z = [(0, 0, 1), (0, 0, -1)] if c["dir"][2] > -0.5 else [(0, 0, -1), (0, 0, 1)]
        c["dir"] = _way(P, c["dir"], there(c["step"], g if g and g[0] >= c["step"] else None, (i,)), [(0, sg, 0), *Z, (-1, 0, 0), (1, 0, 0), (0, -sg, 0)])
        if c["side"] == "R":
            twin[c["id"]] = c["dir"]
    box = G["box"]
    low = {c["wc"].kind for c in box.cross if c["mode"] == "bottom"} if box else set()
    T = {}
    for i, g in arr.items():
        T.setdefault(g, []).append(i)
    out = []
    for (n, _), L in sorted(T.items(), key=lambda q: (q[0][0], q[1][0])):
        P = np.vstack([_probe(cop[i], 60) @ cop[i]["M"][:3, :3].T + cop[i]["M"][:3, 3] for i in L if solid[i]] or [np.zeros((0, 3))])
        F = np.vstack([[c["lo"], c["hi"]] for c in cop if _zone(c["p"]) == "fuselage"])
        k = (P[:, :2] > F.min(0)[:2]).all(1) & (P[:, :2] < F.max(0)[:2]).all(1)      # sólo choca lo que pasa por el fuselaje
        P = P[k] if k.sum() >= 5 else P
        P = P[:: max(1, len(P) // 90)]
        z = {_zone(cop[i]["p"]) for i in L}
        d = (0, 0, -1) if z & low or z & {"float"} else (0, 0, 1)
        me = [(cop[i], False) for i in L if solid[i]]
        rest = there(n + 1, None, {i for i, g in arr.items() if g[0] == n})
        body = [_probe(c) @ c["M"][:3, :3].T + c["M"][:3, 3] for c, _ in rest if _zone(c["p"]) == "fuselage"]

        def both(P, d, others):                              # el ala contra el fuselaje y cada pieza del fuselaje contra el ala
            return max([_blocked(P, d, others)] + [_blocked(Q, [-v for v in d], me) for Q in body])
        out.append({"n": n, "copies": [cop[i]["id"] for i in L], "dir": _way(P, d, rest, [(0, 0, -d[2]), (0, 1, 0), (-1, 0, 0), (1, 0, 0)], both)})
    return out


def _indoors(cop):
    """Placas del tren que quedan dentro del fuselaje: con el piso debajo y el techo (o el ala) encima ya no entran."""
    for c in cop:
        c["lo"], c["hi"] = c["X"].min(0), c["X"].max(0)
    low = [(c, False) for c in cop if c["p"].id.startswith("floor") or c["p"].group == "wing"]
    top = [(c, False) for c in cop if c["p"].id.startswith("top") or c["p"].group in ("wing", "hatch")]
    side = [(c, False) for c in cop if c["p"].id.startswith("side_")]
    P0 = {}
    for c in cop:
        if c["p"].id.startswith("gear_plate"):
            P = _probe(c) @ c["M"][:3, :3].T + c["M"][:3, 3]
            f = [_blocked(P, d, L) for d, L in (((0, 0, -1), low), ((0, 0, 1), top), ((0, 1, 0), side), ((0, -1, 0), side))]
            P0[c["p"].id] = P0.get(c["p"].id, False) or min(f) > 0.05
    for c in cop:
        c["indoor"] = P0.get(c["p"].id, False)               # (las dos capas, juntas)


def _closed_hole(G, cop):
    """¿El ala cruza el fuselaje por un hueco cerrado de los costados? (en los clásicos; en v3 ya lo dice la caja). Entonces no entra ni por arriba ni por
    abajo: hay que enhebrar los costados por las puntas del ala."""
    if G["box"]:
        return False
    W = [(c, False) for c in cop if c["p"].foam and _zone(c["p"]) in G["W"]]
    P = [_probe(c, 200) @ c["M"][:3, :3].T + c["M"][:3, 3] for c in cop if c["p"].id.startswith("side_") and c["side"] == "R"]
    return bool(W and P) and all(max(_blocked(Q, (0, 0, z), W) for Q in P) > 0.01 for z in (1.0, -1.0))


def _no_slot(G):
    """Clásicos con el ala a media altura y los planos de antes: si la unión de los laterales cae en la ranura del ala, el plano no la dibuja. → aviso o ''"""
    if G["v3"] or not G["finfo"] or G["foam"]["fuselage_method"] == "pod":
        return ""
    wc, F = G["W"]["wing"], ac.Fus(G["d"]["fuselage"], G["d"]["wing"])
    X, zu, zl, _ = fb._wing_side_cut(wc, F)
    k = (X > 0) & (X < G["finfo"]["_Lf"])
    if not k.any() or (zu[k] >= F.H / 2 - 0.5).any() or (zl[k] <= np.array([F.H / 2 - 2 * F.ab(x)[1] for x in X[k]]) + 0.5).any():
        return ""
    m = 0.5 * (X[0] + X[-1])
    for p in G["parts"]:
        if p.id.startswith("side_") and "key" not in p.id and any((h + p.lo0)[:, 0].min() < m < (h + p.lo0)[:, 0].max() for h in _holes(p, False)):
            return ""
    return (f"Ojo: a este plano le falta el hueco del ala en los costados, porque ahí cae la unión de los laterales. Antes de armarlos, córtalo tú en los dos lados, de {X[0]:.0f} a {X[-1]:.0f} mm desde el morro y con la forma de la costilla de raíz: "
            "si no, el ala no entra.")


def _hand_slot(G, cop):
    """El ala con los costados donde la ranura se corta a mano (`_no_slot`): la línea en que cada costado cruza la cara de abajo."""
    F, X, out = ac.Fus(G["d"]["fuselage"], G["d"]["wing"]), None, []
    X = fb._wing_side_cut(G["W"]["wing"], F)[0]
    x = np.linspace(X[0] + 6, X[-1] - 6, 60)
    for i, a in enumerate(cop):
        if G["skin"].get(id(a["p"]), (0, 0, ""))[2] != "skin":
            continue
        for j, b in enumerate(cop):
            if not b["p"].id.startswith("side_") or "key" in b["p"].id or b["side"] != a["side"]:
                continue
            y = np.array([F.ab(v)[0] - G["foam"]["thickness"] / 2 for v in x]) * (1 if a["side"] == "R" else -1)
            got = {}
            for f in a["pc"].facets:
                if f["id"] in getattr(a["pc"], "up", ()) or f["id"] in a["pc"].ctrl:
                    continue
                W = a["M"] @ a["T"][f["id"]]
                n, o = W[:3, 2], W[:3, 3] + W[:3, 2] * f["w"][0]
                P = np.c_[x, y, o[2] - ((x - o[0]) * n[0] + (y - o[1]) * n[1]) / n[2]]
                A = (P - W[:3, 3]) @ W[:3, :3]
                k = fb._pip_many(A[:, :2], f["C"][0])
                for g in b["pc"].facets if k.any() else ():
                    V = b["M"] @ b["T"][g["id"]]
                    B = (P - V[:3, 3]) @ V[:3, :3]
                    h = np.flatnonzero(k & fb._pip_many(B[:, :2], g["C"][0]))
                    if len(h) > 1:
                        e = [h[0], h[-1]]
                        got[(f["id"], g["id"])] = {"a": (f["id"], A[e]), "b": (g["id"], B[e]), "how": "edge", "area": 0.0, "len": float(np.linalg.norm(P[e[1]] - P[e[0]])), "n": np.array([0.0, 0.0, -1.0])}
            if got:
                out.append((i, j, "caliente", list(got.values())) if i < j else (j, i, "caliente", [{**c, "a": c["b"], "b": c["a"], "n": -c["n"]} for c in got.values()]))
    return out


def _lids(G, cop):
    """Clásicos: el plano manda «la tapa de batería sólo con imanes o cinta», pero si el hueco empieza a menos de 2 cm del morro llama «Techo 1» a la
    pieza que lo tapa. Esa pieza va sin pegar."""
    ht = (G["d"].get("fuselage") or {}).get("hatch") or {}
    if G["v3"] or not ht.get("on") or not G["finfo"] or any("quitable" in c["p"].name for c in cop):
        return
    a, b = ht["x0"], ht["x0"] + ht["len"]
    L = [(min(b, float(c["X"][:, 0].max())) - max(a, float(c["X"][:, 0].min())), c) for c in cop if c["p"].id.startswith("top_")]
    ov, c = max(L, key=lambda q: q[0], default=(0.0, None))
    if ov > 0.7 * ht["len"] and np.ptp(c["X"][:, 0]) < 1.7 * ht["len"]:
        c["lid"] = True


def _loose_wing(G, cop, J):
    """Alas que van con gomas o cinta: las de los clásicos (así lo dicen los planos) y las de un fuselaje sin ninguna tapa que abrir."""
    G["loose_wing"] = set()
    if G.get("thread") or not any(c["p"].id.startswith("side_") for c in cop):
        return
    open_ = any(c.get("lid") or c["p"].group == "hatch" or "quitable" in c["p"].name for c in cop)
    if G["box"]:
        modes = {c["wc"].kind: c["mode"] for c in G["box"].cross}
        G["loose_wing"] = set() if open_ else set(list(k for k, m in modes.items() if m in ("saddle", "bottom"))[:1])
    else:
        G["loose_wing"] = {"wing"}
    fus = lambda p: getattr(p, "wing", None) is None and p.group in ("fuselage", "former", "hatch", "key", "pod")
    for n, (i, j, kind, C) in enumerate(J):
        a, b = cop[i]["p"], cop[j]["p"]
        if kind == "caliente" and any(getattr(x, "wing", None) in G["loose_wing"] and fus(y) for x, y in ((a, b), (b, a))):
            J[n] = (i, j, "cinta", C)


def _trim_pads(cop):
    """Los tacos se giran sobre su agujero para pisar lo menos posible el larguero, las costillas y los otros tacos; si llegan a la bisagra de un mando,
    se corren hacia delante (el agujero queda descentrado)."""
    for c in cop:
        c["lo"], c["hi"] = c["X"].min(0), c["X"].max(0)
    for i, c in enumerate(cop):
        if c["p"].id != "strut_pad" or c["side"] == "L":
            continue
        near = [q for j, q in enumerate(cop) if j != i and q["p"].foam and not q["pc"].aux and q["p"].group != "strut" and (q["lo"] < c["hi"] + 12).all() and (q["hi"] > c["lo"] - 12).all()]
        near += [q for q in cop[:i] if q["p"].id == "strut_pad" and q["side"] == c["side"]]
        P = np.array([[u, v, w, 1.0] for u in np.linspace(1.5, 28.5, 10) for v in np.linspace(1.5, 22.5, 8) for w in (1.2, c["pc"].t / 2, c["pc"].t - 1.2)])
        best = None
        for a in (0, 90, 45, -45, 30, -30, 60, -60):
            s, k = math.sin(math.radians(a)), math.cos(math.radians(a))
            R = np.eye(4)
            R[:2, :2] = [[k, -s], [s, k]]
            R[:2, 3] = np.array([15.0, 12.0]) - R[:2, :2] @ [15.0, 12.0]
            X = P @ (c["M"] @ R)[:3].T
            over = float((np.array([[u, v, w, 1.0] for u in (0, 30) for v in (0, 24) for w in (0, c["pc"].t)]) @ (c["M"] @ R)[0]).max()) - c["limit"]
            if over > 0:
                n = c["M"][:3, :3].T @ np.array([-1.0, 0, 0])      # hacia delante, sin salirse de la piel
                n[2] = 0.0
                S = np.eye(4)
                S[:3, 3] = n / max(np.linalg.norm(n), 1e-9) * min(over / max(np.linalg.norm(n), 0.3), 11.0)
                R = S @ R
                X = P @ (c["M"] @ R)[:3].T
            r = np.zeros(len(X), bool)
            for q in near:
                r |= _inside(X, q, False, 0.6)
            v = float(r.mean()) + (0.0 if a == 0 else 0.004 if a == 90 else 0.02) + (0.003 * min(over, 11.0) + 0.05 * max(over - 11.0, 0.0) if over > 0 else 0.0)
            if best is None or v < best[0] - 1e-9:
                best = (v, R)
            if best[0] < 1e-9:
                break
        for q in [c] + [q for q in cop if q["p"].id == "strut_pad" and q["id"] == c["id"].replace("_R", "_L") and q is not c]:
            L = (q["X"] - q["M"][:3, 3]) @ q["M"][:3, :3]
            q["M"] = q["M"] @ best[1]
            q["X"] = L @ q["M"][:3, :3].T + q["M"][:3, 3]
            q["lo"], q["hi"] = q["X"].min(0), q["X"].max(0)
            q.pop("foam", None)


# ------------------------------------------------------------------------------------------------------------ respuesta
def _r(v, n=3):
    v = np.round(np.asarray(v, float), n) + 0.0
    return v.tolist()


def _sheet_maps(pl):
    """{id de pieza: [(plancha, matriz local → plancha, espejo)]} leído del acomodo de los planos."""
    by = {p["id"]: p for p in pl["parts"]}
    out = {}
    for i, sh in enumerate(pl["sheets"]):
        for q in sh["parts"]:
            p = by[q["id"]]
            w, h = _box_of(p["paths"])
            k = next(k for k, r in enumerate(p["paths"]) if r["type"] == "cut" and r["closed"])
            B = np.array([[0, 0], [1, 0], [0, 1], p["paths"][k]["pts"][0]], float)
            R = fb._rot_pts(B, w, h, q["rotation"], q["mirror"])
            M = np.eye(4)
            M[:2, 0], M[:2, 1] = R[1] - R[0], R[2] - R[0]
            M[:2, 3] = R[0] + np.array(q["paths"][k]["pts"][0]) - R[3]
            out.setdefault(q["id"], []).append((i, M, bool(q["mirror"])))
    return out


def _box_of(paths):
    A = np.array([v for q in paths if q["type"] != "text" for v in q["pts"]], float)
    return A.max(0) - A.min(0)


def _misma(a, b):
    """La misma pieza, aunque su dibujo empiece unas décimas más allá: en el plano, una raya de referencia que asoma por el borde corre el origen (0,2 mm en el techo de atrás de algún avión pequeño)."""
    if len(a) != len(b):
        return False
    q = np.asarray(a, float) - np.asarray(b, float)
    return bool(np.abs(q[0]).max() < 0.5 and np.abs(q - q[0]).max() < 0.02)


def fold(raw, radio=False):
    """Respuesta completa (dict) para el diseño `raw`. radio = el diseño lleva servos y mandos (sus huecos sólo salen en los planos)."""
    d, foam = fb.design_and_foam(raw)
    pl = fb.plans(raw)
    G, P = pieces(d, foam, pl["parts"] if radio else None)
    G["radio"] = radio
    pl = dict(pl, parts=[q for q in pl["parts"] if q["group"] != "radio"], cards=[q for q in pl["parts"] if q["group"] == "radio"])      # (cuernos, bandejas y carenados: sólo en los planos)
    t = foam["thickness"]
    warn = []
    if [p.id for p in G["parts"]] != [q["id"] for q in pl["parts"]] or not all(_misma(p.outline(), next(r["pts"] for r in q["paths"] if r["type"] == "cut" and r["closed"])) for p, q in zip(G["parts"], pl["parts"])):
        raise ValueError("las piezas del taller de doblado no coinciden con las de los planos")
    maps = _sheet_maps(dict(pl, parts=pl["parts"] + pl["cards"]))
    if radio:
        from mech3d import radio_build
        G["servos"], G["cards"] = radio_build._foam_plan(d, foam), pl["cards"]
    cop = []
    for pc in P:
        T = facet_mats(pc.json_like())
        free = list(maps.get(pc.id, []))
        seen = {}
        O = np.vstack([np.c_[f["C"][0], np.full(len(f["C"][0]), w)] @ T[f["id"]][:3, :3].T + T[f["id"]][:3, 3] for f in pc.facets for w in f["w"]])
        for n, (side, M) in enumerate(pc.places):
            if not free:
                warn.append(f"sobra una copia de {pc.id}")
                break
            det = np.linalg.det(M[:3, :3])
            k = next((k for k, q in enumerate(free) if q[2] == (det < 0)), None)
            if k is None:
                k = 0
                F = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, -1, t], [0, 0, 0, 1.0]]) if getattr(pc, "turn", False) else pc.outline_flip() if all(h["kind"] == "curve" for h in pc.hinges) and not pc.strips else None
                i, S, mir = free.pop(0)
                if F is None:
                    pc.notes.append("en la plancha está en espejo respecto del avión")
                else:
                    S = S @ F
            else:
                i, S, mir = free.pop(k)
            cid = pc.id + (f"_{side}" if side else "")
            seen[cid] = seen.get(cid, 0) + 1
            cop.append({"id": cid + (f".{seen[cid]}" if seen[cid] > 1 else ""), "p": pc.p, "pc": pc, "side": side, "M": M, "T": T, "sheet": (i, S), "mir": mir, "tag": pc.__dict__.get("tags", {}).get(n), "top": n in pc.__dict__.get("tops", ()), "limit": pc.__dict__.get("limits", {}).get(n, 1e9), "ride": pc.__dict__.get("rides", {}).get(n), "X": O @ M[:3, :3].T + M[:3, 3]})
        if free:
            warn.append(f"faltan {len(free)} copia(s) de {pc.id}")
        if pc.notes:
            warn += [f"{pc.id}: {q}" for q in pc.notes if "capa de" not in q]       # (eso es del plano y se cuenta en `notes`)
    _trim_pads(cop)
    _lids(G, cop)
    J, bodies = joints_of(cop, P, G)
    J = [q for q in J if not any(getattr(cop[i]["pc"], "on_ctrl", None) for i in q[:2])]      # (la cara de abajo de un mando sólo se pega a él: con el ala fija lo bloquearía)
    J += fold_w.low_joints(_ME, cop)
    if _no_slot(G):
        J += _hand_slot(G, cop)
    _bridge_gaps(J, bodies, cop, G)
    _indoors(cop)
    G["thread"] = _closed_hole(G, cop) or bool(_no_slot(G))      # (con la ranura cortada a mano, también es un hueco cerrado)
    _loose_wing(G, cop, J)
    G["rods"] = fold_w.rods(_ME, G)
    G["no_slot"] = _no_slot(G)
    G["wires_at"], G["tail_rod"], G["more_rods"] = [], fold_w.tail_rod(_ME, G), fold_w.more_rods(_ME, G)
    # pasos
    S = _stages(G, cop, P)
    pick = lambda *q: [c for c in cop if c["p"].id.startswith(q)]
    clash = lambda A, B: any(_inside(_probe(a, 90) @ a["M"][:3, :3].T + a["M"][:3, 3], b).any() for q, r in ((A, B), (B, A)) for a in q for b in r)
    if clash(pick("floor_key"), pick("former_")):            # (el plano no rebaja una pieza donde pasa la otra: se avisa en el paso)
        next(s for s in S if s["title"] == "Piso")["text"] += " Recorta la llave del piso donde tope con la cuaderna."
    if clash([c for c in cop if c["p"].id.endswith("key_center")], pick("side_")):
        for s in (s for s in S if isinstance(s["text"], str)):
            s["text"] += " Rebaja el hueco de los costados donde tope la llave central." if (s["title"].startswith("Primer lateral") if G.get("thread") else s.get("seat")) else ""
    for c in cop:
        c["stage"] = next(i for i, s in enumerate(S) if s["pick"] and s["pick"](c))
    hinge = any(q[0] == "bisagra" for pc in P for q in pc.selfj)
    seat = {}
    fusi = lambda p: getattr(p, "wing", None) is None and p.group in ("fuselage", "former", "hatch", "key", "pod")
    for i, j, kind, C in J:
        for a, b in ((cop[i]["p"], cop[j]["p"]), (cop[j]["p"], cop[i]["p"])):
            if getattr(a, "wing", None) and fusi(b):
                seat[a.wing] = True
    use = [bool(s.get("two") or s.get("last") or s.get("note") or s.get("servos") or s.get("rod") in G["rods"] or s.get("close") in G["W"] or s.get("hinges") and hinge or s.get("seat") in seat or any(c["stage"] == i for c in cop)) for i, s in enumerate(S)]
    num = {i: n for n, i in enumerate([i for i, u in enumerate(use) if u], start=1)}
    close = {s["close"]: num[i] for i, s in enumerate(S) if s.get("close")}
    mid_n, tram_n = ({s[q]: num[i] for i, s in enumerate(S) if s.get(q) and i in num} for q in ("center", "tram"))
    rod_n = {s["rod"]: num[i] for i, s in enumerate(S) if s.get("rod") and i in num}
    seat_n = {s["seat"]: num[i] for i, s in enumerate(S) if s.get("seat") and i in num}
    n_h = next((num[i] for i, s in enumerate(S) if s.get("hinges") and i in num), None)
    for c in cop:
        c["step"] = num[c["stage"]]
    order = sorted(range(len(cop)), key=lambda i: (cop[i]["step"], i))
    _explode(G, cop, J, order)
    # uniones con letra
    Q = []

    def face(c, fid):
        pc = c["pc"]
        return None if pc.kind != "skin" else ("la cara de arriba" if fid in pc.up else "la cara de abajo")
    for i, j, kind, C in J:
        a, b = cop[i], cop[j]
        C = sorted(C, key=lambda c: -c["len"])
        C = [c for c in C if c["len"] >= max(5.0, 0.06 * C[0]["len"])] or C[:1]
        parts = [C]
        if a["pc"].kind == "skin" or b["pc"].kind == "skin":  # con el intradós y con el extradós son dos pegados distintos (y en pasos distintos)
            up = lambda c: any(q["pc"].kind == "skin" and c[k][0] in q["pc"].up for q, k in ((a, "a"), (b, "b")))
            parts = [[c for c in C if not up(c)], [c for c in C if up(c)]]
        for n, L in enumerate(parts):
            if not L:
                continue
            st = max(a["step"], b["step"])
            wa, wb = getattr(a["p"], "wing", None), getattr(b["p"], "wing", None)
            for q in (a, b):
                if n and q["pc"].kind == "skin" and not (b if q is a else a)["ride"]:
                    st = max(st, close[q["p"].wing if getattr(q["p"], "wing", None) in close else next(iter(close))])
            w = wa if wa and fusi(b["p"]) else wb if wb and fusi(a["p"]) else None
            if w in seat_n:
                st = max(st, seat_n[w])
            what = f"{_the(a['p'].name, face(a, L[0]['a'][0]))} con {_the(b['p'].name, face(b, L[0]['b'][0]))}"
            if wa and wa == wb:                              # a tope por el centro o en la unión de dos tramos: se pegan al juntarlos
                if a["side"] and b["side"] and a["side"] != b["side"]:
                    st = max(st, mid_n.get(wa, 0))
                    if a["p"] is b["p"]:
                        what = f"las dos mitades, a tope por el centro: {_the(a['p'].name, face(a, L[0]['a'][0]))}"
                elif a["p"] is not b["p"] and all(G["skin"].get(id(q["p"]), (0, 0, ""))[2] in ("skin", "step", "dbl", "spar", "top", "nose", "web", "rear") for q in (a, b)) and G["skin"][id(a["p"])][3] != G["skin"][id(b["p"])][3]:
                    st = max(st, tram_n.get(wa, 0))
            if a["p"] is b["p"] and a["side"] == b["side"]:
                what = f"las capas de {_the(a['p'].name)}".replace(" de el ", " del ")
            gap = max(c.get("gap_mm", 0.0) for c in L)
            if gap > TOUCH and kind != "brocheta":
                what += f" (queda un hueco de {gap:.0f} mm: rellénalo con cola)" if kind == "caliente" else f" (hueco de {gap:.0f} mm)"
            Q.append({"kind": kind, "step": st, "C": L, "a": a, "b": b, "what": what, "gap_mm": gap,
                      "key": (kind, a["p"].id, b["p"].id, n if "skin" in (a["pc"].kind, b["pc"].kind) else 0)})
    for c in cop:
        pc = c["pc"]
        for kind, what, fa, pa, fbb, pb in pc.selfj:
            if "solapa" in what:
                what += f" de {_the(pc.p.name)}".replace(" de el ", " del ")
            Q.append({"kind": kind, "step": max(c["step"], n_h if kind == "bisagra" and n_h else 0), "a": c, "b": c, "what": what, "key": (kind, pc.id, fa, fbb),
                      "C": [{"a": (fa, np.array(pa, float)), "b": (fbb, np.array(pb, float)), "how": "edge", "area": 0.0, "len": float(np.linalg.norm(np.subtract(pa[-1], pa[0])))}]})
        if hasattr(pc, "te"):
            Q += pc.te_fn(_ME, pc, c, close, t) if hasattr(pc, "te_fn") else _te_joint(pc, c, close, t)
    for c in (c for c in cop if c["p"].id == "tail_mount"):  # va pegado al tubo de carbono, que no es una pieza: se marca en la suya, por la cara que lo toca
        f = c["pc"].facets[0]
        W = c["M"] @ c["T"][f["id"]]
        lo, hi = f["C"][0].min(0), f["C"][0].max(0)
        w = f["w"][0] if W[2, 2] > 0 else f["w"][1]
        L = [[lo[0] + 0.05 * (hi[0] - lo[0]), 0.5 * (lo[1] + hi[1]), w], [hi[0] - 0.05 * (hi[0] - lo[0]), 0.5 * (lo[1] + hi[1]), w]]
        Q.append({"kind": "caliente", "step": c["step"], "a": c, "b": c, "what": "el soporte de cola con el tubo de carbono, a todo lo largo", "key": ("tubo", c["p"].id),
                  "C": [{"a": (f["id"], np.array(L)), "b": (f["id"], np.array(L)), "how": "edge", "area": 0.0, "len": float(L[1][0] - L[0][0])}]})
    Q += _servo_joints(G, cop, {s["servos"]: num[i] for i, s in enumerate(S) if s.get("servos") and i in num})
    Q += fold_w.rod_joints(_ME, G, cop, rod_n, close) + fold_w.tail_rod_joints(_ME, G, cop)
    cross = lambda q: q["a"]["side"] and q["b"]["side"] and q["a"]["side"] != q["b"]["side"] and q["a"]["p"] is not q["b"]["p"] and getattr(q["a"]["p"], "wing", None) and getattr(q["b"]["p"], "wing", None)
    Q = [q for q in Q if not cross(q)]                       # (la costilla de una mitad con la piel de la otra: ya lo dice «las dos mitades, a tope por el centro»)
    cnt = {}
    for q in Q:
        for k in ("a", "b"):
            cnt[q[k]["id"]] = cnt.get(q[k]["id"], 0) + (q["a"] is not q["b"])
    for q in sorted(Q, key=lambda q: sum(c["len"] for c in q["C"])):         # roces de pocos milímetros: fuera, si las dos piezas tienen otra unión
        if q["kind"] != "bisagra" and not q.get("gap_mm") and sum(c["len"] for c in q["C"]) < 9 and cnt[q["a"]["id"]] > 1 and cnt[q["b"]["id"]] > 1 and all(
                any(r is not q and r["step"] <= q["step"] and r["a"] is not r["b"] and (c is r["a"] or c is r["b"]) for r in Q) for c in (q["a"], q["b"])):      # (y ninguna se queda en el aire hasta un paso posterior)
            Q = [r for r in Q if r is not q]
            cnt[q["a"]["id"]] -= 1
            cnt[q["b"]["id"]] -= 1
    Q.sort(key=lambda q: (q["step"], q["kind"] == "bisagra", q["key"], q["a"]["id"]))
    moves = _entries(G, cop, Q, close)
    for q in Q:
        if q["kind"] == "encaje":
            q["what"] = _slot_text(q)
    _tell_apart(G, Q)
    let = {}
    joints = []
    for n, q in enumerate(Q, start=1):
        L = let.setdefault(q["key"], _letter(len(let)))
        part = lambda c, k: {"facet": c[k][0], "pts": _r(c[k][1], 2)}
        m = q["C"][0]
        o = {"id": f"j{n}", "letter": L, "kind": q["kind"], "len_mm": round(sum(c["len"] for c in q["C"])), "step": q["step"], "what": q["what"],
             "a": {"copy": q["a"]["id"], **part(m, "a")}, "b": {"copy": q["b"]["id"], **part(m, "b")}}
        if m["how"] == "area":
            o["area"] = True
        if len(q["C"]) > 1:
            o["more"] = [{"a": part(c, "a"), "b": part(c, "b"), **({"area": True} if c["how"] == "area" else {})} for c in q["C"][1:]]
        joints.append(o)
    for o, q in zip(joints, Q):
        if q.get("gap_mm"):
            o["gap"] = round(q["gap_mm"], 1)
    ext = _extras(G, S, num, sum(use), cop)
    G["wires_at"] = [{"wire_n": e["step"]} for e in ext if e["id"].startswith("x_wire")]
    # pasos numerados
    cited = [_cited(s) for s in pl["summary"]["steps"]]
    steps = []
    for i, s in enumerate(S):
        if i not in num:
            continue
        n = num[i]
        mine = [c for c in cop if c["stage"] == i]
        js = [o["id"] for o in joints if o["step"] == n]
        folds = sorted({c["pc"].id for c in mine if c["pc"].folded and c["pc"].kind != "skin"}, key=lambda v: next(k for k, p in enumerate(P) if p.id == v))
        if s.get("close"):
            folds = [pc.id for pc in P if pc.kind == "skin" and (getattr(pc.p, "wing", None) or "wing") == s["close"]] + folds
        nums = {c["p"].num for c in mine} or {pc.p.num for pc in P if pc.id in folds}
        best = max(range(len(cited)), key=lambda k: (len(cited[k] & nums), -k)) if nums else -1
        kinds = {o["kind"] for o in joints if o["step"] == n}
        dr = next((c["dir"] for c in mine if c["side"] != "L"), mine[0]["dir"] if mine else np.array([0.0, 0.0, 1.0]))
        mv = [{"copies": m["copies"], "dir": _r(m["dir"], 3)} for m in moves if m["n"] == n]
        if mv and not mine:
            dr = mv[0]["dir"]
        if s.get("servos"):                                   # (se meten por debajo)
            dr = np.array([0.0, 0.0, -1.0])
        txt = (s["text"](mine, n) if callable(s["text"]) else s["text"]).strip()
        if s.get("seat") and mv and abs(mv[0]["dir"][1]) > 0.9:
            txt = "Pasa el ala de lado por la ranura de los dos costados hasta dejarla centrada." + txt[txt.index(" Antes, mete" if " Antes, mete" in txt else " Mide que"):]
        if s["title"] == "Motor, batería y equilibrio" and pl["summary"].get("balance"):
            txt += " " + pl["summary"]["balance"]["text"]                # dónde va la batería y cuánto plomo (aircraft_equilibrio.py)
        steps.append({"n": n, "title": s["title"], "text": txt, "copies": [c["id"] for c in mine], "folds": folds, "joints": js, "dir": _r(dr, 3),
                      "wait": "Sujeta 1 minuto, hasta que la cola enfríe." if "caliente" in kinds else "", "nums": sorted(nums), "plan": best + 1 if best >= 0 and cited[best] & nums else 0,
                      **({"moves": mv} if mv else {}), **({"note": s["note"]} if s.get("note") else {}), **({"whole": True} if s.get("whole") else {})})
    parts = []
    for pc in P:
        p = pc.p
        hs = []
        for k, h in enumerate(sorted(pc.hinges, key=lambda h: h["order"])):
            closes = h["angle"] > 0 if _left(pc, h) else h["angle"] < 0
            hs.append({**h, "p": _r(h["p"], 3), "q": _r(h["q"], 3), "angle": round(h["angle"], 3), "miter": round(abs(h["angle"]) / 2, 2) if closes and h["kind"] in ("score", "curve") else 0})
        parts.append({"id": pc.id, "num": p.num, "name": p.name, "name_mirror": p.name_mirror, "group": p.group, "foam": bool(p.foam), "aux": bool(pc.aux), "root": pc.root,
                      "facets": [{"id": f["id"], "outline": _r(f["C"][0]), "holes": [_r(h) for h in f["C"][1:]], "w": _r(f["w"]), **({"bare": True} if f.get("bare") else {}), **({"bevels": [{**b, "p": _r(b["p"]), "q": _r(b["q"])} for b in f["bev"]]} if f.get("bev") else {})} for f in pc.facets], "hinges": hs,
                      "strips": [{"outline": _r(q["outline"]), "what": q["what"], "hinge": q["hinge"]} for q in pc.strips],
                      "copies": [{"id": c["id"], "side": c["side"], "M": _r(c["M"].ravel(), 6), "sheet": {"i": c["sheet"][0], "M": _r(c["sheet"][1].ravel(), 4)}, "explode": _r(c["explode"], 1), "step": c["step"], "dir": _r(c["dir"], 3), **_label(c),
                                  **({"body": "R" if c["X"][:, 1].mean() > 0 else "L"} if getattr(p, "twin", False) else {}),
                                  **({"on": [c["ride"][0] + ("_" + c["side"] if c["side"] else ""), c["ride"][1]]} if c["ride"] else {})}
                                 for c in cop if c["pc"] is pc]})
    res = {"version": 1, "t": t, "hash": pl["hash"], "sheets": [{"w": s["w"], "h": s["h"]} for s in pl["sheets"]], "parts": parts, "joints": joints, "steps": steps,
           "extras": ext, "notes": _notes(P, foam, pl, G)}
    if warn:
        res["debug"] = warn
    return res


def _label(c):
    """El nombre que lleva ESA copia en el plano y, si no dice su lado (hay piezas dibujadas por dentro), dónde va de verdad."""
    p = c["p"]
    nm = p.name_mirror if c["mir"] and p.mirror else p.name
    if not c["side"] or p.name == p.name_mirror:
        return {}
    out = {"name": nm}
    said = "R" if "derech" in nm else "L" if "izquierd" in nm else ""
    if said and said != c["side"]:
        out["place"] = f"va en el lado {'derecho' if c['side'] == 'R' else 'izquierdo'} del avión"
    return out


def _tell_apart(G, Q):
    """Dos letras distintas no pueden decir lo mismo: se añade en qué ala, tramo, varilla o lado están."""
    def mid(q):
        c = q["a"]
        f, P = q["C"][0]["a"]
        return (c["M"] @ c["T"][f] @ np.r_[np.asarray(P, float).mean(0), 1.0])[:3]
    many = len(G["W"]) > 1

    def tramo(q):
        r = G["skin"].get(id(q["a"]["p"])) or G["skin"].get(id(q["b"]["p"]))
        if not r:
            return ""
        T = sorted({v[3] for v in G["skin"].values() if v[0] == r[0]})
        return f" · tramo {T.index(r[3]) + 1}" if len(T) > 1 else ""
    feats = (lambda q: f" · {G['W'][q['a']['p'].wing].label.lower()}" if many and getattr(q["a"]["p"], "wing", None) in G["W"] else "", tramo,
             lambda q: f" · varilla {q['key'][2] + 1}" if q["key"][0] == "rod" and len(q["key"]) > 2 else "",
             lambda q: f" · pieza {q['a']['p'].num}" if q["a"] is q["b"] else f" · piezas {q['a']['p'].num} y {q['b']['p'].num}",      # (los números están impresos en el plano)
             lambda q: " · la de la derecha" if mid(q)[1] > 1 else " · la de la izquierda" if mid(q)[1] < -1 else "")
    for f in feats:
        same = {}
        for q in Q:
            same.setdefault(q["what"], {}).setdefault(q["key"], f(q))
        for q in Q:
            g = same.get(q["what"], {})
            if len(g) > 1 and len(set(g.values())) > 1:
                q["what"] += g[q["key"]]


def _slot_text(q):
    """Un encaje se explica: qué lengüeta entra en qué ranura."""
    def hole(c, k):
        fid, P = q["C"][0][k]
        f = next(f for f in c["pc"].facets if f["id"] == fid)
        return min((float(_bdist(_arr(P)[:, :2] if np.ndim(P) == 1 else np.asarray(P)[:, :2], h).max()) for h in f["C"][1:]), default=1e9)
    a, b = q["a"], q["b"]
    own, tab = (a, b) if hole(a, "a") <= hole(b, "b") else (b, a)
    return f"la lengüeta de {_the(tab['p'].name)} en la ranura de {_the(own['p'].name)} (sin pegar)".replace(" de el ", " del ")


def _left(pc, h):
    """¿La cara que gira queda a la izquierda de p→q?"""
    f = next(f for f in pc.facets if f["id"] == h["b"])
    p, q = np.array(h["p"]), np.array(h["q"])
    d = q - p
    m = 0.5 * (p + q)
    n = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9)
    for e in (0.3, 1.0, 0.05):
        L, R = (bool(fb._pip_many((m + n * e * s)[None], f["C"][0])[0]) for s in (1, -1))
        if L != R:
            return L
    return float((_inner(f["C"][0]) - p) @ n) > 0


def _te_joint(pc, c, close, t):
    """El borde de atrás del extradós, pegado sobre el intradós de la misma lámina."""
    fa, U = pc.te
    out = []
    W = {q["id"]: c["M"] @ c["T"][q["id"]] for q in pc.facets}
    g = np.linspace(0.03, 0.97, 25) * (len(U) - 1)
    A = np.c_[[np.interp(g, np.arange(len(U)), U[:, k]) for k in (0, 1)]].T
    A = np.c_[A, np.full(len(g), t)]
    A[:, 1] += 0.5                                           # justo por dentro del borde
    X = A @ W[fa][:3, :3].T + W[fa][:3, 3]
    best = None
    for q in pc.facets:
        if q["id"] in pc.up or q["id"] in pc.ctrl or q["w"][1] < 1:
            continue
        Y = (X - W[q["id"]][:3, 3]) @ W[q["id"]][:3, :3]
        k = fb._pip_many(Y[:, :2], q["C"][0])
        if best is None or k.sum() > best[0]:
            best = (int(k.sum()), q["id"], Y, k)
    if best and best[0] >= 2:
        i = np.where(best[3])[0]
        near = i[np.abs(best[2][i, 2] - t) <= TOUCH]         # (si la planta hace codo, las franjas rectas no cierran en todo el largo)
        i = near if len(near) >= 0.3 * len(i) and len(near) >= 2 else i
        i = [i[0], i[len(i) // 2], i[-1]] if len(i) > 2 else list(i)
        Y = best[2][i].copy()
        gap = Y[:, 2] - t
        Y[:, 2] = t
        out.append({"kind": "caliente", "step": close.get(getattr(pc.p, "wing", None) or "wing", c["step"]), "a": c, "b": c, "what": "el borde de atrás de la cara de arriba con la de abajo", "key": ("caliente", pc.id, "te"),
                    "C": [{"a": (fa, A[i]), "b": (best[1], Y), "how": "edge", "area": 0.0, "len": float(np.linalg.norm(A[i[-1]] - A[i[0]])), "gap": float(np.abs(gap).max())}]})
    return out


def _meet(q, A, B):
    """Las dos partes de una unión con hueco, en la línea de en medio: así el cordón une las dos caras y se sabe cuánto hay que rellenar."""
    (fa, P), (fb_, R) = q["a"], q["b"]
    WA, WB = A[fa], B[fb_]
    X, Y = (np.asarray(p, float) @ W[:3, :3].T + W[:3, 3] for p, W in ((P, WA), (R, WB)))
    g = float(np.linalg.norm(X - Y, axis=1).max())
    if g <= TOUCH:
        return q
    m = 0.5 * (X + Y)
    return {**q, "a": (fa, (m - WA[:3, 3]) @ WA[:3, :3]), "b": (fb_, (m - WB[:3, 3]) @ WB[:3, :3]), "gap_mm": g}


def _bridge_gaps(J, B, cop, G):
    """Todo el avión tiene que quedar unido en un solo grupo (menos lo que va en el alambre del tren): al grupo que los planos dejan suelto por unos
    milímetros se le busca con qué va pegado, por cada extremo, y se dice el hueco."""
    free = lambda c: c["pc"].aux or not c["p"].foam or c["p"].group == "wheel" or c["p"].id.startswith("spat") or getattr(c["pc"], "on_ctrl", None)      # (la cara de abajo de un mando va sólo con él)
    up = {i: i for i, c in enumerate(cop) if not free(c) and B[i]}

    def find(i):
        while up[i] != i:
            i = up[i]
        return i
    small = lambda q: sum(c["len"] for c in q[3]) < 9
    for q in J:
        if q[0] in up and q[1] in up and not small(q):       # (un roce de pocos milímetros no sujeta nada)
            up[find(q[0])] = find(q[1])
    W = {i: {b.fid: b.W for b in B[i]} for i in up}
    bb = {i: (np.min([b.lo for b in B[i]], axis=0), np.max([b.hi for b in B[i]], axis=0)) for i in up}
    zone = {i: cop[i]["tag"] or _zone(cop[i]["p"]) for i in up}

    def groups():
        g = {}
        for i in up:
            g.setdefault(find(i), []).append(i)
        return sorted(g.values(), key=len, reverse=True)
    tried = set()
    while True:
        L = [g for g in groups()[1:] if min(g) not in tried]
        if not L:
            break
        g = min(L, key=len)
        tried.add(min(g))
        mine, got = set(g), {}
        for tol in (2.5, 4.0, 7.0, 12.0, 20.0):
            for i in g:
                for j in up:
                    if j in mine or (zone[j], cop[j]["side"]) in got or (bb[i][0] > bb[j][1] + tol).any() or (bb[j][0] > bb[i][1] + tol).any():
                        continue
                    C = contacts(B[i], B[j], tol) if i < j else contacts(B[j], B[i], tol)
                    if C and sum(q["len"] for q in C) >= (9 if tol < 12 else 5):
                        got.setdefault(("?", tol), []).append((sum(q["len"] for q in C), i, j, C))
            for _, i, j, C in sorted(got.pop(("?", tol), []), key=lambda q: -q[0]):      # una unión por cada sitio al que llega: un montante, arriba y abajo
                if (zone[j], cop[j]["side"]) in got:
                    continue
                got[(zone[j], cop[j]["side"])] = 1
                a, b = min(i, j), max(i, j)
                J[:] = [q for q in J if q[:2] != (a, b) or not small(q)]
                C = [_meet(q, W[a], W[b]) for q in sorted(C, key=lambda q: -q["len"])[:2]]
                for q in _pair_joints(a, b, C, cop, G):
                    J.append(q)
                up[find(i)] = find(j)
            if len(got) >= (2 if all(cop[i]["p"].group == "strut" for i in g) else 1):
                break


def _extras(G, S, num, last, cop):
    """Lo que no se corta: varillas, tubos, alambre, motor y hélice (sólo para verlos)."""
    ex = [e for e in G["ctx"].get("extra3d", []) if not any(e[0] in (f"{k}_spar", f"{k}_rods") for k in G["W"])]
    many = len(G["W"]) > 1
    sv = {}
    for s, q, k in _wing_servos(G):                          # los servos del ala, cada uno con la lámina donde se mete
        H = [c for c in cop if G["skin"].get(id(c["p"]), (None, 0, ""))[0] == k and G["skin"][id(c["p"])][2] == "skin" and c["side"] == ("L" if q.center[1] < 0 else "R")]
        y = abs(float(q.center[1]))
        H.sort(key=lambda c: max(np.abs(c["X"][:, 1]).min() - y, y - np.abs(c["X"][:, 1]).max(), 0.0))
        if H:
            from mech3d import foam_servo, radio_links
            sv["servo_" + s["id"]] = (k, H[0]["id"])
            ex.append(("servo_" + s["id"], radio_links.sname(s, G["servos"]), "servo", foam_servo.solids(q)))
    for k, q in G["rods"].items():                           # las del ala, de una en una: cada una viaja con la cara a la que va pegada
        for n, s in enumerate(q["L"], start=1):
            ex.append((f"{k}_rod{n}", f"Varilla del larguero Ø{2 * s['r']:g}" + (f" · {G['W'][k].label.lower()}" if many else ""), "rod", [v3.Rod(s["P"], s["r"])]))
    if G.get("tail_rod"):
        ex.append(("tail_rod", "Varilla Ø3 (une las dos mitades del estabilizador)", "rod", [v3.Rod(G["tail_rod"]["P"], 1.5, both=G["tail_rod"]["both"])]))
    ex += [(i, name, "rod", [v3.Rod([a, b], 1.5, both=both)]) for i, name, a, b, both, _ in G["more_rods"]]
    if not G["v3"]:
        if (G["finfo"] or {}).get("_tube"):
            a, b, r = G["finfo"]["_tube"]
            ex.append(("boom", f"Viga de cola (tubo de carbono Ø{2 * r:g})", "rod", [v3.Rod([a, b], r, both=False)]))
        from mech3d import foam_tail
        if foam_tail.stick_line(G["d"], G["foam"]):
            ex.append(("tail_stick", "Palito Ø3 (une las dos mitades del elevador)", "rod", [v3.Rod(foam_tail.stick_line(G["d"], G["foam"]), 1.5, both=False)]))
    ex = [e for e in ex if e[0] != "duct_sheet"]
    at = lambda *w: next((num[i] for i, s in enumerate(S) if i in num and any(q in s["title"] for q in w)), last)
    dry = {c["p"].id for c in cop if c.get("indoor")}        # la placa de ese tren, ¿va por dentro del fuselaje?
    out = []
    for q in v3._model3d([], ex):
        i, z = q["part"], np.zeros(3)
        k = next((k for k in G["W"] if re.match(rf"{k}_rod\d", i)), None)
        if k:
            host = _rod_host(G, cop, k, int(i.rsplit("rod", 1)[1]) - 1, q["id"])
            st = max([num[n] for n, s in enumerate(S) if s.get("rod") == k and n in num and not host[1].get("late")] + [next((c["step"] for c in cop if c["id"] == host[0].get("with")), 1)])
            z = np.array([0, 0, 110.0])
        elif i in sv:
            st, z = next((num[n] for n, s in enumerate(S) if s.get("servos") == sv[i][0] and n in num), last), np.array([0, 0, -60.0])
        elif any(i == e[0] for e in G["more_rods"]):
            st = at(next(e[5] for e in G["more_rods"] if e[0] == i))
        elif i in ("tail_rod", "tail_stick"):
            st = at("Estabilizador")
        elif i.startswith("wire") and any(("_N" in p) == ("_N" in i) for p in dry):
            st, z = at("Placa del tren por dentro"), np.array([0, 0, -110.0])
        elif q["group"] == "motor" or q["group"] == "prop":
            st, z = last, np.array([-90.0, 0, 0])
        elif "_tube_" in i:                                   # dos cuerpos: los tubos del ala entran enteros, de lado
            st, z = at("mete los tubos"), np.array([0, 420.0, 0])
        else:
            st = at("Patas") if i.startswith("float_leg") else at("Aletas") if i.startswith("sponson") else at("Tren", "Ruedas") if i.startswith("wire") else at("Montantes") if "rod" in i else at("Viga", "Largueros de cola") if i == "boom" else last
            z = np.array([0, 0, -110.0]) if i.startswith("wire") else z
        out.append({"id": "x_" + q["id"], "name": q["name"], "group": q["group"], "mesh": q["mesh"], "step": st, "explode": _r(z, 1),
                    **(host[0] if k else {}), **({"with": sv[i][1]} if i in sv else {}), **({"with": next(c["id"] for c in cop if c["p"].id == "wing_1" and c["side"] == "R"), "whole": True} if "_tube_" in i else {})})
    return out


def _wing_servos(G):
    """[(servo, dónde va, ala)] de los servos puestos en las alas."""
    out = []
    for s in (G["servos"]["servos"] if G.get("servos") else []):
        q, k = G["servos"]["_rs"].pose.get(s["id"]), next((l["control"].split(".")[0] for l in G["servos"]["links"] if l["servo"] == s["id"]), "")
        if q is not None and s["mount"] != "fuselage" and k in G["W"]:
            out.append((s, q, k))
    return out


def _servo_joints(G, cop, step):
    """La cola de cada servo acostado: dos cordones a lo largo del ala, donde su cara grande toca la de arriba (o la placa). Los de pie se pegan por las orejas, por fuera."""
    from mech3d import radio_links
    Q = []
    for s, q, k in _wing_servos(G):
        if not getattr(q, "flat", False) or k not in step:
            continue
        up, T = -np.asarray(q.meta["abajo"], float), q.T
        L = [q.o + up * T["W"] / 2 + q.u * u + q.w * (T["H"] * np.linspace(0.05, 0.95, 9))[:, None] for u in (-0.3 * T["L"], 0.3 * T["L"])]
        best = None
        for c in cop:
            r = G["skin"].get(id(c["p"]), (None, 0, ""))
            if r[0] != k or r[2] not in ("skin", "top") or c["side"] != ("L" if q.center[1] < 0 else "R"):
                continue
            fold = G["W"][k].method == "ft_fold" if G["v3"] else G["foam"]["wing_method"] == "ft_fold"
            C = []
            for P in L:
                for f, W, *_ in _foam_of(c):
                    if f["id"] in c["pc"].ctrl or fold and r[2] == "skin" and f["id"] not in getattr(c["pc"], "up", ()):
                        continue
                    A = (P - W[:3, 3]) @ W[:3, :3]
                    ok = fb._pip_many(A[:, :2], f["C"][0]) & (A[:, 2] > f["w"][0] - 6.0) & (A[:, 2] < f["w"][1] + 14.0)
                    if ok.sum() >= 5:
                        E = np.c_[A[ok][[0, -1], :2], [f["w"][1]] * 2]
                        C.append({"a": (f["id"], E), "b": (f["id"], E.copy()), "how": "edge", "area": 0.0, "len": float(np.linalg.norm(E[1] - E[0]))})
                        break
            if C and (best is None or len(C) > len(best[1])):
                best = (c, C, fold)
        if best:
            c, C, fold = best
            nm = re.sub(r" (derech|izquierd)[oa]\b", "", radio_links.sname(s, G["servos"])).lower()      # (el mismo letrero en las dos alas)
            Q.append({"kind": "caliente", "step": max(step[k], c["step"]), "a": c, "b": c, "what": f"el {nm} con la cara de arriba, por dentro" if fold else f"el {nm} con la placa",
                      "key": ("servo", c["pc"].id, s["id"].replace("_L", "_R")), "C": C})
    return Q


def _rod_host(G, cop, k, n, eid):
    """→ ({with: copia (y cara, si ésa se cierra después) con la que se mueve una varilla del ala}, la varilla)."""
    s = G["rods"][k]["L"][n]
    side = "L" if "_L" in eid[len(k) + 4:] else "R"
    up = s["up"] and s["slot"]
    X = 0.5 * (np.asarray(s["P"][0]) + s["P"][1]) * (1, -1 if side == "L" else 1, 1)
    L = [c for c in cop if G["skin"].get(id(c["p"]), (None, 0, ""))[0] == k and G["skin"][id(c["p"])][2] in ("skin", "top", "step") and c["side"] == side]
    if not L:
        return {}, s
    best = None
    for c in L:
        for f, W, *_ in _foam_of(c):
            Y = (X - W[:3, 3]) @ W[:3, :3]
            if c["pc"].kind == "skin" and (f["id"] in c["pc"].up) != up or f["id"] in c["pc"].ctrl:
                continue
            d = (0.0 if fb._pip_many(Y[None, :2], f["C"][0])[0] else float(_bdist(Y[None, :2], f["C"][0])[0])) + max(f["w"][0] - Y[2], Y[2] - f["w"][1], 0.0)
            if best is None or d < best[0]:
                best = (d, c, f["id"])
    if best is None:
        return {"with": L[0]["id"]}, s
    return {"with": best[1]["id"], **({"on": best[2]} if best[1]["pc"].kind == "skin" and up else {})}, s


def _notes(P, foam, pl, G):
    """Avisos honestos para la ayuda de la página."""
    n = [ft.LANDING] if G["ctx"].get("twin") else []
    n += [w["msg"] for w in pl["warnings_detail"] if w["lvl"] in ("warn", "bad") and re.search("larguero|aguanta|sin él", w["msg"])]
    if not G["v3"]:
        from mech3d import foam_tail
        n += [q for q in [foam_tail.old_warning(G["d"], foam)] if q]
    else:
        from mech3d import foam_tail
        n += foam_tail.old_warning_v3(G["d"], foam, G["ctx"])
    if G.get("no_slot"):
        n.append(G["no_slot"])
    if G.get("radio"):
        n.append("Los cuernos y la bandeja de los servos están en los planos; esta vista no los enseña.")
    if any(getattr(w, "tech", None) and w.method == "ft_fold" for w in G["W"].values()):
        n.append("La cuña de atrás y la tira del borde de ataque se lijan: en el dibujo salen ya lijadas, la cuña a escalones.")
    big = max((pc.err for pc in P if pc.kind in ("skin", "shell")), default=0.0)
    if big > 2.5:
        n.append(f"Esta ala se afina tanto que una lámina plana no puede seguirla del todo: al cerrarla se aparta hasta unos {math.ceil(big):.0f} mm en las esquinas. Lija la de atrás del centro hasta que las dos mitades junten.")
    if any(getattr(w, "tech", None) == "solid" for w in G["W"].values()):
        n.append("El ala maciza se dibuja como dos placas planas: la forma del perfil sale al lijar las dos capas ya pegadas.")
    if any("bisagra" == q[0] for pc in P for q in pc.selfj) and not foam["paper"]:
        n.append("Sin papel (depron) la bisagra es sólo cinta: donde se dice «papel de abajo», pon la cinta.")
    if any(h["kind"] == "score" and abs(h["angle"]) > 60 for pc in P for h in pc.hinges):
        n.append("En las cajas y en los largueros en U el plano sólo marca la línea azul. Para que la pieza mida lo que dice el plano hay que cortar en diagonal (45°) el borde de la espuma a los dos lados del corte y doblar cerrándolo; "
                 "si se dobla abriendo el corte, la pieza sale un grosor más alta y más ancha.")
    if any(pc.kind == "prism" and len(_scores(pc.p)) == 4 for pc in P):
        n.append("La solapa de las cajas se pega por fuera: quítale la espuma y deja sólo el papel.")
    if any(h["kind"] == "curve" for pc in P for h in pc.hinges):
        n.append("Las franjas de las piezas curvas son una aproximación del dibujo: la plancha de verdad se curva suave.")
    if any("capa de" in q for pc in P for q in pc.notes):
        n.append("El tapón de la viga no cabe con dos capas enteras: lija las dos capas hasta que entre.")
    return n


def fold_json(raw):
    """`fold()` ya serializado, con caché por diseño."""
    if not isinstance(raw, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    d, foam = fb.design_and_foam(raw)                        # (con sus servos: mismas piezas, mismos huecos y mismos números que en los planos)
    radio = bool(d.get("radio"))
    key = hashlib.sha1(json.dumps([radio, d, foam], sort_keys=True).encode()).hexdigest()[:16]
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    s = json.dumps(fold(raw, radio), ensure_ascii=False, separators=(",", ":"))
    with _lock:
        _cache[key] = s
        while len(_cache) > 12:
            _cache.popitem(last=False)
    return s
