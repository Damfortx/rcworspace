"""Guía de armado del foamboard en PDF: `POST /api/plane/foam/guide` (docs/avion/specs/foam_fold_spec.md, §4).

Consume la respuesta de `/api/plane/foam/fold` (mech3d/foam_fold.py): mismos números de pieza, mismas letras y mismo orden que la página. No calcula
piezas ni pliegues. Los dibujos son líneas vectoriales con las ocultas quitadas: las caras se pintan en un mapa de profundidad (numpy), cada línea se
recorre punto a punto y sólo se dibuja el trozo que no tiene nada delante. El mismo mapa, en colores suaves, va debajo como imagen.

Proyección paralela. «mundo» = coordenadas del avión (X hacia la cola, +Y derecha, Z arriba) o, en los dibujos de una pieza suelta, el plano de la
pieza (cara del corte hacia arriba), con la Y cambiada de signo si esa copia sale en espejo de la plancha: así se ve como la tienes en la mano.
"""
import hashlib, json, math, re, threading, zlib
from collections import OrderedDict

import numpy as np

from mech3d import foam_fold as ff, foamboard as fb

PT = fb.PT
PPM = 5.5                      # puntos del mapa de profundidad por mm de papel
EPS = 0.45                     # mm de avión: lo que puede estar «delante» una cara sin tapar (piezas pegadas, redondeos)
MAIN = 20.0                    # grados: desde aquí un doblez lleva flecha, número y corte de canto
INK, SOFT, GREY = (0.12, 0.12, 0.14), (0.42, 0.43, 0.46), (0.5, 0.5, 0.52)
BLUE = (0.12, 0.42, 0.86)
GLUE = OrderedDict([           # tipo de unión → nombre, color (el de la página, algo más oscuro para el papel), trazo, explicación
    ("caliente", ("Pegamento caliente", (0.93, 0.45, 0.02), "", "Cordón de silicona caliente. Aprieta un minuto.")),
    ("contacto", ("Cemento de contacto", (0.80, 0.62, 0.0), "2 .8", "En las dos caras: deja secar unos minutos y junta. No se puede recolocar.")),
    ("blanca", ("Cola blanca", (0.10, 0.58, 0.85), "3 .8 .8 .8", "Una capa fina. Sujeta con cinta o peso hasta que seque.")),
    ("cinta", ("Cinta", (0.50, 0.33, 0.90), "2.4 1", "Cinta de embalar bien estirada.")),
    ("bisagra", ("Bisagra", (0.90, 0.20, 0.50), "1.4 .8", "Sin pegamento: aquí se mueve el mando.")),
    ("encaje", ("Encaje, sin pegar", (0.05, 0.60, 0.32), ".7 .8", "La pieza entra en su ranura.")),
    ("brocheta", ("Brocheta o varilla", (0.55, 0.36, 0.15), "3 .7 .6 .7", "Una varilla atraviesa las dos piezas."))])
STYLE = {"new": ((0.80, 0.89, 1.0), (1.0, 0.80, 0.48), INK, 0.2), "old": ((0.97, 0.97, 0.965), (0.98, 0.93, 0.84), SOFT, 0.11), "one": ((0.985, 0.985, 0.98), (1.0, 0.82, 0.52), INK, 0.17),
         "fin": ((0.985, 0.985, 0.98), (1.0, 0.82, 0.52), INK, 0.14),
         "extra": ((0.80, 0.81, 0.83), (0.80, 0.81, 0.83), SOFT, 0.09), "xnew": ((0.72, 0.84, 1.0), (0.72, 0.84, 1.0), INK, 0.12)}
KCOL = {"score": fb.COLORS["score"], "bfold": fb.COLORS["bfold"], "bevel": fb.COLORS["bevel"], "hinge": fb.COLORS["bevel"], "curve": (0.55, 0.66, 0.80)}
CUT, SIL, CURVE, FOLD = 0, 1, 2, 3                                    # clases de línea; FOLD + i = pliegue de otro tipo
KINDS = ("score", "bfold", "bevel", "hinge")

_cache, _lock = OrderedDict(), threading.Lock()


# ------------------------------------------------------------------------------------------------------------ piezas → caras y líneas
def _near_line(P, h, e=0.15):
    p, q = np.array(h["p"], float), np.array(h["q"], float)
    d = q - p
    L = max(np.hypot(*d), 1e-9)
    r = P - p
    s = r @ d / L
    return (np.abs(r[:, 0] * d[1] - r[:, 1] * d[0]) / L < e + (h.get("gap") or 0)) & (s > -e - 0.5) & (s < L + e + 0.5)


def turn(h, amt):
    """Giro (4×4) del pliegue h a la fracción amt: el mismo del taller."""
    return ff.rot(h["p"], h["q"], h["w"], h["angle"] * amt)


def pose(part, amt, move=None):
    """{cara: matriz} con cada pliegue a su fracción (amt(h) → 0..1); move = {pliegue: grados} mueve los mandos."""
    T, H = {part["root"]: np.eye(4)}, list(part["hinges"])
    while H:
        rest = [h for h in H if h["a"] not in T]
        if len(rest) == len(H):
            raise ValueError(f"pliegues sin raíz en {part['id']}")
        for h in H:
            if h["a"] in T:
                g = h["angle"] * amt(h) + (move or {}).get(h["id"], 0.0)
                T[h["b"]] = T[h["a"]] @ ff.rot(h["p"], h["q"], h["w"], g) if g else T[h["a"]]
        H = rest
    return T


class Geo:
    """Polígonos planos (V, aristas por polígono, normal) y líneas de dibujo con las normales de las dos caras que separan."""

    def __init__(self, V, pe, pp, pn, p0, pc, la, lb, lt, n1, n2):
        self.V, self.pe, self.pp, self.pn, self.p0, self.pc, self.la, self.lb, self.lt, self.n1, self.n2 = V, pe, pp, pn, p0, pc, la, lb, lt, n1, n2

    def at(self, M):
        R, o = M[:3, :3].T, M[:3, 3]
        return Geo(self.V @ R + o, self.pe, self.pp, self.pn @ R, self.p0, self.pc, self.la, self.lb, self.lt, self.n1 @ R, self.n2 @ R)

    def off(self, d):
        return Geo(self.V + d, self.pe, self.pp, self.pn, self.p0, self.pc, self.la, self.lb, self.lt, self.n1, self.n2)


def part_geo(part, T, miter=True):
    """La pieza con sus caras ya giradas (T de `pose`), en el plano de la pieza."""
    V, pe, pp, pn, p0, pc, la, lb, lt, n1, n2 = ([] for _ in range(11))
    nv = npol = 0
    N = {f["id"]: T[f["id"]][:3, 2] for f in part["facets"]}
    for f in part["facets"]:
        M, (w0, w1) = T[f["id"]], f["w"]
        R, o = M[:3, :3], M[:3, 3]
        hs = [h for h in part["hinges"] if f["id"] in (h["a"], h["b"])]
        caps = []
        for r, ring in enumerate([f["outline"], *f["holes"]]):
            P = np.asarray(ring, float).reshape(-1, 2)
            keep = np.hypot(*(P - np.roll(P, 1, 0)).T) > 1e-3
            P = P[keep]
            if len(P) < 3:
                continue
            a = np.roll(P, -1, 0)
            s = float(np.sum(P[:, 0] * a[:, 1] - a[:, 0] * P[:, 1]))
            if (s < 0) != (r > 0):
                P = P[::-1]
            Q = np.roll(P, -1, 0)
            n = len(P)
            A, B = P.copy(), P.copy()                                 # contorno en w0 y en w1 (a inglete si hay que matar la espuma)
            tag = [None] * n
            for h in hs:
                on = _near_line(P, h)
                both = np.where(on & np.roll(on, -1))[0]
                for i in both:
                    tag[i] = h
            cuts = [(h["p"], h["q"], h["miter"], h["w"], h) for h in hs if miter and h.get("miter", 0) >= 10 and w1 - w0 > 1] if r == 0 else []
            cuts += [(b["p"], b["q"], b["deg"], b["w"], None) for b in f.get("bevels", [])] if r == 0 and miter else []
            for p, q, deg, w, h in cuts:
                p, q = np.array(p, float), np.array(q, float)
                on = _near_line(P, {"p": p, "q": q})
                if not on.any() or on.all():
                    continue
                d = (q - p) / max(np.hypot(*(q - p)), 1e-9)
                m = np.array([-d[1], d[0]])
                if np.sum((P - p) @ m) < 0:
                    m = -m
                k = math.tan(math.radians(deg))
                far = float(np.max((P - p) @ m))
                A[on] += m * min(k * abs(w0 - w), 0.9 * far)
                B[on] += m * min(k * abs(w1 - w), 0.9 * far)
            lo, hi = (np.c_[X, np.full(n, w)] @ R.T + o for X, w in ((A, w0), (B, w1)))
            i0 = np.arange(n)
            j0 = (i0 + 1) % n
            V += [lo, hi]
            caps.append((nv, n))
            e = np.c_[Q - P, np.zeros(n)]
            sd = np.cross(np.where((np.hypot(*(np.roll(A, -1, 0) - A).T) > 1e-6)[:, None], np.c_[np.roll(A, -1, 0) - A, np.zeros(n)], e), np.c_[B - A, np.full(n, w1 - w0)])
            sd = sd / np.maximum(np.linalg.norm(sd, axis=1), 1e-9)[:, None] @ R.T
            k = npol + i0
            pe += [np.c_[nv + i0, nv + j0], np.c_[nv + j0, nv + n + j0], np.c_[nv + n + j0, nv + n + i0], np.c_[nv + n + i0, nv + i0]]
            pp += [k] * 4
            pn.append(sd)
            p0.append(nv + i0)
            thin = w1 - w0 < 1.01
            pc.append(np.array([0 if thin else 2 if tag[i] is not None else 1 for i in range(n)]))
            npol += n
            # líneas: los dos bordes de cada canto y la arista de pie en cada esquina
            up = R[:, 2]
            ty = np.array([CUT if h is None else CURVE if h["kind"] == "curve" else FOLD + KINDS.index(h["kind"]) for h in tag])
            oth = np.array([N[h["b"] if h["a"] == f["id"] else h["a"]] if h is not None else sd[i] for i, h in enumerate(tag)])
            la += [nv + i0, nv + n + i0]
            lb += [nv + j0, nv + n + j0]
            lt += [ty, ty]
            n1 += [np.tile(-up, (n, 1)), np.tile(up, (n, 1))]
            isc = np.array([h is not None for h in tag])[:, None]
            n2 += [np.where(isc, -oth, sd), np.where(isc, oth, sd)]
            pr = np.roll(sd, 1, 0)
            sharp = np.sum(pr * sd, 1) < 0.9
            if not thin:
                la.append(nv + i0)
                lb.append(nv + n + i0)
                lt.append(np.where(sharp, CUT, SIL))
                n1.append(pr)
                n2.append(sd)
            nv += 2 * n
        if not caps:
            continue
        for top in (0, 1):                                            # tapas (con sus agujeros: par-impar)
            for b, n in caps:
                i0 = b + top * n + np.arange(n)
                pe.append(np.c_[i0, np.roll(i0, -1)])
                pp.append(np.full(n, npol))
            pn.append((R[:, 2] * (1 if top else -1))[None])
            p0.append(np.array([caps[0][0] + top * caps[0][1]]))
            pc.append(np.array([0]))
            npol += 1
    return Geo(np.vstack(V), np.vstack(pe), np.concatenate(pp), np.vstack(pn), np.concatenate(p0), np.concatenate(pc), np.concatenate(la), np.concatenate(lb), np.concatenate(lt), np.vstack(n1), np.vstack(n2))


def mesh_geo(mesh):
    """Motor, hélice, varillas…: triángulos; se dibujan sólo sus aristas vivas y su silueta."""
    V = np.asarray(mesh["v"], float).reshape(-1, 3)
    I = np.asarray(mesh["i"], int).reshape(-1, 3)
    _, k = np.unique(np.round(V, 2), axis=0, return_inverse=True)
    k = k.ravel()
    n = np.cross(V[I[:, 1]] - V[I[:, 0]], V[I[:, 2]] - V[I[:, 0]])
    ln = np.linalg.norm(n, axis=1)
    I, n = I[ln > 1e-9], n[ln > 1e-9] / ln[ln > 1e-9][:, None]
    m = len(I)
    E = np.vstack([I[:, [0, 1]], I[:, [1, 2]], I[:, [2, 0]]])
    pp = np.tile(np.arange(m), 3)
    K = np.sort(k[E], 1)
    key = K[:, 0] * (len(V) + 1) + K[:, 1]
    o = np.argsort(key, kind="stable")
    ks = key[o]
    st = np.r_[True, ks[1:] != ks[:-1]]
    i1 = o[np.where(st)[0]]
    en = np.r_[np.where(st)[0][1:], len(ks)] - 1
    i2 = o[en]
    N1, N2 = n[pp[i1]], n[pp[i2]]
    N2 = np.where((i1 == i2)[:, None], -N1, N2)
    return Geo(V, E, pp, n, I[:, 0], np.zeros(m, int), E[i1, 0], E[i1, 1], np.where(np.sum(N1 * N2, 1) < 0.85, CUT, SIL), N1, N2)


# ------------------------------------------------------------------------------------------------------------ dibujo con líneas ocultas quitadas
def camera(az, el):
    """Filas: derecha, arriba, hacia dentro. az = desde qué lado se mira (0 = desde la cola, 90 = desde la derecha, 180 = desde el morro)."""
    a, e = math.radians(az), math.radians(el)
    f = -np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    return np.array([r, np.cross(r, f), f])


class Scene:
    """Varias piezas colocadas: items = [(Geo en el mundo, estilo, id)]."""

    def __init__(self, items):
        self.ids = [q[2] for q in items]
        self.sty = [q[1] for q in items]
        G = [q[0] for q in items]
        nv = np.cumsum([0] + [len(g.V) for g in G])
        np_ = np.cumsum([0] + [len(g.pn) for g in G])
        cat = lambda k, off=None: np.concatenate([getattr(g, k) if off is None else getattr(g, k) + off[i] for i, g in enumerate(G)])
        self.V, self.pn, self.pc, self.lt, self.n1, self.n2 = cat("V"), cat("pn"), cat("pc"), cat("lt"), cat("n1"), cat("n2")
        self.pe, self.pp, self.p0, self.la, self.lb = cat("pe", nv), cat("pp", np_), cat("p0", nv), cat("la", nv), cat("lb", nv)
        self.pi = np.repeat(np.arange(len(G)), [len(g.pn) for g in G])
        self.li = np.repeat(np.arange(len(G)), [len(g.la) for g in G])


