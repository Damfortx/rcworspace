"""Taller de aviones RC — opciones de alas, colas y mandos: tipo de bisagra, larguero recto, servo a lo largo de la cuerda y estabilizador de una pieza.

- Bisagra de los mandos impresos (menos el spoiler). DE SERIE el frente del mando es redondo, centrado en el eje de giro, y la parte fija lleva un canal
  cóncavo a juego con SLOT mm de holgura (así gira sin tocar). Lo que lo sujeta (`hinge_kind`):
    sin él («auto»)  una varilla que hace de eje, de 2, 1,5 o 1 mm según lo que quepa; donde no cabe o no hay por dónde meterla, bisagras de lámina en el eje
    "pin" + `pin_d`  varilla de 1, 1,5, 2 o 3 mm (la mayor que quepa hasta esa)
    "ca"             bisagras de lámina de 20 mm, en unas lengüetas que las llevan hasta el eje
    "tape"           cinta: frentes planos, como se hacía antes, con el bisel que hace falta para girar puesto siempre
  En foamboard y balsa nada de esto cambia nada (tienen sus bisagras).
- `spars[].line: "straight"`: el larguero va recto (X constante) desde el centro, siguiendo el diedro, hasta donde quepa (spar_line).
- `servo.xc`: centro del servo en fracción de cuerda (servo_bay).
- `htail.one_piece`: las dos mitades en una sola pieza (sólo si cabe en la cama).
La página hace las mismas cuentas en app/static/plane/mandos.js: si cambias una, cambia la otra."""
import math

import numpy as np

from mech3d import aircraft as ac

PIN_DS = (1.0, 1.5, 2.0, 3.0)
PIN_BORE, EAR_BORE, OUT_BORE = 0.25, 0.1, 0.4     # lo que se suma a la varilla en el mando, en las orejas y por donde se mete
PIN_WALL = 0.8                                     # plástico alrededor del agujero: dos pasadas de una boquilla de 0,4
NOSE_IN = 0.15                                     # la nariz redonda queda este poco por dentro de la piel
SLOT = 0.5                                         # holgura entre la nariz y el canal (mm)
LIP = 0.8                                          # el labio de piel que tapa la ranura acaba con este grueso
SPARE = 50.0                                       # grados que los labios dejan girar a cada lado (más que cualquier recorrido de serie; en plantas muy curvas, `top` puede ser menos)
EAR_HALF, EAR_CLEAR, EAR_STEP = 3.0, 0.4, 110.0
CA_L, CA_T, CA_D, CA_STEP, CA_MIN = 20.0, 0.6, 10.0, 90.0, 2.2
CA_W, CA_R, CA_G = CA_L / 2 + 1.2, 2.2, 1.2        # lengüeta de una bisagra de lámina: medio ancho, medio grueso y lo que se queda antes del eje
U_ROOT = 26.0                                      # en un elevador, lo que se deja junto al centro para el alambre que une las dos mitades
OUT_WALL = 0.45                                    # plástico alrededor del agujero por donde se mete la varilla en la punta: una pasada; con menos, ahí el agujero se abre en ranura
REACH = {"flap": (-40.0, 25.0), "flaperon": (-40.0, 25.0), "rudder": (-30.0, 30.0), "ruddervator": (-30.0, 30.0), "elevon": (-30.0, 30.0)}      # recorrido mínimo asegurado (+ = hacia arriba); el resto, ±25
XC = (0.15, 0.70)                                  # hasta dónde se puede llevar el servo (fracción de cuerda)
STRAIGHT = (0.08, 0.70)                            # el larguero recto no sale de este tramo de cuerda
SUBS = (("wing", "ailerons"), ("wing", "elevons"), ("wing2", "ailerons"), ("wing3", "ailerons"), ("htail", "elevator"), ("vtail", "rudder"))


# ----------------------------------------------------------------------------------------------------------- campos del diseño
def hinge_opts(c):
    """Lo que se guarda del tipo de bisagra («auto» si no se ha elegido ninguna)."""
    k = c.get("hinge_kind") if isinstance(c, dict) else None
    if k in ("ca", "tape"):
        return {"hinge_kind": k}
    v = ac._f(c.get("pin_d", 2 if k == "pin" else 0), 0, 0, 5) if isinstance(c, dict) else 0
    if v >= 1:                                               # (menos de 1 = «Automática»; un enlace compartido lo trae como 0,5)
        return {"hinge_kind": "pin", "pin_d": min(PIN_DS, key=lambda q: abs(q - v))}
    return {"hinge_kind": "auto"}


def round_kind(c):
    """¿Lleva este mando el frente redondo? (todo menos la cinta; los planos de foamboard y balsa no traen el campo)"""
    return c.get("hinge_kind") in ("auto", "pin", "ca")


def servo_opts(s):
    """`xc` del servo (fracción de cuerda) y su postura (`pose`: servo_pose.py), sólo si vienen."""
    from mech3d import servo_pose
    v = s.get("xc") if isinstance(s, dict) else None
    return {**({} if v is None or v == "" else {"xc": round(ac._f(v, 0.4, *XC), 4)}), **servo_pose.opts(s)}


def bed_room(bed, chord, up=True):
    """Largo máximo de una pieza plana de esa cuerda: tumbada (en diagonal si hace falta) o, si la punta es plana, de pie."""
    return max(ac.bed_max(bed, chord), bed[2] if up else 0.0)


def one_piece_why(o):
    """¿Puede ir el estabilizador en una pieza? None si sí; si no, el motivo."""
    h, t = o.get("htail") or {}, (o.get("tail") or {}).get("type", "conventional")
    if not h.get("on") or o.get("type") == "flying_wing" or not ((o["fuselage"].get("booms") or {}).get("on") or t in ("h", "t")) or t in ("v", "inv_v"):
        return "cola"
    if abs(h.get("dihedral", 0)) > 0.05 or any(abs(p.get("dihedral") or 0) > 0.05 for p in h.get("panels") or []):
        return "diedro"
    b, c = o["print"]["bed"], max([h["root_chord"]] + [p.get("chord") or 0 for p in h.get("panels") or []])
    return None if h["span"] <= bed_room(b, c, t != "h") else "cama"


def normalize(D, o):
    """Añade a `o` (diseño ya normalizado) los campos de este módulo que valgan algo distinto de lo de siempre, y la bisagra de cada mando."""
    B = D.get("build")
    if isinstance(B, dict) and B.get("method") in ("foamboard", "balsa"):      # lo impreso; los planos de espuma y de balsa siguen con lo suyo
        for k in ac.SURF_ORDER:
            for q in (o.get(k) or {}).get("controls") or []:
                if q.get("hinge_kind") in ("auto", "tape"):
                    del q["hinge_kind"]
    else:
        for k, sub in SUBS:
            q, raw = (o.get(k) or {}).get(sub), (D.get(k) or {}).get(sub) if isinstance(D.get(k), dict) else None
            if isinstance(q, dict):
                q.update(hinge_opts(raw))
    for k in ac.SURF_ORDER:
        raw, s = D.get(k), o.get(k) or {}
        for a, b in zip([x for x in raw.get("spars") or [] if isinstance(x, dict)] if isinstance(raw, dict) else [], s.get("spars") or []):
            if a.get("line") == "straight" and k != "vtail":
                b["line"] = "straight"
    h = D.get("htail")
    if isinstance(h, dict) and ac._b(h.get("one_piece"), False) and one_piece_why(o) is None:
        o["htail"]["one_piece"] = True
        o["cuts"]["htail"] = []
        for s in o["htail"]["spars"]:                       # las dos mitades van juntas: un solo larguero que cruza
            s["line"] = "straight"
    if o.get("type") == "flying_wing":
        w, j = o["wing"], o["wing"]["joiner"]
        for s in w["spars"]:
            if s.get("line") == "straight" and j["on"] and abs(s["pos"] - j["pos"]) * w["root_chord"] < (s["d"] + j["d"]) / 2 + 2.4:
                j.update(on=False, why="straight")          # el larguero recto ya cruza por el mismo sitio
    return o


# ----------------------------------------------------------------------------------------------------------- larguero recto
def _loc(surf, P):
    s, x, z = surf.local([P])
    return float(s[0]), float(x[0]), float(z[0])


def _conf_ctrls(p):
    """Mandos traseros de la configuración: [(inicio, fin, bisagra(t, cuerda))] en fracción de semienvergadura."""
    if isinstance(p.get("controls"), list):
        q = [(c["start"], c["end"], c) for c in p["controls"] if c.get("type") != "spoiler"]
    else:
        q = [(c.get("start", 0.0), c.get("end", 1.0), c) for c in (p.get("ailerons"), p.get("elevons"), p.get("elevator")) if isinstance(c, dict) and c.get("on")]
    return [(a, b, (lambda ch, c=c: 1 - c["chord_mm"] / ch if c.get("chord_mm") else c["hinge"]), c) for a, b, c in q]


