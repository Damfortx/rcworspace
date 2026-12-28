"""Servos en las alas de foamboard (sobre todo ACOSTADOS): el corte de la cara de abajo, la marca de dónde se pegan, el carenado de lo que asoma y lo que se dice al armar.

Dónde va y cuánto ocupa lo dice servo_pose.py; aquí se dibuja. El servo entra por debajo, con su cara grande contra la piel de arriba, el eje a lo largo del ala y
el brazo saliendo hacia abajo por su ranura. De pie, todo sigue en foamboard.py y foam_wing.py."""
import math
import re

import numpy as np

from mech3d import foamboard as fb, radio_links as rl

TAPA = 3.0                       # mm que puede asomar sin carenado
BORDE = 8.0                      # ancho de las paredes del carenado


def _rows(cajas):
    """El corte por franjas a lo largo del ala: [[y0, y1, x0, x1]]. El rinconcito que queda entre la oreja y el brazo se quita también: a cuchillo no se puede dejar."""
    Y = sorted({v for q in cajas for v in q[3:5]})
    R = []
    for a, b in zip(Y[:-1], Y[1:]):
        m = [q for q in cajas if q[3] < 0.5 * (a + b) < q[4]]
        R.append([a, b, min(q[1] for q in m), max(q[2] for q in m)])
    v0, v1 = [r[2] for r in R], [r[3] for r in R]
    for i in range(1, len(R) - 1):
        R[i][2] = min(v0[i], max(min(v0[:i]), min(v0[i + 1:])))
        R[i][3] = max(v1[i], min(max(v1[:i]), max(v1[i + 1:])))
    for p, q in zip(R[:-1], R[1:]):                          # escaloncitos de décimas: a ras
        if abs(p[2] - q[2]) < 0.6:
            p[2] = q[2] = min(p[2], q[2])
        if abs(p[3] - q[3]) < 0.6:
            p[3] = q[3] = max(p[3], q[3])
    return R


def _corners(P):
    """El polígono sin puntos repetidos ni en línea."""
    P = [tuple(round(float(v), 3) for v in p) for p in P]
    P = [p for i, p in enumerate(P) if p != P[i - 1]]
    n = len(P)
    return [p for i, p in enumerate(P) if abs((p[0] - P[i - 1][0]) * (P[(i + 1) % n][1] - p[1]) - (p[1] - P[i - 1][1]) * (P[(i + 1) % n][0] - p[0])) > 1e-6]


def cut(cajas):
    """Contorno [(X desde el centro, y desde el centro)], antihorario, del corte por donde entra un servo acostado: cuerpo, orejas y brazo en un solo trazo."""
    R = _rows(cajas)
    return _corners([p for a, b, x0, x1 in R for p in ((x1, a), (x1, b))] + [p for a, b, x0, x1 in R[::-1] for p in ((x0, b), (x0, a))])


def layers(out, t):
    """Capas de plancha del carenado para lo que asoma."""
    return 0 if out <= TAPA else max(1, int(math.ceil((out - 0.5) / t)))


def letrero(sl):
    """Lo que se escribe junto al hueco de un servo de pie."""
    return f"servo {rl.servo_type(sl['size'])['short']}, de pie" if sl.get("pose") == "up" else f"servo {sl['size']}"      # (sin el campo, un diseño de antes: como estaba)


