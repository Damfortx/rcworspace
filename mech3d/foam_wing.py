"""Alas de FOAMBOARD con el perfil de verdad y menos peso (docs/avion/specs/foam_wings_spec.md; contrato en interfaz_wings.md).

El ala de siempre (`ft_fold`) lleva casi dos capas enteras de plancha y el extradós baja en línea recta desde el larguero. Aquí la piel sigue
el perfil elegido hasta atrás, sin el papel de dentro (≈ 35 % menos de peso por capa y así curva), con una tira que da el borde de ataque
redondo, un alma fina de pie y, sólo donde hace falta, varillas Ø3 metidas en la espuma.

Quién hace qué: `section` da la sección construida de una estación (las mismas claves que foamboard.fold_section, y más); `tramo_fold` y
`tramo_plate` sacan las piezas planas; `strength` comprueba flexión y torsión; `advise` compara técnicas y recomienda. `method` del ala sigue
siendo la FAMILIA que entienden los demás módulos («ft_fold» = pieles, «kfm2» = placas); la técnica va en `tech`.

De dónde sale cada idea (consultado el 22-12-2026):
- Quitar el papel de una cara y rodar la plancha en el canto de la mesa para curvarla: flitetest.com/articles/how-to-build-anything-with-foam-board,
  flitetest.com/articles/curved-fuselage-panels-from-foam-poster-board (también aligera).
- Lijar en cuña por dentro el borde de atrás, larguero al 30 %: flitetest.com/articles/bending-better-depron-airfoils.
- Alas simétricas con dos caras, y varillas junto al larguero en la cara de arriba «para resistir la compresión»:
  flitetest.com/articles/designing-smooth-symmetrical-airfoil-wings.
- Radio mínimo: modelaviation.com/node/2264 (plancha de ~6 mm: ir bajando hasta tubos de 2 pulgadas de radio ≈ 8 grosores).
- Papel: SCT de un kraftliner de 135–165 µm, 2,1–2,6 kN/m a lo ancho (ficha de SCA); el del foamboard es peor: se toma 1,8 [estimado].
"""
import copy, hashlib, json, math, threading
from collections import OrderedDict

import numpy as np

from mech3d import aircraft as ac, foam_twin as ft, foamboard as fb

Part = fb.Part
ROD = 3.0
R_SOFT = 8.0            # radio (en grosores) que la plancha sin papel dentro toma sin ayuda; por debajo, cortes de alivio
R_HARD = 4.0            # por debajo no se curva: lo hace la tira del borde de ataque
FEATHER = 0.8           # mm de espuma que le quedan al canto afilado del extradós
LIP = 4.0               # mm de su orilla de atrás que se alisan con lija una vez pegada (vista 3D)
TE_MIN = 1.5            # mm del borde de fuga lijado (algo menos en cuerdas pequeñas: te_min)

TECHS = OrderedDict([
    ("skin", {"name": "Piel ligera", "family": "ft_fold", "level": 2, "short": "Una lámina doblada que sigue tu perfil hasta atrás, sin el papel de dentro."}),
    ("shells", {"name": "Dos conchas", "family": "ft_fold", "level": 3, "short": "La cara de arriba y la de abajo van aparte y se juntan delante: las dos curvas salen iguales."}),
    ("reflex", {"name": "Reflex", "family": "ft_fold", "level": 3, "short": "Como la piel ligera, con la parte de atrás levantada lo que pide el perfil."}),
    ("solid", {"name": "Maciza lijada", "family": "kfm2", "level": 2, "short": "Dos capas pegadas y lijadas con la forma del perfil: para alas pequeñas o finas."}),
    ("kfm", {"name": "KFm ligera", "family": "kfm2", "level": 1, "short": "Placas en escalón, sin papel entre capas: la más fácil, pero no copia tu perfil. El escalón de arriba es a propósito: así es este perfil. El mando es la misma placa de abajo."}),
])
OLD = {"ft_fold": "Ala plegada (la de antes)", "kfm2": "KFm-2 (la de antes)", "flat": "Placa plana"}
FOLD = ("skin", "shells", "reflex")


def te_min(c):
    return min(TE_MIN, max(0.8, 0.012 * c))


def tech_name(m):
    return TECHS[m]["name"] if m in TECHS else OLD.get(m, m)


# ------------------------------------------------------------------------------------------------------------ opciones
def params(F, out):
    """Campos nuevos de `foam` (sólo si el diseño pide una técnica nueva: los demás diseños no cambian nada)."""
    per = {k: v for k, v in (F.get("wing_methods") or {}).items() if k in ac.WING_KINDS and (v == "auto" or v in TECHS or v in OLD)} \
        if isinstance(F.get("wing_methods"), dict) else {}
    m = F.get("wing_method")
    if not (m == "auto" or m in TECHS or any(v == "auto" or v in TECHS for v in per.values())):
        return out
    o = F.get("wing_opts") if isinstance(F.get("wing_opts"), dict) else {}
    out["wing_tech"] = m if m == "auto" or m in TECHS else out["wing_method"]
    out["wing_methods"] = per
    out["wing_opts"] = {"peel": bool(o.get("peel", True)) and out["paper"], "windows": o.get("windows") if isinstance(o.get("windows"), bool) else None}
    return out


def tech_for(d, foam, kind, surf):
    """Técnica de un ala: la que eligió el usuario o la recomendada."""
    m = (foam.get("wing_methods") or {}).get(kind) or foam.get("wing_tech")
    return recommend(d, foam, kind, surf)[0] if m == "auto" else m


# ------------------------------------------------------------------------------------------------------------ el perfil
def classify(af):
    """Qué clase de perfil es, por su forma (no por su nombre). af = {'xs','zu','zl'} en fracciones de cuerda."""
    x, zu, zl = (np.asarray(af[k], float) for k in ("xs", "zu", "zl"))
    g = np.linspace(0.0, 1.0, 401)
    zu, zl = np.interp(g, x, zu), np.interp(g, x, zl)
    th, m = zu - zl, 0.5 * (zu + zl)
    T, cam = float(th.max()), float(m[np.argmax(np.abs(m))])
    # intradós: respecto de su recta de apoyo (la mesa), del 30 % al 97 %
    k = (g >= 0.30) & (g <= 0.97)
    P = np.c_[g[k], zl[k]]
    a = np.polyfit(P[:, 0], P[:, 1], 1)
    dev = P[:, 1] - np.polyval(a, P[:, 0])
    i0, i1 = np.argmax(g >= 0.12), np.argmax(g >= 0.98)
    chord = zl[i0] + (zl[i1] - zl[i0]) * (g - g[i0]) / (g[i1] - g[i0])
    hollow = float((zl - chord)[i0:i1].max())
    # reflex: la línea media acaba subiendo (pendiente de atrás mayor que la cuerda de su cola)
    s_te = float(np.polyfit(g[g > 0.9], m[g > 0.9], 1)[0])
    s_mid = float(np.polyfit(g[(g > 0.6) & (g < 0.8)], m[(g > 0.6) & (g < 0.8)], 1)[0])
    j = (g > 0) & (g < 0.03)
    r_le = float(np.median(th[j] ** 2 / (8 * g[j])))
    if abs(cam) < 0.004:
        c = "symmetric"
    elif s_te - s_mid > 0.012 and cam < 0.03:
        c = "reflex"
    elif hollow > 0.012:
        c = "hollow"
    elif float(np.abs(dev).max()) < 0.0012 and abs(a[0]) < 0.045:
        c = "flat"
    else:
        c = "semi"
    names = {"symmetric": "simétrico (igual por arriba y por abajo)", "reflex": "con la cola levantada (reflex)", "hollow": "hueco por debajo",
             "flat": "de fondo plano", "semi": "curvo por las dos caras"}
    return {"class": c, "label": names[c], "thick_pct": round(100 * T, 2), "thick_x": round(float(g[np.argmax(th)]), 3), "camber_pct": round(100 * cam, 2) + 0.0,
            "hollow_pct": round(100 * max(hollow, 0.0), 2), "le_radius_pct": round(100 * r_le, 2), "thin": T < 0.08, "thick": T > 0.13}


def recommend(d, foam, kind, surf):
    """→ (técnica, porqué en una frase). Sólo mira la forma del perfil, la cuerda, el grosor de la plancha y la carga."""
    t = foam["thickness"]
    k = classify(surf.afr)
    xs, zu, zl = surf.af(0.0)
    T = float((zu - zl).max())
    if _too_thin(surf, t):
        return "solid", f"En la raíz tu ala mide {T * surf.chord(0.0):.0f} mm de grueso: no caben dos pieles, así que dos capas lijadas con la forma."
    if k["class"] == "reflex":
        return "reflex", "Tu perfil levanta la cola (así vuela sin timón): la piel sigue esa curva con unos calzos al pegar."
    if k["class"] == "symmetric":
        return "shells", "Tu perfil es igual por arriba y por abajo: dos conchas iguales."
    lo, hi = sorted(v - 2 * fb.MARGIN for v in foam["sheet"])
    n = lambda w: math.ceil(surf.L / hi) if w <= lo else math.ceil(surf.L / lo) if w <= hi else 99      # trozos por semiala según el ancho de la pieza
    c = max(surf.chord(v) for v in (0.0, 0.5, 1.0))
    if n(2.03 * c) > n(1.06 * c):
        return "shells", f"Tu cuerda es grande ({c / 10:.0f} cm) y la lámina entera no cabe bien en la plancha: dos conchas, una por cara."
    if k["class"] == "flat":
        return "skin", "Tu perfil tiene el fondo plano: piel ligera, que se arma sobre la mesa."
    if k["class"] == "hollow":
        return "skin", "Tu perfil es hueco por debajo: la piel ligera sigue también esa curva y detrás queda una sola capa."
    return "skin", "Tu perfil es un poco curvo por debajo: piel ligera, y las costillas le dan las dos curvas."


# ------------------------------------------------------------------------------------------------------------ sección construida
def _hinge_x(wc, y):
    """Bisagra (mm) del mando que hay en la estación y; None si ahí el ala es fija."""
    q = [wc.hinge_at(c, y) for c in wc.ctrls if c["sa"] - 1e-6 <= y <= c["sb"] + 1e-6]
    return min(q) * wc.chord(y) if q else None


def _raw(wc, y):
    """Contorno de fuera de la piel en la estación y (en la dirección del vuelo), sin contar los mandos. Con caché."""
    D = wc.__dict__.setdefault("_fw_raw", {})
    k = round(float(y), 3)
    if k in D:
        return D[k]
    t, c = wc.t, wc.chord(y)
    g = np.unique(np.r_[ac.cosine_grid(321) * c, t, min(2 * t, 0.3 * c)])
    a, zu, zl = wc.af(y)
    zu, zl = np.interp(g, a, zu), np.interp(g, a, zl)
    T = zu - zl
    im = int(np.argmax(T))
    need = 2 * t                                             # dos capas
    miss = max(0.0, need - T[im])
    pad = min(miss, 0.01 * c)                                # hasta un 0,5 % de cuerda por cada cara se engorda; el resto se rebaja la espuma
    need = T[im] + pad if miss else need
    # tira del borde de ataque: una capa de fondo; dos si con una el perfil quedaría muy gordo ahí
    grow = lambda x: max(0.0, need - float(np.interp(x, g, T))) / 2
    nl = _nose_layers(wc)
    xn = nl * t
    e = np.maximum(need - T, 0.0) / 2
    e[g > g[im]] = 0.0
    f = g < xn
    e[f] = grow(xn) * np.sqrt(np.maximum(g[f], 0) / xn)
    if miss:                                                 # perfil más fino que dos capas: engorda por igual hasta que la cola afina sola
        q = g > g[im]
        e[q] = pad / 2 * np.clip(1 - (g[q] - g[im]) / max(0.45 * c, 1), 0, 1)
    up, lo = zu + e, zl - e
    B = up - lo
    def cross(h):                                            # primera x, detrás del grosor máximo, donde el ala mide h
        q = np.where((g > g[im]) & (B <= h))[0]
        if not len(q):
            return c
        j = q[0]
        return float(g[j - 1] + (g[j] - g[j - 1]) * min(max((B[j - 1] - h) / max(B[j - 1] - B[j], 1e-9), 0.0), 1.0))
    xf = cross(t + FEATHER)                                  # donde el extradós acaba en canto afilado
    xf = min(xf, c - 2.0)
    tl = np.where(g <= xf, np.minimum(t, B), np.minimum(t, np.maximum(B, te_min(c))))
    tu = np.where(g < xn, 0.0, np.clip(B - t, FEATHER, t))
    tl = np.where(g < xn, 0.0, tl)
    xw = min(cross(2 * t - 0.05), xf)                        # donde empieza la cuña de dentro
    if miss > pad:
        xw = min(xw, float(g[im]))
    r = D[k] = {"y": y, "c": c, "g": g, "zu": zu, "zl_raw": zl, "up": up, "zl": lo, "tu": tu, "tl": tl, "xn": xn, "nl": nl, "xf": xf, "xw": min(xw, xf), "thin": miss > pad}
    return r


def _nose_layers(wc):
    """Capas de la tira del borde de ataque: una, o dos si con una el perfil quedaría gordo ahí. Igual en todo el ala (se mide a 2/3 de la semiala)."""
    if "_fw_nl" not in wc.__dict__:
        y, t = 0.66 * wc.L, wc.t
        c = wc.chord(y)
        g, zu, zl = wc.af(y)
        T = zu - zl
        wc._fw_nl = 1 if (min(2 * t, float(T.max())) - float(np.interp(t, g, T))) / 2 <= 0.009 * c or 2 * t > 0.17 * c else 2
    return wc._fw_nl


def _ctl_info(wc, c):
    """Lo que se decide UNA vez por mando entero: ¿va cerrado en cuña?, y a qué distancia de la bisagra empieza su cara de abajo en cada extremo."""
    D = wc.__dict__.setdefault("_fw_ctl", {})
    k = (id(c), round(c["sa"], 3), round(c["sb"], 3), c["hinge"])
    if k not in D:
        Y = np.linspace(c["sa"], c["sb"], 13)
        xh = np.array([wc.hinge_at(c, y) * wc.chord(y) for y in Y])
        xf = np.array([_raw(wc, y)["xf"] for y in Y])
        wide = float((xf - xh).max()) >= 1.5
        h = np.array([float(np.interp(x, _raw(wc, y)["g"], _raw(wc, y)["up"] - _raw(wc, y)["zl"])) for x, y in zip(xh, Y)])
        X = np.array([wc.xle(y) for y in Y]) + xh            # la bisagra en flecha: el aire se mide atravesado a ella
        cosH = np.gradient(Y) / np.hypot(np.gradient(Y), np.gradient(X))
        need = np.maximum(0.5 * h + 0.5, (0.47 * h + 0.3) / cosH)
        up = lambda v: math.ceil(2 * v - 1e-6) / 2
        d = [up(need[0]), up(need[-1])]
        f = np.linspace(0, 1, 13)
        more = up(max(0.0, float((need - (d[0] + (d[1] - d[0]) * f)).max()) - 0.25))      # (un quiebro a mitad de mando)
        sin = float(np.sqrt(np.maximum(1 - cosH ** 2, 0)).max())
        D[k] = {"c": c, "wide": wide, "d": (d[0] + more, d[1] + more), "side": max(1.5, round((0.42 * float(h.max()) + 0.1 * float((np.array([wc.x_be(y) for y in Y]) - xh).max())) * sin + 0.8, 1))}
    return D[k]


def ctl(wc, y, c=None):
    """El mando que hay en la estación y, si sigue la forma del ala en una cuña cerrada: su cara de arriba es la del ala, con la bisagra en el papel de
    fuera, y su cara de abajo, un rectángulo aparte. → {c, xh bisagra, xt final de la cara de arriba, xl frente de la de abajo, xb final, h alto en la
    bisagra, gap hueco entre las dos caras en xl, side aire en los extremos}. None si ahí no hay mando, si el ala no es de pieles o si el mando es tan fino que
    la cara de abajo sola ya tiene la forma. Todo lo demás (sección, piezas, 3D, corte, doblado, radio) pregunta aquí."""
    if not wc.tech or wc.method != "ft_fold":
        return None
    if c is None:
        L = [q for q in wc.ctrls if q["sa"] - 1e-6 <= y <= q["sb"] + 1e-6]
        c = min(L, key=lambda q: wc.hinge_at(q, y)) if L else None
    if c is None:
        return None
    I = _ctl_info(wc, c)
    if not I["wide"]:
        return None
    r, xb = _raw(wc, y), wc.x_be(y)
    xh = wc.hinge_at(c, y) * wc.chord(y)
    f = min(max((y - c["sa"]) / max(c["sb"] - c["sa"], 1e-6), 0.0), 1.0)
    xl = xh + I["d"][0] + (I["d"][1] - I["d"][0]) * f
    return {"c": c, "xh": xh, "xt": max(min(max(r["xf"], xh + 10.0), xb - 3.0), min(xh + 2.0, xb)), "xl": xl, "xb": xb,
            "h": float(np.interp(xh, r["g"], r["up"] - r["zl"])), "gap": gap(wc, y, xl), "side": I["side"]}


