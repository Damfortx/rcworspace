"""¿De verdad es buena la zona buena? El punto neutro de los 37 a tres tamaños, con una red de vórtices escrita aparte (no usa nada del taller más que la forma de las alas) y el cuerpo empujando hacia delante.
Con el CG en el borde de ATRÁS de la franja verde tiene que quedar margen (≥ 3 % de la cuerda media).     .venv/bin/python docs/avion/tests/equipo/test_margen.py   (15 s, sin servidor)"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
NC = 4


def paneles(S):
    A, B, C, N = [], [], [], []
    for s in S:
        L = np.array(s["L"], float)
        for i in range(len(L) - 1):
            for m in (1, -1):
                a, b = L[i].copy(), L[i + 1].copy()
                a[:, 1] *= m
                b[:, 1] *= m
                if m < 0:
                    a, b = b, a
                f = lambda P, u: P[0] + (P[1] - P[0]) * u
                n = np.cross(f(a, 1) - f(b, 0), f(b, 1) - f(a, 0))
                n = n / (np.linalg.norm(n) + 1e-12) * (1 if n[2] >= 0 else -1)
                for j in range(NC):
                    q, c = (j + .25) / NC, (j + .75) / NC
                    A.append(f(a, q)); B.append(f(b, q)); C.append((f(a, c) + f(b, c)) / 2); N.append(n)
    return map(np.array, (A, B, C, N))


def velocidad(C, A, B):
    def estela(P):
        r = C[:, None] - P[None]
        cr = np.cross(np.broadcast_to(np.array([1., 0, 0]), r.shape), r)
        return cr / ((cr ** 2).sum(-1) + 1)[..., None] * (1 + r[..., 0] / np.linalg.norm(r, axis=-1))[..., None]
    r1, r2, r0 = C[:, None] - A[None], C[:, None] - B[None], (B - A)[None]
    cr = np.cross(r1, r2)
    k = (r0 * r1).sum(-1) / np.linalg.norm(r1, axis=-1) - (r0 * r2).sum(-1) / np.linalg.norm(r2, axis=-1)
    return (cr / ((cr ** 2).sum(-1) + (r0 ** 2).sum(-1))[..., None] * k[..., None] + estela(B) - estela(A)) / (4 * np.pi)


def neutro(o):
    A, B, C, N = paneles(o["S"])
    G = np.linalg.solve((velocidad(C, A, B) * N[:, None]).sum(-1), -N[:, 2])
    dF, x = 2 * G * (B - A)[:, 1], (A + B)[:, 0] / 2
    L, X = dF.sum(), (dF * x).sum()
    if o["F"]:                                                   # el cuerpo (Munk): todo lo de delante del ala, la mitad bajo ella y un cuarto detrás
        F, W = np.array(o["F"]), np.array(o["S"][0]["L"])[0]
        X -= 1.8 * np.trapezoid(np.pi / 4 * F[:, 1] ** 2 * np.where(F[:, 0] < W[0][0], 1, np.where(F[:, 0] < W[1][0], .5, .25)), F[:, 0])
    return X / L, L


if __name__ == "__main__":
    rect = [[[0, 500 * i / 24, 0], [200, 500 * i / 24, 0]] for i in range(25)]
    n, cl = neutro({"S": [{"L": rect}], "F": []})
    assert 0.22 < n / 200 < 0.26 and 3.8 < cl / 2e5 < 4.4, "la red no da lo conocido de un ala rectangular"
    R = sorted(((neutro(o)[0] - o["max"]) / o["mac"] * 100, o["id"], o["z"]) for o in json.loads(subprocess.run(["node", os.path.join(HERE, "plantas.mjs"), ROOT], capture_output=True, text=True, check=True).stdout))
    print("menos margen, con el CG en el borde de atrás (% de la cuerda):", ", ".join(f"{i} {z} {m:.1f}" for m, i, z in R[:8]))
    bad = [r for r in R if r[0] < 3]
    print(len(R), "aviones,", len(bad), "fallos", bad)
    sys.exit(bool(bad))
