"""BALSA §9.3: SVG, DXF, cupón, ZIP y PDF vueltos a leer desde los bytes y medidos con otras cuentas.
`docs/avion/tests/heavy.sh .venv/bin/python docs/avion/tests/test_balsa_files.py [--todo]`   --todo: ZIP y PDF de los 14 aviones que salen (1 min más)"""
import copy, csv, glob, hashlib, io, json, math, os, re, sys, time, xml.etree.ElementTree as ET, zipfile, zlib

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_balsa_sheets import ROOT, bad, design, good, ok  # noqa: E402
import numpy as np  # noqa: E402
from mech3d import balsa, balsa_geo as geo, balsa_laser as bl, balsa_pdf as bp, i18n  # noqa: E402

COL = {"#000000": "MARK", "#0000FF": "CUT_IN", "#FF0000": "CUT_OUT"}


def files(z):
    Z = zipfile.ZipFile(io.BytesIO(z))
    ok(Z.testzip() is None, "ZIP roto")
    return {n: Z.read(n) for n in Z.namelist()}


def svg(data):
    """Otro lector: a píxeles de 96 por pulgada y de vuelta a mm, como hace LaserGRBL. Y hacia abajo, como en la pantalla."""
    r = ET.fromstring(data)
    W, H = (float(re.fullmatch(r"([0-9.]+)mm", r.get(k))[1]) for k in ("width", "height"))
    vb = [float(q) for q in r.get("viewBox").split()]
    px = W / 25.4 * 96 / vb[2]                                   # píxeles por unidad
    ok(abs(px * vb[3] - H / 25.4 * 96) < 1e-6 and "," not in r.get("viewBox"), "viewBox")
    out = []
    ok({e.tag.split("}")[1] for e in r.iter()} <= {"svg", "g", "path"}, "SVG con algo más que trazos")
    ok(not re.search(rb"class=|<style|transform|<text|<defs|dash|fill:(?!none)|e-\d", data), "SVG con algo prohibido")
    for e in r.iter():
        if e.tag.endswith("path"):
            c = COL[re.search(r"stroke:(#\w{6})", e.get("style"))[1]]
            q = np.array([[float(v) for v in k.split(",")] for k in re.findall(r"[-\d.]+,[-\d.]+", e.get("d"))]) * px / 96 * 25.4
            out.append((c, q, e.get("d").strip().endswith("Z")))
    return out, W, H


def dist(Q, P):
    """Distancia de cada punto al contorno cerrado P."""
    A, B = P, np.roll(P, -1, 0)
    e = B - A
    t = np.clip(((Q[:, None] - A) * e).sum(-1) / np.maximum((e * e).sum(-1), 1e-18), 0, 1)
    d = Q[:, None] - A - t[..., None] * e
    return np.hypot(d[..., 0], d[..., 1]).min(1)


