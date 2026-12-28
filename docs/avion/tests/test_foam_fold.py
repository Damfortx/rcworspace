"""Pruebas del taller de doblado (mech3d/foam_fold.py, POST /api/plane/foam/fold): invariantes 1 a 6 de docs/avion/specs/foam_fold_spec.md §2.

Uso:  .venv/bin/python test_foam_fold.py types   [i/n | nombre…]   → los 36 tipos × 3 envergaduras (contra `model3d` de los planos)
      .venv/bin/python test_foam_fold.py methods [i/n | nombre…]   → tipos v3 con otros métodos, largueros, grosores y materiales
      .venv/bin/python test_foam_fold.py classic [i/n | nombre…]   → clásicos y alas volantes (contra las fórmulas del diseño y del plano)
      .venv/bin/python test_foam_fold.py wings   [i/n | nombre…]   → alas nuevas: 'auto' (lo que manda la página) en 36 × 3, y las demás técnicas
      .venv/bin/python test_foam_fold.py twin    [i/n | nombre…]   → aviones de dos cuerpos y los seis cuerpos nuevos
      .venv/bin/python test_foam_fold.py mini                      → las muestras de docs/avion/tests/fold/
      .venv/bin/python test_foam_fold.py mutants                   → la prueba se prueba: estropea la respuesta y comprueba que lo detecta
      .venv/bin/python test_foam_fold.py same                      → usar el taller no cambia los planos de /foam
      .venv/bin/python test_foam_fold.py samples                   → escribe muestras reales en docs/avion/tests/fold/
      .venv/bin/python test_foam_fold.py api PUERTO                → la ruta HTTP de un servidor propio
i/n = parte i de n (1/4, 2/4…). Los giros se calculan aquí aparte, sin usar las funciones de foam_fold.
"""
import copy, glob, gzip, json, math, os, re, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [ROOT, HERE]

import numpy as np
from mech3d import aircraft as ac, foamboard as fb, foam_fold as ff

FAILS, NCHK, STAT = [], [0], {}


def check(ok, msg):
    NCHK[0] += 1
    if not ok:
        FAILS.append(msg)
        if len(FAILS) < 60:
            print("   MAL:", msg)
    return ok


def stat(k, v, who=""):
    if k not in STAT or v > STAT[k][0]:
        STAT[k] = (float(v), who)


# ---------------------------------------------------------------- casos
def types_cases():
    for f in sorted(glob.glob(os.path.join(HERE, "designs", "*.json"))):
        for k, v in json.load(open(f))["designs"].items():
            yield f"{os.path.basename(f)[:-5]}:{k}", v


def twin_cases():
    """Dos cuerpos y los seis cuerpos nuevos: los 55 diseños de test_foam_twin.py, con los tres grosores salteados."""
    import test_foam_twin as Q
    for i, (n, v) in enumerate(Q.designs().items()):
        yield n, Q.page(v, thickness=(5, 3, 6)[i % 3])


def new_wings():
    """Las técnicas de ala nuevas (foam_wing.py): los 36 tipos en 'auto' —lo que manda la página— y, salteadas, las demás técnicas y opciones."""
    L = [(n, v) for n, v in types_cases()]
    page = lambda v, **q: dict(v, foam={"wing_method": "auto", "thickness": 5, "paper": True, "spar": "foam_box", **q}, build={"method": "foamboard"})
    for n, v in L:
        yield n + "/auto", page(v)
    D = [(n, v) for n, v in L if n.endswith(":def")]
    X = [dict(wing_method="shells"), dict(wing_method="skin"), dict(wing_method="kfm"), dict(wing_method="solid"), dict(wing_method="reflex"), dict(spar="skewer"), dict(spar="carbon", fuselage_method="pod"),
         dict(wing_opts={"peel": False}), dict(wing_opts={"windows": True}), dict(thickness=3), dict(thickness=3, material="depron", paper=False)]
    for i, (n, v) in enumerate(D):
        for j in (0, 5):
            q = X[(i + j) % len(X)]
            yield n + "/" + ",".join(f"{a}={b}" for a, b in q.items()), page(v, **q)


VAR = [dict(wing_method="kfm2"), dict(wing_method="flat", spar="carbon"), dict(spar="skewer"), dict(spar="carbon", fuselage_method="pod"), dict(fuselage_method="pod"),
       dict(thickness=3), dict(thickness=6, material="depron"), dict(curve="peel", sheet=[700, 1000]), dict(wing_method="kfm2", spar="carbon", fuselage_method="pod")]


def methods_cases():
    L = [(n, v) for n, v in types_cases() if n.endswith(":def")]
    for i, (n, v) in enumerate(L):
        for q in (VAR[i % len(VAR)], VAR[(i + 4) % len(VAR)], VAR[(i + 7) % len(VAR)]):
            yield n + "/" + ",".join(f"{a}={b}" for a, b in q.items()), dict(v, foam=q, build={"method": "foamboard"})


def classic_cases():
    import test_foam as T
    for tid in ("trainer", "glider", "sport", "trainer_ctrl", "fw09_ctrl", "fw09", "fw12"):
        for wm in ("ft_fold", "kfm2", "flat"):
            for fm, sp in (("box", "foam_box"), ("pod", "carbon"), ("pod", "foam_box"), ("box", "skewer")):
                yield f"{tid}/{wm}/{fm}/{sp}", T.design(tid, wing_method=wm, fuselage_method=fm, spar=sp)
        yield f"{tid}/t3", T.design(tid, thickness=3)
        yield f"{tid}/peel", T.design(tid, wing_method="ft_fold", curve="peel")


# ---------------------------------------------------------------- geometría propia de la prueba
def turn(h, f):
    """Regla de la mano derecha sobre p→q a la altura w."""
    o, q = np.array([*h["p"], h["w"]], float), np.array([*h["q"], h["w"]], float)
    k = (q - o) / np.linalg.norm(q - o)
    a = math.radians(h["angle"] * f)
    R = np.array([[math.cos(a) + k[i] ** 2 * (1 - math.cos(a)) if i == j else 0.0 for j in range(3)] for i in range(3)])
    s, c = math.sin(a), 1 - math.cos(a)
    R += np.array([[0, k[0] * k[1] * c - k[2] * s, k[0] * k[2] * c + k[1] * s], [k[1] * k[0] * c + k[2] * s, 0, k[1] * k[2] * c - k[0] * s], [k[2] * k[0] * c - k[1] * s, k[2] * k[1] * c + k[0] * s, 0]])
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, o - R @ o
    return T


def mats(p, f):
    T, H = {p["root"]: np.eye(4)}, list(p["hinges"])
    while H:
        n = len(H)
        for h in list(H):
            if h["a"] in T and h["b"] not in T:
                T[h["b"]] = T[h["a"]] @ turn(h, f)
                H.remove(h)
        if len(H) == n:
            return None
    return T


def move(M, P):
    P = np.asarray(P, float)
    return P @ M[:3, :3].T + M[:3, 3]


def area(C):
    return abs(fb._area(C["outline"])) - sum(abs(fb._area(h)) for h in C["holes"])


def inside(P, f, e=0.0):
    C = [np.array(f["outline"])] + [np.array(h) for h in f["holes"]]
    r = fb._pip_many(P, C[0])
    for h in C[1:]:
        r &= ~fb._pip_many(P, h)
    if e and r.any():
        k = np.where(r)[0]
        r[k] = np.min([ac._seg_dist(P[k], c, np.roll(c, -1, 0)) for c in C], axis=0) > e
    return r


