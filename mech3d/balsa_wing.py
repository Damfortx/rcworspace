"""BALSA: el ala de costillas y larguero en peine (docs/avion/specs/balsa_spec.md §3.1 a §3.6).

`size()` decide los números (chapa, costillas, tapa del larguero, varillas, sitio del ala) y dice si la madera aguanta: lo usan `balsa.support()` y
`build()`, así lo que se promete y lo que se dibuja sale de la misma cuenta. `build()` hace las piezas.
Marco del panel: (s, x, n) = estación a lo largo del ala, X del avión, altura sin diedro pero con torsión.
"""
import math

import numpy as np

from mech3d import balsa_servos as bs
from mech3d import aircraft as ac, balsa_geo as geo

R = geo.RULES


def ip(P, x):
    return np.interp(x, P[:, 0], P[:, 1])


def panel(S, t):
    """Extradós e intradós (x, n) en el marco del panel (con torsión, sin diedro)."""
    xs, zu, zl = S.af(t)
    c, th, x0 = S.chord(t), math.radians(S.tw_at(t) if hasattr(S, "tw_at") else S.tw * t), S.xle(t)      # (tw_at: un tramo de un ala con quiebros, balsa_ala.Tramo)

    def r(z):
        a, b = xs * c - 0.25 * c, z * c
        return np.c_[x0 + 0.25 * c + a * math.cos(th) + b * math.sin(th), -a * math.sin(th) + b * math.cos(th)]
    return r(zu), r(zl)


def off(P, e, sg):
    """La cara metida `e` mm por su normal (sg = +1 extradós, −1 intradós)."""
    d = np.gradient(P, axis=0)
    n = np.c_[d[:, 1], -d[:, 0]] * sg
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    return ac._mono(P + e * n)


class Panel:
    """Las caras del ala por estación `s` (mm a lo largo del ala, s = Y / cos γ), con la chapa `e` descontada, y el paso al avión."""

    def __init__(self, S, e):
        self.S, self.e, self.g = S, e, S.dih
        self.cos, self.sin, self.tan = math.cos(S.dih), math.sin(S.dih), math.tan(S.dih)
        w = S.p
        self.L = S.L / self.cos                                              # punta
        self.Le = (S.L - (ac.tip_len(w) if w.get("tip") == "round" else 0.0)) / self.cos       # última costilla
        self._c = {}
        a, b = self.x_at(0.0, R["spar_at"]), self.x_at(self.Le, R["spar_at"])
        self.x_spar = lambda s: a + (b - a) * np.asarray(s, float) / self.Le      # línea recta del larguero
        self.theta = math.degrees(math.atan2(b - a, self.Le))

    def t(self, s):
        return min(max(s * self.cos / self.S.L, 0.0), 1.0)

    def chord(self, s):
        return self.S.chord(self.t(s))

    def x_le(self, s):
        return self.S.xle(self.t(s))

    def x_at(self, s, frac):
        return self.x_le(s) + frac * self.chord(s)

    def faces(self, s):
        """(extradós, intradós, extradós por dentro, intradós por dentro) en (x, n)."""
        k = round(float(s), 4)
        if k not in self._c:
            U, L = panel(self.S, self.t(s))
            self._c[k] = (U, L, off(U, self.e, 1), off(L, self.e, -1))
        return self._c[k]

    def H(self, s, x, inner=True):
        """Alto del ala en la X del avión `x`: por dentro de la chapa, o el exterior."""
        U, L, Ui, Li = self.faces(s)
        return float(ip(Ui, x) - ip(Li, x)) if inner else float(ip(U, x) - ip(L, x))

    def world(self, s, x, n):
        """(s, x, n) → avión (lado derecho), con la incidencia si la hay. Sin el movimiento vertical `dz` del ala."""
        s, x, n = np.broadcast_arrays(*(np.asarray(q, float) for q in (s, x, n)))
        P = np.stack([x, s * self.cos - n * self.sin, self.S.z0 + s * self.sin + n * self.cos], -1)
        return self.S.to_world(P)

    def rib_frame(self, s, x0=0.0, n0=0.0, dz=0.0):
        """Matriz de una costilla en la estación s: u = x − x0 (veta), v = n − n0, y el grosor crece hacia la RAÍZ (w = u × v). s = su cara de fuera."""
        O = self.world(s, x0, n0) + (0, 0, dz)
        return geo.frame(O, self.world(s, x0 + 1.0, n0) + (0, 0, dz) - O, self.world(s, x0, n0 + 1.0) + (0, 0, dz) - O)


def seat(S, F):
    """Altura del ala en el cuerpo (§3.7): {mode: alta|baja, dz, g, left, yc}. `left` = lateral que queda junto al ala."""
    c, x0 = S.cr, S.x0
    X = np.linspace(x0 + 0.05 * c, x0 + 0.95 * c, 15)
    fr = np.linspace(0.05, 0.95, 15)
    up, lo = max(float(S.wpoint(1e-6, f, 1)[2]) for f in fr), min(float(S.wpoint(1e-6, f, -1)[2]) for f in fr)
    top, bot = max(float(F.zc(x) + F.ab(x)[1]) for x in X), min(float(F.zc(x) - F.ab(x)[1]) for x in X)
    H = max(top - bot, 1e-6)
    high = top - up < lo - bot
    dz = max(0.0, top - up) if high else -(lo - bot)
    return {"mode": "alta" if high else "baja", "dz": dz, "g": min(top - up, lo - bot) / H, "left": lo + dz - bot if high else top - (up + dz),
            "yc": float(F.ab(x0 + 0.4 * c)[0]), "top": top, "bot": bot}


def spar_band(P):
    """¿La línea recta del larguero se queda entre el 25 y el 35 % de cuerda en toda la semiala?"""
    lo, hi = R["spar_band"]
    return all(lo - 1e-6 <= (float(P.x_spar(s)) - P.x_le(s)) / P.chord(s) <= hi + 1e-6 for s in np.linspace(0, P.Le, 25))


CARBON = ((1, 3), (1, 5), (1, 8), (1, 10))                      # tiras de carbono para las tapas del larguero (alto, ancho)


def skin_help(e, cr, firm=False):
    """mm² de pino a los que equivale la chapa de balsa que ayuda a la tapa del larguero. firm = familias nuevas: comprimida, la chapa fina se arruga lejos del larguero y sólo
    trabaja una franja de unos 40 gruesos (ancho eficaz de una placa fina); los aviones de siempre cuentan todo lo de delante."""
    return 0.25 * e * (min(0.3 * cr, 40.0 * e) if firm else 0.3 * cr)


def caps_for(P, Mr, e, cr, b, mat="pine", s0=0.0, web=None, firm=False):
    """La tapa del larguero más pequeña que aguanta Mr y deja 7 mm de alma lo más lejos posible: (alto, ancho, hasta dónde llega el alma), o None; y el alto en la raíz.
    El pino cuenta con la ayuda de la chapa; el carbono (400 N/mm², sin ensayar) la lleva solo."""
    web = web or R["web_min"]                                   # alto mínimo del alma
    ss = s0 + np.linspace(0, P.Le - s0, 41)
    Hi = np.array([P.H(s, float(P.x_spar(s))) for s in ss])
    H0, best = Hi[0], None
    for hc, wc in geo.DATA["caps"]["in" if b["units"] == "in" else "mm"] if mat == "pine" else CARBON:
        h = H0 - hc
        if h <= 0 or H0 - 2 * hc < web or hc * wc < (max(R["cap_min_mm2"], Mr / (R["cap_mpa"] * h) - skin_help(e, cr, firm)) if mat == "pine" else Mr / (400.0 * h)):
            continue
        ok = Hi - 2 * hc >= web
        k = len(ok) if ok.all() else int(np.argmin(ok))                     # la primera estación donde ya no llega
        s = P.Le if k == len(ok) else float(np.interp(-web, -(Hi[k - 1:k + 1] - 2 * hc), ss[k - 1:k + 1]))
        q = (round(min((s - s0) / (P.Le - s0), 0.6), 2), -hc * wc)
        if best is None or q > best[0]:
            best = (q, hc, wc, s)
    return best and best[1:], H0


def need_cap(z, H0, Mr, e, cr, firm=False):
    """Parte de lo que aguanta la tapa del larguero elegida."""
    hc, wc = z["cap"]
    return Mr / ((400.0 if z.get("cap_mat") == "carbon" else R["cap_mpa"]) * (H0 - hc)) / (hc * wc + (0.0 if z.get("cap_mat") == "carbon" else skin_help(e, cr, firm)))


def size(d, S, F, b, acro=False, big=False, mk=None, Mr=None, e_size=None, firm=False):
    """big = familias nuevas: si el pino no cabe, tapas de carbono; si las varillas no bastan, tubos. mk(e) = su panel; Mr = momento en el centro, si no es el de siempre.
    Medidas del ala. S = Surf del ala; b = balsa_params; acro = avión acrobático. Devuelve un dict con los números y `bad`:
    None si aguanta, o (código, cifra) de lo primero que falla: «web», «spar», «rod», «joint», «servo»."""
    firm = firm or big                                          # con la chapa contada a lo prudente (skin_help)
    span, W = d["wing"]["span"], d["mass"]["target_g"] / 1000
    a = ac.get_airfoil(d["wing"]["airfoil"])
    tc = float((a["zu"] - a["zl"]).max())
    e_size = e_size or (1 if span <= 1000 or tc < 0.105 and span <= 1700 else 1.5)
    e, tr_size = geo.t_nom(b, e_size), 2 if S.cr < 240 else 3
    ply = geo.t_real(b, "ply", 3)
    P, sit = mk(e) if mk else Panel(S, e), seat(S, F)
    n = float(acro) if acro and acro is not True else R["load_n_acro"] if acro else R["load_n"]
    Mr = Mr or R["load_safe"] * n * W * R["g"] * span / 8
    z = {"W": W, "tc": tc, "n": n, "Mr": Mr, "e": e, "e_size": e_size, "rib_size": tr_size, "tw": ply, "panel": P, "theta": P.theta, "bad": None, **sit}
    z["pitch"] = min(max(40 + 0.02 * span, R["rib_sep"][0]), R["rib_sep_thin"] if e_size == 1 else R["rib_sep"][1])

    def fail(code, v=0.0):
        z["bad"] = (code, round(float(v), 1))
        return z
    # --- tapa del larguero
    best, H0 = caps_for(P, Mr, e, S.cr, b, firm=firm)
    if big and (best is None or best[2] / P.Le < R["web_reach"]):
        best, H0 = caps_for(P, Mr, e, S.cr, b, "carbon")
        z["cap_mat"] = "carbon"
    if best is None:
        return fail("web" if H0 - 2 * geo.DATA["caps"]["mm"][0][0] < R["web_min"] else "spar", H0)
    hc, wc, web_end = best
    z.update(cap=(hc, wc), web_end=web_end, h_web=H0 - 2 * hc)
    if web_end / P.Le < R["web_reach"]:
        return fail("web", 100 * web_end / P.Le)
    # --- varillas
    need = (32 * Mr / (2 * math.pi * R["rod_mpa"])) ** (1 / 3)
    dr = next((q for q in geo.DATA["rods"] if q >= need), None)
    if dr is None and big:                                      # dos tubos, uno a cada lado del alma, a 400 N/mm²
        dr, z["rod_in"] = next((q for q in geo.DATA["tubes"] if 2 * 400.0 * math.pi * (q[0] ** 4 - q[1] ** 4) / (32 * q[0]) >= Mr), (None, 0.0))
    if dr is None:
        return fail("rod", need)
    z["rod_d"] = dr
    first = max(0.075 * span, sit["yc"] + geo.t_nom(b, 3) + max(50.0, 0.045 * span))
    for k in (1.0, 1.15, 1.3, 1.5) if big else (1.0,):           # (en las alas largas, si no basta, varillas más largas)
        want = first * k
        # por fuera del refuerzo (alma/2 + refuerzo + 0,2) y a 1,5 mm de la muesca de la tapa. La varilla va recta a escuadra con el cuerpo y el larguero,
        # `theta` grados girado: cada una se separa lo justo para no tocarlo en ningún punto de su recorrido.
        dx = max(ply / 2 + ply + 0.2, wc / 2 + R["rod_cap"]) + dr / 2
        xa, xb = sorted((float(P.x_spar(0.0)), float(P.x_spar(want))))
        X = [xb + dx, xa - dx]
        fits = lambda l: min(P.H(s, x) for x in X for s in (0.0, l)) >= dr + 1 + l * P.tan
        reach = want
        if not fits(want):
            ls = np.arange(20.0, want, 1.0)
            good = [l for l in ls if fits(l)]
            reach = max(good) if good else 0.0
        arm = reach - geo.t_nom(b, 3) - sit["yc"]
        F1 = Mr / max(arm, 1.0)
        low = min(P.H(s, float(P.x_spar(s))) for s in np.linspace(0, reach, 9)) - 2 * hc       # donde el alma es más baja, no en la raíz: ahí es donde rompe
        tau = 1.5 * F1 / (3 * geo.t_nom(b, 3) * max(low, 1.0))
        mat = "ply" if arm >= R["arm_ply"] and tau <= R["tau_ply"] else "birch" if arm >= R["arm_birch"] and tau <= R["tau_birch"] else None
        if mat is not None:
            break
    z.update(rod_x=X, reach=reach, arm=arm, F=F1, tau=tau, pack_mat=mat)
    if big:
        z["use"] = {"larguero": need_cap(z, H0, Mr, e, S.cr, firm), "varillas": Mr / (2 * 400.0 * math.pi * (dr ** 4 - z["rod_in"] ** 4) / (32 * dr)) if z.get("rod_in") else (need / dr) ** 3,
                    "alma": tau / (R["tau_ply"] if mat == "ply" else R["tau_birch"])}
    if mat is None:
        return fail("joint", arm if arm < R["arm_birch"] else tau)
    # --- servo del alerón (tumbado, detrás del larguero)
    A = d["wing"].get("ailerons") or {}
    if A.get("on"):
        hs = [P.H(t * P.L, P.x_at(t * P.L, 0.42)) for t in np.linspace(A["start"], min(A["end"], P.Le / P.L), 9)]
        z["servo_h"] = max(hs)
        if max(hs) < R["servo_min"]:
            return fail("servo", max(hs))
    return z


