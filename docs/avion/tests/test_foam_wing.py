"""Pruebas de las alas nuevas de foamboard (mech3d/foam_wing.py). Trozos sueltos, para no pasar de un minuto cada uno:
  test_foam_wing.py samples              rehace las muestras de docs/avion/tests/wings/
  test_foam_wing.py types [i/n] [tam]    los 36 modelos (min, def, max): desarrollo, perfil, radios, choques, peso y resistencia
  test_foam_wing.py classic              plantillas clásicas y alas volantes de la página
  test_foam_wing.py airfoils             todos los perfiles del catálogo y cuatro cuerdas: ¿tiene cada familia una técnica buena?
  test_foam_wing.py options              papel, Depron, 3 mm, brocheta, carbono, ventanas, técnicas a mano, planchas pequeñas
  test_foam_wing.py mutants              errores a propósito: las pruebas tienen que cazarlos
  test_foam_wing.py api PUERTO           la ruta y los planos en un servidor
"""
import glob, json, os, sys, urllib.error

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "docs/avion/tests/wings")
DES = os.path.join(ROOT, "docs/avion/tests/designs")


def design(t, size="def", **foam):
    raw = json.loads(json.dumps(json.load(open(f"{DES}/{t}.json"))["designs"][size]))
    raw["foam"] = dict(raw.get("foam") or {}, **foam)
    return raw


def samples():
    from mech3d import foam_wing as W
    os.makedirs(OUT, exist_ok=True)
    for t in ("trainer", "bipe_aero"):
        r = W.advise(design(t, wing_method="auto"))
        json.dump(r, open(f"{OUT}/advise_{t}.json", "w"), ensure_ascii=False, indent=1)
        print(t, r["total"])


TYPES = sorted(os.path.basename(f)[:-5] for f in glob.glob(DES + "/*.json"))
FAIL, N = [], [0]


def check(ok, msg):
    N[0] += 1
    if not ok:
        FAIL.append(msg)
        print("   MAL:", msg, flush=True)
    return ok


def seg(P):
    import numpy as np
    return float(np.hypot(*np.diff(np.asarray(P, float), axis=0).T).sum())


def seg3(P):
    import numpy as np
    return float(np.linalg.norm(np.diff(np.asarray(P, float), axis=0), axis=1).sum())


