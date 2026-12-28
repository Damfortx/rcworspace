"""Hace docs/avion/tests/balsa/muestra.json: una respuesta COMPLETA de POST /api/plane/balsa (balsa_spec.md §4.3) para trabajar mientras no
están las piezas de verdad. Entrenador de 1 m. `.venv/bin/python docs/avion/tests/balsa/hacer_muestra.py`

No es el avión final: las costillas, el alma, los refuerzos, las varillas y sus uniones siguen §3.1–§3.5; el cuerpo y la cola están simplificados
(sin techo, piso, bandejas ni mandos de alerón) y las planchas van en estantes, sin el acomodo de verdad. Pesos sólo de lo que trae.
Usa las mismas clases y la misma salida (balsa_geo, balsa.to_plans) que usarán los módulos: si el formato cambia, se vuelve a ejecutar.
"""
import json, math, os, sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
from mech3d import aircraft as ac, balsa, balsa_geo as geo, balsa_wing as bw, foam_v3 as v3, foamboard as fb  # noqa: E402

raw = json.load(open(os.path.join(HERE, "..", "designs", "trainer.json"), encoding="utf-8"))["designs"]["def"]
raw = dict(raw, build={"method": "balsa"}, balsa={})
sup, d, b, SS, F, z = balsa._check(raw)
ctx = dict(fb._ctx(), raw=raw, acro=False, size=z)
P, S, e = z["panel"], SS["wing"], z["e"]
hc, wc = z["cap"]
dz, PLY = z["dz"], geo.t_real(b, "ply", 3)
m = geo.Model(warns=ctx["warns"])
ip = bw.ip
smin = min(float(P.faces(s)[1][:, 1].min()) for s in np.linspace(0, P.Le, 30))
H0 = 8 - smin                                                    # plano de los pies: n = −H0
ail = ac._ctrl_params("wing", d, S, F, None, [])
Ya = (ail["sa"] / P.cos, ail["sb"] / P.cos)

# ------------------------------------------------------------------------------------------------ estaciones (cara de FUERA de cada costilla)
fix = [z["yc"] + PLY, z["reach"], P.Le]
st = [fix[0]]
for a, c in zip(fix[:-1], fix[1:]):
    n = math.ceil((c - a) / z["pitch"])
    st += [a + (c - a) * k / n for k in range(1, n + 1)]
RIBS = [("rib_%d" % (i + 1), s) for i, s in enumerate(st)]
RV = st.index(z["reach"])


# ------------------------------------------------------------------------------------------------ costillas
def line(f, x0, x1, jumps, patches):
    """Borde de izquierda a derecha: f(x, lado) muestreado, con escalones en `jumps` y trozos cambiados por `patches` [(xa, xb, puntos)]."""
    xs = np.unique(np.r_[np.linspace(x0, x1, 70), jumps])
    out = []
    for x in xs:
        if any(xa - 1e-6 <= x <= xb + 1e-6 for xa, xb, _ in patches):
            continue
        out += [(x, f(x, -1)), (x, f(x, 1))] if any(abs(x - j) < 1e-9 for j in jumps) else [(x, f(x, 0))]
    for _, _, q in patches:
        out += list(q)
    k = {id(p): i for i, p in enumerate(out)}
    return sorted(out, key=lambda p: (round(p[0], 6), k[id(p)]))


rods_x = z["rod_x"]
dr = z["rod_d"]
lo = max(float(ip(P.faces(s)[3], x)) + s * P.tan for x in rods_x for s in (0, z["reach"])) + dr / 2 + 0.5
hi = min(float(ip(P.faces(s)[2], x)) + s * P.tan for x in rods_x for s in (0, z["reach"])) - dr / 2 - 0.5
n0 = (lo + hi) / 2                                               # la varilla, horizontal: n = n0 − s·tan γ
assert hi >= lo - 1e-6, (lo, hi)
web_mid = lambda s: float(ip(P.faces(s)[2], P.x_spar(s)) + ip(P.faces(s)[3], P.x_spar(s))) / 2       # fondo de las dos ranuras