# ------------------------------------------------------------------------------------------------------------ las piezas
def run(segs, patches=()):
    """Borde de izquierda a derecha: tramos (x0, x1, curva) seguidos (donde cambia la curva sale un escalón vertical) y encima parches
    (xa, xb, f): lo que hay entre xa y xb se cambia por f(altura en xa, altura en xb)."""
    out = []
    for x0, x1, C in segs:
        k = (C[:, 0] > x0 + 1e-6) & (C[:, 0] < x1 - 1e-6)
        out += geo.simplify(np.r_[[(x0, ip(C, x0))], C[k], [(x1, ip(C, x1))]]).tolist()
    for xa, xb, f in patches:
        ya = next(float(ip(C, xa)) for x0, x1, C in segs if x0 - 1e-6 <= xa <= x1 + 1e-6)
        yb = next(float(ip(C, xb)) for x0, x1, C in segs[::-1] if x0 - 1e-6 <= xb <= x1 + 1e-6)
        i = next(k for k, q in enumerate(out) if q[0] >= xa - 1e-6)
        j = next((k for k, q in enumerate(out) if q[0] > xb + 1e-6), len(out))
        out[i:j] = [tuple(q) for q in f(ya, yb)]
    return [tuple(q) for q in out]


def ailerons(d, S, F, surfs):
    """Dónde va el alerón (estaciones en Y y bisagra), o None. Las mismas cuentas que el avión impreso."""
    warns = []
    if ac.is_v3(d):
        return ac._ctrl_v3("wing", d, S, F, surfs, warns)
    return ac._ctrl_params("wing", d, S, F, None, warns)


class _Rib:
    """Una costilla: `s` = cara de fuera; el grosor crece hacia la raíz. cut = lleva el alerón detrás."""

    def __init__(self, i, s, mat, size, t, center, cut):
        self.i, self.id, self.s, self.mat, self.size, self.t, self.center, self.cut = i, f"rib_{i}", s, mat, size, t, center, cut
        self.sm, self.s0 = s - t / 2, s - t                      # medio del grosor (ahí se calcula el corte) y cara de dentro
        self.web = self.cap = self.bare = False
        self.part = None


