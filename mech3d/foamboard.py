"""Planos para FOAMBOARD del «Taller de aviones RC» (anexo 5): el mismo diseño (ala, cola, fuselaje o ala volante), hecho de planchas.

Usa las MISMAS fórmulas de planta y perfil que la geometría 3D (mech3d/aircraft.py: Surf, Fus, perfiles remuestreados;
mech3d/aircraft_fw.py: quiebro, elevones, CG, hueco de la hélice) para que las medidas coincidan con el diseño. Sin build123d: sólo numpy.

Salidas:
- plans(raw)  → JSON de planchas para POST /api/plane/foam (piezas con trazos cut/score/bevel/ref/text, acomodadas en planchas).
- pdf(raw)    → PDF VECTORIAL escrito a mano (operadores m/l/S en puntos = mm·72/25.4), escala 1:1, mosaico A4/Carta con solape,
                portada con mapa de hojas, lista de piezas, materiales y pasos, y en cada hoja el cuadrado de control de 100 mm.
- svg_zip(raw) / dxf_zip(raw) → ZIP con un SVG (tamaño real, mm) o un DXF (ezdxf; capas CUT, SCORE, BEVEL, REF, TEXT) por plancha + LEEME.txt.

Coordenadas de los planos: mm, origen abajo-izquierda de cada plancha. Las piezas que se pliegan se dibujan vistas por la cara de DENTRO
(la que se marca). Métodos (investigados, fuentes en SOURCES y en el LEEME):
- ala «ft_fold» (estilo Flite Test): una lámina por tramo = intradós + pliegue C del borde de ataque (tira de 2 grosores sin espuma, deja el
  papel) + extradós; larguero de espuma en U; el extradós acaba en la bisagra de los alerones o en el borde de fuga y se apoya en el intradós.
  La lámina mide (en la sección perpendicular al borde de ataque) 2·grosor + arco del intradós + arco del extradós compensado
  (extradós = max(perfil, intradós + 2·grosor): dos capas nunca caben en menos de 2 grosores).
- ala «kfm2» (Kline-Fogleman): placa inferior + capa superior desde el borde de ataque hasta el 50 % de la cuerda. «flat»: placa sola.
- fuselaje «box»: 2 laterales con el perfil lateral, piso y techo con la planta, cortafuegos y cuadernas con lengüetas. «pod»: power pod
  (caja corta con el cortafuegos) + viga de cola (caja de espuma o tubo de carbono).
"""
import copy, datetime, hashlib, io, json, math, re, threading, zipfile, zlib
from collections import OrderedDict

import numpy as np

from mech3d import aircraft as ac
from mech3d import aircraft_fw as fw
from mech3d.i18n import T as _t                                # idioma de los archivos (en español no cambia nada)

# ----------------------------------------------------------------------------------------------------------- constantes
SHEET_DEFAULT = [508.0, 762.0]          # 20" × 30" (Dollar Tree / Flite Test)
MARGIN = 5.0                            # del borde de la plancha
GAP = 5.0                               # entre piezas
PAGES = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4),
         "Oficio": (216.0, 330.0), "Legal": (215.9, 355.6), "Pliego": (700.0, 1000.0),
         "Full": None}


def page_name(value):
    key = str(value).strip().lower()
    if key in ("carta", "us"):
        return "Letter"
    return next((p for p in PAGES if p.lower() == key), "A4")
PT = 72.0 / 25.4                        # mm → puntos PDF
GLUE_G_PER_M = 1.5                      # cola caliente: ~1,5 g por metro de cordón fino [práctica, estimado]
# Tipos de línea (convención de los planos de Flite Test y de Fold'n'Fly, ver SOURCES):
#  cut    = cortar del todo                       · score  = corte hasta el papel de la otra cara (pliegue / bisagra de papel)
#  bfold  = las DOS líneas de una tira (pliegue B o C, ranura): cortes hasta el papel separados 1 o 2 grosores; se quita la espuma de en medio
#  bevel  = bisel de 45° (con flecha: por qué cara) · remove = zona RAYADA que se quita: espuma de la tira (what="foam") o el papel (what="paper")
#  ref    = referencia (dónde va otra pieza, CG…)   · text   = textos; role="num" = nº de pieza en un círculo (el mismo de la lista y los pasos)
LINE_TYPES = ("cut", "score", "bfold", "bevel", "remove", "ref", "text")
LINE_NAMES = {"cut": "Cortar del todo", "score": "Marcar: corte hasta el papel de la otra cara = pliegue / bisagra",
              "bfold": "Tira (pliegue B / C, ranura): 2 cortes hasta el papel; quita la espuma de en medio",
              "bevel": "Bisel 45° (bisagra o pliegue en V); la flecha marca la cara",
              "remove": "Zona rayada: quitar la espuma (tira) o el papel de esa cara",
              "ref": "Referencia: dónde va otra pieza (pásala con lápiz)", "text": "Texto / etiqueta"}
LINE_SHORT = {"cut": "Cortar del todo", "score": "Corte hasta el papel (pliegue)", "bfold": "Tira: 2 cortes, quita la espuma",
              "bevel": "Bisel 45° (flecha = cara)", "remove": "Rayado: quitar", "ref": "Referencia (lápiz)"}
# colores comunes (PDF / SVG / DXF / página)
COLORS = {"cut": (0, 0, 0), "score": (0.0, 0.35, 1.0), "bfold": (0.55, 0.1, 0.75), "bevel": (0.85, 0.0, 0.0),
          "remove": (0.62, 0.38, 0.82), "ref": (0.55, 0.55, 0.55), "text": (0.1, 0.1, 0.1)}
WIDTH_MM = {"cut": 0.3, "score": 0.3, "bfold": 0.3, "bevel": 0.3, "remove": 0.12, "ref": 0.15}
DASH_MM = {"score": [3.0, 2.0], "bfold": [1.2, 0.9], "bevel": [4.0, 1.5, 0.8, 1.5]}
HATCH_MM = 2.2                          # separación del rayado de las zonas «remove»
DXF_COLORS = {"CUT": 7, "SCORE": 5, "BFOLD": 6, "BEVEL": 1, "REMOVE": 200, "REF": 8, "TEXT": 3}
DXF_LTYPES = {"CUT": "Continuous", "SCORE": "DASHED", "BFOLD": "DOT", "BEVEL": "DASHDOT", "REMOVE": "Continuous", "REF": "Continuous",
              "TEXT": "Continuous"}

# Materiales: g/dm² = papel de las dos caras + espuma (g/dm² por mm de grosor). Medidas publicadas (ver SOURCES):
#  Adams / Dollar Tree 20×30″ 3/16″: 115 g → 2,97 g/dm² · Elmer's 20×28″: 224 g → 6,2 g/dm² · Flipside 20×30″: 249 g → 6,4 g/dm²
#  Depron 3 / 6 mm: 40 / 33 kg/m³ → 1,2 / 2,0 g/dm².  «Genérico» (cartón pluma de papelería, papel estucado) ≈ 4 g/dm² a 5 mm.
MATERIALS = OrderedDict([
    ("generic", {"name": "Cartón pluma / foamboard de papelería", "paper": 2.8, "foam": 0.24, "has_paper": True,
                 "note": "≈ 4 g/dm² a 5 mm (pésala: varía mucho entre marcas)"}),
    ("dollar_tree", {"name": "Foamboard ligero (Dollar Tree / Adams Readi-Board)", "paper": 2.0, "foam": 0.19, "has_paper": True,
                     "note": "115 g por plancha de 20×30″ (Flite Test)"}),
    ("rigid", {"name": "Foamboard rígido (Elmer's, Flipside)", "paper": 5.0, "foam": 0.25, "has_paper": True,
               "note": "≈ 6,2 g/dm²: el doble de pesado y 2–3 veces más fuerte"}),
    ("depron", {"name": "Depron / XPS sin papel", "paper": 0.0, "foam": 0.37, "has_paper": False,
                "note": "33–40 kg/m³ (ficha técnica)"}),
])
TAPE_G_PER_M = 2.4                      # cinta de embalar de 48 mm (~50 g/m²)
STICK_M = 2.5                           # metros de cordón fino por barra de cola de 7 mm × 100 mm (≈ 3,8 g)

SOURCES = [
    ("Flite Test — leyenda de sus planos: pliegue A (encima), B (al lado), C (tapa); marcado al 50 %; biseles de 45°; quitar papel; "
     "referencia; CG (planos del FT A-10, 2019)", "https://images.amain.com/images/resources/FLT-1063/Build%20Plans/1-%20FT%20A-10%20AIO%20Plans.pdf"),
    ("Fold'n'Fly — técnicas con foamboard: marcar y doblar, bisel de 45° a cada lado para 90°, dos cortes paralelos separados un grosor "
     "y quitar la tira dejando el papel", "https://www.foldnfly.com/lounge/foam-core-tools-techniques.php"),
    ("Flite Test — trucos con foamboard: para curvar una plancha quita el papel de una cara; usar la mesa como referencia; cola caliente "
     "extendida con un trozo de espuma", "https://flitetest.com/articles/how-to-build-anything-with-foam-board"),
    ("C. Olson (MAdesigner) — ala plegada estilo Flite Test: larguero en U de ~20 % de la cuerda, alto = espesor − 2 grosores; "
     "sobrante del intradós para los alerones", "https://madesigner.flightgear.org/2021/03/12/folded-wing-design.html"),
    ("Flite Test — FT Bravo: pliegue A en los laterales del power pod, cortafuegos pegado, reforzar con cinta de embalar",
     "https://flitetest.com/articles/ft-bravo-build"),
    ("Flite Test — power pod intercambiable (las medidas de la caja son «bastante críticas»: imprime la plantilla a escala)",
     "https://www.flitetest.com/articles/ft-swappable-power-pod-kit"),
    ("Perfil Kline–Fogleman: escalón en el extradós; KFm-2 = un escalón a ~50 % de la cuerda",
     "https://en.wikipedia.org/wiki/Kline%E2%80%93Fogleman_airfoil"),
    ("Flite Test — alas KFm, explicación básica (capas de espuma que forman el escalón)", "https://www.flitetest.com/articles/kfm-wings-a-basic-explana"),
    ("Flite Test — KFm-4 (dos escalones: más rígida)", "https://flitetest.com/articles/kfm-4-airfoil-for-speed-and-stability"),
    ("Flite Test — comparativa ROSS: una plancha Dollar Tree de 20×30\" pesa 114 g (ROSS 134 g) → ≈ 2,9–3,5 g/dm²",
     "https://www.flitetest.com/articles/ross-foam"),
    ("Ficha técnica Depron (3 y 6 mm): densidad 40 / 33 kg/m³", "https://efobasen.efo.no/mime_root/279/DEPRON%20-%2009-2020.pdf"),
    ("Flite Test — comparativa de foamboard: Adams (Dollar Tree) 115 g, Elmer's 224 g (20×28″), Flipside 249 g por plancha de 20×30″; "
     "el papel de Adams se quita fácil", "https://flitetest.com/articles/comparing-foam-board"),
    ("Flite Test — FT Bravo: pegar el larguero alineado con sus muescas, marcar la bisagra y abrirla con bisel de 45° arriba y abajo; "
     "no dejar cola en la línea de la bisagra", "https://flitetest.com/articles/ft-bravo-build"),
    ("Instructables — perfil de foamboard: marcar el borde de ataque por una sola cara y quitar el papel de dentro para curvar el extradós",
     "https://www.instructables.com/How-to-Make-a-Foam-Board-RC-Airfoil/"),
    ("Flite Test — perfiles KFm (KFm-1 a KFm-4: capas escalonadas, la de arriba hasta el 50–75 % de la cuerda)",
     "https://flitetest.com/articles/how-to-make-kfm-airfoils"),
]

_cache = OrderedDict()
_cache_lock = threading.Lock()


# ----------------------------------------------------------------------------------------------------------- diseño
def foam_params(raw):
    """Campos «build» y «foam» del diseño (normalize_design no los conserva): validados con sus valores por defecto."""
    raw = raw if isinstance(raw, dict) else {}
    B = raw.get("build") if isinstance(raw.get("build"), dict) else {}
    F = raw.get("foam") if isinstance(raw.get("foam"), dict) else {}
    W = raw.get("wing") if isinstance(raw.get("wing"), dict) else {}
    isfw = raw.get("type") == "flying_wing" or W.get("shape") == "delta"          # cuerdas largas: KFm es lo razonable
    t = ac._f(F.get("thickness", 5), 5, 2, 12)
    sh = F.get("sheet")
    if isinstance(sh, (list, tuple)) and len(sh) == 2:
        sheet = [ac._f(sh[0], 508, 150, 3000), ac._f(sh[1], 762, 150, 3000)]
    else:
        sheet = list(SHEET_DEFAULT)
    pg = str(F.get("page", "A4")).strip().lower()
    res = {"method": B.get("method") if B.get("method") in ("print3d", "foamboard") else "print3d",
            "thickness": round(t, 2), "sheet": sheet, "paper": ac._b(F.get("paper"), t < 5.5),
            "wing_method": F.get("wing_method") if F.get("wing_method") in ("ft_fold", "kfm2", "flat") else ("kfm2" if isfw else "ft_fold"),
            "fuselage_method": F.get("fuselage_method") if F.get("fuselage_method") in ("box", "pod") else "box",
            "spar": F.get("spar") if F.get("spar") in ("foam_box", "carbon", "skewer") else "foam_box",
            "page": page_name(pg),
            "overlap": round(ac._f(F.get("overlap", 10), 10, 0, 40), 1)}
    out = res
    paper = out["paper"]
    mat = F.get("material")
    if mat in MATERIALS:                            # el material manda sobre la casilla del papel
        paper = MATERIALS[mat]["has_paper"]
    elif mat != "custom":
        mat = "generic" if paper else "depron"
    out["paper"] = bool(paper)
    out["material"] = mat
    dens = F.get("density")
    out["density"] = round(ac._f(dens, 0, 0.5, 20), 3) if dens not in (None, "", 0) else None
    if mat == "custom" and not out["density"]:
        out["material"] = "generic" if paper else "depron"
    # «peel»: quitar el papel de dentro del extradós del ala plegada para curvarlo (en vez de las marcas cada ~22°); sólo con papel
    out["curve"] = F.get("curve") if (F.get("curve") in ("scores", "peel") and paper) else "scores"
    if F.get("wing_methods") or F.get("wing_method") not in (None, "ft_fold", "kfm2", "flat"):       # técnicas nuevas de ala
        from mech3d import foam_wing
        out = foam_wing.params(F, out)
    return out


def areal_density(foam):
    """g/dm² de la plancha (ver MATERIALS): papel de las dos caras + espuma·grosor, o la densidad que dé el usuario (material «custom»
    o «density» > 0: lo mejor es pesar una plancha y dividir por su área)."""
    if foam.get("density"):
        return float(foam["density"])
    m = MATERIALS.get(foam.get("material")) or MATERIALS["generic" if foam["paper"] else "depron"]
    return m["paper"] + m["foam"] * foam["thickness"]


def material_name(foam):
    m = MATERIALS.get(foam.get("material"))
    if foam.get("density") or not m:
        return f"material propio ({foam.get('density') or areal_density(foam):g} g/dm²)"
    return m["name"]


def _sheet_name(foam):
    w, h = foam["sheet"]
    kind = "foamboard con papel" if foam["paper"] else "espuma sin papel (Depron/XPS)"
    return f"{w / 10:.0f}×{h / 10:.0f} cm, {foam['thickness']:g} mm, {kind}"


# ----------------------------------------------------------------------------------------------------------- utilidades 2D
def _area(P):
    P = np.asarray(P, float)
    if len(P) < 3:
        return 0.0
    x, y = P[:, 0], P[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _circle(cx, cy, r, n=28):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.c_[cx + r * np.cos(a), cy + r * np.sin(a)]


def _rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _pip_many(Q, P):
    """Puntos Q (n,2) dentro del polígono P (m,2) (par-impar, vectorizado)."""
    Q, P = np.asarray(Q, float), np.asarray(P, float)
    A, B = P, np.roll(P, -1, 0)
    x, y = Q[:, None, 0], Q[:, None, 1]
    cond = (A[None, :, 1] > y) != (B[None, :, 1] > y)
    dy = B[None, :, 1] - A[None, :, 1]
    dy = np.where(np.abs(dy) < 1e-12, 1e-12, dy)
    xi = A[None, :, 0] + (y - A[None, :, 1]) * (B[None, :, 0] - A[None, :, 0]) / dy
    return ((cond & (x < xi)).sum(1) % 2) == 1


def _inside_tol(Q, P, tol=0.3):
    Q = np.asarray(Q, float)
    if not len(Q):
        return np.zeros(0, bool)
    P = np.asarray(P, float)
    return _pip_many(Q, P) | (ac._seg_dist(Q, P, np.roll(P, -1, 0)) <= tol)


def _hit(a, b, P):
    """Primer cruce (parámetro 0..1) del segmento a→b con el contorno P, o None."""
    A, B = P, np.roll(P, -1, 0)
    d, e = b - a, B - A
    den = d[0] * e[:, 1] - d[1] * e[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = ((A[:, 0] - a[0]) * e[:, 1] - (A[:, 1] - a[1]) * e[:, 0]) / den
        u = ((A[:, 0] - a[0]) * d[1] - (A[:, 1] - a[1]) * d[0]) / den
    ok = (np.abs(den) > 1e-12) & (t >= -1e-9) & (t <= 1 + 1e-9) & (u >= -1e-9) & (u <= 1 + 1e-9)
    return float(t[ok].min()) if ok.any() else None


def _clip_open(pts, P):
    """Trozos de la polilínea abierta que quedan dentro del contorno P (los extremos que se salen se cortan en el borde)."""
    Q = np.asarray(pts, float)
    P = np.asarray(P, float)
    ins = _inside_tol(Q, P)
    if ins.all():
        return [pts]
    runs, cur = [], []
    for i in range(len(Q)):
        if ins[i]:
            if not cur and i > 0:
                t = _hit(Q[i], Q[i - 1], P)
                if t is not None:
                    cur.append(list(Q[i] + (Q[i - 1] - Q[i]) * t))
            cur.append(list(Q[i]))
        else:
            if cur:
                t = _hit(Q[i - 1], Q[i], P)
                if t is not None:
                    cur.append(list(Q[i - 1] + (Q[i] - Q[i - 1]) * t))
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) >= 2 and np.hypot(*(np.asarray(r[-1]) - np.asarray(r[0]))) > 0.5]


