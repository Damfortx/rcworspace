"""Taller de aviones RC — modelo 3D ligero para PicaSim (contrato: docs/avion/specs/servos_picasim_spec.md §5).

- `controls(d, F, surfs)`: todos los mandos del avión con su bisagra verdadera (los mismos tramos que las piezas y los planos).
- `printed(d, …)` / `foam(d, …)`: mallas ligeras (5.000–20.000 triángulos) hechas con las mismas secciones que la vista previa, o con las
  planchas de `foam_v3` si el avión es de foamboard. Cada mando y cada hélice es un objeto con nombre.
- `Mesh.ac()`: archivo AC3D en metros; `Mesh.picture()`: miniatura; `atlas()`: textura con el esquema de pintura.

Marcos: el nuestro es X hacia la cola, +Y a la derecha, Z arriba, mm. El modelo de PicaSim (AC3D) es x derecha, y arriba, z hacia la cola, m:
(X, Y, Z) → (Y, Z, X)/1000. Es un giro (sin espejo): las caras no cambian de sentido. Caras antihorarias vistas desde fuera.
"""
import io
import math
from collections import OrderedDict

import numpy as np

from mech3d import aircraft as ac
from mech3d import aircraft_ctx as cx
from mech3d import aircraft_fw as fw

TEX = 1024                      # lado de la textura (px)
# zonas de la textura: x0, y0, x1, y1 (px, desde arriba)
RECT = {"wing_top": (0, 0, 1024, 256), "wing_bot": (0, 256, 1024, 512), "fin": (0, 512, 512, 768), "fus": (512, 512, 1024, 768),
        "cowl": (0, 768, 256, 896), "float": (256, 768, 512, 896)}
SWATCH = {"dark": "#23262b", "tyre": "#1c1d20", "metal": "#9aa1a8", "glass": "#27405c", "strut": None, "c1": None, "c2": None, "c3": None,
          "board": "#f4f1e8", "board_low": "#dcdfe0", "board_edge": "#e6dfca", "wood": "#c9a26b", "prop": "#2b2b2e", "hub": "#d9dce0"}
SCHEMES = ("solid", "stripe", "scallops", "bands", "sunburst", "checker", "camo_simple")
PAINT_DEF = {"scheme": "solid", "c1": "#e8eaee", "c2": "#d8433b", "c3": "#22314f"}
FOAM_HIDE = {"spar", "rib", "key", "former", "motor", "prop", "rod", "template"}      # por dentro (o lo ponemos nosotros)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float) / 255.0


