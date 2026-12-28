"""Pruebas del servo del ala en foamboard: acostado (hueco en la cara de abajo, marca de pegado, carenado, pasos) y de pie (como siempre).

Uso:  .venv/bin/python test_foam_servo.py flat  [i/n | nombre…]  → los tipos con sus servos puestos solos: hueco = servo, nada partido, carenado, taller de doblado
      .venv/bin/python test_foam_servo.py force [i/n | nombre…]  → lo mismo con la otra postura puesta a mano y con otras formas de hacer el ala
      .venv/bin/python test_foam_servo.py files [nombre…]        → plantillas PDF, láser SVG y DXF, trazado con regla y guía llevan el hueco
      .venv/bin/python test_foam_servo.py old CARPETA_ANTES      → un diseño con servos puestos a mano sin «pose» da las mismas piezas que antes, trazo a trazo
i/n = parte i de n. Nada de esto es una prueba de vuelo."""
import copy, glob, json, math, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [ROOT, HERE]

import numpy as np
from mech3d import aircraft as ac, foamboard as fb, foam_fold as ff, foam_servo as fs, radio_links as rl

FAILS, NCHK = [], [0]


def check(ok, msg):
    NCHK[0] += 1
    if not ok:
        FAILS.append(msg)
        print("   MAL:", msg)
    return ok


def names():
    return sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(HERE, "designs", "*.json")))


def design(k, var="def", **foam):
    d = json.load(open(os.path.join(HERE, "designs", k + ".json")))["designs"][var]
    d.pop("radio", None)
    d["build"], d["foam"] = {"method": "foamboard"}, {"wing_method": "auto", **foam}
    return d


def with_servos(d, pose=None):
    r = json.loads(json.dumps(rl.strip(rl.auto_response(d, "foamboard"))))["radio"]
    if pose:                                                  # como si la persona la cambiara en la ficha
        r.pop("auto", None)
        for s in r["servos"]:
            if s["mount"] == "wing":
                s["pose"] = pose
    return dict(d, radio=r)


def seg_hit(P, L):
    """¿La línea abierta L entra en el polígono P?"""
    L = np.asarray(L, float)
    Q = np.vstack([a + (b - a) * np.linspace(0, 1, 40)[:, None] for a, b in zip(L[:-1], L[1:])])
    return bool(fb._pip_many(Q, P).any())


