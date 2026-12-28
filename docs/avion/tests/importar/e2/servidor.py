"""Pasa diseños convertidos por las comprobaciones del servidor.  python e2/servidor.py <disenos.jsonl> <i>/<n> [foam] [build] [--solo texto]
Cada línea de entrada: {"id", "design"}. Sale una línea JSON por diseño: recortes de normalize_design, planos de foamboard, piezas 3D."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../../../.."))
from mech3d import aircraft as ac  # noqa: E402

FIELDS = {"wing": ("span", "root_chord", "tip_chord", "sweep", "dihedral", "twist", "x", "z"), "wing2": ("span", "root_chord", "tip_chord", "sweep", "dihedral", "x", "z"),
          "htail": ("span", "root_chord", "tip_chord", "sweep", "dihedral", "x", "z"), "vtail": ("height", "root_chord", "tip_chord", "sweep", "x", "z"),
          "fuselage": ("length", "width", "height"), "engines": ("prop_d", "edf_d", "nac_d", "nac_len"), "gear": ("wheel_d", "track")}


def clipped(d, n):
    out = []
    for k, F in FIELDS.items():
        a, b = d.get(k), n.get(k)
        if not isinstance(a, dict) or not isinstance(b, dict) or a.get("on") is False:
            continue
        for f in F:
            if f == "tip_chord" and a.get("shape") == "elliptic":     # en la elíptica la punta la pone siempre el servidor
                continue
            if isinstance(a.get(f), (int, float)) and isinstance(b.get(f), (int, float)) and abs(a[f] - b[f]) > 0.51:
                out.append(f"{k}.{f} {a[f]}→{b[f]}")
    return out


def main():
    path, part = sys.argv[1], sys.argv[2]
    i, n = map(int, part.split("/"))
    what = sys.argv[3:]
    solo = what[what.index("--solo") + 1] if "--solo" in what else None
    rows = [json.loads(q) for q in open(path, encoding="utf-8")]
    if solo:
        rows = [r for r in rows if solo in r["id"]]
    for r in rows[i::n]:
        d, o = r["design"], {"id": r["id"]}
        try:
            N = ac.normalize_design(json.loads(json.dumps(d)))
            o["clip"] = clipped(d, N)
            ac.flight_stats(N)
            if "foam" in what:
                from mech3d import foamboard as fb
                t = time.time()
                p = json.loads(fb.plans_json({**d, "build": "foam"}))
                o["foam"] = len(p.get("sheets") or [])
                o["foam_s"] = round(time.time() - t, 1)
                o["foam_warn"] = [w if isinstance(w, str) else (w.get("text") or w.get("msg")) for w in p.get("warnings") or []]
            if "build" in what:
                from mech3d import aircraft_build as ab
                t = time.time()
                p = json.loads(ab.build_json(N))
                P = p["pieces"]
                o["n"], o["s"] = len(P), round(time.time() - t, 1)
                o["big"] = sum(1 for q in P if not (q.get("info") or q).get("fits_bed", q.get("fits_bed", True)))
                o["empty"] = sum(1 for q in P if not q.get("mesh") or not q["mesh"].get("i"))
                o["warn"] = p.get("warnings") or p.get("warns") or []
        except Exception as e:                                   # noqa: BLE001 (es una prueba: se apunta y se sigue)
            o["err"] = f"{type(e).__name__}: {e}"[:300]
        print(json.dumps(o, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
