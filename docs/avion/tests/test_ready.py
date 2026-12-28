"""Prueba de los aviones ya hechos (deploy/precompute.py, deploy/ready_pack.py, app/static/plane/ready.js, class Ready de app/public.py).
Uso: .venv/bin/python docs/avion/tests/test_ready.py [--dir deploy/ready] [--shots CARPETA] [--port 8171] pieza…
  claves      la clave de JavaScript y la de Python coinciden en todas las peticiones guardadas y en variantes raras (sin navegador ni servidor)
  paquetes    lo que arma el navegador = lo que contestó el servidor (necesita build/ready-cache)          [tipos con --types a,b]
  sobra       quitar nombre, colores, asistente… de verdad no cambia la respuesta (arranca un servidor; ~3 min)
  limpio      ni rutas de este PC, ni usuario, ni correos en lo guardado
  viejo       si cambia el código, --check lo dice y falla
  puertas     en Chrome: por el inicio o por la galería del taller sale el mismo diseño                [tipos con --types; --langs en]
  pagina      en Chrome, un visitante nuevo con clics de verdad: todo sale de lo ya hecho, sin un solo cálculo   [tipos con --types; --langs en]
"""
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "deploy"), HERE]
import precompute as pre  # noqa: E402
P = pre.P
a = sys.argv[1:]


def opt(k, d):
    if k not in a:
        return d
    i = a.index(k)
    v = a[i + 1]
    del a[i:i + 2]
    return v


DIR, SHOTS, PORT = os.path.abspath(opt("--dir", pre.OUT)), opt("--shots", None), int(opt("--port", 8171))
LANGS = opt("--langs", "en,es").split(",")
BALSA = ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush")
TYPES = opt("--types", "trainer,biplane").split(",")
DATE = re.compile(rb"(?m)^(Fecha|Date): [-\d]{10} [\d:]{5}")
ok = bad = 0


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        print("  ✗", msg, flush=True)
    return bool(c)


def node(code, data):
    f = tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False)
    f.write("globalThis.window = {}; const { keyOf, unpack } = await import(" + json.dumps("file://" + ROOT + "/app/static/plane/ready.js") + "); import fs from 'node:fs'; import z from 'node:zlib';\n" + code)
    f.close()
    r = subprocess.run(["node", f.name], input=json.dumps(data).encode(), capture_output=True)
    os.unlink(f.name)
    if r.returncode:
        raise SystemExit(r.stderr.decode()[-2000:])
    return json.loads(r.stdout or b"null")


def index():
    with open(os.path.join(DIR, "index.json"), encoding="utf-8") as f:
        return json.load(f)


def requests():
    """Las peticiones capturadas más recientes que estén en el índice."""
    ix = index()["results"]
    for f in sorted(glob.glob(os.path.join(pre.RAW, "requests-*.json")), key=os.path.getmtime, reverse=True):
        with open(f, encoding="utf-8") as h:
            q = {k: r for k, r in json.load(h)[0].items() if k in ix}
        if q:
            return q
    raise SystemExit("no hay peticiones en build/ready-cache")


def raw(k, r):
    """La respuesta del servidor con la que se hizo lo guardado."""
    dig = pre.digest(index()["sources"][pre.group_of(r["path"], r["lang"])])
    return pre.raw_read(pre.raw_path(k, dig))


def claves():
    R = [(k, r) for k, r in requests().items() if r["body"]]
    odd = {"b": [1e-7, 1.5e-9, 0.1 + 0.2, 1e21, 123456789012, -0.0, 5e-324, 0.000001234], "ñ": "á«\"\\\n\u2028\x7f 😀", "a": None, "c": {"z": True, "Z": False, "10": 1, "9": 2}}
    cases = [[r["path"], r["query"], r["lang"], json.dumps(r["body"])] for _, r in R] + [[P + "/foam", {"page": "A4", "x": "1"}, "en", json.dumps(odd)], [P + "/airfoil/x", {}, "es", None]]
    js = node("const L = JSON.parse(fs.readFileSync(0)), o = []; for (const [p, q, l, b] of L) o.push([await keyOf(p, q, l, b && JSON.parse(b)), b && JSON.stringify(JSON.parse(b))]); console.log(JSON.stringify(o));", cases)
    for (k, r), (j, _) in zip(R, js):
        chk(j == k, f"{r['type']} {r['path']}: {j} ≠ {k}")
    for (p, q, la, _), (j, txt) in zip(cases[-2:], js[-2:]):      # (lo que recibe el servidor es lo que escribe JSON.stringify)
        chk(pre.key_of(p, q, la, json.loads(txt) if txt else None) == j, f"clave rara de {p}")


