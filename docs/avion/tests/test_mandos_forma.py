"""Alerón, flap, flaperón y elevón tienen que SEGUIR la forma del ala, cerrados y con sitio para girar (docs/avion/specs/mandos_forma_spec.md §6).

  test_mandos_forma.py foam  [i/n | nombre…] [-v]   los 36 tipos × mín/normal/máx, plantillas clásicas y alas volantes, con lo que manda la página ('auto')
  test_mandos_forma.py local [i/n | nombre…]        el dibujo provisional de la página (foamModel de foamgeo.js, con node), sólo clásicos y alas volantes
  test_mandos_forma.py balsa [i/n]                  lo de balsa: está en mandos_balsa.py
  test_mandos_forma.py mutants                      la prueba se prueba: estropea la malla y comprueba que lo ve
  test_mandos_forma.py peso BASE.json               apunta lo que pesa hoy el ala de cada caso (se corre con el código anterior, para comparar)

Se mide sobre las MALLAS que dibuja la vista 3D (cortadas por tres estaciones de cada mando), contra el perfil elegido; no sobre las cuentas que las hacen.
"""
import json, os, subprocess, sys, tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("MECH3D_ROOT") or os.path.abspath(os.path.join(HERE, "../../.."))
sys.path[:0] = [ROOT, HERE]
WEIGHT = os.path.join(HERE, "wings", "mandos_antes.json")
VERB = "-v" in sys.argv
FAIL, N, WORST = [], [0], {}


def check(ok, msg):
    N[0] += 1
    if not ok:
        FAIL.append(msg)
        print("   MAL:", msg, flush=True)
    return ok


def note(k, v, tag):
    if v > WORST.get(k, (-1e9, ""))[0]:
        WORST[k] = (v, tag)


# ------------------------------------------------------------------------------------------------------- casos y mallas
def cases():
    from mech3d import foam_wing                             # noqa: F401 (antes que las otras pruebas, que ponen su propia carpeta por delante: con MECH3D_ROOT se mide otra copia del código)
    import test_foam_wing as T
    out = [(f"{t}/{s}", T.design(t, s, wing_method="auto")) for t in T.TYPES for s in ("min", "def", "max")]
    for t, raw in T.templates().items():
        raw = json.loads(json.dumps(raw))
        raw["build"], raw["foam"] = {"method": "foamboard"}, dict(raw.get("foam") or {}, wing_method="auto")
        out.append((t, raw))
    return out


def pick(L, args):
    for a in args:
        if "/" in a and a.replace("/", "").isdigit():
            i, n = map(int, a.split("/"))
            return L[i::n]
    return [c for c in L if any(a in c[0] for a in args)] if args else L


def wings(raw):
    """Cada ala de un avión de foamboard → (clase, contexto, mallas del lado derecho, [gramos sin cola, con cola])."""
    from mech3d import aircraft as ac, foamboard as fb, foam_wing as W, foam_wing_use as U
    d, foam = fb.design_and_foam(raw)
    S, v3 = W._surfs(d), ac.is_v3(d)
    F = ac.make_fus(d) if v3 else None
    for k in [k for k in ac.WING_KINDS if k in S]:
        wc, ps, _ = W._build(d, foam, k, W.tech_for(d, foam, k, S[k]), S, F)
        if v3:
            from mech3d import foam_v3
            M = foam_v3._model3d(ps, [])
        else:
            M = U.wing3d(wc, ps)
        yield k, wc, [m for m in M if m["id"].split("_ctrl")[0].endswith("_R")], np.array([float(W.wing_mass(wc, ps)) - sum(W.part_mass(p, wc.foam)[1] * p.qty for p in ps if p.foam), float(W.wing_mass(wc, ps))])


def cut(m, S, y):
    """Corte de una malla por la estación y del ala: segmentos (x, z) en el marco de su sección."""
    V = np.asarray(m["mesh"]["v"], float).reshape(-1, 3)
    s, x, z = S.local(S.to_flat(V))
    P = np.c_[s - y, x, z]
    T = P[np.asarray(m["mesh"]["i"], int).reshape(-1, 3)]
    T = T[(T[:, :, 0].min(1) < 0) & (T[:, :, 0].max(1) >= 0)]
    out = []
    for q in T:
        e = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            if (q[a, 0] < 0) != (q[b, 0] < 0):
                f = q[a, 0] / (q[a, 0] - q[b, 0])
                e.append(q[a, 1:] + (q[b, 1:] - q[a, 1:]) * f)
        if len(e) == 2:
            out.append(e)
    return np.array(out).reshape(-1, 2, 2)


