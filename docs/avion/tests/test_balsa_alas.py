"""BALSA: las alas nuevas (encargo A de docs/avion/specs/balsa_todos.md): peine largo, media, flecha, delta, elíptica, tramos, pasante, volantes, parasol y triplano.
    docs/avion/tests/heavy.sh .venv/bin/python -B docs/avion/tests/test_balsa_alas.py [tipo…] [--rapido] [--solo] [--j 4] [--b '{"units":"in"}'] [--tam min,def,max]
Cada avión pasa el repaso común (balsa_repaso.py). Con --solo, el resto del avión es de mentira (balsa_maniqui.py); sin él, sólo lo es el hueco que todavía no tenga quien lo haga.
Además: que con varias veces su peso digan que no (la cuenta rompe), y las cuentas de unión hechas a mano (tubo, alambres, giro)."""
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, HERE]
import balsa_repaso as br  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_calc as bc, balsa_kit  # noqa: E402

TYPES = ("aero3d", "pylon", "profile3d", "warbird", "golden_racer", "gull", "warbird_gull", "easy_pusher", "sailplane_v", "sailplane_t", "survey", "twin_boom", "twin", "cargo", "airliner", "jet_edf", "delta_edf",
         "jet_twin_tail", "delta_prop", "fw_zagi", "fw_glider", "canard", "tandem", "parasol", "triplane", "floatplane", "seaplane", "amphibian")
NO = {("sailplane_v", "min"): 140, ("sailplane_t", "min"): 145, ("easy_pusher", "min"): 95}      # así de pequeños no salen: el ala no deja 7 mm de alma (balsa_todos.md §2.4)
KINDS = ("body", "power", "gear", "tail", "link")


def fits(raw):
    """Huecos que nadie sabe llenar todavía en este avión: van de mentira."""
    d = ac.normalize_design(raw)
    SS, F = ac.surfaces(d), ac.make_fus(d)
    for n in range(1 << len(KINDS)):
        man = [k for i, k in enumerate(KINDS) if n >> i & 1]
        old = list(balsa_kit.FAMS)
        balsa_kit.FAMS[:] = [{"id": "maniqui", "de": k, "on": True, "mod": None, "da": list(br.balsa_maniqui.ALL), "if": {}} for k in man] + [f for f in old if f["de"] not in man]
        ok = balsa_kit.plan(d, SS, F)[0]
        balsa_kit.FAMS[:] = old
        if ok:
            return tuple(man)
    return KINDS


def one(a):
    t, z, opt, rap, solo = a
    for f in balsa_kit.FAMS:
        f["on"] = True
    raw = br.design(t, z, **opt)
    if solo and t in ("canard", "tandem"):                      # (la otra ala es del encargo C)
        raw["wing2"] = dict(raw["wing2"], on=False)
    fw = ac.normalize_design(raw).get("type") == "flying_wing"
    man = () if fw else (*KINDS, "control") if solo else fits(raw)
    if t in ("parasol", "triplane"):
        man = tuple(k for k in man if k != "link")
    try:
        bad, st = br.repaso(raw, man, rap)
    except Exception as e:                                      # noqa: BLE001 (se cuenta como fallo y se sigue con los demás)
        import traceback
        return t, z, man, [f"revienta: {type(e).__name__}: {e} · {traceback.format_exc().splitlines()[-3].strip()}"], {}
    if "body" in man:
        bad = [q for q in bad if not re.search(r"side(_splice_\d+)?[LR]? con|con side(_splice_\d+)?[LR]?|former_\d", q)]
    bad = [q for q in bad if not re.search(r"choque: ail_spar con ail_top: \(\d+, \[[\d.]+, [\d.]+, 0\.[12]\]", q)      # 0,2 mm: el listón se lija a ras, lo dice el paso
           and "cabane_plate.tab_1+cabane.plate: queda floja" not in q]                   # (dos capas y la placa girada: la ranura lleva sitio de más a propósito)
    return t, z, man, bad, st


