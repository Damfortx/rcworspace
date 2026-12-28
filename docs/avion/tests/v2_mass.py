import os, sys, time, json
os.environ.setdefault("MECH3D_PLANE_WORKERS", "6")
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A, aircraft_build as B
if __name__ == "__main__":
    B.warm(background=False)
    base = {"name": "Entrenador ala alta", "cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
    for fw in (1.2, 1.0, 0.8):
        d = A.normalize_design(dict(base, fuselage={"wall": fw}))
        t0 = time.time()
        r = json.loads(B.build_json(d))
        g = {}
        for p in r["pieces"]:
            g[p["group"]] = round(g.get(p["group"], 0) + p["mass_g"], 1)
        print(f"fus wall {fw}: total {r['stats']['print_mass_g']} g  {g}  ({time.time() - t0:.1f} s)")
    for v in B._job_cache.values():
        print("  job", v["time_s"], "s", [p["id"] for p in v["pieces"]])