def rib(pid, s, name, mat, size, root=False):
    t = geo.t_real(b, mat, size)
    sm = max(s - t / 2, 0.0)                                     # el corte se calcula en el medio del grosor
    U, L, Ui, Li = P.faces(sm)
    c, xl, xs = P.chord(sm), P.x_le(sm), float(P.x_spar(sm))
    le = max(5.0, 0.035 * c)
    xf, center = xl + le, s <= z["yc"] + PLY + 0.01
    if Ya[0] - 2 < s <= Ya[1] + 3:
        xe = xl + ail["hinge"] * c - 4
    else:
        g = np.linspace(xl + 0.5 * c, xl + 0.999 * c, 400)
        xe = float(g[np.where(ip(Ui, g) - ip(Li, g) >= 2.0)[0][-1]])
    w = geo.slot_w(b, mat, PLY, P.theta, size)
    wn = max(wc + 0.1, 0 if root else w)                         # con tapa de 3 mm, la ranura del alma (3,05 a 3,2) es más ancha que su muesca
    xb, xt = xs + wn / 2, xe - 20
    face = lambda O, I: (lambda x, k: float(ip(I if center or x < xb - 1e-9 or x > xt + 1e-9 or (abs(x - xt) < 1e-9 and k > 0) else O, x)))
    up, dn = face(U, Ui), face(L, Li)
    x0, xa = xf, xs - wn / 2
    nt, nb = float(ip(Ui, xs)) - hc, float(ip(Li, xs)) + hc
    T = [(xa, xb, [(xa, up(xa, 0)), (xa, nt), (xb, nt), (xb, up(xb, 0))])]
    B = [(xa, xb, [(xa, dn(xa, 0)), (xa, nb), (xb, nb), (xb, dn(xb, 0))])]
    p = geo.BPart(pid, name, "rib", mat, size, b, qty=2, mirror=True, name_mirror=name, grain="strict",
                  where=f"Ala, a {s * P.cos / 10:.1f} cm del centro." if not root else "En el centro del ala, pegada a la otra mitad.",
                  how="La línea marcada dice por dónde se cortan después los pies." if not root else "Se pega a tope contra el extremo del alma.")
    loc = lambda q: np.asarray(q, float) - (x0, 0)
    if not root:
        half = web_mid(sm)
        B = [(xa, xb, [(xa, dn(xa, 0)), (xa, nb), (xs - w / 2, nb), (xs - w / 2, half), (xs + w / 2, half), (xs + w / 2, nb), (xb, nb), (xb, dn(xb, 0))])]
        for f in (0.14, 0.58):
            xm = min(xl + f * c, xa - 8 - 6) if f < 0.3 else xl + f * c
            B.append((xm - 6, xm + 6, [(xm - 6, dn(xm - 6, 0)), (xm - 6, -H0), (xm + 6, -H0), (xm + 6, dn(xm + 6, 0))]))
    top, bot = line(up, xf, xe, [] if center else [xt], T), line(dn, xf, xe, [] if center else [xt], sorted(B))
    ring = bot + top[::-1]
    if root:                                                     # lengüeta que atraviesa la cuaderna F2
        hf = up(xf, 0) - dn(xf, 0)
        h, nm = max(4.0, min(10.0, hf - 1)), (up(xf, 0) + dn(xf, 0)) / 2
        ring += [(xf, nm + h / 2), (xf - le - 8, nm + h / 2), (xf - le - 8, nm - h / 2), (xf, nm - h / 2)]
        p.feat("tongue", "tab", loc([(xf, nm + h / 2), (xf - le - 8, nm + h / 2), (xf - le - 8, nm - h / 2), (xf, nm - h / 2)]), h, le + 8)
        p.tongue = (h, nm)
    p.out = geo.ccw(geo.clean(loc(ring)))
    if not root:
        p.feat("web", "slot", loc([(xs - w / 2, nb), (xs - w / 2, half), (xs + w / 2, half), (xs + w / 2, nb)]), w, half - nb)
        for (xq, _, q) in sorted(B)[:1] + sorted(B)[-1:]:
            y = min(q[0][1], q[-1][1])
            p.mark(loc([(xq, y), (xq + 12, y)]))
    p.feat("cap_top", "notch", loc([(xa, up(xa, 0)), (xa, nt), (xb, nt), (xb, up(xa, 0))]), wn, hc)
    p.feat("cap_bot", "notch", loc([(xa, dn(xa, 0)), (xa, nb), (xb, nb), (xb, dn(xa, 0))]), wn, hc)
    if s <= z["reach"] + 0.01:                                   # varillas
        for k, x in enumerate(rods_x):
            C = geo.oval(x - x0, n0 - (0 if root else sm) * P.tan, dr + 0.2, dr + 0.2 + (0 if root else t * P.tan))
            p.hole(C)
            p.feat(f"rod_{k + 1}", "hole", C, dr + 0.2)
    if not root and not center:                                  # paso del cable del servo
        xq = max(xb + 9, max(rods_x) + dr / 2 + 9) if s <= z["reach"] + 0.01 else xb + 9
        if ip(Ui, xq) - ip(Li, xq) >= 20 and s < Ya[1]:
            p.hole(geo.circle(xq - x0, float(ip(Ui, xq) + ip(Li, xq)) / 2, 5))
    M = geo.frame((x0, PLY, S.z0 + dz), (1, 0, 0), (0, 0, 1)) if root else P.rib_frame(s, x0, 0, dz)
    return p.put(M)


