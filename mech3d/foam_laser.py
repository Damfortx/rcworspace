"""FOAMBOARD para cortadora láser: SVG y DXF listos para cortar, prueba y ZIP. Hermano de balsa_laser.py (de ahí salen la letra de una línea y el corrido de contornos).

Sale de los mismos planos que enseña la página (foamboard.plans). Sólo se mira el TIPO de cada trazo y su geometría, nunca el nombre de la pieza: si cambian los alerones,
esto sigue valiendo. Capas, en orden de trabajo:
  MARK     grabar flojo: números, dónde va otra pieza, qué se quita
  PAPER    corta sólo el papel de arriba (zonas que se pelan para curvar)
  HALF     corta el papel de arriba y la espuma, SIN tocar el papel de abajo (pliegues, bisagras, tiras)
  CUT_IN   corte completo por dentro · CUT_OUT  corte completo por fuera
El láser corta recto. Lo que pide una diagonal (bisagras, esquinas de 90° de las cajas) va a mano, con la línea ya a medio corte; o, si se pide (`bevel: channel`), como canal:
dos medios cortes y se quita la espuma de en medio. En una esquina de 90° el canal mide un grosor y va en una sola de las dos caras: la otra se apoya a tope, sin biselar nada.
Lo que se lija en cuña sólo se graba, con una palabra al lado. Lo que no es de espuma (parabrisas, tubo de escape) no va en estos archivos.
Antes de entregar se vuelve a leer cada archivo y se comprueba (`check`): si algo falla, error claro y no se entrega nada. Sólo numpy; ezdxf, al pedir DXF.
"""
import csv
import hashlib
import io
import json
import math
import os
import re
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from mech3d import balsa_geo as geo, balsa_laser as bl, foamboard as fb, i18n
from mech3d.i18n import T

with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "static", "plane", "data", "foam_laser.json"), encoding="utf-8") as _f:
    DATA = json.load(_f)

OPS = [("MARK", "#000000", 7), ("PAPER", "#FF00FF", 6), ("HALF", "#00E000", 3), ("CUT_IN", "#0000FF", 5), ("CUT_OUT", "#FF0000", 1)]
LADDER = [("H1", "#FF8000", 30), ("H2", "#D0D000", 2), ("H3", "#00E0E0", 4), ("H4", "#00A0FF", 140), ("H5", "#A000A0", 212), ("H6", "#A00000", 14)]      # la escalera de la prueba
TEST_OPS = OPS[:1] + LADDER + OPS[3:]
HUE = {"MARK": "negro", "H1": "naranja", "H2": "amarillo", "H3": "turquesa", "H4": "celeste", "H5": "morado", "H6": "granate", "CUT_IN": "azul", "CUT_OUT": "rojo"}
COUPON = (160.0, 95.0)
NEAR, LEAST, SHEET_GAP = 0.3, 1.5, 1.5           # mm: una línea a menos de NEAR de un corte, a lo largo de más de LEAST, es la misma línea; hueco mínimo entre piezas
PLAIN = {"type", "pts", "closed", "hole", "arrow", "label", "what", "name", "text", "size", "angle", "role", "r", "lc", "window", "rod"}
FRONT = {None, "", "front", "in", "inside", "dentro", "arriba", "top", "up"}
NAMES = {"es": {"sheets": "planchas", "test": "prueba", "look": "solo_para_mirar", "sheet": "plancha", "over": "no_cabe", "readme": "LEEME_PRIMERO.txt", "list": "lista_de_piezas.csv", "paper": "plantillas_a_mano.pdf",
                "sand": "LIJA", "hinge": "BISAGRA", "miter": "BISEL", "low": "ABAJO", "up": "ARRIBA"},
         "en": {"sheets": "sheets", "test": "test", "look": "just_to_look_at", "sheet": "sheet", "over": "does_not_fit", "readme": "README_FIRST.txt", "list": "parts_list.csv", "paper": "templates_by_hand.pdf",
                "sand": "SAND", "hinge": "HINGE", "miter": "BEVEL", "low": "BOTTOM", "up": "TOP"}}
WORDS = [("lija", "sand"), ("canto", "miter"), ("bisagra", "hinge"), ("ABAJO —", "low"), ("ARRIBA —", "up")]      # letreros del plano que se graban, en una palabra
FILM = {"windscreen", "duct_sheet"}              # piezas de acetato o cartulina: nunca van a la láser (una lámina transparente puede ser PVC)
BACK = {"abajo", "back", "under", "bottom", "outside", "fuera", "otra", "down"}


# ------------------------------------------------------------------------------------------------------------ máquina, plancha y ajustes
def tile(board, bed):
    """((ancho, largo) del trozo de plancha que se mete en la máquina, cuántos salen de una plancha). Grande, para partir menos piezas, pero sin tirar media plancha.
    (La misma cuenta que laserfoam.js, tile(); docs/avion/tests/test_foam_laser.py las compara.)"""
    best = None
    for w, h in ((board[0], board[1]), (board[1], board[0])):
        for nx in range(1, 13):
            for ny in range(1, 13):
                a, b = math.floor(min(w / nx, bed[0]) + 1e-6), math.floor(min(h / ny, bed[1]) + 1e-6)
                q = (a * b * a * b * nx * ny, a)                 # tamaño del trozo × lo que se aprovecha; a igualdad, tumbado
                if best is None or q > best[0]:
                    best = (q, (a, b), nx * ny)
    return best[1], best[2]


class LaserError(ValueError):
    """Algo que la persona puede arreglar (otra máquina, otro avión, otra espuma): el mensaje se le enseña tal cual."""


def _pair(v, d, lim):
    ok = isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) and math.isfinite(x) for x in v)
    return [float(min(max(x, lim[0]), lim[1])) for x in (v if ok else d)]


