"""Taller de aviones RC — ANEXO 3 (lado servidor): mandos como lista, huecos de servo, tipos de refuerzo y de larguero.

- `wing.controls`: lista de mandos {id, type: aileron|flap|flaperon|elevon|spoiler, start, end, hinge, gap, servo{on, size, at}}
  (start/end = fracción de la semienvergadura, hinge = fracción de cuerda). Se espejan a las dos semialas. Sin lista se usan
  `wing.ailerons` (clásico) / `wing.elevons` (ala volante) EXACTAMENTE como antes. Dos mandos traseros (o dos spoilers) no se solapan
  en envergadura: se recorta el que va después en la lista y se avisa. El spoiler es una tapa del extradós de `hinge` a `hinge + 0.15`.
- Hueco de servo en el INTRADÓS delante de la bisagra (tamaño del servo + 0.3 mm, hondo como mucho el espesor menos una pared) y un
  canal Ø6 para el cable hasta la raíz (junto al larguero si hay sitio). También para `htail.elevator.servo` y `vtail.rudder.servo`.
- `structure.mode`: solid | shell | skeleton (sin piel: costillas completas, largueros y bordes de ataque y de fuga macizos) |
  geodesic (piel fina + costillas a ±45° en planta cada `rib_spacing`). En todos hay collar/tabique a cada lado de cada corte.
- `spars[].kind`: tube | rod | strip (pletina vertical: ranura d × h, h = 60 % del espesor) | printed (alma impresa de piel a piel).

aircraft.py llama a este módulo desde normalize_design, _build_surface y _surface_pieces; aircraft_build.py dibuja sus «features».
"""
import math, re

import numpy as np

from mech3d import aircraft as ac

CTRL_TYPES = ("aileron", "flap", "flaperon", "elevon", "spoiler")
CTRL_TYPES_V3 = CTRL_TYPES + ("elevator",)          # + elevador en un canard (o en cualquier ala de un avión v3)
LABEL = {"aileron": "Alerón", "flap": "Flap", "flaperon": "Flaperón", "elevon": "Elevón", "spoiler": "Spoiler", "elevator": "Elevador"}
SIDE_NAMES = {"aileron": ("Alerón derecho", "Alerón izquierdo"), "flap": ("Flap derecho", "Flap izquierdo"),
              "flaperon": ("Flaperón derecho", "Flaperón izquierdo"), "elevon": ("Elevón derecho", "Elevón izquierdo"),
              "spoiler": ("Spoiler derecho", "Spoiler izquierdo")}
CTRL_GROUPS = ("aileron", "flap", "flaperon", "elevon", "spoiler", "elevator", "rudder")
# largo (a lo largo de la envergadura) × ancho (a lo largo de la cuerda) × alto (hacia dentro del ala), mm; orejas = largo total
SERVO = {"9g": {"L": 23.0, "W": 12.5, "H": 22.5, "ears": None, "name": "9g"},
         "5g": {"L": 18.5, "W": 8.5, "H": 16.0, "ears": None, "name": "5g"},
         "mg90": {"L": 23.0, "W": 12.5, "H": 22.5, "ears": 32.0, "name": "MG90"}}


SERVO_EARS = {}               # {tamaño: (largo con orejas, cara de abajo de las orejas desde el fondo)}: sólo para los servos de `radio`


def _more_servos():
    """Tamaños extra de data/servos.json (servos y mandos, radio_links.py): sólo añade los que faltan; los de siempre no cambian."""
    import json, os
    try:
        with open(os.path.join(ac.ROOT, "app", "static", "plane", "data", "servos.json"), encoding="utf-8") as f:
            for k, t in json.load(f)["types"].items():
                SERVO.setdefault(k, {"L": t["L"], "W": t["W"], "H": t["H"], "ears": t["ears"], "name": t["short"]})
                SERVO_EARS[k] = (t["ears"], t["ear_z"])
    except (OSError, ValueError, KeyError):
        pass


_more_servos()
SERVO_CLEAR = 0.3
EAR_DEPTH = 2.5
CABLE_R = 3.0                 # canal del cable: Ø6
SPOILER_W = 0.15              # ancho del spoiler (fracción de cuerda)
LID_T = 1.6                   # espesor de la tapa del spoiler
SPAR_NAMES = {"tube": "Tubo de carbono", "rod": "Varilla de carbono", "strip": "Pletina de carbono", "printed": "Viga impresa"}


def is_list(d, kind="wing"):
    return isinstance((d.get(kind) or {}).get("controls"), list)


# ----------------------------------------------------------------------------------------------------------- normalización
def _servo(v):
    if not isinstance(v, dict):
        return {"on": False, "size": "9g", "at": 0.5}
    return {"on": ac._b(v.get("on"), True), "size": v.get("size") if v.get("size") in SERVO else "9g",
            "at": round(ac._f(v.get("at", 0.5), 0.5, 0.0, 1.0), 4), **ac._mnd().servo_opts(v)}


def normalize(D, o):
    """Añade a `o` (diseño ya normalizado) `wing.controls` validada (o None si el diseño no trae lista) y `servo` en
    ailerons / elevons / elevator / rudder (apagado si no viene). D = diseño con los valores por defecto."""
    fw = o.get("type") == "flying_wing"
    _norm_controls(D, o, "wing", D.get("wing") or {}, fw)
    for k in ("wing2", "wing3"):                            # más alas (v3): sus mandos ya vienen copiados tal cual en o[k]
        if (o.get(k) or {}).get("on"):
            _norm_controls(D, o, k, o[k], fw)
            o[k]["ailerons"]["servo"] = _servo(o[k]["ailerons"].get("servo"))
    for part, sub in (("wing", "ailerons"), ("wing", "elevons"), ("htail", "elevator"), ("vtail", "rudder")):
        dst = (o.get(part) or {}).get(sub)
        if isinstance(dst, dict):
            src = (D.get(part) or {}).get(sub)
            dst["servo"] = _servo(src.get("servo") if isinstance(src, dict) else None)
    return o


def _norm_controls(D, o, kind, w, fw):
    ow = o[kind]
    raw = w.get("controls")
    types = CTRL_TYPES if fw else CTRL_TYPES_V3
    if isinstance(raw, list):
        b2 = ow["span"] / 2
        lo, hi = 0.0, 1.0
        if fw:
            k = ow.get("kink") or {}
            if k.get("on"):
                lo = k["y"] / b2                            # los mandos traseros van en el tramo exterior
            if (o.get("winglets") or {}).get("on"):
                hi = 1 - 3 / b2                             # ≥ 3 mm de holgura con la deriva
        out, seen = [], set()
        for i, c in enumerate(raw[:8]):
            if not isinstance(c, dict):
                continue
            typ = c.get("type") if c.get("type") in types else ("elevon" if fw else "elevator" if ow.get("role") == "canard" else "aileron")
            cid = re.sub(r"[^\w\-]", "", str(c.get("id") or ""))[:24] or f"c{i + 1}"
            while cid in seen:
                cid = f"{cid}_{i + 1}"
            seen.add(cid)
            st = ac._f(c.get("start", 0.45), 0.45, 0.0, 0.95)
            en = ac._f(c.get("end", 0.95), 0.95, 0.05, 1.0)
            if typ != "spoiler":
                st, en = max(st, lo), min(en, hi)
            if en < st + 0.05:
                en = min(1.0, st + 0.05)
                st = min(st, en - 0.05)
            if typ == "spoiler":
                hg = ac._f(c.get("hinge", 0.4), 0.4, 0.2, 0.6)
            else:
                hg = ac._f(c.get("hinge", 0.75), 0.75, 0.4, 0.95)
            out.append({"id": cid, "type": typ, "start": round(st, 6), "end": round(en, 6), "hinge": hg,
                        "gap": ac._f(c.get("gap", 0.8), 0.8, 0.1, 5), "servo": _servo(c.get("servo")), **(ac._mnd().hinge_opts(c) if typ != "spoiler" else {})})
        ow["controls"] = out
    else:
        ow["controls"] = None


def fw_elevons(w):
    """Elevones «efectivos» del ala volante para los datos de vuelo (stats, equilibrado, pasadores de las derivas):
    `wing.elevons` o, si hay lista de mandos, lo que cubren sus mandos traseros (elevón / alerón / flaperón / flap)."""
    lst = w.get("controls")
    if not isinstance(lst, list):
        return w["elevons"]
    tr = [c for c in lst if c["type"] != "spoiler"]
    el = [c for c in tr if c["type"] in ("elevon", "aileron", "flaperon")] or tr
    if not el:
        return {"on": False, "hinge": 0.78, "chord_mm": None, "start": 0.17, "end": 0.96, "gap": 0.8}
    out = max(el, key=lambda c: c["end"])
    return {"on": True, "hinge": out["hinge"], "chord_mm": None, "start": min(c["start"] for c in el),
            "end": max(c["end"] for c in el), "gap": out["gap"]}


# ----------------------------------------------------------------------------------------------------------- utilidades
def _free(sa, sb, taken):
    """Mayor tramo de [sa, sb] que no pisa los tramos ya ocupados (o None)."""
    segs = [(sa, sb)]
    for a, b in taken:
        nxt = []
        for p, q in segs:
            if b <= p or a >= q:
                nxt.append((p, q))
                continue
            if a > p:
                nxt.append((p, a))
            if b < q:
                nxt.append((b, q))
        segs = nxt
    return max(segs, key=lambda s: s[1] - s[0]) if segs else None


def _frame(surf, s=0.0):
    """Ejes (O, e_cuerda, e_envergadura, e_normal) de una superficie en la estación s: el «normal» es el espesor (Z del perfil local, con
    el diedro del tramo donde cae s)."""
    if surf.vert:
        return np.array([0.0, 0.0, surf.z0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0])
    z0, d = surf.base_line(s)
    return (np.array([0.0, 0.0, z0]), np.array([1.0, 0, 0]), np.array([0, math.cos(d), math.sin(d)]),
            np.array([0, -math.sin(d), math.cos(d)]))


def _sigma(surf, s):
    return s if surf.vert else s / math.cos(surf.dih_at(s))