def grid(f, step, e=0.05):
    O = np.array(f["outline"])
    lo, hi = O.min(0), O.max(0)
    n = np.maximum(1, np.ceil((hi - lo) / step)).astype(int)
    u, v = (lo[i] + (hi[i] - lo[i]) * (np.arange(n[i]) + 0.5) / n[i] for i in (0, 1))
    Q = np.c_[np.repeat(u, len(v)), np.tile(v, len(u))]
    return Q[inside(Q, f, e)]


def tri_dist(P, V, I):
    """Distancia de los puntos P a una malla de triángulos."""
    A, B, C = V[I[:, 0]], V[I[:, 1]], V[I[:, 2]]
    k = np.linalg.norm(np.cross(B - A, C - A), axis=1) > 1e-6
    A, B, C = A[k], B[k], C[k]
    N = np.cross(B - A, C - A)
    N /= np.linalg.norm(N, axis=1)[:, None]
    out = np.full(len(P), 1e9)
    lo, hi = np.minimum(np.minimum(A, B), C), np.maximum(np.maximum(A, B), C)
    for s in range(0, len(P), 64):
        q = P[s:s + 64]
        near = ((lo < q.max(0) + 12) & (hi > q.min(0) - 12)).all(1)
        a, b, c, n = (A[near], B[near], C[near], N[near]) if near.any() else (A, B, C, N)
        d = q[:, None] - a[None]
        h = np.einsum("ijk,jk->ij", d, n)
        F = q[:, None] - h[..., None] * n[None]
        ins = np.ones(h.shape, bool)
        best = np.full(h.shape, 1e9)
        for x, y in ((a, b), (b, c), (c, a)):
            e = y - x
            ins &= np.einsum("ijk,jk->ij", F - x[None], np.cross(n, e)) >= -1e-9
            t = np.clip(np.einsum("ijk,jk->ij", q[:, None] - x[None], e) / (e * e).sum(1), 0, 1)
            best = np.minimum(best, np.linalg.norm(q[:, None] - x[None] - t[..., None] * e[None], axis=2))
        out[s:s + 64] = np.where(ins, np.abs(h), best).min(1)
    return out


# ---------------------------------------------------------------- invariantes que sólo miran la respuesta
def holds(name, D, pl=None):
    """Invariantes 1, 3, 4, 5 sobre la respuesta D (y la colocación en plancha si se dan los planos)."""
    X, where = {}, {}
    foamy = set()
    for p in D["parts"]:
        w = f"{name} {p['id']}"
        F = {f["id"]: f for f in p["facets"]}
        # 5) árbol
        kids = [h["b"] for h in p["hinges"]]
        ok = check(len(kids) == len(set(kids)) == len(F) - 1 and p["root"] not in kids and all(h["a"] in F and h["b"] in F for h in p["hinges"]), f"{w}: las bisagras no son un árbol")
        T1 = mats(p, 1.0) if ok else None
        if not check(T1 is not None and len(T1) == len(F), f"{w}: caras sin camino desde la raíz"):
            continue
        # 1) doblado 0 = contorno; las caras no se estiran; el eje está en el borde de las dos caras
        q = next((q for q in pl["parts"] if q["id"] == p["id"]), None) if pl else None
        if q:
            O = np.array(next(r["pts"] for r in q["paths"] if r["type"] == "cut" and r["closed"]))
            H = [np.array(r["pts"]) for r in q["paths"] if r["type"] == "cut" and r["closed"] and r.get("hole")]
            total, per = abs(fb._area(O)) - sum(abs(fb._area(h)) for h in H), float(np.hypot(*(O - np.roll(O, 1, 0)).T).sum())
            isl = sum(area(F[h["b"]]) for h in p["hinges"] if h["kind"] == "hinge")
            check(abs(sum(area(f) for f in F.values()) - total) <= 0.002 * per + 2.0, f"{w}: las caras suman {sum(area(f) for f in F.values()):.0f} mm² y el contorno {total:.0f} ({isl:.0f} de mandos)")
            E = [np.array(c) for f in F.values() for c in [f["outline"]] + f["holes"]]
            r = np.min([ac._seg_dist(O, c, np.roll(c, -1, 0)) for c in E], axis=0).max()
            stat("1 contorno: vértice del plano a las caras (mm)", r, w)
            check(r <= 0.05, f"{w}: el contorno del plano se aparta {r:.3f} mm de las caras")
            V = np.vstack(E)
            out = ~fb._pip_many(V, O)
            r = ac._seg_dist(V[out], O, np.roll(O, -1, 0)).max() if out.any() else 0.0
            stat("1 caras: lo que asoman del plano (mm)", r, w)
            check(r <= 0.05, f"{w}: las caras asoman {r:.3f} mm del contorno")
        for h in p["hinges"]:
            m = 0.5 * (np.array(h["p"]) + h["q"])
            for k in ("a", "b"):
                C = [np.array(c) for c in [F[h[k]]["outline"]] + F[h[k]]["holes"]]
                r = min(ac._seg_dist(np.array([h["p"], h["q"], m]) if h["kind"] != "hinge" else np.array([h["p"], h["q"]]), c, np.roll(c, -1, 0)).max() for c in C)
                check(r <= 0.35, f"{w} {h['id']}: el eje no está en el borde de {h[k]} ({r:.2f} mm)")
            check(abs(h["w"]) < 1e-9 or abs(h["w"] - D["t"]) < 1e-9, f"{w} {h['id']}: el eje no va por un papel")
        for f in (0.37, 1.0):
            T = mats(p, f)
            r = max(np.abs(M[:3, :3] @ M[:3, :3].T - np.eye(3)).max() for M in T.values())
            check(r < 1e-9, f"{w}: una cara se estira al {100 * f:.0f} %")
        # 4) la espuma no se mete dentro de sí misma
        r = self_hit(p, T1)
        # (en una lámina el extradós descansa sobre el intradós: el error del ajuste, que ya limita la prueba 2, puede dar un roce)
        soft = any(h["kind"] == "bfold" for h in p["hinges"])
        stat("4 espuma dentro de sí misma, hondura (mm)" + (" · láminas" if soft else ""), r[2], f"{w} {r[1]} {r[0]:.0f} mm³")
        check(r[0] <= 40.0 or r[2] <= (1.5 if soft else 0.7), f"{w}: la espuma se mete en sí misma ({r[2]:.1f} mm, {r[0]:.0f} mm³, {r[1]})")
        for h in p["hinges"]:
            if abs(h["angle"]) > 45 and shuts(F[h["b"]], h):
                f = F[h["b"]]
                check(h["miter"] or h["kind"] == "bfold" or f["w"][1] < 1, f"{w} {h['id']}: pliegue de {h['angle']:.0f}° sin tira ni bisel")
        for c in p["copies"]:
            M = np.array(c["M"], float).reshape(4, 4)
            S = np.array(c["sheet"]["M"], float).reshape(4, 4)
            check(np.abs(M[:3, :3] @ M[:3, :3].T - np.eye(3)).max() < 1e-4, f"{w} {c['id']}: M no es un movimiento")
            check(np.linalg.det(M[:3, :3]) * np.linalg.det(S[:3, :3]) > 0, f"{w} {c['id']}: la pieza de la plancha tendría que reflejarse para ir al avión")
            check(c["id"] not in X, f"{name}: copia repetida {c['id']}")
            X[c["id"]] = {k: M @ v for k, v in T1.items()}
            where[c["id"]] = c["step"]
            if p["foam"] and not p.get("aux"):
                foamy.add(c["id"])
        if q:
            check(len(p["copies"]) == q["qty"], f"{w}: {len(p['copies'])} copias y el plano pide {q['qty']}")
            on = [(i, np.array(next(r["pts"] for r in g["paths"] if r["type"] == "cut" and r["closed"]))) for i, s in enumerate(pl["sheets"]) for g in s["parts"] if g["id"] == p["id"]]
            for c in p["copies"]:
                S = np.array(c["sheet"]["M"], float).reshape(4, 4)
                Y = move(S, np.c_[O, np.zeros(len(O))])
                r = min((ac._seg_dist(Y[:, :2], g, np.roll(g, -1, 0)).max() for i, g in on if i == c["sheet"]["i"]), default=9e9)
                stat("5 pieza en su plancha (mm)", r if r < 1e8 else 999, f"{w} {c['id']}")
                check(r <= 0.3, f"{w} {c['id']}: en la plancha no coincide ({r:.2f} mm)")
    # 3) uniones
    tied = set()
    for j in D["joints"]:
        for s in [j] + j.get("more", []):
            a, b = s["a"], s["b"]
            ca, cb = j["a"]["copy"], j["b"]["copy"]
            if not check(ca in X and cb in X and a["facet"] in X[ca] and b["facet"] in X[cb], f"{name} {j['id']}: copia o cara desconocida"):
                continue
            A, B = move(X[ca][a["facet"]], a["pts"]), move(X[cb][b["facet"]], b["pts"])
            r = float(np.linalg.norm(A - B, axis=1).max()) if A.shape == B.shape else 99.0
            stat("3 separación de una unión al montar (mm)", r, f"{name} {j['id']} {j['what']}")
            check(r <= 1.5, f"{name} {j['id']} {j['letter']} ({j['what']}): {r:.2f} mm")
        if j["a"]["copy"] != j["b"]["copy"]:
            tied |= {j["a"]["copy"], j["b"]["copy"]}
        check(j["step"] >= max(where.get(j["a"]["copy"], 0), where.get(j["b"]["copy"], 0)), f"{name} {j['id']}: se pega antes de que lleguen sus piezas")
        check(j["kind"] in ("caliente", "contacto", "blanca", "cinta", "bisagra", "encaje", "brocheta"), f"{name} {j['id']}: tipo {j['kind']}")
    for c in sorted(foamy - tied):
        check(False, f"{name}: {c} no se pega a nada")
    # 5) pasos
    got = [c for s in D["steps"] for c in s["copies"]]
    check(sorted(got) == sorted(X), f"{name}: copias en los pasos {len(got)} de {len(X)}")
    check([s["n"] for s in D["steps"]] == list(range(1, len(D["steps"]) + 1)), f"{name}: pasos mal numerados")
    for s in D["steps"]:
        check(all(where[c] == s["n"] for c in s["copies"] if c in where), f"{name} paso {s['n']}: `step` de la copia distinto")
        check(sorted(s["joints"]) == sorted(j["id"] for j in D["joints"] if j["step"] == s["n"]), f"{name} paso {s['n']}: uniones distintas")
    bent = {p["id"] for p in D["parts"] if any(abs(h["angle"]) > 0.05 for h in p["hinges"])}
    check(bent == {f for s in D["steps"] for f in s["folds"]}, f"{name}: piezas dobladas sin paso {bent ^ {f for s in D['steps'] for f in s['folds']}}")
    if pl:
        PL = [q for q in pl["parts"] if q["group"] != "radio"]    # (cuernos, bandejas y carenados, sólo en los planos)
        check([p["id"] for p in D["parts"]] == [q["id"] for q in PL] and all(p["num"] == q["num"] for p, q in zip(D["parts"], PL)), f"{name}: piezas o números distintos de los planos")
        check(D["hash"] == pl["hash"], f"{name}: hash distinto")
    return X


