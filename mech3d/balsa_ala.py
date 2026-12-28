"""BALSA: lo que comparten las alas nuevas (encargo A de docs/avion/specs/balsa_todos.md). Amplía `balsa_wing._Wing` sin cambiarla.

`Panel`    el panel de siempre, pero el larguero va por la línea recta que se le diga y se sabe dónde acaban las costillas (antes de una punta en flecha o de una elíptica).
`Ala`      la semiala de siempre con: larguero en flecha, costillas donde quiebra la planta, listón del borde de ataque por tramos, costillas pedidas por otros
           (góndolas, vigas, derivas) y puntas de bloque. Sigue unida en el centro.
`Suelta`   una semiala que empieza en una costilla (la «raíz») y se ensarta en un tubo de carbono o se une a otro tramo con alambres.
`largo_*`  la familia «peine_largo»: el ala de hoy con tapas de carbono y tubos cuando el pino y las varillas no bastan.
Nadie ha cortado ni volado nada de esto. Sólo biblioteca estándar y numpy: corre igual en el navegador.
"""
import math

import numpy as np

from mech3d import aircraft as ac, balsa_calc as bc, balsa_geo as geo, balsa_sheets as sh, balsa_wing as bw
from mech3d.balsa_wing import ip

R = geo.RULES
rad, deg = math.radians, math.degrees
A = {                                                           # [D] se afinan cuando alguien corte
    "bay0": 40.0,                                               # primera bahía de una semiala suelta: ahí van la tuerca y el pasador
    "near": 14.0,                                               # dos costillas más juntas que esto se quedan en una
    "le_max": 12.0,                                             # fondo máximo del listón del borde de ataque
    "pin": 4.0, "pin_in": 12.0, "nuts": ((4, 5.6, 4.3), (3, 4.2, 3.3)),        # pasador, lo que entra en el cuerpo, y tornillo de nailon: (M, agujero de su tuerca de garra, agujero de paso); el de 3, si no cabe el de 4
    "arm": (60.0, 0.12, 0.32),                                  # lo que entra el tubo en el ala: mínimo en mm y en envergaduras, y máximo en semialas
    "twist": 0.10,                                              # momento de torsión: la carga del ala por este trozo de cuerda (perfil, alerón y larguero corrido)
}


# ------------------------------------------------------------------------------------------------------------ el panel
class Panel(bw.Panel):
    """at = (parte de cuerda en la raíz, en la última costilla) por donde pasa el larguero, o x = X fija (a escuadra con el cuerpo); le = Y de la última costilla."""

    def __init__(self, S, e, at=None, x=None, le=None, sa=0.0):
        super().__init__(S, e)
        w = S.p
        if le is not None:
            self.Le = le / self.cos
        elif w.get("tip") == "raked" and w.get("shape") != "elliptic":
            self.Le = (S.L - ac.tip_len(w)) / self.cos
        self.sa = sa
        f = at or (R["spar_at"],) * 2
        a, b = (x, x) if x is not None else (self.x_at(sa, f[0]), self.x_at(self.Le, f[1]))
        self.x_spar = lambda s: a + (b - a) * (np.asarray(s, float) - sa) / (self.Le - sa)
        self.theta = deg(math.atan2(b - a, self.Le - sa))

    def kinks(self):
        """Estaciones donde quiebra la planta (el borde de delante o el de atrás), antes de la última costilla."""
        N = self.S.nodes
        out = []
        for p, q, r in zip(N[:-2], N[1:-1], N[2:]):
            a = [(k[1][2] + i * k[1][1] - k[0][2] - i * k[0][1]) / max(k[1][0] - k[0][0], 1e-6) for k in ((p, q), (q, r)) for i in (0, 1)]
            if max(abs(a[2] - a[0]), abs(a[3] - a[1])) > 0.02 and q[0] / self.cos < self.Le - 1:
                out.append(q[0] / self.cos)
        return out


def mean_chord(S):
    N = S.nodes
    return sum((q[0] - p[0]) * (p[1] + q[1]) / 2 for p, q in zip(N[:-1], N[1:])) / S.L


def loads(d, acro):
    """(kg, g, momento en el centro) de un ala."""
    W = d["mass"]["target_g"] / 1000
    n = float(acro) if acro and acro is not True else R["load_n_acro"] if acro else R["load_n"]
    return W, n, bc.root_moment(W, n, d["wing"]["span"])


def skin_size(d):
    a = ac.get_airfoil(d["wing"]["airfoil"])
    tc, span = float((a["zu"] - a["zl"]).max()), d["wing"]["span"]
    return tc, 1 if span <= 1000 or tc < 0.105 and span <= 1700 else 1.5


def torsion(P, S, W, n, e, s=None):
    """Parte de lo que aguanta la caja del borde de ataque a torsión: τ = T/(2·área·chapa), T = media carga del ala × 0,10 de la cuerda media."""
    s = P.sa if s is None and hasattr(P, "sa") else s or 0.0
    U, L = P.faces(s)[:2]
    x = np.linspace(P.x_le(s), float(P.x_spar(s)), 40)
    box = float(np.trapezoid(ip(U, x) - ip(L, x), x))
    return bc.lift(W, n) / 2 * A["twist"] * mean_chord(S) / (2 * max(box, 1.0) * e) / bc.LIM["balsa"]["shear"]


