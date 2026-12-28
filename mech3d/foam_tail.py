"""Cola de foamboard de los aviones clásicos con los mandos LIBRES (trainer, glider, sport, stol, motoglider, aero3d y las plantillas).

En los planos de antes el elevador no podía moverse: el fuselaje seguía por debajo de él (no bajaba) y la deriva iba de pie encima
(no subía). Aquí se hace como en los modelos de foamboard de verdad:
- el fuselaje (o la viga) acaba justo delante de la bisagra del elevador;
- la bisagra es una sola línea recta de punta a punta;
- el timón lleva un corte en V en el centro, por donde pasa el timón de dirección, y las dos mitades siguen unidas por delante con un puente de
  espuma y un palito de brocheta Ø3 pegado encima;
- la deriva sólo se pega por delante de la bisagra: ahí baja hasta el lomo, entra con lengüetas en el estabilizador y lleva dos escuadras. Detrás,
  su base queda unos milímetros en el aire.
Sólo con las técnicas nuevas de ala (`foam.wing_tech`): los diseños guardados con los métodos de antes conservan sus planos byte a byte y reciben un
aviso con el corte exacto (`old_warning`), que sale en «Armar paso a paso» y en su guía.

`seat(d, foam)` pone la cola del diseño donde va de verdad en espuma (altura sobre el lomo, largo del fuselaje) y deja las medidas en `d["_tail"]`: así
planos, doblado, trazado y servos parten de lo mismo. Coordenadas: el estabilizador se dibuja como [y, −(X − X del estabilizador)] y la deriva como
[X − X de la deriva, altura sobre el estabilizador], igual que en `foamboard.tail_parts`.
"""
import copy, math

import numpy as np

from mech3d import aircraft as ac, foamboard as fb

SWING = 30.0                    # grados que tienen que poder girar los dos timones a la vez (se vuela con 15–25)
STICK_D, STICK_L = 3.0, 80.0    # palito que une las dos mitades del elevador
AIR = 1.5                       # mm de aire (el corte a mano varía ± 0,5)
SLOT = 0.4                      # holgura de las ranuras (como en foam_v3)
GUSSET = 26.0


def wanted(d, foam):
    return bool(foam.get("wing_tech")) and d.get("type") != "flying_wing" and not ac.is_v3(d) and (d["htail"]["on"] or d["vtail"]["on"])


def _roof(d, foam):
    """Altura del lomo donde se apoya la cola y de qué X a qué X lo hay → (z, x0, x1) o None (sin fuselaje)."""
    f, w, t = d["fuselage"], d["wing"], foam["thickness"]
    if not f["on"]:
        return None
    if foam["fuselage_method"] != "pod":
        return f["height"] / 2, 0.0, float(f["length"])
    ctx = fb._ctx()
    parts, _ = fb.fuselage_parts(d, fb.WingCtx(d, foam), foam, ctx, pod=True)
    p = next(p for p in parts if p.group == "former" and "trasera del pod" in p.name)
    hh, z = float(np.ptp(np.asarray(p.outline())[:, 1])), float(p.x0[1])
    x0 = w["x"] + 0.25 * w["root_chord"]
    x1 = max([f["length"]] + [d[k]["x"] + d[k]["root_chord"] for k in ("htail", "vtail") if d[k]["on"]])
    if foam["spar"] == "carbon":                             # el tubo y, encima, el soporte de 90 mm del final
        return z + 0.75 * hh + (10 if w["span"] >= 1000 else 8) / 2 + t, None, x1
    return z + 0.5 * hh + min(max(0.3 * f["height"], 16.0), 30.0) / 2, x0, x1


def _hinge(h):
    """Bisagra del elevador: (X recta, partido?). Una sola recta por el medio; si la cola tiene tanta flecha que no cabe, dos mitades."""
    cr, ct, sw, k = h["root_chord"], h["tip_chord"], h["sweep"], h["elevator"]["hinge"]
    a, b = k * cr, sw + k * ct
    lo, hi = max(0.3 * cr, sw + 0.3 * ct), min(cr - 10.0, sw + ct - 8.0)
    m = 0.5 * (a + b)
    if lo <= hi and abs(min(max(m, lo), hi) - m) < 0.12 * cr:
        return h["x"] + min(max(m, lo), hi), False
    return h["x"] + a, True


