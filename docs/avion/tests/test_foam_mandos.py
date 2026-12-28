"""Pruebas de los MANDOS de foamboard: cada timón, alerón, flap y elevón tiene que poder girar 25° a cada lado sin tocar otra pieza pegada.

Uso:  .venv/bin/python test_foam_mandos.py types   [i/n | nombre…]   → los 36 tipos × 3 envergaduras, con lo que manda la página ('auto')
      .venv/bin/python test_foam_mandos.py twin    [i/n | nombre…]   → dos cuerpos y los seis cuerpos nuevos
      .venv/bin/python test_foam_mandos.py classic [i/n | nombre…]   → plantillas clásicas y alas volantes: 'auto', otras técnicas, caja y pod, grosores
      .venv/bin/python test_foam_mandos.py old     [i/n | nombre…]   → diseños guardados (métodos de antes): o giran, o los planos avisan con el corte exacto
      .venv/bin/python test_foam_mandos.py mutants                   → la prueba se prueba: bloquea mandos a propósito y comprueba que lo ve
      opciones: -v = una línea por mando
i/n = parte i de n. Se mide sobre el avión montado de /api/plane/foam/fold: se gira la cara del mando sobre su bisagra (con su bisel de 45°) y lo que va
pegado sólo a ella, y se mira cuánto se mete su espuma en cualquier otra pieza, y al revés. Los giros se calculan aquí, sin usar foam_fold.
"""
import copy, json, math, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.dirname(HERE))), HERE]

import numpy as np
from mech3d import aircraft as ac, foamboard as fb, foam_fold as ff
from test_foam_fold import mats, turn, move, inside, grid, types_cases, classic_cases, VAR

NEED = 25                      # grados que se piden a cada lado
ANG = (5, 10, 15, 20, 25, 30)
DEEP = 1.0                     # mm: menos es un roce que quita la lija (los planos se cortan a mano con ±0,5 mm por canto)
FAILS, NCHK, LOW = [], [0], {}


def check(ok, msg):
    NCHK[0] += 1
    if not ok:
        FAILS.append(msg)
        if len(FAILS) < 80:
            print("   MAL:", msg, flush=True)
    return ok


def about(p, q, deg):
    """Giro de `deg` grados alrededor de la recta p→q (mundo)."""
    k = (q - p) / np.linalg.norm(q - p)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    a = math.radians(deg)
    R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, p - R @ p
    return T


class Solid:
    """Una cara de espuma de una copia, colocada en el avión: puntos de muestra y «cuánto de hondo está este punto»."""

    def __init__(self, f, M, bevel=None):
        self.f, self.M, self.bevel = f, M, bevel              # bevel = (p, q, w del papel, sentido): el frente del mando va cortado a 45°
        self.C = [np.array(c, float) for c in [f["outline"]] + f["holes"]]
        V = move(M, np.vstack([np.c_[self.C[0], np.full(len(self.C[0]), w)] for w in f["w"]]))
        self.lo, self.hi = V.min(0), V.max(0)
        self._p = None

    def pts(self):
        if self._p is None:
            f = self.f
            O, (w0, w1) = self.C[0], f["w"]
            Q = grid(f, min(max(2.0, math.sqrt(abs(fb._area(O))) / 30), 5.0), 0.05)
            E = []
            for c in self.C:                                  # y el borde, un poco por dentro
                for a, b in zip(c, np.roll(c, -1, 0)):
                    n = max(1, int(np.hypot(*(b - a)) / 3))
                    E.append(a + (b - a) * np.linspace(0, 1, n + 1)[:, None])
            Q = np.vstack([Q] + E)
            P = np.vstack([np.c_[Q, np.full(len(Q), w)] for w in np.linspace(w0, w1, 6)])
            self._p = P[self.depth(move(self.M, P)) > -0.01]
        return self._p

    def depth_local(self, L):
        """Hondura (mm) de puntos en el marco de la pieza: distancia a la superficie más cercana; negativa fuera."""
        w0, w1 = self.f["w"]
        d = np.minimum(L[:, 2] - w0, w1 - L[:, 2])
        k = d > -0.02
        if k.any():
            Q = L[k, :2]
            r = fb._pip_many(Q, self.C[0])
            for h in self.C[1:]:
                r &= ~fb._pip_many(Q, h)
            e = np.min([ac._seg_dist(Q, c, np.roll(c, -1, 0)) for c in self.C], axis=0)
            d[k] = np.minimum(d[k], np.where(r, e, np.where(e < 0.02, 0.0, -1.0)))
        if self.bevel is not None:
            p, n, w = self.bevel
            s = (L[:, :2] - p) @ n - np.abs(L[:, 2] - w)      # bisel de 45° desde el papel que queda entero
            d = np.minimum(d, s / math.sqrt(2))
        return d

    gone = None

    def depth(self, P):
        L = (P - self.M[:3, 3]) @ self.M[:3, :3]
        d = self.depth_local(L)
        if self.gone is not None:
            d = np.where(self.gone(P), -1.0, d)
        return d


