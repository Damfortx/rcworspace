"""Resultados ya hechos de los 36 aviones de la galería a su tamaño recomendado: el visitante los baja como archivos y el servidor no calcula nada.

    nice -n 15 .venv/bin/python deploy/precompute.py            rehace sólo lo que haya cambiado (la primera vez, alrededor de una hora con 2 procesos)
    … deploy/precompute.py --check                              ¿siguen valiendo? Sale con error y dice qué cambió (lo usa la construcción de la imagen)
    … deploy/precompute.py --procs 8                            más rápido si nadie está usando el PC
    … deploy/precompute.py --only trainer,biplane --out DIR     una muestra en otra carpeta (para pruebas)

Cómo: 1) arranca app.public y abre la página DE VERDAD en Chrome, elige cada avión en el inicio como un visitante nuevo y apunta las peticiones que hace (así la clave
coincide seguro); 2) se las pide a ese mismo servidor, con el código de ahora; 3) lo guarda en deploy/ready/ (va dentro de la imagen), bien apretado (ready_pack.py).
Lo lee app/public.py (class Ready) y, en el navegador, app/static/plane/ready.js. Las respuestas sin empaquetar quedan en build/ready-cache/, que no se publica.

La clave de una petición (`key_of`) se calcula igual aquí y en ready.js: ruta + página + idioma (sólo archivos que se bajan) + diseño en JSON con las
claves ordenadas, sin lo que no cambia el resultado (`slim`). Si se toca una, tocar la otra: docs/avion/tests/test_ready.py las compara.
"""
import argparse
import ast
import gzip
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlsplit

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "deploy", "ready")
RAW = os.path.join(ROOT, "build", "ready-cache")
FORMAT = 2                                                      # subirlo si cambia el empaquetado o la clave (las respuestas de build/ready-cache siguen valiendo)
P = "/api/plane"
DOCS = {P + "/export", P + "/foam/guide", P + "/foam/pdf", P + "/balsa/pdf", P + "/balsa/svg"}      # salen en el idioma del visitante
ZIPS = {P + "/export", P + "/balsa/svg"}
CAD = {P + "/build", P + "/export"}
# visitantes: (idioma, región del navegador). La región decide papel y plancha (simple.js: US): Carta y 508 × 762, o A4 y 500 × 700.
PROFILES = (("en", "en-US"), ("es", "es-ES"))


# ================================================================================================ clave de una petición
def _num(x):
    """Un número como lo escribe JSON.stringify."""
    if isinstance(x, bool) or isinstance(x, int):
        return json.dumps(x)
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    s = repr(x)
    if "e" in s:
        m, e = s.split("e")
        e = int(e)
        if e < -6 or e >= 21:
            return f"{m}e{'+' if e > 0 else '-'}{abs(e)}"
        neg, m = m.startswith("-"), m.lstrip("-")
        s = ("-" if neg else "") + "0." + "0" * (-e - 1) + m.replace(".", "")
    return s


def canon(v):
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + canon(v[k]) for k in sorted(v)) + "}"
    if isinstance(v, list):
        return "[" + ",".join(map(canon, v)) + "]"
    return _num(v) if isinstance(v, (int, float)) else json.dumps(v, ensure_ascii=False)


EQUIPO = r"/(build|export|radio/check|foam(/(pdf|guide|fold|trace))?)$"      # dependen de dónde van batería y servos


def quien(a):
    """El tipo de avión y con qué medidas de fábrica se hizo (aircraft_mio.py, tipo())."""
    return {"type": a["type"], **({"v": a["v"]} if a.get("v") else {})}


def slim(path, body):
    """Sin lo que no cambia la respuesta: los datos del asistente, los colores y el nombre (salvo donde salen escritos) y, en las piezas de una
    impresora 3D sin servos, las opciones de foamboard. Las opciones de balsa sólo cuentan en /balsa*, y allí no cuentan las de foamboard ni los servos. (Comprobado en test_ready.py: con y sin ellos, los mismos bytes.)"""
    d, drop = body.get("design") if path == P + "/export" else body, {"assist"}
    if not isinstance(d, dict):
        return body
    if path.startswith(P + "/balsa"):                           # (del asistente, la balsa sólo mira el tipo de avión; de lo demás, nada de esto)
        o = {k: v for k, v in d.items() if k not in ("assist", "paint", "foam", "radio", "build", "balanceLab")}
        a = d.get("assist")
        return {**o, "assist": quien(a)} if isinstance(a, dict) and a.get("type") else o
    drop.add("balsa")
    if path in CAD and not d.get("radio"):
        drop |= {"foam", "build"}
    if path != P + "/export":
        drop.add("paint")
    if not re.search(EQUIPO, path) or not (d.get("balanceLab") or {}).get("servos"):
        drop.add("balanceLab")
    if path == P + "/build":
        drop.add("name")
    a = d.get("assist") or {}
    kind = a.get("type") if re.search(EQUIPO, path) else None
    d = {k: v for k, v in d.items() if k not in drop}
    if kind:                                                    # (dicen dónde va la batería, y el equipo depende del tipo de avión)
        d["assist"] = quien(a)
    return {**body, "design": d} if path == P + "/export" else d