class View:
    """Un encuadre de la escena: rect = (x, y, w, h) en mm de papel; k = mm de papel por mm de avión; c = centro (derecha, arriba)."""

    def __init__(self, sc, cam, rect, k, c, ppm=PPM):
        self.sc, self.cam, self.rect, self.k, self.c, self.ppm = sc, cam, rect, k, np.asarray(c, float), ppm
        self.W, self.H = max(2, int(round(rect[2] * ppm))), max(2, int(round(rect[3] * ppm)))
        self._raster()

    def px(self, P):
        """(columna, fila desde abajo, profundidad) de puntos del mundo."""
        q = np.asarray(P, float) @ self.cam.T
        s = self.k * self.ppm
        return np.c_[(q[:, 0] - self.c[0]) * s + self.W / 2, (q[:, 1] - self.c[1]) * s + self.H / 2, q[:, 2]]

    def mm(self, P):
        q = self.px(np.asarray(P, float).reshape(-1, 3))
        return np.c_[self.rect[0] + q[:, 0] / self.ppm, self.rect[1] + q[:, 1] / self.ppm]

    def _raster(self):
        sc, W, H = self.sc, self.W, self.H
        X = self.px(sc.V)
        n = sc.pn @ self.cam.T
        s = self.k * self.ppm
        self.front = n[:, 2] < -2e-3
        nz = np.where(self.front, n[:, 2], -1.0)
        a, b = -n[:, 0] / nz / s, -n[:, 1] / nz / s                   # profundidad = a·col + b·fila + d
        P = X[sc.p0]
        self.pl = np.c_[a, b, P[:, 2] - a * P[:, 0] - b * P[:, 1]]
        lo, hi = np.full(len(n), np.inf), np.full(len(n), -np.inf)
        z = X[sc.pe[:, 0], 2]
        np.minimum.at(lo, sc.pp, z)
        np.maximum.at(hi, sc.pp, z)
        self.zr = np.c_[lo, hi]
        self.Z, self.I = np.full(W * H, np.inf), np.full(W * H, -1, int)
        e = self.front[sc.pp]
        p = sc.pp[e]
        A, B = X[sc.pe[e, 0]], X[sc.pe[e, 1]]
        sw = A[:, 1] > B[:, 1]
        A[sw], B[sw] = B[sw].copy(), A[sw].copy()
        j0 = np.clip(np.ceil(A[:, 1] - 0.5), 0, H).astype(int)
        j1 = np.clip(np.ceil(B[:, 1] - 0.5), 0, H).astype(int)
        m = np.maximum(j1 - j0, 0)
        if m.sum():
            i = np.repeat(np.arange(len(m)), m)
            row = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m) + j0[i]
            x = A[i, 0] + (row + 0.5 - A[i, 1]) * ((B[:, 0] - A[:, 0]) / np.maximum(B[:, 1] - A[:, 1], 1e-12))[i]
            key = p[i] * H + row
            o = np.lexsort((x, key))
            x, key = x[o], key[o]
            x0 = np.clip(np.ceil(x[0::2] - 0.5), 0, W).astype(int)
            x1 = np.clip(np.ceil(x[1::2] - 0.5), 0, W).astype(int)
            m, key = np.maximum(x1 - x0, 0), key[0::2]
            i = np.repeat(np.arange(len(m)), m)
            col = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m) + x0[i]
            pi, row = (key // H)[i], (key % H)[i]
            z = self.pl[pi, 0] * (col + 0.5) + self.pl[pi, 1] * (row + 0.5) + self.pl[pi, 2]
            at = row * W + col
            np.minimum.at(self.Z, at, z)
            w = z == self.Z[at]
            self.I[at[w]] = pi[w]

    def seen(self, X, eps=EPS):
        """¿Se ve cada punto (columna, fila, profundidad)? Compara con el plano de la cara que tiene delante, justo en ese punto."""
        i, j = np.floor(X[:, 0]).astype(int), np.floor(X[:, 1]).astype(int)
        ins = (i >= 0) & (j >= 0) & (i < self.W) & (j < self.H)
        p = np.where(ins, self.I[np.clip(j, 0, self.H - 1) * self.W + np.clip(i, 0, self.W - 1)], -1)
        z = self.pl[p, 0] * X[:, 0] + self.pl[p, 1] * X[:, 1] + self.pl[p, 2]
        z = np.clip(z, self.zr[p, 0], self.zr[p, 1])
        return ins & ((p < 0) | (z > X[:, 2] - eps))

    def runs(self, A, B, eps=EPS):
        """Trozos visibles de los segmentos A–B del mundo: (nº de segmento, inicio 0..1, fin 0..1), en píxeles ya proyectados."""
        a, b = self.px(A), self.px(B)
        L = np.hypot(*(b - a)[:, :2].T)
        m = np.maximum(np.ceil(np.minimum(L, 4000) / 0.9).astype(int), 1) + 1
        i = np.repeat(np.arange(len(m)), m)
        s = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m)
        t = (s + 0.0) / (m[i] - 1)
        ok = self.seen(a[i] + (b - a)[i] * t[:, None], eps)
        # quita motas: huecos y trozos de menos de 3 muestras (salvo que sean todo el segmento)
        ch = np.r_[True, (i[1:] != i[:-1]) | (ok[1:] != ok[:-1])]
        for fill in (True, False):
            st = np.where(ch)[0]
            ln = np.diff(np.r_[st, len(i)])
            whole = ln >= m[i[st]]
            fix = (ln < 3) & ~whole & (ok[st] != fill)
            ok = np.where(np.repeat(fix, ln), fill, ok)
            ch = np.r_[True, (i[1:] != i[:-1]) | (ok[1:] != ok[:-1])]
        st = np.where(ch)[0]
        en = np.r_[st[1:], len(i)] - 1
        v = ok[st] & (en > st)
        return i[st[v]], t[st[v]], t[en[v]], a, b

    # -------------------------------------------------------------------------------------------- a la página
    def image(self):
        """Fondo con las caras en color suave (paleta de ≤ 256): (ancho, alto, paleta, datos) de arriba abajo."""
        sc = self.sc
        n = sc.pn @ self.cam.T
        lit = np.clip(n @ np.array([-0.30, 0.62, -0.72]), -0.2, 1.0)
        lv = np.round((0.80 + 0.20 * np.clip(lit, 0, 1)) * 25).astype(int)     # 20..25
        sty = {s: i for i, s in enumerate(STYLE)}
        si = np.array([sty[s] for s in self.sc.sty])[sc.pi]
        code = si * 12 + np.minimum(sc.pc, 1) * 6 + (lv - 20)
        pal = [(1.0, 1.0, 1.0)]
        for s in STYLE:
            for q in (0, 1):
                pal += [tuple(v * (20 + g) / 25 for v in STYLE[s][q]) for g in range(6)]
        img = np.where(self.I >= 0, code[self.I] + 1, 0).reshape(self.H, self.W)[::-1].astype(np.uint8)
        return self.W, self.H, bytes(int(round(255 * v)) for c in pal for v in c), img.tobytes()

    def draw(self, cv, border=False):
        x, y, w, h = self.rect
        cv.image(self.image(), x, y, w, h)
        cv.raw("q")
        cv.rect(x, y, w, h, "W n")
        sc = self.sc
        f1, f2 = sc.n1 @ self.cam[2] < 1e-3, sc.n2 @ self.cam[2] < 1e-3
        sil = f1 != f2
        on = (f1 | f2) & ((sc.lt != SIL) | sil)
        idx = np.where(on)[0]
        i, t0, t1, a, b = self.runs(sc.V[sc.la[idx]], sc.V[sc.lb[idx]])
        A, B = a[i] + (b - a)[i] * t0[:, None], a[i] + (b - a)[i] * t1[:, None]
        k = np.array([x, y]) * PT
        A, B = A[:, :2] / self.ppm * PT + k, B[:, :2] / self.ppm * PT + k
        e = idx[i]
        ty = np.where((sc.lt[e] == CURVE) & sil[e], CUT, np.where(sc.lt[e] == SIL, CUT, sc.lt[e]))
        ty = np.where((ty >= FOLD) & (np.sum(sc.n1[e] * sc.n2[e], 1) < 0.85), CUT, ty)       # ya doblado: es una esquina
        si = np.array([list(STYLE).index(s) for s in sc.sty])[sc.li[e]]
        cv.raw("1 J 1 j [] 0 d")
        for s, name in enumerate(STYLE):
            _, _, col, wd = STYLE[name]
            for q in (CURVE, *range(FOLD, FOLD + len(KINDS)), CUT):
                m = (si == s) & (ty == q)
                if not m.any():
                    continue
                if q == CUT:
                    cv.color(col)
                    cv.width(wd)
                elif q == CURVE:
                    cv.color((0.72, 0.76, 0.82))
                    cv.width(0.07)
                else:
                    cv.color(KCOL[KINDS[q - FOLD]] if name in ("one", "new") else (0.6, 0.62, 0.68))
                    cv.width(0.22 if name in ("one", "new") else 0.09)
                S = np.c_[A[m], B[m]]
                cv.raw(" ".join("%.1f %.1f m %.1f %.1f l" % tuple(r) for r in S.tolist()) + " S")
        cv.raw("0 J 0 j Q")
        if border:
            cv.color((0.8, 0.82, 0.85))
            cv.width(0.15)
            cv.rect(x, y, w, h)

    def path(self, cv, P, eps=1.2, hidden=None):
        """Línea del mundo: sólo lo visible (con el trazo ya puesto en cv). hidden = función que prepara el trazo de lo tapado. → (mm visibles, puntos)"""
        P = np.asarray(P, float)
        if len(P) < 2:
            return 0.0, []
        i, t0, t1, a, b = self.runs(P[:-1], P[1:], eps)
        A, B = a[i] + (b - a)[i] * t0[:, None], a[i] + (b - a)[i] * t1[:, None]
        o = np.array(self.rect[:2])
        A, B = A[:, :2] / self.ppm + o, B[:, :2] / self.ppm + o
        ch, cur = [], []
        for p, q in zip(A, B):
            if cur and np.hypot(*(cur[-1] - p)) < 0.15:
                cur.append(q)
            else:
                ch.append(cur)
                cur = [p, q]
        ch = [c for c in ch + [cur] if c]
        if cv is not None:
            for c in ch:
                cv.poly([tuple(v) for v in c])
        return float(np.sum(np.hypot(*(B - A).T))), ch

    def spot(self, item):
        """Mejor sitio para el número de una pieza: el punto visible más metido dentro de ella (mm) y su radio."""
        m = (self.I >= 0) & (self.sc.pi[self.I] == item)
        if not m.any():
            return None
        m = m.reshape(self.H, self.W)
        r, c = np.where(m.any(1))[0], np.where(m.any(0))[0]
        s = m[r[0]:r[-1] + 1, c[0]:c[-1] + 1]
        g = max(1, int(max(s.shape) / 160))
        D = _inside(np.pad(s[::g, ::g], 1))[1:-1, 1:-1]
        j, i = np.unravel_index(np.argmax(D), D.shape)
        return np.array([self.rect[0] + (c[0] + i * g + 0.5) / self.ppm, self.rect[1] + (r[0] + j * g + 0.5) / self.ppm]), D[j, i] * g / self.ppm


def _inside(m):
    """Distancia (celdas) de cada celda de m a la más cercana de fuera. En el navegador no hay scipy (12 MB más): sale lo mismo con numpy."""
    try:
        from scipy import ndimage as ndi
    except ImportError:
        return _inside_np(m)
    return ndi.distance_transform_edt(m)


def _inside_np(m):
    """Lo mismo que distance_transform_edt, exacto: distancia vertical y luego la mejor combinación a lo ancho."""
    n, g = m.shape[0], np.zeros(m.shape, np.int64)
    top = n + m.shape[1]
    g[0] = np.where(m[0], top, 0)
    for j in range(1, n):
        g[j] = np.where(m[j], g[j - 1] + 1, 0)
    for j in range(n - 2, -1, -1):
        g[j] = np.minimum(g[j], g[j + 1] + 1)
    g2 = np.minimum(g, top) ** 2
    D = g2.copy()
    for k in range(1, m.shape[1]):
        if k * k >= D.max():
            break
        D[:, k:] = np.minimum(D[:, k:], g2[:, :-k] + k * k)
        D[:, :-k] = np.minimum(D[:, :-k], g2[:, k:] + k * k)
    return np.sqrt(D.astype(float))


def fit(P, cam, w, h, pad=1.06):
    """Escala y centro para que los puntos P quepan en w × h mm."""
    q = np.asarray(P, float) @ cam.T
    lo, hi = q[:, :2].min(0), q[:, :2].max(0)
    s = np.maximum(hi - lo, 1e-3) * pad
    return min(w / s[0], h / s[1]), (lo + hi) / 2


# ------------------------------------------------------------------------------------------------------------ página
class Canvas(fb._Canvas):
    """El lienzo de los planos más imágenes, etiquetas y flechas."""

    def __init__(self, doc):
        super().__init__()
        self.doc, self.imgs = doc, []

    def image(self, im, x, y, w, h):
        self.doc.append(im)
        self.imgs.append(len(self.doc) - 1)
        self.raw(f"q {w * PT:.3f} 0 0 {h * PT:.3f} {x * PT:.3f} {y * PT:.3f} cm /I{len(self.doc) - 1} Do Q")

    def dash(self, s=""):
        self.raw("[" + " ".join(f"{float(v) * PT:.2f}" for v in s.split()) + "] 0 d")

    def box(self, x, y, w, h, fill, line=None, r=1.4):
        a = np.linspace(0, math.pi / 2, 5)
        P = [(cx + r * math.cos(t + q), cy + r * math.sin(t + q)) for cx, cy, q in ((x + w - r, y + h - r, 0), (x + r, y + h - r, math.pi / 2), (x + r, y + r, math.pi), (x + w - r, y + r, 1.5 * math.pi)) for t in a]
        self.dash()
        if fill:
            self.color(fill, fill=True)
        if line:
            self.color(line)
            self.width(0.2)
        self.poly(P, True, "B" if fill and line else "f" if fill else "S")

    def head(self, tip, d, s, col):
        """Punta de flecha rellena en tip mirando hacia d."""
        d = np.asarray(d, float)
        d = d / max(np.hypot(*d), 1e-9)
        n = np.array([-d[1], d[0]])
        t = np.asarray(tip, float)
        self.color(col, fill=True)
        self.poly([tuple(t), tuple(t - d * s + n * s * 0.45), tuple(t - d * s * 0.7), tuple(t - d * s - n * s * 0.45)], True, "f")

    def arrow(self, P, col, wd=0.45, s=2.4, halo=True, both=False):
        """Flecha por una línea de puntos (mm de papel), con borde blanco para que se lea encima del dibujo."""
        P = [np.asarray(p, float) for p in P]
        back = lambda Q: next((q for q in Q[-2::-1] if np.hypot(*(Q[-1] - q)) > 0.55 * s), Q[0])
        self.dash()
        self.raw("1 J 1 j")
        for w_, c in (((wd + 0.7, (1, 1, 1)),) if halo else ()) + ((wd, col),):
            self.color(c)
            self.width(w_)
            Q = P
            cut = [q for q in P if np.hypot(*(q - P[-1])) > 0.6 * s and (not both or np.hypot(*(q - P[0])) > 0.6 * s)]
            self.poly([tuple(q) for q in (cut if len(cut) > 1 else Q)])
        self.raw("0 J 0 j")
        self.head(P[-1], P[-1] - back(P), s, col)
        if both:
            self.head(P[0], P[0] - back(P[::-1]), s, col)

    def num(self, x, y, s, r=2.3, col=INK, fill=(1, 1, 1)):
        """Número de pieza: círculo, como en los planos."""
        s = str(s)
        self.dash()
        self.color(fill, fill=True)
        self.color(col)
        self.width(0.25)
        self.poly([(x + r * math.cos(t), y + r * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 21)[:-1]], True, "B")
        self.text(x, y, s, r * (1.25 if len(s) < 2 else 1.1 if len(s) < 3 else 0.85), bold=True, rgb=col)

    def letter(self, x, y, s, kind, size=2.6, hollow=False):
        """Letra de una unión: recuadro del color de su pegamento; hueca = queda por detrás en ese dibujo. Devuelve el ancho."""
        col = GLUE.get(kind, GLUE["caliente"])[1]
        w = max(fb._tw(s, size) + 1.6, size + 1.4)
        self.box(x - w / 2, y - size * 0.68, w, size * 1.36, (1, 1, 1) if hollow else col, col if hollow else (1, 1, 1), 0.8)
        self.text(x, y, s, size, bold=True, rgb=col if hollow else (1, 1, 1))
        return w


