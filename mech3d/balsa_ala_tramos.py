"""BALSA: alas que cambian de ángulo a medio camino (docs/avion/specs/balsa_todos.md §1.2): gaviota, puntas levantadas, veleros con dos quiebros. Encargo A.

Cada tramo es un ala plana con su larguero, hecha en la mesa. En el quiebro, una costilla de contrachapado contra otra y alambres de acero doblados al ángulo, pegados a las dos caras
del alma reforzada: ellos solos llevan toda la fuerza. Si las dos mitades suben (o bajan) más de 7° desde el centro, las varillas rectas de siempre se saldrían del ala, y en el centro
van también alambres doblados. Los tramos de fuera llevan «w4_», «w5_» delante del id y salen en el armado y en el plano como si fueran otra ala.
"""
import math

import numpy as np

from mech3d import aircraft as ac, balsa_ala as al, balsa_calc as bc, balsa_geo as geo, balsa_kit, balsa_sheets as sh, balsa_wing as bw
from mech3d.balsa_wing import ip

R = geo.RULES
WIRES = (2.0, 2.5, 3.0, 4.0, 5.0, 6.0)                                    # alambre de cuerda de piano; más de 6 mm no se dobla en casa
FLAT = 7.0                                                      # diedro del centro hasta el que valen las varillas rectas
TAGS = {2: (" · tramo del centro", " · tramo de fuera"), 3: (" · tramo del centro", " · tramo de en medio", " · tramo de fuera")}


# ------------------------------------------------------------------------------------------------------------ un tramo, como si fuera un ala
class Sub:
    """El trozo de la superficie S entre las Y `a` y `b`, con lo que usan balsa_wing y balsa_ala de una superficie. Las estaciones van desde su raíz."""

    def __init__(self, S, a, b, last):
        self.full, self.ya, self.L, self.p = S, a, b - a, dict(S.p, tip=S.p.get("tip") if last else "square")
        t = lambda y: y / S.L
        self.x0, self.cr, self.ct, self.z0 = S.xle(t(a)), S.chord(t(a)), S.chord(t(b)), float(S.base(t(a)))
        self.dih, self.incidence, self.tw, self.M = S.dih_at(a + 0.5), S.incidence, S.tw, S.M
        self.nodes = [(0.0, self.cr, 0.0, 0.0)] + [(n[0] - a, n[1], S.x0 + n[2] - self.x0, 0.0) for n in S.nodes if a + 0.01 < n[0] < b - 0.01] + [(self.L, self.ct, S.xle(t(b)) - self.x0, 0.0)]
        self.breaks, self.vert, self.kind, self.multi, self.last = [], False, S.kind, True, last
        self.to_world, self.to_flat = S.to_world, S.to_flat

    def _t(self, t):
        return (self.ya + t * self.L) / self.full.L

    def chord(self, t):
        return self.full.chord(self._t(t))

    def xle(self, t):
        return self.full.xle(self._t(t))

    def af(self, t):
        return self.full.af(self._t(t))

    def tw_at(self, t):
        return self.full.tw * self._t(t)

    def wpoint(self, t, f, side=0):
        return self.full.wpoint(self._t(t), f, side)


class Panel(al.Panel):
    """El panel de un tramo: igual, pero su raíz está a `ya` del centro."""

    def world(self, s, x, n):
        s, x, n = np.broadcast_arrays(*(np.asarray(q, float) for q in (s, x, n)))
        return self.S.to_world(np.stack([x, self.S.ya + s * self.cos - n * self.sin, self.S.z0 + s * self.sin + n * self.cos], -1))


def cuts(S):
    """Las Y de los quiebros, con el 0 y la punta."""
    return [0.0, *S.breaks, S.L]


