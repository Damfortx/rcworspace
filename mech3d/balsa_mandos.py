"""BALSA: del servo al cuerno (docs/avion/specs/balsa_todos.md §1.2, «varillas»). Encargo C.

Cada cola dice en info["mandos"] qué mueve cada mando: {id, pieza, lado, eje, sitios: [{cuerno: (x, y, z), uv: (u, x)}…], servo}. Dos maneras de moverlo:
  · servo «cuerpo»: alambre de 1,2 mm dentro de una FUNDA de nailon de 3 mm, pegada al lateral por dentro. Sale por una ranura del lateral que se corta aquí, sube suave
    hasta el cuerno, y las cuadernas que cruza llevan su agujero. Ninguna curva baja de `BEND` mm de radio.
  · servo en una chapa de la cola: varilla de acero de 2 mm, recta y corta.
`finish` corta los agujeros, mira que nada estorbe y marca el cuerno. Si no hay paso, lo dice: nunca se calla.
"""
import math

import numpy as np

from mech3d import balsa_calc as bc, balsa_cola as bq, balsa_geo as geo, foam_v3 as v3

WIRE, SLEEVE, ROD = 1.2, 3.0, 2.0                               # alambre, su funda por fuera, y la varilla recta
BEND = 100.0                                                    # radio mínimo de la funda
PUSH = 15.0                                                     # N que empuja un servo pequeño
OFF = 4.45                                                      # del eje de la funda a la cara de dentro del lateral: por medio pasan los tapajuntas de 3


def varillas_check(kit, comp, b, acro):
    return {"use": {"alambre en su funda, entre cuadernas": bc.pushrod(88.0, PUSH, WIRE)}, "bad": None}


def _servo_sites(bi, d):
    q = bi["trays"].get("servo") or {}
    return q


