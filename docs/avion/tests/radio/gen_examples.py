"""Genera los dos ejemplos resueltos del enlace (alerón de ala y timón con flecha): .venv/bin/python docs/avion/tests/radio/gen_examples.py"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, ROOT)
from mech3d import aircraft as ac, radio_links as R

D = os.path.join(ROOT, "docs", "avion", "tests", "designs")
CASES = {
    "aleron_ala": ("trainer", {"on": True, "servos": [
        {"id": "ail_R", "type": "9g", "mount": "wing", "surface": "wing", "side": "R", "at": 0.5, "ch": 1, "arm": {"len": 10, "side": 1}}],
        "links": [{"id": "l_ail_R", "servo": "ail_R", "control": "wing.ailerons.R", "rod": {"kind": "wire", "d": 1.2}, "horn": {"h": 14, "side": "down"}}]},
        [{"ail": v} for v in (-1, -0.5, 0, 0.25, 0.5, 1)]),
    "timon_flecha": ("warbird", {"on": True, "servos": [
        {"id": "rud", "type": "9g", "mount": "fuselage", "side": "R", "pos": {"x": 400, "y": 16, "z": 2}, "turn": "up", "ch": 4, "arm": {"len": 12, "side": 1}}],
        "links": [{"id": "l_rud", "servo": "rud", "control": "vtail.rudder.C", "rod": {"kind": "carbon", "d": 2}, "horn": {"h": 15, "side": "right", "at": 0.2}}]},
        [{"rud": v} for v in (-1, -0.5, 0, 0.25, 0.5, 1)]),
}


def main():
    for name, (dn, radio, sticks) in CASES.items():
        d0 = json.load(open(os.path.join(D, dn + ".json"), encoding="utf-8"))["designs"]["def"]
        d = ac.normalize_design(dict(d0, radio=radio))
        res = R.Res(R.Plane(d), d.get("radio") or R.normalize(radio)).json()
        l = res["links"][0]
        used = l["control"]
        rows = []
        for st in sticks:
            r = R.simulate(res, st)
            th, de = r["servos"][l["servo"]], r["controls"][used]
            rows.append({"sticks": st, "theta": round(th, 5), "delta": round(de, 5), "A": R._r(l["_L"].A(th), 4), "H": R._r(l["_L"].H(de), 4)})
        curve = [{"theta": t, "delta": None if l["_L"].delta(t) is None else round(l["_L"].delta(t), 5)} for t in range(-90, 91, 10)]
        out = {"nota": f"Avión: docs/avion/tests/designs/{dn}.json (designs.def) + este bloque radio. Todo en mm y grados.", "design": dn, "radio_in": radio,
               "check": R.strip(dict(res, controls=[c for c in res["controls"] if c["id"] == used])), "cases": rows, "curve": curve}
        with open(os.path.join(HERE, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print(name, "varilla", l["len"], "mm", {k: l[k] for k in ("th_up", "th_dn", "dir", "reach")}, l["geo"]["th_lim"], l["geo"]["de_lim"], l["geo"]["gain0"])
        for r in rows:
            print("  ", r)


if __name__ == "__main__":
    main()