def skin_checks(tag, wc, ps):
    """Desarrollo: lo plano mide lo mismo que lo curvado (a lo ancho y a lo largo) y el extradós llega a donde tiene que llegar.
    El 3D sale de la geometría del avión (perfil + planta), no de la pieza plana."""
    import numpy as np
    from mech3d import foamboard as fb, foam_wing as W
    out = {"w": 0.0, "l": 0.0, "r": 1e9}
    if wc.method != "ft_fold":
        return out
    t = wc.t
    for y0, y1 in wc._fwtr:
        fr = fb.Frame(wc, y0, y1)
        sk = [p for p in ps if p.__dict__.get("role") in ("skin", "top") and f"de {y0:.0f} a {y1:.0f} mm" in p.where]
        O = [np.asarray(p.outline(), float) for p in sk]
        for y in np.linspace(y0 + 1, y1 - 1, 5):
            s = fb.fold_section(wc, y, fr.cosL)
            x = np.linspace(0, 1, 4001)
            for side, key, xe in ((-1, "zl", s["x_be"]), (1, "up", s["x_te"])):
                X = x * xe
                Z = W.face(wc, y, X, side)                    # contorno de fuera, sección perpendicular al borde de ataque
                if side > 0:
                    Z = np.interp(X, s["g"], s["up"])
                L3 = seg(np.c_[X * fr.cosL, Z]) + abs(Z[0] - 0.5 * (s["up"][0] + s["zl"][0]))
                v = fb._v_low(s, xe) if side < 0 else -fb._v_up(s, xe)
                out["w"] = max(out["w"], abs(v - L3))
                # y esa altura es la del contorno dibujado en esa abscisa
                a = fr.a(y, xe)
                hit = []
                for P in O:
                    A, B = P, np.roll(P, -1, 0)
                    m = (A[:, 0] > a) != (B[:, 0] > a)
                    hit += list(A[m, 1] + (B[m, 1] - A[m, 1]) * (a - A[m, 0]) / (B[m, 0] - A[m, 0]))
                hit = [h for h in hit if (h > 0) == (side < 0)]
                if hit:
                    e = min(abs(abs(h) - v) for h in hit)
                    out["w"] = max(out["w"], e if e < 5 else 0.0)
        # a lo largo: línea del borde de ataque, del alma y de atrás, plana y en el espacio (sin torsión el ala es desarrollable; con ella, casi)
        if hasattr(wc, "world"):
            for f in (0.1, 0.3, 0.6):
                for side in (-1, 1):
                    Y = np.linspace(y0, y1, 21)
                    A2, A3 = [], []
                    for y in Y:
                        s = fb.fold_section(wc, y, fr.cosL)
                        xx = f * s["c"]
                        A2.append([fr.a(y, xx), fb._v_low(s, xx) if side < 0 else fb._v_up(s, xx)])
                        A3.append(wc.world(y, [xx], float(np.interp(xx, s["g"], s["zl" if side < 0 else "up"])))[0])
                    out["l"] = max(out["l"], abs(seg(A2) - seg3(A3)) / seg3(A3) * 100)
        # radio: donde se curva más de lo que la espuma toma sola tiene que haber corte de alivio cerca, y nunca menos del radio duro
        ym = 0.5 * (y0 + y1)
        s = fb.fold_section(wc, ym, fr.cosL)
        rel = W._relief(wc, ym, fr.cosL)
        for key, side, xe in (("up", 1, s["x_te"]), ("zl", -1, 0.9 * s["c"])):
            X = np.arange(s["xn"] + 1, xe - 1, 2.0)
            Z = np.interp(X, s["g"], s[key])
            a = np.arctan2(np.diff(Z), np.diff(X))
            for j in range(3, len(a) - 3):
                k = abs(a[j + 3] - a[j - 3]) / 12.0
                if k > 1e-9:
                    r = 1 / k
                    out["r"] = min(out["r"], r / t)
                    if r < W.R_SOFT * t * 0.8 and wc.foam["wing_opts"]["peel"]:
                        check(any(sd == side and abs(f * s["c"] - X[j]) < 14 for f, sd in rel) or X[j] < s["xn"] + 6, f"{tag}: radio {r:.0f} mm a {X[j]:.0f} mm del borde de ataque y sin corte de alivio")
    check(out["w"] < 0.35, f"{tag}: el desarrollo a lo ancho no cierra ({out['w']:.2f} mm)")
    check(out["l"] < 1.0, f"{tag}: la piel tendría que estirarse a lo largo ({out['l']:.2f} %)")
    return out


