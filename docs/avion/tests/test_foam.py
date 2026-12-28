"""Pruebas de los planos de foamboard (mech3d/foamboard.py + rutas /api/plane/foam*).

Uso:  .venv/bin/python test_foam.py geo            → pruebas en proceso (plantillas, acomodo, lámina plegada, PDF, SVG, DXF)
      .venv/bin/python test_foam.py api 8039       → contra una instancia de uvicorn en ese puerto
      .venv/bin/python test_foam.py v3 [filtro]    → aviones v3 (mech3d/foam_v3.py): matriz de alas, colas, fuselajes, motores y trenes
      .venv/bin/python test_foam.py old CARPETA    → planos v1/v2 iguales a los del código de esa carpeta (copia anterior: mech3d/ + data/)
"""
import io, json, math, os, re, subprocess, sys, time, urllib.request, urllib.error, xml.etree.ElementTree as ET, zipfile, zlib, copy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
sys.path.insert(0, ROOT)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foam")
os.makedirs(OUT, exist_ok=True)

import numpy as np
from mech3d import aircraft as ac, aircraft_fw as fw, foamboard as fb

FAILS = []
NCHK = [0]
NSQ = [0]


def check(cond, msg):
    NCHK[0] += 1
    if not cond:
        FAILS.append(msg)
        print("   MAL:", msg)
    return cond


# ---------------------------------------------------------------- plantillas de la página (app/static/plane/geom.js)
def tpl(tid):
    if tid == "trainer":
        return {"name": "Entrenador ala alta", "cuts": {"wing": [167, 333], "htail": [], "vtail": [], "fuselage": [190, 380, 570]}}
    if tid == "glider":
        return {"name": "Planeador 1,5 m",
                "wing": {"airfoil": "sd7037-il", "span": 1500, "root_chord": 180, "tip_chord": 110, "sweep": 20, "dihedral": 4, "twist": -2,
                         "x": 130, "z": 22, "structure": {"mode": "shell", "wall": 0.8, "rib_spacing": 70, "rib_t": 0.8},
                         "spars": [{"pos": 0.27, "d": 6}], "ailerons": {"on": True, "hinge": 0.78, "start": 0.55, "end": 0.9, "gap": 0.8}},
                "htail": {"span": 340, "root_chord": 85, "tip_chord": 60, "sweep": 12, "x": 820, "z": 6},
                "vtail": {"height": 150, "root_chord": 120, "tip_chord": 65, "sweep": 45, "x": 805, "z": 18},
                "fuselage": {"length": 950, "width": 54, "height": 62, "nose": 110, "tail_w": 14, "tail_h": 18, "round": 0.75, "wall": 1.0,
                             "hatch": {"on": True, "x0": 30, "len": 110}},
                "cuts": {"wing": [188, 375, 563], "htail": [], "vtail": [], "fuselage": [190, 380, 570, 760]}, "mass": {"target_g": 650}}
    if tid == "sport":
        return {"name": "Deportivo ala baja",
                "wing": {"airfoil": "naca2412-il", "span": 900, "root_chord": 200, "tip_chord": 150, "sweep": 15, "dihedral": 2, "twist": -1,
                         "x": 150, "z": -22, "structure": {"mode": "shell", "wall": 0.8, "rib_spacing": 70, "rib_t": 0.8},
                         "spars": [{"pos": 0.25, "d": 6}], "ailerons": {"on": True, "hinge": 0.74, "start": 0.35, "end": 0.95, "gap": 0.8}},
                "htail": {"span": 320, "root_chord": 100, "tip_chord": 75, "sweep": 15, "x": 600, "z": 8},
                "vtail": {"height": 130, "root_chord": 110, "tip_chord": 65, "sweep": 40, "x": 590, "z": 20},
                "fuselage": {"length": 720, "width": 72, "height": 82, "nose": 130, "tail_w": 18, "tail_h": 24, "round": 0.5,
                             "hatch": {"on": True, "x0": 40, "len": 120}},
                "cuts": {"wing": [150, 300], "htail": [], "vtail": [], "fuselage": [180, 360, 540]}, "mass": {"target_g": 850}}
    if tid == "trainer_ctrl":                          # mandos como lista (anexo 3): flap + alerón con servos y un spoiler
        d = tpl("trainer")
        d["wing"] = {"controls": [{"id": "a", "type": "aileron", "start": 0.55, "end": 0.95, "hinge": 0.75, "servo": {"on": True, "size": "9g", "at": 0.5}},
                                  {"id": "f", "type": "flap", "start": 0.12, "end": 0.5, "hinge": 0.72, "servo": {"on": True, "size": "5g"}},
                                  {"id": "s", "type": "spoiler", "start": 0.2, "end": 0.45, "hinge": 0.4}]}
        return d
    if tid == "fw09_ctrl":
        d = fw.template("fw_090")
        d["wing"]["controls"] = [{"id": "e", "type": "elevon", "start": 0.45, "end": 0.96, "hinge": 0.78, "servo": {"on": True}},
                                 {"id": "f", "type": "flap", "start": 0.2, "end": 0.42, "hinge": 0.8}]
        return d
    if tid == "fw09":
        return fw.template("fw_090")
    if tid == "fw12":
        return fw.template("fw_glider_120")
    raise KeyError(tid)


def design(tid, **foam):
    d = copy.deepcopy(tpl(tid))
    d["build"] = {"method": "foamboard"}
    d["foam"] = foam
    return d


CASES = [
    ("entrenador_box_ft", "trainer", {"wing_method": "ft_fold", "fuselage_method": "box", "spar": "foam_box"}),
    ("entrenador_pod_carbon", "trainer", {"wing_method": "ft_fold", "fuselage_method": "pod", "spar": "carbon"}),
    ("entrenador_kfm_pod", "trainer", {"wing_method": "kfm2", "fuselage_method": "pod", "spar": "foam_box"}),
    ("planeador_box_ft_skewer", "glider", {"wing_method": "ft_fold", "fuselage_method": "box", "spar": "skewer"}),
    ("planeador_pod_kfm", "glider", {"wing_method": "kfm2", "fuselage_method": "pod", "spar": "carbon"}),
    ("ala_baja_box_ft", "sport", {"wing_method": "ft_fold", "fuselage_method": "box", "spar": "foam_box"}),
    ("ala_baja_flat", "sport", {"wing_method": "flat", "fuselage_method": "box", "spar": "skewer"}),
    ("ala_volante_kfm2", "fw09", {"wing_method": "kfm2"}),
    ("ala_volante_ft_fold", "fw09", {"wing_method": "ft_fold"}),
    ("ala_volante_ft_carbon_pod", "fw09", {"wing_method": "ft_fold", "spar": "carbon", "fuselage_method": "pod"}),
    ("velero_ala_volante_kfm2", "fw12", {"wing_method": "kfm2"}),
    ("entrenador_depron6", "trainer", {"thickness": 6, "paper": False}),
    ("entrenador_3mm", "trainer", {"thickness": 3}),
    ("entrenador_plancha_pequena", "trainer", {"sheet": [300, 500]}),
    ("entrenador_mandos_ft", "trainer_ctrl", {"wing_method": "ft_fold"}),
    ("entrenador_mandos_kfm", "trainer_ctrl", {"wing_method": "kfm2", "spar": "carbon"}),
    ("ala_volante_mandos", "fw09_ctrl", {"wing_method": "kfm2"}),
    ("entrenador_plancha_minima", "trainer", {"sheet": [150, 200]}),
]


# ---------------------------------------------------------------- comprobaciones independientes
def blend(w, t):
    a = ac.get_airfoil(w["airfoil"])
    b = ac.get_airfoil(w["tip_airfoil"] or w["airfoil"])
    if b is a:
        return a["xs"], a["zu"], a["zl"]
    return a["xs"], a["zu"] + (b["zu"] - a["zu"]) * t, a["zl"] + (b["zl"] - a["zl"]) * t


def expected_fold_len(d, foam, y, cosL):
    """Lámina plegada (independiente del módulo): 2·grosor (pliegue C) + arco del intradós + arco del extradós compensado, medidos en la
    sección perpendicular al borde de ataque, con un perfil remuestreado más fino (601 puntos)."""
    w = d["wing"]
    t = foam["thickness"]
    L = w["span"] / 2
    if d.get("type") == "flying_wing":
        c, xle = fw.chord_at(w, y), fw.xle_at(w, y)
        e = w["elevons"]
        on, hinge = e["on"], (e["hinge"] if e["chord_mm"] is None else 1 - e["chord_mm"] / c)
        x_be = c
        if d["motor"]["mount"] == "pusher" and y < d["motor"]["prop_d"] / 2 + 8:
            x_be = min(c, max(w["x"] + d["motor"]["x_frac"] * w["root_chord"] - xle, 0.25 * c))
    else:
        c = w["root_chord"] + (w["tip_chord"] - w["root_chord"]) * y / L
        on, hinge = w["ailerons"]["on"], w["ailerons"]["hinge"]
        x_be = c
    if isinstance(w.get("controls"), list):            # lista de mandos (anexo 3): la bisagra más adelantada de los mandos traseros
        tr = [k for k in w["controls"] if k["type"] != "spoiler"]
        on, hinge = bool(tr), min([k["hinge"] for k in tr] or [1.0])
    xh = hinge * c
    # el extradós acaba (grosor + 2) mm delante de la bisagra: el borde pegado no tapa el bisel de la bisagra
    x_te = min(max(xh - (t + 2), min(0.5 * c, xh - 2)) if on else c, x_be)
    xs, zu, zl = blend(w, min(max(y / L, 0), 1))
    g = np.unique(np.r_[(0.5 * (1 - np.cos(np.pi * np.arange(601) / 600))) * c, x_te, x_be])
    ZU, ZL0 = np.interp(g / c, xs, zu) * c, np.interp(g / c, xs, zl) * c
    # delante del máximo espesor: perfil engordado por igual alrededor de la línea media hasta 2·grosor; detrás: extradós ≥ intradós + 2·grosor
    im = int(np.argmax(ZU - ZL0))
    mid = 0.5 * (ZU + ZL0)
    ZL = np.where(np.arange(len(g)) <= im, np.minimum(ZL0, mid - t), ZL0)
    up = np.where(np.arange(len(g)) <= im, np.maximum(ZU, mid + t), np.maximum(ZU, ZL0 + 2 * t))
    zend = float(np.interp(x_te, g, ZL)) + 2 * t
    pos = (w.get("spars") or [{"pos": 0.27 if d.get("type") == "flying_wing" else 0.28}])[0]["pos"]
    x_r = max(float(g[im]), pos * c + min(max(0.15 * c, 3 * t), 45.0) / 2)        # detrás del larguero en U o del máximo espesor
    if x_te < c - 0.5 and x_te > x_r + 5 and float(np.interp(x_te, g, up)) > zend + 0.3:
        z_r = float(np.interp(x_r, g, up))
        m = (g > x_r) & (g <= x_te + 1e-9)
        up[m] =np.maximum(ZL[m] + 2 * t, np.minimum(up[m], z_r + (zend - z_r) * (g[m] - x_r) / (x_te - x_r)))
    X = g * cosL

    def arc(z, x1):
        s = np.r_[0, np.cumsum(np.hypot(np.diff(X), np.diff(z)))]
        return float(np.interp(x1, g, s))
    plain = c + float(np.r_[0, np.cumsum(np.hypot(np.diff(g), np.diff(ZU)))][-1])     # cuerda + arco del extradós (sin compensar)
    low, upl = t + arc(ZL, x_be), t + arc(up, x_te)
    return {"total": low + upl, "low": low, "up": upl, "plain": plain, "c": c}