def compare(pl, z, fmt, tag):
    """Lo dibujado contra la geometría: cada corte a k/2 del suyo (fuera en el borde, dentro en el agujero) y lo grabado, igual."""
    F = files(z)
    names = sorted(n for n in F if n.endswith("." + fmt))
    ok(len(names) == len(pl["sheets"]) and all(n.isascii() for n in F), f"{tag}: {len(names)} archivos")
    far, worst, slot, k0 = [], 0.0, 0.0, None
    M = json.loads(F["manifest.json"])
    for n, s, mf in zip(names, pl["sheets"], M["files"]):
        k = pl["balsa"]["kerf"][s["mat"]]
        ok(f"k{round(k * 100):03d}" in n and f"_{s['t']:g}mm_" in n, f"{tag} {n}: nombre")
        ok(mf["file"] == n and mf["sha256"] == hashlib.sha256(F[n]).hexdigest(), f"{tag} {n}: manifest")
        if fmt == "svg":
            it, W, H = svg(F[n])
            it = [(o, np.c_[P[:, 0], H - P[:, 1]], c) for o, P, c in it]
            ok((W, H) == (s["w"], s["h"]), f"{tag} {n}: tamaño {W} × {H}")
        else:
            import ezdxf
            doc = ezdxf.read(io.StringIO(F[n].decode("utf-8")))
            ok(not doc.audit().errors and doc.dxfversion == "AC1015" and doc.header["$INSUNITS"] == 4, f"{tag} {n}: DXF")
            ok({e.dxftype() for e in doc.modelspace()} == {"LWPOLYLINE"}, f"{tag} {n}: entidades")
            ok(all(e.dxf.color == {"MARK": 7, "CUT_IN": 5, "CUT_OUT": 1}[e.dxf.layer] for e in doc.modelspace()), f"{tag} {n}: colores")
            it = [(e.dxf.layer, np.array([q[:2] for q in e.get_points()]), e.closed) for e in doc.modelspace()]
        ops = [o for o, _, _ in it]
        ok(ops == sorted(ops, key=["MARK", "CUT_IN", "CUT_OUT"].index), f"{tag} {n}: orden")
        ok({o: ops.count(o) for o in COL.values()} == mf["paths"], f"{tag} {n}: cuenta de trazos")
        want = {"CUT_OUT": [], "CUT_IN": [], "MARK": []}
        for q in s["parts"]:
            for x in q["paths"]:
                if x["type"] == "cut":
                    want["CUT_IN" if x.get("hole") else "CUT_OUT"].append(np.array(x["pts"]))
                elif x["type"] == "engrave":
                    want["MARK"].append(np.array(x["pts"]))
        for op in ("CUT_IN", "CUT_OUT"):
            got = [P for o, P, _ in it if o == op]
            ok(len(got) == len(want[op]) and all(c for o, _, c in it if o == op), f"{tag} {n}: {op} {len(got)} de {len(want[op])}")
            for P, N in zip(got, want[op]):
                mid = (P + np.roll(P, -1, 0)) / 2
                mid = mid[np.hypot(*(np.roll(P, -1, 0) - P).T) > 0.3]
                e = np.abs(dist(mid, N) - k / 2)
                far.append(e)
                worst = max(worst, float(e.max(initial=0)))
                if k:
                    ok((geo.inside(mid, N) == (op == "CUT_IN")).all(), f"{tag} {n}: kerf hacia el lado malo")
                    L = float(np.hypot(*(np.roll(N, -1, 0) - N).T).sum())
                    dA = abs(geo.area(P)) - abs(geo.area(N))
                    ok(abs(dA - (1 if op == "CUT_OUT" else -1) * L * k / 2) < 0.02 * L * k / 2 + 0.3, f"{tag} {n}: área +{dA:.2f}, perímetro × k/2 = {L * k / 2:.2f}")
                if op == "CUT_IN" and len(N) == 4:                # ranura: dibujada + kerf = pedida
                    side = lambda Q: sorted(np.hypot(*(np.roll(Q, -1, 0) - Q).T))
                    slot = max(slot, abs(side(P)[0] + k - side(N)[0]))
        eng = [P for o, P, _ in it if o == "MARK"]
        ok(all(any(len(P) == len(N) and np.abs(P - N).max() < 0.002 for P in eng) for N in want["MARK"]), f"{tag} {n}: marcas movidas")
    e = np.concatenate(far)
    ok(worst < 0.011 and np.quantile(e, 0.99) < 0.002, f"{tag}: contorno a {worst:.4f} mm de lo pedido (99 %: {np.quantile(e, .99):.4f})")
    ok(slot < 0.01, f"{tag}: ranuras a {slot:.4f}")
    print(f"{tag:26} {fmt} {len(names):2} archivos {len(z) // 1024:4} kB · contornos a {worst:.4f} mm como mucho (99 %: {np.quantile(e, .99):.4f}) · ranuras a {slot:.4f}", flush=True)
    return F