def _lift(t, e0, stick):
    """Cuánto sube por encima de la placa lo que cruza el centro (el puente y su palito) con el timón arriba del todo."""
    s, c = math.sin(math.radians(SWING)), math.cos(math.radians(SWING))
    return max([e0 * s + t * c] + ([(stick + STICK_D / 2) * s + (t + STICK_D) * c] if stick else [])) - t + 1.0


def seat(d, foam):
    """El diseño con la cola en su sitio de verdad en foamboard (copia; el original no se toca). Si no toca, devuelve `d` tal cual."""
    if d.get("_tail") or not wanted(d, foam):
        return d
    d = copy.deepcopy(d)
    t, h, v, f = foam["thickness"], d["htail"], d["vtail"], d["fuselage"]
    R = _roof(d, foam)
    ele, rud = h["on"] and h["elevator"]["on"], v["on"] and v["rudder"]["on"]
    T = {"xh": None, "split": False, "lift": 3.0, "e0": 0.0, "stick": None, "roof": None if R is None else [None if q is None else round(q, 4) for q in R], "cut": 0.0}
    if ele:
        xh, T["split"] = _hinge(h)
        T["xh"] = round(xh, 3)
        if not T["split"]:
            ce = h["x"] + h["root_chord"] - xh               # cuerda del timón en el centro
            T["e0"] = round(min(max(10.0, t + 5.0), 0.6 * ce), 2)
            if T["e0"] >= t + STICK_D:                       # el palito, detrás del bisel de 45°
                T["stick"] = round(t + STICK_D / 2 + (T["e0"] - t - STICK_D) / 2, 2)
        else:
            T["e0"] = 0.0
        T["lift"] = round(_lift(t, T["e0"], T["stick"]), 1) if not T["split"] else 3.0
    if R is not None:
        h["z"] = R[0] + t / 2
        if h["on"] and v["on"] and v["x"] + v["root_chord"] > h["x"] - 1.0:
            v["z"] = R[0] + t
        else:
            v["z"] = R[0]
        if ele:                                              # el fuselaje (o la viga) acaba delante de la bisagra
            xe = T["xh"] - AIR
            T["x1"] = round(min(R[2], xe), 3)
            T["cut"] = round(max(R[2] - xe, 0.0), 2)
            F = ac.Fus(f, d["wing"])
            if foam["fuselage_method"] != "pod" and f["length"] > xe > max(F.xte, F.nose) + 20:
                a, b = F.ab(xe)
                f.update(length=xe, tail_w=2 * a, tail_h=2 * b)          # la misma forma, cortada ahí
    elif h["on"] and v["on"] and v["x"] + v["root_chord"] > h["x"] - 1.0:
        v["z"] = h["z"] + t / 2
    if rud:
        H, sw, hg = v["height"], v["sweep"], v["rudder"]["hinge"]
        T["lift"] = min(T["lift"], round(0.3 * H, 1))
        T["xr"] = round(v["x"] + _u(v, hg, T["lift"]), 3)
    d["_tail"] = T
    if ele:
        T["horn_y"] = round(_half(d, foam, 14.0) + 4.0, 2)   # más adentro no hay espuma para el cuerno
    return d


def _u(v, k, w):
    """u de la deriva a la fracción de cuerda k y a la altura w."""
    s = w / v["height"]
    return v["sweep"] * s + k * (v["root_chord"] + (v["tip_chord"] - v["root_chord"]) * s)


def _passes(d):
    """¿La deriva llega por detrás de la bisagra del elevador?"""
    T, v = d["_tail"], d["vtail"]
    return T["xh"] is not None and v["on"] and v["x"] + _u(v, 1.0, T["lift"]) > T["xh"] - 1.0


def _half(d, foam, s):
    """Medio ancho del corte del elevador a s mm de la bisagra: el grosor de la deriva y lo que barre el timón de dirección."""
    T = d["_tail"]
    r = foam["thickness"] * (1 / math.cos(math.radians(SWING)) - 0.5) + AIR      # (la bisagra va por el papel de una cara: la otra barre algo más)
    if T.get("xr") is not None:
        r += max(0.0, T["xh"] + s - T["xr"]) * math.tan(math.radians(SWING))
    return r


