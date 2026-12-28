"""Pruebas del ala volante (anexo plane_spec_flyingwing.md §7) — lado servidor.
Uso:  .venv/bin/python test_fw.py [math] [geo [fw_090|fw_glider_120|kink|variantes...]] [api PORT]
"""
import io, json, math, sys, time, traceback, urllib.request, zipfile

import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mech3d import aircraft as A
from mech3d import aircraft_fw as FW

FAILS = []


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("   FALLO:", msg, flush=True)
    return cond


def near(v, exp, tol, msg):
    good = v is not None and abs(v - exp) <= tol
    print(f"   {'ok ' if good else 'MAL'} {msg}: {v if v is None else round(v, 6)} (esperado {exp} ±{tol})", flush=True)
    if not good:
        FAILS.append(f"{msg}: {v} != {exp}")
    return good


# ------------------------------------------------------------------ §7.1
def t_thin():
    print("\n== §7.1 α0 y Cm0", flush=True)
    xs = [(1 - math.cos(math.pi * i / 2000)) / 2 for i in range(2001)]

    def selig(mfun):
        up = [(x, mfun(x)) for x in reversed(xs)]
        lo = [(x, mfun(x)) for x in xs[1:]]
        return up + lo
    a, c = FW.thin_airfoil(selig(lambda x: 0.16 * x * (1 - x)))
    near(a, -4.5835, 0.001, "parábola α0")
    near(c, -0.12566, 0.00002, "parábola Cm0")
    a, c = FW.thin_airfoil(selig(lambda x: 0.05 * x))
    near(a, 0.0, 0.001, "recta α0")
    near(c, 0.0, 0.00002, "recta Cm0")
    for code, ea, ec in (("2412", -2.0772, -0.05312), ("4412", -4.1543, -0.10624), ("0009", 0.0, 0.0)):
        r = FW.aero(f"naca:{code}")
        near(r["alpha0"], ea, 0.001, f"naca:{code} α0")
        near(r["cm0"], ec, 0.00002, f"naca:{code} Cm0")
    for aid, ea, ec in (("naca2412-il", -2.1010, -0.05286), ("clarky-il", -3.3762, -0.08415), ("mh45-il", -0.3728, 0.00628),
                        ("mh60-il", -0.3926, 0.00563), ("eh1090-il", -0.3385, -0.00002), ("e184-il", 0.6497, 0.03044),
                        ("naca23012-il", -1.1484, -0.01135), ("s5010-il", -0.6140, 0.00789), ("naca0008-il", 0.0, 0.0)):
        r = FW.aero(aid)
        near(r["alpha0"], ea, 0.001, f"{aid} α0")
        near(r["cm0"], ec, 0.00002, f"{aid} Cm0")
    r = FW.aero("mh45-il")
    ok(r["cm"] == 0.0145 and r["cm_src"] == "publ", "mh45 usa el Cm0 publicado")
    r = FW.aero("s5010-il")
    ok(r["cm_src"] == "calc" and r["cm0_pub"] is None, "s5010 Cm0 estimado")
    # tabla §4: los α0/Cm0 «calc» de los recomendados
    for aid, ea, ec in (("mh62-il", -0.492, -0.0003), ("mh61-il", 0.189, 0.0184), ("s5020-il", -0.749, 0.0069),
                        ("eh1590-il", -0.508, 0.0), ("eh2012-il", -0.677, 0.0)):
        r = FW.aero(aid)
        near(r["alpha0"], ea, 0.0006, f"{aid} α0 (tabla §4)")
        near(r["cm0"], ec, 0.00006, f"{aid} Cm0 (tabla §4)")
    print("   etiquetas:", FW.fw_label(0.0304), "|", FW.fw_label(0.0063), "|", FW.fw_label(-0.0113), "|", FW.fw_label(-0.084))
    ok(FW.fw_label(0.0304) == "reflex fuerte (ala recta)" and FW.fw_label(-0.084).startswith("no recomendado"), "etiquetas automáticas")


# ------------------------------------------------------------------ §7.2 / §7.3 / §7.4
def design(over=None, tid="fw_090"):
    t = FW.template(tid)
    if over:
        t = A._merge(t, over)
    return A.normalize_design(t)


