"""Contornos de los planos de foamboard: cada pieza es una línea cerrada simple, sin lazos, sin picos y sin tocarse a sí misma.
Uso: python docs/avion/tests/test_contornos.py [i/n] [--solo avión,avión] [--volcar archivo.json] [--comparar archivo.json] [--raiz carpeta]
Los 37 aviones en tres tamaños con todas las maneras de hacer el ala (las siete técnicas, la automática y placa plana), 3, 5 y 6 mm, cuerpo de caja y de
góndola, larguero de espuma, carbono y brocheta. PDF, SVG, DXF, trazado, armado y láser salen de estas mismas piezas.
--giro 1, 2 o 3 cambia qué grosor, cuerpo y larguero le toca a cada avión.
Sin repartir las piezas en planchas (es lo que más tarda y no cambia ninguna forma); con --planchas, el plano entero.
--volcar guarda la huella de cada plano y --comparar dice cuáles han cambiado (para ver que un arreglo sólo toca lo que estaba mal)."""
import glob
import hashlib
import json
import os
import sys
import time

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
a = sys.argv[1:]
opt = lambda k, z=None: a[a.index(k) + 1] if k in a else z
ROOT = os.path.abspath(opt("--raiz", os.path.join(HERE, "..", "..", "..")))
sys.path.insert(0, ROOT)
from mech3d import foamboard as fb  # noqa: E402

TECH = ("auto", "ft_fold", "kfm2", "flat", "skin", "shells", "reflex", "solid", "kfm")
NEAR = 0.02                                     # mm: dos trozos no vecinos más juntos que esto se tocan
SPIKE = float(opt("--pico", 5.0))                                    # grados: un ángulo por dentro o por fuera más cerrado que esto es un pico
THIN = 0.6                                      # mm: una tira o una rendija más estrecha que esto no se puede cortar