def shuts(f, h):
    """¿El pliegue cierra el corte? (la cara que gira sube hacia el lado de la espuma)"""
    p, q = np.array(h["p"]), np.array(h["q"])
    n = np.array([p[1] - q[1], q[0] - p[0]]) / np.linalg.norm(q - p)
    left = (np.mean(grid(f, 6.0), 0) - p) @ n > 0
    return (h["angle"] > 0) == left if f["w"][0] >= h["w"] else (h["angle"] < 0) == left


def self_hit(p, T):
    """Espuma de una cara dentro de otra, por muestreo y contando los ingletes. → (volumen mm³, qué caras, hondura mm)."""
    F = [f for f in p["facets"] if f["w"][1] - f["w"][0] > 1]
    if len(F) < 2:
        return 0.0, "", 0.0
    cut = {f["id"]: [(np.array(b["p"]), np.array(b["q"]), math.tan(math.radians(b["deg"])), b["w"]) for b in f.get("bevels", [])] for f in F}
    for h in p["hinges"]:
        if h["miter"]:
            for k in ("a", "b"):
                cut.setdefault(h[k], []).append((np.array(h["p"]), np.array(h["q"]), math.tan(math.radians(h["miter"])), h["w"]))

    def solid(f, L, e):
        r = (L[:, 2] > f["w"][0] + e) & (L[:, 2] < f["w"][1] - e)
        if r.any():
            r[r] = inside(L[r, :2], f, e)
        for a, b, tn, w in cut.get(f["id"], []):             # inglete: cerca del pliegue falta espuma, más cuanto más lejos del papel entero
            if r.any():
                u = (b - a) / np.linalg.norm(b - a)
                d = np.abs((L[:, 0] - a[0]) * u[1] - (L[:, 1] - a[1]) * u[0])
                t = (L[:, 0] - a[0]) * u[0] + (L[:, 1] - a[1]) * u[1]
                r &= ~((d < np.abs(L[:, 2] - w) * tn + e) & (t > -8) & (t < np.linalg.norm(b - a) + 8))
        return r
    B = []
    for f in F:
        O = np.array(f["outline"])
        W = T[f["id"]]
        Q = grid(f, max(2.5, math.sqrt(abs(fb._area(O))) / 22), 0.6)
        P = np.vstack([np.c_[Q, np.full(len(Q), w)] for w in np.linspace(f["w"][0] + 0.7, f["w"][1] - 0.7, 4)]) if len(Q) else np.zeros((0, 3))
        P = P[solid(f, P, 0.6)] if len(P) else P
        V = move(W, np.vstack([np.c_[O, np.full(len(O), w)] for w in f["w"]]))
        dv = abs(fb._area(O)) * (f["w"][1] - f["w"][0]) / max(4 * len(Q), 1)
        B.append((f, W, move(W, P), V.min(0), V.max(0), dv))
    best = (0.0, "", 0.0)
    for i, a in enumerate(B):
        for j, b in enumerate(B):
            if i == j or not len(a[2]) or (a[3] > b[4]).any() or (b[3] > a[4]).any():
                continue
            k = ((a[2] > b[3]) & (a[2] < b[4])).all(1)
            if k.any():
                L = (a[2][k] - b[1][:3, 3]) @ b[1][:3, :3]
                r = solid(b[0], L, 0.6)
                if r.any():
                    w = np.minimum(L[r, 2] - b[0]["w"][0], b[0]["w"][1] - L[r, 2]).max()
                    if w > best[2]:
                        best = (float(r.sum()) * a[5], f"{a[0]['id']} en {b[0]['id']}", float(w))
    return best


# ---------------------------------------------------------------- 2) la pieza montada
def skins(D):
    return {p["id"] for p in D["parts"] if any(h["kind"] == "bfold" for h in p["hinges"])}


