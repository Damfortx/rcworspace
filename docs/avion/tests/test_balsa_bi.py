"""BALSA, biplanos (mech3d/balsa_bi*.py): el avión montado por programa. `nice -n 15 .venv/bin/python docs/avion/tests/test_balsa_bi.py [biplane:def …] ['{"units":"in"}'] [rapido]`
1. Quién sale y quién no, con su motivo.  2. Uniones, anchos y contornos (test_balsa_fit) y el ZIP leído de sus bytes (test_balsa_armar.verify).
3. Todo montado: nada se mete en nada (test_balsa_armar.run).  4. El ala de arriba en su sitio: ángulo, decalaje y separación del diseño, medidos en las costillas ya
puestas; el borde de la cabaña a 0,3 mm del ala; los agujeros de montantes y orejas, y de placa y lateral, unos frente a otros.  5. Entra: el ala de arriba resbala
hacia su ranura con la cola algo levantada, las placas llegan por fuera y los montantes también.  6. Resistencia, con otra cuenta.  7. Armado y plano.
«rapido» se salta 3 y 5. «raros [i/n]»: los mismos aviones con lo que la persona puede cambiar (incidencia, diedro, montantes, separación, tamaño, madera…)."""
import json
import math
import os
import sys
import time

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.dirname(os.path.abspath(__file__))]
import numpy as np  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_bi as bi, balsa_bi_fold as bif, balsa_fold as bf, balsa_geo as geo, balsa_pdf  # noqa: E402
import test_balsa_armar as A  # noqa: E402
import test_balsa_fit as F  # noqa: E402
import mandos_balsa as MB  # noqa: E402

CASES = [(t, k) for t in ("biplane", "bipe_aero") for k in ("def", "max")]
fails = 0


def des(t, k, **o):
    d = json.load(open(f"{ROOT}/docs/avion/tests/designs/{t}.json", encoding="utf-8"))["designs"][k]
    return dict(d, balsa=dict(d.get("balsa") or {}, **o))


def ok(c, what):
    global fails
    if not c:
        fails += 1
        print("  MAL", what, flush=True)
    return bool(c)


def who():
    for t, k, want in (("biplane", "def", []), ("biplane", "max", []), ("bipe_aero", "def", []), ("bipe_aero", "max", []), ("biplane", "min", []), ("bipe_aero", "min", []),
                       ("triplane", "def", []), ("parasol", "def", []), ("trainer", "def", []), ("tandem", "def", []), ("canard", "def", [])):
        s = balsa.support(des(t, k))
        got = [w["code"] for w in s["why"]]
        ok(got == want if want is not None else "wings" in got, f"{t}:{k}: {got}")
        for w in s["why"]:
            if (w.get("fix") or {}).get("span"):                # el tamaño que ofrece sale de verdad
                ok(balsa.support(balsa.scaled(des(t, k), w["fix"]["span"] / des(t, k)["wing"]["span"]))["ok"], f"{t}:{k}: el tamaño ofrecido no sale")
    d = des("biplane", "def")
    for dz, dx in ((-70, 0), (220, 0), (0, 150)):               # alas pegadas, muy separadas y muy corridas
        q = json.loads(json.dumps(d))
        q["wing2"]["z"] += dz
        q["wing2"]["x"] += dx
        ok("stack" in [w["code"] for w in balsa.support(q)["why"]], f"ala de arriba corrida {dz}, {dx}: debería decir que no")
    q = json.loads(json.dumps(d))
    q["mass"]["target_g"] = 9000
    ok(not balsa.support(q)["ok"], "9 kg en un metro: no puede salir")


def change(raw, mod):
    """mod = {"wing2": {"x": "+30", "incidence": 2}, "scale": 0.8, …}: un número con signo entre comillas se suma."""
    q = json.loads(json.dumps(raw))
    if mod.get("scale"):
        q = balsa.scaled(q, mod["scale"])
    for a, v in mod.items():
        if isinstance(v, dict):
            for b, x in v.items():
                w = q[a]
                *path, b = b.split(".")
                for c in path:
                    w = w[c]
                w[b] = w[b] + float(x) if isinstance(x, str) and x[:1] in "+-" else x
    return q