def _pip(pt, P):
    """Punto dentro de polígono (par-impar)."""
    x, y = pt
    P = np.asarray(P, float)
    inside = False
    n = len(P)
    j = n - 1
    for i in range(n):
        xi, yi = P[i]
        xj, yj = P[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _clean(pts, tol=0.02):
    out = []
    for p in pts:
        p = [round(float(p[0]), 3), round(float(p[1]), 3)]
        if not out or abs(p[0] - out[-1][0]) > tol or abs(p[1] - out[-1][1]) > tol:
            out.append(p)
    return out


def _fmt(v):
    return f"{v:.0f}" if abs(v - round(v)) < 0.05 else f"{v:.1f}"


class Part:
    """Pieza de espuma (o plantilla). Trazos en coordenadas locales (mm). El primer trazo «cut» cerrado es el contorno."""

    def __init__(self, pid, name, group, qty=1, mirror=False, name_mirror=None, grain=False, where="", how="", foam=True):
        self.id, self.name, self.group, self.qty, self.mirror = pid, name, group, int(qty), bool(mirror)
        self.name_mirror = name_mirror or name
        self.grain = grain                  # True: los pliegues van a lo largo del eje x local → paralelos al lado largo de la plancha
        self.where, self.how, self.foam = where, how, foam
        self.paths = []
        self.glue_mm = 0.0
        self.dims_note = ""
        self.num = None                     # nº de pieza (orden de armado): se pone en _plans

    def add(self, typ, pts, closed=False, **kw):
        pts = _clean(pts)
        if typ != "text" and len(pts) < 2:
            return None
        p = {"type": typ, "pts": pts, "closed": bool(closed)}
        p.update(kw)
        self.paths.append(p)
        return p

    def text(self, x, y, s, size=5.0, angle=0.0, role=None):
        p = {"type": "text", "pts": [[round(float(x), 3), round(float(y), 3)]], "closed": False, "text": s, "size": round(float(size), 2),
             "angle": round(float(angle), 2)}
        if role:
            p["role"] = role
        self.paths.append(p)
        return p

    def outline(self):
        for p in self.paths:
            if p["type"] == "cut" and p["closed"]:
                return p["pts"]
        return None

    def bbox(self):
        pts = [q for p in self.paths if p["type"] != "text" for q in p["pts"]]
        if not pts:
            pts = [q for p in self.paths for q in p["pts"]]
        A = np.asarray(pts, float)
        return A.min(0), A.max(0)

    def area(self):
        o = self.outline()
        if o is None:
            return 0.0
        a = abs(_area(o))
        for p in self.paths:
            if p["type"] == "cut" and p["closed"] and p["pts"] is not o and p.get("hole"):
                a -= abs(_area(p["pts"]))
        return max(a, 0.0)

    def clip(self):
        """Las líneas interiores abiertas (marcas, biseles, referencias) no se salen del contorno de la pieza."""
        o = self.outline()
        if o is None:
            return self
        out = []
        for p in self.paths:
            if p["type"] == "text" or p["closed"] or p["pts"] is o:
                out.append(p)
                continue
            for r in _clip_open(p["pts"], o):
                out.append(dict(p, pts=_clean(r)))
        self.paths = out
        return self

    def normalize(self):
        """Desplaza la pieza para que su caja empiece en (0, 0)."""
        lo, _ = self.bbox()
        for p in self.paths:
            p["pts"] = [[round(x - lo[0], 3), round(y - lo[1], 3)] for x, y in p["pts"]]
            if "lc" in p:
                p["lc"] = [round(p["lc"][0] - lo[0], 3), round(p["lc"][1] - lo[1], 3)]
        return self

    def _ink(self, step=2.0, skip_roles=("name", "qty", "num")):
        """Puntos de todos los trazos y textos de la pieza (salvo su etiqueta): lo que la etiqueta no debe tapar."""
        pts = []
        for q in self.paths:
            P = np.asarray(q["pts"], float)
            if q["type"] == "text":
                if q.get("role") in skip_roles:
                    continue
                sz = q.get("size", 4)
                w = _tw(q["text"], sz)
                a = math.radians(q.get("angle", 0))
                u = np.linspace(-w / 2, w / 2, max(2, int(w / step) + 1))
                for dv in (-0.35 * sz, 0.0, 0.35 * sz):
                    pts.append(np.c_[P[0, 0] + u * math.cos(a) - dv * math.sin(a), P[0, 1] + u * math.sin(a) + dv * math.cos(a)])
                continue
            if q["closed"]:
                P = np.vstack([P, P[:1]])
            for A, B in zip(P[:-1], P[1:]):
                n = max(1, int(np.hypot(*(B - A)) / step))
                pts.append(A + (B - A) * np.linspace(0, 1, n + 1)[:, None])
        return np.vstack(pts) if pts else np.zeros((0, 2))

    def label(self, extra=None, at=None, size=None):
        """Apunta dónde se prefiere la etiqueta; se coloca al final (place_label), cuando la pieza ya tiene todos sus trazos y su nº."""
        self._lab = (extra, at, size)

    def place_label(self):
        """Etiqueta de la pieza: nº en un círculo (si ya tiene número) + nombre + cantidad. Se busca un hueco DENTRO de la pieza que no
        pise ninguna línea ni otro texto (horizontal o, en piezas altas, en vertical), lo más cerca posible de `at`; si no hay, letra
        más pequeña; en último caso, en `at` como antes."""
        extra, at, size = getattr(self, "_lab", (None, None, None))
        self.paths = [q for q in self.paths if not (q["type"] == "text" and q.get("role") in ("name", "qty", "num"))]
        lo, hi = self.bbox()
        w, h = hi - lo
        o = self.outline()
        pref = np.asarray(at if at is not None else (lo + hi) / 2, float)
        if at is None and o is not None and not _pip(pref, o):
            pref = np.asarray(o, float).mean(0)
        nm = max(len(self.name), len(self.name_mirror))
        sz0 = size or max(2.5, min(8.0, 0.16 * min(w, h), max(w, h) / (0.58 * nm + 1)))
        q = f"×{self.qty}" + (" (una en espejo)" if self.mirror and self.qty > 1 else "")
        if extra:
            q += " · " + extra
        num = getattr(self, "num", None)
        ink = self._ink()
        holes = [np.asarray(p_["pts"], float) for p_ in self.paths if p_["type"] == "cut" and p_["closed"] and p_.get("hole")]
        O = np.asarray(o, float) if o is not None else None
        angles = (90.0, 0.0) if h > 1.3 * w else (0.0, 90.0)
        compact = [False]                    # sin sitio para el nombre: sólo el nº y la cantidad (el nombre está en la lista)

        def block(sz):
            qs = max(2.2, 0.62 * sz)
            if compact[0] == "num":
                return qs, 1.45 * sz, 0.0, 0.0, 1.45 * sz, 1.45 * sz
            if compact[0]:
                tw_ = _tw(q, qs)
                d = 1.45 * sz
                return qs, d, 0.3 * sz, tw_, d + 0.3 * sz + tw_, d
            tw_ = max(_tw(self.name, sz), _tw(self.name_mirror, sz), _tw(q, qs))
            d = 1.45 * sz if num is not None else 0.0
            g = 0.45 * sz if num is not None else 0.0
            bw = d + g + tw_
            bh = max(d, 1.05 * sz + 1.0 * qs + 0.2 * sz)
            return qs, d, g, tw_, bw, bh

        def emit(c, ang, sz):
            qs, d, g, tw_, bw, bh = block(sz)
            a = math.radians(ang)
            ca, sa = math.cos(a), math.sin(a)
            loc = lambda u, v: (c[0] + u * ca - v * sa, c[1] + u * sa + v * ca)
            xt = -bw / 2 + d + g + tw_ / 2
            lc = [round(float(c[0]), 3), round(float(c[1]), 3)]
            if num is not None:
                self.text(*loc(-bw / 2 + d / 2, 0.0), str(num), 0.78 * sz, ang, role="num").update(r=round(d / 2, 2), lc=lc)
            if compact[0] == "num":
                return
            if compact[0]:
                self.text(*loc(xt, 0.0), q, qs, ang, role="qty")["lc"] = lc
                return
            self.text(*loc(xt, 0.5 * qs + 0.1 * sz), self.name, sz, ang, role="name")["lc"] = lc
            self.text(*loc(xt, -0.55 * sz - 0.1 * qs), q, qs, ang, role="qty")["lc"] = lc

        # (aviones v3: en piezas diminutas, sólo el nº; en los demás se conserva el sitio de siempre)
        for mode in ((False, True) + (("num",) if self.__dict__.get("v3") else ()) if num is not None else (False,)):
            compact[0] = mode
            if O is None or w <= 1 or h <= 1:
                break
            sz = sz0 if not mode else min(sz0, 4.0)
            while sz >= (1.4 if mode == "num" else min(2.2, sz0)) - 1e-9:
                qs, d, g, tw_, bw, bh = block(sz)
                m = 0.3 * sz + (0.2 if mode == "num" else 0.6)
                for ang in angles:
                    BW, BH = (bh, bw) if ang else (bw, bh)
                    if BW > w - 1 or BH > h - 1:
                        continue
                    stp = max(0.7 if mode == "num" else 1.5, min(w, h) / 30)
                    gx = np.arange(lo[0] + BW / 2 + 0.5, hi[0] - BW / 2 - 0.5 + 1e-9, stp)
                    gy = np.arange(lo[1] + BH / 2 + 0.5, hi[1] - BH / 2 - 0.5 + 1e-9, stp)
                    if not len(gx) or not len(gy):
                        continue
                    C = np.c_[np.repeat(gx, len(gy)), np.tile(gy, len(gx))]
                    C = C[np.argsort(np.hypot(*(C - pref).T))[:3000]]
                    if len(ink):
                        free = np.ones(len(C), bool)
                        for k0 in range(0, len(C), 400):
                            Cc = C[k0:k0 + 400]
                            dx = np.abs(ink[None, :, 0] - Cc[:, None, 0]) <= BW / 2 + m
                            dy = np.abs(ink[None, :, 1] - Cc[:, None, 1]) <= BH / 2 + m
                            free[k0:k0 + 400] = ~(dx & dy).any(1)
                        C = C[free]
                    # el bloque (con margen) dentro del contorno y fuera de los agujeros (de los más cercanos a `at`, por tandas)
                    fx = np.array([-1, 0, 1, 1, 1, 0, -1, -1, -0.5, 0.5, 0.5, -0.5, 0])
                    fy = np.array([-1, -1, -1, 0, 1, 1, 1, 0, -1, -1, 1, 1, 0])
                    off = np.stack([fx * (BW / 2 + m), fy * (BH / 2 + m)], 1)
                    for k0 in range(0, len(C), 300):
                        Cc = C[k0:k0 + 300]
                        Q = (Cc[:, None, :] + off[None]).reshape(-1, 2)
                        ok = _pip_many(Q, O).reshape(len(Cc), -1).all(1)
                        for H_ in holes:
                            ok &= ~_pip_many(Q, H_).reshape(len(Cc), -1).any(1)
                        if ok.any():
                            emit(Cc[int(np.argmax(ok))], ang, sz)
                            return
                sz *= 0.82
        if num is not None and self.__dict__.get("v3") and O is not None:       # ni el nº cabe con holgura: solo, en el punto más hondo de la pieza
            g_ = np.stack(np.meshgrid(np.linspace(lo[0], hi[0], 31)[1:-1], np.linspace(lo[1], hi[1], 31)[1:-1]), -1).reshape(-1, 2)
            for H_ in holes:
                g_ = g_[~_pip_many(g_, H_)]
            g_ = g_[_pip_many(g_, O)]
            if len(g_):
                k_ = np.min([ac._seg_dist(g_, c_, np.roll(c_, -1, 0)) for c_ in [O] + holes], axis=0)
                compact[0] = "num"
                emit(g_[int(np.argmax(k_))], 0.0, min(1.4, max(1.0, 1.2 * float(k_.max()))))
                return
        compact[0] = False
        emit(pref, 0.0 if w >= h or sz0 * nm * 0.58 < w else 90.0, sz0)


# ----------------------------------------------------------------------------------------------------------- contexto del ala
class WingCtx:
    """Ala del diseño con las fórmulas de la geometría 3D: ac.Surf (clásico) o aircraft_fw.FWSurf (ala volante con quiebro)."""
    tech = None                                  # técnica nueva (mech3d/foam_wing.py); None = las alas de siempre

    def __init__(self, d, foam):
        self.d, self.foam = d, foam
        w = d["wing"]
        self.w = w
        self.isfw = fw.is_fw(d)
        afr = ac.get_airfoil(w["airfoil"])
        tid = w["tip_airfoil"] or w["airfoil"]
        aft = ac.get_airfoil(tid)
        self.S = fw.make_surf(d, {w["airfoil"]: afr, tid: aft}) if self.isfw else ac.Surf("wing", w, afr, aft)
        self.L = self.S.L
        self.cosd = math.cos(math.radians(w["dihedral"]))
        self.t = foam["thickness"]
        self.cwarns = []                         # avisos de los mandos (lista wing.controls): los recoge _plans
        self.ctrls, self.spoilers = self._controls(d, w)
        self.ctrl = {"on": bool(self.ctrls), "name": self.ctrls[0]["name"] if self.ctrls else ("Elevón" if self.isfw else "Alerón")}
        self._servo_cache = {}
        sp = w.get("spars") or []
        self.spar_pos = sp[0]["pos"] if sp else (0.27 if self.isfw else 0.28)
        self.spar_d = sp[0]["d"] if sp else 6.0
        self.notch = None                        # hueco de la hélice (ala volante con motor empujador): X ≥ X_n para |y| ≤ y_n
        if self.isfw and d["motor"]["mount"] == "pusher":
            self.notch = (w["x"] + d["motor"]["x_frac"] * w["root_chord"], d["motor"]["prop_d"] / 2 + 8)
        if self.isfw:
            self.cg_x = fw.cg_x(w, d["tailless"]["static_margin"])
        else:
            self.cg_x = ac.flight_stats(d)["cg_x"]

    def tt(self, y):
        return min(max(y / self.L, 0.0), 1.0)

    def yp(self, y):
        """Envergadura en el plano del panel (con diedro)."""
        return y / self.cosd

    def spar_x(self, y, y0, y1):
        """Eje del larguero (mm desde el borde de ataque) en la estación y del tramo [y0, y1]."""
        return self.spar_pos * self.chord(y)

    def chord(self, y):
        return self.S.chord(self.tt(y))

    def xle(self, y):
        return self.S.xle(self.tt(y))

    CTRL_NAMES = {"aileron": "Alerón", "flap": "Flap", "flaperon": "Flaperón", "elevon": "Elevón", "spoiler": "Spoiler"}
    SERVO_MM = {"9g": (23.0, 12.5), "5g": (18.5, 8.5), "mg90": (32.0, 12.5)}    # largo (envergadura, con orejas) × ancho (cuerda) + holgura aparte

    def _controls(self, d, w):
        """Mandos traseros [{type, name, sa, sb (mm desde el centro), hinge, chord_mm, servo}] y spoilers: de la lista `wing.controls`
        (anexo 3; mismo reparto, recortes y avisos que la geometría 3D: aircraft_ctx.wing_controls) o de los alerones / elevones de siempre."""
        L = self.L
        if isinstance(w.get("controls"), list):
            from mech3d import aircraft_ctx as cx
            warns = []
            try:
                F = ac.Fus(d["fuselage"], w) if (not self.isfw and d["fuselage"]["on"]) else None
                lst = cx.wing_controls(d, self.S, F, warns)
            except Exception:                    # (por si cambia la firma: el reparto simple, sin recortes)
                lst = [{"sa": c["start"] * L, "sb": c["end"] * L, "hinge": c["hinge"], "type": c["type"], "servo": c.get("servo")}
                       for c in w["controls"]]
            self.cwarns += [m for m in warns if "fuselaje" in m or "solap" in m or "corto" in m or "ala volante" in m or "elevones" in m]
            tr, sp = [], []
            for c in lst:
                e = {"type": c["type"], "name": self.CTRL_NAMES.get(c["type"], "Mando"), "sa": float(c["sa"]), "sb": float(min(c["sb"], L)),
                     "hinge": float(c["hinge"]), "chord_mm": None, "servo": c.get("servo") or {"on": False}}
                if e["sb"] - e["sa"] >= 5:
                    (sp if c["type"] == "spoiler" else tr).append(e)
            return sorted(tr, key=lambda c: c["sa"]), sorted(sp, key=lambda c: c["sa"])
        e = w["elevons"] if self.isfw else w["ailerons"]
        if not e["on"]:
            return [], []
        typ = "elevon" if self.isfw else "aileron"
        return [{"type": typ, "name": self.CTRL_NAMES[typ], "sa": e["start"] * L, "sb": e["end"] * L, "hinge": e["hinge"],
                 "chord_mm": e.get("chord_mm") if self.isfw else None, "servo": e.get("servo") or {"on": False}}], []

    @staticmethod
    def _hinge_c(c, chord):
        if c["chord_mm"]:
            return max(0.4, 1 - c["chord_mm"] / chord)
        return c["hinge"]

    def hinge_at(self, c, y):
        """Bisagra (fracción de cuerda) del mando c en la estación y."""
        return self._hinge_c(c, self.chord(y))

    def hinge(self, y):
        """Bisagra más adelantada de los mandos traseros (fracción de cuerda): ahí acaba el extradós del ala plegada."""
        if not self.ctrls:
            return 1.0
        ch = self.chord(y)
        return min(self._hinge_c(c, ch) for c in self.ctrls)

    def servo_slot(self, c, tramo, method):
        """Hueco del servo del mando c (en el intradós, detrás del larguero y delante de la bisagra; en el ala plegada, además, dentro del
        ala cerrada). → None si el mando no lleva servo o su hueco no va en este tramo; si no cabe, avisa (una vez) y devuelve None."""
        sv = c.get("servo") or {}
        if not sv.get("on"):
            return None
        if sv.get("pose") == "flat":
            return self._servo_flat(c, tramo, method)
        Ls, Ws = self.SERVO_MM.get(sv.get("size"), self.SERVO_MM["9g"])
        Ls, Ws = Ls + 0.6, Ws + 0.6
        key = id(c)
        if key not in self._servo_cache:
            h = Ls / 2 + 3
            lo, hi = c["sa"] + h, min(c["sb"], self.L) - h
            yc = min(max(c["sa"] + sv.get("at", 0.5) * (c["sb"] - c["sa"]), lo), hi) if hi >= lo else 0.5 * (c["sa"] + c["sb"])
            ch = self.chord(yc)
            xb = self._hinge_c(c, ch) * ch - (self.t + 4 if method == "ft_fold" else 4)
            if method == "ft_fold":
                xb = min(xb, self.x_fix(yc) - 2)
            if self.foam["spar"] == "foam_box":
                xf_min = self.spar_pos * ch + min(max(0.15 * ch, 3 * self.t), 45.0) / 2 + 2
            else:
                xf_min = self.spar_pos * ch + (self.spar_d if self.foam["spar"] == "carbon" else 3.0) / 2 + 3
            res = {"yc": yc, "L": Ls, "W": Ws, "xb": xb, "ok": xb - Ws >= xf_min, "size": sv.get("size") or "9g", "warned": False}
            self._servo_cache[key] = res
        s = self._servo_cache[key]
        y0, y1 = tramo
        if sv.get("bay"):
            return self._servo_rect(c, s, tramo, method)
        if not (y0 <= s["yc"] < y1 or (s["yc"] == y1 == self.L)):
            return None
        if not s["ok"]:
            return "nofit"
        h = s["L"] / 2 + 2
        yc = min(max(s["yc"], y0 + h), y1 - h)
        if y1 - y0 < 2 * h:
            return "nofit"
        return {"ya": yc - s["L"] / 2, "yb": yc + s["L"] / 2, "xf": s["xb"] - s["W"], "xb": s["xb"], "size": s["size"], "pose": sv.get("pose")}

    def _servo_flat(self, c, tramo, method):
        """Hueco del servo ACOSTADO (dónde: servo_pose.espuma): lo que devuelve ella más `corte` (contorno [(X desde el centro, y)]) y `asoma` (mm)."""
        from mech3d import foam_servo, radio_links, servo_pose
        T = radio_links.servo_type(c["servo"].get("size"))
        sl = servo_pose.espuma(self, c, tramo, method, T)
        if sl is None or isinstance(sl, str):
            return sl and "nofit"
        return dict(sl, corte=foam_servo.cut(sl["cajas"]), asoma=round(max(T["W"] - self.servo_room(sl, method), 0.0), 1))

    def servo_faces(self, sl, method):
        """(cara de FUERA de abajo, cara de DENTRO de arriba), en mm sobre la cuerda, de lo construido donde va el cuerpo de un servo acostado: su canto de arriba toca lo
        más bajo del techo. En las placas, las dos caras de la placa (el servo la atraviesa y queda a ras por arriba)."""
        if method != "ft_fold":
            return 0.0, self.t
        _, x0, x1, a, b = sl["cajas"][0]
        X, top, low = self.xle(sl["yc"]) + 0.5 * (sl["xf"] + sl["xb"]), 1e9, 1e9
        for y in np.linspace(sl["yc"] + a, sl["yc"] + b, 5):
            s = fold_section(self, y)
            x = X + np.linspace(x0, x1, 9) - self.xle(y)
            top = min(top, float((np.interp(x, s["g"], s["up"]) - (np.interp(x, s["g"], s["tu"]) if self.tech else self.t)).min()))
            low = min(low, float(np.interp(x, s["g"], s["zl"]).min()))
        return low, top

    def servo_room(self, sl, method):
        """Alto (mm) que hay para un servo acostado: lo que pase de ahí asoma por debajo."""
        low, top = self.servo_faces(sl, method)
        return max(top - low, 0.0)

    def servo_span(self, c, tramos):
        """(desde, hasta) mm del centro que ocupa por dentro del ala el servo ACOSTADO del mando c; None si no lleva o va de pie."""
        if not (c.get("servo") or {}).get("on") or c["servo"].get("pose") != "flat":
            return None
        q = next((q for q in (self.servo_slot(c, tr, self.method) for tr in tramos) if q is not None), None)
        return (q["ya"], q["yb"]) if isinstance(q, dict) else None

    def _servo_rect(self, c, s, tramo, method):
        """Hueco de un servo de `radio`: rectángulo de verdad en planta (el servo va a lo largo de la envergadura aunque el ala tenga flecha), con el
        larguero y la bisagra mirados en sus dos extremos. xf, xb = en el centro; xfa, xba, xfb, xbb = en las estaciones ya e yb (mm desde el BA)."""
        y0, y1 = tramo
        if not (y0 <= s["yc"] < y1 or (s["yc"] == y1 == self.L)):
            return None
        h = s["L"] / 2 + 2
        if y1 - y0 < 2 * h:
            return "nofit"
        yc = min(max(s["yc"], y0 + h), y1 - h)
        ya, yb = yc - s["L"] / 2, yc + s["L"] / 2
        Xb, Xf = 1e9, -1e9
        for y in (ya, yc, yb):
            ch, xle = self.chord(y), self.xle(y)
            b = self.hinge_at(c, y) * ch
            b -= self.t + 4 if method == "ft_fold" else 4
            if method == "ft_fold":
                b = min(b, self.x_fix(y) - 2)
            w = min(max(0.15 * ch, 3 * self.t), 45.0) / 2 + 2 if self.foam["spar"] == "foam_box" else (self.spar_d if self.foam["spar"] == "carbon" else 3.0) / 2 + 3
            Xb, Xf = min(Xb, xle + b), max(Xf, xle + self.spar_x(y, y0, y1) + w)
        if Xb - s["W"] < Xf:
            return "nofit"
        Xb -= max(0.0, min(14.0, Xb - s["W"] - Xf))            # algo más adelante si hay sitio, para que la varilla no quede tan corta
        at = lambda y: (Xb - s["W"] - self.xle(y), Xb - self.xle(y))
        return dict(zip(("ya", "yb", "xf", "xb", "xfa", "xba", "xfb", "xbb"), (ya, yb) + at(yc) + at(ya) + at(yb)), size=s["size"], pose=c["servo"].get("pose"))

    def x_be(self, y):
        """Cuerda útil de la placa inferior (mm desde el BA): toda, o hasta el hueco de la hélice."""
        c = self.chord(y)
        if self.notch and y < self.notch[1]:
            return min(c, max(self.notch[0] - self.xle(y), 0.25 * c))
        return c

    def x_top_end(self, y):
        """Final del extradós del ala plegada: un poco delante de la bisagra más adelantada (el borde pegado no tapa el bisel de la
        bisagra; detrás queda la franja de una capa del borde de fuga, de la que salen los mandos), o el borde de fuga."""
        if self.tech:
            from mech3d import foam_wing
            return foam_wing.x_top_end(self, y)
        c = self.chord(y)
        xh = self.hinge(y) * c
        xe = max(xh - (self.t + 2), min(0.5 * c, xh - 2)) if self.ctrls else c
        return min(xe, self.x_be(y))

    def x_fix(self, y):
        """Final por arriba del ala FIJA (lo que hay delante de la bisagra): con las técnicas nuevas la cara de arriba sigue detrás, en el mando."""
        if self.tech and self.method == "ft_fold":
            from mech3d import foam_wing
            return foam_wing.x_fix(self, y)
        return self.x_top_end(y)

    def af(self, y, extra=()):
        """Perfil local (raíz → punta como Surf.af) muestreado fino: g (mm desde el BA, dirección de vuelo), zu, zl (mm).
        extra: cuerdas (mm) que se añaden exactas a la malla (final del extradós, borde de fuga útil)."""
        xs, zu, zl = self.S.af(self.tt(y))
        c = self.chord(y)
        g = ac.cosine_grid(321) * c
        if extra:
            g = np.unique(np.r_[g, [min(max(e, 0.0), c) for e in extra]])
        return g, np.interp(g / c, xs, zu) * c, np.interp(g / c, xs, zl) * c

    def thickness_mm(self, y):
        g, zu, zl = self.af(y)
        return float((zu - zl).max())

    def stations(self, y0, y1, extra=(), step=25.0):
        ys = set(np.linspace(y0, y1, max(2, int(math.ceil((y1 - y0) / step)) + 1)).round(4))
        for v in extra:
            if y0 + 0.02 < v < y1 - 0.02:
                ys.add(round(v, 4))
        return sorted(ys)

    def extra_stations(self):
        ex = []
        for c in self.ctrls + self.spoilers:
            ex += [c["sa"], c["sb"]]
        if self.notch:
            ex += [self.notch[1] - 0.01, self.notch[1] + 0.01]
        return ex


class Frame:
    """Tramo de semiala [y0, y1] en el plano del panel (X, Y' = y / cos diedro): eje a lo largo del borde de ataque."""

    def __init__(self, wc, y0, y1):
        self.wc, self.y0, self.y1 = wc, y0, y1
        P0 = np.array([wc.xle(y0), wc.yp(y0)])
        P1 = np.array([wc.xle(y1), wc.yp(y1)])
        v = P1 - P0
        self.P0, self.e = P0, v / np.linalg.norm(v)
        self.cosL = float(self.e[1])           # coseno de la flecha del borde de ataque del tramo
        self.sinL = float(self.e[0])

    def a(self, y, x):
        """Coordenada a lo largo del borde de ataque del punto de la planta (xle(y) + x, y)."""
        X = self.wc.xle(y) + x
        return float((X - self.P0[0]) * self.e[0] + (self.wc.yp(y) - self.P0[1]) * self.e[1])


# ----------------------------------------------------------------------------------------------------------- sección plegada
def fold_section(wc, y, cosL=1.0):
    """Sección de la lámina plegada (estilo Flite Test) en la estación y.
    Contorno exterior compensado: intradós = perfil; extradós = max(perfil, intradós + 2·grosor) hasta el final del extradós (bisagra o
    borde de fuga); si el extradós acabaría por encima del intradós (alerones), baja en recta tangente al perfil hasta apoyarse en él.
    Las longitudes de arco se miden en la sección PERPENDICULAR al borde de ataque (x·cos flecha): la lámina se pliega alrededor del BA.
    Devuelve g, zl, up (mm), arcos acumulados s_low / s_up, x_be, x_te y la longitud desarrollada total."""
    if wc.tech:
        from mech3d import foam_wing
        return foam_wing.section(wc, y, cosL)
    tf = wc.t
    c = wc.chord(y)
    x_be, x_te = wc.x_be(y), wc.x_top_end(y)
    g, zu, zl_raw = wc.af(y, (x_be, x_te))
    # delante del punto de máximo espesor: engorda el perfil por igual alrededor de la línea media hasta 2·grosor (la cara del pliegue C,
    # de 2 grosores, queda centrada en la línea media); detrás: intradós tal cual (plano) y extradós ≥ intradós + 2·grosor
    m, hh = 0.5 * (zu + zl_raw), 0.5 * (zu - zl_raw)
    im = int(np.argmax(hh))
    zl = zl_raw.copy()
    up = np.maximum(zu, zl_raw + 2 * tf)
    zl[:im + 1] = np.minimum(zl_raw[:im + 1], m[:im + 1] - tf)
    up[:im + 1] = np.maximum(zu[:im + 1], m[:im + 1] + tf)
    z_end = float(np.interp(x_te, g, zl)) + 2 * tf
    # el extradós acaba apoyado en el intradós (bisagra de los mandos, hueco de la hélice): desde detrás del larguero (o del punto de
    # máximo espesor) baja en línea recta hasta ahí (la piel se tiende recta entre el larguero y la línea de pegado)
    x_r = max(float(g[im]), wc.spar_pos * c + min(max(0.15 * c, 3 * tf), 45.0) / 2)
    if x_te < c - 0.5 and x_te > x_r + 5 and float(np.interp(x_te, g, up)) > z_end + 0.3:
        z_r = float(np.interp(x_r, g, up))
        m = (g > x_r) & (g <= x_te + 1e-9)
        ramp = z_r + (z_end - z_r) * (g[m] - x_r) / (x_te - x_r)
        up[m] = np.maximum(zl[m] + 2 * tf, np.minimum(up[m], ramp))
    X = g * cosL
    s_low = np.r_[0.0, np.cumsum(np.hypot(np.diff(X), np.diff(zl)))]
    s_up = np.r_[0.0, np.cumsum(np.hypot(np.diff(X), np.diff(up)))]
    low_len = tf + float(np.interp(x_be, g, s_low))
    up_len = tf + float(np.interp(x_te, g, s_up))
    return {"y": y, "c": c, "g": g, "zl": zl, "zl_raw": zl_raw, "zu": zu, "up": up, "s_low": s_low, "s_up": s_up, "x_be": x_be, "x_te": x_te,
            "low_len": low_len, "up_len": up_len, "total": low_len + up_len, "tf": tf}


def _v_low(sec, x):
    return sec["tf"] + float(np.interp(x, sec["g"], sec["s_low"]))


def _v_up(sec, x):
    return -(sec["tf"] + float(np.interp(x, sec["g"], sec["s_up"])))


def _turn_scores(sec, cosL, which="up", step_deg=22.0):
    """Fracciones de cuerda donde poner marcas (corte hasta el papel) para que la piel tome la curva: una cada ~22° de giro acumulado."""
    g, z = sec["g"], sec["up"] if which == "up" else sec["zl"]
    x_end = sec["x_te"] if which == "up" else sec["x_be"]
    m = (g > 2 * sec["tf"]) & (g < x_end - 3 * sec["tf"])
    G, Z = g[m] * cosL, z[m]
    if len(G) < 3:
        return []
    ang = np.degrees(np.arctan2(np.diff(Z), np.diff(G)))
    out, acc = [], 0.0
    for i in range(1, len(ang)):
        acc += abs(ang[i] - ang[i - 1])
        if acc >= step_deg:
            out.append(float(g[m][i]) / sec["c"])
            acc = 0.0
    return out


def spar_box_dims(wc, sec, pos):
    """Larguero de espuma en U (boca abajo sobre el intradós): ancho de la cara superior w y alto de las paredes h."""
    if wc.tech:                                  # técnicas nuevas: un alma de pie, de un grosor
        from mech3d import foam_wing
        return wc.t, foam_wing.gap(wc, sec["y"], pos * sec["c"])
    tf, c = wc.t, sec["c"]
    w = min(max(0.15 * c, 3 * tf), 45.0)
    xs = pos * c
    m = (sec["g"] >= xs - w / 2) & (sec["g"] <= xs + w / 2)
    if not m.any():
        return w, 0.0
    h = float((sec["up"][m] - sec["zl"][m]).min()) - 2 * tf - 0.5
    return w, h


def rib_polygon(wc, sec, hole_d=None, pos=None):
    """Costilla (sección en la dirección de vuelo) que cabe entre las dos pieles: interior = extradós − grosor, intradós + grosor."""
    tf = wc.t
    g = sec["g"]
    lo = sec["zl"] + tf
    hi = sec["up"] - tf
    ok = (hi - lo >= 1.5) & (g <= sec["x_te"]) & (g <= sec["x_be"])
    if ok.sum() < 3:
        return None, None
    k = int(np.argmax(np.where(ok, hi - lo, -1)))
    a = k
    while a > 0 and ok[a - 1]:
        a -= 1
    b = k
    while b < len(g) - 1 and ok[b + 1]:
        b += 1
    idx = np.unique(np.r_[np.arange(a, b + 1, 3), b])
    P = [[float(g[i]), float(hi[i])] for i in idx[::-1]] + [[float(g[i]), float(lo[i])] for i in idx]
    hole = None
    if hole_d and pos is not None:
        xs = pos * sec["c"]
        zl_, zh_ = float(np.interp(xs, g, lo)), float(np.interp(xs, g, hi))
        r = (hole_d + 0.4) / 2
        if g[a] + r + 1 < xs < g[b] - r - 1 and zh_ - zl_ >= 2 * r + 1.5:
            hole = _circle(xs, (zl_ + zh_) / 2, r)
    return P, hole


# ----------------------------------------------------------------------------------------------------------- ala: piezas
def _wing_names(wc, i, n):
    side = ("derecha", "izquierda")
    if n == 1:
        return f"Semiala {side[0]}", f"Semiala {side[1]}"
    tag = " (raíz)" if i == 0 else (" (punta)" if i == n - 1 else "")
    if wc.isfw and i == 0:
        tag = " (centro)"
    return f"Ala {side[0]} {i + 1}{tag}", f"Ala {side[1]} {i + 1}{tag}"


def _bevel_arrow(part, A, B, toward, label="bisel 45° por esta cara", size=3.0):
    """Flecha (trazo de bisel) en el centro del segmento A-B, perpendicular, hacia `toward` (+1/−1 del lado izquierdo de A→B)."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    d = B - A
    L = float(np.hypot(*d))
    if L < 1e-6:
        return
    u = d / L
    n = np.array([-u[1], u[0]]) * toward
    M = (A + B) / 2
    tip = M + n * 7
    part.add("bevel", [M, tip], arrow=True)
    part.add("bevel", [tip - n * 2.2 + u * 1.6, tip, tip - n * 2.2 - u * 1.6], arrow=True)
    ang = math.degrees(math.atan2(u[1], u[0]))
    if ang > 90:
        ang -= 180
    if ang < -90:
        ang += 180
    part.text(*(M + n * 11), label, size, ang)


def _arrow_seg(yy, sl):
    """Tramo de la bisagra (índice j: yy[j]→yy[j+1]) para la flecha del bisel: el del medio, o el más lejos del hueco del servo."""
    j = max(0, len(yy) // 2 - 1)
    if isinstance(sl, dict) and len(yy) > 2:
        yc = 0.5 * (sl["ya"] + sl["yb"])
        j = max(range(len(yy) - 1), key=lambda k: (min(abs(0.5 * (yy[k] + yy[k + 1]) - yc), 90.0), -abs(k - j)))
    return j


def _ft_fold_tramo(wc, y0, y1, i, n, ctx):
    """Lámina desarrollada de un tramo de semiala plegada + su larguero en U (si foam_box)."""
    tf, foam = wc.t, wc.foam
    fr = Frame(wc, y0, y1)
    cosL = fr.cosL
    ys = wc.stations(y0, y1, wc.extra_stations())
    secs = {y: fold_section(wc, y, cosL) for y in ys}
    nm, nml = _wing_names(wc, i, n)
    p = Part(f"wing_{i + 1}", nm, "wing", qty=2, mirror=True, name_mirror=nml, grain=True,
             where=f"Tramo de {y0:.0f} a {y1:.0f} mm del centro de cada semiala.",
             how="Lámina plegada: intradós + pliegue C del borde de ataque + extradós, con el larguero dentro.")
    A = lambda y, x: fr.a(y, x)
    sub = lambda sec, x1: [x for x in sec["g"][::6] if x < x1] + [x1]
    # contorno: borde de fuga del intradós (raíz→punta), punta, final del extradós (punta→raíz), raíz
    P = [[A(y, secs[y]["x_be"]), _v_low(secs[y], secs[y]["x_be"])] for y in ys]
    s1 = secs[ys[-1]]
    P += [[A(ys[-1], x), _v_low(s1, x)] for x in sub(s1, s1["x_be"])[::-1]]
    P += [[A(ys[-1], x), _v_up(s1, x)] for x in sub(s1, s1["x_te"])]
    P += [[A(y, secs[y]["x_te"]), _v_up(secs[y], secs[y]["x_te"])] for y in ys[::-1]]
    s0 = secs[ys[0]]
    P += [[A(ys[0], x), _v_up(s0, x)] for x in sub(s0, s0["x_te"])[::-1]]
    P += [[A(ys[0], x), _v_low(s0, x)] for x in sub(s0, s0["x_be"])]
    p.add("cut", P, closed=True)
    a_le0, a_le1 = A(y0, 0.0), A(y1, 0.0)
    # pliegue C del borde de ataque: tira de 2 grosores (2 cortes hasta el papel; quitar la espuma, dejar el papel de fuera)
    for v in (tf, -tf):
        p.add("bfold", [[a_le0, v], [a_le1, v]])
    p.add("remove", [[a_le0, -tf], [a_le1, -tf], [a_le1, tf], [a_le0, tf]], closed=True, what="foam")
    L_le = a_le1 - a_le0
    for k in range(max(1, int(L_le // 160))):
        xm = a_le0 + (k + 0.5) * L_le / max(1, int(L_le // 160))
        p.text(xm, tf + 2.6, "borde de ataque: quita la tira rayada (deja el papel de fuera)" if foam["paper"] else
               "borde de ataque: quita la tira rayada hasta 1 mm del fondo; dobla con calor y cinta por fuera", min(2.4, 0.4 * tf + 0.4))
    # marcas para curvar el extradós / intradós (corte hasta el papel), o «peel»: quitar el papel de dentro del extradós delantero
    sm = fold_section(wc, 0.5 * (y0 + y1), cosL)
    ups = _turn_scores(sm, cosL, "up")
    if foam.get("curve") == "peel" and foam["paper"]:
        f_pe = min(wc.spar_pos + 0.1, 0.45)
        if ups:
            f_pe = max(f_pe, min(max(ups), 0.6))
        f_pe = min(f_pe, min(secs[y]["x_te"] / secs[y]["c"] for y in ys) - 0.06)
        ups = [f for f in ups if f > f_pe + 0.03]
        if f_pe > 0.08:
            Z = [[A(y, f_pe * secs[y]["c"]), _v_up(secs[y], f_pe * secs[y]["c"])] for y in ys]
            p.add("remove", [[a_le0, -tf], [a_le1, -tf]] + Z[::-1], closed=True, what="paper")
            ym_ = ys[len(ys) // 3]
            xm_ = 0.5 * f_pe * secs[ym_]["c"]
            p.text(A(ym_, xm_), _v_up(secs[ym_], xm_), "quita el papel de esta cara (rayado): el extradós se curva solo", 2.6)
    for f in ups:
        p.add("score", [[A(y, f * secs[y]["c"]), _v_up(secs[y], f * secs[y]["c"])] for y in ys if f * secs[y]["c"] < secs[y]["x_te"] - 1])
    for f in _turn_scores(sm, cosL, "low"):
        p.add("score", [[A(y, f * secs[y]["c"]), _v_low(secs[y], f * secs[y]["c"])] for y in ys if f * secs[y]["c"] < secs[y]["x_be"] - 1])
    # bisel del final del extradós (apoya sobre el intradós)
    bev = [[A(y, secs[y]["x_te"]), _v_up(secs[y], secs[y]["x_te"]) + tf] for y in ys]
    p.add("bevel", bev)
    _bevel_arrow(p, bev[len(bev) // 2 - 1], bev[len(bev) // 2], 1, "bisel 45°: el borde apoya en el intradós", 2.6)
    # larguero: dónde se pega (referencia en el intradós)
    pos = wc.spar_pos
    sx = lambda y: wc.spar_x(y, y0, y1)
    if foam["spar"] == "foam_box":
        for sgn in (-1, 1):
            pts = []
            for y in ys:
                w_, _ = spar_box_dims(wc, secs[y], pos)
                x = sx(y) + sgn * w_ / 2
                pts.append([A(y, x), _v_low(secs[y], x)])
            p.add("ref", pts, name="Larguero en U")
        ym = ys[(3 * len(ys)) // 4]                      # (lejos del nombre de la pieza, que va en el centro)
        xm = sx(ym)
        p.text(A(ym, xm), _v_low(secs[ym], xm), "larguero en U", 3.0)
    else:
        pts = [[A(y, sx(y)), _v_low(secs[y], sx(y))] for y in ys]
        what = f"tubo de carbono Ø{wc.spar_d:g}" if foam["spar"] == "carbon" else "palitos de brocheta"
        p.add("ref", pts, name=what)
        ym = ys[(3 * len(ys)) // 4]
        p.text(A(ym, sx(ym)), _v_low(secs[ym], sx(ym)) + 4, what, 3.0)
    # mandos (alerones, flaps, flaperones, elevones): bisagra en bisel (en el intradós) y cortes en sus extremos
    ends = set()
    for c in wc.ctrls:
        if not (c["sb"] > y0 + 1 and c["sa"] < y1 - 1):
            continue
        ya, yb = max(c["sa"], y0), min(c["sb"], y1)
        yy = [y for y in ys if ya - 1e-3 <= y <= yb + 1e-3]
        if len(yy) < 2:
            continue
        hinge = [[A(y, wc.hinge_at(c, y) * secs[y]["c"]), _v_low(secs[y], wc.hinge_at(c, y) * secs[y]["c"])] for y in yy]
        p.add("bevel", hinge)
        sl = wc.servo_slot(c, (y0, y1), "ft_fold")
        j = _arrow_seg(yy, sl)
        _bevel_arrow(p, hinge[j], hinge[j + 1], 1, "bisagra: bisel 45° (deja el papel de fuera)", 2.6)
        for yc, inner in ((ya, ya > y0 + 0.5), (yb, yb < y1 - 0.5)):
            if inner and round(yc, 1) not in ends:
                ends.add(round(yc, 1))
                s = fold_section(wc, yc, cosL)
                xh = min(wc.hinge_at(o, yc) for o in wc.ctrls if o["sa"] - 1 <= yc <= o["sb"] + 1) * s["c"]
                p.add("cut", [[A(yc, x), _v_low(s, x)] for x in np.linspace(xh, s["x_be"], 8)])
        ym = 0.5 * (ya + yb)
        s = fold_section(wc, ym, cosL)
        xm = 0.5 * (wc.hinge_at(c, ym) * s["c"] + s["x_be"])
        p.text(A(ym, xm), _v_low(s, xm), c["name"], 3.5)
        # hueco del servo (atraviesa el intradós; el cuerpo queda dentro del ala y el brazo asoma por abajo)
        if sl == "nofit":
            ctx["warn"]("warn", f"{c['name']}: el servo no cabe entre el larguero y la bisagra: pégalo por debajo del ala (sin hueco).")
        elif sl and sl.get("pose") == "flat":
            from mech3d import foam_servo
            sec_ = lambda y: secs.get(y) or fold_section(wc, y, cosL)
            foam_servo.marks(p, p, sl, wc, lambda y, x: [A(y, x), _v_low(sec_(y), x)], lambda y, x: [A(y, x), _v_up(sec_(y), x)])
        elif sl:
            sa_, sb_ = fold_section(wc, sl["ya"], cosL), fold_section(wc, sl["yb"], cosL)
            Q = ([[A(sl["ya"], x), _v_low(sa_, x)] for x in np.linspace(sl.get("xfa", sl["xf"]), sl.get("xba", sl["xb"]), 6)]
                 + [[A(sl["yb"], x), _v_low(sb_, x)] for x in np.linspace(sl.get("xbb", sl["xb"]), sl.get("xfb", sl["xf"]), 6)])
            p.add("cut", Q, closed=True, hole=True)
            qm = np.mean(np.asarray(Q), 0)
            from mech3d import foam_servo
            p.text(qm[0], qm[1], foam_servo.letrero(sl), min(1.8 if sl.get("pose") else 2.4, 0.18 * (sl["xb"] - sl["xf"])))
    # spoilers: tapa en el extradós (bisagra delante en bisel, cortes detrás y a los lados)
    for c in wc.spoilers:
        if not (c["sb"] > y0 + 1 and c["sa"] < y1 - 1):
            continue
        ya, yb = max(c["sa"], y0), min(c["sb"], y1)
        yy = [y for y in ys if ya - 1e-3 <= y <= yb + 1e-3]
        f0, f1 = c["hinge"], c["hinge"] + 0.15
        if len(yy) < 2 or any(f1 * secs[y]["c"] > secs[y]["x_te"] - 3 for y in yy):
            ctx["warn"]("warn", "Spoiler: no cabe en el extradós del ala plegada (choca con el final del extradós): adelántalo.")
            continue
        fr_ = [[A(y, f0 * secs[y]["c"]), _v_up(secs[y], f0 * secs[y]["c"])] for y in yy]
        rr_ = [[A(y, f1 * secs[y]["c"]), _v_up(secs[y], f1 * secs[y]["c"])] for y in yy]
        p.add("bevel", fr_)
        _bevel_arrow(p, fr_[max(0, len(fr_) // 2 - 1)], fr_[len(fr_) // 2], 1, "bisagra del spoiler: bisel 45°", 2.4)
        p.add("cut", [fr_[0]] + rr_ + [fr_[-1]])
        mm = np.mean(np.asarray(fr_ + rr_), 0)
        p.text(mm[0], mm[1], "Spoiler", 3.0)
    # marca del CG en el intradós (tramo de la raíz)
    if i == 0:
        yl = min(0.3 * wc.chord(0), y1 - 1)
        yy = [y for y in ys if y <= yl] + [yl]
        xs_ = [(y, wc.cg_x - wc.xle(y)) for y in yy]
        if all(3 < x < wc.x_be(y) - 3 for y, x in xs_):
            pts = [[A(y, x), _v_low(fold_section(wc, y, cosL), x)] for y, x in xs_]
            p.add("ref", pts, name="CG")
            p.text(pts[-1][0] + 4, pts[-1][1], "CG", 3.5)
    # textos
    ym = ys[len(ys) // 2]
    sym = secs[ym]
    p.text(A(ym, 0.55 * sym["x_be"]), _v_low(sym, 0.55 * sym["x_be"]) + 8, "INTRADÓS (abajo) — cara de dentro", 3.2)
    p.text(A(ym, 0.45 * sym["x_te"]), _v_up(sym, 0.45 * sym["x_te"]), "EXTRADÓS (se pliega por encima)", 3.2)
    p.text(a_le0 + 6, -tf - 6, "raíz" if i == 0 else "unión", 3, 90)
    p.text(a_le1 - 6, -tf - 6, "punta" if i == n - 1 else "unión", 3, 90)
    p.glue_mm = 6 * (y1 - y0)
    p.dev = {"root": {"low_len": round(s0["low_len"], 2), "up_len": round(s0["up_len"], 2), "total": round(s0["total"], 2),
                      "chord": round(s0["c"], 2), "x_te": round(s0["x_te"], 2), "x_be": round(s0["x_be"], 2)},
             "tip": {"low_len": round(s1["low_len"], 2), "up_len": round(s1["up_len"], 2), "total": round(s1["total"], 2),
                     "chord": round(s1["c"], 2)}, "cosL": round(cosL, 6), "y0": y0, "y1": y1}
    p.label(at=(0.5 * (a_le0 + a_le1), _v_low(sym, 0.3 * sym["x_be"])))
    out = [p]
    # larguero de espuma en U (sólo donde cabe: paredes de al menos un grosor)
    if foam["spar"] == "foam_box":
        ya = y0 + (tf if i == 0 else 0.0)
        yb = min(y1 - (tf if i == n - 1 else 0.0), getattr(wc, "spar_end", y1))
        yok = None
        for y in [ya] + [v for v in ys if ya < v < yb] + [yb]:
            if spar_box_dims(wc, fold_section(wc, y, cosL), pos)[1] >= tf:
                yok = y
            else:
                break
        if yok is not None and yok < yb and yok - ya >= 60:
            ctx["warn"]("info", f"El larguero en U del tramo {i + 1} acaba a {yok:.0f} mm del centro: más allá el ala es demasiado fina para él.")
            yb = yok
        sa, sb = fold_section(wc, ya, cosL), fold_section(wc, yb, cosL)
        wa, ha = spar_box_dims(wc, sa, pos)
        wb, hb = spar_box_dims(wc, sb, pos)
        Pa = np.array([wc.xle(ya) + sx(ya), wc.yp(ya)])
        Pb = np.array([wc.xle(yb) + sx(yb), wc.yp(yb)])
        ln = float(np.hypot(*(Pb - Pa)))
        if yok is not None and yb - ya >= 60 and min(ha, hb) >= tf - 1e-6:
            sp = Part(f"spar_{i + 1}", f"Larguero en U {i + 1}" if n > 1 else "Larguero en U", "spar", qty=2, grain=True,
                      where=f"Dentro del tramo {i + 1} de cada semiala (de {ya:.0f} a {yb:.0f} mm del centro), boca abajo sobre las líneas grises del intradós.",
                      how="Marca las dos líneas azules, dobla 90° (la franja del centro queda arriba) y pega las paredes al intradós.")
            Ha, Hb = wa / 2 + ha, wb / 2 + hb
            sp.add("cut", [[0, -Ha], [ln, -Hb], [ln, Hb], [0, Ha]], closed=True)
            for sgn in (-1, 1):
                sp.add("score", [[0, sgn * wa / 2], [ln, sgn * wb / 2]])
            sp.text(ln / 2, 0, f"cara de arriba ({_fmt(wa)}→{_fmt(wb)} mm)", min(3.2, 0.3 * wa))
            sp.text(ln / 2, (wa / 2 + Ha) / 2, f"pared {_fmt(ha)}→{_fmt(hb)} mm", min(3.0, 0.3 * ha))
            sp.text(ln / 2, -(wa / 2 + Ha) / 2, "pared", min(3.0, 0.3 * ha))
            sp.glue_mm = 4 * ln
            sp.label(at=(ln * 0.25, 0))
            sp.span = (ya, yb)
            out.append(sp)
        else:
            ctx["warn"]("warn", f"El perfil es demasiado fino para un larguero en U en el tramo {i + 1}: usa «carbon» (tubo pegado al intradós) "
                                "o una plancha más fina.")
    ctx["dev"].append(p.dev)
    return out


def _plate_P(wc, y0):
    """Planta de un tramo en el plano del panel: u a lo largo de la envergadura, v = −X (borde de ataque arriba)."""
    X0 = wc.xle(y0)
    Y0 = wc.yp(y0)
    return lambda y, x: [wc.yp(y) - Y0, -(wc.xle(y) + x - X0)]


def _kfm_tramo(wc, y0, y1, i, n, ctx, method):
    tf, foam = wc.t, wc.foam
    ys = wc.stations(y0, y1, wc.extra_stations())
    P = _plate_P(wc, y0)
    nm, nml = _wing_names(wc, i, n)
    kind = "Placa inferior KFm" if method == "kfm2" else "Placa del ala"
    p = Part(f"wing_{i + 1}", f"{nm}: {kind.lower()}", "wing", qty=2, mirror=True, name_mirror=f"{nml}: {kind.lower()}",
             where=f"Tramo de {y0:.0f} a {y1:.0f} mm del centro de cada semiala.",
             how="Placa plana (vista desde arriba)." + (" Encima va la capa del escalón." if method == "kfm2" else ""))
    out_ = [P(y, 0.0) for y in ys] + [P(y, wc.x_be(y)) for y in ys[::-1]]
    p.add("cut", out_, closed=True)
    f_step = min(0.5, (wc.hinge(0.5 * (y0 + y1)) - 0.08) if wc.ctrl["on"] else 0.5)
    if wc.tech:
        from mech3d import foam_wing
        f_step = foam_wing.step_at(wc, 0.5 * (y0 + y1))
    if method == "kfm2":
        p.add("ref", [P(y, f_step * wc.chord(y)) for y in ys], name="Borde del escalón")
        ym = ys[len(ys) // 2]
        p.text(*np.add(P(ym, f_step * wc.chord(ym)), [0, 4]), "aquí acaba la capa de arriba (escalón)", 3.0)
    # mandos (alerones, flaps, flaperones, elevones)
    ends = set()
    for c in wc.ctrls:
        if not (c["sb"] > y0 + 1 and c["sa"] < y1 - 1):
            continue
        ya, yb = max(c["sa"], y0), min(c["sb"], y1)
        yy = [y for y in ys if ya - 1e-3 <= y <= yb + 1e-3]
        if len(yy) < 2:
            continue
        hinge = [P(y, wc.hinge_at(c, y) * wc.chord(y)) for y in yy]
        p.add("bevel", hinge)
        sl = wc.servo_slot(c, (y0, y1), method)
        j = _arrow_seg(yy, sl)
        _bevel_arrow(p, hinge[j], hinge[j + 1], 1, "bisagra: bisel 45° por arriba (deja el papel de abajo)", 2.6)
        for yc, inner in ((ya, ya > y0 + 0.5), (yb, yb < y1 - 0.5)):
            if inner and round(yc, 1) not in ends:
                ends.add(round(yc, 1))
                xh = min(wc.hinge_at(o, yc) for o in wc.ctrls if o["sa"] - 1 <= yc <= o["sb"] + 1) * wc.chord(yc)
                p.add("cut", [P(yc, xh), P(yc, wc.x_be(yc))])
        ym = 0.5 * (ya + yb)
        p.text(*P(ym, 0.5 * (wc.hinge_at(c, ym) * wc.chord(ym) + wc.x_be(ym))), c["name"], 3.5)
        if sl == "nofit":
            ctx["warn"]("warn", f"{c['name']}: el servo no cabe entre el larguero y la bisagra: pégalo encima de la placa (sin hueco).")
        elif sl and sl.get("pose") == "flat":
            from mech3d import foam_servo
            foam_servo.marks(p, None, sl, wc, P)
        elif sl:
            Q = [P(sl["ya"], sl.get("xfa", sl["xf"])), P(sl["yb"], sl.get("xfb", sl["xf"])), P(sl["yb"], sl.get("xbb", sl["xb"])), P(sl["ya"], sl.get("xba", sl["xb"]))]
            p.add("cut", Q, closed=True, hole=True)
            qm = np.mean(np.asarray(Q), 0)
            from mech3d import foam_servo
            p.text(qm[0], qm[1], foam_servo.letrero(sl), min(1.8 if sl.get("pose") else 2.4, 0.18 * (sl["xb"] - sl["xf"])))
    if wc.spoilers and i == 0:
        ctx["warn"]("info", "Los spoilers no se dibujan en alas KFm ni de placa (no hay extradós cerrado): usa el ala plegada si los quieres.")
    # larguero: ranura para tubo / palito (dos cortes hasta el papel y quitar la tira) o refuerzo de espuma
    pos = wc.spar_pos
    sx = lambda y: wc.spar_x(y, y0, y1)
    d_sp = wc.spar_d if foam["spar"] == "carbon" else 3.0
    yg = [y for y in ys if y <= getattr(wc, "spar_end", 1e9) + 1e-6]       # (aviones v3: el tubo recto acaba donde empieza la punta curva)
    groove = foam["spar"] in ("carbon", "skewer") and len(yg) > 1
    if groove:
        for sgn in (-1, 1):
            p.add("bfold", [P(y, sx(y) + sgn * (d_sp / 2 + 0.3)) for y in yg])
        p.add("remove", [P(y, sx(y) - (d_sp / 2 + 0.3)) for y in yg] + [P(y, sx(y) + (d_sp / 2 + 0.3)) for y in yg[::-1]],
              closed=True, what="foam")
        ym = yg[len(yg) // 3]
        p.text(*np.add(P(ym, sx(ym)), [0, -d_sp - 3]), "ranura del larguero: quita la espuma rayada (deja el papel)", 2.6)
    # CG
    if i == 0:
        yl = min(0.3 * wc.chord(0), y1 - 1)
        yy = [y for y in ys if y <= yl] + [yl]
        if all(3 < wc.cg_x - wc.xle(y) < wc.x_be(y) - 3 for y in yy):
            pts = [P(y, wc.cg_x - wc.xle(y)) for y in yy]
            p.add("ref", pts, name="CG")
            p.text(pts[-1][0] + 5, pts[-1][1], "CG", 3.5)
    p.text(*np.add(P(y0, 0.15 * wc.chord(y0)), [4, 0]), "raíz" if i == 0 else "unión", 3, 90)
    p.glue_mm = 0.0
    ym = 0.5 * (y0 + y1)
    p.label(at=P(ym, 0.37 * wc.chord(ym)))                # entre el larguero y el escalón / la bisagra
    out = [p]
    if method == "kfm2":
        s = Part(f"wing_step_{i + 1}", f"{nm}: capa del escalón", "wing", qty=2, mirror=True, name_mirror=f"{nml}: capa del escalón",
                 where="Encima de la placa inferior, desde el borde de ataque hasta la línea gris (KFm-2).",
                 how="Pégala con el borde de ataque alineado; lija luego el borde de ataque redondo.")
        s.add("cut", [P(y, 0.0) for y in ys] + [P(y, min(f_step * wc.chord(y), wc.x_be(y) - 2)) for y in ys[::-1]], closed=True)
        if groove and d_sp > tf - 1:
            for sgn in (-1, 1):
                s.add("bfold", [P(y, sx(y) + sgn * (d_sp / 2 + 0.3)) for y in yg])
            s.add("remove", [P(y, sx(y) - (d_sp / 2 + 0.3)) for y in yg] + [P(y, sx(y) + (d_sp / 2 + 0.3)) for y in yg[::-1]],
                  closed=True, what="foam")
        s.glue_mm = (f_step * wc.chord(ym) / 30 + 1) * (y1 - y0)
        s.label()
        out.append(s)
    if foam["spar"] == "foam_box" and wc.tech != "solid":
        f_d = 0.3 if method == "kfm2" else min(pos + 0.12, 0.45)
        r = Part(f"wing_dbl_{i + 1}", f"{nm}: refuerzo (larguero)", "spar", qty=2, mirror=True, name_mirror=f"{nml}: refuerzo (larguero)",
                 where=("Encima de la capa del escalón, desde el borde de ataque (segundo escalón: KFm-4, más rígida)." if method == "kfm2"
                        else "Encima de la placa, desde el borde de ataque: doble capa que hace de larguero."),
                 how="Pega con cola en zigzag y presiona sobre la mesa.")
        r.add("cut", [P(y, 0.0) for y in ys] + [P(y, f_d * wc.chord(y)) for y in ys[::-1]], closed=True)
        r.glue_mm = (f_d * wc.chord(ym) / 30 + 1) * (y1 - y0)
        r.label()
        out.append(r)
    return out


def _tramo_fits(parts, foam):
    """¿Caben las piezas del tramo en la plancha? → 'grain' (con los pliegues paralelos al lado largo), 'any' o None."""
    W, H = foam["sheet"]
    lo_s, hi_s = min(W, H) - 2 * MARGIN, max(W, H) - 2 * MARGIN
    res = "grain"
    for q in parts:
        a, b = q.bbox()
        w, h = (b - a)
        if q.grain:
            if w <= hi_s and h <= lo_s:
                continue
            if h <= hi_s and w <= lo_s:
                res = "any"
                continue
            return None
        if max(w, h) <= hi_s and min(w, h) <= lo_s:
            continue
        return None
    return res


def wing_parts(wc, ctx):
    """Piezas de las dos semialas: tramos (partidos si no caben en la plancha) + larguero + costillas + llaves + plantilla de diedro."""
    foam, d = wc.foam, wc.d
    method = foam["wing_method"]
    L = wc.L
    k = d["wing"].get("kink") if wc.isfw else None
    panels = [(0.0, k["y"]), (k["y"], L)] if (k and k.get("on")) else [(0.0, L)]
    if wc.tech:                                              # técnicas nuevas: sus piezas las da foam_wing (abajo)
        panels, method = [], wc.tech
    tramos = []
    for (a, b) in panels:
        for n in range(1, 9):
            seg = [(a + (b - a) * j / n, a + (b - a) * (j + 1) / n) for j in range(n)]
            ok = True
            for (u, v) in seg:
                fake = {"warn": lambda *x: None, "dev": []}
                ps = (_ft_fold_tramo(wc, u, v, 0, 2, fake) if method == "ft_fold" else _kfm_tramo(wc, u, v, 0, 2, fake, method))
                if _tramo_fits(ps, foam) is None:
                    ok = False
                    break
            if ok or n == 8:
                tramos += seg
                if not ok:
                    ctx["warn"]("bad", "Un tramo del ala no cabe en la plancha ni partido en 8: usa planchas más grandes o una cuerda menor.")
                break
    parts = []
    nt = len(tramos)
    for i, (u, v) in enumerate(tramos):
        ps = _ft_fold_tramo(wc, u, v, i, nt, ctx) if method == "ft_fold" else _kfm_tramo(wc, u, v, i, nt, ctx, method)
        if _tramo_fits(ps, foam) == "any":
            ctx["warn"]("info", f"El tramo {i + 1} del ala sólo cabe girado: sus pliegues no quedan paralelos al lado largo de la plancha.")
        parts += ps
    if wc.tech:
        from mech3d import foam_wing
        parts, tramos = foam_wing.classic(wc, ctx)
    tf = wc.t
    # costillas (ala plegada): raíz y punta; con tubo/palito también intermedias, con agujero
    if method == "ft_fold":
        st = [0.0, L - tf]
        if foam["spar"] != "foam_box":
            st = sorted(set([0.0] + [round(u, 2) for u, _ in tramos[1:]] + [L - tf] +
                            [round(0.5 * (u + v), 2) for u, v in tramos if v - u > 250]))
        for j, y in enumerate(st):
            fr = Frame(wc, *next(((u, v) for u, v in tramos if u - 1e-6 <= y <= v + 1e-6), tramos[-1]))
            sec = fold_section(wc, y, fr.cosL)
            P_, hole = rib_polygon(wc, sec, None if foam["spar"] == "foam_box" else (wc.spar_d if foam["spar"] == "carbon" else 3.2),
                                   wc.spar_pos)
            if P_ is None:
                continue
            A_ = np.asarray(P_)
            if np.ptp(A_[:, 1]) < max(4.0, 0.8 * tf) or np.ptp(A_[:, 0]) < 20:
                continue                         # demasiado fina para sostenerse: la punta se cierra con cinta
            nm = "Costilla de raíz" if j == 0 else ("Costilla de punta" if j == len(st) - 1 else f"Costilla {j + 1}")
            r = Part(f"rib_{j + 1}", nm, "rib", qty=2, where=f"Dentro de cada semiala, a {y:.0f} mm del centro (de pie, en la dirección del vuelo).",
                     how="Pégala sobre el intradós antes de cerrar el extradós; da la forma del perfil.")
            r.add("cut", P_, closed=True)
            if hole is not None:
                r.add("cut", hole, closed=True, hole=True)
            r.glue_mm = 2 * sec["c"]
            r.label()
            parts.append(r)
    # llave central (refuerzo del diedro, por debajo) y llaves de unión de los tramos
    cr = wc.chord(0)
    kw = min(0.6 * wc.x_be(0), 160.0) if not wc.tech else min(0.42 * wc.x_be(0), 110.0)
    kl = min(2 * 0.45 * L, 200.0 if not wc.tech else 170.0)
    dih = d["wing"]["dihedral"]
    key = Part("key_center", "Llave central", "key", qty=1,
               where="Por debajo del centro del ala, mitad en cada semiala, desde el borde de ataque.",
               how=("Marca la línea azul para que se doble con el diedro y pégala con cola; luego cinta de embalar por encima y por debajo."
                    if abs(dih) > 0.3 else "Pégala con cola; luego cinta de embalar por encima y por debajo del centro."))
    key.add("cut", _rect(0, 0, kl, kw), closed=True)
    if abs(dih) > 0.3:
        key.add("score", [[kl / 2, 0], [kl / 2, kw]])
    key.text(kl / 2, kw * 0.82, "centro del ala", 3)
    key.glue_mm = 2 * kl
    key.label()
    parts.append(key)
    for j, (u, _) in enumerate(tramos[1:], start=1):
        c = wc.chord(u)
        kk = Part(f"key_{j}", f"Llave de unión {j}", "key", qty=2,
                  where=f"Por debajo de la unión de los tramos {j} y {j + 1} (a {u:.0f} mm del centro), mitad en cada tramo.",
                  how="Pégala centrada en la unión, desde el borde de ataque; cinta por encima.")
        kk.add("cut", _rect(0, 0, 120, 0.5 * c), closed=True)
        kk.add("ref", [[60, 0], [60, 0.5 * c]], name="unión")
        kk.glue_mm = 240
        kk.label()
        parts.append(kk)
    # plantilla de diedro
    if dih > 0.3:
        ang = 2 * dih
        base = 150.0
        hgt = base * math.tan(math.radians(ang))
        tp = Part("dihedral_gauge", "Plantilla de diedro", "template", qty=1, foam=False,
                  where="Sólo para pegar el centro: no va en el avión (córtala de papel o de un resto de espuma).",
                  how=f"Apoya una semiala en la mesa: la otra debe subir {ang:.1f}° (la punta, {wc.L * math.sin(math.radians(ang)):.0f} mm).")
        # cuña: el borde de arriba sube 2·diedro respecto del de abajo (la semiala levantada apoya en él, junto al centro)
        tp.add("cut", [[0, 0], [base, 0], [base, 40 + hgt], [0, 40]], closed=True)
        tp.add("ref", [[0, 40], [base, 40]], name="horizontal")
        tp.text(base * 0.5, 32, f"Diedro {dih:g}° por semiala = {ang:.1f}° entre ellas", 3)
        tp.text(base * 0.5, 25, "una semiala plana en la mesa; la otra apoya en el borde inclinado", 2.4)
        tp.text(base * 0.5, 19, f"(su punta queda a {wc.L * math.sin(math.radians(ang)):.0f} mm de la mesa)", 2.4)
        tp.text(base * 0.85, 40 + 0.85 * hgt - 3, f"{ang:.1f}°", 3)
        tp.label(at=(base * 0.5, 7), size=3.2)
        parts.append(tp)
    return parts, tramos


# ----------------------------------------------------------------------------------------------------------- cola (placas)
def _hplate(sp, name, pid, ctrl_on, hinge, where, center_refs=(), group="htail", half=False):
    span, cr, ct, sw = sp["span"], sp["root_chord"], sp["tip_chord"], sp["sweep"]
    b = span / 2
    xle = lambda y: sw * abs(y) / b
    ch = lambda y: cr + (ct - cr) * abs(y) / b
    ys = [0.0, b] if half else [-b, 0.0, b]
    p = Part(pid, name, group, qty=2 if half else 1, mirror=half, name_mirror=name.replace("derech", "izquierd"), where=where,
             how="Placa plana; la bisagra del elevador es un bisel de 45° (deja el papel de abajo).")
    P = [[y, -xle(y)] for y in ys] + [[y, -(xle(y) + ch(y))] for y in ys[::-1]]
    p.add("cut", P, closed=True)
    if ctrl_on:
        hl = [[y, -(xle(y) + hinge * ch(y))] for y in ys]
        p.add("bevel", hl)
        _bevel_arrow(p, hl[0], hl[1], 1, "bisagra: bisel 45° por arriba", 2.6)
        p.text(b * 0.5, -(xle(b * 0.5) + (1 + hinge) / 2 * ch(b * 0.5)), "elevador", 3)
    for yv, lab in center_refs:
        p.add("ref", [[yv, -xle(yv)], [yv, -(xle(yv) + ch(yv))]], name=lab)
    p.glue_mm = 2 * cr
    p.label(at=((0.5 * b if half else 0.0), -0.3 * cr))
    return p


def tail_parts(d, foam, pod_boom=False, tail_w=0.0):
    if d.get("_tail"):                               # (foam_tail.seat: sólo con las técnicas nuevas)
        from mech3d import foam_tail
        return foam_tail.parts(d, foam, pod_boom, tail_w)
    out = []
    h, v = d["htail"], d["vtail"]
    if h["on"]:
        refs = [(0.0, "centro (viga de cola)")] if pod_boom else ([(-tail_w / 2, "fuselaje"), (tail_w / 2, "fuselaje")] if tail_w > 1 else [])
        p = _hplate(h, "Estabilizador horizontal", "htail", h["elevator"]["on"], h["elevator"]["hinge"],
                    "Sobre la cola, centrado y recto (mira el avión desde atrás).", refs)
        a, b = p.bbox()
        if max(b - a) > max(foam["sheet"]) - 2 * MARGIN:     # demasiado largo para la plancha: dos mitades (una en espejo)
            p = _hplate(h, "Estabilizador (mitad derecha)", "htail_half", h["elevator"]["on"], h["elevator"]["hinge"],
                        "Cada mitad del estabilizador; únelas en el centro, rectas, con cinta por arriba y por abajo.", half=True)
            ctx_w = "El estabilizador no cabe entero en la plancha: va en dos mitades."
            p.where += " " + ctx_w
        out.append(p)
    if v["on"]:
        H, cr, ct, sw = v["height"], v["root_chord"], v["tip_chord"], v["sweep"]
        p = Part("vtail", "Deriva (timón de dirección)", "vtail", qty=1, where="De pie sobre el centro del estabilizador, al final del fuselaje.",
                 how="Placa plana; bisel de la bisagra; pégala a 90° (usa una escuadra).")
        p.add("cut", [[0, 0], [cr, 0], [sw + ct, H], [sw, H]], closed=True)
        if v["rudder"]["on"]:
            hg = v["rudder"]["hinge"]
            hl = [[hg * cr, 0], [sw + hg * ct, H]]
            p.add("bevel", hl)
            _bevel_arrow(p, hl[0], hl[1], -1, "bisagra: bisel 45°", 2.6)
        p.add("ref", [[sw * 3 / H + 1, 3], [cr + (sw + ct - cr) * 3 / H - 1, 3]], name="pega aquí")
        p.text(cr / 2 + sw * 6 / H, 6.5, "base: pega aquí", 2.6)
        p.glue_mm = 2 * cr
        p.label(at=(0.35 * cr + 0.3 * sw, 0.4 * H))
        out.append(p)
    return out


# ----------------------------------------------------------------------------------------------------------- fuselaje
def _wing_side_cut(wc, F, clear=0.5):
    """Perfil del ala en el plano del lateral del fuselaje (y = medio ancho): envolventes zu_w(X) / zl_w(X) con holgura."""
    S = wc.S
    yw = min(F.W / 2, 0.9 * S.L)
    t = yw / S.L
    Q = S.place(t, S.outline(t, clear))
    n = len(Q)
    i_le = int(np.argmin(Q[:, 0]))
    upper = Q[:i_le + 1][::-1]          # BA → BF
    lower = Q[i_le:]
    Xs = np.linspace(Q[:, 0].min(), Q[:, 0].max(), 120)
    zu = np.interp(Xs, *ac._mono(upper[:, [0, 2]]).T)
    zl = np.interp(Xs, *ac._mono(lower[:, [0, 2]]).T)
    return Xs, zu, zl, Q[:, [0, 2]]


def _split_points(L, usable, avoid=(), offset=0.0):
    n = int(math.ceil(L / (usable - 10)))
    if n <= 1:
        return []
    pts = []
    for k in range(1, n):
        x = L * k / n + offset
        for _ in range(20):
            if all(abs(x - a) > 18 for a in avoid):
                break
            x += 9
        pts.append(round(min(max(x, 30), L - 30), 1))
    return pts


def fuselage_parts(d, wc, foam, ctx, pod=False):
    """Caja de 4 paneles (laterales con el perfil lateral, piso y techo con la planta) + cortafuegos y cuadernas con lengüetas.
    pod=True: «power pod» = la misma caja, corta (hasta detrás del larguero del ala) + viga de cola."""
    f = d["fuselage"]
    tf = foam["thickness"]
    F = ac.Fus(f, d["wing"])
    w = d["wing"]
    usable = max(foam["sheet"]) - 2 * MARGIN
    Lf = F.Ln
    if pod:
        Lf = min(F.Ln, max(w["x"] + 0.75 * w["root_chord"], F.nose + 80))
    out = []
    ztop = F.H / 2
    zbot = lambda X: ztop - 2 * F.ab(X)[1]
    half = lambda X: F.ab(X)[0]
    # perfil del ala en el lateral → asiento (ala alta), ranura (ala media) o rebaje inferior (ala baja)
    Xs, zuw, zlw, Qw = _wing_side_cut(wc, F)
    in_r = (Xs > 0) & (Xs < Lf)
    mode = None
    if in_r.any():
        top_cross = bool((zuw[in_r] >= ztop - 0.5).any())
        bot_cross = bool((zlw[in_r] <= np.array([zbot(x) for x in Xs[in_r]]) + 0.5).any())
        mode = "saddle" if top_cross else ("bottom" if bot_cross else "slot")
        if top_cross and bot_cross:
            ctx["warn"]("warn", "El perfil del ala es más alto que el fuselaje: el ala se apoya encima (asiento) y el lateral queda bajo.")
    Xw0, Xw1 = float(Xs[0]), float(Xs[-1])
    st = set(np.linspace(0, F.nose, 13).round(3)) | {round(F.xte, 3), round(Lf, 3), 0.0}
    st |= {round(x, 3) for x in np.linspace(F.nose, Lf, max(2, int((Lf - F.nose) / 40) + 1))}
    if mode in ("saddle", "bottom"):
        st |= {round(float(x), 3) for x in Xs if 0 < x < Lf}
    X = np.array(sorted(x for x in st if 0 <= x <= Lf))
    top = np.full(len(X), ztop)
    bot = np.array([zbot(x) for x in X])
    if mode == "saddle":
        m = (X >= Xw0) & (X <= Xw1)
        top[m] = np.maximum(np.minimum(top[m], np.interp(X[m], Xs, zlw)), bot[m] + 8)
    elif mode == "bottom":
        m = (X >= Xw0) & (X <= Xw1)
        bot[m] = np.minimum(np.maximum(bot[m], np.interp(X[m], Xs, zuw)), top[m] - 8)
    zmin = float(bot.min())
    # cuadernas: cortafuegos en X = 0 (2 capas), delante y detrás del ala
    formers = [("Cortafuegos", 0.0)]
    xa = w["x"] - 12
    if xa > 3 * tf + 15:
        formers.append(("Cuaderna delante del ala", xa))
    xb = w["x"] + w["root_chord"] + 12
    if pod:
        formers.append(("Cuaderna trasera del pod", Lf - tf - 1))
    elif xb < Lf - 40:
        formers.append(("Cuaderna detrás del ala", xb))
    tab_h = lambda hh: min(12.0, 0.3 * hh)
    # laterales (cortes de plancha escalonados)
    avoid = [x for _, x in formers] + [Xw0, Xw1]
    sp_side = _split_points(Lf, usable, avoid)
    if wc.tech and mode == "slot":                            # ala media: la unión de los laterales no puede caer en la ranura del ala (se quedaría sin cortar)
        far = [x for x in np.arange(Xw1 + 34, Lf - 45, 3.0) if all(abs(x - a) > 34 for a in avoid[:-2])] + [x for x in np.arange(Xw0 - 34, 45, -3.0) if all(abs(x - a) > 34 for a in avoid[:-2])]
        for k, x in enumerate(sp_side):
            if Xw0 - 34 < x < Xw1 + 34:
                q = [0.0] + sp_side[:k] + sp_side[k + 1:] + [Lf]
                ok = [round(float(v), 1) for v in far if max(np.diff(sorted(q + [v]))) <= usable]
                if ok:
                    sp_side[k] = min(ok, key=lambda v: abs(v - x))
        sp_side = sorted(sp_side)
    cuts_side = [0.0] + sp_side + [Lf]
    for k in range(len(cuts_side) - 1):
        a, b = cuts_side[k], cuts_side[k + 1]
        Xk = np.array(sorted(set([a, b] + [x for x in X if a < x < b])))
        tk = np.interp(Xk, X, top)
        bk = np.interp(Xk, X, bot)
        nm = "Lateral del " + ("pod" if pod else "fuselaje") + (f" {k + 1}" if len(cuts_side) > 2 else "")
        p = Part(f"side_{k + 1}", nm + " (derecho)", "fuselage", qty=2, mirror=True, name_mirror=nm + " (izquierdo)",
                 where=f"Costados del {'power pod' if pod else 'fuselaje'}, de X = {a:.0f} a {b:.0f} mm desde el morro (vista por dentro).",
                 how="Las líneas grises marcan dónde van el piso, el techo y las cuadernas; las ranuras son para sus lengüetas.")
        P = [[x, z - zmin] for x, z in zip(Xk, bk)] + [[x, z - zmin] for x, z in zip(Xk[::-1], tk[::-1])]
        p.add("cut", P, closed=True)
        p.add("ref", [[x, z - zmin + tf] for x, z in zip(Xk, bk)], name="piso")
        tref = [[x, z - zmin - tf] for x, z in zip(Xk, tk) if not (mode == "saddle" and Xw0 <= x <= Xw1)]
        if len(tref) >= 2:
            p.add("ref", tref, name="techo")
        for fname, xf in formers:
            if a + 1 < xf + tf / 2 < b - 1:
                zt, zb = float(np.interp(xf, X, top)), float(np.interp(xf, X, bot))
                p.add("ref", [[xf, zb - zmin + tf], [xf, zt - zmin - tf]], name=fname)
                if xf > 0.5:
                    zc = (zt + zb) / 2 - zmin
                    th = tab_h(zt - zb - 2 * tf)
                    p.add("cut", _rect(xf - 0.2, zc - th / 2 - 0.2, xf + tf + 0.2, zc + th / 2 + 0.2), closed=True, hole=True)
        if mode == "slot" and a < Xw0 and Xw1 < b:
            p.add("cut", [[x, z - zmin] for x, z in Qw], closed=True, hole=True)
            p.text(0.5 * (Xw0 + Xw1), float(np.interp(0.5 * (Xw0 + Xw1), Xs, 0.5 * (zuw + zlw))) - zmin, "ranura del ala", 3)
        if not pod and a < F.xte < b:
            p.add("score", [[F.xte, float(np.interp(F.xte, X, bot)) - zmin], [F.xte, float(np.interp(F.xte, X, top)) - zmin]])
            p.text(F.xte + 4, float(np.interp(F.xte, X, top)) - zmin - 8, "dobla un poco hacia dentro", 2.6, 90)
        if k > 0:
            p.text(a + 6, (np.interp(a, X, top) + np.interp(a, X, bot)) / 2 - zmin, "unión", 3, 90)
        p.glue_mm = 2 * (b - a)
        p.label()
        out.append(p)
    # piso y techo (planta, entre los laterales)
    def plan_piece(pid, name, a, b, where, how=""):
        Xk = np.array(sorted(set([a, b] + [x for x in X if a < x < b])))
        hw = np.array([max(half(x) - tf, 3.0) for x in Xk])
        p = Part(pid, name, "fuselage", qty=1, where=where, how=how or "Pégalo entre los dos laterales, sobre las líneas grises.")
        p.x0 = a                                          # origen de su trazado en el avión (radio_build)
        p.add("cut", [[x - a, -h_] for x, h_ in zip(Xk, hw)] + [[x - a, h_] for x, h_ in zip(Xk[::-1], hw[::-1])], closed=True)
        p.glue_mm = 2 * (b - a)
        return p, Xk, hw
    sp_floor = _split_points(Lf, usable, avoid, offset=70.0)
    gaps_floor = [(Xw0, Xw1)] if mode == "bottom" else []
    gaps_top = [(Xw0, Xw1)] if mode == "saddle" else []
    ht = f["hatch"]
    hatch = (ht["x0"], ht["x0"] + ht["len"]) if ht["on"] else None

    def intervals(L0, L1, gaps, splits):
        iv = [(L0, L1)]
        for g0, g1 in gaps:
            nv = []
            for a, b in iv:
                if g1 <= a or g0 >= b:
                    nv.append((a, b))
                else:
                    if g0 - a > 10:
                        nv.append((a, g0))
                    if b - g1 > 10:
                        nv.append((g1, b))
            iv = nv
        res = []
        for a, b in iv:
            cuts = [a] + [s for s in splits if a + 20 < s < b - 20] + [b]
            res += [(cuts[j], cuts[j + 1]) for j in range(len(cuts) - 1)]
        return res
    fl = intervals(0.0, Lf, gaps_floor, sp_floor)
    for j, (a, b) in enumerate(fl):
        p, _, _ = plan_piece(f"floor_{j + 1}", "Piso" + (f" {j + 1}" if len(fl) > 1 else ""), a, b,
                             f"Fondo del {'pod' if pod else 'fuselaje'}, de X = {a:.0f} a {b:.0f} mm.")
        p.label()
        out.append(p)
    top_gaps = list(gaps_top)
    top_splits = list(sp_floor)
    if hatch:
        top_splits += [hatch[0], hatch[1]]
    tp = intervals(0.0, Lf, top_gaps, sorted(set(top_splits)))
    is_hs = [bool(hatch) and a >= hatch[0] - 1 and b <= hatch[1] + 1 for a, b in tp]
    n_roof = sum(1 for h_ in is_hs if not h_)
    k_roof = 0
    for j, (a, b) in enumerate(tp):
        is_h = is_hs[j]
        if not is_h:
            k_roof += 1                                   # (numeración seguida: la tapa de batería no cuenta)
        nm = "Tapa de batería (quitable)" if is_h else ("Techo" + (f" {k_roof}" if n_roof > 1 else ""))
        p, _, _ = plan_piece(f"top_{j + 1}", nm, a, b, f"Techo del {'pod' if pod else 'fuselaje'}, de X = {a:.0f} a {b:.0f} mm.",
                             "Tapa quitable: sujétala con imanes o cinta (no la pegues)." if is_h else "")
        if is_h:
            p.glue_mm = 0
        p.label()
        out.append(p)
    # cuadernas con lengüetas
    for j, (fname, xf) in enumerate(formers):
        hw = max(half(xf) - tf, 5.0)
        zt, zb = float(np.interp(xf, X, top)), float(np.interp(xf, X, bot))
        hh = max(zt - zb - 2 * tf, 8.0)
        fire = j == 0
        p = Part(f"former_{j + 1}", fname + (" (2 capas)" if fire else ""), "former", qty=2 if fire else 1,
                 where=("Delante del todo, entre los laterales, el piso y el techo." if fire else f"De pie a X = {xf:.0f} mm, entre el piso y el techo."),
                 how=("Pega las dos capas juntas (o usa contrachapado de 3 mm); los 4 agujeros pequeños son para los tornillos del motor."
                      if fire else "Mete sus lengüetas en las ranuras de los laterales."))
        p.x0 = (xf, zb + tf)
        th = tab_h(hh)
        if fire:
            P = _rect(-hw, 0, hw, hh)
        else:
            c0, c1 = hh / 2 - th / 2, hh / 2 + th / 2
            P = [[-hw, 0], [hw, 0], [hw, c0], [hw + tf, c0], [hw + tf, c1], [hw, c1], [hw, hh], [-hw, hh], [-hw, c1], [-hw - tf, c1],
                 [-hw - tf, c0], [-hw, c0]]
        p.add("cut", P, closed=True)
        if fire:
            pat = f["firewall"]["pattern"]
            A_, B_ = (float(v) for v in pat.split("x"))
            cy = hh / 2
            for hx, hy in ((A_ / 2, 0), (-A_ / 2, 0), (0, B_ / 2), (0, -B_ / 2)):
                if abs(hx) + 2 < hw and 2 < cy + hy < hh - 2:
                    p.add("cut", _circle(hx, cy + hy, 1.6, 16), closed=True, hole=True)
            sh = f["firewall"]["shaft"]
            if sh > 0 and sh / 2 + 2 < min(hw, hh / 2):
                p.add("cut", _circle(0, cy, sh / 2 + 0.5, 24), closed=True, hole=True)
            p.text(0, hh - 4, f"motor {pat}", 2.6)
        elif hw > 20 and hh > 30 and not (pod and "trasera" in fname):
            p.add("cut", _rect(-hw + 9, 9, hw - 9, hh - 9), closed=True, hole=True)
        if pod and "trasera" in fname:
            ctx["pod_rear"] = p
        p.glue_mm = 2 * (2 * hw + hh)
        p.label(at=(0, hh * 0.25) if fire else (0, hh * 0.5) if not (hw > 20 and hh > 30) else (0, 4.5), size=None)
        out.append(p)
    # llaves de los cortes de plancha
    for k, xs in enumerate(sp_side):
        hh = float(np.interp(xs, X, top) - np.interp(xs, X, bot)) - 2 * tf - 1
        q = Part(f"side_key_{k + 1}", f"Llave del lateral {k + 1}", "key", qty=2,
                 where=f"Por dentro de cada lateral, centrada en la unión de X = {xs:.0f} mm.", how="Pégala mitad a cada lado de la unión.")
        q.add("cut", _rect(0, 0, 60, max(hh, 8)), closed=True)
        q.add("ref", [[30, 0], [30, max(hh, 8)]], name="unión")
        q.glue_mm = 120
        q.label()
        out.append(q)
    for k, xs in enumerate([s for s in sp_floor if 20 < s < Lf - 20]):
        ww = 2 * max(half(xs) - tf, 3.0) - 2
        q = Part(f"floor_key_{k + 1}", f"Llave del piso {k + 1}", "key", qty=1,
                 where=f"Por dentro, sobre el piso, centrada en la unión de X = {xs:.0f} mm.", how="Pégala mitad a cada lado de la unión.")
        q.add("cut", _rect(0, 0, 60, max(ww, 8)), closed=True)
        q.add("ref", [[30, 0], [30, max(ww, 8)]], name="unión")
        q.glue_mm = 120
        q.label()
        out.append(q)
    info = {"mode": mode, "length": Lf, "tail_w": 2 * half(Lf), "zmin": zmin}
    return out, info


def boom_parts(d, foam, ctx, Lp):
    """Viga de cola del power pod: caja cuadrada de espuma (4 caras + solapa) o tubo de carbono comprado."""
    w, h, v, f = d["wing"], d["htail"], d["vtail"], d["fuselage"]
    tf = foam["thickness"]
    x0 = w["x"] + 0.25 * w["root_chord"]
    x1 = max(h["x"] + h["root_chord"] if h["on"] else 0, v["x"] + v["root_chord"] if v["on"] else 0, f["length"])
    x1 = (d.get("_tail") or {}).get("x1", x1)        # (cola nueva: la viga acaba delante de la bisagra)
    Lb = x1 - x0
    out = []
    usable = max(foam["sheet"]) - 2 * MARGIN
    if foam["spar"] == "carbon":
        dd = 10 if w["span"] >= 1000 else 8
        ctx["buy"].append(f"Tubo de carbono Ø{dd} mm × {Lb:.0f} mm (viga de cola)")
        rp = ctx.get("pod_rear")
        if rp is not None:
            lo, hi = rp.bbox()
            rp.add("cut", _circle(0, (lo[1] + hi[1]) / 2 + 0.25 * (hi[1] - lo[1]), dd / 2 + 0.3, 24), closed=True, hole=True)
        q = Part("tail_mount", "Soporte de cola", "boom", qty=1, where="Al final del tubo: sobre él se pegan el estabilizador y la deriva.",
                 how="Pégalo encima del tubo (cola caliente + cinta); la línea gris es el eje del tubo.")
        q.add("cut", _rect(0, 0, 90, 40), closed=True)
        q.add("ref", [[0, 20], [90, 20]], name="eje del tubo")
        q.label()
        out.append(q)
        return out, {"boom": "carbon", "d": dd, "length": Lb}
    b = min(max(0.3 * f["height"], 16.0), 30.0)
    flap = 0.6 * b
    widths = [b, b, b, b, flap]
    total = sum(widths)
    rp = ctx.get("pod_rear")
    if rp is not None:
        lo, hi = rp.bbox()
        cy = (lo[1] + hi[1]) / 2
        rp.add("cut", _rect(-b / 2 - 0.4, cy - b / 2 - 0.4, b / 2 + 0.4, cy + b / 2 + 0.4), closed=True, hole=True)
    cuts = [0.0] + _split_points(Lb, usable) + [Lb]
    for k in range(len(cuts) - 1):
        a, c = cuts[k], cuts[k + 1]
        ln = c - a
        q = Part(f"boom_{k + 1}", "Viga de cola" + (f" {k + 1}" if len(cuts) > 2 else ""), "boom", qty=1, grain=True,
                 where=f"De X = {x0 + a:.0f} a {x0 + c:.0f} mm: entra en el pod por la cuaderna trasera y llega a la cola.",
                 how="Marca las 4 líneas azules, dobla 90° cada una formando una caja cuadrada y pega la solapa.")
        q.add("cut", _rect(0, 0, ln, total), closed=True)
        acc = 0.0
        for wd in widths[:-1]:
            acc += wd
            q.add("score", [[0, acc], [ln, acc]])
        q.text(ln / 2, total - flap / 2, "solapa (va pegada)", min(3, 0.4 * flap))
        q.glue_mm = ln
        q.label(at=(ln / 2, 1.5 * b))
        out.append(q)
    for k, xs in enumerate(cuts[1:-1]):
        q = Part(f"boom_key_{k + 1}", f"Tapón de unión de la viga {k + 1}", "key", qty=2,
                 where=f"Dentro de la viga, centrado en la unión de X = {x0 + xs:.0f} mm (dos capas).", how="Pega las dos capas y mételas mitad en cada tramo.")
        q.add("cut", _rect(0, 0, 80, b - 2 * tf - 0.6), closed=True)
        q.label()
        out.append(q)
    return out, {"boom": "foam", "side": b, "length": Lb}


# ----------------------------------------------------------------------------------------------------------- ala volante: extras
def fw_parts(d, wc, foam, ctx):
    out = []
    tf = foam["thickness"]
    W = d["winglets"]
    if W["on"]:
        crf, ctf, H, sw = W["root_chord"], W["tip_chord"], W["height"], W["sweep"]
        hd = (2 * tf + 2) if foam["wing_method"] != "ft_fold" else max(wc.thickness_mm(wc.L), 2 * tf) + 2
        p = Part("winglet", "Deriva derecha", "winglet", qty=2, mirror=True, name_mirror="Deriva izquierda",
                 where="De pie en la punta de cada semiala, con el borde de fuga alineado con el del ala.",
                 how="Placa plana; la franja de abajo tapa el canto de la punta. Pégala a 90° y refuérzala con cinta.")
        p.add("cut", [[0, -hd], [crf, -hd], [crf, 0], [sw + ctf, H], [sw, H], [0, 0]], closed=True)
        p.add("ref", [[0, 0], [crf, 0]], name="extradós")
        p.text(crf / 2, -hd / 2, "tapa la punta", min(3, 0.4 * hd))
        p.glue_mm = 2 * crf
        p.label(at=(0.3 * crf + 0.35 * sw, 0.4 * H))
        out.append(p)
    P = d["pod"]
    if P["on"]:
        Lp, Wp, Hp = P["length"], P["width"], P["height"]
        p = Part("pod_box", "Cápsula de batería (caja)", "pod", qty=1, grain=True,
                 where=f"Encima del centro del ala, de X = {P['x']:.0f} a {P['x'] + Lp:.0f} mm (delante del borde de ataque si sobresale).",
                 how="Marca las dos líneas azules y dóblala en U (la franja del centro es el techo). Sujétala con cinta o imanes: es la tapa.")
        p.add("cut", _rect(0, 0, Lp, 2 * Hp + Wp), closed=True)
        for yv in (Hp, Hp + Wp):
            p.add("score", [[0, yv], [Lp, yv]])
        p.text(Lp / 2, Hp + Wp / 2 - 6, "techo", 3)
        p.label(at=(Lp / 2, Hp / 2))
        p.glue_mm = 2 * Lp
        out.append(p)
        q = Part("pod_cap", "Tapa delantera / trasera de la cápsula", "pod", qty=2,
                 where="Cierra la cápsula por delante y por detrás.", how="Pégala dentro de la U.")
        q.add("cut", _rect(0, 0, Wp - 2 * tf, Hp - tf), closed=True)
        q.label()
        q.glue_mm = 2 * Wp
        out.append(q)
    mo = d["motor"]
    if mo["mount"] == "pusher":
        Xn = wc.notch[0] if wc.notch else d["wing"]["x"] + mo["x_frac"] * d["wing"]["root_chord"]
        s = 40.0
        Lpp = min(110.0, max(60.0, Xn - (P["x"] + P["length"] if P["on"] else d["wing"]["x"]) + 40))
        p = Part("power_pod", "Power pod (soporte del motor)", "pod", qty=1, grain=True,
                 where=f"Encima del centro del ala, con el cortafuegos justo en el borde del hueco de la hélice (X = {Xn:.0f} mm).",
                 how="U de espuma (pliegue A en los laterales): dobla por las líneas azules, pega el cortafuegos detrás y refuérzalo con cinta de embalar.")
        p.add("cut", _rect(0, 0, Lpp, 3 * s), closed=True)
        for yv in (s, 2 * s):
            p.add("score", [[0, yv], [Lpp, yv]])
        p.text(Lpp / 2, 1.5 * s - 8, "fondo", 3)
        p.label(at=(Lpp / 2, 0.5 * s))
        p.glue_mm = 2 * Lpp
        out.append(p)
        q = Part("pp_firewall", "Cortafuegos del power pod (2 capas)", "former", qty=2,
                 where="Detrás del power pod (motor empujador: la hélice mira hacia atrás).",
                 how="Pega las dos capas (o usa contrachapado de 3 mm); atornilla el motor en los agujeros.")
        q.add("cut", _rect(-s / 2, 0, s / 2, s), closed=True)
        A_, B_ = (float(v) for v in mo["pattern"].split("x"))
        for hx, hy in ((A_ / 2, 0), (-A_ / 2, 0), (0, B_ / 2), (0, -B_ / 2)):
            if abs(hx) + 2 < s / 2 and abs(hy) + 2 < s / 2:
                q.add("cut", _circle(hx, s / 2 + hy, 1.6, 16), closed=True, hole=True)
        if mo["shaft"] > 0:
            q.add("cut", _circle(0, s / 2, mo["shaft"] / 2 + 0.5, 24), closed=True, hole=True)
        q.label(at=(0, s * 0.15), size=2.4)
        q.glue_mm = 4 * s
        out.append(q)
    return out


# ----------------------------------------------------------------------------------------------------------- acomodo en planchas
def _instances(parts):
    inst = []
    for p in parts:
        lo, hi = p.bbox()
        for k in range(p.qty):
            inst.append({"part": p, "copy": k + 1, "mirror": bool(p.mirror and k % 2 == 1), "w": float(hi[0] - lo[0]),
                         "h": float(hi[1] - lo[1]), "lo": lo})
    return inst


def _pack(items, W, H, long_axis, mode, pref):
    """Estantes (FFDH, «primer estante que sirva» en todas las planchas abiertas) con giro de 90°.
    mode 'rows' = estantes horizontales; 'cols' = columnas (el mismo algoritmo sobre la plancha traspuesta).
    Las piezas con pliegues (grain) se giran para que sus pliegues (x local) queden paralelos al lado largo de la plancha."""
    need = long_axis == "y"                              # giro que necesita una pieza con pliegues en la plancha real
    if mode == "cols":
        res = _pack_rows([dict(it, need=(not need) if it["part"].grain else None) for it in items], H, W, pref)
        if res is None:
            return None
        return [[{"it": pl["it"], "rot": not pl["rot"], "x": pl["y"], "y": pl["x"]} for pl in sh] for sh in res]
    return _pack_rows([dict(it, need=need if it["part"].grain else None) for it in items], W, H, pref)


def _pack_rows(items, W, H, pref):
    uw, uh = W - 2 * MARGIN, H - 2 * MARGIN
    orient = []
    for it in items:
        w, h = it["w"], it["h"]
        opts = []
        for rot in (False, True):
            ww, hh = (h, w) if rot else (w, h)
            if ww <= uw + 1e-6 and hh <= uh + 1e-6:
                opts.append((rot, ww, hh))
        if not opts:
            return None
        if it["need"] is not None:
            want = [o for o in opts if o[0] == it["need"]]
            if want:
                opts = want
        if pref == "flat":
            opts.sort(key=lambda o: o[2])
        else:
            opts.sort(key=lambda o: -o[2])
        orient.append((it, opts[0]))
    orient.sort(key=lambda t: (-t[1][2], -t[1][1]))
    sheets = []                                          # [{'shelves': [[y0, h, xcur]], 'ycur': y}]
    placed = []
    for it, (rot, w, h) in orient:
        done = False
        for si, sh in enumerate(sheets):
            for shelf in sh["shelves"]:
                if h <= shelf[1] + 1e-6 and shelf[2] + w <= MARGIN + uw + 1e-6:
                    placed.append((si, it, rot, shelf[2], shelf[0]))
                    shelf[2] += w + GAP
                    done = True
                    break
            if done:
                break
            if sh["ycur"] + h <= MARGIN + uh + 1e-6:
                sh["shelves"].append([sh["ycur"], h, MARGIN + w + GAP])
                placed.append((si, it, rot, MARGIN, sh["ycur"]))
                sh["ycur"] += h + GAP
                done = True
                break
        if not done:
            sheets.append({"shelves": [[MARGIN, h, MARGIN + w + GAP]], "ycur": MARGIN + h + GAP})
            placed.append((len(sheets) - 1, it, rot, MARGIN, MARGIN))
    out = [[] for _ in sheets]
    for si, it, rot, x, y in placed:
        out[si].append({"it": it, "rot": rot, "x": x, "y": y})
    return out


def _rot_pts(P, w, h, rot, mir):
    """Puntos locales (caja [0,w]×[0,h]) → espejo (copia izquierda) y giro de 0/90/180/270° (caja girada desde (0, 0))."""
    P = np.asarray(P, float).reshape(-1, 2)
    u, v = P[:, 0].copy(), P[:, 1].copy()
    if mir:
        u = w - u
    r = int(rot) % 360
    if r == 90:
        u, v = h - v, u
    elif r == 180:
        u, v = w - u, h - v
    elif r == 270:
        u, v = v, w - u
    return np.c_[u, v]


def _transform(it, rot, x, y):
    """Trazos de una copia de la pieza en coordenadas de la plancha (espejo para la copia izquierda, giro, traslación)."""
    p, lo, w, h = it["part"], it["lo"], it["w"], it["h"]
    mir = it["mirror"]
    rot = (90 if rot is True else 0 if rot is False else int(rot)) % 360
    paths = []
    for q in p.paths:
        R = _rot_pts(np.asarray(q["pts"], float) - lo, w, h, rot, mir)
        nq = dict(q, pts=[[round(float(a) + x, 3), round(float(b) + y, 3)] for a, b in R])
        if q["type"] == "text":
            ang0 = q.get("angle", 0.0) + rot
            ang = ang0
            while ang > 90.0:
                ang -= 180.0
            while ang <= -90.0:
                ang += 180.0
            nq["angle"] = round(ang, 2)
            if "lc" in q:                       # etiqueta: si el texto se da la vuelta (180°), el bloque entero también
                L = _rot_pts(np.asarray([q["lc"]], float) - lo, w, h, rot, mir)[0] + [x, y]
                nq["lc"] = [round(float(L[0]), 3), round(float(L[1]), 3)]
                if round((ang0 - ang) / 180.0) % 2 == 1:
                    P0 = np.asarray(nq["pts"][0])
                    nq["pts"] = [[round(float(2 * L[0] - P0[0]), 3), round(float(2 * L[1] - P0[1]), 3)]]
            if mir and q.get("role") == "name":
                nq["text"] = p.name_mirror
        paths.append(nq)
    return paths


RAST = 2.5                     # mm por celda del anidado


def _raster(P, w, h):
    """Celdas (filas = y, columnas = x) que toca el polígono P (caja [0,w]×[0,h]): centros dentro + celdas de su borde."""
    nx, ny = max(1, int(math.ceil(w / RAST - 1e-9))), max(1, int(math.ceil(h / RAST - 1e-9)))
    M = np.zeros((ny, nx), bool)
    xc = (np.arange(nx) + 0.5) * RAST
    A, B = P, np.roll(P, -1, 0)
    for j in range(ny):
        yc = (j + 0.5) * RAST
        cond = (A[:, 1] > yc) != (B[:, 1] > yc)
        if not cond.any():
            continue
        xi = np.sort(A[cond, 0] + (yc - A[cond, 1]) * (B[cond, 0] - A[cond, 0]) / (B[cond, 1] - A[cond, 1]))
        for a, b in zip(xi[0::2], xi[1::2]):
            M[j, (xc >= a) & (xc <= b)] = True
    Q = np.vstack([P, P[:1]])
    A, B = Q[:-1], Q[1:]
    n = np.maximum(1, (np.hypot(*(B - A).T) / (RAST / 3)).astype(int))
    e = np.repeat(np.arange(len(A)), n + 1)
    off = np.r_[0, np.cumsum(n + 1)[:-1]]
    t = (np.arange(int((n + 1).sum())) - np.repeat(off, n + 1)) / np.repeat(n, n + 1)
    S = A[e] + (B[e] - A[e]) * t[:, None]
    M[np.clip((S[:, 1] / RAST).astype(int), 0, ny - 1), np.clip((S[:, 0] / RAST).astype(int), 0, nx - 1)] = True
    return M


def _dilate(M, D):
    """Dilatación cuadrada de D celdas (máximo separable, sin scipy)."""
    out = np.pad(M, D)
    for ax in (0, 1):
        acc = out.copy()
        for k in range(1, D + 1):
            acc |= np.roll(out, k, ax) | np.roll(out, -k, ax)
        out = acc
    return out


def _fast_len(n):
    """Menor m ≥ n con factores 2, 3 y 5 (la FFT va mucho más rápida)."""
    m = n
    while True:
        k = m
        for f in (2, 3, 5):
            while k % f == 0:
                k //= f
        if k == 1:
            return m
        m += 1


def _fft_shape(ny, nx):
    return _fast_len(2 * ny), _fast_len(2 * nx)


def _free_positions(occ, core, focc=None, fcore=None):
    """Posiciones (fila, col) de la esquina de `core` donde no toca nada ocupado (correlación con FFT de numpy).
    focc / fcore: transformadas ya hechas con el tamaño fijo (2·ny, 2·nx) (se reutilizan entre piezas y giros)."""
    ny, nx = occ.shape
    ky, kx = core.shape
    if not occ.any():
        return np.argwhere(np.ones((ny - ky + 1, nx - kx + 1), bool))
    sy, sx = _fft_shape(ny, nx)
    if focc is None:
        focc = np.fft.rfft2(occ.astype(np.float32), (sy, sx))
    if fcore is None:
        fcore = np.fft.rfft2(core[::-1, ::-1].astype(np.float32), (sy, sx))
    conv = np.fft.irfft2(focc * fcore, (sy, sx))[ky - 1:ny, kx - 1:nx]
    return np.argwhere(conv < 0.5)


def _nest(items, W, H, long_axis, order="area", cache=None):
    """Anidado por celdas: cada pieza (contorno real, con sus giros permitidos) va a la posición libre más baja y a la izquierda de la
    primera plancha donde cabe; separación entre piezas ≥ GAP. La posición libre se busca con una correlación por FFT."""
    cache = {} if cache is None else cache
    uw, uh = W - 2 * MARGIN, H - 2 * MARGIN
    nx, ny = int(uw // RAST), int(uh // RAST)
    D = int(math.ceil(GAP / RAST))
    need = long_axis == "y"
    prep = []
    for it in items:
        o = np.asarray(it["part"].outline(), float) - it["lo"]
        rots = [0, 90, 180, 270]
        if it["part"].grain:
            want = [90, 270] if need else [0, 180]
            if any(((it["h"] if r % 180 else it["w"]) <= nx * RAST and (it["w"] if r % 180 else it["h"]) <= ny * RAST) for r in want):
                rots = want
        opts = []
        for r in rots:
            ww, hh = (it["h"], it["w"]) if r % 180 else (it["w"], it["h"])
            if ww > nx * RAST + 1e-6 or hh > ny * RAST + 1e-6:
                continue
            key = (id(it["part"]), r, it["mirror"])
            if key not in cache:
                core = _raster(_rot_pts(o, it["w"], it["h"], r, it["mirror"]), ww, hh)
                cache[key] = (core, _dilate(core, D))
            core, dil = cache[key]
            if core.shape[0] > ny or core.shape[1] > nx:
                continue
            opts.append((r, core, dil))
        if not opts:
            return None
        area = abs(_area(o))
        prep.append((it, opts, area))
    if order == "area":
        prep.sort(key=lambda t: -t[2])
    else:
        prep.sort(key=lambda t: -max(t[0]["w"], t[0]["h"]))
    sheets = []                                   # [ocupación (ny, nx) bool]
    focc = []                                     # su transformada (None = hay que rehacerla)
    placed = []
    fkey = ("fft", ny, nx)
    never = set()                                 # (plancha, contorno) sin sitio: la ocupación sólo crece, así que no lo habrá después
    for it, opts, _ in prep:
        done = False
        for si, occ in enumerate(sheets + [None]):
            if occ is None:
                occ = np.zeros((ny, nx), bool)
                sheets.append(occ)
                focc.append(None)
            if occ.any() and focc[si] is None:
                focc[si] = np.fft.rfft2(occ.astype(np.float32), _fft_shape(ny, nx))
            best = None
            for r, core, dil in opts:
                ky, kx = core.shape
                if (si, id(core)) in never or core.sum() > occ.size - occ.sum():
                    continue
                ck = (fkey, id(core))
                if occ.any() and ck not in cache:
                    cache[ck] = np.fft.rfft2(core[::-1, ::-1].astype(np.float32), _fft_shape(ny, nx))
                free = _free_positions(occ, core, focc[si], cache.get(ck) if occ.any() else None)
                if not len(free):
                    never.add((si, id(core)))
                    continue
                k = int(np.lexsort((free[:, 1], free[:, 0] + ky))[0])
                iy, ix = (int(v) for v in free[k])
                sc = (iy + ky, ix)
                if best is None or sc < best[0]:
                    best = (sc, r, iy, ix, core, dil)
            if best is None:
                continue
            _, r, iy, ix, core, dil = best
            ky, kx = dil.shape
            y0, x0 = iy - D, ix - D
            sy0, sx0 = max(y0, 0), max(x0, 0)
            sy1, sx1 = min(y0 + ky, ny), min(x0 + kx, nx)
            occ[sy0:sy1, sx0:sx1] |= dil[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0]
            focc[si] = None
            placed.append((si, it, r, MARGIN + ix * RAST, MARGIN + iy * RAST))
            done = True
            break
        if not done:
            return None
    out = [[] for _ in sheets]
    for si, it, r, x, y in placed:
        out[si].append({"it": it, "rot": r, "x": x, "y": y})
    return [s for s in out if s]


def layout(parts, foam, ctx):
    W, H = foam["sheet"]
    long_axis = "y" if H >= W else "x"
    fit, unfit = [], []
    for it in _instances(parts):
        w, h = it["w"], it["h"]
        if (w <= W - 2 * MARGIN and h <= H - 2 * MARGIN) or (h <= W - 2 * MARGIN and w <= H - 2 * MARGIN):
            fit.append(it)
        else:
            unfit.append(it)
    for it in unfit:
        if it["copy"] == 1:
            ctx["warn"]("bad", f"«{it['part'].name}» ({it['w']:.0f}×{it['h']:.0f} mm) no cabe en la plancha ni partida: va aparte, en una plancha "
                               "más grande (o une dos planchas con cinta), o elige una plancha mayor.")
    best = None
    for mode in ("rows", "cols"):
        for pref in ("flat", "tall"):
            res = _pack(fit, W, H, long_axis, mode, pref)
            if res is None:
                continue
            score = (len(res), 0, sum(max((pl["y"] + (pl["it"]["w"] if pl["rot"] else pl["it"]["h"])) for pl in sh) for sh in res[-1:]))
            if best is None or score < best[0]:
                best = (score, res, "estantes")
    # anidado por el contorno real: sólo si ahorra planchas (las piezas en flecha o en V desperdician mucho con estantes)
    rcache = {}
    least = math.ceil(sum(abs(_area(it["part"].outline())) for it in fit) / ((W - 2 * MARGIN) * (H - 2 * MARGIN))) if fit else 0
    for order in ("area", "long"):
        if best is not None and best[0][0] <= least:            # ya está en el mínimo posible de planchas: el anidado no puede ahorrar
            break
        res = _nest(fit, W, H, long_axis, order, rcache) if fit else None
        if res is None:
            continue
        score = (len(res), 1, 0)
        if best is None or score < best[0]:
            best = (score, res, "anidado")
    ctx["packing"] = best[2] if best else None
    groups = [(sh, W, H, False) for sh in (best[1] if best else [])]
    for it in unfit:              # cada pieza que no cabe va en una plancha especial más grande («over»): así no desaparece de los planos
        opts = []
        for rot in (0, 90):
            ww, hh = (it["h"], it["w"]) if rot else (it["w"], it["h"])
            SW, SH = float(max(W, math.ceil(ww + 2 * MARGIN))), float(max(H, math.ceil(hh + 2 * MARGIN)))
            grain_ok = (SW >= SH) if rot == 0 else (SH >= SW)       # pliegues (x local) a lo largo del lado largo
            opts.append(((not grain_ok) if it["part"].grain else False, SW * SH, rot, SW, SH))
        bad_grain, _, rot, SW, SH = min(opts)
        if bad_grain and it["copy"] == 1:
            ctx["warn"]("info", f"«{it['part'].name}» sólo cabe girado en su plancha especial: sus pliegues no quedan paralelos al lado largo.")
        groups.append(([{"it": it, "rot": rot, "x": MARGIN, "y": MARGIN}], SW, SH, True))
    sheets = []
    for si, (sh, SW, SH, over) in enumerate(groups):
        parts_out = []
        for pl in sh:
            it = pl["it"]
            p = it["part"]
            rot = (90 if pl["rot"] is True else 0 if pl["rot"] is False else int(pl["rot"])) % 360
            pl["rot"] = rot
            paths = _transform(it, rot, pl["x"], pl["y"])
            pts = np.asarray([q for pp in paths if pp["type"] != "text" for q in pp["pts"]], float)
            lo, hi = pts.min(0), pts.max(0)
            parts_out.append({"id": p.id, "num": p.num, "name": p.name_mirror if it["mirror"] else p.name, "qty": p.qty, "mirror": it["mirror"],
                              "copy": it["copy"], "group": p.group, "rotated": bool(pl["rot"]), "rotation": pl["rot"], "foam": p.foam,
                              "paths": paths,
                              "bbox": [[round(float(lo[0]), 2), round(float(lo[1]), 2)], [round(float(hi[0]), 2), round(float(hi[1]), 2)]],
                              "area_mm2": round(p.area(), 1)})
            p.__dict__.setdefault("sheets", []).append(si + 1)
        sheets.append({"index": si + 1, "w": SW, "h": SH, "parts": parts_out})
        if over:
            sheets[-1]["over"] = True
    return sheets


# ----------------------------------------------------------------------------------------------------------- planos completos
def _ctx():
    warns = []

    def warn(lvl, msg):
        if not any(w["msg"] == msg for w in warns):
            warns.append({"lvl": lvl, "msg": msg})
    return {"warn": warn, "warns": warns, "buy": [], "dev": []}


def design_and_foam(raw):
    if not isinstance(raw, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    from mech3d import radio_links                   # servos puestos solos: siguen al avión de espuma (y, si el diseño aún no los trae, se ponen)
    raw = radio_links.resolve(raw, "foamboard")
    d = fw.en_espuma(ac.normalize_design(raw), raw)      # (ala volante: la caja de la batería, en el sitio de la espuma)
    if raw.get("foam"):                              # clásicos con las técnicas nuevas: la cola, en su sitio de verdad y con los timones libres
        from mech3d import foam_tail
        d = foam_tail.seat(d, foam_params(raw))
    if d.get("radio"):                               # servos y mandos: su hueco, en el mismo sitio aunque el mando sea más corto en espuma
        d = radio_links.foam_at(d, foam_params(raw))
    foam = foam_params(raw)
    if ac._twin().y(d):                              # dos cuerpos: ala de pieles con sus tubos y fuselajes de caja
        from mech3d import foam_twin
        foam = foam_twin.params(d, foam, raw)
    d["_kit"] = dict({k: v for k, v in raw.items() if k not in ("name", "paint")}, assist={k: v for k, v in (raw.get("assist") or {}).items() if k in ("type", "mio", "v")})      # (el diseño tal como viene, para aircraft_equilibrio.py)
    return d, foam


def plans(raw):
    """Planos completos (dict). raw = diseño tal cual llega a la API (con «build» y «foam»)."""
    d, foam = design_and_foam(raw)
    key = hashlib.sha1(json.dumps([d, foam], sort_keys=True).encode()).hexdigest()[:16]
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    res = _plans(d, foam)
    if d.get("radio"):
        from mech3d import radio_build
        res = radio_build.foam_texts(d, foam, res)
    res["hash"] = key
    with _cache_lock:
        _cache[key] = res
        while len(_cache) > 12:
            _cache.popitem(last=False)
    return res


def plans_json(raw):
    """plans() ya serializado (la API lo devuelve tal cual: más rápido que el codificador de FastAPI)."""
    pl = plans(raw)
    return json.dumps({**pl, "print_layout": pdf_layout(pl, pl["foam"]["page"])},
                      ensure_ascii=False, separators=(",", ":"))


def _plans(d, foam):
    if ac.is_v3(d):
        return _plans_v3(d, foam)
    ctx = _ctx()
    tf = foam["thickness"]
    wc = WingCtx(d, foam)
    if foam.get("wing_tech"):
        from mech3d import foam_wing
        foam = dict(foam, wing_method=foam_wing.setup_classic(wc, d, foam).foam["wing_method"])
    isfw = wc.isfw
    w = d["wing"]
    method = foam["wing_method"]
    for m in wc.cwarns:
        ctx["warn"]("warn", m)
    # avisos de método
    if method == "ft_fold" and not wc.tech:
        for y, nm in ((0.0, "raíz"), (wc.L, "punta")):
            T = wc.thickness_mm(y)
            if T < 2 * tf + 2:
                ctx["warn"]("bad", f"El perfil es demasiado fino para un ala plegada en la {nm}: {T:.1f} mm < 2·{tf:g} + 2 = {2 * tf + 2:g} mm. "
                                   "Usa KFm (kfm2), una plancha más fina o un perfil más grueso.")
    if method == "flat" and w["span"] >= 700:
        ctx["warn"]("warn", f"Ala de placa plana con {w['span']:.0f} mm de envergadura: sólo es buena idea en modelos pequeños (< 700 mm). Usa ala plegada o KFm.")
    if foam["spar"] == "skewer" and w["span"] > 1000:
        ctx["warn"]("warn", "Con más de 1 m de envergadura, los palitos de brocheta se quedan cortos de rigidez: usa tubo de carbono o larguero de espuma.")
    parts, tramos = wing_parts(wc, ctx)
    finfo = None
    if not isfw:
        parts += tail_parts(d, foam, pod_boom=foam["fuselage_method"] == "pod",
                            tail_w=d["fuselage"]["tail_w"] if d["fuselage"]["on"] and foam["fuselage_method"] == "box" else 0.0)
        if d.get("_tail"):
            from mech3d import foam_tail
            foam_tail.shop(d, foam, ctx)
        if d["fuselage"]["on"]:
            fp, finfo = fuselage_parts(d, wc, foam, ctx, pod=foam["fuselage_method"] == "pod")
            parts += fp
            if foam["fuselage_method"] == "pod":
                bp, binfo = boom_parts(d, foam, ctx, finfo["length"])
                parts += bp
                finfo.update(binfo)
    else:
        parts += fw_parts(d, wc, foam, ctx)
        if foam["fuselage_method"] == "pod" and not d["pod"]["on"]:
            ctx["warn"]("info", "Ala volante: el «power pod» del motor ya va incluido; la cápsula de batería está desactivada.")
    # compras: largueros de carbono / palitos
    if wc.tech:                                      # (sus varillas las apunta foam_wing)
        method = foam["wing_method"] = wc.method
    elif foam["spar"] == "carbon":
        Lh = wc.L - 10
        ctx["buy"].insert(0, f"Tubo de carbono Ø{wc.spar_d:g} mm × {Lh:.0f} mm (×2, uno por semiala)")
    elif foam["spar"] == "skewer":
        ctx["buy"].insert(0, f"Palitos de brocheta Ø3 mm: unos {2 * math.ceil(wc.L / 250) * 2} (dos por ranura, solapados 50 mm)")
    return _finish(d, foam, ctx, wc, parts, tramos, finfo, method)


def _plans_v3(d, foam):
    """Aviones v3 (varias alas, colas en T / V / H…, fuselajes por secciones, góndolas, tren): las piezas las hace mech3d/foam_v3.py."""
    from mech3d import foam_v3
    ctx = _ctx()
    parts, tramos, finfo = foam_v3.build(d, foam, ctx)
    wc = ctx["W"]["wing"]
    return _finish(d, foam, ctx, wc, parts, tramos, finfo, wc.method, v3=foam_v3)


def _finish(d, foam, ctx, wc, parts, tramos, finfo, method, v3=None):
    """Números, etiquetas, acomodo en planchas, peso, notas, materiales y pasos: igual para todos los aviones."""
    w, tf = d["wing"], foam["thickness"]
    if d.get("radio"):                               # servos y mandos: huecos, ranuras de las varillas, cuernos y bandeja
        from mech3d import radio_build
        radio_build.foam_parts(d, foam, ctx, wc, parts, tramos, finfo)
    for i, p in enumerate(parts, start=1):          # nº de pieza = orden de armado (ala, cola, fuselaje): el mismo en planos, lista y pasos
        p.num = i
        if v3 or wc.tech or p.group == "radio":      # (y las costillas de las alas nuevas: si no cabe más, sólo su número)
            p.v3 = True
        p.clip()
        p.place_label()
        if d.get("_tail"):
            p.lo0 = np.array(p.bbox()[0], float)     # (para la vista 3D: foam_tail.body3d)
        p.normalize()
    model = v3._model3d(parts, ctx["extra3d"]) if v3 else None
    sheets = layout(parts, foam, ctx)
    dens = areal_density(foam)
    foam_area = sum(p.area() * p.qty for p in parts if p.foam)
    glue_m = sum(p.glue_mm * p.qty for p in parts) / 1000.0
    m_foam = foam_area / 1e4 * dens
    if foam.get("wing_tech"):                        # el papel y la espuma que se quitan en las alas nuevas
        m_foam -= sum(p.__dict__.get("less_g", 0.0) * p.qty for p in parts if p.foam)
    m_glue = glue_m * GLUE_G_PER_M
    tape_m = _tape_m(d, wc, parts, finfo, ctx.get("W"))
    m_tape = tape_m * TAPE_G_PER_M
    used = sum(pp["area_mm2"] for s in sheets for pp in s["parts"] if pp.get("foam", True))
    sheet_area = foam["sheet"][0] * foam["sheet"][1]
    target = d["mass"]["target_g"]
    ns = len(sheets)
    n_over = sum(1 for s in sheets if s.get("over"))
    n_norm = ns - n_over
    notes = [f"Necesitas {n_norm} plancha{'s' if n_norm != 1 else ''} de {_sheet_name(foam)}"
             + (f" y {n_over} más grande{'s' if n_over != 1 else ''} (piezas que no caben en la normal: mira los avisos)." if n_over else "."),
             f"Peso estimado de la estructura de espuma: {m_foam:.0f} g (+ ~{m_glue:.0f} g de cola caliente, {glue_m:.1f} m de cordón, "
             f"+ ~{m_tape:.0f} g de cinta, {tape_m:.1f} m).",
             f"Densidad usada: {dens:.2f} g/dm² ({material_name(foam)}"
             + (f": {MATERIALS[foam['material']]['note']}" if foam.get("material") in MATERIALS and not foam.get("density") else "")
             + "). Pesa una plancha y divide por su área para afinarlo.",
             f"Aprovechamiento de las planchas: {100 * used / max(sum(s['w'] * s['h'] for s in sheets), 1):.0f} %."]
    norm = [s_ for s_ in sheets if not s_.get("over")]
    if len(norm) >= 2:
        last = sum(pp["area_mm2"] for pp in norm[-1]["parts"]) / (norm[-1]["w"] * norm[-1]["h"])
        if last < 0.35:
            notes.append(f"La plancha {norm[-1]['index']} va casi vacía ({100 * last:.0f} %): sus piezas son pequeñas; puedes cortarlas de los "
                         "retales de las otras planchas.")
    if target > 0:
        rest = target - m_foam - m_glue - m_tape
        notes.append(f"Para el peso objetivo de {target:.0f} g quedan {rest:.0f} g para motor, batería, servos y receptor."
                     if rest > 0 else f"¡Ojo! La espuma ya pesa más que el peso objetivo ({target:.0f} g).")
        if rest < 0:
            ctx["warn"]("warn", f"La estructura de espuma (~{m_foam + m_glue:.0f} g) supera el peso objetivo de {target:.0f} g.")
    if w["twist"] and method == "ft_fold" and not wc.tech:
        notes.append(f"Torsión {w['twist']:g}°: al cerrar el extradós, levanta el borde de fuga de la punta "
                     f"{abs(wc.chord(wc.L) * math.sin(math.radians(w['twist']))):.0f} mm con un calzo.")
    notes.append(f"CG: a {wc.cg_x - w['x']:.0f} mm detrás del borde de ataque en la raíz (línea «CG» del intradós).")
    gparts = []
    for p in parts:
        lo, hi = p.bbox()
        gparts.append({"id": p.id, "num": p.num, "name": p.name, "name_mirror": p.name_mirror, "qty": p.qty, "mirror": p.mirror, "group": p.group,
                       "foam": p.foam, "dims": [round(float(hi[0] - lo[0]), 1), round(float(hi[1] - lo[1]), 1)],
                       "area_mm2": round(p.area(), 1), "where": p.where, "how": p.how, "sheets": sorted(set(p.__dict__.get("sheets", []))),
                       "paths": p.paths, "glue_mm": round(p.glue_mm, 1)})
    nums = {}
    for p in parts:                                  # por grupo y por prefijo del id («id:key_center»…) para citarlos en los pasos
        nums.setdefault(p.group, []).append(p.num)
        for k in range(1, p.id.count("_") + 2):
            nums.setdefault("id:" + "_".join(p.id.split("_")[:k]), []).append(p.num)
    if d.get("_tail"):
        nums["_tail"] = True
    if wc.tech and not v3:
        from mech3d import foam_wing
        nums["_wing"] = foam_wing.step_texts(wc, parts, "Ala")
    mats = materials(d, foam, n_norm, ctx, tramos, glue_m, tape_m)
    if n_over:
        mats.insert(1, f"{n_over} plancha{'s' if n_over != 1 else ''} más grande{'s' if n_over != 1 else ''} (o une dos planchas con cinta) "
                       "para las piezas que no caben")
    summary = {"sheets": ns, "sheets_over": n_over, "sheet": foam["sheet"], "sheet_name": _sheet_name(foam), "thickness": tf, "paper": foam["paper"],
               "foam_area_dm2": round(foam_area / 1e4, 2), "glue_m": round(glue_m, 2), "mass_foam_g": round(m_foam, 1),
               "mass_glue_g": round(m_glue, 1), "tape_m": round(tape_m, 1), "mass_tape_g": round(m_tape, 1),
               "mass_total_g": round(m_foam + m_glue + m_tape, 1), "density_g_dm2": round(dens, 3),
               "material": foam.get("material"), "material_name": material_name(foam),
               "glue_sticks": int(math.ceil(glue_m / STICK_M)) + 1,
               "notes": notes, "buy": ctx["buy"], "materials": mats, "steps": steps(d, foam, finfo, nums, ctx if v3 else None),
               "wing_method": method, "fuselage_method": foam["fuselage_method"], "spar": foam["spar"],
               "wing_tramos": [[round(a, 1), round(b, 1)] for a, b in tramos], "fold": ctx["dev"], "fuselage": finfo,
               "packing": ctx.get("packing"),
               "cg_x": round(wc.cg_x, 1), "cg_from_le": round(wc.cg_x - w["x"], 1)}
    if foam.get("wing_tech"):                        # técnicas nuevas: cuál lleva cada ala y sus números
        from mech3d import foam_wing
        summary.update(foam_wing.summary(ctx.get("W") or {"wing": wc}, parts))
    if v3:
        summary.update(layout=(finfo or {}).get("layout") or ctx["stats"].get("layout"), wing_methods={k: q.method for k, q in ctx["W"].items()},
                       steps_total=len(summary["steps"]))
    if wc.tech and not v3:                           # la vista 3D de las alas nuevas en los clásicos y las alas volantes (los v3 la llevan en model3d)
        from mech3d import foam_wing_use
        model = foam_wing_use.wing3d(wc, parts)
    body = None
    if d.get("_tail"):                               # y el fuselaje y la cola de los clásicos, como salen de los planos
        from mech3d import foam_tail
        body = foam_tail.body3d(d, foam, wc, parts, finfo)
    from mech3d import aircraft_equilibrio as eq
    eq.en_planos(summary, d, foam, wc, parts, [*(model or []), *(body or [])], m_tape, ctx.get("W"))
    return {**({"body3d": body} if body else {}), **({"model3d": model} if v3 else {"wing3d": model} if model else {}), "version": 1, "name": d["name"], "type": d.get("type", "classic"), "foam": foam, "sheets": sheets, "parts": gparts,
            "summary": summary, "warnings": [w_["msg"] for w_ in ctx["warns"]], "warnings_detail": ctx["warns"],
            "line_types": {k: {"name": LINE_NAMES[k], "color": "#%02x%02x%02x" % tuple(int(255 * c) for c in COLORS[k]),
                               "width_mm": WIDTH_MM.get(k), "dash_mm": DASH_MM.get(k)} for k in LINE_TYPES},
            "sources": [{"name": n, "url": u} for n, u in SOURCES]}


def _tape_m(d, wc, parts, finfo, wings=None):
    """Metros de cinta de embalar (aprox.): bisagras de los mandos (una cara; dos sin papel), borde de ataque y centro del ala,
    uniones de tramos y aristas del fuselaje."""
    hinge = 0.0
    for p in parts:
        for q in p.paths:
            if q["type"] == "bevel" and not q.get("arrow") and not q["closed"]:
                P = np.asarray(q["pts"], float)
                hinge += float(np.hypot(*np.diff(P, axis=0).T).sum()) * p.qty
        if p.__dict__.get("role") == "low":                      # mando en cuña: otra tira en su borde de atrás
            hinge += (p.span[1] - p.span[0]) * p.qty
    k = 1.0 if wc.foam["paper"] else 2.0
    m = k * hinge + 2 * wc.L * 0.6 + 2 * 2 * wc.chord(0)          # bisagras + 60 % del borde de ataque + centro (arriba y abajo)
    for q in (wings or {}).values():                             # las otras alas
        if q is not wc:
            m += 2 * q.L * 0.6 + 2 * 2 * q.chord(0)
    if finfo and finfo.get("length"):
        m += 2 * finfo["length"] * finfo.get("bodies", 1)                                 # aristas del fuselaje / pod
    return m / 1000.0


def materials(d, foam, ns, ctx, tramos, glue_m=0.0, tape_m=0.0):
    m = [f"{ns} plancha{'s' if ns != 1 else ''} de {_sheet_name(foam)} ({material_name(foam)})",
         f"Cúter con cuchillas nuevas (unas {max(2, ns + 1)}: cambia la hoja en cuanto rasgue el papel), regla metálica y alfiler",
         f"Pistola de cola caliente de baja temperatura y unas {int(math.ceil(glue_m / STICK_M)) + 1} barras finas de 7 mm "
         f"({glue_m:.1f} m de cordón fino)",
         f"Cinta de embalar transparente: unos {max(2, math.ceil(tape_m)):.0f} m (bisagras, borde de ataque, uniones y aristas)",
         "Bolígrafo o palito de brocheta para marcar las bisagras; barra de pegamento o alfileres para sujetar la plantilla"]
    m += ctx["buy"]
    if ctx.get("W"):
        from mech3d import foam_v3
        ns_ = foam_v3.servo_count(d, ctx["W"])
        m.append(f"Electrónica: 2 variadores, {ns_} servos de 9 g, receptor y 2 baterías iguales (los motores están arriba)" if ac._twin().y(d) else f"Electrónica: variador, {ns_} servo{'s' if ns_ != 1 else ''} de 9 g, receptor y batería (el motor o la turbina están arriba)")
    elif fw.is_fw(d):
        m.append("Electrónica: motor (empujador), variador, 2 servos de 9 g, receptor con mezcla de elevones, batería")
    else:
        m.append("Electrónica: motor, variador, 4 servos de 9 g (alerones, elevador, timón), receptor, batería")
    m.append("Varillas de mando (alambre de 1 mm o cuerda de piano) y horns")
    return m


def _nums_txt(ns):
    """[1, 2, 3, 5] → «piezas 1–3 y 5»."""
    ns = sorted(set(n for n in ns if n))
    if not ns:
        return ""
    runs, a = [], ns[0]
    for x, y in zip(ns, ns[1:] + [None]):
        if y != x + 1:
            runs.append(f"{a}" if a == x else f"{a}–{x}")
            a = y
    txt = ", ".join(runs[:-1]) + (" y " if len(runs) > 1 else "") + runs[-1]
    return ("pieza " if len(ns) == 1 else "piezas ") + txt


def steps(d, foam, finfo, nums=None, ctx=None):
    """Guía de armado numerada; cada paso cita los números de pieza que se ven en los planos."""
    nums = nums or {}
    wm, fm = foam["wing_method"], foam["fuselage_method"]
    paper = foam["paper"]

    def pz(*groups):
        t = _nums_txt([n for g in groups for n in nums.get(g, [])])
        return f" ({t})" if t else ""
    s = ["Imprime el PDF al 100 % (sin «ajustar a la página») y mide el cuadrado de control de cada hoja: debe dar 100 mm.",
         "Recorta el margen de las hojas por las marcas, une las hojas por sus letras y números (A1, A2, B1…) haciendo coincidir las cruces "
         "del solape, y pega con cinta.",
         "Pega la plantilla sobre la plancha (barra de pegamento o alfileres), con el papel de la plancha por la cara que se ve en el plano. "
         "Orden de corte: primero las líneas azules y moradas (cortes hasta el papel) y los biseles rojos, con la plancha aún entera; "
         "al final las líneas negras (corte completo, cuchilla vertical, varias pasadas suaves).",
         ("Azul = corte hasta el papel de la otra cara (no lo atravieses). Morado doble = tira: dos cortes hasta el papel y quita la "
          "espuma rayada. Rojo = bisel de 45° por la cara de la flecha. Gris = dónde va otra pieza (pásalo con lápiz). "
          "El número en el círculo es el de la lista de piezas y de estos pasos." if paper else
          "Sin papel (Depron): azul = corte a medio grosor (dobla con cuidado y pon cinta por fuera); morado = ranura: quita la espuma "
          "rayada a medio grosor; rojo = bisel de 45°. El número en el círculo es el de la lista de piezas.")]
    if ctx is not None:                              # avión v3: su propia guía
        from mech3d import foam_v3
        return foam_v3.steps(d, foam, ctx, nums, s)
    if nums.get("_wing"):                            # técnicas nuevas de ala: sus pasos (foam_wing.step_texts)
        s += nums["_wing"]
    elif wm == "ft_fold":
        le = ("quita la tira rayada del borde de ataque (dos cortes hasta el papel separados 2 grosores) dejando el papel de fuera: es "
              "el pliegue C que forma el borde de ataque redondo" if paper else
              "sin papel, quita la espuma de la tira rayada hasta 1 mm del fondo y dobla el borde de ataque sobre un tubo, calentando un "
              "poco con secador; luego cinta por fuera")
        s += [f"Ala{pz('wing')}: {le}." + (" Quita también el papel de la zona rayada del extradós (cara de dentro) para que se curve."
                                            if foam.get("curve") == "peel" and paper else
                                            " Las líneas azules del extradós ayudan a curvarlo."),
              f"Larguero{pz('spar')}: dobla el larguero en U por sus dos líneas azules y pégalo boca abajo sobre las líneas grises del "
              f"intradós (cola caliente en zigzag); pega las costillas{pz('rib')} de pie en la raíz y en la punta.",
              "Cierra el ala: cola en el larguero, las costillas y el borde de fuga del extradós; pliega el extradós por encima y presiona "
              "contra la mesa hasta que enfríe (mira que el borde de fuga quede recto)."]
    elif wm == "kfm2":
        s += [f"Ala{pz('wing')}: pega la capa del escalón sobre la placa inferior, alineada con el borde de ataque, hasta la línea gris "
              "(KFm-2)" + (f"; encima, el refuerzo del larguero{pz('spar')} (segundo escalón)" if nums.get("spar") else "") + ".",
              "Lija el borde de ataque redondeado y suaviza la arista del escalón."]
    else:
        s += [f"Ala{pz('wing')}: pega el refuerzo / larguero{pz('spar')} y lija el borde de ataque redondeado."]
    if foam["spar"] in ("carbon", "skewer") and wm != "ft_fold" and not nums.get("_wing"):
        s.append("Ranura del larguero: quita la espuma rayada entre las dos líneas moradas, mete el tubo o los palitos con cola y tapa con cinta.")
    wing = "Bisagras (las del ala ya tienen su corte): " if any("la cara de abajo de cada mando" in q for q in s) else ""       # (mandos en cuña: su V se abrió al preparar el ala)
    if wing and fw.is_fw(d):
        pass                                         # (un ala volante no tiene más bisagras)
    elif paper:
        s.append((wing or "Bisagras: ") + "abre el bisel de 45° de la línea roja dejando el papel de la otra cara, dobla el mando arriba y abajo varias "
                 "veces y pon una tira de cinta a lo largo (sin cola en la bisagra).")
    else:
        s.append((wing or "Bisagras (sin papel): ") + "corta el mando del todo por la línea roja con bisel de 45° y únelo con cinta por las dos caras "
                 "(bisagra de cinta), dejando 1 mm de holgura.")
    if not fw.is_fw(d):
        s.append(f"Une las dos semialas con la plantilla de diedro{pz('template')} y la llave central{pz('id:key')}; cinta de embalar por "
                 "encima y por debajo del centro.")
        if d["fuselage"]["on"]:
            if fm == "box":
                s += [f"Fuselaje: pega las cuadernas{pz('former')} en un lateral (lengüetas en sus ranuras), luego el piso, el otro "
                      f"lateral y el techo{pz('fuselage')}; las llaves de las uniones{pz('id:side_key', 'id:floor_key')} por dentro. "
                      "Comprueba que queda recto mirándolo desde arriba.",
                      "Cortafuegos de 2 capas delante; la tapa de batería sólo con imanes o cinta. Cinta en las aristas."]
            else:
                s += [f"Power pod{pz('fuselage', 'former')}: pega el piso entre los laterales, el cortafuegos delante y la cuaderna "
                      "trasera; refuérzalo con cinta.",
                      f"Viga de cola{pz('boom', 'id:boom_key')}: dobla la caja (o usa el tubo), métela por la cuaderna trasera hasta debajo del ala y pégala."]
        tl = ""
        if nums.get("_tail"):
            from mech3d import foam_tail
            tl = " " + foam_tail.note(d, foam, "plan")
        s += [f"Cola{pz('htail', 'htail_half', 'vtail', *(['id:tail_gusset'] if tl else []))}: pega el estabilizador recto y la deriva a 90° (escuadra); comprueba "
              "mirando desde atrás que el estabilizador queda paralelo al ala." + tl,
              "Ala sobre el fuselaje: céntrala, con gomas o pegada; instala servos y varillas con los mandos en neutro."]
    else:
        s += [f"Une las dos semialas con la llave central{pz('id:key')} por debajo y cinta de embalar por encima y por debajo.",
              f"Derivas{pz('winglet')} en las puntas a 90°; cápsula de batería y power pod{pz('pod', 'former')} en el centro."]
    s.append("Equilibra: el avión debe quedar horizontal apoyado con los dedos en la marca «CG». Mueve la batería o añade peso en el morro.")
    s.append("Antes de volar: mandos en neutro, recorridos en el sentido correcto y un planeo de prueba a mano sobre hierba.")
    return s


# ----------------------------------------------------------------------------------------------------------- texto para el LEEME
def readme(pl):
    sm = pl["summary"]
    L = [f"PLANOS DE FOAMBOARD — {pl['name']}", "=" * 60, ""]
    L += [f"- {n}" for n in sm["notes"]]
    L += ["", "TIPOS DE LÍNEA (iguales en PDF, SVG y DXF)",
          "- NEGRO continuo (capa CUT): cortar del todo.",
          "- AZUL discontinuo (capa SCORE): corte hasta el papel de la otra cara (no lo atravieses) = pliegue o bisagra de papel.",
          "- MORADO punteado, en pareja (capa BFOLD): tira (pliegue B/C o ranura): dos cortes hasta el papel; quita la espuma de en medio.",
          "- ROJO punto-raya (capa BEVEL): bisel de 45° (bisagra de un mando o pliegue en V); la flecha indica la cara.",
          "- RAYADO morado (capa REMOVE, HATCH): se quita: la espuma de la tira / ranura, o el papel de esa cara (rayado al revés).",
          "- GRIS fino (capa REF): referencia, dónde va otra pieza (larguero, cuadernas, CG...). No se corta.",
          "- Texto (capa TEXT): nombre, cantidad y Nº de pieza en un círculo (el de esta lista y de los pasos). «×2 (una en espejo)» = "
          "corta una tal cual y otra dando la vuelta a la plantilla.",
          "- Láser / CNC: corta sólo CUT; SCORE y BFOLD a media potencia (hasta el papel); BEVEL a mano; REMOVE, REF y TEXT no se cortan.",
          "", "MATERIALES"]
    L += [f"- {m}" for m in sm["materials"]]
    L += ["", "PIEZAS"]
    for p in pl["parts"]:
        L.append(f"- [{p.get('num') or '-'}] {p['name']}{' / ' + p['name_mirror'] if p['mirror'] else ''}: ×{p['qty']}, {p['dims'][0]:.0f} × {p['dims'][1]:.0f} mm"
                 f"{', plancha ' + ', '.join(map(str, p['sheets'])) if p['sheets'] else ''}. {p['where']}")
    L += ["", "ORDEN DE ARMADO"]
    L += [f"{i + 1}. {s}" for i, s in enumerate(sm["steps"])]
    if pl["warnings"]:
        L += ["", "AVISOS"] + [f"- {w}" for w in pl["warnings"]]
    L += ["", "MÉTODOS Y FUENTES (consultadas el 14 y el 15-12-2026)"]
    L += [f"- {n}: {u}" for n, u in SOURCES]
    L += ["", "Generado por Mech3D — Taller de aviones RC. Escala 1:1, medidas en mm."]
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------------------------------------- SVG
def _esc(s):
    return (str(_t(s)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def sheet_svg(sh, title=""):
    W, H = sh["w"], sh["h"]
    css = []
    for k in ("cut", "score", "bfold", "bevel", "ref"):
        r, g, b = (int(255 * c) for c in COLORS[k])
        dash = f";stroke-dasharray:{' '.join(f'{v:g}' for v in DASH_MM[k])}" if k in DASH_MM else ""
        css.append(f".{k}{{fill:none;stroke:rgb({r},{g},{b});stroke-width:{WIDTH_MM[k]}{dash};stroke-linejoin:round;stroke-linecap:round}}")
    r, g, b = (int(255 * c) for c in COLORS["remove"])
    css.append(f".remove{{fill:url(#rayado);stroke:none}}.remove.paper{{fill:url(#rayado2)}}")
    css.append(".text{fill:#1a1a1a;font-family:Helvetica,Arial,sans-serif;text-anchor:middle;dominant-baseline:central}")
    css.append(".num{fill:#1a1a1a;font-weight:bold}.badge{fill:#ffffff;stroke:#1a1a1a;stroke-width:0.25}")
    css.append(".sheet{fill:none;stroke:#bbbbbb;stroke-width:0.2}")
    hm = HATCH_MM
    defs = (f'<defs><pattern id="rayado" width="{hm:g}" height="{hm:g}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="{hm:g}" stroke="rgb({r},{g},{b})" stroke-width="0.25"/></pattern>'
            f'<pattern id="rayado2" width="{hm:g}" height="{hm:g}" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">'
            f'<line x1="0" y1="0" x2="0" y2="{hm:g}" stroke="rgb({r},{g},{b})" stroke-width="0.25"/></pattern></defs>')
    out = [f'<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:g}mm" height="{H:g}mm" viewBox="0 0 {W:g} {H:g}">',
           f"<title>{_esc(title)} — {_esc('plancha %s (%g×%g mm, escala 1:1)' % (sh['index'], W, H))}</title>",
           f"<style>{''.join(css)}</style>", defs, f'<rect class="sheet" x="0" y="0" width="{W:g}" height="{H:g}"/>']
    for p in sh["parts"]:
        out.append(f'<g id="{_esc(p["id"])}-{p["copy"]}"><title>{_esc(p["name"])}</title>')
        for q in sorted(p["paths"], key=lambda q: q["type"] != "remove"):          # el rayado debajo de las líneas
            if q["type"] == "text":
                x, y = q["pts"][0]
                a = q.get("angle", 0)
                tr = f' transform="rotate({-a:g} {x:.2f} {H - y:.2f})"' if a else ""
                if q.get("role") == "num":
                    out.append(f'<circle class="badge" cx="{x:.2f}" cy="{H - y:.2f}" r="{q.get("r", q.get("size", 4)):g}"/>')
                    out.append(f'<text class="text num" x="{x:.2f}" y="{H - y:.2f}" font-size="{q.get("size", 4):g}"{tr}>{_esc(q["text"])}</text>')
                    continue
                out.append(f'<text class="text" x="{x:.2f}" y="{H - y:.2f}" font-size="{q.get("size", 4):g}"{tr}>{_esc(q["text"])}</text>')
            else:
                d = "M" + " L".join(f"{x:.2f} {H - y:.2f}" for x, y in q["pts"]) + (" Z" if q["closed"] else "")
                cls = q["type"] + (" paper" if q.get("what") == "paper" else "")
                out.append(f'<path class="{cls}" d="{d}"/>')
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


def svg_zip(raw):
    pl = plans(raw)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for sh in pl["sheets"]:
            z.writestr(f"plancha_{sh['index']}.svg", sheet_svg(sh, pl["name"]))
        z.writestr("LEEME.txt", readme(pl))
    return bio.getvalue(), pl


# ----------------------------------------------------------------------------------------------------------- DXF
def sheet_dxf(sh, title=""):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    doc.header["$INSUNITS"] = 4
    doc.header["$LTSCALE"] = 4.0
    desc = {"CUT": "cortar del todo", "SCORE": "corte hasta el papel (pliegue)", "BFOLD": "tira: 2 cortes hasta el papel, quitar la espuma",
            "BEVEL": "bisel 45 grados", "REMOVE": "zona a quitar (rayado; no es un corte)", "REF": "referencia / plancha (no cortar)",
            "TEXT": "textos (grabar o no usar)"}
    for name, col in DXF_COLORS.items():
        lay = doc.layers.add(name, color=col, linetype=DXF_LTYPES[name])
        lay.description = _t(desc[name])
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (sh["w"], 0), (sh["w"], sh["h"]), (0, sh["h"])], close=True, dxfattribs={"layer": "REF"})
    for p in sh["parts"]:
        for q in p["paths"]:
            lay = q["type"].upper()
            if q["type"] == "text":
                if q.get("role") == "num":
                    msp.add_circle(tuple(q["pts"][0]), q.get("r", q.get("size", 4)), dxfattribs={"layer": "TEXT"})
                t = msp.add_text(_t(q["text"]), height=q.get("size", 4), rotation=q.get("angle", 0), dxfattribs={"layer": "TEXT"})
                t.set_placement(tuple(q["pts"][0]), align=TextEntityAlignment.MIDDLE_CENTER)
            elif q["type"] == "remove":
                msp.add_lwpolyline([tuple(v) for v in q["pts"]], close=True, dxfattribs={"layer": "REMOVE"})
                hz = msp.add_hatch(dxfattribs={"layer": "REMOVE"})
                hz.set_pattern_fill("ANSI31" if q.get("what") != "paper" else "ANSI32", scale=HATCH_MM / 3.175)
                hz.paths.add_polyline_path([tuple(v) for v in q["pts"]], is_closed=True)
            else:
                msp.add_lwpolyline([tuple(v) for v in q["pts"]], close=q["closed"], dxfattribs={"layer": lay})
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def dxf_zip(raw):
    pl = plans(raw)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for sh in pl["sheets"]:
            z.writestr(f"plancha_{sh['index']}.dxf", sheet_dxf(sh, pl["name"]))
        z.writestr("LEEME.txt", readme(pl))
    return bio.getvalue(), pl


# ----------------------------------------------------------------------------------------------------------- PDF (escrito a mano)
_HELV = {" ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191, "(": 333, ")": 333, "*": 389, "+": 584, ",": 278,
         "-": 333, ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584, ">": 584, "?": 556, "@": 1015, "[": 278, "\\": 278, "]": 278,
         "^": 469, "_": 556, "`": 333, "{": 334, "|": 260, "}": 334, "~": 584, "×": 584, "°": 400, "·": 278, "—": 1000, "–": 556, "…": 1000,
         "«": 556, "»": 556, "Ø": 778, "²": 333, "±": 584, "¡": 333, "¿": 611}
for _c, _w in zip("abcdefghijklmnopqrstuvwxyz", [556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278,
                                                 556, 500, 722, 500, 500, 500]):
    _HELV[_c] = _w
for _c, _w in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", [667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611,
                                                 722, 667, 944, 667, 667, 611]):
    _HELV[_c] = _w
for _c in "0123456789":
    _HELV[_c] = 556
_ACC = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
_PDF_MAP = {"≈": "~", "→": "->", "←": "<-", "↕": "", "↔": "<->", "‖": "||", "∥": "||", "✓": "OK", "✗": "X", "≤": "<=", "≥": ">=", "Δ": "D",
            "φ": "phi", "λ": "lambda", "π": "pi", "√": "raiz", "⊕": "+", "″": '"', "′": "'", "✂": "", "📐": "", "🖨": "", "−": "-", "＋": "+"}


def _pdf_str(s):
    s = "".join(_PDF_MAP.get(ch, ch) for ch in str(_t(s)))
    b = s.encode("cp1252", errors="replace")
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _tw(s, size):
    """Ancho aproximado (mm) de un texto en Helvetica de `size` mm."""
    tot = 0
    for ch in str(_t(s)):
        tot += _HELV.get(ch, _HELV.get(ch.translate(_ACC), 556))
    return tot / 1000.0 * size


class _Canvas:
    """Contenido de una página PDF en mm (se escribe en puntos)."""

    def __init__(self):
        self.ops = []

    def raw(self, s):
        self.ops.append(s)

    @staticmethod
    def n(v):
        return f"{v * PT:.3f}"

    def style(self, typ):
        r, g, b = COLORS[typ]
        self.raw(f"{r:.3f} {g:.3f} {b:.3f} RG {WIDTH_MM.get(typ, 0.2) * PT:.3f} w")
        dash = DASH_MM.get(typ)
        self.raw(("[" + " ".join(f"{v * PT:.3f}" for v in dash) + "] 0 d") if dash else "[] 0 d")

    def color(self, rgb, fill=False):
        self.raw(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} {'rg' if fill else 'RG'}")

    def width(self, mm):
        self.raw(f"{mm * PT:.3f} w")

    def poly(self, pts, closed=False, op=None):
        if len(pts) < 2:
            return
        s = [f"{self.n(pts[0][0])} {self.n(pts[0][1])} m"] + [f"{self.n(x)} {self.n(y)} l" for x, y in pts[1:]]
        self.raw(" ".join(s) + (" h" if closed else "") + " " + (op or "S"))

    def rect(self, x, y, w, h, op="S"):
        self.raw(f"{self.n(x)} {self.n(y)} {self.n(w)} {self.n(h)} re {op}")

    def text(self, x, y, s, size, angle=0.0, align="c", bold=False, rgb=(0.1, 0.1, 0.1)):
        a = math.radians(angle)
        ca, sa = math.cos(a), math.sin(a)
        w = _tw(s, size)
        dx = {"c": -w / 2, "l": 0.0, "r": -w}[align]
        dy = -0.35 * size
        X = x + dx * ca - dy * sa
        Y = y + dx * sa + dy * ca
        self.raw(f"BT {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg /{'F2' if bold else 'F1'} {size * PT:.3f} Tf "
                 f"{ca:.5f} {sa:.5f} {-sa:.5f} {ca:.5f} {X * PT:.3f} {Y * PT:.3f} Tm (" )
        self.ops[-1] = self.ops[-1].encode("latin-1") + _pdf_str(s) + b") Tj ET"

    def data(self):
        out = []
        for o in self.ops:
            out.append(o if isinstance(o, bytes) else o.encode("latin-1"))
        return b"\n".join(out)


def _pdf_doc(pages):
    """pages: [(ancho_pt, alto_pt, contenido_bytes)] → PDF 1.4 (objetos, xref y trailer escritos a mano; contenido con FlateDecode)."""
    objs = {1: None, 2: None,
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            5: b"<< /Producer (Mech3D - Taller de aviones RC) /Title (" + _pdf_str("Planos de foamboard") + b") /Creator (mech3d/foamboard.py) >>"}
    kids = []
    nid = 6
    for w, h, data in pages:
        comp = zlib.compress(data, 6)
        objs[nid] = b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(comp) + comp + b"\nendstream"
        objs[nid + 1] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.3f %.3f] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                         b"/Contents %d 0 R >>" % (w, h, nid))
        kids.append(nid + 1)
        nid += 2
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kids) + b"] /Count %d >>" % len(kids)
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offs = {}
    for i in range(1, nid):
        offs[i] = len(out)
        out += b"%d 0 obj\n" % i + objs[i] + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n" % nid + b"0000000000 65535 f \n"
    for i in range(1, nid):
        out += b"%010d 00000 n \n" % offs[i]
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (nid, xref)
    return bytes(out)


def _hatch(cv, pts, rgb, step=HATCH_MM, ang=45.0, width=0.12):
    """Rayado de un polígono (mm): recorte al polígono y líneas paralelas a `ang` grados."""
    P = np.asarray(pts, float)
    if len(P) < 3:
        return
    cv.raw("q")
    cv.poly(pts, True, "W n")
    cv.color(rgb)
    cv.width(width)
    cv.raw("[] 0 d")
    a = math.radians(ang)
    u, n = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c = P.mean(0)
    R = float(np.hypot(*(P - c).T).max()) + step
    for k in np.arange(-R, R + 1e-9, step):
        A, B = c + n * k - u * R, c + n * k + u * R
        cv.poly([tuple(A), tuple(B)])
    cv.raw("Q")


def _badge(cv, x, y, r, s, size, angle=0.0):
    cv.color((1, 1, 1), fill=True)
    cv.color((0.1, 0.1, 0.1))
    cv.width(0.25)
    cv.raw("[] 0 d")
    cv.poly([(x + r * math.cos(t), y + r * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 25)[:-1]], True, "B")
    cv.text(x, y, s, size, angle, bold=True)


def _draw_paths(cv, paths, tx=0.0, ty=0.0, k=1.0, types=LINE_TYPES, text_min=0.0):
    cur = None
    for q in sorted(paths, key=lambda q: q["type"] != "remove"):          # el rayado debajo de las líneas
        t = q["type"]
        if t not in types:
            continue
        pts = [((x - tx) * k, (y - ty) * k) for x, y in q["pts"]]
        if t == "text":
            sz = q.get("size", 4) * k
            if sz >= text_min:
                if q.get("role") == "num":
                    _badge(cv, pts[0][0], pts[0][1], q.get("r", sz) * k, q["text"], sz, q.get("angle", 0))
                    cur = None
                else:
                    cv.text(pts[0][0], pts[0][1], q["text"], sz, q.get("angle", 0))
            continue
        if t == "remove":
            _hatch(cv, pts, COLORS["remove"], HATCH_MM * k, 45.0 if q.get("what") != "paper" else -45.0)
            cur = None
            continue
        if cur != t:
            cv.style(t)
            cur = t
        cv.poly(pts, q["closed"])


def _legend_sample(cv, k, x0, y):
    """Muestra de 10 mm de un tipo de línea centrada en la altura y."""
    if k == "remove":
        cv.style("bfold")
        _hatch(cv, [(x0, y - 1.6), (x0 + 10, y - 1.6), (x0 + 10, y + 1.6), (x0, y + 1.6)], COLORS["remove"], 1.2)
    elif k == "bfold":
        _hatch(cv, [(x0, y - 1.3), (x0 + 10, y - 1.3), (x0 + 10, y + 1.3), (x0, y + 1.3)], COLORS["remove"], 1.2)
        cv.style("bfold")
        cv.poly([(x0, y - 1.3), (x0 + 10, y - 1.3)])
        cv.poly([(x0, y + 1.3), (x0 + 10, y + 1.3)])
    elif k == "num":
        _badge(cv, x0 + 5, y, 1.8, "7", 2.4)
    else:
        cv.style(k)
        cv.poly([(x0, y), (x0 + 10, y)])
        if k == "bevel":
            cv.raw("[] 0 d")
            cv.poly([(x0 + 5, y), (x0 + 5, y + 2.4)])
            cv.poly([(x0 + 4, y + 1.5), (x0 + 5, y + 2.4), (x0 + 6, y + 1.5)])


def _legend(cv, x, y, w, rows=2):
    """Leyenda de líneas en `rows` filas (x, y = esquina inferior izquierda; mm)."""
    items = [k for k in LINE_TYPES if k != "text"] + ["num"]
    per = int(math.ceil(len(items) / rows))
    cw = w / per
    for i, k in enumerate(items):
        r, c = divmod(i, per)
        x0, yy = x + c * cw, y + 2 + (rows - 1 - r) * 4.6
        _legend_sample(cv, k, x0, yy)
        txt = LINE_SHORT.get(k, "Nº de pieza (lista y pasos)")
        cv.text(x0 + 11.5, yy, _trunc(txt, 2.4, cw - 13), 2.4, 0, "l")


# cortes vistos de lado (plancha de canto) para la portada: cómo queda cada tipo de línea
def _section_sketch(cv, k, x, y, tf, w=34.0):
    """Dibuja la plancha de canto (w mm de largo, tf de grueso, con el papel) y el corte de tipo k; (x, y) = abajo a la izquierda."""
    sc = 6.0 / max(tf, 1.0)                    # se dibuja a 6 mm de alto, sea cual sea el grosor
    h = tf * sc
    grey, ink = (0.88, 0.88, 0.88), (0.15, 0.15, 0.15)
    paper = (0.2, 0.45, 0.9)

    def board(x0, x1, top=True, bot=True):
        cv.color(grey, fill=True)
        cv.rect(x0, y, x1 - x0, h, "f")
        cv.color(paper)
        cv.width(0.45)
        cv.raw("[] 0 d")
        if top:
            cv.poly([(x0, y + h), (x1, y + h)])
        if bot:
            cv.poly([(x0, y), (x1, y)])
    m = x + w / 2
    if k == "cut":
        board(x, m - 0.6)
        board(m + 0.6, x + w)
    elif k == "score":
        board(x, m - 0.4, bot=False)
        board(m + 0.4, x + w, bot=False)
        cv.color(paper)
        cv.poly([(x, y), (x + w, y)])
    elif k == "bfold":
        g = tf * sc
        board(x, m - g / 2, bot=False)
        board(m + g / 2, x + w, bot=False)
        cv.color(paper)
        cv.poly([(x, y), (x + w, y)])
        _hatch(cv, [(m - g / 2, y), (m + g / 2, y), (m + g / 2, y + h), (m - g / 2, y + h)], COLORS["remove"], 0.8)
    elif k == "bevel_up":                                    # bisagra de un mando en cuña, ya en su sitio: el papel entero y la cinta, arriba; la V, por debajo
        cv.color(grey, fill=True)
        cv.poly([(x, y), (m - 0.2, y), (m - 0.2, y + h), (x, y + h)], True, "f")
        cv.poly([(m + 0.2 + h, y), (x + w, y), (x + w, y + h), (m + 0.2, y + h)], True, "f")
        cv.color(paper)
        cv.width(0.45)
        cv.poly([(x, y + h), (x + w, y + h)])
        cv.color(COLORS["bevel"])
        cv.width(0.8)
        cv.poly([(m - 7, y + h + 0.7), (m + 7, y + h + 0.7)])
    elif k == "bevel":
        cv.color(grey, fill=True)
        cv.poly([(x, y), (m - 0.2, y), (m - 0.2 - h, y + h), (x, y + h)], True, "f")
        cv.poly([(m + 0.2, y), (x + w, y), (x + w, y + h), (m + 0.2 + h, y + h)], True, "f")
        cv.color(paper)
        cv.width(0.45)
        cv.poly([(x, y), (x + w, y)])
        cv.poly([(x, y + h), (m - 0.2 - h, y + h)])
        cv.poly([(m + 0.2 + h, y + h), (x + w, y + h)])
        cv.color(COLORS["bevel"])
        cv.width(0.25)
        cv.poly([(m, y + h - 1.2), (m, y + h + 2.2)])
        cv.poly([(m - 0.8, y + h - 0.3), (m, y + h - 1.2), (m + 0.8, y + h - 0.3)])
    elif k == "remove":
        board(x, x + w, top=False)
        cv.color(paper)
        cv.poly([(x, y + h), (x + w * 0.35, y + h)])
        _hatch(cv, [(x + w * 0.35, y + h - 0.3), (x + w, y + h - 0.3), (x + w, y + h + 0.5), (x + w * 0.35, y + h + 0.5)], COLORS["remove"], 0.6)
    elif k == "ref":
        board(x, x + w)
        cv.color(COLORS["ref"])
        cv.width(0.25)
        cv.poly([(m, y + h), (m, y + h + 3.5)])
    cv.color(ink)


def _how_to_read(cv, x, y, w, tf, paper=True):
    """Bloque «Cómo leer los planos»: muestra de cada línea + la plancha vista de canto + qué hacer. Devuelve la altura usada (mm)."""
    rows = [("cut", "Cortar del todo: cúter vertical, 2–3 pasadas suaves con regla metálica."),
            ("score", ("Corte hasta el papel: corta la espuma pero NO el papel de la otra cara; al doblar queda una bisagra de papel."
                       if paper else "Corte a medio grosor (sin papel): dobla con cuidado y refuerza el pliegue con cinta.")),
            ("bfold", f"Tira (pliegue B/C): dos cortes hasta el papel separados lo que dice el plano (1 o 2 grosores = {tf:g} o {2 * tf:g} mm);"
                      " quita la espuma de en medio y dobla: el papel hace de bisagra y las caras quedan a tope."),
            ("bevel", "Bisel 45°: cúter inclinado por la cara que marca la flecha; en bisagras deja el papel de la otra cara (o cinta)."),
            ("remove", "Rayado: se quita (la espuma de una tira o ranura, o el papel de esa cara para que la plancha se curve)."),
            ("ref", "Referencia: no se corta; pásala con lápiz o un alfiler: ahí va otra pieza (larguero, cuaderna, CG…).")]
    y0 = y
    for k, txt in rows:
        lines = _wrap(txt, 2.7, w - 62)
        hh = max(9.5, 3.8 * len(lines) + 2)
        _legend_sample(cv, k, x, y - 4)
        _section_sketch(cv, k, x + 14, y - 7, tf)
        for j, ln in enumerate(lines):
            cv.text(x + 54, y - 2.5 - 3.8 * j, ln, 2.7, 0, "l")
        y -= hh
    return y0 - y


def _control_square(cv, x, y, opaque=True):
    if opaque:
        cv.color((1, 1, 1), fill=True)
        cv.rect(x - 1, y - 8, 102, 110, "f")
    cv.raw("% cuadrado de control 100 x 100 mm")
    cv.color((0.0, 0.55, 0.25))
    cv.width(0.3)
    cv.raw("[] 0 d")
    cv.rect(x, y, 100, 100)
    for i in range(1, 10):
        cv.poly([(x + 10 * i, y), (x + 10 * i, y + 2.5)])
        cv.poly([(x, y + 10 * i), (x + 2.5, y + 10 * i)])
    cv.text(x + 50, y + 56, "MIDE ESTO: debe dar 100 mm", 3.6, bold=True, rgb=(0.0, 0.45, 0.2))
    cv.text(x + 50, y + 49, "imprime al 100 %, sin ajustar a la página", 2.8, rgb=(0.0, 0.45, 0.2))
    cv.text(x + 50, y + 44, "(si no mide 100 mm, las piezas no encajarán)", 2.4, rgb=(0.0, 0.45, 0.2))
    cv.text(x + 50, y - 4, "100 mm" + ("" if opaque else " · cuadrado de control (no es una pieza)"), 3, rgb=(0.0, 0.45, 0.2))


def _ink(sh, step=4.0):
    """Puntos (cada ≤ 4 mm) de todos los trazos y textos de la plancha: para buscar huecos libres."""
    pts = []
    for pp in sh["parts"]:
        for q in pp["paths"]:
            P = np.asarray(q["pts"], float)
            if q["type"] == "text":
                w = _tw(q["text"], q.get("size", 4))
                a = math.radians(q.get("angle", 0))
                u = np.linspace(-w / 2, w / 2, max(2, int(w / step) + 1))
                pts.append(np.c_[P[0, 0] + u * math.cos(a), P[0, 1] + u * math.sin(a)])
                continue
            if q["closed"]:
                P = np.vstack([P, P[:1]])
            for A, B in zip(P[:-1], P[1:]):
                n = max(1, int(np.hypot(*(B - A)) / step))
                t = np.linspace(0, 1, n + 1)[:, None]
                pts.append(A + (B - A) * t)
    return np.vstack(pts) if pts else np.zeros((0, 2))


def _tiles(sheet_w, sheet_h, win_w, win_h, ov):
    nc = max(1, int(math.ceil((sheet_w - ov - 1e-6) / (win_w - ov))))
    nr = max(1, int(math.ceil((sheet_h - ov - 1e-6) / (win_h - ov))))
    return nc, nr


def _row_label(r):
    s = ""
    r += 1
    while r:
        r, m = divmod(r - 1, 26)
        s = chr(65 + m) + s
    return s


def pdf_layout(pl, page="A4"):
    """Elige orientación de las hojas y calcula el mosaico de cada plancha."""
    if page == "Full":
        # Una página por plancha, con espacio exterior para el registro y la portada.
        pw = max(210, max(sh["w"] for sh in pl["sheets"]) + 16)
        ph = max(297, max(sh["h"] for sh in pl["sheets"]) + 38)
    else:
        pw, ph = PAGES.get(page, PAGES["A4"])
    ov = 0 if page == "Full" else pl["foam"]["overlap"]
    best = None
    for (w, h) in ((pw, ph), (ph, pw)):
        win_w, win_h = w - 16, h - 16 - 22                        # márgenes 8 mm + cabecera 10 mm + pie 12 mm
        tot = 0
        for sh in pl["sheets"]:
            nc, nr = _tiles(sh["w"], sh["h"], win_w, win_h, ov)
            tot += nc * nr
        if best is None or tot < best[0]:
            best = (tot, w, h, win_w, win_h)
    _, w, h, win_w, win_h = best
    tiles = []
    for sh in pl["sheets"]:
        nc, nr = _tiles(sh["w"], sh["h"], win_w, win_h, ov)
        tiles.append((nc, nr))
    return {"w": w, "h": h, "win_w": win_w, "win_h": win_h, "ov": ov, "tiles": tiles, "pages": sum(a * b for a, b in tiles)}


def pdf(raw, page=None):
    pl = plans(raw)
    page = page if page in PAGES else pl["foam"]["page"]
    return pdf_from_plans(pl, page), pl


def pdf_from_plans(pl, page="A4"):
    LY = pdf_layout(pl, page)
    PW, PH, ww, wh, ov = LY["w"], LY["h"], LY["win_w"], LY["win_h"], LY["ov"]
    pages = []
    for cv in _cover(pl, LY, page):
        pages.append((PW * PT, PH * PT, cv.data()))
    nsh = len(pl["sheets"])
    for si, sh in enumerate(pl["sheets"]):
        nc, nr = LY["tiles"][si]
        boxes = [(np.asarray(pp["bbox"][0]), np.asarray(pp["bbox"][1])) for pp in sh["parts"]]
        ink = _ink(sh)
        for r in range(nr):
            for c in range(nc):
                cv = _Canvas()
                x0w, y0w = 8.0, 8.0 + 12.0                           # ventana de dibujo en la hoja (mm)
                tx = c * (ww - ov)                                    # trozo de la plancha que se ve
                ty = sh["h"] - wh - r * (wh - ov)                     # fila A = arriba de la plancha
                lab = f"{_row_label(r)}{c + 1}"
                # cabecera
                cv.text(8, PH - 8 - 4, f"{pl['name']} · Plancha {si + 1} de {nsh} · Hoja {lab}", 4.2, 0, "l", bold=True)
                cv.text(8, PH - 8 - 9, f"Fila {_row_label(r)}/{_row_label(nr - 1)} · columna {c + 1}/{nc} · escala 1:1 · solape {ov:g} mm", 2.5, 0, "l")
                gx = PW - 8 - nc * 5
                for rr in range(nr):
                    for cc in range(nc):
                        cv.color((0.35, 0.35, 0.35))
                        cv.width(0.15)
                        cv.raw("[] 0 d")
                        if rr == r and cc == c:
                            cv.color((0.31, 0.61, 0.94), fill=True)
                            cv.rect(gx + cc * 5, PH - 8 - (rr + 1) * 3.5, 5, 3.5, "B")
                        else:
                            cv.rect(gx + cc * 5, PH - 8 - (rr + 1) * 3.5, 5, 3.5)
                # contenido recortado a la ventana
                cv.raw("q")
                cv.rect(x0w, y0w, ww, wh, "W n")
                cv.raw(f"1 0 0 1 {x0w * PT:.3f} {y0w * PT:.3f} cm")
                cv.color((0.75, 0.75, 0.75))
                cv.width(0.2)
                cv.raw("[] 0 d")
                cv.rect(-tx, -ty, sh["w"], sh["h"])
                for pp in sh["parts"]:
                    (lx, ly), (hx, hy) = pp["bbox"]
                    if hx < tx - 5 or lx > tx + ww + 5 or hy < ty - 5 or ly > ty + wh + 5:
                        continue
                    _draw_paths(cv, pp["paths"], tx, ty)
                # marcas de unión (cruces en el centro de las franjas de solape, compartidas con la hoja vecina)
                cv.color((0.8, 0.1, 0.6))
                cv.width(0.2)
                cv.raw("[] 0 d")
                marks = []
                for xb in [cc * (ww - ov) + ww - ov / 2 for cc in range(nc - 1)]:
                    for yb in (ty + 0.2 * wh, ty + 0.8 * wh):
                        marks.append((xb, yb))
                for yb in [sh["h"] - wh - rr * (wh - ov) + ov / 2 for rr in range(nr - 1)]:
                    for xb in (tx + 0.2 * ww, tx + 0.8 * ww):
                        marks.append((xb, yb))
                for xm, ym in marks:
                    u, v = xm - tx, ym - ty
                    if 0 <= u <= ww and 0 <= v <= wh:
                        cv.poly([(u - 4, v), (u + 4, v)])
                        cv.poly([(u, v - 4), (u, v + 4)])
                        cv.raw(" ".join(f"{a * PT:.3f} {b * PT:.3f} {'m' if i == 0 else 'l'}" for i, (a, b) in
                                        enumerate([(u + 2.2 * math.cos(t), v + 2.2 * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 17)])) + " S")
                # franjas de solape (línea discontinua fina en el borde interior)
                cv.raw("[1.5 1.5] 0 d")
                if c < nc - 1:
                    cv.poly([(ww - ov, 0), (ww - ov, wh)])
                if r < nr - 1:
                    cv.poly([(0, ov), (ww, ov)])
                cv.raw("[] 0 d")
                if c < nc - 1:
                    cv.text(ww - ov / 2, wh / 2, f"solape con {_row_label(r)}{c + 2}", 2.4, 90, rgb=(0.8, 0.1, 0.6))
                if r < nr - 1:
                    cv.text(ww / 2, ov / 2, f"solape con {_row_label(r + 1)}{c + 1}", 2.4, 0, rgb=(0.8, 0.1, 0.6))
                cv.raw("Q")
                # marcas de corte en las esquinas de la ventana
                cv.color((0, 0, 0))
                cv.width(0.2)
                for (cx, cy, sx, sy) in ((x0w, y0w, -1, -1), (x0w + ww, y0w, 1, -1), (x0w, y0w + wh, -1, 1), (x0w + ww, y0w + wh, 1, 1)):
                    cv.poly([(cx + sx * 1.5, cy), (cx + sx * 6, cy)])
                    cv.poly([(cx, cy + sy * 1.5), (cx, cy + sy * 6)])
                # cuadrado de control: en el hueco con menos líneas (fondo blanco sólo si no tapa nada)
                best = None
                nfx, nfy = max(2, int((ww - 108) // 15) + 1), max(2, int((wh - 116) // 15) + 1)
                for fx in np.linspace(0, 1, nfx):
                    for fy in np.linspace(0, 1, nfy):
                        qx = 4 + fx * (ww - 108)
                        qy = 10 + fy * (wh - 116)
                        X0, Y0, X1, Y1 = tx + qx - 1, ty + qy - 8, tx + qx + 101, ty + qy + 102
                        cover = 0.0
                        if len(ink):
                            cover = float(((ink[:, 0] >= X0) & (ink[:, 0] <= X1) & (ink[:, 1] >= Y0) & (ink[:, 1] <= Y1)).sum())
                        boxc = 0.0
                        for lo, hi in boxes:
                            ix = max(0.0, min(X1, hi[0]) - max(X0, lo[0]))
                            iy = max(0.0, min(Y1, hi[1]) - max(Y0, lo[1]))
                            boxc += ix * iy
                        sc = (cover, boxc, abs(fx - 1) + abs(fy - 0))
                        if best is None or sc < best[0]:
                            best = (sc, qx, qy)
                (cover, _, _), qx, qy = best
                if cover < 1.0:                                       # hueco libre: el cuadrado de 100 mm
                    _control_square(cv, x0w + qx, y0w + qy, opaque=True)
                # y siempre una regla de 100 mm en la cabecera (no tapa ninguna pieza)
                rx1 = gx - 5
                rx0 = rx1 - 100
                ry = PH - 17.2
                cv.color((0.0, 0.45, 0.2))
                cv.width(0.25)
                cv.raw("[] 0 d")
                cv.poly([(rx0, ry), (rx1, ry)])
                for i in range(11):
                    cv.poly([(rx0 + 10 * i, ry), (rx0 + 10 * i, ry + (2.6 if i % 5 == 0 else 1.6))])
                cv.text(rx0 + 50, ry + 4.0, "regla de control: 100 mm" + ("" if cover < 1.0 else " (mídela)"), 2.2, rgb=(0.0, 0.45, 0.2))
                # pie: leyenda
                _legend(cv, 8, 9, PW - 16)
                cv.text(PW / 2, 4.5, "Imprime al 100 % (tamaño real). Une las hojas haciendo coincidir las cruces moradas del solape.", 2.4)
                pages.append((PW * PT, PH * PT, cv.data()))
    return _pdf_doc(pages)


def _cover(pl, LY, page):
    """Portada: resumen, mapa de hojas de cada plancha, lista de piezas, materiales y pasos (sigue en otra página si no cabe)."""
    PW, PH = LY["w"], LY["h"]
    sm = pl["summary"]
    pages = []
    cv = _Canvas()
    pages.append(cv)
    y = PH - 14

    def need(hh):
        nonlocal cv, y
        if y - hh < 14:
            cv = _Canvas()
            pages.append(cv)
            cv.text(10, PH - 12, f"{pl['name']} — portada (continuación)", 4.5, 0, "l", bold=True)
            y = PH - 20

    colw = PW - 20 - 110                                  # columna de texto junto al cuadrado de control (arriba a la derecha)
    _control_square(cv, PW - 110, PH - 118, opaque=False)
    cv.text(10, y, "Planos de foamboard (escala 1:1)", 8 if colw > 120 else 6, 0, "l", bold=True)
    y -= 8
    cv.text(10, y, _trunc(pl["name"], 5.5, colw), 5.5, 0, "l")
    y -= 7
    meth = {"ft_fold": "ala plegada (estilo Flite Test)", "kfm2": "ala KFm-2 (escalón)", "flat": "ala de placa plana"}[sm["wing_method"]]
    fus = "" if pl["type"] == "flying_wing" else ("fuselaje en caja" if sm["fuselage_method"] == "box" else "power pod + viga de cola")
    spar = {"foam_box": "espuma en U", "carbon": "tubo de carbono", "skewer": "palitos de brocheta"}[sm["spar"]]
    if sm.get("wing_info"):                          # técnicas nuevas de ala: su nombre y lo que las sostiene
        T = list(sm["wing_info"].values())
        meth = "ala con la técnica " + " y ".join(dict.fromkeys(f"«{q['name'].lower()}»" for q in T))
        spar = ("alma de espuma" if any(k in ("skin", "shells", "reflex") for k in sm["wing_tech"].values()) else "las propias capas") + (" y varillas Ø3" if any(q["rods"]["n"] for q in T) else "")
    head = [f"Método: {meth}" + (f" · {fus}" if fus else "") + f" · larguero: {spar}",
            f"Hojas {page} ({LY['w']:.0f}×{LY['h']:.0f} mm): {LY['pages']} de planos + {{np}} de portada · solape {LY['ov']:g} mm"] + sm["notes"]
    np_mark = len(cv.ops)
    for n in head:
        for j, ln in enumerate(_wrap(n, 3.0, colw - 6)):
            cv.text(12, y, ("• " if j == 0 else "   ") + ln, 3.0, 0, "l")
            y -= 4.2
    y = min(y, PH - 128) - 2
    # mapa de hojas (más pequeño si así cabe en la primera página)
    per_row = 4 if PW < 250 else 5
    cell = (PW - 20) / per_row
    bh_max = 70.0 if y - 14 - 16 < 40 else min(70.0, y - 14 - 16)
    need(bh_max + 16)
    cv.text(10, y, "Mapa de hojas (cada plancha, con sus hojas A1, A2, B1…)", 4, 0, "l", bold=True)
    y -= 4
    for si, sh in enumerate(pl["sheets"]):
        k = min((cell - 8) / sh["w"], bh_max / sh["h"])
        bw, bh = sh["w"] * k, sh["h"] * k
        if si % per_row == 0:
            need(bh + 10)
            y -= bh + 7
        x0 = 10 + (si % per_row) * cell
        cv.color((0.6, 0.6, 0.6))
        cv.width(0.2)
        cv.raw("[] 0 d")
        cv.rect(x0, y, bw, bh)
        for pp in sh["parts"]:
            for q in pp["paths"]:
                if q["type"] == "cut" and q["closed"] and not q.get("hole"):
                    cv.style("cut")
                    cv.width(0.12)
                    cv.poly([(x0 + a * k, y + b * k) for a, b in q["pts"]], True)
                    break
        nc, nr = LY["tiles"][si]
        ww, wh, ov = LY["win_w"], LY["win_h"], LY["ov"]
        cv.color((0.31, 0.61, 0.94))
        cv.width(0.15)
        cv.raw("[1 0.8] 0 d")
        for r in range(nr):
            for c in range(nc):
                tx, ty = c * (ww - ov), sh["h"] - wh - r * (wh - ov)
                X0, Y0 = max(tx, 0), max(ty, 0)
                X1, Y1 = min(tx + ww, sh["w"]), min(ty + wh, sh["h"])
                cv.rect(x0 + X0 * k, y + Y0 * k, (X1 - X0) * k, (Y1 - Y0) * k)
                cv.text(x0 + (X0 + X1) / 2 * k, y + (Y0 + Y1) / 2 * k, f"{_row_label(r)}{c + 1}", 2.2, rgb=(0.2, 0.4, 0.8))
        cv.raw("[] 0 d")
        cv.text(x0 + bw / 2, y - 3.2, f"Plancha {si + 1} ({nc * nr} hojas)", 2.6)
    y -= 9
    # lista de piezas
    need(14)
    cv.text(10, y, "Piezas", 4, 0, "l", bold=True)
    y -= 5
    cols = [18, PW - 82, PW - 64, PW - 44]
    cv.text(10, y, "Nº", 2.8, 0, "l", bold=True)
    cv.text(cols[0], y, "Pieza", 2.8, 0, "l", bold=True)
    cv.text(cols[1], y, "Cant.", 2.8, 0, "l", bold=True)
    cv.text(cols[2], y, "Plancha", 2.8, 0, "l", bold=True)
    cv.text(cols[3], y, "Medidas (mm)", 2.8, 0, "l", bold=True)
    y -= 4
    for p in pl["parts"]:
        need(4)
        nm = p["name"] + (f" / {p['name_mirror']}" if p["mirror"] else "")
        cv.text(10, y, str(p.get("num") or ""), 2.7, 0, "l", bold=True)
        cv.text(cols[0], y, _trunc(nm, 2.7, cols[1] - cols[0] - 3), 2.7, 0, "l")
        cv.text(cols[1], y, f"×{p['qty']}", 2.7, 0, "l")
        cv.text(cols[2], y, ", ".join(map(str, p["sheets"])) or "—", 2.7, 0, "l")
        cv.text(cols[3], y, f"{p['dims'][0]:.0f} × {p['dims'][1]:.0f}", 2.7, 0, "l")
        y -= 3.7
    y -= 3
    for title, items in (("Materiales", sm["materials"]), ("Pasos", [f"{i + 1}. {s}" for i, s in enumerate(sm["steps"])]),
                         ("Avisos", pl["warnings"])):
        if not items:
            continue
        need(10)
        cv.text(10, y, title, 4, 0, "l", bold=True)
        y -= 5
        for it in items:
            lines = _wrap(it if title == "Pasos" else "• " + it, 2.8, PW - 24)
            need(4 * len(lines))
            for ln in lines:
                cv.text(12, y, ln, 2.8, 0, "l")
                y -= 3.9
        y -= 2
    need(70)
    cv.text(10, y, "Cómo leer los planos (la plancha vista de canto)", 4, 0, "l", bold=True)
    y -= 5
    y -= _how_to_read(cv, 10, y, PW - 20, pl["foam"]["thickness"], pl["foam"]["paper"])
    first = pages[0]
    for k in range(np_mark, len(first.ops)):                # nº de páginas de portada, ya conocido
        o = first.ops[k]
        if isinstance(o, bytes) and b"{np}" in o:
            first.ops[k] = o.replace(b"{np}", str(len(pages)).encode())
    for cvp in pages:
        cvp.text(PW / 2, 5, "Mech3D — Taller de aviones RC · planos de foamboard · medidas en mm", 2.4)
    return pages


def _wrap(s, size, width):
    words = str(_t(s)).split()
    lines, cur = [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if _tw(t, size) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines or [""]


def _trunc(s, size, width):
    s = _t(s)
    if _tw(s, size) <= width:
        return s
    while s and _tw(s + "…", size) > width:
        s = s[:-1]
    return s + "…"
