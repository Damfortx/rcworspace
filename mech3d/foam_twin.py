"""Avión de DOS CUERPOS en foamboard (aircraft_twin.py): dos cajas iguales, un ala y una cola de lado a lado.

- Cuerpo: se dibuja UNA vez, en «el medio» (un cuerpo en Y = 0 con la misma ala y la misma cola), y cada pieza sale el doble de veces, en +y y en −y.
- Ala: de pieles (las técnicas de foam_wing.py) con dos tubos de carbono enteros que cruzan los dos cuerpos por dentro, apoyados en la cara de abajo. El gordo va
  pegado por detrás del alma; el fino, más atrás. Las costillas dejan libre su sitio y un paso para los cables. Encima de los cuerpos no hay llaves: chocarían con su asiento.
- Cola: una sola placa de un cuerpo al otro, con el elevador sólo entre ellos y una deriva de pie en cada uno.
Todo lo de aquí se usa sólo si `aircraft_twin.y(d)` > 0. mm.
"""
import copy
import math

import numpy as np

from mech3d import aircraft as ac, aircraft_twin as tw

BIG, THIN = (12, 10, 8, 6), (5, 4, 3)        # diámetros de tubo que se encuentran en cualquier tienda (el de 3, varilla maciza)
CABLE = 9.5                                  # paso de los cables por las costillas, detrás del tubo gordo (un conector de servo mide 8 × 3)
LANDING = "Si un motor se para, el avión gira hacia ese lado: corta el gas y planea. Carga las dos baterías a la vez y aterriza antes de que se agoten."
E_C, S_C = 100e3, 400.0                      # carbono corriente: MPa de rigidez y los que se le piden como mucho (aguanta más) [valores bajos de catálogo]


def y(d):
    return tw.y(d)


# ------------------------------------------------------------------------------------------------------------ opciones
def params(d, foam, raw=None):
    """Dos cuerpos: el ala va siempre de pieles (dentro van los tubos) y el fuselaje, de caja entera. Apunta en `foam["twin"]` lo que se ha cambiado."""
    if not tw.y(d):
        return foam
    from mech3d import foam_wing as fw
    F = (raw or {}).get("foam") if isinstance((raw or {}).get("foam"), dict) else {}
    asked = [(F.get("wing_methods") or {}).get("wing") if isinstance(F.get("wing_methods"), dict) else None, F.get("wing_method")]
    m = next((q for q in asked if q), "auto")
    out = fw.params({"wing_method": m if m in fw.FOLD else "auto", "wing_opts": F.get("wing_opts")}, dict(foam))
    out["twin"] = {"wing": m if m != "auto" and m not in fw.FOLD else None, "pod": foam["fuselage_method"] == "pod"}
    out["wing_method"], out["fuselage_method"] = "ft_fold", "box"
    return out


def tell(foam, ctx):
    q = foam.get("twin") or {}
    if q.get("wing"):
        ctx["warn"]("info", "Con dos cuerpos el ala se hace con dos pieles: por dentro pasan los tubos de carbono que unen los cuerpos.")
    if q.get("pod"):
        ctx["warn"]("info", "Con dos cuerpos no se puede usar «pod + viga»: cada fuselaje se hace de caja entera.")


# ------------------------------------------------------------------------------------------------------------ los dos tubos del ala
def zone(d):
    """[ya, yb] que ocupa el cuerpo derecho debajo del ala."""
    h = d["fuselage"]["width"] / 2
    return tw.y(d) - h - 2, tw.y(d) + h + 2


def _room(wc, X, r, end, sunk=False):
    """Alturas (mundo) entre las que cabe un tubo recto y horizontal de radio r en X, de lado a lado hasta `end`: (la más baja, la más alta) de su eje.
    sunk = metido en una ranura de la cara de abajo, de la que sólo queda el papel de fuera (o 1 mm de espuma, sin papel)."""
    from mech3d import foam_wing as fw
    lo, hi = -1e9, 1e9
    for v in np.unique(np.r_[np.linspace(0.0, end, 15), min(tw.straight_to(wc.d0), end)]):
        R = fw._raw(wc, v)
        x = X - float(wc.xle(v)) + np.linspace(-r, r, 7)
        if x[0] < R["xn"] or x[-1] > min(R["xw"], wc.x_be(v)):
            return 1e9, -1e9
        a = wc.world(v, x, np.interp(x, R["g"], R["zl"] + (0.0 if sunk else R["tl"])))[:, 2] + ((0.5 if wc.foam["paper"] else 1.0) if sunk else 0.0)
        b = wc.world(v, x, np.interp(x, R["g"], R["up"] - R["tu"]))[:, 2]
        arc = np.sqrt(np.maximum(r * r - np.linspace(-r, r, 7) ** 2, 0.0))
        lo, hi = max(lo, float((a + (r if sunk else arc)).max())), min(hi, float((b - arc).min()))
    return lo + 0.1, hi - 0.2