# ------------------------------------------------------------------------------------------------------------ la unión con alambres
def wire_fit(M, sides, hw, b, long):
    """Alambres doblados, uno (o dos, uno encima de otro) por cada cara del alma. sides = [(panel, estación de la junta, sentido, alto de tapa hc)] de los dos lados.
    long = lo más que pueden entrar. → {d, n, arm, x: (detrás, delante), v: alturas en el plano de la junta, use}; vale si todo es ≤ 1."""
    ply, t, best = geo.t_real(b, "ply", 3), geo.t_nom(b, 3), None
    for arm in np.arange(35.0, max(long, 35.0) + 0.1, 5.0):
        F = M / (arm - t)
        low = min(P.H(s0 + k * q, float(P.x_spar(s0 + k * q))) - 2 * hc for P, s0, k, hc in sides for q in np.linspace(1, arm, 6))
        tau = 1.5 * F / (3 * t * max(low, 1.0))
        pack = "ply" if tau <= R["tau_ply"] else "birch"
        for n in (2, 4):
            for D in WIRES:
                u = bc.round_bend(M, D, 0.0, "steel", n)
                if u > 1:
                    continue
                dx = max(1.5 * ply + 0.2, hw / 2 + R["rod_cap"]) + D / 2
                xs = [float(P.x_spar(s0 + k * q)) for P, s0, k, _ in sides for q in (0, arm)]
                X = (max(xs) + dx, min(xs) - dx)
                v, wall = [], 9.0
                for x in X:
                    lo, hi = -1e9, 1e9
                    for P, s0, k, _ in sides:
                        m, w = al.rod_line(P, x, D, min(s0, s0 + k * (arm + 3)), max(s0, s0 + k * (arm + 3)), 0.0)
                        lo, hi = max(lo, m - w), min(hi, m + w)
                    v.append((lo + hi) / 2)
                    wall = min(wall, (hi - lo) / 2 - (D + 0.1) / 2 * (n == 4))
                if wall < R["min_edge"] + R["rod_play"] / 2 + 0.05:
                    break
                use = {"alambres": u, "alma": tau / R["tau_ply" if pack == "ply" else "tau_birch"], "pegado": F / (2 * arm / 2 * min(D, 4.0) * n / 2) / bc.GLUE["wood"]}
                q = {"d": D, "n": n, "arm": float(arm), "x": X, "v": v, "pack": pack, "use": use, "F": F}
                w = max(use.values())
                if best is None or w < best[0]:
                    best = (w, q)
                if w <= 1:
                    return q
                break
    return best and best[1]


def rows(j):
    """Alturas de los alambres de una cara, respecto de su centro."""
    return (0.0,) if j["n"] == 2 else (-(j["d"] + 0.1) / 2, (j["d"] + 0.1) / 2)


def eye(j, x, v, more=0.0):
    """El agujero de los alambres de una cara (dos, uno encima de otro, van en el mismo)."""
    D = j["d"] + R["rod_play"]
    h = D + (j["d"] + 0.1 if j["n"] == 4 else 0.0) + more
    return geo.oval(x, v, D, h) if h > D + 1e-6 else geo.circle(x, v, D / 2)


