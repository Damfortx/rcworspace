"""Pruebas de los cuerpos v3 (mech3d/aircraft_body.py): fuselajes, cabinas, carenados, góndolas, turbina, tren, flotadores, montantes, tubos.

  nice -n 15 .venv/bin/python docs/avion/tests/test_v3_body.py                 # todos los casos (reparte con --part i/n)
  … test_v3_body.py sport jet_edf  [--img carpeta] [--fast]                    # casos sueltos; --img: vistas PNG; --fast: sin solapes
Por pieza: sólido único y válido, cabe en la cama, tamaño razonable. Por avión: parejas de piezas con solape < 1 mm³, pared del fuselaje
con el grosor pedido (rayos), holgura de las espigas, alas con sus huecos. No necesita servidor.
"""
import json, math, os, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np
from mech3d import aircraft as A, aircraft_body as B, aircraft_build as AB


def design(kind, span=1000, wing=None, **kw):
    """Diseño de prueba con las proporciones por defecto del tipo."""
    r = B.kinds()[kind]
    df = r["defaults"]
    L = df["length"] * span
    W, H = r.get("width_mm") or df["width"] * L, df["height"] * L
    cr = 0.19 * span
    d = {"wing": {"span": span, "root_chord": cr, "tip_chord": 0.75 * cr, "x": df["wing_x"] * L, "z": df["wing_z"] * H, "sweep": 8, "dihedral": 3, "twist": 0},
         "fuselage": {"kind": kind, "length": L, "width": W, "height": H, "nose": df["nose"] * L,
                      "hatch": {"on": r["hatch"]["on"], "x0": r["hatch"]["x0"] * L, "len": r["hatch"]["len"] * L}}}
    boom = kind in ("pod_boom", "twin_boom")
    tx = L * 0.86 if not boom else (r.get("boom") or r["booms"])["x1"] * span - 0.13 * span
    d["htail"] = {"x": tx, "z": df["tail_z"] * H, "span": 0.36 * span, "root_chord": 0.11 * span, "tip_chord": 0.08 * span, "sweep": 0.02 * span}
    d["vtail"] = {"x": tx - 0.01 * span, "z": df["vtail_z"] * H, "height": 0.15 * span, "root_chord": 0.12 * span, "tip_chord": 0.07 * span, "sweep": 0.04 * span}
    d["cuts"] = {"wing": [], "htail": [], "vtail": []}
    d["mass"] = {"target_g": 900 * (span / 1000) ** 2}
    d["wing"].update(wing or {})
    for k, v in kw.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            for q, u in v.items():
                if isinstance(u, dict) and isinstance(d[k].get(q), dict):
                    d[k][q].update(u)
                else:
                    d[k][q] = u
        else:
            d[k] = v
    if "fuselage" not in kw.get("cuts", {}):
        lim = 206 if kind == "profile" else 232
        n = max(1, math.ceil(L / lim))
        d["cuts"]["fuselage"] = [round(L * (i + 1) / n, 1) for i in range(n - 1)]
        if kw.get("engines", {}).get("layout", r["engine"]) == "edf":     # sin cortes en el asiento de la turbina
            d["cuts"]["fuselage"] = kw.get("fcuts") or d["cuts"]["fuselage"]
    d.pop("fcuts", None)
    return d


def biplane(d, stag=-30, gap=1.0):
    w = d["wing"]
    f = d["fuselage"]
    d["wing2"] = dict({k: v for k, v in w.items()}, on=True, role="upper", x=w["x"] + stag, z=w["z"] + max(gap * w["root_chord"], f["height"] * 1.12), span=w["span"] * 1.08)
    d["struts"] = {"on": True, "kind": "N", "y": [0.62], "cabane": True}
    return d


def triplane(d):
    d = biplane(d, stag=-50, gap=1.35)
    w, u = d["wing"], d["wing2"]
    d["wing3"] = dict({k: v for k, v in w.items()}, on=True, role="middle", x=(w["x"] + u["x"]) / 2, z=(w["z"] + u["z"]) / 2)
    return d


