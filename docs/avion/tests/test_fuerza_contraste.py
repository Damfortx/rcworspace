"""Contraste de «Ver la fuerza del ala» con OTRA red, escrita aparte en Python: anillos de vórtices con estela, las dos mitades del avión de verdad (sin espejo),
y la fuerza medida en cada segmento con el aire que le llega (Kutta-Joukowski), no en la estela lejana.
    .venv/bin/python docs/avion/tests/test_fuerza_contraste.py [tipo,tipo…]      (medio minuto los 37)
Compara, en cada avión: pendiente de sustentación, punto neutro y resistencia inducida a un ángulo dado, con las alas como placas con su torsión."""
import json
import os
import subprocess
import sys
import tempfile

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):          # como mucho dos núcleos
    os.environ.setdefault(_v, "2")
import numpy as np  # noqa: E402

RHO = 1.225


def seg(P, A, B):
    """velocidad en P (n,3) de los segmentos A→B (m,3), Γ = 1 → (n, m, 3)"""
    a, b = P[:, None] - A[None], P[:, None] - B[None]
    na, nb = np.linalg.norm(a, axis=2), np.linalg.norm(b, axis=2)
    c = np.cross(a, b)
    den = na * nb * (na * nb + (a * b).sum(2))
    with np.errstate(all="ignore"):
        k = np.where((c ** 2).sum(2) > 1e-14, (na + nb) / den, 0.0)
    return np.nan_to_num(c * k[..., None]) / (4 * np.pi)


def ray(P, A, e2=0.0):
    """de A al infinito hacia +X; e2 = radio² del núcleo (n, m)"""
    a = P[:, None] - A[None]
    na = np.linalg.norm(a, axis=2)
    h = a[..., 1] ** 2 + a[..., 2] ** 2 + e2
    with np.errstate(all="ignore"):
        k = np.where(h > 1e-14, (1 + a[..., 0] / na) / h, 0.0) / (4 * np.pi)
    return np.stack([0 * k, -a[..., 2] * k, a[..., 1] * k], 2)


def build(m, nc, sub):
    """malla de anillos: esquinas (a = lado menor y, b = lado mayor y; delante, detrás), punto de control y normal"""
    E = []
    for si, s in enumerate(m["surfs"]):
        for q in s["strips"]:
            A, B = np.array(q["a"]), np.array(q["b"])
            for i in range(sub):
                a, b = A + (B - A) * i / sub, A + (B - A) * (i + 1) / sub
                E.append((a, b, si))
                E.append((b * [1, -1, 1], a * [1, -1, 1], si))
    out = []
    for a, b, si in E:
        at = lambda e, x: e[0] + (e[1] - e[0]) * x
        n = np.cross(((a[1] + b[1]) - (a[0] + b[0])) / 2, at(b, .25) - at(a, .25))
        n /= np.linalg.norm(n)
        for k in range(nc):
            x0, x1 = (k + .25) / nc, (k + 1.25) / nc
            out.append((at(a, x0), at(b, x0), at(a, x1), at(b, x1), (at(a, (k + .75) / nc) + at(b, (k + .75) / nc)) / 2, n, k == nc - 1, k == 0, si, abs(b[0][1] - a[0][1])))
    return [np.array(v) for v in zip(*out)]


def solve(m, nc=6, sub=1, alpha=0.05, core=False):
    A0, B0, A1, B1, C, N, last, first, si, wd = build(m, nc, sub)

    def induced(P):
        v = seg(P, A0, B0) + seg(P, B0, B1) + seg(P, B1, A1) + seg(P, A1, A0)
        # la estela: sigue al borde de atrás del último anillo (que se anula con su primer segmento). Núcleo sólo entre un ala y la estela de OTRA que le pasa rozando
        e2 = np.where(si[:, None] != si[None, last], (0.5 * np.maximum(wd[:, None], wd[None, last])) ** 2, 0.0) if core else 0.0
        v[:, last] += ray(P, B1[last], e2) - ray(P, A1[last], e2) - seg(P, B1[last], A1[last])
        return v
    M = np.einsum("ijk,ik->ij", induced(C), N)
    res = []
    for a in (alpha, 0.0, 0.02):                                   # ángulo alpha; y 0 y 0,02 para la pendiente y el punto neutro
        U = np.array([np.cos(a), 0, np.sin(a)])
        G = np.linalg.solve(M, -N @ U)
        n = len(G)
        g = G.copy()
        idx = np.arange(n)
        g[~first] -= G[idx[~first] - 1]                             # Γ neta en cada segmento de delante
        mid, L = (A0 + B0) / 2, B0 - A0
        F = np.cross(U + np.einsum("ijk,j->ik", induced(mid), G), L) * g[:, None]
        # los costados de los anillos también empujan si el aire no va justo a lo largo: segmentos A1→A0 y B0→B1
        for P, Q in ((A1, A0), (B0, B1)):
            F += np.cross(U + np.einsum("ijk,j->ik", induced((P + Q) / 2 + 1e-9), G), Q - P) * G[:, None]
        F *= 2                                                       # por q (½ρV²)
        lift = F @ np.array([-np.sin(a), 0, np.cos(a)])
        res.append((lift.sum(), (F @ U).sum(), ((np.cross(U, L) * g[:, None] * 2)[:, 2]).sum(), ((np.cross(U, L) * g[:, None] * 2)[:, 2] * mid[:, 0]).sum()))
    (L1, D1, _, _), (_, _, Z0, X0), (_, _, Z1, X1) = res
    return {"L": L1, "Di": D1, "La": (Z1 - Z0) / np.sin(0.02), "np": (X1 - X0) / (Z1 - Z0)}


if __name__ == "__main__":
    here, only = os.path.dirname(os.path.abspath(__file__)), set(filter(None, (sys.argv[1] if len(sys.argv) > 1 else "").split(",")))
    with tempfile.TemporaryDirectory() as t:
        fn = os.path.join(t, "m.json")
        subprocess.run(["node", os.path.join(here, "test_fuerza.mjs"), "--modelos", fn], check=True, capture_output=True)
        with open(fn, encoding="utf-8") as h:
            data = json.load(h)
    bad = 0
    print(f"{'(página − contraste)':22}{'pendiente':>10}{'p. neutro':>11}{'inducida':>10}")
    for k, o in data.items():
        if only and k not in only:
            continue
        r, f = solve(o["m"], core=True), o["flat"]
        d = [(f["La"] / r["La"] - 1) * 100, (f["np"] - r["np"]) / o["mac"] * 100, (f["Di"] / f["L"] ** 2) / (r["Di"] / r["L"] ** 2) * 100 - 100]
        ok = abs(d[0]) < 5 and abs(d[1]) < 2 and abs(d[2]) < 10
        bad += not ok
        print(f"{'OK ' if ok else 'MAL'} {k:18}{d[0]:+9.1f} %{d[1]:+7.1f} % c{d[2]:+8.1f} %", flush=True)
    print("todo bien" if not bad else f"{bad} mal")
    sys.exit(bad > 0)
