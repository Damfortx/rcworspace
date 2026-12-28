"""BALSA: el cuerpo corto con un solo tubo de cola (docs/avion/specs/balsa_todos.md §1.2). La caja de balsa_caja, que acaba detrás del ala, y un tubo de carbono metido por detrás en dos
cuadernas macizas: de ahí sale la cola. El tubo lo elige la cuenta (el tirón de la cola con su brazo); la cola va encima con abrazaderas (balsa_cola.una_*).
Nadie ha cortado ni volado nada de esto.
"""
import numpy as np

from mech3d import balsa_calc as bc, balsa_geo as geo
from mech3d.balsa_caja import CLEAR, Caja, wanted
from mech3d import balsa_caja as caja

INTO = 82.0                                                     # mm entre las dos cuadernas que cogen el tubo


def fin(kit):
    """Dónde acaba la caja: donde el dibujo o, si el ala llega más atrás, detrás de ella."""
    return max([kit.F.Ln] + [kit.SS[c.key].x0 + kit.SS[c.key].cr + 16.0 for c in kit.wings])


def tubo(kit, b):
    """El tubo y sus cuentas: {tube: (por fuera, por dentro), M, F, arm, x1, use}."""
    d, SS, W = kit.d, kit.SS, kit.wings[0].z
    M, n = d["mass"]["target_g"] / 1000, W["n"]
    T, x1 = SS.get("htail"), min(float(d["fuselage"]["boom"]["x1"]), (kit.call(kit.one("tail"), "needs", kit, kit.one("tail"), b) or {}).get("tubo", 1e9))
    xt = float(T.x0 + 0.25 * T.cr) if T is not None else x1 - 40
    f = bc.tail_load(M, n)
    arm = max(xt - fin(kit), 20.0)
    low = lambda q: f * arm ** 3 / (3 * bc.LIM["tube"]["E"] * bc.I_round(*q)) / (0.04 * arm)
    q = next((q for q in bc.TUBES if max(bc.round_bend(f * arm, *q), low(q)) <= 1 and q[0] >= d["fuselage"]["boom"]["d"] - 3), bc.TUBES[-1])
    side = 0.6 * f * arm                                        # la deriva, de lado: los mismos dos apoyos
    R = max(f * arm, side) / (INTO - 6) + f
    tp = geo.t_real(b, "ply", 3)
    use = {"tubo de la cola": bc.round_bend(f * arm, *q), "tubo: lo que baja": low(q), "cuadernas del tubo": bc.crush(R, q[0], tp, "ply"), "cuadernas pegadas": bc.glued(R, 4 * 15.0 * tp + 60.0 * tp, "wood")}
    return {"tube": q, "use": use, "arm": arm, "F": f, "x1": x1}