def x_fix(wc, y):
    """Final del ala fija por arriba: en los mandos, junto a la bisagra (ahí va el larguerillo); si no, donde el extradós queda afilado."""
    r = _raw(wc, y)
    xh = _hinge_x(wc, y)
    x = r["xf"] if xh is None else min(r["xf"], xh - (0.5 if ctl(wc, y) else 1.5))
    return min(x, wc.x_be(y))


def x_top_end(wc, y):
    """Final de la cara de arriba: con un mando en cuña sigue detrás de la bisagra (el mando sale de ella); si no, lo mismo que el ala fija."""
    q = ctl(wc, y)
    return q["xt"] if q else x_fix(wc, y)


def _up(wc, y):
    """Cara de arriba por fuera, en la malla de `_raw`: en un mando en cuña, hasta su final, va siempre una pizca (FEATHER) por encima de la de abajo."""
    r, q = _raw(wc, y), ctl(wc, y)
    if q is None or q["xt"] <= r["xf"]:
        return r["up"]
    return np.where((r["g"] > r["xf"]) & (r["g"] <= q["xt"] + 0.5), np.maximum(r["up"], r["zl"] + r["tl"] + FEATHER), r["up"])


def bevel_in(wc, y):
    """Cara de dentro de la de arriba en un mando en cuña, con la V de 45° de la bisagra: f(x) para x ≥ xh."""
    r, q = _raw(wc, y), ctl(wc, y)
    k, up = r["g"] >= r["xn"], _up(wc, y)
    return lambda x: np.interp(x, r["g"], up) - np.minimum(np.interp(x, r["g"][k], r["tu"][k]), np.maximum(np.asarray(x, float) - q["xh"], 0.0))


def section(wc, y, cosL=1.0):
    """Lo que devuelve foamboard.fold_section, para la piel nueva: mismas claves (g, zl, up, s_low, s_up, x_be, x_te…) más tu/tl (espuma de cada
    cara), xn (fondo de la tira del borde de ataque), xf (canto afilado), xw (donde empieza la cuña). La longitud que manda es la del papel de
    FUERA: es el que no se estira ni se encoge (la espuma de dentro se aplasta). En un mando en cuña la lámina de abajo acaba en la bisagra (x_be) y la de
    arriba sigue hasta el final del mando (x_te)."""
    r, q = _raw(wc, y), ctl(wc, y)
    g, up, lo = r["g"], _up(wc, y), r["zl"]
    x_be, x_te = q["xh"] - 0.5 if q else wc.x_be(y), x_top_end(wc, y)
    X = g * cosL
    m0 = 0.5 * (up[0] + lo[0])
    arc = lambda z: abs(z[0] - m0) + np.r_[0.0, np.cumsum(np.hypot(np.diff(X), np.diff(z)))] - wc.t        # (foamboard suma un grosor en _v_low y _v_up)
    s_low, s_up = arc(lo), arc(up)
    low_len, up_len = wc.t + float(np.interp(x_be, g, s_low)), wc.t + float(np.interp(x_te, g, s_up))
    return dict(r, up=up, s_low=s_low, s_up=s_up, x_be=x_be, x_te=x_te, low_len=low_len, up_len=up_len, total=low_len + up_len, tf=wc.t, tech=wc.tech, xh=q["xh"] if q else None)


def face(wc, y, x, side):
    """Altura de la cara de fuera (+1 arriba, −1 abajo) de lo construido, en mm sobre la cuerda. (La ranura de abajo de un mando en cuña no se descuenta.)"""
    r = _raw(wc, y)
    if side < 0:
        return np.interp(x, r["g"], r["zl"])
    lo = np.interp(x, r["g"], r["zl"]) + np.interp(x, r["g"], np.where(r["g"] < r["xn"], wc.t, r["tl"]))
    return np.where(np.asarray(x) <= x_top_end(wc, y), np.interp(x, r["g"], _up(wc, y)), lo)


def gap(wc, y, x):
    """Hueco (mm) entre las dos pieles en x."""
    r = _raw(wc, y)
    return float(np.interp(x, r["g"], r["up"] - r["tu"]) - np.interp(x, r["g"], r["zl"] + r["tl"]))


def webs(wc, y, y0, y1):
    """Eje (mm desde el borde de ataque) del alma. (Probado con dos almas: 4–7 g más por +0,5 g de resistencia; no compensa. Con la nariz
    cerrada y una sola ya es un cajón.)"""
    return [wc.spar_x(y, y0, y1)]


def windows_on(wc):
    """¿Ventanas de aligerar en la cara de abajo? Si no lo dice el usuario, sólo en alas grandes, donde ahorran de verdad."""
    w = wc.foam["wing_opts"]["windows"]
    if w is not None:
        return w
    return wc.foam["paper"] and wc.chord(0.0) >= 200.0 and _t_root(wc.S) >= 4.4 * wc.t


# ------------------------------------------------------------------------------------------------------------ resistencia (estimada)
# Papel de la plancha, por gramaje: rigidez 5 MN·m/kg, tracción 35 y compresión 13 kN·m/kg (kraftliner: SCT ≈ 15 a lo ancho y ≈ 27 a lo largo; el
# estucado del foamboard es más flojo) [estimado]. Brocheta de bambú: E 12 GPa, 45 MPa a compresión; varilla de carbono pultrusionada: E 120 GPa,
# 600 MPa [valores bajos de catálogo, estimado]. Espuma: cortante 0,2 MPa (poliestireno de ~30 kg/m³) [estimado].
RODS = {"bamboo": {"name": "brocheta de bambú", "E": 12e3, "sc": 45.0, "g_m": 5.0}, "carbon": {"name": "varilla de carbono", "E": 120e3, "sc": 600.0, "g_m": 11.3}}
TAU = 0.2


def paper_gsm(foam):
    m = fb.MATERIALS.get(foam.get("material"))
    p = m["paper"] if m and not foam.get("density") else 0.7 * fb.areal_density(foam) if foam["paper"] else 0.0
    return 100 * p / 2                                       # g/m² de UNA cara


def face_g(foam):
    """g/dm² que se ahorran al quitar el papel de una cara."""
    return paper_gsm(foam) / 100


def g_limit(d):
    """g de cálculo: 6, y 10 si es acrobático (ala simétrica que no sea un delta)."""
    try:
        a = classify(ac.get_airfoil(d["wing"]["airfoil"]))["class"]
    except Exception:
        a = ""
    return 10.0 if a == "symmetric" and d["wing"].get("shape") != "delta" else 6.0


def _loads(d, wc, area_total):
    """Cortante (N) y momento flector (N·mm) por estación a los g de cálculo; el reparto sigue la cuerda (del lado seguro: no se descuenta el peso del ala)."""
    y = np.linspace(0, wc.S.L, 121)
    c = np.array([wc.S.chord(v / wc.S.L) for v in y])
    W = max(d["mass"]["target_g"], 100.0) / 1000 * 9.81 * g_limit(d)
    S = 2 * float(np.trapezoid(c, y))
    q = W * c / area_total
    V = np.r_[np.cumsum((0.5 * (q[1:] + q[:-1]) * np.diff(y))[::-1])[::-1], 0.0]
    M = np.r_[np.cumsum((0.5 * (V[1:] + V[:-1]) * np.diff(y))[::-1])[::-1], 0.0]
    V, M = ft.loads(d, y, V, M, W)
    return y, V, M, S, W


def _fibers(wc, y, rods=None):
    """[(altura, rigidez EA en N, deformación máxima a compresión, ídem a tracción)] de la sección, de lo que trabaja a lo largo."""
    f, t, c = wc.foam, wc.t, wc.chord(y)
    gs = paper_gsm(f) / 1000                                 # kg/m²
    K, ec, et = 5.0e3 * gs, 13.0 / 5000, 35.0 / 5000         # N/mm de ancho por unidad de deformación
    out = []
    if not f["paper"]:                                       # Depron: la propia espuma (E ≈ 8 MPa, 0,3 MPa) y la cinta
        K, ec, et = 8.0 * t, 0.03, 0.03

    def strip(x0, x1, z, k=1.0, n=12):
        x = np.linspace(x0, x1, n + 1)
        x = 0.5 * (x[1:] + x[:-1])
        for v in x:
            out.append((float(z(v)), K * k * (x1 - x0) / n, ec, et))
    x0, x1 = 0.03 * c, 0.75 * c
    if wc.method == "ft_fold":
        s = _raw(wc, y) if getattr(wc, "tech", None) else fb.fold_section(wc, y)
        U, Z = (lambda v: np.interp(v, s["g"], s["up"])), (lambda v: np.interp(v, s["g"], s["zl"]))
        y0, y1 = _tr_of(wc, y)
        if getattr(wc, "tech", None):
            X = webs(wc, y, y0, y1)
            E_ = [s["xn"]] + X + [min(s["xw"], x1)]
            for a, b in zip(E_[:-1], E_[1:]):                # entre apoyos sólo trabaja a compresión un ancho que no se abolla (D ≈ 320 N·mm con una cara de papel)
                if b > a:
                    w = min(b - a, 84.0 if wc.foam["wing_opts"]["peel"] else 400.0)
                    strip(a, b, U, w / (b - a))
                    strip(a, b, Z, w / (b - a) * (0.4 if a == X[-1] and windows_on(wc) else 1.0))
            if wc.foam["paper"]:                             # almas: dos papeles de pie
                for x in X:
                    h = gap(wc, y, x)
                    if h > 3:
                        for u in np.linspace(0.1, 0.9, 5):
                            out.append((float(Z(x)) + t + u * h, 2 * K * h / 5, ec, et))
            for kind, x, sg in rods or ():
                R = RODS[kind]
                A = math.pi * ROD ** 2 / 4
                out.append((float(U(x)) - ROD / 2 - 0.4 if sg > 0 else float(Z(x)) + ROD / 2 + 0.4, R["E"] * A, R["sc"] / R["E"], 2 * R["sc"] / R["E"]))
        else:
            xt = min(x1, s["x_te"])
            for dz in (0.0, t):
                strip(x0, xt, lambda v: U(v) - dz)
                strip(x0, x1, lambda v: Z(v) + dz)
            w, h = fb.spar_box_dims(wc, s, wc.spar_pos)
            if h > 0 and f["spar"] == "foam_box":
                xs = wc.spar_pos * c
                for dz in (0.0, t):
                    strip(xs - w / 2, xs + w / 2, lambda v: Z(xs) + t + h - dz, n=2)
                for u in np.linspace(0.1, 0.9, 5):
                    out.append((float(Z(xs)) + t + u * h, 4 * K * h / 5, ec, et))
    else:
        lay = [(0.0, 1.0)] + ([(1.0, step_at(wc, y))] if wc.method == "kfm2" else [])
        if f["spar"] == "foam_box" and getattr(wc, "tech", None) != "solid":
            lay.append((len(lay), dbl_at(wc)))
        n = len(lay)
        for i, (_, fr) in enumerate(lay):
            for j in (0, 1):
                inner = getattr(wc, "tech", None) and f["wing_opts"]["peel"] and (i < n - 1 and j == 1 or i > 0 and j == 0)
                if not inner and wc.tech != "solid":
                    strip(0.0, fr * c, lambda v: (i + j) * t)
        if wc.tech == "solid":                               # papel de fuera sólo donde casi no se lija; y las varillas
            xx = np.linspace(0, c, 81)
            u, l_ = plate_face(wc, y, xx)
            good = xx[u - l_ >= 2 * t - 0.8]
            if len(good) > 2 and f["paper"]:
                strip(good[0], good[-1], lambda v: np.interp(v, xx, u), 0.9)
                strip(good[0], good[-1], lambda v: np.interp(v, xx, l_), 0.9)
            k0 = 8.0 * t * c * 0.6 / 6                       # la espuma maciza (E ≈ 8 MPa)
            for v in np.linspace(-0.4, 0.4, 6):
                out.append((float(np.interp(0.35 * c, xx, 0.5 * (u + l_))) + v * float((u - l_).max()), 2 * k0, 0.02, 0.02))
            for kind, x, sg in rods or ():
                R, A = RODS[kind], math.pi * ROD ** 2 / 4
                out.append((float(np.interp(x, xx, u)) - 2.0 if sg > 0 else float(np.interp(x, xx, l_)) + 2.0, R["E"] * A, R["sc"] / R["E"], 2 * R["sc"] / R["E"]))
    return np.array(out + ft.fibers(wc, y))


def _hold(wc, y, rods=None):
    """(momento que aguanta la sección, rigidez), contando los tubos de un ala de dos cuerpos."""
    M, EI = _capacity(_fibers(wc, y, rods), bool(rods))
    return max(M, ft.alone(wc, y)) if ft.of(wc) else M, EI


def _capacity(F, rods_on):
    """Momento (N·mm) que aguanta: hasta que se arruga la fibra más apretada; o sólo las varillas, si aguantan más."""
    z, K, ec, et = F.T
    zn = float((z * K).sum() / K.sum())
    EI = float((K * (z - zn) ** 2).sum())
    e = z - zn
    k = np.min(np.r_[np.where(e > 1e-6, ec / np.maximum(e, 1e-6), 1e9), np.where(e < -1e-6, et / np.maximum(-e, 1e-6), 1e9)])      # arriba comprime
    M = EI * k
    if rods_on:
        r = K > 5e4
        if r.sum() >= 2:
            zr = z[r]
            up, lo = zr > zr.mean() + 1.0, zr < zr.mean() - 1.0
            M = M if not (up.any() and lo.any()) else max(M, min((K[r] * ec[r])[up].sum(), (K[r] * et[r])[lo].sum()) * float(zr[up].mean() - zr[lo].mean()))
    return M, EI


def strength(d, wc, area_total, rods=None, y_rod=0.0):
    """Flexión y torsión a los g de cálculo. rods = [(tipo, dx, cara)] con dx respecto del alma y cara +1 arriba, −1 abajo. → dict con el margen y dónde manda."""
    y, V, M, S, W = _loads(d, wc, area_total)
    Y, root = np.linspace(4.0, 0.8 * wc.L, 9), 4.0
    if ft.of(wc):                                            # (dos cuerpos: donde más se dobla es encima de cada uno)
        root = ft.y(d)
        Y = np.unique(np.r_[Y, root])
    worst, at, cap0, need0 = 1e9, 0.0, 0.0, 0.0
    ei = []
    for v in Y:
        rr = [(k, wc.spar_x(v, *_tr_of(wc, v)) + dx, sg) for k, dx, sg in rods or ()] if v < y_rod else None
        cap, EI = _hold(wc, v, rr)
        need = max(float(np.interp(v, y, M)), 1.0)
        ei.append((v, need, EI))
        if v == root:
            cap0, need0 = cap, need
        if cap / need < worst:
            worst, at = cap / need, v
    # torsión: momento de cabeceo del perfil a la velocidad de esos g con CL 1,1
    from mech3d import aircraft_fw as fw
    try:
        cm = abs(float(fw.aero(wc.w["airfoil"])["cm"]))
    except Exception:
        cm = 0.08
    cm = max(cm, 0.03) + 0.05                                # y algo de los alerones
    qd = W / (area_total / 1e6) / 1.1                        # Pa
    c = np.array([wc.chord(v) for v in Y])
    if wc.method == "ft_fold":
        A = np.array([0.66 * ci * float((lambda s: (s["up"] - s["zl"]).max())(_raw(wc, v) if getattr(wc, "tech", None) else fb.fold_section(wc, v))) for ci, v in zip(c, Y)])
    else:
        A = c * wc.t
    Gt = 0.3 * 5.0e3 * paper_gsm(wc.foam) / 1000 if wc.foam["paper"] else 3.0 * wc.t       # N/mm
    mt = cm * qd * 1e-6 * c ** 2                             # N·mm por mm
    Tq = np.array([np.trapezoid(mt[i:], Y[i:]) if i < len(Y) - 1 else 0.0 for i in range(len(Y))])
    GJ = 4 * A ** 2 * Gt / (2.1 * c)
    twist = math.degrees(float(np.trapezoid(Tq / GJ, Y)))
    # flecha de la punta (viga)
    v, need, EI = np.array(ei).T
    k = need / EI
    th = np.r_[0.0, np.cumsum(0.5 * (k[1:] + k[:-1]) * np.diff(v))]
    tip = float(np.trapezoid(th, v)) + th[-1] * 0.2 * wc.L
    # cortante entre la piel y lo de dentro
    h = max(float(wc.thickness_mm(4.0)) - 2 * wc.t * 0.2, 3.0)
    q = float(np.abs(V).max()) / h
    wid = 30.0 if wc.method == "ft_fold" else 0.3 * wc.chord(4.0)
    return {"g": g_limit(d), "bend": round(worst, 2), "at_mm": round(float(at)), "g_max": round(worst * g_limit(d), 1), "ok": bool(worst >= 1.0 and twist < 4.0 and q < TAU * wid),
            "moment_Nm": round(need0 / 1000, 2), "holds_Nm": round(cap0 / 1000, 2), "tip_mm": round(tip), "twist_deg": round(twist, 1), "shear": round(TAU * wid / max(q, 1e-6), 1)}


