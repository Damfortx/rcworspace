"""Servos y mandos: cinemática, sentidos, límites, mezclas, avisos, piezas impresas y planos de espuma.
Uso: .venv/bin/python docs/avion/tests/test_radio.py [kin] [types] [pockets] [foam] [fix] [pieces] [api URL] [nombre de tipo…] [@min @def @max] [alas:auto]
Sin argumentos: kin types foam fix (unos minutos). `pieces` construye sólidos (lento). `api` necesita un servidor propio, p. ej. api http://127.0.0.1:8061"""
import glob
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
from mech3d import aircraft as ac  # noqa: E402
from mech3d import radio_links as R  # noqa: E402

D = os.path.join(HERE, "designs")
TYPES = [os.path.basename(f)[:-5] for f in sorted(glob.glob(os.path.join(D, "*.json")))]
ok = 0
bad = []


def chk(c, msg):
    global ok
    if c:
        ok += 1
    else:
        bad.append(msg)
        print("  FALLO:", msg, flush=True)


ALAS = None                      # «alas:auto», «alas:solid»…: técnica del ala de espuma (foam_wing.py); None = la de siempre


def design(name, size="def"):
    d = json.load(open(os.path.join(D, name + ".json"), encoding="utf-8"))["designs"][size]
    return dict(d, foam=dict(d.get("foam") or {}, wing_method=ALAS)) if ALAS else d


STATS = {"rod_err": 0.0, "reach": [], "torque": [], "links": 0}


def links_ok(tag, res):
    """Varilla de largo constante en todo el recorrido, inversa exacta y puntos sobre su circunferencia."""
    for l in res["links"]:
        L = l["_L"]
        STATS["links"] += 1
        lo, hi = L.th_lim
        e = 0.0
        for th in np.linspace(max(lo, -60) * 0.999, min(hi, 60) * 0.999, 61):
            de = L.delta(th)
            if de is None:
                chk(False, f"{tag} {l['id']}: sin solución dentro de sus límites ({th:.1f}°)")
                break
            e = max(e, abs(float(np.linalg.norm(L.H(de) - L.A(th))) - L.len))
            t2 = L.theta(de)
            chk(t2 is not None and abs(t2 - th) < 1e-4, f"{tag} {l['id']}: la inversa no vuelve ({th:.2f} → {de:.2f} → {t2})")
        STATS["rod_err"] = max(STATS["rod_err"], e)
        chk(e < 0.01, f"{tag} {l['id']}: la varilla cambia de largo {e:.4f} mm")
        chk(abs(L.delta(0.0)) < 1e-9, f"{tag} {l['id']}: el neutro no es 0")
        # el mando recorre lo pedido
        c = next(q for q in res["controls"] if q["id"] == l["control"])
        if l["reach"]:
            for t, r in ((l["th_up"], c["range"][1]), (l["th_dn"], c["range"][0])):
                if abs(r) > 1e-6:
                    chk(abs(L.delta(t) - r) < 0.01, f"{tag} {l['id']}: tope {r}° → {L.delta(t)}")
        # el JSON basta para rehacer el enlace (es lo que usa la página)
        g = json.loads(json.dumps(l["geo"]))
        q = R.link_from_json(g)
        for t in (l["th_dn"], 0.5 * l["th_up"], l["th_up"]):
            chk(abs((q.delta(t) or 0) - (L.delta(t) or 0)) < 0.01, f"{tag} {l['id']}: el JSON no da el mismo ángulo")


def te_moves(res, st):
    """Cuánto se mueve (mm, mundo) el borde de fuga de cada mando con esas palancas."""
    s = R.simulate(res, st)
    out = {}
    for c in res["controls"]:
        a, e, te = (np.array(c["hinge"]["a"]), np.array(c["hinge"]["e"]), np.array(c["te"]))
        out[c["id"]] = R.rot(te - a, e, math.radians(s["controls"][c["id"]])) + a - te
    return out, s


