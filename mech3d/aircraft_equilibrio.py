"""EL EQUILIBRIO, la misma cuenta que app/static/plane/equilibrio.js + sizing3.js `balance` (si cambias una, cambia la otra; docs/avion/tests/test_equilibrio.py
las compara). La usan el LEEME del ZIP de impresión, los planos, el PDF y la guía de foamboard: dicen la batería y el plomo que dice la página.

`equilibrio(d, raw, items, kind)`: d = diseño normalizado; raw = el crudo (lleva `assist.type`); items = [(g, X, clase)] de lo que se hace: piezas impresas con
su peso y centro de verdad, o `foam_items()` con lo que pesa cada cosa de los planos. En balsa la cuenta es la de balsa_mass.py. mm y g; X desde el morro.
"""
import json
import math
import os

import numpy as np

from mech3d import aircraft as ac, aircraft_servos
from mech3d.aircraft_mio import PROPIO, capacidad, con_mio, mio_de, tipo

MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000, 6000]
ESC_A = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100, 120]
SERVO_G = {"5g": 5.5, "9g": 9.5, "mg90": 13.4}
EDFS = ((40, 330, 170, 3, 38), (50, 700, 420, 4, 62), (64, 1300, 800, 4, 112), (70, 1900, 1250, 4, 150), (80, 2900, 1900, 6, 235), (90, 4000, 2700, 6, 330))   # Ø, empuje, W, celdas, g
MOTORS = {"nose": 1, "pusher": 1, "pylon": 1, "twin": 2, "quad": 4, "edf": 1, "edf_pods": 2, "none": 0}
DESCARGA = 30                                                   # una batería más pequeña no puede dar más de tantas veces su capacidad
GAP = 1.0                                                       # aire a cada lado de la batería
LIBRE = {"wkg": 150, "thr": 0.45, "minutes": 8, "prop": 0.25}   # avión clásico sin tipo elegido
_types = {}


def _R(v, k=1):
    return math.floor(v / k + 0.5) * k                          # Math.round


def _clamp(v, a, b):
    return min(max(v, a), b)


def type_of(raw):
    if not _types:
        with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "types.json"), encoding="utf-8") as f:
            _types.update({t["id"]: t for t in json.load(f)["types"]})
    a = (raw or {}).get("assist")
    return tipo(_types.get(a.get("type") if isinstance(a, dict) else None), a) or {}


def pila(cells, mAh):
    wide = 1.35 if cells > 4 else 1
    w, h = _R(30 + 0.002 * mAh * wide), _R(6.5 * min(cells, 4) * wide + 0.0015 * mAh)
    return {"cells": cells, "mAh": mAh, "g": _R(0.028 * mAh * cells + 6), "w": w, "h": h, "len": _R(_clamp(3800 * mAh * cells * 3.7 / 1000 / (w * h), 40, 200))}


def _ctrls(d, raw):
    """Mandos de cada ala encendida: [(superficie, cuántos servos por lado)], como los lee la página (del diseño crudo)."""
    out = []
    for k in ("wing", "wing2", "wing3"):
        if k == "wing" or (d.get(k) or {}).get("on"):
            w = (raw or {}).get(k) or d[k]
            c = w.get("controls")
            out.append((k, len(c) if isinstance(c, list) else int(bool((w.get("ailerons") or {}).get("on")))))
    return out


def _canard(d, k):
    return k == "wing2" and (d.get(k) or {}).get("role") == "canard"