def _curves(surf, s, M=140, at=None):
    """Extradós e intradós de la sección s en coordenadas (X, n) del marco de la superficie (el del tramo de la estación `at`)."""
    O, ex, ey, ez = _frame(surf, s if at is None else at)
    t = s / surf.L
    xs, zu, zl = surf.af(t)
    c = surf.chord(t)
    xq = np.linspace(0, 1, M)
    U = surf.place(t, np.c_[xq * c, np.interp(xq, xs, zu) * c])
    Lo = surf.place(t, np.c_[xq * c, np.interp(xq, xs, zl) * c])
    return (U[:, 0], (U - O) @ ez), (Lo[:, 0], (Lo - O) @ ez)


def _to_local(surf, P):
    """Punto del mundo → (s, x local desde el borde de ataque, z local) de su sección (inverso de Surf.place)."""
    P = np.asarray(P, float)
    if surf.vert:
        s = P[2] - surf.z0
        return s, P[0] - surf.xle(s / surf.L), P[1]
    s = P[1]
    t = s / surf.L
    c, xle, base = surf.chord(t), surf.xle(t), surf.base(t)
    th = math.radians(surf.tw * t)
    dx, dz = P[0] - xle - 0.25 * c, P[2] - base
    xc = dx * math.cos(th) - dz * math.sin(th)
    zc = dx * math.sin(th) + dz * math.cos(th)
    return s, xc + 0.25 * c, zc


def _zloc(surf, s, x):
    """(z del extradós, z del intradós) locales en la cuerda x (mm) de la sección s."""
    t = s / surf.L
    xs, zu, zl = surf.af(t)
    c = surf.chord(t)
    f = x / c
    return float(np.interp(f, xs, zu)) * c, float(np.interp(f, xs, zl)) * c


def _hexa(P8):
    """Malla de un hexaedro (4 esquinas en un extremo y 4 en el otro, en el mismo orden)."""
    V = np.asarray(P8, float)
    T = []
    for a in range(4):
        b = (a + 1) % 4
        T += [(a, b, 4 + b), (a, 4 + b, 4 + a)]
    T += [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7)]
    return V, np.array(T)


def _box_frame(O, ex, ey, ez, X0, X1, g0, g1, n0, n1):
    """Sólido caja en el marco de la superficie (cuerda X, envergadura σ, normal n) + sus 8 esquinas."""
    P = [[O + X * ex + g * ey + n * ez for X, n in ((X0, n0), (X1, n0), (X1, n1), (X0, n1))] for g in (g0, g1)]
    return ac._loft([np.array(q) for q in P]), [list(map(float, p)) for q in P for p in q]


def _boxline(A, B, eu, ev, du, dv):
    """Barra de sección rectangular 2du × 2dv de A a B (ejes eu, ev)."""
    q = [[Q - eu * du - ev * dv, Q + eu * du - ev * dv, Q + eu * du + ev * dv, Q - eu * du + ev * dv] for Q in (A, B)]
    s = ac._loft([np.array(x) for x in q])
    s.spar_m3d = {"a": [float(v) for v in A], "b": [float(v) for v in B], "eu": [float(v) for v in eu], "ev": [float(v) for v in ev],
                  "du": float(du), "dv": float(dv)}
    return s


def _tag(shape, role):
    if shape is not None:
        shape.m3d_role = role
    return shape


# ----------------------------------------------------------------------------------------------------------- largueros
def spar_half_width(s, clear):
    k = s.get("kind", "tube")
    if k == "printed":
        return s["d"] / 2
    return (s["d"] + clear) / 2 + 1.2


def spar_tools(surf, s, P0, P1, u, clear, wall, hollow, warns, label):
    """Pletina (ranura d × h) o viga impresa (alma de d mm de piel a piel). Devuelve (agujero o None, refuerzo o None, datos)."""
    kind = s.get("kind", "tube")
    end = s.get("end", 1.0)
    thick = np.array([0, 1.0, 0]) if surf.vert else np.array([0, 0, 1.0])
    eu = np.array([1.0, 0, 0]) - u[0] * u
    eu /= np.linalg.norm(eu)
    ev = np.cross(u, eu)
    if ev @ thick < 0:
        ev = -ev
    A, B = P0 - 2 * u, P1 + 3 * u
    tmin = min(surf.mid(t, s["pos"])[1] for t in np.linspace(s.get("t0", 0.0), end, 7))
    if kind == "strip":
        hmax = math.floor(max(tmin - 2 * wall - 0.4 - clear, 1.0) * 2) / 2
        h = s.get("h") or math.floor(0.6 * tmin * 2) / 2
        if h > hmax:
            warns.append(f"{label}: la pletina de {h:g} mm de alto no cabe en el perfil ({tmin:.1f} mm en la parte más fina): se usa {hmax:g} mm.")
            h = hmax
        h = max(h, 1.0)
        w_, h_ = s["d"] + clear, h + clear
        hole = _boxline(A, B, eu, ev, w_ / 2, h_ / 2)
        tube = _boxline(A, B, eu, ev, w_ / 2 + 1.2, h_ / 2 + 1.2) if hollow else None
        return hole, tube, {"h": h, "eu": [float(v) for v in eu], "ev": [float(v) for v in ev]}
    # viga impresa: un alma vertical de d mm de ancho, de piel a piel (en ala maciza no cambia nada)
    Hb = surf.cmax + 40
    web = _boxline(P0 - 1.0 * u, P1, eu, ev, s["d"] / 2, Hb) if hollow else None
    if web is not None:
        web.spar_m3d["web"] = True
    return None, web, {"h": None, "eu": [float(v) for v in eu], "ev": [float(v) for v in ev]}


# ----------------------------------------------------------------------------------------------------------- mandos
def wing_controls(d, surf, F, warns, kind="wing", surfs=None):
    """Mandos del ala a partir de `wing.controls`: dicts como los de aircraft._ctrl_params + kind, cid, servo.
    surfs (sólo aviones v3): las demás superficies, para comprobar los huelgos con ac.ctrl_range."""
    w = d[kind]
    fw = d.get("type") == "flying_wing"
    L = surf.L
    out, taken = [], {"trail": [], "spoiler": []}
    num = {}
    for c in w.get("controls") or []:
        typ = c["type"]
        lab = LABEL[typ]
        num[typ] = num.get(typ, 0) + 1
        nm = f"«{lab}» ({c['id']})"
        sa, sb, g, hinge = c["start"] * L, c["end"] * L, c["gap"], c["hinge"]
        if fw and typ == "flap" and num[typ] == 1:
            warns.append("Un flap en un ala volante cambia mucho el equilibrio (sube o baja el morro): úsalo con poco recorrido y "
                         "compénsalo con los elevones.")
        if not fw and typ == "elevon" and num[typ] == 1 and (d.get("tail") or {}).get("type") != "none":
            warns.append("Los elevones son para alas volantes: en un avión con cola usa alerones (se construye igual que un alerón).")
        if surfs is not None:                               # avión v3: huelgo real con fuselaje, derivas y quiebros
            if typ == "spoiler":
                sa, sb = max(sa, (ac.exit_station(surf, F) or 0.0) + 3), min(sb, surf.ctrl_end)
                lim = [sa] + [y for y in surf.breaks if sa < y < sb] + [sb]
                k = max(range(len(lim) - 1), key=lambda i: lim[i + 1] - lim[i])
                sa, sb = lim[k] + (3 if k else 0), lim[k + 1] - (3 if k < len(lim) - 2 else 0)
            else:
                r = ac.ctrl_range(surf, d, F, surfs, hinge, g, sa, sb, warns, nm)
                sa, sb = r if r else (sa, sa)
        elif F is not None:                                 # como los alerones: que no empiece dentro del fuselaje
            Xh = surf.point(0.0, hinge)[0]
            a, b = F.ab(Xh)
            zlo, zhi = ac._zrange(surf)
            if zlo < F.H / 2 and zhi > F.H / 2 - 2 * b and sa - g < a + g:
                sa = a + 1.5 * g
                warns.append(f"{nm} empezaba dentro del fuselaje: se acortó para que pueda moverse.")
        grp = "spoiler" if typ == "spoiler" else "trail"
        free = _free(sa, sb, taken[grp]) if sb > sa else None
        if free is None or free[1] - free[0] < 30:
            warns.append(f"{nm} se solapa con otro mando o queda demasiado corto (< 30 mm): no se genera.")
            continue
        if abs(free[0] - sa) > 1e-6 or abs(free[1] - sb) > 1e-6:
            if any(a < sb and b > sa for a, b in taken[grp]):
                warns.append(f"{nm} se solapaba con otro mando: se recortó (ahora va de {free[0]:.0f} a {free[1]:.0f} mm de la raíz).")
        sa, sb = free
        taken[grp].append((sa, sb))
        out.append({"sa": sa, "sb": sb, "hinge": hinge, "gap": g, "label": lab, "group": typ, "kind": typ, "cid": c["id"],
                    "servo": c["servo"], "type": typ})
    for c in out:
        if c["kind"] == "spoiler":
            _fit_spoiler(c, out, surf, d, warns, kind)
    return [c for c in out if not c.get("skip")]


def _spoiler_ok(h, c, trail, surf, d, kind="wing"):
    """¿Cabe el spoiler con su borde delantero en la fracción h? (delante de los mandos traseros y sin tocar los largueros)."""
    sp, pr = d[kind], d["print"]
    wall, clear = sp["structure"]["wall"], pr["clear"]
    L, g = surf.L, c["gap"]
    D = LID_T + 0.3
    for s in (c["sa"], 0.5 * (c["sa"] + c["sb"]), c["sb"]):
        t = s / L
        ch = surf.chord(t)
        xb = (h + SPOILER_W) * ch + g / 2 + wall + 2
        for o in trail:
            if o["sa"] - 5 <= s <= o["sb"] + 5:
                hf, _ = surf.hinge_fn(o["sa"], max(o["sb"], o["sa"] + 1), o["hinge"])
                if xb > surf.local_x(s, hf(s)[0] - o["gap"] / 2, "min") - wall:
                    return False
        for spr in sp.get("spars", []):
            if s > spr.get("end", 1.0) * L + 3:
                continue
            xs = spr["pos"] * ch
            if not (h * ch - g / 2 - wall - 6 < xs < (h + SPOILER_W) * ch + g / 2 + wall + 6):
                continue
            if spr.get("kind") == "printed":
                return False
            zm, th = surf.mid(t, spr["pos"])
            r = (spr.get("h") or spr["d"]) / 2 if spr.get("kind") == "strip" else spr["d"] / 2
            top = zm + r + clear / 2 + 1.2
            zu, _ = _zloc(surf, s, xs)
            if top > zu - D - wall - 0.3:
                return False
    return True


