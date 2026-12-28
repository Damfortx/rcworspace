"""Patas del tren (alambre, dos en V, pata plana) y cápsula del ala volante (formas y cortes): la página y el motor dan lo mismo.
  nice -n 15 .venv/bin/python docs/avion/tests/test_patas_capsula.py          # los 37 aviones en sus 3 tamaños, unos 30 s; no construye piezas
Compara bloques, puntos del alambre, medidas de la pata plana y avisos (≤ 0,1 mm), lo que hay que comprar, la curva de la cápsula y el sitio de la batería.
"""
import glob, json, os, re, subprocess, sys, tempfile
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from mech3d import aircraft as A, aircraft_body as Y, aircraft_pod as P  # noqa: E402

U = [0, .05, .13, .22, .3, .36, .5, .7, .9, 1]
good = bad = 0


def ok(c, msg):
    global good, bad
    good, bad = good + bool(c), bad + (not c)
    if not c:
        print("MAL ", msg, flush=True)


def cases():
    D, cp = {}, lambda q: json.loads(json.dumps(q))
    for f in sorted(glob.glob(os.path.join(HERE, "designs", "*.json"))):
        for size, x in json.load(open(f, encoding="utf-8"))["designs"].items():
            x, n = x.get("design", x), f"{os.path.basename(f)[:-5]}.{size}"
            if (x.get("gear") or {}).get("kind") in ("tricycle", "taildragger"):
                for leg in ("wire", "brace", "plate"):
                    q = cp(x)
                    q["gear"]["leg"] = leg
                    D[f"{n} {leg}"] = q
                q = cp(q)
                q["gear"]["spats"] = not q["gear"].get("spats")
                q["print"]["bed"] = [350, 350, 350]
                D[f"{n} plate cama grande"] = q
            if x.get("type") == "flying_wing":
                for s in ("", *P.SHAPES):
                    q = cp(x)
                    q["pod"]["shape"] = s
                    D[f"{n} {s or 'normal'}"] = q
    return D


def main():
    D = cases()
    with tempfile.TemporaryDirectory() as t:
        a, b = os.path.join(t, "a.json"), os.path.join(t, "b.json")
        json.dump(D, open(a, "w"))
        subprocess.run(["node", os.path.join(HERE, "test_patas_capsula.mjs"), a, b], check=True)
        J = json.load(open(b))
    C = Counter()
    for n, raw in D.items():
        d, j = A.normalize_design(raw), J[n]
        if d.get("type") == "flying_wing":
            p = d["pod"]
            ok(all(abs(P.k(p, u) - a) < 1e-6 and abs(P.kh(p, u) - b) < 1e-6 for u, (a, b) in zip(U, j["k"])), f"{n}: la curva de la cápsula")
            ok(abs(P.bat_room(d) - j["room"]) < 0.6, f"{n}: sitio de la batería")
            continue
        F, S = A.make_fus(d), A.surfaces(d)
        g, G = Y.gear_layout(d, F, S), j["G"]
        C[f"{n.split(' ')[1]} → {g.get('leg') or 'alambre'}"] += 1
        me = (g.get("leg"), g.get("leg_why"), [b["id"] for b in g["blocks"]])
        ok(me == (G.get("leg"), G.get("legWhy"), [b["id"] for b in G["blocks"]]), f"{n}: {me}")
        ok(not g.get("leg_why") or g["leg_why"] in j["checks"], f"{n}: la página no avisa")
        far = [abs(x[k] - y[k]) for x, y in zip(g["blocks"], G["blocks"]) for k in ("x", "y", "z", "by", "dep")]
        far += [float(np.abs(np.array(x[k], float) - np.array(y[k], float)).max()) for x, y in zip(g["wheels"], G["wheels"]) for k in ("leg", "leg2") if x.get(k)]
        far += [abs(v - G["plate"][k]) for k, v in (g.get("plate") or {}).items()]
        ok(max(far) <= 0.1, f"{n}: {max(far):.2f} mm de diferencia")
        buy = lambda L: sorted({re.sub(r"\d+ mm", "", s).strip() for s in L})
        ok(buy(e["name"] for e in Y.extras(d, F, S) if e["kind"] in ("wire", "axle")) == buy(j["extras"]), f"{n}: lo que se compra")
    print(dict(C))
    print(f"{good} bien, {bad} mal")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
