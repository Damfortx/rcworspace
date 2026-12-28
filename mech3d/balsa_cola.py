"""BALSA: las colas que no son la de siempre (docs/avion/specs/balsa_todos.md §1.2, colas). Encargo C.

Todas son lo mismo con otra forma: CHAPAS de balsa con sus mandos, unidas por ESCUADRAS de abedul puestas de través (en el plano YZ), con lengüetas que entran a
escuadra en ranuras de las chapas. Lo que va sobre el cuerpo se apoya en un ZÓCALO de contrachapado pegado al rebaje plano de los laterales, donde hoy va el estabilizador.
    pie     deriva de pie sobre el zócalo: sola («deriva»), con el estabilizador arriba («t») o a media altura («cruz»)
    uve     dos chapas en V sobre escuadras en forma de alas de mariposa
    doble   estabilizador sobre el cuerpo y dos derivas encima, de pie o inclinadas, o cruzando sus puntas (cola en H)
    vigas   lo mismo sobre dos tubos, con abrazaderas; y la V invertida entre los dos tubos
    ala     derivas pegadas a la cara de una costilla del ala
Las medidas de resistencia están en `check` de cada familia (z["use"]); los límites, en balsa_calc. Beta: nadie ha cortado ninguna.
Los mandos no llevan sus varillas aquí: cada cola apunta en info["mandos"] dónde van el servo y el cuerno, y balsa_mandos.py pone el resto.
"""
import math
from types import SimpleNamespace

import numpy as np

from mech3d import balsa_calc as bc, balsa_geo as geo, balsa_servos as bs, balsa_tail as bt

R = geo.RULES
ROD = 4.0                                                       # varilla de carbono embutida en una chapa de 5
TRI = 10.0                                                      # listón triangular de balsa del pie de las derivas
EDGE = 3.0                                                      # madera entre una ranura y el borde
GAP, END, LIFT, MIN_CH = bt.GAP, bt.END, bt.LIFT, bt.MIN_CH
SWING = math.radians(25)                                        # giro de los mandos a cada lado
BIG = 1e4


# ------------------------------------------------------------------------------------------------------------ cuentas
def gs(acro):
    return float(acro) if acro and acro is not True else R["load_n_acro"] if acro else R["load_n"]


def load(kit, acro):
    """Carga de cola a rotura (N): un cuarto de la del ala."""
    return bc.tail_load(kit.d["mass"]["target_g"] / 1000, gs(acro))


def sheet(M, c, t, rods=0):
    """Parte de lo que aguanta una chapa de c × t con `rods` varillas embutidas: el momento se reparte según lo rígido que es cada uno."""
    if not rods:
        return bc.rect_bend(M, c, t, "balsa")
    w = c - rods * (ROD + 0.4)
    a, r = bc.LIM["balsa"]["E"] * bc.I_rect(max(w, 1.0), t), bc.LIM["carbon"]["E"] * bc.I_round(ROD) * rods
    return max(bc.rect_bend(M * a / (a + r), max(w, 1.0), t, "balsa"), bc.round_bend(M * r / (a + r), ROD, mat="carbon", n=rods))


def thick(b, n0, Q, code="cola", sizes=(3, 4, 5), most=3):
    """{size, rods: [n…], use, bad}: el grueso más fino, desde n0, en el que aguantan todas las secciones Q = {nombre: (momento, cuerda)}; con 5, varillas."""
    for n in [q for q in sizes if q >= n0]:
        use = {k: sheet(M, c, geo.t_nom(b, n)) for k, (M, c) in Q.items()}
        if max(use.values()) <= 1:
            return {"size": n, "rods": [0] * len(Q), "use": use, "bad": None}
    rods, t = [], geo.t_nom(b, sizes[-1])
    for k, (M, c) in Q.items():
        r = next((r for r in range(most + 1) if sheet(M, c, t, r) <= 1), most)
        rods.append(r)
        use[k] = sheet(M, c, t, r)
    w = max(use, key=use.get)
    return {"size": sizes[-1], "rods": rods, "use": use, "bad": (code, round(use[w], 2)) if use[w] > 1 else None}


def embed(b, p, n, spot, reach, avoid, sticks, J, half=False, u0=0.0):
    """Mete n varillas de carbono de 4 en la chapa p, a lo largo de la veta: una ranura pasante cerrada cada una, lejos de los agujeros que ya hay.
    spot = (centro en u, v más alta, v más baja); reach = cuánto llegan a cada lado (half: sólo hacia arriba, desde el borde de abajo)."""
    if not n:
        return
    _, v1, v0 = spot
    reach = min(reach, 90.0 if not half else 150.0)              # más allá la chapa sola aguanta (el momento ya es menos de la mitad), y así cabe en una cama pequeña
    a, e = (u0 + 5.0, u0 + reach) if half else (-reach, reach)
    g = np.arange(v0, v1, 0.5)
    ok = np.ones(len(g), bool)
    H = [geo.arr(h) for h in [*p.holes, *avoid]]
    for h in H:
        ok &= (g < h[:, 1].min() - ROD / 2 - 2.2) | (g > h[:, 1].max() + ROD / 2 + 2.2)
    ring = np.vstack([p.out, p.out[:1]])
    for i, v in enumerate(g):                                    # entera dentro de la chapa
        Q = np.array([(u, v + s) for u in np.linspace(a - 3, e + 3, 25) for s in (-ROD / 2 - 2, ROD / 2 + 2)])
        ok[i] &= bool(geo.inside(Q, ring[:-1]).all()) if not half else bool(geo.inside(Q[4:], ring[:-1]).all())
    got = []
    for f in np.linspace(0.25, 0.75, n) if n > 1 else [0.45]:
        k = [i for i in range(len(g)) if ok[i] and all(abs(g[i] - q) > ROD + 5 for q in got)]
        if not k:
            break
        got.append(float(g[min(k, key=lambda i: abs(g[i] - (v1 + (v0 - v1) * f)))]))
    M = p.place[0][1]
    for i, v in enumerate(got, start=1):
        w = ROD + 0.2
        Q = geo.rect(a, v - w / 2, e, v + w / 2)
        p.hole(Q)
        s = geo.Stick(f"{p.id}_rod_{i}", f"Varilla de {p.name[:1].lower() + p.name[1:]}", "carbon", geo.at(M, [(a, v, p.tr / 2), (e, v, p.tr / 2)]), d=ROD, qty=2 if p.mirror else 1, both=p.mirror, group="rod",
                      where="Pegada con epoxi en su ranura, a ras de la chapa.")
        s.stage, s.peso = p.stage or bt_stage(p), "Cola"
        sticks.append(s)
        J.append(geo.joint(p, p.feat(f"rod_{i}", "slot", Q, w, p.tr), s, None, "rod", "epoxi"))


def bt_stage(p):
    return {"htail": "stab", "vtail": "fin"}.get(p.id, "fin")


# ------------------------------------------------------------------------------------------------------------ plantas
class Hor:
    """Planta de una chapa que se tumba (estabilizador, media V, alita): u = a lo largo desde el centro, x = hacia la cola. Bisagra recta a escuadra."""

    def __init__(self, S, hinge, L=None):
        self.S, self.L, self.cap = S, float(L or S.L), 1.0
        self.hinge = hinge
        self.ys = sorted({0.0, *(n[0] for n in S.nodes if n[0] < self.L), self.L})
        self.xh = float(S.xle(0.5) + (hinge or 1.0) * S.chord(0.5))
        self.ye = self.L
        if hinge:
            g = np.linspace(20, self.L, 400)
            ok = np.array([self.te(y) - self.xh - GAP >= MIN_CH and self.xh - self.le(y) >= 8 for y in g])
            self.ye = float(g[-1] if ok.all() else g[max(int(np.argmin(ok)) - 1, 0)])

    def le(self, u):
        return float(self.S.xle(min(abs(u) / self.S.L, self.cap)))

    def te(self, u):
        t = min(abs(u) / self.S.L, self.cap)
        return float(self.S.xle(t) + self.S.chord(t))

    def fixed(self, u0=0.0, ye=None, tip=()):
        """Contorno (u, x) de la parte fija, de u0 a la punta: borde de delante hacia fuera y vuelta por la bisagra. tip = puntos que sustituyen el canto de la punta."""
        ye, L, ys = self.ye if ye is None else ye, self.L, self.ys
        P = [(u0, self.le(u0))] + [(y, self.le(y)) for y in ys if y > u0 + 0.5]
        if not self.hinge:
            return P + list(tip) + [(y, self.te(y)) for y in ys[::-1] if y > u0 + 0.5] + [(u0, self.te(u0))]
        if L - ye - END >= 6 and not len(tip):
            P += [(L, self.te(L))] + [(y, self.te(y)) for y in ys[::-1] if ye + END + 0.5 < y < L] + [(ye + END, self.te(ye + END)), (ye + END, self.xh)]
        else:
            P += list(tip) + [(L, self.xh)]
        return P + [(u0, self.xh)]


class Ver:
    """Planta de una deriva: z hacia arriba (o a lo largo de la chapa si va inclinada) y x hacia la cola."""

    def __init__(self, S, hinge):
        self.S, self.fr, self.dx = S, hinge, 0.0                 # dx: lo que se corre hacia la cola respecto al dibujo
        self.z0, self.z1 = float(S.z0), float(S.z0 + S.L)

    def _t(self, z):
        return min(max((z - self.z0) / self.S.L, 0.0), 1.0)

    def le(self, z):
        return float(self.S.xle(self._t(z))) + self.dx

    def te(self, z):
        return float(self.S.xle(self._t(z)) + self.S.chord(self._t(z))) + self.dx

    def hx(self, z):
        t = self._t(z)
        return float(self.S.xle(t) + (self.fr or 1.0) * self.S.chord(t)) + self.dx


def hinge_of(d, k, c):
    q = d[k][c]
    return q["hinge"] if q["on"] else None


# ------------------------------------------------------------------------------------------------------------ piezas
UV = lambda P: np.array([(u, -x) for u, x in P], float)         # (a lo largo, x hacia la cola) → dibujo de una chapa: veta en u, y = −X


def lap(M, P):
    return geo.at(M, np.asarray(P, float))


def plate(pid, name, group, size, b, P, M, both=False, mat="balsa", stage=None, **k):
    p = geo.BPart(pid, name, group, mat, size, b, geo.ccw(geo.tidy(UV(P))), qty=2 if both else 1, mirror=both, split="butt" if mat == "balsa" else "no", **k)
    p.put(M, both=both)
    p.stage, p.peso, p.b_ = stage, "Cola", b
    return p


def lines(d, SS, b):
    """Lo que balsa_body.Body espera de `balsa_tail.Lines`, para una cola de otra forma."""
    typ, tp = (d.get("tail") or {}).get("type", "conventional"), geo.t_real(b, "ply", 3)
    o = dict(t=tp, size=3, fe=None, fr=None)
    if typ == "v" and "htail" in SS:
        H = Hor(SS["htail"], hinge_of(d, "htail", "elevator"))
        h0 = uve_dims(d, SS)["h0"]
        return SimpleNamespace(x_h=H.le(0) - AHEAD, xh=H.xh if H.hinge else H.te(0), v_hinge=lambda z: BIG, h=SimpleNamespace(z0=SS["htail"].z0 - h0 - tp), **o)
    if typ in ("h", "twin") and "htail" in SS:
        H = Hor(SS["htail"], hinge_of(d, "htail", "elevator"))
        return SimpleNamespace(x_h=H.le(0), xh=H.xh, v_hinge=lambda z: BIG, h=SimpleNamespace(z0=SS["htail"].z0), **dict(o, t=geo.t_real(b, "balsa", 3)))
    if "vtail" in SS and not SS["vtail"].twin:
        V = Ver(SS["vtail"], hinge_of(d, "vtail", "rudder"))
        z = V.z0
        return SimpleNamespace(x_h=V.le(z) - 2.0, xh=V.hx(z), v_hinge=lambda q: V.hx(q), h=SimpleNamespace(z0=999.0), **o)
    X = float(d["fuselage"]["length"])                          # nada sobre el cuerpo (derivas en el ala, cola en vigas): el cuerpo entero
    return SimpleNamespace(x_h=X - 40.0, xh=X, v_hinge=lambda z: BIG, h=SimpleNamespace(z0=999.0), **o)


AHEAD = 24.0                                                    # en la V, lo que el zócalo sigue por delante de las chapas: más cola a los laterales


def base_use(kit, M, x0, x1, b):
    """Vuelco M del zócalo: lo sujetan el canto de los dos laterales, los listones del asiento si caben, y la última cuaderna (contrachapado con contrachapado)."""
    ts = geo.t_nom(b, 2 if kit.d["wing"]["span"] < 1000 else 3)
    h = max(float(kit.F.ab(x)[0]) for x in ((x0 + x1) / 2, x1 - 6)) if kit.F is not None else 15.0
    h, L = max(h, ts + 4.0), max(x1 - x0, 5.0)
    cap = bc.GLUE["balsa"] * ts * L * (2 * h - ts) + bc.GLUE["wood"] * 3.0 * (2 * h - 2 * ts) ** 2 / 6
    if h - ts >= 8.5:
        cap += bc.GLUE["balsa"] * 5.0 * L * (2 * h - 2 * ts - 5.0)
    return M / cap


def _needs(kit, comp, b):
    T = lines(kit.d, kit.SS, b)
    z, F = T.h.z0, kit.F
    if z < 900 and F is not None:                               # nunca más bajo que 10 mm sobre la panza
        X = min(max(T.xh - 3.0, 1.0), F.Ln - 1.0)
        z = max(z, float(F.zc(X)) - max(float(F.ab(X)[1]), 10.0) + 10.0)
    return {"X1": min(T.xh, T.v_hinge((z if z < 900 else kit.SS["vtail"].z0) + T.t + LIFT)) - 3.0, "rebaje": {"x0": T.x_h, "z": z}, "cuadernas": []}


pie_needs = uve_needs = doble_needs = _needs


def ala_needs(kit, comp, b):
    return {"X1": None, "rebaje": None, "cuadernas": []}


vigas_needs = vinv_needs = ala_needs


class Caja:
    """Lo que hace falta del cuerpo en el rebaje, y cómo se le pega algo."""

    def __init__(self, bi):
        self.bi, self.zs, self.x0, self.X1 = bi, bi["zs"], bi["x_h"], bi["X1"]
        self.fx = [(f["x"] - 1.0, f["x"] + f["t"] + 1.0) for f in bi["formers"]]

    def seat(self, p, J):
        """La cara de abajo de `p` (dibujada con u = Y, v = −X) sobre los laterales."""
        bi, side = self.bi, self.bi["_side"]
        h = bi["half"](self.X1)
        f = next((f for f in side.feats if f.id == "tail"), None)
        if f is None:                                           # (cuerpo de prueba)
            u = bi["_hull"].side.u
            f = side.feat("tail", "edge", [(float(u(self.x0)), self.zs), (float(u(self.X1)), self.zs)])
        J.append(geo.joint(p, p.feat("seat", "face", geo.rect(-h, -self.X1, h, -self.x0)), side, f, "face", "epoxi" if p.mat != "balsa" else "blanca"))

    def room(self, x):
        """Medio ancho libre por dentro, sin los listones."""
        return float(self.bi["inner"](x)) - float(self.bi["lon"](x) or 0.0)


def zocalo(bi, b, J, stage="cola_pie"):
    """Plancha de contrachapado que cierra el rebaje del cuerpo: encima va todo lo demás. Devuelve (pieza, Caja, z de su cara de arriba)."""
    K = Caja(bi)
    g = [K.x0 + 0.05, *[x for x in np.linspace(K.x0, K.X1, 9)[1:-1]], K.X1]
    P = [(float(bi["half"](x)), x) for x in g]
    k = geo.simplify(np.array(P)[:, ::-1], 0.05)[:, ::-1]
    P = [tuple(q) for q in k]
    p = plate("tail_base", "Zócalo de la cola", "htail", 3, b, P + [(-u, x) for u, x in P[::-1]], geo.frame((0, 0, K.zs), (0, 1, 0), (-1, 0, 0)), mat="ply", stage=stage, grain="free",
              where="Detrás, sobre el rebaje plano de los laterales: sustituye al techo.", how="Pégalo con epoxi a los laterales y a las cuadernas. Tiene que quedar paralelo al ala.")
    K.seat(p, J)
    return p, K, K.zs + p.tr