def same_view(pl):
    """SVG (Y abajo) y DXF (Y arriba) se ven iguales y sin espejo: el «7» lleva la raya arriba y la R no está al revés."""
    A = files(bl.zip_svg(pl))
    B = files(bl.zip_dxf(pl))
    import ezdxf
    g = 0
    for a, b in zip(sorted(n for n in A if n.endswith(".svg")), sorted(n for n in B if n.endswith(".dxf"))):
        S, W, H = svg(A[a])
        D = [np.array([q[:2] for q in e.get_points()]) for e in ezdxf.read(io.StringIO(B[b].decode())).modelspace()]
        ok(len(S) == len(D), f"{a}: trazos")
        g = max([g] + [np.abs(np.c_[p[:, 0], H - p[:, 1]] - q).max() for (_, p, _), q in zip(S, D)])
    ok(g < 0.002, f"SVG y DXF difieren {g:.4f} mm")
    t = bl.strokes("7", 50, 50, 4)
    s, _, H = svg(bl.write_svg([("MARK", q, False) for q in t] + [("CUT_OUT", geo.rect(40, 40, 60, 60), True)], 100, 100).encode())
    P = s[0][1]                                                 # en pantalla: empieza arriba a la izquierda, va a la derecha y baja
    ok(P[1, 0] > P[0, 0] and abs(P[1, 1] - P[0, 1]) < 1e-9 and P[2, 1] > P[1, 1] and P[2, 0] < P[1, 0], "el 7 sale al revés en el SVG")
    R = np.vstack(bl.strokes("L", 50, 50, 4))
    ok(R[:, 0][np.argmax(R[:, 1])] < 50 and (R[R[:, 1] < 48.1][:, 0] > 50).any(), "la L sale al revés")
    print(f"SVG y DXF iguales a {g:.4f} mm, sin espejo")


def broken(pl):
    """Diez fallos a propósito: check() y los lectores tienen que verlos todos."""
    s = next(s for s in pl["sheets"] if s["mat"] == "balsa" and s["t"] == 3 and len(s["parts"]) > 1 and any(x.get("hole") for q in s["parts"] for x in q["paths"]))
    k = pl["balsa"]["kerf"]["balsa"]
    good_ = bl.sheet_items(s, k)
    ok(bl.check(good_, s["w"], s["h"], k) == [], f"la plancha buena da {bl.check(good_, s['w'], s['h'], k)}")
    n, miss = 0, []

    def bug(name, f, word):
        nonlocal n
        it = copy.deepcopy(good_)
        r = f(it)
        it = it if r is None else r
        got = bl.check(it, s["w"], s["h"], k)
        n += 1
        if not any(word in g for g in got):
            miss.append(f"{name}: {got}")
    i_in = next(i for i, q in enumerate(good_) if q[0] == "CUT_IN")
    outs = [i for i, q in enumerate(good_) if q[0] == "CUT_OUT"]
    bug("corte abierto", lambda t: t.__setitem__(-1, (t[-1][0], t[-1][1], False)), "abierto")
    bug("línea repetida", lambda t: t.append(copy.deepcopy(t[-1])), "piezas")
    bug("fuera de la plancha", lambda t: t.__setitem__(-1, ("CUT_OUT", t[-1][1] + [0, 60], True)), "fuera")

    def near(t):
        a, b = t[outs[0]][1], t[outs[1]][1]
        t[outs[1]] = ("CUT_OUT", b + (a.max(0) + [0.8, 0] - b.min(0)) * [1, 0] + [0, a.min(0)[1] - b.min(0)[1]], True)
    bug("piezas pegadas", near, "mm")
    bug("agujero fuera de su pieza", lambda t: t.__setitem__(i_in, ("CUT_IN", t[i_in][1] - t[i_in][1].min(0) + [3.2, 3.2 if t[outs[0]][1].min() > 60 else s["h"] - 20], True)), "no está dentro")
    bug("orden", lambda t: t[::-1], "orden")

    def twist(t):
        i = max(outs, key=lambda i: len(t[i][1]))
        a = t[i][1].copy()
        a[[3, 9]] = a[[9, 3]]
        t[i] = ("CUT_OUT", a, True)
    bug("cruce", twist, "cruza")

    def lap(t):                                                 # un trozo de corte encima de otro, a medias
        a, b = t[outs[0]][1][:2]
        t.insert(0, ("MARK", np.array([a + (b - a) * 0.2, a + (b - a) * 0.7]), False))
    bug("solape a medias", lap, "encima")
    txt = bl.write_svg(good_, s["w"], s["h"])
    for name, f in (("texto", lambda q: q.replace("</svg>", "<text>a</text></svg>")), ("sin mm", lambda q: q.replace('mm"', '"', 1)),
                    ("clase", lambda q: q.replace('style="fill:none;stroke:#FF0000;stroke-width:0.025"', 'class="cut"', 1)), ("color", lambda q: q.replace("#FF0000", "#FE0000", 1)),
                    ("escala", lambda q: q.replace('viewBox="0 0 3', 'viewBox="0 0 4', 1))):
        n += 1
        try:
            bl.read_svg(f(txt))
            miss.append(name)
        except (ValueError, ET.ParseError):
            pass
    ok(not miss, f"fallos sin detectar: {miss}")
    try:                                                        # y un contorno que no aguanta el kerf no se entrega
        q = copy.deepcopy(pl)
        P = q["sheets"][0]["parts"][0]["paths"][0]
        c = np.mean(P["pts"], 0)
        P["pts"] = (geo.arr([(0, 0), (20, 0), (20, 10), (10.05, 10), (10.05, 2), (10, 2), (10, 10), (0, 10)]) + c - (10, 5)).tolist()       # ranura de 0,05 con kerf 0,15
        bl.zip_svg(q)
        ok(False, "se entregó un contorno imposible")
    except ValueError as e:
        ok("pieza" in str(e), f"error poco claro: {e}")
    print(f"{n - len(miss)} de {n} fallos provocados, detectados; y un contorno imposible no se entrega")


