import os, sys, time, json, cProfile, pstats
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A, aircraft_build as B
base = {"name": "Entrenador ala alta", "cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
d = A.normalize_design(base)
plan = B._plan(d)
which = sys.argv[1] if len(sys.argv) > 1 else "fuselage"
k = int(sys.argv[2]) if len(sys.argv) > 2 else 0
name, key, K, _ = next(p for p in plan if p[0] == which)
pr = cProfile.Profile()
t0 = time.time()
pr.enable()
r = B._work(d, key, K, k)
pr.disable()
print("job", which, k, "of", K, "%.2f s" % (time.time() - t0), [p["id"] for p in r["pieces"]])
st = pstats.Stats(pr)
st.sort_stats("cumulative").print_stats(28)
