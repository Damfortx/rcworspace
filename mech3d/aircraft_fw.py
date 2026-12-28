"""Alas volantes (sin cola) para el Taller de aviones RC — anexo «alas volantes» de la especificación.

Lo que el ala volante añade a mech3d/aircraft.py (que sigue siendo el pipeline: _build_surface → _piece → _prepare → build_json):
- tipo de diseño ("classic" / "flying_wing"), plantillas «Ala volante 0.9 m» y «Velero ala volante 1.2 m», normalización de los campos nuevos;
- perfiles reflex recomendados, α0 y Cm0 por teoría de perfil delgado (Glauert, integración exacta por tramos) con los Cm0 publicados
  por el autor (M. Hepperle) cuando existen;
- planta con quiebro (kink), punto neutro, CG con margen estático, torsión de Panknin, Reynolds, derivas, avisos W1–W22;
- geometría: ala con quiebro, elevones (también de cuerda constante), derivas de punta plano-convexas, cápsula de batería + bahía,
  bancada del motor empujador + hueco de la hélice, unión central (joiner), largueros que acaban en `end`, ranura del CG.
Mismas fórmulas que la página (app/static/plane/): las tablas de prueba del anexo deben salir igual en los dos lados.
"""
import copy, math, os, re, time

import numpy as np
from build123d import Plane

from mech3d import aircraft as ac

# ----------------------------------------------------------------------------------------------------------- perfiles
# Cm0 publicados por el autor del perfil y Reynolds mínimo recomendado (fuente: mh-aerotools.de, M. Hepperle).
CM0_PUB = {"mh45-il": 0.0145, "mh60-il": 0.0140, "mh61-il": 0.0175, "mh62-il": -0.004, "mh64-il": -0.0050}
RE_MIN = {"mh45-il": 100000, "mh60-il": 150000, "mh61-il": 150000, "mh62-il": 150000, "mh64-il": 100000}
# (id, etiqueta para principiantes, espesor % según airfoiltools.com) — IDs comprobados en la lista de airfoiltools.com
POPULAR_FW = [("mh45-il", "MH 45 — ala volante, el clásico", 9.8), ("mh60-il", "MH 60 — ala volante, algo más grueso", 10.1),
              ("mh62-il", "MH 62 — ala volante rápida", 9.3), ("mh61-il", "MH 61 — más reflex: poca flecha", 10.2),
              ("s5010-il", "S5010 — ala volante deportiva (tipo Zagi)", 9.8),
              ("s5020-il", "S5020 — ala volante lenta, más sustentación", 8.4),
              ("eh1590-il", "EH 1.5/9 — momento cero, suave", 9.0), ("eh2012-il", "EH 2.0/12 — grueso y robusto, fácil de imprimir", 12.0),
              ("e184-il", "E184 — reflex fuerte: ala recta (tablón)", 8.3), ("naca23012-il", "NACA 23012 — poco momento, robusto", 12.0),
              ("naca:0008", "NACA 0008 — derivas (simétrico)", 8.0)]
POPULAR_FW_NAMES = {"mh45-il": "MH 45  9.85%", "mh60-il": "MH 60  10.08%", "mh62-il": "MH 62  9.3%", "mh61-il": "MH 61  10.26%",
                    "s5010-il": "S5010", "s5020-il": "S5020", "eh1590-il": "EH 1.5/9.0", "eh2012-il": "EH 2.0/12",
                    "e184-il": "E184  (8.33%)", "naca23012-il": "NACA 23012  12%", "naca:0008": "NACA 0008"}


def thin_airfoil(pts, N=200):
    """α0 (°) y Cm0 (c/4) por teoría de perfil delgado sobre los puntos del .dat en orden Selig (anexo §6.2, idéntico al JS)."""
    n = len(pts)
    i0 = min(range(n), key=lambda i: pts[i][0])
    xl, zl0 = pts[i0]
    xt = (pts[0][0] + pts[-1][0]) / 2
    zt = (pts[0][1] + pts[-1][1]) / 2
    L = xt - xl
    k = (zt - zl0) / L
    P = [((x - xl) / L, (z - zl0) / L - k * (x - xl) / L) for x, z in pts]

    def mono(seq):
        xs, zs = [], []
        for x, z in seq:
            if not xs or x > xs[-1]:
                xs.append(x)
                zs.append(z)
        return xs, zs

    def lerp(xs, zs, x):
        if x <= xs[0]:
            return zs[0]
        if x >= xs[-1]:
            return zs[-1]
        lo, hi = 0, len(xs) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if xs[mid] <= x:
                lo = mid
            else:
                hi = mid
        return zs[lo] + (x - xs[lo]) / (xs[hi] - xs[lo]) * (zs[hi] - zs[lo])

    ux, uz = mono(P[i0::-1])
    lx, lz = mono(P[i0:])
    th = [math.pi * j / N for j in range(N + 1)]
    xk = [(1 - math.cos(t)) / 2 for t in th]
    zu = [lerp(ux, uz, x) for x in xk]
    zw = [lerp(lx, lz, x) for x in xk]
    if sum(zu) < sum(zw):
        zu, zw = zw, zu
    m = [(a + b) / 2 for a, b in zip(zu, zw)]
    return _glauert(th, xk, m, N)


def _glauert(th, xk, m, N):
    F = lambda t: math.sin(t) - t
    G = lambda t: math.sin(2 * t) / 2 - math.sin(t)
    a0 = cm = 0.0
    for j in range(N):
        s = (m[j + 1] - m[j]) / (xk[j + 1] - xk[j])
        a0 += s * (F(th[j + 1]) - F(th[j]))
        cm += s * (G(th[j + 1]) - G(th[j]))
    return math.degrees(-a0 / math.pi), 0.5 * cm


def naca_mean_aero(code, N=200):
    """α0 y Cm0 de un NACA de 4 dígitos con su línea media analítica en los mismos x_k (anexo §6.3)."""
    M, P = int(code[0]) / 100.0, int(code[1]) / 10.0
    th = [math.pi * j / N for j in range(N + 1)]
    xk = [(1 - math.cos(t)) / 2 for t in th]
    if M == 0 or P == 0:
        m = [0.0] * (N + 1)
    else:
        m = [M / P ** 2 * (2 * P * x - x * x) if x < P else M / (1 - P) ** 2 * ((1 - 2 * P) + 2 * P * x - x * x) for x in xk]
    return _glauert(th, xk, m, N)


def raw_points(aid):
    """Puntos del .dat TAL CUAL se parsean (orden Selig), antes de remuestrear o cerrar el borde de fuga."""
    aid = ac.canonical_id(aid)
    ac.get_airfoil(aid)                          # descarga y guarda el .dat si hace falta (valida el ID)
    path = os.path.join(ac.AIRFOIL_DIR, aid + ".dat")
    with open(path, encoding="utf-8", errors="replace") as f:
        _, raw = ac.parse_dat(f.read())
    return raw


_aero_cache: dict = {}


def aero(aid):
    """{'alpha0' (°), 'cm0' (calculado), 'cm0_pub' (o None), 're_min' (o None), 'cm' (el que se usa), 'cm_src' ('publ'|'calc')}."""
    aid = ac.canonical_id(aid)
    if aid in _aero_cache:
        return _aero_cache[aid]
    m = ac.NACA_RE.match(aid)
    if m:
        a0, cm = naca_mean_aero(m.group(1))
        raw = ac.naca4_raw(m.group(1))
    else:
        raw = raw_points(aid)
        a0, cm = thin_airfoil([(float(x), float(z)) for x, z in raw])
    a0, cm = round(a0, 6), round(cm, 7)            # lo que recibe la página: el servidor usa los mismos números
    i0 = int(np.argmin(raw[:, 0]))
    zl_min = round(float(min(raw[i0:, 1].min(), raw[:i0 + 1, 1].min())), 6)   # punto más bajo del perfil (fondo de la cápsula, derivas)
    pub = CM0_PUB.get(aid)
    r = {"alpha0": a0, "cm0": cm, "cm0_pub": pub, "re_min": RE_MIN.get(aid), "zl_min": zl_min,
         "cm": pub if pub is not None else cm, "cm_src": "publ" if pub is not None else "calc"}
    _aero_cache[aid] = r
    return r


def fw_label(cm):
    """Etiqueta automática de aptitud para ala volante según Cm0 (anexo §4)."""
    if cm >= 0.02:
        return "reflex fuerte (ala recta)"
    if cm >= -0.01:
        return "apto ala volante"
    if cm >= -0.02:
        return "poco apto (necesita más torsión)"
    return "no recomendado para ala volante"


def aero_fields(aid):
    """Campos que GET /airfoil/{id} añade: alpha0, cm0, cm0_pub, re_min (+ cm0_src y fw_label)."""
    try:
        a = aero(aid)
    except Exception:
        return {"alpha0": None, "cm0": None, "cm0_pub": None, "re_min": None, "cm0_src": None, "fw_label": None, "zl_min": None}
    return {"alpha0": a["alpha0"], "cm0": a["cm0"], "cm0_pub": a["cm0_pub"], "re_min": a["re_min"], "cm0_src": a["cm_src"],
            "fw_label": fw_label(a["cm"]), "zl_min": a["zl_min"]}


def popular_fw(items=None):
    """Lista «Para alas volantes» de GET /airfoils: [{id, name, label, thickness, cm0_pub}]."""
    names = {i["id"]: i["name"] for i in (items or [])}
    return [{"id": a, "name": names.get(a) or POPULAR_FW_NAMES.get(a, a), "label": lab, "thickness": th, "cm0_pub": CM0_PUB.get(a)}
            for a, lab, th in POPULAR_FW]


