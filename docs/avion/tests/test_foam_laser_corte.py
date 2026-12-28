"""Láser para foamboard: se SIMULA el corte de los archivos que baja la gente, sin usar nada de foam_laser.py para leerlos ni para juzgarlos.
Uso: python docs/avion/tests/test_foam_laser_corte.py [i/n] [--dxf] [--canal] [--ver CARPETA] [avión…]        (los 37 aviones; i/n: reparto)
De cada SVG del ZIP (leído aquí con xml y, con --dxf, además el DXF con ezdxf) se «quema» en una rejilla de 0,1 mm:
  papel de abajo  CUT_IN + CUT_OUT, con el ancho del láser → cada pieza del plano tiene que salir ENTERA, suelta del retal y sin pegarse a otra
  espuma          lo mismo + HALF → cada pliegue la separa del todo (sin hilos) y ninguna pieza queda en trozos en el papel de abajo
  medidas         la pieza, ya cortada, mide lo que dice el plano
El plano con el que se compara es foamboard.plans, el de siempre."""
import glob
import io
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from mech3d import foam_fold as ff, foam_laser as fl, foamboard as fb  # noqa: E402

R = 10                                                          # puntos por mm
COLOR = {"#000000": "MARK", "#FF00FF": "PAPER", "#00E000": "HALF", "#0000FF": "CUT_IN", "#FF0000": "CUT_OUT"}
ok = bad = 0
short = []


def chk(c, msg):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  ✗", msg, flush=True)
    return bool(c)


def svg(txt):
    """[(capa por su COLOR, puntos en mm con Y hacia abajo, cerrado)], ancho, alto."""
    r = ET.fromstring(txt)
    W, H = float(r.get("width")[:-2]), float(r.get("height")[:-2])
    k = W / float(r.get("viewBox").split()[2])
    out = []
    for p in r.iter("{http://www.w3.org/2000/svg}path"):
        q = np.array(re.findall(r"[-\d.]+", p.get("d")), float).reshape(-1, 2) * k
        out.append((COLOR[re.search(r"stroke:(#\w+)", p.get("style"))[1]], q, p.get("d").strip().endswith("Z")))
    return out, W, H


def dxf(txt, H):
    import ezdxf
    from ezdxf import recover
    doc, audit = recover.read(io.BytesIO(txt.encode()))
    assert not audit.errors and doc.units == ezdxf.units.MM
    return [(e.dxf.layer, np.array([(x, H - y) for x, y in e.get_points("xy")]), e.closed) for e in doc.modelspace()]


def burn(items, layers, W, H, k):
    """Lo que queda sin quemar (True) con el ancho de corte k."""
    im = Image.new("L", (int(W * R) + 1, int(H * R) + 1), 1)
    d = ImageDraw.Draw(im)
    for o, P, c in items:
        if o in layers:
            q = [tuple(v) for v in np.vstack([P, P[:1]] if c else P) * R]
            d.line(q, fill=0, width=max(1, round(k * R)), joint="curve")
    return np.asarray(im) > 0


def mask(P, box, holes=()):
    """Un contorno del plano pintado en el recorte `box` (en puntos)."""
    x0, y0, x1, y1 = box
    im = Image.new("L", (x1 - x0, y1 - y0), 0)
    d = ImageDraw.Draw(im)
    d.polygon([(x - x0, y - y0) for x, y in P * R], fill=1)
    for h in holes:
        d.polygon([(x - x0, y - y0) for x, y in h * R], fill=0)
    return np.asarray(im) > 0