def spar_line(surf, s, clear):
    """Larguero recto: X constante desde el centro, siguiendo el diedro. → (alcance mm, A, B) en el marco plano. Llega hasta donde el tubo cabe con
    1,2 mm de plástico alrededor y media pared, entre el 8 y el 70 % de la cuerda y 2 mm antes de cualquier bisagra. `end` sigue siendo el tope."""
    memo = surf.__dict__.setdefault("_straight", {})        # se pide muchas veces (huecos de servo, cable)
    key = (s["pos"], s["d"], s.get("h"), s.get("kind"), s.get("end"), clear)
    if key not in memo:
        memo[key] = _spar_line(surf, s, clear)
    return memo[key]


def _spar_line(surf, s, clear):
    L, wall = surf.L, surf.p["structure"]["wall"]
    r = max(s["d"], s.get("h") or 0.0) if s.get("kind") == "strip" else s["d"]
    r = 0.0 if s.get("kind") == "printed" else (r + clear) / 2
    A = surf.point(0.0, s["pos"])
    lim = min([s.get("end", 1.0) * L] + list(surf.breaks))
    k = math.tan(surf.dih_at(min(1.0, L)))
    ct = _conf_ctrls(surf.p)
    P = lambda y: np.array([A[0], y, A[2] + y * k])
    ok, y = 0.0, 0.0
    while y <= lim + 1e-9:
        t = y / L
        c = surf.chord(t)
        _, x, z = _loc(surf, P(y))
        f = x / c
        if not STRAIGHT[0] <= f <= STRAIGHT[1]:
            break
        xs, zu, zl = surf.af(t)
        if min(float(np.interp(f, xs, zu)) * c - z, z - float(np.interp(f, xs, zl)) * c) < r + 1.2 + wall / 2:
            break
        if any(a * L - 5 <= y <= b * L + 5 and x + r + 2 + front0(surf, t, h(c), q) > h(c) * c for a, b, h, q in ct):
            break
        ok = y
        y += 1.0
    y = lim if ok > lim - 1.0 else ok
    return y, A, P(y)


def spar_stop(surf, A, B, a, sb, r, warns, name):
    """Un larguero que va muy atrás acaba antes de tocar el canal de un mando de frente redondo (1,2 mm de plástico por medio). → (hasta dónde, B)"""
    ct = [q for q in _conf_ctrls(surf.p) if round_kind(q[3])]
    if not ct or sb - a < 1:
        return sb, B
    L, ok = surf.L, a
    for y in np.linspace(a, sb, 61):
        P = A + (B - A) * (y - a) / (sb - a)
        _, x, _ = _loc(surf, P)
        t = y / L
        c = surf.chord(t)
        if any(p * L - 3 <= y <= q * L + 3 and x + r + 1.2 + front0(surf, t, h(c), k) > h(c) * c for p, q, h, k in ct):
            warns.append(f"{name} llega hasta {ok:.0f} mm de la raíz, para dejar sitio a la bisagra.")
            return float(ok), A + (B - A) * (ok - a) / (sb - a)
        ok = y
    return sb, B


def out_tip(surf, s, A, B, clear):
    """¿Puede seguir recto el agujero de A→B hasta la punta sin romper la piel? (estabilizador de una pieza)"""
    r, L = (s["d"] + clear) / 2, surf.L
    for y in np.linspace(max(B[1], 1.0), L, 9):
        _, x, z = _loc(surf, A + (B - A) * (y - A[1]) / max(B[1] - A[1], 1e-6))
        c = surf.chord(y / L)
        xs, zu, zl = surf.af(y / L)
        if not 0 < x < c or min(float(np.interp(x / c, xs, zu)) * c - z, z - float(np.interp(x / c, xs, zl)) * c) < r + 0.5 \
                or any(x + r + 1 + front0(surf, y / L, h(c), q) > h(c) * c for a, b, h, q in _conf_ctrls(surf.p) if a * L - 5 <= y <= b * L + 5):
            return False
    return True


def through(surf, s):
    """¿El larguero recto cruza de lado a lado en un solo tubo? (sin diedro; si algo pasa por el centro, _spar_start lo hace empezar al lado)"""
    return s.get("line") == "straight" and not surf.roll and abs(math.degrees(surf.dih_at(min(1.0, surf.L)))) <= 0.5


# ----------------------------------------------------------------------------------------------------------- servo a lo largo de la cuerda
def servo_bay(surf, rows, ss, xc, y, Ws, wall, Xb):
    """Sitio del servo con el centro lo más cerca posible de `xc`: el hueco libre entre largueros que le toque, sin salirse de sus bordes.
    rows: [(X del larguero, medio ancho) en cada estación]; Xb: tope de atrás (la bisagra). → (X de atrás, lo que se ha movido, por qué) o None."""
    L = surf.L
    lo = max(surf.xle(s / L) + 0.12 * surf.chord(s / L) for s in ss)
    walls = sorted((min(x - h for x, h in r) - wall - 1.0, max(x + h for x, h in r) + wall + 1.0) for r in rows)
    free, a = [], lo
    for p, q in walls:
        if p < Xb:
            free.append((a, p, "larguero"))
            a = max(a, q)
    free.append((a, Xb, "bisagra"))
    want, best = surf.xle(y / L) + xc * surf.chord(y / L), None
    for i, (p, q, why) in enumerate(free):
        if q - p < Ws:
            continue
        x = min(max(want, p + Ws / 2), q - Ws / 2)
        if best is None or abs(x - want) < abs(best[0] - want) - 1e-9:
            best = (x, abs(x - want), why if x < want else ("larguero" if i else "borde de ataque"))
    return None if best is None else (best[0] + Ws / 2, best[1], best[2])


# ----------------------------------------------------------------------------------------------------------- bisagras: cuentas
def front0(surf, t, f, c):
    """Cuánto por delante del eje acaba la parte fija (mm), aproximado, para reservar sitio: medio hueco o el fondo del canal."""
    return surf.mid(t, f)[1] / 2 + SLOT if round_kind(c) else c.get("gap", 0.8) / 2


def front(c, s):
    """Lo mismo, exacto, para un mando ya preparado: distancia (X) del eje de la bisagra al fondo del canal (o al corte plano) en la estación s."""
    h = c.get("rnd")
    if not h:
        return c["gap"] / 2
    return (float(np.interp(s, h["S"], h["R"])) + h["slot"]) / h["cos"]


def reach(c):
    """Recorrido asegurado (mínimo, máximo) de un mando preparado o del diseño (`rng`: el de sus servos, si pide más)."""
    if c.get("rng"):
        return c["rng"]
    return REACH.get(c.get("vee") and "ruddervator" or c.get("kind") or c.get("group"), (-25.0, 25.0))


def _source(kind, d, c):
    p = d[kind]
    if isinstance(p.get("controls"), list):
        return next((q for q in p["controls"] if q["id"] == c.get("cid")), {})
    sub = "elevons" if d.get("type") == "flying_wing" else {"htail": "elevator", "vtail": "rudder"}.get(kind, "ailerons")
    return p.get(sub) or {}


def _stations(a, b, end, step, half, bad):
    """Reparto de orejas o ranuras entre a y b: la primera a `end` del extremo, lejos de los tramos prohibidos."""
    n = max(2, math.ceil((b - a) / step) + 1)
    lo, hi = a + end, b - end
    if hi - lo < 2 * half + 4:
        n, lo, hi = 1, 0.5 * (a + b), 0.5 * (a + b)
    out = []
    for i in range(n):
        s0 = lo + (hi - lo) * i / max(n - 1, 1)
        for k in range(0, 121):                             # la más cercana que esté libre
            s = s0 + (k + 1) // 2 * (1 if k % 2 else -1)
            if lo - 1e-6 <= s <= hi + 1e-6 and all(not p - half < s < q + half for p, q in bad) and all(abs(s - q) >= 2 * half + 4 for q in out):
                out.append(s)
                break
    return sorted(out)


def _room(surf, hf, s):
    """Distancia (vertical, en su sección) del eje de la bisagra a la piel más cercana, en la estación s."""
    X, q = hf(s)
    _, x, z = _loc(surf, (X, q, surf.z0 + s) if surf.vert else (X, s, q))
    t = s / surf.L
    c = surf.chord(t)
    if not 0 < x < c:
        return -1.0
    xs, zu, zl = surf.af(min(max(t, 0.0), 1.0))
    return min(float(np.interp(x / c, xs, zu)) * c - z, z - float(np.interp(x / c, xs, zl)) * c)


def halves(kind, surf, c):
    """¿Es una mitad de un elevador (también el de un canard) que se puede unir a la otra con un alambre en U por el eje?"""
    return (kind == "htail" or c.get("group") == "elevator") and not surf.roll and surf.sides == 2


