"""Láser para foamboard (mech3d/foam_laser.py, app/foam_laser_api.py). Uso: python docs/avion/tests/test_foam_laser.py [prueba…]
Pruebas (cada una, alrededor de un minuto o menos):
  medidas      contra el plano: kerf, ajuste de ranura, medio corte dentro de la pieza y sin repetir, nada perdido
  nombres      cambiar todos los nombres e ids de las piezas no cambia ni un trazo (los alerones pueden cambiar de forma y de nombre)
  raros        tipos de línea nuevos, trabajo por la otra cara, agujeros que muerden el borde, contornos con lazos
  archivos     ZIP, SVG = DXF, LÉEME en dos idiomas sin nada por traducir, piezas que no caben
  ajustes      máquinas, trozos de plancha (y que laserfoam.js haga la misma cuenta), espuma sin papel
  navegador    la misma ruta sin build123d ni FastAPI, como en Pyodide
  tipos i/n    los 37 aviones en tres tamaños con máquinas y ajustes variados (reparto i de n)"""
import copy
import csv
import glob
import io
import json
import os
import subprocess
import sys
import time
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
from mech3d import balsa_geo as geo, balsa_laser as bl, foam_laser as fl, foamboard as fb, i18n  # noqa: E402

ok = bad = 0


def chk(c, msg):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c)
    if not c:
        print("  ✗", msg, flush=True)


def plane(n, k="def", wm="auto", t=5, **laser):
    d = json.load(open(os.path.join(HERE, "designs", n + ".json"), encoding="utf-8"))["designs"][k]
    return dict(d, build={"method": "foamboard"}, foam={"wing_method": wm, "thickness": t, "paper": True, "spar": "foam_box", "laser": {"machine": "co2_60", "board": [508, 762], **laser}})


def dist(P, Q, c=True):
    return bl._dist(fl._walk(geo.arr(P), c)[0], geo.arr(Q))


