"""Taller de aviones RC — estabilidad, CG y datos de vuelo para cualquier configuración (contrato v3, §2).

Mismas fórmulas que la página (`app/static/plane/aero.js`): si cambias una, cambia la otra. Sólo números: nada de geometría 3D.
- Un avión v1/v2 (un ala + cola detrás) conserva su CG al 28 % de la MAC; sólo se le añaden np_x, static_margin y compañía.
- Los demás: punto neutro sumando las superficies horizontales (pendiente de sustentación de Helmbold-DATCOM, estela y rendimiento
  de cola) y CG = NP − margen·MACref.
Unidades: mm, mm² (S en dm² al publicar), grados, gramos.
"""
import json
import math
import os

import numpy as np

RHO = 1.225                       # kg/m³
ETA_TAIL = 0.9                    # rendimiento de una cola detrás del ala (convencional, cruz, V); 1.0 en T, canard y alas
FUS_SHIFT, FUS_SHIFT_NAC = 0.03, 0.05     # el fuselaje adelanta el punto neutro 3 % MAC (5 % con góndolas en el ala)
SM = {"conventional": (0.08, 0.12, 0.18), "biplane": (0.08, 0.12, 0.18), "triplane": (0.08, 0.12, 0.18), "canard": (0.12, 0.18, 0.25),
      "tandem": (0.10, 0.15, 0.20), "tailless": (0.05, 0.08, 0.12)}
CUBIC_OK, CUBIC_WARN = 10.0, 14.0          # g/dm³: hasta 10 vuela fácil, hasta 14 con cuidado, más = rápido y exigente


def plan(p, x=None):
    """Área, MAC y posiciones de una superficie por sus nodos (exacto por tramos). S = las dos mitades."""
    from mech3d import aircraft as ac
    nd = ac.plan_nodes(p)
    x = p["x"] if x is None else x
    A = c2 = cx = cy = tn = 0.0
    for (y0, a, s0, _), (y1, b, s1, _) in zip(nd[:-1], nd[1:]):
        dy = y1 - y0
        if dy <= 0:
            continue
        Ai = dy * (a + b) / 2
        A += Ai
        c2 += dy * (a * a + a * b + b * b) / 3
        cx += dy / 6 * (2 * a * s0 + a * s1 + b * s0 + 2 * b * s1)
        cy += dy / 6 * (2 * a * y0 + a * y1 + b * y0 + 2 * b * y1)
        tn += Ai * abs((s1 + 0.5 * b - s0 - 0.5 * a) / dy)
    S, mac = 2 * A, c2 / A
    x25 = x + cx / A + 0.25 * mac
    b_ = p["span"]
    return {"S": S, "mac": mac, "y": cy / A, "x25": x25, "xle": x25 - 0.25 * mac, "AR": b_ * b_ / S, "tan50": tn / A, "b": b_}


def plan_v(p):
    """Lo mismo para una deriva (trapecio, medida en altura)."""
    cr, ct, H = p["root_chord"], p["tip_chord"], p["height"]
    S, lam = H * (cr + ct) / 2, ct / cr
    mac = 2 / 3 * cr * (1 + lam + lam ** 2) / (1 + lam)
    zm = H / 3 * (1 + 2 * lam) / (1 + lam)
    return {"S": S, "mac": mac, "x25": p["x"] + p["sweep"] * zm / H + 0.25 * mac, "z": zm}


def slope(AR, tan50):
    """Pendiente de sustentación (1/rad) de un ala de alargamiento AR y flecha al 50 % de cuerda."""
    return 2 * math.pi * AR / (2 + math.sqrt(4 + AR * AR * (1 + tan50 * tan50)))


def downwash(a, AR):
    return min(0.6, 2 * a / (math.pi * AR))


def layout_of(d):
    if d.get("type") == "flying_wing":
        return "tailless"
    roles = [d[k]["role"] for k in ("wing2", "wing3") if (d.get(k) or {}).get("on")]
    if "canard" in roles:
        return "canard"
    if "tandem" in roles:
        return "tandem"
    n = sum(r in ("upper", "lower", "middle") for r in roles)
    if n:
        return "triplane" if n > 1 else "biplane"
    return "conventional" if d["htail"]["on"] else "tailless"


