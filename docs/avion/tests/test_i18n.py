"""Prueba de cobertura de los dos idiomas del taller de aviones: lista todo lo que siga en español cuando está en inglés. Meta: 0.
Uso (con el Python del proyecto):  .venv/bin/python docs/avion/tests/test_i18n.py PARTE… [--url http://127.0.0.1:8142/avion] [--shots CARPETA] [--types trainer,biplane|all]
  texts    textos del código (JS, HTML, JSON y Python) que el diccionario no sabe traducir, con lo más parecido que ya hay (segundos, sin servidor)
  parity   el motor de la página (i18n.js) y el del servidor (mech3d/i18n.py) dan lo mismo (segundos, sin servidor)
  data     respuestas del servidor (planos, doblado, trazado, alas, servos, vuelo): cada texto pasa por el motor (--types all: los 36)
  docs     documentos: PDF de planos, guía de armado, SVG, DXF, ZIP de PicaSim; y que en español salen igual que siempre
  leeme    el LEEME del ZIP de piezas, sin construir (sin servidor)
  zip      ZIP de piezas para imprimir (construye el avión de verdad: tarda)
  page     recorre la página en Chrome; grupos con --only idioma,sencillo,movil,pasos,menus,galeria,partes,perfiles,foam,doblado,trazado,servos,picasim,avisos,tipos
Para traducir lo que falte: añade líneas «español|inglés» con docs/avion/tests/i18n/dict.py add archivo.txt
No arranca ningún servidor."""
import io
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.join(HERE, "i18n"), HERE]
args = sys.argv[1:]


def opt(k, d=None):
    if k in args:
        i = args.index(k)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return d


URL, SH, TY, ONLY = opt("--url", "http://127.0.0.1:8142/avion"), opt("--shots"), opt("--types", "trainer,biplane,jet_edf,seaplane,fw_zagi"), opt("--only")
API = URL.rsplit("/", 1)[0] + "/api/plane"
if TY == "all":
    TY = ",".join(sorted(f[:-5] for f in os.listdir(os.path.join(HERE, "designs")) if f.endswith(".json")))
TY = TY.split(",")
if SH:
    os.makedirs(SH, exist_ok=True)
found, bad = {}, 0                                            # texto en español → dónde salió
# palabras que están en el diccionario sólo en español pero también son nombres, siglas o inglés
FREE = set("mm cm la es de mech3d par op id sc sd ag mh ts kfm al el en tres no si con te lo fw oficio flite fold fly olson raw una ano nac anos liteply manifest".split()) - {"con", "una"}


def E():
    from mech3d import i18n
    return i18n.engine("en")


def spanish(t):
    """palabras españolas de un texto que ya debería estar en inglés"""
    e = E()
    w = [x for x in re.findall(r"[a-z]+", "".join(c for c in unicodedata.normalize("NFD", t) if not 0x300 <= ord(c) <= 0x36F).lower()) if len(x) > 2 and x in e.VES and x not in FREE]
    w += [x for x in re.findall(r"[^\W\d_]{4,}", t) if not x.isupper() and x.lower() not in FREE and unicodedata.normalize("NFD", x).encode("ascii", "ignore").decode().lower() not in e.KNOWN and not re.search(r"https?:|\w[-_.]\w", t)]
    return w if w or not re.search(r"[¿¡ñáéíóú]", t.lower()) else ["(acento)"]


def note(where, t, tr=""):
    k = re.sub(r"\d+(?:[.,]\d+)*", "#", re.sub(r"\s+", " ", t).strip())
    if k not in found:
        found[k] = (where, t.strip(), tr)


def fail(msg):
    global bad
    bad += 1
    print("  ✗", msg, flush=True)


def design(t, size="def"):
    return json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][size]


def post(path, body, raw=False):
    rq = urllib.request.Request(API + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=600) as r:
            b = r.read()
            return (b, dict(r.headers)) if raw else json.loads(b)
    except urllib.error.HTTPError as e:
        d = json.loads(e.read() or b"{}").get("detail")
        print(f"  {path}: {e.code} {d}")
        if isinstance(d, str) and E().check(d):
            note("error " + path, d, E().tr(d))
        return None


# ------------------------------------------------------------------ sin servidor
def t_texts():
    r = subprocess.run([sys.executable, os.path.join(HERE, "i18n", "dict.py"), "missing"], capture_output=True, text=True)
    print(r.stdout[-12000:], r.stderr[-800:])
    if not re.search(r"^0 sin traducir", r.stdout, re.M):
        fail("hay textos nuevos sin traducir")
    d = json.load(open(os.path.join(ROOT, "app/static/plane/data/i18n/en.json"), encoding="utf-8"))
    for k, v in d.items():
        if "{#}" in v:                                          # (el número saldría escrito así: «Former {#}»)
            fail(f"en el inglés los huecos son {{}}, no {{#}}: {k!r} → {v!r}")