def poly_inside(pt, P, tol=0.6):
    P = np.asarray(P, float)
    if fb._pip(pt, P):
        return True
    A, B = P, np.roll(P, -1, 0)
    return float(ac._seg_dist(np.asarray([pt], float), A, B)[0]) <= tol


def check_plans(name, raw, pl, fold=True, small=False):
    """small: aviones clásicos muy pequeños de la galería, cuyos planos no se tocan: un nº de pieza puede asomar de una pieza diminuta."""
    foam = pl["foam"]
    W, H = foam["sheet"]
    sm = pl["summary"]
    check(set(pl) >= {"sheets", "parts", "summary", "warnings"}, f"{name}: faltan claves")
    check(sm["sheets"] == len(pl["sheets"]) and sm["sheets"] >= 1, f"{name}: nº de planchas")
    for k in ("foam_area_dm2", "glue_m", "notes"):
        check(k in sm, f"{name}: summary sin {k}")
    # todas las copias colocadas
    placed = sum(len(s["parts"]) for s in pl["sheets"])
    unfit = [w for w in pl["warnings"] if "no cabe en la plancha ni partida" in w]
    want = sum(p["qty"] for p in pl["parts"])
    check(placed == want, f"{name}: colocadas {placed} de {want} copias")
    check(bool(unfit) == any(s.get("over") for s in pl["sheets"]), f"{name}: aviso de pieza que no cabe sin su plancha especial")
    for p in pl["parts"]:
        if p["mirror"] and p["qty"] >= 2:
            inst = [q for s in pl["sheets"] for q in s["parts"] if q["id"] == p["id"]]
            check(sum(q["mirror"] for q in inst) == p["qty"] // 2, f"{name}: {p['id']} sin su copia en espejo")
    long_y = H >= W
    for s in pl["sheets"]:
        if s.get("over"):                                # plancha especial para una pieza que no cabe en la normal
            check(s["w"] >= W and s["h"] >= H and len(s["parts"]) == 1, f"{name}: plancha especial {s['index']}")
            W_, H_ = s["w"], s["h"]
        else:
            check(s["w"] == W and s["h"] == H, f"{name}: tamaño de plancha")
            W_, H_ = W, H
        boxes = []
        for q in s["parts"]:
            (x0, y0), (x1, y1) = q["bbox"]
            # cabe en su plancha (con el margen)
            check(x0 >= fb.MARGIN - 0.01 and y0 >= fb.MARGIN - 0.01 and x1 <= W_ - fb.MARGIN + 0.01 and y1 <= H_ - fb.MARGIN + 0.01,
                  f"{name}: «{q['name']}» se sale de la plancha {s['index']}: {q['bbox']}")
            check(q["paths"][0]["type"] == "cut" and q["paths"][0]["closed"], f"{name}: {q['id']} sin contorno")
            outline = q["paths"][0]["pts"]
            holes = sum(abs(fb._area(pp["pts"])) for pp in q["paths"][1:] if pp.get("hole"))
            check(q["area_mm2"] > 0 and abs(abs(fb._area(outline)) - holes - q["area_mm2"]) < 1.0, f"{name}: área de {q['id']}")
            for path in q["paths"]:
                check(path["type"] in fb.LINE_TYPES, f"{name}: tipo de línea {path['type']}")
                if path["type"] == "text":
                    x, y = path["pts"][0]
                    check(small or x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 3, f"{name}: texto «{path['text']}» fuera de {q['id']}")
                    continue
                for pt in path["pts"]:
                    check(x0 - 0.01 <= pt[0] <= x1 + 0.01 and y0 - 0.01 <= pt[1] <= y1 + 0.01, f"{name}: trazo fuera de la caja de {q['id']}")
                if path is not q["paths"][0]:
                    bad = [pt for pt in path["pts"][:: max(1, len(path["pts"]) // 12)] if not poly_inside(pt, outline)]
                    check(not bad, f"{name}: trazo {path['type']} de «{q['name']}» fuera de la pieza: {bad[:2]}")
            # pliegues paralelos al lado largo (piezas de ala plegada)
            if q["id"].startswith("wing_") and pl["foam"]["wing_method"] == "ft_fold" and q["copy"] == 1 and fold:
                sc = [pp for pp in q["paths"] if pp["type"] == "bfold"][:2]
                for pp in sc:
                    A, B = np.asarray(pp["pts"][0]), np.asarray(pp["pts"][-1])
                    dx, dy = abs(B - A)
                    check((dy > dx) == long_y or any("sólo cabe girado" in w for w in pl["warnings"]),
                          f"{name}: pliegues de {q['id']} no paralelos al lado largo")
            boxes.append((x0, y0, x1, y1, q["name"], np.asarray(outline, float)))
        # sin solapes: contornos que no se cruzan, ninguno dentro de otro y separados al menos GAP (5 mm) − 0,5 mm
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                sep = max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])
                if sep >= fb.GAP - 0.02:
                    continue
                P, Q = a[5], b[5]
                inside = fb._pip(P[0], Q) or fb._pip(Q[0], P)
                dist = poly_dist(P, Q)
                check(not seg_cross(P, Q) and not inside and dist >= fb.GAP - 0.5,
                      f"{name}: «{a[4]}» y «{b[4]}» se solapan o están a {dist:.2f} mm en la plancha {s['index']}")
    # densidad / peso
    dens = fb.areal_density(foam)
    area = sum(p["area_mm2"] * p["qty"] for p in pl["parts"] if p["foam"]) / 1e4
    check(abs(area - sm["foam_area_dm2"]) < 0.02, f"{name}: área total")
    check(abs(sm["mass_foam_g"] - area * dens) < 0.2 or sm.get("wing_tech") and 0.6 * area * dens < sm["mass_foam_g"] < area * dens, f"{name}: peso de espuma")
    # lámina del ala plegada = cuerda (intradós) + arco del extradós (con compensación de grosor)
    d = ac.normalize_design(raw)
    if foam["wing_method"] == "ft_fold" and fold:
        for dv in sm["fold"]:
            y0, y1, cosL = dv["y0"], dv["y1"], dv["cosL"]
            for yy, key in ((y0, "root"), (y1, "tip")):
                e = expected_fold_len(d, foam, yy, cosL)
                got = dv[key]["total"]
                check(abs(got - e["total"]) < 1.0, f"{name}: lámina en y={yy:.0f}: {got:.2f} mm, esperado {e['total']:.2f}")
                # orden de magnitud: cuerda + arco del extradós (sin compensar, hasta el borde de fuga) con ±6 %
                full = d.get("type") != "flying_wing" and not d["wing"]["ailerons"]["on"]
                if full:
                    check(abs(got - e["plain"]) / e["plain"] < 0.06, f"{name}: lámina vs cuerda + arco: {got:.1f} / {e['plain']:.1f}")
            # medida EN EL DIBUJO: el borde de fuga del intradós y el final del extradós de la raíz están a (intradós) y (extradós) mm de la
            # línea central del pliegue C (las dos primeras líneas azules, a ±grosor)
            wp = [p for p in pl["parts"] if p["id"].startswith("wing_") and p["where"].startswith(f"Tramo de {y0:.0f} ")]
            if check(len(wp) == 1, f"{name}: pieza del tramo {y0:.0f}"):
                e = expected_fold_len(d, foam, y0, cosL)
                sc = [pp for pp in wp[0]["paths"] if pp["type"] == "bfold"][:2]
                ys_ = sorted(float(np.mean([q[1] for q in pp["pts"]])) for pp in sc)
                check(abs(ys_[1] - ys_[0] - 2 * foam["thickness"]) < 0.05, f"{name}: la tira del pliegue C no mide 2 grosores")
                cen = 0.5 * (ys_[0] + ys_[1])
                dvs = np.array([q[1] - cen for q in wp[0]["paths"][0]["pts"]])
                lo_ok = np.abs(dvs - e["low"]).min()
                up_ok = np.abs(-dvs - e["up"]).min()
                check(lo_ok < 0.8 and up_ok < 0.8, f"{name}: dibujo de la lámina: intradós {e['low']:.2f} (dif {lo_ok:.2f}), "
                                                   f"extradós {e['up']:.2f} (dif {up_ok:.2f})")
                print(f"   lámina tramo {y0:.0f}-{y1:.0f}: raíz {dv['root']['total']:.1f} mm = intradós {dv['root']['low_len']:.1f} + extradós "
                      f"{dv['root']['up_len']:.1f} (esperado {e['low']:.1f} + {e['up']:.1f}; cuerda + arco sin compensar {e['plain']:.1f})")
    return True


def seg_cross(P, Q):
    """¿Se cruzan dos polilíneas cerradas? (pruebas vectorizadas segmento contra segmento)"""
    A, B = P, np.roll(P, -1, 0)
    C, D = Q, np.roll(Q, -1, 0)

    def orient(p, q, r):
        return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
    a, b = A[:, None, :], B[:, None, :]
    c, d = C[None, :, :], D[None, :, :]
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return bool(((o1 * o2 < 0) & (o3 * o4 < 0)).any())


def poly_dist(P, Q):
    return min(float(ac._seg_dist(P, Q, np.roll(Q, -1, 0)).min()), float(ac._seg_dist(Q, P, np.roll(P, -1, 0)).min()))


def check_pdf(name, data, pl, page):
    check(data[:8] == b"%PDF-1.4", f"{name}: cabecera PDF")
    check(data.rstrip().endswith(b"%%EOF"), f"{name}: fin %%EOF")
    m = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", data)
    if not check(m is not None, f"{name}: startxref"):
        return
    xo = int(m.group(1))
    check(data[xo:xo + 4] == b"xref", f"{name}: startxref no apunta a xref")
    hdr = re.match(rb"xref\s+0 (\d+)\s+", data[xo:])
    n = int(hdr.group(1))
    tr = re.search(rb"trailer\s*<<.*?/Size (\d+)", data[xo:], re.S)
    check(int(tr.group(1)) == n, f"{name}: /Size")
    ents = data[xo + hdr.end(): xo + hdr.end() + 20 * n].split(b"\n")
    ok = True
    for i, e in enumerate(ents[1:n], start=1):
        off = int(e[:10])
        ok &= data[off:off + len(b"%d 0 obj" % i)] == b"%d 0 obj" % i
    check(ok, f"{name}: los desplazamientos de la tabla xref no apuntan a sus objetos")
    cnt = int(re.search(rb"/Type /Pages /Kids \[.*?\] /Count (\d+)", data, re.S).group(1))
    LY = fb.pdf_layout(pl, page)
    ncov = cnt - LY["pages"]
    check(1 <= ncov <= (5 if "model3d" in pl or "wing3d" in pl else 3) + ("radio" in pl) + len(pl["sheets"]) // 10, f"{name}: páginas de portada = {ncov}")
    check(len(re.findall(rb"/Type /Page /Parent", data)) == cnt, f"{name}: nº de páginas")
    pw, ph = fb.PAGES[page]
    sizes = set(re.findall(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data))
    check(len(sizes) == 1, f"{name}: tamaños de página distintos")
    a, b = (float(v) / fb.PT for v in sizes.pop())
    check(abs(min(a, b) - min(pw, ph)) < 0.05 and abs(max(a, b) - max(pw, ph)) < 0.05, f"{name}: tamaño de hoja {a:.1f}×{b:.1f}")
    # cuadrado de control en cada hoja de planos (y en la portada): 100 mm = 283.46 pt
    streams = [zlib.decompress(s) for s in re.findall(rb"/Filter /FlateDecode >>\nstream\n(.*?)\nendstream", data, re.S)]
    check(len(streams) == cnt, f"{name}: un contenido por página")
    for k, s in enumerate(streams):
        sq = [(float(x), float(y)) for x, y in re.findall(rb"[\d.]+ [\d.]+ ([\d.]+) ([\d.]+) re S", s)]
        has = any(abs(x - 283.4646) < 0.01 and abs(y - 283.4646) < 0.01 for x, y in sq)
        # regla de control de 100 mm en la cabecera de cada hoja de planos (el cuadrado sólo va donde no tapa ninguna pieza)
        rul = any(abs(float(x1) - float(x0) - 283.4646) < 0.01 and abs(float(y1) - float(y0)) < 0.01
                  for x0, y0, x1, y1 in re.findall(rb"([\d.]+) ([\d.]+) m ([\d.]+) ([\d.]+) l S", s))
        if k == 0:
            check(has, f"{name}: la portada no tiene el cuadrado de control de 100 mm (283.46 pt)")
        if k >= ncov:
            check(rul and b"regla de control: 100 mm" in s, f"{name}: la página {k + 1} no tiene la regla de control de 100 mm")
            check(not has or b"MIDE ESTO" in s, f"{name}: página {k + 1}: cuadrado sin texto")
            check(b"Cortar del todo" in s and b"Tira: 2 cortes" in s, f"{name}: página {k + 1} sin leyenda")
            NSQ[0] += has
    if subprocess.run(["which", "pdfinfo"], capture_output=True).returncode == 0:
        p = os.path.join(OUT, f"{name}_{page}.pdf")
        open(p, "wb").write(data)
        r = subprocess.run(["pdfinfo", p], capture_output=True, text=True)
        check(r.returncode == 0 and f"Pages:          {cnt}" in r.stdout.replace("Pages:           ", "Pages:          "),
              f"{name}: pdfinfo {r.stdout[-200:]} {r.stderr[-200:]}")
        r = subprocess.run(["pdftotext", "-f", "1", "-l", "1", p, "-"], capture_output=True, text=True)
        check(r.returncode == 0 and "Planos de foamboard" in r.stdout, f"{name}: pdftotext portada")
    print(f"   PDF {page}: {cnt} páginas ({ncov} de portada + {LY['pages']} de planos), {len(data) // 1024} KB")


def check_svg(name, data, pl):
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    check("LEEME.txt" in names and len([n for n in names if n.endswith(".svg")]) == len(pl["sheets"]), f"{name}: contenido del ZIP SVG")
    lee = z.read("LEEME.txt").decode("utf-8")
    check("ORDEN DE ARMADO" in lee and "flitetest" in lee.lower(), f"{name}: LEEME sin pasos o fuentes")
    for s in pl["sheets"]:
        root = ET.fromstring(z.read(f"plancha_{s['index']}.svg"))
        check(root.get("width") == f"{s['w']:g}mm" and root.get("height") == f"{s['h']:g}mm", f"{name}: SVG sin tamaño real en mm")
        check(root.get("viewBox") == f"0 0 {s['w']:g} {s['h']:g}", f"{name}: viewBox")
        ns = "{http://www.w3.org/2000/svg}"
        paths = root.iter(ns + "path")
        kinds = {p.get("class") for p in paths}
        check("cut" in kinds, f"{name}: SVG sin cortes")


def check_dxf(name, data, pl):
    import ezdxf
    z = zipfile.ZipFile(io.BytesIO(data))
    check("LEEME.txt" in z.namelist(), f"{name}: LEEME en DXF")
    for s in pl["sheets"]:
        txt = z.read(f"plancha_{s['index']}.dxf").decode("utf-8")
        doc = ezdxf.read(io.StringIO(txt))
        lays = {l.dxf.name: l.dxf.color for l in doc.layers}
        for L, col in fb.DXF_COLORS.items():
            check(lays.get(L) == col, f"{name}: capa {L} (color {col}) en el DXF: {lays.get(L)}")
        check(doc.header.get("$INSUNITS") == 4, f"{name}: DXF en mm")
        msp = doc.modelspace()
        cnt = {}
        for e in msp:
            cnt[e.dxf.layer] = cnt.get(e.dxf.layer, 0) + 1
        check(cnt.get("CUT", 0) >= len(s["parts"]) and cnt.get("TEXT", 0) > 0, f"{name}: entidades DXF {cnt}")
        xs = [v[0] for e in msp.query("LWPOLYLINE") for v in e.get_points("xy")]
        ys = [v[1] for e in msp.query("LWPOLYLINE") for v in e.get_points("xy")]
        check(min(xs) >= -0.01 and max(xs) <= s["w"] + 0.01 and min(ys) >= -0.01 and max(ys) <= s["h"] + 0.01, f"{name}: DXF fuera de la plancha")


def geo():
    t_all = time.time()
    for name, tid, foam in CASES:
        print(f"== {name}")
        raw = design(tid, **foam)
        t = time.time()
        pl = fb.plans(raw)
        dt = time.time() - t
        sm = pl["summary"]
        print(f"   {dt:.2f} s · {sm['sheets']} planchas · {len(pl['parts'])} piezas · {sm['foam_area_dm2']} dm² · {sm['mass_total_g']} g · "
              f"tramos {sm['wing_tramos']}")
        for w in pl["warnings"]:
            print("   aviso:", w)
        check(dt < 3 or (dt < 10 and os.getloadavg()[0] > 16), f"{name}: planos lentos ({dt:.1f} s, carga {os.getloadavg()[0]:.0f})")
        check_plans(name, raw, pl)
        json.dumps(pl)
        page = "Letter" if "carbon" in name else "A4"
        t = time.time()
        data, _ = fb.pdf(raw, page)
        check(time.time() - t < 5, f"{name}: PDF lento")
        check_pdf(name, data, pl, page)
        svg, _ = fb.svg_zip(raw)
        check_svg(name, svg, pl)
        dxf, _ = fb.dxf_zip(raw)
        check_dxf(name, dxf, pl)
        open(os.path.join(OUT, f"{name}.json"), "w").write(json.dumps(pl, ensure_ascii=False))
    # avisos que deben salir
    def warns(tid, **f):
        return " | ".join(fb.plans(design(tid, **f))["warnings"])
    check("placa plana" in warns("sport", wing_method="flat"), "falta el aviso de placa plana en envergadura grande")
    check("demasiado fino para un ala plegada" in warns("glider", wing_method="ft_fold"), "falta el aviso de perfil fino (planeador, punta)")
    check("demasiado fino" not in warns("trainer", wing_method="ft_fold"), "aviso de perfil fino de más en el entrenador")
    check("no cabe en la plancha ni partida" in warns("trainer", sheet=[150, 200]), "falta el aviso de pieza que no cabe ni partida")
    # mandos como lista: un bisel de bisagra por mando y tramo, nombres, huecos de servo dentro de la pieza, spoiler en el extradós
    for tid, f, want, nserv in (("trainer_ctrl", {"wing_method": "ft_fold"}, ("Flap", "Alerón", "Spoiler"), 2),
                                ("trainer_ctrl", {"wing_method": "kfm2"}, ("Flap", "Alerón"), 2),
                                ("fw09_ctrl", {"wing_method": "kfm2"}, ("Elevón", "Flap"), 2),
                                ("fw09_ctrl", {"wing_method": "ft_fold"}, ("Elevón", "Flap"), 2)):
        pl = fb.plans(design(tid, **f))
        wp = [p for p in pl["parts"] if p["id"].startswith("wing_") and not p["id"].startswith("wing_step") and not p["id"].startswith("wing_dbl")]
        texts = [q["text"] for p in wp for q in p["paths"] if q["type"] == "text"]
        for nm in want:
            check(nm in texts, f"{tid}/{f['wing_method']}: falta el mando «{nm}» en el ala")
        serv = [q for p in wp for q in p["paths"] if q["type"] == "text" and q["text"].startswith("servo ")]
        check(len(serv) == nserv, f"{tid}/{f['wing_method']}: {len(serv)} huecos de servo, esperados {nserv}")
        holes = [q for p in wp for q in p["paths"] if q["type"] == "cut" and q.get("hole")]
        check(len(holes) >= nserv, f"{tid}/{f['wing_method']}: huecos de servo sin su corte")
        if "Spoiler" in want:                         # en la lámina el intradós queda por encima de la tira del borde de ataque y el extradós por debajo
            for p in wp:
                t = [q for q in p["paths"] if q["type"] == "text" and q["text"] == "Spoiler"]
                if t:
                    sc = [q for q in p["paths"] if q["type"] == "bfold"][:2]
                    cen = float(np.mean([v[1] for q in sc for v in q["pts"]]))
                    check(all(q["pts"][0][1] < cen - 10 for q in t), "el spoiler no está en el extradós")
            check(any(q["text"] == "Spoiler" for p in wp for q in p["paths"] if q["type"] == "text"), "falta el spoiler")
        if tid == "fw09_ctrl":
            check("flap en un ala volante" in " ".join(pl["warnings"]), "falta el aviso de flap en ala volante")
    check("spoilers no se dibujan" in warns("trainer_ctrl", wing_method="kfm2"), "falta el aviso de spoiler en KFm")
    # numeración del techo seguida (la tapa de batería no cuenta)
    pl = fb.plans(design("trainer"))
    roofs = sorted(p["name"] for p in pl["parts"] if p["name"].startswith("Techo"))
    check(roofs == [f"Techo {k + 1}" for k in range(len(roofs))] or roofs == ["Techo"], f"numeración del techo: {roofs}")
    # densidades
    check(abs(fb.areal_density(fb.foam_params({"foam": {}})) - 4.0) < 0.01, "densidad 5 mm con papel (cartón pluma genérico)")
    check(abs(fb.areal_density(fb.foam_params({"foam": {"material": "dollar_tree"}})) - 2.95) < 0.01, "densidad Dollar Tree 5 mm")
    check(abs(fb.areal_density(fb.foam_params({"foam": {"material": "rigid"}})) - 6.25) < 0.01, "densidad foamboard rígido 5 mm")
    check(abs(fb.areal_density(fb.foam_params({"foam": {"thickness": 6, "paper": False}})) - 2.22) < 0.01, "densidad Depron 6 mm")
    check(abs(fb.areal_density(fb.foam_params({"foam": {"density": 3.3}})) - 3.3) < 1e-9, "densidad propia (pesada)")
    check(fb.foam_params({"foam": {"material": "depron", "paper": True}})["paper"] is False, "el material manda sobre el papel")
    check(fb.foam_params({"foam": {"thickness": 6}})["paper"] is False, "6 mm = sin papel por defecto")
    check(fb.foam_params({"type": "flying_wing"})["wing_method"] == "kfm2", "ala volante: kfm2 por defecto")
    # plancha pequeña: el ala se parte en tramos con llaves
    pl = fb.plans(design("trainer", sheet=[300, 500]))
    check(len(pl["summary"]["wing_tramos"]) >= 2 and any(p["id"].startswith("key_1") for p in pl["parts"]), "plancha pequeña: tramos y llaves")
    # mismas fórmulas que la geometría 3D: cuerda y borde de ataque de la sección en la raíz / punta
    d = ac.normalize_design(design("fw09"))
    pl = fb.plans(design("fw09", wing_method="ft_fold"))
    dv = pl["summary"]["fold"][0]
    check(abs(dv["root"]["chord"] - 220) < 1e-6 and abs(dv["tip"]["chord"] - 130) < 1e-6, "cuerdas raíz/punta del ala volante")
    check(abs(pl["summary"]["cg_x"] - round(fw.cg_x(d["wing"], 0.10), 1)) < 0.06, "CG del ala volante = aircraft_fw")
    v2()
    print(f"\ngeo: {NCHK[0]} comprobaciones, {len(FAILS)} fallos, {time.time() - t_all:.1f} s")


# ---------------------------------------------------------------- mejoras del 15-12-2026 (v2 de los planos)
def _text_rect(q, pad=0.0):
    """Rectángulo (centro, semiejes, ángulo) que ocupa un texto, con el mismo ancho de letra que el servidor."""
    w = fb._tw(q["text"], q.get("size", 4))
    h = q.get("size", 4) * 0.9
    if q.get("role") == "num":
        w = h = 2 * q.get("r", q.get("size", 4))
    return np.asarray(q["pts"][0], float), w / 2 + pad, h / 2 + pad, math.radians(q.get("angle", 0))


def _ink_pts(paths, step=1.0):
    out = []
    for q in paths:
        if q["type"] in ("text", "remove"):
            continue
        P = np.asarray(q["pts"], float)
        if q["closed"]:
            P = np.vstack([P, P[:1]])
        for A, B in zip(P[:-1], P[1:]):
            n = max(1, int(np.hypot(*(B - A)) / step))
            out.append(A + (B - A) * np.linspace(0, 1, n + 1)[:, None])
    return np.vstack(out) if out else np.zeros((0, 2))


def check_labels(name, pl):
    """Cada copia lleva su nº de pieza en un círculo; la etiqueta (nº + nombre + cantidad) queda dentro de la pieza y no pisa líneas."""
    nums = sorted(p["num"] for p in pl["parts"])
    check(nums == list(range(1, len(nums) + 1)), f"{name}: números de pieza {nums}")
    bad = []
    for sh in pl["sheets"]:
        for q in sh["parts"]:
            labs = [t for t in q["paths"] if t["type"] == "text" and t.get("role") in ("num", "name", "qty")]
            nn = [t for t in labs if t.get("role") == "num"]
            check(len(nn) == 1 and nn[0]["text"] == str(q["num"]), f"{name}: {q['id']} sin su nº de pieza")
            outline = np.asarray(q["paths"][0]["pts"], float)
            ink = _ink_pts(q["paths"])
            for t in labs:
                c, a, b, ang = _text_rect(t, -0.25)
                u = np.array([math.cos(ang), math.sin(ang)])
                v = np.array([-u[1], u[0]])
                L = ink - c
                inside = (np.abs(L @ u) < a) & (np.abs(L @ v) < b)
                corners = [c + su * a * u + sv * b * v for su in (-1, 1) for sv in (-1, 1)]
                out = [pt for pt in corners if not poly_inside(pt, outline, tol=0.3)]
                if inside.any() or out:
                    bad.append(f"{q['name']}:{t.get('role')}")
    n_lab = sum(len(sh["parts"]) for sh in pl["sheets"])
    # (alguna pieza diminuta puede quedarse con la etiqueta encima, pero ninguna de las normales)
    check(len(bad) <= max(1, n_lab // 15), f"{name}: etiquetas que pisan líneas o se salen: {bad[:8]} ({len(bad)} de {3 * n_lab})")
    return len(bad)


def v2():
    print("== v2: tipos de línea nuevos, nº de pieza, materiales, DXF por capas")
    # 1) ala plegada: tira del borde de ataque = 2 líneas «bfold» a ±grosor + zona rayada entre ellas; con «peel», papel rayado del extradós
    for curve in ("scores", "peel"):
        pl = fb.plans(design("trainer", wing_method="ft_fold", curve=curve))
        w = next(p for p in pl["parts"] if p["id"] == "wing_1")
        bf = [q for q in w["paths"] if q["type"] == "bfold"]
        rm = [q for q in w["paths"] if q["type"] == "remove"]
        check(len(bf) == 2 and abs(abs(bf[0]["pts"][0][1] - bf[1]["pts"][0][1]) - 10) < 0.05, f"ft_fold/{curve}: tira del BA {len(bf)}")
        foam_rm = [q for q in rm if q.get("what") == "foam"]
        check(len(foam_rm) == 1 and abs(abs(fb._area(foam_rm[0]["pts"])) - 10 * abs(bf[0]["pts"][-1][0] - bf[0]["pts"][0][0])) < 5,
              f"ft_fold/{curve}: rayado de la tira")
        paper_rm = [q for q in rm if q.get("what") == "paper"]
        check(len(paper_rm) == (1 if curve == "peel" else 0), f"ft_fold/{curve}: zona de quitar papel {len(paper_rm)}")
        nsc = len([q for q in w["paths"] if q["type"] == "score"])
        if curve == "scores":
            n_scores = nsc
        else:
            check(nsc < n_scores, f"peel: menos marcas en el extradós ({nsc} vs {n_scores})")
            check(pl["foam"]["curve"] == "peel" and "papel" in " ".join(pl["summary"]["steps"]), "peel en los pasos")
    check(fb.foam_params({"foam": {"curve": "peel", "material": "depron"}})["curve"] == "scores", "sin papel no hay «peel»")
    # 2) KFm con tubo de carbono: ranura = bfold + rayado
    pl = fb.plans(design("trainer", wing_method="kfm2", spar="carbon"))
    w = next(p for p in pl["parts"] if p["id"] == "wing_1")
    check(len([q for q in w["paths"] if q["type"] == "bfold"]) == 2 and any(q["type"] == "remove" for q in w["paths"]), "KFm: ranura del tubo")
    # 3) etiquetas y números
    nb = 0
    for nm, tid, f in (("entrenador", "trainer", {}), ("pod", "trainer", {"fuselage_method": "pod", "spar": "carbon"}),
                       ("ala volante", "fw09", {}), ("kfm", "trainer", {"wing_method": "kfm2"}), ("planeador", "glider", {"wing_method": "kfm2"})):
        pl = fb.plans(design(tid, **f))
        nb += check_labels(nm, pl)
        st = " ".join(pl["summary"]["steps"])
        check("pieza" in st, f"{nm}: los pasos no citan los números de pieza")
        sm = pl["summary"]
        check(sm["tape_m"] > 0 and abs(sm["mass_total_g"] - sm["mass_foam_g"] - sm["mass_glue_g"] - sm["mass_tape_g"]) < 0.2, f"{nm}: peso total")
        mats = " ".join(sm["materials"])
        check("barras" in mats and "m (bisagras" in mats, f"{nm}: materiales sin barras de cola o cinta")
    print(f"   etiquetas que pisan algo (en 5 diseños): {nb}")
    pl = fb.plans(design("trainer"))
    ws = next(s for s in pl["summary"]["steps"] if s.startswith("Une las dos semialas"))
    key = next(p["num"] for p in pl["parts"] if p["id"] == "key_center")
    check(f"llave central (pieza {key})" in ws, f"paso de la llave central: {ws}")
    # 4) materiales: peso según el material y nota en el resumen
    m_g = fb.plans(design("trainer"))["summary"]["mass_foam_g"]
    m_d = fb.plans(design("trainer", material="dollar_tree"))["summary"]["mass_foam_g"]
    m_r = fb.plans(design("trainer", material="rigid"))["summary"]["mass_foam_g"]
    check(m_d < m_g < m_r and abs(m_g / m_d - 4.0 / 2.95) < 0.01, f"pesos por material {m_d} {m_g} {m_r}")
    check("Dollar Tree" in " ".join(fb.plans(design("trainer", material="dollar_tree"))["summary"]["notes"]), "nota del material")
    # 5) DXF por capas: BFOLD y REMOVE (con HATCH), nº de pieza (CIRCLE en TEXT), auditoría de ezdxf sin errores
    import ezdxf
    raw = design("trainer", wing_method="ft_fold", curve="peel")
    data, pl = fb.dxf_zip(raw)
    z = zipfile.ZipFile(io.BytesIO(data))
    doc = ezdxf.read(io.StringIO(z.read("plancha_1.dxf").decode("utf-8")))
    aud = doc.audit()
    check(not aud.has_errors, f"DXF: auditoría con errores {[str(e) for e in aud.errors][:3]}")
    msp = doc.modelspace()
    lay = {}
    for e in msp:
        lay.setdefault((e.dxf.layer, e.dxftype()), 0)
        lay[(e.dxf.layer, e.dxftype())] += 1
    check(lay.get(("BFOLD", "LWPOLYLINE"), 0) >= 2 and lay.get(("REMOVE", "HATCH"), 0) >= 1, f"DXF: capas BFOLD/REMOVE {lay}")
    check(lay.get(("TEXT", "CIRCLE"), 0) == len(pl["sheets"][0]["parts"]), f"DXF: círculos de nº de pieza {lay}")
    check(doc.layers.get("BFOLD").dxf.linetype.upper() == "DOT" and doc.layers.get("SCORE").dxf.linetype.upper() == "DASHED", "DXF: tipos de línea")
    # 6) SVG: rayado como patrón, círculos de nº
    data, pl = fb.svg_zip(raw)
    z = zipfile.ZipFile(io.BytesIO(data))
    root = ET.fromstring(z.read("plancha_1.svg"))
    ns = "{http://www.w3.org/2000/svg}"
    check(len(list(root.iter(ns + "pattern"))) == 2 and any((p.get("class") or "").startswith("remove") for p in root.iter(ns + "path")), "SVG: rayado")
    check(len(list(root.iter(ns + "circle"))) == len(pl["sheets"][0]["parts"]), "SVG: círculos de nº de pieza")
    # 7) PDF: portada con «Cómo leer los planos», nº de pieza en la lista; cada hoja con la regla de 100 mm
    data, pl = fb.pdf(raw, "A4")
    p = os.path.join(OUT, "v2_entrenador_peel_A4.pdf")
    open(p, "wb").write(data)
    if subprocess.run(["which", "pdftotext"], capture_output=True).returncode == 0:
        txt = subprocess.run(["pdftotext", "-layout", p, "-"], capture_output=True, text=True).stdout
        check("Cómo leer los planos" in txt and "Tira (pliegue B/C)" in txt, "PDF: falta «Cómo leer los planos»")
        check("regla de control: 100 mm" in txt, "PDF: falta la regla de control")
    print(f"   cuadrados de 100 mm en hojas de planos (donde caben sin tapar piezas): {NSQ[0]}")


# ---------------------------------------------------------------- aviones v3 (22-12-2026): mech3d/foam_v3.py
class Mirror:
    """El lado izquierdo de un sólido."""

    def __init__(self, q):
        self.q = q

    def inside(self, P, e=0.0):
        return self.q.inside(np.asarray(P) * (1, -1, 1), e)

    def sample(self, *a):
        return self.q.sample(*a) * (1, -1, 1)


class Tube:
    """Tubo comprado (viga de cola de carbono): cuenta para saber si la cola está sujeta."""

    def __init__(self, r):
        self.A, self.B, self.r = r.P[0], r.P[-1], r.r

    def inside(self, P, e=0.0):
        u = (self.B - self.A) / np.linalg.norm(self.B - self.A)
        q = np.asarray(P, float) - self.A
        s = q @ u
        return (s > e) & (s < np.linalg.norm(self.B - self.A) - e) & (np.linalg.norm(q - s[:, None] * u, axis=1) < self.r - e)

    def sample(self, step=5.0, e=0.05):
        n = max(2, int(np.linalg.norm(self.B - self.A) / step))
        return np.vstack([self.A + (self.B - self.A) * np.linspace(0.002, 0.998, n)[:, None] + [0, a * (self.r - e), b * (self.r - e)] for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))])


class Bought:
    """Ficha mínima de algo comprado, para mezclarlo con las piezas."""

    def __init__(self, pid):
        self.id, self.group = pid, "rod"


def solids(parts, extra=()):
    out = []
    for pid, _, _, S in extra:
        if pid == "boom":
            for r in S:
                q = Tube(r)
                V = q.sample()
                out.append((Bought(pid), q, V.min(0), V.max(0)))
                if r.both:
                    out.append((Bought(pid), Mirror(q), V.min(0) * (1, -1, 1) - (0, 2 * r.r, 0), V.max(0) * (1, -1, 1) + (0, 2 * r.r, 0)))
    for p in parts:
        for s in p.__dict__.get("sols", []):
            V = s.mesh()[0]
            lo, hi = V.min(0), V.max(0)
            out.append((p, s, lo, hi))
            if s.both:
                out.append((p, Mirror(s), np.array([lo[0], -hi[1], lo[2]]), np.array([hi[0], -lo[1], hi[2]])))
    return out


def overlaps(S, step=5.0, e=0.6):
    """Piezas que se meten una en otra más de `e` mm: {(id, id): (puntos, de cuántos, caja)}. Cada plancha se muestrea por dentro."""
    bad = {}
    for i, (p, s, lo, hi) in enumerate(S):
        P = s.sample(step, e)
        if not len(P):
            continue
        for j, (q, r, lo2, hi2) in enumerate(S):
            if i == j or p is q and (p.group in ("wing", "spar") or p.id == "htail_half" and type(s) is type(r)) or (lo > hi2 - e).any() or (lo2 > hi - e).any():
                continue
            k = ((P > lo2) & (P < hi2)).all(1)
            if k.any():
                m = r.inside(P[k], e)
                if m.any():
                    key, n, Q = tuple(sorted((p.id, q.id))), int(m.sum()), P[k][m]
                    if n > bad.get(key, (0,))[0]:
                        bad[key] = (n, len(P), Q.min(0).round(1).tolist(), Q.max(0).round(1).tolist())
    return bad


def floating(S, gap=1.0):
    """Piezas que no tocan (a menos de `gap` mm) al resto del avión: grupos sueltos."""
    n = len(S)
    root = list(range(n))
    first = {}
    for i, (p, s, *_) in enumerate(S):                       # una pieza con su mando (bisagra) es una sola
        root[i] = first.setdefault((p.id, isinstance(s, Mirror)), i)

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for i, (p, s, lo, hi) in enumerate(S):
        P = s.sample(5.0, 0.05)
        q = getattr(s, "q", s)
        if hasattr(q, "C"):                                  # y el canto entero (un apoyo inclinado se escapa de la cuadrícula)
            A = np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.hypot(*(b - a)) / 5) + 1), endpoint=False)[:, None] for c in q.C for a, b in zip(c, np.roll(c, -1, 0))])
            E = np.vstack([q.m.pos(A[:, 0], A[:, 1], w) for w in (q.w0, 0.5 * (q.w0 + q.w1), q.w1)])
            P = np.vstack([P, E * (1, -1, 1) if isinstance(s, Mirror) else E])
        for j, (q, r, lo2, hi2) in enumerate(S):
            if find(i) == find(j) or (lo > hi2 + gap).any() or (lo2 > hi + gap).any():
                continue
            k = ((P > lo2 - gap) & (P < hi2 + gap)).all(1)
            if k.any() and r.inside(P[k], -gap).any():
                root[find(i)] = find(j)
    g = {}
    for i in range(n):
        g.setdefault(find(i), set()).add(S[i][0].id)
    g = sorted(g.values(), key=len, reverse=True)
    return g[1:]


