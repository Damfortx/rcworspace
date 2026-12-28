"""BALSA: plantillas para cúter y plano de montaje a escala real (docs/avion/specs/balsa_spec.md §6.6). Encargo E3.

PDF escrito a mano con el lienzo de foamboard (`fb._Canvas`, en mm). Sin kerf: son las medidas nominales. En todas las hojas hay una regla de 100 mm a lo
ancho y otra a lo alto; el cuadro entero de 100 × 100 va en la portada y en las hojas donde cabe sin tapar nada.
"""
import math

import numpy as np

from mech3d import balsa_geo as geo, balsa_sheets as bs, foamboard as fb, i18n
from mech3d.balsa_laser import thick
from mech3d.i18n import T

PT = fb.PT
EDGE, HEAD, FOOT, OV = 8.0, 10.0, 12.0, 10.0                    # margen de la hoja, cabecera, pie y solape (mm)
CELL = 2.0                                                      # celda del acomodo en papel
GREEN, PINK, GREY, INK = (0.0, 0.45, 0.2), (0.8, 0.1, 0.6), (0.45, 0.45, 0.45), (0.0, 0.0, 0.0)
STYLE = {"cut": (INK, 0.2, None), "mark": ((0.1, 0.3, 0.85), 0.2, (2.0, 1.2)), "ref": (GREY, 0.12, (1.2, 1.2)), "skin": ((0.75, 0.5, 0.1), 0.15, (4.0, 1.5)),
         "stick": ((0.55, 0.33, 0.1), 0.2, None), "rod": ((0.0, 0.0, 0.0), 0.3, None), "axis": ((0.7, 0.0, 0.0), 0.15, (6.0, 1.5, 1.0, 1.5))}


# ------------------------------------------------------------------------------------------------------------ textos
class Said(str):
    """Texto ya traducido: no se vuelve a traducir (ni sus trozos, cuando va en varias líneas)."""


def tr(s):
    return s if isinstance(s, Said) else Said(T(s))


def put(cv, x, y, s, *a, width=None, **k):
    """cv.text traduciendo una sola vez la frase entera; con `width`, recortada a ese ancho."""
    s = tr(s)
    with i18n.use("es"):
        cv.text(x, y, fb._trunc(s, a[0], width) if width else s, *a, **k)


def sep():
    return "." if i18n.lang() == "en" else ","


def num(v):
    return f"{v:g}".replace(".", sep())


def tw(s, size):
    s = tr(s)
    with i18n.use("es"):
        return fb._tw(s, size)


def wrap(s, size, w):
    s = tr(s)
    with i18n.use("es"):
        return [Said(q) for q in fb._wrap(s, size, w)]


# ------------------------------------------------------------------------------------------------------------ una figura: trazos en mm que luego se reparten en hojas
class Fig:
    def __init__(self, title, note=""):
        self.title, self.note, self.lines, self.texts, self.badges, self.arrows = title, note, [], [], [], []

    def line(self, P, style="cut", closed=False, fill=None):
        P = geo.arr(P)
        if len(P) > 1:
            self.lines.append((P, style, closed, fill))

    def text(self, x, y, s, size=2.6, angle=0.0, align="l", bold=False, rgb=(0.1, 0.1, 0.1)):
        self.texts.append((x, y, s, size, angle, align, bold, rgb))

    def badge(self, x, y, s, r=2.6):
        self.badges.append((x, y, str(s), r))

    def close(self, pad=4.0):
        """Lleva la figura a (0, 0) y guarda su tamaño."""
        B = [P for P, *_ in self.lines] + [np.array([(x - r, y - r), (x + r, y + r)]) for x, y, _, r in self.badges]
        for x, y, s, size, a, al, *_ in self.texts:
            w = tw(s, size)
            u = {"l": (0, w), "c": (-w / 2, w / 2), "r": (-w, 0)}[al]
            B.append(np.array([(x + k * math.cos(math.radians(a)), y + k * math.sin(math.radians(a)) + v) for k in u for v in (-size / 2, size / 2)]))
        V = np.vstack(B)
        lo, hi = V.min(0) - pad, V.max(0) + pad
        self.lines = [(P - lo, *q) for P, *q in self.lines]
        self.texts = [(x - lo[0], y - lo[1], *q) for x, y, *q in self.texts]
        self.badges = [(x - lo[0], y - lo[1], *q) for x, y, *q in self.badges]
        self.lo, (self.w, self.h) = lo, (float(q) for q in hi - lo)
        ink = [bs._dense(P, 3.0) if c else np.vstack([np.linspace(a, b, max(2, int(np.hypot(*(b - a)) / 3) + 1)) for a, b in zip(P[:-1], P[1:])]) for P, _, c, _ in self.lines]
        self.ink = np.vstack([*ink, *[[(x, y)] for x, y, *_ in self.texts + self.badges]])
        return self

    def draw(self, cv, tx=0.0, ty=0.0, w=1e9, h=1e9, k=1.0):
        cur = None
        for P, st, c, fill in self.lines:
            lo, hi = P.min(0), P.max(0)
            if hi[0] < tx or lo[0] > tx + w or hi[1] < ty or lo[1] > ty + h:
                continue
            if cur != st:
                cur = st
                rgb, wd, dash = STYLE[st]
                cv.color(rgb)
                cv.width(wd)
                cv.raw("[" + " ".join(f"{v * k * PT:.3f}" for v in dash or ()) + "] 0 d")
            if fill:
                cv.color(fill, fill=True)
            cv.poly((P - (tx, ty)) * k, c, "B" if fill else None)
        cv.raw("[] 0 d")
        if k < 0.99:
            return
        for x, y, s, r in self.badges:
            if tx - 5 < x < tx + w + 5 and ty - 5 < y < ty + h + 5:
                fb._badge(cv, x - tx, y - ty, r, s, r * (1.15 if len(s) < 3 else 0.85))
        for x, y, s, size, a, al, bold, rgb in self.texts:
            put(cv, x - tx, y - ty, s, size, a, al, bold, rgb)