def ray(G, x):
    """Alturas donde un rayo vertical por x cruza los segmentos."""
    if not len(G):
        return np.zeros(0)
    a, b = G[:, 0], G[:, 1]
    k = (a[:, 0] <= x) != (b[:, 0] <= x)
    a, b = a[k], b[k]
    return np.sort(a[:, 1] + (b[:, 1] - a[:, 1]) * (x - a[:, 0]) / (b[:, 0] - a[:, 0]))


def spans(G, x):
    """Material a lo largo del rayo: [(z0, z1)] por pieza (cada malla es un sólido cerrado)."""
    out = []
    for g in G:
        z = ray(g, x)
        out += [(z[i], z[i + 1]) for i in range(0, len(z) - 1, 2)]
    return sorted(out)


def seg_dist(P, Q):
    A, B = Q[:-1], Q[1:]
    d = B - A
    u = np.clip(((P[:, None] - A) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1)
    return np.linalg.norm(P[:, None] - A - u[..., None] * d, axis=-1).min(1)


# ------------------------------------------------------------------------------------------------------- lo que se mide
def measure(tag, fixed, moving, xh, xb, up, lo, wide, cosh=1.0, lim=(1.3, 1.6, 0.3, 1.0), prof=None):
    """fixed / moving = cortes de las piezas del ala fija y del mando; up, lo = perfil (x → z). wide = mando en cuña (dos caras)."""
    bad = len(FAIL)
    c = xb - xh
    P = prof if prof is not None else np.r_[np.array([[x, up(x)] for x in np.linspace(xb, max(xh - 60, 0.05 * xb), 400)]), np.array([[x, lo(x)] for x in np.linspace(max(xh - 60, 0.05 * xb), xb, 400)])]
    top = lambda G, x: (lambda q: max(b for _, b in q) if q else None)(spans(G, x))
    bot = lambda G, x: (lambda q: min(a for a, _ in q) if q else None)(spans(G, x))
    # frente de la cara de abajo (la ranura)
    h = (top(fixed, xh - 0.8) or up(xh)) - lo(xh)
    xs = np.arange(xh + 0.3, xb - 0.3, 0.25)
    low = [x for x in xs if (bot(moving, x) is not None and bot(moving, x) - lo(x) < 0.35)]
    x_low = low[0] if low else xb
    e = {"X": 0.0, "TE": 0.0}
    for f in (0.1, 0.3, 0.5, 0.7, 0.9):
        x = xh + f * c
        zt, zb = top(moving, x), bot(moving, x)
        if not check(zt is not None, f"{tag}: al {100 * f:.0f} % del mando no hay nada"):
            continue
        e["X"] = max(e["X"], float(seg_dist(np.array([[x, zt]]), P)[0]))
        if x > x_low:
            e["X"] = max(e["X"], float(seg_dist(np.array([[x, zb]]), P)[0]))
    x = xb - 0.4
    e["TE"] = max(abs((top(moving, x) if top(moving, x) is not None else 99) - up(x)), abs((bot(moving, x) if bot(moving, x) is not None else 99) - lo(x)))
    a, b = top(fixed, xh - 0.5), top(moving, xh + (0.5 if wide else 0.9))
    e["Y"] = abs((b - a) - (up(xh + (0.5 if wide else 0.9)) - up(xh - 0.5))) if a is not None and b is not None else 99.0
    Z = np.array([top(moving, x) for x in xs if top(moving, x) is not None])
    U = np.array([up(x) for x in xs if top(moving, x) is not None])
    D = Z - U
    e["step"] = float(np.abs(D[3:] - D[:-3]).max()) if len(D) > 4 else 99.0        # (en 0,75 mm)
    check(e["X"] <= lim[0], f"{tag}: el mando se aparta {e['X']:.2f} mm del perfil")
    check(e["TE"] <= lim[1], f"{tag}: el borde de salida se aparta {e['TE']:.2f} mm")
    check(e["Y"] <= (lim[2] if wide else 1.0), f"{tag}: salto de {e['Y']:.2f} mm en la bisagra")
    check(e["step"] <= lim[3], f"{tag}: escalón de {e['step']:.2f} mm en la cara de arriba")
    for f in (0.3, 0.6, 0.9) if wide else ():
        x = xh + f * c
        if x < x_low:                                        # (en un mando muy corto la ranura llega al 30 %)
            continue
        q = spans(moving, x)
        check(q and max(b for _, b in q) - up(x) > -1.6 and min(a for a, _ in q) - lo(x) < 1.6, f"{tag}: abierto al {100 * f:.0f} % del mando")
    # el ala fija, cerrada delante de la bisagra
    q = [s for s in spans(fixed, xh - 1.0) if s[1] - s[0] > 0.05]
    z, void = lo(xh - 1.0), 0.0
    for a, b in q:
        void, z = max(void, a - z), max(z, b)
    e["void"] = max(void, up(xh - 1.0) - z)
    if wide:
        check(e["void"] < 3.0, f"{tag}: el ala fija queda abierta {e['void']:.1f} mm delante de la bisagra")
        e["slot"] = (x_low - xh) * cosh
        check(low and e["slot"] <= 0.5 * h + 1.5, f"{tag}: ranura de abajo de {e['slot']:.1f} mm (alto {h:.1f})")
        # giro: ningún punto del mando que baja 25° atraviesa la pared de la bisagra, por dentro ni por debajo
        p = np.concatenate([g.reshape(-1, 2) for g in moving if len(g)])
        axis = np.array([xh, top(fixed, xh - 0.5)])
        r = (p - axis) * (cosh, 1.0)
        th = np.radians(25)
        e["rub"] = float(-(r[:, 0] * np.cos(th) + r[:, 1] * np.sin(th)).min())      # cuánto pasa por delante del eje
        check(e["rub"] <= 0.6, f"{tag}: al bajar 25° se mete {e['rub']:.2f} mm en el ala")
    for k, v in e.items():
        if k in ("X", "Y", "TE", "step", "void", "rub"):
            note(k + ("" if wide else " (fino)"), v, tag)
    if VERB:
        print(f"  {tag:34s} h {h:5.1f} " + " ".join(f"{k} {v:.2f}" for k, v in e.items()), "" if len(FAIL) == bad else "  <<<", flush=True)
    return e


def foam(args):
    was = json.load(open(WEIGHT)) if os.path.exists(WEIGHT) else {}
    n = [0, 0, 0]
    tot = np.zeros(4)
    for name, raw in pick(cases(), args):
        now = np.zeros(2)
        for k, wc, M, g in wings(raw):
            now += g
            if wc.method != "ft_fold":
                n[2] += len(wc.ctrls)
                continue
            fx = [m for m in M if m["group"] != "ctrl"]
            mv = [m for m in M if m["group"] == "ctrl"]
            for c in wc.ctrls:
                wide = any(m["part"].split("_low_")[0] != m["part"] for m in mv) and any(len(cut(m, wc.S, 0.5 * (c["sa"] + c["sb"]))) for m in mv if "_low_" in m["part"])
                n[0 if wide else 1] += 1
                for f in (0.12, 0.5, 0.88):
                    y = c["sa"] + f * (c["sb"] - c["sa"])
                    ch, (xs, zu, zl) = wc.chord(y), wc.S.af(wc.tt(y))
                    xh, xb = wc.hinge_at(c, y) * ch, wc.x_be(y)
                    if xb - xh < 6:
                        continue
                    dx = (lambda a, b: (wc.xle(b) + wc.hinge_at(c, b) * wc.chord(b) - wc.xle(a) - wc.hinge_at(c, a) * wc.chord(a)) / (b - a))(y - 1, y + 1)
                    G = lambda L: [cut(m, wc.S, y) for m in L]
                    measure(f"{name} {k} {c['name']} y={y:.0f}", G(fx), G(mv), xh, xb, lambda x: float(np.interp(x / ch, xs, zu) * ch), lambda x: float(np.interp(x / ch, xs, zl) * ch), wide, 1 / np.hypot(1, dx),
                            prof=np.r_[np.c_[xs, zu][::-1], np.c_[xs, zl][1:]] * ch)
        if name in was:
            a, b = was[name], now                            # (sin cola: lo que pide la especificación; la cola, aparte: pegar una cara entera lleva algo más)
            check(b[0] <= a[0] + 1.0, f"{name}: la espuma del ala pesa {b[0]:.1f} g y antes {a[0]:.1f}")
            check(b[1] <= a[1] + max(1.0, 0.03 * a[1]), f"{name}: el ala con su cola pesa {b[1]:.1f} g y antes {a[1]:.1f}")
            note("g de más, sin cola", b[0] - a[0], name)
            note("g de más, con cola", b[1] - a[1], name)
            tot += (*a, *b)
    print(f"mandos en cuña {n[0]}, finos {n[1]}, de placas {n[2]}" + (f" · alas {tot[0]:.0f} → {tot[2]:.0f} g sin cola, {tot[1]:.0f} → {tot[3]:.0f} con ella" if tot[0] else ""))


def weigh(out):
    R = {name: [round(float(v), 2) for v in sum(g for *_, g in wings(raw))] for name, raw in cases()}
    json.dump(R, open(out, "w"), indent=0)
    print(len(R), "casos →", out)


# ------------------------------------------------------------------------------------------------------- el dibujo provisional
NODE = r"""
import { readFileSync } from 'node:fs';
const A = await import('./airfoil.js?v=2'), F = await import('./foamgeo.js?v=4'), G = await import('./geom.js?v=3');
const { items, af } = JSON.parse(readFileSync(process.argv[2])), res = {}, out = {};
for (const [id, pts] of Object.entries(af)) res[id] = A.resample(pts);
const getAf = (id) => res[id] || A.resample(A.naca4((/(\d{4})/.exec(id || '') || [0, '0012'])[1]));
for (const [name, raw] of items) { const d = G.fillDefaults ? G.fillDefaults(raw) : raw; d.foam = raw.foam; if (F.isV3Foam(d)) continue; out[name] = F.foamModel(d, getAf).filter((p) => /^wing_.*_R$/.test(p.id)); }
console.log(JSON.stringify(out));
"""


def local_models(L):
    from mech3d import aircraft as ac
    af = {}
    for _, d in L:
        for k in ("airfoil", "tip_airfoil"):
            a = d["wing"].get(k)
            if a and a not in af:
                q = ac.get_airfoil(a)
                af[a] = [[float(x), float(z)] for x, z in zip(q["xs"][::-1], q["zu"][::-1])] + [[float(x), float(z)] for x, z in zip(q["xs"][1:], q["zl"][1:])]
    src = os.path.join(ROOT, "app/static/plane")
    with tempfile.TemporaryDirectory() as t:
        for f in os.listdir(src):
            if f.endswith(".js"):
                open(os.path.join(t, f), "w").write(open(os.path.join(src, f)).read())
        open(os.path.join(t, "package.json"), "w").write('{"type":"module"}')
        open(os.path.join(t, "run.js"), "w").write(NODE)
        json.dump({"items": L, "af": af}, open(os.path.join(t, "in.json"), "w"))
        q = subprocess.run(["node", "run.js", "in.json"], cwd=t, capture_output=True, text=True)
    if q.returncode:
        sys.exit(q.stderr[-1500:])
    return json.loads(q.stdout)


def local(args):
    from mech3d import aircraft as ac, foamboard as fb
    L = [(k, dict(fb.design_and_foam(raw)[0], foam=raw["foam"], build={"method": "foamboard"})) for k, raw in pick(cases(), args) if not ac.is_v3(fb.design_and_foam(raw)[0])]
    n = 0
    for old in (False, True):
        LL = [(k, dict(d, foam=dict(d["foam"], wing_method="ft_fold")) if old else d) for k, d in L]
        R = local_models(LL)
        for name, raw in LL:
            d, foam = fb.design_and_foam(raw)
            wc = fb.WingCtx(d, foam)
            M = R[name]
            for c in wc.ctrls:
                for f in (0.12, 0.5, 0.88):
                    y = c["sa"] + f * (c["sb"] - c["sa"])
                    ch, (xs, zu, zl) = wc.chord(y), wc.S.af(wc.tt(y))
                    xh, xb = wc.hinge_at(c, y) * ch, wc.x_be(y)
                    if xb - xh < 6:
                        continue
                    fx, mv = [cut(m, wc.S, y) for m in M if m["group"] != "ctrl"], [cut(m, wc.S, y) for m in M if m["group"] == "ctrl"]
                    n += 1
                    if old:                                  # la plegada de antes: dos capas que acaban delante de la bisagra y detrás una sola; ninguna pared
                        t = foam["thickness"]
                        top = max(b for _, b in spans(fx, wc.x_top_end(y) - t - 0.5))
                        check(top <= 2 * t + 1.5, f"{name} ft_fold y={y:.0f}: arriba acaba a {top:.1f} mm de alto, y son dos capas")
                        check(max(b for _, b in spans(fx, xh - 1.0)) <= t + 0.6, f"{name} ft_fold y={y:.0f}: pared delante de la bisagra")
                        check(abs(max(b for _, b in spans(mv, xh + 3.0)) - t) < 0.3, f"{name} ft_fold y={y:.0f}: el mando no es una capa")
                        continue
                    T = lambda x: float(np.interp(x / ch, xs, zu - zl) * ch)
                    measure(f"{name} provisional {c['name']} y={y:.0f}", fx, mv, xh, xb, T, lambda x: 0.0, True, lim=(1.6, 1.6, 0.3, 1.0), prof=np.r_[np.c_[xs, zu - zl][::-1], np.c_[xs, 0 * zl][1:]] * ch)
    print(n, "estaciones del dibujo provisional")


# ------------------------------------------------------------------------------------------------------- que la prueba vea los fallos
def mutants():
    raw = dict(cases())["trainer/def"]
    ctx = [(k, wc, M) for k, wc, M, _ in wings(raw)][0]

    def run(change):
        _, wc, M = ctx
        M = json.loads(json.dumps(M))
        change(M)
        c = wc.ctrls[0]
        y = 0.5 * (c["sa"] + c["sb"])
        ch, (xs, zu, zl) = wc.chord(y), wc.S.af(wc.tt(y))
        FAIL.clear()
        measure("mutante", [cut(m, wc.S, y) for m in M if m["group"] != "ctrl"], [cut(m, wc.S, y) for m in M if m["group"] == "ctrl"], wc.hinge_at(c, y) * ch, wc.x_be(y),
                lambda x: float(np.interp(x / ch, xs, zu) * ch), lambda x: float(np.interp(x / ch, xs, zl) * ch), True, prof=np.r_[np.c_[xs, zu][::-1], np.c_[xs, zl][1:]] * ch)
        r = list(FAIL)
        FAIL.clear()
        return r

    def shift(part, dx=0.0, dz=0.0):
        def f(M):
            for m in M:
                if part in m["id"] and m["group"] == "ctrl":
                    v = np.array(m["mesh"]["v"]).reshape(-1, 3) + (dx, 0, dz)
                    m["mesh"]["v"] = v.ravel().tolist()
        return f
    ok = not run(lambda M: None)
    print("  sin tocar nada:", "pasa" if ok else "FALLA")
    for n, f in (("sin la cara de abajo", lambda M: M.__delitem__(slice(None)) or None if False else [M.remove(m) for m in [m for m in M if "_low_" in m["id"]]]),
                 ("mando hundido 2 mm (escalón)", shift("wing_1", dz=-2.0)), ("cara de abajo 5 mm adelante", shift("_low_", dx=-5.0)), ("cara de abajo 8 mm atrás", shift("_low_", dx=8.0))):
        r = run(f)
        ok &= bool(r)
        print(f"  {n}:", r[0] if r else "NO LO VE")
    check(ok, "hay mutantes que la prueba no ve")


if __name__ == "__main__":
    A = [a for a in sys.argv[1:] if a != "-v"]
    m, A = (A[0] if A else "foam"), A[1:]
    if m == "balsa":
        import mandos_balsa
        sys.exit(mandos_balsa.main(A))
    if m == "peso":
        weigh(A[0])
        sys.exit(0)
    {"foam": lambda: foam(A), "local": lambda: local(A), "mutants": mutants}[m]()
    for k, (v, t) in WORST.items():
        print(f"  peor {k}: {v:.2f} ({t})")
    print(f"{N[0]} comprobaciones, {len(FAIL)} mal")
    sys.exit(1 if FAIL else 0)
