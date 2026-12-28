"""Valores de referencia del servidor (mech3d/aircraft.py) para comparar con la página. Sin red ni geometría pesada."""
import json, sys
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A

out = {}
af = {}
for code in ("2412", "0009", "0012"):
    xs, zu, zl = A.resample(A.naca4_raw(code))
    af[code] = {"xs": xs, "zu": zu, "zl": zl}
    out["naca" + code] = {"xs": xs.tolist(), "zu": zu.tolist(), "zl": zl.tolist()}
d = A.normalize_design({"wing": {"airfoil": "naca:2412"}, "htail": {"airfoil": "naca:0009"}, "vtail": {"airfoil": "naca:0009"}})
out["stats"] = A.flight_stats(d)
pts = []
w = A.Surf("wing", d["wing"], af["2412"], af["2412"])
for t in (0.0, 0.3, 0.5, 1.0):
    for frac in (0.0, 0.25, 0.6, 1.0):
        xs, zu, zl = w.af(t)
        import numpy as np
        for side, arr in (("up", zu), ("lo", zl)):
            z = float(np.interp(frac, xs, arr))
            P = w.place(t, [[frac * w.chord(t), z * w.chord(t)]])[0]
            pts.append({"kind": "wing", "t": t, "xa": frac, "side": side, "p": P.tolist()})
v = A.Surf("vtail", d["vtail"], af["0009"], af["0009"])
for t in (0.0, 0.5, 1.0):
    xs, zu, zl = v.af(t)
    z = float(np.interp(0.4, xs, zu))
    pts.append({"kind": "vtail", "t": t, "xa": 0.4, "side": "up", "p": v.place(t, [[0.4 * v.chord(t), z * v.chord(t)]])[0].tolist()})
out["points"] = pts
F = A.Fus(d["fuselage"], d["wing"])
out["fus"] = [{"X": X, "ab": list(F.ab(X)), "zc": F.zc(X)} for X in (0, 35, 70, 140, 300, 341, 550, 760)]
h = A.Surf("htail", d["htail"], af["0009"], af["0009"])
warns = []
out["ctrl"] = {
    "wing": A._ctrl_params("wing", d, w, F, None, warns),
    "htail": A._ctrl_params("htail", d, h, F, v, warns),
    "vtail": A._ctrl_params("vtail", d, v, F, h, warns),
}
out["design"] = d
print(json.dumps(out))