# ------------------------------------------------------------------------------------------------------------ el estabilizador
def _plan(h):
    b, sw, cr, ct = h["span"] / 2, h["sweep"], h["root_chord"], h["tip_chord"]
    return b, (lambda y: sw * abs(y) / b), (lambda y: sw * abs(y) / b + cr + (ct - cr) * abs(y) / b)


def _notch(d, foam):
    """Borde derecho del corte del centro, de atrás hacia la bisagra: [(y, x desde el borde de ataque de la raíz)…]; [] si no hace falta."""
    h, T = d["htail"], d["_tail"]
    if T["xh"] is None or not (_passes(d) or T["split"]):
        return []
    b, _, te = _plan(h)
    xh = T["xh"] - h["x"]
    s1 = te(0.0) - xh
    for _ in range(40):                                      # donde el corte llega al borde de fuga
        s1 = 0.5 * s1 + 0.5 * (te(min(_half(d, foam, s1), 0.6 * b)) - xh)
    y1 = min(_half(d, foam, s1), 0.6 * b)
    P = [(y1, te(y1))]
    k = T["xr"] - T["xh"] if T.get("xr") is not None else -1.0
    if T["e0"] + 1.0 < k < s1 - 1.0:
        P.append((_half(d, foam, k), xh + k))
    y0 = min(_half(d, foam, T["e0"]), 0.6 * b)
    return P + [(y0, (xh if not T["split"] else _hx(d)(y0)) + T["e0"])]


def _hx(d):
    """x de la bisagra (desde el borde de ataque de la raíz) en la estación y."""
    h, T = d["htail"], d["_tail"]
    if not T["split"]:
        return lambda y: T["xh"] - h["x"]
    k, (b, le, te) = h["elevator"]["hinge"], _plan(h)
    return lambda y: le(y) + k * (te(y) - le(y))


def _tabs(d, foam):
    """Lengüetas de la deriva en el estabilizador: [(X0, X1)…]."""
    from mech3d import foam_v3 as v3
    h, v = d["htail"], d["vtail"]
    if not (h["on"] and v["on"]):
        return []
    g = _glue(d)
    return v3._tabs(max(v["x"], h["x"]) + 5.0, min(g, h["x"] + h["root_chord"]) - 5.0)


def _glue(d):
    """X donde acaba la base pegada de la deriva: delante de la bisagra del elevador y de la suya."""
    v, T = d["vtail"], d["_tail"]
    q = [v["x"] + v["root_chord"]]
    if T["xh"] is not None and _passes(d):
        q.append(T["xh"] - 1.0)
    if v["rudder"]["on"]:
        q.append(v["x"] + v["rudder"]["hinge"] * v["root_chord"] - 3.0)
    return min(q)