@con_mio
def elec(d, raw):
    """Motor, variador, batería, servos y receptor (= electronics de sizing.js en los clásicos y electronics3 de sizing3.js en los demás)."""
    T, M, b = type_of(raw), float(d["mass"]["target_g"]), float(d["wing"]["span"])
    v3, kg = ac.is_v3(d), max(0.05, M / 1000)
    if not v3:
        T = {**T, **LIBRE} if "wkg" not in T else T
        P = kg * T["wkg"]
        cells = 2 if not P or P < 90 else 3 if P < 450 else 4
        V = 3.7 * cells
        need = P * T["thr"] * (T["minutes"] / 60) / V / 0.8 * 1000 if P else 250 + 0.4 * M
        mAh = capacidad(T, MAH if T.get("pila") else MAH[:-1], need, cells, M, 1, b)
        inch = _clamp(_R(T["prop"] * b / 25.4 * 2) / 2, 4, 18) if P else 0
        mm = _R(inch * 25.4)
        amps = next((a for a in ESC_A[:-1] if a >= P / (V * 0.9) * 1.3), 120) if P else 0
        s = SERVO_G["5g" if M <= 450 else "9g" if M <= 2000 else "mg90"] + 2
        return {"P": _R(P), "nm": 1 if P else 0, "batt": pila(cells, mAh), "motor_g": _R(12 + 0.25 * P) if P else 0, "prop_g": _R(0.00025 * mm * mm + 2) if P else 0, "esc_g": _R(4 + 0.7 * amps) if P else 0,
                "rx_g": 8, "wires_g": _R(0.03 * M), "servo_g": s, "nServo": 4}
    lay = ((raw or {}).get("engines") or {}).get("layout") or ("none" if (((raw or {}).get("fuselage") or {}).get("firewall") or {}).get("on") is False else "nose")
    nb = 2 if ac._twin().y(d) else 1                             # dos cuerpos: un motor y una batería en cada uno
    nm, edf = MOTORS.get(lay, 1) * nb, lay in ("edf", "edf_pods")
    P, cells, F, thr, mins = 0.0, 2, None, T.get("thr") or 0.45, T.get("minutes") or 8
    if edf:
        F = next((e for e in EDFS if e[1] >= (T.get("tw") or 0.75) * M / nm), EDFS[-1])
        P, cells = F[2] * nm, F[3]
        thr = T["thr"] if T.get("thr") and T.get("prop") == 0 else 0.62
        mins = mins if T.get("prop") == 0 else 4
    elif nm:
        P = kg * (T.get("wkg") or 160)
        cells = 2 if P / nb < 90 else 3 if P / nb < 450 else 4
    V = 3.7 * cells
    need = (P * thr * (mins / 60) / V / 0.8 * 1000 if P else 500 + 0.8 * M) / nb
    mAh = capacidad(T, MAH, need, cells, M, nb, b)
    Pm = P / nm if nm else 0
    prop0 = T["prop"] if T.get("prop") and nm and not edf and T.get("engines") == lay else {"nose": 0.24, "pusher": 0.2, "pylon": 0.17, "twin": 0.165, "quad": 0.1}.get(lay, 0.2)
    prop0 *= 0.72 if nb == 2 and not T.get("twin") else 1
    mm = _R(_clamp(_R(prop0 * b / 25.4, 0.5), 4, 18) * 25.4) if nm and not edf else 0
    amps = next((a for a in ESC_A if a >= Pm / (V * 0.9) * 1.3), 120) if nm else 0
    ns = sum(n * (1 if _canard(d, k) else 2) for k, n in _ctrls(d, raw))
    vt, two = (d.get("tail") or {}).get("type") in ("v", "inv_v"), int((d.get("tail") or {}).get("fins") or 1) == 2
    ns += (2 if vt else 1) * bool(d["htail"]["on"] and d["htail"]["elevator"]["on"]) + (2 if two else 1) * bool(d["vtail"]["on"] and d["vtail"]["rudder"]["on"])
    return {"P": _R(P), "nm": nm, "nb": nb, "batt": pila(cells, mAh), "motor_g": F[4] if F else _R(10 + 0.23 * Pm) if nm else 0, "prop_g": _R(0.00025 * mm * mm + 2) if mm else 0, "esc_g": _R(4 + 0.7 * amps) if nm else 0,
            "rx_g": 8, "wires_g": _R(0.03 * M + (10 * nm if nm > 1 else 0)), "servo_g": SERVO_G["5g" if M <= 450 else "9g" if M <= 2200 else "mg90"] + 2, "nServo": ns}


def _tube(D):
    return 0.0010 * D * D if D <= 4 else 0.00155 * math.pi / 4 * (D * D - (D - 2) * (D - 2))


def _plan(d, k):
    from mech3d import aircraft_aero as aa
    p = aa.plan(d[k])
    return p["x25"] - 0.25 * p["mac"], p["mac"]


def _wings(d):
    return ["wing"] + [k for k in ("wing2", "wing3") if (d.get(k) or {}).get("on")]