class Palo(Caja):
    def tail_needs(self, F):
        return {"X1": fin(self.kit), "rebaje": None, "cuadernas": []}

    def prepare(self, least, hold):
        F, D, xe = self.F0, self.kit.one("body").z["palo"]["tube"][0], fin(self.kit)
        z = float(F.zc(F.Ln))
        X = np.linspace(xe - INTO - 20, xe, 20)
        for c in self.kit.wings:                                # ni el ala apoyada ni el tubo de un ala que atraviesa: por debajo o por encima, lo más cerca del dibujo
            S, u = self.SS[c.key], c.info.get("union") or {}
            if u.get("kind") == "bayoneta":
                t = u["tubo"]
                if t["x"] > xe - INTO - 20:
                    g = (t["d"] + D) / 2 + 3.0
                    z = t["z"] - g if abs(t["z"] - g - z) <= abs(t["z"] + g - z) else t["z"] + g
            elif c.info.get("face"):
                x = X[(X > S.x0) & (X < S.x0 + S.cr)]
                if len(x):
                    up = c.info.get("mode") != "alta"
                    v = np.concatenate([np.ravel(c.info["face"](x, y, up)) for y in (0.0, D)])
                    z = max(z, float(v.max()) + D / 2 + 5.0) if up else min(z, float(v.min()) - D / 2 - 5.0)
        self.zt = z
        if self.motor:                                          # la bancada, entera en el cortafuegos
            a, c = self.bolt_ac
            least.append((0.0, 16.0, a + 3.8 + self.ts + CLEAR, c + 3.8 + self.td + CLEAR))
        w = D / 2 + 6.0
        least.append((xe - INTO - 24, xe + 60, w + self.ts, 0.0))
        hold.append((xe - INTO - 24, xe + 60, z - w - self.td, z + w + self.td))

    def more_frames(self):
        no = [(s.bolt - 22.0 - self.tp, s.bolt + 22.0) for s in self.seats]      # (la placa de los tornillos del ala)
        g = [x for x in np.arange(self.xz - INTO - 25, self.xz - 55, 0.5) if abs(self.dodge(x) - x) < 0.01 and all(x < a or x > e for a, e in no)]
        self.x_in = float(min(g, key=lambda x: abs(x - self.xz + INTO))) if g else self.dodge(self.xz - INTO)
        return [*super().more_frames(), self.x_in]

    def servo_tray(self):
        """Los dos servos de la cola van en la cola: no hace falta bandeja, y su sitio es el del tubo."""
        x = self.x_in - 30.0
        self.avoid, self.servo = [], {"pos": [], "x": x, "z": float(self.H.bot_in(x)) + 3.0, "y": 0.0, "x0": x - 5, "x1": x + 5, "room": 0.0}

    def merge(self, fix):
        out = super().merge(fix)
        if all(abs(x - self.x_in) > 0.6 for x in out):          # había otra al lado: el tubo entra en ésa
            self.x_in = min((x for x in out if x < self.xz - 50), key=lambda x: abs(x - self.x_in))
        return out

    def kind_at(self, x):
        return "solid" if abs(x - self.x_in) < 0.6 else super().kind_at(x)

    def make(self):
        P, S, J, info = super().make()
        q = self.kit.one("body").z["palo"]
        D, d_in = q["tube"]
        two = sorted((f for f in self.formers if f["kind"] == "solid" and f["x"] > self.xk + 5), key=lambda f: f["x"])[-2:]
        assert len(two) == 2 and two[1]["x"] - two[0]["x"] > 45, [(f["id"], f["x"], f["kind"]) for f in self.formers]
        x0 = two[0]["x"] - 4.0
        t = geo.Stick("boom", "Tubo de la cola", "tube", [(x0, 0, self.zt), (q["x1"], 0, self.zt)], d=D, d_in=d_in, qty=1, group="rod", where="Por detrás, dentro del cuerpo, hacia la cola.")
        t.stage, t.peso = "vigas_tubos", "Cola"
        for f in (f for f in self.formers if f["x"] > x0 and f not in two):      # las de en medio: el tubo pasa por su ventana (se agranda lo justo) o por un agujero
            p, r = f["part"], D / 2 + 0.4
            C = geo.circle(0, self.zt, r)
            win = next((h for h in p.holes if np.ptp(h[:, 0]) > 2 * r and geo.inside([(0.0, float(h[:, 1].mean()))], h)[0]), None)
            if win is None:
                if geo.inside(C, p.out).any():
                    p.hole(C)
                continue
            zm = float(win[:, 1].mean())
            up, dn = win[:, 1].max(), win[:, 1].min()
            win[:, 1] += np.where(win[:, 1] > zm, max(self.zt + r - up, 0.0), -max(dn - self.zt + r, 0.0))
            lo, hi = p.out[:, 1].min(), p.out[:, 1].max()
            if win[:, 1].max() > hi - 3.0 or win[:, 1].min() < lo + 3.0:
                self.no_bat = True                              # no queda cuaderna alrededor: así no sale
        for f in two:
            h = geo.circle(0, self.zt, D / 2 + 0.1)
            f["part"].hole(h)
            J.append(geo.joint(f["part"], f["part"].feat("boom", "hole", h, D), t, None, "rod", "epoxi"))
        info["vigas"] = {"y": 0.0, "z": self.zt, "d": D, "d_in": d_in, "x0": x0, "x1": q["x1"], "sides": 1}
        info["pasos"] = [{"key": "vigas_tubos", "title": "El tubo de la cola", "wait": "Epoxi: un día entero.", "after": "mount", "dir": (1, 0, 0), "far": (160, 0, 0),
                          "text": ["Mete el tubo por detrás, por los agujeros de las dos cuadernas macizas, sin pegamento.", "Con el ala puesta, mide de cada punta al final del tubo: las dos medidas, iguales.", "Pégalo con epoxi a las dos cuadernas."]}]
        return P, S + [t], J, info


def check(kit, comp, b, acro):
    if "n" not in (kit.wings[0].z or {}):
        return {"use": {}, "bad": None}
    q = tubo(kit, b)
    z = caja.check(kit, comp, b, acro)
    use = {**{k: v for k, v in z["use"].items() if k != "cuerpo detrás del ala"}, **q["use"]}      # (detrás del ala trabaja el tubo, no la caja)
    return {"use": use, "bad": next((("cuerpo", round(v, 2)) for v in use.values() if v > 1), None), "palo": q}


def build(d, b, SS, F, wi, ctx):
    if not hasattr(ctx["kit"], "bat_x"):
        wanted(ctx["kit"], b, ctx)
    return Palo(d, b, SS, F, ctx).make()
