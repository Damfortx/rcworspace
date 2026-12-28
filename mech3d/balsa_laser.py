"""BALSA: SVG y DXF para la cortadora láser, cupón de prueba y ZIP (docs/avion/specs/balsa_spec.md §6). Encargo E3.

Sale de lo que ya enseña la página (`plans["sheets"]`, medidas nominales). El kerf se pone AQUÍ, una sola vez, al escribir. Y hacia arriba en todo menos al
escribir el SVG. Antes de entregar un ZIP se vuelve a leer cada archivo y se comprueba (`check`): si algo falla, error claro y no se entrega nada.
ezdxf sólo se importa al pedir DXF.
"""
import csv
import hashlib
import io
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from mech3d import balsa_geo as geo, i18n
from mech3d.i18n import T

OPS = [("MARK", "#000000", 7), ("CUT_IN", "#0000FF", 5), ("CUT_OUT", "#FF0000", 1)]      # orden = orden de trabajo
RANK = {n: i for i, (n, _, _) in enumerate(OPS)}
HEX = {n: h for n, h, _ in OPS}
NS = "{http://www.w3.org/2000/svg}"
MARGIN, GAP, BRIDGE = geo.RULES["sheet_margin"], 1.5, 0.6
COUPON = (110.0, 45.0)
MATS = ("balsa", "ply", "birch")
FILE = {"es": {"balsa": "balsa", "ply": "chopo", "birch": "abedul", "sheets": "planchas", "test": "prueba", "readme": "LEEME_PRIMERO.txt", "list": "lista_de_piezas.csv"},
        "en": {"balsa": "balsa", "ply": "liteply", "birch": "birch", "sheets": "sheets", "test": "test", "readme": "README_FIRST.txt", "list": "parts_list.csv"}}

# Letra de una sola línea: trazos en una rejilla de 4 × 6 (ancho 0,6 del alto).
GLYPH = {
    "0": ["14 02 04 16 36 44 42 30 10 02"], "1": ["15 26 20", "10 30"], "2": ["05 16 36 45 44 00 40"], "3": ["05 16 36 45 44 33 42 41 30 10 01", "33 23"],
    "4": ["30 36 02 42"], "5": ["46 06 03 33 42 41 30 10 01"], "6": ["45 36 16 05 01 10 30 41 42 33 03"], "7": ["06 46 10"],
    "8": ["13 04 05 16 36 45 44 33 13 02 01 10 30 41 42 33"], "9": ["01 10 30 41 45 36 16 05 04 13 43"],
    "A": ["00 26 40", "12 32"], "B": ["00 06 36 45 44 33 03", "33 42 41 30 00"], "C": ["45 36 16 05 01 10 30 41"], "D": ["00 06 26 44 42 20 00"],
    "E": ["46 06 00 40", "03 33"], "F": ["46 06 00", "03 33"], "G": ["45 36 16 05 01 10 30 41 43 23"], "H": ["00 06", "40 46", "03 43"], "I": ["10 30", "16 36", "20 26"],
    "J": ["01 10 20 31 36"], "K": ["00 06", "46 03 40"], "L": ["06 00 40"], "M": ["00 06 23 46 40"], "N": ["00 06 40 46"], "O": ["16 05 01 10 30 41 45 36 16"],
    "P": ["00 06 36 45 44 33 03"], "Q": ["16 05 01 10 30 41 45 36 16", "22 40"], "R": ["00 06 36 45 44 33 03", "23 40"], "S": ["45 36 16 05 04 13 33 42 41 30 10 01"],
    "T": ["06 46", "26 20"], "U": ["06 01 10 30 41 46"], "V": ["06 20 46"], "W": ["06 10 23 30 46"], "X": ["00 46", "06 40"], "Y": ["06 23 46", "23 20"],
    "Z": ["06 46 00 40"], "-": ["03 43"], ".": ["10 11 21 20 10"], ">": ["03 43", "25 43 21"], " ": []}
GLYPH["0"] = ["16 05 01 10 30 41 45 36 16", "12 34"]            # el cero, con raya: no se confunde con la O