def servo_room(d, P):
    """Alto del ala donde iría el servo del alerón (lo mismo que mira balsa_wing.size), o None si no lleva."""
    q = d["wing"].get("ailerons") or {}
    if not q.get("on"):
        return None
    return max(P.H(t * P.L, P.x_at(t * P.L, 0.42)) for t in np.linspace(q["start"], min(q["end"], P.Le / P.L), 9))


def base(d, S, F, b, acro, P, tc, e_size, rib=None):
    """Lo primero de unas cuentas: el dict que esperan `_Wing` y los demás."""
    W, n, Mr = loads(d, acro)
    sit = bw.seat(S, F) if F is not None else {"mode": "alta", "dz": 0.0, "g": 0.0, "left": 40.0, "yc": 0.0, "top": 0.0, "bot": 0.0}
    span = d["wing"]["span"]
    z = {"W": W, "tc": tc, "n": n, "Mr": Mr, "e": P.e, "e_size": e_size, "rib_size": rib or (2 if mean_chord(S) < 240 else 3), "tw": geo.t_real(b, "ply", 3), "panel": P, "theta": P.theta, "bad": None, "use": {}, **sit}
    z["pitch"] = min(max(40 + 0.02 * span, R["rib_sep"][0]), R["rib_sep_thin"] if e_size == 1 else R["rib_sep"][1])
    return z


def caps(z, P, S, b, M, s0=0.0, least=R["web_reach"], web=None):
    """Las tapas del larguero: primero pino; si no llega, carbono. Pone cap, cap_mat, web_end y su cuenta; devuelve False si no hay manera."""
    for mat in ("pine", "carbon"):
        q, H0 = bw.caps_for(P, M, z["e"], S.cr, b, mat, s0, web, firm=True)
        if q and (q[2] - s0) / (P.Le - s0) >= least:
            z.update(cap=q[:2], cap_mat=mat, web_end=q[2], h_web=H0 - 2 * q[0])
            z["use"]["larguero"] = bw.need_cap(z, H0, M, z["e"], S.cr, True)
            if web:
                z["web_min"] = web
            return True
    z["bad"] = ("web" if q or H0 - 2 < R["web_min"] else "spar", round(H0, 1))
    return False


def rod_line(P, x, D, s0, s1, tan):
    """(altura n0 del eje, madera que queda) de una varilla o tubo de diámetro D en la X del avión `x`, entre las estaciones s0 y s1, que va por n = n0 − s·tan.
    Centrado entre las dos caras de dentro; se mide en todo su arco, no sólo en el eje (como balsa_wing._Wing.rods)."""
    a, r = np.radians([-60, -30, 0, 30, 60]), D / 2
    F = [(s, P.faces(s)) for s in np.linspace(s0, s1, 7)]
    hi = min(float((ip(f[2], x + r * np.sin(a)) - r * np.cos(a)).min()) + s * tan for s, f in F)
    lo = max(float((ip(f[3], x + r * np.sin(a)) + r * np.cos(a)).max()) + s * tan for s, f in F)
    return (lo + hi) / 2, (hi - lo) / 2


# ------------------------------------------------------------------------------------------------------------ costillas más largas que la máquina
OVER = 40.0                                                     # largo del cubrejuntas de una costilla partida


def split_long(p, U, U2, model, b, ctx):
    """Una costilla que no cabe: corte recto lejos del alma, de los agujeros y de los pies, y un cubrejuntas de contrachapado de 40 mm por una cara (balsa_sheets.SPLITS)."""
    x0, x1 = p.out[:, 0].min(), p.out[:, 0].max()
    no = [(h[:, 0].min(), h[:, 0].max()) for h in p.holes] + [(f.pts[:, 0].min(), f.pts[:, 0].max()) for f in p.feats if f.kind in ("slot", "notch", "tab") or f.id.startswith(("rear", "clamp", "double"))]
    no += [(geo.arr(q)[:, 0].min(), geo.arr(q)[:, 0].max()) for q, _ in p.marks] + list(getattr(p, "keep", ()))
    P = p.out if p.final is None else p.final
    for W, gap in ((U, OVER / 2 + 1.5), (U2, OVER / 2 + 1.5), (U, 8.0), (U2, 8.0)):
        if x1 - x0 <= W[0] and np.ptp(p.out[:, 1]) <= W[1]:
            return [(p.out, p.holes, p.marks)], []
        cs = sh._places(x0, x1, W[0], 0.0, lambda X: np.all([(X < a - gap) | (X > c + gap) for a, c in no], axis=0))
        if cs is not None and np.ptp(p.out[:, 1]) <= W[1] and np.diff([x0, *cs, x1]).min() >= 60:      # (sin trocitos: antes, un trozo de plancha más largo)
            break
    else:
        return None
    comps, new = [(p.out, p.holes, p.marks)], []
    for i, c in enumerate(cs, start=1):
        comps = sh._apply(comps, [(c, p.out[:, 1].min() - 3), (c, p.out[:, 1].max() + 3)])
        l = min([OVER / 2, *(max(a - c, c - e) - 0.5 for a, e in no if max(a - c, c - e) < OVER / 2)])
        g = np.linspace(c - l, c + l, 7)
        Y = [sh._cross_y(P, x) for x in g]
        k = geo.BPart(f"{p.id}_splice_{i}", f"Cubrejuntas de {p.name[:1].lower() + p.name[1:]}", p.group, "ply", 3, b, [(x, y[0] + 0.6) for x, y in zip(g, Y)] + [(x, y[-1] - 0.6) for x, y in zip(g[::-1], Y[::-1])],
                      qty=p.qty, mirror=p.mirror, grain="free", where="Sobre el corte de la costilla, por una cara.", how="Pega primero los trozos, de canto, sobre una mesa plana; luego el cubrejuntas, con epoxi.")
        k.pre = p.pre
        T = np.eye(4)
        T[2, 3] = -k.tr if p.id.endswith(("rib_0", "rib_r")) else p.tr      # por la cara que da a la punta en la raíz (la otra va contra algo); en las demás, por la otra
        for s, M in [q for q in p.place if q[0] != "L"][:1]:
            k.put(M @ T, both=s == "R")
        new.append(k)
    return comps, new


