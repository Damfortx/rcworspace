"""El hueco impreso del servo (acostado y de pie), en los 37 aviones y sin construir sólidos:
  · el servo entero (cuerpo, orejas y lo que barre el brazo) y su cable caben en la figura que se vacía, y entra por debajo;
  · se imprime de pie sin soportes: ninguna pared se cierra a más de 45° y el techo llano que queda mide lo que el del servo de pie, o menos;
  · quedan 0,8 mm de plástico hasta el canal de la bisagra y hasta los largueros, y la piel de arriba entera;
  · la página dibuja el mismo hueco (surfprev.js), con los servos puestos en `radio` o en el mando; sin servos, ninguno;
  · las medidas de los servos en la página son las de data/servos.json.
    .venv/bin/python docs/avion/tests/test_servo_hueco.py [trainer…]"""
import copy
import glob
import json
import math
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import numpy as np  # noqa: E402
from mech3d import aircraft as ac, aircraft_ctx as cx, aircraft_mandos as mn, radio_links as rl, servo_pose as sp  # noqa: E402

NAMES = sys.argv[1:] or sorted(os.path.basename(f)[:-5] for f in glob.glob(HERE + "/designs/*.json"))
bad, n_ok, worst, techos, areas, cortos, sube = [], 0, {}, [], [], [], {}


def ck(ok, *a):
    global n_ok
    n_ok += bool(ok)
    if not ok:
        bad.append(" ".join(map(str, a)))


def en(S, g):
    return next(((t[2] + (t[4] - t[2]) * u, t[3] + (t[5] - t[3]) * u) for t in S if t[0] - 1e-6 <= g <= t[1] + 1e-6 for u in [(g - t[0]) / (t[1] - t[0])]), None)


def figura(tag, pl, c, sv, m):
    """La figura del hueco acostado: caben el servo y su cable, se imprime sola y no rompe nada."""
    T, S, surf, sf = rl.servo_type(sv["size"]), m["tramos"], c.surf, c.kind
    wall = pl.d[sf]["structure"]["wall"]
    X0, X1, g_c, _, nl, nt = m["pocket"]
    k, Xm, g0 = (-1 if sv.get("flip") else 1), (X0 + X1) / 2, g_c - T["H"] / 2
    for nm, u, _, w in sp.cajas(T, 0.25):                            # cada caja del servo, dentro (cuerpo, orejas y brazo)
        a, b = sorted((k * u[0], k * u[1]))
        for g in np.linspace(g0 + w[0] + 1e-3, g0 + w[1] - 1e-3, 9):
            q = en(S, g)
            ck(q and q[0] <= Xm + a + 1e-6 and q[1] >= Xm + b - 1e-6, tag, f"{nm}: el servo no cabe a {g - g0:.1f} mm del fondo", q)
    ck(g0 - S[0][0] >= sp.CABLE_G - 1e-6, tag, "sin sitio para el cable detrás del servo")
    for x in (-1, 1):                                                # el cable sale por una punta u otra: 3 mm de alto por 3 de largo como poco
        q = en(S, g0 + 3.2)
        ck(q and (q[1] - Xm if x > 0 else Xm - q[0]) - T["L"] / 2 >= 3.0, tag, "sin sitio para el cable al lado del servo")
    ups = (1, -1) if m["up"] == 0 else (m["up"],)
    sube[m["up"]] = sube.get(m["up"], 0) + 1
    for up in ups:                                                   # al subir, nunca se cierra más deprisa que 45°
        L = S if up > 0 else [(-t[1], -t[0], t[4], t[5], t[2], t[3]) for t in S[::-1]]
        for i, t in enumerate(L):
            ck((t[4] - t[2]) <= (t[1] - t[0]) + 1e-4 and (t[3] - t[5]) <= (t[1] - t[0]) + 1e-4, tag, "una pared se cierra a más de 45°")
            if i:
                ck(t[2] <= L[i - 1][4] + 1e-4 and t[3] >= L[i - 1][5] - 1e-4, tag, f"un saliente plano de {max(t[2] - L[i - 1][4], L[i - 1][5] - t[3]):.1f} mm")
        tc = L[-1][5] - L[-1][4]
        techos.append(tc)
        ck(tc <= 18.0, tag, f"techo llano de {tc:.1f} mm")
        if tc > sp.PUENTE + 1.1:
            cortos.append(f"{tag} {tc:.0f} mm")
    areas.append(sum((t[1] - t[0]) * (t[3] - t[2] + t[5] - t[4]) / 2 for t in S) / ((T["L"] + 0.3) * (T["W"] + 0.3)))
    # paredes: contra el canal de la bisagra, los largueros y la piel de arriba, en toda la figura
    hx, cs = cx._hinge_x(c.c, surf), 1.0 if surf.vert else math.cos(surf.dih_at(m["y"]))
    for g in np.linspace(S[0][0], S[-1][1], 25):
        s, (a, b) = m["y"] + (g - g_c) * cs, en(S, g)
        if c.c["sa"] <= s <= c.c["sb"]:
            v = hx(s) - b
            worst["bisagra"] = min(worst.get("bisagra", 99), v)
            ck(v >= 0.8 - 1e-6, tag, f"a {v:.2f} mm del canal de la bisagra")
        for x, h in cx._spar_x(surf, pl.d[sf], s, pl.d["print"]["clear"]):
            v = max(a - (x + h - 1.2), (x - h + 1.2) - b)            # (h lleva 1,2 mm de plástico alrededor del agujero)
            worst["larguero"] = min(worst.get("larguero", 99), v)
            ck(v >= 0.8 - 1e-6, tag, f"a {v:.2f} mm de un larguero")
        (ux, un), _ = cx._curves(surf, s, at=m["y"])
        v = float(np.interp(np.linspace(a, b, 9), ux, un).min()) - nt
        worst["piel"] = min(worst.get("piel", 99), v)
        ck(v >= min(wall, 0.8) - 0.05, tag, f"piel de {v:.2f} mm encima")
    ck(m["span"][0] > 0.5 and m["span"][1] < surf.L - 1.5, tag, "se sale del ala")