# ----------------------------------------------------------------------------------------------------------- plantillas
FW_TEMPLATE = {
    "version": 1, "type": "flying_wing", "name": "Ala volante 0.9 m",
    "wing": {
        "airfoil": "mh45-il", "tip_airfoil": None,
        "span": 900, "root_chord": 220, "tip_chord": 130,
        "sweep": 180, "dihedral": 0, "twist": -2.0, "twist_auto": True,
        "x": 60, "z": 0,
        "kink": {"on": False, "y": 90, "chord": 205, "sweep": 30},
        "structure": {"mode": "shell", "wall": 1.0, "rib_spacing": 50, "rib_t": 1.0},
        "spars": [{"pos": 0.27, "d": 6, "end": 0.9}],
        "joiner": {"on": True, "pos": 0.45, "d": 6, "len": 200},
        "ailerons": {"on": False, "hinge": 0.75, "start": 0.45, "end": 0.95, "gap": 0.8},
        "elevons": {"on": True, "hinge": 0.78, "chord_mm": None, "start": 0.17, "end": 0.96, "gap": 0.8}},
    "winglets": {"on": True, "airfoil": "naca:0008", "height": 90, "root_chord": 110, "tip_chord": 55, "sweep": 40,
                 "cant": 0, "x_off": None, "structure": {"mode": "solid"}},
    "pod": {"on": True, "x": 10, "length": 190, "width": 60, "height": 38, "z": None, "round": 0.7, "wall": 1.0},
    "motor": {"mount": "pusher", "prop_d": 127, "len": 32, "x_frac": 0.75, "pattern": "16x19", "shaft": 8},
    "tailless": {"static_margin": 0.10, "cl_design": 0.20},
    "htail": {"on": False}, "vtail": {"on": False}, "fuselage": {"on": False},
    "print": {"bed": [220, 220, 250], "joint": "tenon", "clear": 0.2, "tenon_len": 12, "pin_d": 3, "pin_count": 2, "material": "lwpla", "cg_mark": True},
    "cuts": {"wing": [150, 300], "pod": []},
    "mass": {"target_g": 500, "battery_g": 150, "battery_len": 70, "motor_g": 35, "servo_g": 9, "rx_esc_g": 35},
}
GLIDER_OVERRIDES = {
    "name": "Velero ala volante 1.2 m",
    "wing": {"airfoil": "mh60-il", "tip_airfoil": "mh45-il", "span": 1200, "root_chord": 210, "tip_chord": 120,
             "sweep": 240, "dihedral": 0, "twist": -3.3, "twist_auto": True, "x": 60, "z": 0,
             "spars": [{"pos": 0.27, "d": 8, "end": 0.9}], "joiner": {"on": True, "pos": 0.45, "d": 8, "len": 180},
             "elevons": {"on": True, "hinge": 0.80, "chord_mm": None, "start": 0.12, "end": 0.96, "gap": 0.8}},
    "winglets": {"on": True, "airfoil": "naca:0008", "height": 100, "root_chord": 100, "tip_chord": 50, "sweep": 50, "cant": 0,
                 "x_off": None, "structure": {"mode": "solid"}},
    "pod": {"on": True, "x": 20, "length": 170, "width": 50, "height": 32, "z": None, "round": 0.7, "wall": 1.0},
    "motor": {"mount": "none", "prop_d": 127, "len": 32, "x_frac": 0.75, "pattern": "16x19", "shaft": 8},
    "tailless": {"static_margin": 0.10, "cl_design": 0.30},
    "cuts": {"wing": [200, 400], "pod": []},
    "mass": {"target_g": 600, "battery_g": 60, "battery_len": 55, "motor_g": 0, "servo_g": 9, "rx_esc_g": 15},
}
TEMPLATES = {"fw_090": "Ala volante 0.9 m (principiante)", "fw_glider_120": "Velero ala volante 1.2 m"}


def template(tid="fw_090"):
    """Plantilla completa (los campos de htail/vtail/fuselage, con on:false, se completan con los de la base)."""
    t = copy.deepcopy(FW_TEMPLATE)
    if tid == "fw_glider_120":
        t = ac._merge(t, copy.deepcopy(GLIDER_OVERRIDES))
    return ac._merge(copy.deepcopy(ac.DEFAULT_DESIGN), t)


def templates():
    return [{"id": k, "name": v, "type": "flying_wing", "design": template(k)} for k, v in TEMPLATES.items()]


def is_fw(d):
    return isinstance(d, dict) and d.get("type") == "flying_wing"


# ----------------------------------------------------------------------------------------------------------- normalización
def prefill(d):
    """Diseño de ala volante + valores por defecto de la plantilla 0.9 m (antes de la normalización de la base)."""
    return ac._merge(copy.deepcopy(FW_TEMPLATE), d)


def _num_or_none(v, d, lo, hi):
    return None if v is None or v == "" else ac._f(v, d, lo, hi)


def normalize_extra(D, o):
    """Añade (validados) los campos del ala volante a `o` (ya normalizado por la base). D = diseño con los valores por defecto."""
    o["type"] = "flying_wing"
    w, ow = D["wing"], o["wing"]
    b2 = ow["span"] / 2
    ow["twist_auto"] = ac._b(w.get("twist_auto"), True)
    k = w.get("kink") if isinstance(w.get("kink"), dict) else {}
    ow["kink"] = {"on": ac._b(k.get("on"), False), "y": ac._f(k.get("y", 90), 90, 1, max(b2 - 21, 2)),
                  "chord": ac._f(k.get("chord", 205), 205, 10, 1000), "sweep": ac._f(k.get("sweep", 30), 30, -500, 1500)}
    if b2 - 21 <= 1:
        ow["kink"]["on"] = False
    raw = [s for s in (w.get("spars") if isinstance(w.get("spars"), list) else []) if isinstance(s, dict)]
    for i, s in enumerate(ow["spars"]):
        s["end"] = ac._f(raw[i].get("end", 1.0), 1.0, 0.1, 1.0) if i < len(raw) else 1.0
    j = w.get("joiner") if isinstance(w.get("joiner"), dict) else {}
    ow["joiner"] = {"on": ac._b(j.get("on"), True), "pos": ac._f(j.get("pos", 0.45), 0.45, 0.1, 0.8),
                    "d": ac._f(j.get("d", 6), 6, 1, 30), "len": ac._f(j.get("len", 200), 200, 10, ow["span"])}
    e = w.get("elevons") if isinstance(w.get("elevons"), dict) else {}
    st = ac._f(e.get("start", 0.17), 0.17, 0, 0.9)
    en = ac._f(e.get("end", 0.96), 0.96, 0.1, 1.0)
    W = D.get("winglets") if isinstance(D.get("winglets"), dict) else {}
    wl_on = ac._b(W.get("on"), True)
    if ow["kink"]["on"]:
        st = max(st, ow["kink"]["y"] / b2)                       # los elevones van en el tramo exterior
    if wl_on:
        en = min(en, 1 - 3 / b2)                                 # ≥ 3 mm de holgura con la deriva
    st = min(st, en - 0.05)
    cm = e.get("chord_mm")
    ow["elevons"] = {"on": ac._b(e.get("on"), True), "hinge": ac._f(e.get("hinge", 0.78), 0.78, 0.4, 0.95),
                     "chord_mm": _num_or_none(cm, 30, 5, 0.6 * min(ow["tip_chord"], ow["root_chord"])),
                     "start": round(max(st, 0.0), 6), "end": round(en, 6), "gap": ac._f(e.get("gap", 0.8), 0.8, 0.1, 5)}
    o["winglets"] = {"on": wl_on, "airfoil": ac._af_id(W.get("airfoil"), "naca:0008"),
                     "height": ac._f(W.get("height", 90), 90, 10, 1000), "root_chord": ac._f(W.get("root_chord", 110), 110, 10, 800),
                     "tip_chord": ac._f(W.get("tip_chord", 55), 55, 5, 800), "sweep": ac._f(W.get("sweep", 40), 40, -300, 1000),
                     "cant": ac._f(W.get("cant", 0), 0, 0, 20), "x_off": _num_or_none(W.get("x_off"), 0, -500, 1500),
                     "structure": ac._surf_struct(W.get("structure"), {"mode": "solid"})}
    P = D.get("pod") if isinstance(D.get("pod"), dict) else {}
    o["pod"] = {"on": ac._b(P.get("on"), True), "x": ac._f(P.get("x", 10), 10, -1000, 5000), "length": ac._f(P.get("length", 190), 190, 20, 2000),
                "width": ac._f(P.get("width", 60), 60, 10, 600), "height": ac._f(P.get("height", 38), 38, 5, 300),
                "z": _num_or_none(P.get("z"), 0, -500, 500), "round": ac._f(P.get("round", 0.7), 0.7, 0, 1),
                "wall": ac._f(P.get("wall", 1.0), 1.0, 0.4, 5), **_pod().extra(P)}
    M = D.get("motor") if isinstance(D.get("motor"), dict) else {}
    pat = str(M.get("pattern", "16x19"))
    if not re.match(r"^\d{1,2}(\.\d)?x\d{1,2}(\.\d)?$", pat):
        pat = "16x19"
    o["motor"] = {"mount": M.get("mount") if M.get("mount") in ("pusher", "none") else "pusher",
                  "prop_d": ac._f(M.get("prop_d", 127), 127, 20, 600), "len": ac._f(M.get("len", 32), 32, 0, 300),
                  "x_frac": ac._f(M.get("x_frac", 0.75), 0.75, 0.3, 1.0), "pattern": pat, "shaft": ac._f(M.get("shaft", 8), 8, 0, 40)}
    T = D.get("tailless") if isinstance(D.get("tailless"), dict) else {}
    o["tailless"] = {"static_margin": ac._f(T.get("static_margin", 0.10), 0.10, -0.3, 0.5), "cl_design": ac._f(T.get("cl_design", 0.2), 0.2, 0.02, 1.5)}
    C = D.get("cuts") if isinstance(D.get("cuts"), dict) else {}
    o["cuts"]["pod"] = ac._cuts(C.get("pod"), o["pod"]["x"], o["pod"]["x"] + o["pod"]["length"])
    o["print"]["cg_mark"] = ac._b((D.get("print") or {}).get("cg_mark"), True)
    m = D.get("mass") if isinstance(D.get("mass"), dict) else {}
    o["mass"].update(battery_g=ac._f(m.get("battery_g", 150), 150, 0, 10000), battery_len=ac._f(m.get("battery_len", 70), 70, 5, 1000),
                     motor_g=ac._f(m.get("motor_g", 35), 35, 0, 5000), servo_g=ac._f(m.get("servo_g", 9), 9, 0, 500),
                     rx_esc_g=ac._f(m.get("rx_esc_g", 35), 35, 0, 2000))
    if ow["twist_auto"]:                                         # la torsión sugerida (Panknin) manda mientras twist_auto = true
        try:
            pk = panknin_design(o)
            if pk["twist_suggested"] is not None:
                ow["twist"] = pk["twist_suggested"]
        except Exception:
            pass
    return o