def hardware(d, raw, F, surfs, spars=True):
    """Largueros, tubos de cola y alambre del tren: [(g, X, clase)] (= hardware de sizing3.js)."""
    from mech3d import aircraft_body as B
    out = []
    for k in _wings(d) + ["htail"] * bool(d["htail"]["on"]):
        for s in (((raw or {}).get(k) or d[k]).get("spars") or []) if spars else []:
            x, mac = _plan(d, k)
            out.append((d[k]["span"] * (s.get("end") or 1) * _tube(s["d"]), x + (s.get("pos") or 0.28) * mac, "spar"))
    out += [(g, x, "pin") for g, x in ac._mnd().rod_items(d)] if spars else []      # varillas de las bisagras de los mandos impresos
    if not ac.is_v3(d):
        return out
    b = B.boom_data(d, F, surfs)
    if b:
        out.append((b["sides"] * (b["x1"] - b["x0"]) * _tube(b["d"]), (b["x0"] + b["x1"]) / 2, "tube"))
    g = B.gear_layout(d, F, surfs)
    for w in (g or {}).get("wheels", []):
        if w.get("axle"):                                       # pata plana: impresa (va con las piezas); aquí sólo sus tornillos y tuercas
            out.append((2 * (0.09 * g["plate"]["bolt"] + 2.0), w["x"], "wire"))
            continue
        ln = sum(float(np.linalg.norm(np.diff(np.array(q, float), axis=0), axis=1).sum()) for q in (w["leg"], w.get("leg2")) if q)
        out.append(((2 if w["id"] == "wheel_R" or F.ty else 1) * ln * 0.0062 * d["gear"]["wire_d"] ** 2, w["x"], "wire"))
    return out


# ------------------------------------------------------------------------------------------------------------ dónde cabe la batería
def _half(F, X, z):
    if hasattr(F, "half_w"):
        return F.half_w(X, z)
    a, b = F.ab(X)
    u = abs(z - F.zc(X)) / max(b, 1e-6)
    return a * (1 - u ** F.n) ** (1 / F.n) if u < 1 else 0.0


def sitio(d, F, surfs, B, wall):
    """[(adelante, atrás)…] del centro de la batería: ancho y alto por dentro del fuselaje, sin el ala que lo cruza (= sitio de equilibrio.js)."""
    from mech3d import aircraft_body as bd
    L, ln = F.Ln, B["len"]
    lay = (d.get("engines") or {}).get("layout", "nose") if ac.is_v3(d) else "nose"
    if getattr(F, "kind", "") == "profile":
        return [(30 + ln / 2, max(60, 0.5 * L))]
    T = bd.edf_data(d, F) if ac.is_v3(d) else None
    x0 = 18.0 if lay == "nose" and d["fuselage"]["firewall"]["on"] else 6.0
    x1 = min(L - 30 if lay == "pusher" else 0.72 * L, T["x"] - 12 if T else 1e9)
    cua = d["wing"]["x"] - 11 if wall > 2.5 and d["fuselage"].get("kind") == "tube_jet" else None      # reactor de tubo en foamboard: la batería pasa por la ventana de la cuaderna de delante del ala, y justa por encima de ella
    W = [(s, float(s.wpoint(0.0, 0.0)[0]), float(s.wpoint(0.0, 1.0)[0])) for k, s in surfs.items() if k in ("wing", "wing2", "wing3")]

    from mech3d import aircraft_twin as tw
    man = d["cuts"].get("fuselage", []) if wall < 2.5 and d["fuselage"].get("kind") in tw.NEW and d["print"]["joint"] == "tenon" else []      # el manguito de cada junta estrecha el hueco (sólo en los cuerpos nuevos)
    al = 1.5 if man else 2.5 if cua is not None else 0.0                                      # y el asiento impreso del ala, por arriba y por abajo

    def hueco(X, bw, bh, wall=wall):
        if any(c - 3 <= X <= c + d["print"]["tenon_len"] + 3 for c in man):
            wall += 2.8
        if cua is not None and abs(X - cua) <= 5:
            wall += 3.0
        half = F.ab(X)[1]
        lo0, hi0 = F.zc(X) - half + wall, F.zc(X) + half - wall
        Z = [(lo0, hi0)]
        for s, a, b in W:
            u = (X - a) / (b - a)
            if 0 <= u <= 1:
                zl, zu = float(s.wpoint(0.0, u, -1)[2]) - al, float(s.wpoint(0.0, u, 1)[2]) + al
                Z = [q for p, r in Z for q in ([(p, r)] if zu <= p or zl >= r else [(p, zl), (zu, r)])]
        for a, b in Z:
            if b - a >= bh + GAP:
                m = _clamp((lo0 + hi0) / 2, a + (bh + GAP) / 2, b - (bh + GAP) / 2)
                if min(_half(F, X, m - bh / 2), _half(F, X, m + bh / 2), _half(F, X, m)) - wall >= bw / 2 + GAP:
                    return True
        return False
    out, a, n = [], None, math.floor((x1 - x0) / 4)
    for i in range(n + 2):
        X = x0 + 4 * i
        ok = i <= n and (hueco(X, B["w"], B["h"]) or hueco(X, B["h"], B["w"]))       # plana o de canto
        if ok and a is None:
            a = X
        if not ok and a is not None:
            if X - 4 - a >= ln:
                out.append((a + ln / 2, X - 4 - ln / 2))
            a = None
    return out


