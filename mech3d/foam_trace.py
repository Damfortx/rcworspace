"""«Trazar en la plancha»: el avión de foamboard SIN imprimir planos (`POST /api/plane/foam/trace`; contrato: docs/avion/specs/interfaz_trace.md).

Coge las MISMAS piezas de los planos (mech3d/foamboard.py, mech3d/foam_v3.py) y las convierte en pocas líneas rectas entre puntos medidos en milímetros
enteros desde los bordes de la plancha. Lo delicado es que lo que encaja siga encajando: las piezas no se redondean cada una por su cuenta, sino en los
ejes que comparten en el avión montado. De mech3d/foam_fold.py sale dónde va cada cara de cada pieza; cada eje de una pieza (su x o su y) que va paralelo a
otro del avión se redondea con la regla de ese eje: la misma cota del avión da el mismo número en todas las piezas que la tienen (lateral, piso, cuaderna,
pestaña y ranura). Las ranuras miden el grosor de la plancha en milímetros enteros y lo que mide su pestaña.

Orden: piezas → ejes compartidos → contornos con los menos puntos posibles → plantillas (piezas iguales) → reparto en planchas → pasos.
"""
import hashlib, itertools, json, math, threading
from collections import OrderedDict, deque

import numpy as np

from mech3d import foamboard as fb, foam_fold as ff

PAR = 0.9995                    # coseno mínimo para dar dos ejes por paralelos (1,8°: 0,25 mm en medio metro)
GAP = 5                         # separación entre piezas en la plancha (la prueba pide ≥ 3)
SLOT_EASE = 0.2                 # lo que cede el foam: con 5,2 mm la ranura sigue siendo de 5
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"          # sin I ni O: se confunden con 1 y 0
SHEET_NAMES = {(500, 700): "50×70 cm", (700, 1000): "70×100 cm", (510, 760): "51×76 cm", (508, 762): "51×76 cm (20×30″)", (760, 1020): "76×102 cm",
               (762, 1016): "76×102 cm (30×40″)", (600, 900): "60×90 cm", (297, 420): "A3", (420, 594): "A2", (594, 841): "A1"}

_cache, _lock = OrderedDict(), threading.Lock()


# ------------------------------------------------------------------------------------------------------------ geometría
def _arr(P):
    return np.asarray(P, float).reshape(-1, 2)


def _seg_d(Q, A, B):
    """Distancia de cada punto Q (m,2) al segmento A→B (difundible: A, B de forma (…,1,2))."""
    D = B - A
    L = np.maximum((D * D).sum(-1), 1e-12)
    k = np.clip(((Q - A) * D).sum(-1) / L, 0.0, 1.0)
    return np.hypot(*np.moveaxis(A + D * k[..., None] - Q, -1, 0))


def _to_ring(Q, P):
    """Distancia de los puntos Q al contorno cerrado P."""
    P = _arr(P)
    return _seg_d(_arr(Q)[:, None], P[None], np.roll(P, -1, 0)[None]).min(1)


def _to_path(Q, P):
    P = _arr(P)
    return _seg_d(_arr(Q)[:, None], P[None, :-1], P[None, 1:]).min(1)


def _dense(P, closed=True, step=3.0):
    P = _arr(P)
    if closed:
        P = np.vstack([P, P[:1]])
    out = []
    for a, b in zip(P[:-1], P[1:]):
        n = max(1, int(math.ceil(np.hypot(*(b - a)) / step)))
        out.append(a + (b - a) * (np.arange(n) / n)[:, None])
    if not closed:
        out.append(P[-1:])
    return np.vstack(out)


def _haus(P, Q, closed=True):
    f = _to_ring if closed else _to_path
    return float(max(f(_dense(P, closed), Q).max(), f(_dense(Q, closed), P).max()))


def _line_err(Q, V):
    """Error de una línea abierta: lo que se aparta a los lados (que acabe un poco antes o después, en el borde de la pieza, da igual)."""
    def ext(P):
        P = _arr(P).copy()
        a, b = P[0] - P[1], P[-1] - P[-2]
        return np.vstack([P[:1] + a / max(np.hypot(*a), 1e-9) * 2, P, P[-1:] + b / max(np.hypot(*b), 1e-9) * 2])
    return float(max(_to_path(_dense(Q, False), ext(V)).max(), _to_path(_dense(V, False), ext(Q)).max()))


