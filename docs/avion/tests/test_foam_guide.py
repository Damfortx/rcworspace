"""Prueba de la guía de armado en PDF (mech3d/foam_guide.py, POST /api/plane/foam/guide).
Uso (desde la raíz del proyecto, con .venv/bin/python):
  test_foam_guide.py geo                      dibujo: líneas ocultas contra rayos exactos, sentido de las flechas, corte de canto
  test_foam_guide.py types [i/n | nombres]    los tipos de docs/avion/tests/designs (min, def, max): números, letras, páginas
  test_foam_guide.py classic [i/n]            plantillas clásicas y métodos v1/v2 (carpeta: plantillas del servidor)
  test_foam_guide.py api PUERTO               la ruta: A4, Carta, otros tamaños, errores
  test_foam_guide.py ui URL [CARPETA_FOTOS]    los dos botones de la página con ratón de verdad (Planos y «Armar paso a paso»)
  test_foam_guide.py mutants                  errores puestos a propósito: tienen que saltar"""
import json, math, os, re, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import numpy as np  # noqa: E402

from mech3d import foam_fold as ff, foam_guide as fg, foamboard as fb  # noqa: E402

ok = bad = 0
quiet = False


def chk(c, msg):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        if not quiet:
            print("  ✗", msg, flush=True)
    return bool(c)


# ------------------------------------------------------------------------------------------------------------ PDF
def pages(pdf):
    """Contenido de cada página (texto PDF) y comprobación de la tabla de objetos."""
    x = int(re.search(rb"startxref\n(\d+)\n", pdf).group(1))
    n = int(re.match(rb"xref\n0 (\d+)\n", pdf[x:]).group(1))
    rows = pdf[x:].split(b"\n")[3:2 + n]
    good = all(pdf[int(r[:10]):].startswith(b"%d 0 obj\n" % (i + 1)) for i, r in enumerate(rows))
    obj = {i + 1: pdf[int(r[:10]):] for i, r in enumerate(rows)}
    out = []
    for k in re.search(rb"/Kids \[(.*?)\]", obj[2]).group(1).split(b" 0 R"):
        if k.strip():
            c = int(re.search(rb"/Contents (\d+) 0 R", obj[int(k)]).group(1))
            m = re.match(rb"\d+ 0 obj\n<<.*?/Length (\d+) .*?stream\n", obj[c], re.S)
            out.append(zlib.decompress(obj[c][m.end():m.end() + int(m.group(1))]))
    return out, good


def texts(page):
    """[(texto, tamaño mm, x mm, y mm, color)] de una página."""
    out = []
    for m in re.finditer(rb"BT ([\d.]+ [\d.]+ [\d.]+) rg /F(\d) ([\d.]+) Tf (\S+) (\S+) (\S+) (\S+) (\S+) (\S+) Tm \(((?:\\.|[^\\)])*)\) Tj", page):
        s = re.sub(rb"\\(.)", rb"\1", m.group(10)).decode("cp1252")
        out.append((s, float(m.group(3)) / fb.PT, float(m.group(8)) / fb.PT, float(m.group(9)) / fb.PT, m.group(1).decode()))
    return out


def norm(s):
    return fb._pdf_str(s).replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\").decode("cp1252")


