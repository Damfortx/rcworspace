"""Pruebas del ANEXO 3 (servidor): mandos como lista (alerón, flap, flaperón, elevón, spoiler), huecos de servo con canal del cable,
tipos de refuerzo (macizo, piel + costillas, esqueleto, geodésico) y de larguero (tubo, varilla, pletina, impreso).

Uso (cualquier carpeta):  .venv/bin/python test_ctx.py [geo] [api PUERTO] [variante ...]
  geo  → cada variante en su propio proceso (3 a la vez, 2 procesos de construcción cada una):
         /build en paralelo (aircraft_build) → campos, features, info, extras, avisos, simetría, postura en la cama;
         la misma geometría construida en el proceso (aircraft.assemble) → sólidos válidos y de una pieza, solapes entre piezas,
         hueco de servo vacío y SIN atravesar la piel, canal del cable abierto, rebaje del spoiler, ranura de la pletina;
         exportación ZIP (STL orientados + LEEME).
  api  → la API en una instancia de prueba (p. ej. 8035).
"""
import io, json, math, os, subprocess, sys, time, traceback, urllib.error, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..'))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

FAILS = []
CTRL_GROUPS = ("aileron", "flap", "flaperon", "elevon", "spoiler", "elevator", "rudder")
FEAT_KINDS = ("rib", "spar", "joint", "socket", "hole", "firewall", "hinge")


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("   FALLO:", msg, flush=True)
    return cond


def J(x):
    return json.loads(json.dumps(x))


