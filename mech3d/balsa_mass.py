"""BALSA: peso y equilibrio (docs/avion/specs/balsa_spec.md §8 y §3.7 «Morro»). Encargo E2.

`elec()` es la misma cuenta de «Electrónica» de la página (sizing.js `electronics` y sizing3.js `electronics3`): si allí cambia, aquí también
(test_balsa_body.py las compara). `sum_up()` pesa el avión pieza a pieza y despeja dónde va la batería. `nose()` acorta el morro sólo si hace falta.
"""
import json
import math
import os

import numpy as np

from mech3d import aircraft as ac, balsa_geo as geo
from mech3d.aircraft_mio import capacidad, con_mio, tipo

MAH = [300, 450, 650, 800, 1000, 1300, 1500, 1800, 2200, 2700, 3300, 4000, 5000]
ESC_A = [6, 10, 12, 20, 30, 40, 50, 60, 80, 100]
SERVO_G = {"5g": 5.5, "9g": 9.5, "mg90": 13.4}
GLUE = 0.06                                                     # pegamento: 6 % de la madera
FILM = ((900, 36.0), (1300, 50.0), (1e9, 70.0))                 # lámina, g/m² según la envergadura
FILM_K = 2.06                                                   # las dos caras de alas y cola, con el canto
HARDWARE, GEAR = 12.0, 0.05                                     # herrajes (g) y tren (parte del peso previsto)
ROOM = 3.0                                                      # la batería, al menos 3 mm por dentro de su zona
_types = {}


def _R(v, k=1):
    return math.floor(v / k + 0.5) * k                          # Math.round


def type_of(raw):
    """Fila de data/types.json del tipo del asistente, o {} si no hay."""
    if not _types:
        with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "types.json"), encoding="utf-8") as f:
            _types.update({t["id"]: t for t in json.load(f)["types"]})
    a = (raw or {}).get("assist")
    return tipo(_types.get(a.get("type") if isinstance(a, dict) else None), a) or {}


def _servos(d):
    n = 0
    for k in ("wing", "wing2", "wing3"):
        w = d.get(k) or {}
        if k != "wing" and not w.get("on"):
            continue
        c = w.get("controls")
        n += 2 * len(c) if isinstance(c, list) and c else 2 * bool((w.get("ailerons") or {}).get("on"))
    return n + bool(d["htail"]["on"] and d["htail"]["elevator"]["on"]) + bool(d["vtail"]["on"] and d["vtail"]["rudder"]["on"])


