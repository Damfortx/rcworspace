"""BALSA: la muestra de §4.3 (docs/avion/tests/balsa/muestra.json) es completa, está bien formada y encaja en 3D; y las rutas contestan.
`.venv/bin/python docs/avion/tests/test_balsa_muestra.py [dibujo.png]`"""
import json, os, sys, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "docs", "avion", "tests", "balsa")]
import numpy as np  # noqa: E402
from mech3d import balsa_geo as geo  # noqa: E402

J = json.load(open(os.path.join(ROOT, "docs", "avion", "tests", "balsa", "muestra.json"), encoding="utf-8"))
bad = []


def ok(c, what):
    if not c:
        bad.append(what)
        print("  MAL", what)


def simple(P):
    """Lados que se cruzan (cuenta), sin contar los vecinos."""
    P = np.asarray(P, float)
    A, B = P, np.roll(P, -1, 0)
    r = B - A
    n, hits = len(P), 0
    X = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    for i in range(n - 2):
        j = np.arange(i + 2, n - (i == 0))
        d = X(r[i], r[j])
        with np.errstate(divide="ignore", invalid="ignore"):
            t, u = X(A[j] - A[i], r[j]) / d, X(A[j] - A[i], np.broadcast_to(r[i], r[j].shape)) / d
        hits += int(((t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)).sum())
    return hits


for k in ("version", "name", "type", "support", "balsa", "hash", "sheets", "parts", "sticks", "joints", "summary", "warnings", "warnings_detail", "line_types", "model3d"):
    ok(k in J, f"falta {k}")
ids = {p["id"]: p for p in J["parts"]}
SI = {s["id"] for s in J["sticks"]}
ok(len(ids) == len(J["parts"]) and sorted(p["num"] for p in J["parts"]) == list(range(1, len(ids) + 1)), "ids y números")
g = [p["group"] for p in J["parts"]]
ok(g.count("rib") >= 3 and "web" in ids and any(i.startswith("web_pack") for i in ids) and "rod_1" in SI and g.count("former") >= 2 and "side" in ids, "lo pedido en §12")
ok(ids["web"]["pieces"] == ["a", "b"], "el alma va partida en a y b")
jid = {j["id"] for j in J["joints"]}
ok(len(jid) == len(J["joints"]), "uniones repetidas")
for j in J["joints"]:
    ok(j["kind"] in geo.JOINTS and j["glue"] in geo.GLUES, j["id"])
    for s in "ab":
        q = j[s]
        ok(q["part"] in SI or any(f["id"] == q["feat"] for f in ids[q["part"]]["feats"]), f"{j['id']}: {q}")
for p in J["parts"]:
    ok(geo.area(p["outline"]) > 0 and all(geo.area(h) < 0 for h in p["holes"]), f"{p['id']}: sentido")
    L = np.hypot(*(np.roll(p["outline"], -1, 0) - np.array(p["outline"])).T)
    ok(L.min() >= 0.0199, f"{p['id']}: lado de {L.min():.3f}")
    for C in [p["outline"], *p["holes"]]:
        ok(not simple(C), f"{p['id']}: contorno cruzado")
    for h in p["holes"]:
        ok(geo.inside(h, p["outline"]).all(), f"{p['id']}: agujero fuera")
    for f in p["feats"]:
        ok(f["joint"] in jid and f["mate"], f"{p['id']}.{f['id']} huérfana")
        if f["kind"] in ("slot", "tab", "notch", "hole"):         # ancho medido en el dibujo, no en w
            q = np.array(f["pts"])
            ok(min(abs(np.ptp(q[:, i]) - f["w"]) for i in (0, 1)) < 0.08, f"{p['id']}.{f['id']}: ancho {np.ptp(q, axis=0)} ≠ {f['w']}")
# --- planchas: todas las copias, dentro del margen, separadas y con su veta
seen = {}
for s in J["sheets"]:
    B = []
    for q in s["parts"]:
        seen[(q["id"], q["piece"], q["mirror"])] = seen.get((q["id"], q["piece"], q["mirror"]), 0) + 1
        P = np.vstack([x["pts"] for x in q["paths"] if x["type"] == "cut"])
        ok(P.min() >= 2.99 and P[:, 0].max() <= s["w"] - 2.95 and P[:, 1].max() <= s["h"] - 2.95, f"plancha {s['index']}: {q['id']} se sale")
        ok(s["mat"] != "balsa" or q["rotation"] in (0, 180), f"{q['id']}: veta")
        ok((s["mat"], s["t"]) == (ids[q["id"]]["mat"], ids[q["id"]]["t"]), f"{q['id']}: madera")
        ok(np.allclose([P.min(0), P.max(0)], q["bbox"], atol=2e-3), f"{q['id']}: bbox")
        B.append(q["bbox"])
    for i in range(len(B)):
        for k in range(i):
            (a, c), (e, f) = B[i], B[k]
            ok(a[0] >= f[0] + 1.9 or e[0] >= c[0] + 1.9 or a[1] >= f[1] + 1.9 or e[1] >= c[1] + 1.9, f"plancha {s['index']}: piezas pegadas")
