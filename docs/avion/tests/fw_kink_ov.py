import sys
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A, aircraft_fw as FW
d = A.normalize_design(A._merge(FW.template("fw_glider_120"), {"wing": {"kink": {"on": True, "y": 100, "chord": 200, "sweep": 40}}}))
comps = FW.components(d)
P = {p["id"]: p for _, c in comps for p in c["pieces"]}
a, b = P["wing_R1"]["shape"], P["wing_R2"]["shape"]
i = a & b
print("inter", i.volume)
for s in i.solids():
    bb = s.bounding_box()
    print(round(s.volume, 3), [round(v, 2) for v in (bb.min.X, bb.min.Y, bb.min.Z, bb.max.X, bb.max.Y, bb.max.Z)])