ribs = [rib("rib_0", 0.0, "Costilla del centro", "ply", 3, root=True)]
for i, (pid, s) in enumerate(RIBS):
    k = i <= RV
    ribs.append(rib(pid, s, f"Costilla {i + 1}", "ply" if k else "balsa", 3 if k else z["rib_size"]))
m.parts += ribs

# ------------------------------------------------------------------------------------------------ alma: plano (largo, n)
cs = math.cos(math.radians(P.theta))
xw = lambda s: float(P.x_spar(s))
wt = lambda s: float(ip(P.faces(s)[2], xw(s))) - hc
wb = lambda s: float(ip(P.faces(s)[3], xw(s))) + hc
web = geo.BPart("web", "Alma del larguero", "web", "ply", 3, b, qty=2, mirror=True, split="splice", grain="free",
                where="De pie, a lo largo de toda la semiala.", how="Las costillas entran desde arriba en sus ranuras.")
s_in = lambda n: (PLY + n * P.sin) / P.cos                       # cara de fuera de R0, en el extremo oblicuo
top, bot = [(s_in(wt(0)) / cs, wt(0))], [(s_in(wb(0)) / cs, wb(0))]
bays = list(zip([PLY] + st[:-1], st))
feet = [bays[min(range(len(bays)), key=lambda i: abs(sum(bays[i]) / 2 - f * P.Le))] for f in (0.15, 0.5, 0.85)]
cuts = []
for r, (pid, s) in zip(ribs[1:], RIBS):
    sm, w = s - r.tr / 2, geo.slot_w(b, "ply", r.tr, P.theta)
    a, c, hm = (sm - w / 2) / cs, (sm + w / 2) / cs, web_mid(sm)
    last = s == P.Le
    q = [(a, wt(sm)), (a, hm), (P.Le / cs if last else c, hm)] + ([] if last else [(c, wt(sm))])
    top += q
    f = web.feat("r" + pid[4:], "notch" if last else "slot", q if not last else q + [(P.Le / cs, wt(sm))], w, wt(sm) - hm)
    cuts.append((r, f))
for a, c in feet:
    mid = (a + c) / 2 / cs
    y = wb((a + c) / 2)
    bot += [(mid - 6, y), (mid - 6, -H0), (mid + 6, -H0), (mid + 6, y)]
    web.mark([(mid - 6, y), (mid + 6, y)])
bot += [(P.Le / cs, wb(P.Le))]
web.out = geo.ccw(geo.clean(bot + top[::-1]))
O = P.world(0, xw(0), 0) + (0, 0, dz)
u = P.world(P.Le, xw(P.Le), 0) + (0, 0, dz) - O
u /= np.linalg.norm(u)
v = P.world(0, xw(0), 1.0) + (0, 0, dz) - O
nw = np.cross(u, v)
web.put(geo.frame(O - nw * PLY / 2, u, v))
m.parts.append(web)
for r, f in cuts:
    m.joints.append(geo.joint(r, r.get("web"), web, f, "cross", "blanca", P.theta))
end0 = web.feat("root", "edge", [(s_in(wb(0)) / cs, wb(0)), (s_in(wt(0)) / cs, wt(0))])
xs0 = xw(0) - ribs[0].place[0][1][0, 3]
m.joints.append(geo.joint(ribs[0], ribs[0].feat("web", "face", [(xs0 - 1.5, wb(0)), (xs0 + 1.5, wb(0)), (xs0 + 1.5, wt(0)), (xs0 - 1.5, wt(0))]), web, end0, "face", "epoxi"))
m.joints.append({"id": "rib_0+rib_0", "kind": "face", "a": {"part": "rib_0", "feat": "back"}, "b": {"part": "rib_0", "feat": "back"}, "theta": 0.0, "glue": "epoxi"})
bk = ribs[0].feat("back", "face", ribs[0].out, mate="rib_0", joint="rib_0+rib_0")