def key_of(path, query, lang, body):
    q = "&".join(f"{k}={v}" for k, v in sorted(query.items()) if k in ("page", "kind", "zones"))
    return hashlib.sha256("\n".join([path, q, lang if path in DOCS else "", canon(slim(path, body)) if body is not None else ""]).encode()).hexdigest()[:16]


# ================================================================================================ ¿con qué código se hizo?
def _py(path):
    """Huella de un módulo sin contar comentarios, sangrías ni textos de ayuda: sólo lo que se ejecuta."""
    with open(path, encoding="utf-8") as f:
        t = ast.parse(f.read())
    for n in ast.walk(t):
        b = getattr(n, "body", None)
        if isinstance(b, list) and b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) and isinstance(b[0].value.value, str):
            b[0].value.value = ""
    return ast.dump(t)


def _words3(t):
    w = re.findall(r"[^\W\d_]+", t.lower())
    return {" ".join(w[i:i + n]) for n in (1, 2, 3) for i in range(len(w) - n + 1)}


def _english(path, wood=False):
    """Huella del diccionario contando sólo lo que puede salir en un PDF o en un LÉEME: las frases con algún trío de palabras seguidas que esté en mech3d o en
    las tablas. Así un texto nuevo de la página (lo que más cambia) no obliga a rehacer los archivos en inglés. wood: lo mismo para los archivos de balsa."""
    src = ""
    W = lambda f: os.path.basename(f).startswith("balsa")
    for f in (_files("mech3d/balsa*.py", "mech3d/aircraft.py", "mech3d/foamboard.py", "mech3d/i18n*.py", "app/balsa_api.py", "app/static/plane/data/balsa*.json", "app/static/plane/data/types.json") if wood else
              [f for f in _files("mech3d/aircraft*.py", "mech3d/foam*.py", "mech3d/radio*.py", "mech3d/servo*.py", "mech3d/i18n*.py", "app/aircraft_api.py", "app/static/plane/data/*.json") if not W(f)]):
        with open(f, encoding="utf-8") as h:
            src += re.sub(r"""["']\s*[frb]*["']""", "", h.read()) + "\n"
    have = _words3(src)
    with open(path, encoding="utf-8") as h:
        d = json.load(h)

    def mine(k):
        for part in re.split(r"\{[^}]*\}", k.lower()):          # («Tapa de {} izquierda»: cada trozo por su lado)
            w = re.findall(r"[^\W\d_]+", part)
            n = min(3, len(w))
            if n and any(" ".join(w[i:i + n]) in have for i in range(len(w) - n + 1)):
                return True
        return not re.search(r"[^\W\d_]", re.sub(r"\{[^}]*\}", "", k))
    return json.dumps({k: v for k, v in d.items() if mine(k) or mine(k.lower().replace("izquierd", "derech"))}, sort_keys=True).encode()


def _files(*pats):
    import glob
    return sorted(f for p in pats for f in glob.glob(os.path.join(ROOT, p)))


def sources():
    """{grupo: {archivo: huella}}. Un resultado vale mientras no cambie ningún archivo de su grupo."""
    M, D = "mech3d/", "app/static/plane/data/"
    tables = [D + x for x in ("fuselages.json", "parts.json", "servos.json")] + ["data/airfoils/*.dat", "deploy/requirements.txt"]
    servos = ["radio*.py", "servo*.py"]                          # (toda pieza y todo plano llevan ya el hueco de sus servos: radio_links.resolve)
    tables += [D + "equipo.json"]
    cad = [M + x for x in ("__init__.py", "aircraft*.py", *servos, "parts.py", "gears.py", "tuning.py", "export.py")] + ["app/aircraft_api.py", D + "types.json"] + tables
    foam = [M + x for x in ("__init__.py", "aircraft*.py", *servos, "foam*.py")] + [D + "types.json", "app/aircraft_api.py", "app/trace_api.py", "app/wing_api.py", "app/radio_api.py"] + tables
    wood = [M + x for x in ("__init__.py", "aircraft*.py", "foam*.py", "balsa*.py")] + ["app/balsa_api.py", D + "balsa*.json", D + "types.json"] + tables
    es = [M + "i18n*.py", "app/lang.py"]
    # la página: de aquí salen las peticiones (sin estilos ni textos; client.js y ready.js no cambian el diseño)
    page = ["app/static/plane/*.js", D + "fuselages.json", D + "parts.json", D + "types.json", D + "balsa*.json", "data/airfoils/*.dat"]
    groups = {"cad": cad, "foam": foam, "zip.es": cad + es, "zip.en": cad + es + [D + "i18n/en.json"], "pdf.es": foam + es, "pdf.en": foam + es + [D + "i18n/en.json"],
              "balsa": wood, "wood.es": wood + es, "wood.en": wood + es + [D + "i18n/en.json"], "page": page}
    memo, out = {}, {}
    for g, pats in groups.items():
        out[g] = {}
        for f in _files(*pats):
            r = os.path.relpath(f, ROOT)
            if g == "page" and re.search(r"/(ready|print3mf|engine\w*|i18n|community|shared\w*|import\w+|fuerza\w*|tengo\w*|tracelab|tracedraw|indice\w*|sim|sim_\w*|hilo|hilo_\w*)\.js$", r):
                continue
            m = (r, g == "wood.en" and r.endswith("i18n/en.json"))
            if m not in memo:
                memo[m] = hashlib.sha256(_py(f).encode() if f.endswith(".py") else _english(f, m[1]) if r.endswith("i18n/en.json") else open(f, "rb").read()).hexdigest()[:12]
            out[g][r] = memo[m]
    return out