sh.SPLITS["larga"] = split_long


# ------------------------------------------------------------------------------------------------------------ la semiala
class Ala(bw._Wing):
    """La semiala de siempre, unida en el centro, con todo lo que le faltaba para las formas nuevas."""
    union, rod_over = "asiento", 1
    flush = False                                               # la última costilla llega justo al final, sin tapa (contra otro tramo)
    curved = False                                               # planta curva: la punta es una placa que sigue la curva, no un bloque
    le_name = "Listón del borde de ataque"

    def __init__(self, d, b, SS, F, ctx):
        P = ctx["size"]["panel"]
        self.skew = abs(P.theta) >= 1.5
        self.knee = P.L - P.Le > 6 and SS["wing"].p.get("tip") != "round" and not self.curved
        super().__init__(d, b, SS, F, ctx)

    def make_panel(self):
        return self.z["mk"](self.e)

    def rib(self, r):
        p = super().rib(r)
        p.split = "larga"
        self.keep(r)
        return p

    def keep(self, r):
        """Lo que ocupan contra la costilla el alma y sus refuerzos: por ahí no se parte."""
        th = rad(abs(self.P.theta))
        k = 1.5 * self.ply / math.cos(th) + 3 * math.tan(th) + 1.0
        r.part.keep = [(self.xs(r.sm) - k - r.part.x0, self.xs(r.sm) + k - r.part.x0)]

    def to_panel(self, Q):
        """Punto del avión (lado derecho) → (s, x, n) del panel: lo contrario de `world`."""
        P = self.P
        x, y, z = (float(q) for q in self.S.to_flat(np.array([Q], float) - (0, 0, self.dz))[0])
        return y * P.cos + (z - self.S.z0) * P.sin, x, -y * P.sin + (z - self.S.z0) * P.cos

    def prof(self, r):
        """El contorno que cabe en las dos caras de la costilla: con mucha flecha cambia de una a otra, y si no, asomaría por la chapa."""
        a, c = self.P.faces(max(r.s0, 0.0)), self.P.faces(r.s)
        if r.i == 0 and not self.sa or not self.steep():
            return self.P.faces(r.sm)
        g = np.unique(np.r_[a[0][:, 0], c[0][:, 0]])
        g = g[(g >= max(a[0][0, 0], c[0][0, 0]) - 0.01) & (g <= min(a[0][-1, 0], c[0][-1, 0]) + 0.01)]
        return [np.c_[g, (np.minimum if i % 2 == 0 else np.maximum)(ip(a[i], g), ip(c[i], g))] for i in range(4)]

    def steep(self):
        """¿Cambia el perfil en el grueso de una costilla lo bastante para que se note?"""
        P = self.P
        return self.skew or max(abs(P.x_le(s + 5) - P.x_le(s)) for s in np.linspace(P.sa, P.Le - 5, 12)) > 1.5

    def x_start(self, r):
        return max(self.xf(r.s), self.xf(max(r.s0, 0.0)))        # en flecha la costilla toca el listón con una esquina

    def x_front(self, r, q, sm):
        return max(self.xs(r.s), self.xs(q.s0)) if self.skew else self.xs(sm)

    def extra_st(self):
        return self._kinks

    # --- servo: si delante del alerón no cabe, en la bahía de antes, que llega casi hasta el borde de salida; el brazo queda junto al principio del alerón
    def servo_from(self):
        a = self.ail["rin"].i
        return self.ribs[a - 1].s - 0.01 if self.inner_bay and a >= 2 else self.ail["in"]

    def servo_back(self, r, q):
        if q.s > self.ail["rin"].s + 1e-6:
            return super().servo_back(r, q)
        x = min(self.x_end(r), self.x_end(q))
        return x, x - R["te_skin"] - 0.3

    inner_bay = False

    def plan_servo(self):
        W = self.ctx["warns"]
        n, self.inner_bay = len(W), False
        super().plan_servo()
        if self.ail and self.ail["rin"].i >= 2 and any("no queda sitio para el servo" in q["msg"] for q in W[n:]):
            keep = W[n:]
            del W[n:]
            self.inner_bay = True
            super().plan_servo()
            if any("no queda sitio para el servo" in q["msg"] for q in W[n:]):      # (tampoco: como estaba)
                W[n:] = keep
                m = len(W)
                self.inner_bay = False
                super().plan_servo()
                del W[m:]
        v = self.servo
        if v and v["x1"] > self.servo_back(v["r"], v["q"])[0] - 1:      # ni a lo largo: sin marco (el aviso ya está dado), antes que cortar uno que no entra
            self.servo = None
            self.ctx["warn"]("warn", "Pega el servo del alerón por debajo del ala, con cinta de dos caras y una tira de fibra: dentro no cabe.")

    # --- estaciones: las obligadas, las pedidas y las de relleno
    def stations(self):
        z, P = self.z, self.P
        le = self.le
        self.le = lambda s: min(le(s), A["le_max"])
        if self.knee or self.curved or self.flush:
            self.round, self.Le = True, P.Le
        self._kinks = P.kinks()
        tr, near = geo.t_real(self.b, "balsa", z["rib_size"]), A["near"]
        r1, rv = self.root_bays()
        asked = sorted({float(q) / P.cos for q in self.ctx.get("stations", ())})      # (Y de su cara de fuera)
        hard = [r1, self.Le, *(q for q in asked if r1 + near < q < self.Le - near)]
        self.asked = [q for q in hard if q in asked]
        q = min(self.asked, key=lambda q: abs(q - rv), default=None)
        if q is not None and abs(q - rv) < near - 1e-6:
            rv = q
        elif all(abs(q - rv) >= near for q in (r1, self.Le)):
            hard.append(rv)
        else:
            rv = min((r1, self.Le), key=lambda q: abs(q - rv))
        z["reach"] = max(z["reach"], rv) if rv in self.asked else z["reach"]
        self.ail = None
        q = self.ail_zone()
        if q:
            a, c, hinge = q[0] - 2, q[1] + 2 + tr, q[2]
            snap = lambda v: next((h for h in sorted(hard, key=lambda h: abs(h - v)) if abs(h - v) < near), v)
            a, c = snap(max(a, r1)), snap(min(c, self.Le))
            if c - a >= 60:
                self.ail = {"in": a, "out": c, "hinge": hinge}
                hard += [a, c]
        fix = sorted({self.sa, *hard})
        fix = sorted([*fix, *(k for k in self.rib_kinks() if all(abs(k - q) >= near for q in fix))])

        def fill(least):
            st = [self.sa]
            for a, c in zip(fix[:-1], fix[1:]):
                n = 1 if a == self.sa and c <= r1 + 1e-6 else max(1, math.ceil((c - a) / z["pitch"] - 1e-6))
                while n > 1 and (c - a) / n - max(tr, self.t0 if c <= rv else 0) < least:
                    n -= 1
                st += [a + (c - a) * k / n for k in range(1, n + 1)]
            return st
        self.set_ribs(fill, r1, rv, tr)
        for r in self.ribs:                                      # las que piden una góndola, una viga o una deriva, de contrachapado
            if r.mat == "balsa" and any(abs(r.s - q) < 1e-6 for q in self.asked):
                r.mat, r.size, r.t = "ply", 3, self.ply
                r.sm, r.s0 = r.s - r.t / 2, r.s - r.t

    def rib_kinks(self):
        """Dónde conviene una costilla porque ahí quiebra la planta."""
        return self._kinks

    def root_bays(self):
        """(estación de la primera costilla de fuera del centro, hasta dónde llega la unión)."""
        return self.yc / self.P.cos + self.t0, self.z["reach"]

    def ail_zone(self):
        """(dónde empieza, dónde acaba, parte de cuerda de la bisagra) del alerón o elevón, en estaciones; None si no lleva."""
        q = bw.ailerons(self.d, self.S, self.F, {"wing": self.S} if not ac.is_v3(self.d) else ac.surfaces(self.d))
        return (q["sa"] / self.P.cos, q["sb"] / self.P.cos, q["hinge"]) if q else None

    # --- borde de ataque: un listón por cada tramo recto
    def edge(self):
        P, S0 = self.P, self.edge_from()
        st = sorted({S0, *(r.s for r in self.ribs[1:]), *(k for k in self._kinks if S0 + 1 < k < self.Le - 1)})
        xy = np.array([(s, self.xf(s)) for s in st])
        cut, i = [0], 0
        while i < len(st) - 1:                                  # lo más largo que se pueda sin que el listón se aparte 0,6 mm
            j = len(st) - 1
            while j > i + 1 and np.abs(xy[i:j + 1, 1] - np.interp(xy[i:j + 1, 0], xy[[i, j], 0], xy[[i, j], 1])).max() > 0.6:
                j -= 1
            cut.append(j)
            i = j
        T = geo.DATA["strips"]["in" if self.b["units"] == "in" else "mm"]
        pick = lambda v: next((q for q in T if q >= v - 1e-6), T[-1])
        g = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi / 2, 9))
        g = g / g[-1]
        mid = lambda s: float(ip(P.faces(s)[0], self.xf(s)) + ip(P.faces(s)[1], self.xf(s))) / 2
        self.les = []
        for k, (i, j) in enumerate(zip(cut[:-1], cut[1:]), start=1):
            Q = st[i:j + 1]
            hh = max(float(ip(P.faces(s)[0], self.xf(s)) - ip(P.faces(s)[1], self.xf(s))) for s in Q) + 1
            cl = math.cos(math.atan2(self.xf(Q[-1]) - self.xf(Q[0]), Q[-1] - Q[0]))      # en flecha el listón va girado: medido a escuadra, su fondo es menor
            ww = max(self.le(s) for s in Q) * cl + 1
            n = 1 if hh <= T[-1] + 1e-6 else math.ceil(hh / T[-1])
            h, w = pick(hh / n), pick(ww)
            A3, B3 = [], []
            for s in Q:
                x = P.x_le(s) + self.le(s) * g ** 1.3
                U, L = P.faces(s)[:2]
                u, l = ip(U, x), np.minimum(ip(L, x), ip(U, x))
                first = s == S0
                A3.append(self.world(np.maximum(s, self.edge_root(u)) if first else s, x, u))
                B3.append(self.world(np.maximum(s, self.edge_root(l)) if first else s, x, l))
            one = len(cut) == 2
            q = geo.Stick("le" if one else f"le_{k}", self.le_name + ("" if one else f", tramo {k}"), "balsa", [self.world(s, self.xf(s) - w / cl / 2, mid(s)) for s in Q], sec=[h, w], qty=2 * n, both=True, group="le",
                          where="Delante de las costillas. Se lija redondo con las plantillas." + (f" Pega {n}, uno encima de otro." if n > 1 else "") + ("" if one else " Corta sus puntas al sesgo para que un tramo siga al otro."), shape=[geo.Shell(A3, B3)])
            self.sticks.append(q)
            self.les.append((Q[0], Q[-1], q))
        for r in self.ribs[0 if self.sa or self.union != "asiento" else 1:]:
            q = next(q for a, c, q in self.les if r.sm <= c + 1e-6)
            C = self.prof(r)
            self.glue(r.part, r.part.feat("le", "edge", [(0, ip(C[3], r.part.x0)), (0, ip(C[2], r.part.x0))]), q, None, "edge", "blanca")

    def edge_from(self):
        return self.t0 / self.P.cos

    def edge_root(self, n):
        return self.s_root(n, self.t0)

    # --- puntas
    def tip(self):
        if not self.knee:
            return super().tip()
        P, r = self.P, self.ribs[-1]
        st = sorted({P.Le, P.L, *(n[0] / P.cos for n in self.S.nodes if P.Le < n[0] / P.cos < P.L)})
        g = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 25)))
        A3, B3 = [], []
        for s in st:
            U, L = P.faces(s)[:2]
            x = P.x_le(s) + P.chord(s) * g
            u, l = ip(U, x), ip(L, x)
            m, k = (u + l) / 2, np.maximum((u - l) / 2, 0.4)
            A3.append(self.world(s, x, m + k))
            B3.append(self.world(s, x, m - k))
        A3, B3 = np.array(A3), np.array(B3)
        V = np.vstack([A3.reshape(-1, 3), B3.reshape(-1, 3)])
        area = [float(np.trapezoid(a[:, 2] - c[:, 2], a[:, 0])) for a, c in zip(A3, B3)]
        ds = np.diff(st)
        vol = float((ds * (np.array(area[:-1]) + area[1:]) / 2).sum())
        n = lambda v: geo.num(math.ceil(v))
        size = (P.L - P.Le, float(np.ptp(V[:, 0])), float(np.ptp(np.r_[A3[0][:, 2], B3[0][:, 2]])) + 2)
        q = geo.Bulk("tip_block", "Punta del ala", "block", [geo.Shell(A3, B3)], vol * geo.MATS["block"]["rho"] * 1e-6, V.mean(0), qty=2, both=True, where="Bloque de balsa pegado a la última costilla.",
                     buy=f"2 bloques de balsa de {n(size[0])} × {n(size[1])} × {n(size[2])} mm para las puntas del ala (sirven tablas pegadas)")
        q.stage, q.peso = self.key("tips"), "Ala"
        self.sticks.append(q)
        self.glue(r.part, r.part.feat("tip", "face", r.part.final if r.part.final is not None else r.part.out), q, None, "face", "blanca")

    # --- pies y aligerado: en las cuerdas largas, los dos pies a los dos lados del larguero, y ventanas
    def feet_at(self, r, feet, near):
        """Uno delante del larguero y otro detrás, sin pisar las muescas: con el larguero muy atrás (delta) los de siempre caerían los dos delante o encima."""
        (a0, a1), (q0, q1) = feet
        xs, h, w = self.xs(r.sm), R["foot_w"], r.wn / 2 + 3
        xt, xe = r.xe - R["te_skin"] - 0.3, r.xe - 1.0
        if q0 <= xs + w and not near:
            q0 = max(xs + w + 1, min(xs + 0.45 * (xt - xs), xt - h - 1))
            q1 = q0 + h
        if q1 > xe:                                             # (en las costillas más cortas, el pie de atrás se queda dentro)
            q0, q1 = max(xe - h, xs + w + 1), xe
        if abs(q0 - xt) < 0.5:                                  # nunca una rendija entre el pie y el borde de la chapa
            q0 = xt + 0.7
        elif abs(q1 - xt) < 0.5:
            q1 = xt - 0.7
        return [(a0, a1), (q0, q1)]

    def busy_far(self, r):
        return []

    def lighten(self, r, p, H, U, L, loc):
        c = self.P.chord(r.sm)
        if r.mat == "balsa" and c < 300 or c < R["light_from"]:
            return False
        F = self.prof(r)
        self.windows(r, p, F[2], F[3])
        return True

    def windows(self, r, p, Ui, Li):
        """Ventanas de esquinas redondas a lo largo de una costilla grande, lejos de todo lo que la cruza. Si es más larga que una máquina de 38 cm, deja un tramo macizo de
        46 mm hacia la mitad: por ahí se parte."""
        xf, xe = p.x0, r.xe
        if xe - xf < 150:
            return
        g, sep = 7.0 if r.mat == "balsa" else 6.0, 11.0
        H = lambda x: float(ip(Ui, x) - ip(Li, x))
        lo, hi = xf + max(12.0, 0.06 * (xe - xf)), xe - R["te_skin"] - 6
        busy = ([(a - 6, c + 6) for a, c in [*r.busy, *self.busy_far(r)]])
        if r.i <= self.rv and self.z.get("rod_x"):               # entre el alma y la unión la costilla trabaja: entera
            X = [self.xs(r.sm), *self.z["rod_x"]]
            busy.append((min(X) - self.z["rod_d"] - 6, max(X) + self.z["rod_d"] + 6))
        if xe - xf > 290:
            m = (xf + xe) / 2
            busy.append((m - 23, m + 23))
        free, a = [], lo
        for x0, x1 in sorted(busy):
            if x0 > a:
                free.append((a, min(x0, hi)))
            a = max(a, x1)
        if a < hi:
            free.append((a, hi))
        for a, c in free:
            n = max(1, math.ceil((c - a + sep) / 70.0))
            w = (c - a - (n - 1) * sep) / n
            for k in range(n):
                x0, x1 = a + k * (w + sep), a + k * (w + sep) + w
                q = min(5.0, (min(H(x0), H(x1)) - 2 * g - 1.5) / 2, w / 2 - 1)
                if q < 1.5 or w < 14:
                    continue
                x = np.unique(np.r_[np.linspace(x0, x0 + q, 7), np.linspace(x0 + q, x1 - q, 8), np.linspace(x1 - q, x1, 7)])
                corner = q - np.sqrt(np.maximum(q * q - np.maximum(np.maximum(x0 + q - x, x - x1 + q), 0) ** 2, 0))
                p.hole(geo.tidy(np.r_[np.c_[x, ip(Li, x) + g + corner], np.c_[x, ip(Ui, x) - g - corner][::-1]] - (xf, 0)))

    def key(self, k):
        """Clave de un paso del armado, con el prefijo de esta ala si no es la principal."""
        pre = self.pre
        return f"{pre}:{k}" if pre else k

    @property
    def pre(self):
        c = self.ctx.get("comp")
        return getattr(self, "_pre", None) or (c.pre if c else "")

    def info(self):
        o = super().info()
        o["union"] = {"kind": self.union}
        o["tip"] = next((p for p in self.parts if p.id == "tip_rib"), self.ribs[-1].part)
        return o