# refuerzos del alma: por bahía, en las dos caras, de R0 a Rv
for i in range(RV + 1):
    a = 0.0 if i == 0 else st[i - 1] + 0.1
    c = st[i] - ribs[i + 1].tr - 0.1
    y0, y1 = wb((a + c) / 2) + 0.1, wt((a + c) / 2) - 0.1
    A = [(s_in(y0) / cs + 0.1, y0), (c / cs, y0), (c / cs, y1), (s_in(y1) / cs + 0.1, y1)] if i == 0 else geo.rect(a / cs, y0, c / cs, y1)
    k = geo.BPart(f"web_pack_{i + 1}", f"Refuerzo del alma {i + 1}", "web", z["pack_mat"], 3, b, geo.arr(A), qty=4, mirror=True, grain="free",
                  where="Pegado al alma, uno por cada cara.", how="Con epoxi: lleva la fuerza de la varilla al larguero.")
    f = k.feat("face", "face", k.out)
    m.joints.append(geo.joint(k, f, web, web.feat(f"pack_{i + 1}", "face", k.out), "face", "epoxi"))
    k.put(geo.frame(O + nw * PLY / 2, u, v)).put(geo.frame(O - nw * (PLY / 2 + k.tr), u, v))
    m.parts.append(k)

# ------------------------------------------------------------------------------------------------ chapa de delante (curva) y su desarrollo
A3, B3, W0 = [], [], []
G = np.linspace(0, 1, 14)
SK = np.linspace(PLY / P.cos, P.Le, 12)
for s in SK:
    U, L, Ui, Li = P.faces(s)
    x = P.x_le(s) + max(5.0, 0.035 * P.chord(s)) + (xw(s) + wc / 2 - P.x_le(s) - max(5.0, 0.035 * P.chord(s))) * G
    A3.append(P.world(s, x, ip(U, x)) + (0, 0, dz))
    B3.append(P.world(s, x, ip(Ui, x)) + (0, 0, dz))
    W0.append(geo.length(np.c_[x, (ip(U, x) + ip(Ui, x)) / 2]))
sk = geo.BPart("skin_d_top", "Chapa de arriba, delante", "skin", "balsa", z["e_size"], b, np.r_[np.c_[SK, np.zeros(len(SK))], np.c_[SK[::-1], W0[::-1]]], qty=2, mirror=True,
               split="butt", where="Desde el borde de ataque hasta el larguero, por arriba.", how="Humedece la cara de fuera para que se curve.")
sk.extra.append(geo.Shell(A3, B3))
m.parts.append(sk)
for r in ribs:
    sr = 1.5 if r.id == "rib_0" else dict(RIBS)[r.id] - r.tr / 2
    q = [(sr, 1.0), (sr, float(np.interp(sr, SK, W0)) - 1)]
    sk.ref(q)
    m.joints.append(geo.joint(r, r.feat("skin_d_top", "edge", [q for q in r.out if q[1] > 0][:2]), sk, sk.feat(r.id, "face", q), "face", "blanca"))

# ------------------------------------------------------------------------------------------------ listones y varillas
SL = np.array([PLY / P.cos, *st])
for nm, tt, y in (("cap_top", "Tapa de arriba del larguero", lambda s: wt(s) + hc / 2), ("cap_bot", "Tapa de abajo del larguero", lambda s: wb(s) - hc / 2)):
    q = geo.Stick(nm, tt, "pine", [P.world(s, xw(s), y(s)) + (0, 0, dz) for s in SL], sec=[hc, wc], qty=2, both=True, group="spar", where="En las muescas de las costillas.")
    m.sticks.append(q)
    for r in ribs:
        m.joints.append(geo.joint(r, r.get(nm), q, None, "notch", "blanca"))
fl = lambda s: P.x_le(s) + max(5.0, 0.035 * P.chord(s))
hs = max(float(ip(P.faces(0)[0], fl(0)) - ip(P.faces(0)[1], fl(0))), 0) + 1
buy = next(q for q in (6, 8, 10, 12, 15, 20) if q >= hs)
wl = next(q for q in (6, 8, 10, 12, 15) if q >= fl(0) - P.x_le(0) + 1)
m.sticks.append(geo.Stick("le", "Listón del borde de ataque", "balsa", [P.world(s, fl(s) - wl / 2, float(ip(P.faces(s)[0], fl(s)) + ip(P.faces(s)[1], fl(s))) / 2) + (0, 0, dz) for s in SL],
                          sec=[buy, wl], qty=2, both=True, group="le", where="Delante de las costillas. Se lija redondo."))
for k, x in enumerate(rods_x):
    Z = S.z0 + dz + n0 * P.cos
    q = geo.Stick(f"rod_{k + 1}", f"Varilla de unión {k + 1}", "carbon", [(x, -z["reach"] * P.cos, Z), (x, z["reach"] * P.cos, Z)], d=dr, group="rod",
                  where="Une las dos semialas, una a cada lado del alma.")
    m.sticks.append(q)
    for r in ribs[:RV + 2]:
        m.joints.append(geo.joint(r, r.get(f"rod_{k + 1}"), q, None, "rod", "epoxi"))

