"""BALSA: lo que cazó el intento de romperlo (25 dic 2026) y no miraba ninguna otra prueba.
    docs/avion/tests/heavy.sh .venv/bin/python -B docs/avion/tests/test_balsa_romper.py [tipo:tam …] [--j 3]
Por cada avión que no es de los 9 de siempre: el centro de gravedad, pieza a pieza y contado aquí aparte; la batería, en su sitio sin meterse en madera y con una tapa (o un ala que se
quita) por donde entrar; el disco de la hélice, libre de madera; los tapajuntas, pesados; y el archivo sin compensar el corte (servicio de corte y cúter), que antes fallaba en dos aviones."""
import glob
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, *[".."] * 3)), HERE]
import numpy as np  # noqa: E402
import balsa_repaso as RP  # noqa: E402
from mech3d import balsa, balsa_fold, balsa_geo as geo, balsa_mass  # noqa: E402

NINE = ("trainer", "trainer_low", "sport", "stol", "glider", "motoglider", "bush", "biplane", "bipe_aero")


def x_of(q):
    """X del centro de una pieza, por su malla en 3D (media de los triángulos por su área), a los dos lados igual."""
    S = [s.mesh()[:2] for s in q.sols]
    A, X = 0.0, 0.0
    for V, T in S:
        T = np.asarray(V)[np.asarray(T)]
        a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        A, X = A + a.sum(), X + (a * T[:, :, 0].mean(1)).sum()
    return X / A if A else None


def uno(a):
    t, z = a
    bad, raw = [], RP.design(t, z)
    pl, m = balsa.full(raw)
    if m is None:
        return a, None, [], 0
    M, cg = pl["summary"]["mass_items"], pl["summary"]["cg"]
    # --- equilibrio, con la madera sumada aquí
    g = gx = 0.0
    for q in [*m.parts, *m.sticks]:
        if q.group in ("gauge", "coupon") or not q.mass():
            continue
        x = x_of(q)
        x = float(q.P[:, 0].mean()) if x is None else x
        w = q.mass() * q.qty
        g, gx = g + w, gx + w * x
        if isinstance(q, geo.Bulk) and np.ptp(q.P[:, 0]) < 1 and abs(balsa_mass.stick_x(q) - q.P[0, 0]) > 0.5:
            bad.append(f"{q.id}: pesa en X = {balsa_mass.stick_x(q):.0f} y está en {q.P[0, 0]:.0f}")
    wood = sum(q["g"] for q in M if q["name"] in ("Ala", "Cuerpo", "Cola"))
    rest = [q for q in M if q["name"] not in ("Ala", "Cuerpo", "Cola")]
    x = (gx + sum(q["g"] * q["x"] for q in rest)) / (g + sum(q["g"] for q in rest))
    if abs(g - wood) > 0.01 * wood + 1:
        bad.append(f"la madera pesa {g:.0f} g y cuenta {wood:.0f}")
    if abs(x - cg["x"]) > 6:
        bad.append(f"el centro de gravedad sale en {x:.1f} y tenía que ser {cg['x']:.1f}")
    # --- batería y hélice, contra toda la madera plana
    E = {e["id"]: np.array(e["mesh"]["v"], float).reshape(-1, 3) for e in json.loads(balsa_fold.fold_json(raw))["extras"] if not e.get("made")}
    S = [(p.id, s, sg) for p in m.parts if p.group not in ("gauge", "coupon") for s in p.sols if hasattr(s, "inside") for sg in ((1, -1) if s.both else (1,))]
    B = next((v for k, v in E.items() if "batt" in k), None)
    if B is None:
        bad.append("sin batería")
    else:
        o = np.argsort(B[:, 0])
        a0, a1, hw, hh = B[o[:4]].mean(0), B[o[-4:]].mean(0), np.ptp(B[:, 1]) / 2 - 0.4, np.ptp(B[o[:4]][:, 2]) / 2 - 0.4
        Q = np.array([a0 + (a1 - a0) * f + (0, u * hw, v * hh) for f in np.linspace(0.01, 0.99, 50) for u in np.linspace(-1, 1, 11) for v in np.linspace(-1, 1, 9)])
        for pid, s, sg in S:
            n = int(s.inside(Q * (1, sg, 1), 0.6).sum())
            if n > 3:
                bad.append(f"la batería se mete en {pid} ({n} puntos)")
        b = m.info["body"]
        if "trays" in b and "bat_box" not in b and not b.get("hatch") and not b.get("seat") and "no_bat" in b:
            bad.append("no hay por dónde meter la batería")
    for k, V in E.items():
        if "prop" in k:
            c, r, x0 = (V.min(0) + V.max(0)) / 2, np.ptp(V[:, 1]) / 2 + 2, (V[:, 0].min() + V[:, 0].max()) / 2
            an, R = np.meshgrid(np.linspace(0, 2 * np.pi, 121), np.linspace(4, r, 40))
            for dx in (-4.0, 0.0, 4.0):
                Q = np.c_[np.full(an.size, x0 + dx), c[1] + (R * np.cos(an)).ravel(), c[2] + (R * np.sin(an)).ravel()]
                hit = {pid for pid, s, sg in S if s.inside(Q * (1, sg, 1), 0.05).any()}
                if hit:
                    bad.append(f"{k} pasa por {sorted(hit)[:4]}")
                    break
    # --- sin compensar el corte
    for q in ({"machine": "service"}, {"cut": "knife"}):
        s = balsa.full(RP.design(t, z, **q))[0]["support"]
        if not s["ok"]:
            bad.append(f"con {q} no sale: {s['why'][0]['msg']}")
    return a, x - cg["x"], bad, cg["lead_g"]


if __name__ == "__main__":
    A = sys.argv[1:]
    j = int(A[A.index("--j") + 1]) if "--j" in A else 3
    T = [t for t in sorted(os.path.basename(f)[:-5] for f in glob.glob(HERE + "/designs/*.json")) if t not in NINE and t != "twin_body"]
    todo = [tuple(q.split(":")) for q in A if re.fullmatch(r"\w+:(min|def|max)", q)] or [(t, z) for z in ("def", "min", "max") for t in T]
    n, t0 = 0, time.time()
    with ProcessPoolExecutor(j) as ex:
        for (t, z), dx, bad, lead in ex.map(uno, todo):
            n += bool(bad)
            print("MAL " if bad else "no  " if dx is None else "bien", f"{t}:{z}", "" if dx is None else f"CG {dx:+.1f} mm, plomo {lead:g} g", flush=True)
            for q in bad:
                print("     ✗", q, flush=True)
    print(f"{'TODO BIEN' if not n else str(n) + ' MAL'} de {len(todo)} ({time.time() - t0:.0f} s)")
    sys.exit(bool(n))
