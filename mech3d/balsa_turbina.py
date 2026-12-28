"""BALSA: cuerpo con una turbina dentro (docs/avion/specs/balsa_todos.md §1.2). Encargo B.

Es la caja de siempre (`balsa_caja.Caja`) con tres cosas más. El aire entra por dos tomas, una a cada lado, delante del ala; recorre el cuerpo por encima de la batería, que
aquí es el conducto, y llega a la turbina. La turbina va en dos cuadernas en forma de U invertida, atornillada a dos largueritos de pino, y entra y sale por una trampilla
de la panza. Detrás, un tubo de lámina de poliéster, sujeto por cuadernas con su agujero, lleva el chorro hasta la cola.
Medidas de partida: tomas del 100 % de la turbina, paso por dentro de al menos el 85 %, salida del 88 % (aircraft_body.edf_data). Sólo biblioteca estándar y numpy.
"""
import math

import numpy as np

from mech3d import balsa_body as bb, balsa_calc as bc, balsa_geo as geo, foam_v3 as v3
from mech3d.balsa_caja import Caja
from mech3d.balsa_gondola import _tube, put_buy

SKIN = 0.35                                                     # lámina del conducto
FIT = 2.2                                                       # aire entre la carcasa de la turbina y sus cuadernas
RING = 2.7                                                      # madera, como poco, alrededor del conducto
HUB = 0.84                                                      # parte del círculo que barre de verdad la turbina (el centro no)


def data(d, F):
    from mech3d import aircraft_body as body
    return body.edf_data(d, F)