# ------------------------------------------------------------------------------------------------------------ una semiala suelta
class Suelta(Ala):
    """Semiala que empieza en una costilla de contrachapado (la raíz) en vez de en el centro. `sa` = estación de su plano; `rt` = su inclinación (rad): el diedro si va a
    plomo contra el cuerpo, o el ángulo del quiebro si va contra otro tramo."""
    union = "bayoneta"
    root_name = "Costilla de la raíz"
    root_where = "En el arranque del ala, contra el cuerpo."

    def __init__(self, d, b, SS, F, ctx):
        z = ctx["size"]
        self.sa, self.rt = z["sa"], z["root_tilt"]
        self.rc, self.rs = math.cos(self.rt), math.sin(self.rt)
        super().__init__(d, b, SS, F, ctx)

    def s_root(self, n, y=0.0):
        return self.sa + (y + n * self.rs) / self.rc

    def root_bays(self):
        return self.sa + A["bay0"], self.z["reach"]

    def mark_ribs(self):
        r = self.ribs[0]
        U, L = self.P.faces(self.sa)[:2]                         # (va al sesgo: su cara de fuera llega hasta donde más sale, arriba o abajo)
        r.s, r.s0, r.sm = max(self.s_root(float(v), self.t0) for v in (U[:, 1].max(), L[:, 1].min())), self.sa, self.sa + self.t0 / 2 / self.rc
        r.id = "rib_r"
        r.web = False
        super().mark_ribs()

    def web_end(self, r0, lo, hi):
        return self.xs(self.sa + self.t0) - r0.x0, lo / self.rc, hi / self.rc

    def edge_from(self):
        return self.sa

    def edge_root(self, n):
        return self.s_root(n, 0.0)

    def plane(self, y=0.0, x0=0.0):
        """Matriz del plano de la raíz corrido y mm hacia la punta: u = X, v = altura en el plano."""
        return self.frame((self.s_root(0.0, y), x0, 0.0), (0, 1.0, 0), (self.rs, 0, self.rc))

    def root_plane(self, y, x0):
        """Donde se pone una costilla de la raíz dibujada a medio grosor: el plano que acaba en `y`, bajado lo que el diedro sube en ese medio grosor."""
        M = self.plane(y, x0).copy()
        M[2, 3] -= self.t0 / 2 * self.P.tan
        return M

    def rib(self, r):
        if r.i:
            return super().rib(r)
        P = self.P
        U, L, Ui, Li = (np.c_[C[:, 0], C[:, 1] / self.rc] for C in self.prof(r))
        xs, xf, xe = self.xs(r.sm), self.x_start(r), self.x_end(r)
        r.xe, r.busy, r.cable, r.feet = xe, [], None, []
        wn = self.wc + R["cap_play"] if not self.skew else self.wc / math.cos(rad(P.theta)) + r.t * math.tan(rad(abs(P.theta))) + R["cap_play"]
        xa, xb = xs - wn / 2, xs + wn / 2
        r.xb, r.wn = xb, wn
        p = r.part = self.part(r.id, self.root_name, "rib", r.mat, r.size, qty=2, mirror=True, where=self.root_where, how="Se pega con epoxi a tope contra el extremo del alma.")
        p.stage, p.x0 = self.key("root"), xf
        loc = lambda q: np.asarray(q, float).reshape(-1, 2) - (xf, 0)
        nt, nb = float(ip(Ui, xs)) - self.hc / self.rc, float(ip(Li, xs)) + self.hc / self.rc
        top = bw.run([(xf, xe, Ui)], [(xa, xb, lambda a, c: [(xa, a), (xa, nt), (xb, nt), (xb, c)])])
        bot = bw.run([(xf, xe, Li)], [(xa, xb, lambda a, c: [(xa, a), (xa, nb), (xb, nb), (xb, c)])])
        p.feat("cap_top", "notch", loc([(xa, ip(Ui, xa)), (xa, nt), (xb, nt), (xb, ip(Ui, xa))]), wn, self.hc)
        p.feat("cap_bot", "notch", loc([(xa, ip(Li, xa)), (xa, nb), (xb, nb), (xb, ip(Li, xa))]), wn, self.hc)
        p.out = geo.ccw(geo.tidy(loc(bot + top[::-1])))
        p.put(self.root_plane(self.t0, xf))
        r.faces, p.split = (Ui, Li), "larga"
        self.keep(r)
        self.root_holes(r, p, loc)
        return p

    def root_holes(self, r, p, loc):
        """Los agujeros de la raíz: los de la unión y lo que haga falta en cada caso."""

    # --- chapas: sin parte que esperar, porque no hay otra mitad que unir
    def skins_top(self):
        wet = "Humedece la cara de fuera para que se curve."
        xb = lambda s: self.xs(s) + max(self.wc, self.ribs[1].wn) / 2
        self.xcap, c1 = xb, self.ribs[self.r1].sm
        self.skin("skin_d_top", "Chapa de arriba, delante", 1, self.grid(self.sa, self.Le), self.xf, xb, "b", "Por arriba, del borde de ataque al larguero.", wet, root=True)
        self.te_skins(1)
        self.skin("skin_r_top", "Chapa de la raíz, arriba", 1, self.grid(self.sa, c1), xb, self.xte, "a", "Por arriba, junto a la raíz, detrás del larguero.", "", root=True, te=True)

    def skins_bot(self):
        c1 = self.ribs[self.r1].sm
        wet = "Humedece la cara de fuera para que se curve. Se pega con el ala boca abajo sobre las cunas."
        self.skin("skin_d_bot", "Chapa de abajo, delante", -1, self.grid(self.sa, self.Le), self.xf, self.xcap, "b", "Por abajo, del borde de ataque al larguero.", wet, root=True)
        self.te_skins(-1)
        self.skin("skin_r_bot", "Chapa de la raíz, abajo", -1, self.grid(self.sa, c1), self.xcap, self.xte, "a", "Por abajo, junto a la raíz, detrás del larguero.",
                  "Antes de pegarla, repasa con epoxi todo lo de dentro: después ya no se llega.", root=True, te=True)

    def make(self):
        self.packs, self.bolts, self.cable_out = [], [], None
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
        self.inside()
        self.tip()
        self.aileron()
        self.gauges()
        self.bars()
        if self.no_cable:
            self.ctx["warn"]("info", "El ala es delgada: el cable del servo pasa por fuera de algunas costillas. Hazle una muesca pequeña con el cúter.")
        key = lambda p: 1 if p.id.startswith("tip") else 2 if p.group == "ctrl" else 3 if p.group == "gauge" and not p.id.startswith("cradle") else 0
        self.parts.sort(key=key)
        return self.parts, self.sticks, self.joints, self.info()

    def inside(self):
        """Lo que va dentro antes de cerrar por abajo."""

    def info(self):
        self.tongue = {"part": self.ribs[0].part, "feat": "", "x0": self.S.x0, "x1": self.S.x0, "h": 0.0, "w": 0.0, "n": 0.0}
        z, dz = self.z, self.dz
        o = Ala.info(self)
        o.update(tongue={}, seat=[], bolts=[], lift=0.0, dz=dz, mode=z["mode"])
        return o