def one(t, k, o, quick, mod=None, tag=""):
    raw = change(des(t, k, **o), mod or {})
    s = balsa.support(raw)
    if not ok(s["ok"], f"{t}:{k} {tag}: no sale: {s['why']}"):
        return
    d = ac.normalize_design(raw)
    SS = ac.surfaces(d)
    t0 = time.time()
    pl, m, bad, worst, _ = A.verify(raw)
    ok(not bad, f"ZIP: {bad[:4]}")
    st, b = {}, F.joints(m) + F.shapes(m)
    for j in m.joints:
        b += F.cross(m, pl["balsa"], j, st) if j["kind"] == "cross" else F.tab(m, pl["balsa"], j, st) if j["kind"] == "tab" else []
    # (los refuerzos del lateral comparten lengüeta con él, y en un morro muy cerrado la ranura va más ancha: es igual en los aviones de un ala)
    b = [q for q in b if "doubler" not in q and not ("floja" in q and q.startswith(("former_1.", "battery_tray_1.", *(["cabane_plate."] if m.part("cabane_plate").qty > 1 else []))))]       # (dos placas en la misma ranura: cada una ve la mitad)
    ok(not b, f"encajes: {b[:4]}")
    P = {p.id: p for p in m.parts}
    I, L = m.info["bi"], m.info["bi"]["loads"]
    R = lambda p: next(M for s, M in p.place if s in ("R", ""))
    # --- 4. medidas del diseño
    U, Lo = SS["wing2"], SS["wing"]
    r = P["up_rib_1"]
    M = R(r)
    pts = geo.at(M, np.c_[r.final, np.full(len(r.final), r.tr / 2)])
    c, s_ = U.chord(0.1), abs(float(pts[:, 1].mean())) / U.L
    lo, hi = pts[:, 0].min(), pts[:, 0].max()
    ok(lo > U.xle(s_) and hi < U.xle(s_) + c + 0.1, f"la costilla de arriba va de {lo:.1f} a {hi:.1f}")
    a = math.degrees(math.atan2(M[2, 0], M[0, 0]))
    ok(abs(a + d["wing2"].get("incidence", 0)) < 0.05, f"incidencia del ala de arriba {-a:.2f}°")
    Mlo = R(P["rib_1"])
    dec = math.degrees(math.atan2(Mlo[2, 0], Mlo[0, 0])) - a    # ángulo de un ala con la otra, medido en las costillas
    ok(abs(dec - d["wing2"].get("incidence", 0) + d["wing"].get("incidence", 0)) < 0.05, f"diferencia de incidencia entre las alas {dec:.2f}°")
    for x in np.linspace(U.x0 + 0.1 * c, U.x0 + 0.8 * c, 8):    # la cara de abajo del diseño contra la costilla más su chapa
        z = float(U.wpoint(s_, (x - U.xle(s_)) / U.chord(s_), -1)[2])
        i = np.where(np.abs(pts[:, 0] - x) < 6)[0]
        ok(not len(i) or pts[i, 2].min() > z - 0.2, f"la costilla asoma por debajo en X {x:.0f}")
    q = P["cabane"]
    Mc = R(q)
    C = geo.at(Mc, np.c_[q.out, np.full(len(q.out), q.tr / 2)])
    top = C[(C[:, 2] > C[:, 2].max() - 25) & (C[:, 0] > U.x0 + 3) & (C[:, 0] < I["cabane"]["bolt_x"] + 12)]
    up = [p for p in top if abs(float(U.wpoint(abs(p[1]) / U.L, (p[0] - U.xle(abs(p[1]) / U.L)) / U.chord(abs(p[1]) / U.L), -1)[2]) - p[2]) < 1.5]
    gap = [float(U.wpoint(abs(p[1]) / U.L, (p[0] - U.xle(abs(p[1]) / U.L)) / U.chord(abs(p[1]) / U.L), -1)[2]) - p[2] for p in up]
    ok(len(gap) >= 5 and min(gap) > 0.1 and max(gap) < 0.65, f"apoyo del ala en la cabaña: {len(gap)} puntos, {min(gap):.2f} a {max(gap):.2f} mm")
    side = P["side"]
    H = m.info["body"]["_hull"]
    holes = lambda p, d_: [h.mean(0) for h in p.holes if abs(np.ptp(h[:, 0]) - d_) < 0.15 and abs(np.ptp(h[:, 1]) - d_) < 0.15]
    pa = [geo.at(Mc, [[*h, q.tr / 2]])[0] for h in holes(q, 3.1)]
    pb = [H.side.pos(h[0], h[1], 0.0) for h in holes(side, 3.1)]
    ok(2 <= len(pa) == len(pb) and all(min(math.hypot(x[0] - y[0], x[2] - y[2]) for y in pb) < 0.2 for x in pa), f"pasadores: {len(pa)} en la placa y {len(pb)} en el lateral")
    if I["strut_y"] is not None:
        z = P["strut"]
        zs = [geo.at(R(z), [[*h, z.tr / 2]])[0] for h in holes(z, 3.2)]
        for pid in ("strut_lug", "up_strut_lug"):
            for h in holes(P[pid], 3.2):
                e = geo.at(R(P[pid]), [[*h, 0.0]])[0]           # w = 0: la cara de fuera
                ok(min(math.hypot(e[0] - v[0], e[2] - v[2]) for v in zs) < 0.1, f"{pid}: su agujero no cae en el del montante")
                ok(-0.02 < z.place[0][1][1, 3] - z.tr - e[1] < 2.5, f"{pid}: entre la oreja y el montante hay {z.place[0][1][1, 3] - z.tr - e[1]:.2f} mm")
    # --- 6. resistencia, con la carga entera a 1,5·n y contada aparte
    n = 10 if t == "bipe_aero" else 6
    W, S1, S2 = d["mass"]["target_g"] / 1000 * 9.81 * n * 1.5, 0.0, 0.0
    ar = {w: 2 * np.trapezoid([SS[w].chord(v) for v in np.linspace(0, 1, 200)], np.linspace(0, SS[w].L, 200)) for w in ("wing", "wing2")}
    Lu = 1.1 * W * ar["wing2"] / sum(ar.values())
    ok(abs(L["Lu"] / Lu - 1) < 0.01, f"carga del ala de arriba {L['Lu']} y no {Lu:.1f}")
    z1 = [m.info["bi"]["share"][w] for w in ("wing", "wing2")]
    ok(1.09 < sum(z1) < 1.11, "reparto")
    xt, xb, xc = U.x0, I["cabane"]["bolt_x"], U.x0 + 0.25 * U.cr
    Rt = Lu * (xb - xc) / (xb - xt)
    fr = P["cabane_front"]
    f = fr.get("tongue").pts
    bridge = fr.out[:, 1].max() - f[:, 1].max()
    S = 1.5 * Rt / 2 / (bridge * fr.t)
    ok(S < 6.0, f"puente de la lengüeta: {S:.1f} N/mm²")
    pt = P["cabane_plate"]
    yb = abs(holes(pt, 5.6)[0][1])
    yi = pt.out[:, 1].max() - 3
    Mb = (Lu - Rt) / 2 * (yi - yb)
    B_ = Mb / ((20 - 5.6) * (pt.t * pt.qty) ** 2 / 6)
    ok(B_ < 35, f"placa de las tuercas: {B_:.0f} N/mm²")
    ok(L["bad"] is None, "loads")
    # --- 3 y 5
    if not quick:
        hit, pairs = A.run(m)
        hit = {k_: v for k_, v in hit.items() if v[0] > 30 and not k_[0].replace("up_", "").startswith("cap_")}
        ok(not hit, f"choques: {list(hit.items())[:4]}")
        enters(m, P)
    # --- alerones de las dos alas: la forma del ala, sobre las mallas que se ven (como en los de un ala)
    for w, up in (("wing", False), ("wing2", True)):
        if (d[w].get("ailerons") or {}).get("on"):
            v = MB.measure(*bif._sub(pl, m, up), dict(SS, wing=SS[w]))[0]
            ok(not v, f"alerón de {w}: {v[:3]}")
    # --- 7
    o7 = json.loads(bf.fold_json(raw))
    ok(not o7.get("debug"), f"armado: {(o7.get('debug') or [])[:3]}")
    steps = [q["key"] for q in o7["steps"]]
    ok(steps.index("cabane") < steps.index("mount") < steps.index("upper") < steps.index("film") and len(o7["parts"]) + len({e["name"] for e in o7["extras"] if e.get("made")}) == len(m.parts), f"pasos {steps}")
    cp = [c["id"] for p in o7["parts"] for c in p["copies"]]
    ok(len(set(cp)) == len(cp) and sorted(i for q in o7["steps"] for i in q["copies"]) == sorted(cp), "cada copia, en un solo paso")
    ids = set(cp)
    ok(all(j[k_]["copy"] in ids for j in o7["joints"] for k_ in "ab") and all(e.get("with", cp[0]) in ids for e in o7["extras"]), "uniones o listones con copias que no existen")
    near = {c["id"]: np.array(c["M"]).reshape(4, 4) for p in o7["parts"] for c in p["copies"]}
    far = max(float(np.linalg.norm(geo.at(near[j["a"]["copy"]], [j["a"]["pts"][0]])[0] - geo.at(near[j["b"]["copy"]], [j["b"]["pts"][0]])[0])) for j in o7["joints"] if j["id"][0] == "n")
    ok(far < 0.1, f"las uniones de las dos alas quedan a {far:.2f} mm")
    n = balsa_pdf.count(pl, m, "plan", "A4")
    s = pl["summary"]
    print(f"{t}:{k} {tag}{o or ''} {s['mass_total_g']:.0f} g (meta {d['mass']['target_g']:.0f}), plomo {s['cg']['lead_g']} g, morro −{s['cg']['nose_cut']:.0f} mm, {s['sheets']} planchas, plano {n} hojas; "
          f"cabaña {L['side']:.0f}, placa {B_:.0f}, puente {S:.1f} N/mm²  {time.time() - t0:.0f} s", flush=True)


