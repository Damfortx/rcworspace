"""Prueba de «Trazar en la plancha» (docs/avion/specs/foam_trace_spec.md §2).

Lee SÓLO lo que se le enseña a la persona (letras con sus milímetros, tablas, radios, qué une cada línea), vuelve a dibujar cada pieza con ello y la compara con la
pieza original de los planos (`foamboard.plans`) y con las uniones del avión montado (`foam_fold.fold`). No usa ninguna función de foam_trace salvo la que da la respuesta.

  .venv/bin/python docs/avion/tests/test_foam_trace.py [nombre…] [--var min|def|max|all] [--part i/n] [--round exact] [--sheet 500x700] [--t 5] [--auto] [--http URL] [-v]
Nombres: los de docs/avion/tests/designs, «plantillas» (alas volantes del servidor), «servos» (con el bloque radio puesto) y «clasicos» (cajón, pod, ala media, KFm, placa…).
"""
import copy, glob, json, math, os, sys, time

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
from mech3d import foamboard as fb, foam_fold as ff  # noqa: E402

DES = os.path.join(ROOT, "docs/avion/tests/designs")


# --------------------------------------------------------------------------------------------- geometría propia de la prueba
def A(P):
    return np.asarray(P, float).reshape(-1, 2)


def dseg(Q, P, closed):
    P = A(P)
    a, b = (P, np.roll(P, -1, 0)) if closed else (P[:-1], P[1:])
    d = b - a
    k = np.clip(((A(Q)[:, None] - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1)
    return np.hypot(*np.moveaxis(a + d * k[..., None] - A(Q)[:, None], -1, 0)).min(1)


def fine(P, closed, s=4.0):
    P = A(P)
    P = np.vstack([P, P[:1]]) if closed else P
    d = np.diff(P, axis=0)
    n = (np.hypot(*d.T) / s).astype(int) + 2
    i = np.repeat(np.arange(len(n)), n)
    k = (np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n)) / (n[i] - 1)
    return P[i] + d[i] * k[:, None]


def haus(P, Q, closed=True):
    return max(dseg(fine(P, closed), Q, closed).max(), dseg(fine(Q, closed), P, closed).max())


def light(P):
    """El mismo contorno sin los puntos que sobran (0,03 mm): sólo para ir más rápido."""
    P = A(P)
    k, i = [0], 0
    while i < len(P) - 1:
        j = i + 1
        while j + 1 < len(P) and dseg(P[i + 1:j + 1], P[[i, j + 1]], False).max() < 0.03:
            j += 1
        k.append(j)
        i = j
    return P[k]


def side_err(P, Q):
    """Líneas abiertas: lo que se separan de lado (no cuenta que una acabe 1 mm antes en el borde)."""
    def ext(P):
        P = A(P)
        u, v = P[0] - P[1], P[-1] - P[-2]
        return np.vstack([P[:1] + u / np.hypot(*u) * 2.5, P, P[-1:] + v / np.hypot(*v) * 2.5])
    return max(dseg(fine(P, False), ext(Q), False).max(), dseg(fine(Q, False), ext(P), False).max())


def area(P):
    P = A(P)
    return 0.5 * float(np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1)))


def inside(Q, P):
    Q, P = A(Q), A(P)
    a, b = P, np.roll(P, -1, 0)
    c = (a[:, 1] > Q[:, None, 1]) != (b[:, 1] > Q[:, None, 1])
    dy = np.where(np.abs(b[:, 1] - a[:, 1]) < 1e-12, 1e-12, b[:, 1] - a[:, 1])
    return ((c & (Q[:, None, 0] < a[:, 0] + (Q[:, None, 1] - a[:, 1]) * (b[:, 0] - a[:, 0]) / dy)).sum(1) % 2) == 1


def crossings(o, u, P):
    """Parámetros en los que la recta o + s·u corta el contorno cerrado P."""
    P = A(P)
    a, d = P, np.roll(P, -1, 0) - P
    den = u[0] * d[:, 1] - u[1] * d[:, 0]
    with np.errstate(all="ignore"):
        s = ((a[:, 0] - o[0]) * d[:, 1] - (a[:, 1] - o[1]) * d[:, 0]) / den
        k = ((a[:, 0] - o[0]) * u[1] - (a[:, 1] - o[1]) * u[0]) / den
    return np.sort(s[(np.abs(den) > 1e-9) & (k >= -1e-9) & (k <= 1 + 1e-9)])