# ------------------------------------------------------------------------------------------------------------ peine_largo
def centro_size(d, S, F, b, acro, mk, Mr=None, e_size=None):
    """Las cuentas de un ala unida en el centro (las de siempre, con carbono y tubos si hacen falta) sobre el panel mk(e)."""
    z = bw.size(d, S, F, b, acro, big=True, mk=mk, Mr=Mr, e_size=e_size)
    z.setdefault("use", {})
    z["mk"] = mk
    if z["bad"] is None:
        P = z["panel"]
        z["use"]["torsion"] = torsion(P, S, z["W"], z["n"], z["e"])
        if z["use"]["torsion"] > 1:
            z["bad"] = ("spar", round(z["use"]["torsion"], 1))
    return z


def largo_size(d, S, F, b, acro=False):
    return centro_size(d, S, F, b, acro, lambda e: Panel(S, e))


def largo_build(d, b, SS, F, ctx):
    return finish(Ala(d, b, SS, F, ctx), ctx, "Tira de fibra de vidrio de 40 mm para la unión del ala")


def finish(w, ctx, *buy):
    out = w.make()
    for t in (*(["Cinta de tela para las bisagras"] if w.ail else []), *buy):
        ctx["buy"].append({"kind": "glue" if "fibra" in t else "hardware", "mat": None, "t": None, "size": None, "qty": 1, "text": t})
    return out


