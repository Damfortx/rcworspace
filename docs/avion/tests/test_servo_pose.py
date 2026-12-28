"""Servos acostados o de pie, impreso y foamboard: el dibujo es el plano, en los 37 aviones.
Lo que dibuja la página (POST /radio/check → servos[].frame, sin haber abierto «Servos y mandos») contra el hueco que se corta con el mismo diseño: < 0,5 mm y < 1°.
Y además: el brazo sale por debajo de la piel, la varilla mide 25 mm o más, el izquierdo es el espejo del derecho, acostado → de pie → acostado deja lo mismo,
un diseño de antes (servos puestos a mano, sin `pose`) sale igual, y `radio: {on: false}` no lleva huecos.
    .venv/bin/python docs/avion/tests/test_servo_pose.py [print3d|foamboard] [trainer…]"""
import copy
import glob
import json
import math
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import numpy as np  # noqa: E402
from mech3d import aircraft_ctx as cx, foamboard as fb, radio_links as rl, servo_pose as sp  # noqa: E402

A = sys.argv[1:]
KINDS = [k for k in ("print3d", "foamboard") if k in A] or ["print3d", "foamboard"]
NAMES = [a for a in A if a not in ("print3d", "foamboard")] or sorted(os.path.basename(f)[:-5] for f in glob.glob(HERE + "/designs/*.json"))
bad, ok_, pend, cuenta = [], 0, [], {}


def ck(ok, *a):
    global ok_
    ok_ += bool(ok)
    if not ok:
        bad.append(" ".join(map(str, a)))


