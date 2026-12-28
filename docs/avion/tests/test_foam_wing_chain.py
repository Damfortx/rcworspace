"""Las técnicas de ala nuevas (mech3d/foam_wing.py) por TODA la cadena: planos, doblado, trazado, guía, servos, peso, CG y vuelo.
Reúne los casos y se los pasa a las pruebas de cada equipo, sin relajar sus límites.

  test_foam_wing_chain.py list  CASOS                 qué diseños son
  test_foam_wing_chain.py fold  CASOS [i/n]           invariantes de test_foam_fold.py (`one`)
  test_foam_wing_chain.py trace CASOS [i/n]           prueba clave de test_foam_trace.py (`check`)
  test_foam_wing_chain.py pica  CASOS [i/n]           física, modelo y 20 s de vuelo de test_picasim.py, y el perfil y el peso construidos
  test_foam_wing_chain.py guide CASOS [i/n]           guía en PDF de test_foam_guide.py
  test_foam_wing_chain.py pdf   CASOS [i/n]           PDF, SVG y DXF de los planos de test_foam.py
  test_foam_wing_chain.py table [i/n]                 filas de la tabla «antes y ahora» de foam_wings_spec.md (tamaño normal)
CASOS: types:min | types:def | types:max   los 36 modelos con wing_method 'auto'
       tech                                 cada técnica a mano en los modelos donde vale (tamaño normal)
       classic                              plantillas clásicas y alas volantes de la página, con 'auto'
       o el nombre de un caso (trozo de texto).
"""
import copy, glob, json, os, sys, time, traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../.."))
sys.path[:0] = [ROOT, HERE]
DES = os.path.join(HERE, "designs")
TYPES = sorted(os.path.basename(f)[:-5] for f in glob.glob(DES + "/*.json"))


def types(size, **foam):
    for t in TYPES:
        d = json.load(open(f"{DES}/{t}.json"))["designs"][size]
        yield f"{t}:{size}", dict(copy.deepcopy(d), build={"method": "foamboard"}, foam=dict(d.get("foam") or {}, **(foam or {"wing_method": "auto"})))


def tech():
    """Cada técnica a mano, en tres de cada cinco modelos (rotando): también donde no es la recomendada."""
    from mech3d import foam_wing as W
    for i, (n, d) in enumerate(types("def")):
        for j, m in enumerate(W.TECHS):
            if (i + j) % 5 in (0, 2, 3):
                yield f"{n}/{m}", dict(d, foam=dict(d["foam"], wing_method=m))


def classic():
    import test_foam as TF, test_foam_wing as TW
    L = dict(TW.templates())
    for t in ("trainer_ctrl", "fw09_ctrl"):
        L[t] = TF.design(t)
    for t, raw in L.items():
        raw = json.loads(json.dumps(raw))
        f = dict(raw.get("foam") or {}, wing_method="auto")
        f.pop("curve", None)
        yield t, dict(raw, build={"method": "foamboard"}, foam=f)
    for t in ("trainer", "sport", "glider"):
        for m in ("skin", "shells", "solid", "kfm"):
            yield f"{t}/{m}/pod", dict(json.loads(json.dumps(L[t])), build={"method": "foamboard"}, foam={"wing_method": m, "fuselage_method": "pod", "spar": "carbon"})


def cases(sel):
    if sel == "tech":
        return list(tech())
    if sel == "classic":
        return list(classic())
    if sel.startswith("types:"):
        return list(types(sel[6:]))
    return [c for c in [q for s in ("min", "def", "max") for q in types(s)] + list(tech()) + list(classic()) if sel in c[0]]


def pick(a):
    L = cases(a[0])
    if len(a) > 1 and "/" in a[1]:
        i, n = map(int, a[1].split("/"))
        L = L[i - 1::n]
    return L


def fold(a):
    import test_foam_fold as T
    L = pick(a)
    T.run(L, [])
    for k in sorted(T.STAT):
        print(f"   {k}: máx. {T.STAT[k][0]:.3f}   ({T.STAT[k][1]})")
    print(f"FIN fold {' '.join(a)}: {len(L)} diseños, {T.NCHK[0]} comprobaciones, {len(T.FAILS)} fallos")
    return not T.FAILS


def trace(a):
    import test_foam_trace as T
    L, bad = pick(a), []
    for n, d in L:
        try:
            ok = T.check(n, d, {"sheet": [508, 762], "round": "easy"}, None, "-v" in a)[0]
        except Exception as e:
            ok = False
            print("MAL ", n, repr(e), traceback.format_exc().splitlines()[-3].strip(), flush=True)
        if not ok:
            bad.append(n)
    print(f"FIN trace {' '.join(a)}: {len(L)} diseños, {len(bad)} con fallos: {', '.join(bad)}")
    return not bad