def one(tag, d, want=None):
    dd, foam = fb.design_and_foam(d)
    res = rl.check(dict(dd, _foam=foam), "foamboard")
    pl = fb.plans(d)
    G = ff._rebuild(dd, foam)
    t, n = foam["thickness"], 0
    holes = [(p["id"], q) for p in pl["parts"] if p["id"].startswith("wing") for q in p["paths"] if q["type"] == "cut" and q.get("hole") and len(q["pts"]) >= 6]
    for s in res["servos"]:
        q = res["_rs"].pose.get(s["id"])
        if q is None or s["mount"] != "wing" or s["side"] == "L":
            continue
        c = res["_pl"].ctls[next(l["control"] for l in res["links"] if l["servo"] == s["id"])]
        if want:
            check(q.flat == (want == "flat") or not q.flat, f"{tag} {s['id']}: se pidió {want}")
        if not q.flat:
            continue
        n += 1
        w = G["W"][c.kind]
        m = w.method if G["v3"] else G["foam"]["wing_method"]
        tr = [v[:2] for v in w.tr] if G["v3"] else G["tramos"]
        e = min(w.ctrls, key=lambda o: abs(o["sa"] - c.sa) + abs(o["sb"] - c.sb))
        k, sl = next(((i, v) for i, v in enumerate(w.servo_slot(e, x, m) for x in tr) if v is not None), (None, None))
        if not check(isinstance(sl, dict) and sl.get("corte"), f"{tag} {s['id']}: los planos no llevan su hueco ({sl})"):
            continue
        X = w.xle(sl["yc"]) + 0.5 * (sl["xf"] + sl["xb"])
        dy = abs(abs(q.center[1]) - (sl["yc"] + (w.S.y0 if hasattr(w.S, "y0") else 0.0)))
        check(abs(q.center[0] - X) < 0.5, f"{tag} {s['id']}: el servo dibujado está a {q.center[0] - X:.1f} mm (cuerda) de su hueco")
        P = q.pts(step=2.0)
        rel = np.c_[P[:, 0] - X, (P - q.center) @ (q.w if s["side"] != "L" else -q.w)]
        C = np.array(sl["corte"])
        check(fb._pip_many(rel * 0.985, C).all(), f"{tag} {s['id']}: el servo no entra entero por su corte")
        real = max(q.T["W"] - w.servo_room(sl, m), 0.0)
        check(abs(real - q.meta["protrude"]) < 0.55, f"{tag} {s['id']}: dice que asoma {q.meta['protrude']} y en lo construido son {real:.1f}")
        check(abs(sl["asoma"] - real) < 0.06, f"{tag} {s['id']}: asoma del hueco")
        # el hueco en su pieza: entero dentro, sin partir líneas, varillas, ventanas ni la bisagra
        p = next((p for p in pl["parts"] if p["id"] == f"{c.kind}_{k + 1}"), None)
        if not check(p is not None, f"{tag} {s['id']}: ninguna pieza del ala lleva el corte"):
            continue
        A0 = abs(fb._area(C))
        H = min((h for i, h in holes if i == p["id"] and not h.get("window")), key=lambda h: abs(abs(fb._area(h["pts"])) - A0), default=None)
        if not check(H is not None and abs(abs(fb._area(H["pts"])) - A0) < 0.06 * A0, f"{tag} {s['id']}: el corte de {p['id']} no mide lo que el servo"):
            continue
        Q, O = np.asarray(H["pts"], float), np.asarray(next(r["pts"] for r in p["paths"] if r["type"] == "cut" and r["closed"]), float)
        check(fb._pip_many(Q, O).all() and ac._seg_dist(Q, O, np.roll(O, -1, 0)).min() >= 2.0, f"{tag} {p['id']}: el hueco se sale o deja menos de 2 mm al borde")
        for r in p["paths"]:
            if r is H or r["type"] == "text" or r.get("arrow"):
                continue
            if not r["closed"] and (r["type"] in ("bevel", "bfold", "cut", "score") or r["type"] == "ref" and any(v in str(r.get("name", "")) for v in ("Alma", "arguero", "tubo", "brocheta"))):
                check(not seg_hit(Q, r["pts"]), f"{tag} {p['id']}: el hueco parte una línea «{r['type']} {r.get('name', '')}»")
            if r["closed"] and (r.get("hole") or r["type"] == "remove" and r.get("what") == "foam"):
                R = np.asarray(r["pts"], float)
                check(not fb._pip_many(Q, R).any() and not fb._pip_many(R, Q).any() and not seg_hit(Q, np.vstack([R, R[:1]])), f"{tag} {p['id']}: el hueco pisa {'una ventana' if r.get('window') else 'otro hueco o una ranura'}")
        if w.tech and m == "ft_fold":
            from mech3d import foam_wing as fw
            for y in fw.rib_stations(w):
                check(y + t / 2 <= sl["ya"] or y - t / 2 >= sl["yb"], f"{tag} {s['id']}: una costilla ({y:.0f}) cae en el servo ({sl['ya']:.0f}–{sl['yb']:.0f})")
        # carenado
        fa = next((v for v in pl["parts"] if v["id"] == "servo_fairing_" + c.id.rsplit(".", 1)[0].replace(".", "_")), None)
        nl = fs.layers(q.meta["protrude"], t)
        check(bool(fa) == bool(nl), f"{tag} {s['id']}: asoma {q.meta['protrude']} y carenado = {bool(fa)}")
        if fa:
            # la varilla sale por la boca del carenado sin tocar sus paredes, en todo el recorrido
            L, lk = next((l["_L"], l) for l in res["links"] if l["servo"] == s["id"])
            F = np.array(fs.fairing(dict(sl, asoma=q.meta["protrude"], varillas=fs.rods(q, lk, X)), t, -200.0, max(v[0] for v in C) + 5.0))
            up = -np.array(q.meta["abajo"], float)
            skin = q.meta["protrude"] - q.T["W"] / 2                  # la piel de abajo, medida desde el centro del servo
            hit = 0
            for th in np.linspace(min(lk["th_up"], lk["th_dn"]), max(lk["th_up"], lk["th_dn"]), 7):
                A, H = L.A(th), L.H(L.delta(th) or 0.0)
                R = A + (H - A) * np.linspace(0, 1, 120)[:, None]
                z = (R - q.center) @ up
                k_ = (z < skin) & (z > skin - nl * t)
                hit += int(fb._pip_many(np.c_[R[:, 0] - X, (R - q.center) @ q.w][k_], F).sum()) if k_.any() else 0
            check(hit == 0, f"{tag} {s['id']}: la varilla toca el carenado")
            check(fa["foam"] and fa["qty"] % ((2 if s["side"] == "R" else 1) * nl) == 0 and nl * t >= q.meta["protrude"] - 0.55, f"{tag}: carenado de {nl} capas para {q.meta['protrude']} mm")
    return pl, res, n