def digest(files):
    return hashlib.sha256(json.dumps([1, files], sort_keys=True).encode()).hexdigest()[:12]


def group_of(path, lang):
    if path.startswith(P + "/balsa"):
        return f"wood.{lang}" if path in DOCS else "balsa"
    kind = "zip" if path == P + "/export" else "pdf" if path in DOCS else "cad" if path in CAD else "foam"
    return kind if kind in ("cad", "foam") else f"{kind}.{lang}"


def check(out=OUT):
    """Lista de problemas (vacía = todo vale)."""
    try:
        with open(os.path.join(out, "index.json"), encoding="utf-8") as f:
            ix = json.load(f)
    except (OSError, ValueError) as e:
        return [f"no hay resultados guardados en {out} ({type(e).__name__})"]
    bad, now = [], sources()
    if ix.get("format") != FORMAT:
        bad.append("se guardaron con otro formato")
    for g, files in now.items():
        old = ix["sources"].get(g, {})
        ch = sorted(f for f in {*files, *old} if files.get(f) != old.get(f))
        if ch:
            bad.append(f"{g}: cambió {', '.join(ch[:6])}{f' y {len(ch) - 6} más' if len(ch) > 6 else ''}")
    names = {r["f"] for r in ix["results"].values()}
    lost = [n for n in names if not os.path.isfile(os.path.join(out, "r", n))]
    if lost:
        bad.append(f"faltan {len(lost)} archivos, por ejemplo {lost[0]}")
    for n in names - set(lost):                                 # el nombre es la huella del contenido
        with open(os.path.join(out, "r", n), "rb") as f:
            if hashlib.sha256(f.read()).hexdigest()[:16] != n.split(".")[0]:
                bad.append(f"{n} está dañado")
    if ix.get("partial"):
        bad.append("es una muestra (--only), no los 36 aviones")
    return bad


# ================================================================================================ 1) las peticiones de la página de verdad
HOOK = """(() => { const real = window.fetch.bind(window); window.__cap = [];
  window.fetch = async (u, i = {}) => { const x = String((u && u.url) || u);
    if (/\\/api\\/plane\\//.test(x) && !/\\/(queue|cancel|community|feedback|shared|seen)/.test(x)) {
      window.__cap.push([x, i.body || null]);
      if (i.body && !/\\/radio\\//.test(x)) return new Response('{"detail":"apuntado"}', { status: 422, headers: { 'Content-Type': 'application/json' } }); }
    return real(u, i); };
  for (const k of ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced']) WebGL2RenderingContext.prototype[k] = () => {}; })()"""      # (sin dibujar: aquí sólo importan las peticiones)


def types():
    with open(os.path.join(ROOT, "app/static/plane/data/types.json"), encoding="utf-8") as f:
        j = json.load(f)
    return [t["id"] for t in (j if isinstance(j, list) else j["types"])]


