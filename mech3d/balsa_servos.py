"""BALSA: los servos. Cómo es el hueco del marco según la postura (acostado o de pie), cómo se sujeta cada uno, y dónde ha quedado cada servo de verdad.

`marcos(m, d)` lee la madera ya cortada: el hueco del marco del ala, la bandeja del cuerpo y las chapas de la cola. De ahí sale lo que dibuja la página
(equipo3d.js) y el armado (balsa_fold._bought), con el mismo formato que `servos[].frame` de radio_links: así el dibujo no puede decir otra cosa que el plano."""
import json
import math
import os

import numpy as np

from mech3d import aircraft as ac, balsa_geo as geo

with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "servos.json"), encoding="utf-8") as _f:
    TIPOS = json.load(_f)["types"]
BRAZO = 10.0                                                    # del eje del servo al agujero, en el ala
CUERNO = 13.0                                                   # el agujero del cuerno, por debajo de la piel
# hueco del que va de pie (el largo, a lo largo de la envergadura): largo × ancho, largo con orejas, del centro a cada tornillo, y el alto libre que pide
HUECO = {"9g": {"largo": 23.6, "ancho": 13.0, "orejas": 32.0, "tornillo": 13.8, "alto_pie": 15.9}}
OREJA = (15.1, 19.3)                                             # donde caen las orejas, desde el fondo del hueco: con sitio para cualquier servo de 9 g
# (acostado no se atornilla: sus tornillos quedarían dentro del ala, sin sitio para el destornillador. Las orejas, metidas en sus muescas, aguantan el empuje de la varilla)
FIJA = {"flat": "El servo va acostado, con el brazo hacia la punta: sus orejas encajan en las dos muescas. Envuélvelo en una vuelta de cinta de papel y pégalo por los cantos al marco con epoxi: así se puede sacar.",
        "plano": "El servo va acostado, con el brazo hacia la punta. Envuélvelo en una vuelta de cinta de papel y pégalo por los cantos al marco con epoxi: así se puede sacar.",
        "up": "El servo va de pie, con el eje por debajo del ala, y se atornilla por las orejas al marco, en las dos cruces."}


def pasos(S, parts):
    """Los pasos cortos del plano con uno más, antes de «Pon los servos»: cómo se sujeta el del ala."""
    L = {}
    for p in parts:
        q = getattr(p, "servo", None)
        if isinstance(q, dict):
            L.setdefault(FIJA["up" if q["pose"] == "up" else "flat" if q["tipo"] == "9g" else "plano"], p.name.partition(" · ")[2] or "ala de abajo")
    i = next((i for i, s in enumerate(S) if s.startswith("Pon los servos")), None)
    return S if i is None or not L else S[:i] + [(f"Servos del {k}. " if len(L) > 1 else "Servos del ala. ") + t for t, k in L.items()] + S[i:]


def mandos_ala(w):
    """[(id del mando, el mando)] de un ala que en balsa se mueven (los flaps van fijos)."""
    if isinstance(w.get("controls"), list):
        return [(c["id"], c) for c in w["controls"] if c.get("type") not in ("flap", "spoiler")]
    return [(k, w[k]) for k in ("ailerons", "elevons") if isinstance(w.get(k), dict) and w[k].get("on")]


def postura(w):
    """Lo que eligió la persona para el servo de esta ala (`<ala>.<mando>.servo.pose`): «up» o, si no dice nada, «flat»."""
    q = [(c.get("servo") or {}).get("pose") for _, c in mandos_ala(w)] or [((w.get("ailerons") or {}).get("servo") or {}).get("pose")]
    return "up" if q[0] == "up" else "flat"


def silueta(x0, x1, y0, hs, arm, orejas):
    """Hueco del servo acostado, visto desde abajo: cuerpo, orejas y brazo. Sin orejas (servo plano), un rectángulo."""
    if not orejas:
        return [(x0, y0), (x1, y0), (x1, y0 + hs), (x0, y0 + hs)] if not arm else [(x0, y0), (x1, y0), (x1, y0 + hs), (x1 - 4, y0 + hs), (x1 - 4, y0 + hs + arm), (x0 + 4, y0 + hs + arm), (x0 + 4, y0 + hs), (x0, y0 + hs)]
    c, a, e, f = (x0 + x1) / 2, HUECO["9g"]["largo"] / 2, y0 + OREJA[0], y0 + OREJA[1]
    y1 = y0 + hs + arm
    return [(c - a, y0), (c + a, y0), (c + a, e), (x1, e), (x1, f), (c + a, f), (c + a, y1), (c - a, y1), (c - a, f), (x0, f), (x0, e), (c - a, e)]


