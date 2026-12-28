"""BALSA §9.2: piezas partidas y planchas, medidas con otras cuentas (no con las de balsa_sheets).
`docs/avion/tests/heavy.sh .venv/bin/python docs/avion/tests/test_balsa_sheets.py [tipo…] [--todo]`   --todo: los 14 aviones que salen, también en pulgadas (unos 2 min)"""
import json, math, os, sys, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
from mech3d import balsa, balsa_geo as geo, balsa_sheets as bs  # noqa: E402

bad = []


def ok(c, what):
    if not c:
        bad.append(what)
        print("  MAL", what, flush=True)
    return c


def design(t, size="def", **b):
    raw = json.load(open(os.path.join(ROOT, "docs", "avion", "tests", "designs", t + ".json"), encoding="utf-8"))["designs"][size]
    return dict(raw, build={"method": "balsa"}, balsa=b)


def good():
    """Los (tipo, tamaño) que salen."""
    for t in balsa.DATA["types_ok"]:
        for s in ("min", "def", "max"):
            if balsa.support(design(t, s))["ok"]:
                yield t, s


def seg_dist(P, Q, cp=True, cq=True):
    """Distancia mínima entre dos quebradas (lado a lado, con los cuatro extremos de cada par): otra cuenta que la de balsa_laser."""
    seg = lambda A, c: (A if c else A[:-1], np.roll(A, -1, 0) if c else A[1:])
    (a, b), (c, d) = seg(np.asarray(P, float), cp), seg(np.asarray(Q, float), cq)

    def pt(p, u, v):
        e = v - u
        t = np.clip(((p[:, None] - u) * e).sum(-1) / np.maximum((e * e).sum(-1), 1e-18), 0, 1)
        return np.hypot(*np.moveaxis(p[:, None] - u - t[..., None] * e, -1, 0))
    X = lambda o, p, q: (p[..., 0] - o[..., 0]) * (q[..., 1] - o[..., 1]) - (p[..., 1] - o[..., 1]) * (q[..., 0] - o[..., 0])
    A, B, C, D = a[:, None], b[:, None], c[None], d[None]
    if ((X(A, B, C) * X(A, B, D) < 0) & (X(C, D, A) * X(C, D, B) < 0)).any():
        return 0.0
    return min(pt(a, c, d).min(), pt(b, c, d).min(), pt(c, a, b).min(), pt(d, a, b).min())


def simple(P):
    A = np.asarray(P, float)
    B, n = np.roll(A, -1, 0), len(A)
    X = lambda o, p, q: (p[..., 0] - o[..., 0]) * (q[..., 1] - o[..., 1]) - (p[..., 1] - o[..., 1]) * (q[..., 0] - o[..., 0])
    i, j = np.triu_indices(n, 2)
    k = ~((i == 0) & (j == n - 1))
    i, j = i[k], j[k]
    return not ((X(A[i], B[i], A[j]) * X(A[i], B[i], B[j]) < 0) & (X(A[j], B[j], A[i]) * X(A[j], B[j], B[i]) < 0)).any()