# ------------------------------------------------------------------------------------------------ cuerpo: laterales y cuadernas
h, vt = SS["htail"], SS["vtail"]
hinge = float(h.xle(0.5) + d["htail"]["elevator"]["hinge"] * h.chord(0.5))
ts, X0, X1 = geo.t_real(b, "balsa", 3), 0.0, min(hinge, float(vt.xle(0) + d["vtail"]["rudder"]["hinge"] * vt.chord(0))) - 3
half = lambda X: max(float(F.ab(X)[0]), ts + 1.5)
ztop, zbot = lambda X: float(F.zc(X) + F.ab(X)[1]), lambda X: float(F.zc(X) - F.ab(X)[1])
XS = np.unique(np.r_[np.linspace(X0, X1, 90), F.nose, F.xte])
bend = v3.Bent(XS, np.array([half(x) - ts for x in XS]), "side")                    # w = 0 cara de dentro, w = ts cara de fuera
uu = lambda X: float(bend.u(X))
xl, xr = S.x0 - 0.3, S.x0 + S.cr + 0.3
low = lambda X: float(np.interp(X, P.faces(z["yc"])[1][:, 0], P.faces(z["yc"])[1][:, 1])) * P.cos + S.z0 + dz + z["yc"] * P.sin - 0.3
seat = [(X, min(low(X), ztop(X))) for X in np.linspace(xl, xr, 40)]
xh = float(h.xle(0)) - 0.3                                       # detrás, rebaje plano para el estabilizador
edge = [(uu(X), ztop(X)) for X in XS if X < xl] + [(uu(xl), ztop(xl))] + [(uu(X), q) for X, q in seat] + [(uu(xr), ztop(xr))]
edge += [(uu(X), ztop(X)) for X in XS if xr < X < xh] + [(uu(xh), ztop(xh)), (uu(xh), min(h.z0, ztop(xh))), (uu(X1), min(h.z0, ztop(xh)))]
side = geo.BPart("side", "Lateral", "side", "balsa", 3, b, [(uu(X), zbot(X)) for X in XS] + edge[::-1], qty=2, mirror=True, split="zig",
                 where="A cada lado del cuerpo.", how="El hueco de arriba es el asiento del ala.")
side.bend(bend)
m.parts.append(side)