def strokes(txt, x, y, size, angle=0):
    """Trazos abiertos [(n, 2)…] de un texto centrado en (x, y); angle 0 o 90 (de abajo arriba)."""
    out, u = [], x - size * (0.85 * len(txt) - 0.25) / 2
    for ch in txt.upper():
        for s in GLYPH.get(ch, GLYPH["-"]):
            q = np.array([(int(a), int(b)) for a, b in s.split()], float)
            P = np.c_[u + q[:, 0] * 0.15 * size, y - size / 2 + q[:, 1] * size / 6]
            out.append(np.c_[x - (P[:, 1] - y), y + P[:, 0] - x] if angle == 90 else P)
        u += 0.85 * size
    return out


# ------------------------------------------------------------------------------------------------------------ kerf
def crosses(P):
    """Pares de lados no vecinos que se cortan (contorno cerrado)."""
    A = geo.arr(P)
    B, n, bad = np.roll(A, -1, 0), len(A), 0
    lo, hi = np.minimum(A, B), np.maximum(A, B)
    o = np.argsort(lo[:, 0], kind="stable")                      # barrido en x: sólo se comparan lados que coinciden a lo largo
    A, B, lo, hi = A[o], B[o], lo[o], hi[o]
    end = np.searchsorted(lo[:, 0], hi[:, 0], side="right")
    m = np.maximum(0, end - np.arange(n) - 1)
    i = np.repeat(np.arange(n), m)
    j = np.arange(m.sum()) - np.repeat(np.r_[0, np.cumsum(m)[:-1]], m) + i + 1
    d = np.abs(o[i] - o[j])
    k = (lo[i, 1] <= hi[j, 1]) & (lo[j, 1] <= hi[i, 1]) & (d > 1) & (d < n - 1)
    i, j = i[k], j[k]
    c = lambda O, U, V: (U[:, 0] - O[:, 0]) * (V[:, 1] - O[:, 1]) - (U[:, 1] - O[:, 1]) * (V[:, 0] - O[:, 0])
    if len(i):
        bad = int(((c(A[i], B[i], A[j]) * c(A[i], B[i], B[j]) < 0) & (c(A[j], B[j], A[i]) * c(A[j], B[j], B[i]) < 0)).sum())
    return bad


def offset(P, d):
    """Contorno cerrado corrido d mm hacia fuera de lo que encierra (d < 0, hacia dentro), con esquinas a inglete; las muy agudas, chatas."""
    P = geo.arr(P)
    P = geo.ccw(P[np.hypot(*(P - np.roll(P, 1, 0)).T) > 1e-6])
    if abs(d) < 1e-9:
        return P
    e = np.roll(P, -1, 0) - P
    e /= np.hypot(*e.T)[:, None]
    n1 = np.c_[e[:, 1], -e[:, 0]]
    e0, n0 = np.roll(e, 1, 0), np.roll(n1, 1, 0)
    q = 1 + (n0 * n1).sum(1)
    miter = P + d * (n0 + n1) / np.maximum(q, 0.02)[:, None]
    sharp = (q < 0.125) & ((e0[:, 0] * e[:, 1] - e0[:, 1] * e[:, 0]) * d > 0)       # punta de menos de unos 29°
    out = []
    for i in range(len(P)):
        out += [P[i] + d * n0[i] + abs(d) * e0[i], P[i] + d * n1[i] - abs(d) * e[i]] if sharp[i] else [miter[i]]
    return geo.arr(out)


def tidy(P, short, tol=0.01):
    """Sin los puntos que sobran: los que hacen un lado de menos de `short` mm y se pueden quitar moviendo el borde menos de `tol` mm.
    Al correr el contorno, un lado más corto que lo que se corre se daría la vuelta junto a una esquina."""
    P = [tuple(q) for q in geo.arr(P)]
    i = 0
    while i < len(P) and len(P) > 3:
        n = len(P)
        a, c = P[i], P[(i + 1) % n]
        if math.hypot(a[0] - c[0], a[1] - c[1]) >= short:
            i += 1
            continue
        best = None
        for j in (i, (i + 1) % n):                               # de los dos extremos, el que menos se nota
            o, q, r = P[j - 1], P[j], P[(j + 1) % n]
            L = math.hypot(r[0] - o[0], r[1] - o[1])
            h = abs((r[0] - o[0]) * (q[1] - o[1]) - (r[1] - o[1]) * (q[0] - o[0])) / L if L > 1e-9 else 9.0
            best = min(best or (9.0, 0), (h, j))
        if best[0] < tol:
            P.pop(best[1])
            i = max(i - 1, 0)
        else:
            i += 1
    return geo.arr(P)