def ac_twin():
    from mech3d import aircraft_twin
    return aircraft_twin


def body_shift(d, Sc):
    """Cuánto adelantan el punto neutro (en MAC) uno o dos cuerpos anchos: Multhopp (½π·∫ancho²·corriente del ala dx), ajustado a los cuerpos del taller.
    El trozo de delante del ala pesa el doble que el de detrás. Sólo en lo del 25 dic 2026 (aircraft_twin.new); los 0,7 % de menos son lo que el 3 % de siempre ya perdona."""
    f, w = d["fuselage"], d["wing"]
    n = 2 if f.get("twin") or f.get("half") else 1
    return n * f["width"] ** 2 * (0.265 * max(0.0, w["x"]) + 0.125 * max(0.0, f["length"] - w["x"] - w["root_chord"])) / Sc - 0.007


def analyse(d):
    """Todas las superficies horizontales con su pendiente y su factor de estela, y las referencias (MACref, S total…)."""
    typ = (d.get("tail") or {}).get("type", "conventional")
    lay = layout_of(d)
    rows, front = [], None
    wings = [("wing", d["wing"], "main")] + [(k, d[k], d[k]["role"]) for k in ("wing2", "wing3") if (d.get(k) or {}).get("on")]
    for k, p, role in wings:
        rows.append(dict(plan(p), kind=k, role=role, eta=1.0, k=1.0))
    main = [r for r in rows if r["role"] != "canard"]
    stack = [r for r in main if r["role"] != "tandem"]
    if len(stack) > 1:                                      # alas apiladas: se estorban como si fueran una sola más larga
        bm, Ss = max(r["b"] for r in stack), sum(r["S"] for r in stack)
        for r in stack:
            r["AR_eff"] = (1.1 * bm) ** 2 / Ss
    for r in rows:
        r["a"] = slope(r.get("AR_eff", r["AR"]), r["tan50"])
    S = sum(r["S"] for r in main)
    mac = sum(r["S"] * r["mac"] for r in main) / S
    x25 = sum(r["S"] * r["x25"] for r in main) / S
    y = sum(r["S"] * r["y"] for r in main) / S
    can = [r for r in rows if r["role"] == "canard"]
    if can:                                                 # el ala grande vuela en parte en la estela del canard
        e = downwash(can[0]["a"], can[0]["AR"])
        for r in main:
            r["k"] = 1 - 0.5 * e
    Sst = sum(r["S"] for r in stack)
    eps = downwash(sum(r["S"] * r["a"] for r in stack) / Sst, sum(r["S"] * r.get("AR_eff", r["AR"]) for r in stack) / Sst)
    for r in main:
        if r["role"] == "tandem":
            r["k"] = 1 - eps
    if d["htail"]["on"]:
        h = dict(plan(d["htail"]), kind="htail", role="htail", eta=1.0 if typ == "t" else ETA_TAIL)
        h["a"] = slope(h["AR"], h["tan50"])
        h["k"] = 1 - eps * (0.8 if typ == "t" else 1.0)
        h["S_full"] = h["S"]
        if typ in ("v", "inv_v"):
            h["S"] *= math.cos(math.radians(d["tail"]["vangle"])) ** 2
        rows.append(h)
    num = sum(r["eta"] * r["a"] * r["S"] * r["k"] * r["x25"] for r in rows)
    den = sum(r["eta"] * r["a"] * r["S"] * r["k"] for r in rows)
    nac = (d.get("engines") or {}).get("layout") in ("twin", "quad")
    shift = (FUS_SHIFT_NAC if nac else FUS_SHIFT) if d["fuselage"]["on"] else 0.0
    if shift and ac_twin().new(d):
        shift = max(shift, body_shift(d, S * mac))
    return {"rows": rows, "S": S, "mac": mac, "x25": x25, "xle": x25 - 0.25 * mac, "y": y, "b": max(r["b"] for r in main), "np": num / den - shift * mac,
            "layout": lay, "main": main, "canard": can[0] if can else None}


