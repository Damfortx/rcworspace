"""Pruebas del servidor de la comunidad (app/shared.py), sin navegador, menos de un minuto:
    nice -n 15 .venv/bin/python docs/avion/tests/test_shared.py
Prueba el módulo suelto y luego por HTTP con la web arrancada (puerto libre entre 8199 y 8201) como varias personas distintas, con los datos en una carpeta
temporal. Al terminar cierra lo suyo y borra lo temporal."""
import atexit
import concurrent.futures as cf
import glob
import gzip
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = WEB = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DESIGNS = os.path.join(PROJ, "docs/avion/tests/designs")
KEY = "prueba-local-prueba-local-prueba"
TMP = tempfile.mkdtemp(prefix="comunidad-")
sys.dont_write_bytecode = True
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
ok = bad = 0


def chk(x, t):
    global ok, bad
    ok, bad = (ok + 1, bad) if x else (ok, bad + 1)
    if not x:
        print("  ✗", t, flush=True)
    return x


os.environ.update(MECH3D_DATA=os.path.join(TMP, "d1"), MECH3D_STATS_KEY=KEY)
sys.path.insert(0, WEB)
from app import community, shared as S, stats  # noqa: E402

now = [time.mktime((2026, 12, 23, 12, 0, 0, 0, 0, 0))]
S.clock = lambda: now[0]


def base_design():
    return json.load(open(os.path.join(DESIGNS, "trainer.json")))["designs"]["def"]


def fresh(name):
    """Otra carpeta de datos, como un servidor nuevo."""
    S.flush()
    community.DATA = os.path.join(TMP, name)


def restart():
    S.flush()
    S._M.dir, S._M.day = None, None


def pub(name="Red Baron Jr", ip="1.1.1.1", nick="", state="idea", d=None, **k):
    return json.loads(S.publish({"name": name, "nick": nick, "state": state, "design": d or base_design(), **k}, ip))


def err(f, *a, **k):
    try:
        f(*a, **k)
    except S.Bad as e:
        return (e.code, e.field) if e.field else e.code
    return None


def lst(**k):
    return json.loads(gzip.decompress(S.listing(**k)[1]))


def var(i):
    """Un avión distinto cada vez."""
    d = base_design()
    d["wing"]["x"] = 100 + i
    return d


def disk():
    return "\n".join(open(f, encoding="utf-8").read() for f in glob.glob(community.DATA + "/**", recursive=True) if os.path.isfile(f))


# ------------------------------------------------------------------------------------------------ diseño
n = same = 0
for f in sorted(os.listdir(DESIGNS)):
    for k, d in json.load(open(os.path.join(DESIGNS, f)))["designs"].items():
        n += 1
        c, _ = S.clean_design(json.loads(json.dumps(d)))
        want = {a: b for a, b in d.items() if a not in ("name", "balanceLab")}
        rnd = lambda v: round(v, 4) if isinstance(v, float) else {a: rnd(b) for a, b in v.items()} if isinstance(v, dict) else [rnd(x) for x in v] if isinstance(v, list) else v
        same += chk(c == rnd(want), f"{f} {k} sale distinto")
chk(n == 111, f"son {n} diseños de muestra")
node = shutil.which("node")
if chk(node, "hace falta node para comparar con share.js y geom.js"):
    js = """const g=await import(process.argv[1]+'/geom.js?v=3'),{cleanDesign}=await import(process.argv[1]+'/share.js'),fs=await import('fs');
const f=(v)=>v===null?null:Array.isArray(v)?[]:typeof v==='object'?Object.fromEntries(Object.entries(v).map(([k,x])=>[k,f(x)])):typeof v==='number'?0:typeof v==='string'?'':false;
const t=fs.readFileSync(process.argv[1]+'/share.js','utf8');const L=eval('('+/const LIM = ({.*?});/.exec(t)[1]+')');
const odd=JSON.parse(fs.readFileSync(process.argv[2]));console.log(JSON.stringify({ref:f(g.DEFAULT_DESIGN),lim:L,odd:odd.map((d)=>{try{const c=cleanDesign(d);delete c.name;return c;}catch{return null;}})}));"""

    def mut(fn):
        d = base_design()
        fn(d)
        return d
    odd = [mut(f) for f in (lambda d: d["wing"].update(spars="zz"), lambda d: d["wing"].update(spars=[{"pos": 0.2, "d": 5}] * 150), lambda d: d["wing"].update(spars=[None, 3, {}, {"pos": "a", "d": 1}]),
                            lambda d: d.update(cuts={"wing": 5, "htail": [{}], "vtail": [None]}), lambda d: d.update(cuts=7), lambda d: d.update(fuselage=[]), lambda d: d.update(print={"bed": [1]}),
                            lambda d: (d["wing"].update(span=99999), d["wing"]["structure"].update(rib_spacing=0.0001)), lambda d: d.update(wing2={"span": 1}), lambda d: d.update(mass=None),
                            lambda d: d.update(wing2={"span": 700, "root_chord": 1, "spars": [{"pos": 0.3, "d": 900}]}), lambda d: d["wing"].update(sweep="3"), lambda d: d["wing"].update(twist_auto=1))]
    json.dump(odd, open(TMP + "/odd.json", "w"))
    r = subprocess.run([node, "--input-type=module", "-e", js, os.path.join(WEB, "app/static/plane"), TMP + "/odd.json"], capture_output=True, text=True)
    j = json.loads(r.stdout) if r.returncode == 0 else {}
    chk(j.get("lim") == {k: list(v) for k, v in S.LIM.items()}, "LIM igual que en share.js " + r.stderr[-200:])
    chk(j.get("ref") == {k: v for k, v in S.REF.items() if k not in ("wing2", "wing3")}, "REF igual que DEFAULT_DESIGN")
    for i, (d, w) in enumerate(zip(odd, j.get("odd", []))):
        try:
            c = S.clean_design(d)[0]
        except S.Bad:
            c = None
        chk(c == w, f"diseño raro {i}: Python y share.js no coinciden")