# ------------------------------------------------------------------------------------------------------------ dónde ha quedado cada uno
def _u(v):
    return v / max(float(np.linalg.norm(v)), 1e-9)


def _r(v, n=3):
    return [round(float(q), n) + 0.0 for q in v]


def marco(tipo, o, u, w):
    """El mismo dict que radio_links.Pose.json(): o = centro del fondo, u = largo (hacia el eje), w = hacia el brazo."""
    T = TIPOS[tipo]
    o, u, w = np.asarray(o, float), _u(np.asarray(u, float)), _u(np.asarray(w, float))
    return {"o": _r(o), "u": _r(u, 6), "v": _r(np.cross(w, u), 6), "w": _r(w, 6), "center": _r(o + w * T["H"] / 2),
            "shaft": {"o": _r(o + u * T["shaft_off"] + w * (T["H"] + T["shaft_h"])), "axis": _r(w, 6)},
            "box": {k: T[k] for k in ("L", "W", "H", "ears", "ear_t", "ear_z", "shaft_off", "shaft_h", "arm_w", "arm_t")}}


def _ala(m, d, p):
    """A qué ala («wing», «wing2»…) pertenece una pieza, por el principio de su id."""
    kit = m.info.get("kit")
    for c in sorted(kit.wings, key=lambda c: -len(c.pre or "")) if kit is not None else ():
        if c.pre and p.id.startswith(c.pre):
            return c.key
    return "wing2" if p.id.startswith("up_") else "wing" if kit is None else next((c.key for c in kit.wings if not c.pre), "wing")


def _mando(d, k, y):
    """El mando del ala k que hay a esa distancia del centro."""
    L = mandos_ala(d.get(k) or {})
    b = (d.get(k) or {}).get("span", 1.0) / 2
    f = lambda c: abs(y / b - (float(c.get("start", 0)) + float(c.get("end", 1))) / 2)
    return min(L, key=lambda q: f(q[1]))[0] if L else "ailerons"


def _cola(d, i, lado):
    """El id de radio_links de un mando de la cola: «elevator», «rudder» o «ruddervator»."""
    if i == "rudder":
        two = (d.get("tail") or {}).get("type") in ("twin", "h") or lado != ""
        return "vtail", f"vtail.rudder.{(lado or 'R') if two else 'C'}"
    if not (d.get("htail") or {}).get("on"):                     # el elevador de una alita de delante
        for k in ("wing2", "wing3", "wing"):
            for c in (d.get(k) or {}).get("controls") or []:
                if c.get("type") == "elevator":
                    return k, f"{k}.{c['id']}.{lado or 'R'}"
    return "htail", f"htail.elevator.{lado or 'R'}"


