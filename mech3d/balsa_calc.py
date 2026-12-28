"""BALSA: las cuentas de resistencia que comparten alas, cuerpos, colas y motores (docs/avion/specs/balsa_todos.md §2).

Todo en N y mm, y todo A ROTURA: la carga ya lleva el × 1,5. Los límites son valores típicos prudentes, sin ensayar; están juntos en `LIM` para afinarlos cuando
alguien corte de verdad. Cada cuenta devuelve la PARTE de lo que aguanta (1 = justo al límite; ≤ 1 vale), salvo las que dicen otra cosa en su nombre.
No decide nada del avión: eso lo hace cada familia. Sólo biblioteca estándar y numpy.
"""
import math

import numpy as np

from mech3d import balsa_geo as geo

R = geo.RULES
G, SAFE = R["g"], R["load_safe"]
LIM = {                                                         # N/mm²: flexión, cortante, aplastamiento bajo un tubo o tornillo, y rigidez
    "balsa": {"bend": 10.0, "shear": 1.2, "crush": 1.5, "E": 2500.0},         # veta a lo largo; de canto o tumbada
    "ply": {"bend": 18.0, "shear": 2.5, "crush": 10.0, "E": 4000.0},          # chopo de 3 mm (como balsa_bi.B)
    "birch": {"bend": 35.0, "shear": 6.0, "crush": 20.0, "E": 8000.0},
    "pine": {"bend": 33.0, "shear": 4.0, "crush": 15.0, "E": 9000.0},
    "carbon": {"bend": 600.0, "shear": 30.0, "crush": 100.0, "E": 110000.0},    # varilla maciza
    "tube": {"bend": 400.0, "shear": 30.0, "crush": 60.0, "E": 90000.0},        # tubo de pared 1 mm
    "steel": {"bend": 1500.0, "shear": 600.0, "crush": 1500.0, "E": 200000.0},    # alambre de cuerda de piano
}
GLUE = {"balsa": 0.5, "wood": 1.5}                              # cola a cortante: sobre balsa, y contrachapado con contrachapado (epoxi)
TUBES = [tuple(q) for q in geo.DATA["tubes"]]                   # (fuera, dentro)


# ------------------------------------------------------------------------------------------------------------ cargas
def lift(W, n, k=1.0):
    """Lo que tira un ala a rotura: k = su parte del peso; W en kg."""
    return SAFE * n * W * G * k


def root_moment(W, n, span, k=1.0):
    """Momento en el centro con la carga repartida a partes iguales: L·b/8. Es la regla de balsa_wing.size (un ala que se estrecha pide algo menos)."""
    return lift(W, n, k) * span / 8


def moment_at(S, y, Mr):
    """Momento en la estación y (mm desde el centro) de una superficie que vale Mr en el centro; la carga va con la cuerda."""
    g = np.linspace(0.0, S.L, 400)
    c = np.array([S.chord(q / S.L) for q in g])
    f = lambda a: float(np.trapezoid(np.maximum(g - a, 0.0) * c, g))
    return Mr * f(float(y)) / max(f(0.0), 1e-9)


# ------------------------------------------------------------------------------------------------------------ piezas a flexión, cortante y pandeo
def rect_bend(M, b, h, mat, n=1):
    """Sección rectangular b × h (h en el sentido de la carga), n iguales."""
    return M / (n * b * h * h / 6) / LIM[mat]["bend"]


def round_bend(M, D, d=0.0, mat="tube", n=1):
    """Tubo o varilla (d = hueco)."""
    return M / (n * math.pi * (D ** 4 - d ** 4) / (32 * D)) / LIM[mat]["bend"]


def shear(V, b, h, mat, n=1):
    return 1.5 * V / (n * b * h) / LIM[mat]["shear"]


def crush(F, D, t, mat, n=1):
    """Apoyo de un tubo o tornillo de diámetro D en n tableros de grueso t."""
    return F / (n * D * t) / LIM[mat]["crush"]


def tear(F, e, t, mat, n=1):
    """Que un agujero no se abra hasta el borde: e = madera que queda entre el agujero y el borde."""
    return F / (2 * n * max(e, 1e-6) * t) / LIM[mat]["shear"]