class Labels:
    """Coloca etiquetas pequeñas cerca de su punto sin pisarse ni salirse del recuadro."""

    def __init__(self, rect):
        self.rect, self.used, self.queue = rect, [], []

    def block(self, x, y, w, h):
        self.used.append((x - w / 2, y - h / 2, x + w / 2, y + h / 2))

    def flush(self, cv):
        """Primero las rayitas y encima los números y letras."""
        for p, X, Y, w, h, _ in self.queue:
            if math.hypot(X - p[0], Y - p[1]) > 0.45 * max(w, h):
                for wd, c in ((0.6, (1, 1, 1)), (0.2, INK)):
                    cv.color(c)
                    cv.width(wd)
                    cv.dash()
                    cv.poly([(X, Y), tuple(p)])
                cv.color(INK, fill=True)
                cv.rect(p[0] - 0.4, p[1] - 0.4, 0.8, 0.8, "f")
        for _, X, Y, _, _, draw in self.queue:
            draw(X, Y)
        self.queue = []

    def place(self, p, w, h):
        X, Y, Wd, Hd = self.rect
        best = None
        for r in (0, 3, 5, 7.5, 10.5, 14, 18):
            for a in ([0] if r == 0 else np.arange(12) * math.pi / 6 + 0.5):
                x, y = p[0] + r * math.cos(a), p[1] + r * math.sin(a)
                x, y = min(max(x, X + w / 2 + 0.4), X + Wd - w / 2 - 0.4), min(max(y, Y + h / 2 + 0.4), Y + Hd - h / 2 - 0.4)
                ov = sum(max(0.0, min(x + w / 2, u[2]) - max(x - w / 2, u[0]) + 0.5) * max(0.0, min(y + h / 2, u[3]) - max(y - h / 2, u[1]) + 0.5) for u in self.used)
                c = ov * 8 + r
                if best is None or c < best[0] - 1e-9:
                    best = (c, x, y)
            if best[0] <= r + 1e-9:
                break
        _, x, y = best
        self.block(x, y, w, h)
        return x, y