def gap_half(c, w, a0, r, z, Rc):
    """Medio ancho del hueco (en su fondo, r mm detrás del eje) de una lengüeta de medio ancho w que empieza en a0 y mide ±z: como los dos se ensanchan hacia
    delante, al girar el mando a tope la lengüeta pide un poco más."""
    k, d = max(c["flare"]), math.radians(max(abs(v) for v in reach(c)) + 3.0)
    return EAR_CLEAR + max(w, w + a0 * (1 - k) + k * (Rc * (1 - math.cos(d)) + z * math.sin(d) - r))


def _ca_at(kind, surf, c, cuts):
    """Dónde van las bisagras de lámina: lejos de los cortes, del servo (y su cuerno), de donde el perfil es muy fino y, en un elevador, del
    alambre en U del centro."""
    sa, sb, m = c["sa"], min(c["sb"], surf.L), c.get("servo_meta")
    Rm = max(c["rnd"]["R"])
    end = gap_half(c, CA_W, CA_G, CA_G, min(CA_R, Rm + 0.1), Rm + c["rnd"]["slot"]) + (1.0 + Rm) * max(c["flare"]) + 2.0                    # el hueco de la lengüeta (se ensancha a 45°) no llega al extremo ni a un corte
    bad = [(q - end + CA_L / 2, q + end - CA_L / 2) for q in cuts] + ([(min(m["y"] - 17.0, m["span"][0] - 2.0), max(m["y"] + 17.0, m["span"][1] + 2.0)) if m.get("span") else (m["y"] - 17.0, m["y"] + 17.0)] if m else []) + c["rnd"]["thin"]
    if halves(kind, surf, c) and sb - sa > 110:
        bad.append((sa - 99, sa + U_ROOT))
    return _stations(sa, sb, end, CA_STEP, CA_L / 2, bad)


def after_servo(kind, surf, ctrls, cuts):
    """Con los huecos de servo ya puestos, las bisagras de lámina se apartan de ellos (si caben)."""
    for c in ctrls or []:
        if c.get("ca"):
            c["ca"]["s"] = _ca_at(kind, surf, c, cuts) or c["ca"]["s"]


def _sides(surf, hf, s, dx=0.0):
    """Distancia del eje (corrido dx mm de X) a la piel de arriba y a la de abajo en la estación s, o None fuera de la cuerda."""
    X, q = hf(s)
    X += dx
    _, x, z = _loc(surf, (X, q, surf.z0 + s) if surf.vert else (X, s, q))
    t = min(max(s / surf.L, 0.0), 1.0)
    c = surf.chord(t)
    if not 0 < x < c:
        return None
    xs, zu, zl = surf.af(t)
    return float(np.interp(x / c, xs, zu)) * c - z, z - float(np.interp(x / c, xs, zl)) * c


def _lip(surf, hf, s, Rc, cos, nz, top):
    """Dónde acaban los labios de la parte fija en la estación s: mm por delante del eje. Con LIP mm de grueso como poco y sin que la piel del
    mando los toque girando `top` grados."""
    xl = Rc
    for x in np.arange(0.0, Rc, 0.1):
        q = _sides(surf, hf, s, -x / cos)
        if q is not None and min(q) * nz - math.sqrt(max(Rc * Rc - x * x, 0.0)) >= LIP:
            xl = float(x)
            break
    a = math.radians(top)
    for x in np.arange(0.0, 4 * Rc, 0.25):                    # puntos de la piel del mando que al girar pasan por fuera del canal
        q = _sides(surf, hf, s, x / cos)
        if q is None:
            break
        for h in q:
            h = max(h, 0.0) * nz
            if math.hypot(x, h) > Rc - 0.2:
                xl = max(xl, h * math.sin(a) - x * math.cos(a) + 0.3)
    return min(xl, Rc)


def _fewer(P, tol):
    """Quita los puntos de una línea quebrada que sobran: ninguno queda a más de tol."""
    a, b = P[0], P[-1]
    d = [abs(r - (a[1] + (b[1] - a[1]) * (s - a[0]) / max(b[0] - a[0], 1e-9))) for s, r in P]
    k = max(range(len(P)), key=lambda i: d[i])
    return [a, b] if d[k] <= tol else _fewer(P[:k + 1], tol)[:-1] + _fewer(P[k:], tol)


def _round(kind, surf, c, hf, slope, slot=SLOT):
    """Frente redondo de un mando: radio de la nariz en cada estación, holgura, dónde acaban los labios y dónde es muy fino. (marco plano)"""
    sa, sb = c["sa"], min(c["sb"], surf.L)
    _, _, _, n, _ = _axes(surf, dict(c, hf=hf))
    nz = max(abs(float(n[1 if surf.vert else 2])), 0.5)
    S = [float(v) for v in np.linspace(sa, sb, 9)]
    S = sorted(set(S) | {float(y) for y in surf.ss(sa, sb)[1:-1] if min(abs(y - q) for q in S) > 0.5})
    R = [max(_room(surf, hf, s) * nz - NOSE_IN, 0.35) for s in S]
    lin = lambda s: R[0] + (R[-1] - R[0]) * (s - sa) / max(sb - sa, 1e-6)
    if max(abs(r - lin(s)) for s, r in zip(S, R)) < 0.06:      # planta recta: un cono
        k = min(r / lin(s) for s, r in zip(S, R))
        S, R = [S[0], S[-1]], [R[0] * k, R[-1] * k]
    else:                                                      # planta curva: los tramos justos (0,1 mm de error, menos que lo que la nariz va por dentro de la piel)
        S, R = map(list, zip(*_fewer(list(zip(S, R)), 0.1)))
    cos = 1.0 / math.sqrt(1.0 + slope * slope)
    def lips(top):
        xl = [_lip(surf, hf, s, r + slot, cos, nz, top) for s, r in zip(S, R)]
        if len(S) == 2:                                        # (entre los dos extremos tampoco puede faltar)
            m = [_lip(surf, hf, sa + (sb - sa) * u, R[0] + (R[1] - R[0]) * u + slot, cos, nz, top) - (xl[0] + (xl[1] - xl[0]) * u) for u in (0.25, 0.5, 0.75)]
            xl = [min(q + max(max(m), 0.0), r + slot) for q, r in zip(xl, R)]
        return [float(q) for q in xl]
    xl, top = lips(SPARE), SPARE
    few = max(abs(v) for v in reach(c)) + 6.0
    if few < SPARE and max(x / (r + slot) for x, r in zip(xl, R)) > 0.8:                                            # planta curva: la bisagra es recta y la piel se le aparta por un lado; ahí, sólo lo que pide su recorrido, para que los labios tapen
        q = lips(few)
        if max(a - b for a, b in zip(xl, q)) > 0.5:
            xl, top = q, few - 1.0
    thin, a = [], None
    for s in np.arange(sa, sb + 0.99, 1.0):                    # donde no cabe una lámina con plástico a los dos lados
        lo = 2 * _room(surf, hf, float(min(s, sb))) < CA_MIN
        if lo and a is None:
            a = float(s)
        if a is not None and (not lo or s >= sb - 0.01):
            thin.append((a, float(s)))
            a = None
    if a is not None:
        thin.append((a, sb))
    return {"S": S, "R": R, "xl": xl, "slot": slot, "cos": cos, "thin": thin, "n": n, "top": top}


def _ends(surf, c, hf, rng):
    """Lo que hay que quitar en los extremos de un mando para que al girar no roce los costados del hueco (la bisagra casi nunca es paralela a la
    envergadura): (mm en el extremo de dentro, igual en toda la cuerda; [(mm detrás del eje, mm)] en el de fuera)."""
    P, e, f, n, ds = _axes(surf, dict(c, hf=hf))
    k = 2 if surf.vert else 1
    out = []
    for s, sg in ((c["sa"], -1.0), (min(c["sb"], surf.L), 1.0)):
        ch, X0 = surf.chord(s / surf.L), hf(s)[0] - surf.xle(s / surf.L)
        h0 = max(_room(surf, hf, s), 0.5) + 0.5
        xs = np.r_[-h0 - SLOT, 0.0, np.linspace(0.1, 1.0, 10) * (ch - X0 + 1.0)]
        need = []
        for x in xs:
            h = h0 if x <= 0 else h0 * (1 - 0.8 * x / max(ch - X0, 1.0))
            m = 0.0
            for d in np.radians(np.linspace(rng[0], rng[1], 13)):
                for z in (-h, 0.0, h):
                    v = -f * (x * (math.cos(d) - 1) - z * math.sin(d)) + n * (x * math.sin(d) + z * (math.cos(d) - 1))
                    m = max(m, float(v[k]) * sg)
            need.append(max(m + 0.25 - c["gap"], 0.0))
        out.append((xs, np.array(need)))
    ti = float(out[0][1].max())
    xs, q = out[1]
    t0 = float(q[xs <= 0].max())
    sl = max(max((v - t0) / x for x, v in zip(xs, q) if x > 0), 0.0)
    return ti, [(float(xs[0]), t0), (0.0, t0), (float(xs[-1]) + 20.0, t0 + sl * (float(xs[-1]) + 20.0))]


