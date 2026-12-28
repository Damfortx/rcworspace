"""Ninguna pieza impresa empieza en el aire: se construye cada avión, se saca el STL de cada pieza en su postura y se mira capa a capa (aircraft_3mf.born).

    nice -n 12 .venv/bin/python docs/avion/tests/test_formas.py [tipo[.min|.max] …] [--procs 5]        (sin tipos: una muestra; `todos`: los de tests/designs, a su tamaño normal)

Falla si un trozo sube suelto más de 5 mm, también si por debajo sólo tiene un filo que el laminador se salta (o más de 1,2 mm con más de 3 mm² de corte dentro de un ala o una deriva cerradas, donde no entra un soporte), si una malla sale
abierta o si una pieza sale en más de un trozo. Lo que nace a menos de 3 mm de la cama vale si la pieza ya pide soportes. Las tiritas de la piel del fuselaje (aircraft.ties) se cuentan aparte: son para cortarlas."""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
SAMPLE = ["stol", "seaplane", "fw_zagi", "canard", "twin_boom", "jet_twin_tail"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tipos", nargs="*")
    ap.add_argument("--procs", type=int, default=5)
    a = ap.parse_args()
    os.environ.setdefault("MECH3D_PLANE_WORKERS", str(a.procs))
    import numpy as np
    from mech3d import aircraft as A, aircraft_3mf as M, aircraft_build as B
    D = os.path.join(HERE, "designs")
    T = sorted(f[:-5] for f in os.listdir(D) if f.endswith(".json")) if a.tipos == ["todos"] else a.tipos or SAMPLE
    bad = 0
    for t in T:
        t0 = time.time()
        with open(os.path.join(D, t.split(".")[0] + ".json"), encoding="utf-8") as f:
            d = A.normalize_design(json.load(f)["designs"][(t.split(".") + ["def"])[1]])
        P, *_, plan = B.build_data(d)
        F = {}
        for v in B._run(d, plan, "export", {r["id"]: np.asarray(r["head"]["print_matrix"], float).tolist() for r in P}, ("stl",)).values():
            F.update(v)
        fails, ties, sup = [], 0, []
        for r in P:
            s = F[r["id"]]["stl"]
            ties += (r["head"]["info"].get("ties") or {}).get("n", 0)
            air = M.born(s)
            held = M.settings(r, d["print"]["material"], M.measure(s), air).get("s")
            for z, up, x, y, area in air:
                if z < 3 and held:                             # pegado a la cama y por fuera: la pieza ya sale con soportes (la punta de la cola en V de sailplane_v)
                    sup.append(r["id"])
                elif up > 5 or (r["group"] in M.CLOSED and up > 1.2 and area > 3):
                    fails.append(f"{r['id']}: nace en el aire a {z:g} mm y sube suelta {up:g} mm ({area:g} mm²)")
            v = np.frombuffer(s, M.STL, -1, 84)["v"].astype(float)
            if r["group"] == "fuselage" and not held:          # pegado a la cama sólo por un filo que el laminador se salta (glider, `fus_3`)
                fails += [f"{r['id']}: sólo se apoya en un filo; nace de verdad a {z:g} mm y sube suelta {up:g} mm" for z, up, *_ in M.filo(v) if up > 5]
            u, i = np.unique(np.round(v.reshape(-1, 3), 3), axis=0, return_inverse=True)
            q = i.reshape(-1, 3)
            q = q[(q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]) & (q[:, 0] != q[:, 2])].astype(np.int64)
            e = np.vstack([q[:, [0, 1]], q[:, [1, 2]], q[:, [2, 0]]])
            n = int((np.sort(e[:, 0] * len(u) + e[:, 1]) != np.sort(e[:, 1] * len(u) + e[:, 0])).sum())
            if n:
                fails.append(f"{r['id']}: malla abierta ({n} aristas)")
            if r["nsolids"] != 1 or not r["valid"]:
                fails.append(f"{r['id']}: {r['nsolids']} trozos, válida {r['valid']}")
        bad += len(fails)
        print(f"{'✗' if fails else '✓'} {t:14s} {len(P)} piezas, {sum(r['mass_g'] for r in P):.0f} g, {ties} tiritas{', con soporte desde la cama: ' + ', '.join(sup) if sup else ''}, {time.time() - t0:.0f} s", *fails, sep="\n    " if fails else " ", flush=True)
    B._shutdown()
    print("formas:", "bien" if not bad else f"{bad} fallos")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