# ------------------------------------------------------------------------------------------------------------ dibujo
class Rays:
    """Caras exactas de una escena, para tirar rayos sin mapa de profundidad (par-impar en el plano de cada polígono)."""

    def __init__(self, geos, cam):
        self.f, self.cam, self.P = cam[2], cam, []
        for g in geos:
            o = np.argsort(g.pp, kind="stable")
            for i, idx in enumerate(np.split(o, np.cumsum(np.bincount(g.pp, minlength=len(g.pn)))[:-1])):
                n = g.pn[i]
                if n @ self.f <= -2e-3:
                    self.P.append((n, g.V[g.pe[idx, 0]], g.V[g.pe[idx, 1]]))
        B = [np.vstack([a, b]) @ cam[:2].T for _, a, b in self.P]
        self.lo, self.hi = np.array([b.min(0) for b in B]), np.array([b.max(0) for b in B])

    def hidden(self, P, eps):
        q = self.cam[:2] @ P
        for i in np.where((self.lo <= q).all(1) & (self.hi >= q).all(1))[0]:
            n, A, B = self.P[i]
            s = (n @ (A[0] - P)) / (n @ self.f)
            if s > -eps:
                continue
            X = P + self.f * s
            u = np.cross(n, [1, 0, 0] if abs(n[0]) < 0.8 else [0, 1, 0])
            u /= np.linalg.norm(u)
            v = np.cross(n, u)
            a, b = np.c_[(A - X) @ u, (A - X) @ v], np.c_[(B - X) @ u, (B - X) @ v]
            k = (a[:, 1] > 0) != (b[:, 1] > 0)
            if np.sum(a[k, 0] - a[k, 1] * (b[k, 0] - a[k, 0]) / (b[k, 1] - a[k, 1]) > 0) % 2:
                return True
        return False


def visibility(D, label, rng, n=3000):
    """Puntos al azar de las líneas de varias escenas: lo que la guía dibuja debe verse de verdad, y lo que calla debe estar tapado."""
    md = fg.Model(D)
    st = [s for s in md.steps if s["copies"]]
    miss = ghost = tot = 0
    for s in [st[i] for i in rng.choice(len(st), min(5, len(st)), replace=False)]:
        S = fg.StepScene(md, s)
        items = S.items()
        sc = fg.Scene(items)
        cam = fg.camera(float(rng.uniform(0, 360)), float(rng.uniform(-40, 40)))
        k, c = fg.fit(sc.V, cam, 110, 78)
        vw = fg.View(sc, cam, (0, 0, 116, 84), k, c)
        G = Rays([g for g, _, _ in items], cam)
        i = rng.integers(0, len(sc.la), n // 5)
        i = i[np.linalg.norm(sc.V[sc.la[i]] - sc.V[sc.lb[i]], axis=1) * k > 1.5]
        t = rng.uniform(0.1, 0.9, len(i))
        P = sc.V[sc.la[i]] * (1 - t)[:, None] + sc.V[sc.lb[i]] * t[:, None]
        q, t0, t1, *_ = vw.runs(sc.V[sc.la[i]], sc.V[sc.lb[i]])
        drawn = np.zeros(len(i), bool)
        for a, u, v in zip(q, t0, t1):
            drawn[a] |= u <= t[a] <= v
        px = 1.2 / (k * vw.ppm)                                       # tolerancia: algo más de un punto del mapa
        for m, X in enumerate(P):
            tot += 1
            near = [X + cam[0] * a * px + cam[1] * b * px for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, -.7), (.7, -.7), (-.7, .7))]
            H = [G.hidden(Y, fg.EPS) for Y in near]
            if drawn[m] and all(H):
                ghost += 1
            if not drawn[m] and not any(H) and not any(G.hidden(Y, fg.EPS * 0.6) for Y in near):
                miss += 1
    chk(ghost <= 0.004 * tot, f"{label}: {ghost} de {tot} puntos dibujados están tapados")
    chk(miss <= 0.012 * tot, f"{label}: {miss} de {tot} puntos visibles no se dibujan")
    return tot, ghost, miss