def py(d, tag, revisa):
    pl, out = rl.plane_of(d), {}
    for cid, c in pl.ctls.items():
        if c.side == "L":
            continue
        W = d[c.kind]
        q = next(x for x in W["controls"] if x["id"] == c.cid) if isinstance(W.get("controls"), list) else W[c.cid]
        sv = q.get("servo") or {}
        if not sv.get("on"):
            continue
        surf, w = c.surf, []
        cuts = list(pl.cuts.get(c.kind, []))
        if ac.is_v3(d):
            one = c.kind == "htail" and W.get("one_piece")
            surf.print_up = lambda s, a=(surf, cuts, opts(pl, d, c.kind, surf), one): ac._print_up(*a, s)
        r = cx.servo_pocket(c.kind, d, surf, dict(c.c, servo=sv), pl.raw[c.kind], cuts, [], w, None)
        m = r and r[2]
        out[f"{c.kind}/{c.cid}"] = m
        if m:
            m["mando"] = (c.c["sa"], c.c["sb"])
        if m and m.get("pose") == "flat" and revisa:
            figura(f"{tag} {cid}", pl, c, sv, m)
    return out


def opts(pl, d, kind, surf):
    """Lo de _build_surface_v3 que dice sobre qué cara se apoya cada trozo de una deriva."""
    F = ac.make_fus(d)
    lk = ac.tail_link(d, pl.surfs, F)
    if kind != "vtail" or not lk or lk["mode"] not in ("saddle", "through"):
        return {}
    if lk["mode"] == "saddle":
        return {"bases": lambda j, n, sd, b: ([sd] if n == 1 else []) if j == 0 else b}
    cuts = list(pl.cuts.get("vtail", []))
    jc = cuts.index(min(cuts, key=lambda c: abs(c - lk["s"]))) + 1
    return {"bases": lambda j, n, sd, b: b if j != jc else ([sd] if j == n - 1 else [])}