def ang(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return math.degrees(math.acos(min(1.0, abs(float(a @ b)) / np.linalg.norm(a) / np.linalg.norm(b))))


def corte_impreso(pl, d, c, sv):
    """(centro del hueco, eje) como lo corta aircraft_ctx.servo_pocket con lo que lleva el diseño; None y «pendiente» si corta de pie uno acostado."""
    s, w = c.surf, []
    q = cx.servo_pocket(c.kind, pl.d, s, dict(c.c, servo=sv), pl.raw[c.kind], list(pl.cuts.get(c.kind, [])), [], w, None)
    if q is None:
        return None, None, "el corte no sale: " + "; ".join(w)
    m = q[2]
    if (m.get("pose") == "flat") != (sv.get("pose") == "flat"):
        return None, None, "pendiente"
    Xf, Xb, g, Ls, nl, nt = m["pocket"]
    O, ex, ey, ez = cx._frame(s, m["y"])
    return c._w(O + (Xf + Xb) / 2 * ex + g * ey + nt * ez), c._d(ey), None


def corte_espuma(d, foam, c, sv, wcs):
    wc = wcs[c.kind]
    q = min(wc.ctrls, key=lambda q: abs(q["sa"] - c.sa) + abs(q["sb"] - c.sb))
    base = rl.FoamBase.get(d)
    wc._servo_cache.clear()
    for tr in base.tr[c.kind]:
        sl = wc.servo_slot(dict(q, servo=sv), tr, base.method(c.kind))
        if isinstance(sl, dict):
            y = sl["yc"] if sv.get("pose") == "flat" else (sl["ya"] + sl["yb"]) / 2
            return y, (sl["xf"] + sl["xb"]) / 2, sl.get("pose") == "flat"
    return None


def one(n, kind):
    raw = {k: v for k, v in json.load(open(f"{HERE}/designs/{n}.json", encoding="utf-8"))["designs"]["def"].items() if k != "radio"}
    res = rl.check_response(raw, kind)
    d = rl._design(rl.resolve(raw, kind), kind)
    pl, by = rl.plane_of(d, kind), {l["servo"]: l for l in res["links"]}
    if kind == "foamboard":
        dd, foam = fb.design_and_foam(raw)
        d2 = dict(dd, _foam=d["_foam"])
        wcs = rl.FoamBase.get(d).W
    S = {s["id"]: s for s in res["servos"]}
    for s in res["servos"]:
        ck(s["ok"], n, kind, s["id"], s["why"])
        l = by.get(s["id"])
        if not s["ok"] or l is None or s["mount"] == "fuselage":
            continue
        c, F, B = pl.ctls[l["control"]], s["frame"], s["frame"]["box"]
        flat = s["pose"] == "flat"
        cuenta[kind, s["mount"], s["pose"]] = cuenta.get((kind, s["mount"], s["pose"]), 0) + (s["side"] != "L")
        o, u, w = (np.array(F[k], float) for k in ("o", "u", "w"))
        src = d2 if kind == "foamboard" else d
        W = src[c.kind]
        sv = (next(x for x in W["controls"] if x["id"] == c.cid) if isinstance(W.get("controls"), list) else W[c.cid])["servo"]
        ck((sv.get("pose") == "flat") == flat and sv["on"], n, kind, s["id"], "el diseño que se corta no lleva la postura que se dibuja")
        if kind == "print3d":
            P, e, why = corte_impreso(pl, d, c, sv)
            if why == "pendiente":
                pend.append(f"{n} {s['id']}")
            elif why:
                ck(False, n, kind, s["id"], why)
            else:

                q = o + w * B["H"] / 2 if flat else o
                nn = c.frame(s["pocket"].get("y") or (c.sa + s["at"] * (c.sb - c.sa)))[1]
                q = q + np.array(nn) * B["W"] / 2 if flat else q
                ck(np.linalg.norm(q - P) < 0.5, n, kind, s["id"], f"el dibujo está a {np.linalg.norm(q - P):.1f} mm del hueco")
                ck(ang(w if flat else u, e) < 1.0, n, kind, s["id"], f"girado {ang(w if flat else u, e):.1f}°")
        elif c.kind.startswith("wing"):
            r = corte_espuma(d, foam, c, sv, wcs)
            ck(r is not None and r[2] == flat, n, kind, s["id"], "no se corta con esa postura")
            if r is not None and r[2] == flat:
                f = c.surf.to_flat(rl._my(F["center"]) if c.side == "L" else np.array(F["center"]))
                ck(abs(f[1] - r[0]) < 0.8 and abs(float(f[0]) - (wcs[c.kind].xle(r[0]) + r[1])) < 0.8, n, kind, s["id"], f"el dibujo (y {f[1]:.1f}, x {f[0]:.1f}) no está en su corte (y {r[0]:.1f}, x {wcs[c.kind].xle(r[0]) + r[1]:.1f})")
        if flat:
            A0, n_ = np.array(l["geo"]["A0"]), np.array(c.frame(c.sa + s["at"] * (c.sb - c.sa))[1])
            down = float((o + w * B["H"] / 2 - A0) @ n_) - B["W"] / 2 + s["pocket"]["protrude"]
            ck(down > 0.9, n, kind, s["id"], f"el brazo sólo sale {down:.1f} mm de la piel")
            ck(l["len"] >= sp.VARILLA - 0.6, n, kind, s["id"], f"varilla de {l['len']} mm")
            ck(s["arm"]["side"] == 1, n, kind, s["id"], "el brazo mira hacia arriba")
        if s["side"] == "R" and any(q["control"] == l["control"][:-1] + "L" for q in res["links"]):      # (un elevador movido por un solo servo no lleva gemelo)
            t = next((q for q in res["servos"] if q["mount"] == s["mount"] and q["side"] == "L" and by[q["id"]]["control"] == l["control"][:-1] + "L"), None)
            ck(t is not None and np.allclose(np.array(F["center"]) * (1, -1, 1), t["frame"]["center"], atol=0.01) and np.allclose(np.array(l["geo"]["A0"]) * (1, -1, 1), by[t["id"]]["geo"]["A0"], atol=0.01) and t["pose"] == s["pose"], n, kind, s["id"], "el izquierdo no es su espejo")
    ck(not [w for w in res["warnings"] if w["code"] == "reversed"], n, kind, "un mando va al revés")
    # quitados
    off = rl._design(rl.resolve(dict(raw, radio={"on": False}), kind), kind)
    ck(not off.get("radio") and rl.resolve(dict(raw, radio={"on": False}), kind)["radio"] == {"on": False}, n, kind, "«sin huecos» lleva servos")
    return raw, res


def vuelta(n, kind, raw):
    """Acostado → de pie → acostado, y un diseño de antes sin `pose`."""
    res = rl.check_response(raw, kind, zones=True)
    q = next((s for s in res["servos"] if (s.get("poses") or {}).get("flat", {}).get("set") and (s["poses"]["up"] or {}).get("set") and s["side"] != "L"), None)
    if q is None:
        return
    r0 = {k: v for k, v in res["radio"].items() if k not in ("auto", "solo")}
    out = {}
    for k in ("flat", "up", "flat"):
        r0 = rl.apply_fix(r0, {"set": q["poses"][k]["set"]})
        v = json.dumps(rl.strip(rl.check_response(dict(raw, radio=r0), kind))["servos"], sort_keys=True, default=str)
        ck(k not in out or out[k] == v, n, kind, "ida y vuelta deja otra cosa")
        out[k] = v
    # de antes: el mismo diseño de pie, con y sin el campo, es el mismo
    up = rl.apply_fix(r0, {"set": q["poses"]["up"]["set"]})
    old = copy.deepcopy(up)
    for s in old["servos"]:
        s.pop("pose", None)
    a, b = (rl.check_response(dict(raw, radio=x), kind) for x in (up, old))
    ids = {f["id"] for f in q["poses"]["up"]["set"] if f["kind"] == "servo"}
    for s, t in zip(a["servos"], b["servos"]):
        if s["id"] in ids:
            ck(t["pose"] == "up" and s["frame"] == t["frame"], n, kind, s["id"], "un diseño de antes, sin `pose`, ya no sale de pie")


if __name__ == "__main__":
    for kind in KINDS:
        for n in NAMES:
            try:
                raw, _ = one(n, kind)
                if n in ("trainer", "glider", "biplane", "sailplane_v", "airliner", "delta_prop", "jet_edf"):
                    vuelta(n, kind, raw)
            except Exception as e:
                import traceback
                traceback.print_exc()
                ck(False, n, kind, type(e).__name__, e)
        print(kind, "hecho", flush=True)
    for k in sorted(cuenta):
        print(*k, cuenta[k])
    print(f"{ok_} bien, {len(bad)} mal, {len(pend)} con el hueco en otra postura" + (": " + ", ".join(pend[:6]) if pend else ""))
    for b in bad[:60]:
        print("  MAL", b)
    sys.exit(bool(bad or pend))