# ----------------------------------------------------------------------------------------------------------- planta y estabilidad
def _kink(w):
    k = w.get("kink")
    return k if isinstance(k, dict) and k.get("on") else None


def chord_at(w, y):
    k, b2 = _kink(w), w["span"] / 2
    if not k:
        return w["root_chord"] + (w["tip_chord"] - w["root_chord"]) * y / b2
    if y <= k["y"]:
        return w["root_chord"] + (k["chord"] - w["root_chord"]) * y / k["y"]
    return k["chord"] + (w["tip_chord"] - k["chord"]) * (y - k["y"]) / (b2 - k["y"])


def xle_at(w, y):
    """X absoluta del borde de ataque en la estación y (planta, sin torsión)."""
    k, b2 = _kink(w), w["span"] / 2
    if not k:
        return w["x"] + w["sweep"] * y / b2
    if y <= k["y"]:
        return w["x"] + k["sweep"] * y / k["y"]
    return w["x"] + k["sweep"] + (w["sweep"] - k["sweep"]) * (y - k["y"]) / (b2 - k["y"])


def planform(w):
    """Superficie, MAC, punto neutro y ángulos (anexo §5.1). mm, mm², grados."""
    b2, cr, ct, sw, x = w["span"] / 2, w["root_chord"], w["tip_chord"], w["sweep"], w["x"]
    k = _kink(w)
    pans = [(0.0, b2, cr, ct, 0.0, sw)] if not k else [(0.0, k["y"], cr, k["chord"], 0.0, k["sweep"]), (k["y"], b2, k["chord"], ct, k["sweep"], sw)]
    SS = Sm = Sy = Sx = 0.0
    for y0, y1, a, c, s0, s1 in pans:
        s = y1 - y0
        Si = s * (a + c) / 2
        maci = 2 / 3 * (a * a + a * c + c * c) / (a + c)
        f = (a + 2 * c) / (3 * (a + c))
        yi = y0 + s * f
        xlei = x + s0 + (s1 - s0) * f
        SS += Si
        Sm += Si * maci
        Sy += Si * yi
        Sx += Si * (xlei + maci / 4)
    S = 2 * SS
    mac = Sm / SS
    np_x = Sx / SS
    return {"S": S, "mac": mac, "y_mac": Sy / SS, "np_x": np_x, "x_le_mac": np_x - mac / 4,
            "phi_le": math.degrees(math.atan(sw / b2)), "phi25": math.degrees(math.atan((sw + 0.25 * (ct - cr)) / b2)),
            "lam": ct / cr, "AR": w["span"] ** 2 / S, "b2": b2}


def cg_x(w, sm):
    pf = planform(w)
    return pf["np_x"] - sm * pf["mac"]


def panknin(lam, AR, phi25, cm_r, cm_t, a0_r, a0_t, cl, sm):
    """Torsión de Panknin (anexo §5.3). Ángulos en grados; negativo = lavado (misma convención que wing.twist)."""
    k1 = 0.25 * (3 + 2 * lam + lam * lam) / (1 + lam + lam * lam)
    k2 = 1 - k1
    cmm = k1 * cm_r + k2 * cm_t
    r = {"k1": k1, "k2": k2, "cm_mean": cmm, "alpha_total": None, "alpha_geo": None, "twist_suggested": None, "clamped": False}
    if phi25 < 5:                                  # ala recta («tablón»): la fórmula no vale (división por ~0)
        return r
    at = (cmm - cl * sm) / (1.4e-5 * AR ** 1.43 * phi25)
    ag = at - (a0_r - a0_t)
    tw = min(max(ag, -8.0), 2.0)
    r.update(alpha_total=at, alpha_geo=ag, clamped=tw != ag, twist_suggested=math.floor(tw * 10 + 0.5) / 10)
    return r


def _wing_aero(w):
    ra = aero(w["airfoil"])
    ta = aero(w["tip_airfoil"] or w["airfoil"])
    return ra, ta


def panknin_design(d):
    w, T = d["wing"], d["tailless"]
    pf = planform(w)
    ra, ta = _wing_aero(w)
    return panknin(pf["lam"], pf["AR"], pf["phi25"], ra["cm"], ta["cm"], ra["alpha0"], ta["alpha0"], T["cl_design"], T["static_margin"])


def _blend(w, t):
    """Perfil local normalizado (xs, zu, zl) en t (mezcla lineal raíz → punta, como Surf.af)."""
    a = ac.get_airfoil(w["airfoil"])
    b = ac.get_airfoil(w["tip_airfoil"] or w["airfoil"])
    tt = min(max(t, 0.0), 1.0)
    if b is a:
        return a["xs"], a["zu"], a["zl"]
    return a["xs"], a["zu"] + (b["zu"] - a["zu"]) * tt, a["zl"] + (b["zl"] - a["zl"]) * tt


def _T_m(w, y, f):
    """Espesor relativo y línea media (fracción de cuerda) del perfil local en la fracción f."""
    xs, zu, zl = _blend(w, y / (w["span"] / 2))
    return float(np.interp(f, xs, zu - zl)), float(np.interp(f, xs, 0.5 * (zu + zl)))


def _straight_surf(w):
    a = ac.get_airfoil(w["airfoil"])
    return FWSurf(w, a, ac.get_airfoil(w["tip_airfoil"]) if w["tip_airfoil"] else a)


def spar_data(w, clear=0.2):
    """Por larguero: y_end, pendiente en planta g, ángulo, largo de cada tubo y si cabe (anexo §2.4)."""
    b2, wall = w["span"] / 2, w["structure"]["wall"]
    out = []
    for s in w.get("spars", []):
        ye = s.get("end", 1.0) * b2
        x0 = w["x"] + s["pos"] * w["root_chord"]
        if s.get("line") == "straight":                    # recto: uno solo que cruza (aircraft_mandos.spar_line)
            surf = _straight_surf(w)
            ye = ac._mnd().spar_line(surf, s, clear)[0]
            thr = ac._mnd().through(surf, s)
            out.append({"d": s["d"], "pos": s["pos"], "end": ye / b2, "y_end": ye, "g": 0.0, "angle_deg": 0.0, "straight": True, "through": thr,
                        "len_each": (2 * ye if thr else ye) / math.cos(math.radians(w["dihedral"])), "fits": ye >= 15, "bad_y": None if ye >= 15 else 0.0})
            continue
        x1 = xle_at(w, ye) + s["pos"] * chord_at(w, ye)
        g = (x1 - x0) / ye if ye > 0 else 0.0
        L = max(ye - 1, 0.0) * math.sqrt(1 + g * g + math.tan(math.radians(w["dihedral"])) ** 2)
        need = s["d"] + 2 * wall + 1 if s.get("kind") != "printed" else 0.0     # viga impresa: no hay tubo que meter
        checks = [(ye, s["pos"])]
        k = _kink(w)
        if k and k["y"] < ye:
            yk = k["y"]
            checks.append((yk, (x0 + g * yk - xle_at(w, yk)) / chord_at(w, yk)))
        fits, bad_y = True, None
        for y, f in checks:
            T, _ = _T_m(w, y, f)
            if T * chord_at(w, y) < need:
                fits, bad_y = False, y
                break
        out.append({"d": s["d"], "pos": s["pos"], "end": s.get("end", 1.0), "y_end": ye, "g": g,
                    "angle_deg": math.degrees(math.atan(g)), "len_each": L, "fits": fits, "bad_y": bad_y})
    return out


def joiner_len_max(w):
    """Largo máximo de la unión central (anexo §2.4): no choca con los largueros en V y cabe en el perfil."""
    j = w["joiner"]
    b2, wall, dj = w["span"] / 2, w["structure"]["wall"], j["d"]
    Xj = w["x"] + j["pos"] * w["root_chord"]
    _, m0 = _T_m(w, 0.0, j["pos"])
    Zj = w["z"] + m0 * w["root_chord"]
    tan_d = math.tan(math.radians(w["dihedral"]))
    y_fit, y = 0, 0
    while y <= b2:
        c = chord_at(w, y)
        f = (Xj - xle_at(w, y)) / c
        if not (0.12 <= f <= 0.65):
            break
        T, m = _T_m(w, y, f)
        if T * c < dj + 2 * wall + 1:
            break
        if abs(Zj - (w["z"] + y * tan_d + m * c)) + dj / 2 + wall > T * c / 2:
            break
        y_fit = y
        y += 1
    lim = float(y_fit)
    for sd in spar_data(w):
        xs0 = w["x"] + sd["pos"] * w["root_chord"]
        if Xj > xs0 and sd["g"] > 1e-9:
            lim = min(lim, (Xj - xs0) / sd["g"] - (sd["d"] + dj) / 2 - 2)
    return max(2 * lim, 0.0), Xj, Zj


def winglet_x0(d):
    w, W = d["wing"], d["winglets"]
    xo = W["x_off"] if W["x_off"] is not None else w["tip_chord"] - W["root_chord"]
    return w["x"] + w["sweep"] + xo


def fins(d, pf):
    W = d["winglets"]
    if not W["on"]:
        return {"area_ratio": 0.0, "vv": 0.0, "area_each_mm2": 0.0}
    cr, ct, H = W["root_chord"], W["tip_chord"], W["height"]
    Sf = H * (cr + ct) / 2
    lf = ct / cr
    macf = 2 / 3 * cr * (1 + lf + lf * lf) / (1 + lf)
    zf = H * (1 + 2 * lf) / (3 * (1 + lf))
    xac = winglet_x0(d) + W["sweep"] * zf / H + macf / 4
    return {"area_ratio": 2 * Sf / pf["S"], "vv": 2 * Sf * (xac - pf["np_x"]) / (pf["S"] * d["wing"]["span"]), "area_each_mm2": Sf}


def _elev(w):
    """wing.elevons, o lo que cubren los mandos de wing.controls si el diseño trae la lista (anexo 3)."""
    if isinstance(w.get("controls"), list):
        from mech3d import aircraft_ctx
        return aircraft_ctx.fw_elevons(w)
    return w["elevons"]


def elevon_fracs(w):
    e = _elev(w)
    b2 = w["span"] / 2
    if e["chord_mm"] is not None:
        ym = 0.5 * (e["start"] + e["end"]) * b2
        cf = e["chord_mm"] / chord_at(w, ym)
    else:
        cf = 1 - e["hinge"]
    return {"chord_frac": cf, "span_frac": e["end"] - e["start"]}


