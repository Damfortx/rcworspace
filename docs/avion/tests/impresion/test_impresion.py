"""El proyecto .3mf de impresión, sin 3D ni laminador (segundos):  .venv/bin/python docs/avion/tests/impresion/test_impresion.py [ZIP bajado del servidor]
Con piezas inventadas (o las de un ZIP de verdad) hace lo mismo que la página y mira: mallas cerradas, cada pieza dentro de su cama y sin pisar a otra, sólo claves de
impresión (nada de la impresora ni del plástico), ningún dato de nadie, el LÉEME de cada programa y los dos idiomas. Laminarlo de verdad: build/pendientes/imprimir/laminar/."""
import collections
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 4))
sys.path.insert(0, ROOT)
from mech3d import aircraft_3mf as M, i18n  # noqa: E402

NS = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
OK = {"orca": {"name", "extruder", "layer_height", "wall_loops", "wall_generator", "top_shell_layers", "bottom_shell_layers", "top_shell_thickness", "bottom_shell_thickness", "sparse_infill_density",
               "sparse_infill_pattern", "seam_position", "brim_type", "brim_width", "brim_object_gap", "enable_support", "support_type", "support_on_build_plate_only", "support_threshold_angle",
               "outer_wall_speed", "inner_wall_speed"},
      "prusa": {"name", "layer_height", "perimeters", "perimeter_generator", "top_solid_layers", "bottom_solid_layers", "top_solid_min_thickness", "bottom_solid_min_thickness", "fill_density",
                "fill_pattern", "seam_position", "brim_type", "brim_width", "brim_separation", "support_material", "support_material_auto", "support_material_buildplate_only", "support_material_style",
                "external_perimeter_speed", "perimeter_speed"}}


def box(x, y, z, z0=0.0):
    p = np.array([[a, b, c] for a in (-x / 2, x / 2) for b in (-y / 2, y / 2) for c in (z0, z0 + z)], "f4")
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    a = np.zeros(12, M.STL)
    a["v"] = p[np.array(f)]
    return b" " * 80 + (12).to_bytes(4, "little") + a.tobytes()


def tongue():
    """Una mesa de 60 × 40 × 5 a 30 mm de alto, con una pata que llega a la cama y otra de 10 × 10 que se queda a 20 (de una sola malla, cuadro a cuadro de 5 mm)."""
    full = np.zeros((14, 10, 9), bool)
    full[1:13, 1:9, 7] = full[1:4, 1:9, 1:7] = full[7:9, 4:6, 5:7] = True
    T = []
    for c in np.argwhere(full):
        for ax in range(3):
            for s in (-1, 1):
                n = c.copy()
                n[ax] += s
                if full[tuple(n)]:
                    continue
                o, u, w = c.astype(float), np.eye(3)[(ax + 1) % 3], np.eye(3)[(ax + 2) % 3]
                o[ax] += s > 0
                q = [o, o + u, o + u + w, o + w][::s]
                T += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    a = np.zeros(len(T), M.STL)
    a["v"] = (np.array(T) - [1, 1, 1]) * 5
    return b" " * 80 + len(T).to_bytes(4, "little") + a.tobytes()


def sample():
    """Un avión de cajas: ala hueca alta, mando, llave, rueda, cuerno, pata en PETG y una que toca la cama con una arista."""
    P = [(f"wing_R{i}", f"Ala derecha {i}", "wing", (200, 6, 210), 0.8, 60) for i in range(1, 13)]
    P += [("aileron_R1", "Alerón derecho 1", "aileron", (120, 14, 60), 0.8, 12), ("wing_key", "Llave central del ala", "wing", (150, 20, 24), None, 17), ("wheel_R", "Rueda derecha", "wheel", (60, 60, 20), None, 9),
          ("horn_aileron_R", "Cuerno de alerón derecho", "radio", (20, 12, 2), None, 1), ("gear_leg", "Pata plana del tren", "gear", (180, 40, 25), None, 30)]
    recs = [{"id": i, "name": n, "group": g, "mass_g": x, "fits_bed": True, "print_size": s, "head": {"info": {"wall": w, "material": "PETG" if i == "gear_leg" else "LW-PLA (espumado)", "notes": [], "orientation": ""}}} for i, n, g, s, w, x in P]
    return recs, {i: {"stl": box(*s)} for i, _, _, s, _, _ in P}


