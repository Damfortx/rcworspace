"""El modelo de motor y hélice de tengo_calc.js (las constantes K): se ajusta con ensayos.json + ensayos_fuera.json y se comprueba dejando fuera cada motor.
    python ajuste_motor.py      (necesita scipy)
ensayos.json: [de dónde sale, motor, talla, KV, peso g, voltios medidos, diámetro ″, paso ″, A, W, empuje g, rpm o null]. Las fuentes están en docs/avion/specs/compras_specs.md;
Hobbywing: tablas del SkyWalker 2312SL y 2820SL; Flash Hobby: D2830EVO y D3536EVO.
ensayos_fuera.json: [motor, hélice, KV, peso, V, diámetro, paso, A, W, empuje, rpm]: tablas de Scorpion, T-Motor, Hobbywing, EMAX y tres blogs, de 45 a 353 g y de 330 a 2700 KV.
Cada motor cuenta lo mismo, tenga cuatro ensayos o cien."""
import json
import os

import numpy as np
from scipy.optimize import least_squares

AQUI = os.path.dirname(os.path.abspath(__file__))
leer = lambda f: json.load(open(os.path.join(AQUI, f), encoding="utf-8"))
E = [r[1:2] + r[3:] for r in leer("ensayos.json") if "F1404" not in r[1]]                       # el de 3″ no se parece a los demás
E += [[r[0], *r[2:]] for r in leer("ensayos_fuera.json") if 4.5 <= r[5] <= 16 and r[6] <= 1.05 * r[5]]
NAMES = ("ln Cp", "exp. paso (Cp)", "exp. diámetro (Cp)", "ln Ct", "exp. paso (Ct)", "exp. diámetro (Ct)", "resistencia", "exp. peso", "corriente en vacío", "KV real / nominal", "exp. KV", "paso largo (Cp)", "paso largo (Ct)")
P0 = [np.log(.04), .7, 0, np.log(.1), .3, 0, .08, 1, .7, 1, 1.5, .3, -.3]
LO, HI = [-5, 0, -1, -4, -.5, -1, .03, .2, .1, .95, .3, 0, -2], [-2, 2, 1, -1, 1.5, 1, .3, 1.6, 1.5, 1.1, 2.2, 3, 0]


def sim(p, kv, g, V, D, P):
    lcp, ex, gcp, lct, ect, gct, k, al, i0, kk, rk, lp, lt = p
    d, x = D * .0254, P / D / .55
    y = np.maximum(1, P / D / .7)
    Cp, Ct = np.exp(lcp) * x ** ex * (D / 10) ** gcp * y ** lp, np.exp(lct) * x ** ect * (D / 10) ** gct * y ** lt
    R, I0, KV = k * (1000 / kv) ** rk * (60 / g) ** al, i0 * (g / 60) * (kv / 1000), kv * kk
    Kt, a = 9.5493 / KV, Cp * 1.2 * d ** 5 / (2 * np.pi)
    A, B, C = a * R / Kt, 60 / KV, I0 * R - V
    n = (-B + np.sqrt(B * B - 4 * A * C)) / (2 * A)
    return I0 + a * n * n / Kt, Ct * 1.2 * n * n * d ** 4 / 9.81 * 1000, n * 60


def cols(d):
    X = np.array([[np.nan if v is None else v for v in r[1:10]] for r in d], float)
    n = {}
    for r in d:
        n[r[0]] = n.get(r[0], 0) + 1
    return X, np.array([n[r[0]] ** -.5 for r in d])


def res(p, X, w):
    i, t, n = sim(p, *X[:, :5].T)
    q = np.where(np.isfinite(X[:, 8]), np.log(n / X[:, 8]), 0)
    return np.concatenate([[.1 * p[2], .1 * p[5]], w * np.log(i / X[:, 5]), w * np.log(t / X[:, 7]), w * q])


def fit(d):
    return least_squares(res, P0, args=cols(d), bounds=(LO, HI), loss="soft_l1", f_scale=.1).x


def err(p, d):
    X, _ = cols(d)
    i, t, _ = sim(p, *X[:, :5].T)
    return list(zip(i / X[:, 5], t / X[:, 7]))


def di(n, X):
    X = np.array(X)
    e = abs(X - 1) * 100
    print(f"{n}: {len(X)} ensayos · " + " · ".join(f"{k}: mediana {np.median(e[:, j]):.0f} %, p90 {np.percentile(e[:, j], 90):.0f} %, de {X[:, j].min():.2f} a {X[:, j].max():.2f}" for j, k in enumerate(("corriente", "empuje"))) + f" · se queda corta más de ×1,3 en {np.sum(X[:, 0] * 1.3 < 1)}")


if __name__ == "__main__":
    p = fit(E)
    for k, v in zip(NAMES, p):
        print(f"  {k:22s} {v:.4f}")
    di("dentro del ajuste", err(p, E))
    fuera, por = [], {}
    for n in sorted({r[0] for r in E}):
        por[n] = err(fit([r for r in E if r[0] != n]), [r for r in E if r[0] == n])
        fuera += por[n]
    di("dejando fuera cada motor", fuera)
    for n, x in sorted(por.items(), key=lambda q: np.median([v[0] for v in q[1]])):
        x = np.array(x)
        print(f"   {n:30s} {len(x):3d}  corriente ×{np.median(x[:, 0]):.2f}  empuje ×{np.median(x[:, 1]):.2f}")
    X, _ = cols(E)
    e = np.array(err(p, E))
    for a, b in ((0, .4), (.4, .5), (.5, .6), (.6, .7), (.7, .85), (.85, 1.1)):
        k = (X[:, 4] / X[:, 3] >= a) & (X[:, 4] / X[:, 3] < b)
        print(f"   paso/diámetro {a}-{b}: {k.sum()} · corriente ×{np.median(e[k, 0]):.2f} · empuje ×{np.median(e[k, 1]):.2f}")