def _fit_spoiler(c, ctrls, surf, d, warns, kind="wing"):
    trail = [o for o in ctrls if o["kind"] != "spoiler"]
    h0 = c["hinge"]
    cands = sorted({round(min(max(h0 + k * 0.01, 0.2), 0.6), 3) for k in range(-40, 41)}, key=lambda h: (abs(h - h0), h))
    for h in cands:
        if _spoiler_ok(h, c, trail, surf, d, kind):
            if abs(h - h0) > 1e-6:
                warns.append(f"«Spoiler» ({c['cid']}): se movió al {h * 100:.0f} % de la cuerda para no chocar con un larguero o un mando.")
            c["hinge"] = h
            return
    warns.append(f"«Spoiler» ({c['cid']}): no cabe entre los largueros y los mandos de esa zona: no se genera.")
    c["skip"] = True


def _band(surf, t, f0, f1, dx0, dx1, o_out, o_in, n=14):
    """Polígono local (x, z) de una franja del extradós entre las fracciones f0 y f1 (+dx mm): de o_out por fuera a o_in por dentro."""
    xs, zu, _ = surf.af(t)
    c = surf.chord(t)
    X = np.linspace(f0 * c + dx0, f1 * c + dx1, n)
    Z = np.interp(X / c, xs, zu) * c
    dZ = np.gradient(Z, X)
    N = np.c_[-dZ, np.ones(n)]
    N /= np.linalg.norm(N, axis=1)[:, None]
    P = np.c_[X, Z]
    return np.r_[(P + o_out * N)[::-1], P - o_in * N]


def _stations(surf, a, b):
    """Estaciones para un loft entre a y b (+ el quiebro del ala volante si cae dentro)."""
    ss = [a, b]
    k = getattr(surf, "k", None)
    if k is not None and a + 0.5 < k[0] < b - 0.5:
        ss = [a, k[0], b]
    return surf.ss(a, b, 0.5) if surf.multi else ss


def _band_loft(surf, ss, f0, f1, dx0, dx1, o_out, o_in):
    return ac._loft([surf.place(s / surf.L, _band(surf, s / surf.L, f0, f1, dx0, dx1, o_out, o_in)) for s in ss])


def spoiler_tools(c, surf, wall):
    """Rebaje del extradós donde se aloja la tapa (herramienta, y su versión engordada para no vaciar alrededor)."""
    g, h = c["gap"], c["hinge"]
    D = LID_T + 0.3
    rec = _band_loft(surf, _stations(surf, c["sa"] - g / 2, c["sb"] + g / 2), h, h + SPOILER_W, -g / 2, g / 2, 2.0, D)
    grown = _band_loft(surf, _stations(surf, c["sa"] - g / 2 - wall, c["sb"] + g / 2 + wall), h, h + SPOILER_W,
                       -g / 2 - wall, g / 2 + wall, 2.0, D + wall)
    L = surf.L
    ends = []
    for s in (c["sa"], c["sb"]):
        t = s / L
        ch = surf.chord(t)
        zu, _ = _zloc(surf, s, h * ch)
        ends.append([float(v) for v in surf.place(t, [[h * ch, zu]])[0]])
    c["hinge_seg"] = ends
    c["recess"], c["grown"] = _tag(rec, "spoiler"), _tag(grown, "spoiler")
    return rec, grown


def _spoiler_rng(c, st):
    lo_c, hi_c = c["sa"] + c["gap"] / 2, c["sb"] - c["gap"] / 2
    return [lo_c] + [x for x in st[1:-1] if lo_c + 40 <= x <= hi_c - 40] + [hi_c]


def spoiler_count(c, st):
    return len(_spoiler_rng(c, st)) - 1


def spoiler_pieces(c, surf, st, avoid, holes, fx, slot0, num0, total, vert):
    """Tapas del spoiler (partidas en los cortes si cada trozo mide ≥ 40 mm). Devuelve (piezas, último slot, último número)."""
    g, h = c["gap"], c["hinge"]
    rng = _spoiler_rng(c, st)
    cname = "Spoiler" + ("" if vert else " derecho")
    out, slot, n = [], slot0, num0
    tools = [a for a, _ in avoid if a is not c.get("recess")] + [x for x in holes if x is not None]
    for k in range(len(rng) - 1):
        slot += 1
        n += 1
        if not ac._want(slot):
            continue
        u0, u1 = rng[k], rng[k + 1]
        lid = _band_loft(surf, _stations(surf, u0, u1), h, h + SPOILER_W, g / 2, -g / 2, 0.0, LID_T)
        lid = ac._cut(lid, tools)
        jseg = max(i for i in range(len(st) - 1) if st[i] <= u0 + 1e-6)
        ex = (0, 0, 30 * jseg + 40) if vert else (0, 30 * (jseg + 1), 40)
        name = cname if total == 1 else f"{cname} {n}"
        out.append(ac._piece(f"spoiler_{'' if vert else 'R'}{n}", name, "spoiler", lid, [(0, 0, -1), (0, 0, 1)], ex, solid_mode=True,
                             fallback=True, seg=jseg, fx=fx, span=(u0, u1), ctrl_piece=True, ctrl=c))
    return out, slot, n


# ----------------------------------------------------------------------------------------------------------- servo y cable
def _spar_x(surf, sp, s, clear):
    """[(X del eje del larguero en la estación s, medio ancho)] de los largueros que llegan a s."""
    out = []
    L = surf.L
    if any(q.get("line") == "straight" for q in sp.get("spars", [])):       # los rectos, con su X constante; los demás, como siempre
        for q in sp["spars"]:
            if q.get("line") != "straight":
                continue
            y, A, _ = ac._mnd().spar_line(surf, q, clear)
            if y >= 15 and s <= y + 3:
                out.append((float(A[0]), spar_half_width(q, clear)))
        rest = [q for q in sp["spars"] if q.get("line") != "straight"]
        old = getattr(surf, "spar_runs", None)
        if old is not None:
            surf.spar_runs = [r for r in old if r[0].get("line") != "straight"]
        try:
            return out + _spar_x(surf, dict(sp, spars=rest), s, clear)
        finally:
            if old is not None:
                surf.spar_runs = old
    runs = getattr(surf, "spar_runs", None)
    if runs is not None:                                    # planta por nodos: el tramo recto que pasa por s
        for spr, a, b, A, B in runs:
            if a - 3 <= s <= b + 3:
                out.append((float(A[0] + (B[0] - A[0]) * (s - a) / max(b - a, 1e-6)), spar_half_width(spr, clear)))
        return out
    for spr in sp.get("spars", []):
        end = spr.get("end", 1.0)
        if s > end * L + 3:
            continue
        P0, P1 = surf.point(0.0, spr["pos"]), surf.point(end, spr["pos"])
        k = 2 if surf.vert else 1
        a = P0[k] if not surf.vert else P0[2] - surf.z0
        b = P1[k] if not surf.vert else P1[2] - surf.z0
        u = (s - a) / (b - a) if abs(b - a) > 1e-9 else 0.0
        out.append((float(P0[0] + (P1[0] - P0[0]) * u), spar_half_width(spr, clear)))
    return out


def _hinge_x(c, surf):
    """X (mundo) del frente de la parte móvil en la estación s: s → X. Para el spoiler, su borde delantero."""
    if c.get("kind") == "spoiler":
        def f(s):
            t = s / surf.L
            return surf.xle(t) + c["hinge"] * surf.chord(t) - c["gap"] / 2
        return f
    hf, _ = surf.hinge_fn(c["sa"], max(c["sb"], c["sa"] + 1), c["hinge"])
    return lambda s: hf(s)[0] - ac._mnd().front(c, s)


def _spar_bay(surf, sp, ss, clear, wall, Ws, Xf, Xb):
    """Hueco libre entre largueros más cercano a la bisagra donde cabe un servo de ancho Ws: (X delantera, X trasera)."""
    le = max(surf.xle(s / surf.L) + 0.12 * surf.chord(s / surf.L) for s in ss)
    rows = list(zip(*[sorted(_spar_x(surf, sp, s, clear)) for s in ss]))        # un larguero por fila, de delante a detrás
    for i in range(len(rows) - 1, -1, -1):
        b = min(x - hw for x, hw in rows[i]) - wall - 1.0
        a = max([le] + ([x + hw + wall + 1.0 for x, hw in rows[i - 1]] if i else []))
        if b - a >= Ws:
            return a, b
    return Xf, Xb