@con_mio
def elec(d, raw=None):
    """Motor, variador, batería, servos y receptor en gramos: la misma cuenta que la página («Electrónica», sizing.js y sizing3.js).
    d = diseño normalizado; raw = el crudo (lleva el tipo de avión: `assist.type`)."""
    T, M, b = type_of(raw), float(d["mass"].get("equipo_g") or d["mass"]["target_g"]), float(d["wing"]["span"])
    v3 = bool(T.get("v3")) or ac.is_v3(d)
    lay = (d.get("engines") or {}).get("layout") or ("none" if d["fuselage"]["firewall"]["on"] is False else "nose")
    kg = max(0.05, M / 1000)
    if v3:
        P = kg * (T.get("wkg") or 160) if lay != "none" else 0.0
        thr, minutes, none = T.get("thr") or 0.45, T.get("minutes") or 8, 500 + 0.8 * M
    else:
        P = kg * T.get("wkg", 150)
        thr, minutes, none = T.get("thr", 0.45), T.get("minutes", 8), 250 + 0.4 * M
    cells = 2 if not P or P < 90 else 3 if P < 450 else 4
    V = 3.7 * cells
    need = P * thr * (minutes / 60) / V / 0.8 * 1000 if P else none
    L = MAH + [6000] * bool(v3 or T.get("pila"))
    mAh = capacidad(T, L, need, cells, M, 1, b)
    wh, bw, bh = mAh * V / 1000, _R(30 + 0.002 * mAh), _R(6.5 * cells + 0.0015 * mAh)
    batt = {"cells": cells, "mAh": mAh, "g": _R(0.028 * mAh * cells + 6), "w": bw, "h": bh, "len": _R(min(max(3800 * wh / (bw * bh), 40), 200))}
    if v3:
        prop = T["prop"] if T.get("prop") and P and T.get("engines") == lay else 0.24
        inch = min(max(_R(prop * b / 25.4, 0.5), 4), 18) if P else 0
        motor = _R(10 + 0.23 * P) if P else 0
    else:
        inch = min(max(_R(T.get("prop", 0.25) * b / 25.4 * 2) / 2, 4), 18) if P else 0
        motor = _R(12 + 0.25 * P) if P else 0
    mm = _R(inch * 25.4)
    amps = next((a for a in ESC_A + [120] * v3 if a >= P / (V * 0.9) * 1.3), 120) if P else 0
    servo = "5g" if M <= 450 else "9g" if M <= (2200 if v3 else 2000) else "mg90"
    n = _servos(d) if v3 else 4
    o = {"P": _R(P), "cells": cells, "mAh": mAh, "batt": batt, "prop_mm": mm, "motor_g": motor, "prop_g": _R(0.00025 * mm * mm + 2) if P else 0, "amps": amps,
         "esc_g": _R(4 + 0.7 * amps) if P else 0, "servo": servo, "nServo": n, "servo_g": SERVO_G[servo] + 2, "rx_g": 8, "wires_g": _R(0.03 * M)}
    o["total"] = o["motor_g"] + o["prop_g"] + o["esc_g"] + batt["g"] + o["rx_g"] + n * o["servo_g"] + o["wires_g"]
    return o


# ------------------------------------------------------------------------------------------------------------ peso
def _area(s):
    N = s.nodes
    return sum((q[0] - p[0]) * (p[1] + q[1]) / 2 for p, q in zip(N[:-1], N[1:])) * (1 if s.vert else 2)


def film_area(d, S, body_info, every=False):
    """Lámina (mm²): 2,06 × la superficie del ala y la cola, más las caras del cuerpo. every = todas las alas y las dos derivas, si las hay.
    (OJO: en los biplanos de hoy la lista de la compra no cuenta el ala de arriba; el peso sí. Se dejó igual a propósito.)"""
    if every:
        return FILM_K * sum(_area(S[k]) * _sides(S[k]) for k in SURFS if k in S) + body_info.get("deck_area", 0.0)
    return FILM_K * sum(_area(S[k]) for k in ("wing", "htail", "vtail")) + body_info.get("deck_area", 0.0)


SURFS = ("wing", "htail", "vtail", "wing2", "wing3")


def _sides(s):
    """Dos derivas iguales cuentan dos veces."""
    return 2 if s.vert and s.sides == 2 else 1


def part_x(p):
    """X del centro de una pieza en el avión (centro del contorno menos los agujeros, a medio grosor)."""
    A, C = [], []
    for q in (p.out, *p.holes):
        x, y = q.T
        k = x * np.roll(y, -1) - np.roll(x, -1) * y
        a = float(k.sum()) / 2
        A.append(a)
        C.append((((x + np.roll(x, -1)) * k).sum() / (6 * a), ((y + np.roll(y, -1)) * k).sum() / (6 * a)))
    A = np.array(A)
    c = (np.array(C) * A[:, None]).sum(0) / A.sum()              # los agujeros van al revés: su área ya resta
    if p.place:
        return float(np.mean([geo.at(M, [[c[0], c[1], p.tr / 2]])[0][0] for _, M in p.place]))
    if hasattr(p, "curve"):
        return float(p.curve[0].pos(c[1], c[0], 0.0)[0])
    if p.frames:
        return float(np.mean([m.pos(c[0], c[1], p.tr / 2)[0] for m, _ in p.frames]))
    return float(np.mean([s.mesh()[0][:, 0].mean() for s in p.extra])) if p.extra else 0.0