UNPACK = """const [dir, files, out] = JSON.parse(fs.readFileSync(0)); const o = {};
for (const [k, f, lang] of files) { const b = z.brotliDecompressSync(fs.readFileSync(dir + '/r/' + f)), t = performance.now();
  if (f.includes('.m3d')) { const r = await unpack(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), lang), j = r.headers.get('content-type') === 'application/json';
    fs.writeFileSync(out + '/' + k, j ? await r.text() : Buffer.from(await r.arrayBuffer())); o[k] = [Math.round(performance.now() - t), r.headers.get('content-disposition')]; }
  else { fs.writeFileSync(out + '/' + k, b); o[k] = [0, null]; } }
console.log(JSON.stringify(o));"""


def paquetes():
    import numpy as np
    import ready_pack as rp
    ix = index()["results"]
    R = {k: r for k, r in requests().items() if r.get("type") in TYPES}
    slow, ang = {}, 0.0
    with tempfile.TemporaryDirectory() as tmp:
        t = node(UNPACK, [DIR, [[k, ix[k]["f"], r["lang"]] for k, r in R.items()], tmp])
        for k, r in R.items():
            with open(os.path.join(tmp, k), "rb") as f:
                b = f.read()
            h, w = raw(k, r)
            path, what = r["path"], ix[k]["what"]
            slow[path] = max(slow.get(path, 0), t[k][0])
            if path == P + "/build":
                x, y = json.loads(b), json.loads(w)
                for q in ("time_s", "workers", "jobs"):
                    y.pop(q)
                chk(x == y, f"{what}: piezas distintas")
            elif path in pre.ZIPS:
                A, B = zipfile.ZipFile(io.BytesIO(b)), zipfile.ZipFile(io.BytesIO(w))
                chk(A.testzip() is None and A.namelist() == B.namelist() and t[k][1] == h["Content-Disposition"], f"{what}: otro ZIP")
                for n in B.namelist():
                    x, y = A.read(n), B.read(n)
                    if not n.endswith(".stl"):
                        x, y = (DATE.sub(b"", q) for q in (x, y))      # (la fecha es la del día en que se baja)
                        chk(x == y, f"{what}: {n}")
                        continue
                    x, y = (np.frombuffer(q, rp.STL, -1, 84) if q[:84] == y[:84] else None for q in (x, y))
                    if chk(x is not None and x["v"].tobytes() == y["v"].tobytes(), f"{what}: {n} no tiene los mismos triángulos"):
                        e = np.cross(y["v"][:, 1].astype(float) - y["v"][:, 0], y["v"][:, 2].astype(float) - y["v"][:, 0])
                        big = np.linalg.norm(e, axis=1) > 0.02          # (en una astilla de menos de 0,01 mm² la normal no dice nada)
                        if big.any():
                            ang = max(ang, float(np.degrees(np.arccos(np.clip((x["n"].astype(float) * y["n"]).sum(1)[big], -1, 1))).max()))
            elif path in pre.DOCS:
                chk(rp._objects(b) == rp._objects(w), f"{what}: otro PDF")
            else:
                chk(b == w, f"{what}: otra respuesta")
    print("  tardanza máxima al abrir, ms:", {k[len(P):]: v for k, v in slow.items() if v}, f"· normales recalculadas: {ang:.2f}° como mucho")