def v3base(**k):
    """Avioneta v3 normalita a la que se le cambian cosas."""
    d = {"name": "Prueba", "wing": {"airfoil": "clarky-il", "span": 1000, "root_chord": 190, "tip_chord": 150, "sweep": 8, "dihedral": 2, "twist": -1, "x": 215, "z": 52},
         "fuselage": {"on": True, "kind": "cabin", "length": 760, "width": 100, "height": 132, "nose": 150},
         "htail": {"on": True, "span": 360, "root_chord": 115, "tip_chord": 85, "sweep": 15, "x": 640, "z": 10},
         "vtail": {"on": True, "height": 140, "root_chord": 125, "tip_chord": 75, "sweep": 40, "x": 632, "z": 14}, "gear": {"kind": "tricycle"}}
    for a, b in k.items():
        if isinstance(b, dict) and isinstance(d.get(a), dict):
            d[a] = dict(d[a], **b)
        else:
            d[a] = b
    return d


def types_cases():
    """Los tipos de avión de la galería (data/types.json), en sus tres envergaduras, tal como los calcula la página (tests/gen_v3_types.mjs)."""
    out, folder = [], os.path.join(ROOT, "docs/avion/tests/designs")
    order = [t["id"] for t in json.load(open(os.path.join(ROOT, "app/static/plane/data/types.json")))["types"]]
    for tid in order:
        q = json.load(open(os.path.join(folder, tid + ".json")))
        out += [(f"{tid}_{k}", dict(r, name=f"{q['name']} ({k})"), dict(r.get("foam") or {})) for k, r in q["designs"].items()]
    return out


