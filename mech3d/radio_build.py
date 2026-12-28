"""Taller de aviones RC — piezas de verdad de «Servos y mandos»: lo que hace falta imprimir (o cortar en espuma) para montar el bloque
`radio` del diseño (mech3d/radio_links.py).

Impreso: cuernos con agujeros y una lengüeta que entra en el mando, bandeja de servos con sus tornillos, guías de varilla (cuadernas) y
ranuras de salida en el fuselaje. Los huecos de servo del ala y la cola los sigue haciendo aircraft_ctx (radio_links.attach los enciende).
Foamboard: huecos en las piezas de los planos, plantillas de cuerno y bandeja de espuma (al final del archivo).

Enganche con la construcción repartida en procesos: `aircraft._components(d)` llama a `components(d, …)` sólo si el diseño trae `radio`.
Las partes de siempre se construyen SIN el bloque (misma clave de caché, mismas piezas) y aquí sólo se les restan las ranuras; las piezas
nuevas van en la parte «radio».
"""
import math
import re

import numpy as np

from mech3d import aircraft as ac
from mech3d import radio_links as rl

HORN_T = 2.4                     # grosor del mástil y de la lengüeta
HORN_W = 9.0                     # ancho de la base (envergadura)
HORN_L = 14.0                    # largo de la base (cuerda)
HORN_B = 2.0                     # grosor de la base
TAB_L, TAB_H = 8.0, 2.2          # lengüeta que entra en el mando
TRAY_T = 3.0
GUIDE_T = 2.4
NAME = {"R": " derecho", "L": " izquierdo", "C": ""}


# ----------------------------------------------------------------------------------------------------------- utilidades
def _hex(C, ax, ay, az, x, y, z):
    """Caja orientada: centro C, ejes unitarios y límites (a, b) en cada uno."""
    q = [[C + ax * u + ay * v + az * k for u, k in ((x[0], z[0]), (x[1], z[0]), (x[1], z[1]), (x[0], z[1]))] for v in y]
    return ac._loft([np.array(p) for p in q])


def _prism(P, n, h):
    """Prisma recto: polígono P (m,3) plano, extruido h mm a lo largo de n."""
    P = np.asarray(P, float)
    return ac._loft([P, P + np.asarray(n, float) * h])


def _hull(P):
    """Envolvente convexa 2D (antihoraria)."""
    P = sorted({(round(float(x), 5), round(float(y), 5)) for x, y in P})

    def half(pts):
        out = []
        for p in pts:
            while len(out) >= 2 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 1e-9:
                out.pop()
            out.append(p)
        return out
    a, b = half(P), half(P[::-1])
    return np.array(a[:-1] + b[:-1])


def _my(P):
    return rl._my(P)


def plan(d):
    """Todo lo que hay que construir: respuesta de check() (con los objetos internos), una vez por diseño."""
    key = ac.design_hash(d)
    if _memo.get("k") != key:
        _memo.update(k=key, v=rl.check(d))
    return _memo["v"]


_memo = {}


# ----------------------------------------------------------------------------------------------------------- cuerno
def horn_geom(pl, ctl, s, horn, rod_d, rng=None):
    """Medidas del cuerno en su marco: o = eje de la bisagra, x = cuerda hacia atrás, n = hacia el agujero, y = envergadura. rng = recorrido del mando."""
    ex, n, ey = ctl.frame(s)
    sg = float(horn["side"])
    n = n * sg
    o = ctl.hinge_pt(s)
    g = ctl.c["gap"] / 2
    x0 = g + 0.8
    if not ctl.spoiler:                                           # al girar hacia el lado del cuerno, su canto de delante no puede clavarse en la parte fija
        h = max(abs(float((ctl.skin(s, ctl._x(s) + 1.5, int(sg)) - o) @ n)), 0.0)
        k = rl.hinge_slope(ctl, s)
        rg = rng or [-rl.TRAVEL["flap"], rl.TRAVEL["rud"]]
        if ctl.c.get("trim"):                                     # como poco, el recorrido que la bisagra impresa asegura
            rg = [min(rg[0], ac._mnd().reach(ctl.c)[0]), max(rg[1], ac._mnd().reach(ctl.c)[1])]
        if ctl.c.get("rnd"):                                      # frente redondo: la piel se separa del eje; basta con que el canto no baje a la del ala
            x0 = max(x0, h * math.tan(math.radians(min((rg[1] if sg > 0 else -rg[0]) + rl.NOSE_X, 75.0) / 2)) + 0.3 + max(k * (HORN_W - HORN_T / 2), -k * HORN_T / 2, 0.0))
        else:
            x0 = max(x0, rl.nose_x(ctl, h, int(sg), rg) + (ac._mnd().bevel_more(ctl.c, h) if ctl.c.get("bevel") and sg < 0 else 0.0) + 0.3 + max(k * (HORN_W - HORN_T / 2), -k * HORN_T / 2, 0.0))
        q = pl.foam.wedge(ctl, s) if pl.foam is not None and sg < 0 else None
        if q:                                                     # mando en cuña: por debajo, junto a la bisagra está la ranura; la base va detrás, en su cara de abajo
            x0 = max(x0, q["xl"] - ctl._x(s) + 1.6 + abs(k) * HORN_W / 2)      # (1,6: la ranura del cuerno no puede romper el borde)
    if ctl.c.get("pin"):                                          # detrás del taladro y de los huecos de las orejas
        x0 = max(x0, max(ac._mnd().pocket_r(ctl.c, q) for _, q in ctl.c["pin"]["ears"]) + 0.9)
    lb = min(HORN_L, max(8.0, 0.62 * ctl.chord - x0))
    x1 = x0 + lb
    if ctl.spoiler:                                               # bajo la tapa: el cuerno cuelga a través del ala
        from mech3d import aircraft_ctx as cx
        k0 = k1 = cx.LID_T + 0.05
        sl = 0.0
        xh = ctl._x(s)
        P0, P1 = ctl.skin(s, xh + x0, 1), ctl.skin(s, xh + x1, 1)
        z0, z1 = float((P0 - o) @ n) + k0, float((P1 - o) @ n) + k1
    else:
        sf, Q = ctl.surf, []
        Xh = sf.xle(s / sf.L) + ctl._x(s)
        for dy in (-HORN_T / 2, 0.5 * HORN_W - HORN_T / 2, HORN_W - HORN_T / 2):      # piel bajo TODA la base (la flecha y la conicidad cambian el grosor)
            s1 = min(max(s + dy, 0.0), sf.L)
            for q in np.linspace(x0, x1, 5):
                p = ctl.skin(s1, min(max(Xh + q - sf.xle(s1 / sf.L), 1.0), sf.chord(s1 / sf.L) - 0.2), int(sg))
                Q.append((float((p - o) @ ex), float((p - o) @ n)))
        Q = np.array(Q)
        # apoyo recto: la cuerda por encima de la piel (el pegamento llena el resto, < 0,3 mm)
        sl, b = np.polyfit(Q[:, 0], Q[:, 1], 1)
        b += float((Q[:, 1] - (sl * Q[:, 0] + b)).max()) + 0.1   # 0,1 mm para el pegamento
        z0, z1 = sl * x0 + b, sl * x1 + b
    xo = float(horn.get("x_off") or 0.0)
    holes = [h for h in horn.get("holes") or [horn["h"]]]
    zs = max(z0, z1)
    holes = sorted({round(h, 2) for h in holes if h >= zs + HORN_B + rod_d / 2 + 0.6} | {round(horn["h"], 2)})
    if ctl.c.get("trim") and not ctl.spoiler:
        rng = rg
    lim = math.radians(min((rng[1] if sg > 0 else -rng[0]) if rng else 25.0, 60.0) + 2.0) if not ctl.spoiler else 0.0
    return {"o": o, "x": ex, "n": n, "y": ey, "x0": x0, "x1": x1, "z0": z0, "z1": z1, "xo": xo, "holes": holes, "d": rod_d + 0.25, "lim": max(lim, 0.0)}


