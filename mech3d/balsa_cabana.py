"""BALSA: el ala que va por el aire, encima del cuerpo (parasol y triplano), la de en medio y la alita de abajo (docs/avion/specs/balsa_todos.md §1.2). Encargo A.

    alto_*     el ala de arriba: la de siempre, de una pieza, apoyada en la cabaña en vez de en el cuerpo
    medio_*    la de en medio de un triplano: dos mitades en un tubo que atraviesa las dos placas de la cabaña
    alita_*    la alita de abajo de un parasol: dos mitades macizas, de láminas de balsa pegadas y lijadas, en un tubo que atraviesa el cuerpo
    cabana_*   lo que une: las dos placas, el travesaño y la placa de las tuercas de balsa_bi, sin copiarlas
Cada ala aguanta sola su parte; no hacen falta montantes ni cables. Nadie ha cortado ni volado nada de esto.
"""
import copy
import math

import numpy as np

from mech3d import balsa_ala as al, balsa_ala_eli as eli, balsa_ala_tubo as tubo, balsa_bi as bi, balsa_calc as bc, balsa_geo as geo
from mech3d.balsa_ala import A
from mech3d.balsa_wing import ip

R, B = geo.RULES, bi.B


# ------------------------------------------------------------------------------------------------------------ el ala de arriba
def alto_size(d, S, F, b, acro=False):
    z = al.centro_size(d, S, F, b, acro, lambda e: al.Panel(S, e))
    z["dz"] = 0.0
    return z


def alto_build(d, b, SS, F, ctx):
    out = al.finish(Alto(d, b, SS, F, ctx), ctx, "Tira de fibra de vidrio de 40 mm para la unión del ala")
    return out


class Alto(al.Ala):
    union = "aire"

    def info(self):
        o = super().info()
        o["textos"] = {"mount": ["Mete la lengüeta del ala en el travesaño de la cabaña y apoya la parte de atrás.", "Atorníllala con los dos tornillos de nailon.", "De cada punta a la cola tiene que haber la misma distancia."]}
        return o


class AltoEli(Alto):
    """La misma, elíptica (balsa_ala_eli)."""
    curved, tip_curve = True, eli.Eliptica.tip_curve


def alto_eli_size(d, S, F, b, acro=False):
    return dict(eli.size(d, S, F, b, acro), dz=0.0)


def alto_eli_build(d, b, SS, F, ctx):
    return al.finish(AltoEli(d, b, SS, F, ctx), ctx, "Tira de fibra de vidrio de 40 mm para la unión del ala")


# ------------------------------------------------------------------------------------------------------------ la cabaña: medidas
def swap(kit):
    """(diseño, superficies) con el ala de arriba en «wing2» y otra debajo en «wing», que es como los lee balsa_bi."""
    up = next(c for c in kit.wings if c.t["seat"] == "aire")
    low = next((c for c in kit.wings if c is not up and c.t["seat"] == "baja"), None)
    d = dict(kit.d, wing2=dict(kit.d[up.key], on=True))
    SS = dict(kit.SS, wing2=kit.SS[up.key])
    if low:
        d["wing"], SS["wing"] = kit.d[low.key], kit.SS[low.key]
    else:                                                       # (sin otra ala debajo: una cualquiera, que sólo cuenta para los montantes, y no los lleva)
        SS["wing"] = copy.copy(SS["wing2"])
        SS["wing"].z0 -= SS["wing2"].cr
    return d, SS, up, low


def mids(kit):
    return [c for c in kit.wings if c.id == "en_medio"]


def cab_loads(kit, b, acro):
    """Las cuentas de la cabaña (balsa_bi.loads) con el ala de arriba de verdad y, si hay una en medio, con lo que empuja a las placas."""
    d, SS, up, _ = swap(kit)
    dv, Sv = kit.view(up)
    u = up.z if up.z.get("yc") is not None else up.fn("size")(dv, Sv["wing"], kit.F, b, acro)
    o = bi.loads(d, SS, kit.F, b, u)
    c = SS["wing2"].cr
    more = sum(bc.lift(*al.loads(kit.view(m)[0], acro)[:2]) for m in mids(kit))
    o["mid"] = more
    o["glue"] = (o["T"] + more / 2) / (B["side_foot"][0] * 0.55 * c)
    if o["glue"] > B["glue_mpa"]:
        o["bad"] = o["bad"] or ("cabane", o["glue"])
    return o, u