def _fmt_cm(v):
    return f"{v:+.4f}"


def _W(out, wid, lvl, msg):
    out.append({"id": wid, "lvl": lvl, "msg": msg})


def fw_stats(d):
    """Datos de vuelo del ala volante (anexo §5.6) + claves de la base para el LEEME/página. Avisos: [{id, lvl: bad|warn|info, msg}]."""
    w, T, ms = d["wing"], d["tailless"], d["mass"]
    pf = planform(w)
    sm, cl = T["static_margin"], T["cl_design"]
    S, mac, b2 = pf["S"], pf["mac"], pf["b2"]
    xcg = pf["np_x"] - sm * mac
    warns = []
    try:
        ra, ta = _wing_aero(w)
    except Exception:
        ra = ta = {"alpha0": 0.0, "cm0": 0.0, "cm": 0.0, "cm_src": "calc", "re_min": None, "cm0_pub": None}
        _W(warns, "W0", "warn", "No se pudo leer el perfil del ala: los datos de torsión no son fiables.")
    pk = panknin(pf["lam"], pf["AR"], pf["phi25"], ra["cm"], ta["cm"], ra["alpha0"], ta["alpha0"], cl, sm)
    S_m2 = S / 1e6
    V = math.sqrt(2 * ms["target_g"] / 1000 * 9.81 / (1.225 * S_m2 * cl))
    re_root = V * w["root_chord"] / 1000 / 1.5e-5
    re_tip = V * w["tip_chord"] / 1000 / 1.5e-5
    wl = ms["target_g"] / (S / 1e4)
    fn = fins(d, pf)
    ef = elevon_fracs(w)
    sps = spar_data(w, d["print"]["clear"])
    jl = joiner_len_max(w)[0] if w["joiner"]["on"] else None
    tw, phi25, cmm = w["twist"], pf["phi25"], pk["cm_mean"]
    # --- avisos (anexo §9)
    if sm <= 0:
        _W(warns, "W1", "bad", "¡Inestable! El CG está detrás del punto neutro: el ala no se podrá controlar. Adelanta el CG.")
    elif sm < 0.03:
        _W(warns, "W2", "bad", "CG muy atrás: muy sensible. Para empezar usa un margen del 10 %.")
    elif sm > 0.18:
        _W(warns, "W3", "warn", "CG muy adelante: volará «pesada» y necesitará elevones arriba. Prueba 8–12 %.")
    if cmm < -0.02:
        _W(warns, "W4", "warn", f"Este perfil hace picar el morro (Cm0 = {_fmt_cm(cmm)}). En un ala volante usa un perfil «reflex» de la lista.")
    if phi25 < 15 and cmm < -0.01 and tw > -1:
        _W(warns, "W5", "bad", "Poca flecha + perfil normal + sin torsión: no se puede equilibrar. Usa perfil reflex, o más flecha (≥ 20°) y torsión.")
    if phi25 < 5 and cmm < cl * sm - 0.005:
        _W(warns, "W6", "bad", f"Ala recta («tablón»): necesita un perfil con reflex fuerte (Cm0 ≈ {_fmt_cm(cl * sm)}). El elegido tiene {_fmt_cm(cmm)}.")
    if pk["alpha_geo"] is not None:
        rec = f"{pk['twist_suggested']:.1f}"
        if tw - pk["alpha_geo"] > 2:
            _W(warns, "W7", "warn", f"Poca torsión (recomendado {rec}°): tendrás que subir un poco los elevones.")
        elif tw - pk["alpha_geo"] < -2:
            _W(warns, "W7b", "warn", f"Demasiada torsión (recomendado {rec}°): más resistencia y elevones abajo.")
    if tw > 0 and phi25 >= 5:
        _W(warns, "W8", "bad", "Torsión positiva en un ala en flecha: la punta entrará en pérdida primero. Usa torsión negativa (lavado).")
    if pf["lam"] < 0.35:
        _W(warns, "W9", "warn", "Puntas muy estrechas: entran en pérdida antes. Usa λ ≥ 0.4 o más torsión.")
    if phi25 > 35:
        _W(warns, "W10", "warn", "Mucha flecha: más difícil de controlar a baja velocidad. Para empezar, 15–25°.")
    elif phi25 > 20:
        _W(warns, "W10", "info", "Mucha flecha: más difícil de controlar a baja velocidad. Para empezar, 15–25°.")
    e = _elev(w)
    if any(c["type"] == "flap" for c in (w.get("controls") or [])):
        _W(warns, "W23", "warn", "Un flap en un ala volante cambia mucho el equilibrio (sube o baja el morro): úsalo con poco recorrido.")
    if not e["on"]:
        _W(warns, "W11", "bad", "Sin elevones el ala no se puede controlar: actívalos.")
    else:
        cf, sf = ef["chord_frac"], ef["span_frac"]
        if cf < 0.15 or sf < 0.4:
            _W(warns, "W11", "bad", "Elevones pequeños: poco control.")
        elif cf > 0.32:
            _W(warns, "W11", "bad", "Elevones muy grandes: muy sensible.")
        elif cf < 0.18 or sf < 0.5:
            _W(warns, "W11", "warn", "Elevones pequeños: poco control.")
        elif cf > 0.28:
            _W(warns, "W11", "warn", "Elevones muy grandes: muy sensible.")
        mo = d["motor"]
        if mo["mount"] == "pusher" and e["start"] * b2 < mo["prop_d"] / 2 + 8 + e["gap"] + 2:
            _W(warns, "W12", "bad", "La hélice tocaría los elevones: empieza los elevones más afuera.")
    if not d["winglets"]["on"]:
        if phi25 < 25:
            _W(warns, "W13", "warn", "Sin derivas y con poca flecha le falta estabilidad de dirección: activa las derivas.")
    else:
        ar = fn["area_ratio"]
        if ar < 0.04 and phi25 < 25:
            _W(warns, "W14", "bad", f"Derivas pequeñas ({ar * 100:.1f} % del ala; mejor 6–12 %): poca estabilidad de dirección.")
        elif ar < 0.06:
            _W(warns, "W14", "warn", f"Derivas pequeñas ({ar * 100:.1f} % del ala; mejor 6–12 %).")
        elif ar > 0.12:
            _W(warns, "W14", "warn", f"Derivas grandes ({ar * 100:.1f} % del ala; mejor 6–12 %): más resistencia.")
    if wl > 45:
        _W(warns, "W15", "warn", "Muy cargada: el lanzamiento a mano será difícil. Aligera o agranda el ala.")
    for aid, a, re in ((w["tip_airfoil"] or w["airfoil"], ta, re_tip), (w["airfoil"], ra, re_root)):
        if a["re_min"] and re < a["re_min"]:
            _W(warns, "W16", "warn", f"El perfil {aid} trabaja mejor por encima de Re {a['re_min']:,}; aquí ~{re:,.0f}. "
                                     "Usa más cuerda o un perfil para Re bajo.".replace(",", " "))
            break
    for s in sps:
        if not s["fits"]:
            _W(warns, "W17", "bad", f"El larguero de {s['d']:g} mm no cabe en {s['bad_y']:.0f} mm: acórtalo (end) o usa uno más fino.")
    if jl is not None and w["joiner"]["len"] > jl + 1e-9:
        _W(warns, "W18", "bad", f"La unión central es demasiado larga: máximo {jl:.0f} mm.")
    if w["dihedral"] > 3 and phi25 > 15:
        _W(warns, "W19", "info", "La flecha ya da estabilidad lateral; con diedro extra puede balancearse. Prueba 0–2°.")
    P, mo = d["pod"], d["motor"]
    if P["on"] and mo["mount"] == "pusher" and P["x"] + P["length"] > w["x"] + mo["x_frac"] * w["root_chord"] - 5:
        _W(warns, "W20", "bad", "La cápsula llega al motor: acórtala o muévela.")
    if pk["clamped"]:
        _W(warns, "W21", "warn", f"La fórmula pide {pk['alpha_geo']:.1f}°: demasiado. Usa un perfil con más reflex, más flecha o menos margen.")
    if ra["cm_src"] != "publ" or ta["cm_src"] != "publ":
        _W(warns, "W22", "info", "Cm0 estimado: la torsión sugerida es aproximada (±2–3°).")
    r6 = lambda v, n=4: None if v is None else round(v, n)
    st = {
        "type": "flying_wing", "S_dm2": round(S / 1e4, 3), "AR": round(pf["AR"], 4), "taper": round(pf["lam"], 4),
        "mac": round(mac, 3), "y_mac": round(pf["y_mac"], 3), "x_le_mac": round(pf["x_le_mac"], 3), "np_x": round(pf["np_x"], 3),
        "cg_x": round(xcg, 3), "cg_from_le": round(xcg - w["x"], 3), "cg_mac_pct": round(25 - 100 * sm, 2), "static_margin": sm,
        "sweep_le_deg": round(pf["phi_le"], 4), "sweep_c4_deg": round(phi25, 4), "wing_loading": round(wl, 3),
        "v_cruise": round(V, 2), "re_root": round(re_root), "re_tip": round(re_tip),
        "panknin": {"k1": round(pk["k1"], 5), "k2": round(pk["k2"], 5), "cm_root": ra["cm"], "cm_tip": ta["cm"],
                    "cm_src_root": ra["cm_src"], "cm_src_tip": ta["cm_src"], "a0_root": ra["alpha0"], "a0_tip": ta["alpha0"],
                    "cm_mean": round(cmm, 6), "alpha_total": r6(pk["alpha_total"]), "alpha_geo": r6(pk["alpha_geo"]),
                    "twist_suggested": pk["twist_suggested"], "clamped": pk["clamped"]},
        "fins": {"area_ratio": round(fn["area_ratio"], 4), "vv": round(fn["vv"], 5)},
        "elevons": {"chord_frac": round(ef["chord_frac"], 4), "span_frac": round(ef["span_frac"], 4)},
        "spars": [{"d": s["d"], "pos": s["pos"], "len_each": round(s["len_each"], 1), "angle_deg": round(s["angle_deg"], 2), "fits": s["fits"]}
                  for s in sps],
        "joiner": {"len_max": None if jl is None else round(jl, 1), "len": w["joiner"]["len"] if w["joiner"]["on"] else None},
        "warnings": warns,
        # claves de la base (LEEME, página): las de cola valen null en un ala volante
        "wing_area_dm2": round(S / 1e4, 2), "aspect_ratio": round(pf["AR"], 2), "mac_x": round(pf["x_le_mac"], 1),
        "mac_y": round(pf["y_mac"], 1), "cg_min": round(pf["np_x"] - 0.12 * mac, 1), "cg_max": round(pf["np_x"] - 0.06 * mac, 1),
        "target_g": ms["target_g"], "htail_area_dm2": None, "lh": None, "vh": None, "vtail_area_dm2": None, "lv": None, "vv": None,
    }
    return st


