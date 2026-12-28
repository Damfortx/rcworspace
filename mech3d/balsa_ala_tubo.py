"""BALSA: alas en dos mitades sueltas, ensartadas en un tubo de carbono a escuadra con el cuerpo (docs/avion/specs/balsa_todos.md §1.2 y §2.3). Encargo A.

    media_*    el ala atraviesa el cuerpo por el medio        flecha_*   larguero en flecha (12 a 35°)
    enmedio_*  la de en medio de un triplano: el tubo atraviesa las placas de la cabaña        alita_*    la alita de abajo de un parasol
El tubo va SIEMPRE detrás del larguero: en la costilla de fuera, donde más tira, pasa pegado a él; en la de la raíz, que no lleva ranura, queda más lejos y esa costilla
lleva la fuerza de uno a otro trabajando a flexión. El ala se saca para guardarla: un tornillo de nailon por mitad y un pasador que no la deja girar.
"""
import math

import numpy as np

from mech3d import balsa_ala as al, balsa_calc as bc, balsa_geo as geo
from mech3d.balsa_ala import A
from mech3d.balsa_wing import ip

R = geo.RULES
PLAY = R["rod_play"]


def side_y(S, F):
    """Y de la cara de fuera del cuerpo donde apoya el ala: lo más ancho a lo largo de la raíz (ahí el lateral va recto)."""
    return max(float(F.ab(min(max(x, 0.0), F.Ln))[0]) for x in np.linspace(S.x0 - 4, S.x0 + S.cr + 4, 40))


TWO = 14.0                                                      # separación de las costillas que cogen la punta del tubo cuando una sola no basta


def tube_fit(P, sa, M, b, hc, wc, want, high, back=0.72):
    """La unión: el tubo más corto y fino que aguanta. Prueba brazos de 10 en 10 mm, desde `want` hacia fuera y luego más cortos (con diedro, el tubo recto se sale del ala).
    Si la costilla de fuera no puede sola, dos o tres (cada TWO mm). Devuelve el dict de lo mejor (`tube_use` = {cuenta: parte}); vale si todo es ≤ 1."""
    ply, t, best = geo.t_real(b, "ply", 3), geo.t_nom(b, 3), None
    cth, tth = math.cos(math.radians(P.theta)), math.tan(math.radians(abs(P.theta)))
    for arm in [*np.arange(want, max(high, want) + 0.1, 10.0), *np.arange(want - 10, 49.9, -10.0)]:
        sv = sa + arm
        if sv > 0.92 * P.Le:
            continue
        for D, d in bc.TUBES:
            u = bc.round_bend(M, D, d)
            if u > 1:
                continue
            off = max(ply / 2 + ply + 0.2, wc / 2 + R["rod_cap"]) / cth + 1.5 * tth + D / 2      # del centro del alma al eje del tubo, donde más cerca pasan
            x = max(float(P.x_spar(sa)), float(P.x_spar(sv))) + off
            n0, wall = al.rod_line(P, x, D, sa, sv + 3, P.tan)
            if wall < 1.5 or x > P.x_le(sa) + back * P.chord(sa) or x > P.x_le(sv) + back * P.chord(sv):
                break                                           # (uno más gordo tampoco cabe)
            e0, ev = x - float(P.x_spar(sa)), x - float(P.x_spar(sv))
            h0, hv = P.H(sa, float(P.x_spar(sa))) - 2 * hc, P.H(sv, float(P.x_spar(sv))) - 2 * hc
            for two in (1, 2, 3):
                F = M / (arm - t - (two - 1) * TWO / 2)
                mat = next((m for m in ("ply", "birch") if max(bc.crush(F, D, t, m), bc.rect_bend(F * e0, t, h0, m), bc.rect_bend(F * ev / two, t, hv / 2, m)) <= 1), "birch")
                rib = bc.rect_bend(F * ev / two, t, hv / 2, mat)
                if rib <= 1:
                    break
            low_h = min(P.H(s, float(P.x_spar(s))) for s in np.linspace(sa, sv, 9)) - 2 * hc
            tau = 1.5 * F / (3 * t * max(low_h, 1.0))
            pack = "ply" if tau <= R["tau_ply"] else "birch"
            root = bc.rect_bend(F * e0, t, h0, mat)
            double = root > 1                                   # otra capa de abedul pegada a la raíz, del alma al tubo
            use = {"tubo": u, "apoyo": bc.crush(F, D, t, mat), "raíz": root / (1 + double), "costilla": rib, "alma": tau / R["tau_ply" if pack == "ply" else "tau_birch"],
                   "encolado": F * (1 / cth) / (3 * t * h0) / bc.GLUE["wood"]}      # el extremo del alma y sus dos refuerzos, a tope contra la raíz, con epoxi
            q = {"two": two, "root2": double, "reach": sv, "arm": arm - t, "rod_d": D, "rod_in": d, "rod_x": [x], "n0": n0, "rib_mat": mat, "pack_mat": pack, "tau": tau, "F": F, "tube_e": (e0, ev), "tube_use": use}
            worst = max(use.values())
            if best is None or worst < best[0]:
                best = (worst, q)
            if worst <= 1:
                return q
            break
    return best and best[1]