def test(raw, tag, stats):
    t0 = time.time()
    pl, m = balsa.full(raw)
    dt = time.time() - t0
    b, S = pl["balsa"], pl["sheets"]
    ok(pl["support"]["ok"] and S, f"{tag}: sin planchas")
    ids = {p["id"]: p for p in pl["parts"]}
    # --- piezas
    for p in m.parts:
        C = [p.out, *p.holes]
        ok(geo.area(p.out) > 0 and all(geo.area(h) < 0 for h in p.holes), f"{tag} {p.id}: sentido del contorno")
        for q in C:
            ok(simple(q), f"{tag} {p.id}: contorno que se cruza")
            ok(np.hypot(*(np.roll(q, -1, 0) - q).T).min() >= 0.0199, f"{tag} {p.id}: lado diminuto")
        for i, h in enumerate(p.holes):
            ok(geo.inside(h, p.out).all(), f"{tag} {p.id}: agujero fuera")
            g = min(seg_dist(h, q) for q in [p.out, *p.holes[:i]])
            rod = any(f.id.startswith("rod") and np.abs(f.pts.mean(0) - h.mean(0)).max() < 0.5 for f in p.feats)
            stats["rod"] = min(stats["rod"], g) if rod else stats["rod"]
            ok(g >= (0.5 if rod else 1.45), f"{tag} {p.id}: agujero {np.round(h.mean(0))} a {g:.2f} mm del borde o de otro")       # la varilla puede ir a 0,5 de la chapa (§3.5)
        # --- partidas y vueltas a juntar
        if p.pieces:
            a = sum(abs(geo.area(o)) - sum(abs(geo.area(h)) for h in hs) for _, o, hs, _ in p.pieces)
            ok(abs(a - p.area()) < 1e-3 * p.area(), f"{tag} {p.id}: los trozos suman {a:.1f} de {p.area():.1f}")
            ok(len({q[0] for q in p.pieces}) == len(p.pieces), f"{tag} {p.id}: letras repetidas")
            for i, (_, o, hs, _) in enumerate(p.pieces):
                ok(simple(o) and geo.area(o) > 0, f"{tag} {p.id}: trozo cruzado")
                g = np.random.default_rng(1).uniform(o.min(0), o.max(0), (300, 2))        # puntos al azar: dentro del trozo = dentro de la pieza y de ningún otro
                g = g[geo.inside(g, o)]
                for h in hs:
                    g = g[~geo.inside(g, h)]
                near = np.array([seg_dist(q[None].repeat(2, 0), p.out, False) for q in g]) if len(g) else np.zeros(0)
                g = g[near > 0.05]
                ok(geo.inside(g, p.out).all() and not any(geo.inside(g, h).any() for h in p.holes), f"{tag} {p.id}: trozo que se sale")
                ok(all(geo.inside(g, q[1]).sum() == 0 for j, q in enumerate(p.pieces) if j != i), f"{tag} {p.id}: trozos encimados")
        elif p.split == "no":
            ok(len(p.pieces) == 0, f"{tag} {p.id}: no se podía partir")
    # --- cortes del lateral y del alma donde no estorban
    z, wi = m.info["wing"], m.info["wing"]
    for p in m.parts:
        if not p.pieces or p.split not in ("zig", "splice"):
            continue
        cuts = [f.pts[:, 0].mean() for f in p.feats if f.id.startswith("splice_")]
        ok(cuts or np.ptp(p.out[:, 0]) <= bs.longest(b, p.mat)[0], f"{tag} {p.id}: sin tapajuntas")
        slots = [f for f in p.feats if f.kind in ("slot", "notch") and not f.id.startswith("splice")]
        warned = any(p.name in w["msg"] for w in pl["warnings_detail"])
        for c in cuts:
            d = min([abs(f.pts[:, 0] - c).min() for f in slots], default=99)
            if p.split == "zig" and not warned:
                u = p.frames[0][0].u
                ok(not u(wi["x_le"]) < c < u(wi["x_te"]), f"{tag} {p.id}: cortado bajo el ala")
                ok(d >= 24.4, f"{tag} {p.id}: corte a {d:.0f} mm de una cuaderna")
            if p.split == "splice":
                ok(d >= 8 and not any(q[:, 0].min() - 1 < c < q[:, 0].max() + 1 for q, _ in p.marks), f"{tag} {p.id}: corte en un pie o una ranura")
                ok(c > bs_reach(raw), f"{tag} {p.id}: corte dentro del alcance de la varilla")
    # --- planchas
    copies = {}
    for s in S:
        T = b["table"] if s["mat"] == "balsa" else b["ply"]
        lim = (max(b["bed"]), min(b["bed"])) if b["bed"] else T
        ok(s["w"] <= min(T[0], lim[0]) + 1e-6 and s["h"] <= min(T[1], lim[1]) + 1e-6, f"{tag} plancha {s['index']}: {s['w']} × {s['h']} no entra en la máquina")
        L = []
        for q in s["parts"]:
            p = ids[q["id"]]
            copies[q["id"], q["piece"], q["mirror"]] = copies.get((q["id"], q["piece"], q["mirror"]), 0) + 1
            ok((s["mat"], s["t"]) == (p["mat"], p["t"]), f"{tag} {q['id']}: otra madera")
            strict = s["mat"] == "balsa" or m.part(q["id"]).grain == "strict"
            ok(q["rotation"] in ((0, 180) if strict else (0, 90, 180, 270)), f"{tag} {q['id']}: veta atravesada ({q['rotation']}°)")
            cut = [np.array(x["pts"]) for x in q["paths"] if x["type"] == "cut"]
            P = np.vstack(cut)
            ok(P.min() >= 2.998 and P[:, 0].max() <= s["w"] - 2.998 and P[:, 1].max() <= s["h"] - 2.998, f"{tag} plancha {s['index']}: {q['id']} se sale del margen")
            src = next((k[1] for k in m.part(q["id"]).pieces if k[0] == q["piece"]), m.part(q["id"]).out)
            ok(abs(geo.length(cut[0], True) - geo.length(src, True)) < 0.05 and abs(geo.area(cut[0]) - abs(geo.area(src))) < 0.5, f"{tag} {q['id']}: cambió de forma")
            for x in q["paths"]:                                # el número, lejos de todo corte
                if x["type"] == "text":
                    w, h = bs.text_size(x["text"], x["size"])
                    w, h = (h, w) if x.get("angle") else (w, h)
                    c = np.array(x["pts"][0])
                    box = geo.rect(c[0] - w / 2, c[1] - h / 2, c[0] + w / 2, c[1] + h / 2)
                    ok(geo.inside(box, cut[0]).all() and min(seg_dist(box, k) for k in cut) >= (0.95 if x["size"] >= 3 else 0.48), f"{tag} {q['id']}: número encima de un corte")
                    stats["num"] += 1
            L.append((q["id"], cut[0]))
        gap = 2.0 if s["mat"] == "balsa" else 3.0
        for i in range(len(L)):
            for j in range(i):
                A, B = L[i][1], L[j][1]
                if (A.min(0) > B.max(0) + gap).any() or (B.min(0) > A.max(0) + gap).any():
                    continue
                g = seg_dist(A, B)
                ok(g >= gap - 0.002 and not geo.inside(A[:1], B)[0] and not geo.inside(B[:1], A)[0], f"{tag} plancha {s['index']}: {L[i][0]} y {L[j][0]} a {g:.2f} mm")
    for s in S:                                                 # `per` trozos así salen de verdad de una tabla
        T = b["table"] if s["mat"] == "balsa" else b["ply"]
        ok(s["per"] == max(1, math.floor(T[0] / s["w"] + 1e-6)) * max(1, math.floor(T[1] / s["h"] + 1e-6)), f"{tag} plancha {s['index']}: {s['per']} por tabla")
    red = [w["msg"] for w in pl["warnings_detail"] if w["lvl"] == "bad"]
    for p in pl["parts"]:
        for pc in p["pieces"] or [""]:
            R, Lf = copies.get((p["id"], pc, False), 0), copies.get((p["id"], pc, True), 0)
            if not R and any(f"«{p['name']}» no cabe" in w for w in red):
                stats["no cabe"].append(f"{tag} {p['name']}")
                continue
            ok(R + Lf == p["qty"] and (Lf == p["qty"] // 2 if p["mirror"] else Lf == 0), f"{tag} {p['id']}{pc}: {R}+{Lf} copias de {p['qty']}")
        ok(sorted(set(p["sheets"])) == sorted({s["index"] for s in S for q in s["parts"] if q["id"] == p["id"]}), f"{tag} {p['id']}: planchas mal apuntadas")
    use = {}
    for s in S:
        use.setdefault((s["mat"], s["t"]), []).append(sum(q["area_mm2"] for q in s["parts"]) / (s["w"] * s["h"]))
    stats["use"] += [np.mean(v) for v in use.values() if len(v) > 1]
    stats["t"].append(dt)
    print(f"{tag:28} {len(m.parts):3} piezas, {len(S):2} planchas, {dt:.1f} s   " + " ".join(f"{k[0]}{k[1]:g}:{len(v)}×{100 * np.mean(v):.0f}%" for k, v in use.items()), flush=True)


def bs_reach(raw):
    z = balsa._check(balsa._plain(raw))[5]
    return z["reach"] - 3


def units():
    """El cortador de polígonos y las celdas, con casos de lápiz y papel."""
    O = geo.rect(0, 0, 100, 40)
    H = geo.cw(geo.rect(45, 10, 55, 30))
    got = bs.slice_part(O, [H], [(50, -5), (50, 45)])            # por en medio de un agujero: queda como muesca
    ok(len(got) == 2 and all(abs(geo.area(o) - 1900) < 1e-6 and not h for o, h in got), "corte por un agujero")
    U = geo.arr([(0, 0), (100, 0), (100, 40), (70, 40), (70, 15), (30, 15), (30, 40), (0, 40)])
    got = bs.slice_part(U, [], [(-5, 25), (105, 25)])            # una U cortada a lo ancho: tres trozos
    ok(sorted(round(geo.area(o)) for o, _ in got) == [450, 450, 2100], f"corte de una U: {[geo.area(o) for o, _ in got]}")
    got = bs.slice_part(O, [H], [(0, -5), (0, 45)])              # justo por un lado: no revienta
    ok(abs(sum(geo.area(o) - sum(abs(geo.area(h)) for h in hs) for o, hs in got) - 3800) < 0.5, "corte pegado al borde")
    mk = bs.cut_marks([(geo.arr([(10, 20), (90, 20)]), False)], [(50, -5), (50, 45)], bs.slice_part(O, [], [(50, -5), (50, 45)]))
    ok([len(q) for q in mk] == [1, 1] and abs(sum(geo.length(q[0][0]) for q in mk) - 80) < 1e-6, "marca partida")
    sh = [{"w": 370.0, "per": 2}] * 3 + [{"w": 333.3, "per": 3}] * 4
    ok(bs.tables(sh) == 4, "tablas que hay que comprar")
    M = bs.raster(geo.rect(0, 0, 10, 5))
    ok(M.shape == (5, 10) and M.all(), "celdas de un rectángulo")
    P = geo.circle(20, 20, 20)
    M = bs.raster(P)
    g = np.random.default_rng(3).uniform(0, 40, (4000, 2))
    q = g[geo.inside(g, P)]
    ok(M[q[:, 1].astype(int), q[:, 0].astype(int)].all() and M.sum() < math.pi * 400 + 170, "celdas de un círculo")


if __name__ == "__main__":
    t0 = time.time()
    stats = {"rod": 9.0, "use": [], "t": [], "num": 0, "no cabe": []}
    units()
    every, only = "--todo" in sys.argv, [a for a in sys.argv[1:] if not a.startswith("-")]
    for t, s in good():
        if only and t not in only:
            continue
        test(design(t, s), f"{t} {s}", stats)
        if every or (t, s) in (("trainer", "def"), ("glider", "def")):
            test(design(t, s, units="in"), f"{t} {s} pulgadas", stats)
    for t in ("trainer", "bush"):
        if only and t not in only:
            continue
        for mac in balsa.DATA["machines"]:
            if mac["id"] != "diode40":
                test(design(t, machine=mac["id"], **({"bed": [210, 297]} if mac["id"] == "own" else {})), f"{t} {mac['id']}", stats)
        test(design(t, cut="knife"), f"{t} cúter", stats)
    test(design("trainer", table=[1000, 75]), "trainer tabla de 75", stats)
    ok(max(stats["t"]) < 15, f"el cálculo más lento tarda {max(stats['t']):.1f} s")
    print(f"aprovechamiento medio (grupos de más de una plancha): {100 * np.mean(stats['use']):.0f} %  ·  lo más lento {max(stats['t']):.1f} s  ·  {stats['num']} números  ·  {time.time() - t0:.0f} s")
    print(f"el agujero de varilla más justo queda a {stats['rod']:.2f} mm del borde de su costilla")
    if stats["no cabe"]:
        print("no caben (avisado en rojo):", "; ".join(stats["no cabe"]))
    print("TODO BIEN" if not bad else f"{len(bad)} FALLOS")
    sys.exit(bool(bad))
