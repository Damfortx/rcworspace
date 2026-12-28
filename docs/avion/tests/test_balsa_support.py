"""BALSA: qué aviones salen y cuáles no (docs/avion/specs/balsa_spec.md §1). `.venv/bin/python docs/avion/tests/test_balsa_support.py [ver]`
Los 9 de siempre × 3 tamaños, con las medidas de su ala; los 37 tipos salen a su tamaño normal, en mm y en pulgadas; mensajes; tamaño sugerido; parámetros."""
import glob, json, os, sys, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
from mech3d import aircraft as ac, balsa, balsa_geo as geo  # noqa: E402

D = os.path.join(ROOT, "docs", "avion", "tests", "designs")
YES7 = ["trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero"]
NO = {(t, "min") for t in ("trainer", "stol", "glider", "motoglider")}
CAPS = {"trainer": (3, 3), "trainer_low": (3, 3), "sport": (3, 3), "stol": (3, 3), "glider": (2, 10), "motoglider": (2, 8), "bush": (2, 8), "biplane": (2, 5), "bipe_aero": (2, 8)}      # estos tres, desde el 28-12-2026: con batería de tamaño normal pesan de 80 a 200 g más y piden más tapa
bad = []
see = "ver" in sys.argv


def ok(c, what):
    if not c:
        bad.append(what)
        print("  MAL", what)


des = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8"))["designs"] for f in sorted(glob.glob(D + "/*.json"))}
ok(len(des) == 38, f"38 tipos: {len(des)}")
for units in ("mm", "in"):
    t0, n = time.time(), 0
    for t in YES7:
        for z in ("min", "def", "max"):
            raw = dict(des[t][z], balsa={"units": units})
            r, d, b, SS, F, q = balsa._check(raw)
            n += r["ok"]
            ok(r["ok"] == ((t, z) not in NO), f"{units} {t} {z}: {r}")
            if see and q and "tau" in q:
                print(f"{units} {t:11s} {z} b{d['wing']['span']:.0f} e{q['e']} tapa{q['cap']} Ø{q['rod_d']} alcance {q['reach']:.0f} brazo {q['arm']:.0f} F {q['F']:.0f} tau {q['tau']:.1f} {q['pack_mat']}"
                      f" alma {q['h_web']:.1f} hasta {100 * q['web_end'] / q['panel'].Le:.0f}% θ{q['theta']:.1f} {q['mode']} dz{q['dz']:.1f} g{q['g']:.3f} queda {q['left']:.0f} servo {q.get('servo_h', 0):.1f} {q['bad']}")
            if not r["ok"]:
                w = r["why"][0]
                if see:
                    print("   ", t, z, d["wing"]["span"], r)
                ok(len(r["why"]) == 1 and w["code"] in geo.DATA["size_codes"], f"{t} {z}: motivo de tamaño {r}")
                if "fix" in w:                                      # lo que se ofrece, sale
                    k = w["fix"]["span"] / d["wing"]["span"]
                    ok(balsa.support(balsa.scaled(raw, k))["ok"], f"{t} {z}: a {w['fix']['span']} tampoco sale")
                    ok((" Desde " in w["msg"]) == (k > 1) and f" {w['fix']['span'] / 10:.0f} cm" in w["msg"], w["msg"])
            if units == "mm" and z == "def":
                ok(q["cap"] == CAPS[t], f"{t}: tapa {q['cap']} y no {CAPS[t]}")
    print(f"{units}: {n} de 27 salen ({time.time() - t0:.1f} s)")
    ok(n == 23, f"{units}: {n} de 27")
    yes = [t for t in des if balsa.support(dict(des[t]["def"], balsa={"units": units}))["ok"]]
    print(f"{units}: de los 37 tipos salen {len(yes)}: {yes}")
    ok(sorted(yes) == sorted(set(des) - {"twin_body"}) == sorted(geo.DATA["types_ok"]), f"{units}: los 37 tipos")
for t in des:                                                       # cada «no» dice por qué, con palabras
    for z in ("min", "max"):
        r = balsa.support(des[t][z])
        ok(r["ok"] or r["why"] and all(w["msg"] and "{" not in w["msg"] for w in r["why"]), f"{t} {z}: sin motivo")
q = json.loads(json.dumps(des["floatplane"]["def"]))                # sin flotadores sale solo
q["gear"]["kind"] = "none"
ok(balsa.support(q)["ok"], "floatplane sin flotadores")
ok(balsa.support(json.loads(json.dumps(des["glider"]["def"])))["ok"], "glider")
r = balsa.plans(dict(des["triplane"]["def"], engines={"layout": "edf"}, fuselage=dict(des["triplane"]["def"]["fuselage"], kind="jet")))      # tres alas y una turbina dentro: esa mezcla no
ok(not r["support"]["ok"] and r["sheets"] == r["parts"] == r["model3d"] == [], "un «no» no trae piezas")

# --- parámetros (§4.1)
P = balsa.balsa_params
p = P({})
ok(p["machine"] == "diode40" and p["bed"] == [380, 380] and p["kerf"] == {"balsa": .15, "ply": .15, "birch": .15} and p["table"] == [1000, 100] and p["page"] == "A4" and not p["tabs"], f"por defecto {p}")
p = P({"balsa": {"units": "in"}})
ok(p["table"] == [915, 100] and p["page"] == "Letter" and p["t_real"]["balsa1.5"] == 1.6 and p["t_real"]["ply3"] == 3.2, f"pulgadas {p}")
p = P({"balsa": {"cut": "knife", "kerf": {"balsa": .3}, "coupon": {"balsa3": ["D", 98.5]}}})
ok(p["kerf"]["balsa"] == 0 and p["bed"] is None and p["coupon"] == {}, f"cúter {p}")
p = P({"balsa": {"coupon": {"balsa3": ["E", 98.4], "ply3": ["e", 98.4], "balsa2": ["Z", 98], "balsa1": ["A", 20]}}})
ok(p["kerf"]["balsa"] == .16 and p["t_real"]["balsa3"] == 3.26 and p["t_real"]["ply3"] == 3.21 and set(p["coupon"]) == {"balsa3", "ply3"}, f"cupón {p}")
p = P({"balsa": {"machine": "own", "bed": [50, 9999], "table": [10, 1e9], "ply": ["x", None], "kerf": {"balsa": 9, "ply": "hola"}, "real": {"balsa3": 9, "ply3": 2.9, "otro": 1},
                 "page": "Oficio", "units": 7, "cut": [], "coupon": {"ply3": [None, "a"]}}})
ok(p["bed"] == [200, 1500] and p["table"] == [500, 150] and p["ply"] == [600, 300] and p["kerf"]["balsa"] == .5 and p["real"] == {"balsa3": 3.6, "ply3": 2.9} and p["page"] == "A4", f"basura {p}")
for q in ({}, {"units": "in"}, {"cut": "knife"}, {"machine": "k40", "coupon": {"balsa3": ["E", 98.4]}, "real": {"ply3": 2.9}}, p):
    a = P({"balsa": q})
    ok(P({"balsa": a}) == a, f"repetir no da lo mismo: {q}")
ok(all(balsa.MSG[c] for c in ("family", "wings", "shape", "breaks", "dihedral", "sweep", "height", "tail", "engine", "body", "gear")), "mensajes")
print("TODO BIEN" if not bad else f"{len(bad)} FALLOS")
sys.exit(bool(bad))