def directions(tag, res):
    """Sentidos mirados en el MUNDO, no en los signos internos: hacia dónde va el borde de fuga de verdad."""
    C = {c["id"]: c for c in res["controls"]}
    have = {l["control"] for l in res["links"]} | {c["id"] for c in res["controls"] if c["follows"]}
    seen = set()
    for st, lab in (({"ail": 1}, "derecha"), ({"ail": -1}, "izquierda"), ({"ele": 1}, "atrás"), ({"ele": -1}, "adelante"), ({"rud": 1}, "timón der."), ({"rud": -1}, "timón izq."),
                    ({"flap": 1}, "flaps"), ({"spoiler": 1}, "spoiler")):
        mv, s = te_moves(res, st)
        chk(not s["bound"], f"{tag} {lab}: se traba {s['bound']}")
        k, v = next(iter(st.items()))
        for i, m in mv.items():
            c = C[i]
            if i not in have:
                continue
            ty, side, dz, dy = c["type"], c["side"], float(m[2]), float(m[1])
            if k == "ail" and ty in ("aileron", "flaperon", "elevon"):
                chk(dz * v * (1 if side == "R" else -1) > 0.5, f"{tag} {lab}: {c['name']} va al revés ({dz:.1f} mm)")
                seen.add("ail")
            elif k == "ele" and ty in ("elevator", "elevon", "ruddervator"):
                can = "wing2" == c["surface"] and "canard" in c["name"]
                chk(dz * v * (-1 if can else 1) > 0.5, f"{tag} {lab}: {c['name']} va al revés ({dz:.1f} mm)")
                seen.add("ele")
            elif k == "rud" and ty in ("rudder", "ruddervator"):
                chk(dy * v > 0.5, f"{tag} {lab}: {c['name']} va al revés ({dy:.1f} mm hacia la derecha)")
                seen.add("rud")
            elif k == "flap" and ty in ("flap", "flaperon"):
                chk(dz < -0.5, f"{tag} {lab}: {c['name']} no baja ({dz:.1f})")
            elif k == "spoiler" and ty == "spoiler":
                chk(dz > 0.5, f"{tag} {lab}: {c['name']} no se abre ({dz:.1f})")
            else:
                chk(np.abs(m).max() < 1e-6, f"{tag} {lab}: {c['name']} no debería moverse")
    return seen


def mixes(tag, res):
    """Mezclas: la suma, el diferencial y el tope; fuerza de la cola en V."""
    C = {c["id"]: c for c in res["controls"]}
    T, diff = res["radio"]["travel"], res["radio"]["diff"]
    for i, c in C.items():
        if c["follows"] or not any(l["control"] == i for l in res["links"]):
            continue
        for st in ({"ail": 0.4, "ele": 0.3}, {"ele": -0.5, "rud": 0.4}, {"ail": -1, "ele": 1}, {"rud": 1, "ele": 1}, {"flap": 1, "ail": 1}):
            want = 0.0
            for k, g in c["mix"].items():
                x = g * st.get(k, 0)
                want += x * (1 - diff) if k == "ail" and x < 0 else x
            want = min(max(want, c["range"][0]), c["range"][1])
            got = R.demand(c["mix"], diff, c["range"], st)
            chk(abs(got - want) < 1e-9, f"{tag} {i}: mezcla {st}: {got} ≠ {want}")
            r = R.simulate(res, st)
            chk(abs(got) < 0.5 or r["controls"][i] * got > 0, f"{tag} {i}: mezcla {st} con signo cambiado")
        if c["type"] == "elevon":
            chk(abs(c["mix"]["ele"] - T["ele"]) < 1e-6 and abs(abs(c["mix"]["ail"]) - T["ail"]) < 1e-6, f"{tag} {i}: elevón mal mezclado")
        if c["type"] == "ruddervator":
            # palanca a la derecha → la cola tiene que empujar a la IZQUIERDA (−Y): fuerza = −δ·normal
            r = R.simulate(res, {"rud": 1})["controls"]
            F = sum(-r[j] * np.array(C[j]["n"]) for j in r if C[j]["type"] == "ruddervator")
            chk(F[1] < 0 and abs(F[2]) < 0.15 * abs(F[1]), f"{tag}: la cola en V no guiña limpio {F.round(1)}")
            r = R.simulate(res, {"ele": 1})["controls"]
            F = sum(-r[j] * np.array(C[j]["n"]) for j in r if C[j]["type"] == "ruddervator")
            chk(F[2] < 0 and abs(F[1]) < 0.05 * abs(F[2]), f"{tag}: la cola en V no cabecea limpio {F.round(1)}")