def medidas():
    for n in ("trainer", "biplane", "sailplane_v", "amphibian"):
        pl, o = fl.plans(plane(n, coupon=["E", 96.0]))                  # kerf 0,4; ajuste 0,4 + 0,25
        chk(o["kerf"] == 0.4 and o["fit"] == 0.65 and o["tested"], f"{n}: kerf y ajuste {o['kerf']} {o['fit']}")
        for sh in pl["sheets"]:
            for p in sh["parts"]:
                it, _ = fl.part_items(p, o)
                cut = [q for q in p["paths"] if q["type"] == "cut" and q["closed"]]
                out = next(P for a, P, _ in it if a == "CUT_OUT")
                if not bl.crosses(cut[0]["pts"]):                      # por fuera: medio kerf hacia fuera en todo el contorno
                    r = dist(out, cut[0]["pts"])
                    chk(0.19 < np.median(r) < 0.21 and r.max() < 0.75 and geo.area(out) > abs(geo.area(cut[0]["pts"])), f"{n} {p['id']}: contorno a {np.median(r):.3f} (máx. {r.max():.2f})")
                holes = [P for a, P, c in it if a == "CUT_IN" and c]
                chk(len(holes) == len(cut) - 1, f"{n} {p['id']}: {len(cut) - 1} agujeros, {len(holes)} en el archivo")
                for H, q in zip(holes, cut[1:]):
                    w0, w = fl._width(geo.arr(q["pts"])), fl._width(H)
                    slot = min(abs(w0 - 5), abs(w0 - 10)) < 1
                    chk(abs(w - (w0 + (0.65 if slot else 0) - 0.4)) < 0.03, f"{n} {p['id']}: agujero de {w0:.2f} → {w:.2f}")
                # cada pliegue del plano está en el archivo (como medio corte, o porque ahí ya se corta)
                L = [(P, c) for a, P, c in it if a in ("HALF", "CUT_IN", "CUT_OUT")]
                for q in p["paths"]:
                    if q["type"] in ("score", "bfold"):
                        W = fl._walk(geo.arr(q["pts"]), False)[0]
                        chk(fl._near(W, L).max() < 0.75, f"{n} {p['id']}: falta un pliegue ({fl._near(W, L).max():.2f} mm)")
                O = geo.arr(out)
                for a, P, c in it:
                    if a != "CUT_OUT":
                        W = fl._walk(P, c)[0]
                        chk((geo.inside(W, O) | (bl._dist(W, O) < 0.05)).all(), f"{n} {p['id']}: {a} se sale de la pieza")
                chk(not fl.repeated(it), f"{n} {p['id']}: líneas repetidas")
    # una tira que se quita mide, una vez cortada, lo que dice el plano
    p = {"num": 1, "name": "x", "id": "x", "paths": [{"type": "cut", "closed": True, "pts": geo.rect(0, 0, 100, 60).tolist()},
                                                      *({"type": "bfold", "closed": False, "pts": [[0, y], [100, y]]} for y in (20, 30)), {"type": "remove", "what": "foam", "closed": True, "pts": geo.rect(0, 20, 100, 30).tolist()}]}
    _, o = fl.plans(plane("trainer", kerf=0.4))
    it, todo = fl.part_items(p, o)
    y = sorted(float(P[:, 1].mean()) for a, P, _ in it if a == "HALF")
    chk(len(y) == 2 and abs(y[1] - y[0] + 0.4 - 10) < 0.01 and "strip" in todo, f"tira de 10 mm: líneas en {y}")
    # bisagra: a mano es una línea; como canal, dos y con sus extremos
    p["paths"] = [p["paths"][0], {"type": "bevel", "closed": False, "pts": [[0, 30], [100, 30]]}, {"type": "bevel", "closed": False, "pts": [[0, 55], [100, 55]]}, {"type": "bevel", "closed": False, "arrow": True, "pts": [[50, 30], [50, 37]]}]
    it, todo = fl.part_items(p, o)
    chk([a for a, _, _ in it].count("HALF") == 1 and todo == {"hinge", "edge"} and any(a == "MARK" and abs(P[:, 1] - 55).max() < 0.01 for a, P, _ in it), f"bisagra a mano y bisel de canto: {todo}")
    it, todo = fl.part_items(p, dict(o, bevel="channel"))
    y = sorted(float(P[:, 1].mean()) for a, P, _ in it if a == "HALF")
    chk(len(y) == 2 and abs(y[1] - y[0] + 0.4 - 4) < 0.01 and "channel" in todo, f"canal de 4 mm: {y}")


    # caja de 4 pliegues y solapa: a mano, 4 líneas; con canal, además 4 a un grosor, y al doblar cada esquina guarda la espuma de una sola cara
    v = (75, 165, 240, 330)
    for turn in (0, 90, 180, 270):
        rot = lambda P: geo.arr(P) @ np.round([[np.cos(np.radians(turn)), np.sin(np.radians(turn))], [-np.sin(np.radians(turn)), np.cos(np.radians(turn))]]) + (400, 400)
        for mir in (1, -1):
            f = lambda P: rot(geo.arr(P) * (1, mir)).tolist()
            q = {"num": 2, "name": "x", "id": "x", "rotation": turn, "paths": [{"type": "cut", "closed": True, "pts": f(geo.rect(0, 0, 46, 360))}, *({"type": "score", "closed": False, "pts": f([[0, y], [46, y]])} for y in v)]}
            back = lambda P: (P - (400, 400)) @ np.linalg.inv(np.round([[np.cos(np.radians(turn)), np.sin(np.radians(turn))], [-np.sin(np.radians(turn)), np.cos(np.radians(turn))]])) * (1, mir)
            it, todo = fl.part_items(q, o)
            chk([a for a, _, _ in it].count("HALF") == 4 and todo == {"fold90", "flap"}, f"caja a mano, girada {turn}: {todo}")
            it, todo = fl.part_items(q, dict(o, bevel="channel"))
            y = sorted(round(float(back(P)[:, 1].mean()), 2) for a, P, _ in it if a == "HALF")
            want = sorted([w - 5 + 0.2 for w in v] + [w - 0.2 for w in v[:3]] + [v[3]])      # cada tira, al lado contrario de la solapa (la última línea tiene tira a un lado y solapa al otro)
            chk(len(y) == 8 and np.abs(np.array(y) - want).max() < 0.21 and todo == {"strip90", "flap"}, f"caja con canal, girada {turn}, espejo {mir}: {y} {todo}")


