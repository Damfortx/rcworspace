"""Cómo va puesto un servo: ACOSTADO («flat») o DE PIE («up»). Un solo sitio para la postura, lo que ocupa y dónde cabe.

  · acostado: la cara grande (largo × alto) pegada a la piel de abajo, el ancho en vertical, el eje a lo largo de la envergadura (hacia la punta) y el
    brazo hacia abajo, por una ranura. Asoma muy poco; pide cuerda: unos 33 mm entre el larguero y la bisagra.
  · de pie: el alto en vertical y el eje por debajo del ala. Pide 13 mm de cuerda, y grosor.

El campo es `servo.pose`, en `radio.servos[]` y en `<ala>.<mando>.servo`. Si falta, de pie: así un diseño guardado con servos ya puestos sale igual que antes.

Las cajas de `cajas()` van en los ejes del propio servo, los de radio_links.Pose: u = largo, v = ancho, w = hacia el brazo. La postura sólo dice hacia dónde
miran esos ejes. `impreso` y `espuma` dicen dónde queda el hueco: quien lo corte (aircraft_ctx.servo_pocket, foamboard.WingCtx) y quien lo dibuja
(radio_links → equipo3d.js) leen lo mismo."""
import math

import numpy as np

from mech3d import aircraft as ac

POSES = ("flat", "up")
ASOMA = 3.0                      # mm que puede asomar un servo acostado sin que haya que pensarlo
SEPARA = 14.0                    # lo que se aparta de la bisagra, si hay sitio: si no, la varilla queda demasiado corta
VARILLA = 25.0                   # varilla más corta que admite un clevis en cada punta
FUERA = 2.0                      # lo que el agujero del brazo tiene que quedar por debajo de la piel
HUELGO = 0.3                     # holgura del hueco


def opts(s):
    """`pose` (y, acostado, `flip`: hacia qué lado mira el eje) si vienen; nada si no."""
    p = s.get("pose") if isinstance(s, dict) else None
    if p not in POSES:
        return {}
    return {"pose": p, **({"flip": True} if p == "flat" and ac._b(s.get("flip"), False) else {})}


def de(s):
    p = s.get("pose") if isinstance(s, dict) else s
    return "flat" if p == "flat" else "up"


def cajas(T, h=HUELGO):
    """Lo que ocupa el servo en sus ejes, con holgura h: [(qué, (u0, u1), (v0, v1), (w0, w1))]. «brazo» = lo que barre dentro del ala al girar ±57°."""
    a, r = T["W"] / 2 + h, T["W"] / 2 * math.tan(math.radians(50)) + T["arm_w"] / 2 + 0.5
    e = T["shaft_off"]
    return [("cuerpo", (-T["L"] / 2 - h, T["L"] / 2 + h), (-a, a), (-h, T["H"] + h)),
            ("orejas", (-T["ears"] / 2 - h, T["ears"] / 2 + h), (-a, a), (T["ear_z"] - h, T["ear_z"] + T["ear_t"] + h)),
            ("brazo", (max(e - r, -T["ears"] / 2 - h), min(e + r, T["ears"] / 2 + h)), (-a, a), (T["H"], T["H"] + T["shaft_h"] + T["arm_t"] / 2 + 0.8))]


def planta(T, h=HUELGO):
    """Acostado: (cuerda que pide, lo que ocupa del centro del cuerpo hacia el centro del avión, y hacia la punta)."""
    C = cajas(T, h)
    return C[1][1][1] - C[1][1][0], T["H"] / 2 + h, C[2][3][1] - T["H"] / 2


def brazo_min(T, asoma):
    """El brazo acostado sale de la mitad del servo: el más corto que llega a la varilla sin que roce la piel."""
    return T["W"] / 2 + HUELGO - asoma + FUERA


def mejor(flat, up):
    """La postura que se pone sola. Cada una: lo que asoma en mm, o None si no cabe."""
    if flat is not None and (flat <= ASOMA or up is None or flat < up):
        return "flat"
    return "up"


def _falta(mm):
    n = max(1, math.ceil(mm - 1e-6))
    return f"no cabe acostado: {'falta' if n == 1 else 'faltan'} {n} mm entre el larguero y la bisagra"