def servo_pocket(kind, d, surf, c, ctrls, cuts, avoid, warns, root_open):
    """Hueco del servo del mando `c` (+ canal del cable). Devuelve (pares (herramienta, engordada), herramientas de canal, datos) o None.
    De pie, aquí; acostado (servo.pose = "flat"), donde dice servo_pose.impreso y con la forma de servo_pose.contorno."""
    from mech3d import servo_pose
    sp, pr = d[kind], d["print"]
    sv = c["servo"]
    if servo_pose.de(sv) == "flat" and c.get("kind") != "spoiler":
        return _flat_pocket(kind, d, surf, c, ctrls, cuts, avoid, warns, root_open)
    S = SERVO[sv["size"]]
    Ls, Ws, Hs = S["L"] + SERVO_CLEAR, S["W"] + SERVO_CLEAR, S["H"] + SERVO_CLEAR
    Le = S["ears"] + SERVO_CLEAR if S["ears"] else None
    E = SERVO_EARS.get(sv["size"]) if sv.get("bay") else None    # servo de `radio`: el rebaje de las orejas llega hasta donde quedan de verdad
    if E:
        Le = E[0] + 2 * SERVO_CLEAR
    wall, clear, Lt = sp["structure"]["wall"], pr["clear"], pr["tenon_len"]
    L = surf.L
    lab = c["label"]
    span_len = max(Ls, Le or 0.0)
    half = span_len / 2 + wall + 0.5
    lo, hi = c["sa"] + half, min(c["sb"], L) - half
    if hi < lo:
        lo = hi = 0.5 * (c["sa"] + min(c["sb"], L))
    yd = min(max(c["sa"] + sv["at"] * (c["sb"] - c["sa"]), lo), hi)
    zones = [(x - Lt - 4 - half, x + Lt + 4 + half) for x in [0.0] + list(cuts)] + [(L - 2 - half, L + 1e6)]
    if surf.miter_len():                                    # cola en V: lejos del inglete de la raíz
        zones.append((-1e6, Lt + 4 + half + surf.miter_len()))
    cands = sorted(np.arange(lo, hi + 1e-9, 0.5), key=lambda y: abs(y - yd)) if hi > lo else [lo]
    y = next((float(v) for v in cands if all(not (a < v < b) for a, b in zones)), None)
    if y is None:
        warns.append(f"{lab}: no hay sitio para el servo entre los cortes del ala: mueve un corte o cambia «dónde va el servo».")
        return None
    O, ex, ey, ez = _frame(surf, y)
    lh = span_len / 2 + wall
    ss = [y - lh, y, y + lh]
    curves = [_curves(surf, s, at=y) for s in ss]
    hx = _hinge_x(c, surf)
    Xb_max = min(hx(s) for s in ss) - wall - 1.0
    Xf_min = max(surf.xle(s / L) + 0.12 * surf.chord(s / L) for s in ss)
    for s in ss:
        for xs, hw in _spar_x(surf, sp, s, clear):
            if xs - hw < Xb_max:
                Xf_min = max(Xf_min, xs + hw + wall + 1.0)
    # bajo un spoiler el techo del hueco está más bajo (su rebaje)
    sp_bands = []
    for o in ctrls:
        if o.get("kind") == "spoiler" and o is not c and o["sa"] - 5 < y + lh and o["sb"] + 5 > y - lh:
            sp_bands.append(o)
    pick = None
    if sv.get("xc") is not None:                            # lo pone la persona: en el hueco libre que le toque (aircraft_mandos)
        rows = list(zip(*[sorted(_spar_x(surf, sp, s, clear)) for s in ss]))
        pick = ac._mnd().servo_bay(surf, rows, ss, sv["xc"], y, Ws, wall, Xb_max)
        if pick is None:
            warns.append(f"{lab}: el servo {S['name']} no cabe entre los largueros y la bisagra: no se hace su hueco.")
            return None
        Xb_max, Xf_min = pick[0], pick[0] - Ws
        if pick[1] > 3:
            warns.append(f"{lab}: dejo el servo al {(pick[0] - Ws / 2 - surf.xle(y / L)) / surf.chord(y / L) * 100:.0f} % de la cuerda: ahí está "
                         f"{'el' if pick[2] != 'bisagra' else 'la'} {pick[2]}.")
    if Xb_max - Xf_min < Ws and sv.get("bay") and pick is None:              # sólo servos de `radio` (radio_links): también vale delante de un larguero
        Xf_min, Xb_max = _spar_bay(surf, sp, ss, clear, wall, Ws, Xf_min, Xb_max)
    if Xb_max - Xf_min < Ws - 1e-6:
        warns.append(f"{lab}: el servo {S['name']} no cabe entre el larguero y la bisagra: no se hace su hueco.")
        return None
    best = None
    X_b = Xb_max
    while X_b - Ws >= Xf_min - 1e-6:
        Xq = np.linspace(X_b - Ws, X_b, 7)
        nl, nu = [], []
        for s, ((ux, un), (lx, ln)) in zip(ss, curves):
            nl.append(np.interp(Xq, lx, ln))
            top = np.interp(Xq, ux, un)
            for o in sp_bands:
                t = s / L
                x0 = surf.xle(t) + o["hinge"] * surf.chord(t) - o["gap"] / 2 - wall
                x1 = surf.xle(t) + (o["hinge"] + SPOILER_W) * surf.chord(t) + o["gap"] / 2 + wall
                top = np.where((Xq > x0 - 1) & (Xq < x1 + 1), top - (LID_T + 0.3 + wall) * math.cos(surf.dih_at(y)), top)
            nu.append(top)
        n_l, n_u = float(np.min(nl)), float(np.min(nu))
        avail = n_u - n_l - wall - 0.2
        if best is None or avail > best[1] + 1e-6:
            best = (X_b, avail, n_l)
        if avail >= Hs:
            best = (X_b, avail, n_l)
            break
        X_b -= 0.5
    X_b, avail, n_l = best
    depth = min(Hs, avail)
    if pick and Hs - depth > 0.5 and depth >= 3.0:
        warns.append(f"{lab}: ahí el servo sobresale {Hs - depth:.1f} mm; con «Automático» se busca el sitio más hondo cerca de la bisagra.")
    if depth < 3.0:
        warns.append(f"{lab}: el ala es demasiado fina para el servo {S['name']} ({max(avail, 0):.1f} mm de hueco): no se hace.")
        return None
    X_f = X_b - Ws
    g_c = _sigma(surf, y)
    n_top = n_l + depth
    tool, box = _box_frame(O, ex, ey, ez, X_f, X_b, g_c - Ls / 2, g_c + Ls / 2, n_l - 3.0, n_top)
    grown, _ = _box_frame(O, ex, ey, ez, X_f - wall, X_b + wall, g_c - Ls / 2 - wall, g_c + Ls / 2 + wall, n_l - 4.0, n_top + wall)
    _, vis = _box_frame(O, ex, ey, ez, X_f, X_b, g_c - Ls / 2, g_c + Ls / 2, n_l - 0.3, n_top)
    pairs = [(_tag(tool, "servo"), _tag(grown, "servo"))]
    ears_vis = None
    if E:
        ed = min(depth - E[1] + 0.3, depth)                 # ≤ 0: las orejas quedan por fuera de la piel, sin rebaje
        Le = Le if ed > 0.2 else None
    if Le:
        ed = ed if E else min(EAR_DEPTH, depth)
        et, _ = _box_frame(O, ex, ey, ez, X_f, X_b, g_c - Le / 2, g_c + Le / 2, n_l - 3.0, n_l + ed)
        eg, _ = _box_frame(O, ex, ey, ez, X_f - wall, X_b + wall, g_c - Le / 2 - wall, g_c + Le / 2 + wall, n_l - 4.0, n_l + ed + wall)
        _, ears_vis = _box_frame(O, ex, ey, ez, X_f, X_b, g_c - Le / 2, g_c + Le / 2, n_l - 0.3, n_l + ed)
        pairs.append((_tag(et, "servo"), _tag(eg, "servo")))
    meta = {"size": S["name"], "control": lab, "cid": c.get("cid"), "group": c["group"], "y": y, "depth": round(depth, 1),
            "full": depth >= Hs - 1e-6, "protrude": round(max(Hs - depth, 0.0), 1), "box": vis, "ears_box": ears_vis,
            "pocket": (X_f, X_b, g_c, Ls, n_l, n_top), "channel": [], "exit": None, "xc": round((X_b - Ws / 2 - surf.xle(y / L)) / surf.chord(y / L), 4)}
    if pick:
        meta["xc_moved"] = (round(pick[1], 1), pick[2])
    post = _channel(kind, d, surf, c, meta, ctrls, avoid, warns, root_open)
    return pairs, post, meta


def _flat_pocket(kind, d, surf, c, ctrls, cuts, avoid, warns, root_open):
    """El hueco del servo acostado: UNA herramienta (la figura de servo_pose.contorno, de la piel hacia dentro), abierta por debajo para meter y sacar el servo con su cable, y
    cerrada a 45° por donde la pieza sube al imprimirla."""
    from mech3d import radio_links as rl, servo_pose as po
    w = []
    m = po.impreso(kind, d, surf, c, ctrls, cuts, w)
    if m is None:
        warns += [f"{c['label']}: {q}. No se hace su hueco." for q in w]
        return None
    T, wall, L = rl.servo_type(c["servo"]["size"]), d[kind]["structure"]["wall"], surf.L
    X0, X1, g_c, _, n_l, n_top = m["pocket"]
    R = po.hueco(T, 0.5 * (X0 + X1), g_c, -1.0 if c["servo"].get("flip") else 1.0)
    f = getattr(surf, "print_up", None)
    up = f(m["y"]) if f else 1                              # hacia dónde sube la pieza al imprimirla
    e = [0.0, 0.0]
    for i, k in ((0, 1), (1, -1)):                          # el chaflán del final, si le queda sitio
        if up in (k, 0):
            v = po.cierre(R, k)
            while v > 0.3 and not _flat_room(kind, d, surf, c, ctrls, cuts, R, k, v, n_top, m["y"], g_c):
                v -= 0.5
            e[i] = v if v > 0.3 else 0.0
    S, G = po.contorno(R, up, e), po.contorno(R, up, e, wall)
    O, ex, ey, ez = _frame(surf, m["y"])
    pris = lambda P, a, b: ac._loft([np.array([O + x * ex + g * ey + n * ez for x, g in P]) for n in (a, b)])
    tool, grown = pris(po.borde(S), n_l - 3.0, n_top), pris(po.borde(G), n_l - 4.0, n_top + wall)
    Xm, H = 0.5 * (X0 + X1), T["H"]
    tool.m3d_probe = [O + x * ex + g * ey + (n_l + 0.7 * (n_top - n_l)) * ez for x, g in
                      ((Xm, g_c), (Xm, g_c - H / 2 - 0.5 * po.CABLE_G), (Xm + (R[3][0] + R[3][1] - 2 * Xm) / 2, g_c + H / 2 + T["shaft_h"]))]
    pairs = [(_tag(tool, "servo"), _tag(grown, "servo"))]
    if d[kind]["structure"].get("mode") != "solid":         # la pared por la que empieza el hueco al imprimir, de piel a piel: si no, saldría en el aire
        for k in ((1, -1) if up == 0 else (up,)):
            t = G[0] if k > 0 else G[-1]
            a, b = (t[0], t[0] + wall) if k > 0 else (t[1] - wall, t[1])
            x0, x1 = (t[2], t[3]) if k > 0 else (t[4], t[5])
            (ux, un), _ = _curves(surf, m["y"])
            hi = float(np.max(np.interp(np.linspace(x0, x1, 7), ux, un))) + 2.0
            if hi - 2.0 - wall > n_top + wall + 0.3:
                g0, _ = _box_frame(O, ex, ey, ez, x0, x1, a, b, n_l - 4.0, hi)
                in_, _ = _box_frame(O, ex, ey, ez, Xm - 2, Xm + 2, g_c - 2, g_c + 2, n_l + 1.0, n_top - 0.8)      # (dentro de lo ya vaciado: sólo hace falta la engordada)
                pairs.append((_tag(in_, "servo"), _tag(g0, "servo")))
    P3 = lambda q: [float(v) for v in O + q[0] * ex + q[1] * ey + q[2] * ez]
    m["hexas"] = [[P3(q) for q in ((t[2], t[0], n_l - 0.3), (t[3], t[0], n_l - 0.3), (t[3], t[0], n_top), (t[2], t[0], n_top),
                                   (t[4], t[1], n_l - 0.3), (t[5], t[1], n_l - 0.3), (t[5], t[1], n_top), (t[4], t[1], n_top))] for t in S]
    m.update(tramos=S, up=up, span=(m["y"] + (S[0][0] - g_c), m["y"] + (S[-1][1] - g_c)))
    post = _channel(kind, d, surf, c, m, ctrls, avoid, warns, root_open)
    return pairs, post, m


