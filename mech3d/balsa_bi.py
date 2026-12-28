"""BALSA: biplanos (dos alas, una encima de otra). Encargo «biplano», 23 dic. Amplía docs/avion/specs/balsa_spec.md §1.2 (2.º) y §13.

Cada ala se hace con `balsa_wing`, sin copiar nada: la de abajo, como cualquier ala baja; la de arriba, como un ala alta que en vez de en el cuerpo se apoya
en la cabaña. Aquí está lo que falta entre las dos:
- **Cabaña**: dos placas de abedul pegadas por FUERA de los laterales (pasadores de 3 mm dan el sitio), un travesaño delante con la ranura de la lengüeta del ala
  y una placa detrás con las tuercas. El borde de arriba de las placas es el intradós del ala: incidencia y decalaje salen del corte, no de la mano.
- **Montantes**: una placa calada por lado, atornillada a dos orejas que salen de una costilla de cada ala.
Cuentas: `share()` reparte la carga y `loads()` comprueba la cabaña y los montantes, con las fórmulas escritas. Cada ala aguanta sola su parte: los montantes
y los tornillos no llevan nada imprescindible y no hacen falta cables.
Nadie ha cortado ni volado nada de esto. Sólo biblioteca estándar y numpy: corre igual en el navegador.
"""
import math

import numpy as np

from mech3d import aircraft as ac, balsa_geo as geo, balsa_mass, balsa_sheets, balsa_tail, balsa_wing as bw
from mech3d.balsa_wing import ip

R = geo.RULES
UP = "up_"                                                      # delante del id de todo lo del ala de arriba
TAG = " · ala de arriba"                                        # y detrás de su nombre
# Reglas de diseño [D]: se afinan cuando alguien corte de verdad.
B = {
    "uneven": 1.10,                                             # ninguna de las dos alas lleva justo su parte por superficie: 10 % más en las dos cuentas
    "clear": 28.0,                                              # sitio mínimo entre el techo y el ala de arriba: la placa, las tuercas y los dedos
    "gap": (0.6, 1.8),                                          # separación entre alas / cuerda: fuera de aquí no es un biplano normal
    "stagger": 0.55,                                            # decalaje máximo / cuerda: más, y la cabaña ya no pisa el cuerpo
    "span2": (650, 1650),                                       # envergadura del ala de arriba
    "tilt": 3.0,                                                # incidencia máxima de cada ala, en grados: más, y ni la lengüeta ni las tuercas (que van horizontales) asientan
    "bend": {"ply": 18.0, "birch": 35.0}, "E": {"ply": 4000.0, "birch": 8000.0}, "shear": {"ply": 2.5, "birch": 6.0},      # chopo y abedul de 3 mm: rotura prudente a flexión y a cortante, y rigidez (N/mm²)
    "glue_mpa": 0.5, "nylon_mpa": 40.0,                         # cola sobre balsa a cortante; tornillo de nailon a tracción
    "side": 0.25, "roll": 0.20, "strut": 0.25,                  # empuje de lado, reparto torcido y lo que se carga a un montante, en partes de la carga del ala
    "side_foot": (30.0, 55.0), "leg": 12.0, "rail": 14.0, "pin": 3.0, "web": 9.0,
    "ear": 14.0, "ear_h": 12.0, "ear_hole": 6.2, "m3": 3.2, "play": 0.6,
}


# ------------------------------------------------------------------------------------------------------------ ¿es un biplano? ¿sale?
def on(d):
    """Dos alas, la segunda encima. (El parasol lleva el ala grande arriba y una alita abajo; el triplano, tres: todavía no.)"""
    a, c = d.get("wing2") or {}, d.get("wing3") or {}
    return bool(a.get("on")) and not c.get("on") and a.get("role", "upper") == "upper"


def as_wing(d, key, k=1.0):
    """El diseño visto como si sólo tuviera el ala `key` y llevara `k` veces su peso: así lo miden y lo dibujan las funciones de siempre."""
    q = dict(d, wing=d[key], mass=dict(d["mass"], target_g=d["mass"]["target_g"] * k))
    q["wing2"] = dict(d["wing2"], on=False)
    return q


def share(SS):
    """Qué parte del peso se le cuenta a cada ala: su superficie × 1,10. La de arriba, algo adelantada, trabaja un poco más que la de abajo; boca abajo es
    al revés. Con el 10 % en las dos, la suma es 1,10 y no hace falta acertar cuál."""
    A = {k: balsa_mass._area(SS[k]) for k in ("wing", "wing2")}
    return {k: min(1.0, B["uneven"] * v / sum(A.values())) for k, v in A.items()}


def shape(d, SS, F):
    """Códigos de lo que no deja hacerlo por la forma, del ala de arriba y de cómo están puestas las dos. La de abajo ya la ha mirado balsa._shape."""
    why, w, S, L = [], d["wing2"], SS["wing2"], SS["wing"]
    if w.get("shape", "trap") not in R["shapes"]:
        why.append("shape")
    if S.breaks:
        why.append("breaks")
    if not R["dihedral"][0] <= w["dihedral"] <= R["dihedral"][1]:
        why.append("dihedral")
    P = bw.Panel(S, 1.0)
    if abs(P.theta) >= R["sweep_max"]:
        why.append("sweep")
    elif "shape" not in why and not bw.spar_band(P):
        why.append("shape")
    if F is None or not ac.is_v3(d):
        return why + ["stack"]
    low, up, c = bw.seat(L, F), bw.seat(S, F), S.cr
    gap = S.z0 - L.z0
    under = min(float(S.wpoint(1e-6, f, -1)[2]) for f in np.linspace(0.05, 0.95, 15))
    if low["mode"] != "baja" or up["mode"] != "alta" or under - up["top"] < B["clear"] or not B["gap"][0] <= gap / c <= B["gap"][1] or \
            abs(S.x0 + S.cr / 2 - L.x0 - L.cr / 2) > B["stagger"] * c or S.x0 < 40:
        why.append("stack")
    if max(abs(S.incidence), abs(L.incidence)) > B["tilt"]:
        why.append("tilt")
    return why


def size(d, SS, F, b, acro=False):
    """Como balsa_wing.size, con las dos alas. Devuelve las medidas del ala de ABAJO (las que usa el cuerpo) con `upper` = las de arriba, `share` y `loads`."""
    k = share(SS)
    z = bw.size(as_wing(d, "wing", k["wing"]), SS["wing"], F, b, acro)
    u = bw.size(as_wing(d, "wing2", k["wing2"]), SS["wing2"], F, b, acro)
    z.update(upper=u, share=k)
    if not B["span2"][0] <= d["wing2"]["span"] <= B["span2"][1]:
        z["bad"] = z["bad"] or ("span", d["wing2"]["span"])
    if z["bad"] is None and u["bad"] is not None:
        z["bad"] = u["bad"]
    if z["bad"] is None:
        z["loads"] = loads(d, SS, F, b, u)
        if z["loads"]["bad"]:
            z["bad"] = z["loads"]["bad"]
    return z