def true_fit(wc, ps):
    """Parecido medido en los SÓLIDOS de las piezas (no en la fórmula de la sección) contra el perfil original de la superficie, a 9 alturas."""
    import numpy as np
    from mech3d import aircraft as ac, foam_wing as W
    worst, at = 0.0, None
    P = [(p, s) for p in ps for s in p.__dict__.get("sols", []) if p.__dict__.get("role") in ("skin", "top", "nose", "low")]
    if not P or wc.method != "ft_fold":
        return None
    for y in np.linspace(0.03, 0.95, 9) * wc.L:
        c = wc.chord(y)
        xs, zu, zl = wc.S.af(wc.tt(y))
        A = np.r_[np.c_[xs, zu][::-1], np.c_[xs, zl][1:]] * c
        X = np.linspace(0, c, 500)
        hi, lo = np.full(500, -1e9), np.full(500, 1e9)
        for p, s in P:
            if not (s.Y[0] - 1e-6 <= y <= s.Y[-1] + 1e-6):
                continue
            j = int(np.clip(np.searchsorted(s.Y, y) - 1, 0, len(s.Y) - 2))
            f = (y - s.Y[j]) / (s.Y[j + 1] - s.Y[j])
            x, a, b = (q[j] + (q[j + 1] - q[j]) * f for q in (s.X, s.Z0, s.Z1))
            m = (X >= x[0] - 0.02) & (X <= x[-1] + 0.02)
            hi[m] = np.maximum(hi[m], np.interp(X[m], x, b))
            lo[m] = np.minimum(lo[m], np.interp(X[m], x, a))
        ctl = [wc.hinge_at(q, y) * c for q in wc.ctrls if q["sa"] - 1 <= y <= q["sb"] + 1]
        ok = hi > -1e8
        ok_lo = ok.copy()
        if ctl and W.built_outline(wc, y)[2]:                # la bisagra: por la cara lisa, su línea; por la otra, la ranura
            slot, down = W.built_outline(wc, y)[2], W.slot_side(wc, y) < 0
            out = (X < slot[0] - 0.6) | (X > slot[1] + 0.6)
            line = np.abs(X - min(ctl)) > 0.8
            ok, ok_lo = ok & (line if down else out), ok_lo & (out if down else line)
        if any(abs(y - v) < 3 for q in wc.ctrls for v in (q["sa"], q["sb"])):
            continue
        for Z, ok in ((hi, ok), (lo, ok_lo)):
            d = ac._seg_dist(np.c_[X, Z][ok], A[:-1], A[1:])
            k = int(np.argmax(d))
            if d[k] / c * 100 > worst:
                worst, at = d[k] / c * 100, (round(float(y)), round(float(X[ok][k] / c), 2))
    return worst, at


def json_mass(pl, kinds=("wing", "wing2", "wing3")):
    """Peso de la espuma a partir SÓLO de los trazos del JSON (contornos, huecos y zonas de papel), sin mirar lo que apunta foam_wing."""
    import numpy as np
    from mech3d import foamboard as fb
    A = lambda q: abs(fb._area(q["pts"]))
    face = fb.MATERIALS[pl["foam"]["material"]]["paper"] / 2
    g = 0.0
    for p in pl["parts"]:
        if not p["foam"]:
            continue
        a = p["area_mm2"]
        paper = sum(A(q) for q in p["paths"] if q["type"] == "remove" and q.get("what") == "paper")
        win = sum(A(q) for q in p["paths"] if q.get("window"))
        dens = pl["summary"]["density_g_dm2"]
        strips = sum(A(q) for q in p["paths"] if q["type"] == "remove" and q.get("what") == "foam") if p["group"] == "wing" else 0.0
        g += p["qty"] * (a * dens - (paper - win) * face - strips * (dens - (2 if paper else 1) * face)) / 1e4
    return g


def one(t, raw, tag, solids=True):
    """Todo lo que se comprueba de un avión. → fila de resumen"""
    import numpy as np
    from mech3d import aircraft as ac, foamboard as fb, foam_wing as W
    d, foam = fb.design_and_foam(raw)
    S, v3 = W._surfs(d), ac.is_v3(d)
    F = ac.make_fus(d) if v3 else None
    old_foam = fb.foam_params(dict(raw, foam={k: q for k, q in raw["foam"].items() if k not in ("wing_method", "wing_methods", "wing_opts")}))["wing_method"]
    rows = []
    for k in [k for k in ac.WING_KINDS if k in S]:
        tech = W.tech_for(d, foam, k, S[k])
        wc, ps, w = W._build(d, foam, k, tech, S, F)
        o, po, _ = W._build(d, foam, k, old_foam, S, F)
        q, qo = W.info(wc, ps), W.info(o, po)
        g = f"{tag} {k} {wc.tech}"
        dv = skin_checks(g, wc, ps)
        fits = wc.tech != "kfm"                              # (KFm no copia el perfil: sólo se usa si la plancha no da para más)
        check(not fits or q["fit"]["max_pct"] <= 1.5 or q["fit"]["max_mm"] <= 1.9, f"{g}: se aparta {q['fit']['max_pct']} % de la cuerda en x={q['fit']['max_x']}")
        check(not fits or abs(q["fit"]["thick_err_pct"]) <= (1.05 if wc.thickness_mm(0.88 * wc.L) < 2 * wc.t else 0.5) and abs(q["fit"]["camber_err_pct"]) <= 0.5, f"{g}: grosor {q['fit']['thick_err_pct']} %, comba {q['fit']['camber_err_pct']} %")
        check(q["fit"]["te_mm"] <= wc.t, f"{g}: borde de fuga de {q['fit']['te_mm']} mm")
        if q["fit"]["le_radius_mm"][1] > 0.8 and wc.method == "ft_fold":
            r = q["fit"]["le_radius_mm"]
            check(0.6 * r[1] <= r[0] <= max(2.2 * r[1], r[1] + 1.5), f"{g}: radio del borde de ataque {r}")
        tf = true_fit(wc, ps)
        if tf:
            check(tf[0] <= 1.65 or tf[0] * wc.chord(tf[1][0]) / 100 <= 1.8, f"{g}: medido en los sólidos se aparta {tf[0]:.2f} % en (y, x/c) = {tf[1]}")
        check(q["strength"]["ok"] or any("aguanta" in m["msg"] for m in w), f"{g}: no llega a los g y no lo avisa")
        if solids and v3:
            X = clashes(ps, wc)
            check(not X, f"{g}: piezas metidas una en otra {X[:3]}")
        rows.append((k, wc.tech, qo["mass_g"], q["mass_g"], q["fit"]["max_pct"], tf[0] if tf else -1, dv["w"], dv["l"], dv["r"], qo["strength"]["g_max"], q["strength"]["g_max"], q["strength"]["g"], q["strength"]["ok"], q["rods"]["text"]))
    return rows