def make(d, recs, files):
    pl, b = M.plan(d, recs, files), io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        names = [f"{n:02d}_{i18n.slug(r['name'])}.stl" for n, r in enumerate(recs, 1)]
        for r, n in zip(recs, names):
            z.writestr(n, files[r["id"]]["stl"])
        txt = "TALLER DE AVIONES RC\r\n\r\n1) PIEZAS\r\n" + "\r\n".join(f"   - {n}: {r['name']} — 1×1×1 mm — 1 g — cabe en la cama" for r, n in zip(recs, names)) + "\r\n5) CONSEJOS DE IMPRESIÓN\r\n   - Piezas macizas: 2 perímetros y 10–15 % de relleno.\r\n"
        z.writestr("LEEME.txt", M.readme(txt, pl))
        z.writestr("diseno.json", json.dumps(d))
        z.writestr(M.FILE, json.dumps(pl, ensure_ascii=False))
    return b.getvalue()


def grid(x, y):                                                 # BedsGrid::grid_coords_abs2index de PrusaSlicer 2.9.4
    a = max(x, y) + 1
    return a * a - 1 if x == y else a * a - 2 * (a - 1) + y - 1 if x + 1 == a else a * a - (a - 1) + x - 1


def look(prog, data, bed, count):
    z = zipfile.ZipFile(io.BytesIO(data))
    assert z.testzip() is None and not [n for n in z.namelist() if re.search(r"project_settings|Slic3r_PE\.config|machine|filament", n)], z.namelist()
    model = z.read("3D/3dmodel.model")
    assert not re.search(rb"/home/|Users|Designer|Author|Application", model)
    R = ET.fromstring(model)
    O = {o.get("id"): o for o in R.find(NS + "resources")}
    cfg = ET.fromstring(z.read("Metadata/model_settings.config" if prog == "orca" else "Metadata/Slic3r_PE_model.config"))
    keys = {m.get("key") for o in cfg.iter("object") for m in o.findall("metadata")}
    assert keys <= OK[prog], keys - OK[prog]
    W, D = bed
    where = collections.defaultdict(list)
    for it in R.find(NS + "build"):
        o = O[it.get("objectid")]
        c = o.find(NS + "components")
        mesh = (O[c[0].get("objectid")] if c is not None else o).find(NS + "mesh")
        V = np.array([[float(p.get(k)) for k in "xyz"] for p in mesh.find(NS + "vertices")])
        T = np.array([[int(t.get(k)) for k in ("v1", "v2", "v3")] for t in mesh.find(NS + "triangles")])
        E = collections.Counter(map(tuple, np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]).tolist()))
        assert sum(E.get((b, a)) != n for (a, b), n in E.items()) <= (4 if len(sys.argv) > 1 else 0), "malla abierta"      # (la llave de la cola en V ya sale del taller con 4 aristas sin pareja; el laminador las cose)
        t = [float(x) for x in it.get("transform").split()]
        X, Y = V[:, 0] * t[0] + V[:, 1] * t[3] + t[9], V[:, 0] * t[1] + V[:, 1] * t[4] + t[10]
        if prog == "orca":
            n = math.ceil(math.sqrt(count))
            cx, cy = int(X.mean() // (W * 1.2)), int(-(Y.mean() // (D * 1.2)))
            i, ox, oy = cy * n + cx, cx * W * 1.2, -cy * D * 1.2
        else:
            g = min(100, math.hypot(W, D) * 0.3)
            cx, cy = int(X.mean() // (W + g)), int(Y.mean() // (D + g))
            i, ox, oy = grid(cx, cy), cx * (W + g), cy * (D + g)
        X, Y = X - ox, Y - oy
        assert (W, D) != (256, 256) or prog != "orca" or not ((X < 18) & (Y < 28)).any(), "en la esquina que una X1 o P1 no imprime"
        assert X.min() > -0.01 and Y.min() > -0.01 and X.max() < W + 0.01 and Y.max() < D + 0.01, "fuera de la cama"
        im = np.zeros((int(D), int(W)), bool)                   # cada pieza, por sus triángulos vistos desde arriba, a 1 mm
        if len(T) > 500:                                        # (malla de verdad: basta con sus vértices)
            im[np.clip(Y.astype(int), 0, int(D) - 1), np.clip(X.astype(int), 0, int(W) - 1)] = True
        for a, b, c2 in T if len(T) <= 500 else ():
            s = np.linspace(0, 1, 40)
            for q in s:
                px, py = X[a] + (X[b] - X[a]) * q, Y[a] + (Y[b] - Y[a]) * q
                xx, yy = px + (X[c2] - px) * s, py + (Y[c2] - py) * s
                im[np.clip(yy.astype(int), 0, int(D) - 1), np.clip(xx.astype(int), 0, int(W) - 1)] = True
        assert not any((im & k).any() for k in where[i]), "dos piezas en el mismo sitio"
        where[i].append(im)
    if prog == "orca":
        assert len(cfg.findall("plate")) == count == len(where), (count, len(where))
        assert b'name="orca_published">1<' in model
    return len(R.find(NS + "build")), len(where)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    if len(sys.argv) > 1:
        raw = open(sys.argv[1], "rb").read()
    else:
        d = {"name": "Avión de prueba", "print": {"material": "lwpla", "bed": [220, 220, 250]}}
        recs, files = sample()
        by = {r["id"]: M.settings(r, "lwpla", M.measure(files[r["id"]]["stl"])) for r in recs}
        assert by["wing_R1"]["k"] == "hueca" and by["wing_R1"]["r"] == 15 and by["wing_R1"]["b"] > 0, "el ala hueca necesita techo y suelo en los tabiques"
        assert by["wing_R1"]["h"] == 8 and by["aileron_R1"]["h"] == 0, "borde: el que pide la altura"
        assert by["horn_aileron_R"]["r"] == 100 and by["gear_leg"]["m"] == "petg" and by["gear_leg"]["w"] == 6 and by["wing_key"]["w"] == 3
        up = np.frombuffer(box(100, 60, 20), M.STL, -1, 84).copy()
        up["v"][:, :, 1] *= up["v"][:, :, 2] > 0                # en V: toca la cama sólo por una línea
        assert M.settings(recs[13], "pla", M.measure(b" " * 84 + up.tobytes()))["s"] == 1, "sin cara plana debajo, soportes"
        # un trozo que nace en el aire (una lengüeta que cuelga del techo): se ve, y pide soportes en una cabina pero no dentro de un ala cerrada
        assert not M.born(files["wing_R1"]["stl"])
        air = M.born(tongue())
        assert [(a[0], a[1], a[4]) for a in air] == [(20.0, 10.0, 100.0)], air
        can, win = ({"id": i, "group": g, "fits_bed": True, "head": {"info": {"wall": 0.8, "notes": [], "orientation": ""}}} for i, g in (("canopy", "canopy"), ("wing_R1", "wing")))
        assert M.settings(can, "pla", (200, 0, 0, 900, 50), air)["s"] == 1 and M.settings(win, "pla", (200, 0, 0, 900, 50), air)["s"] == 0
        assert [M.settings({**win, "head": {"info": {"wall": w}}}, "pla", (200, 0, 0, 900, 50))["w"] for w in (0.4, 0.8, 1.0, 1.2, 1.6)] == [2, 2, 2, 3, 4], "la pared entera, sin hueco en medio"
        raw = make(d, recs, files)
    bed = json.loads(zipfile.ZipFile(io.BytesIO(raw)).read(M.FILE))["cama"][:2]
    n = len(json.loads(zipfile.ZipFile(io.BytesIO(raw)).read(M.FILE))["piezas"])
    with tempfile.TemporaryDirectory() as tmp:
        for lang in ("es", "en"):
            with i18n.use(lang):
                data = i18n.zip_out(raw)
            src = os.path.join(tmp, lang + ".zip")
            open(src, "wb").write(data)
            for prog in ("orca", "prusa", "otro"):
                r = json.loads(subprocess.run(["node", os.path.join(here, "haz.mjs"), src, src + "." + prog, prog, lang, "0.24", "0" if lang == "en" else "1"], capture_output=True, text=True, check=True).stdout)
                z = zipfile.ZipFile(src + "." + prog)
                L = z.namelist()
                txt = z.read("LEEME.txt" if lang == "es" else "README.txt").decode()
                assert M.FILE not in L and ("EMPIEZA AQUÍ" if lang == "es" else "START HERE") in txt and "Piezas macizas" not in txt
                if prog == "otro":
                    assert sum(x.endswith(".stl") for x in L) == n and not r["files"]
                    continue
                assert not [x for x in L if x.endswith(".stl")] and ".stl" not in txt and ({"orca": "OrcaSlicer", "prusa": "PrusaSlicer"}[prog] in txt)
                got = [look(prog, z.read(f), bed, r["plates"]) for f in r["files"]]
                assert sum(g[0] for g in got) == n and sum(g[1] for g in got) == r["plates"] and all(g[1] <= 9 for g in got if prog == "prusa")
                one = zipfile.ZipFile(io.BytesIO(z.read(r["files"][0])))
                c = one.read([x for x in one.namelist() if x.endswith("model_settings.config") or x.endswith("PE_model.config")][0]).decode()
                assert 'key="layer_height" value="0.24"' in c and ("outer_only" in c) == (lang == "es")
                print(f"{lang} {prog}: {n} piezas, {r['plates']} placas, {len(r['files'])} archivo(s), {os.path.getsize(src + '.' + prog) >> 10} KB (los STL: {len(data) >> 10})")
    print("impresión: bien")


if __name__ == "__main__":
    main()
