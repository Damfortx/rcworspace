"""Contador de visitas anónimo (app/stats.py): .venv/bin/python docs/avion/tests/test_stats.py"""
import json, os, re, subprocess, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
T = tempfile.mkdtemp(); os.environ.update(MECH3D_DATA=T, MECH3D_STATS_KEY="k" * 32)
from app import stats as s  # noqa: E402
ok = bad = 0
def chk(x, t):
    global ok, bad
    ok, bad = (ok + 1, bad) if x else (ok, bad + 1)
    if not x: print("  ✗", t)
D = 86400; t0 = 1_800_000_000 // D * D + 5 * 3600 + 60          # 00:01 en UTC-5
UA = "Mozilla/5.0 (X11; Linux x86_64) Chrome/150"
op = {"e": "open", "lang": "es", "tz": "America/Bogota", "dev": "phone", "from": "www.reddit.com"}
def disk(): return "".join(open(os.path.join(T, "stats", f)).read() for f in os.listdir(os.path.join(T, "stats")))
def wake():                                                     # como si el servidor se durmiera y despertara
    s.flush(); s._day = None
chk(s.hit(op, "190.1.2.3", UA, t0) and s.hit(op, "190.1.2.3", UA, t0 + 5) and s.hit(op, "190.1.2.4", UA, t0 + 9), "cuenta")
r = s.read(1, t0 + 10)["days"][-1]; chk((r["n"]["open"], r["p"]["open"]) == (3, 2) and r["p"]["in.CO"] == 2 and r["p"]["from.reddit.com"] == 2 and r["p"]["lang.es"] == 2 and r["p"]["dev.phone"] == 2, f"veces y personas {r}")
wake(); s.hit(op, "190.1.2.3", UA, t0 + 20); r = s.read(1, t0 + 21)["days"][-1]; chk((r["n"]["open"], r["p"]["open"]) == (4, 2), "al despertar reconoce a quien ya contó hoy")
s.flush(); chk("190.1" not in disk() and "Mozilla" not in disk(), "ni dirección ni navegador en el disco")
for ua in ("", "curl/8", "Googlebot/2.1", "Mozilla/5.0 HeadlessChrome/150", "Mozilla/5.0 (compatible; trendictionbot0.5.0)"): chk(not s.hit(op, "1.1.1.1", ua, t0 + 30), "robot " + ua)
for o in ([], None, {"e": "zzz"}, {"e": 5}, {"e": "type", "v": "../../etc"}, {"e": "type", "v": ["trainer"]}, {"e": "get", "v": "exe"}, {"e": "get"}, {"e": "method", "v": {}}): chk(not s.hit(o, "1.1.1.1", UA, t0 + 30), f"raro {o}")
s.hit({"e": "open", "lang": 5, "tz": "Marte/Base", "dev": "x" * 500, "from": "<script>"}, "2.2.2.2", UA, t0 + 31); r = s.read(1, t0 + 32)["days"][-1]
chk(r["n"]["in.??"] == 1 and r["n"]["from.direct"] == 1 and r["n"]["dev.pc"] == 1 and "script" not in json.dumps(r), "datos raros, a lo neutro")
s.hit({"e": "type", "v": "trainer"}, "2.2.2.2", UA, t0 + 33); s.hit({"e": "get", "v": "zip"}, "2.2.2.2", UA, t0 + 33); s.hit({"e": "get", "v": "guide"}, "2.2.2.2", UA, t0 + 33)
r = s.read(1, t0 + 34)["days"][-1]; chk(r["n"]["get"] == 2 and r["p"]["get"] == 1 and r["p"]["get.zip"] == 1 and r["p"]["type.trainer"] == 1, "descargas")
for e, v in (("method", "balsa"), ("get", "laser"), ("get", "test"), ("get", "knife"), *(("buy", b) for b in ("balsa", "ply", "strip", "rod", "ca", "wglue", "epoxy", "film", "nylon", "bits", "knife"))): chk(s.hit({"e": e, "v": v}, "2.2.2.2", UA, t0 + 35), f"balsa: {e} {v}")
r = s.read(1, t0 + 36)["days"][-1]; chk(r["n"]["get"] == 5 and r["p"]["method.balsa"] == 1 and r["p"]["get.laser"] == 1 and r["n"]["buy"] == 11, "balsa: método, descargas y compras")
# página de inicio: quien descarga y además dibuja con regla es una sola persona con planos («have»)
H = "4.4.4.4"
for e, v in (*(("home", x) for x in ("pick", "size", "go", "keep", "com", "mine")), *(("inapp", x) for x in ("see", "copy", "try")), ("draw", None), ("draw", None), ("fail", None), ("get", "plans")): chk(s.hit({"e": e, **({"v": v} if v else {})}, H, UA, t0 + 37), f"inicio: {e} {v}")
s.hit({"e": "draw"}, "4.4.4.5", UA, t0 + 37); g = r; r = s.read(1, t0 + 38)["days"][-1]
chk(r["p"]["draw"] == 2 and r["n"]["draw"] == 3 and r["p"]["have"] == g["p"]["have"] + 2 and r["p"]["fail"] == r["p"]["home.size"] == r["p"]["inapp.try"] == 1 and not {"home", "inapp"} & set(r["n"]), f"inicio: cuentas {r}")
chk(not s.hit({"e": "home"}, H, UA, t0 + 38) and not s.hit({"e": "home", "v": "zzz"}, H, UA, t0 + 38) and s.read(1, t0 + 38)["home"] == s._day["d"], "inicio: raros, y desde qué día se compara")
# cada clave que se cuenta tiene su nombre en el panel, y cada archivo que baja la página cae en la suya (el mismo código de community.js)
from app import stats_page as sp  # noqa: E402
chk(all(re.search(rf"\b{v}:'", sp.HTML) for k in ("method", "get", "buy", "home", "inapp") for v in s.WITH[k]), "alguna clave sale sin nombre en el panel")
src = open(os.path.join(os.path.dirname(s.__file__), "static/plane/community.js"), encoding="utf-8").read(); how = re.search(r"seen\('get', (x === 'pdf'.*?'other')\);", src)[1]
W = {"a_laser_svg.zip": "laser", "a_laser_dxf.zip": "laser", "a_prueba_svg.zip": "test", "a_test_svg.zip": "test", "a_plano_a4.pdf": "plans", "a_plan_letter.pdf": "plans", "a_plantillas_carta.pdf": "knife", "a_templates_letter.pdf": "knife",
     "avion_x.zip": "zip", "a_planos_a4.pdf": "plans", "a_guia_de_armado.pdf": "guide", "a_assembly_guide.pdf": "guide", "a_plans_svg.zip": "svg", "a_planos_dxf.zip": "dxf", "a_medidas.html": "other"}
