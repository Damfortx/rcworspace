import os, sys, time, json
os.environ.setdefault("MECH3D_PLANE_WORKERS", "6")
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A, aircraft_build as B

TRAINER = {"name": "Entrenador ala alta", "cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
over = json.loads(sys.argv[1]) if len(sys.argv) > 1 else TRAINER
if __name__ == "__main__":
    d = A.normalize_design(over)
    t0 = time.time()
    B.warm(background=False)
    print("warm %.1f s" % (time.time() - t0), flush=True)
    t0 = time.time()
    txt = B.build_json(d)
    dt = time.time() - t0
    r = json.loads(txt)
    print("build %.1f s, %d KB, jobs %s" % (dt, len(txt) // 1024, r["jobs"]))
    for p in r["pieces"]:
        fk = {}
        for f in p["features"]:
            fk[f["kind"]] = fk.get(f["kind"], 0) + 1
        i = p["info"]
        print(f"  {p['id']:12s} {p['name']:30s} m={p['mass_g']:6.1f} size={p['print_size']} fits={p['fits_bed']} tris={len(p['mesh']['i'])//3} feats={fk}")
        print(f"      joints={[(j['with'], j['kind'], j['at']) for j in i['joints']]} ribs={i['rib_stations']} spars={i['spars']} min={i['print_min']}")
        print(f"      {i['orientation']} | {i['notes']} warn={p['warn']}")
    print("extras:", [(e["kind"], e["name"]) for e in r["extras"]])
    print("stats:", {k: v for k, v in r["stats"].items() if k in ("print_mass_g", "pieces", "pieces_too_big", "extras", "print_min")})
    print("warnings:", r["warnings"])
    t0 = time.time()
    txt2 = B.build_json(A.normalize_design(dict(over, name="otro")))
    print("rebuild (solo cambia nombre) %.2f s" % (time.time() - t0))
