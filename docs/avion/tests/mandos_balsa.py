"""BALSA: que el alerón tenga la forma del ala (docs/avion/specs/mandos_forma_spec.md §6). `.venv/bin/python docs/avion/tests/mandos_balsa.py [i/n] [mm|in] [tipo]`

Mide sobre las MALLAS que ve la persona (`model3d`), con rayos verticales, contra el perfil del diseño sacado de Surf.outline (no de balsa_wing).
Los 7 tipos en mínimo, normal y máximo, en mm y en pulgadas; tres estaciones de envergadura. El giro de ±25° lo mira test_balsa_fit.py (bloque 8).
test_mandos_forma.py sólo llama a main()."""
import math, os, sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, "..", "..", "..")), HERE]
import numpy as np  # noqa: E402
from mech3d import balsa, balsa_geo as geo  # noqa: E402
import test_balsa_fit as F  # noqa: E402

LIM = {"X": 0.5, "borde": 0.8, "Y": 0.3, "escalón": 0.3, "hueco fijo": 0.3}      # (el último, con lo que redondea la vista: 0,1 mm por cara)


def hits(tri, s, x):
    """Alturas n donde la vertical (s, x) corta los triángulos (m, 3, (s, x, n)), de abajo a arriba."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        u = ((s - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (x - a[:, 1])) / d
        v = ((b[:, 0] - a[:, 0]) * (x - a[:, 1]) - (s - a[:, 0]) * (b[:, 1] - a[:, 1])) / d
        k = (np.abs(d) > 1e-9) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        return np.sort((a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))[k])


def measure(pl, m, SS):
    """→ (fallos, medidas) de un avión."""
    bad, st, I = [], {}, m.info["wing"]
    A, D = I["aileron"], F.Ref(None, SS["wing"], I["dz"])
    T = {}
    for q in pl["model3d"]:
        if q["id"].endswith("_R") and (q["part"].startswith(("ail_", "skin_te_", "skin_c_")) or q["part"] == "rear_spar"):
            V = D.local(np.array(q["mesh"]["v"], float).reshape(-1, 3))
            T[q["part"]] = V[np.array(q["mesh"]["i"]).reshape(-1, 3)]
    if [q for q in A["pieces"] if q not in T]:
        return [f"faltan mallas: {[q for q in A['pieces'] if q not in T]}"], st
    ctl, fix = np.vstack([T[q] for q in A["pieces"]]), np.vstack([v for k, v in T.items() if not k.startswith("ail_")])
    H = D.local(np.array(A["hinge"]))
    up = lambda k, v: st.__setitem__(k, max(st.get(k, 0.0), float(v)))
    for f in (0.1, 0.5, 0.9):
        s = A["s"][0] + (A["s"][1] - A["s"][0]) * f
        xh, xe = float(np.interp(s, H[:, 0], H[:, 1])), D.S.xle(s * D.c / D.S.L) + D.S.chord(s * D.c / D.S.L)
        h, c = D.prof(s, xh, 1) - D.prof(s, xh, 0), xe - xh
        x0 = min(x for x in np.arange(xh, xe, 0.1) if len(hits(T["ail_bot"], s, x)))      # donde empieza la chapa de abajo
        up("ranura", x0 - (xh - 1) - 0.52 * h)
        dev = lambda x: (hits(ctl, s, x)[-1] - D.prof(s, x, 1), hits(ctl, s, x)[0] - D.prof(s, x, 0))
        for k in (0.1, 0.3, 0.5, 0.7, 0.9):
            x = xh + c * k
            t, b = dev(x)
            up("X", abs(t))
            if x > x0 + 0.1:                                     # (en el 10 % de la cuerda, por abajo, está la ranura para girar)
                up("X", abs(b))
            else:
                st["en la ranura"] = st.get("en la ranura", 0) + 1
        up("borde", max(map(abs, dev(xe - 0.15))))
        # cerrado: arriba y abajo hay chapa, y dentro no asoma nada
        for k in (0.3, 0.6, 0.9):
            x = xh + c * k
            if not (len(hits(T["ail_top"], s, x)) >= 2 and len(hits(T["ail_bot"], s, x)) >= 2):
                bad.append(f"s {s:.0f}: abierto al {100 * k:.0f} % de la cuerda del alerón")
        # la cara de arriba, seguida
        jump = lambda x, G: hits(G, s, x)[-1] - D.prof(s, x, 1)
        up("Y", abs(jump(xh - 1.5, fix) - jump(xh + 0.5, ctl)))
        g = np.array([jump(x, ctl) for x in np.arange(xh + 0.15, xe - 0.15, 0.25)])
        up("escalón", np.abs(g[2:] - g[:-2]).max())              # lo que cambia en medio milímetro
        # delante de la bisagra, madera de arriba abajo: chapa, larguero trasero, chapa
        z = hits(fix, s, xh - 2.5)
        up("hueco fijo", max([z[i + 1] - z[i] for i in range(1, len(z) - 1, 2)] or [0.0]))
        up("ala abierta", max(abs(z[-1] - D.prof(s, xh - 2.5, 1)), abs(z[0] - D.prof(s, xh - 2.5, 0))))
    ends = [p for p in m.parts if p.id.startswith(("ail_rib", "ail_horn"))]
    st["costillitas"] = len(ends)
    if ends and (min(p.s for p in ends) - A["s"][0] > 3 or A["s"][1] - max(p.s for p in ends) > 3):
        bad.append("un extremo del alerón queda sin costillita")
    # peso, los dos ya lijados (el borde de atrás de las chapas queda en cuña): el volumen de las mallas, y enfrente, la cuña maciza de antes, ya lijada (lo que dejaba la plantilla: el perfil, con el frente a 27° y el borde de salida del grueso de la chapa)
    vol = lambda V, t: abs(np.einsum("ij,ij->i", V[t[:, 0]], np.cross(V[t[:, 1]], V[t[:, 2]])).sum()) / 6
    st["g"] = sum(vol(*q.mesh()[:2]) * geo.MATS[p.mat]["rho"] * 1e-6 for p in m.parts if p.id in A["pieces"] for q in p.sols)
    st["sin lijar"] = sum(p.mass() for p in m.parts if p.id in A["pieces"])
    old = 0.0
    S_ = np.linspace(*A["s"], 9)
    for s in S_:
        xh, xe = float(np.interp(s, H[:, 0], H[:, 1])), D.S.xle(s * D.c / D.S.L) + D.S.chord(s * D.c / D.S.L)
        x = np.linspace(xh, xe, 200)
        t = np.array([min(max(D.prof(s, q, 1) - D.prof(s, q, 0), I["e"]), (q - xh) / math.tan(math.radians(27))) for q in x])
        old += float(((t[1:] + t[:-1]) / 2 * np.diff(x)).sum()) * (S_[-1] - S_[0]) / len(S_)
    st["antes"] = old * geo.MATS["balsa"]["rho"] * 1e-6
    for k, v in LIM.items():
        if st[k] > v + 0.03:                                     # (la vista llega redondeada a 0,1 mm: 0,05 por punto)
            bad.append(f"{k}: {st[k]:.2f} mm y el límite es {v}")
    if st["ranura"] > 1.5:
        bad.append(f"ranura {st['ranura'] - 1.5:.2f} mm más ancha de lo previsto")
    if st["ala abierta"] > 0.3:
        bad.append(f"el larguero trasero no llega a las caras: {st['ala abierta']:.2f}")
    if st["g"] > st["antes"]:
        bad.append(f"pesa más que antes: {st['g']:.1f} y {st['antes']:.1f} g")
    return bad, st


def main(argv=()):
    part = next((tuple(map(int, a.split("/"))) for a in argv if "/" in a), (1, 1))
    units = [a for a in argv if a in ("mm", "in")] or ["mm", "in"]
    J = [(t, z, u) for u in units for t in ([a for a in argv if a in F.YES7] or F.YES7) for z in ("min", "def", "max")][part[0] - 1::part[1]]
    fails, n, worst = 0, 0, {}
    for t, z, u in J:
        raw = dict(F.design(t, z), balsa={"units": u})
        pl, m = balsa.full(raw)
        if m is None:
            continue
        n += 1
        bad, st = measure(pl, m, balsa._check(balsa._plain(raw))[3])
        fails += bool(bad)
        for k in (*LIM, "ranura"):
            worst[k] = max(worst.get(k, -9), st.get(k, -9))
        print(f"{t:12}{z:4}{u}  " + "  ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}" for k, v in st.items()) + ("  MAL " + "; ".join(bad) if bad else "  bien"), flush=True)
    print(f"balsa: {n} aviones · peor caso: " + ", ".join(f"{k} {v:.2f}" for k, v in worst.items()) + (" · TODO BIEN" if not fails else f" · {fails} CON FALLOS"))
    return fails


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1:])))
