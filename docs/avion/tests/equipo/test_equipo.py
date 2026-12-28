"""El equipo a la vista: la cuenta de la página (equipo_servos.js, equipo.js, equilibrio.js) y la del servidor (aircraft_servos.py, aircraft_equilibrio.py) dicen lo mismo,
y la batería y los servos no se enciman.
    .venv/bin/python docs/avion/tests/equipo/test_equipo.py                      los 37 a tres tamaños, impresos: de fábrica, con los servos corridos y con equipo propio (2 minutos)
    … test_equipo.py foam [planos.json]                                         lo mismo en foamboard, con lo que pesan sus planos (sin archivo los calcula: unos 8 min)
    … test_equipo.py radio planos.json [tipo,tipo…]                             con los servos ya puestos en «Servos y mandos» (la batería va donde no estén)
    … test_equipo.py mano [tipo,tipo…]                                          con los servos movidos a mano en «Servos y mandos», impresos
    … test_equipo.py azar [cuántos] [semilla]                                   diseños cambiados al azar, impresos y en foamboard (300: tres minutos)
"""
import copy
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from mech3d import aircraft as ac, aircraft_equilibrio as eq, aircraft_servos as sv, foamboard as fb  # noqa: E402

bad = n = 0
TOPE = {}


def chk(c, msg):
    global bad, n
    n += 1
    if not c:
        bad += 1
        k = msg.split(":")[1] if ":" in msg else msg
        TOPE[k] = TOPE.get(k, 0) + 1
        if TOPE[k] <= 12:
            print("MAL ", msg, flush=True)
    return c


