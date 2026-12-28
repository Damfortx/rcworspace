"""Planos de FOAMBOARD para los aviones v3 (contrato docs/avion/specs/plane_spec_v3.md, §7): varias alas, montantes, todas las colas,
fuselajes de caja por tabla de secciones, góndolas, tubos de cola, tren, flotadores.

Lo llama mech3d/foamboard.py (`_plans`) sólo cuando el diseño usa algo de v3 (`aircraft.is_v3`); un diseño v1/v2 sigue por el camino de
siempre y da los mismos planos. Aquí se decide QUÉ piezas hay y su contorno; líneas, etiquetas, acomodo, PDF/SVG/DXF son los de foamboard.py.

Cada pieza lleva además sus sólidos (`Part.sols`): la plancha con su grosor colocada en el avión. De ahí sale `model3d` (la vista 3D de la
página enseña las MISMAS piezas que se cortan) y con ellos las pruebas miden los encajes. Unidades: mm; X morro → cola, Y derecha, Z arriba.
"""
import copy, math

import numpy as np

from mech3d import aircraft as ac, aircraft_body as body, aircraft_twin as twb, foamboard as fb

ROD = 3.0                     # varilla del alma de montantes, tornapuntas y patas (brocheta o carbono Ø3)
SLOT = 0.3                    # holgura de ranuras y lengüetas
Part = fb.Part


# ------------------------------------------------------------------------------------------------------------ polígonos
def _arr(P):
    return np.asarray(P, float).reshape(-1, 2)


def _ccw(P):
    P = _arr(P)
    return P if fb._area(P) >= 0 else P[::-1]


def _thin(P, tol=0.12):
    """Quita vértices casi alineados (sólo para las mallas de la vista 3D)."""
    P = _arr(P)
    if len(P) < 5:
        return P
    keep = [P[0]]
    for i in range(1, len(P) - 1):
        a, b = keep[-1], P[i + 1]
        n = np.hypot(*(b - a))
        if n < 1e-9 or abs((b[0] - a[0]) * (P[i][1] - a[1]) - (b[1] - a[1]) * (P[i][0] - a[0])) / n > tol or n > 40:
            keep.append(P[i])
    return np.array(keep + [P[-1]])


def clip_half(P, a, b, off=0.0):
    """Parte del polígono convexo P a la izquierda de la recta a→b, metida `off` mm."""
    P, a, b = _arr(P), np.asarray(a, float), np.asarray(b, float)
    u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
    n = np.array([-u[1], u[0]])
    s = (P - a) @ n - off if len(P) else np.zeros(0)
    out = []
    for i in range(len(P)):
        j = (i + 1) % len(P)
        if s[i] >= 0:
            out.append(P[i])
        if (s[i] >= 0) != (s[j] >= 0):
            out.append(P[i] + (P[j] - P[i]) * s[i] / (s[i] - s[j]))
    return _arr(out)


def tabbed(line, tabs, depth):
    """Línea base [(x, z)…] (x creciente) con lengüetas rectangulares hacia abajo de `depth` mm en los tramos [(xa, xb)]."""
    L = _arr(line)
    z = lambda x: float(np.interp(x, L[:, 0], L[:, 1]))
    out, k = [], 0
    for xa, xb in sorted(tabs):
        out += [p for p in L[k:] if p[0] < xa - 1e-6]
        out += [(xa, z(xa)), (xa, z(xa) - depth), (xb, z(xb) - depth), (xb, z(xb))]
        k = int(np.searchsorted(L[:, 0], xb, side="right"))
    out += list(L[k:])
    return [(float(a), float(b)) for a, b in out]


# ------------------------------------------------------------------------------------------------------------ colocación en 3D
class Flat:
    """Plancha plana: punto = O + u·U + v·V + w·N."""

    def __init__(self, O, U, V, N=None):
        self.O, self.U, self.V = (np.asarray(q, float) for q in (O, U, V))
        self.N = np.cross(self.U, self.V) if N is None else np.asarray(N, float)
        self.s = ()

    def pos(self, u, v, w):
        u, v, w = (np.asarray(q, float)[..., None] for q in np.broadcast_arrays(u, v, w))
        return self.O + u * self.U + v * self.V + w * self.N

    def inv(self, P):
        A = np.column_stack([self.U, self.V, self.N])
        return (np.linalg.solve(A, (np.asarray(P, float) - self.O).T)).T

    def moved(self, M):
        """La misma plancha tras el movimiento 4×4 M (plano → mundo de una superficie)."""
        if M is None:
            return self
        R = M[:3, :3]
        return Flat(R @ self.O + M[:3, 3], R @ self.U, R @ self.V, R @ self.N)


class Bent:
    """Plancha curvada en una dirección: u = largo desarrollado a lo largo de la curva (X, q); v = la otra dirección; w = hacia fuera.
    axis 'side': q = Y, v = Z · axis 'floor': q = Z, v = Y."""

    def __init__(self, X, q, axis, out=1.0, v0=0.0):
        self.X, self.q, self.axis, self.v0 = np.asarray(X, float), np.asarray(q, float), axis, v0
        self.s = np.r_[0.0, np.cumsum(np.hypot(np.diff(self.X), np.diff(self.q)))]
        dX, dq = np.gradient(self.X, self.s), np.gradient(self.q, self.s)
        n = np.hypot(dX, dq)
        self.nx, self.nq = -dq / n * out, dX / n * out

    def u(self, X):
        return np.interp(X, self.X, self.s)

    def pos(self, u, v, w):
        u, v, w = np.broadcast_arrays(*(np.asarray(k, float) for k in (u, v, w)))
        X = np.interp(u, self.s, self.X) + w * np.interp(u, self.s, self.nx)
        q = np.interp(u, self.s, self.q) + w * np.interp(u, self.s, self.nq)
        return np.stack([X, q, v + self.v0] if self.axis == "side" else [X, v + self.v0, q], -1)

    def inv(self, P):
        P = np.asarray(P, float)
        q, v = (P[:, 1], P[:, 2]) if self.axis == "side" else (P[:, 2], P[:, 1])
        X = P[:, 0].copy()
        for _ in range(4):
            u = np.interp(X, self.X, self.s)
            nx, nq = np.interp(u, self.s, self.nx), np.interp(u, self.s, self.nq)
            w = (q - np.interp(u, self.s, self.q)) / np.where(np.abs(nq) < 0.05, 0.05, nq)
            X = P[:, 0] - w * nx
        out = (P[:, 0] < self.X[0] - 6) | (P[:, 0] > self.X[-1] + 6)
        w = np.where(out, 1e6, w)
        return np.c_[np.interp(X, self.X, self.s), v - self.v0, w]

    def exact(self, P):
        """`inv` que también vale en cuestas de más de 37°, donde su cuenta no converge (o tarda): el tramo más cercano."""
        if float(np.abs(self.nq).min()) >= 0.8:
            return self.inv(P)
        x, q, v = np.asarray(P, float).T[[0, 1, 2] if self.axis == "side" else [0, 2, 1]]
        a, d = np.c_[self.X, self.q][:-1], np.c_[np.diff(self.X), np.diff(self.q)]
        L = np.maximum((d ** 2).sum(1), 1e-12)
        r = np.c_[x, q][:, None] - a[None]
        f = np.clip((r * d[None]).sum(2) / L, 0.0, 1.0)
        e = r - f[..., None] * d[None]
        i = np.argmin((e ** 2).sum(2), axis=1)
        k = np.arange(len(x))
        u = self.s[i] + f[k, i] * np.diff(self.s)[i]
        n = np.c_[np.interp(u, self.s, self.nx), np.interp(u, self.s, self.nq)]
        w = np.hypot(*e[k, i].T) * np.where((e[k, i] * n).sum(1) >= 0, 1.0, -1.0)
        end = (i == 0) & (f[k, i] <= 0) | (i == len(d) - 1) & (f[k, i] >= 1)       # más allá de los extremos no hay plancha
        return np.c_[u, v - self.v0, np.where(end & (np.abs(w) > 0.05), 1e6, w)]


class Sol:
    """Trozo de plancha: contornos (el primero el de fuera) en (u, v), de w0 a w1, con su colocación. both = también el lado izquierdo."""

    def __init__(self, contours, m, w0, w1, both=True, group=None):
        self.C = [_ccw(contours[0])] + [_ccw(c)[::-1] for c in contours[1:]]
        self.m, self.w0, self.w1, self.both, self.group = m, float(w0), float(w1), both, group

    def mesh(self):
        C = [_thin(c) for c in self.C]
        A = np.vstack(C)
        B = np.vstack([np.roll(c, -1, 0) for c in C])
        lo, hi = A[:, 0].min(), A[:, 0].max()
        us = np.unique(np.round(np.r_[A[:, 0], [s for s in self.m.s if lo < s < hi]], 2))
        us = us[np.r_[True, np.diff(us) > 0.015]]
        V, T, n = [], [], 0
        for a, b in zip(us[:-1], us[1:]):
            um = (a + b) / 2
            k = (A[:, 0] > um) != (B[:, 0] > um)
            if not k.any():
                continue
            P, Q = A[k], B[k]
            f = (Q[:, 1] - P[:, 1]) / (Q[:, 0] - P[:, 0])
            va, vb, vm = P[:, 1] + f * (a - P[:, 0]), P[:, 1] + f * (b - P[:, 0]), P[:, 1] + f * (um - P[:, 0])
            o = np.argsort(vm)
            for i, j in zip(o[0::2], o[1::2]):
                U_, V_ = [a, b, b, a], [va[i], vb[i], vb[j], va[j]]
                V.append(self.m.pos(U_, V_, self.w1))
                V.append(self.m.pos(U_, V_, self.w0))
                T += [(n, n + 1, n + 2), (n, n + 2, n + 3), (n + 4, n + 6, n + 5), (n + 4, n + 7, n + 6)]
                n += 8
        E = []
        for P, Q in zip(A, B):                              # canto
            ts = [0.0] + sorted((s - P[0]) / (Q[0] - P[0]) for s in self.m.s if min(P[0], Q[0]) + 0.01 < s < max(P[0], Q[0]) - 0.01) + [1.0]
            R = np.array([P + (Q - P) * t for t in ts])
            lo_, hi_ = self.m.pos(R[:, 0], R[:, 1], self.w0), self.m.pos(R[:, 0], R[:, 1], self.w1)
            m = len(R)
            V += [lo_, hi_]
            for i in range(m - 1):
                T += [(n + i, n + i + 1, n + m + i + 1), (n + i, n + m + i + 1, n + m + i)]
            for ring in (lo_, hi_):
                E += [np.r_[ring[i], ring[i + 1]] for i in range(m - 1)]
            n += 2 * m
        for c in C:                                         # aristas de las esquinas (del grosor)
            d1, d2 = c - np.roll(c, 1, 0), np.roll(c, -1, 0) - c
            ang = np.abs(np.degrees(np.arctan2(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0], (d1 * d2).sum(1))))
            for p in c[ang > 30]:
                E.append(np.r_[self.m.pos(p[0], p[1], self.w0), self.m.pos(p[0], p[1], self.w1)])
        return np.vstack(V), np.array(T), np.array(E)

    def inside(self, P, e=0.0):
        """¿Qué puntos (n, 3) caen dentro de la plancha encogida `e` mm? (e < 0: engordada)"""
        q = getattr(self.m, "exact", self.m.inv)(P)
        ok = (q[:, 2] > self.w0 + e) & (q[:, 2] < self.w1 - e)
        if ok.any():
            r = np.zeros(int(ok.sum()), bool)
            for i, c in enumerate(self.C):
                r = fb._pip_many(q[ok][:, :2], c) if i == 0 else r & ~fb._pip_many(q[ok][:, :2], c)
            for c in self.C if e else ():
                k = ac._seg_dist(q[ok][:, :2], c, np.roll(c, -1, 0))
                r = r & (k > e) if e > 0 else r | (k < -e)
            ok[ok] = r
        return ok

    def sample(self, step=6.0, e=0.6):
        c = self.C[0]
        lo, hi = c.min(0), c.max(0)
        n = np.maximum(2, np.ceil((hi - lo) / step).astype(int))
        gu, gv = (np.linspace(lo[i] + e, hi[i] - e, n[i] + 1) for i in (0, 1))
        Q = np.c_[np.repeat(gu, len(gv)), np.tile(gv, len(gu))]
        r = fb._pip_many(Q, c)
        for h in self.C[1:]:
            r &= ~fb._pip_many(Q, h)
        for c in self.C:
            r &= ac._seg_dist(Q, c, np.roll(c, -1, 0)) > e - 1e-6
        Q = Q[r]
        ws = np.linspace(self.w0 + e, self.w1 - e, 3)
        return np.vstack([self.m.pos(Q[:, 0], Q[:, 1], w) for w in ws]) if len(Q) else np.zeros((0, 3))


class Skin:
    """Piel o capa de un ala: entre z0 y z1 (mm sobre la cuerda) de x = xa a xb, en las estaciones Y (marco de la sección del ala)."""

    def __init__(self, wc, Y, fn, both=True, group=None, K=18, grid=None):
        """fn(y) → (xa, xb, z0(x), z1(x)) con z0/z1 vectorizadas."""
        self.wc, self.both, self.group = wc, both, group
        self.Y = np.asarray(Y, float)
        self.Y = self.Y[np.r_[True, np.diff(self.Y) > 1e-4]]
        self.X, self.Z0, self.Z1 = [], [], []
        g = 0.5 * (1 - np.cos(np.pi * np.arange(K + 1) / K)) if grid is None else grid
        for y in self.Y:
            xa, xb, z0, z1 = fn(y)
            x = xa + (xb - xa) * g
            self.X.append(x)
            self.Z0.append(np.broadcast_to(z0(x), x.shape))
            self.Z1.append(np.broadcast_to(z1(x), x.shape))
        self.X, self.Z0, self.Z1 = (np.array(q, float) for q in (self.X, self.Z0, self.Z1))

    def _ring(self, i, Z):
        return self.wc.world(self.Y[i], self.X[i], Z[i])

    def mesh(self):
        n, m = len(self.Y), self.X.shape[1]
        lo, hi = [self._ring(i, self.Z0) for i in range(n)], [self._ring(i, self.Z1) for i in range(n)]
        ring = 2 * m
        V = np.vstack([np.vstack([h, l[::-1]]) for l, h in zip(lo, hi)])
        T = []
        for i in range(n - 1):
            a, b = i * ring, (i + 1) * ring
            for k in range(ring):
                q = (k + 1) % ring
                T += [(a + k, b + k, b + q), (a + k, b + q, a + q)]
        for i, fl in ((0, False), (n - 1, True)):
            a = i * ring
            for k in range(m - 1):
                q = (a + k, a + k + 1, a + ring - 2 - k, a + ring - 1 - k)
                T += [(q[0], q[1], q[2]), (q[0], q[2], q[3])] if not fl else [(q[0], q[2], q[1]), (q[0], q[3], q[2])]
        E = []
        for i in range(n - 1):
            for R in (lo, hi):
                for k in (0, m - 1):
                    E.append(np.r_[R[i][k], R[i + 1][k]])
        for i in (0, n - 1):
            for R in (lo, hi):
                E += [np.r_[R[i][k], R[i][k + 1]] for k in range(m - 1)]
            for k in (0, m - 1):
                E.append(np.r_[lo[i][k], hi[i][k]])
        return V, np.array(T), np.array(E)

    def inside(self, P, e=0.0):
        s, x, z = self.wc.S.local(self.wc.S.to_flat(P))
        ok = (s > self.Y[0] + e) & (s < self.Y[-1] - e)
        for i in np.where(ok)[0]:
            j = int(np.clip(np.searchsorted(self.Y, s[i]) - 1, 0, len(self.Y) - 2))
            f = (s[i] - self.Y[j]) / (self.Y[j + 1] - self.Y[j])
            X, A, B = (q[j] + (q[j + 1] - q[j]) * f for q in (self.X, self.Z0, self.Z1))
            ok[i] = X[0] + e < x[i] < X[-1] - e and np.interp(x[i], X, A) + e < z[i] < np.interp(x[i], X, B) - e
        for a, b, y, w in self.wc.fin_slots:
            ok &= ~((P[:, 0] > a) & (P[:, 0] < b) & (np.abs(P[:, 1] - y) < w))
        return ok

    def sample(self, step=6.0, e=0.6):
        out = []
        for i in range(len(self.Y) - 1):
            y0, y1 = self.Y[i], self.Y[i + 1]
            for f in np.linspace(0, 1, max(2, int((y1 - y0) / step) + 1), endpoint=i == len(self.Y) - 2):
                y = min(max(y0 + (y1 - y0) * f, self.Y[0] + e), self.Y[-1] - e)
                f = (y - y0) / (y1 - y0)
                X, A, B = (q[i] + (q[i + 1] - q[i]) * f for q in (self.X, self.Z0, self.Z1))
                if X[-1] - X[0] < 2 * e + 1:
                    continue
                x = np.linspace(X[0] + e, X[-1] - e, max(3, int((X[-1] - X[0]) / step)))
                a, b = np.interp(x, X, A) + e, np.interp(x, X, B) - e
                k = b >= a
                for g in (0.0, 0.5, 1.0):
                    out.append(self.wc.world(y, x[k], (a + (b - a) * g)[k]))
        return np.vstack(out) if out else np.zeros((0, 3))


class Rod:
    """Varilla o tubo (sólo en la vista 3D): por los puntos P con radio r."""

    def __init__(self, P, r, both=True, group=None):
        self.P, self.r, self.both, self.group = [np.asarray(p, float) for p in P], r, both, group

    def mesh(self, n=None):
        n = n or (40 if self.r > 30 else 20 if self.r > 8 else 10)
        V, T, k = [], [], 0
        for a, b in zip(self.P[:-1], self.P[1:]):
            u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
            p = np.cross(u, (0, 0, 1.0) if abs(u[2]) < 0.9 else (1.0, 0, 0))
            p /= np.linalg.norm(p)
            q = np.cross(u, p)
            an = 2 * np.pi * np.arange(n) / n
            ring = self.r * (np.cos(an)[:, None] * p + np.sin(an)[:, None] * q)
            V += [a + ring, b + ring]
            T += [(k + i, k + n + (i + 1) % n, k + n + i) for i in range(n)] + [(k + i, k + (i + 1) % n, k + n + (i + 1) % n) for i in range(n)]
            T += [(k, k + i + 1, k + i) for i in range(1, n - 1)] + [(k + n, k + n + i, k + n + i + 1) for i in range(1, n - 1)]
            k += 2 * n
        return np.vstack(V), np.array(T), np.zeros((0, 6))


def _put(p, *sols):
    p.__dict__.setdefault("sols", []).extend(sols)
    return p


def _model3d(parts, extra):
    """[{id, part, name, group, mesh: {v, i}, e}]: una entrada por copia (derecha / izquierda) y por grupo de color de cada pieza."""
    out = []
    items = [(p.id, p.name, p.name_mirror, p.group, p.__dict__.get("sols", []), p.num) for p in parts] + [(i, n, n, g, s, None) for i, n, g, s in extra]
    for pid, name, nm, group, sols, num in items:
        by = {}
        for s in sols:
            V, T, E = s.mesh()
            for side in ((1, -1) if s.both else (1,)):
                by.setdefault((s.group or group, side if s.both else 0), []).append(
                    (V, T, E) if side == 1 else (V * (1, -1, 1), T[:, ::-1], E * (1, -1, 1, 1, -1, 1)))
        for (g, side), L in by.items():
            V, T, E, n = [], [], [], 0
            for v, t, e in L:
                V.append(v)
                T.append(t + n)
                E.append(e.reshape(-1, 6))
                n += len(v)
            tag = {1: "_R", -1: "_L", 0: ""}[side]
            out.append({"id": pid + tag + ("" if g == group else "_" + g), "part": pid, "num": num, "name": nm if side == -1 else name, "group": g,
                        "mesh": {"v": np.round(np.vstack(V), 1).ravel().tolist(), "i": np.vstack(T).ravel().tolist()},
                        "e": np.round(np.vstack(E), 1).ravel().tolist()})
    return out


# ------------------------------------------------------------------------------------------------------------ alas
def _smooth(S):
    """La misma superficie con la punta redonda (o la elipse) dibujada con la curva de verdad: el diseño sólo guarda 6–10 nodos y en una plantilla
    para cortar a mano se verían esquinas."""
    p = S.p
    if S.vert or not (p.get("shape") == "elliptic" or p.get("tip") == "round" and ac.tip_len(p) > 1):
        return S
    Q, L, dih = copy.copy(S), S.L, S.nodes[-1][3]
    if p.get("shape") == "elliptic":
        th = np.linspace(math.pi / 2, 0, 26)
        nd = []
        for t in np.cos(th):
            c = S.cr * max(math.sqrt(max(1 - t * t, 0.0)), 0.12)
            nd.append((float(t) * L, c, p.get("ell_ref", 0.3) * (S.cr - c) + p["sweep"] * float(t), dih))
    else:
        base = ac.plan_nodes(dict(p, tip="square"))
        e, ys = ac.tip_len(p), [b[0] for b in base]
        nd = list(base[:-1])
        for u in np.sin(np.linspace(0, math.pi / 2, 15)):
            y = L - e + float(u) * e
            cl, xo = (float(np.interp(y, ys, [b[j] for b in base])) for j in (1, 2))
            c = cl * (0.35 + 0.65 * math.sqrt(max(1 - float(u) ** 2, 0.0)))
            nd.append((y, c, xo + 0.4 * (cl - c), base[-1][3]))
    Q.nodes, Q.multi = nd, True
    Q._y, Q._z = [n[0] for n in nd], [0.0]
    for a, b in zip(nd[:-1], nd[1:]):
        Q._z.append(Q._z[-1] + math.tan(math.radians(a[3])) * (b[0] - a[0]))
    return Q


class Wing3(fb.WingCtx):
    """Un ala cualquiera del avión v3 con la interfaz de foamboard.WingCtx (las láminas y placas las dibujan las funciones de siempre)."""

    def __init__(self, d, foam, kind, surf, F, surfs, ctx, method):
        p = d[kind]
        self.kind, self.full, self.w, self.isfw, self.ctx = kind, surf, p, False, ctx
        self.d = dict(d, wing=p)
        self.method = method
        self.foam = dict(foam, wing_method=method)
        self.t = foam["thickness"]
        self.label, self.nr, self.nl = ac.surf_names(d, kind)
        self.many = sum(1 for k in ac.WING_KINDS if k in surfs) > 1
        self.notch, self._servo_cache, self.cwarns, self._sec = None, {}, [], {}
        sp = p.get("spars") or []
        self.spar_pos, self.spar_d = (sp[0]["pos"], sp[0]["d"]) if sp else (0.28, 6.0)
        self.cosd = math.cos(math.radians(p["dihedral"]))
        self._plan(p, surf)
        self.ctrls, self.spoilers = self._ctl(d, F, surfs)
        self.ctrl = {"on": bool(self.ctrls), "name": self.ctrls[0]["name"] if self.ctrls else "Alerón"}
        self.cg_x = ctx["cg_x"]
        self.straight = self.L if method == "ft_fold" else surf.ctrl_end if p.get("shape") == "elliptic" else self.L - ac.tip_len(p)       # hasta dónde el borde es recto
        self.spar_end = self.L - 22.0 if self.tip else self.straight if self.straight < self.L - 1 and foam["spar"] != "foam_box" else 1e9      # la lengüeta de la punta entra 20 mm entre las pieles
        self.fin_slots = []                             # ranuras para las derivas en la cara de arriba: (Xa, Xb, y, semiancho)
        self.keys, self.tr = [], []                     # llaves de debajo [(ya, yb, xa, xb)] y tramos [(y0, y1, {capa: pieza})]

    def _plan(self, p, surf):
        """Planta que se construye: con ala plegada los bordes son rectos por tramos y la punta curva va en una placa aparte."""
        S, L = copy.copy(surf if self.method == "ft_fold" else _smooth(surf)), surf.L
        self.L, self.tip = L, None
        if self.method == "ft_fold":
            if p["shape"] == "elliptic":
                nd = ac.plan_nodes(p)
                ys = [q[0] for q in nd]
                S.nodes = [(t * L,) + tuple(float(np.interp(t * L, ys, [q[j] for q in nd])) if t not in (0.0,) else nd[0][j] for j in (1, 2)) + (nd[0][3],)
                           for t in (0.0, 0.5, 0.82)]
                self.L = self.tip = 0.82 * L
            else:
                e = ac.tip_len(p)
                if e:
                    S.nodes = ac.plan_nodes(dict(p, tip="square"))
                    if e >= 12:
                        self.L = self.tip = L - e
            S.multi = len(S.nodes) > 2
            S.cr, S.ct, S.sw = S.nodes[0][1], S.nodes[-1][1], S.nodes[-1][2]
            S.cmax = max(n[1] for n in S.nodes)
            if S.multi:
                S._y, S._z = [n[0] for n in S.nodes], [0.0]
                for a, b in zip(S.nodes[:-1], S.nodes[1:]):
                    S._z.append(S._z[-1] + math.tan(math.radians(a[3])) * (b[0] - a[0]))
        self.S = S

    def _ctl(self, d, F, surfs):
        from mech3d import aircraft_ctx as cx
        warns = []
        if isinstance(d[self.kind].get("controls"), list):
            lst = cx.wing_controls(d, self.full, F, warns, self.kind, surfs)
        else:
            c = ac._ctrl_v3(self.kind, d, self.full, F, surfs, warns)
            lst = [dict(c, type="aileron", servo=(d[self.kind]["ailerons"].get("servo") or {"on": False}))] if c else []
        self.cwarns = [f"{self.label}: {w}" if self.many else w for w in warns]
        names = dict(self.CTRL_NAMES, elevator="Elevador")
        tr, sp = [], []
        for c in lst:
            sb = min(float(c["sb"]), self.L)
            if sb - c["sa"] < 30:
                continue
            e = {"type": c["type"], "name": names.get(c["type"], "Mando"), "sa": float(c["sa"]), "sb": sb, "hinge": float(c["hinge"]), "chord_mm": None,
                 "servo": c.get("servo") or {"on": False}}
            (sp if c["type"] == "spoiler" else tr).append(e)
        if twb.y(d) and self.kind == "wing" and sp:          # dos cuerpos: los spoilers, fuera de ellos (encima van los tubos y la unión)
            y1 = twb.straight_to(d) + 12.0
            n, sp = len(sp), [dict(c, sa=max(c["sa"], y1)) for c in sp if c["sb"] - max(c["sa"], y1) >= 60]
            if len(sp) < n:
                self.cwarns.append("Los spoilers caen encima de los cuerpos: en foamboard no se hacen.")
        return sorted(tr, key=lambda c: c["sa"]), sorted(sp, key=lambda c: c["sa"])

    # --- planta
    def tt(self, y):
        return min(max(y / self.S.L, 0.0), 1.0)

    def yp(self, y):
        """Envergadura desarrollada (en el plano de cada panel)."""
        if not self.S.multi:
            return y / self.cosd
        s = 0.0
        for a, b in zip(self.S.nodes[:-1], self.S.nodes[1:]):
            if y <= a[0]:
                break
            s += (min(y, b[0]) - a[0]) / math.cos(math.radians(a[3]))
        last = self.S.nodes[-1]
        return s + max(0.0, y - last[0]) / math.cos(math.radians(self.S.nodes[-2][3]))

    def hinge_at(self, c, y):
        """Bisagra recta (en planta) entre los extremos del mando, aunque el ala cambie de cuerda por el medio."""
        y = min(max(y, c["sa"]), c["sb"])
        X = lambda v: self.xle(v) + c["hinge"] * self.chord(v)
        xa, xb = X(c["sa"]), X(c["sb"])
        x = xa + (xb - xa) * (y - c["sa"]) / (c["sb"] - c["sa"])
        return min(max((x - self.xle(y)) / self.chord(y), 0.45), 0.93)

    def hinge(self, y):
        return min((self.hinge_at(c, y) for c in self.ctrls), default=1.0)

    def spar_x(self, y, y0, y1):
        if self.method != "ft_fold" and y0 + 20 < self.spar_end < y1:
            y1 = self.spar_end
        xa, xb = (self.xle(v) + self.spar_pos * self.chord(v) for v in (y0, y1))
        return xa + (xb - xa) * (y - y0) / (y1 - y0) - self.xle(y)

    def extra_stations(self):
        return super().extra_stations() + [n[0] for n in self.S.nodes[1:-1]]

    def bounds(self):
        """Uniones obligatorias: quiebros de diedro y, en el ala plegada, donde el borde de ataque cambia de dirección (el pliegue es recto)."""
        out = [y for y in self.full.breaks if 15 < y < self.L - 15]
        if self.method == "ft_fold" or self.foam["spar"] != "foam_box" and self.w["shape"] != "elliptic":      # (o el tubo, que también es recto)
            for a, b, c in zip(self.S.nodes[:-2], self.S.nodes[1:-1], self.S.nodes[2:]):
                if 15 < b[0] < min(self.L, self.straight - 1) - 15 and abs((c[2] - b[2]) / (c[0] - b[0]) - (b[2] - a[2]) / (b[0] - a[0])) > 0.02:
                    out.append(b[0])
        if twb.y(self.d) and self.kind == "wing":            # dos cuerpos: recta hasta pasarlos, y ahí la unión (los tubos cruzan)
            out = [y for y in out if abs(y - twb.straight_to(self.d)) > 15] + [float(twb.straight_to(self.d))]
        return [0.0] + sorted(set(out)) + [self.L]

    # --- alturas de las caras (mm sobre la cuerda) de lo que se construye de verdad
    def sec(self, y):
        k = round(y, 2)
        if k not in self._sec:
            self._sec[k] = fb.fold_section(self, y, 1.0)
        return self._sec[k]

    def f_step(self, y0, y1):
        if self.tech:
            from mech3d import foam_wing
            return foam_wing.step_at(self, 0.5 * (y0 + y1))
        return min(0.5, (self.hinge(0.5 * (y0 + y1)) - 0.08) if self.ctrl["on"] else 0.5)

    def f_dbl(self):
        return 0.3 if self.method == "kfm2" else min(self.spar_pos + 0.12, 0.45)

    def low(self, y, x):
        x = np.asarray(x, float)
        if self.tech and self.method == "ft_fold":
            from mech3d import foam_wing
            return foam_wing.face(self, y, x, -1)
        if self.method == "ft_fold":
            s = self.sec(y)
            return np.interp(x, s["g"], s["zl"])
        return np.zeros_like(x)

    def upp(self, y, x):
        x = np.asarray(x, float)
        if self.tech and self.method == "ft_fold":
            from mech3d import foam_wing
            return foam_wing.face(self, y, x, 1)
        if self.method == "ft_fold":
            s = self.sec(y)
            return np.where(x <= s["x_te"], np.interp(x, s["g"], s["up"]), np.interp(x, s["g"], s["zl"]) + self.t)
        c, z = self.chord(y), np.full_like(x, self.t)
        if self.method == "kfm2":
            q = next((r for r in self.tr if r[0] - 1e-6 <= y <= r[1] + 1e-6), (0.0, self.L))
            z = z + np.where(x <= self.f_step(q[0], q[1]) * c, self.t, 0.0)
        if self.foam["spar"] == "foam_box" and self.tech != "solid":
            z = z + np.where(x <= self.f_dbl() * c, self.t, 0.0)
        return z

    def under(self, y, x):
        """Cara de abajo contando las llaves de unión pegadas por debajo."""
        x = np.asarray(x, float)
        z = self.low(y, x)
        for ya, yb, xa, xb in self.keys:
            if ya - 1 <= y <= yb + 1:
                z = np.where((x >= xa - 0.5) & (x <= xb + 0.5), z - self.t, z)
        return z

    def world(self, y, x, z):
        x = np.atleast_1d(np.asarray(x, float))
        return self.S.to_world(self.S.place(y / self.S.L, np.c_[x, np.broadcast_to(z, x.shape)]))

    def face(self, y, side, xa=0.0, xb=None, n=60):
        """Línea (X, Z) en el mundo de la cara de arriba (+1) o de abajo (−1, con llaves) en la estación y, con X creciente."""
        c = self.chord(y)
        x = np.unique(np.r_[xa + (min(xb if xb is not None else c, c) - xa) * fb.ac.cosine_grid(n),
                            [q + s for k in self.keys if k[0] - 1 <= y <= k[1] + 1 for q in k[2:] for s in (-0.52, -0.48, 0.48, 0.52)] if side < 0 else [],
                            [f * c + s for f in (self.f_step(0, self.L), self.f_dbl()) for s in (-0.02, 0.02)] if side > 0 and self.method != "ft_fold" else []])
        x = x[(x >= xa - 1e-6) & (x <= (xb if xb is not None else c) + 1e-6)]
        Q = self.world(y, x, self.upp(y, x) if side > 0 else self.under(y, x))
        return np.c_[np.maximum.accumulate(Q[:, 0] + 1e-6 * np.arange(len(Q))), Q[:, 2]]

    def z_at(self, X, y, side):
        L = self.face(y, side)
        return float(np.interp(X, L[:, 0], L[:, 1])) if L[0, 0] - 0.5 <= X <= L[-1, 0] + 0.5 else None

    def x_of(self, X, y):
        """mm desde el borde de ataque del punto del ala que queda en la X del mundo."""
        a, b = self.world(y, [0.0, self.chord(y)], 0.0)[:, 0]
        return (X - a) / (b - a) * self.chord(y)

    # --- marcas en las piezas del ala: punto (y, x) de la cara de arriba o de abajo → (pieza, coordenadas de su dibujo)
    def mark(self, y, side):
        """→ (pieza, función x → [u, v]) de la lámina o placa donde está la estación y por esa cara; (None, None) fuera del ala."""
        for y0, y1, ps in self.tr:
            if y0 - 1e-6 <= y <= y1 + 1e-6:
                if self.method == "ft_fold":
                    fr = fb.Frame(self, y0, y1)
                    s = fb.fold_section(self, y, fr.cosL)
                    return (ps["skin"] if side < 0 else ps.get("top", ps["skin"])), (lambda x: [fr.a(y, x), fb._v_low(s, x) if side < 0 else fb._v_up(s, x)])
                P = fb._plate_P(self, y0)
                top = ps.get("dbl") or ps.get("step") or ps["skin"]
                return (ps["skin"] if side < 0 else top), (lambda x: P(y, x))
        return None, None

    def layers(self, y, x):
        """Piezas (de abajo arriba) que hay en (y, x) de un ala de placas."""
        for y0, y1, ps in self.tr:
            if y0 - 1e-6 <= y <= y1 + 1e-6:
                c = self.chord(y)
                return [ps["skin"]] + ([ps["step"]] if "step" in ps and x < self.f_step(y0, y1) * c else []) + ([ps["dbl"]] if "dbl" in ps and x < self.f_dbl() * c else [])
        return []

    def edges(self, y):
        """Fracciones de cuerda donde acaba una capa de un ala de placas (ahí no puede caer un agujero)."""
        q = next((r for r in self.tr if r[0] - 1e-6 <= y <= r[1] + 1e-6), (0.0, self.L, {}))
        return [f for k, f in (("step", self.f_step(q[0], q[1])), ("dbl", self.f_dbl())) if k in q[2]]


def _rename(wc, parts):
    """Ids y nombres con su ala («wing2_…», «· ala superior»), para que se distingan cuando hay varias."""
    if not wc.many and wc.kind == "wing":
        return
    pre = wc.kind + "_"
    fem = wc.label != "Canard"
    low = wc.label[0].lower() + wc.label[1:]
    for p in parts:
        if wc.kind != "wing":
            p.id = pre + p.id.removeprefix("wing_")
        for a in ("name", "name_mirror"):
            s = getattr(p, a)
            for q in ("Semiala", "Ala"):
                if s.startswith(q + " derech") or s.startswith(q + " izquierd"):
                    s = wc.label + (s[len(q):] if fem else s[len(q):].replace("derecha", "derecho").replace("izquierda", "izquierdo"))
                    break
            else:
                s = f"{s} · {low}"
            setattr(p, a, s)


def _gauge(ctx, pid, ang, what, L, where):
    """Plantilla de ángulo: cuña con el borde de arriba inclinado `ang` grados (positivo = la pieza de fuera sube)."""
    a = abs(ang)
    base = min(150.0, 90.0 / max(math.tan(math.radians(a)), 1e-3))
    hgt = base * math.tan(math.radians(a))
    flip = " Los dos paneles boca abajo (el ángulo va hacia abajo)." if ang < 0 else ""
    p = Part(pid, f"Plantilla de diedro: {what}", "template", foam=False, where=f"Sólo para pegar {where}: no va en el avión (papel o un resto de espuma).",
             how=f"Un lado plano en la mesa; el otro apoya en el borde inclinado y sube {a:.1f}° (a {L:.0f} mm, {L * math.sin(math.radians(a)):.0f} mm).{flip}")
    p.add("cut", [[0, 0], [base, 0], [base, 40 + hgt], [0, 40]], closed=True)
    p.add("ref", [[0, 40], [base, 40]], name="horizontal")
    p.text(base * 0.5, 32, f"{what}: {a:.1f}°" + (" (boca abajo)" if ang < 0 else ""), min(3.0, base / 22))
    p.text(base * 0.5, 25, "un lado plano en la mesa, el otro apoya en el borde", min(2.4, base / 30))
    p.label(at=(base * 0.5, 9), size=3.2)
    p.angle = a
    return p