def sobra():
    R = [(k, r) for k, r in requests().items() if r.get("type") in TYPES and "/radio/" not in r["path"] and r["region"] == "en-US" and (r["lang"] == "es")]
    s = pre.Server(2, PORT)
    try:
        for k, r in R:
            b = json.loads(json.dumps(r["body"]))
            d = b["design"] if r["path"] == P + "/export" else b
            zip_ = r["path"] == P + "/export"
            wood = r["path"].startswith(P + "/balsa")
            d["assist"] = {"type": d["assist"]["type"], "auto": {"wing": False}}      # (el tipo de avión sí cuenta: de él salen el motor y la batería)
            if wood:
                d.update(foam={"thickness": 3, "sheet": [500, 700], "page": "A4"}, radio={"servos": []}, build={"method": "print3d"}, balanceLab={"x": 1})
            else:
                d["balsa"] = {"cut": "knife", "machine": "k40"}
            if not zip_:
                d["paint"] = {"scheme": "bands", "c1": "#ff0000", "c2": "#00ff00", "c3": "#0000ff"}
            if r["path"] in pre.CAD:
                d["build"], d["foam"] = {"method": "print3d"}, {"thickness": 3, "sheet": [500, 700], "page": "A4"}
            if r["path"] == P + "/build":
                d["name"] = "Otro nombre"
            if not chk(pre.key_of(r["path"], r["query"], r["lang"], b) == k, f"{r['path']}: la clave cambió"):
                continue
            t0 = time.time()
            _, x = s.ask(r["path"], "&".join(f"{q}={v}" for q, v in r["query"].items()), r["lang"], b)
            _, y = raw(k, r)
            if r["path"] in pre.ZIPS:
                x, y = ({n: DATE.sub(b"", Z.read(n)) for n in Z.namelist()} for Z in (zipfile.ZipFile(io.BytesIO(z)) for z in (x, y)))
            elif r["path"] not in pre.DOCS:                     # («hash»: el nombre con el que la página recuerda por dónde ibas; con otros colores sigue siendo el mismo avión)
                x, y = ({q: v for q, v in json.loads(z).items() if q not in ("time_s", "workers", "jobs", "hash")} for z in (x, y))
            if x != y and isinstance(x, dict):
                print("   cambia:", [q for q in {*x, *y} if x.get(q) != y.get(q)][:8])
            chk(x == y, f"{r['type']} {r['path']}: lo que se quita de la clave SÍ cambia la respuesta")
            print(f"  {r['type']} {r['path']} {time.time() - t0:.0f} s", flush=True)
    finally:
        s.close()


def limpio():
    import getpass
    import socket
    marks = [x.encode() for x in (os.path.expanduser("~"), getpass.getuser(), socket.gethostname(), ROOT) if len(x) > 3]
    # (de las mallas sólo se mira la cabecera: entre millones de números, cuatro letras salen por azar)
    js = "const d = JSON.parse(fs.readFileSync(0)), M = d.marks.map((m) => Buffer.from(m)), o = []; for (const f of fs.readdirSync(d.dir)) { let b = z.brotliDecompressSync(fs.readFileSync(d.dir + '/' + f)); if (f.includes('.m3d')) { const h = b.subarray(4, 4 + b.readUInt32LE(0)); if (JSON.parse(h).k !== 'pdf') b = h; } for (const m of M) if (b.includes(m)) o.push([f, String(m)]); if (/[\\w.+-]{2,}@[\\w-]+\\.(com|net|org|co)\\b/.test(b.toString('latin1'))) o.push([f, 'correo']); } console.log(JSON.stringify([fs.readdirSync(d.dir).length, o]));"
    n, hits = node(js, {"dir": os.path.join(DIR, "r"), "marks": [m.decode() for m in marks]})
    chk(not hits, f"datos de este PC en lo guardado: {hits[:4]}")
    print(f"  {n} archivos mirados por dentro")


def viejo():
    src = pre.sources()
    now = pre.check(DIR)
    print("  ahora:", now or "al día")
    ix = index()
    with tempfile.TemporaryDirectory() as tmp:
        os.symlink(os.path.join(DIR, "r"), os.path.join(tmp, "r"))

        def tell(sources, **k):
            with open(os.path.join(tmp, "index.json"), "w") as f:
                json.dump({**ix, "sources": sources, **k}, f)
            return pre.check(tmp)
        base = [x for x in tell(src) if "muestra" not in x]
        chk(not base, f"con las huellas de ahora debería valer: {base}")
        chk(any("aircraft_build.py" in x for x in tell({**src, "cad": {**src["cad"], "mech3d/aircraft_build.py": "0"}})), "un cambio en mech3d no se nota")
        chk(any("nuevo" in x for x in tell({**src, "foam": {k: v for k, v in src["foam"].items() if "foamboard" not in k}})) or any("foamboard" in x for x in tell({**src, "foam": {k: v for k, v in src["foam"].items() if "foamboard" not in k}})), "un módulo nuevo no se nota")
        chk(tell(src, format=0), "otro formato no se nota")
        a_, b_ = os.path.join(tmp, "a.py"), os.path.join(tmp, "b.py")
        open(a_, "w").write('"""x"""\ndef f(a):\n    "doc"\n    return a + 1\n')
        open(b_, "w").write('"""y"""\n# comentario\ndef f(a):\n    "otra"\n    return (a +\n            1)\n')
        chk(pre._py(a_) == pre._py(b_), "un comentario obliga a rehacer todo")
        open(b_, "w").write('"""y"""\ndef f(a):\n    return a + 2\n')
        chk(pre._py(a_) != pre._py(b_), "un cambio de verdad no se nota")