def solos(d):
    """«Servos y mandos» los puso solo y nadie los ha movido (radio.auto): la cuenta es la de antes de ponerlos, y así hay UNA cifra de peso y de plomo (= solos de equipo_servos.js)."""
    a = d["radio"].get("auto") if isinstance(d.get("radio"), dict) else None
    return isinstance(a, str) and bool(a)


def _peso(d, raw, servo_g, m, tipo):
    """Lo que pesa un servo en la cuenta, esté puesto o no (m = f fuselaje, w ala, t cola): lo mismo que aircraft_servos.masas y pesoServo de equipo_servos.js."""
    a = (raw or {}).get("assist")
    mio = a.get("mio") if isinstance(a, dict) else None
    propio, P = isinstance(mio, dict) and isinstance(mio.get("s"), (list, tuple)), aircraft_servos.PESO.get(tipo, 0)
    return min(servo_g, 7.5) if m != "f" and str(tipo)[:1] in "35" and float(d["mass"]["target_g"]) > 650 else P if not propio and P > 1.4 * servo_g else servo_g


def _servos(d, kind, foam=None, peso=None):
    """([(g, X)] de los que la persona movió en «Servos y mandos», [lo que ocupan los del fuselaje]), o None si el diseño no lleva o van donde los puso el taller.
    peso(m, tipo): lo que pesa cada servo en esta cuenta."""
    if not d.get("radio") or solos(d):
        return None
    from mech3d import radio_links as rl
    try:
        res = rl.check(dict(d, _foam=foam) if foam else d, kind)
        T = {s["id"]: ("f" if s["mount"] == "fuselage" else "w" if s["mount"] == "wing" else "t", s["type"]) for s in res["servos"]} if res and peso else {}
        return ([(peso(*T[m["id"]]) if m["id"] in T else m["g"], m["x"]) for m in res["masses"]], aircraft_servos.puestos(res["servos"])) if res else None
    except Exception:
        return None


def _poco(lead, M, cg, cg_max):
    """Menos del 0,5 % del peso y ya dentro del intervalo: la cuenta no da para pedir 1 o 2 g."""
    return 0 < lead < 0.005 * M and cg <= cg_max