def surface(p, X, t, trim=0.0):
    """Puntos de las caras de espuma de una copia doblada: [(cara, w, puntos locales, puntos en el avión)] (sin papel suelto, sin lo que quita un
    inglete y sin los `trim` mm de cada extremo a lo largo de la envergadura)."""
    out = []
    Y = np.abs(np.concatenate([move(X[f["id"]], np.c_[f["outline"], np.zeros(len(f["outline"]))])[:, 1] for f in p["facets"]]))
    for f in p["facets"]:
        if f["w"][1] - f["w"][0] < 0.5 and p["foam"]:        # (sólo papel; la espuma lijada en cuña llega a 0,8 mm)
            continue
        Q = np.vstack([grid(f, 18.0, 1.0), np.array(f["outline"])])
        if trim:
            y = np.abs(move(X[f["id"]], np.c_[Q, np.zeros(len(Q))])[:, 1])
            Q = Q[(y >= Y.min() + trim) & (y <= Y.max() - trim)]
        for w in f["w"]:
            q = Q
            for h in p["hinges"]:                            # lo que quita el inglete de un pliegue no es espuma
                if h["miter"] and w != h["w"] and f["id"] in (h["a"], h["b"]):
                    u = np.subtract(h["q"], h["p"]) / np.linalg.norm(np.subtract(h["q"], h["p"]))
                    q = q[np.abs((q[:, 0] - h["p"][0]) * u[1] - (q[:, 1] - h["p"][1]) * u[0]) > abs(w - h["w"]) * math.tan(math.radians(h["miter"])) - 0.05]
            for b in f.get("bevels", []):
                u = np.subtract(b["q"], b["p"]) / np.linalg.norm(np.subtract(b["q"], b["p"]))
                q = q[np.abs((q[:, 0] - b["p"][0]) * u[1] - (q[:, 1] - b["p"][1]) * u[0]) > (abs(w - b["w"]) if p["group"] == "wing" else 2 * D_T[0]) * math.tan(math.radians(b["deg"])) + 0.3]
            if len(q):
                L = np.c_[q, np.full(len(q), w)]
                out.append((f["id"], w, L, move(X[f["id"]], L)))
    return out


D_T = [5.0]


def order(name, D, pl):
    """8) El orden de armado de verdad: todo el avión unido, las varillas y el alambre mientras se llega a su sitio, y cada letra con su frase."""
    par = {c["id"]: (p, c) for p in D["parts"] for c in p["copies"]}
    S = {s["n"]: s for s in D["steps"]}
    # un solo grupo (menos las plantillas, lo que no es espuma y lo que va en el alambre del tren)
    up = {i: i for i, (p, c) in par.items() if p["foam"] and not p.get("aux") and p["group"] != "wheel" and not p["id"].startswith("spat")}

    def find(i):
        while up[i] != i:
            i = up[i]
        return i
    for j in D["joints"]:
        a, b = j["a"]["copy"], j["b"]["copy"]
        if a in up and b in up:
            up[find(a)] = find(b)
    if any(e["id"].startswith("x_boom") for e in D["extras"]):        # el soporte de la cola y la cuaderna van pegados al mismo tubo de carbono, que no es una pieza de espuma
        T = ([i for i in up if par[i][0]["id"] in ("tail_mount", "tail_riser")] or [i for i in up if par[i][0]["group"] == "htail"]) + [i for i in up if i.startswith(("former_", "side_"))][:1]
        for i in T[1:]:
            up[find(i)] = find(T[0])
    g = {}
    for i in up:
        g.setdefault(find(i), []).append(i)
    L = sorted(g.values(), key=len, reverse=True)
    check(len(L) <= 1, f"{name}: {len(L)} grupos sin unir: {[sorted(q)[:4] for q in L[1:4]]}")
    w = {}
    for j in D["joints"]:
        w.setdefault(j["what"], set()).add(j["letter"])
    for k, v in w.items():
        check(len(v) == 1, f"{name}: las letras {sorted(v)} dicen lo mismo: «{k}»")
    # cada varilla de la lista de compras tiene su dibujo, y el paso en que llega la nombra
    ids = [e["id"] for e in D["extras"]]
    RODS = {"unión del estabilizador": "x_tail_rod", "travesaño de la cola": "x_tail_bridge_rod", "flotadores de punta": "x_tipfloat_rod", "patas de los flotadores": "x_float_leg", "las aletas flotantes": "x_sponson_rod", "tornapuntas": "x_strut_rod", "montantes": "x_strut_", "cabaña": "x_cabane"}
    for q in pl["summary"]["buy"]:
        k = next((v for u, v in RODS.items() if f"para {u}" in q), None) or ("x_tail_stick" if "elevador" in q else "x_boom" if "de cola)" in q else None)
        if k is None and re.search(r"Ø[\d,.]+ mm", q) and re.search("brocheta|arilla|Tubo de carbono", q):
            k = "x_wing"
        check(k is None or any(i.startswith(k) for i in ids), f"{name}: «{q[:90]}» no sale en ningún paso")
    shut = {f: s["n"] for s in D["steps"] if s["title"].endswith("cierra la cara de arriba") for f in s["folds"] + [c.rsplit("_", 1)[0] for c in s["copies"]]}
    first = lambda *t: min([s["n"] for s in D["steps"] if s["title"].startswith(t)], default=99)
    for e in D["extras"]:
        s = S[e["step"]]
        if e["group"] == "rod" and not e["id"].startswith(("x_boom", "x_wire")):
            check(any(v in s["text"].lower() for v in ("varilla", "brocheta", "palito", "tubo de carbono", "el tubo de ø")), f"{name} paso {s['n']}: llega {e['id']} y el texto no lo dice")
        if e.get("whole"):                                       # dos cuerpos: los tubos entran con las dos mitades ya cerradas, justo antes de juntarlas
            check("tubo" in s["text"] and s.get("whole") and max(shut.values()) < e["step"] < first("Ala: une las dos mitades") and e["with"] in par, f"{name} {e['id']}: llega en el paso {e['step']}")
        elif e["id"].startswith("x_servo_"):                      # los servos del ala se meten por fuera, con el ala ya cerrada
            check(e["step"] > shut.get(par[e["with"]][0]["id"], 0) and "servos" in s["title"], f"{name} {e['id']}: llega en el paso {e['step']}")
        elif e.get("with"):
            p, c = par[e["with"]]
            check(c["step"] <= e["step"] <= shut.get(p["id"], 99), f"{name} {e['id']}: llega en el paso {e['step']}, su cara en el {c['step']} y se cierra en el {shut.get(p['id'])}")
        if e["id"].startswith("x_wire"):
            check("alambre" in s["text"] and ("átalo" in s["text"] or "ata" in s["text"]), f"{name} paso {s['n']}: llega el alambre del tren y el texto no dice que se ate")
            pl_ = [c for i, (p, c) in par.items() if p["id"].startswith("gear_plate") and ("_N" in p["id"]) == ("_N" in e["id"])]
            check(not pl_ or min(c["step"] for c in pl_) > first("Segundo lateral") or e["step"] < first("Segundo lateral", "Techo"), f"{name}: el alambre {e['id']} llega en el paso {e['step']}, con el fuselaje ya cerrado")
    if any(s["title"].startswith("Segundo lateral") for s in D["steps"]):
        check(first("Segundo lateral") < first("Servos y varillas") < first("Techo"), f"{name}: los servos y las varillas de mando no van antes del techo")
    for s in D["steps"]:
        check(not any(v in s["text"] for v in ("None", "  ", "..", "mata ")), f"{name} paso {s['n']}: texto raro: {s['text'][:120]}")