def _stab(d, foam, half, tail_w, boom):
    from mech3d import foam_v3 as v3
    h, v, T, t = d["htail"], d["vtail"], d["_tail"], foam["thickness"]
    b, le, te = _plan(h)
    ele = T["xh"] is not None
    name = "Estabilizador (mitad derecha)" if half else "Estabilizador horizontal"
    p = fb.Part("htail_half" if half else "htail", name, "htail", qty=2 if half else 1, mirror=half, name_mirror=name.replace("derech", "izquierd"),
                where="Cada mitad del estabilizador; únelas en el centro, rectas, con cinta por arriba y por abajo. No cabe entero en la plancha." if half else "Sobre la cola, centrado y recto (mira el avión desde atrás).",
                how="Placa plana." + (" La bisagra es la línea roja: bisel de 45° por arriba, sin cortar el papel de abajo. Pega al fuselaje sólo lo que queda delante de ella." if ele else ""))
    N, hx = _notch(d, foam), _hx(d) if ele else None
    R = [(0.0, le(0)), (b, le(b)), (b, te(b))] + (N if N else [(0.0, te(0))])          # mitad derecha, de delante a atrás
    if N and not T["split"]:
        R.append((0.0, N[-1][1]))
    tabs = _tabs(d, foam)
    if half:
        q = [(0.0, N[-1][1])] if N and T["split"] else []                              # (partido: la raíz de la parte fija acaba en su bisagra)
        cen = []
        for a, c in reversed(tabs):
            w = (t + SLOT) / 2
            cen += [(0.0, c - h["x"] + SLOT), (w, c - h["x"] + SLOT), (w, a - h["x"] - SLOT), (0.0, a - h["x"] - SLOT)]
        O = R + q + cen
    else:
        O = R + [(-y, x) for y, x in R[::-1] if y > 1e-9]
    O = [[y, -x] for y, x in O]
    p.add("cut", O, closed=True)
    H = [] if half else [fb._rect(-(t + SLOT) / 2, -(c - h["x"]) - SLOT, (t + SLOT) / 2, -(a - h["x"]) + SLOT) for a, c in tabs]
    for q in H:
        p.add("cut", q, closed=True, hole=True)
    fix, mov = [np.array(O)], []
    if ele:
        y0 = N[-1][0] if T["split"] else 0.0
        L = [[y0, -hx(y0)], [b, -hx(b)]]
        lines = [L] if half else [[[-b, -hx(b)], [b, -hx(b)]]] if not T["split"] else [L, [[-b, -hx(b)], [-y0, -hx(y0)]]]
        for q in lines:
            p.add("bevel", q)
        fb._bevel_arrow(p, [0.35 * b, -hx(0.35 * b)], [0.65 * b, -hx(0.65 * b)], 1, "bisagra: bisel 45° por arriba", 2.6)
        ym = max(0.5 * b, (N[0][0] if N else 0) + 0.25 * b)
        p.text(ym, -0.5 * (hx(ym) + te(ym)), "elevador", min(3, 0.3 * (te(ym) - hx(ym))))
        r = [(y, x) for y, x in R if x < hx(y) - 0.05]                                 # la placa fija y el timón, por separado (vista 3D)
        F = r + [(b, hx(b)), (y0, hx(y0))]
        M = [(y0, hx(y0) + 0.8), (b, hx(b) + 0.8), (b, te(b))] + (N if N else [(0.0, te(0))]) + ([(0.0, N[-1][1])] if N and not T["split"] else [])
        two = lambda Q: Q + [(-y, x) for y, x in Q[::-1] if y > 1e-9]
        if half:
            fix, mov = [F + ([(0.0, hx(y0))] if y0 else [])], [M]
        elif T["split"]:
            fix, mov = [two(F)], [M, [(-y, x) for y, x in M]]
        else:
            fix, mov = [two(F)], [[(-y, x) for y, x in M[::-1] if y > 1e-9] + M]
        fix, mov = ([np.array([[y, -x] for y, x in q]) for q in Q] for Q in (fix, mov))
        if T["stick"] and N:
            s, e = T["stick"], min(STICK_L / 2, 0.8 * b)
            p.add("ref", [[0.0 if half else -e, -(hx(0) + s)], [e, -(hx(0) + s)]], name="palito Ø3 por arriba")
            p.how += f" Pega un palito de brocheta Ø3 × {2 * e:.0f} mm por arriba del elevador, sobre la línea gris (a {s:.0f} mm de la bisagra): une las dos mitades del elevador."
        elif T["split"]:
            p.how += " Las dos mitades del elevador se unen con un alambre en U (Ø1,5 mm) por debajo."
        if N:
            p.how += " El corte del centro deja sitio al timón de dirección."
    x_end = (hx(0) if ele else te(0)) - 1.0
    for yv, lab in [(0.0, "centro (viga de cola)")] if boom else [(-tail_w / 2, "fuselaje"), (tail_w / 2, "fuselaje")] if tail_w > 1 else []:
        if not half or yv >= 0:
            p.add("ref", [[yv, -le(yv)], [yv, -x_end]], name=lab)
    p.glue_mm = 2 * x_end
    p.label(at=((0.5 if half else 0.42) * b, -0.42 * x_end))
    m = v3.Flat((h["x"], 0, h["z"]), (0, 1, 0), (-1, 0, 0), (0, 0, 1))
    v3._put(p, v3.Sol(fix + [np.array(q) for q in H], m, -t / 2, t / 2, half), *[v3.Sol([q], m, -t / 2, t / 2, half, group="ctrl") for q in mov])
    return p