def tubes(wc):
    """Los tubos que caben de verdad entre las dos pieles: [{d, X, Z, end, main, sunk}]. El gordo, tan largo como quepa sin pasar de un tubo de 1 m. En un ala
    fina se hunden en una ranura de la cara de abajo; el gordo, sólo si suelto no cabe uno que aguante."""
    from mech3d import foam_wing as fw
    d, t, out = wc.d0, wc.t, []
    y1 = tw.straight_to(d)
    want = d["wing"].get("spars") or [{"pos": 0.3, "d": 10}, {"pos": 0.58, "d": 5}]
    web = lambda v: float(wc.xle(v) + wc.spar_x(v, *fw._tr_of(wc, v)))
    strong = lambda D: one_leg(wc, D) <= 0.75 * S_C
    for k, (sizes, need) in enumerate(((BIG, y1 + 60.0), (THIN, y1 + 18.0))):
        D0 = want[k]["d"] if k < len(want) else 5
        got, L = None, [q for q in sizes if q <= D0 + 0.1]
        for D, sunk in [(q, False) for q in L if k or strong(q)] + [(q, True) for q in L if k or strong(q)] + ([] if k else [(q, s) for q in L if not strong(q) for s in (False, True)]):
            r = D / 2
            L = [need] if k else sorted({need} | {float(v) for v in np.arange(math.ceil(need / 10) * 10, min(499.0, wc.L - 30) + 0.1, 10)} | ({499.0} if 499 < wc.L - 30 else set()), reverse=True)
            for e in L:
                if e > wc.L - 12:
                    continue
                g = np.linspace(0, e, 21)
                if k == 0:
                    XX = [max(web(v) for v in g) + t / 2 + 0.3 + r]
                else:                                        # si en su sitio no cabe, algo más adelante, donde el ala es más gruesa
                    p, c = want[1]["pos"] if len(want) > 1 else 0.58, wc.chord(0.0)
                    XX = [float(wc.xle(0.0) + (p - f) * c) for f in np.arange(0.0, 0.16, 0.02)]
                    a = out[0]["X"] + out[0]["d"] / 2 + 24 + r if out else -1e9
                    XX = [X for X in XX if X >= a] or [a]
                for X in XX:
                    lo, hi = _room(wc, X, r, e, sunk)
                    if hi >= lo:
                        got = {"d": D, "X": X, "Z": lo, "end": e, "main": k == 0, "sunk": sunk}
                        break
                if got:
                    break
            if got:
                break
        if got:
            out.append(got)
        elif k == 0:
            return []
    return out


def of(wc):
    return wc.__dict__.get("tubes") or []


def plan(wc, ctx=None, lab=""):
    """Decide los tubos (y avisa si no caben o son más finos de lo que piden las cuentas)."""
    wc.tubes = tubes(wc) if tw.y(wc.d0) and wc.kind == "wing" and wc.method == "ft_fold" else []
    if ctx is None or not tw.y(wc.d0):
        return
    if not any(q["main"] for q in wc.tubes):
        ctx["warn"]("bad", f"El ala es demasiado fina para llevar dentro el tubo de carbono que une los dos cuerpos ({_thick(wc):.0f} mm de grueso con plancha de {wc.t:g} mm): usa una plancha más fina o un ala con más cuerda.")
        return
    s = one_leg(wc)
    if s > S_C:
        ctx["warn"]("bad", f"El tubo que cabe dentro del ala (Ø{wc.tubes[0]['d']:g} mm) se queda corto si el avión cae sobre un solo cuerpo. No lo hagas con plancha de {wc.t:g} mm: usa una más fina, donde cabe uno más gordo, o un ala con más cuerda.")
    elif s > 0.75 * S_C:
        ctx["warn"]("warn", f"El tubo de Ø{wc.tubes[0]['d']:g} mm es lo que cabe dentro del ala, pero va justo si el avión cae sobre un solo cuerpo. Usa una plancha más fina: cabrá uno más gordo.")