def pica(a):
    import test_picasim as T
    from mech3d import foamboard as fb, picasim as ps
    L, rows, raw_g, masses = pick(a), [], [0.0], ps.foam_masses

    def spy(d, raw, foam, parts, F, surfs, MS, W=None):      # (las masas antes de que PicaSim las estire hasta el peso objetivo)
        masses(d, raw, foam, parts, F, surfs, MS, W)
        raw_g[0] = sum(m["g"] for m in MS.L if m["tag"].startswith("surf:wing"))
    ps.foam_masses = spy
    for n, d in L:
        try:
            r = T.physics_checks(n, d, "foamboard")
            q = T.fly(n, d, "foamboard")
            pk, s = ps.export(d, "foamboard"), fb.plans(d)["summary"]
            for k, I in s["wing_info"].items():
                nm = {"wing": "Ala", "wing2": "Ala2", "wing3": "Ala3"}[k]
                F = [f for i, f in pk.build.foils.items() if i.startswith(f"Perfil_{nm}_")]
                T.chk(len(F) > 0, f"{n}: el {nm} no lleva perfil construido")
                for q_, x in (("alpha0", [-f.p["CL0"] / (f.p["CLPerDeg"] * f.ks) for f in F]), ("cm0", [f.p["CM0"] for f in F])):
                    e = {"alpha0": 0.25, "cm0": 0.006}[q_]
                    T.chk(min(x) - e <= I["aero"]["built"][q_] <= max(x) + e, f"{n} {nm}: {q_} {np.round(x, 3).tolist()} y en los planos {I['aero']['built'][q_]}")
            g, w = raw_g[0], sum(I["mass_g"] for I in s["wing_info"].values())            # el ala pesa lo mismo que en los planos (la cola y la cinta van al 12 %)
            T.chk(abs(g / w - 1) < 0.10, f"{n}: el ala pesa {g:.0f} g en PicaSim y {w:.0f} g en los planos")
            r["ala_g"], r["ala_planos_g"] = round(g), round(w)
            r["dz"] = q and q["dz"]
            rows.append(r)
        except Exception as e:
            T.chk(False, f"{n}: {e!r} {traceback.format_exc().splitlines()[-3].strip()}")
    T.table(rows)
    print(f"FIN pica {' '.join(a)}: {len(L)} diseños, {T.ok} bien, {T.bad} mal")
    return not T.bad


def guide(a):
    import test_foam_guide as T
    L = pick(a)
    T.run(iter(L))
    print(f"FIN guide {' '.join(a)}: {len(L)} diseños, {T.ok} bien, {T.bad} mal")
    return not T.bad


def pdf(a):
    import test_foam as T
    from mech3d import foamboard as fb
    L = pick(a)
    for k, (n, d) in enumerate(L):
        n = n.replace("/", "_").replace(":", "_")            # (la prueba guarda archivos con este nombre)
        pl, page = fb.plans(d), ("A4", "Letter")[k % 2]
        try:
            T.check_pdf(n, fb.pdf(d, page)[0], pl, page)
            T.check_svg(n, fb.svg_zip(d)[0], pl)
            T.check_dxf(n, fb.dxf_zip(d)[0], pl)
            T.check_labels(n, pl)
        except Exception as e:
            T.check(False, f"{n}: {e!r} {traceback.format_exc().splitlines()[-3].strip()}")
    print(f"FIN pdf {' '.join(a)}: {len(L)} diseños, {len(T.FAILS)} fallos {T.FAILS[:12]}")
    return not T.FAILS


def table(a):
    """Una fila JSON por ala, tamaño normal: antes (el método que llevaba) y ahora ('auto'), con la misma cuenta."""
    from mech3d import foam_wing as W
    for n, d in pick(["types:def"] + a):
        for s in W.advise(d)["surfaces"]:
            b, o = s["before"], next(q for q in s["options"] if q["id"] == s["chosen"])
            f = lambda q: {"g": q["mass_g"], "far": q["fit"]["max_pct"], "pct": q["fit"]["pct"], "cuts": q["work"]["cuts"], "folds": q["work"]["folds"], "parts": q["work"]["parts"], "g_max": q["strength"]["g_max"], "ok": q["strength"]["ok"], "need": q["strength"]["g"], "id": q["id"]}
            print("FILA", json.dumps({"t": n.split(":")[0], "k": s["kind"], "af": s["airfoil"]["name"], "cls": s["airfoil"]["class"], "a": f(b), "b": f(o)}, ensure_ascii=False), flush=True)
    print("FIN table")
    return True


def list_(a):
    for n, d in pick(a):
        print(n, d["foam"])
    return True


if __name__ == "__main__":
    f = {"fold": fold, "trace": trace, "pica": pica, "guide": guide, "pdf": pdf, "table": table, "list": list_}[sys.argv[1]]
    sys.exit(0 if f(sys.argv[2:]) else 1)