# ------------------------------------------------------------------------------------------------------------ hojas
class Book:
    def __init__(self, name, page):
        self.name, self.full = T(name), page == "Full"
        self.pw, self.ph = fb.PAGES["A4"] if self.full else fb.PAGES.get(page, fb.PAGES["A4"])
        self.pages = []                                         # [(ancho, alto, lienzo, cabecera, pie)]

    def win(self, land):
        w, h = (self.ph, self.pw) if land else (self.pw, self.ph)
        return w - 2 * EDGE, h - 2 * EDGE - HEAD - FOOT

    def page(self, w, h, head, sub=""):
        """Hoja nueva, con cabecera y reglas de 100 mm. La ventana de dibujo empieza en (EDGE, EDGE + FOOT)."""
        cv = fb._Canvas()
        room = w - 2 * EDGE - 106
        put(cv, EDGE + 2, h - EDGE - 3, head, 3.6, 0, "l", bold=True, width=room)
        put(cv, EDGE + 2, h - EDGE - 7.4, Said(f"{self.name} · {tr(sub)}" if sub else self.name), 2.3, 0, "l", width=room)
        x, y = w - EDGE - 100, h - EDGE - 7
        cv.raw("% regla de control de 100 mm")
        cv.color(GREEN)
        cv.width(0.25)
        cv.raw("[] 0 d")
        cv.poly([(x, y), (x + 100, y)])
        for i in range(11):
            cv.poly([(x + 10 * i, y), (x + 10 * i, y + (2.5 if i % 5 else 4))])
        put(cv, x + 50, y + 5.2, "MIDE ESTO: debe dar 100 mm", 2.4, bold=True, rgb=GREEN)
        x, y = EDGE - 2.5, EDGE + FOOT + 5
        cv.poly([(x, y), (x, y + 100)])
        for i in range(11):
            cv.poly([(x, y + 10 * i), (x + (1.0 if i % 5 else 2), y + 10 * i)])
        put(cv, EDGE + 2, EDGE + 7.5, "Imprime al 100 %, sin ajustar a la página. La regla de arriba y la del lado izquierdo miden 100 mm.", 2.3, 0, "l", rgb=GREEN)
        self.pages.append((w, h, cv))
        return cv

    def corners(self, cv, w, h, ww, wh):
        cv.color(INK)
        cv.width(0.2)
        cv.raw("[] 0 d")
        for x, y, sx, sy in ((EDGE, EDGE + FOOT, -1, -1), (EDGE + ww, EDGE + FOOT, 1, -1), (EDGE, EDGE + FOOT + wh, -1, 1), (EDGE + ww, EDGE + FOOT + wh, 1, 1)):
            cv.poly([(x + sx * 1.5, y), (x + sx * 6, y)])
            cv.poly([(x, y + sy * 1.5), (x, y + sy * 6)])

    def grid(self, f):
        """Cómo se reparte la figura: {land, nc, nr, ww, wh, use: {(fila, columna)}}, con la orientación que gasta menos hojas. Las hojas sin nada no salen."""
        if self.full:
            return {"land": False, "nc": 1, "nr": 1, "ww": max(f.w, 200.0), "wh": max(f.h, 130.0), "use": {(0, 0)}, "ov": 0.0}
        best = None
        for land in (False, True):
            ww, wh = self.win(land)
            nc, nr = fb._tiles(f.w, f.h, ww, wh, OV)
            use = {(r, c) for r in range(nr) for c in range(nc) if self._ink(f, ww, wh, r, c)}
            if best is None or len(use) < len(best["use"]):
                best = {"land": land, "nc": nc, "nr": nr, "ww": ww, "wh": wh, "use": use, "ov": OV}
        return best

    @staticmethod
    def _at(f, ww, wh, r, c, ov=OV):
        return c * (ww - ov), f.h - wh - r * (wh - ov)           # fila A = arriba

    def _ink(self, f, ww, wh, r, c):
        x, y = self._at(f, ww, wh, r, c)
        Q = f.ink
        return bool(((Q[:, 0] > x) & (Q[:, 0] < x + ww) & (Q[:, 1] > y) & (Q[:, 1] < y + wh)).any())

    def tiles(self, f):
        """Las hojas de una figura grande, con cruces de unión y solape de 10 mm."""
        g = self.grid(f)
        ww, wh, nc, nr, ov = g["ww"], g["wh"], g["nc"], g["nr"], g["ov"]
        w, h = ww + 2 * EDGE, wh + 2 * EDGE + HEAD + FOOT
        for r, c in sorted(g["use"]):
            lab = f"{fb._row_label(r)}{c + 1}"
            sub = f"Fila {fb._row_label(r)}/{fb._row_label(nr - 1)} · columna {c + 1}/{nc} · escala 1:1 · solape {ov:g} mm" if nc * nr > 1 else "escala 1:1"
            tail = f" · {tr('Hoja')} {lab}" if nc * nr > 1 else ""
            head, room = tr(f.title), w - 2 * EDGE - 106
            if tw(Said(head + tail), 3.6) > room:                # un título largo se acorta él: la letra de la hoja tiene que verse, sin ella no se sabe cómo unirlas
                head = fb._trunc(head, 3.6, room - tw(Said(tail), 3.6))
            cv = self.page(w, h, Said(head + tail), sub)
            if f.note:
                put(cv, EDGE + 2, EDGE + 3.5, f.note, 2.3, 0, "l")
            tx, ty = self._at(f, ww, wh, r, c, ov)
            if self.full:
                ty = 0.0
            cv.raw("q")
            cv.rect(EDGE, EDGE + FOOT, ww, wh, "W n")
            cv.raw(f"1 0 0 1 {EDGE * PT:.3f} {(EDGE + FOOT) * PT:.3f} cm")
            f.draw(cv, tx, ty, ww, wh)
            cv.color(PINK)
            cv.width(0.2)
            cv.raw("[] 0 d")
            marks = [(q * (ww - ov) + ww - ov / 2, ty + k * wh) for q in range(nc - 1) for k in (0.2, 0.8)]
            marks += [(tx + k * ww, f.h - wh - q * (wh - ov) + ov / 2) for q in range(nr - 1) for k in (0.2, 0.8)]
            for x, y in marks:
                u, v = x - tx, y - ty
                if 0 <= u <= ww and 0 <= v <= wh:
                    cv.poly([(u - 4, v), (u + 4, v)])
                    cv.poly([(u, v - 4), (u, v + 4)])
                    cv.poly(geo.circle(u, v, 2.2, 16), True)
            cv.raw("[1.5 1.5] 0 d")
            nxt = lambda a, b: (a, b) in g["use"]
            if nxt(r, c + 1):
                cv.poly([(ww - ov, 0), (ww - ov, wh)])
                put(cv, ww - ov / 2, wh / 2, f"solape con {fb._row_label(r)}{c + 2}", 2.4, 90, rgb=PINK)
            if nxt(r + 1, c):
                cv.poly([(0, ov), (ww, ov)])
                put(cv, ww / 2, ov / 2, f"solape con {fb._row_label(r + 1)}{c + 1}", 2.4, 0, rgb=PINK)
            cv.raw("Q")
            self.corners(cv, w, h, ww, wh)
            self.square(cv, f.ink - (tx, ty), ww, wh)

    @staticmethod
    def square(cv, ink, ww, wh):
        """El cuadro de control de 100 mm, si hay sitio libre."""
        for x in np.arange(ww - 104, 3, -10):
            for y in np.arange(10, wh - 104, 10):
                if not ((ink[:, 0] > x - 4) & (ink[:, 0] < x + 104) & (ink[:, 1] > y - 10) & (ink[:, 1] < y + 104)).any():
                    return fb._control_square(cv, EDGE + x, EDGE + FOOT + y, opaque=False)

    def bytes(self, title):
        n = len(self.pages)
        out = []
        for i, (w, h, cv) in enumerate(self.pages, start=1):
            put(cv, w - EDGE - 2, EDGE + 7.5, f"Página {i} de {n}", 2.4, 0, "r")
            put(cv, w - EDGE - 2, EDGE + 3.5, "Mech3D — Taller de aviones RC · Beta", 2.2, 0, "r", rgb=GREY)
            out.append((w * PT, h * PT, cv.data()))
        d = fb._pdf_doc(out)
        # el título del documento, del mismo largo que el de foamboard para no mover la tabla de posiciones
        old, new = fb._pdf_str("Planos de foamboard"), fb._pdf_str(title)
        d = d.replace(b"/Title (" + old + b")", b"/Title (" + new[:len(old)].ljust(len(old)) + b")", 1)
        return d.replace(b"mech3d/foamboard.py", b"mech3d/balsa_pdf.py", 1)