CASES = {
    "classic_motor": lambda: design("classic", engines={"layout": "nose"}, gear={"kind": "tricycle"}),
    "classic_glider": lambda: design("classic", engines={"layout": "none"}, gear={"kind": "skid"}),
    "cabin": lambda: design("cabin", engines={"layout": "nose"}, gear={"kind": "tricycle"}, struts={"on": True, "kind": "wing", "y": [0.5]}),
    "cabin_bush": lambda: design("cabin", engines={"layout": "nose"}, gear={"kind": "taildragger", "wheel_d": 85}, struts={"on": True, "kind": "wing", "y": [0.55]}),
    "cabin_floats": lambda: design("cabin", span=1200, engines={"layout": "nose"}, gear={"kind": "floats"}, struts={"on": True, "kind": "wing", "y": [0.5]}),
    "sport": lambda: design("sport", engines={"layout": "nose"}, gear={"kind": "tricycle", "spats": True}),
    "sport_tail": lambda: design("sport", engines={"layout": "nose"}, gear={"kind": "taildragger", "spats": True}),
    "warbird": lambda: design("warbird", engines={"layout": "nose"}, gear={"kind": "taildragger"}),
    "warbird_radial": lambda: design("warbird", engines={"layout": "nose"}, fuselage={"cowl": {"kind": "radial"}}, gear={"kind": "none"}),
    "biplane": lambda: biplane(design("barnstormer", engines={"layout": "nose"}, gear={"kind": "taildragger"})),
    "biplane_I": lambda: dict(biplane(design("sport", engines={"layout": "nose"}, gear={"kind": "taildragger", "spats": True}), stag=30), struts={"on": True, "kind": "I", "y": [0.6], "cabane": True}),
    "biplane_X": lambda: dict(biplane(design("barnstormer", engines={"layout": "nose"}, gear={"kind": "none"})), struts={"on": True, "kind": "X", "y": [0.6], "cabane": True}),
    "biplane_V": lambda: dict(biplane(design("barnstormer", engines={"layout": "nose"}, gear={"kind": "floats"})), struts={"on": True, "kind": "V", "y": [0.6], "cabane": True}),
    "racer": lambda: design("racer", engines={"layout": "nose"}, gear={"kind": "taildragger", "spats": True}),
    "glider": lambda: design("glider", span=1500, engines={"layout": "none"}, gear={"kind": "skid"}),
    "motoglider": lambda: design("glider", span=1500, engines={"layout": "nose"}, gear={"kind": "none"}),
    "glider_pylon": lambda: design("glider", span=1500, engines={"layout": "pylon", "prop_d": 178}, gear={"kind": "skid"}),
    "pod_boom": lambda: design("pod_boom", span=1200, engines={"layout": "nose"}, gear={"kind": "skid"}),
    "pod_boom_glider": lambda: design("pod_boom", span=1200, engines={"layout": "none"}, gear={"kind": "none"}),
    "twin_boom": lambda: design("twin_boom", span=1200, engines={"layout": "pusher"}, gear={"kind": "tricycle"}, tail={"type": "h"}, vtail={"height": 130}),
    "twin_boom_nose": lambda: design("twin_boom", span=1200, engines={"layout": "nose"}, gear={"kind": "none"}, tail={"type": "h"}, vtail={"height": 130}),
    "airliner": lambda: design("airliner", engines={"layout": "edf_pods", "edf_d": 50, "y": [0.36]}, gear={"kind": "tricycle"}),
    "airliner_tail": lambda: design("airliner", engines={"layout": "edf_pods", "edf_d": 50, "mount": "tail"}, gear={"kind": "none"}, tail={"type": "t"}),
    "airliner_twin": lambda: design("airliner", engines={"layout": "twin", "prop_d": 178, "y": [0.36]}, gear={"kind": "tricycle"}),
    "cargo": lambda: design("cargo", span=1400, engines={"layout": "quad", "prop_d": 152, "y": [0.27, 0.56]}, gear={"kind": "tricycle"}),
    "cargo_twin": lambda: design("cargo", span=1200, engines={"layout": "twin", "prop_d": 203, "y": [0.36]}, gear={"kind": "taildragger"}),
    "jet_edf": lambda: design("jet", span=850, wing={"root_chord": 230, "tip_chord": 110, "sweep": 90}, engines={"layout": "edf", "edf_d": 64}, gear={"kind": "tricycle"}, fcuts=[215, 425, 600, 790]),
    "jet_nose": lambda: design("jet", span=850, engines={"layout": "nose"}, gear={"kind": "none"}),
    "flying_boat": lambda: design("flying_boat", span=1200, engines={"layout": "pylon", "prop_d": 203}, gear={"kind": "hull"}),
    "flying_boat_twin": lambda: design("flying_boat", span=1200, engines={"layout": "twin", "prop_d": 178, "y": [0.34]}, gear={"kind": "hull"}),
    "profile": lambda: design("profile", engines={"layout": "nose"}, gear={"kind": "taildragger"}),
    "profile_nogear": lambda: design("profile", span=900, engines={"layout": "nose"}, gear={"kind": "none"}),
    "pod_boom_v": lambda: design("pod_boom", span=1300, engines={"layout": "nose"}, gear={"kind": "none"}, tail={"type": "v", "vangle": 38}),
    "twin_boom_invv": lambda: design("twin_boom", span=1200, engines={"layout": "pusher"}, gear={"kind": "tricycle"}, tail={"type": "inv_v", "vangle": 40}, htail={"span": 460, "z": 150}),
    "jet_twin_tail": lambda: design("jet", span=850, wing={"root_chord": 230, "tip_chord": 110, "sweep": 90}, engines={"layout": "edf", "edf_d": 64}, gear={"kind": "none"}, tail={"type": "twin", "fin_y": 34, "cant": 15}, fcuts=[215, 425, 600, 790]),
    "triplane": lambda: triplane(design("barnstormer", engines={"layout": "nose"}, gear={"kind": "taildragger"})),
    "canard_pusher": lambda: design("racer", engines={"layout": "pusher"}, gear={"kind": "tricycle"}, wing={"x": 560, "z": 0}, htail={"on": False}, vtail={"on": False}, wing2={"on": True, "role": "canard"}),
    "free_sections": lambda: design("sport", engines={"layout": "nose"}, gear={"kind": "none"}, fuselage={"sections": [
        {"x": 0, "w": .7, "top": .3, "bot": .3, "nt": 2, "nb": 2}, {"x": .3, "w": 1, "top": .5, "bot": .5, "nt": 3, "nb": 3}, {"x": .6, "w": .7, "top": .45, "bot": .3, "nt": 2, "nb": 2}, {"x": 1, "w": .15, "top": .2, "bot": .02, "nt": 2, "nb": 2}]}),
}