def step_at(wc, y):
    """Fracción de cuerda donde acaba la segunda capa de un ala de placas."""
    if getattr(wc, "tech", None) == "solid":
        a, b = _tr_of(wc, y)
        ym = 0.5 * (a + b)
        r = _raw(wc, ym)
        xh = min((wc.hinge_at(c, ym) for c in wc.ctrls), default=1.0)
        return max(0.35, min(0.92 if r["thin"] else r["xf"] / r["c"], xh - 0.03))
    a, b = _tr_of(wc, y)
    return min(0.5, (wc.hinge(0.5 * (a + b)) - 0.08) if wc.ctrl["on"] else 0.5)


def dbl_at(wc):
    return 0.3 if wc.method == "kfm2" else min(wc.spar_pos + 0.12, 0.45)


def _tr_of(wc, y):
    return next(((a, b) for a, b, *_ in wc.__dict__.get("_fwtr") or getattr(wc, "tr", []) if a - 1e-6 <= y <= b + 1e-6), (0.0, wc.L))


def size_rods(d, wc, area_total):
    """Las varillas Ø3 más ligeras con las que el ala llega a los g de cálculo (ninguna si la piel sola aguanta), pegadas junto al alma, y hasta dónde.
    Primero sólo arriba: el papel aguanta casi el triple estirado que apretado. → ([(tipo, dx, cara)], hasta qué estación, resistencia)"""
    a = wc.t / 2 + ROD / 2 + 1.5 if wc.method == "ft_fold" else ROD + 1.0
    sets = [[(-a, 1)], [(-a, 1), (-a, -1)], [(-a, 1), (a, 1)], [(-a, 1), (a, 1), (-a, -1)], [(-a, 1), (a, 1), (-a, -1), (a, -1)]]
    want = wc.__dict__.get("spar_want", "foam_box") if not ft.of(wc) else "foam_box"      # (con tubos, varillas sólo si aun así hacen falta)
    kinds = {"carbon": ("carbon",), "skewer": ("bamboo",)}.get(want, ("bamboo", "carbon"))
    st = strength(d, wc, area_total)
    if st["bend"] >= 1.02 and want == "foam_box":
        return [], 0.0, st
    # hasta dónde hace falta: la última estación donde la piel sola no llega, y 60 mm más
    y, V, M, S, W = _loads(d, wc, area_total)
    ye = 0.0
    for v in np.linspace(4.0, 0.95 * wc.L, 24):
        if _hold(wc, v)[0] < float(np.interp(v, y, M)):
            ye = v
    end = min(max(ye + 60.0, 0.3 * wc.L), wc.L - 12.0)
    best = None
    for kind, X in sorted(((k, X) for k in kinds for X in sets), key=lambda q: RODS[q[0]]["g_m"] * len(q[1]) + (4.0 if q[0] == "carbon" else 0.0)):
        r = [(kind, dx, sg) for dx, sg in X]
        st = strength(d, wc, area_total, r, end)
        if best is None or st["bend"] > best[2]["bend"]:
            best = (r, end, st)
        if st["bend"] >= 1.02:
            return r, end, st
    return best


# ------------------------------------------------------------------------------------------------------------ fidelidad
def _dist(P, Q):
    return ac._seg_dist(np.asarray(P, float), Q[:-1], Q[1:])


def built_outline(wc, y):
    """Contorno construido cerrado por el borde de ataque: del borde de fuga por arriba al de ataque y por abajo atrás (x, z), y las x de la ranura (ver slot_side)."""
    r = _raw(wc, y) if wc.method == "ft_fold" and getattr(wc, "tech", None) else None
    c = wc.chord(y)
    x = np.unique(np.r_[ac.cosine_grid(241) * c, [0.0]])
    slot = None
    if r is not None:
        q, xh = ctl(wc, y), _hinge_x(wc, y)
        if xh is not None:
            slot = (xh - 0.5, q["xl"]) if q else (xh - 1.5, xh)
        up, lo = face(wc, y, x, 1), face(wc, y, x, -1)
        up[0] = lo[0] = 0.5 * (r["up"][0] + r["zl"][0])
    elif wc.method == "ft_fold":
        s = fb.fold_section(wc, y)
        up = np.where(x <= s["x_te"], np.interp(x, s["g"], s["up"]), np.interp(x, s["g"], s["zl"]) + wc.t)
        lo = np.interp(x, s["g"], s["zl"])
    else:
        up, lo = plate_face(wc, y, x)
    return np.c_[x, up], np.c_[x, lo], slot


def slot_side(wc, y):
    """Por qué cara se abre la ranura de la bisagra: −1 abajo (mando en cuña), 1 arriba (mando de una sola capa)."""
    return -1 if ctl(wc, y) else 1


def plate_face(wc, y, x):
    """Placas: la cuerda del perfil se apoya de forma que el error sea el menor (la placa va recta)."""
    c, t = wc.chord(y), wc.t
    a, zu, zl = wc.af(y)
    zu, zl = np.interp(x, a, zu), np.interp(x, a, zl)
    if getattr(wc, "tech", None) == "solid":                 # dos capas sin papel en medio, pegadas ya curvas sobre la cuna y lijadas con plantilla
        m = 0.5 * (zu + zl)
        H = np.where(x <= step_at(wc, y) * c, t, t / 2)      # medio grosor que hay
        h = np.maximum(np.minimum(0.5 * (zu - zl), H), np.where(x > 0.02 * c, te_min(c) / 2, 0))
        return m + h, m - h
    top = t + np.where(x <= step_at(wc, y) * c, t, 0.0) * (wc.method == "kfm2")
    if wc.foam["spar"] == "foam_box":
        top = top + np.where(x <= dbl_at(wc) * c, t, 0.0)
    b = np.polyfit(x[(x > 0.1 * c) & (x < 0.95 * c)], (0.5 * (zu + zl) - 0.5 * top)[(x > 0.1 * c) & (x < 0.95 * c)], 1)
    z = np.polyval(b, x)
    return z + top, z


def fidelity(wc, y):
    """Cuánto se separa lo construido del perfil elegido (distancia al contorno, no en vertical; la ranura de la bisagra no cuenta)."""
    U, Lw, slot = built_outline(wc, y)
    c = wc.chord(y)
    a, zu, zl = wc.af(y)
    A = np.r_[np.c_[a, zu][::-1], np.c_[a, zl][1:]]
    B = np.r_[U[::-1], Lw[1:]]
    sd = slot_side(wc, y) > 0
    keep = lambda P, up: np.ones(len(P), bool) if slot is None else ~((up == sd) & (P[:, 0] > slot[0] - 0.5) & (P[:, 0] < slot[1] + 0.5))
    na, nb = len(a), len(U)
    d1 = _dist(A, B)[keep(A, np.arange(len(A)) < na)]
    d2 = _dist(B, A)[keep(B, np.arange(len(B)) < nb)]
    x1 = A[keep(A, np.arange(len(A)) < na)][:, 0]
    x2 = B[keep(B, np.arange(len(B)) < nb)][:, 0]
    dd, xx = np.r_[d1, d2], np.r_[x1, x2]
    k = int(np.argmax(dd))
    if wc.x_be(y) < c - 1:                                   # el hueco de la hélice no es un defecto
        dd = np.where(xx > wc.x_be(y) - 3, 0.0, dd)
        k = int(np.argmax(dd))
    gx = np.linspace(0.01, 0.995, 200) * c
    f = lambda P: np.interp(gx, P[:, 0], P[:, 1])
    tb, ta = f(U) - f(Lw), np.interp(gx, a, zu - zl)
    ok = np.ones(200, bool) if slot is None else (gx < slot[0]) | (gx > slot[1])
    mb, ma = 0.5 * (f(U) + f(Lw)), np.interp(gx, a, 0.5 * (zu + zl))
    # la comba se mide respecto de la cuerda de cada contorno (la incidencia se ajusta al montar)
    lin = lambda m: m - np.interp(gx, [gx[0], gx[-1]], [m[0], m[-1]])
    ok2 = ok & (gx > 0.1 * c) & (gx < 0.7 * c)
    q = lambda m: lin(m)[ok2][np.argmax(np.abs(lin(ma)[ok2]))]
    rms = float(np.sqrt(np.mean(dd ** 2)))
    te = float(np.interp(c, U[:, 0], U[:, 1]) - np.interp(c, Lw[:, 0], Lw[:, 1]))
    # radio del borde de ataque construido frente al del perfil
    r_of = lambda T, g_: float(np.median((T[(g_ > 0.002 * c) & (g_ < 0.02 * c)]) ** 2 / (8 * g_[(g_ > 0.002 * c) & (g_ < 0.02 * c)])))
    gg = np.linspace(0.002, 0.02, 12) * c
    rb = r_of(np.interp(gg, U[:, 0], U[:, 1]) - np.interp(gg, Lw[:, 0], Lw[:, 1]), gg)
    ra = r_of(np.interp(gg, a, zu - zl), gg)
    return {"y": round(float(y), 1), "max_mm": round(float(dd[k]), 2), "max_pct": round(100 * float(dd[k]) / c, 2), "max_x": round(float(xx[k]) / c, 3),
            "rms_pct": round(100 * rms / c, 3), "camber_err_pct": round(100 * float(q(mb) - q(ma)) / c, 2), "thick_err_pct": round(100 * float(tb[ok].max() - ta.max()) / c, 2),
            "te_mm": round(te, 1), "le_radius_mm": [round(rb, 1), round(ra, 1)], "slot_mm": round(slot[1] - slot[0], 1) if slot else 0.0,
            "pct": round(max(0.0, 100 - 30 * 100 * rms / c))}


# ------------------------------------------------------------------------------------------------------------ el corte del ala, para dibujarlo
def cut(wc, y, rods=None):
    """Corte del ala en la estación y: el perfil elegido y cada pieza con su espuma y su papel. mm, x desde el borde de ataque, z hacia arriba."""
    R = lambda P: [[round(float(a), 2), round(float(b), 2)] for a, b in P]
    c, t = wc.chord(y), wc.t
    a, zu, zl = wc.af(y)
    q = slice(None, None, 5)
    out = {"y": round(float(y), 1), "chord": round(float(c), 1), "airfoil": R(np.r_[np.c_[a, zu][::-1][q], np.c_[a, zl][q]])}
    U, Lw, slot = built_outline(wc, y)
    out["built"] = R(np.r_[U[::-1][::3], Lw[::3]])
    P = []

    def add(what, name, poly, paper=(), **kw):
        P.append(dict(what=what, name=name, poly=R(poly), paper=[R(p) for p in paper if len(p) > 1], **kw))
    y0, y1 = _tr_of(wc, y)
    if wc.method == "ft_fold" and wc.tech:
        r = _raw(wc, y)
        g = r["g"]
        up, lo = (lambda x: np.interp(x, g, r["up"])), (lambda x: np.interp(x, g, r["zl"]))
        tu, tl = (lambda x: np.interp(x, g[g >= r["xn"]], r["tu"][g >= r["xn"]])), (lambda x: np.interp(x, g[g >= r["xn"]], r["tl"][g >= r["xn"]]))
        xt, xb, xh, cq = x_top_end(wc, y), wc.x_be(y), _hinge_x(wc, y), ctl(wc, y)
        if cq:
            up = lambda x: np.interp(x, g, _up(wc, y))
        peel = wc.foam["wing_opts"]["peel"]
        gx = lambda a_, b_: np.unique(np.r_[a_, g[(g > a_) & (g < b_)][::3], b_])

        def layer(what, name, a_, b_, top, inner=None):
            x = gx(a_, b_)
            z0, z1 = (up(x), up(x) - tu(x)) if top else (lo(x), lo(x) + tl(x))
            pap = [np.c_[x, z0]] if wc.foam["paper"] else []
            if pap and inner:
                xi = gx(max(inner[0], a_), min(inner[1], b_)) if inner[1] - inner[0] > 1 and inner[0] < b_ and inner[1] > a_ else []
                if len(xi):
                    pap.append(np.c_[xi, (up(xi) - tu(xi)) if top else (lo(xi) + tl(xi))])
            add(what, name, np.r_[np.c_[x, z0], np.c_[x, z1][::-1]], pap)
        ins = None if peel else (r["xn"], r["xw"])
        layer("skin_low", "Cara de abajo", r["xn"], min(xb, (xh - (0.5 if cq else 0.4)) if xh else xb), False, ins)
        layer("skin_up", "Cara de arriba", r["xn"], xh - 0.2 if cq else xt, True, ins)
        if cq:                                               # el mando en cuña: la misma cara de arriba, con su V, y su cara de abajo
            x = np.unique(np.r_[gx(xh + 0.2, xt), min(xh + float(tu(xh)), xt)])
            z0, z1 = up(x), bevel_in(wc, y)(x)
            add("ctrl", "Mando", np.r_[np.c_[x, z0], np.c_[x, z1][::-1]], [np.c_[x, z0]] if wc.foam["paper"] else [])
            if xb - cq["xl"] > 3:
                layer("low", "Cara de abajo del mando", cq["xl"], xb, False, (cq["xl"], r["xf"]))
                if cq["gap"] >= 3:
                    a_, z = cq["xl"], float(lo(cq["xl"] + t / 2) + tl(cq["xl"] + t / 2))
                    h = gap(wc, y, a_ + t / 2)
                    add("front", "Frente del mando", fb._rect(a_, z, a_ + t, z + h), [[[v, z], [v, z + h]] for v in (a_, a_ + t)] if wc.foam["paper"] else [])
        elif xh is not None and xh < xb - 5:
            layer("ctrl", "Mando", xh + 0.4, xb, False, (xh, r["xw"] if r["xw"] > xh + 3 else xh + 0.3 * (c - xh)))
        if rear_h(wc, y):                                    # el larguerillo que cierra el ala delante de la bisagra
            xr = x_fix(wc, y) - t / 2
            z, h = float(lo(xr) + tl(xr)), rear_h(wc, y)
            add("spar", "Larguerillo", fb._rect(xr - t / 2, z, xr + t / 2, z + h), [[[xr + k * t / 2, z], [xr + k * t / 2, z + h]] for k in (-1, 1)] if wc.foam["paper"] else [])
        x = np.unique(np.r_[0.0, g[g < r["xn"]][::2], r["xn"]])
        nose = np.r_[np.c_[x, up(x)][::-1], np.c_[x, lo(x)][1:]]
        add("nose", "Tira del borde de ataque", nose, [nose] if wc.foam["paper"] and wc.tech != "shells" else [])
        for x in webs(wc, y, y0, y1):
            h = gap(wc, y, x)
            if h >= 3:
                z = float(lo(x) + tl(x))
                add("spar", "Alma", fb._rect(x - t / 2, z, x + t / 2, z + h), [[[x + k * t / 2, z], [x + k * t / 2, z + h]] for k in (-1, 1)] if wc.foam["paper"] else [])
        for kind, dx, sg in rods or ():
            x = wc.spar_x(y, y0, y1) + dx
            for z in (float(up(x)) - ROD / 2 - 0.4 if sg > 0 else float(lo(x)) + ROD / 2 + 0.4,):
                add("rod", RODS[kind]["name"].capitalize() + " Ø3", fb._circle(x, z, ROD / 2, 14))
        for q in ft.of(wc):
            if y < q["end"]:
                add("rod", f"Tubo de carbono Ø{q['d']:g}", fb._circle(q["X"] - float(wc.xle(y)), ft._zloc(wc, q, y), q["d"] / 2, 20))
        for k, C in enumerate(rib_shapes(wc, y, y0, y1)):
            add("rib", "Costilla", C)
    else:
        x = np.linspace(0, c, 81)
        if wc.method == "ft_fold":
            s = fb.fold_section(wc, y)
            f = lambda v, k: np.interp(v, s["g"], s[k])
            for what, nm, v, z0, z1 in (("skin_low", "Cara de abajo", x, f(x, "zl"), f(x, "zl") + t),
                                        ("skin_up", "Cara de arriba", x[x < s["x_te"]], f(x[x < s["x_te"]], "up"), f(x[x < s["x_te"]], "up") - t)):
                add(what, nm, np.r_[np.c_[v, z0], np.c_[v, z1][::-1]], [np.c_[v, z0], np.c_[v, z1]] if wc.foam["paper"] else [])
            w, h = fb.spar_box_dims(wc, s, wc.spar_pos)
            xs, z = wc.spar_pos * c, float(f(wc.spar_pos * c, "zl")) + t
            if h > t:
                for a_, b_, z0, z1 in ((xs - w / 2, xs + w / 2, z + h - t, z + h), (xs - w / 2, xs - w / 2 + t, z, z + h - t), (xs + w / 2 - t, xs + w / 2, z, z + h - t)):
                    add("spar", "Larguero en U", fb._rect(a_, z0, b_, z1))
        else:
            up, lo = plate_face(wc, y, x)
            fs, fd = step_at(wc, y), dbl_at(wc) if wc.foam["spar"] == "foam_box" and wc.tech != "solid" else 0
            lay = [1.0] + ([fs] if wc.method == "kfm2" else []) + ([fd] if fd else [])
            for i, fr in enumerate(lay):
                v = x[x <= fr * c + 1e-6]
                k = x <= fr * c + 1e-6
                if wc.tech == "solid":
                    m = np.where(x <= fs * c, 0.5 * (up + lo), up)
                    z0, z1 = (lo, m) if i == 0 else (m, up)
                    z0, z1 = z0[k], z1[k]
                else:
                    z0, z1 = lo[k] + i * t, lo[k] + (i + 1) * t
                pap = []
                if wc.foam["paper"] and wc.tech != "solid":
                    pl = wc.tech and wc.foam["wing_opts"]["peel"]
                    pap = ([np.c_[v, z0]] if i == 0 or not pl else []) + ([np.c_[v, z1]] if i == len(lay) - 1 or not pl else [])
                elif wc.foam["paper"]:                       # el papel de fuera que se salva del lijado
                    g_ = (up - lo)[k] >= 2 * t - 0.8
                    pap = [np.c_[v, z0 if i == 0 else z1][g_]] if g_.sum() > 1 else []
                add(("base", "step", "dbl")[i], ("Placa de abajo", "Capa de arriba", "Refuerzo")[i], np.r_[np.c_[v, z0], np.c_[v, z1][::-1]], pap)
            for kind, dx, sg in (rods or ()) if wc.tech == "solid" else ():
                xr = wc.spar_x(y, y0, y1) + dx
                add("rod", RODS[kind]["name"].capitalize() + " Ø3", fb._circle(xr, float(np.interp(xr, x, up)) - 2.0 if sg > 0 else float(np.interp(xr, x, lo)) + 2.0, ROD / 2, 14))
    out["pieces"] = P
    if slot:
        out["slot"] = [round(slot[0], 1), round(slot[1], 1)]
        out["slot_side"] = slot_side(wc, y)
    return out