def solids(D):
    """→ {copia: [Solid]}, [(copia, id de bisagra, [Solid] que giran, p, q, nombre)]."""
    B, C, cap = {}, [], {}
    for p in D["parts"]:
        if not p["foam"] or p.get("aux"):
            continue
        T = mats(p, 1.0)
        kids = {}
        for h in p["hinges"]:
            kids.setdefault(h["a"], []).append(h["b"])

        def under(k):
            return [k] + [x for q in kids.get(k, []) for x in under(q)]
        F = {f["id"]: f for f in p["facets"]}
        H = [h for h in p["hinges"] if h["kind"] == "hinge"]
        for c in p["copies"]:
            M = np.array(c["M"], float).reshape(4, 4)
            bev, own = {}, {}
            for h in H:
                hp, hq = np.array(h["p"], float), np.array(h["q"], float)
                n = np.array([hp[1] - hq[1], hq[0] - hp[0]]) / np.linalg.norm(hq - hp)
                if (np.mean(F[h["b"]]["outline"], 0) - hp) @ n < 0:
                    n = -n
                for k in under(h["b"]):                      # (la cuña del mando también llega a la bisagra en algún extremo)
                    bev[k] = (hp, n, h["w"])
            S = {k: Solid(f, M @ T[k], bev.get(k)) for k, f in F.items() if f["w"][1] - f["w"][0] > (0.5 if k in bev else 1)}      # (la cara de arriba de un mando fino acaba en menos de 1 mm)
            B[c["id"]] = S
            for h in H:
                fac = set(under(h["b"]))
                a, b = move(M @ T[h["a"]], [[*h["p"], h["w"]], [*h["q"], h["w"]]])
                for o in C:                                  # el mismo mando con la bisagra en dos trozos seguidos (la cara de delante o la de detrás van partidas)
                    if o["copy"] == c["id"]:
                        u = (o["q"] - o["p"]) / np.linalg.norm(o["q"] - o["p"])
                        off = max(float(np.linalg.norm(np.cross(x - o["p"], u))) for x in (a, b))
                        if off < 0.8 and min(np.linalg.norm(x - y) for x in (a, b) for y in (o["p"], o["q"])) < 1.0 or fac & o["fac"]:
                            K = sorted([o["p"], o["q"], a, b], key=lambda x: float(x @ u))
                            o["fac"] |= fac
                            o["p"], o["q"], o["sol"] = K[0], K[-1], [S[k] for k in o["fac"] if k in S]
                            break
                else:
                    C.append({"copy": c["id"], "h": h["id"], "fac": fac, "sol": [S[k] for k in fac if k in S], "p": a, "q": b, "group": p["group"], "name": p["name"]})
    for c in C:                                              # la bisagra, a todo lo largo del mando (en la respuesta puede venir sólo un trozo)
        u = (c["q"] - c["p"]) / np.linalg.norm(c["q"] - c["p"])
        k = np.vstack([move(s.M, np.c_[s.C[0], np.full(len(s.C[0]), s.f["w"][0])]) for s in c["sol"]])
        k = k[np.linalg.norm(np.cross(k - c["p"], u), axis=1) < 6.0] @ u - c["p"] @ u
        if len(k):
            c["p"], c["q"] = c["p"] + u * k.min(), c["p"] + u * k.max()
    return B, C