for t, fn in {"sin ala": lambda d: d.pop("wing"), "ala vacía": lambda d: d.update(wing={}), "medida que es texto": lambda d: d["wing"].update(span="x onload=alert(1)"), "número enorme": lambda d: d["wing"].update(x=1e6),
              "infinito": lambda d: d["wing"].update(x=float("inf")), "lista larga": lambda d: d.update(gear={"a": [0] * 201}), "muy hondo": lambda d: d.update(gear=json.loads("[" * 12 + "]" * 12)),
              "demasiado grande": lambda d: d.update(gear={f"k{i}": 12345.5 for i in range(1500)})}.items():
    d = base_design()
    fn(d)
    chk(err(pub, d=d) == "design", "rechaza: " + t)
X = '"><img src=x onerror=alert(1)>'
d = base_design()
d.update(name=X, secreto="hola", radio={"nota": "llámame al 300 555 1234", "x": "y" * 60, "ok": "abc"}, paint={"c1": X, "c2": "#ff0000"})
d["__proto__"] = {"a": 1}
d["wing"]["raro clave"] = 1
d["balanceLab"] = {"a": 1}
it = pub("Limpio", d=d)["item"]
s = json.dumps(it, ensure_ascii=False)
chk(not any(x in s for x in ("onerror", "hola", "300 555", "yyyy", "__proto__", "raro clave", "balanceLab")) and it["design"]["radio"] == {"ok": "abc"} and it["design"]["paint"] == {"c2": "#ff0000"}, "lo escondido en el diseño no pasa")
chk(it["design"]["name"] == it["name"] == "Limpio" and it["method"] == "print3d" and it["type"] == "trainer" and it["span"] == 1000 and it["nick"] == "", "los datos salen del diseño")

# ------------------------------------------------------------------------------------------------ nombres
types = json.load(open(os.path.join(WEB, "app/static/plane/data/types.json")))["types"]
good = [t["name"] for t in types] + """Spitfire|Cockpit|Classic|Titanic|Analog|Bass|Scunthorpe|Assault|Disputa|Reputación|Computadora|Culebra|Pollo|Barón Negro|Black Widow|Bomber|Zero|Trainer 1 m|Entrenador 0,6 m|P-51 Mustang|Bf 109 E-4|Ju-88|A-55|Piper J-3 Cub
Mitsubishi Type 96|Mitsubishi A6M2|Me 262 (1/10)|Bf 109 1/10 1940|P-51 1/5 1944|He 111|SE5a|S.E.5a|B.E.2c|Mk.II|Fokker Dr.I|Focke-Wulf 190|Therapist|Grape|Cono Sur|Mi avión #2|Ñandú|Zorro|Torpedo|América|Cumbre|Niger|Therapy|Penelope|Janus|Grand Teton|Dr. No|Ala 1.5 m|SkyFan
Ornithopter|Open Island|Fina Zip|Sussex|Essex|Glass Hole|Vergara|Follaje|Maricarmen|¿""".replace("|¿", "").replace("\n", "|").split("|")
en = json.loads(subprocess.run([node, "--input-type=module", "-e", "globalThis.document=undefined;const fs=await import('fs');const p=process.argv[1];const L=fs.readdirSync(p).filter((f)=>f.endsWith('.json')).map((f)=>JSON.parse(fs.readFileSync(p+'/'+f)));console.log(JSON.stringify(L))",
                                os.path.join(WEB, "app/static/plane/data/i18n")], capture_output=True, text=True).stdout or "[]") if node else []
names = {t["name"] for t in types} | {v["name"] for f in os.listdir(DESIGNS) for v in json.load(open(os.path.join(DESIGNS, f)))["designs"].values()}