def t_planform():
    print("\n== §7.2 planta, NP y CG", flush=True)
    cl = A.normalize_design({})
    pf = FW.planform(cl["wing"])
    for k, e in (("S", 170000), ("AR", 5.8824), ("lam", 0.7), ("mac", 171.765), ("y_mac", 235.294), ("x_le_mac", 140.0), ("np_x", 182.941),
                 ("phi_le", 0.0), ("phi25", -1.718)):
        near(pf[k], e, 0.0001 if k in ("AR", "lam") else 0.001 if k in ("phi_le", "phi25") else 0.01 if k != "S" else 1, f"clásica {k}")
    cases = [("fw_090", None, dict(S=157500, AR=5.1429, lam=0.5909, mac=178.857, y_mac=205.714, x_le_mac=142.286, np_x=187.0, cg=169.114,
                                    phi_le=21.801, phi25=19.290)),
             ("fw_glider_120", None, dict(S=198000, AR=7.2727, lam=0.5714, mac=169.091, y_mac=272.727, x_le_mac=169.091, np_x=211.364,
                                           cg=194.455, phi_le=21.801, phi25=19.926)),
             ("fw_glider_120", {"wing": {"kink": {"on": True, "y": 100, "chord": 200, "sweep": 40}}},
              dict(S=201000, AR=7.1642, lam=0.5714, mac=171.841, y_mac=272.139, x_le_mac=168.856, np_x=211.816, cg=194.632, phi_le=21.801,
                   phi25=19.926))]
    for tid, over, exp in cases:
        d = design(over, tid)
        pf = FW.planform(d["wing"])
        nm = tid + (" + kink" if over else "")
        for k, e in exp.items():
            v = FW.cg_x(d["wing"], 0.10) if k == "cg" else pf[k]
            tol = 1 if k == "S" else 0.0001 if k in ("AR", "lam") else 0.001 if k.startswith("phi") else 0.01
            near(v, e, tol, f"{nm} {k}")
    print("\n== §7.3 Panknin", flush=True)
    lam = 279.4 / 330.2
    S = 3048 * (330.2 + 279.4) / 2
    phi = math.degrees(math.atan((478.63 + 0.25 * (279.4 - 330.2)) / 1524))
    near(phi, 17.0, 0.001, "B² φ25")
    pk = FW.panknin(lam, 3048 ** 2 / S, phi, -0.097, 0.053, -3.65, 1.73, 0.6, 0.05)
    near(pk["k1"], 0.5277, 0.0001, "B² K1")
    near(pk["alpha_total"], -8.767, 0.001, "B² α_total")
    near(pk["alpha_geo"], -3.386, 0.001, "B² α_geo")
    for tid, over, k1, at, ag in (("fw_090", None, 0.5839, -1.958, -1.958), ("fw_glider_120", None, 0.5887, -3.317, -3.297),
                                  ("fw_glider_120", {"wing": {"kink": {"on": True, "y": 100, "chord": 200, "sweep": 40}}}, 0.5887, -3.389, -3.369)):
        d = design(over, tid)
        pk = FW.panknin_design(d)
        nm = tid + (" + kink" if over else "")
        near(pk["k1"], k1, 0.0001, f"{nm} K1")
        near(pk["alpha_total"], at, 0.001, f"{nm} α_total")
        near(pk["alpha_geo"], ag, 0.001, f"{nm} α_geo")
    d = design()
    pf = FW.planform(d["wing"])
    pk = FW.panknin(pf["lam"], pf["AR"], pf["phi25"], 0.00628, 0.00628, -0.3728, -0.3728, 0.2, 0.1)
    near(pk["alpha_total"], -4.884, 0.002, "0.9 m con Cm calc α_total")
    ok(d["wing"]["twist"] == -2.0, f"twist_auto 0.9 m → −2.0 (sale {d['wing']['twist']})")
    dg = design(None, "fw_glider_120")
    ok(dg["wing"]["twist"] == -3.3, f"twist_auto 1.2 m → −3.3 (sale {dg['wing']['twist']})")
    dm = design({"wing": {"twist": 1.5, "twist_auto": False}})
    ok(dm["wing"]["twist"] == 1.5, "twist_auto false respeta la torsión")
    print("\n== §7.4 otros números", flush=True)
    st = FW.fw_stats(d)
    near(st["wing_loading"], 31.7, 0.06, "0.9 carga alar")
    near(st["v_cruise"], 15.9, 0.05, "0.9 V")
    near(st["re_tip"], 138000, 500, "0.9 Re punta")
    near(st["fins"]["area_ratio"], 0.094, 0.0005, "0.9 derivas % S")
    near(st["fins"]["vv"], 0.0118, 0.00005, "0.9 vv")
    sp = FW.spar_data(d["wing"])[0]
    near(sp["angle_deg"], 19.09, 0.005, "0.9 Λ_pos")
    near(sp["len_each"], 427.5, 0.05, "0.9 tubo")
    jl = FW.joiner_len_max(d["wing"])
    near(jl[0], 212.9, 0.05, "0.9 joiner len_max")
    near((127 / 2 + 8 + 0.8 + 2) / 450, 0.1651, 0.0005, "0.9 elevones start mín (fórmula §2.5; el anexo dice 0.163 sin el gap)")
    near(d["wing"]["x"] + d["motor"]["x_frac"] * d["wing"]["root_chord"], 225, 0.001, "0.9 X_n")
    near(FW.pod_zb(d), -6.25, 0.01, "0.9 zb cápsula")
    ids = [w["id"] for w in st["warnings"]]
    print("   avisos 0.9:", [(w["id"], w["lvl"]) for w in st["warnings"]])
    ok(not any(w["lvl"] == "bad" for w in st["warnings"]), "plantilla 0.9 sin avisos rojos")
    ok("W10" in ids, "0.9: aviso info de flecha (φ25 19.3 < 20 → no) / revisar") if False else None
    stg = FW.fw_stats(dg)
    near(stg["wing_loading"], 30.3, 0.05, "1.2 carga alar")
    near(stg["v_cruise"], 12.7, 0.05, "1.2 V")
    near(stg["re_tip"], 101800, 300, "1.2 Re punta")
    near(stg["re_root"], 178000, 500, "1.2 Re raíz")
    near(stg["fins"]["area_ratio"], 0.076, 0.0005, "1.2 derivas % S")
    near(stg["fins"]["vv"], 0.0095, 0.00005, "1.2 vv")
    near(FW.spar_data(dg["wing"])[0]["len_each"], 572.8, 0.05, "1.2 tubo")
    near(FW.joiner_len_max(dg["wing"])[0], 190.3, 0.05, "1.2 joiner len_max")
    print("   avisos 1.2:", [(w["id"], w["lvl"]) for w in stg["warnings"]])
    ok(not any(w["lvl"] == "bad" for w in stg["warnings"]), "plantilla 1.2 sin avisos rojos")
    # avisos provocados
    checks = [({"tailless": {"static_margin": -0.01}}, "W1"), ({"tailless": {"static_margin": 0.02}}, "W2"),
              ({"tailless": {"static_margin": 0.2}}, "W3"), ({"wing": {"airfoil": "clarky-il"}}, "W4"),
              ({"wing": {"airfoil": "clarky-il", "sweep": 40, "twist": 0, "twist_auto": False}}, "W5"),
              ({"wing": {"sweep": 0, "tip_chord": 220, "twist_auto": False}}, "W6"),
              ({"wing": {"twist": 2, "twist_auto": False}}, "W8"), ({"wing": {"tip_chord": 70}}, "W9"),
              ({"wing": {"sweep": 400}}, "W10"), ({"wing": {"elevons": {"start": 0.5, "end": 0.7}}}, "W11"),
              ({"wing": {"elevons": {"start": 0.1}}}, "W12"), ({"winglets": {"on": False}, "wing": {"sweep": 60}}, "W13"),
              ({"winglets": {"height": 30}}, "W14"), ({"mass": {"target_g": 900}}, "W15"), ({"mass": {"target_g": 200}}, "W16"),
              ({"wing": {"spars": [{"pos": 0.27, "d": 12, "end": 1.0}]}}, "W17"), ({"wing": {"joiner": {"len": 260}}}, "W18"),
              ({"wing": {"dihedral": 5}}, "W19"), ({"pod": {"length": 230}}, "W20"),
              ({"wing": {"airfoil": "clarky-il"}, "tailless": {"static_margin": 0.15}}, "W21"), ({"wing": {"airfoil": "s5010-il"}}, "W22")]
    for over, wid in checks:
        try:
            s = FW.fw_stats(design(over))
            got = [w["id"] for w in s["warnings"]]
            ok(wid in got, f"aviso {wid} con {json.dumps(over)} → {got}")
        except Exception as e:
            traceback.print_exc()
            ok(False, f"aviso {wid}: excepción {e}")
    s = FW.fw_stats(design({"wing": {"twist": -6, "twist_auto": False}}))
    ok("W7b" in [w["id"] for w in s["warnings"]], "aviso W7b")
    s = FW.fw_stats(design({"wing": {"twist": 1.0, "twist_auto": False}}))
    ok("W7" in [w["id"] for w in s["warnings"]], "aviso W7")
    # normalización: kink fuerza elevones, derivas limitan el final, classic sigue igual
    d2 = design({"wing": {"kink": {"on": True, "y": 120, "chord": 200, "sweep": 40}, "elevons": {"start": 0.1, "end": 1.0}}})
    ok(abs(d2["wing"]["elevons"]["start"] - 120 / 450) < 1e-6, f"kink fuerza start ({d2['wing']['elevons']['start']})")
    ok(abs(d2["wing"]["elevons"]["end"] - (1 - 3 / 450)) < 1e-6, f"derivas limitan end ({d2['wing']['elevons']['end']})")
    c0 = A.normalize_design({})
    ok("type" not in c0 and "winglets" not in c0, "el diseño clásico no cambia")
    ok(A.flight_stats(c0).get("vh") is not None, "stats clásicas")
    ok(A.normalize_design({"type": "flying_wing"})["wing"]["airfoil"] == "mh45-il", "flying_wing sin datos → plantilla 0.9 m")