# ------------------------------------------------------------------------------------------------------------ las cuentas
def size(d, S, F, b, acro=False):
    tc, e_size = al.skin_size(d)
    e_size = 1 if tc < 0.105 and d["wing"]["span"] <= 2100 else e_size      # (en un velero la chapa de 1,5 se come el alto que le hace falta al larguero)
    e, Y = geo.t_nom(b, e_size), cuts(S)
    subs = [Sub(S, y0, y1, y1 == S.L) for y0, y1 in zip(Y[:-1], Y[1:])]
    W, n, Mr = al.loads(d, acro)
    mks = [(lambda e, s=s: Panel(s, e)) for s in subs]
    P = [mk(e) for mk in mks]
    M = [bc.moment_at(S, y, Mr) for y in Y[:-1]]
    bent = abs(math.degrees(subs[0].dih)) > FLAT                 # las varillas rectas no caben: alambres también en el centro
    Z = []
    for k, s in enumerate(subs):
        z = al.base(d, s if k == 0 else subs[0], F, b, acro, P[k], tc, e_size)
        z.update(Mr=M[k], mk=mks[k], use={})
        if not al.caps(z, P[k], s, b, M[k], least=min(R["web_reach"], 38.0 / P[k].Le) if s.last else 0.98, web=5.5 if s.last else None):      # (en la punta la carga es muy poca: basta un alma más baja)
            return dict(z, reach=60.0, subs=subs)
        Z.append(z)
    z0 = Z[0]
    z0.update(subs=subs, parts=Z, bent=bent)

    def bad(code, v):
        z0["bad"] = (code, round(float(v), 2))
        return z0
    if bent:
        room = P[0].Le - 12
        hc, wc = z0["cap"]
        j = wire_fit(M[0], [(P[0], 0.0, 1, hc)], wc, b, 0.55 * room)
        if j is None or max(j["use"].values()) > 1:
            return bad("joint", max(j["use"].values()) if j else 9.0)
        z0.update(reach=j["arm"], arm=j["arm"] - 3, rod_d=j["d"], rod_x=list(j["x"]), pack_mat=j["pack"], tau=0.0, F=j["F"], centro=j)
        z0["use"].update({f"{q} del centro": v for q, v in j["use"].items()})
    else:
        q = al.centro_size(d, subs[0], F, b, acro, mks[0], Mr=Mr, e_size=e_size)
        if q["bad"] and q["bad"][0] != "servo":
            return bad(*q["bad"])
        u = z0["use"]
        z0.update({k: v for k, v in q.items() if k not in ("bad", "cap", "cap_mat", "web_end", "h_web", "use")})
        z0["use"] = {**q["use"], **u}
    J, used = [], z0["reach"]
    for k in range(1, len(subs)):
        a, c = Z[k - 1], Z[k]
        hw = max(a["cap"][1], c["cap"][1])
        rin = P[k - 1].Le - (used if k == 1 else J[-1]["arm"]) - 8
        j = wire_fit(M[k], [(P[k - 1], P[k - 1].Le, -1, a["cap"][0]), (P[k], 0.0, 1, c["cap"][0])], hw, b, min(rin, 0.5 * P[k].Le, c["web_end"] - 2, 0.09 * d["wing"]["span"] + 20))
        if j is None or max(j["use"].values()) > 1 or j["arm"] > rin:
            return bad("joint", max(j["use"].values()) if j else 9.0)
        j["ang"] = math.degrees(subs[k].dih - subs[k - 1].dih)
        J.append(j)
        c.update(reach=j["arm"], arm=j["arm"] - 3, rod_d=j["d"], rod_x=list(j["x"]), pack_mat=j["pack"], sa=0.0, root_tilt=subs[k].dih - subs[k - 1].dih, dz=z0["dz"], y=Y[k], tau=0.0, F=j["F"])
        z0["use"].update({f"{q} del quiebro {k}": v for q, v in j["use"].items()})
        z0["use"][f"larguero del tramo {k + 1}"] = c["use"]["larguero"]
    z0["joints"] = J
    z0["use"]["torsion"] = max(al.torsion(p, s, W * bc.moment_at(S, s.ya, 1.0) ** 0.5, n, e, 0.0) for p, s in zip(P, subs))
    q = d["wing"].get("ailerons") or {}
    if q.get("on"):
        h = 0.0
        for t in np.linspace(q["start"], q["end"], 9):
            k = next(i for i, s in enumerate(subs) if t * S.L <= s.ya + s.L + 1e-6)
            s_ = min((t * S.L - subs[k].ya) / P[k].cos, P[k].Le)
            h = max(h, P[k].H(s_, P[k].x_at(s_, 0.42)))
        z0["servo_h"] = h
        if h < R["servo_min"]:
            return bad("servo", h)
    w = max(z0["use"], key=z0["use"].get)
    return bad("spar", z0["use"][w]) if z0["use"][w] > 1 else z0


