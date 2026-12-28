"""BALSA, servos: el dibujo es el plano. El marco que dibuja la página (summary.servos[].frame) contra el hueco cortado (parts[].holes puestos con su matriz), en los
37 aviones: la caja del servo tiene que caer dentro de su hueco, centrada, y con su postura. Y las dos posturas, la que cabe y la que no.
    .venv/bin/python docs/avion/tests/test_balsa_servos.py [trainer…]"""
import copy
import glob
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import numpy as np  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_geo as geo, balsa_servos as bs  # noqa: E402

from mech3d import balsa_sheets  # noqa: E402
balsa_sheets.layout, balsa.sound = lambda *a, **k: [], lambda *a: True      # (repartir en planchas es lo lento, y aquí no se mira)
bad, n_ok, table = [], 0, []


def ck(ok, *a):
    global n_ok
    n_ok += bool(ok)
    if not ok:
        bad.append(" ".join(map(str, a)))


def corners(F):
    """Las esquinas del cuerpo y de las orejas."""
    o, u, v, w = (np.array(F[k]) for k in "ouvw")
    B, out = F["box"], []
    for L, z0, z1 in ((B["L"], 0, B["H"]), (B["ears"], B["ear_z"], B["ear_z"] + B["ear_t"])):
        out.append(np.array([o + u * a * L / 2 + v * b * B["W"] / 2 + w * z for a in (-1, 1) for b in (-1, 1) for z in (z0, z1)]))
    return out


