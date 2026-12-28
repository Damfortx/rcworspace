"""Ataques a la comunidad (app/shared.py), sin navegador, alrededor de un minuto:
    nice -n 15 .venv/bin/python build/comunidad/pruebas/test_ataque.py [--root CARPETA]      (por defecto build/comunidad/obra; sus datos van a una carpeta temporal que borra)
Lo que ya mira test_shared.py no se repite. Aquí: direcciones IPv6 y cabeceras para ser «muchas personas», grupos que tumban aviones, me gusta inflados, avalanchas a la vez,
llaves y clave a ciegas, leer lo oculto, diseños que rompen el taller de quien los abre, nombres con trucos, disco y datos personales. Arranca la web en un puerto libre (8174-8179)."""
import atexit
import concurrent.futures as cf
import copy
import gzip
import http.client
import json
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else os.path.join(os.path.dirname(HERE), "obra")
PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../..'))
KEY = "prueba-local-prueba-local-prueba"
TMP = tempfile.mkdtemp(prefix="ataque-")
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
sys.dont_write_bytecode = True
os.environ.update(MECH3D_DATA=os.path.join(TMP, "d0"), MECH3D_STATS_KEY=KEY)
for k in ("MECH3D_SHARED", "MECH3D_SHARED_APPROVE", "MECH3D_SHARED_WORDS"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)
from app import community, shared as S  # noqa: E402

ok = bad = 0
now = [time.mktime((2026, 12, 23, 12, 0, 0, 0, 0, 0))]
S.clock = lambda: now[0]
BASE = json.load(open(PROJ + "/docs/avion/tests/designs/trainer.json"))["designs"]["def"]


def chk(x, t):
    global ok, bad
    ok, bad = ok + bool(x), bad + (not x)
    if not x:
        print("  ✗", t, flush=True)
    return x


def fresh(name):
    S.flush()
    community.DATA = os.path.join(TMP, name)


def restart():
    S.flush()
    S._M.dir, S._M.day = None, None


def var(i):
    d = copy.deepcopy(BASE)
    d["wing"]["x"] = 100 + i / 8
    return d


def pub(name, ip="1.1.1.1", d=None, **k):
    return json.loads(S.publish({"name": name, "state": "idea", "design": d or BASE, **k}, ip))


def err(f, *a, **k):
    try:
        f(*a, **k)
    except S.Bad as e:
        return e.code


def see(i):
    return json.loads(gzip.decompress(S.one(i)[1]))


def total():
    return json.loads(gzip.decompress(S.listing()[1]))["total"]


# ------------------------------------------------------------------------------------------------ una persona que se hace pasar por muchas
print("· identidades", flush=True)
fresh("ipv6")
i = pub("Blanco", "1.1.1.1", var(0))["id"]
for n in range(200):                                            # una casa con IPv6 tiene de 256 a 65 536 redes /64 para ella sola
    S.bump(i, "like", f"2001:db8:7:{n:x}")
    S.bump(i, "open", f"2001:db8:7:{n:x}")
chk(see(i)["likes"] == 1 and see(i)["opens"] == 1, f"una sola conexión IPv6 vale por una persona (sumó {see(i)['likes']})")
for n in range(5):
    err(S.bump, i, "report", f"2001:db8:7:{n:x}", "rude")
chk(total() == 1, "una sola conexión IPv6 no tumba un avión")
n = sum(err(pub, f"Seis {k}", f"2001:db8:9:{k:x}", var(k + 1)) is None for k in range(20))
chk(n == S.PER_HOUR, f"ni se salta el límite de publicar ({n})")
for a, b in (("2001:db8::5", "2001:db8::6"), ("2001:db8:0:1", "2001:db8::"), ("2001:DB8:7:1", "2001:db8:7:2")):
    chk(S._who(a) == S._who(b), f"{a} y {b} son la misma")
chk(len({S._who(x) for x in ("1.1.1.1", "1.1.1.2", "2001:db8:7:1", "2001:db8:8:1", "::ffff:9.9.9.9", "::ffff:9.9.9.8", "?")}) == 7 and S._who("::ffff:9.9.9.9") == S._who("9.9.9.9"), "y las distintas siguen siendo distintas")

print("· tumbar aviones en grupo", flush=True)
fresh("tumbar")
i = pub("Terco", "1.1.1.1", var(0))["id"]
for d in range(12):                                             # la misma persona, un aviso cada día
    err(S.bump, i, "report", "6.6.6.6", "rude")
    now[0] += 86400