def flare(slope):
    """Cuánto se ensanchan orejas y huecos por cada mm hacia delante (por abajo, por arriba): 45° contando la flecha de la bisagra, para que de pie se impriman solos."""
    a = math.degrees(math.atan(slope))
    k = lambda v: math.tan(math.radians(45.0 + min(max(v, 0.0), 20.0)))
    return k(a), k(-a)


def _pin_way(surf, hf, dd, sa, sb, end, tip, root, cuts, others, u):
    """Por dónde se mete una varilla de dd mm: (cuál, de, a, desde dónde va abierto el agujero o None) o None si no hay por dónde.
    Primero por la punta: se puede meter y sacar con todo ya pegado, y no estorba al alambre que une las dos mitades de un elevador (u), que va por ese mismo eje
    en el centro: por eso un elevador nunca se cuelga por la raíz ni por un corte. En una punta que se afila, el último tramo del agujero queda abierto."""
    free = lambda a, b: not any(p < b - 0.6 and q > a + 0.6 for p, q in others)
    r = (dd + OUT_BORE) / 2
    if end >= sb and (tip - sb < 0.6 or free(sb, tip)):
        out = None
        for s in np.arange(sb, tip + 0.01, 1.0) if tip - sb >= 0.6 else ():
            if _room(surf, hf, float(s)) < r + OUT_WALL:
                out = float(s)
                break
        if out is None or tip >= surf.L - 0.5 and out - sb >= max(4.0, 0.25 * (tip - sb)):      # (el trozo de detrás de la ranura tiene que quedar bien agarrado)
            return "tip", sb, tip, out
    if u:
        return None
    if sa - root < 0.6 or free(root, sa) and min(_room(surf, hf, float(s)) for s in np.linspace(root, sa, 7)) >= r + 0.6:
        return "root", root, sa, None
    q = next((q for q in cuts if sa + 41 <= q <= min(sb, end) - 41), None)
    return None if q is None else ("cut", q, q, None)          # …o por el corte, antes de juntar los dos trozos


def _pin(kind, surf, c, hf, cuts, others, want, auto, plug):
    """Varilla de un mando de frente redondo: {d, ears, way, span, back} o el motivo por el que no puede ir. plug: lo que entra la espiga o la llave en una junta."""
    sa, sb, L, h = c["sa"], min(c["sb"], surf.L), surf.L, c["rnd"]
    need = lambda q: q + PIN_BORE + 2 * PIN_WALL + 2 * NOSE_IN
    S = np.linspace(sa, sb, 25)
    T = [2 * _room(surf, hf, float(s)) for s in S]
    u = halves(kind, surf, c)
    keep = min(U_ROOT, 0.3 * (sb - sa)) if u else 0.0          # sitio del alambre que une las dos mitades
    others = [(q["sa"] - q["gap"], q["sb"] + q["gap"]) for q in others]
    tip = min([q for q in cuts if q >= sb - 0.5] + [L])
    root = max([q for q in cuts if q <= sa + 0.5] + [0.0])
    why = best = None
    for dd in sorted((q for q in PIN_DS if q <= want), reverse=True):
        if T[0] < need(dd):
            why = why or f"la bisagra mide {min(T):.1f} mm de grueso y la varilla más fina pide {need(PIN_DS[0]):.1f}"
            continue
        end = sb                                               # hasta dónde llega: donde el perfil deja de dar de sí (puntas muy afiladas)
        for i, (s, t) in enumerate(zip(S, T)):
            if t < need(dd):
                if min(T[i:]) < need(dd) - 0.4:                # (si sólo faltan un par de décimas, sigue hasta el final con 0,6 mm de pared)
                    end = float(s) - (sb - sa) / 24
                break
        if end - sa < 0.6 * (sb - sa):
            why = why or f"la bisagra mide {min(T):.1f} mm de grueso y la varilla más fina pide {need(PIN_DS[0]):.1f}"
            continue
        way = _pin_way(surf, hf, dd, sa, sb, end, tip, root, cuts, others, u)
        if way is None:
            why = "la varilla no se puede meter por la punta y por el centro estorba al alambre que une las dos mitades" if u else "no hay por dónde meter la varilla"
            continue
        R = lambda s: float(np.interp(s, h["S"], h["R"]))
        lo, hi = sa + keep, end
        half = EAR_HALF + EAR_CLEAR + (dd / 2 + PIN_WALL + 0.6 + max(h["R"])) * max(c["flare"]) + 4.0      # el hueco de una oreja no llega al extremo ni a un corte
        ss = _stations(lo, hi, half, EAR_STEP, 0.0, [(q - half, q + half) for q in cuts])
        if len(ss) < 2:
            why = "es demasiado corto para una varilla"
            continue
        ears = [(s, min(max(dd / 2 + 1.6, 2.6), R(s) + 0.1)) for s in ss]
        g = c["gap"] / 2
        ra = lo + (g + 1.0 if not keep else 1.0)
        rb = sb - (0.5 if sb >= L - 0.5 else g + 0.5) if end >= sb else end - 1.0
        if way[0] == "tip" and sb < L - 0.5 and tip - sb >= 0.6:    # llega hasta donde asoma, en la parte fija: ahí se pega y se puede volver a sacar
            rb = max(rb, tip - plug if tip < L - 0.5 else tip - 0.5 if way[3] is None else min(way[3] + 3.0, tip - 0.5))
        if way[0] == "root" and sa - root >= 0.6:              # (en una junta, sin llegar a donde entran la espiga o la llave)
            ra = min(ra, root + plug)
        q = {"d": dd, "ears": ears, "way": way[:3], "open": way[3], "T": round(min(T), 2), "back": (dd + PIN_BORE) / 2 + PIN_WALL - 0.4, "tube": (dd + PIN_BORE) / 2 + PIN_WALL,
             "span": (ra, rb), "keep": keep}
        if way[0] == "tip" or not auto:
            return q
        best = best or q                                       # de serie, mejor una de 1,5 que entre por la punta que una de 2 que no
        if dd <= 1.5:
            break
    return best or why or "no cabe"


def prepare(kind, d, surf, ctrls, cuts, warns):
    """Deja en cada mando lo que hace falta para su bisagra. Frente redondo: c['rnd'], con c['pin'] o c['ca'] (o ninguno: cinta) y c['front'] (el máximo).
    Cinta elegida a mano: c['bevel']. En todos, c['trim'] (extremos) y c['why'] (por qué no lleva varilla). Sin el campo hinge_kind, nada."""
    L = surf.L
    for c in ctrls or []:
        if c.get("kind") == "spoiler":
            continue
        src = _source(kind, d, c)
        if not src.get("hinge_kind"):
            continue
        o, lab = hinge_opts(src), c["label"]
        if surf.roll and kind == "htail":
            c["vee"] = True
        sa, sb = c["sa"], min(c["sb"], L)
        hf, slope = surf.hinge_fn(c["sa"], max(c["sb"], c["sa"] + 1), c["hinge"])
        c["trim"] = _ends(surf, c, hf, reach(c))
        if o["hinge_kind"] == "tape":
            c.update(hinge_kind="tape", bevel=True)
            continue
        c["rnd"], c["flare"] = _round(kind, surf, c, hf, slope), flare(slope)
        cc = [q for q in cuts if sa - 40 < q < sb + 40]
        others = [q for q in ctrls if q is not c and q.get("kind") != "spoiler"]
        pin, auto = None, o["hinge_kind"] == "auto"
        if o["hinge_kind"] != "ca":
            pin = _pin(kind, surf, c, hf, cuts, others, 2.0 if auto else o["pin_d"], auto, d["print"]["tenon_len"] + 4.0)
            if isinstance(pin, dict):
                c.update(hinge_kind="pin", pin=pin)
                if not auto and pin["d"] < o["pin_d"]:
                    warns.append(f"{lab}: la varilla de {o['pin_d']:g} mm no cabe en la bisagra ({pin['T']:.1f} mm de grueso): se usa la de {pin['d']:g} mm.")
            else:
                c["why"] = pin
        if not c.get("pin"):
            back = min((1 - _frac(surf, hf, s)) * surf.chord(s / L) for s in (sa, sb))
            at = _ca_at(kind, surf, c, cc)
            if at and (len(at) > 1 or sb - sa < 110):
                dp = min(CA_D, 0.55 * back)                    # en un mando muy fino, menos hondo: que quede plástico a los dos lados de la ranura
                while dp > 5.0 and any(sum(_sides(surf, hf, s, dp) or (0, 0)) < 1.7 for s in at):
                    dp -= 0.5
                c.update(hinge_kind="ca", ca={"s": at, "depth": float(dp)})
            else:                                              # diminuto: cinta por la cara de arriba, con más holgura porque ahí el eje sube a la piel
                a = math.radians(max(abs(v) for v in reach(c)) + 3.0)
                c["rnd"] = _round(kind, surf, c, hf, slope, max(SLOT, 2 * (max(c["rnd"]["R"]) + NOSE_IN) * math.sin(a / 2) + 0.15))
                c.update(hinge_kind="tape")
                c["why"] = "el perfil es muy fino"
            if not auto and o["hinge_kind"] == "pin" or c["hinge_kind"] == "tape":
                warns.append(f"{lab}: {c.get('why') or 'es muy fino'}: " + ("lleva bisagras de lámina." if c.get("ca") else "se queda con cinta."))
        c["front"] = max(front(c, s) for s in c["rnd"]["S"])