def _flat_room(kind, d, surf, c, ctrls, cuts, R, k, e, n_top, y, g_c):
    """¿Cabe el chaflán de e mm en ese extremo (k = 1: el de la punta) sin tocar la bisagra, los largueros, los cortes ni la piel de arriba?"""
    sp, pr, L = d[kind], d["print"], surf.L
    wall, Lt = sp["structure"]["wall"], pr["tenon_len"]
    r = max(R, key=lambda r: r[3]) if k > 0 else min(R, key=lambda r: r[2])
    s0 = y + ((r[3] if k > 0 else r[2]) - g_c) * (1.0 if surf.vert else math.cos(surf.dih_at(y)))
    hx = _hinge_x(c, surf)
    for u in (0.0, 0.5, 1.0):
        s = s0 + k * u * e
        if not 1.0 <= s <= L - 2.0 - wall or any(abs(s - q) < Lt + 2.0 + wall for q in [0.0] + list(cuts)) or surf.miter_len() and s < Lt + 2.0 + wall + surf.miter_len():
            return False
        x0, x1 = r[0] + u * e, r[1] - u * e
        if x1 + wall + 0.5 > hx(min(max(s, c["sa"]), c["sb"])) or x0 < surf.xle(s / L) + 0.06 * surf.chord(s / L):
            return False
        if any(x0 - wall - 0.5 < xs + hw and x1 + wall + 0.5 > xs - hw for xs, hw in _spar_x(surf, sp, s, pr["clear"])):
            return False
        if any(o.get("kind") == "spoiler" and o["sa"] - 5 < s < o["sb"] + 5 for o in ctrls):
            return False
        (ux, un), _ = _curves(surf, s, at=y)
        if float(np.min(np.interp(np.linspace(x0, x1, 7), ux, un))) < n_top + wall:
            return False
    return True


def _channel(kind, d, surf, c, meta, ctrls, avoid, warns, root_open):
    """Canal Ø6 del cable del servo hasta la raíz: recta desde el hueco hasta un punto de la raíz, primero junto al larguero,
    sin pasar por detrás de las bisagras, sin cruzar largueros ni otros huecos (unión central, hélice...). Devuelve herramientas."""
    sp, pr = d[kind], d["print"]
    wall, clear, Lt = sp["structure"]["wall"], pr["clear"], pr["tenon_len"]
    r = CABLE_R
    L = surf.L
    X_f, X_b, g_c, Ls, n_l, n_top = meta["pocket"]
    y = meta["y"]
    O, ex, ey, ez = _frame(surf, y)
    X_pc = 0.5 * (X_f + X_b)
    t = y / L
    # extremo dentro del hueco del servo: a la altura de la línea media si el hueco llega; si no, en lo alto del hueco
    zu, zl = _zloc(surf, y, X_pc - surf.xle(t))
    (ux, un), (lx, ln) = _curves(surf, y)
    n_mid = 0.5 * (float(np.interp(X_pc, ux, un)) + float(np.interp(X_pc, lx, ln)))
    n_e = min(n_mid, n_top - 0.5)
    P_end = O + X_pc * ex + g_c * ey + n_e * ez
    trail = [o for o in ctrls if o.get("kind") != "spoiler"]
    hxs = [(o, _hinge_x(o, surf)) for o in trail]
    blocks = []
    for a, _ in avoid:
        role = getattr(a, "m3d_role", None)
        if role in ("servo", "bay", "spoiler") or a is None:
            continue
        bb = a.bounding_box()
        blocks.append((np.array([bb.min.X, bb.min.Y, bb.min.Z]) - r - 0.5, np.array([bb.max.X, bb.max.Y, bb.max.Z]) + r + 0.5))
    pk_lo = np.array([X_f - r - 1, g_c - Ls / 2 - r - 1])
    pk_hi = np.array([X_b + r + 1, g_c + Ls / 2 + r + 1])
    spoil = [o for o in ctrls if o.get("kind") == "spoiler"]

    def valid(P_root, s_start, P_end=P_end):
        n = max(8, int(np.linalg.norm(P_end - P_root) / 4))
        for k in range(n + 1):
            P = P_root + (P_end - P_root) * k / n
            g = (P - O) @ ey
            if pk_lo[0] <= P[0] <= pk_hi[0] and pk_lo[1] <= g <= pk_hi[1]:
                continue                                    # ya dentro del hueco del servo
            s, xl, zl_ = _to_local(surf, P)
            if s < min(s_start, 0) - 0.5:
                return False
            ss = max(s, 0.0)
            ch = surf.chord(ss / L)
            if not (0.06 * ch <= xl <= 0.92 * ch):
                return False
            zu_, zlo_ = _zloc(surf, ss, xl)
            for o in spoil:
                if o["sa"] - wall - r <= ss <= o["sb"] + wall + r and (o["hinge"] * ch - wall - r - 2 <= xl <= (o["hinge"] + SPOILER_W) * ch + wall + r + 2):
                    zu_ -= LID_T + 0.3 + wall
            if zu_ - zl_ < r + wall + 0.2 or zl_ - zlo_ < r + wall + 0.2:
                return False
            for o, hx in hxs:
                if o["sa"] - o["gap"] - wall - r <= ss <= o["sb"] + o["gap"] + wall + r and P[0] + r + wall + 0.5 > hx(ss):
                    return False
            for xs, hw in _spar_x(surf, sp, ss, clear):
                if abs(P[0] - xs) < hw + r + 0.3:
                    return False
            for lo, hi in blocks:
                if (P >= lo).all() and (P <= hi).all():
                    return False
        return True

    # puntos de llegada en la raíz: junto al larguero (preferido), delante de él, y a lo largo de la cuerda
    bay = None
    if root_open is not None:
        bay = root_open

    def root_s(X):
        if bay is not None:
            ab = bay(X)
            if ab is not None and ab > r + 3:
                return ab - 1.0, True
        if surf.vert:
            return -1.0, True
        s0 = max(Lt + clear + max(sp["structure"]["rib_t"], wall, 1.0), 3.0) + r + 2.0
        ty = float((d["fuselage"].get("twin") or {}).get("y", 0.0)) if kind == "wing" else 0.0      # dos cuerpos: baja dentro del suyo
        return max(s0, ty), False

    tools = []
    legs = 0
    for yb in [b for b in reversed(surf.breaks) if b < y]:      # alas con quiebros: un tramo recto de canal por cada tramo de ala
        tb, cb, hit = yb / L, surf.chord(yb / L), None
        opts = [x + sg * (hw + 0.8 + r) for x, hw in _spar_x(surf, sp, yb, clear)[:1] for sg in (1, -1)]
        opts += [surf.xle(tb) + f * cb for f in np.arange(0.2, 0.66, 0.025)]
        for X in opts:
            xl = X - surf.xle(tb)
            if not 0.08 * cb <= xl <= 0.9 * cb:
                continue
            zu_, zl_ = _zloc(surf, yb, xl)
            Q = surf.place(tb, [[xl, 0.5 * (zu_ + zl_)]])[0]
            if valid(Q, yb, P_end):
                hit = Q
                break
        if hit is None:
            warns.append(f"{c['label']}: el canal del cable del servo no cabe al pasar el quiebro del ala: pasa el cable por fuera con cinta.")
            return []
        r_ = r + 0.25 * (legs % 2)                              # radios distintos en tramos seguidos: OCC no soporta que se toquen tangentes
        u = (P_end - hit) / np.linalg.norm(P_end - hit)
        tools.append(ac._cyl(hit - u * 1.0, P_end + (u * 1.0 if legs else 0), r_))
        meta["channel"].append(([float(v) for v in hit], [float(v) for v in P_end], r_))
        P_end, legs = hit, legs + 1
        O, ex, ey, ez = _frame(surf, max(yb - 1.0, 0.0))
        pk_lo, pk_hi = np.array([1e9, 1e9]), np.array([-1e9, -1e9])
        y = yb

    cands = []
    sx = _spar_x(surf, sp, 0.0, clear)
    for xs, hw in sx[:1]:
        cands.append(xs + hw + 0.8 + r)
        cands.append(xs - hw - 0.8 - r)
    for f in np.arange(0.15, 0.71, 0.025):
        cands.append(surf.xle(0.0) + f * surf.cr)
    seen = set()
    chosen = None
    for X in cands:
        key = round(X, 1)
        if key in seen:
            continue
        seen.add(key)
        s0, open_ = root_s(X)
        t0 = max(s0, 0.0) / L
        ch0 = surf.chord(t0)
        xl0 = X - surf.xle(t0)
        if not (0.08 * ch0 <= xl0 <= 0.9 * ch0):
            continue
        zu0, zl0 = _zloc(surf, max(s0, 0.0), xl0)
        P_root = surf.place(t0, [[xl0, 0.5 * (zu0 + zl0)]])[0]
        if surf.vert:
            P_root = P_root - np.array([0, 0, 1.0])            # deriva: sale por la cara de la base
        elif s0 <= 0:
            P_root[1] = s0
        if valid(P_root, s0, P_end):
            chosen = (P_root, s0, open_, zl0, t0, xl0)
            break
    if chosen is None:
        warns.append(f"{c['label']}: no hay sitio dentro del ala para el canal del cable del servo: pásalo por fuera con cinta.")
        return []
    P_root, s0, open_, zl0, t0, xl0 = chosen
    u = (P_end - P_root) / np.linalg.norm(P_end - P_root)
    A = P_root - u * (2.0 if open_ else r)
    if legs:
        r = r + 0.25 * (legs % 2)
    tools.append(ac._cyl(A, P_end + (u * 1.0 if legs else 0), r))
    meta["channel"].append(([float(v) for v in A], [float(v) for v in P_end], r))
    if not open_:                                           # salida hacia abajo por el intradós junto a la raíz (dentro del fuselaje)
        Pl = surf.place(t0, [[xl0, zl0]])[0]
        B = Pl - ez * 3.0
        # Ø7: dos cilindros del MISMO radio con ejes que se cortan se tocan de forma tangente y OCC deja un sólido no válido
        re_ = r + 0.5
        tools.append(ac._cyl(P_root, B, re_))
        meta["exit"] = ([float(v) for v in P_root], [float(v) for v in Pl], re_)
        meta["channel"].append(([float(v) for v in P_root], [float(v) for v in Pl], re_))
    for tl in tools:
        tl.m3d_role = "cable"
    return tools