class Turbina(Caja):
    under_tray, airway = 7.4, True                              # la bandeja, más baja: el aire pasa por encima

    def __init__(self, d, b, SS, F, ctx):
        self.g = data(d, F)
        super().__init__(d, b, SS, F, ctx)

    def prepare(self, least, hold):
        """El cuerpo, con sitio para la turbina y su conducto."""
        g, F = self.g, self.F0
        self.zf, self.ro = g["z"], g["D"] / 2 + FIT
        self.fa, self.fb = g["x"] + 8.0, g["x"] + g["len"] - 8.0 - self.tb
        self.xd = g["x"] + g["len"] - 3.0                       # aquí empieza el conducto
        r = self.ro + RING + bb.CLEAR
        least.append((g["x"] - 10, g["x"] + g["len"], r + self.ts + 0.5, 0.0))
        hold.append((g["x"] - 10, g["x"] + g["len"], self.zf - r - self.td - 1.5, self.zf + r + self.td))
        q = self.rad(F.Ln) + SKIN + 0.4 + RING + bb.CLEAR
        least.append((F.Ln - 20, F.Ln + 1, q + self.ts, 0.0))
        hold.append((g["x"] + g["len"], F.Ln + 1, self.zf - self.rad(self.xd) - SKIN - 0.4 - RING - self.td, self.zf + self.rad(self.xd) + SKIN + 0.4 + RING + self.td))

    def rad(self, x):
        """Radio por dentro del conducto."""
        g = self.g
        k = min(max((x - self.xd) / max(self.F0.Ln - self.xd, 1.0), 0.0), 1.0)
        return g["r_t"] + (g["r_e"] - g["r_t"]) * k

    def least_zs(self, x0):
        """Lo más bajo que puede ir el asiento de la cola: por encima del conducto y de la turbina."""
        z = self.zf + self.rad(max(x0, self.xd)) + SKIN + 0.4 + RING + 0.1
        return max(z, self.zf + self.ro + RING + 0.1) if x0 < self.fb + self.tb + 3 else z

    def plan_power(self):
        return True

    def more_frames(self):
        """Las dos de la turbina y las dos de las tomas."""
        t, g = self.tp, self.g
        xa = min([s.xa for s in self.seats] + [q["xa"] for q in self.tubes])
        zones = [z for q in self.tubes for z in q["zones"]]
        self.w1 = min(g["Xj"], xa - 14.0)
        for a, e in zones:                                      # sin pisar el pasador
            if a - 4 < self.w1 + t and self.w1 - 88 < e:
                self.w1 = a - 0.1
        self.w0 = self.w1 - bb.BAY + 1.0
        return [self.fa, self.fb, self.w0, self.w1]

    def dodge(self, x):
        if min(abs(x - self.fa), abs(x - self.fb)) < 0.01:
            return x
        x = super().dodge(x)                                    # entre las dos de las tomas, ninguna: taparía la entrada de aire
        w0, w1 = getattr(self, "w0", None), getattr(self, "w1", None)
        return x if w0 is None or not w0 < x < w1 else w0 if x - w0 < w1 - x else w1

    def merge(self, fix):
        """Entre las dos cuadernas de la turbina, y pegada a ellas, no va ninguna otra."""
        a, e = self.fa - self.tp - 7, self.fb + self.tb + 7
        return super().merge([self.fa, self.fb] + [x for x in fix if not a < x < e])

    def kind_at(self, x):
        if min(abs(x - self.fa), abs(x - self.fb)) < 0.6:
            return "arch"
        if x > self.fb:
            return "ring"
        k = super().kind_at(x)
        return "ring" if k == "solid" else k

    def make_former(self, pid, name, x, kind, mat="ply", where="", how="Prueba primero las lengüetas, sin pegamento.", holes=()):
        if kind == "ring":
            r = max(self.rad(x), self.rad(x + self.tp)) + SKIN + 0.4
            p = super().make_former(pid, name, x, "solid", mat, "Detrás de la turbina: por dentro pasa el conducto.", how, [geo.circle(0, self.zf, r)])
            return p
        if kind != "arch":
            return super().make_former(pid, name, x, kind, mat, where, how, holes)
        p = super().make_former(pid, name, x, "solid", "birch", "Sujeta la turbina, que entra desde abajo.", "Pégala con epoxi. Las orejas de la turbina se atornillan a los dos listones de pino que van entre estas dos cuadernas.")
        P = p.out
        n = len(P)
        z0 = P[:, 1].min()
        i = next(i for i in range(n) if abs(P[i, 1] - z0) < 0.05 and abs(P[(i + 1) % n, 1] - z0) < 0.05 and P[i, 0] < 0 < P[(i + 1) % n, 0])
        a = np.linspace(math.pi, 0, 49)
        U = [(-self.ro, z0), *np.c_[self.ro * np.cos(a), self.zf + self.ro * np.sin(a)], (self.ro, z0)]
        p.out = geo.ccw(np.vstack([np.roll(P, -(i + 1), 0), U]))
        self.arches.append((p, x, z0))
        return p

    def make(self):
        self.arches = []
        return super().make()

    # ------------------------------------------------------------------ trampilla, tomas y conducto
    def no_deck(self, run, key, name, up, a, e, where):
        g = self.g
        x0, x1 = self.fa + self.tb / 2, self.fb + self.tb / 2
        if up or not a <= x0 < x1 <= e:
            return super().no_deck(run, key, name, up, a, e, where)
        super().no_deck(run, key, name, up, a, x0 - 0.3, where)
        super().no_deck(run, key, name, up, x1 + 0.3, e, where)
        n = len(self.J)
        p = self.deck("fan_door", "Trampilla de la turbina", False, x0, x1, "En la panza, debajo de la turbina.")
        p.how = "Va suelta, con cuatro tornillitos: por aquí entra y sale la turbina. La veta va de lado a lado."
        for j in self.J[n:]:
            j["glue"] = "seco"
        self.hatch_fan = p
        r = g["D"] / 2 + 0.8
        for i, (q, x, z0) in enumerate(self.arches, start=1):   # el tapón: cierra la U por debajo de la turbina y la apoya
            a, w = np.linspace(math.pi, 2 * math.pi, 41), self.ro - 0.3
            low = float(max(self.H.bot_in(x), self.H.bot_in(x + self.tb))) + 0.1
            Q = [(-w, low), (w, low), (w, self.zf - 0.5)] + [(r * math.cos(v), self.zf - 0.5 + r * math.sin(v)) for v in a[::-1]] + [(-w, self.zf - 0.5)]
            k = geo.BPart(f"fan_plug_{i}", f"Tapón de la turbina {i}", "former", "birch", 3, self.b, geo.ccw(geo.tidy(Q, 0.3)), grain="free", where="Pegado a la trampilla, dentro de la U de su cuaderna.",
                          how="Cierra el paso al aire por debajo de la turbina. Pégalo a la trampilla con todo montado, para que entre justo.")
            k.put(geo.frame((x, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
            s = float(self.H.floor.u(x + self.tb / 2))
            self.J.append(geo.joint(k, k.feat("hatch", "edge", [(-w, low), (w, low)]), p, p.feat(k.id, "face", [(-w, s), (w, s)]), "edge", "epoxi"))
            self.parts.append(k)

    def close(self, G):
        super().close(G)
        H, b, g, z = self.H, self.b, self.g, self.zf
        P, S, J = self.parts, self.sticks, self.J
        t3 = geo.t_real(b, "balsa", 3)
        # --- largueritos de pino para las orejas
        a, e = self.fa + self.tb + 0.2, self.fb - 0.2
        y = float(min(H.inner(a), H.inner(e))) - 2.6
        S.append(geo.Stick("fan_rail", "Listón de la turbina", "pine", [(a, y, z), (e, y, z)], sec=[8.0, 5.0], qty=2, both=True, group="longeron", wide=(0, 1.0, 0),
                           where="Entre las dos cuadernas de la turbina, pegado al lateral, a media altura. A él se atornillan las orejas de la turbina."))
        # --- tomas de aire
        a, e = self.w0 + self.tp + 9.0, self.w1 - 9.0
        x = np.linspace(a, e, 9)
        zt, zl = float(H.top_in(x).min()) - 11.0, float(H.bot_in(x).max()) + 11.0
        A = 0.5 * 1.05 * g["afan"]                              # lo que tiene que pasar por cada lado
        hw = min(max(A / (e - a) * 1.12, 0.45 * (zt - zl)), zt - max(zl, float(np.max(self.tray_z(x))) + self.tp + 2))
        zw = (zt - hw, zt)
        self.win = (a, e, *zw)
        for part, turn in [(self.side, False)] + [(k["part"], True) for k in self.D if k["x0"] < (a + e) / 2 < k["x1"]]:
            Q = bb.window(self.u(a), zw[0], self.u(e), zw[1], 6.0)
            part.hole(Q[:, ::-1] if turn else Q)
        hs = hw + 6.0
        wm = 1.0 * g["afan"] / 2 / hs
        s0, s1 = a - 14.0, e + 8.0
        Y = lambda v: H.half(np.asarray(v, float))
        zm = (zw[0] + zw[1]) / 2
        gx = np.linspace(s0, s1, 7)
        base = np.c_[gx, Y(gx) + 0.1]
        p0, p1 = np.array([s0, float(Y(s0)) + wm]), np.array([s1, float(Y(s1)) + 1.5])
        n_ = np.array([-(p1 - p0)[1], (p1 - p0)[0]]) / np.linalg.norm(p1 - p0)       # hacia fuera
        for i, (sg, nm) in enumerate(((1, "de arriba"), (-1, "de abajo")), start=1):
            Q = np.vstack([base, [tuple(p1), tuple(p0)]])
            k = geo.BPart(f"intake_lip_{i}", f"Tabla {nm} de la toma de aire", "nacelle", "balsa", 3, b, geo.ccw(geo.tidy(Q - (s0, 0), 0.3)), qty=2, mirror=True, split="butt", where="Por fuera del lateral, tumbada, " + ("por encima" if sg > 0 else "por debajo") + " de la ventana.",
                          how="Pega su canto curvo al lateral.")
            k.put(geo.frame((s0, 0, zm + sg * hs / 2 - (0 if sg > 0 else t3)), (1, 0, 0), (0, 1, 0)))
            zz = zm + sg * (hs / 2 + t3 / 2)
            J.append(geo.joint(k, k.feat("side", "edge", base - (s0, 0)), self.side, self.side.feat(k.id, "face", [(self.u(v), zz) for v in gx]), "edge", "blanca"))
            P.append(k)
            k.stage = "tomas"
        L = float(np.linalg.norm(p1 - p0))
        U = (p1 - p0) / L
        o = p0 + n_ * (t3 + 0.1)
        c = geo.BPart("intake_cheek", "Tabla de fuera de la toma de aire", "nacelle", "balsa", 3, b, geo.rect(0, -hs / 2 - t3, L, hs / 2 + t3), qty=2, mirror=True, split="butt", where="Por fuera, cerrando la toma. Delante queda la boca, abierta.",
                      how="Lija redondo el borde de la boca.")
        c.put(geo.frame((o[0], o[1], zm), (U[0], U[1], 0), (0, 0, 1)))
        c.stage = "tomas"
        for i, sg in ((1, 1), (2, -1)):
            k = next(q for q in P if q.id == f"intake_lip_{i}")
            v = sg * (hs / 2 + t3 / 2)
            J.append(geo.joint(k, k.feat("cheek", "edge", [p0 - (s0, 0), p1 - (s0, 0)]), c, c.feat(k.id, "face", [(0, v), (L, v)]), "edge", "blanca"))
        P.append(c)
        self.intake = {"A": 2 * wm * hs, "win": 2 * hw * (e - a), "wm": wm, "hs": hs}
        # --- el paso por dentro: lo más estrecho, encima de la batería
        E, xs = self.E["batt"], np.linspace(max(a + 5, self.xs0), max(self.xm - 5, a + 6), 25)
        bat = self.want if self.want is not None else self.xm - E["len"] / 2      # (ahí va la batería; por delante de ella ya ha entrado parte del aire)
        self.flow = 0.0
        for v in xs:
            free = 2 * (float(H.inner(v)) - self.leg) * (float(H.top_in(v)) - float(self.tray_z(v)) - self.tp) - E["w"] * E["h"] * (abs(v - bat) < E["len"] / 2 + 3)
            self.flow = max(self.flow, HUB * g["afan"] * min((v - a) / (e - a), 1.0) / max(free, 1.0))
        # --- conducto de salida
        x1 = self.X1 + 1.0
        r0, r1 = self.rad(self.xd), self.rad(x1)
        self.bulk = geo.Bulk("duct", "Conducto de salida", "block", [geo.Shell(*_tube(self.xd, x1, 0.0, z, r0, SKIN, r1, m=6), both=False)], 2 * math.pi * r0 * (x1 - self.xd) * SKIN * 1.38e-3, ((self.xd + x1) / 2, 0, z),
                             where="De la turbina a la cola, por dentro de las cuadernas con agujero.",
                             buy=f"Conducto de salida: hoja de poliéster de 0,35 mm de {geo.num(math.ceil(x1 - self.xd))} × {geo.num(math.ceil(2 * math.pi * r0 + 15))} mm, enrollada")
        self.bulk.stage = "conducto"
        S.append(self.bulk)
        fan = geo.Bulk("fan", "Turbina", "block", [v3.Rod([(g["x"], 0, z), (g["x"] + g["len"], 0, z)], g["D"] / 2 - 0.2, both=False)], 0.0, (g["x"] + g["len"] / 2, 0, z), group="motor", where="Entre sus dos cuadernas.")
        fan.stage = "turbina"
        S.append(fan)
        put_buy(self.ctx, 1, f"1 turbina eléctrica de {geo.num(g['D'])} mm con su variador")
        self.ctx["warn"]("info", "La turbina respira por dentro del cuerpo: sella las juntas con cola y deja el paso libre, sin cables sueltos.")
        if self.flow > 1:
            self.ctx["warn"]("warn", "Encima de la batería pasa poco aire para la turbina: usa una batería más plana.")

    def info(self):
        i, g = super().info(), self.g
        xf = g["x"] + g["len"] / 2
        i["esc_x"] = g["x"] - 45.0
        i["doublers"] = i["doublers"] + [(self.fa, self.fb + self.tb)]      # (ahí el lateral no se parte: lo cruzan los listones de la turbina)
        i["turbina"] = {"x": g["x"], "len": g["len"], "D": g["D"], "z": self.zf, "duct": (self.xd, self.X1), "r": self.rad, "libre": "esquinas"}
        i["equipo"] = [{"que": "motor", "x": xf}, {"que": "variador", "x": i["esc_x"]}]
        i["pasos"] = [
            {"key": "tomas", "title": "Tomas de aire", "wait": "Cola blanca: 1 hora.", "after": "roof", "dir": (0, 1, 0), "far": (0, 70, 0),
             "text": ["Pega las dos tablas tumbadas por fuera del lateral, una por encima y otra por debajo de la ventana.", "Cierra por fuera con la tercera tabla. La boca queda delante.", "Redondea la boca con la lija: el aire entra mejor."]},
            {"key": "conducto", "title": "El conducto de salida", "wait": "", "after": "plates", "dir": (1, 0, 0), "far": (200, 0, 0),
             "text": ["Enrolla la hoja de plástico y métela por la cola, por dentro de los agujeros de las cuadernas.", "Suéltala: se abre y se ajusta sola. Marca el solape, sácala, ciérrala con cinta y vuelve a meterla.", "Pégala a las cuadernas con unas gotas de epoxi."]},
            {"key": "turbina", "title": "La turbina", "wait": "", "after": "film", "dir": (0, 0, -1), "far": (0, 0, -120),
             "text": ["Mete la turbina desde abajo y atornilla sus orejas a los listones de pino.", "Une la turbina y el conducto con una vuelta de cinta, sin escalón por dentro.", "Cierra la trampilla: los dos tapones aprietan la turbina por debajo.", "Pruébala con el avión bien sujeto y la boca de las tomas libre."]}]
        i["figs"] = [{"title": "Turbina y conducto, vistos de lado", "note": "El morro va a la izquierda.", "ids": ["^fan_", "^intake_"], "ghost": ["^side$"], "view": "lado"}]
        return i


def build(d, b, SS, F, wi, ctx):
    from mech3d.balsa_caja import wanted
    if not hasattr(ctx["kit"], "bat_x"):
        wanted(ctx["kit"], b, ctx)
    B = Turbina(d, b, SS, F, ctx)
    out = B.make()
    ctx["kit"].one("body").z.setdefault("use", {})["paso de aire"] = B.flow
    return out


def stations(kit, comp, b):
    return {}


def check(kit, comp, b, acro):
    """Lo del cuerpo (balsa_caja) y, además, la turbina: su empuje, el peso del avión, y su propio tirón a 10 g, por los dos listones pegados al lateral; tomas y salida."""
    from mech3d import balsa_caja, balsa_mass
    o = balsa_caja.check(kit, comp, b, acro)
    d, F, g = kit.d, kit.F, data(kit.d, kit.F)
    M, E = d["mass"]["target_g"] / 1000, balsa_mass.elec(d)
    T = 1.5 * (M * bc.G + 10 * bc.G * E["motor_g"] / 1000)
    ln = g["len"] - 22.0
    o["use"]["listones de la turbina pegados"] = bc.glued(T, 2 * ln * 8.0, "balsa")
    o["use"]["salida de la turbina"] = 0.75 * g["afan"] / (math.pi * g["r_e"] ** 2)
    o["use"]["paso de aire"] = 0.0
    o["bad"] = o["bad"] or next((("cuerpo", round(v, 2)) for v in o["use"].values() if v > 1), None)
    return o


# ------------------------------------------------------------------------------------------------------------ el hueco «motor»: todo lo hace el cuerpo
def motor_build(d, b, SS, F, bi, ctx):
    return [], [], [], {}


def motor_check(kit, comp, b, acro):
    return {"use": {}, "bad": None}