def en_espuma(d, raw):
    """El ala volante de foamboard: misma ala, pero su caja de batería va donde dice raw.pod.foam = {dx: mm hacia atrás respecto de la impresa, k: largo respecto de la impresa}
    (lo pone el asistente: la espuma pesa la mitad y, con la batería donde la impresa, el morro cae). Sin eso, d tal cual. = enEspuma de tailless.js"""
    P = (raw or {}).get("pod")
    q = P.get("foam") if isinstance(P, dict) else None
    if not (isinstance(q, dict) and is_fw(d) and d["pod"]["on"]):
        return d
    dx, k = ac._f(q.get("dx"), 0, -500, 500), ac._f(q.get("k"), 1, 0.3, 2)
    return dict(d, pod=dict(d["pod"], x=round(d["pod"]["x"] + dx, 1), length=max(20.0, math.floor(d["pod"]["length"] * k + 0.5)), foam=True))


def balance(d, items, tubes=True):
    """Ayuda de equilibrado (anexo §5.5). items: [(masa g, X del centroide)] de las piezas impresas."""
    w, P, mo, ms, e = d["wing"], d["pod"], d["motor"], d["mass"], _elev(d["wing"])
    pf = planform(w)
    xcg = pf["np_x"] - d["tailless"]["static_margin"] * pf["mac"]
    b2, x, cr = pf["b2"], w["x"], w["root_chord"]
    mj = [(float(m), float(X)) for m, X in items if m]
    for q in (w.get("spars") or []) if tubes else []:         # tubos de carbono (tubes=False: en foamboard ya van con las piezas)
        ln, D = b2 * (q.get("end") or 1), q["d"]
        g = 0.0010 * D * D if D <= 4 else 0.00155 * math.pi / 4 * (D * D - (D - 2) ** 2)
        if q.get("line") == "straight":
            mj.append((2 * ac._mnd().spar_line(_straight_surf(w), q, d["print"]["clear"])[0] * g, x + q["pos"] * cr))
            continue
        mj.append((2 * ln * math.hypot(1, w["sweep"] / b2) * g, xle_at(w, ln / 2) + (q.get("pos") or 0.28) * chord_at(w, ln / 2)))
    mj += ac._mnd().rod_items(d) if tubes else []             # varillas de las bisagras
    if mo["mount"] == "pusher" and ms["motor_g"] > 0:
        mj.append((ms["motor_g"], x + mo["x_frac"] * cr + mo["len"] / 2))
    if d.get("radio") and not d["radio"].get("solo"):       # servos puestos en «Servos y mandos»: cada uno en su sitio
        from mech3d import radio_links
        mj += radio_links.mass_items(d)
    elif e["on"] and ms["servo_g"] > 0:
        ys = min(e["start"] + 0.08, e["end"]) * b2
        hf = e["hinge"] if e["chord_mm"] is None else 1 - e["chord_mm"] / chord_at(w, ys)
        mj.append((2 * ms["servo_g"], xle_at(w, ys) + (hf - 0.12) * chord_at(w, ys)))
    if ms["rx_esc_g"] > 0:
        mj.append((ms["rx_esc_g"], P["x"] + 0.5 * P["length"] if P["on"] else x + 0.4 * cr))
    mb, Lb = ms["battery_g"], ms["battery_len"]
    Sm = sum(m for m, _ in mj)
    Smx = sum(m * X for m, X in mj)
    M = Sm + mb
    xmin, xmax = (P["x"] + 0.15 * P["length"], P["x"] + 0.85 * P["length"]) if P["on"] else (x + 0.10 * cr, x + 0.55 * cr)
    r = {"cg_x": round(xcg, 1), "mass_total_g": round(M, 1), "bay": [round(xmin, 1), round(xmax, 1)]}
    if mb <= 0:
        cg_now = Smx / Sm if Sm else xcg
        r.update(status="no_battery", text=f"Sin batería, el CG queda a {cg_now - x:.0f} mm del borde de ataque central (debe estar a {xcg - x:.0f} mm).")
        return r
    xb = (M * xcg - Smx) / mb
    r["x_battery"] = round(xb, 1)
    if xmin + Lb / 2 <= xb <= xmax - Lb / 2:
        r.update(status="ok", from_le=round(xb - x, 1),
                 text=f"Pon la batería con su centro a {xb - x:.0f} mm del borde de ataque central.")
    elif xb < xmin + Lb / 2:
        xbf = xmin + Lb / 2
        xl = (P["x"] + 10) if P["on"] else (x + 5)
        ml = (M * xcg - Smx - mb * xbf) / (xl - xcg)
        r.update(status="nose_weight", from_le=round(xbf - x, 1), ballast_g=round(ml, 1), ballast_from_le=round(xl - x, 1),
                 text=f"Pon la batería lo más adelante posible (centro a {xbf - x:.0f} mm del borde de ataque central) "
                      f"y añade {ml:.0f} g en el morro de la cápsula.")
    else:
        xbf = xmax - Lb / 2
        cg_now = (Smx + mb * xbf) / M
        smr = (pf["np_x"] - cg_now) / pf["mac"]
        r.update(status="tail_light", from_le=round(xbf - x, 1), sm_result=round(smr, 3),
                 text=f"Pon la batería lo más atrás posible (centro a {xbf - x:.0f} mm del borde de ataque central): el margen queda en "
                      f"{smr * 100:.0f} %" + (" (más estable; está bien)." if smr <= 0.18 else ": demasiado; aligera el morro."))
    return r


def finish_stats(stats, d, out, info):
    """Tras /build: los largueros en el formato del anexo y la ayuda de equilibrado con las masas y centroides reales."""
    st = fw_stats(d)
    stats["spars"] = st["spars"]
    stats["warnings"] = st["warnings"]
    items = [(p.get("mass_g", 0), (p.get("centroid") or [None])[0]) for p in out]
    if all(X is not None for _, X in items):
        stats["balance"] = balance(d, items)


# ----------------------------------------------------------------------------------------------------------- geometría
class FWSurf(ac.Surf):
    """Ala del ala volante: como la base, con quiebro opcional (dos tramos) y bisagra de cuerda constante para los elevones."""

    def __init__(self, w, afr, aft, hinge_mm=None):
        super().__init__("wing", w, afr, aft)
        k = _kink(w)
        self.k = (k["y"], k["chord"], k["sweep"]) if k else None
        self.hinge_mm = hinge_mm

    def chord(self, t):
        if self.k is None:
            return super().chord(t)
        y, (yk, ck, sk) = t * self.L, self.k
        if y <= yk:
            return self.cr + (ck - self.cr) * y / yk
        return ck + (self.ct - ck) * (y - yk) / (self.L - yk)

    def xle(self, t):
        if self.k is None:
            return super().xle(t)
        y, (yk, ck, sk) = t * self.L, self.k
        if y <= yk:
            return self.x0 + sk * y / yk
        return self.x0 + sk + (self.sw - sk) * (y - yk) / (self.L - yk)

    def hinge_fn(self, sa, sb, frac):
        if self.hinge_mm is None:
            return super().hinge_fn(sa, sb, frac)
        fa, fb = 1 - self.hinge_mm / self.chord(sa / self.L), 1 - self.hinge_mm / self.chord(sb / self.L)
        A, B = self.point(sa / self.L, fa), self.point(sb / self.L, fb)

        def f(s):
            u = (s - A[1]) / (B[1] - A[1]) if abs(B[1] - A[1]) > 1e-9 else 0.0
            return A[0] + (B[0] - A[0]) * u, A[2] + (B[2] - A[2]) * u
        return f, (B[0] - A[0]) / (B[1] - A[1]) if abs(B[1] - A[1]) > 1e-9 else 0.0


def make_surf(d, afs):
    w = d["wing"]
    e = w["elevons"]
    cm = e["chord_mm"] if e["on"] and not isinstance(w.get("controls"), list) else None    # con lista de mandos: bisagra por fracción
    return FWSurf(w, afs[w["airfoil"]], afs[w["tip_airfoil"] or w["airfoil"]], cm)


def wing_cuts(d):
    """Cortes del ala + el del quiebro (siempre; cada pieza es un loft de un solo tramo)."""
    cuts = list(d["cuts"]["wing"])
    k = _kink(d["wing"])
    if k:
        cuts = [c for c in cuts if abs(c - k["y"]) >= 8] + [round(k["y"], 2)]
    return sorted(cuts)


def elevon_ctrl(d, surf, warns):
    e = d["wing"]["elevons"]
    if not e["on"] or isinstance(d["wing"].get("controls"), list):     # con lista de mandos los hace aircraft_ctx (anexo 3)
        return None
    L, g = surf.L, e["gap"]
    sa, sb = e["start"] * L, e["end"] * L
    if sb - sa < 30:
        warns.append("Los elevones quedan demasiado cortos (< 30 mm): no se generan.")
        return None
    hinge = e["hinge"] if e["chord_mm"] is None else 1 - e["chord_mm"] / surf.chord(0.5 * (sa + sb) / L)
    return {"sa": sa, "sb": sb, "hinge": hinge, "gap": g, "label": "Elevón", "group": "elevon"}


def _pod_k(u):
    if u < 0.25:
        return 0.3 + 0.7 * math.sin(math.pi / 2 * u / 0.25)
    if u <= 0.75:
        return 1.0
    return 1 - 0.5 * (u - 0.75) / 0.25


def _pod():
    from mech3d import aircraft_pod                         # cápsula: formas (pod.shape), cortes y tapa
    return aircraft_pod


def zl_min(aid):
    """Mínimo del intradós (cuerda 1) sobre los puntos del .dat (tabla de prueba §7.4: MH 45 → −0.032953)."""
    return aero(aid)["zl_min"]


