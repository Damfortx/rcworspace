"""Cápsula (góndola) de batería del ala volante: formas, cortes con labio y tapa sin picos.

La llama aircraft_fw: `extra` (campos opcionales de pod), `k` (ancho relativo a lo largo; también da la forma de la bahía) y `build` (las piezas).
Las mismas cuentas están en app/static/plane/pod.js. Sin pod.shape la curva es la de siempre, pero con las facetas bastante finas para que no se
noten: antes eran 10 secciones y el morro salía a picos.
"""
import math

import numpy as np

from mech3d import aircraft as ac

# forma: (largo del morro, largo de la cola, ancho de la punta del morro, ancho de la punta de la cola), en fracción del largo / del ancho
SHAPES = {"drop": (0.35, 0.65, 0.06, 0.08), "canopy": (0.30, 0.55, 0.15, 0.10), "flat": (0.20, 0.25, 0.60, 0.60)}
TOP_AT = 0.35                    # cabina: dónde está el punto más alto
TIP_MM = 8.0                     # una punta más fina que esto no se imprime bien (y ahí dentro no cabría la pared de la bahía)
LIP, ROOT = 8.0, 6.0             # labio de los cortes: lo que entra en el trozo de detrás y lo que se agarra al de delante
SAG, KPTS = 0.08, 56             # separación máxima (mm) entre las facetas y la curva; puntos de la cúpula


def extra(P):
    """Campos nuevos de pod; {} si no hay forma elegida (así un diseño de antes queda exactamente igual)."""
    P = P if isinstance(P, dict) else {}
    s = P.get("shape")
    if not isinstance(s, str) or s not in SHAPES:
        return {}
    n, t, a, b = SHAPES[s]
    n = round(ac._f(P.get("nose", n), n, 0.15, 0.5), 4)
    return {"shape": s, "nose": n, "tail": round(min(ac._f(P.get("tail", t), t, 0.2, 0.65), 1 - n), 4),
            "nose_k": round(ac._f(P.get("nose_k", a), a, 0.06, 0.9), 4), "tail_k": round(ac._f(P.get("tail_k", b), b, 0.06, 0.9), 4)}


def _curve(P, u, n, t):
    a, b = P["nose_k"], P["tail_k"]
    if u < n:
        q = u / n
        return a + (1 - a) * (math.sin(math.pi / 2 * q) if P["shape"] == "flat" else math.sqrt(max(0.0, 1 - (1 - q) ** 2)))
    if u <= 1 - t:
        return 1.0
    q = (u - 1 + t) / t
    return b + (1 - b) * math.cos(math.pi / 2 * q) if P["shape"] == "flat" else 1 - (1 - b) * (1 - math.cos(math.pi * q)) / 2


def k(P, u):
    """Ancho relativo (0–1) en u = fracción del largo."""
    u = min(max(u, 0.0), 1.0)
    if P.get("shape"):
        return max(_curve(P, u, P["nose"], P["tail"]), min(1.0, TIP_MM / P["width"]))
    if u < 0.25:
        return 0.3 + 0.7 * math.sin(math.pi / 2 * u / 0.25)
    if u <= 0.75:
        return 1.0
    return 1 - 0.5 * (u - 0.75) / 0.25


def kh(P, u):
    """Alto relativo: como el ancho, salvo la cabina, que sube hasta TOP_AT y desde ahí cae hacia la cola."""
    if P.get("shape") != "canopy":
        return k(P, u)
    return max(_curve(P, min(max(u, 0.0), 1.0), TOP_AT, 1 - TOP_AT), min(1.0, 0.5 * TIP_MM / P["height"]))


def kinks(P):
    """u donde cambia la curva: ahí hay siempre una sección."""
    if not P.get("shape"):
        return [0.25, 0.75]
    return sorted({P["nose"], round(1 - P["tail"], 6)} | ({TOP_AT} if P["shape"] == "canopy" else set()))


def _half(P, X):
    """(semiancho, alto) por fuera en cada X."""
    u = (np.asarray(X, float) - P["x"]) / P["length"]
    return np.array([k(P, v) for v in u]) * P["width"] / 2, np.array([kh(P, v) for v in u]) * P["height"]