RAROS = [                                                       # (nombre, tipo, balsa, cambios): lo que la persona puede tocar
    ("arriba +2°", "biplane", {}, {"wing2": {"incidence": 2}}), ("abajo 1,5°, arriba −1°", "biplane", {}, {"wing": {"incidence": 1.5}, "wing2": {"incidence": -1}}),
    ("los dos con 4° de diedro", "biplane", {}, {"wing": {"dihedral": 4}, "wing2": {"dihedral": 4}}), ("sin montantes", "biplane", {}, {"struts": {"on": False}}),
    ("sin alerones arriba", "biplane", {}, {"wing2": {"ailerons.on": False}}), ("sin alerones", "biplane", {}, {"wing": {"ailerons.on": False}, "wing2": {"ailerons.on": False}}),
    ("arriba en punta y recta", "bipe_aero", {}, {"wing2": {"tip_chord": 120, "tip": "square"}}), ("montantes en I y a media ala", "biplane", {}, {"struts": {"kind": "I", "y": [0.45]}}),
    ("montantes en la punta", "bipe_aero", {}, {"struts": {"kind": "N", "y": [0.9]}}), ("sin decalaje", "biplane", {}, {"wing2": {"x": "+43"}}),
    ("arriba más atrás", "biplane", {}, {"wing2": {"x": "+80"}}), ("más separadas", "biplane", {}, {"wing2": {"z": "+60"}}), ("más juntas", "biplane", {}, {"wing2": {"z": "-20"}}),
    ("80 cm", "biplane", {}, {"scale": 0.8}), ("155 cm", "biplane", {}, {"scale": 1.55}), ("80 cm", "bipe_aero", {}, {"scale": 800 / 900}),
    ("pesado", "biplane", {}, {"mass": {"target_g": 2600}}), ("pulgadas y K40", "biplane", {"units": "in", "machine": "k40"}, {}), ("cúter", "bipe_aero", {"cut": "knife"}, {}),
    ("pulgadas", "bipe_aero", {"units": "in"}, {}), ("arriba corta", "biplane", {}, {"wing2": {"span": 760}}), ("madera gruesa", "biplane", {"real": {"ply3": 3.3, "birch3": 3.3, "balsa1": 1.1}}, {}),
    ("madera fina", "bipe_aero", {"real": {"ply3": 2.7, "birch3": 2.8}}, {}),
    ("servo y oreja en el mismo hueco", "bipe_aero", {}, {"scale": 1.21, "fuselage": {"kind": "round"}, "wing2": {"span": 1110}, "struts": {"kind": "N", "y": [0.61]}}),
    ("el alma acaba antes del montante", "biplane", {}, {"scale": 0.92, "wing": {"dihedral": 4.7, "tip_chord": 97.7}, "wing2": {"dihedral": 3, "airfoil": "n0012-il"}, "struts": {"kind": "N", "y": [0.82]}}),
    ("la tapa cae sobre la placa del tren", "biplane", {}, {"scale": 1.26, "fuselage": {"height": 170.2}, "wing2": {"x": 283.5, "airfoil": "naca:0015", "span": 1294}}),
    ("montante grande y máquina pequeña", "bipe_aero", {"machine": "k40"}, {"scale": 1300 / 900}), ("mucho diedro en las dos", "biplane", {}, {"scale": 1.5, "wing": {"dihedral": 4.8}, "wing2": {"dihedral": 5.3}}),
    ("cuerdas distintas", "biplane", {}, {"wing2": {"root_chord": 190, "tip_chord": 190}}),
]