def horn_shape(G, tab=True):
    """Sólido del cuerno (en el mundo) y normal de la cara plana con la que se imprime (tumbado de lado, agujeros verticales)."""
    o, ex, n, ey = G["o"], G["x"], G["n"], G["y"]
    W = lambda x, z, y: o + ex * x + n * z + ey * y
    x0, x1, z0, z1 = G["x0"], G["x1"], G["z0"], G["z1"]
    y0 = -HORN_T / 2
    base = _prism([W(x0, z0, y0), W(x1, z1, y0), W(x1, z1 + HORN_B, y0), W(x0, z0 + HORN_B, y0)], ey, HORN_W)
    r = G["d"] / 2 + 1.9
    pts = [(x0, z0 + 0.5), (min(x1, x0 + 11.0), z0 + (z1 - z0) * min(11.0 / (x1 - x0), 1.0) + 0.5)]
    for h in (G["holes"][0], G["holes"][-1]):
        pts += [(G["xo"] + r * math.cos(a), h + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
    pts = [(x, z) for x, z in pts if x >= x0 - 0.01 or z > max(z0, z1) + 0.8]
    H = _hull(pts)
    # delante de la base el mástil no puede tocar la piel fija: se recorta a 1,2 mm por encima
    mast = _prism([W(x, z, y0) for x, z in H], ey, HORN_T)
    tl = math.tan(G.get("lim", 0.0))                              # y con el mando a tope tampoco: el borde de abajo sube hacia delante
    zc = (max(z0, z1) + 0.8) / math.cos(G.get("lim", 0.0))
    P_ = [(-60, max(max(z0, z1) + 1.0, zc + 60 * tl)), (x0, max(max(z0, z1) + 1.0, zc - x0 * tl)), (x0, min(z0, z1) + 0.2), (60, min(z0, z1) + 0.2), (60, 300), (-60, 300)]
    if tl > 0 and zc > max(z0, z1) + 1.0:                         # donde se cruzan los dos límites
        xk = (zc - max(z0, z1) - 1.0) / tl
        if -60 < xk < x0:
            P_.insert(1, (xk, max(z0, z1) + 1.0))
    keep = _prism([W(x, z, y0 - 1) for x, z in P_], ey, HORN_T + 2)
    mast = ac._single(mast & keep)
    s = ac._single(base.fuse(mast))
    if tab:
        T = tab_box(G, 0.0)
        if T is not None:
            s = ac._single(s.fuse(T))
    cut = [ac._cyl(W(G["xo"], h, y0 - 1), W(G["xo"], h, y0 + HORN_T + 1), G["d"] / 2) for h in G["holes"]]
    s = ac._cut(s, cut)
    return s, -ey


def tab_box(G, clear):
    """Lengüeta del cuerno (o, con holgura, la ranura del mando donde entra)."""
    if G.get("tab", TAB_H) <= 0:
        return None
    o, ex, n, ey = G["o"], G["x"], G["n"], G["y"]
    dx, dz = G["x1"] - G["x0"], G["z1"] - G["z0"]
    u = rl._unit(ex * dx + n * dz)                                # a lo largo de la piel
    w = rl._unit(np.cross(u, ey))
    w = w if float(w @ n) > 0 else -w
    C = o + ex * (G["x0"] + 0.5 * dx) + n * (G["z0"] + 0.5 * dz)
    L = min(TAB_L, dx - 3.0) / 2
    h = G.get("tab", TAB_H)
    return _hex(C, u, ey, w, (-L - clear, L + clear), (-HORN_T / 2 - clear, HORN_T / 2 + clear), (-h - 2 * clear, 1.0 if not clear else 3.0))


def _tab_depth(ctl, s, G):
    """Hondo de la lengüeta: como mucho el 45 % del grosor del mando ahí."""
    xm = ctl._x(s) + 0.5 * (G["x0"] + G["x1"])
    zu, zl = ctl.thick(s, xm)
    h = min(TAB_H, 0.45 * (zu - zl))
    return round(h, 2) if h >= 1.0 and not ctl.spoiler else 0.0


def horns(d, res):
    """[(enlace, mando, G)] de todos los cuernos."""
    pl, rs, out = res["_pl"], res["_rs"], []
    rng = {c["id"]: c["range"] for c in res["controls"]}
    for l in res["links"]:
        if not l["ok"]:
            continue
        c = pl.ctls[l["control"]]
        s = rs.ls[l["id"]]
        G = horn_geom(pl, c, s, l["horn"], rl.pin_d(l["rod"]), rng[c.id])
        G["tab"] = _tab_depth(c, s, G)
        out.append((l, c, G))
    return out


def spoiler_slot(d, ctl, G, clear=0.6):
    """Ranura que atraviesa el ala para el cuerno del spoiler, con sitio para que gire."""
    lim = max(rl.mix_range(rl.mix_of(ctl, {"travel": rl.TRAVEL, "mix": "auto"}), 0.0))
    h = G["holes"][-1] + G["d"] / 2 + 2.5
    back = h * math.sin(math.radians(min(lim + 5, 60))) + 3.0
    return _hex(G["o"], G["x"], G["y"], G["n"], (-3.5 - clear, max(back, G["x1"]) + clear), (-HORN_T / 2 - 0.8, HORN_W - HORN_T / 2 + 0.8), (0.5, 80.0))


# ----------------------------------------------------------------------------------------------------------- mandos: bisel para que giren y alambre en U
def _bars(ctl, S, polys):
    """Prismas a lo largo de la bisagra: un polígono (x desde el eje, z) por estación de S, llevado al mundo."""
    out = []
    for s, P in zip(S, polys):
        o, (ex, n, _) = ctl.hinge_pt(s), ctl.frame(s)
        out.append(np.array([o + ex * x + n * z for x, z in P]))
    return ac._loft(out)


def _outer(p, ctl):
    """Mando macizo (sin vaciar) del que salió la pieza, en el mundo: sirve para añadir paredes por dentro sin salirse de su forma."""
    fx, c, (a, b) = p["fx"], p["ctrl"], p["span"]
    q = p["hinge_outer"] if p.get("hinge_outer") is not None else ac._single(fx["surf"].solid(a, b) & c["cutc"])
    return fx["surf"].shape_world(q) if fx["surf"].M is not None else q


def _whole(shape):
    """La unión como un solo sólido con su hueco: OCC a veces lo devuelve suelto, como otro sólido del revés (volumen negativo), y lo siguiente falla."""
    S = shape.solids()
    neg = [q for q in S if q.volume < 0]
    if not neg or len(S) - len(neg) != 1:
        return ac._single(shape)
    out = next(q for q in S if q.volume > 0)
    return ac._single(ac._with_cavities(out, [ac.Solid(q.wrapped.Reversed()) for q in neg]))


def _join(sh, adds):
    """Une las paredes nuevas al mando, sin perder material por el camino (con la bisagra en flecha, el timón se quedaba en una lámina)."""
    r = _whole(sh.fuse(*adds))
    if r.volume > 0.999 * sh.volume:
        return r
    for q in adds:
        for k in (0.0, 0.011, -0.013):                          # de una en una y, si hace falta, corridas un pelo
            r = _whole(sh.fuse(ac.Pos(k, k / 2, k) * q if k else q))
            if r.volume > 0.999 * sh.volume:
                sh = r
                break
    return sh


def free_ctl(p, ctl, rng, u=None):
    """Pieza de un mando rebajada para que gire hasta sus topes: bisel arriba y abajo del borde de delante (con su pared por dentro si va hueca),
    esquinas de los extremos si la bisagra va en flecha, y el hueco de la pata del alambre en U. → sólido."""
    sh, c = p["shape"], p["ctrl"]
    a, b = p["span"]
    hollow = not p.get("solid_mode")
    wall = float(p["fx"]["stc"]["wall"]) + 0.2
    Z = ctl.surf.cmax * 0.5 + 20.0
    S = [a - 3.0, b + 3.0]
    cut, add = [], []
    sf = p["fx"]["surf"]
    q0, q1 = ac._mnd().free_tools(sf, c, a, b, rng, wall)          # más recorrido que el que ya trae la pieza (aircraft_mandos)
    if sf.M is not None:
        q0, q1 = [sf.shape_world(t) for t in q0], [sf.shape_world(t) for t in q1]
    cut, add = cut + q0, add + q1
    for sg in (1, -1) if not c.get("trim") else ():
        x0, x1 = rl.nose_x(ctl, 0.0, sg, rng), rl.nose_x(ctl, Z, sg, rng)
        cut.append(_bars(ctl, S, [[(x0, 0.0), (x1, sg * Z), (-30.0, sg * Z), (-30.0, 0.0)]] * 2))
        w = wall / max(math.cos(math.atan2(x1 - x0, Z)), 0.3)
        add.append(_bars(ctl, S, [[(x0 - 0.5, 0.0), (x1 - 0.5, sg * Z), (x1 + w, sg * Z), (x0 + w, 0.0)]] * 2))
    # extremos: con la bisagra en flecha el mando se corre hacia un lado al girar
    k = rl.hinge_slope(ctl, 0.5 * (a + b))
    cs2 = 1.0 / (1.0 + k * k)
    if abs(k) > 0.02 and not c.get("trim"):
        s0, s1 = ctl.sa, ctl.sb
        ch = ctl.surf.chord(0.5 * (a + b) / ctl.surf.L) - ctl._x(0.5 * (a + b)) + 25.0
        for end, sg in ((c["sa"] + c["gap"] / 2, -1), (c["sb"] - c["gap"] / 2, 1)):
            if sg > 0 and c.get("ctip") or abs((b if sg > 0 else a) - end) > 0.6:
                continue
            h = max(abs(v) for v in ctl.thick(min(max(end, s0), s1), ctl._x(min(max(end, s0), s1)) + 1.0)) + 1.0
            de = [math.radians(abs(v) + rl.NOSE_X) for v in rng]
            t0 = max(h * math.sin(max(de)) * abs(k) * math.sqrt(cs2) + rl.NOSE_M - 0.5 * c["gap"], 0.0)
            t1 = t0 + max((1 - math.cos(max(de))) * k * sg * cs2 * ch, 0.0)
            if t1 < 0.05:
                continue
            o, (ex, n, ey) = ctl.hinge_pt(min(max(end, s0), s1)), ctl.frame(min(max(end, s0), s1))
            o = o + ey * sg * (end - min(max(end, s0), s1))
            xq = -8.0 - c.get("front", 0.0)
            Q = [(xq, 9.0), (xq, -t0), (0.0, -t0), (ch, -t1), (ch, 9.0)]
            cut.append(ac._loft([np.array([o + ex * x + ey * sg * y + n * z for x, y in Q]) for z in (-Z, Z)]))
            Q = [(xq, 0.0), (xq, -t0 - wall), (0.0, -t0 - wall), (ch, -t1 - wall), (ch, 0.0)]
            add.append(ac._loft([np.array([o + ex * x + ey * sg * y + n * z for x, y in Q]) for z in (-Z, Z)]))
    if u is not None and a - 0.5 < u["s"] < b:
        add.append(u_tool(ctl, u, "boss"))
        cut += [u_tool(ctl, u, "tunnel"), u_tool(ctl, u, "leg")] + ([u_tool(ctl, u, "front")] if c.get("rnd") else [])
    if hollow:
        O = _outer(p, ctl)
        for t in add:
            q = O & t
            q = [v for v in (q.solids() if q is not None else []) if v.volume > 0.5]
            if q:
                sh = _join(sh, q)
    v0 = sh.volume
    sh = ac._cut(sh, cut)
    for t in cut:                                                 # OCC a veces se salta una herramienta: cada una sola, otra vez
        if ac._bb_overlap(sh, t, 0.0):
            r = ac._cut(sh, [t])
            if r.is_valid and 0.3 * v0 < r.volume < sh.volume - 0.05:
                sh = r
    return sh


def u_tool(ctl, u, what):
    """Herramientas del alambre en U: «tunnel» (de lado a lado por el eje de la bisagra), «leg» (la pata, en el mando), «swing» (sitio en la parte
    fija para la pata cuando la bisagra va en flecha), «boss» (macizo alrededor de la pata) y «front» (ranura en el frente redondo: el alambre ya está puesto y doblado
    cuando la mitad del elevador llega desde atrás, así que tiene que poder entrar por delante)."""
    r = u["d"] / 2
    A, B = np.array([u["x"], -u["y"] - r - 0.3, u["z"]]), np.array([u["x"], u["y"] + r + 0.3, u["z"]])
    if what == "tunnel":
        return ac._cyl(A, B, r + 0.3)
    sg = -1.0 if ctl.side == "L" else 1.0
    ex, n, ey = ctl.frame(u["s"])
    P = np.array([u["x"], sg * u["y"], u["z"]])
    H = ctl.hinge_pt(u["s"])
    if what == "front":
        return _hex(P, np.array([-1.0, 0, 0]), np.array([0, -sg, 0]), np.array([0, 0, 1.0]), (0.0, 60.0), (-r - 0.3, u["y"] + 1.0), (-r - 0.3, r + 0.3))
    if what == "swing":
        dx = max(float((H - P) @ ex), 0.0)
        dz = abs(float((H - P) @ n)) + dx * 0.5 + r + 0.3
        return _hex(P, ex, ey, n, (-r - 0.3, dx + 0.5), (-r - 0.3, r + 0.3), (-dz, dz))
    zu, zl = ctl.thick(u["s"], ctl._x(u["s"]) + 0.6 * u["leg"])
    thin = zu - zl < u["d"] + 1.6                                 # mando muy fino: la pata va en una ranura abierta, pegada
    q, _ = ctl.skin(u["s"], ctl._x(u["s"]) + u["leg"], 0), 0
    v = rl._unit(q - P)
    if what == "leg":
        if thin:
            return _hex(P, v, ey, n, (0.0, u["leg"] + r + 0.5), (-r - 0.15, r + 0.15), (-20.0, 20.0))
        return ac._cyl(P, P + v * (u["leg"] + 0.8), r + 0.15)
    return _hex(P, v, ey, n, (-2.0, u["leg"] + 2.0), (-r - 1.4, r + 1.4), (-20.0, 20.0))


def u_wires(res):
    """[(mando derecho, datos)] de los alambres que unen dos mitades de elevador en un avión impreso."""
    pl, out = res["_pl"], []
    for c in res["controls"]:
        f = c.get("follows") or {}
        if f.get("wire") and pl.foam is None and not f.get("why"):
            out.append((pl.ctls[c["id"][:-1] + "R"], f["wire"]))
    return out


# ----------------------------------------------------------------------------------------------------------- fuselaje: ranuras, bandeja y guías
def exit_tool(pl, l, one=False):
    """Ranura de salida de la varilla: cajas orientadas con la varilla que envuelven todo su recorrido al cruzar la pared (y, por dentro, los
    manguitos y labios que van pegados a ella)."""
    L, x = l["_L"], l.get("exit")
    if x is None:
        return []
    r = l["rod"]["d"] / 2 + 1.1
    ths = [max(min(v, L.th_lim[1]), L.th_lim[0]) for v in np.linspace(l["th_dn"], l["th_up"], 7)] + [0.0]
    S = [(L.A(th), L.H(L.delta(th) or 0.0)) for th in ths]
    g = np.linspace(0.0, 1.0, int(L.len / 1.5) + 20)
    deep = pl.wall + pl.clear + 2.4 + r                           # hasta dónde pueden llegar por dentro los refuerzos de las juntas
    t0, t1 = x["t"], x["t"]
    for A, H in S:
        P = A + (H - A) * g[:, None]
        a, b = pl.fg.inside(P, deep), pl.fg.inside(P, -r)
        t0 = min(t0, float(g[int(np.argmin(a))]) if not a.all() else 1.0)      # primer punto fuera de la zona libre de dentro
        t1 = max(t1, float(g[int(np.argmin(b))]) if not b.all() else 1.0)      # primer punto fuera de la piel
    t0, t1 = max(t0 - 2.0 / L.len, 0.0), min(t1 + 4.0 / L.len, 0.97)
    u = rl._unit(L.H0 - L.A0)
    a = rl._unit(np.cross(u, [0, 0, 1.0])) if abs(u[2]) < 0.95 else np.array([0, 1.0, 0])
    b = np.cross(u, a)
    n = 1 if one else max(1, int(math.ceil((t1 - t0) * L.len / 45.0)))
    out = []
    for k in range(n):                                            # por tramos: la varilla se mueve de lado mucho más cerca del servo que lejos
        p, q = t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n + (0.5 / L.len if k < n - 1 else 0.0)
        P = np.array([A + (H - A) * t for A, H in S for t in np.linspace(p, q, 4)])
        C = P.mean(0)
        w = np.c_[(P - C) @ u, (P - C) @ a, (P - C) @ b]
        lo, hi = w.min(0), w.max(0)
        t = _hex(C, u, a, b, (lo[0], hi[0]), (lo[1] - r, hi[1] + r), (lo[2] - r, hi[2] + r))
        t.m3d_probe = [L.A0 + (L.H0 - L.A0) * v for v in np.linspace(p, q, 5)]
        t.m3d_role = "rod_exit"
        out.append(t)
    return out


def _half_at(F, X, z, off):
    """Semiancho interior del fuselaje (metido `off`) en la estación X a la altura z (0 si queda fuera)."""
    S = np.asarray(F.sec(float(X), off), float)[:, 1:3]
    A, B = S, np.roll(S, -1, 0)
    m = (A[:, 1] > z) != (B[:, 1] > z)
    if not m.any():
        return 0.0
    y = A[m, 0] + (z - A[m, 1]) * (B[m, 0] - A[m, 0]) / (B[m, 1] - A[m, 1])
    return float(min(y.max(), -y.min()))


def _sleeves(d):
    Lt = d["print"]["tenon_len"]
    return [(x - Lt - 1.5, x + Lt + 1.5) for x in d["cuts"].get("fuselage", [])]


def _openings(d):
    """Tapas y cabinas del fuselaje: (x0, x1, cuánto entran por dentro sus labios y repisas)."""
    f, out = d["fuselage"], []
    h, c = f.get("hatch") or {}, f.get("canopy") or {}
    if h.get("on"):
        out.append((h["x0"], h["x0"] + h["len"], 2.4))
    if c.get("on") and c.get("len"):
        out.append((c["x0"], c["x0"] + c["len"], 9.0))
    return out


def trays(d, res):
    """Bandejas: [{servos, z, poly [(x, y)], holes, screws, x0, x1}] de los servos de pie dentro del fuselaje, juntos si comparten altura."""
    pl, rs = res["_pl"], res["_rs"]
    F, out = pl.F, []
    if F is None or F.W < 20:
        return out
    if getattr(F, "ty", 0.0):                                     # dos cuerpos: cada bandeja, en el marco del suyo
        from mech3d import radio_twin
        return [dict(g, view=v) for v in radio_twin.sides(d, res) for g in trays(v[2], v[3])]
    gr = []
    for s in res["servos"]:
        q = rs.pose.get(s["id"])
        if q is None or s["mount"] != "fuselage" or abs(q.w[2]) < 0.5:
            continue
        z = float((q.o + q.w * q.T["ear_z"])[2])                  # cara de abajo de las orejas: apoya en la bandeja
        for g in gr:
            if abs(g["z"] - z) < 0.3 and g["up"] == (q.w[2] > 0) and abs(g["q"][0][1].center[0] - q.center[0]) < 90:
                g["q"].append((s, q))
                break
        else:
            gr.append({"z": z, "up": bool(q.w[2] > 0), "q": [(s, q)]})
    c = d["print"]["clear"]
    for g in gr:
        x0 = min(float(q.center[0]) - q.T["ears"] / 2 for _, q in g["q"]) - 5.0
        x1 = max(float(q.center[0]) + q.T["ears"] / 2 for _, q in g["q"]) + 5.0
        z0, z1 = (g["z"] - TRAY_T, g["z"]) if g["up"] else (g["z"], g["z"] + TRAY_T)
        pts = []
        sl = _sleeves(d)
        for X in np.linspace(x0, x1, 15):
            off = pl.wall + c + 0.2
            if any(a <= X <= b for a, b in sl):
                off += c + 2.4
            elif pl.foam is None and z1 > F.zc(float(X)):
                off += max([w for a, b, w in _openings(d) if a - 2 < X < b + 2], default=0.0)
            pts.append((float(X), min(_half_at(F, X, z, off) for z in (z0, 0.5 * (z0 + z1), z1))))
        yb = max(abs(float(q.center[1])) + q.T["W"] / 2 for _, q in g["q"]) + 1.5
        g.update(x0=x0, x1=x1, z0=z0, z1=z1, pts=[p for p in pts if p[1] > 3.0], tight=min(p[1] for p in pts) < yb)
        out.append(g)
    return out


def tray_shape(d, res, g):
    if g.get("view"):
        _, y, dh, rh = g["view"]
        return ac.Pos(0, y, 0) * tray_shape(dh, rh, dict(g, view=None))
    pl = res["_pl"]
    P = [(x, y) for x, y in g["pts"]] + [(x, -y) for x, y in g["pts"][::-1]]
    s = _prism([(x, y, g["z0"]) for x, y in P], (0, 0, 1.0), g["z1"] - g["z0"])
    cut = []
    for _, q in g["q"]:
        T = q.T
        C = np.array([q.center[0], q.center[1], 0.5 * (g["z0"] + g["z1"])])
        cut.append(_hex(C, q.u, q.v, np.array([0, 0, 1.0]), (-T["L"] / 2 - 0.35, T["L"] / 2 + 0.35), (-T["W"] / 2 - 0.35, T["W"] / 2 + 0.35), (-9, 9)))
        e = (T["L"] + T["ears"]) / 4 + 0.2
        cut += [ac._cyl(C + q.u * a * e - [0, 0, 6], C + q.u * a * e + [0, 0, 6], max(T["screw_d"] * 0.38, 0.6)) for a in (1, -1)]
        cut.append(_hex(C - q.u * (T["L"] / 2 + 1.2), q.u, q.v, np.array([0, 0, 1.0]), (-1.6, 1.6), (-2.2, 2.2), (-9, 9)))      # paso del cable
    for k, sf in pl.surfs.items():                                # nunca dentro del asiento del ala o la cola
        e = ac.exit_station(sf, pl.F)
        if e is None:
            continue
        cut += [t for t in sf.seats(min(sf.L, e + 6), d["print"]["clear"] + 0.4) if ac._bb_overlap(s, t)]
    s = ac._cut(s, cut)
    sol = sorted(s.solids(), key=lambda v: -v.volume)
    return ac._single(sol[0]) if len(sol) > 1 else s


def rod_guides(d, res):
    """Cuadernas guía dentro del fuselaje: [(X, [(enlace)])]; una cuaderna sirve a todas las varillas que pasan por ella."""
    pl = res["_pl"]
    F, xs = pl.F, []
    if F is None or F.W < 20:
        return []
    if getattr(F, "ty", 0.0):                                     # dos cuerpos: las de cada uno; sus enlaces llevan «view» = (lado, Y, d y res del medio)
        from mech3d import radio_twin
        return [(X, [dict(l, view=v) for l in ls]) for v in radio_twin.sides(d, res) for X, ls in rod_guides(v[2], v[3])]
    m = 9.0 if d["fuselage"].get("half") else 4.0                 # (con 4 mm la cuaderna, que mide 2,4, aún puede tocar el labio de la cabina)
    bad = _sleeves(d) + [(a - m, b + m) for a, b, _ in _openings(d)]
    for k, sf in pl.surfs.items():
        P = np.vstack([sf.to_world(sf.place(v / sf.L, sf.outline(v / sf.L)[::4])) for v in np.linspace(0.0, min(sf.L, F.W), 9)])
        if pl.fg.inside(P).any():                                 # la superficie entra en el fuselaje: ahí no cabe una cuaderna
            a = float(sf.to_world(sf.point(0.0, 0.0))[0])
            bad.append((a - 4, a + sf.cr + 4))
    for g in trays(d, res):
        bad.append((g["x0"] - 6, g["x1"] + 6))
    for a, b, r, _ in rl.Space(pl).cyl:
        bad.append((a[0], b[0]))
    if ac._twin().new(d):                                         # (lo nuevo: cuenta también lo que mide la propia cuaderna, que crece hacia atrás)
        bad = [(a - GUIDE_T - 0.4, b) for a, b in bad]
    for l in res["links"]:
        n = l.get("_want") or 0
        if not n or not l.get("exit"):
            continue
        L = l["_L"]
        xa, xb = float(L.A0[0]), float(l["exit"]["p"][0]) - l["exit"]["len"]
        for i in range(n):
            X = xa + (xb - xa) * (i + 1) / (n + 1)
            for dx in sorted(np.arange(-60, 61, 3.0), key=abs):
                Y = X + dx
                if not (min(xa, xb) + 12 < Y < max(xa, xb) - 6) or any(p < Y < q for p, q in bad):
                    continue
                if any(abs(Y - x) < 25 for x in xs):
                    break
                xs.append(float(Y))
                break
    out = []
    for X in sorted(xs):
        ls = [l for l in res["links"] if l.get("exit") and min(l["_L"].A0[0], l["exit"]["p"][0]) + 8 < X < max(l["_L"].A0[0], l["exit"]["p"][0]) - 4]
        if ls:
            out.append((X, ls))
    return out


def guide_shape(d, res, X, ls):
    if ls[0].get("view"):
        _, y, dh, rh = ls[0]["view"]
        return ac.Pos(0, y, 0) * guide_shape(dh, rh, X, [dict(l, view=None) for l in ls])
    F, c = res["_pl"].F, d["print"]["clear"]
    w = res["_pl"].wall + c + 0.2
    ex = np.array([1.0, 0, 0])

    def sec(off):
        # la cuaderna es un prisma: el contorno es el menor de sus dos caras
        A, B = np.asarray(F.sec(X, off), float), np.asarray(F.sec(X + GUIDE_T, off), float)
        cA, cB = A[:, 1:].mean(0), B[:, 1:].mean(0)
        P = np.where((np.linalg.norm(A[:, 1:] - cA, axis=1) <= np.linalg.norm(B[:, 1:] - cB, axis=1))[:, None], A, B)
        return np.c_[np.full(len(P), X), P[:, 1:]]
    out = _prism(sec(w), ex, GUIDE_T)
    a, b = F.ab(X)
    inner = _prism(sec(w + 5.0) - ex * 1.0, ex, GUIDE_T + 2) if min(a, b) > w + 9 else None
    s = out
    slots, bars = [], []
    for l in ls:
        L, P = l["_L"], []
        for th in np.linspace(l["th_dn"], l["th_up"], 5):
            th = max(min(th, L.th_lim[1]), L.th_lim[0])
            A, H = L.A(th), L.H(L.delta(th) or 0.0)
            for q in (X, X + GUIDE_T):
                P.append(A + (H - A) * (q - A[0]) / (H[0] - A[0]))
        P = np.array(P)
        lo, hi = P.min(0), P.max(0)
        r = l["rod"]["d"] / 2 + 0.35
        slots.append(ac._box((X - 1, lo[1] - r, lo[2] - r), (X + GUIDE_T + 1, hi[1] + r, hi[2] + r)))
        bars.append(ac._box((X, -300, lo[2] - r - 3.0), (X + GUIDE_T, 300, hi[2] + r + 3.0)))
    if inner is not None:
        s = ac._cut(out, [inner])
        for q in bars:
            s = ac._single(s.fuse(ac._single(out & q)))
    return ac._cut(s, slots)


def profile_cuts(d, res):
    """Avión de tabla: [(refuerzo macizo, [cortes])] para cada servo que atraviesa la tabla."""
    pl, rs, out = res["_pl"], res["_rs"], []
    F = pl.F
    if F is None or F.W >= 20:
        return out
    for s in res["servos"]:
        q = rs.pose.get(s["id"])
        if q is None or s["mount"] != "fuselage":
            continue
        T, C = q.T, np.array([q.center[0], 0.0, q.center[2]])
        Y = np.array([0, 1.0, 0])
        z = np.array([0, 0, 1.0])
        pad = _hex(C, q.u, Y, z, (-T["ears"] / 2 - 4, T["ears"] / 2 + 4), (-F.W / 2, F.W / 2), (-T["W"] / 2 - 4, T["W"] / 2 + 4))
        e = (T["L"] + T["ears"]) / 4 + 0.2
        cut = [_hex(C, q.u, Y, z, (-T["L"] / 2 - 0.35, T["L"] / 2 + 0.35), (-F.W, F.W), (-T["W"] / 2 - 0.35, T["W"] / 2 + 0.35))]
        cut += [ac._cyl(C + q.u * a * e - Y * F.W, C + q.u * a * e + Y * F.W, max(T["screw_d"] * 0.38, 0.6)) for a in (1, -1)]
        out.append((pad, cut))
    return out


# ----------------------------------------------------------------------------------------------------------- enganche con aircraft._components
def _ring_tools(d, res):
    """Reactor de los cuerpos nuevos: el paso de cada varilla por la cuaderna donde se atornilla la turbina (los de antes siguen como estaban)."""
    pl = res["_pl"]
    if not ac._twin().new(d) or (d.get("engines") or {}).get("layout") != "edf" or pl.F is None:
        return []
    from mech3d import aircraft_body as bd
    g, out = bd.edf_data(d, pl.F), []
    for l in res["links"]:
        if not g or not l["ok"] or not l.get("exit") or l.get("_L") is None:
            continue
        L, P, r = l["_L"], [], l["rod"]["d"] / 2 + 1.1
        x0, x1 = g["x"] - 5.0, g["x"] + 1.5
        for v in [max(min(t, L.th_lim[1]), L.th_lim[0]) for t in np.linspace(l["th_dn"], l["th_up"], 7)] + [0.0]:
            A, H = L.A(v), L.H(L.delta(v) or 0.0)
            if A[0] < x0 and H[0] > x1:
                P += [A + (H - A) * (x - A[0]) / (H[0] - A[0]) for x in (x0, x1)]
        if P and pl.fg.inside(np.array(P)).all():
            lo, hi = np.min(P, 0), np.max(P, 0)
            t = ac._box((x0, lo[1] - r, lo[2] - r), (x1, hi[1] + r, hi[2] + r))
            t.m3d_probe = [np.array([0.5 * (x0 + x1), 0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2])])]
            t.m3d_role = "rod_exit"
            out.append(t)
    return out