class Flow:
    """Texto corrido en una o varias hojas."""

    def __init__(self, book, head):
        self.b, self.head, self.y, self.cv = book, head, -1.0, None
        self.x, self.w = EDGE + 2, book.pw - 2 * EDGE - 2

    def need(self, h):
        if self.cv is None or self.y - h < EDGE + FOOT:
            self.cv = self.b.page(self.b.pw, self.b.ph, self.head)
            self.y = self.b.ph - EDGE - HEAD - 4
        return self.cv

    def title(self, s):
        self.need(20)
        self.y -= 3
        put(self.cv, self.x, self.y, s, 3.8, 0, "l", bold=True)
        self.y -= 6

    def para(self, s, size=2.9, dx=0.0, x=None, w=None, bold=False):
        x, w = self.x if x is None else x, self.w if w is None else w
        for ln in wrap(s, size, w - dx):
            put(self.need(size * 1.4), x + dx, self.y, ln, size, 0, "l", bold=bold)
            self.y -= size * 1.4
        self.y -= 0.6


# ------------------------------------------------------------------------------------------------------------ plantillas para cúter
def _copies(p):
    if p.qty == 1:
        return "1 pieza"
    return f"{p.qty} piezas: {p.qty // 2} así y {p.qty // 2} con la hoja al revés" if p.mirror else f"{p.qty} piezas iguales"


def _template(p, piece, out, holes, marks, b):
    """Una pieza con su letrero debajo: (figura, celdas). x = veta."""
    f = Fig(Said(f"{p.num}{piece} · {T(p.name)}"))
    lo, hi = out.min(0), out.max(0)
    f.line(out, "cut", True)
    for h in holes:
        f.line(h, "cut", True)
    for q, c in marks:
        f.line(q, "mark", c)
    if not piece:
        for q, c in p.refs:
            f.line(q, "ref", c)
    n = f"{p.num}{piece}"
    N = geo.notes(p, out)
    for q, txt, h in N:
        f.text(q[0], q[1], txt, geo.NOTE, align="c")
    at = bs.label_at(out, [*holes, *(geo.rect(*(q - h), *(q + h)) for q, _, h in N)], marks, 5.2, 5.2)
    if at is not None:
        f.badge(at[0], at[1], n)
    name = Said(f"{n} · {T(p.name)}" + (f" ({T('trozo')} {piece})" if piece else ""))
    L = [(name, 2.8, True), (Said(f"{T(geo.MATS[p.mat]['name'])} {thick(b, p.t, sep())} · {T(_copies(p))}"), 2.4, False)]
    w = max(float(hi[0] - lo[0]), 52.0)
    rows = [(ln, s, k) for t, s, k in L for ln in wrap(t, s, w)]
    y = float(lo[1]) - 4.5
    f.line([(lo[0], y), (lo[0] + 14, y)], "stick")                 # flecha de la veta
    for x, s in ((lo[0], 1), (lo[0] + 14, -1)):
        f.line([(x + 2.2 * s, y + 1.1), (x, y), (x + 2.2 * s, y - 1.1)], "stick")
    f.text(lo[0] + 16, y, "veta", 2.4)
    y -= 4.0
    wide = 24.0
    for ln, s, k in rows:
        f.text(lo[0], y, ln, s, bold=k)
        wide = max(wide, tw(ln, s))
        y -= s * 1.35
    cap = geo.rect(lo[0] - 1, y, lo[0] + wide + 2, lo[1] - 2)
    f.close(1.0)
    return f, out - f.lo, cap - f.lo


def _turn90(f):
    """La misma figura girada 90°."""
    q = lambda P: np.c_[f.h - geo.arr(P)[:, 1], geo.arr(P)[:, 0]]
    g = Fig(f.title, f.note)
    g.lines = [(q(P), *r) for P, *r in f.lines]
    g.texts = [(f.h - y, x, s, size, a + 90, *r) for x, y, s, size, a, *r in f.texts]
    g.badges = [(f.h - y, x, *r) for x, y, *r in f.badges]
    g.w, g.h, g.ink = f.h, f.w, q(f.ink)
    return g