# ------------------------------------------------------------------------------------------------------------ la deriva
def _fin(d, foam):
    from mech3d import foam_v3 as v3
    h, v, T, t = d["htail"], d["vtail"], d["_tail"], foam["thickness"]
    H, X, lift, rud = v["height"], v["x"], T["lift"], v["rudder"]["on"]
    le, te = (lambda w: _u(v, 0.0, w)), (lambda w: _u(v, 1.0, w))
    on_plate = h["on"] and X + v["root_chord"] > h["x"] - 1.0
    R, ug = T["roof"], _glue(d) - X
    back = ug < te(0) - 1.0                                  # la base se levanta por detrás de ahí
    front = []
    if on_plate and R is not None:                           # delante del estabilizador, la deriva baja hasta el lomo
        x0 = R[1] if R[1] is not None else R[2] - T["cut"] - 90.0
        if h["x"] - 1.0 - max(X, x0) > 8.0:
            ua = max(le(-t), x0 - X)
            front = [(ua, -t), (h["x"] - 1.0 - X, -t), (h["x"] - 1.0 - X, 0.0)]
            if ua > le(-t) + 0.5:
                front = [(le(0), 0.0), (ua, 0.0)] + front
    B = front or [(le(0), 0.0)]
    tabs = _tabs(d, foam) if on_plate else []
    for a, c in tabs:
        B += [(a - X, 0.0), (a - X, -t), (c - X, -t), (c - X, 0.0)]
    B += [(ug, 0.0), (ug, lift), (te(lift), lift)] if back else [(te(0), 0.0)]
    O = B + [(te(H), H), (le(H), H)]
    drop = f" Sólo se pega hasta {ug:.0f} mm de su punta de delante: detrás, la base queda {lift:.0f} mm en el aire para que el elevador y el timón se muevan. No la pegues ahí." if back else ""
    p = fb.Part("vtail", "Deriva (timón de dirección)" if rud else "Deriva", "vtail", qty=1,
                where=("De pie sobre el centro del estabilizador, con sus lengüetas en las ranuras" + (", y por delante apoyada en el lomo." if front else ".")) if tabs else "De pie en el centro, al final del fuselaje.",
                how="Placa plana; bisel de la bisagra; pégala a 90° (usa una escuadra)." + drop)
    p.add("cut", O, closed=True)
    M, Q = O, None
    if rud:
        hg = v["rudder"]["hinge"]
        w0 = lift if back else 0.0
        hl = [[_u(v, hg, w0), w0], [_u(v, hg, H), H]]
        p.add("bevel", hl)
        fb._bevel_arrow(p, hl[0], hl[1], -1, "bisagra: bisel 45°", 2.6)
        M = [q for q in B if q[0] < hl[0][0] - 0.05] + [tuple(hl[0]), tuple(hl[1]), (le(H), H)]
        Q = [(hl[0][0] + 0.8, w0), (te(w0), w0), (te(H), H), (hl[1][0] + 0.8, H)]
    p.add("ref", [[le(3) + 1, 3], [ug - 1, 3]], name="pega aquí")
    p.text(max(0.5 * ug, le(6.5) + 0.25 * ug), 6.5, "base: pega aquí", 2.6)
    p.glue_mm = 2 * ug
    p.label(at=(0.35 * v["root_chord"] + 0.3 * v["sweep"], 0.4 * H))
    m = v3.Flat((X, 0, v["z"]), (1, 0, 0), (0, 0, 1), (0, 1, 0))
    v3._put(p, v3.Sol([np.array(M)], m, -t / 2, t / 2, False), *([v3.Sol([np.array(Q)], m, -t / 2, t / 2, False, group="ctrl")] if Q else []))
    return p