def kin():
    print("— cinemática suelta")
    # paralelogramo plano: brazo y cuerno iguales y paralelos → δ = θ exacto
    L = R.Link([0, 0, 0], [0, -1, 0], [0, 0, -10], [100, 0, 0], [0, -1, 0], [100, 0, -10])
    for t in range(-60, 61, 5):
        chk(abs(L.delta(t) - t) < 1e-6, f"paralelogramo {t} → {L.delta(t)}")
    # brazo la mitad que el cuerno: ganancia 0,5 en neutro
    L = R.Link([0, 0, 0], [0, -1, 0], [0, 0, -8], [150, 0, 0], [0, -1, 0], [150, 0, -16])
    chk(abs(L.gain0 - (L.delta(0.01) - L.delta(-0.01)) / 0.02) < 1e-4, "ganancia en neutro")
    chk(abs(L.gain0 - 0.5) < 0.01, f"ganancia 0,5 → {L.gain0}")
    # brazo más largo que el cuerno: se tiene que trabar, y donde se traba es verdad que no se puede pasar
    L = R.Link([0, 0, 0], [0, -1, 0], [0, 0, -20], [60, 0, 0], [0, -1, 0], [60, 0, -9])
    chk(-45 < L.th_lim[0] < 0 < L.th_lim[1] < 45, f"límite de traba {L.th_lim}")
    for s, t in ((-1, L.th_lim[0]), (1, L.th_lim[1])):
        chk(L.ok(t * 0.999) and not L.ok(t + s * 0.5), f"el límite {t:.2f} no es el borde")
    chk(any(L.delta(t) is None for t in (-60, -45, 45, 60)), "un enlace imposible debe devolver None")
    m = [t for t in np.arange(-90, 90, 0.25) if L.delta(t) is not None]
    chk(m[0] < L.th_lim[0] and m[-1] > L.th_lim[1], "el tope seguro queda por dentro del geométrico")
    # ejemplos publicados
    for f in ("aleron_ala", "timon_flecha"):
        j = json.load(open(os.path.join(HERE, "radio", f + ".json"), encoding="utf-8"))
        l = j["check"]["links"][0]
        q = R.link_from_json(l["geo"])
        for c in j["cases"]:
            chk(abs(q.delta(c["theta"]) - c["delta"]) < 0.01, f"{f}: δ({c['theta']})")
            chk(np.abs(q.A(c["theta"]) - c["A"]).max() < 0.01 and np.abs(q.H(c["delta"]) - c["H"]).max() < 0.01, f"{f}: puntos")
            chk(abs(np.linalg.norm(np.subtract(c["A"], c["H"])) - l["geo"]["len"]) < 0.01, f"{f}: largo de la varilla")


def run_types(names, sizes, kind):
    print(f"— {kind}: servos automáticos en {len(names)} tipos × {sizes}")
    for n in names:
        for sz in sizes:
            b = design(n, sz)
            tag = f"{n}/{sz}/{kind}"
            t = time.time()
            a = R.auto_response(b, kind)
            dt = time.time() - t
            c = a["check"]
            red = [w["text"] for w in c["warnings"] if w["level"] == "red"]
            chk(not red, f"{tag}: avisos rojos {red}")
            links_ok(tag, c)
            seen = directions(tag, c)
            chk({"ail", "ele"} <= seen, f"{tag}: faltan mandos ({seen})")
            mixes(tag, c)
            again = R.check_response(dict(b, radio=a["radio"]), kind)
            for p, q in zip(c["links"], again["links"]):
                chk(abs(p["len"] - q["len"]) < 0.011, f"{tag}: guardar y volver a abrir cambia {p['id']}: {p['len']} → {q['len']}")
            chk(not [w for w in again["warnings"] if w["level"] == "red"], f"{tag}: rojo al volver a abrir")
            json.dumps(R.strip(again))
            chs = [s["ch"] for s in c["servos"]]
            chk(len(set(chs)) == len(chs) and 3 not in chs and max(chs) <= 16, f"{tag}: canales {chs}")
            for l in c["links"]:
                STATS["reach"].append(max(abs(l["th_up"]), abs(l["th_dn"])))
                STATS["torque"].append(l["torque"]["pct"])
            ye = sum(1 for w in c["warnings"] if w["level"] == "yellow")
            print(f"  {tag:34s} {dt:5.1f} s  {len(c['servos'])} servos  varillas {min(l['len'] for l in c['links']):.0f}–{max(l['len'] for l in c['links']):.0f} mm  amarillos {ye}", flush=True)


