"""El sitio del servo de delante a atrás, puesto en el panel del mando o en el del servo, llega a la pieza (también con los servos ya puestos).
  nice -n 15 .venv/bin/python docs/avion/tests/test_servo_xc.py          # segundos; no construye piezas"""
import copy, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from mech3d import aircraft as A, radio_links as R  # noqa: E402

bad = 0


def ok(c, m):
    global bad
    bad += not c
    print("bien" if c else "MAL ", m)


def sitio(raw, sub="ailerons"):
    d = A.normalize_design(copy.deepcopy(raw))
    s = d["wing"][sub]["servo"]
    pl = R.Plane(d)
    c = pl.ctls[f"wing.{sub}.R"]
    q, m, why = R.pocket(pl, c, s["size"], s["at"], s.get("xc"))
    return d, m["xc"] if m else why


for name, sub in (("twin_boom", "ailerons"), ("sport", "ailerons"), ("fw_zagi", "elevons")):
    x = json.load(open(os.path.join(HERE, "designs", name + ".json"), encoding="utf-8"))["designs"]["def"]
    x = x.get("design", x)
    if isinstance(x["wing"].get("controls"), list):
        continue
    ids = [("R", "r"), ("L", "l")]
    x["radio"] = {"on": True, "servos": [{"id": i, "type": "5g", "mount": "wing", "surface": "wing", "at": 0.4, "side": s, "links": ["k" + i]} for s, i in ids],
                  "links": [{"id": "k" + i, "servo": i, "control": f"wing.{sub}.{s}"} for s, i in ids]}
    x["wing"][sub]["servo"] = {"on": True, "size": "5g", "at": 0.4}
    a = sitio(x, sub)[1]
    y = copy.deepcopy(x)
    y["wing"][sub]["servo"]["xc"] = 0.3
    d, b = sitio(y, sub)
    ok(all(s.get("xc") == 0.3 for s in d["radio"]["servos"]) and d["wing"][sub]["servo"].get("xc") == 0.3, f"{name}: lo puesto en el mando llega a los dos servos")
    ok(isinstance(b, float) and b < a - (0.03 if sub == "ailerons" else 0), f"{name}: el hueco se mueve de {a} a {b}")
    y["radio"]["servos"][0]["xc"] = 0.45
    ok(sitio(y, sub)[0]["radio"]["servos"][1].get("xc") == 0.45, f"{name}: si los dos lo dicen, manda el servo")
    d = sitio(x, sub)[0]
    ok(not any("xc" in s for s in d["radio"]["servos"]) and "xc" not in d["wing"][sub]["servo"], f"{name}: sin tocarlo, no se escribe nada")
sys.exit(bad > 0)