def against_model(name, raw, D, pl, X):
    """v3: cada copia contra las mallas de `model3d` (la unión de las capas y grupos de esa pieza en ese lado)."""
    D_T[0] = D["t"]
    M = {}
    for m in pl["model3d"]:
        if m["num"] is None:
            continue
        side = next((s for s in ("R", "L") if f"_{s}" in m["id"][len(m["part"]):]), "")
        V, I = np.array(m["mesh"]["v"], float).reshape(-1, 3), np.array(m["mesh"]["i"], int).reshape(-1, 3)
        for k in ((m["part"], side), (m["part"], "*")):
            q = M.setdefault(k, [np.zeros((0, 3)), np.zeros((0, 3), int)])
            q[1] = np.vstack([q[1], I + len(q[0])])
            q[0] = np.vstack([q[0], V])
    S = skins(D)
    spars = {p["id"] for p in D["parts"] if p["group"] == "spar"}
    keys = {p["id"] for p in D["parts"] if p["group"] == "key" and ("key_center" in p["id"] or "key_" in p["id"] and not p["id"].startswith(("side_", "floor_", "boom_")))}
    kink, fan = kinked(raw, pl), fanned(raw, pl)
    for p in D["parts"]:
        kind = "piel" if p["id"] in S or p["group"] == "wing" else "llave del ala" if p["id"] in keys else "pieza"
        sides = {}
        for c in p["copies"]:
            sides.setdefault(c["side"], []).append(c)
        for sd, C in sides.items():
            k = (p["id"], sd if sd else "*")
            if k not in M:
                check(p.get("aux") or not p["foam"] or p["id"] in ("strut_pad", "tail_gusset"), f"{name} {p['id']} {sd}: no está en model3d")
                continue
            V, I = M[k]
            if p["id"] in keys:                              # la llave es un rectángulo rígido y model3d la dibuja sesgada en un ala con flecha: lo que importa es que toque el intradós del ala
                w = next((q for q in ("wing2", "wing3") if p["id"].startswith(q)), "wing")
                for (i, s2), (V2, I2) in list(M.items()):
                    if s2 == k[1] and i.startswith(w) and (w != "wing" or not i.startswith(("wing2", "wing3"))):
                        V, I = np.vstack([V, V2]), np.vstack([I, I2 + len(V)])
            # model3d corta las láminas y los largueros con planos verticales y paralelos al fuselaje; la pieza de verdad sale a escuadra: con flecha o
            # diedro los extremos difieren en alto·tan y ancho/2·tan (de ahí el «lija los cantos» de los pasos). Ese trozo de los extremos no se compara.
            trim = 0.0
            if p["id"] in S | spars or kind == "piel" or p["group"] == "wing":
                u = X[C[0]["id"]][p["root"]][:3, 0]
                T = np.ptp(np.vstack([q[3] for q in surface(p, X[C[0]["id"]], D["t"])]) @ X[C[0]["id"]][p["root"]][:3, 2])
                trim = T * abs(u[2]) / max(abs(u[1]), 0.2) + (np.ptp(np.array([q for f in p["facets"] for q in f["outline"]])[:, 1]) / 2 * abs(u[0]) / max(abs(u[1]), 0.2) if p["id"] in spars else 0.0)
                trim = trim + 0.5 if trim > 0.3 else 0.0
            pts = {c["id"]: surface(p, X[c["id"]], D["t"], trim) for c in C}
            for c in C:
                big, wh = 0.0, ""
                for fid, w, L, P in pts[c["id"]]:
                    if kind == "llave del ala" and w > 0:    # la llave se compara por su cara pegada, donde el ala no se acaba antes
                        continue
                    d = tri_dist(P, V, I)
                    if kind == "piel" and d.max() > 2.5:     # model3d se come a veces la primera o la última estación del intradós (redondea a 4 decimales)
                        A = np.abs(np.vstack([q[3] for q in pts[c["id"]]])[:, 1])
                        m = (np.abs(P[:, 1]) > A.min() + 45) & (np.abs(P[:, 1]) < A.max() - 45)
                        if d[m].max(initial=0.0) <= (5.0 if p["id"] in kink else 2.5) and short(V, np.vstack([q[3] for q in pts[c["id"]]])):
                            stat("2 model3d sin una punta del intradós: láminas afectadas", 1, f"{name} {c['id']}")
                            d = d[m] if m.any() else np.zeros(1)
                            P = P[m] if m.any() else P[:1]
                    if d.max() > 1.0 and len(C) > 1:         # entre dos capas pegadas no hay cara de model3d: vale si toca la capa vecina
                        for o in C:
                            if o is c:
                                continue
                            for f in p["facets"]:
                                Y = (P - X[o["id"]][f["id"]][:3, 3]) @ X[o["id"]][f["id"]][:3, :3]
                                d[(np.minimum(np.abs(Y[:, 2] - f["w"][0]), np.abs(Y[:, 2] - f["w"][1])) < 0.3)] = 0.0
                    if kind == "llave del ala":
                        stat("2 llave del ala: mitad de su cara → model3d (mm)", np.median(d), f"{name} {c['id']}")
                        check(np.median(d) <= 1.0, f"{name} {c['id']} {fid}: la llave no sigue el intradós ({np.median(d):.2f} mm)")
                        continue
                    if len(d) and d.max() > big:
                        big, wh = float(d.max()), f"{fid} {np.round(P[int(d.argmax())], 1).tolist()}"
                if kind != "llave del ala":
                    kk = p["id"] in kink
                    tol = 5.0 if p["id"] in fan else 5.0 if kk else 3.0 if p["group"] == "float" else max(2.5, 0.5 * D["t"]) if kind == "piel" or p["id"] in spars else 1.5 if any(h["kind"] == "curve" for h in p["hinges"]) or p["id"].startswith(("gear_plate", "pylon_foot")) else 1.0       # (en una curva repartida en franjas la cara de dentro hace esquinas; una placa plana pegada al ala no sigue su torsión; model3d alarga las paredes del larguero hasta el intradós y dobla la normal en el rediente del flotador)
                    kind_ = "larguero" if p["id"] in spars else "flotador" if p["group"] == "float" else kind
                    stat(f"2 {kind_} doblada → model3d (mm)" + (" · delta: la esquina de atrás de la raíz se lija" if p["id"] in fan else " · tramo con quiebro de cuerda por dentro" if kk else ""), big, f"{name} {c['id']} {wh}")
                    check(big <= tol, f"{name} {c['id']}: se aparta {big:.2f} mm de model3d ({wh})")
            if kind == "llave del ala" or trim:
                continue
            P = np.vstack([q[3] for v in pts.values() for q in v])
            r = np.r_[V.min(0) - P.min(0), P.max(0) - V.max(0)]
            r2 = float(np.abs(r).max())
            if any(f.get("bevels") for f in p["facets"]) and p["group"] in ("htail", "wing"):      # (el bisel quita justo las esquinas de la caja)
                continue
            stat(f"2 caja envolvente de la {kind} (mm)", r2, f"{name} {k}")
            check(r2 <= (5.0 if kind == "piel" else 2.0), f"{name} {k}: la caja envolvente difiere {r2:.2f} mm")


def short(V, P):
    """¿A la malla le falta el intradós en un extremo? (el borde de fuga llega menos lejos en Y que el resto)"""
    y, q = np.abs(V[:, 1]), np.abs(P[:, 1])
    for e, f in ((y.min(), q.min()), (y.max(), q.max())):
        k = np.abs(q - f) < 6.0
        if k.sum() > 3 and np.ptp(V[np.abs(y - e) < 0.6][:, 0]) < 0.93 * np.ptp(P[k][:, 0]):
            return True
    return False