def pockets(names, sizes):
    """El hueco que se corta en la pieza de verdad es el mismo que usa la cinemática (sin construir sólidos de alas: se intercepta justo antes)."""
    print("— huecos de servo: construcción = cinemática")
    got, orig = {}, ac._surface_pieces

    def spy(kind, sp, surf, cuts, pr, ctrl, *a, **k):
        for c in (ctrl if isinstance(ctrl, list) else [ctrl]):
            if c and c.get("servo_meta"):
                got[(kind, round(c["sa"], 3))] = c["servo_meta"]["pocket"]
        return [], None, [], "none", []
    n_, worst = 0, 0.0
    ac._surface_pieces = spy
    try:
        for n in names:
            for sz in sizes:
                a = R.auto_response(design(n, sz))
                d = ac.normalize_design(dict(design(n, sz), radio=a["radio"]))
                d0 = {k: v for k, v in d.items() if k != "radio"}
                res = R.check(d)
                pl, rs = res["_pl"], res["_rs"]
                got.clear()
                w = []
                if pl.fw:
                    from mech3d import aircraft_fw as fw
                    ac._build_surface("wing", d0, fw._airfoils(d0), None, None, w)
                else:
                    afs, F = ac._airfoils(d0), ac.make_fus(d0)
                    S = ac.surfaces(d0, afs)
                    for k in S:
                        if pl.v3:
                            ac._build_surface_v3(k, d0, afs, F, S, w)
                        else:
                            ac._build_surface(k, d0, afs, F, S.get({"htail": "vtail", "vtail": "htail"}.get(k)), w)
                for s in d["radio"]["servos"]:
                    if s["mount"] == "fuselage" or s["side"] == "L":
                        continue
                    c = pl.ctls[next(l["control"] for l in d["radio"]["links"] if l["servo"] == s["id"])]
                    g = got.get((c.kind, round(c.c["sa"], 3)))
                    chk(g is not None, f"{n}/{sz} {s['id']}: la pieza no lleva su hueco")
                    if g is not None:
                        e = float(np.abs(np.subtract(g, rs.pose[s["id"]].meta["pocket"])).max())
                        worst, n_ = max(worst, e), n_ + 1
                        chk(e < 0.05, f"{n}/{sz} {s['id']}: el hueco cortado y el calculado difieren {e:.2f} mm")
    finally:
        ac._surface_pieces = orig
    print(f"  {n_} huecos, peor diferencia {worst:.4f} mm")