# ------------------------------------------------------------------------------------------------------------ las piezas
class _Quiebro:
    """Lo que comparten los tramos: alambres en la punta de dentro (la del siguiente quiebro), el paso del cable y el alerón que cae en cada uno."""
    end = None                                                  # la unión con el tramo de fuera, si lo hay
    cable_all = False

    @property
    def flush(self):
        return bool(self.end)

    def ail_zone(self):
        q = bw.ailerons(self.d, self.S.full, self.F, ac.surfaces(self.d))
        if not q:
            return None
        a, c = ((v - self.S.ya) / self.P.cos for v in (q["sa"], q["sb"]))
        a, c = max(a, 0.0), min(c, self.Le)
        return (a, c, q["hinge"]) if c - a >= 60 else None

    def more_stations(self):
        return (self.P.Le - self.end["arm"],) if self.end else ()

    def stations(self):
        if self.end:
            self.ctx = dict(self.ctx, stations=(*self.ctx.get("stations", ()), *(q * self.P.cos for q in self.more_stations())))
        super().stations()
        if self.end:                                            # la última, contra el otro tramo, y las que cogen los alambres
            self.e0 = min(range(len(self.ribs)), key=lambda i: abs(self.ribs[i].s - (self.P.Le - self.end["arm"])))
            for r in self.ribs[max(self.e0, 1):]:
                if r.mat == "balsa":
                    r.mat, r.size, r.t = "ply", 3, self.ply
                    r.sm, r.s0 = r.s - r.t / 2, r.s - r.t

    def rod_holes(self, r, xf):
        out = super().rod_holes(r, xf)
        if self.end and r.i >= self.e0:
            j = self.end
            out += [(f"wire_{k + 1}", x, j["d"], eye(j, x - xf, j["v"][k])) for k, x in enumerate(j["x"])]
        return out

    def behind(self, r):
        return max(super().behind(r), self.end["x"][0] + self.end["d"] / 2 if self.end and r.i >= self.e0 else 0)

    def cable_to(self):
        return len(self.ribs) - 1 if self.cable_all else super().cable_to()

    def pack_bays(self):
        return sorted({*super().pack_bays(), *(range(max(self.e0, 1), len(self.ribs) - 1) if self.end else ())})

    def skin(self, pid, name, side, st, xa, xb, datum, where, how, root=False, te=False):
        """La chapa de abajo de delante se deja abierta donde van los alambres del quiebro: por ahí se pegan."""
        st, a = list(st), self.ribs[self.e0].sm if self.end else None
        if pid != "skin_d_bot" or a is None or a - st[0] < 6:
            return super().skin(pid, name, side, st, xa, xb, datum, where, how, root, te)
        p = super().skin(pid, name, side, [s for s in st if s < a - 6] + [a], xa, xb, datum, where, how, root, te)
        q = super().skin("skin_dq_bot", "Chapa de abajo, delante, antes del quiebro", side, [a] + [s for s in st if s > a + 6], xa, xb, datum, "Por abajo, junto al quiebro.", "Pégala después de unir los tramos: tapa los alambres.", False, te)
        q.stage = "quiebro"
        return p

    def y_at(self, s):
        return self.S.ya + s * self.P.cos

    def to_panel(self, Q):
        P = self.P
        x, y, z = (float(q) for q in self.S.to_flat(np.array([Q], float) - (0, 0, self.dz))[0])
        y -= self.S.ya
        return y * P.cos + (z - self.S.z0) * P.sin, x, -y * P.sin + (z - self.S.z0) * P.cos

    def tip(self):
        if self.S.last:
            super().tip()

    def web(self):
        super().web()
        self.p_web.split = "tramo"
        self.p_web.reach, self.p_web.sv = self.z["reach"], self.servo["i"] if self.servo else None
        if self.end:                                            # el corte del alma, lejos de los alambres
            self.p_web.far = self.P.Le - self.end["arm"]