class _Wing:
    """Un ala de las de siempre: de una pieza, con las dos mitades unidas en el centro. Las demás (balsa_ala.Ala) cambian lo que haga falta por estos ganchos:
    `sa`, `s_root` = dónde empieza el panel y cómo va cortada su raíz · `skew` = larguero en flecha (más de 12°) · `cap_mat` · `make_panel`, `feet_at`, `lighten`, `extra_st`…"""
    rod_over = 0                                                 # 1: la unión pasa de la última costilla que la coge, y ahí tampoco cabe el servo
    tongued = True                                               # ¿lleva la lengüeta que entra en la cuaderna del cuerpo?
    tip_mat = "balsa"                                            # madera de la tapa de una punta recta
    sa, skew, rod_tan = 0.0, False, None                         # estación de la raíz · ¿en flecha? · caída de la varilla (None = la del diedro: va horizontal)

    def __init__(self, d, b, SS, F, ctx):
        z = ctx["size"]
        self.d, self.b, self.F, self.ctx, self.z, self.S = d, b, F, ctx, z, SS["wing"]
        self.e = geo.t_real(b, "balsa", z["e_size"])
        P = self.P = self.make_panel()
        self.cap_mat = z.get("cap_mat", "pine")
        self.ply, self.b3 = geo.t_real(b, "ply", 3), geo.t_real(b, "balsa", 3)
        self.rib_mat = z.get("rib_mat", "ply")                   # madera de las costillas que cogen la unión, y su grueso
        self.t0 = geo.t_real(b, self.rib_mat, 3)
        self.hc, self.wc = z["cap"]
        self.dz, self.yc = z["dz"], z["yc"]
        self.round = d["wing"].get("tip") == "round" and P.L - P.Le > 6
        self.Le = P.Le if self.round else P.Le - geo.t_real(b, self.tip_mat, 3)         # punta recta: la última costilla lleva otra pegada por fuera
        self.xs = lambda s: float(P.x_spar(s))
        self.le = lambda s: max(5.0, 0.035 * P.chord(s))
        self.xf = lambda s: P.x_le(s) + self.le(s)               # frente de las costillas
        self.xte = lambda s: P.x_le(s) + P.chord(s)
        self.parts, self.sticks, self.joints = [], [], []
        self.h0 = R["foot_h"] - min(float(P.faces(s)[1][:, 1].min()) for s in np.linspace(0, P.Le, 40))       # mesa: n = −h0
        self.stations()

    def make_panel(self):
        return Panel(self.S, self.e)

    # --- marco del panel → avión
    def world(self, s, x, n):
        return self.P.world(s, x, n) + (0, 0, self.dz)

    def frame(self, o, u, v):
        """Matriz de una pieza plana: origen y ejes dados en el panel como (s, x, n)."""
        O = self.world(*o)
        U = self.world(*(np.add(o, u))) - O
        V = self.world(*(np.add(o, v))) - O
        U /= np.linalg.norm(U)
        V -= U * (U @ V)
        return geo.frame(O, U, V / np.linalg.norm(V))

    def s_root(self, n, y=0.0):
        """Estación donde el plano Y = y corta el panel a la altura n: el extremo oblicuo de la raíz."""
        return (y + n * self.P.sin) / self.P.cos

    def add(self, *ps):
        self.parts += ps
        return ps[0]

    def part(self, pid, name, group, mat, size, out=None, **k):
        k.setdefault("name_mirror", name)
        return geo.BPart(pid, name, group, mat, size, self.b, out, **k)

    def glue(self, a, fa, b, fb, kind="edge", glue="blanca", theta=0.0):
        self.joints.append(geo.joint(a, fa, b, fb, kind, glue, theta))

    # ---------------------------------------------------------------------------------------------- estaciones
    def stations(self):
        z, P = self.z, self.P
        r1, rv, tr = self.yc / P.cos + self.ply, z["reach"], geo.t_real(self.b, "balsa", z["rib_size"])
        fix, self.ail = [0.0, r1, rv, self.Le, *self.ctx.get("stations", ())], None       # stations: costillas pedidas (los montantes de un biplano)
        A = ailerons(self.d, self.S, self.F, {"wing": self.S} if not ac.is_v3(self.d) else ac.surfaces(self.d))
        near = R["rib_merge"]
        if A:
            a, c = A["sa"] / P.cos - 2, A["sb"] / P.cos + 2 + tr
            a = r1 if a < r1 + near else rv if abs(a - rv) < near else a
            c = self.Le if c > self.Le - near else rv if abs(c - rv) < near else c
            if c - a >= 60:
                self.ail = {"in": a, "out": c, "hinge": A["hinge"]}
                fix += [a, c]
        fix = sorted(set(fix))

        def fill(least):
            st = [0.0]
            for a, c in zip(fix[:-1], fix[1:]):
                n = max(1, math.ceil((c - a) / z["pitch"] - 1e-6))
                if a == 0.0 and c <= 1.3 * z["pitch"]:           # el centro va chapado entero y de contrachapado
                    n = 1
                while n > 1 and (c - a) / n - max(tr, self.ply if c <= rv else 0) < least:
                    n -= 1
                st += [a + (c - a) * k / n for k in range(1, n + 1)]
            return st
        self.set_ribs(fill, r1, rv, tr)

    def set_ribs(self, fill, r1, rv, tr):
        z, P = self.z, self.P
        st = fill(0.0)
        clear = lambda q: [c - a - (self.ply if c <= rv + 1e-6 else tr) for a, c in zip(q[:-1], q[1:]) if self.ail and a >= self.ail["in"] - 1e-6 and c <= self.ail["out"] + 1e-6]
        if self.ail and max(clear(st)) < R["bay_servo"]:         # ninguna bahía donde quepa el servo: se quita una costilla de relleno
            st = fill(R["bay_servo"])
        self.ribs = []
        for i, s in enumerate(st):
            k = s <= rv + 1e-6
            r = _Rib(i, s, self.rib_mat if k else "balsa", 3 if k else z["rib_size"], self.t0 if k else tr, s <= r1 + 1e-6,
                     bool(self.ail) and self.ail["in"] + 1e-6 < s < self.ail["out"] - 1e-6)
            if i == 0:
                r.s, r.s0, r.sm = self.ply, 0.0, self.ply / 2    # R0 va de Y = 0 a 3, a plomo
            self.ribs.append(r)
        self.r1, self.rv = (min(range(len(st)), key=lambda i: abs(st[i] - q)) for q in (r1, rv))
        self.mark_ribs()

    def mark_ribs(self):
        """Hasta dónde llegan el alma y las tapas, y las medidas del alerón."""
        z, P = self.z, self.P
        for r in self.ribs[1:]:
            h = P.H(r.sm, self.xs(r.sm)) - 2 * self.hc
            r.web = r.s <= z["web_end"] + 1.0 and h >= z.get("web_min", R["web_min"]) - 0.3 and (self.ribs[r.i - 1].web or r.i == 1)
            r.cap = h >= R["cap_gap"] and (self.ribs[r.i - 1].cap or r.i == 1)
        self.kw, self.kc = max(r.i for r in self.ribs if r.web), max(r.i for r in self.ribs if r.cap)
        self.ribs[0].cap = True
        if self.ail:
            A, a, c = self.ail, self.ail["in"], self.ail["out"]
            rin, rout = (min(self.ribs, key=lambda r: abs((r.s if r.i else 0) - q)) for q in (a, c))
            rout.bare = rout is self.ribs[-1]                    # el alerón llega a la última: detrás de ella no hay chapa, y va entera
            A.update(rin=rin, rout=rout, s0=rin.s + R["ail_end"], s1=rout.s0 - R["ail_end"])
            xa, xc = P.x_at(rin.s, A["hinge"]), P.x_at(rout.s0, A["hinge"])       # la bisagra, recta
            A["x"] = lambda s: xa + (xc - xa) * (np.asarray(s, float) - rin.s) / (rout.s0 - rin.s)
            A["phi"] = math.atan2(xc - xa, rout.s0 - rin.s)
            end = lambda s: float(A["x"](s)) - R["ail_gap"] - self.b3
            A["end"] = end
            # ¿cabe la chapa de atrás delante de la bisagra? En las alas finas no: la costilla llega entera al larguero trasero
            A["skin"] = min(P.H(r.sm, end(r.sm)) for r in (*[q for q in self.ribs if q.cut], rin, rout)) >= R["te_min"]

    def x_end(self, r):
        """Dónde acaba la costilla por detrás."""
        if r.cut:
            return min(self.ail["end"](r.s), self.ail["end"](r.s0))
        U, L, Ui, Li = self.P.faces(r.sm)
        c, xl = self.P.chord(r.sm), self.P.x_le(r.sm)
        g = np.linspace(xl + 0.45 * c, xl + 0.999 * c, 500)
        if r.bare:
            return float(g[np.where(ip(U, g) - ip(L, g) >= 1.5)[0][-1]])
        return float(g[np.where(ip(Ui, g) - ip(Li, g) >= R["te_min"])[0][-1]])

    # ---------------------------------------------------------------------------------------------- alma
    def wt(self, s):
        return float(ip(self.P.faces(s)[2], self.xs(s))) - self.hc

    def wb(self, s):
        return float(ip(self.P.faces(s)[3], self.xs(s))) + self.hc

    def mid(self, s):
        return (self.wt(s) + self.wb(s)) / 2                      # fondo de las dos ranuras

    def web(self):
        P, th = self.P, self.P.theta
        cs = self.cs = math.cos(math.radians(th))
        p = self.part("web", "Alma del larguero", "web", "ply", 3, qty=2, mirror=True, split="splice", grain="free",
                      where="De pie, a lo largo de la semiala.", how="Las costillas entran desde arriba en sus ranuras. Los pies se cortan después, por la línea marcada.")
        R_ = [r for r in self.ribs[1:] if r.web]
        end = R_[-1].s / cs
        sa, s1, t0 = self.sa, self.sa + self.t0, self.t0
        y0t, y0b = self.wt(self.s_root(self.wt(sa), t0)), self.wb(self.s_root(self.wb(sa), t0))
        slip = math.tan(math.radians(abs(th))) * self.ply / 2     # el alma va girada θ: la esquina que queda delante no se mete en R0
        rt, rb = (self.s_root(y0t, t0) / cs + slip, y0t), (self.s_root(y0b, t0) / cs + slip, y0b)
        top, bot = [rt], [rb]
        bays = list(zip([sa] + [r.s for r in R_[:-1]], R_))
        L = R_[-1].s - sa
        want = [min(range(len(bays)), key=lambda i: abs((max(bays[i][0], s1) + bays[i][1].s0) / 2 - (sa + f * L))) for f in (0.15, 0.5, 0.85)]
        cuts = []
        for i, (a, r) in enumerate(bays):
            if i in want:
                m = (max(a, s1) + r.s0) / 2 / cs
                cuts.append([(m - R["foot_w"] / 2, self.wb((m - R["foot_w"] / 2) * cs)), (m + R["foot_w"] / 2, self.wb((m + R["foot_w"] / 2) * cs))])
                p.mark(cuts[-1])
            w, hm, t = geo.slot_w(self.b, "ply", r.t, th), self.mid(r.sm), self.wt(r.sm)
            u0, u1 = ((r.sm - w / 2) / cs, (r.sm + w / 2) / cs) if not self.skew else (r.sm / cs - w / 2, r.sm / cs + w / 2)
            last = r is R_[-1]                                   # el alma acaba a ras de la cara de fuera de la última: media ranura
            top += [(u0, t), (u0, hm)] + ([(end, hm)] if last else [(u1, hm), (u1, t)])
            bot.append((min(r.sm / cs, end), self.wb(r.sm)))
            q = [(u0, t), (u0, hm), (end, hm), (end, t)] if last else [(u0, t), (u0, hm), (u1, hm), (u1, t)]
            if self.skew:                                        # (zona que barre la costilla girada: ahí no cabe un tapajuntas)
                k = 1.5 * self.ply * math.tan(math.radians(abs(th)))
                q = [(u0 - k, t), (u0 - k, hm), (end, hm), (end, t)] if last else [(u0 - k, t), (u0 - k, hm), (u1 + k, hm), (u1 + k, t)]
            f = p.feat(f"r{r.i}", "notch" if last else "slot", q, w, t - hm)
            self.glue(r.part, r.part.get("web"), p, f, "cross", "blanca", th)
        bot[-1] = (end, bot[-1][1])
        feet = [q for a, c in cuts for q in (a, (a[0], -self.h0), (c[0], -self.h0), c)]
        low = sorted(bot, key=lambda q: q[0])
        full = sorted(low + [q for c in cuts for q in c], key=lambda q: q[0])
        body = []
        for q in full:                                           # el pie se mete entre sus dos esquinas
            body.append(q)
            k = next((c for c in cuts if c[0] == q), None)
            if k:
                body += [(k[0][0], -self.h0), (k[1][0], -self.h0)]
        assert len(body) == len(low) + len(feet)
        p.out = geo.ccw(geo.tidy(body + top[::-1]))
        p.final = geo.ccw(geo.tidy(low + top[::-1]))
        gap = R["foot_w"] / 2 + 3
        p.cut_ok = [(a / cs + 3, r.s0 / cs - 3) for i, (a, r) in enumerate(bays) if i not in want and i >= 2 and a > self.z["reach"] - 1e-6 and (r.s0 - a) / 2 > gap and r.s0 - a >= 36]
        o = (0.0, self.xs(0.0), 0.0)
        M = self.frame(o, (1.0, self.xs(1.0) - self.xs(0.0), 0), (0, 0, 1.0))
        self.Mw = M
        p.put(self.off_web(-self.ply / 2))
        self.p_web = p
        r0 = self.ribs[0].part                                   # R0, a tope contra el extremo oblicuo
        u, lo, hi = self.web_end(r0, y0b, y0t)
        self.glue(r0, r0.feat("web", "face", geo.rect(u - self.ply / 2, lo, u + self.ply / 2, hi)), p, p.feat("root", "edge", [rb, rt]), "face", "epoxi")
        # refuerzos: en las dos caras, bahía a bahía, de R0 a Rv
        gp = 0.1 + (1.5 * self.ply * math.tan(math.radians(abs(th))) if self.skew else 0.0)        # en flecha, la costilla corta el refuerzo al sesgo: se queda corto por las dos puntas
        for i in self.pack_bays():
            r = self.ribs[i + 1]
            c = (r.s0 - gp) / cs
            f = lambda g, s, k: g(s) + 0.1 * k
            if i == 0:
                A = [(self.s_root(y0b, t0) / cs + gp, y0b + 0.1), (c, f(self.wb, c * cs, 1)), (c, f(self.wt, c * cs, -1)), (self.s_root(y0t, t0) / cs + gp, y0t - 0.1)]
            else:
                a = (self.ribs[i].s + gp) / cs
                A = [(a, f(self.wb, a * cs, 1)), (c, f(self.wb, c * cs, 1)), (c, f(self.wt, c * cs, -1)), (a, f(self.wt, a * cs, -1))]
            k = self.part(f"web_pack_{i + 1}", f"Refuerzo del alma {i + 1}", "web", self.z["pack_mat"], 3, A, qty=4, mirror=True, grain="free",
                          where="Pegado al alma cerca del centro, uno por cada cara.", how="Con epoxi: lleva la fuerza de la varilla al larguero. No es opcional.")
            self.glue(k, k.feat("face", "face", k.out), p, p.feat(f"pack_{i + 1}", "face", k.out), "face", "epoxi")
            k.put(self.off_web(self.ply / 2)).put(self.off_web(-self.ply / 2 - k.tr))
            self.packs.append(k)

    def web_end(self, r0, lo, hi):
        """Dónde toca el alma la costilla de la raíz: X del centro del alma y alturas, en el dibujo de la costilla."""
        P = self.P
        return self.xs(self.ply / 2) - r0.x0, lo * P.cos + P.tan * self.ply, hi * P.cos + P.tan * self.ply

    def off_web(self, w):
        """El plano del alma corrido w mm hacia la cola."""
        M = self.Mw.copy()
        M[:3, 3] += M[:3, 2] * w
        return M

    # ---------------------------------------------------------------------------------------------- costillas
    def rods(self):
        """Altura de cada varilla: horizontal, centrada entre las dos caras de dentro en todo su recorrido (n = n0 − s·tan γ).
        La de delante sale más baja que la de detrás: ahí el perfil ya cae."""
        P, z = self.P, self.z
        r = z["rod_d"] / 2
        a = np.radians([-60, -30, 0, 30, 60])                    # se mide en el arco de la varilla, no sólo en su centro
        self.n0, self.rod_wall = [], []
        for x in z["rod_x"]:
            ss = np.linspace(0, z["reach"], 7)
            hi = min(float((ip(P.faces(s)[2], x + r * np.sin(a)) - r * np.cos(a)).min()) + s * P.tan for s in ss)
            lo = max(float((ip(P.faces(s)[3], x + r * np.sin(a)) + r * np.cos(a)).max()) + s * P.tan for s in ss)
            self.n0.append((lo + hi) / 2)
            self.rod_wall.append((hi - lo) / 2)

    def rib(self, r):
        P, root = self.P, r.i == 0
        U, L, Ui, Li = self.prof(r)
        if root:                                                 # R0 va a plomo: su altura es la del avión
            U, L, Ui, Li = (np.c_[C[:, 0], C[:, 1] / P.cos + r.sm * P.tan] for C in (U, L, Ui, Li))
        c, xl, xs, xf, xe = P.chord(r.sm), P.x_le(r.sm), self.xs(r.sm), self.x_start(r), self.x_end(r)
        r.xe = xe
        w = geo.slot_w(self.b, r.mat, self.ply, P.theta, r.size)
        wn = self.wc + R["cap_play"] if not self.skew else self.wc / math.cos(math.radians(P.theta)) + r.t * math.tan(math.radians(abs(P.theta))) + R["cap_play"]
        if r.web and w > wn - 0.14:                              # con tapa de 3 mm manda la ranura del alma: del mismo ancho, o con un escalón que se pueda cortar
            wn = w if w >= self.wc + 0.05 else w + 0.14
        xa, xb, xt = xs - wn / 2, xs + wn / 2, xe - R["te_skin"] - 0.3
        r.xb, r.wn = xb, wn
        bare = r.bare or not r.center and r.cut and not self.ail["skin"]
        name = "Costilla del centro" if root else f"Costilla {r.i}"
        p = r.part = self.part(r.id, name, "rib", r.mat, r.size, qty=2, mirror=True,
                               where="En el centro del ala, pegada a la otra mitad." if root else f"Ala, a {geo.num(round(self.y_at(r.s) / 10, 1))} cm del centro.",
                               how="Se pega a tope contra el extremo del alma. La lengüeta de delante entra en la cuaderna del cuerpo." if root
                               else "La línea marcada dice por dónde se cortan después los pies.")
        p.x0 = xf
        loc = lambda q: np.asarray(q, float).reshape(-1, 2) - (xf, 0)

        def segs(O, I):
            if r.center:
                return [(xf, xe, I)]
            mid = xb if r.cap else xs + self.wc / 2
            return [(xf, mid, I), (mid, xe, O)] if bare else [(xf, mid, I), (mid, xt, O), (xt, xe, I)]
        up, dn = segs(U, Ui), segs(L, Li)
        T, B = [], []
        if r.cap:
            nt, nb = float(ip(Ui, xs)) - self.hc, float(ip(Li, xs)) + self.hc
            if root:
                nt, nb = float(ip(Ui, xs)) - self.hc / P.cos, float(ip(Li, xs)) + self.hc / P.cos
            T.append((xa, xb, lambda a, c_: [(xa, a), (xa, nt), (xb, nt), (xb, c_)]))
            if r.web:
                hm = self.mid(r.sm)
                B.append((xa, xb, lambda a, c_: [(xa, a), (xa, nb), (xs - w / 2, nb), (xs - w / 2, hm), (xs + w / 2, hm), (xs + w / 2, nb), (xb, nb), (xb, c_)]))
                p.feat("web", "slot", loc([(xs - w / 2, nb), (xs - w / 2, hm), (xs + w / 2, hm), (xs + w / 2, nb)]), w, hm - nb)
            else:
                B.append((xa, xb, lambda a, c_: [(xa, a), (xa, nb), (xb, nb), (xb, c_)]))
            p.feat("cap_top", "notch", loc([(xa, ip(Ui, xa)), (xa, nt), (xb, nt), (xb, ip(Ui, xa))]), wn, self.hc)
            p.feat("cap_bot", "notch", loc([(xa, ip(Li, xa)), (xa, nb), (xb, nb), (xb, ip(Li, xa))]), wn, self.hc)
        feet = []
        near = bool(self.servo) and r.i in (self.servo["i"], self.servo["i"] + 1)
        if not root:
            h = R["foot_w"]
            a = max(min(xl + R["feet_at"][0] * c - h / 2, xa - 8 - h), xf + 1)
            q = (self.servo["x0"] + self.servo["x1"]) / 2 if near else xl + R["feet_at"][1] * c
            thin = 0.2 if self.ctx.get("kit") is not None and not self.ctx["kit"].classic else 0.06
            q += -0.6 if abs(q - h / 2 - xt) < thin else 0.6 if abs(q + h / 2 - xt) < thin else 0.0       # nunca una rendija entre el pie y el borde de la chapa
            feet = [(a, min(a + h, xa - 3)), (q - h / 2, q + h / 2)]
            feet = self.feet_at(r, feet, near)
        r.feet = feet
        # --- agujeros
        r.busy = [(xa, xb)]
        for nm, x, d, C in self.rod_holes(r, xf):
            p.hole(C)
            p.feat(nm, "hole", C, d + R["rod_play"])
            r.busy.append((x - d / 2, x + d / 2))
        H = lambda x: float(ip(U, x) - ip(L, x)) if not r.center else float(ip(Ui, x) - ip(Li, x))
        my = lambda x: float(ip(Ui, x) + ip(Li, x)) / 2
        r.cable = None
        if 1 <= r.i <= self.cable_to():                          # cable del servo, por detrás del alma, hasta el centro
            behind = max(xb, self.behind(r)) + 4
            y = (self.servo["tabs"][0] + R["servo_tab"], self.servo["tabs"][1]) if near else None
            for cw, ch, edge in ((R["cable_d"],) * 2 + (5.0,), (9.0, 5.0, 2.4), (9.0, 4.0, 1.9)):
                x = (y[0] + y[1]) / 2 if near else behind + cw / 2
                if min(H(x - cw / 2), H(x + cw / 2)) >= ch + 2 * edge:
                    p.hole(geo.circle(x - xf, my(x), cw / 2) if cw == ch else geo.oval(0, 0, ch, cw)[:, ::-1] + (x - xf, my(x)))
                    r.cable = (x - cw / 2, x + cw / 2)
                    r.busy.append(r.cable)
                    break
            else:
                self.no_cable = True
        if near:                                                 # muescas para las lengüetas del marco del servo (entra desde abajo, ya sin pies)
            for k, (x, sv) in enumerate(self.servo["slots"](r)):
                B.append((x[0], x[1], sv))
                q = sv(float(ip(L, x[0])), float(ip(L, x[1])))
                p.feat(f"servo_{k + 1}", "notch", loc(q), x[1] - x[0], q[1][1] - (q[0][1] + q[3][1]) / 2)
        elif self.lighten(r, p, H, U, L, loc):
            pass
        elif c >= R["light_from"] and r.mat == "balsa":           # aligerado
            a, q = xl + R["light_at"][0] * c, xl + R["light_at"][1] * c
            a = max([a] + [y + R["light_edge"] for _, y in r.busy])
            g = R["light_edge"]
            k = min(4.0, (min(H(a), H(q)) - 2 * g - 1.5) / 2)    # radio de las esquinas
            if k >= 1.5 and q - a > 2 * k + 6:
                x = np.unique(np.r_[np.linspace(a, a + k, 7), np.linspace(a + k, q - k, 8), np.linspace(q - k, q, 7)])
                corner = k - np.sqrt(np.maximum(k * k - np.maximum(np.maximum(a + k - x, x - q + k), 0) ** 2, 0))
                p.hole(geo.tidy(loc(np.r_[np.c_[x, ip(L, x) + g + corner], np.c_[x, ip(U, x) - g - corner][::-1]])))
        foot = lambda a, q: (a, q, lambda y0, y1: [(a, y0), (a, -self.h0), (q, -self.h0), (q, y1)])
        order = lambda Q: sorted(Q, key=lambda q: q[0])
        top, bot, legs = run(up, T), run(dn, order(B)), run(dn, order(B + [foot(*q) for q in feet]))
        front = []
        if root and self.tongued:                                # lengüeta que atraviesa la cuaderna F2
            hf = top[0][1] - bot[0][1]
            h, nm = max(4.0, min(10.0, hf - 1)), (top[0][1] + bot[0][1]) / 2
            front = [(xf, nm + h / 2), (xf - self.le(0) - 8, nm + h / 2), (xf - self.le(0) - 8, nm - h / 2), (xf, nm - h / 2)]
            p.feat("tongue", "tab", loc(front), h, self.le(0) + 8)
            self.tongue = {"part": p, "feat": "tongue", "x0": xf - self.le(0) - 8, "x1": xf, "h": h, "w": 2 * self.ply, "n": nm}
        p.out = geo.ccw(geo.tidy(loc(legs + top[::-1] + front)))
        if not root:
            p.final = geo.ccw(geo.tidy(loc(bot + top[::-1])))
            for a, q in feet:
                e0, e1 = (next(y for x, y in L_ if abs(x - v) < 1e-6) for L_, v in ((legs, a), (legs[::-1], q)))
                p.mark(loc([(a, e0), *[k for k in bot if a + 0.05 < k[0] < q - 0.05], (q, e1)]))
            p.put(self.frame((r.s, xf, 0.0), (0, 1.0, 0), (0, 0, 1.0)))
        else:
            n = lambda x, zz: (0.0, x, zz)
            O = self.S.to_world([[xf, self.ply, self.S.z0]])[0] + (0, 0, self.dz)
            X, Z = (self.S.to_world([[xf + dx, self.ply, self.S.z0 + dq]])[0] + (0, 0, self.dz) - O for dx, dq in ((1, 0), (0, 1)))
            p.put(geo.frame(O, X, Z))
            self.joints.append({"id": "rib_0+rib_0", "kind": "face", "a": {"part": "rib_0", "feat": "back"}, "b": {"part": "rib_0", "feat": "back"}, "theta": 0.0, "glue": "epoxi"})
            p.feat("back", "face", p.out, mate="rib_0", joint="rib_0+rib_0")
        return p

    def rod_holes(self, r, xf):
        """Agujeros de la unión en la costilla r: [(nombre, X, diámetro, contorno)]."""
        if r.i > self.rv:
            return []
        P, d, out = self.P, self.z["rod_d"], []
        tan = P.tan if self.rod_tan is None else self.rod_tan
        for k, x in enumerate(self.z["rod_x"]):
            C = geo.circle(x - xf, self.n0[k] * P.cos, (d + R["rod_play"]) / 2) if r.i == 0 else \
                geo.oval(x - xf, self.n0[k] - r.sm * tan, d + R["rod_play"], d + R["rod_play"] + r.t * abs(tan))
            out.append((f"rod_{k + 1}", x, d, C))
        return out

    def behind(self, r):
        """X hasta donde ocupa la unión por detrás del alma."""
        return self.z["rod_x"][0] + self.z["rod_d"] / 2 if r.i <= self.rv else 0

    def cable_to(self):
        """Última costilla que lleva el paso del cable del servo (−1: ninguna)."""
        return self.servo["i"] if self.servo else -1

    def pack_bays(self):
        """Bahías donde el alma lleva refuerzos (la i va de la costilla i a la i + 1)."""
        return range(self.rv)

    def y_at(self, s):
        return s * self.P.cos

    def prof(self, r):
        """(extradós, intradós, los dos por dentro de la chapa) con los que se dibuja la costilla r."""
        return self.P.faces(r.sm)

    def x_start(self, r):
        """Dónde empieza la costilla por delante."""
        return self.xf(r.sm)

    def feet_at(self, r, feet, near):
        """Los pies de una costilla: [(X0, X1), (X0, X1)]."""
        return feet

    def lighten(self, r, p, H, U, L, loc):
        """Aligerado propio de una familia. True si ya lo ha hecho ella."""
        return False

    def servo_from(self):
        """Desde qué estación se busca sitio para el servo del alerón."""
        return self.ail["in"]

    def servo_back(self, r, q):
        """Hasta dónde puede llegar por detrás el marco del servo entre las costillas r y q, y dónde empieza ahí la chapa de atrás."""
        a, c = self.ail["end"](r.s), self.ail["end"](q.s)
        return min(c, a), min(a, c) - R["te_skin"] - 0.3 if self.ail["skin"] else 9e9

    def x_front(self, r, q, sm):
        """X del centro del alma que manda al colocar el servo entre las costillas r y q."""
        return self.xs(sm)

    # ---------------------------------------------------------------------------------------------- servo del alerón
    def plan_servo(self):
        """Bahía, tamaño y plano del marco del servo tumbado, antes de dibujar las costillas (que llevan sus muescas)."""
        self.servo, self.no_cable = None, False
        if not self.ail:
            return
        P, z, best = self.P, self.z, []
        self.pose, up_h = bs.postura(self.d["wing"]), bs.HUECO["9g"]["alto_pie"]
        mid = (self.ail["s0"] + self.ail["s1"]) / 2
        th, tab = self.ply, R["servo_tab"]
        for r, q in zip(self.ribs[:-1], self.ribs[1:]):
            if r.i < 1 or r.s < self.servo_from() - 1e-6 or q.s > self.ail["out"] + 1e-6 or q.s0 - r.s < R["bay_servo"] - 0.5:
                continue
            lug = self.ctx.get("lug")                            # (cara, estación): hueco donde un biplano pega la oreja del montante; ahí no va el servo
            if lug and abs((r if lug[0] == "out" else q).s - lug[1]) < 1.0:
                continue
            sm = (r.s + q.s0) / 2
            for big in (True, False):
                Lh = (R["servo_hole"] if big else R["servo_hole_s"])[0]
                mf = 6 if big else 4                             # con servo plano, más adelante: ahí el ala es más alta
                x0 = max(self.x_front(r, q, sm) + max(self.ply / 2 + 8 - 6, self.wc / 2 + mf / 3), z["rod_x"][0] + z["rod_d"] / 2 + 3 if r.i < self.rv + self.rod_over else 0)
                x1 = x0 + Lh + mf + 6
                xs = np.linspace(x0, x1, 9)
                low = np.array([ip(P.faces(s)[1], xs) for s in (r.s, q.s0)])
                A = np.c_[np.ones(18), np.tile(xs, 2) - x0, np.repeat([r.s - sm, q.s0 - sm], 9)]
                k = np.linalg.lstsq(A, low.ravel(), rcond=None)[0]
                k[0] += max(0.0, float((low.ravel() - A @ k).max()))      # a ras: nunca asoma por debajo del perfil
                ends, back = self.servo_back(r, q)
                if x1 > back:                                    # llega a la chapa de atrás: el marco va por dentro de ella
                    k[0] += self.e / math.cos(math.atan(k[1])) + 0.05
                top = min(float(ip(P.faces(s)[0], x) - (k[0] + k[1] * (x - x0) + k[2] * (s - sm))) for s in (r.s, q.s0) for x in np.linspace(x0 + mf, x1 - 6, 5))
                H = P.H(sm, P.x_at(sm, 0.42))
                fits = x1 <= ends - 2 and x1 - 6 <= back + 1 and (H >= R["servo_big"] and top >= R["servo_body"] if big else H >= R["servo_min"] - 0.4 and top >= R["servo_body_s"])
                best.append(((0 if big else 1, 0 if sm <= mid + 1e-6 or not big else 1, abs(sm - mid)), fits, dict(i=r.i, r=r, q=q, sm=sm, x0=x0, x1=x1, k=k, big=big, room=top, H=H, hole=Lh, mf=mf)))
        stand = [v for v in best if v[1] and v[2]["big"] and v[2]["room"] >= up_h and v[2]["q"].s0 - v[2]["r"].s >= bs.HUECO["9g"]["orejas"] + 0.5]      # donde cabe uno de pie, atornillado al marco
        up = self.pose == "up" and bool(stand)
        if self.pose == "up" and not up:
            self.ctx["warn"]("info", "De pie, el servo del alerón no cabe en esta ala: su marco sale para ponerlo acostado.")
        good = stand if up else [v for v in best if v[1]]
        if not good:
            self.ctx["warn"]("warn", "En el ala no queda sitio para el servo del alerón: usa el más plano que encuentres y comprueba que cabe antes de cortar.")
            good = [max(best, key=lambda v: (v[2]["x1"] <= self.servo_back(v[2]["r"], v[2]["q"])[0] - 2, v[2]["room"]))] if best else []
            if not good:
                return
        near = [v for v in good if v[2]["big"] and abs(v[2]["sm"] - mid) < 1e-6 + min([abs(u[2]["sm"] - mid) for u in good if u[2]["big"]], default=0)]
        v = self.servo = (near or sorted(good, key=lambda v: v[0]))[0][2]
        if not v["big"]:
            self.ctx["warn"]("info", "El ala es delgada: para los alerones usa servos planos de ala, de 8 mm." if v["room"] >= 8.2 else
                             "El ala es muy delgada: los servos de los alerones tienen que ser de 8 mm o menos, y van muy justos.")
        v["pose"], v["stand"] = "up" if up else "flat", bool(stand)
        v["plane"] = lambda s, x: v["k"][0] + v["k"][1] * (np.asarray(x, float) - v["x0"]) + v["k"][2] * (np.asarray(s, float) - v["sm"])
        cb = math.cos(math.atan(v["k"][1]))

        # las lengüetas, en las dos puntas del marco; en medio quedan el pie de atrás de esas dos costillas y el paso del cable
        v["tabs"] = [v["x0"] + 1.5, v["x1"] - 1.5 - tab]

        def slots(r):
            """[((xa, xb), parche)] de las dos muescas de la costilla r."""
            out = []
            for x in v["tabs"]:
                lean = v["k"][1] * th                            # el marco va inclinado: su cara de arriba queda corrida
                x0, x1 = x - g_ - max(0.0, lean), x + tab + g_ + max(0.0, -lean)
                up = lambda x_, s=r.sm: float(v["plane"](s, x_)) + th / cb + 0.05
                out.append(((x0, x1), lambda y0, y1, x0=x0, x1=x1, up=up: [(x0, y0), (x0, up(x0)), (x1, up(x1)), (x1, y1)]))
            return out
        g_ = R["tab_play"] / 2
        v["slots"], v["cb"] = slots, cb

    def servo_frame(self):
        v = self.servo
        if not v:
            return
        r, q, tab, cb = v["r"], v["q"], R["servo_tab"], v["cb"]
        cs = math.cos(math.atan(v["k"][2]))
        X = lambda x: (x - v["x0"]) / cb
        Y = lambda s: (s - v["sm"]) / cs
        a, c, W = Y(r.s + 0.1), Y(q.s0 - 0.1), X(v["x1"])
        lo, hi = Y(r.s0), Y(q.s)
        T = [(X(x), X(x) + tab / cb) for x in v["tabs"]]
        ring = [(0, a)] + [p for u0, u1 in T for p in ((u0, a), (u0, lo), (u1, lo), (u1, a))] + [(W, a), (W, c)]
        ring += [p for u0, u1 in T[::-1] for p in ((u1, c), (u1, hi), (u0, hi), (u0, c))] + [(0, c)]
        p = self.part("servo_frame", "Marco del servo", "rib", "ply", 3, ring, qty=2, mirror=True, grain="free",
                      where=f"Ala, a {geo.num(round(self.y_at(v['sm']) / 10, 1))} cm del centro, por debajo, entre dos costillas.",
                      how="Entra desde abajo cuando ya cortaste los pies. " + bs.FIJA["up" if v["pose"] == "up" else "flat" if v["big"] else "plano"])
        # hueco del servo y, hacia la punta, el del brazo, si cabe
        x0, x1 = v["mf"] / cb, (v["mf"] + v["hole"]) / cb
        xh = float(self.ail["x"](v["sm"]))                       # (la bisagra: el eje del servo, hacia el lado que deje una varilla de más de 25 mm)
        shaft = lambda u, t: 1.0 if xh - v["x0"] - u * cb - t >= 30.0 else -1.0
        if v["pose"] == "up":
            sz, u = bs.HUECO["9g"], (x0 + x1) / 2
            p.hole(geo.rect(u - sz["ancho"] / 2, -sz["largo"] / 2, u + sz["ancho"] / 2, sz["largo"] / 2))
            for y in (-sz["tornillo"], sz["tornillo"]):            # dónde se atornillan las orejas
                p.mark([(u - 1.5, y), (u + 1.5, y)])
                p.mark([(u, y - 1.5), (u, y + 1.5)])
            p.servo = {"pose": "up", "tipo": "9g", "c": (u, 0.0), "eje": 1.0, "room": v["room"], "stand": True}
            v["y"] = (bs.TIPOS["9g"]["shaft_off"] + bs.BRAZO) * cs + v["sm"]
        else:
            hs = R["servo_hole"][1] if v["big"] else R["servo_hole_s"][1]
            arm = min(7.0, (c - a) - hs - 10.0)
            y0 = -(hs + max(arm, 0)) / 2 if arm >= 3 else -hs / 2
            tipo = "9g" if v["big"] else "8mm"
            hole = bs.silueta(x0, x1, y0, hs, arm if arm >= 3 else 0.0, v["big"])
            p.hole(hole)
            p.servo = {"pose": "flat", "tipo": tipo, "c": ((x0 + x1) / 2, y0 + (0.75 if v["big"] else 0.0) + bs.TIPOS[tipo]["H"] / 2), "eje": shaft((x0 + x1) / 2, bs.TIPOS[tipo]["shaft_off"]), "room": v["room"], "stand": v["stand"]}
            v["y"] = (y0 + hs + max(arm, 0) / 2) * cs + v["sm"]    # donde queda el brazo
        k = v["k"]
        p.put(self.frame((v["sm"], v["x0"], float(k[0])), (0, 1.0, k[1]), (1.0, 0, k[2])))
        for rr, y, yy in ((r, lo, a), (q, c, hi)):
            for i, (u0, u1) in enumerate(T):
                f = p.feat(f"{rr.id}_{i + 1}", "tab", geo.rect(u0, y, u1, yy), tab, yy - y)
                self.glue(p, f, rr.part, rr.part.get(f"servo_{i + 1}"), "tab", "blanca")
        yh = v["y"]
        hx = float(self.ail["x"](yh)) + 9.0                      # el cuerno, por debajo del alerón: su agujero queda a la altura del del brazo
        p.servo.update(world=lambda n: self.world(yh, hx, float(ip(self.P.faces(yh)[1], hx)) + n))
        self.add(p)

    # ---------------------------------------------------------------------------------------------- chapas
    def skin(self, pid, name, side, st, xa, xb, datum, where, how, root=False, te=False):
        """Chapa desarrollada. st = estaciones; xa, xb = X de delante y de atrás en cada una; datum = canto recto («a» delante, «b» atrás), donde la chapa va casi plana;
        root = empieza en el plano Y = 0; te = llega al borde de salida (las dos caras se juntan y se lijan en cuña)."""
        P, e = self.P, self.e
        st, G = np.asarray(st, float), 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 15 if datum == "b" else 11))
        n = max(14 if pid.startswith("skin_d") else 11 if pid.startswith("ail") else 6, int((xb(st[0]) - xa(st[0])) / (4 if pid.startswith("skin_d") else 8)))
        G = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(G)), G)
        A3, B3 = [], []
        lines = {}

        def row(s):
            k = round(float(s), 4)
            if k not in lines:
                C = off(P.faces(s)[0 if side > 0 else 1], e / 2, side)
                x = np.unique(np.r_[xa(s), C[(C[:, 0] > xa(s)) & (C[:, 0] < xb(s)), 0], xb(s)])
                lines[k] = x, np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(ip(C, x))))]
            return lines[k]

        def flat(s, x):
            """(estación, X) → plancha, antes de girarla."""
            xx, a = row(s)
            v = float(np.interp(x, xx, a))
            return (float(s), -xa(s) - v) if datum == "a" else (float(s), -xb(s) + a[-1] - v)
        for i, s in enumerate(st):
            x = xa(s) + (xb(s) - xa(s)) * G
            U, L, Ui, Li = P.faces(s)
            O, I = (U, Ui) if side > 0 else (L, Li)
            o, q = ip(O, x), ip(I, x)
            if te:
                m = (ip(U, x) + ip(L, x)) / 2
                o, q = (np.maximum(o, m + e / 2), np.maximum(q, m)) if side > 0 else (np.minimum(o, m - e / 2), np.minimum(q, m))
            so, si = np.full(len(x), s), np.full(len(x), s)
            if root and i == 0:
                so, si = self.s_root(o), self.s_root(q)
            A3.append(self.world(so, x, o))
            B3.append(self.world(si, x, q))
        s0, s1 = st[0], st[-1]
        if root:
            U = P.faces(s0)[0 if side > 0 else 1]
            first = [(self.s_root(float(ip(U, x)) - side * e / 2), flat(s0, x)[1]) for x in np.linspace(xa(s0), xb(s0), 8)]
        else:
            first = [flat(s0, xa(s0)), flat(s0, xb(s0))]
        front, back = [flat(s, xa(s)) for s in st[1:-1]], [flat(s, xb(s)) for s in st[1:-1]]
        ring = np.array(first + back + [flat(s1, xb(s1)), flat(s1, xa(s1))] + front[::-1])
        a = math.atan2(*(np.subtract(flat(s1, (xa if datum == "a" else xb)(s1)), flat(s0, (xa if datum == "a" else xb)(s0)))[::-1]))
        Q = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        lo = (ring @ Q).min(0)
        fwd = lambda s, x: tuple(np.array(flat(s, x)) @ Q - lo)
        p = self.part(pid, name, "skin", "balsa", self.z["e_size"], qty=2, mirror=True, split="butt", where=where, how=how)
        p.out = geo.ccw(geo.tidy(geo.clean(ring @ Q - lo)))
        p.extra.append(geo.Shell(A3, B3))
        p.at, p.span, p.x_ab, p.side = fwd, (s0, s1), (xa, xb), side
        for r in self.ribs:                                      # dónde pega cada costilla
            s = min(max(r.sm, s0), s1)
            if r.s < s0 - 0.05 or r.s0 > s1 + 0.05:
                continue
            a, c = max(xa(s), r.part.x0), min(xb(s), r.xe)
            if c - a < 2:
                continue
            q = [fwd(s, a), fwd(s, c)]
            p.ref(q)
            C = P.faces(r.sm)[2 if side > 0 else 3]
            f = r.part.feat(pid, "edge", [(a - r.part.x0, ip(C, a)), (c - r.part.x0, ip(C, c))])
            self.glue(r.part, f, p, p.feat(r.id, "face", q), "face", "blanca")
        return self.add(p)

    def extra_st(self):
        """Estaciones de más para las chapas: donde quiebra la planta entre dos costillas."""
        return ()

    def grid(self, s0, s1):
        q = [s for r in self.ribs for s in (r.sm,) if s0 + 6 < s < s1 - 6]
        q = sorted([*q, *(s for s in self.extra_st() if s0 + 6 < s < s1 - 6)]) if self.extra_st() else q
        out = [s0]
        for s in [*q, s1]:
            if s - out[-1] > 6 or s == s1:
                out.append(s)
        return out

    def skins_top(self):
        wet = "Humedece la cara de fuera para que se curve."
        xb = lambda s: self.xs(s) + max(self.wc, self.ribs[1].wn) / 2
        self.xcap = xb
        c1 = self.ribs[self.r1].sm
        self.skin("skin_d_top", "Chapa de arriba, delante", 1, self.grid(0.0, self.Le), self.xf, xb, "b", "Por arriba, del borde de ataque al larguero.", wet, root=True)
        self.te_skins(1)
        self.skin("skin_c_top", "Chapa del centro, arriba", 1, self.grid(0.0, c1), xb, self.xte, "a", "Por arriba, en el centro del ala, detrás del larguero.",
                  "Pégala después de unir las dos mitades.", root=True, te=True)

    def te_skins(self, side):
        nm, up = ("de arriba", "top") if side > 0 else ("de abajo", "bot")
        c1, n = self.ribs[self.r1].sm, 0
        R_ = self.ribs
        free = [r for r in R_ if not r.cut and not r.bare]
        XE = np.array([(r.sm, r.xe) for r in free])
        front = lambda s: float(np.interp(s, XE[:, 0], XE[:, 1])) - R["te_skin"]
        how = "Llega hasta el borde de salida: líjala en cuña por dentro." if side < 0 else "Pégala encima de la de abajo y lija el borde de salida."
        if self.ail:
            A = self.ail
            zones = [(c1, A["rin"].s, False), (A["rin"].s, A["rout"].s0, True), (A["rout"].s0, self.Le, False)]
        else:
            zones = [(c1, self.Le, False)]
        for a, c, cut in zones:
            if c - a < 4 or cut and not self.ail["skin"]:
                continue
            n += 1
            if cut:
                hx = lambda s: float(self.ail["x"](s)) - R["ail_gap"]
                self.skin(f"skin_te_{up}_{n}", f"Chapa {nm}, atrás {n}", side, self.grid(a, c), lambda s: hx(s) - self.b3 - R["te_skin"], hx, "b",
                          "Delante del alerón, sobre el larguero trasero.", "")
            else:
                self.skin(f"skin_te_{up}_{n}", f"Chapa {nm}, atrás {n}", side, self.grid(a, c), front, self.xte, "a", "En el borde de salida.", how, te=True)

    def skins_bot(self):
        rv, c1 = self.ribs[self.rv].sm, self.ribs[self.r1].sm
        wet = "Humedece la cara de fuera para que se curve. Se pega con el ala boca abajo sobre las cunas."
        self.skin("skin_d_bot", "Chapa de abajo, delante", -1, self.grid(rv, self.Le), self.xf, self.xcap, "b", "Por abajo, del borde de ataque al larguero.", wet)
        self.te_skins(-1)
        late = "Pégala después de unir las dos mitades: tapa las varillas."
        self.skin("skin_d0_bot", "Chapa de abajo, delante, centro", -1, self.grid(0.0, rv), self.xf, self.xcap, "b", "Por abajo, cerca del centro.", late, root=True)
        self.skin("skin_c_bot", "Chapa del centro, abajo", -1, self.grid(0.0, c1), self.xcap, self.xte, "a", "Por abajo, en el centro del ala, detrás del larguero.",
                  "Pégala después de unir las dos mitades.", root=True, te=True)

    # ---------------------------------------------------------------------------------------------- larguero trasero y alerón
    def rear(self):
        A = self.ail
        if not A:
            return
        P, t = self.P, self.b3
        cs = math.cos(A["phi"])
        k = 0.1 + (t / 2 * math.tan(abs(A["phi"])) if self.skew else 0.0)
        a, c = A["rin"].s + k, A["rout"].s0 - k
        xm = lambda s: float(A["x"](s)) - R["ail_gap"] - t / 2
        i = 2 if A["skin"] else 0
        up = lambda s: min(float(ip(P.faces(s)[i], xm(s) + k * t / 2)) for k in (-1, 1))
        dn = lambda s: max(float(ip(P.faces(s)[i + 1], xm(s) + k * t / 2)) for k in (-1, 1))
        st = [a, *[r.sm for r in self.ribs if r.cut], c]
        u = lambda s: (s - a) / cs
        p = self.part("rear_spar", "Larguero trasero", "web", "balsa", 3, [(u(s), dn(s)) for s in st] + [(u(s), up(s)) for s in st[::-1]], qty=2, mirror=True, split="butt",
                      where="De pie, detrás de las costillas, delante del alerón.", how="A tope contra las costillas cortadas.")
        M = self.frame((a, xm(a), 0.0), (1.0, math.tan(A["phi"]), 0), (0, 0, 1.0))
        M[:3, 3] -= M[:3, 2] * t / 2
        p.put(M)
        for r in self.ribs:
            if r.cut:
                q = r.part.out[:, 0].max()
                f = r.part.feat("rear", "edge", [(q, dn(r.sm)), (q, up(r.sm))])
                self.glue(r.part, f, p, p.feat(r.id, "face", [(u(r.sm), dn(r.sm)), (u(r.sm), up(r.sm))]), "edge", "blanca")
        for r, s, k in ((A["rin"], a, "a"), (A["rout"], c, "b")):
            f = r.part.feat("rear_" + k, "face", [(xm(s) - r.part.x0, dn(s)), (xm(s) - r.part.x0, up(s))])
            self.glue(p, p.feat("end_" + k, "edge", [(u(s), dn(s)), (u(s), up(s))]), r.part, f, "edge", "blanca")
        self.add(p)
        self.p_rear = p

    def aileron(self):
        """Alerón = cuña cerrada: chapa de abajo, listón de delante inclinado, costillitas en triángulo y chapa de arriba. La bisagra va arriba."""
        A = self.ail
        if not A:
            return
        P, e, s0, s1 = self.P, self.e, A["s0"], A["s1"]
        b = math.radians(R["ail_bevel"])
        sn, cs, tan = math.sin(b), math.cos(b), math.tan(b)
        X = lambda s: float(A["x"](s))
        t = self.b3 * math.sqrt(1 + (math.tan(A["phi"]) * cs) ** 2)      # grosor del listón, medido a lo largo del avión aunque la bisagra vaya en flecha

        def low(s):
            """Dónde empieza la chapa de abajo: tan atrás que al bajar el alerón no toca el larguero."""
            U, L = P.faces(s)[:2]
            x = X(s)
            for _ in range(6):
                x = X(s) + (float(ip(U, X(s))) - float(ip(L, x))) * tan
            return x

        def section(s):
            """El listón en la estación s: esquinas (x, n) de delante abajo, delante arriba, detrás abajo y detrás arriba (ya lijado a ras)."""
            U, _, Ui, Li = P.faces(s)
            nt, q = float(ip(U, X(s))), np.array([low(s), float(ip(Li, low(s)))])
            k = (q[0] - X(s) - (nt - q[1]) * tan) / (cs + sn * tan)      # apoya en el canto de la chapa de abajo
            f0 = q - k * np.array([cs, sn])
            b0 = f0 + t * np.array([cs, sn])

            def rise(a):
                n = a[1]
                for _ in range(30):
                    n = float(ip(Ui, a[0] - (n - a[1]) * tan))
                return np.array([a[0] - (n - a[1]) * tan, n])
            return f0, rise(f0), b0, rise(b0)
        bot = self.skin("ail_bot", "Alerón, chapa de abajo", -1, self.grid(s0, s1), low, self.xte, "a", "Detrás del ala, por abajo.",
                        "Las líneas marcadas van hacia arriba: dicen dónde pega cada cosa. Lija fino, por dentro, el borde de atrás.", te=True)
        # --- costillitas: una en cada extremo, la del cuerno frente al brazo del servo y las demás repartidas
        tr, v = geo.t_real(self.b, "balsa", self.z["rib_size"]), self.servo

        def tri(s):
            """(contorno de la costillita en (x, n), X de su punta de abajo delante, X donde acaba)."""
            _, _, Ui, Li = P.faces(s)
            b0 = section(s)[2]
            g = np.linspace(b0[0], self.xte(s), 400)
            k = np.where(ip(Ui, g) - ip(Li, g) >= 1.5)[0]
            if not len(k):
                return None
            n0, n1 = b0[1], b0[1]
            for _ in range(30):
                n0, n1 = float(ip(Li, b0[0] - (n0 - b0[1]) * tan)), float(ip(Ui, b0[0] - (n1 - b0[1]) * tan))
            xd, xu, x1 = b0[0] - (n0 - b0[1]) * tan, b0[0] - (n1 - b0[1]) * tan, float(g[k[-1]])
            if x1 - xd < 3:
                return None
            c = lambda F, x0: geo.simplify([(x, float(ip(F, x))) for x in np.linspace(x0, x1, 24)])
            return np.vstack([c(Li, xd), c(Ui, xu)[::-1]]), xd, x1
        high = lambda s: P.H(s, section(s)[2][0])
        ribs = []                                                # (estación del medio, ¿la del cuerno?, contorno)
        if min(high(s0), high(s1)) >= R["ail_rib_h"]:
            ends, horn = [s0 + tr / 2, s1 - tr / 2], None
            if v and tri(v["y"]) and np.ptp(tri(v["y"])[0][:, 0]) >= R["ail_horn_l"]:
                horn = v["y"]
                if horn - s0 < 10 + tr / 2:                      # junto a un extremo: es la del extremo
                    horn = ends[0] = s0 + self.ply / 2
                elif s1 - horn < 10 + tr / 2:
                    horn = ends[1] = s1 - self.ply / 2
            fix = sorted({*ends, *([horn] if horn is not None else [])})
            at = [fix[0]]
            for a, c in zip(fix[:-1], fix[1:]):
                n = max(1, math.ceil((c - a) / R["ail_sep"][0 if self.z["e_size"] == 1 else 1] - 1e-6))
                at += [a + (c - a) * k / n for k in range(1, n)] + [c]
            ribs = [(s, s == horn, tri(s)) for s in at]
            ribs = sorted((q for q in ribs if q[2]), key=lambda q: q[1])      # la del cuerno, la última: es de otra madera
        made = []
        for i, (s, horn, (Q, xd, x1)) in enumerate(ribs, start=1):
            pid, nm = ("ail_horn", "Alerón, costillita del cuerno") if horn else (f"ail_rib_{i}", f"Alerón, costillita {i}")
            p = self.part(pid, nm, "ctrl", "ply" if horn else "balsa", 3 if horn else self.z["rib_size"], qty=2, mirror=True, where="Dentro del alerón, de pie sobre su línea.",
                          how="El cuerno se pega a ésta, por debajo, atravesando la chapa." if horn else "La parte alta va delante, contra el listón.")
            x0 = float(Q[:, 0].min())
            p.x0, p.s = x0, s
            p.out = geo.ccw(geo.tidy(Q - (x0, 0)))
            p.put(self.frame((s + p.tr / 2, x0, 0.0), (0, 1.0, 0), (0, 0, 1.0)))
            made.append(self.add(p))
            for a in (s - p.tr / 2, s + p.tr / 2):               # su huella, en la chapa de abajo
                if s0 + 0.8 < a < s1 - 0.8:
                    bot.mark([bot.at(a, xd + 0.3), bot.at(a, x1)])
        # --- listón de delante
        st = self.grid(s0, s1)
        F0, F1, B0, B1 = (np.array([(s, *q) for s, q in zip(st, c)]) for c in zip(*(section(s) for s in st)))
        W = [self.world(*q.T) for q in (F0, F1, B0, B1)]
        sp = self.part("ail_spar", "Alerón, listón de delante", "ctrl", "balsa", 3, qty=2, mirror=True, split="butt", where="Delante del alerón, inclinado entre las dos chapas.",
                       how="Se apoya en el frente de las costillitas. Cuando seque, lija a ras su canto de arriba." if made else "Va inclinado: arriba sale más que abajo. Cuando seque, lija a ras su canto de arriba.")
        eu = (W[0][-1] - W[0][0]) / np.linalg.norm(W[0][-1] - W[0][0])
        ev = W[1][0] - W[0][0]
        ev = ev - eu * (eu @ ev)
        ev /= np.linalg.norm(ev)
        uv = lambda q: np.c_[(q - W[0][0]) @ eu, (q - W[0][0]) @ ev]
        lo, hi = uv(W[0]), uv(W[1])
        sp.out = geo.ccw(geo.tidy(np.vstack([lo, hi[::-1]])))
        d = sp.out.min(0)
        sp.out, lo, hi = sp.out - d, lo - d, hi - d
        sp.extra.append(geo.Shell(np.stack([W[1], W[0]], 1), np.stack([W[3], W[2]], 1)))
        self.add(sp)
        back = lambda s: float(section(s)[2][0]) + (float(section(s)[2][1]) - float(ip(P.faces(s)[3], section(s)[2][0]))) * tan
        line = [bot.at(s, back(s)) for s in st]
        bot.mark(line)
        top = self.skin("ail_top", "Alerón, chapa de arriba", 1, st, X, self.xte, "a", "Detrás del ala, por arriba.",
                        "Pégala la última, con peso encima. Cuando seque, lija a ras el frente y los extremos. Después, cinta de tela por arriba, a lo largo de la bisagra.", te=True)
        bot.group = top.group = "ctrl"
        # --- uniones
        self.glue(sp, sp.feat("bot", "edge", [lo[0], lo[-1]]), bot, bot.feat("spar", "face", [line[0], line[-1]]))
        self.glue(sp, sp.feat("top", "edge", [hi[0], hi[-1]]), top, top.feat("spar", "face", [top.at(s, float(q[1])) for s, q in ((st[0], F1[0]), (st[-1], F1[-1]))]))
        for p, (s, _, (Q, xd, x1)) in zip(made, ribs):
            Ui, Li = P.faces(s)[2:]
            xu = float(Q[-1][0])
            for q, side, k, xa in ((bot, "bot", Li, xd), (top, "top", Ui, xu)):
                f = p.feat(side, "edge", [(xa - p.x0, float(ip(k, xa))), (x1 - p.x0, float(ip(k, x1)))])
                self.glue(p, f, q, q.feat(p.id, "face", [q.at(s, xa), q.at(s, x1)]))
            u = float(np.interp(s, st, lo[:, 0]))
            h = float(np.interp(s, st, hi[:, 1]))
            self.glue(p, p.feat("front", "edge", [(xd - p.x0, float(ip(Li, xd))), (xu - p.x0, float(ip(Ui, xu)))]), sp, sp.feat(p.id, "face", [(u, 0), (u, h)]))
        te = lambda p: geo.arr([p.at(s0, self.xte(s0) - 6), p.at(s1, self.xte(s1) - 6), p.at(s1, self.xte(s1)), p.at(s0, self.xte(s0))])
        self.glue(top, top.feat("te", "face", te(top)), bot, bot.feat("te", "face", te(bot)), "face")
        r = self.p_rear
        hr = float(r.out[:, 1].max())
        self.glue(top, top.feat("hinge", "edge", [top.at(s0, X(s0)), top.at(s1, X(s1))]), r, r.feat("hinge", "edge", [(1.5, hr), (float(r.out[:, 0].max()) - 1.5, hr)]), "edge", "bisagra")
        # --- en la chapa de abajo, el número de cada cosa junto a su línea
        for p, (s, _, (_, xd, x1)) in zip(made, ribs):
            k = 1 if s + 8 < s1 else -1
            bot.notes.append((bot.at(s + k * (p.tr / 2 + 4.0), (xd + x1) / 2), p))
        a, c = sorted(q[0] for q in ribs)[:2] if len(ribs) > 1 else (s0, s1)
        s = (a + c) / 2
        bot.notes.append((bot.at(s, back(s) + 3.5), sp))
        A["pieces"] = [bot.id, *(p.id for p in made), sp.id, top.id]
        if v:
            cm = geo.num(round((v["y"] - s0) / 10, 1))
            bot.how += f" El cuerno va por debajo, a {cm} cm del extremo de dentro, " + (
                "pegado a la costillita de contrachapado." if made and made[-1].id == "ail_horn" else "pegado con epoxi a la chapa y al listón.")

    # ---------------------------------------------------------------------------------------------- listones y varillas
    def bars(self):
        self.caps()
        self.edge()
        self.joiners()

    def caps(self):
        P = self.P
        st = [r for r in self.ribs if r.cap]
        for pid, nm, y in (("cap_top", "Tapa de arriba del larguero", lambda s: self.wt(s) + self.hc / 2), ("cap_bot", "Tapa de abajo del larguero", lambda s: self.wb(s) - self.hc / 2)):
            s0 = self.s_root(y(self.sa)) + self.hc / 2 * P.tan + self.wc / 2 * math.tan(math.radians(abs(P.theta)))      # sin pasar del centro por ninguna esquina
            q = geo.Stick(pid, nm, self.cap_mat, [self.world(s, self.xs(s), y(max(s, self.sa))) for s in [s0, *[r.sm for r in st[1:-1]], st[-1].s]], sec=[self.hc, self.wc], qty=2, both=True,
                          group="spar", where="En las muescas de las costillas, tocando el alma.")
            self.sticks.append(q)
            for r in st:
                self.glue(r.part, r.part.get(pid), q, None, "notch", "blanca" if self.cap_mat == "pine" else "epoxi")

    def edge(self):
        """Borde de ataque: el listón que se compra y, para la vista 3D, ya lijado."""
        P = self.P
        fr = [r.s for r in self.ribs[1:]]
        hh = max(float(ip(P.faces(s)[0], self.xf(s)) - ip(P.faces(s)[1], self.xf(s))) for s in [0.0, *fr]) + 1
        ww = max(self.le(s) for s in [0.0, *fr]) + 1
        T = geo.DATA["strips"]["in" if self.b["units"] == "in" else "mm"]
        pick = lambda v: next((q for q in T if q >= v - 1e-6), None)
        n = 1 if pick(hh) else math.ceil(hh / T[-1])
        h, w = pick(hh / n), pick(ww)
        A3, B3 = [], []
        g = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi / 2, 9))
        g = g / g[-1]
        for s in [self.ply / P.cos, *fr]:
            x = P.x_le(s) + self.le(s) * g ** 1.3
            U, L = P.faces(s)[:2]
            u, l = ip(U, x), np.minimum(ip(L, x), ip(U, x))
            A3.append(self.world(np.maximum(s, self.s_root(u, self.ply)) if s < fr[0] else s, x, u))
            B3.append(self.world(np.maximum(s, self.s_root(l, self.ply)) if s < fr[0] else s, x, l))
        mid = lambda s: float(ip(P.faces(s)[0], self.xf(s)) + ip(P.faces(s)[1], self.xf(s))) / 2
        q = geo.Stick("le", "Listón del borde de ataque", "balsa", [self.world(s, self.xf(s) - w / 2, mid(s)) for s in [self.ply / P.cos, *fr]], sec=[h, w], qty=2 * n, both=True, group="le",
                      where="Delante de las costillas. Se lija redondo con las plantillas." + (f" Pega {n}, uno encima de otro." if n > 1 else ""), shape=[geo.Shell(A3, B3)])
        self.sticks.append(q)
        for r in self.ribs[1:]:
            C = P.faces(r.sm)
            self.glue(r.part, r.part.feat("le", "edge", [(0, ip(C[3], r.part.x0)), (0, ip(C[2], r.part.x0))]), q, None, "edge", "blanca")

    def joiners(self):
        P, S, z = self.P, self.S, self.z
        self.rod_sticks = []
        Y = z["reach"] * P.cos
        for k, x in enumerate(z["rod_x"]):
            zz = S.z0 + self.n0[k] * P.cos
            e = [S.to_world([[x, y, zz]])[0] + (0, 0, self.dz) for y in (-Y, Y)]
            tube = z.get("rod_in")
            q = geo.Stick(f"rod_{k + 1}", f"Tubo de unión {k + 1}" if tube else f"Varilla de unión {k + 1}", "tube" if tube else "carbon", e, d=z["rod_d"], d_in=tube or 0.0, group="rod",
                          where=("Detrás" if k == 0 else "Delante") + " del alma: une las dos mitades del ala. Con epoxi a lo largo del refuerzo; rellena el hueco con una tira de balsa.")
            self.sticks.append(q)
            self.rod_sticks.append(q)
            for r in self.ribs[:self.rv + 1]:
                self.glue(r.part, r.part.get(f"rod_{k + 1}"), q, None, "rod", "epoxi")

    # ---------------------------------------------------------------------------------------------- centro, punta, plantillas y cunas
    def clamp(self):
        """Placa donde aprietan los tornillos del ala, entre las dos últimas costillas del centro (§3.7)."""
        P, t = self.P, self.ply
        a, c = self.ribs[self.r1 - 1], self.ribs[self.r1]
        s0 = self.s_root(0.0, self.ply) if a.i == 0 else a.s
        sm = (s0 + c.s0) / 2
        hw, up = R["clamp_w"] / 2, self.z["mode"] == "alta"
        H = lambda x: min(P.H(s, x) for s in (0.0, c.s0))
        g = np.arange(P.x_at(sm, R["bolt_at"]), P.x_at(sm, 0.5), -0.5)
        x = next((x for x in g if H(x) >= R["bolt_h"] and H(x + hw) >= t + 0.4 and x + hw < min(a.xe, c.xe) - 0.5), None)
        if x is None:
            self.ctx["warn"]("warn", "El ala es muy delgada por detrás: no cabe la placa de los tornillos.")
            self.bolts = []
            return
        i = 2 if up else 3
        q = [(s, v) for s in (max(s0, 1.0), c.s0) for v in np.linspace(x - hw, x + hw, 5)]
        nn = np.array([ip(P.faces(s)[i], v) for s, v in q])
        A = np.c_[np.ones(len(q)), [k[0] - sm for k in q], [k[1] - x for k in q]]
        K = np.linalg.lstsq(A, nn, rcond=None)[0]
        r = nn - A @ K
        K[0] += float(r.min()) - 0.05 if up else float(r.max()) + 0.05        # pegada por dentro a la chapa del lado de la cabeza
        cb, cs = math.cos(math.atan(K[2])), math.cos(math.atan(K[1]))
        n = float(K[0]) + (-t / 2 if up else t / 2)
        lo = [self.s_root(n + d_, self.ply) + 0.1 if a.i == 0 else a.s + 0.1 for d_ in (-t, t)]
        u0, u1 = (max(lo) - sm) / cs, (c.s0 - 0.1 - sm) / cs
        p = self.part("clamp_plate", "Placa de los tornillos del ala", "rib", "ply", 3, geo.rect(u0, -hw / cb, u1, hw / cb), qty=2, mirror=True, grain="free",
                      where="En el centro del ala, atrás, entre dos costillas.", how="Pégala con epoxi. Taladra el agujero a través de las chapas cuando el ala esté cerrada.")
        p.hole(geo.circle(0, 0, R["bolt_d"] / 2))
        M = self.frame((sm, x, float(K[0])), (1.0, 0, K[1]), (0, -1.0, -K[2]))
        if up:
            M[:3, 3] -= M[:3, 2] * p.tr
        p.put(M)
        for r, u, k in ((a, u0, "a"), (c, u1, "b")):
            y = float(K[0] + (-t if up else 0))
            f = r.part.feat("clamp_" + k, "face", geo.rect(x - hw - r.part.x0, y, x + hw - r.part.x0, y + t))
            self.glue(p, p.feat("end_" + k, "edge", [(u, -hw), (u, hw)]), r.part, f, "edge", "epoxi")
        self.add(p)
        B = [self.world(sm, x, float(ip(P.faces(sm)[j], x))) for j in (1, 0)]
        self.bolts = [{"X": float(B[0][0]), "Y": float(B[0][1]), "z0": float(B[0][2]), "z1": float(B[1][2])}]
        self.bolt_sx = (sm, x)

    def holes_center(self):
        """En las chapas del centro: los agujeros de los tornillos y el del cable del servo, que baja (o sube) al cuerpo."""
        up = self.z["mode"] == "alta"
        by = {p.id: p for p in self.parts}
        for k in ("skin_c_top", "skin_c_bot"):
            if self.bolts:
                p = by[k]
                p.hole(geo.circle(*p.at(*self.bolt_sx), R["bolt_d"] / 2))
        if self.cable_to() > 0:
            p, r = by["skin_c_bot" if up else "skin_c_top"], self.ribs[1]
            sm = (self.ply + r.s0) / 2
            x = max(self.xcap(sm), self.z["rod_x"][0] + self.z["rod_d"] / 2) + 4 + R["cable_d"] / 2
            p.hole(geo.circle(*p.at(sm, x), R["cable_d"] / 2))
            self.cable_out = tuple(float(q) for q in self.world(sm, x, float(ip(self.P.faces(sm)[1 if up else 0], x))))

    def tip_curve(self, xl, c):
        """La punta redonda vista desde arriba: (X del borde de delante, cuerda, estación). La curva de verdad: la del diseño son 6 puntos unidos por rectas."""
        P, S, W, e = self.P, self.S, self.d["wing"], self.P.L - self.P.Le
        u = np.sin(np.linspace(0, np.pi / 2, 26))
        cl, xo = c + (W["tip_chord"] - c) * u, (xl - S.x0) + (W["sweep"] - (xl - S.x0)) * u
        cc = cl * (0.35 + 0.65 * np.sqrt(np.maximum(1 - u * u, 0)))
        return S.x0 + xo + 0.4 * (cl - cc), cc, P.Le + u * e

    def tip(self):
        P, S, r, t = self.P, self.S, self.ribs[-1], self.b3
        U, L = P.faces(P.Le)[:2]
        xl, c = P.x_le(P.Le), P.chord(P.Le)
        if not self.round:                                       # segunda costilla, con el perfil entero: tapa los cantos de chapas y listones
            x = np.linspace(xl + 0.2, xl + c, 400)
            x1 = float(x[np.where(ip(U, x) - ip(L, x) >= 1.0)[0][-1]])
            x0 = xl + 0.004 * c
            p = self.part("tip_rib", "Tapa de la punta", "rib", self.tip_mat, 3, qty=2, mirror=True, where="Pegada por fuera a la última costilla.", how="Tapa los cantos de las chapas. Líjala redonda por fuera.")
            p.out = geo.ccw(geo.tidy(np.array(run([(x0, x1, L)]) + run([(x0, x1, U)])[::-1]) - (x0, 0)))
            p.x0 = x0
            p.put(self.frame((self.Le + p.tr, x0, 0.0), (0, 1.0, 0), (0, 0, 1.0)))
            o = r.part.x0 - x0
            self.glue(p, p.feat("face", "face", r.part.final + (o, 0)), r.part, r.part.feat("tip", "face", r.part.final), "face", "blanca")
            self.add(p)
            return
        zl, zt = float(ip(U, xl) + ip(L, xl)) / 2, float(ip(U, xl + c) + ip(L, xl + c)) / 2      # por la cuerda, del borde de ataque al de salida
        k = (zt - zl) / c
        x = np.linspace(xl + 0.06 * c, xl + 0.9 * c, 30)
        up = max(0.0, float((ip(L, x) - (zl + k * (x - xl)) + t / 2).max()))                    # que no asome por debajo
        n = lambda x: zl + up + k * (np.asarray(x, float) - xl)
        xa, cc, st = self.tip_curve(xl, c)
        cb = math.cos(math.atan(k))
        Q = np.r_[np.c_[(xa - xl) / cb, st - P.Le], np.c_[(xa + cc - xl) / cb, st - P.Le][::-1]]
        p = self.part("tip_plate", "Punta del ala", "rib", "balsa", 3, qty=2, mirror=True, split="butt", where="Tumbada, pegada a la última costilla.", how="Lija el borde redondo.")
        p.out = geo.ccw(geo.tidy(Q))
        M = self.frame((P.Le, xl, float(n(xl))), (0, 1.0, k), (1.0, 0, 0))
        M[:3, 3] -= M[:3, 2] * t / 2
        p.put(M)
        self.glue(p, p.feat("root", "edge", [(0, 0), (c / cb, 0)]), r.part, r.part.feat("tip", "face", [(xl - r.part.x0, n(xl)), (xl + c - r.part.x0, n(xl + c))]), "edge", "blanca")
        self.add(p)
        for i, f in enumerate((0.27, 0.55), start=1):            # cartabones: mantienen la placa a escuadra y dan forma a la lámina
            x = xl + f * c
            y0 = float(n(x)) + t / 2 / cb + 0.05
            h = min(float(ip(U, x + q * t / 2)) for q in (-1, 1)) - y0
            reach = float(st[(xa + 3 < x) & (x < xa + cc - 3)].max()) - P.Le - 3
            if h < 3 or reach < 8:
                continue
            g = self.part(f"tip_gusset_{i}", f"Cartabón de la punta {i}", "rib", "balsa", 3, [(0, 0), (reach, 0), (reach, 0.8), (0.8, h), (0, h)], qty=2, mirror=True,
                          where="De pie sobre la punta, contra la última costilla.")
            M = self.frame((P.Le, x, y0), (1.0, 0, 0), (0, 0, 1.0))
            M[:3, 3] -= M[:3, 2] * t / 2
            g.put(M)
            self.glue(g, g.feat("base", "edge", [(0, 0), (reach, 0)]), p, p.feat(f"gusset_{i}", "face", [((x - xl) / cb, 0), ((x - xl) / cb, reach)]), "edge", "blanca")
            self.glue(g, g.feat("rib", "edge", [(0, 0), (0, h)]), r.part, r.part.feat(f"gusset_{i}", "face", [(x - r.part.x0, y0), (x - r.part.x0, y0 + h)]), "edge", "blanca")
            self.add(g)

    def gauges(self):
        P = self.P
        for i, r in enumerate((self.ribs[self.r1], self.ribs[-1]), start=1):
            U, L = P.faces(r.sm)[:2]
            xl = P.x_le(r.sm)
            x1 = xl + max(18.0, 0.12 * P.chord(r.sm))
            g = xl + (x1 - xl) * np.linspace(0, 1, 40) ** 2
            u, l = ip(U, g), ip(L, g)
            y0, y1, x0 = l.min() - 10, u.max() + 10, xl - 12
            Q = [(x1, u[-1]), (x1, y1), (x0, y1), (x0, y0), (x1, y0), *np.c_[g, l][::-1], *np.c_[g, u][1:-1]]
            p = self.part(f"gauge_le_{i}", f"Plantilla del borde de ataque {i}", "gauge", "ply", 3, grain="free", where="No va en el avión: es para lijar.",
                          how=f"Lija el listón de delante hasta que la plantilla entre. Es la {'de junto al cuerpo' if i == 1 else 'de la punta'}.")
            p.out = geo.ccw(geo.tidy(np.array(Q) - (x0, 0)))
            p.x0 = x0
            p.put(self.frame((r.s, x0, 0.0), (0, 1.0, 0), (0, 0, 1.0)), both=False)
            self.add(p)

    def cradles(self):
        P = self.P
        k = [self.r1, (self.r1 + len(self.ribs) - 1) // 2, len(self.ribs) - 1]
        top = max(float(P.faces(self.ribs[i].sm)[0][:, 1].max()) for i in k) + R["cradle_h"]
        self.n_cradle = top
        out = []
        for j, i in enumerate(k, start=1):
            r = self.ribs[i]
            sm = r.s - self.b3 / 2
            U = P.faces(sm)[0]
            x0, x1 = (P.x_at(sm, f) for f in R["cradle_at"])
            p = self.part(f"cradle_{j}", f"Cuna {j}", "gauge", "balsa", 3, where=f"No va en el avión. Debajo de la costilla {i}, con el ala boca abajo.",
                          how="De pie sobre la mesa, sujeta con dos tacos. Para la otra mitad del ala, dale la vuelta.")
            p.out = geo.ccw(geo.tidy(np.array(run([(x0, x1, U)]) + [(x1, top), (x0, top)]) - (x0, 0)))
            p.x0, p.rib = x0, i
            p.put(self.frame((r.s, x0, 0.0), (0, 1.0, 0), (0, 0, 1.0)), both=False)
            out.append(p)
        self.add(*out)

    # ---------------------------------------------------------------------------------------------- todo, en orden de armado
    def make(self):
        self.packs = []
        self.rods()
        self.plan_servo()
        for r in self.ribs:
            self.rib(r)
        self.web()
        self.add(self.p_web)
        self.add(*[r.part for r in self.ribs])
        self.add(*self.packs)
        self.rear()
        self.skins_top()
        self.cradles()
        self.servo_frame()
        self.skins_bot()
        self.clamp()
        self.tip()
        self.aileron()
        self.gauges()
        self.bars()
        self.holes_center()
        if self.no_cable:
            self.ctx["warn"]("info", "El ala es delgada: el cable del servo pasa por fuera de algunas costillas. Hazle una muesca pequeña con el cúter.")
        last = ("tip", "skin_c", "skin_d0", "clamp")             # lo que se pega después de unir las semialas, al final
        key = lambda p: 1 if p.id.startswith(last) else 2 if p.group == "ctrl" else 3 if p.group == "gauge" and not p.id.startswith("cradle") else 0
        self.parts.sort(key=key)
        return self.parts, self.sticks, self.joints, self.info()

    def face(self, X, Y, up=True):
        """Z del avión de la cara de fuera del ala (ya con dz y diedro) en (X, Y): para el asiento del cuerpo."""
        P, X = self.P, np.asarray(X, float)
        U, L = P.faces(abs(Y) / P.cos)[:2]
        C = (U if up else L).copy()                              # en el borde de salida, el grueso de las dos chapas ya lijadas
        m, e = (C[:, 1] + (ip(L, C[:, 0]) if up else ip(U, C[:, 0]))) / 2, self.e / 2
        C[:, 1] = np.maximum(C[:, 1], m + e) if up else np.minimum(C[:, 1], m - e)
        Q = self.world((abs(Y) + C[:, 1] * P.sin) / P.cos, C[:, 0], C[:, 1])
        o = np.argsort(Q[:, 0], kind="stable")
        return np.interp(X, Q[o, 0], Q[o, 2])

    def info(self):
        z, S, A, P = self.z, self.S, self.ail, self.P
        up = z["mode"] != "alta"
        t = self.tongue
        T = S.to_world([[t["x0"], 0, S.z0 + t["n"]], [t["x1"], 0, S.z0 + t["n"]]]) + (0, 0, self.dz)
        X = np.linspace(S.x0, S.x0 + S.cr, 60)
        g = {k: v for k, v in t.items() if k not in ("n", "x0", "x1")}
        out = {"mode": z["mode"], "dz": z["dz"], "yc": z["yc"], "e": self.e, "x_le": S.x0, "x_te": S.x0 + S.cr, "face": self.face,
               "seat": np.c_[X, self.face(X, z["yc"], up)].tolist(), "tongue": dict(g, x0=float(T[0, 0]), x1=float(T[1, 0]), z=float((T[0, 2] + T[1, 2]) / 2)),
               "bolts": self.bolts, "rods": [{"x": float(q.P[0][0]), "z": float(q.P[0][2]), "y": float(q.P[1][1]), "d": q.d} for q in self.rod_sticks],
               "ribs": [r.part for r in self.ribs], "stations": [r.s for r in self.ribs], "r1": self.r1, "rv": self.rv, "web_last": self.kw, "cap_last": self.kc,
               "table": -self.h0, "cradle": self.n_cradle, "panel": P, "lift": self.d["wing"]["span"] * P.sin, "cable": getattr(self, "cable_out", None),
               "servo": {"xyz": self.world(self.servo["sm"], (self.servo["x0"] + self.servo["x1"]) / 2, float(self.servo["k"][0])).tolist(), "big": self.servo["big"],
                         "room": round(self.servo["room"], 1), "ribs": (self.servo["i"], self.servo["i"] + 1)} if self.servo else None}
        if A:
            hs = [(s, float(A["x"](s))) for s in (A["s0"], A["s1"])]
            out["aileron"] = {"hinge": [self.world(s, x, float(ip(P.faces(s)[0], x))).tolist() for s, x in hs], "pieces": A["pieces"], "skin": A["skin"], "s": (A["s0"], A["s1"])}
        return out


def build(d, b, S, F, ctx):
    """Piezas del ala. d = diseño normalizado; b = balsa_params; S = ac.surfaces(d); F = ac.make_fus(d); ctx = fb._ctx() + {raw, acro, size}.
    ctx["size"] = lo que devolvió size(). Devuelve (parts, sticks, joints, info); lo que trae info está en §4.3 de la especificación."""
    w = _Wing(d, b, S, F, ctx)
    out = w.make()
    if w.ail:
        ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 1, "text": "Cinta de tela para las bisagras"})
    ctx["buy"].append({"kind": "glue", "mat": None, "t": None, "size": None, "qty": 1, "text": "Tira de fibra de vidrio de 40 mm para la unión del ala"})
    return out