def line_up(C):
    """Un mando partido entre dos tramos del ala es uno solo (se pega con cinta): sus bisagras se tocan y siguen casi la misma recta (`twist` mira
    que el quiebro no lo trabe). → [grupo de cada mando]"""
    G = list(range(len(C)))
    for i, a in enumerate(C):
        for j, b in enumerate(C[:i]):
            if a["group"] != "wing" or b["group"] != "wing" or a["copy"] == b["copy"]:
                continue
            d = min(np.linalg.norm(a[k] - b[m]) for k in "pq" for m in "pq")
            u, v = ((c["q"] - c["p"]) / np.linalg.norm(c["q"] - c["p"]) for c in (a, b))
            if d < 6 and abs(u @ v) > math.cos(math.radians(12)):
                G = [G[j] if g == G[i] else g for g in G]
    return G


def ride(D, C):
    """Copias pegadas sólo a un mando (su tapa, un cuerno…): giran con él. Y las uniones de cola entre un mando y algo que no gira."""
    tie = {}
    for j in D["joints"]:
        for s in [j] + j.get("more", []):
            a, b = (j["a"]["copy"], s["a"]["facet"]), (j["b"]["copy"], s["b"]["facet"])
            if a[0] != b[0]:
                tie.setdefault(a[0], []).append((a, b, j))
                tie.setdefault(b[0], []).append((b, a, j))
    fac = {(c["copy"], k): n for n, c in enumerate(C) for k in c["fac"]}
    out = {c["id"]: fac[tuple(c["on"])] for p in D["parts"] for c in p["copies"] if c.get("on") and tuple(c["on"]) in fac}
    for c, L in tie.items():
        on = {fac.get(o) for _, o, _ in L}
        if len(on) == 1 and None not in on and not any(k[0] == c for k in fac):
            out[c] = on.pop()
    glued = []
    for c, L in tie.items():
        for me, o, j in L:
            n = fac.get(me, out.get(c))
            if n is not None and o[0] != C[n]["copy"] and out.get(o[0]) is None and fac.get(o) is None and j["kind"] not in ("bisagra", "encaje", "cinta"):
                glued.append((n, o[0], j))
    return out, glued


def hit(A, S, T):
    """Lo más hondo que se mete A (girado con T) en S, o S en A. → mm (0 = no se tocan)."""
    Q = A.pts()
    W = move(T @ A.M, Q)
    lo, hi = W.min(0), W.max(0)
    if (lo > S.hi - 0.2).any() or (hi < S.lo + 0.2).any():
        return 0.0
    r = 0.0
    k = ((W > S.lo) & (W < S.hi)).all(1)
    if k.any():
        r = max(r, float(S.depth(W[k]).max()))
    P = move(S.M, S.pts())
    k = ((P > lo) & (P < hi)).all(1)
    if k.any():
        r = max(r, float(A.depth(move(np.linalg.inv(T), P[k])).max()))
    return r


def cloud(D):
    """Varillas, tubos y alambres (lo que no es espuma): puntos de su superficie. → {id: puntos}"""
    out = {}
    for e in D["extras"]:
        if e["group"] in ("motor", "prop"):
            continue
        V, I = np.array(e["mesh"]["v"], float).reshape(-1, 3), np.array(e["mesh"]["i"], int).reshape(-1, 3)
        P = [V]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            A, B = V[I[:, a]], V[I[:, b]]
            n = int(min(max(np.linalg.norm(B - A, axis=1).max() / 3, 1), 60))
            P += [A + (B - A) * k for k in np.linspace(0, 1, n + 1)[1:-1]]
        out[e["id"]] = np.vstack(P)
    return out


def soak(A, P, T):
    """Lo más hondo que se meten los puntos P en el mando A girado con T."""
    Q = move(np.linalg.inv(T), P)
    k = ((Q > A.lo) & (Q < A.hi)).all(1)
    return max(0.0, float(A.depth(Q[k]).max())) if k.any() else 0.0


def near(P, E, e, h):
    """¿Qué puntos quedan a menos de `e` mm de los cantos E de una plancha de medio grosor h?"""
    r = np.zeros(len(P), bool)
    for a, b in E:
        u = (b - a) / np.linalg.norm(b - a)
        k = (P - a) @ u
        d = np.linalg.norm(P - a - np.clip(k, 0, np.linalg.norm(b - a))[:, None] * u, axis=1)
        r |= d < math.hypot(e, h * 0.99)
    return r


