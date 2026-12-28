"""2 de 3 · Los planos de verdad de foamboard y de balsa a cada tamaño (lo que pesan y dónde).
    python gen_planos.py foam|balsa|contraste|vfoam|vbalsa <parte> <de> [segundos]      (v…: los aviones cambiados, gen_variantes.mjs)
→ build/tengo/foam_<parte>.json, balsa_<parte>.json. Sigue donde lo dejó; sale con 3 si se le acaba el tiempo."""
import glob
import json
import math
import os
import sys
import time

H = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("RAIZ") or os.path.abspath(os.path.join(H, "../../../.."))
OUT = os.environ.get("TENGO_OUT") or os.path.join(ROOT, "build", "tengo")
sys.path.insert(0, ROOT)
GB, GF = (0.08, 0.16, 0.3, 0.5, 0.8, 1.4), (0.05, 0.13, 0.3)         # la misma rejilla que lib.mjs


def juntos(pre):
    o = {}
    for f in sorted(glob.glob(os.path.join(OUT, pre + "_*.json"))):
        o.update(json.load(open(f, encoding="utf-8")))
    return o


def foam(d):
    from mech3d import foamboard as fb
    p = fb.plans(dict(d, foam={"wing_method": "auto"}, build={"method": "foamboard"}))
    return {"items": [{"k": q.get("k"), "m": round(q["m"], 2), "x": round(q["x"], 1)} for q in p["summary"]["mass_items"]], "wall": p["foam"]["thickness"]}


def balsa_mass(d, mio=None):
    """El peso y el equilibrio de balsa sin colocar las piezas en las planchas (es lo lento y aquí no hace falta)."""
    from mech3d import balsa, balsa_sheets as sh, foamboard as fb
    raw = dict(d, build={"method": "balsa"}, assist=dict(d.get("assist") or {}, **({"mio": mio} if mio else {})))
    sup, dn, b, SS, F, z = balsa._check(balsa._plain(raw))
    if not sup["ok"]:
        return {"err": sup["why"][0]["code"]}
    raw0 = balsa._plain(raw)
    ctx = dict(fb._ctx(), raw=raw0, acro=balsa._acro(raw), size=z)
    was = sh.fit_parts, sh.layout
    sh.fit_parts, sh.layout = (lambda *a, **k: None), (lambda *a, **k: [])
    try:
        w = balsa.build(dn, b, SS, F, ctx)[2]
        for _ in range(3):                                      # (familias) si pesa más de lo previsto se calcula otra vez con lo que pesa, como balsa.full
            kit = (z or {}).get("kit")
            if kit is None or kit.classic or w["mass_total_g"] <= 1.05 * dn["mass"]["target_g"]:
                break
            sup, dn, b, SS, F, z = balsa._check(raw0, math.ceil(w["mass_total_g"] * 1.03 / 10) * 10)
            if not sup["ok"]:
                return {"err": sup["why"][0]["code"]}
            w = balsa.build(dn, b, SS, F, dict(ctx, size=z))[2]
        return w
    finally:
        sh.fit_parts, sh.layout = was


def _tope(d):
    """Hasta qué peso previsto (g) sale en balsa este avión a este tamaño: con más, el ala no aguanta."""
    from mech3d import balsa
    raw = balsa._plain(dict(d, build={"method": "balsa"}))
    b, a, g0 = balsa.balsa_params(raw), balsa._acro(raw), float(d["mass"]["target_g"])

    def ok(g):
        dn = balsa.ac.normalize_design(dict(raw, mass=dict(raw["mass"], target_g=g)))
        why, SS, F, kit = balsa._shape(dn)
        return not why and balsa._size(dn, SS, F, b, a, kit)[0] is None
    lo, hi = g0, 3 * g0
    if ok(hi):
        return round(hi)
    while hi - lo > 0.01 * g0:
        m = (lo + hi) / 2
        lo, hi = (m, hi) if ok(m) else (lo, m)
    return int(lo)