def loads(d, SS, F, b, u):
    """Cabaña y montantes, en rotura (n·1,5). Todo en N y mm. Devuelve cada esfuerzo y cuántas capas de 3 mm hacen falta.

    Lu = k·W·g·n·1,5                      lo que tira hacia arriba el ala de arriba; actúa al 25 % de la cuerda
    Rt = Lu·(xb − 0,25c)/(xb − xt)        lengüeta de delante, en la ranura del travesaño        Rb = Lu − Rt   los dos tornillos de detrás
    travesaño   M = Rt·a/4, S = t·h²/6 (de canto, h = 20)      placa de detrás   M = Rb/2·(yi − yb), S = (20 − 5,6)·t²/6 (tumbada)
    placa de lado   T = Lu/2 + vuelco (0,20·Lu a un cuarto de envergadura, entre las dos placas); empuje de lado H = 0,25·Lu: M = H/2·h/2 en las patas
    ranuras de la placa de lado   Rt/2 ÷ (2·lip·t) delante y Rb/2 ÷ (2·3·t) detrás: que la lengüeta no arranque la madera que tiene encima
    pegada al lateral   T / (pie × largo)        pandeo de una pata boca abajo   π²·E·I/h², con 0,5·Lu entre 3 patas por lado
    montante   P = 0,25·(Lu/2)/2 en cada oreja: desgarro 2·(e − r)·t; pandeo de una pata de 12 × 3"""
    S, L = SS["wing2"], SS["wing"]
    t, c = geo.t_nom(b, 3), S.cr
    Lu = u["W"] * R["g"] * u["n"] * R["load_safe"]              # u["W"] ya es su parte del peso (k·W)
    yi, top = u["yc"], u["top"]
    under = min(float(S.wpoint(1e-6, f, -1)[2]) for f in np.linspace(0.05, 0.95, 15))
    h = under - top                                             # aire entre el techo y el ala
    xb = 0.82 * c + 6.0
    Rt = Lu * (xb - 0.25 * c) / xb
    Rb = Lu - Rt
    o = {"Lu": Lu, "Rt": Rt, "Rb": Rb, "h": h}
    mb, ms = B["bend"]["birch"], B["shear"]["birch"]
    front = lambda v: Rt * 2 * yi / 4 / (t * v ** 2 / 6)
    o["band"] = next((v for v in (20.0, 24.0, 28.0) if front(v) <= 0.7 * mb), 28.0)                         # alto de la banda del travesaño
    o["front"] = front(o["band"])
    hook = lambda v: max(1.5 * Rt / 2 / (v * t) / ms, Rt * (2 * t + 0.3) / 8 / (t * v ** 2 / 6) / mb)       # el puente por encima de la lengüeta: parte de lo que aguanta, a cortante o a flexión
    o["bridge"] = next((v for v in (4.0, 5.0, 6.0, 7.0, 8.0) if hook(v) <= 0.7), 8.0)
    o["hook"] = hook(o["bridge"])
    plate = lambda n: Rb / 2 * (yi - yi / 2) / ((20.0 - 5.6) * (n * t) ** 2 / 6)
    o["plate_n"] = next((n for n in (1, 2) if plate(n) <= mb), 3)
    o["plate"] = plate(o["plate_n"])
    o["bolt"] = Rb / 2 / 7.0                                    # M4: 7 mm² en el fondo de la rosca
    T = Lu / 2 + B["roll"] * Lu * (d["wing2"]["span"] / 4) / (2 * yi)
    legs = max(2, math.ceil(0.5 * c / 40)) + 1
    H = B["side"] * Lu
    bend = lambda n: H / 2 * h / 2 / (legs * B["leg"] * (n * t) ** 2 / 6)
    buck = lambda mat, n: math.pi ** 2 * B["E"][mat] * B["leg"] * (n * t) ** 3 / 12 / h ** 2 / (T / 3)
    wood = (("ply", 1), ("birch", 1), ("birch", 2))             # de lo más ligero a lo más fuerte
    tear = lambda mat, n, v: Rt / 2 / (2 * v * n * t) / B["shear"][mat]                                    # parte de lo que aguanta la madera que queda encima de la ranura del travesaño
    fits = lambda mat, n: (bend(n) <= B["bend"][mat] and buck(mat, n) >= 1.5 and T / (legs * B["leg"] * n * t) <= B["bend"][mat] / 3
                           and tear(mat, n, 6.0) <= 1 and Rb / 2 / (2 * 3.0 * n * t) <= B["shear"][mat])
    mat, n = next((q for q in wood if fits(*q)), wood[-1])
    o["lip"] = next((v for v in (4.0, 5.0, 6.0) if tear(mat, n, v) <= 0.75), 6.0)
    o["tear"] = tear(mat, n, o["lip"])
    o.update(side_mat=mat, side_n=n, T=T, side=bend(n), buckle=buck(mat, n), glue=T / (B["side_foot"][0] * 0.55 * c), legs=legs)
    P = B["strut"] * Lu / 4
    gap = S.z0 - L.z0
    long = lambda mat, n: math.pi ** 2 * B["E"][mat] * 12 * (n * t) ** 3 / 12 / gap ** 2 / P
    m2, n2 = next((q for q in wood if long(*q) >= 1.5), wood[-1])
    o.update(P=P, ear=P / (2 * (B["ear_h"] - B["ear_hole"] - B["m3"] / 2) * t), strut_mat=m2, strut_n=n2, strut_buckle=long(m2, n2))
    fail = (o["front"] > mb or o["hook"] > 1 or o["plate"] > mb or o["bolt"] > B["nylon_mpa"] or not fits(mat, n)
            or o["glue"] > B["glue_mpa"] or o["ear"] > B["shear"]["ply"] or o["strut_buckle"] < 1.5)
    o["bad"] = ("cabane", round(max(o["front"], o["plate"], o["side"]), 1)) if fail else None
    return {q: (round(v, 3) if isinstance(v, float) else v) for q, v in o.items()}