def t_parity():
    import random
    import collect
    e, rnd = E(), random.Random(1)
    nums, names = ["7", "1", "12,5", "230", "12.500", "0,035", "3.25"], ["Ala derecha", "Fuselaje 1 (morro)", "PLA", "el estabilizador", "NACA 2412"]
    L = []
    for k in collect.collect():
        while "{}" in k:
            k = k.replace("{}", rnd.choice(nums) if rnd.random() < .75 else rnd.choice(names), 1)
        L.append(k)
    L += [f"✂ {x}…" for x in L[:300]] + [f"{a}. {b}." for a, b in zip(L[300:600], L[900:1200])]
    r = json.loads(subprocess.run(["node", os.path.join(HERE, "i18n", "node_engine.cjs")], input=json.dumps(L), capture_output=True, text=True, check=True).stdout)
    n = [(s, a, b) for s, a, b in zip(L, r["out"], ([e.tr(s), e.check(s)] for s in L)) if a != b and not (a[1] and b[1])]
    print(f"  {len(L)} textos, motor de la página: {r['build']:.0f} ms en arrancar, {r['ms'] / len(L):.2f} ms por texto nuevo; {len(n)} distintos")
    for s, a, b in n[:20]:
        fail(f"{s!r}\n     página   {a}\n     servidor {b}")


# ------------------------------------------------------------------ respuestas del servidor
SKIP = {"id", "joint", "joints", "mate", "group", "piece", "kind", "type", "hash", "role", "letter", "copy", "side", "role", "layer", "url", "mesh", "units", "color", "scheme", "airfoil", "tip_airfoil", "folder"}


def strings(v, k=""):
    if isinstance(v, dict):
        for a, b in v.items():
            if a not in SKIP and a != "design":
                yield from strings(b, a)
    elif isinstance(v, list):
        if len(v) > 40 and not isinstance(v[0], (dict, str, list)):
            return
        for x in v:
            yield from strings(x, k)
    elif isinstance(v, str) and k not in SKIP and re.search(r"[a-záéíóúñ]{3}", v):
        if not re.fullmatch(r"[a-z0-9_:.\-]+|#[0-9a-f]+|\w+_[\w.]+", v) or re.search("[áéíóúñ]", v):
            yield k, v


def t_data():
    n = 0
    for t in TY:
        d = design(t)
        for size in ("def",) if len(TY) > 8 else ("def", "min", "max"):
            d = design(t, size)
            t0 = time.time()
            for path in ("/foam", "/foam/fold", "/foam/trace", "/foam/wings", "/radio/auto?kind=print3d", "/radio/auto?kind=foamboard", "/stats", "/balsa", "/balsa/fold"):
                if path == "/balsa/fold" and not wood:
                    continue                                    # (este avión no sale en balsa: el motivo ya se miró)
                r = post(path, d)
                if path == "/balsa":
                    wood = bool(r and r["support"]["ok"])
                if r is None:
                    continue
                for k, s in strings(r):
                    n += 1
                    for ln in s.split("\n"):
                        if E().check(ln):
                            note(f"{path} {t}/{size} .{k}", ln, E().tr(ln))
            print(f"  {t}/{size}: {time.time() - t0:.0f} s, {len(found)} sin traducir", flush=True)
    print(f"  {n} textos vistos")


# ------------------------------------------------------------------ documentos
def pdf_text(b):
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", b, re.S):
        try:
            s = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        for q in re.finditer(rb"\(((?:\\.|[^\\()])*)\)\s*Tj", s, re.S):
            out.append(re.sub(rb"\\(.)", rb"\1", q.group(1)).decode("cp1252", "replace"))
    m = re.search(rb"/Title \(((?:\\.|[^\\()])*)\)", b)
    return out + ([re.sub(rb"\\(.)", rb"\1", m.group(1)).decode("cp1252", "replace")] if m else [])


def scan(where, L):
    for t in L:
        w = spanish(t)
        if w:
            note(where + " " + ",".join(sorted(set(w))[:4]), t)


def fname(h):
    m = re.search(r'filename="([^"]+)"', h.get("content-disposition") or h.get("Content-Disposition") or "")
    return m.group(1) if m else ""