def _ctl_prefix(pid):
    """aileron2_R3 → (aileron2, R); rudder_1 → (rudder, C)."""
    m = re.match(r"^([a-z]+[23]?)_(R|L)?_?(\d+)$", pid)
    return (m.group(1), m.group(2) or "C") if m else (None, None)


def tools_for(d, res, name):
    """Qué se resta a las piezas de una parte de siempre: {id de pieza derecha: [herramientas]} o, en el fuselaje, una lista."""
    if name == "fuselage":
        return [t for l in res["links"] if l["ok"] for t in exit_tool(res["_pl"], l)] + _ring_tools(d, res)
    out = {}
    pr = d["print"]["clear"]
    for l, c, G in horns(d, res):
        if c.kind != name:
            continue
        if c.side == "L":                                         # la pieza izquierda es el espejo de la derecha: ranura en la derecha
            o = res["_pl"].ctls[c.id[:-1] + "R"]
            if any(q["ok"] and q["control"] == o.id for q in res["links"]):
                continue
            G = dict(G, o=_my(G["o"]), x=_my(G["x"]), n=_my(G["n"]), y=_my(G["y"]))
        if c.spoiler:
            out.setdefault("*wing", []).append(spoiler_slot(d, c, G))
            continue
        t = tab_box(G, pr / 2 + 0.05)
        if t is not None:
            t.m3d_probe = [G["o"] + G["x"] * 0.5 * (G["x0"] + G["x1"]) + G["n"] * (0.5 * (G["z0"] + G["z1"]) - 0.5 * G["tab"])]
            for pid in c.piece_ids():
                out.setdefault(pid.replace("_L", "_R") if not c.surf.vert else pid.replace("L_", "R_"), []).append(t)
    return out