def swing(D, cut=None):
    """Gira cada mando. → [{copy, name, free: (sube/derecha, baja/izquierda) en grados, who: {lado: (pieza, mm)}, rest: mm en reposo, glued}]
    cut = función (copia, puntos del avión) → True donde se ha quitado espuma (los cortes que piden los avisos)."""
    B, C = solids(D)
    if cut:
        for q, F in B.items():
            for k, s_ in F.items():
                s_.gone = lambda P, q=q, k=k: cut(q, k, P)
    with_, glued = ride(D, C)
    same = line_up(C)
    for q, n in with_.items():                               # la tapa de un mando: su canto de delante va biselado a 45° (lo dicen la pieza y el paso)
        for s in B[q].values() if "_cap_" in q else ():
            I = np.linalg.inv(s.M)
            a, b = move(I, [C[n]["p"], C[n]["q"]])
            v, o, w0 = np.array([a[1] - b[1], b[0] - a[0]]) / np.hypot(*(b - a)[:2]), a[:2], a[2]
            if (np.mean(s.C[0], 0) - o) @ v < 0:
                v = -v
            k = float(((s.C[0] - o) @ v).min())
            s.bevel, s._p = (o + v * k, v, s.f["w"][0] if w0 < np.mean(s.f["w"]) else s.f["w"][1]), None
    X = cloud(D)
    out = []
    for n, c in enumerate(C):
        gone = {q for q, m in with_.items() if m == n}
        mov = c["sol"] + [s for q in gone for s in B[q].values()]
        mate = {(C[m]["copy"], k) for m in range(len(C)) if m != n and same[m] == same[n] for k in C[m]["fac"]}       # el otro trozo de este mando, y su tapa
        tap = {q for q, m in with_.items() if m != n and same[m] == same[n]}
        fix = [(q, k, s) for q, F in B.items() if q not in gone and q not in tap for k, s in F.items() if (q != c["copy"] or k not in c["fac"]) and (q, k) not in mate]
        if c["group"] == "wing":                             # el paso «Bisagras de los mandos» manda lijar 1 mm en cada extremo del mando (2 mm con flecha: al girar se corre a lo largo)
            e = 2.0 if abs(c["q"][0] - c["p"][0]) > 0.27 * abs(c["q"][1] - c["p"][1]) else 1.0
            u = (c["q"] - c["p"]) / np.linalg.norm(c["q"] - c["p"])
            E = []
            for s in c["sol"]:                               # los cantos que no van a lo largo de la bisagra: sus dos extremos
                K = move(s.M, np.c_[s.C[0], np.full(len(s.C[0]), np.mean(s.f["w"]))])
                E += [(a, b) for a, b in zip(K, np.roll(K, -1, 0)) if np.linalg.norm(b - a) > 0.3 and abs((b - a) @ u) < 0.8 * np.linalg.norm(b - a)]
            for s in mov:
                s.gone, s._p = (lambda P, was=s.gone, E=E, e=e, h=s.f["w"][1] / 2: near(P, E, e, h) | (was(P) if was else False)), None
        te = np.vstack([move(s.M, np.c_[s.C[0], np.zeros(len(s.C[0]))]) for s in c["sol"]])
        te = te[np.argmax(np.linalg.norm(np.cross(te - c["p"], (c["q"] - c["p"]) / np.linalg.norm(c["q"] - c["p"])), axis=1))]
        ax = 1 if c["group"] in ("vtail", "winglet") else 2
        sg = 1 if move(about(c["p"], c["q"], 5), te[None])[0, ax] > te[ax] else -1
        R = {"copy": c["copy"], "name": c["name"], "h": c["h"], "free": [], "who": {}, "glued": sorted({g[1] for g in glued if g[0] == n})}
        base = {(q, k): max(hit(a, s, np.eye(4)) for a in mov) for q, k, s in fix}
        rod = {e: max(soak(a, P, np.eye(4)) for a in mov) for e, P in X.items() if e != "x_tail_stick"}
        rod = [e for e, r in rod.items() if r < DEEP]          # (las que van dentro del propio mando giran con él)
        stick = X.get("x_tail_stick") if c["group"] == "htail" else None
        w = max(base, key=base.get, default=None)
        R["rest"] = (round(base[w], 1), w[0]) if w and base[w] > DEEP else None
        # la piel de un ala con mucha conicidad se desarrolla con hasta 2,5 mm de error (invariante 2 de test_foam_fold) y sus cuñas se dibujan a escalones:
        # un roce que ya está en reposo entre dos trozos del ala se lija; lo que cuenta es lo que aumenta al girar. En láminas finas la hondura no puede
        # pasar de medio grosor: el tope es el 40 % de él.
        lim = {}
        R["spoiler"] = any(j["kind"] == "bisagra" and "spoiler" in j["what"].lower() and j["a"]["copy"] == c["copy"] and j["b"]["facet"] in c["fac"] for j in D["joints"])
        for q, k, s in fix:
            for a in mov:
                h = min(a.f["w"][1] - a.f["w"][0], s.f["w"][1] - s.f["w"][0])
                m = min(DEEP, max(0.4 * h, 0.7))
                if c["group"] == "wing" and q.startswith("wing"):
                    r0 = hit(a, s, np.eye(4))
                    m = max(m, r0 + (DEEP if h > 4 else 0.3)) if r0 <= min(1.6, 0.45 * h) else m
                elif R["spoiler"] and q.startswith("rib"):   # la tapa cerrada descansa sobre la costilla (y aquí se dibuja plana, no curva): cuenta lo que aumenta al abrirla
                    m = max(m, hit(a, s, np.eye(4)) + 0.3)
                lim[id(a), id(s)] = m - DEEP
        for i, s0 in enumerate((sg, -sg)):
            ok = ANG[-1]
            for j, g in enumerate(ANG):
                T = about(c["p"], c["q"], s0 * g)
                bad = [(max(hit(a, s, T) - lim[id(a), id(s)] for a in mov), q) for q, k, s in fix]
                bad += [(max(soak(a, X[e], T) for a in mov), e) for e in rod]
                if stick is not None:                        # el palito va pegado al timón: tampoco puede tocar nada
                    W = move(T, stick)
                    bad += [(max(0.0, float(s.depth(W).max())), q + " (con el palito)") for q, k, s in fix if q not in c["copy"]]
                bad = max(bad, default=(0.0, ""))
                if bad[0] > DEEP:
                    ok = ANG[j - 1] if j else 0
                    R["who"][("arriba", "abajo")[i] if ax == 2 else ("a la derecha", "a la izquierda")[i]] = (bad[1], round(bad[0], 1), g)
                    break
            R["free"].append(ok)
        out.append(R)
    return out