def marks(p, q, sl, wc, LO, UP=None):
    """Dibuja el hueco de un servo acostado en la pieza p (cara de abajo) y, si el ala tiene piel de arriba, en q la huella de dónde se pega por dentro. LO, UP: (y, x) → [u, v]."""
    X, yc = wc.xle(sl["yc"]) + 0.5 * (sl["xf"] + sl["xb"]), sl["yc"]
    at = lambda D, dx, dy: D(yc + dy, X + dx - wc.xle(yc + dy))
    p.add("cut", [at(LO, *v) for v in sl["corte"]], closed=True, hole=True)
    _, x0, x1, a, b = sl["cajas"][0]
    nm = rl.servo_type(sl["size"])["short"]
    p.text(*at(LO, 0.5 * (x0 + x1), 0.5 * (a + b)), f"servo {nm}, acostado", min(2.4, 0.075 * (x1 - x0)))
    if UP:
        q.add("ref", [at(UP, *v) for v in ((x0, a), (x1, a), (x1, b), (x0, b))], closed=True, name="aquí se pega el servo")
        q.text(*at(UP, 0.5 * (x0 + x1), 0.5 * (a + b)), "aquí se pega el servo", min(2.4, 0.075 * (x1 - x0)))


def rods(q, lk, X):
    """La varilla vista desde abajo, en todo el recorrido: [(xa, ya, xh, yh)] desde el centro del servo (X = su cuerda, mm). Va en `sl["varillas"]`: la boca del carenado se abre lo que haga falta."""
    L, out = lk["_L"], []
    for th in np.linspace(min(lk["th_up"], lk["th_dn"]), max(lk["th_up"], lk["th_dn"]), 5):
        A, H = L.A(th), L.H(L.delta(th) or 0.0)
        out.append((A[0] - X, (A - q.center) @ q.w, H[0] - X, (H - q.center) @ q.w))
    return out


def fairing(sl, t, front, back):
    """Contorno [(X desde el centro, y)] del carenado: un marco en C que rodea el hueco, con la boca hacia atrás por donde sale la varilla. front, back = hasta dónde
    puede llegar por delante y por detrás (mm desde el centro)."""
    R = _rows(sl["cajas"])
    yb, top = sl["cajas"][1][3] if sl["cajas"][1][2] > sl["cajas"][0][2] + 0.6 else sl["cajas"][0][4], R[-1][1]      # la boca: de la oreja a la punta del brazo
    if sl.get("varillas"):                                   # (con el brazo a tope, la punta de la varilla puede quedar por delante de la ranura)
        R[-1][2] = min(R[-1][2], min(v[0] for v in sl["varillas"]) - 1.5)
    lo, hi = min(r[2] for r in R), max(r[3] for r in R)
    F, B = max(front, lo - max(2.0 * layers(sl["asoma"], t) * t, 14.0)), min(back, hi + BORDE)
    xs, tb = R[-1][2], top                # el borde de fuera de la boca: recto, o abierto en cuña si la varilla se va hacia la punta
    for xa, ya, xh, yh in sl.get("varillas") or ():
        for x in np.linspace(xs + 6.0, B, 8):
            if xh > xa and x > xa:
                y = ya + (yh - ya) * min(max((x - xa) / (xh - xa), 0.0), 1.0) + 1.8
                tb = max(tb, top + (y - top) * (B - xs) / (x - xs))
                yb = min(yb, max(y - 3.6, sl["cajas"][0][3]))
    L, H = R[0][0] - BORDE, max(top + BORDE, tb + 6.0)
    k = min(0.6 * (lo - F), 0.3 * (H - L))                   # las esquinas de delante, cortadas: el aire las rodea
    P = [(B, tb), (B, H), (F + k, H), (F, H - k), (F, L + k), (F + k, L), (B, L), (B, yb)]
    P += [p for a, b, _, x1 in R[::-1] if a < yb - 1e-6 for p in ((x1, min(b, yb)), (x1, a))] + [p for a, b, x0, _ in R for p in ((x0, a), (x0, b))]
    return _corners(P)


def slot_of(q):
    """El hueco (servo_pose.espuma) de un servo acostado ya puesto (radio_links.Pose), o None si va de pie."""
    return (q.meta or {}).get("slot") if q is not None and getattr(q, "flat", False) else None