chk(total() == 1 and json.loads(S.admin("review"))["counts"]["review"] == 1, "una persona sola, por muchos días que insista, no oculta nada (pero sale en «Por revisar»)")
restart()
chk(total() == 1, "tampoco al reiniciar")
for p in ("7.7.7.1", "7.7.7.2", "7.7.7.3"):
    err(S.bump, i, "report", p, "rude")
chk(total() == 0, "si varias personas distintas insisten, sí")
restart()
chk(total() == 0, "y sigue oculto tras reiniciar")
fresh("razia")
ids = [pub(f"Avión r{k}", f"11.0.{k}.1", var(k))["id"] for k in range(60)]
for g in range(20):                                             # sesenta direcciones, en grupos de tres, a por todo
    for k in range(60):
        for p in range(3):
            S.bump(ids[k], "report", f"66.{g}.0.{p}", "spam") if total() and S._M.items[ids[k]]["status"] == "live" else None
chk(total() >= 45, f"sesenta direcciones no vacían la comunidad en un día (quedan {total()} de 60)")
chk(json.loads(S.admin("review"))["counts"]["review"] == sum(S._reports(k) > 0 for k in ids) > 60 - total(), "y todo lo avisado queda en «Por revisar»")

print("· llenar la memoria del día para que nadie pueda reportar", flush=True)
fresh("dia")
i = pub("Grosero", "1.1.1.1", var(0))["id"]
S._today()["did"]["open"]["relleno"] = {f"{n:012x}" for n in range(60_000)}
S._today()["did"]["like"]["relleno"] = {f"{n:012x}" for n in range(60_000)}
for p in range(3):
    err(S.bump, i, "report", f"8.8.8.{p}", "rude")
chk(total() == 0, "una avalancha de aperturas no deja sin efecto el botón Reportar")
i = pub("Otro", "1.1.1.1", var(1))["id"]
S.bump(i, "open", "8.8.8.8")
chk(see(i)["opens"] == 0, "y lo que se apunta en un día tiene tope")

# ------------------------------------------------------------------------------------------------ diseños que rompen el taller de quien los abre
print("· diseños", flush=True)
for w in ("constructor", "toString", "valueOf", "hasOwnProperty", "__proto__", "__defineGetter__", "isPrototypeOf", "prototype"):
    d = var(0)
    d["fuselage"]["kind"], d["wing"]["airfoil"], d["assist"] = w, w, {"type": w, "x": [w, "bien"]}
    c = S.clean_design(d)[0]
    chk(w not in S._dump(c) and c["assist"]["x"] == ["bien"], f"«{w}» como código no pasa: el taller lo buscaría en sus tablas")
d = var(0)
d["wing"]["airfoil"] = "naca4412-il"
chk(S.clean_design(d)[0]["wing"]["airfoil"] == "naca4412-il", "los códigos normales sí")

print("· números absurdos: ni cuelgan ni agotan la memoria del navegador", flush=True)
rnd = random.Random(7)
D = {f[:-5]: json.load(open(f"{PROJ}/docs/avion/tests/designs/{f}"))["designs"]["def"] for f in sorted(os.listdir(PROJ + "/docs/avion/tests/designs"))}


def nums(o, p=()):
    for k, v in o.items() if isinstance(o, dict) else enumerate(o):
        if isinstance(v, (dict, list)):
            yield from nums(v, (*p, k))
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            yield (*p, k)


def put(d, p, v):
    for k in p[:-1]:
        d = d.setdefault(k, {}) if isinstance(d, dict) else d[k]
    d[p[-1]] = v


raw = {"memoria": ("golden_racer", {("wing", "span"): 100, ("wing", "root_chord"): 2000, ("wing", "ell_ref"): -1e5}), "flecha y espiga": ("delta_edf", {("wing", "root_chord"): 2000, ("wing", "tip_chord"): 2000, ("wing", "sweep"): 1e5, ("print", "tenon_len"): 1e5}),
       "holgura": ("twin", {("vtail", "rudder", "gap"): -1e5}), "nombre de JavaScript": ("biplane", {("fuselage", "kind"): "constructor"})}         # (los cuatro que tumbaban el taller)
for n in range(160):
    m = rnd.choice(list(D))
    L = list(nums(D[m]))
    raw[f"{m} azar {n}"] = (m, {p: rnd.choice([0, 1e-4, -1e5, 1e5, 1e5, -1, 90, 1000, 0.5, rnd.uniform(-1e5, 1e5)]) for p in rnd.sample(L, min(len(L), rnd.choice([3, 10, 40, 200])))})
cases = []
for t, (m, ch) in raw.items():
    d = copy.deepcopy(D[m])
    for p, v in ch.items():
        put(d, p, v)
    cases += [[t + " (enlace)", d, True], [t, S.clean_design(copy.deepcopy(d))[0], False]]
