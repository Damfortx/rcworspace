"""Añade (o rehace) UN avión en la página de inicio, sin tocar los demás: P.json, S.json, facts.json y app/static/plane/home/avion/<id>.bin.
Uso, con un servidor del taller propio en marcha:  .venv/bin/python docs/avion/home/gen/un_avion.py PUERTO id "#colorDeFondo"   y luego  node docs/avion/home/build.mjs
Mismos pasos que ext2.py, data.py y bake.mjs. Necesita g++ (vis.cpp). Las piezas y las hojas las repasa después facts.mjs, cuando estén en deploy/ready."""
import ast, json, os, re, shutil, subprocess, sys, tempfile, urllib.request

H = os.path.dirname(os.path.abspath(__file__)); HOME = os.path.dirname(H); ROOT = os.path.abspath(os.path.join(H, "../../../.."))
sys.path.insert(0, os.path.join(ROOT, "docs/avion/tests"))
from ui_cdp import Page

port, tid, color = sys.argv[1:4]
src = open(os.path.join(H, "ext2.py"), encoding="utf-8").read()
js1, js2 = (ast.literal_eval('"""' + q + '"""') for q in re.findall(r'p\.js\("""(.*?)"""', src, re.S)[:2])
T = tempfile.mkdtemp(prefix="portada-"); os.makedirs(T + "/t/raw"); os.makedirs(T + "/m")
p = Page(f"http://127.0.0.1:{port}/avion", 900, 600, lang="en", ui="full")
try:
    p.js(js1); p.wait("X.st.pending()===0", 60)
    r = p.js(js2 % json.dumps(tid))
    d = p.js(f"return plane.gallery.model({json.dumps(tid)})")
    grams = p.js(f"const {{SZ, st}} = X, id = {json.dumps(tid)}, t = SZ.TYPES.find((q) => q.id === id), c = {{getAf: (a) => st.res(a)}}; return SZ.summary(SZ.makeDesign(id, t.span.def, {{bed: [220, 220, 250]}}, c), t, c).numbers.printed_g")
finally:
    p.close()
json.dump(r, open(f"{T}/t/raw/{tid}.json", "w"))
# siluetas y ficha: las mismas funciones de data.py
code = open(os.path.join(H, "data.py"), encoding="utf-8").read()
g = {"re": re, "json": json}; exec(code[code.index("SCH=["):code.index("P=[];S={}")], g)
pt, L = r["paint"], []
vb = [round(float(x)) for x in re.search(r'viewBox="([^"]+)"', r["top"]).group(1).split()]
for m in re.finditer(r'<path class="p-([\w-]+)" d="([^"]+)" fill="([^"]+)"', r["top"]):
    k, q, f = m.groups()
    sl = "p" if k == "prop" else "d" if "dark" in f else "g" if "glass" in f else "a" if f == pt["c1"] else "b" if f == pt["c2"] else "c" if f == pt["c3"] else "a"
    L.append(("A" if sl == "a" and k in ("wing", "wing2", "wing3", "htail") else sl) + g["path"](q))
en = json.load(open(ROOT + "/app/static/plane/data/i18n/en.json", encoding="utf-8")); ok = json.load(open(ROOT + "/app/static/plane/data/balsa.json"))["types_ok"]; sp = r["span"]
row = [tid, en.get(r["name"], r["name"]), r["name"], r["cat"], "gbyr".index(r["lvl"]), sp["min"], sp["def"], sp["max"], [pt["c1"], pt["c2"], pt["c3"]], g["SCH"].index(pt.get("scheme", "solid")), color, 1 if tid in ok else 0]
order = [t["id"] for t in json.load(open(ROOT + "/app/static/plane/data/types.json", encoding="utf-8"))["types"]]
P, S, F = (json.load(open(f"{HOME}/{n}.json", encoding="utf-8")) for n in ("P", "S", "facts"))
P = sorted([q for q in P if q[0] != tid] + [row], key=lambda q: order.index(q[0])); S[tid] = [vb, L]
# piezas, planchas y hojas: del mismo servidor
def ask(path, body):
    q = urllib.request.Request(f"http://127.0.0.1:{port}/api/plane{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(q, timeout=600).read()
o = {"pieces": r["pieces"], "g": round(grams)}
for k, page, sheet in (("US", "Letter", [508, 762]), ("A4", "A4", [500, 700])):
    b = dict(d, build={"method": "foamboard"}, foam={**(d.get("foam") or {}), "wing_method": "auto", "thickness": 5, "paper": True, "spar": "foam_box", "sheet": sheet, "page": page})
    o["sheets" + k] = len(json.loads(ask("/foam", b))["sheets"]); o["pages" + k] = max(int(v) for v in re.findall(rb"/Count (\d+)", ask(f"/foam/pdf?page={page}", b)))
F[tid] = o
# malla 3D
for n in ("bake.mjs", "vis.cpp"): shutil.copy(f"{H}/{n}", T + "/t/")
shutil.copytree(H + "/mo", T + "/t/mo"); subprocess.run(["g++", "-O2", "-fopenmp", "-o", "vis", "vis.cpp"], cwd=T + "/t", check=True)
print(subprocess.run(["node", "bake.mjs", tid], cwd=T + "/t", check=True, capture_output=True, text=True).stdout)
shutil.copy(f"{T}/m/{tid}.bin", f"{ROOT}/app/static/plane/home/avion/{tid}.bin")
W = lambda n, v, **k: open(f"{HOME}/{n}.json", "w", encoding="utf-8").write(json.dumps(v, **k))
W("P", P, ensure_ascii=False, separators=(",", ":")); W("S", S, separators=(",", ":")); W("facts", F)
shutil.rmtree(T); print(row, len(L), "trazos", o)