def nombres():
    for n in ("sport", "fw_zagi", "glider"):
        pl, o = fl.plans(plane(n))
        q = copy.deepcopy(pl)
        for sh in q["sheets"]:
            for p in sh["parts"]:
                p.update(id="zz", name="Cosa", group="otra")
                for r in p["paths"]:
                    r.pop("name", None)
        for a, b in zip(pl["sheets"], q["sheets"]):
            x, y = fl.sheet_items(a, o), fl.sheet_items(b, o)
            no = lambda t: {k: v - {"sand"} for k, v in t.items()}      # (el aviso de lijar sí sale del nombre de la raya)
            chk(bl._same(x[0], y[0]) and no(x[1]) == no(y[1]), f"{n}: la plancha {a['index']} depende de los nombres")


def raros():
    _, o = fl.plans(plane("trainer"))
    box = {"type": "cut", "closed": True, "pts": geo.rect(5, 5, 105, 65).tolist()}
    part = lambda *q: {"num": 1, "name": "x", "id": "x", "paths": [box, *q]}
    layers = lambda it: sorted({a for a, _, _ in it})
    it, todo = fl.part_items(part({"type": "novedad", "closed": False, "pts": [[20, 30], [90, 30]]}), o)
    chk(layers(it) == ["CUT_OUT", "MARK"] and "unknown" in todo, f"un tipo desconocido se graba, no se corta: {layers(it)} {todo}")
    for key in ("face", "side"):
        it, todo = fl.part_items(part({"type": "score", "closed": False, "pts": [[20, 30], [90, 30]], key: "back"}), o)
        chk(layers(it) == ["CUT_OUT", "MARK"] and "back" in todo, f"trabajo por la otra cara: {layers(it)} {todo}")
    it, _ = fl.part_items(part({"type": "cut", "closed": True, "hole": True, "pts": geo.rect(50, 55, 60, 75).tolist()}), o)
    c = [(P, cl) for a, P, cl in it if a == "CUT_IN"]
    chk(len(c) == 1 and not c[0][1] and c[0][0][:, 1].max() < 65.1 and not fl.check(sorted(it, key=lambda q: q[0] != "CUT_IN"), 110, 70, o["kerf"]), "un agujero que muerde el borde queda abierto y dentro")
    U = fl.uncross([[0, 0], [100, 0], [100, 50], [52, 50], [48, 53], [52, 53], [48, 50], [0, 50]])
    chk(not bl.crosses(U) and abs(geo.area(U) - 5000) < 10, "un lazo pequeño se quita")
    try:
        fl.uncross([[0, 0], [100, 50], [100, 0], [0, 50]])
        chk(False, "una pajarita no es una pieza: tenía que dar error")
    except ValueError:
        chk(True, "")
    good = [("HALF", np.array([[10.0, 30], [100, 30]]), False), ("CUT_OUT", geo.rect(5, 5, 105, 65), True)]
    chk(not fl.check(good, 110, 70), "lo que está bien pasa")
    for what, it in {"capas en desorden": good[::-1], "repetida": good[:1] + good, "fuera de la pieza": [("HALF", np.array([[10.0, 30], [108, 30]]), False), good[1]], "contorno abierto": [("CUT_OUT", good[1][1], False)],
                     "piezas juntas": [good[1], ("CUT_OUT", geo.rect(105.5, 5, 120, 65), True)], "fuera de la plancha": [("CUT_OUT", geo.rect(1, 5, 105, 65), True)]}.items():
        chk(fl.check(it, 130, 70), f"check no ve: {what}")