def fin_area(d, an):
    """(Sv efectiva, x25) de la superficie vertical: deriva(s) y la parte vertical de una cola en V."""
    t = d.get("tail") or {}
    Sv = Sx = 0.0
    if d["vtail"]["on"]:
        v = plan_v(d["vtail"])
        s = v["S"] * (2 if t.get("fins", 1) == 2 else 1) * math.cos(math.radians(t.get("cant", 0.0))) ** 2
        Sv, Sx = s, s * v["x25"]
    if t.get("type") in ("v", "inv_v") and d["htail"]["on"]:
        h = next(r for r in an["rows"] if r["kind"] == "htail")
        s = h["S_full"] * math.sin(math.radians(t["vangle"])) ** 2
        Sv, Sx = Sv + s, Sx + s * h["x25"]
    return (Sv, Sx / Sv) if Sv > 0 else (0.0, None)


# ------------------------------------------------------------------------------------------------------------ velocidad mínima
# La velocidad a la que la PRIMERA zona de un ala llega a lo más que da su perfil, con el avión equilibrado (fuerza = peso, morro quieto) y el CG en su
# sitio. Un canard o el ala delantera de un tándem tienen que ceder antes que la de atrás, así que mandan ellos: el resto del ala no llega nunca a dar todo.
# Red de vórtices de una fila (Weissinger). MISMA cuenta que stallSpeed() de app/static/plane/aero.js (allí están las fuentes): si cambias una, cambia la otra.
NU, NW, NT, TIP, A_DELTA, K_VORTEX = 1.5e-5, 10, 5, 0.97, 18.0, 0.5
FOILS = {                         # perfiles de siempre: (grosor, curvatura, ángulo sin sustentación en rad, Cm0); el resto se calcula con su dibujo
    "ag17-il": (0.0646, 0.0203, -0.03816, -0.0542), "ag35-il": (0.0865, 0.0238, -0.03631, -0.0467), "ah83150q-il": (0.15, 0.0413, -0.0633, -0.0753),
    "clarky-il": (0.1167, 0.0343, -0.05892, -0.0841), "e184-il": (0.0832, 0.0114, 0.01132, 0.0304), "e387-il": (0.0907, 0.0365, -0.05837, -0.0822),
    "eh1090-il": (0.0899, 0.01, -0.00591, 0.0), "eh1590-il": (0.0899, 0.0149, -0.00886, 0.0), "eh2012-il": (0.1199, 0.0199, -0.01182, 0.0),
    "mh32-il": (0.0869, 0.0239, -0.04188, -0.0578), "mh45-il": (0.0984, 0.0173, -0.00653, 0.0063), "mh60-il": (0.1008, 0.0182, -0.00688, 0.0056),
    "mh61-il": (0.1023, 0.0149, 0.00326, 0.0184), "mh62-il": (0.0929, 0.0164, -0.00861, -0.0003), "n0012-il": (0.1193, 0.0, 0.0, 0.0),
    "naca0008-il": (0.0795, 0.0, 0.0, 0.0), "naca23012-il": (0.1193, 0.0183, -0.01985, -0.0113), "naca2412-il": (0.1192, 0.0199, -0.03666, -0.0529),
    "naca4412-il": (0.1194, 0.0399, -0.07293, -0.105), "rg15-il": (0.0891, 0.0176, -0.04521, -0.0685), "s1223-il": (0.1213, 0.0858, -0.24747, -0.3927),
    "s5010-il": (0.0982, 0.023, -0.01072, 0.0079), "s5020-il": (0.084, 0.0265, -0.01307, 0.0069), "sd7037-il": (0.092, 0.0291, -0.05509, -0.0798),
}
_foils, _speeds = {}, {}


