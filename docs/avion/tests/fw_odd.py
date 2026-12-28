import sys, time, json, traceback
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A, aircraft_fw as FW
V = {
 "minimal": {"pod": {"on": False}, "winglets": {"on": False}, "motor": {"mount": "none"},
             "wing": {"joiner": {"on": False}, "elevons": {"on": False}}, "print": {"joint": "none", "cg_mark": False}},
 "diedro_raro": {"wing": {"dihedral": 4, "twist": -4, "twist_auto": False, "tip_airfoil": "naca:2412", "spars": [{"pos": 0.3, "d": 5, "end": 0.6}]},
                 "winglets": {"cant": 20, "x_off": 0}, "pod": {"z": -3, "x": 40, "length": 150}, "cuts": {"wing": [120, 260, 380]}},
 "flecha_adelante": {"wing": {"sweep": -40, "twist": 0, "twist_auto": False}, "motor": {"mount": "none"}, "cuts": {"wing": [150, 300]}},
 "solo_tipo": {},
}
for name, over in V.items():
    t0 = time.time()
    try:
        d = A.normalize_design(A._merge({"type": "flying_wing"}, over)) if name == "solo_tipo" else A.normalize_design(A._merge(FW.template(), over))
        pieces, warns, info, dt = A.assemble(d)
        st = A.flight_stats(d)
        bad = [p["id"] for p in pieces if not p["valid"] or p["nsolids"] != 1 or p["volume"] < 1]
        nofit = [p["id"] for p in pieces if not A._orient(p["verts"], p["bases"], d["print"]["bed"], p["fallback"])[2]]
        print(f"{name}: {len(pieces)} piezas {dt:.1f}s malas={bad} no_caben={nofit} avisos={warns}")
        print("   stats warnings:", [(w['id'], w['lvl']) for w in st["warnings"]], "twist", d["wing"]["twist"], "pank", st["panknin"]["twist_suggested"])
        txt = A.readme(d, pieces, [p["id"] for p in pieces], info)
        assert "CENTRO DE GRAVEDAD" in txt
    except Exception:
        traceback.print_exc()
        print(f"{name}: FALLÓ")