def pin_spots(P, sa, x, wc, x_max=None, d=A["pin"]):
    """Los dos sitios posibles del pasador en la raíz: lo más lejos del tubo por delante y por detrás, donde el ala tenga alto."""
    c, xl, xs = P.chord(sa), P.x_le(sa), float(P.x_spar(sa))
    st = (sa, sa + A["bay0"] + 3)                               # va cogido en las dos primeras costillas: tiene que caber en las dos, por detrás del listón del borde de ataque
    ok = lambda q: all(min(P.H(s, q - 3), P.H(s, q + 3)) >= d + 3.9 and q > P.x_le(s) + min(max(5.0, 0.035 * P.chord(s)), A["le_max"]) + 8 for s in st)
    L = [q for q in np.arange(xl + max(18.0, 0.07 * c), min(xl + 0.9 * c, x_max or 1e9), 1.0) if ok(q)]
    return [f(k) for f, k in ((min, [q for q in L if q < xs - wc / 2 - 10]), (max, [q for q in L if q > x + 14])) if k]


def twist_use(z, P, S, sa, q):
    """Lo que tiene que aguantar la raíz para que el ala no gire sobre el tubo, con el pasador en la X `q`. La media carga del ala actúa entre el 25 y el 40 % de la cuerda media.
    · Lo que se aparta del larguero (Tc) llega por la chapa cerrada de delante: a la costilla de la raíz le entra repartido por todo su borde, y casi no la dobla.
    · Lo que se aparta el larguero del tubo por ir en flecha (Ts) llega por el propio larguero, y ése sí: dobla la costilla de la raíz entre el larguero y el pasador."""
    x, hc, xs = z["rod_x"][0], z["cap"][0], float(P.x_spar(sa))
    g = np.linspace(sa * P.cos / S.L, 1, 60)
    c, xl = np.array([S.chord(t) for t in g]), np.array([S.xle(t) for t in g])
    s_ = float((c * g).sum() / c.sum()) * P.L                   # estación donde actúa la carga
    H, d, t = bc.lift(z["W"], z["n"]) / 2, abs(q - x), 3.0
    Ts = H * abs(float(P.x_spar(s_)) - x)
    Tc = H * max(abs(float((c * (xl + f * c)).sum() / c.sum()) - float(P.x_spar(s_))) for f in (0.25, 0.40))
    U, L = P.faces(sa)[:2]
    v = np.linspace(P.x_le(sa), xs, 60)
    a = np.r_[0, np.cumsum(np.diff(v) * (ip(U, v) - ip(L, v))[1:])]
    box, use = max(float(a[-1]), 1.0), 0.0
    for k in np.linspace(q, x, 40)[1:]:
        f = abs(k - q) / d
        near = abs(f - float(np.interp(k, v, a)) / box) if q < xs else f
        M = Ts * f + Tc * near
        use = max(use, bc.rect_bend(M, t, max(P.H(sa, k) - 2 * hc, 1.0), z["rib_mat"], 1 + (z["root2"] and k > xs)))
    return {"pasador": bc.crush((Ts + Tc) / d, z["pin_d"], t, z["rib_mat"]), "giro": use, "torsion": Tc / (2 * box * z["e"]) / bc.LIM["balsa"]["shear"], "borde": Tc / (2 * box * t) / bc.GLUE["balsa"]}