# --------------------------------------------------------------------------------------------- volver a dibujar con lo que se enseña
def redraw(o):
    """{loop: contorno}, [líneas abiertas], a partir de letras + milímetros + tablas + radios."""
    pt = {p["id"]: (p["x"], p["y"]) for p in o["points"]}
    L = {l["id"]: l for l in o["lines"]}
    C = {c["id"]: c for c in o["curves"]}
    loops = {}
    for lp in o["loops"]:
        P = []
        for i in lp["seq"]:
            if i in L:
                P.append(pt[L[i]["from"]])
                end = pt[L[i]["to"]]
                continue
            c = C[i]
            if c.get("full"):
                x, y = pt[c["center"]]
                P = [(x + c["d"] / 2 * math.cos(a), y + c["d"] / 2 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)]
                end = P[0]
                continue
            P.append(pt[c["from"]])
            end = pt[c["to"]]
            if c["kind"] == "ordinates":                       # regla en la línea de base: avanzar d, subir h
                b = c["base"]
                for r in c["rows"]:
                    along, up = b["dir"] * r["d"], b["up"] * r["h"]
                    q = (b["x"] + along, b["y"] + up) if b["along"] == "x" else (b["x"] + up, b["y"] + along)
                    assert math.dist(q, (r["x"], r["y"])) < 1e-6, f"tabla de {o['id']}: {r} no sale de su base"
                    P.append(q)
            else:
                m, s, e = pt[c["center"]], pt[c["from"]], end
                t0, t1 = math.atan2(s[1] - m[1], s[0] - m[0]), math.atan2(e[1] - m[1], e[0] - m[0])
                if c["ccw"] and t1 <= t0:
                    t1 += 2 * math.pi
                if not c["ccw"] and t1 >= t0:
                    t1 -= 2 * math.pi
                P += [(m[0] + c["r"] * math.cos(t), m[1] + c["r"] * math.sin(t)) for t in np.linspace(t0, t1, 30)[1:-1]]
        assert math.dist(end, P[0]) < 1e-6, f"{o['id']}: el contorno {lp['id']} no se cierra"
        loops[lp["id"]] = A(P)
    op = [(l["type"], A(l["pts"]) if l.get("pts") else A([pt[l["from"]], pt[l["to"]]]), l) for l in o["lines"] if not l.get("loop")]
    return loops, op


ORI = [(f, k) for f in (False, True) for k in range(4)]


def orient(P, f, k):
    P = A(P) * ([-1, 1] if f else [1, 1])
    for _ in range(k):
        P = np.c_[-P[:, 1], P[:, 0]]
    return P


def fit(loops, op, orig, holes, want, lim, inner=()):
    """La mejor postura (espejo, giro, empuje de menos de 1 mm) de la pieza original sobre la redibujada → (error, función, espejo)."""
    R = loops["out"]
    orig, holes = light(orig), [light(h) for h in holes]
    best = None
    rank = []
    inner = [(t_, light(Q)) for t_, Q in inner]
    for f, k in ORI:
        O = orient(orig, f, k)
        o = 0.5 * (R.min(0) + R.max(0) - O.min(0) - O.max(0))
        e = haus(O + o, R)
        if e < 3:                                              # un rectángulo encaja de varias maneras: manda la que casa con sus marcas
            e = max([e] + [off((t_, orient(Q, f, k) + o), op) for t_, Q in inner]
                    + [min([haus(orient(h, f, k) + o, v) for i, v in loops.items() if i != "out"] or [99.0]) for h in holes])
        rank.append((e, f != want, f, k))
    first = sorted((round(q[0], 2), *q[1:]) for q in rank)
    for _, _, f, k in [q for q in first if q[1] is False and q[0] < 3][:2] + first[:2]:       # (primero, la mano que debe tener)
        if best is not None and best[0] == 0:
            break
        O = orient(orig, f, k)
        o0 = 0.5 * (R.min(0) + R.max(0) - O.min(0) - O.max(0))
        if np.abs(np.ptp(R, 0) - np.ptp(O, 0)).max() > 2.5:
            continue

        B, pair = [v for i, v in loops.items() if i != "out"], []
        for h in holes:
            q = orient(h, f, k) + o0
            pair.append((q - o0, min(B, key=lambda v: abs(v.min(0) - q.min(0)).max() + abs(v.max(0) - q.max(0)).max(), default=np.full((3, 2), 99.0))))

        In = [(t_, orient(Q, f, k)) for t_, Q in inner]

        def err(o):
            return max([haus(O + o, R)] + [haus(q + o, v) for q, v in pair] + [off((t_, Q + o), op) for t_, Q in In])
        o, e, st = o0, err(o0), 0.4
        while st > 0.04 and e > 0.95 * lim:                     # (afinar el empuje sólo si hace falta: el error que sale es un máximo)
            c = [(err(o + np.array(d) * st), tuple(o + np.array(d) * st)) for d in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))]
            m = min(c)
            if m[0] < e - 1e-4:
                e, o = m[0], np.array(m[1])
            else:
                st /= 2
        q = ((0 if e <= lim else 1) + (0.0 if f == want else 0.5), e, f, k, tuple(o))
        if best is None or q < best:
            best = q
    if best is None:
        return 99.0, None, None
    _, e, f, k, o = best
    return e, (lambda P: orient(P, f, k) + np.array(o)), f