def stick_x(s):
    P = s.P
    L = np.linalg.norm(np.diff(P, axis=0), axis=1)
    if L.sum() < 1e-6:                                          # un bloque, un conducto o una rueda (geo.Bulk): su sitio es un punto, sin largo que repartir
        return float(P[:, 0].mean())
    return float((L * (P[:-1, 0] + P[1:, 0]) / 2).sum() / max(L.sum(), 1e-9))


WING, BODY, TAIL = ("rib", "web", "skin"), ("side", "former", "deck", "tray", "hatch"), ("htail", "vtail")
TAIL_IDS = ("elevator", "rudder", "elevator_joiner")
WING_STICKS = ("spar", "le", "rod")


def _group(p):
    if getattr(p, "peso", None):
        return p.peso
    if p.id in TAIL_IDS or p.group in TAIL:
        return "Cola"
    if p.group in BODY or p.group == "longeron":
        return "Cuerpo"
    return None if p.group in ("gauge", "coupon") else "Ala"


def _wing_guess(d, S):
    """Peso del ala mientras no estén sus piezas (g): de 6 a 7,5 g/dm² según la referencia de §8, más la unión reforzada."""
    s = S["wing"]
    return 6.8 * _area(s) / 1e4 + 14.0


def wood_of(qs):
    """{Ala, Cuerpo, Cola: [g, g·x]} de una lista de piezas y listones."""
    acc = {"Ala": [0.0, 0.0], "Cuerpo": [0.0, 0.0], "Cola": [0.0, 0.0]}
    for q in qs:
        k = _group(q)
        if k:
            g = q.mass() * q.qty
            acc[k][0] += g
            acc[k][1] += g * (stick_x(q) if isinstance(q, geo.Stick) else part_x(q))
    return acc


def items(model, d, S, F, raw=None, wing=None):
    """Lo que pesa el avión, sin la batería: [{name, g, x, kind}] con kind «estructura» o «equipo»; y la electrónica. wing = [g, g·x] ya contado."""
    if model.info.get("kit"):
        return _items_kit(model, d, S, F, raw, wing)
    acc = wood_of([*model.parts, *model.sticks])
    if wing:
        acc["Ala"] = list(wing)
    s, bi, b = S["wing"], model.info.get("body") or {}, d["wing"]["span"]
    xw = s.x0 + 0.4 * s.cr
    if not acc["Ala"][0]:
        g = _wing_guess(d, S)
        acc["Ala"] = [g, g * xw]
    out = [{"name": k, "g": g, "x": gx / max(g, 1e-9), "kind": "estructura"} for k, (g, gx) in acc.items()]
    wood, wx = sum(q["g"] for q in out), sum(q["g"] * q["x"] for q in out)
    h, v = S["htail"], S["vtail"]
    A = [(FILM_K * _area(s), xw), (FILM_K * _area(h), h.xle(0.4) + 0.5 * h.chord(0.4)), (FILM_K * _area(v), v.xle(0.4) + 0.5 * v.chord(0.4)),
         (bi.get("deck_area", 0.0), (bi.get("X0", 0.0) + 0.42 * (bi.get("X1", F.Ln) - bi.get("X0", 0.0))))]
    a = sum(q[0] for q in A)
    rho = next(g for lim, g in FILM if b <= lim or lim == 900 and b < lim) * 1e-6
    out.append({"name": "Lámina", "g": a * rho, "x": sum(q[0] * q[1] for q in A) / a, "kind": "estructura"})
    out.append({"name": "Pegamento", "g": GLUE * wood, "x": wx / wood, "kind": "estructura"})
    gear = (d.get("gear") or {}).get("kind", "none") != "none"
    out.append({"name": "Herrajes", "g": HARDWARE + GEAR * d["mass"]["target_g"] * gear, "x": bi.get("bolt_x", xw) if not gear else xw, "kind": "estructura"})
    E = elec(d, raw)
    X0 = bi.get("X0", 0.0)
    # en el ala, los servos de los alerones; los de flaps no van (en balsa los flaps van fijos)
    na = 2 * bool((d["wing"].get("ailerons") or {}).get("on"))
    nt = bool(d["htail"]["elevator"]["on"]) + bool(d["vtail"]["rudder"]["on"])
    eq = [("Motor y hélice", E["motor_g"] + E["prop_g"], X0 - 18.0), ("Variador", E["esc_g"], bi.get("esc_x", s.x0 - 10.0)),
          ("Servos del ala", na * E["servo_g"], s.x0 + 0.45 * s.cr), ("Servos de la cola", nt * E["servo_g"], bi.get("servo_x", s.x0 + 0.8 * s.cr)),
          ("Receptor y cables", E["rx_g"] + E["wires_g"], xw)]
    out += [{"name": n, "g": float(g), "x": float(x), "kind": "equipo"} for n, g, x in eq if g > 0]
    from mech3d import balsa_bi
    return balsa_bi.more(out, d, S, E), E