class Dentro(_Quiebro, al.Ala):
    """El tramo del centro: las dos mitades se unen en Y = 0, con las varillas de siempre o con alambres doblados."""

    def __init__(self, d, b, SS, F, ctx):
        self.bent = ctx["size"]["bent"]
        if self.bent:
            self.rod_tan = 0.0
        super().__init__(d, b, SS, F, ctx)

    def rods(self):
        if not self.bent:
            return super().rods()
        self.n0, self.rod_wall = list(self.z["centro"]["v"]), [1.0, 1.0]

    def rod_holes(self, r, xf):
        if not self.bent:
            return super().rod_holes(r, xf)
        out, j = [], self.z["centro"]
        if r.i <= self.rv:
            for k, x in enumerate(j["x"]):
                v = j["v"][k]
                out.append((f"rod_{k + 1}", x, j["d"], eye(j, x - xf, v / self.P.cos + r.sm * self.P.tan, r.t * abs(self.P.tan)) if r.i == 0 else eye(j, x - xf, v)))
        rest, bent = self.end, self.bent
        if rest and r.i >= self.e0:
            self.bent, rv, self.rv = False, self.rv, -1
            out += _Quiebro.rod_holes(self, r, xf)
            self.bent, self.rv = bent, rv
        return out

    def joiners(self):
        if not self.bent:
            return super().joiners()
        self.rod_sticks = []
        j, P = self.z["centro"], self.P
        L = self.ribs[self.rv].s + 2.0
        for k, x in enumerate(j["x"]):
            for i, dv in enumerate(rows(j)):
                a, c = (self.world(s, x, j["v"][k] + dv) for s in (L, 0.0))
                y = float(c[1])                                 # el doblez cae en el plano del centro
                m = c + (a - c) * (-y / (a[1] - y))
                nm = f"rod_{k + 1}{'ab'[i] if j['n'] == 4 else ''}"
                q = geo.Stick(nm, f"Alambre del centro {1 + i + k * len(rows(j))}", "steel", [a * (1, -1, 1), m, a], d=j["d"], group="rod",
                              where=f"{'Detrás' if k == 0 else 'Delante'} del alma: une las dos mitades. Dóblalo {geo.num(round(2 * abs(math.degrees(P.g)), 1))}° en frío, en un tornillo de banco, y compruébalo sobre el plano. Con epoxi a lo largo del refuerzo.")
                self.sticks.append(q)
                self.rod_sticks.append(q)
                for r in self.ribs[:self.rv + 1] if not i else ():       # (dos en el mismo agujero: la unión se apunta con el primero)
                    self.glue(r.part, r.part.get(f"rod_{k + 1}"), q, None, "rod", "epoxi")

    def info(self):
        o = super().info()
        o["lift"] = 2 * self.S.L * math.tan(self.P.g)
        if self.bent:
            o["figs"] = [wire_fig("^rod_", "Alambres del centro, a escala real")]
        return o


def wire_fig(rx, title):
    return {"title": title, "note": "Dobla los alambres en frío, en un tornillo de banco, hasta que caigan justo encima de este dibujo.", "ids": [rx], "view": "frente", "solo": True}