# ----------------------------------------------------------------------------------------------------------- impreso
def impreso(kind, d, surf, c, ctrls, cuts, warns):
    """Hueco del servo acostado del mando `c` en un ala o cola impresa: los mismos datos que aircraft_ctx.servo_pocket, o None (y el motivo en warns).
    `cajas`: [(qué, X0, X1, g0, g1, n0, n1)] en el marco cx._frame(surf, y): lo que hay que vaciar, sin contar los 3 mm que la herramienta sobra por fuera."""
    from mech3d import aircraft_ctx as cx, radio_links as rl
    sp, pr, sv = d[kind], d["print"], c["servo"]
    T = rl.servo_type(sv["size"])
    ch, lo_, hi_ = planta(T)
    Ws = T["W"] + HUELGO
    wall, clear, Lt, L = sp["structure"]["wall"], pr["clear"], pr["tenon_len"], surf.L
    lab = c["label"]
    a, b = lo_ + wall + 0.5, hi_ + wall + 0.5
    lo, hi = c["sa"] + a, min(c["sb"], L) - b
    if hi < lo:
        lo = hi = 0.5 * (lo + hi)
    yd = min(max(c["sa"] + sv["at"] * (c["sb"] - c["sa"]), lo), hi)
    zones = [(x - Lt - 4 - b, x + Lt + 4 + a) for x in [0.0] + list(cuts)] + [(L - 2 - b, L + 1e6)]
    if surf.miter_len():
        zones.append((-1e6, Lt + 4 + a + surf.miter_len()))
    cands = sorted(np.arange(lo, hi + 1e-9, 0.5), key=lambda y: abs(y - yd)) if hi > lo else [lo]
    y = next((float(v) for v in cands if all(not (p < v < q) for p, q in zones)), None)
    if y is None:
        warns.append("no cabe acostado: no hay sitio entre los cortes del ala")
        return None
    ss = [y - a + 0.5, y, y + b - 0.5]
    curves = [cx._curves(surf, s, at=y) for s in ss]
    hx = cx._hinge_x(c, surf)
    Xb_max = min(hx(s) for s in ss) - wall - 1.0
    Xf_min = max(surf.xle(s / L) + 0.12 * surf.chord(s / L) for s in ss)
    rows = [sorted(cx._spar_x(surf, sp, s, clear)) for s in ss]
    for R in rows:
        for xs, hw in R:
            if xs - hw < Xb_max:
                Xf_min = max(Xf_min, xs + hw + wall + 1.0)
    pick = None
    if sv.get("xc") is not None:                                # a mano, a lo largo de la cuerda
        pick = ac._mnd().servo_bay(surf, list(zip(*rows)), ss, sv["xc"], y, ch, wall, Xb_max)
        if pick:
            Xb_max, Xf_min = pick[0], pick[0] - ch
    free = Xb_max - Xf_min
    if free < ch and pick is None and len({len(R) for R in rows}) == 1:      # detrás no: delante de un larguero, si ahí sí
        Xf_min, Xb_max = cx._spar_bay(surf, sp, ss, clear, wall, ch, Xf_min, Xb_max)
    if Xb_max - Xf_min < ch - 1e-6:
        warns.append(_falta(ch - free))
        return None
    deep = []
    for X_b in np.arange(Xb_max, Xf_min + ch - 1e-6, -0.5):
        nl, nu = 1e9, 1e9
        for s, ((ux, un), (lx, ln)) in zip(ss, curves):
            Xq = np.linspace(X_b - ch, X_b, 13)
            n0, top = np.interp(Xq, lx, ln), np.interp(Xq, ux, un)
            for o in ctrls:                                     # bajo un spoiler el techo está más bajo
                if o.get("kind") == "spoiler" and o is not c and o["sa"] - 5 < y + b and o["sb"] + 5 > y - a:
                    t = s / L
                    x0 = surf.xle(t) + o["hinge"] * surf.chord(t) - o["gap"] / 2 - wall
                    x1 = surf.xle(t) + (o["hinge"] + cx.SPOILER_W) * surf.chord(t) + o["gap"] / 2 + wall
                    top = np.where((Xq > x0 - 1) & (Xq < x1 + 1), top - (cx.LID_T + 0.3 + wall) * math.cos(surf.dih_at(y)), top)
            nl, nu = min(nl, float(n0.min())), min(nu, float(top.min()))
        deep.append((float(X_b), nu - nl - wall - 0.2, nl))
    full = min(max(v[1] for v in deep), Ws)
    want = Xb_max - SEPARA
    X_b, avail, n_l = min((v for v in deep if v[1] >= full - 0.05), key=lambda v: (abs(v[0] - want), -v[0]))
    depth = min(Ws, avail)
    if depth < 3.0:
        warns.append(f"el ala es demasiado fina para ese servo ({max(avail, 0):.1f} mm de hueco)")
        return None
    X_m, g_c, n_top = X_b - ch / 2, cx._sigma(surf, y), n_l + depth
    k = -1.0 if sv.get("flip") else 1.0                         # hacia qué lado de la cuerda mira el eje
    bx = [(nm, X_m + min(k * u[0], k * u[1]), X_m + max(k * u[0], k * u[1]), g_c - T["H"] / 2 + w[0], g_c - T["H"] / 2 + w[1], n_l, n_top) for nm, u, _, w in cajas(T)]
    meta = {"pose": "flat", "size": cx.SERVO[sv["size"]]["name"], "control": lab, "cid": c.get("cid"), "group": c["group"], "y": y, "depth": round(depth, 1), "full": depth >= Ws - 1e-6,
            "protrude": round(max(Ws - depth, 0.0), 1), "pocket": (X_b - ch, X_b, g_c, T["H"], n_l, n_top), "cajas": bx, "channel": [], "exit": None,
            "xc": round((X_m - surf.xle(y / L)) / surf.chord(y / L), 4)}
    if pick:
        meta["xc_moved"] = (round(pick[1], 1), pick[2])
    return meta