def coupon():
    P = balsa.balsa_params
    for u in ("mm", "in"):
        base = P({"balsa": {"units": u}})
        for key in ("balsa3", "ply3", "balsa1"):
            m, size = re.match(r"([a-z]+)([\d.]+)", key).groups()
            q = P({"balsa": {"units": u, "coupon": {key: ["E", 98.4]}}})
            t = geo.t_nom(base, float(size))
            ok(abs(q["kerf"][m] - 0.16) < 1e-9, f"cupón: kerf {q['kerf'][m]}")
            ok(abs(q["t_real"][key] - min(t + 0.1 + 0.16 - geo.MATS[m]["hol"], t * 1.2)) < 1e-9, f"cupón {key} {u}: {q['t_real'][key]}")
    pl = balsa.plans(design("trainer", coupon={"balsa3": ["E", 98.4]}))
    F = files(bl.zip_svg(pl, "test"))
    names = [n for n in F if n.endswith(".svg")]
    ok(len(names) == len({(s["mat"], s["t"]) for s in pl["sheets"]}), f"pruebas: {names}")
    for n in names:
        it, W, H = svg(F[n])
        t = float(re.search(r"_([\d.]+)mm", n)[1])
        ok((W, H) == (110, 45), f"{n}: {W} × {H}")
        rays = [q for o, q, c in it if o == "CUT_IN" and not c]
        x = sorted(q[0, 0] for q in rays)
        row = [q for o, q, _ in it if o == "CUT_OUT" and abs(np.ptp(q[:, 0]) - 100) < 1e-6 and abs(np.ptp(q[:, 1]) - 10) < 1e-6]
        ok(len(rays) == 9 and np.allclose(np.diff(x), 10) and len(row) == 1, f"{n}: fila de cuadros")
        w = sorted(np.ptp(q[:, 0]) for o, q, c in it if o == "CUT_IN" and c)
        ok(np.allclose(w, t + np.arange(-3, 4) * 0.1, atol=1e-3), f"{n}: ranuras {np.round(w, 3)}")
        ok(any(abs(np.ptp(q[:, 0]) - 100) < 1e-6 and np.ptp(q[:, 1]) == 0 for o, q, _ in it if o == "MARK"), f"{n}: raya de 100 mm")
        # la cuenta entera: cortar con kerf k y material de grosor g, medir y volver a la página
        k, g, hol = 0.18, t + 0.07, geo.MATS["balsa" if "balsa" in n else "ply"]["hol"]
        m_row = 100 - 10 * k
        fit = "ABCDEFG"[int(np.argmin(np.abs(np.array(w) + k - (g + hol))))]
        back = t + ("ABCDEFG".index(fit) - 3) * 0.1 + (100 - m_row) / 10 - hol
        ok(abs(back - g) <= 0.051, f"{n}: grosor {g:.2f} vuelve {back:.2f}")
    files(bl.zip_dxf(pl, "test"))
    print(f"cupón: {len(names)} pruebas de 110 × 45, cuentas de kerf y grosor bien")