def _foil(aid):
    from mech3d import aircraft as ac
    key = ac.canonical_id(aid)
    if key in FOILS:
        return FOILS[key]
    if key in _foils:
        return _foils[key]
    m = ac.NACA_RE.match(key)
    x = (1 - np.cos(np.pi * np.arange(101) / 100)) / 2
    if m:
        c, p, th = int(key[5]) / 100, int(key[6]) / 10, int(key[7:9]) / 100
        z = np.zeros(101) if not c or not p else np.where(x < p, c / (p * p) * (2 * p * x - x * x), c / (1 - p) ** 2 * (1 - 2 * p + 2 * p * x - x * x))
    else:
        if not os.path.exists(os.path.join(ac.AIRFOIL_DIR, key + ".dat")):
            return (0.1, 0.0, 0.0, 0.0)                       # (aún sin descargar: como un perfil simétrico, que es lo prudente)
        try:
            a = ac.get_airfoil(key)
        except Exception:                                     # noqa: BLE001 (un perfil roto no tumba los datos de vuelo)
            return (0.1, 0.0, 0.0, 0.0)
        up, lo = np.interp(x, a["xs"], a["zu"]), np.interp(x, a["xs"], a["zl"])
        z, th = (up + lo) / 2, max(0.0, float((up - lo).max()))
    q = np.pi * np.arange(101) / 100
    sl, F, G = np.diff(z) / np.diff(x), np.sin(q) - q, np.sin(2 * q) / 2 - np.sin(q)
    r = _foils[key] = (th, float(z[np.argmax(np.abs(z))]), float(-(sl * np.diff(F)).sum() / np.pi), float(0.5 * (sl * np.diff(G)).sum()))
    return r


def _cl_top(th, camb, Re, neg):
    """Tope de un perfil (el de fuerza_calc.js, clMax)."""
    t, k = np.clip(th * 100, 2, 13), np.clip(camb * 100, -6, 9) * np.where(neg, -1, 1)
    return np.maximum(0.35, (0.55 + 0.033 * t + 0.11 * k) * np.clip((np.maximum(Re, 5000) / 150000) ** 0.05, 0.8, 1.12))


def _pitch(d, S):
    """El mando que sube y baja el morro: (superficie, de, a, bisagra) en fracciones."""
    if "htail" in S:                                          # (en un ala volante no cuenta la cola, aunque el diseño la traiga encendida)
        return "htail", 0.0, 1.0, (d["htail"].get("elevator") or {}).get("hinge") or 0.7
    for k in ("wing2", "wing3"):
        c = next((c for c in ((d.get(k) or {}).get("controls") or []) if c.get("type") == "elevator"), None) if k in S else None
        if c:
            return k, c.get("start") or 0.0, c.get("end") or 1.0, c.get("hinge") or 0.7
    w = d["wing"]
    L, e = [c for c in (w.get("controls") or []) if c.get("type") in ("elevon", "aileron", "flaperon")], w.get("elevons")
    if L:
        return "wing", min(c.get("start") or 0.0 for c in L), max(c.get("end") or 1.0 for c in L), L[0].get("hinge") or 0.75
    if d.get("type") == "flying_wing" and not isinstance(w.get("controls"), list) and e and e.get("on"):
        a, b = e.get("start") or 0.0, e.get("end") or 0.96
        return "wing", a, b, 1 - e["chord_mm"] / (w["root_chord"] + (w["tip_chord"] - w["root_chord"]) * (a + b) / 2) if e.get("chord_mm") else e.get("hinge") or 0.78
    return "wing", 0.15, 0.95, 0.75