def plate_y(kit, b, acro):
    """Y de la cara de fuera de las placas de la cabaña, donde más salen."""
    o, _ = cab_loads(kit, b, acro)
    S = kit.SS[swap(kit)[2].key]
    y = max(float(kit.F.ab(x)[0]) for x in np.linspace(S.x0, S.x0 + S.cr, 30))
    return y + o["side_n"] * geo.t_real(b, o["side_mat"], 3) + 0.8


# ------------------------------------------------------------------------------------------------------------ el ala de en medio
def medio_size(d, S, F, b, acro=False, kit=None, comp=None):
    U = kit.SS[swap(kit)[2].key]
    return tubo.size(d, S, F, b, acro, y=plate_y(kit, b, acro), x_max=U.x0 + 0.76 * U.cr)      # (hasta ahí hay placa)


class Medio(tubo.Tubo):
    step = ("Pon el ala de en medio", ["Mete el tubo de carbono por los agujeros de las dos placas de la cabaña.", "Ensarta cada mitad hasta que su costilla toque la placa: el pasador entra en su agujero y así no gira.", "Aprieta el tornillo de nailon por dentro de la cabaña."])

    def info(self):
        o = super().info()
        o["pasos"][0]["after"] = "cabana"
        o["union"]["kind"] = "cabana"                           # (atraviesa las placas de la cabaña, no el cuerpo)
        return o


def medio_build(d, b, SS, F, ctx):
    return al.finish(Medio(d, b, SS, F, ctx), ctx)


# ------------------------------------------------------------------------------------------------------------ la alita de abajo
LAYER = 3                                                       # láminas de balsa de 3 mm


def alita_size(d, S, F, b, acro=False):
    P = al.Panel(S, 0.001)
    z = al.base(d, S, F, b, acro, P, 0.12, 1, 2)
    y = tubo.side_y(S, F)
    M = bc.moment_at(S, y, z["Mr"])
    D, di = 6, 4
    x = P.x_at(0.0, 0.32)
    L = min(0.45 * (S.L - y), 60.0)
    use = {"tubo": bc.round_bend(M, D, di), "encolado del tubo": M / (0.7 * L) / (L / 2 * D) / bc.GLUE["balsa"], "raíz, balsa": bc.rect_bend(M, 0.5 * S.cr, max(P.H(0.0, x) - D, 1.0), "balsa")}
    z.update(use=use, y=y, sa=y, rod_d=D, rod_in=di, rod_x=[x], reach=y + L, dz=0.0, rib_mat="ply", left=max(z["left"], R["side_min"]))
    w = max(use.values())
    if w > 1 or P.H(0.0, x) < D + 3:
        z["bad"] = ("joint", round(w, 2))
    return z