def scan_zip(where, b):
    z = zipfile.ZipFile(io.BytesIO(b))
    scan(where + " (nombres)", [re.sub(r"[_/.]", " ", n) for n in z.namelist() if not n.startswith("User")])
    for n in z.namelist():
        if n.endswith((".txt", ".html")):
            t = z.read(n).decode("utf-8")
            scan(f"{where} {n}", t.splitlines())
            if SH:
                open(os.path.join(SH, re.sub(r"\W+", "_", where) + "_" + n), "w").write(t)
        elif n.endswith(".svg"):
            scan(f"{where} {n}", re.findall(r"<(?:text|title)[^>]*>([^<]+)<", z.read(n).decode("utf-8")))
        elif n.endswith(".dxf"):
            scan(f"{where} {n}", re.findall(r"\n  0\r?\nTEXT\r?\n(?:.*\r?\n)*?  1\r?\n([^\r\n]+)", z.read(n).decode("utf-8")))
        elif n.endswith(".xml") and n.startswith("UserSettings"):
            scan(f"{where} {n}", re.findall(r'm(?:Title|Info)="([^"]*)"', z.read(n).decode("utf-8")))
    return z.namelist()


def t_docs():
    for t in TY:
        d = design(t)
        wood = ("/balsa/pdf?kind=plan&page=A4", "/balsa/pdf?kind=templates&page=A4", "/balsa/svg", "/balsa/svg?kind=test", "/balsa/dxf") if post("/balsa", d)["support"]["ok"] else ()
        for path in ("/foam/pdf?page=A4", "/foam/guide?page=A4", "/foam/svg", "/foam/dxf", "/picasim/zip", *wood):
            body = d if "picasim" not in path else {"design": d, "kind": "foamboard"}
            t0, q = time.time(), "&" if "?" in path else "?"
            r = post(path + q + "lang=en", body, raw=True)
            if not r:
                fail(f"{t} {path}")
                continue
            b, h = r
            where = f"{t} {path.split('?')[0]}"
            scan(where + " (archivo)", [re.sub(r"[_.]", " ", fname(h))])
            if b[:4] == b"%PDF":
                L = pdf_text(b)
                scan(where, L)
                extra = f"{len(L)} textos"
                if SH:
                    open(os.path.join(SH, f"{t}{re.sub(r'[^a-z]+', '_', path.split('?')[0])}.pdf"), "wb").write(b)
            else:
                extra = f"{len(scan_zip(where, b))} archivos"
            print(f"  {where}: {fname(h)}, {len(b) // 1024} KB, {extra}, {time.time() - t0:.1f} s; {len(found)} sin traducir", flush=True)
        a, c = post("/foam/pdf?page=A4", d, raw=True)[0], post("/foam/pdf?page=A4&lang=es", d, raw=True)[0]
        if a != c or not any("Plancha" in x for x in pdf_text(a)):
            fail(f"{t}: sin decir idioma, el PDF sale en español como siempre")


def t_leeme():
    """el LEEME del ZIP de piezas, con su apartado de servos, sin construir nada (piezas inventadas, una de cada clase)"""
    from mech3d import aircraft as A, radio_build as rb, radio_links as rl
    groups = "wing aileron fuselage htail elevator vtail rudder hatch cowl canopy gear nacelle strut wheel boom_mount float duct winglet elevon pod motor flap".split()
    n = 0
    for t in TY:
        d = A.normalize_design(design(t))
        P = [dict(id=g + ("_key" if g in ("wing", "htail") else ""), name="Ala derecha 1 (raíz)", group=g, print_size=(100, 50, 20), fits_bed=g != "wing", mass_g=30.0) for g in groups]
        txt = A.readme(d, P, [f"{i}.stl" for i in range(len(P))], {k: {"spars": [{"d": 6, "length": 452, "pos": 0.27}]} for k in ("wing", "htail", "vtail")})
        txt += rb.readme(dict(d, radio=rl.auto_response(d, "print3d")["radio"]))
        for ln in txt.splitlines():
            n += 1
            if E().check(ln) and not re.search(r"#[0-9a-f]{6}", ln):
                note("LEEME " + t, ln.strip(), E().tr(ln).strip())
    print(f"  {len(TY)} aviones, {n} líneas")


def t_zip():
    for t in TY[:2]:
        r = post("/export?lang=en", {"design": design(t), "format": "stl"}, raw=True)
        if not r:
            fail(f"{t} export")
            continue
        n = scan_zip(f"{t} export", r[0])
        print(f"  {t}: {fname(r[1])}: {', '.join(n[:6])}… {len(n)} archivos; {len(found)} sin traducir", flush=True)


from i18n_page import t_page  # noqa: E402


if __name__ == "__main__":
    T = {"texts": t_texts, "parity": t_parity, "data": t_data, "docs": t_docs, "zip": t_zip, "leeme": t_leeme, "page": lambda: t_page(globals())}
    todo = [a for a in args if a in T] or ["texts", "parity"]
    for k in todo:
        print(f"== {k}", flush=True)
        T[k]()
    print(f"\n{len(found)} textos siguen en español")
    for k, (w, t, tr) in sorted(found.items(), key=lambda x: x[1][0]):
        print(f"  [{w}] {t[:260]}" + (f"\n        → {tr[:260]}" if tr and tr != t else ""))
    print("fallos:", bad)
    sys.exit(1 if bad or found else 0)