def _inset(P, X, off):
    """(semiancho, altura del techo sobre el fondo) de la superficie que va `off` mm por dentro, medidos perpendicular a la piel: con la resta
    de siempre (el mismo desvío en todas partes) la pared se afinaba donde el morro se cierra deprisa."""
    X = np.asarray(X, float)
    if off <= 0:
        return _half(P, X)
    t = off * np.sin(np.linspace(-np.pi / 2, np.pi / 2, 25))
    a, h = _half(P, np.clip(X[:, None] + t[None], P["x"], P["x"] + P["length"]).ravel())
    d = np.sqrt(np.maximum(off * off - t * t, 0))[None]
    return (a.reshape(len(X), -1) - d).min(1), (h.reshape(len(X), -1) - d).min(1)


def stations(P):
    """X de las secciones: las justas para que la faceta no se separe más de SAG de la curva."""
    x0, L = P["x"], P["length"]
    X = np.unique(np.r_[np.arange(0, L, 0.5), L, [u * L for u in kinks(P)]]) + x0
    a, h = _half(P, X)
    must = [int(np.argmin(abs(X - x0 - u * L))) for u in kinks(P) + [1.0]]
    out, i = [0], 0
    while i < len(X) - 1:
        end = next(m for m in must if m > i)
        j = i + 1
        while j < end:
            s = (X[i:j + 2] - X[i]) / (X[j + 1] - X[i])
            if max(np.abs(q[i:j + 2] - q[i] - (q[j + 1] - q[i]) * s).max() for q in (a, h)) > SAG:
                break
            j += 1
        i = j
        out.append(i)
    return [round(float(v), 4) for v in X[out]]


def _phis(P):
    """Ángulos de la cúpula repartidos entre largo de arco y giro: ni picos en las esquinas ni facetas de más en lo plano."""
    n = 2 + 8 * (1 - P["round"])
    p = np.linspace(0, np.pi, 4001)
    c, s = np.cos(p), np.sin(p)
    y, z = P["width"] / 2 * np.sign(c) * np.abs(c) ** (2 / n), P["height"] * np.abs(s) ** (2 / n)
    ds = np.hypot(np.diff(y), np.diff(z))
    g = np.unwrap(np.arctan2(np.diff(z), np.diff(y)))
    w = np.r_[0, np.cumsum(ds / ds.sum())] + np.r_[0, 0, np.cumsum(np.abs(np.diff(g)))] / max(np.abs(np.diff(g)).sum(), 1e-9)
    q = np.interp(np.linspace(0, w[-1], KPTS), w, p)
    q = (q + np.pi - q[::-1]) / 2                               # simétrico
    return q


def loft(P, zb, off=0.0, x0=None, x1=None, st=None, ph=None):
    """Sólido de la cápsula metido `off` mm hacia dentro, de x0 a x1."""
    lo, hi = P["x"] + off, P["x"] + P["length"] - off
    x0, x1 = max(lo, lo if x0 is None else x0), min(hi, hi if x1 is None else x1)
    X = [x0] + [x for x in st or stations(P) if x0 + 0.15 < x < x1 - 0.15] + [x1]
    a, h = _inset(P, X, off)
    ph = _phis(P) if ph is None else ph
    n = 2 + 8 * (1 - P["round"])
    c, s = np.cos(ph), np.abs(np.sin(ph))
    y, z = np.sign(c) * np.abs(c) ** (2 / n), s ** (2 / n)
    z[0] = z[-1] = 0.0
    return ac._loft([np.c_[np.full(len(y), xx), max(aa, 0.4) * y, zb + off + max(hh - off, 0.4) * z] for xx, aa, hh in zip(X, a, h)])


def picks(P):
    """u de unas pocas secciones, para el modelo del simulador."""
    return sorted({0.0, 0.01, 0.04, 0.1, 0.18, 0.7, 0.85, 1.0, *kinks(P), *(1 - P["tail"] * v for v in (0.3, 0.6))})


def section(P, X, zb, K):
    """Cúpula en X: K puntos (X, y, z) de un lado al otro."""
    n, ph = 2 + 8 * (1 - P["round"]), np.linspace(0, np.pi, K)
    a, h = _half(P, [X])
    c, s = np.cos(ph), np.abs(np.sin(ph))
    return np.c_[np.full(K, X), a[0] * np.sign(c) * np.abs(c) ** (2 / n), zb + h[0] * s ** (2 / n)]