def kinked(raw, pl):
    """Láminas de un tramo por cuyo interior pasa un nodo de la planta (la cuerda hace codo): sus pliegues rectos no pueden seguirlo del todo."""
    import re
    d, _ = fb.design_and_foam(raw)
    S = ac.surfaces(d)
    out = set()
    for q in pl["parts"]:
        m = re.match(r"Tramo de (\d+) a (\d+) mm", q["where"])
        k = next((k for k in ("wing2", "wing3") if q["id"].startswith(k)), "wing")
        if m and k in S and any(int(m[1]) + 15 < n[0] < int(m[2]) - 15 for n in S[k].nodes[1:-1]):
            i = q["id"].rsplit("_", 1)[1]
            out |= {q["id"], q["id"].replace("wing_", "spar_") if k == "wing" else f"{k}_spar_{i}"} | {f"{k}_{c}_{i}" for c in ("step", "dbl", "top", "nose", "web", "rear", "low", "front")}
    return out


def fanned(raw, pl):
    """Láminas de un delta (la cuerda cambia más de 6 mm cada 10): el plano las desarrolla como un cilindro paralelo al borde de ataque y la superficie es
    un cono; al plegarlas, la esquina de atrás de la raíz se pasa unos milímetros del centro. Es del plano: se lija."""
    import re
    d, _ = fb.design_and_foam(raw)
    S, out = ac.surfaces(d), set()
    for q in pl["parts"]:
        m = re.match(r"Tramo de (\d+) a (\d+) mm", q["where"])
        k = next((k for k in ("wing2", "wing3") if q["id"].startswith(k)), "wing")
        if m and k in S and S[k].L and abs(S[k].chord(int(m[1]) / S[k].L) - S[k].chord(int(m[2]) / S[k].L)) > 0.6 * (int(m[2]) - int(m[1])) and "placa" not in q["name"] and "capa" not in q["name"]:
            out |= {q["id"]}
    return out


def against_plan(name, raw, D, X):
    """Clásicos y alas volantes: contra las fórmulas del diseño (sección plegada, planta y alto del fuselaje)."""
    d, foam = fb.design_and_foam(raw)
    t = foam["thickness"]
    wc = fb.WingCtx(d, foam)
    if foam.get("wing_tech"):                                # (igual que los planos)
        from mech3d import foam_wing
        foam = dict(foam, wing_method=foam_wing.setup_classic(wc, d, foam).foam["wing_method"])
    L = wc.L
    if foam["wing_method"] == "ft_fold":
        # la sección cambia de golpe en los extremos de un mando y en el hueco del motor: una malla por cada trozo, alargada 1,5 mm a cada lado (es lo
        # que se corre la estación de un punto por la torsión y el ancho de un corte), para no medir un canto contra el trozo de al lado
        J = sorted({0.0, L} | {float(v) for v in [*wc.extra_stations(), *(v for c in wc.ctrls for v in (c["sa"], c["sb"]))] if 1 < v < L - 1})
        VV, II, n0 = [], [], 0
        for u, v in zip(J[:-1], J[1:]):
            Y = np.linspace(u + 0.05, v - 0.05, max(3, int((v - u) / 20) + 2))
            G = []
            for y in Y:
                s = fb.fold_section(wc, y, 1.0)
                g = np.linspace(0, 1, 90) ** 1.4
                G.append([wc.S.place(y / L, np.c_[x, np.interp(x, s["g"], s[k])]) for x, k in ((g * s["x_te"], "up"), (g * s["x_be"], "zl"))])
            G = np.array(G)                                  # (estación, cara, punto, xyz)
            G = np.concatenate([G[:1] + (G[:1] - G[1:2]) * 1.5 / (Y[1] - Y[0]), G, G[-1:] + (G[-1:] - G[-2:-1]) * 1.5 / (Y[1] - Y[0])])
            n, m = len(G), G.shape[2]
            I = np.array([q for i in range(n - 1) for k in range(m - 1) for a in [i * m + k] for q in ((a, a + 1, a + m), (a + 1, a + m + 1, a + m))])
            for k in (0, 1):
                VV.append(G[:, k].reshape(-1, 3))
                II.append(I + n0)
                n0 += n * m
        VV, II = np.vstack(VV), np.vstack(II)
        for p in D["parts"]:
            if p["id"] not in skins(D):
                continue
            for c in p["copies"]:
                sg = np.array([1, -1 if c["side"] == "L" else 1, 1])
                P = np.vstack([move(X[c["id"]][f["id"]], np.c_[Q, np.zeros(len(Q))]) for f in p["facets"] if f["w"][1] > 1 for Q in [np.vstack([grid(f, 18.0, 1.0), f["outline"]])]]) * sg
                r = tri_dist(P, VV, II)
                stat("2 piel clásica: papel de fuera → sección plegada (mm)", r.max(), f"{name} {c['id']}")
                check(r.max() <= 2.5, f"{name} {c['id']}: la piel se aparta {r.max():.2f} mm de la sección ({np.round(P[int(r.argmax())], 1).tolist()})")
    if not wc.isfw and d["fuselage"]["on"]:
        F = ac.Fus(d["fuselage"], d["wing"])
        for p in D["parts"]:
            for c in p["copies"]:
                if p["id"].startswith("side_") and "key" not in p["id"]:
                    P = np.vstack([move(X[c["id"]][f["id"]], np.c_[f["outline"], np.zeros(len(f["outline"]))]) for f in p["facets"]])
                    r = np.abs(np.abs(P[:, 1]) - [F.ab(x)[0] for x in P[:, 0]]).max()
                    stat("2 costado clásico → planta del fuselaje (mm)", r, f"{name} {c['id']}")
                    check(r <= 1.0, f"{name} {c['id']}: el costado se aparta {r:.2f} mm de la planta")
                    check((np.sign(P[:, 1]) == (1 if c["side"] == "R" else -1)).all(), f"{name} {c['id']}: en el lado contrario")
                if p["id"].startswith("floor_") and "key" not in p["id"]:
                    P = np.vstack([move(X[c["id"]][f["id"]], np.c_[f["outline"], np.zeros(len(f["outline"]))]) for f in p["facets"]])
                    r = np.abs(P[:, 2] - [F.H / 2 - 2 * F.ab(x)[1] for x in P[:, 0]]).max()
                    stat("2 piso clásico → panza del fuselaje (mm)", r, f"{name} {c['id']}")
                    check(r <= 1.5, f"{name} {c['id']}: el piso se aparta {r:.2f} mm de la panza")


# ---------------------------------------------------------------- 7) espuma contra espuma: montado y al entrar
def cores(p, X, n=40):
    """Puntos del corazón de la espuma de una copia, en el avión."""
    F = [f for f in p["facets"] if f["w"][1] - f["w"][0] > 1]
    A = sum(area(f) for f in F) or 1.0
    P = [move(X[f["id"]], np.c_[Q, np.full(len(Q), np.mean(f["w"]))]) for f in F for Q in [grid(f, max(2.0, math.sqrt(A / n / 12)), 1.5)] if len(Q)]
    P = np.vstack(P) if P else np.zeros((0, 3))
    return P[np.random.default_rng(7).permutation(len(P))[:int(n * 1.5)]]     # (al azar: en una rejilla se cuela una pared de 5 mm entre dos filas)


def upper(p):
    """Caras del extradós de una lámina: todo lo que cuelga de la tira del borde de ataque."""
    S = {h["b"] for h in p["hinges"] if h["kind"] == "bfold"}
    for _ in p["hinges"]:
        S |= {h["b"] for h in p["hinges"] if h["a"] in S}
    return S