def pairs(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, str):
                yield k, v
            else:
                yield from pairs(v)
    elif isinstance(o, list):
        for v in o:
            yield from pairs(v)


tr = {k: v for k, v in pairs(en) if k in names}
chk(len(tr) >= 36, f"traducciones de los nombres encontradas: {len(tr)}")
for w in [*good, *names, *tr.values()]:
    c = S.clean_text(w)
    chk(c is not None and not S.bad_words(c), f"debería pasar: {w}")
import codecs  # noqa: E402
rude = codecs.decode("shpx|S.H.P.X|shhhpx|sh pxre|cyrnfr shpx bss|fuvg|f u v g|SHPXre|ovt pbpx|OvtQvpx|Qvpx69|chgn|c.h g-n|chgnf|CHGN|zvreqn|zvreqn!|pnoeóa|craqrwb|uvwb qr chgn|znevpóa|pbñb|areqn cvpun|nff|n f f|avttre|uvgyre|Urvy Uvgyre|anmv|arb-anmv|gjva gbjref|gbeerf trzrynf|ny-dnrqn|vfvf|crqb|xxx|frk|tbabeern", "rot13").split("|")
trick = ["5h1t", "m13rd4", "p u t a", "pút4", "n1gg3r", "h1tl3r", "put@", "ｆｕｃｋ", "fu\u200bck", "9/11", "9-11", "11-S", "t1ts",
         "reddit.com", "reddit .com", "www reddit", "https://x.y", "t.me/algo", "yo punto com", "me dot com", "discord 1234", "a.b@c.co", "hello.c0m", "300 555 1234", "3005551234", "300-555-1999", "3.0.0.5.5.5.1", "✈ avión", "Самолёт", "a<b>c", 'x"y']
for w in rude + trick:
    c = S.clean_text(w)
    chk(c is None or S.bad_words(c), f"no debería pasar: {w}")
chk([err(pub, n) for n in ("ab", "x" * 41, "", None, 5, "....", "x" * 5000)] == [("name", "name")] * 7, "nombre corto, largo, vacío o raro")
chk([err(pub, nick=n) for n in ("a", "x" * 21, 7)] == [("nick", "nick")] * 3 and err(pub, nick=rude[0]) == ("words", "nick") and err(pub, rude[0] + " x") == ("words", "name"), "apodo malo y nombre vetado")
chk(err(pub, state="zzz") == "state" and err(S.publish, [], "x") == "design", "estado de la lista")
os.environ["MECH3D_SHARED_WORDS"] = "Zanahoria, tío paco"
chk(S.bad_words("mi zanahoria") and S.bad_words("Tío Paco") and not S.bad_words("Spitfire"), "MECH3D_SHARED_WORDS")
del os.environ["MECH3D_SHARED_WORDS"]
t0 = time.perf_counter()
for w in ("a" * 40, "f" * 40, "1i" * 20, "p" + "u." * 19, "ni" * 20, "c c" * 13, "9 " * 20):
    S.bad_words(w)
chk(time.perf_counter() - t0 < 0.5, f"el filtro no se atasca ({time.perf_counter() - t0:.2f} s)")

# ------------------------------------------------------------------------------------------------ publicar, listar, ordenar, reiniciar
fresh("d2")
ids, i = [], 0
for f in sorted(os.listdir(DESIGNS)):
    for k, d in json.load(open(os.path.join(DESIGNS, f)))["designs"].items():
        if i < 60:
            now[0] += 60
            d["build"] = {"method": "foamboard" if i % 3 == 0 else "print3d"}
            ids.append(pub(f"Avión {chr(65 + i % 26)} {i}", f"2.0.{i}.1", state=S.STATES[i % 4], d=d)["id"])
            i += 1
a, b, c, e = (lst(page=p) for p in range(4))
chk([x["id"] for p in (a, b, c) for x in p["items"]] == ids[::-1] and [a["more"], b["more"], c["more"]] == [True, True, False] and a["total"] == 60 and not e["items"], "60 aviones, tres páginas, los nuevos primero")
chk(lst(method="foamboard")["total"] == 20 and lst(state="flew")["total"] == 15 and lst(method="foamboard", state="idea")["total"] == 5 and lst(method="zzz")["total"] == 60, "filtros")
for k in range(5):
    S.bump(ids[7], "open", f"3.0.0.{k}")
