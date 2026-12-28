"""BALSA de punta a punta (docs/avion/specs/balsa_spec.md §9.4 y §9.6): la matriz fija de 21 casos (14 sí, 7 no) y los 36 tipos.
    .venv/bin/python docs/avion/tests/test_balsa.py [--port 8171] [pieza…]
  matriz    los 21 casos en mm y en pulgadas: sale o no y por qué, peso, batería en su zona sin plomo, morro, y todas las piezas en alguna plancha (~1 min)
  rutas     arranca app.public (la versión pública, sin nada ya hecho) y le pide a cada caso TODO: planchas, armado, láser, prueba, DXF, plano y plantillas,
            en los dos idiomas; 409 con el motivo en los que no (~2 min)
  tiempo    cuánto tarda cada cosa en este PC (§9.4: ≤ 3 s, ≤ 3 s más el armado, ≤ 2 s el ZIP). Con el PC cargado sale mal: mira la carga que imprime
  navegador las mismas rutas con el arranque del navegador, sin build123d, scipy, PIL, fastapi ni ezdxf (en CPython; Pyodide de verdad: test_engine.py balsa)
  clave     lo que se quita de la clave de un avión ya hecho (precompute.slim) de verdad no cambia la respuesta
  ingles    ningún texto de las respuestas ni de los archivos se queda en español
  viejo     foamboard, impresión 3D y servos: el código que hace sus planos es, byte a byte, el de antes de la balsa
Los encajes, planchas, archivos, cuerpo y armado tienen su propia prueba: test_balsa_{support,fit,body,sheets,files,fold,nav,ui}.py"""
import csv
import glob
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "deploy"), os.path.join(HERE, "i18n"), HERE]
A = sys.argv[1:]
PORT = int(A.pop(A.index("--port") + 1)) if "--port" in A else 8171
A = [a for a in A if a != "--port"]
YES7 = ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero")
NO = {(t, "min") for t in ("trainer", "stol", "glider", "motoglider")}
MORE = {("sport", "min"), ("biplane", "min"), ("bipe_aero", "min"), ("glider", "max"), ("motoglider", "max")}      # salen desde que hay más familias (carbono, tubos): los mira test_balsa_todos.py
ALL = [(t, z) for t in YES7 for z in ("min", "def", "max") if (t, z) not in MORE]
GOOD = [c for c in ALL if c not in NO]
NOSE = {("trainer_low", "min"): (20, 15), ("trainer_low", "def"): (25, 25), ("trainer_low", "max"): (70, 90), ("stol", "def"): (5, 0), ("stol", "max"): (35, 50), ("bush", "min"): (45, 40),
        ("bush", "def"): (85, 85), ("bush", "max"): (95, 100), ("biplane", "def"): (50, 50), ("biplane", "max"): (25, 40), ("bipe_aero", "def"): (5, 0)}   # §3.7: lo que se acorta el morro, (mm, pulgadas), con el alerón de chapas (más ligero que el de capas); los demás, 0
P = "/api/plane"
bad, n_ok = [], [0]


def ok(c, what):
    if c:
        n_ok[0] += 1
    else:
        bad.append(what)
        print("  MAL ", what, flush=True)
    return bool(c)


def design(t="trainer", z="def", **q):
    with open(f"{HERE}/designs/{t}.json", encoding="utf-8") as f:
        d = json.load(f)["designs"][z]
    return dict(d, build={"method": "balsa"}, balsa=q) if q else dict(d, build={"method": "balsa"})


def types():
    return sorted(os.path.basename(f)[:-5] for f in glob.glob(f"{HERE}/designs/*.json"))


