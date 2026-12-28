"""Junta todos los textos en español del taller de aviones: página (JS, HTML, JSON) y servidor (Python). Lo usan make_batches.py y test_i18n.py.
collect() → {patrón: {"f": {archivo: línea}, "maybe": bool, "doc": bool}}. «maybe» = una palabra suelta que puede ser un identificador."""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
PLANE = os.path.join(ROOT, "app", "static", "plane")
H = "\x01"
PY = ("aircraft", "foam", "radio", "picasim", "balsa")                       # módulos de mech3d/ que escriben textos para la gente
JSON_SKIP = {"_doc", "_nota", "id", "icon", "lvl", "level", "formula", "kind", "cat", "order", "layout", "ref", "url"}
OWN = {"fuerza_ecuaciones.js", "sim_sala.js", "sim_red.js", "sim_tiros.js", "sim_fpv.js", "sim_carga.js", "hilo.js", "hilo_geo.js", "hilo_zip.js", "sim.js", "sim_txt.js", "sim_ui.js", "sim_mando.js", "sim_mando_ui.js", "sim_modelo.js", "sim_equipo.js", "sim_escena.js", "sim_fisica.js", "sim_peso.js", "i18n.js", "print3mf.js", "tengo_adapta.js", "community.js", "shop.js", "shop_motor.js", "inapp.js", "shared.js", "compartir.js", "shared_admin.js", "importstart.js", "importui.js", "importfit.js", "importmeasure.js", "importmesh.js", "importmesh_worker.js", "importconv.js", "importconv_worker.js", "importconvskin.js", "importconvzip.js", "importconvplan.js", "importconvfly.js", "importconvfly_worker.js", "importconvkit.js", "importconvui.js", "importconvview.js", "importconvtxt.js", "importrefine.js", "tengo.js", "tengostart.js", "tengo_taller.js", "tengo_mio.js", "tengo_calc.js", "tengo_data.js", "tengo_sil.js", "fuerza.js", "fuerza_ui.js", "fuerza_mas.js", "fuerza_cuentas.js", "fuerza_vivo.js", "fuerza_aire.js", "fuerza_motor.js", "fuerza_txt.js", "fuerza_geo.js", "fuerza_calc.js", "fuerza_worker.js"}      # módulos que ya traen sus textos en los dos idiomas (también app/public.py)
EDGE = re.compile(r"^([^\w\x01\x02]*)(.*?)([^\w\x01\x02]*)$", re.S)
ENT = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&nbsp;": " ", "&#39;": "'"}


def key(t):
    """texto extraído → patrón del diccionario (sin adornos en los extremos, {} en los huecos)"""
    t = re.sub(r"\s+", " ", t.replace("<b>", "").replace("</b>", "")).strip()
    t = re.sub(r"\{[A-Za-z_]\w*(?:![rs])?(?::[^{}]*)?\}", H, t)        # (plantillas de .format guardadas en constantes)
    t = re.sub(H + "+", H, t)
    a, b, c = EDGE.match(t).groups()
    if ")" in c and "(" in b:
        b += c[:c.index(")") + 1]
    if "»" in c and "«" in b and b.count("«") > b.count("»"):
        b += c[:c.index("»") + 1]
    if "(" in a and b.count(")") > b.count("("):
        b = a[a.index("("):] + b
    if "«" in a and b.count("»") > b.count("«"):
        b = a[a.index("«"):] + b
    return b.replace(H, "{}").replace("\x02", "{#}")


def split(t):
    """trozos que el motor sabe traducir por separado"""
    out = [t]
    for sep in (" · ", " — "):
        out = [y for x in out for y in x.split(sep)]
    return out


def human(t):
    u = t.replace("{}", " ")
    if not re.search(r"[A-Za-zÀ-ÿ]{2,}", u):
        return None
    if re.search(r"[;{}]|=(?! )|^[-./#]|^\w+[-_.]\w+|https?:|^[MLHVCSQAZ][\d {}.-]+|rgba?\(|px\b", u.replace("{}", "")) and not re.search(r"[áéíóúñ¿¡]", u):
        if (re.search(r"[{}_#]|=(?! )|(?<! )=|px\b|rgba?\(|https?:", u) and len(re.findall(r"\b[a-zA-Z]{3,}\b", u)) < 4) or " " not in u.strip():
            return None
    ws = re.findall(r"[A-Za-zÀ-ÿ]+", u)
    if not any(len(w) > 1 for w in ws):
        return None
    if re.search(r"[áéíóúñÁÉÍÓÚÑ¿¡«]", u) or len(ws) > 1 and " " in u.strip() or re.match(r"[A-ZÁÉÍÓÚÑ][a-zà-ÿ]{2,}", u.strip()):
        return "yes"
    return "maybe"


def _js(files):
    r = subprocess.run(["node", "--expose-internals", os.path.join(HERE, "extract_js.cjs"), *files], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def _html(fn):
    from html.parser import HTMLParser
    out = []

    class P(HTMLParser):
        skip = 0

        def handle_starttag(self, tag, attrs):
            self.skip += tag in ("script", "style", "noscript")
            for k, v in attrs:
                if k in ("title", "placeholder", "aria-label", "alt", "label") and v:
                    out.append(dict(f=os.path.basename(fn), l=self.getpos()[0], k="attr", prop="", t=v))

        def handle_endtag(self, tag):
            self.skip -= tag in ("script", "style", "noscript")

        def handle_data(self, d):
            if not self.skip and d.strip():
                out.append(dict(f=os.path.basename(fn), l=self.getpos()[0], k="text", prop="", t=d))
    P().feed(open(fn, encoding="utf-8").read())
    return out


def _json(fn):
    out = []

    def go(v, k=""):
        if isinstance(v, dict):
            for a, b in v.items():
                if a not in JSON_SKIP:
                    go(b, a)
        elif isinstance(v, list):
            for x in v:
                go(x, k)
        elif isinstance(v, str):
            out.append(dict(f=os.path.basename(fn), l=0, k="text", prop=k, t=v))
    go(json.load(open(fn, encoding="utf-8")))
    return out


def raw():
    js = [f for f in sorted(glob.glob(os.path.join(PLANE, "*.js"))) if os.path.basename(f) not in OWN]
    out = _js(js) + _html(os.path.join(PLANE, "index.html"))
    for f in sorted(glob.glob(os.path.join(PLANE, "data", "*.json"))):
        out += _json(f)
    py = [f for f in sorted(glob.glob(os.path.join(ROOT, "mech3d", "*.py"))) if os.path.basename(f).startswith(PY)]
    py += [os.path.join(ROOT, "app", n) for n in ("aircraft_api.py", "picasim_api.py", "radio_api.py", "trace_api.py", "wing_api.py", "balsa_api.py") if os.path.exists(os.path.join(ROOT, "app", n))]
    r = subprocess.run([sys.executable, os.path.join(HERE, "extract_py.py"), *py], capture_output=True, text=True, check=True)
    return out + json.loads(r.stdout)


def collect():
    res = {}
    for o in raw():
        if o["k"] in ("arg", "id"):
            continue
        t = o["t"]
        for a, b in ENT.items():
            t = t.replace(a, b)
        for piece in split(t):
            k = key(piece)
            h = human(k) if k else None
            if not h:
                continue
            e = res.setdefault(k, {"f": {}, "maybe": h == "maybe"})
            e["f"].setdefault(o["f"], o["l"])
    return res


if __name__ == "__main__":
    R = collect()
    y = [k for k, v in R.items() if not v["maybe"]]
    print(len(R), "textos,", len(y), "seguros,", sum(map(len, y)), "letras")
