"""BALSA: partir lo que no cabe y acomodar en planchas (docs/avion/specs/balsa_spec.md §3.9 y §5). Encargo E3.

El largo de cada plancha es la VETA: la balsa sólo se gira 0° o 180°, nunca se tumba para que quepa. Todo son medidas nominales, sin kerf.
Acomodo por celdas de 1 mm: cada pieza, con su forma de verdad, va al primer hueco libre (se busca con una correlación por FFT, sin bucles por celda).
"""
import math

import numpy as np

from mech3d import balsa_geo as geo
from mech3d.foamboard import _fast_len

R = geo.RULES
CELL = 1.0                                                      # mm por celda del acomodo
MATS = ("balsa", "ply", "birch")                                # orden de las planchas
STRIP = 15.0                                                    # tira más estrecha al partir a lo ancho
TOOTH = 12.0                                                    # dientes de sierra del lateral: paso y fondo
SPLICE_SIDE, SPLICE_WEB = 30.0, 40.0                            # largo de los tapajuntas
SMALL = ("ail_rib", "ail_horn", "ail_spar")                                 # piezas donde el número va como quepa
LETTERS = "abcdefghijklmnopqrstuvwxyz"
WOOD = {"balsa": "balsa", "ply": "contrachapado de chopo", "birch": "contrachapado de abedul"}


# ------------------------------------------------------------------------------------------------------------ planchas
def stock(b, mat):
    """Trozo de tabla que entra en la máquina: (largo, alto, trozos por tabla). Con cúter, la tabla entera."""
    W, H = b["table"] if mat == "balsa" else b["ply"]
    bed = sorted(b["bed"], reverse=True) if b.get("bed") else (W, H)
    nx, ny = (max(1, math.ceil(q / k - 1e-6)) for q, k in zip((W, H), bed))
    cut = lambda q: math.floor(q * 10 + 1e-6) / 10
    return cut(W / nx), cut(H / ny), nx * ny


def usable(b, mat):
    """Hueco útil (mm enteros, celdas de 1 mm) del trozo: sin el margen de 3 mm por lado."""
    w, h, _ = stock(b, mat)
    return tuple(math.floor(q - 2 * R["sheet_margin"] + 1e-6) for q in (w, h))


def longest(b, mat):
    """Hueco útil del trozo más largo que admite la máquina, sin partir la tabla en trozos iguales: para lo que no se puede partir y no cabe en ellos."""
    W, H = b["table"] if mat == "balsa" else b["ply"]
    w = min(W, max(b["bed"])) if b.get("bed") else W
    return math.floor(w - 2 * R["sheet_margin"] + 1e-6), usable(b, mat)[1]


def board_turn(model, b):
    """Las planchas de contrachapado también se pueden cortar a lo ancho: en una máquina de 30 × 20 cm, de una de 60 × 30 salen 4 trozos de 30 × 15 o 3 de
    30 × 20. Se cambia sólo si así cabe algo que si no se quedaría fuera. Devuelve `b` o una copia con la plancha tumbada."""
    if not b.get("bed"):
        return b
    alt = dict(b, ply=b["ply"][::-1])
    out = lambda q: sum(not _fits(_size(p.out), longest(q, p.mat), len(turns(p)) > 2) for p in model.parts if p.mat != "balsa" and p.split == "no" and len(p.out))
    n = out(b)
    return alt if n and out(alt) < n else b


def turns(p):
    """Giros permitidos: la veta manda. Sólo el contrachapado «free» se puede tumbar."""
    return (0, 180, 90, 270) if p.mat != "balsa" and p.grain == "free" else (0, 180)


def _size(P):
    return np.ptp(geo.arr(P), axis=0)


def _fits(sz, U, tumble=False):
    w, h = sz
    return w <= U[0] + 1e-6 and h <= U[1] + 1e-6 or tumble and h <= U[0] + 1e-6 and w <= U[1] + 1e-6


# ------------------------------------------------------------------------------------------------------------ cortar un contorno con agujeros
def slice_part(out, holes, line):
    """Corta la pieza (contorno y agujeros) por la quebrada `line`, que empieza y acaba fuera. Devuelve [(contorno, agujeros)…] con todos los trozos.
    Vale aunque la línea cruce la pieza varias veces o pase por un agujero (que queda como muesca)."""
    L0 = geo.arr(line)
    d = L0[-1] - L0[0]
    side = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9)
    rings = [geo.ccw(out), *(geo.cw(h) for h in holes)]
    for k in (0.0, 1e-3, -1e-3, 2.3e-3, -2.3e-3, 5.1e-3):         # si pasa justo por un vértice, se corre unas milésimas
        got = _slice(rings, L0 + side * k)
        if got is not None:
            return got
    raise ValueError("la línea de corte no parte bien la pieza")


