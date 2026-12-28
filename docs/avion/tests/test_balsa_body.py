"""BALSA: cuerpo, cola, peso y equilibrio (docs/avion/specs/balsa_spec.md §3.7, §3.8, §8). Encargo E2.
`.venv/bin/python docs/avion/tests/test_balsa_body.py [in] [trainer:def …] [dibujo=carpeta]`   (sin nada: los 14 casos en mm y en pulgadas)

Comprueba lo construido con otra cuenta: contornos, uniones (anchos medidos en el polígono, lengüetas dentro de su ranura en 3D), que nada se meta en
nada, asiento del ala, mandos a ±25°, batería dentro de su zona sin plomo y electrónica igual que la de la página (node, sizing.js y sizing3.js)."""
import json, math, os, subprocess, sys, tempfile, time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_body as bb, balsa_geo as geo, balsa_mass as bm, balsa_tail as bt, balsa_wing as bw, foam_v3 as v3, foamboard as fb  # noqa: E402

D = os.path.join(ROOT, "docs", "avion", "tests", "designs")
YES = [("trainer", "def"), ("trainer", "max"), ("trainer_low", "min"), ("trainer_low", "def"), ("trainer_low", "max"), ("sport", "def"), ("sport", "max"), ("stol", "def"),
       ("stol", "max"), ("glider", "def"), ("motoglider", "def"), ("bush", "min"), ("bush", "def"), ("bush", "max")]
bad = []
name = ""


def ok(c, what):
    if not c:
        bad.append(f"{name}: {what}")
        print(f"  MAL {name}: {what}")


def design(t, z):
    return json.load(open(f"{D}/{t}.json", encoding="utf-8"))["designs"][z]


def make(raw):
    """El avión entero, como balsa.build(), pero sin planchas."""
    sup, d, b, SS, F, q = balsa._check(raw)
    assert sup["ok"], sup
    ctx = dict(fb._ctx(), raw=raw, acro=balsa._acro(raw), size=q)
    m = geo.Model(warns=ctx["warns"])
    t0 = time.time()
    wi = m.add("wing", bw.build(d, b, SS, F, ctx))
    ctx["X0"] = bm.nose(d, SS, F, wi, ctx, m)
    m.add("body", bb.build(d, b, SS, F, wi, ctx))
    m.add("tail", bt.build(d, b, SS, F, m.info["body"], ctx))
    ma = bm.sum_up(m, d, SS, F, ctx)
    return m, d, b, SS, F, ctx, ma, time.time() - t0


# ------------------------------------------------------------------------------------------------ polígonos
def crossed(P):
    P = np.asarray(P, float)
    r = np.roll(P, -1, 0) - P
    n, hits = len(P), 0
    X = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    for i in range(n - 2):
        j = np.arange(i + 2, n - (i == 0))
        with np.errstate(divide="ignore", invalid="ignore"):
            q = X(r[i], r[j])
            t, u = X(P[j] - P[i], r[j]) / q, X(P[j] - P[i], np.broadcast_to(r[i], r[j].shape)) / q
        hits += int(((t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)).sum())
    return hits


def dense(P, step=0.7):
    Q = np.vstack([P, P[:1]])
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    s = np.unique(np.r_[L, np.arange(0, L[-1], step)])
    return np.c_[np.interp(s, L, Q[:, 0]), np.interp(s, L, Q[:, 1])]


def gap(A, B):
    """Menor distancia entre los bordes de dos polígonos."""
    return float(ac._seg_dist(dense(A), B, np.roll(B, -1, 0)).min())


def widths(Q):
    """Los dos anchos de un polígono de cuatro lados, medidos en el dibujo."""
    s = lambda a, b, c: abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / math.hypot(*(b - a))
    return s(Q[0], Q[1], (Q[2] + Q[3]) / 2), s(Q[1], Q[2], (Q[3] + Q[0]) / 2)


