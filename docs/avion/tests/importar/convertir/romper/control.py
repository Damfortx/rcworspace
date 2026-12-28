"""¿De verdad ve los fallos? Estropea a propósito un avión que sale BIEN y mira que revisa.py lo diga: python control.py <carpeta de un modelo> <temporal>"""
import json, os, shutil, sys, numpy as np
from revisa import revisa
src, tmp = sys.argv[1], sys.argv[2]; J0 = json.load(open(src + "/plan.json"))
def mueve(d, p, f): V = np.fromfile(f"{d}/p_{p}.V", "<f4").reshape(-1, 3); f(V).astype("<f4").tofile(f"{d}/p_{p}.V")
def stl(d, n, f): b = open(f"{d}/{n}", "rb").read(); open(f"{d}/{n}", "wb").write(f(b))
def plan(d, f): J = json.loads(json.dumps(J0)); f(J); json.dump(J, open(d + "/plan.json", "w"))
C = {"ala metida 1 mm en el cuerpo": (lambda d: mueve(d, "wing_1", lambda V: V - [0, 1, 0]), "se pisan"), "alerón 1,5 mm más adelante": (lambda d: mueve(d, "wing_aileron", lambda V: V - [1.5, 0, 0]), "choca al girar"), "varilla torcida 4 mm": (lambda d: plan(d, lambda J: J["tubes"][0]["b"].__setitem__(2, J["tubes"][0]["b"][2] + 4)), "la varilla de wing choca"), "batería 6 mm más ancha": (lambda d: plan(d, lambda J: J["batt"].update(w=J["batt"]["w"] + 6)), "batería"), "un triángulo de menos": (lambda d: stl(d, "wing_1_r0.stl", lambda b: b[:80] + (int.from_bytes(b[80:84], "little") - 1).to_bytes(4, "little") + b[84:-50]), "sólido cerrado"), "tapa 2 mm más larga": (lambda d: mueve(d, "hatch", lambda V: np.where(V > [V[:, 0].mean(), 1e9, 1e9], V + [2, 0, 0], V)), "hatch"), "100 g de menos": (lambda d: plan(d, lambda J: J["F"].update(g=J["F"]["g"] - 100)), "peso total"), "equilibrio 25 mm atrás": (lambda d: plan(d, lambda J: J["F"].update(cg=[c + 25 for c in J["F"]["cg"]])), "equilibrio"), "mínima de 24 km/h": (lambda d: plan(d, lambda J: J["F"].update(vmin=24)), "optimista"), "cuna 3 mm más alta": (lambda d: mueve(d, "wing_cradle", lambda V: V * [1, 1, 1] + [0, 0, 3]), "varilla de wing")}
mal = 0
for n, (f, w) in C.items():
    d = tmp + "/c"; shutil.rmtree(d, ignore_errors=True); shutil.copytree(src, d); f(d); _, F, _, _ = revisa(d); si = any(w in q for q in F); mal += not si; print("lo ve " if si else "NO LO VE", n, "→", [q[:90] for q in F][:3], flush=True); shutil.rmtree(d)
print("SIN VER:", mal)