def _comp(P, d, what):
    """Contorno con el kerf puesto. Si se cruza consigo mismo, error: nunca un archivo malo."""
    Q = offset(tidy(P, max(0.05, 2.5 * abs(d))), d)
    if crosses(Q):
        raise ValueError(f"{what}: el contorno se cruza al descontar lo que se come el láser")
    return Q


def bridges(P, k):
    """Contorno abierto en 2–4 tramos: quedan puentes de 0,6 mm (el hueco dibujado lleva además el kerf), a media altura de los lados más largos."""
    Q = np.vstack([P, P[:1]])
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    n, g = (2 if L[-1] < 150 else 3 if L[-1] < 400 else 4), BRIDGE + k
    seg = np.diff(L)
    at = []
    for i in range(n):                                          # en cada cuarto del contorno, el lado más largo
        a, c = L[-1] * i / n, L[-1] * (i + 1) / n
        s0, s1 = np.maximum(L[:-1], a), np.minimum(L[1:], c)
        j = int(np.argmax(np.where(seg > 0, s1 - s0, -1)))
        if s1[j] - s0[j] < g + 0.4:
            continue
        at.append((s0[j] + s1[j]) / 2)
    if len(at) < 2:
        return None
    pt = lambda s: np.array([np.interp(s % L[-1], L, Q[:, 0]), np.interp(s % L[-1], L, Q[:, 1])])
    out = []
    for a, c in zip(at, at[1:] + [at[0] + L[-1]]):
        a, c = a + g / 2, c - g / 2
        LL = np.r_[L[:-1], L[:-1] + L[-1]]
        mid = [P[i % len(P)] for i in np.flatnonzero((LL > a + 1e-6) & (LL < c - 1e-6))]
        out.append(np.vstack([pt(a), *mid, pt(c)]))
    return out


# ------------------------------------------------------------------------------------------------------------ trazos de una plancha
def sheet_items(sh, k=0.0, tabs=False):
    """[(operación, puntos, cerrado)] en orden de trabajo, con el kerf `k` puesto en los cortes y nada en lo grabado."""
    items = []
    for p in sh["parts"]:
        who = f"{p['num']}{p['piece']} «{T(p['name'])}»"
        for q in p["paths"]:
            if q["type"] == "engrave":
                items.append(("MARK", geo.arr(q["pts"]), bool(q["closed"])))
            elif q["type"] == "text":
                items += [("MARK", s, False) for s in strokes(q["text"], *q["pts"][0], q["size"], q.get("angle", 0))]
            elif q["type"] == "cut":
                P = _comp(q["pts"], -k / 2 if q.get("hole") else k / 2, who)
                cut = bridges(P, k) if tabs and not q.get("hole") else None
                items += [("CUT_OUT", s, False) for s in cut] if cut else [("CUT_IN" if q.get("hole") else "CUT_OUT", P, True)]
    return sorted(items, key=lambda q: RANK[q[0]])