def body_pieces(d):
    """(piezas de fuselaje y cuerpos, superficies como sólidos ya recortados, F, surfs, avisos, segundos por parte)."""
    surfs, F, warns, tm = A.surfaces(d), B.make_fus(d), [], {}
    c = d["print"]["clear"]
    seats = []
    t = time.process_time()
    for s in surfs.values():
        seats += s.seats(min(s.L, F.W / 2 + 15) if not s.vert else min(s.L, max(6.0, F.top(min(s.x0 + 5, F.Ln)) - s.z0 + 15)), c)
    seats += B.seats(d, surfs)
    ps, info = B.fuselage_pieces(d, F, seats, warns)
    tm["fuselage"] = time.process_time() - t
    for name, comp in B.components(d, F, surfs):
        ps += comp["pieces"]
        warns += comp["warns"]
        tm[name] = comp["info"]["time_s"]
    t = time.process_time()
    wings = {}
    for k, s in surfs.items():
        sol = B.foil_solid(s, 0.0, s.L)
        tools = [a for a, _ in B.wing_tools(d, k, s)]
        wings[k + "*"] = B.cut(sol, tools)
    tm["alas"] = time.process_time() - t
    warns += B.checks(d, F, surfs)
    return ps, wings, F, surfs, warns, tm


def wall_test(d, F, ps):
    """Grosor de la piel por rayos (malla de los trozos) lejos de juntas y aberturas: devuelve (mínimo, mediana)."""
    out = []
    w = d["fuselage"]["wall"]
    for p in ps:
        if p["group"] != "fuselage" or "span" not in p:
            continue
        X0, X1 = p["span"]
        cls = B._Cls(p["shape"])
        for X in np.linspace(X0 + 22, X1 - 24, 4):
            for ang in np.radians([-60, -20, 20, 60, 120, 160, 200, 240]):
                q = np.array(F.ring_point(X, 0.0, ang))
                e = 0.4
                n = np.cross(np.array(F.ring_point(X + e, 0.0, ang)) - np.array(F.ring_point(X - e, 0.0, ang)), np.array(F.ring_point(X, 0.0, ang + 0.01)) - np.array(F.ring_point(X, 0.0, ang - 0.01)))
                n /= np.linalg.norm(n)
                if n @ (q - np.array([X, 0, F.zc(X)])) > 0:
                    n = -n
                if not cls(q + 0.3 * n):
                    continue                                    # aquí hay una abertura
                t = 0.3
                while t < 6 and cls(q + t * n):
                    t += 0.05
                out.append(t)
    return (min(out), float(np.median(out))) if out else (0, 0)