def arrows(D, label):
    """Cada flecha de giro acaba donde acaba de verdad la cara al doblarla; en espejo, también."""
    for p in D["parts"]:
        for h in fg._mains(p):
            for f0 in (0.0, 0.5):
                A, r = fg.fold_arrow(p, h, f0, 1.0, lambda _: f0)
                T0 = fg.pose(p, lambda _: f0)
                T1 = fg.pose(p, lambda q: 1.0 if q is h else f0)
                # el mismo punto material (quieto en la cara b), con el pliegue a f0 y a 1
                q = np.linalg.inv(T0[h["b"]]) @ [*A[0], 1.0]
                chk(np.linalg.norm((T1[h["b"]] @ q)[:3] - A[-1]) < 1e-6 and abs(q[2] - h["w"]) < 1e-6, f"{label} {p['id']} {h['id']}: la flecha no acaba donde la cara")
                # y el punto está del lado de la cara que gira, no de la que queda fija
                B = np.array(next(f for f in p["facets"] if f["id"] == h["b"])["outline"], float)
                d = np.subtract(h["q"], h["p"])
                m = np.array([-d[1], d[0]])
                chk(np.sum((B - h["p"]) @ m) * ((q[:2] - h["p"]) @ m) > 0, f"{label} {p['id']} {h['id']}: la flecha sale de la cara fija")
            if h["miter"] >= 10:                                      # se cierra hacia el corte: la cara sube (el corte está arriba)
                A, _ = fg.fold_arrow(p, h, 0.0, 0.5, lambda _: 0.0)
                chk(A[-1][2] > A[0][2] + 1, f"{label} {p['id']} {h['id']}: debería doblar hacia el corte")
        # dibujo sin doblar = contorno del plano; doblado = las mismas matrices que el taller
        T0, T1, F = fg.pose(p, lambda _: 0.0), fg.pose(p, lambda _: 1.0), ff.facet_mats(p)
        chk(all(np.allclose(T0[k], np.eye(4)) for k in T0), f"{label} {p['id']}: plana no es plana")
        chk(all(np.allclose(T1[k], F[k], atol=1e-9) for k in F), f"{label} {p['id']}: doblada distinta del taller")


def scenes(D, label):
    """En cada paso: lo nuevo se ve, vuelve a su sitio al quitar el desplazamiento y no se dibuja nada que aún no exista."""
    md = fg.Model(D)
    for s in md.steps:
        S = fg.StepScene(md, s)
        up = {i for i, c in md.C.items() if c["step"] <= s["n"]}
        ids = {i for _, _, i in S.items() if i in md.C} | {i for _, _, i in S.items(after=True) if i in md.C}
        chk(ids <= up, f"{label} paso {s['n']}: sale una pieza de un paso posterior {ids - up}")
        want = {i for i in s["copies"] if not md.C[i]["p"]["aux"]}
        chk(want <= {i for _, _, i in S.items(after=True)}, f"{label} paso {s['n']}: falta una pieza nueva en «Así queda»")
        for j in S.JF:
            chk({j["a"]["copy"], j["b"]["copy"]} <= set(S.show), f"{label} paso {s['n']}: la unión {j['letter']} no tiene sus dos piezas en el dibujo")
        for i, v in S.how.items():
            chk(abs(np.linalg.norm(v) - 1) < 0.02, f"{label} paso {s['n']}: dirección de {i}")