def slot(p, fid, u0, u1, x0, x1, t_in, by, J, ft, theta=0.0):
    """Ranura a través en la chapa p (u de u0 a u1, x de x0 a x1 = grueso de lo que entra), con sus holguras, y su unión con la lengüeta `ft` de `by`."""
    e, w = R["tab_play"] / 2, (geo.slot_w(p.b_, p.mat, t_in, theta, p.size) - t_in) / 2
    Q = UV([(u0 - e, x0 - w), (u1 + e, x0 - w), (u1 + e, x1 + w), (u0 - e, x1 + w)])
    p.hole(Q)
    J.append(geo.joint(by, ft, p, p.feat(fid, "slot", Q, x1 - x0 + 2 * w, p.tr), "tab", "epoxi"))


class Escuadra:
    """Pieza de abedul de través (plano YZ), de x a x + grueso. Se dibuja por tramos: `to()` añade puntos y `tabs()` un canto recto con lengüetas que atraviesan una chapa."""

    def __init__(self, pid, name, b, x, both=False, mat="birch", stage=None, **k):
        self.pid, self.name, self.b, self.x, self.both, self.mat, self.stage, self.k = pid, name, b, x, both, mat, stage, k
        self.P, self.T, self.H = [], [], []
        self.t = geo.t_real(b, mat, 3)

    def to(self, *P):
        self.P += [tuple(map(float, q)) for q in P]
        return self

    def tabs(self, A, B, spans, n, plate, u_of, left=False):
        """Canto de A a B (y, z) con lengüetas en `spans` (mm desde A) hacia n, que atraviesan `plate`. u_of(q) = u de la chapa en el punto q del canto."""
        A, B = np.array(A, float), np.array(B, float)
        d = (B - A) / np.linalg.norm(B - A)
        n = np.array(n, float)
        self.to(A)
        for a, e in sorted(spans):
            p, q, h = A + d * a, A + d * e, n * plate.tr
            self.to(p, p + h, q + h, q)
            self.T.append((np.array([p, q, q + h, p + h]), plate, sorted((u_of(p), u_of(q))), e - a, left))
        self.to(B)
        return self

    def done(self, J):
        p = geo.BPart(self.pid, self.name, "former", self.mat, 3, self.b, geo.ccw(geo.tidy(self.P)), holes=self.H, qty=2 if self.both else 1, mirror=self.both, grain="free", **self.k)
        p.put(geo.frame((self.x, 0, 0), (0, 1, 0), (0, 0, 1)), both=self.both)
        p.stage, p.peso = self.stage, "Cola"
        for i, (Q, pl, (u0, u1), ln, left) in enumerate(self.T, start=1):
            if left:                                            # (la otra mitad de una chapa en espejo: la unión ya está dicha a la derecha)
                continue
            slot(pl, f"{self.pid}_{i}", u0, u1, self.x, self.x + self.t, self.t, p, J, p.feat(f"tab_{i}", "tab", Q, ln, pl.tr))
            if self.both and not pl.mirror:                     # chapa de una pieza con una escuadra a cada lado: la misma ranura, en espejo
                pl.hole(pl.holes[-1] * (-1, 1))
        return p


def tri(sid, name, b, P0, P1, ny, stage, both=False, nz=1.0, s=TRI, mid=()):
    """Listón triangular de balsa de s mm: va de P0 a P1 (el vértice del ángulo recto), por los puntos `mid` si la cara es curva; sus catetos salen hacia ny (Y) y nz (Z). Se compra."""
    P = np.array([P0, *mid, P1], float)
    Y, Z = np.array([0, ny * s, 0.0]), np.array([0, 0, nz * s])
    ln = geo_len(P)
    q = geo.Bulk(sid, name, "balsa", [geo.Shell(np.stack([P + Y, P + Z], 1), np.stack([P + Y * 0.004, P + Z * 0.004], 1), both)], s * s / 2 * ln * geo.MATS["balsa"]["rho"] * 1e-6, P.mean(0) + Y / 3 + Z / 3,
                 qty=2 if both else 1, both=both, group="tri", where="En el ángulo, todo a lo largo.")
    q.stage, q.peso, q.ln = stage, "Cola", ln
    return q


def geo_len(P):
    return float(np.linalg.norm(np.diff(np.asarray(P, float), axis=0), axis=1).sum())


def buy(ctx, *T, kind="hardware"):
    for q in T:
        n = q if isinstance(q, tuple) else (1, q)
        if not any(isinstance(o, dict) and o.get("text") == n[1] for o in ctx["buy"]):
            ctx["buy"].append({"kind": kind, "mat": None, "t": None, "size": None, "qty": n[0], "text": n[1]})


def buy_common(ctx, tris=()):
    ln = sum(q.ln * q.qty for q in tris)
    buy(ctx, "Cinta de tela para las bisagras")
    if ln:
        n = math.ceil(ln * 1.15 / 1000)
        buy(ctx, (n, f"{n} listón triangular de balsa de 10 mm" if n == 1 else f"{n} listones triangulares de balsa de 10 mm"))


def lamina(ctx, d, S, bi):
    from mech3d import balsa_mass
    a = math.ceil(balsa_mass.film_area(d, S, bi, True) * 1.15 / 1e5) * 10
    ctx["buy"].append({"kind": "cover", "mat": None, "t": None, "size": None, "qty": 1, "text": f"Lámina para forrar, unos {a:.0f} dm²"})


def free_spots(lo, hi, w, n, no):
    """n sitios (centros) repartidos entre lo y hi para algo de ancho w, sin pisar los tramos `no` = [(a, e)…]. Devuelve los que quepan."""
    g = np.arange(lo + w / 2, hi - w / 2 + 1e-6, 0.5)
    g = [x for x in g if all(x + w / 2 <= a or x - w / 2 >= e for a, e in no)]
    out = []
    for f in ([0.5] if n == 1 else np.linspace(0, 1, n)):
        k = [x for x in g if all(abs(x - q) >= w + 6 for q in out)]
        if k:
            out.append(float(min(k, key=lambda x: abs(x - (lo + w / 2 + (hi - lo - w) * f)))))
    return sorted(out)


# ------------------------------------------------------------------------------------------------------------ elevador de dos mitades con su listón
def elevator(H, S, b, size, M, y0, stab, J, sticks, stage, ye=None, joiner=True):
    """Dos mitades detrás del estabilizador; el borde de dentro va a 30° para que el timón pase. M = marco de la chapa. Devuelve (pieza, borde de dentro en x1)."""
    t = geo.t_real(b, "balsa", size)
    lt, xh, ye = 5.0 if b["units"] == "mm" else 4.8, H.xh, H.ye if ye is None else ye
    x1, m, tan = xh + GAP, lt + 0.1, math.tan(math.radians(30))
    ys = H.ys
    yi = lambda x: y0 + (x - x1) * tan
    yj = min(y0 + bt.JOIN, 0.6 * ye)
    k = next((y for y in np.linspace(y0, ye, 600) if x1 + (y - y0) / tan >= H.te(y)), ye)
    P = ([(yi(x1 + m), x1 + m), (yj, x1 + m), (yj, x1)] if joiner else [(y0, x1)]) + [(ye, x1), (ye, H.te(ye))] + [(y, H.te(y)) for y in ys[::-1] if k + 0.5 < y < ye - 0.5] + [(k, H.te(k))]
    el = plate("elevator", "Elevador", "ctrl", size, b, P, M, both=True, stage=stage, where="Detrás del estabilizador, una mitad a cada lado.",
               how="Pega el listón en los rebajes de las dos mitades, bien rectas, y ponlo con cinta de tela para que se mueva.")
    a = yj if joiner else y0
    J.append(geo.joint(el, el.feat("hinge", "edge", UV([(a, x1), (ye, x1)])), stab, stab.feat("hinge", "edge", UV([(a, xh), (ye, xh)])), "edge", "bisagra"))
    if joiner:
        c = lap(M, [(-yj, -(x1 + lt / 2), t / 2), (yj, -(x1 + lt / 2), t / 2)])
        st = geo.Stick("elevator_joiner", "Listón que une el elevador", "pine", c, sec=[lt, lt], qty=1, group="spar", where="En el borde de delante de las dos mitades del elevador.")
        st.stage, st.peso = stage, "Cola"
        sticks.append(st)
        J.append(geo.joint(el, el.feat("joiner", "notch", UV([(yi(x1), x1), (yj, x1), (yj, x1 + m), (yi(x1 + m), x1 + m)]), m, m), st, None, "notch", "epoxi"))
    return el, yi


# ------------------------------------------------------------------------------------------------------------ servo metido en una chapa
SERVO = {"mini": (20.5, 8.8, 28.0, 13.0, 9.0), "small": (23.5, 12.8, 32.0, 17.0, 12.0), "big": (29.0, 13.5, 40.0, 21.0, 14.0)}      # = balsa_body.SERVO: hueco largo × ancho, largo con orejas, lo que asoma por un lado y por el otro
TIPO = {"mini": "3.7g", "small": "9g", "big": "17g"}              # el de data/servos.json que cabe en cada hueco
ARM = 12.0                                                      # brazo del servo y del cuerno


def servo_kind(d):
    return "big" if d["mass"]["target_g"] > 2200 else "mini" if d["mass"]["target_g"] <= 450 else "small"      # los mismos escalones que balsa_mass.elec


def servo_in(p, uc, xc, along_u, kind, face=1):
    """Hueco para un servo que atraviesa la chapa p con el eje a escuadra: centro (uc, xc); along_u = el largo va a lo largo de la veta. face = +1: el brazo sale por la cara w = t.
    Devuelve (punto del eje en el avión, a la altura del brazo; X del hueco (x0, x1); sólido del servo para verlo; su marco: balsa_servos.marcos)."""
    ln, wd, ears, under, over = SERVO[kind]
    a, c = (ln / 2, wd / 2) if along_u else (wd / 2, ln / 2)
    p.hole(UV([(uc - a, xc - c), (uc + a, xc - c), (uc + a, xc + c), (uc - a, xc + c)]))
    M, t = p.place[0][1], p.tr
    e = ln / 2 - 6.0                                            # el eje, a 6 mm de un extremo: el de atrás o el de arriba
    w = t + over - 1.0 if face > 0 else 1.0 - over
    P = [uc + e, -xc, w] if along_u else [uc, -(xc + e), w]
    ends = [[uc - ln / 2, -xc, 0], [uc + ln / 2, -xc, 0]] if along_u else [[uc, -(xc - ln / 2), 0], [uc, -(xc + ln / 2), 0]]
    mid = (t + over - 4 - under) / 2 if face > 0 else (under - over + 4) / 2
    Q = lap(M, [(q[0], q[1], mid) for q in ends])
    box = geo.Bar(Q, wd, under + over - 4 + t, wide=M[:3, 2], both=p.mirror)
    N, side = M[:3, 2], 1.0 if face > 0 else -1.0             # las orejas apoyan en la cara por donde sale el brazo
    T = bs.TIPOS[TIPO[kind]]
    G = {"tipo": TIPO[kind], "pose": "up", "o": lap(M, [(uc, -xc, (t if face > 0 else 0.0) - side * T["ear_z"])])[0], "u": M[:3, 0] if along_u else -M[:3, 1], "w": side * N}
    return lap(M, [P])[0], (xc - c, xc + c), box, G


def link(shaft, horn, L=ARM):
    """Dónde queda el agujero del brazo del servo: a L mm del eje y a escuadra con la varilla, del lado que la deja más recta."""
    d = np.asarray(horn, float) - shaft
    n = np.cross(d, [0, 1.0, 0])
    n = n / max(np.linalg.norm(n), 1e-9)
    return min((shaft + s * L * n for s in (1, -1)), key=lambda q: abs((np.asarray(horn) - q)[0]) + abs((np.asarray(horn) - q)[1]))


def chapa_mandos(d, L, by, bi, zs, zb, zr, yi, skip):
    """Los dos mandos de la cola de siempre (balsa_tail), con su servo en el cuerpo o, si no hay paso para la funda, pegado a la chapa."""
    out, t, dp = [], L.t, _deep(d)
    st, fin = by["htail"], by["vtail"]
    if yi is not None:
        el, x1 = by["elevator"], L.xh + GAP
        u0, hb = yi(x1 + skip + 13) + 2.5, float(bi["half"](bi["X1"]))
        q = lambda u: {"cuerno": [x1 + 1.0, u, zs - ARM], "uv": (u, x1 + skip)}
        us = t / 2 + 5.0 + dp / 2
        out.append({"id": "elevator", "pieza": "elevator", "sitios": [q(u) for u in np.arange(max(hb + 6, u0), max(hb + 30, u0 + 10), 3.0)], "lado": "", "servo": "cuerpo", "sy": 1, "eje": None, "_no": [st, fin],
                    "reserva": lambda: flat_servo(d, st, el, "elevator", us, L.h_le(us + dp / 2), L.xh, x1, "", dy=max(0.0, u0 - us - dp / 2 - 2.0), skip=skip)})
    if L.fr:
        ru, zq = by["rudder"], zr + 12.0
        V = SimpleNamespace(hx=L.v_hinge, le=L.v_le)
        out.append({"id": "rudder", "pieza": "rudder", "sitios": [{"cuerno": [V.hx(zq) + GAP + 1.0, -(t / 2 + ARM), zq], "uv": (zq - zb, V.hx(zq) + GAP)}], "lado": "", "servo": "cuerpo", "sy": -1, "eje": None, "_no": [st, fin],
                    "reserva": lambda: flat_servo(d, fin, ru, "rudder", dp / 2 + 6.0, max(V.le(zb + dp + 8.0), bi["x_h"]) + 2.0, V.hx(zr), 0.0, "", at=lambda u: V.hx(zb + u) + GAP)})
    return out


# ------------------------------------------------------------------------------------------------------------ deriva de pie sobre el cuerpo: sola, en T o en cruz
def _kind(d):
    return {"t": "t", "cruciform": "cruz"}.get((d.get("tail") or {}).get("type"), "sola")


def pie_check(kit, comp, b, acro):
    d, S, C = kit.d, kit.SS, load(kit, acro)
    k, V, n0 = _kind(d), Ver(S["vtail"], hinge_of(d, "vtail", "rudder")), bt.size(d["wing"]["span"])
    h, c = V.S.L, V.hx(V.z0) - V.le(V.z0)
    semi = S["htail"].L if k != "sola" else 0.0
    top = 0.105 * C * semi                                      # medio estabilizador con un cuarto más de carga
    M = top + 0.27 * C * h
    z = thick(b, max(n0, 5 if k != "sola" else 3), {"deriva": (M, c)}, "cola")
    t = geo.t_nom(b, z["size"])
    Lt = max(c - 10.0, 10.0)
    z["use"]["pie, cola de los triángulos"] = bc.glued(M / (TRI + t), TRI * Lt, "balsa")
    z["use"]["zócalo, cola al cuerpo"] = base_use(kit, M, V.le(V.z0) - 2.0, V.hx(V.z0) - 3.0, b)
    z.update(kind=k, C=C, rods_fin=z["rods"][0], hg=0.0)
    if k != "sola":
        H = Hor(S["htail"], hinge_of(d, "htail", "elevator"))
        q = thick(b, n0, {"estabilizador": (C / 2 * 0.45 * H.L, H.xh - H.le(0.0))}, "cola")
        z["use"].update(q["use"])
        z.update(size_h=q["size"], rods_h=q["rods"][0])
        low = min(H.S.z0, V.z1) - V.z0
        z["hg"] = hg = min(24.0, max(16.0, 0.3 * low))
        lc = min(H.xh, V.hx(H.S.z0)) - max(H.le(0.0), V.le(H.S.z0)) - 8.0 - 2 * 3.0 - (34.0 if k == "cruz" else 0.0)      # entre las dos crucetas
        z["use"]["triángulos de debajo del estabilizador"] = bc.glued(top / (TRI + t), TRI * max(lc, 1.0), "balsa")     # las crucetas dan la escuadra; la fuerza, los triángulos
        sv = SERVO[servo_kind(d)]
        zw = V.z0 + TRI + 4 + sv[0] / 2                          # la deriva a la altura del hueco del servo
        cw = V.hx(zw) - V.le(zw) - sv[1]
        z["use"]["deriva en el hueco del servo"] = sheet(top + 0.27 * C * h * (1 - (zw - sv[0] / 2 - V.z0) / h) ** 2, max(cw, 1.0), t)
        z["bad"] = z["bad"] or q["bad"]
        if low < TRI + sv[0] + 14 or cw < 25:
            z["bad"] = z["bad"] or ("cola_servo", round(low))
    w = max(z["use"], key=z["use"].get)
    z["bad"] = z["bad"] or (("cola", round(z["use"][w], 2)) if z["use"][w] > 1 else None)
    return z