def methods_cases():
    """Cada tipo de la galería (envergadura normal) con los demás métodos de construcción."""
    return [(f"{n[:-4]}_{m}", r, f) for n, r, _ in types_cases() if n.endswith("_def") for m, f in
            (("kfm_carbono", {"wing_method": "kfm2", "spar": "carbon"}), ("pod_brocheta", {"fuselage_method": "pod", "spar": "skewer"}), ("depron", {"thickness": 6, "paper": False, "sheet": [600, 1000]}))]


def v3cases():
    """(nombre, diseño, foam)."""
    D = json.load(open(os.path.join(ROOT, "docs/avion/tests/v3_designs.json")))
    out = [(k, d, {}) for k, d in D.items()]
    low = {"wing": {"z": -34, "x": 215}, "fuselage": {"kind": "sport", "height": 110}}
    for t in ("conventional", "t", "cruciform", "v", "inv_v", "twin", "h", "none"):          # colas × fuselaje de caja, vigas y tubo
        T = {"type": t, "vangle": 36, "fin_y": 120 if t == "twin" else 0, "cant": 12 if t == "twin" else 0, "ventral": 0.25 if t in ("twin", "h") else 0}
        ex = {}
        if t == "none":
            ex = {"wing2": {"on": True, "role": "canard", "z": 0, "x": 30, "span": 380}, "wing": {"x": 420}, "engines": {"layout": "pusher"}, "gear": {"kind": "none"}}
        out.append((f"cola_{t}", v3base(tail=T, **ex), {}))
        if t != "none":
            out.append((f"tubo_{t}", v3base(tail=T, fuselage={"kind": "pod_boom", "length": 330, "width": 70, "height": 84, "nose": 80}, wing={"x": 150, "z": 30}, gear={"kind": "skid"}), {}))
            out.append((f"tubo_carbono_{t}", v3base(tail=T, fuselage={"kind": "pod_boom", "length": 330, "width": 70, "height": 84, "nose": 80}, wing={"x": 150, "z": 30}, gear={"kind": "skid"}), {"spar": "carbon"}))
        if t in ("conventional", "twin", "h", "inv_v", "t"):
            T2 = dict(T, fin_y=170 if t == "twin" else 0, ventral=0, cant=0)
            out.append((f"doble_{t}", v3base(tail=T2, fuselage={"kind": "twin_boom", "length": 420, "width": 100, "height": 116, "nose": 100}, wing={"x": 190, "z": 44}, htail={"z": 40},
                                             vtail={"z": 42}, engines={"layout": "pusher"}), {"spar": "carbon"} if t == "h" else {}))
    out.append(("cola_t_baja", v3base(tail={"type": "t"}, **low), {}))
    out.append(("cola_twin_ala", v3base(tail={"type": "none", "fins": 2, "fin_y": 150}, wing={"shape": "delta", "span": 800, "root_chord": 420, "tip_chord": 90, "sweep": 330, "x": 180, "z": 4, "dihedral": 0,
                                        "airfoil": "naca2412-il"}, vtail={"x": 470, "height": 130}, fuselage={"kind": "sport", "length": 700}), {}))
    out.append(("delta_plegada", v3base(tail={"type": "none", "fins": 2, "fin_y": 130}, wing={"shape": "delta", "span": 760, "root_chord": 230, "tip_chord": 110, "sweep": 150, "x": 300, "z": 4, "dihedral": 0},
                                        vtail={"x": 440, "root_chord": 100, "tip_chord": 60}, fuselage={"kind": "sport", "length": 640}), {"wing_method": "ft_fold"}))
    for k in ("classic", "cabin", "sport", "warbird", "barnstormer", "racer", "glider", "airliner", "cargo", "jet", "flying_boat", "profile"):
        ln = {"profile": 780}.get(k, 780)
        out.append((f"fus_{k}", v3base(fuselage={"kind": k, "length": ln, "width": 12 if k == "profile" else 100, "height": 140 if k == "profile" else 116}, wing={"z": 0 if k == "profile" else 40},
                                       htail={"x": 655, "z": 4 if k == "profile" else 12}, vtail={"x": 645, "z": 8 if k == "profile" else 16}), {}))
    for e in ("nose", "none", "twin", "quad", "pusher", "pylon", "edf", "edf_pods"):
        k = {"edf": "jet", "edf_pods": "airliner"}.get(e, "sport")
        out.append((f"motor_{e}", v3base(engines={"layout": e, "prop_d": 178, "edf_d": 50, **({"y": [0.28, 0.6]} if e == "quad" else {})}, fuselage={"kind": k, "length": 820, "width": 100, "height": 112},
                                         wing={"z": 30 if e != "edf" else 8, "span": 1200}, htail={"x": 700}, vtail={"x": 690}), {}))
    out.append(("motor_edf_cola", v3base(engines={"layout": "edf_pods", "edf_d": 50, "mount": "tail"}, fuselage={"kind": "airliner", "length": 820, "height": 112}, tail={"type": "t"}, htail={"x": 700}, vtail={"x": 690}), {}))
    for g in ("none", "tricycle", "taildragger", "skid", "floats"):
        out.append((f"tren_{g}", v3base(gear={"kind": g, "spats": g == "taildragger", "wheel_d": 60}, mass={"target_g": 900}), {}))
    out.append(("tren_ala_baja", v3base(gear={"kind": "taildragger", "wheel_d": 60}, **low), {}))
    st = {"on": True, "kind": "N", "y": [0.62], "cabane": True}
    bi = dict(wing={"x": 190, "z": -46, "root_chord": 150, "tip_chord": 150, "sweep": 0, "airfoil": "clarky-il"}, fuselage={"kind": "barnstormer", "height": 112, "width": 92}, gear={"kind": "taildragger"})
    for k in ("I", "N", "V", "X"):
        out.append((f"bi_{k}", v3base(wing2={"on": True, "role": "upper", "x": 160, "z": 105}, struts=dict(st, kind=k), **bi), {}))
    for m in ("ft_fold", "kfm2", "flat"):
        for sp in ("foam_box", "carbon", "skewer"):
            out.append((f"bi_{m}_{sp}", v3base(wing2={"on": True, "role": "upper", "x": 165, "z": 108, "incidence": 1.0, "dihedral": 0}, struts=dict(st, y=[0.45, 0.8]), **bi), {"wing_method": m, "spar": sp}))
    out.append(("bi_atras", v3base(wing2={"on": True, "role": "upper", "x": 235, "z": 100}, struts=st, **bi), {}))
    out.append(("bi_3mm", v3base(wing2={"on": True, "role": "upper", "x": 160, "z": 105}, struts=st, **bi), {"thickness": 3}))
    out.append(("bi_depron6", v3base(wing2={"on": True, "role": "upper", "x": 160, "z": 105}, struts=st, **bi), {"thickness": 6, "paper": False}))
    out.append(("bi_plancha_pequena", v3base(wing2={"on": True, "role": "upper", "x": 160, "z": 105}, struts=st, **bi), {"sheet": [400, 500]}))
    out.append(("bi_pod", v3base(wing2={"on": True, "role": "upper", "x": 160, "z": 105}, struts=st, **bi), {"fuselage_method": "pod"}))
    out.append(("monte", v3base(struts={"on": True, "kind": "wing", "y": [0.5]}), {}))
    out.append(("parasol", v3base(wing={"z": 105}, struts={"on": True, "kind": "N", "cabane": True}), {}))
    pan = [{"y": 200, "chord": 185, "x": 2, "dihedral": 9}, {"y": 380, "chord": 160, "x": 14, "dihedral": 3}]
    out.append(("poliedro", v3base(wing={"shape": "panels", "panels": pan, "tip": "round", "dihedral": 1}), {}))
    out.append(("poliedro_kfm", v3base(wing={"shape": "panels", "panels": pan, "tip": "raked", "dihedral": 1}), {"wing_method": "kfm2", "spar": "carbon"}))
    out.append(("gaviota", v3base(wing={"shape": "panels", "panels": [{"y": 130, "chord": 190, "x": 0, "dihedral": 0}], "dihedral": 11}), {}))
    out.append(("eliptica", v3base(wing={"shape": "elliptic", "root_chord": 210}, htail={"shape": "elliptic"}), {}))
    out.append(("eliptica_kfm", v3base(wing={"shape": "elliptic", "root_chord": 210}, htail={"shape": "elliptic"}), {"wing_method": "kfm2"}))
    out.append(("cola_diedro", v3base(htail={"dihedral": 8, "tip": "round"}), {}))
    out.append(("sin_fuselaje", v3base(tail={"type": "t"}, fuselage={"on": False}), {}))
    return out


