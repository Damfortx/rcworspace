"""Valores de referencia del servidor para test_v3_page_geo.mjs: puntos de superficies y fuselajes, mandos, cortes y datos de vuelo (sin construir piezas).
Uso: .venv/bin/python docs/avion/tests/v3_ref.py diseños.json salida.json"""
import json, math, os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
import numpy as np
from mech3d import aircraft as A


def ref(d0):
    d = A.normalize_design(d0)
    o = {"surf": [], "fus": [], "stats": None, "cuts": {}, "v3": A.is_v3(d), "ctrl": {}, "warn": []}
    F, S = A.make_fus(d), A.surfaces(d)
    for k, s in S.items():
        for t in (0.0, 0.07, 0.22, 0.41, 0.55, 0.73, 0.86, 0.93, 0.97, 1.0):
            xs, zu, zl = s.af(t)
            c = s.chord(t)
            for xa in (0.0, 0.05, 0.25, 0.6, 1.0):
                for side, z in (("up", zu), ("lo", zl)):
                    p = s.to_world(s.place(t, [[xa * c, float(np.interp(xa, xs, z)) * c]]))[0]
                    o["surf"].append([k, t, xa, side, *[round(float(v), 5) for v in p]])
    link = A.tail_link(d, S, F)
    for k, s in S.items():
        o["cuts"][k] = A.surf_cuts(d, k, s, link) if o["v3"] else [c for c in d["cuts"].get(k, [])]
        w = []
        if o["v3"]:
            lst = k in A.WING_KINDS and isinstance(d[k].get("controls"), list)
            c = A._ctx().wing_controls(d, s, F, w, k, S) if lst else A._ctrl_v3(k, d, s, F, S, w)
            c = c if isinstance(c, list) else [c] if c else []
            o["ctrl"][k] = [[round(float(q["sa"]), 3), round(float(q["sb"]), 3), round(float(q["hinge"]), 4)] for q in c]
    if F is not None:
        for u in np.linspace(0, 1, 47):
            X = float(u * F.Ln)
            for ang in np.linspace(0, 2 * math.pi, 14)[:-1] + 0.1:
                o["fus"].append([round(X, 6), float(ang), *[round(float(v), 5) for v in F.ring_point(X, 0.0, float(ang))[1:]]])
    o["stats"] = json.loads(json.dumps(A.flight_stats(d), default=float))
    try:
        from mech3d import aircraft_body as B
        o["place"] = place(B, d, F, S) if o["v3"] else {}
    except Exception as e:
        o["place"] = {"error": f"{type(e).__name__}: {e}"}
    return o


def _flt(v):
    if isinstance(v, dict):
        return {str(k): _flt(x) for k, x in v.items() if not callable(x)}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_flt(x) for x in v]
    if isinstance(v, (int, float, np.floating, np.integer)) and not isinstance(v, bool):
        return round(float(v), 4)
    return v if isinstance(v, (str, bool)) or v is None else str(type(v).__name__)


def place(B, d, F, S):
    """Colocación de góndolas, tren, flotadores, hélices… tal como la calculan las funciones de aircraft_body."""
    out = {}
    for name, args in (("nose_motor", (d, F)), ("nacelles", (d, S)), ("edf_data", (d, F)), ("gear_layout", (d, F, S)), ("boom_data", (d, F, S))):
        fn = getattr(B, name, None)
        if fn is None:
            continue
        try:
            out[name] = _flt(fn(*args))
        except Exception as e:
            out[name] = f"ERR {type(e).__name__}: {e}"
    if hasattr(B, "strut_data"):                            # pies de cada montante, en el mismo orden que la página
        out["strut_data"] = []
        for m in B.strut_data(d, F, S):
            if m["kind"] == "wing":
                out["strut_data"].append(_flt([*m["top"], *m["bot"]]))
            else:
                f = B._strut_feet(d, F, m)
                out["strut_data"].append(_flt([m["y"], *[v for p in f["hi"] for v in p], *[v for p in f["lo"] for v in p]]))
    return out


if __name__ == "__main__":
    D = json.load(open(sys.argv[1]))
    R = {}
    for k, d in D.items():
        try:
            R[k] = ref(d)
        except Exception as e:
            R[k] = {"error": f"{type(e).__name__}: {e}"}
    json.dump(R, open(sys.argv[2], "w"))
    print(len(R), "diseños;", [f"{k}: {v['error']}" for k, v in R.items() if "error" in v])