def pie_build(d, b, S, F, bi, ctx):
    z, J, parts, sticks, tris = ctx["comp"].z, [], [], [], []
    k = z["kind"]
    V = Ver(S["vtail"], hinge_of(d, "vtail", "rudder"))
    base, K, zb = zocalo(bi, b, J)
    parts.append(base)
    t = geo.t_real(b, "balsa", z["size"])
    zr = zb + LIFT
    lt = 5.0 if b["units"] == "mm" else 4.8
    H = Hor(S["htail"], hinge_of(d, "htail", "elevator")) if k != "sola" else None
    zT = float(S["htail"].z0) if H else V.z1                      # cara de abajo del estabilizador
    zT = max(zT, zb + (V.z1 - V.z0) * 0.3)
    ts = geo.t_real(b, "balsa", z["size_h"]) if H else 0.0
    zz = lambda a, e: sorted({a, *(q for q in (V.z0, V.z1) if a + 0.3 < q < e - 0.3), e})
    xa = max(K.x0 + 0.5, V.le(zb))
    FM = geo.frame((0, t / 2, zb), (0, 0, 1), (-1, 0, 0))
    up = lambda P, z0=zb: [(q - z0, x) for x, q in P]             # (x, z) del avión → (u, x) del dibujo de la deriva

    # --- deriva (en cruz, su parte de abajo)
    top = zT if H else V.z1
    P = [(xa, zb)] + [(max(V.le(q), xa), q) for q in zz(zb, top)[1:]]
    if H and V.hx(top) > H.xh - 0.3:                             # detrás de la bisagra del elevador baja 4 mm: por encima pasa el listón
        P += [(H.xh - 0.3, top), (H.xh - 0.3, top - 4.0), (V.hx(top - 4.0), top - 4.0)]
        P += [(V.hx(q), q) for q in zz(zr, top - 4.0)[::-1][1:]]
    else:
        P += [(V.hx(q) if V.fr else V.te(q), q) for q in zz(zr, top)[::-1]]
    xb = P[-1][0]
    x_end = min(xb, K.X1) - 2.0
    room = min(K.room(x) for x in (xa, x_end))
    deep = base.tr + (bt.UNDER if room >= t / 2 + 0.6 and not bi.get("turbina") else 0.0)
    n = max(1, min(4, int((x_end - xa) / 40)))
    spots = free_spots(xa + 3, x_end, bt.TAB, n, K.fx if deep > base.tr else []) or [(xa + x_end) / 2]
    ln = min(bt.TAB, x_end - xa - 6)
    T = [q for c in sorted(spots, reverse=True) for q in ((c + ln / 2, zb), (c + ln / 2, zb - deep), (c - ln / 2, zb - deep), (c - ln / 2, zb))]
    fin = plate("vtail", "Deriva" if k != "cruz" else "Deriva, parte de abajo", "vtail", z["size"], b, up(P + [(xb, zb)] + T), FM, stage="cola_fin", where="De pie sobre el zócalo, a 90°.",
                how="Mete las lengüetas en el zócalo, comprueba la escuadra y pégala con un triángulo de balsa a cada lado, todo a lo largo.")
    for i, c in enumerate(spots, start=1):
        base_slot(b, base, f"fin_{i}", c, ln, t, fin, fin.feat(f"tab_{i}", "tab", UV(up([(c - ln / 2, zb), (c + ln / 2, zb), (c + ln / 2, zb - deep), (c - ln / 2, zb - deep)])), ln, deep), J)
    parts.append(fin)
    wide = min(float(bi["half"](xa)), float(bi["half"](x_end)))
    s3 = min(TRI, max(wide - t / 2, 6.0))
    q = tri("tail_tri", "Triángulo del pie de la deriva", b, (xa + 2, t / 2, zb), (x_end, t / 2, zb), 1, "cola_fin", True, s=s3)
    sticks.append(q)
    tris.append(q)
    mandos = []

    if H:                                                       # --- estabilizador en alto, con dos crucetas
        hg, tb = z["hg"], geo.t_real(b, "birch", 3)
        R_ = H.fixed()
        st = plate("htail", "Estabilizador", "htail", z["size_h"], b, R_ + [(-u, x) for u, x in R_[::-1]], geo.frame((0, 0, zT), (0, 1, 0), (-1, 0, 0)), stage="cola_stab",
                   where="Encima de la deriva, a escuadra con ella." if k == "t" else "A media altura de la deriva.", how="Baja sobre las lengüetas de la deriva y de las crucetas. De cada punta al ala tiene que haber lo mismo.")
        a = min(26.0, 0.35 * H.L)
        x0 = max(H.le(a) + 2.5, V.le(zT) + 4.0)
        x1 = min(H.xh, V.hx(zT) if V.fr else H.xh) - 4.0
        L = x1 - x0
        ut = min(14.0, max(9.0, (L - 26) / 3)) if k == "cruz" else 0.0
        g = 3.0
        xc = [x0 + ut + g * bool(ut), x1 - ut - g * bool(ut) - tb]      # cara de delante de cada cruceta
        mid = (xc[0] + tb + g, xc[1] - g)
        lm = min(24.0, mid[1] - mid[0])
        cm = (mid[0] + mid[1]) / 2
        ws, wt = geo.slot_w(b, "balsa", tb, 0.0, z["size"]), geo.slot_w(b, "birch", t)
        # la deriva: una lengüeta en medio y dos ranuras abiertas por arriba, hasta media altura de la cruceta
        O = fin.out
        cut = []
        for x in xc:
            c = x + tb / 2
            cut += [(c - ws / 2, zT), (c - ws / 2, zT - hg / 2), (c + ws / 2, zT - hg / 2), (c + ws / 2, zT)]
        tabq = [(cm - lm / 2, zT), (cm - lm / 2, zT + ts), (cm + lm / 2, zT + ts), (cm + lm / 2, zT)]
        new = cut[:4] + tabq + cut[4:]
        Q = [(x, u + zb) for u, x in np.c_[O[:, 0], -O[:, 1]]]
        fin.out = geo.ccw(geo.tidy(UV(up(_insert_top(Q, new, zT)))))
        J.append(geo.joint(fin, fin.feat("top", "tab", UV(up(tabq)), lm, ts), st, slot_ft(b, st, "fin", cm, lm, t), "tab", "blanca"))
        for i, x in enumerate(xc, start=1):
            e = Escuadra(f"tail_cross_{i}", f"Cruceta {i} de la cola", b, x, stage="cola_fin", where="A caballo de la deriva, debajo del estabilizador.",
                         how="Baja por la ranura de la deriva hasta que quedan a ras por arriba. Pégala con epoxi: es la que mantiene el estabilizador a escuadra.")
            y0, y1 = t / 2 + 4.5, a - 4.0
            sp = [(y0, y1)] if y1 - y0 >= 6 else []
            e.to((-a, zT - 5.0), (-7.0, zT - hg), (-wt / 2, zT - hg), (-wt / 2, zT - hg / 2), (wt / 2, zT - hg / 2), (wt / 2, zT - hg), (7.0, zT - hg), (a, zT - 5.0))
            spans = [(a - y1, a - y0), (a + y0, a + y1)] if sp else []
            e.tabs((a, zT), (-a, zT), spans, (0, 1), st, lambda q: q[0])
            p = e.done(J)
            f1 = fin.feat(f"cross_{i}", "slot", UV(up(cut[4 * (i - 1):4 * i])), ws, hg / 2)
            f2 = p.feat("fin", "slot", [(-wt / 2, zT - hg), (-wt / 2, zT - hg / 2), (wt / 2, zT - hg / 2), (wt / 2, zT - hg)], wt, hg / 2)
            J.append(geo.joint(p, f2, fin, f1, "notch", "epoxi"))
            parts.append(p)
        parts.append(st)
        q = tri("tail_tri_stab", "Triángulo de debajo del estabilizador", b, (xc[0] + tb + 0.3, t / 2, zT), (xc[1] - 0.3, t / 2, zT), 1, "cola_stab", True, nz=-1.0)
        sticks.append(q)
        tris.append(q)
        if k == "cruz":                                         # la deriva sigue por encima
            zc = zT + ts
            xf, xe = max(V.le(zc), H.le(0.0) + 1.0), min(V.hx(zc + LIFT), H.xh - 0.3)
            P = [(xf, zc)] + [(max(V.le(q), xf), q) for q in zz(zc, V.z1)[1:]] + [(V.hx(q), q) for q in zz(zc + LIFT, V.z1)[::-1]]
            P += [(xe, zc + LIFT)] if P[-1][0] > xe + 0.3 else []
            us = [x0 + ut / 2, x1 - ut / 2]
            T = [q for c in us[::-1] for q in ((c + ut / 2, zc), (c + ut / 2, zT), (c - ut / 2, zT), (c - ut / 2, zc))]
            f2 = plate("vtail_top", "Deriva, parte de arriba", "vtail", z["size"], b, [(q - zc, x) for x, q in P + [(xe, zc)] + T], geo.frame((0, t / 2, zc), (0, 0, 1), (-1, 0, 0)), stage="cola_top",
                       where="Encima del estabilizador, en línea con la de abajo.", how="Mete sus dos lengüetas en el estabilizador y pega un triángulo a cada lado.")
            for i, c in enumerate(us, start=1):
                q = UV([(0, c - ut / 2), (0, c + ut / 2), (zT - zc, c + ut / 2), (zT - zc, c - ut / 2)])
                J.append(geo.joint(f2, f2.feat(f"tab_{i}", "tab", q, ut, ts), st, slot_ft(b, st, f"fin_top_{i}", c, ut, t), "tab", "blanca"))
            parts.append(f2)
            q = tri("tail_tri_top", "Triángulo de la deriva de arriba", b, (xf + 2, t / 2, zc), (xe - 2, t / 2, zc), 1, "cola_top", True, s=8.0)
            sticks.append(q)
            tris.append(q)
        embed(b, st, z["rods_h"], (0, -x0 - 3, -x1 + 3), 0.55 * H.L, [], sticks, J)
    # --- timón
    if V.fr:
        z1 = (zT - 5.0) if k == "t" else V.z1
        P = [(V.hx(q) + GAP, q) for q in zz(zr, z1)]
        if k == "cruz":                                         # hueco para el listón del elevador
            xn = H.xh + GAP + lt + 4.0
            a, c = zT - 5.0, zT + ts + 5.0
            P = [q for q in P if q[1] < a - 0.3] + [(V.hx(a) + GAP, a), (xn, a), (xn, c), (V.hx(c) + GAP, c)] + [q for q in P if q[1] > c + 0.3]
        P += [(V.te(q), q) for q in zz(zr, z1)[::-1]]
        ru = plate("rudder", "Timón", "ctrl", z["size"], b, up(P), FM, stage="cola_mandos", where="Detrás de la deriva.", how="Va con cinta de tela, para que se mueva.")
        parts.append(ru)
        zh = (zT - 5.0) if k == "cruz" else z1
        e = [(V.hx(zr), zr), (V.hx(zh), zh)]
        J.append(geo.joint(ru, ru.feat("hinge", "edge", UV(up([(x + GAP, q) for x, q in e]))), fin, fin.feat("hinge", "edge", UV(up(e))), "edge", "bisagra"))
        if k == "cruz":
            zh = zT + ts + max(5.0, LIFT)
            e = [(V.hx(zh), zh), (V.hx(V.z1), V.z1)]
            g = next(q for q in parts if q.id == "vtail_top")
            J.append(geo.joint(ru, ru.feat("hinge_2", "edge", UV(up([(x + GAP, q) for x, q in e]))), g, g.feat("hinge", "edge", UV([(q - zT - ts, x) for x, q in e])), "edge", "bisagra"))
        def sitio(lo):
            """Centro (X) del servo tumbado: lo más adelante que cabe y, si su alto llega a las crucetas, sin pisar ninguna."""
            ln_, s_ = SERVO[servo_kind(d)][0], lo + 4.0
            for c_ in sorted(xc) if H and zb + TRI + 3.0 + _deep(d) > zT - z["hg"] - 1 else ():
                if s_ < c_ + tb + 1.0 and s_ + ln_ > c_ - 0.4:
                    s_ = c_ - 0.4 - ln_ if c_ - 0.4 - ln_ > lo else c_ + tb + 1.0
            return s_ + ln_ / 2
        zq = zr + (4 if H else 12)                              # (con el servo del elevador en la deriva, la funda pasa por debajo de él)
        mandos.append({"id": "rudder", "pieza": "rudder", "sitios": [{"cuerno": [V.hx(zq) + GAP + 1.0, -(t / 2 + ARM), zq], "uv": (zq - zb, V.hx(zq) + GAP)}], "lado": "", "eje": [[V.hx(zr) + 0.5, -t / 2, zr], [V.hx(z1) + 0.5, -t / 2, z1]], "servo": "cuerpo", "sy": -1,
                       "reserva": lambda: flat_servo(d, fin, ru, "rudder", TRI + 3.0 + _deep(d) / 2, max(xa, V.le(zb + TRI + 4.0 + _deep(d))) + 1.0, min(V.hx(zr), K.X1), 0.0, "", x=sitio(max(xa, V.le(zb + TRI + 4.0 + _deep(d))) + 1.0), at=lambda u: V.hx(zb + u) + GAP)})
    if H and H.hinge:
        x_ = min(V.hx(q) for q in np.linspace(max(zT - 25, zr), min(zT + (25 if k == "cruz" else 0), V.z1), 6)) if V.fr else H.xh
        y0 = max(4.0, math.tan(SWING) * (H.xh + GAP - x_) + t / 2 + 1.5)
        st = next(q for q in parts if q.id == "htail")
        el, yi = elevator(H, S, b, z["size_h"], st.place[0][1], y0, st, J, sticks, "cola_mandos")
        parts.append(el)
        kind = servo_kind(d)
        sv = SERVO[kind]
        zc = min(zb + TRI + 4 + sv[2] / 2, zT - sv[0] / 2 - 6)
        no = [(x - 3.0, x + tb + 3.0) for x in xc] if zc + sv[2] / 2 > zT - z["hg"] - 1 else []
        lo, hi = max(V.le(zc + sv[0] / 2), xa) + 6, min(V.hx(zc - sv[0] / 2), V.hx(zc + sv[0] / 2)) - 5
        g = [x for x in np.arange(hi - sv[1] / 2, lo + sv[1] / 2, -0.5) if all(x + sv[1] / 2 < a or x - sv[1] / 2 > e for a, e in no)]
        x = float(g[0]) if g else (lo + hi) / 2
        shaft, _, box, G = servo_in(fin, zc - zb, x, True, kind, face=-1)
        yh = max(shaft[1], yi(H.xh + GAP + lt + 14) + 2.5)
        horn = np.array([H.xh + GAP + 11.0, yh, zT - 5.0])
        mandos.append({"id": "elevator", "pieza": "elevator", "sitios": [{"cuerno": horn.tolist(), "uv": (yh, H.xh + GAP + lt + 1)}], "lado": "", "eje": [[H.xh + 0.5, -20, zT + ts], [H.xh + 0.5, 20, zT + ts]], "servo": {"en": "vtail", "eje": shaft.tolist(), "caja": box, "marco": G}})
    if z["rods_fin"]:
        embed(b, fin, z["rods_fin"], (0.0, -xa - 8, -x_end + 6), 0.55 * (top - zb), [], sticks, J, half=True)
    buy_common(ctx, tris)
    lamina(ctx, d, S, bi)
    after = ["cola_pie", "cola_fin"] + (["cola_stab"] if H else []) + (["cola_top"] if k == "cruz" else [])
    pasos = [{"key": "cola_pie", "title": "Cola: el zócalo", "wait": "Epoxi: 30 minutos.", "after": _tras(bi), "dir": (0, 0, 1), "far": (60, 0, 25),
              "text": ["Pega el zócalo sobre los laterales, donde se cortó el rebaje.", "Mira el avión desde atrás: tiene que quedar paralelo al ala. Todo lo demás se apoya en él."]},
             {"key": "cola_fin", "title": "Cola: la deriva", "wait": "Cola blanca: 1 hora.", "after": "cola_pie", "dir": (0, 0, 1), "far": (80, 0, 90),
              "text": (["Primero baja las dos crucetas por las ranuras de la deriva y pégalas con epoxi."] if H else []) + ["Mete las lengüetas de la deriva en el zócalo.", "Comprueba con la escuadra que queda a 90° y pega.",
                       "Pega un triángulo de balsa a cada lado del pie, todo a lo largo: es lo que la sujeta."]}]
    if H:
        pasos.append({"key": "cola_stab", "title": "Cola: el estabilizador", "wait": "Cola blanca: 1 hora.", "after": "cola_fin", "dir": (0, 0, 1), "far": (80, 0, 160),
                      "text": ["Baja el estabilizador sobre las lengüetas de la deriva y de las crucetas.", "De cada punta a la punta del ala tiene que haber la misma distancia. Entonces, pega.", "Por debajo, pega un triángulo de balsa a cada lado de la deriva, entre las dos crucetas."]})
    if k == "cruz":
        pasos.append({"key": "cola_top", "title": "Cola: la deriva de arriba", "wait": "Cola blanca: 1 hora.", "after": "cola_stab", "dir": (0, 0, 1), "far": (80, 0, 230),
                      "text": ["Mete las lengüetas en el estabilizador.", "Las dos partes de la deriva tienen que quedar en línea. Pega un triángulo a cada lado."]})
    pasos.append(mandos_paso(after[-1], bool(H), bool(V.fr)))
    x0 = float(min(bi["x_h"], xa))
    info = {"hinge_x": H.xh if H else None, "zs": zT if H else zb, "t": t, "size": z["size"], "pasos": pasos, "mandos": mandos, "eje": x0,
            "figs": [{"title": "Cola, vista desde atrás", "note": "Las lengüetas de abedul entran en las ranuras de las chapas.", "ids": ["^tail_cross", "^htail$"], "view": "frente"}] if H else []}
    for m in mandos:                                            # lo que la varilla tiene que esquivar
        m["_no"] = [p for p in parts if p.id != m["pieza"]]
    return parts, sticks, J, info