def fold_v3(name, d, W):
    """Lámina plegada de TODAS las alas, comprobada con un cálculo aparte (perfil a 601 puntos y planta interpolada de los nodos)."""
    n = 0
    for k, wc in W.items():
        if wc.method != "ft_fold":
            continue
        w, t = d[k], wc.t
        nd = ac.plan_nodes(dict(w, tip="square"))
        ys, L = [q[0] for q in nd], w["span"] / 2
        afr, aft = ac.get_airfoil(w["airfoil"]), ac.get_airfoil(w["tip_airfoil"] or w["airfoil"])
        for y0, y1, ps in wc.tr:
            cosL = ps["skin"].dev["cosL"]
            for y, key in ((y0, "root"), (y1, "tip")):
                c, dv = float(np.interp(y, ys, [q[1] for q in nd])), ps["skin"].dev[key]
                check(abs(dv["chord"] - c) < 0.02 * c if w["shape"] == "elliptic" else abs(dv["chord"] - c) < 0.05, f"{name}/{k}: cuerda en y={y:.0f}: {dv['chord']} en vez de {c:.2f}")
                c, f = dv["chord"], y / L
                g = 0.5 * (1 - np.cos(np.pi * np.arange(601) / 600)) * c
                zu, zl = (np.interp(g / c, afr["xs"], afr[q] + (aft[q] - afr[q]) * f) * c for q in ("zu", "zl"))
                arc = lambda z: float(np.hypot(np.diff(g) * cosL, np.diff(z)).sum())
                lo = 2 * t + arc(zl) - 6
                xh = min([1.0] + [q["hinge"] for q in wc.ctrls]) * c
                hi = 2 * t + arc(zl) + arc(np.maximum(zu, zl + 2 * t)) + 0.06 * c + 4
                check(lo + 0.45 * xh < dv["total"] < hi, f"{name}/{k}: lámina de {dv['total']} mm en y={y:.0f}, debe estar entre {lo + 0.45 * xh:.0f} y {hi:.0f}")
                if not wc.ctrls:
                    im = int(np.argmax(zu - zl))
                    m, i = 0.5 * (zu + zl), np.arange(601)
                    ZL, UP = np.where(i <= im, np.minimum(zl, m - t), zl), np.where(i <= im, np.maximum(zu, m + t), np.maximum(zu, zl + 2 * t))
                    check(abs(dv["total"] - (2 * t + arc(ZL) + arc(UP))) < 1.0, f"{name}/{k}: lámina sin mandos {dv['total']} ≠ {2 * t + arc(ZL) + arc(UP):.2f}")
                n += 1
    return n