def alita_build(d, b, SS, F, ctx):
    """Dos mitades macizas: láminas de balsa cortadas cada una con la silueta que le toca a su altura, pegadas y lijadas hasta el perfil con dos plantillas."""
    z, S = ctx["size"], SS["wing"]
    P, y0, c = z["panel"], z["y"], ctx["comp"]
    t = geo.t_real(b, "balsa", LAYER)
    x, D, L = z["rod_x"][0], z["rod_d"], z["reach"] - z["y"]
    st = sorted({*np.linspace(y0, S.L, 16), *(n[0] for n in S.nodes if y0 < n[0] < S.L)})
    U, Lo, _, _ = P.faces(y0)
    zm = float(ip(U, x) + ip(Lo, x)) / 2                         # el tubo, a media altura: cae entre las dos láminas del medio
    top, bot = float(U[:, 1].max()), float(Lo[:, 1].min())
    nu, nl = max(2, math.ceil((top - zm) / t - 0.05)), max(2, math.ceil((zm - bot) / t - 0.05)) if zm - bot > t * 1.05 else 1
    nl = max(nl, math.ceil((D / 2 + 1.0) / t))
    nu = max(nu, math.ceil((D / 2 + 1.0) / t))
    parts, sticks, J = [], [], []
    names = [f"lamina_{k + 1}" for k in range(nl + nu)]
    W = lambda X, Y, Z: S.to_world(np.array([[X, Y, S.z0 + Z]], float))[0]
    pin_x = float(P.x_at(y0, 0.68))
    prev = None
    for k, pid in enumerate(names):
        z0 = zm + (k - nl) * t
        z1 = z0 + t
        fr, bk = [], []
        for s in st:
            u_, l_ = P.faces(s)[:2]
            g = np.linspace(P.x_le(s), P.x_le(s) + P.chord(s), 200)
            m = (ip(u_, g) >= min(z0, z1) + 0.15) & (ip(l_, g) <= max(z0, z1) - 0.15)
            if m.sum() < 8:
                continue
            fr.append((float(g[m][0]), s - y0))
            bk.append((float(g[m][-1]), s - y0))
        if len(fr) < 2:
            continue
        out = np.array(fr + bk[::-1])
        p = geo.BPart(pid, f"Alita, lámina {k + 1}", "rib", "balsa", LAYER, b, geo.ccw(geo.tidy(np.c_[out[:, 1], -out[:, 0]] - (0, -out[:, 0].max()))), qty=2, mirror=True, split="butt",
                      where="Alita de abajo: van una encima de otra, de la 1 (abajo) a la última.", how="Pégalas con cola blanca y peso encima, alineadas por la raíz. Las de en medio llevan el hueco del tubo.")
        xm = out[:, 0].max()
        O = W(xm, y0 + 0.05, z0)
        p.put(geo.frame(O, W(xm, y0 + 1.05, z0) - O, W(xm - 1.0, y0 + 0.05, z0) - O))      # u = hacia la punta (la veta), v = hacia delante, w = arriba
        for q, q_, half, ln in (("tubo", x, D / 2, L), ("pasador", pin_x, 1.5, 25.0)):
            zc = zm if q == "tubo" else float(ip(U, pin_x) + ip(Lo, pin_x)) / 2
            zc = zm + (math.floor((zc - zm) / t) + 0.5) * t if q == "pasador" else zc
            if z0 < zc + half - 0.01 and z1 > zc - half + 0.01:
                w = 2 * half + 0.2
                p.out = _notch(p.out, xm - q_, w, ln + 1.0)
                p.feat(q, "notch", geo.rect(0, xm - q_ - w / 2, ln + 1.0, xm - q_ + w / 2), w, ln)
        if prev is not None:
            both = np.array([max(prev.out[:, 0].min(), p.out[:, 0].min()), min(prev.out[:, 0].max(), p.out[:, 0].max())])
            J.append(geo.joint(p, p.feat("abajo", "face", p.out), prev, prev.feat("arriba", "face", p.out + (0, prev.xm - xm)), "face", "blanca")) if both[1] > both[0] else None
        p.xm = xm
        p.stage = "alita"
        parts.append(p)
        prev = p
    zp = zm + (math.floor((float(ip(U, pin_x) + ip(Lo, pin_x)) / 2 - zm) / t) + 0.5) * t
    a, e = W(x, z["reach"], zm), W(pin_x, y0 + 25.0, zp)
    tub = geo.Stick("tubo", "Tubo de la alita", "tube", [a * (1, -1, 1), a], d=D, d_in=z["rod_in"], group="rod", where="Atraviesa el cuerpo y entra en las dos mitades de la alita. Con epoxi.")
    pin = geo.Stick("pasador", "Pasador de la alita", "carbon", [W(pin_x, y0 - A["pin_in"], zp), e], d=3, qty=2, both=True, group="rod", where="Pegado en la alita; asoma 12 mm y entra en el cuerpo, para que no gire.")
    for s_, nm in ((tub, "tubo"), (pin, "pasador")):
        s_.stage = "alita_puesta"
        sticks.append(s_)
        J += [geo.joint(q, q.get(nm), s_, None, "rod", "epoxi") for q in parts if any(f.id == nm for f in q.feats)]
    for i, s in enumerate((y0, 0.8 * S.L), start=1):             # plantillas del perfil, por fuera
        u_, l_ = P.faces(s)[:2]
        g = P.x_le(s) + P.chord(s) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 40)))
        for nm, C, k in (("arriba", u_, 1), ("abajo", l_, -1)):
            h = k * ip(C, g)
            Q = np.r_[np.c_[g, h], [(g[-1], h.max() + 10), (g[0], h.max() + 10)]]
            p = geo.BPart(f"gauge_{nm}_{i}", f"Plantilla de la alita {i}, {nm}", "gauge", "ply", 3, b, geo.ccw(geo.tidy(Q - (g[0], 0))), grain="free", where="No va en el avión: es para lijar la alita.", how=f"Es la de {'la raíz' if i == 1 else 'cerca de la punta'}, por {nm}.")
            p.put(geo.frame(W(g[0], s, 0.0), (1, 0, 0), (0, 0, k)), both=False)
            p.stage = "alita"
            parts.append(p)
    raiz = [(float(q[0]), float(q[2])) for q in (W(v[0], y0, v[1]) for v in [*U, *Lo[::-1]])]
    o, r = W(x, y0, zm), W(pin_x, y0, zp)
    info = {"mode": "baja", "dz": 0.0, "yc": z["yc"], "e": 0.0, "x_le": S.x0, "x_te": S.x0 + S.cr, "face": lambda X, Y, up=True: S.z0 + np.interp(X, *((U if up else Lo).T)), "seat": [], "tongue": {}, "bolts": [], "rods": [], "ribs": [], "stations": [], "panel": P,
            "lift": 0.0, "servo": None, "table": 0.0, "sin_pasos": ["web", "ribs", "root", "rear", "top", "flip", "bot", "left", "join", "centre", "tips", "mount"],
            "union": {"kind": "bayoneta", "y": y0, "tubo": {"x": float(o[0]), "z": float(o[2]), "d": D, "d_in": z["rod_in"], "L": L}, "pin": {"x": float(r[0]), "z": float(r[2]), "d": 3.0}, "tornillo": None, "cable": None, "raiz": raiz},
            "pasos": [{"key": "alita", "title": "Alita de abajo", "wait": "Cola blanca: 1 hora.", "after": "start" if c.key == "wing" else "tips", "dir": (0, 0, 1.0), "far": (0, 0, 30.0),
                       "text": ["Apila las láminas de cada mitad por orden de número, alineadas por la raíz, y pégalas con peso encima.", "Cuando seque, líjala hasta que entren las plantillas: la 1 en la raíz y la 2 cerca de la punta."]},
                      {"key": "alita_puesta", "title": "Pon la alita de abajo", "wait": "Epoxi: 30 minutos.", "after": "roof", "dir": (0, 1.0, 0), "far": (0, 60.0, 0),
                       "text": ["Mete el tubo por los dos lados del cuerpo, a escuadra, y pega con epoxi una mitad de la alita en cada punta.", "El pasador entra en su agujero del cuerpo: así las dos quedan al mismo ángulo."]}]}
    return parts, sticks, J, info


