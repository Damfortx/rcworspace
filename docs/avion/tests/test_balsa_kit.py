"""BALSA, los cimientos de «todos los aviones»: familias, varias alas y pasos nuevos (mech3d/balsa_kit.py; docs/avion/specs/balsa_todos.md §3).
    nice -n 15 .venv/bin/python docs/avion/tests/test_balsa_kit.py [tabla elige cuentas alas huecos pagina]
tabla    las tablas están bien escritas: campos, condiciones que existen, módulos y funciones, mensajes para cada código, y lo que uno pide alguien lo da
elige    los de siempre siguen eligiendo lo de siempre; los que no salen dicen por qué con palabras
cuentas  balsa_calc contra números hechos a mano
alas     un avión con dos alas de costillas hecho por el Kit de punta a punta (nombres, pasos, plano, peso, partir piezas), con el resto de mentira, y un paso y una hoja nuevos
huecos   los 37 tipos de punta a punta con piezas de mentira (balsa_maniqui.py): el camino no se cae con ninguna forma
pagina   la página (node) saca los mismos rasgos y elige lo mismo que Python en los 37 tipos × 3 tamaños y en 60 aviones cambiados"""
import glob
import importlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, HERE]
from mech3d import aircraft as ac, balsa, balsa_bi, balsa_calc as bc, balsa_geo as geo, balsa_kit as bk  # noqa: E402