def wing_parts(d, foam, kind, surf, F, surfs, ctx):
    """Todas las piezas de un ala: tramos, larguero, costillas, punta, llaves y plantillas. → (Wing3, piezas)."""
    if foam.get("wing_tech"):                                # técnicas nuevas de ala (mech3d/foam_wing.py)
        from mech3d import foam_wing
        r = foam_wing.wing_parts_v3(d, foam, kind, surf, F, surfs, ctx)
        if r:
            return r
        foam = dict(foam, wing_method=foam_wing.tech_for(d, foam, kind, surf))
    want, t = foam["wing_method"], foam["thickness"]
    lab = ac.surf_names(d, kind)[0]
    if want == "ft_fold":
        xs, zu, zl = surf.af(0.0)
        T = float((zu - zl).max()) * surf.cr
        if T < 2 * t + 2:
            ctx["warn"]("warn", f"{lab}: el perfil es fino para plegarlo ({T:.1f} mm en la raíz, hacen falta {2 * t + 2:g}): se hace en KFm (placa + escalón).")
            want = "kfm2"
    for m in (want, "kfm2", "flat"):
        wc = Wing3(d, foam, kind, surf, F, surfs, ctx, m)
        f = wc.foam
        B, tramos, ok = wc.bounds(), [], True
        draw = fb._ft_fold_tramo if m == "ft_fold" else (lambda *a: fb._kfm_tramo(*a, m))
        for a, b in zip(B[:-1], B[1:]):
            for n in range(1, 9):
                seg = [(a + (b - a) * j / n, a + (b - a) * (j + 1) / n) for j in range(n)]
                fake = {"warn": lambda *x: None, "dev": []}
                ok = all(fb._tramo_fits(draw(wc, u, v, 0, 2, fake), f) is not None for u, v in seg)
                if ok:
                    break
            tramos += seg
            if not ok:
                break
        if ok or m != "ft_fold":
            break
        ctx["warn"]("warn", f"{lab}: la lámina plegada no cabe en la plancha (cuerda de {surf.cr:.0f} mm): se hace en KFm (placa + escalón), que ocupa la mitad.")
        wc.cwarns = []
    if not ok:
        ctx["warn"]("bad", f"{lab}: un tramo no cabe en la plancha ni partido en 8: usa planchas más grandes o una cuerda menor.")
    for w in wc.cwarns:
        ctx["warn"]("warn", w)
    if m == "ft_fold":
        if d[kind]["shape"] == "elliptic":
            ctx["warn"]("info", f"{lab}: la planta elíptica se aproxima con 3 tramos rectos: dos plegados (hasta el 50 % y el 82 % de la semiala) y la punta, "
                                "que es una placa plana con la curva de verdad.")
        if wc.thickness_mm(wc.L) < 2 * t:
            ctx["warn"]("info", f"{lab}: en la punta el perfil mide {wc.thickness_mm(wc.L):.1f} mm y dos capas de plancha son {2 * t:g}: ahí quedará un poco más grueso.")
    elif m == "flat" and d[kind]["span"] >= 700:
        ctx["warn"]("warn", f"{lab} de placa plana con {d[kind]['span']:.0f} mm de envergadura: sólo es buena idea en modelos pequeños (< 700 mm). Usa ala plegada o KFm.")
    parts, nt = [], len(tramos)
    mute = dict(ctx, warn=lambda lvl, msg: ctx["warn"](lvl, f"{lab}: {msg[0].lower() + msg[1:]}" if wc.many else msg) if "larguero en U" not in msg else None)
    for i, (u, v) in enumerate(tramos):
        last = i == nt - 1 and not wc.tip
        ps = draw(wc, u, v, i, nt if last or nt == 1 and not wc.tip else nt + (1 if wc.tip else 0), mute)
        if fb._tramo_fits(ps, f) == "any":
            ctx["warn"]("info", f"{lab}: el tramo {i + 1} sólo cabe girado: sus pliegues no quedan paralelos al lado largo de la plancha.")
        by = {}
        for p in ps:
            k = "spar" if p.id.startswith("spar") else "step" if p.id.startswith("wing_step") else "dbl" if p.id.startswith("wing_dbl") else "skin"
            by[k] = p
        wc.tr.append((u, v, by))
        if m == "ft_fold" and f["spar"] == "foam_box" and "spar" not in by:
            q = _flat_spar(wc, i, nt, ctx)
            ps += [q] if q else []
        elif "spar" in by and by["spar"].span[1] < min(v, wc.spar_end) - 80:
            yb = by["spar"].span[1]
            ctx["buy"].append(f"2 brochetas Ø3 mm × {min(v, wc.L) - yb + 60:.0f} mm: siguen el larguero{' del ' + lab.lower() if wc.many else ''} donde el ala ya es fina (de {yb - 60:.0f} a {min(v, wc.L):.0f} mm del centro)")
        parts += ps
    _wing_sols(wc)
    if f["spar"] != "foam_box":                              # el tubo o los palitos, para verlos en la vista 3D
        r = (wc.spar_d if f["spar"] == "carbon" else 3.0) / 2
        rods = []
        for u, v, _ in wc.tr:
            e = min(v, wc.spar_end)
            if e - u > 20:
                rods.append(Rod([wc.world(y, [wc.spar_x(y, u, v)], float(wc.low(y, wc.spar_x(y, u, v))) + (t if m == "ft_fold" else 0.3) + r)[0] for y in (u, e)], r))
        ctx["extra3d"].append((f"{kind}_spar", f"Larguero · {lab.lower()} ({'tubo de carbono' if f['spar'] == 'carbon' else 'brocheta'} Ø{2 * r:g})", "rod", rods))
    parts += _ribs(wc) + _tip_plate(wc, ctx) + _keys(wc, ctx)
    _rename(wc, parts)
    for p in parts:
        p.wing = kind
    return wc, parts, tramos


def _flat_spar(wc, i, n, ctx):
    """Donde el perfil es demasiado fino para el larguero en U: una tira plana entre las dos pieles; si ni eso cabe, brochetas."""
    y0, y1, ps = wc.tr[i]
    t, f = wc.t, wc.foam
    gap = lambda y: float(wc.upp(y, wc.spar_x(y, y0, y1)) - wc.low(y, wc.spar_x(y, y0, y1))) - 2 * t
    ye = min(y1 - (t if y1 >= wc.L - 0.1 else 0), wc.spar_end)
    ya = y0 + (t if i == 0 else 0)
    Y = [y for y in np.linspace(ya, ye, 40) if gap(y) >= t - 0.8]
    yb = Y[-1] if Y and gap(ya) >= t - 0.8 else ya
    lab = f" del {wc.label.lower()}" if wc.many else ""
    if yb - ya < 60:
        ctx["buy"].append(f"2 brochetas Ø3 mm × {ye - ya:.0f} mm: larguero{lab}, tramo {i + 1} (una por semiala, pegada entre las dos pieles sobre la línea gris)")
        ctx["warn"]("info", f"{wc.label}, tramo {i + 1}: es demasiado fina para un larguero de espuma; lleva una brocheta Ø3 entre las dos pieles (está en la lista de compras).")
        return None
    w = [min(max(0.16 * wc.chord(y), 14.0), 45.0) for y in (ya, yb)]
    ln = float(np.hypot(wc.xle(yb) + wc.spar_x(yb, y0, y1) - wc.xle(ya) - wc.spar_x(ya, y0, y1), wc.yp(yb) - wc.yp(ya)))
    p = Part(f"spar_{i + 1}", f"Larguero plano {i + 1}" if n > 1 else "Larguero plano", "spar", qty=2, grain=True,
             where=f"Dentro del tramo {i + 1} de cada semiala (de {ya:.0f} a {yb:.0f} mm del centro), tumbado sobre las líneas grises del intradós.",
             how="Aquí el ala es fina: el larguero es una tira plana que se pega a las dos pieles (hace de alma). Líjala si no cierra.")
    p.add("cut", [[0, -w[0] / 2], [ln, -w[1] / 2], [ln, w[1] / 2], [0, w[0] / 2]], closed=True)
    p.glue_mm = 4 * ln
    p.label()
    p.span, p.flat = (ya, yb), True
    ps["spar"] = p
    if ye - yb > 80:
        ctx["buy"].append(f"2 brochetas Ø3 mm × {ye - yb + 60:.0f} mm: siguen el larguero{lab} hasta la punta (de {yb - 60:.0f} a {ye:.0f} mm del centro)")
    return p


def _wing_sols(wc):
    t = wc.t
    for y0, y1, ps in wc.tr:
        ys = wc.stations(y0, y1, wc.extra_stations(), step=40.0)
        ends = sorted({y0, y1} | {v for c in wc.ctrls for v in (c["sa"], c["sb"]) if y0 < v < y1})
        for a, b in zip(ends[:-1], ends[1:]):                # piel de abajo (o placa): hasta la bisagra donde hay mando
            Y = [y for y in ys if a - 1e-6 <= y <= b + 1e-6]
            c = next((c for c in wc.ctrls if c["sa"] - 1e-6 <= a and b <= c["sb"] + 1e-6), None)
            if len(Y) < 2:
                continue
            xe = (lambda y, c=c: wc.hinge_at(c, y) * wc.chord(y)) if c else (lambda y: wc.chord(y))
            lo = lambda y: (lambda x: wc.low(y, x))
            up = lambda y: (lambda x: wc.low(y, x) + t)
            _put(ps["skin"], Skin(wc, Y, lambda y: (0.0, xe(y) - (0.4 if c else 0), lo(y), up(y))))
            if c:
                e = 0.8
                Yc = [min(max(y, a + e), b - e) for y in Y]
                _put(ps["skin"], Skin(wc, Yc, lambda y: (xe(y) + 0.4, wc.chord(y), lo(y), up(y)), group="ctrl", K=4))
        full = lambda y: wc.chord(y)
        if wc.method == "ft_fold":
            _put(ps["skin"], Skin(wc, ys, lambda y: (0.0, wc.sec(y)["x_te"], lambda x: np.maximum(wc.upp(y, x) - t, wc.low(y, x) + t), lambda x: wc.upp(y, x)), K=26))
            if "spar" in ps:
                sp = ps["spar"]
                ya, yb = sp.__dict__.get("span", (y0, y1))
                Y = [ya] + [y for y in ys if ya < y < yb] + [yb]
                if getattr(sp, "flat", False):
                    wd = lambda y: min(max(0.16 * wc.chord(y), 14.0), 45.0) / 2
                    _put(sp, Skin(wc, Y, lambda y: (wc.spar_x(y, y0, y1) - wd(y), wc.spar_x(y, y0, y1) + wd(y), lambda x: wc.low(y, x) + t,
                                                    lambda x: np.maximum(np.minimum(wc.low(y, x) + 2 * t, wc.upp(y, x) - t), wc.low(y, x) + t + 0.2)), K=6))
                    continue
                dim = lambda y: fb.spar_box_dims(wc, wc.sec(y), wc.spar_x(y, y0, y1) / wc.chord(y))
                xs = lambda y: wc.spar_x(y, y0, y1)
                top = lambda y: (xs(y) - dim(y)[0] / 2, xs(y) + dim(y)[0] / 2, lambda x: wc.low(y, xs(y)) + t + dim(y)[1] - t, lambda x: wc.low(y, xs(y)) + t + dim(y)[1])
                _put(sp, Skin(wc, Y, top, K=2))
                for sg in (-1, 1):
                    wall = lambda y, sg=sg: (*sorted((xs(y) + sg * dim(y)[0] / 2, xs(y) + sg * (dim(y)[0] / 2 - t))), lambda x: wc.low(y, x) + t,
                                             lambda x: np.maximum(wc.low(y, xs(y)) + dim(y)[1], wc.low(y, x) + t + 0.1))
                    _put(sp, Skin(wc, Y, wall, K=1, grid=np.array([0.0, 1.0])))
        else:
            fs = wc.f_step(y0, y1)
            z = lambda v: (lambda x: np.full_like(x, v))
            n = 1
            if "step" in ps:
                _put(ps["step"], Skin(wc, ys, lambda y: (0.0, min(fs * full(y), wc.x_be(y) - 2), z(t), z(2 * t)), K=4))
                n = 2
            if "dbl" in ps:
                _put(ps["dbl"], Skin(wc, ys, lambda y: (0.0, wc.f_dbl() * full(y), z(n * t), z((n + 1) * t)), K=4))


def _ribs(wc):
    if wc.method != "ft_fold":
        return []
    t, foam, out = wc.t, wc.foam, []
    st = [t / 2, wc.L - t / 2 - (21.0 if wc.tip else 0.0)]
    for a, b in zip(wc.tr[:-1], wc.tr[1:]):                  # en un quiebro de diedro, una a cada lado
        if any(abs(a[1] - y) < 0.5 for y in wc.full.breaks):
            st += [a[1] - t / 2 - 0.5, a[1] + t / 2 + 0.5]
        elif foam["spar"] != "foam_box":
            st.append(a[1])
    if foam["spar"] != "foam_box":
        st += [0.5 * (a + b) for a, b, _ in wc.tr if b - a > 250]
    st = sorted(st)
    d_ = None if foam["spar"] == "foam_box" else (wc.spar_d if foam["spar"] == "carbon" else 3.2)
    for j, y in enumerate(st):
        y0, y1, ps = next((q for q in wc.tr if q[0] <= y <= q[1]), wc.tr[-1])
        sec = wc.sec(y)
        xs = wc.spar_x(y, y0, y1)
        P, hole = fb.rib_polygon(wc, sec, d_, xs / sec["c"])
        if P is None or np.ptp(_arr(P)[:, 1]) < max(4.0, 0.8 * t) or np.ptp(_arr(P)[:, 0]) < 20:
            continue
        nm = "Costilla de raíz" if j == 0 else "Costilla de punta" if j == len(st) - 1 else f"Costilla {j + 1}"
        r = Part(f"rib_{j + 1}", nm, "rib", qty=2, where=f"Dentro de cada semiala, a {y:.0f} mm del centro (de pie, en la dirección del vuelo).",
                 how="Pégala sobre el intradós antes de cerrar el extradós; da la forma del perfil.")
        P = _arr(P)
        ya, yb = ps["spar"].__dict__.get("span", (0, 0)) if "spar" in ps else (0, 0)
        if ya < y + t / 2 and y - t / 2 < yb:                # muesca por abajo para el larguero en U (que va seguido)
            w_, h_ = fb.spar_box_dims(wc, sec, xs / sec["c"])
            if getattr(ps["spar"], "flat", False):
                w_, h_ = min(max(0.16 * sec["c"], 14.0), 45.0), t
            z0 = float(wc.low(y, xs)) + t
            a, b, top = xs - w_ / 2 - 0.4, xs + w_ / 2 + 0.4, z0 + h_ + 0.4
            hi = lambda x: float(np.interp(x, sec["g"], sec["up"])) - t
            lo = lambda x: float(np.interp(x, sec["g"], sec["zl"])) + t
            x0, x1 = P[:, 0].min(), P[:, 0].max()
            gx = sec["g"]
            rest = []                                        # el larguero ocupa casi todo el alto: la costilla son dos trozos, delante y detrás
            for u, v, nm2, k in ((x0, a, "delante", "a"), (b, x1, "detrás", "b")):
                g = np.r_[u, gx[(gx > u) & (gx < v)][::3], v]
                Q = np.array([(x, lo(x)) for x in g] + [(x, hi(x)) for x in g[::-1]]) if v - u > 18 else None
                if Q is not None and np.ptp(Q[:, 1]) >= 5:
                    rest.append((Q, nm2, k))
            if rest:
                for Q, nm2, k in rest:
                    q = Part(f"rib_{j + 1}{k}", f"{nm}, trozo de {nm2}", "rib", qty=2, where=f"Dentro de cada semiala, a {y:.0f} mm del centro, "
                             f"{'delante' if k == 'a' else 'detrás'} del larguero en U.", how=r.how)
                    q.add("cut", Q, closed=True)
                    q.glue_mm = 2 * np.ptp(Q[:, 0])
                    q.label()
                    _put(q, _rib_sol(wc, y, [Q]))
                    out.append(q)
            continue                                         # (si no queda sitio ni delante ni detrás, el propio larguero hace de costilla)
        r.add("cut", P, closed=True)
        if hole is not None:
            r.add("cut", hole, closed=True, hole=True)
        r.glue_mm = 2 * sec["c"]
        r.label()
        out.append(_put(r, _rib_sol(wc, y, [P] + ([hole] if hole is not None else []))))
    return out


def _rib_sol(wc, y, C):
    O, U, V = wc.world(y, [0.0], 0.0)[0], wc.world(y, [1.0], 0.0)[0], wc.world(y, [0.0], 1.0)[0]
    return Sol(C, Flat(O, U - O, V - O), -wc.t / 2, wc.t / 2)


def _tip_plate(wc, ctx):
    """Punta curva (redonda, en flecha o elíptica) de un ala plegada: placa plana con una lengüeta que entra entre las dos pieles."""
    if not wc.tip:
        return []
    S, y0, t = _smooth(wc.full), wc.tip, wc.t
    dy = math.cos(S.dih_at(y0 + 1))
    if wc.w["shape"] == "elliptic":                          # la curva exacta (los nodos del diseño son puntos de la elipse)
        th = np.linspace(math.acos(min(y0 / S.L, 1)), 0, 14)
        ys = sorted(set((np.cos(th) * S.L).round(3)) - {S.L}) + [S.L * 0.9995]
        c = lambda y: S.cr * max(math.sqrt(max(1 - (y / S.L) ** 2, 0)), 0.1)
        xl = lambda y: S.x0 + wc.w["ell_ref"] * (S.cr - c(y)) + wc.w["sweep"] * y / S.L
    else:
        ys = [y0] + [n[0] for n in S.nodes if n[0] > y0 + 0.5]
        c, xl = (lambda y: S.chord(y / S.L)), (lambda y: S.xle(y / S.L))
    X0 = wc.xle(y0)
    sec = wc.sec(y0)
    g = sec["g"]
    zt = float(np.interp(0.4 * sec["c"], g, sec["zl"])) + t          # la lengüeta apoya en el intradós al 40 % de la cuerda
    fits = (g > 0.12 * sec["c"]) & (g < wc.x_fix(y0) - 4) & (sec["up"] - t >= zt + t - 0.4) & (np.abs(sec["zl"] + t - zt) < 0.6)
    i = int(np.argmin(np.abs(g - 0.4 * sec["c"])))
    lo_, hi_ = i, i
    while fits[i] and fits[lo_ - 1]:
        lo_ -= 1
    while fits[i] and hi_ + 1 < len(g) and fits[hi_ + 1]:
        hi_ += 1
    a, b = float(g[lo_]) + 1, min(float(g[hi_]) - 1, 0.65 * sec["c"])
    out = [[0.0, -(xl(y0) - X0)]] + [[(y - y0) / dy, -(xl(y) - X0)] for y in ys[1:]]
    out += [[(y - y0) / dy, -(xl(y) - X0 + c(y))] for y in ys[::-1]]
    tongue = bool(fits[i]) and b - a > 20
    if tongue:
        out += [[0.0, -b], [-20.0, -b], [-20.0, -a], [0.0, -a]]
    p = Part("wing_tip", "Punta del ala derecha", "wing", qty=2, mirror=True, name_mirror="Punta del ala izquierda",
             where=f"En la punta de cada semiala, desde {y0:.0f} mm del centro.",
             how=("Mete la lengüeta entre las dos pieles y pégala sobre el intradós; " if tongue else "Pégala a tope contra la costilla de punta y refuérzala con cinta; ")
             + "lija el canto redondo.")
    p.add("cut", out, closed=True)
    if tongue:
        p.add("ref", [[0, -a], [0, -b]], name="borde del ala")
        p.text(-10, -(a + b) / 2, "lengüeta", 2.6, 90)
    p.glue_mm = 2 * sec["c"]
    p.label()
    zl = zt if tongue else zt - t + 0.5
    O = wc.world(y0, [0.0], zl)[0]
    U = wc.world(y0, [0.0], 0.0)[0] - np.array([wc.xle(y0) - wc.xle(y0 - 1), 0, 0])
    U = np.array([0.0, math.cos(S.dih_at(y0 + 1)), math.sin(S.dih_at(y0 + 1))])
    V = wc.world(y0, [0.0], 0.0)[0] - wc.world(y0, [1.0], 0.0)[0]
    return [_put(p, Sol([p.outline()], Flat(O, U, V), 0.0, t))]


def _keys(wc, ctx):
    """Llave central y de unión (por debajo del ala) y plantillas de diedro."""
    t, out, d = wc.t, [], wc.w
    dih0 = wc.S.nodes[0][3] if wc.S.multi else d["dihedral"]
    cr = wc.chord(0)
    x0 = 0.08 * cr if wc.method == "ft_fold" else 0.0
    kw, kl = min(0.6 * cr, 160.0) if not wc.tech else min(0.42 * cr, 110.0), min(0.9 * wc.tr[0][1], 200.0 if not wc.tech else 170.0)
    lim = ctx.get("key_max", {}).get(wc.kind)
    if lim and 80 <= 2 * lim < kl:                           # la llave acaba antes de la placa del tren, que va pegada al mismo intradós
        kl = 2 * lim
    if len(wc.tr) > 1:                                       # y deja sitio a la llave de la primera unión
        kl = min(kl, 2 * max(wc.tr[0][1] - 42.0, 0.45 * wc.tr[0][1]))
    dx = abs(wc.xle(kl / 2) - wc.xle(0.0))                   # en un ala con flecha, la llave va en «V» como ella
    dx = dx * (1 if wc.xle(kl / 2) > wc.xle(0.0) else -1) if dx > 3 else 0.0
    key = Part("key_center", "Llave central", "key", where="Por debajo del centro del ala, mitad en cada semiala, "
               + (f"a {x0:.0f} mm del borde de ataque." if x0 else "desde el borde de ataque."),
               how=("Marca la línea azul para que se doble con el diedro y pégala con cola; luego cinta de embalar por encima y por debajo."
                    if abs(dih0) > 0.3 else "Pégala con cola; luego cinta de embalar por encima y por debajo del centro."))
    key.add("cut", fb._rect(0, 0, kl, kw) if not dx else [[0, dx], [kl / 2, 0], [kl, dx], [kl, dx + kw], [kl / 2, kw], [0, dx + kw]], closed=True)
    if abs(dih0) > 0.3:
        key.add("score", [[kl / 2, 0], [kl / 2, kw]])
    key.text(kl / 2, kw * 0.82, "centro del ala", 3)
    key.glue_mm = 2 * kl
    key.label()
    wc.keys.append((0.0, kl / 2, x0, x0 + kw))
    sk = lambda ya, yb, xa, w: Skin(wc, [ya, (ya + yb) / 2, yb], lambda y: (xa(y), xa(y) + w, lambda x: wc.low(y, x) - t, lambda x: wc.low(y, x)), K=6)
    _put(key, sk(0.0, kl / 2, lambda y: x0, kw))
    out.append(key)
    if abs(dih0) > 0.3:
        out.append(_gauge(ctx, "dihedral_gauge", 2 * dih0, "centro", wc.L, "las dos semialas por el centro"))
        out[-1].name = "Plantilla de diedro" if not wc.full.breaks else "Plantilla de diedro: centro"
    ban = ctx.get("no_key") if wc.kind == "wing" else None   # (dos cuerpos: encima de ellos, y donde acaba lo recto, no hay llave)
    for j, (a, b) in enumerate(zip(wc.tr[:-1], wc.tr[1:]), start=1):
        u = a[1]
        if ban and ban[0] - 20 < u < ban[1] + 20:
            continue
        c = wc.chord(u)
        dl = 0.0
        if any(abs(u - y) < 0.5 for y in wc.full.breaks):
            dl = math.degrees(wc.S.dih_at(u + 1) - wc.S.dih_at(u - 1))
        prev = wc.keys[-1][1]                                # donde acaba la llave anterior
        gear = [abs(y - u) - 17.0 for y in ctx.get("gear_y", {}).get(wc.kind, []) if abs(y - u) > 35.0]        # y la placa del tren
        half = max(min([60.0, a[1] - a[0] - 4, b[1] - b[0] - 4, u - prev - 2] + gear + ([u - ban[1] - 2] if ban and u > ban[1] else [])), 18.0)
        x0j = 0.08 * c if wc.method == "ft_fold" else 0.0
        X = wc.xle(u) + x0j
        wj = 0.5 * c
        if wc.tech:                                          # si ahí hay un mando, la llave acaba delante de su bisagra: por debajo no lo dejaría bajar
            wj = max(min([wj] + [wc.xle(v) + wc.hinge_at(q, v) * wc.chord(v) - 3.0 - max(X, wc.xle(v)) for q in wc.ctrls for v in np.linspace(u - half, u + half, 7) if q["sa"] - 2 <= v <= q["sb"] + 2]), 20.0)
        kk = Part(f"key_{j}", f"Llave de unión {j}", "key", qty=2, where=f"Por debajo de la unión de los tramos {j} y {j + 1} (a {u:.0f} mm del centro), mitad en cada tramo.",
                  how=(f"Marca la línea azul y dóblala {abs(dl):.0f}° (usa su plantilla); lija los cantos de los dos tramos {abs(dl) / 2:.0f}° para que cierren. " if dl else "")
                  + "Pégala centrada en la unión; cinta por encima.")
        kk.add("cut", fb._rect(0, 0, 2 * half, wj), closed=True)
        kk.add("score" if dl else "ref", [[half, 0], [half, wj]], **({} if dl else {"name": "unión"}))
        kk.glue_mm = 4 * half
        kk.label()
        wc.keys.append((u - half, u + half, x0j, x0j + wj))
        for ya, yb in ((u - half, u), (u, u + half)):
            _put(kk, sk(ya, yb, lambda y: min(max(X - wc.xle(y), 0.0), 0.45 * wc.chord(y)), wj))
        out.append(kk)
        if dl:
            g = _gauge(ctx, f"dihedral_gauge_{j}", dl, f"quiebro a {u:.0f} mm", wc.L - u, f"los tramos {j} y {j + 1} de cada semiala")
            g.brk = u
            out.append(g)
    return out


# ------------------------------------------------------------------------------------------------------------ montantes
def _bar(P0, P1, h):
    P0, P1 = np.asarray(P0, float), np.asarray(P1, float)
    u = (P1 - P0) / np.hypot(*(P1 - P0))
    n = np.array([-u[1], u[0]]) * h
    return [P0 + n, P0 - n, P1 - n, P1 + n]


def _core(p, P0, P1, trim=1.2):
    """Ranura para la varilla del alma entre dos puntos del dibujo: dos cortes hasta el papel y la espuma de en medio fuera."""
    P0, P1 = np.asarray(P0, float), np.asarray(P1, float)
    u = (P1 - P0) / np.hypot(*(P1 - P0))
    o = p.outline()
    ends = []
    for a, s in ((P0, 1.0), (P1, -1.0)):                     # los dos extremos, dentro del contorno aunque el borde vaya inclinado
        k = trim
        while o is not None and k < 14 and not fb._pip_many(np.array([a + s * u * k + np.array([-u[1], u[0]]) * h for h in (-ROD / 2 - 0.2, 0, ROD / 2 + 0.2)]), _arr(o)).all():
            k += 0.5
        ends.append(a + s * u * k)
    q = _bar(*ends, ROD / 2 + 0.2)
    p.add("bfold", [q[0], q[3]])
    p.add("bfold", [q[1], q[2]])
    p.add("remove", q, closed=True, what="foam")


def _plate_xz(p, C, y, sg=1.0, both=True, w0=0.0, w1=5.0, group=None):
    """Sólido de una placa vertical en el plano XZ (contornos en (X, Z) del mundo), de y + w0 a y + w1."""
    return _put(p, Sol(C, Flat((0, y, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)), w0, w1, both, group))


def _layers(pid, name, name_m, group, out2, holes, where, how, cores, y0, t, texts=()):
    """Pieza de dos capas de espuma con varilla por dentro: capa «a» con la ranura (la de dentro) y capa «b» de tapa. out2 y holes en (X, Z)."""
    O = _arr(out2)
    lo = O.min(0)
    res = []
    for k, (nm, w) in enumerate((("capa con ranura", 0.0), ("tapa", t))):
        p = Part(f"{pid}{'ab'[k]}", f"{name}: {nm}", group, qty=2, mirror=True, name_mirror=f"{name_m}: {nm}", where=where, how=how)
        p.add("cut", O - lo, closed=True)
        for h in holes:
            p.add("cut", _arr(h) - lo, closed=True, hole=True)
        if k == 0:
            for a, b in cores:
                _core(p, np.asarray(a) - lo, np.asarray(b) - lo)
            for x, z, s, ang in texts:
                p.text(x - lo[0], z - lo[1], s, 2.6, ang)
        p.glue_mm = 3 * float(np.hypot(*np.diff(O, axis=0).T).sum()) * (0.5 if k else 1)
        p.label()
        _plate_xz(p, [O] + [_arr(h) for h in holes], y0, w0=w, w1=w + t)
        res.append(p)
    return res


def _feet(wc, y):
    """Fracciones de cuerda (delante, detrás) donde entran las varillas: en el larguero y delante de la bisagra."""
    f = wc.spar_pos + (0.0 if wc.foam["spar"] == "foam_box" else (wc.spar_d / 2 + 5) / wc.chord(y))
    r = max(min(0.62, wc.hinge(y) - 14 / wc.chord(y)), f + 0.2)
    m = 7.0 / wc.chord(y)
    for e in wc.edges(y):                                    # lejos del canto de una capa
        f, r = e - m if abs(f - e) < m else f, e + m if abs(r - e) < m else r
    return f, r


def _pad(ctx, wc, y, x, side, r=ROD / 2 + 0.15):
    """Agujero de la varilla en la piel (side +1 = extradós) y su taco de refuerzo por dentro / por la otra cara."""
    p, m = wc.mark(y, side)
    if p is None:
        return
    for q in (wc.layers(y, x) if wc.method != "ft_fold" else (p,)):
        u, v = m(x)
        if not any(w.get("rod") and np.hypot(*(np.mean(w["pts"], 0) - (u, v))) < 0.05 for w in q.paths):       # (ala del medio de un triplano: la varilla de arriba y la de abajo, por el mismo agujero)
            q.add("cut", fb._circle(u, v, r, 14), closed=True, hole=True, rod=True)
    ctx["pads"] = ctx.get("pads", 0) + 2
    ctx.setdefault("rod_holes", []).append((wc.kind, side, wc.world(y, [x], float(wc.upp(y, x) if side > 0 else wc.under(y, x)))[0]))


def strut_parts(d, foam, F, box, W, ctx):
    """Montantes entre alas, cabaña y tornapuntas, con alma de varilla; plantilla de decalaje."""
    t, out = foam["thickness"], []
    surfs = {k: w.full for k, w in W.items()}
    L = body.strut_data(d, F, surfs)
    s = d.get("struts") or {}
    lw = max(s.get("chord", 14), 20.0) / 2
    if s.get("on") and s.get("cabane", True) and s.get("kind") != "wing" and not any(m.get("cabane") for m in L) and box.above:
        wc = min(box.above, key=lambda q: q[1])[0]           # parasol: un ala sola por encima del fuselaje también lleva cabaña
        L = L + [{"id": "cabane_R", "kind": "N", "lo": None, "hi": wc.full, "y": 0.0, "cabane": True}]
    jig = {}
    n = 0
    for m in L:
        if m["kind"] == "wing":
            out += _brace(d, foam, box, W["wing"], m, ctx)
            continue
        hi = W[m["hi"].kind]
        lo = W[m["lo"].kind] if m["lo"] is not None else None
        cab = bool(m.get("cabane"))
        y = m["y"]
        if cab:
            Xm = float(hi.world(0.0, [0.45 * hi.chord(0)], 0.0)[0, 0])
            y = box.half_max(Xm - 40, Xm + 40) if lo is None else max(y, 12.0)
        else:
            joints = [q[1] for w in (hi, lo) for q in w.tr[:-1]]
            for dv in [0] + [v * sg for v in range(4, 60, 4) for sg in (-1, 1)]:       # que no caiga en una unión de tramos
                if all(abs(y + dv - j) > 72 or abs(y + dv - j) > 0.5 * hi.L for j in joints) and 20 < y + dv < min(hi.L, lo.L) - 15:
                    y += dv
                    break
        yh = y + t - ROD / 2                                 # eje de las varillas: dentro de la capa de la ranura
        kind = "N" if cab else m["kind"]
        fh = [f * hi.chord(yh) for f in _feet(hi, yh)]
        U = [hi.world(yh, [x], float(hi.under(yh, x)))[0][[0, 2]] for x in fh]
        if lo is not None:
            f = _feet(lo, yh)
            fl = [f[0] * lo.chord(yh), f[1] * lo.chord(yh)] if kind != "V" else [0.5 * (f[0] + f[1]) * lo.chord(yh)]
            D_ = [lo.world(yh, [x], float(lo.upp(yh, x)))[0][[0, 2]] for x in fl]
            line = lo.face(yh, 1)
            bot = lambda X: np.interp(X, line[:, 0], line[:, 1])
        else:
            ov = min(40.0, 0.45 * (box.z("top", U[0][0]) - box.z("bot", U[0][0])))
            zb = min(box.z("top", x) for x in np.linspace(U[0][0] - lw, U[1][0] + lw, 7)) - ov
            D_ = [np.array([min(max(q[0], box.X0 + lw + 2), box.X1 - lw - 2), zb]) for q in U]
            bot = lambda X: np.full_like(np.asarray(X, float), zb)
        g = 0.3
        rods = [(D_[0], U[0]), (D_[-1], U[1])]
        up = hi.face(yh, -1)
        xb = np.linspace(D_[0][0] - lw, D_[-1][0] + lw, 14)
        xt = np.linspace(U[0][0] - lw, U[1][0] + lw, 14)
        O = np.vstack([np.c_[xb, bot(xb) + (g if lo is not None else 0)], np.c_[xt, np.interp(xt, up[:, 0], up[:, 1]) - g][::-1]])
        holes = []
        if kind != "I":                                     # aligerado: triángulos entre las patas y la diagonal
            a, b = rods
            inner = [np.array([min(O[:, 0]) - 50, O[:, 1].min() - 50]), np.array([max(O[:, 0]) + 50, O[:, 1].min() - 50]),
                     np.array([max(O[:, 0]) + 50, O[:, 1].max() + 50]), np.array([min(O[:, 0]) - 50, O[:, 1].max() + 50])]
            zt, zl = float(O[14:, 1].min()) - 10, max(float(O[:14, 1].max()) + 10, box.z("top", U[0][0]) + 6 if lo is None else -1e9)
            q = clip_half(inner, a[1], a[0], lw)
            q = clip_half(q, b[0], b[1], lw)
            q = clip_half(q, (0, zl), (1, zl))
            q = clip_half(q, (1, zt), (0, zt))
            diag = {"N": [(b[0], a[1])], "X": [(b[0], a[1]), (a[0], b[1])], "V": []}[kind]
            cells = [q]
            for p0, p1 in diag:
                cells = [c for k in cells for c in (clip_half(k, p0, p1, 7), clip_half(k, p1, p0, 7)) if len(c) > 2]
            holes = [_round(c) for c in cells if len(c) > 2 and abs(fb._area(c)) > 200]
        n += 1
        nm = ("Montante de cabaña" + (f" {n}" if any(q.id.startswith("cabane") for q in out) else "")) if cab else f"Montante en {kind}" + (f" {n}" if len(L) > 2 else "")
        pid = (m["id"].replace("_R", "_") if cab else f"strut_{m['id'].split('_R')[-1]}_")
        where = (f"A cada lado del fuselaje, pegado por fuera del lateral; sube hasta el ala {'superior' if hi.kind == 'wing2' else 'de encima'}." if lo is None else
                 f"A {yh:.0f} mm del centro, entre el {'ala media' if 'media' in lo.label else lo.label.lower()} y el {'ala media' if 'media' in hi.label else hi.label.lower()}.")
        out += _layers(pid, nm + " derecho", nm + " izquierdo", "strut", O, holes, where,
                       "Quita la espuma rayada, pega ahí las varillas Ø3 (asoman 9 mm por cada extremo) y ciérralo con la tapa. Las varillas entran en los agujeros de las alas.",
                       [(a, b) for a, b in rods], y, t, texts=())
        ends = []
        for a, b in rods:
            u = (b - a) / np.hypot(*(b - a))
            p0, p1 = a - u * (9 if lo is not None else 0), b + u * 9
            ends.append([(p0[0], yh, p0[1]), (p1[0], yh, p1[1])])
            ln = float(np.hypot(*(p1 - p0)))
            ctx.setdefault("rods", []).append((ROD, ln, 2, "montantes" if not cab else "cabaña"))
        ctx["extra3d"].append((f"{pid}rod", "Varilla Ø3 (alma del montante)", "rod", [Rod(e, ROD / 2) for e in ends]))
        for x in fh:
            _pad(ctx, hi, yh, x, -1)
        if lo is not None:
            for x in fl:
                _pad(ctx, lo, yh, x, 1)
            jig[(lo.kind, hi.kind)] = (lo, hi, yh)
        else:
            for a in ("side",):
                box.marks.append(("ref", [[O[:, 0].min(), zb], [O[:, 0].min(), 1e3], [O[:, 0].max(), 1e3], [O[:, 0].max(), zb]], "cabaña"))
    ctx["pads"] = ctx.get("pads", 0)
    if ctx["pads"]:
        p = Part("strut_pad", "Taco de refuerzo de montante", "strut", qty=ctx["pads"], where="Por dentro de la piel del ala (o por la otra cara de la placa), centrado en cada "
                 "agujero de varilla de los montantes.", how="Pégalo antes de cerrar el ala y repasa el agujero con la propia varilla: así agarra 10 mm de espuma.")
        p.add("cut", fb._rect(0, 0, 30, 24), closed=True)
        p.add("cut", fb._circle(15, 12, ROD / 2 + 0.15, 14), closed=True, hole=True)
        p.glue_mm = 60
        p.label()
        out.append(p)
    pairs = dict(jig)
    if not pairs:                                            # sin montantes también hace falta para colocar el ala de arriba
        st = sorted((w for w in W.values() if w.full.role in ("main", "upper", "lower", "middle")), key=lambda w: w.world(0, [0], 0.0)[0, 2])
        pairs = {(a.kind, b.kind): (a, b, 0.5 * min(a.L, b.L)) for a, b in zip(st[:-1], st[1:])}
    for i, (lo, hi, yh) in enumerate(pairs.values(), start=1):
        out.append(_jig(ctx, lo, hi, 0.55 * yh, i if len(pairs) > 1 else 0, t))
    return out


