"""BALSA: avión de perfil: el cuerpo es una plancha (docs/avion/specs/balsa_todos.md §1.2). Encargo B.

Tres capas de balsa de 4 pegadas, la de en medio con la veta de pie, y contrachapado por las dos caras del morro hasta detrás del ala. El motor va en un cortafuegos atravesado, y el
tren en una placa igual por debajo: los dos se encajan en lengüetas del contrachapado. El ala, de una pieza, entra por una ventana. La batería y el variador van a los lados.
Sólo biblioteca estándar y numpy.
"""
import numpy as np

from mech3d import balsa_calc as bc, balsa_geo as geo, balsa_mass, balsa_sheets as sh, foam_v3 as v3
from mech3d.balsa_gondola import mount, put_buy

R = geo.RULES
CORE = 4                                                        # cada capa de balsa
NOTCH = 11.0                                                    # hueco detrás del cortafuegos para las tuercas del motor
BACK = 18.0                                                     # lo que sigue el contrachapado por detrás del ala


def _x_wing(kit):
    S = kit.SS["wing"]
    return S.x0, S.x0 + S.cr


def check(kit, comp, b, acro):
    """La plancha a flexión de lado: la deriva tira con 0,6 de la carga de la cola. Y el cortafuegos, por sus lengüetas y escuadras."""
    d, SS, F, W = kit.d, kit.SS, kit.F, kit.wings[0].z
    if "n" not in W:
        return {"use": {}, "bad": None}
    M, n = d["mass"]["target_g"] / 1000, W["n"]
    V, x = SS.get("vtail"), _x_wing(kit)[1] + BACK
    t = 3 * geo.t_real(b, "balsa", CORE)
    arm = (V.x0 + 0.3 * V.cr if V is not None else F.Ln) - x
    H = 2 * float(F.ab(x)[1])
    side = 0.6 * bc.tail_load(M, n)
    # de lado sólo trabajan las dos capas de fuera, que llevan la veta a lo largo
    c = geo.t_real(b, "balsa", CORE)
    W2 = H * (t ** 3 - c ** 3) / (6 * t)
    T, tp = 1.5 * 2 * M * bc.G, geo.t_real(b, "ply", 3)
    use = {"plancha, de lado": side * max(arm, 10.0) / W2 / bc.LIM["balsa"]["bend"], "plancha, de canto": bc.rect_bend(bc.tail_load(M, n) * max(arm, 10.0), 2 * c, H, "balsa"),
           "lengüetas del cortafuegos": bc.glued(T, 2 * 2 * 2 * 8.0 * tp, "wood"), "escuadras del cortafuegos": bc.glued(1.5 * 15 * bc.G * 0.12 * 20 / 9, 2 * 25 * tp, "wood")}
    return {"use": use, "bad": next((("cuerpo", round(v, 2)) for v in use.values() if v > 1), None)}


def stations(kit, comp, b):
    return {}


def split_plank(p, U, U2, model, b, ctx):
    """Las capas de la plancha, a tablas: cortes rectos (van pegadas entre sí, no hace falta más), lejos de las ranuras de las correas y sin que caigan en línea los de dos tiras seguidas."""
    out, last = [(p.out, p.holes, p.marks)], []
    if np.ptp(p.out[:, 1]) > U[1] + 1e-6:
        for y in sh._strips(p.out, p.holes, p.marks, U[1]):
            out = sh._apply(out, [(p.out[:, 0].min() - 3, y), (p.out[:, 0].max() + 3, y)])
    res = []
    for o, holes, marks in out:
        x0, x1 = float(o[:, 0].min()), float(o[:, 0].max())
        if x1 - x0 <= U[0] + 1e-6:
            res.append((o, holes, marks))
            continue
        no = [(float(h[:, 0].min()) - 3.5, float(h[:, 0].max()) + 3.5) for h in p.holes if np.ptp(h[:, 0]) < 60]
        for near in (25.0, 0.0):
            free = lambda X, near=near: np.all([(X < a) | (X > c) for a, c in [*no, *((q - near, q + near) for q in last)]] + [np.ones(len(X), bool)], axis=0)
            cs = sh._places(x0, x1, U[0], 0.0, free)
            if cs is not None:
                break
        if cs is None:
            return None
        got = [(o, holes, marks)]
        for c in cs:
            got = sh._apply(got, [(c, float(o[:, 1].min()) - 3), (c, float(o[:, 1].max()) + 3)])
        res, last = res + got, list(cs)
    return res, []