# ------------------------------------------------------------------------------------------------------------ la guía entera
def whole(raw, label, page="A4"):
    raw = {k: v for k, v in raw.items() if k != "radio"}
    D = json.loads(ff.fold_json(raw))
    pl = fb.plans(raw)
    t0 = time.process_time()
    pdf, _ = fg.guide(raw, page)
    dt = time.process_time() - t0
    P, good = pages(pdf)
    W, H = fb.PAGES[page]
    chk(good, f"{label}: tabla de objetos del PDF")
    chk(b"/MediaBox [0 0 %.3f %.3f]" % (W * fb.PT, H * fb.PT) in pdf, f"{label}: tamaño de hoja")
    T = [texts(p) for p in P]
    flat = [q for t in T for q in t]
    # nada fuera de la hoja
    out = [q[0] for q in flat if not (4 < q[2] < W - 4 and 4 < q[3] < H - 4) or q[2] + fb._tw(q[0], q[1]) > W - 5]
    chk(not out, f"{label}: textos fuera de la hoja {out[:3]}")
    chk(not any(re.search(rb"\bnan\b|\binf\b", re.sub(rb"\((\\.|[^\\)])*\)", b"", p)) for p in P), f"{label}: números raros en el PDF")
    # números y nombres de pieza = los de /foam
    chk({(p["num"], p["name"]) for p in D["parts"]} == {(p["num"], p["name"]) for p in pl["parts"] if p["group"] != "radio"}, f"{label}: números de pieza distintos de /foam")
    # la lista: cada letra una vez, con su paso y sus piezas
    i0 = next(i for i, t in enumerate(T) if any(q[0] == norm("Qué se pega con qué") for q in t))
    C = {c["id"]: p for p in D["parts"] for c in p["copies"]}
    let = {}
    for j in D["joints"]:
        let.setdefault(j["letter"], []).append(j)
    y1 = {}                                                           # dónde empieza el paso 1 (la lista acaba ahí)
    done = False
    rows = {}
    for i in range(i0, len(T)):
        start = next((q[3] for q in T[i] if q[0] == f"paso 1 de {len(D['steps'])}"), None)
        for q in T[i]:
            if start is not None and q[3] <= start + 1:
                continue
            rows.setdefault((i, round(q[3] - 0.35 * 0 + 0.35 * q[1], 1)), []).append(q)
        if start is not None:
            break
    found = {}
    for k, L in rows.items():
        L.sort(key=lambda q: q[2])
        if L[0][4] == "1.000 1.000 1.000":
            found[L[0][0]] = [q[0] for q in L[1:]]
    chk(set(found) == set(let), f"{label}: letras de la lista {sorted(set(found) ^ set(let))[:5]}")
    for a, js in let.items():
        r = found.get(a, [])
        nums = sorted({C[j[k]["copy"]]["num"] for j in js for k in "ab"})[:2]
        chk(r[:len(nums)] == [str(n) for n in nums] and r[-1:] == [str(js[0]["step"])], f"{label}: fila {a}: {r}")
        chk(len({j["step"] for j in js}) == 1 or len({j["what"] for j in js}) == 1, f"{label}: la letra {a} mezcla cosas distintas")
    # cada paso, con sus letras y los números de sus piezas en las hojas de ese paso
    where = {}
    for i, t in enumerate(T):
        for q in t:
            m = re.fullmatch(r"paso (\d+) de (\d+)", q[0])
            if m:
                where.setdefault(int(m.group(1)), i)
    chk(sorted(where) == [s["n"] for s in D["steps"]], f"{label}: faltan pasos")
    order = [where[n] for n in sorted(where)]
    chk(order == sorted(order), f"{label}: pasos desordenados")
    for s in D["steps"]:
        a = where.get(s["n"])
        b = where.get(s["n"] + 1, len(T) - 1)
        if a is None:
            continue
        seen = {q[0] for i in range(a, b + 1) for q in T[i]}
        L = {j["letter"] for j in D["joints"] if j["step"] == s["n"]}
        chk(L <= seen, f"{label} paso {s['n']}: faltan letras {L - seen}")
        N = {str(C[c]["num"]) for c in s["copies"]}
        chk(N <= seen, f"{label} paso {s['n']}: faltan piezas {N - seen}")
        chk(norm(s["title"]) in seen or any(q.startswith(norm(s["title"])[:20]) for q in seen), f"{label} paso {s['n']}: título")
    return dt, len(P), len(pdf)


def designs(sel):
    names = sorted(f[:-5] for f in os.listdir(os.path.join(HERE, "designs")) if f.endswith(".json"))
    if sel and "/" in sel[0]:
        i, n = map(int, sel[0].split("/"))
        names = names[i::n]
    elif sel:
        names = [n for n in names if n in sel]
    for n in names:
        for k, d in json.load(open(os.path.join(HERE, "designs", n + ".json")))["designs"].items():
            yield f"{n}:{k}", d


def classics(sel):
    import test_foam_fold as tf
    L = [q for q in tf.classic_cases()]
    if sel and "/" in sel[0]:
        i, n = map(int, sel[0].split("/"))
        L = L[i::n]
    return L


