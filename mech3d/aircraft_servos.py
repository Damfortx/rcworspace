"""Dónde va cada servo de un avión SIN «Servos y mandos» puestos, lo que pesan con sus varillas, y que la batería y ellos no caigan en el mismo sitio:
la misma cuenta que app/static/plane/equipo_servos.js (si cambias una, cambia la otra; docs/avion/tests/equipo/ las compara).
Los sitios salen de radio_links.auto_radio, guardados por tipo en app/static/plane/data/equipo.json."""
import json
import math
import os
import re

from mech3d import aircraft as ac
from mech3d.aircraft_mio import version

PESO = {"3.7g": 3.7, "5g": 5, "9g": 9, "9g_metal": 13.5, "12g": 12.5, "17g": 17, "std": 40, "8mm": 8}          # (data/servos.json)
OREJA = {"3.7g": 14, "5g": 13.5, "9g": 16, "9g_metal": 16, "12g": 16.5, "17g": 20, "std": 27, "8mm": 12}       # medio largo con orejas
AIRE = 3                                                         # lo que se deja hasta la batería
_t = {}


def _tabla(raw):
    if not _t:
        with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "equipo.json"), encoding="utf-8") as f:
            _t.update(json.load(f))
    a = (raw or {}).get("assist")
    a = a if isinstance(a, dict) else {}
    return (version(a) >= 2 and _t.get("t2", {}).get(a.get("type"))) or _t["t"].get(a.get("type")) or {}      # t2: con las medidas de fábrica de ahora


def _sup(r):
    return r[1].split(".")[0]


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def filas(d, raw, foam, tubos):
    from mech3d import aircraft_equilibrio as eq
    M, out = float(d["mass"]["target_g"]), []
    L = [r[:5] + ["9g_metal", r[6]] if len(r) > 7 and M < r[7] else r for r in _tabla(raw).get("f" if foam else "p", [])]      # (los servos grandes, sólo desde cierto peso)
    for k, n in eq._ctrls(d, raw):
        q, can = [r for r in L if _sup(r) == k], eq._canard(d, k)
        for i in range(n):
            r = q[i] if i < len(q) and (q[i][0] == "f") == can else ["f", f"{k}.c{i}.R", -0.6, 0, 0.5, "9g"] if can else ["w", f"{k}.c{i}.R", 0.54 if foam else 0.38, 0.7, 0, "9g"]
            out.append(r[:6] + [1 if r[0] == "f" else 2])
    t = d.get("tail") or {}
    vt, two = t.get("type") in ("v", "inv_v"), t.get("type") in ("twin", "h") or (t.get("type") == "none" and float(t.get("fins") or 1) >= 1.5)
    turbina = ((raw or {}).get("engines") or {}).get("layout") == "edf"
    for k, c in (("htail", "elevator"), ("vtail", "rudder")):
        if not (d[k]["on"] and d[k][c]["on"]):
            continue
        dos = vt if k == "htail" else two
        nr = lambda r: 1 if r[0] == "f" else (r[6] if len(r) > 6 else 2 if dos else 1)
        q = [r for r in L if _sup(r) == k]
        n = sum(nr(r) for r in q)
        if q and (q[0][0] == "t" or not tubos) and (n == (2 if dos else 1) or (k == "htail" and n == 2 and turbina)):
            out += [r[:6] + [nr(r)] for r in q]
            continue
        m = "t" if tubos or (dos and k == "vtail" and not ac._twin().y(d)) else "f"      # (dos cuerpos: un timón en cada uno, dentro)
        out += [[m, f"{k}.{c}.{'L' if i else 'R'}", 0.45 if m == "t" else 0.47, 0, 0, "5g" if m == "t" else "9g", 2 if m == "t" and dos else 1] for i in range(2 if m == "f" and dos else 1)]
    return out


def _varilla(ln):
    c = ln > 230
    D = (2 if ln <= 330 else 3 if ln <= 640 else 4) if c else 1.5
    return math.pi * D * D / 4 * ln * (1.6e-3 if c else 7.85e-3) + (0.8 if c else 0)


def _suelto(r):
    return r[0] == "f" and _sup(r) not in ("wing2", "wing3")


def _en_fus(d, r):
    return d["wing"]["x"] + r[2] * d["wing"]["root_chord"]


def _plan(d, k):
    from mech3d import aircraft_aero as aa
    p = aa.plan_v(d[k]) if k == "vtail" else aa.plan(d[k])
    return p["x25"] - 0.25 * p["mac"], p["mac"]


def _medio(d, F):
    L = [_en_fus(d, r) for r in F if _suelto(r)]
    return sum(L) / len(L) if L else None