def node(f, *a, data=None):
    r = subprocess.run(["node", os.path.join(HERE, f), *a], input=data, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    return json.loads(r.stdout)


def fabrica():
    return [(o["id"], z, o["d"]) for z in ("min", "def", "max") for o in node("disenos.mjs", ROOT, z)]


KITS = (("MG90 y 3S 2200", {"s": ["mg90", 15.4], "b": [3, 2200, 191, 34, 23, 118]}), ("servos de 40 g y 4S 3300", {"s": ["mg90", 42], "b": [4, 3300, 376, 43, 34, 135]}), ("2S 450", {"b": [2, 450, 31, 31, 14, 57], "s": ["5g", 7.5]}))


def casos(L, kind, extra=None):
    """[(nombre, caso)…]: de fábrica, servos corridos, a medio camino del ala, y con equipo propio"""
    out = []
    for i, z, d in L:
        e = (extra or {}).get(f"{i}|{z}")
        if extra is not None and not e:
            continue
        base = dict(kind=kind, **({"items": [[q["m"], q["x"], q["k"]] for q in e["items"]], "wall": e["wall"]} if e else {}))
        out.append((f"{i} {z}", dict(base, d=d)))
        for nm, k in KITS if z == "def" else ():
            q = copy.deepcopy(d)
            q["assist"] = dict(q["assist"], mio=k)
            out.append((f"{i} {z} con {nm}", dict(base, d=q)))
        if d.get("type") != "flying_wing":
            for nm, f in (("servos delante", -0.4), ("servos detrás", 1.2)):
                q = copy.deepcopy(d)
                q["balanceLab"] = {"servos": {"x": round(q["wing"]["x"] + f * q["wing"]["root_chord"], 1)}}
                q["balanceLab"]["de"] = sv.firma(q, kind)
                out.append((f"{i} {z} {nm}", dict(base, d=q)))
    return out


def compara(C, verbo=""):
    J = node("cuentas.mjs", ROOT, data=json.dumps([c for _, c in C]))
    r = {"choca": 0, "plomo": [], "ms": [], "sv": 0, "err": 0, "sin": []}
    for (who, c), j in zip(C, J):
        kind = c["kind"]
        if "err" in j:
            r["err"] += 1
            chk(False, f"{who}: la página falla: {j['err'][:300]}")
            continue
        d = ac.normalize_design(c["d"])
        if WHAT == "azar" and any(abs(float(c["d"][k][m]) - float(d[k][m])) > 0.06 for k in ("wing", "htail", "vtail", "fuselage") if d.get(k, {}).get("on", True) and c["d"].get("type") != "flying_wing" for m in ("root_chord", "tip_chord", "sweep", "x", "length", "width", "height") if m in d[k] and m in c["d"][k] and isinstance(c["d"][k][m], (int, float))):
            r["fuera"] = r.get("fuera", 0) + 1                   # medidas que el servidor no admite y recorta: no hay nada que comparar
            continue
        try:
            p = eq.equilibrio(d, c["d"], [tuple(q) for q in j["items"]], kind, dict(fb.foam_params(c["d"]), thickness=c["wall"]) if kind == "foamboard" else None)
        except Exception as e:
            chk(False, f"{who}: el servidor falla: {e!r}")
            continue
        # justo en el borde de pedir plomo, una décima de milímetro entre las dos cuentas pasa de «nada» a «6 g»: se cuenta aparte
        if WHAT == "azar" and bool(p["ballast"] or p["aft"]) != bool(j["ballast"] or j["aft"]) and min(abs(j["cg_got"] - (j["cg"] + j["cg_max"]) / 2), abs(j["cg_got"] - j["cg_min"])) < 0.1 and abs(p["cg_got"] - j["cg_got"]) < 0.1:
            r["borde"] = r.get("borde", 0) + 1
            continue
        for k in ("x", "bmin", "bmax", "ballast", "aft", "cg_got", "mass_g"):
            chk(abs(p[k] - j[k]) < 0.6, f"{who}: {k} {p[k]:.1f} en el servidor y {j[k]:.1f} en la página")
        if chk((p.get("sv") is None) == (j["sv"] is None), f"{who}: servos sueltos: {p.get('sv')} y {j['sv']}") and j["sv"]:
            chk(abs(p["sv"] - j["sv"]["x"]) < 0.6, f"{who}: servos a {p['sv']:.1f} en el servidor y {j['sv']['x']:.1f} en la página")
        chk(eq.decir(p) == j["text"], f"{who}: frases distintas\n       {eq.decir(p)}\n       {j['text']}")
        r["ms"].append(j["ms"])
        r["plomo"].append((who, round(j["ballast"] or -j["aft"])))
        for a, b in j["puestos"]:
            toca = a < j["x"] + j["len"] / 2 - 0.6 and b > j["x"] - j["len"] / 2 + 0.6
            r["choca"] += toca
            if toca:
                r["sin"].append(who)
        if j["sv"]:
            s, h = j["sv"], j["len"] / 2
            toca = s["x"] - s["a"] < j["x"] + h - 0.6 and s["x"] + s["b"] > j["x"] - h + 0.6
            toca = toca and j["cabe"]                            # (si no cabe, ya se dice: «La batería propuesta no cabe dentro»)
            r["choca"] += toca
            if toca:
                r["sin"].append(who)
            o = j["otra"]
            chk(not o or not (s["x"] - s["a"] < o["x"] + o["len"] / 2 - 0.6 and s["x"] + s["b"] > o["x"] - o["len"] / 2 + 0.6), f"{who}: la otra batería cae encima de los servos")
        if c["d"].get("type") != "flying_wing" and not c["d"].get("radio"):
            dos = c["d"].get("assist", {}).get("type") in ("jet_edf", "jet_twin_tail") and j["lay"] == "edf"
            w = c["d"]
            hay = (j["nServo"] or 0) if ac.is_v3(d) else 2 * bool(w["wing"]["ailerons"]["on"]) + bool(w["htail"]["on"] and w["htail"]["elevator"]["on"]) + bool(w["vtail"]["on"] and w["vtail"]["rudder"]["on"])      # (en los clásicos la cuenta de pesos previstos pone siempre 4)
            chk(len(j["S"]) - hay in ((0, 1) if dos else (0,)), f"{who}: {len(j['S'])} servos dibujados y {hay} mandos")
        if not c["d"].get("balanceLab"):
            chk(j["equipo"]["lvl"] == "ok" or not j["cabe"], f"{who}: recién abierto dice «{j['equipo']['lvl']}»")
            chk(any(a - 0.6 <= j["x"] <= b + 0.6 for a, b in j["tramos"]) or not j["cabe"], f"{who}: el sitio bueno no está en su carril")
    print(f"{verbo}{len(C)} casos: {r['choca']} con la batería encima de los servos {r['sin'][:8]}, {sum(1 for _, g in r['plomo'] if g)} con plomo; {r.get('fuera', 0)} con medidas que el servidor recorta, {r.get('borde', 0)} en el borde justo; página {sorted(r['ms'])[len(r['ms']) // 2]:.1f} ms (peor {max(r['ms']):.1f})", flush=True)
    return r


WHAT = sys.argv[1] if len(sys.argv) > 1 else "impreso"
if __name__ == "__main__":
    if WHAT == "impreso":
        L = fabrica()
        for z in ("min", "def", "max"):
            compara(casos([q for q in L if q[1] == z], "print3d"), z + ": ")
    elif WHAT == "foam":
        L = fabrica()
        if len(sys.argv) > 2:
            with open(sys.argv[2], encoding="utf-8") as f:
                F = {k: v for k, v in json.load(f).items() if v.get("items")}
        else:
            F = {}
            for i, z, d in L:
                pl = fb.plans(dict(d, foam={"wing_method": "auto"}, build={"method": "foamboard"}))
                F[f"{i}|{z}"] = {"items": json.loads(json.dumps(pl["summary"]["mass_items"])), "wall": pl["foam"]["thickness"], "balance": pl["summary"]["balance"]}
        for z in ("min", "def", "max"):
            compara(casos([q for q in L if q[1] == z], "foamboard", F), z + ": ")
    elif WHAT == "radio":
        from mech3d import radio_links as rl
        with open(sys.argv[2], encoding="utf-8") as f:
            F = {k: v for k, v in json.load(f).items() if v.get("items")}
        C, only = [], sys.argv[3].split(",") if len(sys.argv) > 3 else None
        for i, z, d in fabrica():
            if z == "def" and (not only or i in only):
                for kind in ("print3d", "foamboard"):
                    q = dict(copy.deepcopy(d), radio=rl.auto_response(d, kind)["radio"])
                    e = F[f"{i}|{z}"]
                    fo, res = kind == "foamboard", rl.check_response(q, kind)
                    C.append((f"{i} {kind} con Servos puestos", dict(d=q, kind=kind, res=json.loads(json.dumps({"masses": res["masses"], "servos": res["servos"]}, default=float)), **({"items": [[x["m"], x["x"], x["k"]] for x in e["items"]], "wall": e["wall"]} if fo else {}))))
        compara(C, "con «Servos» puestos, ")
    elif WHAT == "mano":                                          # con los servos tocados a mano (sin la marca «auto»): los dos los pesan igual y los cuentan donde están
        from mech3d import radio_links as rl
        C, only = [], sys.argv[2].split(",") if len(sys.argv) > 2 else None
        for i, z, d in fabrica():
            if z == "def" and (not only or i in only):
                q = dict(copy.deepcopy(d), radio=rl.auto_response(d, "print3d")["radio"])
                q["radio"].pop("auto", None)
                res = rl.check_response(q, "print3d")
                C.append((f"{i} con los servos a mano", dict(d=q, kind="print3d", res=json.loads(json.dumps({"masses": res["masses"], "servos": res["servos"]}, default=float)))))
        compara(C, "con los servos a mano, ")
    elif WHAT == "azar":
        N, sem = int(sys.argv[2]) if len(sys.argv) > 2 else 300, sys.argv[3] if len(sys.argv) > 3 else "7"
        L = [(o["id"], str(i), o["d"]) for i, o in enumerate(node("azar.mjs", ROOT, str(N), sem))]
        rnd = random.Random(int(sem))
        C = [c for c in casos(L, "print3d") if "servos" not in c[0] or rnd.random() < 0.4]
        C += [(w + " foamboard", dict(c, wall=5)) for w, c in casos(L, "foamboard") if rnd.random() < 0.3]      # (con los pesos de la estimación: aquí sólo importa que las dos cuentas digan lo mismo)
        compara(C, "al azar, ")
    print(f"{n} comprobaciones, {bad} fallos")
    sys.exit(bool(bad))