def former(pid, name, xa, mat, where, hole=None, tongue=None):
    """Cuaderna de xa a xa + 3, con dos lengüetas por lado que atraviesan los laterales a ras."""
    t = geo.t_real(b, mat, 3)
    xm = xa + t / 2
    z0, z1 = zbot(xm) + 0.5, min(ztop(xm), low(xm) if xl < xm < xr else 1e9) - 0.5
    yi = half(xm) - ts
    zs = [z0 + 0.27 * (z1 - z0), z0 + 0.73 * (z1 - z0)]
    L = [(yi, z0)] + [q for c in zs for q in ((yi, c - 6), (yi + ts, c - 6), (yi + ts, c + 6), (yi, c + 6))] + [(yi, z1)]
    p = geo.BPart(pid, name, "former", mat, 3, b, L + [(-y, q) for y, q in L[::-1]], grain="free", where=where, how="Mete primero las lengüetas, sin pegamento.")
    for i, c in enumerate(zs):
        w = geo.slot_w(b, "balsa", t, math.degrees(math.atan((half(xm + 2) - half(xm - 2)) / 4)))      # el lateral va inclinado
        H = geo.rect(uu(xm) - w / 2, c - 6.1, uu(xm) + w / 2, c + 6.1)
        side.hole(H)
        fs = side.feat(f"{pid}_{i + 1}", "slot", H, w, ts)
        ft = p.feat(f"tab_{i + 1}", "tab", geo.rect(yi, c - 6, yi + ts, c + 6), 12.0, ts)
        m.joints.append(geo.joint(p, ft, side, fs, "tab", "epoxi" if mat == "birch" else "blanca"))
    for q in hole or []:
        p.hole(q)
    p.put(geo.frame((xa, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
    m.parts.append(p)
    return p


zc = (ztop(0) + zbot(0)) / 2
former("former_1", "Cortafuegos", X0 + 3, "birch", "Delante del todo: aquí va el motor.", [geo.circle(0, zc, d["fuselage"]["firewall"]["shaft"] / 2)]
       + [geo.circle(sx * 8, zc + sy * 9.5, 1.6) for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1))])
th, tn = ribs[0].tongue
xa = S.x0 - 1 - PLY
zt = S.z0 + dz + tn
H = geo.rect(-3.15, zt - th / 2 - 0.2, 3.15, zt + th / 2 + 0.2)
f2 = former("former_2", "Cuaderna 2", xa, "ply", "Justo delante del ala.", [H, geo.rect(-half(xa) + ts + 9, zbot(xa) + 9, half(xa) - ts - 9, zt - th / 2 - 9)])
m.joints.append(geo.joint(ribs[0], ribs[0].get("tongue"), f2, f2.feat("tongue", "slot", H, 6.3, PLY), "tab", "blanca"))
former("former_3", "Cuaderna 3", xr + 2, "ply", "Justo detrás del ala.", [geo.rect(-half(xr) + ts + 9, zbot(xr) + 9, half(xr) - ts - 9, ztop(xr) - 9)])

# ------------------------------------------------------------------------------------------------ cola: tablas planas
zh = h.z0
geo_h = lambda t: (float(h.xle(t)), float(h.xle(t) + h.chord(t)))
fr = [(t * h.L, geo_h(t)[0]) for t in (0, 1)]
stab = geo.BPart("htail", "Estabilizador", "htail", "balsa", 3, b, [(-fr[1][0], hinge), (-fr[1][0], fr[1][1]), (0, fr[0][1]), (fr[1][0], fr[1][1]), (fr[1][0], hinge)], split="butt",
                 where="Detrás, tumbado y a escuadra con el ala.")
stab.out = geo.ccw(stab.out * (1, -1))                            # u = Y, v = −X: la veta va de punta a punta
stab.put(geo.frame((0, 0, zh), (0, 1, 0), (-1, 0, 0)), both=False)
elev = geo.BPart("elevator", "Elevador", "ctrl", "balsa", 3, b, geo.arr([(4, -hinge - 1), (h.L, -hinge - 1), (h.L, -geo_h(1)[1]), (24, -geo_h(24 / h.L)[1])]), qty=2, mirror=True,
                 where="Detrás del estabilizador.", how="Va con cinta de tela, para que se mueva.")
elev.put(geo.frame((0, 0, zh), (0, 1, 0), (-1, 0, 0)))
hv = float(vt.xle(0) + d["vtail"]["rudder"]["hinge"] * vt.chord(0)), float(vt.xle(1) + d["vtail"]["rudder"]["hinge"] * vt.chord(1))
zv = zh + stab.tr
Lv = vt.z0 + vt.L - zv
fin = geo.BPart("vtail", "Deriva", "vtail", "balsa", 3, b, [(0, -hv[0]), (0, -float(vt.xle(0))), (Lv, -float(vt.xle(1))), (Lv, -hv[1])], split="butt", where="De pie sobre el estabilizador, a 90°.")
fin.put(geo.frame((0, 1.5, zv), (0, 0, 1), (-1, 0, 0)), both=False)
q = 8 / Lv
rud = geo.BPart("rudder", "Timón", "ctrl", "balsa", 3, b, [(8, -(hv[0] + (hv[1] - hv[0]) * q) - 1), (Lv, -hv[1] - 1), (Lv, -float(vt.xle(1) + vt.chord(1))),
                                                          (8, -float(vt.xle(q) + vt.chord(q)))], where="Detrás de la deriva.", how="Va con cinta de tela, para que se mueva.")
rud.put(geo.frame((0, 1.5, zv), (0, 0, 1), (-1, 0, 0)), both=False)
m.parts += [stab, elev, fin, rud]
Hx = lambda y0, y1, x: [(y0, -x), (y1, -x)]
m.joints.append(geo.joint(elev, elev.feat("hinge", "edge", Hx(4, h.L, hinge + 1)), stab, stab.feat("hinge", "edge", Hx(4, h.L, hinge)), "edge", "bisagra"))
m.joints.append(geo.joint(rud, rud.feat("hinge", "edge", rud.out[[0, 1]] if rud.out[1][0] > rud.out[0][0] else rud.out[[1, 0]]), fin,
                          fin.feat("hinge", "edge", [(0, -hv[0]), (Lv, -hv[1])]), "edge", "bisagra"))
m.joints.append(geo.joint(fin, fin.feat("base", "edge", [(0, -hv[0]), (0, -float(vt.xle(0)))]), stab, stab.feat("fin", "face", geo.rect(-1.5, -hinge, 1.5, -float(vt.xle(0)))), "edge", "blanca"))
m.joints.append(geo.joint(stab, stab.feat("seat", "face", geo.rect(-half(X1), -X1, half(X1), -geo_h(0)[0])), side, side.feat("tail", "edge", [(uu(X1 - 40), ztop(X1 - 40)), (uu(X1), ztop(X1))]), "face", "blanca"))


# ------------------------------------------------------------------------------------------------ partir lo que no cabe
def cut(p, lines):
    rest, out = (p.out, p.holes, p.marks), []
    for ln in lines:
        a, c = geo.split_poly(rest[0], ln)
        a, c = (a, c) if a[:, 0].mean() < c[:, 0].mean() else (c, a)
        own = lambda Q, A: bool(geo.inside([np.mean(geo.arr(Q), 0)], A)[0])
        out.append((a, [q for q in rest[1] if own(q, a)], [q for q in rest[2] if own(q[0], a)]))
        rest = (c, [q for q in rest[1] if own(q, c)], [q for q in rest[2] if own(q[0], c)])
    p.pieces = [("abcdef"[i], *q) for i, q in enumerate(out + [rest])]


mids = [(a + c - 2) / 2 / cs for a, c in bays[RV + 2:] if (a, c) not in feet]     # y nunca por un pie
Lw = P.Le / cs
xc = min(mids, key=lambda q: abs(q - Lw / 2))                    # a media bahía, fuera del alcance de la varilla y de las dos primeras
cut(web, [[(xc, -99), (xc, 99)]])
sp = geo.BPart("web_splice", "Tapajuntas del alma", "web", "ply", 3, b, geo.rect(xc - 17, wb(xc * cs) + 0.1, xc + 17, wt(xc * cs) - 0.1), qty=4, mirror=True, grain="free",
               where="Sobre el corte del alma, uno por cada cara.")
sp.put(geo.frame(O + nw * PLY / 2, u, v)).put(geo.frame(O - nw * (PLY / 2 + sp.tr), u, v))
m.joints.append(geo.joint(sp, sp.feat("face", "face", sp.out), web, web.feat("splice", "face", sp.out), "face", "epoxi"))
xk = P.Le / 2
cut(sk, [[(xk - 40, -5), (xk + 45, 80)]])


def zig(u0):
    y = np.arange(-60, 160, 12.0)
    return np.c_[u0 + np.where(np.arange(len(y)) % 2, 6.0, -6.0), y]


Us = [uu(xl) - 36, uu(xr) + 72]                                  # nunca bajo el ala ni cerca de una cuaderna
cut(side, [zig(q) for q in Us])
for i, q in enumerate(Us):
    X = float(np.interp(q, bend.s, bend.X))
    k = geo.BPart(f"side_splice_{i + 1}", f"Tapajuntas del lateral {i + 1}", "side", "balsa", 3, b, geo.rect(q - 15, zbot(X) + 3, q + 15, ztop(X) - 3), qty=2, mirror=True,
                  where="Por dentro del lateral, sobre la unión de los trozos.")
    k.extra.append(v3.Sol([k.out], bend, -k.tr, 0.0))
    m.joints.append(geo.joint(k, k.feat("face", "face", k.out), side, side.feat(f"splice_{i + 1}", "face", k.out), "face", "blanca"))
    m.parts.append(k)
cut(stab, [[(-30, -hinge - 40), (120, -hinge + 110)]])
ym = (fin.out[:, 1].min() + fin.out[:, 1].max()) / 2
cut(fin, [[(-20, ym), (Lv + 20, ym)]])                           # más ancha que la tabla: se parte a lo largo de la veta y se pega de canto
m.parts.insert(m.parts.index(web) + 1, sp)
for i, p in enumerate(m.parts, start=1):
    p.num = i


# ------------------------------------------------------------------------------------------------ planchas: estantes sencillos (el acomodo bueno es de balsa_sheets)
def label_at(P, holes, need):
    lo, hi = P.min(0), P.max(0)
    g = np.stack(np.meshgrid(np.linspace(lo[0], hi[0], 90), np.linspace(lo[1], hi[1], 40)), -1).reshape(-1, 2)
    g = g[geo.inside(g, P)]
    dd = np.min([ac._seg_dist(g, q, np.roll(q, -1, 0)) for q in [P, *holes]], 0)
    c = (lo + hi) / 2
    return g[int(np.argmax(np.round(dd, 1) - 1e-3 * np.hypot(*(g - c).T)))] if len(g) and dd.max() > need else None


def tramo(mat):
    W, H = b["table"] if mat == "balsa" else b["ply"]
    nx = math.ceil(W / b["bed"][0])
    ny = 1 if mat == "balsa" else math.ceil(H / b["bed"][1])
    return W / nx, H / ny, nx * ny


groups = {}
for p in m.parts:
    n = p.qty // 2 if p.mirror else p.qty
    for left in ((False, True) if p.mirror else (False,)):
        for c in range(1, n + 1):
            for pc in [q[0] for q in p.pieces] or [""]:
                groups.setdefault((("balsa", "ply", "birch").index(p.mat), p.t), []).append((p, pc, c, left))
sheets = []
for (im, t), its in sorted(groups.items()):
    mat = ("balsa", "ply", "birch")[im]
    W, Hh, per = tramo(mat)
    gap = geo.RULES["sheet_gap"] if mat == "balsa" else geo.RULES["sheet_gap_ply"]
    box = lambda it: np.ptp(next((q[1] for q in it[0].pieces if q[0] == it[1]), it[0].out), axis=0)
    cur, first, x, y, row = None, len(sheets), 3.0, 3.0, 0.0
    for it in sorted(its, key=lambda it: (-round(box(it)[1], 1), -round(box(it)[0], 1), it[0].num)):
        w, h_ = box(it)
        assert w <= W - 6 and h_ <= Hh - 6, (it[0].id, it[1], w, h_, W, Hh)
        if x + w > W - 3:
            x, y, row = 3.0, y + row + gap, 0.0
        if cur is None or y + h_ > Hh - 3:
            cur, x, y, row = {"index": 0, "w": round(W, 1), "h": round(Hh, 1), "mat": mat, "t": t, "grain": "x", "per": per, "label": "", "parts": []}, 3.0, 3.0, 0.0
            sheets.append(cur)
        p, pc, c, left = it
        out, holes = next((q[1:3] for q in p.pieces if q[0] == pc), (p.out, p.holes))
        size = 4.0 if min(w, h_) > 14 else 3.0
        cur["parts"].append(geo.sheet_part(p, x, y, 180 if left and w > 60 else 0, pc, c, left, label_at(out, holes, size / 2 + 1), size))
        x, row = x + w + gap, max(row, h_)
    n = len(sheets) - first
    for k, s in enumerate(sheets[first:]):
        s["label"] = f"{geo.MATS[mat]['name']} {geo.num(t)} mm · {'tramo' if mat == 'balsa' else 'trozo'} {k + 1} de {n}"
for i, s in enumerate(sheets, start=1):
    s["index"] = i
    for q in s["parts"]:
        m.part(q["id"]).sheets.append(i)

# ------------------------------------------------------------------------------------------------ pesos (sólo de lo que hay) y salida
grp = {"Ala": ("rib", "web", "skin"), "Cuerpo": ("side", "former"), "Cola": ("htail", "vtail")}
items = []
for nm, gs in grp.items():
    ps = [p for p in m.parts if p.group in gs or nm == "Cola" and p.id in ("elevator", "rudder")]
    g = sum(p.mass() * p.qty for p in ps) + (sum(s.mass() * s.qty for s in m.sticks) if nm == "Ala" else 0)
    items.append({"name": nm, "g": round(g, 1), "x": round(float(sum(p.mass() * p.qty * p.sols[0].mesh()[0][:, 0].mean() for p in ps) / sum(p.mass() * p.qty for p in ps)), 1)})
items += [{"name": "Lámina", "g": 52.0, "x": 380.0}, {"name": "Pegamento", "g": 12.0, "x": 330.0}, {"name": "Herrajes", "g": 12.0, "x": 300.0}]
sf = ac.flight_stats(d)
cg = {"x": sf["cg_x"], "from_le": round(sf["cg_x"] - S.x0, 1), "battery_x": 253.0, "battery_from_firewall": 253.0, "nose_cut": 0.0, "lead_g": 0.0, "lead_at": ""}
ctx["warn"]("info", "Muestra de ejemplo: faltan piezas (techo, piso, bandejas y alerones) y los pesos no son los finales.")
ctx["warn"]("info", "Sin tren: aterriza en hierba.")
ctx["buy"] += [{"kind": "glue", "mat": None, "t": None, "size": None, "qty": 1, "text": "Cola blanca para madera"},
               {"kind": "glue", "mat": None, "t": None, "size": None, "qty": 1, "text": "Epoxi de 30 minutos"},
               {"kind": "cover", "mat": None, "t": None, "size": None, "qty": 1, "text": "Lámina para forrar, unos 90 dm²"},
               {"kind": "hardware", "mat": None, "t": None, "size": None, "qty": 2, "text": "2 tornillos de nailon M4 con tuerca de garra"}]
pl = balsa.to_plans(d, b, sup, m, sheets, {"mass_items": items, "mass_total_g": round(sum(q["g"] for q in items), 1), "cg": cg}, ctx)
pl["hash"] = "muestra"
MODEL = m

if __name__ == "__main__":
    out = os.path.join(HERE, "muestra.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(pl, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{out}: {os.path.getsize(out) / 1e6:.2f} MB · {len(pl['parts'])} piezas · {len(pl['joints'])} uniones · {len(sheets)} planchas · {len(pl['model3d'])} mallas · {pl['summary']['mass_total_g']} g")