def masas(d, raw, E, kind, tubos, x=None):
    """[(g, X)] de servos, varillas y cuernos. x = centro de los sueltos del fuselaje, si no van donde la tabla."""
    F, out = filas(d, raw, kind == "foamboard", tubos), []
    c, M = _medio(d, F), float(d["mass"]["target_g"])
    a = (raw or {}).get("assist")
    mio = a.get("mio") if isinstance(a, dict) else None
    propio = isinstance(mio, dict) and isinstance(mio.get("s"), (list, tuple))
    for r in F:
        m, k, tipo, n = r[0], _sup(r), r[5], r[6]
        xle, mac = _plan(d, k)
        g = min(E["servo_g"], 7.5) if m != "f" and re.match("[35]", tipo) and M > 650 else PESO[tipo] if not propio and PESO.get(tipo, 0) > 1.4 * E["servo_g"] else E["servo_g"]
        t0, xc = _en_fus(d, r) if m == "f" else xle + r[2] * mac, xle + 0.72 * mac
        X = t0 + x - c if x is not None and _suelto(r) else t0
        out += [(n * g, X), (n * 1.3, xc)]
        if m == "f":
            out.append((_varilla(abs(xc - X)), (X + xc) / 2))
    return out


def variador(L, W):
    """L = [(g, X del motor), (g, X de su variador), …]. {x, n, k (g·mm)} si, puesto junto al motor, el CG se iría más de 3 mm hacia atrás; si no, None."""
    T, V = L[::2], L[1::2]
    k = sum(g * (t[1] - x) for t, (g, x) in zip(T, V))
    if not V or k / W <= 3:
        return None
    return {"x": sum(x for _, x in V) / len(V), "n": len(V), "k": k}


# ------------------------------------------------------------------ que la batería y los servos no caigan en el mismo sitio
def bloque(d, raw, foam, tubos):
    """Los servos sueltos del fuselaje, como un bloque: {x, a, b, len, w, h, tope}; None si no hay."""
    if d.get("type") == "flying_wing" or not d["fuselage"]["on"]:
        return None
    F = filas(d, raw, foam, tubos)
    L = [r for r in F if _suelto(r)]
    if not L:
        return None
    x = _medio(d, F)
    v = [(_en_fus(d, r) - x, OREJA.get(r[5], 16)) for r in L]
    a, b = max(r - q for q, r in v) + AIRE, max(q + r for q, r in v) + AIRE
    tope = min(xle + 0.72 * mac for xle, mac in (_plan(d, _sup(r)) for r in L)) - 60 - (b - AIRE)
    return {"x": x, "a": a, "b": b, "len": a + b - 2 * AIRE, "w": 28 if len(L) > 1 else 13, "h": 26, "tope": tope}


def carril(s, Z):
    c = (s["a"] - s["b"]) / 2
    return [(p + c, min(q + c, s["tope"])) for p, q in Z if min(q + c, s["tope"]) >= p + c]


def aparta(s, x, xb, L, Z):
    """x si no toca la batería; si la toca, justo detrás o justo delante, donde menos haya que correrlos; None si no caben en ningún lado."""
    lo, hi = xb - L / 2, xb + L / 2
    if x - s["a"] >= hi - 0.01 or x + s["b"] <= lo + 0.01:
        return x
    v = None
    for p, q in Z:
        for w in (max(p, hi + s["a"]), min(q, lo - s["b"])):
            if p <= w <= q and (w >= hi + s["a"] or w <= lo - s["b"]) and (v is None or abs(w - x) < abs(v - x) - 0.01):
                v = w
    return v


def quita(Z, O, L=0.0):
    """Los tramos Z del centro de algo de largo L, sin lo que tapan los obstáculos O."""
    for p, q in O:
        u, v, T = p - L / 2, q + L / 2, []
        for a, b in Z:
            if v <= a or u >= b:
                T.append((a, b))
            else:
                T += [(a, u)] * (u >= a) + [(v, b)] * (v <= b)
        Z = T
    return Z


def puestos(L):
    """Lo que ocupan los servos del fuselaje puestos en «Servos y mandos»."""
    out = []
    for s in L or []:
        if s.get("mount") == "fuselage" and s.get("pos"):
            e = OREJA.get(s.get("type"), 16) + AIRE
            out.append((float(s["pos"]["x"]) - e, float(s["pos"]["x"]) + e))
    return out


# ------------------------------------------------------------------ lo que movió la persona
def firma(raw, kind):
    a, f, w = raw.get("assist"), raw.get("fuselage") or {}, raw.get("wing") or {}
    n = lambda v: str(math.floor((_num(v) or 0) * 10 + 0.5))
    return "|".join([(a.get("type") or "") if isinstance(a, dict) else "", kind, n(f.get("length") if f.get("on", True) else 0), n(w.get("x")), n(w.get("root_chord"))])


def movido(raw, kind):
    """X de los servos del fuselaje si la persona los corrió en ESTE avión; None si no, o si el avión cambió después."""
    b = (raw or {}).get("balanceLab")
    s = b.get("servos") if isinstance(b, dict) else None
    return _num(s.get("x")) if isinstance(s, dict) and b.get("de") == firma(raw, kind) else None
