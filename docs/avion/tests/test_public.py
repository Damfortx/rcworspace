"""Prueba de la versión pública (app/public.py) dentro de su imagen Docker, con los límites de CPU y memoria de verdad.

    deploy/test.sh                                   construye la imagen y pasa todas las piezas rápidas con 2 CPU / 2 GB
    python3 docs/avion/tests/test_public.py [--cpus 1] [--memory 1g] [--image mech3d-public] [--url http://…] [--port 8141] [pieza…]

Piezas: image closed limits slow airfoil queue cancel patience stress   (rápidas, cada una ~1 min o menos con el equipo libre)
        page       la página en Chrome sin ventana (--shots CARPETA para guardar fotos)
        times      tiempos de un entrenador, un biplano y un reactor en todos los cálculos
        same_zip   el ZIP rápido (con lo ya construido) es idéntico al hecho desde cero
        memory[=N] N construcciones distintas (60) y la memoria al principio, cada 10 y al final
Arranca y borra su propio contenedor. Con --url prueba un servidor que ya esté en marcha (sin mirar la imagen ni la memoria)."""
import getpass
import gzip
import http.client
import io
import json
import os
import re
import socket
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
A = sys.argv[1:]


def opt(k, d):
    if k in A:
        i = A.index(k)
        v = A[i + 1]
        del A[i:i + 2]
        return v
    return d


CPUS, MEM, IMG, PORT, URL = opt("--cpus", "2"), opt("--memory", "2g"), opt("--image", "mech3d-public"), opt("--port", "8141"), opt("--url", "")
SHOTS = opt("--shots", "")
NAME = f"mech3d-pubtest-{PORT}"
OWN = not URL
URL = URL or f"http://127.0.0.1:{PORT}"
HOST = urllib.parse.urlsplit(URL).netloc
ok = bad = 0
N = [0]


def chk(c, msg, extra=""):
    global ok, bad
    extra = "" if extra in ([], [[]]) else extra
    if c:
        ok += 1
    else:
        bad += 1
    print(("  ✓ " if c else "  ✗ ") + msg + (f"  [{extra}]" if extra != "" else ""), flush=True)


def rq(path, body=None, ip=None, method=None, headers=None, timeout=300):
    """(estado, cabeceras, cuerpo, segundos). Cada llamada sin `ip` es un visitante nuevo."""
    N[0] += 1
    ip = ip or f"10.{N[0] >> 16 & 255}.{N[0] >> 8 & 255}.{N[0] & 255}"
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    h = {"Accept-Encoding": "gzip", "X-Real-IP": ip, **({"Content-Type": "application/json"} if data is not None else {}), **(headers or {})}
    r = urllib.request.Request(URL + path, data, h, method=method)
    t = time.monotonic()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as x:
            b, st, hd = x.read(), x.status, x.headers
    except urllib.error.HTTPError as e:
        b, st, hd = e.read(), e.code, e.headers
    except (OSError, http.client.HTTPException) as e:
        return 0, {}, str(e).encode(), time.monotonic() - t
    if hd.get("Content-Encoding") == "gzip":
        b = gzip.decompress(b)
    return st, hd, b, time.monotonic() - t


def dbg():
    return json.loads(rq("/debugz")[2])


def detail(b):
    try:
        return json.loads(b).get("detail")
    except ValueError:
        return b[:80]


def design(name="trainer", which="def"):
    return json.load(open(os.path.join(HERE, "designs", name + ".json")))["designs"][which]


def small(span=300.0):
    """Lo más barato de construir: sólo un ala pequeña maciza."""
    return {"name": "mini", "wing": {"airfoil": "clarky-il", "span": span, "root_chord": 80, "tip_chord": 80, "sweep": 0, "structure": {"mode": "solid"}, "spars": [],
            "ailerons": {"on": False}}, "htail": {"on": False}, "vtail": {"on": False}, "fuselage": {"on": False}}


def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k).stdout.strip()


def cg(f):
    return sh("docker", "exec", NAME, "cat", "/sys/fs/cgroup/" + f)


def anon():
    return int(re.search(r"^anon (\d+)", cg("memory.stat"), re.M)[1]) >> 20


CID = [""]


