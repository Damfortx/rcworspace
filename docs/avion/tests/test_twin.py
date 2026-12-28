"""Dos cuerpos (fuselage.twin) y los seis cuerpos nuevos: la página y el servidor calculan lo mismo, y lo que tiene que pasar de un cuerpo al otro, pasa. Unos 5 minutos; no construye fuselajes.

    .venv/bin/python docs/avion/tests/test_twin.py            37 + 18 diseños de la página: datos de vuelo, rueda, hélices, mandos de cola, batería y plomo, tubos y avisos
    … test_twin.py ala                                         además construye tres alas: el paso de cables va libre de un cuerpo al otro y las piezas son sólidos válidos
Las piezas enteras: test_v3_types.py PUERTO --types twin_body --spans all"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "../../..")))
import numpy as np  # noqa: E402
from mech3d import aircraft as A, aircraft_body as B, aircraft_equilibrio as eq, aircraft_twin as tw  # noqa: E402

r = subprocess.run(["node", os.path.join(HERE, "test_twin.mjs")], capture_output=True, text=True)
if r.returncode:
    sys.exit(r.stderr[-2000:])
J = json.loads(r.stdout)
bad, n = list(J["malo"]), 0


def near(who, a, b, t):
    global n
    n += 1
    if not (a is None and b is None or a is not None and b is not None and abs(a - b) <= t):
        bad.append(f"{who}: servidor {a}, página {b}")


for j in J["out"]:
    w, raw = j["n"], j["design"]
    d = A.normalize_design(raw)
    F, S, st = A.make_fus(d), A.surfaces(d), A.flight_stats(d)
    near(w + " separación", F.ty, j["ty"], .01)
    for a, b, t in (("cg_x", "cg_x", .11), ("np_x", "np_x", .11), ("vh", "Vh", .0011), ("vv", "Vv", .00011), ("stall_kmh", "stall_kmh", .11), ("wing_loading", "loading", .11), ("prop_clearance", "prop_clearance", .36)):
        near(f"{w} {a}", st[a], j["st"].get(b), t)
    g = B.gear_layout(d, F, S)
    for p, q in zip((g or {}).get("wheels", []), (j["gear"] or {}).get("wheels", [])):
        for k in ("x", "y", "z", "D"):
            near(f"{w} {p['id']} {k}", p[k], q[k], .15)
    pr = sorted((q["prop_x"], s * q["y"], q["z"]) for q in B.motors(d, F, S) if q["kind"] == "prop" for s in ((1, -1) if q["sides"] == 2 else (1,)))
    near(w + " cuántas hélices", len(pr), len(j["props"]), 0)
    for p, q in zip(pr, sorted(j["props"])):
        for a, b in zip(p, q):
            near(w + " hélice", a, b, .15)
    e = eq.equilibrio(d, raw, [(q["m"], q["x"], q["k"]) for q in j["items"]])
    for k in ("x", "bmin", "bmax", "ballast", "aft", "cg_got", "mass_g"):
        near(f"{w} equilibrio {k}", e[k], j["eq"][k], .6)
    if eq.decir(e) != j["eq"]["text"]:
        bad.append(f"{w}: {eq.decir(e)} | {j['eq']['text']}")
    for k in ("htail", "vtail"):
        c = A._ctrl_v3(k, d, S[k], F, S, []) if k in S else None
        for i, q in enumerate(("sa", "sb")):
            near(f"{w} mando {k}", c and c[q], (j["ctrl"].get(k) or [None, None])[i], 1.6)
    if (A.tail_link(d, S, F) or {}).get("mode") != j["link"]:
        bad.append(f"{w}: la deriva no se une igual")
    if A.v3_warnings(d) or j["warn"]:
        bad.append(f"{w}: avisos {A.v3_warnings(d)} {j['warn']}")
    if j["mouth"]:
        T = B.edf_data(d, F)
        for a, b in zip((T["a_in"], T["afan"], T["z"], T["x"]), j["mouth"]):
            near(w + " boca", a, b, .5)
    if F.ty:
        run = [(q, a, b, P, Q) for k in ("wing", "htail") for s in [S[k]] for q in d[k]["spars"] for a, b, P, Q in A._spar_runs(s, q, d["print"]["clear"], [], k)]
        for q, a, b, P, Q in run:
            if a or abs(P[0] - Q[0]) + abs(P[2] - Q[2]) > .01 or b < F.ty + (F.W / 2 if q["pos"] == .58 else 15):
                bad.append(f"{w}: el tubo de Ø{q['d']} no va recto y entero de un cuerpo al otro (llega a {b:.0f} mm)")
        info = {k: [{"d": q["d"], "kind": q.get("kind", "tube"), "p0": P, "p1": Q} for q, a, b, P, Q in run if any(q is x for x in d[k]["spars"])] for k in ("wing", "htail")}
        L = [x for k in ("wing", "htail") for x in tw.rods(d, k, info[k]) or []]
        near(w + " cuántos tubos", len(L), len(j["rods"]), 0)
        for x, y in zip(L, j["rods"]):
            n += 1
            if x[2] != y[0]:
                bad.append(f"{w}: {x[2]} | {y[0]}")
        if not B.twin_wires(d, S["wing"]):
            bad.append(f"{w}: no hay paso de cables")
print(f"{len(J['out'])} aviones, {n} comprobaciones, {len(bad)} fallos", *bad[:40], sep="\n   ")

if "ala" in sys.argv[1:]:
    for j in J["out"]:
        if j["n"] not in ("racer 1200", "racer 1500", "dos glider"):
            continue
        d = A.normalize_design(j["design"])
        F, S, ty, W = A.make_fus(d), A.surfaces(d), tw.y(d), []
        a, b, _ = B.twin_wires(d, S["wing"])[0][0].axis_m3d
        P = [[a[0] + 2 * np.cos(q), y, a[2] + (b[2] - a[2]) * abs(y) / b[1] + 2 * np.sin(q)] for y in np.linspace(-ty, ty, 80) for q in np.arange(0, 6.2, 1)]      # un cable de 4 mm
        ps = A._build_surface_v3("wing", d, A._airfoils(d), F, S, W)[0]
        hit = [p["id"] for p in ps if np.asarray(B._MCls(p["shape"])(np.array(P))).any()]
        mal = [p["id"] for p in ps if not p["shape"].is_valid or len(p["shape"].solids()) != 1]
        bad += [f"{j['n']}: {x}" for x in hit + mal + W]
        print(j["n"], "· cables", "libres" if not hit else f"tapados por {hit}", "· piezas mal", mal, "· avisos", W, flush=True)
sys.exit(1 if bad else 0)