def _gusset(d, foam):
    """Dos escuadras en el rincón de la deriva, delante de las bisagras."""
    from mech3d import foam_v3 as v3
    h, v, t = d["htail"], d["vtail"], foam["thickness"]
    on_plate = h["on"] and v["x"] + v["root_chord"] > h["x"] - 1.0
    a, b = (max(v["x"], h["x"]) + 6.0 if on_plate else v["x"] + 10.0), _glue(d) - t - 3.0
    if b < a:
        return None
    X = a + 0.4 * (b - a)
    g = min(max(GUSSET, 0.2 * v["height"]), 60.0)            # más grandes cuanto más alta es la deriva: el tirón en la cola queda parecido en todas (≈ 0,1 MPa a 20 m/s)
    y = (min(g, 0.4 * h["span"] / 2) if on_plate else min(g, d["fuselage"]["tail_w"] / 2 - t / 2)) if d["fuselage"]["on"] or on_plate else 0.0
    s = min(g, 0.4 * v["height"])
    if y < 6:
        return None
    p = fb.Part("tail_gusset", "Escuadra de la cola", "former", qty=2, where="En el rincón entre la deriva y el estabilizador" + (" (o el lomo)" if not on_plate else "") + ", delante de las bisagras, una a cada lado.",
                how="Pégala con un cordón de cola por los dos catetos: mantiene la deriva a 90° y hace que no se doble.")
    O = [[0, 0], [y, 0], [0, s]]
    p.add("cut", O, closed=True)
    p.glue_mm = y + s
    p.label()
    v3._put(p, *[v3.Sol([np.array(O, float)], v3.Flat((X, sg * t / 2, v["z"]), (0, sg, 0), (0, 0, 1), (1, 0, 0)), 0.0, t, False) for sg in (1, -1)])
    return p


def parts(d, foam, pod_boom=False, tail_w=0.0):
    """Las piezas de la cola (sustituye a foamboard.tail_parts cuando el diseño lleva `_tail`)."""
    out = []
    if d["htail"]["on"]:
        p = _stab(d, foam, False, tail_w, pod_boom)
        lo, hi = p.bbox()
        if max(hi - lo) > max(foam["sheet"]) - 2 * fb.MARGIN:
            p = _stab(d, foam, True, tail_w, pod_boom)
        out.append(p)
    if d["vtail"]["on"]:
        out.append(_fin(d, foam))
        g = _gusset(d, foam)
        if g is not None:
            out.append(g)
    return out


def shop(d, foam, ctx):
    """Compras y avisos de la cola nueva."""
    T, h, v = d["_tail"], d["htail"], d["vtail"]
    if T["stick"] and _notch(d, foam):
        ctx["buy"].append(f"1 palito de brocheta Ø3 mm × {2 * min(STICK_L / 2, 0.4 * h['span']):.0f} mm (une las dos mitades del elevador)")
    if T["split"]:
        ctx["buy"].append("Alambre Ø1,5 mm × 120 mm, doblado en U (une las dos mitades del elevador)")
    if v["on"] and _glue(d) - v["x"] < max(30.0, 0.3 * v["root_chord"]):
        ctx["warn"]("warn", "La deriva queda casi entera detrás de la bisagra del elevador y apenas hay donde pegarla: adelántala en el paso 2.")
    if h["on"] and T["xh"] is not None and T["roof"] is not None and T["x1"] - h["x"] < 30.0:
        ctx["warn"]("warn", "El estabilizador apenas pisa el fuselaje: alarga el fuselaje o adelanta la cola para poder pegarlo.")


def note(d, foam, which):
    """Frases para los pasos de armado (planos y taller de doblado). which = 'htail' | 'vtail' | 'plan'."""
    T = d.get("_tail")
    if not T:
        return ""
    stick = T["stick"] and _notch(d, foam)
    a = ("Pega el estabilizador sólo por delante de la bisagra: el fuselaje acaba justo ahí para que el elevador pueda bajar."
         + (f" Luego pega el palito de brocheta por arriba del elevador, a {T['stick']:.0f} mm de la bisagra: une sus dos mitades." if stick else " Une las dos mitades del elevador con el alambre en U, por debajo." if T["split"] else "")) if T["xh"] is not None and d["htail"]["on"] else ""
    b = "Mete las lengüetas de la deriva en sus ranuras. Detrás, su base queda en el aire: no la pegues ahí, o el elevador y el timón no se moverán." if d["vtail"]["on"] and _glue(d) < d["vtail"]["x"] + d["vtail"]["root_chord"] - 1 else ""
    return {"htail": a, "vtail": b}.get(which) if which != "plan" else " ".join(q for q in (a, b, "Antes de seguir, mueve el elevador y el timón con la mano: deben girar 25° a cada lado sin rozar." if T["xh"] is not None else "") if q)