def _apply(d, res, name, comp):
    """Copia de la parte con las ranuras hechas."""
    pl = res["_pl"]
    T = tools_for(d, res, name) if name == "fuselage" or name in pl.surfs else {}
    U = u_wires(res)
    ut = [t for c, u in U for t in (u_tool(c, u, "tunnel"), u_tool(c, u, "swing"), u_tool(pl.ctls[c.id[:-1] + "L"], u, "swing"))]
    mov = {}                                                      # {pieza derecha: (mando, recorrido, alambre en U)} de los mandos que llevan servo o van unidos a otro
    have = {l["control"] for l in res["links"] if l["ok"]}
    for q in res["controls"]:
        c = pl.ctls[q["id"]]
        tw = c.id[:-1] + "L"
        if c.kind == name and c.side != "L" and not c.spoiler and (c.id in have or q.get("follows") or tw in have):
            for pid in c.piece_ids():
                mov[pid] = (c, q["range"], next((u for o, u in U if o is c), None))
    if not T and not ut and not mov and not (name == "fuselage" and pl.F is not None and pl.F.W < 20):
        return comp
    out, warns = [], list(comp.get("warns", []))
    done = {}
    # medir la caja de una pieza (_bb_overlap) le borra la malla fina, y la que se hace luego deja las paredes unas décimas más finas. Se rehace en lo nuevo (dos cuerpos
    # y los seis cuerpos del 24 dic 2026); los aviones de antes con servos siguen como estaban, para no cambiar sus piezas
    remesh = ac._hook("fine_mesh") and ac.is_v3(d) and ac._twin().new(d)
    odd = {x for p in comp["pieces"] if name == "fuselage" and p.get("twin") and any(ac._bb_overlap(p["shape"], t) for t in T) for x in (p["id"], p.get("mirror_of"))}      # (dos cuerpos: la ranura de una pieza no la lleva su gemela)
    prof = profile_cuts(d, res) if name == "fuselage" else []
    for p in comp["pieces"]:
        tl = []
        if odd and p.get("mirror_of") and (p["id"] in odd or p["mirror_of"] in odd):
            p = {k: v for k, v in p.items() if k != "mirror_of"}
            if p["id"] not in odd and ac._hook("fine_mesh"):      # (ya no copia la malla de la derecha: la suya, igual de fina)
                ac._hook("fine_mesh")(p["shape"])
        if name == "fuselage":
            tl = [t for t in T if p["group"] in ("fuselage", "hatch", "canopy") and ac._bb_overlap(p["shape"], t)]
        elif p.get("mirror_of") and p["mirror_of"] in done:
            out.append(dict(p, shape=done[p["mirror_of"]].mirror(ac.Plane.XZ)))
            continue
        else:
            tl = T.get(p["id"], []) + (T.get("*wing", []) if p["group"] == name and not p["id"].endswith("_key") else [])
            tl = [t for t in tl if ac._bb_overlap(p["shape"], t)]
        sh = p["shape"]
        say = bool(tl)
        if p["id"] in mov and p.get("ctrl_piece"):
            sh = free_ctl(p, *mov[p["id"]])
        elif not p["id"].startswith("horn_"):
            q = [t for t in ut if ac._bb_overlap(sh, t, 0.0)]
            if q:
                r = ac._recut(ac._cut(sh, q), q)
                if r.volume < sh.volume - 0.05:
                    sh = r
                    p = dict(p, notes=list(p.get("notes") or []) + ["Lleva un agujero de lado a lado por la línea de la bisagra: por ahí pasa el alambre que une las dos mitades del elevador."])
        if prof and p["group"] == "fuselage":
            for pad, cut in prof:
                if not ac._bb_overlap(sh, pad):
                    continue
                b = pad.bounding_box()
                if p.get("span") and p["span"][0] < b.min.X and b.max.X < p["span"][1]:
                    sh = ac._single(sh.fuse(pad))
                sh = ac._cut(sh, cut)
        if tl:
            sh = ac._verify_cut(ac._cut(sh, tl), tl)
        if sh is p["shape"]:                                      # (sin cambios)
            if remesh and not p.get("mirror_of") and name not in pl.surfs:
                ac._hook("fine_mesh")(sh)
            out.append(p)
            continue
        if len(sh.solids()) > 1:
            sh = max(sh.solids(), key=lambda s: s.volume)
        if name == "fuselage" and ac._hook("fine_mesh") and ac.is_v3(d):
            ac._hook("fine_mesh")(sh)
            if tl:                                                # dos cajas casi paralelas dejan a veces una cara de centésimas y la malla sale abierta: con una caja por varilla no pasa
                from mech3d import aircraft_body as bd
                q = bd._mesh_open(sh)
                if q:
                    t1 = [t for l in res["links"] if l["ok"] for t in exit_tool(pl, l, True) if ac._bb_overlap(p["shape"], t)] + [t for t in _ring_tools(d, res) if ac._bb_overlap(p["shape"], t)]
                    s1 = ac._verify_cut(ac._cut(p["shape"], t1), t1)
                    s1 = max(s1.solids(), key=lambda s: s.volume)
                    ac._hook("fine_mesh")(s1)
                    if s1.is_valid and bd._mesh_open(s1) < q:
                        sh = s1
        note = "Lleva la ranura por donde sale la varilla del mando." if name == "fuselage" and tl else \
            "Lleva la ranura del cuerno (la lengüeta del cuerno entra ahí, con pegamento)." if say else \
            "Lleva el hueco del servo, que se atornilla a la tabla." if prof and p["group"] == "fuselage" else None
        q = dict(p, shape=sh, notes=list(p.get("notes") or []) + ([note] if note else []))
        done[p["id"]] = sh
        out.append(q)
    return dict(comp, pieces=out, warns=warns)