def up(extra=()):
    if sh("docker", "ps", "-q", "--filter", f"name=^{NAME}$"):
        sys.exit(f"Ya hay una prueba en marcha en el puerto {PORT} ({NAME}). Usa --port, o bórrala: docker rm -f {NAME}")
    subprocess.run(["docker", "rm", "-f", NAME], capture_output=True)
    t = time.monotonic()
    r = subprocess.run(["docker", "run", "-d", "--name", NAME, "--cpus", CPUS, "--memory", MEM, "--memory-swap", MEM, "--read-only", "--tmpfs", "/tmp:size=600m,mode=1777",
                        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "-e", "MECH3D_TRUST_PROXY=1", "-e", "MECH3D_DEBUG=1", *extra,
                        "-p", f"127.0.0.1:{PORT}:8080", IMG], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    CID[0] = r.stdout.strip()
    while time.monotonic() - t < 90:
        if rq("/healthz?deep=1", timeout=3)[0] == 200:
            return time.monotonic() - t
        time.sleep(0.2)
    sys.exit("no arrancó:\n" + sh("docker", "logs", NAME))


def alive(msg="sigue vivo y contesta"):
    t = time.monotonic()
    s = 0
    while time.monotonic() - t < 20 and s != 200:
        s = rq("/healthz?deep=1")[0]
        time.sleep(0.2 if s != 200 else 0)
    r = rq("/api/plane/stats", design())
    chk(s == 200 and r[0] == 200, msg, f"{r[3]:.1f} s")


# -------------------------------------------------------------------------------------------------- qué hay dentro de la imagen
def image():
    p = subprocess.Popen(["docker", "export", NAME], stdout=subprocess.PIPE)
    names, texts, total = [], {}, 0
    with tarfile.open(fileobj=p.stdout, mode="r|") as t:
        for m in t:
            total += m.size
            if m.name.startswith(("srv/", "tmp/", "home/", "root/")) and m.isfile():
                names.append(m.name)
                if m.name.startswith("srv/") and not m.name.endswith(".br"):       # (.br: resultados ya hechos, comprimidos; los mira test_ready.py)
                    texts[m.name] = t.extractfile(m).read()
    p.wait()
    src = sorted(n[4:] for n in names if n.startswith("srv/") and not n.endswith(".pyc"))
    print(f"  {total / 1e6:.0f} MB en disco, {int(sh('docker', 'image', 'inspect', IMG, '--format', '{{.Size}}')) / 1e6:.0f} MB según Docker; {len(src)} archivos propios:")
    dirs = {}
    for n in src:
        dirs.setdefault(os.path.dirname(n), []).append(os.path.basename(n))
    for d, f in sorted(dirs.items()):
        print(f"    {d}/ ({len(f)}): " + (" ".join(f) if len(f) < 45 else " ".join(f[:10]) + " …"))
    allowed = re.compile(r"app/(__init__|lang|browser|browser_cad|community|shared|stats|stats_page|public|public_worker|(aircraft|radio|trace|wing|picasim|balsa|foam_laser)_api)\.py|app/static/modes\.css|app/static/plane/([\w-]+/)*[\w.-]+\.(js|css|json|html|svg|png|webp|woff2)"
                         r"|data/airfoils/([\w.-]+\.dat|_list\.json)|deploy/(Dockerfile|requirements\.txt|slim\.py|check\.py|client\.js|start\.sh|precompute\.py|ready/index\.json|ready/r/[0-9a-f]{16}\.(json|m3d)\.br)|mech3d/(__init__|gears|parts|tuning|export|aircraft\w*|foam\w*|radio\w*|picasim\w*|i18n\w*|balsa\w*)\.py"
                         r"|vendor/three/.*")
    odd = [n for n in src if not allowed.fullmatch(n)]
    chk(not odd, "sólo archivos de la sección de aviones", odd[:5])
    chk(not [n for n in names if re.search(r"(^|/)\.env|ipad_key|projects/|/docs/|\.git/|assistant\.py|maker|tattoo", n)], "ni .env, ni claves, ni projects/, ni docs/, ni otras secciones")
    me, home = getpass.getuser(), os.path.expanduser("~")
    marks = [home, "/home/" + me, "@gmail", "@hotmail", "@outlook", socket.gethostname()] + ([me] if len(me) > 3 else [])
    hits = {(n, k) for n, b in texts.items() if not n.startswith("srv/vendor") for k in marks if len(k) > 3 and k.encode() in b}
    chk(not hits, "ni el usuario, ni el nombre, ni rutas de este PC", sorted(hits)[:4])
    secret = re.compile(rb"sk-[A-Za-z0-9]{16,}|(?:api[_-]?key|secret|passw(?:or)?d|token)\s*[=:]\s*['\"][A-Za-z0-9_\-]{12,}|-----BEGIN [A-Z ]*PRIVATE", re.I)
    chk(not [n for n, b in texts.items() if not n.startswith("srv/vendor") and secret.search(b)], "ni nada con pinta de clave")
    mail = {m.decode() for n, b in texts.items() if not n.startswith("srv/vendor") for m in re.findall(rb"[\w.+-]{2,}@[\w-]+\.[a-z]{2,}\b", b)}
    chk(not mail, "ni direcciones de correo", sorted(mail)[:4])
    cfg = sh("docker", "image", "inspect", IMG) + sh("docker", "history", "--no-trunc", IMG)
    chk(home not in cfg and me not in cfg, "tampoco en la configuración ni en el historial de la imagen")
    chk(sh("docker", "exec", NAME, "id", "-u") == "10001", "corre sin privilegios")
    env = sh("docker", "exec", NAME, "env")
    chk(not re.search(r"KEY|SECRET|TOKEN|PASS", env.replace("GPG_KEY", "")), "sin claves en el entorno")
    # rutas de aviones que el servidor local tenga y aquí falten (otro equipo añadió algo)
    used = set(re.findall(r"from app\.(\w+_api) import", open(os.path.join(ROOT, "app", "server.py"), encoding="utf-8").read())) - {"maker_api", "tattoo_api"}
    have = open(os.path.join(ROOT, "app", "public_worker.py"), encoding="utf-8").read()
    chk(all(m in have for m in used), "todos los routers de aviones del servidor local están aquí", sorted(m for m in used if m not in have))
    pub = open(os.path.join(ROOT, "app", "public.py"), encoding="utf-8").read()
    miss = []
    for m in used:
        t = open(os.path.join(ROOT, "app", m + ".py"), encoding="utf-8").read()
        pre = re.search(r'prefix="/api/plane([^"]*)"', t)[1]
        miss += [pre + p for p in re.findall(r'@router\.\w+\("([^"{]+)"', t) if f'P + "{pre + p}"' not in pub]
    docs = set()
    for m in used:
        t = open(os.path.join(ROOT, "app", m + ".py"), encoding="utf-8").read()
        pre = re.search(r'prefix="/api/plane([^"]*)"', t)[1]
        docs |= {pre + a for a, b in re.findall(r'@router\.\w+\("([^"]+)"\)\ndef \w+\((.*)\)', t) if "doc_lang" in b}
    have = set(re.findall(r'"([^"]+)"', re.search(r"^DOCS = .*?\((.*?)\)\}", pub, re.M)[1]))
    chk(docs == have, "las descargas que cambian con el idioma son las que app/public.py distingue", sorted(docs ^ have))
    chk(set(miss) <= {"/picasim/install", "/picasim/open"}, "todas sus rutas están permitidas (menos instalar y abrir PicaSim)", miss)


# -------------------------------------------------------------------------------------------------- nada más es alcanzable
def closed():
    s, h, b, _ = rq("/")
    chk(s == 200 and b'id="cfg"' in b and "'unsafe-inline'" not in h["Content-Security-Policy"].split("style-src")[0], "/ es la página de inicio (lo demás de ella: test_home.py)")
    s, h, b, _ = rq("/workshop")
    t = b.decode()
    chk(s == 200 and "text/html" in h["Content-Type"], "/workshop abre el taller")
    chk(not re.search(r'href="/(crear|tattoo)"|class="modes"|/static/', t), "sin pestañas ni enlaces a otras secciones")
    for k in ("Content-Security-Policy", "X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy", "X-Frame-Options"):
        chk(bool(h[k]), "cabecera " + k)
    chk("unsafe-eval" not in h["Content-Security-Policy"] and "'unsafe-inline'" not in h["Content-Security-Policy"].split("style-src")[0], "la CSP no permite scripts sueltos")
    chk(h["Cache-Control"] == "no-cache" and rq("/workshop", headers={"If-None-Match": h["ETag"]})[0] == 304, "index.html se revalida siempre (304 si no cambió)")
    base = re.search(r"/s/\w+/", t)[0]
    urls = sorted(set(re.findall(r'(?:href|src)="(/s/[^"]+)"', t)) | set(re.findall(r'"(/a/\w{12}\.[\w.-]+)"', t)))      # (/a/: el paquete, app/paquete.py)
    size = 0
    miss = []
    for u in urls:
        s, h2, b2, _ = rq(u)
        size += len(gzip.compress(b2, 9))
        if s != 200 or "immutable" not in h2["Cache-Control"]:
            miss.append((u, s))
    chk(not miss, f"los {len(urls)} archivos de la página existen y se guardan para siempre (~{size // 1024} KB comprimidos)", miss[:3])
    js = [u for u in urls if u.split("?")[0].endswith(".js") and u.startswith("/s/")]
    refs = set()
    for u in js:
        src = rq(u)[2].decode()
        for r in re.findall(r"""(?:from|import)\s*\(?\s*['"](\.{1,2}/[^'"]+)['"]""", src):
            refs.add(urllib.parse.urljoin(u, r))
    miss = [r for r in refs if rq(r)[0] != 200]
    chk(not miss, f"y los {len(refs)} módulos que se importan entre sí también", miss[:3])
    s, h2, _, _ = rq("/s/000000000000/plane/plane.js")
    chk(s == 410 and "no-store" in h2["Cache-Control"], "un archivo de otra versión: 410, nunca mezclado")
    r = rq("/avion?lang=es", headers={})
    chk(r[0] == 200 and b"M3D_COMMUNITY" in r[2], "/avion lleva al taller")
    no = ["/crear", "/tattoo", "/docs", "/openapi.json", "/redoc", "/api/health", "/api/catalog", "/api/projects", "/api/projects/x", "/api/assistant/status", "/api/crear/status",
          "/api/tattoo/status", "/api/design/box", "/static/index.html", "/static/app.js", "/static/plane/plane.js", "/static/tattoo/index.html", "/.env", "/data/ipad_key.txt",
          base + "index.html", base + "plane/index.html", base + "../../.env", base + "..%2f..%2f..%2f.env", base + "plane/%2e%2e/%2e%2e/public.py", base + "app.js", "/app/public.py",
          "/api/plane/picasim/open", "/api/plane/picasim/install", "/api/plane/airfoil/..%2f..%2f_list", "/api/plane/airfoil/_list", "/api/plane//stats", "/api/plane/stats/"]
    got = [(p, s) for p in no if (s := rq(p)[0]) not in (404, 410)]
    chk(not got, f"{len(no)} direcciones de otras secciones o rebuscadas: 404", got)
    got = [(p, s) for p in ("/api/mesh", "/api/export", "/api/collisions", "/api/assistant", "/api/crear/chat", "/api/projects/x", "/api/plane/picasim/install", "/api/plane/picasim/open")
           if (s := rq(p, {"design": design(), "kind": "print3d"})[0]) not in (404, 405)]
    chk(not got, "POST a otras secciones, instalar y abrir PicaSim: no existen", got)
    r = rq("/api/plane/picasim/check", {"design": design(), "kind": "print3d"})
    j = json.loads(r[2])
    chk(r[0] == 200 and j["local"] is False and not j["dir"], "PicaSim: la página sabe que sólo puede ofrecer el ZIP")
    chk(rq("/api/plane/stats", design(), headers={"Sec-Fetch-Site": "cross-site"})[0] == 403, "otra web no puede usar el servidor desde el navegador de la gente")
    chk(rq("/api/plane/stats", design(), headers={"Content-Type": "text/plain"})[0] == 415, "sólo JSON")


# -------------------------------------------------------------------------------------------------- cuerpos absurdos
def limits():
    d = design()
    P = "/api/plane/stats"
    deep = b'{"a":' + b"[" * 3000 + b"]" * 3000 + b"}"
    cases = [("cuerpo de 5 MB", b'{"name":"' + b"x" * 5_000_000 + b'"}', (413, 0)), ("texto de 100 KB", dict(d, name="x" * 100_000), 413), ("lista de 50 000", dict(d, cuts={"wing": list(range(30_000))}), 413),
             ("NaN", b'{"wing":{"span":NaN}}', 400), ("Infinity", b'{"wing":{"span":Infinity}}', 400), ("1e999", b'{"wing":{"span":1e999}}', 400), ("1e300", {"wing": {"span": 1e300}}, 400),
             ("entero de 5000 cifras", b'{"wing":{"span":' + b"9" * 5000 + b"}}", 400), ("3000 niveles", deep, (400, 413)), ("no es JSON", b"{{{", 400), ("una lista", b"[1,2]", 400),
             ("vacío", b"", 400), ("bytes sueltos", b"\xff\xfe\x00", 400), ("20 000 claves", {str(i): i for i in range(20_000)}, 413)]
    for n, b, want in cases:
        s, _, out, t = rq(P, b)
        chk(s in (want if isinstance(want, tuple) else (want,)) and t < 5, f"{n}: {s}", detail(out))
    s, _, out, _ = rq(P, b"{{{", headers={"X-Lang": "es"})
    chk("No se pudo" in str(detail(out)), "los avisos también salen en español si se pide", detail(out))
    # números fuera de rango pero «posibles»: se acotan, no revientan
    wild = [dict(d, wing=dict(d["wing"], span=v, root_chord=v)) for v in (-5000, 0, 1e-9, 9_999_999)] + [{}, {"wing": 5}, {"wing": []}, {"type": "flying_wing"}, {"type": "x" * 50}, {"wing": {"airfoil": 7}},
            {"cuts": {"wing": ["a", None, {}]}}, {"print": {"bed": [0, 0, 0]}}, {"radio": {"servos": [1, 2]}}, {"foam": "x"}, dict(d, foam={"sheet": [1e-6, 1e-6]}),
            {"balsa": "x"}, dict(d, balsa={"bed": [1e-6, "x"], "machine": "own", "table": [], "coupon": {"balsa1": 5}, "kerf": 7, "real": {"balsa1": None}, "page": 3})]
    out = [(p, i, r[0], detail(r[2])) for i, w in enumerate(wild) for p in ("/stats", "/foam", "/radio/check", "/balsa") for r in [rq("/api/plane" + p, w)] if r[0] not in (200, 400, 422)]
    chk(all(o[2] == 500 and o[3] for o in out), f"{len(wild) * 3} diseños disparatados: respuesta con sentido en todos", f"{len(out)} con error 500 y mensaje: {out[:2]}")
    raw = json.dumps(d).encode()
    c = http.client.HTTPConnection(HOST, timeout=30)
    c.putrequest("POST", P)
    c.putheader("Content-Type", "application/json")
    c.putheader("Transfer-Encoding", "chunked")
    c.putheader("X-Real-IP", "10.9.9.9")
    c.endheaders()
    sent = 0
    try:
        for _ in range(200):
            c.send(b"10000\r\n" + b" " * 65536 + b"\r\n")
            sent += 65536
    except OSError:
        pass
    try:
        st = c.getresponse().status
    except (OSError, http.client.HTTPException):
        st = 0
    chk(st in (413, 0) and sent < 6_000_000, "cuerpo sin fin a trozos: cortado", f"{st}, {sent >> 10} KB enviados de 12 800")
    s = [rq(P, raw, ip="10.8.8.8")[0] for _ in range(1)]
    codes = []
    ts = [threading.Thread(target=lambda: codes.extend(rq("/api/plane/airfoils", ip="10.8.8.8")[0] for _ in range(60))) for _ in range(5)]
    [x.start() for x in ts]
    [x.join() for x in ts]
    chk(codes.count(429) > 100 and rq(P, raw)[0] == 200, "300 peticiones seguidas de un visitante: frenado, los demás siguen", f"{codes.count(200)} sí, {codes.count(429)} «espera»")
    alive()


# -------------------------------------------------------------------------------------------------- clientes lentos
def slow():
    h, p = HOST.split(":")
    t0 = time.monotonic()
    cs = []
    for i in range(150):
        s = socket.create_connection((h, int(p)), timeout=60)
        s.sendall(b"POST /api/plane/stats HTTP/1.1\r\nHost: x\r\n" + (b"X-A: 1\r\n" if i < 75 else b"Content-Type: application/json\r\nContent-Length: 90000\r\n\r\n{"))
        cs.append(s)
    r = rq("/api/plane/stats", design())
    chk(r[0] == 200 and r[3] < 6, "150 conexiones a medias: los demás no lo notan", f"{r[3]:.1f} s")
    # respuesta grande que nadie lee
    s2 = socket.socket()
    s2.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    s2.connect((h, int(p)))
    js = re.search(rb'/s/\w+/three/build/three.module.js|/s/\w+/plane/plane.js|/a/\w{12}\.plane\.js', rq("/workshop")[2])[0]
    s2.sendall(b"".join(b"GET " + js + b" HTTP/1.1\r\nHost: x\r\n\r\n" for _ in range(20)))
    end = {}
    for i, s in enumerate(cs):
        try:
            while s.recv(4096):
                pass
        except OSError:
            pass
        end[i] = time.monotonic() - t0
    a, b = max(end[i] for i in range(75)), max(end[i] for i in range(75, 150))
    chk(a < 40 and b < 45, "quien no termina de enviar queda fuera", f"cabeceras {a:.0f} s, cuerpo {b:.0f} s")
    time.sleep(max(0, 40 - (time.monotonic() - t0)))
    s2.settimeout(20)
    got, over = 0, False
    try:
        while True:
            x = s2.recv(65536)
            if not x:
                over = True
                break
            got += len(x)
    except TimeoutError:
        pass
    except OSError:
        over = True
    chk(over, "quien no lee su respuesta también", f"{got >> 10} KB")
    alive()


# -------------------------------------------------------------------------------------------------- perfiles
def airfoil():
    for a in ("clarky-il", "naca:4415", "mh60-il"):
        r = rq("/api/plane/airfoil/" + urllib.parse.quote(a))
        chk(r[0] == 200 and len(json.loads(r[2])["pts"]) > 100, f"perfil incluido {a}", f"{r[3]:.1f} s")
    ids = ["no-existe-il", "naca:99999", "naca:abcd", "..", "%2e%2e%2f_list", "a" * 60, "x.dat", "clarky-il%00", "http:%2f%2f169.254.169.254", "a%0d%0aHost:%20x", "%C3%B1", "clarky-il%2f..%2fclarky-il"]
    t = time.monotonic()
    st = [rq("/api/plane/airfoil/" + a) for a in ids]
    chk(all(s[0] in (400, 404) for s in st) and time.monotonic() - t < 15, f"{len(ids)} nombres malos: 404 sin salir a la red", f"{[s[0] for s in st]} {time.monotonic() - t:.1f} s")
    r = rq("/api/plane/foam", dict(design(), wing=dict(design()["wing"], airfoil="no-existe-il")))
    chk(r[0] == 400, "un diseño con un perfil inventado: aviso", detail(r[2]))
    items = json.loads(rq("/api/plane/airfoils")[2])
    ids = [i["id"] for i in items["items"] if not i["id"].startswith("naca:")]
    chk(len(ids) > 1500 and not items["offline"], f"lista completa incluida ({len(ids)} perfiles)")
    if OWN:
        have = set(sh("docker", "exec", NAME, "ls", "/tmp/mech3d-public/airfoils").split())
        new = [i for i in ids if i + ".dat" not in have][100:900:200]
        rs = [rq("/api/plane/airfoil/" + i) for i in new]
        good = [i for i, r in zip(new, rs) if r[0] == 200]
        chk(len(good) >= len(new) - 1, f"{len(good)} de {len(new)} descargados de airfoiltools.com al pedirlos", " ".join(f"{i} {r[0]} {r[3]:.1f} s" for i, r in zip(new, rs)))
        if good:
            r = rq("/api/plane/airfoil/" + good[0], ip="10.7.7.7")
            chk(r[0] == 200 and r[3] < 1, "la segunda vez, de la caché", f"{r[3]:.2f} s")


# -------------------------------------------------------------------------------------------------- cola y cancelar
def many(ds, path="/api/plane/build", ips=None):
    out = [None] * len(ds)

    def one(i):
        out[i] = rq(path, ds[i], ip=ips[i] if ips else None, headers={"X-Job": f"prueba-{N[0]}-{i:03d}"[:40]})
    ts = [threading.Thread(target=one, args=(i,)) for i in range(len(ds))]
    [t.start() for t in ts]
    return ts, out


def queue():
    t0 = time.monotonic()
    out, ths = [None] * 5, []

    def one(i):
        out[i] = rq("/api/plane/build", small(300 + i), headers={"X-Job": f"cola-prueba-{i}"})
    for i in range(5):
        ths.append(threading.Thread(target=one, args=(i,)))
        ths[-1].start()
        time.sleep(0.15)
    q = [json.loads(rq(f"/api/plane/queue?job=cola-prueba-{i}")[2]) for i in range(5)]
    pos = [x.get("position") for x in q if x["state"] == "waiting"]
    chk(q[0]["state"] == "running" and pos == list(range(1, len(pos) + 1)) and pos, "«You are number 2 in line»: cada uno sabe su sitio", [x.get("position", x["state"]) for x in q])
    r = rq("/api/plane/foam", design("glider"))
    chk(r[0] == 200, "mientras tanto los planos no esperan a la cola 3D", f"{r[3]:.1f} s")
    r = rq("/healthz?deep=1")
    chk(r[3] < 2, "y la página responde", f"{r[3] * 1000:.0f} ms")
    [t.join() for t in ths]
    chk(all(o[0] == 200 for o in out), "las 5 salen bien", f"{time.monotonic() - t0:.0f} s en total")
    r = rq("/api/plane/build", small(300))
    chk(r[0] == 200 and r[3] < 1, "repetir una ya hecha es inmediato", f"{r[3] * 1000:.0f} ms")
    b0 = dbg()["births"]
    ths, out = many([small(333)] * 4)
    [t.join() for t in ths]
    chk(all(o[0] == 200 for o in out) and dbg()["births"] - b0 == 1, "4 personas piden lo mismo a la vez: se calcula una vez")
    ths, out = many([small(400 + i) for i in range(5)], ips=["10.6.6.6"] * 5)
    [t.join() for t in ths]
    st = sorted(o[0] for o in out)
    chk(st == [200, 200, 200, 429, 429], "un solo visitante no acapara la cola (3 a la vez)", st)


def patience():
    """Un avión que tarda más que lo que un intermediario aguanta sin datos: el servidor dice «vuelve a preguntar» y no se pierde nada."""
    if not OWN:
        return
    subprocess.run(["docker", "rm", "-f", CID[0]], capture_output=True)
    up(["-e", "MECH3D_REQ_S=2"])
    b0, got = dbg()["births"], {}

    def go(i):
        d = small(900) if i == 0 else small(901)
        if i == 0:
            d["wing"]["structure"] = {"mode": "shell"}
            d["cuts"] = {"wing": [90, 180, 270, 360]}
        st = []
        while not st or st[-1] == 503 and len(st) < 80:
            r = rq("/api/plane/build", d, ip=f"10.2.0.{i}")
            st.append(r[0])
        got[i] = st
    ts = [threading.Thread(target=go, args=(i,)) for i in range(2)]
    for t in ts:
        t.start()
        time.sleep(0.3)
    [t.join() for t in ts]
    chk(got[0][-1] == 200 and got[1][-1] == 200 and len(got[1]) > 1, "construir y esperar en la cola sobreviven a varias peticiones", f"{len(got[0])} y {len(got[1])} peticiones")
    chk(dbg()["births"] - b0 == 2, "y cada avión se calculó una sola vez", dbg()["births"] - b0)
    subprocess.run(["docker", "rm", "-f", CID[0]], capture_output=True)
    up()


def cancel():
    big = design("biplane")
    d0 = dbg()

    def start(token, body=big):
        c = http.client.HTTPConnection(HOST, timeout=200)
        c.request("POST", "/api/plane/build", json.dumps(body), {"Content-Type": "application/json", "X-Real-IP": f"10.5.0.{N[0] % 250}", "X-Job": token})
        N[0] += 1
        return c
    c = start("cancela-cerrando")
    time.sleep(3)
    d1 = dbg()
    n1 = int(sh("docker", "exec", NAME, "sh", "-c", "ls -d /proc/[0-9]* | wc -l")) if OWN else 0
    c.close()
    t = time.monotonic()
    while dbg()["cad_run"] and time.monotonic() - t < 10:
        time.sleep(0.1)
    dt = time.monotonic() - t
    time.sleep(0.5)
    n2 = int(sh("docker", "exec", NAME, "sh", "-c", "ls -d /proc/[0-9]* | wc -l")) if OWN else -1
    chk(d1["cad_run"] >= 1 and dt < 2 and n2 < n1, "cerrar la página para la construcción de verdad", f"{dt:.1f} s, procesos {n1} → {n2}")
    c = start("cancela-boton")
    time.sleep(2)
    t = time.monotonic()
    rq("/api/plane/cancel?job=cancela-boton", b"")
    try:
        c.getresponse().read()
    except (OSError, http.client.HTTPException):
        pass
    chk(time.monotonic() - t < 2 and not dbg()["cad_run"], "el botón Cancelar también", f"{time.monotonic() - t:.1f} s")
    cs = [start(f"cancela-cola-{i}", dict(big, name=str(i), wing=dict(big["wing"], span=900 + i))) for i in range(8)]
    time.sleep(1.5)
    d2 = dbg()
    [c.close() for c in cs]
    time.sleep(2.5)
    d3 = dbg()
    chk(d2["cad_wait"] >= 5 and not d3["cad_wait"] and not d3["cad_run"] and not d3["tokens"] and not d3["jobs"], "8 en cola que se van: no queda nada", f"{d2['cad_wait']} → {d3['cad_wait']}")
    left = 0
    for k in range(12):                                         # otra vez, con todos los tiempos posibles: ningún sitio puede quedar ocupado
        cs = [start(f"cancela-rafaga-{k}-{i}", dict(big, name=f"{k} {i}", wing=dict(big["wing"], span=950 + k * 8 + i))) for i in range(5)]
        time.sleep(0.02 + 0.03 * k)
        [c.close() for c in cs]
    time.sleep(2.5)
    d4 = dbg()
    left = d4["cad_run"] + d4["cad_wait"] + d4["jobs"] + d4["tokens"] + d4["workers"] - d4["idle"]
    chk(not left, "60 más que llegan y se van en milésimas: tampoco", {k: d4[k] for k in ("cad_run", "cad_wait", "jobs", "tokens", "workers", "idle")})
    r = rq("/api/plane/build", small(512))
    chk(r[0] == 200, "y lo siguiente se construye", f"{r[3]:.1f} s")
    _ = d0
    if OWN:                                                     # si muere el proceso que carga la geometría, se levanta otro solo
        sh("docker", "exec", NAME, "sh", "-c", "for p in /proc/[0-9]*; do if tr '\\0' ' ' < $p/cmdline 2>/dev/null | grep -q public_worker && grep -q '^PPid:.1$' $p/status; then kill -9 ${p#/proc/}; break; fi; done")
        time.sleep(1)
        s0 = rq("/healthz?deep=1")[0]
        t = time.monotonic()
        while rq("/healthz?deep=1")[0] != 200 and time.monotonic() - t < 40:
            time.sleep(0.2)
        r = rq("/api/plane/build", small(513))
        z = sh("docker", "exec", NAME, "sh", "-c", "grep -l '^State:.Z' /proc/[0-9]*/status 2>/dev/null | wc -l")
        chk(s0 == 503 and r[0] == 200 and z == "0", "si se cae el proceso de cálculo entero, vuelve solo", f"{time.monotonic() - t:.0f} s, {z} zombis")


# -------------------------------------------------------------------------------------------------- aguante
def stress():
    d = design()
    # 40 construcciones a la vez de 40 visitantes: unas entran, el resto recibe un «lleno» claro y rápido
    cs, codes = [], []
    lock = threading.Lock()

    def one(i):
        r = rq("/api/plane/build", small(200 + i), headers={"X-Job": f"muchos-{i:04d}"}, timeout=200)
        with lock:
            codes.append((r[0], r[3]))
    for i in range(40):
        cs.append(threading.Thread(target=one, args=(i,)))
        cs[-1].start()
    time.sleep(2)
    r = rq("/")
    chk(r[0] == 200 and r[3] < 3, "40 construcciones a la vez: la página sigue abriendo", f"{r[3] * 1000:.0f} ms")
    [c.join() for c in cs]
    full = [t for s, t in codes if s == 503]
    chk({s for s, _ in codes} <= {200, 503} and full, "unas se hacen y al resto se le dice que está lleno", f"{sum(s == 200 for s, _ in codes)} hechas, {len(full)} «lleno», la más larga {max(t for _, t in codes):.0f} s")
    # diseños distintos sin fin en lo rápido
    t, n, m0 = time.monotonic(), 0, anon() if OWN else 0
    st = {}
    while time.monotonic() - t < 25:
        r = rq("/api/plane/foam" if n % 3 else "/api/plane/stats", dict(d, wing=dict(d["wing"], span=800 + n * 0.37)))
        st[r[0]] = st.get(r[0], 0) + 1
        n += 1
    chk(set(st) == {200}, f"{n} diseños distintos seguidos", f"{st}; memoria {m0} → {anon() if OWN else 0} MB; {dbg()}")
    # lo más pesado que se puede pedir sin salirse de los rangos
    heavy = dict(d, wing=dict(d["wing"], span=5000, root_chord=1000, tip_chord=1000, structure={"mode": "geodesic", "wall": 0.4, "rib_spacing": 10, "rib_t": 0.4},
                              spars=[{"pos": 0.2, "d": 6}, {"pos": 0.4, "d": 6}, {"pos": 0.6, "d": 6}]), cuts={"wing": [100 + 110 * i for i in range(20)], "fuselage": list(range(30, 700, 34))},
                 fuselage=dict(d["fuselage"], length=4000))
    c = http.client.HTTPConnection(HOST, timeout=290)
    c.request("POST", "/api/plane/build", json.dumps(heavy), {"Content-Type": "application/json", "X-Real-IP": "10.4.4.4", "X-Job": "pesado-pesado"})
    t = time.monotonic()
    time.sleep(1)
    r = rq("/api/plane/stats", dict(d, name="otro"))
    chk(r[0] == 200 and r[3] < 8, "con el diseño más pesado posible en marcha, lo demás funciona", f"{r[3]:.1f} s")
    x = c.getresponse()
    b = x.read()
    chk(x.status in (200, 422), f"ese diseño acaba en {time.monotonic() - t:.0f} s con respuesta clara: {x.status}", detail(b) if x.status != 200 else f"{len(b) >> 10} KB")
    for p in ("/foam", "/foam/fold", "/foam/trace", "/foam/guide", "/radio/auto"):
        r = rq("/api/plane" + p, heavy)
        chk(r[0] in (200, 400, 422), f"y {p}: {r[0]}", f"{r[3]:.0f} s {detail(r[2]) if r[0] != 200 else ''}")
    if OWN:
        ev = cg("memory.events")
        chk("oom_kill 0" in ev, "el sistema no tuvo que matar nada por memoria", ev.replace("\n", ", "))
        chk(sh("docker", "inspect", NAME, "--format", "{{.RestartCount}} {{.State.OOMKilled}}") == "0 false", "el contenedor no se cayó")
    alive()


# -------------------------------------------------------------------------------------------------- medidas
def cpu():
    return int(re.search(r"usage_usec (\d+)", cg("cpu.stat"))[1]) / 1e6 if OWN else 0


def times():
    print(f"  carga de este equipo: {os.getloadavg()[0]:.0f} (16 hilos); «cpu» = segundos de procesador gastados")
    for n in ("trainer", "biplane", "jet_edf"):
        d, ip = design(n), f"10.3.0.{len(n)}"
        for lab, p, b in (("stats", "/stats", d), ("servos", "/radio/auto", d), ("planos", "/foam", d), ("alas", "/foam/wings", d), ("doblado", "/foam/fold", d), ("trazado", "/foam/trace", dict(d, trace={})),
                          ("guía", "/foam/guide?page=A4", d), ("pdf", "/foam/pdf?page=A4", d), ("balsa", "/balsa", d), ("balsa armado", "/balsa/fold", d), ("balsa láser", "/balsa/svg", d), ("balsa plano", "/balsa/pdf?kind=plan", d), ("picasim", "/picasim/zip", {"design": d, "kind": "print3d"}), ("PIEZAS 3D", "/build", d),
                          ("ZIP STL", "/export", {"design": d, "format": "stl"})):
            c = cpu()
            r = rq("/api/plane" + p, b, ip=ip)
            chk(r[0] == 200, f"{n:8} {lab:9} {r[3]:6.1f} s  cpu {cpu() - c:6.1f} s  {len(r[2]) >> 10:6} KB", detail(r[2]) if r[0] != 200 else "")
    if OWN:
        print(f"  memoria: máx. {int(cg('memory.peak')) >> 20} MB, ahora {anon()} MB propios")


def same_zip(names="easy_pusher,fw_zagi,pylon"):
    """El ZIP hecho con los sólidos guardados es el mismo que reconstruyendo todo (el camino de la aplicación local)."""
    import zipfile
    for n in names.split(","):
        d = design(n, "min")
        a = rq("/api/plane/build", d)
        t1 = rq("/api/plane/export", {"design": d, "format": "both"})
        sh("docker", "exec", NAME, "sh", "-c", "rm -f /tmp/mech3d-public/parts/s*")
        t2 = rq("/api/plane/export", {"design": d, "format": "both"}, headers={"X-Lang": "es"})     # (otro idioma: no sale de la caché de respuestas)
        if (a[0], t1[0], t2[0]) != (200, 200, 200):
            chk(False, f"{n}: {a[0]} {t1[0]} {t2[0]}", detail(t2[2]))
            continue
        z1, z2 = (zipfile.ZipFile(io.BytesIO(x[2])) for x in (t1, t2))
        s1, s2 = ([(i.file_size, z.read(i)) for i in z.infolist() if i.filename.endswith(".stl")] for z in (z1, z2))
        eq = sum(x == y for x, y in zip(s1, s2))
        tri = [abs(x[0] - y[0]) // 50 for x, y in zip(s1, s2)]
        st = [len([i for i in z.namelist() if i.endswith(".step")]) for z in (z1, z2)]
        chk(len(s1) == len(s2) and s1 and eq == len(s1) and st[0] == st[1] == len(s1), f"{n}: {len(s1)} piezas, {eq} STL idénticos byte a byte", f"construir {a[3]:.0f} s, ZIP {t1[3]:.0f} s (antes {t2[3]:.0f} s); triángulos de diferencia {max(tri)}")


def memory(n=60):
    names = sorted(f[:-5] for f in os.listdir(os.path.join(HERE, "designs")) if f.endswith(".json"))
    print(f"  en reposo {anon()} MB propios")
    t0, c0, st, seq, top = time.monotonic(), cpu(), {}, [], []
    dbg()
    for i in range(n):
        d = design(names[i % len(names)], ("def", "min", "max")[i // len(names) % 3]) if i % 2 else dict(small(250 + i), name=f"mini {i}")
        r = rq("/api/plane/build", d, timeout=600)
        if i % 2:
            top.append((dbg()["cad_peak_mb"], round(r[3]), names[i % len(names)]))
        st[r[0]] = st.get(r[0], 0) + 1
        if r[0] != 200:
            print(f"    {names[i % len(names)]}: {r[0]} {detail(r[2])}")
        if i % 3 == 0:
            rq("/api/plane/foam/trace", d)
        if (i + 1) % 10 == 0:
            time.sleep(1)
            seq.append(anon())
            print(f"    {i + 1:3} construcciones: {seq[-1]} MB propios, máx. {int(cg('memory.peak')) >> 20} MB, {time.monotonic() - t0:.0f} s, cpu {cpu() - c0:.0f} s", flush=True)
    print("    las que más memoria piden (MB, s, avión):", sorted(top)[-6:], "· las más lentas:", sorted((b, c) for _, b, c in top)[-6:])
    chk(set(st) <= {200, 422} and st.get(200, 0) > 0.9 * n, f"{n} construcciones variadas", st)
    chk(seq[-1] < seq[0] + 150, "la memoria no crece", seq)
    chk("oom_kill 0" in cg("memory.events"), "sin muertes por memoria")
    alive()


def page():
    """La página de verdad en Chrome sin ventana (necesita docs/avion/tests/ui_cdp.py). Con --shots CARPETA guarda fotos."""
    import inspect
    sys.path.insert(0, HERE)
    from ui_cdp import Page
    kw = {"lang": None} if "lang" in inspect.signature(Page.__init__).parameters else {}
    t = time.monotonic()
    p = Page(URL + "/workshop?engine=server", 1440, 900, **kw)            # (aquí se prueba el servidor: su cola y sus avisos. El cálculo en el navegador: test_engine.py)

    def snap(n):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            p.shot(os.path.join(SHOTS, n + ".png"))
    try:
        chk(p.wait("window.plane && window.plane.ready()", 120), "la página abre y queda lista", f"{time.monotonic() - t:.1f} s, con dibujo por software y este equipo cargado ({os.getloadavg()[0]:.0f})")
        print("    primera pintura y página usable (ms):", p.js("const n = performance.getEntriesByType('navigation')[0]; return [Math.round((performance.getEntriesByName('first-contentful-paint')[0] || {}).startTime || 0), Math.round(n.domContentLoadedEventEnd), Math.round(n.loadEventEnd)]"))
        time.sleep(1.5)
        net = p.js("const r = performance.getEntriesByType('resource'); return {n: r.length, kb: Math.round(r.reduce((a, x) => a + x.encodedBodySize, 0) / 1024), out: r.filter((x) => !x.name.startsWith(location.origin) && !x.name.startsWith('data:') && !x.name.startsWith('blob:')).map((x) => x.name)}")
        chk(not net["out"], f"{net['n']} archivos, {net['kb']} KB, todos de este servidor", net["out"][:3])
        chk(not p.errors and not p.failed, "sin errores en la consola (ni de la CSP)", (p.errors + p.failed)[:4])
        chk(p.js("return !document.querySelector('.modes') && window.MECH3D_PUBLIC === true && document.querySelectorAll('a[href=\"/crear\"],a[href=\"/tattoo\"]').length === 0"), "sin pestañas de otras secciones")
        snap("1_inicio")
        r = p.js("const m = await (window.M3D_I ? M3D_I('./foldlab.js') : import(new URL('./foldlab.js?v=1', document.querySelector('script[src*=\"plane/plane.js\"]').src).href)); return Object.keys(m).length")
        chk(bool(r), "los módulos que se cargan más tarde también llegan")
        # cola: dos aviones de otros visitantes delante
        ths, _ = many([dict(small(700), name="a"), dict(small(701), name="b", wing=dict(small(701)["wing"], structure={"mode": "shell"}))] + [small(710 + i) for i in range(4)])
        time.sleep(0.6)
        p.js("window._r = fetch('/api/plane/build', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify((d => ({...d, print: {...d.print, infill: 37}}))(window.plane.design())), signal: (window._c = new AbortController()).signal}).then((r) => r.status, (e) => e.name); return 1")
        seen = p.wait("(() => { const e = document.querySelector('#pub-line'); return e && /\\d|next|siguiente/.test(e.textContent); })()", 6)
        txt = p.js("const e = document.querySelector('#pub-line'); return e && e.textContent")
        top = p.js("const e = document.querySelector('#pub-line'); if (!e) return ''; const b = e.getBoundingClientRect(); e.style.pointerEvents = 'auto'; const q = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); e.style.pointerEvents = 'none'; return q === e || !!document.querySelector('dialog[open]') && e.matches(':popover-open') ? 'encima' : 'tapado'")
        chk(seen and top == "encima", "la página dice el sitio en la cola, a la vista", f"{txt} · {top}")
        snap("2_cola")
        p.js("window._c.abort(); return await window._r")
        chk(p.wait("!document.querySelector('#pub-line')", 4), "al cancelar desaparece el aviso")
        [x.join() for x in ths]
        chk(not dbg()["cad_run"] and not dbg()["cad_wait"], "y el servidor queda libre")
        p.js("const r = await fetch('/healthz'); document.querySelector('meta[name=\"mech3d-version\"]'); return r.status")
        p.errors.clear(), p.failed.clear()
        p.js("import('/s/000000000000/plane/foldlab.js'); return 1")
        chk(p.wait("document.querySelector('#pub-new')", 4), "con una versión nueva publicada, la página ofrece recargar", p.js("const e = document.querySelector('#pub-new'); return e && e.textContent"))
        snap("3_version_nueva")
    finally:
        for n in ("close", "quit", "stop"):
            if hasattr(p, n):
                getattr(p, n)()
                break
        else:
            p.p.terminate()
            p.p.wait()


FAST = [image, closed, limits, slow, airfoil, queue, cancel, patience, stress]
ALL = {f.__name__: f for f in FAST + [page, times, same_zip, memory]}
if __name__ == "__main__":
    want = A or [f.__name__ for f in FAST if OWN or f is not image]
    try:
        if OWN:
            t = up()
            print(f"arranque: {t:.1f} s ({CPUS} CPU, {MEM}); en reposo {anon()} MB propios · {sh('docker', 'logs', NAME) or subprocess.run(['docker', 'logs', NAME], capture_output=True, text=True).stderr.strip()}")
        for w in want:
            k, _, v = w.partition("=")
            print(f"— {k}", flush=True)
            t = time.monotonic()
            ALL[k](*([int(v)] if v else []))
            print(f"  ({time.monotonic() - t:.0f} s)", flush=True)
    finally:
        if CID[0]:
            if bad:
                print(subprocess.run(["docker", "logs", "--tail", "25", NAME], capture_output=True, text=True).stderr)
            subprocess.run(["docker", "rm", "-f", CID[0]], capture_output=True)
    print(f"{'BIEN' if not bad else 'FALLA'}: {ok} bien, {bad} mal")
    sys.exit(bool(bad))