def old_warning(d, foam):
    """Aviso para un avión clásico con un método de antes (planos que no cambian): qué cortar, con medidas, para que el elevador se mueva."""
    if d.get("_tail") or d.get("type") == "flying_wing" or ac.is_v3(d) or not (d["htail"]["on"] and d["htail"]["elevator"]["on"]):
        return ""
    e = seat(d, dict(foam, wing_tech=foam["wing_method"]))
    T, h, v, t = e["_tail"], e["htail"], e["vtail"], foam["thickness"]
    hg = d["htail"]["elevator"]["hinge"]
    mid, tip = h["x"] + hg * h["root_chord"], h["x"] + h["sweep"] + hg * h["tip_chord"]
    bent = abs(mid - tip) > 1.0 and not T["split"]           # en esos planos la bisagra hace un pico en el centro: así un timón de una pieza no gira
    x0 = tip if bent else mid
    out = [f"Haz la bisagra en una sola línea recta, de una punta a la otra de la línea roja: en el centro queda {abs(mid - tip):.0f} mm más {'adelante' if tip < mid else 'atrás'} que en el plano"] if bent else []
    if T["roof"] is not None and T["roof"][2] > x0 - AIR + 0.5:
        n = math.ceil(T["roof"][2] - x0 + AIR) + 1
        out.append(f"{'corta' if out else 'Corta'} los últimos {n} mm " + ("de la viga de cola (y de su soporte, si lleva)" if foam["fuselage_method"] == "pod" else "del fuselaje (los dos laterales, el piso y el techo)") + ", para que acabe justo delante de la bisagra del estabilizador")
    if _passes(e):
        g = _glue(e) - v["x"] + min(x0 - T["xh"], 0.0)
        P = _notch(e, foam)
        out.append(f"{'corta' if out else 'Corta'} de la base de la deriva una tira de {T['lift']:.0f} mm de alto, desde {g:.0f} mm de su punta de delante hasta atrás")
        if P:
            out.append(f"haz en el centro del elevador un corte en V: {2 * P[0][0]:.0f} mm de ancho en el borde de atrás y {2 * P[-1][0]:.0f} mm a {T['e0']:.0f} mm de la bisagra"
                       + (f", y une las dos mitades con un palito de brocheta de {2 * min(STICK_L / 2, 0.4 * h['span']):.0f} mm por arriba, a {T['stick']:.0f} mm de la bisagra" if T["stick"] else ""))
    if not out:
        return ""
    return ("Ojo: con esta forma de ala (la de antes) el elevador no puede moverse, porque pisa el fuselaje y la deriva. " + "; ".join(out)
            + ". Pega la cola sólo por delante de la bisagra. Si aún no has cortado nada, en «Método» elige una forma de ala nueva: sus planos ya salen bien.")


def old_warning_v3(d, foam, ctx):
    """Lo mismo para los aviones v3 guardados con un método de antes: llaves que pasan por debajo de un mando y puntas del estabilizador que frenan las
    derivas de los extremos. → [frases], con el corte medido."""
    if foam.get("wing_tech") or not ctx.get("W"):
        return []
    t, out = foam["thickness"], []
    for k, wc in ctx["W"].items():
        for j, (ya, yb, xa, xb) in enumerate(wc.keys):
            n = 0.0
            X = wc.xle(max(ya, 0.0) if j == 0 else 0.5 * (ya + yb))
            for c in wc.ctrls:
                for y in np.linspace(max(ya, c["sa"], 0.0), min(yb, c["sb"]), 5) if min(yb, c["sb"]) - max(ya, c["sa"], 0.0) > 1 else ():
                    n = max(n, (wc.xle(y) if j == 0 else X) + xb - wc.xle(y) - wc.hinge_at(c, y) * wc.chord(y))
            if n > 0.5:
                lab = "" if len(ctx["W"]) == 1 else f" ({wc.label.lower()})"
                out.append(f"Ojo: la {'llave central' if j == 0 else f'llave de unión {j}'}{lab} pasa por debajo de un mando del ala, que así no puede moverse hacia abajo. "
                           f"Corta {math.ceil(n) + 2} mm de su borde de atrás, para que acabe delante de la bisagra (línea roja).")
    tl, S = ctx.get("tail") or {}, ac.surfaces(d)
    if tl.get("fin_host") == "tip" and d["vtail"]["rudder"]["on"]:
        h, v = S["htail"], S["vtail"]
        z = min(max(tl.get("zn", h.z0) - v.z0, 0.0), v.L) / v.L
        xr, te = v.xle(z) + d["vtail"]["rudder"]["hinge"] * v.chord(z), h.xle(1.0) + h.chord(1.0)
        a = te - (xr - 1.0 - 0.55 * t)
        b = max(te - xr, 0.0) * math.tan(math.radians(SWING)) + 0.655 * t + AIR - t / 2
        if te > xr:
            out.append(f"Ojo: cada timón de dirección no puede moverse hacia dentro, porque roza la punta del estabilizador. Corta en diagonal la esquina de atrás de las dos puntas "
                       f"del estabilizador: {math.ceil(a)} mm por el canto de la punta y {math.ceil(b) + 1} mm por el borde de atrás.")
    return out