def pairs(D, g=NEED):
    """Dos mandos vecinos girados a la vez (profundidad y dirección…): lo más hondo que se tocan. → [(copia, copia, giros, mm)] con más de DEEP."""
    B, C = solids(D)
    with_, _ = ride(D, C)
    same = line_up(C)
    mov = [c["sol"] + [s for q, m in with_.items() if m == n for s in B[q].values()] for n, c in enumerate(C)]
    out = []
    for i in range(len(C)):
        for j in range(i + 1, len(C)):
            lo = [np.min([s.lo for s in mov[k]], axis=0) - 40 for k in (i, j)]
            hi = [np.max([s.hi for s in mov[k]], axis=0) + 40 for k in (i, j)]
            if C[i]["copy"] == C[j]["copy"] or same[i] == same[j] or (lo[0] > hi[1]).any() or (lo[1] > hi[0]).any():
                continue
            best = (0.0, 0, 0)
            for a in (-g, g):
                for b in (-g, g):
                    Ta, Tb = about(C[i]["p"], C[i]["q"], a), about(C[j]["p"], C[j]["q"], b)
                    T = np.linalg.inv(Tb) @ Ta
                    best = max(best, (max(hit(x, y, T) for x in mov[i] for y in mov[j]), a, b))
            if best[0] > DEEP:
                out.append((C[i]["copy"], C[j]["copy"], best[1:], round(best[0], 1)))
    return out


def twist(D):
    """Un mando de dos trozos con la bisagra quebrada: girados a la vez y hacia el mismo lado, ¿se clavan uno en otro más que en reposo? → [(copia, copia, mm)]"""
    B, C = solids(D)
    same, out = line_up(C), []
    for i, a in enumerate(C):
        for j, b in enumerate(C[:i]):
            if same[i] != same[j]:
                continue
            u, v = a["q"] - a["p"], b["q"] - b["p"]
            sg = 1 if u @ v > 0 else -1
            m = lambda g: max(hit(x, y, np.linalg.inv(about(b["p"], b["q"], sg * g)) @ about(a["p"], a["q"], g)) for x in a["sol"] for y in b["sol"])
            r0, r1 = m(0), max(m(-NEED), m(NEED))
            if r1 > max(DEEP, r0 + 0.5):
                out.append((a["copy"], b["copy"], round(r1, 1)))
    return out