def run(name, img=None, fast=False):
    d = A.normalize_design(CASES[name]())
    t0 = time.time()
    ps, wings, F, surfs, warns, tm = body_pieces(d)
    fails, bed = [], d["print"]["bed"]
    solids = {}
    for p in ps:
        sh = p["shape"]
        n = len(sh.solids())
        V, T = AB._tess(sh, AB.SKIN_TOL, AB.SKIN_ANG)            # igual que /build
        p["_m"] = (V, T)
        if n != 1 or not sh.is_valid or sh.volume < 20:
            fails.append(f"{p['id']}: sólidos {n}, válido {sh.is_valid}, vol {sh.volume:.0f}")
        # la malla debe encerrar el mismo volumen que el sólido (malla rota = laminador roto)
        mv = float(np.einsum("ij,ij->i", V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]])).sum() / 6)
        if abs(mv - sh.volume) > 0.05 * sh.area / 2 + 30:       # 0,05 mm de piel de diferencia es sólo el teselado
            fails.append(f"{p['id']}: malla {mv:.0f} ≠ sólido {sh.volume:.0f} mm³")
        o = AB.orient(V, p["bases"], bed, p["fallback"])
        p["_o"] = o
        if not o["fits"]:
            fails.append(f"{p['id']}: no cabe {o['size']}")
        solids[p["id"]] = sh
    nov = 0
    if not fast:
        allp = {**solids, **wings}
        ids = list(allp)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if a.endswith("*") and b.endswith("*") or not B._touch(allp[a], allp[b]):
                    continue
                if "_L" in a and "_L" in b:
                    continue                                    # espejo de una pareja ya probada
                try:
                    v = B._vol(B.boolean("common", allp[a], [allp[b]]))
                except Exception:
                    v = -1
                nov += 1
                tie = sum(1.05 * p["ties"]["mm3"] + 2 for p in ps if p.get("ties") and p["id"] in (a, b))      # tiritas que se cortan al armar (aircraft.ties)
                if v > 1.0 + tie or v < 0:
                    fails.append(f"solape {a} ∩ {b} = {v:.1f} mm³")
    if F.kind != "profile":
        lo, med = wall_test(d, F, ps)
        if lo < d["fuselage"]["wall"] - 0.17 or med > d["fuselage"]["wall"] + 0.20:
            fails.append(f"pared del fuselaje: mín {lo:.2f}, mediana {med:.2f} (pedida {d['fuselage']['wall']})")
        side, fr = B.window_polys(d, F)                         # las ventanas se graban 0,4 mm, no se perforan
        cl = [B._Cls(p["shape"]) for p in ps if p["group"] in ("fuselage", "hatch")]
        zs = [(P[:, 0].mean(), P[:, 1].mean()) for P in side]
        for x, z in zs:
            if any((B.surf_z(w, x, F.W / 2, -1) or 1e9) - 3 < z < (B.surf_z(w, x, F.W / 2, 1) or -1e9) + 3 for w in B.wings_of(surfs)):
                continue                                        # ahí va el asiento del ala
            ins = [any(c((x, F.half_w(x, z, k), z)) for c in cl) for k in (0.2, 0.6)]
            if ins != [False, True]:
                fails.append(f"ventana en X = {x:.0f}: {'sin grabar' if ins[0] else 'perforada'}")
    dens = 1.24
    g = sum(A._mass({"volume": p["shape"].volume, "area": p["shape"].area, "solid_mode": p["solid_mode"]}, dens) for p in ps)
    ex = B.extras(d, F, surfs)
    B.readme_steps(d), B.readme_shopping(d)
    print(f"{'OK  ' if not fails else 'FAIL'} {name}: {len(ps)} piezas, {g:.0f} g de cuerpos, {nov} parejas, {len(ex)} extras, hélice-suelo {B.prop_clearance(d, F, surfs)}, "
          f"{time.time() - t0:.0f} s ({', '.join(f'{k} {v:.0f}' for k, v in tm.items())})", flush=True)
    for w in dict.fromkeys(warns):
        print("      aviso:", w)
    for f in fails:
        print("      ✗", f, flush=True)
    if img:
        os.makedirs(img, exist_ok=True)
        picture(d, ps, wings, ex, os.path.join(img, name + ".png"))
    return not fails