def coupon_items(t):
    """Prueba de 110 × 45 mm, SIN compensar: fila de 10 cuadros, siete ranuras A–G con su lengüeta y una raya grabada de 100 mm."""
    C = geo.DATA["coupon"]
    n, L, row = C["count"], C["letters"], C["row"]
    items = [("MARK", np.array([(5.0, 17.5), (105.0, 17.5)]), False)]
    for i, ch in enumerate(L):
        items += [("MARK", s, False) for s in strokes(ch, 9.0 + 12.0 * i, 22.5, 4.0)]
    items += [("CUT_IN", np.array([(5 + row / n * i, 3.0), (5 + row / n * i, 13.0)]), False) for i in range(1, n)]
    for i in range(len(L)):
        w = t + (i - len(L) // 2) * C["step"]
        items.append(("CUT_IN", geo.rect(9 + 12 * i - w / 2, 27.0, 9 + 12 * i + w / 2, 39.5), True))
    items.append(("CUT_OUT", geo.rect(5, 3, 105, 13), True))
    items.append(("CUT_OUT", geo.arr([(3, 15), (107, 15), (107, 24), (87, 24), (87, 42), (3, 42)]), True))
    items.append(("CUT_OUT", geo.rect(90, 27, 107, 39), True))                             # lengüeta: 12 mm de ancho, veta a lo largo
    return items


# ------------------------------------------------------------------------------------------------------------ escribir
def _n(v):
    s = f"{v:.3f}"
    return "0.000" if s == "-0.000" else s


def _g(v):
    return f"{v:.3f}".rstrip("0").rstrip(".")


def write_svg(items, W, H):
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{_g(W)}mm" height="{_g(H)}mm" viewBox="0 0 {_g(W)} {_g(H)}">']
    for op, hx, _ in OPS:
        out.append(f'<g id="{op}">')
        for o, P, closed in items:
            if o == op:
                d = "M" + " L".join(f"{_n(x)},{_n(H - y)}" for x, y in P) + (" Z" if closed else "")       # el SVG lleva la Y hacia abajo
                out.append(f'<path style="fill:none;stroke:{hx};stroke-width:0.025" d="{d}"/>')
        out.append("</g>")
    return "\n".join([*out, "</svg>", ""])


def write_dxf(items, W, H):
    import ezdxf
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"], doc.header["$MEASUREMENT"] = 4, 1
    for n, _, aci in OPS:
        doc.layers.add(n, color=aci)
    m = doc.modelspace()
    for op, _, aci in OPS:
        for o, P, closed in items:
            if o == op:
                m.add_lwpolyline([(round(float(x), 4), round(float(y), 4)) for x, y in P], close=closed, dxfattribs={"layer": op, "color": aci})
    s = io.StringIO()
    doc.write(s)
    return s.getvalue()


# ------------------------------------------------------------------------------------------------------------ volver a leer y comprobar
def _need(c, what):
    if not c:
        raise ValueError(what)


def read_svg(txt):
    """Lee como LaserGRBL: 96 ppp, viewBox separado por espacios, color sólo en style=. Devuelve (trazos con Y hacia arriba, ancho, alto)."""
    r = ET.fromstring(txt.encode("utf-8") if isinstance(txt, str) else txt)
    mm = lambda s: re.fullmatch(r"([\d.]+)mm", s or "")
    w, h = mm(r.get("width")), mm(r.get("height"))
    _need(r.tag == NS + "svg" and w and h, "SVG: el tamaño tiene que ir en mm")
    W, H = float(w[1]), float(h[1])
    vb = [float(v) for v in (r.get("viewBox") or "0").split(" ")]
    _need(len(vb) == 4 and vb[:2] == [0, 0] and abs(W - vb[2]) < 1e-9 and abs(H - vb[3]) < 1e-9, "SVG: 1 unidad tiene que ser 1 mm")
    _need([g.get("id") for g in r] == [n for n, _, _ in OPS], "SVG: capas")
    out, name = [], {h: n for n, h in HEX.items()}
    for g in r:
        _need(g.tag == NS + "g" and set(g.keys()) == {"id"}, "SVG: capa rara")
        for p in g:
            _need(p.tag == NS + "path" and set(p.keys()) == {"style", "d"} and not len(p), f"SVG: sobra {p.tag}")
            s = re.fullmatch(r"fill:none;stroke:(#[0-9A-F]{6});stroke-width:0\.025", p.get("style"))
            _need(s and name.get(s[1]) == g.get("id"), "SVG: color que no es el de su capa")
            d = p.get("d")
            _need(re.fullmatch(r"M-?\d+\.\d{3},-?\d+\.\d{3}( L-?\d+\.\d{3},-?\d+\.\d{3})+( Z)?", d), "SVG: trazo mal escrito")
            q = np.array(re.findall(r"-?\d+\.\d{3}", d), float).reshape(-1, 2)
            out.append((g.get("id"), np.c_[q[:, 0], H - q[:, 1]], d.endswith("Z")))
    return out, W, H


def read_dxf(txt):
    import ezdxf
    doc = ezdxf.read(io.StringIO(txt))
    _need(not doc.audit().errors, "DXF: con errores")
    _need(doc.dxfversion == "AC1015" and doc.header["$INSUNITS"] == 4 and doc.header["$MEASUREMENT"] == 1, "DXF: versión o unidades")
    aci, out = {n: c for n, _, c in OPS}, []
    for e in doc.modelspace():
        _need(e.dxftype() == "LWPOLYLINE" and e.dxf.layer in aci and e.dxf.color == aci[e.dxf.layer] == doc.layers.get(e.dxf.layer).color, "DXF: entidad, capa o color")
        out.append((e.dxf.layer, np.array([(x, y) for x, y in e.get_points("xy")], float), bool(e.closed)))
    return out


def _dist(Q, P, closed=True):
    """Distancia de cada punto Q al borde de P."""
    A, B = (P, np.roll(P, -1, 0)) if closed else (P[:-1], P[1:])
    e = B - A
    w = Q[:, None] - A
    t = np.clip((w * e).sum(-1) / np.maximum((e * e).sum(-1), 1e-18), 0, 1)
    return np.sqrt(((w - t[..., None] * e) ** 2).sum(-1).min(1))


def _join(items, k):
    """Con puentes: vuelve a cerrar los contornos de fuera (tramos seguidos separados por el hueco del puente)."""
    out, run = [], []
    for o, P, c in items:
        if o != "CUT_OUT" or c:
            out.append((o, P, c))
            continue
        run.append(P)
        d = np.hypot(*(run[0][0] - P[-1]))
        if len(run) > 1 and d <= BRIDGE + k + 0.01:
            gaps = [np.hypot(*(b[0] - a[-1])) for a, b in zip(run, run[1:])] + [d]
            if all(abs(g - BRIDGE - k) < 0.01 for g in gaps):
                out.append((o, np.vstack(run), True))
                run = []
    return out + [("CUT_OUT", P, False) for P in run]


def check(items, W, H, k=0.0, kind="sheets", tabs=False, gap=GAP):
    """Lo que está mal en unos trazos ya escritos y vueltos a leer ([] = todo bien). `k` = kerf que llevan puesto."""
    bad = []
    r = [RANK.get(o, 9) for o, _, _ in items]
    if r != sorted(r) or 9 in r:
        bad.append("orden de trabajo o capa desconocida")
    if any(not np.isfinite(P).all() or len(P) < 2 for _, P, _ in items):
        return bad + ["coordenadas que no son números"]
    items = _join(items, k) if tabs else items
    m, gap = MARGIN - 2 * k - 0.002, max(gap - 2 * k, 0.5)        # el kerf acerca los bordes k/2, y una punta aguda hasta 4 veces eso
    outs = [(i, P) for i, (o, P, c) in enumerate(items) if o == "CUT_OUT"]
    if not outs:
        bad.append("sin piezas")
    loose = [i for i, (o, _, c) in enumerate(items) if o != "MARK" and not c]
    if kind == "test":                                          # las 9 rayas que separan los cuadros
        rays = [i for i in loose if items[i][0] == "CUT_IN" and len(items[i][1]) == 2]
        if len(rays) != geo.DATA["coupon"]["count"] - 1:
            bad.append("la fila de cuadros no tiene sus rayas")
        loose = [i for i in loose if i not in rays]
    bad += [f"{i}: corte abierto" for i in loose]
    box = [(P.min(0), P.max(0)) for _, P, _ in items]
    of = {i: [i] for i, _ in outs}                              # pieza (contorno de fuera) → sus trazos
    for i, (o, P, c) in enumerate(items):
        lo, hi = box[i]
        if lo.min() < m or hi[0] > W - m or hi[1] > H - m:
            bad.append(f"{i}: fuera de la plancha")
        if c:
            if np.hypot(*(P - np.roll(P, 1, 0)).T).min() < 0.01:
                bad.append(f"{i}: lado de menos de 0,01 mm")
            if crosses(P):
                bad.append(f"{i}: se cruza consigo mismo")
        if o == "CUT_OUT":
            continue
        own = []
        for j, Q in outs:
            if (lo >= box[j][0] - 0.06).all() and (hi <= box[j][1] + 0.06).all():
                R = np.vstack([P, (P[:-1] + P[1:]) / 2])
                ok = geo.inside(R, Q)
                if ok.all() or not c and _dist(R[~ok], Q).max() <= 0.05:       # una marca puede acabar en el mismo borde
                    own.append(j)
        if len(own) != 1:
            bad.append(f"{i}: {o} no está dentro de una sola pieza")
        else:
            if o == "CUT_IN" and c and _dist(P, items[own[0]][1]).min() < 0.3:
                bad.append(f"{i}: agujero pegado al borde")
            of[own[0]].append(i)
    for j, ids in of.items():
        if _overlap([items[i] for i in ids]):
            bad.append(f"{j}: líneas repetidas o una encima de otra")
    for a in range(len(outs)):
        i, P = outs[a]
        for j, Q in outs[:a]:
            if (box[i][0] > box[j][1] + gap).any() or (box[j][0] > box[i][1] + gap).any():
                continue
            g = 0.0 if geo.inside(P[:1], Q)[0] or geo.inside(Q[:1], P)[0] else min(_dist(P, Q).min(), _dist(Q, P).min())
            if g < gap - 0.003:
                bad.append(f"piezas {j} y {i} a {g:.2f} mm")
    return bad


def _overlap(items):
    """¿Hay dos segmentos alineados que se pisen (enteros o a medias)?"""
    A = np.vstack([P if c else P[:-1] for _, P, c in items])
    B = np.vstack([np.roll(P, -1, 0) if c else P[1:] for _, P, c in items])
    e = B - A
    L = np.hypot(*e.T)
    A, e, L = A[L > 1e-9], e[L > 1e-9] / L[L > 1e-9][:, None], L[L > 1e-9]
    ang = np.arctan2(e[:, 1], e[:, 0]) % math.pi
    o = np.argsort(ang)
    A, e, L, ang = A[o], e[o], L[o], ang[o]
    A2, e2, L2, g2 = (np.concatenate([q, q]) for q in (A, e, L, ang))
    g2[len(A):] += math.pi                                       # los casi horizontales, por los dos lados
    n = len(A)
    end = np.searchsorted(g2, ang + 0.004, side="right")
    m = np.maximum(0, np.minimum(end, np.arange(n) + n) - np.arange(n) - 1)
    i = np.repeat(np.arange(n), m)
    j = np.arange(m.sum()) - np.repeat(np.r_[0, np.cumsum(m)[:-1]], m) + i + 1
    w = A2[j] - A2[i]
    off = np.abs(e2[i, 0] * w[:, 1] - e2[i, 1] * w[:, 0])
    k = off < 0.01
    i, j, w = i[k], j[k], w[k]
    s = (e2[i] * w).sum(1)
    t = s + (e2[i] * e2[j]).sum(1) * L2[j]
    return bool((np.minimum(L2[i], np.maximum(s, t)) - np.maximum(0, np.minimum(s, t)) > 0.05).any())


def _same(items, back):
    """Lo escrito, vuelto a leer, es lo que se quería (0,002 mm)."""
    return len(items) == len(back) and all(a[0] == b[0] and a[2] == b[2] and len(a[1]) == len(b[1]) and np.abs(a[1] - b[1]).max() < 0.002 for a, b in zip(items, back))


# ------------------------------------------------------------------------------------------------------------ ZIP
def thick(b, t, sep=","):
    """«3 mm» o, en pulgadas, «3,2 mm (1/8 in)»."""
    s = geo.num(t).replace(",", sep) + " mm"
    S = geo.DATA["sizes"]
    return s + (f" ({S['in_names'][S['in'].index(t)]} in)" if b.get("units") == "in" and t in S["in"] else "")


def _kfile(k):
    return f"k{round(k * 100):03d}"


def digits(n):
    """Cifras del número de archivo: con 100 planchas o más, tres; si no, el ordenador pone la 100 antes que la 99."""
    return max(2, len(str(n)))


def build(plans, kind="sheets", fmt="svg"):
    """[{file, text, items, w, h, mat, t, kerf, n, title}] con cada archivo ya comprobado."""
    b, nm = plans["balsa"], FILE["en" if i18n.lang() == "en" else "es"]
    todo = []
    if kind == "test":
        for q in {(s["mat"], s["t"]): 1 for s in plans["sheets"]}:
            todo.append((*q, *COUPON, 0.0, coupon_items(q[1]), 3, f"{nm['test']}_{nm[q[0]]}_{q[1]:g}mm"))
    else:
        for s in plans["sheets"]:
            k = float(b["kerf"].get(s["mat"], 0.0))
            try:
                it = sheet_items(s, k, b.get("tabs"))
            except ValueError as e:
                raise ValueError(f"plancha {s['index']}, pieza {e}") from None
            todo.append((s["mat"], s["t"], s["w"], s["h"], k, it, len(s["parts"]), f"{nm[s['mat']]}_{s['t']:g}mm_{math.floor(s['w'])}x{math.floor(s['h'])}_{_kfile(k)}"))
    if not todo:
        raise ValueError("este avión no tiene planchas")
    out = []
    for i, (mat, t, W, H, k, items, n, stem) in enumerate(todo, start=1):
        name = f"{nm[kind]}/{i:0{digits(len(todo))}d}_{stem}.{fmt}"
        if fmt == "svg":
            txt = write_svg(items, W, H)
            back, w, h = read_svg(txt)
            _need(abs(w - W) < 1e-6 and abs(h - H) < 1e-6, f"{name}: tamaño")
        else:
            txt = write_dxf(items, W, H)
            back = read_dxf(txt)
        bad = check(back, W, H, k, kind, kind != "test" and b.get("tabs")) + ([] if _same(items, back) else ["no coincide con lo pedido"])
        if bad:
            raise ValueError(f"{name}: " + "; ".join(bad[:4]))
        out.append({"file": name, "text": txt, "items": items, "w": W, "h": H, "mat": mat, "t": t, "kerf": k, "n": n})
    return out


def _missing(plans):
    return [p for p in plans["parts"] if not p["sheets"] and p["group"] != "coupon"]


def readme(plans, files, kind, fmt):
    """El LÉEME, línea a línea, en el idioma puesto. Los nombres de archivo van aparte de las frases, para no traducirlos."""
    b, L = plans["balsa"], []
    add = lambda s="": L.append(T(s) if s else "")
    wood = lambda f: T(geo.MATS[f["mat"]]["name"]) + " · " + thick(b, f["t"], "." if i18n.lang() == "en" else ",")
    L.append(f"{T(plans['name'])} — " + T("Balsa para láser"))
    add("Beta: son planos nuevos y faltan pruebas de corte. Empieza por la prueba y cuéntanos cómo te fue.")
    add()
    if kind == "test":
        add("QUÉ HACER CON LA PRUEBA")
        add("1. Corta un archivo con cada madera, con la misma potencia y velocidad que usarás en las planchas.")
        add("2. Mide la raya grabada: tiene que dar 100 mm.")
        add("3. Junta los 10 cuadros sin apretar y mide la fila entera.")
        add("4. Mete la lengüeta de canto en las ranuras A a G. Anota la que entra justa, sin forzar.")
        add("5. Escribe las dos respuestas en la página y descarga otra vez los archivos: todas las piezas se ajustan a tu máquina.")
        add("Estos archivos van sin compensar a propósito: así se mide lo que se come tu láser.")
    else:
        add("ANTES DE NADA: corta la prueba (se baja aparte, en la misma página) y escribe lo que midas.")
    add()
    add("QUÉ MADERA VA EN CADA ARCHIVO")
    for f in files:
        num = lambda v: f"{v:g}" if i18n.lang() == "en" else geo.num(v)
        L.append(f"- {f['file'].split('/')[-1]}: {wood(f)} · {num(f['w'])} × {num(f['h'])} mm" + (f" · {f['n']} " + T("piezas" if f["n"] > 1 else "pieza") if kind != "test" else ""))
    if kind != "test":
        n = round(b["table"][0] / next((f["w"] for f in files if f["mat"] == "balsa"), b["table"][0]))
        if len({f["w"] for f in files if f["mat"] == "balsa"}) == 1 and n > 1:
            add(f"Cada tabla de balsa se corta antes en {n} trozos iguales.")
        else:
            add("Corta antes la madera a la medida que dice cada archivo.")
        add("La veta de la madera va siempre a lo largo del archivo, de izquierda a derecha.")
        if b.get("bed") and b["bed"][1] > b["bed"][0]:
            add("Tu máquina es más alta que ancha: gira el dibujo y la madera 90 grados al abrirlo.")
    add()
    add("COLORES, EN ESTE ORDEN")
    add("1. Negro (MARK): marca, sin cortar.")
    add("2. Azul (CUT_IN): corta por dentro.")
    add("3. Rojo (CUT_OUT): corta por fuera.")
    add("En algunas máquinas de universidades o talleres el azul no corta: cambia el color en tu programa.")
    add()
    add("AJUSTES")
    if kind != "test":
        if any(f["kerf"] for f in files):
            add("- Deja «Kerf offset» en 0: ya está puesto en el dibujo.")
        else:
            add("- SIN compensar: hay que añadir el kerf (lo que se come el láser). Díselo a quien corte.")
        if b.get("tabs"):
            add("- Puentes: el borde rojo queda abierto en 2 a 4 sitios. Termina de cortar esos 0,6 mm con un cúter.")
    add("- El archivo no lleva potencias ni velocidades: pruébalas en un recorte.")
    if fmt == "dxf":
        add("- Al importar el DXF elige milímetros. Si sale 25,4 veces más grande o más pequeño, es eso.")
    else:
        add("- El dibujo tiene que medir lo mismo que dice el nombre del archivo.")
        add("- Si la raya de 100 mm de la prueba mide 133, dile a tu programa que importe a 96 puntos por pulgada. Si mide 75, a 72.")
    if any(f["mat"] == "birch" for f in files):
        add("- El abedul puede no cortarse con un láser de diodo de 5 W. Son pocas piezas y pequeñas: usa la plantilla en papel y una segueta.")
    miss = _missing(plans) if kind != "test" else []
    if miss:
        add()
        add("OJO: ESTAS PIEZAS NO CABEN Y NO ESTÁN EN LOS ARCHIVOS")
        L.extend(f"- {p['num']} · {T(p['name'])}" for p in miss)
    add()
    add("SEGURIDAD")
    add("- Nunca cortes PVC ni vinilo con láser: sueltan gases venenosos. El foamboard se prende con facilidad: tiene sus propios avisos.")
    add("- No dejes la máquina sola: la balsa se prende con facilidad. Ten un extintor a mano.")
    add("- Saca el humo a la calle y usa las gafas de tu láser.")
    add()
    add("Generado por Mech3D — Taller de aviones RC. Escala 1:1, medidas en mm.")
    return "\ufeff" + "\r\n".join(L) + "\r\n"


def parts_csv(plans):
    """Lista de piezas para una hoja de cálculo (punto y coma, con BOM: Excel la abre bien)."""
    s = io.StringIO()
    en = i18n.lang() == "en"
    w = csv.writer(s, delimiter="," if en else ";", lineterminator="\r\n")
    dec = lambda v: f"{v:g}" if en else geo.num(v)
    w.writerow([T(q) for q in ("Número", "Pieza", "Cantidad", "Madera", "Grosor (mm)", "Largo (mm)", "Ancho (mm)", "Trozos", "Archivos")])
    for p in sorted(plans["parts"], key=lambda p: p["num"] or 0):
        w.writerow([p["num"], T(p["name"]), p["qty"], T(geo.MATS[p["mat"]]["name"]), dec(p["t"]), dec(p["size"][0]), dec(p["size"][1]),
                    " ".join(p["pieces"]), " ".join(f"{i:0{digits(len(plans['sheets']))}d}" for i in p["sheets"])])
    return "\ufeff" + s.getvalue()


def manifest(plans, files, kind, fmt):
    q = []
    for f in files:
        cut = lambda *o: round(sum(geo.length(P, c) for op, P, c in f["items"] if op in o) / 1000, 3)
        q.append({"file": f["file"], "mat": f["mat"], "t": f["t"], "w": f["w"], "h": f["h"], "kerf": f["kerf"], "parts": f["n"],
                  "paths": {n: sum(o == n for o, _, _ in f["items"]) for n, _, _ in OPS}, "cut_m": cut("CUT_IN", "CUT_OUT"), "mark_m": cut("MARK"),
                  "sha256": hashlib.sha256(f["text"].encode("utf-8")).hexdigest()})
    b = plans["balsa"]
    return json.dumps({"version": 1, "program": "Mech3D", "beta": True, "name": plans["name"], "hash": plans["hash"], "kind": kind, "format": fmt, "units": "mm",
                       "machine": b["machine"], "bed": b["bed"], "kerf": b["kerf"], "tabs": bool(b.get("tabs")), "layers": {n: h for n, h, _ in OPS}, "files": q},
                      ensure_ascii=False, indent=1)


def _zip(plans, kind, fmt):
    files = build(plans, kind, fmt)
    nm = FILE["en" if i18n.lang() == "en" else "es"]
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nm["readme"], readme(plans, files, kind, fmt))
        for f in files:
            z.writestr(f["file"], f["text"])
        if kind != "test":
            z.writestr(nm["list"], parts_csv(plans))
        z.writestr("manifest.json", manifest(plans, files, kind, fmt))
    return bio.getvalue()


def zip_svg(plans, kind="sheets"):
    """ZIP con los SVG: kind = «sheets» (planchas) o «test» (cupón). plans = balsa.plans(raw)."""
    return _zip(plans, kind, "svg")


def zip_dxf(plans, kind="sheets"):
    return _zip(plans, kind, "dxf")