# ------------------------------------------------------------------------------------------------------------ polígonos calados
def fillet(P, r):
    """Esquinas redondeadas con radio r (o lo que quepa)."""
    P, out = geo.arr(P), []
    n = len(P)
    for i in range(n):
        a, p, c = P[i - 1], P[i], P[(i + 1) % n]
        u, v = (a - p) / max(np.hypot(*(a - p)), 1e-9), (c - p) / max(np.hypot(*(c - p)), 1e-9)
        th = math.acos(min(max(float(u @ v), -1.0), 1.0)) / 2
        if th < 0.05 or th > 1.5:
            out.append(p)
            continue
        k = min(r / math.tan(th), 0.45 * np.hypot(*(a - p)), 0.45 * np.hypot(*(c - p)))
        q = k * math.tan(th)
        m = (u + v) / np.hypot(*(u + v))
        o = p + m * q / math.sin(th)
        s, e = p + u * k - o, p + v * k - o
        a0, a1 = math.atan2(s[1], s[0]), math.atan2(e[1], e[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [o + q * np.array([math.cos(a0 + da * f), math.sin(a0 + da * f)]) for f in np.linspace(0, 1, 7)]
    return np.array(out)


def inset(P, W):
    """Polígono convexo con cada lado i metido W[i] mm hacia dentro. None si no queda nada."""
    P = geo.arr(P)
    if geo.area(P) < 0:
        P, W = P[::-1], [W[(len(P) - 2 - i) % len(P)] for i in range(len(P))]
    n, L = len(P), []
    for i in range(n):
        d = P[(i + 1) % n] - P[i]
        m = np.array([-d[1], d[0]]) / max(np.hypot(*d), 1e-9)
        L.append((m, float(m @ P[i]) + W[i]))
    Q = [np.linalg.solve(np.array([L[i - 1][0], L[i][0]]), [L[i - 1][1], L[i][1]]) for i in range(n)]
    Q = np.array(Q)
    ok = all(float(m @ q) >= c - 1e-6 for m, c in L for q in Q)
    return Q if ok and geo.area(Q) > 0 else None


def truss(BL, BR, TR, TL, n, w, r=2.5, least=7.0):
    """Ventanas triangulares de un cuadrilátero, en zigzag (n triángulos, n − 1 diagonales de ancho w)."""
    q = [np.asarray(k, float) for k in (BL, BR, TR, TL)]
    at = lambda i: 0.0 if i <= 1 else 1.0 if i >= n else (i - 0.5) / n
    V = [(q[0] + (q[1] - q[0]) * at(i)) if i % 2 == 0 else (q[3] + (q[2] - q[3]) * at(i)) for i in range(n + 2)]
    out = []
    for i in range(n):
        T = np.array(V[i:i + 3])
        W = [w / 2 if i + k > 0 and i + k < n else 0.0 for k in range(2)] + [0.0]       # lados V(i)-V(i+1) y V(i+1)-V(i+2): diagonales, menos la primera y la última
        T = inset(T, W)
        if T is None:
            continue
        L = np.hypot(*(np.roll(T, -1, 0) - T).T)
        if 2 * abs(geo.area(T)) / L.max() < least:              # alto más corto
            continue
        out.append(fillet(T, r))
    return out


# ------------------------------------------------------------------------------------------------------------ las dos alas
def rename(parts, sticks, joints):
    """Lo del ala de arriba, con su propio id y su nombre. Se hace nada más construirla, antes de numerar."""
    ids = {p.id for p in [*parts, *sticks]}
    new = lambda i: UP + i if i in ids else i

    def jid(s):
        return "+".join(UP + q if q.split(".")[0] in ids else q for q in s.split("+"))
    for p in [*parts, *sticks]:
        p.id = UP + p.id
        p.name += TAG
        if hasattr(p, "name_mirror"):
            p.name_mirror += TAG
        for f in getattr(p, "feats", ()):
            f.joint, f.mate = jid(f.joint) if f.joint else f.joint, new(f.mate)
    for j in joints:
        j["id"] = jid(j["id"])
        for k in "ab":
            j[k] = dict(j[k], part=new(j[k]["part"]))


class Bi:
    """Todo lo que lleva un biplano además de sus dos alas, su cuerpo y su cola."""
    windows = True                                              # ¿ventanas en las placas de la cabaña? (balsa_cabana: no, si por ellas pasa el tubo de otra ala)

    def __init__(self, d, b, SS, F, ctx):
        self.d, self.b, self.SS, self.F, self.ctx = d, b, SS, F, ctx
        self.z, self.u = ctx["size"], ctx["size"]["upper"]
        self.t, self.tp = geo.t_real(b, "birch", 3), geo.t_real(b, "ply", 3)
        q = self.z["loads"]
        self.ms, self.mt = q["side_mat"], q["strut_mat"]        # madera de las placas de la cabaña y de los montantes
        self.ts, self.tt = geo.t_real(b, self.ms, 3), geo.t_real(b, self.mt, 3)
        self.parts, self.J = [], []

    def part(self, *a, **k):
        k.setdefault("grain", "free")
        p = geo.BPart(a[0], a[1], "strut", a[2], 3, self.b, a[3] if len(a) > 3 else None, **k)
        self.parts.append(p)
        return p

    # ---------------------------------------------------------------------------------------------- dónde van los montantes
    def station(self, no_=()):
        """Y de la cara donde se apoya el montante: la del diseño, corrida lo justo para no caer junto a otra costilla fija de ninguna de las dos alas.
        no_ = sitios ya probados que no valen."""
        s = self.d.get("struts") or {}
        if not s.get("on"):
            return None
        y0 = float((s.get("y") or [0.65])[0]) * min(self.SS[k].L for k in ("wing", "wing2"))
        no = []
        for k, z in (("wing", self.z), ("wing2", self.u)):
            w, P = self.d[k], z["panel"]
            no += [z["yc"] + 3, z["reach"] * P.cos, P.Le * P.cos]
            a = w.get("ailerons") or {}
            if a.get("on"):
                no += [a["start"] * self.SS[k].L - 2, a["end"] * self.SS[k].L + 4]
        lo, hi = max(z["reach"] for z in (self.z, self.u)) + 25, min(z["panel"].Le * z["panel"].cos for z in (self.z, self.u)) - 25
        g = [y for y in np.arange(lo, hi, 0.5) if min(abs(y - q) for q in no) >= 19 and all(abs(y - q) >= 12 for q in no_)]
        return float(min(g, key=lambda y: (round(abs(y - y0), 1), y))) if g else None

    def wing(self, key, sg):
        """Un ala, con una costilla justo donde se atornilla el montante. sg = cara por la que salen las orejas (+1 arriba, −1 abajo).
        La oreja va por la cara de fuera de la costilla o, si ahí está el marco del servo, por la de dentro: en las dos alas quedan en el mismo plano."""
        z = self.z if key == "wing" else self.u
        d, S = as_wing(self.d, key, self.z["share"][key]), dict(self.SS, wing=self.SS[key])
        P, tries = z["panel"], [None]
        rib_t = geo.t_real(self.b, "balsa", z["rib_size"])
        if self.y is not None:
            th = self.y / P.cos
            n = ip(P.faces(th)[0 if sg > 0 else 1], P.x_at(th, 0.45)) + sg * B["ear_hole"]
            sc = (self.y + float(n) * P.sin) / P.cos            # estación de la cara que toca el montante
            two = [("out", sc - self.tp, sc), ("in", sc + rib_t, sc)]
            tries = [(*q, False) for q in two] + [(*q, True) for q in two]       # si por las dos caras cae el servo, otra vez, con el servo en otro hueco
        bad = lambda: sum(w["lvl"] != "info" for w in self.ctx["warns"])
        self.clash = False
        for q in tries:
            warns, buy = list(self.ctx["warns"]), list(self.ctx["buy"])
            ctx = dict(self.ctx, size=z, stations=(q[1],) if q else (), lug=q[:2] if q and q[3] else None)
            res = bw.build(d, self.b, S, self.F, ctx)
            I = res[3]
            if q is None:
                break
            i = int(np.argmin([abs(s - q[1]) for s in I["stations"]]))
            sv = (I.get("servo") or {}).get("ribs") or (-9, -9)
            free = (q[0], i) not in (("out", sv[0]), ("in", sv[1])) and not (q[3] and bad() > sum(w["lvl"] != "info" for w in warns))
            if free or q is tries[-1]:
                self.clash = not free
                I["strut"] = {"i": i, "sc": q[2], "side": q[0], "sg": sg}
                break
            self.ctx["warns"][:], self.ctx["buy"][:] = warns, buy        # otra vez, por la otra cara: que no se repita nada
        return res

    def wings(self, m):
        past, keep = [], (list(self.ctx["warns"]), list(self.ctx["buy"]))
        while True:                                             # si el servo de un ala no deja sitio a la oreja, el montante se corre
            self.y = self.station(past)
            lo = self.wing("wing", 1)
            up = None if self.clash else self.wing("wing2", -1)
            if not self.clash:
                break
            past = [*past, self.y] if len(past) < 8 else list(np.arange(0, 2000, 10.0))      # (y si no hay manera, sin montantes)
            self.ctx["warns"][:], self.ctx["buy"][:] = keep
        if self.y is None and (self.d.get("struts") or {}).get("on"):
            self.ctx["warn"]("info", "En balsa va sin montantes: no hay sitio para ellos en las alas. Según las cuentas no hacen falta: cada ala lleva sola su carga.")
        seen, buy = set(), []
        for q in self.ctx["buy"]:                               # la cinta y la fibra las piden las dos alas
            if q.get("text") not in seen:
                seen.add(q.get("text"))
                buy.append(q)
        self.ctx["buy"][:] = buy
        rename(*up[:3])
        self.wi, self.wu = m.add("wing", lo), m.add("wing2", up)
        self.by = {p.id: p for p in m.parts}
        if self.y is not None:
            self.lug(self.wi, "", "abajo")
            self.lug(self.wu, UP, "arriba")
            keep = (len(self.parts), len(self.J), len(self.ctx["buy"]))
            if not self.strut():                                # no cabe en la máquina: más estrecho, de oreja a oreja
                del self.parts[keep[0]:], self.J[keep[1]:], self.ctx["buy"][keep[2]:]
                self.strut(narrow=True)

    # ---------------------------------------------------------------------------------------------- orejas
    def lug(self, I, pre, where):
        """Refuerzo de contrachapado pegado a la costilla, entre la tapa del larguero y la chapa de atrás, con dos orejas que asoman por la cara del ala."""
        q, P = I["strut"], I["panel"]
        r, sc, sg = I["ribs"][q["i"]], q["sc"], q["sg"]
        sm = sc - self.tp / 2
        U, L = P.faces(sm)[:2]
        xs = float(P.x_spar(sm))
        cap = [f for f in r.feats if f.id == "cap_top"]
        x0 = max(xs + self.tp / 2 + 0.15, *(float(f.pts[:, 0].max()) + r.x0 + 0.2 for f in cap)) + 0.1 if cap else xs + self.tp / 2 + 0.3
        x1 = r.x0 + float((r.final if r.final is not None else r.out)[:, 0].max()) - R["te_skin"] - 1.0
        A, C = (L, U) if sg < 0 else (U, L)                     # cara de las orejas, y la otra
        a, c = (lambda x: float(ip(A, x))), (lambda x: float(ip(C, x)) + sg * 1.0)       # por la otra cara, a 1 mm del borde
        e, eh, hh = B["ear"], B["ear_h"], B["ear_hole"]
        xe = [x0 + e / 2 + 0.6, x1 - e / 2 - 0.6]
        if xe[1] - xe[0] < e + 4:
            xe = [(x0 + x1) / 2]
        g = np.unique(np.r_[np.linspace(x0, x1, 14)])
        ring = self._ears(g, xe, a, e, eh, sg)
        far = [(x, c(x)) for x in g]
        O = np.array([(x - x0, n) for x, n in ring + far[::-1]])
        p = self.part(pre + "strut_lug", f"Oreja del montante · ala de {where}", "ply", geo.ccw(geo.tidy(O)), qty=2, mirror=True,
                      where=f"Ala de {where}, pegada a la costilla del montante, detrás del larguero.",
                      how="Pégala con epoxi a la costilla, a ras de sus bordes y contra la tapa del larguero, antes de forrar. Las dos orejas asoman por " + ("abajo." if sg < 0 else "arriba."))
        p.x0 = x0
        H = [geo.circle(x - x0, a(x) + sg * hh, B["m3"] / 2) for x in xe]
        for h in H:
            p.hole(h)
        for h in r.holes:                                       # el cable del servo pasa por los dos
            lo, hi = h.min(0) + (r.x0 - x0, 0), h.max(0) + (r.x0 - x0, 0)
            if lo[0] > 1.5 and hi[0] < x1 - x0 - 1.5 and hi[0] - lo[0] <= 12 and not any(f.id.startswith("rod") and abs(f.pts[:, 0].mean() - h[:, 0].mean()) < 0.1 for f in r.feats):
                p.hole(h + (r.x0 - x0, 0))
        M = P.rib_frame(sc, x0, 0.0, I["dz"])
        p.put(M)
        Z = np.array([(x - x0, a(x)) for x in g] + [(x - x0, n) for x, n in far[::-1]])       # donde se pega: sin las orejas, que asoman
        self.J.append(geo.joint(p, p.feat("rib", "face", Z), r, r.feat("strut_lug", "face", Z + (x0 - r.x0, 0)), "face", "epoxi"))
        hi, lw = max(a(x0), c(x0)), min(a(x0), c(x0))           # se graba en la costilla: la raya de su borde de delante y, al lado, su número
        r.mark([(x0 - r.x0, lw + 1.5), (x0 - r.x0, hi - 2.5)])
        k = np.array([3.4, 2.4])                                # media caja del número (hasta 3 cifras), con 1 mm de aire: que no caiga en un agujero ni en otra raya
        cut = [q for q in (*r.holes, *(m for m, _ in r.marks[:-1]))]
        for x in np.arange(x0 + 5.0, x1 - 4.0, 1.0):
            q = np.array([x - r.x0, (a(x) + c(x)) / 2])
            if abs(a(x) - c(x)) >= 8 and all((h.max(0) < q - k).any() or (h.min(0) > q + k).any() for h in cut):
                r.notes.append((tuple(q), p))
                break
        self.ears = getattr(self, "ears", {})
        top = geo.at(M, [[x + q - x0, a(x + q) + sg * h, 0.0] for x in xe for q in (-e / 2, 0, e / 2) for h in (0.0, eh)])[:, 1].max()       # hasta dónde sale la cara donde apoya el montante
        self.ears[pre] = {"y": float(top), "part": p, "at": [geo.at(M, [[x - x0, a(x) + sg * hh, 0.0]])[0] for x in xe], "x": (x0, x1), "sg": sg}
        web = self.by.get(pre + "web")
        if web is not None:                                     # el corte del alma, si va partida, lejos de aquí: ahí va un tapajuntas
            th = math.cos(math.radians(P.theta))
            v = web.out[:, 1]
            if sm / th < web.out[:, 0].max() - 3:               # (en un ala fina que se estrecha, el alma acaba antes de llegar al montante)
                web.mark([(sm / th, float(np.median(v)) - 2), (sm / th, float(np.median(v)) + 2)])

    @staticmethod
    def _ears(g, xe, a, e, eh, sg):
        """Borde con las orejas, de delante a atrás."""
        out, todo = [], sorted(xe)
        x = list(g)
        for k in todo:
            l, r = k - e / 2, k + e / 2
            out += [(q, a(q)) for q in x if q < l - 0.4]
            y = a(k)
            out += [(l, a(l)), (l, y + sg * (eh - 3)), (l + 3, y + sg * eh), (r - 3, y + sg * eh), (r, y + sg * (eh - 3)), (r, a(r))]
            x = [q for q in x if q > r + 0.4]
        return out + [(q, a(q)) for q in x]

    # ---------------------------------------------------------------------------------------------- montante entre alas
    def strut(self, narrow=False):
        """El montante. Devuelve si cabe en la máquina (se dibuja girado, si así cabe)."""
        lo, up = self.ears[""], self.ears[UP]
        n, tb = self.z["loads"]["strut_n"], self.tt
        y0 = max(lo["y"], up["y"]) + 0.05                       # con diedro las orejas van inclinadas: el montante apoya en la que más sale
        gap = max(y0 - float(k[1]) for q in (lo, up) for k in q["at"])
        kind = (self.d.get("struts") or {}).get("kind", "N")
        S, L = self.SS["wing2"], self.SS["wing"]
        zt = lambda x: self.wu["face"](x, self.y + 1.5, False) - B["play"]
        zb = lambda x: self.wi["face"](x, self.y + 1.5, True) + B["play"]
        fr = 0.16
        Pu, Pl = self.wu["panel"], self.wi["panel"]
        a1, c1 = Pu.x_at(self.y, fr), up["x"][1] + 4
        a0, c0 = Pl.x_at(self.y, fr), lo["x"][1] + 4
        if narrow:
            a1, a0 = float(up["at"][0][0]) - B["ear"] / 2 - 2, float(lo["at"][0][0]) - B["ear"] / 2 - 2
        lean = (a1 - a0) / max(float(zt(a1)) - float(zb(a0)), 1.0) * (B["ear_h"] + 5.0)      # con decalaje el montante va inclinado: el pie se alarga para que no se quede sin madera junto al tornillo de atrás
        c0, c1 = c0 + min(max(-lean, 0.0), 14.0), c1 + min(max(lean, 0.0), 14.0)
        gb, gt = np.linspace(a0, c0, 16), np.linspace(a1, c1, 16)
        bot, top = np.c_[gb, zb(gb)], np.c_[gt, zt(gt)]
        rail = B["ear_h"] + 5.0
        Q = [np.array([a0, float(zb(a0))]), np.array([c0, float(zb(c0))]), np.array([c1, float(zt(c1))]), np.array([a1, float(zt(a1))])]
        side = []
        if kind == "I":                                         # estrecho en medio
            k = np.linspace(0, 1, 13)[1:-1]
            m = 0.17 * np.sin(np.pi * k) ** 0.8
            Lm, Rm = Q[0] + (Q[3] - Q[0]) * k[:, None], Q[1] + (Q[2] - Q[1]) * k[:, None]
            side = [Rm + (Lm - Rm) * m[:, None], (Lm + (Rm - Lm) * m[:, None])]
        out = np.vstack([bot, *([side[0]] if side else []), top[::-1], *([side[1][::-1]] if side else [])])
        wide = min(c0 - a0, c1 - a1)
        leg = max(11.0, 0.075 * S.cr)
        hi, lw = (min(float(zt(x)) for x in gt) - rail), (max(float(zb(x)) for x in gb) + rail)
        on = lambda p, q, z: p + (q - p) * (z - p[1]) / (q[1] - p[1])
        W = []
        if hi - lw > 14 and wide > 2 * leg + 10:
            l0, l1, r0, r1 = on(Q[0], Q[3], lw), on(Q[0], Q[3], hi), on(Q[1], Q[2], lw), on(Q[1], Q[2], hi)
            if kind == "I":
                f = lambda p, q, k: p + (q - p) * k
                k = np.linspace(0, 1, 9)
                m = 0.17 * np.sin(np.pi * (0.16 + 0.68 * k)) ** 0.8
                LL = l0 + (l1 - l0) * k[:, None]
                RR = r0 + (r1 - r0) * k[:, None]
                w = np.hypot(*(RR - LL).T)
                mg = m + leg / w
                A_, C_ = LL + (RR - LL) * mg[:, None], RR + (LL - RR) * mg[:, None]
                if (C_[:, 0] - A_[:, 0]).min() > 8:
                    W = [fillet(np.vstack([A_, C_[::-1]])[::-1], 4.0)]
            else:
                s = lambda p, k: p + np.array([k, 0])
                lean = math.hypot(1, (Q[3][0] - Q[0][0]) / (Q[3][1] - Q[0][1]))
                W = truss(s(l0, leg * lean), s(r0, -leg * lean), s(r1, -leg * lean), s(l1, leg * lean), 2 if hi - lw < 2.2 * wide else 4, B["web"] + 1, 4.0)
        lo_, x0 = out.min(0), float(out[:, 0].min())
        P = geo.ccw(geo.tidy(out - (x0, 0)))
        p = self.part("strut", "Montante", self.mt, P, qty=2 * n, mirror=True, where="Entre las dos alas, uno por lado.",
                      how="Se atornilla a las cuatro orejas con tornillos de nailon de 3 mm. Se quita para guardar el avión." + (" Pega dos placas, una sobre otra." if n > 1 else ""))
        for h in W:
            p.hole(h - (x0, 0))
        for q in (lo, up):
            for k in q["at"]:
                p.hole(geo.circle(float(k[0]) - x0, float(k[2]), B["m3"] / 2))
        for k in range(n):
            p.put(geo.frame((x0, y0 + tb * (k + 1), 0), (1, 0, 0), (0, 0, 1)))
        for pre, q in (("abajo", lo), ("arriba", up)):
            X = [float(k[0]) for k in q["at"]]
            Z = [float(k[2]) for k in q["at"]]
            e = B["ear"] / 2 - 1
            quad = lambda q: np.array([(q[0][0] - e, q[0][1] - 4), (q[-1][0] + e, q[-1][1] - 4), (q[-1][0] + e, q[-1][1] + 4), (q[0][0] - e, q[0][1] + 4)])      # de una oreja a la otra, siguiendo la cara del ala
            pts = quad(list(zip(X, Z))) - (x0, 0)
            f = q["part"]
            xs = np.array([h.mean(0) for h in f.holes[:len(X)]])
            own = quad(xs)
            self.J.append(geo.joint(p, p.feat("lug_" + pre, "face", pts), f, f.feat("strut", "face", own), "face", "seco"))
        k = 2 * (len(lo["at"]) + len(up["at"]))
        self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": k, "text": f"{k} tornillos de nailon M3 de {12 if n == 1 else 16} mm con tuerca para los montantes"})
        self.strut_x = {"lo": (a0, c0), "up": (a1, c1), "y": y0, "gap": gap}
        return self.lay(p)

    def lay(self, p):
        """Gira el dibujo de una pieza de contrachapado que derecha no cabe en la máquina (el montante de un biplano con mucho decalaje va en diagonal). En el avión queda igual."""
        U = [balsa_sheets.longest(dict(self.b, ply=q), p.mat) for q in ((self.b["ply"], self.b["ply"][::-1]) if self.b.get("bed") else (self.b["ply"],))]
        fits = lambda P: any(w <= u + 1e-6 and h <= v + 1e-6 for s in (np.ptp(P, axis=0),) for w, h in (s, s[::-1]) for u, v in U)
        if fits(p.out):
            return True
        for a in sorted(range(-85, 90, 5), key=abs):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            Q = np.array([[c, s], [-s, c]])                     # por la derecha: P·Q gira P un ángulo a
            if not fits(p.out @ Q):
                continue
            for k in range(len(p.holes)):
                p.holes[k] = p.holes[k] @ Q
            p.out = p.out @ Q
            for f in p.feats:
                f.pts = f.pts @ Q
            T = np.eye(4)
            T[:2, :2] = Q
            M = [m for q, m in p.place if q != "L"]
            p.place, p.frames = [], []
            for m in M:
                p.put(m @ T)
            return True
        return False

    # ---------------------------------------------------------------------------------------------- cabaña
    def cabane(self, m, bi, final=True):
        """Las dos placas, el travesaño de delante y la placa de las tuercas. bi = info del cuerpo; con final, taladra los laterales."""
        H, S, t, b = bi["_hull"], self.SS["wing2"], self.t, self.b
        Wu, side = self.wu, bi["_side"]
        n = self.z["loads"]["side_n"]
        tg, bolt = Wu["tongue"], (Wu["bolts"] or [None])[0]
        xle = Wu["x_le"]
        xb = bolt["X"] if bolt else xle + 0.78 * S.cr
        # --- placa de lado: plana, en el plano que mejor sigue al lateral
        best = None                                             # el pie, lo más largo que se pueda donde el lateral va casi recto: así la placa pega en toda su cara
        for x0 in np.arange(max(xle + 8.0, bi["X0"] + 25.0), xle + 0.4 * S.cr, 4.0):
            for x1 in np.arange(min(xb + 14.0, bi["x_h"] - 20.0), xle + 0.55 * S.cr, -4.0):
                g = np.linspace(x0, x1, 40)
                k, a = np.polyfit(g, H.half(g), 1)
                a += float((H.half(g) - (a + k * g)).max())     # por fuera del lateral en todo el largo
                gap = float((a + k * g - H.half(g)).max())
                q = (-max(gap, 0.6), x1 - x0)
                if best is None or q > best[0]:
                    best = (q, x0, x1, k, a, gap)
        _, x0, x1, k, a, gap = best
        g = np.linspace(x0, x1, 60)
        ph = math.atan(k)
        c, tan = math.cos(ph), math.tan(ph)
        Yi = lambda x: a + k * np.asarray(x, float)              # cara de dentro de la placa
        ts = self.ts
        T = n * ts
        loc = lambda x: (np.asarray(x, float) - xle) / c         # X → u de la placa
        sad = lambda x: Wu["face"](x, float(Yi(x)) + T / 2, False) - 0.3
        sad = np.vectorize(sad)
        # travesaño: su banda queda por debajo de la nariz del ala
        zt, h = float(tg["z"]), float(tg["h"])
        near = float(min(sad(np.linspace(xle + 1.5, xle + 14.0, 8))))
        zf = min(near + 4.0, zt - h / 2 - 3.0)                  # borde de arriba de la banda y de la nariz de la placa
        zf = near if abs(zf - near) < 1.0 else zf
        ld = self.z["loads"]
        hb, br = ld["band"], ld["bridge"]
        # detrás: la placa de las tuercas
        np_ = self.z["loads"]["plate_n"]
        q = np.linspace(xb - 10, xb + 10, 9)
        zp = min(float(Wu["face"](q, 0.0, False).min()), float(Wu["face"](q, float(Yi(xb)), False).min())) - R["gap_plate"] - np_ * t
        zp = min(zp, float(sad(np.linspace(xb - 7, xb + 7, 5)).min()) - 3.0 - np_ * t)
        foot = min(max(0.42 * float(H.top(xb) - H.bot(xb)), B["side_foot"][0]), B["side_foot"][1])
        low = lambda x: max(float(H.top(x)) - foot, float(self.wi["face"](min(max(x, self.wi["x_le"]), self.wi["x_te"]), float(Yi(x)) + T / 2, True)) + 8.0 if x > self.wi["x_le"] - 10 else -1e9)
        z0, z1 = (min(low(x) for x in np.linspace(p_, r_, 9)) for p_, r_ in ((x0, x0 + 1), (x1 - 1, x1)))
        z0 = max(z0, max(low(x) for x in g) if self.wi["x_le"] < x1 else z0)
        z1 = max(z1, z0)
        deck = float(max(H.top(g)))
        xt = xb + 13.0
        s = np.linspace(xle + 1.5, xt, 36)
        nose = [(xle - 0.4, float(sad(xle + 1.5))), (xle - 0.4, zf)] if abs(float(sad(xle + 1.5)) - zf) > 0.3 else []
        ring = [(x0 + 6, z0), (x1 - 6, z1), (x1, z1 + 6), (x1, deck + 2.0), (xt, zp - 8.0), (xt, float(sad(xt)))]
        ring += [(x, float(sad(x))) for x in s[::-1][1:]] + nose + [(xle - 9.0, zf), (xle - 9.0, zf - hb - 3.0), (x0, deck + 4.0), (x0, z0 + 6)]
        P = np.array([(loc(x), z) for x, z in ring])
        sp = self.part("cabane", "Placa de la cabaña", self.ms, geo.ccw(geo.tidy(P)), qty=2 * n, mirror=True, where="Una a cada lado, pegada por fuera del cuerpo: sujeta el ala de arriba.",
                       how="Los pasadores de 3 mm dicen dónde va. Su borde de arriba copia el ala: así queda a su ángulo sin medir nada." + (" Son dos capas pegadas." if n > 1 else ""))
        O = lambda j: (xle, a + k * xle + (j + 1) * ts / c, 0.0)
        for j in range(n):
            sp.put(geo.frame(O(j), (c, math.sin(ph), 0), (0, 0, 1)))
        self.side, self.phi, self.Yi = sp, ph, Yi
        # ventanas
        hi = lambda x: min(float(sad(np.linspace(xle + 2, xt, 20)).min()) - B["rail"] + 2, zp - 4.0)
        lo = deck + 7.0
        zh = hi(0)
        if zh - lo > 13 and self.windows:
            f = lambda p, q, z: p[0] + (q[0] - p[0]) * (z - p[1]) / (q[1] - p[1])
            A0, A1 = (x0, deck + 4.0), (xle - 9.0, zf - hb - 3.0)
            C0, C1 = (x1, deck + 4.0), (xt, zp - 8.0)
            L = [f(A0, A1, z) + B["leg"] for z in (lo, zh)]
            L = [L[0], max(L[1], xle + 8.0)]                     # sin tocar la ranura del travesaño
            Q = [f(C0, C1, z) - B["leg"] for z in (lo, zh)]
            wide = min(Q[0] - L[0], Q[1] - L[1])
            tri = max(2, int(round(wide / max(zh - lo, 22.0) + 0.6)))
            for w in truss((loc(L[0]), lo), (loc(Q[0]), lo), (loc(Q[1]), zh), (loc(L[1]), zh), tri, B["web"], 3.0):
                sp.hole(w)
        # --- travesaño de delante
        xf = xle - 1.0 - t
        yi = float(min(Yi(xf), Yi(xf + t))) - 0.05
        yo = float(Yi(xf + t / 2)) + T / c
        zu, wc = zt + h / 2 + 0.2 + br, min(self.tp + 10.0, yi - 6)
        zl = zf - hb
        tl = R["tab_len"]
        tc = zf - ld["lip"] - tl / 2
        half = [(yi, zl), (yi, tc - tl / 2), (yo, tc - tl / 2), (yo, tc + tl / 2), (yi, tc + tl / 2), (yi, zf), (wc + 3, zf), (wc, min(zf + 3, zu)), (wc, zu - 3), (wc - 3, zu)]
        fp = self.part("cabane_front", "Travesaño de la cabaña", "birch", np.array(half + [(-y, z) for y, z in half[::-1]]), where="Entre las dos placas de la cabaña, delante del ala de arriba.",
                       how="La lengüeta del ala de arriba entra en su ranura. Pégalo con epoxi.")
        w = 2 * self.tp + 0.3
        ranura = geo.rect(-w / 2, zt - h / 2 - 0.2, w / 2, zt + h / 2 + 0.2)
        fp.hole(ranura)
        fp.put(geo.frame((xf, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
        sw = geo.slot_w(b, self.ms, t, math.degrees(ph))
        u = float(loc(xf + t / 2)) + 0.0
        for nm, ft, Q in (("front", fp.feat("tab_1", "tab", geo.rect(yi, tc - tl / 2, yo, tc + tl / 2), tl, yo - yi),
                           geo.rect(u - sw / 2, tc - tl / 2 - R["tab_play"] / 2, u + sw / 2, tc + tl / 2 + R["tab_play"] / 2)),):
            Q = Q + (self._shift(xf + t / 2, T), 0)
            sp.hole(Q)
            self.J.append(geo.joint(fp, ft, sp, sp.feat(nm, "slot", Q, sw, ts), "tab", "epoxi", math.degrees(ph)))
        r0 = tg["part"]
        self.J.append(geo.joint(r0, r0.get(tg["feat"]), fp, fp.feat("tongue", "slot", ranura, w, t), "tab", "seco"))
        # --- placa de las tuercas
        yb = abs(float(bolt["Y"])) if bolt else float(Yi(xb)) / 2
        y = lambda x: float(Yi(x)) - 0.05
        yo = float(Yi(xb)) + T / c
        E = [(-10, y(xb - 10)), (-6, y(xb - 6)), (-6, yo), (6, yo), (6, y(xb + 6)), (10, y(xb + 10))]
        rp = self.part("cabane_plate", "Placa de las tuercas de la cabaña", "birch", geo.ccw(E + [(x, -v) for x, v in E[::-1]]), qty=np_, holes=[geo.circle(0, q_ * yb, 2.8) for q_ in (1, -1)],
                       where="Entre las dos placas de la cabaña, detrás, debajo del ala de arriba.",
                       how="Clava las dos tuercas de garra por debajo y pégala con epoxi." + (f" Pega {np_} capas, una sobre otra." if np_ > 1 else ""))
        for j in range(np_):
            rp.put(geo.frame((xb, 0, zp + j * t), (1, 0, 0), (0, 1, 0)), both=False)
        zz, sh = zp + np_ * t / 2, np_ * t + geo.MATS[self.ms]["hol"]
        ln = 12.0 / c + T * abs(tan) + R["tab_play"]
        u = float(loc(xb)) + self._shift(xb, T)
        Q = geo.rect(u - ln / 2, zz - sh / 2, u + ln / 2, zz + sh / 2)
        sp.hole(Q)
        ft = rp.feat("tab_1", "tab", [(-6, y(xb - 6)), (6, y(xb + 6)), (6, yo), (-6, yo)], tl, yo - y(xb))
        self.J.append(geo.joint(rp, ft, sp, sp.feat("plate", "slot", Q, sh, ts), "tab", "epoxi"))
        self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 2, "text": "2 tornillos de nailon M4 con tuerca de garra para el ala de arriba"})
        # --- pasadores: taladro en la placa y en el lateral
        pins = self.pins(sp, side, H, x0, x1, z0, z1, deck, loc, xle, c)
        self.pin_n = len(pins)
        for x, z in pins:
            sp.hole(geo.circle(float(loc(x)) + self._shift(x, 0.0), z, B["pin"] / 2 + 0.05))
            if final:
                side.hole(geo.circle(float(H.side.u(x)), z, B["pin"] / 2 + 0.05))
        self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 2 * len(pins), "text": f"{2 * len(pins)} pasadores de madera de 3 mm (sirven palillos de brocheta)"})
        zone = [(x0 + 6, z0), (x1 - 6, z1), (x1, z1 + 6)] + [(x, float(H.top(x)) - 0.3) for x in g[::-1]] + [(x0, z0 + 6)]
        A = np.array([(float(loc(x)), z) for x, z in zone])
        D = np.array([(float(H.side.u(x)), z) for x, z in zone])
        fa = sp.feat("side", "face", A)
        if final:
            self.J.append(geo.joint(sp, fa, side, side.feat("cabane", "face", D), "face", "epoxi"))
            q = (np.array([(x0, z0 + 6), (x0 + 6, z0), (x1 - 6, z1), (x1, z1 + 6)]))
            side.mark([(float(H.side.u(x)), z) for x, z in q])  # el borde de abajo de la placa, para colocarla de un vistazo
            bi["doublers"] = [*bi["doublers"], (x0, x1)]        # si el lateral va partido, que el corte no caiga en los bordes de la placa; debajo de ella, la une
        self.info = {"x": (x0, x1), "gap": gap, "z": (z0, deck), "saddle": [(float(x), float(sad(x))) for x in s], "bolt_x": xb, "layers": n, "pins": pins, "free": float(sad(s).min()) - deck,
                     "phi": math.degrees(ph), "front": (xf, xf + t), "plate_z": (zp, zp + np_ * t)}
        self.lay(sp)
        if gap > 0.8:
            self.ctx["warn"]("info", f"El cuerpo hace curva donde va la cabaña: quedan hasta {geo.num(round(gap, 1))} mm entre la placa y el lateral. Rellénalos con epoxi.")
        return self.info

    def _shift(self, x, T):
        """La placa va girada `phi` en planta: su cara de fuera (origen del dibujo) queda corrida respecto de la X donde cruza el centro del grosor."""
        # punto a media madera: O + u·(c, s) + w·(s, −c), con w = medio grosor de una capa → X = xle + u·c + w·s
        return -self.ts / 2 * math.sin(self.phi) / math.cos(self.phi) if self.phi else 0.0

    def pins(self, sp, side, H, x0, x1, z0, z1, deck, loc, xle, c):
        """Tres sitios para los pasadores, lo más separados posible y lejos de las ranuras de las cuadernas."""
        G = [(x, z) for x in np.arange(x0 + 7, x1 - 6.9, 2.0) for z in np.arange(z0 + 7, float(H.top(x)) - 7.4, 2.0)]
        if not G:
            return []
        G = np.array(G)
        U = np.c_[H.side.u(G[:, 0]), G[:, 1]]
        ok = np.ones(len(G), bool)
        for h in side.holes:
            lo, hi = h.min(0) - 4.0, h.max(0) + 4.0
            ok &= ~((U > lo).all(1) & (U < hi).all(1))
        G = G[ok]
        if len(G) < 2:
            return [tuple(map(float, q)) for q in G]
        D = np.hypot(G[:, None, 0] - G[None, :, 0], G[:, None, 1] - G[None, :, 1])
        i, j = np.unravel_index(int(np.argmax(D)), D.shape)
        L = [i, j]
        r = np.minimum(D[i], D[j])
        if r.max() > 12:
            L.append(int(np.argmax(r)))
        return [(float(G[q][0]), float(G[q][1])) for q in L]


# ------------------------------------------------------------------------------------------------------------ el avión entero
def build(d, b, SS, F, ctx):
    """Lo mismo que balsa.build, con dos alas: (Model, planchas, pesos)."""
    from mech3d import balsa_body
    m = geo.Model(warns=ctx["warns"])
    q = Bi(d, b, SS, F, ctx)
    q.wings(m)
    low = d                                                     # el cuerpo y la cola: los de siempre, con el ala de abajo
    # la cabaña pesa y cuenta en el equilibrio: se hace una de prueba con el cuerpo sin acortar, y la de verdad cuando ya se sabe dónde va el cortafuegos
    quiet = dict(ctx, X0=0.0, warn=lambda *a: None, warns=[], buy=[])
    first = Bi(d, b, SS, F, quiet)
    first.wi, first.wu, first.y, first.by = q.wi, q.wu, q.y, {}
    keep = {id(p): (len(p.feats), {f.id: (f.mate, f.joint) for f in p.feats}) for p in m.parts}
    first.cabane(m, balsa_body.build(low, b, SS, F, q.wi, quiet)[3], final=False)
    for p in m.parts:
        for f in p.feats:
            if f.id in keep[id(p)][1]:
                f.mate, f.joint = keep[id(p)][1][f.id]
    tmp = geo.Model(parts=[*m.parts, *q.parts, *first.parts], sticks=m.sticks)
    ctx["X0"] = balsa_mass.nose(low, SS, F, q.wi, ctx, tmp)
    bi = m.add("body", balsa_body.build(low, b, SS, F, q.wi, ctx))
    q.cabane(m, bi)
    q.vent(m, bi)
    m.parts += [p for p in q.parts if p.id.startswith("cabane")]
    m.add("tail", balsa_tail.build(low, b, SS, F, bi, ctx))
    lugs = [p for p in q.parts if p.id.endswith("strut_lug")]
    at = lambda pre: max(i for i, p in enumerate(m.parts) if p.id.startswith(pre) and p.group == "skin") + 1       # las orejas, detrás de las chapas de su ala: ahí se pegan
    for p in lugs:
        m.parts.insert(at(UP + "skin" if p.id.startswith(UP) else "skin"), p)
    m.parts += [p for p in q.parts if p.id == "strut"]
    m.joints += q.J
    m.info["bi"] = {"loads": ctx["size"]["loads"], "share": ctx["size"]["share"], "cabane": q.info, "strut_y": q.y, "ribs": {k: I.get("strut") for k, I in (("wing", q.wi), ("wing2", q.wu))},
                    "strut": getattr(q, "strut_x", None), "cable": q.hole}
    mass = balsa_mass.sum_up(m, d, SS, F, ctx)
    fit(m, b, ctx)
    for i, p in enumerate(m.parts, start=1):
        p.num = i
    return m, balsa_sheets.layout(m, b, ctx), mass


def _vent(self, m, bi):
    """Agujero en el techo por donde bajan los cables de los alerones de arriba, entre las dos placas de la cabaña."""
    self.hole = None
    if not (self.d["wing2"].get("ailerons") or {}).get("on"):
        return
    H, x0, x1 = bi["_hull"], *self.info["x"]
    best = None
    for p in m.parts:
        if not p.id.startswith("deck_top") or not hasattr(p, "curve"):
            continue
        s0, s1 = p.out[:, 1].min(), p.out[:, 1].max()
        for x in np.arange(x0, x1, 2.0):
            u = float(H.roof.u(x))
            if u - s0 < 9 or s1 - u < 9 or any(f["x"] - 7 < x < f["x"] + f["t"] + 7 for f in bi["formers"]):
                continue
            y = 0.35 * float(H.inner(x))
            q = (abs(x - (x0 + 0.72 * (x1 - x0))), p, x, y, u)
            if best is None or q[0] < best[0]:
                best = q
    if best:
        _, p, x, y, u = best
        p.hole(geo.circle(y, u, 5.0))
        self.hole = (float(x), float(y), float(H.top(x)))


Bi.vent = _vent


def fit(m, b, ctx):
    """balsa_sheets.fit_parts por separado para cada ala: el alma se parte lejos de su propio servo y de sus varillas, no de las de la otra."""
    b = balsa_sheets.board_turn(m, b)
    up = [p for p in m.parts if p.id.startswith(UP)]
    rest = [p for p in m.parts if not p.id.startswith(UP)]
    a = geo.Model(up, m.sticks, [], {"wing": m.info["wing2"], "body": m.info["body"]}, m.warns)
    c = geo.Model(rest, m.sticks, [], m.info, m.warns)
    balsa_sheets.fit_parts(a, b, dict(ctx, size=ctx["size"]["upper"]))
    balsa_sheets.fit_parts(c, b, ctx)
    for p in a.parts:                                           # «Tapajuntas de alma del larguero · ala de arriba 1»: el número, con su nombre
        if p not in up:
            p.name = p.name_mirror = p.name.replace(TAG, "") + TAG
    m.joints += a.joints + c.joints
    where = {}
    for q in (a.parts, c.parts):                                # los tapajuntas nuevos, justo detrás de la pieza que unen
        last = None
        for p in q:
            if p in up or p in rest:
                last = p
            else:
                where.setdefault(id(last), []).append(p)
    m.parts = [k for p in m.parts for k in (p, *where.get(id(p), ()))]


# ------------------------------------------------------------------------------------------------------------ peso
def more(out, d, S, E):
    """Lo que balsa_mass.items no cuenta porque sólo mira un ala: la lámina, los servos y los tornillos de la de arriba. Gancho en balsa_mass.items."""
    if not on(d) or "wing2" not in S:
        return out
    s, b = S["wing2"], d["wing"]["span"]
    rho = next(g for lim, g in balsa_mass.FILM if b <= lim or lim == 900 and b < lim) * 1e-6
    xw, g = s.x0 + 0.4 * s.cr, balsa_mass.FILM_K * balsa_mass._area(s) * rho
    for q in out:
        if q["name"] == "Lámina":
            q["x"] = (q["g"] * q["x"] + g * xw) / (q["g"] + g)
            q["g"] += g
        if q["name"] == "Herrajes":                             # 2 M4 con su tuerca y 8 M3 de nailon
            q["x"] = (q["g"] * q["x"] + 8.0 * xw) / (q["g"] + 8.0)
            q["g"] += 8.0
    if (d["wing2"].get("ailerons") or {}).get("on"):
        k, n = 2 * E["servo_g"], next((q for q in out if q["name"] == "Servos del ala"), None)
        x = s.x0 + 0.45 * s.cr
        if n:
            n["x"] = (n["g"] * n["x"] + k * x) / (n["g"] + k)
            n["g"] += k
        else:
            out.append({"name": "Servos del ala", "g": float(k), "x": float(x), "kind": "equipo"})
    return out


# ------------------------------------------------------------------------------------------------------------ textos cortos (resumen y plano)
def steps(S, d):
    """Los pasos en texto de balsa._steps, con el ala de arriba, la cabaña y los montantes."""
    out = []
    for s in S:
        if s.startswith("Semiala derecha"):
            s = "Ala de abajo. " + s
        if s.startswith("Cuerpo: "):
            out.append("Ala de arriba: repite los mismos pasos con sus piezas, las que dicen «ala de arriba». Pega también las orejas de los montantes en las dos alas, antes de forrar.")
        if s.startswith("Forra "):
            out.append("Cabaña: mete los pasadores en los laterales y pega por fuera las dos placas, con el travesaño y la placa de las tuercas entre ellas. Usa epoxi.")
            out.append("Prueba el ala de arriba: la lengüeta entra en el travesaño y dos tornillos la sujetan detrás. Atornilla los montantes a las orejas de las dos alas.")
        out.append(s)
    return out
