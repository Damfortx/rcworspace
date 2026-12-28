"""Avión de DOS CUERPOS completos unidos por el ala y la cola: fuselage.twin = {"on": true, "y"} (y = del centro del avión al centro de cada cuerpo).

Todo lo del cuerpo (fuselaje, cabina, motor, batería, rueda) se calcula en «el medio»: un avión virtual de UN cuerpo con la misma ala y la misma cola;
luego se pone en +y y, de espejo, en −y. Las mismas reglas que app/static/plane/twin.js: si cambias una, cambia la otra. mm.

    y_of(D)       separación pedida por un diseño sin normalizar, o 0 si no es (o no puede ser) de dos cuerpos
    y(d)          la del diseño normalizado (0 = un cuerpo)
    half(d)       el medio, ya normalizado (cola convencional: su única deriva es una de las dos)
    straight_to(d) hasta qué Y va recta el ala
    both(piezas, y) piezas del medio → derecha (_R, en +y) e izquierda (_L, su espejo)
"""
import copy
import math
import re

from mech3d import aircraft as A

APART = 60.0                                                    # al separar piezas, cada cuerpo se va hacia su lado


def y_of(D):
    from mech3d import aircraft_body as B
    f = D.get("fuselage") if isinstance(D.get("fuselage"), dict) else {}
    t = f.get("twin")
    if not isinstance(t, dict) or not A._b(t.get("on"), False) or D.get("type") == "flying_wing" or not A._b(f.get("on", True)):
        return 0.0
    row = B.kinds().get(f.get("kind") or "classic")
    if not row or not row.get("twin"):
        return 0.0
    on = lambda k, dflt: isinstance(D.get(k), dict) and A._b(D[k].get("on", dflt), dflt)
    if on("wing2", False) or on("wing3", False) or (D.get("tail") or {}).get("type") != "twin" or not on("htail", True) or not on("vtail", True):
        return 0.0
    if ((D.get("engines") or {}).get("layout") or "nose") != "nose" or not A._b((f.get("firewall") or {}).get("on", True)):
        return 0.0
    b, W = A._f(D["wing"].get("span"), 1000, 100, 5000), A._f(f.get("width"), 70, 10, 600)
    lo, hi = W / 2 + 20, b / 2 - W / 2 - 30
    return A._f(t.get("y"), 0.123 * b, lo, hi) if hi > lo else 0.0


def y(d):
    t = d["fuselage"].get("twin")
    return float(t["y"]) if t else 0.0


NEW = ("observer", "whale", "barrel", "old_glider", "duster", "tube_jet")


def new(d):
    """¿Lleva algo del 25 dic 2026 (dos cuerpos o uno de los seis cuerpos nuevos)? Los arreglos de malla sólo se hacen en ellos: las piezas de los 37 de antes no cambian."""
    f = d.get("fuselage") or {}
    return bool(f.get("twin") or f.get("half")) or f.get("kind") in NEW


def half(d):
    if not y(d):
        return d
    h = copy.deepcopy(d)
    h["fuselage"].pop("twin")
    h["fuselage"]["half"] = True
    h["tail"].update(type="conventional", fins=1, fin_y=0.0, cant=0.0, ventral=0.0)
    return h


def straight_to(d):
    return math.ceil(y(d) + d["fuselage"]["width"] / 2 + 12) if y(d) else 0


S_C = 400.0                                                     # MPa que se le piden como mucho al carbono corriente (aguanta más)


def tube_d(d):
    return max((float(s["d"]) for s in d["wing"].get("spars") or [] if s.get("kind", "tube") == "tube"), default=0.0)


def one_leg(d):
    """MPa del tubo gordo (pared de 1 mm, sin contar la piel) si el avión cae sobre un solo cuerpo a 3 g: la cuenta de foam_twin.one_leg. Igual en twin.js."""
    D = tube_d(d)
    if D < 3:
        return math.inf
    return 3 * 9.81 * 0.35 * d["mass"]["target_g"] / 1000 * 2 * y(d) * 32 * D / (math.pi * (D ** 4 - (D - 2) ** 4))


def tid(i, s):
    return i.replace("fus_", "fus_" + s, 1) if re.match(r"fus_\d", i) else f"{i}_{s}"


def tname(n, s):
    lado = "derecho" if s == "R" else "izquierdo"
    if n.startswith("Fuselaje"):
        return n.replace("Fuselaje", "Cuerpo " + lado, 1)
    k = n.replace(" de la rueda de morro", " de la rueda").replace("Rueda de morro", "Rueda")
    m = re.search(r" \(|, ", k)
    return f"{k} del cuerpo {lado}" if m is None else f"{k[:m.start()]} del cuerpo {lado}{k[m.start():]}"


def both(pieces, ty):
    """Cada pieza del medio, en su cuerpo derecho y (espejo) en el izquierdo. p["twin"] = lado; p["ty"] = lo que se ha movido (para sus ayudas visuales)."""
    from mech3d import aircraft_body as B
    out, left = [], []
    for p in pieces:
        r = dict(p, id=tid(p["id"], "R"), name=tname(p["name"], "R"), shape=A.Pos(0, ty, 0) * p["shape"], ty=ty, twin="R", explode=[p["explode"][0], p["explode"][1] + APART, p["explode"][2]])
        r.pop("mesh", None)
        q = A._mirror_piece(r, tid(p["id"], "L"), tname(p["name"], "L"))
        q["twin"] = "L"
        if getattr(A._JOBCTX, "job", None) is None:             # (en /build la izquierda espeja la malla de la derecha)
            B.fine_mesh(q["shape"])
        out.append(r)
        left.append(q)
    return out + left