def clashes(ps, wc):
    """Puntos de una pieza dentro de otra (encogidas 0,7 mm)."""
    out = []
    Q = [p for p in ps if p.__dict__.get("sols") and p.foam and p.group != "key"]
    for p in Q:
        M = [(s, s.sample(9.0, 0.7)) for s in p.sols]
        for q in Q:
            if q is p:
                continue
            for s, P in M:
                if len(P):
                    n = sum(int(z.inside(P, 0.7).sum()) for z in q.sols)
                    if n > 0.01 * len(P) + 2:
                        out.append((p.id, q.id, n, len(P)))
    return out


def show(t, rows):
    for r in rows:
        print(f"{t:14s} {r[0]:6s}{r[1]:7s} {r[2]:5.0f} → {r[3]:5.0f} g ({100 * (r[3] / r[2] - 1):+.0f} %)  perfil {r[4]:.2f} % (sólidos {r[5]:.2f}) · desarrollo {r[6]:.2f} mm, {r[7]:.2f} % · radio {r[8]:.1f}t · {r[9]:.1f} → {r[10]:.1f} g de {r[11]:.0f}{'' if r[12] else ' ✗'} · {r[13]}", flush=True)


def types(part="0/1", size="def", solids="1"):
    i, n = map(int, part.split("/"))
    R = []
    for t in TYPES[i::n]:
        r = one(t, design(t, size, wing_method="auto"), f"{t}/{size}", solids == "1")
        show(t, r)
        R.append((sum(q[2] for q in r), sum(q[3] for q in r)))
    print(f"AHORRO medio de {len(R)}: {100 * sum(1 - b / a for a, b in R) / len(R):.1f} %")


def templates():
    """Plantillas de siempre: las de la página y las alas volantes de la API."""
    import test_foam as TF
    out = {}
    for t in ("trainer", "glider", "aero3d", "sport", "slow", "fw_090", "fw_plank", "fw_delta"):
        try:
            out[t] = TF.design(t)
        except Exception:
            pass
    from mech3d import aircraft_fw as fw
    for q in fw.templates():
        i = q["id"] if isinstance(q, dict) else q
        r = json.loads(json.dumps(fw.template(i)))
        out.setdefault(f"fw:{i}", r.get("design", r))
    return out