def parts(d, foam, ctx, wc, res):
    """[Part] de los carenados de los servos del ala que asoman más de TAPA."""
    rs, pl, t, out = res["_rs"], res["_pl"], foam["thickness"], []
    ctl = {l["servo"]: pl.ctls.get(l["control"]) for l in res["links"]}
    for s in res["servos"]:
        q, c = rs.pose.get(s["id"]), ctl.get(s["id"])
        sl = slot_of(q)
        if not sl or c is None or c.side == "L":             # (el izquierdo es la misma pieza, dada la vuelta)
            continue
        out_mm = q.meta["protrude"]
        n = layers(out_mm, t)
        if not n:
            continue
        W = ctx["W"][c.kind] if ctx.get("W") else wc
        X = W.xle(sl["yc"]) + 0.5 * (sl["xf"] + sl["xb"])
        e = min((o for o in W.ctrls), key=lambda o: abs(o["sa"] - c.sa) + abs(o["sb"] - c.sb))
        Y = [min(max(sl["yc"] + v, 0.0), W.L) for v in (sl["cajas"][0][3] - BORDE, sl["cajas"][2][4] + BORDE)]
        back = min(W.xle(y) + W.hinge_at(e, y) * W.chord(y) for y in Y) - X - 2.0
        front = max(W.xle(y) + 0.06 * W.chord(y) for y in Y) - X
        O = np.array(fairing(dict(sl, asoma=out_mm, varillas=rods(q, next(l for l in res["links"] if l["servo"] == s["id"]), X)), t, front, back))
        two, nm = c.side == "R", re.sub(r" (derech|izquierd)[oa]\b", "", c.name).lower()
        p = fb.Part("servo_fairing_" + c.id.rsplit(".", 1)[0].replace(".", "_"), f"Carenado del servo ({nm})", "radio", qty=(2 if two else 1) * n,
                              where=f"Por debajo del ala, alrededor del servo del {nm}, que asoma {rl._n(out_mm, 1)} mm. La boca, hacia atrás: por ahí sale la varilla.",
                              how=(f"Pega {n} capas una sobre otra para cada servo" if n > 1 else "Pégalo al ala con el servo ya puesto") + ", y lija en rampa el borde de delante y los lados." + (" Para el ala izquierda, dale la vuelta." if two else ""))
        p.add("cut", [(v, -u) for u, v in O], closed=True)   # el morro, hacia arriba del dibujo
        p.text(0.5 * (sl["cajas"][0][3] + sl["cajas"][2][4]), -0.5 * (O[:, 0].min() + min(r[2] for r in _rows(sl["cajas"]))), "delante: lija en rampa", 2.4)
        p.glue_mm = 2 * (O.max(0) - O.min(0)).sum()
        p.label()
        if ctx.get("W"):
            from mech3d.foam_v3 import Flat, Sol, _put
            ex, up, ey = c.frame(sl["yc"])
            o = c.skin(sl["yc"], X - W.xle(sl["yc"]), -1)
            _put(p, Sol([O], Flat(o, ex, ey, -up), 0.0, n * t, both=two))
        out.append(p)
    return out


# ------------------------------------------------------------------------------------------------------------ lo que se dice al armar
def shim(T, room):
    """mm de calzo entre el servo acostado y la piel de arriba para que quede a ras por abajo (0 = la toca)."""
    return max(0.0, room - T["W"])


def by_wing(res):
    """{ala: [(mando, hueco)]} de los servos del ala puestos (`res` = radio_links.check). El hueco es None si va de pie."""
    out, pl = {}, res["_pl"]
    for s in res["servos"]:
        c = pl.ctls.get(next((l["control"] for l in res["links"] if l["servo"] == s["id"]), ""))
        q = res["_rs"].pose.get(s["id"])
        if q is None or c is None or s["mount"] == "fuselage" or c.side == "L" or c.kind not in pl.foam.W:
            continue
        sl = slot_of(q)
        out.setdefault(c.kind, []).append((c, dict(sl, asoma=q.meta["protrude"]) if sl else None))
    return out