def fixes():
    print("— avisos y su arreglo")
    b = design("trainer")
    a = R.auto_response(b)["radio"]

    def codes(r):
        c = R.check_response(dict(b, radio=r))
        return c, {w["code"]: w for w in c["warnings"]}

    def try_fix(name, code, edit):
        r = json.loads(json.dumps(a))
        edit(r)
        c, w = codes(r)
        chk(code in w, f"arreglo «{name}»: no sale el aviso {code} (salen {list(w)})")
        if code not in w:
            return
        f = w[code]["fix"]
        chk(f is not None, f"arreglo «{name}»: sin botón")
        if not f:
            return
        r2 = R.auto_response(dict(b, radio=r))["radio"] if f.get("auto") else R.apply_fix(r, f)
        c2, w2 = codes(r2)
        for _ in range(4):                                       # como el usuario: pulsa «Arreglar» en cada aviso igual
            if code in w2 and w2[code]["fix"] and not w2[code]["fix"].get("auto"):
                r2 = R.apply_fix(r2, w2[code]["fix"])
                c2, w2 = codes(r2)
        chk(code not in w2 or w2[code]["level"] == "yellow" and w[code]["level"] == "red", f"arreglo «{name}»: después de arreglar sigue {code}: {w2.get(code, {}).get('text')}")
        chk(not [q for q in c2["warnings"] if q["level"] == "red"] or code == "reversed", f"arreglo «{name}»: queda en rojo")
    S = lambda r, i: next(s for s in r["servos"] if s["id"] == i)
    K = lambda r, i: next(s for s in r["links"] if s["id"] == i)
    try_fix("al revés", "reversed", lambda r: S(r, "ail_R").update(reverse=not S(r, "ail_R")["reverse"]))
    c, _ = codes({**json.loads(json.dumps(a)), "servos": [dict(s, reverse=not s["reverse"]) if s["id"] == "ele" else s for s in a["servos"]]})
    m, _ = te_moves(c, {"ele": 1})
    chk(m["htail.elevator.R"][2] < -0.5, "con el canal invertido el elevador se tiene que ver moverse mal")
    try_fix("se traba", "bind", lambda r: (S(r, "ail_R")["arm"].update(len=6), K(r, "l_ail_R")["horn"].update(h=40)))
    try_fix("cuerno corto", "short_horn", lambda r: K(r, "l_ele")["horn"].update(h=5))
    try_fix("fuera del fuselaje", "servo_hits", lambda r: S(r, "ele")["pos"].update(y=60))
    try_fix("la varilla atraviesa algo", "rod_hits", lambda r: S(r, "rud")["pos"].update(z=-20.0, x=100.0))
    try_fix("mismo canal", "same_channel", lambda r: S(r, "rud").update(ch=2))
    try_fix("canal del gas", "same_channel", lambda r: S(r, "rud").update(ch=3))
    try_fix("canal 20", "no_channel", lambda r: S(r, "rud").update(ch=20))
    try_fix("sin servo", "no_servo", lambda r: (r["servos"].remove(S(r, "rud")), r["links"].remove(K(r, "l_rud"))))
    # fuerza: jet rápido con un servo de juguete
    b = design("jet_twin_tail")
    a = R.auto_response(b)["radio"]
    try_fix("poca fuerza", "torque", lambda r: S(r, "ail_R").update(type="5g") or S(r, "ail_L").update(type="5g"))
    b = design("profile3d")
    a = R.auto_response(b)["radio"]
    try_fix("varilla larga", "long_rod", lambda r: K(r, "l_ele")["rod"].update(kind="wire", d=1.5))
    # sin radio no cambia nada; bloques raros no rompen
    b = design("trainer")
    n0 = ac.normalize_design(b)
    for junk in (None, [], 5, "x", {"on": False}, {"on": False, "servos": [{"id": "a"}]}):
        chk(ac.normalize_design(dict(b, radio=junk)) == n0, f"radio = {junk!r} cambia el diseño")
    for junk in ({}, {"servos": 3, "links": "x"}, {"servos": [None, 4, {}], "links": [{}, {"servo": "nadie"}]},
                 {"servos": [{"id": "../x", "type": "?", "mount": "luna", "at": "nan", "pos": {"x": "a"}, "ch": -4, "arm": 7, "reverse": "si"}],
                  "links": [{"servo": "..x", "control": "wing.nada.R", "rod": [], "horn": {"h": 1e9, "at": -4}}]},
                 {"servos": [{"id": "s", "mount": "fuselage", "pos": {"x": 1e9, "y": 0, "z": 0}}], "links": [{"servo": "s", "control": "htail.elevator.R"}]}):
        try:
            c = R.check_response(dict(b, radio=junk))
            json.dumps(R.strip(c))
            chk(any(w["code"] == "no_servo" for w in c["warnings"]), "bloque vacío: tiene que decir que faltan servos")
        except Exception as e:
            chk(False, f"bloque raro {junk}: {type(e).__name__}: {e}")


def vol(s):
    return sum(q.volume for q in s.solids())