S.bump(ids[9], "open", "3.0.0.1")
chk(S.listing(sort="top") is S.listing(sort="top") and len(S._M.pages) <= S.PAGES, "la lista se guarda hecha")
restart()
t = lst(sort="top")["items"]
chk([t[0]["id"], t[1]["id"], t[0]["opens"]] == [ids[7], ids[9], 5] and lst()["total"] == 60 and [x["id"] for x in lst()["items"]] == ids[::-1][:24], "tras reiniciar sigue todo, con sus números")
etag, gz = S.listing()
print(f"  una página: {len(gzip.decompress(gz)) / 1000:.0f} KB, comprimida {len(gz) / 1000:.1f} KB")
S.bump(ids[3], "like", "9.9.9.9"), S.bump(ids[3], "like", "9.9.9.9"), S.bump(ids[3], "like", "9.9.9.8")
chk(json.loads(gzip.decompress(S.one(ids[3])[1]))["likes"] == 2, "dos me gusta de la misma persona suman uno")
now[0] += 86400
S.bump(ids[3], "like", "9.9.9.9")
chk(json.loads(gzip.decompress(S.one(ids[3])[1]))["likes"] == 3, "otro día sí")
chk(err(S.bump, "a" * 10, "open", "1") == "gone" and err(S.one, "a" * 10) == "gone", "uno que no existe")
d = base_design()
d["wing"]["x"] = 333
d["assist"]["origin"] = ids[3]
it = pub("Mi versión", "4.4.4.4", d=d)["item"]
chk(it["from"]["id"] == ids[3] and "origin" not in it["design"]["assist"], "recuerda de cuál salió")
S.moderate(ids[3], "hide")
chk(json.loads(gzip.decompress(S.one(it["id"])[1]))["from"] is None, "si el original ya no se ve, tampoco su nombre")
d["assist"]["origin"], d["wing"]["x"] = "a" * 10, 334
chk(pub("Otra versión", "4.4.4.5", d=d)["item"]["from"] is None, "origen inventado")

# ------------------------------------------------------------------------------------------------ límites
fresh("d3")
now[0] = time.mktime((2026, 12, 24, 8, 0, 0, 0, 0, 0))
chk([err(pub, f"Avión uno {i}", d=var(i)) for i in range(4)] == [None] * 3 + ["rate"], "cuatro en una hora: el cuarto no")
restart()
chk(err(pub, "Avión dos", d=var(4)) == "rate" and err(pub, "Avión dos", "5.5.5.5", d=var(4)) is None, "el límite sobrevive a un reinicio y es de cada persona")
got = 3
for h in range(4):
    now[0] += 3700
    got += sum(err(pub, f"Avión h{h} {i}", d=var(10 + h * 4 + i)) is None for i in range(3))
chk(got == 8, f"ocho al día ({got})")
now[0] += 86400
chk(err(pub, "Al otro día", d=var(40)) is None, "al otro día sí")
chk(sum(err(pub, f"Avión t{i}", f"6.6.{i}.6", d=var(50 + i)) is None for i in range(85)) == 79 and err(pub, "Uno más", "7.7.7.7", d=var(200)) == "today", "80 al día entre todos")
now[0] += 86400
chk(err(pub, "Avión t1", "8.8.8.1", d=var(51)) == "twin" and err(pub, "avión T1", "8.8.8.1", d=var(51)) == "twin" and err(pub, "Otro nombre", "8.8.8.1", d=var(51)) is None, "repetido")
chk([err(pub, f"Igual {i}", f"8.8.9.{i}", d=var(300)) for i in range(6)] == [None] * 5 + ["twin"], "el mismo diseño, cinco veces como mucho")
k = len(S._M.items)
r = pub("Compre ya", "8.8.8.9", d=var(301), site="http")
chk(r["status"] == "live" and len(S._M.items) == k and err(S.one, r["id"]) == "gone", "trampa para robots")

# ------------------------------------------------------------------------------------------------ reportes, moderación, borrar
fresh("d4")
r = pub("Reportado", "1.2.3.4", nick="SkyFan", d=var(1))
i, key = r["id"], r["key"]
for _ in range(3):
    S.bump(i, "report", "10.0.0.1", "rude")
chk(lst()["total"] == 1 and S._reports(i) == 1, "tres avisos de la misma persona cuentan uno")
S.bump(i, "report", "10.0.0.2", "spam")
chk(lst()["total"] == 1 and json.loads(S.admin("review"))["items"][0]["reports"] == {"rude": 1, "spam": 1}, "con dos sigue a la vista y sale en «Por revisar»")
S.bump(i, "report", "10.0.0.3", "rude")
chk(lst()["total"] == 0 and err(S.one, i) == "gone" and json.loads(S.mine([{"id": i, "key": key}]))["items"][0]["status"] == "hidden", "con tres personas se oculta solo")
restart()
chk(lst()["total"] == 0 and S._M.items[i]["why"] == "reports", "y sigue oculto tras reiniciar")
chk(err(pub, "Reportado", "1.2.3.5", nick="SkyFan", d=var(1)) == "twin", "lo ocultado no vuelve a entrar igual")
S.moderate(i, "restore")
for k in range(5):
    S.bump(i, "report", f"10.0.1.{k}", "other")
chk(lst()["total"] == 1 and S._reports(i) == 5, "restaurado ya no se oculta solo, pero los avisos cuentan")
chk(err(S.bump, i, "report", "1", "zzz") == "state", "motivo inventado")
many = [pub(f"Avión m{k}", f"11.0.{k}.1", d=var(20 + k))["id"] for k in range(12)]
for m in many:
    S.bump(m, "report", "12.0.0.1", "spam")
