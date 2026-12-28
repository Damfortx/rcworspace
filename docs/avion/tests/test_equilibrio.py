"""El equilibrio dice lo mismo en todas partes: la página (equilibrio.js) y el servidor (mech3d/aircraft_equilibrio.py), con los 36 aviones en tres tamaños.

    .venv/bin/python docs/avion/tests/test_equilibrio.py                 impresos (unos 30 s)
    … test_equilibrio.py foam trainer,biplane,…                          además con lo que pesa la espuma de sus planos (3 a 8 s por avión; sin tipos, los 36: unos 7 min)
Comprueba: misma batería, mismo plomo y misma frase en JS y en Python; al abrir «Equilibrio», el CG sale dentro del intervalo; la batería, dentro de su sitio;
y si pide plomo, con ese plomo el CG cae en su punto. Con «balsa», que balsa_mass.py deja el CG en su punto en los tipos que salen."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../.."))
sys.path.insert(0, ROOT)
from mech3d import aircraft as ac, aircraft_equilibrio as eq  # noqa: E402

WHAT = sys.argv[1] if len(sys.argv) > 1 else "impreso"
ONLY = sys.argv[2] if len(sys.argv) > 2 else ""
bad = n = 0


def chk(c, msg):
    global bad, n
    n += 1
    if not c:
        bad += 1
        print("MAL ", msg, flush=True)


def page(foam=None):
    r = subprocess.run(["node", os.path.join(HERE, "equilibrio.mjs"), ONLY], input=json.dumps({"foam": foam or {}}), capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    return json.loads(r.stdout)


def same(o, kind, items, foam=None):
    who = f"{o['type']} {o['size']} {kind}"
    p, j = eq.equilibrio(ac.normalize_design(o["design"]), o["design"], items, "foamboard" if foam else "print3d", foam), o[kind]
    for k in ("x", "bmin", "bmax", "ballast", "aft", "cg_got", "mass_g"):
        chk(abs(p[k] - j[k]) < 0.6, f"{who}: {k} {p[k]:.1f} en el servidor y {j[k]:.1f} en la página")
    chk(eq.decir(p) == j["text"], f"{who}: frases distintas\n       {eq.decir(p)}\n       {j['text']}")
    chk(not j["cabe"] or j["bmin"] - 0.5 <= j["x"] <= j["bmax"] + 0.5, f"{who}: la batería se sale de su sitio")
    lab = o["foam_lab" if foam else "lab"]
    chk(lab["min"] - 0.05 <= lab["cg"] <= lab["max"] + 0.05, f"{who}: «Equilibrio» recién abierto da CG {lab['cg']:.1f} ({lab['min']:.1f}–{lab['max']:.1f})")
    if j["ballast"] or j["aft"]:
        chk(abs(lab["cg"] - j["cg"]) < 1, f"{who}: con su plomo el CG queda en {lab['cg']:.1f}, no en {j['cg']:.1f}")


J = page()
for o in J:
    same(o, "print", o["items"])
if WHAT == "foam":
    from mech3d import foamboard as fb
    F = {}
    for o in J:
        pl = fb.plans(dict(o["design"], foam={"wing_method": "auto"}, build={"method": "foamboard"}))
        F[f"{o['type']}|{o['size']}"] = {"items": json.loads(json.dumps(pl["summary"]["mass_items"])), "wall": pl["foam"]["thickness"], "text": pl["summary"]["balance"]["text"]}
        s = pl["summary"]
        g = sum(q["m"] for q in s["mass_items"] if q["k"] != "rods")
        chk(abs(g / s["mass_total_g"] - 1) < 0.12, f"{o['type']} {o['size']}: la espuma del equilibrio pesa {g:.0f} g y la de los planos {s['mass_total_g']:.0f}")
        chk(any(x.startswith("Equilibra") and s["balance"]["text"] in x for x in s["steps"]), f"{o['type']} {o['size']}: el paso «Equilibra» no lo dice")
    for o in page(F):
        q = F[f"{o['type']}|{o['size']}"]
        same(o, "foam", [(x["m"], x["x"], x["k"]) for x in q["items"]], {"thickness": q["wall"]})
        chk(q["text"] == o["foam"]["text"], f"{o['type']} {o['size']}: los planos dicen otra cosa que la página")
if WHAT == "balsa":
    from mech3d import balsa
    with open(os.path.join(ROOT, "app/static/plane/data/balsa.json"), encoding="utf-8") as h:
        T = json.load(h)["types_ok"]
    for o in J:
        if o["type"] not in T:
            continue
        s = balsa.plans(dict(o["design"], build={"method": "balsa"}))["summary"]
        L, c = s.get("mass_items"), s.get("cg") or {}
        if not L:
            print(f"     {o['type']} {o['size']}: no sale en balsa", flush=True)
            continue
        got = sum(q["g"] * q["x"] for q in L) / sum(q["g"] for q in L)
        chk(abs(got - c["x"]) < 1, f"{o['type']} {o['size']}: en balsa el CG da {got:.1f} y tiene que dar {c['x']:.1f}")
        print(f"     {o['type']} {o['size']}: batería a {c['battery_from_firewall']:.0f} mm del cortafuegos, plomo {c['lead_g']:.0f} g {c['lead_at']}", flush=True)
print(f"{len(J)} aviones, {n} comprobaciones, {bad} fallos")
sys.exit(bool(bad))