def ends(D):
    """El mando contra su propia placa: los cantos de los extremos (la bisagra va en diagonal con flecha). → [(copia, mm a 25°)]"""
    B, C = solids(D)
    out = []
    for c in C:
        S = [s for k, s in B[c["copy"]].items() if k not in c["fac"]]
        out.append((c["copy"], c["h"], max([hit(a, s, about(c["p"], c["q"], g)) for a in c["sol"] for s in S for g in (-NEED, NEED)] or [0.0])))
    return out


def do_cuts(D, note):
    """Lo que manda cortar el aviso de un diseño guardado, leído de su propio texto → función (copia, puntos) → quitado. None si no se entiende."""
    P = {c["id"]: (p, np.vstack([move(np.array(c["M"], float).reshape(4, 4) @ T, np.c_[f["outline"], np.zeros(len(f["outline"]))]) for f in p["facets"] for T in [mats(p, 1.0)[f["id"]]]])) for p in D["parts"] for c in p["copies"]}
    body = [q for q, (p, _) in P.items() if p["group"] in ("fuselage", "former", "key", "boom") and getattr(p, "wing", None) is None and not p["id"].startswith(("key_", "wing"))]
    m1 = re.search(r"últimos (\d+) mm", note)
    m2 = re.search(r"tira de (\d+) mm de alto, desde (\d+) mm", note)
    m3 = re.search(r"corte en V: (\d+) mm de ancho en el borde de atrás y (\d+) mm a (\d+) mm de la bisagra", note)
    m4 = re.search(r"esquina de atrás de las dos puntas del estabilizador: (\d+) mm por el canto de la punta y (\d+) mm por el borde de atrás", note)
    keys = {("key_center" if a == "llave central" else "key_" + a.rsplit(" ", 1)[1]): int(n) for a, n in re.findall(r"la (llave central|llave de unión \d+)[^.]*?no puede moverse[^.]*?\. Corta (\d+) mm de su borde de atrás", note)}
    if not (m1 or m2 or m3 or m4 or keys):
        return None
    xe = max(P[q][1][:, 0].max() for q in body) - int(m1[1]) if m1 else 1e9
    fin = next((X for q, (p, X) in P.items() if p["id"] == "vtail"), None)
    hs = [(p, c) for p in D["parts"] if p["group"] == "htail" for c in p["copies"]]
    H = [move(np.array(c["M"], float).reshape(4, 4), [[*x, 0.0] for h in p["hinges"] if h["kind"] == "hinge" for x in (h["p"], h["q"])] + [[*x, 0.0] for f in p["facets"] for x in f["outline"]]) for p, c in hs]
    te = max(h[:, 0].max() for h in H) if H else 0.0
    old = np.mean([h[k, 0] for h in H for k in (0, 1)]) if H else 0.0      # la bisagra, ya en una sola recta de punta a punta

    def gone(q, k, X):
        g = P[q][0]["group"]
        i = P[q][0]["id"]
        for name, n in keys.items():
            if i == name or i.endswith("_" + name):
                Y = np.abs(P[q][1][:, 1])
                lim = [P[q][1][np.abs(Y - y) < 6][:, 0].max() for y in (Y.min(), Y.max())]
                return X[:, 0] > np.interp(np.abs(X[:, 1]), [Y.min(), Y.max()], lim) - n
        if g == "htail" and m4:
            a, b, L = int(m4[1]), int(m4[2]), np.abs(np.vstack(H)[:, 1]).max()
            L -= D["t"] if any(f["id"] for f in P[q][0]["facets"]) else 0.0       # (las lengüetas de la punta asoman un grosor)
            te_ = max(h[np.abs(np.abs(h[:, 1]) - L) < 1][:, 0].max() for h in H)
            return (X[:, 0] - (te_ - a)) / a + (np.abs(X[:, 1]) - L) / b > 0
        if g == "htail" and k == P[q][0]["root"] and "sola línea recta" in note:
            return X[:, 0] > old + 0.1                       # (lo que había entre esa recta y el pico pasa a ser del timón)
        if q in body:
            return X[:, 0] > xe
        if g == "vtail" and m2:
            return (X[:, 0] > fin[:, 0][fin[:, 2] < fin[:, 2].min() + 1].min() + int(m2[2])) & (X[:, 2] < fin[:, 2].min() + int(m2[1]))
        if g == "htail" and m3:
            a, b, e = (int(m3[k]) for k in (1, 2, 3))
            return (X[:, 0] > old + e) & (np.abs(X[:, 1]) < np.interp(X[:, 0], [old + e, te], [b / 2, a / 2]))
        return np.zeros(len(X), bool)
    return gone