def hand():
    """Las cuentas de las uniones, contra números hechos a mano."""
    from mech3d import balsa_ala_tramos as tr, balsa_ala_tubo as tu
    ok = []
    for f in balsa_kit.FAMS:
        f["on"] = True
    M, (D, d) = 10000.0, (10, 8)
    ok.append(("tubo 10 × 8 con 10 N·m", abs(bc.round_bend(M, D, d) - M / (math.pi * (10 ** 4 - 8 ** 4) / 320) / 400) < 1e-9))
    raw = br.design("jet_edf")
    dd = ac.normalize_design(raw)
    SS, F, b = ac.surfaces(dd), ac.make_fus(dd), balsa.balsa_params(raw)
    z = tu.size(dd, SS["wing"], F, b, 8)
    F_ = z["M0"] / (z["arm"] - (z["two"] - 1) * tu.TWO / 2)
    ok.append(("jet_edf: apoyo del tubo = F/(D·t)", abs(z["use"]["apoyo"] - F_ / (z["rod_d"] * 3) / bc.LIM[z["rib_mat"]]["crush"]) < 1e-6))
    x, th = z["rod_x"][0], math.radians(z["theta"])
    P = z["panel"]
    ok.append(("el tubo pasa detrás del alma en todo su recorrido", all((x - float(P.x_spar(s))) * math.cos(th) > z["rod_d"] / 2 + 4.5 for s in (z["sa"], z["reach"]))))
    dd = ac.normalize_design(br.design("gull"))
    SS, F = ac.surfaces(dd), ac.make_fus(dd)
    z = tr.size(dd, SS["wing"], F, b, 6)
    j = z["joints"][0]
    M = bc.moment_at(SS["wing"], SS["wing"].breaks[0], z["Mr"])
    ok.append(("gull: alambres del quiebro", abs(j["use"]["alambres"] - M / (j["n"] * math.pi * j["d"] ** 3 / 32) / 1500) < 1e-6))
    ok.append(("gull: el ángulo del alambre es el del ala", abs(j["ang"] + 14.0) < 0.1))
    for t, k in (("jet_edf", 3.5), ("gull", 3.5), ("warbird", 8), ("delta_prop", 12), ("survey", 3.5), ("parasol", 3.5), ("fw_zagi", 3.5), ("pylon", 3.5)):      # con mucho más peso, no
        raw = br.design(t)
        raw["mass"] = dict(raw["mass"], target_g=k * ac.normalize_design(raw)["mass"]["target_g"])
        undo = br.balsa_maniqui.put(KINDS) if t not in ("fw_zagi", "parasol") else br.balsa_maniqui.put(("body", "power", "gear", "tail")) if t == "parasol" else None
        s = balsa.support(dict(raw, assist=dict(raw.get("assist") or {})))
        undo and undo()
        ok.append((f"{t} con {k:g} veces su peso: no sale ({s['why'][0]['msg'] if s['why'] else ''})", not s["ok"] and s["why"][0]["code"] in ("web", "spar", "rod", "joint", "cabane", "span")))      # (por fuerza, no por la forma)
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    arg = lambda k, v=None: a[a.index(k) + 1] if k in a else v
    for f in balsa_kit.FAMS:
        f["on"] = True
    opt, t0, fail = json.loads(arg("--b", "{}")), time.time(), 0
    want = [t for t in a if t in TYPES] or TYPES
    if want == TYPES:
        for q, ok in hand():
            fail += not ok
            print("bien" if ok else "MAL ", q)
    todo = [(t, z, opt, "--rapido" in a, "--solo" in a) for t in want for z in arg("--tam", "min,def,max").split(",")]
    with ProcessPoolExecutor(int(arg("--j", "4"))) as ex:
        for t, z, man, bad, st in ex.map(one, todo):
            if (t, z) in NO:
                bad = [] if any("no sale" in q for q in bad) else [f"tenía que decir que no (desde {NO[t, z]} cm)"]
                print("bien" if not bad else "MAL ", f"{t}:{z} no sale, como dicen las cuentas", flush=True)
                fail += bool(bad)
                continue
            use = st.get("use") or {}
            w = max(use, key=use.get) if use else ""
            fail += bool(bad)
            print("MAL " if bad else "bien", f"{t}:{z}", {k: st.get(k) for k in ("piezas", "planchas", "plano", "peso", "meta", "plomo", "s")}, f"{w} {use.get(w)}", " ".join(st.get("familias", [])) if not man else f"de mentira: {','.join(man)}", flush=True)
            for q in bad[:8]:
                print("     ✗", q[:260], flush=True)
    print(f"{'TODO BIEN' if not fail else str(fail) + ' MAL'} ({time.time() - t0:.0f} s)")
    sys.exit(bool(fail))