def tabs():
    pl = balsa.plans(design("trainer", tabs=True))
    F = files(bl.zip_svg(pl))
    k, n = 0.15, 0
    for f, s in zip(sorted(q for q in F if q.endswith(".svg")), pl["sheets"]):
        it, _, _ = svg(F[f])
        loose = [q for o, q, c in it if o == "CUT_OUT" and not c]
        g = [np.hypot(*(np.roll(np.array([q[0] for q in loose]), -1, 0) - [q[-1] for q in loose]).T)] if loose else []
        n += sum(int((abs(q - 0.6 - k) < 0.005).sum()) for q in g)
    ok(n > 100, f"puentes: {n}")
    ok("cúter" in F["LEEME_PRIMERO.txt"].decode("utf-8-sig"), "el LÉEME no habla de los puentes")
    print(f"puentes: al menos {n} huecos de 0,75 mm dibujados (0,6 después de cortar)")


def texts(pl, m):
    """LÉEME, lista y PDF en los dos idiomas, con el diccionario de la página más los textos nuevos de balsa (E6 los pasa a en.json)."""
    dic = json.load(open(os.path.join(ROOT, "app", "static", "plane", "data", "i18n", "en.json"), encoding="utf-8"))
    for f in sorted(glob.glob(os.path.join(HERE, "i18n", "balsa_E*.txt"))):
        for ln in open(f, encoding="utf-8"):
            if "|" in ln and not ln.startswith("#"):
                a, b = ln.rstrip("\n").split("|", 1)
                dic.setdefault(a, b)
    F = files(bl.zip_svg(pl))
    es = F["LEEME_PRIMERO.txt"].decode("utf-8-sig")
    for w in ("Beta", "Kerf offset", "en 0", "Negro", "Azul", "Rojo", "veta", "PVC", "potencias", "gafas", "abedul"):
        ok(w in es, f"LÉEME: falta «{w}»")
    ok(all(n.split("/")[-1] in es for n in F if n.endswith(".svg")), "LÉEME: no nombra todos los archivos")
    rows = list(csv.reader(io.StringIO(F["lista_de_piezas.csv"].decode("utf-8-sig")), delimiter=";"))
    ok(len(rows) == len(pl["parts"]) + 1 and len({len(r) for r in rows}) == 1, "lista de piezas")
    sv = balsa.plans(design("trainer", machine="service"))
    ok("SIN compensar" in files(bl.zip_svg(sv))["LEEME_PRIMERO.txt"].decode("utf-8-sig"), "taller: el LÉEME no dice que va sin compensar")
    old = i18n._engines.get("en")
    i18n._engines["en"] = E = i18n.Engine(dic)
    try:
        with i18n.use("en"):
            G = files(i18n.zip_out(bl.zip_svg(pl)))
            T = files(i18n.zip_out(bl.zip_svg(pl, "test")))
            files(i18n.zip_out(bl.zip_svg(sv)))
            files(i18n.zip_out(bl.zip_dxf(pl)))
            for k in ("plan", "templates"):
                bp.pdf(pl, m, k)
        en = G["README_FIRST.txt"].decode("utf-8-sig")
        ok("Kerf offset" in en and "sheets/" in "".join(G) and not re.search(r"\b(corta|madera|pieza|planchas|chopo)\b", en), "README en inglés")
        ok(all(n.split("/")[-1] in en for n in G if n.endswith(".svg")), "README: no nombra todos los archivos")
        mf = json.loads(G["manifest.json"])
        ok(all(hashlib.sha256(G[q["file"]]).hexdigest() == q["sha256"] for q in mf["files"]), "manifest en inglés")
        # los nombres de pieza, la compra y los pasos los escriben otros encargos: aquí sólo se avisa
        theirs = {q for p in (pl, sv) for q in [*(x["name"] for x in p["parts"] + p["sticks"]), *p["summary"]["materials"], *p["summary"]["steps"]]}
        low = {i18n._NUM.sub("#", q) for q in theirs}
        miss = [a for a, _ in E.missed.values()]
        mine = [q for q in miss if i18n._NUM.sub("#", q) not in low]
        ok(not mine, f"{len(mine)} textos de estos módulos sin inglés")
        for q in mine:
            print("     sin inglés:", q)
        if len(miss) > len(mine):
            print(f"  aviso: {len(miss) - len(mine)} nombres, compras o pasos de otros módulos aún sin inglés:", "; ".join(q for q in miss if q not in mine)[:600])
        if "-v" in sys.argv:
            print(en, T["README_FIRST.txt"].decode("utf-8-sig"), sep="\n-----\n")
    finally:
        i18n._engines.pop("en") if old is None else i18n._engines.update(en=old)
    print("textos: LÉEME, lista y PDF en los dos idiomas")