def pod_zb(d, afr=None):
    """Z del fondo plano de la cápsula: pod.z o, automático, justo dentro de la piel inferior del ala en la raíz."""
    P, w = d["pod"], d["wing"]
    if P["z"] is not None:
        return P["z"]
    return w["z"] + zl_min(w["airfoil"]) * w["root_chord"] + w["structure"]["wall"]


def pod_sec(P, X, zb, off=0.0, drop=0.0, K=48):
    """Sección de la cápsula en X (fondo plano en zb + cúpula superelíptica); off = hacia dentro; drop = prolonga hacia abajo."""
    u = min(max((X - P["x"]) / P["length"], 0.0), 1.0)
    k = _pod().k(P, u)
    n = 2 + 8 * (1 - P["round"])
    a = max(k * P["width"] / 2 - off, 0.4)
    h = max(k * P["height"] - 2 * off, 0.4)
    z0 = zb + off
    ph = np.linspace(0, np.pi, K)
    c, s = np.cos(ph), np.sin(ph)
    y = a * np.sign(c) * np.abs(c) ** (2 / n)
    z = z0 + h * np.abs(s) ** (2 / n)
    pts = [(X, yy, zz) for yy, zz in zip(y, z)]
    if drop:
        pts += [(X, -a, z0 - drop), (X, a, z0 - drop)]
    return np.array(pts)


def pod_stations(P, X0, X1, extra=()):
    us = [0, 0.03, 0.07, 0.11, 0.15, 0.19, 0.22, 0.25, 0.75, 1.0]
    xs = [P["x"] + u * P["length"] for u in us] + list(extra)
    mid = sorted(set(round(x, 4) for x in xs if X0 + 0.3 < x < X1 - 0.3))
    return [X0] + mid + [X1]


def pod_loft(P, zb, off=0.0, drop=0.0):
    X0, X1 = P["x"] + off, P["x"] + P["length"] - off
    return ac._loft([pod_sec(P, X, zb, off, drop) for X in pod_stations(P, X0, X1)])


