"""Página de inicio, direcciones y enlaces viejos, sin navegador (app/public.py; docs/avion/diseno-inicio/ui_spec.md §1, §6 y §7.1).
Uso: .venv/bin/python docs/avion/tests/test_home.py [--port 8200]      Arranca y cierra sus propios servidores. Necesita node."""
import base64, gzip, hashlib, http.client, json, os, re, signal, subprocess, sys, tempfile, time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
PLANE, HOME, KEY = os.path.join(ROOT, "app/static/plane"), os.path.join(ROOT, "app/static/plane/home"), "clave-de-prueba-local-123456"
PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8200
TMP, NEW, OLD = tempfile.mkdtemp(prefix="mech3d-home-"), "rcplaneworkshop.com", "rc-plane-workshop-production.up.railway.app"
ok = bad = 0


def chk(c, msg, extra=""):
    global ok, bad
    ok, bad = (ok + 1, bad) if c else (ok, bad + 1)
    if not c:
        print("  ✗", msg, extra if extra != "" else "", flush=True)
    return bool(c)


def req(path, method="GET", host=NEW, **h):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
    c.request(method, path, headers={"Host": host, **{k.replace("_", "-"): v for k, v in h.items()}})
    r = c.getresponse()
    b = r.read()
    c.close()
    return r.status, b, {k.lower(): v for k, v in r.getheaders()}


def serve(**env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("MECH3D_")}
    e.update(MECH3D_WORK=TMP + "/work", MECH3D_DATA=TMP + "/data", MECH3D_STATS_KEY=KEY, PYTHONDONTWRITEBYTECODE="1", HOST="127.0.0.1", PORT=str(PORT), **env)
    p = subprocess.Popen(["nice", "-n", "15", sys.executable, "-m", "app.public"], cwd=ROOT, env=e, stdout=open(TMP + "/log.txt", "a"), stderr=subprocess.STDOUT)
    for _ in range(150):
        try:
            if req("/healthz")[0] == 200:
                return p
        except OSError:
            if p.poll() is not None:
                break
            time.sleep(0.2)
    p.kill()
    raise SystemExit("no arrancó:\n" + open(TMP + "/log.txt").read()[-2500:])


def stop(p):
    p.send_signal(signal.SIGTERM)
    p.wait(20)


def rows(L, host=NEW):
    """[(dirección, código, destino)]: igual con GET y con HEAD."""
    for path, code, to in L:
        for m in ("GET", "HEAD"):
            s, b, h = req(path, m, host)
            chk((s, h.get("location")) == (code, to), f"{m} {host[:3]}… {path}", f"→ {s} {h.get('location')} (se esperaba {code} {to})")
            chk(m == "GET" or not b, f"HEAD {path} trae cuerpo")


class Doc(HTMLParser):
    """Lo que ve un navegador: scripts escritos dentro, metadatos y direcciones."""

    def __init__(self, t):
        super().__init__(convert_charrefs=True)
        self.inline, self.meta, self.link, self.src, self.hrefs, self.title, self._in = [], {}, [], [], [], "", None
        self.feed(t)

    def handle_starttag(self, g, a):
        a = dict(a)
        self._in = (g, a)
        if g == "meta":
            self.meta[a.get("name") or a.get("property")] = a.get("content")
        if g == "link":
            self.link.append(a)
        if a.get("src"):
            self.src.append(a["src"])
        if g == "a":
            self.hrefs.append(a.get("href"))
        if g == "script" and not a.get("src"):
            self.inline.append([a, ""])

    def handle_endtag(self, g):
        self._in = None

    def handle_data(self, d):
        if self._in and self._in[0] == "script" and not self._in[1].get("src"):
            self.inline[-1][1] += d
        elif self._in and self._in[0] == "title":
            self.title += d

    def rel(self, r):
        return [x["href"] for x in self.link if x.get("rel") == r]

    def data(self, i):
        return json.loads(next(t for a, t in self.inline if a.get("id") == i))