sh.SPLITS["plancha"] = split_plank


def blunt(P, w=2.4):
    """La ventana del ala, sin acabar en punta por detrás: el borde de salida de verdad mide un par de milímetros."""
    P = geo.ccw(P)
    n, i, j = len(P), int(np.argmin(P[:, 0])), int(np.argmax(P[:, 0]))
    path = lambda a, c: np.array([P[q % n] for q in range(a, c + 1 if c >= a else c + n + 1)])
    lo, up = path(i, j), path(j, i)[::-1]                       # (antihoraria: por abajo hacia atrás, por arriba hacia delante)
    x = np.unique(np.r_[lo[:, 0], up[:, 0]])
    a, c = np.interp(x, lo[:, 0], lo[:, 1]), np.interp(x, up[:, 0], up[:, 1])
    if x[-1] - x[-2] < 1.0:                                      # (el final, un canto recto: ahí las dos líneas tienen dos alturas)
        a[-1], c[-1] = a[-2], c[-2]
    m, h = (a + c) / 2, np.where(x > x[0] + 0.3 * (x[-1] - x[0]), np.maximum(c - a, w), c - a) / 2
    return geo.ccw(geo.tidy(np.vstack([np.c_[x, m - h], np.c_[x, m + h][::-1]]), 0.5))