# ------------------------------------------------------------------------------------------------------------ PDF
def pages(d):
    """[(ancho, alto en mm, [trazos en mm de la hoja])] leyendo los operadores del PDF (cm, re, m, l, h), sin pasar por fb._Canvas."""
    ok(d.startswith(b"%PDF") and d.rstrip().endswith(b"%%EOF"), "PDF")
    x = int(re.search(rb"startxref\s+(\d+)", d)[1])
    ok(d[x:x + 4] == b"xref", "PDF: tabla de posiciones")
    for i, o in enumerate(re.findall(rb"(\d{10}) 00000 n", d), start=1):
        ok(d[int(o):].startswith(b"%d 0 obj" % i), f"PDF: objeto {i}")
    box = [tuple(float(v) / 72 * 25.4 for v in q) for q in re.findall(rb"MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", d)]
    out = []
    for (w, h), st in zip(box, re.findall(rb"/FlateDecode >>\nstream\n(.*?)\nendstream", d, re.S)):
        t = zlib.decompress(st).decode("latin-1")
        T, stack, L = (0.0, 0.0), [], []
        mm = lambda a, b: (float(a) / 72 * 25.4 + T[0], float(b) / 72 * 25.4 + T[1])
        for ln in t.split("\n"):
            if ln == "q":
                stack.append(T)
            elif ln == "Q":
                T = stack.pop()
            elif (c := re.fullmatch(r"1 0 0 1 ([-\d.]+) ([-\d.]+) cm", ln)):
                T = mm(*c.groups())
            elif (c := re.fullmatch(r"([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+) re (\w+).*", ln)) and c[5] != "W":
                a = mm(c[1], c[2])
                L.append(("re", np.array([a, (a[0] + float(c[3]) / 72 * 25.4, a[1] + float(c[4]) / 72 * 25.4)]), True))
            elif re.search(r" m .* l", ln) and not ln.startswith("BT"):
                L.append(("l", np.array([mm(a, b) for a, b in re.findall(r"([-\d.]+) ([-\d.]+) [ml]", ln)]), " h" in ln))
        out.append((w, h, L))
    return out


def shape(P):
    """Firma de un contorno que no cambia al girarlo 90°: lados de la caja, perímetro y área."""
    w = sorted(np.ptp(P, axis=0))
    return np.array([*w, geo.length(P, True), abs(geo.area(P))])


