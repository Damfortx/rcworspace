import sys, numpy as np, json; from revisa import *
d, a, b = sys.argv[1:4]; J = json.load(open(d + "/plan.json"))
def lee(i): return M(np.fromfile(f"{d}/p_{i}.V", "<f4").reshape(-1, 3), np.fromfile(f"{d}/p_{i}.T", "<u4").reshape(-1, 3))
A, B = lee(a), lee(b); lo, hi = np.maximum(A.lo, B.lo), np.minimum(A.hi, B.hi); print("caja común", lo.round(1), hi.round(1)); g = np.stack(np.meshgrid(*[np.arange(l + .2, h, .5) for l, h in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3); q = g[A.dentro(g) & B.dentro(g)]; print(len(q) / 8, "mm³", q.min(0).round(1), q.max(0).round(1), np.median(q, 0))
for x0 in np.unique(np.floor(q[:, 0] / 4)): w = q[np.floor(q[:, 0] / 4) == x0]; print("x", x0 * 4, len(w), "y", np.abs(w[:, 1]).min().round(1), np.abs(w[:, 1]).max().round(1), "z", w[:, 2].min().round(1), w[:, 2].max().round(1))
print({k: J[k] for k in ("cuts", "hatch", "batt", "tray", "tubes", "joints")}); print(B.lo, B.hi)