def equipo(dry, b, f, prop_g):
    w = b * dry
    mah = max(200, (w - 6) / 0.084)
    from mech3d.aircraft_equilibrio import pila
    p, m = pila(3, mah), f * dry
    return {"m": [max(1, m * 0.72 - prop_g), 100, 1000, "2212"], "e": [30, m * 0.28], "b": [3, mah, w, p["w"], p["h"], p["len"]]}


def _plomo(m):
    c = m["cg"]
    return round(c["lead_g"] * (1 if c["lead_at"] == "morro" else -1), 1) if c["lead_g"] > 0.5 else 0.0


def _R(v):
    return int(v + 0.5)                                         # Math.round


def balsa_row(d, grid=False):
    m = balsa_mass(d)
    if "err" in m:
        return m
    dry = m["structure_g"]
    o = {"dry": dry, "tope": _tope(d)}
    if grid:
        from mech3d import aircraft as ac, balsa_mass as bm
        pg = bm.elec(ac.normalize_design(d), d)["prop_g"]
        o["L"] = [[b, f, _plomo(balsa_mass(d, equipo(dry, b, f, pg)))] for b in GB for f in GF]
    return o


def _uno(d):
    m = balsa_mass(d)
    return m if "err" in m else {"tot": m["mass_total_g"], "lead": _plomo(m)}


def main(what, part, of, secs=540):
    O = os.path.join(OUT, f"{what}_{part}.json")
    if what == "contraste":                                      # los aviones que propone la cuenta, con su equipo (contraste.mjs)
        D = {q["k"]: q["d"] for q in json.load(open(os.path.join(OUT, "contraste.json"), encoding="utf-8")) if q["make"] != "print3d"}
    elif what in ("vfoam", "vbalsa"):
        D = juntos("vdis")
    else:
        D = juntos("disenos")
    var, what0, what = what.startswith("v"), what, what.lstrip("v")
    out = json.load(open(O, encoding="utf-8")) if os.path.exists(O) else {}
    if what == "balsa":
        ok = json.load(open(os.path.join(ROOT, "app/static/plane/data/balsa.json"), encoding="utf-8"))["types_ok"]
        D = {k: v for k, v in D.items() if k.split("|")[0].split("#")[0] in ok and 800 <= int(k.split("|")[1]) <= 1600}
    t0, L = time.time(), sorted(D)
    if what == "balsa":                                         # por tipos enteros: el plomo se mira en cinco tamaños de los que salen
        ids = sorted({k.split("|")[0] for k in L})
        mias = [k for k in L if ids.index(k.split("|")[0]) % of == part]
    else:
        mias = L[part::of]

    def hace(k, fn):
        if time.time() - t0 > secs:
            print("sigue:", len(out), "de", len(mias), flush=True)
            sys.exit(3)
        try:
            out[k] = fn(D[k])
        except Exception as e:                                  # noqa: BLE001
            out[k] = {"err": str(e)[:200]}
        with open(O + ".tmp", "w", encoding="utf-8") as f:
            json.dump(out, f)
        os.replace(O + ".tmp", O)
    for k in mias:
        if k not in out:
            hace(k, foam if what == "foam" or "|foamboard|" in k else balsa_row if what == "balsa" else _uno)
    if what == "balsa":
        for t in sorted({k.split("|")[0] for k in mias}):
            S = sorted((int(k.split("|")[1]) for k in mias if k.startswith(t + "|") and "dry" in out[k]))
            for s in sorted({S[_R(i * (len(S) - 1) / 4)] for i in range(5)}) if S and not var else S[:1] + S[-1:] if S else []:
                if "L" not in out[f"{t}|{s}"]:
                    hace(f"{t}|{s}", lambda d: balsa_row(d, True))
    print("fin", what0, part, len(mias), "tamaños", round(time.time() - t0), "s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]) if len(sys.argv) > 4 else 540))