def _horse(P, A, B, e2):
    """Velocidad que mete en cada P (n,1,3) una herradura A→B (1,n,3) con las patas hacia +X; e2 = radio² del núcleo de las patas."""
    a, b = P - A, P - B
    ra, rb = np.sqrt((a * a).sum(-1)), np.sqrt((b * b).sum(-1))
    c, l = np.cross(a, b), a - b
    c2 = (c * c).sum(-1) + e2 * (l * l).sum(-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(c2 > 1e-16, (l * (a / ra[..., None] - b / rb[..., None])).sum(-1) / c2, 0.0)
        ha, hb = a[..., 1] ** 2 + a[..., 2] ** 2 + e2, b[..., 1] ** 2 + b[..., 2] ** 2 + e2
        p, q = np.where(ha > 1e-16, (1 + a[..., 0] / ra) / ha, 0.0), np.where(hb > 1e-16, (1 + b[..., 0] / rb) / hb, 0.0)
    return np.stack([k * c[..., 0], k * c[..., 1] + p * a[..., 2] - q * b[..., 2], k * c[..., 2] - p * a[..., 1] + q * b[..., 1]], -1)


def stall_speed(d, g, cg):
    """→ m/s, o None si no se puede (sin peso, medidas imposibles). cg en mm."""
    kinds = ["wing"] + [k for k in ("wing2", "wing3") if (d.get(k) or {}).get("on")]
    ids = [_foil(d[k][a]) for k in kinds for a in ("airfoil", "tip_airfoil") if d[k].get(a)]
    key = json.dumps([d.get("type"), [d.get(k) for k in ("wing", "wing2", "wing3", "htail", "tail", "vtail", "winglets")], g, cg, ids], sort_keys=True, default=str)
    if key not in _speeds:
        if len(_speeds) > 200:
            _speeds.clear()
        try:
            v = _stall_speed(d, g, cg, kinds)
        except (ArithmeticError, ValueError, np.linalg.LinAlgError):
            v = None
        _speeds[key] = v
    return _speeds[key]


def _stall_speed(d, g, cg, kinds):
    from collections import defaultdict
    from mech3d import aircraft as ac
    S = ac.surfaces(d, defaultdict(lambda: None))             # (sólo la planta y dónde está cada una: no hacen falta los perfiles)
    kinds, (ck, cs, ce, hinge) = [k for k in kinds if k in S], _pitch(d, S)
    qh = math.acos(1 - 2 * min(1.0, max(0.0, hinge)))
    tau, cmd = 1 - (qh - math.sin(qh)) / math.pi, -0.5 * math.sin(qh) * (1 - math.cos(qh))
    Q, Sw = [], 0.0
    for si, kind in enumerate(kinds + (["htail"] if "htail" in S else [])):
        s, n = S[kind], NT if kind == "htail" else NW
        fr = np.array(_foil(d[kind]["airfoil"]))
        ft = np.array(_foil(d[kind]["tip_airfoil"])) if d[kind].get("tip_airfoil") else fr
        P = np.array([s.to_world(s.place(i / n, [[0.0, 0.0], [s.chord(i / n), 0.0]])) for i in range(n + 1)]) / 1000.0
        a, b = P[:-1], P[1:].copy()
        b[-1] += (P[n - 1] - P[n]) * 0.25                     # la última, a 1/4 de su ancho de la punta (Hough 1973)
        t = (np.arange(n) + 0.5) / n
        A, B = a[:, 0] + (a[:, 1] - a[:, 0]) * 0.25, b[:, 0] + (b[:, 1] - b[:, 0]) * 0.25
        cv = (a[:, 1] + b[:, 1] - a[:, 0] - b[:, 0]) / 2
        c = np.sqrt((cv * cv).sum(1))
        u, sv = cv / c[:, None], B - A
        nx = np.cross(u, sv)
        f = fr + (ft - fr) * t[:, None]
        w, dy = np.hypot(b[:, 0, 1] - a[:, 0, 1], b[:, 0, 2] - a[:, 0, 2]), b[:, 0, 1] - a[:, 0, 1]
        Q.append((np.full(n, si), np.full(n, kind != "htail"), t, A, B, c, w, dy, (A + B) / 2 + cv / 2, nx / np.sqrt((nx * nx).sum(1))[:, None] - f[:, 2:3] * u,
                  np.minimum(1.0, w / np.sqrt((sv * sv).sum(1))), f, ((kind == ck) & (t > cs) & (t < ce)).astype(float)))
        if kind == "wing":
            Sw += 2 * float((dy * c).sum())
    si, lift, t, A, B, c, w, dy, C, nv, cosL, f, fl = (np.concatenate(q) for q in zip(*Q))
    n = len(t)
    e2 = np.where(si[:, None] == si[None], 0.0, (0.5 * np.maximum(w[:, None], w[None])) ** 2)
    m1 = np.array([1.0, -1.0, 1.0])
    V = _horse(C[:, None], A[None], B[None], e2) + _horse((C * m1)[:, None], A[None], B[None], e2) * m1
    G = np.linalg.solve((V * nv[:, None]).sum(-1) / (4 * math.pi), -np.c_[nv[:, 0], nv[:, 2], nv[:, 2] * tau * fl])
    # fuerza/q y momento/q (+ = levanta el morro) de los tres vuelos base: curvatura y torsión, ángulo y mando
    F = 4 * G * dy[:, None]
    L, X = F.sum(0), (F * (cg / 1000.0 - (A[:, 0] + B[:, 0]) / 2)[:, None]).sum(0)
    X[0] += 2 * (f[:, 3] * c * c * w).sum()
    X[2] += 2 * cmd * (fl * c * c * w).sum()
    L, X = L.tolist(), X.tolist()
    W, lim = g / 1000.0 * 9.81, math.radians(25)
    det = L[1] * X[2] - L[2] * X[1]
    has = abs(det) > 1e-12
    clip = lambda v: max(-lim, min(lim, v))
    if d["wing"].get("shape") == "delta" or (d["wing"]["span"] / 1000.0) ** 2 / Sw < 2.5:
        # delta: los remolinos lo sostienen más allá; se vuela hasta unos 18° y el mando, para sujetar el morro, quita fuerza
        sa, ca = math.sin(math.radians(A_DELTA)), math.cos(math.radians(A_DELTA))
        dl = clip(-(ca * X[0] + sa * X[1]) / (ca * X[2])) if has else 0.0
        q = min(ca * (ca * (L[0] + dl * L[2]) + sa * L[1]) + K_VORTEX * math.pi * sa * sa * ca * Sw, 0.9 * Sw)      # (nunca más de CL = 0,9: con poca flecha casi no hay remolino y la punta ya ha cedido)
        return math.sqrt(2 * W / (RHO * q)) if q > 0 else None
    k = lift & (t <= TIP)

    def top(V):
        need, ca, dl, r = 2 * W / (RHO * V * V), 1.0, 0.0, 0.0
        for _ in range(6):
            r = need / ca - L[0]
            dl = clip((-L[1] * X[0] - r * X[1]) / det) if has else 0.0
            r = (r - dl * L[2]) / L[1]
            ca = 1 / math.sqrt(1 + r * r)
        cl = 2 * (ca * (G[k, 0] + dl * G[k, 2]) + r * ca * G[k, 1]) / c[k]
        dc = np.clip(fl[k] * math.pi * tau * dl * np.where(cl < 0, -1, 1), -0.5, 0.5)
        return float((np.abs(cl) / (np.maximum(0.3, _cl_top(f[k, 0], f[k, 1], V * c[k] / NU, cl < 0) + dc) * cosL[k])).max())
    a, b = 1.0, 80.0
    if not W > 0 or not top(b) <= 1:
        return None
    for _ in range(30):
        m = (a + b) / 2
        a, b = (m, b) if top(m) > 1 else (a, m)
    return b


def _common(st, g, S_dm2, layout, clmax, d, cg):
    cub = g / S_dm2 ** 1.5
    st["cubic_loading"] = round(cub, 2)
    st["cubic_level"] = "g" if cub <= CUBIC_OK else "y" if cub <= CUBIC_WARN else "r"
    v = math.sqrt(2 * g / 1000 * 9.81 / (RHO * S_dm2 / 100 * clmax))
    st["stall_kmh"] = round(3.6 * max(v, stall_speed(d, g, cg) or 0.0), 1)      # nunca menos que la cuenta corta: todo el ala a clmax


def extend_stats(d, st, clearance=True):
    """Añade a los datos de vuelo de siempre los de §2 y, si el avión es v3, recalcula CG, volúmenes de cola y carga alar."""
    from mech3d import aircraft as ac
    an = analyse(d)
    v3 = ac.is_v3(d)
    lay, mac, g = an["layout"], an["mac"], d["mass"]["target_g"]
    old = not v3 and lay == "conventional"
    sm_key = lay if lay in ("canard", "tandem", "tailless") else ("tailless" if not d["htail"]["on"] else lay)
    lo, mid, hi = SM[sm_key]
    if not old:
        S_dm2 = an["S"] / 1e4
        cg = an["np"] - mid * mac
        cmin, cmax = an["np"] - hi * mac, an["np"] - lo * mac
        if sm_key in ("conventional", "biplane", "triplane"):
            lim = an["xle"] + 0.35 * mac                     # nunca más atrás del 35 % de la cuerda
            if cg > lim:
                cg = lim
            cmax = min(cmax, max(lim, cg))
            cmin = min(cmin, cg - 0.04 * mac)
        st.update(wing_area_dm2=round(S_dm2, 2), mac=round(mac, 1), mac_x=round(an["xle"], 1), mac_y=round(an["y"], 1),
                  aspect_ratio=round(an["main"][0]["AR"], 2), cg_x=round(cg, 1), cg_min=round(cmin, 1), cg_max=round(cmax, 1),
                  wing_loading=round(g / S_dm2, 1))
        h = next((r for r in an["rows"] if r["kind"] == "htail"), None)
        st.update(htail_area_dm2=None, lh=None, vh=None, vtail_area_dm2=None, lv=None, vv=None)
        if h is not None:
            lh = h["x25"] - an["x25"]
            st.update(htail_area_dm2=round(h["S"] / 1e4, 2), lh=round(lh, 1), vh=round(h["S"] * lh / (an["S"] * mac), 3))
        Sv, xv = fin_area(d, an)
        if Sv:
            lv = xv - an["x25"]
            st.update(vtail_area_dm2=round(Sv / 1e4, 2), lv=round(lv, 1), vv=round(Sv * lv / (an["S"] * an["b"]), 4))
        if an["canard"]:
            c = an["canard"]
            st["vc"] = round(c["S"] * (an["x25"] - c["x25"]) / (an["S"] * mac), 3)
    st["layout"] = lay
    st["np_x"] = round(an["np"], 1)
    st["static_margin"] = round((an["np"] - st["cg_x"]) / mac, 3)
    st["sm_range"] = [lo, hi]
    st["mac_ref"], st["x_ref"] = round(mac, 1), round(an["xle"], 1)
    st["s_total_dm2"] = round(an["S"] / 1e4, 2)
    st["surfaces"] = [{"kind": r["kind"], "role": r["role"], "S_dm2": round(r["S"] / 1e4, 2), "AR": round(r["AR"], 2), "MAC": round(r["mac"], 1),
                       "x25": round(r["x25"], 1), "a": round(r["a"], 3), "k": round(r["k"], 3), "eta": r["eta"]} for r in an["rows"]]
    delta = d["wing"].get("shape") == "delta"
    _common(st, g, an["S"] / 1e4, lay, 1.0 if delta or lay in ("canard", "tailless") else 1.2, d, st["cg_x"])
    st["prop_clearance"] = None
    fn = ac._hook("prop_clearance") if v3 and clearance else None
    if fn is not None:
        try:
            v = fn(d, ac.make_fus(d), ac.surfaces(d))
            st["prop_clearance"] = None if v is None else round(float(v), 1)
        except ac.AirfoilError:
            raise
        except Exception as e:                              # un dato secundario no debe impedir ver los demás
            st["prop_clearance_error"] = f"{type(e).__name__}: {e}"
    return st


def extend_fw(d, st):
    """Ala volante: los campos comunes nuevos (sus cálculos propios están en aircraft_fw.fw_stats y no cambian)."""
    S = st["wing_area_dm2"]
    ex = {"layout": "tailless", "s_total_dm2": S, "mac_ref": st.get("mac"), "x_ref": st.get("mac_x"), "sm_range": [SM["tailless"][0], SM["tailless"][2]],
          "surfaces": [], "prop_clearance": None}
    _common(ex, d["mass"]["target_g"], S, "tailless", 1.0, d, st["cg_x"])
    for k, v in ex.items():
        st.setdefault(k, v)
    return st
