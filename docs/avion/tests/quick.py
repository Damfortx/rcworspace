import sys, time, json
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A

d = A.normalize_design(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
t0 = time.time()
pieces, warns, info, dt = A.assemble(d)
print("assemble %.1f s" % dt, {k: v.get("time_s") for k, v in info.items()})
for p in pieces:
    print(f"  {p['id']:12s} {p['name']:34s} vol={p['volume']:10.0f} valid={p['valid']} nsol={p['nsolids']} tris={len(p['mesh']['i']) // 3}")
for w in warns:
    print("  WARN", w)
t0 = time.time()
txt = A.build_json(d)
print("build_json extra %.1f s, %d KB" % (time.time() - t0, len(txt) // 1024))
r = json.loads(txt)
for p in r["pieces"]:
    print(f"  {p['id']:12s} size={p['print_size']} fits={p['fits_bed']} mass={p['mass_g']} warn={p['warn']}")
print(r["stats"])
print(r["warnings"])