def pieces(d, res):
    """Piezas nuevas de la parte «radio»: cuernos, bandejas y guías."""
    out, slot = [], 0
    pl = res["_pl"]

    def add(pid, name, shape, base, ex, notes, orient, **kw):
        p = ac._piece(pid, name, "radio", ac._single(shape), [tuple(base)], ex, solid_mode=True, fallback=True)
        p["notes"], p["orient_text"] = notes, orient
        p.update(kw)
        out.append(p)
    for l, c, G in horns(d, res):
        slot += 1
        if not ac._want(slot):
            continue
        sh, base = horn_shape(G)
        hh = G["holes"]
        k = min(range(len(hh)), key=lambda i: abs(hh[i] - l["horn"]["h"]))
        add("horn_" + c.id.replace(".", "_"), f"Cuerno de {c.name.lower()}", sh, base, [float(v) for v in G["n"] * 30.0 + G["x"] * 12.0],
            [f"Se pega al mando por su base, justo detrás de la bisagra; la lengüeta entra en la ranura." if G["tab"] else "Se pega al mando por su base, justo detrás de la bisagra.",
             f"Usa el agujero nº {k + 1} contando desde la base ({rl._n(l['horn']['h'], 1)} mm de la bisagra). Varilla: {rl._n(l['len'], 1)} mm entre agujeros.",
             "Imprímelo tumbado y macizo (100 % de relleno): así aguanta mucho más."],
            "Tumbado de lado, agujeros en vertical (sin soportes)", control=c.id)
    for i, g in enumerate(trays(d, res)):
        slot += 1
        if not ac._want(slot):
            continue
        nm = " y ".join(rl.sname(s, res).lower().replace("servo de ", "") for s, _ in g["q"])
        v = g.get("view")
        add(f"servo_tray_{i + 1}", ac._twin().tname("Bandeja de servos", v[0]) if v else "Bandeja de servos" + (f" {i + 1}" if i else ""), tray_shape(d, res, g), (0, 0, -1.0), (0, 0, 70),
            [f"Sujeta el servo de {nm}: las orejas apoyan encima y se atornillan con los tornillos del servo.",
             f"Va plana dentro del {'cuerpo ' + ('derecho' if v[0] == 'R' else 'izquierdo') if v else 'fuselaje'}, de {g['x0']:.0f} a {g['x1']:.0f} mm del morro y a Z = {g['z1']:.0f} mm. Pégala a las paredes con epoxi ANTES de cerrar el {'cuerpo' if v else 'fuselaje'}."],
            "Plana sobre la cama (sin soportes)")
    for i, (X, ls) in enumerate(rod_guides(d, res)):
        slot += 1
        if not ac._want(slot):
            continue
        v = ls[0].get("view")
        add(f"rod_guide_{i + 1}", ac._twin().tname(f"Guía de varilla {i + 1}", v[0]) if v else f"Guía de varilla {i + 1}", guide_shape(d, res, X, ls), (-1.0, 0, 0), (0, 0, 55),
            [f"Cuaderna fina que se pega dentro del {'cuerpo ' + ('derecho' if v[0] == 'R' else 'izquierdo') if v else 'fuselaje'} a {X:.0f} mm del morro: la varilla pasa por su ranura y no se dobla al empujar."],
            "Plana sobre la cama (sin soportes)")
    return out


def n_slots(d, res):
    return 1 + sum(1 for l in res["links"] if l["ok"]) + 2


def _sig(d, name):
    """Lo que de `radio` cambia la geometría de esa parte (para la clave de caché)."""
    r = d["radio"]
    q = [[s["id"], s["type"], s["mount"], s["at"], s["pos"], s["turn"], s["flip"], s["arm"], s["links"]] for s in r["servos"]], \
        [[l["id"], l["servo"], l["control"], l["rod"], l["horn"]] for l in r["links"]], r["travel"], r["diff"], r["mix"]
    pose = [[s["id"], "acostado", 1] for s in r["servos"] if s.get("pose") == "flat"]      # sólo los acostados: lo demás conserva su clave (el número cambia si cambia la forma del hueco)
    if pose:
        q += (pose,)
    if name == "radio":
        return ac._ck("radio", 2, q + (([[s["id"], s["xc"]] for s in r["servos"] if "xc" in s],) if any("xc" in s for s in r["servos"]) else ()), ac._geo_key({k: v for k, v in d.items() if k != "radio"}), d["cuts"])
    ls = r["links"] if name == "fuselage" else [l for l in r["links"] if l["control"].split(".")[0] == name]
    ids = {l["control"] for l in r["links"]}
    half = any(i[:-1] + {"R": "L", "L": "R"}.get(i[-1:], "?") not in ids for i in ids if not i.endswith(".C"))      # una mitad sin servo: alambre en U, que puede cruzar cualquier pieza
    xc = [[s["id"], s["xc"]] for s in r["servos"] if s.get("xc") is not None]
    return ac._ck(name, 2, q, d["cuts"], d.get("mass"), *([xc] if xc else [])) if ls or half else None


SEP = "~radio~"