def size(d, S, F, b, acro, mk=None, back=0.72, rib=None, y=None, x_max=None):
    tc, e_size = al.skin_size(d)
    mk = mk or (lambda e, sa=0.0: al.Panel(S, e, sa=sa))
    P = mk(geo.t_nom(b, e_size))
    z = al.base(d, S, F, b, acro, P, tc, e_size, rib)
    y = side_y(S, F) if y is None else y
    sa = y / P.cos
    P = mk(z["e"], sa)
    z.update(panel=P, theta=P.theta, mk=lambda e: mk(e, sa), sa=sa, root_tilt=P.g, dz=0.0, y=y, left=max(z["left"], R["side_min"]))
    Mr = bc.moment_at(S, y, z["Mr"])
    z["M0"] = Mr
    if not al.caps(z, P, S, b, Mr, sa):
        return z
    q = tube_fit(P, sa, Mr, b, *z["cap"], max(A["arm"][0], A["arm"][1] * d["wing"]["span"] * 0.8), A["arm"][2] * P.Le, back)
    if q is None:
        z["bad"] = ("rod", round(Mr / 1000, 1))
        return z
    z["use"].update(q.pop("tube_use"))
    z.update(q)
    z["pin_x"], z["x_max"], spots = None, x_max, []
    for z["pin_d"] in (A["pin"], 3.0):                           # de 4 mm; en las alas más pequeñas, de 3
        spots = spots or [(twist_use(z, P, S, sa, k), k) for k in pin_spots(P, sa, z["rod_x"][0], z["cap"][1], x_max, z["pin_d"])]
        if spots:
            break
    if spots:
        u, z["pin_x"] = min(spots, key=lambda k: (max(k[0]["giro"], k[0]["pasador"], 0.6), -abs(k[1] - z["rod_x"][0])))
        z["use"].update(u, torsion=max(u["torsion"], al.torsion(P, S, z["W"], z["n"], z["e"], sa)))
    else:
        z["bad"] = ("joint", 0.0)
    worst = max(z["use"], key=z["use"].get)
    if z["use"][worst] > 1:
        z["bad"] = ("joint" if worst != "torsion" else "spar", round(z["use"][worst], 2))
    h = al.servo_room(d, P)
    if h is not None:
        z["servo_h"] = h
        if h < R["servo_min"] and z["bad"] is None:
            z["bad"] = ("servo", round(h, 1))
    return z