def pdfs(raw, tag):
    pl, m = balsa.full(raw)
    for page, size in (("A4", (210, 297)), ("Letter", (215.9, 279.4)), ("Full", None)):
        t = time.time()
        d = bp.pdf(pl, m, "templates", page)
        dt = time.time() - t
        G = pages(d)
        for w, h, L in G:
            ok(size is None or np.allclose(sorted((w, h)), size, atol=0.01), f"{tag} {page}: hoja de {w:.1f} × {h:.1f}")
            rule = [q for k, q, c in L if len(q) == 2 and not c and abs(geo.length(q) - 100) < 0.02]
            ok({int(np.argmax(np.ptp(q, axis=0))) for q in rule} == {0, 1}, f"{tag} {page}: faltan las reglas de 100 mm")
        sq = [q for _, _, L in G for k, q, _ in L if k == "re" and abs(np.ptp(q, axis=0) - 100).max() < 0.02]
        ok(sq, f"{tag} {page}: sin cuadro de 100 mm")
        # cada pieza: entera en una hoja si cabe; si no, en varias
        win = [(w - 16, h - 38) for w, h in (((210, 297), (297, 210)) if page == "A4" else ((215.9, 279.4), (279.4, 215.9)))] if size else None
        S = [(i, shape(q), q, w, h) for i, (w, h, L) in enumerate(G) for k, q, c in L if c and k == "l" and len(q) > 2]
        A = np.array([q[1] for q in S])
        whole = 0
        for p in m.parts:
            for pc, out, *_ in p.pieces or [("", p.out)]:
                near = np.flatnonzero(np.abs(A - shape(out)).max(1) < [0.1 + 0.002 * abs(geo.area(out))]) if len(A) else []
                near = [i for i in near if np.abs(A[i][:3] - shape(out)[:3]).max() < 0.1]
                if not ok(len(near), f"{tag} {page}: falta la plantilla {p.id}{pc}"):
                    continue
                w, h = np.ptp(out, axis=0)
                if win and any(a + 3 <= W and b + 20 <= H for a, b in ((w, h), (h, w)) for W, H in win) or not win:
                    q = [S[i] for i in near if (S[i][2] > 7.9).all() and S[i][2][:, 0].max() < S[i][3] - 7.9 and S[i][2][:, 1].max() < S[i][4] - 7.9]
                    ok(q, f"{tag} {page}: {p.id}{pc} cortada por el borde de la hoja")
                    whole += 1
        d2 = bp.pdf(pl, m, "plan", page)
        P2 = pages(d2)
        n = sum(1 for _, _, L in P2 for _ in L)
        ok(n > 200, f"{tag} {page}: plano casi vacío")
        print(f"{tag} {page:6} plantillas {len(G):2} hojas ({whole} piezas enteras, {dt:.1f} s, {len(d) // 1024} kB) · plano {len(P2):2} hojas, {len(d2) // 1024} kB", flush=True)
        if page == "Full":                                      # plano a escala: distancia entre la primera y la última costilla, y largo del cuerpo
            last = max((p for p in m.parts if p.group == "rib"), key=lambda p: p.place[0][1][1, 3])
            M0 = next(p for p in m.parts if p.group == "rib" and abs(p.place[0][1][1, 1]) > 1e-9).place[0][1]
            s = -(last.place[0][1][:3, 3] - M0[:3, 3]) @ M0[:3, 2]
            c = np.ptp(last.out[:, 0])
            w, h, L = P2[[i for i, q in enumerate(P2) if q[0] > 300][0]]
            R = [q for k, q, cl in L if cl and abs(np.ptp(q[:, 1]) - c) < 0.1 and np.ptp(q[:, 0]) < last.tr + 0.2]
            r0 = np.ptp(next(p for p in m.parts if p.place and p.place[0][1] is M0).out[:, 0])
            Z = [q for k, q, cl in L if cl and abs(np.ptp(q[:, 1]) - r0) < 0.1 and np.ptp(q[:, 0]) < 3.6]
            g = min(abs(abs(a[:, 0].max() - b[:, 0].max()) - s) for a in R for b in Z) if R and Z else 9
            ok(g < 0.1, f"{tag}: en el plano las costillas están a {g:.2f} mm de su sitio")
            print(f"   costillas primera y última en el plano: {s:.1f} mm, error {g:.3f}")