def _round(P, r=4.0):
    """Mata las esquinas de un hueco (más fácil de cortar y no se raja)."""
    P, out = _ccw(P), []
    for i in range(len(P)):
        a, b, c = P[i - 1], P[i], P[(i + 1) % len(P)]
        for q in (a, c):
            k = min(r, 0.4 * np.hypot(*(q - b)))
            out.append(b + (q - b) / max(np.hypot(*(q - b)), 1e-9) * k)
    return np.array(out)


def _jig(ctx, lo, hi, y, i, t):
    """Plantilla de decalaje: una placa que apoya en el extradós de abajo y en el intradós de arriba, con dos topes en los bordes de ataque.
    Da a la vez la separación, el decalaje y la incidencia relativa."""
    y = max(y, 0.12 * hi.L)
    lab = f"{lo.label.lower()} ↔ {hi.label.lower()}"
    A, B = lo.face(y, 1), hi.face(y, -1)
    ca, cb = lo.chord(y), hi.chord(y)
    la, lb = lo.face(y, -1)[0], hi.face(y, 1)[0]
    xa, xb = A[0, 0], B[0, 0]
    ea, eb = xa + 0.62 * ca, xb + 0.62 * cb
    g = 0.3
    bot = [(xa - 12, A[0, 1] - 9), (xa - g, A[0, 1] - 9), (xa - g, A[0, 1] + g)] + [(x, float(np.interp(x, A[:, 0], A[:, 1])) + g) for x in np.linspace(xa + 1, ea, 16)]
    top = [(x, float(np.interp(x, B[:, 0], B[:, 1])) - g) for x in np.linspace(eb, xb + 1, 16)] + [(xb - g, B[0, 1] - g), (xb - g, B[0, 1] + 9), (xb - 12, B[0, 1] + 9)]
    O = _arr(bot + top)
    lo_ = O.min(0)
    stag, gap = float(hi.world(0, [0.0], 0.0)[0, 0] - lo.world(0, [0.0], 0.0)[0, 0]), float(hi.world(0, [0.0], 0.0)[0, 2] - lo.world(0, [0.0], 0.0)[0, 2])
    dec = hi.S.incidence - lo.S.incidence
    p = Part("stagger_jig" + (f"_{i}" if i else ""), "Plantilla de decalaje" + (f" {i}" if i else ""), "template", qty=2,
             where=f"Sólo para montar ({lab}): una a cada lado, a {y:.0f} mm del centro. No va en el avión.",
             how=f"Apóyala en el ala de abajo con el tope contra su borde de ataque y asienta encima la otra ala: quedan con {gap:.0f} mm de separación, "
                 f"{abs(stag):.0f} mm de decalaje {'(la de arriba más adelante)' if stag < 0 else '(la de arriba más atrás)' if stag > 0 else ''} y {dec:+.1f}° de diferencia de incidencia. "
                 "Pega entonces los montantes y retírala.")
    p.add("cut", O - lo_, closed=True)
    m = O.mean(0) - lo_
    p.text(m[0], m[1] - 14, f"decalaje {stag:+.0f} mm · separación {gap:.0f} mm · {dec:+.1f}°", 3)
    p.label(at=(m[0], m[1]))
    p.jig = {"lo": lo.kind, "hi": hi.kind, "y": y, "stagger": stag, "gap": gap, "decalage": dec, "contour": O}
    return p


def _brace(d, foam, box, wc, m, ctx):
    """Tornapunta de un ala alta: del costado bajo del fuselaje al intradós, dos capas con una varilla dentro."""
    t = foam["thickness"]
    y = m["st"]
    for a_, b_, _, _ in wc.keys:
        if a_ - 16 < y < b_ + 16 and b_ + 17 < wc.L - 20:
            y = b_ + 17
    x = _feet(wc, y)[0] * wc.chord(y)
    Q = wc.world(y, [x], float(wc.under(y, x)))[0]
    X = min(max(float(Q[0]), box.X0 + 25), box.X1 - 25)
    zb = box.z("bot", X) + 0.16 * (box.z("top", X) - box.z("bot", X))
    P = np.array([X, box.half(X), zb])
    u = Q - P
    ln = float(np.linalg.norm(u))
    if ln < 40 or u[2] < 20:
        ctx["warn"]("warn", "La tornapunta no cabe: hace falta un ala alta, bien por encima de la panza.")
        return []
    u /= ln
    a = math.degrees(math.atan2(u[2], u[1]))
    w = max(d["struts"]["chord"], 20.0)
    V = np.array([1.0, 0, 0]) - u * u[0]
    V /= np.linalg.norm(V)
    N = np.cross(u, V)
    if N[2] < 0:
        N = -N
    gs = [t * abs(u[2]) / max(abs(u[1]), 0.2) + 0.5, t * abs(u[1]) / max(abs(u[2]), 0.2) + 0.5]       # los extremos se cortan rectos y se lijan
    O = _arr(fb._rect(gs[0], -w / 2, ln - gs[1], w / 2))
    out = []
    for k, nm in enumerate(("capa con ranura", "tapa")):
        p = Part(f"strut_1_{'ab'[k]}", f"Tornapunta derecha: {nm}", "strut", qty=2, mirror=True, name_mirror=f"Tornapunta izquierda: {nm}",
                 where=f"De la parte baja del costado (X = {X:.0f} mm) al intradós del ala, a {y:.0f} mm del centro.",
                 how=f"Quita la espuma rayada, pega la varilla Ø3 (asoma 9 mm por cada extremo) y ciérrala con la tapa. Lija los extremos: {90 - a:.0f}° abajo y {a:.0f}° arriba.")
        p.add("cut", O - O.min(0), closed=True)
        if k == 0:
            _core(p, np.array([gs[0], 0]) - O.min(0), np.array([ln - gs[1], 0]) - O.min(0))
        p.glue_mm = 3 * ln
        p.label()
        out.append(_put(p, Sol([O], Flat(P, u, V, N), (k - 1) * t, k * t)))
    ctx.setdefault("rods", []).append((ROD, ln + 18, 2, "tornapuntas"))
    ctx["extra3d"].append(("strut_rod", "Varilla Ø3 (alma de la tornapunta)", "rod", [Rod([P - u * 9, Q + u * 9], ROD / 2)]))
    _pad(ctx, wc, y, x, -1)
    box.marks.append(("hole", [X, zb, ROD / 2 + 0.15], "tornapunta"))
    return out


# ------------------------------------------------------------------------------------------------------------ fuselaje de caja
def _need(pattern):
    """Hueco libre (mm) que pide un motor con esa cruz de tornillos."""
    a, b = (float(v) for v in str(pattern).split("x"))
    return max(a, b) + 9.0


def _splice(P, xa, xb, Q):
    """Polilínea (X creciente) con el tramo [xa, xb] sustituido por Q (escalones verticales en los extremos)."""
    P, Q = np.asarray(P, float), np.asarray(Q, float).reshape(-1, 2)
    e = 0.01
    z = lambda x: float(np.interp(x, P[:, 0], P[:, 1]))
    L, R = P[P[:, 0] < xa - 2 * e], P[P[:, 0] > xb + 2 * e]
    Q = Q[(Q[:, 0] > xa - 1e-6) & (Q[:, 0] < xb + 1e-6)] if len(Q) > 2 else Q
    Q = np.c_[np.clip(Q[:, 0], xa + e, xb - e), Q[:, 1]]
    if P[0, 0] < xa - e:
        L = np.vstack([L, [xa, z(xa)]])
    if P[-1, 0] > xb + e:
        R = np.vstack([[xb, z(xb)], R])
    out = np.vstack([L, Q, R])
    out[:, 0] = np.maximum.accumulate(out[:, 0] + 1e-7 * np.arange(len(out)))
    return out


def _no_slivers(P, w=1.0, h=1.5, ends=False):
    """Polilínea (X creciente) sin láminas: dientes o rendijas de menos de w mm de ancho y más de h mm de alto (dos cortes que casi coinciden).
    ends = y sin el resalte que deja un corte que acaba a menos de w mm del final."""
    P = np.asarray(P, float)
    X, Z, keep = P[:, 0], P[:, 1].copy(), np.ones(len(P), bool)
    for i in range(len(P)):
        for j in range(int(np.searchsorted(X, X[i] + w)) - 1, i + 1, -1) if keep[i] else ():
            q = Z[i + 1:j]
            if max(q.max() - max(Z[i], Z[j]), min(Z[i], Z[j]) - q.min()) > h:
                keep[i + 1:j] = False
                break
    for k in (np.flatnonzero(X < X[0] + w), np.flatnonzero(X > X[-1] - w)[::-1]) if ends else ():
        c = [m for m in range(1, len(k)) if abs(Z[k[m]] - Z[k[m - 1]]) > 2 * h]
        if c:
            Z[k[:c[-1]]] = Z[k[c[-1]]]
    return np.c_[X, Z][keep]


class Box:
    """Fuselaje de caja: lateral = techo(X)/panza(X) de la tabla de secciones, planta = semiancho(X). Las alas, la cola, los motores y las tapas
    van modificando el contorno; al final `parts()` saca las piezas. Ancho interior en la cola = un grosor: ahí va la quilla (o la deriva)."""
    mouth = None

    def __init__(self, d, F, foam, ctx, end=None, boom=None):
        self.d, self.F, self.foam, self.ctx, t = d, F, foam, ctx, foam["thickness"]
        self.t = t
        f, e = d["fuselage"], d.get("engines") or {"layout": "nose"}
        self.lay, self.kind = e["layout"], getattr(F, "kind", "classic") or "classic"
        self.closed = bool(getattr(F, "closed_nose", not f["firewall"]["on"]))
        self.pusher = self.lay == "pusher" and f["firewall"]["on"]
        L = F.Ln
        self.X0, self.X1 = 0.0, float(L if end is None else min(end, L))
        cl = (getattr(F, "_cl", None) or {"close": 0.1})["close"] * L
        facet = None
        if self.closed:
            for x in np.linspace(0.06, 0.8, 38) * cl:        # donde el morro ya mide lo bastante para una tapa de unos 25 × 25 mm
                if F.ab(x)[0] >= 1.5 * t + 6 and 2 * F.ab(x)[1] >= 26:
                    break
            self.X0, facet = float(x), (float(x), max(0.62 * cl, float(x) + 30))
        rear = None
        if getattr(F, "_tl", None) and end is None:
            c2 = F._tl["close"] * L
            self.X1, rear = L - 0.1 * c2, (L - 0.6 * c2, L - 0.1 * c2)
        steps = list(getattr(F, "steps", []) or [])
        self.step = steps[0] if steps else None
        X = set(np.linspace(self.X0, self.X1, max(20, int((self.X1 - self.X0) / 9))).tolist())
        for s in steps:
            X |= {s - 0.01, s + 0.55}
        X |= {q for q in (F.nose, getattr(F, "xte", None)) if q and self.X0 < q < self.X1 and self.kind == "classic"}
        X |= {q for r in (facet, rear) if r for q in r}
        X = np.array(sorted(x for x in X if self.X0 <= x <= self.X1))
        X = X[np.r_[True, np.diff(X) > 0.3]]

        def prof(x):
            if hasattr(F, "prof"):
                P = F.prof(x)
                return np.c_[P[:, 0], P[:, 1] + P[:, 2], P[:, 1] - P[:, 3]]
            r = []
            for v in x:
                a, b = F.ab(v)
                r.append((a, F.zc(v) + b, F.zc(v) - b))
            return np.array(r)
        A = prof(X)
        for r in (facet, rear):                              # morro redondo → caras planas entre la tapa y el cuerpo
            if r:
                k = (X >= r[0] - 1e-6) & (X <= r[1] + 1e-6)
                E = prof(np.array(r))
                A[k] = E[0] + (E[1] - E[0]) * ((X[k] - r[0]) / (r[1] - r[0]))[:, None]
        a, top, bot = A.T.copy()
        w = np.ones_like(X)

        def least(hw, hh, w, z=None):
            """Semiancho y alto mínimos donde w = 1 (se pierden poco a poco)."""
            nonlocal a, top, bot
            a = np.maximum(a, a + (hw - a) * w)
            mid = 0.5 * (top + bot) if z is None else np.full_like(top, z)
            nt, nb = np.maximum(top, mid + hh / 2), np.minimum(bot, mid - hh / 2)
            top, bot = top + (nt - top) * w, bot + (nb - bot) * w
        a = np.maximum(a, 1.5 * t + 0.2)
        bot = np.minimum(bot, top - max(4 * t, 18.0))
        ramp = lambda x0, x1: np.clip((X - x0) / (x1 - x0), 0, 1)
        nd = _need(e.get("pattern", f["firewall"]["pattern"]))
        self.mouth = None                                    # reactor con la boca en el morro: un marco abierto, tan grande como pide la turbina
        if getattr(F, "mouth", False) and end is None:
            want, rim = 0.95 * body.edf_data(d, F)["afan"], 7.0
            hw, hh = float(a[0]), float(top[0] - bot[0])
            k = 1.0
            while 4 * (k * hw - t - 0.15 - rim) * (k * hh / 2 - t - 0.15 - rim) < want and k < 1.6:
                k += 0.01
            if k > 1.0:
                least(k * hw, k * hh, 1 - ramp(0, 90))
            self.mouth = {"rim": rim, "area": 4 * (k * hw - t - 0.15 - rim) * (k * hh / 2 - t - 0.15 - rim)}
        elif not self.closed:
            least(nd / 2 + t, nd + 2 * t, 1 - ramp(0, 60))
        if self.pusher:
            least(nd / 2 + t, nd + 2 * t, ramp(self.X1 - 60, self.X1))
        self.edf = body.edf_data(d, F) if getattr(F, "v3", False) and end is None else None
        if self.edf:
            g = self.edf
            need = g["D"] + 3
            i = int(np.searchsorted(X, g["x"]))
            if a[i] - t < need / 2 or top[i] - bot[i] - 2 * t < need:
                ctx["warn"]("info", f"La caja se ensancha un poco alrededor de la turbina para que quepan sus Ø{g['D']:g} mm.")
            least(need / 2 + t, need + 2 * t, ramp(g["x"] - 70, g["x"] - 10), g["z"])
        if boom:                                             # salida de la viga o del tubo de cola por detrás
            least(boom["b"] / 2 + t + 0.3, boom["b"] + 2 * t + 0.6, ramp(self.X1 - 105, self.X1 - 62), boom["zc"])
        for s in steps:                                      # el rediente es sólo del fondo: el costado no da ese saltito de ancho
            i = int(np.searchsorted(X, s + 0.3))
            if 0 < i < len(X):
                a[i:] += (a[i - 1] - a[i]) * np.clip(1 - (X[i:] - X[i]) / 60.0, 0, 1)
        self.X, self.a = X, a
        self.top, self.bot = np.c_[X, top], np.c_[X, bot]
        self.side = Bent(X, a, "side")
        inner = 2 * (a - t)
        k = np.where(inner >= 12.0)[0]
        self.Xq = float(X[k[-1]]) if len(k) else self.X0       # detrás de aquí no cabe piso: los laterales se cierran sobre la quilla
        if self.X1 - self.Xq < 15 or boom:                   # (con viga, la salida de atrás la llena ella: no hay quilla)
            self.Xq = self.X1
        self.cross, self.marks, self.roof_gaps, self.floor_gaps, self.roof_slots, self.side_slots = [], [], [], [], [], []
        self.boom = bool(boom)                               # la viga llena la salida de atrás: allí no cabe (ni hace falta) cuaderna
        self.former_req, self.fin_keel, self.above, self.side_holes, self.keel_top = [], None, [], [], []

    # --- consultas
    def z(self, k, X):
        P = self.top if k == "top" else self.bot
        return float(np.interp(X, P[:, 0], P[:, 1]))

    def deck(self, X):
        """Lo más alto en el centro: el lomo o, donde hay un ala asentada, su cara de arriba."""
        z = self.z("top", min(max(X, self.X0), self.X1))
        for c in self.cross:
            if c["mode"] == "saddle":
                q = c["wc"].z_at(X, 1.0, 1)
                z = max(z, q + 0.3) if q is not None else z
        return z

    def on_roof(self, xa, xb):
        return not any(p < xb + 3 and xa - 3 < r for p, r in self.roof_gaps)

    def half(self, X):
        return float(np.interp(X, self.X, self.a))

    def slip(self, X):
        """Cuánto se corre en X la cara de dentro del costado respecto de la de fuera (mm): el costado va inclinado en planta."""
        return self.t * float(np.interp(self.side.u(X), self.side.s, self.side.nx))

    def half_max(self, xa, xb):
        return max(self.half(x) for x in np.linspace(xa, xb, 9))

    # --- un ala que cruza (o se apoya en) el fuselaje
    def _wing_edge(self, wc, side, y):
        """Línea (X, Z) de una cara del ala justo donde pasa cada costado. En un ala con flecha, o donde el fuselaje se estrecha, cada X del costado
        toca el ala en otra estación: se toma lo más alto (cara de arriba) o lo más bajo (la de abajo, con llaves) en todo el grosor del costado."""
        f0 = wc.face(y, side)
        k = (self.X >= f0[0, 0] - 15) & (self.X <= f0[-1, 0] + 15)
        if not k.any():
            return f0
        a0, a1 = float(self.a[k].min()) - self.t, float(self.a[k].max())
        lim = lambda v: min(max(wc.full.station_at(v), 0.5), 0.92 * wc.L)
        lev = np.unique(np.round([lim(v) for v in np.linspace(a0, a1, max(3, int((a1 - a0) / 2.5) + 1))], 2))
        A = [wc.face(v, side) for v in lev]
        X = np.unique(np.round(np.concatenate([q[:, 0] for q in A]), 2))
        pick, out = (max if side > 0 else min), []
        for x in X:
            h = self.half(min(max(x, self.X0), self.X1))
            v0, v1 = lim(h - self.t) - 1.4, lim(h) + 1.4     # (fuera del bucle: es lo más caro de calcular)
            zs = [float(np.interp(x, q[:, 0], q[:, 1])) for v, q in zip(lev, A) if v0 <= v <= v1 and q[0, 0] - 0.01 <= x <= q[-1, 0] + 0.01]
            if zs:
                out.append((x, pick(zs)))
        return _no_slivers(out) if len(out) > 8 else f0

    def _make_room(self, P, L, sg, lab):
        """Donde el ala deja menos de 12 mm de costado (fuselaje fino), la panza baja (sg −1) o el lomo sube (+1) lo justo, con rampa suave."""
        need = L[:, 1] + sg * 12.3
        X = np.unique(np.r_[P[:, 0], np.linspace(max(L[0, 0] - 90, P[0, 0]), min(L[-1, 0] + 90, P[-1, 0]), 60)])
        Z = np.interp(X, P[:, 0], P[:, 1])
        W_ = (need[None, :] - sg * 0.22 * np.maximum(np.abs(X[:, None] - L[None, :, 0]) - 4.0, 0.0))
        N = np.maximum(Z, W_.max(1)) if sg > 0 else np.minimum(Z, W_.min(1))
        d = float(np.abs(N - Z).max())
        if d < 0.3:
            return P
        if d > 1.5:
            self.ctx["warn"]("info", f"{lab} casi llena el fuselaje: en foam {'el lomo sube' if sg > 0 else 'la panza baja'} {d:.0f} mm en esa zona para que el costado no quede cortado.")
        return np.c_[X, N]

    def add_wing(self, wc):
        Xm = float(wc.world(0, [0.4 * wc.chord(0)], 0.0)[0, 0])
        y = min(max(wc.full.station_at(self.half(min(max(Xm, self.X0), self.X1)) - self.t / 2), 1.0), 0.9 * wc.L)
        up, lo = self._wing_edge(wc, 1, y), self._wing_edge(wc, -1, y)
        xa, xb = min(lo[0, 0], up[0, 0]), max(lo[-1, 0], up[-1, 0])
        ce = np.vstack([wc.world(v, [0.0, wc.chord(v)], 0.0)[:, 0] for v in np.linspace(0, y, 5)])       # con flecha, el centro va más adelante (o atrás)
        ca, cb = min(xa, float(ce.min())), max(xb, float(ce.max()))
        g = np.linspace(xa + 0.1 * (xb - xa), xa + 0.8 * (xb - xa), 15)
        g = g[(g > self.X0) & (g < self.X1)]
        lab = wc.label if wc.many else "El ala"
        if len(g) < 5 or xb - self.X0 < 30 or self.X1 - xa < 30:
            self.ctx["warn"]("warn", f"{lab} queda por delante o por detrás del fuselaje: pégala con una base de espuma o alarga el fuselaje.")
            return None
        T, B = np.array([self.z("top", x) for x in g]), np.array([self.z("bot", x) for x in g])
        ru, rl = T - np.interp(g, up[:, 0], up[:, 1]), np.interp(g, lo[:, 0], lo[:, 1]) - B
        gap = float((np.interp(g, lo[:, 0], lo[:, 1]) - T).min())
        if gap > 15:
            self.above.append((wc, gap))
            return "above"
        if ru.min() < 12:
            mode = "saddle"
        elif rl.min() < 12:
            mode = "bottom"
        else:
            mode = "slot"
        ea, eb = max(xa - 0.4, self.X0), min(xb + 0.4, self.X1)
        if mode == "saddle":
            self.bot = self._make_room(self.bot, lo, -1, lab)
            Q = np.c_[lo[:, 0], np.maximum(lo[:, 1], np.interp(lo[:, 0], self.bot[:, 0], self.bot[:, 1]) + 12)]
            self.top = _splice(self.top, ea, eb, Q)
            self.roof_gaps.append((max(min(ea, ca - 0.4), self.X0), min(max(eb, cb + 0.4), self.X1)))
        elif mode == "bottom":
            self.top = self._make_room(self.top, up, 1, lab)
            Q = np.c_[up[:, 0], np.minimum(up[:, 1], np.interp(up[:, 0], self.top[:, 0], self.top[:, 1]) - 12)]
            self.bot = _splice(self.bot, ea, eb, Q)
            self.floor_gaps.append((max(min(ea, ca - 0.4), self.X0), min(max(eb, cb + 0.4), self.X1)))
        else:
            c = 0.4
            U, D_ = _thin(up, 0.08), _thin(lo, 0.08)
            pa, pb = xa - c + min(self.slip(max(xa, self.X0)), 0.0), xb + c + max(self.slip(min(xb, self.X1)), 0.0)
            poly = np.vstack([[pa, lo[0, 1] - c], np.c_[D_[:, 0], D_[:, 1] - c], [pb, lo[-1, 1] - c], [pb, up[-1, 1] + c], np.c_[U[:, 0], U[:, 1] + c][::-1],
                              [pa, up[0, 1] + c]])
            self.side_slots.append((poly, f"ranura: {wc.label.lower()}" if wc.many else "ranura del ala"))
            self.keel_top.append(lambda x, lo=lo, ca=ca, cb=cb: float(np.interp(x, lo[:, 0], lo[:, 1])) - 0.5 if ca - 2 < x < cb + 2 else 1e9)
        self.cross.append({"wc": wc, "mode": mode, "xa": xa, "xb": xb, "y": y, "ca": ca, "cb": cb})
        return mode

    # --- piezas
    def _iv(self, a, b, gaps, splits):
        iv = [(a, b)]
        for g0, g1 in gaps:
            iv = [q for p, r in iv for q in ([(p, r)] if g1 <= p or g0 >= r else [(p, g0), (g1, r)]) if q[1] - q[0] > 8]
        res = []
        for p, r in iv:
            c = [p] + [s for s in sorted(set(splits)) if p + 6 < s < r - 6] + [r]
            res += list(zip(c[:-1], c[1:]))
        return res

    def _strip(self, pid, name, a, b, which, where, how):
        """Piso o techo entre los laterales, desarrollado a lo largo de su curva."""
        t, P = self.t, self.top if which == "top" else self.bot
        x = np.array(sorted({a, b} | {float(v) for v in np.r_[P[:, 0], self.X] if a < v < b}))
        x = x[np.r_[True, np.diff(x) > 0.05]]
        m = Bent(x, np.interp(np.clip(x, a + 0.02, b - 0.02), P[:, 0], P[:, 1]), "floor")
        hw = np.maximum(np.interp(x, self.X, self.a) - t - 0.15, 2.5)
        p = Part(pid, name, "fuselage", where=where, how=how)
        O = np.r_[np.c_[m.s, -hw], np.c_[m.s, hw][::-1]]
        p.add("cut", O, closed=True)
        ang = np.degrees(np.arctan2(np.diff(m.q), np.diff(m.X)))
        acc, last = 0.0, m.s[0]
        for i in range(1, len(ang)):
            acc += ang[i] - ang[i - 1]
            if abs(acc) > 9 and m.s[i] - last > 6 and m.s[-1] - m.s[i] > 6:
                p.add("score", [[m.s[i], -hw[i]], [m.s[i], hw[i]]])
                acc, last = 0.0, m.s[i]
        p.glue_mm = 2 * m.s[-1]
        p.span = (a, b)
        return p, m, O

    def _cuts(self, room, avoid, inslot):
        """Dónde se unen los laterales: el menor número de tramos que caben en la plancha, parecidos de largo y sin caer en una ranura ni en una cuaderna."""
        S = self.side
        n = max(1, int(math.ceil(S.s[-1] / room)))
        if n == 1:
            return []
        X = np.arange(self.X0 + 40, self.X1 - 40, 5.0)
        bad = self.roof_gaps + self.floor_gaps
        ok = np.array([x for x in X if all(abs(x - q) > 18 for q in avoid) and not inslot(x) and not any(p - 12 < x < r + 12 for p, r in bad)])
        for lst, extra in ((ok, 3), (X, 1)):                 # si no hay sitio libre (una ranura más larga que la plancha), donde caiga
            for m in range(n, n + extra):
                pts = [(0.0, self.X0)] + [(float(S.u(x)), float(x)) for x in lst] + [(float(S.s[-1]), self.X1)]
                goal = S.s[-1] / m
                cost = {0: (0.0, [])}                        # candidato → (coste, cortes) con los tramos hechos hasta ahora
                for _ in range(m):
                    nxt = {}
                    for i, (c, L) in cost.items():
                        for j in range(i + 1, len(pts)):
                            q = pts[j][0] - pts[i][0]
                            if q > room:
                                break
                            v = c + (q - goal) ** 2
                            if j not in nxt or v < nxt[j][0]:
                                nxt[j] = (v, L + [pts[j][1]])
                    cost = nxt
                if len(pts) - 1 in cost:
                    return cost[len(pts) - 1][1][:-1]
        return []

    def _free_tab(self, x, zb, zt, th):
        """Altura (centro) de la lengüeta de una cuaderna donde su ranura no toca otra ranura, hueco ni agujero del costado; None si no hay."""
        t, h = self.t, zt - zb - 2 * self.t
        P = [s for s, _ in self.side_slots + self.side_holes]
        for f in (0.5, 0.35, 0.65, 0.22, 0.78):
            zc = zb + t + f * h
            if zc - th / 2 < zb + t + 2 or zc + th / 2 > zt - t - 2:
                continue
            gx, gz = np.meshgrid(np.linspace(x - 3.5, x + t + 3.5, 7), np.linspace(zc - th / 2 - 3.5, zc + th / 2 + 3.5, 9))
            Q = np.c_[gx.ravel(), gz.ravel()]
            if any(fb._pip_many(Q, s).any() for s in P) or any(k == "hole" and x - 12 < c[0] < x + t + 12 and abs(c[1] - zc) < th / 2 + 8 for k, c, _ in self.marks):
                continue
            return zc
        return None

    def parts(self):
        t, ctx, d, out = self.t, self.ctx, self.d, []
        self.top, self.bot = _no_slivers(self.top, ends=True), _no_slivers(self.bot, ends=True)
        f = d["fuselage"]
        usable = max(self.foam["sheet"]) - 2 * fb.MARGIN
        X0, X1 = self.X0, self.X1
        zmin = float(self.bot[:, 1].min())
        ztmax = float(self.top[:, 1].max())
        can, ht = f.get("canopy") or {}, f["hatch"]
        # --- tapa de batería (la cabina quitable va encima de ella)
        hatch = None
        if can.get("on") and can.get("hatch"):
            hatch = ["top", can["x0"], can["x0"] + can["len"], "Tapa de batería bajo la cabina"]
        elif ht["on"]:
            hatch = [ht.get("side", "top"), ht["x0"], ht["x0"] + ht["len"], "Tapa de batería (quitable)"]
        if hatch:
            gaps = self.roof_gaps if hatch[0] == "top" else self.floor_gaps
            lim = [X0 + 2 * t + 2] + [v for g in gaps for v in g] + [min(self.Xq, X1 - 2 * t) - 6]
            free = [(max(p, hatch[1]), min(r, hatch[2])) for p, r in self._iv(X0 + 2 * t + 2, min(self.Xq, X1 - 2 * t) - 6, gaps, [])]
            free = [q for q in free if q[1] - q[0] > 40]
            if free:
                hatch[1], hatch[2] = max(free, key=lambda q: q[1] - q[0])
            else:
                ctx["warn"]("warn", "La tapa de batería cae donde está el ala: muévela hacia el morro (en foam se accede quitando el ala).")
                hatch = None
        # --- cuadernas
        fm = []
        nd = _need(self.d.get("engines", {}).get("pattern", f["firewall"]["pattern"]))
        if self.mouth:
            fm.append({"name": "Marco de la boca", "x": X0, "must": True, "mouth": self.mouth["rim"]})
        elif not self.closed:
            fm.append({"name": "Cortafuegos", "x": X0, "fire": True})
        else:
            fm.append({"name": "Tapa del morro", "x": X0, "nose": True})
        for c in self.cross:
            for nm, x in ((f"Cuaderna delante del {'ala' if c['wc'].kind == 'wing' else c['wc'].label.lower()}", c["ca"] - t - 8),
                          (f"Cuaderna detrás del {'ala' if c['wc'].kind == 'wing' else c['wc'].label.lower()}", c["cb"] + 8)):
                fm.append({"name": nm, "x": x})
        fm += self.former_req
        if self.step:
            sl = (self.z("bot", self.step + 10) - self.z("bot", self.step + 1)) / 9      # el piso de detrás sube: su canto asoma hacia delante por dentro
            fm.append({"name": "Cuaderna del rediente", "x": self.step - t - t * max(math.sin(math.atan(sl)), 0.0), "must": True, "solid": True, "step": True})
        if self.edf:
            g = self.edf
            for nm, x in (("Cuaderna delantera de la turbina", g["x"] + 2), ("Cuaderna trasera de la turbina", g["x"] + g["len"] - t - 2)):
                fm.append({"name": nm, "x": x, "ring": (g["D"] + 1.0, g["z"]), "must": True})
        if self.pusher:
            fm.append({"name": "Cortafuegos trasero", "x": X1 - 2 * t, "fire": True, "rear": True})
        elif self.Xq >= X1 - 1 and not self.edf and not self.boom:
            fm.append({"name": "Cuaderna trasera", "x": X1 - t, "must": True, "rear_end": True})
        keep = []
        slots_x = [(P[:, 0].min(), P[:, 0].max()) for P, _ in self.side_slots]
        inner_x = [(c["ca"], c["cb"]) for c in self.cross]   # por dentro del fuselaje, el centro del ala ocupa esto
        for q in fm:
            x = q["x"]
            if not q.get("must") and not q.get("fire") and not q.get("nose"):
                if x < X0 + 2 * t + 14 or x > min(self.Xq, X1 - 2 * t) - t - 8 or any(p - t - 2 < x < r + 2 for p, r in slots_x + inner_x):
                    continue
                if any(p < x + t and x < r for p, r in self.roof_gaps + self.floor_gaps):
                    continue
                if any(abs(x - k["x"]) < 28 for k in fm if k is not q and (k.get("must") or k.get("fire"))) or any(abs(x - k["x"]) < 28 for k in keep):
                    continue
            hh = min(self.z("top", x + 0.05), self.z("top", x + t - 0.05)) - max(self.z("bot", x + 0.05), self.z("bot", x + t - 0.05)) - 2 * t
            if hh < 12:
                continue
            keep.append(q)
        fm = sorted(keep, key=lambda q: q["x"])
        avoid = [q["x"] + t / 2 for q in fm] + [v for c in self.cross for v in (c["xa"], c["xb"])] + [v for p, r in slots_x for v in (p, r)] + \
                ([self.step] if self.step else [])
        inslot = lambda x: any(p - 12 < x < r + 12 for p, r in slots_x)
        cuts = self._cuts(usable - 10, avoid, inslot)
        # --- piso y techo
        tail = self.Xq < X1 - 1
        end = self.Xq if tail else X1
        off = [min(max(x + 60, X0 + 40), X1 - 40) for x in cuts]
        if self.edf:                                         # la tapa de la turbina va entera
            g0, g1 = self.edf["x"] - 12, self.edf["x"] + self.edf["len"] + 12
            off = [x if not g0 - 25 < x < g1 + 25 else (g1 + 40 if g1 + 80 < end else g0 - 40) for x in off]
        # ni parte por la mitad la ranura de una lengüeta (en los aviones de antes, con planchas pequeñas, sí puede pasar: allí no se toca para no cambiar sus planos)
        for xa, xb, _, _ in self.roof_slots if self.mouth or getattr(self, "ty", 0) or self.kind in ("observer", "whale", "barrel", "duster", "old_glider") else ():
            off = [x if not xa - 6 < x < xb + 6 else (xb + 12 if xb - x < x - xa else xa - 12) for x in off]
        if hatch:                                            # la tapa va entera: la unión se aparta de ella
            off = [x if not hatch[1] - 25 < x < hatch[2] + 25 else (hatch[2] + 40 if hatch[2] + 80 < end else hatch[1] - 40) for x in off]
        fl = self._iv(X0, end, self.floor_gaps + ([(self.step - 0.03, self.step + 0.62)] if self.step else []), off + (hatch[1:3] if hatch and hatch[0] == "bottom" else [])
                      + ([self.edf["x"] - 12, self.edf["x"] + self.edf["len"] + 12] if self.edf else []))
        rf = self._iv(X0, end, self.roof_gaps, off + (hatch[1:3] if hatch and hatch[0] == "top" else []))
        # apartar las uniones de la tapa puede dejar un tramo más largo que la plancha: se parte otra vez, lejos de las otras uniones y de los huecos
        pit = body.cockpit(d, self.F) if getattr(self.F, "v3", False) else None
        no = [(x - 25, x + 25) for x in cuts] + [(xa - 8, xb + 8) for xa, xb, _, _ in self.roof_slots] + ([(pit["x0"] - 8, pit["x0"] + pit["len"] + 8)] if pit else [])

        def fits(iv):
            out = []
            for a, b in iv:
                n = int(math.ceil((b - a) * 1.01 / (usable - 10)))
                c = [a]
                for i in range(1, n):
                    m = a + (b - a) * i / n
                    ok = [x for x in np.arange(a + 40, b - 40, 3.0) if not any(p < x < r for p, r in no) and x - c[-1] < usable - 12]
                    c.append(float(min(ok, key=lambda x: abs(x - m))) if ok else m)
                out += list(zip(c, c[1:] + [b]))
            return out
        fl, rf = fits(fl), fits(rf)
        self.floors, self.roofs = [], []
        for which, iv, lst in (("bot", fl, self.floors), ("top", rf, self.roofs)):
            k = ndoor = 0
            for a, b in iv:
                x = 0.5 * (a + b)
                lid = bool(hatch) and hatch[0] == ("top" if which == "top" else "bottom") and hatch[1] - 1 < x < hatch[2] + 1
                door = which == "bot" and self.edf and self.edf["x"] - 13 < x < self.edf["x"] + self.edf["len"] + 13
                base = "Techo" if which == "top" else "Piso"
                if lid:
                    nm = hatch[3]
                elif door:
                    ndoor += 1
                    nm = "Tapa de la turbina (quitable)" + (f" {ndoor}" if ndoor > 1 else "")
                else:
                    k += 1
                    nm = f"{base} {k}"
                p, m, O = self._strip(f"{'top' if which == 'top' else 'floor'}_{len(lst) + 1}", nm, a, b, which,
                                      f"{'Techo' if which == 'top' else 'Fondo'} del fuselaje, de X = {a:.0f} a {b:.0f} mm.",
                                      "Tapa quitable: sujétala con imanes o cinta (no la pegues)." if lid or door else "Pégalo entre los dos laterales, sobre las líneas grises.")
                if lid or door:
                    p.glue_mm = 0
                    p.group = "hatch"
                lst.append((p, m, O, a, b, lid))
            if k == 1:
                for q in lst:
                    if q[0].name.endswith(" 1"):
                        q[0].name = q[0].name[:-2]
        self.hatch = hatch
        # agujeros del techo (deriva, pilón, cabina abierta)
        ck = body.cockpit(d, self.F) if getattr(self.F, "v3", False) else None
        for k, (p, m, O, a, b, lid) in enumerate(self.roofs):
            holes = []
            for xa, xb, wd, lab in self.roof_slots:
                if a + 3 < xa and xb < b - 3:
                    holes.append(fb._rect(float(m.u(xa)) - SLOT, -wd / 2, float(m.u(xb)) + SLOT, wd / 2))
            if ck and not lid and ck["x0"] > a + 6 and ck["x0"] + ck["len"] < b - 6:
                w = min(ck["w"] / 2, self.half(ck["cx"]) - t - 5)
                u0, u1 = float(m.u(ck["x0"])), float(m.u(ck["x0"] + ck["len"]))
                if w > 8:
                    holes.append(_round(fb._rect(u0, -w, u1, w), 0.45 * min(2 * w, u1 - u0)))
                    p.name += " (con la cabina abierta)"
                    self.pit = (ck, p)
            for h in holes:
                p.add("cut", h, closed=True, hole=True)
            _put(p, Sol([O] + holes, m, -t, 0.0, both=False))
        for p, m, O, a, b, lid in self.floors:
            _put(p, Sol([O], m, 0.0, t, both=False))
        # --- laterales
        U = self.side.u
        lim = [X0] + cuts + [X1]
        for k, (a, b) in enumerate(zip(lim[:-1], lim[1:])):
            nm = "Lateral del fuselaje" + (f" {k + 1}" if len(lim) > 2 else "")
            p = Part(f"side_{k + 1}", nm + " (derecho)", "fuselage", qty=2, mirror=True, name_mirror=nm + " (izquierdo)",
                     where=f"Costados del fuselaje, de X = {a:.0f} a {b:.0f} mm desde el morro (vista por dentro, ya desarrollado).",
                     how="Las líneas grises marcan dónde van el piso, el techo y las cuadernas; las ranuras son para sus lengüetas.")
            seg = lambda P: np.vstack([[a, np.interp(a, P[:, 0], P[:, 1])], P[(P[:, 0] > a + 1e-6) & (P[:, 0] < b - 1e-6)], [b, np.interp(b, P[:, 0], P[:, 1])]])
            loc = lambda Q: np.c_[U(_arr(Q)[:, 0]), _arr(Q)[:, 1] - zmin]
            O = np.vstack([loc(seg(self.bot)), loc(seg(self.top))[::-1]])
            p.add("cut", O, closed=True)
            H = []
            for q in fm:
                x = q["x"]
                if x < X0 + 0.5 or not a + 2 < x < b - t - 2 or q.get("fire") or q.get("rear_end"):
                    if not (q.get("fire") or q.get("rear_end")) or not a - 1 < x < b + 1:
                        continue
                zt, zb = min(self.z("top", x), self.z("top", x + t)), max(self.z("bot", x), self.z("bot", x + t))
                p.add("ref", loc([[x, zb + t], [x, zt - t]]), name=q["name"])
                if not (q.get("fire") or q.get("rear_end")):
                    th = min(12.0, 0.3 * (zt - zb - 2 * t))
                    zc = self._free_tab(x, zb, zt, th)
                    q["tab"] = (zc - th / 2, zc + th / 2) if zc is not None else None
                    if zc is not None:
                        k0, k1 = min(self.slip(x), 0.0), max(self.slip(x + t), 0.0)        # (en un costado inclinado, la ranura es algo más larga)
                        H.append(loc(fb._rect(x - 0.2 + k0, zc - th / 2 - 0.2, x + t + 0.2 + k1, zc + th / 2 + 0.2)))
            for S, lab in self.side_slots:
                if S[:, 0].min() > a + 1 and S[:, 0].max() < b - 1:
                    H.append(loc(S))
                    c = S.mean(0)
                    p.text(*loc([c])[0], lab, 3)
                elif S[:, 0].min() < b and S[:, 0].max() > a:      # la ranura es más larga que la plancha: cruza la unión
                    Q = S[(S[:, 0] > a + 1) & (S[:, 0] < b - 1)]
                    if len(Q) > 1:
                        p.add("ref", loc(Q), name=lab + ": corta con los tramos ya unidos")
            for S, lab in self.side_holes:
                if S[:, 0].min() > a + 1 and S[:, 0].max() < b - 1:
                    H.append(loc(S))
                    p.text(*(loc([S.mean(0)])[0]), lab, 2.6)
            for k_, c, lab in self.marks:
                if k_ == "hole" and a + 6 < c[0] < b - 6:
                    H.append(fb._circle(*loc([c[:2]])[0], c[2], 14))
                elif k_ == "ref":
                    Q = np.array([[x, min(z, self.z("top", min(max(x, X0), X1)))] for x, z in c])
                    if a < Q[:, 0].min() and Q[:, 0].max() < b:
                        p.add("ref", loc(Q), name=lab)
                        p.text(*loc([[Q[:, 0].mean(), Q[:, 1].min() + 5]])[0], lab, 2.8)
            for h in H:
                p.add("cut", h, closed=True, hole=True)
            for P, sg, iv in ((self.bot, 1, fl), (self.top, -1, rf)):
                for u, v in iv:
                    xs = [max(u, a)] + [x for x in P[:, 0] if max(u, a) < x < min(v, b)] + [min(v, b)]
                    if xs[-1] - xs[0] > 4:
                        p.add("ref", loc([[x, np.interp(min(max(x, u + 0.02), v - 0.02), P[:, 0], P[:, 1]) + sg * t] for x in xs]), name="piso" if sg > 0 else "techo")
            wins, _ = body.window_polys(d, self.F) if getattr(self.F, "v3", False) else ([], None)
            nw = 0
            for w in wins:
                if self.kind == "observer":                  # la cabina de cristal: sus ventanas se recortan a lo que mide el costado de caja
                    x_ = np.clip(w[:, 0], a + 5, b - 5)
                    w = np.c_[x_, np.clip(w[:, 1], [self.z("bot", v) + 4 for v in x_], [self.z("top", v) - 4 for v in x_])]
                    if np.ptp(w[:, 0]) < 12:
                        continue
                if w[:, 0].min() > a + 2 and w[:, 0].max() < b - 2 and all(self.z("bot", x) + 2 < z < self.z("top", x) - 2 for x, z in w):
                    p.add("ref", loc(np.vstack([w, w[:1]])), name="ventana")
                    nw += 1
            if nw:
                p.how += " Las ventanas dibujadas son para pintarlas o taparlas con cinta oscura." + (" Si la quieres de cristal, pega por fuera lámina de acetato." if self.kind == "observer" else "")
            ang = np.degrees(np.arctan2(np.diff(self.a), np.diff(self.X)))      # dónde se dobla al cerrarse en planta
            acc, last = 0.0, -99.0
            for i in range(1, len(ang)):
                acc += ang[i] - ang[i - 1]
                x = self.X[i]
                if abs(acc) > 8 and x - last > 10:
                    if a + 6 < x < b - 6 and not any(P_[:, 0].min() < x < P_[:, 0].max() for P_, _ in self.side_slots + self.side_holes) \
                            and not any(k_ == "hole" and abs(c[0] - x) < 9 for k_, c, _ in self.marks):
                        p.add("score", loc([[x, self.z("bot", x)], [x, self.z("top", x)]]))
                    acc, last = 0.0, x
            if k > 0:
                p.text(*loc([[a + 6, 0.5 * (self.z("top", a) + self.z("bot", a))]])[0], "unión", 3, 90)
            p.glue_mm = 2 * (b - a)
            p.label()
            _put(p, Sol([O] + H, Bent(self.side.X, self.side.q, "side", v0=zmin), -t, 0.0))
            p.box = (a, b)
            out.append(p)
        for p, *_ in self.floors + self.roofs:
            p.label()
            out.append(p)
        out += self._formers(fm, nd, f)
        # --- quilla de cola: placa entre los laterales donde ya no cabe piso (salvo donde baja la propia deriva)
        if tail:
            a, b = self.Xq + 0.5, X1
            if self.fin_keel:
                b = self.fin_keel - 0.5
            if b - a > 18:
                x = np.array(sorted({a, b} | {float(v) for P in (self.top, self.bot) for v in P[:, 0] if a < v < b}))
                zt = np.array([min([self.z("top", min(max(v, a + 0.02), b - 0.02))] + [f_(v) for f_ in self.keel_top]) for v in x])
                zb = np.array([self.z("bot", v) for v in x])
                O = np.vstack([np.c_[x, zb], np.c_[x, zt][::-1]])
                p = Part("tail_keel", "Quilla de cola", "former", where=f"Entre los dos laterales, de pie, de X = {a:.0f} a {b:.0f} mm: ahí el fuselaje ya es tan estrecho que no lleva piso.",
                         how="Pégala a un lateral y pinza el otro contra ella: así la cola queda recta y muy rígida.")
                p.add("cut", O - O.min(0), closed=True)
                p.glue_mm = 4 * (b - a)
                p.label()
                _plate_xz(p, [O], 0.0, both=False, w0=-t / 2, w1=t / 2)
                out.append(p)
        for k, x in enumerate(cuts):
            hh = self.z("top", x) - self.z("bot", x) - 2 * t - 1
            if self.half(x) - t < 12:
                continue
            q = Part(f"side_key_{k + 1}", f"Llave del lateral {k + 1}", "key", qty=2, where=f"Por dentro de cada lateral, centrada en la unión de X = {x:.0f} mm.",
                     how="Pégala mitad a cada lado de la unión.")
            xa, xb = x - 30, x + 30
            for r in fm:                                     # que no choque con una cuaderna
                if x < r["x"] < xb + 1:
                    xb = r["x"] - 1
                if xa - 1 < r["x"] + t < x:
                    xa = r["x"] + t + 1
            for c in self.cross:                             # ni con un ala que pasa por dentro
                if c["mode"] == "slot":
                    y_ = max(self.half(x) - 2 * t - 1, 1.0)
                    a_, b_ = c["wc"].world(y_, [0.0, c["wc"].chord(y_)], 0.0)[:, 0]
                    if x < a_ < xb + 1.5:
                        xb = max(a_ - 1.5, x + 12)
                    if xa - 1.5 < b_ < x:
                        xa = min(b_ + 1.5, x - 12)
            hh = min(self.z("top", v) for v in (xa, x, xb)) - max(self.z("bot", v) for v in (xa, x, xb)) - 2 * t - 1
            self.__dict__.setdefault("side_keys", []).append((xa, xb))
            q.add("cut", fb._rect(0, 0, xb - xa, max(hh, 8)), closed=True)
            q.add("ref", [[x - xa, 0], [x - xa, max(hh, 8)]], name="unión")
            q.glue_mm = 120
            q.label()
            zb = max(self.z("bot", v) for v in (xa, x, xb)) + t + 0.5
            m = self.side
            _put(q, Sol([fb._rect(float(m.u(xa)), 0, float(m.u(xb)), max(hh, 8))], Bent(m.X, m.q, "side", v0=zb), -2 * t, -t))
            out.append(q)
        self.info = {"mode": self.cross[0]["mode"] if self.cross else None, "length": X1 - X0, "tail_w": 2 * self.half(X1), "zmin": zmin, "kind": self.kind,
                     "height": round(ztmax - zmin, 1)}
        self.zmin, self.formers = zmin, fm
        return out

    def _formers(self, fm, nd, f):
        t, out = self.t, []
        for j, q in enumerate(fm, start=1):
            x = q["x"]
            fire = q.get("fire")
            T = 2 * t if fire else t
            x2 = x + T
            hw = max(min(self.half(x), self.half(x2)) - t - 0.15, 4.0)
            if q.get("nose"):                                # morro muy inclinado: a la medida del centro de la placa (los cantos se lijan)
                hw += min(max(0.5 * (self.half(x2) - self.half(x)), 0.0), 1.2)
            zt = min(self.z("top", min(max(v, self.X0 + 0.02), self.X1 - 0.02)) for v in (x + 0.02, x2 - 0.02)) - t - 0.15
            zb = max(self.z("bot", min(max(v, self.X0 + 0.02), self.X1 - 0.02)) for v in (x + 0.02, x2 - 0.02)) + t + 0.15
            if q.get("nose"):
                k = [min(max(0.5 * s_ * (self.z(w_, x2) - self.z(w_, x + 0.02)), 0.0), 1.2) for w_, s_ in (("top", 1), ("bot", -1))]
                zt, zb = zt + k[0], zb - k[1]
            if q.get("step"):
                zt, zb = min(self.z("top", x), self.z("top", x2)) - t - 0.15, max(self.z("bot", x), self.z("bot", self.step - 0.06)) + t + 0.25
            for w_, s_ in (("top", 1), ("bot", -1)):         # en una cuesta fuerte el techo (o el piso) baja más de un grosor
                k = abs(self.z(w_, min(x2 + 2, self.X1)) - self.z(w_, max(x - 2, self.X0))) / (min(x2 + 2, self.X1) - max(x - 2, self.X0))
                if k > 0.55 and not q.get("nose") and not q.get("step") and not (self.step and abs(self.step - x) < 40):
                    zt, zb = (zt - t * (math.hypot(1, k) - 1) - 0.2, zb) if s_ > 0 else (zt, zb + t * (math.hypot(1, k) - 1) + 0.2)
            hh = zt - zb
            nm = q["name"]
            p = Part(f"former_{j}", nm + (" (2 capas)" if fire else ""), "former", qty=2 if fire else 1,
                     where=(f"{'Detrás' if q.get('rear') else 'Delante'} del todo, entre los laterales, el piso y el techo." if fire else
                            "Delante del todo, entre los laterales, el piso y el techo: por su hueco entra el aire de la turbina." if q.get("mouth") else
                            "Cierra el morro por delante." if q.get("nose") else f"De pie a X = {x:.0f} mm, entre el piso y el techo."),
                     how=("Pega las dos capas juntas (o usa contrachapado de 3 mm); los 4 agujeros pequeños son para los tornillos del motor." if fire else
                          "Pégalo a ras y redondea con lija el canto de toda la boca. Pega por detrás una malla de unos 8 mm para que no entren piedras ni césped, y no dejes nada suelto entre la boca y la turbina." if q.get("mouth") else
                          "Pégala y lija las aristas del morro redondeadas." if q.get("nose") else
                          "La turbina entra justa en el agujero: atorníllala a esta cuaderna con 4 tornillos y arandelas de contrachapado." if q.get("ring") else
                          "Mete sus lengüetas en las ranuras de los laterales."))
            tab = q.get("tab")
            if tab:
                c0, c1 = tab[0] - zb, tab[1] - zb
                P = [[-hw, 0], [hw, 0], [hw, c0], [hw + t, c0], [hw + t, c1], [hw, c1], [hw, hh], [-hw, hh], [-hw, c1], [-hw - t, c1], [-hw - t, c0], [-hw, c0]]
            else:
                P = fb._rect(-hw, 0, hw, hh)
            p.add("cut", P, closed=True)
            holes = []
            if fire:
                A_, B_ = (float(v) for v in str((self.d.get("engines") or {}).get("pattern", f["firewall"]["pattern"])).split("x"))
                cy = hh / 2
                holes += [fb._circle(hx, cy + hy, 1.6, 14) for hx, hy in ((A_ / 2, 0), (-A_ / 2, 0), (0, B_ / 2), (0, -B_ / 2)) if abs(hx) + 2 < hw and 2 < cy + hy < hh - 2]
                sh = f["firewall"]["shaft"]
                if sh > 0 and sh / 2 + 2 < min(hw, hh / 2):
                    holes.append(fb._circle(0, cy, sh / 2 + 0.5, 20))
                self.motor = {"x": x, "z": zb + cy, "rear": bool(q.get("rear"))}
            elif q.get("mouth"):
                r_ = q["mouth"]
                holes.append(_round(fb._rect(-hw + r_, r_, hw - r_, hh - r_), 6))
            elif q.get("ring"):
                D_, z = q["ring"]
                if D_ / 2 + 1.5 < hw + 0.5 and zb < z - D_ / 2 and z + D_ / 2 < zt:
                    holes.append(fb._circle(0, z - zb, D_ / 2, 40))
                else:
                    self.ctx["warn"]("bad", f"La turbina de Ø{D_:g} mm no cabe en la caja (hueco de {2 * hw:.0f} × {hh:.0f} mm): ensancha el fuselaje o usa góndolas («edf_pods»).")

            elif q.get("boom"):                              # salida de la viga de cola: hueco justo a su medida
                b_, z, round_ = q["boom"]
                r_ = b_ / 2
                if r_ + 1.5 < hw and zb + 1.5 < z - r_ and z + r_ < zt - 1.5:
                    holes.append(fb._circle(0, z - zb, r_, 32) if round_ else fb._rect(-r_, z - zb - r_, r_, z - zb + r_))
                else:                                        # la viga roza el piso o el techo: hueco abierto por ese lado
                    a_, b2 = max(z - zb - r_, 0), min(z - zb + r_, hh)
                    if a_ <= 1.5:
                        P = [[-hw, 0], [-r_, 0], [-r_, b2], [r_, b2], [r_, 0], [hw, 0], [hw, hh], [-hw, hh]]
                    else:
                        P = [[-hw, 0], [hw, 0], [hw, hh], [r_, hh], [r_, a_], [-r_, a_], [-r_, hh], [-hw, hh]]
                    if r_ > hw - 1.0:                        # la viga ocupa casi todo el ancho y a los lados no queda ni 1 mm: sólo la tira de debajo (o de encima)
                        P = fb._rect(-hw, 0, hw, a_) if a_ >= hh - b2 else fb._rect(-hw, b2, hw, hh)
                    p.paths[0]["pts"] = fb._clean(P)
                p.how = "Pégala al final, entre los laterales; la viga de cola pasa justa por su hueco."
            elif hw > 20 and hh > 30 and not q.get("solid") and not q.get("nose"):
                alto = self.d["fuselage"].get("kind") == "tube_jet" and "delante del ala" in nm      # (reactor de tubo: por aquí pasa la batería, pegada al techo)
                holes.append(fb._rect(-hw + 9, 9, hw - 9, hh - (2.5 if alto else 9)))
            elif self.d["fuselage"].get("kind") == "old_glider" and hw > 13 and hh > 30 and not q.get("solid") and not q.get("nose"):      # cuerpo muy estrecho: sin ventana, la batería no pasaría
                holes.append(fb._rect(-hw + 5, 5, hw - 5, hh - 5))
            for h in holes:
                p.add("cut", h, closed=True, hole=True)
            p.glue_mm = 2 * (2 * hw + hh)
            p.label(at=(0, hh * 0.22) if fire else (0, 4.5) if holes else None)
            _put(p, Sol([P] + holes, Flat((x, 0, zb), (0, 1, 0), (0, 0, 1), (1, 0, 0)), 0.0, T, both=False))
            q["part"] = p
            out.append(p)
        return out