def visitor(url, lang, region, hook=HOOK, w=1100, h=700):
    """Chrome sin ventana como un visitante nuevo de esa región (hook: un script que corre antes que la página)."""
    sys.path.insert(0, os.path.join(ROOT, "docs", "avion", "tests"))
    import ui_cdp
    goto, ui_cdp.Page.goto = ui_cdp.Page.goto, lambda self, u: None
    try:
        p = ui_cdp.Page(url, w, h, lang=lang, ui=None)
    finally:
        ui_cdp.Page.goto = goto
    p.ws.call("Network.setUserAgentOverride", userAgent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36", acceptLanguage=region)
    if hook:
        p.ws.call("Page.addScriptToEvaluateOnNewDocument", source=hook)
    p.url0 = url
    return p


def need(c, what):
    if not c:
        raise SystemExit(f"La página ya no se comporta como espera deploy/precompute.py: {what}. Mira home/page.js, simple.js y gallery.js, y corrige pick() o walk().")


def pick(p, typ, method, door="home", query="?engine=server"):
    """Un visitante nuevo que elige un avión y cómo lo va a hacer, con los botones de la página, y llega a «Hacerlo». door: "home" (la página de inicio, por donde entra
    casi todo el mundo) o "gallery" (la galería del taller). Las dos dan el mismo diseño: lo compara test_ready.py puertas.
    query="?engine=server": nada de memoria ni de Pyodide, que toda petición salga; query="": como un visitante de verdad."""
    p.ws.call("Storage.clearDataForOrigin", origin=p.url0.rstrip("/"), storageTypes="local_storage")
    ready = "window.plane && window.plane.ready && window.plane.ready() && document.documentElement.classList.contains('s-ready')"
    if door == "home":
        p.ws.call("Page.navigate", url=p.url0)
        need(p.wait("['/', '/es'].includes(location.pathname) && document.readyState === 'complete' && document.querySelector('#wall [data-t]')", 30), "no sale el inicio")
        need(p.js(f"""const q = (s) => document.querySelector(s), w = (f) => new Promise(async (ok) => {{ for (let k = 0; k < 100 && !f(); k++) await new Promise((r) => setTimeout(r, 30)); ok(!!f()); }});
            q('#wall [data-t="{typ}"]').click(); if (!await w(() => !q('#ask').hidden && q('[data-how="{method}"]'))) return false;
            if (q('[data-how="{method}"]').disabled) return false; q('[data-how="{method}"]').click(); return w(() => /#new={typ}&span=\\d+&make={method}$/.test(q('#make').href));"""), f"{typ}: el inicio no pregunta tamaño y material")
        if query:
            p.ws.call("Page.navigate", url=p.url0 + "workshop" + query + p.js("return document.querySelector('#make').hash"))
        else:
            p.click("#make")
        need(p.wait(f"location.pathname === '/workshop' && {ready} && window.plane.simple.state().stage === 2", 90), f"{typ}: el taller no entra en «Hacerlo»")
    else:
        p.goto(p.url0 + "workshop" + query)
        need(p.wait("document.querySelector('#gal[open]') && document.documentElement.classList.contains('s-ready') && document.querySelector('#gal-grid .gc')", 60), "no sale la galería")
        p.js("document.querySelector('#gal [data-cat=todos]').click(); await new Promise((r) => setTimeout(r, 120))")
        p.click(f'#gal-grid .gc[data-id="{typ}"]')
        p.settle(250)
        p.click('#gal-det [data-g="use"]')
        need(p.wait("document.querySelector('#s-start[open] [data-m]')", 20), f"{typ}: no pregunta cómo se hace")
        need(p.wait(f"(window.plane.design().assist || {{}}).type === {json.dumps(typ)}", 15), f"{typ}: la galería eligió otro avión")
        p.settle(150)
        p.click(f'#s-start [data-m="{method}"]')
    p.settle(250)
    need(p.wait(f"(window.plane.design().assist || {{}}).type === {json.dumps(typ)} && window.plane.method() === {json.dumps(method)}", 15), f"{typ}: quedó otro avión")


def walk(p, method):
    """Aprieta todo lo que hace falta para llevarse el avión y devuelve las peticiones: [[dirección, cuerpo], …]."""
    if method == "balsa":
        return walk_balsa(p)
    act = lambda *a: p.js(f"await window.plane.simple.act({', '.join(json.dumps(x) for x in a)})", raise_=False)     # (los botones de Sencillo)
    act("stage", 2)
    p.settle(150)
    if method == "print3d":
        act("zip")
        p.settle(150)
        act("real")
    else:
        p.js("await window.plane.foamPlans()")
        act("pdf")
        act("guide")
        act("fold")
        p.js("window.plane.fold.close()")
        act("trace")
        need(p.wait("window.__cap.some((c) => c[0].includes('/foam/trace'))", 20), "«Dibujarlas con regla» no pide el trazado")
        p.js("window.plane.trace.close()")
        p.js("window.plane.simple.ui('full'); window.plane.stepId('foam-method')")      # «Todas las opciones» → Método: técnicas del ala
        need(p.wait("window.__cap.some((c) => c[0].includes('/foam/wings'))", 20), "el paso «Método» no pide las alas")
        p.js("window.plane.simple.ui('simple')")
    p.settle(150)
    need(p.wait("window.__cap.some((c) => c[0].includes('/radio/check') && !JSON.parse(c[1]).radio)", 30), "no se piden los marcos de los servos que el avión enseña puestos (equipo3d.js)")
    p.js("window.__n = window.__cap.length")
    act("servos")                                               # «Poner los servos y probar»: comprobar, poner y volver a comprobar
    need(p.wait("window.__cap.slice(window.__n).filter((c) => c[0].includes('/radio/check')).length >= 1 && window.__cap.some((c) => c[0].includes('/radio/auto')) && window.plane.radio.state().servos >= 0", 60), "los servos no se ponen")
    p.settle(400)
    return p.js("return window.__cap.filter((c, i) => i < window.__n || c[0].includes('/radio/'))")      # (los planos CON servos ya son otro avión)


def walk_balsa(p):
    """Lo mismo en balsa: con láser (como sale de fábrica) y con cúter."""
    p.js("await window.plane.simple.act('stage', 2)", raise_=False)
    for cut, files in (("laser", ("svg", "test", "plan")), ("knife", ("templates", "plan"))):
        if cut == "knife":
            p.js("window.__n = window.__cap.length")
            p.click('#simple [data-bal="cut"][data-v="knife"]')
        need(p.wait(f"window.__cap.some((c) => /\\/balsa$/.test(c[0]) && JSON.parse(c[1]).balsa.cut === {json.dumps(cut)})", 20), f"en balsa ({cut}) no se piden las planchas")
        need(p.wait("!window.plane.balsa.state().busy", 20), "la balsa se queda esperando")
        for f in files:
            p.js(f"await window.plane.balsa.get({json.dumps(f)})")
        p.js("await window.plane.balsa.fold()", raise_=False)
        p.js("window.plane.fold.close()", raise_=False)
        p.settle(150)
    got = p.js("return window.__cap")
    for x, n in (("/balsa", 2), ("/balsa/fold", 2), ("/balsa/svg", 2), ("/balsa/pdf", 3)):
        need(len({u + b for u, b in got if b and urlsplit(u).path == P + x}) == n, f"en balsa se esperaban {n} peticiones a {x}")
    return got


def capture(url, want, say, n=6):
    """{clave: petición} de todos los aviones, y los perfiles alares que baja la página. Entre n navegadores, cada uno con su parte de los aviones."""
    n = max(1, min(n, len(want)))
    jobs = [(la, re_, want[i::n]) for la, re_ in PROFILES for i in range(n)]
    with ThreadPoolExecutor(n) as ex:
        L = list(ex.map(lambda j: _capture(url, *j, say), jobs))
    out, foils = {}, set()
    for o, f in L:
        foils |= f
        for k, v in o.items():
            out.setdefault(k, v)
    return out, sorted(foils)


def _balsa(t):
    with open(os.path.join(ROOT, "app/static/plane/data/balsa.json"), encoding="utf-8") as f:
        return t in json.load(f)["types_ok"]


DIG = [""]                                                      # huella de la página (main la pone)
ABRE = threading.Lock()                                         # (visitor() cambia ui_cdp un momento: de uno en uno)


def _capture(url, lang, region, want, say):
    out, foils = {}, set()
    with ABRE:
        p = visitor(url, lang, region)
    try:
        for t in want:
            for m in ("print3d", "foamboard", "balsa"):
                if m == "print3d" and region != PROFILES[0][1]:
                    continue                                    # (la región sólo cambia el papel, la plancha y las medidas de la madera)
                if m == "balsa" and not _balsa(t):
                    continue                                    # (los que admite el taller: data/balsa.json)
                t0 = time.time()
                hecho = os.path.join(RAW, "pasos", f"{digest([t, m, region])}-{DIG[0]}.json")      # (si algo se corta, lo ya apuntado con este mismo código no se repite)
                if os.path.isfile(hecho):
                    with open(hecho, encoding="utf-8") as g:
                        got = json.load(g)
                else:
                    for k in range(4):                          # (con el PC muy cargado, una página puede pasarse de tiempo)
                        try:
                            pick(p, t, m)
                            got = walk(p, m)
                            break
                        except (SystemExit, RuntimeError, OSError) as e:
                            if k == 3:
                                raise
                            say(f"  {region} {t} {m}: otra vez ({str(e)[:90]})")
                            time.sleep(5)
                    os.makedirs(os.path.dirname(hecho), exist_ok=True)
                    with open(hecho + f".{os.getpid()}", "w", encoding="utf-8") as g:
                        json.dump(got, g, ensure_ascii=False)
                    os.replace(hecho + f".{os.getpid()}", hecho)
                for u, body in got:
                    s = urlsplit(u)
                    if body is None:
                        foils.add(s.path)
                        continue
                    q, b = dict(parse_qsl(s.query)), json.loads(body)
                    q.pop("lang", None)
                    for la in ("en", "es") if s.path in DOCS else ("es",):
                        k = key_of(s.path, q, la, b)
                        out.setdefault(k, {"type": t, "method": m, "region": region, "path": s.path, "query": q, "lang": la, "body": b})
                say(f"  {region} {t} {m}: {len(got)} peticiones, {time.time() - t0:.0f} s")
    finally:
        p.close()
    return out, foils


# ================================================================================================ 2) las respuestas del servidor de verdad
class Server:
    """app.public en este PC, sin mirar lo ya guardado (MECH3D_READY=0), con su carpeta temporal."""

    def __init__(self, procs, port=0):
        if not port:
            with socket.socket() as q:
                q.bind(("127.0.0.1", 0))
                port = q.getsockname()[1]
        self.url, self.work, self.n = f"http://127.0.0.1:{port}/", tempfile.mkdtemp(prefix="mech3d-ready-"), 0
        env = dict(os.environ, PORT=str(port), MECH3D_READY="0", MECH3D_WORK=self.work, MECH3D_DATA=os.path.join(self.work, "data"), MECH3D_TRUST_PROXY="1", MECH3D_CAD_SLOTS="1",
                   MECH3D_CAD_PROCS=str(procs), MECH3D_GROUP_MB="6000", MECH3D_CAD_S="1200", MECH3D_REQ_S="1500", MECH3D_QUICK=str(procs + 1), MECH3D_CACHE_MB="1", MECH3D_PARTS_MB="400", MECH3D_QUICK_MB="4000")
        self.log = open(os.path.join(self.work, "log"), "wb")
        self.p = subprocess.Popen([sys.executable, "-m", "app.public"], cwd=ROOT, env=env, stdout=self.log, stderr=self.log, start_new_session=True)
        for _ in range(240):
            time.sleep(0.5)
            try:
                if json.load(urllib.request.urlopen(self.url + "healthz?deep=1", timeout=5))["ok"]:
                    return
            except (OSError, ValueError, KeyError):
                if self.p.poll() is not None:
                    break
        raise SystemExit("app.public no arranca:\n" + open(self.log.name).read()[-2000:])

    def ask(self, path, query="", lang="es", body=None):
        self.n += 1                                             # (cada petición, de «otro visitante»: los límites son para internet)
        rq = urllib.request.Request(self.url[:-1] + path + ("?" + query if query else ""), json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
                                    {"Content-Type": "application/json", "X-Lang": lang, "Accept-Encoding": "gzip", "X-Real-IP": f"10.{self.n >> 16 & 255}.{self.n >> 8 & 255}.{self.n & 255}"})
        for _ in range(5):
            try:
                with urllib.request.urlopen(rq, timeout=1600) as r:
                    b = r.read()
                    h = {k: v for k in ("Content-Type", "Content-Disposition") if (v := r.headers.get(k))}
                    return h, gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
            except urllib.error.HTTPError as e:
                txt = e.read().decode("utf-8", "replace")[:300]
                if e.code != 503:
                    raise SystemExit(f"El servidor no pudo con {path} ({e.code}): {txt}") from None
                time.sleep(2)
        raise SystemExit(f"{path}: el servidor sigue ocupado")

    def close(self):
        try:
            os.killpg(self.p.pid, signal.SIGTERM)
            self.p.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            self.p.kill()
        shutil.rmtree(self.work, ignore_errors=True)


def raw_path(key, dig):
    return os.path.join(RAW, dig, key)


def raw_read(f):
    with open(f, "rb") as h:
        head = json.loads(h.readline())
        return head, gzip.decompress(h.read())


def raw_write(f, head, body):
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f + ".tmp", "wb") as h:
        h.write(json.dumps(head).encode() + b"\n" + gzip.compress(body, 1, mtime=0))
    os.replace(f + ".tmp", f)


