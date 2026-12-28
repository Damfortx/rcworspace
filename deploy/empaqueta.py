#!/usr/bin/env python3
"""Junta y reduce los módulos y los estilos de la página para la versión pública → deploy/paquete/ (lo sirve app/paquete.py). Las fuentes no se tocan.

    deploy/empaqueta.py            lo hace (unos 5 s)           deploy/empaqueta.py --check    sólo mira si vale para las fuentes de ahora
    --salida DIR   en otra carpeta          --three DIR  three.js 0.160.0 (build/ y examples/jsm/)          --esbuild BIN

Lo llama deploy/freeze.sh. No baja nada de internet: usa el esbuild que ya está en este PC (versión fija, abajo) y el three.js que lleva la imagen (los dos, en build/herramientas/).
Reglas: cada módulo existe una sola vez (los «?v=» se quitan en la copia); un import() con variable que no se sepa resolver para aquí; y los trozos se llaman por lo
que llevan dentro, con la huella del contenido delante: cambiar un módulo cambia su trozo y ninguno más.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import paquete  # noqa: E402

ESBUILD, THREE = "0.28.2", "0.160.0"
PL = os.path.join(ROOT, "app", "static", "plane")
# módulos que van en su propio trozo aunque siempre se pidan: así, tocar uno no obliga a bajar los demás
PARTE = ("three", "bodygeo.js", "geom.js", "sizing.js", "sizing3.js", "view3d.js", "foldlab.js", "radiolab.js", "tracelab.js", "balsaui.js", "foamui.js", "viewmodes.js", "ctxmenu.js", "camas.js", "gallery.js", "props.js",
         "share.js", "ui.js", "tips.js", "laserfoam.js", "hoja.js", "indice_txt.js")            # (éstos, para que las pruebas los puedan pedir por su nombre, M3D_I('./x.js'))
SIM = ("sim_ui.js", "sim_modelo.js", "sim_fisica.js", "sim_mando_ui.js")
SALA = ("sim_sala.js",)                                     # además, si se llega con #sala=CÓDIGO (y el archivo existe)
ID = r"[A-Za-z_$][\w$]*"


def para(*a):
    sys.exit("empaqueta: " + " ".join(map(str, a)))


def lee(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ herramientas de este PC
def herramienta(n):
    """build/herramientas/ de este proyecto o del que contiene esta copia (build/pubN, build/pendientes/…): no se publica."""
    d, r = ROOT, []
    while d != os.path.dirname(d):
        r.append(os.path.join(d, "build", "herramientas", n))
        d = os.path.dirname(d)
    return r


def busca_esbuild(dado):
    cand = [dado, os.environ.get("ESBUILD"), *herramienta("esbuild"), shutil.which("esbuild"),
            *sorted(glob.glob(os.path.join(os.path.dirname(os.path.realpath(ROOT)), "*", "node_modules", "@esbuild", "*", "bin", "esbuild"))),
            *sorted(glob.glob(os.path.join(ROOT, "node_modules", "@esbuild", "*", "bin", "esbuild")))]
    seen = []
    for c in cand:
        if c and os.path.isfile(c):
            v = subprocess.run([c, "--version"], capture_output=True, text=True).stdout.strip()
            if v == ESBUILD:
                return c
            seen.append(f"{c} ({v})")
    para(f"hace falta esbuild {ESBUILD} (no se baja solo). Ponlo en build/herramientas/esbuild, o di dónde está con --esbuild o ESBUILD=.", "Vistos: " + ", ".join(seen) if seen else "")


def busca_three(dado, tmp):
    for c in (dado, os.environ.get("MECH3D_THREE"), os.path.join(ROOT, "vendor", "three"), *herramienta("three")):
        if c and os.path.isfile(os.path.join(c, "build", "three.module.js")):
            return os.path.abspath(c)
    # el mismo que lleva la imagen (Dockerfile lo baja con su huella): se saca de la última congelada, sin red
    for img in ("mech3d-release", "mech3d-public"):
        c = subprocess.run(["docker", "create", "--pull", "never", img], capture_output=True, text=True)
        if c.returncode:
            continue
        i, d = c.stdout.strip(), os.path.join(tmp, "three")
        r = subprocess.run(["docker", "cp", "-q", f"{i}:/srv/vendor/three", d], capture_output=True)
        subprocess.run(["docker", "rm", i], capture_output=True)
        if not r.returncode and os.path.isfile(os.path.join(d, "build", "three.module.js")):
            return d
    para(f"no encuentro three.js {THREE}: di dónde está con --three o MECH3D_THREE=, o ten la imagen mech3d-release de una congelada anterior")


def brotli(files):
    js = ("const z=require('zlib'),f=require('fs');for(const p of process.argv.slice(1)){const b=f.readFileSync(p);"
          "f.writeFileSync(p+'.br',z.brotliCompressSync(b,{params:{[z.constants.BROTLI_PARAM_QUALITY]:11,[z.constants.BROTLI_PARAM_SIZE_HINT]:b.length}}))}")
    r = subprocess.run(["node", "-e", js, *files], capture_output=True, text=True)
    if r.returncode:
        para("no se pudo comprimir:", r.stderr[-500:])


# ------------------------------------------------------------------ la copia
RUTA = re.compile(r"""(['"])\./([\w.-]+\.js)(?:\?v=\d+)?\1""")


def con_variable(f, t):
    """Los import() que no dicen su archivo tal cual → qué archivos pueden ser. Uno que no se sepa, y se para: sería una segunda copia del módulo, o un fallo al usarlo."""
    r = set()
    for m in re.finditer(r"(?<![\w$.])import\(\s*(?:/\*.*?\*/\s*)?([^'\")\s][^)]*)\)", t):
        e, got = m[1].strip(), set()
        for q in re.finditer(rf"({ID})\.({ID})|({ID})|`([^`]*)`", re.sub(r"\$\{[^}]*\}", "", e) if e[0] != "`" else e):
            if q[4] is not None:                                # `./x.js?v=1${…}` o `${UI}&r=${n}`
                a, b = re.match(r"\./([\w.-]+\.js)", q[4]), re.match(rf"\$\{{({ID})\}}", q[4])
                if a:
                    got.add(a[1])
                elif b:
                    got |= valor(t, b[1])
            elif q[1]:
                o = re.search(rf"\b{re.escape(q[1])}\s*=\s*\{{([^}}]*)\}}", t)
                x = o and re.search(rf"\b{re.escape(q[2])}:\s*'\./([\w.-]+\.js)", o[1])
                if x:
                    got.add(x[1])
            else:
                got |= valor(t, q[3])
        if not got and re.fullmatch(rf"{ID}\[{ID}\]", e):        # V[k], para k de una lista: vale cualquiera de la tabla
            o = re.search(rf"\b{re.escape(e.split('[')[0])}\s*=\s*\{{([^}}]*)\}}", t)
            got = set(re.findall(r"'\./([\w.-]+\.js)", o[1])) if o else set()
        if not got and re.fullmatch(ID, e):                      # for (const m of [V.a, V.b, OTRO]) import(m)
            o = re.search(rf"for \(const {re.escape(e)} of \[([^\]]*)\]\)", t)
            for q in re.finditer(rf"({ID})(?:\.({ID}))?", o[1] if o else ""):
                x = re.search(rf"\b{re.escape(q[1])}\s*=\s*\{{([^}}]*)\}}", t) if q[2] else None
                y = x and re.search(rf"\b{re.escape(q[2])}:\s*'\./([\w.-]+\.js)", x[1])
                k = {y[1]} if y else valor(t, q[1]) if not q[2] else set()
                if not k:
                    para(f"{f}: import({e}) puede pedir «{q[0]}» y no sé qué archivo es")
                got |= k
        if not got:
            para(f"{f}: no sé qué archivo pide «{m[0]}». Escribe la ruta en una constante del mismo archivo, o enséñaselo a con_variable()")
        r |= got
    return r


def valor(t, n):
    m = re.search(rf"\b{re.escape(n)}\s*=\s*'\./([\w.-]+\.js)", t)
    return {m[1]} if m else set()


def copia(f, t, jsm):
    t = re.sub(r"""(\bfrom\s*|(?<![\w$.])import\s*\(\s*|(?<![\w$.])import\s*)(['"])(\./[\w.-]+\.js)(?:\?v=\d+)?\2""", r"\1\2\3\2", t)
    t = re.sub(r"(?<![\w$.])import\(`(\./[\w.-]+\.js)(?:[^`$]|\$\{(?:[^`{}]|`[^`]*`)*\})*`\)", r"import('\1')", t)      # (`./x.js?v=1${&r=n}`: los reintentos ya los hace M3D_I)
    t = re.sub(r"""(['"])three/addons/([^'"]+)\1""", lambda m: json.dumps(f"{jsm}/{m[2]}"), t)
    t = re.sub(r"new URL\('data/i18n/en\.json' \+ \(.*?\), new URL\('\./', import\.meta\.url\)\)", "new URL(M3D_U('./data/i18n/en.json'))", t)      # (engine.js: el mismo diccionario que ya bajó la página)
    t = re.sub(r"new URL\(([^(),]+), import\.meta\.url\)", r"new URL(M3D_U(\1))", t)
    t = re.sub(r"new URL\('/static/plane/([^']+)', location\.href\)", r"new URL(M3D_U('./\1'))", t)
    if f == "engine.js" and "M3D_U('./data/i18n/en.json')" not in t:
        print("AVISO: engine.js pide el diccionario de otra forma: el motor lo bajaría dos veces. Revisa copia()")
    return t


# ------------------------------------------------------------------
def haz(a, tmp):
    es, three = busca_esbuild(a.esbuild), busca_three(a.three, tmp)
    src, out = os.path.join(tmp, "src"), os.path.join(tmp, "out")
    os.makedirs(src)
    if f'REVISION = "{THREE.split(".")[1]}"' not in lee(os.path.join(three, "build", "three.module.js")) and f'"{THREE.split(".")[1]}"' not in lee(os.path.join(three, "build", "three.module.js"))[:4000]:
        para(f"{three} no es three.js {THREE}")
    index, todos = lee(os.path.join(PL, "index.html")), sorted(f for f in os.listdir(PL) if f.endswith(".js"))
    jsm, txt = os.path.join(three, "examples", "jsm"), {}
    for f in todos:
        txt[f] = lee(os.path.join(PL, f))
        with open(os.path.join(src, f), "w", encoding="utf-8") as h:
            h.write(copia(f, txt[f], jsm))
    # entradas: lo que piden el HTML y public.py, lo que se pide con variable, y lo que va en su propio trozo
    raices = [x for x in re.findall(r'<script type="module" src="/static/plane/([\w.-]+\.js)', index)]
    raices += [x for g in ("public.py", "shared.py") for x in re.findall(r'<script type="module" src="\{(?:self\.)?base\}plane/([\w.-]+\.js)"', lee(os.path.join(ROOT, "app", g)))]
    ent = list(dict.fromkeys(raices))
    vistos, cola = set(), list(ent) + ["shared_admin.js"]
    while cola:                                                 # sólo lo que se alcanza desde la página
        f = cola.pop(0)
        if f in vistos or f not in txt:
            continue
        vistos.add(f)
        var = con_variable(f, txt[f]) if f != "catalog.js" else set()
        ent += [v for v in sorted(var) if v not in ent]
        cola += [m[2] for m in RUTA.finditer(txt[f]) if "_worker" not in m[2]] + sorted(var)
        lit = {m[1] for m in re.finditer(r"""(?<![\w$.])import\(\s*['"]\./([\w.-]+\.js)""", txt[f])}
        ent += [v for v in sorted(lit) if v not in ent]
        cola += sorted(lit)                                     # (un *_worker.js que además se pide con import(), por si el navegador no sabe abrirlo: también entra)
    for f in PARTE:
        if f != "three" and f not in txt:
            print(f"AVISO: PARTE nombra {f}, que ya no existe")
        elif f not in ent:
            ent.append(f)
    if "shared_admin.js" in ent and "shared_admin.js" not in raices and "shared_admin" not in "".join(txt[f] for f in vistos):
        ent.remove("shared_admin.js")
    for f in ent:
        if f != "three" and f not in txt:
            para(f"se pide {f} y no está en app/static/plane")
    three_js = os.path.join(three, "build", "three.module.js")
    def orden(ent, sal, meta):
        return [es, *(f"three={three_js}" if e == "three" else f"{e[:-3]}={os.path.join(src, e)}" for e in ent), "--bundle", "--splitting", "--format=esm", "--minify", "--charset=utf8", "--target=esnext",
                f"--outdir={sal}", "--entry-names=[name]-[hash]", "--chunk-names=c-[hash]", f"--metafile={meta}", f"--alias:three={three_js}",
                "--define:import.meta.url=M3D_BASE", "--external:node:*", "--log-level=warning"]

    def corre(*a):
        r = subprocess.run(orden(*a), capture_output=True, text=True, cwd=tmp)
        if r.returncode or r.stderr.strip():
            para("esbuild:", r.stderr[-3000:])
    # Un módulo que el taller ya trae y que además se pide con import() no puede costar otra petición (sin señal, o con el modelo de la persona abierto, no debe pedirse nada):
    # todos esos salen por un solo módulo, puertas.js, que llega con el taller. Primera pasada: cuáles son
    corre(ent, os.path.join(tmp, "out0"), f"{tmp}/meta0.json")
    O = json.load(open(f"{tmp}/meta0.json", encoding="utf-8"))
    E0, dentro, cola = {o["entryPoint"]: k for k, o in O["outputs"].items() if o.get("entryPoint")}, set(), []
    cola = [k for e, k in E0.items() if os.path.basename(e) in raices]
    while cola:
        k = cola.pop()
        if k not in dentro:
            dentro.add(k)
            cola += [x["path"] for x in O["outputs"][k]["imports"] if x["kind"] == "import-statement" and not x.get("external")]
    ya = {i for k in dentro for i in O["outputs"][k]["inputs"]}
    puertas = sorted((os.path.basename(e), os.path.join(tmp, e)) for e in E0 if e in ya and os.path.basename(e) not in raices and os.path.basename(e) != "three.module.js")
    with open(os.path.join(src, "puertas.js"), "w", encoding="utf-8") as h:
        h.write("".join(f"import * as p{i} from {json.dumps(p)};\n" for i, (_, p) in enumerate(puertas)) + "export const P = {" + ", ".join(f"{json.dumps(n)}: p{i}" for i, (n, _) in enumerate(puertas)) + "};\n")
    ent.append("puertas.js")
    corre(ent, out, f"{tmp}/meta.json")
    O = json.load(open(f"{tmp}/meta.json", encoding="utf-8"))["outputs"]
    # nombre interno fijo: el del módulo, o la huella de la LISTA de módulos que lleva (no de lo que dicen)
    ids, corto = {}, lambda p: os.path.basename(p) if "/jsm/" not in p else "jsm/" + p.split("/jsm/")[1]
    donde = {}
    for k, o in O.items():
        e = o.get("entryPoint")
        ids[os.path.basename(k)] = ("three.js" if os.path.basename(e) == "three.module.js" else os.path.basename(e)) if e else "c" + hashlib.sha256(" ".join(sorted(map(corto, o["inputs"]))).encode()).hexdigest()[:7] + ".js"
        for i, x in o["inputs"].items():
            if x["bytesInOutput"]:
                donde.setdefault(corto(i), []).append(ids[os.path.basename(k)])
    if len(set(ids.values())) != len(ids):
        para("dos trozos con el mismo nombre")
    dos = {k: v for k, v in donde.items() if len(v) > 1}
    if dos:
        para("un módulo en dos trozos (habría dos copias):", dos)
    rx, files, js = re.compile("|".join(map(re.escape, sorted(ids, key=len, reverse=True)))), {}, []
    for k, o in O.items():
        t = rx.sub(lambda m: ids[m[0]], lee(os.path.join(out, os.path.basename(k))))
        t = re.sub(r"(?<![\w$.])import\(", "M3D_I(", t)
        if "/static/plane" in t or "import.meta" in t:
            para(f"{ids[os.path.basename(k)]}: queda una dirección de la versión suelta (/static/plane o import.meta): enséñasela a copia()", re.findall(r".{60}(?:/static/plane|import\.meta).{60}", t)[:2])
        i, b = ids[os.path.basename(k)], t.encode()
        files[paquete.nombre(i, b)] = b
        js.append([i, paquete.nombre(i, b), 0, len(b), [ids[os.path.basename(x["path"])] for x in o["imports"] if x["kind"] == "import-statement" and not x.get("external")]])
    js.sort(key=lambda x: x[0])
    at = {x[0]: n for n, x in enumerate(js)}
    for x in js:
        x[4] = [at[i] for i in x[4]]
    mal = [v for v in ent if (v if v != "three" else "three.js") not in at]
    if mal:
        para("sin trozo:", mal)

    # ---- estilos: las hojas de <head>, en su orden, una detrás de otra
    css, H = [], []
    for u in re.findall(r'<link rel="stylesheet" href="/static/([^"?]+)', index):
        css.append(u)
        t = lee(os.path.join(ROOT, "app", "static", u))
        if re.search(r"@import|@charset|@layer|@namespace", t):
            para(f"{u}: @import, @charset, @layer o @namespace no se pueden juntar sin cambiar lo que se ve")
        r = subprocess.run([es, "--loader=css", "--minify", "--charset=utf8", "--target=esnext", "--log-level=warning"], input=t, capture_output=True, text=True)
        if r.returncode or r.stderr.strip():
            para(f"{u}:", r.stderr[-1500:])
        H.append(r.stdout.strip())
    let = {}
    def letra(m):
        k = "plane/" + m[1]
        with open(os.path.join(PL, m[1]), "rb") as f:
            let[k] = f.read()
        return "url(/a/" + paquete.nombre(k, let[k]) + ")"
    hoja = re.sub(r"url\(/static/plane/([\w./-]+)\)", letra, "\n".join(H))
    if "/static/" in hoja:
        para("queda /static/ en los estilos")
    b = hoja.encode()
    nh = paquete.nombre("taller.css", b)
    files[nh] = b
    with open(os.path.join(PL, "data", "i18n", "en.json"), "rb") as f:      # el archivo más gordo en inglés: comprimido al máximo aquí, no al arrancar
        en = f.read()
    files[paquete.nombre("en.json", en)] = en

    # ---- lo que va escrito dentro del HTML
    def clasico(t, f):
        r = subprocess.run([es, "--minify", "--charset=utf8", "--target=esnext", "--log-level=warning"], input=t, capture_output=True, text=True)
        if r.returncode or r.stderr.strip():
            para(f"{f}:", r.stderr[-1500:])
        if "</" in r.stdout and re.search(r"</script|<!--", r.stdout, re.I):
            para(f"{f}: lleva «</script» o «<!--» y va dentro del HTML")
        return r.stdout.strip()
    i18 = txt["i18n.js"]
    for viejo, nuevo in (("D.currentScript ? D.currentScript.src : location.origin + '/static/plane/i18n.js'", "M3D_BASE"),
                         ("new URL(`data/i18n/${n}.json${v}`, HERE)", "M3D_U('./data/i18n/' + n + '.json')")):
        if i18.count(viejo) != 1:
            para("i18n.js cambió y no sé meterlo en la página: busco", viejo)
        i18 = i18.replace(viejo, nuevo)
    cli, carga = lee(os.path.join(ROOT, "deploy", "client.js")), lee(os.path.join(ROOT, "deploy", "carga.js"))

    # ---- de qué está hecho
    usa = {os.path.abspath(os.path.join(tmp, i)) for o in O.values() for i in o["inputs"]}
    fuentes = {}
    for p in usa - {os.path.join(src, "puertas.js")}:
        k = "plane/" + os.path.basename(p) if p.startswith(src + "/") else "three/" + os.path.relpath(p, three)
        q = os.path.join(PL, os.path.basename(p)) if p.startswith(src + "/") else p
        with open(q, "rb") as f:
            fuentes[k] = paquete.huella(f.read())
    for k, p in [("index.html", "app/static/plane/index.html"), ("public.js", "deploy/client.js"), ("carga.js", "deploy/carga.js"), ("plane/i18n.js", "app/static/plane/i18n.js"),
                 ("plane/data/i18n/en.json", "app/static/plane/data/i18n/en.json"), *((u, "app/static/" + u) for u in css), *((k, "app/static/" + k) for k in let)]:
        with open(os.path.join(ROOT, p), "rb") as f:
            fuentes[k] = paquete.huella(f.read())

    new = a.salida.rstrip("/") + ".new"
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    for n, b in files.items():
        with open(os.path.join(new, n), "wb") as f:
            f.write(b)
    brotli([os.path.join(new, n) for n in files])
    br = {}
    for n in files:
        with open(os.path.join(new, n + ".br"), "rb") as f:
            b = f.read()
        br[n] = paquete.huella(b)[:12]
        for x in js:
            if x[1] == n:
                x[2] = len(b)
    m = {"format": paquete.FORMAT, "esbuild": ESBUILD, "src": dict(sorted(fuentes.items())), "files": dict(sorted(br.items())), "js": js, "css": css, "hoja": nh, "sim": [s for s in SIM if s in at], "sala": [s for s in SALA if s in at], "puertas": [n for n, _ in puertas],
         "i18n": clasico(i18, "i18n.js"), "cliente": clasico(cli, "client.js"), "carga": clasico(carga, "carga.js")}
    if "sim_ui.js" not in m["sim"]:
        para("no encuentro sim_ui.js")
    with open(os.path.join(new, "paquete.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    old = a.salida.rstrip("/") + ".prev"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(a.salida):
        os.rename(a.salida, old)
    os.rename(new, a.salida)
    shutil.rmtree(old, ignore_errors=True)
    tam = lambda L: (len(L), sum(js[i][3] for i in L) // 1000, sum(js[i][2] for i in L) // 1000)
    tod = paquete.cierre(js, [*raices, "puertas.js"])
    sim = [i for i in paquete.cierre(js, m["sim"]) if i not in tod]
    print("paquete: {} trozos | taller {} ({} KB, {} KB en la red) | simulador {} más ({}, {}) | estilos {} KB".format(len(js), *tam(tod), *tam(sim), os.path.getsize(os.path.join(a.salida, nh + ".br")) // 1000))
    if a.detalle:
        for i in sorted(tod, key=lambda i: -js[i][2]):
            print("  ", js[i][0], js[i][2], [k for k, v in donde.items() if js[i][0] in v][:9])


def fuentes_ahora(three=None):
    """Lo mismo que lee app/public.py al arrancar, para comprobar el paquete sin arrancarlo."""
    raw, st = {}, os.path.join(ROOT, "app", "static")
    for base, _, fs in os.walk(PL):
        for f in fs:
            p = os.path.join(base, f)
            raw["plane/" + os.path.relpath(p, PL)] = open(p, "rb").read()
    raw["modes.css"] = open(os.path.join(st, "modes.css"), "rb").read()
    raw["public.js"] = open(os.path.join(ROOT, "deploy", "client.js"), "rb").read()
    three = three or os.environ.get("MECH3D_THREE") or os.path.join(ROOT, "vendor", "three")
    for base, _, fs in os.walk(three):
        for f in fs:
            p = os.path.join(base, f)
            raw["three/" + os.path.relpath(p, three)] = open(p, "rb").read()
    return raw, lee(os.path.join(PL, "index.html"))


def revisa(carpeta=None, three=None):
    """'' si vale; si no, por qué no. Lo llaman deploy/check.py (al construir la imagen) y --check."""
    try:
        paquete.Paquete(*fuentes_ahora(three), carpeta)
        return ""
    except (paquete.Viejo, ValueError, KeyError, OSError) as e:
        return f"{type(e).__name__}: {e}"


if __name__ == "__main__":
    q = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    q.add_argument("--salida", default=os.path.join(ROOT, "deploy", "paquete"))
    q.add_argument("--three")
    q.add_argument("--esbuild")
    q.add_argument("--check", action="store_true")
    q.add_argument("--detalle", action="store_true")
    a = q.parse_args()
    a.salida = os.path.abspath(a.salida)
    if not a.check:
        with tempfile.TemporaryDirectory(prefix="empaqueta_") as tmp:
            haz(a, os.path.realpath(tmp))
    mal = revisa(a.salida, a.three)
    if mal:
        para("el paquete no vale:", mal)
    print("paquete: al día")