def joints(L, s):
    """Vecinas de una pieza del cuerpo: las del mismo lado."""
    for j in L:
        w = j["with_id"]
        j["with_id"] = w[:-3] + "_L" + w[-1] if s == "L" and re.search(r"_R\d$", w) else w if re.match(r"(wing|htail|vtail)", w) else tid(w, s)
    return L


# ----------------------------------------------------------------------------------------------------------- los tubos, enteros de cuerpo a cuerpo
def tube_runs(L, y1):
    """Trozos de compra de un tubo que llega a ±L: uno de 1 m centrado y, si faltan más de 7 cm, uno por punta con empalme (nunca entre los cuerpos). [(desde, hasta)] en Y."""
    m = max(500.0, y1 + 20.0)
    return [(-min(L, m), min(L, m))] if L <= m + 70 else [(-m, m), (m, L), (-L, -m)]


def tube_name(dd, a, b, lab, rod=False):
    ln = f"{'Varilla' if rod else 'Tubo'} de carbono Ø{dd:g} × {math.floor(b - a + 0.5)} mm"
    return f"{ln} ({lab}, entero de lado a lado)" if a < 0 < b else f"{ln} ({lab}, punta {'derecha' if a > 0 else 'izquierda'}, con empalme)"


def rods(d, kind, spar_info):
    """[(Ø, largo, nombre, P0, P1)] de los largueros del ala o del estabilizador, o None si no son rectos de un lado a otro (diedro o torsión puestos a mano)."""
    if not y(d) or kind not in ("wing", "htail"):
        return None
    out = []
    for s in spar_info:
        if "p0" not in s or s.get("kind", "tube") not in ("tube", "rod") or s["p0"][1] > 1 or abs(s["p1"][2] - s["p0"][2]) > 1.5 or abs(s["p1"][0] - s["p0"][0]) > 1.5:
            return None
        (x0, _, z0), (x1, y1, z1) = s["p0"], s["p1"]
        at = lambda v: (x0 + (x1 - x0) * abs(v) / y1, v, z0 + (z1 - z0) * abs(v) / y1)
        for a, b in tube_runs(y1 - 1.0, straight_to(d)):
            out.append((s["d"], b - a, tube_name(s["d"], a, b, "ala" if kind == "wing" else "estabilizador", s.get("kind") == "rod"), at(a), at(b)))
    return out


def readme_tubes(d, kind, spar_info, clear):
    """Renglones del LEEME de esos largueros, o None."""
    R = rods(d, kind, spar_info)
    if not R:
        return None
    lab = "Ala" if kind == "wing" else "Estabilizador"
    out = []
    for q in spar_info:
        L = [r for r in R if r[0] == q["d"]]
        t = f"{lab}: 1 × Ø{q['d']:g} mm de {L[0][1]:.0f} mm, entero: pasa por los dos cuerpos, centrado en el avión, al {q['pos'] * 100:.0f} % de la cuerda. El agujero es de Ø{q['d'] + clear:g} mm."
        if len(L) > 1:
            t += f" Y 2 × de {L[1][1]:.0f} mm para las puntas, unidos con una varilla que entre justa (80 mm, con epoxi). Nunca un empalme entre los cuerpos."
        out.append(t)
    return out


def steps(d, groups, ids, info, fin):
    """Orden de montaje del avión de dos cuerpos. fin = los pasos del cuerpo, mandos y pegamento, ya escritos."""
    ty, tenon = y(d), d["print"]["joint"] == "tenon"
    L = ["Prueba cada junta en seco antes de pegar; si aprieta, lija un poco la espiga. Lija ligeramente las caras de corte.",
         "Los dos cuerpos: pega los trozos de cada uno del morro hacia la cola" + (" (el manguito de cada trozo entra en el siguiente)." if tenon else ".") + " Son iguales: haz los dos a la vez.",
         "Estabilizador: mete cada mitad en la ranura de su cuerpo, desde dentro, hasta que asome lo mismo por fuera.",
         "Junta los cuerpos: une con epoxi las dos mitades del estabilizador" + (" y su llave central" if "htail_key" in ids else "") + ", con su varilla de carbono entera de lado a lado, sobre una mesa plana.",
         "Ala: pega cada mitad de la raíz a la punta y únelas en el centro" + (" con la llave central" if "wing_key" in ids or "wing_front_key" in ids else "") + ". Mete los dos tubos de carbono enteros, de cuerpo a cuerpo, y deja que seque sobre una mesa plana.",
         f"Asienta el ala en los dos cuerpos y mide: entre centros tiene que haber {2 * ty:.0f} mm, lo mismo en los morros que en las colas. Sujétala con gomas o tornillos de nylon.",
         *A._mnd().readme_of(info, d)[1],
         "Derivas: una en cada cuerpo, en su ranura. Comprueba con una escuadra que quedan verticales y paralelas."]
    L[4] += A._mnd().early(info, "wing")
    L[-1] += A._mnd().early(info, "vtail", True)
    if "elevator" in groups:
        hw = A._mnd().how(info, "Elevador", 0, None)
        L.append("Elevador: va entre los dos cuerpos. " + (A._mnd().elevator_step(info, d).split(": ", 1)[1].replace("cuelga", "Cuelga", 1) if hw else
                 "Une sus dos mitades con una varilla en U (alambre de 2 mm) y ponles bisagras."))
    if "rudder" in groups:
        hw = A._mnd().how(info, "Timón de dirección", 0, None)
        L.append("Timones de dirección: " + (f"cuélgalos detrás de cada deriva {hw}" if hw else "pon las bisagras detrás de cada deriva") + ". Los dos se mueven a la vez y hacia el mismo lado.")
    return L + fin