# --- la forma del hueco acostado, vista desde abajo: (cuerda X, envergadura g). La página hace la misma cuenta en surfprev.js (contornoServo): si cambias una, cambia la otra
CABLE_G, CABLE_H = 2.0, 7.5       # sitio del cable: aire entre el fondo del servo y la pared, y hasta dónde sube a los dos lados (el cable sale por una punta o por la otra, según la marca)
PUENTE = 12.0                     # techo llano más ancho que se deja al imprimir de pie: el del servo de pie de siempre


def hueco(T, X_m, g_c, k=1.0, h=HUELGO):
    """Rectángulos [(X0, X1, g0, g1)] que pide el servo acostado, con el centro del cuerpo en (X_m, g_c): el cable, el cuerpo, las orejas y el brazo. k = -1: el eje mira hacia delante."""
    C, o, g = cajas(T, h), T["ears"] / 2 + h, g_c - T["H"] / 2
    alto = max(3.5, min(CABLE_H, T["ear_z"] - h - (T["ears"] - T["L"]) / 2 - 1.5))
    return [(X_m - o, X_m + o, g - CABLE_G, g + alto)] + [(X_m + min(k * u[0], k * u[1]), X_m + max(k * u[0], k * u[1]), g + w[0], g + w[1]) for _, u, _, w in C]


def contorno(R, up=1, e=(0.0, 0.0), m=0.0):
    """Los rectángulos R en una sola figura que se imprime de pie sin soportes: al subir (up: 1 = hacia la punta, -1 = hacia la raíz, 0 = no se sabe, los dos) se cierra a 45°
    como mucho, y al final sube e mm más en chaflán: (hacia la punta, hacia la raíz). m = engordada m mm. → tramos [(g0, g1, xa0, xb0, xa1, xb1)] de abajo arriba: de xa a xb en cada extremo."""
    R = [(a - m, b + m, p - m, q + m) for a, b, p, q in R]
    if up == 0:
        A, B = contorno(R, 1, e), contorno(R, -1, e)
        G = sorted({v for t in A + B for v in t[:2]})
        F = lambda L, g, s: next(((lambda u: (t[2] + (t[4] - t[2]) * u, t[3] + (t[5] - t[3]) * u))((g - t[0]) / (t[1] - t[0])) for t in L if t[0] - 1e-9 <= g + s <= t[1] + 1e-9), (1e9, -1e9))
        cr = set()                                                  # donde los dos chaflanes se cruzan
        for p, q in zip(G[:-1], G[1:]):
            for i in (0, 1):
                d0, d1 = (F(A, g, s)[i] - F(B, g, s)[i] for g, s in ((p, 1e-6), (q, -1e-6)))
                if d0 * d1 < -1e-12 and abs(d0) < 1e8 and abs(d1) < 1e8:
                    cr.add(p + (q - p) * d0 / (d0 - d1))
        G = sorted(set(G) | cr)
        f = lambda g, s: (min(F(A, g, s)[0], F(B, g, s)[0]), max(F(A, g, s)[1], F(B, g, s)[1]))
    else:
        if up < 0:
            return [(-q, -p, a1, b1, a0, b0) for p, q, a0, b0, a1, b1 in contorno([(a, b, -q, -p) for a, b, p, q in R], 1, e[::-1])][::-1]
        top = max(r[3] for r in R)
        end = top + e[0]
        G = {r[2] for r in R} | {r[3] for r in R} | {end}
        for a, b, _, q in R:                                        # y donde un chaflán llega a la pared del siguiente
            for a2, b2, _, _ in R:
                G |= {q + b - b2, q + a2 - a}
        G = sorted(g for g in G if min(r[2] for r in R) <= g <= end)

        def f(g, s):
            x = g + s
            on = [(a, b) if q >= x else (a + (g - q), b - (g - q)) for a, b, p, q in R if p <= x]
            on = [v for v in on if v[1] > v[0]]
            return min(v[0] for v in on), max(v[1] for v in on)
    out = []
    for p, q in zip(G[:-1], G[1:]):
        if q - p < 1e-6:
            continue
        a, b = f(p, 1e-7), f(q, -1e-7)
        t = (p, q, a[0], a[1], b[0], b[1])
        u = out[-1] if out else None
        if u and all(abs(u[i + 2] - t[i]) < 1e-6 and abs((u[i + 2] - u[i]) / (u[1] - u[0]) - (t[i + 2] - t[i]) / (q - p)) < 1e-6 for i in (2, 3)):      # sigue recto: el mismo tramo
            out[-1] = (u[0], q, u[2], u[3], b[0], b[1])
        else:
            out.append(t)
    return out