def build(d, b, SS, F, wi, ctx):
    kit = ctx["kit"]
    from mech3d import aircraft_body as body
    from mech3d.balsa_sheets import usable
    E = balsa_mass.elec(d, ctx.get("raw"))
    tc, tp, tb = geo.t_real(b, "balsa", CORE), geo.t_real(b, "ply", 3), geo.t_real(b, "birch", 3)
    need = kit.call(kit.one("tail"), "needs", kit, kit.one("tail"), b) or {}
    X1 = float(need.get("X1") or F.Ln)
    a, c = (float(q) / 2 for q in str(d["fuselage"]["firewall"]["pattern"]).split("x"))
    x0 = 2 * tb                                                 # el cortafuegos, dos capas, delante de la plancha
    zm = float(F.zc(0.0))
    hh = c + 17.0
    k = lambda x: (lambda q: q * q * (3 - 2 * q))(min(max(1 - (x - x0 - 8) / 70.0, 0.0), 1.0))       # el morro, tan alto como el cortafuegos
    top = lambda x: float(F.zc(x) + F.ab(x)[1]) * (1 - k(x)) + max(zm + hh, float(F.zc(x) + F.ab(x)[1])) * k(x)
    bot = lambda x: float(F.zc(x) - F.ab(x)[1]) * (1 - k(x)) + min(zm - hh, float(F.zc(x) - F.ab(x)[1])) * k(x)
    win = blunt(np.array(wi["union"]["raiz"], float))
    # con el ala muy arriba o muy abajo, la plancha crece un poco ahí: que por encima y por debajo de la ventana queden 16 mm de madera
    (w0, z0), (w1, z1), top0, bot0 = win.min(0), win.max(0), top, bot
    near = lambda x: (lambda q: q * q * (3 - 2 * q))(min(max(1 - max(w0 - x, x - w1, 0.0) / 80.0, 0.0), 1.0))
    top = lambda x: top0(x) + max(z1 + 16.0 - top0(x), 0.0) * near(x)
    bot = lambda x: bot0(x) - max(bot0(x) - z0 + 16.0, 0.0) * near(x)
    g = np.linspace(x0, X1, 160)
    T, B = geo.simplify(np.c_[g, [top(x) for x in g]], 0.05), geo.simplify(np.c_[g, [bot(x) for x in g]], 0.05)
    # --- tren: la placa va cruzada por debajo, en una muesca del canto
    G = body.gear_layout(v3._NoLoop(d), F, SS) if (d.get("gear") or {}).get("kind", "none") not in ("none", "skid") else None
    xg = next((q["x"] for q in G["blocks"]), None) if G else None
    P, J = [], []
    ya = 1.5 * tc                                               # cara de fuera de la balsa
    ts = [zm - c - 11.0, zm + c + 11.0]                         # lengüetas del cortafuegos
    # detrás del cortafuegos, un hueco para las tuercas
    front = [(x0, zm + c + 5.5), (x0 + NOTCH, zm + c + 5.5), (x0 + NOTCH, zm - c - 5.5), (x0, zm - c - 5.5)]
    ring = np.vstack([B, T[::-1], front])

    # --- balsa
    lay = []
    for i, (y, nm, cross) in enumerate(((ya, "de la derecha", False), (tc / 2, "de en medio", True), (-tc / 2, "de la izquierda", False)), start=1):
        U = (lambda Q: np.c_[np.asarray(Q)[:, 1], -np.asarray(Q)[:, 0]]) if cross else (lambda Q: np.asarray(Q, float))
        p = geo.BPart(f"plank_{i}", f"Capa {nm} de la plancha", "nacelle", "balsa", CORE, b, geo.ccw(geo.tidy(U(ring), 0.1)), split="butt" if cross else "plancha", where="El cuerpo entero.",
                      how="La veta va de pie, cruzada con las otras dos." if cross else "La veta va a lo largo.")
        p.put(geo.frame((0, y, 0), (0, 0, 1), (-1, 0, 0)) if cross else geo.frame((0, y, 0), (1, 0, 0), (0, 0, 1)), both=False)
        p.hole(U(win))
        lay.append((p, U))
        P.append(p)
    for (p, U), (q, V) in zip(lay[:-1], lay[1:]):
        J.append(geo.joint(p, p.feat("in", "face", U(ring)), q, q.feat("out", "face", V(ring)), "face", "blanca"))
    # --- contrachapado por las dos caras, a trozos que quepan en la máquina
    xe = min(_x_wing(kit)[1] + BACK, X1 - 30.0)
    room = usable(b, "ply")[0]
    wx0, wx1 = win[:, 0].min(), win[:, 0].max()
    cuts = [x0]
    while xe - cuts[-1] > room - 1:
        cuts.append(cuts[-1] + min(room - 1, max((xe - cuts[-1]) / 2, 60)) if len(cuts) > 1 or (xe - x0) / 2 <= room - 1 else cuts[-1] + room - 1)
    cuts.append(xe)
    i0, i1 = int(np.argmin(win[:, 0])), int(np.argmax(win[:, 0]))
    path = lambda i, j: np.array([win[q % len(win)] for q in range(i, j + 1 if j >= i else j + len(win) + 1)])
    low, up = path(i0, i1), path(i1, i0)[::-1]                  # (la ventana va antihoraria: por abajo hacia atrás, por arriba hacia delante)
    zl, zu = lambda x: float(np.interp(x, low[:, 0], low[:, 1])), lambda x: float(np.interp(x, up[:, 0], up[:, 1]))
    skins = []
    plate = None
    if xg is not None:
        xg = min(max(xg, x0 + 60.0), xe - 45.0)
        plate = (xg - 20.0, xg + 20.0)
        zp = min(bot(x) for x in np.linspace(*plate, 9)) - 0.05  # cara de arriba de la placa, a ras de lo más bajo
    for n, (u, v) in enumerate(zip(cuts[:-1], cuts[1:]), start=1):
        u, v = u + (0.1 if n > 1 else 0.0), v - (0.1 if v < xe else 0.0)
        q = np.unique(np.r_[u, [x for x in np.r_[T[:, 0], B[:, 0]] if u + 0.3 < x < v - 0.3], v])
        inn = lambda x: wx0 + 0.5 < x < wx1 - 0.5
        lowp = [(x, bot(x)) for x in q]
        if plate and u < plate[0] - 3 and plate[1] + 3 < v:     # dos lengüetas para la placa del tren
            tt = []
            for m in (plate[0] + 9.0, plate[1] - 9.0):
                tt += [(m - 5, zp), (m - 5, zp - tb), (m + 5, zp - tb), (m + 5, zp)]
            lowp = [r for r in lowp if r[0] < plate[0] - 0.3] + [(plate[0], bot(plate[0])), (plate[0], zp), *tt, (plate[1], zp), (plate[1], bot(plate[1]))] + [r for r in lowp if r[0] > plate[1] + 0.3]
            has = True
        else:
            has = False
        right = [(v, bot(v))] + ([(v, zl(v)), *[tuple(r) for r in low[::-1] if u < r[0] < v and r[0] > wx0], *([(u, zl(u)), None, (u, zu(u))] if inn(u) else []), *[tuple(r) for r in up if u < r[0] < v], (v, zu(v))] if inn(v) else []) + [(v, top(v))]
        upp = [(x, top(x)) for x in q[::-1]]
        left = []
        if n == 1:
            for z in ts[::-1]:
                left += [(x0, z + 4), (0.0, z + 4), (0.0, z - 4), (x0, z - 4)]
            left = left[:4] + front + left[4:]
        elif inn(u) and not inn(v):
            left = [(u, zu(u)), *[tuple(r) for r in up if r[0] > u], *[tuple(r) for r in low[::-1] if r[0] > u], (u, zl(u))]
        body_ = lowp + right[1:-1] + upp + left
        pcs = [body_]
        if None in body_:                                       # la ventana lo parte en dos tiras, una arriba y otra abajo
            i = body_.index(None)
            pcs = [body_[:i], body_[i + 1:]]
        hole = win if wx0 > u + 1 and wx1 < v - 1 else None
        for m, Q in enumerate(pcs, start=1):
            pid = f"cheek_{n}" + ("" if len(pcs) == 1 else "ab"[m - 1])
            p = geo.BPart(pid, f"Refuerzo del morro {n}" + ("" if len(pcs) == 1 else (" de abajo" if m == 1 else " de arriba")), "nacelle", "ply", 3, b, geo.ccw(geo.tidy(np.array(Q, float), 0.1)), qty=2, mirror=True, grain="free",
                          where="Por las dos caras de la plancha, del morro hasta detrás del ala.", how="Pégalo con cola blanca y peso encima, sobre una mesa plana.")
            p.put(geo.frame((0, ya + tp, 0), (1, 0, 0), (0, 0, 1)))
            if hole is not None and m == 1:
                p.hole(hole)
            J.append(geo.joint(p, p.feat("face", "face", p.out), lay[0][0], lay[0][0].feat(pid, "face", p.out), "face", "blanca"))
            P.append(p)
            skins.append((p, n, has and m == 1))
    # --- cortafuegos: dos capas de abedul atravesadas, con ranuras para las lengüetas del contrachapado
    ym, wy = ya + tp / 2, max(a + 7.0, ya + tp + 9.0)
    w = geo.slot_w(b, "birch", tp)
    slots = [geo.rect(sg * ym - w / 2, z - 4.1, sg * ym + w / 2, z + 4.1) for z in ts for sg in (1, -1)]
    for i, x in ((1, 0.0), (2, tb)):
        p = geo.BPart(f"wall_{i}", "Cortafuegos" + ("" if i == 1 else ", segunda capa"), "nacelle", "birch", 3, b, geo.rect(-wy, zm - hh, wy, zm + hh), holes=mount(d, 0.0, zm) + slots, grain="free", where="Atravesado en el morro: aquí va el motor.",
                      how="Pon las tuercas de garra por detrás antes de pegarlo. Con epoxi: las lengüetas lo atraviesan.")
        p.put(geo.frame((x, 0, 0), (0, 1, 0), (0, 0, 1)), both=False)
        P.append(p)
        c1 = skins[0][0]
        for j, z in enumerate(ts):
            f = c1.feat(f"wall{i}_{j + 1}", "tab", geo.rect(x, z - 4, x + tb, z + 4), 8.0, tb)
            J.append(geo.joint(c1, f, p, p.feat(f"cheek_{j + 1}", "slot", slots[2 * j], w, tb), "tab", "epoxi"))
    J.append(geo.joint(P[-1], P[-1].feat("face", "face", P[-1].out), P[-2], P[-2].feat("back", "face", P[-1].out), "face", "epoxi"))
    y0 = ya + tp + 0.05
    for i, z in enumerate((zm - c - 6.0 - tb, zm + c + 6.0), start=1):
        p = geo.BPart(f"wall_brace_{i}", f"Escuadra del cortafuegos {i}", "nacelle", "birch", 3, b, [(x0 + 0.05, y0), (x0 + 34, y0), (x0 + 34, y0 + 2), (x0 + 3, wy), (x0 + 0.05, wy)], qty=2, mirror=True, grain="free", where="Tumbada, entre el cortafuegos y la plancha, a cada lado.",
                      how="Con epoxi.")
        p.put(geo.frame((0, 0, z), (1, 0, 0), (0, 1, 0)))
        J.append(geo.joint(p, p.feat("cheek", "edge", [(x0 + 1, y0), (x0 + 33, y0)]), skins[0][0], skins[0][0].feat(p.id, "face", [(x0 + 1, z + tb / 2), (x0 + 33, z + tb / 2)]), "edge", "epoxi"))
        P.append(p)
    # --- placa del tren
    if plate:
        x_a, x_b = plate
        by = max(ya + tp + 10.0, 22.0)
        S_ = [geo.rect(m - 5.1, sg * ym - w / 2, m + 5.1, sg * ym + w / 2) for m in (x_a + 9.0, x_b - 9.0) for sg in (1, -1)]
        p = geo.BPart("gear_cross", "Placa del tren", "nacelle", "birch", 3, b, geo.rect(x_a, -by, x_b, by), holes=S_, grain="free", where="Tumbada, cruzada debajo de la plancha.", how="Con epoxi. El alambre del tren se sujeta por debajo con abrazaderas y tornillos.")
        p.put(geo.frame((0, 0, zp - tb), (1, 0, 0), (0, 1, 0)), both=False)
        P.append(p)
        ck = next((q for q, _, h in skins if h), None)
        if ck is not None:
            for j, m in enumerate((x_a + 9.0, x_b - 9.0)):
                J.append(geo.joint(ck, ck.feat(f"gear_{j + 1}", "tab", geo.rect(m - 5, zp - tb, m + 5, zp), 10.0, tb), p, p.feat(f"cheek_{j + 1}", "slot", S_[2 * j], w, tb), "tab", "epoxi"))
        q = d["gear"]
        put_buy(ctx, 2, f"2 ruedas de {geo.num(round(q['wheel_d']))} mm")
        if any(k_["id"] == "wheel_N" for k_ in G["wheels"]):
            put_buy(ctx, 1, f"1 rueda de morro de {round(0.85 * q['wheel_d'])} mm")
        put_buy(ctx, 1, f"Alambre de acero de {geo.num(q['wire_d'])} mm para el tren, con abrazaderas y tornillos")
    # --- ranuras para la correa de la batería: parejas, por debajo del ala o a la altura del eje
    bw = E["batt"]["w"]
    spots, x = [], x0 + 45.0
    zones = [k_ for k_ in [plate] if k_]
    while x < min(_x_wing(kit)[1] + 60, X1 - 120):
        hi = zl(x) - 5 if wx0 - 14 < x < wx1 + 14 and wx0 < x + 20 else top(x) - 6
        if wx0 - 14 < x < wx1 + 14:
            hi = min(zl(min(max(q, wx0), wx1)) for q in (x, x + 20)) - 5
        lo = max(bot(x), bot(x + 20)) + 6
        z = min(max(zm - 2.0, lo + bw / 2 + 5), hi - bw / 2 - 5)
        ok = hi - lo >= bw + 10 and not any(p_ - 8 < x + 20 and x < q_ + 8 and z - bw / 2 - 6 < zp + 8 for p_, q_ in zones) and not any(abs(x + 10 - u_) < 16 for u_ in cuts[1:-1])
        if ok:
            spots.append((x, z, bw))
        elif wx0 - 14 < x < wx1 + 14 and not any(abs(x + 10 - u_) < 16 for u_ in cuts[1:-1]):      # debajo del ala, justa entre la ventana y la panza; si no, de canto
            g_ = [min(max(q, wx0), wx1) for q in np.linspace(x - 4, x + 24, 8)]
            hi, lo = min(zl(q) for q in g_) - 2.5, max(bot(q) for q in np.linspace(x - 4, x + 24, 8)) + 2.5
            lo = max([lo] + [zp + 6.0 for p_, q_ in zones if p_ - 8 < x + 20 and x < q_ + 8])
            for v in (bw, E["batt"]["h"]):
                if hi - lo >= v + 9.2:
                    spots.append((x, (hi + lo) / 2, v))
                    break
        x += 34.0
    wide = [q for q in spots if wx0 - 14 < q[0] < wx1 + 14 and q[2] == bw]
    spots = [q for q in spots if q[2] == bw or not wide]        # (si debajo del ala cabe como en el resto, no se mezclan las dos maneras)
    for x, z, bv in spots:
        for sg in (1, -1):
            H = geo.rect(x, z + sg * (bv / 2 + 3) - 1.6, x + 20, z + sg * (bv / 2 + 3) + 1.6)
            for p, U in lay:
                p.hole(U(H))
            for p, _, _ in skins:
                big = geo.rect(*(H.min(0) - 2.5), *(H.max(0) + 2.5))
                if geo.inside(big, p.out).all() and not any(geo.inside(h, big).any() or geo.inside(big, h).any() for h in p.holes):
                    p.hole(H)
                elif geo.inside(H, p.out).any():                # justo en una junta del contrachapado: esa pareja, fuera
                    ctx["warn"]("info", "Alguna ranura de la correa cae en una junta del contrachapado: ábrela tú con el cúter.")
    for p in P:
        p.stage, p.peso = "plancha" if p.id.startswith(("plank", "cheek")) else "morro", "Cuerpo"
    put_buy(ctx, 4, "4 tornillos M3 con tuerca de garra para el motor")
    put_buy(ctx, 2, "2 correas de velcro para la batería")
    for s_ in ("Cola blanca para madera", "Epoxi de 30 minutos", "Pegamento de cianoacrilato"):
        put_buy(ctx, 1, s_, "glue")
    ctx["warn"]("info", "La batería y el variador van por fuera, uno a cada lado de la plancha: así equilibra también de lado a lado.")
    xa_ = spots[0][0] if spots else 60.0
    xz_ = spots[-1][0] + 20 if spots else 300.0
    if not spots:
        ctx["warn"]("warn", "La batería no cabe a lo alto en la plancha: usa una más estrecha.")
    if any(v < bw for *_, v in spots):
        ctx["warn"]("info", "Debajo del ala, la batería va de canto, con su lado estrecho de arriba abajo: es lo que cabe.")
    at = np.array([q[0] + 10 for q in spots] or [xa_ + 10])

    def bay_at(x):
        """La batería, sólo donde alguna correa la coge: el sitio con ranuras más cercano a `x`."""
        k, reach_ = float(at[np.argmin(np.abs(at - x))]), max(E["batt"]["len"] / 2 - 14.0, 6.0)
        return min(max(x, k - reach_), k + reach_)

    def bat_box(x):
        """(Y, Z del centro, lo que asoma a un lado, lo que mide de alto) de la batería, por fuera de la plancha."""
        _, z, v = min(spots, key=lambda q: abs(q[0] + 10 - x)) if spots else (0, zm, bw)
        d_ = E["batt"]["h"] if v == bw else bw
        return ya + tp + 0.3 + d_ / 2, z, d_, v
    A = 2 * abs(geo.area(ring))
    info = {"bay_at": bay_at, "bat_box": bat_box, "X0": 0.0, "X1": X1, "x_h": X1, "zs": top(X1), "ts": tc, "hinge_x": X1 + 3, "firewall": (0.0, x0), "formers": [], "battery": (min(xa_ + 10, xz_ - 10), max(xz_ - 10, xa_ + 10)), "gate": (99.0, 99.0), "servo_x": X1 - 150.0,
            "esc_x": x0 + 70.0, "bolt_x": _x_wing(kit)[0] + 0.4 * SS["wing"].cr, "plate_z": (0.0, 0.0), "hatch": None, "t_ply": tp, "x_last": X1, "half": lambda x: 1.5 * tc, "inner": lambda x: 0.0, "ztop": lambda x: np.interp(x, *T.T),
            "zbot": lambda x: np.interp(x, *B.T), "lon": lambda x: 0.0, "seat": [], "doublers": [], "deck_area": A, "perfil": {"part": lay[1][0], "layers": [p for p, _ in lay], "y": [-ya, ya], "t": 3 * tc},
            "motor_z": zm, "trays": {"battery": [xa_, xz_], "phi": 0.0, "z": lambda x: 0 * np.asarray(x, float) + (spots[0][1] if spots else zm) - bw / 2 - tp, "servo": None},
            "pasos": [{"key": "plancha", "title": "El cuerpo: la plancha", "wait": "Toda la noche.", "after": "roof", "dir": (0, 1, 0), "far": (0, 60, 0),
                       "text": ["Pega las tres capas de balsa, con la de en medio en el centro. Cola blanca fina en toda la cara.", "Encima, por las dos caras, el contrachapado del morro.", "Déjala secar plana en la mesa, con peso: así no se tuerce."]},
                      {"key": "morro", "title": "Cortafuegos y placa del tren", "wait": "Epoxi: 30 minutos.", "after": "plancha", "dir": (-1, 0, 0), "far": (-80, 0, 0),
                       "text": ["Pon las tuercas de garra en el cortafuegos.", "Mételo en las lengüetas del morro y pega con epoxi, a escuadra.", "Pega las cuatro escuadras" + (" y, por debajo, la placa del tren." if plate else ".")]}],
            "figs": [{"title": "La plancha del cuerpo, vista de lado", "note": "El morro va a la izquierda.", "ids": ["^plank_1$", "^cheek_", "^wall_", "^gear_cross"], "view": "lado", "solo": True}]}
    return P, [], J, info