def _slice(rings, L):
    hits = []                                                   # (sitio en la línea, contorno, sitio en el contorno, punto, entra por la izquierda)
    for r, P in enumerate(rings):
        A, B = P[:, None], np.roll(P, -1, 0)[:, None]
        C, D = L[None, :-1], L[None, 1:]
        e, s, w = B - A, D - C, C - A
        den = e[..., 0] * s[..., 1] - e[..., 1] * s[..., 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (w[..., 0] * s[..., 1] - w[..., 1] * s[..., 0]) / den
            u = (w[..., 0] * e[..., 1] - w[..., 1] * e[..., 0]) / den
        ok = (np.abs(den) > 1e-12) & (t >= 0) & (t < 1) & (u >= 0) & (u < 1)
        for i, k in np.argwhere(ok):
            if min(t[i, k], 1 - t[i, k]) * np.hypot(*e[i, 0]) < 1e-6:
                return None                                     # justo en un vértice: otra vez, corrido
            hits.append((k + u[i, k], r, i + t[i, k], P[i] + t[i, k] * e[i, 0], den[i, k] < 0))
    if not hits:
        return [(rings[0], rings[1:])]
    hits.sort(key=lambda q: q[0])
    if len(hits) % 2 or any(hits[k][4] == hits[k + 1][4] for k in range(0, len(hits), 2)):
        return None
    on = {}                                                     # cortes de cada contorno, en orden
    for i, q in enumerate(hits):
        on.setdefault(q[1], []).append((q[2], i))
    nxt = {}
    for r, q in on.items():
        q.sort()
        for a, c in zip(q, q[1:] + q[:1]):
            nxt[a[1]] = c[1]
    loops, used = [], set()
    for start in range(len(hits)):
        if start in used:
            continue
        loop, i = [], start
        while i not in used:
            used.add(i)
            j = nxt[i]
            P, a, c = rings[hits[i][1]], hits[i][2], hits[j][2]
            n = len(P)
            loop.append(hits[i][3])
            k, end = int(a) + 1, c if c > a else c + n
            while k <= end:
                loop.append(P[k % n])
                k += 1
            loop.append(hits[j][3])
            m = j ^ 1                                           # la otra punta del mismo tramo de línea dentro de la pieza
            u0, u1 = hits[j][0], hits[m][0]
            mid = [L[k] for k in range(int(min(u0, u1)) + 1, int(math.ceil(max(u0, u1))))]
            loop += mid if u1 > u0 else mid[::-1]
            i = m
        if i != start:
            return None
        loops.append(geo.clean(loop))
    outs = [q for q in loops if geo.area(q) > 0]
    inn = [q for q in loops if geo.area(q) <= 0] + [h for r, h in enumerate(rings) if r and r not in on]
    return [(q, [h for h in inn if geo.inside(h[:1], q)[0]]) for q in outs]


def cut_marks(marks, line, comps):
    """Reparte las marcas entre los trozos, partiéndolas por la línea de corte."""
    L = geo.arr(line)
    res = [[] for _ in comps]
    for P, closed in marks:
        P = geo.arr(P)
        Q = np.vstack([P, P[:1]]) if closed else P
        runs, cur, was = [], [Q[0]], len(Q)
        for a, c in zip(Q[:-1], Q[1:]):
            e = c - a
            ts = []
            for g, h in zip(L[:-1], L[1:]):
                s, w = h - g, g - a
                den = e[0] * s[1] - e[1] * s[0]
                if abs(den) > 1e-12:
                    t, u = (w[0] * s[1] - w[1] * s[0]) / den, (w[0] * e[1] - w[1] * e[0]) / den
                    if 0 < t < 1 and 0 <= u < 1:
                        ts.append(t)
            for t in sorted(ts):
                cur.append(a + t * e)
                runs.append(cur)
                cur = [a + t * e]
            cur.append(c)
        runs.append(cur)
        for q in runs:
            q = geo.arr(q)
            whole = closed and len(runs) == 1
            q = q[:-1] if whole else q
            if len(q) < 2 or geo.length(q) < 0.5 and len(runs) > 1:
                continue
            k = len(q) // 2
            m = (q[k - 1] + q[k]) / 2                            # un punto de en medio dice de qué trozo es
            own = [i for i, (o, _) in enumerate(comps) if geo.inside([m], o)[0]]
            if not own:                                         # marca pegada al borde: el trozo más cercano
                own = [int(np.argmin([np.min(np.hypot(*(_dense(o) - m).T)) for o, _ in comps]))]
            res[own[0]].append((q, whole))
    return res


def _dense(P, step=1.0):
    P = geo.arr(P)
    Q = np.vstack([P, P[:1]])
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    s = np.unique(np.r_[L, np.arange(0, L[-1], step)])
    return np.c_[np.interp(s, L, Q[:, 0]), np.interp(s, L, Q[:, 1])]


def _apply(comps, line):
    """Corta todos los trozos [(out, holes, marks)] que cruce la línea."""
    res = []
    for out, holes, marks in comps:
        got = slice_part(out, holes, line)
        if len(got) == 1:
            res.append((out, holes, marks))
        else:
            res += [(o, h, m) for (o, h), m in zip(got, cut_marks(marks, line, got))]
    return res


# ------------------------------------------------------------------------------------------------------------ dónde cortar
def _places(x0, x1, ul, ext, free):
    """Sitios de corte entre x0 y x1 para que ningún trozo pase de `ul`: los menos posibles y lo más parejos que se pueda.
    `ext` = lo que ocupa a lo largo la propia línea (0 si es recta); free(xs) = dónde se puede cortar. None si no hay manera."""
    xs = np.arange(math.ceil(x0 + ext / 2 + 5), x1 - ext / 2 - 5, 0.5)
    xs = xs[np.asarray(free(xs), bool)] if len(xs) else xs
    fwd, a = [], x0
    while x1 - a > ul + 1e-6:                                   # de izquierda a derecha, lo más lejos posible
        q = xs[(xs + ext / 2 - a <= ul + 1e-6) & (xs > (fwd[-1] + 5 if fwd else -1e9))]
        if not len(q):
            return None
        fwd.append(float(q[-1]))
        a = fwd[-1] - ext / 2
    back, c = [], x1
    for _ in fwd:                                               # y al revés: así se sabe entre qué límites puede ir cada corte
        q = xs[c - (xs - ext / 2) <= ul + 1e-6]
        if not len(q):
            return fwd
        back.insert(0, float(q[0]))
        c = back[0] + ext / 2
    out, n = [], len(fwd) + 1
    for i, (hi, lo) in enumerate(zip(fwd, back), start=1):
        hi = min(hi, (out[-1] if out else x0 + ext / 2) - ext + ul)
        q = xs[(xs >= lo - 1e-6) & (xs <= hi + 1e-6)]
        if not len(q):
            return fwd
        out.append(float(q[np.argmin(np.abs(q - (x0 + (x1 - x0) * i / n)))]))
    return out


def _strips(out, holes, marks, uh, edges=False):
    """Alturas de corte para partir a lo largo de la veta: parejas y, si se puede, sin pasar por agujeros ni marcas.
    edges: tampoco a ras de un borde que va a lo largo (quedaría una púa de décimas de milímetro)."""
    y0, y1 = out[:, 1].min(), out[:, 1].max()
    n = math.ceil((y1 - y0) / uh - 1e-6)
    cuts, a = [], y0
    for i in range(1, n):
        lo, hi = max(a + STRIP, y1 - (n - i) * uh), min(a + uh, y1 - STRIP * (n - i))
        ys = np.arange(lo, hi + 1e-6, 0.1) if hi > lo else np.array([min(hi, lo)])
        bad = np.zeros(len(ys))
        for h in holes:
            lo_, hi_ = h[:, 1].min(), h[:, 1].max()             # partir una ranura por la mitad pasa; rozar su punta deja una astilla (o un corte encima de otro)
            bad += (ys > lo_ - 3) & (ys < hi_ + 3)
            bad += 10.0 * np.clip(1 - np.minimum(np.abs(ys - lo_), np.abs(ys - hi_)) / 2.5, 0, 1)       # cuanto más cerca, peor
        A, B = out, np.roll(out, -1, 0)
        for y in A[(np.abs(A[:, 1] - B[:, 1]) < 0.5) & (np.abs(A[:, 0] - B[:, 0]) > 2.0), 1] if edges else ():
            bad += 10.0 * np.clip(1 - np.abs(ys - y) / 2.5, 0, 1)
        for q, _ in marks:
            bad += 0.1 * ((ys > geo.arr(q)[:, 1].min() - 1) & (ys < geo.arr(q)[:, 1].max() + 1))
        a = float(ys[np.argmin(bad * 1e3 + np.abs(ys - (y0 + (y1 - y0) * i / n)))])
        cuts.append(a)
    return cuts


def _slots(p):
    """Tramos en x de las ranuras y muescas de la pieza, en orden."""
    return sorted((float(f.pts[:, 0].min()), float(f.pts[:, 0].max())) for f in p.feats if f.kind in ("slot", "notch") and len(f.pts))


def _tag(p):
    """Par o impar según el número de su nombre: las dos chapas de un mismo alerón llevan las uniones en sitios distintos."""
    if p.id == "ail_top":
        return 1
    q = "".join(c for c in p.id if c.isdigit())
    return int(q[-1]) % 2 if q else 0


def _cross_y(P, x):
    """Alturas donde la vertical `x` corta el contorno, de abajo a arriba."""
    A, B = P, np.roll(P, -1, 0)
    k = (A[:, 0] > x) != (B[:, 0] > x)
    return np.sort(A[k, 1] + (x - A[k, 0]) * (B[k, 1] - A[k, 1]) / (B[k, 0] - A[k, 0]))


def _diagonal(p, comps, U):
    """Uniones a 45° de lo largo (chapas, cola, larguero de atrás, alerones), alternas de una tira a la siguiente."""
    res = []
    for i, (out, holes, marks) in enumerate(comps):
        (x0, y0), (x1, y1) = out.min(0), out.max(0)
        if x1 - x0 <= U[0] + 1e-6:
            res.append((out, holes, marks))
            continue
        h, ym = y1 - y0, (y0 + y1) / 2
        turn = -1 if (i + _tag(p)) % 2 else 1

        def free(X, s):                                         # la línea a 45° pasa a ≥ 3 mm de todos los agujeros
            ok = np.ones(len(X), bool)
            for q in holes:
                e = sorted((s * (q[:, 1].min() - ym), s * (q[:, 1].max() - ym)))
                ok &= (X + e[1] < q[:, 0].min() - 4.5) | (X + e[0] > q[:, 0].max() + 4.5)
            return ok
        away = lambda X, s: np.all([(X < q[:, 0].min() - 4.5 - h / 2) | (X > q[:, 0].max() + 4.5 + h / 2) for q in holes] + [np.ones(len(X), bool)], axis=0)       # lejos del todo
        for s, f in ((turn, away), (turn, free), (-turn, free), (turn, lambda X, s: np.ones(len(X), bool))):
            cs = _places(x0, x1, U[0], h, lambda X, s=s, f=f: f(X, s))
            if cs is not None:
                break
        if cs is None:
            return None
        got = [(out, holes, marks)]
        for c in cs:
            if len(cs) == 1 and x1 - x0 + h < 2 * U[0] - 20 and free(np.array([c + 8.0 * s]), s)[0]:
                c += 8.0 * s                                    # las chapas y las tiras vecinas, con la unión en otro sitio
            got = _apply(got, [(c - s * (h / 2 + 3), y0 - 3), (c + s * (h / 2 + 3), y1 + 3)])
        res += got
    return res


def _zigzag(p, comps, U, model):
    """Laterales: dientes de sierra, nunca bajo el ala ni a menos de 25 mm de una cuaderna. Devuelve (trozos, sitios, ¿se cumplió del todo?)."""
    wi = model.info.get("wing") or {}
    X = [wi.get("x_le"), wi.get("x_te")]
    m = p.frames[0][0] if p.frames else None
    to = m.u if hasattr(m, "u") else lambda q: q
    wing = [(float(to(X[0])) - TOOTH, float(to(X[1])) + TOOTH)] if None not in X else []
    form = _slots(p)
    form += [(float(to(q)) - 1, float(to(q)) + 1) for k in (model.info.get("body") or {}).get("doublers") or [] for q in k]     # ni donde se juntan dos paños del refuerzo
    levels = [wing + [(a - 25, c + 25) for a, c in form], wing + [(a - 25 + 7, c + 25 - 7) for a, c in form], [(a - 18, c + 18) for a, c in form], []]
    res, spots, worst = [], [], 0
    for out, holes, marks in comps:
        (x0, y0), (x1, y1) = out.min(0), out.max(0)
        if x1 - x0 <= U[0] + 1e-6:
            res.append((out, holes, marks))
            continue
        for lv, no in enumerate(levels):
            cs = _places(x0, x1, U[0], TOOTH, lambda Q: np.all([(Q < a) | (Q > c) for a, c in no], axis=0) if no else np.ones(len(Q), bool))
            if cs is not None:
                break
        if cs is None:
            return None
        worst = max(worst, lv)
        got = [(out, holes, marks)]
        for c in cs:
            ed = _cross_y(out, c)                               # los bordes, lejos de las puntas de los dientes: sin astillas
            ph = max(np.arange(0, TOOTH, 0.5), key=lambda q: min(abs((e - q) % TOOTH - TOOTH / 2) * -1 for e in (ed[0], ed[-1])))
            y = np.arange(math.floor((y0 - ph) / TOOTH - 1) * TOOTH + ph, y1 + 2.2 * TOOTH, TOOTH)
            got = _apply(got, np.c_[c + np.where(np.arange(len(y)) % 2, TOOTH / 2, -TOOTH / 2), y])
            spots.append((c, out))
        res += got
    return res, spots, worst


def _splice_web(p, comps, U, model, ctx):
    """Alma: corte recto a media bahía, fuera del alcance de la varilla, de las dos primeras bahías y de las que llevan pie."""
    S = _slots(p)
    z = ctx.get("size") or {}
    reach = float(z.get("reach") or 0.0) / math.cos(math.radians(z.get("theta") or 0.0))
    feet = [(geo.arr(q)[:, 0].min(), geo.arr(q)[:, 0].max()) for q, _ in p.marks]
    bays = [(a[1], c[0]) for a, c in zip(S, S[1:])][1:]          # sin la segunda bahía (la primera va de la raíz a la primera ranura)
    ok = [(a, c) for a, c in bays if a >= reach - 1 and c - a >= 18 and not any(f1 > a and f0 < c for f0, f1 in feet)]
    sv = ((model.info.get("wing") or {}).get("servo") or {}).get("ribs")
    near = S[sv[0] - 1][1] if sv and sv[0] <= len(S) else None   # detrás de esa bahía va el marco del servo, pegado al alma
    ok = [q for q in ok if q[0] != near] or ok
    mids = np.array([(a + c) / 2 for a, c in ok])
    res, spots = [], []
    for out, holes, marks in comps:
        x0, x1 = out[:, 0].min(), out[:, 0].max()
        if x1 - x0 <= U[0] + 1e-6:
            res.append((out, holes, marks))
            continue
        if not len(mids):
            return None
        cs = _places(x0, x1, U[0], 0.0, lambda X: np.min(np.abs(X[:, None] - mids[None]), 1) <= 0.2501)
        if cs is None:
            return None
        got = [(out, holes, marks)]
        for c in cs:
            got = _apply(got, [(c, out[:, 1].min() - 3), (c, out[:, 1].max() + 3)])
            spots.append((c, ok[int(np.argmin(np.abs(mids - c)))]))
        res += got
    return res, spots


# ------------------------------------------------------------------------------------------------------------ partir y avisar
def _cm(v):
    return geo.num(math.ceil(v - 1e-6) / 10)


def _no_fit(p, sz, b, ctx):
    """Aviso de lo que no se puede partir, con la medida que haría falta."""
    w, h = (float(q) + 2 * R["sheet_margin"] for q in sz)
    T = b["table"] if p.mat == "balsa" else b["ply"]
    if p.mat != "balsa" and p.grain == "free" and h > w:
        w, h = h, w
    if h > T[1] and (p.mat == "balsa" or w > T[1] or h > T[0]) or w > T[0]:
        what = "tabla de balsa" if p.mat == "balsa" else "plancha de " + WOOD[p.mat]
        msg = f"«{p.name}» no cabe: pide una {what} de al menos {_cm(w)} × {_cm(h)} cm."
    else:                                                       # la cama más pequeña que deja un trozo de ese tamaño
        sides = [(T[0], T[1])] + ([(T[1], T[0])] if p.mat != "balsa" else [])
        need = min(([w, H / math.floor(H / h + 1e-6)] for W, H in sides if w <= W and h <= H), key=lambda q: q[0] * q[1])
        msg = f"«{p.name}» no cabe en tu máquina: pide una de al menos {_cm(need[0])} × {_cm(need[1])} cm."
    ctx["warn"]("bad", msg)


SPLITS = {}                                                     # maneras de partir que añaden los encargos: {split: f(p, U, U2, model, b, ctx) → (trozos [(contorno, agujeros, marcas)], tapajuntas [BPart]) o None}


def fit_parts(model, b, ctx):
    """Rellena `BPart.pieces` de lo que no cabe y añade los tapajuntas a model.parts. Avisa («bad») de lo que no se puede partir.
    La pieza sigue entera para uniones, 3D, peso y armado: los trozos sólo cambian las planchas y las plantillas."""
    b = board_turn(model, b)
    for p in list(model.parts):
        U = usable(b, p.mat)
        p.pieces = []
        if not len(p.out) or _fits(_size(p.out), U, len(turns(p)) > 2):
            continue
        if p.split == "no":
            if not _fits(_size(p.out), longest(b, p.mat), len(turns(p)) > 2):
                _no_fit(p, _size(p.out), b, ctx)
            continue
        comps, new = [(p.out, p.holes, p.marks)], []
        try:
            if _size(p.out)[1] > U[1] + 1e-6:                    # más ancha que la tabla: tiras a lo largo de la veta
                for y in _strips(p.out, p.holes, p.marks, U[1], model.info.get("kit") is not None):
                    comps = _apply(comps, [(p.out[:, 0].min() - 3, y), (p.out[:, 0].max() + 3, y)])
            if p.split == "zig":
                got = _zigzag(p, comps, U, model)
                if not got or got[2]:                            # con un trozo de tabla más largo, si la máquina lo admite, quizá sí se cumple todo
                    U2 = longest(b, p.mat)
                    alt = _zigzag(p, comps, U2, model) if U2[0] > U[0] else None
                    if alt and (not got or alt[2] < got[2]):
                        got, U = alt, U2
                if got:
                    comps, spots, lv = got
                    new = []
                    for q in spots:
                        new += _side_splice(p, len(new) + 1, *q, b, model.info.get("body") or {}, [k[0] for k in spots if k[1] is q[1] and k is not q])
                    if lv:
                        ctx["warn"]("info" if lv == 1 else "warn", f"«{p.name}»: con esta máquina la unión cae " + ("cerca de una cuaderna" if lv == 1 else "bajo el ala") + ". Con una cama más larga queda mejor.")
            elif p.split == "splice":
                got = _splice_web(p, comps, U, model, ctx)
                U2 = longest(b, p.mat)
                alt = _splice_web(p, comps, U2, model, ctx) if U2[0] > U[0] and (not got or got[1]) else None
                if alt and (not got or len(alt[1]) < len(got[1])):       # menos cortes en el alma vale más que aprovechar la plancha
                    got, U = alt, U2
                if got:
                    comps, spots = got
                    new = [_web_splice(p, i, *q, b) for i, q in enumerate(spots, start=1)]
            elif p.split in SPLITS:
                got = SPLITS[p.split](p, U, longest(b, p.mat), model, b, ctx)
                if got:
                    comps, new = got
                    if not all(_fits(_size(q[0]), U) for q in comps):
                        U = longest(b, p.mat)
            else:
                got = comps = _diagonal(p, comps, U)
        except ValueError:
            got = None
        if not got or not all(_fits(_size(q[0]), U) for q in comps):
            _no_fit(p, _size(p.out), b, ctx)
            continue
        comps = [q for q in comps if abs(geo.area(q[0])) > 1.0]    # astillas de menos de 1 mm²
        if len(comps) == 1:                                     # entera en un trozo de tabla más largo
            continue
        comps.sort(key=lambda q: (round(float(q[0][:, 1].min()) / STRIP), float(q[0][:, 0].min())) if p.split == "butt" else (float(q[0][:, 0].min()), float(q[0][:, 1].min())))
        p.pieces = [(LETTERS[i] if i < 26 else LETTERS[i // 26 - 1] + LETTERS[i % 26], *q) for i, q in enumerate(comps)]
        at = model.parts.index(p) + 1
        for k in [k for k in new if k is not None]:
            i = k.id.rsplit("_", 1)[-1]
            glue = "epoxi" if p.split == "splice" else "blanca"
            model.joints.append(geo.joint(k, k.feat("face", "face", k.out), p, p.feat(f"splice_{i}", "face", k.out), "face", glue))
            model.parts.insert(at, k)
            at += 1


def _side_splice(p, i, c, out, b, bi, near=()):
    """Tapajuntas de un lateral: por dentro, sobre los dientes; deja libres los listones de las esquinas, las cuadernas y las bandejas, que van pegadas a esa
    misma cara. Con refuerzo por dentro (b > 1200) no hace falta: el refuerzo cruza la unión. Devuelve de 0 a 2 piezas, numeradas desde `i`."""
    from mech3d import foam_v3 as v3
    m = p.frames[0][0] if p.frames else None
    to = m.u if hasattr(m, "u") else lambda q: q
    if any(float(to(a)) <= c <= float(to(e)) for a, e in bi.get("doublers") or []):
        return []
    u0, u1 = c - SPLICE_SIDE / 2, c + SPLICE_SIDE / 2
    for q in near:                                              # otra unión muy cerca, en la misma tira: cada tapajuntas llega hasta la mitad
        if abs(q - c) < SPLICE_SIDE + 0.2:
            u0, u1 = (max(u0, (q + c) / 2 + 0.1), u1) if q < c else (u0, min(u1, (q + c) / 2 - 0.1))
    for f in bi.get("formers") or []:                           # con camas cortas la unión puede caer junto a una cuaderna: se recorta por ese lado
        a, e = float(to(f["x"])) - 0.5, float(to(f["x"] + f["t"])) + 0.5
        if a < u1 and e > u0:
            u0, u1 = (max(u0, e), u1) if (a + e) / 2 < c else (u0, min(u1, a))
    if min(c - u0, u1 - c) < 7:                                 # la cuaderna ya cierra la unión
        return []
    us = np.linspace(u0, u1, 7)
    ys = [_cross_y(out, x) for x in us]
    if any(len(q) < 2 for q in ys):
        return []
    free = [(max(q[0] for q in ys) + 8, min(q[-1] for q in ys) - 8)]
    T, X = bi.get("trays") or {}, m.pos(us, 0 * us, 0 * us)[:, 0] if m is not None else us
    flat = []                                                   # (X de delante, de detrás, cara de abajo, grosor) de lo que va atravesado de lado a lado
    if T:
        t = bi["t_ply"]
        flat = [(*T["battery"], T["z"], t / math.cos(math.radians(T["phi"]))), (T["servo"]["x0"], T["servo"]["x1"], lambda x: 0 * x + T["servo"]["z"] - t, t)]
        flat += [(bi["bolt_x"] - 10, bi["bolt_x"] + 10, lambda x: 0 * x + bi["plate_z"][0], bi["plate_z"][1] - bi["plate_z"][0])]
    for a, e, z, t in flat:
        if X[0] < e and X[-1] > a:
            lo, hi = float(np.min(z(X))) - 0.5, float(np.max(z(X))) + t + 0.5
            free = [q for y0, y1 in free for q in ((y0, min(y1, lo)), (max(y0, hi), y1))]
    res = []
    for y0, y1 in free:
        if y1 - y0 < 8:
            continue
        k = geo.BPart(f"{p.id}_splice_{i + len(res)}", f"Tapajuntas de {p.name.lower()} {i + len(res)}", p.group, p.mat, p.size, b, geo.rect(u0, y0, u1, y1),
                      qty=p.qty, mirror=p.mirror, where="Por dentro, sobre la unión de los trozos.", how="Pega primero los trozos, de canto, sobre una mesa plana.")
        if m is not None:
            k.extra.append(v3.Sol([k.out], m, -k.tr, 0.0, p.frames[0][1]))
        res.append(k)
    return res


def _web_splice(p, i, c, bay, b):
    """Tapajuntas del alma: dos por corte, uno en cada cara, sin salirse de la bahía."""
    r = min(SPLICE_WEB, bay[1] - bay[0] - 1) / 2
    q = [(x, _cross_y(p.out, x)) for x in (c - r, c + r)]
    if any(len(y) != 2 for _, y in q):
        return None
    (xa, ya), (xc, yc) = q
    k = geo.BPart(f"{p.id}_splice_{i}", f"Tapajuntas de {p.name.lower()} {i}", p.group, p.mat, p.size, b,
                  [(xa, ya[0] + 0.1), (xc, yc[0] + 0.1), (xc, yc[1] - 0.1), (xa, ya[1] - 0.1)], qty=2 * p.qty, mirror=p.mirror, grain="free",
                  where="Sobre el corte, uno por cada cara.", how="Con epoxi, después de pegar los trozos de canto sobre una mesa plana.")
    for s, M in [q for q in p.place if q[0] != "L"][:1]:
        for w in (p.tr, -k.tr):
            T = np.eye(4)
            T[2, 3] = w
            k.put(M @ T, both=s == "R")
    return k


# ------------------------------------------------------------------------------------------------------------ celdas
def raster(P, cell=CELL, fill=True, closed=True, shape=None):
    """Celdas (filas = y, columnas = x) que toca el polígono P (con su esquina en 0, 0): exacto, sin bucles por celda."""
    P = np.round(geo.arr(P), 6)                                 # (un punto justo en la raya de la rejilla cae siempre del mismo lado: el navegador y el servidor acomodan igual)
    nx, ny = shape or (max(1, math.ceil(q / cell - 1e-6)) for q in P.max(0))
    A, B = (P, np.roll(P, -1, 0)) if closed else (P[:-1], P[1:])
    M = np.zeros((ny, nx), bool)
    if fill:
        yc = (np.arange(ny) + 0.5) * cell
        e, j = np.nonzero((A[:, 1][:, None] > yc) != (B[:, 1][:, None] > yc))
        x = A[e, 0] + (yc[j] - A[e, 1]) * (B[e, 0] - A[e, 0]) / (B[e, 1] - A[e, 1])
        T = np.zeros((ny, nx + 1), np.int32)
        np.add.at(T, (j, np.clip(np.ceil(x / cell - 0.5).astype(int), 0, nx)), 1)
        M = np.cumsum(T, 1)[:, :nx] % 2 == 1
    # borde: los puntos donde cada lado cruza la rejilla parten el lado en tramos, y cada tramo está en una sola celda
    es, ts = [np.arange(len(A))] * 2, [np.zeros(len(A)), np.ones(len(A))]
    for i in (0, 1):
        a, c = A[:, i] / cell, B[:, i] / cell
        lo, hi = np.floor(np.minimum(a, c)).astype(int) + 1, np.ceil(np.maximum(a, c)).astype(int) - 1
        n = np.maximum(0, hi - lo + 1)
        e = np.repeat(np.arange(len(A)), n)
        k = np.arange(n.sum()) - np.repeat(np.r_[0, np.cumsum(n)[:-1]], n) + lo[e]
        es.append(e)
        ts.append((k - a[e]) / (c[e] - a[e]))
    e, t = np.concatenate(es), np.concatenate(ts)
    o = np.lexsort((t, e))
    e, t = e[o], t[o]
    k = e[:-1] == e[1:]
    m = (t[:-1] + t[1:])[k][:, None] / 2
    Q = A[e[:-1][k]] * (1 - m) + B[e[:-1][k]] * m
    M[np.clip((Q[:, 1] / cell).astype(int), 0, ny - 1), np.clip((Q[:, 0] / cell).astype(int), 0, nx - 1)] = True
    return M


def _dilate(M, D):
    out = np.pad(M, D)
    for ax in (0, 1):
        acc = out.copy()
        for k in range(1, D + 1):
            acc |= np.roll(out, k, ax) | np.roll(out, -k, ax)
        out = acc
    return out


def _turn(P, rotation, left):
    """El mismo giro y espejo que geo.sheet_part, con la esquina en (0, 0)."""
    a = math.radians(rotation)
    Rm = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
    P = (geo.arr(P) * ((1, -1) if left else (1, 1))) @ Rm
    return P - P.min(0)


def _run(M):
    """La fila seguida de celdas True más larga de cada fila de M."""
    n = np.arange(1, M.shape[1] + 1)
    return (n - np.maximum.accumulate(np.where(M, 0, n), 1)).max(1)


def _bands(M):
    """Cuántas filas (y columnas) de M tienen un tramo seguido de al menos k celdas, para cada k: [filas, columnas]."""
    return [np.bincount(_run(Q), minlength=max(M.shape) + 2)[::-1].cumsum()[::-1] for Q in (M, M.T)]


class _Bin:
    """Una plancha: celdas ocupadas y su transformada."""

    def __init__(self, ny, nx):
        self.occ, self.left, self.f, self.put, self.b = np.zeros((ny, nx), bool), ny * nx, None, [], None
        self.fs = (_fast_len(ny), _fast_len(nx))                 # basta el tamaño de la plancha: sólo se miran sitios donde la pieza cae entera dentro

    def copy(self):
        q = _Bin(*self.occ.shape)
        q.occ, q.left, q.f, q.put = self.occ.copy(), self.left, self.f, list(self.put)
        return q


def _nest(items, nx, ny, D, order, mode, limit=10 ** 6, start=()):
    """items: [{key, opts: [(giro, celdas, celdas engordadas, {fft})], n}] → planchas (_Bin, con put = [(item, giro, ix, iy)…]). `start` = planchas ya
    empezadas (pueden ser más largas), que se rellenan antes. Primera plancha donde cabe; en ella, lo más a la
    izquierda (mode «left») o lo más abajo («low»)."""
    bins, never, new = [q.copy() for q in start], set(), (ny, nx)
    for it in sorted(items, key=order):
        for si in range(len(bins) + 1):
            if si == len(bins):
                if si == limit:                                 # ya no mejora lo que había
                    return None
                bins.append(_Bin(*new))
            bn = bins[si]
            (ny, nx), fs = bn.occ.shape, bn.fs
            best = None
            for r, core, dil, fc in it["opts"]:
                ky, kx = core.shape
                if ky > ny or kx > nx or (si, id(core)) in never or it["cells"] > bn.left:
                    continue
                if not bn.put:
                    iy = ix = 0
                else:
                    # lo que no puede caber se descarta sin transformadas: la pieza pide tantas filas (y columnas) con un hueco seguido así de largo
                    if "b" not in fc:
                        fc["b"] = _bands(core)
                    if bn.b is None:
                        bn.b = _bands(~bn.occ)
                    if any((p[:len(q)] > q[:len(p)]).any() for p, q in zip(fc["b"], bn.b)):
                        never.add((si, id(core)))
                        continue
                    if bn.f is None:
                        bn.f = np.fft.rfft2(bn.occ.astype(np.float32), fs)
                    if fs not in fc:
                        fc[fs] = np.fft.rfft2(core[::-1, ::-1].astype(np.float32), fs)
                    free = np.fft.irfft2(bn.f * fc[fs], fs)[ky - 1:ny, kx - 1:nx] < 0.5
                    if mode == "left":
                        cols = free.any(0)
                        ix = int(np.argmax(cols))
                        iy = int(np.argmax(free[:, ix]))
                        hit = cols[ix]
                    else:
                        rows = free.any(1)
                        iy = int(np.argmax(rows))
                        ix = int(np.argmax(free[iy]))
                        hit = rows[iy]
                    if not hit:
                        never.add((si, id(core)))               # lo ocupado sólo crece: después tampoco cabrá
                        continue
                sc = (ix + kx, iy) if mode == "left" else (iy + ky, ix)
                if best is None or sc < best[0]:
                    best = (sc, r, ix, iy, dil)
            if best is None:
                continue
            _, r, ix, iy, dil = best
            y0, x0 = iy - D, ix - D
            a, c = max(y0, 0), max(x0, 0)
            e, g = min(y0 + dil.shape[0], ny), min(x0 + dil.shape[1], nx)
            bn.occ[a:e, c:g] |= dil[a - y0:e - y0, c - x0:g - x0]
            bn.left, bn.f, bn.b = int(bn.occ.size - bn.occ.sum()), None, None
            bn.put.append((it, r, ix, iy))
            break
    return bins


ORDERS = {"area": lambda q: (-q["cells"], q["n"]), "tall": lambda q: (-q["h"], -q["w"], q["n"]), "long": lambda q: (-q["w"], -q["h"], q["n"])}
TRIES = (("area", "left"), ("long", "left"), ("area", "low"))       # las que más veces ganan; con seis se ahorraba una plancha de cada cien


def _best(items, nx, ny, D, tries=TRIES, start=()):
    """Varios órdenes de acomodo; gana el que gasta menos planchas."""
    least = max(len(start), math.ceil(sum(q["cells"] for q in items) / (nx * ny))) if start else math.ceil(sum(q["cells"] for q in items) / (nx * ny))
    best = None
    for o, m in tries:
        res = _nest(items, nx, ny, D, ORDERS[o], m, len(best) - 1 if best else 10 ** 6, start)
        best = res or best
        if len(best) <= least:
            break
    return best


# ------------------------------------------------------------------------------------------------------------ el número grabado
def text_size(txt, size):
    """Ancho y alto (mm) de un texto con la letra de una línea de balsa_laser: cada letra ocupa 0,6 y el hueco 0,25 de su alto."""
    return size * (0.85 * len(txt) - 0.25), size


def label_at(out, holes, marks, w, h, pad=1.0, cell=0.5):
    """Centro de un sitio libre de w × h mm a ≥ `pad` mm de todo corte y marca, lo más centrado posible. None si no hay."""
    lo = out.min(0)
    shape = tuple(max(1, math.ceil(q / cell - 1e-6)) for q in out.max(0) - lo)
    ok = raster(out - lo, cell, shape=shape) & ~raster(out - lo, cell, fill=False, shape=shape)
    for q in holes:
        ok &= ~raster(q - lo, cell, shape=shape)                # (y los pies)
    for q, c in marks:
        ok &= ~raster(geo.arr(q) - lo, cell, fill=False, closed=c, shape=shape)
    kx, ky = math.ceil((w + 2 * pad) / cell), math.ceil((h + 2 * pad) / cell)
    if kx > shape[0] or ky > shape[1]:
        return None
    S = np.zeros((shape[1] + 1, shape[0] + 1), np.int64)
    S[1:, 1:] = ok.cumsum(0).cumsum(1)
    n = S[ky:, kx:] - S[:-ky, kx:] - S[ky:, :-kx] + S[:-ky, :-kx]
    iy, ix = np.nonzero(n == kx * ky)
    if not len(ix):
        return None
    j, i = np.nonzero(ok)
    d = np.hypot(ix + kx / 2 - i.mean() - 0.5, iy + ky / 2 - j.mean() - 0.5)
    k = int(np.argmin(np.round(d, 6)))                          # (empates: siempre el primero)
    return lo + ((ix[k] + kx / 2) * cell, (iy[k] + ky / 2) * cell)


# ------------------------------------------------------------------------------------------------------------ planchas
def layout(model, b, ctx):
    """Planchas de §4.3: [{index, w, h, mat, t, grain, per, label, parts}]; `per` = cuántos trozos así salen de una tabla. Las piezas puestas se hacen con balsa_geo.sheet_part().
    Lo que no cabe ni partido no sale en ninguna (ya avisó fit_parts, en rojo): nunca se gira la veta para que entre."""
    b = board_turn(model, b)
    groups = {}
    for p in model.parts:
        p.sheets = []
        if not len(p.out):
            continue
        U, U2 = usable(b, p.mat), longest(b, p.mat)
        D = int(math.ceil((R["sheet_gap"] if p.mat == "balsa" else R["sheet_gap_ply"]) / CELL))
        for pc, out, holes, marks in p.pieces or [("", p.out, p.holes, p.marks)]:
            tumble = len(turns(p)) > 2
            if not _fits(_size(out), U2, tumble):
                continue
            lab = {}
            for left in ((False, True) if p.mirror else (False,)):
                opts = []
                for r in turns(p):
                    Q = _turn(out, r, left)
                    if _fits(Q.max(0), U2):
                        core = raster(Q)
                        opts.append((r, core, _dilate(core, D), {}))
                n = p.qty // 2 if p.mirror else p.qty
                w, h = (round(float(v), 6) for v in _size(out))
                for c in range(1, n + 1):
                    groups.setdefault((MATS.index(p.mat), p.t), []).append(
                        {"p": p, "pc": pc, "c": c, "left": left, "opts": opts, "cells": int(opts[0][1].sum()), "w": w, "h": h, "n": (p.num or 0, pc, left, c),
                         "geo": (out, [*holes, *_feet(p, out, marks), *(geo.rect(*(q - k), *(q + k)) for q, _, k in geo.notes(p, out))], marks), "lab": lab, "long": not _fits((w, h), U, tumble)})
    sheets = []
    for (im, t), items in sorted(groups.items(), key=lambda q: q[0]):
        mat = MATS[im]
        W, H, per = stock(b, mat)
        n_of = {W: per}                                         # trozos de ese largo que salen de una tabla
        U, D = usable(b, mat), int(math.ceil((R["sheet_gap"] if mat == "balsa" else R["sheet_gap_ply"]) / CELL))
        big = [q for q in items if q["long"]]
        if big:                                                 # algo no cabe en los trozos iguales: trozos más largos sólo para eso, o para todo si gasta menos
            need = max(min(max(o[1].shape[1] for o in q["opts"]), max(q["w"], q["h"])) for q in big)
            W2 = float(min(math.ceil((need + 2 * R["sheet_margin"]) / 5) * 5, longest(b, mat)[0] + 2 * R["sheet_margin"]))
            T = b["table"] if mat == "balsa" else b["ply"]
            n_of.setdefault(W2, max(1, int(T[0] / W2 + 1e-6)) * max(1, round(T[1] / H)))
            U2 = (int(math.floor(W2 - 2 * R["sheet_margin"] + 1e-6)), U[1])
            rest = [q for q in items if not q["long"]]
            long = _best(big, *U2, D)
            mix = _best(rest, *U, D, start=long) if rest else long       # lo demás rellena primero esos trozos largos
            res = [(W2 if i < len(long) else W, q.put) for i, q in enumerate(mix)]
            alt = [(W2, q.put) for q in _best(items, *U2, D, TRIES[:1])]
            res = min(res, alt, key=lambda q: sum(math.ceil(sum(w == v for w, _ in q) / n) for v, n in n_of.items()))      # tablas enteras
        else:
            res = [(W, q.put) for q in _best(items, *U, D)]
        for k, (w, put) in enumerate(res, start=1):
            sh = {"index": len(sheets) + 1, "w": w, "h": H, "mat": mat, "t": t, "grain": "x", "per": n_of[w], "parts": [],
                  "label": f"{geo.MATS[mat]['name']} {geo.num(t)} mm · tramo {k} de {len(res)}"}
            for it, r, ix, iy in sorted(put, key=lambda q: (q[2], q[3])):
                p = it["p"]
                txt = f"{p.num}{it['pc']}" + (("L" if it["left"] else "R") if p.mirror else "")
                at, size, along, txt = _label(it, txt, r % 180 == 90)
                q = geo.sheet_part(p, R["sheet_margin"] + ix * CELL, R["sheet_margin"] + iy * CELL, r, it["pc"], it["c"], it["left"], at, size, txt)
                if along:
                    q["paths"][-1]["angle"] = 90
                sh["parts"].append(q)
                p.sheets.append(sh["index"])
            sheets.append(sh)
    return sheets


def _feet(p, out, marks):
    """Los pies de costillas y alma (debajo de su línea de corte): después se cortan, así que ahí no va el número."""
    if p.group not in ("rib", "web"):
        return []
    y0 = out[:, 1].min()
    return [geo.rect(q[:, 0].min() + 1e-3, y0, q[:, 0].max() - 1e-3, q[:, 1].max()) for q, c in ((geo.arr(k), c) for k, c in marks)
            if not c and len(q) == 2 and 6 < np.ptp(q[:, 0]) < 20 and q[:, 1].max() > y0 + 1]


def _label(it, txt, tumbled):
    """(centro, alto, ¿a lo alto?, texto). Primero derecho; si la pieza va tumbada y así no cabe, a lo largo de ella.
    En las costillitas y el listón del alerón, que son muy pequeños, el número va más chico y sin la letra del lado: son iguales a los dos lados."""
    k = (len(txt), tumbled)
    if k not in it["lab"]:
        it["lab"][k] = (None, 4.0, False, txt)
        for size, pad, along in ((4.0, 2.5, False), (4.0, 1.0, False), (4.0, 1.0, True), (3.0, 1.0, False), (3.0, 1.0, True)):
            w, h = text_size(txt, size)
            if along and not tumbled:
                continue
            at = label_at(*it["geo"], *((h, w) if tumbled and not along else (w, h)), pad)
            if at is not None:
                it["lab"][k] = (at, size, along, txt)
                break
        else:
            n = str(it["p"].num)
            for size, pad in ((3.0, 1.0), (2.5, 1.0), (2.5, 0.6), (2.0, 0.6), (2.0, 0.5)) if it["p"].id.startswith(SMALL) and not it["pc"] else ():
                at = label_at(*it["geo"], *text_size(n, size), pad, 0.1)
                if at is not None:
                    it["lab"][k] = (at, size, False, n)
                    break
    return it["lab"][k]


def tables(sheets):
    """Tablas o planchas enteras que hay que comprar para unas planchas de la misma madera: cada una da `per` trozos del mismo largo."""
    n = {}
    for s in sheets:
        n.setdefault((s["w"], s["per"]), []).append(s)
    return sum(math.ceil(len(q) / per) for (_, per), q in n.items())