j = json.loads(subprocess.run(["node", "-e", f"console.log(JSON.stringify({json.dumps(list(W))}.map((n) => {{ const x = n.split('.').pop(); return {how}; }})))"], capture_output=True, text=True).stdout or "[]")
chk(j == list(W.values()), f"descargas: {dict(zip(W, j))}")
for i in range(300): s.hit({**op, "from": f"a{i}.com"}, "3.3.3.3", UA, t0 + 40)
r = s.read(1, t0 + 41)["days"][-1]; chk(sum(k.startswith("from.") for k in r["n"]) <= s.MAX_FROM + 1 and r["n"]["from.other"] > 100, "no crece sin fin")
L = [threading.Thread(target=lambda i=i: [s.hit({"e": "share"}, f"9.9.{i}.{j}", UA, t0 + 50) for j in range(50)]) for i in range(8)]; [x.start() for x in L]; [x.join() for x in L]
r = s.read(1, t0 + 51)["days"][-1]; chk(r["n"]["share"] == r["p"]["share"] == 400, "a la vez")
salt = s._day["salt"]; wake(); s.hit(op, "190.1.2.3", UA, t0 + D); s.flush()                                   # al día siguiente
f = sorted(os.listdir(os.path.join(T, "stats"))); y = json.load(open(os.path.join(T, "stats", f[0])))
chk(len(f) == 2 and f[1] == "today.json" and set(y) == {"n", "p"} and all(isinstance(v, int) for v in y["p"].values()) and salt not in disk(), f"el día cerrado sólo tiene números {f}")
a = s.read(7, t0 + D + 5); chk(a["home"] == a["days"][0]["d"] and s.read(1, t0 + D + 5)["home"] == a["home"], "el día del cambio, aunque quede fuera del periodo"); chk([x["n"]["open"] for x in a["days"]] == [305, 1] and a["since"] < a["today"], "lee dos días")
chk(len(s.read(1, t0 + D + 5)["days"]) == 1 and len(s.read(7, t0 + 9 * D)["days"]) == 1 and len(s.read(0, t0 + 9 * D)["days"]) == 3, "periodos")
chk(not [x for x in s._day["p"].values() if x], "leer cierra el día aunque no entre nadie")
open(os.path.join(T, "stats", "today.json"), "w").write("{roto"); s._day = None; chk(s.hit(op, "1.2.3.4", UA, t0 + 9 * D), "archivo roto: sigue")
s.tidy(); wake()
for x in ('{"d":"2026-12-22","salt":"x","n":{},"p":{"open":5}}', '{"d":"9999-99-99","salt":"x","n":{},"p":{}}', '{"d":"9999-12-31","salt":"x","n":{},"p":{}}', '[]', '{"d":5}'):
    open(os.path.join(T, "stats", "today.json"), "w").write(x); s._day = None; s.tidy(); chk(s.read(7)["days"] and s.hit(op, "1.2.3.4", UA), "estropeado " + x)
chk(s.hit(op, "1.2.3.5", "Mozilla/5.0 (Linux; Android 14; CUBOT KINGKONG) Chrome/150") and s.hit(op, "1.2.3.5", "Mozilla/5.0 Telegram-Android/11 Chrome/150") and not s.hit(op, "1.2.3.5", "TelegramBot (like TwitterBot)"), "móviles que parecen robots")
s.MAX_ALL = 3; [s.hit(op, f"7.7.7.{i}", UA) for i in range(50)]; chk(sum(map(len, s._day["p"].values())) < 80, "tope de huellas")
os.environ["MECH3D_STATS"] = "0"; chk(not s.hit(op, "1.2.3.4", UA), "apagado no cuenta"); os.environ["MECH3D_STATS"] = "1"
chk(s.allowed("Bearer " + "k" * 32) and not s.allowed("Bearer k") and not s.allowed(None) and not s.allowed("k" * 32) and not s.allowed("Bearer ñ"), "clave")
os.environ["MECH3D_STATS_KEY"] = "corta"; chk(s.key() is None and not s.allowed("Bearer corta") and not s.allowed("Bearer "), "clave corta: no hay panel")
print(f"{ok} bien, {bad} mal"); sys.exit(bool(bad))