def _thick(wc):
    return float(wc.thickness_mm(0.0))


def _W(D):
    """(área, módulo resistente) de un tubo de pared 1 mm (el de 3, macizo)."""
    i = D - 2 if D > 3.5 else 0.0
    return math.pi / 4 * (D ** 2 - i ** 2), math.pi / 32 * (D ** 4 - i ** 4) / D


def one_leg(wc, D=None):
    """MPa del tubo gordo si el avión cae sobre un solo cuerpo a 3 g y lo aguanta todo él (la misma cuenta que en el impreso)."""
    d = wc.d0
    M = 3 * 9.81 * 0.35 * d["mass"]["target_g"] / 1000 * 2 * tw.y(d)      # N·mm: lo que cuelga del otro cuerpo
    return M / _W(D or wc.tubes[0]["d"])[1]


def cable(wc):
    """¿Cabe un conector de servo (8 × 3 mm) por dentro del ala, detrás del tubo gordo, de un cuerpo al otro?"""
    from mech3d import foam_wing as fw
    T = of(wc)
    return bool(T) and min(fw.gap(wc, 0.0, T[0]["X"] - float(wc.xle(0.0)) + T[0]["d"] / 2 + u) for u in (1.0, 5.0, CABLE)) >= 4.0


def grams(D, ln):
    return _W(D)[0] * ln * 1.6e-3


# ------------------------------------------------------------------------------------------------------------ resistencia
def loads(d, y_, V, M, W):
    """El peso va repartido entre los dos cuerpos: entre ellos el ala casi no se dobla."""
    ty = tw.y(d)
    if not ty:
        return V, M
    k = y_ < ty
    return np.where(k, V - W / 2, V), np.where(k, np.abs(M - W / 2 * (ty - y_)), M)


def _zloc(wc, q, v):
    """Altura del eje del tubo sobre la cuerda, en la estación v."""
    x = q["X"] - float(wc.xle(v))
    return q["Z"] - float(wc.world(v, [x], 0.0)[0, 2])


def fibers(wc, v):
    """Los tubos, como dos fibras cada uno a ±r/√2: (altura, rigidez, deformación a compresión, a tracción)."""
    out = []
    for q in of(wc):
        if v < q["end"] - 25:
            A, z = _W(q["d"])[0], _zloc(wc, q, v)
            out += [(z + s * q["d"] / 2.83, E_C * A / 2, S_C / E_C, S_C / E_C) for s in (1, -1)]
    return out


def alone(wc, v):
    """N·mm que aguantan los tubos solos, aunque la piel se arrugue."""
    return sum(S_C * _W(q["d"])[1] for q in of(wc) if v < q["end"] - 25)


# ------------------------------------------------------------------------------------------------------------ sitio en las piezas del ala
def stations(wc, st):
    """Costillas de más: una a cada lado de donde el ala empieza a estrecharse (ahí se unen los tramos y no hay llave) y otra sobre el costado de dentro de cada cuerpo."""
    if not tw.y(wc.d0) or wc.kind != "wing":
        return st, []
    return st + [zone(wc.d0)[0] + 2 + wc.t / 2], [float(tw.straight_to(wc.d0))]