def run(gen, page=None):
    worst = (0, "")
    for k, (label, d) in enumerate(gen):
        n0 = bad
        try:
            D = json.loads(ff.fold_json({q: v for q, v in d.items() if q != "radio"}))
            scenes(D, label)
            arrows(D, label)
            dt, n, size = whole(d, label, page or ("A4", "Letter")[k % 2])
            worst = max(worst, (dt, label))
            print(f"{label:28s} {n:3d} hojas {size // 1024:5d} KB  {dt:5.2f} s CPU  {'bien' if bad == n0 else 'MAL'}", flush=True)
        except Exception as e:
            chk(False, f"{label}: {type(e).__name__}: {e}")
            if "-v" in sys.argv:
                raise
    print(f"lo más lento: {worst[1]} {worst[0]:.2f} s CPU")


def geo():
    rng = np.random.default_rng(3)
    for n in ("trainer", "biplane", "floatplane", "fw_zagi", "twin_boom", "canard"):
        d = json.load(open(os.path.join(HERE, "designs", n + ".json")))["designs"]["def"]
        D = json.loads(ff.fold_json(d))
        t, g, m = visibility(D, n, rng)
        arrows(D, n)
        scenes(D, n)
        print(f"{n}: {t} puntos de línea, {g} dibujados estando tapados, {m} visibles sin dibujar", flush=True)


def mutants():
    """Cada error a propósito tiene que hacer saltar alguna prueba."""
    global ok, bad, quiet
    d = json.load(open(os.path.join(HERE, "designs", "biplane.json")))["designs"]["def"]
    D = json.loads(ff.fold_json(d))
    quiet = True

    def trial(name, patch, test):
        global ok, bad
        keep = ok, bad
        ok = bad = 0
        undo = patch()
        fg._cache.clear()
        try:
            test()
        except Exception:
            bad += 1
        undo()
        fg._cache.clear()
        n = bad
        ok, bad = keep
        chk(n > 0, f"no se nota: {name}")
        print(f"{'se nota' if n else 'NO SE NOTA'}: {name} ({n})", flush=True)

    def swap(o, k, v):
        def go():
            old = getattr(o, k)
            setattr(o, k, v(old))
            return lambda: setattr(o, k, old)
        return go
    vis = lambda: visibility(D, "m", np.random.default_rng(3))
    trial("todas las líneas visibles", swap(fg.View, "seen", lambda f: lambda self, X, eps=0.45: np.ones(len(X), bool)), vis)
    trial("faltan líneas", swap(fg.View, "seen", lambda f: lambda self, X, eps=0.45: f(self, X, -6.0)), vis)
    trial("flecha al revés", swap(fg, "turn", lambda f: lambda h, a: f(h, -a)), lambda: arrows(D, "m"))
    trial("pliegue al revés", swap(fg, "pose", lambda f: lambda p, amt, move=None: f(p, lambda h: -amt(h), move)), lambda: arrows(D, "m"))
    trial("una letra cambiada", swap(fg.Canvas, "letter", lambda f: lambda self, x, y, s, *a, **k: f(self, x, y, "AB" if s == "AC" else s, *a, **k)), lambda: whole(d, "m"))
    trial("un número cambiado", swap(fg.Canvas, "num", lambda f: lambda self, x, y, s, *a, **k: f(self, x, y, "12" if str(s) == "13" else s, *a, **k)), lambda: whole(d, "m"))
    trial("piezas de pasos futuros", swap(fg.StepScene, "items", lambda f: lambda self, after=False: f(self, after) + [(self.md.geo(i), "old", i) for i in list(self.md.C)[-1:]]), lambda: scenes(D, "m"))
    quiet = False