def pieces(names):
    """Sólidos de verdad: válidos, de una pieza, dentro de la cama, sin solaparse, y el cuerno toca su mando."""
    from mech3d import radio_build as B
    for n in names:
        t = time.time()
        b = design(n)
        a = R.auto_response(b)
        d = ac.normalize_design(dict(b, radio=a["radio"]))
        res = B.plan(d)
        P = [p for _, c in ac._components(d) for p in c["pieces"]]
        P0 = {p["id"]: p for _, c in ac._components({k: v for k, v in d.items() if k != "radio"}) for p in c["pieces"]}
        new = [p for p in P if p["group"] == "radio"]
        chk(len([p for p in new if p["id"].startswith("horn_")]) == len(res["links"]), f"{n}: faltan cuernos")
        chk(len({p["id"] for p in P}) == len(P), f"{n}: ids repetidos")
        cut = 0
        res["follow_wire"] = any((c.get("follows") or {}).get("wire") for c in res["controls"])      # (el macizo alrededor de la pata del alambre en U puede pesar más que lo rebajado)
        for p in P:
            s = p["shape"]
            chk(s.is_valid and len(s.solids()) == 1, f"{n} {p['id']}: válido {s.is_valid}, {len(s.solids())} sólidos")
            if p["group"] == "radio":
                q = ac._prepare(dict(p))
                _, size, fits = ac._orient(q["verts"], p["bases"], d["print"]["bed"], True)
                chk(fits, f"{n} {p['id']}: no cabe ({size})")
            elif p["id"] in P0:
                dv = P0[p["id"]]["shape"].volume - s.volume
                cut += dv > 0.5
                chk(dv > -1 or d["fuselage"].get("kind") == "profile" or (dv > -300 and p["id"].startswith("elevator") and res["follow_wire"]), f"{n} {p['id']}: ganó {-dv:.1f} mm³")
        worst = 0.0
        for p in new:
            for q in P:
                if q is p or (q["group"] == "radio" and q["id"] < p["id"]) or not ac._bb_overlap(p["shape"], q["shape"], 0.0):
                    continue
                x = p["shape"] & q["shape"]
                v = vol(x) if x is not None else 0.0
                worst = max(worst, v)
                chk(v <= 1.0, f"{n}: {p['id']} se mete {v:.1f} mm³ en {q['id']}")
        C = {c["id"]: c for c in res["controls"]}
        for p in new:
            if not p["id"].startswith("horn_"):
                continue
            ms = [q for q in P if q["id"] in C[p["control"]]["pieces"]]
            dist = min(float(p["shape"].distance_to(q["shape"])) for q in ms)
            chk(dist < 0.35, f"{n} {p['id']}: queda a {dist:.2f} mm de su mando")
            l = next(l for l in res["links"] if l["control"] == p["control"])
            # el agujero está donde dice el enlace: un punto en el centro del agujero queda FUERA del sólido y a un radio de su pared
            from mech3d import aircraft_ctx as cx
            chk(not cx._inside(p["shape"], [l["_L"].H0])[0], f"{n} {p['id']}: no hay agujero en el sitio de la varilla")
        # la varilla no toca ninguna pieza en neutro ni en los topes (salvo su cuerno)
        for l in res["links"]:
            L = l["_L"]
            for th in (l["th_dn"], 0.0, l["th_up"]):
                A, H = L.A(th), L.H(L.delta(th))
                u = (H - A) / np.linalg.norm(H - A)
                rod = ac._cyl(A + u * 1.0, H - u * 3.5, l["rod"]["d"] / 2)
                for q in P:
                    if q["id"].startswith("horn_") or q["id"] in C[l["control"]]["pieces"] or not ac._bb_overlap(rod, q["shape"], 0.0):
                        continue
                    x = rod & q["shape"]
                    v = vol(x) if x is not None else 0.0
                    chk(v < 0.5, f"{n}: la varilla de {l['control']} (θ={th:.0f}°) atraviesa {q['id']} ({v:.1f} mm³)")
        # las cajas de los servos caben en sus huecos
        for s in res["servos"]:
            q, T = res["_rs"].pose[s["id"]], R.servo_type(s["type"])
            body = B._hex(q.o, q.u, q.v, q.w, (-T["L"] / 2, T["L"] / 2), (-T["W"] / 2, T["W"] / 2), (0.05, T["H"]))
            for p in P:
                if ac._bb_overlap(body, p["shape"], 0.0):
                    x = body & p["shape"]
                    v = vol(x) if x is not None else 0.0
                    chk(v < 2.0, f"{n}: el servo {s['id']} choca con {p['id']} ({v:.1f} mm³)")
        print(f"  {n:14s} {time.time() - t:5.0f} s  {len(new)} piezas nuevas, {cut} con ranura, peor solape {worst:.2f} mm³", flush=True)


