"""Foamboard de los aviones de DOS CUERPOS (mech3d/foam_twin.py) y de los seis cuerpos nuevos: los 55 diseños de test_twin.mjs.

    .venv/bin/python docs/avion/tests/test_foam_twin.py [i/n | nombre…] [t=3,5,6]     planos: nada se pisa ni queda suelto, los encajes casan, todo cabe en la plancha;
                                                                                    y en dos cuerpos: tubos y cables pasan libres, el ala asienta en los dos, sin llaves encima
    … test_foam_twin.py pdf CARPETA [nombre…]                                         los PDF en A4 y Carta, SVG y DXF, comprobados
"""
import copy, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, "../../..")), HERE]
import numpy as np
import test_foam as T
from mech3d import aircraft as ac, aircraft_twin as tw, foam_twin as ft, foam_v3 as v3, foam_wing as fw, foamboard as fb

check = T.check


def designs():
    r = subprocess.run(["node", os.path.join(HERE, "test_twin.mjs")], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    return {j["n"]: j["design"] for j in json.loads(r.stdout)["out"]}


def page(d, **q):
    """Lo que manda la página en foamboard."""
    return dict(copy.deepcopy(d), foam={"wing_method": "auto", "thickness": 5, "paper": True, "spar": "foam_box", **q}, build={"method": "foamboard"})


def ring(X, Y, Z, r, n=16):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.vstack([np.c_[X + k * r * np.cos(a), np.full(n, y), Z + k * r * np.sin(a)] for y in Y for k in (1.0, 0.55)])


def two(name, raw):
    d, fo = fb.design_and_foam(raw)
    ctx = fb._ctx()
    parts, tramos, info = v3.build(d, fo, ctx)
    wc, box, ty, t = ctx["W"]["wing"], ctx["box"], tw.y(d), fo["thickness"]
    S = T.solids(parts)
    by = {p.id: p for p in parts}
    hit = lambda P, skip=(): {p.id: int(n) for p, s, *_ in S if p.id not in skip for n in [s.inside(P, 0.05).sum()] if n}
    # tubos: el gordo está, cruza los dos cuerpos, y ni él ni el fino tocan espuma
    L = ft.of(wc)
    big = next((q for q in L if q["main"]), None)
    if check(big is not None, f"{name}: sin tubo gordo"):
        check(big["end"] >= tw.straight_to(d) + 59, f"{name}: el tubo gordo acaba a {big['end']:.0f}")
        weak = any(w["lvl"] == "bad" and "se queda corto" in w["msg"] for w in ctx["warns"])
        check((ft.one_leg(wc) < ft.S_C) != weak, f"{name}: tubo de Ø{big['d']} a {ft.one_leg(wc):.0f} MPa sobre un cuerpo")
    for q in L:
        if q["sunk"]:                                        # hundido en la cara de abajo: no asoma por fuera, no toca la de arriba y su ranura está en el plano
            for v in np.linspace(0, q["end"], 9):
                x, R, z = q["X"] - wc.xle(v), fw._raw(wc, v), ft._zloc(wc, q, v)
                u = np.linspace(-q["d"] / 2, q["d"] / 2, 9)
                arc = np.sqrt(np.maximum((q["d"] / 2) ** 2 - u ** 2, 0))
                check((z - arc - np.interp(x + u, R["g"], R["zl"])).min() > 0.3, f"{name}: el tubo Ø{q['d']} asoma por debajo en {v:.0f}")
                check((np.interp(x + u, R["g"], R["up"] - R["tu"]) - z - arc).min() > 0, f"{name}: el tubo Ø{q['d']} toca la cara de arriba en {v:.0f}")
            low = [p for p in parts if p.id.startswith("wing_1") or p.id.startswith("wing_2")]
            n = sum(1 for p in low for r in p.paths if r["type"] == "remove" and r.get("what") == "foam" and abs(abs(fb._area(r["pts"])) / np.ptp(np.asarray(r["pts"])[:, 0]) - q["d"] - 0.6) < 0.4)
            check(n >= 2, f"{name}: falta la ranura del tubo Ø{q['d']} ({n})")
        h = hit(ring(q["X"], np.arange(-q["end"], q["end"] + 0.1, 1.7), q["Z"], q["d"] / 2), [p.id for p in parts if p.id.startswith("wing_") and p.id[5:].isdigit()] if q["sunk"] else ())
        check(not h, f"{name}: el tubo Ø{q['d']} toca {h}")
        lo = float(ft._zloc(wc, q, 0.0) - q["d"] / 2 - np.interp(q["X"] - wc.xle(0), fw._raw(wc, 0.0)["g"], fw._raw(wc, 0.0)["zl"] + fw._raw(wc, 0.0)["tl"]))
        check(lo < 4.0, f"{name}: el tubo Ø{q['d']} queda {lo:.1f} mm por encima de la cara de abajo")
        T.STAT = getattr(T, "STAT", {})
        T.STAT[name, q["d"]] = round(lo, 1)
    # cables: un conector de 8 × 3 pasa de un cuerpo al otro por detrás del tubo, y baja a cada cuerpo
    if big and ft.cable(wc):
        x = big["X"] + big["d"] / 2 + 0.6
        zl = lambda y: float(wc.world(y, [x - wc.xle(y) + 4], float(np.interp(x - wc.xle(y) + 4, fw._raw(wc, y)["g"], fw._raw(wc, y)["zl"] + fw._raw(wc, y)["tl"])))[0, 2])
        P = np.array([(x + u, y, zl(abs(y)) + 0.5 + w) for y in np.arange(-ty, ty + 0.1, 1.5) for u in (0, 4, 8) for w in (0, 3)])
        check(not hit(P), f"{name}: los cables no pasan: {hit(P)}")
        H = [q["pts"] for _, _, ps in wc.tr for p in [ps["skin"]] for q in p.paths if q["type"] == "cut" and q.get("hole") and not q.get("window")]
        check(len(H) >= 1, f"{name}: sin salida de cables")
    # llaves: ninguna encima de un cuerpo
    za, zb = ty - d["fuselage"]["width"] / 2, ty + d["fuselage"]["width"] / 2
    for p in parts:
        if p.group == "key" and getattr(p, "wing", None):
            Y = np.abs(np.vstack([s.mesh()[0] for s in p.sols])[:, 1])
            check(not ((Y > za) & (Y < zb)).any(), f"{name}: «{p.name}» cae encima de un cuerpo")
    # el ala asienta en los costados de los dos cuerpos: a menos de 1 mm en casi todo lo largo
    c = box.cross[0]
    check(c["mode"] == "saddle", f"{name}: el ala no va encima ({c['mode']})")
    # dos cuerpos de verdad: las piezas del cuerpo, en pares, y la distancia entre centros es la del diseño
    body = [p for p in parts if getattr(p, "twin", False)]
    check(len(body) > 9 and all(p.qty % 2 == 0 for p in body), f"{name}: piezas del cuerpo sin pareja")
    for p in (p for p in body if p.sols):
        V = np.vstack([v for s in p.sols for v in ([s.mesh()[0]] + ([s.mesh()[0] * (1, -1, 1)] if s.both else []))])
        R, I = V[V[:, 1] > 0], V[V[:, 1] < 0]
        check(len(R) == len(I) and np.abs(np.sort(R[:, 0]) - np.sort(I[:, 0])).max() < 0.01 and abs(R[:, 1].mean() - I[:, 1].mean() - 2 * ty) < 0.3, f"{name}: «{p.name}» no está igual en los dos cuerpos")
    # cola: una placa que llega a los dos, con el timón entre ellos y una deriva en cada uno
    h, v = by.get("htail") or by.get("htail_half"), by.get("vtail")
    if check(h is not None and v is not None and v.qty == 2, f"{name}: cola incompleta"):
        Y = np.abs(np.vstack([s.mesh()[0] for s in h.sols])[:, 1]).max()
        check(Y > ty + box.half(box.X1) + 2, f"{name}: el estabilizador ({Y:.0f}) no pasa de los cuerpos ({ty:.0f})")
        E = [np.abs(s.mesh()[0][:, 1]).max() for s in h.sols if s.group == "ctrl"]
        check(E and max(E) < ty - t / 2 - 2, f"{name}: el elevador toca la deriva")
    pl = fb.plans(raw)
    s = " ".join(pl["summary"]["steps"])
    check(f"{2 * ty:.0f} mm" in s and "dos cuerpos iguales" in s, f"{name}: los pasos no hablan de los dos cuerpos")
    bad = [w["msg"] for w in pl["warnings_detail"] if w["lvl"] == "bad" and "se queda corto" not in w["msg"]]
    check(pl["summary"]["balance"] and not bad, f"{name}: {bad}")


if __name__ == "__main__":
    a = sys.argv[1:]
    D = designs()
    if a and a[0] == "pdf":
        for n in a[2:] or ["racer 1500"]:
            raw = page(D[n])
            for pg in ("A4", "Letter"):
                data, _ = fb.pdf(raw, pg)
                open(os.path.join(a[1], f"{n.replace(' ', '_')}_{pg}.pdf"), "wb").write(data)
                T.OUT = a[1]
                T.check_pdf(n.replace(" ", "_"), data, fb.plans(raw), pg)
            T.check_svg(n, fb.svg_zip(raw)[0], fb.plans(raw))
            T.check_dxf(n, fb.dxf_zip(raw)[0], fb.plans(raw))
    else:
        th = next((q[2:].split(",") for q in a if q.startswith("t=")), ["5"])
        a = [q for q in a if not q.startswith("t=")]
        N = list(D)
        for q in a:
            N = [x for x in N if x in N[int(q.split("/")[0]) - 1::int(q.split("/")[1])]] if re.fullmatch(r"\d+/\d+", q) else N
        w = [q for q in a if not re.fullmatch(r"\d+/\d+", q)]
        N = [x for x in N if not w or x in w]
        C = [(f"{n} t{t}", D[n], dict(page({}, thickness=float(t))["foam"])) for n in N for t in th]
        for n, d, f in C:
            if tw.y_of(d):
                try:
                    two(n, dict(copy.deepcopy(d), foam=f, build={"method": "foamboard"}))
                except Exception as e:
                    check(False, f"{n}: {type(e).__name__} {e}")
        T.v3(pool=lambda: C, only="")
        print("holgura de los tubos sobre la cara de abajo:", getattr(T, "STAT", {}))
    print("\nFALLOS:" if T.FAILS else f"\n{T.NCHK[0]} comprobaciones, 0 fallos", *["\n - " + str(q)[:400] for q in T.FAILS[:60]])
    sys.exit(bool(T.FAILS))