def components(d, inner):
    """Envoltorio de aircraft._components para un diseño con `radio` (en los tres modos: plan, trabajo suelto y en serie)."""
    d0 = {k: v for k, v in d.items() if k != "radio"}
    job = getattr(ac._JOBCTX, "job", None)
    if job is not None and job.get("plan"):
        out = []
        for name, c in inner(d0):
            sg = _sig(d, name) if c.get("_key") else None
            out.append((name, dict(c, _key=f"{c['_key']}{SEP}{sg}") if sg else c))
        return out + [("radio", {"pieces": [], "warns": [], "info": {}, "_key": "radio" + SEP + _sig(d, "radio"), "_skip": True})]
    if job is not None:
        base, _, sg = str(job.get("key")).partition(SEP)
        full = job["key"]
        if base == "radio":
            return [("radio", dict(_radio(d), _key=full))]
        job["key"] = base
        try:
            out = []
            for name, c in inner(d0):
                if sg and c.get("_key") == base and not c.get("_skip"):
                    c = dict(_apply(d, plan(d), name, c), _key=full)
                out.append((name, c))
            return out
        finally:
            job["key"] = full
    res = plan(d)
    return [(name, _apply(d, res, name, c) if _sig(d, name) else c) for name, c in inner(d0)] + [("radio", _radio(d))]


def _radio(d):
    res = plan(d)
    return {"pieces": pieces(d, res), "warns": [w["text"] for w in res["warnings"] if w["level"] == "red"], "info": {}}


# ----------------------------------------------------------------------------------------------------------- datos y LEEME
def stats(d):
    res = plan(d)
    return {"servos": len(res["servos"]), "mass_g": res["mass_g"], "horns": sum(1 for l in res["links"] if l["ok"]), "trays": len(trays(d, res)),
            "guides": len(rod_guides(d, res)), "ok": res["ok"], "masses": res["masses"]}


def readme(d):
    """Apartado «Servos y mandos» del LEEME."""
    res = plan(d)
    L = ["", "SERVOS Y MANDOS", "=" * 60]
    add = L.append
    by_c = {c["id"]: c for c in res["controls"]}
    add("Medidas típicas de servos genéricos: mide los tuyos antes de imprimir. Largo de varilla = distancia entre los dos agujeros.")
    add("")
    add("A) ENLACES")
    for l in res["links"]:
        if not l["ok"]:
            continue
        s = next(q for q in res["servos"] if q["id"] == l["servo"])
        c, R = by_c[l["control"]], rl.table()["rods"][l["rod"]["kind"]]
        hh = l["horn"]["holes"]
        add(f"   - {c['name']}: {s['name'].lower()}, canal {s['ch']}{' INVERTIDO' if s['reverse'] else ''}.")
        add(f"     {R['name']} de {rl._n(l['rod']['d'], 1)} mm, {rl._n(l['len'], 1)} mm entre agujeros. Brazo: agujero a {rl._n(s['arm']['len'])} mm del eje. "
            f"Cuerno: agujero a {rl._n(l['horn']['h'], 1)} mm de la bisagra (el {1 + min(range(len(hh)), key=lambda i: abs(hh[i] - l['horn']['h']))}.º).")
        add(f"     Recorrido: {rl._n(c['range'][1])}° {'a la derecha' if c['type'] == 'rudder' else 'arriba'} y {rl._n(-c['range'][0])}° {'a la izquierda' if c['type'] == 'rudder' else 'abajo'}.")
    add("")
    add("B) LISTA DE COMPRA")
    for b in res["buy"]:
        add(f"   - {b['qty']} × {b['what']}. {b['detail']}")
    add("")
    add("C) CANALES DE LA EMISORA (orden AETR)")
    for r in res["channels"]:
        add(f"   - Canal {r['ch']}: {r['name']}. Mezclas: {'; '.join(i['text'] for i in r['inputs'])}.{' Salidas: INV (invertido).' if r['reverse'] else ''}"
            + (f" Recorrido: {r['ends']}." if r["ends"] else ""))
        if r["note"]:
            add(f"     {r['note']}")
    add("   Los pesos ya llevan los signos de una emisora EdgeTX / OpenTX (la TX16S): cópialos tal cual.")
    add("   Recorrido: con la palanca a tope, ajusta el mínimo y el máximo del canal en Salidas hasta que el mando se mueva esos grados.")
    add("")
    add("   Cómo dejar lista la emisora:")
    for i, t in enumerate(res["tx"], 1):
        add(f"   {i}. {t['t']}: {t['x']}")
    add("")
    add("D) ORDEN DE MONTAJE")
    st = ["Enciende emisora y receptor (sin hélice), conecta los servos y ponlos en el centro ANTES de atornillar los brazos."]
    if trays(d, res):
        st.append("Atornilla los servos a su bandeja y pégala dentro de su cuerpo antes de cerrarlo: en el izquierdo van el del elevador y el de su timón; en el derecho, el del otro timón y el receptor."
                  if getattr(res["_pl"].F, "ty", 0.0) else "Atornilla los servos a la bandeja y pégala dentro del fuselaje antes de cerrarlo.")
    if any(s["mount"] == "fuselage" for s in res["servos"]) and res["_pl"].F is not None and res["_pl"].F.W < 20:
        st.append("Atornilla los servos a la tabla del fuselaje.")
    if rod_guides(d, res):
        st.append("Pega las guías de varilla en su sitio y pasa por ellas las varillas.")
    if any(s["mount"] != "fuselage" for s in res["servos"]):
        st.append("Mete los servos del ala y de la cola en sus huecos con cola caliente o cinta de doble cara; el brazo queda por fuera.")
    for c, u in u_wires(res):
        t = (f"Une las dos mitades del elevador con alambre de acero de {rl._n(u['d'], 1)} mm: dobla una pata de {rl._n(u['leg'])} mm en ángulo recto, pasa el alambre de lado a lado por el agujero "
             f"que hay en la línea de la bisagra (con la cola ya pegada), y dobla la otra pata igual, con {rl._n(u['span'])} mm entre las dos y las dos hacia atrás. ")
        if c.c.get("rnd"):
            t += ("Acerca cada mitad desde atrás: el alambre entra en la ranura de su frente redondo y la pata en su agujero, con epoxi. " +
                  ("Con las dos mitades en su sitio, mete por la punta la varilla de cada una. " if c.c.get("pin") else "Pon las bisagras de lámina a la vez. " if c.c.get("ca") else ""))
        else:
            t += "Mete cada pata en el agujero del borde de delante de su mitad, con epoxi, a la vez que pones las bisagras. "
        st.append(t + "Las dos mitades tienen que quedar a la misma altura.")
    st += ["Pega los cuernos detrás de la bisagra, con la lengüeta en su ranura.",
           "Con todo en neutro, ajusta cada varilla para que el mando quede recto y ciérrala.",
           "Comprueba los sentidos: palanca a la derecha = alerón derecho arriba; palanca atrás = elevador arriba; timón a la derecha = borde de atrás a la derecha."]
    for i, s in enumerate(st, 1):
        add(f"   {i}. {s}")
    w = [q["text"] for q in res["warnings"] if q["level"] != "info"]
    if w:
        add("")
        add("E) AVISOS")
        L.extend("   - " + q for q in w)
    return "\r\n".join(L) + "\r\n"


# =========================================================================================================== FOAMBOARD
PLY_T = 1.5                      # contrachapado fino o tarjeta plástica para los cuernos


class _Map:
    """Colocación de una pieza de los planos: (mundo) → (u, v del trazado, w = grosor)."""

    def __init__(self, inv, w0, w1, off=(0.0, 0.0), sols=()):
        self.f, self.w0, self.w1, self.off, self.sols = inv, w0, w1, np.asarray(off, float), list(sols)

    def __call__(self, P):
        q = np.asarray(self.f(np.asarray(P, float).reshape(-1, 3)), float)
        q[:, :2] += self.off
        return q


def _maps(d, foam, ctx, parts, finfo):
    """{id de pieza: _Map} de las placas planas (cola y fuselaje). En aviones v3 salen de sus propios sólidos; en los clásicos, de su trazado."""
    out = {}
    if ctx.get("W"):                                              # v3
        for p in parts:
            S = [s for s in p.__dict__.get("sols", []) if hasattr(s, "m") and hasattr(s.m, "inv") and hasattr(s, "C")]
            if not S or p.outline() is None or p.group == "wing":
                continue
            A = np.vstack([np.asarray(s.C[0]) for s in S])
            O = np.asarray(p.outline(), float)
            m = S[0]
            out[p.id] = _Map(m.m.inv, min(s.w0 for s in S), max(s.w1 for s in S), O.min(0) - A.min(0), S)
        return out
    t = foam["thickness"]
    if d.get("type") == "flying_wing":
        return out
    h, v = d["htail"], d["vtail"]
    F = ac.Fus(d["fuselage"], d["wing"]) if d["fuselage"]["on"] else None
    for p in parts:
        if p.id in ("htail", "htail_half"):
            out[p.id] = _Map(lambda P: np.c_[P[:, 1], h["x"] - P[:, 0], P[:, 2] - h["z"] - np.abs(P[:, 1]) * math.tan(math.radians(h["dihedral"]))], -t / 2, t / 2)
        elif p.id == "vtail":
            out[p.id] = _Map(lambda P: np.c_[P[:, 0] - v["x"], P[:, 2] - v["z"], P[:, 1]], -t / 2, t / 2)
        elif F is None or finfo is None:
            continue
        elif p.id.startswith("side_") and "key" not in p.id:
            out[p.id] = _Map(lambda P: np.c_[P[:, 0], P[:, 2] - finfo["zmin"], np.abs(P[:, 1]) - np.array([F.ab(min(max(x, 0.0), F.Ln))[0] for x in P[:, 0]])], -t, 0.0)
        elif p.id.startswith("top_") and hasattr(p, "x0"):
            out[p.id] = _Map(lambda P, a=p.x0: np.c_[P[:, 0] - a, P[:, 1], P[:, 2] - F.H / 2], -t, 0.0)
        elif p.id.startswith("floor_") and "key" not in p.id and hasattr(p, "x0"):
            out[p.id] = _Map(lambda P, a=p.x0: np.c_[P[:, 0] - a, P[:, 1], P[:, 2] - np.array([F.H / 2 - 2 * F.ab(min(max(x, 0.0), F.Ln))[1] for x in P[:, 0]])], 0.0, t)
        elif p.id.startswith("former_") and hasattr(p, "x0"):
            xf, zb = p.x0
            out[p.id] = _Map(lambda P, a=xf, b=zb: np.c_[P[:, 1], P[:, 2] - b, P[:, 0] - a], 0.0, t)
    return out


