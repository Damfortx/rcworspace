"""Regresión v1/v2: los diseños sin campos nuevos dan EXACTAMENTE las mismas piezas, fichas, avisos y datos de vuelo que la copia de antes de v3.
Uso: nice -n 15 .venv/bin/python docs/avion/tests/regress_v2.py CARPETA_ANTES_DE_V3 [caso…]       (la copia: tar xzf docs/avion/snapshot-2026-12-22-antes-v3.tar.gz -C CARPETA)
Los campos nuevos de la respuesta (stats de §2) se admiten; nada de lo que ya había puede cambiar."""
import hashlib, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CHILD = r'''
import json, os, sys, hashlib
sys.path.insert(0, sys.argv[1])
os.environ["MECH3D_PLANE_WORKERS"] = "3"
from mech3d import aircraft as A, aircraft_build as B
def main():
    assert os.path.abspath(A.__file__).startswith(os.path.abspath(sys.argv[1])), A.__file__
    out = {}
    for k, d in json.load(open(sys.argv[2])).items():
        r = json.loads(B.build_json(A.normalize_design(d)))
        for p in r["pieces"]:
            p["mesh"] = hashlib.md5(json.dumps(p["mesh"]).encode()).hexdigest(), len(p["mesh"]["i"])
            for f in p["features"]:
                f["mesh"] = hashlib.md5(json.dumps(f["mesh"]).encode()).hexdigest()
        for e in r["extras"]:
            e["mesh"] = hashlib.md5(json.dumps(e["mesh"]).encode()).hexdigest()
        out[k] = {q: r[q] for q in ("pieces", "extras", "stats", "warnings")}
        print("  ", os.path.basename(sys.argv[1]) or sys.argv[1], k, len(r["pieces"]), r["time_s"], "s", flush=True)
    json.dump(out, open(sys.argv[3], "w"))
if __name__ == "__main__":
    main()
'''


def cases():
    def des(t, q="def"):                                    # como los guardaba la página entonces: sin print.fit (sólo lo traen los aviones nuevos)
        d = json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][q]
        d["print"].pop("fit", None)
        return d
    C = {t: des(t) for t in ("trainer", "aero3d", "glider", "fw_zagi", "fw_glider")}
    T = {"cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
    C["defecto"] = {}
    C["pasadores"] = dict(T, print={"joint": "pins"})
    C["geodesica_servo"] = dict(T, wing={"structure": {"mode": "geodesic"}, "controls": [{"id": "a", "type": "aileron", "start": 0.5, "end": 0.95, "servo": {"on": True, "size": "9g"}},
                                                                                         {"id": "f", "type": "flap", "start": 0.12, "end": 0.45}]})
    C["esqueleto"] = dict(T, wing={"structure": {"mode": "skeleton"}})
    return C


def diff(a, b, path=""):
    """Todo lo que estaba en a tiene que seguir igual en b (b puede traer claves de más)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in a for x in (diff(a[k], b[k], f"{path}.{k}") if k in b else [f"{path}.{k}: falta"])]
    if isinstance(a, list) and isinstance(b, list):
        return [f"{path}: {len(a)} → {len(b)}"] if len(a) != len(b) else [x for i, (p, q) in enumerate(zip(a, b)) for x in diff(p, q, f"{path}[{p.get('id', i) if isinstance(p, dict) else i}]")]
    return [] if a == b else [f"{path}: {str(a)[:80]} → {str(b)[:80]}"]


def main():
    old, only = sys.argv[1], sys.argv[2:]
    C = {k: v for k, v in cases().items() if not only or k in only}
    with tempfile.TemporaryDirectory() as tmp:
        f, prog = os.path.join(tmp, "in.json"), os.path.join(tmp, "hijo.py")
        json.dump(C, open(f, "w"))
        open(prog, "w").write(CHILD)
        R = []
        for i, root in enumerate((os.path.abspath(old), ROOT)):
            if not os.path.exists(os.path.join(root, "data")):
                os.symlink(os.path.join(ROOT, "data"), os.path.join(root, "data"))
            subprocess.run([os.path.join(ROOT, ".venv/bin/python"), prog, root, f, os.path.join(tmp, f"{i}.json")], check=True, cwd=root, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
            R.append(json.load(open(os.path.join(tmp, f"{i}.json"))))
    bad = 0
    for k in C:
        d = diff(R[0][k], R[1][k])
        bad += bool(d)
        print(f"{'✗' if d else '✓'} {k}: {len(R[0][k]['pieces'])} piezas, {len(d)} diferencias")
        for x in d[:8]:
            print("     ", x)
    print(f"{len(C) - bad}/{len(C)} idénticos")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