def _pile(F, H):
    """Las piezas largas que no caben en una hoja, unas encima de otras mientras entren en el alto H: comparten hojas."""
    out = []
    for f in sorted(F, key=lambda f: -f.w):
        g = next((g for g in out if g[1] + f.h <= H), None)
        if g is None:
            out.append([[f], f.h])
        else:
            g[0].append(f)
            g[1] += f.h
    res = []
    for q, _ in out:
        if len(q) == 1:
            res.append(q[0])
            continue
        g, y = Fig(Said(f"{T('Piezas')} " + ", ".join(f.title.split(" ")[0] for f in q))), 0.0
        for f in q[::-1]:
            g.lines += [(P + (0, y), *r) for P, *r in f.lines]
            g.texts += [(a, b + y, *r) for a, b, *r in f.texts]
            g.badges += [(a, b + y, *r) for a, b, *r in f.badges]
            y += f.h
        res.append(g.close(0.0))
    return res


def _templates(plans, model, book):
    b = plans["balsa"]
    small, big = [], []
    lim = (1000.0, 600.0) if book.full else None
    wins = [lim] if lim else [book.win(False), book.win(True)]
    parts = [p for p in model.parts if len(p.out)]
    for p in sorted(parts, key=lambda p: p.num or 0):
        for pc, out, holes, marks in p.pieces or [("", p.out, p.holes, p.marks)]:
            f, body, cap = _template(p, pc, out, holes, marks, b)
            fits = [any(w <= W and h <= H for w, h in ((f.w, f.h), (f.h, f.w))) for W, H in wins]
            (small if any(fits) else big).append((f, body, cap, (p.num or 0, pc)))
    best = None
    for order in ([wins, wins[::-1]] if len(wins) > 1 else [wins]):      # primero en una orientación; lo que no quepa, en la otra
        res, todo = [], small
        for W, H in order:
            nx, ny = int(W // CELL), int(H // CELL)
            items, later = [], []
            for q in todo:
                f, body, cap, n = q
                opts = []
                for r, w, h in ((0, f.w, f.h), (90, f.h, f.w)):
                    if w > nx * CELL or h > ny * CELL:
                        continue
                    shape = (math.ceil(w / CELL - 1e-6), math.ceil(h / CELL - 1e-6))
                    C = [np.c_[f.h - e[:, 1], e[:, 0]] if r else e for e in (body, cap)]
                    core = bs.raster(C[0], CELL, shape=shape) | bs.raster(np.clip(C[1], 0, (w, h)), CELL, shape=shape)
                    opts.append((r, core, bs._dilate(core, 2), {}))
                if opts:
                    items.append({"opts": opts, "cells": int(opts[0][1].sum()), "w": f.w, "h": f.h, "n": n, "f": f})
                else:
                    later.append(q)
            res += [(W, H, q.put) for q in bs._best(items, nx, ny, 2, bs.TRIES[:1])] if items else []
            todo = later
        if best is None or len(res) + 4 * len(todo) < len(best[0]) + 4 * len(best[1]):
            best = (res, todo)
    res, rest = best[0], [q[0] for q in best[1]]
    for W, H, some in res:
        w, h = W + 2 * EDGE, H + 2 * EDGE + HEAD + FOOT
        cv = book.page(w, h, "Plantillas", Said(f"{T('Piezas')} " + ", ".join(f"{q[0]['n'][0]}{q[0]['n'][1]}" for q in sorted(some, key=lambda q: q[0]["n"]))))
        put(cv, EDGE + 2, EDGE + 3.5, "Pega la hoja con pegamento de barra que se quite, pon la flecha a lo largo de la veta y corta con varias pasadas suaves.", 2.3, 0, "l")
        ink = [np.zeros((0, 2))]
        cv.raw("q")
        cv.raw(f"1 0 0 1 {EDGE * PT:.3f} {(EDGE + FOOT) * PT:.3f} cm")
        for it, r, ix, iy in some:
            f = _turn90(it["f"]) if r else it["f"]
            f.draw(cv, -ix * CELL, -iy * CELL)
            ink.append(f.ink + (ix * CELL, iy * CELL))
        cv.raw("Q")
        book.square(cv, np.vstack(ink), W, H)
    for f in _pile([q[0] for q in big] + rest, wins[-1][1]):
        f.note = "Une las hojas por las cruces y pega el solape antes de cortar."
        book.tiles(min((f, _turn90(f)), key=lambda q: len(book.grid(q)["use"])))


# ------------------------------------------------------------------------------------------------------------ plano de montaje
def hull(P):
    """Envolvente convexa (n, 2)."""
    P = sorted(set(map(tuple, np.round(geo.arr(P), 4).tolist())))
    if len(P) < 3:
        return geo.arr(P)

    def half(Q):
        out = []
        for q in Q:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (q[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (q[0] - out[-2][0]) <= 1e-9:
                out.pop()
            out.append(q)
        return out[:-1]
    return geo.arr(half(P) + half(P[::-1]))


def _solids(p):
    """[(contornos, colocación, w0, w1)] de lo plano o curvado, y las chapas sueltas (Shell)."""
    A = [([p.out, *p.holes], m, 0.0, p.tr) for m, _ in p.frames]
    A += [(s.C, s.m, s.w0, s.w1) for s in p.extra if hasattr(s, "C")]
    return A, [s for s in p.extra if hasattr(s, "A") and hasattr(s, "B")]


def _view(f, p, to, eye, style="cut"):
    """Dibuja una pieza en la figura vista desde `eye` (vector del avión); to = puntos del avión → plano. Devuelve los puntos dibujados."""
    done = []
    A, shells = _solids(p)
    for C, m, w0, w1 in A:
        curved = len(getattr(m, "s", ())) > 0
        N = m.pos(0.0, 0.0, 1.0) - m.pos(0.0, 0.0, 0.0) if not curved else np.array([0, 1.0, 0]) if m.axis == "side" else np.array([0, 0, 1.0])
        if abs(N @ eye) > 0.5:                                  # de frente: su contorno
            w = w1 if N @ eye > 0 else w0
            for i, c in enumerate(C):
                q = bs._dense(c, 5.0) if curved else geo.arr(c)
                q = to(m.pos(q[:, 0], q[:, 1], w))
                f.line(q, style, True)
                done.append(q) if i == 0 else None
        elif curved:                                            # de canto y curvada: una banda
            u = np.unique(bs._dense(C[0], 5.0)[:, 0])
            q = to(np.vstack([m.pos(u, 0 * u, w0), m.pos(u[::-1], 0 * u, w1)]))
            f.line(q, style, True)
            done.append(q)
        else:                                                   # de canto: una tira
            q = hull(to(np.vstack([m.pos(C[0][:, 0], C[0][:, 1], w) for w in (w0, w1)])))
            f.line(q, style, True)
            done.append(q)
            for k, c in p.marks:
                if p.group in ("rib", "web") and not c and len(k) == 2 and p.t > 0 and C[0] is p.out:
                    foot = hull(to(np.vstack([m.pos(k[:, 0], k[:, 1], w) for w in (w0, w1)])))
                    if len(foot) > 2 and np.ptp(foot, axis=0).max() > 5:
                        f.line(foot, style, True, fill=(0.85, 0.88, 0.95))
    for s in shells:
        q = to(np.vstack([s.A[0], s.A[1:-1, -1], s.A[-1][::-1], s.A[1:-1, 0][::-1]]))
        f.line(q, "skin", True)
        done.append(q)
    return np.vstack(done) if done else None


def _stick(f, s, to, clip=False):
    P = np.asarray(s.P, float)
    if clip and P[:, 1].min() < 0 < P[:, 1].max() and len(P) == 2:
        a, b = P[np.argsort(P[:, 1])]
        P = np.array([a + (b - a) * (0 - a[1]) / (b[1] - a[1]), b])
    if s.d:
        q = to(P)
        for a, c in zip(q[:-1], q[1:]):
            d = (c - a) / max(np.hypot(*(c - a)), 1e-9)
            n = np.array([-d[1], d[0]]) * s.d / 2
            f.line(np.vstack([a + n, c + n, c - n, a - n]), "rod", True, fill=(0.8, 0.82, 0.85))
        return q
    V = to(geo.Bar(P, s.sec[0], s.sec[1], s.wide).mesh()[0]).reshape(-1, 4, 2)
    q = to(P)
    d = np.gradient(q, axis=0)
    n = np.c_[-d[:, 1], d[:, 0]] / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    k = ((V - q[:, None]) * n[:, None]).sum(-1)
    f.line(np.vstack([q + n * k.max(1)[:, None], (q + n * k.min(1)[:, None])[::-1]]), "stick", True)
    return q


def _center(p):
    """Centro de la pieza (o listón) en el avión, lado derecho."""
    if isinstance(p, geo.Stick):
        return np.asarray(p.P, float).mean(0)
    A, shells = _solids(p)
    if A:
        C, m, w0, w1 = A[0]
        c = (C[0].min(0) + C[0].max(0)) / 2
        return m.pos(c[0], c[1], (w0 + w1) / 2)
    return shells[0].A.reshape(-1, 3).mean(0) if shells else None


def _where(model):
    """Reparte piezas y listones entre ala, cuerpo y cola: {ala: ([piezas], [listones]), …}."""
    out = {k: ([], []) for k in ("wing", "body", "tail")}
    ht = [p for p in model.parts if p.group == "htail"]
    X = [float(_solids(p)[0][0][1].pos(q[0], q[1], 0)[0]) for p in ht if _solids(p)[0] for q in p.out]
    back = min(X) - 5 if X else 1e9
    half = max((abs(float(_center(p)[1])) for p in model.parts if p.group == "side" and _center(p) is not None), default=30.0)
    for i, group in ((0, model.parts), (1, model.sticks)):
        for p in group:
            c = _center(p)
            if c is None or p.group in ("gauge", "coupon"):
                continue
            k = {"rib": "wing", "web": "wing", "skin": "wing", "htail": "tail", "vtail": "tail", "side": "body", "former": "body", "deck": "body", "hatch": "body",
                 "le": "wing", "rod": "wing", "longeron": "body"}.get(p.group)
            k = {"Ala": "wing", "Cuerpo": "body", "Cola": "tail"}.get(p.peso) or k
            k = k or ("tail" if c[0] > back else "wing" if p.group != "tray" or abs(c[1]) > half + 10 else "body")
            out[k][i].append(p)
    return out


def _panel(model):
    """Avión → semiala tumbada en la mesa (s, x), y el ángulo del diedro: sale de la colocación de una costilla."""
    M = next((p.place[0][1] for p in model.parts if p.group == "rib" and p.place and p.place[0][0] == "R" and abs(p.place[0][1][1, 2]) > 0.5 and abs(p.place[0][1][1, 1]) > 1e-9), None)
    if M is None:
        return (lambda P: np.c_[P[:, 1], P[:, 0]]), 0.0
    s, x, O = -M[:3, 2], M[:3, 0], M[:3, 3]
    g = math.atan2(s[2], math.hypot(s[0], s[1]))
    s0, x0 = O[1] / math.cos(g), O[0]
    return (lambda P: np.c_[(np.asarray(P, float).reshape(-1, 3) - O) @ s + s0, (np.asarray(P, float).reshape(-1, 3) - O) @ x + x0]), g


class _Tags:
    """Números de pieza sin pisarse."""

    def __init__(self, f):
        self.f, self.at = f, []

    def put(self, Q, n, tail=None):
        lo, hi = Q.min(0), Q.max(0)
        c = (lo + hi) / 2 if tail is None else np.array(tail)
        d = np.array([1.0, 0]) if hi[0] - lo[0] > hi[1] - lo[1] else np.array([0, 1.0])
        d = d if tail is None else np.array([0, -1.0])
        e = np.array([-d[1], d[0]])
        r = max(np.ptp(Q, axis=0).max() / 2 - 4, 6) if tail is None else 40
        ks = np.arange(-r, r + 0.1, 6.0) if tail is None else np.arange(0, r, 6.0)
        for k, j in sorted(((k, j) for k in ks for j in (0, 6, -6, 12, -12)), key=lambda q: abs(q[0]) + 3 * abs(q[1])):
            q = c + d * k + e * j
            if all(np.hypot(*(q - a)) > 5.8 for a in self.at):
                break
        self.at.append(q)
        self.f.badge(q[0], q[1], n)


def _wing_fig(model, W, side):
    to_p, g = _panel(model)
    k = 1 if side == "R" else -1
    to = lambda P: to_p(np.asarray(P, float).reshape(-1, 3)) * (k, -1)
    f = Fig("Semiala derecha, vista desde arriba" if side == "R" else "Semiala izquierda, vista desde arriba",
            "Tapa el plano con película de cocina o papel encerado para que no se pegue. Los pies van en los cuadros azules.")
    up = np.array([0, -math.sin(g), math.cos(g)])
    tags, ribs = _Tags(f), []
    order = {"skin": 0, "web": 2, "rib": 3, "ctrl": 1, "tray": 4}
    seen = set()
    for p in sorted(W[0], key=lambda p: order.get(p.group, 1)):
        Q = _view(f, p, to, up)
        if Q is None:
            continue
        if p.group == "rib":
            ribs.append((p, Q))
        elif p.id.split("_k")[0] not in seen:
            seen.add(p.id)
            tags.put(Q, p.num)
    for s in W[1]:
        _stick(f, s, to, clip=True)
    if ribs:
        y = min(q[:, 1].min() for _, q in ribs) - 5
        for p, Q in sorted(ribs, key=lambda q: abs(q[1][:, 0].mean())):
            tags.put(Q, p.num, (float(Q[:, 0].mean()), min(float(Q[:, 1].min()) - 5, y + 200)))
        V = np.vstack([q for _, q in ribs])
        f.line([(0, V[:, 1].min() - 6), (0, V[:, 1].max() + 8)], "axis")
        f.text(2 * k, V[:, 1].max() + 7, "centro del avión", 2.6, 0, "l" if k > 0 else "r", rgb=(0.7, 0, 0))
        y = V[:, 1].max() + 9
        for q in ([(45 * k, y), (45 * k, y + 9)], [(45 * k - 1.6, y + 6), (45 * k, y + 9), (45 * k + 1.6, y + 6)]):
            f.line(q)
        f.text(49 * k, y + 4, "morro", 3.0, 0, "l" if k > 0 else "r", bold=True)
    return f.close()


def _side_fig(model, W, ghost):
    f = Fig("Cuerpo, visto de lado", "El morro va a la izquierda. En gris, el ala.")
    to = lambda P: np.asarray(P, float).reshape(-1, 3)[:, [0, 2]]
    tags = _Tags(f)
    for p in ghost:                                             # la raíz del ala, de referencia
        for C, m, w0, w1 in _solids(p)[0][:1]:
            f.line(to(m.pos(C[0][:, 0], C[0][:, 1], w0)), "ref", True)
    for p in W[0]:
        Q = _view(f, p, to, np.array([0, 1.0, 0]))
        if Q is not None:
            tags.put(Q, p.num)
    for s in W[1]:
        _stick(f, s, to)
    return f.close() if f.lines else None


def _top_fig(model, W, title):
    """Visto desde arriba, con el morro a la izquierda. Los laterales y listones que van a los dos lados se dibujan en los dos."""
    f = Fig(title, "El morro va a la izquierda.")
    tags = _Tags(f)
    top = np.array([0, 0, 1.0])
    for sg in (1, -1):
        to = lambda P, sg=sg: np.asarray(P, float).reshape(-1, 3)[:, [0, 1]] * (1, sg)
        for p in W[0]:
            both = any(b for _, b in p.frames) or any(getattr(s, "both", False) for s in p.extra)
            if sg < 0 and not both:
                continue
            Q = _view(f, p, to, top)
            if Q is not None:
                tags.put(Q, p.num)
        for s in W[1]:
            if sg > 0 or s.both:
                _stick(f, s, to)
    if not f.lines:
        return None
    V = np.vstack([P for P, *_ in f.lines])
    f.line([(V[:, 0].min() - 6, 0), (V[:, 0].max() + 6, 0)], "axis")
    return f.close()


def _stack(book, a, c):
    """Dos figuras en una, la segunda debajo, si así se gastan menos hojas."""
    n = lambda f: len(book.grid(f)["use"])
    f = Fig("Cuerpo, de lado y desde arriba", a.note)
    dy, dx = c.h + 2, float(c.lo[0] - a.lo[0])
    f.lines = [(P + (0, dy), *q) for P, *q in a.lines] + [(P + (dx, 0), *q) for P, *q in c.lines]
    f.texts = [(x, y + dy, *q) for x, y, *q in a.texts] + [(x + dx, y, *q) for x, y, *q in c.texts]
    f.badges = [(x, y + dy, *q) for x, y, *q in a.badges] + [(x + dx, y, *q) for x, y, *q in c.badges]
    f.close(0.0)
    return [f] if n(f) < n(a) + n(c) else [a, c]


def _sub(model, f, info):
    return geo.Model([p for p in model.parts if f(p)], [s for s in model.sticks if f(s) and not isinstance(s, geo.Bulk)], [], info, [])


def _kit_figs(model, book):
    """Un avión de familias (balsa_kit): cada ala por su lado, el cuerpo, la cola y las hojas que pida cada componente en info["figs"]:
    [{title, note, ids: [patrones de lo que se dibuja], view: lado | arriba | frente, ghost: [patrones, en gris]}]. Lo que sale en una de esas hojas y no es del ala ni de la cola
    (góndolas, flotadores, montantes) no se repite en la del cuerpo si la hoja lleva solo = True."""
    from mech3d import balsa_kit
    asked = balsa_kit.extra(model, "figs")
    alone = {p.id for q in asked if q.get("solo") for p in balsa_kit.pick(model, q["ids"])}
    out, W = [], model.info["wings"]
    rest = _where(_sub(model, lambda p: not p.pre and p.id not in alone, model.info))
    for w in W:
        own = [rest["wing"]] if not w["pre"] else [_where(_sub(model, lambda p: p.pre == w["pre"] and p.id not in alone, {"wing": model.info[w["key"]]}))["wing"]]
        m = _sub(model, lambda p: p.pre == w["pre"], {"wing": model.info[w["key"]]})
        name = (w["tag"].replace(" · ", "") or "ala principal").capitalize()
        for s in "RL":
            if own[0][0]:
                f = _wing_fig(m, own[0], s)
                if len(W) > 1:
                    f.title = f"{name}: mitad {'derecha' if s == 'R' else 'izquierda'}"
                out.append(f)
    ghost = [p for p in rest["wing"][0] if p.group == "rib"][:1]
    if rest["body"][0]:
        two = [f for f in (_side_fig(model, rest["body"], ghost), _top_fig(model, rest["body"], "Cuerpo, visto desde arriba")) if f]
        out += _stack(book, *two) if len(two) == 2 else two
    if rest["tail"][0]:
        flat = lambda p: abs(_normal(p)[2]) > 0.5
        out.append(_top_fig(model, ([p for p in rest["tail"][0] if flat(p)], rest["tail"][1]), "Cola, vista desde arriba"))
        fin = [p for p in rest["tail"][0] if not flat(p)]
        if fin:
            f = _side_fig(model, (fin, []), [])
            f.title, f.note = "Deriva y timón, vistos de lado", "El morro va a la izquierda."
            out.append(f)
    VIEW = {"lado": ((0, 2), (0, 1.0, 0)), "arriba": ((0, 1), (0, 0, 1.0)), "frente": ((1, 2), (1.0, 0, 0))}
    for q in asked:
        ax, eye = VIEW[q.get("view", "lado")]
        to = lambda P: np.asarray(P, float).reshape(-1, 3)[:, list(ax)]
        f = Fig(q["title"], q.get("note", ""))
        tags = _Tags(f)
        for p in balsa_kit.pick(model, q.get("ghost") or []):
            if not isinstance(p, geo.Stick):
                _view(f, p, to, np.array(eye), "ref")
        for p in balsa_kit.pick(model, q["ids"]):
            if isinstance(p, geo.Bulk):
                continue
            if isinstance(p, geo.Stick):
                _stick(f, p, to)
                continue
            Q = _view(f, p, to, np.array(eye))
            if Q is not None:
                tags.put(Q, p.num)
        out.append(f.close() if f.lines else None)
    return [f for f in out if f is not None]


def _figs(model, book):
    if "bi" in model.info:
        from mech3d import balsa_bi_pdf
        return balsa_bi_pdf.figs(model, book)
    if model.info.get("kit"):
        return _kit_figs(model, book)
    W = _where(model)
    out = [_wing_fig(model, W["wing"], s) for s in "RL"] if W["wing"][0] else []
    ghost = [p for p in W["wing"][0] if p.group == "rib"][:1]
    if W["body"][0]:
        two = [f for f in (_side_fig(model, W["body"], ghost), _top_fig(model, W["body"], "Cuerpo, visto desde arriba")) if f]
        out += _stack(book, *two) if len(two) == 2 else two
    if W["tail"][0]:
        flat = lambda p: abs(_normal(p)[2]) > 0.5
        out.append(_top_fig(model, ([p for p in W["tail"][0] if flat(p)], W["tail"][1]), "Cola, vista desde arriba"))
        fin = [p for p in W["tail"][0] if not flat(p)]
        if fin:
            f = _side_fig(model, (fin, []), [])
            f.title, f.note = "Deriva y timón, vistos de lado", "El morro va a la izquierda."
            out.append(f)
    return [f for f in out if f is not None]


def _normal(p):
    A, _ = _solids(p)
    if not A or len(getattr(A[0][1], "s", ())):
        return np.array([0, 0, 1.0])
    m = A[0][1]
    return m.pos(0.0, 0.0, 1.0) - m.pos(0.0, 0.0, 0.0)


# ------------------------------------------------------------------------------------------------------------ portada y listas
def _legend(cv, x, y, rows):
    for st, s in rows:
        rgb, wd, dash = STYLE[st]
        cv.color(rgb)
        cv.width(max(wd, 0.2))
        cv.raw("[" + " ".join(f"{v * PT:.3f}" for v in dash or ()) + "] 0 d")
        cv.poly([(x, y), (x + 12, y)])
        cv.raw("[] 0 d")
        put(cv, x + 15, y, s, 2.7, 0, "l")
        y -= 4.6
    return y


def _cover(book, plans, title, how, legend):
    """Portada: qué es, cómo imprimirla, cuadro de 100 mm y leyenda. Devuelve el flujo de texto para seguir."""
    fl = Flow(book, title)
    fl.need(150)
    cv, y0 = fl.cv, fl.y
    fl.para("Beta: son planos nuevos y faltan pruebas de corte. Empieza por la prueba y cuéntanos cómo te fue." if plans["balsa"]["cut"] == "laser" else "Beta: son planos nuevos y faltan pruebas de armado y de vuelo. Si haces este avión, cuéntanos cómo te fue.", 3.2, bold=True)
    fl.y -= 2
    top = fl.y
    fb._control_square(cv, EDGE + 2, top - 101, opaque=False)
    x, w = EDGE + 110, book.pw - 2 * EDGE - 110
    put(cv, x, fl.y - 1, "Cómo usar estas hojas", 3.4, 0, "l", bold=True)
    fl.y -= 6
    for i, s in enumerate(how, start=1):
        fl.para(Said(f"{i}. {T(s)}"), 2.8, x=x, w=w)
    fl.y -= 2
    _legend(cv, x, fl.y, legend)
    fl.y = min(fl.y - 4.6 * len(legend), top - 112)
    return fl


def _part_list(fl, plans, kit=False):
    fl.title("Lista de piezas")
    b = plans["balsa"]
    cols = (0.0, 12.0, 92.0, 150.0, 166.0)
    k = fl.w / 194.0

    def row(v, bold=False):
        cv = fl.need(4.4)
        for x, s, end in zip(cols, v, (*cols[1:], 194.0)):
            put(cv, fl.x + x * k, fl.y, s, 2.5, 0, "l", bold=bold, width=(end - x) * k - 2)
        fl.y -= 4.0
    row([T(q) for q in ("Nº", "Pieza", "Madera", "Copias", "Medidas (mm)")], True)
    for p in sorted(plans["parts"], key=lambda p: p["num"] or 0):
        tight = kit and p["num"] and p["num"] > 99 and p["pieces"]      # (tres cifras y paréntesis no caben en la columna)
        num_ = f"{p['num']} {p['pieces'][0]}-{p['pieces'][-1]}" if tight else str(p["num"]) + (f" ({', '.join(p['pieces']) if len(p['pieces']) < 3 else p['pieces'][0] + '-' + p['pieces'][-1]})" if p["pieces"] else "")
        row([Said(num_),                                        # (Said: es una letra de trozo, no una palabra; en inglés salía «17 (to,…»)
             p["name"], Said(f"{T(geo.MATS[p['mat']]['name'])} {thick(b, p['t'], sep())}"), str(p["qty"]),
             Said(f"{num(p['size'][0])} × {num(p['size'][1])}")])
    if plans["sticks"]:
        fl.title("Listones y varillas")
        for s in plans["sticks"]:
            if not s["length"]:                                  # motor, servos y turbina no son listones; lo que no tiene medida propia dice dónde va
                if s["group"] not in ("motor", "servo", "turbina", "fan"):
                    fl.para(Said(f"- {s['qty']} × {T(s['name'])}" + (f" · {T(s['where'])}" if s.get("where") else "")), 2.6)
                continue
            dim = f"Ø{num(s['d'])}" if s["d"] else f"{num(s['sec'][0])} × {num(s['sec'][1])}"
            fl.para(Said(f"- {s['qty']} × {T(s['name'])} · {T(geo.MATS[s['mat']]['name'])} {dim} mm · {round(s['length'])} mm"), 2.6)


def _plan(plans, model, book):
    F = _figs(model, book)
    fl = _cover(book, plans, "Plano de montaje a escala real",
                ["Imprime al 100 %, sin ajustar a la página, y mide el cuadro verde.", "Une las hojas de cada dibujo por las cruces: la de la derecha y la de abajo van con 10 mm de solape.",
                 "Pega el plano a una mesa plana y ponle encima película de cocina.", "Cada número es el de la pieza en las planchas y en la lista."],
                [("cut", "piezas de madera"), ("stick", "listones"), ("rod", "varillas de carbono"), ("skin", "chapas (van por encima)"), ("mark", "marcas"), ("ref", "de referencia")])
    # --- mosaico
    G = [book.grid(f) for f in F]
    fl.title("Los dibujos y sus hojas")
    x, y, row = fl.x, fl.y, 0.0
    k = 0.085
    for f, g in zip(F, G):
        w, h = max(f.w * k, 40.0), f.h * k + 10
        if x + w > book.pw - EDGE:
            x, y, row = fl.x, y - row - 2, 0.0
        if y - h < EDGE + FOOT:
            fl.y = -1
            fl.need(h)
            x, y, row = fl.x, fl.y, 0.0
        cv = fl.cv
        put(cv, x, y - 1, f.title, 2.4, 0, "l", bold=True, width=w + 6)
        put(cv, x, y - 4.6, Said(f"{len(g['use'])} " + T("hojas" if len(g["use"]) > 1 else "hoja") + (f" ({T('en horizontal')})" if g["land"] else "")), 2.2, 0, "l")
        cv.raw("q")
        cv.raw(f"1 0 0 1 {x * PT:.3f} {(y - h + 2) * PT:.3f} cm")
        if not book.full:
            cv.color(PINK)
            cv.width(0.12)
            for r, c in sorted(g["use"]):
                a, e = book._at(f, g["ww"], g["wh"], r, c)
                a1, e1 = min(a + g["ww"], f.w), min(e + g["wh"], f.h)
                a, e = max(a, 0), max(e, 0)
                cv.rect(a * k, e * k, (a1 - a) * k, (e1 - e) * k)
        f.draw(cv, k=k)
        cv.raw("Q")
        x, row = x + w + 8, max(row, h)
    fl.y = y - row - 4
    g = _panel(model)[1]
    ribs = [p for p in model.parts if p.group == "rib" and p.place]
    if ribs and g > 0.002:
        s = max(float(_panel(model)[0](_center(p)[None])[0, 0]) for p in ribs)
        fl.title("Para unir las dos mitades del ala")
        fl.para(f"Con una semiala plana en la mesa, la última costilla de la otra queda {round(s * math.sin(2 * g))} mm más alta que la del centro.", 2.9)
    if plans["summary"]["materials"]:
        fl.title("Qué comprar")
        for s in plans["summary"]["materials"]:
            fl.para(Said("- " + T(s)), 2.7)
    if plans["summary"]["steps"]:
        fl.title("Pasos")
        for i, s in enumerate(plans["summary"]["steps"], start=1):
            fl.para(Said(f"{i}. {T(s)}"), 2.8)
    _part_list(fl, plans, bool(model.info.get("kit")))
    for f in F:
        book.tiles(f)


def _book(plans, model, kind, page):
    book = Book(plans["name"], page)
    if kind == "templates":
        n = len(book.pages)
        fl = _cover(book, plans, "Plantillas para cúter",
                    ["Imprime al 100 %, sin ajustar a la página, y mide el cuadro verde.", "Recorta cada plantilla con un poco de papel alrededor y pégala en la madera con pegamento de barra que se quite.",
                     "Pon la flecha a lo largo de la veta.", "Cuchilla nueva y varias pasadas suaves. Primero los huecos de dentro, luego el borde.",
                     "Donde dice «con la hoja al revés», voltea la plantilla: es la pieza del otro lado."],
                    [("cut", "cortar"), ("mark", "marcar, sin cortar"), ("ref", "de referencia")])
        if plans["summary"]["materials"]:
            fl.title("Qué comprar")
            for s in plans["summary"]["materials"]:
                fl.para(Said("- " + T(s)), 2.7)
        _part_list(fl, plans, bool(model.info.get("kit")))
        _templates(plans, model, book)
        assert len(book.pages) > n
    else:
        _plan(plans, model, book)
    return book


def count(plans, model, kind="templates", page="A4"):
    """Cuántas hojas saldrían (para decirlo antes de descargar)."""
    return len(_book(plans, model, kind, page).pages)


def pdf(plans, model, kind="plan", page="A4"):
    """PDF en bytes: kind = «plan» o «templates». plans y model salen de balsa.full(raw)."""
    return _book(plans, model, kind, page).bytes("Plantillas de balsa" if kind == "templates" else "Plano de balsa")