def mandos(bi, ti, el, ru, S):
    t, zs = ti["t"], bi["zs"]
    hx = geo.at(el.place[0][1], np.c_[el.get("hinge").pts, [0, 0]])[:, 0]
    ok(abs(np.ptp(hx)) <= 0.05 and abs(hx[0] - ti["hinge_x"] - 1) < 0.05, f"bisagra del elevador {hx}")
    P1 = el.sols[0].sample(3.0, 0.05)
    P1 = np.vstack([P1, P1 * (1, -1, 1)])
    P2 = ru.sols[0].sample(3.0, 0.05)
    (xa, za), (xb, zb) = ti["rudder"]
    low = geo.at(ru.place[0][1], np.c_[ru.out, np.zeros(len(ru.out))])[:, 2].min() - zs - t
    ok(abs(low - 8) < 0.1, f"el timón empieza {low:.1f} mm por encima del estabilizador, y son 8")
    ax = np.array([xb - xa, 0, zb - za]) / math.hypot(xb - xa, zb - za)

    def turn(Q, o, ax, a):
        v, c, s = Q - o, math.cos(a), math.sin(a)
        return o + v * c + np.cross(ax, v) * s + np.outer(v @ ax, ax) * (1 - c)
    rest = [(k, q) for k, q in S if k not in ("elevator", "rudder")]
    pos = {}
    for g in (-25, -12, 12, 25):
        e1, r1 = turn(P1, np.array([ti["hinge_x"] + 0.5, 0, zs + t / 2]), np.array([0, 1.0, 0]), math.radians(g)), turn(P2, np.array([xa + 0.5, 0, za]), ax, math.radians(g))
        pos[g] = (e1, r1)
        for k, q in rest:
            for nm, Q in (("elevador", e1), ("timón", r1)):
                h = q.inside(Q, 0.05)
                if (nm == "elevador" and k == "htail") or (nm == "timón" and k == "vtail"):
                    h &= np.abs(Q[:, 0] - (ti["hinge_x"] if nm == "elevador" else np.interp(Q[:, 2], [za, zb], [xa, xb]))) > 3       # ahí la bisagra se bisela
                ok(not h.any(), f"{nm} a {g}° toca {k}")
    for g1 in pos:
        for g2 in pos:
            A, B = pos[g1][0], pos[g2][1]
            A = A[(A[:, 0] >= B[:, 0].min() - 2) & (np.abs(A[:, 1]) <= np.abs(B[:, 1]).max() + 2) & (A[:, 2] >= B[:, 2].min() - 2)]
            if len(A):
                dd = min(float(np.linalg.norm(B - q, axis=1).min()) for q in A[::2])
                ok(dd > 1.5, f"elevador {g1}° y timón {g2}° a {dd:.1f} mm")