def compute(srv, reqs, digs, procs, say):
    """Pide lo que falte. Una construcción 3D a la vez (repartida en `procs` procesos); lo demás, `procs` a la vez."""
    from urllib.parse import urlencode
    todo = {k: r for k, r in reqs.items() if not os.path.isfile(raw_path(k, digs[group_of(r["path"], r["lang"])]))}
    say(f"{len(reqs)} respuestas; faltan {len(todo)}")
    done, t0 = [0], time.time()

    def one(k, r):
        t1 = time.time()
        h, b = srv.ask(r["path"], urlencode(r["query"]), r["lang"], r["body"])
        raw_write(raw_path(k, digs[group_of(r["path"], r["lang"])]), h, b)
        done[0] += 1
        say(f"  {done[0]}/{len(todo)} {r.get('type', '')} {r['path'][len(P):]} {r['lang']} · {len(b) >> 10} KB · {time.time() - t1:.1f} s · van {(time.time() - t0) / 60:.0f} min")

    zips = {k: r for k, r in todo.items() if r["path"] == P + "/export"}
    with ThreadPoolExecutor(procs) as ex:
        list(ex.map(lambda kr: one(*kr), [(k, r) for k, r in todo.items() if r["path"] not in CAD]))
    order = sorted(((k, r) for k, r in todo.items() if r["path"] in CAD and not (k in zips and r["lang"] != "es")), key=lambda kr: (kr[1]["type"], kr[1]["path"]))
    for k, r in order:                                          # (las piezas y después su ZIP, que aprovecha los sólidos)
        one(k, r)
    for k, r in zips.items():                                   # el ZIP en inglés sale del español como en app/aircraft_api.py: export()
        if r["lang"] != "es":
            sys.path.insert(0, ROOT)
            from app.lang import doc_name
            from mech3d import i18n
            h, b = raw_read(raw_path(key_of(r["path"], r["query"], "es", r["body"]), digs["zip.es"]))
            with i18n.use(r["lang"]):
                b = i18n.zip_out(b)
            cd = {k2: v for k2, v in h.items() if k2 == "Content-Disposition"}
            raw_write(raw_path(k, digs[group_of(r["path"], r["lang"])]), {**h, **doc_name(cd, r["lang"], r["body"]["design"].get("name") or "Mi avión")}, b)