def classic():
    from mech3d import foamboard as fb
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    R = []
    for t, raw in templates().items():
        raw = json.loads(json.dumps(raw))
        raw["build"] = {"method": "foamboard"}
        raw["foam"] = dict(raw.get("foam") or {}, wing_method="auto")
        raw["foam"].pop("curve", None)
        r = one(t, raw, t)
        show(t, r)
        pl = fb.plans(raw)
        check(json.loads(fb.plans_json(raw))["summary"]["wing_tech"] is not None, f"{t}: sin wing_tech")
        whole(t, pl)
        R.append((sum(q[2] for q in r), sum(q[3] for q in r)))
    print(f"AHORRO medio de {len(R)}: {100 * sum(1 - b / a for a, b in R) / len(R):.1f} %")


def whole(tag, pl):
    """Los planos completos: todo dentro de la plancha, contornos simples, líneas dentro de su pieza y el peso contado aparte."""
    import numpy as np
    from mech3d import foamboard as fb
    s = pl["summary"]
    check(not s["sheets_over"], f"{tag}: piezas que no caben en la plancha")
    for p in pl["parts"]:
        o = next((q["pts"] for q in p["paths"] if q["type"] == "cut" and q["closed"]), None)
        if not check(o is not None and abs(fb._area(o)) > 5, f"{tag}: {p['id']} sin contorno"):
            continue
        O = np.asarray(o, float)
        check(simple(O) or p["group"] not in ("wing", "spar", "rib", "key"), f"{tag}: el contorno de {p['id']} se cruza")
        for q in p["paths"]:
            if q["type"] in ("text",) or q["pts"] is o:
                continue
            ins = fb._inside_tol(np.asarray(q["pts"], float), O, 1.2)
            check(ins.mean() > 0.97 or q.get("arrow"), f"{tag}: {p['id']}: una línea «{q['type']}» se sale de la pieza")
    m = json_mass(pl)
    # (lo que falta es lo que se lija en cuña, que no sale en los trazos)
    check(-0.01 * m < m - s["mass_foam_g"] < 0.12 * m, f"{tag}: el peso no cuadra con los trazos: {m:.0f} frente a {s['mass_foam_g']:.0f} g")
    return m


def simple(P):
    """¿Contorno sin cruces? (segmentos no contiguos)"""
    import numpy as np
    A, B = P, np.roll(P, -1, 0)
    n = len(P)
    d = B - A
    cr = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    w = A[None] - A[:, None]
    den = cr(d[:, None], d[None])
    with np.errstate(divide="ignore", invalid="ignore"):
        t, u = cr(w, d[None]) / den, cr(w, d[:, None]) / den
    X = (np.abs(den) > 1e-9) & (t > 1e-6) & (t < 1 - 1e-6) & (u > 1e-6) & (u < 1 - 1e-6)
    i, j = np.where(X)
    k = (np.abs(i - j) > 1) & (np.abs(i - j) < n - 1)
    return not k.any()


def plans(part="0/1", size="def"):
    """Los planos enteros de los modelos (con fuselaje, cola…): caben, son simples y pesan lo que dicen."""
    from mech3d import foamboard as fb
    i, n = map(int, part.split("/"))
    for t in TYPES[i::n]:
        pl = fb.plans(design(t, size, wing_method="auto"))
        m = whole(f"{t}/{size}", pl)
        if "model3d" in pl:
            ids = {q["part"] for q in pl["model3d"]}
            for p in pl["parts"]:
                if p["foam"] and p["group"] in ("wing", "spar", "rib"):
                    check(p["id"] in ids, f"{t}: {p['id']} no sale en la vista 3D")
        nums = {p["num"] for p in pl["parts"] if p["foam"] and p["id"].split("_")[0] in ("wing", "wing2", "wing3", "rib")}
        txt = " ".join(pl["summary"]["steps"])
        cited = set()
        import re
        for a, b in re.findall(r"(\d+)(?:–(\d+))?", " ".join(re.findall(r"\(piezas? ([^)]*)\)", txt))):
            cited |= set(range(int(a), int(b or a) + 1))
        check(nums <= cited, f"{t}: piezas del ala que ningún paso nombra: {sorted(nums - cited)}")
        print(f"{t:14s} {pl['summary']['sheets']} planchas, {len(pl['parts'])} piezas, espuma {m:.0f} g", flush=True)