# ------------------------------------------------------------------------------------------------------------ pasante (avión de perfil plano)
class Pasante(Ala):
    """El ala de siempre, de una pieza, que se mete de lado por una ventana del cuerpo (una plancha) y se pega: sin lengüeta ni tornillos."""
    union, tongued = "pasante", False

    def root_bays(self):
        return max(self.yc / self.P.cos + self.t0, 30.0), self.z["reach"]

    def edge_from(self):
        return 0.0

    def edge_root(self, n):
        return self.s_root(n, 0.0)

    def clamp(self):
        self.bolts = []

    def info(self):
        self.tongue = {"part": self.ribs[0].part, "feat": "", "x0": self.S.x0, "x1": self.S.x0, "h": 0.0, "w": 0.0, "n": 0.0}
        o = super().info()
        U, L = self.P.faces(0.0)[:2]
        m = lambda C, k: self.world(0.0, C[:, 0], C[:, 1] + k)[:, [0, 2]]
        a, c = m(U, 0.3 + 9.0 * abs(self.P.tan)), m(L, -0.3)      # (con diedro, el ala sube un poco de una cara a otra de la plancha)
        a[0, 0], c[0, 0] = a[0, 0] - 0.4, c[0, 0] - 0.4
        o.update(tongue={}, seat=[], sin_pasos=["mount"], pasos=[{"key": "ala_pasante", "title": "Mete el ala por la ventana del cuerpo", "wait": "Epoxi: un día entero.", "after": "roof", "dir": (0, 1.0, 0), "far": (0, 0, 0), "always": True,
                 "text": ["Métela de lado, por la ventana, sin los alerones, y céntrala.", "Míralo de frente: el ala y el cuerpo tienen que quedar a escuadra. De cada punta a la cola, la misma distancia.", "Pega con epoxi todo alrededor, por los dos lados.", "Cuando seque, pon los alerones con cinta de tela por arriba: tienen que bajar 25° sin tocar."]}])
        o["textos"] = {"ail2": ["Lija fino, por dentro, el borde de atrás de la chapa de abajo.", "Pega la chapa de arriba, con peso encima.", "Cuando seque, lija a ras el frente y los extremos.",
                                "Guárdalos: se ponen cuando el ala ya esté metida en el cuerpo."]}
        o["union"]["raiz"] = np.vstack([a, c[::-1]]).tolist()
        return o


def pasante_size(d, S, F, b, acro=False):
    z = centro_size(d, S, F, b, acro, lambda e: Panel(S, e))
    z["dz"] = 0.0
    return z


def pasante_build(d, b, SS, F, ctx):
    return finish(Pasante(d, b, SS, F, ctx), ctx, "Tira de fibra de vidrio de 40 mm para la unión del ala")