def _notch(P, v, w, ln):
    """El contorno P (u desde la raíz) con una ranura abierta por la raíz: de alto w, centrada en v, y ln de fondo."""
    P = geo.ccw(P)
    n = len(P)
    i = next(k for k in range(n) if abs(P[k][0]) < 0.3 and abs(P[(k + 1) % n][0]) < 0.3 and P[k][1] > v > P[(k + 1) % n][1])
    k = [(0.0, v + w / 2), (ln, v + w / 2), (ln, v - w / 2), (0.0, v - w / 2)]
    return geo.ccw(geo.clean(np.vstack([P[:i + 1], k, P[i + 1:]]), 0.005))


# ------------------------------------------------------------------------------------------------------------ la cabaña: piezas
class Cab(bi.Bi):
    def __init__(self, kit, b, F, ctx, z):
        d, SS, up, low = swap(kit)
        self.windows = not mids(kit)
        super().__init__(d, b, SS, F, dict(ctx, size={"loads": z["loads"], "upper": z["upper"]}))
        self.wu = up.info
        self.wi = low.info if low and low.info.get("face") and (low.info.get("union") or {"kind": "asiento"})["kind"] == "asiento" else {"x_le": 1e9, "x_te": 1e9, "face": lambda *a: -1e9}


def cabana_check(kit, comp, b, acro):
    o, u = cab_loads(kit, b, acro)
    mb = B["bend"]
    use = {"travesaño": o["front"] / mb["birch"], "gancho de la lengüeta": o["hook"], "placa de las tuercas": o["plate"] / mb["birch"], "tornillos": o["bolt"] / B["nylon_mpa"], "placas de lado": o["side"] / mb[o["side_mat"]],
           "placas de lado, pandeo": 1.5 / max(o["buckle"], 1e-6), "ranura del travesaño": o["tear"], "pegado al cuerpo": o["glue"] / B["glue_mpa"]}
    return {"loads": o, "upper": u, "use": use, "bad": o["bad"]}