def _fw_root_open(d, avoid):
    """Ala volante con bahía de la cápsula: X → semiancho de la bahía (o None fuera de ella)."""
    if d.get("type") != "flying_wing" or not any(getattr(a, "m3d_role", None) == "bay" for a, _ in avoid):
        return None
    from mech3d import aircraft_fw as fw
    P, w = d["pod"], d["wing"]
    wall = w["structure"]["wall"]
    xa = max(P["x"] + P["wall"], w["x"]) + 2
    xb = min(P["x"] + P["length"] - P["wall"], w["x"] + w["root_chord"]) - 2

    def f(X):
        if not (xa + CABLE_R + 1 <= X <= xb - CABLE_R - 1):
            return None
        u = min(max((X - P["x"]) / P["length"], 0.0), 1.0)
        return fw._pod().k(P, u) * P["width"] / 2 - 2 * wall
    return f


# ----------------------------------------------------------------------------------------------------------- seguro de las booleanas
def _inside(shape, P):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_IN
    # un clasificador por sólido: con un Compound (p. ej. la pieza + un trocito suelto tras cortar) el clasificador de OCC
    # responde mal y el seguro no veía el material que había quedado detrás de una bisagra
    sols = shape.solids() if hasattr(shape, "solids") else [shape]
    cls = [BRepClass3d_SolidClassifier(s.wrapped) for s in (sols or [shape])]
    out = []
    for p in P:
        q = gp_Pnt(*(float(v) for v in p))
        hit = False
        for cl in cls:
            cl.Perform(q, 1e-6)
            if cl.State() == TopAbs_IN:
                hit = True
                break
        out.append(hit)
    return out


def guard_cuts(shape, surf, trail, s0, s1, avoid):
    """Seguro contra la booleana de OCC, que en modo paralelo (y con la máquina muy cargada) a veces se salta en silencio una de
    varias herramientas: si queda material detrás de la bisagra de un mando o dentro de un hueco de servo, se vuelve a cortar con
    esa herramienta sola. Comprobar cuesta unos milisegundos (3 puntos por mando); casi nunca hay que recortar."""
    L = surf.L
    redo = []
    for c in trail:
        a = max(s0, c["sa"]) + c["gap"] + 1.0
        b = min(s1, L if c["ctip"] else c["sb"]) - c["gap"] - 1.0
        if b - a < 2:
            continue
        for q in c.get("cutr") or []:                       # el canal de un mando de frente redondo
            try:
                if any(_inside(shape, [p for p in q.m3d_probe if s0 < (p[2] - surf.z0 if surf.vert else p[1]) < s1])):
                    redo.append(q)
            except Exception:
                pass
        P = []
        for s in (a, 0.5 * (a + b), b):
            t = s / L
            ch = surf.chord(t)
            xh = surf.local_x(s, c["hf"](s)[0] + c["gap"] / 2, "max") + 1.0
            x = xh + 0.3 * (ch - xh)
            if not (0 < x < ch - 1):
                continue
            zm, th = surf.mid(t, x / ch)
            if th > 0.6:
                P.append(surf.place(t, [[x, zm]])[0])
        try:
            if P and any(_inside(shape, P)):
                redo.append(c["cutm"])
        except Exception:
            pass
    for tool, _ in avoid:
        if getattr(tool, "m3d_role", None) != "servo" or not ac._bb_overlap(shape, tool):
            continue
        try:
            cc = tool.center()
            if _inside(shape, [(cc.X, cc.Y, cc.Z)])[0]:
                redo.append(tool)
        except Exception:
            pass
    for tool in redo:
        shape = ac._cut(shape, [tool])
    return shape


# ----------------------------------------------------------------------------------------------------------- montaje en _build_surface
def setup(kind, d, surf, F, ctrl, avoid, cuts, warns, surfs=None):
    """Mandos (lista), spoilers, huecos de servo y canales de una superficie. Devuelve (ctrl o lista, avoid, post).
    Un diseño viejo (sin lista y sin servos) sale EXACTAMENTE como antes: se devuelven ctrl y avoid sin tocar."""
    lst = kind in ("wing", "wing2", "wing3") and is_list(d, kind)
    if lst:
        ctrls = wing_controls(d, surf, F, warns, kind, surfs)
    else:
        ctrls = [ctrl] if ctrl else []
        src = {"wing": d["wing"].get("elevons") if d.get("type") == "flying_wing" else d["wing"].get("ailerons"),
               "htail": d["htail"].get("elevator"), "vtail": d["vtail"].get("rudder")}.get(kind) or (d.get(kind) or {}).get("ailerons") or {}
        if ctrls and isinstance(src.get("servo"), dict) and src["servo"].get("on"):
            ctrls[0]["servo"] = src["servo"]
    ac._mnd().prepare(kind, d, surf, ctrls, cuts, warns)    # tipo de bisagra (nada con cinta)
    if not lst and not any((c.get("servo") or {}).get("on") for c in ctrls):
        return ctrl, avoid, []
    avoid = list(avoid)
    wall = d[kind]["structure"]["wall"]
    post, extra = [], []
    for c in ctrls:
        if c.get("kind") == "spoiler":
            avoid.append(spoiler_tools(c, surf, wall))
            extra.append(c["recess"])
    root_open = _fw_root_open(d, avoid) if kind == "wing" else None
    for c in ctrls:
        if not (c.get("servo") or {}).get("on"):
            continue
        r = servo_pocket(kind, d, surf, c, ctrls, cuts, avoid, warns, root_open)
        if r is None:
            continue
        pairs, tools, meta = r
        avoid += pairs
        post += tools
        extra += [a for a, _ in pairs] + tools
        c["servo_meta"] = meta
    ac._mnd().after_servo(kind, surf, ctrls, cuts)
    if isinstance(getattr(surf, "fw_avoid", None), list):  # ala volante: el seguro de _recut también los vuelve a cortar
        surf.fw_avoid += extra
    return (ctrls if lst else (ctrls[0] if ctrls else None)), avoid, post


def info_summary(ctrl):
    """Resumen JSON de los mandos de una superficie (para info de la parte / LEEME)."""
    out = []
    for c in (ctrl if isinstance(ctrl, list) else [ctrl] if ctrl else []):
        m = c.get("servo_meta")
        out.append({"id": c.get("cid"), "type": c.get("kind") or c["group"], "label": c["label"], "start_mm": round(c["sa"], 1),
                    "end_mm": round(c["sb"], 1), "hinge": round(c["hinge"], 4), "gap": c["gap"],
                    "servo": None if not m else {"size": m["size"], "y": round(m["y"], 1), "depth": m["depth"], "protrude": m["protrude"],
                                                 "channel": bool(m["channel"])}})
    return out


# ----------------------------------------------------------------------------------------------------------- esqueleto y geodésica
def le_width(c):
    return max(4.0, 0.02 * c)


def te_width(surf, t):
    """Ancho del larguerito del borde de fuga: hasta donde el perfil ya tiene ≥ 3 mm de espesor (4 mm … 30 % de la cuerda)."""
    xs, zu, zl = surf.af(t)
    c = surf.chord(t)
    ok = np.where((zu - zl) * c >= 3.0)[0]
    if not len(ok):
        return 0.3 * c
    return float(min(max(c - xs[ok.max()] * c, 4.0), 0.3 * c))


def _quad(surf, s, x0, x1):
    t = s / surf.L
    Z = surf.chord(t) + 60
    return surf.place(t, [[x0, -Z], [x1, -Z], [x1, Z], [x0, Z]])


def _hollow_out(shape, surf, spans, xfun, keep):
    cut = []
    keep = [k for k in keep if k is not None]
    for a, b in spans:
        if b - a < 0.8:
            continue
        q = []
        for s in surf.ss(a, b):
            x0, x1 = xfun(s)
            if x1 - x0 < 3:
                break
            q.append(_quad(surf, s, x0, x1))
        if len(q) < 2:
            continue
        cu = ac._loft(q)
        kk = [k for k in keep if ac._bb_overlap(cu, k)]
        if kk:
            cu = cu.cut(*kk)
        if cu.volume > 1:
            cut.append(cu)
    return ac._cut(shape, cut) if cut else shape


def _spans(a, b, ribs, rt):
    edges = [a] + [x for r in ribs for x in (r - rt / 2, r + rt / 2)] + [b]
    return list(zip(edges[0::2], edges[1::2]))


def skeleton_wing(shape, surf, va, vb, ribs, rt, keep, tv):
    """Esqueleto: se vacía todo entre costillas salvo los bordes de ataque y de fuga, los largueros y lo que haya que conservar
    (refuerzos de pasadores, paredes de huecos, la tira de la bisagra)."""
    L = surf.L

    def xfun(s):
        t = s / L
        c = surf.chord(t)
        return le_width(c), c - te_width(surf, t)
    shape = _hollow_out(shape, surf, _spans(va, vb, ribs, rt), xfun, keep)
    if tv is not None:
        shape = ac._with_cavities(shape, [tv])
    return shape


def skeleton_ctrl(shape, surf, c, u0, u1, stc, keep):
    """Mando en esqueleto: costillas, larguerito delantero (en la bisagra, 4 mm) y borde de fuga."""
    L, rt = surf.L, stc["rib_t"]
    hf, g = c["hf"], c["gap"]
    ribs = [r for r in ac._rib_positions(stc, L) if u0 + rt + 1 < r < u1 - rt - 1]

    def xfun(s):
        t = s / L
        ch = surf.chord(t)
        return surf.local_x(s, hf(s)[0] + (ac._mnd().void_back(c) + (0.5 if c.get("rnd") else 0.0)), "max") + 4.0, ch - te_width(surf, t)
    out = _hollow_out(shape, surf, _spans(u0 + rt, u1 - rt, ribs, rt), xfun, keep)
    if not out.is_valid:                                    # OCC deja a veces una arista mal cosida y la malla salía abierta
        fx = out.fix()
        if fx is not None and fx.is_valid and abs(fx.volume - out.volume) < 0.01 * out.volume:
            out = ac._single(fx)
    return out, ribs