def run(tag, d, want=None):
    t0 = time.time()
    try:
        pl, res, n = one(tag, d, want)
        D = json.loads(ff.fold_json(d))
        k = [s["title"] for s in D["steps"] if s["title"].endswith(": servos")]
        w = [s for s in res["servos"] if s["mount"] == "wing" and s["ok"]]
        check(bool(k) == bool(w), f"{tag}: pasos de servo {k} con {len(w)} servos en el ala")
        check(sum(e["id"].startswith("x_servo_") for e in D["extras"]) == len(w), f"{tag}: servos dibujados al armar")
        check(not D.get("debug"), f"{tag}: taller de doblado: {D.get('debug')}")
        pr = [q.meta["protrude"] for s in res["servos"] for q in [res["_rs"].pose.get(s["id"])] if q is not None and q.flat and s["side"] != "L"]
        print(f"{tag:42s} acostados {n}  asoma {pr}  carenados {sum(v['id'].startswith('servo_fairing') for v in pl['parts'])}  avisos {len(pl['warnings'])}  {time.time() - t0:.0f} s", flush=True)
    except Exception as e:
        import traceback
        check(False, f"{tag}: {type(e).__name__}: {e} · {traceback.format_exc().splitlines()[-3].strip()}")


def pick(L, a):
    if a and "/" in a[0]:
        i, n = map(int, a[0].split("/"))
        return L[i - 1::n]
    return [x for x in L if not a or x in a]


def main():
    m, a = sys.argv[1], sys.argv[2:]
    if m == "flat":
        for k in pick(names(), a):
            run(k, with_servos(design(k)))
    elif m == "force":
        V = [dict(wing_method="ft_fold"), dict(wing_method="kfm2"), dict(wing_method="flat", spar="carbon"), dict(wing_method="shells", thickness=3), dict(wing_method="skin", wing_opts={"windows": True}), dict(wing_method="solid")]
        for i, k in enumerate(names()):
            if k not in pick(names(), a):
                continue
            v = V[i % len(V)]
            d = design(k, ("min", "max")[i % 2], **v)
            run(f"{k}/{','.join(f'{x}={y}' for x, y in v.items())}", with_servos(d, "flat"), "flat")
    elif m == "files":
        files(a or ["trainer", "glider", "fw_zagi"])
    elif m == "old":
        old(a[0], a[1:])
    print(f"{NCHK[0]} comprobaciones, {len(FAILS)} mal")
    sys.exit(bool(FAILS))


def files(L):
    import io, zipfile
    from mech3d import foam_guide as fg, foam_trace as ft
    for k in L:
        d = with_servos(design(k), "flat")
        pdf = fb.pdf(d, "A4")[0]
        check(pdf[:4] == b"%PDF", f"{k}: PDF")
        for f, nm in ((fb.svg_zip, "svg"), (fb.dxf_zip, "dxf")):
            z = zipfile.ZipFile(io.BytesIO(f(d)[0]))
            tx = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.lower().endswith(nm))
            check(len(tx) > 1000, f"{k}: {nm}")
        g = fg.guide(d, "A4")[0]
        check(g[:4] == b"%PDF" and len(g) > 20000, f"{k}: guía")
        T = ft.trace(d) if hasattr(ft, "trace") else None
        print(k, "pdf", len(pdf), "guía", len(g), "trazado", type(T).__name__, flush=True)


SNIP = """
import json, sys
sys.path.insert(0, %r)
from mech3d import foamboard as fb
d = json.load(open(sys.argv[1]))
pl = fb.plans(d)
json.dump([[p["id"], p["qty"], p["paths"]] for p in pl["parts"]], open(sys.argv[2], "w"))
"""


def old(base, L):
    """El mismo diseño (servos puestos por el programa de antes y luego «tocados a mano»: sin `auto` ni `pose`), con el código de antes y con el de ahora."""
    tmp = os.environ.get("MECH3D_WORK", "/tmp")
    os.makedirs(tmp, exist_ok=True)
    mk = "import json,sys\nsys.path.insert(0, %r)\nfrom mech3d import radio_links as rl\nd=json.load(open(sys.argv[1]))\nd['radio']=json.loads(json.dumps(rl.strip(rl.auto_response(d,'foamboard'))))['radio']\nd['radio'].pop('auto')\njson.dump(d,open(sys.argv[1],'w'))" % base
    for k in L or ["trainer", "glider", "fw_zagi", "biplane", "jet_edf"]:
        f = os.path.join(tmp, f"old_{k}.json")
        json.dump(design(k), open(f, "w"))
        subprocess.run([sys.executable, "-c", mk, f], check=True, cwd=base)
        out = []
        for r in (base, ROOT):
            o = os.path.join(tmp, f"old_{k}_{len(out)}.json")
            subprocess.run([sys.executable, "-c", SNIP % r, f, o], check=True, cwd=r)
            out.append(json.load(open(o)))
        A, B = out
        dif = [a[0] for a, b in zip(A, B) if a != b]
        check(A == B, f"{k}: de pie ya no sale igual que antes ({len(A)} / {len(B)} piezas; {dif[:5]})")
        print(k, len(A), "piezas", "iguales" if A == B else dif, flush=True)


if __name__ == "__main__":
    main()