json.dump(cases, open(TMP + "/casos.json", "w"))
r = subprocess.run(["nice", "-n", "15", shutil.which("node"), HERE + "/ataque_disenos.mjs", ROOT + "/app/static/plane", TMP + "/casos.json"], capture_output=True, text=True, timeout=300, env={**os.environ, "NODE_NO_WARNINGS": "1"})
j = json.loads(r.stdout) if r.returncode == 0 else {"slow": [r.stderr[-300:]], "errs": {}, "max": 0, "tight": {}, "out": {}}
chk(not j["slow"], f"diseños que cuelgan el taller: {j['slow'][:4]}")
chk(not j["errs"], f"diseños que lo rompen: {list(j['errs'].items())[:3]}")
chk(j["tight"] == {k: list(v) for k, v in S.TIGHT.items()}, "TIGHT igual en share.js y en shared.py")


def flat(o, p=""):
    return {q: x for k, v in (o.items() if isinstance(o, dict) else enumerate(o)) for q, x in (flat(v, f"{p}.{k}") if isinstance(v, (dict, list)) else {f"{p}.{k}": v}).items()}


dif = [t for t, c, w in cases if w for a, b in [(flat(j["out"].get(t, {})), flat({k: v for k, v in S.clean_design(copy.deepcopy(c))[0].items()}))] if a.keys() ^ b.keys() or any(a[k] != b[k] and not (S._num(a[k]) and abs(a[k] - b[k]) < 1e-3) for k in a)]
chk(not dif, f"el navegador y el servidor limpian igual: {dif[:3]}")
print(f"  {len(cases)} diseños, el más lento {j['max']} ms", flush=True)

print("· nombres", flush=True)
for t in """fck you|fcuk you|pr0n|kill all jews|gas the jews|K1ll the jews|mata judios|zyklon b|goyim|azzhole|biatch|kulo|chinga tu madre|kbron|crypto airdrop|DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pP|
fuuuck|f.u.c.k|ƒuck|ｆｕｃｋ|fück|f​uck|n1gg3r|h i t l e r|p u t a|hijo de puta|m1erda|evil.com|evil . com|t.me/abc|juan@gmail.com|300 123 4567|<b>hola</b>|javascript:alert(1)|Аdmin|аbc abc""".replace("\n", "").split("|"):
    chk(err(S._label, t, "name", 3, 40, True) in ("words", "name"), f"no pasa: {t!r}")
for t in "Trainer 1200|Fokker Dr.I|Bf 109 1940|Messerschmitt Bf 109|Cockpit|Peacock|Niger|Casino Royale|Judo|Culebra|Administrador|Cóndor|Heroína|Pronto|Pron 2 m|Ala volante 0,9 m|Mata Hari|Killer Bee".replace("|Pron 2 m", "").split("|"):
    chk(err(S._label, t, "name", 3, 40, True) is None, f"sí pasa: {t!r}")
for t in "admin|Adm1n|A d m i n|Administrator|Administrador|Moderador|moderator|RC Plane Workshop|official|Oficial|soporte|Support|staff|the admin".split("|"):
    chk(err(S._label, t, "nick", 2, 20, False) == "words", f"nadie firma como quien lleva la web: {t!r}")
for t in "Pepe|SkyFan|Modesto|Supporter|Oficio|Staffan|Ana 2|RC Papa".split("|"):
    chk(err(S._label, t, "nick", 2, 20, False) is None, f"apodo normal: {t!r}")
for s in ("f" * 40, "a. " * 13, "p u t " * 6, "1." * 20, "uuuvvvu" * 5, "n i g " * 6, "dot " * 10, "9 / " * 10, "i!" * 20):
    t0 = time.perf_counter()
    S.bad_words(s)
    chk(time.perf_counter() - t0 < 0.1, f"el filtro no se atasca con {s[:12]!r}")
S.flush()

# ------------------------------------------------------------------------------------------------ por HTTP
port = next(p for p in range(8174, 8180) if socket.socket().connect_ex(("127.0.0.1", p)))
live = []
A = "/api/plane/shared"


def req(m, path, o=None, ip="20.0.0.1", **h):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request(m, path, None if o is None else o if isinstance(o, bytes) else json.dumps(o), {"x-real-ip": ip, "content-type": "application/json", **{k.replace("_", "-"): v for k, v in h.items()}})
    r = c.getresponse()
    b = r.read()
    c.close()
    try:
        return r.status, json.loads(b), r.headers
    except ValueError:
        return r.status, b.decode("utf-8", "replace"), r.headers