def crossing(name, D, X):
    """Ninguna pieza atraviesa a otra montada, ni al llegar por su `dir` (mirando sólo lo que ya está puesto en ese paso)."""
    par = {c["id"]: (p, c) for p in D["parts"] for c in p["copies"]}
    solid = {i for i, (p, c) in par.items() if p["foam"] and not p.get("aux")}
    close = {f: s["n"] for s in D["steps"] if not s["copies"] for f in s["folds"]}
    arr = {c: (s["n"], k) for s in D["steps"] for k, m in enumerate(s.get("moves", [])) for c in m["copies"]}
    adir = {c: np.array(m["dir"], float) for s in D["steps"] for m in s.get("moves", []) for c in m["copies"]}
    for i, (n, _) in arr.items():
        check(par[i][1]["step"] < n, f"{name} {i}: llega con su grupo antes de existir")
    B = {}
    for i in solid:
        p = par[i][0]
        up = upper(p)
        B[i] = []
        for f in p["facets"]:
            if f["w"][1] - f["w"][0] > 1:
                W = X[i][f["id"]]
                V = np.vstack([move(W, np.c_[f["outline"], np.full(len(f["outline"]), w)]) for w in f["w"]])
                B[i].append((f, W, V.min(0), V.max(0), f["id"] in up))

    def hits(P, j, e, opened=False):
        r = np.zeros(len(P), bool)
        for f, W, lo, hi, up in B[j]:
            k = np.where(((P > lo) & (P < hi)).all(1) & ~r)[0]
            if len(k) and not (opened and up):
                Y = (P[k] - W[:3, 3]) @ W[:3, :3]
                q = (Y[:, 2] > f["w"][0] + e) & (Y[:, 2] < f["w"][1] - e)
                if q.any():
                    q[q] = inside(Y[q, :2], f, e)
                    r[k[q]] = True
        return r
    for i in sorted(solid):
        p, c = par[i]
        P = cores(p, X[i])
        if not len(P):
            continue
        r = np.zeros(len(P), bool)
        who = []
        for j in solid - {i}:
            q = hits(P, j, 1.2)
            if q.any():
                who.append(j)
            r |= q
        # (los tacos de los montantes los coloca el plano donde a veces ya hay larguero o no hay hueco: el paso avisa de que ahí sobran)
        pad = p["id"] == "strut_pad" or bool(who) and all(w.startswith("strut_pad") for w in who)
        # (ala volante corta: el plano pone la cápsula de la batería y el soporte del motor en el mismo sitio; es del plano, no del doblado)
        # (la llave del piso cae a veces donde ya está la cuaderna: también es del plano, y el paso «Piso» dice que se recorte)
        # (igual la llave central con los costados: «Rebaja el hueco…»)
        said = lambda q: any(q in s["text"] for s in D["steps"])
        pair = lambda w, q, r: any(a.startswith(q) and r in b for a, b in ((p["id"], w), (w, p["id"])))
        key = bool(who) and all(pair(w, "floor_key", "former_") and said("Recorta la llave") or pair(w, "side_", "key_center") and said("Rebaja el hueco") for w in who)
        pod = "pod" in p["id"] and bool(who) and all("pod" in w for w in who)
        stat("7 espuma dentro de otra pieza, montado (parte)" + (" · tacos de montante" if pad else " · cápsula contra soporte del motor" if pod else " · llave contra cuaderna o costado (el paso lo avisa)" if key else ""), r.mean(), f"{name} {i} en {who}")
        check(pad or pod or key or r.mean() <= 0.3, f"{name} {i}: {100 * r.mean():.0f} % de su espuma está dentro de {who}")
        if "dir" not in c or any(h["kind"] == "bfold" for h in p["hinges"]):
            continue
        d = np.array(c["dir"], float)
        check(abs(np.linalg.norm(d) - 1) < 0.01, f"{name} {i}: `dir` no es unitario")
        g = arr.get(i)
        r, who = np.zeros(len(P), bool), []
        for j in solid - {i}:
            q, e = par[j]
            h = arr.get(j)
            if e["step"] >= c["step"] or q["group"] == "hatch" or (h if h and h[0] >= c["step"] else None) != (g if g and g[0] >= c["step"] else None):
                continue
            now = hits(P, j, min(1.0, 0.2 * D["t"]), close.get(q["id"], 0) >= c["step"])      # (lo que ya montado pisa a otra lo mira la prueba de arriba)
            for o in np.arange(3, 160, 2.0):                 # (desde 3 mm: una placa que se apoya en el piso ya se ha metido en él; paso menor que el grosor de una lámina)
                k = hits(P + d * o, j, min(1.0, 0.2 * D["t"]), close.get(q["id"], 0) >= c["step"])
                k &= ~now
                if k.any():
                    who.append(j)
                r |= k
        stat("7 pieza que atraviesa otra al entrar (parte)", r.mean(), f"{name} {i} por {np.round(d, 2).tolist()}: {sorted(set(who))}")
        pod = "pod" in p["id"] and bool(who) and all("pod" in w for w in who)      # (el mismo choque del plano que arriba)
        # (en un ala muy fina el taco de arriba y el de abajo ocupan el mismo sitio; es del plano, y el paso dice que ese taco sobra)
        pad = p["id"] == "strut_pad" and bool(who) and all(w.startswith("strut_pad") for w in who) and said("no hace falta: ya hay espuma maciza")
        check(pod or pad or r.mean() <= 0.3, f"{name} {i}: entra por {np.round(d, 2).tolist()} atravesando {sorted(set(who))} ({100 * r.mean():.0f} %)")
    for g in set(arr.values()):                              # subconjuntos que llegan enteros
        L = [i for i, h in arr.items() if h == g and i in solid]
        P = np.vstack([cores(par[i][0], X[i], 60) for i in L])
        ax = int(np.argmax(np.abs(adir[L[0]])))              # sólo cuenta la parte que pasa por el fuselaje: el resto del ala va por el aire
        F = np.vstack([np.array([q[2:4] for q in B[j]]).reshape(-1, 3) for j in solid - set(arr) if par[j][0]["group"] in ("fuselage", "former")] or [np.zeros((0, 3))])
        if len(F):
            k = np.delete((P > F.min(0)) & (P < F.max(0)), ax, 1).all(1)
            P = P[k] if k.sum() >= 5 else P
        r = np.zeros(len(P), bool)
        for j in solid - set(arr):
            if par[j][1]["step"] <= g[0] and par[j][0]["group"] != "hatch":
                for o in range(8, 160, 3):
                    r |= hits(P + adir[L[0]] * o, j, 1.0)
        v, who = r.mean(), "el avión"
        for j in solid - set(arr):                           # y al revés: ¿alguna pieza del fuselaje atraviesa el subconjunto?
            if par[j][1]["step"] <= g[0] and par[j][0]["group"] in ("fuselage", "former"):
                Q = cores(par[j][0], X[j], 40)
                r = np.zeros(len(Q), bool)
                for i in L:
                    for o in range(8, 160, 3):
                        r |= hits(Q - adir[L[0]] * o, i, 1.0)
                if len(Q) and r.mean() > v:
                    v, who = r.mean(), j
        stat("7 subconjunto que atraviesa el avión al llegar (parte)", v, f"{name} paso {g[0]}: {who}")
        check(v <= 0.3, f"{name} paso {g[0]}: el subconjunto entra atravesando {who} ({100 * v:.0f} %)")


def one(name, raw):
    fb.plans(raw)
    t0 = time.process_time()
    s = ff.fold_json(raw)
    dt = time.process_time() - t0
    t0 = time.time()
    check(ff.fold_json(raw) is s and time.time() - t0 < 0.05, f"{name}: la segunda vez no sale de la caché")
    D, pl = json.loads(s), json.loads(json.dumps(fb.plans(raw), default=float))
    z = len(gzip.compress(s.encode(), 6))
    stat("6 cálculo además de los planos (s de CPU)", dt, name)
    stat("6 JSON comprimido (KB)", z / 1024, name)
    lim = 3.0 if os.getloadavg()[0] < 0.7 * os.cpu_count() else 6.0      # (con la máquina llena el mismo cálculo gasta el doble de CPU)
    check(dt <= lim, f"{name}: tarda {dt:.1f} s")
    check(z <= 2 * 1024 * 1024, f"{name}: {z / 1e6:.1f} MB comprimido")
    check("debug" not in D, f"{name}: {D.get('debug')}")
    X = holds(name, D, pl)
    if len(X) == sum(len(p["copies"]) for p in D["parts"]):
        if "model3d" in pl:
            against_model(name, raw, D, pl, X)
        else:
            against_plan(name, raw, D, X)
        crossing(name, D, X)
        order(name, D, pl)
    return D