def mates(name, d, ctx, parts):
    """Encajes: lengüetas en sus ranuras (justas), piso y techo tan largos como su borde del lateral, varillas en sus agujeros, plantillas."""
    from mech3d import foam_v3 as f3
    t = ctx["W"]["wing"].t
    by = {p.id: p for p in parts}
    n = 0
    ins = lambda p, P, e=0.0: any(s.inside(np.array([P], float), e)[0] or s.both and s.inside(np.array([P], float) * (1, -1, 1), e)[0] for s in p.sols)
    # --- cuadernas en los laterales
    box = ctx.get("box")
    if box is not None and hasattr(box, "formers"):
        sides = [p for p in parts if p.id.startswith("side_") and not p.id.startswith("side_key")]
        ty = ctx.get("twin", 0.0)                                # dos cuerpos: la caja está dibujada en el marco de uno
        for q in box.formers:
            if not q.get("tab"):
                continue
            x, (z0, z1), y = q["x"] + t / 2, q["tab"], ty + box.half(q["x"] + t / 2) - t / 2
            host = [p for p in sides if p.box[0] < x < p.box[1]]
            ok = check(len(host) == 1, f"{name}: «{q['name']}» sin lateral") and check(ins(q["part"], (x, y, (z0 + z1) / 2)), f"{name}: la lengüeta de «{q['name']}» no llega al lateral")
            if ok:
                check(not ins(host[0], (x, y, (z0 + z1) / 2)), f"{name}: falta la ranura de «{q['name']}» en el lateral")
                e = 1.2 + 0.6 * abs(box.slip(x))              # (costado inclinado: ranura algo más larga)
                for P in ((x - t / 2 - e, y, (z0 + z1) / 2), (x + t / 2 + e, y, (z0 + z1) / 2), (x, y, z0 - 1.2), (x, y, z1 + 1.2)):
                    check(ins(host[0], P), f"{name}: la ranura de «{q['name']}» es demasiado grande o cae en el borde ({np.round(P, 1)})")
                n += 1
        # --- piso y techo: el borde largo mide lo mismo que el borde del lateral que pega con él
        for which, L in (("bot", box.floors), ("top", box.roofs)):
            for p, m, O, a, b, _ in L:
                k = len(O) // 2
                got = float(np.hypot(*np.diff(O[:k], axis=0).T).sum())
                X = np.linspace(a + 0.03, b - 0.03, 700)
                P = box.top if which == "top" else box.bot
                want = float(np.sqrt(np.diff(X) ** 2 + np.diff(np.interp(X, box.X, box.a)) ** 2 + np.diff(np.interp(X, P[:, 0], P[:, 1])) ** 2).sum())
                check(abs(got - want) < 0.6 + 0.006 * want, f"{name}: «{p.name}» mide {got:.1f} mm de borde y el lateral {want:.1f}")
                check(abs(np.ptp(O[:, 1]) - 2 * (max(box.half(x) for x in X) - t)) < 0.8, f"{name}: ancho de «{p.name}»")
                n += 1
    # --- cola: lengüetas de la deriva (o de la punta del estabilizador) en las ranuras de la otra placa
    G = ctx.get("tail", {})
    host = by.get("htail") or by.get("htail_half")
    if G.get("tabs") and host is not None and G.get("fin_host") in (None, "htail", "tip"):
        fin = by.get("vtail")
        for a, b in G["tabs"]:
            z = G["seat"] - t / 2
            if G.get("fin_host") == "tip":
                h = ac.surfaces(d)["htail"]
                y, tab, slot = h.L + t / 2, host, fin
                z = float(h.wpoint(1.0, 0.5)[2]) + G["zc"]
                near = [(0, 0, t / 2 + 1.2), (0, 0, -t / 2 - 1.2)]
            else:
                y, tab, slot = ctx.get("twin", 0.0), fin, host      # (dos cuerpos: una deriva en cada uno)
                if fin.fin.S.twin:
                    y = float(np.mean([s.sample(3.0, 0.3)[:, 1].mean() for s in fin.sols[:1]]))
                    Q = fin.fin.map.pos((a + b) / 2, fin.fin.zl - t / 2, 0.0)          # el centro de la lengüeta, con su inclinación
                    y, z = float(Q[1]), float(Q[2])
                near = [(0, t / 2 + 1.6 + (0.3 * t if fin.fin.S.twin else 0), 0), (0, -t / 2 - 1.6 - (0.3 * t if fin.fin.S.twin else 0), 0)]
            C = np.array([(a + b) / 2, y, z])
            check(ins(tab, C), f"{name}: la lengüeta X={a:.0f}–{b:.0f} no llega a su ranura")
            check(not ins(slot, C), f"{name}: falta la ranura de la lengüeta X={a:.0f}–{b:.0f} en «{slot.name}»")
            for e in near + [(-(b - a) / 2 - 1.6, 0, 0), ((b - a) / 2 + 1.6, 0, 0)]:
                check(ins(slot, C + e), f"{name}: la ranura X={a:.0f}–{b:.0f} de «{slot.name}» queda floja o en el borde ({np.round(C + e, 1)})")
            n += 1
    # --- derivas sobre un ala: la ranura de la cara de arriba mide lo que la lengüeta (con su holgura) y cae dentro de la pieza que la lleva
    if G.get("fin_host") in ctx["W"]:
        w = ctx["W"][G["fin_host"]]
        for a, b in G["tabs"]:
            H = [q["pts"] for _, _, ps in w.tr for p in ps.values() for q in p.paths if q["type"] == "cut" and q.get("hole") and not q.get("rod") and len(q["pts"]) == 4]
            L = [sorted(float(np.hypot(*np.subtract(h[i], h[i - 1]))) for i in range(4)) for h in H]
            check(any(abs(l[0] - t - f3.SLOT) < 0.1 and (b - a) - 0.5 < l[3] < 1.06 * (b - a) + 1.5 for l in L), f"{name}: sin ranura en el ala para la lengüeta X={a:.0f}–{b:.0f} ({L})")
            n += 1
    # --- varillas de los montantes: cada extremo pasa por el centro de su agujero en el ala
    rods = [(np.array(r.P[0]), np.array(r.P[-1])) for i, _, _, S in ctx["extra3d"] if i.startswith(("strut", "cabane")) for r in S]
    for k, side, P in ctx.get("rod_holes", []):
        ds = []
        for A, B in rods:
            u = (B - A) / np.linalg.norm(B - A)
            ds.append(float(np.linalg.norm(np.cross(P - A, u))))
        check(min(ds) < ROD_TOL, f"{name}: agujero de varilla en {k} a {min(ds):.2f} mm de la varilla más cercana")
        n += 1
    # --- plantillas
    for p in parts:
        if p.id.endswith("dihedral_gauge") or "dihedral_gauge_" in p.id:
            w = d[p.wing]
            dih = [q[3] for q in ac.plan_nodes(w)]
            want = 2 * dih[0] if p.id.endswith("dihedral_gauge") else None
            if want is None:
                ys = [q[0] for q in ac.plan_nodes(w)]
                i = int(np.argmin(np.abs(np.array(ys) - p.brk)))
                want = dih[i] - dih[i - 1]
            O = np.asarray(p.paths[0]["pts"])
            hi = O[np.argsort(-O[:, 1])]
            top = sorted([q for q in O if q[1] > 1], key=lambda q: q[0])
            got = math.degrees(math.atan2(top[-1][1] - top[0][1], top[-1][0] - top[0][0]))
            check(abs(got - abs(want)) < 0.05, f"{name}: {p.id} mide {got:.2f}° y debe medir {abs(want):.2f}°")
            n += 1
        if p.id == "vtail_jig":
            O = np.asarray(p.paths[0]["pts"])
            c, r = O[np.argmin(np.abs(O[:, 0] - O[:, 0].mean()) - O[:, 1] * 1e-3)], O[np.argmax(O[:, 1])]
            got = math.degrees(math.atan2(abs(r[1] - c[1]), abs(r[0] - c[0])))
            check(abs(got - d["tail"]["vangle"]) < 0.05, f"{name}: plantilla en V de {got:.2f}°")
            n += 1
        if hasattr(p, "jig"):
            J = p.jig
            lo, hi = d[J["lo"]], d[J["hi"]]
            check(abs(J["stagger"] - (hi["x"] - lo["x"])) < 1.2 + 0.03 * abs(hi.get("incidence", 0)) * hi["root_chord"], f"{name}: decalaje de la plantilla {J['stagger']} ≠ {hi['x'] - lo['x']}")
            check(abs(J["gap"] - (hi["z"] - lo["z"])) < 0.3 + 0.03 * (abs(hi.get("incidence", 0)) + abs(lo.get("incidence", 0))) * hi["root_chord"], f"{name}: separación de la plantilla")
            check(abs(J["decalage"] - (hi.get("incidence", 0) - lo.get("incidence", 0))) < 1e-6, f"{name}: decalaje angular")
            # el contorno toca las dos alas y no se mete en ellas
            A, B = ctx["W"][J["lo"]], ctx["W"][J["hi"]]
            C = np.array(J["contour"])
            P = np.c_[C[:, 0], np.full(len(C), J["y"]), C[:, 1]]
            for w in (A, B):
                m = [s.inside(P, 0.5).any() for _, _, ps in w.tr for q in ps.values() for s in q.sols]
                check(not any(m), f"{name}: la plantilla de decalaje se mete en {w.label}")
                g = [s.inside(P, -0.6).any() for _, _, ps in w.tr for q in ps.values() for s in q.sols]
                check(any(g), f"{name}: la plantilla de decalaje no toca {w.label}")
            n += 1
    return n