class Tubo(al.Suelta):
    """Media ala que se ensarta en el tubo."""
    step = ("Pon las alas en el cuerpo", ["Mete el tubo de carbono por los dos lados del cuerpo, a escuadra. No lo pegues al ala.", "Conecta el cable del servo y ensarta cada mitad del ala hasta que su costilla toque el cuerpo.",
                                          "El pasador entra en su agujero: así el ala no gira.", "Aprieta el tornillo de nailon desde dentro del cuerpo. Para guardar el avión, quítalo y saca las alas."])

    def rods(self):
        z, P = self.z, self.P
        self.n0, w = al.rod_line(P, z["rod_x"][0], z["rod_d"], self.sa, z["reach"] + 3, P.tan)
        self.n0, self.rod_wall = [self.n0], [w]
        self.fall = P.tan

    def root_bays(self):
        r1, rv = super().root_bays()
        self.ctx = dict(self.ctx, stations=(*self.ctx.get("stations", ()), *(q for q in ((rv - k * TWO) * self.P.cos for k in range(1, self.z["two"])) if all(abs(q - a) > 9.0 for a in self.ctx.get("stations", ())))))      # (si alguien ya pide una costilla al lado, vale ésa)
        return r1, rv

    def at_root(self, k, y):
        """Altura, en el dibujo de la raíz, del eje horizontal k."""
        return self.n0[k] * self.P.cos - (self.sa * self.P.cos + y) * self.P.tan

    def root_holes(self, r, p, loc):
        z, D, y = self.z, self.z["rod_d"], self.t0 / 2
        x, xf = z["rod_x"][0], p.x0
        Ui, Li = r.faces
        H, mid = (lambda q: float(ip(Ui, q) - ip(Li, q))), (lambda q: float(ip(Ui, q) + ip(Li, q)) / 2)
        v = self.at_root(0, y)
        C = geo.circle(x - xf, v, (D + PLAY) / 2)
        p.hole(C)
        p.feat("rod_1", "hole", C, D + PLAY)
        r.busy.append((x - D / 2, x + D / 2))
        # detrás del tubo, el cable del servo y el tornillo; el pasador, lo más lejos que se pueda del tubo
        end = min(r.xe - 6.0, (z["x_max"] or 1e9) + 4)                                        # (la primera bahía va chapada entera: vale hasta donde haya alto)
        self.cable = self.screw = None
        self.pin, self.pin_d = z["pin_x"], z["pin_d"]
        ok = lambda q, d, m: H(q - d / 2) >= d + 2 * m and H(q + d / 2) >= d + 2 * m
        lim = (self.pin if self.pin and self.pin > x else end + 6) - 12
        x1 = x + D / 2 + 3
        if self.servo:
            d_ = next((c for c in (R["cable_d"], 8.0, 6.0) if x1 + c < lim - 6 and ok(x1 + c / 2 + 1, c, 2.0)), None)
            if d_:
                self.cable = (x1 + d_ / 2 + 1, d_)
                x1 += d_ + 2
        for self.nut in A["nuts"]:
            n_ = self.nut[1]
            scr = [q for q in np.arange(x1 + 6, lim + 0.1, 0.5) if ok(q, n_, 2.5)]
            front = [q for q in np.arange(xf + 8, self.xs(r.sm) - self.wc / 2 - 8, 0.5) if ok(q, n_, 2.5) and (self.pin is None or abs(q - self.pin) > 10)]      # raíz corta: delante del larguero
            if scr or front:
                self.screw = min(scr, key=lambda q: abs(q - (x1 + lim) / 2)) if scr else front[-1]
                break
        self.vz = {}
        for nm, q, d_ in (("cable", self.cable and self.cable[0], self.cable and self.cable[1]), ("nut", self.screw, self.nut[1]), ("pin", self.pin, self.pin_d + 0.1)):
            if q is None:
                continue
            C = geo.circle(q - xf, mid(q) - y * self.P.tan * (nm == "pin"), d_ / 2)      # (el pasador va a nivel: a medio grosor cae más abajo que en la cara, como el tubo)
            p.hole(C)
            self.vz[nm] = mid(q)
            if nm == "pin":
                p.feat("pin", "hole", C, d_)
        r.busy += [(q - 6, q + 6) for q in (self.pin, self.screw) if q is not None] + ([(self.cable[0] - 7, self.cable[0] + 7)] if self.cable else [])
        if self.pin is not None:                                # del tubo al pasador, entera: es lo que no deja girar el ala
            r.busy.append((min(self.pin, x), max(self.pin, x)))
        self.windows(r, p, Ui, Li)
        p.how += " Antes de cerrar el ala, clava en ella la tuerca de garra, por la cara de dentro del ala, con epoxi."
        if self.pin is None or self.screw is None:
            self.ctx["warn"]("warn", "La raíz del ala es muy corta: no cabe el pasador o el tornillo. Sujeta el ala con cinta de fibra por arriba y por abajo.")

    def world_root(self, x, v, y):
        """Punto del avión en la raíz: X, altura en su plano, y mm hacia la punta."""
        return geo.at(self.plane(y, 0.0), [[x, v, 0.0]])[0]

    def rib(self, r):
        p = super().rib(r)
        if r.i == 1 and self.pin is not None:                    # el pasador va cogido en las dos primeras costillas
            Q = self.world_root(self.pin, self.vz["pin"], 0.0)
            _, x, v = self.to_panel((Q[0], r.sm * self.P.cos, Q[2]))
            U, L = self.prof(r)[2:]
            if min(float(ip(U, x)) - v, v - float(ip(L, x))) > self.pin_d / 2 + 1.7:
                C = geo.oval(x - p.x0, v, self.pin_d + 0.2, self.pin_d + 0.2 + r.t * abs(self.P.tan))
                p.hole(C)
                p.feat("pin", "hole", C, self.pin_d + 0.2)
                self.pin_far = r
        return p

    def busy_far(self, r):
        return [(self.pin - 6, self.pin + 6)] if r.i == 1 and self.pin is not None else []

    pin_far = None

    def inside(self):
        """La segunda capa de la raíz, si hace falta: del refuerzo del alma a detrás del tubo, por la cara de dentro del ala."""
        z = self.z
        if not z["root2"]:
            return
        r, x, D = self.ribs[0], z["rod_x"][0], z["rod_d"]
        p0, (Ui, Li) = r.part, r.faces
        a = self.xs(self.sa + 2 * self.t0) + 1.5 * self.ply / math.cos(math.radians(self.P.theta)) + 0.8
        c = x + D / 2 + (3.0 if self.cable else 10.0)
        g = np.linspace(a, c, 24)
        p = self.part("root_double", "Segunda capa de la raíz", "rib", r.mat, 3, np.r_[np.c_[g - a, ip(Li, g) + 0.4], np.c_[g - a, ip(Ui, g) - 0.4][::-1]], qty=2, mirror=True, grain="free",
                      where="Pegada a la costilla de la raíz, por dentro del ala, del alma al tubo.", how="Con epoxi en toda la cara. Pasa el tubo mientras seca, sin pegarlo, para que los agujeros casen.")
        p.stage = self.key("root")
        C = geo.circle(x - a, self.at_root(0, 1.5 * self.t0), (D + PLAY) / 2)
        p.hole(C)
        p.feat("rod_1", "hole", C, D + PLAY)
        p.x0 = a
        p.put(self.root_plane(2 * self.t0, a))
        self.glue(p, p.feat("face", "face", p.out), p0, p0.feat("double", "face", p.out + (a - p0.x0, 0)), "face", "epoxi")
        self.parts.insert(self.parts.index(p0) + 1, p)
        self.root2 = p

    root2 = None

    def joiners(self):
        z, D = self.z, self.z["rod_d"]
        self.rod_sticks = []
        Yv = z["reach"] * self.P.cos + 2.0
        c = self.world_root(z["rod_x"][0], self.at_root(0, 0.0), 0.0)
        q = geo.Stick("tubo", "Tubo de las alas", "tube", [(c[0], -Yv, c[2]), (c[0], Yv, c[2])], d=D, d_in=z["rod_in"], group="rod",
                      where="Atraviesa el cuerpo y entra en las dos mitades del ala, detrás del alma. No se pega al ala.")
        q.stage = self.step_key()
        self.sticks.append(q)
        self.rod_sticks.append(q)
        for r in self.ribs[:self.rv + 1]:
            self.glue(r.part, r.part.get("rod_1"), q, None, "rod", "seco")
        if self.root2 is not None:
            self.glue(self.root2, self.root2.get("rod_1"), q, None, "rod", "seco")
        if self.pin is not None:
            a = self.world_root(self.pin, self.vz["pin"], 0.0)
            far = (self.pin_far.s + 1.0) * self.P.cos if self.pin_far else a[1] + self.t0 + 4
            k = geo.Stick("pasador", "Pasador del ala", "carbon", [(a[0], a[1] - A["pin_in"], a[2]), (a[0], far, a[2])], d=self.pin_d, qty=2, both=True, group="rod",
                          where="Pegado con epoxi en las dos primeras costillas; asoma 12 mm y entra en el cuerpo, para que el ala no gire.")
            k.stage = self.key("flip")
            self.sticks.append(k)
            for r in [self.ribs[0], *([self.pin_far] if self.pin_far else [])]:
                self.glue(r.part, r.part.get("pin"), k, None, "rod", "epoxi")
        self.ctx["buy"].append({"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 2, "text": f"2 tornillos de nailon M{self.nut[0]} con tuerca de garra para sujetar las alas"})

    def step_key(self):
        return "alas_puestas" + (("_" + self.pre.rstrip("_")) if self.pre else "")

    def info(self):
        o = super().info()
        z = self.z
        at = lambda x, v: self.world_root(x, v, 0.0)
        t = at(z["rod_x"][0], self.at_root(0, 0.0))
        C = self.P.faces(self.sa)
        raiz = geo.at(self.plane(0.0, 0.0), np.c_[np.r_[C[0][:, 0], C[1][::-1, 0]], np.r_[C[0][:, 1], C[1][::-1, 1]] / self.rc, np.zeros(len(C[0]) + len(C[1]))])
        u = {"kind": self.union, "y": z["y"], "tubo": {"x": float(t[0]), "z": float(t[2]), "d": z["rod_d"], "d_in": z["rod_in"], "L": z["reach"] * self.P.cos + 2.0 - z["y"]}, "raiz": raiz[:, [0, 2]].tolist(), "F": z["F"]}
        for nm, k, x, d_ in (("pin", "pin", self.pin, self.pin_d), ("tornillo", "nut", self.screw, self.nut[2]), ("cable", "cable", self.cable and self.cable[0], self.cable and self.cable[1])):
            q = at(x, self.vz[k]) if x is not None and k in self.vz else None
            u[nm] = {"x": float(q[0]), "z": float(q[2]), "d": d_} if q is not None else None
        o["_tubo"] = self.rod_sticks[:1]
        o.update(union=u, sin_pasos=["join", "centre", "mount"],
                 textos={"root": ["Pega con epoxi los refuerzos a las dos caras del alma: por aquí pasa toda la fuerza del ala.", "Clava la tuerca de garra en la costilla de la raíz.", "Pega esa costilla con epoxi contra el extremo del alma. Mete el tubo sin pegarlo: así todo queda alineado."],
                         "bot": ["Sin sacar el ala de las cunas, pega las chapas de abajo.", "Antes, comprueba que el tubo entra y sale suave, y que la tuerca y el pasador están bien pegados.", "Déjala secar en ellas: aquí queda fija la forma del ala."]},
                 pasos=[{"key": self.step_key(), "title": self.step[0], "wait": "", "text": self.step[1], "after": "roof", "dir": (0, 1.0, 0), "far": (0, 80, 0)}])
        return o


# ------------------------------------------------------------------------------------------------------------ las familias
def _fondo(d):
    """Sin cola y con una sola deriva, el cuerpo de madera acaba en la bisagra del timón: el pasador del ala tiene que quedar delante. None: no hace falta."""
    v = d.get("vtail") or {}
    if (d.get("tail") or {}).get("type") != "none" or (d.get("tail") or {}).get("fins", 1) != 1 or not v.get("on") or not (v.get("rudder") or {}).get("on"):
        return None
    return v["x"] + v["rudder"]["hinge"] * v["root_chord"] - 14.0


def media_size(d, S, F, b, acro=False):
    return size(d, S, F, b, acro, x_max=_fondo(d))


def media_build(d, b, SS, F, ctx):
    return al.finish(Tubo(d, b, SS, F, ctx), ctx)


flecha_size, flecha_build = media_size, media_build


def delta_size(d, S, F, b, acro=False):
    """Delta: el larguero va casi a escuadra con el cuerpo, saliendo del 30 % de la cuerda de la punta (ahí el ala tiene su sitio más estrecho). Se inclina lo justo, hasta 11°,
    para que entre él y el elevón quepa el servo."""
    q = d["wing"].get("ailerons") or {}
    best = None
    for ang in (0.0, 4.0, 8.0, 11.0):
        def mk(e, sa=0.0, ang=ang):
            P = al.Panel(S, e, sa=sa)
            x1 = P.x_at(P.Le, 0.30)
            a = x1 - math.tan(math.radians(ang)) * (P.Le - sa)
            P.x_spar = lambda s: a + (x1 - a) * (np.asarray(s, float) - sa) / (P.Le - sa)
            P.theta = ang
            return P
        P = mk(1.0, side_y(S, F))
        room = P.L
        if q.get("on"):
            m = 0.5 * (q["start"] + q["end"]) * P.L
            room = P.x_at(m, q["hinge"]) - float(P.x_spar(m))
        z = size(d, S, F, b, acro, mk=mk, back=0.88, rib=2 if d["mass"]["target_g"] < 1600 else 3, x_max=_fondo(d))
        if room >= 58 and z["bad"] is None:
            return z
        best = best or z
        if room >= 58:
            break
    return z if z["bad"] is None else best


delta_build = media_build


def media_resumen(kit, comp, S):
    return resumen(S)


flecha_resumen = delta_resumen = media_resumen


def resumen(S):
    """Los pasos cortos del plano, para un ala de dos mitades sueltas."""
    out = []
    for s in S:
        if s.startswith("Une las dos semialas"):
            out.append("Las dos mitades no se pegan entre sí: cada una se ensarta en el tubo de carbono y se sujeta al cuerpo con un tornillo de nailon.")
        elif s.startswith("Cierra el centro del ala"):
            out.append("Lija las dos mitades con las plantillas.")
        else:
            out.append(s)
    return out
