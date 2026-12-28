"""Con equipo propio (assist.mio), Python y la página dicen lo mismo: mismos pesos, mismo sitio de la batería, mismo plomo y la misma frase.
    python test_mio.py [<parte> <de>]"""
import json
import os
import subprocess
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(H, "../../../..")))
from mech3d import aircraft as ac, aircraft_equilibrio as eq, balsa_mass as bm  # noqa: E402
from mech3d.aircraft_mio import PROPIO, con_mio, mio_de  # noqa: E402

bad = n = 0


def ok(b, t):
    global bad, n
    n += 1
    if not b:
        bad += 1
        print("  MAL", t)


J = json.loads(subprocess.run(["node", os.path.join(H, "mio.mjs"), *sys.argv[1:3]], capture_output=True, text=True, check=True).stdout)
for o in J:
    B = eq.equilibrio(ac.normalize_design(o["d"]), o["d"], o["it"])
    w = max(abs(B["x"] - o["x"]), abs(B["mass_g"] - o["M"]), abs(B["ballast"] - o["b"]), abs(B["aft"] - o["a"]))
    ok(w <= 0.6 and eq.decir(B) == o["t"], f"{o['d']['assist']['type']} {o['d']['wing']['span']} {w:.1f} | {eq.decir(B)} | {o['t']}")
con = sum(1 for o in J if o.get("n"))
print(len(J), "diseños con equipo propio,", con, "de ellos con cambios en el avión,", bad, "distintos entre Python y la página")

# lo que no cuadra se ignora: nada de lo que venga en `mio` puede tirar la cuenta ni cambiar los demás campos
if J and len(sys.argv) < 3 or sys.argv[1:2] == ["0"]:
    d0 = dict(J[0]["d"])
    d0["assist"] = {k: v for k, v in d0["assist"].items() if k != "mio"}
    d = ac.normalize_design(d0)
    base, basb = eq.elec(d, d0), bm.elec(d, d0)
    inf, nan = float("inf"), float("nan")
    for v in (None, 0, 1, True, "x", [], {}, {"b": None}, {"b": "no"}, {"b": [3, 2200]}, {"b": [3, 2200, nan, 1, 1, 1]}, {"b": [3, 2200, inf, 1, 1, 1]}, {"b": [3, -2200, 100, 1, 1, 1]}, {"b": [True] * 6}, {"m": ["1", 2, 3]}, {"m": [1e9, 1, 1]},
              {"p": [None]}, {"e": [1]}, {"s": "9g"}, {"s": ["9g", "x"]}, {"s": [{}, None]}, {"edf": [64, 1, 1, 1]}, {"otro": 1}):
        raw = dict(d0, assist=dict(d0["assist"], mio=v))
        for f, b in ((eq.elec, base), (bm.elec, basb)):
            try:
                ok(f(d, raw) == b, f"mio = {v!r} cambia la cuenta")
            except Exception as e:                              # noqa: BLE001
                ok(False, f"mio = {v!r}: {type(e).__name__} {e}")
    for raw in (None, {}, {"assist": None}, {"assist": "x"}, {"assist": []}, {"assist": {"mio": 1}}):
        ok(mio_de(raw) == (1 if raw and isinstance(raw.get("assist"), dict) and raw["assist"].get("mio") else None), f"mio_de({raw!r})")
    ok(con_mio(lambda d, raw=None: {"a": 1})(None) == {"a": 1}, "sin nada")
    ok("motor" not in PROPIO, "PROPIO")
print(f"FALLOS: {bad} de {n}" if bad else f"BIEN: {n} comprobaciones")
sys.exit(1 if bad else 0)