def _tras(bi):
    """Detrás de qué paso empieza la cola: de montar el ala o, si el cuerpo lleva tubos, de ponerlos."""
    return "vigas_tubos" if any(q["key"] == "vigas_tubos" for q in bi.get("pasos") or []) else "mount"


def mandos_paso(after, elev, rud, extra=()):
    T = (["Une las dos mitades del elevador con su listón."] if elev else []) + ["Lija en bisel el canto de delante de cada mando y ponlo con cinta de tela, para que se mueva.", "Muévelos a los dos lados: no tienen que tocarse.", *extra]
    return {"key": "cola_mandos", "title": "Cola: los mandos", "wait": "", "after": after, "dir": (1, 0, 0), "far": (170, 0, 30), "text": T}


def slot_ft(b, p, fid, c, ln, t):
    """Ranura en el centro de una chapa tumbada para una lengüeta de la deriva: larga `ln` en X, centrada en X = c."""
    w = geo.slot_w(b, p.mat, t, 0.0, p.size)
    Q = geo.rect(-w / 2, -c - ln / 2 - 0.1, w / 2, -c + ln / 2 + 0.1)
    p.hole(Q)
    return p.feat(fid, "slot", Q, w, p.tr)


def base_slot(b, base, fid, c, ln, t, by, ft, J):
    J.append(geo.joint(by, ft, base, slot_ft(b, base, fid, c, ln, t), "tab", "epoxi"))


def _insert_top(P, new, z):
    """Mete los puntos `new` (x creciente) en el tramo horizontal de arriba (a la altura z) del contorno P."""
    n = len(P)
    for i in range(n):
        a, e = P[i], P[(i + 1) % n]
        if abs(a[1] - z) < 0.02 and abs(e[1] - z) < 0.02:
            q = new if e[0] > a[0] else new[::-1]
            return P[:i + 1] + q + P[i + 1:]
    raise ValueError("la deriva no tiene canto de arriba")


# ------------------------------------------------------------------------------------------------------------ cola en V, sobre el cuerpo o entre dos vigas
class Uve:
    """Marco de la chapa derecha de una V: O = donde se juntan las dos caras de abajo; U = hacia la punta; N = hacia arriba y hacia dentro."""

    def __init__(self, S, za):
        r = math.radians(S.roll)
        self.r, self.c, self.s, self.za = r, math.cos(r), math.sin(r), za
        self.M = geo.frame((0, 0, za), (0, self.c, self.s), (-1.0, 0, 0))

    def yz(self, u, n=0.0):
        """Punto (y, z) a u del centro y a n de la cara de abajo."""
        return np.array([self.c * u - self.s * n, self.za + self.s * u + self.c * n])

    def u(self, q):
        return self.c * q[0] + self.s * (q[1] - self.za)


def uve_dims(d, SS):
    S = SS["htail"]
    return {"h0": 12.0, "sa": min(38.0, 0.32 * S.L)}


def _uve_loads(kit, acro):
    """(carga de cola, momento de cada chapa en el centro): a cada una le toca la mitad de lo de arriba-abajo, o la mitad de lo de lado, lo que más pida."""
    S, C = kit.SS["htail"], load(kit, acro)
    r = math.radians(abs(S.roll))
    P = max(C / 2 / math.cos(r), 0.6 * C / 2 / math.sin(r))
    return C, P, P * 0.45 * S.L


def tabs_glue(M, n, arm, ln, t, edge=0.0):
    """Lengüetas de abedul en una chapa de balsa de grueso t: n escuadras que hacen el momento M con la cola de su contorno, a `arm` mm del ángulo."""
    return bc.glued(M / (n * arm), 2 * (ln + 3.0) * t + 3.0 * edge, "balsa")


def uve_check(kit, comp, b, acro):
    d, S = kit.d, kit.SS["htail"]
    C, P, M = _uve_loads(kit, acro)
    q, H = uve_dims(d, kit.SS), Hor(S, hinge_of(d, "htail", "elevator"))
    c = H.xh - H.le(0.0)
    z = thick(b, bt.size(d["wing"]["span"]), {"chapa": (M, c)})
    t = geo.t_nom(b, z["size"])
    n = 2
    while True:
        use = {"escuadras de abedul": bc.rect_bend(M, 3.0, q["h0"], "birch", n), "lengüetas de las escuadras": tabs_glue(M, n, q["sa"] - 10.0, 12.0, t, q["sa"])}
        if max(use.values()) <= 1 or n >= 4 or n * 14 > c - 20:
            break
        n += 1
    side = 0.25 * M + 0.6 * C * (q["h0"] + 0.45 * S.L * math.sin(math.radians(abs(S.roll))))
    use["zócalo, cola al cuerpo"] = base_use(kit, side, H.le(0.0) - AHEAD, H.xh - 3.0, b)
    z["use"].update(use)
    w = max(z["use"], key=z["use"].get)
    z.update(q, n=n, C=C, bad=z["bad"] or (("cola", round(z["use"][w], 2)) if z["use"][w] > 1 else None))
    return z


def ruddervator(H, W, b, size, stage, u_min, ye=None):
    """El mando de una chapa de la V. Su borde de dentro se deja donde, girado 25°, no pasa al otro lado. Devuelve (pieza, u de dentro)."""
    t, x1, ye = geo.t_real(b, "balsa", size), H.xh + GAP, H.ye if ye is None else ye
    ui = u_min
    if W.s > 0:
        ui = max(ui, next((u for u in np.arange(u_min, 60, 0.5) if W.c * u - W.s * (t + (H.te(u) - x1) * math.sin(SWING)) >= 0.8), 60.0))
    else:                                                       # V invertida: se acercan por abajo
        ui = max(ui, next((u for u in np.arange(u_min, 60, 0.5) if W.c * u + W.s * (H.te(u) - x1) * math.sin(SWING) >= 0.8), 60.0))
    P = [(ui, x1), (ye, x1), (ye, H.te(ye))] + [(y, H.te(y)) for y in H.ys[::-1] if ui + 0.5 < y < ye - 0.5] + [(ui, H.te(ui))]
    p = plate("ruddervator", "Mando de la cola en V", "ctrl", size, b, P, W.M, both=True, stage=stage, where="Detrás de cada chapa de la V.",
              how="Va con cinta de tela, para que se mueva. Los dos juntos hacen de elevador; uno arriba y otro abajo, de timón.")
    return p, ui


def uve_build(d, b, S, F, bi, ctx):
    z, J, parts, sticks = ctx["comp"].z, [], [], []
    base, K, zb = zocalo(bi, b, J, "cola_v")
    parts.append(base)
    H, t = Hor(S["htail"], hinge_of(d, "htail", "elevator")), geo.t_real(b, "balsa", z["size"])
    W = Uve(S["htail"], zb + z["h0"])
    u0 = t * abs(W.s) / W.c + 0.05                               # los cantos de dentro se tocan por arriba
    pl = plate("tail_v", "Chapa de la cola en V", "htail", z["size"], b, H.fixed(u0), W.M, both=True, stage="cola_v", where="A cada lado, sobre las escuadras.",
               how="Baja a escuadra sobre las lengüetas de las escuadras. Las dos se tocan en el centro por arriba.")
    tb, sa = geo.t_real(b, "birch", 3), z["sa"]
    lo, hi = max(H.le(sa) + 4.0, K.x0 + 3.0), min(H.xh - 4.0, K.X1 - 3.0)
    n = z["n"]
    X = [lo + (hi - lo - tb) * k / (n - 1) for k in range(n)]
    ls = 12.0 if sa > 30 else 9.0
    for i, x in enumerate(X, start=1):
        yb = min(K.room(x), K.room(x + tb), W.c * sa - 3.0) - 0.5
        yb = max(yb, 6.0)
        e = Escuadra(f"tail_vee_{i}", f"Escuadra {i} de la cola en V", b, x, stage="cola_v", where="De través, sobre el zócalo: da el ángulo de la V.",
                     how="Tres lengüetas: una entra en el zócalo y las otras dos, en las chapas. Pégala con epoxi.")
        k = max(min(2 * yb - 6.0, 16.0, 2 * min(float(bi["half"](x)), float(bi["half"](x + tb))) - 4.4), 3.0)
        e.tabs((-yb, zb), (yb, zb), [(yb - k / 2, yb + k / 2)], (0, -1), base, lambda q: q[0])
        L = lambda q: (-q[0], q[1])
        T, A, low = W.yz(sa), W.yz(0.0), W.yz(sa, -8.0)
        sp = [(sa - (sa - 4.0), sa - (sa - 4.0 - ls))]            # la lengüeta, a 4 mm de la punta
        e.to(low)
        e.tabs(T, A, sp, (-W.s, W.c), pl, W.u)
        e.tabs(L(A), L(T), [(sa - 4.0 - ls, sa - 4.0)], (W.s, W.c), pl, lambda q: W.u((-q[0], q[1])), left=True)
        e.to(L(low))
        parts.append(e.done(J))
    parts.append(pl)
    mandos = []
    if H.hinge:
        ru, ui = ruddervator(H, W, b, z["size"], "cola_mandos", u0 + 3.0)
        parts.append(ru)
        x1 = H.xh + GAP
        J.append(geo.joint(ru, ru.feat("hinge", "edge", UV([(ui, x1), (H.ye, x1)])), pl, pl.feat("hinge", "edge", UV([(ui, H.xh), (H.ye, H.xh)])), "edge", "bisagra"))
        q = lambda u: {"cuerno": [x1 + 1.0, *W.yz(u, -ARM)], "uv": (u, x1)}
        us = _deep(d) / 2 + (2.0 + W.s * (SERVO[servo_kind(d)][1] + 3.0)) / W.c + 1.0      # lo más al centro que caben los dos sin tocarse
        mandos.append({"id": "ruddervator", "pieza": "ruddervator", "sitios": [q(u) for u in np.arange(max(ui + 5, sa * 0.6), min(H.ye - 8, sa + 34), 3.0)], "lado": "R", "servo": "cuerpo",
                       "reserva": lambda: flat_servo(d, pl, ru, "ruddervator", us, H.le(us + _deep(d) / 2), H.xh, x1, "R"), "eje": [[x1 - 0.5, *W.yz(ui)], [x1 - 0.5, *W.yz(H.ye)]]})
    buy_common(ctx)
    buy(ctx, "Tira de fibra de vidrio de 2 cm, para la unión de la V")
    lamina(ctx, d, S, bi)
    a = round(180 - 2 * abs(S["htail"].roll))
    pasos = [{"key": "cola_v", "title": "Cola en V", "wait": "Epoxi: 30 minutos.", "after": _tras(bi), "dir": (0, 0, 1), "far": (80, 0, 90),
              "text": ["Pega el zócalo sobre los laterales, donde se cortó el rebaje: tiene que quedar paralelo al ala.", "Pega de pie las escuadras de abedul en sus ranuras.",
                       f"Pon las dos chapas sobre las escuadras, sin pegamento: entre las dos quedan {a}°.", "Míralo desde atrás: las dos puntas, a la misma altura. Entonces, pega con epoxi.", "Rellena la unión del centro con epoxi y cúbrela con la tira de fibra."]},
             mandos_paso("cola_v", False, False)]
    info = {"hinge_x": H.xh, "zs": W.za, "t": t, "size": z["size"], "pasos": pasos, "mandos": mandos,
            "figs": [{"title": "Cola en V, vista desde atrás", "note": "Las escuadras de abedul dan el ángulo.", "ids": ["^tail_vee", "^tail_v$", "^tail_base"], "view": "frente"}]}
    for m in mandos:                                            # lo que la varilla tiene que esquivar
        m["_no"] = [p for p in parts if p.id != m["pieza"]]
    return parts, sticks, J, info


def _tubos(kit_or_bi, d, S, b):
    """Dónde van los dos tubos: lo que diga el cuerpo o, si no lo dice, el diseño."""
    q = (kit_or_bi or {}).get("booms") or (kit_or_bi or {}).get("vigas")
    if q:
        return q
    o = d["fuselage"]["booms"]
    w = S["wing"]
    z = o["z"] if o.get("z") is not None else min(float(w.wpoint(min(o["y"] / w.L, 1.0), f, -1)[2]) for f in np.linspace(0.06, 0.8, 12)) - o["d"] / 2 - 2.4
    return {"y": o["y"], "z": z, "d": o["d"], "d_in": o["d"] - 2, "x0": o["x0"], "x1": o["x1"]}