def clear(wc, v, C, lo, hi):
    """Quita de los trozos de costilla el sitio de los tubos y, detrás del gordo, el paso de los cables. C = [polígonos]; lo, hi = las pieles por dentro."""
    t = wc.t
    T = [q for q in of(wc) if v - t / 2 < q["end"] + 0.5]
    if not T:
        return C
    x0, way = float(wc.xle(v)), CABLE if cable(wc) else 0.0
    for q in T:
        x, r = q["X"] - x0, q["d"] / 2 + 0.3
        a, b = x - r, x + r + (way if q["main"] else 0.0)
        zt = _zloc(wc, q, v) + r                              # lo de arriba del tubo
        new = []
        for P in C:
            p, s = float(P[:, 0].min()), float(P[:, 0].max())
            if b <= p or a >= s:
                new.append(P)
                continue
            roof = min(float(hi(u)) for u in np.linspace(max(a, p), min(b, s), 5)) - zt
            if not q["main"] and roof >= max(2.5, 0.5 * t) and a > p + 4 and b < s - 4:      # el fino pasa por una muesca abierta por abajo
                L, U = _split(P)
                L = np.vstack([L[L[:, 0] < a - 0.01], [[a, float(lo(a))], [a, zt], [b, zt], [b, float(lo(b))]], L[L[:, 0] > b + 0.01]])
                new.append(np.r_[L, U])
                continue
            for u, w in ((p, a), (b, s)):
                if w - u >= 10:
                    new.append(_crop(P, u, w))
        C = [P for P in new if np.ptp(P[:, 1]) >= 4]
    return C


def _split(P):
    """Contorno de costilla (abajo de delante a atrás, arriba de vuelta) → (línea de abajo, línea de arriba)."""
    k = len(P) // 2
    return P[:k], P[k:]


def _crop(P, a, b):
    L, U = _split(P)
    U = U[::-1]
    cut = lambda Q: np.vstack([[a, np.interp(a, Q[:, 0], Q[:, 1])], Q[(Q[:, 0] > a + 0.01) & (Q[:, 0] < b - 0.01)], [b, np.interp(b, Q[:, 0], Q[:, 1])]]) if len(Q) > 1 else Q
    return np.r_[cut(L), cut(U)[::-1]]


