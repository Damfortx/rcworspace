"""Servos y mandos del avión de DOS CUERPOS (aircraft_twin.py): dónde va cada servo de la cola y las piezas que lleva cada cuerpo.

- Cuerpo IZQUIERDO: el servo del elevador (con la varilla por su costado de dentro, donde está el elevador) y el de su timón, juntos en una bandeja.
- Cuerpo DERECHO: el servo del otro timón, en el mismo sitio que su gemelo (espejo), y el receptor.
Bandejas y guías se calculan en «el medio» (un cuerpo en Y = 0, con la misma ala y la misma cola) y se llevan a su lado.
"""
import copy

import numpy as np

from mech3d import aircraft as ac
from mech3d import radio_links as rl


def tail(pl, sp, free, types, radio, chn):
    """Pone los servos de la cola dentro de los cuerpos. free = [(nombre, [mandos])] de auto_radio. → los que no se pudieron (irán en la propia cola)."""
    ty = pl.F.ty
    ele = next((cs for _, cs in free if cs[0].type == "elevator"), None)
    rud = {cs[0].side: cs[0] for _, cs in free if cs[0].kind == "vtail" and cs[0].side != "C"}
    e = [("el elevador", [c for c in ele if c.side == "L"])] if ele else []
    t = [("el timón", [rud["L"]])] if len(rud) == 2 else []
    has = []
    for wants in ([e + t] if e and t else []) + [q for q in (t, e) if q]:
        r, _ = rl._fus_search(pl, sp, wants, types, radio, -ty, has)
        if r is None or max(q["tq"]["pct"] for q in r) > 100:
            continue
        put, has = [], has + r
        for q in r:
            if q["ctl"].type == "elevator":
                put.append((q, "ele"))
            else:                                                 # el timón derecho: el mismo servo en el otro cuerpo, en espejo
                put += [(dict(q, ctl=rud["R"], pos=dict(q["pos"], y=-q["pos"]["y"]), arm=dict(q["arm"], side=-q["arm"]["side"])), "rud"), (q, "rud")]
        rl._put_fus(pl, radio, [q for q, _ in put], [(n,) for _, n in put], chn)
        done = {c.id for q, _ in put for c in [q["ctl"]]}
        free = [(n, cs) for n, cs in free if not any(c.id in done for c in cs)]
        if not free:
            break
    return free


def electronics(E, ty):
    """Batería, variador y receptor del medio → batería y variador en cada cuerpo y el receptor en el derecho."""
    out = {k: dict(v, y=round(float(ty), 1)) for k, v in E.items()}
    for k in ("battery", "esc"):
        if k in E:
            out[k + "2"] = dict(E[k], y=-round(float(ty), 1))
    return out


# ----------------------------------------------------------------------------------------------------------- un cuerpo, en el marco del medio
class _Moved:
    """Enlace visto desde un cuerpo: todo igual, corrido −ty."""

    def __init__(self, L, v):
        self._o, self._v = L, v
        self.A0, self.H0 = L.A0 - v, L.H0 - v

    def __getattr__(self, k):
        return getattr(self._o, k)

    def A(self, th):
        return self._o.A(th) - self._v

    def H(self, de):
        return self._o.H(de) - self._v


class _RS:
    pass


def sides(d, res):
    """[(lado, y, d del medio, res del medio)] con los servos y varillas de cada cuerpo; la forma que esperan trays() y rod_guides()."""
    if "_sides" in res:
        return res["_sides"]
    pl, rs = res["_pl"], res["_rs"]
    d0 = {k: v for k, v in pl.d.items() if k != "_foam"}
    h = rl.Plane(ac._twin().half(d0), "print3d")
    h.F = _still(pl.F)                                            # (en foamboard, la caja; siempre en el marco de un cuerpo)
    h.fg, h.foam, h.wall = rl.FusGrid(h.F, pl.wall), pl.foam, pl.wall
    out = []
    for lado, sg in (("R", 1), ("L", -1)):
        v = np.array([0.0, sg * pl.F.ty, 0.0])
        mine = {s["id"] for s in res["servos"] if s["mount"] == "fuselage" and rs.pose.get(s["id"]) is not None and rs.pose[s["id"]].center[1] * sg > 0}
        q = _RS()
        q.ls, q.pose = rs.ls, {}
        for i in mine:
            p = rs.pose[i]
            q.pose[i] = rl.Pose(p.T, p.o - v, p.u, p.w, p.meta)
        links = []
        for l in res["links"]:
            if l["servo"] in mine and l.get("_L") is not None:
                x = l.get("exit")
                links.append(dict(l, _L=_Moved(l["_L"], v), exit=dict(x, p=[x["p"][0], x["p"][1] - v[1], x["p"][2]]) if x else None))
        out.append((lado, float(v[1]), h.d, dict(res, servos=[s for s in res["servos"] if s["id"] in mine], links=links, _pl=h, _rs=q)))
    res["_sides"] = out
    return out


def _still(F):
    F = copy.copy(F)
    F.ty = 0.0
    return F