chk(sum(S._reports(m) for m in many) == S.REPORTS_DAY == 5, "cinco avisos al día por persona")
chk(err(S.delete, i, "mala") == "key" and err(S.delete, i, None) == "key" and err(S.set_state, i, "mala", "flew") == "key" and os.path.exists(S._file(i)), "sin la llave no se toca")
chk(json.loads(S.set_state(i, key, "flew"))["item"]["state"] == "flew" and err(S.set_state, i, key, "zzz") == "state", "su autor cambia el estado")
S.moderate(i, "delete")
chk(lst(state="flew")["total"] == 0 and json.loads(S.admin("trash"))["counts"]["trash"] == 1 and json.loads(S.mine([{"id": i, "key": key}]))["items"][0]["status"] == "gone", "a la papelera")
S.moderate(i, "restore")
chk(lst(state="flew")["total"] == 1, "restaurado")
S.delete(i, key)
S.flush()
chk(not os.path.exists(S._file(i)) and i not in disk() and err(S.delete, i, key) == "gone", "borrado por su autor: no queda rastro en el disco")
S.moderate(many[0], "delete")
now[0] += 29 * 86400
S.tidy()
a = many[0] in S._M.items
now[0] += 2 * 86400
S.tidy()
chk(a and many[0] not in S._M.items and not os.path.exists(S._file(many[0])), "la papelera se vacía a los 30 días")
chk(err(S.moderate, "a" * 10, "hide") == "gone" and err(S.moderate, many[1], "zzz") == "state" and err(S.moderate, None, "hide") == "gone", "moderar lo que no existe")

# ------------------------------------------------------------------------------------------------ nada personal en disco
fresh("d5")
r = pub("Privado", "203.0.113.77", nick="Pepe", d=var(1))
for w, y in (("open", None), ("like", None), ("report", "spam")):
    S.bump(r["id"], w, "203.0.113.77", y)
S.flush()
t = disk()
import hashlib  # noqa: E402
salt = json.load(open(community.DATA + "/shared/day.json"))["salt"]
chk("203.0.113" not in t and r["key"] not in t and KEY not in t and hashlib.sha256(b"203.0.113.77").hexdigest()[:12] not in t and hashlib.sha256((salt + "\0" + "203.0.113.77").encode()).hexdigest()[:12] not in t, "ni la dirección, ni la llave, ni la clave")
who = S._who("203.0.113.77")
chk(who in t and who not in open(S._file(r["id"])).read() and who not in open(community.DATA + "/shared/counts.json").read(), "la huella sólo está en day.json")
now[0] += 86400
S.tidy()
chk(who not in disk() and not S._M.day["pub"], "al cambiar de día se borran las huellas")
S.bump(r["id"], "open", "203.0.113.77")
S.flush()
now[0] += 86400
S._M.dir, S._M.day = None, None
S.tidy()
chk(not os.path.exists(community.DATA + "/shared/day.json"), "también si el servidor durmió y nadie abrió la comunidad")
os.environ["MECH3D_STATS_KEY"] = ""
fresh("d6")
S._M.day = None
r = pub("Sin clave", "203.0.113.77", d=var(1))
S.bump(r["id"], "like", "203.0.113.77")
S.flush()
chk(not os.path.exists(community.DATA + "/shared/day.json") and os.path.exists(community.DATA + "/shared/counts.json"), "sin clave, las huellas no llegan al disco")
os.environ["MECH3D_STATS_KEY"] = KEY
S._M.day = None

# ------------------------------------------------------------------------------------------------ archivos dañados, disco, lleno, muchos a la vez
fresh("d7")
good_ids = [pub(f"Bueno {chr(65 + k)}", f"13.0.{k}.1", d=var(k))["id"] for k in range(4)]
S.bump(good_ids[1], "like", "1")
S.flush()
P = community.DATA + "/shared/p/"
open(P + good_ids[0] + ".json", "w").write('{"v":1,"id":"' + good_ids[0])
open(P + "aaaaaaaaaa.json", "w").write("[]")
open(P + "bbbbbbbbbb.json", "wb").write(b"\xff\xfe\x00")
open(P + "cccccccccc.json", "w").write(json.dumps({"id": "cccccccccc", "name": 5}))
evil = json.load(open(P + good_ids[3] + ".json"))
evil["id"], evil["design"]["paint"] = "eeeeeeeeee", {"c1": X}
open(P + "eeeeeeeeee.json", "w").write(json.dumps(evil))
open(P + "dddddddddd.json", "w").write("[" * 100000)
open(P + good_ids[2] + ".json.tmp", "w").write('{"v":')
open(community.DATA + "/shared/day.json", "w").write('{"d":5}')
S._M.dir, S._M.day = None, None
chk(lst()["total"] == 3 and not os.path.exists(P + good_ids[2] + ".json.tmp") and os.path.exists(P + good_ids[0] + ".json"), "archivos rotos: se saltan y el resto sigue")
chk(lst(sort="top")["items"][0]["likes"] == 1 and err(pub, "Sigue", "13.1.1.1", d=var(9)) is None, "y se puede seguir publicando")
S.flush()
open(community.DATA + "/shared/counts.json", "w").write("{{{")
S._M.dir, S._M.day = None, None
chk(lst()["total"] == 4, "contadores rotos: no se pierde ningún avión")
real, files = os.replace, set(os.listdir(P))