def clamp(pid, b, x, B, plate_, A, E, spans, n, u_of, stage, J):
    """Abrazadera de abedul: agujero para el tubo y un canto recto de A a E (y, z), con lengüetas hacia n, pegado a una chapa."""
    e = Escuadra(pid, f"Abrazadera {pid[-1]} del tubo", b, x, both=True, stage=stage, where="Ensartada en el tubo, debajo de la cola, a los dos lados.",
                 how="Mete el tubo por el agujero antes de pegar nada. Con la cola en su sitio, pégala al tubo con epoxi.")
    r = B["d"] / 2 + 4.5
    e.H = [geo.circle(B["y"], B["z"], B["d"] / 2 + 0.1)]
    e.tabs(A, E, spans, n, plate_, u_of)
    # el resto: la cuerda del canto y medio círculo alrededor del tubo
    C, a0, a1 = np.array([B["y"], B["z"]]), None, None
    f = lambda q: math.atan2(q[1] - C[1], q[0] - C[0])
    a0, a1 = f(np.array(E)), f(np.array(A))
    while a1 < a0:
        a1 += 2 * math.pi
    for g in np.linspace(a0, a1, 14)[2:-2]:
        e.to(C + r * np.array([math.cos(g), math.sin(g)]))
    return e.done(J)


def vinv_check(kit, comp, b, acro):
    d, S = kit.d, kit.SS["htail"]
    C, P, _ = _uve_loads(kit, acro)
    H = Hor(S, hinge_of(d, "htail", "elevator"))
    M = P * S.L / 8                                             # cada chapa va sujeta por las dos puntas: arriba, a la otra; abajo, al tubo
    c = H.xh - H.le(0.0)
    ct = H.xh - H.le(0.82 * S.L)
    z = thick(b, bt.size(d["wing"]["span"]), {"chapa, arriba": (M, c), "chapa, junto al tubo": (M, ct)})
    t, sa = geo.t_nom(b, z["size"]), 34.0
    n = 2
    use = {"escuadras de abedul": bc.rect_bend(M, 3.0, 14.0, "birch", n), "lengüetas de las escuadras": tabs_glue(M, n, sa - 10.0, 12.0, t, sa),
           "abrazaderas al tubo": tabs_glue(M / 2, n, 12.0, 8.0, t, 20.0)}
    z["use"].update(use)
    w = max(z["use"], key=z["use"].get)
    z.update(sa=sa, n=n, C=C, bad=z["bad"] or (("cola", round(z["use"][w], 2)) if z["use"][w] > 1 else None))
    return z


def vinv_build(d, b, S, F, bi, ctx):
    z, J, parts, sticks = ctx["comp"].z, [], [], []
    H, t = Hor(S["htail"], hinge_of(d, "htail", "elevator")), geo.t_real(b, "balsa", z["size"])
    B, tb, sa = _tubos(bi, d, S, b), geo.t_real(b, "birch", 3), z["sa"]
    W0 = Uve(S["htail"], 0.0)
    rise = B["d"] / 2 + 5.0                                     # la cara de abajo pasa a 5 mm del tubo
    W = Uve(S["htail"], B["z"] + rise / W0.c - B["y"] * W0.s / W0.c)      # za + s·u − … : altura a la que la recta de la chapa queda `rise` por encima del tubo
    ub, wide = W.u((B["y"], B["z"])), B["d"] / 2 + 9.0             # el tubo, a lo largo de la chapa
    H = _ancho(H, ub + wide, 0.82)                              # la punta, cuadrada: ahí van las abrazaderas
    H.ye = ub - B["d"] / 2 - 5.0                                 # el mando acaba antes del tubo
    pl = plate("tail_v", "Chapa de la cola en V", "htail", z["size"], b, H.fixed(0.05, ye=H.L), W.M, both=True, stage="cola_v", where="De cada tubo al centro, donde se juntan arriba.",
               how="Baja a escuadra sobre las lengüetas de las escuadras y de las abrazaderas.")
    x_top = min(H.xh - 4.0 - tb, B["x1"] - 3.0 - tb)
    ls = 12.0
    L = lambda q: (-q[0], q[1])
    X = [H.le(sa) + 4.0, H.xh - 4.0 - tb]
    for i, x in enumerate(X, start=1):
        e = Escuadra(f"tail_vee_{i}", f"Escuadra {i} de la cola en V", b, x, stage="cola_v", where="Arriba, por dentro del ángulo.", how="Entra en las dos chapas y las sujeta con su ángulo. Pégala con epoxi.")
        T, A, low = W.yz(sa), W.yz(0.0), W.yz(sa, -7.0)
        kz = W.yz(0.0, -14.0 * 1.0)[1]
        e.to((0.0, kz - 0.0), low)
        e.tabs(T, A, [(4.0, 4.0 + ls)], (-W.s, W.c), pl, W.u)
        e.tabs(L(A), L(T), [(sa - 4.0 - ls, sa - 4.0)], (W.s, W.c), pl, lambda q: W.u((-q[0], q[1])), left=True)
        e.to(L(low))
        parts.append(e.done(J))
    top = ub + wide - 3.0
    lo = min(H.le(top) + 4.0, x_top - 14.0)
    for i, x in enumerate((lo, x_top), start=1):
        a, e_ = top, ub - wide
        sp = [(a - (ub - 3.0) + 0.0, a - (e_ + 3.0))] + ([(2.5, a - ub - 3.0)] if a - ub - 5.5 >= 5 else [])
        parts.append(clamp(f"tail_clamp_{i}", b, x, B, pl, W.yz(a), W.yz(e_), sp, (-W.s, W.c), W.u, "cola_v", J))
    parts.append(pl)
    mandos, box = [], []
    if H.hinge:
        ru, ui = ruddervator(H, W, b, z["size"], "cola_mandos", 4.0)
        parts.append(ru)
        x1 = H.xh + GAP
        J.append(geo.joint(ru, ru.feat("hinge", "edge", UV([(ui, x1), (H.ye, x1)])), pl, pl.feat("hinge", "edge", UV([(ui, H.xh), (H.ye, H.xh)])), "edge", "bisagra"))
        us = 0.42 * H.ye
        mandos.append(flat_servo(d, pl, ru, "ruddervator", us, H.le(us), H.xh, x1, "R"))
    buy_common(ctx)
    buy(ctx, "Tira de fibra de vidrio de 2 cm, para la unión de la V")
    lamina(ctx, d, S, bi)
    pasos = [{"key": "cola_v", "title": "Cola en V invertida", "wait": "Epoxi: 30 minutos.", "after": _tras(bi), "dir": (0, 0, 1), "far": (80, 0, 90),
              "text": ["Ensarta las cuatro abrazaderas en los tubos, sin pegamento.", "Une las dos chapas por arriba con las escuadras de abedul y epoxi, y rellena el ángulo.", "Bájalas sobre las lengüetas de las abrazaderas.",
                       "Míralo desde atrás y desde arriba: los dos tubos paralelos y la cola a escuadra. Entonces, pega las abrazaderas a los tubos."]},
             mandos_paso("cola_v", False, False, ["Los servos van pegados encima de las chapas. Pasa sus cables por dentro de los tubos."])]
    info = {"hinge_x": H.xh, "zs": W.za, "t": t, "size": z["size"], "pasos": pasos, "mandos": mandos,
            "figs": [{"title": "Cola en V invertida, vista desde atrás", "note": "Las abrazaderas llevan el tubo; las escuadras, el ángulo.", "ids": ["^tail_vee", "^tail_v$", "^tail_clamp"], "view": "frente"}]}
    for m in mandos:                                            # lo que la varilla tiene que esquivar
        m["_no"] = [p for p in parts if p.id != m["pieza"]]
    return parts, sticks, J, info


def _deep(d):
    return SERVO[servo_kind(d)][3] + SERVO[servo_kind(d)][4] - 4.0


def flat_servo(d, p, ctrl, mid, u, x_le, xh, x1, lado, face=1, x=None, dy=0.0, skip=0.0, at=None):
    """Servo tumbado y pegado sobre la cara de una chapa, con su varilla recta hacia atrás hasta un cuerno en el mando. Marca su huella en la chapa."""
    ln, wd, ears, under, over = SERVO[servo_kind(d)]
    deep = under + over - 4.0                                   # tumbado: de alto lleva su ancho y a lo ancho su fondo
    xc = x if x is not None else x_le + 4.0 + ln / 2             # lo más adelante que cabe: así la varilla no queda demasiado corta
    M, t = p.place[0][1], p.tr
    n0 = t if face > 0 else 0.0
    for k in (1, -1) if lado == "R" and not p.mirror else (1,):      # (una chapa de una pieza lleva los dos servos: las dos huellas)
        p.mark(UV([(k * (u - deep / 2), xc - ln / 2), (k * (u + deep / 2), xc - ln / 2), (k * (u + deep / 2), xc + ln / 2), (k * (u - deep / 2), xc + ln / 2)]), True)
    box = geo.Bar(lap(M, [(u, -(xc - ln / 2), n0 + face * wd / 2), (u, -(xc + ln / 2), n0 + face * wd / 2)]), deep, wd, wide=M[:3, 2], both=p.mirror)
    ua = u + deep / 2 + 2.0 + dy
    x1 = at(ua) if at else x1
    h = wd / 2 + ARM
    arm = lap(M, [(ua, -(xc + ln / 2 - 6.0), n0 + face * h)])[0]
    horn = lap(M, [(ua, -(x1 + 1.0), n0 + face * h)])[0]
    G = {"tipo": TIPO[servo_kind(d)], "pose": "flat", "o": lap(M, [(u - deep / 2, -xc, n0 + face * wd / 2)])[0], "u": -M[:3, 1], "w": M[:3, 0]}
    return {"id": mid, "pieza": ctrl.id, "sitios": [{"cuerno": horn.tolist(), "uv": (ua, x1 + skip)}], "lado": lado, "eje": None, "servo": {"en": p.id, "marco": G, "brazo": arm.tolist(), "caja": box, "eje": lap(M, [(ua, -(xc + ln / 2 - 6.0), n0 + face * wd / 2)])[0].tolist()}}


# ------------------------------------------------------------------------------------------------------------ dos derivas con un estabilizador: sobre el cuerpo o sobre dos vigas
def _dos(d, SS):
    """(¿las derivas cruzan la punta?, ¿va sobre vigas?, inclinación hacia fuera en grados)."""
    return (d["tail"]["type"] == "h", bool((d["fuselage"].get("booms") or {}).get("on")), -float(SS["vtail"].roll))