def foam_plans(names):
    from mech3d import foamboard as fb
    print("— planos de espuma con servos")
    for n in names:
        b = dict(design(n), build={"method": "foamboard"})
        a = R.auto_response(b, "foamboard")
        p0 = fb.plans(dict(b, radio={"on": False}))              # (sin decir nada, el avión ya lleva los suyos)
        got, slot = [], fb.WingCtx.servo_slot                      # el hueco que dibujan los planos es el que usa la cinemática
        fb._cache.clear()

        def spy(wc, c, tr, method):
            r = slot(wc, c, tr, method)
            if isinstance(r, dict):
                got.append((r["yc"] if r.get("pose") == "flat" else 0.5 * (r["ya"] + r["yb"]), 0.5 * (r["xf"] + r["xb"])))      # (acostado: el centro del cuerpo, que el corte sigue hasta el brazo)
            return r
        e = dict(b, radio=a["radio"])
        d1, fo = fb.design_and_foam(e)
        res = R.check(dict(ac.normalize_design(e), _foam=fo), "foamboard")        # (antes de espiar: también pasa por servo_slot)
        fb.WingCtx.servo_slot = spy
        try:
            p1 = fb.plans(e)
        finally:
            fb.WingCtx.servo_slot = slot
        for s in res["servos"]:
            m = res["_rs"].pose[s["id"]].meta if s["mount"] == "wing" and s["ok"] else None
            if m:
                xm = 0.5 * (m["slot"]["xf"] + m["slot"]["xb"]) if m.get("slot") else m["xm"]      # (desde el borde de ataque de la espuma, que en un ala elíptica va recto por tramos)
                q = min((max(abs(y - m["y"]), abs(x - xm)) for y, x in got), default=1e9)
                STATS["foam_hole"] = max(STATS.get("foam_hole", 0.0), q)
                chk(q < 0.1, f"{n} {s['id']}: el hueco del plano y el calculado difieren {q:.2f} mm")
        old, new = {p["id"]: p for p in p0["parts"]}, {p["id"]: p for p in p1["parts"]}
        chk(set(old) <= set(new), f"{n}: desaparecen piezas {set(old) - set(new)}")
        chk(all(old[i]["num"] == new[i]["num"] for i in old), f"{n}: cambian los números de pieza")
        nh = sum(1 for i in new if i.startswith("horn_"))
        chk(nh == len(a["radio"]["links"]), f"{n}: cuernos {nh}")
        slots = [q for p in p1["parts"] for q in p["paths"] if q["type"] == "text" and q["text"] == "cuerno"]
        want = {tuple(l["control"].split(".")[:2]) for l in a["radio"]["links"]}
        chk(len(slots) >= len(want), f"{n}: ranuras de cuerno {len(slots)} de {len(want)} mandos")
        holes = [q["text"] for p in p1["parts"] for q in p["paths"] if q["type"] == "text" and q["text"].startswith("servo ")]
        pk = {(s["mount"], s["surface"]) for s in a["radio"]["servos"] if s["mount"] != "fuselage"}
        chk(len(holes) >= len(pk), f"{n}: huecos de servo {holes} para {pk}")
        for p in p1["parts"]:
            O = next(q["pts"] for q in p["paths"] if q["type"] == "cut" and q["closed"])
            for q in p["paths"]:
                if q["type"] == "cut" and q["closed"] and q.get("hole"):
                    chk(fb._inside_tol(q["pts"], O, 0.2).all(), f"{n} {p['id']}: un hueco se sale de la pieza")
        placed = {q["id"] for s in p1["sheets"] for q in s["parts"]}
        chk(placed == set(new), f"{n}: piezas sin plancha {set(new) - placed}")
        chk(any("Cuernos" in s for s in p1["summary"]["steps"]), f"{n}: los pasos no hablan de los cuernos")
        for f in (fb.pdf, fb.svg_zip, fb.dxf_zip):
            chk(len(f(dict(b, radio=a["radio"]))[0]) > 5000, f"{n}: {f.__name__} vacío")
    print(f"  {len(names)} diseños; hueco del plano frente al calculado: {STATS.get('foam_hole', 0):.4f} mm")