def bay_tool(d, surf, grow=0.0, drop=0.0, ext=0.0):
    """Bahía de la batería en el centro del ala: prisma de secciones rectangulares (simétrico en Y) bajo la cápsula, con el fondo
    justo encima de la cara interior de la piel inferior (la piel de abajo no se abre) y abierto hacia arriba.
    Semiancho = k·ancho/2 − 2·pared (queda un anillo de ala de 2 paredes donde se apoya la tapa). grow/drop/ext: versión engordada
    (más ancha, más honda y más larga) para quitar el vacío interior alrededor de la bahía en modo hueco."""
    P, w = d["pod"], d["wing"]
    wall = w["structure"]["wall"]
    ab_max = P["width"] / 2 - 2 * wall
    if ab_max < 3:
        return None
    curves = []
    for y in (0.0, ab_max / 2, ab_max):
        t = y / surf.L
        Q, _ = surf.inner(t, wall)
        if Q is None:
            return None
        Pl = surf.place(t, Q[len(Q) // 2:])                     # cara interior de la piel inferior, del BA al BF
        curves.append((Pl[:, 0], Pl[:, 2]))
    xa = max(P["x"] + P["wall"], max(c[0][0] for c in curves) + 0.5)
    xb = min(P["x"] + P["length"] - P["wall"], min(c[0][-1] for c in curves) - 0.5)
    if xb - xa < 5:
        return None
    xs = set(np.linspace(xa, xb, max(8, int((xb - xa) / 6) + 1)).round(4))
    xs |= {round(P["x"] + u * P["length"], 4) for u in (0.03, 0.07, 0.11, 0.15, 0.19, 0.25, 0.75) if xa < P["x"] + u * P["length"] < xb}
    xs = sorted(xs)
    if ext:
        xs = [xa - ext] + xs + [xb + ext]
    top = w["z"] + w["span"] / 2 * abs(math.tan(math.radians(w["dihedral"]))) + max(w["root_chord"], P["height"]) + 50
    secs = []
    for X in xs:
        k = _pod().k(P, (X - P["x"]) / P["length"])
        ab = k * P["width"] / 2 - 2 * wall + grow
        zf = max(float(np.interp(X, cx, cz)) for cx, cz in curves) + 0.3 - drop
        secs.append([(X, -ab, zf), (X, ab, zf), (X, ab, top), (X, -ab, top)])
    return ac._loft(secs)


def wing_grown(surf, ext, off):
    """El ala engordada `off` entre ±ext (para restarla de la cápsula)."""
    ss = [ext] if surf.k is None or surf.k[0] >= ext else [surf.k[0], ext]
    right = [surf.place(s / surf.L, surf.outline(s / surf.L, off)) for s in ss]
    left = [P * np.array([1.0, -1.0, 1.0]) for P in right[::-1]]
    return ac._loft(left + [surf.place(0.0, surf.outline(0.0, off))] + right)


def _cg_groove(surf, xcg, ylim, depth, grow=0.0):
    secs = []
    for y in np.linspace(-1.0, ylim, 5):
        t = y / surf.L
        xs, zu, zl = surf.af(t)
        c = surf.chord(t)
        Pl = surf.place(t, np.c_[xs * c, zl * c])
        zl_x = float(np.interp(xcg, Pl[:, 0], Pl[:, 2]))
        hw = 0.5 + grow
        secs.append([(xcg - hw, y, zl_x - 3), (xcg + hw, y, zl_x - 3), (xcg + hw, y, zl_x + depth + grow), (xcg - hw, y, zl_x + depth + grow)])
    return ac._loft(secs)


def winglet_pins(d, surf):
    """Pasadores de la deriva: [(X, Z, profundidad en la deriva)] — sólo los que caben en el perfil de punta."""
    W, pr, e = d["winglets"], d["print"], _elev(d["wing"])
    if not W["on"]:
        return []
    X0, crf = winglet_x0(d), W["root_chord"]
    xlo, ct = surf.xle(1.0), surf.chord(1.0)
    r = (pr["pin_d"] + pr["clear"]) / 2
    afw = ac.get_airfoil(W["airfoil"])
    out = []
    for fr in (0.3, 0.6):
        X = X0 + fr * crf
        f = (X - xlo) / ct
        if not 0.06 <= f <= 0.92:
            continue
        _, th = surf.mid(1.0, f)
        if th < 2 * r + 2.4:
            continue
        if e["on"]:
            hf = e["hinge"] if e["chord_mm"] is None else 1 - e["chord_mm"] / ct
            if (X + r + 1.5 - xlo) / ct > hf - e["gap"] / ct:
                continue
        tf = 2 * float(np.interp(fr, afw["xs"], afw["zu"])) * crf          # espesor local de la deriva (plano-convexa)
        depth = min(pr["tenon_len"], 0.7 * tf)
        if depth < 2:
            continue
        out.append((X, float(surf.point(1.0, f)[2]), depth))
    return out


def wing_setup(d, afs, warns):
    """Lo que _build_surface necesita para el ala volante: (superficie, elevones, huecos a evitar, cortes).
    Cada hueco es (herramienta que se resta, herramienta engordada que se resta del vacío interior en modo hueco)."""
    w, pr = d["wing"], d["print"]
    surf = make_surf(d, afs)
    ctrl = elevon_ctrl(d, surf, warns)
    cuts = wing_cuts(d)
    wall, clear, b2 = w["structure"]["wall"], pr["clear"], surf.L
    avoid, key_tools = [], []
    mo = d["motor"]
    if mo["mount"] == "pusher":                                 # hueco de la hélice: caja |Y| ≤ R + 8, X ≥ X_n
        Xn, hw = w["x"] + mo["x_frac"] * w["root_chord"], mo["prop_d"] / 2 + 8
        a = ac._box((Xn, -hw, -ac.BIG), (Xn + 3000, hw, ac.BIG))
        avoid.append((a, ac._box((Xn - wall, -hw - wall, -ac.BIG), (Xn + 3000, hw + wall, ac.BIG))))
        key_tools.append(a)
    P = d["pod"]
    if P["on"] and P["x"] + P["length"] > w["x"] + 2 and P["x"] < w["x"] + w["root_chord"]:
        bay = bay_tool(d, surf)
        if bay is not None:
            bay.m3d_role = "bay"                                # aircraft_ctx: el canal del cable del servo acaba aquí
            avoid.append((bay, bay_tool(d, surf, grow=2 * wall, drop=8.0, ext=2 * wall)))
            key_tools.append(bay)
    if w["joiner"].get("why") == "straight":
        warns.append("El larguero recto ya cruza por donde iba la unión central: la unión sobra y se ha quitado.")
    if w["joiner"]["on"]:
        jl, Xj, Zj = joiner_len_max(w)
        L = min(w["joiner"]["len"], jl)
        if L >= 10:
            r = (w["joiner"]["d"] + clear) / 2
            a = ac._cyl((Xj, -L / 2 - 0.5, Zj), (Xj, L / 2 + 0.5, Zj), r)
            avoid.append((a, ac._cyl((Xj, -L / 2 - 2, Zj), (Xj, L / 2 + 2, Zj), r + 1.2)))
            key_tools.append(a)
        else:
            warns.append("La unión central no cabe en el perfil: no se hace su agujero.")
    for X, Z, _ in winglet_pins(d, surf):
        r, Lt = (pr["pin_d"] + clear) / 2, pr["tenon_len"]
        avoid.append((ac._cyl((X, b2 - Lt, Z), (X, b2 + 1, Z), r), ac._boss(surf, (X, b2 - Lt - 1.2, Z), (X, b2 + 2, Z), r + 1.2)))
    if pr["cg_mark"]:
        xcg = cg_x(w, d["tailless"]["static_margin"])
        ylim = min(0.3 * w["root_chord"], b2 - 2)
        if all(surf.xle(y / b2) + 3 < xcg < surf.xle(y / b2) + surf.chord(y / b2) - 3 for y in (0.0, ylim)):
            dep = min(0.6, wall / 2)
            avoid.append((_cg_groove(surf, xcg, ylim, dep), _cg_groove(surf, xcg, ylim, dep, grow=wall)))
    surf.fw_key_tools = key_tools
    surf.fw_avoid = [a for a, _ in avoid]
    return surf, ctrl, avoid, cuts


def winglet_shape(d, surf, afw):
    """Deriva derecha: parte baja vertical que tapa la punta + parte alta inclinada `cant` (anexo §2.2)."""
    W, w = d["winglets"], d["wing"]
    b2 = surf.L
    X0, Y0 = winglet_x0(d), b2
    Z0 = w["z"] + b2 * math.tan(math.radians(w["dihedral"]))
    xa = ac.cosine_grid(40)
    za = np.maximum(np.interp(xa, afw["xs"], afw["zu"]), 0.0)
    za[0] = za[-1] = 0.0

    def sec(c, O, n):
        O, n = np.asarray(O, float), np.asarray(n, float)
        return np.array([O + np.array([xa[i] * c, 0, 0]) + 2 * za[i] * c * n for i in range(len(xa) - 1, -1, -1)])

    hd = (-zl_min(w["tip_airfoil"] or w["airfoil"]) + 0.75 * abs(math.sin(math.radians(w["twist"])))) * w["tip_chord"] + 1
    crf, ctf, H, kap = W["root_chord"], W["tip_chord"], W["height"], math.radians(W["cant"])
    n0, nk = (0, 1, 0), (0, math.cos(kap), -math.sin(kap))
    lo, mid = sec(crf, (X0, Y0, Z0 - hd), n0), sec(crf, (X0, Y0, Z0), n0)
    top = sec(ctf, (X0 + W["sweep"], Y0 + H * math.sin(kap), Z0 + H * math.cos(kap)), nk)
    if kap < 1e-6:
        return ac._loft([lo, mid, top])
    return ac._single(ac._loft([lo, mid]).fuse(ac._loft([sec(crf, (X0, Y0, Z0), nk), top])))


def motor_mount_shape(d, surf):
    w, mo = d["wing"], d["motor"]
    Xn = w["x"] + mo["x_frac"] * w["root_chord"]
    Zm = float(surf.point(0.0, mo["x_frac"])[2])
    hw = min(20.0, mo["prop_d"] / 2 + 8 - 0.5)
    plate = ac._box((Xn, -hw, Zm - 20), (Xn + 3, hw, Zm + 20))
    A, B = (float(v) for v in mo["pattern"].split("x"))
    holes = [ac._cyl((Xn - 1, y, z), (Xn + 4, y, z), 1.6) for y, z in ((A / 2, Zm), (-A / 2, Zm), (0, Zm + B / 2), (0, Zm - B / 2))]
    if mo["shaft"] > 0:
        holes.append(ac._cyl((Xn - 1, 0, Zm), (Xn + 4, 0, Zm), mo["shaft"] / 2))
    return ac._single(plate.cut(*holes)), Xn, Zm


def _airfoils(d):
    w = d["wing"]
    ids = {w["airfoil"], w["tip_airfoil"] or w["airfoil"]}
    if d["winglets"]["on"]:
        ids.add(d["winglets"]["airfoil"])
    return {a: ac.get_airfoil(a) for a in ids}


def _recut(pieces, tools):
    """Seguro contra la booleana de OCC, que con varias herramientas a la vez a veces se salta una en silencio: si una pieza del ala
    (derecha) todavía tiene material dentro de un hueco (hélice, bahía, unión central, pasadores, ranura del CG), se vuelve a cortar
    con esa herramienta sola y se rehace su espejo izquierdo."""
    byid = {p["id"]: p for p in pieces}
    for p in pieces:
        if p["group"] != "wing" or not p["id"].startswith("wing_R"):
            continue
        sh, changed = p["shape"], False
        for t in tools:
            if not ac._bb_overlap(sh, t):
                continue
            try:
                if (sh & t).volume > 0.5:
                    sh, changed = ac._single(sh.cut(t)), True
            except Exception:
                pass
        if changed:
            p["shape"] = sh
            p.pop("mesh", None)
            q = byid.get(p["id"].replace("wing_R", "wing_L"))
            if q is not None:
                q["shape"] = sh.mirror(Plane.XZ)
                q.pop("mesh", None)


def components(d):
    """Piezas del ala volante en el mismo formato que aircraft._components: [(nombre, {pieces, warns, info})]."""
    afs = _airfoils(d)
    w, pr = d["wing"], d["print"]
    geo = {k: pr[k] for k in ("joint", "clear", "tenon_len", "pin_d", "pin_count")}
    nseg = len(wing_cuts(d)) + 1

    def run_wing():
        warns = []
        t0 = time.time()
        pieces, info, surf = ac._build_surface("wing", d, afs, None, None, warns)
        _recut(pieces, getattr(surf, "fw_avoid", []))
        out = []
        for p in pieces:
            if p["group"] == "wing":
                p["name"] = p["name"].replace("(raíz)", "(centro)")
            if p["group"] == "elevon":
                p["explode"] = [p["explode"][0], p["explode"][1], p["explode"][2] + 60]
            if p["id"] == "wing_key":
                tools = [t for t in getattr(surf, "fw_key_tools", []) if ac._bb_overlap(p["shape"], t)]
                if tools:                          # la llave no puede ocupar la bahía, el hueco de la hélice ni la unión central
                    sols = sorted(p["shape"].cut(*tools).solids(), key=lambda s: -s.volume)
                    sols = [s for s in sols if s.volume >= 300]
                    if not sols:
                        warns.append("La llave central no cabe junto a la cápsula y la hélice: une las semialas con la unión central y epoxi.")
                        continue
                    extra = {k: v for k, v in p.items() if k not in ("id", "name", "group", "shape", "bases", "explode", "solid_mode",
                                                                    "fallback", "dropped", "mesh")}
                    two = len(sols) > 1
                    for i, s in enumerate(sols[:2]):
                        front = two and s.center().X < sols[1 - i].center().X
                        q = ac._piece("wing_front_key" if front else "wing_key", p["name"] + ((" (delante)" if front else " (detrás)") if two else ""),
                                      "wing", s, p["bases"], [p["explode"][0] + (-15 if front else 15) * two, p["explode"][1], p["explode"][2]],
                                      solid_mode=True, fallback=True, **extra)
                        out.append(q)
                    continue
            out.append(p)
        info["time_s"] = round(time.time() - t0, 2)
        info["fw"] = {"spars": spar_data(w, pr["clear"]), "joiner": None}
        if w["joiner"]["on"]:
            jl = joiner_len_max(w)[0]
            info["fw"]["joiner"] = {"d": w["joiner"]["d"], "len": min(w["joiner"]["len"], jl), "len_max": jl}
        info["fw"]["pins"] = len(winglet_pins(d, surf))
        return {"pieces": out, "warns": warns, "info": info}

    comps = [("wing", ac._memo(ac._comp_cache, ac._ck("fw_wing", w, geo, d["cuts"]["wing"], d["pod"], d["motor"], d["winglets"],
                                                      d["tailless"], pr["cg_mark"]), run_wing, 24))]
    W = d["winglets"]
    if W["on"]:
        def run_winglets():
            warns = []
            t0 = time.time()
            surf = make_surf(d, afs)
            shape = winglet_shape(d, surf, afs[W["airfoil"]])
            pins = winglet_pins(d, surf)
            r = (pr["pin_d"] + pr["clear"]) / 2
            if pins:
                shape = ac._single(shape.cut(*[ac._cyl((X, surf.L - 1, Z), (X, surf.L + dp, Z), r) for X, Z, dp in pins]))
            else:
                warns.append("No caben pasadores entre el ala y las derivas: sólo se pegan (lija las caras y usa epoxi).")
            kap = math.radians(W["cant"])
            bases = [(0, -math.cos(kap), math.sin(kap))] + ([(0, -1, 0)] if kap > 1e-6 else [])
            p = ac._piece("winglet_R", "Deriva derecha", "winglet", shape, bases, (0, 30 * nseg + 40, 60), solid_mode=True, fallback=True,
                          seg=nseg - 1)
            q = ac._mirror_piece(p, "winglet_L", "Deriva izquierda")
            return {"pieces": [p, q], "warns": warns, "info": {"pins": len(pins), "time_s": round(time.time() - t0, 2)}}
        comps.append(("winglets", ac._memo(ac._comp_cache, ac._ck("fw_winglets", w, W, geo, d["cuts"]["wing"]), run_winglets, 24)))
    P = d["pod"]
    if P["on"]:
        def run_pod():
            from mech3d import aircraft_pod
            warns = []
            t0 = time.time()
            pieces, zb = aircraft_pod.build(d, make_surf(d, afs), warns)      # formas, cortes con labio y tapa sin picos
            return {"pieces": pieces, "warns": warns, "info": {"zb": zb, "time_s": round(time.time() - t0, 2)}}
        comps.append(("pod", ac._memo(ac._comp_cache, ac._ck("fw_pod", w, P, geo, d["cuts"]["pod"]), run_pod, 24)))
    mo = d["motor"]
    if mo["mount"] == "pusher":
        def run_motor():
            t0 = time.time()
            surf = make_surf(d, afs)
            shape, Xn, Zm = motor_mount_shape(d, surf)
            p = ac._piece("motor_mount", "Bancada del motor", "motor_mount", shape, [(-1, 0, 0), (1, 0, 0)], (60, 0, 60), solid_mode=False,
                          fallback=True)
            return {"pieces": [p], "warns": [], "info": {"x": Xn, "z": Zm, "time_s": round(time.time() - t0, 2)}}
        comps.append(("motor", ac._memo(ac._comp_cache, ac._ck("fw_motor", w, mo), run_motor, 24)))
    return comps


# ----------------------------------------------------------------------------------------------------------- LEEME
def readme(d, pieces, files, info):
    st = fw_stats(d)
    pr, w = d["print"], d["wing"]
    dens = ac.DENSITY[pr["material"]]
    jname = {"tenon": "espiga (tapón que entra en la pieza vecina)", "pins": "pasadores", "none": "sin junta (pegar a tope)"}[pr["joint"]]
    L = []
    add = L.append
    add("TALLER DE AVIONES RC — Mech3D — ALA VOLANTE")
    add("=" * 60)
    add(f"Diseño: {d['name']}")
    add(f"Fecha: {time.strftime('%Y-%m-%d %H:%M')}")
    add(f"Material: {ac.MATERIAL_NAME[pr['material']]} ({dens:g} g/cm³)   Cama: {pr['bed'][0]:g}×{pr['bed'][1]:g}×{pr['bed'][2]:g} mm")
    add(f"Juntas: {jname}, holgura {pr['clear']:g} mm, largo {pr['tenon_len']:g} mm")
    add("")
    add(f"1) PIEZAS ({len(pieces)})")
    add("   Cada archivo ya viene girado para imprimir: apoyado sobre su cara de corte (o la más plana) y centrado.")
    total, items = 0.0, []
    for p, f in zip(pieces, files):
        if "print_size" in p:                    # piezas ligeras de aircraft_build (ya traen postura, tamaño, peso y centroide)
            size, fits, m = p["print_size"], p["fits_bed"], p["mass_g"]
        else:
            _, size, fits = ac._orient(p["verts"], p["bases"], pr["bed"], p["fallback"])
            m = ac._mass(p, dens)
        total += m
        c = p.get("centroid")
        if c is None and "shape" in p:
            try:
                c = list(p["shape"].center())
            except Exception:
                c = None
        if c is not None:
            items.append((m, c[0]))
        add(f"   - {f}: {p['name']} — {size[0]:.0f}×{size[1]:.0f}×{size[2]:.0f} mm — {m:.0f} g — " + ("cabe en la cama" if fits else "¡NO CABE en la cama! añade un corte"))
    add(f"   Peso estimado de todas las piezas: {total:.0f} g (objetivo listo para volar: {d['mass']['target_g']:.0f} g, con motor, batería, servos y receptor).")
    add("")
    add("2) LARGUEROS Y VARILLAS A CORTAR (tubo de carbono)")
    sps = spar_data(w, d["print"]["clear"])
    for s, sw in zip(sps, w.get("spars", [])):
        if sw.get("kind", "tube") == "printed":            # viga impresa (anexo 3): no hay nada que comprar
            add(f"   - Larguero impreso al {s['pos'] * 100:.0f} % de la cuerda (alma de {s['d']:g} mm de piel a piel): no hay que comprar nada.")
            continue
        if sw.get("kind") in ("rod", "strip"):
            add(f"   - Largueros: 2 × " + ("varilla maciza de carbono Ø" if sw["kind"] == "rod" else "pletina de carbono de ")
                + f"{s['d']:g} mm" + ((f" × {sw['h']:g} mm" if sw.get("h") else " (alto: 60 % del espesor)") if sw["kind"] == "strip" else "")
                + f" de {s['len_each']:.0f} mm (uno por semiala).")
            continue
        if s.get("straight"):
            add(f"   - Larguero recto: " + (f"1 × Ø{s['d']:g} mm de {s['len_each'] - 2:.0f} mm, de una sola pieza: cruza el centro y llega a {s['y_end']:.0f} mm por lado."
                                            if s["through"] else f"2 × Ø{s['d']:g} mm de {s['len_each'] - 1:.0f} mm (uno por semiala: con diedro no puede cruzar).")
                + f" Se mete por el centro, antes de juntar las dos semialas. Agujero Ø{s['d'] + pr['clear']:g} mm.")
            continue
        add(f"   - Largueros: 2 × Ø{s['d']:g} mm de {s['len_each']:.0f} mm (uno por semiala, desde la raíz hasta el {s['end'] * 100:.0f} % de la semiala).")
        add(f"     En planta forman una V de {2 * s['angle_deg']:.1f}°: no cabe un tubo recto que cruce el centro. Agujero Ø{s['d'] + pr['clear']:g} mm."
            + ("" if s["fits"] else " ¡OJO! no cabe bien en el perfil: usa uno más fino."))
    if w["joiner"]["on"]:
        jl = joiner_len_max(w)[0]
        add(f"   - Unión central: 1 × Ø{w['joiner']['d']:g} mm de {min(w['joiner']['len'], jl):.0f} mm, recta, cruzando el centro al "
            f"{w['joiner']['pos'] * 100:.0f} % de la cuerda de raíz.")
    for x in ac._mnd().readme_of(info)[0]:
        add(f"   - {x}")
    npins = (info.get("winglets") or {}).get("pins", 0) if d["winglets"]["on"] else 0
    if npins:
        add(f"   - Derivas: {2 * npins} pasadores de Ø{pr['pin_d']:g} mm (filamento o palillo) de unos {pr['tenon_len'] + 5:.0f} mm.")
    if not sps and not w["joiner"]["on"]:
        add("   - Este diseño no lleva largueros.")
    add("   Tubos típicos: ala de 0.9 m → 6×4 mm; ala de 1.2 m → 8×6 mm. Opcional: varilla de 2–3 mm al 55–60 % de la cuerda (rigidez a torsión).")
    add("")
    add("3) CENTRO DE GRAVEDAD (CG) — en un ala volante es lo MÁS importante")
    add(f"   CG: a {st['cg_from_le']:.0f} mm del borde de ataque en el CENTRO del ala (X = {st['cg_x']:.0f} mm),")
    add(f"   es decir el {st['cg_mac_pct']:.0f} % de la cuerda media aerodinámica ({st['mac']:.0f} mm). Punto neutro a {st['np_x'] - w['x']:.0f} mm del borde de ataque central;")
    add(f"   margen estático {d['tailless']['static_margin'] * 100:.0f} %.")
    if pr["cg_mark"]:
        add("   Debajo de las piezas centrales hay una ranura grabada justo en el CG: apoya ahí los dedos para comprobarlo.")
    add("   Primeros vuelos con el CG un poco ADELANTADO (2–3 mm), nunca atrasado: con el CG atrás el ala no se puede controlar.")
    if items and len(items) == len(pieces):            # todas las piezas con su centroide: si no, el reparto saldría mal
        from mech3d import aircraft_equilibrio as eq
        for t in eq.en_leeme(d, [{"mass_g": m, "centroid": [x]} for m, x in items]):       # la misma frase que la página
            add("   " + t)
    add("")
    add("4) ORDEN DE PEGADO")
    steps = ["Prueba cada junta en seco antes de pegar; si aprieta, lija un poco la espiga. Lija ligeramente las caras de corte.",
             "Semialas: pega cada una del centro a la punta" + (" (la espiga entra en el hueco de la pieza siguiente)." if pr["joint"] == "tenon" else "."),
             "Mete los largueros por el centro con un poco de epoxi ANTES de juntar las dos semialas." if any(s.get("straight") for s in sps) else
             "Mete los largueros por las puntas con un poco de epoxi ANTES de pegar las derivas."]
    steps[1] += ac._mnd().early(info, "wing")
    groups = {p["group"] for p in pieces}
    steps.append("Unión central (Y = 0): es la que más trabaja. " + ("Mete el tubo de la unión central, " if w["joiner"]["on"] else "")
                 + ("pon la llave central, " if any(p["id"] == "wing_key" for p in pieces) else "") +
                 "pega con epoxi de 30 minutos y refuerza con una tira de cinta de fibra (o cinta americana) por arriba y por abajo.")
    if "elevon" in groups:
        steps.append(f"Elevones: colócalos detrás del ala {ac._mnd().how(info, 'Elevón', _elev(w)['gap'])}; "
                     "el servo va cerca de su extremo interior.")
    from mech3d import aircraft_ctx                      # alerones/flaps/spoilers de la lista de mandos y servos (anexo 3)
    steps += aircraft_ctx.readme_steps(d, groups - {"elevon"}, info) + ac._mnd().readme_of(info, d)[1]
    if "winglet" in groups:                             # (después de las varillas de los elevones, que entran por la punta)
        steps.append("Derivas: pega su cara plana contra la punta del ala con los pasadores y epoxi; comprueba que quedan rectas.")
    if "motor_mount" in groups:
        steps.append("Bancada del motor (mejor en PETG): pégala con epoxi en la cara delantera del hueco de la hélice; el motor empuja hacia delante.")
    if "pod" in groups:
        steps.append("Cápsula de batería: NO se pega; sujétala con cinta o con imanes de 6×2 mm. La batería va dentro, sobre los largueros.")
    steps.append("Pegamento: cianoacrilato (CA) para las juntas pequeñas; epoxi para la unión central, los largueros y la bancada.")
    for i, s in enumerate(steps, 1):
        add(f"   {i}. {s}")
    add("")
    add("5) EMISORA Y PRIMER VUELO")
    add("   - Activa la mezcla de elevones en la emisora (ELEVON o DELTA): los dos se mueven igual para cabeceo y opuestos para alabeo.")
    add("   - Recorridos iniciales suaves: ±6 mm de cabeceo y ±8 mm de alabeo, con expo del 30 %.")
    pk = st["panknin"]
    tw_txt = f"{w['twist']:.1f}° (sugerida {pk['twist_suggested']:.1f}°)" if pk["twist_suggested"] is not None else f"{w['twist']:.1f}°"
    add(f"   - Torsión de la punta: {tw_txt}. Si al planear sube o baja el morro, ajusta los elevones un poco arriba/abajo.")
    add("")
    add("6) CONSEJOS DE IMPRESIÓN")
    sm = w["structure"]
    if sm["mode"] == "shell":
        per = max(1, round(sm["wall"] / 0.4))
        add(f"   - Ala hueca: pared de {sm['wall']:g} mm = {per} perímetro(s) de 0.4 mm, 0 % de relleno y sin capas superiores/inferiores extra.")
    add("   - Las dos piezas centrales trabajan más: mejor en PLA o PETG normal (no LW-PLA) y con pared ≥ 1.2 mm.")
    add("   - Las puntas, ligeras (LW-PLA, pared fina): el ala volante es muy sensible al peso atrás.")
    add("   - Piezas del ala de pie sobre su cara de corte interior; elevones de pie sobre su extremo interior; derivas tumbadas sobre su cara plana; cápsula sobre su fondo.")
    if (info.get("wing") or {}).get("ledge"):
        add("   - En el trozo donde acaba el elevón queda por detrás un saliente en el aire: ponle un soporte sólo ahí (en árbol, desde la cama).")
    add(f"   - Al subir, las piezas en flecha se inclinan hacia atrás {st['sweep_le_deg']:.0f}° por delante: si pasa de 45° necesitarás soportes.")
    add("")
    add(f"Datos de vuelo: superficie {st['S_dm2']:.2f} dm², alargamiento {st['AR']:.2f}, flecha {st['sweep_le_deg']:.1f}° (BA), "
        f"carga alar {st['wing_loading']:.1f} g/dm², velocidad ~{st['v_cruise']:.1f} m/s, Re punta ~" + f"{st['re_tip']:,}".replace(",", " ") + ".")
    for wv in st["warnings"]:
        if wv["lvl"] in ("bad", "warn"):
            add(f"   ⚠ {wv['msg']}")
    return "\r\n".join(L) + "\r\n"