def paint_of(raw):
    import re
    p = raw.get("paint") if isinstance(raw.get("paint"), dict) else {}
    out = dict(PAINT_DEF)
    if p.get("scheme") in SCHEMES:
        out["scheme"] = p["scheme"]
    for k in ("c1", "c2", "c3"):
        if isinstance(p.get(k), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", p[k]):
            out[k] = p[k]
    return out


# ----------------------------------------------------------------------------------------------------------- pintura (= paint.js, en numpy)
def _hash(ix, iy):
    v = np.sin(ix * 127.1 + iy * 311.7) * 43758.5453
    return v - np.floor(v)


def _noise(x, y):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = _hash(ix, iy) * (1 - fx) + _hash(ix + 1, iy) * fx
    b = _hash(ix, iy + 1) * (1 - fx) + _hash(ix + 1, iy + 1) * fx
    return a * (1 - fy) + b * fy


def paint_at(P, kind, u, v, side, X, Y, Z, span):
    """Color (n, 3) del esquema en coordenadas de pintura: alas y colas (t raíz→punta, fracción de cuerda), cuerpos (largo, alto)."""
    s = SCHEMES.index(P["scheme"])
    c1, c2, c3 = (rgb(P[k]) for k in ("c1", "c2", "c3"))
    c = np.broadcast_to(c1, u.shape + (3,)).copy()
    frac = lambda x: x - np.floor(x)
    band = lambda a, b, x: (x >= a) & (x < b)
    chk = lambda a, b: (np.floor(a) + np.floor(b)) % 2 == 1

    def put(m, q):
        c[m] = q
    if kind == "cowl" and s not in (5, 6):
        c[:] = c2
        if s == 1:
            put(band(.40, .46, v), c3)
        return c
    if kind == "float":
        put(v < .42, c2)
        return c
    if s == 0:
        if kind == "fin":
            put(u > .70, c2)
    elif s == 1:
        if kind == "wing":
            put(band(.64, .80, u), c2), put(band(.82, .845, u), c3)
        elif kind == "fin":
            put(band(.46, .72, u), c2), put(band(.75, .79, u), c3)
        else:
            t = np.clip((u - .55) / .45, 0, 1)
            q = v + .10 * t * t * (3 - 2 * t)
            put(band(.42, .58, q), c2), put(band(.345, .385, q), c3)
    elif s == 2:
        if kind == "fus":
            e = .10 + .20 * np.abs(frac(v * 2) * 2 - 1) ** 1.7
            put(u < e + .014, c3), put(u < e, c2)
        else:
            e = .13 + .46 * np.abs(frac(u * (4.5 if kind == "wing" else 1.5)) * 2 - 1) ** 2
            put(v < e + .035, c3), put(v < e, c2)
    elif s == 3:
        if kind == "wing":
            put(band(.40, .52, u) | band(.60, .72, u), c2), put(u > .86, c3)
        elif kind == "fin":
            put((frac(u * 3.5) > .5) & (v > .60), c2)
        else:
            put(band(.66, .71, u) | band(.745, .795, u), c2), put(u < .09, c3)
    elif s == 4:
        if kind == "fus":
            put(u < .115, c3), put(u < .10, c2)
        else:
            w = kind == "wing"
            a = np.arctan2(1.12 - v, np.maximum(u, 1e-3) * (3.2 if w else 1.6)) / (math.pi / 2) * (9. if w else 7.)
            put(np.abs(frac(a * .5) * 2 - 1) > .5 if side >= 0 or not w else u > .80, c2)
    elif s == 5:
        q = span * .045
        if kind == "wing":
            put((u > .62) & chk(np.abs(Y) / q, X / q), c2), put(band(.595, .62, u), c3)
        elif kind == "fin":
            put((u > .42) & chk(Z / (q * .8), X / (q * .8)), c2)
        elif kind == "cowl":
            put(chk(v * 6, u * 4), c2)
        else:
            put(v < .27, c3), put(band(.27, .30, v), c2)
    else:
        a, b = (X, Y) if kind == "wing" else (X, Z + 300)
        n = _noise(a / (span * .17), b / (span * .17)) * .65 + _noise(a / (span * .17) * 2.1 + 7, b / (span * .17) * 2.1 + 7) * .35
        put(n > .5, c2)
        if kind == "wing" and side < 0:
            c[:] = c3
        elif kind not in ("wing", "fin"):
            put(v < .30 + .05 * np.sin(X * .05), c3)
    return c


def foam_paint(P):
    """Colores de la cinta para foamboard: los del esquema que se distingan bien del cartón blanco."""
    b = rgb(SWATCH["board"])
    L = [P[k] for k in ("c2", "c1", "c3") if np.linalg.norm(rgb(P[k]) - b) > .45] or [PAINT_DEF["c2"]]
    return dict(P, c1=P["c1"], c2=L[0], c3=L[1] if len(L) > 1 else PAINT_DEF["c3"])


def atlas(d, raw, size=TEX, foam=False):
    """Textura (size, size, 3) uint8: zonas de pintura arriba y muestras lisas en la última franja.
    foam: las alas son cartón blanco (más oscuro por debajo) con cinta de color en las puntas."""
    P, k = paint_of(raw), size / TEX
    P = foam_paint(P) if foam else P
    img = np.full((size, size, 3), 0.8)
    w, f, h = d["wing"], d["fuselage"], d["vtail"]
    b2, L, H = w["span"] / 2, f["length"], f["height"]
    vh = h["height"] if h["on"] else 100.0
    for name, r in RECT.items():
        x0, y0, x1, y1 = (int(round(q * k)) for q in r)
        n = 2                                                  # 2 × 2 muestras por píxel: bordes suaves
        uu, vv = np.meshgrid((np.arange((x1 - x0) * n) + .5) / ((x1 - x0) * n), (np.arange((y1 - y0) * n) + .5) / ((y1 - y0) * n))
        u, v = np.clip((uu * r_w(r) - 2) / (r_w(r) - 4), 0, 1), np.clip((vv * r_h(r) - 2) / (r_h(r) - 4), 0, 1)
        kind = "wing" if name.startswith("wing") else name
        if kind == "wing":
            X, Y, Z = w["x"] + v * w["root_chord"], u * b2, 0 * u
        elif kind == "fin":
            X, Y, Z = h["x"] + v * h["root_chord"], 0 * u, u * vh
        else:
            X, Y, Z = u * L, 0 * u, v * H
        c = paint_at(P, kind, u, v, -1 if name == "wing_bot" else 1, X, Y, Z, w["span"])
        if foam and kind == "wing":
            c[:] = rgb(SWATCH["board" if name == "wing_top" else "board_low"])
            c[u > .82] = rgb(P["c2"])
        c = c.reshape(y1 - y0, n, x1 - x0, n, 3).mean((1, 3))
        img[y0:y1, x0:x1] = c
    for i, (name, q) in enumerate(SWATCH.items()):
        x0, y0 = int((i % 16) * 64 * k), int((896 + 64 * (i // 16)) * k)
        s = int(64 * k)
        img[y0:y0 + s, x0:x0 + s] = rgb(q) if q else 0.88 * rgb(P["c3"]) + 0.12 * rgb(P["c1"]) if name == "strut" else rgb(P[name])
    return (np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)


def r_w(r):
    return r[2] - r[0]


def r_h(r):
    return r[3] - r[1]


def tex_uv(region, P):
    """Coordenadas de textura (px / TEX, desde arriba) de puntos de pintura P (n, 2) en una zona o en una muestra lisa."""
    P = np.asarray(P, float).reshape(-1, 2)
    if region in RECT:
        r = RECT[region]
        q = np.clip(P, 0, 1)
        return np.c_[r[0] + 2 + q[:, 0] * (r_w(r) - 4), r[1] + 2 + q[:, 1] * (r_h(r) - 4)] / TEX
    i = list(SWATCH).index(region)
    return np.tile([((i % 16) * 64 + 32) / TEX, (896 + 64 * (i // 16) + 32) / TEX], (len(P), 1))


# ----------------------------------------------------------------------------------------------------------- mallas
def _tri_volume(V, F):
    s = 0.0
    for f, _ in F:
        P = V[list(f)]
        for i in range(1, len(f) - 1):
            s += float(P[0] @ np.cross(P[i], P[i + 1]))
    return s / 6


class Mesh:
    """Objetos con nombre. Cada pieza: V (n, 3) mm del avión, caras [(índices, zona)] y P (n, 2) = coordenadas de pintura."""

    def __init__(self):
        self.o = OrderedDict()                                 # nombre → [(V, F, P, arista)]

    def add(self, name, V, F, P=None, crease=40.0, closed=True, both=False, left=None):
        """closed: orienta la pieza hacia fuera por su volumen. both: añade la izquierda (espejo) con el nombre `left` (o el mismo)."""
        V = np.asarray(V, float)
        P = np.zeros((len(V), 2)) if P is None else np.asarray(P, float)
        G = []
        for f, r in F:                                         # sin vértices repetidos ni caras sin área
            q = [f[0]]
            for i in f[1:]:
                if np.linalg.norm(V[i] - V[q[-1]]) > 1e-3:
                    q.append(i)
            if len(q) > 1 and np.linalg.norm(V[q[0]] - V[q[-1]]) <= 1e-3:
                q.pop()
            if len(q) < 3:
                continue
            A = sum(np.cross(V[q[i]] - V[q[0]], V[q[i + 1]] - V[q[0]]) for i in range(1, len(q) - 1))
            if np.linalg.norm(A) < 1e-3:
                continue
            for j in range(len(q)):                            # PicaSim saca la normal de los 3 primeros vértices: que no estén alineados
                a, b, c = (V[q[(j + m) % len(q)]] for m in range(3))
                n = np.cross(b - a, c - a)
                if float(n @ A) > 1e-9 and np.linalg.norm(n) > 0.02 * np.linalg.norm(b - a) * np.linalg.norm(c - a):
                    q = q[j:] + q[:j]
                    break
            G.append((tuple(q), r))
        if not G:
            return
        if closed and _tri_volume(V, G) < 0:
            G = [(f[::-1], r) for f, r in G]
        self.o.setdefault(name, []).append((V, G, P, crease))
        if both:
            self.o.setdefault(left or name, []).append((V * (1.0, -1.0, 1.0), [(f[::-1], r) for f, r in G], P, crease))

    # --- formas
    def loft(self, name, rings, region, P=None, caps=("fan", "fan"), cap_region=None, crease=40.0, **kw):
        """Piel entre anillos cerrados de K puntos. region: zona, o función (tramo, k) → zona. P: lista de (K, 2)."""
        K, n = len(rings[0]), len(rings)
        V = np.vstack(rings)
        F = []
        for i in range(n - 1):
            for k in range(K):
                q = (k + 1) % K
                F.append(((i * K + k, i * K + q, (i + 1) * K + q, (i + 1) * K + k), region(i, k) if callable(region) else region))
        cr = cap_region or (region(0, K - 1) if callable(region) else region)
        for a, how, fl in ((0, caps[0], True), ((n - 1) * K, caps[1], False)):
            if how == "fan":
                f = [tuple(range(K))]
            elif how == "strip":                               # perfil: tiras entre extradós e intradós
                f = [(i, i + 1, K - 2 - i, K - 1 - i) for i in range(K // 2) if i + 1 < K - 2 - i] + ([(K // 2 - 1, K // 2, K // 2 + 1)] if K % 2 else [])
            else:
                f = []
            for q in f:
                q = tuple(a + j for j in q)
                F.append((q[::-1] if fl else q, cr))
        self.add(name, V, F, None if P is None else np.vstack(P), crease, **kw)

    def tube(self, name, pts, r, region="metal", n=6, **kw):
        for a, b in zip(pts[:-1], pts[1:]):
            a, b = np.asarray(a, float), np.asarray(b, float)
            ln = np.linalg.norm(b - a)
            if ln < 0.5:
                continue
            u = (b - a) / ln
            p = np.cross(u, (0, 0, 1.0) if abs(u[2]) < .9 else (1.0, 0, 0))
            p /= np.linalg.norm(p)
            q = np.cross(u, p)
            an = 2 * np.pi * np.arange(n) / n
            ring = r * (np.cos(an)[:, None] * p + np.sin(an)[:, None] * q)
            self.loft(name, [a + ring, b + ring], region, **kw)

    def box(self, name, lo, hi, region, **kw):
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        R = lambda x: np.array([(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)], float)
        self.loft(name, [R(x0), R(x1)], region, crease=20.0, **kw)

    def bar(self, name, p, q, w, t, region="strut", **kw):
        """Montante de perfil plano: ancho w a lo largo de X, grueso t, de p a q."""
        p, q = np.asarray(p, float), np.asarray(q, float)
        u = (q - p) / max(np.linalg.norm(q - p), 1e-9)
        ex = np.array([1.0, 0, 0]) - u * u[0]
        ex = ex / np.linalg.norm(ex) if np.linalg.norm(ex) > .1 else np.array([0, 0, 1.0])
        ey = np.cross(u, ex)
        S = [(-.5, 0), (-.25, .5), (.3, .4), (.5, 0), (.3, -.4), (-.25, -.5)]
        ring = np.array([ex * a * w + ey * b * t for a, b in S])
        self.loft(name, [p + ring, q + ring], region, crease=50.0, **kw)

    # --- salida
    def triangles(self):
        return sum(len(f) - 2 for L in self.o.values() for _, F, _, _ in L for f, _ in F)

    def parts(self):
        return [(n, V, F, P, c) for n, L in self.o.items() for V, F, P, c in L]

    def ac(self, texture):
        """Texto del archivo .ac (AC3D) en metros."""
        out = ["AC3Db", 'MATERIAL "pintura" rgb 1 1 1  amb 0.2 0.2 0.2  emis 0 0 0  spec 0.2 0.2 0.2  shi 40  trans 0']
        P = [q for q in self.parts() if len(q[2])]
        chunks = []
        for n, V, F, UV, c in P:                               # PicaSim compara cada cara con todas las de su objeto: trozos pequeños
            step = 1400
            for a in range(0, len(F), step):
                chunks.append((n, V, F[a:a + step], UV, c))
        out += ["OBJECT world", f"kids {len(chunks)}"]
        for n, V, F, UV, c in chunks:
            used = sorted({i for f, _ in F for i in f})
            ix = {j: i for i, j in enumerate(used)}
            W = V[used][:, [1, 2, 0]] / 1000.0
            out += ["OBJECT poly", f'name "{n}"', f'texture "{texture}"', f"crease {c:.1f}", f"numvert {len(W)}"]
            out += ["%.5f %.5f %.5f" % tuple(p) for p in W]
            out.append(f"numsurf {len(F)}")
            for f, r in F:
                T = tex_uv(r, UV[list(f)])
                out += ["SURF 0x10", "mat 0", f"refs {len(f)}"]
                out += ["%d %.5f %.5f" % (ix[i], t[0], 1 - t[1]) for i, t in zip(f, T)]
            out.append("kids 0")
        return "\n".join(out) + "\n"

    def picture(self, tex, size=256, yaw=-38.0, pitch=24.0, bg=((214, 232, 246), (244, 248, 251)), ss=2):
        """Vista 3D sencilla (con profundidad y textura, en numpy) para la miniatura. yaw/pitch en grados."""
        from PIL import Image, ImageDraw
        N = size * ss
        im = Image.new("RGB", (N, N))
        dr = ImageDraw.Draw(im)
        for y in range(0, N, ss):
            t = y / N
            dr.rectangle([0, y, N, y + ss], fill=tuple(int(a + (b - a) * t) for a, b in zip(*bg)))
        a, b = math.radians(yaw), math.radians(pitch)
        fwd = np.array([math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)])       # del avión a la cámara
        fwd = fwd * (-1.0, -1.0, 1.0)
        rt = np.cross((0, 0, 1.0), fwd) if abs(fwd[2]) < .999 else np.array([0, 1.0, 0])
        rt /= np.linalg.norm(rt)
        up = np.cross(fwd, rt)
        M = np.stack([rt, up, fwd])
        L = np.array([-.35, .25, .9]) / np.linalg.norm([.35, .25, .9])
        T = tex.astype(float) / 255
        items, lo, hi = [], np.array([1e9, 1e9]), np.array([-1e9, -1e9])
        for n, V, F, UV, c in self.parts():
            Q = V @ M.T
            lo, hi = np.minimum(lo, Q[:, :2].min(0)), np.maximum(hi, Q[:, :2].max(0))
            items.append((V, F, UV, Q))
        k = 0.92 * N / max(hi - lo)
        mid = (lo + hi) / 2
        A, D = np.asarray(im, float) / 255.0, np.full((N, N), -1e9)
        for V, F, UV, Q in items:
            S = np.c_[N / 2 + (Q[:, 0] - mid[0]) * k, N / 2 - (Q[:, 1] - mid[1]) * k, Q[:, 2]]
            for f, r in F:
                i = list(f)
                nn = np.cross(V[i[1]] - V[i[0]], V[i[2]] - V[i[0]])
                ln = np.linalg.norm(nn)
                if ln < 1e-9 or nn @ fwd <= 0:                 # sólo caras de frente, como PicaSim
                    continue
                uv = tex_uv(r, UV[i])
                sh = 0.62 + 0.38 * max(0.0, float(nn @ L) / ln)
                for j in range(1, len(i) - 1):
                    (ax, ay, az), (bx, by, bz), (cx_, cy, cz) = S[i[0]], S[i[j]], S[i[j + 1]]
                    x0, x1 = max(int(min(ax, bx, cx_)), 0), min(int(max(ax, bx, cx_)) + 2, N)
                    y0, y1 = max(int(min(ay, by, cy)), 0), min(int(max(ay, by, cy)) + 2, N)
                    det = (bx - ax) * (cy - ay) - (cx_ - ax) * (by - ay)
                    if x1 <= x0 or y1 <= y0 or abs(det) < 1e-9:
                        continue
                    gx, gy = np.arange(x0, x1) + .5 - ax, (np.arange(y0, y1) + .5 - ay)[:, None]
                    p, q = (gx * (cy - ay) - gy * (cx_ - ax)) / det, (gy * (bx - ax) - gx * (by - ay)) / det
                    z = az + p * (bz - az) + q * (cz - az)
                    m = (p >= -1e-6) & (q >= -1e-6) & (p + q <= 1 + 1e-6) & (z > D[y0:y1, x0:x1])
                    if not m.any():
                        continue
                    t = uv[0] + p[m][:, None] * (uv[j] - uv[0]) + q[m][:, None] * (uv[j + 1] - uv[0])
                    D[y0:y1, x0:x1][m] = z[m]
                    A[y0:y1, x0:x1][m] = T[np.clip((t[:, 1] * T.shape[0]).astype(int), 0, T.shape[0] - 1), np.clip((t[:, 0] * T.shape[1]).astype(int), 0, T.shape[1] - 1)] * sh
        return Image.fromarray((np.clip(A, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)


# ----------------------------------------------------------------------------------------------------------- mandos
LABELS = {"aileron": "Aleron", "flap": "Flap", "flaperon": "Flaperon", "elevon": "Elevon", "spoiler": "Spoiler", "elevator": "Elevador", "rudder": "Timon"}


def controls(d, F, surfs):
    """Mandos del avión: [{'surf', 'type', 'sa', 'sb', 'hinge', 'gap', 'hf' (s → X, resto), 'name', 'servo'}], lado derecho (o único)."""
    out, warns = [], []
    isfw = fw.is_fw(d)
    v3 = ac.is_v3(d)
    cnt = {}
    for k, s in surfs.items():
        lst = []
        if k in ac.WING_KINDS and isinstance(d[k].get("controls"), list):
            lst = cx.wing_controls(d, s, F, warns, k, surfs if v3 else None)
        elif isfw:
            c = fw.elevon_ctrl(d, s, warns)
            lst = [dict(c, type="elevon", servo=d["wing"]["elevons"].get("servo"))] if c else []
        else:
            other = {"htail": surfs.get("vtail"), "vtail": surfs.get("htail")}.get(k)
            c = ac._ctrl_v3(k, d, s, F, surfs, warns) if v3 else ac._ctrl_params(k, d, s, F, other, warns)
            sv = ((d[k].get({"htail": "elevator", "vtail": "rudder"}.get(k, "ailerons"))) or {}).get("servo")
            typ = {"htail": "elevator", "vtail": "rudder"}.get(k, "aileron")
            lst = [dict(c, type=typ, servo=sv)] if c else []
        for c in lst:
            hf, _ = s.hinge_fn(c["sa"], max(c["sb"], c["sa"] + 1), c["hinge"])
            lab = LABELS[c["type"]] + ("" if k in ("wing", "htail", "vtail") else k[-1])
            cnt[lab] = cnt.get(lab, 0) + 1
            out.append({"surf": k, "type": c["type"], "sa": float(c["sa"]), "sb": float(c["sb"]), "hinge": float(c["hinge"]), "gap": float(c["gap"]),
                        "hf": hf, "name": lab + (f"_{cnt[lab]}" if cnt[lab] > 1 else ""), "servo": c.get("servo") or {"on": False}})
    return out


def hinge_frac(s, c, y):
    """Fracción de cuerda de la bisagra en la estación y (mm)."""
    if c["type"] == "spoiler":
        return c["hinge"]
    t = y / s.L
    return min(max((c["hf"](y)[0] - s.xle(t)) / s.chord(t), 0.05), 0.98)


def hinge_line(s, c):
    """(P1, P2) de la bisagra en el mundo, lado derecho, de la raíz a la punta (mm)."""
    out = []
    for y in (c["sa"], c["sb"]):
        t = y / s.L
        if c["type"] == "spoiler":
            zm, th = s.mid(t, c["hinge"])
            p = s.place(t, [[c["hinge"] * s.chord(t), zm + th / 2]])
        else:
            X, q = c["hf"](y)
            p = [[X, q, s.z0 + y]] if s.vert else [[X, y, q]]
        out.append(s.to_world(np.array(p, float))[0])
    return out


# ----------------------------------------------------------------------------------------------------------- superficies impresas
def _foil(s, y, f0, f1, m, nose=False):
    """Anillo del perfil entre las fracciones f0 y f1: extradós f1→f0 (+ punta si nose), intradós f0→f1. → (puntos mundo, pintura)"""
    t = min(max(y / s.L, 0.0), 1.0)
    c = s.chord(t)
    xs, zu, zl = s.af(t)
    g = 0.5 * (1 - np.cos(np.pi * np.arange(m) / (m - 1))) if f0 <= 0 else np.linspace(0, 1, m)
    f = f0 + (f1 - f0) * g
    U, B = np.interp(f, xs, zu) * c, np.interp(f, xs, zl) * c
    if f0 <= 0:
        P = np.r_[np.c_[f[::-1] * c, U[::-1]], np.c_[f[1:] * c, B[1:]]]
        q = np.r_[f[::-1], f[1:]]
    else:
        P = np.r_[np.c_[f[::-1] * c, U[::-1]], [[(f0 - 0.012) * c if nose else f0 * c, (U[0] + B[0]) / 2]], np.c_[f * c, B]]
        q = np.r_[f[::-1], f0, f]
    return s.to_world(s.place(t, P)), np.c_[np.full(len(q), t), q]


def _cuts(s, cs, lo=0.0):
    ys = {lo, s.L} | {n[0] for n in s.nodes if lo < n[0] < s.L}
    if getattr(s, "k", None):
        ys.add(s.k[0])
    for c in cs:
        ys |= {c["sa"], c["sb"]}
    ys = sorted(ys)
    out = [ys[0]]
    for y in ys[1:]:
        if y - out[-1] > 0.6:
            out.append(y)
    return out


def _uniform(s):
    return not s.tw and s.afr is s.aft


def surface(M, s, cs, body="Avion", kind=None, m=15):
    """Superficie (los dos lados) con sus mandos aparte."""
    kind = kind or ("fin" if s.vert else "wing")
    both = s.sides == 2
    top, bot = ("fin", "fin") if kind == "fin" else ("wing_top", "wing_bot")
    ys = _cuts(s, cs)
    start = 0.0
    if s.roll and not s.vert:                                   # cola en V: las dos mitades se juntan en Y = 0
        start = 0.0
    for a, b in zip(ys[:-1], ys[1:]):
        mid = (a + b) / 2
        c = next((q for q in cs if q["type"] != "spoiler" and q["sa"] - .5 <= mid <= q["sb"] + .5), None)
        n = 1 if _uniform(s) or b - a < 0.12 * s.L else max(2, int(round((b - a) / s.L * 8)))
        Y = np.linspace(a, b, n + 1)
        g0 = c["gap"] / 2 if c else 0
        R, P = zip(*[_foil(s, y, 0.0, hinge_frac(s, c, y) - g0 / s.chord(y / s.L) if c else 1.0, m) for y in Y])
        half = m - 1
        reg = lambda i, k: top if k < half else bot
        M.loft(body, R, reg, P, caps=("strip", "strip"), cap_region=bot, both=both)
        if c:
            Yc = np.linspace(a + (0.6 if a <= c["sa"] + 1 else 0), b - (0.6 if b >= c["sb"] - 1 else 0), n + 1)
            R, P = zip(*[_foil(s, y, hinge_frac(s, c, y) + g0 / s.chord(y / s.L), 1.0, 4, True) for y in Yc])
            r2 = lambda i, k: top if k < 4 else bot
            nm = "Mando_" + c["name"]
            M.loft(nm + ("_R" if both else ""), R, r2, P, caps=("strip", "strip"), cap_region=bot, both=both, left=nm + "_L")
    for c in cs:
        if c["type"] == "spoiler":                              # tapa del extradós, medio milímetro por encima
            R, P = [], []
            for y in (c["sa"], c["sb"]):
                t = y / s.L
                ch = s.chord(t)
                xs, zu, zl = s.af(t)
                f = np.linspace(c["hinge"], c["hinge"] + cx.SPOILER_W, 3)
                z = np.interp(f, xs, zu) * ch + 0.4
                R.append(s.to_world(s.place(t, np.r_[np.c_[f[::-1] * ch, z[::-1] + .5], np.c_[f * ch, z]])))
                P.append(np.c_[np.full(6, t), np.r_[f[::-1], f]])
            nm = "Mando_" + c["name"]
            M.loft(nm + "_R", R, "c3", P, caps=("strip", "strip"), crease=30, both=True, left=nm + "_L")


# ----------------------------------------------------------------------------------------------------------- cuerpos
PH = 2 * np.pi * (np.arange(32) + .5) / 32


def body_ring(F, X, ph=PH):
    if hasattr(F, "prof"):
        y, z = F._pts(F.prof(X)[0], np.cos(ph), np.sin(ph))
        return np.c_[np.full(len(ph), float(X)), y, z]
    return np.array([F.ring_point(X, 0.0, a) for a in ph])


def body_z(F, X):
    """(techo, panza) del cuerpo en X."""
    if hasattr(F, "top"):
        return F.top(X), F.bot(X)
    return F.H / 2, F.H / 2 - 2 * F.ab(X)[1]


def body_stations(F, n=34, X0=0.0, X1=None):
    """Estaciones donde poner anillos: más juntas donde la forma cambia, con los escalones exactos."""
    X1 = F.Ln if X1 is None else X1
    g = np.unique(np.r_[np.linspace(X0, X1, 160), X0 + np.geomspace(.4, .2 * (X1 - X0), 20), X1 - np.geomspace(.4, .2 * (X1 - X0), 20)])
    A = np.array([np.r_[body_ring(F, x, PH[:7]).ravel()[[1, 2, 10, 11, 19, 20]], body_z(F, x)] for x in g])
    keep = {0, len(g) - 1}
    while len(keep) < n:                                        # va añadiendo el punto donde peor sigue la curva
        ks, best = sorted(keep), (0.05, None)
        for i, j in zip(ks[:-1], ks[1:]):
            if j - i < 2:
                continue
            t = ((g[i + 1:j] - g[i]) / (g[j] - g[i]))[:, None]
            e = np.abs(A[i + 1:j] - (A[i] + (A[j] - A[i]) * t)).max(1)
            q = int(np.argmax(e))
            if e[q] > best[0]:
                best = (float(e[q]), q + i + 1)
        if best[1] is None:
            break
        keep.add(best[1])
    return [float(g[k]) for k in sorted(keep)]


def body_loft(M, F, region, name="Avion", n=44, at=(0, 0, 0), flip=False, ph=PH, cap_region=None, u=(0.0, 1.0), **kw):
    R, P = [], []
    for X in body_stations(F, n):
        q = body_ring(F, X, ph)
        zt, zb = body_z(F, X)
        v = np.clip((q[:, 2] - zb) / max(zt - zb, 1e-6), 0, 1)
        P.append(np.c_[np.full(len(q), u[0] + (u[1] - u[0]) * X / F.Ln), v])
        if flip:
            q = np.c_[F.Ln - q[:, 0], q[:, 1:]]
        R.append(q + np.asarray(at, float))
    M.loft(name, R, region, P, cap_region=cap_region, **kw)


def _dome(M, D, region="glass"):
    R = []
    ph = np.pi * np.arange(11) / 10
    for u in (0, .04, .1, .18, .28, .4, .52, .65, .78, .9, .97, 1):
        X = D.x0 + u * D.ln
        aw, zb, zt, n = D.base_top(X)
        c, s = np.cos(ph), np.abs(np.sin(ph))
        y, z = aw * np.sign(c) * np.abs(c) ** (2 / n), zb + (max(zt, zb + .3) - zb) * s ** (2 / n)
        R.append(np.r_[np.c_[np.full(11, X), y, z], [[X, -aw, zb - 3], [X, aw, zb - 3]]])
    M.loft("Avion", R, region, crease=55)


def _patch(M, P, region, up):
    """Pegatina: polígono convexo sobre la piel (cara única hacia `up`)."""
    P = np.asarray(P, float)
    n = sum(np.cross(P[i] - P[0], P[i + 1] - P[0]) for i in range(1, len(P) - 1))
    F = tuple(range(len(P)))
    M.add("Avion", P, [(F if n @ np.asarray(up, float) > 0 else F[::-1], region)], closed=False)


def _windows(M, d, F, B):
    side, fr = B.window_polys(d, F)
    for Q in side:
        zc = Q.mean(0)
        R = [np.r_[q, 0] for q in Q]
        for sg in (1, -1):
            P = np.array([(x, sg * (F.half_w(x, z) + 1.0), z) for x, z, _ in R])
            c = np.array([zc[0], sg * (F.half_w(zc[0], zc[1]) + 1.0), zc[1]])
            for i in range(len(P)):
                _patch(M, [P[i], P[(i + 1) % len(P)], c], "glass", (0, sg, 0))
    if fr:
        for Q in fr["polys"]:
            pts = []
            for y, z in Q:
                a, b = fr["x0"], fr["x1"]
                for _ in range(24):                             # X donde la piel tiene ese semiancho a esa altura
                    m = (a + b) / 2
                    a, b = (m, b) if F.half_w(m, z) < abs(y) else (a, m)
                pts.append((b - 1.2, y, z + .4))
            _patch(M, pts, "glass", (-1, 0, .3))


def _wheel(M, x, y, z, D, w, **kw):
    n, r = 18, D / 2
    an = 2 * np.pi * np.arange(n) / n
    ring = lambda yy, rr: np.c_[x + rr * np.cos(an), np.full(n, yy), z + rr * np.sin(an)]
    M.loft("Avion", [ring(y - w / 2, .80 * r), ring(y - w / 4, r), ring(y + w / 4, r), ring(y + w / 2, .80 * r)], "tyre", cap_region="hub", crease=60, **kw)


def _prop(M, name, x, y, z, D, dir_, left=False):
    """Hélice de 2 palas (dir −1 = delante del motor, tira; +1 = detrás, empuja) y su cono."""
    R = D / 2
    for a in (0.0, math.pi):
        rings = []
        for q in (.10, .25, .5, .75, .93, 1.0):
            r = q * R
            c = R * np.interp(q, [.1, .3, .5, .8, 1.0], [.10, .19, .20, .15, .06])
            be = math.atan2(0.5 * D, 2 * math.pi * r)
            t = max(.10 * c, .8)
            S = np.array([(-.45, 0), (0, .5), (.55, 0), (0, -.5)]) * (c, t)
            ax, tg = S[:, 0] * math.sin(be) + S[:, 1] * math.cos(be), S[:, 0] * math.cos(be) - S[:, 1] * math.sin(be)
            P = np.c_[x + dir_ * 0 + ax, tg, np.full(4, r)]
            ca, sa = math.cos(a), math.sin(a)
            rings.append(np.c_[P[:, 0], y + P[:, 1] * ca - P[:, 2] * sa, z + P[:, 1] * sa + P[:, 2] * ca])
        M.loft(name, rings, "prop", crease=50)
    an = 2 * np.pi * np.arange(12) / 12
    rs = .075 * D + 2
    ring = lambda xx, rr: np.c_[np.full(12, xx), y + rr * np.cos(an), z + rr * np.sin(an)]
    M.loft(name, [ring(x - dir_ * .3 * rs, rs), ring(x + dir_ * .8 * rs, .8 * rs), ring(x + dir_ * 1.6 * rs, .12 * rs)], "c2", crease=60)


def engines(d, F, surfs):
    """Motores del avión en el mundo, uno por hélice o turbina: [{'kind', 'x' (cara), 'xp' (hélice), 'y', 'z', 'dir', 'D', 'name'}]."""
    from mech3d import aircraft_body as B
    out = []
    if fw.is_fw(d):
        m = d["motor"]
        if m["mount"] == "pusher":
            s, w = surfs["wing"], d["wing"]
            x, z = w["x"] + m["x_frac"] * w["root_chord"], float(s.point(0.0, m["x_frac"])[2])
            out.append({"kind": "prop", "x": x + 3, "xp": x + 3 + m["len"] + 5, "y": 0.0, "z": z, "dir": 1, "D": m["prop_d"], "len": m["len"]})
    elif not ac.is_v3(d):
        if F is not None and d["fuselage"]["firewall"]["on"]:
            out.append({"kind": "prop", "x": 0.0, "xp": -31.0, "y": 0.0, "z": F.zc(0.0), "dir": -1, "D": None, "len": 26.0})
    else:
        e = d.get("engines") or {}
        for m in B.motors(d, F, surfs):
            for sg in ((1, -1) if m["sides"] == 2 else (1,)):
                if m["kind"] == "prop":
                    out.append({"kind": "prop", "x": m["x"], "xp": m["prop_x"], "y": sg * m["y"], "z": m["z"], "dir": m["dir"], "D": e["prop_d"], "len": e["motor_len"]})
                else:
                    n = m["n"]
                    out.append({"kind": "edf", "x": n["x"] + .33 * n["N"], "xp": n["x"] + n["N"], "y": sg * m["y"], "z": m["z"], "dir": -1, "D": e["edf_d"], "len": .4 * n["N"]})
        g = B.edf_data(d, F) if F is not None else None
        if g:
            out.append({"kind": "edf", "x": g["x"] + g["len"] / 2, "xp": F.Ln, "y": 0.0, "z": g["z"], "dir": -1, "D": g["D"], "len": g["len"]})
    for i, q in enumerate(out):
        q["name"] = ("Motor" if q["kind"] == "prop" else "Turbina") + (str(i + 1) if len(out) > 1 else "")
    return out


def _struts(M, d, F, surfs, B, region="strut"):
    st = d.get("struts") or {}
    for m in B.strut_data(d, F, surfs):
        if m["kind"] == "wing":
            M.bar("Avion", m["bot"], (m["top"][0], m["top"][1], m["top"][2] + 1), st["chord"], st["t"] + 1, region, both=True)
            continue
        f, y = B._strut_feet(d, F, m), m["y"]
        hi = [np.array([x, y, z + 1.5]) for x, z in f["hi"]]
        lo = [np.array([x, y, z - 1.5]) for x, z in f["lo"]]
        k = m["kind"]
        if len(lo) == 1:
            L = [(lo[0], hi[0]), (lo[0], hi[1])]
        elif k == "X":
            L = [(lo[0], hi[1]), (lo[1], hi[0])]
        elif k == "I":
            L = [((lo[0] + lo[1]) / 2, (hi[0] + hi[1]) / 2)]
        else:
            L = [(lo[0], hi[0]), (lo[1], hi[1]), (lo[1], hi[0])]
        for p, q in L:
            M.bar("Avion", p, q, st["chord"] * (2.4 if k == "I" else 1), st["t"] + .5, region, both=True)


def _gear(M, d, F, surfs, B, foam=False):
    """Tren, patines y flotadores."""
    g = B.gear_layout(d, F, surfs)
    if not g:
        return
    r = d["gear"]
    for w in g["wheels"]:
        both = w["id"] == "wheel_R"
        leg = B._profile_leg(F, w) if getattr(F, "kind", "") == "profile" else w["leg"]
        M.tube("Avion", leg, max(r["wire_d"] / 2, 1.2), "metal", both=both)
        if w.get("leg2"):
            M.tube("Avion", w["leg2"], max(r["wire_d"] / 2, 1.2), "metal", both=both)
        _wheel(M, w["x"], w["y"], w["z"], w["D"], w["w"], both=both)
        if r.get("spats") and both:
            D, wb = w["D"], w["w"] + 9
            R = []
            for u, h, b in ((0, .05, .1), (.12, .55, .7), (.3, .85, 1), (.5, .86, 1), (.75, .5, .62), (1, .06, .08)):
                an = 2 * np.pi * np.arange(12) / 12
                R.append(np.c_[np.full(12, w["x"] - .75 * D + 1.75 * D * u), w["y"] + b * wb / 2 * np.cos(an), w["z"] + .16 * D + h * .5 * D * np.sin(an)])
            M.loft("Avion", R, "c1" if not foam else "board", crease=60, both=True)
    if g.get("skid_x") is not None and getattr(F, "kind", "") != "profile":
        X = g["skid_x"]
        zb = F.bot(X)
        R = [np.array([(X - 22, y, zb + 4), (X + 8, y, zb + 4), (X + 7, y, zb - 14), (X - 1, y, zb - 14)]) for y in (-3, 3)]
        M.loft("Avion", R, "strut", crease=20)
    if g["kind"] == "skid":
        Xs = np.linspace(g["x0"], g["x1"], 7)
        dr = 9 * np.minimum(1, np.minimum(np.linspace(0, 1, 7) / .16, np.linspace(1, 0, 7) / .22))
        zz = np.array([F.bot(x) for x in Xs])
        M.loft("Avion", [np.array([(x, -3, z + 4), (x, 3, z + 4), (x, 3, z - q - .5), (x, -3, z - q - .5)]) for x, z, q in zip(Xs, zz, dr)], "strut", crease=25)
    if foam:
        return
    if g["kind"] == "floats":
        f = g["float"]
        body_loft(M, B.float_body(f["L"], f["w"], f["h"]), "float", n=18, at=(f["x"], f["y"], f["zm"]), ph=PH[::2], both=True)
        for l in B.float_legs(d, F, g)[0]:
            M.bar("Avion", (l["X"], l["yi"], l["zi"] + 3), (l["X"], l["yo"], l["zo"] - 2), 16, 5, both=True)
    if g.get("tip"):
        t = g["tip"]
        body_loft(M, B.float_body(t["L"], t["w"], t["h"]), "float", n=16, at=(t["x"], t["y"], t["zm"]), ph=PH[::2], both=True)
        M.bar("Avion", (t["x"] + .45 * t["L"], t["y"], t["zm"]), (t["x"] + .45 * t["L"], t["y"], t["zw"] + 2), 18, 5, both=True)


def _nacelles(M, d, F, surfs, B):
    for n in B.nacelles(d, F, surfs):
        both, at = n["sides"] == 2, (n["x"], n["y"], n["z"])
        body_loft(M, n["body"], "cowl", n=16, at=at, flip=bool(n.get("push")), ph=PH[::2], cap_region="dark", both=both)
        if n["kind"] == "pylon":
            X, z0, z1 = n["x"] + .45 * n["N"], n["zb"] - 3, n["z"]
            an = 2 * np.pi * np.arange(12) / 12
            if n.get("fair"):                                   # pilón carenado: ancho abajo
                M.loft("Avion", [np.c_[x + a * np.cos(an), t * np.sin(an), np.full(12, z)] for z, (x, a, t) in ((z0, B.amphi.pylon_at(n, z0)), (z1, B.amphi.pylon_at(n, z1)))], "strut", crease=60)
                continue
            M.loft("Avion", [np.c_[X + n["cp"] / 2 * np.cos(an), n["tp"] / 2 * np.sin(an), np.full(12, z)] for z in (z0, z1)], "strut", crease=60)
        elif n["kind"] == "edf":
            xa, xb = n["x"] + .30 * n["N"], n["x"] + .92 * n["N"]
            if n.get("mount") == "wing":
                z1 = float(n["surf"].wpoint(n["s"] / n["surf"].L, .35)[2])
                M.box("Avion", (xa, n["y"] - 3, n["z"]), (xb, n["y"] + 3, z1), "strut", both=True)
            else:
                M.box("Avion", (xa, .5 * F.W * .3, n["z"] - 3), (xb, n["y"], n["z"] + 3), "strut", both=True)


def printed(d, raw, F, surfs, ctr, eng):
    """Modelo del avión impreso."""
    from mech3d import aircraft_body as B
    M = Mesh()
    isfw, v3 = fw.is_fw(d), ac.is_v3(d)
    for k, s in surfs.items():
        surface(M, s, [c for c in ctr if c["surf"] == k])
    if isfw:
        _fw_extras(M, d, surfs["wing"])
    W, ty = M, getattr(F, "ty", 0.0) if F is not None else 0.0
    if ty:                                                      # dos cuerpos: uno se dibuja aparte y se copia a los dos lados
        d, M = ac._twin().half(d), Mesh()
    if F is not None:
        lay = (d.get("engines") or {}).get("layout")
        body_loft(M, F, "fus", cap_region="dark" if lay == "edf" else None)
    if v3 and F is not None:
        c = d["fuselage"].get("cowl") or {}
        if c.get("kind", "none") != "none" and B.nose_motor(d, F):
            C, ln, _, _ = B._cowl_body(d, F)
            C.Ln = ln                                           # (sin el faldón, que va dentro del fuselaje)
            body_loft(M, C, "cowl", n=12, at=(-ln, 0, 0), cap_region="dark")
        D = B.canopy_dome(d, F)
        if D:
            _dome(M, D)
        ck = B.cockpit(d, F)
        if ck:
            an = 2 * np.pi * np.arange(16) / 16
            Q = [(ck["cx"] + ck["len"] / 2 * math.cos(a), ck["w"] / 2 * math.sin(a)) for a in an]
            P = [(x, y, F.z_at(x, y) + 1.0) for x, y in Q]
            c0 = (ck["cx"], 0, F.top(ck["cx"]) + 1.0)
            for i in range(16):
                _patch(M, [P[i], P[(i + 1) % 16], c0], "dark", (0, 0, 1))
            hx, hl, hw, hh = ck["head"]
            _dome(M, B.Dome(F, "headrest", hx, hl, hw, hh), "c1")
            x0, w, h = ck["x0"] + .10 * ck["len"], ck["w"], ck["h"]
            an = np.linspace(-np.pi / 2, np.pi / 2, 7)
            lo_ = np.array([(x0 - .36 * w * math.cos(a), .46 * w * math.sin(a)) for a in an])
            zt = F.top(max(ck["x0"], 1.0))
            for i in range(6):
                q = [np.r_[lo_[i], zt - 2], np.r_[lo_[i + 1], zt - 2], np.r_[lo_[i + 1] * .82 + (.18 * x0 + .55 * h, 0), zt + h], np.r_[lo_[i] * .82 + (.18 * x0 + .55 * h, 0), zt + h]]
                _patch(M, q, "glass", (-1, 0, 0)), _patch(M, q, "glass", (1, 0, 0))
        _windows(M, d, F, B)
        _nacelles(M, d, F, surfs, B)
        g = B.edf_data(d, F)
        if g:                                                   # tomas de aire a los lados
            R = []
            for v in (1, .8, .55, .3, 0):
                X = g["Xj"] - v * (g["Xj"] - g["Xi"])
                a, zm = F.prof(X)[0][:2]
                w_ = (g["Xj"] - X) / max(g["Xj"] - g["Xi"], 1)
                hh, out = g["hi"] / 2 * (1 - .4 * (1 - w_) ** 2), max(1 - (1 - w_) ** 2 * (3 - 2 * (1 - w_)), .02) * g["wi"]
                an = np.linspace(-np.pi / 2, np.pi / 2, 9)
                R.append(np.r_[[(X, .4 * a, zm - .03 * F.H - hh)], np.c_[np.full(9, X), a + out - (a * .25 + out) * (1 - np.abs(np.cos(an)) ** .6),
                                                                        zm - .03 * F.H + hh * np.sign(np.sin(an)) * np.abs(np.sin(an)) ** .6], [(X, .4 * a, zm - .03 * F.H + hh)]])
            M.loft("Avion", R, "c1", cap_region="dark", both=True, crease=45)
        _gear(M, d, F, surfs, B)
        if ty:
            _twice(W, M, ty)
            M = W
        _struts(M, d, F, surfs, B)
        b = B.boom_data(d, F, surfs)
        if b:
            M.tube("Avion", [(b["x0"], b["y"], b["z"]), (b["x1"], b["y"], b["z"])], b["d"] / 2, "dark", n=10, both=b["sides"] == 2, crease=60)
    _props(M, d, eng, bool(v3 and ((d["fuselage"].get("cowl") or {}).get("kind", "none") != "none")))
    return M


def _twice(M, N, ty):
    """Dos cuerpos: lo dibujado de uno (N, en Y = 0) pasa a M en +ty y en −ty."""
    for nm, L in N.o.items():
        for V, F, P, c in L:
            for sg in (1, -1):
                M.o.setdefault(nm, []).append((V + (0.0, sg * ty, 0.0), F, P, c))


def _props(M, d, eng, cowled=False):
    for e in eng:
        if e["kind"] != "prop":
            continue
        if not cowled:
            M.tube("Avion", [(e["x"], e["y"], e["z"]), (e["x"] + e["dir"] * e["len"], e["y"], e["z"])], 13.0, "metal", n=10, crease=60)
        _prop(M, "Helice_" + e["name"], e["xp"], e["y"], e["z"], e["D"], e["dir"])


def winglet_rings(d, s):
    """Secciones de la deriva derecha de un ala volante: [(cuerda, origen (BA), normal)] de abajo arriba."""
    W, w = d["winglets"], d["wing"]
    b2 = s.L
    O = np.array([fw.winglet_x0(d), b2, w["z"] + b2 * math.tan(math.radians(w["dihedral"]))])
    hd = (-fw.zl_min(w["tip_airfoil"] or w["airfoil"]) + .75 * abs(math.sin(math.radians(w["twist"])))) * w["tip_chord"] + 1
    ka = math.radians(W["cant"])
    n0, nk = np.array([0, 1.0, 0]), np.array([0, math.cos(ka), -math.sin(ka)])
    return [(W["root_chord"], O - (0, 0, hd), n0), (W["root_chord"], O, n0),
            (W["tip_chord"], O + (W["sweep"], W["height"] * math.sin(ka), W["height"] * math.cos(ka)), nk)]


def _fw_extras(M, d, s, foam=None):
    """Derivas y cápsula de un ala volante."""
    W = d["winglets"]
    if W["on"]:
        a = ac.get_airfoil(W["airfoil"])
        f = 0.5 * (1 - np.cos(np.pi * np.arange(9) / 8))
        za = np.maximum(np.interp(f, a["xs"], a["zu"]), 0)
        R, P, S = [], [], winglet_rings(d, s)
        H = S[-1][1][2] - S[0][1][2]
        for c, O, n in S:
            t = za * 2 * c if foam is None else np.full(9, float(foam))
            p = O + np.c_[f * c, np.zeros(9), np.zeros(9)]
            R.append(np.r_[(p + t[:, None] * n)[::-1], p])
            P.append(np.c_[np.full(18, (O[2] - S[0][1][2]) / H), np.r_[f[::-1], f]])
        M.loft("Avion", R, "fin" if foam is None else "c2", P, caps=("strip", "strip"), both=True, crease=40)
    p = d["pod"]
    if p["on"]:
        from mech3d import aircraft_pod
        zb = fw.pod_zb(d)
        R, P = [], []
        for u in (0, .04, .1, .17, .25, .5, .75, .9, 1) if not p.get("shape") else aircraft_pod.picks(p):
            X = p["x"] + u * p["length"]
            if foam is None:
                q = fw.pod_sec(p, X, zb, K=15) if not p.get("shape") else aircraft_pod.section(p, X, zb, 15)      # con forma elegida
            else:
                k = fw._pod_k(u)
                a, h = k * p["width"] / 2, k * p["height"]
                q = np.array([(X, a, zb), (X, a, zb + h), (X, -a, zb + h), (X, -a, zb)])
            R.append(q)
            P.append(np.c_[np.full(len(q), u), np.clip((q[:, 2] - zb) / p["height"], 0, 1)])
        M.loft("Avion", R, "fus" if foam is None else "board", P, crease=45 if foam is None else 20)


# ----------------------------------------------------------------------------------------------------------- foamboard
def foam_parts(d, foam_p):
    """Planchas de `foam_v3` colocadas en 3D → (piezas, contexto). Un avión clásico pasa también por ahí (sólo para dibujarlo)."""
    from mech3d import foamboard as fb, foam_v3 as f3
    ctx = fb._ctx()
    parts, _, _ = f3.build(d, foam_p, ctx)
    return parts, ctx


def as_v3(raw):
    """El mismo avión clásico obligado a pasar por el camino v3 (para tener sus planchas en 3D), sin cambiar ninguna medida."""
    f = dict(raw.get("fuselage") or {})
    e = "nose" if ((f.get("firewall") or {}).get("on", True)) else "none"
    w = dict(raw.get("wing") or {}, incidence=1e-6)
    return dict(raw, wing=w, engines={"layout": e}, gear={"kind": "none"}, struts={"on": False})


def foam(d, raw, F, surfs, ctr, eng, dv, parts):
    """Modelo de foamboard con las planchas de los planos. dv = diseño con el que se hicieron `parts` (= d si ya era v3)."""
    from mech3d import aircraft_body as B
    M = Mesh()
    if fw.is_fw(d):
        _foam_fw(M, d, surfs["wing"], ctr, parts)
        _props(M, d, eng)
        return M
    tip = max(abs(float(s.wpoint(1.0, .4)[1])) for k, s in surfs.items() if k in ac.WING_KINDS)
    for p in parts:
        for s in p.__dict__.get("sols", []):
            g = s.group or p.group
            if g in FOAM_HIDE:
                continue
            V, T, _ = s.mesh()
            V, F_ = _tidy(V, T)
            if _tri_volume(V, [(f, 0) for f in F_]) < 0:
                F_ = [f[::-1] for f in F_]
            nm, both, left = "Avion", s.both, None
            if g == "ctrl":
                c = _ctrl_of(p.id, V, ctr, surfs)
                if c is not None:
                    two = surfs[c["surf"]].sides == 2
                    nm, left = "Mando_" + c["name"] + ("_R" if two else ""), "Mando_" + c["name"] + "_L"
                    if two and not s.both:
                        if V[:, 1].min() < -5 and V[:, 1].max() > 5:
                            nm = "Mando_" + c["name"]           # timón de una sola pieza, de lado a lado
                        elif V[:, 1].mean() < 0:
                            nm = left
            reg = _foam_region(V, F_, g, surfs)
            M.add(nm, V, [(f, r) for f, r in zip(F_, reg)], np.c_[np.abs(V[:, 1]) / tip, np.full(len(V), .5)], crease=35.0, both=both, left=left)
    W, ty = M, getattr(F, "ty", 0.0) if F is not None else 0.0
    if ty:                                                      # (dos cuerpos: el tren de uno, a los dos lados)
        M = Mesh()
    if ac.is_v3(dv):
        _gear(M, dv, F, surfs, B, foam=True) if (d.get("gear") or {}).get("kind", "none") in ("skid",) else None
        for q in B.gear_layout(dv, F, surfs)["wheels"] if ac.is_v3(d) and (d.get("gear") or {}).get("kind") in ("tricycle", "taildragger") else ():
            leg = B._profile_leg(F, q) if getattr(F, "kind", "") == "profile" else q["leg"]
            M.tube("Avion", leg, max(d["gear"]["wire_d"] / 2, 1.2), "metal", both=q["id"] == "wheel_R")
    if ty:
        _twice(W, M, ty)
        M = W
    if ac.is_v3(d) and F is not None:
        b = B.boom_data(d, F, surfs)
        if b and not any(p.group == "boom" for p in parts):
            M.tube("Avion", [(b["x0"], b["y"], b["z"]), (b["x1"], b["y"], b["z"])], b["d"] / 2, "dark", n=10, both=b["sides"] == 2, crease=60)
        for e in eng:
            if e["kind"] == "edf" and abs(e["y"]) > 1:
                M.tube("Avion", [(e["x"] - e["len"], e["y"], e["z"]), (e["x"] + e["len"], e["y"], e["z"])], e["D"] / 2 + 2, "dark", n=16, crease=60)
    _props(M, d, eng)
    return M


def _tidy(V, T):
    """Une vértices repetidos (la malla de los planos los trae sueltos) y quita triángulos vacíos."""
    q, ix = np.unique(np.round(V, 2), axis=0, return_inverse=True)
    T = ix.reshape(-1)[np.asarray(T, int)]
    return q, [tuple(int(i) for i in t) for t in T if len(set(t.tolist())) == 3]


def _ctrl_of(pid, V, ctr, surfs):
    """Mando al que pertenece un trozo de plancha, por la pieza de la que sale y por su sitio."""
    k = "htail" if pid.startswith(("htail", "vee")) else "vtail" if pid.startswith("vtail") else pid.split("_")[0]
    cs = [c for c in ctr if c["surf"] == k and c["type"] != "spoiler"]
    if len(cs) < 2:
        return cs[0] if cs else None
    s = surfs[k]
    y = float(np.mean(np.abs(V[:, 1])))
    y = s.station_at(y) if not s.vert else float(V[:, 2].mean()) - s.z0
    return min(cs, key=lambda c: max(c["sa"] - y, y - c["sb"], 0) + abs((c["sa"] + c["sb"]) / 2 - y) * 1e-3)


def _foam_region(V, F, g, surfs):
    """Aspecto de foamboard: cartón blanco, canto crema, panza más oscura, y cinta de color en los mandos y las puntas."""
    if g == "wheel":
        return ["tyre"] * len(F)
    if g in ("strut", "boom"):
        return ["wood" if g == "strut" else "board"] * len(F)
    I = np.array(F)
    n = np.cross(V[I[:, 1]] - V[I[:, 0]], V[I[:, 2]] - V[I[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    out = []
    for m in n:
        if g == "ctrl":
            out.append("c2" if m[2] > -.5 else "c3")
        elif g == "wing":
            out.append("wing_top" if m[2] > -.3 else "wing_bot")
        elif g == "htail":
            out.append("board" if m[2] > -.3 else "board_low")
        elif g == "vtail":
            out.append("board")
        elif g in ("canopy", "hatch"):
            out.append("c3" if g == "canopy" else "board")
        elif g in ("cowl", "nacelle"):
            out.append("c2")
        else:
            out.append("board_low" if m[2] < -.7 else "board")
    return out


def _foam_fw(M, d, s, ctr, foam_p):
    """Ala volante de foamboard: placa entera + escalón hasta la mitad (KFm) o lámina plegada, derivas de plancha y caja de batería."""
    t = foam_p["thickness"]
    ys = _cuts(s, ctr)
    fold = foam_p["wing_method"] == "ft_fold"
    wc = foam_p.get("_wc")
    if wc is not None and wc.tech:                              # técnica nueva: la sección construida (foam_wing.py)
        from mech3d import foam_wing_use as use
    else:
        wc = None

    def ring(y, f0, f1, up):
        if wc is not None:
            return use.ring(wc, min(max(y, 0.0), s.L), f0, f1), None
        tt = min(y / s.L, 1.0)
        c = s.chord(tt)
        xs, zu, zl = s.af(tt)
        f = f0 + (f1 - f0) * np.linspace(0, 1, 7)
        lo = np.interp(f, xs, zl) * c
        hi = lo + t
        if up:                                                  # escalón (o extradós plegado) hasta la mitad de la cuerda
            hi = np.maximum(np.interp(f, xs, zu) * c, lo + t) if fold else np.where(f < .5, lo + 2 * t, lo + t)
        P = np.r_[np.c_[f[::-1] * c, hi[::-1]], np.c_[f * c, lo]]
        return s.to_world(s.place(tt, P)), np.c_[np.full(14, tt), np.r_[f[::-1], f]]
    for a, b in zip(ys[:-1], ys[1:]):
        mid = (a + b) / 2
        c = next((q for q in ctr if q["sa"] - .5 <= mid <= q["sb"] + .5), None)
        fh = [hinge_frac(s, c, y) if c else 1.0 for y in (a, b)]
        tip = mid > .82 * s.L
        R = [ring(y, 0.0, f - (.003 if c else 0), True)[0] for y, f in zip((a, b), fh)]
        h = len(R[0]) // 2                                      # (puntos de cada cara)
        M.loft("Avion", R, lambda i, k: ("c2" if tip else "board") if k < h - 1 else "board_low" if h <= k < 2 * h - 1 else "board_edge", caps=("strip", "strip"), crease=25, both=True)
        if c:
            q = (a + (.8 if a <= c["sa"] + 1 else 0), b - (.8 if b >= c["sb"] - 1 else 0))
            R = [ring(y, f + .003, 1.0, False)[0] for y, f in zip(q, fh)]
            nm = "Mando_" + c["name"]
            M.loft(nm + "_R", R, lambda i, k: "c2" if k < h - 1 else "c3", caps=("strip", "strip"), crease=25, both=True, left=nm + "_L")
    _fw_extras(M, d, s, foam=t)