def _frac(surf, hf, s):
    X, q = hf(s)
    _, x, _ = _loc(surf, (X, q, surf.z0 + s) if surf.vert else (X, s, q))
    return x / surf.chord(s / surf.L)


# ----------------------------------------------------------------------------------------------------------- bisagras: sólidos (marco plano)
def _axes(surf, c):
    """(eje(s) → punto, dirección de la bisagra hacia la punta, hacia delante, normal)."""
    hf = c.get("hf") or surf.hinge_fn(c["sa"], max(c["sb"], c["sa"] + 1), c["hinge"])[0]

    def P(s):
        X, q = hf(s)
        return np.array([X, q, surf.z0 + s]) if surf.vert else np.array([X, s, q])
    e = P(c["sa"] + 100.0) - P(c["sa"])
    ds = 100.0 / float(np.linalg.norm(e))
    e = e / np.linalg.norm(e)
    f = np.array([-1.0, 0, 0]) - e * float(-e[0])
    f /= np.linalg.norm(f)
    return P, e, f, np.cross(e, f), ds


def _hexa(C, f, n, e, x, z, y):
    q = [[C + f * a + n * b + e * w for a, b in ((x[0], z[0]), (x[1], z[0]), (x[1], z[1]), (x[0], z[1]))] for w in y]
    return ac._loft([np.array(v) for v in q])


def pocket_r(c, re):
    """Radio del hueco de una oreja en el mando: con el mando a tope, el borde del hueco no puede bajar hasta la oreja (de medio grueso re)."""
    return max(re + 0.6, re / math.cos(math.radians(max(abs(v) for v in reach(c)) + 5.0)) + 0.2)


def _slab(surf, a, b):
    """Rebanada entre las estaciones a y b (corta los extremos del mando a escuadra)."""
    return ac._box((-3000, -3000, surf.z0 + a), (9000, 3000, surf.z0 + b)) if surf.vert else ac._box((-3000, a, -3000), (9000, b, 3000))


def _prism(C, f, e, n, pts, h):
    """Prisma de altura ±h con la planta pts = [(hacia delante, a lo largo)]."""
    return ac._loft([np.array([C + f * a + e * b + n * z for a, b in pts]) for z in (-h, h)])


def _span_hits(s, half, s0, s1):
    return s - half < s1 and s + half > s0


def _radius(c, s, dr=0.0):
    return max(float(np.interp(s, c["rnd"]["S"], c["rnd"]["R"])) + dr, 0.3)


def _bar(surf, c, u0, u1, dr):
    """Sólido de revolución alrededor del eje entre las estaciones u0 y u1 (cortado a escuadra), con el radio de la nariz más dr."""
    from build123d import Axis, Face, Plane, Solid
    P, e, f, n, ds = _axes(surf, c)
    # la costura de la superficie queda hacia atrás, en lo que siempre se quita: por delante, OCC a veces mallaba mal el fondo del canal
    m = 0.6 * (max(c["rnd"]["R"]) + max(dr, 0.0)) + 3.0
    S = [u0 - m] + [s for s in c["rnd"]["S"] if u0 - m + 0.3 < s < u1 + m - 0.3] + [u1 + m]
    R = [_radius(c, s, dr) for s in S]
    if len(S) == 2 or max(R) - min(R) < 1e-3:
        A, B = P(S[0]), P(S[-1])
        pl, ln = Plane(origin=tuple(map(float, A)), x_dir=tuple(map(float, -f)), z_dir=tuple(map(float, B - A))), float(np.linalg.norm(B - A))
        k = Solid.make_cylinder(R[0], ln, pl) if max(R) - min(R) < 1e-3 else Solid.make_cone(R[0], R[-1], ln, pl)
    else:
        A = P(S[0])
        Q = [P(s) for s in S]
        w = ac._poly_wire([A] + [q - f * r for q, r in zip(Q, R)] + [Q[-1]])
        k = Solid.revolve(Face(w), 360.0, Axis(tuple(map(float, A)), tuple(map(float, e))))
        if k.volume < 0:
            k = Solid(k.wrapped.Reversed())
    return ac._single(k & _slab(surf, u0, u1))


def _aft(surf, c, u0, u1, dr=0.0):
    """Todo lo que queda detrás de los labios de la parte fija entre u0 y u1 (con dr, desde dr mm más adelante)."""
    h, hf, big = c["rnd"], c["hf"], 2 * surf.cmax + 60
    S = [u0] + [s for s in h["S"] if u0 + 0.3 < s < u1 - 0.3] + [u1]
    out = []
    for s in S:
        X, q = hf(s)
        x = X - (float(np.interp(s, h["S"], h["xl"])) + dr) / h["cos"]
        out.append(np.array([(x, -big, surf.z0 + s), (X + big, -big, surf.z0 + s), (X + big, big, surf.z0 + s), (x, big, surf.z0 + s)] if surf.vert else
                            [(x, s, q - big), (X + big, s, q - big), (X + big, s, q + big), (x, s, q + big)]))
    return ac._loft(out)


def open_mesh(shape):
    """¿Saldría abierto el STL de esta pieza? (la malla se borra después: con ella puesta, OCC da por malas aristas que no lo son)"""
    from OCP.BRepTools import BRepTools
    from mech3d import aircraft_body
    n = aircraft_body._mesh_open(shape)
    BRepTools.Clean_s(shape.wrapped, True)
    return n > 0


def fixed_cuts(surf, c, wall, shell, more=0.0):
    """Canal de la parte fija de un mando de frente redondo: ([lo que se le quita], [lo que no se vacía por dentro]). more: labios más cortos (mm)."""
    if c.get("pin"):
        c["pin"]["more"] = more                                # (al repetir, la ranura de la punta también sale un pelo más larga y más ancha)
    if more:
        h = c["rnd"]
        c = dict(c, rnd=dict(h, xl=[min(x + more, r + h["slot"]) for x, r in zip(h["xl"], h["R"])]))
    a, b, e = c["mlo"], c["mhi"], c["rnd"]["slot"]
    cut = [_aft(surf, c, a, b), _bar(surf, c, a, b, e)]
    P, _, f, _, _ = _axes(surf, c)
    m = 0.5 * (a + min(b, surf.L))
    cut[1].m3d_probe = [P(s) + f * (_radius(c, s) + 0.5 * e) for s in (a + 0.2 * (m - a), m, m + 0.8 * (min(b, surf.L) - m))]
    if not shell:
        return cut, []
    w, b2 = wall, b if c["ctip"] else b + wall
    return cut, [_aft(surf, c, a - w, b2, w), _bar(surf, c, a - w, b2, e + w)]


def _fan(k, w, *X):
    """Contorno (hacia delante, a lo largo) que mide ±w en X[0] y se ensancha k = (abajo, arriba) mm por mm: arriba hacia delante y abajo de vuelta."""
    x0 = X[0]
    return [(x, w + max(x - x0, 0.0) * k[1]) for x in X] + [(x, -w - max(x - x0, 0.0) * k[0]) for x in X[::-1]]


def _tongue(C, f, n, e, a0, w, q, z, k):
    """Lengüeta de medio ancho w que nace en el fondo del canal (q) y llega hasta a0 mm por delante del eje. Se ensancha a 45°: de pie se imprime sola."""
    return ac._single(_hexa(C, f, n, e, (a0, q), (-z, z), (-w - 3 * q - 1, w + 3 * q + 1)) & _prism(C, f, e, n, _fan(k, w + a0, a0 - 0.01, q), z + 2))