def equilibrio(d, raw, items, kind="print3d", foam=None, servos=None):
    """→ {ok, x, bmin, bmax, cabe, ballast, aft, cg, cg_min, cg_max, cg_got, mass_g, batt, otra, fw, le}"""
    from mech3d import aircraft_body as B, aircraft_fw as fw
    st = ac.flight_stats(d)
    if d.get("type") == "flying_wing":
        if kind == "foamboard":
            d = fw.en_espuma(d, raw)
        return _volante(dict(d, _foam=foam) if foam and d.get("radio") else d, st, items, kind != "foamboard")
    F, S, E = ac.make_fus(d), ac.surfaces(d), elec(d, raw)
    b, xw, cr = d["wing"]["span"], d["wing"]["x"], d["wing"]["root_chord"]
    v3, wall = ac.is_v3(d), foam["thickness"] if foam else d["fuselage"]["wall"]
    L = F.Ln if F is not None else 0.8 * b
    parts = [(float(q[0]), float(q[1])) for q in items] + [(g, x) for g, x, _ in hardware(d, raw, F, S, kind != "foamboard")]
    zone = (lambda q: sitio(d, F, S, q, wall)) if F is not None else (lambda q: [])
    e, q0 = d.get("engines") or {}, E["batt"]
    # motores y variadores
    wide = _ancho(d, F, q0) if F is not None else (xw, xw + cr)
    ln, mot = (e.get("motor_len") or 26) if v3 else _clamp(aircraft_servos._num(((raw or {}).get("engines") or {}).get("motor_len")) or 26, 8, 90), []
    m = B.nose_motor(d, F) if v3 else {"face": 0.0, "dir": -1} if F is not None and d["fuselage"]["firewall"]["on"] else None
    back = bool(m) and m["dir"] > 0
    nb = E.get("nb", 1)
    if m:
        mot += [m["face"] + m["dir"] * ln / 2] * nb
    for n in B.nacelles(d, F, S) if v3 else []:
        x = n["x"] + 0.45 * n["N"] if n["kind"] == "edf" else n["x"] + n["N"] + ln / 2 if n.get("push") else n["x"] - ln / 2
        mot += [x] * n["sides"]
    T = B.edf_data(d, F) if v3 else None
    if T:
        mot.append(T["x"] + T["len"] / 2)
    for x in mot:
        parts += [(E["motor_g"] + E["prop_g"], x), (E["esc_g"], max(30, 0.35 * xw) if m and not back else wide[0] + 0.35 * max(0, x - wide[0]))]
    mots = parts[len(parts) - 2 * len(mot):]
    parts += [(E["rx_g"], _clamp(xw + 0.3 * cr, 0.1 * L, 0.8 * L)), (E["wires_g"], 0.45 * L)]
    puestos = (servos, []) if servos is not None else _servos(d, kind, foam, lambda m, t: _peso(d, raw, E["servo_g"], m, t))
    tubos, base, cg = bool(v3 and B.boom_data(d, F, S)), parts, st["cg_x"]
    tapa = puestos[1] if puestos else []                        # lo que ocupan los servos del fuselaje: ahí no va la batería

    def con(xs):
        nonlocal parts, M, mx
        parts = base + (puestos[0] if puestos else aircraft_servos.masas(d, raw, E, kind, tubos, xs))
        M, mx = sum(g for g, _ in parts), sum(g * x for g, x in parts)
        return place(q0)

    def place(q):
        g = nb * q["g"]
        xb, Z = ((M + g) * cg - mx) / g, zone(q)
        Z = aircraft_servos.quita(Z, tapa, q["len"]) or Z
        if Z:
            x = min((_clamp(xb, a, c) for a, c in Z), key=lambda v: abs(v - xb))
            return x, Z[0][0], Z[-1][1], True
        return _clamp(xb, *wide), *wide, F is None
    M = mx = 0.0
    bl = None if puestos or F is None else aircraft_servos.bloque(d, raw, kind == "foamboard", tubos)
    if bl is None:
        x, lo, hi, cabe = con(None)
    else:                                                       # la batería manda: si cae encima de los servos sueltos, se corren ellos y se vuelve a buscar su sitio
        xs, Zs = None if solos(d) and not d["radio"].get("solo") else aircraft_servos.movido(raw, kind), None
        xs = bl["x"] if xs is None else xs
        x, lo, hi, cabe = con(xs)
        for _ in range(4):
            if not cabe:
                break
            Zs = aircraft_servos.carril(bl, sitio(d, F, S, bl, wall)) if Zs is None else Zs
            v = aircraft_servos.aparta(bl, xs, x, q0["len"], Zs)
            if v == xs:
                break
            if v is None:
                tapa = [(xs - bl["a"], xs + bl["b"])]
                x, lo, hi, cabe = con(xs)
                break
            xs = v
            x, lo, hi, cabe = con(xs)
        if not tapa:
            tapa = [(xs - bl["a"], xs + bl["b"])]
            if cabe and aircraft_servos.aparta(bl, xs, x, q0["len"], []) != xs:
                x, lo, hi, cabe = con(xs)
    W, lim = M + nb * q0["g"], (cg + st["cg_max"]) / 2                # (la misma regla que la página: no apurar el borde de atrás)
    got = (mx + nb * q0["g"] * x) / W
    front, tail = 12 if m and not back else 16, L - 20
    lead = W * (got - cg) / max(20, cg - front) if got > lim else 0.0
    if _poco(lead, W, got, st["cg_max"]):
        lead = 0.0
    aft = W * (cg - got) / max(20, tail - cg) if got < st["cg_min"] else 0.0
    R = {"ok": not lead and not aft, "x": x, "bmin": lo, "bmax": hi, "cabe": cabe, "ballast": lead, "aft": aft, "cg": cg, "cg_min": st["cg_min"], "cg_max": st["cg_max"], "cg_got": got, "mass_g": W, "batt": q0, "sv": xs if bl else None,
         "otra": None, "fw": False, "le": xw, "esc": aircraft_servos.variador(mots, W), "nb": nb}
    if max(lead, aft) > 0.5 and cabe:
        for c in [v for v in MAH if v > q0["mAh"]] if lead > 0.5 else [v for v in MAH[::-1] if v < q0["mAh"]]:
            q = pila(q0["cells"], c)
            if not 0.5 * q0["g"] <= q["g"] <= 1.8 * q0["g"] or (c < q0["mAh"] and E["P"] / nb / (3.7 * q0["cells"] * 0.9) > DESCARGA * c / 1000):
                break
            xq, _, _, fits = place(q)
            if fits and (not tapa or aircraft_servos.quita(zone(q), tapa, q["len"])) and st["cg_min"] <= (mx + nb * q["g"] * xq) / (M + nb * q["g"]) <= max(cg, lim) + 1e-6:
                R["otra"] = dict(q, x=xq, menos=c < q0["mAh"])
                break
    return R