class Fuera(_Quiebro, al.Suelta):
    """Un tramo de fuera: su raíz se pega a la última costilla del de dentro."""
    union, rod_tan = "quiebro", 0.0
    root_name, root_where = "Costilla del quiebro", "En el quiebro del ala, contra la última costilla del tramo de dentro."

    def root_bays(self):
        return self.sa, self.z["reach"]                         # (la primera bahía no va chapada entera: el alerón puede empezar ahí)

    def rods(self):
        j = self.joint
        self.n0, self.rod_wall = [v * self.rc for v in j["v"]], [1.0, 1.0]

    def rod_holes(self, r, xf):
        out, j = [], self.joint
        if 0 < r.i <= self.rv:
            out += [(f"rod_{k + 1}", x, j["d"], eye(j, x - xf, self.n0[k])) for k, x in enumerate(j["x"])]
        if self.end and r.i >= self.e0:
            rv, self.rv = self.rv, -1
            out += _Quiebro.rod_holes(self, r, xf)[0:]
            self.rv = rv
        return [q for n_, q in enumerate(out) if q[0] not in [k[0] for k in out[:n_]]]

    def rib(self, r):
        if r.i:
            return al.Ala.rib(self, r)
        self.r1 = 0
        p = super().rib(r)
        # como las demás costillas: a todo su alto donde no la tapa ninguna chapa
        xf, xe, xb = p.x0, r.xe, r.xb
        k = 0.02 * abs(math.degrees(self.rt)) / self.rc          # (el plano va al sesgo y la chapa no: a 19° la costilla se queda 0,4 mm corta y no asoma)
        U, L, Ui, Li = (np.c_[C[:, 0], C[:, 1] / self.rc + g * k] for C, g in zip(self.prof(r), (0, 0, -1, 1)))
        xt = xe - R["te_skin"] - 0.3
        cut = bool(self.ail) and self.ail["rin"] is r
        seg = lambda o, i: [(xf, xb, i), (xb, xt, o), (xt, xe, i)] if not cut else [(xf, xb, i), (xb, xe, o)]
        xs, xa = self.xs(r.sm), 2 * self.xs(r.sm) - xb
        nt, nb = float(ip(Ui, xs)) - self.hc / self.rc, float(ip(Li, xs)) + self.hc / self.rc
        top = bw.run(seg(U, Ui), [(xa, xb, lambda a, c: [(xa, a), (xa, nt), (xb, nt), (xb, c)])])
        bot = bw.run(seg(L, Li), [(xa, xb, lambda a, c: [(xa, a), (xa, nb), (xb, nb), (xb, c)])])
        p.out = geo.ccw(geo.tidy(np.array(bot + top[::-1]) - (xf, 0)))
        return p

    def root_holes(self, r, p, loc):
        j, xf = self.joint, p.x0
        Ui, Li = r.faces
        for k, x in enumerate(j["x"]):
            C = eye(j, x - xf, j["v"][k] - self.t0 / 2 * math.tan(self.rt), self.t0 * abs(math.tan(self.rt)))      # (el alambre ya va con el ángulo de este tramo)
            p.hole(C)
            p.feat(f"rod_{k + 1}", "hole", C, j["d"] + R["rod_play"])
            r.busy.append((x - j["d"] / 2, x + j["d"] / 2))
        if self.cable_to() > 0:
            x = max(r.xb, j["x"][0] + j["d"] / 2) + 4 + R["cable_d"] / 2
            H = float(ip(Ui, x) - ip(Li, x))
            c = min(R["cable_d"], H - 4)
            if c >= 4:
                p.hole(geo.circle(x - xf, float(ip(Ui, x) + ip(Li, x)) / 2, c / 2))

    def skin(self, pid, name, side, st, xa, xb, datum, where, how, root=False, te=False):
        st = list(st)
        if pid.startswith("skin_te") and abs(st[0] - self.ribs[0].sm) < 1e-6:
            st[0], root = self.sa, True
        return super().skin(pid, name, side, st, xa, xb, datum, where, how, root, te)

    def skins_top(self):
        wet = "Humedece la cara de fuera para que se curve."
        xb = self.xcap = lambda s: self.xs(s) + max(self.wc, self.ribs[1].wn) / 2
        self.skin("skin_d_top", "Chapa de arriba, delante", 1, self.grid(self.sa, self.Le), self.xf, xb, "b", "Por arriba, del borde de ataque al larguero.", wet, root=True)
        self.te_skins(1)

    def skins_bot(self):
        rv = self.ribs[self.rv].sm
        wet = "Humedece la cara de fuera para que se curve. Se pega con el ala boca abajo sobre las cunas."
        self.skin("skin_d_bot", "Chapa de abajo, delante", -1, self.grid(rv, self.Le), self.xf, self.xcap, "b", "Por abajo, del borde de ataque al larguero.", wet)
        self.te_skins(-1)
        p = self.skin("skin_d0_bot", "Chapa de abajo, delante, junto al quiebro", -1, self.grid(self.sa, rv), self.xf, self.xcap, "b", "Por abajo, junto al quiebro.", "Pégala después de unir los tramos: tapa los alambres.", root=True)
        p.stage = "quiebro"

    def joiners(self):
        """Los alambres: un brazo en cada tramo, con el doblez justo en la junta."""
        self.rod_sticks = []
        j, O = self.joint, self.inner
        for k, x in enumerate(j["x"]):
            for i, dv in enumerate(rows(j)):
                a = O.world(O.P.Le - j["arm"] - 2.0, x, j["v"][k] + dv)
                m = O.world(O.P.Le, x, j["v"][k] + dv)
                c = self.world(self.ribs[self.rv].s + 2.0, x, self.n0[k] + dv)
                nm = f"rod_{k + 1}{'ab'[i] if j['n'] == 4 else ''}"
                q = geo.Stick(nm, f"Alambre del quiebro {1 + i + k * len(rows(j))}", "steel", [a, m, c], d=j["d"], qty=2, both=True, group="rod",
                              where=f"{'Detrás' if k == 0 else 'Delante'} del alma, medio en cada tramo. Dóblalo {geo.num(round(abs(j['ang']), 1))}° en frío, en un tornillo de banco, y compruébalo sobre el plano. Con epoxi a lo largo del refuerzo.")
                q.stage = "quiebro"
                self.sticks.append(q)
                self.rod_sticks.append(q)
                for r in self.ribs[:self.rv + 1] if not i else ():       # (dos en el mismo agujero: la unión se apunta con el primero)
                    self.glue(r.part, r.part.get(f"rod_{k + 1}"), q, None, "rod", "epoxi")

    def info(self):
        o = super().info()
        # los dos tramos quedan a un ángulo: cuánto se levanta la punta de éste con el de dentro plano en la mesa
        o["textos"] = {"root": ["Pega con epoxi los refuerzos a las dos caras del alma.", "Pega la costilla del quiebro contra el extremo inclinado del alma: su inclinación es la del ala."]}
        o["sin_pasos"] = ["join", "centre", "mount"]
        o["figs"] = [wire_fig(f"^{self.pre}rod_", f"Alambres del quiebro{TAGS[self.many][self.num]}" if self.many > 2 else "Alambres del quiebro, a escala real")]
        return o