def run(cases, args):
    L = list(cases)
    if args and "/" in args[0] and args[0].replace("/", "").isdigit():
        i, n = map(int, args[0].split("/"))
        L = L[i - 1::n]
    elif args:
        L = [(n, r) for n, r in L if any(a in n for a in args)]
    for n, raw in L:
        k, t0 = len(FAILS), time.time()
        try:
            D = one(n, raw)
            print(f"{'bien' if len(FAILS) == k else 'MAL '} {n}: {sum(len(p['copies']) for p in D['parts'])} copias, {sum(len(p['hinges']) for p in D['parts'])} pliegues, {len(D['joints'])} uniones, {len(D['steps'])} pasos ({time.time() - t0:.1f} s)", flush=True)
        except Exception as e:
            import traceback
            check(False, f"{n}: {type(e).__name__}: {e} · {traceback.format_exc().splitlines()[-3].strip()}")


def mini():
    for f in sorted(glob.glob(os.path.join(HERE, "fold", "*.json"))):
        D = json.load(open(f))
        for p in D["parts"]:
            for h in p["hinges"]:
                h.setdefault("miter", 0)
        holds(os.path.basename(f), D)
        print("muestra", os.path.basename(f))


def mutants():
    """Estropea a propósito una respuesta buena: cada fallo tiene que saltar."""
    global FAILS
    raw = dict(types_cases())["trainer_low:def"]
    pl = json.loads(json.dumps(fb.plans(raw), default=float))
    good = json.loads(ff.fold_json(raw))
    part = lambda D, i: next(p for p in D["parts"] if p["id"] == i)

    def flip(D):
        for h in part(D, "spar_1")["hinges"]:
            h["angle"] *= -1

    def nomiter(D):
        for h in part(D, "spar_1")["hinges"]:
            h["miter"] = 0

    def le(D):
        h = next(h for h in part(D, "wing_1")["hinges"] if h["kind"] == "bfold")
        h["angle"] += 6

    def shift(D):
        part(D, "former_2")["copies"][0]["M"][3] += 3

    def swap(D):
        c = part(D, "side_1")["copies"]
        c[0]["sheet"], c[1]["sheet"] = c[1]["sheet"], c[0]["sheet"]

    def wside(D):
        for f in part(D, "spar_1")["facets"]:
            f["w"] = [-D["t"], 0]

    def drop(D):
        D["steps"][2]["copies"].pop()

    def cyc(D):
        h = part(D, "wing_1")["hinges"]
        h[-1]["a"], h[-1]["b"] = h[-1]["b"], h[-1]["a"]

    def stretch(D):
        part(D, "side_1")["facets"][0]["outline"][0][1] += 0.4

    def below(D):
        for c in part(D, "spar_1")["copies"]:
            c["dir"] = [0, 0, -1]

    def sunk(D):
        part(D, "key_center")["copies"][0]["M"][11] += 5

    def through(D):
        for s in D["steps"]:
            for m in s.get("moves", []):
                m["dir"] = [-v for v in m["dir"]]
    keep = FAILS
    for nm, fn in (("larguero que entra por debajo del ala", below), ("llave hundida 5 mm en el ala", sunk), ("ala que llega por el lado contrario", through), ("signo del pliegue al revés", flip), ("sin inglete", nomiter), ("6° de más en el borde de ataque", le), ("cuaderna corrida 3 mm", shift), ("espejo cambiado en la plancha", swap),
                   ("espuma al otro lado del papel", wside), ("una copia sin paso", drop), ("bisagra invertida", cyc), ("contorno estirado", stretch)):
        D = copy.deepcopy(good)
        fn(D)
        FAILS = []
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            X = holds("mutante", D, pl)
            if len(X) == sum(len(p["copies"]) for p in D["parts"]):
                against_model("mutante", raw, D, pl, X)
                crossing("mutante", D, X)
        n, ej = len(FAILS), (FAILS or ["-"])[0]
        FAILS = keep
        check(n > 0, f"mutante sin detectar: {nm}")
        print(f"mutante «{nm}»: {n} fallos · {ej[:150]}")


def same():
    """`/foam` no cambia por usar el taller: los mismos planos, byte a byte, antes y después de `fold()`."""
    L = [c for c in list(types_cases())[1::9]] + [c for c in list(classic_cases())[::9]]
    for n, raw in L:
        a = fb.plans_json(raw)
        ff.fold(raw)
        b = fb.plans_json(raw)
        fb._cache.clear()
        c = fb.plans_json(raw)
        check(a == b == c, f"{n}: los planos cambian después de fold()")
    print(len(L), "diseños")


def samples():
    import test_foam as T
    C = {"trainer_def": dict(types_cases())["trainer:def"], "biplane_def": dict(types_cases())["biplane:def"], "clasico_box": T.design("trainer", wing_method="ft_fold"),
         "clasico_pod": T.design("sport", wing_method="kfm2", fuselage_method="pod"), "ala_volante": T.design("fw09", wing_method="kfm2"),
         **{k: dict(new_wings())[n] for k, n in (("trainer_auto", "trainer:def/auto"), ("jet_edf_auto", "jet_edf:def/auto"), ("ala_volante_auto", "fw_zagi:def/auto"))}}
    for k, raw in C.items():
        p = os.path.join(HERE, "fold", k + ".json")
        open(p, "w").write(ff.fold_json(raw))
        print(p, os.path.getsize(p) // 1024, "KB")


def api(port):
    raw = dict(types_cases())["trainer:def"]

    def post(path, body, raw_=False):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", body if raw_ else json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as f:
                return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    a = post("/api/plane/foam", raw)[1]
    s, D = post("/api/plane/foam/fold", raw)
    check(s == 200 and D["version"] == 1 and D["hash"] == a["hash"], f"api: {s}")
    holds("api trainer:def", D, a)
    for bad in ({"wing": 3}, {"wing": {"airfoil": "no_existe_xyz"}}, {}):
        s, r = post("/api/plane/foam/fold", bad)
        s2, _ = post("/api/plane/foam", bad)
        check(s == s2 and s != 500, f"api con {bad}: {s} (los planos dan {s2}) {str(r)[:120]}")
        print("api", bad, s, str(r)[:110] if s != 200 else "")
    s, r = post("/api/plane/foam/fold", b"[1,2]", True)
    check(s in (400, 422), f"api con una lista: {s}")


if __name__ == "__main__":
    what, args, t0 = (sys.argv + ["types"])[1], sys.argv[2:], time.time()
    if what in ("types", "methods", "classic", "wings", "twin"):
        run({"twin": twin_cases, "wings": new_wings, "types": types_cases, "methods": methods_cases, "classic": classic_cases}[what](), args)
    elif what == "api":
        api(int(args[0]))
    else:
        {"mini": mini, "mutants": mutants, "same": same, "samples": samples}[what]()
    for k in sorted(STAT):
        print(f"   {k}: máx. {STAT[k][0]:.3f}   ({STAT[k][1]})")
    print(f"{NCHK[0]} comprobaciones, {len(FAILS)} fallos, {time.time() - t0:.0f} s")
    sys.exit(1 if FAILS else 0)