def scripts_ok(doc, csp, name):
    d = dict((x.split(" ", 1) + [""])[:2] for x in csp.split("; "))
    need = {"'sha256-" + base64.b64encode(hashlib.sha256(t.encode()).digest()).decode() + "'" for a, t in doc.inline if t.strip() and a.get("type", "") in ("", "module", "importmap")}
    have = {x for x in d["script-src"].split() if x.startswith("'sha256")}
    chk(need == have, f"{name}: las huellas de la política no son las de sus scripts", f"{len(need)} / {len(have)}")
    chk("unsafe" not in d["script-src"] and d["base-uri"] == d["form-action"] == d["default-src"] == "'none'", f"{name}: política floja", csp)
    return d


def node(code, data):
    r = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(data).encode(), capture_output=True)
    if r.returncode:
        raise SystemExit(r.stderr.decode()[-1500:])
    return json.loads(r.stdout)


# ejecuta el primer <script> de una página (o la mudanza) con un navegador de mentira y dice adónde manda (null: se queda) y qué enseña
FAKE = """import fs from 'fs'; import vm from 'vm'; const o = [];
for (const { js, url, ls, lang } of JSON.parse(fs.readFileSync(0))) { const u = new URL(url); let to = null; const cls = new Set(), made = [];
  const el = () => ({ appendChild(e) { made.push(e); }, textContent: '' });
  const ctx = { location: { search: u.search, hash: u.hash, pathname: u.pathname, replace: (x) => { to ??= new URL(x, u).href; } }, unescape, encodeURIComponent, btoa, JSON, Object,
    localStorage: { getItem: (k) => ls[k] ?? null, setItem: (k, v) => { ls[k] = String(v); }, removeItem: (k) => { delete ls[k]; } },
    document: { documentElement: { lang, classList: { add: (c) => cls.add(c) } }, getElementById: el, createElement: el } };
  vm.runInNewContext(js, ctx); o.push({ to, back: cls.has('back'), links: made.map((e) => e.href).filter(Boolean), lang: ls['mech3d.plane.lang'] ?? null }); }
console.log(JSON.stringify(o));"""


def follow(url, ls=None):
    """Como un navegador: sigue redirecciones (el «#…» se conserva si la respuesta no trae otro) y el primer script del inicio, hasta la página que se queda."""
    ls = {f"mech3d.plane.{k}": v if isinstance(v, str) else json.dumps(v) for k, v in (ls or {}).items()}
    for _ in range(9):
        u = urlsplit(url)
        s, b, h = req(u.path + ("?" + u.query if u.query else ""), host=u.netloc)
        if s in (302, 308):
            n = urljoin(url, h["location"])
            url = n if "#" in n or not u.fragment else n + "#" + u.fragment
            continue
        if not chk(s == 200, f"{url} → {s}"):
            return url, []
        t = b.decode()
        old = u.netloc == OLD
        if not old and u.path not in ("/", "/es"):
            return url, []
        d = Doc(t)
        r = node(FAKE, [{"js": d.inline[0][1], "url": url, "ls": ls, "lang": re.search(r'<html lang="(\w+)"', t)[1]}])[0]
        if not r["to"]:
            return url, r["links"]
        if urlsplit(r["to"]).netloc != u.netloc:
            ls = {}                                             # (lo guardado en el navegador es de cada dirección)
        url = r["to"]
    chk(False, "da vueltas sin parar", url)
    return url, []