def nospace(*a):
    raise OSError(28, "No space left on device")


S.os.replace = nospace
k = good_ids[1]
chk(err(pub, "No cabe", "13.1.1.2", d=var(10)) == "full" and set(os.listdir(P)) == files and lst()["total"] == 4, "disco lleno: se dice y no queda nada a medias")
chk(not S._today()["pub"].get(S._who("13.1.1.2")), "y ese intento no gasta el límite")
S.moderate(k, "hide")
S.flush()
chk(lst()["total"] == 3, "con el disco lleno también se puede ocultar")
S.os.replace = real
S.tidy()
S._M.dir = None
chk(lst()["total"] == 3 and json.load(open(P + k + ".json"))["status"] == "hidden", "y se guarda en cuanto hay sitio")
if os.getuid():
    ro = os.path.join(TMP, "solo-leer")
    os.makedirs(ro)
    os.chmod(ro, 0o500)
    S.flush()
    community.DATA = ro
    chk(err(pub, "Sin permiso", d=var(1)) == "full" and lst()["total"] == 0, "carpeta sin permiso")
    S.flush()
    S.tidy()
    os.chmod(ro, 0o700)
fresh("d8")
S.MAX = 6
six = [pub(f"Lleno {chr(65 + k)}", f"14.0.{k}.1", d=var(k)) for k in range(6)]
chk(err(pub, "Uno más", "14.1.0.1", d=var(20)) == "full" and lst()["total"] == 6, "lleno: no se admite más y no desaparece ninguno")
S.moderate(six[0]["id"], "delete")
chk(err(pub, "Ahora sí", "14.1.0.2", d=var(21)) is None and lst()["total"] == 6 and not os.path.exists(S._file(six[0]["id"])), "se vacía antes la papelera")
S.MAX = 2000
fresh("d9")
S.ALL_DAY = 10_000
with cf.ThreadPoolExecutor(24) as ex:
    R = list(ex.map(lambda k: err(pub, f"A la vez {k}", f"15.{k // 200}.{k % 200}.1", d=var(k)), range(240)))
    i = lst()["items"][0]["id"]
    list(ex.map(lambda k: (S.bump(i, "open", f"16.0.{k}.1"), S.bump(i, "like", f"16.0.{k}.1"), lst(sort="top"), S.flush() if k % 20 == 0 else 0), range(200)))
    one = list(ex.map(lambda k: err(pub, "El mismo", "17.0.0.1", d=var(999)), range(12)))
chk(R == [None] * 240 and one.count(None) == 1, "240 publicaciones a la vez y un doble clic")
restart()
t = lst(sort="top")
chk(t["total"] == 241 and t["items"][0]["opens"] == t["items"][0]["likes"] == 200, "no se pierde ni un número")
S.ALL_DAY = 80
fresh("d10")
os.makedirs(community.DATA + "/shared/p")
rec = json.load(open(glob.glob(os.path.join(TMP, "d9/shared/p/*.json"))[0]))
for k in range(2000):
    q = "".join("abcdefghijklmnopqrstuvwxyz234567"[(k >> s) & 31] for s in (0, 5, 10)) + "zzzzzzz"
    open(f"{community.DATA}/shared/p/{q}.json", "w").write(json.dumps({**rec, "id": q}))
t0 = time.perf_counter()
k = lst()["total"]
t1 = time.perf_counter()
S._changed()
lst(sort="top")
t2 = time.perf_counter()
chk(k == 2000 and t1 - t0 < 3 and t2 - t1 < 0.2, "con 2000 aviones")
print(f"  2000 aviones: primera carga {(t1 - t0) * 1000:.0f} ms, rehacer una página {(t2 - t1) * 1000:.0f} ms, en memoria {sum(len(r['raw']) for r in S._M.items.values()) / 1e6:.1f} MB de diseños")

# ------------------------------------------------------------------------------------------------ por HTTP, con la web de verdad
port = next(p for p in range(8199, 8202) if socket.socket().connect_ex(("127.0.0.1", p)))
live = []