for p in J["parts"]:
    for pc in p["pieces"] or [""]:
        n = seen.get((p["id"], pc, False), 0) + seen.get((p["id"], pc, True), 0)
        ok(n == p["qty"] and (not p["mirror"] or seen.get((p["id"], pc, True)) == p["qty"] // 2), f"{p['id']}{pc}: {n} copias de {p['qty']}")

# --- en 3D, con las piezas de verdad del generador (mismas que el JSON)
import hacer_muestra as hm  # noqa: E402
m = hm.MODEL
fresh = json.loads(json.dumps(hm.pl))
ok(fresh == J, "muestra.json no es lo que da hacer_muestra.py: vuelve a ejecutarlo")
for p in m.parts:                                                # partidas y vueltas a juntar = la pieza entera
    if p.pieces:
        a = sum(abs(geo.area(q[1])) for q in p.pieces)
        ok(abs(a - abs(geo.area(p.out))) < 1e-3 * a, f"{p.id}: los trozos suman {a:.0f}")
        for _, o, _, mk in p.pieces:
            for q, _c in mk:
                ok(geo.inside(np.mean(q, 0)[None] + (0, 0.05), o)[0] or geo.inside(np.mean(q, 0)[None] - (0, 0.05), o)[0], f"{p.id}: marca fuera de su trozo")
                ok(q[:, 0].min() >= o[:, 0].min() - 1e-6 and q[:, 0].max() <= o[:, 0].max() + 1e-6, f"{p.id}: el corte parte un pie")
web = m.part("web")
Mw = web.place[0][1]
worst = 0
for j in J["joints"]:
    if j["kind"] == "cross":
        r = m.part(j["a"]["part"])
        A, B = np.array(r.get(j["a"]["feat"]).pts), np.array(web.get(j["b"]["feat"]).pts)
        up = lambda M, q: geo.at(M, [[q[0], q[1], 0]])[0]
        za, zb = up(r.place[0][1], A[1] * (.5, 1) + A[2] * (.5, 0)), up(Mw, B[1] * (.5, 1) + B[2] * (.5, 0))
        n = np.array([0, -hm.P.sin, hm.P.cos])                   # los dos fondos, a la misma altura
        worst = max(worst, abs((za - zb) @ n))
ok(worst < 0.05, f"peine: los fondos se separan {worst:.3f} mm")
deep, pairs = 0, 0
P = [p for p in m.parts if p.frames]
S = {p.id: p.sols[0] for p in P}
pts = {}
for p in P:
    s = S[p.id].sample(3.0, 0.1)
    pts[p.id] = (s, s.min(0), s.max(0))
for p in P:
    for q in P:
        if p is q or (pts[p.id][1] > pts[q.id][2]).any() or (pts[q.id][1] > pts[p.id][2]).any():
            continue
        pairs += 1
        k = int(S[p.id].inside(pts[q.id][0], 0.1).sum())
        if k:
            deep += k
            print("  se meten", p.id, q.id, k)
ok(not deep, "piezas metidas una en otra más de 0,1 mm")
for s in m.sticks:
    if s.id.startswith("rod"):                                   # la varilla cruza R0, R1 y Rv, dentro del agujero
        a, c = s.P
        T = np.linspace(0, 1, 800)[:, None]
        for i in ["rib_0"] + [r for r, q in hm.RIBS[:hm.RV + 1]]:
            L = m.part(i)
            Q = S[i].m.inv(a + (c - a) * T)
            Q = Q[(Q[:, 2] > 0) & (Q[:, 2] < L.tr) & ((a + (c - a) * T)[:, 1] > 0)]
            H = L.holes[int(s.id[-1]) - 1]
            from mech3d import aircraft as ac
            dd = ac._seg_dist(Q[:, :2], H, np.roll(H, -1, 0))
            ok(len(Q) and geo.inside(Q[:, :2], H).all() and dd.min() >= s.d / 2, f"{s.id} en {i}: holgura {dd.min() - s.d / 2:.2f}")
        for i in ("web", "web_pack_1", "web_pack_2"):             # y no toca el alma ni sus refuerzos
            for q in m.part(i).sols:
                ok(not q.inside(s.P[0] + (s.P[1] - s.P[0]) * T, -s.d / 2 + 0.05).any(), f"{s.id} se mete en {i}")
mb = os.path.getsize(os.path.join(ROOT, "docs/avion/tests/balsa/muestra.json")) / 1e6
ok(mb < 3, f"{mb} MB")
V = np.array([v for q in J["model3d"] for v in q["mesh"]["v"]]).reshape(-1, 3)
print(f"{len(ids)} piezas, {len(jid)} uniones, {len(J['sheets'])} planchas, {mb:.2f} MB; peine a {worst:.3f} mm; {pairs} pares sin meterse; caja {V.min(0)} … {V.max(0)}")

# --- rutas
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.balsa_api import router  # noqa: E402
app = FastAPI()
app.include_router(router)
C = TestClient(app)
des = lambda t: json.load(open(os.path.join(ROOT, f"docs/avion/tests/designs/{t}.json"), encoding="utf-8"))["designs"]["def"]
t0 = time.time()
r = C.post("/api/plane/balsa", json=des("trainer"))
ok(r.status_code == 200 and r.json()["support"]["ok"], f"/balsa {r.status_code} {r.text[:200]}")
ok(set(r.json()) == set(J) and set(r.json()["summary"]) == set(J["summary"]), "la ruta y la muestra no tienen los mismos campos")
r = C.post("/api/plane/balsa", json=__import__("balsa_repaso").no_sale())
ok(r.status_code == 200 and not r.json()["support"]["ok"] and r.json()["sheets"] == [], "triplano con turbina: 200 con ok falso")
for u, no in (("fold", 409), ("svg", 409), ("dxf?kind=test", 409), ("pdf?kind=templates&page=A4", 409)):
    ok(C.post(f"/api/plane/balsa/{u}", json=__import__("balsa_repaso").no_sale()).status_code == no, f"/{u} con un avión que no sale")
    r = C.post(f"/api/plane/balsa/{u}", json=des("trainer"))
    ok(r.status_code in (200, 501), f"/{u}: {r.status_code} {r.text[:200]}")
ok(C.post("/api/plane/balsa/svg?kind=otra", json=des("trainer")).status_code == 400 and C.post("/api/plane/balsa", json={"wing": 3}).status_code in (200, 400), "peticiones raras")
print(f"rutas: {time.time() - t0:.1f} s")

if len(sys.argv) > 1 and sys.argv[1].endswith(".png"):            # dibujo para mirarla: la estructura y las planchas
    from PIL import Image, ImageDraw
    COL = {"b_ply": "#a5672a", "b_birch": "#805020", "b_balsa": "#5577aa", "b_skin": "#c9c3a8", "b_pine": "#dd3333", "b_rod": "#000000", "b_ctrl": "#e08020"}
    im = Image.new("RGB", (1700, 760 + 330 * ((len(J["sheets"]) + 4) // 5)), "white")
    dr = ImageDraw.Draw(im)
    a, e = np.radians(35), np.radians(40)
    pr = lambda q: np.c_[q[..., 0] * np.cos(a) + q[..., 1] * np.sin(a), (q[..., 1] * np.cos(a) - q[..., 0] * np.sin(a)) * np.sin(e) + q[..., 2] * np.cos(e)]
    W2 = pr(V)
    k, lo = min(1600 / np.ptp(W2[:, 0]), 700 / np.ptp(W2[:, 1])), W2.min(0)
    for q in J["model3d"]:
        for g_ in np.array(q["e"]).reshape(-1, 2, 3):
            c = (pr(g_) - lo) * k
            dr.line([(30 + c[0][0], 740 - c[0][1]), (30 + c[1][0], 740 - c[1][1])], fill=COL.get(q["group"], "#888888"))
    for i, s in enumerate(J["sheets"]):
        ox, oy, k = 10 + 338 * (i % 5), 760 + 330 * (i // 5), 1.0
        T = lambda q: [(ox + x * k, oy + 14 + (s["h"] - y) * k) for x, y in q]
        dr.rectangle([ox, oy + 14, ox + s["w"], oy + 14 + s["h"]], outline="#cccccc")
        dr.text((ox, oy), s["label"], fill="black")
        for q in s["parts"]:
            for x in q["paths"]:
                if x["type"] == "text":
                    dr.text(T(x["pts"])[0], x["text"], fill="green", anchor="mm")
                else:
                    dr.line(T(x["pts"] + (x["pts"][:1] if x.get("closed") else [])), fill={"cut": "blue" if x.get("hole") else "red", "engrave": "black", "ref": "#cccccc"}[x["type"]])
    im.save(sys.argv[1])
print("TODO BIEN" if not bad else f"{len(bad)} FALLOS")
sys.exit(bool(bad))