# ------------------------------------------------------------------------------------------------------------ el alma de un tramo, si hay que partirla
def split_web(p, U, U2, model, b, ctx):
    """balsa_sheets._splice_web con las medidas de su propio tramo."""
    q = geo.Model([], [], [], {"wing": {"servo": {"ribs": (p.sv, p.sv + 1)} if p.sv is not None else None}})
    far, feats = getattr(p, "far", None), p.feats
    if far:                                                     # junto al quiebro van los alambres
        p.feats = [f for f in p.feats if not (f.kind in ("slot", "notch") and f.pts[:, 0].min() > far + 1)]
    try:
        for W in (U, U2):
            got = sh._splice_web(p, [(p.out, p.holes, p.marks)], W, q, {"size": {"reach": p.reach, "theta": 0.0}})
            if got:
                break
    finally:
        p.feats = feats
    if not got:
        return None
    new = [k for k in (sh._web_splice(p, i, *s, b) for i, s in enumerate(got[1], start=1)) if k is not None]
    for k in new:
        k.pre = p.pre
    return got[0], new


sh.SPLITS["tramo"] = split_web


# ------------------------------------------------------------------------------------------------------------ el ala entera
def build(d, b, SS, F, ctx):
    z0 = ctx["size"]
    subs, Z, J = z0["subs"], z0["parts"], z0["joints"]
    N = len(subs)
    ail = bw.ailerons(d, SS["wing"], F, ac.surfaces(d))
    where = [bool(ail) and min(ail["sb"], s.ya + s.L) - max(ail["sa"], s.ya) >= 60 for s in subs]
    W, inner = [], None
    for k, s in enumerate(subs):
        cls = Dentro if k == 0 else Fuera
        w = cls.__new__(cls)
        w.end, w.cable_all, w.num, w.many = J[k] if k < N - 1 else None, any(where[k + 1:]), k, N
        if k:
            w.joint, w.inner, w._pre = J[k - 1], inner, f"w{k + 3}_"
        w.__init__(d, b, dict(SS, wing=s), F, dict(ctx, size=z0 if k == 0 else Z[k], stations=ctx.get("stations", ()) if k == 0 else ()))
        W.append((w, w.make()))
        inner = w
    ps, ss, js, info = W[0][1]
    if any(where):
        ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 1, "text": "Cinta de tela para las bisagras"})
    ctx["buy"].append({"kind": "glue", "mat": None, "t": None, "size": None, "qty": 1, "text": "Tira de fibra de vidrio de 40 mm para las uniones del ala"})
    info["tramos"] = []
    last = W[0][0]
    for k in range(1, N):
        w, res = W[k]
        pre = w._pre
        a, c = last.ribs[-1].part, w.ribs[0].part
        res = balsa_kit.rename(res, pre, TAGS[N][k])
        for q in [q for q in w.rod_sticks]:                      # el otro brazo del alambre, en las costillas del tramo de dentro
            nm = q.id[len(pre):].replace("rod_", "wire_")
            for r in last.ribs[last.e0:] if not nm.endswith("b") else ():
                js.append(geo.joint(r.part, r.part.get(nm.rstrip("a")), q, None, "rod", "epoxi"))
        js.append(geo.joint(c, c.feat("quiebro", "face", c.out), a, a.feat("quiebro", "face", a.final if a.final is not None else a.out), "face", "epoxi"))
        ps, ss, js = ps + res[0], ss + res[1], js + res[2]
        info["tramos"].append((pre, TAGS[N][k], res[3]))
        last = w
    y = [s.ya for s in subs] + [SS["wing"].L]
    up = [abs((y[k + 1] - y[k]) * math.sin(math.radians(J[k - 1]["ang"])) / math.cos(subs[k].dih)) for k in range(1, N)]
    how = [f"{geo.num(round(v))} mm" for v in up]
    info["pasos"] = [{"key": "quiebro", "title": "Une los tramos del ala", "wait": "Epoxi: un día entero.", "after": f"w{N + 2}_:ail2", "dir": (0, 0, -1.0), "far": (0, 0, -90.0), "text": [
        "Dobla los alambres sobre su dibujo del plano y prueba todo sin pegamento.", "Pega con epoxi los alambres a lo largo de los refuerzos del alma, en los dos tramos, y las dos costillas una contra otra.",
        (f"Con el tramo de dentro plano en la mesa, la punta del de fuera queda levantada {how[0]}." if J[0]['ang'] > 0 else f"Pon el tramo de dentro plano, justo en el borde de la mesa: la punta del de fuera cuelga y queda {how[0]} más abajo.") if N == 2 else f"Con cada tramo de dentro plano en la mesa, la punta del siguiente queda levantada {how[0]} en el primer quiebro y {how[1]} en el segundo.",
        "Pega las chapas que faltaban junto al quiebro y rodea la junta con una tira de fibra de vidrio y epoxi."]}]
    for _, _, i in info["tramos"]:
        info["figs"] = [*info.get("figs", []), *i.pop("figs")]
    return ps, ss, js, info


def finish(kit, comp, m, b, ctx):
    """Los tramos de fuera, como otras alas más para el armado y el plano."""
    W = m.info["wings"]
    i = next(k for k, w in enumerate(W) if w["key"] == comp.key)
    W[i] = dict(W[i], tag=TAGS[len(comp.info["tramos"]) + 1][0])
    for n, (pre, tag, info) in enumerate(comp.info["tramos"], start=1):
        W.insert(i + n, {"key": "tramo_" + pre.strip("_"), "pre": pre, "tag": tag})
        m.info["tramo_" + pre.strip("_")] = info


def resumen(kit, comp, S):
    out = []
    for s in S:
        if s.startswith("Semiala derecha"):
            s = "Ala, tramo del centro. " + s
        if s.startswith("Alerones: "):
            out.append("Los tramos de fuera se hacen igual, con sus piezas, que llevan «tramo» en el nombre.")
        out.append(s)
        if s.startswith("Alerones: "):
            out.append("Une los tramos: alambres de acero doblados al ángulo del plano, con epoxi a lo largo de los refuerzos del alma, y la junta rodeada de fibra de vidrio.")
    return out