def serve(data, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("MECH3D_")}
    e.update(MECH3D_WORK=os.path.join(TMP, "work"), MECH3D_DATA=data, MECH3D_STATS_KEY=KEY, MECH3D_TRUST_PROXY="1", PYTHONDONTWRITEBYTECODE="1", HOST="127.0.0.1", PORT=str(port), **env)
    p = subprocess.Popen(["nice", "-n", "10", sys.executable, "-m", "app.public"], cwd=WEB, env=e, stdout=open(TMP + "/log.txt", "a"), stderr=subprocess.STDOUT)
    live.append(p)
    for _ in range(150):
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


def req(m, path, o=None, ip="20.0.0.1", **h):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request(m, path, None if o is None else o if isinstance(o, bytes) else json.dumps(o), {"x-real-ip": ip, "content-type": "application/json", **{k.replace("_", "-"): v for k, v in h.items()}})
    r = c.getresponse()
    b = r.read()
    c.close()
    if r.headers.get("content-encoding") == "gzip":
        b = gzip.decompress(b)
    try:
        j = json.loads(b)
    except ValueError:
        j = b.decode("utf-8", "replace")
    return r.status, j, r.headers


A, D = "/api/plane/shared", os.path.join(TMP, "web-datos")
try:
    p = serve(D)
    page = req("GET", "/workshop")[1]
    chk('window.M3D_SHARED={"approve":false}' in page and "plane/shared.js" in page, "la página lleva la comunidad")
    s, j, h = req("GET", A, accept_encoding="gzip")
    chk(s == 200 and j == {"items": [], "page": 0, "more": False, "total": 0} and "max-age=30" in h["cache-control"], "lista vacía")
    s, r, h = req("POST", A, {"name": "Red Baron Jr", "nick": "SkyFan", "state": "flew", "design": var(1), "site": ""})
    chk(s == 201 and set(r) == {"id", "key", "status", "item"} and set(r["item"]) == set("id name nick state method type span at opens likes from design".split()) and h["cache-control"] == "no-store", "publicar por HTTP")
    i, key = r["id"], r["key"]
    s, j, h = req("GET", A + "?sort=top&method=print3d&state=flew&page=0", ip="20.0.0.2")
    chk(j["items"] == [r["item"]], "otra persona lo ve")
    chk(req("GET", A, if_none_match=req("GET", A)[2]["etag"])[0] == 304 and req("GET", A + "?page=../../x&sort=%00&method[]=1")[0] == 200, "ETag y parámetros raros")
    chk(req("GET", f"{A}/{i}")[1] == r["item"] and req("GET", A + "/zzzzzzzzzz")[1]["code"] == "gone" and req("GET", A + "/..%2f..%2fetc")[0] == 404, "uno por su dirección")
    s, _, h = req("GET", "/p/" + i)
    chk(s == 302 and h["location"] == "/workshop#a=" + i and req("GET", "/p/%0d%0aSet-Cookie:x")[2]["location"] == "/", "/p/<id>")
    chk([req("POST", f"{A}/{i}/{w}", {}, ip="20.0.0.3")[0] for w in ("open", "like", "like")] == [204] * 3 and [req("GET", f"{A}/{i}")[1][k] for k in ("opens", "likes")] == [1, 1], "abrir y me gusta")
    s, j, _ = req("POST", A, {"name": "ab", "state": "idea", "design": var(2)}, x_lang="es")
    chk(s == 422 and j == {"detail": "Ponle un nombre de 3 a 40 letras.", "code": "name", "field": "name"}, "errores en español y con su campo")
    chk(req("POST", A, {"name": rude[0] + " plane", "state": "idea", "design": var(2)})[1]["code"] == "words", "nombre vetado")
    chk([req("POST", A, b, ip="20.0.0.9")[0] for b in (b"{", b"[]", b"\xff", b'{"a":NaN}', b"[" * 30000, b"x" * 50_000)] == [400] * 5 + [413], "cuerpos rotos o enormes")
    chk(req("POST", A, {}, sec_fetch_site="cross-site")[0] == 403 and req("GET", A, sec_fetch_site="cross-site")[0] == 403 and req("POST", A, {}, content_type="text/plain")[0] == 415, "desde otra web, no")
    for k in (2, 3):
        req("POST", A, {"name": f"Avión {k}", "state": "idea", "design": var(k)})
    s, j, h = req("POST", A, {"name": "Cuarto", "state": "idea", "design": var(4)})
    chk(s == 429 and j["code"] == "rate" and int(h["retry-after"]) > 60, "límite con Retry-After")
    chk(req("POST", f"{A}/{i}/delete", {"key": "x"})[0] == 403 and req("POST", f"{A}/{i}/state", {"key": key, "state": "done"})[1]["item"]["state"] == "done" and req("POST", f"{A}/{i}/zzz", {})[0] == 404, "llave por HTTP")
    chk([x["status"] for x in req("POST", A + "/mine", {"items": [{"id": i, "key": key}, {"id": i, "key": "x"}, {"id": "../x"}, 5]})[1]["items"]] == ["live", "gone"], "Mis aviones")
    AU = {"authorization": "Bearer " + KEY}
    chk(req("GET", A + "/admin")[0] == 401 and req("POST", A + "/admin", {"id": i, "do": "delete"}, authorization="Bearer mala")[0] == 401 and req("GET", f"{A}/{i}")[0] == 200, "moderar sin clave, no")
    for k in range(3):
        req("POST", f"{A}/{i}/report", {"why": "rude"}, ip=f"21.0.0.{k}")
    j = req("GET", A + "/admin?show=review", **AU)[1]
    chk(req("GET", f"{A}/{i}")[0] == 404 and [x["id"] for x in j["items"]] == [i] and j["items"][0]["why"] == "reports" and j["max"] == 2000, "tres avisos lo ocultan y sale en el panel")
    chk(req("POST", A + "/admin", {"id": i, "do": "restore"}, **AU)[1]["status"] == "live" and req("GET", f"{A}/{i}")[0] == 200, "restaurar por HTTP")
    chk([req("GET", A + "/admin", ip="22.0.0.1", authorization="Bearer x")[0] for _ in range(12)].count(429) >= 3, "quien prueba claves se frena")
    s, j, h = req("GET", "/stats/comunidad")
    js = re.search(r'src="([^"]+shared_admin\.js)"', j)[1]
    chk(s == 200 and "Red Baron" not in j and "script-src 'self'" in h["content-security-policy"] and req("GET", js)[0] == 200, "página de moderación, sin datos")
    chk("/stats/comunidad" in req("GET", "/stats")[1], "enlace en /stats")
    for e in ("see", "pub", "zzz"):
        req("POST", "/api/plane/seen", {"e": "hub", "v": e}, user_agent="Mozilla/5.0 Firefox/130")
    g = req("GET", "/api/plane/stats?days=1", **AU)[1]["days"][-1]["p"]
    chk(g.get("hub.see") == 1 and g.get("hub.pub") == 1 and "hub.zzz" not in g and "hub" not in g, "contador «hub»")
    with cf.ThreadPoolExecutor(16) as ex:
        t0 = time.perf_counter()
        R = list(ex.map(lambda k: req("GET", A, ip=f"23.0.{k}.1", accept_encoding="gzip")[0] if k % 4 else req("POST", A, {"name": f"Junto {k}", "state": "idea", "design": var(100 + k)}, ip=f"23.0.{k}.1")[0], range(240)))
    chk(R.count(200) == 180 and R.count(201) == 60, f"240 peticiones a la vez en {time.perf_counter() - t0:.1f} s")
    stop(p)
    chk("Traceback" not in open(TMP + "/log.txt").read(), "registro sin errores")
    t = "\n".join(open(f, encoding="utf-8").read() for f in glob.glob(D + "/**", recursive=True) if os.path.isfile(f)) + open(TMP + "/log.txt").read()
    chk(not re.search(r"(?<![\d.])(20\.0\.0|21\.0\.0|23\.0\.\d+)\.\d+", t) and key not in t, "ninguna dirección ni llave en el disco ni en el registro")
    p = serve(D, MECH3D_SHARED_APPROVE="1")
    j = req("GET", f"{A}/{i}")[1]
    chk((j["opens"], j["likes"], j["state"]) == (1, 1, "done") and req("GET", A)[1]["total"] == 63, "tras reiniciar está todo")
    s, r, _ = req("POST", A, {"name": "Espera", "state": "idea", "design": var(999)}, ip="24.0.0.1")
    chk(s == 201 and r["status"] == "waiting" and req("GET", f"{A}/{r['id']}")[0] == 404 and req("GET", A)[1]["total"] == 63 and '"approve":true' in req("GET", "/workshop")[1], "con aprobación previa no se ve")
    chk(req("POST", A + "/mine", {"items": [{"id": r["id"], "key": r["key"]}]})[1]["items"][0]["status"] == "waiting", "su autor sabe que espera")
    req("POST", A + "/admin", {"id": r["id"], "do": "restore"}, **AU)
    chk(req("GET", f"{A}/{r['id']}")[0] == 200, "aprobado")
    stop(p)
    files = sorted(glob.glob(D + "/shared/p/*"))
    p = serve(D, MECH3D_SHARED="0")
    page = req("GET", "/workshop")[1]
    chk("M3D_SHARED" not in page and "plane/shared.js" not in page, "apagado: la página como hoy")
    chk([req("GET", x)[0] for x in (A, f"{A}/{i}", A + "/admin", "/stats/comunidad")] == [404] * 4 and req("POST", A, {"name": "Nada"})[0] == 404 and req("GET", "/p/" + i)[2]["location"] == "/", "apagado: sin rutas")
    stop(p)
    chk(sorted(glob.glob(D + "/shared/p/*")) == files, "apagado: los archivos no se tocan")
finally:
    for p in list(live):
        p.kill()
        p.wait()
print(f"{ok} bien, {bad} mal")
sys.exit(bool(bad))