def hinge_keep(surf, c):
    """Esqueleto: tira de 4 mm delante de la bisagra (el «falso larguero» donde se cuelga el mando)."""
    g = 2 * c.get("front", c["gap"] / 2)
    return surf.cutter(c["hf"], -g / 2 - 4.0, c["mlo"] - 4.0, c["mhi"] if c["ctip"] else c["mhi"] + 4.0)


def _slab(surf, c0, sg, s0, s1, rt):
    if surf.vert:
        P = lambda s: np.array([c0 + sg * s, 0.0, surf.z0 + s])
        up = np.array([0.0, 1.0, 0.0])
    else:
        P = lambda s: np.array([c0 + sg * s, s, surf.base(s / surf.L)])
        up = np.array([0.0, 0.0, 1.0])
    H = surf.cmax + 60
    A, B = P(s0), P(s1)
    n = np.cross(B - A, up)
    n /= np.linalg.norm(n)
    q = [[Q + n * rt / 2 - up * H, Q - n * rt / 2 - up * H, Q - n * rt / 2 + up * H, Q + n * rt / 2 + up * H] for Q in (A, B)]
    return ac._loft([np.array(x) for x in q])


def diag_slabs(surf, va, vb, rt, spacing):
    """Costillas en diagonal (±45° en planta, una cada `spacing` mm a lo largo de la envergadura): losas finas que se restan del vacío.
    Devuelve (sólidos, rectas [(signo, c0, s0, s1)] con X = c0 + signo·s)."""
    L = surf.L
    ss = np.linspace(va, vb, 6)
    if surf.multi:
        ss = np.array(sorted(set(ss.tolist()) | set(surf.ss(va, vb))))
    Xlo = min(surf.xle(s / L) for s in ss) - 2
    Xhi = max(surf.xle(s / L) + surf.chord(s / L) for s in ss) + 2
    a, b = va - 1.0, vb + 1.0
    tools, lines = [], []
    for sg in (1.0, -1.0):
        cv = [Xlo - sg * a, Xlo - sg * b, Xhi - sg * a, Xhi - sg * b]
        k0 = math.ceil((min(cv) - surf.x0) / spacing)
        k1 = math.floor((max(cv) - surf.x0) / spacing)
        for k in range(k0, k1 + 1):
            c0 = surf.x0 + k * spacing
            lo, hi = sorted(((Xlo - c0) * sg, (Xhi - c0) * sg))
            lo, hi = max(lo, a), min(hi, b)
            if hi - lo < 2:
                continue
            tools.append(_slab(surf, c0, sg, lo, hi, rt))
            lines.append((sg, float(c0), float(lo), float(hi)))
    return tools, lines


# ----------------------------------------------------------------------------------------------------------- features (aircraft_build)
def _chord_band(surf, t, x0, x1, M=12):
    xs, zu, zl = surf.af(t)
    c = surf.chord(t)
    X = np.linspace(x0, x1, M)
    a = np.interp(X / c, xs, zu) * c
    b = np.interp(X / c, xs, zl) * c
    return np.r_[np.c_[X[::-1], a[::-1]], np.c_[X, b]]


def _band_feat(B, kind, surf, a, b, xr, **kw):
    L = surf.L
    if b - a < 0.05:
        return None
    P = [surf.place(s / L, _chord_band(surf, s / L, *xr(s))) for s in surf.ss(a, b)]
    return B._feat(kind, B._merge_meshes([B._strip_prism(p, q) for p, q in zip(P[:-1], P[1:])]), **kw)


def _ribbon(surf, line, wall, rt, va, vb, xmax=None, drop=None):
    """Malla de una costilla en diagonal: tira vertical entre la piel de arriba y la de abajo (aprox.), de grosor rt.
    xmax(s): x local máxima (pared de la bisagra de un mando) o None; drop(s, x): cuánto baja el techo (rebaje de un spoiler)."""
    sg, c0, s_lo, s_hi = line
    L = surf.L
    lo, hi = max(s_lo, va), min(s_hi, vb)
    if hi - lo < 1:
        return None
    up = np.array([0.0, 1.0, 0.0]) if surf.vert else np.array([0.0, 0.0, 1.0])
    d = np.array([sg, 0.0, 1.0]) if surf.vert else np.array([sg, 1.0, 0.0])
    n = np.cross(d, up)
    n /= np.linalg.norm(n)
    pts = []
    for s in np.linspace(lo, hi, max(4, int((hi - lo) / 3) + 1)):
        t = s / L
        X = c0 + sg * s
        c = surf.chord(t)
        x = X - surf.xle(t)
        xm = xmax(s) if xmax is not None else None
        if not (0.5 < x < c - 0.5) or (xm is not None and x > xm):
            pts.append(None)
            continue
        zu, zl = _zloc(surf, s, x)
        zt, zb = zu - wall - (drop(s, x) if drop is not None else 0.0), zl + wall
        if zt - zb < 0.4:
            pts.append(None)
            continue
        Q = surf.place(t, [[x, zt], [x, zb]])
        pts.append((Q[0], Q[1]))
    Vs, Ts, off = [], [], 0
    for i in range(len(pts) - 1):
        if pts[i] is None or pts[i + 1] is None:
            continue
        (t0, b0), (t1, b1) = pts[i], pts[i + 1]
        P8 = [b0 - n * rt / 2, b0 + n * rt / 2, t0 + n * rt / 2, t0 - n * rt / 2, b1 - n * rt / 2, b1 + n * rt / 2, t1 + n * rt / 2, t1 - n * rt / 2]
        V, T = _hexa(P8)
        Vs.append(V)
        Ts.append(T + off)
        off += 8
    if not Vs:
        return None
    return np.vstack(Vs), np.vstack(Ts)


def extra_features(p, fx):
    """Features de lo nuevo para una pieza de superficie: huecos de servo y canales (hole), costillas en diagonal (rib),
    esqueleto (bordes de ataque/fuga como «spar»), pletinas y vigas impresas (spar / hole), bisagra del spoiler (hinge)."""
    from mech3d import aircraft_build as B
    out = []
    surf = fx["surf"]
    L, vert = surf.L, surf.vert
    s0, s1 = p["span"]
    s_of = (lambda P: P[2] - surf.z0) if vert else (lambda P: P[1])
    ctrl_piece = bool(p.get("ctrl_piece"))
    wall, stc = fx["wall"], fx["stc"]
    mode = fx.get("mode") or stc["mode"]
    ctrls = fx.get("ctrls") or []
    if not ctrl_piece:
        for c in ctrls:                                         # huecos de servo y canales del cable
            m = c.get("servo_meta")
            if not m:
                continue
            if s0 - 0.5 <= m["y"] <= s1 + 0.5:
                for q in m.get("hexas") or [m["box"]]:
                    out.append(B._feat("hole", _hexa(q), servo=m["size"], control=c["label"]))
                if m.get("ears_box"):
                    out.append(B._feat("hole", _hexa(m["ears_box"]), servo=m["size"], control=c["label"]))
            for a, b, r in m.get("channel", []):
                seg = B._clip_axis(a, b, s_of, s0, s1)
                if seg is not None:
                    out.append(B._feat("hole", B._cyl_mesh(seg[0], seg[1], r), cable=True))
        for t_, h_ in zip(fx.get("tubes", []), fx.get("holes", [])):   # pletinas y vigas impresas
            for tool, kind in ((t_, "spar"), (h_, "hole")):
                m = getattr(tool, "spar_m3d", None) if tool is not None else None
                if not m:
                    continue
                if m.get("web"):
                    continue
                seg = B._clip_axis(m["a"], m["b"], s_of, s0, s1)
                if seg is not None:
                    out.append(B._feat(kind, B._box_sweep(seg[0], seg[1], m["eu"], m["ev"], m["du"], m["dv"])))
        for spr in fx.get("spar_info", []):                    # viga impresa: alma de piel a piel dentro de la pieza
            if spr.get("kind") != "printed":
                continue
            end = spr.get("end", 1.0) * L
            a, b = max(s0, 0.0), min(s1, end)
            if b - a < 1:
                continue
            e = 0.05 if mode == "skeleton" else wall
            Ps = []
            for s in (a, b):
                t = s / L
                c = surf.chord(t)
                Q, _ = surf.inner(t, e, xr=(spr["pos"] * c - spr["d"] / 2, spr["pos"] * c + spr["d"] / 2), M=8)
                Ps.append(None if Q is None else surf.place(t, Q))
            if Ps[0] is not None and Ps[1] is not None and len(Ps[0]) == len(Ps[1]):
                out.append(B._feat("spar", B._strip_prism(Ps[0], Ps[1]), printed=True))
        if mode == "geodesic":
            trail_g = [c for c in ctrls if c.get("kind") != "spoiler" and c.get("hf") is not None]
            spl_g = [c for c in ctrls if c.get("kind") == "spoiler"]

            def xmax(s):                                    # las costillas acaban en la pared de la bisagra
                v = [surf.local_x(s, c["hf"](s)[0] - c.get("front", c["gap"] / 2), "min") - wall for c in trail_g
                     if c["mlo"] - wall - 1 <= s <= c["mhi"] + wall + 1]
                return min(v) if v else None

            def drop(s, x):                                 # bajo el rebaje del spoiler el techo está más bajo
                ch = surf.chord(s / L)
                for c in spl_g:
                    if (c["sa"] - c["gap"] / 2 - wall <= s <= c["sb"] + c["gap"] / 2 + wall
                            and c["hinge"] * ch - c["gap"] / 2 - wall <= x <= (c["hinge"] + SPOILER_W) * ch + c["gap"] / 2 + wall):
                        return LID_T + 0.3 + wall
                return 0.0
            for ln in p.get("diag", []):
                va, vb = p.get("void", (s0, s1))
                out.append(B._feat("rib", _ribbon(surf, ln, wall, stc["rib_t"], va, vb, xmax, drop if spl_g else None), diagonal=True))
        if mode == "skeleton":                                  # bordes de ataque y de fuga macizos (largueritos)
            out.append(_band_feat(B, "spar", surf, s0, s1, lambda s: (0.0, le_width(surf.chord(s / L))), edge="le"))
            trail = [c for c in ctrls if c.get("kind") != "spoiler" and c.get("hf") is not None]
            cuts_ = sorted({s0, s1} | {x for c in trail for x in (c["mlo"] - 4, c["mhi"] + 4) if s0 < x < s1})
            for a, b in zip(cuts_[:-1], cuts_[1:]):
                m_ = 0.5 * (a + b)
                cc = next((c for c in trail if c["mlo"] - 4 <= m_ <= c["mhi"] + 4), None)
                if cc is None:
                    out.append(_band_feat(B, "spar", surf, a, b, lambda s: (surf.chord(s / L) - te_width(surf, s / L), surf.chord(s / L)), edge="te"))
                else:
                    def xr(s, cc=cc):
                        xh = surf.local_x(s, cc["hf"](s)[0] - cc.get("front", cc["gap"] / 2), "min")
                        return xh - 4.0, xh
                    out.append(_band_feat(B, "spar", surf, a, b, xr, edge="hinge"))
    else:
        c = p.get("ctrl") or {}
        if mode == "skeleton" and c.get("hf") is not None:
            rt = stc["rib_t"]
            for r in p.get("ribs", []):
                def xr(s, c=c):
                    return surf.local_x(s, c["hf"](s)[0] + c["gap"] / 2, "max"), surf.chord(s / L)
                out.append(_band_feat(B, "rib", surf, r - rt / 2, r + rt / 2, xr, at=round(float(r), 1)))
    for c in ctrls:                                             # bisagra del spoiler (borde delantero de la tapa)
        if c.get("kind") != "spoiler" or not c.get("hinge_seg"):
            continue
        if ctrl_piece and p.get("ctrl") is not c:
            continue
        a, b = max(s0, c["sa"]), min(s1, c["sb"])
        if b - a <= 1:
            continue
        A, Bp = np.asarray(c["hinge_seg"][0]), np.asarray(c["hinge_seg"][1])
        k0, k1 = (a - c["sa"]) / (c["sb"] - c["sa"]), (b - c["sa"]) / (c["sb"] - c["sa"])
        out.append(B._feat("hinge", B._box_sweep(A + (Bp - A) * k0, A + (Bp - A) * k1, (1, 0, 0), (0, 1, 0) if vert else (0, 0, 1),
                                                  max(c["gap"] / 2, 0.2), LID_T / 2 + 0.3)))
    return [f for f in out if f is not None]