def archivos():
    E = i18n.engine("en")
    for d in (plane("warbird", machine="k40"), plane("biplane"), plane("trainer", machine="diode40", bevel="channel", coupon=["C", 97]), plane("sailplane_v", wm="ft_fold", machine="service"), plane("trainer", machine="own", bed=[700, 500])):
        for kind in ("sheets", "test"):
            z = zipfile.ZipFile(io.BytesIO(fl.zip_files(d, kind)[0]))
            with i18n.use("en"):
                ez = zipfile.ZipFile(io.BytesIO(fl.zip_files(d, kind, "dxf")[0]))
            names, en = z.namelist(), ez.namelist()
            chk(names[0] == "LEEME_PRIMERO.txt" and en[0] == "README_FIRST.txt" and len(names) == len(en), f"nombres {names[0]} {en[0]}")
            ops = fl.TEST_OPS if kind == "test" else fl.OPS
            for a, b in zip([n for n in names if n.startswith(("planchas/", "prueba/"))], [n for n in en if n.startswith(("sheets/", "test/"))]):
                S, D = fl.read_svg(z.read(a).decode(), ops)[0], fl.read_dxf(ez.read(b).decode(), ops)
                S, D = ([q for q in L if q[0] != "MARK"] for L in (S, D))      # (lo grabado lleva palabras: uno está en español y el otro en inglés)
                chk(len(S) and bl._same(S, D), f"{a}: el SVG y el DXF no son iguales")
                chk(b"<text" not in z.read(a) and b"<rect" not in z.read(a), f"{a}: lleva textos o el borde de la plancha")
            R = z.read("LEEME_PRIMERO.txt").decode()
            for w in ("poliestireno", "PVC", "extintor", "Beta"):
                chk(w in R, f"LÉEME sin «{w}»")
            left = [x for x in R.split("\r\n") if E.check(x.replace(": plantillas_a_mano.pdf", ""))]
            chk(not left, f"LÉEME sin traducir: {left[:3]}")
            if kind == "sheets":
                rows = list(csv.reader(io.StringIO(z.read("lista_de_piezas.csv").decode("utf-8-sig")), delimiter=";"))
                left = {c for r in rows for c in r if E.check(c)}
                chk(not left, f"lista sin traducir: {list(left)[:3]}")
                M = json.loads(z.read("manifest.json"))
                chk(M["beta"] and all(q["w"] <= M["bed"][0] and q["h"] <= M["bed"][1] for q in M["files"]), "planchas más grandes que la cama")
                pl, _ = fl.plans(d)
                no = fl.missing(pl)
                film = {p["num"] for p in pl["parts"] if "acetato" in p["how"]}
                chk(all((r[5] == "no cabe") == (int(r[0]) in no and int(r[0]) not in film) and (r[5] == "no es de espuma") == (int(r[0]) in film) for r in rows[1:]) and all(r[5] for r in rows[1:]), "la lista no dice en qué archivo está cada pieza")
                chk(bool(no) == ("NO CABEN" in R) and bool(film) == ("NO SON DE ESPUMA" in R) and bool(no or film) == ("plantillas_a_mano.pdf" in names), "piezas a mano: aviso y plantilla")


def ajustes():
    for v, want in ((None, 0.3), (0, 0.0), (5, 1.0), ("0.2", 0.3), (True, 0.3), (float("nan"), 0.3)):
        chk(fl.params({"foam": {"laser": {"kerf": v}}})["kerf"] == want, f"kerf {v!r}")
    for c in (["Z", 97], ["A"], "A", ["A", 80], ["A", "97"], [None, None], {}, ["A", 101]):
        chk(not fl.params({"foam": {"laser": {"coupon": c}}})["tested"], f"cupón malo {c!r}")
    for junk in ([], 3, "x", {"machine": 7, "bed": ["a", 2], "board": [0, -5]}):
        chk(fl.params({"foam": {"laser": junk}})["bed"] == [600.0, 400.0], f"ajustes raros {junk!r}")
    try:
        fl.plans(dict(plane("trainer"), foam={"thickness": 6, "material": "depron", "laser": {}}))
        chk(False, "sin papel tenía que avisar")
    except fl.LaserError as e:
        chk("papel" in str(e), str(e))
    boards = [[508, 762], [500, 700], [700, 1000], [762, 1016], [333, 777]]
    beds = [m["bed"] for m in fl.DATA["machines"] if m["bed"]] + [[1500, 1500], [200, 200], [410, 733]]
    for b in boards:
        for m in beds:
            (w, h), n = fl.tile(b, m)
            chk(w <= m[0] and h <= m[1] and (min(w, h) <= min(b) and max(w, h) <= max(b)) and w * h * n <= b[0] * b[1], f"trozo {b} en {m}: {w}×{h} ×{n}")
    src = open(os.path.join(ROOT, "app/static/plane/laserfoam.js"), encoding="utf-8").read()
    fn = src[src.index("export function tile("):src.index("export function createFoamLaser")].replace("export ", "")
    try:
        r = subprocess.run(["node", "-e", f"{fn};const B={json.dumps(boards)},M={json.dumps(beds)};console.log(JSON.stringify(B.map((b)=>M.map((m)=>tile(b,m)))))"], capture_output=True, text=True, timeout=60)
        chk(json.loads(r.stdout) == [[[list(fl.tile(b, m)[0]), fl.tile(b, m)[1]] for m in beds] for b in boards], "laserfoam.js y foam_laser.py no cortan la plancha igual")
    except FileNotFoundError:
        print("  (sin node: no se compara con laserfoam.js)")