def api(port):
    import urllib.error
    import urllib.request

    def post(body, q=""):
        r = urllib.request.Request(f"http://127.0.0.1:{port}/api/plane/foam/guide{q}", json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=300) as a:
                return a.status, a.headers, a.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()
    d = json.load(open(os.path.join(HERE, "designs", "trainer.json")))["designs"]["def"]
    for q, want in (("?page=A4", "A4"), ("?page=Letter", "Letter"), ("?page=Full", "A4"), ("?page=Legal", "A4"), ("", "A4")):
        s, h, b = post(d, q)
        W, H = fb.PAGES[want]
        chk(s == 200 and b[:5] == b"%PDF-" and h["content-type"] == "application/pdf" and "guia_de_armado_" in h["content-disposition"], f"ruta {q}: {s}")
        chk(b"/MediaBox [0 0 %.3f %.3f]" % (W * fb.PT, H * fb.PT) in b, f"ruta {q}: hoja {want}")
        print(q or "(sin hoja)", s, len(b) // 1024, "KB")
    s, _, b = post([1])
    chk(s in (400, 422), f"cuerpo que no es un diseño: {s}")
    s, _, b = post({"type": "no_existe"})
    chk(s in (200, 400), f"tipo desconocido: {s} {b[:80]}")


def ui(url, shots=None):
    import glob
    import tempfile
    from ui_cdp import Page
    p = Page(url, 1280, 800, cport=9454)
    d = tempfile.mkdtemp(prefix="guia_")
    try:
        p.ws.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=d)
        x = json.load(open(os.path.join(HERE, "designs", "trainer.json")))["designs"]["def"]
        p.js(f"window.plane.load({json.dumps(x)}); window.plane.method('foamboard'); window.plane.foamDownload; return 1")
        p.js("await window.plane.foamPlans(); window.plane.plansView({open: false}); return 1")
        b = '[data-fa="guide"]'
        if not p.js(f"return !!document.querySelector('{b}')"):
            p.js("window.plane.step(4); return 1")
        p.settle()
        for _ in range(4):                                            # ventanas de la primera visita
            if p.js("return !!document.querySelector('dialog[open]')"):
                p.key("Escape")
                time.sleep(0.4)
        chk("Guía de armado (PDF)" in (p.js(f"return document.querySelector('{b}').textContent") or ""), "texto del botón")

        def down(sel, what):
            n0 = set(os.listdir(d))
            p.click(sel)
            t0 = time.time()
            while time.time() - t0 < 60:
                new = [q for q in set(os.listdir(d)) - n0 if q.endswith(".pdf")]
                if new:
                    data = open(os.path.join(d, new[0]), "rb").read()
                    os.remove(os.path.join(d, new[0]))                # (los dos botones usan el mismo nombre)
                    chk(data[:5] == b"%PDF-" and data.rstrip().endswith(b"%%EOF") and "guia_de_armado" in new[0], f"{what}: {new[0]}")
                    print(f"  {what}: {new[0]}, {len(data) // 1024} KB, {time.time() - t0:.1f} s")
                    return
                time.sleep(0.2)
            chk(False, f"{what}: no se descargó nada; {p.js('return document.body.innerText.slice(0, 0)')}")
        p.rect(b)
        if shots:
            os.makedirs(shots, exist_ok=True)
            p.shot(os.path.join(shots, "boton.png"))
        down(b, "botón de «Planos»")
        p.js("await window.plane.fold.open(); return 1")
        p.wait("!window.plane.fold.state().loading", 60)
        if shots:
            p.shot(os.path.join(shots, "taller.png"))
        down('[data-f="guide"]', "botón de «Armar paso a paso»")
        chk(not p.errors, f"errores de consola: {p.errors[:3]}")
        chk(not [q for q in p.failed if "foam" in q], f"peticiones fallidas: {p.failed[:3]}")
    finally:
        p.close()
        for q in glob.glob(d + "/*"):
            os.remove(q)
        os.rmdir(d)


if __name__ == "__main__":
    a = [q for q in sys.argv[1:] if q != "-v"]
    what = a[0] if a else "geo"
    if what == "geo":
        geo()
    elif what == "types":
        run(designs(a[1:]))
    elif what == "classic":
        run(classics(a[1:]))
    elif what == "api":
        api(a[1])
    elif what == "ui":
        ui(a[1], a[2] if len(a) > 2 else None)
    elif what == "mutants":
        mutants()
    else:
        sys.exit(__doc__)
    print(f"{ok} bien, {bad} mal")
    sys.exit(1 if bad else 0)
