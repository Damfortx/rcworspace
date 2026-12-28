"""Dibuja las piezas del cuerpo y la cola (planas, a escala) y el cuerpo montado, visto de lado, desde arriba y de tres cuartos.
`.venv/bin/python docs/avion/tests/balsa/ver_cuerpo.py trainer def salida.png [in]`"""
import os, sys
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))]
import numpy as np
from PIL import Image, ImageDraw
import test_balsa_body as T

t, z, out = sys.argv[1:4]
m, d, b, SS, F, ctx, ma, _ = T.make(dict(T.design(t, z), balsa={"units": "in" if "in" in sys.argv else "mm"}))
COL = {"side": "#5577aa", "former": "#a5672a", "tray": "#b8860b", "deck": "#88aa55", "hatch": "#cc44aa", "htail": "#228899", "vtail": "#228899", "ctrl": "#e08020", "rib": "#c9b48a", "web": "#c9b48a"}
mine = [p for p in m.parts if p.group in ("side", "former", "deck", "tray", "hatch", "htail", "vtail") or p.id in ("elevator", "rudder")]
W = 1900
# --- planas, en estantes
K, x, y, row, put = 2.2 if SS["wing"].L < 520 else 1.6, 10, 10, 0, []
for p in sorted(mine, key=lambda p: -np.ptp(p.out[:, 1])):
    w, h = np.ptp(p.out, axis=0) * K
    if x + w > W - 10:
        x, y, row = 10, y + row + 26, 0
    put.append((p, x, y, h))
    x, row = x + max(w, 6 * len(p.id)) + 14, max(row, h)
H1 = int(y + row + 30)
V3 = 1500
im = Image.new("RGB", (W, H1 + V3), "white")
dr = ImageDraw.Draw(im)
for p, x, y, h in put:
    lo = p.out.min(0)
    f = lambda Q: [(x + (a - lo[0]) * K, y + 12 + h - (c - lo[1]) * K) for a, c in np.asarray(Q)]
    dr.text((x, y), f"{p.id} {p.mat}{p.size:g} x{p.qty}", fill="black")
    o = f(p.out)
    dr.line(o + o[:1], fill="red")
    for q in p.holes:
        o = f(q)
        dr.line(o + o[:1], fill="blue")
    for q, c in p.marks:
        o = f(q)
        dr.line(o + (o[:1] if c else []), fill="black")
# --- montado
def draw(pr, x0, y0, k, groups, both=True):
    for p in [*m.parts, *m.sticks]:
        g = p.group
        if g not in groups and not (g == "ctrl" and p.id in ("elevator", "rudder") and "htail" in groups):
            continue
        for s in p.sols:
            E = s.mesh()[2]
            if not len(E):
                continue
            for sg in ((1, -1) if both and s.both else (1,)):
                a, c = E[:, :3] * (1, sg, 1), E[:, 3:] * (1, sg, 1)
                A, C = pr(a), pr(c)
                for q, r in zip(A, C):
                    dr.line([(x0 + q[0] * k, y0 - q[1] * k), (x0 + r[0] * k, y0 - r[1] * k)], fill=COL.get(g, "#888888"))
bi = m.info["body"]
k = 1500 / F.Ln if F.Ln < 1500 else 1.0
G = ("side", "former", "deck", "tray", "hatch", "htail", "vtail", "longeron", "rib", "web")
zt = max(SS["vtail"].z0 + SS["vtail"].L, 0)
draw(lambda P: P[:, [0, 2]], 60, H1 + 20 + zt * k, k, G, False)
E = T.bm.elec(d, ctx["raw"])["batt"]
xb = ma["cg"]["battery_x"]
za = float(bi["trays"]["z"](xb)) + bi["t_ply"]
dr.rectangle([60 + (xb - E["len"] / 2) * k, H1 + 20 + zt * k - (za + E["h"]) * k, 60 + (xb + E["len"] / 2) * k, H1 + 20 + zt * k - za * k], outline="red", width=2)
y1 = H1 + 20 + zt * k + (F.H + 60) * k
draw(lambda P: P[:, [0, 1]], 60, y1 + F.W * k, k, ("side", "former", "tray", "htail", "longeron", "hatch"))
a, e = np.radians(35), np.radians(35)
pr = lambda q: np.c_[q[:, 0] * np.cos(a) + q[:, 1] * np.sin(a), (q[:, 1] * np.cos(a) - q[:, 0] * np.sin(a)) * np.sin(e) + q[:, 2] * np.cos(e)]
draw(pr, 60, min(y1 + (F.W + 60) * k + 150, H1 + V3 - 300), k * 1.0, ("side", "former", "tray", "htail", "vtail", "longeron"))
im.save(out)
print(out, im.size, len(mine))