def _items_kit(model, d, S, F, raw=None, wing=None):
    """Lo mismo para un avión de familias (balsa_kit): cada componente dice en su info dónde lleva lo suyo, y lo que no diga va donde siempre.
    «equipo»: [{que: motor|variador|servo|receptor…, x, k}] = una parte k de lo que pesa eso en `elec` (motor = motor y hélice; servo: k servos); o [{name, g, x}] para lo demás.
    «lamina»: [{a, x}] mm² de más que se forran (góndolas, flotadores); «herrajes»: [{g, x}]."""
    from mech3d import balsa_kit
    acc = wood_of([*model.parts, *model.sticks])
    if wing:
        acc["Ala"] = [wing[0] + acc["Ala"][0], wing[1] + acc["Ala"][1]]      # (al probar el morro, las alas ya vienen contadas y lo de aquí es lo que se les añade)
    s, bi, b = S["wing"], model.info.get("body") or {}, d["wing"]["span"]
    xw = s.x0 + 0.4 * s.cr
    out = [{"name": k, "g": g, "x": gx / max(g, 1e-9), "kind": "estructura"} for k, (g, gx) in acc.items()]
    wood, wx = sum(q["g"] for q in out), sum(q["g"] * q["x"] for q in out)
    A = [(FILM_K * _area(q) * _sides(q), q.xle(0.4) + (0.4 if q.kind.startswith("wing") else 0.5) * q.chord(0.4)) for q in (S[k] for k in SURFS if k in S)]
    A += [(bi.get("deck_area", 0.0), bi.get("X0", 0.0) + 0.42 * (bi.get("X1", 0.0) - bi.get("X0", 0.0)))] + [(q["a"], q["x"]) for q in balsa_kit.extra(model, "lamina")]
    a = sum(q[0] for q in A)
    rho = next(g for lim, g in FILM if b <= lim or lim == 900 and b < lim) * 1e-6
    out.append({"name": "Lámina", "g": a * rho, "x": sum(q[0] * q[1] for q in A) / a, "kind": "estructura"})
    out.append({"name": "Pegamento", "g": GLUE * wood, "x": wx / max(wood, 1e-9), "kind": "estructura"})
    gear = (d.get("gear") or {}).get("kind", "none") not in ("none", "hull", "floats")
    H = [(HARDWARE + GEAR * d["mass"]["target_g"] * gear, bi.get("bolt_x", xw) if not gear else xw)] + [(q["g"], q["x"]) for q in balsa_kit.extra(model, "herrajes")]
    g = sum(q[0] for q in H)
    out.append({"name": "Herrajes", "g": g, "x": sum(q[0] * q[1] for q in H) / g, "kind": "estructura"})
    E = elec(d, raw)
    X0 = bi.get("X0", 0.0)
    na = sum(2 * bool((d[k].get("ailerons") or {}).get("on") or (d[k].get("elevons") or {}).get("on") or any(c.get("type") != "flap" for c in d[k].get("controls") or []))
             for k in ("wing", "wing2", "wing3") if k in S and (k == "wing" or d[k].get("on")))
    nt = sum(bool(k in S and d[k]["on"] and d[k][c]["on"]) for k, c in (("htail", "elevator"), ("vtail", "rudder")))
    WHAT = {"motor": ("Motor y hélice", E["motor_g"] + E["prop_g"], X0 - 18.0, 1), "variador": ("Variador", E["esc_g"], bi.get("esc_x", s.x0 - 10.0), 1),
            "servo_ala": ("Servos del ala", E["servo_g"], s.x0 + 0.45 * s.cr, na), "servo": ("Servos de la cola", E["servo_g"], bi.get("servo_x", s.x0 + 0.8 * s.cr), nt),
            "receptor": ("Receptor y cables", E["rx_g"] + E["wires_g"], xw, 1)}
    said = balsa_kit.extra(model, "equipo")
    for k, (name, g, x, n) in WHAT.items():
        L = [(g * q.get("k", 1), q["x"]) for q in said if q.get("que") == k] or [(g * n, x)]
        if k == "servo_ala" and n:                               # cada ala, los suyos, donde está su hueco (en un ala en flecha o en la de atrás de un tándem no es lo mismo)
            at = [(c.info.get("servo") or {}).get("xyz") for c in model.info["kit"].wings if _alerones(d[c.key])]
            L = [(g * n / len(at), q[0] if q else x) for q in at] if any(at) else L
        t = sum(q[0] for q in L)
        if t > 0:
            out.append({"name": name, "g": float(t), "x": float(sum(q[0] * q[1] for q in L) / t), "kind": "equipo"})
    out += [{"name": q["name"], "g": float(q["g"]), "x": float(q["x"]), "kind": "equipo"} for q in said if "name" in q]
    return out, E