def ease(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _radius(P):
    """Radio más cerrado de una línea de puntos muy seguidos."""
    a, b, c = P[:-2], P[1:-1], P[2:]
    k = 2 * np.linalg.norm(np.cross(b - a, c - b), axis=1) / np.maximum(np.linalg.norm(b - a, axis=1) * np.linalg.norm(c - b, axis=1) * np.linalg.norm(c - a, axis=1), 1e-12)
    return 1.0 / max(float(k.max()), 1e-9)


LANES = ((OFF, 0), (OFF, 1), (9.0, 0), (9.0, 1), (14.0, 1), (99.0, 1))


def paths(bi, p0, horn, sg):
    """Los mejores de cada «carril» (a qué distancia del lateral va por dentro), alternados."""
    L = [path(bi, p0, horn, sg, lane, mid)[:6] for lane, mid in LANES]
    return [q for k in range(6) for l in L for q in l[k:k + 1]]


def path(bi, p0, horn, sg, lane=OFF, mid=0):
    """Caminos posibles de la funda (el mejor primero): [(puntos, (xa, xe) donde cruza el lateral)]."""
    X1 = float(bi["X1"])
    out = sorted(caminos(bi, p0, horn, sg, lane, mid), key=lambda q: -min(q[0], 400.0) + 0.6 * abs(q[2][1] - (X1 - 40)))
    return [(P, c) for _, P, c in out]


def caminos(bi, p0, horn, sg, lane=OFF, mid=0):
    """Cada camino que cabe: (radio, puntos, (xa, xe) donde cruza el lateral). Va pegada al lateral por dentro, sale de lado y luego sube (o baja) hasta el cuerno."""
    H, x1 = bi["_hull"], float(horn[0])
    X1, zs = float(bi["X1"]), float(bi["zs"])
    y1, z1 = float(horn[1]) * sg, float(horn[2])
    F = [(f["x"] - 1.5, f["x"] + f["t"] + 1.5) for f in bi["formers"]]
    g = np.linspace(p0[0], x1, 240)                             # (el cuerpo se mide una vez: lo que cambia de un camino a otro es la curva)
    hh, hi, hb, ht = H.half(g), H.inner(g), H.bot(g), H.top(g)
    top, T = np.where(g > bi["x_h"] - 8, np.minimum(ht, zs), ht), bi.get("turbina")
    if T:
        duct = np.array([float(T["r"](x)) if T["duct"][0] - 5 < x < T["duct"][1] + 5 else 0.0 for x in g]) + SLEEVE / 2 + 1.5
    solid = []                                                  # lo que cruza el cuerpo o le va pegado por fuera: el tubo de un ala en dos mitades y su raíz
    for x, z, r in bi.get("_tubos") or []:
        k = np.abs(g - x) < r + SLEEVE / 2 + 1.5
        if k.any():
            solid.append((k, z, r + SLEEVE / 2 + 1.5))
    roots = [((g > a - 3) & (g < e + 3), z0 - 4.0, z1 + 4.0) for a, e, z0, z1 in bi.get("_raices") or []]
    Zup = []                                                    # subiendo poco a poco desde el servo, si así cabe por dentro
    for c in () if mid else (0.7, 1.0, 1.4):
        q = p0[2] + (z1 - p0[2]) * ease(((g - p0[0]) / (x1 - p0[0])) ** c)
        no = np.where(~((q > hb + 6) & (q < top - 8)))[0]
        Zup.append((q, float(g[no[0]]) if len(no) else 1e9))      # (hasta qué X va bien por dentro)
    for xe in np.arange(X1 - 14.0, max(p0[0] + 60.0, X1 - 300.0), -3.0 if X1 - p0[0] < 260 else -6.0):      # donde ya está fuera
        for w, more in ((85.0, 0.0), (105.0, 0.0), (130.0, 0.0), (160.0, 0.0), (105.0, 6.0), (130.0, 6.0), (130.0, 12.0), (160.0, 12.0)):      # largo de la curva de salida, y lo que se separa de más por fuera
            xa = xe - w
            if xa < p0[0] + 15:
                continue
            ya, ye = max(float(H.inner(xa)) - lane, 2.8), float(H.half(xe)) + SLEEVE / 2 + 1.0 + more
            zlo, zhi = float(max(H.bot(xa), H.bot(xe))) + 7.0, min(float(min(H.top(xa), H.top(xe))), zs if xe > bi["x_h"] - 8 else 1e9) - 8.0
            if zhi < zlo:
                continue
            za = (zlo + zhi) / 2 if mid else min(max(z1, zlo), zhi)      # a media altura, o lo más cerca posible de la del cuerno
            y = np.where(g < xa, p0[1] * sg + (ya - p0[1] * sg) * ease((g - p0[0]) / max(xa - p0[0], 1.0)), ya + (ye - ya) * ease((g - xa) / w))
            k = g < xa
            y[k] = np.minimum(y[k], np.maximum(hi[k] - OFF, 2.8))
            if lane == OFF:                                     # pegada al lateral todo el camino, desde que sale del servo
                h = np.maximum(hi[k] - OFF, 2.8)
                y[k] = h + (min(p0[1] * sg, h[0]) - h[0]) * (1 - ease((g[k] - p0[0]) / 22.0))
            q = g > xe
            y[q] = ye + (max(y1, 0.0) - ye) * ease((g[q] - xe) / max(x1 - xe, 1.0))
            zc = p0[2] + (za - p0[2]) * ease((g - p0[0]) / max(xa - p0[0], 1.0))
            z = np.where(g < xe - 0.25 * w, np.where(k, zc, za), za + (z1 - za) * ease((g - xe + 0.25 * w) / max(x1 - xe + 0.25 * w, 1.0)))
            wall = (g > xa) & (y + SLEEVE / 2 > hi - 0.2) & (y - SLEEVE / 2 < hh + 0.2) & (g < X1)
            if not wall.any():
                continue
            c0, c1 = float(g[wall][0]), float(g[wall][-1])
            if any(a < c1 + 3 and e > c0 - 3 for a, e in F):    # la ranura de salida, entre dos cuadernas
                continue
            for z in [z, *(q for q, x in Zup if x > xe)]:
                P = np.c_[g, y * sg, z]
                if T and not (np.hypot(P[:, 1], P[:, 2] - T["z"]) > duct).all():
                    continue                                    # por ahí va el conducto de la turbina
                if any((np.abs(z[k] - zt) < h).any() for k, zt, h in solid) or any((q & (y > hh - 1.0) & (z > z0) & (z < z1)).any() for q, z0, z1 in roots):
                    continue
                r = _radius(np.c_[ndsmooth(P)])
                if r < BEND:
                    continue
                yield r, P, (c0, c1)


def ndsmooth(P, n=9):
    """Media móvil: quita las esquinas de juntar tramos, que la funda de verdad no hace."""
    k = np.ones(n) / n
    Q = np.vstack([np.repeat(P[:1], n // 2, 0), P, np.repeat(P[-1:], n // 2, 0)])
    return np.c_[[np.convolve(Q[:, i], k, "valid") for i in range(3)]].T


def _hit(P, parts, r, both):
    """[(pieza, índices)] de las chapas planas que toca un cable de radio r por los puntos P."""
    out = []
    A = [P + r * np.array(o) for o in ((0, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    for p in parts:
        for s in p.sols:
            if not isinstance(s, v3.Sol):
                continue
            k = np.zeros(len(P), bool)
            for sg in ((1, -1) if s.both else (1,)):
                for q in A:
                    k |= np.asarray(s.inside(q * (1, sg, 1), 0.05), bool)
            if k.any():
                out.append((p, np.where(k)[0]))
    return out


def varillas_build(d, b, S, F, bi, ctx):
    kit = ctx["kit"]
    T = kit.one("tail")
    M = list((T.info or {}).get("mandos") or [])
    for c in kit.wings:
        M += [m for m in (c.info or {}).get("mandos") or [] if m.get("de_cola")]
    sticks, eq, serv, man, n_body, tubes = [], [], [], [], 0, 0.0
    sv = bi["trays"].get("servo") or {}
    U = [c.info["union"] for c in kit.wings if (c.info.get("union") or {}).get("kind") == "bayoneta" and c.info["union"].get("raiz")]
    bi["_tubos"] = [(float(u["tubo"]["x"]), float(u["tubo"]["z"]), float(u["tubo"]["d"]) / 2) for u in U]
    bi["_raices"] = [(*np.array(u["raiz"])[:, 0][[np.argmin(np.array(u["raiz"])[:, 0]), np.argmax(np.array(u["raiz"])[:, 0])]].tolist(), float(np.array(u["raiz"])[:, 1].min()), float(np.array(u["raiz"])[:, 1].max())) for u in U]
    kind = bq.servo_kind(d)
    plugs = [p for p in ctx.get("piezas") or [] if p.id.startswith("fan_plug")]      # con turbina: que la funda no toque sus tapones y que quepa su agujero en todas las cuadernas
    walls = [f for f in ctx.get("piezas") or [] if f.group == "former" and f.place and abs(f.place[0][1][0, 2]) > 0.99 and f.id.startswith("former")]
    for m in M:
        both, best = m["lado"] == "R", None
        nm = {"elevator": "del elevador", "rudder": "del timón", "ruddervator": "del mando de la V"}.get(m["id"], "del mando")
        paso = m.get("paso") or ("cola_mandos" if any(q["key"] == "cola_mandos" for q in (T.info or {}).get("pasos") or []) else "ctrl")
        if m["servo"] == "cuerpo":
            sg = m.get("sy", 1)
            y = min(abs(float(sv.get("y", 8.0))) + bq.ARM, float(bi["inner"](sv["x"])) - OFF)
            xs = float(sv["x"]) + 4.0
            for f in bi["formers"]:                             # la funda empieza detrás de la cuaderna que caiga justo al lado del brazo
                if f["x"] - 4.0 < xs < f["x"] + f["t"] + 4.0:
                    xs = f["x"] + f["t"] + 4.0
            p0 = np.array([xs, sg * y, min(float(sv["z"]) + 9.0, float(bi["ztop"](xs)) - 7.0)])
            good = []
            fast = ctx.get("prueba")                            # (buscando el sitio de la batería o el largo del morro: basta con saber si hay paso y cuánto mide)
            for s in m["sitios"]:
                for P, cr in (q[1:] for l in LANES for q in caminos(bi, p0, s["cuerno"], sg, *l)) if fast else paths(bi, p0, s["cuerno"], sg):
                    if not _hit(P[P[:, 0] > cr[1] + 6][:-6], m.get("_no") or [], SLEEVE / 2, both) and not (plugs and (_hit(P, plugs, SLEEVE / 2 + 0.3, both) or _through(walls, ndsmooth(P), cr[0], both)[1])):
                        good.append((P, cr, s))
                        if fast:
                            break
                if len(good) >= (1 if fast else 12):
                    break
            best = good[0] if good else None
            m["caminos"] = good
            m["camino"] = best
            if best is None and m.get("reserva"):                # no hay paso: el servo va en la propia cola
                no = m.get("_no")
                q = m["reserva"]()
                m.clear()
                m.update(q, _no=no)
                ctx["warn"]("info", f"El servo {nm} va en la cola, pegado a la chapa: por dentro del cuerpo no hay paso para su funda.")
        if m["servo"] == "cuerpo":
            if best is None:
                ctx["warn"]("bad", "Una varilla de mando de la cola no encuentra paso por el cuerpo.")
                continue
            P, cr, s = best
            P = ndsmooth(P)[::4]
            ln = float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())
            q = m["bulto"] = geo.Bulk(f"cable_{m['id']}", f"Funda con el alambre {nm}", "steel", [v3.Rod(P, SLEEVE / 2, both)], ln * 0.0125, P.mean(0), qty=2 if both else 1, both=both, group="cable",
                         where="Pegada por dentro al lateral; sale por su ranura, delante de la cola.")
            q.stage, q.peso, q.P = "fundas", "Cola", P
            sticks.append(q)
            tubes += ln * q.qty
            n_body += q.qty
            serv += [{"id": m["id"] + ("" if not both else k), "xyz": (p0 * (1, 1 if k == "R" else -1, 1)).tolist(), "brazo": bq.ARM} for k in ("RL" if both else "R")]
            horn = s["cuerno"]
        else:
            v, s = m["servo"], m["sitios"][0]
            horn = np.array(s["cuerno"], float)
            arm = np.array(v["brazo"], float) if "brazo" in v else bq.link(np.array(v["eje"], float), horn)
            ln = float(np.linalg.norm(horn - arm))
            q = geo.Bulk(f"varilla_{m['id']}", f"Varilla {nm}", "steel", [v3.Rod(np.array([arm, horn]), ROD / 2, both)], math.pi / 4 * ROD ** 2 * ln * 7850e-6, (arm + horn) / 2, qty=2 if both else 1, both=both,
                         group="cable", where=f"Recta, de {geo.num(round(ln))} mm, del brazo del servo al cuerno.")
            q.stage, q.peso, q.ln = paso, "Cola", ln
            w = geo.Bulk(f"servo_{m['id']}", f"Servo {nm}", "block", [v["caja"]], 0.0, v["caja"].P.mean(0), qty=2 if both else 1, both=both, group="servo", where="En su hueco de la chapa." if "brazo" not in v else "Tumbado y pegado sobre la chapa, en la huella marcada.")
            w.stage, w.peso = paso, "Cola"
            sticks += [q, w]
            m["recta"] = (arm, horn, both)
            comp = ctx["comp"]
            comp.z["use"]["varilla recta"] = max(comp.z["use"].get("varilla recta", 0.0), bc.pushrod(ln, PUSH, ROD))
            eq.append({"que": "servo", "x": float(v["caja"].P[:, 0].mean()), "k": q.qty})
            serv += [{"id": m["id"] + ("" if not both else k), "xyz": (np.array(v["eje"]) * (1, 1 if k == "R" else -1, 1)).tolist(), "brazo": bq.ARM} for k in ("RL" if both else "R")]
        man += [{"id": m["id"] + ("" if not both else k), "pieza": m["pieza"], "cuerno": (np.array(horn, float) * (1, 1 if k == "R" else -1, 1)).tolist(), "lado": "" if not both else k} for k in ("RL" if both else "R")]
        m["uv"] = s["uv"]
    if n_body:
        eq.append({"que": "servo", "x": float(sv["x"]), "k": n_body})
        n = math.ceil(tubes * 1.1 / 1000)
        bq.buy(ctx, (n, f"{n} m de funda de nailon de 3 mm con alambre de 1,2 mm, para los mandos de la cola"))
    n = len(man)
    if n:
        bq.buy(ctx, (n, f"{n} cuernos de mando para la cola" if n > 1 else "1 cuerno de mando para la cola"))
    r = [q for q in sticks if q.id.startswith("varilla")]
    if r:
        k = math.ceil(sum(q.ln * q.qty for q in r) * 1.1 / 1000)
        bq.buy(ctx, (k, f"{k} m de varilla de acero de 2 mm, para los mandos cortos de la cola"))
    pasos = [{"key": "fundas", "title": "Cuerpo: las fundas de los mandos", "wait": "", "after": "floor", "dir": (0, 0, 1), "far": (0, 0, 70),
              "text": ["Mete cada funda por su ranura del lateral y por los agujeros de las cuadernas.", "Pégala a cada cuaderna con una gota de ciano, sin curvas cerradas.", "El alambre va dentro y tiene que correr suave: pruébalo antes de cerrar el techo."]}] if n_body else []
    return [], sticks, [], {"pasos": pasos, "equipo": eq, "servos": serv, "mandos": man}


def varillas_finish(kit, comp, m, b, ctx):
    """Los agujeros en las piezas de los demás, la marca del cuerno y la última mirada: ninguna varilla puede tocar madera."""
    T = kit.one("tail")
    M = list((T.info or {}).get("mandos") or []) + [q for c in kit.wings for q in (c.info or {}).get("mandos") or [] if q.get("de_cola")]
    bi = kit.one("body").info
    seen = []
    for q in M:
        both = q["lado"] == "R"
        flat = [p for p in m.parts if p.group not in ("gauge", "coupon", "rib", "web", "skin") and p.id != q["pieza"]]
        if q.get("camino"):
            side = bi["_side"]
            walls = [f for f in m.parts if f.group == "former" and f.place and abs(f.place[0][1][0, 2]) > 0.99 and not f.pre and f.id.startswith("former")]
            rest = [p for p in flat if p.group != "former" and p.id != "side" and p.id not in ("htail", "vtail")]
            pick = None
            for P, cr, s in q["caminos"]:
                Q = ndsmooth(P)
                cuts, no = _through(walls, Q, cr[0], both)
                body = Q[(Q[:, 0] > Q[0, 0] + 20) & (Q[:, 0] < s["cuerno"][0] - 8)]
                bad = len(no) + 3 * len(_hit(body, rest, SLEEVE / 2 - 0.3, both)) + (0 if _clear(side, _exit(bi, Q, cr)) else 1)
                if pick is None or bad < pick[0]:
                    pick = (bad, P, cr, s, cuts, no)
                if not bad:
                    break
            _, P, (c0, c1), s, cuts, no = pick
            q["camino"], q["uv"] = (P, (c0, c1), s), s["uv"]
            cable, P = q["bulto"], ndsmooth(P)
            cable.P, cable.shape = P[::4], [v3.Rod(P[::4], SLEEVE / 2, both)]
            for f, holes in cuts:
                f.holes = holes
            seen += [(f.id, "former") for f in no]
            Q = _exit(bi, P, (c0, c1))
            cut = _clear(side, Q)
            if cut:
                side.hole(Q)                                    # (el lateral sale dos veces de la misma pieza: la ranura queda en los dos lados)
                m.joints.append(geo.joint(side, side.feat(f"cable_{q['id']}", "slot", Q, SLEEVE, side.tr), cable, None, "rod", "seco"))
            else:
                ctx["warn"]("info", "La salida de una varilla de mando del lateral se abre con el cúter: ahí no cabe la ranura.")
            body = P[(P[:, 0] > P[0, 0] + 20) & (P[:, 0] < q["sitios"][0]["cuerno"][0] - 8)]
            seen += [(p.id, "cable") for p, _ in _hit(body, rest, SLEEVE / 2 - 0.3, both)]
        if q.get("recta"):
            A, B, _ = q["recta"]
            P = A + (B - A) * np.linspace(0.06, 0.94, 60)[:, None]
            for p, i in _hit(P, flat, ROD / 2, both):
                C = None
                if p.id.startswith("tail_cross"):                # una cruceta de por medio: lleva su agujero
                    f = np.linalg.inv(p.place[0][1])
                    C = geo.circle(*(f @ np.append(P[i].mean(0), 1.0))[:2], ROD / 2 + 1.2)
                if C is not None and _clear(p, C, 1.5):
                    p.holes = [*p.holes, geo.cw(geo.clean(C))]
                elif p.id.startswith("tail_cross") and _bocado(p, C):
                    pass
                else:
                    seen.append((p.id, "varilla"))
        p = next((p for p in m.parts if p.id == q["pieza"]), None)
        if p is not None and q.get("uv"):
            u, x = q["uv"]
            L = next((L for L in (12.0, 10.0, 8.0, 6.0, 4.0) if geo.inside(bq.UV([(u, x + 1.0), (u, x + 2.5 + L)]), p.out).all()), None)
            if L:
                p.mark(bq.UV([(u, x + 1.0), (u, x + 1.0 + L)]))
        for o in comp.info["mandos"]:                           # el cuerno que se eligió al final
            if o["pieza"] == q["pieza"] and q.get("camino"):
                o["cuerno"] = (np.array(q["camino"][2]["cuerno"], float) * (1, -1 if o["lado"] == "L" else 1, 1)).tolist()
    comp.info["choques"] = sorted(set(seen))
    if any(w == "former" for _, w in seen):
        ctx["warn"]("info", "Alguna cuaderna no deja sitio para el agujero de la funda: ahí, pasa la funda por el hueco del centro.")
    if any(w != "former" for _, w in seen):
        ctx["warn"]("warn", "Una varilla de la cola roza madera: repasa ese sitio con una lima antes de cerrar.")


def _bocado(p, C):
    """Una cruceta con la varilla justo en su canto de abajo: por ese lado, el canto sube y le deja sitio."""
    (y0, z0), (_, z1) = C.min(0), C.max(0)
    y, sg = (C[:, 0].min(), 1) if C[:, 0].mean() > 0 else (-C[:, 0].max(), -1)
    P, z1 = [(sg * a, b) for a, b in p.out], z1 + 0.6
    lo, hi = min(b for _, b in P), max(b for _, b in P)
    k = next((i for i, ((a, b), (c, e)) in enumerate(zip(P, P[1:] + P[:1])) if min(a, c) < y - 1.0 < max(a, c) and min(b, e) < lo + 0.7 * (hi - lo)), None)
    if k is None or hi - z1 < 6.0:
        return False
    (a, b), (c, e) = P[k], P[(k + 1) % len(P)]
    x = y - 1.0
    q = (x, b + (e - b) * (x - a) / (c - a))
    if z1 <= q[1]:
        return False
    out = [v for v in P if not (v[0] > x and v[1] < z1)]
    i = P.index((a, b) if a < c else (c, e))
    j = out.index(P[i])
    edge = max(v[0] for v in P)
    new = [q, (x, z1), (edge, z1)]
    p.out = geo.ccw(geo.tidy(np.array([(sg * u, v) for u, v in (out[:j + 1] + new + out[j + 1:] if a < c else out[:j] + new[::-1] + out[j:])])))
    return True


def _clear(p, Q, gap=1.8):
    """¿Cabe el agujero Q en la pieza p, a `gap` mm de su borde y de los demás agujeros?"""
    Q = geo.arr(Q)
    if not geo.inside(Q, p.out).all():
        return False
    from mech3d import aircraft as ac
    D = np.vstack([Q + (np.roll(Q, -1, 0) - Q) * f for f in np.linspace(0, 0.9, 10)])
    for h in [p.out, *p.holes]:
        if h is not p.out and (geo.inside(Q, h).any() or geo.inside(h, Q).any()):
            return False
        if ac._seg_dist(D, h, np.roll(h, -1, 0)).min() < gap:
            return False
    return True


def _far(Q, h, gap):
    from mech3d import aircraft as ac
    return not geo.inside(Q, h).any() and not geo.inside(h, Q).any() and ac._seg_dist(geo.arr(Q), h, np.roll(h, -1, 0)).min() >= gap


def _hull(P):
    """Envolvente convexa, en antihorario."""
    P = sorted(map(tuple, np.round(P, 4)))
    out = []
    for L in (P, P[::-1]):
        h = []
        for q in L:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 1e-9:
                h.pop()
            h.append(q)
        out += h[:-1]
    return geo.tidy(np.array(out))


def _exit(bi, P, cr):
    """La ranura del lateral por donde sale la funda, en el dibujo del lateral."""
    u, r = bi["_hull"].side.u, SLEEVE / 2 + 0.5
    k = (P[:, 0] >= cr[0] - 0.1) & (P[:, 0] <= cr[1] + 0.1)
    Q = geo.simplify(np.c_[[float(u(x)) for x in P[k][:, 0]], P[k][:, 2]], 0.05)
    return np.vstack([np.c_[Q[:, 0], Q[:, 1] - r], Q[::-1] + (0, r)])


def _through(walls, P, x_end, both):
    """Cómo cruza la funda cada cuaderna: ([(cuaderna, sus agujeros nuevos)], [las que no dejan]). Por la ventana, por un agujero propio o ensanchando la ventana."""
    cuts, no = [], []
    for f in walls:
        x = float(f.place[0][1][0, 3]) + f.tr / 2
        if not P[0, 0] < x < x_end:
            continue
        i = int(np.argmin(np.abs(P[:, 0] - x)))
        old = list(f.holes)
        for sg in ((1, -1) if both else (1,)):
            y, z = P[i, 1] * sg, P[i, 2]
            C = geo.circle(y, z, SLEEVE / 2 + 0.45)
            if any(geo.inside(C, h).all() for h in f.holes) or not geo.inside(C, f.out).any():
                continue                                        # por la ventana, o por fuera
            if _clear(f, C, 1.52):
                f.holes = [*f.holes, geo.cw(geo.clean(C))]
                continue
            near = [k for k, h in enumerate(f.holes) if not _far(C, h, 1.52)]
            keep = list(f.holes)
            f.holes = [h for k, h in enumerate(keep) if k not in near]
            new = _hull(np.vstack([C, *(keep[k] for k in near)])) if near else None
            if new is not None and _clear(f, new, 1.52):          # muerde la ventana: se ensancha hasta él
                f.holes = [*f.holes, geo.cw(new)]
            else:
                f.holes = keep
                no.append(f)
        if f not in no:
            cuts.append((f, f.holes))
        f.holes = old
    return cuts, no