# ================================================================================================ 3) empaquetar
BR = """const z = require('zlib'), fs = require('fs'), C = z.constants;
for (const f of JSON.parse(fs.readFileSync(0))) { const b = fs.readFileSync(f);
  fs.writeFileSync(f + '.br', z.brotliCompressSync(b, { params: { [C.BROTLI_PARAM_QUALITY]: 11, [C.BROTLI_PARAM_LGWIN]: 24, [C.BROTLI_PARAM_SIZE_HINT]: b.length } })); }"""


def brotli_files(files, procs):
    """Brotli al máximo, con node (el .venv no trae brotli)."""
    node = shutil.which("node")
    need(node, "hace falta node para comprimir")
    parts = [files[i::procs] for i in range(procs)]
    if not files:
        return
    ps = [(subprocess.Popen([node, "-e", BR], stdin=subprocess.PIPE), x) for x in parts if x]
    with ThreadPoolExecutor(len(ps) or 1) as ex:
        list(ex.map(lambda q: q[0].communicate(json.dumps(q[1]).encode()), ps))
    if any(p.returncode for p, _ in ps):
        raise SystemExit("No se pudo comprimir")


def pack(reqs, src, digs, out, procs, partial, say):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ready_pack
    tmp = out + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "r"))
    os.makedirs(os.path.join(tmp, "w"))
    units = {}                                                  # lo que va en el mismo archivo: los dos idiomas del mismo ZIP o PDF
    for k, r in reqs.items():
        units.setdefault(key_of(r["path"], r["query"], "*", r["body"]) if r["path"] in DOCS else k, []).append((k, r))
    where, small = {}, {}
    for ks in units.values():
        got = {r["lang"]: raw_read(raw_path(k, digs[group_of(r["path"], r["lang"])])) for k, r in ks}
        path, (h, b) = ks[0][1]["path"], next(iter(got.values()))
        if path == P + "/build":
            b = ready_pack.build(b)
        elif path in ZIPS:
            b = ready_pack.zips({la: (x, hd["Content-Disposition"]) for la, (hd, x) in got.items()})
        elif path in DOCS:
            b = ready_pack.pdfs({la: x for la, (_, x) in got.items()})
        elif not h["Content-Type"].startswith("application/json"):
            raise SystemExit(f"{path}: no sé guardar {h['Content-Type']}")
        ext = "m3d" if path in DOCS | CAD else "json"
        w = os.path.join(tmp, "w", hashlib.sha256(b).hexdigest()[:20])
        small[w] = ext
        with open(w, "wb") as f:
            f.write(b)
        for k, _ in ks:
            where[k] = w
    kept = os.path.join(RAW, "br")                              # (lo ya comprimido otra vez se reutiliza: Brotli al máximo es lo más lento)
    os.makedirs(kept, exist_ok=True)
    old = {w: os.path.join(kept, os.path.basename(w) + ".br") for w in small}
    brotli_files([w for w, f in old.items() if not os.path.isfile(f)], procs)
    for w, f in old.items():
        if os.path.isfile(f):
            os.utime(f)
            shutil.copyfile(f, w + ".br")
        else:
            shutil.copyfile(w + ".br", f + ".tmp")
            os.replace(f + ".tmp", f)
    name = {}
    for w, ext in small.items():
        with open(w + ".br", "rb") as f:
            b = f.read()
        name[w] = f"{hashlib.sha256(b).hexdigest()[:16]}.{ext}.br"
        with open(os.path.join(tmp, "r", name[w]), "wb") as f:
            f.write(b)
    shutil.rmtree(os.path.join(tmp, "w"))
    what = lambda r: " ".join(x for x in (r.get("type"), r["path"][len(P):], r["query"].get("page"), r["lang"] if r["path"] in DOCS else "") if x)
    ix = {"format": FORMAT, "sources": src, "results": {k: {"f": name[where[k]], "what": what(r)} for k, r in sorted(reqs.items())}}
    if partial:
        ix["partial"] = True
    with open(os.path.join(tmp, "index.json"), "w", encoding="utf-8") as f:
        json.dump(ix, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    say(sizes(out))


def sizes(out=OUT):
    with open(os.path.join(out, "index.json"), encoding="utf-8") as f:
        ix = json.load(f)
    by = {}
    for r in ix["results"].values():
        by.setdefault("perfiles" if "/airfoil" in r["what"] else r["what"].split("/", 1)[1].split(" ")[0], {})[r["f"]] = os.path.getsize(os.path.join(out, "r", r["f"]))
    L = [f"  {k:14} {len(v):4} archivos {sum(v.values()) / 1e6:7.1f} MB   medio {sum(v.values()) / len(v) / 1e3:7.0f} KB   mayor {max(v.values()) / 1e3:7.0f} KB" for k, v in sorted(by.items())]
    tot = {f: n for v in by.values() for f, n in v.items()}
    return "\n".join([f"{len(ix['results'])} respuestas, {len(tot)} archivos, {sum(tot.values()) / 1e6:.1f} MB", *L])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--check", action="store_true")
    a.add_argument("--procs", type=int, default=2)
    a.add_argument("--only", default="")
    a.add_argument("--out", default=OUT)
    a.add_argument("--port", type=int, default=0)
    o = a.parse_args()
    out = os.path.abspath(o.out)
    if o.check:
        bad = check(out)
        if bad:
            sys.exit("LOS RESULTADOS YA HECHOS SON VIEJOS. Rehazlos con:  nice -n 15 .venv/bin/python deploy/precompute.py\n  · " + "\n  · ".join(bad))
        print("ready: los resultados guardados valen para este código")
        return
    if o.only and out == OUT:
        a.error("--only necesita --out: una muestra no sustituye a los 36")
    say = lambda *x: print(*x, flush=True)
    if not o.only and not check(out):
        say("Todo está al día; no hay nada que hacer.\n" + sizes(out))
        return
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))       # (así se cierra también el servidor)
    t0, src = time.time(), sources()
    digs = {g: digest(f) for g, f in src.items()}
    want = o.only.split(",") if o.only else types()
    os.makedirs(RAW, exist_ok=True)
    srv = Server(o.procs, o.port)
    try:
        saved = os.path.join(RAW, f"requests-{digs['page']}-{digest(want)}.json")
        if os.path.isfile(saved):
            with open(saved, encoding="utf-8") as f:
                reqs, foils = json.load(f)
        else:
            say(f"1) peticiones de la página: {len(want)} aviones")
            DIG[0] = digs["page"]
            reqs, foils = capture(srv.url, want, say)
            with open(saved, "w", encoding="utf-8") as f:
                json.dump([reqs, foils], f, ensure_ascii=False)
        dat = [f"{P}/airfoil/{os.path.basename(f)[:-4]}" for f in _files("data/airfoils/*.dat")]
        for u in sorted({*foils, *dat, P + "/airfoils"}):       # perfiles alares: también eran cálculos
            reqs[key_of(u, {}, "es", None)] = {"path": u, "query": {}, "lang": "es", "body": None}
        say("2) respuestas")
        compute(srv, reqs, digs, o.procs, say)
    finally:
        srv.close()
    if sources() != src:
        raise SystemExit("El código cambió mientras se calculaba: vuelve a lanzarlo (sólo rehará lo afectado).")
    say("3) empaquetar")
    pack(reqs, src, digs, out, o.procs, bool(o.only), say)
    for f in os.scandir(os.path.join(RAW, "br")):
        if time.time() - f.stat().st_mtime > 7 * 86400:
            os.unlink(f.path)
    for d in os.listdir(RAW):                                   # respuestas de código que ya no existe (se deja una semana)
        f = os.path.join(RAW, d)
        if d != "br" and d not in digs.values() and os.path.isdir(f) and time.time() - os.path.getmtime(f) > 7 * 86400:
            shutil.rmtree(f, ignore_errors=True)
    say(f"Hecho en {(time.time() - t0) / 60:.0f} min → {out}")


if __name__ == "__main__":
    main()