# ----------------------------------------------------------------------------------------------------------- textos (info / LEEME)
def piece_notes(p, fx, mirror):
    """Notas y datos extra de la ficha de una pieza (huecos de servo, modo de refuerzo, mando)."""
    notes, servos, control = [], [], None
    if not fx or fx.get("type") != "surf" or "span" not in p:      # la llave central no tiene tramo
        return notes, servos, control
    s0, s1 = p["span"]
    mode = fx.get("mode") or fx["stc"]["mode"]
    stc = fx["stc"]
    if not p.get("ctrl_piece") and not p["id"].endswith("_key"):
        if mode == "skeleton":
            notes.append(f"Esqueleto (sin piel): costillas de {stc['rib_t']:g} mm, bordes de ataque y de fuga macizos y los largueros. "
                         "Cúbrela con film termoadhesivo. Imprímela con 2 perímetros y 10–15 % de relleno.")
        elif mode == "geodesic":
            notes.append(f"Geodésica: piel fina con costillas en diagonal (±45°, una cada {stc['rib_spacing']:g} mm) en vez de costillas rectas.")
        for c in fx.get("ctrls") or []:
            m = c.get("servo_meta")
            if m and s0 - 0.5 <= m["y"] <= s1 + 0.5:
                lab = c["label"].lower() if c["label"] != "Spoiler" else "spoiler"
                flat = m.get("pose") == "flat"
                txt = f"Hueco de servo {m['size']} para el {lab} (en el intradós, {m['depth']:g} mm de hondo"
                txt += ")." if m["full"] else f"; el servo sobresale {m['protrude']:g} mm: tápalo con un carenado)."
                if m.get("channel"):
                    txt += " El cable va por un canal de Ø6 hasta la raíz."
                if flat:
                    txt += " El servo va acostado: entra por abajo, con el brazo ya puesto, y se sujeta con cinta de doble cara o cola caliente."
                notes.append(txt)
                servos.append({"size": m["size"], "control": c["label"], "depth": m["depth"], "protrude": m["protrude"],
                               "at": f"{'Z' if fx['surf'].vert else 'Y'} = {(-1 if mirror else 1) * m['y']:.0f} mm",
                               "channel": bool(m.get("channel"))})
    elif p.get("ctrl_piece"):
        c = p.get("ctrl") or {}
        control = {"id": c.get("cid"), "type": c.get("kind") or c.get("group"), "label": c.get("label")}
        if c.get("kind") == "spoiler":
            notes.append("Spoiler: tapa del extradós que se levanta para frenar y bajar. Se une por su borde delantero con cinta o "
                         "bisagra de CA; el servo la empuja desde abajo.")
        nt = ac._mnd().note(c)
        if nt:
            notes.append(nt)
        if mode == "skeleton":
            notes.append("Mando en esqueleto: costillas y bordes macizos; cúbrelo con film termoadhesivo.")
    return notes, servos, control


def readme_steps(d, groups, info=None):
    """Pasos del LEEME para flaps, flaperones, spoilers y servos (sólo si el diseño usa la lista de mandos o lleva servos)."""
    steps, how = [], ac._mnd().how
    w = d["wing"]
    lst = w.get("controls") if isinstance(w.get("controls"), list) else None
    more = [d[k] for k in ("wing2", "wing3") if (d.get(k) or {}).get("on")]
    if any(isinstance(m.get("controls"), list) for m in more):         # v3: mandos de todas las alas juntos
        al = [m["ailerons"] | {"type": "aileron"} for m in [w] + more if not isinstance(m.get("controls"), list) and m["ailerons"]["on"]]
        lst = (lst or []) + al + [c for m in more for c in (m.get("controls") or [])]
    if lst is not None:
        gaps = {c["type"]: c["gap"] for c in lst}
        if "aileron" in groups:
            steps.append(f"Alerones: colócalos detrás del ala {how(info, 'Alerón', gaps.get('aileron', 0.8))}.")
        if "elevon" in groups and d.get("type") != "flying_wing":
            steps.append(f"Elevones: hacen de alerón y de elevador a la vez; colócalos {how(info, 'Elevón', gaps.get('elevon', 0.8), True)} "
                         "y activa la mezcla ELEVON (o DELTA) en la emisora.")
        if "elevator" in groups and any(c["type"] == "elevator" for c in lst):
            hw = how(info, "Elevador", 0, None)
            steps.append((f"Elevador del canard: cuélgalo detrás del plano delantero {hw}." if hw else "Elevador del canard: con bisagras detrás del plano delantero.") + " OJO: funciona al revés que en una cola normal; "
                         "para subir el morro el borde de fuga BAJA.")
        if "flap" in groups:
            hw = how(info, "Flap", 0, None)
            steps.append((f"Flaps: cuélgalos detrás del ala {hw}" if hw else f"Flaps: igual que los alerones (hueco de {gaps.get('flap', 0.8):g} mm)") + "; sólo bajan (10–40°) para despegar y aterrizar.")
        if "flaperon" in groups:
            steps.append("Flaperones: hacen de alerón y de flap a la vez; mezcla en la emisora (FLAPERON) y un servo por lado.")
        if "spoiler" in groups:
            steps.append("Spoilers: pega la tapa por su borde delantero con cinta o bisagras; el servo la levanta desde abajo.")
    sv, echados, fuera = [], [], []
    for part, sub in (("wing", None), ("htail", "elevator"), ("vtail", "rudder")):
        if part == "wing":
            src = lst if lst is not None else [m["ailerons"] for m in more] + [w.get("elevons") if d.get("type") == "flying_wing" else w.get("ailerons")]
        else:
            src = [(d.get(part) or {}).get(sub)] if (d.get(part) or {}).get("on") else []
        for c in src:
            s = (c or {}).get("servo") or {}
            if s.get("on"):
                (echados if s.get("pose") == "flat" else sv).append(SERVO[s["size"]]["name"])
    for i in (info or {}).values():                         # los que no tienen sitio para el canal
        fuera += [c["label"].lower() for c in (i.get("controls") or [] if isinstance(i, dict) else []) if (c.get("servo") or {}).get("channel") is False]
    n = len(echados) + len(sv)
    cable = [] if n and len(fuera) >= n else ["Pasa el cable por su canal de Ø6 hasta la raíz con un hilo o un alambre: el conector no cabe, así que saca antes sus tres contactos con un alfiler y vuelve a ponerlos "
                                              "en el mismo orden."]
    if fuera:
        cable.append("Sin canal, con el cable por fuera y cinta: " + ", ".join(sorted(set(fuera))) + ".")
    end = "Si el servo sobresale, tápalo con un carenado."
    if echados:
        steps.append(" ".join([f"Servos acostados ({', '.join(sorted(set(echados)))}): antes de meterlos, céntralos con la emisora y ponles el brazo (está en «SERVOS Y MANDOS», al final).", *cable,
                               "Mete cada servo por debajo, en su hueco, y sujétalo con cinta de doble cara o cola caliente.", end]))
    if sv:
        steps.append(" ".join([f"Servos de pie ({', '.join(sorted(set(sv)))}): mételos en su hueco del intradós, con 2 tornillos o cola caliente.", *([] if echados else cable), end]))
    return steps


def spar_text(s, clear):
    """Una línea del LEEME para un larguero (pletina, varilla o viga impresa)."""
    k = s.get("kind", "tube")
    if k == "printed":
        return f"viga impresa (alma de {s['d']:g} mm de piel a piel) al {s['pos'] * 100:.0f} % de la cuerda: no hay que comprar nada"
    if k == "strip":
        return (f"pletina de carbono de {s['d']:g} × {s.get('h') or 0:g} mm de {s['length'] - 2:.0f} mm de largo, vertical, al "
                f"{s['pos'] * 100:.0f} % de la cuerda (ranura de {s['d'] + clear:g} × {(s.get('h') or 0) + clear:g} mm)")
    return (f"varilla maciza de carbono Ø{s['d']:g} mm de {s['length'] - 2:.0f} mm de largo, al {s['pos'] * 100:.0f} % de la cuerda "
            f"(agujero de Ø{s['d'] + clear:g} mm)")