def _alerones(w):
    return bool((w.get("ailerons") or {}).get("on") or (w.get("elevons") or {}).get("on") or any(c.get("type") != "flap" for c in w.get("controls") or []))


def balance(its, E, cg, zone):
    """(X de la batería para que el centro de gravedad caiga en cg, cuánto se sale de su zona: < 0 pide ir más adelante, > 0 más atrás)."""
    M, Mx = sum(q["g"] for q in its), sum(q["g"] * q["x"] for q in its)
    g = E["batt"]["g"]
    x = (cg * (M + g) - Mx) / g
    return x, min(x - zone[0], 0.0) or max(x - zone[1], 0.0)


def cg_target(d):
    return float(ac.flight_stats(dict(d, gear=dict(d.get("gear") or {}, kind="none")))["cg_x"])       # el tren no cambia el CG (ver foam_v3._NoLoop)


def nose(d, S, F, wing_info, ctx, model=None, rest=None):
    """X0 del cortafuegos: el primero, de 5 en 5 mm, con la batería dentro de su zona (§3.7). `model` = lo que ya hay hecho (el ala).
    rest = cómo se hace lo que no son alas (balsa_kit.Kit.rest); sin eso, el cuerpo de caja y la cola de chapa.
    Cada prueba arma el cuerpo y la cola de verdad y los pesa: así lo que sale aquí es lo mismo que luego cuenta `sum_up`."""
    from mech3d import balsa, balsa_body, balsa_tail
    s, cg, b = S["wing"], cg_target(d), balsa.balsa_params(ctx["raw"])
    top = 5.0 * math.floor(min(0.45 * s.x0, s.x0 - 0.6 * s.cr) / 5.0)
    for c in model.info["kit"].wings if rest and model.info.get("kit") else ():      # una alita de delante que atraviesa el morro: hasta ahí no se corta
        if (c.z or {}).get("paso"):
            top = min(top, 5.0 * math.floor(max(c.z["paso"][0] - 20.0, 0.0) / 5.0))

    wing = wood_of([*model.parts, *model.sticks])["Ala"] if model else None

    def over(X0):                                               # cuánto se pasa la batería de su tope de atrás (< 0: cabe)
        m, c = geo.Model(), dict(ctx, X0=float(X0), warn=lambda *a: None, warns=[], buy=[], prueba=True)
        if rest:
            m.info["kit"] = model.info.get("kit")
            bi = rest(m, c)
        else:
            bi = m.add("body", balsa_body.build(d, b, S, F, wing_info, c))
            m.add("tail", balsa_tail.build(d, b, S, F, bi, c))
        its, E = items(m, d, S, F, ctx["raw"], wing)
        return balance(its, E, cg, bi["battery"])[0] - (bi["battery"][1] - ROOM)
    e0 = over(0.0)
    if e0 <= 0 or top < 5:
        return 0.0
    e1 = over(top)
    if e1 > 0:
        return top                                              # ni así: sum_up dirá cuánto plomo en la cola
    lo, hi = 0, int(top / 5)                                     # el primero que sirve, de 5 en 5, por aproximación: va casi recto
    while hi - lo > 1:
        k = min(max(math.ceil(lo + (hi - lo) * e0 / (e0 - e1) - 1e-6), lo + 1), hi - 1)
        e = over(5.0 * k)
        if e > 0:
            lo, e0 = k, e
        else:
            hi, e1 = k, e
    return 5.0 * hi