def enters(m, P):
    """El ala de arriba, 0 a 9 mm por detrás de su sitio y con la cola 1 a 3° levantada, girando en la lengüeta; las placas y los montantes, desde fuera."""
    cab = [A.It(p.id, s, sg) for p in m.parts if p.id.startswith("cabane") for s in p.sols for sg in ((1, -1) if s.both else (1,))]
    t = m.info["wing2"]["tongue"]
    wing = [A.It(p.id, s, sg) for p in m.parts if p.id in ("up_rib_0", "up_rib_1", "up_skin_c_bot", "up_skin_d0_bot") for s in p.sols for sg in ((1, -1) if s.both else (1,))]
    worst = {}
    for back in (0, 1.5, 3, 5, 7, 9):
        best = None
        for deg in (0.0, 0.5, 1.0, 2.0, 3.0):                   # con uno que valga, entra
            a = math.radians(deg)
            n = 0
            for w in wing:
                q = w.pts()[::3] - (t["x0"], 0, t["z"])
                q = np.c_[q[:, 0] * math.cos(a) - q[:, 2] * math.sin(a), q[:, 1], q[:, 0] * math.sin(a) + q[:, 2] * math.cos(a)] + (t["x0"] + back, 0, t["z"])
                for c in cab:
                    u = q[((q > c.lo) & (q < c.hi)).all(1)]
                    n += int(c.has(u, 0.2).sum()) if len(u) else 0
            best = n if best is None else min(best, n)
        worst[back] = best
    ok(max(worst.values()) <= 15, f"el ala de arriba no entra: {worst}")
    rest = [p for p in m.parts if p.group in ("side", "former", "deck") or p.id in ("cabane_front", "cabane_plate")]
    r = A.slide(m, [P["cabane"]], rest, (0, 0, 0), (0,))
    for k in (0.5, 1.5, 3, 5, 10):                              # la placa derecha llega desde fuera
        for a in [A.It("cabane", s, 1) for s in P["cabane"].sols]:
            q = a.pts()[::2] + (0, k, 0)
            for p in rest:
                for s in p.sols:
                    b = A.It(p.id, s, 1)
                    u = q[((q > b.lo) & (q < b.hi)).all(1)]
                    n = int(b.has(u, 0.12).sum()) if len(u) and b.flat else 0
                    if n > 12:
                        r[p.id] = (n, k)
    ok(not {k: v for k, v in r.items() if v[0] > 12}, f"la placa de la cabaña no entra: {r}")
    if "strut" in P:
        best = None                                             # recto desde fuera o siguiendo el diedro de las alas: con un camino que valga, entra
        for up in (0.0, *sorted({abs(m.info[w]["panel"].tan) for w in ("wing", "wing2")} - {0.0})):
            no = {}
            for k in (0, 1, 3, 8, 20):
                for a in [A.It("strut", s, 1) for s in P["strut"].sols]:
                    q = a.pts()[::2] + (0, k, k * up)
                    for p in m.parts:
                        if p.id == "strut" or p.group in ("gauge", "side", "former", "deck", "tray", "hatch", "vtail", "htail"):
                            continue
                        for s in p.sols:
                            b = A.It(p.id, s, 1)
                            if (q.max(0) < b.lo).any() or (q.min(0) > b.hi).any():
                                continue
                            u = q[((q > b.lo) & (q < b.hi)).all(1)]
                            n = int(b.has(u, 0.12).sum()) if len(u) else 0
                            if n > 12:
                                no[p.id] = (n, k)
            best = no if best is None or len(no) < len(best) else best
            if not no:
                break
        for sg in (1, -1):                                      # o inclinado, girando sobre su canto de abajo (o de arriba): así entra entre dos alas con distinto diedro
            if not best:
                break
            no = {}
            for deg in (0, 1, 2, 4, 8, 15):
                a = math.radians(deg)
                for s in P["strut"].sols:
                    q = A.It("strut", s, 1).pts()[::2]
                    y0, z0 = q[:, 1].min(), q[:, 2].min() if sg > 0 else q[:, 2].max()
                    u, v = q[:, 1] - y0, (q[:, 2] - z0) * sg
                    q = np.c_[q[:, 0], y0 + u * math.cos(a) + v * math.sin(a), z0 + sg * (v * math.cos(a) - u * math.sin(a) + 3.0 * math.sin(a))]
                    for p in m.parts:
                        if p.id == "strut" or p.group in ("gauge", "side", "former", "deck", "tray", "hatch", "vtail", "htail"):
                            continue
                        for s2 in p.sols:
                            b = A.It(p.id, s2, 1)
                            w = q[((q > b.lo) & (q < b.hi)).all(1)]
                            n = int(b.has(w, 0.12).sum()) if len(w) else 0
                            if n > 12:
                                no[p.id] = (n, deg)
            best = no if len(no) < len(best) else best
        no = best
        ok(not no, f"el montante choca al llegar: {no}")


if __name__ == "__main__":
    o = next((json.loads(a) for a in sys.argv[1:] if a[0] == "{"), {})
    todo = [tuple(a.split(":")) for a in sys.argv[1:] if ":" in a and a[0] != "{"] or CASES
    if len(sys.argv) == 1:
        who()
    if "raros" in sys.argv:                                     # raros [rapido] [i/n]
        i, n = next((map(int, a.split("/")) for a in sys.argv if "/" in a and a[0].isdigit()), (0, 1))
        for tag, t, b, mod in RAROS[i::n]:
            try:
                one(t, "def", b, "rapido" in sys.argv, mod, f"[{tag}] ")
            except Exception as e:                              # noqa: BLE001
                import traceback
                ok(False, f"[{tag}] {t}: {e!r} {traceback.format_exc()[-300:]}")
        todo = []
    for t, k in todo:
        one(t, k, o, "rapido" in sys.argv)
    print("TODO BIEN" if not fails else f"{fails} FALLOS")
    sys.exit(bool(fails))