def rib_shapes(wc, y, y0, y1):
    """Trozos de costilla (x, z) que caben entre las dos pieles en la estación y, sin las almas."""
    r = _raw(wc, y)
    g, t = r["g"], wc.t
    lo, hi = r["zl"] + r["tl"], r["up"] - r["tu"]
    end = x_fix(wc, y) - (t + 0.5 if rear_h(wc, y) else 0.0)
    X = webs(wc, y, y0, y1)
    X = [x for x in X if gap(wc, y, x) >= 3]
    E = [r["xn"] + 0.3] + [v for x in X for v in (x - t / 2 - 0.3, x + t / 2 + 0.3)] + [end]
    out = []
    for a, b in zip(E[::2], E[1::2]):
        x = np.unique(np.r_[a, g[(g > a) & (g < b)][::3], b]) if b - a > 6 else np.zeros(0)
        if len(x) < 2:
            continue
        h = np.interp(x, g, hi) - np.interp(x, g, lo)
        x = x[h >= 1.5]
        if len(x) < 3 or np.ptp(x) < 10 or h.max() < 4:
            continue
        out.append(np.r_[np.c_[x, np.interp(x, g, lo)], np.c_[x, np.interp(x, g, hi)][::-1]])
    return ft.clear(wc, y, out, lambda x: np.interp(x, g, lo), lambda x: np.interp(x, g, hi)) if ft.of(wc) else out


def rear_h(wc, y):
    """Alto del larguerillo que cierra el ala delante de la bisagra (0 = ahí las dos pieles ya se tocan)."""
    xh = _hinge_x(wc, y)
    if xh is None:
        return 0.0
    h = gap(wc, y, x_fix(wc, y) - wc.t / 2)
    return h if h >= 3.0 else 0.0


# ------------------------------------------------------------------------------------------------------------ piezas: pieles
def _stations(wc, y0, y1, step=25.0):
    ex = list(wc.extra_stations())
    for c in wc.ctrls:                                       # el extradós cambia de golpe en los extremos del mando
        ex += [c["sa"] - 0.05, c["sb"] + 0.05]
        if ctl(wc, 0.5 * (c["sa"] + c["sb"]), c):            # donde el final de la cara de arriba deja de ser su canto afilado (xt en ctl)
            g = np.linspace(c["sa"], c["sb"], 41)
            v = np.array([_raw(wc, y)["xf"] - wc.hinge_at(c, y) * wc.chord(y) - 10.0 for y in g])
            for j in np.where(v[:-1] * v[1:] < 0)[0]:
                ex.append(float(g[j] + (g[j + 1] - g[j]) * v[j] / (v[j] - v[j + 1])))
    return wc.stations(y0, y1, ex, step)


def _lose(p, mm2, g_dm2):
    p.less_g = p.__dict__.get("less_g", 0.0) + max(mm2, 0.0) / 1e4 * g_dm2


def _foam_mm(foam):
    """g/dm² de espuma sola por cada mm de grosor."""
    return max(fb.areal_density(foam) - 2 * face_g(foam), 0.0) / foam["thickness"]


def _along(wc, Y, x_at):
    """Longitud real acumulada de la línea x_at(y) en el plano del panel."""
    Q = np.array([[wc.xle(y) + x_at(y), wc.yp(y)] for y in Y])
    return np.r_[0.0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]


def _strip(wc, pid, names, group, role, Y, x_at, h_at, where, how, qty=2):
    """Tira de canto que sigue la línea x_at(y) con alto h_at(y)."""
    u = _along(wc, Y, x_at)
    h = [float(h_at(y)) for y in Y]
    p = Part(pid, names[0], group, qty=qty, grain=True, where=where, how=how)
    k = [0] + [j for j in range(1, len(Y) - 1) if abs(h[j] - np.interp(u[j], [u[0], u[-1]], [h[0], h[-1]])) > 0.15] + [len(Y) - 1]
    p.add("cut", [[u[0], 0], [u[-1], 0]] + [[u[j], h[j]] for j in k[::-1]], closed=True)
    p.glue_mm = 2 * float(u[-1])
    p.role = role
    p.label()
    p.hh = (h[0], h[-1], float(u[-1]))
    return p


def _sk(p, *a, **kw):
    """Añade a la pieza su sólido (en los clásicos va aparte: foam_wing_use.wing3d)."""
    from mech3d import foam_v3 as v3, foam_wing_use as use
    if isinstance(a[0], v3.Wing3):
        v3._put(p, v3.Skin(*a, **kw))
    elif a[0].tech:
        use.add_skin(a[0], p, a[1:], kw)


def _relief(wc, y, cosL):
    """Fracciones de cuerda donde un corte de alivio ayuda a curvar: [(x/c, cara)] (la espuma sola toma un radio de 8 grosores)."""
    s = section(wc, y, cosL)
    g, c, t = s["g"], s["c"], wc.t
    out = []
    peel = wc.foam["wing_opts"]["peel"] or not wc.foam["paper"]
    for key, side in (("up", 1), ("zl", -1)):
        x_end = min(s["x_te"], 0.9 * c)
        G = np.arange(s["xn"], x_end, max(1.0, 0.01 * c))
        Z = np.interp(G, g, s[key])
        if len(G) < 5:
            continue
        a = np.arctan2(np.gradient(Z), np.gradient(G) * cosL)
        k = np.abs(np.gradient(a) / np.maximum(np.hypot(np.gradient(G) * cosL, np.gradient(Z)), 1e-6))
        lim = 1 / ((R_SOFT if peel else 60.0) * t)
        step, last = np.radians(14.0 if peel else 9.0), 0.0
        acc = 0.0
        for j in range(1, len(G) - 1):
            if k[j] <= lim:
                acc = 0.0
                continue
            acc += abs(a[j] - a[j - 1])
            if acc >= step or (peel and acc > np.radians(6) and last == 0.0):
                if G[j] - s["xn"] > 2.5 and G[j] - last > 4.0:
                    out.append((float(G[j] / c), side))
                    last = float(G[j])
                acc = 0.0
    return out