def navegador():
    code = """
import sys, json
class No:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split('.')[0] in ('build123d', 'OCP', 'fastapi', 'scipy', 'shapely', 'PIL', 'starlette') : 
            if name.split('.')[0] in ('build123d', 'OCP'): return None
            raise ImportError(name)
sys.meta_path.insert(0, No)
real = __import__('importlib.machinery', fromlist=['x']).PathFinder.find_spec
import importlib.machinery as M
M.PathFinder.find_spec = classmethod(lambda c, n, p=None, t=None: None if n.split('.')[0] in ('build123d', 'OCP') else real(n, p, t))
sys.path.insert(0, sys.argv[1])
from app import browser
browser.start()
body = sys.stdin.read()
for path, q, h in (('svg', {'kind': 'sheets'}, {}), ('dxf', {'kind': 'sheets'}, {'x-lang': 'en'}), ('svg', {'kind': 'test'}, {'x-lang': 'en'})):
    s, head, b = browser.call('POST', '/api/plane/laser/foam/' + path, q, h, body)
    print(json.dumps([s, head, len(b), b[:2].decode()]))
s, head, b = browser.call('POST', '/api/plane/laser/foam/svg', {'kind': 'nada'}, {}, body)
print(json.dumps([s, b.decode()]))
"""
    d = plane("trainer")
    r = subprocess.run([sys.executable, "-c", code, ROOT], input=json.dumps(d), capture_output=True, text=True, timeout=110)
    L = [json.loads(x) for x in r.stdout.splitlines()]
    chk(len(L) == 4, r.stderr[-600:])
    if len(L) == 4:
        chk(all(q[0] == 200 and q[3] == "PK" for q in L[:3]) and "foam_board_laser_Trainer" in L[1][1]["content-disposition"] and L[3][0] == 400, str(L)[:500])


def tipos(i=0, n=6):
    M = [m["id"] for m in fl.DATA["machines"] if m["id"] != "own"]
    L = [(f, k, wm, M[(a + 3 * b + c) % len(M)], ("hand", "channel")[(a + b + c) % 2], ([], ["A", 99.0], ["G", 94.0], ["D", 97.0])[(a + c + b) % 4], (5, 3, 6)[(a + b + c) % 3])
         for a, f in enumerate(sorted(glob.glob(os.path.join(HERE, "designs", "*.json")))) for b, k in enumerate(("min", "def", "max")) for c, wm in enumerate(("auto", "ft_fold", "kfm2"))]
    for f, k, wm, m, bev, cp, t in L[int(i)::int(n)]:
        name = os.path.basename(f)[:-5]
        try:
            fl.zip_files(plane(name, k, wm, t, machine=m, bevel=bev, coupon=cp))
            chk(True, "")
        except Exception as e:                                  # noqa: BLE001
            chk(False, f"{name} {k} {wm} {m} {bev} {cp} {t} mm: {type(e).__name__}: {str(e)[:200]}")


a = sys.argv[1:]
for fn in (medidas, nombres, raros, archivos, ajustes, navegador, tipos):
    if a and fn.__name__ not in a or not a and fn is tipos:
        continue
    t0 = time.time()
    try:
        fn(*(a[a.index("tipos") + 1].split("/") if fn is tipos and len(a) > a.index("tipos") + 1 else ()))
    except Exception as e:                                      # noqa: BLE001
        import traceback
        traceback.print_exc()
        chk(False, f"{fn.__name__}: {type(e).__name__}: {e}")
    print(f"{fn.__name__}: {time.time() - t0:.0f} s", flush=True)
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