def off(q, op):
    """Lo que se aparta una marca del plano (ya colocada) de las que se le enseñan a la persona."""
    kinds = {"ref": "pencil", "cut": "cut", "score": "score", "bfold": "strip", "bevel": "bevel"}
    ty, Q = kinds[q[0]], q[1]
    ends = lambda L: np.vstack([L[0] + (L[0] - L[1]) / max(math.dist(L[0], L[1]), 1e-9) * 2.5, L, L[-1] + (L[-1] - L[-2]) / max(math.dist(L[-1], L[-2]), 1e-9) * 2.5])
    M = [dseg(fine(Q, False), ends(L), False) for t_, L, _ in op if t_ == ty]
    return float(np.min(M, axis=0).max()) if M else 99.0


# --------------------------------------------------------------------------------------------- casos
def classic(**k):
    d = copy.deepcopy(fb.ac.DEFAULT_DESIGN)
    d.setdefault("foam", {}).update({"method": "foamboard"})
    d["build"] = {"method": "foamboard"}
    for p, v in k.items():
        q = d
        *a, b = p.split("__")
        for s in a:
            q = q.setdefault(s, {})
        q[b] = v
    return d


def new_wing(d):
    """El mismo avión como lo manda la página en los diseños nuevos: técnica de ala según el perfil."""
    d = copy.deepcopy(d)
    d.setdefault("foam", {})["wing_method"] = "auto"
    d["foam"].pop("wing_methods", None)
    return d


def cases(names, var):
    out = []
    for n in names:
        if n == "plantillas":
            from mech3d import aircraft_fw as fw
            out += [(f"fw:{t['id']}", t["design"]) for t in fw.templates()]
        elif n == "servos":
            from mech3d import radio_links as rl
            for k in ("trainer", "fw_zagi", "sport"):
                d = json.load(open(os.path.join(DES, k + ".json")))["designs"]["def"]
                d.setdefault("build", {})["method"] = "foamboard"
                out.append((f"servos:{k}", {**d, "radio": json.loads(json.dumps(rl.strip(rl.auto_response(d, "foamboard"))))["radio"]}))
        elif n == "clasicos":
            out += [("c:cajon", classic()), ("c:pod", classic(foam__fuselage_method="pod")), ("c:pod_carbono", classic(foam__fuselage_method="pod", foam__spar="carbon")), ("c:kfm", classic(foam__wing_method="kfm2")),
                    ("c:placa", classic(foam__wing_method="flat", wing__span=600)), ("c:ala_media", classic(wing__z=0)), ("c:ala_baja", classic(wing__z=-30)), ("c:peel", classic(foam__curve="peel"))]
        else:
            q = json.load(open(os.path.join(DES, n + ".json")))["designs"]
            out += [(f"{n}:{v}", q[v]) for v in (("min", "def", "max") if var == "all" else (var,))]
    return out