def airfoils():
    """Todos los perfiles guardados y los NACA de la lista, a cuatro cuerdas: la técnica recomendada, ¿es fiel?"""
    from mech3d import aircraft as ac, foamboard as fb, foam_wing as W
    ids = sorted(f[:-4] for f in os.listdir(ac.AIRFOIL_DIR) if f.endswith(".dat")) + [f"naca:{n}" for n in ac.LOCAL_NACA]
    fam = {}
    for a in ids:
        for c in (90, 150, 220, 320):
            raw = design("sport", wing_method="auto")
            raw["wing"].update(airfoil=a, tip_airfoil=None, root_chord=c, tip_chord=0.8 * c, span=5.2 * c)
            raw["mass"] = dict(raw.get("mass") or {}, target_g=max(150, 700 * (c / 200) ** 2.4))
            d, foam = fb.design_and_foam(raw)
            S = W._surfs(d)
            k = W.classify(S["wing"].afr)
            te = W.tech_for(d, foam, "wing", S["wing"])
            wc, ps, w = W._build(d, foam, "wing", te, S, ac.make_fus(d) if ac.is_v3(d) else None)
            q = W.info(wc, ps)
            f = q["fit"]
            tag = f"{a} c={c} {wc.tech}"
            good = f["max_pct"] <= 1.5 or f["max_mm"] <= 2.3
            if f["max_pct"] > 1.5:
                print(f"   {tag}: {f['max_pct']} % ({f['max_mm']} mm) en x={f['max_x']}")
            check(good, f"{tag}: {f['max_pct']} % en x={f['max_x']}")
            check(f["le_radius_mm"][1] < 0.8 or 0.5 * f["le_radius_mm"][1] <= f["le_radius_mm"][0] <= max(2.2 * f["le_radius_mm"][1], f["le_radius_mm"][1] + 2), f"{tag}: borde de ataque {f['le_radius_mm']}")
            skin_checks(tag, wc, ps)
            fam.setdefault(k["class"], []).append((a, c, wc.tech, f["max_pct"], f["pct"], q["strength"]["ok"]))
    for k, L in fam.items():
        te = {}
        for q in L:
            te[q[2]] = te.get(q[2], 0) + 1
        print(f"{k:10s} {len(set(q[0] for q in L)):2d} perfiles · técnicas {te} · parecido {min(q[4] for q in L)}–{max(q[4] for q in L)} % · peor {max(L, key=lambda q: q[3])[:4]} · sin llegar a los g: {sum(not q[5] for q in L)}")


def options():
    from mech3d import foamboard as fb, foam_wing as W
    for t in ("trainer", "bipe_aero", "cargo", "fw_zagi"):
        for name, o in (("con papel dentro", {"wing_opts": {"peel": False}}), ("Depron", {"material": "depron"}), ("ligero", {"material": "dollar_tree"}), ("3 mm", {"thickness": 3}), ("6 mm", {"thickness": 6}), ("brocheta", {"spar": "skewer"}),
                        ("carbono", {"spar": "carbon"}), ("ventanas", {"wing_opts": {"windows": True}}), ("plancha 50x70", {"sheet": [500, 700]}), ("A2", {"sheet": [420, 594]}), ("shells", {"wing_method": "shells"}), ("kfm", {"wing_method": "kfm"})):
            raw = design(t, **{"wing_method": "auto", **o})
            try:
                pl = fb.plans(raw)
            except Exception as e:
                check(False, f"{t} {name}: {type(e).__name__}: {e}")
                continue
            whole(f"{t} {name}", pl)
            q = pl["summary"]["wing_info"]["wing"]
            f = q["fit"]
            check(q["tech"] == "kfm" or f["max_pct"] <= 1.6 or f["max_mm"] <= 1.9, f"{t} {name}: {f['max_pct']} % en {f['max_x']}")
            if o.get("spar") in ("skewer", "carbon") and q["rods"]["n"]:
                check(q["rods"]["kind"] == {"skewer": "bamboo", "carbon": "carbon"}[o["spar"]], f"{t} {name}: varilla {q['rods']}")
            print(f"{t:10s} {name:18s} {q['tech']:7s} {q['mass_g']:5.0f} g · {f['max_pct']:.2f} % · {q['strength']['g_max']} g{'' if q['strength']['ok'] else ' ✗'} · {q['rods']['text']} · {pl['summary']['sheets']} planchas", flush=True)