def mark_skin(wc, p, LO, sec_at, ys, y0, y1):
    """En la cara de abajo: las líneas (o las ranuras) de los tubos y la ventana por la que bajan los cables a cada cuerpo."""
    from mech3d import foamboard as fb, foam_wing as fw
    for q in of(wc):
        e = min(q["end"], y1)
        if e - y0 < 8:
            continue
        Y = [v for v in ys if v < e - 1] + [e]
        sec_at(e)
        if q["sunk"]:
            h = q["d"] / 2 + 0.3
            E = [[LO(v, q["X"] - float(wc.xle(v)) + s * h) for v in Y] for s in (-1, 1)]
            for s in E:
                p.add("bfold", s)
            z = p.add("remove", E[0] + E[1][::-1], closed=True, what="foam")
            fw._lose(p, abs(fb._area(z["pts"])), fb.areal_density(wc.foam) - 2 * fw.face_g(wc.foam))
        for s in () if q["sunk"] else (-1, 1):
            p.add("ref", [LO(v, q["X"] - float(wc.xle(v)) + s * q["d"] / 2) for v in Y], name=f"Tubo Ø{q['d']:g}")
        m = Y[max(len(Y) // 6, 1)] if len(Y) > 2 else Y[0]
        p.text(*LO(m, q["X"] - float(wc.xle(m)) + (q["d"] / 2 + 3.2 if q["sunk"] else 0.0)), (f"ranura del tubo Ø{q['d']:g}: quita la espuma, deja el papel" if q["sunk"] else f"tubo Ø{q['d']:g}"), min(2.6, 0.45 * q["d"]) if not q["sunk"] else 2.4)
    ty, T = tw.y(wc.d0), of(wc)
    if T and cable(wc) and y0 + 12 < ty < y1 - 12:
        a = T[0]["X"] + T[0]["d"] / 2 + 1.5
        b = min(a + 14.0, T[1]["X"] - T[1]["d"] / 2 - 2.0) if len(T) > 1 else a + 14.0
        for v in (ty - 8, ty, ty + 8):
            sec_at(v)
        x = lambda X, v: X - float(wc.xle(v))
        p.add("cut", [LO(ty - 8, x(a, ty - 8)), LO(ty + 8, x(a, ty + 8)), LO(ty + 8, x(b, ty + 8)), LO(ty - 8, x(b, ty - 8))], closed=True, hole=True)
        p.text(*LO(ty, x(0.5 * (a + b), ty)), "cables", min(2.6, 0.3 * (b - a)))


def buy(wc, ctx):
    """Los tubos, a la compra y a la vista 3D. → gramos"""
    from mech3d import foam_v3 as v3
    g, x0 = 0.0, float(wc.xle(0.0))
    for n, q in enumerate(of(wc), 1):
        ln = 2 * q["end"]
        k = "varilla de carbono" if q["d"] <= 3 else "tubo de carbono"
        g += grams(q["d"], ln)
        ctx["buy"].append(f"1 {k} Ø{q['d']:g} mm × {ln:.0f} mm para el ala: de lado a lado, sin cortar; cruza los dos cuerpos con su centro a {q['X'] - x0:.0f} mm del borde de ataque")
        if "extra3d" in ctx:
            ctx["extra3d"].append((f"wing_tube_{n}", f"{k.capitalize()} Ø{q['d']:g} (entero de lado a lado)" if q["d"] > 3 else f"{k.capitalize()} Ø{q['d']:g} (entera de lado a lado)", "rod", [v3.Rod([(q["X"], -q["end"], q["Z"]), (q["X"], q["end"], q["Z"])], q["d"] / 2, both=False)]))
    return g


def short(wc):
    """Para la ficha del ala: qué tubos lleva."""
    s = " + ".join(f"{'varilla' if q['d'] <= 3 else 'tubo'} de carbono Ø{q['d']:g} × {2 * q['end'] / 10:.0f} cm" for q in of(wc))
    return s[0].upper() + s[1:] + ", de lado a lado"


OUTSIDE = "es fina y los conectores no pasan por dentro. Lleva los cables que cruzan de un cuerpo al otro (gas y timones) por debajo del ala, estirados y pegados con cinta."


def slide(wc):
    return (f"Mete {rods_text(wc)} hasta la mitad en una semiala, con epoxi lento; el gordo va pegado al alma" + (", hundido en su ranura" if of(wc)[0]["sunk"] else "") + ". Luego ensarta la otra semiala en los tubos.")


def rods_text(wc):
    return " y ".join(f"{'la varilla' if q['d'] <= 3 else 'el tubo'} de Ø{q['d']:g} × {2 * q['end']:.0f} mm" for q in of(wc))


# ------------------------------------------------------------------------------------------------------------ el cuerpo, dos veces
def alone_wing(wc):
    """El ala vista desde un cuerpo: la misma sección (entre los cuerpos es recta), sin la llave del centro, que queda en medio de los dos."""
    q = copy.copy(wc)
    q.keys = []
    return q


def _at(s, dy):
    from mech3d import foam_v3 as v3
    q = copy.copy(s)
    if isinstance(s, v3.Rod):
        q.P = [np.asarray(p, float) + (0.0, dy, 0.0) for p in s.P]
    elif isinstance(s.m, v3.Flat):
        q.m = v3.Flat(s.m.O + np.array([0.0, dy, 0.0]), s.m.U, s.m.V, s.m.N)
    else:
        q.m = v3._Shift(s.m, dy)
    return q


def pair(parts, ty):
    """Cada pieza del cuerpo, el doble de veces: sus sólidos en +ty y en −ty (los dibujos son los mismos)."""
    for p in parts:
        S = p.__dict__.get("sols") or []
        p.qty *= 2
        p.twin = True
        p.sols = [_at(s, g * ty) for g in (1, -1) for s in S]
        p.name, p.name_mirror = (q.replace(" de morro", "") if p.group in ("gear", "wheel") else q for q in (p.name, p.name_mirror))
        p.where = p.where.replace(" de morro", "").rstrip() + " Uno igual en cada cuerpo."
    return parts


def extras(ctx, n3, nw, nr, ty):
    """Lo mismo con lo que no se corta (alambres…): lo que el cuerpo ha añadido desde las posiciones n3, nw y nr de sus listas."""
    ctx["extra3d"][n3:] = [(f"{i}_{'R' if k > 0 else 'L'}", nm.replace(" de morro", ""), g, [_at(s, k * ty) for s in S]) for i, nm, g, S in ctx["extra3d"][n3:] for k in (1, -1)]
    ctx["wires"][nw:] = [w.replace("1 pata de morro", "2 patas (una por cuerpo)") for w in ctx["wires"][nw:]]
    if "rods" in ctx:
        ctx["rods"][nr:] = [(D, ln, 2 * n, what) for D, ln, n, what in ctx["rods"][nr:]]


# ------------------------------------------------------------------------------------------------------------ la cola
def stiffener(p, h, t, ty, slots, hinge, ctx):
    """Varilla hundida en la cara de arriba del estabilizador (la que se dibuja), de cuerpo a cuerpo: entre las lengüetas de las derivas y lejos de la bisagra."""
    c, X0 = float(h.chord(0.0)), p.info["X0"]
    D = 3.0 if t > 3.4 else 2.0
    w = D / 2 + 0.2
    S = sorted((a - 0.3, b + 0.3) for a, b, _, _ in slots)
    free = lambda x: all(x + w + 2 < a or x - w - 2 > b for a, b in S)
    L = [X0 + c * f for f in np.linspace(0.1, max(hinge - 0.1, 0.2), 60)]
    L = [x for x in L if free(x) and x - X0 > w + 5]
    if not L:
        return None
    x = min(L, key=lambda x: abs(x - X0 - 0.4 * c))
    e = min(h.L - 6.0, ty + 40.0)
    v, a = X0 - x, 0.0 if p.qty == 2 else -e                 # (en dos mitades, cada una lleva la suya)
    for s in (-w, w):
        p.add("bfold", [[a, v + s], [e, v + s]])
    p.add("remove", [[a, v - w], [e, v - w], [e, v + w], [a, v + w]], closed=True, what="foam")
    p.text(0.45 * ty, v + w + 3, f"ranura para la varilla Ø{D:g}: quita la espuma, deja el papel de la otra cara", 2.4)
    p.how += f" Antes de pegarla, mete en su ranura una varilla de carbono Ø{D:g} de {2 * e:.0f} mm: va de un cuerpo al otro."
    ctx["buy"].append(f"1 varilla de carbono Ø{D:g} mm × {2 * e:.0f} mm para la cola: va hundida en el estabilizador, de un cuerpo al otro")
    return {"x": float(x), "e": float(e), "d": D}


# ------------------------------------------------------------------------------------------------------------ textos
def shop(d):
    return ["Las dos hélices, una normal y otra inversa (si no encuentras la inversa, sirven dos iguales)",
            "1 cable en Y para llevar el gas a los dos variadores (quita el hilo rojo de UNO de los dos) y alargaderas de servo para cruzar el ala de un cuerpo al otro"]


def cable_step(wc, lab):
    if cable(wc):
        return f"{lab}: antes de cerrar, pasa por dentro los cables que cruzan de un cuerpo al otro (gas y timones) y los de los alerones, por el hueco que dejan las costillas; sácalos por la ventana «cables» que queda encima de cada cuerpo."
    return f"{lab}: {OUTSIDE}"


def join_steps(wc, lab, pz):
    """Unir los tramos y las dos mitades del ala, con los tubos enteros por dentro."""
    K = pz(*[f"id:key_{j}" for j in range(1, len(wc.tr))])
    T = of(wc)
    s = [f"{lab}: une los tramos de cada mitad donde el ala empieza a estrecharse. Ahí no hay llave, porque chocaría con el cuerpo: pega una costilla contra la otra y pon cinta por arriba y por abajo."
         + (f" En las otras uniones van sus llaves{K}." if K else "")]
    if wc.tip:
        s.append(f"{lab}: mete la lengüeta de la punta{pz('id:wing_tip')} entre las dos pieles, pégala y lija el canto.")
    if T:
        s.append(f"{lab}: {slide(wc)} Junta las dos por el centro.")
    s.append(f"{lab}: pega la llave central{pz('id:key_center')} por debajo y cinta por arriba y por abajo. Déjala secar sobre una mesa plana: el ala va recta de un cuerpo al otro.")
    return s


def seat_steps(ctx):
    """El ala sobre los dos cuerpos."""
    ty = ctx["twin"]
    return [f"Asienta el ala en los dos cuerpos, en el hueco de arriba de los laterales, y mete los cables. Mide entre centros: {2 * ty:.0f} mm, lo mismo en los morros que en las colas. Sujétala con gomas o pégala."]


def tail_steps(ctx, pz):
    b = (ctx.get("tail") or {}).get("bar")
    rod = f"mete la varilla de carbono Ø{b['d']:g} en su ranura, la de la cara de arriba; " if b else ""
    return [f"Cola{pz('htail')}: {rod}pega el estabilizador encima de los dos cuerpos, de uno al otro. Vuelve a medir: {2 * ctx['twin']:.0f} mm entre centros, y que quede paralelo al ala.",
            f"Derivas{pz('id:vtail')}: una de pie en cada cuerpo, con sus lengüetas en las ranuras, a 90° y paralelas entre ellas; escuadras{pz('id:tail_gusset')} en los ángulos."]


def fold_steps(G, S):
    """Los pasos del taller de doblado (foam_fold._stages), contados para dos cuerpos: se arman a la vez, uno al lado del otro."""
    ctx, wc = G["ctx"], G["W"]["wing"]
    ty, b = ctx["twin"], (ctx.get("tail") or {}).get("bar")
    lab = wc.label if wc.many else "Ala"
    more = any(p.group == "key" and "key_center" not in p.id and getattr(p, "wing", None) for p in G["parts"])
    i = 0
    while i < len(S):
        s = S[i]
        t = s["title"]
        if s.get("close"):
            s["text"] = s["text"].replace("Primero pasa por dentro el cable del servo hasta el centro del ala: con el ala cerrada ya no entra.", "Esta ala " + OUTSIDE if not cable(wc) else
                                          "Primero pasa por dentro los cables de los alerones y los que cruzan de un cuerpo al otro (gas y timones), por el hueco que dejan las costillas, y sácalos por las ventanas «cables»: con el ala cerrada ya no entran.")
        elif s.get("tram"):
            s["text"] = "Junta los tramos de cada mitad. Donde el ala empieza a estrecharse no hay llave, porque chocaría con el cuerpo: pega las dos costillas una contra otra y pon cinta por arriba y por abajo." + (" En las otras uniones, pega sus llaves por debajo." if more else "")
            s["two"] = True
        elif s.get("center"):
            if of(wc):
                S.insert(i, {"title": f"{lab}: mete los tubos", "text": slide(wc), "pick": None, "two": True, "whole": True})
                i += 1
            s["text"] += " Déjala secar sobre una mesa plana: el ala va recta de un cuerpo al otro."
        elif t.startswith("Primer lateral"):
            s["title"], s["text"] = "Primer lateral de cada cuerpo", "Ahora, dos cuerpos iguales: haz los dos a la vez, repitiendo cada paso en uno y en otro. " + s["text"]
        elif t.startswith("Segundo lateral"):
            s["title"] = "Segundo lateral de cada cuerpo"
        elif t == "Servos y varillas":
            s["text"] = "Con cada cuerpo aún abierto, mira que quepa todo. En el izquierdo van el servo del elevador y el de su timón de dirección; en el derecho, el del otro timón y el receptor. Cada uno lleva su variador y su batería. " + s["text"][s["text"].index("Pasa ahora"):] if "Pasa ahora" in s["text"] else s["text"]
        elif s.get("seat"):
            k = s["text"].find(" No la pegues")
            s["title"], s["text"] = f"{lab}: en su sitio, sobre los dos cuerpos", f"Asienta el ala en el hueco de arriba de los dos cuerpos y mete en cada uno sus cables. Mide entre centros: {2 * ty:.0f} mm, lo mismo en los morros que en las colas." + (s["text"][k:] if k >= 0 else "")
        elif t == "Estabilizador":
            s["text"] = (f"Mete la varilla Ø{b['d']:g} en su ranura, la de la cara de arriba. " if b else "") + f"Pégalo encima de los dos cuerpos, de uno al otro. Vuelve a medir: {2 * ty:.0f} mm entre centros."
        elif t == "Derivas":
            s["text"] = "Una de pie en cada cuerpo: mete sus lengüetas en las ranuras y pégalas a 90° con una escuadra, paralelas entre ellas."
        elif t in ("Carenado", "Cabina") and isinstance(s["text"], str):
            s["text"] += " Uno igual en cada cuerpo."
        elif s.get("last"):
            s["text"] = "Monta un motor en cada morro, con su variador y su batería en el mismo cuerpo, y lleva el gas a los dos con el cable en Y. Las dos hélices giran en sentidos contrarios. Conecta los servos con sus varillas y pega los cuernos (las palanquitas de los mandos). El avión debe quedar horizontal apoyado en la marca «CG»."
        i += 1