def raster_square():
    """El cuadro verde, medido en la imagen que sale de pdftoppm (300 ppp)."""
    import shutil, subprocess, tempfile
    from PIL import Image
    if not shutil.which("pdftoppm"):
        return print("sin pdftoppm: no se midió la imagen")
    pl, m = balsa.full(design("trainer", cut="knife"))
    with tempfile.TemporaryDirectory() as t:
        open(t + "/a.pdf", "wb").write(bp.pdf(pl, m, "templates"))
        subprocess.run(["pdftoppm", "-r", "300", "-f", "1", "-l", "1", "-png", t + "/a.pdf", t + "/p"], check=True)
        im = np.asarray(Image.open(glob.glob(t + "/p*.png")[0]).convert("RGB")).astype(int)
    g = (im[..., 1] - im[..., 0] > 60) & (im[..., 1] - im[..., 2] > 40)
    rows, cols = np.flatnonzero(g.sum(1) > 1000), np.flatnonzero(g.sum(0) > 1000)
    rows = rows[rows > 300]                                      # sin la regla de la cabecera
    a, b = ((v.max() - v.min() + 1) / 300 * 25.4 - 0.3 for v in (rows, cols[cols > 80]))      # de borde a borde, menos la línea de 0,3
    ok(abs(a - 100) < 0.17 and abs(b - 100) < 0.17, f"el cuadro mide {b:.2f} × {a:.2f} en la imagen")       # 2 píxeles; con los trazos ya se midió a 0,02
    print(f"cuadro de control en la imagen a 300 ppp: {b:.2f} × {a:.2f} mm")


NAV = """
import sys
sys.dont_write_bytecode = True
sys.path[:0] = [%r, %r]
from app import browser as B
class Block:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.split(".")[0] in ("scipy", "PIL", "fastapi", "ezdxf", "shapely"):
            raise ModuleNotFoundError(name, name=name)
sys.meta_path.insert(0, B._Finder)
sys.meta_path.insert(0, Block)
B.start()
from test_balsa_sheets import design
from mech3d import balsa, balsa_laser as bl, balsa_pdf as bp
pl, m = balsa.full(design("trainer"))
print(len(bl.zip_svg(pl)), len(bl.zip_svg(pl, "test")), len(bp.pdf(pl, m)), len(bp.pdf(pl, m, "templates")), len(B._used))
"""


def browser():
    """Todo menos el DXF, sin build123d, scipy, PIL, fastapi ni ezdxf, con el arranque del navegador (en CPython; Pyodide lo prueba test_engine.py)."""
    import subprocess
    q = subprocess.run([sys.executable, "-c", NAV % (ROOT, HERE)], capture_output=True, text=True, cwd=ROOT)
    n = [int(v) for v in q.stdout.split()[-5:]] if q.returncode == 0 else []
    ok(len(n) == 5 and min(n[:4]) > 3000 and n[4] == 0, f"sin librerías pesadas: {q.stderr[-300:]}")
    print("sin librerías pesadas:", n)


if __name__ == "__main__":
    t0 = time.time()
    raw = design("trainer")
    pl, m = balsa.full(raw)
    compare(pl, bl.zip_svg(pl), "svg", "trainer")
    compare(pl, bl.zip_dxf(pl), "dxf", "trainer")
    compare(q := balsa.plans(design("trainer", kerf={"balsa": .3, "ply": .3, "birch": .3})), bl.zip_svg(q), "svg", "trainer kerf 0,30")
    compare(q := balsa.plans(design("trainer", machine="service")), bl.zip_svg(q), "svg", "trainer taller")
    same_view(pl)
    broken(pl)
    coupon()
    tabs()
    texts(pl, m)
    pdfs(raw, "trainer láser")
    pdfs(design("glider", cut="knife"), "glider cúter")
    raster_square()
    browser()
    if "--todo" in sys.argv:
        for t, s in good():
            q, mm_ = balsa.full(design(t, s))
            t1 = time.time()
            z = bl.zip_svg(q)
            t2 = time.time()
            compare(q, z, "svg", f"{t} {s}")
            ok(t2 - t1 < 2, f"{t} {s}: el ZIP tarda {t2 - t1:.1f} s")
            for k in ("plan", "templates"):
                ok(len(pages(bp.pdf(q, mm_, k))) > 4, f"{t} {s}: PDF {k}")
    print(f"{time.time() - t0:.0f} s")
    print("TODO BIEN" if not bad else f"{len(bad)} FALLOS")
    sys.exit(bool(bad))