class T:
    def __init__(self, name):
        self.name, self.bad = name, []

    def ok(self, c, msg):
        if not c:
            self.bad.append(msg)
        return c


def check(name, design, opt, http=None, verbose=False):
    t = T(name)
    body = {**design, "trace": opt}
    t0 = time.time()
    if http:
        import urllib.request
        rq = urllib.request.Request(http + "/api/plane/foam/trace", json.dumps(body).encode(), {"Content-Type": "application/json"})
        r = json.load(urllib.request.urlopen(rq, timeout=90))
    else:
        from mech3d import foam_trace as ft
        r = json.loads(ft.trace_json(body))
    dt = time.time() - t0
    raw = copy.deepcopy(design)
    raw["foam"] = {**(raw.get("foam") or {}), "sheet": r["sheet"]["w"] and [r["sheet"]["w"], r["sheet"]["h"]], "thickness": r["thickness"]}
    pl = fb.plans(raw)
    lim = 1.0 if r["round"] == "easy" else 0.5
    grid = r["grid"]
    slack = 1e-6 + 0.005                                       # (redondeo de la propia medida)
    orig = {p["id"]: p for p in pl["parts"]}
    t.ok(set(orig) == {p["id"] for p in r["pieces"]}, "faltan o sobran piezas")
    info = {p["id"]: p for p in r["pieces"]}
    seen, red, worst = {}, {}, (0, "")
    for s in r["sheets"]:
        polys = []
        for o in s["items"]:
            for p in o["points"]:
                for v in (p["x"], p["y"]):
                    t.ok(abs(v / grid - round(v / grid)) < 1e-6, f"{o['id']}{p['id']}: {v} no es múltiplo de {grid}")
            loops, op = redraw(o)
            p = orig[o["piece"]]
            paths = p["paths"]
            cl = [q["pts"] for q in paths if q["type"] == "cut" and q["closed"]]
            want = bool(p["mirror"] and o["copy"] % 2 == 0)
            inn = [(q["type"], A(q["pts"])) for q in paths if not q["closed"] and (q["type"] in ("cut", "score", "bfold", "bevel") or q["type"] == "ref" and q.get("name") == "cuña" and math.dist(q["pts"][0], q["pts"][-1]) > 5) and not q.get("arrow")
                   and not (math.dist(q["pts"][0], q["pts"][-1]) < 1 and len(q["pts"]) < 3)]
            e, F, f = fit(loops, op, cl[0], cl[1:], want, lim, inn)
            t.ok(e <= lim + slack, f"{o['id']}: error de {e:.2f} mm al reconstruirla")
            seen[o["piece"]] = seen.get(o["piece"], 0) + 1
            if F is None:
                continue
            t.ok(f == want, f"{o['id']}: sale {'sin ' if want else ''}reflejada")
            t.ok(len(loops) == len(cl), f"{o['id']}: {len(loops) - 1} agujeros en vez de {len(cl) - 1}")
            # líneas de dentro: cada marca, tira, bisel y corte del plano está, y en su sitio
            for q in inn:
                d = off((q[0], F(q[1])), op)
                e = max(e, d)
                t.ok(d <= lim + slack, f"{o['id']}: línea «{q[0]}» a {d:.2f} mm de su sitio")
            if e > worst[0]:
                worst = (e, o["id"])
            if o["copy"] == 1:
                red[o["piece"]] = (loops, F)
            if o["how"] == "template":
                m = next((i for q in r["sheets"] if q["n"] <= s["n"] for i in q["items"] if i["id"] == o["from"]), None)
                ps = lambda i: next((q["pass"] for z in r["sheets"] for q in z["steps"] if q["item"] == i), 0)
                if t.ok(m is not None and ps(m["id"]) < ps(o["id"]), f"{o['id']}: su plantilla {o['from']} no está cortada antes"):
                    M = redraw(m)[0]["out"]
                    R = loops["out"]
                    d = min((haus(orient(M, o["flip"], k) + (R.min(0) - orient(M, o["flip"], k).min(0)), R) for k in range(4)))
                    t.ok(d < 0.15, f"{o['id']}: calcada de {o['from']} sale distinta ({d:.2f} mm)")
                t.ok(1 <= len(o["anchors"]) <= 2 and all(any(p["id"] == a for p in o["points"]) for a in o["anchors"]), f"{o['id']}: anclas")
            pos = {p["id"]: p for p in o["points"]}
            for c in o["checks"] + [st["check"] for st in s["steps"] if st["item"] == o["id"] and st["check"]]:
                d = math.hypot(pos[c["a"]]["x"] - pos[c["b"]]["x"], pos[c["a"]]["y"] - pos[c["b"]]["y"])
                t.ok(abs(d - c["len"]) <= 0.051, f"{o['id']}: comprobación {c} y en realidad {d:.2f}")
            for l in o["lines"]:
                if l["from"]:
                    d = math.hypot(pos[l["from"]]["x"] - pos[l["to"]]["x"], pos[l["from"]]["y"] - pos[l["to"]]["y"])
                    t.ok(abs(d - l["len"]) <= 0.051, f"{o['id']}: largo de {l['id']}")
            # pasos: todo lo que hay que cortar se corta y todo lo que hay que medir se marca
            St = [q for q in s["steps"] if q["item"] == o["id"]]
            cut = {i for q in St if q["phase"] == "cortar" for i in q["lines"] + q["curves"]}
            t.ok({l["id"] for l in o["lines"] + o["curves"] if l["type"] == "cut" and not l.get("edge")} == cut, f"{o['id']}: los pasos de cortar no cubren todos los cortes")
            half = {i for q in St if q["phase"] == "medio" for i in q["lines"]}
            pap = sum(1 for q in paths if q["type"] == "remove" and q.get("what") == "paper")
            t.ok(pap == sum(1 for q in o["strips"] if q["what"] == "paper") and bool(pap) == any(q.get("what") == "paper" for q in St), f"{o['id']}: el papel que se despega")
            t.ok({l["id"] for l in o["lines"] if l["type"] in ("score", "strip")} == half, f"{o['id']}: pasos a medio grosor")
            if o["how"] == "trace":
                t.ok({p["id"] for p in o["points"] if not p.get("opt")} == {i for q in St if q["phase"] == "marcar" for i in q["points"]}, f"{o['id']}: puntos sin paso")
            P = loops["out"]
            t.ok(P.min() > -0.06 and P[:, 0].max() < s["w"] + 0.06 and P[:, 1].max() < s["h"] + 0.06, f"{o['id']}: se sale de la plancha")
            polys.append((o["id"], P))
        for i, (a, P) in enumerate(polys):
            for b, Q in polys[i + 1:]:
                if (P.min(0) > Q.max(0) + 3).any() or (Q.min(0) > P.max(0) + 3).any():
                    continue
                d = min(dseg(fine(P, True), Q, True).min(), dseg(fine(Q, True), P, True).min())
                fp, fq = fine(P, True), fine(Q, True)
                deep = max([0.0] + [float(dseg(x[inside(x, y)], y, True).max()) for x, y in ((fp, Q), (fq, P)) if inside(x, y).any()])
                t.ok(deep < 0.06, f"plancha {s['n']}: {a} y {b} se pisan {deep:.1f} mm")
                if d < 2.99:
                    n = sum(1 for x in fine(P, True, 1.0) if dseg([x], Q, True)[0] < 0.01)
                    t.ok(n >= 9, f"plancha {s['n']}: {a} y {b} a {d:.1f} mm sin compartir corte")
    for i, p in orig.items():
        if info[i]["how"] != "buy":
            t.ok(seen.get(i, 0) == p["qty"], f"{i}: {seen.get(i, 0)} copias de {p['qty']}")
    # uniones del avión montado: pestaña en su ranura, y largos que tienen que coincidir
    fold = ff.fold({k: v for k, v in raw.items() if k != "radio"})
    tabs, seams, badw = [], [], 0
    base = lambda c: next((i for i in sorted(orig, key=len, reverse=True) if c == i or c.startswith((i + "_R", i + "_L", i + "."))), None)
    done = set()
    for j in fold["joints"]:
        a, b = base(j["a"]["copy"]), base(j["b"]["copy"])
        if a == b or a not in red or b not in red or (a, b, j["letter"]) in done:
            continue
        done.add((a, b, j["letter"]))
        pairs = [(j["a"], j["b"])] + [(m["a"], m["b"]) for m in j.get("more", [])]
        if j["kind"] == "encaje":
            for host, tab, ka, kb in ((a, b, 0, 1), (b, a, 1, 0)):
                H = [q["pts"] for q in orig[host]["paths"] if q["type"] == "cut" and q["closed"]][1:]
                for h in H:
                    X = [q for q in pairs if dseg(A([p[:2] for p in q[ka]["pts"]]), h, True).max() < 0.6]
                    if len(X) < 2 or len(ff.fb._clean(h)) > 5:
                        continue
                    m = [A([p[:2] for p in q[ka]["pts"]]).mean(0) for q in X[:2]]
                    n_ = [A([p[:2] for p in q[kb]["pts"]]).mean(0) for q in X[:2]]
                    if abs(math.dist(*m) - math.dist(*n_)) > 1.5 or any(q["type"] == "score" for q in orig[tab]["paths"]):              # no es una pestaña plana (una viga plegada que entra en su hueco)
                        continue
                    ow = np.ptp(A(h), 0)[1 - int(np.argmax(np.abs(m[1] - m[0])))]
                    lh, lt = red[host][0], red[tab][0]
                    c = red[host][1](A(h).mean(0)[None])[0]
                    R = min((v for i, v in lh.items() if i != "out"), key=lambda v: math.dist(v.mean(0), c))
                    P1, P2 = (red[tab][1](A([p[:2] for p in q[kb]["pts"]]).mean(0)[None])[0] for q in X[:2])
                    m1, m2 = (red[host][1](A([p[:2] for p in q[ka]["pts"]]).mean(0)[None])[0] for q in X[:2])
                    ax = int(np.argmax(np.abs(m2 - m1)))
                    slot, width = np.ptp(R, 0)[ax], np.ptp(R, 0)[1 - ax]
                    v = (m2 - m1) / math.dist(m1, m2)
                    if abs(v[ax]) < 0.9995:                                              # ranura girada: su largo y su ancho de verdad, por el centro
                        slot, width = (float(np.ptp(crossings(R.mean(0), q, R))) for q in (v, np.array([-v[1], v[0]])))
                        ow = float(np.ptp(crossings(A(h).mean(0), (lambda w: np.array([-w[1], w[0]]) / math.hypot(*w))(m[1] - m[0]), h)))
                    u = (P2 - P1) / math.dist(P1, P2)
                    s = crossings(P1, u, lt["out"])
                    L = s[np.argmin(np.abs(s - math.dist(P1, P2)))] - s[np.argmin(np.abs(s))]
                    tabs.append((slot - L, width, ow))
                    t.ok(-0.2 <= slot - L <= 0.81, f"{tab} en {host}: la pestaña mide {L:.1f} y su ranura {slot:.1f}")
                    t.ok(-0.21 <= width - r["thickness"] and width <= ow + 0.75, f"{tab} en {host}: ranura de {width:.1f} mm para {r['thickness']:g} mm de grosor (en el plano {ow:.1f})")
            continue
        if {orig[a]["group"], orig[b]["group"]} == {"wing", "spar"}:                    # el largo del larguero dentro de la piel no es un ajuste
            continue
        for q in pairs:
            if j.get("area") or q[0].get("area"):
                continue
            ch = []
            for (pid, e) in ((a, q[0]), (b, q[1])):
                P = A([p[:2] for p in e["pts"]])
                O = [v["pts"] for v in orig[pid]["paths"] if v["type"] == "cut" and v["closed"]][0]
                if math.dist(P[0], P[-1]) < 12 or side_err(P, P[[0, -1]]) > 0.3:
                    break
                u = (P[-1] - P[0]) / math.dist(P[0], P[-1])
                n = np.array([-u[1], u[0]])
                mid = P.mean(0)
                k = next((s * 0.8 for s in (0, 1, -1) if inside((mid + n * s * 0.8)[None], O)[0] and dseg((mid + n * s * 0.8)[None], O, True)[0] > 0.5), None)
                if k is None:
                    break

                def chord(P_, F, k=k):
                    o, v = F((mid + n * k)[None])[0], F(np.array([[0.0, 0.0], u]))
                    s = crossings(o, v[1] - v[0], P_)
                    lo, hi = s[s < 0], s[s > 0]
                    return (hi[0] - lo[-1]) if len(lo) and len(hi) else None
                c1, c2 = chord(O, lambda P: A(P)), chord(O, lambda P: A(P), 2 * k)
                if c1 is None or c2 is None or abs(c1 - c2) > 0.4 or math.dist(P[0], P[-1]) < 0.75 * c1:       # se cierra de refilón o se tocan sólo en un trozo: no es una medida común
                    break
                sg = math.copysign(1, k) if k else 1 if inside((mid + n * 2.4)[None], O)[0] else -1
                q = [v for v in (chord(red[pid][0]["out"], red[pid][1], k + m * sg) for m in (0, 0.8, 1.6, 3.2)) if v is not None]        # (a 0,8 mm de un borde algo curvo la recta puede cortarlo de refilón: eso no es su largo)
                ch.append((c1, None if not q else q[0] if abs(q[0] - c1) < 2 else min(q, key=lambda v: abs(v - c1))))
            if len(ch) == 2 and None not in ch[0] + ch[1] and abs(ch[0][0] - ch[1][0]) < 0.3:
                d = abs(ch[0][1] - ch[1][1])
                seams.append(d)
                # (la tira del borde de ataque se lija a ras con la punta del ala después de pegarla: 1/4 mm más o menos en 40 cm no es un ajuste)
                t.ok(d <= (1.25 if "_nose_" in a + b else 1.0) + slack, f"{a} con {b}: el borde común mide {ch[0][1]:.1f} y {ch[1][1]:.1f}")
    s = r["stats"]
    n = lambda L, f: f(L) if L else 0
    print(f"{'OK ' if not t.bad else 'MAL'} {name:22s} {dt:4.1f}s planchas {r['count']}{'+' + str(r['sheets_over']) if r['sheets_over'] else ''} (imprimir {pl['summary']['sheets']}) piezas {s['pieces']}/{s['copies']} puntos {s['points']} (sin plantillas "
          f"{s['points_all']}, imprimir {s['points_print']}) medidas {s['measures']} ({s['measures_all']}) pasos {s['steps']} error {worst[0]:.2f} {worst[1]} pestañas {len(tabs)} "
          f"holgura {n([q[0] for q in tabs], min):.1f}–{n([q[0] for q in tabs], max):.1f} uniones {len(seams)} ≤ {n(seams, max):.2f}", flush=True)
    for b in t.bad[:None if verbose else 6]:
        print("     ·", b)
    return not t.bad, s, r["count"]