class Web:
    """app.public con lo guardado en DIR, en PORT"""

    def __enter__(w):
        env = dict(os.environ, PORT=str(PORT), MECH3D_WORK=tempfile.mkdtemp(prefix="mech3d-t-"), MECH3D_CAD_PROCS="2", MECH3D_READY=DIR)
        env["MECH3D_DATA"], w.work = env["MECH3D_WORK"] + "/data", env["MECH3D_WORK"]
        w.log = open(w.work + "/log", "wb")
        w.p = subprocess.Popen([sys.executable, "-m", "app.public"], cwd=ROOT, env=env, stdout=w.log, stderr=w.log)
        import urllib.request
        w.url = f"http://127.0.0.1:{PORT}/"
        for _ in range(80):
            time.sleep(0.5)
            try:
                urllib.request.urlopen(w.url + "healthz")
                return w
            except OSError:
                if w.p.poll() is not None:
                    break
        w.__exit__()
        raise SystemExit("app.public no arranca")

    def __exit__(w, *_):
        w.p.terminate()
        w.p.wait()
        shutil.rmtree(w.work, ignore_errors=True)


def puertas():
    """Por el inicio o por la galería del taller sale el mismo avión: valen los mismos archivos ya hechos."""
    with Web() as w:
        for lang, region in [q for q in pre.PROFILES if q[0] in LANGS]:
            p = pre.visitor(w.url, lang, region, None)
            try:
                for t in TYPES:
                    for m in ("print3d", "foamboard", *(["balsa"] if t in BALSA else [])):
                        d = []
                        for door in ("home", "gallery"):
                            pre.pick(p, t, m, door)
                            p.js("window.plane.simple.stage(2)")
                            p.settle(400)
                            d.append(p.js("return window.plane.design()"))
                        diff = [k for k in {*d[0], *d[1]} if pre.canon(d[0].get(k)) != pre.canon(d[1].get(k))]
                        chk(not diff, f"{t} {m} {region}: cambia {[(k, d[0].get(k), d[1].get(k)) for k in diff][:2]}")
            finally:
                p.close()


def pagina():
    with Web() as w:
        url, log = w.url, w.log
        hook = "(() => { const f = URL.createObjectURL; window.__blobs = []; URL.createObjectURL = (b) => { window.__blobs.push(b); return f.call(URL, b); }; })()"
        for lang, region in [q for q in pre.PROFILES if q[0] in LANGS]:
            for t in TYPES:
                for m in ("print3d", "foamboard", *(["balsa"] if t in BALSA else [])):
                    p = pre.visitor(url, lang, region, hook, 1280, 800)
                    try:
                        visit(p, t, m, lang, region)
                    finally:
                        p.close()
        posts = [ln for ln in open(log.name) if " POST /api/plane" in ln]
        chk(not posts, f"el servidor calculó: {posts[:4]}")