def main():
    D, P = {}, {}
    for n in NAMES:
        raw = {k: v for k, v in json.load(open(f"{HERE}/designs/{n}.json", encoding="utf-8"))["designs"]["def"].items() if k != "radio"}
        r = rl.resolve(copy.deepcopy(raw), "print3d")
        D[n + "/serie"] = r
        up = copy.deepcopy(r)
        for s in up["radio"]["servos"]:
            s.pop("pose", None), s.pop("flip", None)
        up["radio"].pop("auto", None)
        D[n + "/de pie"] = up
        fl = copy.deepcopy(r)
        fl["radio"].pop("auto", None)
        for s in fl["radio"]["servos"]:
            if s.get("pose") == "flat":
                s["flip"] = not s.get("flip")
        D[n + "/al revés"] = fl
        D[n + "/sin"] = dict(raw, radio={"on": False})
        for k in list(D)[-4:]:
            d = ac.normalize_design(copy.deepcopy(D[k]))
            P[k] = py(d, k, True)
            if k.endswith("/sin"):
                ck(not P[k], k, "lleva huecos de servo")
        print(".", end="", flush=True)
    print()
    T = tempfile.mkdtemp()
    json.dump(D, open(T + "/a.json", "w"))
    subprocess.run(["node", HERE + "/servo_hueco.mjs", T + "/a.json", T + "/b.json"], check=True)
    J = json.load(open(T + "/b.json"))
    tipos = json.load(open(os.path.join(HERE, "../../../app/static/plane/data/servos.json"), encoding="utf-8"))["types"]
    ck(set(tipos) == set(J["tipos"]), "tipos de servo")
    for k, t in tipos.items():
        ck(all(t[q] == v for q, v in J["tipos"][k].items()), "medidas del servo", k, J["tipos"][k])
    cuenta, dif = {}, {"flat": 0.0, "up": 0.0}
    for k, H in P.items():
        js = J["huecos"][k]
        ctl = {("c1" if not isinstance((D[k].get(q.split("/")[0]) or {}).get("controls"), list) and q.split("/")[1] in ("ailerons", "elevons") else q.split("/")[1], q.split("/")[0]): m for q, m in H.items()}
        ck(len(ctl) == len(js), k, "en la página hay", len(js), "huecos y en la pieza", len(ctl))
        for (cid, kind), m in ctl.items():
            q = js.get(f"{kind}/{cid}")
            if q is None:
                ck(False, k, kind, cid, "la página no dibuja su hueco", list(js))
                continue
            ck(max(abs(q["sa"] - m["mando"][0]), abs(q["sb"] - m["mando"][1])) < 1.0 if m else True, k, kind, cid, f"la página dibuja el mando de {q['sa']:.0f} a {q['sb']:.0f} mm y la pieza va de", m and m["mando"])
            ck(bool(m) == bool(q["ok"]), k, kind, cid, "página", q.get("why") or "sí", "y pieza", bool(m))
            if not m or not q["ok"]:
                continue
            ps = m.get("pose") or "up"
            cuenta[k.split("/")[1], ps] = cuenta.get((k.split("/")[1], ps), 0) + 1
            Xf, Xb, g, Ls, nl, nt = m["pocket"]
            e = [abs(q["ys"] - m["y"]), abs(q["Xf"] - Xf), abs(q["Xb"] - Xb), abs(q["depth"] - (nt - nl)), abs(q["nl"] - nl)]
            if ps == "flat":
                ck(q.get("pose") == "flat" and q["up"] == m["up"], k, kind, cid, "página: sube hacia", q.get("up"), "y pieza", m["up"])
                a, b = [[v[0] - m["y"], v[1] - m["y"], *v[2:]] for v in q["tramos"]], [[v[0] - g, v[1] - g, *v[2:]] for v in m["tramos"]]
                for y in np.linspace(max(a[0][0], b[0][0]) + 0.02, min(a[-1][1], b[-1][1]) - 0.02, 60):
                    if min(abs(y - v) for t in b for v in t[:2]) > 0.6:
                        e.append(max(abs(np.subtract(en(a, y), en(b, y)))))
                e += [abs(a[0][0] - b[0][0]), abs(a[-1][1] - b[-1][1])]
            dif[ps] = max(dif[ps], max(e[:4]))
            ck(max(e) < (0.8 if ps == "flat" else 1.1), k, kind, cid, ps, "la página lo dibuja a", [round(float(v), 2) for v in e[:5]], "…", round(float(max(e)), 2), "mm")
            ck(len(q["mesh"]) == 1 and q["mesh"][0] > 0, k, kind, cid, "sin dibujo del hueco")
    print("huecos:", {f"{a}, {b}": v for (a, b), v in sorted(cuenta.items())})
    print("página y pieza, peor diferencia (mm):", {k: round(float(v), 2) for k, v in dif.items()})
    print("plástico más fino (mm):", {k: round(float(v), 2) for k, v in worst.items()})
    print(f"techo llano al imprimir: de {min(techos):.1f} a {max(techos):.1f} mm; más de {sp.PUENTE + 1.1:.1f}: {len(cortos)} de {len(techos)}", cortos[:12])
    print("hacia dónde sube la pieza:", sube, f"· piel abierta: {np.mean(areas):.2f} veces la caja del servo de pie")
    print(f"{n_ok} bien, {len(bad)} mal")
    for b in bad[:40]:
        print("  MAL", b)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
