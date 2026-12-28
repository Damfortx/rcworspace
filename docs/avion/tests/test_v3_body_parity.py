"""Referencia del servidor para comparar con bodygeo.js: vuelca perfiles y colocaciones de los casos de test_v3_body.py.
   .venv/bin/python docs/avion/tests/test_v3_body_parity.py > ref.json ; node docs/avion/tests/test_v3_body_parity.mjs ref.json"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import test_v3_body as T
from mech3d import aircraft as A, aircraft_body as B


def clean(v):
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items() if not isinstance(x, (A.Surf, B.BodyFus)) and k != "n"}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [clean(x) for x in v]
    if isinstance(v, (np.floating, np.integer)):
        return float(v)
    return v if v is None or isinstance(v, (int, float, str, bool)) else None


out = {}
for name, fn in T.CASES.items():
    raw = fn()
    raw["wing"]["airfoil"] = "naca:2412"
    raw["fuselage"]["wall"] = 0.8
    d = A.normalize_design(raw)
    F, S = B.make_fus(d), A.surfaces(d)
    X = [round(float(x), 3) for x in np.linspace(0, F.Ln, 41)]
    feet = [clean(B._strut_feet(d, F, m)) for m in B.strut_data(d, F, S) if m["kind"] != "wing"]
    out[name] = {"design": raw, "X": X, "prof": F.prof(X).tolist(), "motors": clean(B.motors(d, F, S)), "gear": clean(B.gear_layout(d, F, S)), "edf": clean(B.edf_data(d, F)),
                 "boom": clean(B.boom_data(d, F, S)), "struts": clean(B.strut_data(d, F, S)), "feet": feet}
json.dump(out, sys.stdout)