def cabana_build(d, b, SS, F, bi_, ctx):
    kit, comp = ctx["kit"], ctx["comp"]
    q = Cab(kit, b, F, ctx, comp.z)
    q.cabane(None, bi_)
    for m in mids(kit):                                         # el tubo, el pasador y el tornillo del ala de en medio, en las placas
        u, sp = m.info["union"], q.side
        I = np.linalg.inv(sp.place[0][1])
        for k, more in (("tubo", 0.3), ("pin", 0.3), ("tornillo", 0.0), ("cable", 0.0)):
            v = u.get(k)
            if v:
                c = (I @ np.array([v["x"], q.Yi(v["x"]) + 1.5, v["z"], 1.0]))[:2]
                sp.hole(geo.circle(*c, (v["d"] + more) / 2))
        t = next(s for s in m.info["_tubo"])
        C = geo.circle(*(I @ np.array([u["tubo"]["x"], q.Yi(u["tubo"]["x"]) + 1.5, u["tubo"]["z"], 1.0]))[:2], u["tubo"]["d"] / 2)
        q.J.append(geo.joint(sp, sp.feat("tubo_medio", "hole", C, u["tubo"]["d"]), t, None, "rod", "seco"))
    for p in q.parts:
        p.stage, p.peso = "cabana", "Cuerpo"
    comp.cab = q
    info = dict(q.info, pasos=[{"key": "cabana", "title": "Cuerpo: la cabaña, que sujeta el ala de arriba", "wait": "Epoxi: un día entero.", "after": "roof", "dir": lambda c: (0, 0, 1.0) if c.side == "" else (0, 1.0, 0), "far": (0, 60.0, 60.0),
                "text": ["Mete los pasadores de madera en los laterales: dicen dónde va cada placa.", "Pega por fuera las dos placas con epoxi, con el travesaño y la placa de las tuercas entre ellas.", "Prueba el ala de arriba antes de que seque: la lengüeta entra en el travesaño y los tornillos en sus tuercas."]}],
                figs=[{"title": "Cabaña, vista de lado", "note": "El morro va a la izquierda.", "ids": ["^cabane"], "view": "lado", "ghost": ["^side$"], "solo": True}])
    return q.parts, [], q.J, info


def cabana_finish(kit, comp, m, b, ctx):
    q = comp.cab
    body = m.info["body"]
    try:
        q.vent(m, body)
    except (KeyError, AttributeError):                          # (un cuerpo sin techo de los de siempre: los cables bajan por fuera)
        q.hole = None
    if q.hole is None and (kit.d.get(swap(kit)[2].key, {}).get("ailerons") or {}).get("on"):
        ctx["warn"]("info", "Los cables de los alerones de arriba bajan por fuera, pegados a la cabaña con cinta.")
    if (kit.d.get("struts") or {}).get("on"):
        ctx["warn"]("info", "En balsa va sin montantes entre las alas: según las cuentas no hacen falta, cada ala lleva sola su carga.")


def cabana_resumen(kit, comp, S):
    out = []
    for s in S:
        if s.startswith("Forra "):
            out.append("Cabaña: mete los pasadores en los laterales y pega por fuera las dos placas, con el travesaño y la placa de las tuercas entre ellas. Usa epoxi.")
            out.append("Prueba el ala de arriba: la lengüeta entra en el travesaño y dos tornillos la sujetan detrás.")
        out.append(s)
    return out