def borde(S):
    """El contorno (tramos de `contorno`) como un solo polígono [(X, g)], sin puntos repetidos."""
    P = [v for t in S for v in ((t[3], t[0]), (t[5], t[1]))] + [v for t in S[::-1] for v in ((t[4], t[1]), (t[2], t[0]))]
    return [v for i, v in enumerate(P) if math.hypot(v[0] - P[i - 1][0], v[1] - P[i - 1][1]) > 1e-6]


def cierre(R, up=1):
    """Lo que tiene que subir el chaflán del final para que el techo llano mida PUENTE."""
    r = max(R, key=lambda r: r[3]) if up >= 0 else min(R, key=lambda r: r[2])
    return max(0.0, (r[1] - r[0] - PUENTE) / 2)


# ----------------------------------------------------------------------------------------------------------- foamboard
def espuma(wc, c, tramo, method, T):
    """Hueco del servo acostado en un ala de foamboard: como WingCtx._servo_rect (None = no va en este tramo; un texto = no cabe y por qué; o el rectángulo que lo
    encierra, en mm desde el borde de ataque: ya, yb, xf, xb y xfa, xba, xfb, xbb en sus dos extremos), más `yc` (centro del cuerpo) y `cajas`:
    [(qué, dx0, dx1, y0, y1)] desde el centro (xm, yc)."""
    sv, (y0, y1), t = c["servo"], tramo, wc.t
    ch, a, b = planta(T)
    lo, hi = c["sa"] + a + 3, min(c["sb"], wc.L) - b - 3
    yd = min(max(c["sa"] + sv.get("at", 0.5) * (c["sb"] - c["sa"]), lo), hi) if hi >= lo else 0.5 * (lo + hi)
    if not (y0 <= yd < y1 or (yd == y1 == wc.L)):
        return None
    if y1 - y0 < a + b + 4:
        return "no cabe acostado: ese trozo de ala es demasiado corto"
    yc = min(max(yd, y0 + a + 2), y1 - b - 2)
    Xb, Xf = 1e9, -1e9
    for y in (yc - a, yc, yc + b):
        cd, xle = wc.chord(y), wc.xle(y)
        e = wc.hinge_at(c, y) * cd - (t + 4 if method == "ft_fold" else 4)
        if method == "ft_fold":
            e = min(e, wc.x_fix(y) - 2)
        sp = wc.foam["spar"]
        w = min(max(0.15 * cd, 3 * t), 45.0) / 2 + 2 if sp == "foam_box" else (wc.spar_d if sp == "carbon" else 3.0) / 2 + 3
        Xb, Xf = min(Xb, xle + e), max(Xf, xle + wc.spar_x(y, y0, y1) + w)
    if Xb - ch < Xf:
        return _falta(ch - (Xb - Xf))
    Xb -= max(0.0, min(SEPARA, Xb - ch - Xf))
    at = lambda y: (Xb - ch - wc.xle(y), Xb - wc.xle(y))
    ya, yb, k = yc - a, yc + b, -1.0 if sv.get("flip") else 1.0
    return dict(zip(("ya", "yb", "xf", "xb", "xfa", "xba", "xfb", "xbb"), (ya, yb) + at(yc) + at(ya) + at(yb)), size=sv.get("size") or "9g", pose="flat", yc=yc,
                cajas=[(nm, min(k * u[0], k * u[1]), max(k * u[0], k * u[1]), w[0] - T["H"] / 2, w[1] - T["H"] / 2) for nm, u, _, w in cajas(T)])