def _ancho(d, F, B):
    """Zona de la batería sin mirar el ala, para poner el variador (= battRange de sizing3.js)."""
    L, lay = F.Ln, (d.get("engines") or {}).get("layout", "nose") if ac.is_v3(d) else "nose"
    if getattr(F, "kind", "") == "profile":
        return 30 + B["len"] / 2, max(60, 0.5 * L)
    w = d["fuselage"]["wall"]
    x0, X = 18.0 if lay == "nose" and d["fuselage"]["firewall"]["on"] else 6.0, None
    X = x0
    while X < 0.6 * L:
        a, h = F.ab(X)
        if a >= B["w"] / 2 + w + 2 and 2 * h >= B["h"] + 2 * w + 3:
            x0 = X
            break
        if X + 4 >= 0.6 * L:
            x0 = 0.2 * L
        X += 4
    x1 = max(x0 + B["len"] + 4, L - 30 if lay == "pusher" else 0.72 * L)
    if lay == "edf":
        from mech3d import aircraft_body as bd
        x1 = min(x1, bd.edf_data(d, F)["x"] - 12)
    return x0 + B["len"] / 2, max(x0 + B["len"] / 2 + 1, x1 - B["len"] / 2)


def _volante(d, st, items, tubes):
    from mech3d import aircraft_fw as fw
    if d.get("radio"):                                          # los servos movidos a mano, cada uno en su sitio con el peso de siempre; los que puso el taller, como si no estuvieran puestos
        sg = d["mass"]["servo_g"]
        S = _servos(d, "foamboard" if d.get("_foam") else "print3d", None, lambda m, t: sg)
        d = dict(d, radio=None, mass=dict(d["mass"], servo_g=0 if S else sg))
        items = list(items) + (S[0] if S else [])
    b = fw.balance(d, [(q[0], q[1]) for q in items], tubes)
    x0, M, cg, w = d["wing"]["x"], b["mass_total_g"], b["cg_x"], d["wing"]
    x = x0 + b.get("from_le", 0.0)
    R = {"ok": True, "x": x, "bmin": b["bay"][0] + d["mass"]["battery_len"] / 2, "bmax": b["bay"][1] - d["mass"]["battery_len"] / 2, "cabe": b["bay"][1] - b["bay"][0] >= d["mass"]["battery_len"], "ballast": b.get("ballast_g", 0.0),
         "aft": 0.0, "cg": cg, "cg_min": st["cg_min"], "cg_max": st["cg_max"], "cg_got": cg, "mass_g": M, "otra": None, "fw": True, "le": x0, "batt": {"g": d["mass"]["battery_g"]}}
    pf = fw.planform(w)
    if b["status"] == "nose_weight":
        R["cg_got"] = cg + b["ballast_g"] * (cg - x0 - b["ballast_from_le"]) / M
        if _poco(R["ballast"], M, R["cg_got"], R["cg_max"]):
            R["ballast"] = 0.0
    elif b["status"] == "tail_light":
        R["cg_got"] = got = pf["np_x"] - b["sm_result"] * pf["mac"]
        tail = x0 + w["sweep"] + 0.8 * w["tip_chord"]
        R["aft"] = M * (cg - got) / max(20, tail - cg) if got < st["cg_min"] else 0.0
    R["ok"] = R["ballast"] <= 0.5 and R["aft"] <= 0.5
    return R