def _dos_geo(d, SS, b, ts, tf, B=None):
    """Medidas en común de `check` y `build`: por dónde pisa cada deriva el estabilizador."""
    tip, vig, cant = _dos(d, SS)
    H, V = Hor(SS["htail"], hinge_of(d, "htail", "elevator")), Ver(SS["vtail"], hinge_of(d, "vtail", "rudder"))
    y0 = float(B["y"] if vig and B and not tip else SS["vtail"].y0)      # (en H sobre dos vigas, las derivas van en las puntas, por fuera de los tubos)
    if tip:
        y0 = min(y0, H.S.L)
    elif not vig:
        y0 = min(y0, H.S.L - 6.0)
    ze = (float(H.S.z0) - V.z0) if tip else 0.0                   # altura del estabilizador, medida desde el pie de la deriva
    if tip:                                                     # donde se cruzan tienen que pisarse un tramo: si en el dibujo no llega, la deriva se corre a lo largo, lo justo
        zv, best = V.z0 + ze, (-1e9, 0.0)
        need = 15.5 + min(24.0, 0.4 * min((V.hx(zv) if V.fr else V.te(zv)) - V.le(zv), H.xh - H.le(y0)))
        for k in range(0, 161):
            V.dx = float((k + 1) // 2 * (1 if k % 2 else -1))
            x0, x1 = _over(H, V, y0, ze, tip)
            best = max(best, (min(x1 - x0, need), -abs(V.dx), V.dx))
            if x1 - x0 >= need:
                break
        V.dx = best[-1]
    return tip, vig, cant, H, V, y0, ze


def doble_check(kit, comp, b, acro):
    d, SS, C = kit.d, kit.SS, load(kit, acro)
    n0 = bt.size(d["wing"]["span"])
    t0 = geo.t_nom(b, n0)
    tip, vig, cant, H, V, y0, ze = _dos_geo(d, SS, b, t0, t0)
    hu = V.S.L - ze if tip else V.S.L
    Mf = 0.3 * C * 0.45 * hu                                     # la mitad de lo de lado en cada deriva
    cs = H.xh - H.le(0.0)
    Ms = C * 2 * y0 / 8 if vig else C / 2 * 0.45 * H.S.L         # entre dos vigas, apoyado en las puntas
    zv = V.z0 + ze
    cf = (V.hx(zv) if V.fr else V.te(zv)) - V.le(zv)
    cy = H.xh - H.le(y0)
    ln = min(24.0, 0.4 * min(cf, cy)) if tip else 0.0
    zs = thick(b, n0, {"estabilizador": (max(Ms, Mf), cs), "estabilizador, junto a la deriva": (Mf, cy)})
    zf = thick(b, max(n0, 3), {"derivas": (Mf, max(cf - ln, 5.0))})
    t = geo.t_nom(b, min(zs["size"], zf["size"]))
    arm = min(24.0, 0.3 * hu, 0.5 * y0)               # (más altas estorbarían a la varilla del timón)
    x0, x1 = _over(H, V, y0, ze, tip, arm)
    n = 2
    while n < 4 and tabs_glue(Mf, n, arm - 9.0, 11.0, t, arm) > 1 and (n + 1) * 14 < x1 - x0:
        n += 1
    use = {"lengüetas de las escuadras": tabs_glue(Mf, n, arm - 9.0, 11.0, t, arm), "escuadras de abedul": bc.rect_bend(Mf, 3.0, 0.45 * arm, "birch", n)}
    if vig:
        q = d["fuselage"]["booms"]
        use["abrazaderas al tubo"] = bc.glued(Mf / (0.67 * q["d"]), math.pi / 4 * q["d"] * 3.0 * 2)      # el vuelco de la deriva lo llevan dos abrazaderas pegadas al tubo
    z = {"size_h": zs["size"], "rods_h": zs["rods"][0], "size": zf["size"], "rods_fin": zf["rods"][0], "use": {**zs["use"], **zf["use"], **use}, "n": n, "arm": arm, "ln": ln, "C": C}
    w = max(z["use"], key=z["use"].get)
    z["bad"] = zs["bad"] or zf["bad"] or (("cola", round(z["use"][w], 2)) if z["use"][w] > 1 else None)
    if tip and x1 - x0 < 14 + ln:                               # la lengüeta, lo larga que deje el sitio de las escuadras
        z["ln"] = ln = max(x1 - x0 - 14.5, 0.0)
    if x1 - x0 < 14 + max(ln, 8.0 if tip else 0.0):
        z["bad"] = z["bad"] or ("cola", round(x1 - x0))
    return z


def _over(H, V, y0, ze, tip, arm=26.0):
    """Tramo de X donde la deriva y la parte fija del estabilizador se pisan."""
    z = V.z0 + ze
    b = V.hx if V.fr else V.te
    return max(H.le(y0) + 4.0, V.le(z + arm) + 3.0), min(H.xh - 4.0, min(b(z), b(z + arm)) - 4.0)


def doble_build(d, b, S, F, bi, ctx):
    z, J, parts, sticks, tris, mandos = ctx["comp"].z, [], [], [], [], []
    ts, tf = geo.t_real(b, "balsa", z["size_h"]), geo.t_real(b, "balsa", z["size"])
    B = _tubos(bi, d, S, b) if (d["fuselage"].get("booms") or {}).get("on") else None
    tip, vig, cant, H, V, y0, ze = _dos_geo(d, S, b, ts, tf, B)
    a = math.radians(cant)
    tb = geo.t_real(b, "birch", 3)
    if abs(V.dx) >= 2:
        ctx["warn"]("info", f"Las dos derivas van {geo.num(round(abs(V.dx)))} mm más {'atrás' if V.dx > 0 else 'adelante'} que en el dibujo, para que agarren bien en el estabilizador.")
    if vig:
        zs = B["z"] + B["d"] / 2 + 4.5
        L = y0 - tf / 2 if tip else y0 + max(B["d"] / 2 + 7.0, tf / 2 + 6)
        H = _ancho(H, L)
    else:
        K = Caja(bi)
        zs = K.zs
        L = y0 - tf / 2 if tip else H.S.L
        if tip:
            H = _ancho(H, L)
    zt = zs + ts
    # --- la deriva: O = esquina de fuera de su pie; hacia arriba, inclinada `cant` hacia fuera; el grueso, hacia dentro
    if tip:
        FM = geo.frame((0, y0 + tf / 2, zs - ze), (0, 0, 1), (-1, 0, 0))
        uz = V.z0
    else:
        FM = geo.frame((0, y0 + tf / 2, zt), (0, math.sin(a), math.cos(a)), (-1, 0, 0))
        uz = V.z0
    f = lambda u: uz + u                                        # u de la chapa → z del diseño (a lo largo de la deriva)
    hu = V.S.L
    LF = LIFT if not tip else 0.0
    U = sorted({0.0, *(q for q in (hu,))})
    xh = lambda u: V.hx(f(u)) if V.fr else V.te(f(u))
    P = [(0.0, V.le(f(0.0)))] + [(u, V.le(f(u))) for u in U[1:]] + [(u, xh(u)) for u in U[::-1] if u >= LF]
    P += [(LF, xh(LF)), (0.0, xh(LF))] if LF else []
    if not tip:                                                 # por delante del estabilizador no hay dónde pisar: el pie empieza en él
        xa = max(V.le(f(0.0)), H.le(y0) + 1.0)
        k = next((u for u in np.linspace(0, hu, 300) if V.le(f(u)) >= xa), 0.0)
        P = ([(0.0, xa), (float(k), xa)] if k > 0.3 else [(0.0, xa)]) + P[1:]
    fin = plate("tail_fin", "Deriva", "vtail", z["size"], b, P, FM, both=True, stage="cola_derivas", where="Una a cada lado, en la punta del estabilizador." if tip else "Una a cada lado, de pie sobre el estabilizador.",
                how="Entra a escuadra en las lengüetas de las escuadras de abedul. Pégala con epoxi." + (f" Va inclinada {geo.num(round(cant))}° hacia fuera." if cant > 1 else ""))
    # --- estabilizador
    ye = H.ye
    cr = V.te(f(LF)) - V.hx(f(LF)) if V.fr else 0.0
    if V.fr and (tip or vig or cant < 1 and V.te(f(max(ze, LF))) > H.xh and H.te(y0) > H.xh):      # que el timón, girado hacia dentro, no toque el elevador
        ye = min(ye, y0 - tf / 2 - math.sin(SWING) * (V.te(f(max(ze, LF))) - V.hx(f(max(ze, LF)))) - 4.0)
    x0, x1 = _over(H, V, y0, ze, tip, z["arm"])
    ln, cm = z["ln"], (x0 + x1) / 2
    ends = [(L, cm - ln / 2), (L + tf, cm - ln / 2), (L + tf, cm + ln / 2), (L, cm + ln / 2)] if tip else []
    le = lambda u: H.le(min(u, H.S.L))
    R_ = [(0.0, H.le(0.0))] + [(u, H.le(u)) for u in H.ys[1:]] + ends
    xe = H.xh
    if tip or not H.hinge or L - ye - END < 6 or vig and V.fr and V.hx(f(LF)) < H.xh:
        R_ += [(L, xe), (0.0, xe)]
        ye = min(ye, L)
    else:
        R_ += [(L, H.te(L)), (ye + END, H.te(ye + END)), (ye + END, xe), (0.0, xe)]
    if tip and V.fr and V.hx(f(ze)) - 2.0 < xe:                  # la esquina de atrás, a bisel: por ahí pasa el timón al girar
        xr = V.hx(f(ze)) - 2.0
        i = R_.index((L, xe))
        R_[i:i + 1] = [(L, xr), (L - (xe - xr) * math.tan(SWING) - 4.0, xe)]
        ye = min(ye, R_[i + 1][0] - 0.5)
    st = plate("htail", "Estabilizador", "htail", z["size_h"], b, R_ + [(-u, x) for u, x in R_[::-1][1:-1]], geo.frame((0, 0, zs), (0, 1, 0), (-1, 0, 0)), stage="cola_stab",
               where="Encima de los dos tubos, a escuadra con ellos." if vig else "Detrás, tumbado sobre los laterales y a escuadra con el ala.", how="Mide de cada punta a la misma cuaderna del morro: las dos medidas tienen que ser iguales.")
    if not vig:
        K.seat(st, J)
    # --- lengüeta de la punta, que cruza la deriva
    if tip:
        w = geo.slot_w(b, "balsa", ts, 0.0, z["size"])
        Q = geo.rect(ze + ts / 2 - w / 2, -cm - ln / 2 - 0.1, ze + ts / 2 + w / 2, -cm + ln / 2 + 0.1)
        fin.hole(Q)
        J.append(geo.joint(st, st.feat("tip", "tab", UV([(L, cm - ln / 2), (L + tf, cm - ln / 2), (L + tf, cm + ln / 2), (L, cm + ln / 2)]), ln, tf), fin, fin.feat("stab", "slot", Q, w, tf), "tab", "epoxi"))
    # --- escuadras por dentro: del estabilizador a la deriva
    n, arm = z["n"], z["arm"]
    sp0 = [(cm - ln / 2 - 2.0, cm + ln / 2 + 2.0)] if tip else []
    X = free_spots(x0, x1, tb, n, sp0)
    Pin = np.array([y0 + tf / 2, zt - (0 if not tip else 0)]) if not tip else np.array([y0 + tf / 2, zt])
    Uf, Nf = np.array([math.sin(a), math.cos(a)]), np.array([math.cos(a), -math.sin(a)])      # a lo largo de la deriva y hacia fuera
    if not tip:
        Pin = np.array([y0 + tf / 2, zt]) - Nf * tf               # esquina de dentro del pie
    else:
        Pin = Pin - np.array([tf, 0.0])
    cor = Pin + Uf * ((zt - Pin[1]) / Uf[1])
    uo = lambda q: (q[0] - (y0 + tf / 2)) * Uf[0] + (q[1] - FM[2, 3]) * Uf[1]
    for i, x in enumerate(X, start=1):
        e = Escuadra(f"tail_corner_{i}", f"Escuadra {i} de la deriva", b, x, both=True, stage="cola_derivas", where="En el ángulo de dentro, entre el estabilizador y la deriva.",
                     how="Una lengüeta entra en el estabilizador y la otra en la deriva: da el ángulo.")
        lt = min(11.0, arm - 12.0)
        A, C2, E = np.array([cor[0] - arm, zt]), cor, cor + Uf * arm
        e.to(A + (0, 5.0))
        e.tabs(A, C2 - (2.0, 0), [(4.0, 4.0 + lt)], (0, -1), st, lambda q: q[0])
        e.tabs(C2 + Uf * 2.0, E, [(arm - 6.0 - lt, arm - 6.0)], Nf, fin, uo)
        e.to(E - Nf * 5.0)
        parts.append(e.done(J))
    if vig:                                                     # --- abrazaderas a los tubos
        xb = min(H.xh - 4.0 - tb, B["x1"] - 3.0 - tb)
        w = B["d"] / 2 + 6.0
        in_ = tf / 2 + 0.0
        no = [(x - 5.0, x + tb + 5.0) for x in X]
        Xc = free_spots(H.le(L) + 4.0, xb + tb, tb, 2, no)
        for i, x in enumerate(Xc, start=1):
            sp = [(2.0, w - tf / 2 - 1.0), (w + tf / 2 + 1.0, 2 * w - 2.0)]
            parts.append(clamp(f"tail_clamp_{i}", b, x, B, st, (B["y"] + w, zs), (B["y"] - w, zs), sp, (0, 1), lambda q: q[0], "cola_stab", J))
    parts += [st, fin]
    q = tri("tail_tri", "Triángulo del pie de la deriva", b, (X[0] + tb + 0.4, *cor), (X[-1] - 0.4, *cor), -1, "cola_derivas", True, s=8.0)
    if len(X) == 2 and not tip and cant < 1:
        sticks.append(q)
        tris.append(q)
    # --- mandos
    if H.hinge:
        el, yi = elevator(H, S, b, z["size_h"], st.place[0][1], 4.0, st, J, sticks, "cola_mandos", ye=ye)
        parts.append(el)
        lt = 5.0 if b["units"] == "mm" else 4.8
        if vig:
            mandos.append(flat_servo(d, st, el, "elevator", 0.0, H.le(_deep(d) / 2), H.xh, H.xh + GAP, "", dy=max(0.0, yi(H.xh + GAP + lt + 14) - SERVO[servo_kind(d)][3] / 2 - 2), skip=lt + 1))
        else:
            hb = float(bi["half"](bi["X1"]))
            q = lambda u: {"cuerno": [H.xh + GAP + 1.0, u, zs - ARM], "uv": (u, H.xh + GAP + lt + 1)}
            u0 = yi(H.xh + GAP + lt + 14) + 2.5
            mandos.append({"id": "elevator", "pieza": "elevator", "sitios": [q(u) for u in np.arange(max(hb + 6, u0), max(hb + 30, u0 + 10), 3.0)], "lado": "", "servo": "cuerpo", "sy": 1,
                           "reserva": lambda: flat_servo(d, st, el, "elevator", 0.0, H.le(_deep(d) / 2), H.xh, H.xh + GAP, "", dy=max(0.0, yi(H.xh + GAP + lt + 14) - SERVO[servo_kind(d)][3] / 2 - 2), skip=lt + 1),
                           "eje": [[H.xh + 0.5, 0, zt], [H.xh + 0.5, 40, zt]]})
    if V.fr:
        P = [(u, xh(u) + GAP) for u in sorted({LF, hu})] + [(u, V.te(f(u))) for u in sorted({LF, hu}, reverse=True)]
        ru = plate("rudder", "Timón", "ctrl", z["size"], b, P, FM, both=True, stage="cola_mandos", where="Detrás de cada deriva.", how="Va con cinta de tela, para que se mueva.")
        parts.append(ru)
        e = [(LF, xh(LF)), (hu, xh(hu))]
        J.append(geo.joint(ru, ru.feat("hinge", "edge", UV([(u, x + GAP) for u, x in e])), fin, fin.feat("hinge", "edge", UV(e)), "edge", "bisagra"))
        sv = SERVO[servo_kind(d)]
        deep = sv[3] + sv[4] - 4.0
        u = cor[0] - arm - 3.0 - deep / 2                        # el servo, tumbado al lado de las escuadras; el cuerno sale del timón hacia dentro
        uh = (zt - FM[2, 3]) / Uf[1] + sv[1] / 2 + ARM
        q = flat_servo(d, st, ru, "rudder", u, H.le(u + deep / 2), min(H.xh, xh(LF)), 0.0, "R")
        ph = lap(FM, [(uh, -(xh(uh) + GAP + 1.0), tf + ARM)])[0]
        q["sitios"] = [{"cuerno": ph.tolist(), "uv": (uh, xh(uh) + GAP)}]
        mandos.append(q)
    embed(b, st, z["rods_h"], (0, -H.le(0.3 * L) - 6, -H.xh + 6), 0.55 * L, [], sticks, J)
    embed(b, fin, z["rods_fin"], (0, -x0 - 4, -x1 + 4), 0.6 * hu, [], sticks, J, half=True)
    buy_common(ctx, tris)
    lamina(ctx, d, S, bi)
    pasos = [{"key": "cola_stab", "title": "Cola: el estabilizador", "wait": "Cola blanca: 1 hora.", "after": _tras(bi), "dir": (0, 0, 1), "far": (80, 0, 40),
              "text": (["Ensarta las abrazaderas en los tubos, sin pegamento, y baja el estabilizador sobre sus lengüetas.", "Los dos tubos, paralelos; el estabilizador, a escuadra con ellos. Entonces, pega las abrazaderas a los tubos con epoxi."] if vig else
                       ["Pega el estabilizador en su asiento.", "Mira el avión desde atrás: tiene que quedar paralelo al ala."])},
             {"key": "cola_derivas", "title": "Cola: las dos derivas", "wait": "Epoxi: 30 minutos.", "after": "cola_stab", "dir": (0, 1, 0) if tip else (0, 0, 1), "far": (40, 90, 40) if tip else (60, 40, 110),
              "text": ["Pega de pie las escuadras de abedul en las ranuras del estabilizador.", "Arrima cada deriva hasta que entren las lengüetas." if tip or cant > 1 else "Pon cada deriva de pie y métela en las lengüetas.",
                       f"Las dos van inclinadas {geo.num(round(cant))}° hacia fuera: el ángulo lo dan las escuadras." if cant > 1 else "Comprueba la escuadra: 90° con el estabilizador.", "Pega con epoxi y repasa el ángulo con un cordón por los dos lados."]},
             mandos_paso("cola_derivas", bool(H.hinge), bool(V.fr), ["Los servos de los timones van tumbados y pegados sobre el estabilizador."] if V.fr else [])]
    info = {"hinge_x": H.xh, "zs": zs, "t": ts, "size": z["size"], "pasos": pasos, "mandos": mandos,
            "figs": [{"title": "Cola, vista desde atrás", "note": "Las escuadras de abedul entran en las ranuras de las chapas.", "ids": ["^tail_corner", "^tail_fin$", "^htail$", "^tail_clamp"], "view": "frente"}]}
    for m in mandos:                                            # lo que la varilla tiene que esquivar
        m["_no"] = [p for p in parts if p.id != m["pieza"]]
    return parts, sticks, J, info


vigas_check, vigas_build = doble_check, doble_build


# ------------------------------------------------------------------------------------------------------------ la cola normal (un estabilizador y una deriva) sobre dos vigas
def una_check(kit, comp, b, acro):
    """El estabilizador va de tubo a tubo y sigue por fuera; la deriva, en el medio."""
    d, S, C = kit.d, kit.SS, load(kit, acro)
    one = d["fuselage"].get("kind") == "pod_boom"                 # un solo tubo, por el centro
    L, q = bt.Chapa(d, S, b), d["fuselage"]["boom" if one else "booms"]
    y, D = 0.0 if one else float(q["y"]), float(q["d"])
    h, v = S["htail"], S["vtail"]
    Mf = 0.6 * C * 0.45 * v.L
    z = thick(b, bt.size(d["wing"]["span"]), {"estabilizador": (max(C * 2 * y / 8, C / 2 * 0.45 * max(h.L - y, 0.0), Mf / 2), L.xh - h.xle(0.0)), "deriva": (Mf, (L.fr or 1.0) * v.cr)})
    use = z["use"]
    if one:                                                     # el vuelco de la deriva y del estabilizador lo llevan las abrazaderas, pegadas alrededor del tubo
        turn = lambda n: bc.glued((Mf + 0.25 * C / 2 * 0.45 * h.L) / (D / 2), math.pi * D * 3.0 * n)
        z["n"] = next((n for n in (3, 4, 5) if turn(n) <= 1), 5)
        use["abrazaderas al tubo"] = turn(z["n"])
    else:
        use["abrazaderas al tubo"] = bc.glued(C / 2 + Mf / (2 * y), math.pi / 2 * D * 3.0 * 2)
    w = max(use, key=use.get)
    z["bad"] = z["bad"] or (("cola", round(use[w], 2)) if use[w] > 1 else ("cola", round(h.L)) if h.L < y + D / 2 + 12 else None)      # (la cola tiene que pasar de un tubo al otro)
    return z


def abrazadera(pid, b, x, B, st, w, zs, t, J):
    """Abrazadera de abedul para un tubo que va por el centro: una pieza entera, con dos lengüetas hacia el estabilizador, una a cada lado de la deriva."""
    e = Escuadra(pid, f"Abrazadera {pid[-1]} del tubo", b, x, stage="cola_stab", where="Ensartada en el tubo, debajo de la cola.", how="Mete el tubo por el agujero antes de pegar nada. Con la cola en su sitio, pégala al tubo con epoxi.")
    e.H = [geo.circle(0.0, B["z"], B["d"] / 2 + 0.1)]
    g = t / 2 + 2.5
    e.tabs((w, zs), (-w, zs), [(2.0, w - g), (w + g, 2 * w - 2.0)], (0, 1), st, lambda q: q[0])
    r = B["d"] / 2 + 4.5
    e.to(*[(r * math.cos(a), B["z"] + r * math.sin(a)) for a in np.linspace(math.pi, 2 * math.pi, 14)])
    return e.done(J)


def una_build(d, b, S, F, bi, ctx):
    """La chapa de siempre (balsa_tail), apoyada en abrazaderas en lugar de en los laterales, con sus dos servos pegados a ella."""
    B, tb = _tubos(bi, d, S, b), geo.t_real(b, "birch", 3)
    zs, no = B["z"] + B["d"] / 2 + 4.5, geo.BPart("sin_cuerpo", "", "side", "balsa", 3, b, geo.rect(0, 0, 10, 10))
    no.feat("tail", "edge", [(0, 0), (10, 0)])
    L = bt.Chapa(d, S, b, ctx["comp"].z["size"])
    of, one = lambda v: lambda x: v + 0 * np.asarray(x, float), B.get("sides") == 1
    P, K, J, i = bt.build(d, b, S, F, dict(bi, zs=zs, x_h=L.x_h, X1=L.xh - 3.0, x_last=L.xh, half=of(10.0), inner=of(100.0), lon=of(0.0), ztop=of(-999.0), formers=[], turbina=one or None, _side=no), ctx)      # (con el tubo justo debajo, la lengüeta de la deriva no asoma)
    by = {p.id: p for p in P}
    st, fin = by["htail"], by["vtail"]
    J = [j for j in J if no.id not in (j["a"]["part"], j["b"]["part"])]
    st.feats[:] = [f for f in st.feats if f.id != "seat"]
    st.where, st.b_, fin.b_ = "Encima del tubo, a escuadra con él." if one else "Encima de los dos tubos, a escuadra con ellos.", b, b
    w = B["d"] / 2 + (12.0 if one else 6.0)
    xb = min(L.xh - 4.0 - tb, B["x1"] - 3.0 - tb)
    Xc = free_spots(max(L.h_le(B["y"] + w), L.h_le(B["y"] - w)) + 4.0, xb + tb, tb, ctx["comp"].z["n"] if one else 2, [])
    C = [abrazadera(f"tail_clamp_{k}", b, x, B, st, w, zs, i["t"], J) for k, x in enumerate(Xc, start=1)] if one else [clamp(f"tail_clamp_{k}", b, x, B, st, (B["y"] + w, zs), (B["y"] - w, zs), [(2.0, w - 2.0), (w + 2.0, 2 * w - 2.0)], (0, 1), lambda q: q[0], "cola_stab", J) for k, x in enumerate(Xc, start=1)]
    st.stage = "cola_stab"
    for q in [by[k] for k in ("elevator", "rudder") if k in by] + K:
        q.stage = "cola_mandos"
    M = []
    for m in i.get("mandos") or []:
        q = m["reserva"]()
        q["_no"] = [p for p in P if p.id != q["pieza"]]
        M.append(q)
    has = [k for k in ("elevator", "rudder") if k in by]
    pasos = [{"key": "cola_stab", "title": "Cola: el estabilizador", "wait": "Cola blanca: 1 hora.", "after": _tras(bi), "dir": (0, 0, 1), "far": (80, 0, 40),
              "text": ["Ensarta las abrazaderas en el tubo, sin pegamento, y baja el estabilizador sobre sus lengüetas.", "Míralo desde atrás: paralelo al ala. Desde arriba: a escuadra con el tubo. Entonces, pega las abrazaderas al tubo con epoxi."] if one else
                      ["Ensarta las abrazaderas en los tubos, sin pegamento, y baja el estabilizador sobre sus lengüetas.", "Los dos tubos, paralelos; el estabilizador, a escuadra con ellos. Entonces, pega las abrazaderas a los tubos con epoxi."]}]
    if has:
        pasos.append(mandos_paso("fin", "elevator" in has, "rudder" in has, ["Los servos van pegados sobre las chapas de la cola. Pasa sus cables por dentro del tubo." if one else "Los servos van pegados sobre las chapas de la cola. Pasa sus cables por dentro de los tubos."]))
    return C + P, K, J, dict(i, mandos=M, pasos=pasos, figs=[{"title": "Cola, vista desde atrás", "note": "Las lengüetas de las abrazaderas entran en el estabilizador.", "ids": ["^tail_clamp", "^vtail$", "^htail$"], "view": "frente"}])


def una_needs(kit, comp, b):
    """`tubo`: hasta dónde llegan los tubos. Se quedan antes de la bisagra: el elevador baja por ahí."""
    return dict(ala_needs(kit, comp, b), tubo=bt.Chapa(kit.d, kit.SS, b).xh - 2.0)


def _ancho(H, L, cap=1.0):
    """La misma planta, pero de media envergadura L (recortada, o alargada siguiendo recta más allá de su punta). cap = desde qué parte de la punta la cuerda ya no se estrecha."""
    import copy
    q = copy.copy(H)
    q.L, q.ys = float(L), sorted({0.0, *(y for y in H.ys if y < L - 0.5), float(L)})
    q.ye, q.cap = min(H.ye, L), cap
    return q


# ------------------------------------------------------------------------------------------------------------ derivas sobre el ala: una en cada mitad (canard) o una en el centro del ala de atrás (tándem)
def _host(kit):
    """El ala que las lleva y la Y de la cara donde se pegan: la de fuera de una costilla, o el centro."""
    S = kit.SS["vtail"]
    if S.twin:
        return kit.wing("wing"), float(min(S.y0, kit.SS["wing"].L * 0.96))
    return kit.wing("wing2") or kit.wing("wing"), 0.0


def ala_stations(kit, comp, b):
    c, y = _host(kit)
    return {c.key: [y]} if y else {}


def ala_check(kit, comp, b, acro):
    d, C = kit.d, load(kit, acro)
    c, y0 = _host(kit)
    W, V = kit.SS[c.key], Ver(kit.SS["vtail"], hinge_of(d, "vtail", "rudder"))
    n = 2 if y0 else 1
    M = 0.6 * C / n * 0.45 * V.S.L
    k = min(y0 / W.L, 1.0)
    x0, x1 = max(V.le(V.z0), W.xle(k)), min(V.hx(V.z0) if V.fr else V.te(V.z0), W.xle(k) + W.chord(k))
    z = thick(b, bt.size(d["wing"]["span"]), {"deriva": (M, max(x1 - x0, 5.0))})
    t = geo.t_nom(b, z["size"])
    if y0:
        dt = min(10.0, 0.6 * W.thick_at(k, 0.4))
        z["use"]["lengüeta pegada a la costilla"] = bc.glued(M / (0.67 * dt), 0.28 * W.chord(k) * dt, "balsa")
        z["dt"] = dt
    else:
        z["use"]["pie, cola de los triángulos"] = bc.glued(M / (TRI + t), TRI * 0.6 * (x1 - x0), "balsa")
    w = max(z["use"], key=z["use"].get)
    z["bad"] = z["bad"] or (("cola", round(z["use"][w], 2)) if z["use"][w] > 1 else None)
    return z


def ala_build(d, b, S, F, bi, ctx):
    kit, z, J, parts, sticks, tris, mandos = ctx["kit"], ctx["comp"].z, [], [], [], [], []
    c, y0 = _host(kit)
    if y0 > 0:                                                  # la cara de fuera de la costilla, donde de verdad ha quedado
        i = int(np.argmin([abs(s * c.info["panel"].cos - y0) for s in c.info["stations"]]))
        Y = lambda q, f: f(float(f(geo.at(q.place[0][1], np.c_[q.out, np.full(len(q.out), w)])[:, 1])) for w in (0.0, q.tr))
        while i + 1 < len(c.info["ribs"]) and c.info["ribs"][i + 1].place and Y(c.info["ribs"][i + 1], min) < y0 + geo.t_real(b, "balsa", z["size"]) + 1.5:
            i, y0 = i + 1, Y(c.info["ribs"][i + 1], max) + 0.05      # (otra costilla justo detrás: la deriva, por fuera de ésa)
        r = c.info["ribs"][i]
        y0 = max(y0, float(geo.at(r.place[0][1], np.c_[r.out, np.zeros(len(r.out))])[:, 1].max()) + 0.05, float(geo.at(r.place[0][1], np.c_[r.out, np.full(len(r.out), r.tr)])[:, 1].max()) + 0.05) if kit.wing("wing").id == "peine" else y0
    wi, W, V, t = c.info, S[c.key], Ver(S["vtail"], hinge_of(d, "vtail", "rudder")), geo.t_real(b, "balsa", z["size"])
    both = y0 > 0
    skin = 0.05
    face = lambda x: float(wi["face"](x, y0 + (t / 2 if both else 0.0), True)) + skin
    k = min(y0 / W.L, 1.0)
    wx0, wx1 = float(W.xle(k)), float(W.xle(k) + W.chord(k))
    z0 = V.z0
    if not both:                                                # en el centro: por delante del borde de salida pisa el ala
        z0 = max(face(x) for x in np.linspace(wx0 + 5, wx1 - 2, 12)) - 6.0
    FM = geo.frame((0, y0 + (t if both else t / 2), z0), (0, 0, 1), (-1, 0, 0))
    f = lambda q: V.z0 + q                                       # u de la chapa → z del diseño
    hu = V.S.L
    xh = lambda u: V.hx(f(u)) if V.fr else V.te(f(u))
    u_of = lambda x: face(x) - z0
    xa = max(V.le(f(0.0)), wx0 + 3.0)
    k = next((u for u in np.linspace(max(u_of(xa), 0.0), hu, 300) if V.le(f(u)) >= xa), 0.0)
    under = float(F.zc(min(wx1 + 20, F.Ln - 1)) + F.ab(min(wx1 + 20, F.Ln - 1))[1]) - z0 if not both and F is not None else -99.0      # techo del cuerpo por detrás del ala
    xe = min(xh(6.0), wx1 - 3.0)
    lift = max([u_of(x) for x in np.linspace(xe, wx1, 5)] + [under]) + (14.0 if both else LIFT)
    lift = max(lift, 0.0) + 0.0
    B = np.linspace(xa, xe, 24)
    base = geo.simplify(np.c_[B, [u_of(x) for x in B]], 0.04)
    P = [(u, x) for x, u in base[::-1]]                          # canto de abajo, de atrás a delante
    P = [(lift, xh(lift)), (lift, min(xh(lift), xe + 1.0) if xh(lift) > xe + 1 else xh(lift))] + P if xh(lift) > xe + 1.0 else [(lift, xh(lift)), (u_of(xe), xe)] + P[1:]
    P += ([(float(k), xa)] if k > u_of(xa) + 0.3 else []) + [(hu, V.le(f(hu))), (hu, xh(hu))]
    tab = None
    if both:                                                    # lengüeta: baja por fuera de la costilla, en el hueco entre el larguero y la chapa de atrás
        i = int(np.argmin([abs(s * wi["panel"].cos - y0) for s in wi["stations"]]))
        r = wi["ribs"][i]
        X = {q.id: geo.at(r.place[0][1], np.c_[q.pts, np.zeros(len(q.pts))])[:, 0] for q in r.feats}
        lo = max([v.max() for n, v in X.items() if n.startswith("web")] + [wx0 + 0.3 * (wx1 - wx0)]) + 3.0
        hi = min([v.min() for n, v in X.items() if n.startswith("skin") and "top" in n and v.min() > lo] + [wx0 + 0.75 * (wx1 - wx0), xe]) - 2.0
        if hi - lo >= 12:
            tab = (lo, hi, r)
            mid = (lo + hi) / 2
            dt = min(z["dt"], face(mid) - float(wi["face"](mid, y0, False)) - 3.0)
            P = _tab_down(P, lo, hi, u_of(mid) - dt)
    fin = plate("tail_fin", "Deriva", "vtail", z["size"], b, P, FM, both=both, stage="cola_derivas", where="Una en cada ala, pegada a la cara de una costilla de contrachapado." if both else "De pie en el centro del ala de atrás.",
                how="El canto de abajo lleva la curva del ala." + (" La lengüeta baja por fuera de la costilla y se pega a ella con epoxi." if tab else " Pégala con epoxi y un triángulo a cada lado."))
    parts.append(fin)
    if tab:
        lo, hi, r = tab
        u0, u1 = u_of((lo + hi) / 2) - dt, u_of((lo + hi) / 2) - 1.0
        M_ = np.linalg.inv(r.place[0][1])
        r.feats[:] = [q for q in r.feats if q.id != "fin"]       # (la cola se hace varias veces mientras se busca el equilibrio; la costilla es siempre la misma)
        Q = [lap(FM, [(u, -x, t)])[0] for u, x in ((u0, lo), (u0, hi), (u1, hi), (u1, lo))]
        J.append(geo.joint(fin, fin.feat("rib", "face", UV([(u0, lo), (u0, hi), (u1, hi), (u1, lo)])), r, r.feat("fin", "face", (np.c_[Q, np.ones(4)] @ M_.T)[:, :2]), "face", "epoxi"))
    # --- triángulos a los dos lados, con la curva del ala
    a, e = xa + 2.0, (tab[0] - 1.0 if tab else xa + 0.66 * (xe - xa))
    G = np.linspace(a, e, 7)
    for i, (y, ny) in enumerate(((y0 + (t if both else t / 2), 1), (y0 - (0 if both else t / 2), -1)), start=1):
        zz = [float(wi["face"](x, y + ny * 4.0, True)) + 0.6 for x in G]
        q = tri(f"tail_tri_{i}", "Triángulo del pie de la deriva", b, (G[0], y, zz[0]), (G[-1], y, zz[-1]), ny, "cola_derivas", both, mid=[(x, y, h) for x, h in zip(G[1:-1], zz[1:-1])], s=8.0)
        sticks.append(q)
        tris.append(q)
    if V.fr:
        ru = plate("rudder", "Timón", "ctrl", z["size"], b, [(lift, xh(lift) + GAP), (hu, xh(hu) + GAP), (hu, V.te(f(hu))), (lift, V.te(f(lift)))], FM, both=both, stage="cola_mandos", where="Detrás de cada deriva." if both else "Detrás de la deriva.",
                   how="Va con cinta de tela, para que se mueva.")
        parts.append(ru)
        q = [(lift, xh(lift)), (hu, xh(hu))]
        J.append(geo.joint(ru, ru.feat("hinge", "edge", UV([(u, x + GAP) for u, x in q])), fin, fin.feat("hinge", "edge", UV(q)), "edge", "bisagra"))
        dp = _deep(d)
        u = max(u_of(x) for x in np.linspace(xa, xe, 9)) + 10.0 + dp / 2
        mandos.append(flat_servo(d, fin, ru, "rudder", max(u, lift - dp / 2 + 2.0), max(V.le(f(u + dp / 2)), xa) + 1.0, xh(max(lift, u - dp / 2)), 0.0, "R" if both else "", at=lambda u: xh(u) + GAP))
    buy_common(ctx, tris)
    lamina(ctx, d, S, bi)
    pasos = [{"key": "cola_derivas", "title": "Las derivas del ala" if both else "La deriva, sobre el ala de atrás", "wait": "Epoxi: 30 minutos.", "after": _tras(bi), "dir": (0, 0, 1), "far": (20, 0, 120),
              "text": (["Mete la lengüeta de cada deriva por fuera de su costilla, en el hueco que queda detrás del larguero.", "Las dos a plomo y paralelas al cuerpo. Entonces, pega con epoxi."] if both else
                       ["Marca el centro del ala de atrás y pon la deriva encima: su canto lleva la curva del ala.", "A plomo y en línea con el cuerpo. Entonces, pega con epoxi."]) + ["Lija los triángulos de balsa a la curva del ala y pega uno a cada lado."]
              + ([] if both else ["Sale con el ala cuando la desmontes: sólo hay que soltar el cable del servo."])},
             mandos_paso("cola_derivas", False, bool(V.fr))]
    info = {"hinge_x": None, "zs": z0, "t": t, "size": z["size"], "pasos": pasos, "mandos": mandos, "figs": []}
    for m in mandos:
        m["_no"] = [p for p in parts if p.id != m["pieza"]]
    return parts, sticks, J, info


def _tab_down(P, lo, hi, u):
    """Baja el canto de abajo entre x = lo y hi hasta la altura u. P = [(u, x)…] con ese canto recorrido de atrás a delante."""
    out, done = [], False
    for i, (a, q) in enumerate(zip(P, P[1:] + P[:1])):
        inner = lo < a[1] < hi and a[0] < 60
        if not inner:
            out.append(a)
        if not done and a[1] >= hi > q[1]:
            at = lambda x: a[0] + (q[0] - a[0]) * (a[1] - x) / max(a[1] - q[1], 1e-9)
            j = next(((g, h) for g, h in zip(P[i:], P[i + 1:]) if g[1] >= lo > h[1]), (a, q))
            zl = j[0][0] + (j[1][0] - j[0][0]) * (j[0][1] - lo) / max(j[0][1] - j[1][1], 1e-9)
            out += [(at(hi), hi), (u, hi), (u, lo), (zl, lo)]
            done = True
    return out


# ------------------------------------------------------------------------------------------------------------ avión de perfil: la cola metida en la plancha
def _perfil_x(d, SS):
    H, V = Hor(SS["htail"], hinge_of(d, "htail", "elevator")), Ver(SS["vtail"], hinge_of(d, "vtail", "rudder"))
    return H, V, min(H.xh, V.hx(V.z0) if V.fr else BIG) - 3.0


def perfil_needs(kit, comp, b):
    return {"X1": _perfil_x(kit.d, kit.SS)[2], "rebaje": None, "cuadernas": []}


def perfil_check(kit, comp, b, acro):
    d, S, C = kit.d, kit.SS, load(kit, acro)
    H, V, X1 = _perfil_x(d, S)
    zh = thick(b, bt.size(d["wing"]["span"]), {"estabilizador": (C / 2 * 0.45 * H.L, H.xh - H.le(0.0))})
    M, c = 0.27 * C * V.S.L, (V.hx(V.z0) if V.fr else V.te(V.z0)) - V.le(V.z0)
    t = geo.t_nom(b, 4)
    ts = geo.t_nom(b, zh["size"])
    room = float(kit.F.zc(X1) + kit.F.ab(X1)[1]) - (H.S.z0 + ts / 2) - 5.0      # de la plancha por encima del estabilizador
    dt = next((q for q in (14.0, 18.0, 22.0, 26.0) if bc.glued(M / (0.67 * q), 0.7 * c * q, "balsa") <= 1 or q + 4 > room), 26.0)
    dt = max(min(dt, room), 1.0)
    r = next((r for r in range(4) if sheet(M, c, t, r) <= 1), 3)      # la deriva es de 4: la plancha de la capa de en medio
    use = {"deriva": sheet(M, c, t, r), "lengüeta de la deriva": bc.glued(M / (0.67 * dt), 0.7 * c * dt, "balsa"),
           "triángulos del estabilizador": bc.glued(0.105 * C * H.L / (12.0 + TRI), TRI * (X1 - H.le(0.0)) * 0.8, "balsa")}
    z = {"size_h": zh["size"], "rods_h": zh["rods"][0], "size": 4, "rods_fin": r, "use": {**zh["use"], **use}, "C": C, "dt": dt}
    w = max(z["use"], key=z["use"].get)
    z["bad"] = ("cola", round(z["use"][w], 2)) if z["use"][w] > 1 else None
    return z


def perfil_build(d, b, S, F, bi, ctx):
    z, J, parts, sticks, tris = ctx["comp"].z, [], [], [], []
    H, V, X1 = _perfil_x(d, S)
    X1 = min(X1, float(bi["X1"]))
    ts, t = geo.t_real(b, "balsa", z["size_h"]), geo.t_real(b, "balsa", 4)
    q = bi["perfil"]
    y1 = float(max(abs(v) for v in q["y"]))
    zs = float(H.S.z0) - ts / 2
    top = lambda x: float(bi["ztop"](x))
    R_ = H.fixed()
    st = plate("htail", "Estabilizador", "htail", z["size_h"], b, R_ + [(-u, x) for u, x in R_[::-1]], geo.frame((0, 0, zs), (0, 1, 0), (-1, 0, 0)), stage="cola_stab", where="En la ranura de atrás de la plancha.",
               how="Entra por detrás. A escuadra con el perfil y paralelo al ala: mide de cada punta al morro.")
    parts.append(st)
    # --- deriva: el canto de abajo sigue la plancha y su lengüeta baja por la capa de en medio
    x_end = min(V.hx(max(top(X1), V.z0)), X1 + 2.0)
    g = np.linspace(V.le(V.z0) + 0.5, X1 - 1.0, 14)
    g = g[[top(x) > V.z0 - 25 for x in g]]
    z0 = min(top(x) for x in g)
    FM = geo.frame((0, t / 2, z0), (0, 0, 1), (-1, 0, 0))
    base = geo.simplify(np.c_[g, [top(x) + 0.05 - z0 for x in g]], 0.04)
    dt = min(z["dt"], z0 - (zs + ts) - 5.0)
    lo, hi = float(g[0]) + 6.0, float(g[-1]) - 5.0
    zr = max(top(X1), V.z0) + LIFT
    P = [(u, x) for x, u in base[::-1]]
    P = _tab_down([(zr - z0, V.hx(zr))] + ([(P[0][0], V.hx(zr))] if V.hx(zr) > P[0][1] + 0.3 else []) + P, lo, hi, min(top(lo), top(hi)) - z0 - dt)
    P += [(V.z1 - z0, V.le(V.z1)), (V.z1 - z0, V.hx(V.z1) if V.fr else V.te(V.z1))]
    fin = plate("vtail", "Deriva", "vtail", 4, b, P, FM, stage="cola_fin", where="Encima de la plancha, metida en su capa de en medio.", how="Es del mismo grueso que la capa de en medio: la lengüeta baja entre las dos de fuera. Pégala con epoxi.")
    parts.append(fin)
    q_ = tri("tail_tri_stab", "Triángulo del estabilizador", b, (H.le(y1) + 3, y1, zs + ts), (X1 - 2, y1, zs + ts), 1, "cola_stab", True)
    sticks.append(q_)
    tris.append(q_)
    embed(b, st, z["rods_h"], (0, -H.le(0.3 * H.L) - 5, -H.xh + 5), 0.55 * H.L, [], sticks, J)
    embed(b, fin, z["rods_fin"], (0, -lo - 8, -hi + 6), 0.6 * V.S.L, [], sticks, J, half=True, u0=max(0.0, max(u for _, u in base)) - 4.0)
    # --- mandos
    mandos = []
    sv = SERVO[servo_kind(d)]
    lt = 5.0 if b["units"] == "mm" else 4.8

    def side_servo(mid, p, xs, zc, sg, horn, uv, eje):
        """Servo tumbado en el costado de la plancha: el brazo en el plano del costado, y la varilla recta hasta el cuerno."""
        w = y1 + sv[1] / 2
        box = geo.Bar([(xs - sv[0] / 2, sg * w, zc), (xs + sv[0] / 2, sg * w, zc)], _deep(d), sv[1], wide=(0, 1.0, 0), both=False)
        arm = np.array([xs + sv[0] / 2 - 6.0, sg * (y1 + sv[1] / 2 + ARM), zc + _deep(d) / 2 + 2.0])
        G = {"tipo": TIPO[servo_kind(d)], "pose": "flat", "o": np.array([xs, sg * w, zc - _deep(d) / 2]), "u": np.array([1.0, 0, 0]), "w": np.array([0, 0, 1.0])}
        return {"id": mid, "pieza": p.id, "sitios": [{"cuerno": horn, "uv": uv}], "lado": "", "eje": eje, "servo": {"en": "perfil", "marco": G, "brazo": arm.tolist(), "caja": box, "eje": (arm - (0, sg * ARM, 0)).tolist()}}
    xs = H.le(0.0) - 14.0 - sv[0] / 2
    zmid = lambda x: 0.5 * (top(x) + float(bi["zbot"](x)))
    if H.hinge:
        x_ = V.hx(zr) if V.fr else H.xh
        y0 = max(4.0, math.tan(SWING) * (H.xh + GAP - x_) + t / 2 + 1.5)
        el, yi = elevator(H, S, b, z["size_h"], st.place[0][1], y0, st, J, sticks, "cola_mandos")
        parts.append(el)
        yh = max(y1 + sv[1] / 2 + ARM, yi(H.xh + GAP + lt + 14) + 2.5)
        horn = [H.xh + GAP + 1.0, yh, zs - ARM]
        m = side_servo("elevator", el, xs, zs - ARM - _deep(d) / 2 - 2.0, 1, horn, (yh, H.xh + GAP + lt + 1), None)
        mandos.append(m)
    if V.fr:
        P = [(zr - z0, V.hx(zr) + GAP), (V.z1 - z0, V.hx(V.z1) + GAP), (V.z1 - z0, V.te(V.z1)), (zr - z0, V.te(zr))]
        ru = plate("rudder", "Timón", "ctrl", 4, b, P, FM, stage="cola_mandos", where="Detrás de la deriva.", how="Va con cinta de tela, para que se mueva.")
        parts.append(ru)
        e = [(zr - z0, V.hx(zr)), (V.z1 - z0, V.hx(V.z1))]
        J.append(geo.joint(ru, ru.feat("hinge", "edge", UV([(u, x + GAP) for u, x in e])), fin, fin.feat("hinge", "edge", UV(e)), "edge", "bisagra"))
        zh = zr + 12.0
        mandos.append(side_servo("rudder", ru, xs, zh - _deep(d) / 2 - 2.0, -1, [V.hx(zh) + GAP + 1.0, -(y1 + sv[1] / 2 + ARM), zh], (zh - z0, V.hx(zh) + GAP), None))
    buy_common(ctx, tris)
    lamina(ctx, d, S, bi)
    pasos = [{"key": "cola_stab", "title": "Cola: el estabilizador", "wait": "Cola blanca: 1 hora.", "after": _tras(bi), "dir": (1, 0, 0), "far": (110, 0, 0),
              "text": ["Mete el estabilizador por detrás, en la ranura de la plancha.", "Centrado, a escuadra y paralelo al ala. Entonces, pega.", "Encima, un triángulo de balsa a cada lado."]},
             {"key": "cola_fin", "title": "Cola: la deriva", "wait": "Epoxi: 30 minutos.", "after": "cola_stab", "dir": (0, 0, 1), "far": (60, 0, 100), "text": ["Baja la lengüeta de la deriva por la capa de en medio de la plancha.", "En línea con el perfil. Pega con epoxi."]},
             mandos_paso("cola_fin", bool(H.hinge), bool(V.fr), ["Los dos servos de la cola van pegados al costado de la plancha, uno a cada lado."])]
    for m in mandos:
        m["_no"] = [p for p in parts if p.id != m["pieza"]]
    info = {"hinge_x": H.xh, "zs": zs, "t": ts, "size": z["size_h"], "pasos": pasos, "mandos": mandos, "figs": [], "_cut": {"stab": (H.le(0.0), X1, zs, ts), "tab": (lo, hi, min(top(lo), top(hi)) - dt, t)}}
    return parts, sticks, J, info


def perfil_finish(kit, comp, m, b, ctx):
    """En las capas de la plancha: la ranura del estabilizador, abierta por detrás, y la muesca de la deriva en la de en medio."""
    q, C = kit.one("body").info["perfil"], comp.info["_cut"]
    st, fin = m.part("htail"), m.part("vtail")
    x0, x1, zs, ts = C["stab"]
    e = R["tab_play"] / 2
    big = [(x0 - 0.3, zs - e), (x1 + 60, zs - e), (x1 + 60, zs + ts + e), (x0 - 0.3, zs + ts + e)]
    lo, hi, zt, t = C["tab"]
    for p in q["layers"]:
        Mi = np.linalg.inv(p.place[0][1])
        loc = lambda Q: (np.c_[[x for x, _ in Q], np.full(len(Q), p.place[0][1][1, 3]), [w for _, w in Q], np.ones(len(Q))] @ Mi.T)[:, :2]
        cut = loc(big)
        p.out = bite(p.out, cut)
        f = p.feat("htail", "notch", loc([(x0 - 0.3, zs - e), (x1, zs - e), (x1, zs + ts + e), (x0 - 0.3, zs + ts + e)]), ts + 2 * e, x1 - x0)
        if p is q["part"]:
            h = p.tr / 2 + 1.0
            m.joints.append(geo.joint(st, st.feat("perfil", "notch", geo.rect(-h, -x1, h, -x0 - 2.0), ts, x1 - x0), p, f, "notch", "epoxi"))
            p.out = bite(p.out, loc([(lo - e, zt - 0.1), (hi + e, zt - 0.1), (hi + e, zt + 60), (lo - e, zt + 60)]))
            g = p.feat("vtail", "edge", loc([(lo, zt - 0.1), (hi, zt - 0.1)]))
            z0 = fin.place[0][1][2, 3]
            m.joints.append(geo.joint(fin, fin.feat("tongue_fin", "edge", UV([(zt - z0, lo), (zt - z0, hi)])), p, g, "edge", "epoxi"))
        else:
            p.feats.remove(f)


def bite(P, Q):
    """El contorno P sin el trozo Q, un cuadrilátero que entra por uno de sus bordes (P y Q se cruzan justo dos veces)."""
    P, Q = geo.ccw(P), geo.ccw(Q)
    n, k = len(P), len(Q)
    hits = []
    for i in range(n):
        a, r = P[i], P[(i + 1) % n] - P[i]
        for j in range(k):
            c, s = Q[j], Q[(j + 1) % k] - Q[j]
            den = r[0] * s[1] - r[1] * s[0]
            if abs(den) < 1e-12:
                continue
            u, v = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den, ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
            if 0 <= u < 1 and 0 <= v < 1:
                hits.append((i + u, j + v, a + u * r))
    if len(hits) != 2:
        raise ValueError(f"la muesca cruza la plancha {len(hits)} veces")
    inside = geo.inside(P, Q)
    (i0, _, p0), (i1, _, p1) = sorted(hits, key=lambda h: h[0])
    walk = lambda a, e: [P[q % n] for q in range(int(math.floor(a)) + 1, int(math.floor(e)) + 1 + (n if e < a else 0))]
    A = walk(i0, i1)                                            # de los dos trozos del contorno, el que queda dentro de Q se quita
    if len(A) and inside[[q % n for q in range(int(math.floor(i0)) + 1, int(math.floor(i1)) + 1)]].all() or not len(A):
        keep, a, e = walk(i1, i0), p1, p0
    else:
        keep, a, e = A, p0, p1
    mid = [q for q in Q if geo.inside([q], P)[0]]               # las esquinas de Q que caen dentro (una o dos), en el orden que no se cruza
    if len(mid) == 2 and np.linalg.norm(e - mid[0]) + np.linalg.norm(a - mid[1]) > np.linalg.norm(e - mid[1]) + np.linalg.norm(a - mid[0]):
        mid = mid[::-1]
    return geo.ccw(geo.tidy(np.vstack([*([keep] if len(keep) else []), [e], *([mid] if mid else []), [a]])))