def params(raw):
    """Lo que hace falta para escribir los archivos, de raw["foam"]["laser"] = {machine, bed, board, kerf, coupon: [letra, fila], bevel: hand|channel}."""
    F = raw.get("foam") if isinstance(raw.get("foam"), dict) else {}
    q = F.get("laser") if isinstance(F.get("laser"), dict) else {}
    m = next((m for m in DATA["machines"] if m["id"] == q.get("machine")), None) or next(m for m in DATA["machines"] if m["id"] == DATA["default"])
    base = fb.foam_params(raw)
    t, C = base["thickness"], DATA["coupon"]
    num = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    k, fit, tested = num(q.get("kerf")), 0.0, False
    k = m["kerf"] if k is None else min(max(k, DATA["kerf"][0]), DATA["kerf"][1])
    c = q.get("coupon")
    if m["kind"] == "service":
        k = 0.0                                                  # ellos compensan: si se hiciera dos veces, las piezas saldrían grandes
    elif isinstance(c, (list, tuple)) and len(c) == 2 and str(c[0]) in list(C["letters"]) and num(c[1]) is not None and C["row_min"] <= c[1] <= C["row"]:
        k = (C["row"] - float(c[1])) / C["count"]
        fit = k + (C["letters"].index(c[0]) - len(C["letters"]) // 2) * C["step"]      # ranura que de verdad entró justa, menos el grosor del plano
        tested = True
    bed = _pair(m["bed"] or q.get("bed"), [600, 400], DATA["bed"])
    board = _pair(q.get("board"), base["sheet"], (150, 3000))
    return {"machine": m["id"], "name": m["name"], "kind": m["kind"], "bed": bed, "board": board, "kerf": round(k, 3), "fit": round(fit, 3), "tested": tested,
            "t": t, "paper": base["paper"], "bevel": "channel" if q.get("bevel") == "channel" else "hand"}


def plans(raw):
    """(planos con las planchas del tamaño que entra en la máquina, ajustes). Si foam.sheet ya cabe (la página la deja puesta), se respeta."""
    if not isinstance(raw, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    o = params(raw)
    if not o["paper"]:
        raise LaserError("Los archivos para láser son sólo para foamboard con papel por las dos caras. Sin papel no hay medio corte posible.")
    F = {k: v for k, v in (raw.get("foam") or {}).items() if k != "laser"}
    W, H = fb.foam_params(raw)["sheet"]
    q = raw.get("foam", {}).get("laser") if isinstance(raw.get("foam"), dict) else None
    size, per = tile(o["board"], o["bed"])
    if W > o["bed"][0] + 1e-6 or H > o["bed"][1] + 1e-6 or isinstance(q, dict) and q.get("board"):
        F["sheet"] = [float(v) for v in size]
    else:
        size, per = (W, H), max(1, tile(o["board"], (W, H))[1]) if (W, H) != tuple(o["board"]) else 1
    o.update(tile=[float(v) for v in size], per=per)
    pl = fb.plans(dict(raw, foam=F))
    o["film"] = {p["num"] for p in pl["parts"] if not p["foam"] and (p["id"] in FILM or p["how"].startswith("NO es de espuma"))}
    return pl, o


def _only(sh, keep):
    return dict(sh, parts=[p for p in sh["parts"] if keep(p["num"])])


def cut_sheets(pl, o):
    """Las planchas que van a la láser: sin lo que no cabe en la máquina ni lo que no es de espuma."""
    return [s for s in (_only(sh, lambda n: n not in o["film"]) for sh in pl["sheets"] if not sh.get("over")) if s["parts"]]


def _alone(p, i):
    """Una pieza sola en una hoja a su medida: su plantilla cabe en una página en vez de repartirse por toda la plancha."""
    (x0, y0), (x1, y1) = p["bbox"]
    m = fb.MARGIN
    mv = lambda P: [[float(x) - x0 + m, float(y) - y0 + m] for x, y in P]
    q = [{**{k: v for k, v in r.items() if k != "lc"}, "pts": mv(r["pts"])} for r in p["paths"]]
    return {"index": i, "w": round(x1 - x0 + 2 * m, 2), "h": round(y1 - y0 + 2 * m, 2), "parts": [dict(p, paths=q, bbox=mv(p["bbox"]))]}


def hand_sheets(pl, o):
    """Las que van en papel: lo que no cabe y lo que no es de espuma."""
    over = [s for s in (_only(sh, lambda n: n not in o["film"]) for sh in pl["sheets"] if sh.get("over")) if s["parts"]]
    film = {p["num"]: p for sh in pl["sheets"] for p in sh["parts"] if p["num"] in o["film"]}
    n = max([s["index"] for s in over], default=0)
    return over + [_alone(p, n + i) for i, p in enumerate(film.values(), start=1)]


# ------------------------------------------------------------------------------------------------------------ líneas
def _seg(P, closed):
    return (P, np.roll(P, -1, 0)) if closed else (P[:-1], P[1:])


def _near(Q, lines):
    """Distancia de cada punto Q a la línea más cercana de [(P, cerrada)…]."""
    return np.min([bl._dist(Q, P, c) for P, c in lines], axis=0) if lines else np.full(len(Q), 1e9)


def _walk(P, closed, step=0.5):
    """La línea en puntos muy juntos, conservando sus vértices → (puntos, longitud acumulada)."""
    Q = np.vstack([P, P[:1]]) if closed else P
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    g = np.unique(np.r_[L, np.linspace(0, L[-1], max(2, int(L[-1] / step) + 1))])
    return np.c_[np.interp(g, L, Q[:, 0]), np.interp(g, L, Q[:, 1])], g


def trim(P, closed, lines, near=NEAR, inside=None, least=LEAST):
    """Trozos de la línea que NO van encima de otra ya puesta (el láser no pasa dos veces por el mismo sitio) y que caen dentro de `inside`.
    Cruzarla o acabar en ella no cuenta: sólo se quita lo que va a lo largo."""
    Q, g = _walk(P, closed)
    on = _near(Q, lines) < near
    if inside is not None:
        out = ~geo.inside(Q, inside) & (bl._dist(Q, inside) > 0.06)
    else:
        out = np.zeros(len(Q), bool)

    def runs(m):
        e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
        return zip(e[::2], e[1::2] - 1)
    drop = out.copy()
    for a, b in runs(on):
        if g[b] - g[a] > LEAST:
            drop[a:b + 1] = True
    if not drop.any():
        return [(P, closed)]
    res = [Q[a:b + 1] for a, b in runs(~drop) if g[b] - g[a] > least]
    if closed and len(res) > 1 and not drop[0] and not drop[-1]:           # empezaba a medio trozo
        res = [np.vstack([res[-1][:-1], res[0]])] + res[1:-1]
    return [(geo.simplify(r, 0.01), False) for r in res]


def _width(P):
    """Lo más estrecho que mide un contorno (en la dirección de alguno de sus lados)."""
    e = np.roll(P, -1, 0) - P
    e = e[np.hypot(*e.T) > 1e-6]
    e /= np.hypot(*e.T)[:, None]
    s = P @ np.c_[-e[:, 1], e[:, 0]].T
    return float((s.max(0) - s.min(0)).min())


def repeated(items, least=LEAST + 0.1, off=0.02):
    """¿Dos tramos alineados que se pisan a lo largo de más de `least` mm? (el láser pasaría dos veces por el mismo sitio)."""
    A, B = (np.vstack([_seg(P, c)[i] for _, P, c in items]) for i in (0, 1))
    e = B - A
    L = np.hypot(*e.T)
    big = L > 0.05
    A, e, L = A[big], e[big] / L[big][:, None], L[big]
    for i in range(len(A) - 1):
        w, f = A[i + 1:] - A[i], e[i + 1:]
        m = (np.abs(e[i, 0] * f[:, 1] - e[i, 1] * f[:, 0]) < 0.004) & (np.abs(e[i, 0] * w[:, 1] - e[i, 1] * w[:, 0]) < off)
        if m.any():
            s = w[m] @ e[i]
            u = s + (f[m] @ e[i]) * L[i + 1:][m]
            if (np.minimum(L[i], np.maximum(s, u)) - np.maximum(0, np.minimum(s, u)) > least).any():
                return True
    return False


def _side(P, zones):
    """+1 / −1: a qué lado de la línea hay una tira que se quita; 0, a ninguno o a los dos."""
    Q, _ = _walk(P, False, 2.0)
    if len(Q) < 3 or not zones:
        return 0
    M = (Q[:-1] + Q[1:]) / 2
    e = Q[1:] - Q[:-1]
    n = np.c_[-e[:, 1], e[:, 0]] / np.maximum(np.hypot(*e.T), 1e-9)[:, None]
    f = [float(np.any([geo.inside(M + s * 0.6 * n, z) for z in zones], axis=0).mean()) for s in (1, -1)]
    return 1 if f[0] > 0.6 and f[1] < 0.4 else -1 if f[1] > 0.6 and f[0] < 0.4 else 0


def _reach(P, O, cuts, far=1.6):
    """Una línea que muere a un pelo del borde (y no en otro corte) se alarga hasta él: si no, quedaría un hilo de espuma sin cortar."""
    P = P.copy()
    for i, j in ((0, 1), (-1, -2)):
        e = P[i][None]
        if not 0.06 < bl._dist(e, O)[0] < far or not geo.inside(e, O)[0] or _near(e, cuts)[0] < 0.3:
            continue
        u = (P[i] - P[j]) / max(float(np.hypot(*(P[i] - P[j]))), 1e-9)
        s = np.linspace(0, 2 * far, 65)
        k = np.flatnonzero(~geo.inside(P[i] + s[:, None] * u, O))
        if len(k):
            P[i] = P[i] + s[k[0]] * u
    return P


def _meet(P, lines, far=1.2):
    """El final de una tira se quedaba a menos de 1 mm de sus lados (trim quita lo que va pegado a otra línea): se alarga justo hasta tocarlos."""
    P = P.copy()
    for i, j in ((0, 1), (-1, -2)):
        u = (P[i] - P[j]) / max(float(np.hypot(*(P[i] - P[j]))), 1e-9)
        s = np.linspace(0, far, 61)
        d = _near(P[i] + s[:, None] * u, lines)
        if d.min() < 0.03:
            P[i] = P[i] + s[int(np.argmin(d))] * u
    return P


def _shift(P, d):
    """Línea abierta corrida d mm hacia su izquierda (inglete en los quiebros)."""
    P = geo.clean(P, 0.01, closed=False)
    if len(P) < 2 or abs(d) < 1e-9:
        return P
    e = np.diff(P, axis=0)
    e /= np.hypot(*e.T)[:, None]
    n = np.c_[-e[:, 1], e[:, 0]]
    a, b = np.vstack([n[:1], n]), np.vstack([n, n[-1:]])
    return P + d * (a + b) / np.maximum(1 + (a * b).sum(1), 0.3)[:, None]


def uncross(P, lost=None):
    """Contorno sin lazos: donde se cruza consigo mismo se queda la parte grande. Si lo que se perdería es de verdad una pieza (más de `lost` mm²), error."""
    P, gone = geo.ccw(geo.clean(P, 0.005)), 0.0
    lost = max(150.0, 0.015 * abs(geo.area(P))) if lost is None else lost
    for _ in range(40):
        n = len(P)
        A, B = P, np.roll(P, -1, 0)
        hit = None
        if bl.crosses(P):
            for i in range(n):
                d, w = B[i] - A[i], A - A[i]
                e = B - A
                den = d[0] * e[:, 1] - d[1] * e[:, 0]
                with np.errstate(divide="ignore", invalid="ignore"):
                    s, u = (w[:, 0] * e[:, 1] - w[:, 1] * e[:, 0]) / den, (w[:, 0] * d[1] - w[:, 1] * d[0]) / den
                j = np.arange(n)
                ok = (np.abs(den) > 1e-12) & (s > 0) & (s < 1) & (u > 0) & (u < 1) & (j > i + 1) & ~((i == 0) & (j == n - 1))
                if ok.any():
                    j = int(np.flatnonzero(ok)[0])
                    hit = i, j, A[i] + d * s[j]
                    break
        if hit is None:
            break
        i, j, X = hit
        loops = [np.vstack([X[None], P[i + 1:j + 1]]), np.vstack([X[None], P[j + 1:], P[:i + 1]])]
        big, small = sorted(loops, key=lambda q: -abs(geo.area(q)))
        gone += abs(geo.area(small))
        P = geo.clean(big, 0.005)
    if bl.crosses(P) or gone > lost:
        raise ValueError("el contorno se cruza consigo mismo")
    return geo.ccw(P)


def grow(P, d, who):
    """Contorno corrido d mm hacia fuera (d < 0: hacia dentro) y limpio."""
    try:
        P = uncross(P)
        if abs(d) < 1e-9:
            return P
        Q = uncross(bl.offset(bl.tidy(P, max(0.05, 2.5 * abs(d))), d), 60.0)
    except ValueError as e:
        raise ValueError(f"{who}: {e}") from None
    if (geo.area(Q) - geo.area(P)) * d <= 0 or len(Q) < 3:
        raise ValueError(f"{who}: un hueco es más estrecho que lo que se come el láser")
    return Q


# ------------------------------------------------------------------------------------------------------------ una pieza → trazos
def _text(txt, x, y, size, angle=0.0):
    a = math.radians(angle)
    R = np.array([(math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))])
    return [s @ R + (x, y) for s in bl.strokes(txt, 0.0, 0.0, size)]


def _crossings(z, step, both):
    """Señales de «esto se quita» dentro de una zona: aspas (papel y espuma) o rayas sueltas (sólo papel), a lo largo de su lado mayor."""
    lo, hi = z.min(0), z.max(0)
    c = z - z.mean(0)
    w, V = np.linalg.eigh(c.T @ c)
    u, v = V[:, 1], V[:, 0]
    a = (z - lo) @ u
    n = max(1, int((a.max() - a.min()) / step))
    out = []
    for i in range(n):
        s = a.min() + (i + 0.5) * (a.max() - a.min()) / n
        o = lo + u * s
        r = np.linspace(-1, 1, 801)[:, None] * float(np.hypot(*(hi - lo)))      # la recta a lo ancho por ahí: el tramo de dentro
        k = np.flatnonzero(geo.inside(o + r * v, z))
        if len(k) < 3:
            continue
        a0, a1 = o + r[k[0]] * v, o + r[k[-1]] * v
        m, half = (a0 + a1) / 2, min(np.hypot(*(a1 - a0)) / 2 - 0.8, 4.0)
        if half < 0.6 or not geo.inside(m[None], z)[0]:
            continue
        for sg in (1, -1) if both else (1,):
            q = np.array([m - half * (v + sg * u) * 0.8, m + half * (v + sg * u) * 0.8])
            if geo.inside(q, z).all():
                out.append(q)
    return out


def box_folds(p, O):
    """Pliegues de 90° de una caja (4 marcas y solapa) o una U (2 marcas), como en foam_fold.prism_piece: dos o más marcas a lo largo de la pieza,
    y nada más que marcas (las pieles de ala también las llevan, para tomar la curva, pero con tiras).
    → ([(línea, lado de la tira ±1)], zona de la solapa o None). Al doblar, la espuma de las dos caras choca en la esquina: o se bisela a mano o se quita una tira de un
    grosor en UNA de las dos, siempre la del mismo lado; así cada esquina conserva la espuma de una cara. En la U, la tira va en las paredes."""
    a = 1 if p.get("rotation", 0) % 180 else 0                   # hacia dónde quedó el largo de la pieza en la plancha
    S = [geo.arr(q["pts"]) for q in p["paths"] if q["type"] == "score" and not q["closed"]]
    if len(S) < 2 or any(q["type"] in ("bfold", "bevel", "remove") for q in p["paths"]) or any(np.ptp(q[:, a]) <= np.ptp(q[:, 1 - a]) for q in S):
        return [], None
    S = sorted((q if q[0][a] < q[-1][a] else q[::-1] for q in S), key=lambda q: q[:, 1 - a].mean())
    up = 1 if a == 0 else -1                                     # signo de _shift que lleva hacia más `v`
    v = [q[:, 1 - a].mean() for q in S]
    lo, hi = v[0] - O[:, 1 - a].min(), O[:, 1 - a].max() - v[-1]
    if len(S) == 2:
        return [(S[0], -up), (S[1], up)], None
    far = hi < lo                                                # la solapa, el lado estrecho
    q, w = (S[-1], up * hi) if far else (S[0], -up * lo)
    return [(x, -up if far else up) for x in S], np.vstack([q, _shift(q, w)[::-1]])


def _number(q, sz, O, L):
    """El número de la pieza, donde lo pone el plano o, si ahí pasa un corte, al lado. 6 y 9 (o 16 y 91) se confunden con la pieza del revés: llevan una raya debajo."""
    x, a, best = q["text"], math.radians(q.get("angle", 0.0)), None
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([math.sin(a), -math.cos(a)])
    turn = set(x) <= set("01689") and set(x) & set("69") and x != x[::-1].translate(str.maketrans("69", "96"))
    for k, dv, du in [(k, dv, du) for k in (1.0, 0.7) for dv, du in ((0, 0), (1.3, 0), (-1.3, 0), (0, 1.8), (0, -1.8), (2.6, 0), (-2.6, 0))]:
        z = k * sz
        c = geo.arr(q["pts"])[0] + v * dv * sz + u * du * sz
        S = _text(x, *c, z, q.get("angle", 0.0))
        if turn:
            S.append(np.array([c + v * 0.75 * z + g * (0.3 + 0.425 * (len(x) - 1)) * z * u for g in (-1, 1)]))
        W = np.vstack([_walk(r, False, 0.5)[0] for r in S])
        if geo.inside(W, O).all() and _near(W, L).min() > 0.4:
            return [("MARK", r, False) for r in S]
        best = best or S
    return [("MARK", r, False) for r in best if geo.inside(r, O).all()]


def _words(p, items, O, nm):
    """Los letreros que hacen falta en la mesa (qué se lija, qué va en diagonal, qué cara es), en una palabra de un trazo y sólo donde cabe sin tocar otra línea."""
    said = []                                                   # las palabras ya puestas: entre una y otra, más aire que con las líneas
    out, L, holes = [], [(P, c) for _, P, c in items], [P for a, P, c in items if a == "CUT_IN" and c]
    for q in p["paths"]:
        key = next((k for a, k in WORDS if q["type"] == "text" and not q.get("role") and q["text"].startswith(a)), None)
        if not key:
            continue
        a = math.radians(q.get("angle", 0.0))
        for size, dy in [(5.0, 0), *((5.0, y) for y in (7, -7, 13, -13)), (3.5, 0), (3.5, 5), (3.5, -5), (2.5, 0)]:       # donde lo pone el plano o, si hay una línea, al lado
            S = _text(nm[key], q["pts"][0][0] - dy * math.sin(a), q["pts"][0][1] + dy * math.cos(a), size, q.get("angle", 0.0))
            W = np.vstack([_walk(s, False, 1.0)[0] for s in S])
            if geo.inside(W, O).all() and _near(W, L).min() > 0.6 and _near(W, said).min() > 1.8 and not any(geo.inside(W, h).any() for h in holes):
                out += [("MARK", s, False) for s in S]
                said += [(s, False) for s in S]
                break
    return out


def part_items(p, o):
    """Trazos de una pieza ya puesta en su plancha → ([(capa, puntos, cerrado)], trabajos a mano). Sólo por tipo de trazo y geometría."""
    k, fit, t = o["kerf"], o["fit"], o["t"]
    who = f"{p['num']} «{T(p['name'])}»"
    todo = set()
    paths = [q for q in p["paths"] if q["type"] == "text" or len(q["pts"]) > 1]
    back = [q for q in paths if str(q.get("face") or q.get("side") or "").lower() in BACK]          # hoy no hay ninguna: si un día se corta algo por detrás, se dice y no se corta
    if back:
        todo.add("back")
    P = lambda q: geo.arr(q["pts"])
    closed = [q for q in paths if q["type"] == "cut" and q["closed"] and q not in back]
    out = next((q for q in closed if not q.get("hole")), None)
    if out is None:
        raise ValueError(f"{who}: la pieza no tiene contorno")
    try:
        O0 = uncross(P(out)) if bl.crosses(P(out)) else P(out)
    except ValueError as e:
        raise ValueError(f"{who}: {e}") from None
    ref = [(O0, True)]                                          # cortes nominales: lo demás no puede ir encima
    items = [("CUT_OUT", grow(O0, k / 2, who), True)]
    for q in closed:
        if q is out:
            continue
        H = P(q)
        W, _ = _walk(H, True, 0.5)
        if (~geo.inside(W, O0) & (bl._dist(W, O0) > 0.05)).any():        # agujero que muerde el borde: sólo su parte de dentro, abierta
            for r, c in trim(H, True, ref, inside=O0):
                s = 1 if geo.area(H) > 0 else -1
                items.append(("CUT_IN", _shift(r, s * k / 2), False))
                ref.append((r, c))
            continue
        w = _width(H)                                           # el ajuste de la prueba es para las ranuras donde entra otra plancha, no para tornillos ni ventanas
        f = fit if min(abs(w - t), abs(w - 2 * t)) < 0.2 * t else 0.0
        items.append(("CUT_IN", grow(H, (f - k) / 2, who), True))
        ref.append((H, True))
    for q in paths:
        if q["type"] == "cut" and not q["closed"] and q not in back:     # rajas
            for r, c in trim(P(q), False, ref[:1], 1.2, O0):             # a menos de 1,2 mm del borde y a lo largo: el corte de fuera ya la suelta
                for r, c in trim(r, c, ref[1:]):
                    items.append(("CUT_IN", r, False))
                    ref.append((r, False))
    done = ref + [(P0, c) for _, P0, c in items]                # y los cortes como quedan de verdad, ya con el kerf y el ajuste
    foam = [P(q) for q in paths if q["type"] == "remove" and q.get("what", "foam") != "paper" and q not in back]
    peel = [P(q) for q in paths if q["type"] == "remove" and q.get("what", "foam") == "paper" and q not in back]
    half, mark = [], []
    for q in paths:
        if q in back:
            continue
        if q["type"] in ("score", "bfold"):
            half.append((P(q), bool(q["closed"])))
        elif q["type"] == "bevel" and not q.get("arrow"):
            B = P(q)
            edge = bl._dist(_walk(B, False, 2.0)[0], O0).max() < 2.2 * t       # a menos de dos grosores del borde en toda su largo: bisel de canto, no bisagra
            if edge or q.get("label"):
                mark.append((B, False))
                todo.add("miter" if q.get("label") else "edge")
            elif o["bevel"] == "channel":
                w = DATA["channel"] * t / 2
                a, b = _shift(B, w), _shift(B, -w)
                Z = np.vstack([a, b[::-1]])
                foam.append(Z)
                half += [(a, False), (b, False)]
                todo.add("channel")
            else:
                half.append((B, False))
                todo.add("hinge")
    B90, flap = box_folds(p, O0)
    if B90 and o["bevel"] == "channel":
        for q, sg in B90:
            a = _shift(q, sg * t)
            W, _ = _walk(a, False, 2.0)
            if geo.inside(W, O0).mean() < 0.6 or _near(W, half).min() < 1.0:        # no hay sitio para la tira: esa pieza, a mano
                todo.add("fold90")
                continue
            foam.append(np.vstack([q, a[::-1]]))
            half.append((a, False))
            todo.add("strip90")
    elif B90:
        todo.add("fold90")
    if flap is not None:
        todo.add("flap")
    fold, ends, real = [], [], [(P0, c) for _, P0, c in items]
    for z in foam:                                              # los lados de la tira que nadie cortaba (un bolsillo cerrado, el final de un canal)
        ends += [(r if c else _meet(r, ref + half), c) for r, c in trim(z, True, ref + half, inside=O0, least=0.3)]
    half = [(P0 if c else _reach(P0, O0, ref[1:]), c) for P0, c in half]
    for i, (P0, c) in enumerate(half + ends):
        for r, c1 in trim(P0, c, done + fold, inside=O0) if i < len(half) else [(P0, c)]:
            fold.append((r, c1))
            s = 0 if c1 else _side(r, foam)
            r = _shift(r, s * k / 2) if s else r                 # la tira mide lo que dice el plano, no un kerf más
            items.append(("HALF", r if c1 else _meet(r, real, 0.4 + 2 * k), c1))      # y llega hasta la línea por donde pasa de verdad el corte: si no, queda un hilo
    skin = []
    for z in peel:
        for r, c in trim(z, True, done + fold + skin, inside=O0):
            skin.append((r, c))
            items.append(("PAPER", r, c))
    if any(q["type"] == "remove" and q.get("what", "foam") != "paper" for q in paths):
        todo.add("strip")
    if peel:
        todo.add("peel")
    nums = []
    for q in paths:
        known = q["type"] in fb.LINE_TYPES
        if q["type"] == "ref" or not known or q in back and q["type"] not in ("text", "remove"):
            mark.append((P(q), bool(q["closed"])))
            if not known:
                todo.add("unknown")
            if q.get("name") == "cuña":
                todo.add("sand")
        if q["type"] == "text" and q.get("role") == "num":
            sz = min(6.0, max(1.6, 1.15 * float(q.get("size", 4))))
            nums.append((q, sz))
    seen = done + fold + skin
    for P0, c in mark:
        new = trim(P0, c, seen, inside=O0)
        seen += new
        items += [("MARK", r, c1) for r, c1 in new]
    holes = [H for H, c in ref[1:] if c]
    clear = lambda s: geo.inside(s, O0).all() and _near(s, ref).min() > 0.5 and not any(geo.inside(s, h).any() for h in holes)      # ni en el aire ni encima de un corte
    for z in foam + ([flap] if flap is not None else []):
        items += [("MARK", s, False) for s in _crossings(z, 60.0, True) if clear(_walk(s, False)[0])]
    items += [("MARK", s, False) for z in peel for s in _crossings(z, 90.0, False) if clear(_walk(s, False)[0])]
    for q, sz in nums:
        items += _number(q, sz, O0, [(P0, c) for a, P0, c in items if a != "MARK"])
    items += _words(p, items, O0, NAMES["en" if i18n.lang() == "en" else "es"])
    return items, todo


def sheet_items(sh, o):
    """([(capa, puntos, cerrado)] en orden de trabajo, {nº de pieza: trabajos a mano})."""
    items, todo = [], {}
    for p in sh["parts"]:
        it, d = part_items(p, o)
        items += it
        todo.setdefault(p["num"], set()).update(d)
    rank = {n: i for i, (n, _, _) in enumerate(OPS)}
    return sorted(items, key=lambda q: rank[q[0]]), todo


def coupon_items(t):
    """Prueba de 160 × 95 mm, SIN compensar: escalera de medio corte (seis colores), fila de 10 cuadros, siete ranuras A–G, lengüeta y una raya de 100 mm."""
    C = DATA["coupon"]
    n, L, row = C["count"], C["letters"], C["row"]
    it = [("MARK", np.array([(10.0, 52.0), (110.0, 52.0)]), False), ("MARK", np.array([(10.0, 50.5), (10.0, 53.5)]), False), ("MARK", np.array([(110.0, 50.5), (110.0, 53.5)]), False)]
    for i in range(len(LADDER)):
        x = 23.0 + 18 * i
        it += [("MARK", s, False) for s in _text(str(i + 1), x - 9, 16.0, 6.0)]
        it.append((LADDER[i][0], np.array([(x, 5.0), (x, 27.0)]), False))
    for i, ch in enumerate(L):
        it += [("MARK", s, False) for s in _text(ch, 14.0 + 17 * i, 58.5, 5.0)]
    it += [("CUT_IN", np.array([(5 + row / n * i, 32.0), (5 + row / n * i, 42.0)]), False) for i in range(1, n)]
    for i in range(len(L)):
        w = t + (i - len(L) // 2) * C["step"]
        it.append(("CUT_IN", geo.rect(14 + 17 * i - w / 2, 64.0, 14 + 17 * i + w / 2, 84.0), True))
    it += [("CUT_OUT", geo.rect(5, 5, 131, 27), True), ("CUT_OUT", geo.rect(5, 32, 105, 42), True), ("CUT_OUT", geo.rect(5, 47, 131, 90), True),
           ("CUT_OUT", geo.rect(137, 5, 155, 45), True)]                            # la lengüeta, de 18 mm: entra en las ranuras (de 20) de canto
    rank = {q[0]: i for i, q in enumerate(TEST_OPS)}
    return sorted(it, key=lambda q: rank[q[0]])


# ------------------------------------------------------------------------------------------------------------ escribir y volver a leer
def write_svg(items, W, H, ops=OPS):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{bl._g(W)}mm" height="{bl._g(H)}mm" viewBox="0 0 {bl._g(W)} {bl._g(H)}">']
    for op, hx, _ in ops:
        out.append(f'<g id="{op}">')
        for o, P, closed in items:
            if o == op:
                d = "M" + " L".join(f"{bl._n(x)},{bl._n(H - y)}" for x, y in P) + (" Z" if closed else "")
                out.append(f'<path style="fill:none;stroke:{hx};stroke-width:0.025" d="{d}"/>')
        out.append("</g>")
    return "\n".join([*out, "</svg>", ""])


def read_svg(txt, ops=OPS):
    need, NS = bl._need, bl.NS
    r = ET.fromstring(txt.encode("utf-8"))
    mm = lambda s: re.fullmatch(r"([\d.]+)mm", s or "")
    w, h = mm(r.get("width")), mm(r.get("height"))
    need(r.tag == NS + "svg" and w and h, "SVG: el tamaño tiene que ir en mm")
    W, H = float(w[1]), float(h[1])
    need([float(v) for v in (r.get("viewBox") or "0").split(" ")] == [0, 0, W, H], "SVG: 1 unidad tiene que ser 1 mm")
    need([g.get("id") for g in r] == [q[0] for q in ops], "SVG: capas")
    out, hexes = [], {q[0]: q[1] for q in ops}
    for g in r:
        for p in g:
            need(p.tag == NS + "path" and p.get("style") == f"fill:none;stroke:{hexes[g.get('id')]};stroke-width:0.025", "SVG: color que no es el de su capa")
            d = p.get("d")
            need(re.fullmatch(r"M-?\d+\.\d{3},-?\d+\.\d{3}( L-?\d+\.\d{3},-?\d+\.\d{3})+( Z)?", d), "SVG: trazo mal escrito")
            q = np.array(re.findall(r"-?\d+\.\d{3}", d), float).reshape(-1, 2)
            out.append((g.get("id"), np.c_[q[:, 0], H - q[:, 1]], d.endswith("Z")))
    return out, W, H


def write_dxf(items, W, H, ops=OPS):
    import ezdxf
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"], doc.header["$MEASUREMENT"] = 4, 1
    m = doc.modelspace()
    for op, _, aci in ops:
        doc.layers.add(op, color=aci)
        for o, P, closed in items:
            if o == op:
                m.add_lwpolyline([(round(float(x), 4), round(float(y), 4)) for x, y in P], close=closed, dxfattribs={"layer": op, "color": aci})
    s = io.StringIO()
    doc.write(s)
    return s.getvalue()


def read_dxf(txt, ops=OPS):
    import ezdxf
    doc = ezdxf.read(io.StringIO(txt))
    bl._need(not doc.audit().errors and doc.dxfversion == "AC1015" and doc.header["$INSUNITS"] == 4, "DXF: versión, unidades o errores")
    aci, out = {q[0]: q[2] for q in ops}, []
    for e in doc.modelspace():
        bl._need(e.dxftype() == "LWPOLYLINE" and e.dxf.color == aci.get(e.dxf.layer), "DXF: entidad, capa o color")
        out.append((e.dxf.layer, np.array([(x, y) for x, y in e.get_points("xy")], float), bool(e.closed)))
    return out


def check(items, W, H, k=0.0, ops=OPS):
    """Lo que está mal en unos trazos ya escritos y vueltos a leer ([] = todo bien)."""
    bad, rank = [], {q[0]: i for i, q in enumerate(ops)}
    r = [rank.get(o, 99) for o, _, _ in items]
    if r != sorted(r) or 99 in r:
        bad.append("orden de trabajo o capa desconocida")
    if any(not np.isfinite(P).all() or len(P) < 2 for _, P, _ in items):
        return bad + ["coordenadas que no son números"]
    outs = [(i, P) for i, (o, P, _) in enumerate(items) if o == "CUT_OUT"]
    if not outs:
        bad.append("sin piezas")
    box = [(P.min(0), P.max(0)) for _, P, _ in items]
    of = {i: [i] for i, _ in outs}
    m = fb.MARGIN - 2 * k - 0.1
    for i, (o, P, c) in enumerate(items):
        if box[i][0].min() < m or box[i][1][0] > W - m or box[i][1][1] > H - m:
            bad.append(f"{i}: fuera de la plancha")
        if o == "CUT_OUT" and not c:
            bad.append(f"{i}: contorno abierto")
        if c and len(P) > 2 and bl.crosses(P):
            bad.append(f"{i}: se cruza consigo mismo")
        if o == "CUT_OUT":
            continue
        R = np.vstack([P, (P[:-1] + P[1:]) / 2])
        own = []
        for j, Q in outs:
            if (box[i][0] >= box[j][0] - 0.6).all() and (box[i][1] <= box[j][1] + 0.6).all():
                ok = geo.inside(R, Q)
                if ok.all() or bl._dist(R[~ok], Q).max() <= 0.06:
                    own.append(j)
        if len(own) != 1:
            bad.append(f"{i}: {o} no está dentro de una sola pieza")
        else:
            of[own[0]].append(i)
    for j, ids in of.items():
        if repeated([items[i] for i in ids]):
            bad.append(f"{j}: líneas repetidas o una encima de otra")
    for a in range(len(outs)):
        i, P = outs[a]
        for j, Q in outs[:a]:
            if (box[i][0] > box[j][1] + SHEET_GAP).any() or (box[j][0] > box[i][1] + SHEET_GAP).any():
                continue
            g = 0.0 if geo.inside(P[:1], Q)[0] or geo.inside(Q[:1], P)[0] else min(bl._dist(P, Q).min(), bl._dist(Q, P).min())
            if g < SHEET_GAP - 0.003:
                bad.append(f"piezas {j} y {i} a {g:.2f} mm")
    return bad


# ------------------------------------------------------------------------------------------------------------ archivos
def build(pl, o, kind="sheets", fmt="svg"):
    """([{file, text, items, w, h, n}], {nº: trabajos a mano}) con cada archivo ya comprobado."""
    nm, ops = NAMES["en" if i18n.lang() == "en" else "es"], TEST_OPS if kind == "test" else OPS
    src, todo, out = [], {}, []
    if kind == "test":
        src.append((*COUPON, 0.0, coupon_items(o["t"]), 4, f"{nm['test']}_foamboard_{o['t']:g}mm"))
    else:
        for sh in cut_sheets(pl, o):
            try:
                it, d = sheet_items(sh, o)
            except ValueError as e:
                raise ValueError(f"plancha {sh['index']}, pieza {e}") from None
            for a, b in d.items():
                todo.setdefault(a, set()).update(b)
            src.append((sh["w"], sh["h"], o["kerf"], it, len(sh["parts"]), f"foamboard_{o['t']:g}mm_{sh['w']:g}x{sh['h']:g}_k{round(o['kerf'] * 100):03d}"))
        if not src:
            raise LaserError("Ninguna pieza cabe en tu máquina. Prueba con un avión más pequeño o con otra máquina.")
    for i, (W, H, k, items, n, stem) in enumerate(src, start=1):
        name = f"{nm[kind]}/{i:0{bl.digits(len(src))}d}_{stem}.{fmt}"
        if fmt == "svg":
            txt = write_svg(items, W, H, ops)
            back, w, h = read_svg(txt, ops)
            bl._need(abs(w - W) < 1e-6 and abs(h - H) < 1e-6, f"{name}: tamaño")
        else:
            txt = write_dxf(items, W, H, ops)
            back = read_dxf(txt, ops)
        bad = check(back, W, H, k, ops) + ([] if bl._same(items, back) else ["no coincide con lo pedido"])
        if bad:
            raise ValueError(f"{name}: " + "; ".join(bad[:4]))
        out.append({"file": name, "text": txt, "items": items, "w": W, "h": H, "kerf": k, "n": n})
    return out, todo


def missing(pl):
    """Piezas que no caben en la máquina (van en planchas «over»): {nº: nombre}."""
    return {p["num"]: p["name"] for sh in pl["sheets"] if sh.get("over") for p in sh["parts"]}


HAND = [("hinge", "Bisagras: con el cúter inclinado 45 grados, quita una cuña de espuma a cada lado de la línea verde. Deja entero el papel de abajo."),
        ("channel", "Bisagras: ya vienen como un canal de dos medios cortes. Quita la espuma de en medio, deja el papel de abajo y ponle una tira de cinta."),
        ("fold90", "Cajas y piezas en U: antes de doblar, corta en diagonal (45 grados) la espuma a los dos lados de cada línea verde. Si no, las dos caras chocan en la esquina."),
        ("strip90", "Cajas y piezas en U: junto a cada pliegue hay una tira con una X. Quita su espuma, dobla y pega: la otra cara se apoya en ese hueco, sin cortar en diagonal."),
        ("flap", "Solapa de las cajas: quita su espuma y deja sólo el papel. Se pega por fuera."),
        ("strip", "Tiras marcadas con una X: levanta el papel de arriba y la espuma. El papel de abajo se queda."),
        ("peel", "Zonas con una raya inclinada: quita sólo el papel de arriba. La espuma se queda. Antes, pasa a la espuma o al borde las líneas grabadas que haya dentro: se van con el papel."),
        ("sand", "Cuñas (LIJA): lija la espuma en rampa desde la línea grabada hasta el borde. El grosor final está en la lista de piezas."),
        ("edge", "Bordes en bisel: el láser sólo deja una línea grabada. Corta en diagonal con el cúter desde esa línea hasta el borde."),
        ("miter", "Cantos a inglete (BISEL): córtalos a mano. El ángulo y la cara están en la lista de piezas."),
        ("back", "Hay trabajo por la otra cara: el láser no lo hace, sólo deja la línea grabada."),
        ("unknown", "Hay líneas que este programa no sabe cortar: salen sólo grabadas. Mira el dibujo completo.")]


SOURCES = [("Universidad de Purdue: corta foamboard con CO2 y tiene ajustes para el medio corte", "https://purdue.edu/bidc/wp-content/uploads/2018/10/Laser-cutter-material-settings-Sheet1.pdf"),
           ("Universidad de Pensilvania: sólo corta el papel de arriba, porque cortar entero se come la espuma y puede prender el papel de abajo", "https://medesign.seas.upenn.edu/index.php/Guides/LaserCuttingMaterials"),
           ("Universidad de Texas: lo prohíbe, como toda la espuma de poliestireno", "https://cloud.wikis.utexas.edu/wiki/spaces/SOAdigitech/pages/75236331"),
           ("Universidad de Washington: la espuma de poliestireno es la primera causa de incendios en cortadoras láser", "https://fablab.cs.washington.edu/wp-content/uploads/2023/02/Laser-Cutter-Approved-Materials-2022.12.29.pdf"),
           ("Foro de LightBurn: los láseres de diodo no pudieron con la espuma blanca", "https://forum.lightburnsoftware.com/t/cutting-dollar-tree-foam-board/97158")]


def readme(pl, o, files, todo, kind, fmt):
    L, en = [], i18n.lang() == "en"
    add = lambda s="": L.append(T(s) if s else "")
    num = lambda v: f"{v:g}" if en else geo.num(v)
    L.append(f"{T(pl['name'])} — " + T("Foamboard para láser"))
    add("Beta: son archivos nuevos y faltan pruebas de corte. Empieza por la prueba y cuéntanos en la página cómo te fue.")
    add()
    add("ANTES DE ENCENDER EL LÁSER")
    add("- La espuma del foamboard es poliestireno. Se prende con mucha facilidad y su humo es malo para los pulmones.")
    add("- Muchos talleres y universidades prohíben cortarla. Pregunta en el tuyo y mira el manual de tu máquina. Si dicen que no, usa las plantillas en papel y un cúter.")
    add("- Nunca cortes planchas de PVC (Sintra, Forex y parecidas) ni vinilo: sueltan un gas venenoso que además estropea la máquina. Si no sabes de qué es tu plancha, no la cortes.")
    add("- No dejes la máquina sola ni un momento. Ten un extintor a mano.")
    add("- Sopla aire al corte, saca el humo a la calle y no dejes retales en la cama.")
    add("- Usa las gafas de tu láser.")
    if o["kind"] in ("diode", "own", "service"):
        add("- Con láser de diodo: la espuma blanca casi no se deja cortar. Quien lo ha contado sólo pasó bien el papel. Prueba antes de gastar planchas.")
    if o["kind"] in ("co2", "own", "service"):
        add("- Con láser CO2: corta, pero derrite un poco la espuma por dentro. Si vas muy lento, derrite más.")
    add()
    if kind == "test":
        add("QUÉ HACER CON LA PRUEBA")
        add("1. Busca primero, en un retal, la potencia y la velocidad que cortan la plancha entera. Úsalas en el azul y el rojo.")
        add("2. Hay seis colores más, de H1 a H6: son las seis líneas numeradas de la tira larga. Ponles a todos la misma velocidad y cada vez más potencia. H1, muy floja. H6, un poco menos que cortar entero.")
        add("3. Corta la prueba en un trozo de al menos 170 × 105 mm y dobla la tira por cada línea.")
        add("4. La buena para el verde (HALF) es la más fuerte que deja entero el papel de abajo. La tira se dobla ahí como una bisagra.")
        add("5. La buena para el magenta (PAPER) es la más floja que corta el papel de arriba.")
        add("6. Mide la raya grabada: tiene que dar 100 mm.")
        add("7. Junta los 10 cuadros sin apretar y mide la fila entera.")
        add("8. Mete la pieza suelta de canto en las ranuras A a G. Anota la que entra justa, sin aplastar la espuma.")
        add("9. Dale al taller la medida de la fila y la letra: con eso ajustan el corte." if o["kind"] == "service" else "9. Escribe la medida de la fila y la letra en la página y descarga otra vez los archivos.")
        add("Este archivo va sin compensar a propósito: así se mide lo que se come tu láser.")
        L += ["", T("COLORES, EN ESTE ORDEN")]
        L += [f"{i}. {n} · {T(HUE[n])} · {h}" for i, (n, h, _) in enumerate(TEST_OPS, start=1)]
    else:
        add("ANTES DE NADA: pide que corten la prueba (se baja aparte, en la misma página)." if o["kind"] == "service" else "ANTES DE NADA: corta la prueba (se baja aparte, en la misma página) y escribe lo que midas.")
        add()
        add("LAS PLANCHAS")
        a, b = sorted(o["tile"], reverse=True)
        if o["per"] > 1:
            add(f"Corta antes el foamboard en trozos de {num(a)} × {num(b)} mm. De cada plancha salen {o['per']}.")
        else:
            add(f"Cada archivo es un trozo de foamboard de {num(a)} × {num(b)} mm.")
        L += [f"- {f['file'].split('/')[-1]}: {f['n']} " + T("piezas" if f["n"] > 1 else "pieza") for f in files]
        add("No hay que voltear nada en la máquina: todo se corta por la misma cara, y las piezas izquierda y derecha ya vienen en espejo.")
        add("Al armar sí importa: en el ala, el fuselaje y las cajas, la cara cortada va por dentro; en el estabilizador, hacia arriba. La lista de piezas lo dice.")
        add("Si en la lista esa casilla está vacía, mira el dibujo completo: ahí se ve qué va pegado en cada cara.")
        add("Si tu plancha tiene una cara más bonita, ponla hacia abajo.")
        add()
        add("COLORES, EN ESTE ORDEN")
        have = {q[0] for f in files for q in f["items"]}
        for i, (n, s) in enumerate([("MARK", "Negro (MARK): graba flojo, sin cortar el papel. Son números, sitios donde va otra pieza y señales."),
                                    ("PAPER", "Magenta (PAPER): corta sólo el papel de arriba."),
                                    ("HALF", "Verde (HALF): medio corte. Corta el papel de arriba y la espuma. El papel de abajo tiene que quedar entero: es la bisagra."),
                                    ("CUT_IN", "Azul (CUT_IN): corta entero por dentro."), ("CUT_OUT", "Rojo (CUT_OUT): corta entero por fuera, siempre al final.")], start=1):
            L.append(f"{i}. " + T(s) + ("" if n in have else " " + T("(Este avión no lo lleva.)")))
        add("Si el medio corte atraviesa el papel de abajo, no tires la pieza: pega una tira de cinta por detrás.")
        add()
        add("LO QUE QUEDA A MANO")
        for key, s in HAND:
            n = sorted(a for a, b in todo.items() if key in b)
            if n:
                L.append("- " + T(s))
                L.append("  " + T("Piezas") + ": " + ", ".join(map(str, n)))
        add("- Lo demás que dice el plano está escrito pieza por pieza en la lista de piezas.")
        add("El dibujo completo de cada plancha, con todos los textos, está en la carpeta para mirar. No lo mandes al láser.")
        miss = missing(pl)
        if miss:
            add()
            add("OJO: ESTAS PIEZAS NO CABEN EN TU MÁQUINA Y NO ESTÁN EN LOS ARCHIVOS")
            L += [f"- {n} · {T(s)}" for n, s in sorted(miss.items())]
            L.append(T("Córtalas con cúter. Su plantilla en papel está en este mismo ZIP") + ": " + NAMES["en" if en else "es"]["paper"])
        if o["film"]:
            add()
            add("ESTAS PIEZAS NO SON DE ESPUMA Y NO ESTÁN EN LOS ARCHIVOS")
            L += [f"- {p['num']} · {T(p['name'])}" for p in pl["parts"] if p["num"] in o["film"]]
            add("Córtalas con tijeras. No metas en el láser una lámina transparente: puede ser de PVC.")
            L.append(T("Su plantilla en papel está en este mismo ZIP") + ": " + NAMES["en" if en else "es"]["paper"])
        add()
        add("AJUSTES")
        if not o["kerf"]:
            add("- SIN compensar: hay que añadir el kerf (lo que se come el láser). Díselo a quien corte.")
        else:
            add("- Deja «Kerf offset» en 0: ya está puesto en el dibujo.")
            add(f"- Ancho de corte puesto en el dibujo: {num(o['kerf'])} mm. " + ("Sale de tu prueba." if o["tested"] else "Es un valor de partida, sin medir en tu máquina. Corrígelo con la prueba."))
        add("- El archivo no lleva potencias ni velocidades: pruébalas en un recorte.")
    if fmt == "dxf":
        add("- Al importar el DXF elige milímetros. Si sale 25,4 veces más grande o más pequeño, es eso.")
    elif kind == "test":
        add("- Si la raya de 100 mm de la prueba mide 133, dile a tu programa que importe a 96 puntos por pulgada. Si mide 75, a 72.")
    add()
    add("DE DÓNDE SALEN ESTOS AVISOS")
    for a, u in SOURCES:
        L.append(f"- {T(a)}: {u}")
    add()
    add("Generado por Mech3D — Taller de aviones RC. Escala 1:1, medidas en mm.")
    return "\ufeff" + "\r\n".join(L) + "\r\n"


def notes_of(p):
    """Lo que el plano dice con palabras dentro de la pieza (aquí no se graba): biseles, cuñas, qué va dónde."""
    out = []
    for q in p["paths"]:
        if q["type"] == "text" and not q.get("role") and len(q["text"]) > 3 and q["text"] not in out:
            out.append(q["text"])
    return out


def face_of(p):
    """Qué cara mira al láser, dicho para quien arma. Vacío: el plano no lo dice con seguridad."""
    say = [q["text"] for q in p["paths"] if q["type"] == "text" and not q.get("role")]
    ref = {q.get("name") for q in p["paths"] if q["type"] == "ref"}
    if any("cara de dentro" in x or x.startswith("lija") for x in say) or ref & {"piso", "techo"} or box_folds(p, geo.arr(next(q["pts"] for q in p["paths"] if q["type"] == "cut" and q["closed"])))[0]:
        return "por dentro"
    if any(x.startswith("bisagra") and "por arriba" in x for x in say):
        return "arriba"
    return "" if p["mirror"] or any(q["type"] not in ("cut", "text") for q in p["paths"]) else "da igual"


def parts_csv(pl, o, files_of):
    en, s = i18n.lang() == "en", io.StringIO()
    w = csv.writer(s, delimiter="," if en else ";", lineterminator="\r\n")
    w.writerow([T(q) for q in ("Número", "Pieza", "Cantidad", "Largo (mm)", "Ancho (mm)", "Archivos", "Cara cortada", "Notas del plano", "Dónde va")])
    no = missing(pl)
    for p in sorted(pl["parts"], key=lambda p: p["num"]):
        at = "no es de espuma" if p["num"] in o["film"] else "no cabe" if p["num"] in no else ""
        w.writerow([p["num"], T(p["name"]), p["qty"], f"{max(p['dims']):.0f}", f"{min(p['dims']):.0f}", T(at) if at else " ".join(files_of.get(p["num"], [])),
                    "" if at else T(face_of(p)), " · ".join(T(x) for x in notes_of(p)), T(p["where"])])
    return "\ufeff" + s.getvalue()


def manifest(pl, o, files, kind, fmt):
    ops = TEST_OPS if kind == "test" else OPS
    q = [{"file": f["file"], "w": f["w"], "h": f["h"], "kerf": f["kerf"], "parts": f["n"], "paths": {n: sum(a == n for a, _, _ in f["items"]) for n, _, _ in ops},
          "sha256": hashlib.sha256(f["text"].encode("utf-8")).hexdigest()} for f in files]
    return json.dumps({"version": 1, "program": "Mech3D", "beta": True, "name": pl["name"], "hash": pl["hash"], "kind": kind, "format": fmt, "units": "mm", "material": "foamboard",
                       "thickness": o["t"], "machine": o["machine"], "bed": o["bed"], "board": o["board"], "tile": o["tile"], "kerf": o["kerf"], "slot_fit": o["fit"], "bevel": o["bevel"],
                       "layers": {n: h for n, h, _ in ops}, "files": q}, ensure_ascii=False, indent=1)


def zip_files(raw, kind="sheets", fmt="svg"):
    """(ZIP, planos). kind = «sheets» o «test»; fmt = «svg» o «dxf»."""
    pl, o = plans(raw)
    nm = NAMES["en" if i18n.lang() == "en" else "es"]
    files, todo = build(pl, o, kind, fmt)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nm["readme"], readme(pl, o, files, todo, kind, fmt))
        for f in files:
            z.writestr(f["file"], f["text"])
        if kind != "test":
            at = {}
            for n, sh in enumerate(cut_sheets(pl, o), start=1):
                num = f"{n:0{bl.digits(len(files))}d}"
                z.writestr(f"{nm['look']}/{nm['sheet']}_{num}.svg", fb.sheet_svg(sh, pl["name"]))
                for p in sh["parts"]:
                    if num not in at.setdefault(p["num"], []):
                        at[p["num"]].append(num)
            z.writestr(nm["list"], parts_csv(pl, o, at))
            hand = hand_sheets(pl, o)
            if hand:
                nums = {p["num"] for sh in hand for p in sh["parts"]}
                z.writestr(nm["paper"], fb.pdf_from_plans(dict(pl, sheets=hand, parts=[p for p in pl["parts"] if p["num"] in nums]), pl["foam"]["page"] if pl["foam"]["page"] != "Full" else "A4"))
        z.writestr("manifest.json", manifest(pl, o, files, kind, fmt))
    return bio.getvalue(), pl