TR = {"name": "Entrenador", "cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
S9 = {"on": True, "size": "9g", "at": 0.5}
S5 = {"on": True, "size": "5g", "at": 0.5}
SMG = {"on": True, "size": "mg90", "at": 0.5}


def tr(over):
    from mech3d import aircraft as A
    return A._merge(J(TR), over)


def fwt(over):
    from mech3d import aircraft as A, aircraft_fw as FW
    return A._merge(FW.template("fw_090"), over)


# expect: grupos que deben aparecer, nombres, nº de huecos de servo (lado derecho), textos de aviso, extras...
VARIANTS = {
    "cls_shell_alerón_flap": (lambda: tr({"wing": {"controls": [
        {"id": "c1", "type": "flap", "start": 0.08, "end": 0.45, "hinge": 0.72, "servo": S9},
        {"id": "c2", "type": "aileron", "start": 0.45, "end": 0.95, "hinge": 0.75, "servo": S9}]}}),
        {"groups": {"flap", "aileron"}, "names": ["Flap derecho 1", "Flap izquierdo 2", "Alerón derecho 1", "Alerón izquierdo 2"],
         "servos": 2, "changed": {"wing"}}),
    "cls_solid_flaperón_pletina": (lambda: tr({"wing": {"structure": {"mode": "solid"}, "spars": [{"pos": 0.3, "d": 2, "kind": "strip"}],
                                                        "controls": [{"id": "f", "type": "flaperon", "start": 0.12, "end": 0.95, "servo": SMG}]},
                                               "htail": {"elevator": {"servo": S5}}}),
        {"groups": {"flaperon"}, "names": ["Flaperón derecho 1", "Flaperón izquierdo 3"], "servos": 1, "tail_servo": True,
         "extras": ["Pletina de carbono"], "changed": {"wing", "htail"}}),
    "cls_esqueleto": (lambda: tr({"wing": {"structure": {"mode": "skeleton"}, "spars": [{"pos": 0.28, "d": 6, "kind": "rod"}],
                                           "controls": [{"id": "a", "type": "aileron", "start": 0.5, "end": 0.95, "servo": S9},
                                                        {"id": "b", "type": "flap", "start": 0.1, "end": 0.48, "hinge": 0.72, "servo": S5}]},
                                  "htail": {"structure": {"mode": "skeleton"}}}),
        {"groups": {"aileron", "flap"}, "servos": 2, "mode": "skeleton", "extras": ["Varilla de carbono"], "changed": {"wing", "htail"}}),
    "cls_geodésica_spoiler_impresa": (lambda: tr({"wing": {"structure": {"mode": "geodesic"}, "spars": [{"pos": 0.28, "d": 4, "kind": "printed"}],
                                                           "controls": [{"id": "a", "type": "aileron", "start": 0.5, "end": 0.95},
                                                                        {"id": "s", "type": "spoiler", "start": 0.2, "end": 0.45, "hinge": 0.4,
                                                                         "servo": S5}]}}),
        {"groups": {"aileron", "spoiler"}, "names": ["Spoiler derecho 1", "Spoiler izquierdo 2"], "servos": 1, "mode": "geodesic",
         "no_wing_extras": True, "changed": {"wing"}}),
    "fw_piel_spoiler": (lambda: fwt({"wing": {"controls": [{"id": "e", "type": "elevon", "start": 0.17, "end": 0.96, "hinge": 0.78, "servo": S9},
                                                           {"id": "s", "type": "spoiler", "start": 0.25, "end": 0.5, "hinge": 0.4}]}}),
        {"groups": {"elevon", "spoiler"}, "servos": 1, "changed": "all"}),
    "fw_macizo": (lambda: fwt({"wing": {"structure": {"mode": "solid"}, "controls": [{"id": "e", "type": "elevon", "start": 0.2, "end": 0.96,
                                                                                    "servo": S5}]}}),
        {"groups": {"elevon"}, "servos": 1, "changed": "all"}),
    "fw_esqueleto": (lambda: fwt({"wing": {"structure": {"mode": "skeleton"}, "controls": [{"id": "e", "type": "elevon", "start": 0.17, "end": 0.96,
                                                                                          "hinge": 0.78, "servo": S9}]}}),
        {"groups": {"elevon"}, "servos": 1, "mode": "skeleton", "changed": "all"}),
    "fw_geodésica_flap": (lambda: fwt({"wing": {"structure": {"mode": "geodesic"}, "controls": [
        {"id": "f", "type": "flap", "start": 0.2, "end": 0.45, "hinge": 0.78},
        {"id": "e", "type": "elevon", "start": 0.45, "end": 0.96, "hinge": 0.78, "servo": S9}]}}),
        {"groups": {"flap", "elevon"}, "servos": 1, "mode": "geodesic", "warn": ["flap en un ala volante"], "stats_warn": "W23", "changed": "all"}),
    "solape": (lambda: tr({"wing": {"controls": [
        {"id": "a1", "type": "aileron", "start": 0.45, "end": 0.95},
        {"id": "f1", "type": "flap", "start": 0.2, "end": 0.6, "hinge": 0.72},
        {"id": "a2", "type": "aileron", "start": 0.5, "end": 0.7},
        {"id": "s1", "type": "spoiler", "start": 0.2, "end": 0.5},
        {"id": "s2", "type": "spoiler", "start": 0.3, "end": 0.4}]}}),
        {"groups": {"aileron", "flap", "spoiler"}, "warn": ["se recortó", "no se genera"], "servos": 0,
         "controls": {"a1": (225, 475), "f1": (100, 225), "s1": (100, 250)}, "absent": ["a2", "s2"], "changed": {"wing"}}),
    "servo_perfil_fino": (lambda: tr({"wing": {"airfoil": "naca:2408", "controls": [
        {"id": "a", "type": "aileron", "start": 0.5, "end": 0.95, "servo": S9},
        {"id": "f", "type": "flap", "start": 0.1, "end": 0.45, "hinge": 0.7, "servo": S5}]}}),
        {"groups": {"aileron", "flap"}, "servos": 2, "thin": True, "changed": {"wing"}}),
    # diseño viejo (alerones sin lista) con servo en el alerón, pletina + varilla en ala hueca y servo del timón de dirección
    "cls_pletina_hueca_timón": (lambda: tr({"wing": {"spars": [{"pos": 0.25, "d": 3, "kind": "strip"}, {"pos": 0.55, "d": 4, "kind": "rod"}],
                                                     "ailerons": {"servo": S9}},
                                            "vtail": {"rudder": {"servo": S5}}}),
        {"groups": {"aileron"}, "names": ["Alerón derecho 1", "Alerón izquierdo 2"], "servos": 1, "vtail_servo": True,
         "extras": ["Pletina de carbono", "Varilla de carbono"], "changed": {"wing", "vtail"}}),
}
# compatibilidad: la lista equivalente a los alerones / elevones de antes debe dar EXACTAMENTE las mismas piezas
COMPAT = {
    "compat_clásico": (lambda: J(TR), lambda: tr({"wing": {"controls": [{"type": "aileron", "start": 0.45, "end": 0.95, "hinge": 0.75, "gap": 0.8}]}})),
    "compat_ala_volante": (lambda: fwt({}), lambda: fwt({"wing": {"controls": [{"type": "elevon", "start": 0.17, "end": 0.96, "hinge": 0.78,
                                                                               "gap": 0.8}]}})),
}


# ------------------------------------------------------------------------------------------------------------ comprobaciones
def arr(mesh):
    import numpy as np
    return np.asarray(mesh["v"], float).reshape(-1, 3), np.asarray(mesh["i"], int).reshape(-1, 3)


def check_build(name, d, r, exp):
    import numpy as np
    import test_v2 as V2
    bed = d["print"]["bed"]
    ids = {p["id"]: p for p in r["pieces"]}
    names = {p["name"] for p in r["pieces"]}
    groups = {p["group"] for p in r["pieces"]}
    ok(len(ids) == len(r["pieces"]), f"{name}: ids repetidos")
    ok(exp["groups"] <= groups, f"{name}: faltan grupos {exp['groups'] - groups}")
    for nm in exp.get("names", []):
        ok(nm in names, f"{name}: falta la pieza «{nm}» ({sorted(names)})")
    for p in r["pieces"]:
        pid = p["id"]
        for k in ("id", "name", "group", "mesh", "bbox", "volume", "mass_g", "print_size", "fits_bed", "warn", "features", "info",
                  "print_matrix", "centroid", "explode"):
            ok(k in p, f"{name}/{pid}: falta {k}")
        V, T = arr(p["mesh"])
        ok(len(T) > 10 and T.max() < len(V), f"{name}/{pid}: malla incoherente")
        ok(not p["warn"], f"{name}/{pid}: avisos de la pieza {p['warn']}")
        ok(p["fits_bed"], f"{name}/{pid}: no cabe en la cama {p['print_size']}")
        V2.check_matrix(p, bed, name)
        lo, hi = np.asarray(p["bbox"][0]), np.asarray(p["bbox"][1])
        kinds = {}
        for f in p["features"]:
            ok(f["kind"] in FEAT_KINDS, f"{name}/{pid}: feature rara {f['kind']}")
            FV, FT = arr(f["mesh"])
            ok(len(FT) > 0 and FT.max() < len(FV), f"{name}/{pid}: malla de feature {f['kind']} incoherente")
            if len(FV):
                ok((FV.min(0) >= lo - 2.6).all() and (FV.max(0) <= hi + 2.6).all(),
                   f"{name}/{pid}: feature {f['kind']} fuera de la pieza ({np.round(FV.min(0), 1)}–{np.round(FV.max(0), 1)} vs {lo}–{hi})")
            kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
            if f.get("diagonal"):
                kinds["_diag"] = kinds.get("_diag", 0) + 1
            if f.get("servo"):
                kinds["_servo"] = kinds.get("_servo", 0) + 1
            if f.get("cable"):
                kinds["_cable"] = kinds.get("_cable", 0) + 1
        p["_kinds"] = kinds
        info = p["info"]
        for k in ("dims", "print_size", "volume", "mass_g", "material", "wall", "ribs", "rib_stations", "spars", "joints", "orientation",
                  "print_min", "notes"):
            ok(k in info, f"{name}/{pid}: info sin {k}")
        for j in info["joints"]:
            ok(j["with"] in names, f"{name}/{pid}: junta con «{j['with']}» que no existe")
        g = p["group"]
        if g in CTRL_GROUPS:
            ok(kinds.get("hinge", 0) >= 1, f"{name}/{pid}: mando sin feature «hinge»")
            ok(any(j["kind"] == "bisagra" for j in info["joints"]), f"{name}/{pid}: mando sin junta «bisagra» en la ficha")
            if g in ("aileron", "flap", "flaperon", "elevon", "spoiler") and name != "solape":
                ok((info.get("control") or {}).get("type") == g, f"{name}/{pid}: info.control {info.get('control')}")
        if g == "wing" and not pid.endswith("_key"):
            mode = exp.get("mode")
            if mode == "skeleton":
                ok(kinds.get("rib", 0) >= 1 and kinds.get("spar", 0) >= 2, f"{name}/{pid}: esqueleto sin costillas/bordes {kinds}")
                ok(any("Esqueleto" in n for n in info["notes"]), f"{name}/{pid}: la ficha no dice que es esqueleto")
            if mode == "geodesic":
                ok(kinds.get("_diag", 0) >= 2, f"{name}/{pid}: geodésica sin costillas en diagonal {kinds}")
        if "_L" in pid and pid.replace("_L", "_R") in ids:
            q = ids[pid.replace("_L", "_R")]
            ok(abs(p["mass_g"] - q["mass_g"]) < 0.05 and abs(p["centroid"][1] + q["centroid"][1]) < 0.05, f"{name}/{pid}: no es el espejo de la derecha")
    # huecos de servo: feature «hole» con servo + canal, y la ficha lo dice
    right = [p for p in r["pieces"] if p["group"] in ("wing", "htail") and "_L" not in p["id"] and not p["id"].endswith("_key")]
    nserv = sum(p["_kinds"].get("_servo", 0) for p in right if p["group"] == "wing")
    nfull = sum(len(p["info"].get("servos") or []) for p in right if p["group"] == "wing")
    want = exp.get("servos", 0)
    ok(nfull == want, f"{name}: {nfull} huecos de servo en la ficha del ala derecha, se esperaban {want}")
    ok(nserv >= want, f"{name}: {nserv} features de hueco de servo, se esperaban ≥ {want}")
    if want:
        ok(any(p["_kinds"].get("_cable", 0) for p in right), f"{name}: sin canal del cable en las features")
        ok(any("Hueco de servo" in n for p in right for n in p["info"]["notes"]), f"{name}: la ficha no habla del hueco de servo")
    if exp.get("tail_servo"):
        ok(any(p["info"].get("servos") for p in right if p["group"] == "htail"), f"{name}: sin hueco de servo en el estabilizador")
    if exp.get("vtail_servo"):
        ok(any(p["info"].get("servos") for p in r["pieces"] if p["group"] == "vtail"), f"{name}: sin hueco de servo en la deriva")
    for p in r["pieces"]:
        for s in p["info"].get("servos") or []:
            print(f"   servo {s['size']} en {p['id']}: {s['depth']} mm de hondo, sobresale {s['protrude']} mm, {s['at']}, canal {s['channel']}", flush=True)
    # avisos
    allw = " | ".join(r["warnings"])
    for w in exp.get("warn", []):
        ok(w in allw, f"{name}: falta el aviso «{w}» ({r['warnings']})")
    if exp.get("stats_warn"):
        ok(any(w.get("id") == exp["stats_warn"] for w in r["stats"].get("warnings", [])), f"{name}: stats sin {exp['stats_warn']}")
    # mandos como se construyeron (recortes)
    ctl = {c["id"]: c for c in (r["stats"].get("controls") or {}).get("wing", [])}
    for cid, (a, b) in (exp.get("controls") or {}).items():
        c = ctl.get(cid)
        ok(c is not None and abs(c["start_mm"] - a) < 1.5 and abs(c["end_mm"] - b) < 1.5, f"{name}: mando {cid} = {c}, se esperaba {a}–{b} mm")
    for cid in exp.get("absent", []):
        ok(cid not in ctl, f"{name}: el mando {cid} debía quitarse por solaparse")
    # extras: sólo lo que se compra
    exn = [e["name"] for e in r["extras"]]
    for w in exp.get("extras", []):
        ok(any(w in n for n in exn), f"{name}: falta el extra «{w}» ({exn})")
    if exp.get("no_wing_extras"):
        ok(not any(e["group"] == "wing" and e["kind"] == "rod" for e in r["extras"]), f"{name}: la viga impresa no debe salir en la compra ({exn})")
    for e in r["extras"]:
        EV, ET = arr(e["mesh"])
        ok(len(ET) and ET.max() < len(EV), f"{name}: malla del extra {e['name']}")
    return ids


def _sample_box(P8, n=5, shrink=0.25):
    """Puntos dentro de un hexaedro (esquinas de aircraft_ctx._box_frame): interpolación trilineal."""
    import numpy as np
    P = np.asarray(P8, float)
    a0, a1, a2, a3, b0, b1, b2, b3 = P
    out = []
    g = np.linspace(shrink, 1 - shrink, n)
    for w in g:
        q = [a0 + (b0 - a0) * w, a1 + (b1 - a1) * w, a2 + (b2 - a2) * w, a3 + (b3 - a3) * w]
        for u in g:
            lo = q[0] + (q[1] - q[0]) * u
            up = q[3] + (q[2] - q[3]) * u
            for v in g:
                out.append(lo + (up - lo) * v)
    return np.array(out)


def check_geometry(name, d, exp):
    """Misma geometría en este proceso: sólidos, solapes, hueco del servo, canal, spoiler, pletina."""
    import numpy as np
    from mech3d import aircraft as A, aircraft_ctx as C
    import test_server as TS
    t0 = time.time()
    pieces, warns, info, dt = A.assemble(d)
    print(f"   en proceso: {len(pieces)} piezas en {dt:.1f} s", flush=True)
    for p in pieces:
        ok(p["valid"], f"{name}/{p['id']}: sólido no válido")
        ok(p["nsolids"] == 1, f"{name}/{p['id']}: {p['nsolids']} sólidos")
        ok(p["volume"] > 1, f"{name}/{p['id']}: vacío")
    ch = exp.get("changed")
    W = {"wing", "aileron", "flap", "flaperon", "elevon", "spoiler"}
    if ch != "all":
        W |= {"htail", "elevator"} if "htail" in ch else set()
        W |= {"vtail", "rudder"} if "vtail" in ch else set()
    sel = pieces if ch == "all" else [p for p in pieces if p["group"] in W]
    rest = [] if ch == "all" else [p for p in pieces if p["group"] not in W]
    t1 = time.time()
    ov = TS.overlaps(sel)
    # piezas cambiadas contra el resto (fuselaje, cola) sólo si sus cajas se tocan
    for a in sel:
        for b in rest:
            if A._bb_overlap(a["shape"], b["shape"], 0.0):
                ov += [o for o in TS.overlaps([a, b])]
    worst = max([o[2] for o in ov] or [0])
    print(f"   solapes: {len(ov)} pares cercanos, máx {worst:.3f} mm³ ({time.time() - t1:.0f} s)", flush=True)
    for a, b, v in ov:
        ok(0 <= v <= 1.0, f"{name}: {a} y {b} se solapan {v:.2f} mm³")
    byid = {p["id"]: p for p in pieces}
    # hueco del servo vacío, techo cerrado (no atraviesa la piel) y canal abierto
    for p in pieces:
        fx = p.get("fx")
        if not fx or fx.get("type") != "surf" or "_L" in p["id"] or p.get("ctrl_piece") or p["id"].endswith("_key"):
            continue
        surf = fx["surf"]
        s0, s1 = p["span"]
        for c in fx.get("ctrls") or []:
            m = c.get("servo_meta")
            if not m or not (s0 - 0.5 <= m["y"] <= s1 + 0.5):
                continue
            P = _sample_box(m["box"], 4, 0.15)
            inside = TS._inside_many(p["shape"], P)
            ok(inside.sum() == 0, f"{name}/{p['id']}: el hueco del servo de {c['label']} tiene material dentro ({inside.sum()} puntos)")
            O, ex, ey, ez = C._frame(surf)
            X_f, X_b, g_c, Ls, n_l, n_top = m["pocket"]
            pts_top, pts_ceil = [], []
            for X in np.linspace(X_f + 1, X_b - 1, 4):
                for g in np.linspace(g_c - Ls / 2 + 1, g_c + Ls / 2 - 1, 4):
                    s = g * (1 if surf.vert else math.cos(surf.dih))
                    (ux, un), _ = C._curves(surf, s)
                    nu = float(np.interp(X, ux, un))
                    pts_top.append(O + X * ex + g * ey + (nu - 0.25) * ez)
                    pts_ceil.append(O + X * ex + g * ey + (n_top + 0.3) * ez)
            top_in = TS._inside_many(p["shape"], np.array(pts_top))
            ceil_in = TS._inside_many(p["shape"], np.array(pts_ceil))
            ok(ceil_in.mean() > 0.9, f"{name}/{p['id']}: el hueco del servo no tiene techo ({ceil_in.mean() * 100:.0f} % de puntos con material)")
            if fx.get("mode") != "skeleton":
                ok(top_in.mean() > 0.9, f"{name}/{p['id']}: el hueco del servo atraviesa la piel ({top_in.mean() * 100:.0f} % de la piel intacta)")
            if exp.get("thin"):
                print(f"   perfil fino: hueco {m['size']} de {m['depth']} mm (sobresale {m['protrude']} mm); piel intacta "
                      f"{top_in.mean() * 100:.0f} %", flush=True)
            # canal: puntos del eje (lejos de los extremos) sin material en ninguna pieza del ala
            for a, b, r in m.get("channel", []):
                a, b = np.asarray(a), np.asarray(b)
                Q = np.array([a + (b - a) * k for k in np.linspace(0.12, 0.88, 12)])
                hit = np.zeros(len(Q), bool)
                for q in pieces:
                    if q["group"] in ("wing",) and A._bb_overlap(q["shape"], A._box(Q.min(0) - 1, Q.max(0) + 1), 0.0):
                        hit |= TS._inside_many(q["shape"], Q)
                ok(hit.sum() == 0, f"{name}: el canal del cable de {c['label']} está tapado ({hit.sum()} de {len(Q)} puntos)")
    # spoiler: debajo de la tapa queda el rebaje (no hay material del ala entre la tapa y el fondo)
    for p in pieces:
        if p["group"] == "spoiler" and "_L" not in p["id"]:
            bb = p["shape"].bounding_box()
            ok(bb.max.Z - bb.min.Z < 12, f"{name}/{p['id']}: tapa del spoiler demasiado alta")
    # pletina: la ranura está vacía en todas las piezas del ala
    for p in pieces:
        fx = p.get("fx")
        if not fx or fx.get("type") != "surf" or "_L" in p["id"] or p.get("ctrl_piece") or p["id"].endswith("_key"):
            continue
        for h in fx["holes"]:
            m = getattr(h, "spar_m3d", None)
            if m:
                a, b = np.asarray(m["a"]), np.asarray(m["b"])
                Q = np.array([a + (b - a) * k for k in np.linspace(0.05, 0.95, 30)])
                ok(TS._inside_many(p["shape"], Q).sum() == 0, f"{name}/{p['id']}: la ranura de la pletina tiene material")
        for t in fx["tubes"]:
            m = getattr(t, "spar_m3d", None)
            if m and m.get("web") and fx.get("mode") in ("shell", "geodesic"):
                s0, s1 = p["void"]
                a, b = np.asarray(m["a"]), np.asarray(m["b"])
                ks = [(s - a[1]) / (b[1] - a[1]) for s in np.linspace(s0 + 2, s1 - 2, 8)]
                Q = np.array([a + (b - a) * k for k in ks if 0 < k < 1])
                if len(Q):
                    ok(TS._inside_many(p["shape"], Q).mean() > 0.7, f"{name}/{p['id']}: la viga impresa no tiene alma")
    return pieces


def run_one(name):
    os.environ.setdefault("MECH3D_PLANE_WORKERS", "2")
    from mech3d import aircraft as A, aircraft_build as B
    import test_v2 as V2
    t0 = time.time()
    if name in COMPAT:
        old, new = COMPAT[name]
        ra = json.loads(B.build_json(A.normalize_design(old())))
        rb = json.loads(B.build_json(A.normalize_design(new())))
        sa = {p["id"]: (p["name"], p["group"], p["volume"], p["mass_g"], p["bbox"], p["print_size"]) for p in ra["pieces"]}
        sb = {p["id"]: (p["name"], p["group"], p["volume"], p["mass_g"], p["bbox"], p["print_size"]) for p in rb["pieces"]}
        ok(set(sa) == set(sb), f"{name}: piezas distintas {sorted(set(sa) ^ set(sb))}")
        diff = [k for k in sa if k in sb and sa[k] != sb[k]]
        ok(not diff, f"{name}: piezas que cambian con la lista equivalente: {diff[:6]}")
        ok(ra["warnings"] == rb["warnings"], f"{name}: avisos distintos {ra['warnings']} / {rb['warnings']}")
        ok(sorted(e["name"] for e in ra["extras"]) == sorted(e["name"] for e in rb["extras"]), f"{name}: extras distintos")
        print(f"   {len(sa)} piezas, iguales: {not diff and set(sa) == set(sb)} ({time.time() - t0:.0f} s)", flush=True)
        return
    mk, exp = VARIANTS[name]
    d = A.normalize_design(mk())
    t1 = time.time()
    r = json.loads(B.build_json(d))
    st = r["stats"]
    print(f"   /build: {len(r['pieces'])} piezas en {time.time() - t1:.1f} s, peso {st['print_mass_g']} g, carga {os.getloadavg()[0]:.0f}; "
          f"avisos {r['warnings']}", flush=True)
    print("   mandos:", json.dumps(st.get("controls"), ensure_ascii=False), flush=True)
    check_build(name, d, r, exp)
    if exp.get("mode") == "skeleton":
        ref = json.loads(B.build_json(A.normalize_design(A._merge(mk(), {"wing": {"structure": {"mode": "shell"}}}))))
        mw = lambda rr: sum(p["mass_g"] for p in rr["pieces"] if p["group"] == "wing")
        print(f"   ala en esqueleto {mw(r):.0f} g frente a piel + costillas {mw(ref):.0f} g", flush=True)
        ok(mw(r) < 0.8 * mw(ref), f"{name}: el esqueleto no aligera el ala ({mw(r):.0f} g vs {mw(ref):.0f} g)")
    check_geometry(name, d, exp)
    t1 = time.time()
    data = B.export_zip(d, "stl")
    txt = V2.check_zip(name, d, r, data)
    print(f"   exportar: {len(data) // 1024} KB en {time.time() - t1:.1f} s", flush=True)
    if exp.get("servos"):
        ok("Servos" in txt, f"{name}: el LEEME no habla de los servos")
    if "Pletina de carbono" in exp.get("extras", []):
        ok("pletina" in txt.lower(), f"{name}: el LEEME no habla de la pletina")
    if name.startswith("cls_shell"):
        print("   --- LEEME (pegado) ---\n" + "\n".join("   | " + l for l in txt.splitlines() if l.strip().startswith(("4)", "1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.", "10.", "11."))), flush=True)
    print(f"   total {time.time() - t0:.0f} s", flush=True)


# ------------------------------------------------------------------------------------------------------------ API
def api(port):
    base = f"http://127.0.0.1:{port}"

    def http(method, path, body=None, timeout=600):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as rr:
                return rr.status, rr.headers, rr.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()
    print(f"\n== API {base}", flush=True)
    s, h, b = http("GET", "/api/plane/default")
    ok(s == 200 and json.loads(b)["wing"]["ailerons"]["on"], "/default")
    des = VARIANTS["cls_shell_alerón_flap"][0]()
    t0 = time.time()
    s, h, b = http("POST", "/api/plane/build", des)
    ok(s == 200, f"/build con lista de mandos → {s} {b[:300]}")
    if s == 200:
        r = json.loads(b)
        print(f"   /build: {len(r['pieces'])} piezas en {time.time() - t0:.1f} s; grupos {sorted({p['group'] for p in r['pieces']})}", flush=True)
        ok({"flap", "aileron"} <= {p["group"] for p in r["pieces"]}, "/build sin flaps/alerones")
        ok("controls" in r["stats"], "/build sin stats.controls")
    fwd = VARIANTS["fw_geodésica_flap"][0]()
    s, h, b = http("POST", "/api/plane/stats", fwd)
    ok(s == 200 and any(w["id"] == "W23" for w in json.loads(b)["warnings"]), f"/stats ala volante con flap → W23 ({s})")
    s, h, b = http("POST", "/api/plane/build", {"wing": {"controls": [{"type": "nada", "start": "x"}, 7]}})
    ok(s == 200, f"/build con mandos raros → {s} {b[:200]}")
    s, h, b = http("POST", "/api/plane/build", {"wing": {"controls": "no"}})
    ok(s == 200, f"/build con controls no-lista → {s}")
    s, h, b = http("POST", "/api/plane/export", {"design": des, "format": "stl"})
    ok(s == 200 and h.get("Content-Type", "").startswith("application/zip"), f"/export → {s}")
    if s == 200:
        z = zipfile.ZipFile(io.BytesIO(b))
        txt = z.read("LEEME.txt").decode()
        ok("Flaps" in txt and "Servos" in txt, "LEEME de /export sin flaps / servos")
        print(f"   /export: {len(z.namelist())} archivos", flush=True)


# ------------------------------------------------------------------------------------------------------------ main
if __name__ == "__main__":
    args = sys.argv[1:] or ["geo"]
    if args[0] == "one":
        print(f"\n== {args[1]}", flush=True)
        try:
            run_one(args[1])
        except Exception:
            traceback.print_exc()
            ok(False, f"{args[1]}: la prueba falló con una excepción")
        print("RESULT " + json.dumps(FAILS, ensure_ascii=False), flush=True)
        sys.exit(0)
    t0 = time.time()
    if "geo" in args:
        names = [a for a in args if a in VARIANTS or a in COMPAT] or list(COMPAT) + list(VARIANTS)
        par = int(os.environ.get("CTX_PAR", "3"))
        procs, logs = [], {}
        todo = list(names)
        env = dict(os.environ, MECH3D_PLANE_WORKERS=os.environ.get("MECH3D_PLANE_WORKERS", "2"))
        while todo or procs:
            while todo and len(procs) < par:
                n = todo.pop(0)
                pr = subprocess.Popen([sys.executable, os.path.abspath(__file__), "one", n], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True)
                procs.append((n, pr))
            time.sleep(1.0)
            for n, pr in list(procs):
                if pr.poll() is not None:
                    out = pr.stdout.read()
                    logs[n] = out
                    procs.remove((n, pr))
                    print(out.replace("RESULT ", "   resultado: ") if len(out) < 20000 else out[-20000:], flush=True)
                    for l in out.splitlines():
                        if l.startswith("RESULT "):
                            FAILS.extend(json.loads(l[7:]))
    if "api" in args:
        api(int(args[args.index("api") + 1]))
    print(f"\n{len(FAILS)} fallos en {time.time() - t0:.0f} s")
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)