def main():
    a = sys.argv[1:]
    pick = lambda k, dv: a[a.index(k) + 1] if k in a else dv
    skip = {a.index(k) + 1 for k in ("--var", "--part", "--round", "--sheet", "--t", "--http") if k in a}
    names = [q for i, q in enumerate(a) if not q.startswith("-") and i not in skip]
    names = names or ["plantillas", "clasicos", "servos"] + sorted(os.path.basename(f)[:-5] for f in glob.glob(DES + "/*.json"))
    C = cases(names, pick("--var", "def"))
    if "--auto" in a:                                          # alas nuevas (foam_wing.py), como las pide la página
        C = [(n + ":auto", new_wing(d)) for n, d in C]
    i, n = (int(v) for v in pick("--part", "1/1").split("/"))
    C = C[i - 1::n]
    opt = {"sheet": [float(v) for v in pick("--sheet", "500x700").split("x")], "round": pick("--round", "easy")}
    if "--t" in a:
        opt["thickness"] = float(pick("--t", "5"))
    bad, S = [], []
    for name, d in C:
        try:
            ok, s, c = check(name, d, opt, pick("--http", None), "-v" in a)
            S.append((s["points"], s["points_all"], s["points_print"], s["measures"], s["steps"], c))
        except Exception as e:
            import traceback
            ok = False
            print("MAL", name, repr(e))
            if "-v" in a:
                traceback.print_exc()
        if not ok:
            bad.append(name)
    if S:
        print(f"TOTAL {len(C) - len(bad)}/{len(C)} bien · media por avión: puntos %.0f (sin plantillas %.0f, imprimir %.0f), medidas %.0f, pasos %.0f, planchas %.1f" % tuple(np.mean(S, 0)))
    if bad:
        print("FALLAN:", ", ".join(bad))
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