# ------------------------------------------------------------------------------------------------------------ foamboard
def foam_items(d, foam, wc, parts, models, tape_g, W=None):
    """Lo que pesa cada cosa de foamboard y en qué X está, en cualquier avión: [{k, m, x}]. models = las mallas que haya (model3d, wing3d, body3d);
    lo que no tenga malla (alas de los métodos de antes) va al centro de su superficie."""
    from mech3d import foam_wing as fwg
    at = {}
    for m in models or []:
        V, T = np.array(m["mesh"]["v"], float).reshape(-1, 3), np.array(m["mesh"]["i"], int).reshape(-1, 3)
        if len(T):
            Q = V[T]
            a = np.linalg.norm(np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]), axis=1) / 2
            q = at.setdefault(m["part"], [0.0, 0.0])
            q[0] += a.sum()
            q[1] += float(a @ Q[:, :, 0].mean(1))
    fwing, w = d.get("type") == "flying_wing", d["wing"]
    S = ac.surfaces(d)

    def centro(k):
        s = S.get(k)
        if s is None:
            return None
        t = np.linspace(0, 1, 21)
        le, te = np.array([s.wpoint(q, 0.0)[0] for q in t], float), np.array([s.wpoint(q, 1.0)[0] for q in t], float)
        c = te - le
        return float(((le + 0.45 * c) * c).sum() / c.sum())
    if fwing:
        P, N = d["pod"], d["winglets"]
        body = P["x"] + P["length"] / 2 if P["on"] else w["x"] + 0.4 * w["root_chord"]
        fin = w["x"] + w["sweep"] + w["tip_chord"] - N["root_chord"] + 0.5 * N["root_chord"]
        Xn, Lpp = w["x"] + d["motor"]["x_frac"] * w["root_chord"], next((float(p.bbox()[1][0] - p.bbox()[0][0]) for p in parts if p.id == "power_pod"), 60.0)
    else:
        body, fin = 0.44 * d["fuselage"]["length"], None
    out = {}
    for p in parts:
        if not p.foam or p.group == "template":
            continue
        g = sum(fwg.part_mass(p, foam)) * p.qty
        k = getattr(p, "wing", None) or p.group
        if p.id in at and at[p.id][0] > 0:
            x = at[p.id][1] / at[p.id][0]
        elif p.id.startswith(("winglet", "fin")) and fwing:
            k, x = "fins", fin
        elif fwing and P.get("foam") and p.id in ("power_pod", "pp_firewall"):      # el soporte del motor, donde va: junto a la hélice, no en la caja de la batería
            k, x = "motor", Xn - 5 - (Lpp / 2 if p.id == "power_pod" else 0)
        elif k in S or p.group in ("wing", "aileron", "elevon"):
            k = k if k in S else "wing"
            x = centro(k)
        else:
            k, x = "fuselage", body
        q = out.setdefault(k, [0.0, 0.0])
        q[0] += g
        q[1] += g * x
    f = 1 + tape_g / (sum(q[0] for q in out.values()) or 1.0)   # la cinta, repartida como la espuma
    R = [{"k": k, "m": round(q[0] * f, 1), "x": round(q[1] / q[0], 1)} for k, q in out.items() if q[0] > 0]
    for q in (W or {"wing": wc}).values():
        if getattr(q, "tech", None) and q.__dict__.get("rod_g"):
            R.append({"k": "rods", "m": round(q.rod_g, 1), "x": round(float(q.xle(0.3 * q.L) + q.spar_x(0.3 * q.L, 0.0, q.L)), 1)})
    return R


def en_leeme(d, pieces, raw=None):
    """Renglones del LEEME con las piezas ya hechas: su peso y su centro de verdad."""
    L = [(p.get("mass_g"), (p.get("centroid") or [None])[0], "pieza") for p in pieces]
    if not L or any(m is None or x is None for m, x, _ in L):
        return ["Mueve la batería (o añade peso) para ajustarlo."]
    try:
        B = equilibrio(d, raw, L)
    except Exception:                                           # un diseño raro no deja sin LEEME
        return ["Mueve la batería (o añade peso) para ajustarlo."]
    return [f"Con estas piezas y el equipo propuesto, el avión pesa unos {_R(B['mass_g'] + B['ballast'] + B['aft'], 10)} g." if mio_de(raw) != 1 else "", decir(B) if mio_de(raw) != 1 else PROPIO, "Es un cálculo y faltan pruebas de vuelo: compruébalo siempre antes de volar."]