def revisa(n, pl, m, want):
    S = pl["summary"]["servos"]
    by = {p.id: p for p in m.parts}
    for s in S:
        F, W = s["frame"], np.array(s["frame"]["w"])
        ck(abs(np.linalg.det(np.array([F["u"], F["v"], F["w"]])) - 1) < 1e-4, n, s["id"], "ejes torcidos")
        body, ears = corners(F)
        if s["mount"] == "wing":
            fr = [(p, M) for p in m.parts if isinstance(getattr(p, "servo", None), dict) for sd, M in p.place if (sd or "R") == s["side"]]
        elif s["mount"] == "fuselage":
            fr = [(by["servo_tray"], by["servo_tray"].place[0][1])]
        else:
            fr = [(p, M) for p in m.parts if p.group in ("htail", "vtail", "ctrl", "tail") or p.id.startswith(("htail", "vtail", "tail", "wing", "fin", "stab", "canard")) for sd, M in p.place]
        if n.startswith("profile3d") and s["mount"] == "tail":       # el de tabla: pegado al costado de la plancha, sin hueco ni huella
            continue
        # el hueco (o la huella) más cercano al centro del cuerpo
        best = None
        c = np.array(F["center"])
        for p, M in fr:
            I = np.linalg.inv(M)
            q = (I @ np.append(c, 1))[:3]
            for h in [*p.holes, *(k for k, cl in p.marks if cl)] if s["mount"] == "tail" else p.holes:
                h = np.asarray(h)
                lo, hi = h.min(0), h.max(0)
                if min(hi - lo) < 7:
                    continue
                e = np.linalg.norm(q[:2] - (lo + hi) / 2) + 3 * max(0, abs(q[2]) - 25)
                if best is None or e < best[0]:
                    best = (e, p, I, h, q)
        ck(best is not None, n, s["id"], "sin hueco")
        if best is None:
            continue
        e, p, I, h, q = best
        w = I[:3, :3] @ W
        flat = abs(w[2]) < 0.5
        ck(flat == (s["pose"] == "flat"), n, s["id"], "la postura no es la del hueco")
        B = (I[:3, :3] @ body.T).T + I[:3, 3]
        out = 0.0
        if s["mount"] == "tail" and flat:                       # pegado: el fondo y la huella coinciden
            lo, hi = h.min(0), h.max(0)
            out = max(float(max(lo[0] - B[:, 0].min(), B[:, 0].max() - hi[0], lo[1] - B[:, 1].min(), B[:, 1].max() - hi[1])), 0)
        else:
            from mech3d.aircraft import _seg_dist
            g = B[~geo.inside(B[:, :2], h)][:, :2]
            out = max([0.0] + [float(_seg_dist(h, a, a[None]).min()) if False else float(min(np.linalg.norm(np.cross(np.append(b2 - b1, 0), np.append(a - b1, 0))) / max(np.linalg.norm(b2 - b1), 1e-9) for b1, b2 in zip(h, np.roll(h, -1, 0)))) for a in g])
            if flat and s["type"] != "8mm":
                E = (I[:3, :3] @ ears.T).T + I[:3, 3]
                ck(geo.inside(E[:, :2], h).all(), n, s["id"], "las orejas no pasan por el hueco")
            if s["pose"] == "up":                               # las orejas apoyan en la madera
                z = (I @ np.append(np.array(F["o"]) + W * F["box"]["ear_z"], 1))[2]
                ck(min(abs(z), abs(z - p.tr)) < 0.1, n, s["id"], f"las orejas no apoyan ({z:.1f})")
        ck(out < 0.5, n, s["id"], f"el cuerpo se sale {out:.1f} mm de su hueco en {p.id}")
        if s["mount"] == "wing":
            ck(-0.1 < B[:, 2].min() < 0.5 if flat else True, n, s["id"], f"no queda a ras: {B[:, 2].min():.1f}")
            ck((I @ np.append(np.array(s["A0"]), 1))[2] < -2.5, n, s["id"], "el brazo no sale por debajo")
            ln = np.linalg.norm(np.subtract(s["H0"], s["A0"]))
            ck(ln > 24.5, n, s["id"], f"varilla de {ln:.0f} mm")
            table.append((n, s["id"], s["type"], s["pose"], s["room"], s["poses"]["up"]["fits"], round(ln)))
    # los dos lados, en espejo
    for s in S:
        o = next((q for q in S if q["id"] == s["id"][:-1] + "L"), None) if s["id"].endswith("R") and s["mount"] != "fuselage" else None
        if o:
            ck(np.allclose(np.array(s["frame"]["center"]) * (1, -1, 1), o["frame"]["center"], atol=0.02) and np.allclose(np.array(s["A0"]) * (1, -1, 1), o["A0"], atol=0.02), n, s["id"], "no es espejo")
    return S


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(os.path.basename(f)[:-5] for f in glob.glob(HERE + "/designs/*.json"))
    for n in names:
        raw = json.load(open(f"{HERE}/designs/{n}.json", encoding="utf-8"))["designs"]["def"]
        pl, m = balsa.full(raw)
        if m is None:
            continue
        S = revisa(n, pl, m, "flat")
        d = ac.normalize_design(raw)
        for k, c in (("htail", "elevator"), ("vtail", "rudder")):      # ningún mando sin su servo dibujado
            if (d.get(k) or {}).get("on") and d[k][c]["on"]:
                ck(any(s["surface"] == k for s in S), n, k, "sin servo")
        mv = sum(2 * len(bs.mandos_ala(d[k])[:1]) for k in ("wing", "wing2", "wing3") if k in d and d[k].get("on", True))
        ck(sum(s["surface"].startswith("wing") for s in S) >= mv, n, "alas sin servo")
        print(n, [(s["id"], s["mount"], s["type"], s["pose"]) for s in S if not s["id"].endswith(".L")], flush=True)
        # de pie donde quepa; donde no, se dice y sale acostado
        q = copy.deepcopy(raw)
        ch = False
        for k in ("wing", "wing2", "wing3"):
            w = d.get(k) or {}
            for i, _ in bs.mandos_ala(w):
                if isinstance(w.get("controls"), list):
                    c = next((c for c in q[k]["controls"] if c.get("id") == i), None)
                else:
                    c = q[k].get(i)
                if isinstance(c, dict):
                    c["servo"] = dict(c.get("servo") or {}, on=False, pose="up")
                    ch = True
        if ch:
            pl2, m2 = balsa.full(q)
            ck(m2 is not None, n, "de pie ya no sale")
            if m2 is not None:
                S2 = revisa(n + " (de pie)", pl2, m2, "up")
                fits = {s["id"]: s["poses"]["up"]["fits"] for s in S if s["mount"] == "wing"}
                for s in S2:
                    if s["mount"] == "wing":
                        ck((s["pose"] == "up") == fits.get(s["id"]), n, s["id"], "postura", s["pose"], "y cabía de pie:", fits.get(s["id"]))
    for t in table:
        print(*t)
    print(f"{n_ok} bien, {len(bad)} mal")
    for b in bad[:60]:
        print("  MAL", b)
    sys.exit(bool(bad))