def crossings(A):
    """[(i, j)] lados no vecinos que se cortan o se tocan (a menos de NEAR)."""
    B, n = np.roll(A, -1, 0), len(A)
    i, j = np.triu_indices(n, 2)
    k = ~((i == 0) & (j == n - 1))
    i, j = i[k], j[k]
    lo, hi = np.minimum(A, B) - NEAR, np.maximum(A, B) + NEAR
    k = (lo[i] <= hi[j]).all(1) & (lo[j] <= hi[i]).all(1)
    i, j = i[k], j[k]
    if not len(i):
        return [], []
    c = lambda O, U, V: (U[:, 0] - O[:, 0]) * (V[:, 1] - O[:, 1]) - (U[:, 1] - O[:, 1]) * (V[:, 0] - O[:, 0])
    x = (c(A[i], B[i], A[j]) * c(A[i], B[i], B[j]) < 0) & (c(A[j], B[j], A[i]) * c(A[j], B[j], B[i]) < 0)

    def pd(P, U, V):
        d = V - U
        s = np.clip(((P - U) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
        return np.hypot(*(P - U - s[:, None] * d).T)
    t = np.min([pd(A[i], A[j], B[j]), pd(B[i], A[j], B[j]), pd(A[j], A[i], B[i]), pd(B[j], A[i], B[i])], axis=0) < NEAR
    return list(zip(i[x], j[x])), list(zip(i[t & ~x], j[t & ~x]))


def thin(A, tol=0.3):
    """Sin los puntos a menos de tol del anterior: así un pico con la punta roma también se ve."""
    out = [A[0]]
    for p in A[1:]:
        if np.hypot(*(p - out[-1])) > tol:
            out.append(p)
    return np.array(out[:-1] if len(out) > 3 and np.hypot(*(out[-1] - out[0])) <= tol else out)


def faults(pts):
    A = np.asarray(pts, float)
    A = A[np.hypot(*(A - np.roll(A, 1, 0)).T) > 1e-6]
    if len(A) < 3:
        return ["sin área"]
    out = []
    x, t = crossings(A)
    d = np.hypot(*(np.roll(A, -1, 0) - A).T)
    s, tot = np.r_[0, np.cumsum(d)], d.sum()                 # (dos puntos seguidos casi iguales no son un contorno que se toca)
    t = [(i, j) for i, j in t if min(s[j] - s[i + 1], s[i] + tot - s[j + 1]) > 0.5]
    if x:
        out.append(f"se cruza en {A[x[0][0]].round(1).tolist()} ({len(x)})")
    if t:
        out.append(f"se toca en {A[t[0][0]].round(1).tolist()}/{A[t[0][1]].round(1).tolist()} ({len(t)})")
    A = thin(A)
    u, v = np.roll(A, 1, 0) - A, np.roll(A, -1, 0) - A
    lu, lv = np.hypot(*u.T), np.hypot(*v.T)
    g = np.degrees(np.arccos(np.clip((u * v).sum(1) / (lu * lv), -1, 1)))
    s = np.flatnonzero((g < SPIKE) & (np.minimum(lu, lv) > 0.3))
    if len(s):
        out.append(f"pico de {g[s[0]]:.1f}° en {A[s[0]].round(1).tolist()} ({len(s)})")
    # tiras o rendijas finísimas: dos trozos lejanos por el contorno y a menos de THIN en línea recta (o cuñas de menos de SPIKE)
    d = np.hypot(*(np.roll(A, -1, 0) - A).T)
    n = np.maximum(1, np.ceil(d / 0.4).astype(int))
    W = np.vstack([a_ + (b_ - a_) * (np.arange(m) / m)[:, None] for a_, b_, m in zip(A, np.roll(A, -1, 0), n)])
    s = np.concatenate([q + e * np.arange(m) / m for q, e, m in zip(np.r_[0, np.cumsum(d)[:-1]], d, n)])
    q = cKDTree(W).query_pairs(THIN, output_type="ndarray")
    if len(q):
        c = np.abs(s[q[:, 0]] - s[q[:, 1]])
        c = np.minimum(c, d.sum() - c)
        k = c > np.maximum(3.0, np.hypot(*(W[q[:, 0]] - W[q[:, 1]]).T) / np.sin(np.radians(SPIKE / 2)))
        if k.any():
            out.append(f"lámina en {W[q[k][0, 0]].round(1).tolist()} ({int(k.sum())})")
    return out


def inside(O, H):
    """¿Cae el agujero entero (vértices y puntos cada 0,5 mm) dentro del contorno?"""
    H = np.asarray(H, float)
    H = np.vstack([p + (q - p) * np.linspace(0, 1, int(np.hypot(*(q - p)) / 0.5) + 2)[:-1, None] for p, q in zip(H, np.roll(H, -1, 0))])
    A, B = O[:, None], np.roll(O, -1, 0)[:, None]
    up = (A[..., 1] > H[:, 1]) != (B[..., 1] > H[:, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        x = A[..., 0] + (H[:, 1] - A[..., 1]) * (B[..., 0] - A[..., 0]) / (B[..., 1] - A[..., 1])
    return bool(((up & (H[:, 0] < x)).sum(0) % 2 == 1).all())


def plane(D, k, wm, t, fus, spar):
    return dict(D["designs"][k], build={"method": "foamboard"}, foam={"wing_method": wm, "thickness": t, "paper": True, "spar": spar, "fuselage_method": fus})


class Listo(Exception):
    pass


def parts(raw):
    """Las piezas acabadas, con sus trazos."""
    if "--planchas" in a:
        return fb.plans(raw)["parts"]
    try:
        fb.plans(raw)
    except Listo as e:
        return [{"id": p.id, "num": p.num, "name": p.name, "qty": p.qty, "where": p.where, "how": p.how, "glue": round(p.glue_mm, 3), "paths": p.paths} for p in e.args[0]]


def cases(turn=int(opt("--giro", "0"))):
    for n, f in enumerate(sorted(glob.glob(os.path.join(HERE, "designs", "*.json")))):
        D = json.load(open(f, encoding="utf-8"))
        for b, k in enumerate(("min", "def", "max")):
            for c, wm in enumerate(TECH):
                yield os.path.basename(f)[:-5], D, k, wm, (5, 5, 3, 6)[(n + b + c + turn) % 4], ("box", "pod")[(n + c + turn) % 3 == 2], ("foam_box", "carbon", "skewer")[(b + c + turn // 2) % 3]


if __name__ == "__main__":
    i, n = map(int, next((q for q in a if q.replace("/", "").isdigit() and "/" in q), "0/1").split("/"))
    solo = opt("--solo", "").split(",") if "--solo" in a else None
    L = [q for q in cases() if not solo or q[0] in solo][i::n]
    ok = bad = 0
    seen, prints, t0 = {}, {}, time.time()
    if "--planchas" not in a:
        def layout(ps, *_):
            raise Listo(ps)
        fb.layout = layout
    for name, D, k, wm, t, fus, spar in L:
        key = f"{name} {k} {wm} {t} mm {fus} {spar}"
        try:
            ps = parts(plane(D, k, wm, t, fus, spar))
        except Exception as e:                      # noqa: BLE001
            bad += 1
            print("  ✗", key, type(e).__name__, e, flush=True)
            continue
        prints[key] = {q["id"] + f"#{q['num']}": hashlib.sha1(json.dumps(q, sort_keys=True).encode()).hexdigest()[:12] for q in ps}
        for p in ps:
            cut = [q for q in p["paths"] if q["type"] == "cut" and q["closed"]]
            f = [("contorno" if m == 0 else "agujero", w) for m, q in enumerate(cut) for w in faults(q["pts"])]
            O_ = [np.asarray(q["pts"], float) for q in cut if not q.get("hole")]
            f += [("agujero", f"se sale en {np.mean(q['pts'], 0).round(1).tolist()}") for q in cut if q.get("hole") and not any(inside(o, q["pts"]) for o in O_)]
            M_ = [np.mean(q["pts"], 0) for q in cut if q.get("hole")]
            f += [("agujero", f"repetido en {m.round(1).tolist()}") for i_, m in enumerate(M_) if any(np.hypot(*(m - w)) < 0.05 for w in M_[:i_])]
            ok, bad = ok + (not f), bad + bool(f)
            for what, w in f:
                seen.setdefault((name, p["id"], what, w.split(" en ")[0].split(" de ")[0]), []).append(f"{k} {wm} {t} {fus}: {w}")
    for q, v in sorted(seen.items()):
        print("  ✗", *q, f"×{len(v)}:", v[0], flush=True)
    if "--volcar" in a:
        json.dump(prints, open(opt("--volcar"), "w"))
    if "--comparar" in a:
        W, ch = json.load(open(opt("--comparar"))), 0
        for q, v in prints.items():
            w = W.get(q)
            if w != v:
                ch += 1
                print("  ≠", q, sorted(z for z in {*(w or {}), *v} if (w or {}).get(z) != v.get(z)))
        print(f"{ch} planos distintos de {len(prints)}")
    print(f"{len(L)} planos en {time.time() - t0:.0f} s: {ok} piezas bien, {bad} mal")
    sys.exit(bool(bad))