def _hole(p, m, Q, txt=None, solid=True):
    """Corta en la pieza el polígono Q (en su trazado) si cae dentro; si pisa el borde se queda en una marca. → ¿se cortó?"""
    from mech3d import foamboard as fb
    O = p.outline()
    Q = np.asarray(Q, float)
    if O is None or not fb._pip_many(Q, O).any():
        return False
    for q in p.paths:                                             # ya hay un hueco que lo contiene (cuaderna vaciada)
        if q["type"] == "cut" and q["closed"] and q["pts"] is not O:
            R = np.asarray(q["pts"], float)
            if fb._pip_many(Q, R).all() or (np.abs(Q.min(0) - R.min(0)).max() < 0.6 and np.abs(Q.max(0) - R.max(0)).max() < 0.6):
                return True
    over = any(q["type"] == "cut" and q["closed"] and q["pts"] is not O and fb._pip_many(Q, q["pts"]).any() for q in p.paths)
    if over or not fb._pip_many(Q, O).all() or (ac._seg_dist(Q, np.asarray(O, float), np.roll(np.asarray(O, float), -1, 0)) < 1.0).any():
        p.add("ref", np.vstack([Q, Q[:1]]), name=(txt or "ranura") + ": recorta aquí el borde")
        return False
    p.add("cut", Q, closed=True, hole=True)
    if txt:
        c = Q.mean(0)
        p.text(c[0], c[1] + (Q[:, 1].max() - Q[:, 1].min()) / 2 + 2.6, txt, 2.4)
    if solid and m is not None:
        for s in m.sols:
            R = Q - m.off
            if fb._pip_many(R, s.C[0]).all():
                from mech3d.foam_v3 import _ccw
                s.C.append(_ccw(R)[::-1])
                break
    return True


def _pierce(p, m, segs, r):
    """Hueco alargado por donde una varilla (sus posiciones de tope a tope) atraviesa la pieza. → polígono o None."""
    P = []
    for A, H in segs:
        n = int(max(np.linalg.norm(H - A) / 1.5, 60))
        q = m(A + (H - A) * np.linspace(0, 1, n)[:, None])
        k = (q[:, 2] > m.w0 - 0.8) & (q[:, 2] < m.w1 + 0.8)
        P.append(q[k, :2])
    P = np.vstack(P) if P else np.zeros((0, 2))
    if len(P) < 2:
        return None
    from mech3d import foamboard as fb
    O = np.asarray(p.outline(), float)
    P = P[fb._inside_tol(P, O, r + 2)]
    if len(P) < 2:
        return None
    a = np.linspace(0, 2 * np.pi, 10, endpoint=False)
    k = _hull(np.vstack([P + r * np.array([math.cos(x), math.sin(x)]) for x in a]))
    return k


def _foam_plan(d, foam):
    return rl.check(dict(d, _foam=foam), "foamboard")


def foam_parts(d, foam, ctx, wc, parts, tramos, finfo):
    """Gancho de foamboard._finish: añade a los planos los huecos, las marcas, los cuernos y la bandeja del bloque `radio`."""
    from mech3d import foamboard as fb
    res = _foam_plan(d, foam)
    if not res:
        return
    ctx["radio"] = res
    pl, rs, t = res["_pl"], res["_rs"], foam["thickness"]
    maps = _maps(d, foam, ctx, parts, finfo)
    by = {p.id: p for p in parts}
    for p in parts:
        if p.__dict__.get("twin"):                                # dos cuerpos: cada pieza del cuerpo sale en los dos (foam_twin.pair)
            p.body_y = float(ctx["twin"])
    for w in res["warnings"]:
        if w["level"] == "red":
            ctx["warn"]("warn", w["text"])
    # --- huecos de servo que atraviesan una placa (cola) o la tabla del fuselaje
    for s in res["servos"]:
        q = rs.pose.get(s["id"])
        if q is None or s["mount"] == "wing" or s["surface"] in ("wing", "wing2", "wing3") and s["mount"] != "fuselage":
            continue
        T = q.T
        flat = s["mount"] == "fuselage" and abs(q.w[1]) > 0.5
        if s["mount"] == "fuselage" and not flat:
            continue
        C = [q.o + q.w * (T["H"] / 2) + q.u * a + q.v * b for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)) for a, b in [(a * (T["L"] / 2 + 0.3), b * (T["W"] / 2 + 0.3))]]
        for p in parts:
            m = maps.get(p.id)
            if m is None or (p.group not in ("htail", "vtail") if not flat else p.group != "fuselage"):
                continue
            Q = _side(p, m, np.array(C))
            z = _side(p, m, np.array([q.o, q.o + q.w * T["H"]]))[:, 2]
            if max(z) < m.w0 or min(z) > m.w1:
                continue
            _hole(p, m, Q[:, :2], f"servo {T['short']}")
    # --- ranuras para las varillas en costados, techo, piso y cuadernas
    n = 0
    for l in res["links"]:
        if not l["ok"] or not l.get("exit"):
            continue
        L = l["_L"]
        segs = [(L.A(x), L.H(L.delta(x) or 0.0)) for x in np.linspace(max(l["th_dn"] if l["th_dn"] < l["th_up"] else l["th_up"], L.th_lim[0]),
                                                                       min(max(l["th_up"], l["th_dn"]), L.th_lim[1]), 7)]
        for p in parts:
            m = maps.get(p.id)
            if m is None or p.group not in (("fuselage", "former", "hatch", "canopy", "key" if p.id.startswith("side_key") else "fuselage") if ac._twin().new(d) else ("fuselage", "former", "hatch")):
                continue
            two = p.__dict__.get("body_y")
            sg = [tuple(_flip(p, np.array(g))) for g in segs] if p.qty == 2 or two else segs
            Q = _pierce(p, m, sg, l["rod"]["d"] / 2 + 1.2)
            if Q is not None and two and not p.sols[0].both and l["control"].startswith("vtail"):      # dos cuerpos: techo y cuadernas valen para los dos; si la ranura del timón de un lado y la del otro casi se tocan, una sola
                g2 = [tuple(np.array(g) * (1, -1, 1) + (0, 2 * two, 0)) for g in sg]
                R = _pierce(p, m, g2, l["rod"]["d"] / 2 + 1.2)
                if R is not None and (np.maximum(Q.min(0), R.min(0)) - np.minimum(Q.max(0), R.max(0)) < 1.5).all():
                    Q = _pierce(p, m, sg + g2, l["rod"]["d"] / 2 + 1.2)
            if Q is not None and _hole(p, m, Q, "varilla de mando"):
                n += 1
                if two and "varilla" not in p.how:
                    p.how += " La ranura «varilla de mando» sólo hace falta por donde pasa una varilla: en las demás copias, tápala con cinta."
                elif p.qty == 2 and "varilla" not in p.how:
                    p.how += " La ranura «varilla de mando» sólo hace falta en el lado de su varilla: tapa la otra con cinta."
    # --- cuernos: plantilla + ranura en el mando
    for l, c, G in horns(d, res):
        P2, z = _horn_card(G, t)
        nm = rl.cname({"id": c.id, "name": c.name}, res) if any((q["follows"] or {}).get("how") == "una sola pieza" and q["follows"]["id"] == c.id for q in res["controls"]) else c.name
        p = fb.Part("horn_" + c.id.replace(".", "_"), f"Cuerno de {nm.lower()}", "radio", foam=False,
                    where=f"En el {c.name.lower()}, {'por la cara de arriba' if l['horn']['side'] > 0 else 'por la cara de abajo'}, justo detrás de la bisagra (ranura «cuerno»)."
                    if not c.surf.vert else f"En el {c.name.lower()}, por el lado {'derecho' if l['horn']['side'] > 0 else 'izquierdo'}, justo detrás de la bisagra (ranura «cuerno»).",
                    how=f"Plantilla: córtalo en contrachapado de {PLY_T:g} mm o en una tarjeta plástica. Haz los agujeros con una broca de {rl._n(rl.pin_d(l['rod']) + 0.2, 1)} mm; "
                        f"la varilla va en el que está a {rl._n(l['horn']['h'], 1)} mm de la bisagra. Mete la pata en la ranura y pégala.")
        p.add("cut", P2, closed=True)
        for h in G["holes"]:
            p.add("cut", fb._circle(G["xo"], h, G["d"] / 2, 12), closed=True, hole=True)
        p.add("ref", [[G["x0"], z], [G["x0"] + 10.0, z]], name="hasta aquí entra en la espuma")
        p.label()
        if ctx.get("W"):
            from mech3d.foam_v3 import Flat, Sol, _put
            _put(p, Sol([P2] + [fb._circle(G["xo"], h, G["d"] / 2, 12) for h in G["holes"]], Flat(G["o"], G["x"], G["n"], G["y"]), -PLY_T / 2, PLY_T / 2, both=False))
        parts.append(p)
        _horn_slot(d, foam, ctx, wc, parts, tramos, maps, res, l, c, G)
    # --- carenado de los servos acostados del ala que asoman
    from mech3d import foam_servo
    parts += foam_servo.parts(d, foam, ctx, wc, res)
    # --- bandeja de servos
    for i, g in enumerate(trays(d, res)):
        P = [(x, y) for x, y in g["pts"]] + [(x, -y) for x, y in g["pts"][::-1]]
        nm = " y ".join(rl.sname(s, res).lower().replace("servo de ", "") for s, _ in g["q"])
        v = g.get("view")
        p = fb.Part(f"servo_tray_{i + 1}", ac._twin().tname("Bandeja de servos", v[0]) if v else "Bandeja de servos" + (f" {i + 1}" if i else ""), "radio",
                    where=f"Plana dentro del {'cuerpo ' + ('derecho' if v[0] == 'R' else 'izquierdo') if v else 'fuselaje'}, de X = {g['x0']:.0f} a {g['x1']:.0f} mm, con su cara de arriba a {g['z1'] - (finfo or {}).get('zmin', 0):.0f} mm del punto más bajo del fuselaje.",
                    how=f"Sujeta los servos de {nm}. Pégala a los dos laterales antes de cerrar el techo; refuerza los agujeros de los tornillos con un trocito de contrachapado.")
        x0 = min(x for x, _ in P)
        S = lambda Q: [[x - x0, y] for x, y in Q]
        p.add("cut", S(P), closed=True)
        H = []
        for s, q in g["q"]:
            T, X, Y = q.T, float(q.center[0]), float(q.center[1])
            H.append(fb._rect(X - T["L"] / 2 - 0.3, Y - T["W"] / 2 - 0.3, X + T["L"] / 2 + 0.3, Y + T["W"] / 2 + 0.3))
            p.add("cut", S(H[-1]), closed=True, hole=True)
            p.text(X - x0, Y, T["short"], 3)
            for a in (1, -1):
                p.add("ref", S(fb._circle(X + a * ((T["L"] + T["ears"]) / 4), Y, 0.8, 8)), closed=True, name="tornillo")
        p.glue_mm = 2 * (g["x1"] - g["x0"])
        p.label(at=(3.0 + 2, 0.0))
        if ctx.get("W"):
            from mech3d.foam_v3 import Flat, Sol, _put
            zt = g["z1"] if g["up"] else g["z0"] + t
            _put(p, Sol([P] + H, Flat((0, v[1] if v else 0, zt), (1, 0, 0), (0, 1, 0), (0, 0, 1)), -t, 0.0, both=False))
        parts.append(p)