ROD_TOL = 0.35


def v3(only=None, pool=None):
    from mech3d import foam_v3 as f3
    t0, tot, slow = time.time(), {"mates": 0, "folds": 0, "pieces": 0}, []
    if only and re.fullmatch(r"\d+/\d+", only):              # «v3 2/3»: el segundo tercio (para repartir la prueba en varios procesos)
        i, n = (int(q) for q in only.split("/"))
        cases = (pool or v3cases)()[i - 1::n]
    else:
        cases = [c for c in (pool or v3cases)() if not only or any(o in c[0] for o in only.split(","))]
    pdfs = {"biplane": "A4", "triplane": "Letter", "glider_v": "A4", "twin_boom": "Legal", "cargo": "A4", "jet": "Oficio", "seaplane": "A4", "floatplane": "Letter", "pod": "A4", "h_tail": "A4",
            "cola_cruciform": "A4", "poliedro": "A4", "bi_3mm": "Letter", "profile": "A4", "airliner": "A4"}
    for name, raw, foam in cases:
        raw = dict(copy.deepcopy(raw), foam=foam, build={"method": "foamboard"})
        d, fo = fb.design_and_foam(raw)
        if not ac.is_v3(d):                                    # tipos clásicos y alas volantes: van por el camino de siempre
            t1 = time.time()
            pl = fb.plans(raw)
            check_plans(name, raw, pl, fold=False, small=True)
            check(60 < pl["summary"]["mass_total_g"] < 1.1 * d["mass"]["target_g"], f"{name}: peso {pl['summary']['mass_total_g']} g de {d['mass']['target_g']}")
            print(f"{'.' if not FAILS else '!'} {name} (clásico): {len(pl['parts'])} piezas, {pl['summary']['sheets']} planchas, {pl['summary']['mass_total_g']:.0f} g, {time.time() - t1:.1f} s", flush=True)
            slow.append((time.time() - t1, name))
            continue
        ctx = fb._ctx()
        parts, tramos, info = f3.build(d, fo, ctx)
        S = solids(parts, ctx["extra3d"])
        ov = {k: v for k, v in overlaps(S).items() if v[0] > 4 and v[0] > 0.004 * v[1]}
        check(not ov, f"{name}: piezas que se meten una en otra: {ov}")
        fl = [g for g in floating(S) if name != "sin_fuselaje" if not all(q.startswith(("wheel", "spat")) for q in g)]      # (las ruedas van en su alambre)
        check(not fl, f"{name}: piezas sueltas (no tocan al resto): {fl}")
        tot["mates"] += mates(name, d, ctx, parts)
        tot["folds"] += fold_v3(name, d, ctx["W"])
        nt = time.time()
        pl = fb.plans(raw)
        dt = time.time() - nt
        slow.append((dt, name))
        check_plans(name, raw, pl, fold=False)
        check_labels(name, pl)
        tot["pieces"] += len(pl["parts"])
        sm = pl["summary"]
        ids, names = [p["id"] for p in pl["parts"]], [p["name"] for p in pl["parts"]]
        check(len(set(ids)) == len(ids), f"{name}: ids repetidos {[i for i in ids if ids.count(i) > 1][:4]}")
        check(len(set(names)) == len(names), f"{name}: nombres repetidos {[i for i in names if names.count(i) > 1][:4]}")
        steps = " ".join(sm["steps"])
        cited = set()
        for m in re.findall(r"piezas? ([0-9–, y]+)", steps):
            for r in re.findall(r"(\d+)(?:–(\d+))?", m):
                cited |= set(range(int(r[0]), int(r[1] or r[0]) + 1))
        miss = [f"{p['num']} {p['id']}" for p in pl["parts"] if p["num"] not in cited and not re.search(r"side_key|floor_key|boom_key|tail_riser|tail_skid|strut_pad|tail_mount|v_wedge|vtail_jig", p["id"])]
        check(not miss, f"{name}: piezas que ningún paso cita: {miss}")
        check(cited <= {p["num"] for p in pl["parts"]}, f"{name}: los pasos citan piezas que no existen")
        check("()" not in steps and "nan" not in json.dumps(pl).lower().replace("nano", ""), f"{name}: texto o números vacíos")
        mids = {m["part"] for m in pl["model3d"]}
        no3d = [i for i, p in zip(ids, pl["parts"]) if i not in mids and p["group"] != "template"]
        check(not [i for i in no3d if i not in ("strut_pad", "tail_gusset", "windscreen", "duct_sheet")], f"{name}: piezas que faltan en la vista 3D: {no3d}")
        for m in pl["model3d"]:
            check(len(m["mesh"]["v"]) % 3 == 0 and max(m["mesh"]["i"]) < len(m["mesh"]["v"]) // 3, f"{name}: malla de {m['id']}")
        check(60 < sm["mass_total_g"] < 1.1 * d["mass"]["target_g"], f"{name}: peso {sm['mass_total_g']} g de {d['mass']['target_g']}")
        page = pdfs.get(name)
        if page:
            data, _ = fb.pdf(raw, page)
            check_pdf(f"v3_{name}", data, pl, page)
            check_svg(name, fb.svg_zip(raw)[0], pl)
            check_dxf(name, fb.dxf_zip(raw)[0], pl)
        print(f"{'.' if not FAILS else '!'} {name}: {len(ids)} piezas, {sm['sheets']} planchas, {sm['mass_total_g']:.0f} g, {dt:.1f} s, {len(pl['warnings'])} avisos", flush=True)
    if not only and not pool:
        w = lambda nm: " | ".join(next(fb.plans(dict(copy.deepcopy(r), foam=f))["warnings"] for n, r, f in v3cases() if n == nm))
        for nm, txt in (("eliptica", "se aproxima con 3 tramos"), ("floatplane", "fondo plano"), ("seaplane", "rediente"), ("jet", "ventanas en los costados"), ("airliner", "cajas cuadradas"),
                        ("warbird", "versión de caja"), ("cola_twin_ala", "")):
            check(txt in w(nm), f"{nm}: falta el aviso «{txt}»: {w(nm)[:200]}")
    slow.sort(reverse=True)
    check(np.median([q[0] for q in slow]) < 4 or os.getloadavg()[0] > 16, f"planos lentos: {slow[:4]}")
    print(f"\nv3: {len(cases)} diseños, {tot['pieces']} piezas, {tot['mates']} encajes y plantillas, {tot['folds']} láminas, {NCHK[0]} comprobaciones, {len(FAILS)} fallos, "
          f"{time.time() - t0:.0f} s; planos: mediana {np.median([q[0] for q in slow]):.1f} s, máx. {slow[0][0]:.1f} s ({slow[0][1]})")


def old(folder):
    """Diseños v1/v2: los mismos planos (JSON y PDF) que con el código de `folder` (la copia de antes de v3)."""
    js = os.path.join(OUT, "_old.json")
    code = ("import sys, json, hashlib\nsys.path.insert(0, sys.argv[1])\nimport mech3d.foamboard as fb\nassert fb.__file__.startswith(sys.argv[1]), fb.__file__\nR = {}\n"
            "for k, raw in json.load(open(sys.argv[2])).items():\n    pl = json.loads(fb.plans_json(raw)); pl.pop('hash', None)\n"
            "    R[k] = [hashlib.sha1(json.dumps(pl, sort_keys=True).encode()).hexdigest(), hashlib.sha1(fb.pdf(raw, 'A4')[0]).hexdigest()]\nprint(json.dumps(R))\n")
    raws = {n: design(t, **f) for n, t, f in CASES}
    raws["vacio"] = {}
    for tid in ("trainer", "glider", "sport", "fw09", "fw12"):
        for wm in ("ft_fold", "kfm2", "flat"):
            for sp in ("foam_box", "carbon", "skewer"):
                for fm in ("box", "pod"):
                    raws[f"{tid}/{wm}/{sp}/{fm}"] = design(tid, wing_method=wm, spar=sp, fuselage_method=fm, curve="peel" if sp == "skewer" else "scores")
    json.dump(raws, open(js, "w"))
    R = []
    for f in (os.path.abspath(folder), ROOT):
        r = subprocess.run([sys.executable, "-c", code, f, js], capture_output=True, text=True, cwd="/")
        if not check(r.returncode == 0, f"no corre el código de {f}: {r.stderr[-600:]}"):
            return
        R.append(json.loads(r.stdout))
    os.remove(js)
    for k in raws:
        check(R[0][k] == R[1][k], f"{k}: los planos cambiaron")
    print(f"old: {len(raws)} diseños v1/v2, {len(FAILS)} distintos")


# ---------------------------------------------------------------- API
def req(port, path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method or ("POST" if body is not None else "GET"),
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as f:
            return f.status, f.headers, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def api(port):
    t0 = time.time()
    for name, tid, foam in [("api_entrenador", "trainer", {"fuselage_method": "pod"}), ("api_ala_volante", "fw09", {"wing_method": "kfm2"}),
                            ("api_mandos", "trainer_ctrl", {"wing_method": "ft_fold"}), ("api_plancha_minima", "trainer", {"sheet": [150, 200]})]:
        raw = design(tid, **foam)
        t = time.time()
        st, h, b = req(port, "/api/plane/foam", raw)
        dt = time.time() - t
        check(st == 200 and h.get("content-type", "").startswith("application/json"), f"{name}: /foam {st}")
        pl = json.loads(b)
        check(pl["summary"]["sheets"] == len(pl["sheets"]) >= 1, f"{name}: /foam planchas")
        check_plans(name, raw, pl)
        print(f"   {name}: /foam {dt:.2f} s, {len(b) // 1024} KB, {pl['summary']['sheets']} planchas")
        for page in ("A4", "Letter"):
            st, h, b = req(port, f"/api/plane/foam/pdf?page={page}", raw)
            check(st == 200 and h.get("content-type") == "application/pdf" and "attachment" in h.get("content-disposition", ""),
                  f"{name}: /foam/pdf {page} {st}")
            check_pdf(f"{name}_api", b, pl, page)
        st, h, b = req(port, "/api/plane/foam/svg", raw)
        check(st == 200 and h.get("content-type") == "application/zip", f"{name}: /foam/svg {st}")
        check_svg(name, b, pl)
        st, h, b = req(port, "/api/plane/foam/dxf", raw)
        check(st == 200 and h.get("content-type") == "application/zip", f"{name}: /foam/dxf {st}")
        check_dxf(name, b, pl)
    raw = dict(json.load(open(os.path.join(ROOT, "docs/avion/tests/v3_designs.json")))["biplane"], build={"method": "foamboard"})        # un avión v3 por las cuatro rutas
    st, h, b = req(port, "/api/plane/foam", raw)
    pl = json.loads(b)
    check(st == 200 and len(pl["model3d"]) > 40 and pl["summary"]["layout"] == "biplane", f"biplano: /foam {st}")
    check_plans("api_biplano", raw, pl, fold=False)
    st, h, b = req(port, "/api/plane/foam/pdf?page=A4", raw)
    check(st == 200, f"biplano: /foam/pdf {st}")
    check_pdf("api_biplano", b, pl, "A4")
    check_svg("api_biplano", req(port, "/api/plane/foam/svg", raw)[2], pl)
    check_dxf("api_biplano", req(port, "/api/plane/foam/dxf", raw)[2], pl)
    st, _, b = req(port, "/api/plane/foam", {"wing": {"airfoil": "../../etc/passwd"}})
    check(st == 400 and "no válido" in b.decode(), f"perfil malicioso → 400 ({st} {b[:120]})")
    st, _, b = req(port, "/api/plane/foam", {"wing": {"airfoil": "noexiste-zz-il"}, "foam": {}})
    check(st in (400, 404) and b"perfil" in b, f"perfil inexistente → 400 ({st} {b[:160]})")
    st, _, _ = req(port, "/api/plane/foam", [1, 2])
    check(st in (400, 422), f"cuerpo que no es un objeto → 4xx ({st})")
    st, _, b = req(port, "/api/plane/foam/pdf?page=Carta", design("trainer"))
    check(st == 200 and b[:5] == b"%PDF-", "page=Carta acepta el nombre en español")
    st, _, b = req(port, "/api/plane/default")
    check(st == 200, "la API vieja sigue: /default")
    st, _, b = req(port, "/api/plane/stats", design("trainer"))
    check(st == 200 and "cg_x" in json.loads(b), "la API vieja sigue: /stats")
    print(f"\napi: {NCHK[0]} comprobaciones, {len(FAILS)} fallos, {time.time() - t0:.1f} s")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "geo"
    if what == "geo":
        geo()
    elif what == "v3":
        v3(sys.argv[2] if len(sys.argv) > 2 else None)
    elif what == "types":
        v3(sys.argv[2] if len(sys.argv) > 2 else "", types_cases)
    elif what == "methods":
        v3(sys.argv[2] if len(sys.argv) > 2 else "", methods_cases)
    elif what == "old":
        old(sys.argv[2])
    elif what == "api":
        api(int(sys.argv[2]) if len(sys.argv) > 2 else 8039)
    if FAILS:
        print("\nFALLOS:")
        for f in FAILS[:60]:
            print(" -", f)
        sys.exit(1)
    print("OK")