def serve(name, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("MECH3D_") and not k.startswith("RAILWAY_")}
    e.update(MECH3D_WORK=os.path.join(TMP, "work"), MECH3D_DATA=os.path.join(TMP, name), MECH3D_STATS_KEY=KEY, PYTHONDONTWRITEBYTECODE="1", HOST="127.0.0.1", PORT=str(port), **env)
    p = subprocess.Popen(["nice", "-n", "10", sys.executable, "-m", "app.public"], cwd=ROOT, env=e, stdout=open(TMP + "/log.txt", "a"), stderr=subprocess.STDOUT)
    live.append(p)
    for _ in range(300):
        try:
            if req("GET", "/healthz")[0] == 200:
                return p
        except OSError:
            time.sleep(0.2)
    raise SystemExit("no arrancó:\n" + open(TMP + "/log.txt").read()[-2000:])


def stop(p):
    p.send_signal(signal.SIGTERM)
    p.wait(20)
    live.remove(p)


def post(k, ip, **h):
    return req("POST", A, {"name": f"Avión w{k}", "state": "idea", "design": var(k)}, ip=ip, **h)[0]


try:
    print("· cabeceras (sin proxy de confianza)", flush=True)
    p = serve("w1", MECH3D_TRUST_PROXY="0")
    got = [post(k, f"30.0.{k}.1", x_forwarded_for=f"31.0.{k}.1", forwarded=f"for=32.0.{k}.1", cf_connecting_ip=f"33.0.{k}.1", true_client_ip=f"34.0.{k}.1", x_client_ip=f"35.0.{k}.1") for k in range(6)]
    chk(got == [201] * 3 + [429] * 3, f"inventar cabeceras no da más publicaciones: {got}")
    stop(p)
    print("· avalancha a la vez, llaves, moderación, lo oculto", flush=True)
    p = serve("w2", MECH3D_TRUST_PROXY="1")
    got = [post(k, "40.0.0.1", x_forwarded_for=f"31.0.{k}.1", x_client_ip=f"35.0.{k}.1") for k in range(5)]
    chk(got.count(201) == 3, f"detrás del proxy sólo cuenta X-Real-IP: {got}")
    with cf.ThreadPoolExecutor(24) as ex:
        got = list(ex.map(lambda k: post(100 + k, "40.0.0.2"), range(40)))
        chk(got.count(201) == 3 and set(got) <= {201, 429}, f"cuarenta a la vez: entran tres ({sorted(set(got))}, {got.count(201)})")
        got = list(ex.map(lambda k: post(200 + k, f"41.0.{k}.1"), range(200)))
        chk(got.count(201) == S.ALL_DAY - 6 and set(got) <= {201, 429}, f"doscientas direcciones: el tope del día aguanta ({got.count(201) + 6})")
        r = req("GET", A, ip="42.0.0.1")[1]
        chk(r["total"] == S.ALL_DAY, "y la lista tiene los que entraron")
        i = r["items"][0]["id"]
        list(ex.map(lambda k: req("POST", f"{A}/{i}/like", {}, ip="43.0.0.1"), range(60)))
        time.sleep(0.1)
        chk(req("GET", f"{A}/{i}", ip="42.0.0.1")[1]["likes"] == 1, "sesenta me gusta a la vez de la misma persona suman uno")
        got = list(ex.map(lambda k: req("POST", f"{A}/{i}/delete", {"key": ["", "a", "0" * 24, None, 0, True, [], {}, "á" * 500, "\ud800"][k % 10]}, ip="44.0.0.1")[0], range(60)))
        chk(set(got) <= {403, 413, 429} and req("GET", f"{A}/{i}", ip="42.0.0.1")[0] == 200, f"sin la llave no se borra: {sorted(set(got))}")
        files = os.path.join(TMP, "w2/shared/p", i + ".json")
        h = json.load(open(files))["key"]
        chk(req("POST", f"{A}/{i}/delete", {"key": h}, ip="44.0.0.2")[0] == 403, "ni con lo que hay en el disco (es un resumen de la llave, no la llave)")
        got = list(ex.map(lambda k: req("GET", A + "/admin", ip="45.0.0.1", authorization=f"Bearer {'prueba-local-' * 2}{k}")[0], range(40)))
    chk(set(got) <= {401, 429} and got.count(401) <= 12, f"probar claves va muy despacio: {got.count(401)} intentos de 40")
    for k, (m, q, au) in enumerate([("GET", "/admin", None), ("GET", "/admin?show=hidden", ""), ("GET", "/admin", "Bearer"), ("GET", "/admin", "Bearer "), ("GET", "/admin", KEY), ("GET", "/admin", f"Basic {KEY}"), ("GET", f"/admin?key={KEY}", None), ("GET", "/admin", f"bearer {KEY}x"),
                                    ("POST", "/admin", None), ("POST", "/admin", "Bearer x")]):
        s, j, _ = req(m, A + q, {"id": i, "do": "delete", "key": KEY} if m == "POST" else None, ip=f"46.0.{k}.1", **({"authorization": au} if au is not None else {}))
        chk(s == 401 and "items" not in str(j), f"moderar sin clave: {m} {q} {au!r} → {s}")
    for path in ("/admin/", "//admin", "/%61dmin", "/admin%00", "/admin/hide", "/../shared/admin", "/mine", "/ADMIN", "/admin.json"):
        s, j, _ = req("GET", A + path, ip="47.0.0.1")
        chk(s in (401, 404, 307), f"rodeo {path} → {s}")
    chk(req("GET", f"{A}/{i}", ip="42.0.0.1")[0] == 200, "y nada de eso tocó el avión")
    B = {"authorization": "Bearer " + KEY}
    j = req("GET", f"{A}/{i}", ip="42.0.0.1")
    chk(req("POST", A + "/admin", {"id": i, "do": "hide"}, ip="48.0.0.1", **B)[0] == 200, "con la clave se oculta")
    outs = [req("GET", f"{A}/{i}", ip="42.0.0.2"), req("GET", f"{A}/{i}", ip="42.0.0.2", if_none_match=j[2]["etag"]), *[req("POST", f"{A}/{i}/{w}", {"why": "rude"}, ip="42.0.0.2") for w in ("open", "like", "report")]]
    chk(all(o[0] == 404 for o in outs), f"lo oculto no se lee ni se toca: {[o[0] for o in outs]}")
    name = j[1]["name"]
    for q in ("", "?sort=top", "?page=1", "?page=2", "?page=3", "?state=idea", "?method=print3d", "?status=hidden", "?show=hidden", "?page=-1", "?page=1e9", "?sort[]=x"):
        chk(i not in str(req("GET", A + q, ip="42.0.0.3")[1]), f"tampoco sale en la lista con {q!r}")
    r = req("POST", A + "/mine", {"items": [{"id": i, "key": "x"}, {"id": i}, {"id": [1]}, None, 5, {"id": "../../etc/passwd", "key": "x"}]}, ip="42.0.0.4")
    chk(name not in str(r[1]) and all(x["status"] == "gone" for x in r[1]["items"]), "ni pidiéndolo como propio")
    chk(req("GET", f"/p/{i}", ip="42.0.0.5")[2]["location"] == "/workshop#a=" + i and req("GET", "/p/%2F%2Fevil.com", ip="42.0.0.5")[2].get("location", "/") == "/", "la dirección corta no lleva a otras webs")
    for b in (b"[" * 30000, b'{"a":' * 5000, b"{}", b"null", b'{"name":NaN}', b'{"design":1e999}', b"\xff\xfe", b'{"name":"\\ud800\\ud800","state":"idea","design":{"wing":{}}}', b'{"name":"abc","state":["idea"],"design":[]}', b'{"name":{"a":1},"state":"idea","design":{}}'):
        s = req("POST", A, b, ip="49.0.0.1")[0]
        chk(400 <= s < 500, f"envío raro {b[:20]!r} → {s}")
    chk(req("POST", A, b"{}", ip="49.0.0.2", content_type="text/plain")[0] == 415 and req("POST", A, {"name": "Abc"}, ip="49.0.0.2", sec_fetch_site="cross-site")[0] == 403, "otra web no publica con los visitantes de ésta")
    chk(req("POST", A, b"x" * 60000, ip="49.0.0.3")[0] == 413, "envío enorme")
    stop(p)
    data = "".join(open(os.path.join(r, f), encoding="utf-8", errors="replace").read() for r, _, fs in os.walk(os.path.join(TMP, "w2")) for f in fs)
    logs = open(TMP + "/log.txt").read()
    chk(not any(x in data + logs for x in ("40.0.0.", "41.0.", "42.0.0.", "43.0.0.1", "44.0.0.1", KEY)), "ninguna dirección ni la clave en el disco ni en el registro")
    chk("Traceback" not in logs and name not in logs, "el servidor no falló nunca, y los nombres no van al registro: " + logs[-300:])
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(os.path.join(TMP, "w2/shared")) for f in fs)
    print(f"  un día de avalancha: {size / 1e6:.2f} MB en el disco; con la comunidad llena, como mucho {S.MAX * (S.MAX_DESIGN + 1000) / 1e6:.0f} MB")
finally:
    for p in list(live):
        stop(p)
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