def bat_room(d):
    """mm seguidos donde cabe la batería a lo ancho y a lo alto (su grosor se saca del peso y el largo: unos 2 g/cm³, 1,35 veces más ancha que alta)."""
    P, m = d["pod"], d["mass"]
    bw = math.sqrt(1.35 * m["battery_g"] / (0.002 * max(m["battery_len"], 5)))
    best = run = 0.0
    N = 400
    for i in range(N):
        u = (i + 0.5) / N
        ok = k(P, u) * P["width"] - 2 * P["wall"] >= bw + 4 and kh(P, u) * P["height"] - P["wall"] >= bw / 1.35 + 1
        run = run + P["length"] / N if ok else 0.0
        best = max(best, run)
    return best


def names(n):
    return ["Cápsula de batería"] if n == 1 else [f"Cápsula de batería {i + 1}" + (" (delante)" if i == 0 else " (detrás)" if i == n - 1 else "") for i in range(n)]


def build(d, surf, warns):
    """[(piezas)] de la cápsula, partida en cuts.pod. Los avisos se añaden a warns."""
    from mech3d import aircraft_body as body, aircraft_fw as fw
    P, w, clear = d["pod"], d["wing"], d["print"]["clear"]
    zb, wall = fw.pod_zb(d), P["wall"]
    z_low = w["z"] + fw.zl_min(w["airfoil"]) * w["root_chord"]
    X0, X1 = P["x"], P["x"] + P["length"]
    if zb < z_low - 0.01:
        warns.append("La cápsula sobresale por debajo del ala: súbela (altura Z) para que el fondo quede dentro.")
    if X1 <= w["x"] or X0 >= w["x"] + w["root_chord"]:
        warns.append("La cápsula no toca el ala: muévela (X) para que quede sobre el centro del ala.")
    if P.get("shape"):
        room, need = bat_room(d), d["mass"]["battery_len"]
        if room < need - 0.5:
            warns.append(f"Con esta forma, la batería tiene {room:.0f} mm de sitio y mide {need:.0f}: haz la cápsula más larga, más ancha o más alta.")
    st, ph = stations(P), _phis(P)
    ext = min(surf.L - 1, P["width"] / 2 + 8)
    xle = min(surf.xle(s / surf.L) for s in np.linspace(0, ext, 5))
    wing = [fw.wing_grown(surf, ext, clear), ac._box((xle - clear, -ac.BIG, -ac.BIG), (ac.BIG, ac.BIG, float(surf.place(0.0, [[0.0, 0.0]])[0][2])))]
    lid = body.cut(loft(P, zb, st=st, ph=ph), [loft(P, zb, wall, st=st, ph=ph)] + wing)
    xs = [X0] + list(d["cuts"]["pod"]) + [X1]
    n, out = len(xs) - 1, []
    nm, tl = names(n), max(1.0, wall)
    for i in range(n):
        a, b = xs[i], xs[i + 1]
        sh = lid if n == 1 else body.common(lid, ac._box((a if i else a - 5, -ac.BIG, -ac.BIG), (b if i < n - 1 else b + 5, ac.BIG, ac.BIG)))
        jn = []
        if i < n - 1:                                           # labio por dentro: entra en el trozo de detrás y los deja alineados
            e = min(LIP, 0.5 * (xs[i + 2] - b))
            r = min(ROOT, 0.5 * (b - a))
            ring = body.fuse(loft(P, zb, wall + clear, b - r, b + e, st, ph), [loft(P, zb, 0.5 * wall, b - r, b, st, ph)])
            sh = body.fuse(sh, [body.cut(ring, [loft(P, zb, wall + clear + tl, b - r - 1, b + e + 1, st, ph)] + wing)])
            jn.append({"with_id": f"pod_{i + 2}", "kind": "labio (macho)", "at": f"X = {b:.0f} mm", "len": round(e, 1), "clear": clear})
        if i:
            jn.append({"with_id": f"pod_{i}", "kind": "labio (hembra)", "at": f"X = {a:.0f} mm", "len": round(min(LIP, 0.5 * (b - a)), 1), "clear": clear})
        bases = ([(-1, 0, 0)] if i else []) + [(0, 0, -1)]      # los de detrás, de pie sobre su corte: sin soportes
        more = {"joints": jn, "notes": ["Pega los trozos por el labio, con la tapa puesta en el ala para que queden en línea."]} if n > 1 else {}
        if n > 1 and i:
            more["orient_text"] = "De pie sobre la cara del corte delantero (sin soportes)"
        out.append(ac._piece(f"pod_{i + 1}", nm[i], "pod", sh, bases, (20 * i, 0, 120), solid_mode=False, fallback=True, **more))
    return out, zb