def tramo_fold(wc, y0, y1, i, n, ctx):
    """Piezas de un tramo con piel: lámina (o dos conchas), tira del borde de ataque, almas, larguerillo y tapa de los mandos."""
    t, foam, tech = wc.t, wc.foam, wc.tech
    paper, peel = foam["paper"], foam["wing_opts"]["peel"]
    fr = fb.Frame(wc, y0, y1)
    cosL = fr.cosL
    ys = _stations(wc, y0, y1)
    S = {y: section(wc, y, cosL) for y in ys}
    for a_, b_ in ((ys[0], ys[1]), (ys[-1], ys[-2])):        # el mando empieza justo en la unión: es del otro tramo, y aquí no deja un pico
        if abs(a_ - b_) < 0.06 and S[a_]["x_te"] > S[b_]["x_te"] + 0.3:
            S[a_]["x_te"] = S[b_]["x_te"]
    A = fr.a
    vl, vu = fb._v_low, fb._v_up
    LO, UP = (lambda y, x: [A(y, x), vl(S[y], x)]), (lambda y, x: [A(y, x), vu(S[y], x)])
    sec_at = lambda y: S.get(y) or S.setdefault(y, section(wc, y, cosL))
    nm, nml = fb._wing_names(wc, i, n)
    two = tech == "shells" or wc.__dict__.get("split")
    mk = lambda pid, a, b, role, how: Part(pid, a, "wing", qty=2, mirror=True, name_mirror=b, grain=True, where=f"Tramo de {y0:.0f} a {y1:.0f} mm del centro de cada semiala.", how=how)
    if two:
        p = mk(f"wing_{i + 1}", f"{nm}: cara de abajo", f"{nml}: cara de abajo", "skin", "Quita el papel de dentro (rayado), cúrvala con la mano y pega encima el alma y las costillas.")
        q = mk(f"wing_top_{i + 1}", f"{nm}: cara de arriba", f"{nml}: cara de arriba", "top", "Quita el papel de dentro (rayado), rueda la plancha sobre el canto de la mesa para curvarla y pégala al final.")
    else:
        p = q = mk(f"wing_{i + 1}", nm, nml, "skin", "Una sola lámina: cara de abajo, borde de ataque (sólo papel) y cara de arriba. Dentro van el alma y las costillas.")
    p.role, q.role = ("skin", "top") if two else ("skin", "skin")
    sub = lambda sec, a, b: [a] + [x for x in sec["g"][::6] if a + 0.5 < x < b - 0.5] + [b]
    s0, s1, ya_, yb_ = S[ys[0]], S[ys[-1]], ys[0], ys[-1]
    f0 = lambda s: s["xn"] if two else 0.0
    low = [LO(y, S[y]["x_be"]) for y in ys] + [LO(yb_, x) for x in sub(s1, f0(s1), s1["x_be"])[::-1]]
    low_r = [LO(ya_, x) for x in sub(s0, f0(s0), s0["x_be"])]
    cut_b, cut_a = _union_trim(wc, fr, y0, y1, yb_), _union_trim(wc, fr, y0, y1, ya_)      # (casi siempre, nada)

    def side(y, s, trim, sg):
        X = sub(s, f0(s), s["x_te"])
        if not trim:
            return [UP(y, x) for x in X]
        xh = s["xh"]
        back = lambda x: trim[0] + (trim[1] - trim[0]) * min(max(x - xh - 8.0, 0.0) / 17.0, 1.0)
        return [UP(y, x) for x in X if x < xh - 0.5] + [UP(y, xh)] + [[UP(y, x)[0] - sg * back(x), UP(y, x)[1]] for x in sorted({xh, min(xh + 8.0, s["x_te"]), min(xh + 25.0, s["x_te"])} | {x for x in X if x > xh + 0.5})]
    upp = side(yb_, s1, cut_b, 1) + [UP(y, S[y]["x_te"]) for y in ys[::-1] if not (y == yb_ and cut_b or y == ya_ and cut_a)] + side(ya_, s0, cut_a, -1)[::-1]
    nose_l, nose_u = [LO(y, S[y]["xn"]) for y in ys], [UP(y, S[y]["xn"]) for y in ys]
    if two:
        p.add("cut", low + nose_l[::-1][1:-1] + low_r, closed=True)
        q.add("cut", upp + nose_u[1:-1], closed=True)
    else:
        p.add("cut", low + upp + low_r, closed=True)
        p.add("bfold", nose_l)
        p.add("bfold", nose_u)
        N = p.add("remove", nose_l + nose_u[::-1], closed=True, what="foam")
        dens = fb.areal_density(foam)
        _lose(p, abs(fb._area(N["pts"])), dens - face_g(foam) if paper else 0.9 * dens)
        a0, a1 = nose_l[0][0], nose_l[-1][0]
        for k in range(max(1, int((a1 - a0) // 180))):
            xm = a0 + (k + 0.5) * (a1 - a0) / max(1, int((a1 - a0) // 180))
            p.text(xm, 0.0, "borde de ataque: quita la espuma, deja el papel de fuera" if paper else "borde de ataque: quita la espuma hasta 1 mm; cinta por fuera", min(2.4, 0.35 * (nose_l[0][1] - nose_u[0][1])))
    # ventanas de la cara de abajo: se tapan con cinta
    wins = _windows(wc, y0, y1, ys, ctx) if windows_on(wc) else []
    if ft.of(wc):                                            # (dos cuerpos: hasta pasarlos, la cara de abajo va entera; ahí se apoyan los tubos)
        wins = [q for q in wins if q[0] > ft.zone(wc.d0)[1]]
    for a, b, xa, xb in wins:
        Y = [a, 0.5 * (a + b), b]
        for y in Y:
            sec_at(y)
        p.add("cut", _soft([LO(y, xa(y)) for y in Y] + [LO(y, xb(y)) for y in Y[::-1]]), closed=True, hole=True, window=True)
    aw = sum(abs(fb._area(w["pts"])) for w in p.paths if w.get("window"))
    p.tape_dm2 = aw / 1e4
    # papel de dentro que se quita
    if peel:
        lo_e = lambda y: min(max(_hinge_x(wc, y) - 6.0, S[y]["xn"] + 5), S[y]["x_be"]) if _hinge_x(wc, y) and not S[y]["xh"] else min(S[y]["xf"], S[y]["x_be"])
        Zl = p.add("remove", nose_l + [LO(y, lo_e(y)) for y in ys[::-1]], closed=True, what="paper")
        Zu = q.add("remove", nose_u + [UP(y, S[y]["x_te"]) for y in ys[::-1]], closed=True, what="paper")
        _lose(p, abs(fb._area(Zl["pts"])) - aw, face_g(foam))
        _lose(q, abs(fb._area(Zu["pts"])), face_g(foam))
        ym = ys[(3 * len(ys)) // 4]
        zn = lambda y: 0.5 * (S[y]["xn"] + wc.spar_x(y, y0, y1) - 8)
        p.text(*LO(ym, zn(ym)), "quita el papel de esta cara (rayado)", 2.8)
        q.text(*UP(ym, 0.62 * S[ym]["x_te"]), "quita el papel de esta cara (rayado) y curva la espuma", 2.8)
    ym = 0.5 * (y0 + y1)
    for f, side in _relief(wc, ym, cosL):
        (q if side > 0 else p).add("score", [(UP if side > 0 else LO)(y, f * S[y]["c"]) for y in ys if S[y]["xn"] + 1 < f * S[y]["c"] < (min(S[y]["x_te"], (S[y]["xh"] or 1e9) - 4) if side > 0 else S[y]["x_be"]) - 1])
    # cuña de dentro
    run = []
    for y in ys + [None]:
        if y is not None and S[y]["xw"] < S[y]["x_te"] - 3 and np.interp(S[y]["x_te"], S[y]["g"], S[y]["tu"]) < t - 1:
            run.append(y)
        elif len(run) > 1:
            q.add("ref", [UP(v, S[v]["xw"]) for v in run], name="cuña")
            m = run[len(run) // 2]
            if S[m]["xh"]:                                   # mejor fuera de los mandos, que llevan sus letreros, si hay sitio
                E_ = [run[0], run[-1]] + [e for c in wc.ctrls for e in (c["sa"], c["sb"])]
                far = lambda y: min(abs(y - e) for e in E_)
                o_ = max((y for y in run if not S[y]["xh"]), key=far, default=m)
                m = o_ if o_ != m and far(o_) >= 24 else m
            q.text(*UP(m, 0.5 * (S[m]["xw"] + S[m]["x_te"])), f"lija en cuña hasta el borde: de {fb._fmt(t)} a {float(np.interp(S[m]['x_te'], S[m]['g'], S[m]['tu'])):.0f} mm", min(2.6, 0.3 * (S[m]["x_te"] - S[m]["xw"])))
            run = []
        else:
            run = []
    tl_all, run = [], []
    for y in ys + [None]:                                    # (los mandos en cuña cortan esta línea: su cara de abajo es otra pieza)
        if y is not None and S[y]["xf"] < S[y]["x_be"] - 4:
            run.append(y)
        else:
            tl_all += [run] if len(run) > 1 and run[-1] - run[0] > 1 else []
            run = []
    for tl_run in tl_all:
        p.add("ref", [LO(y, S[y]["xf"]) for y in tl_run], name="cuña")
        m = tl_run[len(tl_run) // 2]
        if tl_run[-1] - tl_run[0] < 60 and tl_run is not max(tl_all, key=lambda q: q[-1] - q[0]):
            continue
        p.text(*LO(m, 0.5 * (S[m]["xf"] + S[m]["x_be"])), f"lija en cuña: de {fb._fmt(t)} a {te_min(S[m]['c']):.1f} mm en el borde", min(2.4, 0.3 * (S[m]["x_be"] - S[m]["xf"])))
    for a_, b_ in zip(ys[:-1], ys[1:]):                      # la espuma que se va al lijar las cuñas
        for r_, k_, x_ in ((p, "tl", "x_be"), (q, "tu", "x_te")):
            v = [float(np.trapezoid((t - S[y][k_])[m_], S[y]["g"][m_])) for y in (a_, b_) for m_ in ((S[y]["g"] > S[y]["xw"]) & (S[y]["g"] <= S[y][x_]),)]
            _lose(r_, 0.5 * (v[0] + v[1]) * (wc.yp(b_) - wc.yp(a_)), _foam_mm(foam))
    # almas (y su línea en las dos caras) y ranuras de las varillas
    out = [p] + ([q] if two else [])
    W0 = lambda y, k: webs(wc, y, y0, y1)[k]
    ya, yb = y0 + (t if i == 0 else 0.0), min(y1 - (t if i == n - 1 else 0.0), getattr(wc, "spar_end", 1e9))
    for k in range(len(webs(wc, y0, y0, y1))):
        Y = [ya] + [y for y in ys if ya + 1 < y < yb - 1] + [yb]
        ok = [y for y in Y if gap(wc, y, W0(y, k)) >= 3.0]
        if len(ok) < 2 or ok[0] > ya + 1 or ok[-1] - ya < 40:
            continue
        Y = [y for y in Y if y <= ok[-1]]
        for f, r_ in ((LO, p), (UP, q)):
            r_.add("ref", [f(y, W0(y, k)) for y in Y if y in S], name="Alma")
        w = _strip(wc, f"wing_web_{i + 1}", ["Alma del larguero" + (f" {i + 1}" if n > 1 else "")], "spar", "web", Y,
                   lambda y: W0(y, k), lambda y: gap(wc, y, W0(y, k)), f"Dentro del tramo {i + 1} de cada semiala, de pie sobre la línea gris del alma (de {ya:.0f} a {Y[-1]:.0f} mm del centro).",
                   "Pégala de canto, bien derecha: es lo que mantiene separadas las dos caras.")
        w.span = (ya, Y[-1])
        lo_ = lambda y: (lambda x: np.interp(x, _raw(wc, y)["g"], _raw(wc, y)["zl"] + _raw(wc, y)["tl"]))
        _sk(w, wc, Y, lambda y: (W0(y, k) - t / 2, W0(y, k) + t / 2, lo_(y), lambda x: lo_(y)(x) + gap(wc, y, W0(y, k))), K=1, grid=np.array([0.0, 1.0]))
        out.append(w)
    thin = [y for y in ys if 0.4 < gap(wc, y, wc.spar_x(y, y0, y1)) < 3.0]
    if len(thin) > 1:                                        # donde no cabe el alma: cordón grueso de cola de piel a piel (4 mm de ancho)
        g_ = float(np.mean([gap(wc, y, wc.spar_x(y, y0, y1)) for y in thin]))
        p.bead = (thin[0], thin[-1])
        extra = (thin[-1] - thin[0]) * 4.0 * g_ / 1000.0      # g (≈ 1 g/cm³)
        p.__dict__["bead_mm"] = extra / fb.GLUE_G_PER_M * 1000
        if not any(o.__dict__.get("role") == "web" for o in out):
            for f, r_ in ((LO, p), (UP, q)):
                r_.add("ref", [f(y, wc.spar_x(y, y0, y1)) for y in ys], name="Alma")
    rods, y_rod = wc.__dict__.get("rods") or [], wc.__dict__.get("rod_end", 0.0)
    ye = min(y1, y_rod)
    if rods and ye - y0 > 25:
        Y = [y for y in ys if y < ye - 1] + [ye]
        sec_at(ye)
        h = ROD / 2 + 0.3
        for kind, dx, sg in rods:
            xr = lambda y: wc.spar_x(y, y0, y1) + dx
            for f, r_ in (((UP, q),) if sg > 0 else ((LO, p),)):
                e1, e2 = [f(y, xr(y) - h) for y in Y], [f(y, xr(y) + h) for y in Y]
                r_.add("bfold", e1)
                r_.add("bfold", e2)
                z = r_.add("remove", e1 + e2[::-1], closed=True, what="foam")
                _lose(r_, abs(fb._area(z["pts"])), fb.areal_density(foam) - 2 * face_g(foam))
        m = Y[len(Y) // 2]
        dx = rods[0][1]
        q.text(*UP(m, wc.spar_x(m, y0, y1) + dx - h - 3.5), f"ranura para la {RODS[rods[0][0]]['name']} Ø3", 2.4)
    if ft.of(wc):
        ft.mark_skin(wc, p, LO, sec_at, ys, y0, y1)
    # tira del borde de ataque
    H = lambda y: float(np.interp(S[y]["xn"], S[y]["g"], S[y]["up"] - S[y]["zl"]))
    nl = max(S[y]["nl"] for y in ys)
    b = _strip(wc, f"wing_nose_{i + 1}", [f"Tira del borde de ataque{f' {i + 1}' if n > 1 else ''}"], "wing", "nose", ys, lambda y: 0.0, H, f"Delante del todo en el tramo {i + 1}, de canto" + (f" ({nl} capas pegadas)." if nl > 1 else "."),
               "Pégala contra el canto de las dos caras y líjala redonda siguiendo la punta de la costilla; " + ("luego envuélvela con el papel que quedó libre." if not two else "luego fórrala con cinta."), qty=2 * nl)
    b.glue_mm = (2 if two else 3) * b.hh[2] / nl
    # al lijarla redonda queda el trozo de perfil: el resto del rectángulo se va
    full = [(float(np.trapezoid((S[y]["up"] - S[y]["zl"])[S[y]["g"] <= S[y]["xn"]], S[y]["g"][S[y]["g"] <= S[y]["xn"]])), S[y]["xn"] * H(y)) for y in ys]
    _lose(b, 0.5 * (b.hh[0] + b.hh[1]) * b.hh[2] * (1 - sum(f[0] for f in full) / max(sum(f[1] for f in full), 1e-6)), _foam_mm(foam) * t)
    if peel:                                                 # se lija casi toda: de sus dos papeles no queda nada
        _lose(b, 0.5 * (b.hh[0] + b.hh[1]) * b.hh[2], 1.3 * face_g(foam))
    R = lambda y: _raw(wc, y)
    _sk(b, wc, ys, lambda y: (0.0, S[y]["xn"], lambda x: np.interp(x, R(y)["g"], R(y)["zl"]), lambda x: np.interp(x, R(y)["g"], R(y)["up"])), K=8)
    out.append(b)
    # mandos: bisagra por abajo, cortes, servo, larguerillo y tapa
    ends = set()
    for kc, c in enumerate(wc.ctrls, start=1):
        if not (c["sb"] > y0 + 1 and c["sa"] < y1 - 1):
            continue
        ca, cb = max(c["sa"], y0), min(c["sb"], y1)
        yy = [y for y in ys if ca - 1e-3 <= y <= cb + 1e-3]
        if len(yy) < 2:
            continue
        xh = lambda y: wc.hinge_at(c, y) * wc.chord(y)
        q_ = {y: ctl(wc, y, c) for y in yy}
        dbl = q_[yy[0]] is not None                          # mando en cuña: la bisagra va arriba y la cara de abajo es otra pieza
        r_, D_, xe_ = (q, UP, "x_te") if dbl else (p, LO, "x_be")
        hinge = [D_(y, xh(y)) for y in yy]
        r_.add("bevel", hinge)
        sl = wc.servo_slot(c, (y0, y1), "ft_fold")
        j = fb._arrow_seg(yy, None if dbl else sl)
        fb._bevel_arrow(r_, hinge[j], hinge[j + 1], -1 if dbl else 1, "bisagra: V a 45° (deja el papel de fuera)" if dbl else "bisagra: bisel 45° (deja el papel de fuera)", 2.6)
        for yc, inner in ((ca, ca > y0 + 0.5), (cb, cb < y1 - 0.5)):
            if inner and (round(yc, 1), dbl) not in ends:
                ends.add((round(yc, 1), dbl))
                sc = sec_at(yc)
                O_ = [o for o in wc.ctrls if o["sa"] - 1 <= yc <= o["sb"] + 1 and (ctl(wc, yc, o) is not None) == dbl]
                xc = min(wc.hinge_at(o, yc) for o in O_) * sc["c"]
                r_.add("cut", [D_(yc, x) for x in np.linspace(xc, sc[xe_], 8)])
        m = ca + (0.86 if dbl else 0.5) * (cb - ca)          # (en un mando en cuña, lejos del letrero de la bisagra)
        sec_at(m)
        r_.text(*D_(m, 0.5 * (xh(m) + S[m][xe_])), c["name"], min(3.5, 0.45 * (S[m][xe_] - xh(m))))
        if sl == "nofit":
            ctx["warn"]("warn", f"{c['name']}: el servo no cabe entre el larguero y la bisagra: pégalo por debajo del ala (sin hueco).")
        elif sl and sl.get("pose") == "flat":
            at_ = lambda D: lambda y, x: (sec_at(y), D(y, x))[1]
            from mech3d import foam_servo
            foam_servo.marks(p, q, sl, wc, at_(LO), at_(UP))
        elif sl:
            sec_at(sl["ya"]), sec_at(sl["yb"])
            Q = [LO(sl["ya"], x) for x in np.linspace(sl.get("xfa", sl["xf"]), sl.get("xba", sl["xb"]), 6)] \
                + [LO(sl["yb"], x) for x in np.linspace(sl.get("xbb", sl["xb"]), sl.get("xfb", sl["xf"]), 6)]
            p.add("cut", Q, closed=True, hole=True)
            qm = np.mean(np.asarray(Q), 0)
            from mech3d import foam_servo
            p.text(qm[0], qm[1], foam_servo.letrero(sl), min(1.8 if sl.get("pose") else 2.4, 0.18 * (sl["xb"] - sl["xf"])))
        suf = f"{i + 1}_{kc}" if len(wc.ctrls) > 1 else f"{i + 1}"
        a_, b_ = (ca + (0.8 if ca > y0 + 0.5 else t if i == 0 else 0.3)), (cb - (0.8 if cb < y1 - 0.5 else 0.3))
        Y = [a_] + [y for y in yy if a_ + 1 < y < b_ - 1] + [b_]
        ok = [y for y in Y if rear_h(wc, y) >= 3.0]
        if len(ok) > 1 and ok[0] == a_ and ok[-1] - ok[0] > 12:
            xr = lambda y: x_fix(wc, y) - t / 2
            w = _strip(wc, f"wing_rear_{suf}", [f"Larguerillo de {c['name'].lower()}" + (f" {i + 1}" if n > 1 else "")], "spar", "rear", ok, xr, lambda y: rear_h(wc, y),
                       f"Dentro del ala, justo delante de la bisagra del {c['name'].lower()}, de pie.", "Cierra el ala por detrás: pégala a las dos caras.")
            _sk(w, wc, ok, lambda y: (xr(y) - t / 2, xr(y) + t / 2, lambda x: np.interp(x, R(y)["g"], R(y)["zl"] + R(y)["tl"]), lambda x: np.interp(x, R(y)["g"], R(y)["up"] - R(y)["tu"])), K=1, grid=np.array([0.0, 1.0]))
            out.append(w)
        if dbl:
            out += _ctl_parts(wc, y0, y1, i, n, c, suf, yy, (ca, cb))
    # spoilers: tapa en el extradós
    for c in wc.spoilers:
        if not (c["sb"] > y0 + 1 and c["sa"] < y1 - 1):
            continue
        yy = [y for y in ys if max(c["sa"], y0) - 1e-3 <= y <= min(c["sb"], y1) + 1e-3]
        g0, g1 = c["hinge"], c["hinge"] + 0.15
        if len(yy) < 2 or any(g1 * S[y]["c"] > x_fix(wc, y) - 3 for y in yy):
            ctx["warn"]("warn", "Spoiler: no cabe en la cara de arriba (choca con su final): adelántalo.")
            continue
        fr_, rr_ = [UP(y, g0 * S[y]["c"]) for y in yy], [UP(y, g1 * S[y]["c"]) for y in yy]
        q.add("bevel", fr_)
        fb._bevel_arrow(q, fr_[max(0, len(fr_) // 2 - 1)], fr_[len(fr_) // 2], 1, "bisagra del spoiler: bisel 45°", 2.4)
        q.add("cut", [fr_[0]] + rr_ + [fr_[-1]])
        mm = np.mean(np.asarray(fr_ + rr_), 0)
        q.text(mm[0], mm[1], "Spoiler", 3.0)
    if i == 0:
        yl = min(0.3 * wc.chord(0), y1 - 1)
        yy = [y for y in ys if y <= yl] + [yl]
        sec_at(yl)
        xs_ = [(y, wc.cg_x - wc.xle(y)) for y in yy]
        if all(S[y]["xn"] + 3 < x < wc.x_be(y) - 3 for y, x in xs_):
            pts = [LO(y, x) for y, x in xs_]
            p.add("ref", pts, name="CG")
            p.text(pts[-1][0] + 4, pts[-1][1], "CG", 3.5)
    m = ys[len(ys) // 2]
    sm = S[m]
    y_ = ys[len(ys) // 4]
    p.text(*LO(y_, 0.5 * (S[y_]["xn"] + wc.spar_x(y_, y0, y1) - 8)), "ABAJO — cara de dentro", 3.2)
    q.text(*UP(m, 0.5 * sm["x_te"]), "ARRIBA — cara de dentro", 3.2)
    p.text(nose_l[0][0] + 6, nose_l[0][1] + 8, "raíz" if i == 0 else "unión", 3, 90)
    p.text(nose_l[-1][0] - 6, nose_l[-1][1] + 8, "punta" if i == n - 1 else "unión", 3, 90)
    p.glue_mm = 1.5 * (y1 - y0) + p.__dict__.get("bead_mm", 0.0)                              # el borde de atrás (lo demás lo cuentan las piezas de dentro)
    end = lambda s: {"low_len": round(s["low_len"], 2), "up_len": round(s["up_len"], 2), "total": round(s["total"], 2), "chord": round(s["c"], 2), "x_te": round(s["x_te"], 2), "x_be": round(s["x_be"], 2)}
    p.dev = {"root": end(s0), "tip": end(s1), "cosL": round(cosL, 6), "y0": y0, "y1": y1}
    p.label(at=LO(m, wc.spar_x(m, y0, y1) + 0.06 * sm["c"]))
    if two:
        q.label(at=UP(m, 0.3 * sm["x_te"]))
    ctx["dev"].append(p.dev)
    _skin_sols(wc, p, q, y0, y1)
    return out


def low_pts(wc, y0):
    """Dibujo de la cara de abajo de un mando: (y, x) → [u, v], la planta del tramo con la cuerda a su largo de verdad (el papel de fuera, desarrollado)."""
    P = fb._plate_P(wc, y0)

    def f(y, x):
        q, r = ctl(wc, y), _raw(wc, y)
        g = np.linspace(q["xl"], max(x, q["xl"] + 1e-6), 9)
        return P(y, q["xl"] + float(np.hypot(np.diff(g), np.diff(np.interp(g, r["g"], r["zl"]))).sum()))
    return f


def low_span(wc, c, y0, y1, i):
    """Estaciones entre las que va la cara de abajo del mando c en el tramo [y0, y1] (con aire en sus extremos; en una unión de tramos, a tope)."""
    ca, cb, e = max(c["sa"], y0), min(c["sb"], y1), _ctl_info(wc, c)["side"]
    a, b = ca + (e if ca > y0 + 0.5 or i == 0 else 0.3), cb - (e if cb < y1 - 0.5 or cb > wc.L - 0.5 else 0.3)
    w = wc.yp(b) - wc.yp(a)
    return a + (w - math.floor(w + 0.02)) * (b - a) / max(w, 1e-6), b      # (milímetros enteros de ancho: más fácil de trazar)


def _union_trim(wc, fr, y0, y1, ye):
    """Un mando que cruza la unión de dos tramos: en un delta grande la cara de arriba, desarrollada, sale 2–3 mm más larga junto a la bisagra de lo que mide
    el ala ahí, y la esquina del mando pisaría el ala fija del tramo de al lado. → (mm que se recorta la esquina de la bisagra, mm que se recorta más atrás), o None
    si no hace falta (sólo se da en los dos más grandes: delta_edf y jet_twin_tail)."""
    c = next((c for c in wc.ctrls if c["sa"] < ye - 1 and c["sb"] > ye + 1), None)
    if c is None or not ctl(wc, ye, c):
        return None
    from mech3d import foam_wing_use as use
    W = wc if hasattr(wc, "world") else use.adapt(wc)
    ln = lambda P: float(np.linalg.norm(np.diff(np.array(P), axis=0), axis=1).sum())

    def extra(a, b):
        f, A, B = fb.Frame(wc, a, b), [], []
        for y in np.linspace(max(a, c["sa"]), min(b, c["sb"]), 9):
            q, s = ctl(wc, y, c), section(wc, y, f.cosL)
            A.append([f.a(y, q["xh"]), fb._v_up(s, q["xh"])])
            B.append(W.world(y, [q["xh"]], float(np.interp(q["xh"], s["g"], s["up"])))[0])
        return ln(A) - ln(B)
    own = extra(y0, y1)
    most = max([own] + [extra(a, b) for a, b, *_ in wc.__dict__.get("_fwtr") or [] if min(abs(a - ye), abs(b - ye)) < 0.5 and min(b, c["sb"]) - max(a, c["sa"]) > 5])
    rest = round(max(0.5 * own, 0.0), 1)
    return None if most < 1.5 else (round(2 * most, 1), rest) if ye > y0 + 1 else (rest, rest)


def _ctl_parts(wc, y0, y1, i, n, c, suf, yy, span):
    """Lo que cierra un mando en cuña: su cara de abajo (un rectángulo que se pega en su hueco) y, si delante queda alto, una tira de frente."""
    t, foam = wc.t, wc.foam
    R = lambda y: _raw(wc, y)
    ka, kb = low_span(wc, c, y0, y1, i)
    ok = [y for y in [ka] + [y for y in yy if ka + 1 < y < kb - 1] + [kb] if (lambda q: q and q["xb"] - q["xl"] > 4.0)(ctl(wc, y, c))]
    if len(ok) < 2 or ok[-1] - ok[0] < 12:
        return []
    q = {y: ctl(wc, y, c) for y in ok}
    nm, der, izq = c["name"].lower(), "derech" + ("a" if c["name"].endswith("a") else "o"), "izquierd" + ("a" if c["name"].endswith("a") else "o")
    tag, out = f" {i + 1}" if n > 1 else "", []
    P = low_pts(wc, y0)
    w = Part(f"wing_low_{suf}", f"Cara de abajo del {nm} {der}{tag}", "wing", qty=2, mirror=True, name_mirror=f"Cara de abajo del {nm} {izq}{tag}", where=f"Debajo del {nm}, en el hueco que deja la cara de abajo del ala.",
             how="Lija antes su cuña, por dentro. Pégala con el ala ya cerrada y boca abajo: su borde de atrás, con el del ala. Junto a la bisagra queda una ranura libre.")
    F, B = [P(y, q[y]["xl"]) for y in ok], [P(y, q[y]["xb"]) for y in ok]

    def keep(L):                                             # cuatro esquinas si los bordes son rectos (lo normal)
        L = np.asarray(L, float)
        k = [0, len(L) - 1]
        while True:
            e = [(abs(float((L[b] - L[a])[0] * (L[j] - L[a])[1] - (L[b] - L[a])[1] * (L[j] - L[a])[0])) / max(float(np.hypot(*(L[b] - L[a]))), 1e-9), j) for a, b in zip(k[:-1], k[1:]) for j in range(a + 1, b)]
            if not e or max(e)[0] <= 0.3:
                return [list(L[j]) for j in k]
            k = sorted(k + [max(e)[1]])
    w.add("cut", keep(F) + keep(B)[::-1], closed=True)
    m = ok[len(ok) // 2]
    if R(m)["xf"] < q[m]["xb"] - 2:                          # la cuña de atrás
        run = [y for y in ok if q[y]["xl"] + 1 < R(y)["xf"] < q[y]["xb"] - 1]
        if len(run) > 1:
            w.add("ref", keep([P(y, R(y)["xf"]) for y in run]), name="cuña")
            w.text(*P(m, 0.5 * (max(R(m)["xf"], q[m]["xl"]) + q[m]["xb"])), f"lija en cuña: de {fb._fmt(t)} a {te_min(R(m)['c']):.1f} mm en el borde", min(2.4, 0.3 * (q[m]["xb"] - R(m)["xf"])))
    v = [float(np.trapezoid(np.where((R(y)["g"] >= q[y]["xl"]) & (R(y)["g"] <= q[y]["xb"]), t - R(y)["tl"], 0.0), R(y)["g"])) for y in ok]
    _lose(w, sum(0.5 * (v[j] + v[j + 1]) * (wc.yp(ok[j + 1]) - wc.yp(ok[j])) for j in range(len(ok) - 1)), _foam_mm(foam))
    w.glue_mm = 2 * (ok[-1] - ok[0])
    w.role = "low"
    w.span = (ok[0], ok[-1])
    w.label()
    lo, li = (lambda y: (lambda x: np.interp(x, R(y)["g"], R(y)["zl"]))), (lambda y: (lambda x: np.interp(x, R(y)["g"], R(y)["zl"] + R(y)["tl"])))
    _sk(w, wc, ok, lambda y: (q[y]["xl"], q[y]["xb"], lo(y), li(y)), group="ctrl", K=16)
    out.append(w)
    run, best = [], []
    for y in ok + [None]:                                    # frente: sólo donde el hueco no lo cierra un cordón de cola
        if y is not None and q[y]["gap"] >= 3.0:
            run.append(y)
        else:
            best, run = max(best, run, key=lambda u: u[-1] - u[0] if len(u) > 1 else 0), []
    if len(best) > 1 and best[-1] - best[0] > 12:
        xm = lambda y: ctl(wc, y, c)["xl"] + t / 2
        f = _strip(wc, f"wing_front_{suf}", [f"Frente del {nm}{tag}"], "wing", "front", best, xm, lambda y: gap(wc, y, xm(y)), f"Dentro del {nm}, de pie, al borde de la ranura.",
                   "Pégala antes que la cara de abajo: cierra el mando por delante.")
        f.span = (best[0], best[-1])
        _sk(f, wc, best, lambda y: (xm(y) - t / 2, xm(y) + t / 2, li(y), lambda x: np.interp(x, R(y)["g"], R(y)["up"] - R(y)["tu"])), group="ctrl", K=1, grid=np.array([0.0, 1.0]))
        out.append(f)
    return out


def _soft(P, r=7.0):
    """Polígono con las esquinas redondeadas (para que no rasgue)."""
    P, out = np.asarray(P, float), []
    n = len(P)
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]
        u, v = (a - b) / max(np.hypot(*(a - b)), 1e-9), (c - b) / max(np.hypot(*(c - b)), 1e-9)
        if u @ v < -0.95:
            out.append(b)
            continue
        k = min(r, 0.4 * np.hypot(*(a - b)), 0.4 * np.hypot(*(c - b)))
        for s in (0.0, 0.25, 0.5, 0.75, 1.0):
            out.append((1 - s) ** 2 * (b + u * k) + 2 * s * (1 - s) * b + s ** 2 * (b + v * k))
    return [list(q) for q in out]


def _windows(wc, y0, y1, ys, ctx):
    """Ventanas en la cara de abajo, entre la última alma y la cola: [(ya, yb, xa(y), xb(y))], lejos de costillas, servos, llaves, tren y montantes."""
    if ((wc.d.get("struts") or {}).get("on")):
        return []
    t, m = wc.t, 14.0
    kl = min(0.45 * wc.L, 100.0)
    block = [(-1.0, kl + 6)] + [(y - t / 2 - 9, y + t / 2 + 9) for y in rib_stations(wc)] + [(y - 38, y + 38) for y in ctx.get("gear_y", {}).get(getattr(wc, "kind", "wing"), [])]
    block += [(a - 66, a + 66) for a, *_ in (wc.__dict__.get("_fwtr") or [])[1:]]
    for c in wc.ctrls:
        s = c.get("servo") or {}
        if s.get("pose") == "flat":
            v = wc.servo_span(c, _trechos(wc))
            block += [(v[0] - 8, v[1] + 8)] if v else []
        elif s.get("on"):
            L = wc.SERVO_MM.get(s.get("size"), wc.SERVO_MM["9g"])[0]
            yc = c["sa"] + s.get("at", 0.5) * (c["sb"] - c["sa"])
            block.append((yc - L / 2 - 16, yc + L / 2 + 16))
        block += [(c["sa"] - 8, c["sa"] + 8), (c["sb"] - 8, c["sb"] + 8)]
    E = [y0 + 8, y1 - 8]
    free, y = [], E[0]
    for a, b in sorted(block):
        if a > y:
            free.append((y, min(a, E[1])))
        y = max(y, b)
    free.append((y, E[1]))
    xa = lambda y: webs(wc, y, *_tr_of(wc, y))[-1] + t / 2 + m
    xb = lambda y: min((_hinge_x(wc, y) or 1e9) - t - m, _raw(wc, y)["xw"] - 8, wc.x_be(y) - m)
    out = []
    for a, b in free:
        n = max(1, int(math.ceil((b - a) / 130.0)))
        for k in range(n):
            u, v = a + (b - a) * k / n + (6 if k else 0), a + (b - a) * (k + 1) / n - (6 if k < n - 1 else 0)
            if v - u >= 40 and min(xb(u) - xa(u), xb(v) - xa(v)) >= 24:
                out.append((u, v, xa, xb))
    return out


def _trechos(wc):
    return [(a, b) for a, b, *_ in wc.__dict__.get("_fwtr") or [(0.0, wc.L)]]


def rib_stations(wc):
    """Dónde van las costillas: raíz, punta, uniones de tramo (a caballo; dos si hay quiebro) y las que falten para no pasar de 230 mm."""
    t = wc.t
    tr = wc.__dict__.get("_fwtr") or [(0.0, wc.L)]
    tip = getattr(wc, "tip", None)
    st = [t / 2, wc.L - t / 2 - (21.0 if tip else 0.0)]
    br = getattr(getattr(wc, "full", None), "breaks", [])
    k = wc.d["wing"].get("kink") if wc.isfw else None
    br = list(br) + ([k["y"]] if k and k.get("on") else [])
    if ft.of(wc):
        st, more = ft.stations(wc, st)
        br += more
    for a, *_ in tr[1:]:
        st += [a - t / 2 - 0.5, a + t / 2 + 0.5] if any(abs(a - y) < 0.5 for y in br) else [a]
    st = sorted(st)
    more = []
    for a, b in zip(st[:-1], st[1:]):
        n = int(math.ceil((b - a) / 230.0))
        more += [a + (b - a) * j / n for j in range(1, n)]
    out = []
    flat = {id(c): wc.servo_span(c, _trechos(wc)) for c in wc.ctrls}
    for y in sorted(st + more):                              # ni en el corte de un mando ni en medio de un servo
        for c in wc.ctrls:
            for e, s in ((c["sa"], -1), (c["sb"], 1)):
                if abs(y - e) < t / 2 + 1.5 and t < y < wc.L - t:
                    y = e + s * (t / 2 + 2)
                    if ft.of(wc) and tip and y > wc.L - t / 2 - 20.5:      # ahí entra la lengüeta de la punta: al otro lado del corte
                        y = e - s * (t / 2 + 2)
            v = c.get("servo") or {}
            if v.get("pose") == "flat":
                a, b = flat[id(c)] or (0.0, 0.0)
                a, b = a - t / 2 - 1.5, b + t / 2 + 1.5
                if a < y < b and t < y < wc.L - 30:
                    y = a if y - a < b - y and a > t else b
            elif v.get("on"):
                yc = c["sa"] + v.get("at", 0.5) * (c["sb"] - c["sa"])
                h = wc.SERVO_MM.get(v.get("size"), wc.SERVO_MM["9g"])[0] / 2 + t / 2 + 3
                if abs(y - yc) < h and t < y < wc.L - 30:
                    y = yc + (h if y >= yc else -h)
        if not out or y - out[-1] > (t + 0.5 if ft.of(wc) else 2 * t):      # (dos cuerpos: donde se estrecha van dos, casi pegadas)
            out.append(float(min(max(y, t / 2), wc.L - t / 2)))
    return out


def rib_parts(wc):
    out = []
    st = rib_stations(wc)
    for j, y in enumerate(st, start=1):
        C = rib_shapes(wc, y, *_tr_of(wc, y))
        nm = "Costilla de raíz" if j == 1 else "Costilla de punta" if j == len(st) else f"Costilla {j}"
        tag = [""] if len(C) == 1 else ["delante", "detrás"] if len(C) == 2 else ["delante", "centro", "detrás"]
        for k, P in enumerate(C):
            r = Part(f"rib_{j}{'abc'[k] if len(C) > 1 else ''}", nm + (f", trozo de {tag[k]}" if tag[k] else ""), "rib", qty=2, where=f"Dentro de cada semiala, a {y:.0f} mm del centro, de pie"
                     + (f" ({tag[k]} del alma)." if tag[k] in ("delante", "detrás") else "."), how="Pégala sobre la cara de abajo antes de cerrar: da la forma del perfil y sirve de plantilla para lijar.")
            r.add("cut", P, closed=True)
            r.glue_mm = 2 * float(np.ptp(P[:, 0]))
            r.role = "rib"
            r.label()
            if hasattr(wc, "world"):
                from mech3d import foam_v3 as v3
                v3._put(r, v3._rib_sol(wc, y, [P]))
            out.append(r)
    return out


def cradles(wc):
    """Cunas para armar sobre la mesa un ala que no es plana por debajo (simétrica, hueca o con reflex): de restos o cartón, no van en el avión."""
    out = []
    for k, y in enumerate((wc.t, wc.L - wc.t), start=1):
        r, c = _raw(wc, y), wc.chord(y)
        x = np.unique(np.r_[np.linspace(0.08 * c, 0.97 * c, 40)])
        z = np.interp(x, r["g"], r["zl"]) if wc.method == "ft_fold" else plate_face(wc, y, x)[1]
        if np.ptp(z - np.interp(x, [x[0], x[-1]], [z[0], z[-1]])) < 0.006 * c:
            return []
        z = z - z.min() + 12.0
        q = Part(f"wing_cradle_{k}", f"Cuna de {'la raíz' if k == 1 else 'la punta'}", "template", qty=1, foam=False, where=f"Sobre la mesa, bajo {'la raíz' if k == 1 else 'la punta'} del ala mientras pega: no va en el avión.",
                 how="Córtala de un resto o de cartón. El ala se apoya en su borde curvo y no se tuerce.")
        q.add("cut", [[x[0], 0], [x[-1], 0]] + [[a, b] for a, b in zip(x[::-1], z[::-1])], closed=True)
        q.label(at=(0.5 * c, 5))
        q.role = "cradle"
        out.append(q)
    return out


def _skin_sols(wc, p, q, y0, y1):
    """Sólidos de la piel para la vista 3D y los encajes."""
    ys = _stations(wc, y0, y1, 40.0)
    R = lambda y: _raw(wc, y)
    I = lambda y, x, k: np.interp(x, R(y)["g"], R(y)[k])
    tl = lambda y, x: np.interp(x, R(y)["g"][R(y)["g"] >= R(y)["xn"]], R(y)["tl"][R(y)["g"] >= R(y)["xn"]])
    tu = lambda y, x: np.interp(x, R(y)["g"][R(y)["g"] >= R(y)["xn"]], R(y)["tu"][R(y)["g"] >= R(y)["xn"]])
    ends = sorted({y0, y1} | {v for c in wc.ctrls for v in (c["sa"], c["sb"]) if y0 < v < y1})
    for a, b in zip(ends[:-1], ends[1:]):
        c = next((c for c in wc.ctrls if c["sa"] - 1e-6 <= a and b <= c["sb"] + 1e-6), None)
        Y = [y for y in ys if a + 0.06 < y < b - 0.06]
        e = 0.0 if c else 0.06
        at = lambda v: any(abs(v - q) < 0.05 for k in wc.ctrls for q in (k["sa"], k["sb"]))      # (un mando que empieza justo en la unión de dos tramos es del otro)
        Y = [a + (e if a > y0 or at(a) else 0)] + Y + [b - (e if b < y1 or at(b) else 0)]
        dbl = c is not None and ctl(wc, 0.5 * (a + b), c) is not None
        xe = (lambda y: wc.hinge_at(c, y) * wc.chord(y)) if c else (lambda y: wc.x_be(y))
        lo, li = (lambda y: (lambda x: I(y, x, "zl"))), (lambda y: (lambda x: I(y, x, "zl") + tl(y, x)))
        uo = (lambda y: (lambda x: np.interp(x, R(y)["g"], _up(wc, y)))) if dbl else (lambda y: (lambda x: I(y, x, "up")))
        ui = lambda y: (lambda x: uo(y)(x) - tu(y, x))

        def us(y):
            """La cara de arriba ya alisada: su canto afilado (FEATHER) baja a 0,2 mm en los últimos LIP mm, como dice el paso de lijar la orilla."""
            xt, f = x_top_end(wc, y), uo(y)
            e = float(tu(y, xt - 0.01))                      # (si acaba grueso, delante de una bisagra, no hay orilla que alisar)
            d = e - 0.2 if 0.2 < e <= FEATHER + 0.5 else 0.0
            return lambda x: f(x) - d * np.clip((np.asarray(x, float) - xt + LIP) / LIP, 0.0, 1.0)
        _sk(p, wc, Y, lambda y: (R(y)["xn"], xe(y) - ((0.5 if dbl else 0.4) if c else 0), lo(y), li(y)), K=22)
        _sk(q, wc, Y, lambda y: (R(y)["xn"], xe(y) - 0.2 if dbl else x_top_end(wc, y), ui(y), us(y)), K=26)
        if c:
            Yc = [min(max(y, a + 0.8), b - 0.8) for y in Y]
            if dbl:                                          # la cara de arriba del mando: misma piel, con la V de la bisagra por dentro
                Q = {y: ctl(wc, y, c) for y in Yc}
                k = max(min(wc.t / max(Q[y]["xt"] - xe(y), 1.0), 0.9) for y in Yc)
                j = 1 - min(LIP / max(Q[y]["xt"] - xe(y), LIP) for y in Yc)
                _sk(q, wc, Yc, lambda y: (xe(y) + 0.2, Q[y]["xt"], bevel_in(wc, y), us(y)), group="ctrl",
                    grid=np.unique(np.r_[np.linspace(0, k, 3), np.linspace(k, 1, 9), max(j, k)]))
            else:
                _sk(p, wc, Yc, lambda y: (xe(y) + 0.4, wc.x_be(y), lo(y), li(y)), group="ctrl", K=6)


# ------------------------------------------------------------------------------------------------------------ piezas: placas
def tramo_plate(wc, y0, y1, i, n, ctx):
    """KFm ligera y maciza lijada: las capas de siempre, sin papel entre ellas."""
    ps = fb._kfm_tramo(wc, y0, y1, i, n, ctx, "kfm2")
    foam = wc.foam
    ys = wc.stations(y0, y1, wc.extra_stations())
    P = fb._plate_P(wc, y0)
    fs = step_at(wc, 0.5 * (y0 + y1))
    solid = wc.tech == "solid"
    top = {q.id.rsplit("_", 1)[0]: q for q in ps}
    base, step, dbl = top["wing"], top["wing_step"], top.get("wing_dbl")
    base.role, step.role = "skin", "step"
    if dbl is not None:
        dbl.role = "dbl"
    if solid:
        base.how = "Capa de abajo. Pega encima la otra y lija las dos juntas con la forma del perfil (usa las plantillas de raíz y punta)."
        step.how = "Capa de arriba. Pégala con el borde de ataque alineado; después se lija todo junto con la forma del perfil."
        for q in (base, step):
            q.name, q.name_mirror = (v.replace("placa inferior kfm", "capa de abajo").replace("capa del escalón", "capa de arriba") for v in (q.name, q.name_mirror))
        base.where, step.where = f"Tramo de {y0:.0f} a {y1:.0f} mm del centro de cada semiala.", "Encima de la capa de abajo, desde el borde de ataque hasta la línea gris."
    if foam["wing_opts"]["peel"]:
        def off(q, f, half=1.0):
            z = q.add("remove", [P(y, 1.0) for y in ys] + [P(y, f * wc.chord(y) - 1.0) for y in ys[::-1]], closed=True, what="paper")
            _lose(q, abs(fb._area(z["pts"])) * half, face_g(foam))
        off(base, fs)
        off(step, fs, 1.0)
        ym = 0.5 * (y0 + y1)
        step.text(*P(ym, 0.7 * fs * wc.chord(ym)), "quita el papel: esta cara va hacia abajo", 2.6)
        if dbl is not None:
            fd = dbl_at(wc)
            _lose(step, sum(0.5 * (wc.chord(a) + wc.chord(b)) * fd * (wc.yp(b) - wc.yp(a)) for a, b in zip(ys[:-1], ys[1:])), face_g(foam))
            off(dbl, fd)
            dbl.how = "Quita el papel de las caras que se tocan (también el de arriba de la capa del escalón, bajo ésta) y pega presionando sobre la mesa."
    rods, y_rod = wc.__dict__.get("rods") or [], wc.__dict__.get("rod_end", 0.0)
    if rods and min(y1, y_rod) - y0 > 25:                    # ranuras de las varillas, por la cara de pegar, hasta el papel de fuera
        Y = [y for y in ys if y < min(y1, y_rod) - 1] + [min(y1, y_rod)]
        for kind, dx, sg in rods:
            q, xr = (step if sg > 0 else base), lambda y: wc.spar_x(y, y0, y1) + dx
            e1, e2 = [P(y, xr(y) - 1.8) for y in Y], [P(y, xr(y) + 1.8) for y in Y]
            q.add("bfold", e1)
            q.add("bfold", e2)
            q.add("remove", e1 + e2[::-1], closed=True, what="foam")
    if solid:                                                # lo que se lija: del alto de las dos capas al perfil, y el papel que se va con ello
        sh = 0.0
        for a, b in zip(ys[:-1], ys[1:]):
            y = 0.5 * (a + b)
            c = wc.chord(y)
            x = np.linspace(0, c, 40)
            u, l_ = plate_face(wc, y, x)
            H = np.where(x <= fs * c, 2, 1) * wc.t
            sh += float(np.trapezoid(np.maximum(H - (u - l_), 0), x)) * (wc.yp(b) - wc.yp(a))
        _lose(base, sh, _foam_mm(foam))
    return ps


def draw(wc):
    return tramo_fold if wc.method == "ft_fold" else tramo_plate


# ------------------------------------------------------------------------------------------------------------ el ala entera
def _area_total(d):
    return max(sum(2 * float(np.trapezoid([s.chord(v) for v in np.linspace(0, 1, 41)], dx=s.L / 40)) for k, s in _surfs(d).items() if k in ac.WING_KINDS), 1.0)


def _surfs(d):
    from mech3d import aircraft_fw as fw
    if fw.is_fw(d):
        w = d["wing"]
        a, b = ac.get_airfoil(w["airfoil"]), ac.get_airfoil(w["tip_airfoil"] or w["airfoil"])
        return {"wing": fw.make_surf(d, {w["airfoil"]: a, w["tip_airfoil"] or w["airfoil"]: b})}
    return ac.surfaces(d)


def _tramos(wc, panels, fit_all=True):
    """Tramos que caben en la plancha. → (tramos, ¿caben?)"""
    dr, out, ok = draw(wc), [], True
    for a, b in panels:
        for n in range(1, 9):
            seg = [(a + (b - a) * j / n, a + (b - a) * (j + 1) / n) for j in range(n)]
            wc._fwtr = seg
            fake = {"warn": lambda *x: None, "dev": []}
            ok = all(fb._tramo_fits(dr(wc, u, v, 0, 2, fake), wc.foam) is not None for u, v in seg)
            if ok:
                break
        out += seg
        if not ok:
            break
    wc._fwtr = out
    return out, ok


def _prepare(wc, panels, ctx, lab):
    """Tramos y varillas; parte la lámina en dos conchas si entera no cabe. → tramos o None."""
    if wc.method == "ft_fold":                               # un mando que acaba a menos de 1 mm del final del ala llega hasta él: esa tirita no se puede cortar
        for c in wc.ctrls:
            for e in ("sa", "sb"):
                c[e] = next((y for q in panels for y in q if 1e-6 < abs(y - c[e]) < 1.0), c[e])
    wc.rods, wc.rod_end, wc.split = [], 0.0, False
    tr, ok = _tramos(wc, panels)
    if not ok and wc.method == "ft_fold" and wc.tech != "shells":
        wc.split = True
        tr, ok = _tramos(wc, panels)
        if ok:
            ctx["warn"]("info", f"{lab}: la lámina entera no cabe en la plancha, así que las dos caras van en piezas separadas.")
    if not ok:
        return None
    if ft.y(wc.d0):
        ft.plan(wc, ctx, lab)
    if wc.method == "ft_fold" or wc.tech == "solid":
        wc.rods, wc.rod_end, wc.st = size_rods(wc.d0, wc, _area_total(wc.d0))
    else:
        wc.st = strength(wc.d0, wc, _area_total(wc.d0))
        if not wc.st["ok"] and wc.foam["wing_opts"]["peel"]:           # las placas viven de su papel: si sin él no llegan, se deja
            wc.foam["wing_opts"] = dict(wc.foam["wing_opts"], peel=False)
            wc.st = strength(wc.d0, wc, _area_total(wc.d0))
    return tr


def _buy_rods(wc, ctx, lab):
    """Varillas a la lista de compras y a la vista 3D; su peso queda en wc.rod_g."""
    wc.rod_g = tube_g = ft.buy(wc, ctx) if ft.of(wc) else 0.0
    if not wc.rods:
        return
    kind = wc.rods[0][0]
    R, n = RODS[kind], 2 * len(wc.rods)
    nu = sum(1 for q in wc.rods if q[2] > 0)
    wc.rod_g = R["g_m"] * n * wc.rod_end / 1000 + tube_g
    ctx["buy"].append(f"{n} varillas Ø3 mm × {wc.rod_end:.0f} mm ({'brocheta de bambú; si no llega, dos solapadas 5 cm' if kind == 'bamboo' else 'carbono'}) para {lab}: {nu} arriba" + (f" y {len(wc.rods) - nu} abajo" if nu < len(wc.rods) else "") + " en cada semiala")
    if "extra3d" in ctx and hasattr(wc, "world"):
        from mech3d import foam_v3 as v3
        L = []
        for u, v, *_ in wc._fwtr:
            e = min(v, wc.rod_end)
            if e - u > 20:
                for _, dx, sg in wc.rods:
                    f = (lambda y, x: float(face(wc, y, x, sg))) if wc.method == "ft_fold" else (lambda y, x: 2 * wc.t if sg > 0 else 0.0)
                    L.append(v3.Rod([wc.world(y, [wc.spar_x(y, u, v) + dx], f(y, wc.spar_x(y, u, v) + dx) - sg * (ROD / 2 + 0.4))[0] for y in (u, e)], ROD / 2))
        ctx["extra3d"].append((f"{wc.kind}_rods", f"Varillas Ø3 · {lab}", "rod", L))


def classic(wc, ctx):
    """Aviones clásicos y alas volantes: tramos, piel, almas, costillas y cunas (las llaves y el diedro los pone foamboard). → (piezas, tramos)"""
    k = wc.d["wing"].get("kink") if wc.isfw else None
    panels = [(0.0, k["y"]), (k["y"], wc.L)] if (k and k.get("on")) else [(0.0, wc.L)]
    tr = _prepare(wc, panels, ctx, "El ala")
    if tr is None and wc.method == "ft_fold":
        ctx["warn"]("warn", "Con esta plancha las caras del ala no caben: se hace en KFm ligera. Con una plancha más grande saldría el perfil.")
        wc.tech, wc.method = "kfm", "kfm2"
        wc.foam["wing_method"] = "kfm2"
        wc.__dict__.pop("_fw_raw", None)
        tr = _prepare(wc, panels, ctx, "El ala")
    if tr is None:
        ctx["warn"]("bad", "Un tramo del ala no cabe en la plancha ni partido en 8: usa planchas más grandes o una cuerda menor.")
        tr = wc._fwtr
        wc.st = strength(wc.d0, wc, _area_total(wc.d0))
    parts = []
    for i, (u, v) in enumerate(tr):
        parts += draw(wc)(wc, u, v, i, len(tr), ctx)
    if wc.method == "ft_fold":
        parts += rib_parts(wc)
    if wc.tech != "kfm":
        parts += cradles(wc)
    _buy_rods(wc, ctx, "el ala")
    _warn(wc, ctx, "El ala")
    return parts, tr


def _g(st):
    """g que aguanta, para leer: con un decimal si redondeado parecería justo lo que se pide."""
    return f"{st['g_max']:.1f}".replace(".", ",") if abs(st["g_max"] - st["g"]) < 1 and abs(st["g_max"] - st["g"]) > 0.04 else f"{st['g_max']:.0f}"


def _weak(st):
    """Por qué no llega, en una frase."""
    if st["bend"] < 1.0:
        return f"según la estimación aguanta unas {_g(st)} g al doblarse y pedimos {st['g']:.0f}."
    if st["twist_deg"] >= 4:
        return f"según la estimación no se rompe, pero la punta se retuerce {st['twist_deg']:.0f}° volando rápido."
    return "según la estimación las dos caras podrían despegarse del alma en un tirón fuerte."


def _warn(wc, ctx, lab):
    st = wc.st
    if not st["ok"]:
        ctx["warn"]("warn", f"{lab}: {_weak(st)} Baja el peso, usa un perfil más grueso o vuela suave.")


def wing_parts_v3(d, foam, kind, surf, F, surfs, ctx):
    """Lo que hace foam_v3.wing_parts, con las técnicas nuevas. → (Wing3, piezas, tramos) o None si esa ala pide un método de antes."""
    from mech3d import foam_v3 as v3
    tech = tech_for(d, foam, kind, surf)
    if tech not in TECHS:
        return None
    lab = ac.surf_names(d, kind)[0]
    foam = dict(foam)
    if tech in FOLD and _too_thin(surf, foam["thickness"]):
        ctx["warn"]("info", f"{lab}: es demasiado fina para dos caras ({_t_root(surf):.0f} mm): se hace maciza y lijada.")
        tech = "solid"
    wc = None
    for te in dict.fromkeys((tech, "kfm")):
        q = v3.Wing3(d, foam, kind, surf, F, surfs, ctx, TECHS[te]["family"])
        q.tech, q.d0, q._sec = te, d, {}
        q.spar_want, q.foam["spar"] = foam["spar"], "foam_box"
        B = q.bounds()
        tr = _prepare(q, list(zip(B[:-1], B[1:])), ctx, lab)
        wc = q
        if tr is not None:
            break
        if te != "kfm":
            ctx["warn"]("warn", f"{lab}: con esta plancha no caben sus caras: se hace en KFm ligera. Con una plancha más grande saldría el perfil.")
    if tr is None:
        ctx["warn"]("bad", f"{lab}: un tramo no cabe en la plancha ni partido en 8: usa planchas más grandes o una cuerda menor.")
        tr, wc.st = wc._fwtr, strength(d, wc, _area_total(d))
    for w in wc.cwarns:
        ctx["warn"]("warn", w)
    parts, nt = [], len(tr)
    mute = dict(ctx, warn=lambda lvl, msg: ctx["warn"](lvl, f"{lab}: {msg[0].lower() + msg[1:]}" if wc.many else msg))
    for i, (u, v) in enumerate(tr):
        ps = draw(wc)(wc, u, v, i, nt + (1 if wc.tip else 0), mute)
        by = {p.role: p for p in ps if p.__dict__.get("role") in ("skin", "top", "step", "dbl")}
        wc.tr.append((u, v, by))
        parts += ps
    if wc.method != "ft_fold":
        v3._wing_sols(wc)
    else:
        parts += rib_parts(wc)
    _buy_rods(wc, ctx, lab.lower())
    parts += v3._tip_plate(wc, ctx) + v3._keys(wc, ctx) + (cradles(wc) if wc.tech != "kfm" else [])
    v3._rename(wc, parts)
    for p in parts:
        p.wing = kind
    wc.pieces = parts
    _warn(wc, ctx, lab)
    return wc, parts, tr


def _t_root(surf):
    xs, zu, zl = surf.af(0.0)
    return float((zu - zl).max()) * surf.chord(0.0)


def _too_thin(surf, t):
    xs, zu, zl = surf.af(0.66)
    return _t_root(surf) < 2 * t + 0.3 or float((zu - zl).max()) * surf.chord(0.66) < 1.5 * t


def setup_classic(wc, d, foam):
    """Pone la técnica en el ala de un avión clásico o un ala volante, si el diseño la pide."""
    if not foam.get("wing_tech"):
        return wc
    tech = tech_for(d, foam, "wing", wc.S)
    if tech not in TECHS:
        wc.method = wc.foam["wing_method"] = tech
        return wc
    if tech in FOLD and _too_thin(wc.S, wc.t):
        tech = "solid"
    wc.foam = dict(foam, wing_method=TECHS[tech]["family"], spar="foam_box")
    wc.spar_want, wc.tech, wc.method, wc.d0 = foam["spar"], tech, TECHS[tech]["family"], d
    return wc


# ------------------------------------------------------------------------------------------------------------ peso y resumen
def part_mass(p, foam):
    """g de una pieza (una copia): plancha menos el papel y la espuma que se quitan, más su cinta de ventanas y su cola."""
    g = p.area() / 1e4 * fb.areal_density(foam) - p.__dict__.get("less_g", 0.0) + p.__dict__.get("tape_dm2", 0.0) * 0.5 if p.foam else 0.0
    return g, p.glue_mm / 1000 * fb.GLUE_G_PER_M


def wing_mass(wc, parts):
    """g de las dos semialas: plancha, cola y varillas (sin plantillas, servos ni cinta de bisagras)."""
    m = sum(sum(part_mass(p, wc.foam)) * p.qty for p in parts if p.foam)
    return m + (wc.rod_g if wc.tech else 0.0)


def info(wc, parts):
    st = {k: v for k, v in wc.st.items()}
    F = [fidelity(wc, f * wc.L) for f in (0.02, 0.45, 0.88)]
    f = max(F, key=lambda q: q["max_pct"])
    f = dict(f, pct=min(q["pct"] for q in F))
    st["text"] = (f"Aguanta unas {_g(st)} g (pedimos {st['g']:.0f})." if st["ok"] else "Se queda corta: " + _weak(st)) + ("" if not st["ok"] else " Es una estimación.")
    n = len(wc.__dict__.get("rods") or [])
    k = wc.rods[0][0] if n else None
    rods = {"kind": k, "n": n, "len_mm": round(wc.rod_end) if n else 0, "up": sum(1 for q in wc.rods if q[2] > 0) if n else 0,
            "text": f"{n} {'brocheta' if k == 'bamboo' else 'varilla'}{'s' if n > 1 else ''}{' de carbono' if k == 'carbon' else ''} Ø3 × {wc.rod_end / 10:.0f} cm por semiala" if n else "Sin varillas"}
    if ft.of(wc):
        rods["tubes"] = ft.short(wc)
    return {"tech": wc.tech, "name": tech_name(wc.tech or wc.method), "fit": f, "strength": st, "rods": rods, "aero": aero(wc), "mass_g": round(float(wing_mass(wc, parts)), 1), "work": work(parts)}


def aero(wc, y=None):
    """Datos de vuelo del perfil CONSTRUIDO y del elegido, por la misma cuenta (perfil delgado; pérdida, con la regla de picasim.py): estimación."""
    from mech3d import aircraft_fw as fw, picasim
    y = 0.4 * wc.L if y is None else y
    U, Lw, _ = built_outline(wc, y)
    c = wc.chord(y)
    x = ac.cosine_grid(121)
    a, zu, zl = wc.af(y)
    out, mid = {}, {}
    for k, u, l_ in (("built", np.interp(x * c, U[:, 0], U[:, 1]) / c, np.interp(x * c, Lw[:, 0], Lw[:, 1]) / c), ("chosen", np.interp(x * c, a, zu) / c, np.interp(x * c, a, zl) / c)):
        T, m = u - l_, 0.5 * (u + l_)
        mid[k] = m
        m = m - np.interp(x, [0, 1], [m[0], m[-1]])
        cam = float(m[np.argmax(np.abs(m))])
        out[k] = {"thick_pct": round(100 * float(T.max()), 2), "camber_pct": round(100 * cam, 2),
                  "cl_max": round(picasim._cl_limits(float(T.max()), cam, False, wc.method == "kfm2" and wc.tech is None and wc.foam["wing_method"] == "flat")[0], 2)}
    ref = [fw.aero(wc.w[q] or wc.w["airfoil"]) for q in ("airfoil", "tip_airfoil")]
    f = y / wc.L
    # la teoría de perfil delgado es lineal: basta la diferencia de línea media, alisada (un escalón o un canto de 1,5 mm no hacen de flap)
    k = (x > 0.02) & (x < 0.96)
    e = np.polyval(np.polyfit(x[k], (mid["built"] - mid["chosen"])[k], 4), x)
    dif = fw._glauert([math.pi * j / 120 for j in range(121)], [float(v) for v in x], [float(v) for v in e - np.interp(x, [0, 1], [e[0], e[-1]])], 120)
    for i, (n, src) in enumerate((("alpha0", "alpha0"), ("cm0", "cm"))):       # lo publicado del perfil más la diferencia de lo construido
        base = ref[0][src] + (ref[1][src] - ref[0][src]) * f
        out["chosen"][n] = round(base, 4)
        out["built"][n] = round(base + dif[i], 4)
    return out


def work(parts):
    ps = [p for p in parts if p.foam]
    cuts = sum(sum(1 for q in p.paths if q["type"] == "cut") for p in ps)
    folds = sum(sum(1 for q in p.paths if q["type"] in ("score",)) + sum(1 for q in p.paths if q["type"] == "remove" and q.get("what") == "foam") for p in ps)
    return {"parts": len(ps), "cuts": cuts, "folds": folds, "glue_m": round(sum(p.glue_mm * p.qty for p in ps) / 1000, 1)}


def summary(W, parts):
    """Campos nuevos de `summary` en /foam: qué técnica lleva cada ala y sus números."""
    ws = {k: w for k, w in W.items() if w.tech}
    own = lambda k: [p for p in parts if getattr(p, "wing", "wing" if p.id.startswith(("wing", "rib_", "key_", "dihedral")) and not p.id.startswith("winglet") else "") == k]
    out = {k: dict(info(w, own(k)), why=recommend(w.d0, w.foam, k, getattr(w, "full", w.S))[1]) for k, w in ws.items()}
    return {"wing_tech": {k: w.tech for k, w in ws.items()}, "wing_info": out}


def step_texts(wc, parts, lab, pads=""):
    """Pasos de armado de un ala con técnica nueva, con los números de pieza de los planos."""
    def pz(*roles):
        t = fb._nums_txt([p.num for p in parts if p.__dict__.get("role") in roles])
        return f" ({t})" if t else ""
    paper, peel, s = wc.foam["paper"], wc.foam["wing_opts"]["peel"], []
    two = any(p.__dict__.get("role") == "top" for p in parts)
    if wc.method != "ft_fold":
        solid = wc.tech == "solid"
        s.append(f"{lab}{pz('skin', 'step', 'dbl')}: " + ("quita el papel de las caras que se tocan (rayado) y " if peel else "") + "pega las capas con el borde de ataque alineado, con peso encima, " + (f"apoyadas en sus cunas{pz('cradle')} para que queden curvas como el perfil." if pz("cradle") else "sobre una mesa plana."))
        if wc.__dict__.get("rods"):
            s.insert(0, f"{lab}: mete las {len(wc.rods)} varillas Ø3 de cada semiala en sus ranuras, por la cara de pegar.")
        s.append(f"{lab}: " + ("lija las dos capas juntas con un taco largo hasta la forma del perfil: redondo delante y afinado detrás." if solid else "lija redondo el borde de ataque y suaviza los escalones. El escalón de arriba es a propósito: así es este perfil." + (" El mando es la misma placa de abajo." if wc.ctrls else "")))
        return s
    s.append(f"{lab}{pz('skin', 'top')}: " + ("quita el papel rayado (si se resiste, humedécelo un poco) y rueda la plancha sobre el canto de la mesa, con el papel hacia fuera, hasta que tome la curva. " if peel else
             "haz los cortes azules hasta el papel de fuera para que tome la curva. ") + ("Quita la espuma del borde de ataque y deja su papel. " if not two else "") + "Lija en cuña los bordes de atrás desde la línea «cuña».")
    if wc.__dict__.get("rods"):
        s.append(f"{lab}: pega las {RODS[wc.rods[0][0]]['name'].replace('brocheta', 'brochetas').replace('varilla', 'varillas')} Ø3 en sus ranuras (" + ("arriba y abajo" if any(q[2] < 0 for q in wc.rods) else "en la cara de arriba") + ").")
    cr = pz("cradle")
    s.append(f"{lab}: " + (f"apoya la cara de abajo en sus cunas{cr}" if cr else "pon la cara de abajo sobre la mesa") + f" y pega de pie el alma{pz('web')}" + (f", el larguerillo{pz('rear')}" if pz("rear") else "") + f" y las costillas{pz('rib')}"
             + (f", y los tacos de los montantes{pads} por dentro" if pads else "") + ".")
    if any(p.__dict__.get("bead") for p in parts):
        s.append(f"{lab}: hacia la punta es tan fina que no cabe el alma: ahí pon un cordón grueso de cola sobre la línea gris, que una las dos caras.")
    s.append(f"{lab}: pega la tira del borde de ataque{pz('nose')} y, cuando enfríe, líjala redonda siguiendo la punta de las costillas.")
    s.append(f"{lab}: cierra con la cara de arriba: cola en el alma, las costillas y la cuña de atrás; aprieta " + ("sobre las cunas" if cr else "contra la mesa") + " hasta que enfríe." + (" El papel libre envuelve el borde de ataque." if not two else " Forra el borde de ataque con cinta."))
    tw = wc.w.get("twist") or 0
    if tw:
        s.append(f"{lab}: antes de que enfríe, pon un calzo de {abs(wc.chord(wc.L) * math.sin(math.radians(tw))):.0f} mm bajo el borde de atrás de la punta: es la torsión que evita que entre en pérdida por la punta.")
    if pz("low"):
        s[0] += " En cada mando, abre la bisagra en la cara de arriba: corte en V a 45° por dentro, sin tocar el papel de fuera. Corta también sus dos extremos."
        s.append(f"{lab}: lija en cuña, por dentro, la cara de abajo de cada mando{pz('low')}, desde la línea «cuña» hasta el borde de atrás.")
        s.append(f"{lab}: con el ala boca abajo, " + (f"pega primero el frente del mando{pz('front')}, de pie, al borde de la ranura, y luego " if pz("front") else "") + f"pega la cara de abajo de cada mando{pz('low')} en su hueco, alineada con el borde de atrás del ala. "
                 "Junto a la bisagra queda una ranura libre, sin cola: es la que deja bajar el mando.")
        s.append(f"{lab}: pon una cinta a lo largo de cada bisagra, por arriba, y mueve el mando: tiene que bajar 25° sin tocar.")
    s.append(f"{lab}: cuando enfríe, alisa con lija fina la orilla de atrás de la cara de arriba: que no quede escalón.")
    if any(p.__dict__.get("tape_dm2") for p in parts):
        s.append(f"{lab}: tapa las ventanas de abajo con cinta de embalar bien estirada.")
    return s


# ------------------------------------------------------------------------------------------------------------ comparar técnicas
_cache, _lock = OrderedDict(), threading.Lock()


def _build(d, foam, kind, tech, S, F):
    """Un ala hecha con una técnica (o con un método de antes) → (wc, piezas, avisos)."""
    ctx = fb._ctx()
    v = ac.is_v3(d)
    f = dict(foam, wing_methods={kind: tech}, wing_tech=tech)
    if tech in OLD:
        f = {k: w for k, w in foam.items() if k not in ("wing_tech", "wing_methods", "wing_opts")}
        f["wing_method"] = tech
    if v:
        from mech3d import foam_v3 as v3
        ctx.update(cg_x=0.0, extra3d=[], W={})
        wc, ps, _ = v3.wing_parts(d, f, kind, S[kind], F, S, ctx)
    else:
        wc = fb.WingCtx(d, f)
        if tech in TECHS:
            setup_classic(wc, d, f)
        else:
            wc.method = tech
        ps, tr = fb.wing_parts(wc, ctx)
        if not wc.tech:
            wc._fwtr = tr
    for p in ps:
        p.clip()
    if not wc.tech:
        wc.d0 = d
        wc.st = strength(d, wc, _area_total(d))
    return wc, ps, ctx["warns"]


def _ok(d, foam, kind, surf, tech, k):
    """¿Sirve esta técnica para este perfil? → (sí/no, frase)"""
    t, T = foam["thickness"], _t_root(surf)
    if ft.y(d) and tech not in FOLD:
        return False, "Con dos cuerpos el ala necesita dos pieles: por dentro pasan los tubos de carbono que los unen."
    if tech in FOLD:
        if _too_thin(surf, t):
            return False, f"No caben dos caras: tu ala mide {T:.0f} mm de grueso y hacen falta {2 * t:.0f}."
        if tech == "reflex" and k["class"] != "reflex":
            return False, "Tu perfil no levanta la cola: no hace falta."
        if tech == "skin" and k["class"] == "reflex":
            return False, "Es la misma piel, pero sin los calzos que levantan la cola: usa «Reflex»."
        return True, {"skin": "Ligera y fiel a tu perfil.", "shells": "Igual de fiel; dos piezas más pequeñas, fáciles de curvar por separado.", 
                      "reflex": "Fiel a tu perfil, con la cola levantada."}[tech]
    if tech == "solid":
        return (True, "La mejor para alas finas: queda maciza y con forma.") if T <= 2 * t + 1 else (False, f"Harían falta más de dos capas ({T:.0f} mm de grueso): pesaría demasiado.")
    return True, "La más fácil de cortar, pero vuela con su propio perfil, no con el que elegiste."


def advise(raw):
    """Respuesta de POST /api/plane/foam/wings (contrato en docs/avion/specs/interfaz_wings.md)."""
    d, foam = fb.design_and_foam(raw)
    F = raw.get("foam") if isinstance(raw.get("foam"), dict) else {}
    asked = "wing_tech" in foam
    if not asked:                                            # un diseño de antes: se comparan igual las técnicas nuevas
        foam = params(dict(F, wing_method="auto"), dict(foam))
        foam["wing_tech"] = None
    key = hashlib.sha1(json.dumps([d, foam], sort_keys=True).encode()).hexdigest()[:16]
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    S, v = _surfs(d), ac.is_v3(d)
    Fu = ac.make_fus(d) if v else None
    out, tot, was = [], 0.0, 0.0
    old = fb.foam_params(dict(raw, foam={k: q for k, q in F.items() if k not in ("wing_method", "wing_methods", "wing_opts")}))["wing_method"]
    for kind in ac.WING_KINDS:
        if kind not in S:
            continue
        s = S[kind]
        k = classify(s.afr)
        rec, why = recommend(d, foam, kind, s)
        want = (foam["wing_methods"].get(kind) or foam["wing_tech"]) if asked else foam["wing_method"]
        cho = rec if want == "auto" else want

        def option(tech, cutit=True):
            wc, ps, _ = _build(d, foam, kind, tech, S, Fu)
            q = info(wc, ps)
            y = 0.4 * wc.L
            r = {"id": tech, "name": tech_name(tech), "short": TECHS[tech]["short"] if tech in TECHS else "", "level": TECHS[tech]["level"] if tech in TECHS else 2, "ok": True, "reason": "", "recommended": tech == rec,
                 **{a: q[a] for a in ("mass_g", "fit", "strength", "rods", "aero", "work")}, "built_as": wc.tech or wc.method}
            if tech == "solid":
                r["_miss"] = max([float(np.ptp([np.interp(wc.hinge_at(c, v) * wc.chord(v), a_, z) for z in (zu_, zl_)])) - wc.t for c in wc.ctrls for v in np.linspace(c["sa"], c["sb"], 5) for a_, zu_, zl_ in (wc.af(v),)], default=0.0)
            r["section"] = cut(wc, y, wc.__dict__.get("rods") if y < wc.__dict__.get("rod_end", 0) else None)
            return r
        before = option(old)
        opts, no = [], []
        for tech in TECHS:
            ok, why_ = _ok(d, foam, kind, s, tech, k)
            if ok:
                o = option(tech)
                o["reason"] = why_
                if tech == "solid" and o.pop("_miss") > 1.0 and rec != "solid":      # (un diseño guardado con ella sigue saliendo: `now`, abajo)
                    o.update(ok=False, reason="Detrás de la bisagra queda una sola capa: el mando saldría más fino que el ala, con un escalón.")
                    no.append(o)
                    continue
                if o["built_as"] != tech:
                    o.update(ok=False, reason="Con esta plancha sus piezas no caben: prueba con una más grande.")
                    no.append(o)
                    continue
                o["work"]["before"] = before["work"]
                opts.append(o)
            else:
                no.append({"id": tech, "name": tech_name(tech), "short": TECHS[tech]["short"], "level": TECHS[tech]["level"], "ok": False, "reason": why_, "recommended": False})
        opts.sort(key=lambda o: (not o["recommended"], not o["strength"]["ok"], -o["fit"]["pct"] // 5, o["mass_g"]))
        now = next((o for o in opts if o["id"] == cho), None) or (before if cho == old else option(cho))
        now.pop("_miss", None)
        tot += now["mass_g"]
        was += before["mass_g"]
        a = s.afr
        out.append({"kind": kind, "name": ac.surf_names(d, kind)[0] if v else "Ala", "span": round(2 * s.L), "chord": [round(s.chord(0.0), 1), round(s.chord(1.0), 1)], "airfoil": {"id": a["id"], "name": a["name"], **k},
                    "chosen": cho, "manual": want != "auto", "recommended": rec, "why": why, "before": before, "options": opts + no})
    res = {"version": 1, "hash": key, "thickness": foam["thickness"], "board": fb.material_name(foam), "density_g_dm2": round(fb.areal_density(foam), 2), "surfaces": out,
           "total": {"mass_g": round(tot, 1), "before_g": round(was, 1), "saved_pct": round(100 * (1 - tot / max(was, 1e-6)))}}
    with _lock:
        _cache[key] = res
        while len(_cache) > 24:
            _cache.popitem(last=False)
    return res


def advise_json(raw):
    return json.dumps(advise(raw), ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def built_profile(raw, kind="wing", y=None):
    """Perfil CONSTRUIDO (no el teórico) de un ala de foamboard en la estación y (mm; por defecto al 40 %): (x, zu, zl) en fracciones de cuerda."""
    d, foam = fb.design_and_foam(raw)
    S = _surfs(d)
    tech = tech_for(d, foam, kind, S[kind]) if foam.get("wing_tech") else foam["wing_method"]
    wc, _, _ = _build(d, foam, kind, tech, S, ac.make_fus(d) if ac.is_v3(d) else None)
    y = 0.4 * wc.L if y is None else y
    U, Lw, _ = built_outline(wc, y)
    c = wc.chord(y)
    x = ac.cosine_grid(121)
    return x, np.interp(x * c, U[:, 0], U[:, 1]) / c, np.interp(x * c, Lw[:, 0], Lw[:, 1]) / c