def visit(p, t, m, lang, region):
    p.url0 = p.url0.rstrip("/") + "/"
    size = lambda: p.js("return performance.getEntriesByType('resource').reduce((a, e) => a + e.transferSize, 0) + performance.getEntriesByType('navigation')[0].transferSize")
    pre.pick(p, t, m, query="")                                   # (como un visitante: desde el inicio, tocando sus botones)
    n0, tag = size(), f"{t} {m} {region}"
    if p.js("return !!document.querySelector('#simple [data-s=\"next\"]')"):      # (al elegir cómo se hace, la página ya entra en «Hacerlo»)
        p.click('#simple [data-s="next"]')
    p.settle(300)
    kinds = []

    def saved(sel, kind):
        n = p.js("return window.__blobs.length")
        t0 = time.time()
        p.click(sel)
        if not chk(p.wait(f"window.__blobs.length > {n}", 40), f"{tag}: «{sel}» no baja nada"):
            p.shot(os.path.join(SHOTS or tempfile.gettempdir(), "test_ready_fallo.png"))
            print(p.js("return [window.planeEngine.log, [...document.querySelectorAll('.toast')].map((e) => e.innerText)]"), p.errors[-3:], p.failed[-3:])
            return
        b = p.js("const b = window.__blobs.at(-1), u = new Uint8Array(await b.arrayBuffer()); return [b.size, String.fromCharCode(...u.slice(0, 4))]")
        chk(b and b[1].startswith(kind), f"{tag}: {sel} → {b}")
        kinds.append(f"{kind[:4]!r} {b[0] / 1e6:.1f} MB en {time.time() - t0:.1f} s")
    if m == "print3d":
        saved('#simple [data-s="zip"]', "PK")
        t0 = time.time()
        p.click('#simple [data-s="real"]')
        chk(p.wait("window.plane.real()", 40), f"{tag}: no salen las piezas")
        kinds.append(f"piezas en {time.time() - t0:.1f} s")
    elif m == "balsa":
        chk(p.wait("window.plane.balsa.state().ready", 30), f"{tag}: no sale la madera")
        p.settle(300)
        saved('#simple [data-s="balzip"]', "PK")
        for sel, kind in (('#simple [data-bal="get"][data-v="test"]', "PK"), ('#simple [data-bal="get"][data-v="plan"]', "%PDF")):
            if "plan" in sel:
                p.click('#simple [data-s="stage"][data-v="3"]')
                p.settle(300)
            p.js(f"document.querySelector({json.dumps(sel)}).scrollIntoView({{ block: 'center' }})")
            p.settle(150)
            saved(sel, kind)
    else:
        p.click('#simple [data-s="how"][data-v="pdf"]')         # (el número de planchas es el de las plantillas: antes de elegirlas no se piden)
        chk(p.wait("window.plane.simple.state().sheets > 0", 30), f"{tag}: no salen las planchas")
        p.settle(100)
        saved('#simple [data-s="pdf"]', "%PDF")
        p.click('#simple [data-s="stage"][data-v="3"]')
        p.settle(300)
        saved('#simple [data-s="guide"]', "%PDF")
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        time.sleep(1)
        p.shot(os.path.join(SHOTS, f"{t}_{m}_{lang}.png"))
    if m == "balsa":
        p.js("await window.plane.balsa.fold()")
        chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 40), f"{tag}: no abre el armado")
        if SHOTS:
            time.sleep(1.5)
            p.shot(os.path.join(SHOTS, f"{t}_armado_{lang}.png"))
        p.js("window.plane.fold.close()")
    if m == "foamboard":
        p.click('#simple [data-s="fold"]')
        chk(p.wait("window.plane.fold.state().open && !window.plane.fold.state().loading", 40), f"{tag}: no abre «Armar»")
        if SHOTS:
            time.sleep(1.5)
            p.shot(os.path.join(SHOTS, f"{t}_fold_{lang}.png"))
        p.js("window.plane.fold.close()")
        p.settle(300)
        p.js("await window.plane.simple.act('trace')")
        p.wait("window.planeEngine.log.some((e) => e.path.endsWith('/trace'))", 30)
        time.sleep(1)
        if SHOTS:
            p.shot(os.path.join(SHOTS, f"{t}_trace_{lang}.png"))
        p.js("window.plane.trace.close()")
    p.settle(200)
    if m != "balsa":
        p.js("await window.plane.simple.act('servos')")
    p.settle(500)
    log = p.js("return window.planeEngine.log")
    other = [e for e in log if e.get("by") not in ("ready", "memory")]
    chk(log and not other, f"{tag}: no estaba hecho: {[(e.get('path'), e.get('by'), e.get('error')) for e in other]}")
    chk(not p.errors and p.js("return location.pathname") == "/workshop", f"{tag}: errores en la consola: {p.errors[:3]}")
    print(f"  {tag}: {len(log)} respuestas, todas hechas · tráfico {n0 / 1e6:.2f} MB de página + {(size() - n0) / 1e6:.2f} MB de este avión · {' · '.join(kinds)} · la más lenta {max((e.get('ms') or 0) for e in log)} ms", flush=True)


for w in a or ["claves", "viejo"]:
    print(w, flush=True)
    globals()[w]()
print(f"{ok} bien, {bad} mal")
sys.exit(1 if bad else 0)