def en_planos(summary, d, foam, wc, parts, models, tape_g, W=None):
    """Lo llama foamboard._finish: lo que pesa cada cosa (para la página), y la batería y el plomo dichos en las notas y en el paso «Equilibra»."""
    L = summary["mass_items"] = foam_items(d, foam, wc, parts, models, tape_g, W)
    try:
        raw = d.get("_kit") or d                               # (el avión de la página: la cola y el largo de espuma ya van en lo que pesa cada pieza)
        B = equilibrio(ac.normalize_design(raw), raw, [(q["m"], q["x"], q["k"]) for q in L], "foamboard", foam)
    except Exception:                                           # un diseño raro no deja sin planos
        return
    t = decir(B) if mio_de(raw) != 1 else PROPIO
    summary["balance"] = {"text": t, "ok": B["ok"], "battery_x": round(B["x"], 1), "lead_g": round(B["ballast"] or B["aft"], 1), "lead_at": "morro" if B["ballast"] else "cola" if B["aft"] else ""}
    summary["notes"].append(t)
    for i, s in enumerate(summary["steps"]):
        if s.startswith("Equilibra"):
            summary["steps"][i] = s.replace(" Mueve la batería o añade peso en el morro.", "") + " " + t + (" Si no queda recto, mueve la batería." if B["ok"] else "")


# ------------------------------------------------------------------------------------------------------------ cómo se dice
def _decir2(B, at, g, o):
    """Dos cuerpos: una batería en cada uno, en el mismo sitio, y el plomo a medias (decir2 de equilibrio.js)."""
    alt = f" O, sin plomo: cambia las dos baterías por otras de {o['cells']}S y {o['mAh']} mAh (≈ {o['g']} g cada una), con su centro a {at(o['x'])}." + (" Volará menos rato." if o["menos"] else "") if o else " Es mucho peso muerto: mejor otro tamaño u otra forma de hacerlo." if max(B["ballast"], B["aft"]) > 0.1 * B["mass_g"] else ""
    if B["ballast"] > 0.5:
        return f"Pon cada batería lo más adelante que cabe en su cuerpo, con su centro a {at(B['x'])}, y añade unos {g(B['ballast'])} g de plomo: la mitad en cada morro.{alt}"
    if B["aft"] > 0.5:
        return f"Pon cada batería lo más atrás que cabe en su cuerpo, con su centro a {at(B['x'])}, y añade unos {g(B['aft'])} g de plomo: la mitad en cada cola.{alt}"
    return f"Se equilibra sin plomo con una batería en cada cuerpo, las dos con su centro a {at(B['x'])}."


def decir(B):
    """La frase, igual que decir() de equilibrio.js."""
    n = lambda v: _R((v - 0.2) / 5) * 5                          # de 5 en 5: la cuenta no da para más (el 0,2, como en la página)
    g = lambda v: max(1, _R(v)) if v < 10 else _R(v / 5) * 5
    at = lambda x: (f"≈ {n(x)} mm de la punta del morro" if not B["fw"] else f"≈ {n(B['le'] - x)} mm por delante del borde delantero del ala, en el centro" if x < B["le"] - 0.5
                    else f"≈ {n(x - B['le'])} mm por detrás del borde delantero del ala, en el centro")
    if not B["cabe"]:
        return "La batería propuesta no cabe dentro: haz el cuerpo más ancho o más alto, o usa una más pequeña."
    o = B.get("otra")
    if B.get("nb", 1) == 2:
        return _decir2(B, at, g, o)
    alt = f" O, sin plomo: cambia la batería por una {o['cells']}S de {o['mAh']} mAh (≈ {o['g']} g), con su centro a {at(o['x'])}." + (" Volará menos rato." if o["menos"] else "") if o else " Es mucho peso muerto: mejor otro tamaño u otra forma de hacerlo." if max(B["ballast"], B["aft"]) > 0.1 * B["mass_g"] else ""
    e = B.get("esc")
    run = e["k"] / B["batt"]["g"] if e else 0
    esc = (f" Calculado con {'los variadores' if e['n'] > 1 else 'el variador'} a {at(e['x'])}: si {'van junto a los motores' if e['n'] > 1 else 'va junto al motor'}, "
           + ("hará falta menos plomo en la cola." if B["aft"] > 0.5 else "hará falta más plomo en el morro." if B["ballast"] > 0.5 or B["x"] - run < B["bmin"] else f"la batería va unos {n(run)} mm más adelante.")) if e else ""
    alt += esc
    if B["ballast"] > 0.5:
        return "".join([f"Pon la batería lo más adelante que cabe, con su centro a {at(B['x'])}, y añade unos {g(B['ballast'])} g de plomo en la punta del morro.", alt])
    if B["aft"] > 0.5:
        return "".join([f"Pon la batería lo más atrás que cabe, con su centro a {at(B['x'])}, y añade unos {g(B['aft'])} g de plomo en la cola.", alt])
    return f"Se equilibra sin plomo con el centro de la batería a {at(B['x'])}." + esc