# ------------------------------------------------------------------------------------------------ un avión
def check(m, d, b, SS, F, ctx, ma):
    bi, ti = m.info["body"], m.info["tail"]
    mine = [p for p in m.parts if p.group in ("side", "former", "deck", "tray", "hatch", "htail", "vtail") or p.id in ("elevator", "rudder")]
    by = {p.id: p for p in m.parts}
    st = {s.id: s for s in m.sticks}
    ok(len(by) == len(m.parts), "ids repetidos")
    least = 99.0
    # 1. contornos y agujeros
    for p in mine:
        L = np.hypot(*(np.roll(p.out, -1, 0) - p.out).T)
        ok(geo.area(p.out) > 0 and L.min() >= 0.05 and not crossed(p.out) and np.isfinite(p.out).all(), f"{p.id}: contorno (lado {L.min():.3f}, cruces {crossed(p.out)})")
        ok(p.mass() > 0 and np.isfinite(bm.part_x(p)), f"{p.id}: peso")
        for i, h in enumerate(p.holes):
            ok(geo.area(h) < 0 and not crossed(h) and geo.inside(h, p.out).all(), f"{p.id}: agujero {i} fuera o cruzado")
            g = gap(h, p.out)
            least = min(least, g)
            ok(g >= 1.45, f"{p.id}: agujero {i} a {g:.2f} mm del borde, en {h.mean(0).round(1)}")
            for k in range(i):
                g = gap(h, p.holes[k])
                least = min(least, g)
                ok(g >= 1.45, f"{p.id}: agujeros {i} y {k} a {g:.2f} mm, en {h.mean(0).round(1)}")
        for q, _ in p.marks:
            ok(geo.inside(np.asarray(q), p.out).all(), f"{p.id}: marca fuera")
        ok(p.mat != "balsa" or p.grain == "strict", f"{p.id}: veta")
    # 2. uniones: las dos caras, anchos y encaje en 3D
    J = {j["id"]: j for j in m.joints}
    ok(len(J) == len(m.joints), f"uniones repetidas {[j['id'] for j in m.joints if sum(k['id'] == j['id'] for k in m.joints) > 1][:4]}")
    for p in mine:
        for f in p.feats:
            ok(f.joint in J and (f.mate in by or f.mate in st), f"{p.id}.{f.id} huérfana")
        ok(p.id in ("gear_plate",) or any(p.id in (j["a"]["part"], j["b"]["part"]) for j in m.joints), f"{p.id} sin ninguna unión")
    n = 0
    for j in m.joints:
        if j["kind"] != "tab" or j["a"]["part"] not in {p.id for p in mine} and j["b"]["part"] not in {p.id for p in mine}:
            continue
        A, B = by[j["a"]["part"]], by[j["b"]["part"]]
        fa, fb_ = next(f for f in A.feats if f.id == j["a"]["feat"]), B.get(j["b"]["feat"])
        n += 1
        if A.id == "rib_0" or fb_.id == "tongue":
            continue
        w = min(widths(fb_.pts)) if A.group != "x" else 0
        want = geo.slot_w(b, B.mat, A.tr, j["theta"], B.size)
        ok(abs(w - want) <= 0.05, f"{j['id']}: ranura de {w:.3f} y pide {want:.3f}")
        # la lengüeta, llevada al avión y de ahí a la pieza de la ranura: dentro y con 0 a 0,3 mm por lado
        T, (_, M) = np.asarray(fa.pts), A.place[0]
        c = T.mean(0)
        if hasattr(B, "curve"):
            mp, w0, w1, sw = B.curve[0], B.curve[1], B.curve[2], True
        else:
            mp, sw = B.frames[0][0], False
            w0, w1 = 0.0, B.tr
        E = np.vstack([geo.at(M, np.c_[dense(T, 0.4), np.full(len(dense(T, 0.4)), z)]) for z in np.linspace(0, A.tr, 5)])
        q = mp.inv(E)
        q = q[(q[:, 2] >= w0 - 0.02) & (q[:, 2] <= w1 + 0.02)]
        uv = q[:, [1, 0]] if sw else q[:, :2]
        ok(len(uv) > 20, f"{j['id']}: la lengüeta no llega a la ranura")
        if len(uv) <= 20:
            continue
        H = np.asarray(fb_.pts)
        out = ~geo.inside(uv, H)
        dd = ac._seg_dist(uv, H, np.roll(H, -1, 0))
        deep = float(dd[out].max()) if out.any() else 0.0
        ok(deep <= 0.1, f"{j['id']}: la lengüeta se sale {deep:.2f} de la ranura")
        a = H[1] - H[0]
        a /= np.hypot(*a)
        for k, ax in enumerate((a, np.array([-a[1], a[0]]))):
            play = np.ptp(H @ ax) - np.ptp(uv @ ax)
            ok(-0.12 <= play <= 0.8, f"{j['id']}: holgura {play:.2f}")
    # 3. nada se mete en nada (también listones y el ala)
    S = [(p.id, q) for p in m.parts if p.group not in ("gauge", "coupon", "skin", "ctrl") or p.id in ("elevator", "rudder") for q in p.sols if hasattr(q, "inside")]
    P = []
    ids = {p.id for p in mine}
    for k, q in S:
        s = q.sample(3.0, 0.12)
        P.append((s, s.min(0) - 0.01, s.max(0) + 0.01))
    pairs = 0
    for i, (ka, a) in enumerate(S):
        for k, (kb, _) in enumerate(S):
            if i == k or ka == kb or not (ka in ids or kb in ids) or (P[i][1] > P[k][2]).any() or (P[k][1] > P[i][2]).any():
                continue
            pairs += 1
            hit = a.inside(P[k][0], 0.12)
            ok(not hit.any(), f"{kb} se mete en {ka} ({int(hit.sum())} puntos, cerca de {P[k][0][hit].mean(0).round(1) if hit.any() else ''})")
    for s in m.sticks:
        if s.group not in ("longeron",) and s.id != "elevator_joiner":
            continue
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(s.P, axis=0), axis=1))]
        g = np.arange(1.0, L[-1] - 1, 2.0)
        C = np.c_[[np.interp(g, L, s.P[:, i]) for i in range(3)]].T
        Q = np.vstack([C + (0, y, z) if s.group == "longeron" else C + (y, 0, z) for y in (-s.sec[1] / 2 + 0.15, 0, s.sec[1] / 2 - 0.15) for z in (-s.sec[0] / 2 + 0.15, 0, s.sec[0] / 2 - 0.15)])
        for k, a in S:
            hit = a.inside(Q, 0.12)
            ok(not hit.any(), f"el listón {s.id} se mete en {k} ({int(hit.sum())}, {Q[hit].mean(0).round(1) if hit.any() else ''})")
    # 4. asiento: entre el canto del lateral y el ala queda de 0,1 a 0,6 mm
    side = by["side"]
    up = m.info["wing"]["mode"] != "alta"
    x0, x1 = SS["wing"].x0, SS["wing"].x0 + SS["wing"].cr
    X = np.linspace(x0 + 4, x1 - 4, 40)
    e, O = [], side.out
    hull = bi["_hull"]
    for x in X:
        u = float(hull.side.u(x))
        A, B = O, np.roll(O, -1, 0)
        k = (A[:, 0] > u) != (B[:, 0] > u)
        zz = np.sort(A[k, 1] + (u - A[k, 0]) * (B[k, 1] - A[k, 1]) / (B[k, 0] - A[k, 0]))
        y = bi["half"](x) - bi["ts"] / 2
        w = float(m.info["wing"]["face"](np.array([x]), y, up)[0])
        e.append((zz[0] - w) if up else (w - zz[-1]))
    ok(0.1 <= min(e) and max(e) <= 0.6, f"asiento del ala: {min(e):.2f} a {max(e):.2f} mm")
    # 5. la cola: bisagra recta y mandos a ±25° sin tocar nada
    el, ru = by.get("elevator"), by.get("rudder")
    if el and ru:
        mandos(bi, ti, el, ru, S)
    # 6. huecos entre cuadernas, piezas al través en tablas de 100
    fs = sorted(q["x"] + q["t"] / 2 for q in bi["formers"])
    ok(max(np.diff(fs)) <= 125, f"cuadernas a {max(np.diff(fs)):.0f} mm")
    for p in mine:
        if p.id.startswith(("deck_", "doubler")):
            ok(np.ptp(p.out[:, 1]) <= 94, f"{p.id}: {np.ptp(p.out[:, 1]):.0f} mm al través")
    # 7. lengüeta del ala en F2
    f2 = next(p for p in mine if any(f.id == "tongue" for f in p.feats))
    g, H = m.info["wing"]["tongue"], f2.get("tongue").pts
    ok(np.ptp(H[:, 1]) - g["h"] > 0.3 and abs(H[:, 1].mean() - g["z"]) < 0.02 and np.ptp(H[:, 0]) >= g["w"] + 0.2, "ventana de la lengüeta")
    fx = next(q for q in bi["formers"] if q["id"] == f2.id)
    ok(g["x0"] < fx["x"] - 0.5, f"la lengüeta no atraviesa F2: {g['x0']:.1f} y {fx['x']:.1f}")
    # 8. peso y equilibrio, con otra cuenta
    W = d["mass"]["target_g"]
    ok(0.25 <= ma["structure_g"] / W <= 0.60, f"estructura {ma['structure_g']:.0f} g de {W:.0f}")
    M = sum(q["g"] for q in ma["mass_items"])
    cg = sum(q["g"] * q["x"] for q in ma["mass_items"]) / M
    ok(abs(M - ma["mass_total_g"]) < 0.6 and abs(cg - ma["cg"]["x"]) < 0.3, f"el centro de gravedad da {cg:.1f} y se busca {ma['cg']['x']}")
    q = ma["cg"]
    ok(q["lead_g"] == 0 and bi["battery"][0] <= q["battery_x"] <= bi["battery"][1] or bm.elec(d, ctx["raw"])["P"] == 0, f"batería en {q['battery_x']}, zona {bi['battery']}, plomo {q['lead_g']}")
    E = bm.elec(d, ctx["raw"])["batt"]
    ok(bi["gate"][0] >= E["w"] + 4 and bi["gate"][1] >= E["h"] + 2, f"por F2 no pasa la batería: {bi['gate']} y {E['w']}×{E['h']}")
    body = [p for p in mine if p.group in bm.BODY]
    mesh = 0.0                                                  # peso del cuerpo por el volumen de sus mallas
    for p in body:
        for s in p.sols:
            V, T, _ = s.mesh()
            a, e_, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
            mesh += abs(float(np.einsum("ij,ij->i", a, np.cross(e_, c)).sum()) / 6) * geo.MATS[p.mat]["rho"] * 1e-6 * (2 if s.both else 1)
    own = sum(p.mass() * p.qty for p in body)
    return {"mesh": mesh, "own": own, "least": least, "pairs": pairs, "tabs": n}