bad = 0
NINE = ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero")
DES = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8"))["designs"] for f in sorted(glob.glob(HERE + "/designs/*.json"))}


def ok(c, what):
    global bad
    if not c:
        bad += 1
        print("  MAL", what, flush=True)
    return bool(c)


def tabla():
    d = ac.normalize_design(DES["trainer"]["def"])
    t = bk.traits(d, ac.surfaces(d), ac.make_fus(d))
    t = dict(t, **t["alas"][0])
    seen, M = set(), geo.DATA["msgs"]
    for f in bk.FAMS:
        w = f"{f.get('de')}/{f.get('id')}"
        ok(f.get("de") in bk.KINDS and re.fullmatch(r"[a-z0-9_]+", f.get("id") or ""), f"{w}: «de» o «id» mal")
        ok(w not in seen, f"{w}: repetida")
        seen.add(w)
        ok(set(f) <= {"id", "de", "on", "mod", "fn", "if", "da", "pide", "span", "clasica", "morro", "nota"}, f"{w}: campos que no se conocen: {set(f)}")
        ok(set(f["if"]) <= set(t), f"{w}: condiciones que no existen: {set(f['if']) - set(t)}")
        for k, v in (f.get("pide") or {}).items():
            ok(any(set(v) & set(g.get("da") or []) for g in bk.FAMS if g["de"] == k), f"{w}: pide {v} a {k} y nadie lo da")
        if f.get("mod") and f.get("on", True):
            m = importlib.import_module("mech3d." + f["mod"])
            ok(callable(getattr(m, f"{f['fn']}_build" if f.get("fn") else "build", None)), f"{w}: {f['mod']} no tiene build")
            if f["de"] == "wing":
                ok(f.get("span") and callable(getattr(m, f"{f['fn']}_size" if f.get("fn") else "size", None)), f"{w}: un ala necesita `size` y `span`")
    ok(all(c in M for c in bk.CODE.values()), f"sin mensaje: {[c for c in bk.CODE.values() if c not in M]}")
    print(f"  {len(bk.FAMS)} familias: " + ", ".join(sorted(seen)))


def elige():
    for t in NINE[:7]:
        for z in ("min", "def", "max"):
            d = ac.normalize_design(DES[t][z])
            k, why = bk.plan(d, ac.surfaces(d), ac.make_fus(d))
            ok(k is not None and k.classic and [c.id for c in k.comps] == ["peine", "caja", "nariz", "alambre", "chapa", "sola"], f"{t}:{z}: {[c.id for c in k.comps] if k else why}")
    n = 0
    for t, D in DES.items():
        r = balsa.support(D["def"])
        n += r["ok"]
        ok(r["ok"] or r["why"] and all(w["msg"] and "{" not in w["msg"] for w in r["why"]), f"{t}: sin motivo")
        ok(not r["ok"] or t in geo.DATA["types_ok"], f"{t}: sale y no está en types_ok")
        ok(r["ok"] or t not in NINE, f"{t}: ha dejado de salir")
    print(f"  salen {n} de {len(DES)} tipos a su tamaño normal")


def cuentas():
    near = lambda a, b, w: ok(abs(a / b - 1) < 0.01, f"{w}: {a:.4g} y no {b:.4g}")
    near(bc.root_moment(1.0, 6, 1000), 1.5 * 6 * 9.81 * 1000 / 8, "momento en el centro")
    near(bc.round_bend(20049, 10, 8), 20049 / (math.pi * (10 ** 4 - 8 ** 4) / 320) / 400, "tubo de 10 × 8")
    ok(bc.tube_pick(20049, 24.5) == (10, 8) and bc.tube_pick(20049, 12) is None, "tubo que cabe")
    S = ac.surfaces(ac.normalize_design(DES["trainer"]["def"]))["wing"]
    near(bc.moment_at(S, 0, 100), 100, "momento en la raíz")
    ok(0 < bc.moment_at(S, S.L * 0.5, 100) < 25.1, "a media ala queda menos de la cuarta parte (la cuerda baja hacia la punta)")
    near(bc.rect_bend(1000, 3, 20, "birch"), 1000 / 200 / 35, "tabla de canto")
    near(bc.pushrod(300), 1.5 * 15 * 300 ** 2 / (math.pi ** 2 * 200000 * math.pi / 4), "varilla de 2 mm y 30 cm")
    near(bc.brace(5000, 15, 40)["use"], 5000 / (2 * 3 * 225 / 6) / (35 if bc.brace(5000, 15, 40)["mat"] == "birch" else 18), "escuadra de quiebro")


def alas():
    """El biplano normal, pero por el Kit (sin cabaña): dos alas de costillas de verdad."""
    import balsa_maniqui
    from balsa_repaso import design, repaso
    raw, was, undo = design("biplane"), balsa_bi.on, balsa_maniqui.put(("body", "power", "gear", "tail", "link"))
    link = next(f for f in bk.FAMS if f["de"] == "link")
    link["fn"] = "union"

    def union(d, b, SS, F, bi, ctx):
        p = geo.BPart("prueba_taco", "Taco de prueba", "strut", "birch", 3, b, geo.rect(0, 0, 40, 30), grain="free", where="Prueba.")
        p.put(geo.frame((SS["wing"].x0 + 40, 1.5, 200), (1, 0, 0), (0, 0, 1)), both=False)
        p.stage = "prueba"
        return [p], [], [], {"pasos": [{"key": "prueba", "title": "Un paso de prueba", "wait": "", "text": ["Pega el taco."], "after": "roof" if False else "side2", "dir": (0, 0, 1), "far": (0, 0, 80)}],
                             "figs": [{"title": "Una hoja de prueba", "note": "", "ids": ["^prueba_"], "view": "lado", "solo": True}], "equipo": [{"name": "Lastre de prueba", "g": 5.0, "x": 300.0}]}
    balsa_maniqui.union_build = union
    bk.FAMS.append({"id": "peine_b", "de": "wing", "mod": "balsa_wing", "da": ["asiento"], "span": [600, 1700], "if": {}})
    balsa_bi.on = lambda d: False
    try:
        fails, st = repaso(raw, rapido=False, bien=("former_|side|prueba",))
        fails = [q for q in fails if not re.search(r"\bside\b|\bformer_\d|tongue: huérfana|no publica|prueba_taco", q)]
        ok(not fails, f"dos alas: {fails[:5]}")
        pl, m = balsa.full(raw)
        ids = [p.id for p in m.parts]
        ok(sum(i.startswith("w2_") for i in ids) > 30 and all(p.name.endswith("· ala de arriba") for p in m.parts if p.id.startswith("w2_") and "_splice" not in p.id), "nombres del ala de arriba")
        ok(len(set(ids)) == len(ids), "ids repetidos")
        k = st["pasos"]
        ok(k.index("ail2") < k.index("w2_:web") < k.index("w2_:left") < k.index("w2_:join") < k.index("side1") < k.index("side2") < k.index("prueba") < k.index("mount") < k.index("w2_:mount") < k.index("film"), f"orden: {k}")
        ok(any(q["name"] == "Lastre de prueba" for q in pl["summary"]["mass_items"]), "peso de una familia")
        from mech3d import balsa_pdf
        T = [f.title for f in balsa_pdf._figs(m, balsa_pdf.Book("x", "A4"))]
        ok({"Ala de arriba: mitad derecha", "Ala principal: mitad izquierda", "Una hoja de prueba"} <= set(T), f"hojas: {T}")
        print(f"  dos alas: {st['piezas']} piezas, {len(k)} pasos, {st['plano']} hojas, {st['peso']} g, {st['s']} s")
    finally:
        balsa_bi.on = was
        undo()


def huecos():
    """Los 37 tipos, enteros con piezas de mentira: planchas, armado, plano y peso no se caen con ninguna forma (dos alas, tres, sin cuerpo, sin cola…)."""
    from balsa_repaso import design, repaso
    t0 = time.time()
    for t in DES:
        fails, st = repaso(design(t), ("wing", "body", "power", "gear", "tail", "link"), rapido=True)
        fails = [q for q in fails if not re.search(r"no publica|peso:|w\d_rib|rib_\d|tubo|no cabe en tu máquina", q)]
        if t in NINE[-2:] or not fails:
            continue
        ok(not fails, f"{t}: {fails[:3]}")
    print(f"  {len(DES)} tipos de mentira en {time.time() - t0:.0f} s")


CHANGES = [("trainer", {"wing": {"shape": "elliptic"}}), ("trainer", {"wing": {"sweep": 200}}), ("trainer", {"wing": {"dihedral": 9}}), ("trainer", {"wing": {"z": 0}}), ("trainer", {"wing": {"incidence": 4}}),
           ("bush", {"tail": {"type": "t"}}), ("bush", {"tail": {"type": "v"}}), ("bush", {"tail": {"type": "twin"}}), ("bush", {"engines": {"layout": "twin"}}), ("bush", {"engines": {"layout": "pylon"}}),
           ("bush", {"gear": {"kind": "floats"}}), ("bush", {"wing": {"tip": "raked"}}), ("bush", {"wing": {"shape": "delta", "tip_chord": 60}}), ("bush", {"fuselage": {"kind": "profile", "width": 12}}),
           ("biplane", {"wing2": {"z": 60}}), ("biplane", {"wing2": {"role": "tandem"}}), ("sport", {"htail": {"on": False}}), ("canard", {"wing2": {"on": False}}), ("twin", {"engines": {"y": [0.2, 0.4], "layout": "quad"}}),
           ("gull", {"wing": {"dihedral": 5}})]
JS = """import { readFileSync, existsSync } from 'node:fs'; import path from 'node:path'; import { pathToFileURL } from 'node:url';
const [D, ROOT, IN] = process.argv.slice(2), u = (f, q) => import(pathToFileURL(path.join(D, f)).href + q);
globalThis.fetch = async (h) => { const f = path.join(D, 'data', String(h).split('/data/')[1].split('?')[0]); return { ok: existsSync(f), json: async () => JSON.parse(readFileSync(f, 'utf8')) }; };
const g = await u('geom.js', '?v=3'), A = await u('airfoil.js', '?v=2'), F = await u('balsafam.js', '?v=1');
const dat = (id) => { const P = []; for (const l of readFileSync(path.join(ROOT, 'data/airfoils', id + '.dat'), 'utf8').split(/\\r?\\n/).slice(1)) { const m = l.trim().split(/[\\s,]+/).map(Number); if (m.length >= 2 && Number.isFinite(m[0]) && Number.isFinite(m[1])) P.push([m[0], m[1]]); } return P; };
const c = new Map(), getAf = (id) => { if (!c.has(id)) { const code = A.nacaCode(id, false); c.set(id, !code && existsSync(path.join(ROOT, 'data/airfoils', id + '.dat')) ? A.resample(dat(id)) : A.resample(A.naca4(code || '2412'))); } return c.get(id); };
const T = JSON.parse(readFileSync(path.join(D, 'data/balsa.json'), 'utf8')), L = [...T.familias]; for (const n of ['alas', 'cuerpos', 'colas']) L.push(...JSON.parse(readFileSync(path.join(D, `data/balsa_${n}.json`), 'utf8')).familias);
const out = JSON.parse(readFileSync(IN, 'utf8')).map((d) => { d = g.fillDefaults(d); try { return { t: F.traits(d, getAf, T.rules), p: F.planOf(d, getAf, T.rules, L) }; } catch (e) { return { err: String(e.stack || e) }; } });
process.stdout.write(JSON.stringify(out, (k, v) => (k === 't' && v && v.alas === undefined ? undefined : v)));
"""


def pagina():
    todo = [(f"{t}:{z}", DES[t][z]) for t in DES for z in ("min", "def", "max")]
    for t, mod in CHANGES:
        for z in ("min", "def", "max"):
            d = json.loads(json.dumps(DES[t][z]))
            for a, v in mod.items():
                d.setdefault(a, {}).update(v)
            todo.append((f"{t}:{z} {mod}", d))
    with tempfile.TemporaryDirectory() as tmp:
        dst = os.path.join(tmp, "p")
        os.mkdir(dst)
        subprocess.run(["bash", "-c", f"cp {ROOT}/app/static/plane/*.js {dst}/ && cp -r {ROOT}/app/static/plane/data {dst}/ && echo '{{\"type\":\"module\"}}' > {dst}/package.json"], check=True)
        for n, s in (("run.mjs", JS), ("in.json", json.dumps([d for _, d in todo]))):
            with open(os.path.join(tmp, n), "w", encoding="utf-8") as f:
                f.write(s)
        r = subprocess.run(["node", os.path.join(tmp, "run.mjs"), dst, ROOT, os.path.join(tmp, "in.json")], capture_output=True, text=True)
    if not ok(r.returncode == 0, f"node: {r.stderr[-600:]}"):
        return
    n = 0
    for (name, raw), j in zip(todo, json.loads(r.stdout)):
        if not ok("err" not in j, f"{name}: {j.get('err')}"):
            continue
        d = ac.normalize_design(raw)
        SS, F = ac.surfaces(d), ac.make_fus(d)
        t = bk.traits(d, SS, F)
        k, why = bk.plan(d, SS, F)

        def same(a, b, w):
            for q, v in a.items():
                if q == "alas":
                    ok(len(v) == len(b["alas"]), f"{name}: {len(v)} alas y la página {len(b['alas'])}")
                    for x, y in zip(v, b["alas"]):
                        same(x, y, x["key"])
                    continue
                e = b.get(q)
                num = isinstance(v, (int, float)) and not isinstance(v, bool)
                ok(isinstance(e, (int, float)) and abs(v - e) < {"air": 0.6, "theta": 0.05}.get(q, 0.02) if num else v == e, f"{name} {w}.{q}: Python {v}, página {e}")
        same(t, j["t"], "avión")
        mine = [c.id for c in k.comps] if k else sorted(why)
        got = j["p"]["ids"] if "ids" in j["p"] else sorted(j["p"]["why"])
        ok(mine == got, f"{name}: Python {mine}, página {got}")
        n += bool(k)
    print(f"  {len(todo)} aviones: la página y Python dicen lo mismo; con todas las partes, {n}")


if __name__ == "__main__":
    ALL = ["tabla", "elige", "cuentas", "alas", "huecos", "pagina"]
    for w in [a for a in sys.argv[1:] if a in ALL] or ALL:
        t0 = time.time()
        globals()[w]()
        print(f"{w}: {time.time() - t0:.0f} s", flush=True)
    print("TODO BIEN" if not bad else f"{bad} FALLOS")
    sys.exit(bool(bad))