def mutants():
    """Errores a propósito: cada uno tiene que hacer fallar alguna comprobación."""
    import numpy as np
    from mech3d import foamboard as fb, foam_wing as W
    good = {k: getattr(W, k) for k in ("section", "face", "_raw", "rib_shapes", "gap", "strength")}

    def sec_short(wc, y, cosL=1.0):
        s = good["section"](wc, y, cosL)
        return dict(s, s_up=s["s_up"] * 0.99)

    def raw_flat(wc, y):
        r = good["_raw"](wc, y)
        m = r["g"] > 0.35 * r["c"]
        up = r["up"].copy()
        i = int(np.argmax(m))
        up[m] = np.maximum(r["zl"][m] + r["tl"][m], up[i] + (r["zl"][-1] + 1 - up[i]) * (r["g"][m] - r["g"][i]) / (r["g"][-1] - r["g"][i]))
        return dict(r, up=up)

    def ribs_big(wc, y, a, b):
        return [np.asarray(P) + (np.asarray(P)[:, 1:] > np.asarray(P)[:, 1].mean()) * np.array([[0, 3.0]]) for P in good["rib_shapes"](wc, y, a, b)]

    def weak(d, wc, S, rods=None, y=0.0):
        r = good["strength"](d, wc, S, rods, y)
        return dict(r, ok=False)
    cases = [("extradós 1 % corto", {"section": sec_short}), ("extradós recto detrás del larguero", {"_raw": raw_flat}), ("costillas 3 mm altas", {"rib_shapes": ribs_big}), ("resistencia sin avisar", {"strength": weak, "_warn": lambda *a: None}),
             ("alma alta", {"gap": lambda wc, y, x: good["gap"](wc, y, x) + 4})]
    caught = 0
    keep = (list(FAIL), N[0])
    for name, m in cases:
        FAIL.clear()
        old = {k: getattr(W, k) for k in m}
        for k, v in m.items():
            setattr(W, k, v)
        try:
            one("warbird", design("warbird", wing_method="auto"), f"[{name}]")
        except Exception as e:
            FAIL.append(str(e))
        for k, v in old.items():
            setattr(W, k, v)
        print(f"{'cazado' if FAIL else 'SE ESCAPA'}: {name} ({len(FAIL)})")
        caught += bool(FAIL)
    FAIL[:] = keep[0]
    check(caught == len(cases), "algún error a propósito no se caza")


def api(port):
    import urllib.request, time
    def post(path, body):
        q = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(q, timeout=90) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    for t in ("trainer", "bipe_aero", "fw_glider"):
        t0 = time.time()
        c, b = post("/api/plane/foam/wings", design(t, wing_method="auto"))
        r = json.loads(b)
        check(c == 200 and r["surfaces"] and r["surfaces"][0]["options"][0]["recommended"], f"/wings {t}: {c}")
        print(t, c, len(b) // 1024, "KB", f"{time.time() - t0:.1f} s", r["total"])
        c, b = post("/api/plane/foam", design(t, wing_method="auto"))
        check(c == 200 and json.loads(b)["summary"]["wing_tech"], f"/foam {t}: {c}")
        c, b = post("/api/plane/foam/pdf", design(t, wing_method="auto"))
        check(c == 200 and b[:5] == b"%PDF-", f"/foam/pdf {t}: {c}")
    c, b = post("/api/plane/foam/wings", design("trainer"))
    r = json.loads(b)
    check(c == 200 and r["surfaces"][0]["manual"] and r["surfaces"][0]["chosen"] == "ft_fold", "diseño de antes: tiene que salir su método y manual=true")
    c, b = post("/api/plane/foam/wings", dict(design("trainer"), wing={"airfoil": "no-existe-zz"}))
    check(c == 400, f"perfil que no existe: {c}")


def done():
    print(f"{N[0]} comprobaciones, {len(FAIL)} fallos")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
    done()