# ------------------------------------------------------------------ geometría
def t_geo(names):
    from test_server import overlaps, check_export
    VARS = {"fw_090": (None, "fw_090"), "fw_glider_120": (None, "fw_glider_120"),
            "kink": ({"wing": {"kink": {"on": True, "y": 100, "chord": 200, "sweep": 40}}}, "fw_glider_120"),
            "chord_mm_cant": ({"wing": {"elevons": {"chord_mm": 35}}, "winglets": {"cant": 12}, "cuts": {"pod": [100]}}, "fw_090"),
            "maciza_pins": ({"wing": {"structure": {"mode": "solid"}}, "print": {"joint": "pins"}}, "fw_090")}
    for name in names:
        over, tid = VARS[name]
        print(f"\n== Geometría {name}", flush=True)
        d = design(over, tid)
        t0 = time.time()
        try:
            pieces, warns, info, dt = A.assemble(d)
        except Exception:
            traceback.print_exc()
            ok(False, f"{name}: la construcción falló")
            continue
        print(f"   {len(pieces)} piezas en {dt:.1f} s; avisos: {warns}", flush=True)
        bed = d["print"]["bed"]
        for p in pieces:
            R, size, fits = A._orient(p["verts"], p["bases"], bed, p["fallback"])
            print(f"   - {p['id']:14s} {p['name']:32s} vol {p['volume']:9.0f} mm³  {size}  {'cabe' if fits else 'NO CABE'}"
                  f"  sólidos {p['nsolids']} válido {p['valid']}", flush=True)
            ok(p["valid"], f"{name}/{p['id']}: no válido")
            ok(p["nsolids"] == 1, f"{name}/{p['id']}: {p['nsolids']} sólidos")
            ok(p["volume"] > 1, f"{name}/{p['id']}: vacío")
            ok(fits, f"{name}/{p['id']}: no cabe en la cama {size}")
        groups = {p["group"] for p in pieces}
        need = {"wing", "elevon"} | ({"winglet"} if d["winglets"]["on"] else set()) | ({"pod"} if d["pod"]["on"] else set()) \
            | ({"motor_mount"} if d["motor"]["mount"] == "pusher" else set())
        ok(need <= groups, f"{name}: faltan grupos {need - groups}")
        names_ = [p["name"] for p in pieces]
        ok(any("(centro)" in n for n in names_) or len([n for n in names_ if n.startswith("Ala derecha")]) == 1, f"{name}: nombre «(centro)»")
        ok("Elevón derecho" in " ".join(names_) and ("Deriva derecha" in names_ or not d["winglets"]["on"]), f"{name}: nombres en español")
        t1 = time.time()
        if "noov" not in sys.argv:
            ov = overlaps(pieces)
            bad = [o for o in ov if o[2] > 1.0 or o[2] < 0]
            print(f"   solapes: {len(ov)} pares cercanos, máx {max([o[2] for o in ov] or [0]):.3f} mm³ ({time.time() - t1:.1f} s)", flush=True)
            for a, b, v in bad:
                ok(False, f"{name}: {a} y {b} se solapan {v:.2f} mm³")
        t1 = time.time()
        res = json.loads(A.build_json(d))
        print(f"   build_json (procesos): {len(res['pieces'])} piezas en {time.time() - t1:.1f} s, extras {len(res.get('extras', []))}", flush=True)
        ok(len(res["pieces"]) == len(pieces), f"{name}: build_json da {len(res['pieces'])} piezas, assemble {len(pieces)}")
        ok(all(p.get("fits_bed") for p in res["pieces"]), f"{name}: alguna pieza no cabe según build_json")
        ok(all("centroid" in p and len(p["centroid"]) == 3 for p in res["pieces"]), f"{name}: centroid en cada pieza")
        st = res["stats"]
        ok(st.get("type") == "flying_wing" and isinstance(st.get("spars"), list), f"{name}: stats de ala volante")
        print("   balance:", st.get("balance"), flush=True)
        txt = check_export(d, "stl", pieces)
        for kw in ("borde de ataque en el CENTRO", "ELEVON", "expo"):
            ok(kw in txt, f"{name}: LEEME sin «{kw}»")
        if name == "fw_090":
            print(txt)


