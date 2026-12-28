"""Sugerencias y donaciones: .venv/bin/python docs/avion/tests/test_community.py"""
import importlib, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
T = tempfile.mkdtemp(); os.environ["MECH3D_DATA"] = T
from app import community as c  # noqa: E402
ok = bad = 0
def chk(x, t):
    global ok, bad
    ok, bad = (ok + 1, bad) if x else (ok, bad + 1)
    if not x: print("  ✗", t)
def err(o, who="a", now=None):
    try: c.save(o, who, now)
    except c.Bad as e: return e.status
    return 0
c.save({"text": "  Hola\x00 <script>alert(1)</script>\n«ñ» ✈️ ", "kind": "problem", "contact": "x" * 500, "lang": "es", "design": {"a": 1}}, "v1")
r = c.read()[-1]
chk(r["text"] == "Hola <script>alert(1)</script>\n«ñ» ✈️" and r["kind"] == "problem" and len(r["contact"]) == 160 and json.loads(r["design"]) == {"a": 1} and "v1" not in open(c.FILE).read(), "guarda limpio y sin saber quién")
chk([err({"text": ""}), err({"text": "a"}), err([]), err({"text": 5})] == [400] * 4, "vacíos y raros")
n = len(c.read(999)); chk(err({"text": "compra ya", "site": "http"}) == 0 and len(c.read(999)) == n, "trampa para robots")
c.save({"text": "hola", "kind": "zzz", "design": {"x": "y" * 40000}}, "v2"); r = c.read()[-1]; chk(r["kind"] == "idea" and "design" not in r, "tipo raro y avión enorme")
chk([err({"text": "hola"}, "v3") for _ in range(8)] == [0] * 6 + [429] * 2 and err({"text": "hola"}, "v4") == 0, "límite por persona")
import time; chk(err({"text": "hola"}, "v3", time.time() + 3700) == 0, "una hora después, sí")
c.MAX_FILE = 300; c.save({"text": "z" * 200}, "v9"); c.save({"text": "y" * 200}, "v9"); chk(os.path.exists(c.FILE + ".1"), "no crece sin fin")
for u, w in (("https://ko-fi.com/algo", True), ("https://www.paypal.com/donate/?hosted_button_id=AB1", True), ("http://x.com", False), ("javascript:alert(1)", False), ('https://x.com/"onx=', False), ("", False)):
    os.environ["MECH3D_DONATE_URL"] = u; chk(bool(c.donate_url()) == w, f"enlace {u}")
print(f"{ok} bien, {bad} mal"); sys.exit(bool(bad))