def _flip(p, P):
    """Las piezas ×2 (una en espejo) se dibujan por el lado derecho: los puntos de la izquierda se reflejan. Con dos cuerpos, lo del izquierdo se lleva
    antes al derecho, que es donde está el dibujo."""
    P = np.array(P, float)
    ty = p.__dict__.get("body_y")
    if ty:
        P[:, 1] -= math.copysign(ty, P[len(P) // 2:, 1].mean())
        if p.sols[0].both and P[len(P) // 2:, 1].mean() < 0:
            P[:, 1] *= -1
        P[:, 1] += ty
        return P
    return P * np.array([1.0, -1.0, 1.0]) if p.qty == 2 and P[len(P) // 2:, 1].mean() < 0 else P


def _side(p, m, P):
    return m(_flip(p, P))


def _horn_card(G, t):
    """Contorno (cuerda, altura sobre la bisagra) del cuerno de tarjeta: mástil + pata que atraviesa la espuma."""
    x0, z0 = G["x0"], min(G["z0"], G["z1"])
    r = G["d"] / 2 + 2.6
    pts = [(x0, z0), (x0 + 13.0, z0), (x0, z0 + 1.0), (x0 + 13.0, z0 + 1.0)]
    for h in (G["holes"][0], G["holes"][-1]):
        pts += [(G["xo"] + r * math.cos(a), h + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)]
    H = _hull([(x, max(z, z0)) for x, z in pts])
    # la pata entra en la ranura del mando: 10 mm de largo y casi todo el grosor
    i = int(np.argmin([(x - x0) ** 2 + (z - z0) ** 2 for x, z in H]))
    H = np.roll(H, -i, 0)                                         # empieza en la esquina de la base, antihorario: sigue la base hacia atrás
    return np.vstack([H[:1], [[x0, z0 - t + 0.5], [x0 + 10.0, z0 - t + 0.5], [x0 + 10.0, z0]], H[1:]]), z0


def _horn_slot(d, foam, ctx, wc, parts, tramos, maps, res, l, c, G):
    """Ranura «cuerno» en la pieza de espuma del mando."""
    from mech3d import foamboard as fb
    s = res["_rs"].ls[l["id"]]
    w = PLY_T / 2 + 0.15
    if c.kind.startswith("wing"):
        W = ctx["W"][c.kind] if ctx.get("W") else wc
        tr = [(a, b) for a, b, _ in W.tr] if ctx.get("W") else tramos
        k = next((i for i, (a, b) in enumerate(tr) if a - 1e-6 <= s <= b + 1e-6), None)
        if k is None:
            return
        p = W.tr[k][2]["skin"] if ctx.get("W") else next((q for q in parts if q.id == f"wing_{k + 1}"), None)
        wedge = W.tech and res["_pl"].foam.wedge(c, s)
        if wedge:                                                 # mando en cuña: el cuerno va en su cara de abajo (o en la de arriba, si se puso por arriba)
            up = l["horn"]["side"] >= 0
            own = [q for q in parts if (getattr(q, "wing", None) or "wing") == c.kind]
            p = next((q for q in own if q.__dict__.get("role") == "low" and q.id.split("_low_")[1].split("_")[0] == str(k + 1) and q.span[0] - 1 <= s <= q.span[1] + 1), None) if not up else \
                next((q for q in own if q.__dict__.get("role") == "top" and q.id.endswith(f"_{k + 1}")), p)
        if p is None or p.__dict__.get("horn_done") == round(s, 1):
            return                                                # la pieza es ×2 (en espejo): la ranura del otro lado es la misma
        p.horn_done = round(s, 1)
        xh, dy = c._x(s), 1.0 * w
        a, b = tr[k]
        if (getattr(W, "method", None) or foam["wing_method"]) == "ft_fold":
            fr = fb.Frame(W, a, b)

            def uv(y, x):
                y = min(max(y, a), b)
                q = fb.fold_section(W, y, fr.cosL)
                return [fr.a(y, x), fb._v_up(q, x) if wedge and l["horn"]["side"] >= 0 else fb._v_low(q, x)]
            if wedge and l["horn"]["side"] < 0:
                from mech3d import foam_wing
                g, (sa, sb) = foam_wing.low_pts(W, a), (p.span if p is not None else (a, b))
                uv = lambda y, x: g(min(max(y, sa), sb), x)
        else:
            uv = fb._plate_P(W, a)
        Q = [uv(s - dy, xh + G["x0"]), uv(s + dy, xh + G["x0"]), uv(s + dy, xh + G["x0"] + 10.2), uv(s - dy, xh + G["x0"] + 10.2)]
        if wedge and l["horn"]["side"] < 0:                       # (recta en el sentido del vuelo, aunque el borde de ataque vaya en flecha)
            A, B, e = np.array(uv(s, xh + G["x0"])), np.array(uv(s, xh + G["x0"] + 10.2)), np.array([w, 0.0])
            Q = [A - e, A + e, B + e, B - e]
        _hole(p, None, Q, "cuerno", solid=False)
        return
    C = np.array([G["o"] + G["x"] * x + G["y"] * y + G["n"] * (min(G["z0"], G["z1"]) - foam["thickness"] / 2)
                  for x, y in ((G["x0"], -w), (G["x0"] + 10.2, -w), (G["x0"] + 10.2, w), (G["x0"], w))])
    for p in parts:
        m = maps.get(p.id)
        if m is None or p.group != c.kind or p.__dict__.get("horn_done"):
            continue
        q = _side(p, m, C)
        if q[:, 2].min() < m.w0 - 3 or q[:, 2].max() > m.w1 + 3:
            continue
        if _hole(p, m, q[:, :2], "cuerno"):
            if p.qty == 2:
                p.horn_done = True
            return


def foam_texts(d, foam, res):
    """Gancho de foamboard.plans: materiales, pasos y notas con los servos de verdad. Cambia `res` (los planos terminados)."""
    r = _foam_plan(d, foam)
    if not r:
        return res
    sm = res["summary"]
    num = {p["id"]: p["num"] for p in res["parts"]}
    ids = lambda pre: [n for i, n in num.items() if i.startswith(pre)]
    from mech3d import foamboard as fb

    def pz(pre):
        t = fb._nums_txt(ids(pre))
        return f" ({t})" if t else ""
    M = [m for m in sm["materials"] if not m.startswith(("Electrónica:", "Varillas de mando", "1 cable en Y para llevar el gas"))]
    M += [f"{b['qty']} × {b['what']}. {b['detail']}" for b in r["buy"]] + ["Motor o turbina, variador y batería (arriba)",
                                                                     f"Contrachapado de {PLY_T:g} mm o tarjeta plástica para los cuernos"]
    ctr = "enciende la emisora y el receptor (sin hélice), conecta los servos y ponlos en el centro antes de atornillar los brazos."
    st, S, two = sm["steps"], [], bool(ac._twin().y(d))
    body = next((i for i, x in enumerate(st) if x.startswith(("Fuselaje", "Cuerpo", "Tabla", "Haz dos cuerpos"))), None)
    if ids("servo_tray"):                                         # va dentro: se prepara antes de armar el fuselaje, no después de cerrarlo
        t = f"Bandeja de servos{pz('servo_tray')}, antes de cerrar {'los cuerpos' if two else 'el fuselaje'}: {ctr} {'En el cuerpo izquierdo van el del elevador y el de su timón; en el derecho, el del otro timón y el receptor. ' if two else ''}Atorníllalos en la bandeja y pégala entre los laterales con las cuadernas; el techo se pone después."
        if body is None:
            S.append(t)
        else:
            st.insert(body, t)
    else:
        S.append("Servos y mandos: " + ctr)
    from mech3d import foam_servo
    W = foam_servo.by_wing(r)
    for k in W:
        S.append((f"{ac.surf_names(d, k)[0]}, servos. " if len(W) > 1 else "Servos del ala. ") + foam_servo.text(r, k, ids(f"servo_fairing_{k}_")))
    if any(s["mount"] == "tail" for s in r["servos"]):
        S.append("Mete los servos de la cola en sus huecos con cola caliente; el brazo queda por fuera y el cable va con cinta.")
    S.append(f"Cuernos{pz('horn')}: corta las plantillas en contrachapado o tarjeta, mete la pata en la ranura «cuerno» y pégalos.")
    c = {q["id"]: q for q in r["controls"]}
    S.append("Varillas (entre agujeros): " + "; ".join(f"{rl.cname(c[l['control']], r).lower()} {rl._n(l['len'], 1)} mm" for l in r["links"] if l["ok"]) +
             ". Pásalas por las ranuras «varilla de mando» y ajústalas con todo en neutro.")
    S.append("Prueba los sentidos: palanca a la derecha = alerón derecho arriba; palanca atrás = elevador arriba; timón a la derecha = borde de atrás a la derecha.")
    k = next((i for i, x in enumerate(st) if x.startswith("Equilibra")), max(len(st) - 2, 0))
    st[k:k] = S
    sm["materials"] = M
    if "steps_total" in sm:
        sm["steps_total"] = len(st)
    res["radio"] = {"servos": len(r["servos"]), "mass_g": r["mass_g"], "masses": r["masses"], "ok": r["ok"]}
    return res
