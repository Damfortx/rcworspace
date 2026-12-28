"""BALSA: el repaso común de un avión de familias (balsa_kit). Lo usan las pruebas de los tres encargos, y sirve suelto:
    nice -n 15 .venv/bin/python docs/avion/tests/balsa_repaso.py delta_prop:def twin:max [--maniqui body,power,gear,tail,link] [--b '{"units":"in"}'] [--rapido] [--ingles] [--con flecha,turbina]
Mira, en el avión montado desde los contornos del ZIP: que cada pieza salga en las planchas las veces que toca y con su forma; uniones, ranuras y contornos; que nada se meta en nada;
el armado (cada pieza en un paso, las uniones tocándose); que el plano salga; el equilibrio y el plomo; que cada cuenta de resistencia publicada quede en 1 o menos;
y, con --ingles, que ningún texto se quede sin traducir (antes: docs/avion/tests/i18n/dict.py add textos_X.txt). --maniqui: huecos con piezas de mentira (balsa_maniqui.py), para probar una parte sin las otras.
--con: familias que en la tabla aún están apagadas ("on": false), encendidas sólo aquí.
repaso(raw, maniqui=(), rapido=False, con=()) → (fallos [texto], datos {…}). `bien` = cosas que un encargo sabe que se tocan: patrones «a|b» de ids."""
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, HERE]
from mech3d import aircraft as ac, balsa, balsa_fold as bf, balsa_kit, balsa_pdf  # noqa: E402
import balsa_maniqui  # noqa: E402
import test_balsa_armar as A  # noqa: E402
import test_balsa_fit as F  # noqa: E402


def design(t, z="def", **b):
    d = json.load(open(f"{HERE}/designs/{t}.json", encoding="utf-8"))["designs"][z]
    return dict(d, build={"method": "balsa"}, balsa=b)


def no_sale(t="triplane", **b):
    """Un avión que en balsa todavía no: tres alas y una turbina dentro del cuerpo."""
    d = design(t, **b)
    return dict(d, engines={"layout": "edf"}, fuselage=dict(d["fuselage"], kind="jet"))


def uses(kit):
    """{«familia.cuenta»: parte de lo que aguanta} de todo lo que las familias publican en z["use"]. ≤ 1 vale."""
    return {f"{c.key}/{c.id}.{k}": float(v) for c in kit.comps for k, v in ((c.z or {}).get("use") or {}).items()}


def spanish(pl, o):
    """Los textos de la respuesta y del armado que el diccionario todavía no sabe decir en inglés (sin los de mentira)."""
    from mech3d import i18n
    from test_balsa import texts_of
    E = i18n.engine("en")
    return sorted(q for q in texts_of(pl) | texts_of(o) if "prueba" not in q.lower() and E.check(q))


def repaso(raw, maniqui=(), rapido=False, bien=(), con=(), ingles=False):
    """con = ids de familias que en la tabla están con "on": false, encendidas sólo para esta prueba."""
    off = [f for f in balsa_kit.FAMS if f["id"] in con and f.get("on") is False]
    for f in off:
        f["on"] = True
    undo = balsa_maniqui.put(maniqui) if maniqui else None
    bad, st, t0 = [], {}, time.time()
    try:
        balsa._cache.clear()
        s = balsa.support(raw)
        if not s["ok"]:
            return [f"no sale: {[(w['code'], w['msg']) for w in s['why']]}"], st
        pl, m, b, worst, _ = A.verify(raw)
        kit = m.info.get("kit")
        st["familias"] = [f"{c.key}:{c.id}" for c in kit.comps] if kit else []
        bad += [f"ZIP: {q}" for q in b]
        b, q = F.joints(m) + F.shapes(m), {}
        for j in m.joints:
            b += F.cross(m, pl["balsa"], j, q) if j["kind"] == "cross" else F.tab(m, pl["balsa"], j, q) if j["kind"] == "tab" else []
        bad += [f"encaje: {x}" for x in b if "doubler" not in x]
        if not rapido:
            hit, st["pares"] = A.run(m)
            for (x, y), v in hit.items():
                if v[0] > 30 and not any(re.sub(r"^w\d_", "", k).startswith("cap_") for k in (x, y)) and not any(re.search(p, f"{x}|{y}") for p in bien):
                    bad.append(f"choque: {x} con {y}: {v}")
        o = json.loads(bf.fold_json(raw))
        bad += [f"armado: {x}" for x in o.get("debug") or []]
        cp = [c["id"] for p in o["parts"] for c in p["copies"]]
        if len(set(cp)) != len(cp) or sorted(i for x in o["steps"] for i in x["copies"]) != sorted(cp):
            bad.append("armado: hay copias repetidas o que no salen en un solo paso")
        made = len(o["parts"]) + len({e["name"] for e in o["extras"] if e.get("made")})
        if made != len(m.parts):
            bad.append(f"armado: {made} piezas de {len(m.parts)}")
        if ingles:
            bad += [f"sin inglés: {q}" for q in spanish(dict(pl, name=""), o)]
        st["pasos"] = [x["key"] for x in o["steps"]]
        st["plano"] = balsa_pdf.count(pl, m, "plan", "A4")
        S = pl["summary"]
        st.update(piezas=len(m.parts), planchas=S["sheets"], peso=round(S["mass_total_g"]), meta=round(ac.normalize_design(raw)["mass"]["target_g"]), plomo=S["cg"]["lead_g"], morro=S["cg"]["nose_cut"])
        if S["cg"]["lead_g"] > 0.03 * S["mass_total_g"] and "body" not in maniqui:
            bad.append(f"plomo: pide {S['cg']['lead_g']:.0f} g")
        if S["mass_total_g"] > 1.10 * st["meta"]:
            bad.append(f"peso: {S['mass_total_g']:.0f} g y las cuentas de resistencia van con {st['meta']}")
        bad += [f"aviso en rojo: {w['msg']}" for w in pl["warnings_detail"] if w["lvl"] == "bad"]
        if kit:
            st["use"] = {k: round(v, 2) for k, v in uses(kit).items()}
            bad += [f"no aguanta: {k} al {100 * v:.0f} %" for k, v in uses(kit).items() if v > 1]
            bad += [f"{c.kind} «{c.id}» no publica sus cuentas (z[\"use\"])" for c in kit.comps if not c.f.get("clasica") and c.id != "maniqui" and c.f.get("mod") and "use" not in (c.z or {})]
    finally:
        for f in off:
            f["on"] = False
        if undo:
            undo()
    if "body" in maniqui:                                       # lo que toca al cuerpo de mentira no cuenta
        bad = [q for q in bad if not re.search(r"\bside\b|\bformer_\d|tongue: huérfana", q)]
    st["s"] = round(time.time() - t0, 1)
    return bad, st


if __name__ == "__main__":
    a = sys.argv[1:]
    arg = lambda k, v=None: a[a.index(k) + 1] if k in a else v
    man, opt, n = tuple(q for q in arg("--maniqui", "").split(",") if q), json.loads(arg("--b", "{}")), 0
    for c in [q for q in a if re.fullmatch(r"[a-z_0-9]+:(min|def|max)", q)]:
        t, z = c.split(":")
        bad, st = repaso(design(t, z, **opt), man, "--rapido" in a, con=arg("--con", "").split(","), ingles="--ingles" in a)
        n += bool(bad)
        print(f"{'MAL ' if bad else 'bien'} {c} {st}")
        for q in bad[:15]:
            print("     ✗", q)
    print(f"familias activas: {len([f for f in balsa_kit.FAMS if f.get('on', True)])}")
    sys.exit(bool(n))