def free_tools(surf, c, u0, u1, rng, wall):
    """Con servos y más recorrido que el asegurado: (lo que hay que volver a quitarle al mando, sus paredes por dentro). Vacío si ya gira de sobra."""
    lo, hi = reach(c)
    if not c.get("trim") or rng[0] >= lo - 0.01 and rng[1] <= hi + 0.01:
        return [], []
    rng = (min(rng[0], lo), max(rng[1], hi))
    cut, add = [], []
    if c.get("rnd"):                                         # los huecos de las orejas, más hondos
        c = dict(c, rng=rng)
        cut, add = moving_cuts(surf, c, u0, u1), moving_cuts(surf, c, u0, u1, wall)
    for w, out in ((0.0, cut), (wall, add)):
        out += trim_tools(surf, c, u1, w, rng) + (bevel(surf, c, u0, u1, w, rng) if c.get("bevel") else [])
        ti = _ends(surf, c, c["hf"], rng)[0] - c["trim"][0]
        if ti > 0.05 and abs(u0 - span_of(c, surf.L)[0]) < 0.6:
            out.append(_slab(surf, u0 - 5, u0 + ti + w))
    return cut, add


def _back(C, f, e, n, k, w, a1, wall, H):
    """Macizo de piel a piel detrás de una oreja: la pared del canal y 1,2 mm más."""
    hi, lo, x = w + a1 * k[1] + 1.0, w + a1 * k[0] + 1.0, a1 + wall
    return _prism(C, f, e, n, [(a1 - 2, hi), (x, hi), (x + 1.2, hi - 1.4), (x + 1.2, 1.4 - lo), (x, -lo), (a1 - 2, -lo)], H)


def fixed_tools(surf, c, s0, s1, wall, hollow):
    """Parte fija entre s0 y s1: (lo que se añade, lo que se quita, lo que no se puede vaciar por dentro)."""
    P, e, f, n, ds = _axes(surf, c)
    add, cut, keep = [], [], []
    h, k = c.get("pin"), c.get("flare")
    if h:
        for s, re in h["ears"]:
            C, a1 = P(s), _radius(c, s, c["rnd"]["slot"])
            half = EAR_HALF + a1 * max(k)
            if not s0 - 1e-6 <= s <= s1 + 1e-6:
                continue
            q = a1 + min(1.0, 0.6 * wall)                     # se mete un poco en la pared
            sec = ac._single(ac._cyl(C - e * (half + 1), C + e * (half + 1), re).fuse(_hexa(C, f, n, e, (0.0, q), (-re, re), (-half - 1, half + 1))))
            ear = ac._single(sec & _prism(C, f, e, n, [(-re - 1, 1.2)] + _fan(k, EAR_HALF, 0.0, q) + [(-re - 1, -1.2)], re + 2))
            add.append(ear)
            cut.append(ac._cyl(C - e * (half + 2), C + e * (half + 2), (h["d"] + EAR_BORE) / 2))
            if hollow:                                       # detrás de la oreja, la pared va maciza de piel a piel
                H = surf.cmax
                keep.append(_back(C, f, e, n, k, EAR_HALF, a1, wall, H))
        _, a, b = h["way"]
        if b - a >= 0.6 and h["way"][0] != "cut" and a - 2 < s1 and b + 2 > s0:        # por aquí se mete la varilla
            A, B = P(a - 2), P(b + 2)
            r = (h["d"] + OUT_BORE) / 2
            cut.append(ac._cyl(A, B, r))
            if hollow:
                keep.append(ac._cyl(A, B, r + 1.2))
            if h.get("open") is not None and s1 > h["open"]:     # punta que se afila: el final del agujero va abierto de piel a piel
                more = h.get("more", 0.0)
                C, B, H = P(h["open"] - 4 * more), P(b + 8), surf.cmax
                ln, w = float(np.linalg.norm(B - C)), r + 0.05 + 0.6 * more      # (un pelo más ancha que el agujero: rasantes, OCC dejaba astillas)
                cut.append(_hexa(C, f, n, e, (-w, w), (-H, H), (0.0, ln)))
                if hollow:
                    keep.append(_hexa(C, f, n, e, (-w - 1.25, w + 1.25), (-H, H), (-1.2, ln)))
    if c.get("ca"):
        for s in c["ca"]["s"]:
            if s0 <= s <= s1:
                C, a1 = P(s), _radius(c, s, c["rnd"]["slot"])
                add.append(_tongue(C, f, n, e, CA_G, CA_W, a1 + min(1.0, 0.6 * wall), min(CA_R, _radius(c, s) + 0.1), k))
                _ca(C, f, n, e, max(c["ca"]["depth"], a1 + 3.0), wall, hollow, 1, cut, keep)
                if hollow:
                    keep.append(_back(C, f, e, n, k, CA_W, a1, wall, surf.cmax))
    return add, cut, keep


def _ca(C, f, n, e, dp, wall, hollow, sg, cut, keep):
    """Ranura de una bisagra de lámina a media altura, desde el eje hasta dp mm hacia delante (sg = 1) o hacia atrás (−1)."""
    q = _hexa(C, f * sg, n * sg, e, (-0.5, dp + 0.5), (-CA_T / 2, CA_T / 2), (-CA_L / 2 - 0.2, CA_L / 2 + 0.2))
    q.m3d_probe = [C + f * sg * (dp - 1.0) + e * v for v in (-6.0, 0.0, 6.0)]
    cut.append(q)
    if hollow:
        a, b, h = CA_L / 2 + 1.2, dp + 1.7, CA_T / 2 + 1.2
        keep.append(_prism(C, f * sg, e, n, [(-1.0, a + b), (0.0, a + b), (b, a), (b, -a), (0.0, -a - b), (-1.0, -a - b)], h))


def add_fixed(shape, surf, trail, s0, s1, wall, hollow):
    """Orejas, taladros y ranuras de todas las bisagras de un trozo fijo. → (sólido, lo que no se puede vaciar)."""
    keep = []
    for c in trail:
        if not (c.get("pin") or c.get("ca")):
            continue
        add, cut, kp = fixed_tools(surf, c, s0, s1, wall, hollow)
        keep += kp
        if add:                                             # todas juntas y, si OCC se salta alguna, de una en una y corridas un pelo
            r = ac._single(shape.fuse(*add))
            if r.is_valid and r.volume > shape.volume + sum(0.2 * q.volume for q in add) and len(r.solids()) == 1:
                shape, add = r, []
        for q in add:
            for k in (0.0, 0.004, -0.007):
                r = ac._single(shape.fuse(ac.Pos(k, 0, k / 2) * q if k else q))
                if r.is_valid and r.volume > shape.volume + 0.2 * q.volume:
                    shape = r
                    break
        shape = _cut_all(shape, cut)
    return shape, keep


def _cut_all(shape, cut):
    if not cut:
        return shape
    shape = ac._cut(shape, cut)
    redo = []
    for t in cut:                                            # OCC a veces se salta una herramienta: se mira un punto de cada una y sólo se repite la que falte
        P = getattr(t, "m3d_probe", None)
        if P is None and getattr(t, "axis_m3d", None) is not None:
            a, b = np.array(t.axis_m3d[0]), np.array(t.axis_m3d[1])
            P = [a + (b - a) * u for u in (0.15, 0.35, 0.5, 0.65, 0.85)]
        if not P or any(ac._ctx()._inside(shape, P)):
            redo.append(t)
    return ac._recut(shape, redo) if redo else shape


def _nose(surf, c, u0, u1, dr=0.0, back=0.4):
    """Media barra alrededor del eje entre u0 y u1, con el radio de la nariz menos dr."""
    P, e, f, n, ds = _axes(surf, c)
    q, A = max(c["rnd"]["R"]) + 5, P(u0 - 30.0)
    ln = float(np.linalg.norm(P(u1 + 30.0) - A))
    return ac._single(_bar(surf, c, u0, u1, -dr) & _hexa(A, f, n, e, (-back, q), (-q, q), (-1.0, ln + 1.0)))


def trim_tools(surf, c, u1, wall=0.0, rng=None):
    """Cuña que se le quita al extremo de fuera del mando para que al girar no roce el costado (con wall > 0, engordada: por ahí no se vacía)."""
    _, Q = c["trim"] if rng is None else _ends(surf, c, c["hf"], rng)
    if c.get("ctip") or abs(u1 - (c["sb"] - c["gap"] / 2)) > 0.6 or max(t for _, t in Q) < 0.05:
        return []
    Q = [(x, t + 0.06) for x, t in Q]                        # (nunca rasante con la cara del extremo: dejaba astillas)
    X, q = c["hf"](u1)
    H, B = surf.cmax + 60, []
    for z in (-H, H):
        at = (lambda x, s: (X + x / c_, z, surf.z0 + s)) if surf.vert else (lambda x, s: (X + x / c_, s, q + z))
        c_ = c["rnd"]["cos"] if c.get("rnd") else 1.0
        B.append(np.array([at(x, u1 - t - wall) for x, t in Q] + [at(Q[-1][0], u1 + 9.0), at(Q[0][0], u1 + 9.0)]))
    return [ac._loft(B)]