def _rdp(P, tol):
    """Índices que quedan de una polilínea abierta."""
    keep, todo = {0, len(P) - 1}, [(0, len(P) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d = _seg_d(P[a + 1:b], P[a], P[b])
        k = int(np.argmax(d))
        if d[k] > tol:
            k += a + 1
            keep.add(k)
            todo += [(a, k), (k, b)]
    return sorted(keep)


def _thin(P, closed, tol=0.06):
    P = _arr(P)
    k = np.hypot(*(P - np.roll(P, 1, 0)).T) > 0.01
    if not closed:
        k[0] = True
    P = P[k]
    if len(P) < 4:
        return P
    if not closed:
        return P[_rdp(P, tol)]
    a = int(np.argmax(np.hypot(*(P - P.mean(0)).T)))         # se empieza por el vértice más lejano: seguro que es una esquina
    P = np.roll(P, -a, 0)
    b = int(np.argmax(np.hypot(*(P - P[0]).T)))
    return np.vstack([P[:b + 1][_rdp(P[:b + 1], tol)], np.vstack([P[b:], P[:1]])[_rdp(np.vstack([P[b:], P[:1]]), tol)][1:-1]])


def _circle(P):
    """(centro, radio) si el contorno es un círculo."""
    P = _arr(P)
    if len(P) < 9:
        return None
    c = P.mean(0)
    r = np.hypot(*(P - c).T)
    if np.ptp(r) > max(0.12, 0.012 * r.mean()):
        return None
    L = np.hypot(*(np.roll(P, -1, 0) - P).T)
    return (c, float(r.mean())) if L.max() < 0.75 * r.mean() else None


def _corners(P, closed):
    """¿Qué vértices son esquinas de verdad? (se conservan siempre)."""
    n = len(P)
    a, b = P - np.roll(P, 1, 0), np.roll(P, -1, 0) - P
    la, lb = np.hypot(*a.T), np.hypot(*b.T)
    ang = np.abs(np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
    m = np.minimum(la, lb)
    k = ((ang > 32) & (m > 2.2)) | ((ang > 14) & (m > 14)) | ((ang > 60) & (m > 1.2))
    if not closed:
        k[0] = k[n - 1] = True
    return k


# ------------------------------------------------------------------------------------------------------------ ejes compartidos
class Ruler:
    """Regla de un eje del avión: la misma cota da siempre el mismo número entero de pasos (`g` mm) en todas las piezas que la usan."""

    def __init__(self, g, sym, key=("L",)):
        self.g, self.sym, self.key, self.vals, self.groups = g, sym, key, [], None

    def add(self, v):
        self.vals.append(abs(v) if self.sym else v)

    def close(self):
        """Cotas casi iguales (la pestaña y su ranura con holgura) → un solo número."""
        V, out, span = np.unique(np.round(self.vals, 4)), [], 0.3 * self.g
        K = np.split(V, np.where(np.diff(V) > 0.04 * self.g)[0] + 1) if len(V) else []          # (dos cotas a milésimas nunca se separan)
        for k in K:
            if out and k[-1] - out[-1][0] <= span:
                out[-1][1] = k[-1]
            else:
                out.append([k[0], k[-1]])
        self.groups = [(a - 1e-4, b + 1e-4, self._r(0.5 * (a + b))) for a, b in out]
        self.starts = np.array([q[0] for q in self.groups])

    def _r(self, v):
        return int(math.copysign(math.floor(abs(v) / self.g + 0.5 + 1e-9), v))

    def __call__(self, v, near=0.0):
        """`near`: si hay una cota de otra pieza a esa distancia, su número."""
        s = -1 if self.sym and v < 0 else 1
        u = abs(v) if self.sym else v
        if near and self.groups:
            q = min(self.groups, key=lambda q: max(q[0] - u, u - q[1], 0.0))
            if max(q[0] - u, u - q[1]) <= near:
                return s * q[2]
        if len(self.starts):
            k = int(np.searchsorted(self.starts, u, "right")) - 1
            if k >= 0 and u <= self.groups[k][1]:
                return s * self.groups[k][2]
        return s * self._r(u)


class Axis:
    """Eje local (0 = x, 1 = y) de una pieza: tramos [(lo, hi, regla, signo, desfase)]; en las piezas que se doblan, uno por cara."""

    def __init__(self, segs):
        self.segs = sorted(segs, key=lambda s: s[0])

    def seg(self, v):
        for s in self.segs[:-1]:
            if v <= s[1] + 1e-6:
                return s
        return self.segs[-1]

    def register(self, v):
        _, _, r, s, o = self.seg(v)
        r.add(s * v + o)

    def close(self):
        self.base, acc, last = [], None, None
        for lo, hi, r, s, o in self.segs:
            n = s * r(s * lo + o)
            b = 0 if acc is None else acc - n
            if acc is None:
                self.c = s * o / r.g
            else:
                real = self.c - s * o / r.g                   # la pieza es una sola lámina: sus cotas de verdad no dan saltos en los pliegues
                if last[2] is r and last[3] == s or "L" in (r.key[0], last[2].key[0]):
                    b = int(math.floor(real + 0.5))
                elif abs(b - real) > 0.7:                     # cada cara mide lo que su vecina, pero sin que la suma se vaya
                    b -= int(math.copysign(1, b - real))
            self.base.append(b)
            acc, last = b + s * r(s * hi + o), (lo, hi, r, s, o)

    def _b(self, v):
        for q, b in zip(self.segs[:-1], self.base):
            if v <= q[1] + 1e-6:
                return q, b
        return self.segs[-1], self.base[-1]

    def n(self, v, near=0.0):
        (_, _, r, s, o), b = self._b(v)
        return b + s * r(s * v + o, near)

    def like(self, v, other):
        """El número que tiene en `other` (eje de otra pieza con la misma regla) la esquina que cae donde `v`; None si no hay."""
        (_, _, r, s, o), b = self._b(v)
        m = [(abs(w - s * v - o), w) for q, w in other if q is r]
        return b + s * r(min(m)[1]) if m and min(m)[0] < 0.6 * r.g else None

    def f(self, v):
        """Lo mismo sin redondear (en pasos): para medir el error."""
        return self.c + v / self.segs[0][2].g


class Item:
    """Una pieza distinta: su contorno, agujeros y líneas, en la copia de referencia."""

    def shift(self, o):
        f = self.f
        self.f = lambda P: f(P) + o
        for L in [self.out] + self.hl:
            L.true = L.true + o


def _pieces(d, foam, plan):
    """`foam_fold.pieces`, pero sin quedarse sin trazado por una pieza que el doblado no sepa colocar: ésa se mide sola, con sus propios números."""
    try:
        G, P = ff.pieces(d, foam, plan and plan["parts"])
    except Exception:
        G, P = ff._rebuild(d, foam), []
        G.update(park=(0.0, 0.0, 0.0), done={})
        for p in G["parts"]:
            try:
                P.append(ff._build_piece(p, G, 0))
            except Exception:
                continue
    if plan:                                                 # lo que manda son los planos: una pieza del doblado que no sea igual no sirve de guía
        O = {q["id"]: _arr(next(c["pts"] for c in q["paths"] if c["type"] == "cut" and c["closed"])) for q in plan["parts"] if any(c["type"] == "cut" and c["closed"] for c in q["paths"])}
        same = lambda p: p.id in O and np.abs(_arr(p.outline()).max(0) - O[p.id].max(0)).max() < 0.1 and abs(abs(fb._area(_arr(p.outline()))) - abs(fb._area(O[p.id]))) < 2
        P = [pc for pc in P if same(pc.p)]
    return G, P


def _build(d, foam, raw, warn):
    """→ (G, [Piece], [Item]): piezas de los planos + dónde van en el avión."""
    pl = fb.plans(raw) if d.get("radio") else None
    G, P = _pieces(d, foam, pl if foam.get("wing_tech") else None)
    recs = [{"id": p.id, "num": p.num, "name": p.name, "name_mirror": p.name_mirror, "qty": p.qty, "mirror": p.mirror, "group": p.group, "foam": p.foam,
             "where": p.where, "how": p.how, "paths": p.paths, "grain": p.grain} for p in G["parts"]]
    W = [w["msg"] for w in G["ctx"]["warns"]]
    if pl:                                                   # servos y mandos: sus huecos y piezas sólo salen de los planos completos
        G["plan"] = pl["summary"]
        grain = {r["id"]: r["grain"] for r in recs}
        recs = [dict(q, grain=grain.get(q["id"], False)) for q in pl["parts"]]
        W = pl["warnings"]
    warn += W
    out = []
    for r in recs:
        it = Item()
        it.__dict__.update({k: r[k] for k in ("id", "num", "name", "name_mirror", "qty", "mirror", "group", "foam", "where", "how", "grain")})
        o = next((q for q in r["paths"] if q["type"] == "cut" and q["closed"]), None)
        if o is None:
            continue
        it.outline = _arr(o["pts"])
        it.holes = [q for q in r["paths"] if q["type"] == "cut" and q["closed"] and q is not o]
        it.open = [q for q in r["paths"] if not q["closed"] and q["type"] != "text" and not q.get("arrow")]
        it.rem = [q for q in r["paths"] if q["type"] == "remove"]
        it.refs = [q for q in r["paths"] if q["type"] == "ref" and q["closed"]]
        it.points_print = sum(len(q["pts"]) for q in r["paths"] if q["type"] != "text")
        out.append(it)
    return G, P, out


def _copies(P):
    cop = []
    for pc in P:
        T = ff.facet_mats(pc.json_like())
        for side, M in pc.places:
            cop.append({"id": pc.id, "p": pc.p, "pc": pc, "side": side, "M": M, "T": T, "step": 0})
    return cop


def _rulers(G, P, items, cop, J, g):
    """Reparte reglas a los ejes de cada pieza: X, Y o Z del avión si van paralelos; si no, los de la pieza con la que se toca; si no, los suyos."""
    R, N, reps = {}, {}, {}

    def ruler(key):
        if key not in R:
            R[key] = Ruler(g, key == ("W", 1) or key[0] == "spar", key)
        return R[key]
    ref, fixed = {}, set()
    for c in cop:
        if c["id"] not in ref or (ref[c["id"]]["side"] == "L" and c["side"] != "L"):
            ref[c["id"]] = c
    for pid, c in ref.items():
        pc = c["pc"]
        sk = G["skin"].get(id(pc.p))
        lo0 = getattr(pc.p, "lo0", np.zeros(2))
        if pc.kind == "skin":                                 # lámina curvada: mide desde el borde de ataque (0) y desde su raíz
            for f in pc.facets:
                N[pid, f["id"], 0] = (("skin", sk[0], sk[3]) if sk else ("L", pid, 0), 1, float(lo0[0]))
                N[pid, f["id"], 1] = (("le",), 1, float(lo0[1]))
            fixed.add(pid)
            continue
        if pc.kind == "spar" and sk:                          # largueros de un ala: el mismo ancho a los dos lados de la unión
            for f in pc.facets:
                N[pid, f["id"], 0] = (("L", pid, 0), 1, float(lo0[0]))
                N[pid, f["id"], 1] = (("spar", sk[0]), 1, float(lo0[1]))
            fixed.add(pid)
            continue
        if sk and pc.kind == "plate" and sk[2] in ("skin", "step", "dbl"):       # capas de una misma placa: todas desde el mismo borde de ataque
            _, wc, _, y0, _ = sk
            for f in pc.facets:
                N[pid, f["id"], 0] = (("plate", sk[0], 0), 1, float(lo0[0] + wc.yp(y0)))
                N[pid, f["id"], 1] = (("plate", sk[0], 1), 1, float(lo0[1] - wc.xle(y0)))
            fixed.add(pid)
            continue
        for f in pc.facets:
            M = c["M"] @ c["T"][f["id"]]
            m = 0.5 * (f["C"][0].min(0) + f["C"][0].max(0))
            X = M @ [m[0], m[1], 0.5 * sum(f["w"]), 1.0]
            for a in (0, 1):
                k = int(np.argmax(np.abs(M[:3, a])))
                if abs(M[k, a]) >= PAR:
                    s = 1 if M[k, a] > 0 else -1
                    N[pid, f["id"], a] = (("W", k), s, float(X[k] - s * m[a]))
    # ejes sueltos: por contacto con una cara paralela que ya tiene regla (o entre ellos)
    E = {}
    for i, j, kind, C in J:
        for ct in C:
            for (u, fu), (v, fv) in (((cop[i], ct["a"][0]), (cop[j], ct["b"][0])), ((cop[j], ct["b"][0]), (cop[i], ct["a"][0]))):
                if u["id"] == v["id"] or u is not ref[u["id"]] and v is not ref[v["id"]]:
                    continue
                E.setdefault((u["id"], fu), []).append((ct["len"], u, v, fv, ct["a"] if u is cop[i] else ct["b"]))
    todo = deque(k for k in N)

    def spread():
        while todo:
            vid, fv, b = todo.popleft()
            key, sb, ob = N[vid, fv, b]
            for (uid, fu), L in E.items():
                for _, u, v, gv, pts in sorted((q for q in L if q[2]["id"] == vid and q[3] == fv), key=lambda q: -q[0]):
                    if uid in fixed:
                        continue
                    MU, MV = u["M"] @ u["T"][fu], v["M"] @ v["T"][fv]
                    for a in (0, 1):
                        if (uid, fu, a) in N:
                            continue
                        dt = float(MU[:3, a] @ MV[:3, b])
                        if abs(dt) < PAR:
                            continue
                        s = 1 if dt > 0 else -1
                        x0 = np.append(np.asarray(pts[1][0], float), 1.0)
                        vb = float((np.linalg.inv(MV) @ (MU @ x0))[b])
                        N[uid, fu, a] = (key, sb * s, sb * (vb - s * float(x0[a])) + ob)
                        todo.append((uid, fu, a))
    spread()
    for pid, c in ref.items():
        for f in c["pc"].facets:
            for a in (0, 1):
                if (pid, f["id"], a) not in N:
                    lo0 = getattr(c["pc"].p, "lo0", np.zeros(2))
                    N[pid, f["id"], a] = (("L", pid, f["id"], a), 1, float(lo0[a]))
                    todo.append((pid, f["id"], a))
                    spread()
    for it in items:
        c = ref.get(it.id)
        it.ax = []
        for a in (0, 1):
            lo, hi = float(it.outline[:, a].min()), float(it.outline[:, a].max())
            own = lambda: [(lo, hi, ruler(("L", it.id, a)), 1, 0.0)]
            if c is None:
                it.ax.append(Axis(own()))
                continue
            gr = []
            for f in c["pc"].facets:
                key, s, o = N[it.id, f["id"], a]
                u, v = float(f["C"][0][:, a].min()), float(f["C"][0][:, a].max())
                k = next((q for q in gr if q[2] == key and q[3] == s and abs(q[4] - o) < 0.06), None)
                if k:
                    k[0], k[1] = min(k[0], u), max(k[1], v)
                else:
                    gr.append([u, v, key, s, o])
            gr.sort()
            if any(q[0] < p[1] - 0.05 for p, q in zip(gr, gr[1:])):                   # caras que se solapan en este eje: manda la mayor
                big = max(gr, key=lambda q: q[1] - q[0])
                gr = [big] if big[1] - big[0] > 0.98 * (hi - lo) else []
            if not gr:
                it.ax.append(Axis(own()))
                continue
            segs = []
            for q in list(gr):                                # caras casi en el mismo plano (un lateral que se cierra 1° hacia la cola): la misma regla seguida
                p = gr[gr.index(q) - 1] if q is not gr[0] else None
                if p and p[2] == q[2] and p[3] == q[3] and abs(p[4] - q[4]) < 0.4 * g and q[0] - p[1] < 0.05:
                    k = (p[1] - p[0]) / max(q[1] - p[0], 1e-6)
                    p[1], p[4] = q[1], p[4] * k + q[4] * (1 - k)
                    gr.remove(q)
            for q in gr:
                if segs and q[0] - segs[-1][1] > 0.05:                                # tira vacía entre dos caras
                    segs.append((segs[-1][1], q[0], ruler(("L", it.id, a, len(segs))), 1, -segs[-1][1]))
                segs.append((q[0], q[1], ruler(q[2]), q[3], q[4]))
            it.ax.append(Axis(segs))
    return R, ref


# ------------------------------------------------------------------------------------------------------------ menos puntos
def _reduce(Q, prim, must, closed, tol, extra=True, pin=None):
    """Q: vértices verdaderos en pasos (float); prim: sus enteros; must: esquinas obligadas. → [(índice, (x, y))…] con los menos tramos posibles."""
    n = len(Q)
    if must.all() or n < 3:
        return [(i, tuple(prim[i])) for i in range(n)]
    if closed:
        s0 = int(np.argmax(must)) if must.any() else 0
        idx = [(s0 + k) % n for k in range(n)] + [s0]
        must = must.copy()
        must[s0] = True
    else:
        idx = list(range(n))
    cand = []
    for k, i in enumerate(idx):
        c = [tuple(int(v) for v in prim[i])]
        if not must[i] and extra:
            t = Q[idx[min(k + 1, len(idx) - 1)]] - Q[idx[max(k - 1, 0)]]
            nn = np.array([t[1], -t[0]]) / max(np.hypot(*t), 1e-9)
            for s in (0.65 * tol, -0.65 * tol):
                q = tuple(int(math.floor(v + 0.5)) for v in Q[i] + nn * s)
                if q not in c and np.hypot(*(np.array(q) - Q[i])) <= tol:
                    c.append(q)
        cand.append(np.array(c, float))
    m = len(idx)
    X, wt = Q[idx], np.ones(len(idx))
    if pin is not None:                                      # donde se apoya otra pieza manda su número, y con menos margen
        k, X = pin[idx], X.copy()                            # (pin: 0 = no; 1 y 2 = en qué coordenada, x o y)
        for a in (0, 1):
            X[k == a + 1, a] = prim[idx][k == a + 1, a]
        q = (k > 0) & must[idx]                              # (una esquina va justo a su número)
        X[q] = prim[idx][q]
        wt[k > 0] = 3.0
    best = [np.full(len(c), np.inf) for c in cand]
    prev = [[None] * len(c) for c in cand]
    best[0][:] = 0
    for a in range(m - 1):
        miss = 0
        for b in range(a + 1, m):
            A, B = cand[a][:, None, None], cand[b][None, :, None]
            e = (_seg_d(X[None, None, a:b + 1], A, B) * wt[a:b + 1]).max(-1)
            flat = (np.abs(cand[a][:, None] - cand[b][None]) < 0.5).any(-1)
            cost = best[a][:, None] + 1.0 + 0.04 * e - 0.02 * flat
            ok = e <= tol
            if b == a + 1:                                   # al vértice siguiente siempre se puede ir, aunque salga caro
                cost, ok = np.where(ok, cost, cost + 4 * e), np.ones_like(ok)
            elif not ok.any():
                miss += 1
            if ok.any():
                miss = 0
                cost = np.where(ok, cost, np.inf)
                k = np.argmin(cost, 0)
                v = cost[k, np.arange(cost.shape[1])]
                for q in np.where(v < best[b] - 1e-9)[0]:
                    best[b][q], prev[b][q] = v[q], (a, int(k[q]))
            if must[idx[b]] or miss > 3:
                break
    out, st = [], (m - 1, int(np.argmin(best[-1])))
    while st is not None:
        out.append((idx[st[0]], tuple(int(v) for v in cand[st[0]][st[1]])))
        st = prev[st[0]][st[1]] if st[0] else None
    out.reverse()
    if closed:
        out.pop()
    r = []
    for o in out:
        if not r or r[-1][1] != o[1]:
            r.append(o)
    if closed and len(r) > 1 and r[0][1] == r[-1][1]:
        r.pop()
    return r


def _arcs(Q, red, closed, tol, g, prim=None, pin=None):
    """Tramos curvos que son un arco de compás: [(k0, k1, centro, radio)] sobre los índices de `red` (k1 puede dar la vuelta)."""
    n, out, k = len(red), [], 0
    N = len(Q)
    while k < n - 2:
        hit = None
        for e in range(min(n - 1 if not closed else n, k + 12), k + 2, -1):
            i0, i1 = red[k][0], red[e % n][0]
            ids = list(range(i0, i1 + 1)) if i1 > i0 else list(range(i0, N)) + list(range(0, i1 + 1))
            if len(ids) < 5:
                continue
            X = Q[ids]
            A = np.c_[2 * X, np.ones(len(X))]
            s, *_ = np.linalg.lstsq(A, (X ** 2).sum(1), rcond=None)
            c = np.round(s[:2])
            a, b = np.array(red[k][1], float), np.array(red[e % n][1], float)
            r = round(0.5 * (np.hypot(*(a - c)) + np.hypot(*(b - c))))
            if not 5 / g <= r <= 220 / g or max(abs(np.hypot(*(a - c)) - r), abs(np.hypot(*(b - c)) - r)) > 0.45 * tol:
                continue
            if np.abs(np.hypot(*(_dense(X, False, 2.0) - c).T) - r).max() > 0.8 * tol:
                continue
            if pin is not None and pin[ids].any() and np.abs(np.hypot(*(prim[ids][pin[ids] > 0] - c).T) - r).max() > 0.33 * tol:
                continue
            ang = np.unwrap(np.arctan2(*(X - c).T[::-1]))
            if abs(ang[-1] - ang[0]) < math.radians(35) or (np.diff(ang) * np.sign(ang[-1] - ang[0]) < -0.02).any():
                continue
            hit = (k, e, tuple(int(v) for v in c), int(r), bool(ang[-1] > ang[0]))
            break
        if hit:
            out.append(hit)
            k = hit[1]
        else:
            k += 1
    return out


def _table(Q, i0, i1, a, tol, org, up0, g, Z=()):
    """Curva como tabla: marcas cada 1 o 2 cm (o cada 5 mm en la nariz) a lo largo del eje `a` desde `org`; → [(d, h, punto)…] o None."""
    N = len(Q)
    ids = list(range(i0[0], i1[0] + 1)) if i1[0] > i0[0] else list(range(i0[0], N)) + list(range(0, i1[0] + 1))
    X = Q[ids]
    s = np.sign(X[-1, a] - X[0, a])
    if s == 0 or (np.diff(X[:, a]) * s < -1e-6).any():
        return None
    u, h = X[:, a] * s, X[:, 1 - a]
    k5 = int(round(5 / g))
    lo, hi = sorted((i0[1][a], i1[1][a]))
    st = [v for v in range(org + k5, hi, k5) if v > lo + 1 / g]
    if s < 0:
        st.reverse()
    pts, must = [np.array(i0[1], float)], [True]
    for v in st:
        p = np.zeros(2)
        p[a], p[1 - a] = v, math.floor(np.interp(v * s, u, h) + 0.5)
        pts.append(p)
        must.append(False)
    pts.append(np.array(i1[1], float))
    m = len(pts)
    pts = np.array(pts)
    wide = [0.0] + [0.0 if (v - org) % (2 * k5) == 0 else 0.45 for v in st] + [0.0]
    best, prev = [0.0] + [math.inf] * (m - 1), [None] * m
    D = _dense(X, False, 2.0)
    wt = np.ones(len(D))
    if len(Z):                                               # donde se apoya otra pieza, con menos margen
        D, wt = np.vstack([D, Z]), np.r_[wt, np.full(len(Z), 3.0)]
    for p in range(m - 1):
        if best[p] == math.inf:
            continue
        for q in range(p + 1, m):
            w = ((D[:, a] * s >= pts[p, a] * s - 1e-9) | (p == 0)) & ((D[:, a] * s <= pts[q, a] * s + 1e-9) | (q == m - 1))
            if w.any() and (_seg_d(D[w], pts[p], pts[q]) * wt[w]).max() > tol:
                if q > p + 1:
                    if _seg_d(D[w], pts[p], pts[q]).max() > 2.5 * tol:
                        break
                    continue
                return None
            c = best[p] + 1 + wide[q]
            if c < best[q]:
                best[q], prev[q] = c, p
    if best[-1] == math.inf:
        return None
    seq, q = [], prev[-1]
    while q:
        seq.append(q)
        q = prev[q]
    return [(int(abs(pts[q, a] - org)), int(pts[q, 1 - a] - up0), (int(pts[q, 0]), int(pts[q, 1]))) for q in seq[::-1]]


class Loop:
    """Contorno cerrado ya reducido: V = [(x, y)…] y entre cada dos, None (recta) o una curva {kind, …}."""

    def __init__(self, V, E=None, hole=False, true=None):
        self.V, self.E, self.hole, self.true = [tuple(v) for v in V], E or [None] * len(V), hole, true
        self.circle = None

    def poly(self, arc_step=math.radians(6)):
        """Polígono de lo que de verdad se dibuja (en pasos)."""
        if self.circle:
            c, r = self.circle
            a = np.arange(0, 2 * math.pi, arc_step)
            return np.c_[c[0] + r * np.cos(a), c[1] + r * np.sin(a)]
        out = []
        for k, v in enumerate(self.V):
            out.append(v)
            e = self.E[k]
            if e:
                out += curve_pts(e, v, self.V[(k + 1) % len(self.V)], arc_step)
        return np.array(out, float)

    def bbox(self):
        P = self.poly()
        return P.min(0), P.max(0)


def curve_pts(e, a, b, step=math.radians(6)):
    if e["kind"] == "ordinates":
        return [q[2] for q in e["rows"]]
    c, r = np.array(e["c"], float), e["r"]
    t0, t1 = math.atan2(a[1] - c[1], a[0] - c[0]), math.atan2(b[1] - c[1], b[0] - c[0])
    t1 += 2 * math.pi * (1 if e["ccw"] and t1 <= t0 else -1 if not e["ccw"] and t1 >= t0 else 0)
    n = max(2, int(abs(t1 - t0) / step))
    return [(c[0] + r * math.cos(t0 + (t1 - t0) * k / n), c[1] + r * math.sin(t0 + (t1 - t0) * k / n)) for k in range(1, n)]


def _insert(P, pins):
    """Mete en el contorno los puntos donde se apoya otra pieza. → (contorno, cuáles son)."""
    P = [tuple(p) for p in P]
    k = [False] * len(P)
    for q in pins:
        A = np.array(P)
        q, what = q[0], q[1:]
        d = _seg_d(np.array(q, float)[None], A, np.roll(A, -1, 0))
        i = int(np.argmin(d))
        if d[i] > 0.3:
            continue
        h = np.hypot(*(A - q).T)
        if h.min() < 1.0:
            k[int(np.argmin(h))] = k[int(np.argmin(h))] or what
            continue
        P.insert(i + 1, tuple(q))
        k.insert(i + 1, what)
    return np.array(P), k


def _pins(items, cop, J, t):
    """Sitios del contorno de cada pieza donde llega el canto de otra que ocupa todo su ancho (cuadernas en piso, techo y laterales)."""
    by = {it.id: it for it in items}

    def face(e):
        w = np.asarray(e[1], float)[:, 2]
        return bool(np.abs(w).max() < 0.02 or np.abs(w - t).max() < 0.02)
    for it in items:
        it.pins = []
    for i, j, kind, C in J:
        for ct in C:
            if ct["how"] == "area":
                continue
            for c, k, c2 in ((cop[i], "a", cop[j]), (cop[j], "b", cop[i])):
                fa, fb_ = face(ct["a"]), face(ct["b"])       # se ajusta la que recibe el canto; en la duda, la que no es cuaderna, o la segunda
                on = "a" if fa and not fb_ or fa == fb_ and getattr(cop[j]["p"], "group", "") == "former" and getattr(cop[i]["p"], "group", "") != "former" else "b"
                if k != on:
                    continue
                it = by.get(c["id"])
                P = _arr([p[:2] for p in ct[k][1]])
                L = np.hypot(*(P[-1] - P[0]))
                if it is None or it.group == "rib" or "_web_" in it.id or L < 8 or _seg_d(P, P[0], P[-1]).max() > 0.3:
                    continue
                u = (P[-1] - P[0]) / L
                if max(abs(u)) < 0.999:
                    continue
                O = it.outline
                D = np.roll(O, -1, 0) - O
                den = u[0] * D[:, 1] - u[1] * D[:, 0]
                with np.errstate(all="ignore"):
                    s = ((O[:, 0] - P[0, 0]) * D[:, 1] - (O[:, 1] - P[0, 1]) * D[:, 0]) / den
                    q = ((O[:, 0] - P[0, 0]) * u[1] - (O[:, 1] - P[0, 1]) * u[0]) / den
                s = s[(np.abs(den) > 0.5 * np.hypot(*D.T)) & (q >= 0) & (q < 1)]          # (bordes que cruza, no por los que corre)
                for e in (0.0, L):
                    m = s[np.abs(s - e) < t + 3.5]
                    if len(m):
                        v = P[0] + u * m[np.argmin(np.abs(m - e))]
                        if c2["id"] in by and not any(math.dist(v, w[0]) < 2.5 for w in it.pins):
                            it.pins.append((v, int(np.argmax(np.abs(u))), by[c2["id"]]))


def _half(Q, N, must, pin, a):
    """Si el contorno es simétrico respecto de la coordenada `a`, su mitad de abajo → (suma de cotas simétricas, (Q, N, must, pin) de la media)."""
    lo, hi = Q[:, a].min(), Q[:, a].max()
    R = Q.copy()
    R[:, a] = lo + hi - R[:, a]
    if _to_ring(R, Q).max() > 0.15:
        return None
    c = 0.5 * (lo + hi)
    S = int(N[int(np.argmin(Q[:, a])), a] + N[int(np.argmax(Q[:, a])), a])
    n = len(Q)
    low = Q[:, a] < c - 0.02
    st = [k for k in range(n) if low[k] and not low[k - 1]]
    if len(st) != 1:
        return None
    ids = [st[0]]
    while low[(ids[-1] + 1) % n]:
        ids.append((ids[-1] + 1) % n)
    q, m, u, w = [Q[k] for k in ids], [N[k] for k in ids], [must[k] for k in ids], [pin[k] for k in ids]
    for end, (i, j) in enumerate(((ids[0] - 1, ids[0]), (ids[-1], (ids[-1] + 1) % n))):        # corte con el eje
        A, B = Q[i], Q[j]
        k = (c - A[a]) / (B[a] - A[a])
        p = A + (B - A) * k
        near = i if end == 0 else j
        on = abs(Q[near, a] - c) < 0.02
        v = np.zeros(2, int)
        v[a] = S // 2
        inn = N[ids[0] if end == 0 else ids[-1]]
        v[1 - a] = N[near, 1 - a] if on else inn[1 - a] if abs(A[1 - a] - B[1 - a]) < 0.05 else int(math.floor(p[1 - a] + 0.5))
        pos = 0 if end == 0 else len(q)
        q.insert(pos, p)
        m.insert(pos, v)
        u.insert(pos, True)
        w.insert(pos, 0)
    return S, (np.array(q), np.array(m), np.array(u), np.array(w))


def _is_rect(P):
    P = _thin(P, True)
    if len(P) != 4:
        return False
    D = np.abs(np.roll(P, -1, 0) - P)
    return bool((D.min(1) < 0.05).all())


def _shape(it, tol, g):
    """Contorno y agujeros de una pieza con los menos puntos: it.out (Loop) e it.hl ([Loop])."""
    fx, fy = it.ax
    f = lambda P: np.c_[[fx.f(v) for v in P[:, 0]], [fy.f(v) for v in P[:, 1]]]
    circ = _circle(it.outline)
    if circ:                                                 # un disco: su centro, en un número entero (da igual dónde caiga)
        c0 = np.array([fx.f(circ[0][0]), fy.f(circ[0][1])])
        c0 = np.floor(c0 + 0.5) - c0
        f0, f = f, lambda P: f0(P) + c0
    n = lambda P: np.floor(f(_arr(P)) + 0.5).astype(int) if circ else np.c_[[fx.n(v) for v in P[:, 0]], [fy.n(v) for v in P[:, 1]]].astype(int)
    T = tol / g
    lo = n(it.outline).min(0)

    def ring(P, hole, override=None):
        P = _arr(P)
        circ = _circle(P)
        if circ and not override:
            c, r = circ
            cc = np.array([c])
            L = Loop([], hole=hole, true=f(_arr(P)))
            C = n(cc)[0] if not hole else np.floor(f(cc)[0] + 0.5).astype(int)
            L.circle = ((int(C[0]), int(C[1])), round(2 * r / g) / 2 if r > 3 and hole else max(2, round(r / g)) if not hole else r / g)          # agujeros pequeños: con un pincho, a su diámetro
            return L
        P = _thin(P, True)
        pin = np.zeros(len(P), bool)
        if not hole and len(it.pins) and not override:
            P, what = _insert(P, it.pins)
            pin = np.array([bool(q) for q in what])
        Q = f(P)
        if override:
            (x0, x1), (y0, y1) = override
            m = P.mean(0)
            V = [((x0 if p[0] < m[0] else x1), (y0 if p[1] < m[1] else y1)) for p in P]
            return Loop(V, hole=hole, true=Q)
        if hole and len(Q) == 4 and not _is_rect(P):         # ranura girada: de las cuadrículas de alrededor, las esquinas que mejor guardan su largo y su ancho
            C = [[(x, y) for x in (math.floor(q[0]), math.floor(q[0]) + 1) for y in (math.floor(q[1]), math.floor(q[1]) + 1) if math.hypot(x - q[0], y - q[1]) <= T] or [tuple(np.floor(q + 0.5).astype(int))] for q in Q]
            side = [math.dist(Q[k], Q[k - 1]) for k in range(4)]
            V = min(itertools.product(*C), key=lambda V: max(abs(math.dist(V[k], V[k - 1]) - side[k]) for k in range(4)) + 0.3 * max(math.dist(v, q) for v, q in zip(V, Q)))
            return Loop([(int(x), int(y)) for x, y in V], hole=True, true=Q)
        must = np.zeros(len(P), bool)
        at = [bool(_seg_d(p[None], P[k - 1], P[(k + 1) % len(P)])[0] > 1e-6) for k, p in enumerate(P)]       # (los clavos que son esquina, siguen siéndolo)
        at = np.array(at) | ~pin
        must[at] = _corners(P[at], True)
        N = n(P)
        C = np.where(must)[0]
        for i, j in zip(C, np.roll(C, -1)) if len(C) > 2 else ():       # lados cortos (los de una pestaña) casi paralelos al canto: paralelos
            for a in (0, 1):
                if N[i, a] != N[j, a] and abs(P[i, a] - P[j, a]) < 0.5 * g and 3 < math.dist(P[i], P[j]) < 30:
                    m = 0.5 * (Q[i, a] + Q[j, a])
                    N[i, a] = N[j, a] = min((N[i, a], N[j, a]), key=lambda v: abs(v - m))
        for k in np.where(pin)[0]:                           # ahí manda el número de la esquina de la otra pieza
            a, iu = what[k]
            m = it.ax[a].like(float(P[k, a]), iu.marks)
            side = [next((j % len(P) for j in range(k + w, k + w * len(P), w) if what[j % len(P)] is False or not what[j % len(P)]), k) for w in (-1, 1)]
            u, v = side
            flat = must[u] and must[v] and N[u, a] == N[v, a] and max(abs(P[u, a] - P[v, a]), abs(P[u, a] - P[k, a])) < 0.35         # lado recto entre dos esquinas
            if m is None or flat:
                pin[k] = False
            else:
                N[k, a] = m
        pin = np.array([what[k][0] + 1 if q else 0 for k, q in enumerate(pin)], int) if pin.any() else pin.astype(int)
        lo_ = lo if not hole else np.floor(Q.min(0)).astype(int)

        def solve(Q, N, must, pin, closed):
            """→ (V, E): puntos y lo que va detrás de cada uno (None = recta, o una curva)."""
            red = _reduce(Q, N, must, closed, T, True, pin)
            m = len(red)
            V, E, drop = [r[1] for r in red], [None] * m, set()
            for a, b, c, r, ccw in _arcs(Q, red, closed, T, g, N, pin) if m > 4 - (not closed) else []:       # primero arco de compás; si no, tabla de alturas
                E[a] = {"kind": "arc", "c": c, "r": r, "ccw": ccw}
                drop |= {k % m for k in range(a + 1, b)}
            hard = [k for k in range(m) if must[red[k][0]] or not closed and k in (0, m - 1)]
            for q, a in enumerate(hard if closed else hard[:-1]):
                b = hard[(q + 1) % len(hard)] if len(hard) > 1 else a
                span = [(a + k) % m for k in range(1, (b - a) % m or m)]
                if len(span) < 3 or any(k in drop or E[k] for k in span + [a]):
                    continue
                A, B = np.array(V[a], float), np.array(V[b], float)
                ax = 0 if abs(B[0] - A[0]) >= abs(B[1] - A[1]) else 1
                tb = _table(Q, red[a], red[b], ax, T, int(lo_[ax]), int(lo_[1 - ax]), g, N[[k for k in range(len(Q)) if pin[k] and (red[a][0] < k < red[b][0] or red[b][0] <= red[a][0] and (k > red[a][0] or k < red[b][0]))]])
                if tb and len(tb) <= len(span) + 3 and len(tb) >= 4:                  # (con 3 marcas, mejor puntos sueltos: la tabla hay que explicarla)
                    E[a] = {"kind": "ordinates", "rows": tb, "base": (int(lo_[0]), int(lo_[1])), "u": (1, 0) if ax == 0 else (0, 1), "v": (0, 1) if ax == 0 else (1, 0)}
                    drop |= set(span)
            keep = [k for k in range(m) if k not in drop]
            return [V[k] for k in keep], [E[k] for k in keep]
        for ax in ([a for a in (0, 1) if it.ax[a].segs[0][2].sym] if it.tight else sorted((1, 0), key=lambda a: not it.ax[a].segs[0][2].sym)):                                    # pieza simétrica: se resuelve media y la otra media es su espejo (la mitad de medidas distintas)
            r = _half(Q, N, must, pin, ax) if len(P) > 5 else None
            if r is None:
                continue
            S, q = r
            V, E = solve(*q, False)
            mir = lambda p: tuple(int(S - p[i]) if i == ax else int(p[i]) for i in (0, 1))
            V2, E2 = [mir(v) for v in V[::-1]], []
            for e in E[:-1][::-1]:
                if e and e["kind"] == "arc":
                    e = dict(e, c=mir(e["c"]))
                elif e:
                    e = dict(e, base=mir(e["base"]), rows=[(d, h, mir(p)) for d, h, p in e["rows"][::-1]],
                             **{k: tuple(-c if i == ax else c for i, c in enumerate(e[k])) for k in "uv"})
                E2.append(e)
            VV, EE = V[:-1] + V2[:-1], E[:-1] + E2
            if any(V[k] != V2[-1 - k] and abs(V[k][1 - ax] - V2[-1 - k][1 - ax]) > 0 for k in (0, -1)):
                continue
            # los dos puntos del eje: fuera si caen en mitad de una recta, o si repiten
            out = []
            m = len(VV)
            for k in range(m):
                p, v, x = VV[k - 1], VV[k], VV[(k + 1) % m]
                if v == x and not EE[k]:
                    continue
                if k in (0, len(V) - 1) and not EE[k] and not EE[k - 1] and p[1 - ax] == v[1 - ax] == x[1 - ax]:
                    continue
                out.append((v, EE[k]))
            L = Loop([v for v, _ in out], [e for _, e in out], hole, Q)
            if len(L.V) > 2 and len(set(L.V)) == len(L.V) and _haus(Q, L.poly()) <= 1.02 * T:
                return L
        return Loop(*solve(Q, N, must, pin, True), hole, Q)
    if not hasattr(it, "out") and it.group == "rib":
        it.out, it.f = _blunt(ring(it.outline, False), T, g), f
        return
    if not hasattr(it, "out"):                               # primero todos los contornos; los agujeros, cuando ya se sabe lo que mide cada pestaña
        it.out, it.f = ring(it.outline, False), f
        return
    it.hl = [ring(h["pts"], True, it.over.get(k)) for k, h in enumerate(it.holes)]
    it.err = max([_haus(L.true, L.poly()) * g for L in [it.out] + it.hl])
    it.f = f


def _across(P, o, u):
    """Lo que mide el contorno P a lo largo de la recta que pasa por `o` con dirección `u` (el trozo que contiene `o`)."""
    D = np.roll(P, -1, 0) - P
    den = u[0] * D[:, 1] - u[1] * D[:, 0]
    with np.errstate(all="ignore"):
        s = ((P[:, 0] - o[0]) * D[:, 1] - (P[:, 1] - o[1]) * D[:, 0]) / den
        q = ((P[:, 0] - o[0]) * u[1] - (P[:, 1] - o[1]) * u[0]) / den
    s = s[(np.abs(den) > 1e-9) & (q >= -1e-9) & (q <= 1 + 1e-9)]
    return s[s > 0].min() - s[s < 0].max() if (s > 0).any() and (s < 0).any() else None


def _follow_ribs(items, cop, J, T, g):
    """El canto con el que la costilla toca el alma mide lo que el alma YA dibujada en ese sitio (si no, la piel haría un escalón)."""
    by = {it.id: it for it in items}
    for i, j, _, C in J:
        for ct in C:
            for h, kh, u, ku in ((cop[i], "a", cop[j], "b"), (cop[j], "b", cop[i], "a")):
                it, iu = by.get(h["id"]), by.get(u["id"])
                if it is None or iu is None or iu.group != "rib" or "_web_" not in it.id:
                    continue
                P, U = it.f(_arr([p[:2] for p in ct[kh][1]])[[0, -1]]), iu.f(_arr([p[:2] for p in ct[ku][1]])[[0, -1]])
                L = np.hypot(*(P[1] - P[0]))
                if L * g < 4:
                    continue
                v = (P[1] - P[0]) / L
                o = P.mean(0)
                c0, c1 = _across(it.out.true, o, v), _across(it.out.poly(), o, v)
                V = np.array(iu.out.V, float)
                k = [int(np.argmin(np.hypot(*(V - q).T))) for q in U]
                if k[0] == k[1] or max(np.hypot(*(V[k[e]] - U[e])) for e in (0, 1)) > 2.5 / g:
                    continue
                d = V[k[1]] - V[k[0]]
                a = int(np.argmax(np.abs(d)))
                R = iu.out.true
                n = float(abs(np.subtract(*(R[int(np.argmin(np.hypot(*(R - V[q]).T)))][a] for q in k))))
                if c0 is not None and c1 is not None and abs(c1 - c0) < 1.2 / g and abs(c0 - n) < 1.5 / g:
                    n = c1
                dif = n - abs(d[a])                          # (si el alma acaba justo ahí, al menos lo que mide la costilla de verdad)
                if abs(dif) <= 0.8 / g:
                    continue
                st, best = int(np.sign(dif)) * int(np.sign(d[a])), None
                for e, s in ((1, st), (0, -st)):
                    W = [tuple(q) for q in iu.out.V]
                    W[k[e]] = tuple(int(q + (s if x == a else 0)) for x, q in enumerate(W[k[e]]))
                    M = Loop(W, iu.out.E, False, iu.out.true)
                    r = _haus(M.true, M.poly())
                    if r <= T and (best is None or r < best[0]):
                        best = (r, M)
                if best:
                    iu.out = best[1]


def _follow(items, cop, J, T, g):
    """La tira del borde de ataque se pega a lo largo de un borde inclinado del ala: su largo es el del ala YA dibujada, no el suyo redondeado aparte."""
    by, done = {it.id: it for it in items}, set()
    for i, j, _, C in J:
        for ct in C:
            for h, kh, u in ((cop[i], "a", cop[j]), (cop[j], "b", cop[i])):
                it, iu = by.get(h["id"]), by.get(u["id"])
                if it is None or iu is None or "_nose_" not in iu.id or iu.id in done or it.group != "wing" or iu.out.circle or any(iu.out.E):
                    continue
                P = it.f(_arr([p[:2] for p in ct[kh][1]])[[0, -1]])
                V, R = np.array(iu.out.V), iu.out.true
                a = int(np.argmax(np.ptp(R, axis=0)))
                L, n = np.hypot(*(P[1] - P[0])), float(np.ptp(R[:, a]))
                if L < 0.8 * n:
                    continue
                v = (P[1] - P[0]) / L
                w = np.array([-v[1], v[0]])
                for e in ((0.0, 0.8, -0.8) if _to_ring(P.mean(0)[None], it.out.true)[0] * g > 0.5 else (0.8, -0.8)):          # (en el propio borde, un pelo hacia dentro)
                    o = P.mean(0) + e / g * w
                    c0, c1 = _across(it.out.true, o, v), _across(it.out.poly(), o, v)
                    if c0 is not None and c1 is not None and abs(c0 - n) < 2:
                        want = c1 + n - c0
                        k = min((k for k in range(math.ceil(n - T), math.floor(n + T) + 1)), key=lambda k: abs(k - want), default=int(np.ptp(V[:, a])))      # de los que valen para la tira, el que más se acerca al ala
                        hi = V[:, a] == V[:, a].max()
                        if k != np.ptp(V[:, a]):
                            V[hi, a] = V[:, a].min() + k
                            iu.out.V = [(int(x), int(y)) for x, y in V]
                        done.add(iu.id)
                        break


def _blunt(L, T, g):
    """Puntas de costilla: dos marcas a 1 o 2 mm no hay quien las haga con regla; si cabe en el margen, una sola."""
    k = 0
    while k < len(L.V) and len(L.V) > 4:
        j = (k + 1) % len(L.V)
        a, b = L.V[k], L.V[j]
        if L.E[k] or math.dist(a, b) * g > 2.1:
            k += 1
            continue
        best = None
        for x in range(min(a[0], b[0]) - 1, max(a[0], b[0]) + 2):
            for y in range(min(a[1], b[1]) - 1, max(a[1], b[1]) + 2):
                V, E = [(x, y) if i == k else v for i, v in enumerate(L.V) if i != j], [L.E[j] if i == k else e for i, e in enumerate(L.E) if i != j]
                M = Loop(V, E, L.hole, L.true)
                e = _haus(L.true, M.poly())
                if e <= T and (best is None or e < best[0]):
                    best = (e, M)
        if best:
            L = best[1]
        else:
            k += 1
    return L


# ------------------------------------------------------------------------------------------------------------ ranuras y pestañas
def _slots(items, cop, J, g):
    """Uniones de encaje: qué agujero recibe qué pestaña. it.tabs[k] = (pieza que entra, su Axis, cotas de la pestaña, eje del agujero, cara baja)."""
    by = {it.id: it for it in items}
    for it in items:
        it.over, it.tabs, it.tight = {}, {}, False
    for i, j, kind, C in J:
        if kind != "encaje":
            continue
        for ct in C:
            for (h, kh), (u, ku) in (((cop[i], "a"), (cop[j], "b")), ((cop[j], "b"), (cop[i], "a"))):
                it, iu = by.get(h["id"]), by.get(u["id"])
                if it is None or iu is None:
                    continue
                X = _arr([p[:2] for p in ct[kh][1]])
                k = next((k for k, q in enumerate(it.holes) if _to_ring(X, q["pts"]).max() < 0.6 and _is_rect(q["pts"])), None)
                if k is None or k in it.tabs:
                    continue
                H = _arr(it.holes[k]["pts"])
                R = np.linalg.inv(h["M"] @ h["T"][ct[kh][0]]) @ (u["M"] @ u["T"][ct[ku][0]])
                a = int(np.argmax(np.abs(R[:2, 2])))                          # eje del agujero que cruza el grosor de la pestaña
                b = 1 - a
                c = int(np.argmax(np.abs(R[b, :2])))
                if abs(R[b, c]) < 0.985:
                    continue
                O = iu.outline
                v = R[b, 0] * O[:, 0] + R[b, 1] * O[:, 1] + R[b, 3]
                dep = R[2, 0] * O[:, 0] + R[2, 1] * O[:, 1] + R[2, 3]                  # altura sobre la plancha que lleva el agujero
                ends = []
                for q in (H[:, b].min(), H[:, b].max()):
                    m = np.abs(v - q)
                    m = np.where((m < 0.9) & (dep > -3) & (dep < iu.t + 3), 0.1 * np.abs(v - H[:, b].mean()) / 100, 9.0)      # de las esquinas de la pestaña en ese lado, la de más adentro
                    e = int(np.argmin(m))
                    ends.append((float(v[e]), float(O[e, c]), e) if m[e] < 0.9 else None)
                if None in ends:
                    continue
                w = np.array([R[a, 3], R[a, 3] + R[a, 2] * iu.t]) if abs(R[a, 2]) > PAR and abs(R[a, :2]).max() < 0.03 else None
                it.tabs[k] = (iu, c, ends, a, float(w.min()) if w is not None and abs(w.min() - H[:, a].min()) < 0.6 and abs(w.max() - H[:, a].max()) < 0.6 else None, R[b, :2] / np.hypot(*R[b, :2]))
                it.tight = iu.tight = True


def _slot_ints(it, g):
    for k, (iu, c, ends, a, low, way) in it.tabs.items():
        H = _arr(it.holes[k]["pts"])
        b = 1 - a
        ends = [(*q[:2], iu.f(iu.outline[q[2]][None])[0]) for q in ends]
        w = H[:, a].max() - H[:, a].min()
        W = int(math.ceil((w - (0.65 if g == 1 else 0.25)) / g - 1e-6))
        mid = [it.ax[q].f(0.5 * (H[:, q].min() + H[:, q].max())) for q in (0, 1)]
        x0 = it.ax[a].n(low) if low is not None else int(round(it.ax[a].f(0.5 * (H[:, a].min() + H[:, a].max())) - W / 2))
        V = np.array(iu.out.V)
        E = [V[int(np.argmin(np.hypot(*(V - q[2]).T)))][c] for q in ends]        # la pestaña tal como queda dibujada
        F = [V[int(np.argmin(np.hypot(*(V - q[2]).T)))] for q in ends]
        L = max(abs(int(E[1] - E[0])), int(math.ceil(abs((F[1] - F[0]) @ way) - SLOT_EASE / g)))      # (en un borde inclinado, su largo de verdad)
        y0 = it.ax[b].n(ends[0][0]) + int(E[0] - iu.ax[c].n(ends[0][1])) * (1 if (ends[1][0] - ends[0][0]) * (ends[1][1] - ends[0][1]) > 0 else -1)
        if abs(way[c]) < 0.9995:                             # pestaña en un borde inclinado: la ranura, donde el plano
            q = int(math.ceil((H[:, b].max() - H[:, b].min() - 0.65) / g))
            L = q if L < q <= abs((F[1] - F[0]) @ way) + 0.8 / g else L
            y0 = int(math.floor(mid[b] - L / 2 + 0.5))
        if g < 1:                                            # medidas finas: con la holgura del plano (medio milímetro)
            L += (L + 1) * g - (H[:, b].max() - H[:, b].min()) < 0.35 and L + 1 - max(abs((F[1] - F[0]) @ way), abs(E[1] - E[0])) <= 0.8 / g
            x0, y0 = int(math.floor(mid[a] - W / 2 + 0.5)), int(math.floor(mid[b] - L / 2 + 0.5))
        lo, hi = (it.ax[a].f(v) for v in (H[:, a].min(), H[:, a].max()))
        dy = max(abs(it.ax[b].f(H[:, b].min()) - y0), abs(it.ax[b].f(H[:, b].max()) - y0 - L))
        far = lambda q: math.hypot(max(abs(lo - q[0]), abs(hi - q[0] - q[1])), dy) * g
        if g == 1 and far((x0, W)) > 0.95:                   # se aparta casi 1 mm del plano: un milímetro al lado, o más ancha si el grosor lo permite
            x0, W = min([(x0, W), (x0 - 1, W), (x0 + 1, W)] + [(x, W + 1) for x in (x0 - 1, x0) if W + 1 - iu.t <= 0.8], key=lambda q: (far(q) > 0.95, q[1], far(q)))
        o = [None, None]
        o[a], o[b] = (x0, x0 + W), (y0, y0 + L)
        it.over[k] = tuple(o)


# ------------------------------------------------------------------------------------------------------------ mover contornos
def _mover(flip, turn, off=(0, 0)):
    """Espejo (x → −x), giro y traslación sobre puntos sueltos o listas. → (función de puntos, función de direcciones)."""
    c, s = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[turn % 360]
    m = -1 if flip else 1
    d = lambda p: (c * m * p[0] - s * p[1], s * m * p[0] + c * p[1])
    return (lambda p: (lambda q: (q[0] + off[0], q[1] + off[1]))(d(p))), d


def _move(L, mv, flip):
    p, d = mv
    E = []
    for e in L.E:
        if e and e["kind"] == "arc":
            e = dict(e, c=p(e["c"]), ccw=e["ccw"] != flip)
        elif e:
            e = dict(e, base=p(e["base"]), u=d(e["u"]), v=d(e["v"]), rows=[(q[0], q[1], p(q[2])) for q in e["rows"]])
        E.append(e)
    r = Loop([p(v) for v in L.V], E, L.hole, None)
    if L.circle:
        r.circle = (p(L.circle[0]), L.circle[1])
    return r


# ------------------------------------------------------------------------------------------------------------ plantillas
def _templates(items, tol, g):
    """Piezas distintas con el mismo contorno (o en espejo): la segunda se calca de la primera."""
    T = tol / g
    for i, B in enumerate(items):
        B.tpl = None
        if not B.traced:
            continue
        bt = B.out.true
        blo, bhi = bt.min(0), bt.max(0)
        best = None
        for A in items[:i]:
            if not A.traced or A.tpl or abs(fb._area(A.outline) / max(fb._area(B.outline), 1e-9)) > 1.25 or abs(fb._area(A.outline) / max(fb._area(B.outline), 1e-9)) < 0.8:
                continue
            for flip in (False, True):
                for turn in (0, 90, 180, 270):
                    M = _move(A.out, _mover(flip, turn), flip)
                    lo, hi = M.bbox()
                    if np.abs((hi - lo) - (bhi - blo)).max() > 1.6 * T:
                        continue
                    at = np.array([_mover(flip, turn)[0](p) for p in A.out.true])
                    real = 0.5 * (blo + bhi - at.min(0) - at.max(0))
                    o = np.floor(real + 0.5).astype(int)
                    if B.tight:
                        o = np.round(B.out.bbox()[0] - lo).astype(int)
                        real = o
                    sh = o - real                            # la pieza entera se corre esta pizca (menos de 1 mm) para calcar la otra tal cual
                    mv = _mover(flip, turn, (int(o[0]), int(o[1])))
                    M = _move(A.out, mv, flip)
                    same = not M.circle and set(M.V) == set(B.out.V) and not any(M.E) and not any(B.out.E)
                    if B.tight and not same:
                        continue
                    e = 0.0 if same and B.err <= tol and not sh.any() else _haus(bt + sh, M.poly())
                    if e > T and not same:
                        continue
                    q = (e > 0.8 * T, flip, turn != 0, e, turn)
                    if best is None or q < best[0]:
                        best = (q, A, mv, flip, M, turn, sh)
        if best is None:
            continue
        _, A, mv, flip, M, turn, sh = best
        if sh.any():
            B.shift(sh)
            bt = bt + sh
        B.tpl, B.tflip, B.tturn = A, flip, turn
        M.true = bt
        B.out, B.tholes = M, set()
        for k, h in enumerate(B.hl):
            for q in A.hl:
                r = _move(q, mv, flip)
                if bool(r.circle) != bool(h.circle) or k in B.over and set(r.V) != set(h.V):
                    continue
                if _haus(h.true, r.poly()) <= T:
                    r.true = h.true
                    B.hl[k] = r
                    B.tholes.add(k)
                    break
        B.err = max(_haus(L.true, L.poly()) * g for L in [B.out] + B.hl)


# ------------------------------------------------------------------------------------------------------------ líneas de dentro
SKIP_REF = ("ventana", "fuselaje", "extradós", "solape", "borde del ala")
TYPE = {"cut": "cut", "score": "score", "bfold": "strip", "bevel": "bevel", "ref": "pencil"}


def _inner(it, tol, g, t):
    """Marcas, tiras, biseles, cortes abiertos y referencias → it.ln [{type, V, name, opt, gauge, strip}] e it.st [{lines, w, what, poly}]."""
    T = tol / g
    O = it.out.poly()
    loops = [it.out] + it.hl
    P0 = [v for L in loops for v in L.V]
    it.ln, it.st = [], []
    slotx = [_arr(it.holes[k]["pts"]) for k in it.over]
    used = {}

    def snap(q, edge):
        """Punto entero de una línea: el de otra ya marcada si coincide; si acaba en el borde, sobre el borde reducido."""
        c = [(math.hypot(p[0] - q[0], p[1] - q[1]), p) for p in P0]
        d, p = min(c) if c else (9e9, None)
        if d <= T:
            return p
        b = (math.floor(q[0] + 0.5), math.floor(q[1] + 0.5))
        if edge:
            N = [(b[0] + i, b[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
            dd = _to_ring(np.array(N, float), O) + 0.6 * np.hypot(*(np.array(N, float) - q).T)
            b = N[int(np.argmin(dd))]
        return b
    for q in it.open:
        ty = TYPE.get(q["type"])
        if ty is None:
            continue
        name = q.get("name") or ""
        P = _thin(q["pts"], False)
        if len(P) < 2 or np.hypot(*(P[-1] - P[0])) < 1.0 and len(P) < 3:
            continue
        opt = False
        if ty == "pencil":
            key = name.split(":")[0].split(" · ")[0]
            if key in SKIP_REF:
                continue
            if key.startswith(("Cuaderna", "Cortafuegos")):
                v = P[:, 0]
                if any(s[:, 0].min() - 0.6 <= v.min() and v.max() <= s[:, 0].max() + 0.6 for s in slotx) or v.max() < 0.6:
                    continue                                 # la ranura (o el borde) ya dice dónde va
            if key in ("Larguero en U", "Alma"):
                if key in used or key == "Alma" and "wing_top" in it.id:
                    continue                                 # una línea basta: el larguero (o el alma) se apoya en ella, en la cara de abajo
                used[key] = 1
                name = "borde del larguero en U" if key != "Alma" else "sitio del alma"
            elif key == "cuña":                              # hasta aquí se despega el papel y desde aquí se lija en cuña
                name = "raya de la cuña"
            else:
                opt = True
        D = _dense(P, False, 4.0)
        z = np.r_[0, np.cumsum(np.hypot(*np.diff(D, axis=0).T))]                # (en las puntas la línea llega al borde: ahí no cuenta)
        d = _to_ring(D, it.outline)
        if z[-1] > 6 * t:
            k = (z > 1.6 * t) & (z < z[-1] - 1.6 * t)
            D, d = D[k], d[k]
        dm = round(float(np.median(d)) / g) * g
        if ty in ("pencil", "bevel") and len(D) > 3 and 2 <= dm <= 2.3 * t and np.abs(d - dm).max() < max(0.6, 0.5 * g):
            A = it.f(P)
            V = []
            E0, E1 = O, np.roll(O, -1, 0)
            k = np.unique(_seg_d(it.f(D)[:, None], E0[None], E1[None]).argmin(1))      # los lados a los que va paralela (no los que cruza en las puntas)
            E0, E1 = E0[k], E1[k]
            for p in np.array([A[k] for k in _rdp(A, T)]):
                L2 = np.maximum(((E1 - E0) ** 2).sum(1), 1e-9)
                k = np.clip(((p - E0) * (E1 - E0)).sum(1) / L2, 0, 1)
                F = E0 + (E1 - E0) * k[:, None]
                r = np.hypot(*(F - p).T)
                m = int(np.argmin(r))
                V.append(tuple(F[m] + (p - F[m]) * (dm / g) / max(r[m], 1e-6)))
            if opt or _line_err(A, V) <= T:                  # (si a esa distancia redonda se va de su sitio, se mide como las demás)
                it.ln.append({"type": ty, "V": V, "name": name, "opt": opt, "gauge": round(dm, 1)})
                continue
        Q = it.f(P)
        ends = _to_ring(P[[0, -1]], it.outline) < 1.2
        pr = np.floor(Q + 0.5).astype(int)
        red = _reduce(Q, pr, _corners(P, False), False, T, False)
        V = [v for _, v in red]
        V[0], V[-1] = snap(Q[0], ends[0]), snap(Q[-1], ends[-1])
        if len(V) == 2 and ty != "pencil":
            for a in (0, 1):                                 # casi paralela al canto: paralela
                if abs(Q[0, a] - Q[-1, a]) < 0.8 and V[0][a] != V[1][a]:
                    for s, o in ((0, 1), (1, 0)):
                        w = list(V[s])
                        w[a] = V[o][a]
                        if math.hypot(w[0] - Q[-s, 0], w[1] - Q[-s, 1]) <= T:
                            V[s] = tuple(w)
                            break
        if len(V) == 2 and _line_err(Q, V) > T:                # los extremos caen mal: el mejor par de enteros alrededor
            N = [[v] + [(int(math.floor(q[0] + 0.5)) + i, int(math.floor(q[1] + 0.5)) + j) for i in (-1, 0, 1) for j in (-1, 0, 1)] for v, q in zip(V, (Q[0], Q[-1]))]
            V = list(min(((a, b) for a in N[0] for b in N[1] if a != b), key=lambda q: _line_err(Q, q) + 0.15 * ((q[0] not in P0) + (q[1] not in P0))
                         + 0.2 * (float(_to_ring(np.array(q, float), O).max()) if ends.all() else 0.0)))
        V = [v for k, v in enumerate(V) if not k or v != V[k - 1]]
        if len(V) < 2:
            continue
        P0 += V
        it.ln.append({"type": ty, "V": V, "name": name, "opt": opt, "true": Q})
        it.err = max(it.err, _line_err(Q, V) * g)
    # tiras que se vacían: dos líneas a la misma distancia de punta a punta
    st = [q for q in it.ln if q["type"] == "strip"]
    for r in it.rem:
        R = it.f(_arr(r["pts"]))
        if r.get("what") == "paper":
            V = [v for _, v in _reduce(R, np.floor(R + 0.5).astype(int), _corners(_arr(r["pts"]), True), True, T, False)]
            it.st.append({"what": "paper", "poly": V, "lines": [q for q in it.ln if q["type"] == "pencil" and q.get("true") is not None and _to_ring(q["true"], R).max() < 0.6], "w": None})
            continue
        two = [q for q in st if "strip" not in q and _to_ring(q["true"], R).max() < 0.6]
        if len(two) < 2:
            continue
        a, b = two[:2]
        if np.hypot(*(a["true"][0] - b["true"][0])) > np.hypot(*(a["true"][0] - b["true"][-1])):
            b["V"], b["true"] = b["V"][::-1], b["true"][::-1]
        if len(a["V"]) == len(b["V"]) == 2:
            dl = 0.5 * (b["true"][0] + b["true"][-1] - a["true"][0] - a["true"][-1])
            if np.abs(b["true"][0] - a["true"][0] - dl).max() < 0.8:
                o = np.floor(dl + 0.5).astype(int)
                W = [(int(v[0] + o[0]), int(v[1] + o[1])) for v in a["V"]]
                e = _haus(b["true"], np.array(W, float), False)
                if e <= T:
                    b["V"] = W
        n_ = len(it.st)
        a["strip"] = b["strip"] = n_
        A = np.array(a["V"], float)
        w = float(np.median(_to_path(np.array(b["V"], float), A))) * g
        it.st.append({"what": "foam", "poly": list(a["V"]) + list(b["V"])[::-1], "lines": [a, b], "w": round(w, 1)})
    for q in it.refs:
        c = _circle(q["pts"])
        if c:
            C = it.f(np.array([c[0]]))[0]
            it.ln.append({"type": "pencil", "circle": (tuple(int(math.floor(v + 0.5)) for v in C), c[1] / g), "name": q.get("name") or "", "opt": True, "V": []})


# ------------------------------------------------------------------------------------------------------------ reparto en planchas
class Shape:
    """Una pieza en una postura, para colocarla: contorno, perfil de arriba y de abajo por milímetros y lados rectos."""

    def __init__(self, P):
        P = _arr(P)
        self.lo = P.min(0)
        self.P = P = P - self.lo
        self.w, self.h = (float(v) for v in P.max(0))
        n = max(1, int(math.ceil(self.w - 1e-9)))
        self.n = n
        D = _dense(P, True, 0.5)
        c = np.clip(D[:, 0].astype(int), 0, n - 1)
        self.bot, self.top = np.full(n, np.inf), np.full(n, -np.inf)
        for k in (c, np.clip(np.ceil(D[:, 0] - 1).astype(int), 0, n - 1)):
            np.minimum.at(self.bot, k, D[:, 1])
            np.maximum.at(self.top, k, D[:, 1])


def _seg_gap(A, B):
    """Distancia mínima entre dos contornos que no se cruzan."""
    return min(float(_to_ring(A, B).min()), float(_to_ring(B, A).min()))


def _clear(A, B):
    """¿Dos contornos que se tocan no se pisan?"""
    for P, Q in ((A, B), (B, A)):
        X = _dense(P, True, 2.0)
        k = fb._pip_many(X, Q)
        if k.any() and _to_ring(X[k], Q).max() > 0.04:
            return False
    return True


def _shared(A, B, least=10.0):
    """Largo de borde recto que comparten dos contornos (mismo corte)."""
    s = 0.0
    A1, B1 = np.roll(A, -1, 0), np.roll(B, -1, 0)
    for a in (0, 1):
        ea = np.where((np.abs(A[:, a] - A1[:, a]) < 1e-6))[0]
        eb = np.where((np.abs(B[:, a] - B1[:, a]) < 1e-6))[0]
        for i in ea:
            for j in eb:
                if abs(A[i, a] - B[j, a]) < 1e-6:
                    s = max(s, min(max(A[i, 1 - a], A1[i, 1 - a]), max(B[j, 1 - a], B1[j, 1 - a])) - max(min(A[i, 1 - a], A1[i, 1 - a]), min(B[j, 1 - a], B1[j, 1 - a])))
    return s


def _pack(insts, W, H, order, long_y, right=False):
    """Coloca de abajo arriba, pegando bordes rectos entre sí y a los cantos de la plancha. → {inst: (plancha, giro, x, y)} , nº de planchas."""
    sheets, pos, full = [], {}, set()
    x5 = np.arange(0, W + 1, 5)
    for q in sorted(insts, key=order):
        best = None
        first = 0 if q["after"] is None else pos[q["after"]][0]
        for si in range(first, len(sheets) + 1):
            if si == len(sheets):
                sheets.append({"S0": np.zeros(W), "Sd": np.zeros(W), "pl": []})
            S = sheets[si]
            if (id(q["shapes"]), si) in full or S.get("used", 0.0) + q["size"] > W * H:            # si una vez no cupo, ya no cabrá
                continue
            for turn, sh in q["shapes"].items():
                if sh.w > W + 1e-6 or sh.h > H + 1e-6:
                    continue
                pen = 60.0 if q["grain"] and (turn in (90, 270)) != long_y else 0.0
                rights = np.array([v for o in S["pl"] for v in (o["x"] + o["sh"].w,)] + [W - sh.w, 0.0])
                for mode, xs in ((0, x5), (1, rights)):
                    xs = np.unique(xs[(xs >= 0) & (xs + sh.w <= W + 1e-6)])
                    xs = xs[np.abs(xs - np.round(xs)) < 1e-6].astype(int)
                    if not len(xs):
                        continue
                    I = xs[:, None] + np.arange(sh.n)[None]
                    I = np.minimum(I, W - 1)
                    if mode == 0:
                        s = S["Sd"][I]
                        y = np.where(s > 0, s + GAP - sh.bot, -sh.bot).max(1)
                        y = np.maximum(np.ceil(y / 5 - 1e-9) * 5, 0)
                    else:
                        y = np.ceil(np.maximum((S["S0"][I] - sh.bot).max(1), 0) - 1e-9)
                    ok = y + sh.h <= H + 1e-6
                    if not ok.any():
                        continue
                    sc = y + sh.h + 0.03 * (W - sh.w - xs if right else xs) + pen - 0.004 * sh.w
                    if mode:
                        sc = sc - 6.0
                    for k in np.argsort(np.where(ok, sc, np.inf))[:1 if not mode else 6]:
                        if not ok[k] or best is not None and sc[k] >= best[0]:
                            break
                        P = sh.P + [xs[k], y[k]]
                        if mode and not all(_seg_gap(P, o["P"]) >= 3.3 or _shared(P, o["P"]) >= 10 and _clear(P, o["P"]) for o in S["pl"]
                                            if (P.min(0) < o["P"].max(0) + 3).all() and (o["P"].min(0) < P.max(0) + 3).all()):
                            continue
                        best = (float(sc[k]), si, turn, int(xs[k]), int(round(y[k])), sh, P)
                        break
            if best is not None:
                break
            full.add((id(q["shapes"]), si))
        if best is None:
            return None, 10 ** 6
        _, si, turn, x, y, sh, P = best
        S = sheets[si]
        S["used"] = S.get("used", 0.0) + q["size"]
        S["pl"].append({"x": x, "y": y, "sh": sh, "P": P, "main": not q["tier"]})
        i = np.arange(x, min(x + sh.n, W))
        S["S0"][i] = np.maximum(S["S0"][i], y + sh.top[:len(i)])
        for d in range(-GAP, GAP + 1):
            j = i + d
            k = (j >= 0) & (j < W)
            S["Sd"][j[k]] = np.maximum(S["Sd"][j[k]], y + sh.top[:len(i)][k])
        pos[q["key"]] = (si, turn, x, y)
    n = sum(1 for s in sheets if s["pl"])
    fill = float(sheets[-1]["S0"].max()) / H if sheets else 0.0
    m = 0                                                    # medidas distintas que salen de este reparto (sólo de lo que se mide)
    for s in sheets:
        P = [o["P"] for o in s["pl"] if o["main"]]
        if P:
            P = np.round(np.vstack(P), 1)
            m += len(np.unique(P[:, 0])) + len(np.unique(P[:, 1]))
    return pos, n + min(0.45, 0.2 * fill + 0.002 * m)


def _layout(insts, W, H):
    """Prueba unos cuantos órdenes y las dos maneras de poner la plancha; → {inst: (plancha, giro, x, y)}."""
    long_y = H >= W
    area = lambda q: -q["area"]
    orders = [lambda q: (q["rank"], area(q)), lambda q: (q["tier"], area(q)), lambda q: (q["rank"], -max(q["dim"])), lambda q: (q["tier"], -min(q["dim"]), area(q))]
    best = None
    for o in orders:
        for rot in (False, True):
            if rot:
                w, h = H, W
            else:
                w, h = W, H
            pos, sc = _pack(insts, w, h, o, h >= w, rot)
            if pos is None:
                continue
            if rot:                                          # girar toda la plancha 90° a la derecha, (x, y) → (y, w − x): se sigue empezando por abajo a la izquierda
                sz = {q["key"]: q["shapes"] for q in insts}
                pos = {k: (s, (t + 270) % 360, y, w - x - sz[k][t].w) for k, (s, t, x, y) in pos.items()}
            if best is None or sc < best[0] - 1e-6:
                best = (sc, pos)
    return best[1] if best else None


# ------------------------------------------------------------------------------------------------------------ respuesta
def _letters(n):
    out = []
    for k in range(n):
        s, k = "", k + 1
        while k:
            k, r = divmod(k - 1, len(LETTERS))
            s = LETTERS[r] + s
        out.append(s)
    return out


def _cm(v):
    """31.4 mm → «3,1 cm»; lo pequeño, en milímetros."""
    if v < 9.95:
        return f"{v:.1f}".replace(".0", "").replace(".", ",") + " mm"
    return f"{v / 10:.1f}".replace(".", ",") + " cm"


def _bits(L, n=6):
    """Una lista en trozos parecidos de `n` como mucho."""
    k = max(1, math.ceil(len(L) / n))
    a = [round(i * len(L) / k) for i in range(k + 1)]
    return [L[u:v] for u, v in zip(a, a[1:])]


def _y(L):
    L = [str(v) for v in L]
    return L[0] if len(L) == 1 else ", ".join(L[:-1]) + " y " + L[-1]


def _bolts(it):
    """Agujeros de los tornillos del motor (3 o 4 pequeños alrededor de uno mayor): se marcan con el propio soporte, que es más exacto que medir."""
    C = [(k, h.circle) for k, h in enumerate(it.hl) if h.circle]
    ax = [c for _, (c, r) in C if r > 1.8 * min(q[1][1] for q in C)]
    if len(ax) != 1:
        return set()
    b = [k for k, (c, r) in C if c != ax[0]]
    return set(b) if len(b) >= 3 and np.ptp([math.dist(it.hl[k].circle[0], ax[0]) for k in b]) < 12 else set()


def _place(it, base, flip, turn, x, y, g, W, H, order):
    """Pieza `it` (en su plano) → ITEM en la plancha. `base` = _mover sin desplazar; (x, y) = esquina de su caja en mm."""
    p0, d0 = base
    lo = np.min([p0(v) for v in it.out.poly()], axis=0)
    off = (int(round(x / g - lo[0])), int(round(y / g - lo[1])))
    mv = _mover(flip, turn, off)
    p = mv[0]
    num = (lambda v: int(round(v * g))) if g == 1 else (lambda v: round(v * g, 2))
    pts, seen = [], {}

    def pt(v, opt=False):
        v = (int(v[0]), int(v[1]))
        if v not in seen:
            q = p(v)
            seen[v] = {"id": None, "x": num(q[0]), "y": num(q[1]), "opt": opt}
            pts.append(seen[v])
        elif not opt:
            seen[v]["opt"] = False
        return seen[v]
    V = it.out.V
    n = len(V)
    st = order.get(it.id)                                    # el mismo punto se llama igual en todas las copias
    if st is None and n:
        st = order[it.id] = min(range(n), key=lambda k: (sum(p(V[k])), p(V[k])[0]))
    lines, curves, loops, strips = [], [], [], []

    def line(ty, a, b, **kw):
        A, B = pt(a, kw.get("opt", False)), pt(b, kw.get("opt", False))
        q = {"id": f"l{len(lines) + 1}", "type": ty, "_a": A, "_b": B, "len": round(math.hypot(A["x"] - B["x"], A["y"] - B["y"]), 1), "side": "front", **kw}
        if not q.get("opt"):
            q.pop("opt", None)
        if ty == "cut" and (A["x"] == B["x"] and A["x"] in (0, W) or A["y"] == B["y"] and A["y"] in (0, H)):
            q["edge"] = True
        lines.append(q)
        return q["id"]

    def loop(L, lid, first=0, opt=False):
        seq = []
        if L.circle:
            c, r = L.circle
            C = pt(c, opt)
            curves.append({"id": f"c{len(curves) + 1}", "kind": "arc", "type": "cut", "loop": lid, "side": "front", "full": True, "_c": C, "r": round(r * g, 2), "d": round(2 * r * g, 1),
                           **({"drill": True} if r * g <= 3 else {}), **({"opt": True, "name": "tornillo del motor"} if opt else {})})
            seq.append(curves[-1]["id"])
        m = len(L.V)
        for k in [(first + k) % m for k in range(m)]:
            pt(L.V[k])
        for k in [(first + k) % m for k in range(m)]:
            a, b, e = L.V[k], L.V[(k + 1) % m], L.E[k]
            if not e:
                seq.append(line("cut", a, b, loop=lid))
                continue
            c = {"id": f"c{len(curves) + 1}", "kind": e["kind"], "type": "cut", "loop": lid, "side": "front", "_a": pt(a), "_b": pt(b)}
            if e["kind"] == "arc":
                c.update(_c=pt(e["c"]), r=round(e["r"] * g, 2), d=round(2 * e["r"] * g, 1), ccw=e["ccw"] != flip)
            else:
                u, v, o = d0(e["u"]), d0(e["v"]), p(e["base"])
                c.update(base={"x": num(o[0]), "y": num(o[1]), "along": "x" if u[0] else "y", "dir": u[0] + u[1], "up": v[0] + v[1]},
                         rows=[{"d": num(q[0]), "h": num(q[1]), "x": num(p(q[2])[0]), "y": num(p(q[2])[1])} for q in e["rows"]])
            curves.append(c)
            seq.append(c["id"])
        loops.append({"id": lid, "role": "hole" if L.hole else "outline", "seq": seq})
    loop(it.out, "out", st or 0)
    mot = _bolts(it)
    for k, h in enumerate(it.hl):
        loop(h, f"h{k + 1}", 0, k in mot)
    own = {}
    for q in it.ln:
        kw = {}
        if q["name"]:
            kw["name"] = q["name"]
        if "strip" in q:
            kw["strip"] = f"s{q['strip'] + 1}"
        if q.get("circle"):
            c, r = q["circle"]
            curves.append({"id": f"c{len(curves) + 1}", "kind": "arc", "type": "pencil", "side": "front", "full": True, "_c": pt(c, True), "r": round(r * g, 2), "d": round(2 * r * g, 1), "opt": True, **kw})
            continue
        if q.get("gauge"):
            X = [p(v) for v in q["V"]]
            X = [[round(a * g, 2), round(b * g, 2)] for a, b in X]
            lines.append({"id": f"l{len(lines) + 1}", "type": q["type"], "from": None, "to": None, "pts": X, "gauge": {"d": q["gauge"]}, "side": "front",
                          "len": round(sum(math.dist(a, b) for a, b in zip(X, X[1:])), 1), **({"opt": True} if q["opt"] else {}), **kw})
            continue
        own[id(q)] = [line(q["type"], a, b, opt=q["opt"], **kw) for a, b in zip(q["V"], q["V"][1:])]
    for k, s in enumerate(it.st):
        P = [p(v) for v in s["poly"]]
        strips.append({"id": f"s{k + 1}", "lines": [i for q in s["lines"] for i in own[id(q)]], "w": s["w"], "what": s["what"], "poly": [[num(a), num(b)] for a, b in P]})
    for q, i in zip(pts, _letters(len(pts))):
        q["id"] = i
    for q in lines:
        if "_a" in q:
            a, b = q.pop("_a")["id"], q.pop("_b")["id"]
            q["from"], q["to"] = a, b
    for q in curves:
        for u, v in (("_a", "from"), ("_b", "to"), ("_c", "center")):
            if u in q:
                q[v] = q.pop(u)["id"]
    for q in pts:
        if not q["opt"]:
            q.pop("opt")
    P = np.array([p(v) for v in it.out.poly()], float) * g
    a, b = P.min(0), P.max(0)
    X = np.stack(np.meshgrid(np.linspace(a[0], b[0], 27)[1:-1], np.linspace(a[1], b[1], 27)[1:-1]), -1).reshape(-1, 2)
    X = X[fb._pip_many(X, P)]
    R = [P] + [np.array([p(v) for v in h.poly()], float) * g for h in it.hl]
    for h in R[1:]:
        X = X[~fb._pip_many(X, h)]
    lab = {"x": round(float(P[:, 0].mean()), 1), "y": round(float(P[:, 1].mean()), 1), "r": 3.0}
    if len(X):
        k = np.min([_to_ring(X, h) for h in R], axis=0)
        i = int(np.argmax(k - 0.02 * np.hypot(*(X - (a + b) / 2).T)))
        lab = {"x": round(float(X[i, 0]), 1), "y": round(float(X[i, 1]), 1), "r": round(float(k[i]), 1)}
    return {"points": pts, "lines": lines, "curves": curves, "loops": loops, "strips": strips, "bbox": [round(float(v), 2) for v in (*a, *b)], "label": lab, "turn": turn}


def _checks(o):
    """Una o dos distancias en diagonal para comprobar que los puntos están bien puestos."""
    V = [q for q in o["points"] if any(l.get("loop") == "out" and q["id"] in (l.get("from"), l.get("to")) for l in o["lines"] + o["curves"])]
    V = [q for q in V if not q.get("opt")]
    if len(V) < 4:
        return []
    side = {frozenset((l["from"], l["to"])) for l in o["lines"] if l["from"]}
    D = sorted(((math.hypot(a["x"] - b["x"], a["y"] - b["y"]), a, b) for i, a in enumerate(V) for b in V[i + 1:] if frozenset((a["id"], b["id"])) not in side and a["x"] != b["x"] and a["y"] != b["y"]),
               key=lambda q: -q[0])
    out = [D[0]] if D else []
    if D:
        s = {D[0][1]["id"], D[0][2]["id"]}
        out += [q for q in D if not s & {q[1]["id"], q[2]["id"]} and q[0] > 0.6 * D[0][0]][:1]
    return [{"a": a["id"], "b": b["id"], "len": round(d, 1)} for d, a, b in out]


def _anchors(o):
    """Los dos puntos que colocan la plantilla: lejos uno de otro y, si se puede, en los cantos de la plancha (menos que medir)."""
    ids = {i for l in o["lines"] + o["curves"] if l.get("loop") == "out" for i in (l.get("from"), l.get("to")) if i}
    V = [q for q in o["points"] if q["id"] in ids] or o["points"][:1]
    if len(V) < 2:
        return [V[0]["id"]]
    a, b = max(((a, b) for i, a in enumerate(V) for b in V[i + 1:]), key=lambda q: math.hypot(q[0]["x"] - q[1]["x"], q[0]["y"] - q[1]["y"]) + 12 * sum((v["x"] == 0) + (v["y"] == 0) for v in q))
    return [a["id"], b["id"]]


def _steps(items, nums, t):
    out = []

    def st(phase, ps, o, text, **k):
        out.append({"n": len(out) + 1, "phase": phase, "pass": ps, "item": o["id"], "piece": o["piece"], "title": o["name"], "text": text, "points": [], "lines": [], "curves": [], "check": None, **k})

    def mark(o, ps, pts, lines, curves):
        """Marcar y unir lo que hay que medir: cada línea con sus puntos, para no ir y venir."""
        lines, curves = [l for l in lines if not l.get("opt")], [c for c in curves if not c.get("opt")]
        todo = [q["id"] for q in o["points"] if q["id"] in pts and not q.get("opt")]

        def take(L):
            """Letras que aún no están marcadas y que hacen falta para estas líneas."""
            u = {i for q in L for i in (q.get("from"), q.get("to"), q.get("center")) if i}
            c = [i for i in todo if i in u]
            todo[:] = [i for i in todo if i not in u]
            return c
        pre = lambda c: "" if not c else f"Marca {_y(c)} y "
        out_ = [l for l in lines if l.get("loop") == "out"]
        cur = [c for c in curves if c.get("loop") == "out"]
        P, L = take(out_ + cur), [l["id"] for l in out_ if not l.get("edge")]
        if len(P) <= 6 and L and not cur:
            st("marcar", ps, o, f"{pre(P)}{'únelos' if P else 'une los puntos'} con la regla, en orden, hasta cerrar la pieza.", points=P, lines=L)
        else:
            for c in _bits(P) if P else ():
                st("marcar", ps, o, f"Marca {'el punto' if len(c) == 1 else 'los puntos'} {_y(c)}.", points=c)
            if L:
                st("marcar", ps, o, "Une los puntos con la regla, en orden" + (" (los tramos curvos, después)." if cur else ", hasta cerrar la pieza."), lines=L)
        for c in cur:
            if c["kind"] == "ordinates":
                st("marcar", ps, o, f"Curva de {c['from']} a {c['to']}: avanza por la línea de base, sube lo que dice la tabla y une las marcas.", curves=[c["id"]], tip="Clava alfileres en las marcas y apoya en ellos una regla que se doble.")
            elif c.get("full"):
                st("marcar", ps, o, f"Con el compás en {c['center']}, traza un círculo de {_cm(c['d'])} de ancho.", curves=[c["id"]])
            else:
                st("marcar", ps, o, f"Con el compás en {c['center']}, abierto {_cm(c['r'])}, traza la curva de {c['from']} a {c['to']}.", curves=[c["id"]], tip=f"También sirve un vaso o una tapa de {_cm(c['d'])} de ancho.")
        for lid in OrderedDict.fromkeys(q["loop"] for q in lines + curves if (q.get("loop") or "out") != "out"):
            Z, C = [l for l in lines if l.get("loop") == lid], [c for c in curves if c.get("loop") == lid]
            P = take(Z + C)
            if len(C) == 1 and C[0].get("full"):
                st("marcar", ps, o, f"Marca {P[0]}: ahí va un agujero de {_cm(C[0]['d'])} de ancho." if P else f"Agujero de {_cm(C[0]['d'])} de ancho en {C[0]['center']}.", points=P, curves=[C[0]["id"]])
            else:
                T = _bits(P)
                for k, c in enumerate(T):
                    if k < len(T) - 1:
                        st("marcar", ps, o, f"Marca los puntos {_y(c)}.", points=c)
                    else:
                        st("marcar", ps, o, f"{pre(c)}{'únelos' if P else 'une los puntos'}: es un agujero.", points=c, lines=[l["id"] for l in Z], curves=[q["id"] for q in C])
        B = [c for c in o["curves"] if c.get("full") and c.get("opt") and c["type"] == "cut"]
        if B and o["how"] == "trace":
            st("marcar", ps, o, "Tornillos del motor: centra su soporte en el agujero grande y marca los agujeros con el lápiz.", curves=[c["id"] for c in B], tip="Si aún no lo tienes, mide los puntos: están en el dibujo.")
        for ty, one, many in (("strip", "la línea de la tira", "las líneas de las tiras"), ("score", "la línea de pliegue", "las líneas de pliegue"), ("bevel", "la bisagra", "las bisagras"), ("cut", "el corte del mando", "los cortes de los lados del mando"),
                              ("pencil", "la línea donde se pega el larguero", "las líneas donde se pega el larguero"), ("cuña", "la raya de la cuña", "las rayas de la cuña")):
            K = [l for l in lines if l["type"] == ("pencil" if ty == "cuña" else ty) and not l.get("loop") and (ty not in ("pencil", "cuña") or (l.get("name") == "raya de la cuña") == (ty == "cuña"))]
            M, Z = [l for l in K if l["from"]], [l for l in K if not l["from"]]
            for k in range(0, len(M), 3):
                c = take(M[k:k + 3])
                n = len(M[k:k + 3])
                st("marcar", ps, o, (pre(c) or "") + ("traza " if c else "Traza ") + (f"{one} ({_cm(M[k]['len'])})" if n == 1 else many) + ".", points=c, lines=[l["id"] for l in M[k:k + 3]])
            if Z:
                for d_ in sorted({l["gauge"]["d"] for l in Z}):        # sólo mide lo que la plancha si el retal es de ese grosor; si no, con la regla
                    st("marcar", ps, o, f"Traza una línea paralela al borde, a {d_:g} mm: ".replace(".", ",") + ("apoya un retal de foam de canto y pasa el lápiz." if abs(d_ - t) < 0.3 else "márcalo con la regla en las dos puntas y únelas."),
                       lines=[l["id"] for l in Z if l["gauge"]["d"] == d_])
        for k in range(0, len(todo), 6):
            st("marcar", ps, o, f"Marca {_y(todo[k:k + 6])}.", points=todo[k:k + 6])
    for ps, how in ((1, "trace"), (2, "template"), (3, "template")):
        I = [o for o in items if o["_deep"] == ps - 1]
        for o in I:
            if how == "trace":
                mark(o, ps, {q["id"] for q in o["points"]}, o["lines"], o["curves"])
                if o["checks"]:
                    c = o["checks"][0]
                    st("marcar", ps, o, f"Comprueba: de {c['a']} a {c['b']} deben salir {_cm(c['len'])}.", check=c)
                continue
            A = o["anchors"]
            own = o["_own"]
            inner = [l["id"] for l in o["lines"] if l["id"] not in own and l.get("loop") != "out" and not l.get("opt")] + [c["id"] for c in o["curves"] if c["id"] not in own and c.get("loop") != "out" and not c.get("opt")]
            st("marcar", ps, o, f"Marca {_y(A)}, apoya encima la pieza {nums[o['from'].rsplit('.', 1)[0]]} ya cortada{', DADA LA VUELTA' if o['flip'] else ''}, y repasa su borde con el lápiz.", points=A,
               lines=[l["id"] for l in o["lines"] if l.get("loop") == "out"], curves=[c["id"] for c in o["curves"] if c.get("loop") == "out"],
               **({"tip": "Pincha con un alfiler, a través de la plantilla, los extremos de las líneas de dentro; luego únelos."} if inner else {}))
            if own:
                L, C = [l for l in o["lines"] if l["id"] in own], [c for c in o["curves"] if c["id"] in own]
                mark(o, ps, set(o["_need"]) - set(A), L, C)
        for o in I:
            s = [l["id"] for l in o["lines"] if l["type"] == "score"]
            z = [i for q in o["strips"] if q["what"] == "foam" for i in q["lines"]]
            if s or z:
                st("medio", ps, o, "Corta a media profundidad: atraviesa el papel y la espuma, pero NO el papel de abajo.", lines=s + z, tip="Prueba antes en un retal hasta coger la presión.")
            for q in o["strips"]:
                if q["what"] == "foam":
                    st("quitar", ps, o, f"Quita la espuma de la tira ({q['w']:g} mm) y deja el papel de abajo.", lines=q["lines"])
            Z = [q for q in o["strips"] if q["what"] == "paper"]
            if Z:
                L = list(OrderedDict.fromkeys(i for q in Z for i in q["lines"]))
                st("quitar", ps, o, "Despega sólo el papel de arriba en la zona rayada. " + ("Pasa el cúter flojito por la raya de lápiz, levanta una esquina y tira." if L else "Levanta una esquina con el cúter y tira."), lines=L, what="paper",
                   tip="Si se resiste, humedécelo un poco. La espuma no se corta.")
            b, z = ([l["id"] for l in o["lines"] if l["type"] == "bevel" and bool(l.get("gauge")) == q] for q in (False, True))
            if z:
                st("bisel", ps, o, "Con el cúter inclinado 45°, quita la cuña de espuma entre la raya y el borde: ahí apoyará la otra cara.", lines=z)
            if b:
                st("bisel", ps, o, "Con el cúter inclinado 45°, abre el bisel sin cortar el papel de abajo.", lines=b)
        for o in I:
            c = [l for l in o["lines"] if l["type"] == "cut" and not l.get("edge")]
            h = [q["id"] for q in c if q.get("loop") != "out"] + [q["id"] for q in o["curves"] if q["type"] == "cut" and q["loop"] != "out"]
            tx = "Corta del todo: primero lo de dentro y al final el contorno." if h else "Corta el contorno del todo."
            st("cortar", ps, o, tx + (" El borde de la plancha ya está cortado." if any(l.get("edge") for l in o["lines"]) else ""), lines=[l["id"] for l in c],
               curves=[q["id"] for q in o["curves"] if q["type"] == "cut"], tip="Dos o tres pasadas suaves; cuchilla nueva y regla metálica.")
    return out


def _tools(board, items):
    k = {q["kind"] for o in items for q in o["curves"] if not q.get("drill")}
    T = [("regla", "Regla metálica de 50 cm o más", "mide y guía el cúter"), ("escuadra", "Escuadra", "para subir recto desde el borde"),
         ("lapiz", "Lápiz blanco, bolígrafo de gel blanco o cinta de pintor", "en foam negro el lápiz normal no se ve") if board != "white" else ("lapiz", "Lápiz blando (2B) y goma", "que no deje surco en el papel"),
         ("cuter", "Cúter con cuchillas nuevas", "la gastada rasga el papel"), ("retal", "Un retal de la misma plancha", "de canto sirve para trazar líneas a un grosor del borde"),
         ("alfiler", "Alfileres", "pasan los puntos de una plantilla a la plancha")]
    far = max((q[a] for o in items for q in o["points"] for a in "xy"), default=0)
    if far > 500:
        T.insert(1, ("metro", "Metro o cinta métrica", f"hay marcas a {far / 10:.0f} cm del borde: más de lo que mide la regla"))
    if "arc" in k:
        T.append(("compas", "Compás, o vasos y monedas", "para las curvas redondas"))
    if "ordinates" in k:
        T.append(("flexible", "Regla de plástico que se doble", "une las marcas de una curva"))
    return [{"id": a, "text": b, "why": c} for a, b, c in T]


KINDS = {"caliente": "cola caliente", "contacto": "pegamento de contacto", "blanca": "cola blanca", "cinta": "cinta de embalar", "encaje": "entra en su ranura", "brocheta": "con una varilla"}


def options(raw):
    """Opciones de «trace» con sus valores por defecto (los del diseño)."""
    tr = raw.get("trace") if isinstance(raw.get("trace"), dict) else {}
    foam = fb.foam_params(raw)
    sh = tr.get("sheet")
    ok = isinstance(sh, (list, tuple)) and len(sh) == 2
    lim = lambda v, dv: int(fb.ac._f(v, dv, 200, 3000))
    W, H = (lim(sh[0], 500), lim(sh[1], 700)) if ok else (lim(foam["sheet"][0], 508), lim(foam["sheet"][1], 762))
    return {"sheet": [W, H], "thickness": round(fb.ac._f(tr.get("thickness"), foam["thickness"], 2, 12), 2), "board": tr.get("board") if tr.get("board") in ("white", "black", "blackcore") else "white",
            "round": "exact" if tr.get("round") == "exact" else "easy", "origin": "bl"}


def trace(raw):
    """Respuesta completa (dict) para el diseño `raw` con su bloque `trace`."""
    if not isinstance(raw, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    opt = options(raw)
    base = {k: v for k, v in raw.items() if k != "trace"}
    base["foam"] = {**(base.get("foam") if isinstance(base.get("foam"), dict) else {}), "sheet": opt["sheet"], "thickness": opt["thickness"]}
    key = hashlib.sha1(json.dumps([base, opt], sort_keys=True).encode()).hexdigest()[:16]
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    res = _trace(base, opt)
    res["hash"] = key
    # «plan»: huella de lo que se marca y se corta (no del nombre, la pintura ni el color de la plancha). El progreso guardado en la página va con ella.
    res["plan"] = hashlib.sha1(json.dumps([res["thickness"], [[s["w"], s["h"], s["items"], [[q["phase"], q["item"], q["points"], q["lines"], q["curves"]] for q in s["steps"]]] for s in res["sheets"]]], sort_keys=True).encode()).hexdigest()[:16]
    with _lock:
        _cache[key] = res
        while len(_cache) > 8:
            _cache.popitem(last=False)
    return res


def _trace(raw, opt):
    g, tol = (1, 0.95) if opt["round"] == "easy" else (0.5, 0.45)
    t = opt["thickness"]
    W, H = opt["sheet"]
    d, foam = fb.design_and_foam(raw)
    warn = []
    G, P, items = _build(d, foam, raw, warn)
    cop = _copies(P)
    J, _ = ff.joints_of(cop, P, G)
    for it in items:
        it.t = t
        it.traced = it.id not in ("windscreen", "duct_sheet") and not it.id.startswith("horn_")
    R, _ = _rulers(G, P, items, cop, J, g)
    _slots(items, cop, J, g)
    _pins(items, cop, J, t)
    for it in items:
        for Q in [it.outline] + [h["pts"] for k, h in enumerate(it.holes) if k not in it.tabs]:
            if _circle(Q):
                continue
            Q = _thin(Q, True)
            for p in Q[_corners(Q, True)]:
                it.ax[0].register(p[0])
                it.ax[1].register(p[1])
        O = _thin(it.outline, True)
        it.marks = []                                        # (regla, cota) de sus esquinas
        for p in O[_corners(O, True)]:
            for a in (0, 1):
                _, _, r, s, o = it.ax[a].seg(p[a])
                it.marks.append((r, s * p[a] + o))
        for iu, c, ends, a, low, _ in it.tabs.values():
            if low is not None:
                it.ax[a].register(low)
    for r in R.values():
        r.close()
    for it in items:
        for a in it.ax:
            a.close()
    for it in items:
        _shape(it, tol, g)
    _follow(items, cop, J, tol / g, g)
    _follow_ribs(items, cop, J, tol / g, g)
    for it in items:
        _slot_ints(it, g)
        _shape(it, tol, g)
    _templates(items, tol, g)
    for it in items:
        if it.traced:
            _inner(it, tol, g, t)
    return _output(d, foam, G, items, cop, J, opt, g, warn)


def _output(d, foam, G, items, cop, J, opt, g, warn):
    W, H = opt["sheet"]
    nums = {it.id: it.num for it in items}
    todo, flat, over = [], [it for it in items if it.traced], []
    for it in flat:
        m = it.tpl or it
        it.own = bool(it.tpl) and (len(it.tholes) < len(it.hl) or any(not q["opt"] for q in it.ln))        # calcada, pero con marcas suyas: sus copias se calcan de ella
        raw = {}
        for flip in ((False, True) if it.mirror and it.qty > 1 else (False,)):
            pol = it.out.poly() * g
            raw[flip] = {turn: Shape(np.array([_mover(flip, turn)[0](p) for p in pol])) for turn in (0, 90, 180, 270)}
        a = raw[False][0]
        ma = m.out.poly() * g
        md = np.ptp(ma, axis=0)
        fits = a.w <= W and a.h <= H or a.h <= W and a.w <= H
        for k in range(it.qty):
            q = {"key": (it.id, k + 1), "it": it, "flip": bool(it.mirror and k % 2), "after": None if m is it and k == 0 else (it.id, 1) if it.own and k else (m.id, 1), "deep": 0 if m is it and k == 0 else 2 if it.own and k else 1, "grain": it.grain, "area": abs(fb._area(ma)), "size": abs(fb._area(it.out.poly())) * g * g, "dim": (float(md[0]), float(md[1])),
                 "tier": int(not (m is it and k == 0)), "rank": 0}
            q["shapes"] = raw[q["flip"]]
            (todo if fits else over).append(q)
    keys = {q["key"] for q in todo}
    for q in todo:
        if q["after"] not in keys:
            q["after"] = None
    pos = _layout(todo, W, H) if todo else {}
    if pos is None:
        raise ValueError("las piezas no caben en la plancha")
    ns = 1 + max((p[0] for p in pos.values()), default=-1)
    size = [(W, H, False)] * ns
    for q in over:                                           # no cabe: una plancha mayor para ella sola (o dos unidas con cinta)
        s = min((s for s in q["shapes"].items()), key=lambda s: (max(0, s[1].w - W) + max(0, s[1].h - H), s[0]))
        pos[q["key"]] = (len(size), s[0], 0.0, 0.0)
        size.append((int(max(W, math.ceil(s[1].w))), int(max(H, math.ceil(s[1].h))), True))
        if q["key"][1] == 1:
            warn.append(f"«{q['it'].name}» mide {_cm(s[1].w)} × {_cm(s[1].h)} y no cabe en tu plancha: une dos planchas a tope con cinta por las dos caras o compra una mayor.")
    order, sheets = {}, [{"n": i + 1, "w": w, "h": h, "over": o, "items": [], "steps": []} for i, (w, h, o) in enumerate(size)]
    done = {}
    for q in sorted(todo + over, key=lambda q: (pos[q["key"]][0], q["deep"], q["it"].num, q["key"][1])):
        it, (si, turn, x, y) = q["it"], pos[q["key"]]
        w, h = size[si][:2]
        o = _place(it, _mover(q["flip"], turn), q["flip"], turn, x, y, g, w, h, order)
        k = q["key"][1]
        m = it.tpl or it
        tpl = not (m is it and k == 1)
        head = {"id": f"{it.id}.{k}", "piece": it.id, "num": it.num, "name": it.name_mirror if q["flip"] else it.name, "copy": k, "how": "template" if tpl else "trace",
                "from": None if not tpl else f"{it.id}.1" if it.own and k > 1 else f"{m.id}.1", "flip": False if not tpl else q["flip"] if it.own and k > 1 else bool(q["flip"] != (it.tflip if it.tpl else False)), "_deep": q["deep"]}
        o = {**head, **o, "checks": _checks(o) if not tpl else []}
        o["_own"], o["_need"] = set(), []
        if tpl:
            o["anchors"] = _anchors(o)
            if it.tpl is not None:                           # lo que la plantilla de otra pieza no trae: sus propios agujeros y líneas
                if k == 1:
                    lids = {f"h{j + 1}" for j in range(len(it.hl)) if j not in it.tholes}
                    L = [l for l in o["lines"] + o["curves"] if l.get("loop") in lids or not l.get("loop")]
                    o["_own"] = {l["id"] for l in L}
                    use = {i for l in L if not l.get("opt") for i in (l.get("from"), l.get("to"), l.get("center")) if i}
                    out_ = {i for l in o["lines"] + o["curves"] if l.get("loop") == "out" for i in (l.get("from"), l.get("to")) if i}
                    o["_need"] = [p["id"] for p in o["points"] if p["id"] in use - out_]
                    if o["_need"]:
                        o["own"] = {"points": o["_need"], "lines": sorted(o["_own"])}
        sheets[si]["items"].append(o)
        done[q["key"]] = o
    _share(sheets)
    # cuentas: marcas que hay que medir
    pts = lambda o: sum(1 for p in o["points"] if not p.get("opt")) + sum(len(c.get("rows", ())) for c in o["curves"])
    need = lambda o: pts(o) if o["how"] == "trace" else len(o["anchors"]) + len(set(o["_need"]) - set(o["anchors"]))
    n1 = nall = m1 = mall = nopt = 0
    for s in sheets:
        X = [set(), set(), set(), set()]
        for o in s["items"]:
            n1 += need(o)
            nall += pts(o)
            nopt += sum(1 for p in o["points"] if p.get("opt")) if o["how"] == "trace" else 0
            ids = None if o["how"] == "trace" else set(o["anchors"]) | set(o["_need"])
            for p in o["points"]:
                if p.get("opt"):
                    continue
                X[2].add(p["x"])
                X[3].add(p["y"])
                if ids is None or p["id"] in ids:
                    X[0].add(p["x"])
                    X[1].add(p["y"])
            for c in o["curves"]:
                for r in c.get("rows", ()):
                    k = 0 if c["base"]["along"] == "y" else 1
                    for z in ((0, 2) if ids is None else (2,)):
                        X[z + k].add(("h", r["h"]))
        for z in X:
            z.discard(0)
        m1 += len(X[0]) + len(X[1])
        mall += len(X[2]) + len(X[3])
        s["steps"] = _steps(s["items"], nums, opt["thickness"])
    for s in sheets:
        for o in s["items"]:
            o.pop("_own")
            o.pop("_need")
            o.pop("_deep")
    mates = {}
    for i, j, kind, C in J:
        a, b = cop[i]["id"], cop[j]["id"]
        if a == b:
            continue
        for u, v in ((a, b), (b, a)):
            if v in nums and kind in KINDS:
                mates.setdefault(u, {}).setdefault((v, kind), 1)
    names = {it.id: it.name for it in items}
    pieces, buyp = [], []
    for it in items:
        its = [f"{it.id}.{k + 1}" for k in range(it.qty)] if it.traced else []
        q = {"id": it.id, "num": it.num, "name": it.name, "name_mirror": it.name_mirror, "qty": it.qty, "group": it.group, "how": "buy" if not it.traced else "template" if it.tpl else "trace",
             "template_of": it.tpl.id if it.traced and it.tpl else None, "mirror": bool(it.mirror or it.traced and it.tpl and it.tflip), "dims": [round(float(v), 1) for v in np.ptp(it.outline, axis=0)],
             "points": sum(need_ for need_ in [0]), "sheets": sorted({pos[it.id, k + 1][0] + 1 for k in range(it.qty)}) if it.traced else [], "items": its,
             "mates": [{"piece": v, "num": nums[v], "name": names[v], "kind": kd, "what": KINDS[kd]} for v, kd in mates.get(it.id, {})], "where": it.where, "note": it.how}
        if it.traced:
            o = done[it.id, 1]
            q["points"] = pts(o) if o["how"] == "trace" else 2 + len(o.get("own", {}).get("points", ()))
        else:
            w, h = q["dims"]
            if it.id.startswith("horn_"):
                q["note"] = f"Cómpralo hecho (cuerno de mando) o recórtalo de una tarjeta de plástico: {w:.0f}×{h:.0f} mm."
            else:
                q["note"] = f"{'Acetato o tapa de encuadernar' if it.id == 'windscreen' else 'Lámina fina de plástico o cartulina'}: recorta una pieza de {w:.0f}×{h:.0f} mm. " + it.how
            buyp.append(f"{it.name.split(' (')[0]}: {q['note'].split('. ')[0].rstrip('.').lower()}")
        pieces.append(q)
    nn = len(sheets) - len(over)
    name = SHEET_NAMES.get((min(W, H), max(W, H))) or f"{W / 10:g}×{H / 10:g} cm".replace(".", ",")
    glue = G["plan"]["glue_m"] if "plan" in G else sum(p.glue_mm * p.qty for p in G["parts"]) / 1000.0
    pl = lambda n, s: f"{n} {s}{'s' if n != 1 else ''}"
    col = {"white": "blanco", "black": "negro", "blackcore": "con espuma negra"}[opt["board"]]
    buy = [f"{pl(nn, 'plancha')} de foamboard {col} de {name} y {opt['thickness']:g} mm".replace(".", ",")] if nn else []
    if over:
        buy.append(f"{pl(len(over), 'plancha')} más {'grandes' if len(over) > 1 else 'grande'} (o dos unidas con cinta) para lo que no cabe")
    buy += [str(b) for b in (G["plan"] if "plan" in G else G["ctx"])["buy"]] + buyp
    buy += [f"Cola caliente: unas {int(math.ceil(glue / fb.STICK_M)) + 1} barras finas", "Cinta de embalar transparente"]
    mm = lambda v: f"{v:g}".replace(".", ",") + " mm"
    notes = [(f"Las ranuras son de {mm(_slotw(opt, g))} y el resto va para una plancha de {mm(opt['thickness'])}. " if any(it.tabs for it in items) else f"Todo va para una plancha de {mm(opt['thickness'])}. ")
             + "Mide la tuya con la regla: si no coincide, cambia el grosor arriba.",
             "No hace falta quitar el papel de la plancha, salvo donde lo diga un paso." if any(s["what"] == "paper" for it in flat for s in it.st) else "No hay que quitar el papel de la plancha en ninguna pieza (sólo la espuma de las tiras)."]
    ntpl = sum(1 for s in sheets for o in s["items"] if o["how"] == "template")
    stats = {"pieces": len(items), "copies": sum(len(s["items"]) for s in sheets), "masters": sum(1 for s in sheets for o in s["items"] if o["how"] == "trace"), "templates": ntpl, "points": n1, "measures": m1,
             "points_all": nall, "measures_all": mall, "points_opt": nopt, "saved": nall - n1, "saved_pct": round(100 * (nall - n1) / max(nall, 1)), "steps": sum(len(s["steps"]) for s in sheets),
             "points_print": sum(it.points_print * it.qty for it in items)}
    tabs = _fits(items, g, opt["thickness"])
    return {"version": 1, "hash": "", "name": d["name"], "type": d.get("type", "classic"), "round": opt["round"], "grid": g, "board": opt["board"], "thickness": opt["thickness"], "slot": _slotw(opt, g),
            "sheet": {"w": W, "h": H, "name": name}, "count": len(sheets), "sheets_over": len(over), "buy": buy, "tools": _tools(opt["board"], [o for s in sheets for o in s["items"]]), "notes": notes,
            "warnings": list(OrderedDict.fromkeys(warn)), "stats": stats, "pieces": pieces, "sheets": sheets,
            "errors": {"max_mm": round(max((it.err for it in flat), default=0.0), 2), "per_piece": {it.id: round(it.err, 2) for it in flat}, "fits": tabs}}


def _slotw(opt, g):
    return round(math.ceil((opt["thickness"] - (SLOT_EASE if g == 1 else -0.15)) / g - 1e-6) * g, 2)


def _fits(items, g, t):
    """Holgura de cada pestaña en su ranura, a lo largo (mm)."""
    c = []
    for it in items:
        for k, (iu, ax, ends, a, low, way) in it.tabs.items():
            V = np.array(it.hl[k].V, float)
            U = np.array(iu.out.V, float)
            E = [U[int(np.argmin(np.hypot(*(U - iu.f(iu.outline[q[2]][None])[0]).T)))] for q in ends]
            c.append(float(np.ptp(V[:, 1 - a]) - abs((E[1] - E[0]) @ way)) * g)
    return {"tabs": len(c), "tab_min": round(min(c), 2) if c else 0, "tab_max": round(max(c), 2) if c else 0}


def _share(sheets):
    """Marca los cortes rectos que valen para dos piezas vecinas."""
    for s in sheets:
        E = []
        for o in s["items"]:
            q = {p["id"]: p for p in o["points"]}
            for l in o["lines"]:
                if l["type"] != "cut" or l.get("loop") != "out" or l.get("edge"):
                    continue
                a, b = q[l["from"]], q[l["to"]]
                for k, (u, v) in enumerate((("x", "y"), ("y", "x"))):
                    if a[u] == b[u]:
                        lo, hi = sorted((a[v], b[v]))
                        for k2, c, lo2, hi2, o2 in E:
                            if k2 == k and c == a[u] and o2 is not o and min(hi, hi2) - max(lo, lo2) >= 10:
                                l["shared"] = o2["id"]
                                break
                        E.append((k, a[u], lo, hi, o))


def trace_json(raw):
    return json.dumps(trace(raw), ensure_ascii=False, separators=(",", ":"))