def fmt(R):
    return f"{R['copy']} {R['h']} ({R['name']}): libre {R['free'][0]}° / {R['free'][1]}°" + "".join(f"; {k} choca a {v[2]}° con {v[0]} ({v[1]} mm)" for k, v in R["who"].items()) + (f"; en reposo ya pisa {R['rest'][1]} ({R['rest'][0]} mm)" if R["rest"] else "") + \
        (f"; PEGADO a {', '.join(R['glued'])}" if R["glued"] else "")


def run(cases, warn=False, verbose=False):
    for name, raw in cases:
        t0 = time.time()
        try:
            D = ff.fold(raw)
        except Exception as e:
            check(False, f"{name}: el taller falla: {type(e).__name__} {e}")
            continue
        L = swing(D)
        note = " ".join(q for q in D["notes"] if "no puede moverse" in q)
        want = len(L)
        if warn and note:                                    # se hacen los cortes que dice el aviso y se vuelve a girar
            gone = do_cuts(D, note)
            if check(gone is not None, f"{name}: el aviso no dice qué cortar: {note[:200]}"):
                for R in swing(D, gone):
                    check((R["free"][0] if R["spoiler"] else min(R["free"])) >= NEED, f"{name} · con los cortes del aviso: {fmt(R)}")
            check(any("no puede moverse" in q["text"] for q in D["steps"]), f"{name}: el aviso no sale en los pasos")
        for R in L:
            low = R["free"][0] if R["spoiler"] else min(R["free"])        # (un spoiler sólo se abre hacia arriba: cerrado descansa sobre el ala)
            ok = low >= NEED and not R["glued"]
            LOW[low] = LOW.get(low, 0) + 1
            if warn and not ok:                              # diseño guardado: los planos no cambian, pero tienen que decir qué cortar
                check(bool(note), f"{name} · {fmt(R)} · y nadie avisa")
            else:
                check(ok, f"{name} · {fmt(R)}")
            if verbose:
                print("     ", fmt(R))
        for a, b, g, mm in ([] if warn else pairs(D)):
            check(False, f"{name}: {a} a {g[0]}° y {b} a {g[1]}° a la vez se tocan ({mm} mm)")
        for a, b, mm in ([] if warn else twist(D)):
            check(False, f"{name}: el mando de {a} y {b} tiene la bisagra quebrada y se traba ({mm} mm)")
        print(f"{name}: {want} mandos, {time.time() - t0:.1f} s", flush=True)


def page(v, **q):
    return dict(copy.deepcopy(v), foam={"wing_method": "auto", "thickness": 5, "paper": True, "spar": "foam_box", **q}, build={"method": "foamboard"})


def new_classic():
    import test_foam as T
    from test_foam_wing import templates
    for k, v in templates().items():
        yield f"tpl:{k}/auto", page(v)
    X = [dict(fuselage_method="pod"), dict(fuselage_method="pod", spar="carbon"), dict(thickness=3), dict(thickness=6, material="depron", paper=False), dict(sheet=[300, 500]), dict(wing_method="kfm"), dict(wing_method="solid"), dict(wing_method="shells")]
    for tid in ("trainer", "glider", "sport", "trainer_ctrl", "fw09_ctrl", "fw09", "fw12"):
        for q in X:
            yield f"{tid}/" + ",".join(f"{a}={b}" for a, b in q.items()), page(T.tpl(tid), **q)
    for k, v in types_cases():                               # los tipos clásicos (los seis más sencillos), con caja y viga y otros grosores
        if k.endswith(":def") and k.split(":")[0] in ("trainer", "glider", "sport", "stol", "motoglider", "aero3d"):
            for q in (dict(fuselage_method="pod"), dict(fuselage_method="pod", spar="carbon"), dict(thickness=3), dict(thickness=6)):
                yield f"{k}/" + ",".join(f"{a}={b}" for a, b in q.items()), page(v, **q)