def span_of(c, L):
    """Estaciones donde empieza y acaba la pieza de un mando."""
    return c["sa"] + c["gap"] / 2 + (c["trim"][0] if c.get("trim") else 0.0), (L if c["ctip"] else c["sb"] - c["gap"] / 2)


def moving(surf, c, u0, u1):
    """Mando con el frente redondo, macizo y todavía sin taladro: el perfil detrás del eje + la nariz redonda."""
    body = ac._single(surf.solid(u0, u1) & surf.cutter(c["hf"], 0.0, u0 - 5, u1 + 5))
    return ac._single(body.fuse(_nose(surf, c, u0, u1)))


def moving_cuts(surf, c, u0, u1, wall=0.0):
    """Huecos de las orejas o lengüetas, y taladro de la varilla o ranuras de lámina en el mando (con wall > 0, engordados: por ahí no se vacía)."""
    P, e, f, n, ds = _axes(surf, c)
    h, out = c.get("pin"), []
    F, k = max(c["rnd"]["R"]) + 2.0, c.get("flare")
    for s, re in h["ears"] if h else ():
        if not _span_hits(s, EAR_HALF + EAR_CLEAR + (pocket_r(c, re) + F + wall) * max(k) + wall + 2, u0, u1):
            continue
        q = pocket_r(c, re)
        Rc = _radius(c, s, c["rnd"]["slot"])
        C, r, a = P(s), q + wall, gap_half(c, EAR_HALF, 0.0, q, re, Rc) + wall
        # se ensancha a 45° hacia delante: el techo del hueco sale del cuerpo del mando y se imprime de pie sin soportes
        gap = _prism(C, f, e, n, _fan(k, a, -r, F), 60)
        # si entre el hueco y la piel quedara una lámina de menos de 0,8 mm, se abre del todo
        if min(_room(surf, lambda v: (c["hf"](v)[0] + x, c["hf"](v)[1]), s) - math.sqrt(q * q - x * x) for x in (0.0, 0.5 * q, 0.8 * q)) >= 0.8:
            W = a + (r + F) * max(k) + 1
            pocket = ac._cyl(C - e * W, C + e * W, r)
            gap = ac._single(gap & ac._single(_hexa(C, f, n, e, (-wall, F + 1), (-70, 70), (-W, W)).fuse(pocket)))
        gap.m3d_probe = [C + n * 0.7 * re, C + f * 0.6 * _radius(c, s), C - n * 0.7 * re]
        out.append(gap)
    if h and not wall:
        a, b = h["span"]                                     # el agujero es ciego por el lado por donde no se mete: así la varilla no se escurre
        out.append(ac._cyl(P(a - 0.5 if h["way"][0] != "root" else u0 - 15), P(b + 1.0 if h["way"][0] != "tip" else u1 + 15), (h["d"] + PIN_BORE) / 2))
    for s in c["ca"]["s"] if c.get("ca") else ():
        Rc = _radius(c, s, c["rnd"]["slot"])
        a = gap_half(c, CA_W, CA_G, CA_G, min(CA_R, Rc - c["rnd"]["slot"] + 0.1), Rc) + wall
        if not _span_hits(s, a + (CA_G + F + wall) * max(k) + wall + 2, u0, u1):
            continue
        C, r = P(s), CA_G + wall
        gap = _prism(C, f, e, n, _fan(k, a, -r, F), 60)
        gap.m3d_probe = [C + e * v + n * 0.5 for v in (-8.0, 0.0, 8.0)]
        out.append(gap)
        t = [[], []]
        _ca(C, f, n, e, c["ca"]["depth"], 0.0, bool(wall), -1, *t)
        out += t[1] if wall else t[0]
    return out


def moving_void(surf, c, u0, u1, wall):
    """Lo que se puede vaciar en el frente de un mando hueco: con varilla, alrededor del tubo por donde pasa, que queda apoyado en el tabique de detrás. O None."""
    h, R = c.get("pin"), min(c["rnd"]["R"])
    if (R - wall - h["tube"] < 0.7 if h else R - wall < 1.5) or u1 - u0 < 2 * wall + 20:
        return None
    v = _nose(surf, c, u0 + wall, u1 - wall, wall, h["back"] if h else -0.2)
    if not h:
        return v
    P = _axes(surf, c)[0]
    return v.cut(ac._cyl(P(u0 - 15), P(u1 + 15), h["tube"]))


def void_back(c):
    """Desde dónde se puede vaciar un mando hueco (mm detrás del eje, sin contar la pared)."""
    return c["pin"]["back"] if c.get("pin") else CA_G if c.get("ca") else 0.3 if c.get("rnd") else c["gap"] / 2


def bevel_more(c, h):
    """Cuánto más se retrasa el bisel por el lado contrario a la cinta, a la altura h de la piel."""
    return h * math.tan(math.radians(max(abs(v) for v in reach(c)) + 3.0))


def bevel(surf, c, u0, u1, wall=0.0, rng=None):
    """Bisel de un mando con cinta: gira a tope alrededor de su eje y también si la cinta, pegada por la cara de arriba (la derecha en un timón), sube el
    giro hasta la piel. Por eso por abajo se quita más. (con wall > 0, engordado: por ahí no se vacía)"""
    P, e, f, n, ds = _axes(surf, c)
    lo, hi = rng or reach(c)
    up = 1.0 if float(n[1 if surf.vert else 2]) > 0 else -1.0
    cos, g, Z = abs(float(f[0])), c["gap"] / 2, surf.cmax * 0.5 + 20.0
    S = [u0 - 4.0, u1 + 4.0]
    T = [max(_room(surf, c["hf"], min(max(s, c["sa"]), min(c["sb"], surf.L))), 0.5) for s in S]
    out = []
    for sg, de in ((up, hi), (-up, -lo)):
        t = math.tan(math.radians(min(max(de, 1.0) + 3.0, 72.0)))
        B = []
        for s, h in zip(S, T):
            x0 = 0.2 - g * cos + wall * math.sqrt(1 + t * t) + (h * t if sg != up else 0.0)
            B.append(np.array([P(s) - f * x + n * (z * sg) for x, z in ((x0 - Z * t, -Z), (x0 + Z * t, Z), (-30.0 - 3 * Z, Z), (-30.0 - 3 * Z, -Z))]))
        out.append(ac._loft(B))
    return out


# ----------------------------------------------------------------------------------------------------------- lo que se compra y se cuenta
def rod_ends(surf, c):
    """Puntos (marco plano) de los dos extremos de la varilla de pasador."""
    P, *_ = _axes(surf, c)
    return P(c["pin"]["span"][0]), P(c["pin"]["span"][1])


def _way_at(surf, way):
    """Estación del corte por el que entra la varilla, 0 si entra por la raíz de toda la superficie o None si entra desde fuera del todo."""
    w, a, b = way
    v = {"tip": None if b >= surf.L - 0.5 else b, "root": a, "cut": a}[w]
    return None if v is None else round(float(v), 1)


def info(surf, ctrls):
    """Resumen de las bisagras de una superficie para el LEEME: [{kind, label, d, len, n, sides, way, vert}]."""
    out = []
    for c in ctrls or []:
        q = {"label": c["label"], "sides": surf.sides, "vert": bool(surf.vert)}
        if c.get("pin"):
            A, B = rod_ends(surf, c)
            out.append(dict(q, kind="pin", d=c["pin"]["d"], len=round(float(np.linalg.norm(B - A)), 1), n=len(c["pin"]["ears"]), way=c["pin"]["way"][0], at=_way_at(surf, c["pin"]["way"])))
        elif c.get("ca"):
            out.append(dict(q, kind="ca", n=len(c["ca"]["s"]), depth=round(c["ca"]["depth"], 1), why=c.get("why")))
        elif c.get("trim"):
            out.append(dict(q, kind="tape", len=round(min(c["sb"], surf.L) - c["sa"], 1), round=bool(c.get("rnd"))))
    return out


def rods(surf, ctrls):
    """Varillas de pasador que no se imprimen: [{name, d, p0, p1, mirror}] en el marco plano."""
    out = []
    for c in ctrls or []:
        if c.get("pin"):
            A, B = rod_ends(surf, c)
            out.append({"name": f"Varilla de la bisagra Ø{c['pin']['d']:g} × {np.linalg.norm(B - A):.0f} mm ({c['label'].lower()})", "d": c["pin"]["d"],
                        "p0": [round(float(v), 3) for v in A], "p1": [round(float(v), 3) for v in B], "mirror": surf.sides == 2})
    return out


ROD_G = 1.6e-3                                    # g/mm³ de la varilla: carbono (de acero pesaría cinco veces más)


def rod_items(d):
    """Lo que pesan las varillas de las bisagras y dónde: [(g, X)] (= rodItems de mandos.js)."""
    from mech3d import radio_links as rl
    out = []
    for c in rl.plane_of(d).ctls.values():
        if c.c.get("pin"):
            A, B = (c._w([P])[0] if c.surf.M is not None else P for P in rod_ends(c.surf, c.c))
            out.append((math.pi * c.c["pin"]["d"] ** 2 / 4 * float(np.linalg.norm(B - A)) * ROD_G, float(A[0] + B[0]) / 2))
    return out