P = None
try:
    P = serve()
    A = "aaaaaaaaaa"
    print("direcciones", flush=True)
    rows([("/", 200, None), ("/es", 200, None), ("/workshop", 200, None), ("/?lang=en", 200, None), ("/es?lang=es", 200, None), ("/?utm_source=x", 200, None), ("/workshop?lang=es&ui=full&s=2", 200, None),
          ("/?ui=full", 302, "/workshop?ui=full"), ("/?lang=es&ui=simple&s=2", 302, "/workshop?lang=es&ui=simple&s=2"), ("/es?ui=full", 302, "/workshop?ui=full&lang=es"), ("/?engine=server", 302, "/workshop?engine=server"),
          ("/?lang=es", 302, "/es?lang=es"), ("/?a=1&lang=es", 302, "/es?a=1&lang=es"), ("/es?lang=en", 302, "/?lang=en"),
          ("/community", 302, "/workshop#community"), ("/community?lang=es", 302, "/workshop?lang=es#community"), ("/my-planes", 302, "/workshop#mine"), (f"/p/{A}", 302, f"/workshop#a={A}"), ("/p/zz", 302, "/"),
          ("/p/%2F%2Fevil.com", 404, None), ("/p/%0d%0aSet-Cookie:x", 302, "/"), ("/avion", 302, "/workshop"), ("/avion?lang=es&ui=full", 302, "/workshop?lang=es&ui=full"),
          *((f"/{x}/?a=1", 308, f"/{x}?a=1") for x in ("es", "workshop", "avion", "community", "my-planes")), (f"/p/{A}/", 308, f"/p/{A}"),
          ("/og.jpg", 200, None), ("/og-es.jpg", 200, None), ("/sitemap.xml", 200, None), ("/robots.txt", 200, None), ("/crear", 404, None), ("/tattoo", 404, None)])
    chk(all(req(x)[2]["cache-control"] == "no-store" for x in ("/avion", "/community", "/my-planes", f"/p/{A}", "/?ui=full", "/?lang=es")), "un navegador podría recordar una redirección")

    print("mudanza desde la dirección vieja", flush=True)
    for x in ("/", "/es", "/workshop", "/?ui=full", "/?lang=es", "/es?lang=en"):
        s, b, h = req(x, host=OLD)
        chk(s == 200 and b"We moved to" in b and h["cache-control"] == "no-store", f"vieja {x}")
        scripts_ok(Doc(b.decode()), h["content-security-policy"], "mudanza")
    rows([("/community", 302, f"https://{NEW}/community"), ("/my-planes?lang=es", 302, f"https://{NEW}/my-planes?lang=es"), (f"/p/{A}", 302, f"https://{NEW}/p/{A}"), ("/avion?ui=full", 302, "/workshop?ui=full")], OLD)
    plane = {"name": "Ñandú «1»", "wing": {"span": 1000}, "assist": {"type": "trainer"}}
    pack = "#p=0." + base64.urlsafe_b64encode(json.dumps(plane, separators=(",", ":"), ensure_ascii=False).encode()).decode().rstrip("=")
    N, O = f"https://{NEW}", f"https://{OLD}"
    for what, url, ls, want in (
            ("nadie", O + "/", {}, N + "/"), ("en español", O + "/", {"lang": "es"}, N + "/es?lang=es"),
            ("con un avión, Simple", O + "/", {"lang": "en", "ui": '"simple"', "current": plane}, N + "/workshop?lang=en&ui=simple" + pack),
            ("con un avión, sin modo", O + "/", {"current": plane}, N + "/workshop" + pack), ("con un avión, en español", O + "/", {"lang": "es", "current": plane}, N + "/workshop?lang=es" + pack),
            ("/avion con un avión", O + "/avion", {"lang": "es", "ui": '"full"', "current": plane}, N + "/workshop?lang=es&ui=full" + pack),
            ("enlace viejo a un avión", O + "/?lang=en&ui=simple#p=0.abc", {}, N + "/workshop?lang=en&ui=simple#p=0.abc"), ("enlace viejo a la comunidad", O + "/#community", {}, N + "/workshop#community"),
            ("corto", O + f"/p/{A}", {}, N + f"/workshop#a={A}"),
            # y los de la dirección de ahora
            ("#p", N + "/#p=0.abc", {}, N + "/workshop#p=0.abc"), ("#a", N + f"/?lang=es#a={A}", {}, N + f"/workshop?lang=es#a={A}"), ("#community", N + "/#community", {}, N + "/workshop#community"),
            ("#mine", N + "/es#mine", {}, N + "/workshop#mine"), ("?ui con avión", N + "/?lang=es&ui=simple#p=0.abc", {}, N + "/workshop?lang=es&ui=simple#p=0.abc"),
            ("/avion con avión", N + "/avion?ui=full#p=0.abc", {}, N + "/workshop?ui=full#p=0.abc"), ("idioma guardado", N + "/", {"lang": "es"}, N + "/es"), ("en inglés a propósito", N + "/es?lang=en", {"lang": "es"}, N + "/?lang=en")):
        got, _ = follow(url, ls)
        chk(got == want, what, f"\n      {got}\n      {want}")
    got, links = follow(O + "/", {"lang": "es", "ui": '"simple"', "current": plane, "saved": {"Uno": {"design": plane, "t": 1}, "Dos": plane}})
    chk(got == O + "/" and len(links) == 3 and links[0] == N + "/?lang=es&ui=simple" + pack and follow(links[0])[0] == N + "/workshop?lang=es&ui=simple" + pack, "con varios guardados los enseña y cada uno llega al taller", links)

    print("páginas", flush=True)
    SITE = {}
    for lang, path in (("en", "/"), ("es", "/es")):
        s, b, h = req(path)
        t = b.decode()
        d = SITE[lang] = Doc(t)
        c = scripts_ok(d, h["content-security-policy"], path)
        chk(c["script-src"].count("'") == 2 * c["script-src"].count("'sha256-") and c["connect-src"] == c["font-src"] == "'self'" and c["img-src"] == "'self' data:", f"{path}: política del inicio", c)
        chk(not [a for a, _ in d.inline if a.get("onclick")] and not re.search(r"<\w+[^>]*\son\w+=", re.sub(r"<script.*?</script>", "", t, flags=re.S)), f"{path}: un onclick escrito no funcionaría")
        chk(h["cache-control"] == "no-cache" and req(path, if_none_match=h["etag"])[0] == 304 and f'<html lang="{lang}"' in t, f"{path}: se revalida")
        chk(gzip.decompress(req(path, accept_encoding="gzip")[1]) == b, f"{path}: comprimida es la misma")
        chk("/static/" not in t and "MOCK" not in t and "?demo" not in t and "three" not in " ".join(d.src), f"{path}: quedan restos de la maqueta")
        u = N + ("/es" if lang == "es" else "/")
        chk(d.rel("canonical") == [u] and d.meta["og:url"] == u and {(x["hreflang"], x["href"]) for x in d.link if x.get("rel") == "alternate"} == {("en", N + "/"), ("es", N + "/es"), ("x-default", N + "/")}, f"{path}: canonical y hreflang")
        chk(d.meta["og:image"] == N + ("/og-es.jpg" if lang == "es" else "/og.jpg") and d.meta["twitter:card"] == "summary_large_image" and 50 < len(d.meta["description"]) < 200 and d.title, f"{path}: descripción e imagen")
        ld = [json.loads(x) for a, x in d.inline if a.get("type") == "application/ld+json"]
        chk(len(ld) == 1 and ld[0]["@type"] == "WebApplication" and ld[0]["offers"]["price"] in (0, "0") and not {"aggregateRating", "review"} & set(ld[0]), f"{path}: datos para buscadores", ld)
        cfg = d.data("cfg")
        chk(cfg["shared"] is True and cfg["count"] is True and len(cfg["pre"]) > 30, f"{path}: cfg", str(cfg)[:200])
        chk(all(req(x.replace(N, ""))[0] == 200 for x in [*cfg["pre"], *d.rel("preload"), *d.src, d.meta["og:image"]]), f"{path}: pide algo que no existe")
        chk(all(x and (x.startswith(("#", "/workshop", "/es")) or x == "/" or x.startswith("/community") or x.startswith("/my-planes") or x == "/help" or x.startswith("https://")) for x in d.hrefs), f"{path}: enlaces", d.hrefs)
    s, b, h = req("/workshop")
    w = Doc(b.decode())
    c = scripts_ok(w, h["content-security-policy"], "/workshop")
    chk(w.title == "RC Plane Workshop: design and download" and w.rel("canonical") == [N + "/workshop"] and w.meta["og:image"] == N + "/og.jpg" and w.meta["twitter:card"] == "summary_large_image", "/workshop: título, canonical e imagen")
    pre = SITE["en"].data("cfg")["pre"]
    if "M3D_PLAN=" in b.decode():                               # con el paquete (app/paquete.py): lo que bajará su cargador, con los mismos nombres
        sys.path.insert(0, ROOT)
        from app.paquete import cierre
        q = json.JSONDecoder().raw_decode(b.decode().split("M3D_PLAN=", 1)[1])[0]
        chk(sorted(pre) == sorted("/a/" + x for x in [q["css"][0], *(q["m"][i][1] for i in cierre(q["m"], [*q["raices"], "puertas.js"])), *(q["u"][k][0] for k in [*q["ya"], *q["tras"], q["en"]])]), "«pre» no es lo que pide el taller")
    else:
        chk(sorted(x.split("?")[0] for x in pre) == sorted({x.split("?")[0] for x in [*w.rel("stylesheet"), *w.rel("modulepreload"), *(x for x in w.src if "public.js" in x or "i18n.js" in x)]}), "«pre» no es lo que pide el taller")
        chk(set(pre) >= set(w.rel("modulepreload")), "«pre» con otras direcciones: el navegador lo bajaría dos veces")
    chk('data-home href="/avion"' not in b.decode() and "M3D_SHARED" in b.decode(), "/workshop: el logotipo lleva al inicio")
    base = re.search(r"/s/\w+/", b.decode())[0]
    chk([req(base + "plane/" + x)[0] for x in ("home/en.html", "home/es.html", "index.html", "home/../index.html")] == [404] * 4 and req("/static/plane/home/en.html")[0] == 404, "un HTML se puede pedir suelto")
    s, b, h = req("/og.jpg")
    chk(b[:3] == b"\xff\xd8\xff" and h["content-type"] == "image/jpeg" and h["cache-control"] == "public, max-age=86400" and h["cross-origin-resource-policy"] == "cross-origin", "/og.jpg", h)
    chk(req("/")[2]["cross-origin-resource-policy"] == "same-origin" and req("/")[2]["x-content-type-options"] == "nosniff", "cabeceras de seguridad")
    s, b, h = req("/sitemap.xml")
    chk(re.findall(r"<loc>(.*?)</loc>", b.decode()) == [N + "/", N + "/es", N + "/workshop", N + "/help", N + "/es/ayuda"] and "xml" in h["content-type"], "sitemap")
    t = req("/robots.txt")[1].decode()
    chk("Disallow: /api/\nDisallow: /p/\n" in t and f"Sitemap: {N}/sitemap.xml" in t, "robots", t)

    print("peso (con gzip)", flush=True)
    size = lambda p: int(req(p, accept_encoding="gzip")[2]["content-length"]) / 1024
    fonts = [base + "plane/home/" + f for f in ("fira-heavy.woff2", "fira-medium.woff2")]
    bins = {f[:-4]: size(f"{base}plane/home/avion/{f}") for f in sorted(os.listdir(HOME + "/avion"))}
    s, _, h = req(f"{base}plane/home/avion/biplane.bin", accept_encoding="gzip")
    chk(s == 200 and h.get("content-encoding") == "gzip" and h["content-type"] == "application/octet-stream" and "immutable" in h["cache-control"], ".bin comprimido", h)
    first = max(size("/"), size("/es")) + sum(map(size, fonts))
    pics = sum(size(f"{base}plane/home/i/{f}") for f in os.listdir(HOME + "/i") if not f.startswith("ayuda-"))      # (las de la ayuda van en su página)
    print(f"  primer dibujo {first:.0f} KB · con el avión de entrada {first + bins['biplane']:.0f} KB (el mayor sería {first + max(bins.values()):.0f}) · imágenes {pics:.0f} KB · aviones de {min(bins.values()):.0f} a {max(bins.values()):.0f} KB")
    chk(first <= 70 and first + bins["biplane"] <= 120 and max(bins.values()) <= 40 and pics <= 110, "se pasa de peso")

    print("datos", flush=True)
    types = {t["id"]: t for t in json.load(open(PLANE + "/data/types.json", encoding="utf-8"))["types"]}
    wood = set(json.load(open(PLANE + "/data/balsa.json", encoding="utf-8"))["types_ok"])
    facts = node("""import fs from 'fs'; import z from 'zlib'; const R = JSON.parse(fs.readFileSync(0)), ix = JSON.parse(fs.readFileSync(R + '/index.json')).results, F = {}, raw = (f) => z.brotliDecompressSync(fs.readFileSync(R + '/r/' + f));
for (const v of Object.values(ix)) { const [t, ...r] = v.what.split(' '), w = r.join(' '), o = F[t] ??= {};
  if (w === '/build') { const b = raw(v.f); o.k3 = JSON.parse(b.subarray(4, 4 + b.readUInt32LE(0))).j.pieces.length; }
  else if (w === '/foam') { const j = JSON.parse(raw(v.f)); (o.b ??= [])[j.foam.page === 'Letter' ? 0 : 1] = j.sheets.length; }
  else if (/^\\/foam\\/pdf (Letter|A4) en$/.test(w)) (o.q ??= [])[w.includes('Letter') ? 0 : 1] = +/\\/Count (\\d+)/.exec(raw(v.f).toString('latin1'))[1]; }
console.log(JSON.stringify(F));""", ROOT + "/deploy/ready")
    for lang, d in SITE.items():
        L = d.data("data")["P"]
        chk([p["id"] for p in L] and {p["id"] for p in L} == set(types) == set(bins) and len(L) == 38, f"{lang}: los 36")
        for p in L:
            y, f = types[p["id"]], facts[p["id"]]
            chk(p["z"] == [y["span"]["min"], y["span"]["def"], y["span"]["max"]], f"{lang} {p['id']}: medidas", p["z"])
            chk((p["k3"], p["b"], p["q"]) == (f["k3"], f["b"], f["q"]), f"{lang} {p['id']}: piezas, planchas y hojas", f"{(p['k3'], p['b'], p['q'])} ≠ {f}")
            chk(bool(p["k"]) == (p["id"] in wood), f"{lang} {p['id']}: balsa")
    out = [ln.strip() for ln in open(ROOT + "/.dockerignore") if ln.strip()]
    chk("!app/static/plane/**" in out and not [f for _, _, fs in os.walk(HOME) for f in fs if f.startswith(".") or f.endswith((".md", ".map", ".bak", ".orig", "~"))], "algo del inicio no entraría en la imagen (.dockerignore)")
    stop(P)

    print("comunidad apagada y sin contador", flush=True)
    P = serve(MECH3D_SHARED="0", MECH3D_STATS="0")
    rows([("/community", 302, "/"), ("/my-planes", 302, "/workshop"), (f"/p/{A}", 302, "/"), ("/", 200, None)])
    cfg = Doc(req("/")[1].decode()).data("cfg")
    chk(cfg["shared"] is False and cfg["count"] is False and not [x for x in cfg["pre"] if "shared" in x], "cfg apagado", str(cfg)[:120])
    chk("Traceback" not in open(TMP + "/log.txt").read(), "errores en el registro", TMP + "/log.txt")
finally:
    if P and P.poll() is None:
        stop(P)
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