def api(url, names):
    def post(path, body, raw=False):
        r = urllib.request.Request(url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            x = urllib.request.urlopen(r, timeout=900).read()
            return 200, x if raw else json.loads(x)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    print("— API", url)
    import io
    import zipfile
    for n in names:
        b = design(n)
        t = time.time()
        c, a = post("/api/plane/radio/auto", b)
        chk(c == 200 and a["check"]["ok"], f"api auto {n}: {c}")
        t1 = time.time() - t
        t = time.time()
        c, k = post("/api/plane/radio/check?zones=1", dict(b, radio=a["radio"]))
        t2 = time.time() - t
        chk(c == 200 and set(k["zones"]) == {s["id"] for s in k["servos"]}, f"api check {n}: {c}")
        t = time.time()
        c, r = post("/api/plane/build", dict(b, radio=a["radio"]))
        chk(c == 200, f"api build {n}: {c} {r if c != 200 else ''}")
        ids = {p["id"] for p in r["pieces"]}
        chk(all(set(q["pieces"]) <= ids for q in k["controls"]), f"{n}: ids de mandos {[q['pieces'] for q in k['controls']]}")
        chk(not [p["id"] for p in r["pieces"] if p["warn"]], f"{n}: piezas con aviso {[(p['id'], p['warn']) for p in r['pieces'] if p['warn']]}")
        chk({p.get("control") for p in r["pieces"] if p["id"].startswith("horn_")} == {l["control"] for l in k["links"]}, f"{n}: cuernos sin mando")
        chk(r["stats"]["radio"]["servos"] == len(k["servos"]), f"{n}: stats.radio")
        print(f"  {n:14s} auto {t1:.1f} s, check con zonas {t2:.2f} s, build {time.time() - t:.0f} s, {len(r['pieces'])} piezas", flush=True)
    b = design(names[0])
    a = post("/api/plane/radio/auto", b)[1]["radio"]
    c, z = post("/api/plane/export", {"design": dict(b, radio=a), "format": "stl"}, True)
    chk(c == 200, f"export {c}")
    z = zipfile.ZipFile(io.BytesIO(z))
    txt = z.read("LEEME.txt").decode()
    chk("SERVOS Y MANDOS" in txt and "entre agujeros" in txt, "LEEME sin servos")
    chk(sum("Cuerno" in i for i in z.namelist()) == len(a["links"]), f"ZIP sin cuernos: {z.namelist()}")
    chk(post("/api/plane/radio/check", b)[0] == 400 and post("/api/plane/radio/auto", {"wing": 3})[0] in (200, 400), "errores claros")
    c, k = 200, json.loads(urllib.request.urlopen(url + "/api/plane/radio/catalog").read())
    chk(len(k["types"]) == 7, "catálogo")


if __name__ == "__main__":
    A = sys.argv[1:]
    ALAS = next((a[5:] for a in A if a.startswith("alas:")), None)
    sizes = [a[1:] for a in A if a.startswith("@")] or ["def"]
    names = [a for a in A if a in TYPES] or TYPES
    url = next((a for a in A if a.startswith("http")), None)
    what = [a for a in A if a in ("kin", "types", "foam", "fix", "pockets", "pieces", "api")] or ["kin", "types", "foam", "fix"]
    if "kin" in what:
        kin()
    if "fix" in what:
        fixes()
    if "types" in what:
        run_types(names, sizes, "print3d")
    if "pockets" in what:
        pockets(names, sizes)
    if "foam" in what:
        run_types(names, sizes, "foamboard")
        foam_plans(names)
    if "pieces" in what:
        print("— piezas")
        pieces(names)
    if "api" in what:
        api(url, names if names != TYPES else ["trainer", "warbird"])
    if STATS["links"]:
        print(f"{STATS['links']} enlaces; peor error de largo de varilla {STATS['rod_err']:.2e} mm; giro del servo {min(STATS['reach'], default=0):.0f}–{max(STATS['reach'], default=0):.0f}°; "
              f"fuerza usada {min(STATS['torque'], default=0):.0f}–{max(STATS['torque'], default=0):.0f} %")
    print(f"{ok} comprobaciones bien, {len(bad)} fallos")
    sys.exit(1 if bad else 0)