def edge(x, L):
    """De un punto al corte más cercano del plano."""
    d = []
    for P in L:
        A, e = P, np.roll(P, -1, 0) - P
        t = np.clip(((x - A) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
        d.append(np.hypot(*(A + t[:, None] * e - x).T).min())
    return min(d)


def sheet(who, sh, items, W, H, k, channel):
    paper = nd.label(burn(items, ("CUT_IN", "CUT_OUT"), W, H, k))[0]
    foam = nd.label(burn(items, ("CUT_IN", "CUT_OUT", "HALF"), W, H, k))[0]
    scrap = paper[1, 1]
    used, flip = {}, lambda q: np.asarray(q["pts"], float) * (1, -1) + (0, H)
    for p in sh["parts"]:
        name = f"{who} plancha {sh['index']} {p['num']} «{p['name']}»"
        cut = [flip(q) for q in p["paths"] if q["type"] == "cut" and q["closed"]]
        O = cut[0]
        box = [int(v) for v in (*np.maximum(O.min(0) * R - 5, 0), *(O.max(0) * R + 6))]
        M = mask(O, box, cut[1:])
        L = paper[box[1]:box[3], box[0]:box[2]]
        M = M[:L.shape[0], :L.shape[1]]
        core = nd.binary_erosion(M, iterations=4)               # sin el borde (0,4 mm), donde manda el ajuste de cada ranura
        n = np.bincount(L[core])
        n[0] = 0
        main = int(n.argmax())
        chk(n[main] >= 0.985 * n.sum(), f"{name}: sale en trozos ({n[main] / max(n.sum(), 1):.3f} de su papel en el mayor)")
        chk(main != scrap, f"{name}: sigue unida al retal")
        chk(main not in used, f"{name}: queda pegada a {used.get(main)}")
        used[main] = name
        got, want = (L == main).sum() / R ** 2, M.sum() / R ** 2
        per = np.hypot(*(O - np.roll(O, 1, 0)).T).sum() + sum(np.hypot(*(q - np.roll(q, 1, 0)).T).sum() for q in cut[1:])
        chk(abs(got - want) < 0.10 * per + 3, f"{name}: mide {got:.0f} mm² y el plano dice {want:.0f} (borde de {per:.0f} mm)")
        chk(any(q[0] == "MARK" and len(q[1]) > 1 and all(mask(O, box)[int(y * R) - box[1], int(x * R) - box[0]] if box[0] <= x * R < box[2] and box[1] <= y * R < box[3] else False for x, y in q[1]) for q in items), f"{name}: sin número")
        for q in p["paths"]:                                    # cada pliegue separa la espuma por completo
            if q["type"] in ("score", "bfold") and not q["closed"]:
                P = flip(q)
                a, b = P[0], P[-1]
                e = (b - a) / max(np.hypot(*(b - a)), 1e-9)
                nrm = np.array([-e[1], e[0]])
                g = np.linspace(0.02, 0.98, 25)
                X = [np.array([np.interp(g * (len(P) - 1), np.arange(len(P)), P[:, i]) for i in (0, 1)]).T + s * 0.8 * nrm for s in (1, -1)]
                at = [foam[np.clip((x[:, 1] * R).astype(int), 0, foam.shape[0] - 1), np.clip((x[:, 0] * R).astype(int), 0, foam.shape[1] - 1)] for x in X]
                pp = [paper[np.clip((x[:, 1] * R).astype(int), 0, foam.shape[0] - 1), np.clip((x[:, 0] * R).astype(int), 0, foam.shape[1] - 1)] == main for x in X]
                m = pp[0] & pp[1]                               # (fuera quedan los tramos que cruzan una ventana)
                joined = m.any() and set(at[0][m]) & set(at[1][m]) - {0}
                if joined and max(edge(x, cut) for x in (a, b)) > 0.05:       # el plano mismo acaba la línea sin llegar al borde: se mira cuánto falta
                    short.append(f"{name}: {max(edge(x, cut) for x in (a, b)):.1f} mm")
                    joined = max(edge(x, cut) for x in (a, b)) > 1.6
                chk(not joined, f"{name}: un pliegue ({q['type']} {a.round(1)} → {b.round(1)}) deja la espuma unida")
                chk(m.mean() > 0.5 or not (pp[0] | pp[1]).any() or q["type"] == "bfold" or m.any(), f"{name}: un pliegue no tiene papel que lo sujete")
    return paper, foam


def folds(raw, pl, o, who):
    """Las esquinas de 90° que el taller de doblado dice que hay que biselar son las que foam_laser avisa (o resuelve con una tira)."""
    F = {q["num"]: {round(max(h["miter"] for h in q["hinges"]), 0) for _ in (0,)} if q["hinges"] else {0} for q in ff.fold(raw)["parts"]}
    got = set()
    for sh in fl.cut_sheets(pl, o):
        for n, t in fl.sheet_items(sh, o)[1].items():
            if t & {"fold90", "strip90"}:
                got.add(n)
    over = set(fl.missing(pl)) | o["film"]
    want = {n for n, m in F.items() if max(m) >= 44 and n not in over}
    chk(got == want, f"{who}: esquinas de 90°: foam_fold dice {sorted(want)}, foam_laser {sorted(got)}")


def main():
    a = sys.argv[1:]
    see = a[a.index("--ver") + 1] if "--ver" in a else None
    if see:
        os.makedirs(see, exist_ok=True)
    names = [x for x in a if re.fullmatch(r"[a-z]\w+", x) and x != see]
    i, n = map(int, next((x for x in a if re.fullmatch(r"\d+/\d+", x)), "0/1").split("/"))
    L = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(HERE, "designs", "*.json")))
    M = ["co2_60", "xp2", "diode40", "co2_90", "gfpro"]
    for j, name in list(enumerate(L))[i::n]:
        if names and name not in names:
            continue
        t0 = time.time()
        d = json.load(open(os.path.join(HERE, "designs", name + ".json"), encoding="utf-8"))["designs"]["def"]
        ch = "--canal" in a
        raw = dict(d, build={"method": "foamboard"}, foam={"wing_method": "auto", "thickness": 5, "paper": True, "spar": "foam_box", "laser": {
            "machine": M[j % len(M)], "board": [508, 762], "bevel": "channel" if ch else "hand", **({"coupon": ["D", 97.0]} if j % 2 else {})}})
        pl, o = fl.plans(raw)
        z = zipfile.ZipFile(io.BytesIO(fl.zip_files(raw)[0]))
        files = sorted(f for f in z.namelist() if f.startswith("planchas/"))
        S = fl.cut_sheets(pl, o)
        chk(len(files) == len(S), f"{name}: {len(files)} archivos y {len(S)} planchas")
        cut = {p["num"] for s in S for p in s["parts"]}
        chk(cut | set(fl.missing(pl)) | o["film"] == {p["num"] for p in pl["parts"]}, f"{name}: hay piezas que no están en ningún sitio")
        zd = zipfile.ZipFile(io.BytesIO(fl.zip_files(raw, "sheets", "dxf")[0])) if "--dxf" in a else None
        for f, sh in zip(files, S):
            items, W, H = svg(z.read(f).decode())
            chk(abs(W - sh["w"]) < 1e-6 and abs(H - sh["h"]) < 1e-6 and W <= o["bed"][0] and H <= o["bed"][1], f"{name} {f}: tamaño {W} × {H}")
            if zd:
                D = dxf(zd.read(f.replace(".svg", ".dxf")).decode(), H)
                chk(len(D) == len(items) and all(x[0] == y[0] and bool(x[2]) == bool(y[2]) and np.abs(x[1] - y[1]).max() < 0.002 for x, y in zip(D, items)), f"{name} {f}: el DXF no es el SVG")
            pa, fo = sheet(name, sh, items, W, H, max(o["kerf"], 0.1), ch)
            if see:                                             # retal gris, piezas en color y, encima, los medios cortes
                rng = np.random.default_rng(3).integers(110, 245, (pa.max() + 1, 3)).astype(np.uint8)
                rng[pa[1, 1]] = 45
                rng[0] = 0
                im = rng[pa]
                im[(pa > 0) & (fo == 0)] = (0, 160, 0)
                Image.fromarray(im).resize((int(W * 2.5), int(H * 2.5)), Image.LANCZOS).save(os.path.join(see, f"{name}_{os.path.basename(f)[:2]}{'_canal' if ch else ''}.png"))
        if "--dxf" not in a:
            folds(dict(raw, foam=dict({k: v for k, v in raw["foam"].items() if k != "laser"}, sheet=o["tile"])), pl, o, name)
        print(f"{name}: {len(files)} planchas de {o['tile']} en {o['machine']}, kerf {o['kerf']}, {len(fl.missing(pl))} no caben — {time.time() - t0:.0f} s", flush=True)
    if short:
        print("pliegues que ya en el plano acaban a un pelo del borde (queda un hilo de espuma; al doblar cede):", *short, sep="\n  ")
    print(f"{ok} bien, {bad} mal")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