# ------------------------------------------------------------------------------------------------ electrónica: la misma que la página
def electronics():
    raws = [(t, z, design(t, z)) for t in ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush") for z in ("min", "def", "max")]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(ROOT, "app", "static", "plane")
        for f in os.listdir(src):
            if f.endswith(".js"):
                os.symlink(os.path.join(src, f), os.path.join(tmp, f))
        os.symlink(os.path.join(src, "data"), os.path.join(tmp, "data"))
        json.dump({"type": "module"}, open(os.path.join(tmp, "package.json"), "w"))
        json.dump([r for _, _, r in raws], open(os.path.join(tmp, "in.json"), "w"))
        open(os.path.join(tmp, "run.mjs"), "w").write("""import { readFileSync } from 'node:fs';
import * as S from './sizing.js';
import * as S3 from './sizing3.js';
const types = JSON.parse(readFileSync(new URL('./data/types.json', import.meta.url))).types;
console.log(JSON.stringify(JSON.parse(readFileSync(new URL('./in.json', import.meta.url))).map((d) => { const T = types.find((t) => t.id === d.assist.type), M = +d.mass.target_g, b = +d.wing.span;
  const v3 = T.v3 || S.famOf(d) === 'modular'; return { v3, ...(v3 ? S3.electronics3(T, M, b, d) : S.electronics(T, M, b)) }; })));
""")
        r = subprocess.run(["node", "--preserve-symlinks", "--preserve-symlinks-main", os.path.join(tmp, "run.mjs")], capture_output=True, text=True, timeout=60)
    if r.returncode:
        ok(False, "node: " + r.stderr[-600:])
        return
    worst = 0
    for (t, z, raw), J in zip(raws, json.loads(r.stdout)):
        E = bm.elec(ac.normalize_design(raw), raw)
        for k in ("total", "motor_g", "prop_g", "esc_g", "rx_g", "wires_g", "servo_g", "nServo", "mAh", "cells"):
            worst = max(worst, abs(E[k] - J[k]))
            ok(abs(E[k] - J[k]) <= 1, f"electrónica {t} {z}: {k} {E[k]} y en la página {J[k]}")
        for k in ("g", "w", "h", "len"):
            ok(abs(E["batt"][k] - J["batt"][k]) <= 1, f"electrónica {t} {z}: batería {k} {E['batt'][k]} y {J['batt'][k]}")
    print(f"electrónica: 21 casos, igual que la página (diferencia máxima {worst:.2f})")


if __name__ == "__main__":
    a = sys.argv[1:]
    only = [tuple(q.split(":")) for q in a if ":" in q]
    units = ["in"] if "in" in a else ["mm"] if only or "mm" in a else ["mm", "in"]
    if not only:
        electronics()
    for un in units:
        for t, z in only or YES:
            name = f"{un} {t} {z}"
            raw = dict(design(t, z), balsa={"units": un})
            m, d, b, SS, F, ctx, ma, dt = make(raw)
            t0 = time.time()
            r = check(m, d, b, SS, F, ctx, ma)
            bi, q = m.info["body"], ma["cg"]
            print(f"{name:22s} {len(m.parts)} piezas en {dt:.2f} s · {r['tabs']} lengüetas, {r['pairs']} pares, separación mínima {r['least']:.2f} · estructura {ma['structure_g']:.0f} g, total "
                  f"{ma['mass_total_g']:.0f} de {d['mass']['target_g']:.0f} · morro {bi['X0']:.0f} · batería {q['battery_x']:.0f} en {bi['battery'][0]:.0f}–{bi['battery'][1]:.0f} · mallas/cuenta {r['mesh'] / r['own']:.3f} "
                  f"({time.time() - t0:.1f} s)")
    if not only and "in" not in a:                                # aviones retocados, y fallos puestos a propósito
        real = {"ply3": 2.6, "birch3": 3.4, "balsa3": 3.3, "balsa2": 1.7, "balsa4": 3.6, "balsa5": 5.6}
        for t, k, v in (("trainer", "gear", {"kind": "tricycle"}), ("sport", "gear", {"kind": "taildragger"}), ("glider", "engines", {"layout": "none"}), ("bush", "gear", {"kind": "none"}),
                        ("trainer", "balsa", {"real": real}), ("bush", "balsa", {"real": real}), ("sport", "fuselage", {"kind": "sport"})):
            name, raw = f"{t} con {k} {list(v)[0]}", json.loads(json.dumps(design(t, "def")))
            raw.setdefault("balsa", {})
            raw[k] = dict(raw.get(k) or {}, **v)
            r = make(raw)
            check(*r[:7])
            print(f"{name}: {len(r[0].parts)} piezas, morro {r[0].info['body']['X0']:.0f}, estructura {r[6]['structure_g']:.0f} g")

        def move(p, f, dx, dy):                                 # corre una ranura (y su agujero)
            g = p.get(f)
            i = int(np.argmin([np.hypot(*(h.mean(0) - g.pts.mean(0))) for h in p.holes]))
            g.pts, p.holes[i] = g.pts + (dx, dy), p.holes[i] + (dx, dy)
        def low(m, ma):
            r = m.part("rudder")
            r.out = r.out - (6.0, 0)
        def seat(m, ma):
            s = m.part("side")
            s.out = np.where((s.out[:, :1] > 260) & (s.out[:, :1] < 420) & (s.out[:, 1:] > 0), s.out + (0, 1.0), s.out)
        def wide(m, ma):
            g = m.part("side").get("former_3_tab_1")
            g.pts = np.array([q + (0.3 if q[0] > g.pts[:, 0].mean() else 0, 0) for q in g.pts])
        tests = {"ranura corrida 0,6": lambda m, ma: move(m.part("side"), "former_3_tab_1", 0.6, 0), "ranura ancha 0,3": wide, "timón 6 mm más bajo": low, "asiento 1 mm alto": seat,
                 "batería fuera": lambda m, ma: ma["cg"].update(battery_x=400.0), "cuaderna 1 mm atrás": lambda m, ma: m.part("former_4").place[0][1].__setitem__((0, 3), m.part("former_4").place[0][1][0, 3] + 1),
                 "unión borrada": lambda m, ma: m.joints.pop(next(i for i, j in enumerate(m.joints) if j["b"]["feat"].startswith("former_4")))}
        import contextlib, io
        for k, fn in tests.items():
            r, keep = make(dict(design("trainer", "def"), balsa={})), list(bad)
            fn(r[0], r[6])
            with contextlib.redirect_stdout(io.StringIO()):
                check(*r[:7])
            got, bad[:] = bad[len(keep):], keep
            name = "fallo provocado"
            ok(got, f"se cuela: {k}")
            print(f"  provocado «{k}»: {len(got)} avisos" + (f", p. ej. {got[0].split(': ', 1)[1][:90]}" if got else ""))
    print("TODO BIEN" if not bad else f"{len(bad)} FALLOS")
    sys.exit(bool(bad))