def glued(F, area, wood="wood"):
    return F / max(area, 1e-6) / GLUE[wood]


def euler(P, I, L, mat, K=1.0, safe=1.5):
    """Pandeo de una pata o varilla de largo L (K = 1 articulada, 0,5 empotrada en las dos puntas)."""
    return safe * P * (K * L) ** 2 / (math.pi ** 2 * LIM[mat]["E"] * I)


def I_rect(b, h):
    return b * h ** 3 / 12


def I_round(D, d=0.0):
    return math.pi * (D ** 4 - d ** 4) / 64


# ------------------------------------------------------------------------------------------------------------ la bayoneta: un tubo a escuadra con el cuerpo
def tube_pick(M, room):
    """El tubo de carbono más pequeño que aguanta M y cabe en `room` mm de alto (con 1,5 mm de madera por arriba y por abajo): (fuera, dentro) o None."""
    return next((q for q in TUBES if round_bend(M, *q) <= 1 and q[0] + 3.0 <= room), None)


def tube_joint(M, tube, arm, h, skew=0.0, t=3.0, n=2):
    """Unión de un ala con un tubo metido `arm` mm entre sus dos grupos de costillas de contrachapado. h = alto de esas costillas junto al larguero;
    skew = grados del larguero respecto del tubo: con flecha se separan, y la costilla lleva la fuerza de uno a otro trabajando a flexión.
    → {F, e, mat, n, crush, rib, use}: la madera más ligera que vale (chopo, abedul; n costillas pegadas por grupo) o la mejor, con use > 1."""
    F, e = M / max(arm, 1.0), arm * math.tan(math.radians(abs(skew))) / 2 + (tube[0] / 2 + t if skew else 0.0)
    best = None
    for k in range(1, n + 1):
        for mat in ("ply", "birch"):
            c, r = crush(F, tube[0], t, mat, k), rect_bend(F * e, t, max(h - 0.0, 1.0), mat, k)
            q = {"F": F, "e": e, "mat": mat, "n": k, "crush": c, "rib": r, "use": max(c, r)}
            if q["use"] <= 1:
                return q
            best = q if best is None or q["use"] < best["use"] else best
    return best


# ------------------------------------------------------------------------------------------------------------ quiebro de diedro: dos escuadras de contrachapado
def brace(M, h, arm, layers=2, t=3.0):
    """Escuadras del quiebro (una por cada cara del alma, `layers` en total), de alto h, que se meten `arm` mm en cada tramo.
    → {mat, use, glue}: la madera más ligera que vale. La cola: el par M lo dan dos fuerzas M/arm·1,5 en las caras pegadas."""
    out = None
    for mat in ("ply", "birch"):
        out = {"mat": mat, "use": rect_bend(M, t, h, mat, layers), "glue": glued(1.5 * M / arm, layers * h * arm / 2)}
        if max(out["use"], out["glue"]) <= 1:
            break
    return out


# ------------------------------------------------------------------------------------------------------------ chapa de cola y varillas de mando
def tail_sheet(S, t, load, mat="balsa", spar=None):
    """Superficie de chapa plana (estabilizador, deriva, canard) con `load` N en toda ella. spar = (fuera, dentro) de una varilla de carbono embutida, que
    lleva sola el momento. Flexión en su raíz: media carga al 45 % de la semienvergadura; una deriva, toda la carga al 45 % de su alto."""
    M = (load if S.vert else load / 2) * 0.45 * S.L
    return round_bend(M, *spar, mat="carbon") if spar else rect_bend(M, S.cr, t, mat)


def tail_load(W, n, k=0.25):
    """Carga de cola a rotura: un cuarto de la del ala. (Una maniobra fuerte; sin ensayar.)"""
    return lift(W, n, k)


def pushrod(L, F=15.0, d=2.0, mat="steel"):
    """Varilla de mando de largo L entre guías, empujando F N (un servo de 9 g da unos 12–15 N en un brazo de 12 mm)."""
    return euler(F, I_round(d), L, mat)


def guides(L, F=15.0, d=2.0, mat="steel"):
    """Cuántos tramos iguales hacen falta para que la varilla no pandee."""
    n = 1
    while pushrod(L / n, F, d, mat) > 1 and n < 12:
        n += 1
    return n