def text(res, k, num=()):
    """Cómo se ponen los servos del ala k, para el que lo hace por primera vez. num = números de las piezas de carenado."""
    L, wc, method = by_wing(res)[k], res["_pl"].foam.W[k], res["_pl"].foam.method(k)
    flat, up = [q for q in L if q[1]], [q for q in L if not q[1]]
    P = ["Con la emisora encendida y sin hélice, conecta cada servo, déjalo en el centro y ponle el brazo."]
    two = method == "ft_fold"
    if flat:
        S = [shim(rl.servo_type(sl["size"]), wc.servo_room(sl, method)) for _, sl in flat]
        if two and max(S) >= 1.0:                            # (ala gruesa: que no quede hundido, o el brazo no saldría)
            same = max(S) - min(S) < 1.0
            for c, v in [(None, max(S))] if same else [(c, v) for (c, _), v in zip(flat, S) if v >= 1.0]:
                P.append(f"{'' if same else c.name + ': '}Pega en el fondo del hueco un calzo de espuma de {max(1, round(v))} mm (sirve el trozo que recortaste): así el servo queda a ras por abajo.")
        P.append("Van acostados: con el ala boca abajo, mete cada uno tumbado por su hueco, con el eje hacia la punta y el brazo saliendo por la ranura." if not up else
                 "Los que tienen el hueco con orejas van acostados: mételos tumbados, con el eje hacia la punta y el brazo saliendo por la ranura.")
        P.append("Pega su cara grande a la cara de arriba del ala, por dentro, con cola caliente." if two else "Déjalos a ras por arriba y pégalos a la placa por los lados con cola caliente.")
        O = [sl["asoma"] for _, sl in flat if sl["asoma"] > TAPA]
        if O:
            P.append(f"Asoma unos {max(1, round(max(O)))} mm: pega alrededor su carenado" + (f" (pieza{'s' if len(num) > 1 else ''} {' y '.join(map(str, num))})" if num else "") + ", con la boca hacia atrás, y lija en rampa el borde de delante.")
        if len(O) < len(flat):
            P.append("Tapa el hueco con cinta, sin tapar la ranura del brazo.")
    if up:
        P.append(("Los demás van" if flat else "Van") + " de pie: mételos por su hueco hasta que las orejas apoyen en el ala y pégalos con cola caliente; el brazo queda por debajo.")
    P.append("Su cable va por dentro hacia el centro del ala: si no llega, únele una alargadera." if two else "Su cable va por debajo del ala, sujeto con cinta, hasta el centro.")
    return " ".join(P)


def solids(q):
    """Sólidos (foam_v3.Sol) de un servo puesto (radio_links.Pose): caja, orejas y brazo, para verlo al armar."""
    from mech3d.foam_v3 import Flat, Sol
    T = q.T
    box = lambda u0, u1, w0, w1, v: Sol([[(u0, w0), (u1, w0), (u1, w1), (u0, w1)]], Flat(q.o, q.u, q.w, np.cross(q.u, q.w)), -v, v, both=False)
    a = (q.meta or {}).get("abajo") if getattr(q, "flat", False) else None
    out = [box(-T["L"] / 2, T["L"] / 2, 0.0, T["H"], T["W"] / 2), box(-T["ears"] / 2, T["ears"] / 2, T["ear_z"], T["ear_z"] + T["ear_t"], T["W"] / 2),
           box(T["shaft_off"] - 2.5, T["shaft_off"] + 2.5, T["H"], T["H"] + T["shaft_h"], 2.5)]
    d = np.asarray(a if a is not None else q.u, float)       # el brazo, en neutro
    n = T["arm_w"] / 2
    e = np.cross(q.w, d)
    ln = T["holes"][1] + 2.0
    out.append(Sol([[(-n, -n), (ln, -n), (ln, n), (-n, n)]], Flat(q.O, d, e, q.w), -T["arm_t"] / 2, T["arm_t"] / 2, both=False))
    return out