def saved():
    for k, v in types_cases():
        yield k + "/guardado", dict(v, foam={}, build={"method": "foamboard"})
    for i, (k, v) in enumerate((k, v) for k, v in types_cases() if k.endswith(":def")):
        q = VAR[i % len(VAR)]
        yield k + "/" + ",".join(f"{a}={b}" for a, b in q.items()), dict(v, foam=q, build={"method": "foamboard"})
    yield from classic_cases()


def sel(gen, a):
    L = list(gen)
    for x in a:
        if "/" in x and x.replace("/", "").isdigit():
            i, n = map(int, x.split("/"))
            L = L[i - 1::n]
        else:
            L = [q for q in L if x in q[0]]
    return L


def mutants():
    """Estropea respuestas buenas: la prueba tiene que protestar en todas."""
    raw = page(dict(types_cases())["trainer:def"])
    good = ff.fold(raw)
    bad = lambda D: [fmt(R) for R in swing(D) if min(R["free"]) < NEED or R["glued"]] + pairs(D) + twist(D)
    print("sin tocar:", bad(good) or "bien")
    check(not bad(good), "la respuesta buena no pasa")
    part = lambda D, i: next(p for p in D["parts"] if p["id"] == i)

    def shift(i, dx, dz=0.0):
        def f(D):
            for c in part(D, i)["copies"]:
                c["M"][3] += dx
                c["M"][11] += dz
        return f

    def fill(D):                                             # el elevador sin su corte en V
        F = part(D, "htail")["facets"]
        for f in F:
            x = np.array(f["outline"])
            k = np.abs(x[:, 0] - x[:, 0].mean()) < 60
            if f["id"] != part(D, "htail")["root"]:
                f["outline"] = [q for q, m in zip(f["outline"], k) if not m or q[1] > x[:, 1].max() - 1]
                i = next(i for i, (a, b) in enumerate(zip(f["outline"], f["outline"][1:] + f["outline"][:1])) if (a[0] - x[:, 0].mean()) * (b[0] - x[:, 0].mean()) < 0 and max(a[1], b[1]) < x[:, 1].max() - 5)
                f["outline"].insert(i + 1, [float(x[:, 0].mean()), 0.0])

    def glue(D):
        f = next(h["b"] for h in part(D, "htail")["hinges"])
        j = copy.deepcopy(next(j for j in D["joints"] if j["kind"] == "caliente"))
        j["a"], j["b"] = {"copy": "htail", "facet": f, "pts": [[0, 0, 0]]}, {"copy": "side_1_R", "facet": part(D, "side_1")["root"], "pts": [[0, 0, 0]]}
        j.pop("more", None)
        D["joints"].append(j)
    last = max((p["id"] for p in good["parts"] if p["id"].startswith("top_")))
    side = max((p["id"] for p in good["parts"] if p["id"].startswith("side_") and "key" not in p["id"]))
    for what, f in (("fuselaje 30 mm más largo", shift(side, 30)), ("techo 30 mm más largo", shift(last, 30)), ("deriva bajada 7 mm", shift("vtail", 0, -7.4)), ("deriva 25 mm atrás", shift("vtail", 25)),
                    ("timón sin corte en V", fill), ("timón pegado al costado", glue), ("cara de abajo del alerón 9 mm adelante", shift("wing_low_1", -9))):
        D = copy.deepcopy(good)
        f(D)
        b = bad(D)
        print(f"  {what}: {'visto · ' + str(b[0])[:150] if b else 'NO SE VE'}", flush=True)
        check(bool(b), f"no se ve: {what}")


if __name__ == "__main__":
    A = [a for a in sys.argv[1:] if a != "-v"]
    v, mode, rest = "-v" in sys.argv, A[0] if A else "types", A[1:]
    if mode == "types":
        run(sel(((k + "/auto", page(q)) for k, q in types_cases()), rest), verbose=v)
    elif mode == "twin":                                     # dos cuerpos y los seis cuerpos nuevos
        from test_foam_fold import twin_cases
        run(sel(twin_cases(), rest), verbose=v)
    elif mode == "classic":
        run(sel(new_classic(), rest), verbose=v)
    elif mode == "old":
        run(sel(saved(), rest), warn=True, verbose=v)
    elif mode == "mutants":
        mutants()
    print("giro libre (grados: mandos)", dict(sorted(LOW.items())))
    print(f"{NCHK[0]} comprobaciones, {len(FAILS)} fallos")
    sys.exit(1 if FAILS else 0)