# ------------------------------------------------------------------------------------------------------------ vista 3D
def body3d(d, foam, wc, parts_, finfo):
    """Fuselaje y cola tal como salen de los planos (clásicos con cola nueva), en el formato de `model3d`. Las piezas ya van numeradas y a (0, 0)."""
    from mech3d import foam_fold as ff, foam_v3 as v3
    by, fi, own = {p.id: p for p in parts_}, dict(finfo or {}), []

    class Q:
        def __init__(self, p, sols):
            self.id, self.name, self.name_mirror, self.group, self.num, self.sols = p.id, p.name, p.name_mirror, p.group, p.num, sols
    G = {}
    for p in parts_:                                         # (copias: `_classic_box` les pone sus sólidos)
        if getattr(p, "lo0", None) is not None:
            q = copy.copy(p)
            q.__dict__.pop("sols", None)
            G[p.id] = q
    extra = []
    if d["fuselage"]["on"] and fi:
        f, w = d["fuselage"], d["wing"]
        fi["_Lf"] = fi["length"] if foam["fuselage_method"] != "pod" else min(f["length"], max(w["x"] + 0.75 * w["root_chord"], f["nose"] + 80))      # (como fuselage_parts)
        ff._classic_box(G, wc, d, foam, fi, v3.Sol, v3.Flat)
        for q in G.values():
            s = q.__dict__.get("sols")
            if s:
                own.append(Q(q, s))
            elif getattr(q, "prism", None):                  # viga de cola: caja plegada
                b, M = fi["side"], q.prism[0][1]
                L, t = float(np.asarray(q.outline())[:, 0].max()), foam["thickness"]
                x, y, z = M[:3, 3]
                own.append(Q(q, [v3.Sol([fb._rect(x, y + (t if k < 2 else 0), x + L, y + b - (t if k < 2 else 0))] if k < 2 else [fb._rect(x, z, x + L, z + b)],
                                        v3.Flat((0, 0, z + k * (b - t)), (1, 0, 0), (0, 1, 0)) if k < 2 else v3.Flat((0, y + (k - 2) * (b - t), 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)), 0, t, False) for k in range(4)]))
        if fi.get("_tube"):
            a, b, r = fi["_tube"]
            extra.append(("boom", "Viga de cola (tubo de carbono)", "rod", [v3.Rod([a, b], r, both=False)]))
    for p in parts_:
        if p.group in ("htail", "vtail") or p.id == "tail_gusset":
            own.append(Q(p, p.sols))
    S = stick_line(d, foam)
    if S:
        extra.append(("tail_stick", "Palito Ø3 del elevador", "rod", [v3.Rod(S, STICK_D / 2, both=False)]))
    return v3._model3d(own, extra)


def stick_line(d, foam):
    """Los dos extremos del palito que une el elevador (en el avión), o None."""
    T = d.get("_tail")
    if not T or not T["stick"] or not _notch(d, foam):
        return None
    h, e = d["htail"], min(STICK_L / 2, 0.4 * d["htail"]["span"])
    z = h["z"] + foam["thickness"] / 2 + STICK_D / 2
    return [(T["xh"] + T["stick"], -e, z), (T["xh"] + T["stick"], e, z)]