def _doc(pages, images, title):
    """PDF 1.4 a mano (como fb._pdf_doc, con imágenes de paleta y su propio título). pages = [(ancho pt, alto pt, Canvas)]."""
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            5: b"<< /Producer (Mech3D - Taller de aviones RC) /Title (" + fb._pdf_str(title) + b") /Creator (mech3d/foam_guide.py) >>"}
    stream = lambda head, data: b"<< " + head + b" /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream"
    nid, ref = 6, []
    for w, h, pal, data in images:
        ref.append(nid)
        objs[nid] = stream(b"/Type /XObject /Subtype /Image /Width %d /Height %d /BitsPerComponent 8 /ColorSpace [/Indexed /DeviceRGB %d <%s>]" % (w, h, len(pal) // 3 - 1, pal.hex().encode()), zlib.compress(data, 4))
        nid += 1
    kids = []
    for w, h, cv in pages:
        objs[nid] = stream(b"", zlib.compress(cv.data(), 5))
        xo = b" ".join(b"/I%d %d 0 R" % (i, ref[i]) for i in cv.imgs)
        objs[nid + 1] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.3f %.3f] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> /XObject << %s >> >> /Contents %d 0 R >>" % (w, h, xo, nid))
        kids.append(nid + 1)
        nid += 2
    objs[2] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kids) + b"] /Count %d >>" % len(kids)
    out, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), {}
    for i in range(1, nid):
        offs[i] = len(out)
        out += b"%d 0 obj\n" % i + objs[i] + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n" % nid + b"0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % offs[i] for i in range(1, nid))
    return bytes(out + b"trailer\n<< /Size %d /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (nid, x))


# ------------------------------------------------------------------------------------------------------------ el avión por pasos
def _mains(part):
    """Dobleces de verdad (con flecha y número), en su orden."""
    return [h for h in sorted(part["hinges"], key=lambda h: h["order"]) if h["kind"] != "hinge" and abs(h["angle"]) >= MAIN]


def _shows(part):
    """¿Se nota en el dibujo la diferencia entre plana y doblada?"""
    if _mains(part):
        return True
    if _bend(part) < 2:
        return False
    A, B = part_geo(part, pose(part, lambda h: 0.0)).V, part_geo(part, pose(part, lambda h: 1.0)).V
    return float(np.max(np.linalg.norm(A - B, axis=1))) > 0.055 * float(np.linalg.norm(np.ptp(A, 0)))


def _bend(part):
    """Curva suave total (grados) de una pieza sin dobleces de verdad."""
    return sum(abs(h["angle"]) for h in part["hinges"] if h["kind"] != "hinge")


class Model:
    """La respuesta de /foam/fold con lo que hace falta para dibujar cada paso."""

    def __init__(self, D):
        self.D, self.t = D, D["t"]
        self.P = {p["id"]: p for p in D["parts"]}
        self.C = {}
        for p in D["parts"]:
            for c in p["copies"]:
                self.C[c["id"]] = {"id": c["id"], "p": p, "M": np.array(c["M"], float).reshape(4, 4), "S": np.array(c["sheet"]["M"], float).reshape(4, 4), "side": c["side"], "body": c.get("body"), "step": c["step"], "explode": np.array(c["explode"], float)}
        self.steps = D["steps"]
        self.J = D["joints"]
        self.close = {}                                               # pieza que se pega abierta → paso en que se cierra
        for s in self.steps:
            for pid in s["folds"]:
                if pid in self.P and all(c["step"] < s["n"] for c in self.P[pid]["copies"]):
                    self.close.setdefault(pid, s["n"])
        self._T, self._G, self._W, self._X = {}, {}, {}, None
        self.seat = {}

    # posturas: "end" doblada · "open" abierta (sólo el intradós) · "half" a medio cerrar
    def T(self, pid, mode):
        if (pid, mode) not in self._T:
            amt = {"end": lambda h: 1.0, "open": lambda h: 1.0 if h["order"] == 3 else 0.0, "half": lambda h: 0.42 if h["order"] == 2 else 1.0}[mode]
            self._T[pid, mode] = pose(self.P[pid], amt)
        return self._T[pid, mode]

    def geo(self, cid, mode="end"):
        k = (cid, mode)
        if k not in self._W:
            c = self.C[cid]
            pid = c["p"]["id"]
            if (pid, mode) not in self._G:
                self._G[pid, mode] = part_geo(c["p"], self.T(pid, mode))
            self._W[k] = self._G[pid, mode].at(c["M"])
        return self._W[k]

    def mode(self, cid, n, after=False):
        k = self.close.get(self.C[cid]["p"]["id"])
        return "end" if k is None or n > k or (after and n == k) else "half" if n == k else "open"

    def extras(self):
        if self._X is None:
            self._X = [(e, mesh_geo(e["mesh"])) for e in self.D["extras"] if e.get("mesh") and e["mesh"]["i"] and e["group"] != "prop"]
        return self._X

    def props(self, k=0.0):
        """Círculos que barren las hélices (el disco entero taparía el morro): [(paso, puntos)]."""
        out = []
        for e in self.D["extras"]:
            if e["group"] == "prop" and e.get("mesh"):
                V = np.array(e["mesh"]["v"], float).reshape(-1, 3)
                a = int(np.argmin(np.ptp(V, 0)))
                c = (V.min(0) + V.max(0)) / 2
                i, j = [q for q in range(3) if q != a]
                t = np.linspace(0, 2 * np.pi, 73)
                P = np.tile(c, (73, 1))
                P[:, i] += np.ptp(V[:, i]) / 2 * np.cos(t)
                P[:, j] += np.ptp(V[:, j]) / 2 * np.sin(t)
                out.append((e["step"], P + np.array(e["explode"], float) * k))
        return out

    def glue(self, e, mode, area=False):
        """Puntos del mundo de una parte de la unión, apenas por fuera de la cara donde va el pegamento, y la normal de esa cara (o None si es un canto)."""
        c = self.C[e["copy"]]
        f = next(f for f in c["p"]["facets"] if f["id"] == e["facet"])
        A = c["M"] @ self.T(c["p"]["id"], mode)[e["facet"]]
        P = np.array(e["pts"], float)
        w = float(np.median(P[:, 2]))
        s = 1 if abs(w - f["w"][1]) < 0.35 else -1 if abs(w - f["w"][0]) < 0.35 else 0
        P[:, 2] += 0.25 * s
        return P @ A[:3, :3].T + A[:3, 3], (A[:3, 2] * s if s else None)

    def pieces(self, j):
        """Todos los trozos de una unión: [(extremo a, extremo b, ¿zona?)]."""
        out = [(j["a"], j["b"], bool(j.get("area")))]
        for m in j.get("more", []):
            out.append(({"copy": j["a"]["copy"], **m["a"]}, {"copy": j["b"]["copy"], **m["b"]}, bool(m.get("area"))))
        return out

    def label(self, c):
        """Nombre escrito en el plano sobre esa copia: el de espejo si en la plancha está en espejo."""
        return c["p"]["name_mirror"] if np.linalg.det(c["S"][:3, :3]) < 0 else c["p"]["name"]


def base_name(p):
    """Nombre sin el lado: las dos copias llevan el mismo número."""
    return re.sub(r"\s*\(?\b(derech|izquierd)[oa]\b\)?", "", p["name"]) if p["name"] != p["name_mirror"] else p["name"]


def threads(s):
    """¿En este paso se enhebra un lateral por la punta del ala?"""
    return bool(re.search(r"nh[eé]bra", s["text"]))


def _union(ids, pairs):
    U = {i: i for i in ids}

    def find(i):
        while U[i] != i:
            U[i] = U[U[i]]
            i = U[i]
        return i
    for a, b in pairs:
        if a in U and b in U:
            U[find(a)] = find(b)
    out = {}
    for i in ids:
        out.setdefault(find(i), []).append(i)
    return list(out.values())


def _lohi(P):
    P = np.asarray(P, float)
    return P.min(0), P.max(0)


def _gap(a, b):
    """Distancia entre dos cajas (lo, hi)."""
    return float(np.linalg.norm(np.maximum(0, np.maximum(a[0] - b[1], b[0] - a[1]))))


class StepScene:
    """Qué se ve en un paso, qué se aparta para enseñar el pegamento y hacia dónde entra."""

    def __init__(self, md, s):
        self.md, self.s, n = md, s, s["n"]
        C = md.C
        self.new = [i for i in s["copies"] if not C[i]["p"]["aux"]]
        self.aux = [i for i in s["copies"] if C[i]["p"]["aux"]]
        self.closing = [i for i in C if md.close.get(C[i]["p"]["id"]) == n]
        self.J = [j for j in md.J if j["step"] == n and j["kind"] != "bisagra"]
        old = [i for i in C if C[i]["step"] < n and not C[i]["p"]["aux"]]
        box = {i: _lohi(md.geo(i, md.mode(i, n)).V) for i in old + self.new + self.aux}
        pairs = [(j["a"]["copy"], j["b"]["copy"]) for j in md.J if j["step"] < n]
        joined = {i for p in pairs if p[0] != p[1] for i in p}
        seat = {q["n"] for q in md.steps if not q["copies"] and not q["folds"] and q["n"] >= n}
        seat = {frozenset((C[j["a"]["copy"]]["p"]["id"], C[j["b"]["copy"]]["p"]["id"])) for j in md.J if j["step"] in seat}     # se juntarán en «… en su sitio»
        body = lambda c: {"wing" if C[i]["p"]["group"] in ("wing", "spar", "rib") else "body" if C[i]["p"]["group"] in ("fuselage", "former", "hatch") else "" for i in c}
        building = any(C[i]["p"]["group"] in ("fuselage", "former", "hatch") for q in md.steps if q["n"] >= n for i in q["copies"])
        strange = lambda a, b: building and {"wing", "body"} <= body(a) | body(b) and not any({"wing", "body"} <= body(c) for c in (a, b))     # el fuselaje se arma aparte del ala
        apart = lambda i, c: strange([i], c) or any(frozenset((C[i]["p"]["id"], C[k]["p"]["id"])) in seat for k in c)
        first = {i: c for c in _union(old, pairs) for i in c}
        for i in old:                                                 # sin unión todavía: va con lo más cercano
            if i not in joined:
                near = [(_gap(box[i], box[k]), float(np.prod(box[k][1] - box[k][0] + 5)), k) for k in old if k != i and C[k]["step"] <= C[i]["step"] and not apart(i, first[k])]
                if near and min(near)[0] < 8:
                    pairs.append((i, min(near)[2]))
        comps = _union(old, pairs)
        later = [(j["a"]["copy"], j["b"]["copy"]) for j in md.J if j["step"] >= n]

        def linked(a, b):                                             # ¿se van a pegar en un paso que aún no llegó?
            return any(p in a and q in b or q in a and p in b for p, q in later)

        def near_to(a, b, tol):
            return min(_gap(box[i], box[k]) for i in a for k in b) < tol
        q = 0
        while q < len(comps):                                         # se tocan y nunca llevan unión (montantes, patas): van juntos
            k = next((k for k in range(q + 1, len(comps)) if near_to(comps[q], comps[k], 3) and not linked(set(comps[q]), set(comps[k])) and not strange(comps[q], comps[k])), None)
            if k is None:
                q += 1
            else:
                comps[q] = comps[q] + comps.pop(k)
                q = 0
        touch = {j[k]["copy"] for j in self.J for k in "ab"} | set(self.closing)
        mine = [c for c in comps if set(c) & touch]
        loose = [i for i in self.new if i not in touch]
        for i in loose:
            near = [(min(_gap(box[i], box[k]) for k in c), len(c), q) for q, c in enumerate(comps) if not apart(i, c)]
            if near and min(near)[0] < 8 and comps[min(near)[2]] not in mine:
                mine.append(comps[min(near)[2]])
        if self.new and not mine:
            mine = [c for c in comps if near_to(self.new, c, 3) and not linked(set(self.new), set(c)) and not strange(self.new, c)]
        self.thread = threads(s)
        if self.thread and self.new:                                  # el lateral entra por la punta del ala: que se vea el ala
            lo, hi = np.min([box[i][0] for i in self.new], 0), np.max([box[i][1] for i in self.new], 0)
            for c in comps:
                if c not in mine and any(C[i]["p"]["group"] == "wing" and _gap((lo, hi), box[i]) < 1 for i in c):
                    mine.append(c)
        if not self.new and not self.closing and not self.J:          # último paso: todo el avión
            mine = comps
        self.tubes = [e for e in md.D["extras"] if e.get("whole") and e["step"] == n] if s.get("whole") else []      # dos cuerpos: los tubos entran en una mitad del ala
        if self.tubes:
            mine = [c for c in comps if self.tubes[0]["with"] in c]
        self.comps = sorted(mine, key=lambda c: -sum(float(np.prod(np.sort(box[i][1] - box[i][0])[1:])) for i in c))
        self.old = [i for c in self.comps for i in c]
        self.box = box
        self._moves()
        self._focus()

    def _normal(self, j, r, m):
        """Hacia dónde se separa m de r según la cara donde va el pegamento (None = canto con canto)."""
        best = None
        for a, b, _ in self.md.pieces(j):
            ln = float(np.sum(np.linalg.norm(np.diff(np.array(a["pts"], float), axis=0), axis=1)))
            er, em = (a, b) if a["copy"] == r else (b, a)
            nr = self.md.glue(er, self.md.mode(r, self.s["n"]))[1]
            nm = self.md.glue(em, self.md.mode(m, self.s["n"]))[1]
            v = nr if nr is not None else -nm if nm is not None else None
            if v is not None and (best is None or ln > best[0]):
                best = (ln, v)
        return None if best is None else best[1]

    def _moves(self):
        md, s, C, n = self.md, self.s, self.md.C, self.s["n"]
        allb = [self.box[i] for i in self.new or self.old] or [(np.zeros(3), np.ones(3))]
        lo, hi = np.min([b[0] for b in allb], 0), np.max([b[1] for b in allb], 0)
        small = np.median([np.linalg.norm(b[1] - b[0]) for b in allb])
        d = float(np.clip(0.30 * small, 26, 110))
        D = {i: np.zeros(3) for i in self.old + self.new + self.aux}
        self.how = {}                                                 # copia → vector unitario por el que se aparta
        if self.closing or not self.new and not self.J:
            self.disp, self.d = D, d
            self.how = {e["id"]: np.array([0.0, -1.0, 0.0]) for e in self.tubes}
            return
        J = [j for j in self.J if j["a"]["copy"] != j["b"]["copy"]]
        # subconjuntos que se juntan en este paso
        base = 0
        if len(self.comps) > 1 and not self.thread:
            comp = {i: k for k, c in enumerate(self.comps) for i in c}
            fus = [k for k, c in enumerate(self.comps) if any(C[i]["p"]["group"] in ("fuselage", "former") for i in c)]
            base = fus[0] if fus else 0
            cb = [(np.min([self.box[i][0] for i in c], 0), np.max([self.box[i][1] for i in c], 0)) for c in self.comps]
            mid = [(a + b) / 2 for a, b in cb]
            sd = [{C[i]["side"] for i in c} for c in self.comps]
            dd = float(np.clip(0.10 * np.linalg.norm(cb[base][1] - cb[base][0]), 40, 130))
            for k, c in enumerate(self.comps):
                direct = [j for j in J if {comp.get(j["a"]["copy"]), comp.get(j["b"]["copy"])} == {k, base}] if k != base else []
                v = None
                if len(self.comps) == 2 and sd[0] | sd[1] == {"R", "L"} and len(sd[0]) == len(sd[1]) == 1:
                    v = np.array([0, 1.0 if sd[k] == {"R"} else -1.0, 0]) * 0.5
                elif k != base and any(C[i]["p"]["group"] == "wing" for i in c) and fus:
                    P = [md.glue(e, "end")[0].mean(0) for j in direct for e in (j["a"], j["b"])]
                    z = np.mean([p[2] for p in P]) if P else mid[k][2]
                    x = np.mean([p[0] for p in P]) if P else mid[k][0]
                    L = [self.box[i] for i in self.comps[base] if self.box[i][0][0] <= x <= self.box[i][1][0]] or [cb[base]]
                    a, b = min(q[0][2] for q in L), max(q[1][2] for q in L)
                    q = (z - a) / max(b - a, 1)
                    v = np.array([0, 0, 1.0]) if q > 0.62 else np.array([0, 0, -1.0]) if q < 0.38 else None
                elif k in fus and any(C[i].get("body") for i in c):       # dos cuerpos: los dos quietos, y el ala baja sobre ellos
                    v = None
                elif k != base:
                    e = mid[k] - mid[base]
                    a = int(np.argmax(np.abs(e) / np.maximum(cb[base][1] - cb[base][0] + cb[k][1] - cb[k][0], 1)))
                    v = np.eye(3)[a] * np.sign(e[a])
                if v is not None:
                    for i in c:
                        D[i] = v * dd
                        self.how[i] = v / np.linalg.norm(v)
        # piezas nuevas
        dr = np.array(s["dir"], float)
        both = any(C[i]["side"] != "L" for i in s["copies"])
        done = set(self.old)
        left = list(self.new)
        order = sorted(J, key=lambda j: -j["len_mm"])
        first = []
        for i in left:
            L = [j for j in order if {j["a"]["copy"], j["b"]["copy"]} - {i} <= set(self.old) and i in (j["a"]["copy"], j["b"]["copy"])]
            if L or (self.thread and self.old):
                v = dr * (1, -1, 1) if both and C[i]["side"] == "L" and abs(dr[1]) > 0.3 else dr
                if L:
                    near = [q for q in L if q["kind"] != "encaje"] or L
                    r = next(q for q in (near[0]["a"]["copy"], near[0]["b"]["copy"]) if q != i)
                    big = max((q["len_mm"] for q in order if i in (q["a"]["copy"], q["b"]["copy"]) and q["kind"] != "encaje"), default=0)
                    for q in near:                                    # entraría atravesando la pieza que la recibe: al revés
                        m = self._normal(q, next(z for z in (q["a"]["copy"], q["b"]["copy"]) if z != i), i)
                        if m is not None and v @ m < -0.3 and q["len_mm"] >= 0.7 * big:
                            v = m
                            break
                    D[i] = D[r] * (1 if self.comps else 0)
                D[i] = D[i] + v * d
                self.how[i] = v
                first.append(i)
        done |= set(first)
        left = [i for i in left if i not in done]
        size = lambda i: float(np.prod(np.sort(self.box[i][1] - self.box[i][0])[1:]))
        while left:
            L = [(j, a, b) for j in order for a, b in ((j["a"]["copy"], j["b"]["copy"]), (j["b"]["copy"], j["a"]["copy"])) if a in done and b in left and a in self.new]
            if not L:
                i = max(left, key=size)                               # la más grande del grupo se queda quieta
                if not any(i in (j["a"]["copy"], j["b"]["copy"]) for j in order) and self.old:
                    v = dr * (1, -1, 1) if both and C[i]["side"] == "L" and abs(dr[1]) > 0.3 else dr
                    D[i], self.how[i] = v * d, v
                done.add(i)
                left.remove(i)
                continue
            j, a, b = L[0]
            v = self._normal(j, a, b)
            if v is None:
                e = C[b]["explode"] - C[a]["explode"]
                if np.linalg.norm(e) < 5:
                    e = (self.box[b][0] + self.box[b][1] - self.box[a][0] - self.box[a][1]) / 2
                    e = np.eye(3)[int(np.argmax(np.abs(e)))] * np.sign(e[int(np.argmax(np.abs(e)))])
                v = e / max(np.linalg.norm(e), 1e-9)
            D[b] = D[a] + v * d * 0.8
            if self.how.get(b) is None:
                self.how[b] = v
            done.add(b)
            left.remove(b)
        self.disp, self.d = D, d

    def _focus(self):
        """Qué copias mandan en el encuadre: si todo es igual a los dos lados, sólo el derecho."""
        C = self.md.C
        act = self.new or self.closing
        R, L = [i for i in act if C[i]["side"] == "R"], [i for i in act if C[i]["side"] == "L"]
        self.right = bool(R) and len(R) == len(L)
        self.act = [i for i in act if C[i]["side"] != "L"] if self.right else act
        self.JF = [j for j in self.J if not (self.right and any(C[j[k]["copy"]]["side"] == "L" for k in "ab"))]
        show = self.old + self.new
        if self.right:
            show = [i for i in show if C[i]["side"] != "L"]
        if self.aux and show:                                         # una plantilla sólo se dibuja si está en su sitio
            lo, hi = np.min([self.box[i][0] for i in show], 0), np.max([self.box[i][1] for i in show], 0)
            show += [i for i in self.aux if (self.box[i][0] >= lo - 5).all() and (self.box[i][1] <= hi + 5).all() and not (self.right and C[i]["side"] == "L")]
        self.show = show

    def items(self, after=False):
        md, n = self.md, self.s["n"]
        hot = set(self.new) | set(self.closing) | set(self.aux)
        ids = (self.old + self.new) if after else self.show
        out = []
        for i in ids:
            g = md.geo(i, md.mode(i, n, after))
            if not after and np.any(self.disp[i]):
                g = g.off(self.disp[i])
            out.append((g, "new" if i in hot else "old", i))
        if ids:
            lo, hi = np.min([self.box[i][0] for i in ids], 0), np.max([self.box[i][1] for i in ids], 0)
            last = not self.new and not self.closing and not self.J and not self.tubes
            for e, g in md.extras():
                if e.get("whole") and e["with"] not in ids:           # los tubos del ala van con ella: no salen solos en los pasos del fuselaje
                    continue
                if e.get("whole") and not after:
                    g = g.off(self.disp.get(e["with"], np.zeros(3)))
                if e in self.tubes:
                    g = g.off(np.array([0.0, -0.32 * float(np.ptp(g.V[:, 1])), 0.0]))
                m = md.mode(e["with"], n, after) if e.get("on") and e.get("with") in md.C else "end"
                if m != "end":                                        # varilla de la cara de arriba con el ala aún abierta: va con esa cara
                    c = md.C[e["with"]]
                    A, B = (np.asarray(c["M"], float).reshape(4, 4) @ md.T(c["p"]["id"], k)[e["on"]] for k in ("end", m))
                    g = g.at(B @ np.linalg.inv(A))
                a, b = _lohi(g.V)
                if e["step"] <= n and (last or e["step"] == n or _gap((a, b), (lo, hi)) < 1) and (last or _gap((a, b), (lo, hi)) < 40) and not (not after and self.right and a[1] + b[1] < -20):
                    out.append((g, "xnew" if e["step"] == n else "extra", e["id"]))
        return out


# ------------------------------------------------------------------------------------------------------------ la guía
def fold_arrow(part, h, f0, f1, amt, n=22, r=None, at=0.5, scale=0.0):
    """Arco (puntos en el plano de la pieza) que sigue un punto de la cara que gira del pliegue h entre las fracciones f0 y f1, con los demás
    pliegues a amt. Es el giro de verdad (la misma matriz), así que la flecha no puede ir al revés."""
    T = pose(part, amt)
    p, q = np.array(h["p"], float), np.array(h["q"], float)
    d = (q - p) / max(np.hypot(*(q - p)), 1e-9)
    kids, todo = [h["b"]], [h["b"]]
    while todo:
        k = todo.pop()
        for g in part["hinges"]:
            if g["a"] == k:
                kids.append(g["b"])
                todo.append(g["b"])
    f = {f["id"]: f for f in part["facets"]}
    m = np.array([-d[1], d[0]])
    B = np.array(f[h["b"]]["outline"], float)
    if np.sum((B - p) @ m) < 0:
        m = -m
    far = float(max(np.max((np.array(f[k]["outline"], float) - p) @ m) for k in kids))
    if len(kids) > 1 and f[h["b"]]["w"][1] - f[h["b"]]["w"][0] > 1:   # una caja: que la flecha no salga de la cara que gira
        far = min(far, 1.6 * float(np.max((B - p) @ m)))
    r = r or (max(min(0.5 * far, 24 / scale), 8 / scale) if scale else 0.5 * far)      # (scale: mm de papel por mm; que la flecha se vea)
    c = p + (q - p) * at
    X = np.array([*(c + m * r), h["w"], 1.0])
    return np.array([(T[h["a"]] @ turn(h, g) @ X)[:3] for g in np.linspace(f0, f1, n)]), r


# lo que un principiante no tiene por qué saber: (la palabra que lo hace falta en alguna pieza, "" = siempre; explicación)
WORDS = (("", "Cara de abajo (intradós) y cara de arriba (extradós): las dos caras del ala."),
         ("", "Borde de ataque: el canto de delante del ala. Borde de fuga: el de atrás."),
         ("", "Bisel: corte en diagonal, a 45°, en el borde de la espuma."),
         ("larguero", "Larguero: la viga que va por dentro del ala, de punta a punta, para que no se doble."),
         ("costilla", "Costilla: pared pequeña que da la forma al ala por dentro."),
         ("cuaderna", "Cuaderna: pared que va cruzada dentro del fuselaje."),
         ("cortafuegos", "Cortafuegos: la pared donde se atornilla el motor."),
         ("", "Cuernos (horns): las palanquitas pegadas a los mandos, donde se engancha la varilla del servo."))


class Guide:
    def __init__(self, D, name="", page="A4", materials=(), paper=True):
        self.md, self.name, self.materials = Model(D), name or "Avión", list(materials)
        self.paper = paper
        self.page = page if page in ("A4", "Letter") else "A4"
        self.PW, self.PH = fb.PAGES[self.page]
        self.X, self.W = 12.0, self.PW - 24.0
        self.images, self.pages, self.cv, self.y, self.head = [], [], None, 0.0, ""
        self.hinge_at = None
        self.figs = []                                                # (paso, escena, vista): para las pruebas

    # ---------------------------------------------------------------- papel
    def new_page(self, head=""):
        self.cv = Canvas(self.images)
        self.pages.append(self.cv)
        self.y = self.PH - 12
        if head:
            self.cv.text(self.X, self.y, fb._trunc(head, 3.0, self.W), 3.0, 0, "l", rgb=GREY)
            self.y -= 7

    def need(self, h, head=None):
        if self.y - h < 13:
            self.new_page(self.head if head is None else head)
            return True
        return False

    def title(self, s, size=5.0):
        self.cv.text(self.X, self.y - size * 0.4, s, size, 0, "l", bold=True)
        self.y -= size + 2.5

    def para(self, s, size=3.2, x=None, w=None, bold=False, rgb=INK, lead=1.42):
        x, w = self.X if x is None else x, w or self.W
        for ln in fb._wrap(s, size, w):
            self.cv.text(x, self.y - size * 0.5, ln, size, 0, "l", bold=bold, rgb=rgb)
            self.y -= size * lead

    # ---------------------------------------------------------------- dibujos
    def glue(self, vw, S):
        """Líneas y zonas de pegamento de la escena S en las dos piezas; letras. Devuelve los sitios de las letras."""
        md, cv, n = self.md, self.cv, S.s["n"]
        spots = {}
        x, y, w, h = vw.rect
        cv.raw("q")
        cv.rect(x, y, w, h, "W n")
        for j in S.JF:
            col, dash = GLUE.get(j["kind"], GLUE["caliente"])[1:3]
            for k in "ab":
                tot = seen = 0.0
                best = None
                back = []
                for a, b, area in md.pieces(j):
                    e = a if k == "a" else b
                    i = e["copy"]
                    P = md.glue(e, md.mode(i, n))[0] + S.disp.get(i, 0)
                    q = vw.mm(P)
                    L = float(np.sum(np.hypot(*np.diff(q, axis=0).T)))
                    tot += L
                    back.append((L, q))
                    if area:                                          # zona: borde fino y rayado
                        for X in _hatch3(P, max(9.0, 2.0 / vw.k)):
                            cv.color(col)
                            cv.width(0.22)
                            cv.dash()
                            vw.path(cv, X)
                    for wd, c in ((1.25, (1, 1, 1)), (0.8, col)) if not area else ((0.45, col),):
                        cv.color(c)
                        cv.width(wd)
                        cv.dash(dash if c is col else "")
                        ln, ch = vw.path(cv, P)
                    seen += ln
                    for c in ch:
                        cl = float(sum(np.hypot(*(np.subtract(c[m + 1], c[m]))) for m in range(len(c) - 1)))
                        if best is None or cl > best[0]:
                            best = (cl, _mid(c))
                spots.setdefault((j["letter"], j["kind"]), []).append({"side": k, "seen": seen, "tot": tot, "p": best[1] if best else None, "back": _mid(max(back, key=lambda q: q[0])[1])})
        cv.dash()
        cv.raw("Q")
        return spots

    def scene(self, S, rect):
        """Dibujo grande del paso: piezas nuevas apartadas, pegamento en las dos, flechas de entrada, números y letras."""
        md, cv = self.md, self.cv
        x, y, w, h = rect
        items = S.items()
        if not items:
            return
        sc = Scene(items)
        G = {i: g for g, _, i in items}
        F = [G[i].V for i in S.act if i in G]
        F += [G[i].V - S.disp[i] for i in S.act if i in G]
        glue = [md.glue(e, md.mode(e["copy"], S.s["n"]))[0] + S.disp.get(e["copy"], 0) for j in S.JF for a, b, _ in md.pieces(j) for e in (a, b)]
        if not S.act and glue:                                        # se juntan dos conjuntos: alrededor de la unión
            lo, hi = _lohi(np.vstack(glue))
            m = 70 + 0.25 * float(np.max(hi - lo))
            F = [np.array([[a, b, c] for a in (lo[0] - m, hi[0] + m) for b in (lo[1] - m, hi[1] + m) for c in (lo[2] - 0.6 * m, hi[2] + 0.6 * m)])]
        if not F:
            F = [sc.V]
        F = np.vstack(F + glue)
        sz = np.linalg.norm(np.ptp(F, 0))
        full = np.linalg.norm(np.ptp(sc.V, 0))
        pad = 1.12 if S.act else 1.02
        if sz < 0.28 * full:
            pad *= min(0.28 * full / sz, 2.2)
        best = None
        for az, el, pr in ((140, 26, 0.16), (220, 26, 0.12), (40, 26, 0.08), (-40, 26, 0.08), (140, -24, 0.0), (220, -24, 0.0), (165, 40, 0.0)):
            cam = camera(az, el)
            k, c = fit(F, cam, w - 6, h - 6, pad)
            sco = pr
            if glue:
                v = View(sc, cam, (0, 0, w, h), k, c, 1.6)
                tot = see = 0.0
                for P in glue:
                    q = v.px(P)
                    L = np.hypot(*np.diff(q, axis=0)[:, :2].T)
                    tot += np.linalg.norm(np.diff(P, axis=0), axis=1).sum() * v.k * v.ppm
                    ok = v.seen((q[1:] + q[:-1]) / 2, 1.2) & v.seen(q[1:], 1.2)
                    see += L[ok].sum()
                sco += see / max(tot, 1e-6)
            mv = [S.how[i] for i in S.act if i in S.how] or list(S.how.values())
            if mv:
                sco += 0.35 * float(np.mean([np.hypot(*(cam[:2] @ m)) for m in mv]))
            if best is None or sco > best[0]:
                best = (sco, cam, k, c)
        _, cam, k, c = best
        vw = View(sc, cam, rect, k, c)
        self.figs.append((S.s["n"], S, vw))
        vw.draw(cv, border=True)
        if not S.act and not S.J and not S.tubes:
            self.props(vw)
        spots = self.glue(vw, S)
        lab = Labels((x + 0.5, y + 0.5, w - 1, h - 1))
        # flechas: por dónde entra cada pieza (una por dirección y zona)
        ar = []
        who = [i for i in S.act if i in S.how and i in G] or [i for i in S.how if i in G]
        for i in sorted(who, key=lambda i: -float(np.linalg.norm(np.ptp(G[i].V, 0)))):
            v = S.how[i]
            a = vw.mm((G[i].V.min(0) + G[i].V.max(0)) / 2)[0]
            e = vw.mm([[0, 0, 0], -v * S.d])
            e = e[1] - e[0]
            L = np.hypot(*e)
            if L < 2.5 or any(np.hypot(*(a - q)) < 24 and np.dot(e, z) > 0.8 * np.hypot(*z) * L for q, z in ar) or len(ar) >= 4 or (not S.act and ar):
                continue
            if not (x + 3 < a[0] < x + w - 3 and y + 3 < a[1] < y + h - 3):
                continue
            e = e / L * min(max(L, 8.0), 17.0)
            ar.append((a, e))
        nums = {}
        for k_, (g, st, i) in enumerate(items):
            if st == "new" and i in md.C:
                q = vw.spot(k_)
                num = md.C[i]["p"]["num"]
                if q is not None and (num not in nums or q[1] > nums[num][1]):
                    nums[num] = q
        for a, e in ar:
            P = [a - e * 0.5, a + e * 0.5]
            for t in np.linspace(0, 1, 5):
                lab.block(*(P[0] + (P[1] - P[0]) * t), 3, 3)
            cv.arrow(P, BLUE, 1.1, 4.2)
        for num, (p, _) in sorted(nums.items(), key=lambda q: q[1][1]):
            self.tag(lab, p, lambda X, Y, num=num: cv.num(X, Y, num, 2.4), 5.2, 5.2)
        self.letters(lab, spots, vw)
        lab.flush(cv)
        return vw

    def props(self, vw, k=0.0, n=10 ** 6):
        self.cv.raw("q")
        self.cv.rect(*vw.rect, "W n")
        for st, P in self.md.props(k):
            if st <= n:
                self.cv.color(BLUE)
                self.cv.width(0.25)
                self.cv.dash("1.6 1.1")
                vw.path(self.cv, P)
        self.cv.dash()
        self.cv.raw("Q")

    def tag(self, lab, p, draw, w, h):
        X, Y = lab.place(p, w, h)
        lab.queue.append((p, X, Y, w, h, draw))

    def letters(self, lab, spots, vw):
        cv = self.cv
        x, y, w, h = vw.rect
        inside = lambda p: p is not None and x + 1 < p[0] < x + w - 1 and y + 1 < p[1] < y + h - 1
        for (L, kind), S in spots.items():
            put = []
            for side in "ab":
                q = [s for s in S if s["side"] == side and inside(s["p"]) and s["seen"] > 1.2]
                if q:
                    p = max(q, key=lambda s: s["seen"])["p"]
                    if all(np.hypot(*np.subtract(p, o)) > 7 for o in put):
                        put.append(p)
            hollow = not put
            if hollow:                                                # tapado en este dibujo: letra hueca donde está, por detrás
                q = [s for s in S if inside(s["back"])]
                put = [max(q, key=lambda s: s["tot"])["back"]] if q else []
            wd = fb._tw(L, 2.6) + 2.2
            for p in put:
                self.tag(lab, p, lambda X, Y, L=L, kind=kind, hollow=hollow: cv.letter(X, Y, L, kind, 2.6, hollow), max(wd, 4.4), 4.0)

    def result(self, S, rect):
        """Dibujo pequeño: cómo queda al terminar el paso."""
        items = S.items(after=True)
        if not items:
            return
        x, y, w, h = rect
        sc = Scene(items)
        hot = np.array([q[1] in ("new", "xnew") for q in items])
        best = None
        for el in (24, -24) if hot.any() else (24,):
            cam = camera(140, el)
            k, c = fit(sc.V, cam, w - 2, h - 2)
            vw = View(sc, cam, rect, k, c, 1.5)
            a = float(np.mean(hot[sc.pi[vw.I[vw.I >= 0]]])) if (vw.I >= 0).any() else 0.0
            if best is None or a > 4 * best[0] + 0.01:
                best = (a, cam, k, c)
        vw = View(sc, best[1], rect, *best[2:])
        vw.draw(self.cv)
        return vw

    # ---------------------------------------------------------------- una pieza que se dobla
    def solo(self, part, mirror):
        """Matriz del plano de la pieza al papel: en espejo si esa copia sale en espejo, y con los pliegues a lo ancho."""
        F = np.diag([1.0, -1.0 if mirror else 1.0, 1.0, 1.0])
        H = _mains(part) or [h for h in part["hinges"] if h["kind"] != "hinge"]
        a = 0.0
        if H:
            h = max(H, key=lambda h: np.hypot(*np.subtract(h["q"], h["p"])))
            d = F[:2, :2] @ np.subtract(h["q"], h["p"])
            a = -math.atan2(d[1], d[0])
            a = (a + math.pi / 2) % math.pi - math.pi / 2
        R = np.eye(4)
        R[:2, :2] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]
        return R @ F

    def strips(self, vw, part, T, M):
        """Rayado de lo que se quita (tiras de espuma, papel)."""
        cv = self.cv
        w1 = max(f["w"][1] for f in part["facets"])
        for s in part["strips"]:
            Q = np.array(s["outline"], float)
            h = next((h for h in part["hinges"] if h["id"] == s["hinge"]), None)
            f = next((f for f in part["facets"] if h and f["id"] in (h["a"], h["b"]) and f["w"][1] - f["w"][0] < 1), None)
            A = M @ (T[f["id"]] if f else T[part["root"]])
            P = np.c_[Q, np.full(len(Q), f["w"][1] + 0.1 if f else w1 + 0.1)] @ A[:3, :3].T + A[:3, 3]
            cv.color(fb.COLORS["remove"])
            cv.width(0.16)
            cv.dash()
            for X in _hatch3(P, max(4.0, 1.3 / vw.k)):
                vw.path(cv, X)

    def fold_block(self, pid, copies, title, h3=47.0):
        """Pieza plana → a medio doblar → doblada, con flechas, ángulos y la plancha vista de canto."""
        md, cv = self.md, self.cv
        part = md.P[pid]
        mirror = np.linalg.det(copies[0]["S"][:3, :3]) < 0
        M = self.solo(part, mirror)
        main = _mains(part)
        whole, end = part, False
        if main:
            X = np.vstack([np.c_[np.array(f["outline"], float), np.zeros((len(f["outline"]), 2)) + (0, 1)] for f in part["facets"]]) @ M.T
            L, wd = np.ptp(X[:, 0]), np.ptp(X[:, 1])
            if L > 3.6 * wd:
                part, end = crop(part, M, X[:, 0].max() - 2.6 * wd), True
                main = _mains(part)
        gap, wp = 4.0, (self.W - 8.0) / 3
        T = [pose(part, lambda h, f=f: f) for f in (0.0, 0.5, 1.0)]
        G = [part_geo(part, t).at(M) for t in T]
        best = None
        for az in (-55,) if end else (-55, -125, -22, -158):
            for el in (34,):
                cam = camera(az, el)
                q = [g.V @ cam.T for g in G]
                k = min(min((wp - 7) / np.ptp(v[:, 0]), (h3 - 7) / np.ptp(v[:, 1])) for v in q)
                vis = 0.0
                if main:
                    v = View(Scene([(G[1], "one", 0)]), cam, (0, 0, wp, h3), k, (q[1][:, :2].min(0) + q[1][:, :2].max(0)) / 2, 1.2)
                    vis = float(np.mean([np.mean(v.seen(v.px(fold_arrow(part, h, 0.5, 1.0, lambda _: 0.5, 6, scale=k)[0] @ M[:3, :3].T), 1.0)) for h in main]))
                sco = math.log(k) + 0.25 * vis + (0.12 if az in (-55, -125) else 0.0)       # que se vea grande, y las flechas a la vista
                if best is None or sco > best[0] + 0.02:
                    best = (sco, cam, k)
        _, cam, k = best
        top = self.y
        cv.num(self.X + 2.6, top - 2.6, part["num"], 2.6)
        cv.text(self.X + 7, top - 2.6, fb._trunc(title, 3.5, self.W - 8), 3.5, 0, "l", bold=True)
        top -= 6.6
        heads = ("1. Plana, cara del corte arriba", "2. A medio doblar", "3. Doblada") if main else ("1. Plana", "2. Curvándola", "3. Con su curva")
        lab_n = {h["id"]: i + 1 for i, h in enumerate(main)}
        for n in range(3):
            x = self.X + n * (wp + gap)
            rect = (x, top - h3, wp, h3)
            q = G[n].V @ cam.T
            vw = View(Scene([(G[n], "one", pid)]), cam, rect, k, (q[:, :2].min(0) + q[:, :2].max(0)) / 2 + np.array([0, 2.0 / k]))
            vw.draw(cv, border=True)
            cv.box(x + 0.8, top - 4.6, fb._tw(heads[n], 2.7) + 2.4, 4.0, (1, 1, 1))
            cv.text(x + 2, top - 2.6, heads[n], 2.7, 0, "l", bold=True, rgb=SOFT)
            if end:
                cv.text(x + wp - 1.5, top - h3 + 2.4, "sólo un extremo", 2.3, 0, "r", rgb=GREY)
            if n == 0:
                self.strips(vw, part, T[0], M)
            lab = Labels((x + 0.5, top - h3 + 0.5, wp - 1, h3 - 5.5))
            for m, h in enumerate(main):
                at = 0.5 if len(main) == 1 else 0.25 + 0.5 * m / (len(main) - 1)
                if n < 2:
                    f = n * 0.5
                    P, _ = fold_arrow(part, h, f, min(f + 0.8, 1.0), lambda _, f=f: f, at=at, scale=k)
                    P = vw.mm(P @ M[:3, :3].T)
                    if np.sum(np.hypot(*np.diff(P, axis=0).T)) > 3:
                        cv.arrow(P, KCOL[h["kind"]] if h["kind"] != "curve" else BLUE, 0.6, 2.8)
                    for p in P[::3]:
                        lab.block(*p, 2.2, 2.2)
                    p = P[len(P) // 2]
                else:
                    A = T[2][h["a"]]
                    c = np.array(h["p"], float) * (1 - at) + np.array(h["q"], float) * at
                    p = vw.mm((A[:3, :3] @ [*c, h["w"]] + A[:3, 3]) @ M[:3, :3].T)[0]
                s = f"{lab_n[h['id']]} · {abs(h['angle']):.0f}°"
                wd = fb._tw(s, 2.7) + 2.2

                def put(X, Y, s=s, wd=wd, h=h):
                    c = KCOL[h["kind"]] if h["kind"] != "curve" else BLUE
                    cv.box(X - wd / 2, Y - 2.0, wd, 4.0, (1, 1, 1), c, 1.0)
                    cv.text(X, Y, s, 2.7, bold=True, rgb=c)
                self.tag(lab, p, put, wd, 4.0)
            lab.flush(cv)
            if not main and n < 2:                                    # curva suave: una flecha en el borde más alejado
                E = [h for h in part["hinges"] if h["kind"] != "hinge" and abs(h["angle"]) > 0.3]
                X0 = G[2].V
                i = int(np.argmax(np.linalg.norm(G[2].V - G[0].V, axis=1))) if E else 0
                P = np.array([(G[0].V if n == 0 else G[1].V)[i], X0[i]])
                P = vw.mm(P)
                if np.hypot(*(P[1] - P[0])) > 1.2:
                    d = (P[1] - P[0]) / np.hypot(*(P[1] - P[0]))
                    cv.arrow([P[0], P[0] + d * max(np.hypot(*(P[1] - P[0])), 6)], BLUE, 0.6, 2.6)
            if n < 2:
                cv.arrow([(x + wp + 0.4, top - h3 / 2), (x + wp + gap - 0.3, top - h3 / 2)], SOFT, 0.6, 2.4, False)
        y = top - h3
        if main:
            hs = 19.0
            hm = max(main, key=lambda h: np.hypot(*np.subtract(h["q"], h["p"])))
            S = [section(part, t, hm, M, cam) for t in T]
            box = [np.vstack([p for p, _ in s]) for s in S]
            ks = [min((wp - 12) / np.ptp(b[:, 0]), (hs - 8) / max(np.ptp(b[:, 1]), 1)) for b in box]
            ks = [min(q, 2.6 * ks[0], 3.0) for q in ks]
            for n, s in enumerate(S):
                x = self.X + n * (wp + gap)
                c = (box[n].min(0) + box[n].max(0)) / 2
                o = np.array([x + wp / 2, y - hs / 2 - 1.8])
                for p, thin in s:
                    Q = [tuple(o + (v - c) * ks[n]) for v in p]
                    cv.dash()
                    cv.color(STYLE["one"][1] if not thin else (0.2, 0.45, 0.9), fill=True)
                    cv.color((0.2, 0.45, 0.9) if thin else INK)
                    cv.width(0.35 if thin else 0.15)
                    cv.poly(Q, True, "B")
                for h in main if n < (2 if len(main) < 3 else 1) else []:                       # el mismo giro, de canto
                    B = np.array(next(f for f in part["facets"] if f["id"] == h["b"])["outline"], float)
                    d = np.subtract(h["q"], h["p"]) / np.hypot(*np.subtract(h["q"], h["p"]))
                    wb = float(np.max(np.abs((B - h["p"]) @ np.array([-d[1], d[0]]))))
                    f = n * 0.5
                    P, _ = fold_arrow(part, h, f + 0.06, min(f + 0.8, 1.0), lambda _, f=f: f, r=max(1.12 * wb if wb * ks[n] < 9 else 0.6 * wb, 5.0 / ks[n]))
                    P = section_2d(P, T[n], hm, M, cam)
                    cv.arrow(o + (P - c) * ks[n], KCOL[h["kind"]] if h["kind"] != "curve" else BLUE, 0.45, 2.2)
                cv.text(x + 1.5, y - 2.4, "De canto", 2.4, 0, "l", rgb=GREY)
            y -= hs
        y -= 1.5
        # qué hacer en cada doblez (iguales, juntos)
        rows = OrderedDict()
        for h in main:
            rows.setdefault((h["how"], round(abs(h["angle"]))), []).append(str(lab_n[h["id"]]))
        self.y = y
        for (how, ang), L in rows.items():
            t = ", ".join(L)
            x0 = self.X + 2 + fb._tw(t, 3.0) + 3
            for q, ln in enumerate(fb._wrap(how, 3.0, self.W - (x0 - self.X) - 1)):
                if q == 0:
                    cv.text(self.X + 2, self.y - 1.8, t, 3.0, 0, "l", bold=True, rgb=BLUE)
                cv.text(x0, self.y - 1.8, ln, 3.0, 0, "l")
                self.y -= 4.2
        soft = [h for h in part["hinges"] if h["kind"] != "hinge" and 0.3 < abs(h["angle"]) < MAIN]
        if soft:
            mk = any(h["kind"] == "score" for h in soft)
            self.para(f"Curva suave ({_bend(part):.0f}° en total): " + ("marca las líneas azules y acompáñala con las manos." if mk else "no tiene marca en el plano, acompáñala con las manos.") if not main else
                      "El resto es una curva suave: acompáñala con las manos hasta que apoye.", 3.0, self.X + 2, self.W - 4, rgb=SOFT)
        self.y -= 2.5

    def fold_height(self, pid):
        part = self.md.P[pid]
        m = _mains(part)
        if not m:
            return 6.6 + 34 + 1.5 + 9
        return 6.6 + 47 + 19 + 1.5 + sum(4.2 * len(fb._wrap(q, 3.0, self.W - 14)) for q in {h["how"] for h in m}) + 8

    # ---------------------------------------------------------------- piezas del paso
    def strip(self, ids, notes):
        """Tira con las piezas nuevas en plano: número, nombre, medidas y cuántas."""
        md, cv = self.md, self.cv
        by = OrderedDict()
        for i in ids:
            by.setdefault(md.C[i]["p"]["id"], []).append(md.C[i])
        n = len(by)
        if not n:
            for t in notes:
                self.para(t, 3.2)
                self.y -= 1.5
            return
        per = min(max(n, 3), 5)
        cw, ch = self.W / per, 31.0
        self.need(ch + 7)
        cv = self.cv
        self.sub("Piezas de este paso")
        for k, (pid, L) in enumerate(by.items()):
            c = k % per
            if k and c == 0:
                self.y -= ch
            if c == 0:
                self.need(ch)
                cv = self.cv
            part = md.P[pid]
            x, y = self.X + c * cw, self.y
            P = np.vstack([np.array(f["outline"], float) for f in part["facets"]])
            size = np.ptp(P, 0)
            mir = np.linalg.det(L[0]["S"][:3, :3]) < 0
            tall = size[1] > size[0] * 1.15
            z = size[::-1] if tall else size
            s = min((cw - 13) / z[0], 14.0 / z[1], 0.6)
            lo = P.min(0)

            def to(q, tall=tall, mir=mir, lo=lo, size=size, s=s, x=x, y=y, z=z):
                q = np.asarray(q, float).reshape(-1, 2) - lo
                if mir:
                    q = np.c_[q[:, 0], size[1] - q[:, 1]]
                if tall:
                    q = np.c_[size[1] - q[:, 1], q[:, 0]]
                return [(x + 8 + a * s, y - 9.0 - z[1] * s / 2 + b * s) for a, b in q]
            flat(cv, part, to)
            cv.num(x + 3, y - 3.2, part["num"], 2.4)
            name = base_name(part) + (" (y su espejo)" if len({np.linalg.det(c["S"][:3, :3]) < 0 for c in L}) > 1 else "")
            ln = fb._wrap(name, 2.6, cw - 4)
            ln = ln if len(ln) < 3 else [ln[0], fb._trunc(" ".join(ln[1:]), 2.6, cw - 4)]
            for q, t in enumerate(ln):
                cv.text(x + 1, y - 18.4 - 3.3 * q, t, 2.6, 0, "l", bold=q == 0 and len(ln) == 1 or len(ln) > 1)
            b = _bend(part)
            if not _mains(part) and b >= 1.5 and not _shows(part):
                cv.text(x + 1, y - 21.7 - 3.3 * len(ln), f"curva suave ({b:.0f}°)", 2.6, 0, "l", rgb=BLUE)
            cv.text(x + 1, y - 18.4 - 3.3 * len(ln), f"{size.max():.0f} × {size.min():.0f} mm" + (f" · ×{len(L)}" if len(L) > 1 else ""), 2.6, 0, "l", rgb=SOFT)
        self.y -= ch
        for t in notes:
            self.para(t, 2.9, rgb=SOFT)
            self.y -= 0.6

    def sub(self, s):
        self.cv.text(self.X, self.y - 2.2, s, 3.4, 0, "l", bold=True, rgb=BLUE)
        self.y -= 5.6

    # ---------------------------------------------------------------- pasos
    def step(self, s, seen):
        md, cv = self.md, self.cv
        N = len(md.steps)
        S = StepScene(md, s)
        L = OrderedDict()
        for j in md.J:
            if j["step"] == s["n"]:
                L.setdefault((j["letter"], j["kind"]), []).append(j)
        hinges = [j for j in md.J if j["step"] == s["n"] and j["kind"] == "bisagra"]
        self.head = f"{self.name} · paso {s['n']} de {N}, {s['title']} (sigue)"
        txt = fb._wrap(s["text"], 3.4, self.W - 2)
        lone = not s["copies"]
        first = 44 if not lone else 78 if hinges else max([self.fold_height(q) for q in s["folds"] if q in md.P] or [96 if S.J else 84])
        if self.need(16 + 4.9 * len(txt) + first, ""):
            pass
        elif self.y < self.PH - 20:
            cv = self.cv
            cv.dash()
            cv.color((0.82, 0.84, 0.87))
            cv.width(0.3)
            cv.poly([(self.X, self.y - 1), (self.X + self.W, self.y - 1)])
            self.y -= 6
        cv = self.cv
        # cabecera
        y = self.y
        cv.box(self.X, y - 10, self.W, 10, (0.91, 0.945, 0.99), None, 2)
        cv.color(BLUE, fill=True)
        cv.poly([(self.X + 6 + 4 * math.cos(t), y - 5 + 4 * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 33)[:-1]], True, "f")
        cv.text(self.X + 6, y - 5, str(s["n"]), 4.6 if s["n"] < 10 else 4.0, bold=True, rgb=(1, 1, 1))
        cv.text(self.X + 12.5, y - 5, fb._trunc(s["title"], 5.0, self.W - 62), 5.0, 0, "l", bold=True)
        xr = self.X + self.W
        cv.text(xr - 22, y - 5, f"paso {s['n']} de {N}", 2.8, 0, "r", rgb=SOFT)
        cv.dash()
        cv.color(SOFT)
        cv.color((1, 1, 1), fill=True)
        cv.width(0.3)
        cv.rect(xr - 18.5, y - 7, 4, 4, "B")
        cv.text(xr - 13, y - 5, "Hecho", 2.8, 0, "l", rgb=SOFT)
        self.y = y - 13
        for t in txt:
            cv.text(self.X + 1, self.y - 1.8, t, 3.4, 0, "l")
            self.y -= 4.9
        self.y -= 1.5
        # piezas nuevas
        notes = []
        swap = [c for c in (md.C[i] for i in s["copies"]) if c["side"] and re.search(r"derech|izquierd", md.label(c)) and ("derech" in md.label(c)) != (c["side"] == "R")]
        if swap:
            c = next((c for c in swap if c["side"] == "L"), swap[0])
            notes.append(f"Ojo: la pieza en la que el plano escribe «{md.label(c)}» va en el lado {'izquierdo' if c['side'] == 'L' else 'derecho'} del avión (mirando hacia el morro desde la cola); la otra, en el contrario.")
        folds, again = [], []
        for pid in s["folds"]:
            part = md.P.get(pid)
            if part and _shows(part):
                (again if pid in seen else folds).append(pid)
        for pid in again:
            notes.append(f"La pieza {md.P[pid]['num']} se dobla como en el paso {seen[pid]}" + (", pero en espejo." if md.P[pid]["name"] != md.P[pid]["name_mirror"] or len({c['side'] for c in md.P[pid]['copies']}) > 1 else "."))
        if any(threads(q) for q in md.steps[:s["n"] - 1]) and not threads(s) and S.new and not any(md.C[i]["p"]["group"] == "wing" for i in S.old + S.new) and \
                any(md.C[i]["p"]["group"] == "fuselage" for i in S.old):
            notes.append("El ala ya está metida en el lateral, pero no se dibuja para que se vea bien el hueco.")
        G = {p["group"] for p in md.D["parts"]}
        if s["n"] == N and {"wing", "fuselage"} <= G and not any("en su sitio" in q["title"] for q in md.steps):
            notes.append("Si el ala todavía no está sujeta, céntrala sobre el fuselaje y ponla con gomas o pégala. Mide que las dos puntas queden a la misma distancia de la cola.")
        self.strip(s["copies"], notes)
        cv = self.cv
        # dobleces: primero los de verdad
        for pid in sorted(folds, key=lambda q: not _mains(md.P[q])):
            seen[pid] = s["n"]
            part = md.P[pid]
            C = [c for c in md.C.values() if c["p"] is part and (c["id"] in s["copies"] or pid in md.close)]
            self.need(self.fold_height(pid))
            hand = {np.linalg.det(c["S"][:3, :3]) < 0 for c in C}
            t = f"{'Dobla' if _mains(part) else 'Curva'}: {base_name(part)}" + (f" (×{len(C)}" + (", la mitad en espejo)" if len(hand) > 1 else ")") if len(C) > 1 else "")
            self.fold_block(pid, C, t, 47.0 if _mains(part) else 34.0)
        if hinges:
            self.hinge_block(hinges, s["n"])
        # dónde va
        if S.act or S.J or S.new or not s["copies"] and not hinges:
            self.where(S, L)
        self.y -= 3

    def rows_h(self, L, w):
        return sum(5.4 + 3.7 * (len(self._what(js[0], w)) - 1) for js in L.values())

    def _what(self, j, w):
        t = j["what"][:1].upper() + j["what"][1:]
        return fb._wrap(t, 2.7, w - 27)

    def where(self, S, L):
        md = self.md
        L = OrderedDict((k, v) for k, v in L.items() if k[1] != "bisagra")
        wide = bool(S.J) or bool(S.new) or bool(S.closing)
        solo = not S.J and not S.old                                  # las primeras piezas de un conjunto: sólo se ponen en la mesa
        wide = wide and not solo
        H = 70.0 if solo else 84.0 if S.act or S.J else 96.0
        w1 = self.W * 0.66 if wide else self.W
        rh = self.rows_h(L, self.W)
        room = self.y - 13 - 10 - min(rh, 45)
        if room < 54 or not wide and room < H:
            self.need(400)
            room = self.y - 13 - 10 - min(rh, 45)
        H = min(H, room)
        cv = self.cv
        self.sub(("Así se cierra" if S.closing else "Así quedan sobre la mesa" if solo else "Dónde va" if S.new else "Junta los dos conjuntos" if S.J else "Cómo entran los tubos" if S.tubes else "El avión completo") + (" (lado derecho; el izquierdo es igual, en espejo)" if S.right else ""))
        y = self.y - H
        self.scene(S, (self.X, y, w1, H))
        if wide:
            x = self.X + w1 + 4
            w = self.W - w1 - 4
            cv.text(x, self.y - 2, "Así queda", 3.0, 0, "l", bold=True, rgb=SOFT)
            self.result(S, (x, self.y - 4 - (q := min(46.0, H - 21)), w, q))
            yy = self.y - q - 8
            t = S.s["wait"]
            if t:
                ln = fb._wrap(t, 2.9, w - 6)
                cv.box(x, yy - 4.1 * len(ln) - 3, w, 4.1 * len(ln) + 3, (1.0, 0.95, 0.86), (0.95, 0.75, 0.4))
                for q, a in enumerate(ln):
                    cv.text(x + 3, yy - 3.5 - 4.1 * q, a, 2.9, 0, "l")
                yy -= 4.1 * len(ln) + 6
            if S.how:
                cv.arrow([(x + 1, yy - 2), (x + 8, yy - 2)], BLUE, 1.0, 3.6, False)
                cv.text(x + 10, yy - 2, "por aquí entra", 2.7, 0, "l", rgb=SOFT)
        self.y = y - 3
        if L:
            self.table(L)

    def table(self, L, step=False):
        """Filas de uniones: letra, qué con qué, tipo y largo."""
        cv = self.cv
        for (let, kind), js in L.items():
            col = GLUE.get(kind, GLUE["caliente"])
            ln = self._what(js[0], self.W - (12 if step else 0))
            h = 5.4 + 3.7 * (len(ln) - 1)
            if self.need(h):
                cv = self.cv
            cv = self.cv
            y = self.y - 2.7
            cv.letter(self.X + 4, y, let, kind, 2.7)
            nums = sorted({self.md.C[j[k]["copy"]]["p"]["num"] for j in js for k in "ab"})
            xx = self.X + 9.5
            for q in nums[:2]:
                cv.num(xx + 2, y, q, 1.9)
                xx += 4.6
            for q, t in enumerate(ln):
                cv.text(self.X + 20, y - 3.7 * q, t, 2.7, 0, "l")
            xr = self.X + self.W - (12 if step else 0)
            cv.text(xr, y, length(js), 2.7, 0, "r", rgb=SOFT)
            if step:
                cv.text(self.X + self.W, y, str(js[0]["step"]), 2.7, 0, "r", bold=True)
            self.y -= h

    def hinge_how(self, cv):
        self.sub("Así es una bisagra (vista de canto)")
        fb._section_sketch(cv, "bevel", self.X + 4, self.y - 12, self.md.t, 44)
        y0 = self.y
        for t in ("1. Corta en bisel de 45° por la línea roja, sin cortar el papel de abajo.", "2. Mueve el mando arriba y abajo hasta que vaya suelto.", "3. Pon cinta a lo largo, por el lado del papel entero.") if self.paper else (
                "1. Sin papel: corta el mando del todo, en bisel de 45° por la línea roja.", "2. Júntalo otra vez y pon cinta a lo largo por las dos caras.", "3. Mueve el mando arriba y abajo: tiene que ir suelto."):
            cv.text(self.X + 54, y0 - 3, t, 3.0, 0, "l")
            y0 -= 4.6
        self.y -= 18

    def hinge_how_up(self, cv):
        self.sub("Así es la bisagra de un mando del ala (vista de canto, ya en su sitio)")
        fb._section_sketch(cv, "bevel_up", self.X + 4, self.y - 12, self.md.t, 44)
        y0 = self.y
        for t in ("1. El corte en V ya está hecho por dentro; la cara de arriba queda lisa.", "2. Pon cinta a lo largo de la bisagra, por arriba (la raya roja).", "3. Debajo queda la ranura, sin cola: el mando tiene que bajar 25° sin tocar."):
            cv.text(self.X + 54, y0 - 3, t, 3.0, 0, "l")
            y0 -= 4.6
        self.y -= 18

    def hinge_block(self, J, n):
        """Mandos: la bisagra de canto y cada mando moviéndose."""
        md = self.md
        by = OrderedDict()
        for j in J:
            c = md.C[j["a"]["copy"]]
            by.setdefault((c["p"]["id"], j["letter"]), (c, j))
        per, H = 3, 46.0
        up = [j for j in J if "papel de fuera" in j["what"]]     # (mandos en cuña del ala: la bisagra va arriba y su V se abrió al preparar la pieza)
        self.need((30 if up else 0) + (0 if len(up) == len(J) else 30 if self.hinge_at is None else 14) + H)
        cv = self.cv
        if up:
            self.hinge_how_up(cv)
        if len(up) == len(J):
            pass
        elif self.hinge_at is not None:
            self.sub("El mando se mueve")
            self.para(f"La bisagra se hace como en el paso {self.hinge_at}: " + ("bisel de 45° hasta el papel de abajo y cinta, sin cola." if self.paper else "bisel de 45° y cinta por las dos caras, sin cola."), 3.0, rgb=SOFT)
            self.y -= 1.5
        else:
            self.hinge_at = n
            self.hinge_how(cv)
        cw = (self.W - 4 * (per - 1)) / per
        for k, ((pid, let), (c, j)) in enumerate(by.items()):
            q = k % per
            if q == 0:
                if k:
                    self.y -= H + 7
                self.need(H + 8)
                cv = self.cv
            part = md.P[pid]
            x, y = self.X + q * (cw + 4), self.y - H
            hs = [h for h in part["hinges"] if h["kind"] == "hinge" and {h["a"], h["b"]} == {j["a"]["facet"], j["b"]["facet"]}] or [h for h in part["hinges"] if h["kind"] == "hinge"]
            h = hs[0]
            one = lambda _: 1.0
            T = pose(part, one, {h["id"]: 22.0})
            g = part_geo(part, T, True).at(c["M"])
            X0 = pose(part, one)
            arcs = [ends(part, h, X0, c["M"], z) for z in (-22, 22)]
            fc = next(f for f in part["facets"] if f["id"] == h["b"])
            A = c["M"] @ T[h["b"]]
            Z = np.c_[np.array(fc["outline"], float), np.zeros(len(fc["outline"]))] @ A[:3, :3].T + A[:3, 3]
            Z = np.vstack([Z.mean(0) + (Z - Z.mean(0)) * 1.12, g.V[np.linalg.norm(g.V - Z.mean(0), axis=1) < 0.62 * np.linalg.norm(np.ptp(Z, 0))]])
            best = None
            for az, el in ((40, 26), (-40, 26), (140, 26), (220, 26)):
                cam = camera(az, el)
                v = View(Scene([(g, "one", pid)]), cam, (0, 0, cw, H), *fit(Z, cam, cw - 12, H - 14), 1.2)
                P = np.array(arcs[1][1])
                u = float(np.mean(v.seen(v.px(np.array([arcs[1][2], arcs[1][3]])), 1.5))) + float(np.hypot(*(cam[:2] @ (P[-1] - P[0])))) / max(np.linalg.norm(P[-1] - P[0]), 1e-6)
                if best is None or u > best[0] + 0.02:
                    best = (u, cam)
            cam = best[1]
            vw = View(Scene([(g, "one", pid)]), cam, (x, y, cw, H), *fit(Z, cam, cw - 12, H - 14))
            arcs = [ends(part, h, X0, c["M"], z, r0=13 / vw.k) for z in (-24, 24)]
            vw.draw(cv, border=True)
            col = GLUE["bisagra"][1]
            e = j["a"]
            P, _ = md.glue(e, "end")
            cv.color(col)
            cv.width(0.7)
            cv.dash(GLUE["bisagra"][2])
            vw.path(cv, P)
            cv.dash()
            A = np.vstack([arcs[0][1][::-1], arcs[1][1]])
            cv.arrow(vw.mm(A), BLUE, 0.7, 3.0, True, both=True)
            lab = Labels((x, y, cw, H))
            for p in vw.mm(A)[::4]:
                lab.block(*p, 2, 2)
            self.tag(lab, vw.mm([P.mean(0)])[0], lambda X, Y, let=let: cv.letter(X, Y, let, "bisagra"), 4.6, 4)
            lab.flush(cv)
            cv.num(x + 3.4, y + H - 3.4, part["num"], 2.4)
            nm = base_name(part)
            cv.text(x, y - 3, fb._trunc(nm + (" (y su espejo)" if len({q["side"] for q in part["copies"]} & {"R", "L"}) == 2 else ""), 2.8, cw), 2.8, 0, "l", bold=True)
        self.y -= H + 9

    # ---------------------------------------------------------------- portada, mapa y lista
    def all_items(self, explode=0.0):
        md = self.md
        out = [(md.geo(i) if not explode else md.geo(i).off(c["explode"] * explode), "fin", i) for i, c in md.C.items() if not c["p"]["aux"]]
        return out + [(g if not explode else g.off(np.array(e["explode"]) * explode), "extra", e["id"]) for e, g in md.extras()]

    def cover(self):
        md = self.md
        self.new_page()
        cv = self.cv
        cv.text(self.X, self.y - 3, "Guía de armado", 9, 0, "l", bold=True)
        self.y -= 10
        cv.text(self.X, self.y - 2, fb._trunc(self.name, 5.5, self.W), 5.5, 0, "l", rgb=SOFT)
        self.y -= 7
        foam = [c for c in md.C.values() if not c["p"]["aux"]]
        cv.text(self.X, self.y - 1, f"{len(md.P)} piezas distintas ({len(foam)} en total, sin plantillas) · foamboard de {md.t:g} mm · {len(md.D['sheets'])} plancha{'s' if len(md.D['sheets']) != 1 else ''} · {len(md.steps)} pasos", 3.2, 0, "l", rgb=SOFT)
        self.y -= 5
        H = 92.0
        sc = Scene(self.all_items())
        cam = camera(140, 24)
        rect = (self.X, self.y - H, self.W, H)
        vw = View(sc, cam, rect, *fit(np.vstack([sc.V] + [P for _, P in md.props()]), cam, self.W - 4, H - 4))
        vw.draw(cv)
        self.props(vw)
        self.y -= H + 3
        self.title("Cómo usar esta guía", 4.6)
        for t in ("Corta antes todas las piezas con los planos (se descargan aparte). El número en un círculo es el mismo del plano.",
                  "Sigue los pasos en orden y marca «Hecho». En azul claro, lo nuevo de cada paso; en blanco, lo que ya está pegado.",
                  "Las piezas nuevas se dibujan un poco apartadas para que veas dónde va el pegamento. La flecha azul gruesa dice por dónde entran.",
                  "Cada unión tiene una letra, igual que en la página «Armar paso a paso». Si la letra está hueca, la unión queda por detrás en ese dibujo.",
                  "Prueba cada unión en seco antes de poner cola."):
            cv.text(self.X + 1, self.y - 1.6, "•", 3.2, 0, "l")
            self.para(t, 3.2, self.X + 4.5, self.W - 5)
            self.y -= 0.6
        self.y -= 2
        kinds = [k for k in GLUE if any(j["kind"] == k for j in md.J)]
        self.title("Colores de las uniones", 4.6)
        for k in kinds:
            nm, col, dash, tip = GLUE[k]
            y = self.y - 2.2
            cv.letter(self.X + 3, y, "A", k, 2.7)
            cv.color(col)
            cv.width(0.8)
            cv.dash(dash)
            cv.poly([(self.X + 8, y), (self.X + 20, y)])
            cv.dash()
            cv.text(self.X + 23, y, nm, 3.1, 0, "l", bold=True)
            cv.text(self.X + 62, y, tip, 3.1, 0, "l")
            self.y -= 5.2
        self.y -= 3
        if self.materials:
            self.head = f"{self.name} · antes de empezar"
            self.need(30)
            self.title("Qué necesitas", 4.6)
            for t in self.materials:
                ln = fb._wrap(t, 3.0, self.W - 6)
                self.need(4.3 * len(ln))
                self.cv.text(self.X + 1, self.y - 1.6, "•", 3.0, 0, "l")
                self.para(t, 3.0, self.X + 4.5, self.W - 5)
        self.head = f"{self.name} · antes de empezar"
        self.need(72)
        self.y -= 2
        self.title("Cómo se corta y se marca (la plancha vista de canto)", 4.6)
        self.y -= fb._how_to_read(self.cv, self.X, self.y, self.W, md.t, self.paper) + 2
        words = [t for k, t in WORDS if k == "" or any(k in p["name"].lower() for p in md.P.values())]
        self.need(8 + 4.9 * len(words))
        self.title("Palabras raras", 4.6)
        for t in words:
            self.cv.text(self.X + 1, self.y - 1.6, "•", 3.0, 0, "l")
            self.para(t, 3.0, self.X + 4.5, self.W - 5)
            self.y -= 0.4
        self.y -= 2
        for t in md.D.get("notes", []):
            ln = fb._wrap(t, 3.0, self.W - 8)
            self.need(4.3 * len(ln) + 5)
            cv = self.cv
            h = 4.3 * len(ln) + 3
            cv.box(self.X, self.y - h, self.W, h, (1.0, 0.95, 0.86), (0.95, 0.75, 0.4))
            for q, a in enumerate(ln):
                cv.text(self.X + 4, self.y - 3.6 - 4.3 * q, a, 3.0, 0, "l")
            self.y -= h + 2

    def parts_map(self):
        """El avión separado con el número de cada pieza y la lista."""
        md = self.md
        self.head = f"{self.name} · mapa de piezas"
        self.new_page()
        self.title("Mapa de piezas", 6)
        self.para("El avión con las piezas separadas. Cada número se señala una vez; las repetidas y las del otro lado llevan el mismo.", 3.2, rgb=SOFT)
        self.y -= 2
        items = self.all_items(1.0)
        sc = Scene(items)
        H = min(max(self.y - 13 - 14 - 4.7 * math.ceil(len(md.P) / 2), 95.0), 150.0)
        cam = camera(140, 28)
        rect = (self.X, self.y - H, self.W, H)
        vw = View(sc, cam, rect, *fit(sc.V, cam, self.W - 12, H - 12))
        vw.draw(self.cv)
        self.props(vw, 1.0)
        best = {}
        for k, (_, _, i) in enumerate(items):
            if i in md.C:
                q = vw.spot(k)
                if q is not None and (md.C[i]["p"]["num"] not in best or q[1] > best[md.C[i]["p"]["num"]][1]):
                    best[md.C[i]["p"]["num"]] = q
        lab = Labels(rect)
        for num, (p, r) in sorted(best.items(), key=lambda q: q[1][1]):
            self.tag(lab, p, lambda X, Y, num=num: self.cv.num(X, Y, num, 2.3), 5.0, 5.0)
        lab.flush(self.cv)
        self.y -= H + 4
        gone = [p for p in md.D["parts"] if p["num"] not in best and not p["aux"]]
        cols, rows = 2, [p for p in md.D["parts"]]
        cw = (self.W - 6) / cols
        k = 0
        while k < len(rows):
            self.need(12)
            room = max(1, int((self.y - 14) // 4.7))
            n = min(room, math.ceil((len(rows) - k) / cols))
            y0 = self.y
            for c in range(cols):
                for r, p in enumerate(rows[k + c * n:k + (c + 1) * n]):
                    x, y = self.X + c * (cw + 6), y0 - 2.4 - 4.7 * r
                    self.cv.num(x + 2, y, p["num"], 1.95)
                    st = sorted({c_["step"] for c_ in p["copies"]})
                    end = f"×{len(p['copies'])} · paso {', '.join(map(str, st[:3]))}"
                    self.cv.text(x + 5.5, y, fb._trunc(base_name(p) + (" (plantilla)" if p["aux"] and "lantilla" not in p["name"] else "") + (" *" if p in gone else ""), 2.7, cw - 9 - fb._tw(end, 2.6)), 2.7, 0, "l")
                    self.cv.text(x + cw, y, end, 2.6, 0, "r", rgb=SOFT)
            k += n * cols
            self.y = y0 - 4.7 * n - 2
        if gone:
            self.need(6)
            self.para("* En el dibujo queda tapada por otras piezas.", 2.7, rgb=SOFT)

    def glue_list(self):
        md = self.md
        self.head = f"{self.name} · qué se pega con qué (sigue)"
        self.new_page()
        self.title("Qué se pega con qué", 6)
        self.para("Por letras, en el orden en que las vas a pegar. Los círculos son los números de las piezas; a la derecha, el largo de cada cordón y el paso.", 3.2, rgb=SOFT)
        self.y -= 2
        self.cv.text(self.X + self.W - 12, self.y - 2, "largo", 2.7, 0, "r", bold=True)
        self.cv.text(self.X + self.W, self.y - 2, "paso", 2.7, 0, "r", bold=True)
        self.y -= 4.5
        L = OrderedDict()
        for j in md.J:
            L.setdefault((j["letter"], j["kind"]), []).append(j)
        self.table(L, True)

    def build(self):
        self.cover()
        self.parts_map()
        self.glue_list()
        self.head = ""
        if self.y < 0.5 * self.PH:
            self.new_page()
        seen = {}
        for s in self.md.steps:
            self.step(s, seen)
        n = len(self.pages)
        for i, cv in enumerate(self.pages):
            cv.text(self.X, 7, fb._trunc(f"{self.name} · guía de armado", 2.5, self.W - 60), 2.5, 0, "l", rgb=GREY)
            cv.text(self.X + self.W, 7, f"{i + 1} / {n}", 2.7, 0, "r", rgb=GREY)
        return _doc([(self.PW * PT, self.PH * PT, cv) for cv in self.pages], self.images, f"Guía de armado - {self.name}")


# ------------------------------------------------------------------------------------------------------------ ayudas de dibujo
def _mid(c):
    """Punto medio (por largo) de una línea."""
    c = np.asarray(c, float)
    L = np.hypot(*np.diff(c, axis=0).T)
    s = np.r_[0, np.cumsum(L)]
    t = s[-1] / 2
    return np.array([np.interp(t, s, c[:, k]) for k in (0, 1)])


def _hatch3(P, step):
    """Rayado a 45° de un polígono plano del espacio: [par de puntos]."""
    P = np.asarray(P, float)
    if np.linalg.norm(P[0] - P[-1]) < 1e-6:
        P = P[:-1]
    if len(P) < 3:
        return []
    o = P.mean(0)
    _, _, Vt = np.linalg.svd(P - o)
    a, b = (Vt[0] + Vt[1]) / math.sqrt(2), (Vt[0] - Vt[1]) / math.sqrt(2)
    Q = np.c_[(P - o) @ a, (P - o) @ b]
    out = []
    for c in np.arange(math.ceil(Q[:, 1].min() / step), math.floor(Q[:, 1].max() / step) + 1) * step + 1e-4:
        A, B = Q, np.roll(Q, -1, 0)
        k = (A[:, 1] > c) != (B[:, 1] > c)
        x = np.sort(A[k, 0] + (c - A[k, 1]) * (B[k, 0] - A[k, 0]) / (B[k, 1] - A[k, 1]))
        for u, v in zip(x[0::2], x[1::2]):
            if v - u > 0.5:
                out.append(np.array([o + a * u + b * c, o + a * v + b * c]))
    return out


def flat(cv, part, to):
    """La pieza en plano (to = plano de la pieza → papel): cortes en negro, pliegues con el color de los planos y rayado lo que se quita."""
    cv.dash()
    segs = {}
    for f in part["facets"]:
        hs = [h for h in part["hinges"] if f["id"] in (h["a"], h["b"])]
        for r, ring in enumerate([f["outline"], *f["holes"]]):
            P = np.asarray(ring, float)
            if len(P) < 3:
                continue
            tag = ["cut"] * len(P)
            for h in hs if r == 0 else []:
                on = _near_line(P, h)
                for i in np.where(on & np.roll(on, -1))[0]:
                    tag[i] = h["kind"]
            Q = to(P)
            for i, t in enumerate(tag):
                segs.setdefault(t, []).append((Q[i], Q[(i + 1) % len(Q)]))
    for s in part["strips"]:
        fb._hatch(cv, to(s["outline"]), fb.COLORS["remove"], 0.9)
    for t in sorted(segs, key=lambda t: t == "cut"):
        if t == "curve":
            continue
        cv.color(INK if t == "cut" else KCOL[t])
        cv.width(0.2 if t == "cut" else 0.25)
        cv.raw(" ".join(f"{a[0] * PT:.2f} {a[1] * PT:.2f} m {b[0] * PT:.2f} {b[1] * PT:.2f} l" for a, b in segs[t]) + " S")


def crop(part, M, x0):
    """La pieza cortada a escuadra: sólo lo que queda a la derecha de x0 en el papel (M = plano de la pieza → papel)."""
    X = lambda P: np.asarray(P, float) @ M[0, :2] + M[0, 3] - x0

    def cut(P):
        P = np.asarray(P, float)
        s, out = X(P), []
        for i in range(len(P)):
            j = (i + 1) % len(P)
            if s[i] >= 0:
                out.append(P[i])
            if (s[i] >= 0) != (s[j] >= 0):
                out.append(P[i] + (P[j] - P[i]) * s[i] / (s[i] - s[j]))
        return np.array(out).tolist() if len(out) > 2 else None
    F = []
    for f in part["facets"]:
        o = cut(f["outline"])
        if o:
            F.append({**f, "outline": o, "holes": [h for h in f["holes"] if (X(h) > 0).all()]})
    ids = {f["id"] for f in F}
    if part["root"] not in ids:
        return part
    H = []
    for h in part["hinges"]:
        a, b = X([h["p"]])[0], X([h["q"]])[0]
        if h["a"] not in ids or h["b"] not in ids or max(a, b) <= 0:
            continue
        p, q = np.array(h["p"], float), np.array(h["q"], float)
        m = p + (q - p) * (a / (a - b)) if (a < 0) != (b < 0) else None
        H.append({**h, "p": (m if a < 0 else p).tolist(), "q": (m if b < 0 else q).tolist()})
    if len(H) != len(F) - 1:
        return part
    S = [{**q, "outline": cut(q["outline"])} for q in part["strips"]]
    return {**part, "facets": F, "hinges": H, "strips": [q for q in S if q["outline"]]}


def _right(T, h, M, cam):
    """Hacia dónde queda la derecha del papel al mirar la pieza a lo largo del pliegue h desde el lado de la cámara."""
    d = np.subtract(h["q"], h["p"])
    D = M[:3, :3] @ T[h["a"]][:3, :3] @ np.array([*d, 0.0])
    D = D if D @ cam[2] > 0 else -D                                   # hacia dentro del papel
    D[2] = 0
    return np.cross(D / np.linalg.norm(D), [0, 0, 1.0])


def section_2d(P, T, h, M, cam):
    """Puntos del plano de la pieza en el dibujo «de canto»."""
    P = P @ M[:3, :3].T + M[:3, 3]
    return np.c_[P @ _right(T, h, M, cam), P[:, 2]]


def section(part, T, h, M, cam):
    """Corte de la pieza por un plano perpendicular al pliegue h, mirado desde el mismo lado que el dibujo: [(polígono 2D, ¿papel?)]."""
    p, q = np.array(h["p"], float), np.array(h["q"], float)
    d = (q - p) / np.hypot(*(q - p))
    n = np.array([-d[1], d[0]])
    c = (p + q) / 2
    right = _right(T, h, M, cam)
    out = []
    for f in part["facets"]:
        P = np.array(f["outline"], float)
        s, x = (P - c) @ d + 1e-6, (P - c) @ n
        s1, x1 = np.roll(s, -1), np.roll(x, -1)
        k = (s > 0) != (s1 > 0)
        X = np.sort(x[k] + (0 - s[k]) * (x1[k] - x[k]) / (s1[k] - s[k]))
        w0, w1 = f["w"]
        A = M @ T[f["id"]]
        for a, b in zip(X[0::2], X[1::2]):
            if b - a < 0.2:
                continue
            m0, m1 = 0.0, 0.0
            for g in part["hinges"]:
                if f["id"] in (g["a"], g["b"]) and g.get("miter", 0) >= 10 and w1 - w0 > 1:
                    gp, gd = np.array(g["p"], float), np.subtract(g["q"], g["p"])
                    den = gd @ d
                    if abs(den) < 1e-6:
                        continue
                    xg = float((gp + gd * ((c - gp) @ d) / den - c) @ n)
                    z = math.tan(math.radians(g["miter"])) * (w1 - g["w"])
                    if abs(xg - a) < 0.3:
                        m0 = min(z, 0.45 * (b - a))
                    elif abs(xg - b) < 0.3:
                        m1 = min(z, 0.45 * (b - a))
            L = [(a, w0), (b, w0), (b - m1, w1), (a + m0, w1)]
            Q = np.array([[*(c + n * u), w] for u, w in L]) @ A[:3, :3].T + A[:3, 3]
            out.append((np.c_[Q @ right, Q[:, 2]], w1 - w0 < 1.01))
    return out


def ends(part, h, T, M, deg, n=10, r0=0.0):
    """Arco del borde de un mando al girarlo deg grados: (None, puntos, centro del borde, centro del pliegue)."""
    p, q = np.array(h["p"], float), np.array(h["q"], float)
    d = (q - p) / np.hypot(*(q - p))
    m = np.array([-d[1], d[0]])
    B = np.array(next(f for f in part["facets"] if f["id"] == h["b"])["outline"], float)
    x = (B - p) @ m
    r = x[np.argmax(np.abs(x))]
    c = (p + q) / 2
    A = M @ T[h["a"]]
    X = np.array([*(c + m * math.copysign(max(abs(r) * 1.15, r0), r)), h["w"], 1.0])
    P = np.array([(A @ ff.rot(h["p"], h["q"], h["w"], g) @ X)[:3] for g in np.linspace(0, deg, n)])
    return None, P, (A @ np.array([*(c + m * r * 0.6), part_t(part) + 0.2, 1.0]))[:3], (A @ np.array([*c, part_t(part) + 0.2, 1.0]))[:3]


def part_t(part):
    return max(f["w"][1] for f in part["facets"])


def length(js):
    """Largo del cordón, en palabras: «42 cm», «2 × 42 cm», «zona»."""
    n = len(js)
    if js[0].get("area"):
        return ("zona entera" if n == 1 else f"{n} zonas")
    v = [j["len_mm"] for j in js]
    s = lambda q: f"{q / 10:.0f} cm" if q >= 95 else f"{q / 10:.1f}".replace(".", ",") + " cm"
    if max(v) - min(v) < 0.06 * max(v) + 1:
        return (f"{n} × " if n > 1 else "") + s(sum(v) / n)
    return f"{n} trozos, {s(sum(v))}"


# ------------------------------------------------------------------------------------------------------------ ruta
def guide(raw, page=None):
    """(PDF, planos) de la guía de armado del diseño `raw`. Sólo A4 y Carta; otros tamaños de hoja usan A4."""
    if not isinstance(raw, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    page = fb.page_name(page) if page else fb.foam_params(raw).get("page", "A4")
    page = page if page in ("A4", "Letter") else "A4"
    D = json.loads(ff.fold_json(raw))
    pl = fb.plans(raw)
    key = (hashlib.sha1(json.dumps([D["hash"], pl["name"], len(D["joints"])]).encode()).hexdigest(), page, fb._t("Guía de armado"))
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key], pl
    data = Guide(D, pl["name"], page, pl["summary"].get("materials", []), bool(pl["foam"].get("paper", True))).build()
    with _lock:
        _cache[key] = data
        while len(_cache) > 6:
            _cache.popitem(last=False)
    return data, pl