def note(c):
    """Nota de la ficha de un mando."""
    if c.get("pin"):
        by = by_txt(c["pin"]["way"][0], c["group"] == "rudder")
        return (f"Frente redondo: gira sobre una varilla de {c['pin']['d']:g} mm que se mete {by} y pasa por las orejas del ala. Entre el mando y el canal del ala quedan "
                f"{SLOT:g} mm de aire. Una gota de pegamento sólo en el extremo por donde entra: así no se sale y el mando sigue girando.")
    if c.get("ca"):
        return (f"Frente redondo, con ranuras para {len(c['ca']['s'])} bisagras de lámina de {CA_L:g} mm de ancho, a {c['ca']['depth']:.0f} mm de hondo. Se pegan con cianoacrilato fluido."
                + (f" No lleva varilla porque {c['why']}." if c.get("why") else ""))
    if c.get("trim"):
        return "Se cuelga con cinta por el lado derecho: por el izquierdo lleva el bisel para girar." if c["group"] == "rudder" else "Se cuelga con cinta por arriba: por abajo lleva el bisel para girar."
    return None


def by_txt(way, vert=False):
    return "al juntar los dos trozos" if way == "cut" else ("por arriba" if way == "tip" else "por abajo") if vert else ("por la punta" if way == "tip" else "por la raíz")


def _y(L):
    L = list(dict.fromkeys(L))
    return L[0] if len(L) == 1 else ", ".join(L[:-1]) + " y " + L[-1]


def readme(infos, wire=False):
    """Líneas del LEEME: (compras, pasos). infos = [resumen de info()] de todas las superficies; wire: un alambre en U une las dos mitades del elevador."""
    buy, steps, L = [], [], [q for i in infos for q in i or []]
    for q in L:
        if q["kind"] == "pin":
            buy.append(f"Bisagra de «{q['label'].lower()}»: {q['sides']} × varilla recta de Ø{q['d']:g} mm (carbono; si es de acero pesa más) de {q['len']:.0f} mm de largo.")
        elif q["kind"] == "ca":
            buy.append(f"Bisagra de «{q['label'].lower()}»: {q['sides'] * q['n']} bisagras de lámina de {CA_L:g} × {2 * q['depth']:.0f} mm.")
        else:
            buy.append(f"Bisagra de «{q['label'].lower()}»: {q['sides']} × tira de cinta de {q['len']:.0f} mm (de fibra o de bisagra).")
    pin = [q for q in L if q["kind"] == "pin"]
    if pin:
        G = {}
        for q in pin:
            G.setdefault(by_txt(q["way"], q["vert"]), []).append(q["label"].lower())
        mid = G.pop("al juntar los dos trozos", [])
        by = _y([f"{k} ({_y(v)})" for k, v in G.items()]) if G else ""
        T = []
        if by:
            T = [f"Bisagras de varilla: pon el mando en su sitio, con las orejas del ala dentro de sus huecos, y mete la varilla {by}: el mando gira sobre ella.",
                 "Hazlo antes de pegar lo que tape ese extremo (una deriva o el estabilizador de una cola en T).",
                 "Si la varilla asoma y no deja asentar esa pieza, recórtala a ras.",
                 "En las puntas que se afilan, el final del agujero sale abierto, como una ranura: es normal."]
        if mid:
            T.append(f"{'' if by else 'Bisagras de varilla. '}En {_y(mid)}, la varilla entra por el corte; métela en el trozo de fuera antes de pegar los dos trozos y desliza el otro por ella al juntarlos.")
        T += ["Si no entra o el mando va duro, repasa los agujeros con una broca del grosor de la varilla.", "Una gota de pegamento sólo en el extremo por donde entra: así no se sale y el mando sigue girando."]
        if wire:
            T.append("El elevador déjalo para su paso: antes va el alambre que une sus dos mitades.")
        steps.append(" ".join(T))
    if any(q["kind"] == "ca" for q in L):
        steps.append("Bisagras de lámina (" + _y([q["label"].lower() for q in L if q["kind"] == "ca"]) + "): mete media bisagra en cada ranura de la parte fija y la otra media en el mando, comprueba que "
                     "gira sin rozar y echa unas gotas de cianoacrilato fluido por los dos lados.")
    if any(q["kind"] == "tape" for q in L):
        steps.append("Bisagras de cinta (" + _y([q["label"].lower() for q in L if q["kind"] == "tape"]) + "): junta el mando a la parte fija y pega una tira de cinta a todo lo largo por arriba (en un timón, "
                     "por el lado derecho). El bisel queda por el otro lado: ahí no pongas cinta.")
    return buy, steps


def how(infos, label, gap, short=False):
    """Cómo se cuelga un mando, para el LEEME. Sin datos de su bisagra, el mismo texto de siempre."""
    q = next((q for i in (infos or {}).values() if isinstance(i, dict) for q in i.get("hinges") or [] if q["label"] == label), None)
    if q:
        return {"pin": "con su varilla (ver «Bisagras de varilla»)", "ca": "con bisagras de lámina en sus ranuras (ver «Bisagras de lámina»)", "tape": "con cinta (ver «Bisagras de cinta»)"}[q["kind"]]
    if short is None:                                       # sólo si se sabe
        return ""
    return f"con cinta o bisagras (hueco de {gap:g} mm)" if short else f"con cinta adhesiva o bisagras de CA (hueco de {gap:g} mm)"


def early(info, k, vert=False):
    """Lo que hay que montar ANTES de cerrar una superficie, porque su varilla entra por la raíz o por un corte. Frases para el LEEME (o nada)."""
    G, out = {}, []
    for q in ((info or {}).get(k) or {}).get("hinges") or []:
        if q["kind"] == "pin" and q.get("at") is not None:
            G.setdefault(q["at"], []).append(q["label"].lower())
    for at, L in sorted(G.items(), reverse=True):
        out.append(f"Antes de pegarla, pon cada {_y(L)} con su varilla, que entra por abajo." if vert else
                   f"Antes de unir las dos mitades, pon cada {_y(L)} con su varilla, que entra por la raíz." if at < 0.5 else
                   f"Antes de pegar los trozos del corte que queda a {at:.0f} mm de la raíz, pon cada {_y(L)} con su varilla, que entra por ahí.")
    return "".join(" " + t for t in out)


def one_servo(d):
    """¿Mueve un solo servo las dos mitades de un elevador? (entonces las une un alambre en U)"""
    L = {str(q.get("control")) for q in (d.get("radio") or {}).get("links") or []}
    return any(c.type == "elevator" and c.side == "R" and len({c.id, c.id[:-1] + "L"} & L) == 1 for c in _plane(d).ctls.values()) if L else False


def _plane(d):
    from mech3d import radio_links as rl
    return rl.plane_of(d)


def elevator_step(info, d=None):
    hw = how(info, "Elevador", 0, None)
    if hw:
        t = f"Elevador: cuelga cada mitad {hw}."
        if d is not None and d.get("radio"):
            return t + (" Antes va el alambre en U que une las dos: está explicado en «SERVOS Y MANDOS», al final." if one_servo(d) else "")
        return t + " Para moverlas con un solo servo, ponlo primero en «Servos y mandos»: las piezas salen preparadas para el alambre en U que une las dos."
    return "Elevador: une las dos mitades con una varilla en U (alambre de 1.5 mm) y ponles bisagras."


def readme_of(info, d=None):
    return readme([i.get("hinges") for i in (info or {}).values() if isinstance(i, dict)], d is not None and one_servo(d))


def spar_text(s, clear, sides=2, one=False):
    """Línea del LEEME de un larguero recto."""
    k = {"rod": "varilla maciza de carbono", "strip": "pletina de carbono"}.get(s.get("kind"), "tubo")
    size = f"{s['d']:g} × {s.get('h') or 0:g} mm" if s.get("kind") == "strip" else f"Ø{s['d']:g} mm"
    if s.get("through"):
        return (f"1 × {k} de {size} y {2 * s['length'] - 2:.0f} mm de largo: recto y de una sola pieza, cruza el avión de lado a lado (sale del {s['pos'] * 100:.0f} % de la cuerda "
                f"del centro). Se mete por {'una punta' if one else 'la raíz, antes de juntar las dos mitades'}. El agujero es de {s['d'] + clear:g} mm")
    return (f"{sides} × {k} de {size} y {s['length'] - 2:.0f} mm de largo (uno por lado), recto desde el {s['pos'] * 100:.0f} % de la cuerda de la raíz. Se mete por la raíz. "
            f"El agujero es de {s['d'] + clear:g} mm")