# ---------------------------------------------------------------------------------------------------------- dibujo sencillo (PIL)
COL = {"fuselage": (120, 170, 220), "hatch": (240, 190, 80), "canopy": (190, 225, 255), "cowl": (230, 110, 90), "nacelle": (170, 140, 220), "gear": (240, 160, 120), "wheel": (110, 110, 118),
       "float": (110, 200, 190), "strut": (225, 195, 140), "duct": (240, 140, 60), "boom_mount": (120, 200, 120)}
XCOL = {"prop": (250, 220, 90), "motor": (150, 150, 160), "tube": (60, 60, 66), "wire": (200, 200, 210), "axle": (230, 90, 90), "edf": (90, 90, 160)}


def render(items, view, size):
    from PIL import Image, ImageDraw
    if view == "iso":
        dv = np.array([1.0, 1.05, -0.62])
    elif view == "low":
        dv = np.array([1.0, 0.9, 0.45])
    else:
        dv = {"side": np.array([0, 1.0, 0]), "top": np.array([0, 0, -1.0]), "front": np.array([1.0, 0, 0])}[view]
    dv = dv / np.linalg.norm(dv)
    if view == "top":
        r, u = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    else:
        r = np.cross(dv, [0, 0, 1.0])
        r /= np.linalg.norm(r)
        u = np.cross(r, dv)
    tri = np.vstack([np.asarray(V)[np.asarray(T)] for V, T, _ in items])
    col = np.vstack([np.tile(np.array(c, float), (len(T), 1)) for V, T, c in items])
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-9
    tri, col, n = tri[ok], col[ok], n[ok] / ln[ok][:, None]
    vis = n @ dv < 0
    tri, col, n = tri[vis], col[vis], n[vis]
    L = np.array([-0.4, -0.5, 0.8]) / np.linalg.norm([0.4, 0.5, 0.8])
    sh = 0.30 + 0.45 * np.abs(n @ dv) + 0.35 * np.clip(n @ L, 0, 1)
    x, y, z = tri @ r, tri @ u, (tri @ dv).mean(1)
    s = min((size[0] - 24) / np.ptp(x), (size[1] - 24) / np.ptp(y))
    X = (x - (x.max() + x.min()) / 2) * s + size[0] / 2
    Y = size[1] / 2 - (y - (y.max() + y.min()) / 2) * s
    im = Image.new("RGB", size, "#1b1e23")
    dr = ImageDraw.Draw(im)
    for k in np.argsort(-z):
        dr.polygon([(X[k, j], Y[k, j]) for j in range(3)], fill=tuple(int(min(255, v * sh[k])) for v in col[k]))
    return im


def picture(d, ps, wings, ex, path):
    from PIL import Image
    it = [(p["_m"][0], p["_m"][1], COL.get(p["group"], (200, 200, 200))) for p in ps]
    it += [(np.asarray(e["mesh"][0]), np.asarray(e["mesh"][1]), XCOL.get(e["kind"], (90, 90, 90))) for e in ex]
    for k, s in wings.items():
        V, T = AB._tess(s, 0.2, 0.4)
        it.append((V, T, (205, 208, 214)))
        if k != "vtail*" or d.get("tail", {}).get("type") in ("twin", "h"):
            it.append((*B._mirror_m((V, T)), (205, 208, 214)))
    im = Image.new("RGB", (1400, 1040))
    im.paste(render(it, "side", (900, 330)), (0, 0))
    im.paste(render(it, "front", (500, 330)), (900, 0))
    im.paste(render(it, "iso", (900, 710)), (0, 330))
    im.paste(render(it, "low", (500, 710)), (900, 330))
    im.save(path)


if __name__ == "__main__":
    a = sys.argv[1:]
    img = a[a.index("--img") + 1] if "--img" in a else None
    part = a[a.index("--part") + 1] if "--part" in a else None
    names = [x for i, x in enumerate(a) if x in CASES] or list(CASES)
    if part:
        i, n = map(int, part.split("/"))
        names = names[i::n]
    bad = []
    for n in names:
        try:
            if not run(n, img, "--fast" in a):
                bad.append(n)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"FAIL {n}: {type(e).__name__}: {e}", flush=True)
            bad.append(n)
    print(f"RESUMEN: {len(names) - len(bad)}/{len(names)} bien" + (f"; fallan: {', '.join(bad)}" if bad else ""))
    sys.exit(1 if bad else 0)