# ------------------------------------------------------------------------------------------------ comprobaciones de una respuesta
def answer(r, t, z, units, top_g):
    """Lo que tiene que cumplir la respuesta de /balsa de un avión que sale."""
    w, S = f"{units} {t} {z}", r["summary"]
    ok(r["support"] == {"ok": True, "why": []} or r["support"]["ok"] and not r["support"]["why"], f"{w}: {r['support']}")
    ok(r["balsa"]["units"] == units, f"{w}: contestó en otras medidas")
    # peso: el ala, la estructura y la batería (§9.4)
    its = {q["name"]: q for q in S["mass_items"]}
    area = r["_area"]
    ok(4.5 <= its["Ala"]["g"] / area <= (12.5 if any(p["group"] == "strut" for p in r["parts"]) else 11), f"{w}: ala {its['Ala']['g'] / area:.1f} g/dm²")
    st = sum(q["g"] for q in S["mass_items"] if q["kind"] == "estructura")
    ok(0.25 <= st / top_g <= 0.60, f"{w}: estructura {100 * st / top_g:.0f} % de la meta")
    tot = sum(q["g"] for q in S["mass_items"])
    ok(abs(tot - S["mass_total_g"]) < 1, f"{w}: el total no es la suma")
    x = sum(q["g"] * q["x"] for q in S["mass_items"]) / tot
    ok(abs(x - S["cg"]["x"]) < 1.0, f"{w}: con esos pesos el CG cae en {x:.1f} y no en {S['cg']['x']}")
    ok(not S["cg"]["lead_g"], f"{w}: pide plomo")
    ok(abs(S["cg"]["nose_cut"] - NOSE.get((t, z), (0, 0))[units == "in"]) <= 5, f"{w}: morro {S['cg']['nose_cut']}")
    # cada pieza está en las planchas las veces que toca, y con el mismo número
    have = {}
    for s in r["sheets"]:
        for q in s["parts"]:
            have.setdefault((q["id"], q["piece"]), []).append((q["copy"], q["mirror"]))
    for p in r["parts"]:
        for pc in p["pieces"] or [""]:
            L = have.pop((p["id"], pc), [])
            ok(len(L) == p["qty"] and len(set(L)) == len(L), f"{w}: {p['id']}{pc} sale {len(L)} veces y son {p['qty']}")
    ok(not have, f"{w}: piezas que no están en la lista: {list(have)[:3]}")
    ids = {j["id"] for j in r["joints"]}
    ok(all(j in ids for p in r["parts"] for j in p["joints"]), f"{w}: uniones sueltas")
    # compras: tablas enteras de verdad, con su 15 %
    boards = {(q["mat"], q["t"]): q["qty"] for q in S["buy"] if q["kind"] in ("board", "ply")}
    for g in S["by"]:
        L = {}
        for s in r["sheets"]:
            if (s["mat"], s["t"]) == (g["mat"], g["t"]):
                L.setdefault((s["w"], s["per"]), []).append(s)
        need = sum(-(-len(q) // per) for (_, per), q in L.items())
        ok(g["tables"] == need and boards[(g["mat"], g["t"])] >= need, f"{w}: {g} y hacen falta {need} tablas")
    ok("Beta" in " ".join(S["notes"]) and len(S["steps"]) > 12 and r["model3d"], f"{w}: aviso, pasos o 3D")
    txt = json.dumps(r, ensure_ascii=False)
    ok(not re.search(r"\b(NaN|Infinity|None|undefined)\b", txt) and not any("{" in q for q in texts_of(r)), f"{w}: huecos sin rellenar")


def wing_dm2(raw):
    from mech3d import aircraft as ac, balsa_mass as bm
    d = ac.normalize_design(raw)
    SS = ac.surfaces(d)
    return sum(bm._area(SS[k]) for k in ("wing", "wing2") if k in SS and (k == "wing" or d["wing2"]["on"])) / 1e4


def matriz():
    from mech3d import aircraft as ac, balsa
    for units in ("mm", "in"):
        t0, n = time.time(), 0
        for t, z in ALL:
            raw = design(t, z, units=units)
            r = json.loads(balsa.plans_json(raw))
            if (t, z) in NO:
                ok(not r["support"]["ok"] and r["support"]["why"][0]["msg"] and not r["sheets"], f"{units} {t} {z}: debería decir que no, y por qué")
                continue
            n += r["support"]["ok"]
            if ok(r["support"]["ok"], f"{units} {t} {z}: no sale: {r['support']}"):
                r["_area"] = wing_dm2(raw)
                answer(r, t, z, units, ac.normalize_design(raw)["mass"]["target_g"])
        print(f"  {units}: {n} de 27 salen; {time.time() - t0:.0f} s")
    no = [t for t in types() if t != "twin_body" and not balsa.support(design(t))["ok"]]      # (el de dos cuerpos no sale: lo dice)
    ok(not no, f"los 37 tipos salen a su tamaño normal: {no}")
    from balsa_repaso import no_sale
    s = balsa.support(no_sale())
    ok(not s["ok"] and s["why"] and all(w["msg"] and "{" not in w["msg"] for w in s["why"]), f"tres alas y turbina: {s}")


# ------------------------------------------------------------------------------------------------ por HTTP, en la versión pública
class Http:
    def __init__(self):
        import precompute as pre
        os.environ["HOST"] = "127.0.0.1"
        self.s, self.n = pre.Server(2, PORT), 0

    def ask(self, path, body, lang="es"):
        """(estado, cabeceras, cuerpo, segundos); cada petición, de «otro visitante»"""
        self.n += 1
        rq = urllib.request.Request(self.s.url[:-1] + P + path, json.dumps(body).encode(), {"Content-Type": "application/json", "X-Lang": lang, "X-Real-IP": f"10.9.{self.n >> 8 & 255}.{self.n & 255}"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(rq, timeout=120) as r:
                return r.status, r.headers, r.read(), time.time() - t0
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read(), time.time() - t0


FILES = (("/balsa/svg?kind=sheets", "laser", "laser", "svg.zip"), ("/balsa/svg?kind=test", "prueba", "test", "svg.zip"), ("/balsa/dxf?kind=sheets", "laser", "laser", "dxf.zip"),
         ("/balsa/pdf?kind=plan&page=A4", "plano", "plan", "pdf"), ("/balsa/pdf?kind=templates&page=Letter", "plantillas", "templates", "pdf"))


def rutas():
    H, slow = Http(), {}
    try:
        for i, (t, z) in enumerate(ALL):
            raw = design(t, z)
            st, h, b, s = H.ask("/balsa", raw)
            j = json.loads(b)
            good = (t, z) not in NO
            ok(st == 200 and j["support"]["ok"] == good and bool(j["sheets"]) == good, f"{t} {z}: /balsa {st} {j.get('support')}")
            slow["/balsa"] = max(slow.get("/balsa", 0), s)
            if not good:
                for path in ("/balsa/fold", *(f[0] for f in FILES)):
                    st, _, b, _ = H.ask(path, raw)
                    ok(st == 409 and j["support"]["why"][0]["msg"] in json.loads(b)["detail"], f"{t} {z} {path}: {st} y tendría que ser 409 con el motivo")
                continue
            st, _, b, s = H.ask("/balsa/fold", raw)
            f = json.loads(b)
            ok(st == 200 and len(f["steps"]) > 15 and f["parts"], f"{t} {z}: armado {st}")
            slow["/balsa/fold"] = max(slow.get("/balsa/fold", 0), s)
            for k, (path, es, en, ext) in enumerate(FILES):
                lang = ("es", "en")[(i + k) % 2]                # (los dos idiomas, repartidos: la mitad de tiempo)
                st, h, b, s = H.ask(path, raw, lang)
                ok(st == 200, f"{t} {z} {path}: {st} {b[:200]}")
                name = re.search(r'filename="([^"]+)"', h.get("Content-Disposition") or "")
                ok(name and name[1].startswith((es if lang == "es" else en) + "_") and name[1].endswith("." + ext), f"{t} {z} {path} {lang}: se llama {name and name[1]}")
                slow[path.split("&")[0]] = max(slow.get(path.split("&")[0], 0), s)
                if ext == "pdf":
                    ok(b.startswith(b"%PDF") and b.rstrip().endswith(b"%%EOF"), f"{t} {z} {path}: no es un PDF")
                    continue
                Z = zipfile.ZipFile(io.BytesIO(b))
                N = [n for n in Z.namelist() if n.endswith(ext[:3])]
                ok(Z.testzip() is None and ("LEEME_PRIMERO.txt" if lang == "es" else "README_FIRST.txt") in Z.namelist(), f"{t} {z} {path}: ZIP {Z.namelist()[:3]}")
                if "kind=sheets" in path:
                    ok(len(N) == len(j["sheets"]), f"{t} {z} {path}: {len(N)} archivos y son {len(j['sheets'])} planchas")
                    L = next(n for n in Z.namelist() if n.endswith(".csv"))
                    rows = list(csv.reader(io.StringIO(Z.read(L).decode("utf-8-sig")), delimiter=";" if lang == "es" else ","))
                    ok(len(rows) == len(j["parts"]) + 1 and [r[2] for r in rows[1:]] == [str(p["qty"]) for p in sorted(j["parts"], key=lambda p: p["num"])], f"{t} {z} {path}: la lista no cuadra")
        st, _, b, _ = H.ask("/balsa/svg?kind=x", design())
        ok(st == 400, f"kind raro: {st}")
        st, _, b, _ = H.ask("/balsa", {"wing": {"span": "NaN"}, "balsa": {"bed": [1, "x"], "coupon": 7, "kerf": []}})
        ok(st == 200, f"un diseño con basura: {st} {b[:200]}")
        st, _, b, _ = H.ask("/balsa/fold", __import__("balsa_repaso").no_sale())
        ok(st == 409 and "todavía no sale" in json.loads(b)["detail"], f"triplano con turbina: {st}")
        for path in ("/balsa/nada", "/balsa/"):
            ok(H.ask(path, design())[0] == 404, f"{path} no tendría que existir")
        print("  lo más lento, por HTTP:", {k: round(v, 1) for k, v in slow.items()}, "carga", os.getloadavg()[0])
    finally:
        H.s.close()


def tiempo():
    from mech3d import balsa, balsa_fold as bf, balsa_laser as bl
    print("  carga del PC:", [round(v, 1) for v in os.getloadavg()])
    top = [0, 0, 0]
    for t, z in GOOD:
        raw = design(t, z)
        a = time.perf_counter()
        balsa.plans_json(raw)
        b = time.perf_counter()
        bf.fold_json(raw)
        c = time.perf_counter()
        bl.zip_svg(balsa.plans(raw), "sheets")
        T = (b - a, c - b, time.perf_counter() - c)
        top = [max(x, y) for x, y in zip(top, T)]
        ok(T[0] <= 3 and T[1] <= 3 and T[2] <= 2, f"{t} {z}: {T[0]:.1f} s, armado {T[1]:.1f} s, ZIP {T[2]:.1f} s")
    print("  lo más lento: planchas {:.1f} s · armado {:.1f} s · ZIP {:.1f} s".format(*top))


NAV = """
import json, sys
sys.dont_write_bytecode = True
sys.path[:0] = [%r]
from app import browser as B
class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy", "PIL", "fastapi", "ezdxf", "shapely"):
            raise ModuleNotFoundError(name, name=name)
sys.meta_path.insert(0, B._Finder)
sys.meta_path.insert(0, Block)
B.start()
L = json.load(sys.stdin)
out = []
for path, q, body in L:
    st, h, b = B.call("POST", path, q, {"x-lang": "es"}, json.dumps(body))
    out.append([st, len(b)])
print(json.dumps(out))
"""


def navegador():
    L = [[P + p, q, design(t)] for t in ("trainer", "bush") for p, q in (("/balsa", {}), ("/balsa/fold", {}), ("/balsa/svg", {"kind": "sheets"}), ("/balsa/svg", {"kind": "test"}), ("/balsa/pdf", {"kind": "plan"}), ("/balsa/pdf", {"kind": "templates", "page": "Letter"}))]
    r = subprocess.run([sys.executable, "-c", NAV % ROOT], input=json.dumps(L), capture_output=True, text=True, cwd=ROOT)
    if ok(r.returncode == 0, "sin librerías pesadas: " + r.stderr[-400:]):
        out = json.loads(r.stdout)
        ok(all(st == 200 and n > 3000 for st, n in out), f"sin librerías pesadas: {out}")
    from app import browser
    names = zipfile.ZipFile(io.BytesIO(browser.pack())).namelist()
    want = [f"mech3d/{os.path.basename(f)}" for f in glob.glob(f"{ROOT}/mech3d/balsa*.py")] + ["app/balsa_api.py", "app/static/plane/data/balsa.json", "app/static/plane/data/types.json"]
    ok(not set(want) - set(names), f"no va al navegador: {set(want) - set(names)}")


def clave():
    """Con otros colores, servos, opciones de foamboard… los mismos bytes; con otro tipo de avión, otra clave."""
    import precompute as pre
    from mech3d import balsa, balsa_fold as bf, balsa_laser as bl
    for t in ("trainer", "bush"):
        a = dict(design(t), assist={"type": t})
        b = dict(json.loads(json.dumps(a)), paint={"scheme": "bands", "c1": "#ff0000"}, foam={"thickness": 3, "sheet": [500, 700]}, radio={"servos": []}, balanceLab={"x": 1}, assist={"type": t, "auto": {"wing": False}})
        b.pop("build")
        for path in ("/balsa", "/balsa/fold", "/balsa/svg"):
            ok(pre.key_of(P + path, {}, "es", a) == pre.key_of(P + path, {}, "es", b), f"{t} {path}: la clave cambia")
        x, y = [], []
        for d, o in ((a, x), (b, y)):
            balsa._cache.clear()
            o += [balsa.plans_json(d), re.sub(r'"hash":"[^"]*"', "", bf.fold_json(d)), {n: q for n, q in ((n, Z.read(n)) for Z in [zipfile.ZipFile(io.BytesIO(bl.zip_svg(balsa.plans(d), "sheets")))] for n in Z.namelist())}]
        ok(x == y, f"{t}: algo de lo que se quita de la clave SÍ cambia la respuesta ({[i for i in range(3) if x[i] != y[i]]})")
        ok(pre.key_of(P + "/balsa", {}, "es", a) != pre.key_of(P + "/balsa", {}, "es", dict(a, assist={"type": "aerobat"})), "el tipo de avión tiene que contar")
        ok(pre.key_of(P + "/balsa", {}, "es", a) != pre.key_of(P + "/balsa", {}, "es", dict(a, balsa={"cut": "knife"})), "las opciones de balsa tienen que contar")
        for path in ("/foam", "/foam/pdf", "/build"):
            ok(pre.key_of(P + path, {}, "es", a) == pre.key_of(P + path, {}, "es", dict(a, balsa={"cut": "knife"})), f"{path}: la balsa no tiene que contar")


def texts_of(r, out=None, key=""):
    """Los textos para la gente de una respuesta (ni identificadores ni claves)."""
    out = set() if out is None else out
    if isinstance(r, dict):
        for k, v in r.items():
            if k not in ("id", "group", "mat", "grain", "kind", "mate", "joint", "joints", "code", "type", "hash", "piece", "pieces", "units", "machine", "cut", "page", "key", "version", "line_types", "svg", "feats",
                         "copies", "a", "b", "foam", "glue", "lvl", "root", "label_type", "layer", "until", "with", "part", "copy", "types", "copies", "parts_id", "of", "p", "ref", "role"):
                texts_of(v, out, k)
    elif isinstance(r, list):
        for v in r:
            texts_of(v, out, key)
    elif isinstance(r, str) and re.search(r"[A-Za-zÁ-ÿ]{3}", r) and not re.fullmatch(r"[a-z]+_\w+", r):
        out.add(r)
    return out


def ingles():
    from mech3d import balsa, balsa_fold as bf, balsa_laser as bl, balsa_pdf as bp, i18n
    import collect
    E = i18n.engine("en")
    lost, seen = {}, set()
    for i, (t, z) in enumerate(GOOD):
        for units in (("mm", "in") if i % 2 else ("mm",)):
            raw = dict(design(t, z, units=units), name="Entrenador 1 m")
            pl, m = balsa.full(raw)
            S = texts_of(pl) | texts_of(json.loads(bf.fold_json(raw)))
            for q in S - seen:
                if E.check(q):
                    lost.setdefault(q, f"{t} {z}")
            seen |= S
    for t in types():
        for w in balsa.support(design(t))["why"]:
            seen.add(w["msg"])
            if E.check(w["msg"]):
                lost[w["msg"]] = t
    import test_i18n as ti                                      # (sus mismas reglas para mirar un texto ya en inglés)
    n = 0
    for t, cut in (("trainer", "laser"), ("bush", "laser"), ("glider", "knife")):
        pl, m = balsa.full(dict(design(t, cut=cut), name="Entrenador 1 m"))
        with i18n.use("en"):
            for f in (bl.zip_svg(pl, "sheets"), bl.zip_svg(pl, "test")):
                Z = zipfile.ZipFile(io.BytesIO(f))
                for k in Z.namelist():
                    if k.endswith((".txt", ".csv")):
                        for ln in Z.read(k).decode("utf-8-sig").splitlines():
                            n += 1
                            if w := ti.spanish(ln):
                                lost[f"{k}: {ln[:90]}"] = f"{t} {w[:4]}"
                    if w := set(ti.spanish(k.replace("_", " ").replace(".", " "))) - {"liteply", "manifest"}:
                        lost[k] = f"{t} {w}"
            for kind in ("plan", "templates"):
                for ln in pdf_text(bp.pdf(pl, m, kind)):
                    n += 1
                    if w := ti.spanish(ln):
                        lost[f"PDF {kind}: {ln[:90]}"] = f"{t} {w[:4]}"
    for q, w in list(lost.items())[:40]:
        print("   ", w, "|", q)
    ok(not lost, f"{len(lost)} textos sin traducir")
    print(f"  {len(seen)} textos de las respuestas y {n} líneas de archivos mirados")


def pdf_text(b):
    import zlib
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", b, re.S):
        try:
            s = zlib.decompress(m[1])
        except zlib.error:
            continue
        for x in re.findall(rb"\(((?:[^()\\]|\\.)*)\) ?Tj", s):
            out.append(re.sub(rb"\\(.)", rb"\1", x).decode("cp1252", "replace"))
    return out


def viejo():
    old = os.path.join(ROOT, "build", "tree-antes-balsa")
    if not ok(os.path.isdir(old), "falta build/tree-antes-balsa"):
        return
    n = 0
    for pat in ("mech3d/aircraft*.py", "mech3d/foam*.py", "mech3d/radio*.py", "mech3d/i18n*.py", "app/aircraft_api.py", "app/radio_api.py", "app/trace_api.py", "app/wing_api.py", "app/lang.py"):
        a, b = ({os.path.relpath(f, r): hashlib.sha256(open(f, "rb").read()).hexdigest() for f in glob.glob(os.path.join(r, pat))} for r in (ROOT, old))
        ok(a == b and a, f"{pat}: cambió {[f for f in {*a, *b} if a.get(f) != b.get(f)]}")
        n += len(a)
    print(f"  {n} archivos iguales")


if __name__ == "__main__":
    t0 = time.time()
    for w in A or ["matriz", "tiempo", "navegador", "clave", "ingles", "viejo", "rutas"]:
        print(w, flush=True)
        globals()[w]()
    print(f"{n_ok[0]} bien, {len(bad)} mal; {time.time() - t0:.0f} s")
    print("TODO BIEN" if not bad else f"{len(bad)} FALLOS")
    sys.exit(bool(bad))