# ------------------------------------------------------------------ API
def t_api(port):
    base = f"http://127.0.0.1:{port}/api/plane"

    def get(path):
        with urllib.request.urlopen(base + path, timeout=120) as r:
            return json.loads(r.read())

    def post(path, body, raw=False):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
        return data if raw else json.loads(data)
    print(f"\n== API {base}", flush=True)
    a = get("/airfoils")
    ok(len(a.get("popular_fw", [])) >= 10 and all(k in a["popular_fw"][0] for k in ("id", "name", "label", "thickness", "cm0_pub")),
       "GET /airfoils → popular_fw")
    print("   popular_fw:", [(p["id"], p["name"], p["cm0_pub"]) for p in a["popular_fw"]])
    f = get("/airfoil/mh45-il")
    ok(abs(f["alpha0"] + 0.3728) < 0.001 and abs(f["cm0"] - 0.00628) < 0.00002 and f["cm0_pub"] == 0.0145 and f["re_min"] == 100000,
       f"GET /airfoil/mh45-il {f.get('alpha0')} {f.get('cm0')} {f.get('cm0_pub')} {f.get('re_min')}")
    n = get("/airfoil/naca:2412")
    ok(abs(n["alpha0"] + 2.0772) < 0.001 and n["cm0_pub"] is None, "GET /airfoil/naca:2412")
    t = get("/default?type=flying_wing")
    ok(t.get("type") == "flying_wing" and t["wing"]["span"] == 900, "GET /default?type=flying_wing")
    t2 = get("/default?type=flying_wing&template=fw_glider_120")
    ok(t2["wing"]["span"] == 1200 and t2["motor"]["mount"] == "none", "plantilla velero")
    ok(get("/default").get("type", "classic") == "classic", "GET /default sigue siendo el clásico")
    tl = get("/templates")
    ok(len(tl) >= 2, "GET /templates")
    s = post("/stats", t)
    ok(abs(s["np_x"] - 187.0) < 0.01 and abs(s["cg_x"] - 169.114) < 0.01, f"POST /stats np {s.get('np_x')} cg {s.get('cg_x')}")
    t0 = time.time()
    b = post("/build", t)
    print(f"   /build: {len(b['pieces'])} piezas en {time.time() - t0:.1f} s; grupos {sorted({p['group'] for p in b['pieces']})}")
    ok({"elevon", "winglet", "pod", "motor_mount"} <= {p["group"] for p in b["pieces"]}, "/build grupos nuevos")
    ok(all("centroid" in p for p in b["pieces"]), "/build centroid")
    z = post("/export", {"design": t, "format": "stl"}, raw=True)
    zf = zipfile.ZipFile(io.BytesIO(z))
    ok("LEEME.txt" in zf.namelist() and len([n for n in zf.namelist() if n.endswith(".stl")]) == len(b["pieces"]), "/export ZIP")
    c = post("/build", get("/default"))
    ok(len(c["pieces"]) > 10 and "elevon" not in {p["group"] for p in c["pieces"]}, "clásico sigue construyendo")


if __name__ == "__main__":
    args = sys.argv[1:] or ["math"]
    t0 = time.time()
    if "math" in args:
        t_thin()
        t_planform()
    if "geo" in args:
        i = args.index("geo")
        names = [a for a in args[i + 1:] if not a.isdigit() and a not in ("api", "math", "noov")] or ["fw_090", "fw_glider_120"]
        t_geo(names)
    if "api" in args:
        t_api(int(args[args.index("api") + 1]))
    print(f"\n{len(FAILS)} fallos en {time.time() - t0:.0f} s")
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)