def marcos(m, d):
    """Un renglón por servo, con los dos lados ya puestos: [{id, control, mount, surface, side, type, pose, pos, frame, A0, H0, K, camino?, room?, poses?}].
    A0 = agujero del brazo; H0 = el del cuerno y K su base; camino = la funda por la que va el alambre."""
    out, kit = [], m.info.get("kit")
    E = np.diag([1.0, -1.0, 1.0])
    # --- ala: el hueco de cada marco
    for p in m.parts:
        q = getattr(p, "servo", None)
        if not isinstance(q, dict):
            continue
        T, k = TIPOS[q["tipo"]], _ala(m, d, p)
        for side, M in p.place:
            c = (M @ np.array([*q["c"], 0.0, 1.0]))[:3]
            ex, ey, ez = M[:3, 0] * q["eje"], M[:3, 1], M[:3, 2]
            if q["pose"] == "up":
                F = marco(q["tipo"], c + ez * T["ear_z"], ey, -ez)      # las orejas apoyan por debajo del marco
                A0 = np.array(F["shaft"]["o"]) + _u(ey) * BRAZO
            else:
                F = marco(q["tipo"], c + ez * T["W"] / 2 - ey * T["H"] / 2, ex, ey)
                A0 = np.array(F["shaft"]["o"]) - _u(ez) * BRAZO
            K, H0 = (np.asarray(q["world"](n), float) for n in (0.0, -CUERNO))
            if side == "L":
                K, H0 = E @ K, E @ H0
            ctl = f"{k}.{_mando(d, k, abs(c[1]))}.{side or 'R'}"
            dentro, tall = round(max(T["W"] - q["room"], 0.0), 1), T["H"] - T["ear_z"]
            out.append({"id": ctl, "control": ctl, "mount": "wing", "surface": k, "side": side or "R", "type": q["tipo"], "pose": q["pose"], "frame": F, "A0": _r(A0), "H0": _r(H0), "K": _r(K),
                        "room": round(float(q["room"]), 1), "poses": {"flat": {"fits": True, "protrude": dentro if dentro > 0.3 else 0.0},
                                                                     "up": {"fits": bool(q["stand"]), "protrude": round(tall, 1), "falta": None if q["stand"] else round(max(HUECO["9g"]["alto_pie"] - q["room"], 0.0), 1)}, "best": "flat"}})
    # --- cola y cuerpo
    bi = m.info.get("body") or {}
    tray, spots = (bi.get("trays") or {}).get("servo") or {}, []
    big = "17g" if d["mass"]["target_g"] > 1500 else "9g"        # (los mismos escalones que la bandeja)
    if tray:
        spots = list(tray.get("pos", [(tray["x"], tray["y"]), (tray["x"], -tray["y"])]))
    T = TIPOS[big]

    def cuerpo(i, lado, sy, path, horn):
        if not spots:
            return
        j = next((j for j, (_, y) in enumerate(spots) if y * sy > 0.1), 0)
        x, y = spots.pop(j)
        F = marco(big, (x, y, tray["z"] - T["ear_z"]), (1.0, 0, 0), (0, 0, 1.0))
        A0 = np.array(F["shaft"]["o"]) + (0, sy * 12.0, 0)
        k, ctl = _cola(d, i, lado)
        n = {"id": ctl, "control": ctl, "mount": "fuselage", "surface": k, "side": lado or "C", "type": big, "pose": "up", "frame": F, "A0": _r(A0), "H0": None if horn is None else _r(horn), "K": None}
        if horn is not None:
            n["K"] = _r(np.asarray(horn, float) + ((0, -sy * 12.0, 0) if i == "rudder" else (0, 0, 12.0)))
        if path is not None:
            n["camino"] = [_r(q, 1) for q in path]
        out.append(n)
    tail = m.info.get("tail") or (kit.one("tail").info if kit is not None and kit.one("tail") else None) or {}
    L = [q for _, i in _infos(m) for q in (i or {}).get("mandos") or [] if "sitios" in q] if kit is not None else []      # (la varillería publica también los suyos, sin servo)
    seen = []
    for q in L:
        if any(q is s for s in seen):
            continue
        seen.append(q)
        both = q["lado"] == "R"
        for side in ("R", "L") if both else ("",):
            f = (lambda v: None if v is None else np.asarray(v, float) * (1, -1 if side == "L" else 1, 1))
            sv = q["servo"]
            if sv == "cuerpo":
                sy = -1 if side == "L" else q.get("sy", 1)
                if not q.get("camino"):                         # (sin funda en el plano: el servo está en su bandeja y el cuerno, en su marca)
                    cuerpo(q["id"], side, sy, None, f((tail.get("cuernos") or {}).get(q["id"], q["sitios"][0]["cuerno"])))
                    continue
                P = np.asarray(q["bulto"].P, float) * (1, -1 if side == "L" else 1, 1)
                cuerpo(q["id"], side, sy, P[:: max(1, len(P) // 24)].tolist() + [P[-1].tolist()], f(q["camino"][2]["cuerno"]))
                continue
            G = sv.get("marco")
            if not G:
                continue
            arm, horn, _ = q["recta"] if q.get("recta") else (sv.get("brazo"), q["sitios"][0]["cuerno"], None)
            k, ctl = _cola(d, q["id"], side)
            u, w = f(G["u"]), f(G["w"])
            out.append({"id": ctl, "control": ctl, "mount": "tail", "surface": k, "side": side or "C", "type": G["tipo"], "pose": G["pose"], "frame": marco(G["tipo"], f(G["o"]), u, w),
                        "A0": _r(f(arm)), "H0": _r(f(horn)), "K": None})
    if not L:                                                   # la cola de siempre: los dos servos del cuerpo, y los cuernos en su marca
        for i, sy in (("elevator", 1), ("rudder", -1)):
            h = (tail.get("cuernos") or {}).get(i)
            if h is not None:
                cuerpo(i, "", sy, None, h)
    for s in out:
        s["pos"] = dict(zip("xyz", s["frame"]["center"]))
    return out


def _infos(m):
    from mech3d import balsa_kit
    return balsa_kit.infos(m)