def profile_parts(d, F, foam, W, tail_cb, ctx):
    """Fuselaje de perfil plano (tabla): capas iguales con el contorno lateral, ranura del ala y muescas de la cola."""
    t = foam["thickness"]
    n = min(max(2, int(round(d["fuselage"]["width"] / t))), 4)
    box = Box(d, F, foam, ctx)
    box.a = np.full_like(box.a, n * t / 2)
    box.side, box.Xq, box.flat = Bent(box.X, box.a, "side"), box.X1, n
    return box, n


def profile_layers(d, foam, box, n, ctx):
    t, f = foam["thickness"], d["fuselage"]
    usable = max(foam["sheet"]) - 2 * fb.MARGIN
    a, b = box.X0, box.X1
    k = max(1, int(math.ceil((b - a) / (usable - 10))))
    out = []
    for j in range(1 if k == 1 else 2):                     # con dos tramos, las capas van a tope en sitios distintos (contrapeadas)
        cuts = [a] + [a + (b - a) * (q + (0.0 if j == 0 else 0.22)) / k for q in range(1, k)] + [b]
        slots = [(P[:, 0].min(), P[:, 0].max()) for P, _ in box.side_slots]
        for i in range(1, len(cuts) - 1):
            for dv in [v * s for v in range(0, 200, 5) for s in (1, -1)]:
                if not any(p - 14 < cuts[i] + dv < r + 14 for p, r in slots + box.roof_gaps + box.floor_gaps):
                    cuts[i] += dv
                    break
        q = n if k == 1 else (n - n // 2 if j == 0 else n // 2)
        for i, (u, v) in enumerate(zip(cuts[:-1], cuts[1:])):
            seg = lambda P: np.vstack([[u, np.interp(u, P[:, 0], P[:, 1])], P[(P[:, 0] > u + 1e-6) & (P[:, 0] < v - 1e-6)], [v, np.interp(v, P[:, 0], P[:, 1])]])
            O = np.vstack([seg(box.bot), seg(box.top)[::-1]])
            lo = O.min(0)
            nm = f"Tabla del fuselaje{'' if k == 1 else f' (capa {chr(65 + j)}, tramo {i + 1})'}"
            p = Part(f"profile_{'' if k == 1 else 'ab'[j]}{i + 1}", nm, "fuselage", qty=q, where=f"De X = {u:.0f} a {v:.0f} mm; {n} capas iguales pegadas forman la tabla de {n * t:g} mm.",
                     how="Pega las capas con cola en zigzag, sobre una mesa plana" + (" y con las uniones contrapeadas." if k > 1 else ".") + " La cola encaja en sus muescas.")
            p.add("cut", O - lo, closed=True)
            H = [S for S, _ in box.side_slots if S[:, 0].min() > u and S[:, 0].max() < v]
            H += [S for S, _ in box.side_holes if S[:, 0].min() > u and S[:, 0].max() < v]
            for h in H:
                p.add("cut", h - lo, closed=True, hole=True)
            p.glue_mm = 3 * (v - u)
            p.label()
            for m in range(q):
                w0 = -n * t / 2 + t * (m if k == 1 else 2 * m + j)
                _plate_xz(p, [O] + H, 0.0, both=False, w0=w0, w1=w0 + t)
            out.append(p)
    e = d.get("engines") or {}
    if e.get("layout") in ("nose", "pusher") and f["firewall"]["on"]:       # bancada: placa cuadrada y dos escuadras a los lados de la tabla
        nd = _need(e["pattern"])
        s = max(nd, n * t + 24)
        rear = e["layout"] == "pusher"
        x = box.X1 if rear else box.X0
        zc = 0.5 * (box.z("top", x) + box.z("bot", x))
        A_, B_ = (float(v) for v in e["pattern"].split("x"))
        p = Part("motor_mount", "Bancada del motor (2 capas)", "former", qty=2, where=f"{'Detrás' if rear else 'Delante'} de la tabla: el motor se atornilla aquí.",
                 how="Mejor en contrachapado de 3 mm; en foam, dos capas y arandelas grandes.")
        P = fb._rect(-s / 2, -s / 2, s / 2, s / 2)
        H = [fb._circle(x_, y_, 1.6, 14) for x_, y_ in ((A_ / 2, 0), (-A_ / 2, 0), (0, B_ / 2), (0, -B_ / 2))]
        p.add("cut", P, closed=True)
        for h in H:
            p.add("cut", h, closed=True, hole=True)
        p.label(at=(0, -0.36 * s))
        p.glue_mm = 4 * s
        sg = 1 if rear else -1
        _put(p, Sol([P] + H, Flat((x, 0, zc), (0, 1, 0), (0, 0, 1), (sg, 0, 0)), 0.0, 2 * t, both=False))
        w = (s - n * t) / 2
        g = Part("mount_gusset", "Escuadra de la bancada", "former", qty=2, where="A cada lado de la tabla, detrás de la bancada, tumbada.", how="Pega un canto a la bancada y el otro a la tabla.")
        T = np.array([[0, 0], [2.2 * w, 0], [0, w]])
        g.add("cut", T, closed=True)
        g.label()
        g.glue_mm = 100
        _put(g, Sol([T], Flat((x, n * t / 2, zc - t / 2), (-sg, 0, 0), (0, 1, 0), (0, 0, 1)), 0.0, t))
        out += [p, g]
        box.motor = {"x": x + sg * 2 * t, "z": zc, "rear": rear}
    box.info = {"mode": box.cross[0]["mode"] if box.cross else None, "length": b - a, "tail_w": n * t, "zmin": float(box.bot[:, 1].min()), "kind": "profile", "layers": n}
    box.zmin = box.info["zmin"]
    return out


# ------------------------------------------------------------------------------------------------------------ vigas de cola
def boom_plan(d, F, foam, W, surfs, pod_end):
    """Viga(s) de cola: datos de colocación, o None. Una (góndola + tubo, «power pod») o dos (doble larguero)."""
    f = d["fuselage"]
    carbon = foam["spar"] == "carbon"
    tw = (f.get("booms") or {}).get("on")
    ends = [d[k]["x"] + d[k]["root_chord"] for k in ("htail", "vtail") if d[k]["on"]]
    if tw:
        b = f["booms"]
        s = W["wing"]
        y = min(b["y"], s.L - 20)
        dd = b["d"]
        side = 0.0 if carbon else min(max(dd + 6.0, 18.0), 26.0)
        h = dd if carbon else side
        lo = s.face(y, -1)
        xa = max(b["x0"], lo[0, 0] + 4)
        ztop = min(float(v) for x, v in lo if x >= xa)
        return {"y": y, "b": h, "carbon": carbon, "x0": xa, "x1": max([b["x1"]] + ends), "zc": ztop - h / 2, "sides": 2, "wing_te": lo[-1, 0]}
    if pod_end is None:
        return None
    if f.get("boom"):
        dd, x1 = f["boom"]["d"], max([f["boom"]["x1"]] + ends)
        z = F.zc(F.Ln)
    else:
        dd, x1 = (10.0 if d["wing"]["span"] >= 1000 else 8.0), max(ends + [F.Ln])
        z = 0.5 * (body_top(F, pod_end) + body_bot(F, pod_end))
    side = 0.0 if carbon else min(max(0.3 * f["height"], 16.0), 26.0)
    return {"y": 0.0, "b": dd if carbon else side, "carbon": carbon, "x0": pod_end - 62, "x1": x1, "zc": z, "sides": 1}


def body_top(F, X):
    return float(F.zc(X) + F.ab(X)[1])


def body_bot(F, X):
    return float(F.zc(X) - F.ab(X)[1])


def boom_parts(d, foam, B, ctx):
    """Viga de caja plegada (4 caras + solapa) o tubo comprado con su soporte de cola. Rellena B con el anfitrión de la cola."""
    t, out = foam["thickness"], []
    ln, two = B["x1"] - B["x0"], B["sides"] == 2
    ctx["boom"] = B
    b, y, zc = B["b"], B["y"], B["zc"]
    q2 = 2 if two else 1
    who = "Larguero de cola" if two else "Viga de cola"
    if B["carbon"]:
        ctx["buy"].append(f"Tubo de carbono Ø{b:g} mm × {ln:.0f} mm (×{q2}, {'largueros' if two else 'viga'} de cola)")
        ctx["extra3d"].append(("boom", f"{who} (tubo de carbono Ø{b:g})", "rod", [Rod([(B["x0"], y, zc), (B["x1"], y, zc)], b / 2, both=two)]))
        xe = B["x1"]
        la = min(max(90.0, (xe - B["tail_x"]) if B.get("tail_x") else 90.0), 0.45 * ln)
        P = fb._rect(xe - la, -20, xe, 20)
        p = Part("tail_mount", "Soporte de cola", "boom", qty=q2, where="Encima del final del tubo: sobre él se pega la cola.",
                 how="Pégalo encima del tubo (cola caliente + cinta); la línea gris es el eje del tubo.")
        p.add("cut", P, closed=True)
        p.add("ref", [[xe - la, 0], [xe, 0]], name="eje del tubo")
        p.glue_mm = 2 * la
        B.update(host=p, top=zc + b / 2 + t, h0=xe - la, h1=xe, P=P, uv=lambda X, yy: [X, yy - y], holes=[], wid=40.0,
                 sol=lambda H: _put(p, Sol([P] + H, Flat((0, y, zc + b / 2), (1, 0, 0), (0, 1, 0)), 0.0, t, both=two)))
        out.append(p)
        return out
    flap = 0.6 * b
    usable = max(foam["sheet"]) - 2 * fb.MARGIN
    n = max(1, int(math.ceil(ln / (usable - 5))))
    tx = B.get("tail_x")
    cuts = [B["x0"] + ln * k / n for k in range(1, n)]
    if tx:                                                   # la unión, lejos de la cola
        cuts = [min(c, tx - 60) if abs(c - tx) < 140 or c > tx else c for c in cuts]
    lim = [B["x0"]] + cuts + [B["x1"]]
    B["holes"] = []
    for k, (a, c) in enumerate(zip(lim[:-1], lim[1:])):
        q = Part(f"boom_{k + 1}", who + (" derecho" if two else "") + (f" {k + 1}" if n > 1 else ""), "boom", qty=q2, mirror=two, name_mirror=who + " izquierdo" + (f" {k + 1}" if n > 1 else ""),
                 grain=True, where=f"De X = {a:.0f} a {c:.0f} mm" + (f", a {y:.0f} mm del centro: va pegado bajo el ala y llega a la cola." if two else ": entra en el pod por la cuaderna trasera y llega a la cola."),
                 how="Marca las 4 líneas azules, dobla 90° cada una formando una caja cuadrada y pega la solapa." + (" Por delante, tápalo con un cuadrado de resto." if two else ""))
        P = fb._rect(0, 0, c - a, 4 * b + flap)              # caras: abajo, lado de fuera, arriba, lado de dentro, solapa
        q.add("cut", P, closed=True)
        for v in (b, 2 * b, 3 * b, 4 * b):
            q.add("score", [[0, v], [c - a, v]])
        q.text((c - a) / 2, 4 * b + flap / 2, "solapa (va pegada)", min(3, 0.4 * flap))
        q.text((c - a) * 0.3, 2.5 * b, "cara de arriba", min(3, 0.3 * b))
        q.glue_mm = c - a
        q.label(at=((c - a) / 2, 1.5 * b))
        q.seg = (a, c)
        out.append(q)
    for k, x in enumerate(cuts):
        s = b - 2 * t - 0.6
        q = Part(f"boom_key_{k + 1}", f"Tapón de unión {'de los largueros' if two else 'de la viga'} {k + 1}".rstrip(" 1") if n == 2 else f"Tapón de unión {k + 1}", "key", qty=2 * q2,
                 where=f"Dentro de la viga, centrado en la unión de X = {x:.0f} mm (dos capas).", how="Pega las dos capas y mételas mitad en cada tramo.")
        q.add("cut", fb._rect(0, 0, 80, max(s, 5)), closed=True)
        q.label()
        q.glue_mm = 160
        h = min(2 * t, s)
        _put(q, Sol([fb._rect(x - 40, -s / 2, x + 40, s / 2)], Flat((0, y, zc), (1, 0, 0), (0, 1, 0)), -h / 2, h / 2, both=two))
        out.append(q)
    seg = [q for q in out if q.id.startswith("boom_") and hasattr(q, "seg")]
    last = seg[-1]
    B.update(host=last, top=zc + b / 2, h0=last.seg[0], h1=B["x1"], uv=lambda X, yy: [X - last.seg[0], 2.5 * b + (y - yy)], wid=b)

    def solids(H):
        for q in seg:
            a, c = q.seg
            top = [fb._rect(a, -b / 2 + t, c, b / 2 - t)] + ([_arr(h) for h in H] if q is last else [])
            _put(q, Sol([fb._rect(a, -b / 2 + t, c, b / 2 - t)], Flat((0, y, zc - b / 2), (1, 0, 0), (0, 1, 0)), 0, t, both=two),
                 Sol(top, Flat((0, y, zc + b / 2 - t), (1, 0, 0), (0, 1, 0)), 0, t, both=two),
                 Sol([fb._rect(a, -b / 2, c, b / 2)], Flat((0, y + b / 2 - t, zc), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t, both=two),
                 Sol([fb._rect(a, -b / 2, c, b / 2)], Flat((0, y - b / 2, zc), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t, both=two))
    B["sol"] = solids
    return out


# ------------------------------------------------------------------------------------------------------------ cola
def _tabs(xa, xb):
    """Dónde poner las lengüetas en [xa, xb]: dos si es largo, una si es corto, ninguna si no cabe."""
    L = xb - xa
    if L < 16:
        return []
    if L < 70:
        w = min(0.6 * L, 30.0)
        return [((xa + xb - w) / 2, (xa + xb + w) / 2)]
    w = min(0.26 * L, 35.0)
    return [(xa + 0.08 * L, xa + 0.08 * L + w), (xb - 0.08 * L - w, xb - 0.08 * L)]


class Fin:
    """Deriva plana en su marco (X, z de la deriva sin inclinar): contorno entre una línea de base y una altura, con lengüetas, muescas y timón."""

    def __init__(self, S, t, base, ztop, tabs=(), dep=0.0, top_tabs=(), top_dep=0.0, rudder=None):
        self.S, self.t = S, t
        B = _arr(sorted(base))
        zb = lambda x: float(np.interp(x, B[:, 0], B[:, 1]))
        s = lambda z: min(max((z - S.z0) / S.L, 0.0), 1.0)
        xl, xr = (lambda z: S.xle(s(z))), (lambda z: S.xle(s(z)) + S.chord(s(z)))
        ends, near = [], 1.0                                 # near: con menos espuma que esto entre el borde y un escalón de la base, no hay quien lo corte
        wall = [max(p, q, key=lambda w: w[1]) for p, q in zip(B[:-1], B[1:]) if q[0] - p[0] < 1 and abs(q[1] - p[1]) > 2]
        for fn, sg in ((xl, 1), (xr, -1)):
            top_ = lambda x: max([zb(x)] + [p[1] for p in wall if 0 < sg * (p[0] - x) < near])
            z = zb(fn(S.z0))
            for _ in range(30):
                z = 0.5 * z + 0.5 * zb(fn(z))
            g = np.arange(ztop, z + 0.05, -0.2)              # con un escalón en la base (el lomo y el estabilizador) la puede cortar varias veces: vale la de más arriba
            k = next((i for i, w in enumerate(g) if w < top_(fn(w))), None)
            if k:
                lo, hi = g[k], g[k - 1]
                for _ in range(30):
                    m = 0.5 * (lo + hi)
                    lo, hi = (m, hi) if m < top_(fn(m)) else (lo, m)
                z = hi if hi > z + 0.05 else z
            ends.append(z)
        zl, zr = ends
        self.ok = ztop - max(zl, zr) > 12
        self.xl, self.xr, self.zl, self.zr, self.ztop = xl, xr, zl, zr, ztop
        x0, x1 = xl(zl), xr(zr)
        mid_ = [tuple(p) for p in B if x0 + 0.05 < p[0] < x1 - 0.05]
        a_ = max([i for i, p in enumerate(mid_) if p[0] < x0 + near and p[1] > zl - 0.01], default=0)
        b_ = min([i for i, p in enumerate(mid_) if p[0] > x1 - near and p[1] > zr - 0.01], default=len(mid_))
        line = [(x0, zl)] + mid_[a_:b_ + 1] + [(x1, zr)]
        self.bottom = tabbed(line, tabs, dep) if tabs else line
        topl = [(xl(ztop), ztop), (xr(ztop), ztop)]
        self.top = tabbed(topl, top_tabs, -top_dep) if top_tabs else topl
        mid = [S.z0] if zl + 0.5 < S.z0 < ztop - 0.5 else []
        left = [(xl(z), z) for z in reversed(mid)]
        midr = [S.z0] if zr + 0.5 < S.z0 < ztop - 0.5 else []
        right = [(xr(z), z) for z in midr]
        self.O = np.array(self.bottom + right + self.top[::-1] + left)
        self.M, self.R, self.hinge = self.O, None, None
        if rudder:
            sa, sb, h = rudder
            sa, sb = max(sa, zr + 0.5 if sa < zr + 4 else sa), min(sb, ztop)
            hx = lambda z: xl(z) + h * (xr(z) - xl(z))
            if sb - sa > 25:
                sa_ = zr if sa <= zr + 1 else sa
                sb_ = ztop if sb >= ztop - 1 else sb
                zz = [sa_] + [z for z in midr if sa_ < z < sb_] + [sb_]
                self.hinge = [(hx(z), z) for z in zz]
                R = [(hx(z), z) for z in zz] + [(xr(z), z) for z in reversed(zz)]
                self.R = np.array(R)
                rr = [(xr(z), z) for z in midr if z <= sa_] + ([(xr(sa_), sa_)] if sa_ > zr else []) + self.hinge + ([(xr(sb_), sb_)] if sb_ < ztop else []) + \
                     [(xr(z), z) for z in midr if z >= sb_]
                bot = self.bottom if sa_ > zr else [p for p in self.bottom if p[0] < hx(zr) - 0.05]
                top = self.top[::-1] if sb_ < ztop else [p for p in self.top[::-1] if p[0] < hx(ztop) - 0.05]
                self.M = np.array(bot + rr + top + left)
                self.cut = [z for z in (sa_, sb_) if zr + 0.5 < z < ztop - 0.5]

    def part(self, pid, name, where, how, name_m=None, qty=1, group="vtail"):
        p = Part(pid, name, group, qty=qty, mirror=qty > 1, name_mirror=name_m, where=where, how=how)
        lo = self.O.min(0)
        self.lo = lo
        p.add("cut", self.O - lo, closed=True)
        if self.hinge:
            hl = [np.array(q) - lo for q in self.hinge]
            p.add("bevel", hl)
            fb._bevel_arrow(p, hl[0], hl[-1], -1, "bisagra: bisel 45°", 2.6)
            for z in self.cut:
                x = float(np.interp(z, [q[1] for q in self.hinge], [q[0] for q in self.hinge]))
                p.add("cut", [np.array([x, z]) - lo, np.array([self.xr(z), z]) - lo])
            z0_, z1_ = self.hinge[0][1], self.hinge[-1][1]
            zm = 0.5 * (z0_ + z1_)
            if self.xr(zm) - self.R[0, 0] > 30 or z1_ - z0_ > 80:        # (en un timón estrecho, apartado del letrero de la bisagra)
                z = zm if self.xr(zm) - float(np.interp(zm, [q[1] for q in self.hinge], [q[0] for q in self.hinge])) > 34 else z0_ + 0.8 * (z1_ - z0_)
                xh = float(np.interp(z, [q[1] for q in self.hinge], [q[0] for q in self.hinge]))
                p.text(0.5 * (xh + self.xr(z)) - lo[0], z - lo[1], "timón de dirección", 2.8, 90)
        p.glue_mm = 2 * (self.O[:, 0].max() - self.O[:, 0].min())
        z = self.zl + 0.45 * (self.ztop - self.zl)
        p.label(at=(self.xl(z) + 0.36 * (self.xr(z) - self.xl(z)) - lo[0], z - lo[1]))
        return p

    def sols(self, p, both, dy=0.0, holes=()):
        m = Flat((0, dy, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)).moved(self.S.M)
        h = self.t / 2
        _put(p, Sol([self.M] + list(holes), m, -h, h, both))
        if self.R is not None:
            R = self.R.copy()
            R[:len(R) // 2, 0] += 0.8
            _put(p, Sol([R], m, -h, h, both, group="ctrl"))
        self.map = m
        return p


def _runs(lo, hi, block):
    iv = [(lo, hi)]
    for a, b in block:
        iv = [q for p, r in iv for q in ([(p, r)] if b <= p or a >= r else [(p, a), (b, r)]) if q[1] - q[0] > 1]
    return max(iv, key=lambda q: q[1] - q[0], default=(0, 0))


def hplate(d, S, t, pid, names, where, how, ctl, zc, half=None, slots=(), tips=None, group="htail", ctx=None, cname="elevador", miter=0.0, foam=None, refs=(), skew=(0.0, 0.0), tipx=None):
    """Estabilizador (o media cola) de placa. zc = altura del centro de la placa en la raíz (marco de la superficie); half = función X → y de la raíz
    (media cola) o None = entero; slots = huecos (xa, xb, y, ancho); tips = lengüetas de la punta [(xa, xb)]; ctl = (sa, sb, bisagra).
    tipx = X donde acaba la punta (derivas en las puntas: el mando acaba antes y detrás no queda placa que frene el timón de dirección).
    skew = cuánto se corta en diagonal cada extremo del mando en su borde de atrás (junto a una deriva: por ahí pasa el timón de dirección)."""
    S = _smooth(S)
    L = S.L
    nd = S.nodes
    c, xl = (lambda y: S.chord(y / L)), (lambda y: S.xle(y / L))
    X0 = min(xl(n[0]) for n in nd)
    dih = S.nodes[0][3] if S.multi else math.degrees(S.dih)
    ys = [n[0] for n in nd]
    sa, sb, hg = ctl if ctl else (0, 0, 0)
    hx = None
    if ctl:
        xha, xhb = xl(sa) + hg * c(sa), xl(sb) + hg * c(sb)
        hx = lambda y: xha + (xhb - xha) * (y - sa) / (sb - sa)
    ys = sorted(set(ys) | ({sa, sb} if ctl else set()))
    v = lambda X: X0 - X
    te = lambda y: xl(y) + c(y)
    y0 = (lambda X: 0.0) if half is None else half
    LE = [(y, v(xl(y))) for y in ys if y > 1e-6]
    r0, r1 = xl(0), te(0)
    out_ = (lambda q: abs(q[0] - y0(X0 - q[1])) > 0.06) if half else lambda q: True          # (un punto pegado a la raíz ya es la raíz: _root_tabs se confundiría)
    if half:                                                 # la raíz empieza donde el borde de ataque sale del fuselaje…
        a_ = next((y for y in ys if min(y0(r0), y0(r1)) + 0.5 < y < y0(xl(y)) - 0.01), None)       # …si no, un punto suyo cae dentro (el fuselaje es ahí más ancho)…
        b_ = next((y for y in ys if y > max(y0(xl(y)), min(y0(r0), y0(r1)) + 0.5)), L)
        if a_ is None and xl(b_) - r0 > max(3.0, 4 * (b_ - y0(r0))):
            a_ = 0.0                                         # …o la espuma acaba en una punta finísima pegada al costado
        elif a_ is not None:
            b_ = L
    if half and a_ is not None:
        for _ in range(50):
            m_ = 0.5 * (a_ + b_)
            a_, b_ = (m_, b_) if m_ < y0(xl(m_)) else (a_, m_)
        r0 = xl(b_)
        out_ = lambda q: q[0] > y0(X0 - q[1]) + 0.06
    root = [(y0(X), v(X)) for X in np.linspace(r1, r0, 12)] if half else []
    xt = te(L) if not (tipx and ctl) else min(tipx, te(L))
    tip = [(L, v(xt))]
    if tips:
        tl = tabbed([(xl(L), 0.0), (xt, 0.0)], tips, -t)
        tip = [(L + q[1], v(q[0])) for q in tl[1:]]
        LE = LE[:-1] + [(L, v(xl(L)))]
    TEf = [(y, v(te(y))) for y in reversed(ys) if 1e-6 < y < L - 1e-6]
    if tipx and ctl:
        TEf = [(sb, v(hx(sb))), (sb - skew[1], v(te(sb - skew[1])))] + [q for q in TEf if q[0] < sb - skew[1] - 1e-6]
    right = LE + tip + TEf
    TEm = []
    for y in reversed(ys):                                   # borde de fuga de la parte fija: por la bisagra donde hay mando
        if ctl and sa < y < sb:
            TEm.append((y, v(hx(y))))
        elif ctl and y == sb:
            TEm += ([(y - skew[1], v(te(y - skew[1])))] if sb < L - 0.5 and not tipx else []) + [(y, v(hx(y)))]
        elif ctl and y == sa:
            TEm += [(y, v(hx(y)))] + ([(y + skew[0], v(te(y + skew[0])))] if sa > 0.5 else [])
        elif 1e-6 < y < L - 1e-6 and not (tipx and ctl and y > sb):
            TEm.append((y, v(te(y))))
    tipm = [q for q in tip if not (ctl and sb >= L - 0.5 and q[1] < v(hx(L)) + 0.01)]
    main = LE + tipm + TEm
    clean = lambda P: [q for i, q in enumerate(P) if i == 0 or np.hypot(q[0] - P[i - 1][0], q[1] - P[i - 1][1]) > 1e-4]
    if half:
        yr = root[0][0], root[-1][0]
        O = clean([q for q in right if q[0] > min(yr) + 0.5 and out_(q)] + root)
        M = clean([q for q in main if q[0] > min(yr) + 0.5 and out_(q)] + root)
    else:
        mir = lambda P: [(-a, b) for a, b in reversed(P)]
        ctr = lambda x: [(0.0, v(x))]
        O = clean(ctr(xl(0)) + right + ctr(te(0)) + mir(right))
        cm = hx(0) if ctl and sa <= 0.5 else te(0)
        M = clean(ctr(xl(0)) + main + ctr(cm) + mir(main))
    two = half is not None
    p = Part(pid, names[0], group, qty=2 if two else 1, mirror=two, name_mirror=names[1], where=where, how=how)
    p.add("cut", O, closed=True)
    H = []
    for xa, xb, y, w in slots:
        for sg in ((1,) if two or abs(y) < 1e-6 else (1, -1)):
            H.append(np.array(fb._rect(sg * y - w / 2, v(xb) - SLOT, sg * y + w / 2, v(xa) + SLOT)))
    for h in H:
        p.add("cut", h, closed=True, hole=True)
    F_ = []
    if ctl:
        for sg in ((1,) if two else (1, -1)):
            hl = [[sg * y, v(hx(y))] for y in (sa, sb)]
            if sa <= 0.5 and not two:
                hl = [[-sb, v(hx(sb))], [0, v(hx(0))], [sb, v(hx(sb))]] if sg == 1 else None
            if hl:
                p.add("bevel", hl)
                fb._bevel_arrow(p, hl[0], hl[1], 1 if hl[1][0] > hl[0][0] else -1, "bisagra: bisel 45° por arriba", 2.6)
            for y in (sa, sb):
                if (0.5 < y or two and y > 0.5) and y < L - 0.5 and not (tipx and y == sb):
                    ye = y + skew[0] if y == sa else y - skew[1]
                    p.add("cut", [[sg * y, v(hx(y))], [sg * ye, v(te(ye))]])
            ym = 0.5 * (sa + sb)
            wd = te(ym) - hx(ym)
            if wd > 24 or sb - sa > 80:                      # (en un timón estrecho, apartado del letrero de la bisagra)
                yt = ym if wd > 34 else sa + 0.8 * (sb - sa)
                p.text(sg * yt, 0.5 * (v(hx(yt)) + v(te(yt))), cname, 2.8)
            yy = [q for q in ys if sa <= q <= sb]
            yb = [min(max(q, sa + (skew[0] if sa > 0.5 else 0.0)), sb - (skew[1] if sb < L - 0.5 else 0.0)) for q in yy]
            F_.append(np.array([(sg * q, v(hx(q) + 0.8)) for q in yy] + [(sg * q, v(te(q))) for q in reversed(yb)]))
        if not two and sa <= 0.5:
            F_ = [np.vstack([[(-q[0], q[1]) for q in F_[0][:len(F_[0]) // 2][::-1]], F_[0][:len(F_[0]) // 2], F_[0][len(F_[0]) // 2:], [(-q[0], q[1]) for q in F_[0][len(F_[0]) // 2:][::-1]]])]
    if miter:
        q = [r for r in root]
        off = t * math.tan(math.radians(abs(miter)))
        p.add("bevel", [[a + off, b] for a, b in root], label=f"{abs(miter):.0f}°")
        p.text(root[0][0] + off + 4, 0.5 * (root[0][1] + root[-1][1]), f"canto a inglete: bisel {abs(miter):.0f}° por la cara de {'arriba' if miter > 0 else 'abajo'}", 2.6, 90)
    if abs(dih) >= 1 and not two:
        p.add("score", [[0, v(xl(0))], [0, v(te(0) if not (ctl and sa <= 0.5) else hx(0))]])
        p.how += f" Dóblala por el centro {2 * abs(dih):.0f}° (la línea azul)."
    for xa, xb, y, lab in refs:
        for sg in ((1,) if two or y == 0 else (1, -1)):
            p.add("ref", [[sg * y, v(xa)], [sg * y, v(xb)]], name=lab)
    p.glue_mm = 2 * c(0)
    p.label(at=((0.5 * L if two else 0.45 * L), v(xl(0.45 * L) + 0.33 * c(0.45 * L))))
    a = math.radians(dih)
    base = S.z0
    vee = abs(dih) >= 1 and not two                          # entero y con diedro: dos mitades dobladas por el centro
    m = Flat((X0, 0, base + zc), (0, math.cos(a), math.sin(a)), (-1, 0, 0), (0, -math.sin(a), math.cos(a))).moved(S.M)
    cl = (lambda P: clip_half(P, (0, 1), (0, 0))) if vee else (lambda P: P)
    _put(p, Sol([cl(M)] + [cl(h) for h in H if not vee or h[:, 0].max() > 0.1], m, -t / 2, t / 2, both=two or vee))
    for q in F_:
        if not vee or q[:, 0].max() > 1:
            _put(p, Sol([cl(q)], m, -t / 2, t / 2, both=two or vee, group="ctrl"))
    p.info = {"X0": X0, "zc": base + zc, "O": np.array(O), "slots": H, "r0": r0}
    if ctl and any(skew):                                    # entre qué estaciones cabe el cuerno (14 mm detrás de la bisagra) sin salirse por el corte en diagonal
        q = min(14.0 / max(te(sa) - hx(sa), 14.0), 1.0)
        p.info["horn"] = (sa + skew[0] * q + 4.0, sb - skew[1] * q - 4.0)
    return p


def _skew(h, t, fins, a, b, hinge, seat):
    """(La bisagra del timón va por el papel de una cara: la otra cara barre algo más.) Corte en diagonal de los extremos del elevador [a, b] junto a cada deriva, para que los dos timones giren 30° a la vez."""
    out, tn = [0.0, 0.0], math.tan(math.radians(30))
    for p in fins:
        f = getattr(p, "fin", None)
        if f is None or not f.hinge or not hasattr(f, "map"):
            continue
        g = np.linspace(0, 1, 60)                             # el punto de su bisagra más cercano al estabilizador
        Hx, Hz = (np.interp(g, np.linspace(0, 1, len(f.hinge)), [w[i] for w in f.hinge]) for i in (0, 1))
        W = f.map.pos(Hx, Hz, 0.0)
        k = int(np.argmin(np.abs(W[:, 2] - seat)))
        xr, y, zf = float(W[k, 0]), abs(float(W[k, 1])), float(Hz[k])
        for i, e in enumerate((a, b)):
            gap = (e - y) if i == 0 else (y - e)
            xh, te = h.xle(e / h.L) + hinge * h.chord(e / h.L), h.xle(e / h.L) + h.chord(e / h.L)
            xm = min(te, float(f.map.pos(f.xr(zf), zf, 0.0)[0]))
            if not -1 < gap < 60 or xm < xh + 2 or abs(W[k, 2] - seat) > 0.55 * (te - xh) + t or (e < 0.5 if i == 0 else e > h.L - 0.5):
                continue
            need = t * (1 / math.cos(math.radians(30)) - 0.5) + 1.5 + max(0.0, xm - xr) * tn - gap
            out[i] = max(out[i], need * (te - xh) / (xm - xh))
    return tuple(round(min(q, 0.4 * (b - a)), 2) for q in out)


def _v_gauge(v, what, t):
    """Cuna para pegar una cola en V con su ángulo: las dos mitades se apoyan en los lados."""
    a = math.radians(v)
    w, base = 60.0, 14.0
    h = w * math.tan(a)
    p = Part("vtail_jig", "Plantilla de la cola en V", "template", qty=2, where="Sólo para pegar la cola: una cerca de la raíz del borde de ataque y otra junto a la bisagra. No va en el avión.",
             how=f"Apoya las dos mitades en los lados inclinados ({v:.0f}° cada uno sobre la horizontal, {180 - 2 * v:.0f}° entre ellas) y pega el centro a inglete.")
    p.add("cut", [[-w, 0], [w, 0], [w, base + h], [0, base], [-w, base + h]], closed=True)
    p.text(0, base * 0.42, f"{v:.0f}° · {180 - 2 * v:.0f}° entre las dos", 3)
    p.label(at=(0.6 * w, 0.5 * base + 0.2 * h), size=3)
    p.angle = v
    return p


def tail_parts(d, foam, box, B, W, surfs, ctx):
    """Cola completa: estabilizador, derivas, lengüetas, ranuras, plantillas. Modifica la caja (asiento, ranuras, quilla) o la viga."""
    t, out = foam["thickness"], []
    T = d["tail"]
    typ = T["type"]
    h, v = surfs.get("htail"), surfs.get("vtail")
    two_fin = v is not None and v.twin
    vee = h is not None and typ in ("v", "inv_v")
    flat = getattr(box, "flat", 0) if box else 0              # fuselaje de tabla
    roof = box.deck if box and not B else None
    G = {}                                                   # datos para las pruebas y los pasos
    ctx["tail"] = G
    e_on = h is not None and d["htail"]["elevator"]["on"]
    hinge = d["htail"]["elevator"]["hinge"] if h is not None else 0.7
    Xh = lambda y=0.0: h.xle(y / h.L) + hinge * h.chord(y / h.L)
    gus = 0
    ty = getattr(box, "ty", 0.0) if box else 0.0             # dos cuerpos: `box` es uno de ellos, en su marco; el otro es igual, al otro lado
    around = lambda k: (ty - k, ty + k) if ty else (-1, k)   # lo que tapa el cuerpo (o la deriva) de la envergadura del estabilizador

    # ---- 1) altura y apoyo del estabilizador
    seat = None                                              # cara de arriba del estabilizador en el mundo (z)
    zc = 0.0                                                 # cuánto se mueve su centro respecto de la z del diseño
    block, slots, mode = [], [], None
    if h is not None and not vee:
        X0, X1 = h.xle(0), h.xle(0) + h.chord(0)
        zn = float(h.wpoint(0.0, 0.5)[2])
        if typ == "t" and v is not None:
            mode = "t"
        elif typ == "cruciform" and v is not None:
            mode = "cross"
        elif B:
            mode = "boom"
            g = zn - t / 2 - B["top"]
            n = max(0, int(round(g / t)))
            if n > 12:
                n = 12
                ctx["warn"]("warn", "La cola queda muy por encima de los largueros: en foam va más baja (sobre una pila de 12 capas). Baja la cola en el paso 2.")
            B["tail_x"] = X0 - 4
            zc = B["top"] + n * t + t / 2 - zn
            if abs(zc) > 8:
                ctx["warn"]("info", f"El estabilizador se apoya en {'los largueros' if B['sides'] == 2 else 'la viga'}: queda {abs(zc):.0f} mm más {'alto' if zc > 0 else 'bajo'} que en el diseño.")
            if n:
                w = B["b"] if not B["carbon"] else 40.0
                xa, xb = max(X0, B["x0"] + 10) + 2, min(X1, B["x1"])
                p = Part("tail_riser", "Suplemento de la cola", "boom", qty=n * B["sides"], where=f"Entre {'cada larguero' if B['sides'] == 2 else 'la viga'} y el estabilizador: {n} capa{'s' if n > 1 else ''}.",
                         how="Pega las capas una sobre otra y encima el estabilizador.")
                p.add("cut", fb._rect(0, 0, xb - xa, w), closed=True)
                p.label()
                p.glue_mm = 2 * (xb - xa)
                for k in range(n):
                    _put(p, Sol([fb._rect(xa, -w / 2, xb, w / 2)], Flat((0, B["y"], B["top"] + k * t), (1, 0, 0), (0, 1, 0)), 0, t, both=B["sides"] == 2))
                out.append(p)
            if B["x1"] > Xh():
                hb = B["b"] / 2 if not B["carbon"] else 20.0
                block.append((B["y"] - hb - 4, B["y"] + hb + 4) if B["sides"] == 2 else (-1, hb + 4))
        elif flat and X1 < box.X1 - 8:
            mode = "slot"
            block.append((-1, flat * t / 2 + 4))
        elif box:
            Xe = min(X1, box.X1)
            if Xe - X0 < 0.3 * (X1 - X0):
                ctx["warn"]("warn", "El estabilizador queda casi entero detrás del fuselaje: alarga el fuselaje o adelanta la cola para poder pegarlo.")
            g = np.linspace(max(X0, box.X0), max(Xe, X0 + 5), 8)
            depth = min(roof(x) for x in g) - (zn - t / 2)
            wide = min(box.half(x) for x in g) - t > 9
            if (box.edf and depth > 6 or wide and depth > 14) and not ty:      # (dos cuerpos: una sola placa, de uno al otro)
                mode = "halves"
            else:
                mode = "seat"
                zs = max(zn - t / 2, max(box.z("bot", x) for x in g) + 12)
                zc = zs + t / 2 - zn
                up = zs - min(roof(x) for x in g)
                if up > 28:
                    ctx["warn"]("warn", f"El estabilizador queda {up:.0f} mm por encima del lomo: en foam los laterales suben hasta él. Si no es lo que quieres, baja la cola o usa cola en T.")
                box.top = _splice(box.top, X0 - 0.4, box.X1, [[X0 - 0.4, zs], [box.X1, zs]])
                box.roof_gaps.append((X0 - 0.4, box.X1 + 1))
                if Xh() < box.X1:
                    block.append(around(box.half(max(Xh(), X0)) + 4))
        seat = zn + zc + t / 2
        G.update(mode=mode, seat=seat, zn=zn, zc=zc)

    # ---- 2) derivas
    zf = None
    rud = d["vtail"]["rudder"] if v is not None else None
    fins = []
    e_chord = (1 - hinge) * h.chord(0) if h is not None else 0
    if v is not None and not two_fin:
        z0, zt = v.z0, v.z0 + v.L
        x_in = lambda xa, xb: (xa, xb)
        cx0, cx1 = v.xle(0), v.xle(0) + v.chord(0)
        if h is not None and mode in ("seat", "boom", "halves", "slot"):
            on_plate = mode != "halves" and mode != "slot" and cx1 > X0 + 20
            tabs, req = [], []
            if on_plate:
                pre = roof(X0 - 1.0) if roof else (B["top"] if B else seat)
                base = [(-999, roof(cx0) if roof else pre)] + ([(x, roof(x)) for x in np.linspace(min(cx0 - 20, X0 - 2), X0 - 1.0, 12)] if roof else [(X0 - 1.0, pre)]) + [(X0 - 0.6, seat), (9999, seat)]
                xa, xb = max(cx0, X0) + 6, min(cx1, (Xh() if e_on else X1)) - 5
                tabs = _tabs(xa, xb)
                slots += [(p, q, 0.0, t + SLOT) for p, q in tabs]
                dep = t
                if flat and X0 - cx0 > 30:
                    box.fin_notch = _tabs(cx0 + 6, X0 - 6)[:1]
                    tabs += box.fin_notch
                elif roof and X0 - cx0 > 45 and box.Xq > X0 - 10:                 # la parte de delante, en el techo
                    q = _tabs(cx0 + 10, min(X0, box.Xq) - 8)[:1]
                    tabs += q
                    box.roof_slots += [(a, b, t + SLOT, "deriva") for a, b in q]
                rb = seat + max(4.0, 0.25 * e_chord if e_on else 4.0)
            else:
                base = [(x, roof(x)) for x in sorted({*np.linspace(box.X0, box.X1, 80), *(box.X if box.mouth else ())})] + [(9999, roof(box.X1))]
                lim = box.X1 - 6
                q = _tabs(max(cx0, box.X0) + 6, min(cx1, lim) - 4)
                if flat:
                    tabs, dep = q, 2.0 * t
                    box.fin_notch = q
                else:
                    tabs, dep = [w for w in q if w[1] < box.Xq], t
                    tabs = [w for w in tabs if box.on_roof(*w)]
                    box.roof_slots += [(a, b, t + SLOT, "deriva") for a, b in tabs]
                rb = roof(min(cx1, box.X1)) + 5
                if box.mouth and rud["on"]:                  # (el lomo baja hacia la tobera: el timón, por encima de su punto más alto)
                    rb = max(rb, roof(v.xle(0) + rud["hinge"] * v.chord(0) - 4) + 4)
            f = Fin(v, t, base, zt, tabs, dep, rudder=(rb, zt, rud["hinge"]) if rud["on"] else None)
            fins.append(("vtail", "Deriva (timón de dirección)", f, "De pie sobre el centro del estabilizador, con sus lengüetas en las ranuras." if on_plate else
                         "De pie en el centro del lomo, con sus lengüetas en las ranuras.", "Pégala a 90° (usa una escuadra); bisel de la bisagra."))
            if e_on and cx1 > Xh():
                block.append(around(t / 2 + 4))
        else:                                                # la deriva se apoya en el lomo, en la viga o en la quilla
            keel = None
            if B and B["sides"] == 2:                        # una deriva en el centro, entre dos largueros: se apoya en un travesaño
                dep, w_ = t, B["b"] if not B["carbon"] else 20.0
                xa, xb = max(cx0 - 10, B["x0"] + 20), min(cx1 + 4, B["x1"])
                base, tabs = [(-999, B["top"] + t), (9999, B["top"] + t)], _tabs(max(cx0, xa) + 8, min(cx1, xb) - 8)
                q = Part("tail_bridge", "Travesaño de la cola", "boom", where="De un larguero al otro, por encima, al final: en su centro va la deriva.",
                         how="Pégalo a escuadra sobre los dos largueros y mete la deriva en sus ranuras. Pega por debajo una varilla Ø3 de lado a lado para que no se doble.")
                P, H = fb._rect(xa, -B["y"] - w_ / 2, xb, B["y"] + w_ / 2), [fb._rect(a - SLOT, -t / 2 - SLOT / 2, b + SLOT, t / 2 + SLOT / 2) for a, b in tabs]
                q.add("cut", P, closed=True)
                for h_ in H:
                    q.add("cut", h_, closed=True, hole=True)
                for sg in (1, -1):
                    q.add("ref", [[xa, sg * (B["y"] - w_ / 2)], [xb, sg * (B["y"] - w_ / 2)]], name="larguero")
                q.glue_mm = 4 * (xb - xa)
                q.label(at=(0.5 * (xa + xb), 0.5 * B["y"]))
                _put(q, Sol([P] + H, Flat((0, 0, B["top"]), (1, 0, 0), (0, 1, 0)), 0, t, both=False))
                ctx.setdefault("rods", []).append((ROD, 2 * B["y"] + w_, 1, "travesaño de la cola"))
                G["bridge"] = q
                out.append(q)
            elif B:
                base, dep = [(-999, B["top"]), (9999, B["top"])], t
                tabs = _tabs(max(cx0, B["h0"] if "h0" in B else -1e9) + 6, min(cx1, B["x1"]) - 5)
                B["fin_tabs"] = tabs
            elif box is None:
                base, tabs, dep = [(-999, z0), (9999, z0)], [], 0
            else:
                xk = max([cx0 + 4, box.Xq + 1] + [c["cb"] + 2 for c in box.cross if c["mode"] != "bottom" and c["cb"] > box.Xq])
                base = [(x, roof(x)) for x in np.linspace(box.X0, min(xk, box.X1) - 0.6, 90)]
                free = _runs(max(cx0, box.X0) + 6, min(cx1, box.Xq, box.X1 - (2 * t if box.pusher else 0) - 6) - 4, [(p - 4, r + 4) for p, r in box.roof_gaps])
                q = _tabs(*free)
                tabs, dep = q[:1] if box.Xq < min(cx1, box.X1) else q, t
                if flat:
                    dep, box.fin_notch = 2.0 * t, tabs
                else:
                    box.roof_slots += [(a, b, t + SLOT, "deriva") for a, b in tabs]
                if box.Xq < box.X1 - 15 and xk < min(cx1, box.X1) - 25 and not flat:
                    base += [(xk, box.z("bot", xk))] + [(x, box.z("bot", x)) for x in np.linspace(xk, box.X1, 25)[1:]]
                    base += [(box.X1 + 0.4, box.z("bot", box.X1)), (box.X1 + 0.8, roof(box.X1)), (9999, roof(box.X1))]
                    box.fin_keel = keel = xk
                else:
                    base += [(9999, roof(box.X1))]
            rb = (max(roof(min(cx1, box.X1)), roof(min(v.xle(0) + 0.7 * v.chord(0), box.X1))) + 5) if box and not B else (B["top"] + (t if B["sides"] == 2 else 0) + 5 if B else z0 + 3)
            where = ("Baja entre los dos laterales (hace de quilla de cola) y asoma por el lomo." if keel else "De pie en el centro del travesaño, con sus lengüetas en las ranuras." if G.get("bridge") else "De pie sobre la viga de cola, con sus lengüetas en las ranuras." if B else
                     "De pie en el centro del lomo, con sus lengüetas en las ranuras del techo.")
            if mode in ("t", "cross"):
                zp = zn if mode == "t" else min(max(zn, z0 + 0.3 * v.L), z0 + 0.7 * v.L)
                zc = zp - zn
                xl, xr = v.xle((zp - z0) / v.L), v.xle((zp - z0) / v.L) + v.chord((zp - z0) / v.L)
                q = _tabs(max(xl, X0) + 5, min(xr, Xh() if e_on else X1) - 4)
                if not q:
                    ctx["warn"]("warn", "La deriva y el estabilizador casi no coinciden en planta: adelanta o atrasa la cola para que se puedan encajar.")
                slots += [(a, b, 0.0, t + SLOT) for a, b in q]
                seat = zp + t / 2
                G.update(seat=seat, zc=zc, tabs=q)
                if e_on and xr > Xh():
                    block.append((-1, t / 2 + 4))
                if mode == "t":
                    f = Fin(v, t, base, zp - t / 2, tabs, dep, q, t, rudder=(rb, zp - t / 2 - 3, rud["hinge"]) if rud["on"] else None)
                    fins.append(("vtail", "Deriva (timón de dirección)", f, where + " Arriba lleva las lengüetas del estabilizador.", "Placa plana; bisel de la bisagra. El estabilizador va encima, a 90°."))
                else:
                    up_long = z0 + v.L - zp > zp - max(rb, z0)
                    f = Fin(v, t, base, zp - t / 2, tabs, dep, q, 2 * t, rudder=None if up_long or not rud["on"] else (rb, zp - t / 2 - max(4, 0.25 * e_chord), rud["hinge"]))
                    fins.append(("vtail", "Deriva, parte de abajo", f, where + " Sus lengüetas largas cruzan el estabilizador y entran en la parte de arriba.", "Placa plana; el estabilizador se ensarta en las lengüetas."))
                    f2 = Fin(v, t, [(-999, zp + t / 2), (9999, zp + t / 2)], zt, q, -t - SLOT, rudder=(zp + t / 2 + max(4, 0.25 * e_chord), zt, rud["hinge"]) if up_long and rud["on"] else None)
                    fins.append(("vtail_top", "Deriva, parte de arriba", f2, "Encima del estabilizador, con sus muescas en las lengüetas de la de abajo.", "Pégala alineada con la parte de abajo; dos tiras de cinta por los lados."))
            else:
                f = Fin(v, t, base, zt, tabs, dep, rudder=(rb, zt, rud["hinge"]) if rud["on"] else None)
                fins.append(("vtail", "Deriva (timón de dirección)", f, where, "Placa plana; bisel de la bisagra; pégala a 90° (usa una escuadra)."))
        for pid, nm, f, wh, how in fins:
            if not f.ok:
                ctx["warn"]("warn", f"«{nm}» queda demasiado baja para hacerla de foam: sube la deriva o baja el fuselaje.")
                continue
            if ty:                                           # una en cada cuerpo
                p = f.part(pid, "Deriva derecha", "De pie sobre el centro de cada cuerpo, con sus lengüetas en las ranuras del estabilizador.", how, "Deriva izquierda", 2)
                f.sols(p, both=True, dy=ty)
                p.fin = f
                out.append(p)
                continue
            p = f.part(pid, nm, wh, how)
            f.sols(p, both=False)
            p.fin = f
            out.append(p)
        zf = fins[0][2] if fins else None
        gus = 4 if ty else 2
        if ty:
            slots = [(a, b, ty, w) for a, b, _, w in slots]
        if B and not (h is not None and mode in ("seat", "boom")):
            B["holes"] += [fb._rect(a - SLOT, -t / 2 - SLOT / 2, b + SLOT, t / 2 + SLOT / 2) for a, b in B.get("fin_tabs", [])]
    elif v is not None:
        out += _twin_fins(d, foam, box, B, W, surfs, ctx, seat, zc, slots, block, Xh, e_on, rud, G)
        gus = 4

    # ---- 3) el estabilizador
    if h is not None and not vee:
        a, b = _runs(0.0, h.L if h.ctrl_end >= h.L - 0.5 else h.ctrl_end, block)
        a = 0.0 if a < 1 else a
        ctl = (a, b, hinge) if e_on and b - a > 30 else None
        if e_on and not ctl:
            ctx["warn"]("warn", "El elevador queda demasiado corto entre las derivas y el fuselaje: no se dibuja.")
        inc = h.incidence
        kw = dict(zc=zc if not inc else zc, slots=slots, ctx=ctx, foam=foam)
        if ctl and foam.get("wing_tech"):                    # (diseños nuevos: los guardados con los métodos de antes no cambian)
            kw["skew"] = _skew(h, t, out, a, b, hinge, zn + zc)
            if box is not None and box.kind == "old_glider":     # (cola larga y fina: con el corte entero, el timón rozaba la placa al bajar)
                kw["skew"] = tuple(max(q - 2.0, 0.0) for q in kw["skew"])
            kw["tipx"] = G.get("tipx") if b < h.L - 0.5 else None
        halves = mode == "halves"
        ln = 2 * h.L + (2 * t if G.get("tips") else 0)
        if mode == "slot":                                   # tabla: el estabilizador entero entra por una ranura abierta por detrás
            box.side_slots_tail = (X0, X1, zn)
        big = ln > max(foam["sheet"]) - 2 * fb.MARGIN
        if halves:
            hb = lambda X: box.half(min(max(X, box.X0), box.X1)) + 0.2
            if e_on and Xh() < box.X1 + 1:
                a, b = _runs(0.0, h.L if h.ctrl_end >= h.L - 0.5 else h.ctrl_end, block + [(-1, hb(Xh()) + 3)])
                ctl = (a, b, hinge) if b - a > 30 else None
                if ctl and foam.get("wing_tech"):
                    kw["skew"] = _skew(h, t, out, a, b, hinge, zn + zc)
            p = hplate(d, h, t, "htail_half", ("Estabilizador derecho", "Estabilizador izquierdo"), "A cada costado del fuselaje, con sus lengüetas en las ranuras del lateral.",
                       "Placa plana; la bisagra es un bisel de 45°. Refuerza la unión con una varilla Ø3 que cruce el fuselaje por dentro.", ctl, half=hb, tips=G.get("tips"), **kw)
            q = _tabs(max(p.info["r0"], box.X0) + 5, min(Xh() if e_on else X1, box.X1) - 4)
            _root_tabs(p, h, t, q, hb, zc, box)
            for a_, b_ in q:
                box.side_holes.append((np.array(fb._rect(a_ - SLOT, zn + zc - t / 2 - 0.2, b_ + SLOT, zn + zc + t / 2 + 0.2)), "cola"))
            ctx.setdefault("rods", []).append((ROD, 2 * box.half(X0) + 120, 1, "unión del estabilizador"))
        elif big:
            ctx["warn"]("info", "El estabilizador no cabe entero en la plancha: va en dos mitades.")
            p = hplate(d, h, t, "htail_half", ("Estabilizador (mitad derecha)", "Estabilizador (mitad izquierda)"), "Cada mitad del estabilizador; únelas en el centro, rectas.",
                       "Pega las dos mitades a tope sobre una varilla Ø3 y pon cinta por arriba y por abajo.", ctl, half=lambda X: 0.0, **dict(kw, slots=[q for q in slots if q[2] > 1]), tips=G.get("tips"))
            _half_slots(p, h, t, [q for q in slots if q[2] < 1], X0, zc)
            if not ty:                                        # (con dos cuerpos ya lleva una entera de uno al otro)
                ctx.setdefault("rods", []).append((ROD, 0.5 * h.L, 1, "unión del estabilizador"))
        else:
            wh = {"t": "Encima de la deriva, centrado, con las lengüetas de la deriva en sus ranuras.", "cross": "Ensartado en la deriva, a media altura.", "boom": "Encima de " +
                  ("los dos largueros" if B and B["sides"] == 2 else "la viga de cola") + ", centrado.", "slot": "Entra por detrás en la ranura de la tabla, centrado."}.get(mode, "Sobre el asiento de los laterales, al final del fuselaje, centrado y recto (míralo desde atrás).")
            refs = [(X0, X1, B["y"], "larguero de cola")] if B and mode == "boom" else []
            if ty:
                wh = "Encima de los dos cuerpos, al final: va entero de uno al otro, centrado y a escuadra con ellos."
                refs = [(X0, X1, ty - box.half(X0), "cuerpo"), (X0, X1, ty + box.half(X0), "cuerpo")]
            p = hplate(d, h, t, "htail", ("Estabilizador horizontal",) * 2, wh, "Placa plana; la bisagra del elevador es un bisel de 45° (deja el papel de abajo)."
                       + (" Las dos mitades del elevador se unen con un alambre en U." if ctl and ctl[0] > 0.5 else ""), ctl, refs=refs, tips=G.get("tips"), **kw)
        p.host = mode
        out.append(p)
        if ty:
            from mech3d import foam_twin
            G["bar"] = foam_twin.stiffener(p, h, t, ty, slots, hinge if ctl else 1.0, ctx)
        if mode == "seat" and not two_fin:
            box.keel_top.append(lambda x: (seat - t) if x > X0 - 0.4 else 1e9)
    elif vee:
        out += _vtail(d, foam, box, B, h, ctx, G, hinge if e_on else None)
    if gus:
        s = 26.0
        p = Part("tail_gusset", "Escuadra de la cola", "former", qty=gus, where="En el ángulo entre la deriva y el estabilizador (o el lomo), por delante de la bisagra, una a cada lado.",
                 how="Pégala con un cordón de cola por los dos catetos: mantiene la deriva a escuadra.")
        p.add("cut", [[0, 0], [s, 0], [0, s]], closed=True)
        p.glue_mm = 2 * s
        p.label()
        out.append(p)
    return out


def _root_tabs(p, h, t, tabs, hb, zc, box):
    """Añade a media cola las lengüetas que entran en la ranura del costado."""
    X0 = p.info["X0"]
    o = p.outline()
    O = [list(q) for q in o]
    root = [i for i, q in enumerate(O) if abs(q[0] - hb(X0 - q[1])) < 0.05]
    i0, i1 = min(root), max(root)
    pts = [O[i] for i in range(i0, i1 + 1)]                  # del borde de fuga (v menor) al de ataque
    pts.sort(key=lambda q: q[1])
    line = [(q[1], q[0]) for q in pts]
    tl = tabbed(line, [(X0 - b, X0 - a) for a, b in tabs], t)
    new = [[q[1], q[0]] for q in tl]
    if O[i0][1] > O[i1][1]:
        new = new[::-1]
    p.paths[0]["pts"] = [[round(float(a), 3), round(float(b), 3)] for a, b in O[:i0] + new + O[i1 + 1:]]
    s = p.sols[0]
    for a, b in tabs:
        ya, yb = hb(a), hb(b)
        _put(p, Sol([[[min(ya, yb) - t, X0 - b], [yb + 0.5, X0 - b], [ya + 0.5, X0 - a], [min(ya, yb) - t, X0 - a]]], s.m, -t / 2, t / 2))


def _half_slots(p, h, t, slots, X0, zc):
    """Ranuras del centro repartidas entre las dos mitades: media ranura en cada raíz."""
    if not slots:
        return
    o = [list(q) for q in p.outline()]
    c = max(q[0] for q in o)
    line = sorted([(q[1], q[0]) for q in o if abs(q[0]) < 0.05])
    r = [i for i, q in enumerate(o) if abs(q[0]) < 0.05]
    tl = tabbed([line[0], line[-1]], [(p.info["X0"] - b - SLOT, p.info["X0"] - a + SLOT) for a, b, _, _ in slots], -(t + SLOT) / 2)
    new = [[q[1], q[0]] for q in tl]
    if o[r[0]][1] > o[r[-1]][1]:
        new = new[::-1]
    p.paths[0]["pts"] = [[round(float(a), 3), round(float(b), 3)] for a, b in o[:r[0]] + new + o[r[-1] + 1:]]
    s = p.sols[0]
    M = [list(q) for q in s.C[0]]
    r = [i for i, q in enumerate(M) if abs(q[0]) < 0.05]
    keep = [q for i, q in enumerate(M) if i not in r]
    k = r[0] if r[-1] - r[0] == len(r) - 1 else 0
    vs = sorted(M[i][1] for i in r)
    seg = [[q[1], q[0]] for q in tabbed([(vs[0], 0.0), (vs[-1], 0.0)], [(p.info["X0"] - b - SLOT, p.info["X0"] - a + SLOT) for a, b, _, _ in slots], -(t + SLOT) / 2)]
    if r[-1] - r[0] == len(r) - 1 and M[r[0]][1] > M[r[-1]][1]:
        seg = seg[::-1]
    s.C[0] = _ccw(M[:r[0]] + seg + M[r[-1] + 1:]) if r[-1] - r[0] == len(r) - 1 else s.C[0]


def _twin_fins(d, foam, box, B, W, surfs, ctx, seat, zc, slots, block, Xh, e_on, rud, G):
    """Dos derivas: sobre el estabilizador, en sus puntas (en H) o sobre el ala; con inclinación y parte de abajo."""
    t, out, v, h = foam["thickness"], [], surfs["vtail"], surfs.get("htail")
    c = math.radians(-v.roll)
    zp = v.z0 + v.drop
    fz = lambda z: zp + (z - zp) / math.cos(c)                # altura del mundo → altura en el plano de la deriva
    dy = 0.0
    if B and B["sides"] == 2 and h is not None and v.y0 >= h.L - t / 2 - 1 and abs(v.y0 - B["y"]) < B["b"] / 2 + t:
        dy = h.L - t / 2 - 8 - v.y0                          # el larguero ocupa el sitio de por fuera: la deriva va encima del estabilizador
    y_at = lambda z: v.y0 + dy + (z - zp) * math.tan(c)
    zt = v.z0 + v.L
    host = None
    if h is not None and not h.roll and v.y0 <= h.L + t + 1:
        host = "htail"
    else:
        for k, w in W.items():
            a, b = w.world(min(v.y0, w.L), [0, w.chord(min(v.y0, w.L))], 0.0)[:, 0]
            if v.y0 < w.L + t and v.xle(0) < b - 25 and v.xle(0) + v.chord(0) > a:
                host = k
                break
    names = ("Deriva derecha", "Deriva izquierda")
    if host is None:
        ctx["warn"]("warn", "Las dos derivas no tocan ni el estabilizador ni el ala: acércalas (campo «separación») para poder pegarlas.")
        f = Fin(v, t, [(-999, v.z0), (9999, v.z0)], zt, rudder=(v.z0, zt, rud["hinge"]) if rud["on"] else None)
        p = f.part("vtail", names[0], "Derivas verticales, una a cada lado.", "Placa plana; bisel de la bisagra.", names[1], 2)
        return [f.sols(p, True)]
    if host == "htail":
        dih = math.degrees(h.dih) if not h.multi else h.nodes[0][3]
        yt = min(v.y0, h.L)
        zpl = float(h.wpoint(yt / h.L, 0.5)[2]) + zc
        X0, X1 = h.xle(yt / h.L), h.xle(yt / h.L) + h.chord(yt / h.L)
        if not dy and v.y0 >= h.L - t / 2 - 1:               # en H: la deriva tapa la punta y las lengüetas del estabilizador entran en ella
            s0 = max(v.z0, -1e9)
            if v.drop < t + 4:
                s0 = min(v.z0, fz(zpl) - t - 5)
            f = Fin(v, t, [(-999, s0), (9999, s0)], zt, rudder=(s0, zt, rud["hinge"]) if rud["on"] else None)
            zl = fz(zpl)
            xa, xb = max(X0, f.xl(zl)) + 4, min(Xh(h.L) if e_on else X1, f.xl(zl) + (rud["hinge"] if rud["on"] else 1) * (f.xr(zl) - f.xl(zl))) - 4
            q = _tabs(xa, xb)
            G["tips"] = q
            p = f.part("vtail", names[0], "En la punta del estabilizador, por fuera; las lengüetas de la punta entran en sus ranuras.", "Pégala a escuadra con el estabilizador; bisel de la bisagra.", names[1], 2)
            H = [np.array(fb._rect(a - SLOT, zl - t / 2 - 0.2, b + SLOT, zl + t / 2 + 0.2)) for a, b in q]
            for k in H:
                p.add("cut", k - f.lo, closed=True, hole=True)
            f.sols(p, True, dy=h.L + t / 2 + 0.2 - v.y0, holes=H)
            if e_on:                                         # el timón acaba antes de rozar el timón de dirección
                block.append((h.L - 0.2 * (1 - rud["hinge"]) * v.chord(0) - 3, h.L + 99))
            p.fin = f
            if e_on and rud["on"] and foam.get("wing_tech") and f.hinge:
                G["tipx"] = max(min(float(np.interp(zl, [w[1] for w in f.hinge], [w[0] for w in f.hinge])) - 1.0 - 0.55 * t, X1), xb + 0.2)
            G.update(fin_host="tip", tabs=q)
            return [p]
        top = zpl + t / 2
        sl = lambda x: fz(top)
        base = [(-999, fz(top)), (9999, fz(top))]
        xa, xb = max(X0, v.xle(0)) + 6, min(v.xle(0) + v.chord(0), Xh(yt) if e_on else X1) - 5
        q = _tabs(xa, xb)
        slots += [(a, b, y_at(zpl), (t + t * abs(math.sin(c))) / math.cos(c) + SLOT) for a, b in q]
        G.update(fin_host="htail", tabs=q)
        if e_on and v.xle(0) + v.chord(0) > Xh(yt):
            block.append((y_at(top) - t / 2 - 5, y_at(top) + t / 2 + 5 + 2 * t * abs(math.tan(c))))
        rb = fz(top) + max(4, 0.25 * (1 - h.p["elevator"]["hinge"]) * h.chord(0))
        zlow, wc = zpl - t / 2, None
    else:
        wc = W[host]
        y = min(v.y0, wc.L - t)
        A = wc.face(y, 1)
        for v_ in (y - t / 2 - 1, y + t / 2 + 1):            # lo más alto bajo todo el grosor de la deriva (puede caer en una unión de tramos)
            q = wc.face(min(max(v_, 0.0), wc.L), 1)
            A[:, 1] = np.maximum(A[:, 1], np.interp(A[:, 0], q[:, 0], q[:, 1]))
        base = [(-999, fz(A[0, 1]))] + [(x, fz(z)) for x, z in A] + [(9999, fz(A[-1, 1]))]
        c0 = wc.chord(y)
        x0 = wc.x_of(v.xle(0), y)
        x1 = wc.x_of(v.xle(0) + v.chord(0), y)
        ctl = next((k for k in wc.ctrls if k["sa"] - 3 < y < k["sb"] + 3), None)
        lim = (wc.x_fix(y) - 5) if wc.method == "ft_fold" else (wc.hinge_at(ctl, y) * c0 - 6 if ctl else c0 - 6)
        lead = 0.12 * c0 if wc.method == "ft_fold" else max([5.0] + [e * c0 + 5 for e in wc.edges(y)])       # (en placas: detrás de las capas de encima)
        if wc.method == "ft_fold" and wc.foam["spar"] == "foam_box":                # detrás del larguero en U
            y0_, y1_, _ = next(q for q in wc.tr if q[0] <= y <= q[1])
            lead = max(lead, wc.spar_x(y, y0_, y1_) + fb.spar_box_dims(wc, wc.sec(y), wc.spar_pos)[0] / 2 + 4)
        q = [tuple(float(wc.world(y, [k], 0.0)[0, 0]) for k in w) for w in _tabs(max(x0 + 6, lead), min(x1 - 5, lim))]
        p_, m_ = wc.mark(y, 1)
        if q and p_ is not None:
            if wc.method != "ft_fold":
                p_ = wc.layers(y, 1e9)[0]
            for a, b in q:
                wc.fin_slots.append((a - SLOT, b + SLOT, y, t / 2 + 0.5))
                pts = [m_(wc.x_of(a, y) - SLOT), m_(wc.x_of(b, y) + SLOT)]
                u = np.subtract(pts[1], pts[0])
                u = u / np.hypot(*u)
                n = np.array([-u[1], u[0]]) * (t + SLOT) / 2
                p_.add("cut", [pts[0] + n, pts[1] + n, pts[1] - n, pts[0] - n], closed=True, hole=True)
                p_.__dict__.setdefault("fin_slots", []).append((a, b, y))
        else:
            ctx["warn"]("info", "Las derivas van pegadas a tope sobre el ala (no hay sitio para lengüetas): refuérzalas con las escuadras por los dos lados.")
        if ctl and x1 > lim + 10:
            ctx["warn"]("warn", "Las derivas pisan un mando del ala: el mando tiene que acabar antes; muévelo o separa las derivas.")
        G.update(fin_host=host, tabs=q)
        rb = fz(float(A[-1, 1])) + 4
        if foam.get("wing_tech"):                            # el timón, por encima de lo más alto del ala que barre (sube hacia delante)
            rx = v.xle(0) + rud["hinge"] * v.chord(0) - 3
            rb = fz(max([float(q[1]) for q in A if q[0] > rx] + [float(np.interp(rx, A[:, 0], A[:, 1]))])) + 4
            xe = v.xle(0) + v.chord(0)
            for k in wc.ctrls if rud["on"] else ():          # un alerón al lado que sube mientras el timón gira hacia él: el timón empieza más arriba
                gap = max(k["sa"] - y, y - k["sb"])
                xh_ = float(wc.world(y, [wc.hinge_at(k, y) * c0], 0.0)[0, 0])
                if gap > 0 and min(xe, float(A[-1, 0])) > xh_ + 2 and t * 0.655 + 1.5 + (min(xe, float(A[-1, 0])) - rx - 3) * math.tan(math.radians(30)) > gap:
                    rb = max(rb, fz(float(A[-1, 1]) + 0.5 * (min(xe, float(A[-1, 0])) - xh_) + t))
            rb = min(rb, fz(float(A[-1, 1])) + 0.35 * (zt - fz(float(A[-1, 1]))))
        zlow = None
    f = Fin(v, t, base, zt, q, t, rudder=(rb, zt, rud["hinge"]) if rud["on"] else None)
    if not f.ok:
        ctx["warn"]("warn", "Las derivas quedan demasiado bajas para hacerlas de foam: súbelas un poco.")
        return out
    on = "el estabilizador" if host == "htail" else "el ala"
    p = f.part("vtail", names[0], f"De pie sobre {on}, a {v.y0 + dy:.0f} mm del centro" + (f", inclinada {math.degrees(c):.0f}° hacia afuera" if abs(c) > 0.01 else "") + ", con sus lengüetas en las ranuras.",
               "Placa plana; bisel de la bisagra." + (f" Lija la base {abs(math.degrees(c)):.0f}° para que asiente inclinada (usa la escuadra)." if abs(c) > 0.01 else " Pégala a 90° (escuadra)."), names[1], 2)
    f.sols(p, True, dy=dy)
    p.fin = f
    out.append(p)
    if zlow is not None and v.drop > t + 10:                 # parte de debajo del estabilizador
        z1 = fz(zlow)
        g = Fin(v, t, [(-999, v.z0), (9999, v.z0)], z1)
        if z1 - v.z0 > 10:
            r = g.part("vtail_low", "Aleta de abajo derecha", "Debajo del estabilizador, justo bajo la deriva.", "Pégala a tope, alineada con la deriva; sirve de patín.", "Aleta de abajo izquierda", 2)
            g.sols(r, True)
            out.append(r)
    return out


def _vtail(d, foam, box, B, h, ctx, G, hinge):
    """Cola en V (o V invertida): dos placas pegadas a inglete en el centro, con su cuna de ángulo y su apoyo."""
    t, out = foam["thickness"], []
    v = h.roll
    a = math.radians(v)
    X0, X1 = h.xle(0), h.xle(0) + h.chord(0)
    zn = h.z0
    low = lambda Y: abs(Y) * math.tan(a) - t / 2 / math.cos(a)                # cara de abajo respecto del vértice, a Y del centro
    zc, sa = 0.0, 0.0
    if B:
        wtop = (B["b"] if not B["carbon"] else 40.0) / 2
        if B["sides"] == 2:
            Ys = [B["y"] - wtop, B["y"] + wtop]
            zc = B["top"] - min(low(y) for y in Ys) - zn
            if B["y"] > h.L * math.cos(a) - 4:
                ctx["warn"]("warn", "Los largueros quedan más separados que las puntas de la cola: acércalos o alarga la cola en V.")
        else:
            zc = B["top"] - min(low(0), low(wtop)) - zn
        if abs(zc) > 8:
            ctx["warn"]("info", f"La cola en V se apoya en {'los largueros' if B['sides'] == 2 else 'la viga'}: queda {abs(zc):.0f} mm más {'alta' if zc > 0 else 'baja'} que en el diseño.")
        hgt = wtop * abs(math.tan(a)) * (2 if B["sides"] == 2 else 1)
        B["tail_x"] = X0 - 4
        if hgt > 5:
            W_ = 2 * wtop if B["sides"] == 2 else wtop
            w = Part("v_wedge", "Cuña de la cola en V", "former", qty=6 if B["sides"] == 2 else 6, where=f"Entre {'cada larguero' if B['sides'] == 2 else 'la viga'} y la cola en V, repartidas a lo largo.",
                     how="Rellena el hueco en cuña; pega un lado a la viga y el inclinado a la cola.")
            w.add("cut", [[0, 0], [W_, 0], [W_, hgt]], closed=True)
            w.label()
            w.glue_mm = 60
            for X in np.linspace(max(X0, B["x0"]) + 8, min(X1, B["x1"]) - 10, 3):
                ya = B["y"] - wtop if B["sides"] == 2 else 0.0
                T = np.array([[ya, 0], [ya + W_, 0], [ya + W_, hgt]]) if a > 0 else np.array([[ya, 0], [ya + W_, 0], [ya, hgt]])
                _put(w, Sol([T], Flat((X, 0, B["top"]), (0, 1, 0), (0, 0, 1), (1, 0, 0)), 0, t))
            out.append(w)
        if B["x1"] > X0 + (hinge or 1) * (X1 - X0):
            blk = [((B["y"] - wtop - 5) / math.cos(a), (B["y"] + wtop + 5) / math.cos(a))] if B["sides"] == 2 else [(-1, (wtop + 5) / math.cos(a))]
        else:
            blk = []
    elif box:
        g = np.linspace(max(X0, box.X0), min(X1, box.X1), 8)
        lo_ = lambda x: low(box.half(x) - t if a > 0 else box.half(x))
        need = max(box.z("bot", x) + 14 - lo_(x) for x in g)
        zc = max(zn, need) - zn
        x = np.linspace(max(X0 - 0.4, box.X0), box.X1, 30)
        Q = np.c_[x, [zn + zc + lo_(k) for k in x]]
        up = max(q[1] - box.z("top", q[0]) for q in Q)
        if up > 28:
            ctx["warn"]("warn", f"La cola en V queda {up:.0f} mm por encima del lomo: en foam los laterales suben hasta ella; bájala si no lo quieres así.")
        box.top = _splice(box.top, x[0], box.X1, Q)
        box.roof_gaps.append((X0 - 0.4, box.X1 + 1))
        apex = zn + zc + low(0)
        box.keel_top.append(lambda x: apex - 0.3 if x > X0 - 0.4 else 1e9)
        Xhg = X0 + (hinge or 1) * (X1 - X0)
        blk = [(-1, (box.half(Xhg) + 5) / math.cos(a))] if Xhg < box.X1 else []
    else:
        blk = []
    blk.append((-1, 6 + 0.35 * t))
    ctl = None
    if hinge:
        p0, p1 = _runs(0.0, h.L if h.ctrl_end >= h.L - 0.5 else h.ctrl_end, blk)
        ctl = (p0, p1, hinge) if p1 - p0 > 30 else None
    sk = 0.0
    if ctl and foam.get("wing_tech"):                        # los dos timones arriba a la vez se acercan por el centro: se cortan en diagonal
        sk = min(max(abs(math.tan(a)) * (0.5 * (1 - hinge) * h.chord(p0 / h.L) + t) + 1.5 - p0, 0.0), 0.4 * (p1 - p0))
    m = t / 2 * math.tan(a)
    p = hplate(d, h, t, "vee", ("Cola en V derecha", "Cola en V izquierda"), "Las dos mitades se pegan a inglete por el centro y se apoyan " +
               ("en los largueros de cola." if B and B["sides"] == 2 else "en la viga de cola." if B else "en los laterales del fuselaje."),
               f"Corta el canto de la raíz a {abs(v):.0f}° y pégalas sobre la plantilla ({180 - 2 * abs(v):.0f}° entre las dos). Los dos timones hacen de elevador y de timón a la vez (mezcla «V-Tail»).",
               ctl, zc * math.cos(a), half=lambda X: -abs(m), miter=v, group="htail", cname="timón en V", skew=(round(sk, 2), 0.0))
    # el desplazamiento vertical es del mundo: se pasa al marco de la superficie girada
    dy, dz = zc * math.sin(a), zc * math.cos(a)
    for s in p.sols:
        s.m = Flat((X0, dy, h.z0 + dz), (0, 1, 0), (-1, 0, 0), (0, 0, 1)).moved(h.M)
        s.both = True
        s.C[0] = clip_half(s.C[0], (abs(m), 1), (abs(m), 0)) if s.group != "ctrl" else s.C[0]
    out.append(p)
    out.append(_v_gauge(abs(v), "cola", t))
    G.update(mode="v", apex=zn + zc)
    return out


# ------------------------------------------------------------------------------------------------------------ motores: góndolas, pilón, carenado, turbina
def _motor_holes(pattern, cx, cy, shaft=8.0, room=1e9):
    a, b = (float(v) for v in pattern.split("x"))
    H = [fb._circle(cx + x, cy + y, 1.6, 14) for x, y in ((a / 2, 0), (-a / 2, 0), (0, b / 2), (0, -b / 2))]
    return H + ([fb._circle(cx, cy, shaft / 2 + 0.5, 20)] if shaft / 2 + 2 < room else [])


def _fold_u(pid, names, group, prof, s, X0, zb, y, t, where, how, both=True):
    """U plegada (costado · fondo · costado) con el borde de arriba de los costados según `prof` = [(X, z)…] (mundo). Ancho s, fondo en zb."""
    P = _arr(prof)
    x, h = P[:, 0] - X0, P[:, 1] - zb
    O = np.vstack([np.c_[x, s + h][::-1], np.c_[x, -h]])
    p = Part(pid, names[0], group, qty=2 if both else 1, mirror=both, name_mirror=names[1], grain=True, where=where, how=how)
    p.add("cut", O, closed=True)
    for v in (0.0, s):
        p.add("score", [[x.min(), v], [x.max(), v]])
    p.glue_mm = 3 * np.ptp(x)
    p.label(at=(np.ptp(x) * 0.5, s / 2))
    side = np.vstack([[[P[0, 0], zb], [P[-1, 0], zb]], P[::-1]])
    for sg in (1, -1):
        _put(p, Sol([side], Flat((0, y + sg * s / 2 - (t if sg > 0 else 0), 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t, both))
    _put(p, Sol([fb._rect(P[0, 0], -s / 2 + t, P[-1, 0], s / 2 - t)], Flat((0, y, zb), (1, 0, 0), (0, 1, 0)), 0, t, both))
    return p


def _tube(pid, names, group, w, h, ln, X0, y, zc, t, where, how, both=True, grain=True, flap=None):
    """Caja plegada de 4 caras + solapa (sección w × h por fuera, largo ln)."""
    flap = flap or 0.4 * min(w, h)
    W_ = [w, h, w, h, flap]
    p = Part(pid, names[0], group, qty=2 if both else 1, mirror=both, name_mirror=names[1], grain=grain, where=where, how=how)
    p.add("cut", fb._rect(0, 0, ln, sum(W_)), closed=True)
    acc = 0.0
    for q in W_[:-1]:
        acc += q
        p.add("score", [[0, acc], [ln, acc]])
    p.text(ln / 2, sum(W_) - flap / 2, "solapa (va pegada)", min(3, 0.4 * flap))
    p.glue_mm = 2 * ln
    p.label(at=(ln / 2, w + h / 2))
    for z0, b0, b1 in ((-h / 2, -w / 2 + t, w / 2 - t), (h / 2 - t, -w / 2 + t, w / 2 - t)):
        _put(p, Sol([fb._rect(X0, b0, X0 + ln, b1)], Flat((0, y, zc + z0), (1, 0, 0), (0, 1, 0)), 0, t, both))
    for sg in (1, -1):
        _put(p, Sol([fb._rect(X0, -h / 2, X0 + ln, h / 2)], Flat((0, y + sg * w / 2 - (t if sg > 0 else 0), zc), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t, both))
    return p


def _yz(p, C, X, y, zc, w0, w1, both=True):
    return _put(p, Sol(C, Flat((X, y, zc), (0, 1, 0), (0, 0, 1), (1, 0, 0)), w0, w1, both))


def engine_parts(d, foam, F, box, W, surfs, ctx):
    e = d.get("engines")
    if not e:
        return []
    t, out, lay = foam["thickness"], [], e["layout"]
    nd = _need(e["pattern"])
    mot = ctx["motors"]
    if lay in ("twin", "quad"):
        wc = W["wing"]
        for n in body.nacelles(d, F, surfs):
            y, i = min(n["s"], wc.L - 40), n["i"]
            s = max(nd + 2 * t, 0.85 * n["D"])
            lo = wc.face(y, -1)
            for w_ in (-s / 2, s / 2):                       # la cara de abajo más baja de los dos costados
                q = wc.face(min(max(y + w_, 1), wc.L), -1)
                lo[:, 1] = np.minimum(lo[:, 1], np.interp(lo[:, 0], q[:, 0], q[:, 1]))
            xle, c = lo[0, 0], wc.chord(y)
            Xf = min(n["x"], xle - 2 * t - 14)
            zb = min(n["z"] - s / 2, float(np.interp(xle + 0.5 * c, lo[:, 0], lo[:, 1])) - 3 * t)
            ctl = next((k for k in wc.ctrls if k["sa"] - s / 2 < y < k["sb"] + s / 2), None)
            Xe = xle + min(0.6, (wc.hinge_at(ctl, y) - 0.06) if ctl else 0.6) * c
            top = [(Xf, zb + s), (xle - 0.6, zb + s), (xle - 0.59, lo[0, 1] - 0.2)] + [(x, float(np.interp(x, lo[:, 0], lo[:, 1])) - 0.2) for x in np.linspace(xle + 1, Xe, 16)]
            sfx = f"_{i}" if lay == "quad" else ""
            tag = f" {i}" if lay == "quad" else ""
            at = f"Bajo el ala, a {y:.0f} mm del centro; sobresale {xle - Xf:.0f} mm por delante."
            p = _fold_u(f"nacelle_u{sfx}", (f"Góndola{tag} derecha", f"Góndola{tag} izquierda"), "nacelle", top, s, Xf, zb, y, t, at,
                        "Marca las dos líneas azules y dóblala en U (el fondo es la franja del centro). El borde curvo se pega a la cara de abajo del ala.")
            out.append(p)
            q = Part(f"nacelle_lid{sfx}", f"Tapa de la góndola{tag}", "nacelle", qty=2, where="Cierra la góndola por arriba, desde el cortafuegos hasta el borde de ataque.",
                     how="Pégala entre los costados (o con cinta, para llegar al variador).")
            q.add("cut", fb._rect(0, 0, xle - 0.6 - Xf - 2 * t - 0.4, s - 2 * t - 0.3), closed=True)
            q.label()
            q.glue_mm = 80
            k = (s - 2 * t - 0.3) / 2
            _put(q, Sol([fb._rect(Xf + 2 * t + 0.2, -k, xle - 0.8, k)], Flat((0, y, zb + s - t), (1, 0, 0), (0, 1, 0)), 0, t))
            f = Part(f"nacelle_fw{sfx}", f"Cortafuegos de la góndola{tag} (2 capas)", "former", qty=4, where="Delante de cada góndola, entre los costados.",
                     how="Pega las dos capas (o usa contrachapado de 3 mm); atornilla el motor en los agujeros.")
            hh = s - t - 0.3
            P = fb._rect(-k, 0, k, hh)
            zm = zb + t + 0.15
            H = _motor_holes(e["pattern"], 0, hh / 2, room=k)
            f.add("cut", P, closed=True)
            for z in H:
                f.add("cut", z, closed=True, hole=True)
            f.label(at=(0, 0.13 * hh), size=2.4)
            f.glue_mm = 4 * s
            _yz(f, [P] + H, Xf, y, zm, 0, 2 * t)
            hc = float(np.interp(Xe - t, lo[:, 0], lo[:, 1])) - zb - t - 0.6
            out += [q, f]
            if hc > 6:
                g = Part(f"nacelle_cap{sfx}", f"Tapa trasera de la góndola{tag}", "nacelle", qty=2, where="Cierra la góndola por detrás, bajo el ala.", how="Pégala dentro de la U.")
                g.add("cut", fb._rect(-k, 0, k, hc), closed=True)
                g.label()
                g.glue_mm = 60
                _yz(g, [fb._rect(-k, 0, k, hc)], Xe - t, y, zb + t + 0.15, 0, t)
                out.append(g)
            p_, m_ = wc.mark(y, -1)
            if p_ is not None:
                xh = 0.12 * c
                p_.add("ref", fb._circle(*m_(xh), 5, 14), closed=True, name="cables del motor")
                p_.text(*np.add(m_(xh), [0, 8]), "cables", 2.4)
            mot.append({"x": Xf, "y": y, "z": zm + hh / 2, "rear": False, "both": True, "d": e["prop_d"], "len": e["motor_len"]})
            ctx["nac"] = True
    elif lay == "pylon":
        n = body.nacelles(d, F, surfs)[0]
        L3 = 3
        s = max(nd, L3 * t + 16)
        wtop = None
        for wc in W.values():                                # lo más alto que hay debajo del pilón
            z = wc.z_at(n["xs"], 1.0, 1)
            if z is not None and (wtop is None or z > wtop[1]):
                wtop = (wc, z)
        zr = box.z("top", n["xs"]) if box else -1e9
        on_wing = wtop is not None and wtop[1] > zr - 6
        cp = max(n["cp"], 46.0)
        xa, xb = n["xs"] - cp / 2, n["xs"] + cp / 2
        zm = n["z"]
        N, xf = n["N"], (n["x"] + n["N"] if n["push"] else n["x"])
        sg = -1 if n["push"] else 1                          # hacia dónde queda el cuerpo desde el cortafuegos
        xh = sorted((xf + sg * 2 * t, xf + sg * max(0.8 * N, 40)))
        if on_wing:
            A = wtop[0].face(1.0, 1)
            base = [(x, float(np.interp(x, A[:, 0], A[:, 1])) + 0.2) for x in np.linspace(xa, xb, 14)]
        else:
            dep = min(35.0, box.z("top", xa) - box.z("bot", xa) - 2 * t - 1, box.z("top", xb) - box.z("bot", xb) - 2 * t - 1)
            zt = min(box.z("top", xa), box.z("top", xb))
            base = [(xa, zt - dep), (xb, zt - dep)]
            box.roof_slots.append((xa, xb, L3 * t + SLOT, "pilón"))
            box.former_req += [{"name": "Cuaderna delante del pilón", "x": xa - t - 0.5}, {"name": "Cuaderna detrás del pilón", "x": xb + 0.5}]
        z1, z0 = zm + 0.36 * s, zm - 0.36 * s
        ua, ub = (n["xt"] - n["ct"] / 2, n["xt"] + n["ct"] / 2) if n.get("fair") else (xa, xb)      # carenado: más estrecho arriba y echado hacia atrás
        O = _arr(base + [((min(ub, xh[1]) if n.get("fair") else xb), z0 - 8), (xh[1], z0), (xh[1], z1), (xh[0], z1), (xh[0], z0), (max(ua, xh[0]) if n.get("fair") else xa, z0 - 8)])
        p = Part("pylon", "Pilón del motor (3 capas)", "nacelle", qty=L3, where=("De pie sobre el centro del ala" if on_wing else "De pie en el lomo, metido por la ranura del techo entre sus dos cuadernas")
                 + f", a X = {n['xs']:.0f} mm.", how="Pega las tres capas (cinta de embalar por fuera) y pasa los cables por un lado, dentro de una ranura.")
        p.add("cut", O - O.min(0), closed=True)
        p.glue_mm = 4 * np.ptp(O[:, 1])
        p.label()
        for k in range(L3):
            _plate_xz(p, [O], 0.0, both=False, w0=(k - L3 / 2) * t, w1=(k + 1 - L3 / 2) * t)
        f = Part("pylon_fw", "Cortafuegos del pilón (2 capas)", "former", qty=2, where=f"{'Detrás' if n['push'] else 'Delante'} del pilón: aquí se atornilla el motor.",
                 how="Mejor en contrachapado de 3 mm. Pégalo a tope con sus dos escuadras.")
        P, H = fb._rect(-s / 2, -s / 2, s / 2, s / 2), _motor_holes(e["pattern"], 0, 0, room=s / 2)
        f.add("cut", P, closed=True)
        for h in H:
            f.add("cut", h, closed=True, hole=True)
        f.label(at=(0, -0.37 * s), size=2.4)
        f.glue_mm = 4 * s
        _yz(f, [P] + H, min(xf, xf + sg * 2 * t), 0, zm, 0, 2 * t, both=False)
        w = (s - L3 * t) / 2
        g = Part("pylon_gusset", "Escuadra del pilón", "former", qty=2, where="Tumbada a cada lado del pilón, contra el cortafuegos.", how="Pega un canto al cortafuegos y el otro al pilón.")
        T = np.array([[0, 0], [min(2.2 * w, 0.7 * N), 0], [0, w]])
        g.add("cut", T, closed=True)
        g.label()
        g.glue_mm = 90
        _put(g, Sol([T], Flat((xf + sg * 2 * t, L3 * t / 2, zm - t / 2), (sg, 0, 0), (0, 1, 0), (0, 0, 1)), 0, t))
        out += [p, f, g]
        if on_wing:
            q = Part("pylon_foot", "Zapata del pilón", "nacelle", qty=2, where="A cada lado del pie del pilón, tumbada sobre el ala.", how="Pégala al ala y al pilón: evita que se vuelque.")
            wc = wtop[0]                                     # apoya entera en una sola capa del ala
            fa, fb_ = _runs(*((n["xs"] - 26, n["xs"] + 26) if n.get("fair") else (xa, xb)), [(k - 1.0, k + 1.0) for k in (float(wc.world(1.0, [e_ * wc.chord(1.0)], 0.0)[0, 0]) for e_ in (wc.edges(1.0) if wc.method != "ft_fold" else ()))])
            q.add("cut", fb._rect(0, 0, fb_ - fa, 22), closed=True)
            q.label()
            q.glue_mm = 2 * cp
            _put(q, Skin(wc, [L3 * t / 2, L3 * t / 2 + 22], lambda y: (wc.x_of(fa, y), wc.x_of(fb_, y), lambda x: wc.upp(y, x), lambda x: wc.upp(y, x) + t), K=6))
            out.append(q)
        mot.append({"x": xf, "y": 0.0, "z": zm, "rear": bool(n["push"]), "both": False, "d": e["prop_d"], "len": e["motor_len"]})
    elif lay == "edf_pods":
        n = body.nacelles(d, F, surfs)[0]
        D, N = e["edf_d"] + 1.0, n["N"]
        s = D + 3 + 2 * t
        X = n["x"]
        if n["mount"] == "tail" and box:
            zc = n["z"]
            xm = X + 0.55 * N
            yb = box.half(xm)
            y = yb + 2 * t + s / 2
            sp = Part("pod_pylon", "Separador de la góndola", "nacelle", qty=4, where="Entre el costado del fuselaje y la góndola: 2 capas por lado.", how="Pega las dos capas, y luego la góndola.")
            P = fb._rect(X + 0.25 * N, -0.3 * s, X + 0.85 * N, 0.3 * s)
            for k in range(2):
                yy = max(box.half(X + 0.25 * N), box.half(X + 0.85 * N)) if k == 0 else 0
            yb = max(box.half(X + 0.25 * N), box.half(X + 0.85 * N))
            y = yb + 2 * t + s / 2
            for k in range(2):
                _put(sp, Sol([P], Flat((0, yb + k * t, zc), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t))
            where = "A cada lado de la cola del fuselaje."
        else:
            wc = W["wing"]
            y = n["s"]
            lo = wc.face(y, -1)
            c = wc.chord(y)
            xa, xb = lo[0, 0] + 0.1 * c, min(lo[0, 0] + 0.55 * c, X + N - 4)
            gx = np.linspace(xa, xb, 12)
            gz = np.interp(gx, lo[:, 0], lo[:, 1])
            ztop = float(gz.min()) - 10
            zc = ztop - s / 2
            sp = Part("pod_pylon", "Pilón de la góndola", "nacelle", qty=4, where=f"Entre el ala y la góndola, de pie, a {y:.0f} mm del centro: 2 capas por lado.", how="El canto curvo va contra el ala. Pasa el cable por un lado.")
            P = np.vstack([[[xa, ztop], [xb, ztop]], np.c_[gx, gz - 0.2][::-1]])
            for k in range(2):
                _put(sp, Sol([P], Flat((0, y, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)), (k - 1) * t, k * t))
            where = f"Bajo el ala, a {y:.0f} mm del centro."
        sp.add("cut", _arr(P) - _arr(P).min(0), closed=True)
        sp.label()
        sp.glue_mm = 120
        out.append(sp)
        out.append(_tube("pod_box", ("Góndola de la turbina derecha", "Góndola de la turbina izquierda"), "nacelle", s, s, N, X, y, zc, t, where,
                         "Marca las 4 líneas azules, dobla una caja cuadrada abierta por delante y por detrás y pega la solapa. Redondea la boca con lija."))
        r = Part("pod_ring", "Cuaderna de la turbina", "former", qty=4, where="Dentro de la góndola, delante y detrás de la turbina.", how="La turbina entra justa en el agujero; sujeta sus orejas con tornillos y arandelas.")
        k = s / 2 - t - 0.15
        P, H = fb._rect(-k, -k, k, k), [fb._circle(0, 0, D / 2, 40)]
        r.add("cut", P, closed=True)
        r.add("cut", H[0], closed=True, hole=True)
        r.glue_mm = 4 * s
        r.label(at=(0, -0.9 * k), size=2.2)
        for x in (X + 0.3 * N, X + 0.3 * N + 0.6 * e["edf_d"]):
            _yz(r, [P] + H, x, y, zc, 0, t)
        out.append(r)
        ctx["warn"]("info", "Las góndolas redondas de las turbinas en foam son cajas cuadradas; si las quieres redondas, imprímelas en 3D («Góndolas» del modo impresora).")
        ctx["edf"] = (e["edf_d"], 2)
    elif lay == "edf" and box and box.edf:
        g = box.edf
        if box.mouth:
            ctx["intake"] = {"area": box.mouth["area"], "fan": g["afan"]}
            ctx["buy"].append(f"Un trozo de malla de plástico o metal, de agujero de unos 8 mm, para la boca del morro ({2 * (box.half(0) - t):.0f} × {box.z('top', 0) - box.z('bot', 0) - 2 * t:.0f} mm)")
        a_in = 1.05 * 0.5 * g["afan"]
        X1 = g["x"] - 14
        hmax = 0.56 * min(box.z("top", x) - box.z("bot", x) for x in np.linspace(X1 - 90, X1, 6))
        hi = min(max(0.5 * g["D"], 24), hmax)
        ln = a_in / (0.95 * hi)
        for c in box.cross:                                  # delante del ala si ésta está en medio
            pass
        zc = 0.5 * (box.z("top", X1 - ln / 2) + box.z("bot", X1 - ln / 2))
        blk = [P for P, _ in box.side_slots]
        x0 = X1 - ln
        for P in blk:
            if P[:, 0].min() < X1 and P[:, 0].max() > x0 and P[:, 1].min() < zc + hi / 2 and P[:, 1].max() > zc - hi / 2:
                up, dn = box.z("top", X1) - 9 - P[:, 1].max() - 6, P[:, 1].min() - 6 - box.z("bot", X1) - 9
                if max(up, dn) >= 16:                        # encima o debajo de la ranura del ala, más larga
                    hi = max(up, dn) - 2
                    zc = P[:, 1].max() + 7 + hi / 2 if up >= dn else P[:, 1].min() - 7 - hi / 2
                    ln = min(a_in / (0.95 * hi), 0.32 * F.Ln)
                    x0 = X1 - ln
                else:
                    X1 = P[:, 0].min() - 10
                    x0 = X1 - ln
        nseg = max(1, int(math.ceil(ln / 70)))               # ventanas de 70 mm como mucho, con nervios de 8
        w = (ln - 8 * (nseg - 1)) / nseg
        area = 0.0
        for k in range(nseg if not box.mouth else 0):
            R = _round(fb._rect(x0 + k * (w + 8), zc - hi / 2, x0 + k * (w + 8) + w, zc + hi / 2), 5)
            box.side_holes.append((R, "toma de aire"))
            area += abs(fb._area(R))
        if not box.mouth:
            ctx["intake"] = {"area": 2 * area, "fan": g["afan"]}
        if not box.mouth and 2 * area < 0.9 * g["afan"]:
            ctx["warn"]("warn", f"Las tomas laterales suman {2 * area / 100:.0f} cm² y la turbina pide {0.9 * g['afan'] / 100:.0f}: abre también una ventana en el piso o usa una turbina menor.")
        re = g["r_e"]
        Lt = box.X1 - (g["x"] + g["len"])
        q = Part("duct_sheet", "Tubo de escape (lámina fina)", "duct", foam=False, where="Dentro del fuselaje, de la turbina a la salida de atrás.",
                 how=f"NO es de espuma: córtalo de acetato o cartulina plastificada, enróllalo a Ø{2 * re:.0f} mm solapando la franja gris y ciérralo con cinta de aluminio.")
        q.add("cut", fb._rect(0, 0, 2 * math.pi * re + 12, Lt), closed=True)
        q.add("ref", [[2 * math.pi * re, 0], [2 * math.pi * re, Lt]], name="solape")
        q.label()
        ctx["extra3d"].append(("duct_sheet", "Tubo de escape (lámina)", "duct", [Rod([(g["x"] + g["len"], 0, g["z"]), (box.X1, 0, g["z"])], re, both=False)]))
        out.append(q)
        ctx["edf"] = (e["edf_d"], 1)
        ctx["warn"]("info", "La turbina va dentro de la caja, entre dos cuadernas con agujero; el aire entra por la boca del morro. Usa pista limpia: lo que entra por la boca va a la turbina." if box.mouth else
                    "La turbina va dentro de la caja, entre dos cuadernas con agujero; el aire entra por ventanas en los costados (en vez de las tomas curvas del modelo impreso).")
    return out


def cowl_parts(d, foam, box, ctx):
    """Carenado del motor: caja plegada con la boca abierta."""
    c = d["fuselage"].get("cowl") or {}
    if box is None or box.closed or getattr(box, "flat", 0) or box.mouth:
        return []
    t, k = foam["thickness"], c.get("kind", "none")
    m = getattr(box, "motor", None)
    if k == "none":
        return []
    w, zt, zb = 2 * box.half(0), box.z("top", 0), box.z("bot", 0)
    h, ln = zt - zb, max(c["len"], d["engines"]["motor_len"] + 8)
    p = _tube("cowl_box", ("Carenado del motor (caja)",) * 2, "cowl", w, h, ln, -ln - 0.2, 0.0, 0.5 * (zt + zb), t, "Delante del cortafuegos, a ras del fuselaje; tapa el motor.",
              "Dobla la caja por las líneas azules y pega la solapa. Sujétala con cinta o velcro (hay que poder quitarla) y redondea las aristas con lija.", both=False, grain=False)
    a = min(w, h) - 2 * t - 0.3
    r = {"radial": 0.46, "round": 0.36, "scoop": 0.36}[k] * a
    q = Part("cowl_front", "Boca del carenado", "cowl", where="Cierra el carenado por delante; por el agujero entra el aire y sale el eje.", how="Pégala dentro de la caja, a ras. Deja una salida de aire por debajo, atrás.")
    A, B_ = w / 2 - t - 0.15, h / 2 - t - 0.15
    P, H = fb._rect(-A, -B_, A, B_), [fb._circle(0, 0, r, 40)]
    q.add("cut", P, closed=True)
    q.add("cut", H[0], closed=True, hole=True)
    q.label(at=(0, -0.93 * B_), size=2.2)
    q.glue_mm = 2 * (w + h)
    _yz(q, [P] + H, -ln, 0, 0.5 * (zt + zb), 0, t, both=False)
    ctx["cowl"] = ln
    if k in ("round", "radial", "scoop"):
        ctx["warn"]("info", "El carenado redondo en foam es una caja con las aristas lijadas; para el morro redondo de verdad, imprime sólo esa pieza en 3D.")
    return [p, q]


def canopy_parts(d, foam, F, box, ctx):
    c = d["fuselage"].get("canopy") or {}
    if box is None or getattr(box, "flat", 0) or not c.get("on") or not getattr(F, "v3", False):
        return []
    t, out = foam["thickness"], []
    if c["kind"] == "open":
        pit = getattr(box, "pit", None)
        if not pit:
            ctx["warn"]("info", "La cabina abierta cae sobre una unión o bajo el ala: en foam no se recorta el hueco (píntalo).")
            return []
        ck = pit[0]
        x0, ln, wd, h = ck["head"]
        T = body.shape_table("canopy_shapes", "headrest")
        X = np.linspace(x0, min(x0 + ln, box.X1 - 6), 16)
        zt = lambda x: box.z("top", x)
        O = np.vstack([[(x, zt(x) + 0.2) for x in X], [(x, zt(x) + 0.2 + max(h * T((x - x0) / ln)[0][0], 2.0)) for x in X[::-1]]])
        if not any(p < X[-1] and X[0] < r for p, r in box.roof_gaps):
            p = Part("headrest", "Apoyacabezas", "canopy", qty=2, where="Detrás de la cabina abierta, de pie sobre el techo (2 capas).", how="Pega las dos capas y redondéalas con lija.")
            p.add("cut", O - O.min(0), closed=True)
            p.label()
            p.glue_mm = 2 * np.ptp(X)
            for k in (0, 1):
                _plate_xz(p, [O], 0.0, both=False, w0=(k - 1) * t, w1=k * t)
            out.append(p)
        w, h2 = 0.92 * ck["w"], max(ck["h"], 14.0)
        q = Part("windscreen", "Parabrisas (acetato)", "canopy", foam=False, where="Delante de la cabina abierta.", how="NO es de espuma: córtalo de acetato o de una botella y mételo en un corte del techo, curvado.")
        q.add("cut", [[0, 0], [1.2 * w, 0], [1.08 * w, h2 + 4], [0.12 * w, h2 + 4]], closed=True)
        q.add("ref", [[0.03 * w, 4], [1.17 * w, 4]], name="dentro del techo")
        q.label()
        out.append(q)
        return out
    if c["kind"] in ("cabin", "airliner"):
        return []
    if c["h"] < 14:
        ctx["warn"]("info", "La cabina apenas sobresale del lomo: en foam es la propia tapa de batería, pintada de azul o con cinta transparente.")
        return []
    T = body.shape_table("canopy_shapes", body.dome_row(F, c["kind"]))
    xa, xb = c["x0"], c["x0"] + c["len"]
    if c.get("hatch") and box.hatch:
        xa, xb = box.hatch[1] + 1, box.hatch[2] - 1
    xb = min(xb, box.X1 - 6)                                 # (en un «pod» la cabina no pasa del final de la caja)
    lim = [(p, r) for p, r in box.roof_gaps if p < xb and r > xa]
    if lim:
        q = _runs(xa, xb, [(p - 1, r + 1) for p, r in lim])
        xa, xb = q
    if xb - xa < 50:
        ctx["warn"]("info", "La cabina queda bajo el ala o la cola: en foam no se hace la caja (píntala).")
        return []
    zt = lambda x: box.z("top", x)
    hh = lambda x: float(T(min(max((x - c["x0"]) / c["len"], 0), 1))[0][0]) * c["h"]
    X = np.linspace(xa, xb, 26)
    tower = body.dome_row(F, c["kind"]) == "tower"           # cabina en torre: cuatro caras planas y techo
    if tower:
        xx = np.array([xa + f * (xb - xa) for f in (0.0, 0.3, 0.7, 1.0)])
        zz = np.array([zt(x) + f * c["h"] for x, f in zip(xx, (0.0, 1.0, 0.97, 0.0))])
        hh = lambda x: float(np.interp(x, xx, zz)) - zt(x)
        X = np.array(sorted({*X, *xx, *(xx[1:3] - 0.4), *(xx[1:3] + 0.4)}))
        for i in (0, -1):                                    # el canto de dentro de la cara inclinada no se mete en el lomo, que ahí también baja
            k = abs(np.diff(zz)[i] / np.diff(xx)[i])
            n_ = np.array([(1 if i == 0 else -1) * k, -1.0]) / math.hypot(1, k) * t
            while len(X) > 8 and zt(X[i]) + hh(X[i]) + n_[1] < zt(X[i] + n_[0]) + 0.4:
                X = X[1:] if i == 0 else X[:-1]
    H = np.array([hh(x) for x in X])
    k = np.where(H >= t + 4)[0]
    X = X[k[0]:k[-1] + 1]
    if len(X) < 6:
        return []
    w = min(c["w"], 2 * min(box.half(x) for x in X) - 2)
    top = np.array([zt(x) + hh(x) for x in X])
    inn = np.maximum(top - t * np.minimum(np.hypot(1.0, np.gradient(top, X)), 2.2) - 0.1, np.array([zt(x) for x in X]) + 0.6)
    if tower or getattr(box, "ty", 0.0):                     # (por dentro, un grosor justo más abajo, también en las cuestas fuertes)
        g = np.unique(np.r_[X, np.linspace(X[0] - t, X[-1] + t, 400)])
        gz = np.interp(g, X, top) + np.where(g < X[0], (g - X[0]) * (top[1] - top[0]) / (X[1] - X[0]), 0.0) + np.where(g > X[-1], (g - X[-1]) * (top[-1] - top[-2]) / (X[-1] - X[-2]), 0.0)
        inn = np.array([min(z - math.sqrt(t * t - (u - x) ** 2) for u, z in zip(g, gz) if abs(u - x) < t) - (0.15 if tower else 0.5) for x in X])
        ok = [i for i in range(len(X)) if inn[i] > zt(X[i]) + 1.0]          # donde la cubierta ya toca el techo no hay costado
        a_, b_ = (min(ok), max(ok) + 1) if ok else (0, len(X))
        side_ = X[a_:b_], np.maximum(inn[a_:b_], np.array([zt(x) for x in X[a_:b_]]) + 0.6)
    Xs, inn = side_ if tower or getattr(box, "ty", 0.0) else (X, inn)
    O = np.vstack([[(x, zt(x) + 0.2) for x in Xs], np.c_[Xs, inn][::-1]])
    p = Part("canopy_side", "Costado de la cabina", "canopy", qty=2, where="Encima del techo, a los lados de la cabina.", how="Pégalos de pie sobre la tapa" + (" de batería (se quita todo junto)." if c.get("hatch") else ".")
             + " Fórralos con cinta azul o transparente.")
    p.add("cut", O - O.min(0), closed=True)
    p.glue_mm = 2 * np.ptp(X)
    p.label()
    _plate_xz(p, [O], w / 2 - t, w1=t)
    m = Bent(X, top, "floor")
    q = Part("canopy_top", "Cubierta de la cabina", "canopy", where="Sobre los dos costados de la cabina, siguiendo su curva.", how="Marca las líneas azules por dentro para curvarla y pégala sobre los costados.")
    P = np.r_[np.c_[m.s, np.full_like(m.s, -w / 2)], np.c_[m.s, np.full_like(m.s, w / 2)][::-1]]
    q.add("cut", P, closed=True)
    ang, acc, last = np.degrees(np.arctan2(np.diff(top), np.diff(X))), 0.0, 0.0
    for i in range(1, len(ang)):
        acc += abs(ang[i] - ang[i - 1])
        if acc > 9 and m.s[i] - last > 7 and m.s[-1] - m.s[i] > 6:
            q.add("score", [[m.s[i], -w / 2], [m.s[i], w / 2]])
            acc, last = 0.0, m.s[i]
    q.glue_mm = 2 * m.s[-1]
    q.label()
    _put(q, Sol([P], m, -t, 0, both=False))
    out += [p, q]
    for nm, x, sg in (("delante", X[0], 1), ("detrás", X[-1], -1)):
        z0, z1 = zt(x) + 0.2, zt(x) + hh(x) - t
        h_ = min(z1, zt(x + sg * t) + hh(x + sg * t) - t) - max(z0, zt(x + sg * t) + 0.2) - 0.2
        if h_ > 6:
            r = Part(f"canopy_{'front' if sg > 0 else 'back'}", f"Cierre de la cabina ({nm})", "canopy", where=f"Cierra la cabina por {nm}.", how="Pégalo entre los dos costados.")
            r.add("cut", fb._rect(-w / 2 + t + 0.15, 0, w / 2 - t - 0.15, h_), closed=True)
            r.label()
            r.glue_mm = w
            _yz(r, [fb._rect(-w / 2 + t + 0.15, 0, w / 2 - t - 0.15, h_)], x if sg > 0 else x - t, 0, max(z0, zt(x + sg * t) + 0.2), 0, t, both=False)
            out.append(r)
    return out


# ------------------------------------------------------------------------------------------------------------ tren, patín, flotadores
def _minibox(pid, names, group, prof, X, x0, y, z0, t, where, how, step=None, both=True, usable=750.0):
    """Caja pequeña (flotador): prof(x) → (semiancho, techo, panza) locales. 2 costados por caja + techo + fondo + tapas."""
    X = np.asarray(X, float)
    a, zt, zb = (np.array(v, float) for v in zip(*(prof(x) for x in X)))
    a = np.maximum(a, 1.5 * t + 0.2)
    zb = np.minimum(zb, zt - 14)
    side = Bent(X + x0, a, "side")
    n = 4 if both else 2
    out = []
    O = np.vstack([np.c_[side.s, zb], np.c_[side.s, zt][::-1]])
    p = Part(f"{pid}_side", names[0] + ": costado", group, qty=n, mirror=True, name_mirror=names[0] + ": costado (espejo)", where=where, how="Marca las líneas azules para curvarlo en planta. " + how)
    p.add("cut", O - O.min(0), closed=True)
    p.glue_mm = 2 * side.s[-1]
    p.label()
    mz = Bent(X + x0, a, "side", v0=z0)
    _put(p, Sol([O], _Shift(mz, y), -t, 0, both), Sol([O], _Shift(mz, y, flip=True), -t, 0, both))
    out.append(p)
    hw = np.maximum(a - t - 0.15, 2.5)
    k = np.where(hw >= 5)[0]
    lo, hi = k[0], k[-1]
    seg = [("lid", "techo", zt, [(lo, hi)], -t, 0)]
    js = int(np.argmin(np.abs(X - step))) if step else None
    seg.append(("floor", "fondo", zb, [(lo, js), (js + 1, hi)] if js else [(lo, hi)], 0, t))
    for key, nm, z, iv, w0, w1 in seg:
        for i, (u, v) in enumerate(iv, 1):
            m = Bent(X[u:v + 1] + x0, z[u:v + 1], "floor")
            P = np.r_[np.c_[m.s, -hw[u:v + 1]], np.c_[m.s, hw[u:v + 1]][::-1]]
            q = Part(f"{pid}_{key}" + (f"_{i}" if len(iv) > 1 else ""), f"{names[0]}: {nm}" + (f" {i}" if len(iv) > 1 else ""), group, qty=n // 2, where=where,
                     how="Pégalo entre los costados. Sella todas las juntas con cola y cinta: tiene que ser estanco.")
            q.add("cut", P, closed=True)
            q.glue_mm = 2 * m.s[-1]
            q.label()
            mm = Bent(X[u:v + 1] + x0, z[u:v + 1] + z0, "floor")
            _put(q, Sol([P], _Shift(mm, y), w0, w1, both))
            out.append(q)
    for nm, i, sg in (("delantera", 0, 1), ("trasera", len(X) - 1, -1)) + ((("del rediente", js, -1),) if js else ()):
        x = X[i]
        j = int(np.argmin(np.abs(X - (x + sg * t))))
        w_ = min(a[i], a[j]) - t - 0.2
        zl, zh = max(zb[i], zb[j]) + (0.2 if hw[i] < 5 else t + 0.2), min(zt[i], zt[j]) - (0.2 if hw[i] < 5 else t + 0.2)
        if js is not None and i == js:
            zl = zb[i] + t + 0.2
        if zh - zl < 5 or w_ < 2.5:
            continue
        q = Part(f"{pid}_cap_{'front' if i == 0 else 'step' if i == js else 'back'}", f"{names[0]}: tapa {nm}", group, qty=n // 2, where=where, how="Pégala entre los costados" + (": cierra el escalón." if i == js else "."))
        q.add("cut", fb._rect(-w_, 0, w_, zh - zl), closed=True)
        q.label()
        q.glue_mm = 4 * w_
        _yz(q, [fb._rect(-w_, 0, w_, zh - zl)], x + x0 + (0 if sg > 0 else -t), y, z0 + zl, 0, t, both)
        out.append(q)
    return out


class _Shift:
    """Una colocación desplazada en Y (y, si flip, reflejada antes)."""

    def __init__(self, m, y, flip=False):
        self.m, self.y, self.f, self.s = m, y, -1.0 if flip else 1.0, m.s

    def pos(self, u, v, w):
        return self.m.pos(u, v, w) * (1, self.f, 1) + (0, self.y, 0)

    def inv(self, P):
        return self.m.inv((np.asarray(P, float) - (0, self.y, 0)) * (1, self.f, 1))

    def exact(self, P):
        return getattr(self.m, "exact", self.m.inv)((np.asarray(P, float) - (0, self.y, 0)) * (1, self.f, 1))


class _NoLoop(dict):
    """Diseño que enseña su tren una sola vez: body.gear_layout pide el CG a flight_stats, que vuelve a llamar a gear_layout para la holgura de
    la hélice (se llaman uno a otro hasta agotar la pila: 1 s perdido). Al CG no le importa el tren, así que la segunda vez no hay."""

    def get(self, k, default=None):
        if k == "gear":
            if self.__dict__.get("seen"):
                return {"kind": "none"}
            self.seen = True
        return super().get(k, default)


def gear_parts(d, foam, F, box, W, surfs, ctx):
    r = d.get("gear") or {}
    if box is None or r.get("kind", "none") == "none":
        return []
    t, out, kind = foam["thickness"], [], r["kind"]
    g = body.gear_layout(_NoLoop(d), F, surfs)
    wd = r["wire_d"]
    flat = getattr(box, "flat", 0)
    if kind in ("tricycle", "taildragger"):
        for b in g["blocks"]:
            nose, x = b["id"].endswith("_N"), b["x"]
            wh = next(w for w in g["wheels"] if w["id"] == ("wheel_N" if nose else "wheel_R"))
            leg = [np.array(q, float) for q in wh["leg"]]
            P = fb._rect(-20, -16, 20, 16)
            low = next((c for c in box.cross if c["mode"] == "bottom" and c["xa"] - 8 < x < c["xb"] + 8), None)
            if low and b["host"] == "fuselage":              # ahí el piso es el ala: la placa va bajo ella
                b = dict(b, host=low["wc"].kind, y=box.half(x) + 22.0)
            if flat and b["host"] == "fuselage":
                box.side_holes.append((fb._circle(x, box.z("bot", x) + 9, wd / 2 + 0.3, 14), "alambre del tren"))
                z_, nm = box.z("bot", x) + 9, None
                leg = [np.array([x, 0, z_])] + leg[-2:]
            elif b["host"] == "fuselage":
                hw = min(box.half(x - 20), box.half(x + 20)) - t - 0.3
                if any(a - 1 < x + 20 and x - 20 < b + 1 for a, b in getattr(box, "side_keys", [])):
                    hw -= t + 0.2                            # deja sitio a la llave del lateral
                xa, xb = -20.0, 20.0                          # entre las cuadernas vecinas
                for q in box.formers:
                    T_ = 2 * t if q.get("fire") else t
                    if q["x"] + T_ <= x + 6 and q["x"] + T_ > x - 20:
                        xa = max(xa, q["x"] + T_ - x + 0.3)
                    elif q["x"] >= x - 6 and q["x"] < x + 20:
                        xb = min(xb, q["x"] - x - 0.3)
                onfloor = any(a + 2 < x - 14 and x + 14 < c for _, _, _, a, c, _ in getattr(box, "floors", []))
                P = fb._rect(xa, -hw, xb, hw)
                p = Part("gear_plate" + ("_N" if nose else ""), "Placa del tren" + (" de morro" if nose else "") + " (2 capas)", "gear", qty=2, where=f"Dentro del fuselaje, sobre el piso, centrada en X = {x:.0f} mm.",
                         how="Mejor la de arriba en contrachapado de 2 mm. Ata el alambre a la placa con hilo o bridas por los agujeros y cúbrelo de cola.")
                p.add("cut", P, closed=True)
                hy = min(0.6 * hw, 14)
                H = [fb._circle(sx * 6, sy * hy, 1.5, 12) for sx in (-1, 1) for sy in (-1, 1) if xa + 2 < sx * 6 < xb - 2]
                for h in H:
                    p.add("cut", h, closed=True, hole=True)
                p.add("ref", [[0, -hw + 1], [0, hw - 1]], name="alambre")
                p.label(at=(0, 0.85 * hw), size=2.6)
                p.glue_mm = 4 * hw + 160
                z_ = max(box.z("bot", x + k) for k in (-19, 0, 19)) + t + 0.2
                room = min([float(z) for c in box.cross if c["mode"] != "bottom" and c["ca"] < x + xb and x + xa < c["cb"]
                            for y_ in (1.0, 0.5 * hw, hw) for q, z in c["wc"].face(y_, -1) if x + xa - 2 < q < x + xb + 2] + [1e9]) - z_
                under = room < t + 0.4                       # ni una capa cabe entre el piso y el ala (o su llave): va por fuera, bajo el piso
                if under:
                    z_ = min(box.z("bot", x + k) for k in (-19, 0, 19)) - 2 * t - 0.2
                    p.where = f"Por fuera, debajo del piso del fuselaje, centrada en X = {x:.0f} mm (dentro no cabe: ahí está el ala)."
                    p.how = "Mejor la de fuera en contrachapado de 2 mm. Pégala bien al piso y a los laterales, ata el alambre por los agujeros y cúbrelo de cola."
                elif room < 2 * t + 0.3:
                    p.qty, p.name, p.name_mirror = 1, p.name.replace("(2 capas)", "(1 capa)"), p.name.replace("(2 capas)", "(1 capa)")
                    p.how = "Hazla de contrachapado de 2–3 mm (el ala pasa justo por encima). " + p.how.split(". ", 1)[1]
                for k in range(p.qty):
                    _put(p, Sol([P] + H, Flat((x, 0, z_ + k * t), (1, 0, 0), (0, 1, 0)), 0, t, both=False))
                if not onfloor:
                    ctx["warn"]("info", f"La placa del tren cae en una unión del piso (X = {x:.0f} mm): pega antes la llave o mueve las ruedas 20 mm.")
                fl = next((q for q in box.floors if q[3] < x < q[4]), None)
                if fl:
                    u = float(fl[1].u(x))
                    fl[0].add("ref", [[u, -hw + 2], [u, hw - 2]], name="alambre del tren")
                    lx = float(np.max(np.asarray(fl[0].outline(), float)[:, 0])) if ac._twin().new(d) else 1e9      # (lo nuevo: si el piso acaba ahí, la palabra va delante)
                    fl[0].text(u + 4 if u + 4 <= lx else u - 4, 0, "tren", 2.4, 90)
                out.append(p)
                leg[0][2] = leg[1][2] = z_
                for q in leg[1:-2]:
                    q[2] = max(q[2], box.z("bot", x) - 1) if not nose else q[2]
            else:
                wc = W[b["host"]]
                y = b["y"]
                p = Part("gear_plate", "Placa del tren (2 capas)", "gear", qty=4, where=f"Bajo el ala, a {y:.0f} mm del centro, centrada en X = {x:.0f} mm.",
                         how="Mejor la de fuera en contrachapado de 2 mm. Ata el alambre con hilo por los agujeros y cúbrelo de cola.")
                p.add("cut", P, closed=True)
                H = [fb._circle(sx * 6, sy * 9, 1.5, 12) for sx in (-1, 1) for sy in (-1, 1)]
                for h in H:
                    p.add("cut", h, closed=True, hole=True)
                p.add("ref", [[0, -15], [0, 15]], name="alambre")
                p.label(at=(0, 13), size=2.4)
                p.glue_mm = 150
                yy = min(y, wc.L - 18)
                flat_ = lambda q: min(float(wc.under(q, v)) for q in (q - 1, q, q + 1) for v in np.linspace(max(wc.x_of(x - 20, q), 0.0), wc.x_of(x + 20, q), 24))
                if flat_(yy) < float(wc.under(yy, max(wc.x_of(x, yy), 0.0))) - 0.6 * t:
                    p.how += " Un lado apoya en la llave de unión del ala: rellena el hueco del otro con un resto de plancha."
                for k in (0, 1):                             # es plana: apoya en lo más bajo del ala
                    _put(p, Skin(wc, [yy - 16, yy + 16], lambda q, k=k: (wc.x_of(x - 20, q), wc.x_of(x + 20, q), lambda v: np.full_like(v, flat_(q) - (k + 1) * t), lambda v: np.full_like(v, flat_(q) - k * t)), K=4))
                p_, m_ = wc.mark(yy, -1)
                if p_ is not None:
                    xx = [wc.x_of(x + k, yy) for k in (-20, 20)]
                    if xx[0] > 2:
                        p_.add("ref", [m_(xx[0]), m_(xx[1])], name="placa del tren")
                        p_.text(*np.add(m_(0.5 * sum(xx)), [0, 3]), "placa del tren", 2.4)
                z_ = float(wc.world(yy, [wc.x_of(x, yy)], flat_(yy))[0, 2]) - 2 * t
                n = max(2, int(round(wh["w"] / t)))
                m = n * t / 2 if not r.get("spats") else math.ceil((n * t + 5) / t) * t / 2 + t      # medio ancho de la rueda de capas, o de su carenado
                if wh["y"] - m < yy + 10 + wd / 2 + 1:       # la pata baja recta y la rueda va por fuera de ella
                    wh = dict(wh, y=yy + 10 + wd / 2 + 1.5 + m)
                    leg[-2:] = [np.array([x, yy + 10, wh["z"]]), np.array([x, wh["y"] + m + 7, wh["z"]])]
                leg = [np.array([x, yy - 10, z_]), np.array([x, yy + 10, z_])] + leg[-2:]
                out.append(p)
            D, w_ = wh["D"], wh["w"]
            n = max(2, int(round(w_ / t)))
            pid = "wheel" + ("_N" if nose else "")
            if not any(q.id == pid for q in out):
                p = Part(pid, "Rueda de foam" + (" de morro" if nose else ""), "wheel", qty=n * (1 if nose else 2), where=f"{n} capas por rueda (o compra ruedas de Ø{D:.0f} mm).",
                         how="Pega las capas, endurece el canto con cola blanca y mete un tubito de plástico en el centro como buje.")
                C = [fb._circle(0, 0, D / 2, 48), fb._circle(0, 0, wd / 2 + 0.6, 14)]
                p.add("cut", C[0], closed=True)
                p.add("cut", C[1], closed=True, hole=True)
                p.label(at=(0, 0.25 * D))
                for k in range(n):
                    _put(p, Sol(C, Flat((wh["x"], wh["y"] - n * t / 2, wh["z"]), (1, 0, 0), (0, 0, 1), (0, 1, 0)), k * t, (k + 1) * t, both=not nose))
                out.append(p)
                if r.get("spats") and not nose:
                    S_ = _spat(t, wh, n)
                    if b["host"] != "fuselage" and max(float(s.mesh()[0][:, 2].max()) for q in S_ for s in q.sols) > z_ + 0.5:
                        ctx["warn"]("info", "La rueda queda tan cerca del ala que su carenado de foam no cabe: va sin él.")
                        S_ = []
                    out += S_
            leg = [q for i, q in enumerate(leg) if i == 0 or np.linalg.norm(q - leg[i - 1]) > 0.5]
            ln, ang, seg = body._bends(leg)
            ctx["wires"].append(f"Alambre de acero Ø{wd:g} mm: {'1 pata de morro' if nose else '2 patas'} de {ln:.0f} mm (tramos {' / '.join(f'{q:.0f}' for q in seg)} mm; dobla {', '.join(f'{q}°' for q in ang)})")
            ctx["extra3d"].append((f"wire{'_N' if nose else ''}", f"Alambre del tren Ø{wd:g}", "rod", [Rod(leg, wd / 2, both=not nose)]))
        if kind == "taildragger" and g.get("skid_x"):
            B = ctx.get("boom")
            two = bool(B) and B["sides"] == 2
            x = min(g["skid_x"], (B["x1"] if B else box.X1) - 16)
            zlow = (lambda v: B["zc"] - B["b"] / 2) if B else (lambda v: box.z("bot", min(v, box.X1)))
            z = zlow(x)
            up_ = np.array([[v, zlow(v) - 0.2] for v in np.linspace(x + 14, x - 16, 9)])          # sigue la curva de la panza
            O = np.vstack([[[x - 16, min(z, up_[-1, 1]) - 6], [x + 4, z - 20], [x + 12, z - 20]], up_])
            p = Part("tail_skid", "Patín de cola", "gear", qty=4 if two else 2, where="Debajo de cada larguero de cola, al final (2 capas por lado)." if two else
                     "Debajo del final de la viga de cola (2 capas)." if B else "Debajo de la cola, en el centro (2 capas).", how="Pega las dos capas y luego al fuselaje; cubre la punta con cinta o un trozo de brocheta.")
            p.add("cut", O - O.min(0), closed=True)
            p.label()
            p.glue_mm = 60
            for k in (0, 1):
                _plate_xz(p, [O], B["y"] if two else 0, both=two, w0=(k - 1) * t, w1=k * t)
            out.append(p)
    elif kind == "skid":
        x0, x1 = max(g["x0"], box.X0 + 8), g["x1"]
        X = np.linspace(x0, x1, 18)
        u = (X - x0) / (x1 - x0)
        dr = 12.0 * np.clip(np.minimum(u / 0.16, (1 - u) / 0.22), 0.0, 1.0) ** 0.6 + 1.5
        zb = np.array([box.z("bot", x) for x in X]) - 0.2
        O = np.vstack([np.c_[X, zb - dr], np.c_[X, zb][::-1]])
        p = Part("skid", "Patín de panza", "gear", qty=2, where="Debajo del fuselaje, en el centro, de pie (2 capas).", how="Pega las dos capas, pégalo a la panza y cúbrelo con cinta de embalar para que resbale.")
        p.add("cut", O - O.min(0), closed=True)
        p.label()
        p.glue_mm = 2 * (x1 - x0)
        for k in (0, 1):
            _plate_xz(p, [O], 0, both=False, w0=(k - 1) * t, w1=k * t)
        out.append(p)
    elif kind == "floats" or g.get("tip"):
        out += _floats(d, foam, F, box, W, g, ctx)
    return out


def _spat(t, wh, n):
    """Carenado de rueda: dos caras y capas intermedias con el hueco de la rueda."""
    D, x, z, y = wh["D"], wh["x"], wh["z"], wh["y"]
    a = np.linspace(0, 1, 15)
    L = 1.75 * D
    top = max(0.62 * D, D / 2 + 7.0)                         # (con ruedas pequeñas, encima del hueco quedaba menos de 1 mm de espuma: siempre 3 o más)
    prof = top * np.sqrt(np.sin(np.pi * np.clip(a ** 0.72, 0, 1)))
    X = -0.42 * L + a * L
    zl = -0.24 * D
    O = np.vstack([[X[0] + 3, zl], [X[-1] - 3, zl], np.c_[X, np.maximum(prof, zl + 6)][::-1]])
    out = []
    side = Part("spat_side", "Carenado de rueda: cara", "gear", qty=4, where="A cada lado de la rueda.", how="Pega las caras sobre las capas del medio y redondea todo con lija. Se sujeta al alambre con cola.")
    side.add("cut", O - O.min(0), closed=True)
    side.label()
    h = n * t / 2 + 2.5
    k = int(math.ceil(2 * h / t))
    R = D / 2 + 4
    th = np.linspace(math.asin(zl / R), math.pi - math.asin(zl / R), 26)
    C = np.vstack([O[0], [R * math.cos(th[-1]), zl], np.c_[R * np.cos(th), R * np.sin(th)][::-1], [R * math.cos(th[0]), zl], O[1:]])
    C = np.array([q for i, q in enumerate(C) if i == 0 or np.hypot(*(q - C[i - 1])) > 0.2])
    mid = Part("spat_mid", "Carenado de rueda: capa del medio", "gear", qty=2 * k, where=f"{k} capas por rueda, entre las dos caras; el hueco es para la rueda.", how="Pega las capas alineadas.")
    mid.add("cut", C - C.min(0), closed=True)
    mid.label(at=np.array([0.0, 0.5 * (R + top)]) - C.min(0), size=2.6)
    w = k * t / 2
    for y0 in (y - w - t, y + w):
        _put(side, Sol([O], Flat((x, y0, z), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t))
    for j in range(k):
        _put(mid, Sol([C], Flat((x, y - w, z), (1, 0, 0), (0, 0, 1), (0, 1, 0)), j * t, (j + 1) * t))
    return [side, mid]


def _floats(d, foam, F, box, W, g, ctx):
    t, out = foam["thickness"], []
    usable = max(foam["sheet"]) - 2 * fb.MARGIN - 4

    def prof_of(Lf, wf, hf):
        b = body.float_body(Lf, wf, hf)
        c = b._cl["close"] * Lf
        xa, xs = 0.12 * c, 0.6 * c

        def fn(x):
            if x < xs:
                pa, pb = b.prof(np.array([xa, xs]))
                p = pa + (pb - pa) * (x - xa) / (xs - xa)
            else:
                p = b.prof(np.array([x]))[0]
            return float(p[0]), float(p[1] + p[2]), float(p[1] - p[3])
        X = np.unique(np.r_[xa, xs, np.linspace(xs, Lf, 34), 0.54 * Lf, 0.54 * Lf + 0.55])
        return fn, X
    if g["kind"] == "floats":
        f = g["float"]
        Lf, x0 = f["L"], f["x"]
        if Lf > usable:
            ctx["warn"]("info", f"Los flotadores miden {Lf:.0f} mm y se acortan a {usable:.0f} para que quepan enteros en la plancha.")
            x0 += 0.54 * (Lf - usable)
            Lf = usable
        fn, X = prof_of(Lf, f["w"], f["h"])
        out += _minibox("float", ("Flotador", "Flotador"), "float", fn, X, x0, f["y"], f["zm"], t, f"Dos flotadores iguales, a {f['y']:.0f} mm del centro.", "El fondo va plano (tipo trineo), con su escalón bajo el CG.",
                        step=0.54 * Lf)
        ctx["warn"]("info", "Los flotadores en foam tienen el fondo plano con escalón (en vez de en V): séllalos bien con cinta de embalar. Para el fondo en V, imprímelos en 3D.")
        for i, u in enumerate((0.30, 0.62), 1):              # patas: placa de 2 capas con varilla, del costado del fuselaje al techo del flotador
            x = min(max(x0 + u * Lf, box.X0 + 30), box.X1 - 30)
            zi = box.z("bot", x) + 12
            P = np.array([x, box.half(x) + 0.5, zi])
            Q = np.array([x, f["y"], f["zm"] + fn(x - x0)[1] + 0.3])
            out += _leg(f"float_leg_{i}", f"Pata del flotador {i}", P, Q, 24.0, t, ctx)
            box.marks.append(("hole", [x, zi, ROD / 2 + 0.15], "pata"))
    else:
        q = g["tip"]
        ln, wf, hf = q["L"], max(q["w"], 4 * t + 8), max(q["h"], 26)
        fn, X = prof_of(ln, wf, hf)
        y = min(q["y"], W["wing"].L - wf / 2)
        out += _minibox("tipfloat", ("Flotador de punta", "Flotador de punta"), "float", fn, X, q["x"], y, q["zm"], t, f"Bajo las puntas del ala, a {y:.0f} mm del centro.", "Sólo toca el agua cuando el avión se inclina.", step=0.54 * ln)
        wc = W["wing"]
        x = q["x"] + 0.45 * ln
        zt, zb = float(wc.z_at(x, y, -1) or q["zw"]), q["zm"] + fn(0.45 * ln)[1]
        if zt - zb > 8:
            up = wc.face(y, -1)
            gx = np.linspace(x - 14, x + 14, 9)
            tz = np.array([fn(k - q["x"])[1] + q["zm"] for k in gx])
            O = np.vstack([np.c_[gx, tz + 0.2], np.c_[gx, np.interp(gx, up[:, 0], up[:, 1]) - 0.2][::-1]])
            r = Part("tipfloat_strut", "Montante del flotador de punta", "strut", qty=4, where="Entre el ala y el flotador de punta, de pie: 2 capas por lado.", how="Pégalo a tope con una brocheta cruzándolo por el centro.")
            r.add("cut", O - O.min(0), closed=True)
            r.label()
            r.glue_mm = 80
            for k in (0, 1):
                _put(r, Sol([O], Flat((0, y, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)), (k - 1) * t, k * t))
            ctx.setdefault("rods", []).append((ROD, zt - zb + 18, 2, "flotadores de punta"))
            out.append(r)
        if getattr(F, "row", {}).get("hull"):
            ctx["warn"]("info", "El casco en foam lleva el fondo plano con su rediente (en vez de en V). Forra toda la panza con cinta de embalar y sella las juntas con cola.")
        else:
            ctx["warn"]("warn", "El tren «casco» sólo flota con el fuselaje «Casco de hidroavión»: elige ese fuselaje o pon flotadores.")
    return out


def _leg(pid, name, P, Q, w, t, ctx):
    """Pata recta de dos capas con varilla entre dos puntos del mundo (lado derecho)."""
    u = Q - P
    ln = float(np.linalg.norm(u))
    u = u / ln
    V = np.array([1.0, 0, 0])
    N = np.cross(u, V)
    a = abs(math.degrees(math.asin(np.clip(u[2], -1, 1))))
    g0, g1 = t * abs(math.tan(math.radians(min(a, 70)))) + 0.5, t / max(math.tan(math.radians(max(a, 20))), 0.3) + 0.5
    O = _arr(fb._rect(g0, -w / 2, max(ln - g1, g0 + 12), w / 2))
    out = []
    for k, nm in enumerate(("capa con ranura", "tapa")):
        p = Part(f"{pid}{'ab'[k]}", f"{name}: {nm}", "strut", qty=2, mirror=True, name_mirror=f"{name}: {nm} (espejo)", where=f"A X = {P[0]:.0f} mm, del costado bajo del fuselaje al techo del flotador.",
                 how=f"Quita la espuma rayada, pega la varilla Ø3 (asoma 9 mm por cada extremo), ciérrala con la tapa y lija los extremos a {90 - a:.0f}° y {a:.0f}°.")
        p.add("cut", O - O.min(0), closed=True)
        if k == 0:
            _core(p, np.array([O[0, 0], 0]) - O.min(0), np.array([O[1, 0], 0]) - O.min(0))
        p.glue_mm = 3 * ln
        p.label()
        out.append(_put(p, Sol([O], Flat(P, u, V, N), (k - 1) * t, k * t)))
    ctx.setdefault("rods", []).append((ROD, ln + 18, 2, "patas de los flotadores"))
    ctx["extra3d"].append((f"{pid}rod", "Varilla Ø3 (alma de la pata)", "rod", [Rod([P - u * 9, Q + u * 9], ROD / 2)]))
    return out


# ------------------------------------------------------------------------------------------------------------ todo junto
BOXY = {"observer": "góndola", "whale": "pasajeros", "barrel": "carreras", "duster": "caza", "tube_jet": "reactor", "warbird": "caza", "racer": "carreras", "airliner": "pasajeros", "jet": "reactor", "glider": "velero", "sport": "deportivo", "pod_boom": "góndola"}


def build(d, foam, ctx):
    """Todas las piezas de un avión v3 → (piezas, tramos del ala principal, datos del fuselaje, extras 3D)."""
    F = ac.make_fus(d)
    surfs = ac.surfaces(d)
    st = ac.flight_stats(dict(d, gear=dict(d.get("gear") or {}, kind="none")))        # (el tren no cambia el CG; ver _NoLoop)
    ty = twb.y(d)
    if ty:
        return _two_bodies(d, foam, ctx, F, surfs, st, ty)
    ctx.update(cg_x=st["cg_x"], extra3d=[], motors=[], wires=[], stats=st)
    ctx["key_max"] = {}
    if F is not None and (d.get("gear") or {}).get("kind") in ("tricycle", "taildragger"):
        for b in body.gear_layout(_NoLoop(d), F, surfs)["blocks"]:
            if not b["id"].endswith("_N"):
                y = b["y"] - 16.5 if b["host"] in surfs else float(F.ab(min(max(b["x"], 1.0), F.Ln - 1))[0]) + 5.0
                for k in ((b["host"],) if b["host"] in surfs else [k for k, s in surfs.items() if k in ac.WING_KINDS and float(s.wpoint(0.0, 0.3)[2]) < F.zc(b["x"])]):
                    ctx["key_max"][k] = min(y, ctx["key_max"].get(k, 1e9))
                    ctx.setdefault("gear_y", {}).setdefault(k, []).append(y + 16.5)
    W, parts, tramos = {}, [], None
    for k in ac.WING_KINDS:
        if k in surfs:
            W[k], ps, tr = wing_parts(d, foam, k, surfs[k], F, surfs, ctx)
            parts += ps
            tramos = tr if k == "wing" else tramos
    ctx["W"] = W
    f = d["fuselage"]
    kind = (getattr(F, "kind", None) or "classic") if F is not None else None
    tw = (f.get("booms") or {}).get("on")
    pod_end = None
    if F is not None and kind != "profile":
        if kind == "pod_boom":
            pod_end = F.Ln
        elif foam["fuselage_method"] == "pod" and not tw:
            if (d.get("engines") or {}).get("layout") in ("edf", "pusher") or getattr(F, "row", {}).get("hull"):
                ctx["warn"]("info", "Con turbina dentro, hélice detrás o casco no se puede usar «pod + viga»: el fuselaje se hace de caja entera.")
            else:
                te, te_all = 0.0, 0.0                        # el pod llega hasta detrás del ala: ni la viga ni su cuaderna la tocan
                for k, wc in W.items():
                    x_ = max(float(wc.world(v, [wc.chord(v)], 0.0)[0, 0]) for v in (0.0, min(0.5 * F.W, 0.9 * wc.L)))
                    xm = float(wc.world(0.0, [0.4 * wc.chord(0)], 0.0)[0, 0])
                    if float(wc.world(0.0, [0.4 * wc.chord(0)], float(wc.under(0.0, 0.4 * wc.chord(0))))[0, 2]) < body_top(F, min(max(xm, 1.0), F.Ln - 1)) + 15:
                        te_all = max(te_all, x_)
                        te = max(te, x_ if k == "wing" or wc.full.role != "tandem" else 0.0)
                pod_end = max(te + 72, F.nose + 80)
                if pod_end > 0.8 * F.Ln or te_all > te + 1:
                    ctx["warn"]("info", "En este avión el ala llega casi hasta la cola (o hay otra detrás): «pod + viga» no tiene sitio y el fuselaje se hace de caja entera.")
                    pod_end = None
    B = boom_plan(d, F, foam, W, surfs, pod_end) if F is not None and kind != "profile" else None
    box, fus = None, []
    if F is not None:
        if kind == "profile":
            box, n = profile_parts(d, F, foam, W, None, ctx)
        else:
            box = Box(d, F, foam, ctx, end=pod_end, boom=B if pod_end else None)
        for wc in W.values():
            m = box.add_wing(wc)
            st_ = d.get("struts") or {}
            if m == "above" and not (st_.get("on") and st_.get("kind") != "wing" and st_.get("cabane", True)):
                ctx["warn"]("warn", f"{wc.label}: queda {box.above[-1][1]:.0f} mm por encima del fuselaje y no hay montantes que la sujeten: activa los montantes de cabaña o baja el ala.")
        if kind in BOXY and kind != "sport":
            ctx["warn"]("info", "El fuselaje se hace en su versión de caja (mismo perfil y misma planta, con aristas): lija las esquinas para suavizarlo.")
    if B and pod_end:
        bz0, bz1 = B["zc"] - B["b"] / 2 - 0.5, B["zc"] + B["b"] / 2 + 0.5
        for c in box.cross:                                  # que la viga no choque con el ala ni con su llave
            xk = max(float(c["wc"].world(1.0, [q[3]], 0.0)[0, 0]) for q in c["wc"].keys[:1])
            if c["xb"] > B["x0"]:
                lo_, up_ = (np.array([z for x, z in c["wc"].face(1.0, s) if x > B["x0"] - 5] or [1e9 * -s]) for s in (-1, 1))
                if lo_.min() < bz1 and up_.max() > bz0:
                    body_ = float(np.interp(B["x0"], *c["wc"].face(1.0, -1).T)) + (foam["thickness"] if B["x0"] < xk else 0) < bz1 and c["mode"] == "slot"
                    B["x0"] = min(max(B["x0"], (c["xb"] if body_ else xk) + 1.5), pod_end - 36)
        box.former_req.append({"name": "Cuaderna de la viga", "x": max(B["x0"] - foam["thickness"] - 1.0, 0.0), "must": True, "solid": True})
        t_ = foam["thickness"]
        xr = box.X1 - t_
        if box.half(xr) - t_ > B["b"] / 2 + 3 or box.z("top", xr) - t_ > B["zc"] + B["b"] / 2 + 3 or box.z("bot", xr) + t_ < B["zc"] - B["b"] / 2 - 3:
            box.former_req.append({"name": "Cuaderna trasera del pod", "x": xr - 0.05, "must": True, "rear_end": True, "boom": (B["b"] + 0.5, B["zc"], B["carbon"])})
    # la cola decide el asiento, las ranuras y la quilla antes de sacar el fuselaje
    tail = []
    bp = []
    if B:
        pre = {}
        ends = [d[k]["x"] for k in ("htail", "vtail") if d[k]["on"]]
        B["tail_x"] = min(ends) - 4 if ends else None
        bp = boom_parts(d, foam, B, ctx)
    tail = tail_parts(d, foam, box, B, W, surfs, ctx)
    if F is None and tail:
        ctx["warn"]("warn", "Sin fuselaje la cola no tiene de dónde agarrarse: activa el fuselaje o quita la cola (los planos traen sólo sus placas).")
    if B:
        for h in B["holes"]:
            B["host"].add("cut", [B["uv"](x, y) for x, y in h], closed=True, hole=True)
        B["sol"](B["holes"])
        if B["host"].id == "tail_mount":
            B["host"].label()
    eng = engine_parts(d, foam, F, box, W, surfs, ctx)
    strut = strut_parts(d, foam, F, box, W, ctx) if box and ((d.get("struts") or {}).get("on") or len([w for w in W.values() if w.full.role in ("main", "upper", "lower", "middle")]) > 1) else []
    gear = []
    if box:
        if kind == "profile":
            gear = gear_parts(d, foam, F, box, W, surfs, ctx)
            _profile_tail(d, foam, box, n, surfs, ctx)
            fus = profile_layers(d, foam, box, n, ctx)
        else:
            if (d.get("gear") or {}).get("kind") == "floats":
                gear = gear_parts(d, foam, F, box, W, surfs, ctx)       # sus varillas agujerean los laterales
            from mech3d import foam_amphi
            amph = foam_amphi.parts(d, foam, F, box, ctx)              # también
            fus = box.parts() + amph
            fus += cowl_parts(d, foam, box, ctx) + canopy_parts(d, foam, F, box, ctx)
            if not gear:
                gear = gear_parts(d, foam, F, box, W, surfs, ctx)
        m = getattr(box, "motor", None)
        if m:
            e = d.get("engines") or {}
            ctx["motors"].append({"x": m["x"] + (2 * foam["thickness"] if m["rear"] and kind != "profile" else 0), "y": 0.0, "z": m["z"], "rear": m["rear"], "both": False,
                                  "d": e.get("prop_d", 229.0), "len": max(e.get("motor_len", 26), ctx.get("cowl", 0))})
    parts += strut + tail + fus + bp + eng + gear
    for m in ctx["motors"]:                                  # motor y hélice (se compran; sólo para verlos)
        sg = 1 if m["rear"] else -1
        a = np.array([m["x"], m["y"], m["z"]])
        xp = m["x"] + sg * (m["len"] + 5)
        ctx["extra3d"].append((f"motor_{len(ctx['extra3d'])}", "Motor (se compra)", "motor", [Rod([a, a + [sg * (m["len"] - 0), 0, 0]], 14, both=m["both"])]))
        ctx["extra3d"].append((f"prop_{len(ctx['extra3d'])}", f"Hélice Ø{m['d']:.0f} mm (se compra)", "prop", [Rod([(xp, m["y"], m["z"]), (xp + sg * 2, m["y"], m["z"])], m["d"] / 2, both=m["both"])]))
    ctx["box"] = box
    info = dict(getattr(box, "info", {}) or {}) if box else None
    if info is not None:
        info["layout"] = st.get("layout")
        if B:
            info.update(boom="carbon" if B["carbon"] else "foam", boom_length=round(B["x1"] - B["x0"], 1), booms=B["sides"])
    _buy(d, foam, ctx, W)
    return parts, tramos, info


def _two_bodies(d, foam, ctx, F, surfs, st, ty):
    """Dos cuerpos: el ala y la cola del avión entero; el cuerpo se hace una vez, en el medio, y cada pieza sale el doble. → lo mismo que build"""
    from mech3d import foam_twin as ft
    ctx.update(cg_x=st["cg_x"], extra3d=[], motors=[], wires=[], stats=st, rods=[], twin=ty)
    ft.tell(foam, ctx)
    h = twb.half(d)
    Fh, sh = ac.make_fus(h), ac.surfaces(h)
    za, zb = ft.zone(d)
    ctx["no_key"], ctx["key_max"] = (za, zb), {"wing": za - 4.0}
    wc, wing, tramos = wing_parts(d, foam, "wing", surfs["wing"], F, surfs, ctx)
    ctx["W"] = W = {"wing": wc}
    n3, nw, nr = len(ctx["extra3d"]), len(ctx["wires"]), len(ctx["rods"])
    one = {"wing": ft.alone_wing(wc)}                        # (el ala como la ve cada cuerpo)
    box = Box(h, Fh, foam, ctx)
    box.ty = ty
    m = box.add_wing(one["wing"])
    if m != "saddle":
        ctx["warn"]("warn", "Con dos cuerpos el ala tiene que ir encima de ellos: súbela.")
    if box.kind in BOXY and box.kind != "sport":
        ctx["warn"]("info", "Cada fuselaje se hace en su versión de caja (mismo perfil y misma planta, con aristas): lija las esquinas para suavizarlo.")
    tail = tail_parts(d, foam, box, None, W, dict(surfs, vtail=sh["vtail"]), ctx)
    n3b, nrb = len(ctx["extra3d"]), len(ctx["rods"])
    fus = box.parts()
    fus += cowl_parts(h, foam, box, ctx) + canopy_parts(h, foam, Fh, box, ctx)
    fus += gear_parts(h, foam, Fh, box, one, sh, ctx)
    ft.pair(fus, ty)
    ft.extras(ctx, n3b, nw, nrb, ty)
    e, q = d.get("engines") or {}, box.motor
    ln = max(e.get("motor_len", 26), ctx.get("cowl", 0))
    ctx["motors"].append({"x": q["x"], "y": ty, "z": q["z"], "rear": False, "both": True, "d": e.get("prop_d", 229.0), "len": ln})
    ctx["extra3d"] += [("motor_1", "Motor (se compra)", "motor", [Rod([(q["x"], ty, q["z"]), (q["x"] - ln, ty, q["z"])], 14)]),
                       ("prop_1", f"Hélice Ø{e.get('prop_d', 229.0):.0f} mm (se compra)", "prop", [Rod([(q["x"] - ln - 5, ty, q["z"]), (q["x"] - ln - 7, ty, q["z"])], e.get("prop_d", 229.0) / 2)])]
    ctx["box"] = box
    info = dict(box.info, layout=st.get("layout"), bodies=2, body_y=round(ty, 1))
    _buy(d, foam, ctx, W)
    ctx["buy"] += ft.shop(d)
    return wing + tail + fus, tramos, info


def _profile_tail(d, foam, box, n, surfs, ctx):
    """Tabla: ranura del estabilizador (si no va al final) y muescas de la deriva en el lomo."""
    t = foam["thickness"]
    dep = t if ctx["tail"].get("mode") == "seat" else 2 * t
    for a, b in getattr(box, "fin_notch", []) or []:
        z = [box.z("top", x) for x in (a, b)]
        box.top = _splice(box.top, a - SLOT, b + SLOT, [[a, z[0] - dep - SLOT], [b, z[1] - dep - SLOT]])
    s = getattr(box, "side_slots_tail", None)
    if s:
        X0, X1, z = s
        box.side_slots.append((np.array(fb._rect(X0 - 0.4, z - t / 2 - 0.2, X1 + 0.4, z + t / 2 + 0.2)), "ranura de la cola"))


def _buy(d, foam, ctx, W):
    buy, e, f = ctx["buy"], d.get("engines") or {}, d["fuselage"]
    if foam["spar"] == "carbon":
        for w in W.values():
            if w.tech:                                       # (sus varillas ya están en la lista)
                continue
            segs = [min(b, w.spar_end) - a for a, b, _ in w.tr if min(b, w.spar_end) - a > 20] if w.full.breaks or w.S.multi else [min(w.L, w.spar_end)]
            for ln in sorted(set(round(s) for s in segs)):
                buy.insert(0, f"Tubo de carbono Ø{w.spar_d:g} mm × {ln - 6:.0f} mm (×{2 * sum(1 for s in segs if round(s) == ln)}, larguero{' del ' + w.label.lower() if w.many else ''})")
    elif foam["spar"] == "skewer" and any(not w.tech for w in W.values()):
        buy.insert(0, f"Palitos de brocheta Ø3 mm: unos {sum(4 * math.ceil(w.L / 250) for w in W.values() if not w.tech)} (dos por ranura, solapados 50 mm)")
    by = {}
    for D, ln, n, what in ctx.get("rods", []):
        by.setdefault((D, what), []).append((ln, n))
    for (D, what), L in by.items():
        buy.append(f"Varilla Ø{D:g} mm (brocheta o carbono) para {what}: " + " + ".join(f"{n} de {ln:.0f} mm" for ln, n in L))
    buy += ctx["wires"]
    props = [m for m in ctx["motors"]]
    if props:
        k = sum(2 if m["both"] else 1 for m in props)
        buy.append(f"{k} motor{'es' if k > 1 else ''} con su{'s' if k > 1 else ''} hélice{'s' if k > 1 else ''} de Ø{props[0]['d']:.0f} mm" + (" (la mitad giran al revés)" if k > 1 else ""))
    if ctx.get("edf"):
        buy.append(f"{ctx['edf'][1]} turbina{'s' if ctx['edf'][1] > 1 else ''} EDF de Ø{ctx['edf'][0]:g} mm")
    if (d.get("gear") or {}).get("kind") in ("tricycle", "taildragger"):
        buy.append("Prisioneros (collarines) para las ruedas, hilo fuerte o bridas para atar el alambre")
    if (f.get("canopy") or {}).get("on") and (f.get("canopy") or {}).get("kind") == "open":
        buy.append("Un trozo de acetato (o botella de plástico) para el parabrisas")


def servo_count(d, W):
    n = sum(2 if len(w.ctrls) else 0 for w in W.values())
    n += sum(2 * (len(w.ctrls) - 1) for w in W.values() if len(w.ctrls) > 1)
    T = d["tail"]["type"]
    if d["htail"]["on"] and d["htail"]["elevator"]["on"]:
        n += 2 if T in ("v", "inv_v") else 1
    if d["vtail"]["on"] and d["vtail"]["rudder"]["on"]:
        n += d["tail"]["fins"]
    return n


def steps(d, foam, ctx, nums, head):
    """Guía de armado de un avión v3. head = los pasos comunes (imprimir, unir hojas, colores de las líneas)."""
    W, G, box, B = ctx["W"], ctx.get("tail", {}), ctx.get("box"), ctx.get("boom")
    paper, curve = foam["paper"], foam.get("curve")
    typ = d["tail"]["type"]

    def pz(*ids):
        t = fb._nums_txt([n for g in ids for n in nums.get(g, [])])
        return f" ({t})" if t else ""
    s = list(head)
    for k, w in W.items():
        pre = "" if k == "wing" else k + "_"
        lab = w.label if w.many else "Ala"
        tr = "id:wing" if k == "wing" else f"id:{k}"
        skins = [p.num for _, _, q in w.tr for n, p in q.items() if n in ("skin", "step")]
        sp = [p.num for _, _, q in w.tr for n, p in q.items() if n in ("spar", "dbl")]
        a = lambda L: f" ({fb._nums_txt(L)})" if L else ""
        if w.tech:                                           # técnicas nuevas (mech3d/foam_wing.py)
            from mech3d import foam_wing
            s += foam_wing.step_texts(w, w.pieces, lab, pads=pz("id:strut_pad") if ctx.get("pads") else "")
        elif w.method == "ft_fold":
            s.append(f"{lab}{a(skins)}: " + ("quita la tira rayada del borde de ataque dejando el papel de fuera (pliegue C)" if paper else
                     "quita la espuma de la tira rayada hasta 1 mm del fondo y dobla el borde de ataque con calor y cinta por fuera")
                     + ("; quita también el papel de la zona rayada del extradós. " if curve == "peel" and paper else ". ") +
                     (f"Dobla el larguero en U{a(sp)} y pégalo boca abajo sobre las líneas grises; " if sp else "Pega el tubo o los palitos sobre la línea gris; ") +
                     f"pon las costillas{pz(f'id:{pre}rib')} y " + (f"los tacos de los montantes{pz('id:strut_pad')} por dentro, " if ctx.get("pads") else "") + "cierra el extradós contra la mesa.")
        elif w.method == "kfm2":
            s.append(f"{lab}{a(skins)}: pega la capa del escalón sobre la placa, alineada con el borde de ataque" + (f", y encima el refuerzo{a(sp)}" if sp else "") + "; lija redondo el borde de ataque.")
        else:
            s.append(f"{lab}{a(skins)}: placa sola con su refuerzo{a(sp)}; lija redondo el borde de ataque.")
        n = len(w.tr)
        g = f"id:{pre}dihedral_gauge"
        if ctx.get("twin"):
            from mech3d import foam_twin
            k_ = next((i for i, q in enumerate(s) if "cierra con la cara de arriba" in q), len(s))      # los cables, con el ala aún abierta
            s.insert(k_, foam_twin.cable_step(w, lab))
            s += foam_twin.join_steps(w, lab, pz)
            continue
        if n > 1:
            s.append(f"{lab}: une los tramos de cada semiala con sus llaves{pz(*[f'id:{pre}key_{j}' for j in range(1, n)])}" +
                     (f"; en los quiebros usa la plantilla de ángulo que lleva su medida{pz(g)}" if w.full.breaks else "") + ".")
        if w.tip:
            s.append(f"{lab}: mete la lengüeta de la punta{pz(f'id:{pre}wing_tip' if k == 'wing' else f'id:{k}_tip')} entre las dos pieles, pégala y lija el canto.")
        s.append(f"{lab}: junta las dos semialas por el centro con la llave{pz(f'id:{pre}key_center')}" + (f" y la plantilla de diedro{pz(g)}" if pz(g) and n == 1 or w.S.dih_at(0.5) else "") + "; cinta por arriba y por abajo.")
    wing = "Bisagras (las del ala ya tienen su corte): " if any("la cara de abajo de cada mando" in q for q in s) else ""       # (mandos en cuña: su V se abrió al preparar el ala)
    s.append((wing or "Bisagras: ") + "abre el bisel de 45° dejando el papel de la otra cara, dobla el mando varias veces y pon una tira de cinta a lo largo (sin cola en la bisagra)." if paper else
             (wing or "Bisagras (sin papel): ") + "corta el mando del todo con bisel de 45° y únelo con cinta por las dos caras, dejando 1 mm de holgura.")
    # un ala que atraviesa el fuselaje: la raíz es más larga que su ranura, así que no entra desde fuera; son los laterales los que se enhebran por las puntas
    for c in (box.cross if box else ()):
        if c["mode"] == "slot" and not getattr(box, "flat", 0):
            lab = c["wc"].label if c["wc"].many else "Ala"
            s.append(f"{lab}: atraviesa el fuselaje. Con las dos semialas ya unidas, enhebra cada lateral{pz('id:side')} por su punta hasta el centro, ANTES de pegar cuadernas, piso y techo, y deja puesta el ala.")
    if box and getattr(box, "flat", 0):
        s.append(f"Fuselaje de tabla{pz('id:profile')}: pega las capas sobre una mesa plana; pega la bancada del motor{pz('id:motor_mount', 'id:mount_gusset')} delante con sus escuadras.")
    elif box:
        s.append(("Haz dos cuerpos iguales, los dos a la vez. En cada uno: " if ctx.get("twin") else "Fuselaje: ") + f"pega las cuadernas{pz('id:former')} en un lateral{pz('id:side')} con sus lengüetas en las ranuras, luego el piso{pz('id:floor')} y el otro lateral; "
                 + (f"detrás, cierra los laterales sobre la quilla{pz('id:tail_keel')}" + (" y la deriva" if box.fin_keel else "") + "; " if box.Xq < box.X1 - 1 else "")
                 + f"al final el techo{pz('id:top')}. Míralo desde arriba: tiene que quedar recto.")
        if box.hatch or box.edf:
            s.append("Las tapas (batería, turbina) sólo con imanes o cinta. Cinta de embalar en todas las aristas.")
    if ctx.get("twin"):
        from mech3d import foam_twin
        s += foam_twin.seat_steps(ctx)
    elif box:
        modes = {c["wc"].kind: c["mode"] for c in box.cross}
        for k, m in modes.items():
            lab = W[k].label if W[k].many else "Ala"
            s.append({"saddle": f"{lab}: asiéntala en el hueco de arriba de los laterales (la llave central entra en su rebaje), centrada; sujétala con gomas o pégala.",
                      "bottom": f"{lab}: encájala en el hueco de abajo de los laterales, centrada, y pégala con cinta por debajo.",
                      "slot": f"{lab}: pasa el ala entera por la ranura de la tabla, metiéndola por una punta, hasta que quede centrada; mira que esté a escuadra y pégala por los dos lados." if getattr(box, "flat", 0) else
                      f"{lab}: céntrala, comprueba que las dos puntas quedan a la misma distancia de la cola y pégala a los dos laterales por dentro y por fuera."}[m])
    if pz("group:cabane", "id:cabane", "id:strut"):
        if d["struts"]["kind"] == "wing":
            s.append(f"Tornapuntas{pz('id:strut')}: con el ala en su sitio, mete la varilla en el costado y en el ala y pega los dos extremos.")
        else:
            s.append(f"Ala de arriba: pon las plantillas de decalaje{pz('id:stagger_jig')} sobre el ala de abajo, una a cada lado, y asienta encima el ala de arriba. "
                     f"Mete las varillas de los montantes{pz('id:cabane', 'id:strut_1', 'id:strut_2', 'id:strut_3', 'id:strut_4')} en sus agujeros, mira de frente que las alas queden paralelas, pega y retira las plantillas.")
    elif pz("id:stagger_jig"):
        s.append(f"Usa las plantillas de decalaje{pz('id:stagger_jig')} para colocar las alas a su distancia y con su ángulo.")
    if B:
        s.append((f"Largueros de cola{pz('boom')}: " if B["sides"] == 2 else f"Viga de cola{pz('boom')}: ") + ("dobla cada caja y pega la solapa; " if not B["carbon"] else "lija el tubo; ") +
                 (f"pégalos bajo el ala, a {B['y']:.0f} mm del centro, paralelos y a la misma altura." if B["sides"] == 2 else "métela por la cuaderna trasera del pod unos 60 mm y pégala."))
    m, tl = G.get("mode"), pz("htail", "vtail")
    if typ in ("v", "inv_v"):
        s.append(f"Cola en V{pz('id:vee')}: apóyala en sus dos plantillas{pz('id:vtail_jig')}, pega el centro a inglete, y luego toda la cola en su asiento, igual de inclinada a los dos lados.")
    elif typ == "t":
        s.append(f"Cola en T{tl}: pega primero la deriva bien vertical; encaja encima el estabilizador en sus lengüetas, a 90°, con las escuadras{pz('id:tail_gusset')}.")
    elif typ == "cruciform":
        s.append(f"Cola en cruz{tl}: pega la parte de abajo de la deriva, ensarta el estabilizador en sus lengüetas y corona con la parte de arriba; escuadras{pz('id:tail_gusset')} en los ángulos.")
    elif ctx.get("twin"):
        from mech3d import foam_twin
        s += foam_twin.tail_steps(ctx, pz)
    elif typ in ("twin", "h") or d["tail"]["fins"] == 2:
        on = {"tip": "en las puntas del estabilizador", "htail": "sobre el estabilizador"}.get(G.get("fin_host"), "sobre el ala")
        s.append(f"Derivas{tl}: mete sus lengüetas {on} y pégalas a la vez, iguales" + (f" e inclinadas {d['tail']['cant']:.0f}°" if d["tail"]["cant"] else "") + f"; escuadras{pz('id:tail_gusset')} en los ángulos. Comprueba que la cola queda paralela al ala.")
    elif tl:
        s.append(f"Cola{tl}: " + ("pega el estabilizador recto en su asiento y " if d["htail"]["on"] else "") + f"mete la deriva en sus ranuras a 90°, con las escuadras{pz('id:tail_gusset')}; mira desde atrás que quede a escuadra.")
    lay = (d.get("engines") or {}).get("layout")
    if ctx.get("nac"):
        s.append(f"Góndolas{pz('nacelle')}: dobla la U, pega el cortafuegos{pz('id:nacelle_fw')} y presenta la góndola bajo el ala; pasa los cables por el ala, pega y pon la tapa. Las dos hélices de cada lado giran en sentidos contrarios.")
    elif lay == "pylon":
        s.append(f"Pilón{pz('id:pylon')}: pega las capas, el cortafuegos y sus escuadras; mételo en su sitio bien vertical y pasa los cables.")
    elif lay == "edf_pods":
        s.append(f"Turbinas{pz('id:pod_box', 'id:pod_ring', 'id:pod_pylon')}: monta cada caja con sus dos cuadernas y la turbina dentro, y pégala con su pilón.")
    elif lay == "edf" and ctx.get("edf"):
        s.append(f"Turbina: atorníllala entre sus dos cuadernas por la tapa de la panza y pon el tubo de escape{pz('id:duct_sheet')} de lámina fina.")
    if ctx.get("twin"):
        s.append("Motores: uno en cada morro, con su variador y su batería en el mismo cuerpo. Las dos hélices giran en sentidos contrarios. Lleva la señal del gas a los dos variadores con el cable en Y y quita el hilo rojo de UNO de los dos.")
    if pz("cowl"):
        s.append(f"Carenado{pz('cowl')}: con el motor puesto, encájalo delante y sujétalo con cinta o velcro.")
    if pz("canopy"):
        s.append(f"Cabina{pz('canopy')}: " + ("pégala sobre el techo (la batería entra por la tapa del morro)" if ((getattr(box.F, "row", None) or {}).get("canopy") or {}).get("fix") else "móntala sobre la tapa") + " y fórrala con cinta azul o transparente.")
    if pz("gear", "wheel"):
        s.append(f"Tren{pz('gear', 'wheel')}: " + ("pega el patín a la panza y fórralo con cinta." if (d.get('gear') or {}).get("kind") == "skid" else "dobla el alambre con las medidas de la lista, átalo a su placa y pégala en su sitio; pon las ruedas con un prisionero a cada lado."))
    if pz("id:sponson_top"):
        s.append(f"Aletas flotantes{pz('float')}: pasa las dos varillas por los agujeros del casco, de lado a lado; arma cada aleta sobre ellas (cara de abajo, cantos y costillas), pega la varilla a su costilla y cierra con la cara de arriba. Mira de frente que las dos queden a la misma altura y séllalas con cola y cinta. Pruébalo primero en agua en calma y sin viento" + ("; con ruedas fijas, úsalo desde pista: en el agua frenan y lo pueden volcar." if (d.get("gear") or {}).get("kind") in ("tricycle", "taildragger") else "."))
    elif pz("float"):
        s.append(f"Flotadores{pz('float')}: móntalos sobre la mesa y séllalos con cola y cinta; únelos al avión con sus patas{pz('id:float_leg', 'id:tipfloat_strut')}, bien paralelos.")
    s.append("Equilibra: el avión debe quedar horizontal apoyado con los dedos en la marca «CG»" + (f" (a {ctx['cg_x'] - d['wing']['x']:.0f} mm del borde de ataque del {W['wing'].label.lower() if W['wing'].many else 'ala'}, en el centro)") + ". Mueve la batería o añade peso en el morro.")
    if ctx.get("twin"):
        from mech3d import foam_twin
        s.append(foam_twin.LANDING)
    s.append("Antes de volar: mandos en neutro, recorridos en el sentido correcto y un planeo de prueba a mano sobre hierba." if (d.get("gear") or {}).get("kind") not in ("floats", "hull") else
             "Antes de volar: mandos en neutro y en el sentido correcto, y una prueba de flotación en la orilla: no debe entrar agua.")
    return s