def _propio(ctx):
    """El avión lleva el equipo de la persona y aquí no se sabe cuál (el servidor: aircraft_mio.py)."""
    from mech3d.aircraft_mio import mio_de
    return mio_de((ctx or {}).get("raw")) == 1


def sum_up(model, d, S, F, ctx=None):
    """Cuenta final, pieza a pieza: {mass_items: [{name, g, x, kind}], mass_total_g, structure_g, cg: {…}} (campos en §4.3)."""
    its, E = items(model, d, S, F, (ctx or {}).get("raw"))
    bi, s = model.info["body"], S["wing"]
    cg = cg_target(d)
    x, off = balance(its, E, cg, bi["battery"])
    lead, at = 0.0, ""
    if not off and "bay_at" in bi:                              # hay sitios por medio donde la batería no se puede sujetar
        q = bi["bay_at"](x)
        off = 0.0 if abs(q - x) < 0.5 else x - q
    if off:                                                     # no llega: la batería en el tope y plomo en la otra punta
        x = bi["bay_at"](x) if "bay_at" in bi and bi["battery"][0] <= x <= bi["battery"][1] else bi["battery"][0] if off < 0 else bi["battery"][1]
        M, Mx = sum(q["g"] for q in its) + E["batt"]["g"], sum(q["g"] * q["x"] for q in its) + E["batt"]["g"] * x
        xp = bi["X0"] + 5.0 if off < 0 else bi["X1"] - 10.0
        lead, at = (cg * M - Mx) / (xp - cg), "morro" if off < 0 else "cola"
        its.append({"name": "Plomo", "g": lead, "x": xp, "kind": "equipo"})
        if ctx and not _propio(ctx):
            ctx["warn"]("warn", f"Para que equilibre hacen falta unos {math.ceil(lead)} g de plomo en {'el morro' if off < 0 else 'la cola'}."
                        + (" Es mucho peso muerto: mejor otro tamaño u otra combinación." if model.info.get("kit") is not None and lead > 0.08 * (M + lead) else ""))
    its.append({"name": "Batería", "g": float(E["batt"]["g"]), "x": x, "kind": "equipo"})
    tot = sum(q["g"] for q in its)
    kit = model.info.get("kit")
    x0 = bi.get("front", bi["firewall"][0])                      # desde dónde se mide la batería: el cortafuegos o, si el motor no va en el morro, la cuaderna de delante
    for q in its:
        q["g"], q["x"] = round(q["g"], 1), round(q["x"], 1)
    return {"mass_items": its, "mass_total_g": round(tot, 1), "structure_g": round(sum(q["g"] for q in its if q["kind"] == "estructura"), 1),
            "cg": {"x": cg, "from_le": round(cg - s.x0, 1), "battery_x": round(x, 1), "battery_from_firewall": round(x - x0, 1), "nose_cut": bi["X0"],
                   "lead_g": round(lead, 1), "lead_at": at, **({"from": "frente"} if kit is not None and kit.front != "nose" else {}),
                   **({"battery_x": 0, "battery_from_firewall": 0, "lead_g": 0, "lead_at": "", "own": {"fw": x0, "bay": list(bi["battery"]), "x1": bi["X1"], "sg": E["servo_g"]}} if _propio(ctx) else {})}}      # (tengostart.js, pesa())
