"""Taller de aviones RC: perfiles alares (airfoiltools.com y NACA de 4 dígitos), diseño paramétrico y piezas imprimibles.

No depende de FastAPI y NO se registra en el catálogo de piezas de Mech3D.
Coordenadas en mm: X desde la punta del morro hacia la cola, Y envergadura (+Y = ala derecha), Z arriba.
El contrato con la página (`app/static/plane/`) está en la especificación del taller: mismas fórmulas para que la vista
previa del navegador y las piezas reales calcen.
"""
import copy, hashlib, html, json, math, os, re, threading, time, urllib.request
from collections import OrderedDict

import numpy as np
from build123d import Compound, Matrix, Plane, Pos, Solid, Vector, Wire, export_step, export_stl
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
from OCP.ShapeFix import ShapeFix_Solid
from OCP.TopoDS import TopoDS

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AIRFOIL_DIR = os.path.join(ROOT, "data", "airfoils")
UA = "Mozilla/5.0 (Mech3D airfoil fetch)"
LIST_URL = "http://airfoiltools.com/search/airfoils"
SELIG_URL = "http://airfoiltools.com/airfoil/seligdatfile?airfoil={}"
LEDNICER_URL = "http://airfoiltools.com/airfoil/lednicerdatfile?airfoil={}"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-]{0,60}$")
NACA_RE = re.compile(r"^naca:(\d{4})$")
NPTS = 80                      # puntos por cara del perfil (espaciado coseno)
DENSITY = {"pla": 1.24, "lwpla": 0.8, "petg": 1.27}
MATERIAL_NAME = {"pla": "PLA", "lwpla": "LW-PLA (espumado)", "petg": "PETG"}
# Recomendados para principiantes (IDs comprobados en la lista de airfoiltools.com; «naca0012-il» no existe allí: es «n0012-il»)
POPULAR = [("clarky-il", "Clark Y — entrenador, fácil"), ("naca2412-il", "NACA 2412 — uso general"),
           ("naca4412-il", "NACA 4412 — vuelo lento, mucha sustentación"), ("s1223-il", "S1223 — carga pesada / muy lento"),
           ("e387-il", "E387 — planeador"), ("sd7037-il", "SD7037 — velero / planeador"), ("ag35-il", "AG35 — planeador ligero"),
           ("mh32-il", "MH32 — velero rápido"), ("rg15-il", "RG15 — velero rápido"), ("n0012-il", "NACA 0012 — acrobático (simétrico)"),
           ("naca:0009", "NACA 0009 — cola (simétrico)")]
POPULAR_NAMES = {"clarky-il": "CLARK Y AIRFOIL", "naca2412-il": "NACA 2412", "naca4412-il": "NACA 4412", "s1223-il": "S1223",
                 "e387-il": "E387", "sd7037-il": "SD7037-092-88", "ag35-il": "AG35", "mh32-il": "MH 32  8.7%", "rg15-il": "RG-15 8.9%",
                 "n0012-il": "NACA 0012 AIRFOILS"}
ALIASES = {"naca0012-il": "n0012-il"}
LOCAL_NACA = ["0006", "0009", "0010", "0012", "0015", "0018", "1408", "1410", "2408", "2410", "2412", "2415", "2418", "4409", "4412", "4415", "6409", "6412"]


class AirfoilError(Exception):
    """Perfil inexistente o inaccesible (la API la convierte en 404)."""


# ----------------------------------------------------------------------------------------------------------- perfiles
def cosine_grid(n):
    return 0.5 * (1.0 - np.cos(np.pi * np.arange(n) / (n - 1)))


def naca4_raw(code, n=200):
    """Puntos (orden Selig) de un NACA de 4 dígitos con borde de fuga cerrado."""
    m, p, t = int(code[0]) / 100.0, int(code[1]) / 10.0, int(code[2:]) / 100.0
    x = cosine_grid(n)
    yt = 5 * t * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4)
    if m > 0 and 0 < p < 1:
        yc = np.where(x < p, m / p ** 2 * (2 * p * x - x ** 2), m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x ** 2))
        dy = np.where(x < p, 2 * m / p ** 2 * (p - x), 2 * m / (1 - p) ** 2 * (p - x))
    else:
        yc, dy = np.zeros_like(x), np.zeros_like(x)
    th = np.arctan(dy)
    xu, zu = x - yt * np.sin(th), yc + yt * np.cos(th)
    xl, zl = x + yt * np.sin(th), yc - yt * np.cos(th)
    up = np.c_[xu, zu][::-1]
    lo = np.c_[xl, zl][1:]
    return np.vstack([up, lo])


def parse_dat(text):
    """Formato Selig (TE→extradós→LE→intradós→TE) o Lednicer (2ª línea «n_up n_lo», extradós e intradós de LE a TE)."""
    lines = [l.strip() for l in text.replace("\r", "").split("\n")]
    name = lines[0] if lines else ""
    nums = []
    for l in lines[1:]:
        parts = l.replace(",", " ").split()
        if len(parts) < 2:
            nums.append(None)
            continue
        try:
            nums.append((float(parts[0]), float(parts[1])))
        except ValueError:
            nums.append(None)
    rows = [v for v in nums if v is not None]
    if len(rows) < 10:
        raise AirfoilError("el archivo no tiene coordenadas de perfil")
    if rows[0][0] > 1.5 and rows[0][1] > 1.5:          # Lednicer
        nu, nl = int(round(rows[0][0])), int(round(rows[0][1]))
        pts = rows[1:]
        if len(pts) < nu + nl - 1:
            raise AirfoilError("archivo Lednicer incompleto")
        up, lo = pts[:nu], pts[nu:nu + nl]
        sel = list(reversed(up)) + lo[1:]
    else:
        sel = rows
    return name, np.array(sel, float)


def _mono(P):
    keep = [0]
    for k in range(1, len(P)):
        if P[k, 0] > P[keep[-1], 0] + 1e-9:
            keep.append(k)
    return P[keep]


def resample(raw, n=NPTS):
    """Normaliza (LE en (0,0), TE en (1,0)), remuestrea cada cara con espaciado coseno y cierra el borde de fuga.
    Devuelve (xs, zu, zl) con n puntos de LE a TE."""
    P = np.asarray(raw, float)
    keep = [0]
    for k in range(1, len(P)):
        if np.hypot(*(P[k] - P[keep[-1]])) > 1e-9:
            keep.append(k)
    P = P[keep]
    i = int(np.argmin(P[:, 0]))
    if i == 0 or i == len(P) - 1:
        raise AirfoilError("orden de puntos no reconocido")
    le = P[i]
    te = 0.5 * (P[0] + P[-1])
    v = te - le
    ch = float(np.hypot(*v))
    if ch < 1e-9:
        raise AirfoilError("cuerda nula")
    ang = math.atan2(v[1], v[0])
    ca, sa = math.cos(-ang), math.sin(-ang)
    Q = (P - le) @ np.array([[ca, sa], [-sa, ca]]) / ch
    a, b = Q[:i + 1][::-1], Q[i:]           # LE→TE
    if a[:, 1].mean() < b[:, 1].mean():
        a, b = b, a
    xs = cosine_grid(n)
    zu = np.interp(xs, *_mono(a).T)
    zl = np.interp(xs, *_mono(b).T)
    zm = 0.5 * (zu[-1] + zl[-1])
    zu = zu - (zu[-1] - zm) * xs
    zl = zl - (zl[-1] - zm) * xs
    zu[0] = zl[0] = 0.0
    zl = np.minimum(zl, zu)
    if (zu - zl).max() < 0.005:
        raise AirfoilError("perfil demasiado delgado")
    return xs, zu, zl


def _http_get(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise AirfoilError("respuesta demasiado grande")
    return data.decode("utf-8", "replace")


_af_cache: dict = {}
_af_lock = threading.Lock()


def canonical_id(aid):
    aid = (aid or "").strip().lower()
    return ALIASES.get(aid, aid)


def get_airfoil(aid):
    """{'id','name','xs','zu','zl'} (numpy). Descarga y guarda el .dat en data/airfoils/ si hace falta."""
    aid = canonical_id(aid)
    with _af_lock:
        if aid in _af_cache:
            return _af_cache[aid]
    m = NACA_RE.match(aid)
    if m:
        name, raw = f"NACA {m.group(1)}", naca4_raw(m.group(1))
    else:
        if not ID_RE.match(aid):
            raise AirfoilError(f"«{aid}» no es un nombre de perfil válido")
        os.makedirs(AIRFOIL_DIR, exist_ok=True)
        path = os.path.join(AIRFOIL_DIR, aid + ".dat")
        text = None
        if os.path.exists(path):
            text = open(path, encoding="utf-8", errors="replace").read()
        else:
            err = None
            for url in (SELIG_URL, LEDNICER_URL):
                try:
                    t = _http_get(url.format(aid), 300_000)
                    if "<html" in t[:2000].lower():
                        continue                       # airfoiltools devuelve una página HTML si el perfil no existe
                    parse_dat(t)
                    text = t
                    break
                except AirfoilError as e:
                    err = e
                except Exception as e:                  # sin red, DNS, timeout...
                    err = e
            if text is None:
                if err is not None and not isinstance(err, AirfoilError):
                    raise AirfoilError(f"No hay conexión con airfoiltools.com y el perfil «{aid}» no está guardado en este equipo.")
                raise AirfoilError(f"El perfil «{aid}» no existe en airfoiltools.com.")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        name, raw = parse_dat(text)
    xs, zu, zl = resample(raw)
    af = {"id": aid, "name": name or aid, "xs": xs, "zu": zu, "zl": zl}
    with _af_lock:
        _af_cache[aid] = af
    return af


def airfoil_info(aid):
    af = get_airfoil(aid)
    xs, zu, zl = af["xs"], af["zu"], af["zl"]
    th = zu - zl
    mid = 0.5 * (zu + zl)
    kt, kc = int(np.argmax(th)), int(np.argmax(np.abs(mid)))
    pts = [[round(float(x), 5), round(float(z), 5)] for x, z in zip(xs[::-1], zu[::-1])]
    pts += [[round(float(x), 5), round(float(z), 5)] for x, z in zip(xs[1:], zl[1:])]
    return {"id": af["id"], "name": af["name"], "pts": pts, "thickness": round(float(th[kt]) * 100, 2),
            "thickness_x": round(float(xs[kt]) * 100, 1), "camber": round(float(mid[kc]) * 100, 2), "camber_x": round(float(xs[kc]) * 100, 1)}


_LINK_RE = re.compile(r'<a href="/airfoil/details\?airfoil=([^"&]+)">([^<]*)</a>')


def airfoil_list():
    """Lista de airfoiltools.com (cacheada en data/airfoils/_list.json) + NACA locales; sin red devuelve recomendados + NACA."""
    os.makedirs(AIRFOIL_DIR, exist_ok=True)
    path = os.path.join(AIRFOIL_DIR, "_list.json")
    items, offline = None, False
    if os.path.exists(path):
        try:
            items = json.load(open(path, encoding="utf-8"))
        except Exception:
            items = None
    if not items:
        try:
            page = _http_get(LIST_URL, 5_000_000)
            items, seen = [], set()
            for aid, label in _LINK_RE.findall(page):
                aid = html.unescape(aid).strip().lower()
                if not ID_RE.match(aid) or aid in seen:
                    continue
                seen.add(aid)
                label = html.unescape(label).strip()
                nm = label.split(" - ", 1)[1].strip() if " - " in label else label
                items.append({"id": aid, "name": nm})
            if len(items) < 100:
                raise AirfoilError("lista incompleta")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False)
        except Exception:
            offline = True
            items = [{"id": a, "name": POPULAR_NAMES.get(a, a)} for a, _ in POPULAR if not a.startswith("naca:")]
    naca = [{"id": f"naca:{c}", "name": f"NACA {c} (generado)"} for c in LOCAL_NACA]
    popular = []
    for a, label in POPULAR:
        nm = next((i["name"] for i in items if i["id"] == a), None) or POPULAR_NAMES.get(a) or (f"NACA {a[5:]}" if a.startswith("naca:") else a)
        popular.append({"id": a, "name": nm, "label": label})
    return {"items": naca + items, "popular": popular, "source": "airfoiltools.com", "offline": offline}


# ----------------------------------------------------------------------------------------------------------- diseño
DEFAULT_DESIGN = {
    "version": 1, "name": "Mi avión",
    "wing": {"airfoil": "clarky-il", "tip_airfoil": None, "span": 1000, "root_chord": 200, "tip_chord": 140,
             "sweep": 0, "dihedral": 3, "twist": -2, "x": 140, "z": 25,
             "structure": {"mode": "shell", "wall": 0.8, "rib_spacing": 70, "rib_t": 0.8, "rib_stations": None},
             "spars": [{"pos": 0.28, "d": 6}],
             "ailerons": {"on": True, "hinge": 0.75, "start": 0.45, "end": 0.95, "gap": 0.8}},
    "htail": {"on": True, "airfoil": "naca:0009", "span": 360, "root_chord": 110, "tip_chord": 80, "sweep": 15, "dihedral": 0,
              "x": 640, "z": 10, "structure": {"mode": "solid"}, "spars": [], "elevator": {"on": True, "hinge": 0.7, "gap": 0.8}},
    "vtail": {"on": True, "airfoil": "naca:0009", "height": 150, "root_chord": 120, "tip_chord": 70, "sweep": 40, "x": 630, "z": 20,
              "structure": {"mode": "solid"}, "rudder": {"on": True, "hinge": 0.7, "gap": 0.8}},
    "fuselage": {"on": True, "length": 760, "width": 70, "height": 80, "nose": 140, "tail_w": 18, "tail_h": 24, "round": 0.6, "wall": 0.8,
                 "firewall": {"on": True, "pattern": "16x19", "shaft": 8}, "hatch": {"on": True, "x0": 40, "len": 120}},
    "print": {"bed": [220, 220, 250], "joint": "tenon", "clear": 0.2, "tenon_len": 12, "pin_d": 3, "pin_count": 2, "material": "pla", "fit_diagonal": True},
    "cuts": {"wing": [250], "htail": [], "vtail": [], "fuselage": [300, 520]},
    "mass": {"target_g": 900},
}


def _merge(base, new):
    if not isinstance(new, dict):
        return base
    out = {}
    for k, v in base.items():
        if k in new:
            nv = new[k]
            if isinstance(v, dict):
                out[k] = _merge(v, nv) if isinstance(nv, dict) else v
            elif v is None or isinstance(v, (list, str)):
                out[k] = nv
            else:
                out[k] = nv
        else:
            out[k] = copy.deepcopy(v)
    for k, v in new.items():
        if k not in out:
            out[k] = v
    return out


def _f(v, d, lo, hi):
    try:
        v = float(v)
        if not math.isfinite(v):
            raise ValueError
    except (TypeError, ValueError):
        v = float(d)
    return min(max(v, lo), hi)


def _b(v, d=True):
    if isinstance(v, bool):
        return v
    if v in ("true", "1", 1):
        return True
    if v in ("false", "0", 0):
        return False
    return d


def _surf_struct(s, d):
    s = s if isinstance(s, dict) else {}
    mode = s.get("mode", d.get("mode", "solid"))
    rt = _f(s.get("rib_t", 0.8), 0.8, 0.4, 10)
    rsx = None                                     # costillas puestas a mano (estaciones > 0; se espejan) o None = automáticas
    if isinstance(s.get("rib_stations"), list):
        vals = sorted(v for v in (_f(x, -1, -1, 5000) for x in s["rib_stations"][:200]) if v > 0)
        rsx = []
        for v in vals:
            if not rsx or v - rsx[-1] >= rt + 2:
                rsx.append(round(v, 1))
    # skeleton = esqueleto sin piel, geodesic = piel + costillas a ±45° (anexo 3, mech3d/aircraft_ctx.py)
    return {"mode": mode if mode in ("shell", "solid", "skeleton", "geodesic") else "solid", "wall": _f(s.get("wall", 0.8), 0.8, 0.4, 5),
            "rib_spacing": _f(s.get("rib_spacing", 70), 70, 10, 1000), "rib_t": rt, "rib_stations": rsx}


def _rib_positions(stc, L):
    """Estaciones de las costillas (mm desde la raíz): las elegidas (rib_stations) o automáticas cada rib_spacing."""
    if isinstance(stc.get("rib_stations"), list):
        return [v for v in stc["rib_stations"] if 0 < v < L]
    rs = stc["rib_spacing"]
    return [k * rs for k in range(1, int(L / rs) + 2)]


def _spars(lst):
    out = []
    for sp in (lst if isinstance(lst, list) else [])[:3]:
        if isinstance(sp, dict):
            o = {"pos": _f(sp.get("pos", 0.28), 0.28, 0.05, 0.9), "d": _f(sp.get("d", 6), 6, 1, 30)}
            k = sp.get("kind", "tube")                 # tube | rod | strip (pletina d × h) | printed (viga impresa) — anexo 3
            if k in ("rod", "strip", "printed"):
                o["kind"] = k
                if k == "strip":
                    o["h"] = None if sp.get("h") in (None, "") else _f(sp.get("h"), 6, 1, 60)
            out.append(o)
    return out


def _af_id(v, d):
    v = canonical_id(v) if isinstance(v, str) and v.strip() else d
    if not (ID_RE.match(v) or NACA_RE.match(v)):
        raise ValueError(f"perfil no válido: «{v}»")
    return v


def _cuts(lst, lo, hi, minsep=10.0):
    vals = []
    for v in (lst if isinstance(lst, list) else []):
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(v) and lo + minsep <= v <= hi - minsep:
            vals.append(round(v, 2))
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] >= minsep:
            out.append(v)
    return out[:20]


# --- v3: forma en planta, más alas y tipos de cola (docs/avion/specs/plane_spec_v3.md)
SHAPES = ("trap", "panels", "elliptic", "delta")
ELL_T = (0.0, 0.2, 0.4, 0.55, 0.7, 0.8, 0.88, 0.94, 0.975, 0.99, 1.0)
ELL_TIP = 0.12                           # cuerda de la punta de un ala elíptica (fracción de la raíz)


def ell_chord(t):
    """Cuerda de la planta elíptica en t (fracción de la raíz). Los últimos 2,5 % bajan rectos hasta ELL_TIP: así la punta acaba redondeada, sin muñón."""
    return max(math.sqrt(max(1 - t * t, 0.0)), 0.22 - (0.22 - ELL_TIP) * max(t - 0.975, 0.0) / 0.025)

TAILS = ("conventional", "t", "cruciform", "v", "inv_v", "twin", "h", "none")
ROLES = ("upper", "lower", "middle", "canard", "tandem")
WING_KINDS = ("wing", "wing2", "wing3")
SURF_ORDER = ("wing", "wing2", "wing3", "htail", "vtail")
BODY_KEYS = ("engines", "gear", "struts", "paint")
BODY_FUS = ("kind", "sections", "canopy", "cowl", "boom", "booms")
BREAK_DEG = 1.0                 # cambio de diedro (°) a partir del cual hay corte obligatorio


def _norm_plan(s, o, dmin=-15.0, dmax=20.0):
    """Forma en planta (shape, panels, ell_ref, tip) e incidencia de una superficie horizontal, ya acotadas. o = superficie normalizada."""
    L = o["span"] / 2
    shape = s.get("shape") if s.get("shape") in SHAPES else "trap"
    o["shape"] = shape
    pans = []
    if shape == "panels":
        raw = [p for p in (s.get("panels") if isinstance(s.get("panels"), list) else [])[:12] if isinstance(p, dict)]
        raw = sorted(raw, key=lambda p: _f(p.get("y", 0), 0, 0, 1e5))
        dih, last = o["dihedral"], 0.0
        for p in raw:
            y = _f(p.get("y", L / 2), L / 2, 10, max(L - 10, 10))
            if y - last < 10 or y > L - 10 or len(pans) >= 5:
                continue
            dih = _f(p.get("dihedral", dih), dih, -45, 60)
            pans.append({"y": round(y, 3), "chord": _f(p.get("chord"), o["root_chord"] + (o["tip_chord"] - o["root_chord"]) * y / L, 10, 1000),
                         "x": _f(p.get("x"), o["sweep"] * y / L, -800, 1500), "dihedral": dih})
            last = y
    o["panels"] = pans
    o["ell_ref"] = _f(s.get("ell_ref", 0.3), 0.3, 0, 1)
    o["tip"] = s.get("tip") if s.get("tip") in ("round", "raked") else "square"
    o["incidence"] = _f(s.get("incidence", 0), 0, -15, 15)
    if shape == "elliptic":
        o["tip_chord"] = round(ELL_TIP * o["root_chord"], 4)
    return o


def plan_nodes(p):
    """Planta resuelta de una superficie horizontal: [(y, cuerda, retraso del BA, diedro °)] de la raíz a la punta; lineal entre nodos."""
    L, cr, ct, sw, dih = p["span"] / 2, p["root_chord"], p["tip_chord"], p["sweep"], p.get("dihedral", 0.0)
    shape = p.get("shape", "trap")
    if shape == "elliptic":
        ref = p.get("ell_ref", 0.3)
        out = []
        for t in ELL_T:
            c = cr * ell_chord(t)
            out.append((t * L, c, ref * (cr - c) + sw * t, dih))
        return out
    base = [(0.0, cr, 0.0, dih)]
    if shape == "panels":
        base += [(q["y"], q["chord"], q["x"], q["dihedral"]) for q in p.get("panels") or []]
    yi = base[-1][0]
    base.append((L, ct, sw, base[-1][3]))
    tip = p.get("tip", "square")
    if tip not in ("round", "raked"):
        return base
    e = tip_len(p, yi)
    ys = [b[0] for b in base]
    out = [b for b in base[:-1]]
    for u in ((0.0, 0.35, 0.6, 0.8, 0.93, 1.0) if tip == "round" else (0.0, 1.0)):
        y = L - e + u * e
        cl, xo = float(np.interp(y, ys, [b[1] for b in base])), float(np.interp(y, ys, [b[2] for b in base]))
        if tip == "round":
            c = cl * (0.35 + 0.65 * math.sqrt(max(1 - u * u, 0.0)))
            xo += 0.4 * (cl - c)
        else:
            c = cl * (1 - 0.5 * u)
            xo += 0.5 * u * cl
        out.append((y, c, xo, base[-1][3]))
    return out


def tip_len(p, yi=None):
    """Largo (mm de semiala) de la puntera redonda o en flecha; 0 si la punta es recta."""
    L, ct, tip = p["span"] / 2, p["tip_chord"], p.get("tip", "square")
    if tip not in ("round", "raked") or p.get("shape") == "elliptic":
        return 0.0
    if yi is None:
        yi = max([q["y"] for q in p.get("panels") or []], default=0.0) if p.get("shape") == "panels" else 0.0
    e = min(0.35 * ct, 0.2 * L) if tip == "round" else min(0.6 * ct, 0.25 * L)
    return min(e, 0.9 * (L - yi))


def _norm_extra_wing(k, raw, o):
    """wing2 / wing3 (biplano, triplano, canard, tándem): mismos campos que `wing`; lo que falta se copia de ella."""
    raw = raw if isinstance(raw, dict) else {}
    on = _b(raw.get("on"), False)
    role = raw.get("role") if raw.get("role") in ROLES else ("upper" if k == "wing2" else "middle")
    if not on:
        return {"on": False, "role": role}
    w = o["wing"]
    base = {q: copy.deepcopy(w[q]) for q in ("airfoil", "tip_airfoil", "span", "root_chord", "tip_chord", "sweep", "dihedral", "twist", "x", "z",
                                            "structure", "spars", "shape", "panels", "ell_ref", "tip", "incidence")}
    base["incidence"] = 0.0
    base["ailerons"] = dict(w["ailerons"], on=False)
    base["controls"] = None
    cr = w["root_chord"]
    if role == "middle":
        w2 = o.get("wing2") or {}
        if w2.get("on"):
            base["x"], base["z"] = 0.5 * (w["x"] + w2["x"]), 0.5 * (w["z"] + w2["z"])
        else:
            base["z"] = w["z"] + cr
    elif role == "tandem":
        base["x"], base["z"] = w["x"] + 2.5 * cr, w["z"] + 0.3 * cr
    elif role == "canard":
        base.update(span=0.4 * w["span"], root_chord=0.6 * cr, tip_chord=0.6 * w["tip_chord"], x=40.0, dihedral=0.0, twist=0.0, sweep=0.0,
                    shape="trap", panels=[], controls=[{"id": "e1", "type": "elevator", "start": 0.12, "end": 0.95, "hinge": 0.7, "gap": 0.8}])
    elif role == "lower":
        base["z"] = w["z"] - cr
    else:
        base["x"], base["z"] = w["x"] - 0.15 * cr, w["z"] + cr
    m = _merge(base, raw)
    q = {"on": True, "role": role, "airfoil": _af_id(m.get("airfoil"), w["airfoil"]), "tip_airfoil": None,
         "span": _f(m["span"], w["span"], 60, 5000), "root_chord": _f(m["root_chord"], cr, 20, 1000), "tip_chord": _f(m["tip_chord"], cr, 10, 1000),
         "sweep": _f(m["sweep"], 0, -500, 1500), "dihedral": _f(m["dihedral"], 0, -15, 20), "twist": _f(m["twist"], 0, -10, 10),
         "x": _f(m["x"], base["x"], -1000, 5000), "z": _f(m["z"], base["z"], -800, 800),
         "structure": _surf_struct(m.get("structure"), {"mode": "shell"}), "spars": _spars(m.get("spars"))}
    if m.get("tip_airfoil"):
        q["tip_airfoil"] = _af_id(m["tip_airfoil"], q["airfoil"])
    a = m.get("ailerons") if isinstance(m.get("ailerons"), dict) else {}
    st = _f(a.get("start", 0.45), 0.45, 0, 0.9)
    q["ailerons"] = {"on": _b(a.get("on"), False), "hinge": _f(a.get("hinge", 0.75), 0.75, 0.4, 0.95), "start": st,
                     "end": _f(a.get("end", 0.95), 0.95, st + 0.05, 1.0), "gap": _f(a.get("gap", 0.8), 0.8, 0.1, 5), "servo": a.get("servo")}
    q["controls"] = m.get("controls")                       # la valida aircraft_ctx.normalize
    return _norm_plan(m, q)


def _norm_v3(D, o):
    """Campos v3 de un avión clásico: planta, incidencia, wing2/wing3, tipo de cola. Con un diseño v1/v2 todo queda en su valor neutro."""
    _norm_plan(D["wing"], o["wing"])
    _norm_plan(D["htail"], o["htail"])
    for k in ("wing2", "wing3"):
        o[k] = _norm_extra_wing(k, D.get(k), o)
    T = D.get("tail") if isinstance(D.get("tail"), dict) else {}
    typ = T.get("type") if T.get("type") in TAILS else "conventional"
    h, v = o["htail"], o["vtail"]
    t = {"type": typ, "vangle": _f(T.get("vangle", 38), 38, 10, 60), "fins": 1, "fin_y": _f(T.get("fin_y", 0), 0, 0, 3000),
         "cant": _f(T.get("cant", 0), 0, -30, 45), "ventral": _f(T.get("ventral", 0), 0, 0, 0.5)}
    if typ in ("twin", "h"):
        t["fins"] = 2
    elif typ == "none":
        t["fins"] = 2 if _f(T.get("fins", 1), 1, 0, 2) >= 1.5 else 1
    if typ in ("v", "inv_v"):
        v["on"] = False
        h["on"] = True
    elif typ == "none":
        h["on"] = False
    if typ in ("t", "cruciform", "h") and h["on"] and v["on"]:
        if typ == "t":
            h["z"] = v["z"] + v["height"]
        elif typ == "cruciform":
            if not 0.3 <= (h["z"] - v["z"]) / v["height"] <= 0.7:
                h["z"] = v["z"] + 0.5 * v["height"]
        else:
            nd = plan_nodes(h)
            t["fin_y"] = h["span"] / 2
            v["z"] = h["z"] + sum(math.tan(math.radians(a[3])) * (b[0] - a[0]) for a, b in zip(nd[:-1], nd[1:]))
    if t["fins"] == 2 and t["fin_y"] < 5:                   # dos derivas en el mismo sitio no se pueden construir
        host = h if h["on"] else o["wing"]
        t["fin_y"] = round(0.35 * host["span"], 1) if h["on"] else round(0.3 * host["span"], 1)
    if t["fins"] == 1:
        t["fin_y"] = 0.0
        t["cant"] = 0.0
    o["tail"] = t
    c = D["cuts"] if isinstance(D.get("cuts"), dict) else {}
    for k in ("wing2", "wing3"):
        o["cuts"][k] = _cuts(c.get(k), 0, o[k]["span"] / 2) if o[k]["on"] else []
    return o


def _body():
    """mech3d/aircraft_body.py (fuselajes, motores, tren, montantes…), o None si no está (o MECH3D_PLANE_NOBODY=1, para probar sólo las superficies)."""
    if os.environ.get("MECH3D_PLANE_NOBODY"):
        return None
    try:
        from mech3d import aircraft_body
        return aircraft_body
    except ModuleNotFoundError as e:
        if e.name and "aircraft_body" in e.name:
            return None
        raise


def _twin():
    from mech3d import aircraft_twin                        # dos cuerpos completos (fuselage.twin)
    return aircraft_twin


def _hook(name):
    b = _body()
    return getattr(b, name, None) if b is not None else None


def _wants_body(D):
    f = D.get("fuselage") if isinstance(D.get("fuselage"), dict) else {}
    return any(isinstance(D.get(k), dict) for k in BODY_KEYS) or any(f.get(k) not in (None, "classic") for k in BODY_FUS) or bool(_twin().y_of(D))


def is_v3(d):
    """¿El diseño (normalizado) usa algo que no existía en v1/v2? Con False todo pasa por el camino de siempre."""
    if d.get("type") == "flying_wing":
        return False
    t = d.get("tail") or {}
    if t.get("type", "conventional") != "conventional" or t.get("ventral"):
        return True
    if any((d.get(k) or {}).get("on") for k in ("wing2", "wing3")):
        return True
    for k in ("wing", "htail"):
        s = d[k]
        if s.get("shape", "trap") != "trap" or s.get("tip", "square") != "square" or s.get("incidence"):
            return True
    f = d["fuselage"]
    if f.get("kind") not in (None, "classic") or f.get("sections"):
        return True
    if (f.get("canopy") or {}).get("on") or (f.get("cowl") or {}).get("kind", "none") != "none":
        return True
    if (f.get("booms") or {}).get("on") or (d.get("struts") or {}).get("on"):
        return True
    return (d.get("engines") or {}).get("layout", "nose") != "nose" or (d.get("gear") or {}).get("kind", "none") != "none"


def normalize_design(d):
    """Rellena con los valores por defecto, valida y acota. Lanza ValueError con texto en español."""
    if not isinstance(d, dict):
        raise ValueError("el diseño debe ser un objeto JSON")
    fwing = d.get("type") == "flying_wing"                  # ala volante: valores por defecto de su plantilla (mech3d/aircraft_fw.py)
    if fwing:
        from mech3d import aircraft_fw
        d = aircraft_fw.prefill(d)
    D = _merge(DEFAULT_DESIGN, d)
    o = {"version": 1, "name": str(D.get("name") or "Mi avión")[:80]}
    w = D["wing"]
    o["wing"] = {"airfoil": _af_id(w.get("airfoil"), "clarky-il"), "tip_airfoil": None,
                 "span": _f(w["span"], 1000, 100, 5000), "root_chord": _f(w["root_chord"], 200, 20, 1000),
                 "tip_chord": _f(w["tip_chord"], 140, 10, 1000), "sweep": _f(w["sweep"], 0, -500, 1500),
                 "dihedral": _f(w["dihedral"], 3, -15, 20), "twist": _f(w["twist"], -2, -10, 10),
                 "x": _f(w["x"], 140, -1000, 5000), "z": _f(w["z"], 25, -500, 500),
                 "structure": _surf_struct(w.get("structure"), {"mode": "shell"}), "spars": _spars(w.get("spars"))}
    if w.get("tip_airfoil"):
        o["wing"]["tip_airfoil"] = _af_id(w["tip_airfoil"], o["wing"]["airfoil"])
    a = w.get("ailerons") if isinstance(w.get("ailerons"), dict) else {}
    st = _f(a.get("start", 0.45), 0.45, 0, 0.9)
    o["wing"]["ailerons"] = {"on": _b(a.get("on", True)), "hinge": _f(a.get("hinge", 0.75), 0.75, 0.4, 0.95),
                             "start": st, "end": _f(a.get("end", 0.95), 0.95, st + 0.05, 1.0), "gap": _f(a.get("gap", 0.8), 0.8, 0.1, 5)}
    h = D["htail"]
    e = h.get("elevator") if isinstance(h.get("elevator"), dict) else {}
    o["htail"] = {"on": _b(h.get("on", True)), "airfoil": _af_id(h.get("airfoil"), "naca:0009"),
                  "span": _f(h["span"], 360, 50, 3000), "root_chord": _f(h["root_chord"], 110, 15, 800),
                  "tip_chord": _f(h["tip_chord"], 80, 10, 800), "sweep": _f(h["sweep"], 15, -300, 1000),
                  "dihedral": _f(h.get("dihedral", 0), 0, -20, 45), "x": _f(h["x"], 640, -1000, 6000), "z": _f(h["z"], 10, -500, 500),
                  "structure": _surf_struct(h.get("structure"), {"mode": "solid"}), "spars": _spars(h.get("spars")),
                  "elevator": {"on": _b(e.get("on", True)), "hinge": _f(e.get("hinge", 0.7), 0.7, 0.4, 0.95), "gap": _f(e.get("gap", 0.8), 0.8, 0.1, 5)}}
    v = D["vtail"]
    r = v.get("rudder") if isinstance(v.get("rudder"), dict) else {}
    o["vtail"] = {"on": _b(v.get("on", True)), "airfoil": _af_id(v.get("airfoil"), "naca:0009"),
                  "height": _f(v["height"], 150, 20, 1500), "root_chord": _f(v["root_chord"], 120, 15, 800),
                  "tip_chord": _f(v["tip_chord"], 70, 10, 800), "sweep": _f(v["sweep"], 40, -300, 1000),
                  "x": _f(v["x"], 630, -1000, 6000), "z": _f(v["z"], 20, -500, 500),
                  "structure": _surf_struct(v.get("structure"), {"mode": "solid"}), "spars": _spars(v.get("spars")),
                  "rudder": {"on": _b(r.get("on", True)), "hinge": _f(r.get("hinge", 0.7), 0.7, 0.4, 0.95), "gap": _f(r.get("gap", 0.8), 0.8, 0.1, 5)}}
    f = D["fuselage"]
    L = _f(f["length"], 760, 100, 4000)
    W, H = _f(f["width"], 70, 10, 600), _f(f["height"], 80, 10, 600)
    fw = f.get("firewall") if isinstance(f.get("firewall"), dict) else {}
    ht = f.get("hatch") if isinstance(f.get("hatch"), dict) else {}
    pat = str(fw.get("pattern", "16x19"))
    if not re.match(r"^\d{1,2}(\.\d)?x\d{1,2}(\.\d)?$", pat):
        pat = "16x19"
    hx0 = _f(ht.get("x0", 40), 40, 0, L - 20)
    o["fuselage"] = {"on": _b(f.get("on", True)), "length": L, "width": W, "height": H, "nose": _f(f["nose"], 140, 0, 0.8 * L),
                     "tail_w": _f(f["tail_w"], 18, 2, W), "tail_h": _f(f["tail_h"], 24, 2, H), "round": _f(f["round"], 0.6, 0, 1),
                     "wall": _f(f["wall"], 0.8, 0.4, 5),
                     "firewall": {"on": _b(fw.get("on", True)), "pattern": pat, "shaft": _f(fw.get("shaft", 8), 8, 0, 40)},
                     "hatch": {"on": _b(ht.get("on", True)), "x0": hx0, "len": _f(ht.get("len", 120), 120, 15, L - hx0 - 5)}}
    p = D["print"]
    bed = p.get("bed") if isinstance(p.get("bed"), list) and len(p.get("bed")) == 3 else [220, 220, 250]
    joint = p.get("joint") if p.get("joint") in ("tenon", "pins", "none") else "tenon"
    o["print"] = {"bed": [_f(bed[0], 220, 50, 2000), _f(bed[1], 220, 50, 2000), _f(bed[2], 250, 50, 2000)], "joint": joint,
                  "clear": _f(p.get("clear", 0.2), 0.2, 0, 1.5), "tenon_len": _f(p.get("tenon_len", 12), 12, 3, 80),
                  "pin_count": int(_f(p.get("pin_count", 2), 2, 1, 3)),
                  "pin_d": _f(p.get("pin_d", 3), 3, 1, 12), "material": p.get("material") if p.get("material") in DENSITY else "pla",
                  "fit_diagonal": _b(p.get("fit_diagonal", True))}
    if p.get("fit") == 2 and not fwing:                     # encajes repasados: lo ponen los aviones NUEVOS de la página; sin él, un diseño guardado da las piezas de siempre
        o["print"]["fit"] = 2
    c = D["cuts"] if isinstance(D.get("cuts"), dict) else {}
    o["cuts"] = {"wing": _cuts(c.get("wing"), 0, o["wing"]["span"] / 2), "htail": _cuts(c.get("htail"), 0, o["htail"]["span"] / 2),
                 "vtail": _cuts(c.get("vtail"), 0, o["vtail"]["height"]), "fuselage": _cuts(c.get("fuselage"), 0, L)}
    m = D["mass"] if isinstance(D.get("mass"), dict) else {}
    o["mass"] = {"target_g": _f(m.get("target_g", 900), 900, 10, 100000)}
    if fwing:
        o = aircraft_fw.normalize_extra(D, o)
    else:
        o = _norm_v3(D, o)
    from mech3d import aircraft_ctx                         # mandos como lista (wing.controls) y servos (anexo 3)
    o = aircraft_ctx.normalize(D, o)
    if _wants_body(D):                                      # fuselajes, motores, tren, montantes, pintura (aircraft_body)
        fn = _hook("normalize")
        if fn is not None and not fwing:
            o = fn(D, o) or o
        elif isinstance(D.get("paint"), dict):
            o["paint"] = {k: str(v)[:24] for k, v in D["paint"].items() if isinstance(v, str) and k in ("scheme", "c1", "c2", "c3")}
    if not fwing and is_v3(o):                              # larguero que acaba antes de la punta (spars[].end; en v1/v2 nunca se tuvo en cuenta)
        for k in SURF_ORDER:
            raw = D.get(k) if isinstance(D.get(k), dict) else {}
            for sp, q in zip([x for x in raw.get("spars") or [] if isinstance(x, dict)], (o.get(k) or {}).get("spars") or []):
                if sp.get("end") is not None and _f(sp["end"], 1.0, 0.2, 1.0) < 0.995:
                    q["end"] = _f(sp["end"], 1.0, 0.2, 1.0)
    o = _mnd().normalize(D, o)                              # bisagras, larguero recto y estabilizador de una pieza (aircraft_mandos)
    if isinstance(D.get("radio"), dict):                    # servos y mandos (radio_links): sólo si el diseño los trae
        from mech3d import radio_links
        o = radio_links.attach(D, o)
    return o


def design_hash(d):
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


# ----------------------------------------------------------------------------------------------------------- datos de vuelo
def _trap(span, cr, ct, x, sweep):
    S = span * (cr + ct) / 2
    lam = ct / cr
    mac = 2 / 3 * cr * (1 + lam + lam ** 2) / (1 + lam)
    y = span / 6 * (1 + 2 * lam) / (1 + lam)
    return S, mac, y, x + sweep * y / (span / 2)


def flight_stats(d, clearance=True):
    """Datos de vuelo. clearance=False: sin la altura de la hélice (la pide así aircraft_body, que coloca el tren con el CG de aquí)."""
    if d.get("type") == "flying_wing":                      # ala volante: punto neutro, CG con margen, Panknin… (aircraft_fw)
        from mech3d import aircraft_aero, aircraft_fw
        return aircraft_aero.extend_fw(d, aircraft_fw.fw_stats(d))
    w, h, v = d["wing"], d["htail"], d["vtail"]
    S, mac, ymac, xmac = _trap(w["span"], w["root_chord"], w["tip_chord"], w["x"], w["sweep"])
    x25 = xmac + 0.25 * mac
    st = {"wing_area_dm2": round(S / 1e4, 2), "aspect_ratio": round(w["span"] ** 2 / S, 2), "mac": round(mac, 1),
          "mac_x": round(xmac, 1), "mac_y": round(ymac, 1), "cg_x": round(xmac + 0.28 * mac, 1),
          "cg_min": round(xmac + 0.25 * mac, 1), "cg_max": round(xmac + 0.33 * mac, 1),
          "wing_loading": round(d["mass"]["target_g"] / (S / 1e4), 1), "target_g": d["mass"]["target_g"],
          "htail_area_dm2": None, "lh": None, "vh": None, "vtail_area_dm2": None, "lv": None, "vv": None}
    if h["on"]:
        Sh, mach, _, xmach = _trap(h["span"], h["root_chord"], h["tip_chord"], h["x"], h["sweep"])
        lh = xmach + 0.25 * mach - x25
        st.update(htail_area_dm2=round(Sh / 1e4, 2), lh=round(lh, 1), vh=round(Sh * lh / (S * mac), 3))
    if v["on"]:
        cr, ct, H = v["root_chord"], v["tip_chord"], v["height"]
        Sv = H * (cr + ct) / 2
        lam = ct / cr
        macv = 2 / 3 * cr * (1 + lam + lam ** 2) / (1 + lam)
        zm = H / 3 * (1 + 2 * lam) / (1 + lam)
        lv = v["x"] + v["sweep"] * zm / H + 0.25 * macv - x25
        st.update(vtail_area_dm2=round(Sv / 1e4, 2), lv=round(lv, 1), vv=round(Sv * lv / (S * w["span"]), 4))
    from mech3d import aircraft_aero                        # v3: punto neutro, margen, varias alas, tipos de cola… (§2)
    return aircraft_aero.extend_stats(d, st, clearance)


# ----------------------------------------------------------------------------------------------------------- geometría base
def _poly_wire(P):
    return Wire.make_polygon([tuple(map(float, p)) for p in P], close=True)


def _loft(polys):
    return Solid.make_loft([_poly_wire(P) for P in polys], ruled=True)


def _box(lo, hi):
    return Pos(*lo) * Solid.make_box(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])


def _cyl(p0, p1, r):
    p0, p1 = Vector(*p0), Vector(*p1)
    s = Solid.make_cylinder(r, (p1 - p0).length, Plane(origin=p0, z_dir=p1 - p0))
    s.axis_m3d = ((p0.X, p0.Y, p0.Z), (p1.X, p1.Y, p1.Z), float(r))     # eje, para dibujarlo sin teselar (aircraft_build)
    return s


def _boss(surf, P0, P1, r):
    """Macizo alrededor de un pasador (marco plano): una caja de piel a piel, no un cilindro. El cilindro quedaba suelto en mitad de la pieza hueca y, de pie en la
    cama, nacía en el aire; la caja toca las dos pieles y su primera capa sale como un puente corto. Si el pasador ya va de piel a piel, basta el cilindro."""
    P0, P1 = np.asarray(P0, float), np.asarray(P1, float)
    u = (P1 - P0) / np.linalg.norm(P1 - P0)
    n = np.array([0.0, 1.0, 0.0] if surf.vert else [0.0, 0.0, 1.0])
    if abs(u @ n) > 0.7:
        return _cyl(P0, P1, r)
    e = np.cross(n, u)
    e /= np.linalg.norm(e)
    n = np.cross(u, e)
    h = 0.15 * surf.cmax + 6.0                              # sobra por fuera de las pieles: sólo se usa para quitársela al hueco
    s = _loft([np.array([Q - r * e - h * n, Q + r * e - h * n, Q + r * e + h * n, Q - r * e + h * n]) for Q in (P0, P1)])
    s.axis_m3d = (tuple(map(float, P0)), tuple(map(float, P1)), float(r))
    return s


def _seg_dist(P, A, B):
    """Distancia de cada punto P (m,2) a los segmentos A→B (k,2): (m,)."""
    AB = B - A
    L2 = np.maximum((AB ** 2).sum(1), 1e-18)
    AP = P[:, None, :] - A[None, :, :]
    t = np.clip((AP * AB[None]).sum(2) / L2[None], 0, 1)
    Q = A[None] + t[..., None] * AB[None]
    return np.sqrt(((P[:, None, :] - Q) ** 2).sum(2)).min(1)


def _vertex_normals(P):
    """Normales exteriores por vértice de un polígono cerrado antihorario (en el plano x-z)."""
    d1 = np.roll(P, -1, 0) - P
    n1 = np.c_[d1[:, 1], -d1[:, 0]]
    n1 /= np.maximum(np.linalg.norm(n1, axis=1), 1e-12)[:, None]
    n0 = np.roll(n1, 1, 0)
    n = n0 + n1
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def _xform(shape, M):
    """Copia de un sólido movida con la matriz rígida M (4×4), conservando la marca de para qué sirve (m3d_role)."""
    U, _, Vt = np.linalg.svd(np.asarray(M, float)[:3, :3])  # OCC exige un giro exacto
    R = np.asarray(M, float).copy()
    R[:3, :3] = U @ Vt
    out = shape.transform_shape(Matrix(R.tolist()))
    if isinstance(shape, Solid) and not isinstance(out, Solid):
        out = _single(out)
    if getattr(shape, "m3d_role", None):
        out.m3d_role = shape.m3d_role
    return out


class Surf:
    """Superficie sustentadora (ala, cola horizontal o deriva) con las fórmulas comunes de la especificación.
    s = coordenada de envergadura (Y para las horizontales, altura sobre la raíz para la deriva), t = s / L."""

    def __init__(self, kind, p, afr, aft, role=None, roll=0.0, y0=0.0, drop=0.0, twin=False):
        self.kind, self.p, self.afr, self.aft = kind, p, afr, aft
        self.vert = kind == "vtail"
        self.L = p["height"] if self.vert else p["span"] / 2
        self.cr, self.ct, self.sw = p["root_chord"], p["tip_chord"], p["sweep"]
        self.dih = 0.0 if self.vert else math.radians(p.get("dihedral", 0.0))
        self.tw = p.get("twist", 0.0) if kind in WING_KINDS else 0.0
        self.x0, self.z0 = p["x"], p["z"] - drop
        # v3: planta por nodos, quiebros de diedro y colocación en el mundo (docs/avion/specs/interfaz_v3.md)
        self.role = role or ("main" if kind == "wing" else kind)
        self.roll, self.y0, self.drop, self.twin = float(roll), float(y0), float(drop), bool(twin)
        self.incidence = 0.0 if self.vert else float(p.get("incidence", 0.0) or 0.0)
        self.nodes = [(0.0, self.cr, 0.0, 0.0), (self.L, self.ct, self.sw, 0.0)] if self.vert else plan_nodes(p)
        if not self.vert:
            self.ct, self.sw = self.nodes[-1][1], self.nodes[-1][2]
        self.multi = len(self.nodes) > 2
        self.cmax = max(n[1] for n in self.nodes)
        self.breaks = [b[0] for a, b in zip(self.nodes[:-2], self.nodes[1:-1]) if abs(b[3] - a[3]) >= BREAK_DEG]
        self.ctrl_end = self.L                              # hasta dónde pueden llegar los mandos traseros
        if self.multi:
            self._y = [n[0] for n in self.nodes]
            zz = [0.0]
            for a, b in zip(self.nodes[:-1], self.nodes[1:]):
                zz.append(zz[-1] + math.tan(math.radians(a[3])) * (b[0] - a[0]))
            self._z = zz
            self.ctrl_end = 0.94 * self.L if p.get("shape") == "elliptic" else self.L - tip_len(p)
        self.v3 = False                                     # lo pone surfaces() en los diseños v3
        self.level = False                                  # dos cuerpos: largueros rectos de lado a lado (un tubo entero pasa por los dos)
        self.passes = []                                    # tubos que atraviesan el centro: [(p0, p1, r)] en el mundo (ver _spar_start)
        self.M = self._matrix()

    def _matrix(self):
        """Plano → mundo (4×4): incidencia, alabeo y desplazamiento lateral. None = no se mueve."""
        if not (self.roll or self.y0 or self.incidence):
            return None
        M = np.eye(4)
        if self.incidence:
            a, xp, zp = math.radians(self.incidence), self.x0 + 0.25 * self.cr, self.z0
            c, s = math.cos(a), math.sin(a)
            M = np.array([[c, 0, s, xp - c * xp - s * zp], [0, 1, 0, 0], [-s, 0, c, zp + s * xp - c * zp], [0, 0, 0, 1.0]])
        zp = self.z0 + self.drop
        r = math.radians(self.roll)
        c, s = math.cos(r), math.sin(r)
        R = np.array([[1, 0, 0, 0], [0, c, -s, self.y0 + s * zp], [0, s, c, zp - c * zp], [0, 0, 0, 1.0]])
        return R @ M

    @property
    def sides(self):
        return 2 if (not self.vert or self.twin) else 1

    def _seg(self, y):
        """Índice del tramo de planta donde cae la estación y (fuera de los extremos: el primero / el último)."""
        ys = self._y
        for k in range(len(ys) - 2):
            if y <= ys[k + 1]:
                return k
        return len(ys) - 2

    def _pw(self, y, j):
        k = self._seg(y)
        a, b = self.nodes[k], self.nodes[k + 1]
        return a[j] + (b[j] - a[j]) * (y - a[0]) / (b[0] - a[0])

    def chord(self, t):
        if self.multi:
            return self._pw(t * self.L, 1)
        return self.cr + (self.ct - self.cr) * t

    def xle(self, t):
        if self.multi:
            return self.x0 + self._pw(t * self.L, 2)
        return self.x0 + self.sw * t

    def base(self, t):
        if self.multi:
            y = t * self.L
            k = self._seg(y)
            return self.z0 + self._z[k] + (y - self._y[k]) * math.tan(math.radians(self.nodes[k][3]))
        return self.z0 + t * self.L if self.vert else self.z0 + t * self.L * math.tan(self.dih)

    def dih_at(self, y):
        """Diedro (rad) del tramo donde cae la estación y."""
        return math.radians(self.nodes[self._seg(y)][3]) if self.multi else self.dih

    def base_line(self, y):
        """(altura en y = 0 de la recta de diedro del tramo donde cae y, diedro rad)."""
        if not self.multi:
            return self.z0, self.dih
        k = self._seg(y)
        a = math.radians(self.nodes[k][3])
        return self.z0 + self._z[k] - self._y[k] * math.tan(a), a

    def ss(self, s0, s1, m=0.3):
        """Estaciones para un loft de s0 a s1: los extremos y los nodos de la planta que caigan en medio."""
        if not self.multi:
            return [s0, s1]
        lo, hi = min(s0, s1), max(s0, s1)
        mid = [y for y in self._y[1:-1] if lo + m < y < hi - m]
        return [s0] + (mid if s1 >= s0 else mid[::-1]) + [s1]

    # --- plano ↔ mundo (lado derecho)
    def to_world(self, P):
        P = np.asarray(P, float)
        return P if self.M is None else P @ self.M[:3, :3].T + self.M[:3, 3]

    def to_flat(self, P):
        P = np.asarray(P, float)
        return P if self.M is None else (P - self.M[:3, 3]) @ self.M[:3, :3]

    def shape_world(self, shape):
        return shape if self.M is None else _xform(shape, self.M)

    def shape_flat(self, shape):
        if self.M is None:
            return shape
        Mi = np.eye(4)
        Mi[:3, :3] = self.M[:3, :3].T
        Mi[:3, 3] = -self.M[:3, :3].T @ self.M[:3, 3]
        return _xform(shape, Mi)

    def wpoint(self, t, frac, side=0):
        """Punto en el mundo (lado derecho) a `frac` de cuerda: línea media (0), extradós (+1) o intradós (−1)."""
        zm, th = self.mid(t, frac)
        return self.to_world(self.place(t, [[frac * self.chord(t), zm + side * th / 2]]))[0]

    def thick_at(self, t, frac):
        return self.mid(t, frac)[1]

    def station_at(self, y):
        """Estación (mm) de la semiala derecha cuya línea al 40 % de cuerda está en Y = y del mundo (sin acotar a la punta)."""
        if self.vert:
            return None
        if self.M is None:
            return float(y)
        a, b = self.wpoint(0.0, 0.4)[1], self.wpoint(1.0, 0.4)[1]
        return float((y - a) / max(b - a, 1e-9) * self.L)

    def local(self, P):
        """Puntos del marco PLANO → (s, x desde el borde de ataque, z del perfil) de su sección (vectorizado)."""
        P = np.asarray(P, float).reshape(-1, 3)
        s = P[:, 2] - self.z0 if self.vert else P[:, 1]
        xl = np.array([self.xle(v / self.L) for v in s])
        if self.vert:
            return s, P[:, 0] - xl, P[:, 1]
        c = np.array([self.chord(v / self.L) for v in s])
        b = np.array([self.base(v / self.L) for v in s])
        th = np.radians(self.tw * s / self.L)
        dx, dz = P[:, 0] - xl - 0.25 * c, P[:, 2] - b
        return s, dx * np.cos(th) - dz * np.sin(th) + 0.25 * c, dx * np.sin(th) + dz * np.cos(th)

    def contains(self, Pw, grow=0.0):
        """¿Qué puntos del mundo (lado derecho) caen dentro de la superficie engordada `grow` mm? (aprox., para huelgos de mandos)."""
        s, x, z = self.local(self.to_flat(Pw))
        out = np.zeros(len(s), bool)
        for i in np.where((s > -grow) & (s < self.L + grow))[0]:
            t = min(max(s[i] / self.L, 0.0), 1.0)
            xs, zu, zl = self.af(t)
            c = self.chord(t)
            if -grow < x[i] < c + grow:
                f = min(max(x[i] / c, 0.0), 1.0)
                out[i] = np.interp(f, xs, zl) * c - grow < z[i] < np.interp(f, xs, zu) * c + grow
        return out

    def miter_len(self, off=0.0):
        """Cuánto hay que prolongar la raíz hacia dentro para que las dos mitades de una cola en V se junten en Y = 0."""
        if self.vert or not self.roll:
            return 0.0
        z = np.abs(self.outline(0.0, off)[:, 1]).max()
        return float(z * math.tan(math.radians(abs(self.roll)))) + 1.0

    def miter_tool(self, eps=0.0):
        """Semiespacio Y < −eps del mundo, en el marco plano (recorta la raíz de una cola en V)."""
        return self.shape_flat(_box((-3000.0, -400.0, -3000.0), (8000.0, -eps, 3000.0)))

    def wsolid(self, s0, s1, off=0.0):
        return self.shape_world(self.solid(s0, s1, off))

    def seats(self, ext, off):
        """Sólidos en el MUNDO (los dos lados) con la forma engordada `off` hasta la estación `ext`, para restarlos de otra pieza."""
        ext = min(max(ext, 1.0), self.L)
        if not self.vert and not self.roll:                 # las dos semialas en un solo sólido
            return [self.shape_world(self.seat(ext, off))]
        if self.vert:
            r = self.shape_world(self.seat(ext, off))
        else:
            r = self.shape_world(_single(self.solid(-self.miter_len(off), ext, off).cut(self.miter_tool(0.05))))
        return [r] if self.sides == 1 else [r, r.mirror(Plane.XZ)]

    def af(self, t):
        tt = min(max(t, 0.0), 1.0)
        a, b = self.afr, self.aft
        if b is a:
            return a["xs"], a["zu"], a["zl"]
        return a["xs"], a["zu"] + (b["zu"] - a["zu"]) * tt, a["zl"] + (b["zl"] - a["zl"]) * tt

    def outline(self, t, off=0.0):
        """Polígono local (mm, x desde el borde de ataque, z) antihorario: extradós TE→LE, intradós LE→TE (sin repetir el TE)."""
        xs, zu, zl = self.af(t)
        c = self.chord(t)
        P = np.vstack([np.c_[xs[::-1], zu[::-1]], np.c_[xs[1:-1], zl[1:-1]]]) * c
        if off:
            P = P + off * _vertex_normals(P)
        return P

    def mid(self, t, frac):
        xs, zu, zl = self.af(t)
        return float(np.interp(frac, xs, 0.5 * (zu + zl))) * self.chord(t), float(np.interp(frac, xs, zu - zl)) * self.chord(t)

    def place(self, t, P):
        P = np.asarray(P, float)
        c, xle, base = self.chord(t), self.xle(t), self.base(t)
        if self.vert:
            return np.c_[xle + P[:, 0], P[:, 1], np.full(len(P), base)]
        th = math.radians(self.tw * t)
        xc, zc = P[:, 0] - 0.25 * c, P[:, 1]
        X = xle + 0.25 * c + xc * math.cos(th) + zc * math.sin(th)
        Z = base - xc * math.sin(th) + zc * math.cos(th)
        return np.c_[X, np.full(len(P), t * self.L), Z]

    def point(self, t, frac):
        zm, _ = self.mid(t, frac)
        return self.place(t, [[frac * self.chord(t), zm]])[0]

    def solid(self, s0, s1, off=0.0):
        return _loft([self.place(s / self.L, self.outline(s / self.L, off)) for s in self.ss(s0, s1)])

    def inner(self, t, e, min_t=0.4, x_min=None, x_max=None, xr=None, M=40):
        """Perfil erosionado `e` mm hacia dentro (polígono local de 2M puntos) recortado donde el hueco es más fino que min_t
        (típicamente cerca del borde de fuga). xr=(x0, x1) fija el tramo de cuerda. Devuelve (polígono, (x0, x1)) o (None, None)."""
        xs, zu, zl = self.af(t)
        c = self.chord(t)
        U, Lo = np.c_[xs, zu] * c, np.c_[xs, zl] * c

        def off(P, sgn):
            d = np.gradient(P, axis=0)
            n = np.c_[d[:, 1], -d[:, 0]] * sgn
            n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
            return _mono(P + e * n)

        Ui, Li = off(U, 1.0), off(Lo, -1.0)
        outer = self.outline(t)
        A, B = outer, np.roll(outer, -1, 0)

        def zz(xq):
            return np.interp(xq, Ui[:, 0], Ui[:, 1], left=np.nan, right=np.nan), np.interp(xq, Li[:, 0], Li[:, 1], left=np.nan, right=np.nan)

        if xr is None:
            xg = np.linspace(0, c, 600)
            a, b = zz(xg)
            th = np.nan_to_num(a - b, nan=-1.0)
            k = int(np.argmax(th))
            if th[k] < min_t:
                return None, None
            k0, k1 = k, k
            while k0 > 0 and th[k0 - 1] >= min_t:
                k0 -= 1
            while k1 < len(xg) - 1 and th[k1 + 1] >= min_t:
                k1 += 1
            x0, x1 = xg[k0], xg[k1]
            if x_min is not None:
                x0 = max(x0, x_min)
            if x_max is not None:
                x1 = min(x1, x_max)
            for _ in range(16):                       # aleja del contorno los puntos que quedaron a menos de `e` (morro muy afilado)
                if x1 - x0 < 1.0:
                    return None, None
                xq = x0 + (x1 - x0) * cosine_grid(M)
                a, b = zz(xq)
                badm = np.isnan(a) | np.isnan(b) | (np.nan_to_num(a - b, nan=-1.0) < 0.05)
                if badm.any():
                    xb = xq[badm]
                else:
                    P = np.r_[np.c_[xq, a], np.c_[xq, b], np.c_[[x0, x1], 0.5 * (a[[0, -1]] + b[[0, -1]])]]
                    dist = _seg_dist(P, A, B)
                    xb = P[dist < 0.92 * e - 0.01, 0]
                    if not len(xb):
                        break
                mid = 0.5 * (x0 + x1)
                lo, hi = xb[xb < mid], xb[xb >= mid]
                if len(lo):
                    x0 = lo.max() + 0.25
                if len(hi):
                    x1 = hi.min() - 0.25
            else:
                return None, None
        else:
            x0, x1 = xr
            xq = x0 + (x1 - x0) * cosine_grid(M)
            a, b = zz(xq)
            if np.isnan(a).any() or np.isnan(b).any() or (a - b).min() <= 0.02:
                return None, None
        xq = x0 + (x1 - x0) * cosine_grid(M)
        a, b = zz(xq)
        return np.r_[np.c_[xq[::-1], a[::-1]], np.c_[xq, b]], (float(x0), float(x1))

    def inner_solid(self, s0, s1, e, xmin_fn=None, xmax_fn=None, **kw):
        """Loft entre los perfiles erosionados de s0 y s1. xmin_fn/xmax_fn: s → límite local de cuerda (mm) o None."""
        P = []
        for s in self.ss(s0, s1):
            Q, _ = self.inner(s / self.L, e, x_min=xmin_fn(s) if xmin_fn else None, x_max=xmax_fn(s) if xmax_fn else None, **kw)
            if Q is None:
                if len(P) >= 2:                             # planta por nodos: se vacía hasta donde el perfil da de sí
                    break
                return None
            P.append(self.place(s / self.L, Q))
        return _loft(P)

    def local_x(self, s, X, extreme):
        """Cuerda local (mm desde el borde de ataque) donde un plano vertical X = cte corta la sección s.
        extreme = 'max' / 'min': el valor más desfavorable a lo alto del perfil (la torsión inclina la sección)."""
        t = s / self.L
        c, xle = self.chord(t), self.xle(t)
        if self.vert:
            return X - xle
        th = math.radians(self.tw * t)
        _, zu, zl = self.af(t)
        vals = [0.25 * c + (X - xle - 0.25 * c - z * c * math.sin(th)) / math.cos(th) for z in (zu.max(), zl.min())]
        return max(vals) if extreme == "max" else min(vals)

    def seat(self, ext, off):
        """Forma de la superficie engordada `off` mm (para restarla del fuselaje u otra superficie) entre ±ext (o 0…ext en la deriva)."""
        if self.vert:
            lo = [self.place(0.0, self.outline(0.0, off))]
            lo[0][:, 2] -= off
            return _loft(lo + [self.place(ext / self.L, self.outline(ext / self.L, off))])
        R = [self.place(s / self.L, self.outline(s / self.L, off)) for s in self.ss(0.0, ext)[1:]]
        return _loft([P * np.array([1.0, -1.0, 1.0]) for P in R[::-1]] + [self.place(0.0, self.outline(0.0, off))] + R)

    def hinge_fn(self, sa, sb, frac):
        """Recta de bisagra que une los puntos a `frac` de cuerda de las secciones sa y sb → función s → (X, Zc)."""
        A, B = self.point(sa / self.L, frac), self.point(sb / self.L, frac)
        ka, kb = (2, 1) if self.vert else (1, 2)
        z0 = self.z0 if self.vert and self.v3 else 0.0      # v1/v2: la bisagra de la deriva queda adelantada z0·flecha (se conserva: mismas piezas)

        def f(s):
            u = (s + z0 - A[ka]) / (B[ka] - A[ka]) if abs(B[ka] - A[ka]) > 1e-9 else 0.0
            return A[0] + (B[0] - A[0]) * u, A[kb] + (B[kb] - A[kb]) * u
        return f, (B[0] - A[0]) / (B[ka] - A[ka]) if abs(B[ka] - A[ka]) > 1e-9 else 0.0

    def cutter(self, hf, off, sa, sb):
        """Región detrás de la bisagra (desplazada `off`) entre las estaciones sa y sb: para separar las superficies de mando."""
        big = 2 * self.cmax + 60
        polys = []
        for s in (sa, sb):
            X, Zc = hf(s)
            if self.vert:
                z = self.z0 + s
                polys.append([(X + off, -big, z), (X + big, -big, z), (X + big, big, z), (X + off, big, z)])
            else:
                polys.append([(X + off, s, Zc - big), (X + big, s, Zc - big), (X + big, s, Zc + big), (X + off, s, Zc + big)])
        return _loft(polys)


class Fus:
    """Fuselaje de secciones superelípticas |y/a|^n + |z/b|^n = 1 con el techo recto en Z = height/2."""

    K = 64

    def __init__(self, f, wing):
        self.f = f
        self.Ln, self.W, self.H, self.nose = f["length"], f["width"], f["height"], f["nose"]
        self.n = 2 + 8 * (1 - f["round"])
        self.xte = min(max(wing["x"] + wing["root_chord"], self.nose + 1.0), self.Ln - 1.0)

    def ab(self, X):
        X = min(max(X, 0.0), self.Ln)
        if X <= self.nose and self.nose > 0:
            k = 0.35 + 0.15 * math.sin(math.pi / 2 * X / self.nose)
            return k * self.W, k * self.H
        if X <= self.xte:
            return self.W / 2, self.H / 2
        u = (X - self.xte) / (self.Ln - self.xte)
        f = self.f
        return self.W / 2 + (f["tail_w"] / 2 - self.W / 2) * u, self.H / 2 + (f["tail_h"] / 2 - self.H / 2) * u

    def zc(self, X):
        return self.H / 2 - self.ab(X)[1]

    def sec(self, X, off=0.0):
        a, b = self.ab(X)
        a, b = max(a - off, 0.3), max(b - off, 0.3)
        # medio paso de desfase: ningún vértice cae en y ≈ 0 (casi coincidiría con el plano de raíz de los asientos del ala/cola
        # y la booleana de OCC fallaba en silencio, dejando el fuselaje dentro de la cola)
        ph = 2 * np.pi * (np.arange(self.K) + 0.5) / self.K
        c, s = np.cos(ph), np.sin(ph)
        y = a * np.sign(c) * np.abs(c) ** (2 / self.n)
        z = self.zc(X) + b * np.sign(s) * np.abs(s) ** (2 / self.n)
        return np.c_[np.full(self.K, X), y, z]

    def ring_point(self, X, off, ang):
        a, b = self.ab(X)
        a, b = a - off, b - off
        c, s = math.cos(ang), math.sin(ang)
        return (X, a * math.copysign(abs(c) ** (2 / self.n), c), self.zc(X) + b * math.copysign(abs(s) ** (2 / self.n), s))

    def stations(self, X0, X1, extra=()):
        st = [self.nose * k / 10 for k in range(1, 10)] + [self.nose, self.xte] + list(extra)
        mid = sorted(set(round(x, 4) for x in st if X0 + 0.3 < x < X1 - 0.3))
        return [X0] + mid + [X1]

    def loft(self, X0, X1, off=0.0, extra=()):
        """off: número o función X → desplazamiento hacia dentro."""
        fn = off if callable(off) else (lambda X: off)
        return _loft([self.sec(X, fn(X)) for X in self.stations(X0, X1, extra)])

    def side_band(self, X, o_out, o_in, za, zstep, zb, o_out2):
        """Polígono (y, z) del lado derecho entre los contornos desplazados o_out (z < zstep) / o_out2 (z ≥ zstep) y o_in, para z ∈ [za, zb]."""
        zc = self.zc(X)
        a, b = self.ab(X)

        def yof(o, z):
            A, B = a - o, b - o
            u = min(abs(z - zc) / B, 0.999999)
            return A * (1 - u ** self.n) ** (1 / self.n)
        out = [(yof(o_out, z), z) for z in np.linspace(za, zstep, 5)] + [(yof(o_out2, z), z) for z in np.linspace(zstep, zb, 5)]
        inn = [(yof(o_in, z), z) for z in np.linspace(zb, za, 9)]
        return np.array([(X, y, z) for y, z in out + inn])


# ----------------------------------------------------------------------------------------------------------- piezas
BIG = 5000.0
TIE_W, TIE_EVERY = 2.4, 40.0             # tiritas de la piel del fuselaje: ancho y cada cuánto se repiten (mm)


def _tie_cone(X, y, z, sg, D):
    """Cono de 45° (de 16 caras) con la punta en (X, y, z) que se abre hacia la cama (sg: hacia dónde queda, según X): lo que queda por debajo de las tiritas."""
    c = np.arange(16) * np.pi / 8 + 0.1
    at = lambda x, r: np.c_[np.full(16, float(x)), y + 1.02 * r * np.cos(c), z + 1.02 * r * np.sin(c)]
    return _loft([at(X, 0.01), at(X - sg * D, D)])


def _inside_at(P, h, q):
    """¿Qué puntos q (n, 2) caen dentro de la pieza en el corte a la altura h? P[n, 3 vértices]: malla con la altura en la última columna."""
    d = P[:, :, 2] - h
    k = (d.min(1) < 0) & (d.max(1) >= 0)
    t, d = P[k], d[k]
    s = d < 0
    i, r = np.where(s.sum(1) == 1, s.argmax(1), (~s).argmax(1)), np.arange(len(t))      # el vértice que queda solo a un lado
    A, B = (t[r, i, :2] + (d[r, i] / (d[r, i] - d[r, j]))[:, None] * (t[r, j, :2] - t[r, i, :2]) for j in ((i + 1) % 3, (i + 2) % 3))
    u, v = q[:, 1, None], q[:, 0, None]
    m = (A[None, :, 1] > u) != (B[None, :, 1] > u)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = A[None, :, 0] + (u - A[None, :, 1]) * (B[None, :, 0] - A[None, :, 0]) / (B[None, :, 1] - A[None, :, 1])
    return ((x > v) & m).sum(1) % 2 == 1


def _xyz(s):
    b = s.bounding_box()
    return (b.min.X, b.min.Y, b.min.Z), (b.max.X, b.max.Y, b.max.Z)


def _tie_bar(F, wall, hole, skin, X, y, z, sg, way, lim):
    """Tirita que sale de (X, y, z), en la piel suelta, y baja a 45° por mitad de la pared hasta 2,5 mm dentro de la piel firme del otro lado del hueco:
    ([(punto, normal, canto)…], mm² en el aire) o None.
    hole(p), skin(p): ¿está p en el hueco del ala? ¿había ahí piel? way: hacia qué lado del contorno. lim: X de la cama."""
    h, P, p, out = 0.5, [], np.array([y, z], float), 0.0
    for j in range(int(2 * (F.W + F.H) / h)):
        x = X - sg * j * h
        if (x - lim) * sg < 0.5:                              # (llega a la cama: el pie se apoya en ella)
            break
        Q = np.asarray(F.sec(x, wall / 2))[:, 1:]
        E = np.roll(Q, -1, 0) - Q
        ln = np.maximum(np.linalg.norm(E, axis=1), 1e-9)
        t = np.clip(((p - Q) * E).sum(1) / ln ** 2, 0, 1)
        i = int(np.argmin(np.linalg.norm(Q + t[:, None] * E - p, axis=1)))
        left = (t[i] * ln[i] if way < 0 else (1 - t[i]) * ln[i]) - (h if j else 0.0)      # lo que queda de ese lado del contorno tras avanzar un paso
        while left < 0:
            i = (i + way) % len(Q)
            left += ln[i]
        u = left / ln[i] if way < 0 else 1 - left / ln[i]
        p = Q[i] + u * E[i]
        w = (x, float(p[0]), float(p[1]))
        inn = hole(w)
        P.append((w, E[i] / ln[i], inn))
        out = 0.0 if inn else out + h
        if out >= 2.5 and any(q[2] for q in P):
            break
    I = [j for j, q in enumerate(P) if q[2]]
    if not I or I[-1] - I[0] < 2 or not all(skin(P[j][0]) for j in range(I[0], I[-1], 6)):
        return None
    P = P[max(0, I[0] - 5):]
    if len(P) > 60 / h * 1.5:                                   # (más de 9 cm en el aire no aguanta)
        return None
    keep = sorted({*range(0, len(P), 5), len(P) - 1})
    return [(np.array(P[j][0]), np.array([0.0, P[j][1][1], -P[j][1][0]]), np.array([-sg * min(TIE_W, (P[j][0][0] - lim) * sg), 0.0, 0.0])) for j in keep], (I[-1] - I[0] + 1) * h * TIE_W


def _tie_start(P, x, y, z, up):
    """Altura a la que esa piel ya tiene grueso para imprimirse (nace en filo: con menos de media pared el laminador se la salta), y la caja (y, z) que ocupa ahí.
    P[n, 3 vértices]: malla con la altura en la última columna."""
    out, N = None, np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    for q in np.arange(1.0, min(16.0, 0.4 * up) + 0.1, 1.0):
        d = P[:, :, 2] - (x + q)
        S = []
        for j in np.where((d.min(1) < 0) & (d.max(1) >= 0))[0]:
            t, e = P[j], d[j]
            c = [(t[i] + (t[i - 2] - t[i]) * (-e[i] / (e[i - 2] - e[i])))[:2] for i in range(3) if (e[i] < 0) != (e[i - 2] < 0)]
            if len(c) == 2:                                 # con el material siempre a la izquierda
                S.append(c if (c[1][1] - c[0][1]) * N[j, 0] - (c[1][0] - c[0][0]) * N[j, 1] > 0 else c[::-1])
        if not S:
            break
        S = np.array(S)
        ends = [tuple(v) for v in np.round(S.reshape(-1, 2), 2).tolist()]
        up_ = {e: e for e in ends}

        def top(e):
            while up_[e] != e:
                e = up_[e]
            return e
        for i in range(len(S)):
            up_[top(ends[2 * i])] = top(ends[2 * i + 1])
        me = top(ends[2 * int(np.argmin(np.abs(S - [y, z]).sum(2).min(1)))])
        Q = S[[top(ends[2 * i]) == me for i in range(len(S))]]
        lo, hi = Q.reshape(-1, 2).min(0), Q.reshape(-1, 2).max(0)
        out = (float(x + q), lo, hi)
        area = abs(float((Q[:, 0, 0] * Q[:, 1, 1] - Q[:, 1, 0] * Q[:, 0, 1]).sum())) / 2
        if 2 * area / max(float(np.linalg.norm(Q[:, 1] - Q[:, 0], axis=1).sum()), 1e-6) >= 0.5:
            break
    return out


def ties(build, seats, F, wall, raw, sg=1):
    """Piel que, con la pieza de pie, empieza en el aire: la que tapa el ala por detrás (o por delante) de donde sale del fuselaje. Sube suelta hasta el borde de fuga.
    build(asientos) → pieza ya cortada; raw: la misma sin cortar. Donde pasa eso se le ponen unas tiritas del grueso de la pared que siguen la forma de la piel: nacen en el
    borde del hueco y suben a 45° hasta la punta suelta (arco). Se cortan con un cúter antes de meter el ala. La punta, que nace en filo, se recorta hasta donde ya tiene
    grueso. (Volver a cortar la pieza dejando sin quitar esa piel tardaba cinco veces más y OCC a veces tapaba el hueco entero.)
    Devuelve (pieza, nº de tiritas, mm³ que ocupan dentro del hueco)."""
    from mech3d import aircraft_3mf as M, aircraft_body as bd, aircraft_build as AB
    s0 = build(seats)
    near = [t for t in seats if t is not None and _bb_overlap(s0, t, 0.0)]
    if not near:
        return s0, 0, 0.0

    def mesh(s):                                             # la misma malla que luego se exporta (la de OCC a secas deja caras a medias), en una copia para no tocar la pieza
        s = bd.fine_mesh(Compound(bd.BRepBuilderAPI_Copy(s.wrapped, False, False).Shape()))
        if bd._mesh_open(s):                                 # con una arista mal cosida, lo que está pegado parece suelto
            return None
        V, T = AB._tess(s, AB.SKIN_TOL, AB.SKIN_ANG)
        V, T = np.asarray(V, float), np.asarray(T)[:, ::sg]  # (boca abajo: X al revés, y los triángulos también)
        return V[:, [1, 2, 0]][T] * [1, 1, sg]
    P0 = mesh(s0)
    if P0 is None:
        return s0, 0, 0.0
    b0 = [q + (0,) for q in M.born_v(P0) if q[1] > 1.2]
    b0 += [q + (1,) for q in M.filo(P0) if q[1] > 5 and not any(abs(q[3] - o[3]) + abs(abs(q[2]) - abs(o[2])) < 15 for o in b0)]      # (pegada a la cama sólo por un filo que el laminador se salta)
    if not b0:
        return s0, 0, 0.0
    lim, bars, trims = sg * float(P0[:, :, 2].min()), [], []
    H, K = [bd._MCls(t) for t in near], bd._MCls(raw)
    if not isinstance(F, Fus):                              # (los cuerpos lisos: el contorno con puntos de sobra, para no salirse de la pared en las curvas cerradas)
        F = copy.copy(F)
        F.K = 384
    hole, skin = (lambda p: any(c(np.array([p]))[0] for c in H)), (lambda p: bool(K(np.array([p]))[0]))
    for zz, up, y, z, _, foot in b0:
        y = 0.0 if abs(y) <= 1 else float(y)
        st = _tie_start(P0, zz, y, float(z), up)
        if st is None:
            continue
        xa, lo, hi = st
        for q in {y, -y}:
            for k in range(max(1, int((up - 8) // TIE_EVERY) + 1)):
                for way in (1, -1):
                    b = _tie_bar(F, wall, hole, skin, sg * (xa + k * TIE_EVERY + TIE_W), q, float(z), sg, way, lim)
                    if b:
                        bars.append(b)
            a, b = (lo[0], hi[0]) if q == y else (-hi[0], -lo[0])
            X, m = sorted((lim - sg if foot else sg * (zz - 1.0), sg * (xa + 0.1))), 0.4 + 0.3 * (xa - zz)
            trims.append(_box((X[0], a - m, lo[1] - m), (X[1], b + m, hi[1] + m)) & _tie_cone(sg * xa, q, float(z), sg, abs(sg * xa - lim) + 5 if foot else 2 * (xa - zz) + 5))
    if not bars:
        return s0, 0, 0.0
    try:
        cutd = _drop_crumbs(bd.boolean("cut", s0, trims), 0.02)[0]      # (sin bd.cut: compara volúmenes y aquí se echaba atrás por ese baile)
        if not cutd.is_valid or len(cutd.solids()) > len(s0.solids()):
            cutd = s0
        # el volumen que da OCC en estas caras curvas baila un 0,5 %, más que lo que pesan las tiritas: se mira punto a punto, por mitad de la pared, que no falte ni sobre nada
        x0, x1 = sorted((lim, sg * float(P0[:, :, 2].max())))
        X = np.arange(x0 + 1.7, x1, 4.0)
        rows = [np.asarray(F.sec(x, wall / 2))[::max(1, F.K // 64)] for x in X]
        inside = lambda P: np.concatenate([_inside_at(P, sg * x, q[:, 1:]) for x, q in zip(X, rows)])
        i0, Q, B = inside(P0), np.vstack(rows), [_xyz(t) for t in trims]
        cell = 4.0 * wall * float(np.linalg.norm(np.diff(np.asarray(F.sec((x0 + x1) / 2)), axis=0), axis=1).sum()) / min(F.K, 64)
        for r in (wall / 2 - 0.15, wall / 2 - 0.2, wall / 2 + 0.1):      # medio grueso: una pizca más finas que la pared, y por los dos cabos enterradas en ella; si OCC se atasca, una pizca más gruesas
            r = max(0.2, r)
            s1 = _single(bd.boolean("fuse", cutd, [_loft([np.array([p + n * r, p - n * r, p - n * r + d, p + n * r + d]) for p, n, d in b[0]]) for b in bars]))
            vol = sum(b[1] for b in bars) * 2 * r
            if not s1.is_valid or len(s1.solids()) > len(s0.solids()):
                continue
            P1 = mesh(s1)
            if P1 is None or sum(q[1] for q in M.born_v(P1) + (M.filo(P1) if any(o[5] for o in b0) else []) if q[1] > 1.2) > 0.3 * sum(q[1] for q in b0):
                continue
            i1 = inside(P1)
            lost = sum(not any((p >= np.array(lo) - 0.3).all() and (p <= np.array(hi) + 0.3).all() for lo, hi in B) for p in Q[i0 & ~i1])
            if lost <= max(8, 0.01 * i0.sum()) and (~i0 & i1).sum() * cell <= 2 * vol + 6 * cell:
                return s1, len(bars), vol
    except Exception:
        pass
    return s0, 0, 0.0


def tie_note(p, n, vol):
    """Ficha de una pieza con tiritas."""
    if n:
        p["notes"] = list(p.get("notes") or []) + [f"Trae {n} tiritas finas que cruzan el hueco donde encaja el ala o la cola: sujetan la piel mientras se imprime, sin soportes. "
                                                   "Córtalas con un cúter antes de armar."]
        p["ties"] = {"n": n, "mm3": round(vol, 1)}
    return p


def _single(shape):
    if isinstance(shape, Solid):
        return shape
    sols = shape.solids()
    return sols[0] if len(sols) == 1 else shape


def _with_cavities(shape, voids):
    """Añade huecos interiores cerrados (que están estrictamente dentro) sin booleana: ~10× más rápido que cortar."""
    voids = [s for v in voids if v is not None for s in v.solids() if s.volume > 1e-3]
    if not voids:
        return shape
    base = _single(shape)
    if isinstance(base, Solid) and base.shells():
        try:
            mk = BRepBuilderAPI_MakeSolid()
            for sh in base.shells():            # puede traer ya huecos propios (pasadores o largueros que no salen a ninguna cara)
                mk.Add(TopoDS.Shell(sh.wrapped))
            for v in voids:
                for sh in v.shells():
                    mk.Add(TopoDS.Shell(sh.wrapped.Reversed()))
            fx = ShapeFix_Solid(mk.Solid())
            fx.Perform()
            out = Solid(fx.Solid())
            want = base.volume - sum(v.volume for v in voids)
            if out.is_valid and abs(out.volume - want) < 1e-4 * max(want, 1.0) + 0.5:
                return out
        except Exception:
            pass
    return shape.cut(*voids)


def _no_lost(void, cells, tools):
    """OCC a veces pierde sin avisar una celda ENTERA al recortarlas todas de una vez, y ese trozo de ala o de cola salía macizo (la deriva del entrenador de 1,35 m: 56 cm³ y no 25).
    La que falte se recorta sola y, si ni así, herramienta a herramienta."""
    have, out = [s for s in void.solids() if s.volume > 1e-3], []
    for c in cells:
        q = c.volume
        if q < 200 or sum((s.volume for s in have if _bb_inside(s, c)), 0.0) > 0.02 * q:
            continue
        ts = [t for t in tools if _bb_overlap(c, t)]
        r = c.cut(*ts)
        if r is None or r.volume < 0.02 * q:
            r = c
            for t in ts:
                n = r.cut(t)
                r = n if n is not None and n.volume > 0.02 * q else r
            if any((r & t).volume > 1.0 for t in ts):          # no se deja un hueco que pise un tubo o una unión: mejor macizo, como antes
                continue
        out += [s for s in r.solids() if s.volume > 1e-3]
    return Compound(have + out) if out else void


def _bb_inside(a, b, m=0.05):
    A, B = a.bounding_box(), b.bounding_box()
    return all(getattr(A.min, x) > getattr(B.min, x) - m and getattr(A.max, x) < getattr(B.max, x) + m for x in "XYZ")


def _bb_overlap(a, b, m=0.5):
    A, B = a.bounding_box(), b.bounding_box()
    return not (A.max.X < B.min.X - m or B.max.X < A.min.X - m or A.max.Y < B.min.Y - m or B.max.Y < A.min.Y - m
                or A.max.Z < B.min.Z - m or B.max.Z < A.min.Z - m)


def _cut(shape, tools):
    tools = [t for t in tools if t is not None and _bb_overlap(shape, t)]
    if not tools:
        return shape
    r = _single(shape.cut(*tools))
    if len(tools) > 1 and not r.solids() and shape.volume > sum(t.volume for t in tools):      # OCC a veces, con varias herramientas juntas, no deja nada: de una en una
        r = shape
        for t in tools:
            r = _single(r.cut(t))
    return r


def _recut(shape, tools):
    """Seguro de los asientos (print.fit): OCC a veces se salta en silencio una de varias herramientas (el techo del fuselaje quedaba entero
    donde entra la deriva). Se vuelve a restar cada una sola; si ya estaba cortada no cambia nada."""
    for t in tools:
        if t is None or not _bb_overlap(shape, t):
            continue
        r = _cut(shape, [t])
        if r.volume < shape.volume - 0.5 and r.is_valid:
            shape = r
    return shape


def _drop_crumbs(shape, frac=0.12):
    """Quita trocitos sueltos (p. ej. la piel del techo que queda aislada encima del ala). Devuelve (forma, nº quitados)."""
    sols = shape.solids()
    if len(sols) <= 1:
        return _single(shape), 0
    sols = sorted(sols, key=lambda s: -s.volume)
    keep = [s for s in sols if s.volume >= frac * sols[0].volume]
    return (keep[0] if len(keep) == 1 else Compound(keep)), len(sols) - len(keep)


def _piece(pid, name, group, shape, bases, explode, solid_mode=False, fallback=False, **extra):
    """bases: normales (hacia fuera) de las caras planas sobre las que se imprime, por preferencia.
    fallback: si ninguna cabe, se prueba también apoyarla de plano (superficies de mando, llaves, tapa)."""
    shape, dropped = _drop_crumbs(shape)
    p = {"id": pid, "name": name, "group": group, "shape": shape, "bases": [tuple(float(v) for v in b) for b in bases],
         "explode": [float(v) for v in explode], "solid_mode": solid_mode, "fallback": fallback, "dropped": dropped}
    p.update(extra)
    return p


def _mirror_piece(p, pid, name):
    q = dict(p)
    q.update(id=pid, name=name, shape=p["shape"].mirror(Plane.XZ), bases=[(b[0], -b[1], b[2]) for b in p["bases"]],
             explode=[p["explode"][0], -p["explode"][1], p["explode"][2]])
    q.pop("mesh", None)
    q["mirror_of"] = p["id"]                  # aircraft_build espeja su malla en vez de volver a teselar
    return q


def _seg_names(base, n, vert=False):
    if n == 1:
        return [base]
    lo, hi = ("base", "punta") if vert else ("raíz", "punta")
    return [f"{base} {j + 1}" + (f" ({lo})" if j == 0 else f" ({hi})" if j == n - 1 else "") for j in range(n)]


def _zrange(surf):
    """Altura mínima/máxima de la sección de raíz (para saber si toca el fuselaje u otra superficie)."""
    P = surf.to_world(surf.place(0.0, surf.outline(0.0)))
    k = 1 if surf.vert else 2
    return float(P[:, k].min()), float(P[:, k].max())


def _ctrl_params(kind, d, surf, F, other, warns):
    """Dónde empieza y acaba la superficie de mando (s nominal, antes de los huecos) evitando fuselaje y la otra cola."""
    L = surf.L
    if kind == "wing":
        c = d["wing"]["ailerons"]
        if not c["on"]:
            return None
        g, sa, sb = c["gap"], c["start"] * L, c["end"] * L
        if F is not None:
            Xh = surf.point(0.0, c["hinge"])[0]
            a, b = F.ab(Xh)
            zlo, zhi = _zrange(surf)
            if zlo < F.H / 2 and zhi > F.H / 2 - 2 * b and sa - g < a + g:
                sa = a + 1.5 * g
                warns.append("Los alerones empezaban dentro del cuerpo: se acortaron para que puedan moverse.")
        if sb - sa < 30:
            warns.append("Los alerones quedan demasiado cortos (< 30 mm): no se generan.")
            return None
        return {"sa": sa, "sb": sb, "hinge": c["hinge"], "gap": g, "label": "Alerón", "group": "aileron"}
    if kind == "htail":
        c = d["htail"]["elevator"]
        if not c["on"]:
            return None
        g = c["gap"]
        Xh = surf.point(0.0, c["hinge"])[0]
        need = 0.0
        zlo, zhi = _zrange(surf)
        if F is not None:
            a, b = F.ab(Xh)
            if zlo < F.H / 2 and zhi > F.H / 2 - 2 * b and Xh < F.Ln:
                need = max(need, a)
        if other is not None:                       # la deriva pasa por el estabilizador
            vz0, vz1 = other.z0, other.z0 + other.L
            vx0, vx1 = other.x0 + min(0, other.sw), other.x0 + max(0, other.sw) + max(other.cr, other.ct)
            if vz0 < zhi and vz1 > zlo and vx0 < surf.xle(0) + surf.cr and vx1 > Xh:
                _, th = other.mid(0.0, 0.3)
                xs, zu, zl = other.af(0.0)
                need = max(need, float((zu - zl).max()) * other.cr / 2)
        sa = need + 1.5 * g
        if L - sa < 30:
            warns.append("El elevador queda demasiado corto: no se genera.")
            return None
        return {"sa": sa, "sb": L, "hinge": c["hinge"], "gap": g, "label": "Elevador", "group": "elevator"}
    c = d["vtail"]["rudder"]
    if not c["on"]:
        return None
    g = c["gap"]
    need, sb = 0.0, L
    Xh = surf.point(0.0, c["hinge"])[0]
    if F is not None and Xh < F.Ln and surf.z0 < F.H / 2:
        need = F.H / 2 - surf.z0
    if other is not None:
        hz0, hz1 = _zrange(other)
        hx0, hx1 = other.x0 + min(0, other.sw), other.x0 + max(0, other.sw) + max(other.cr, other.ct)
        if hx0 < surf.xle(1) + surf.ct + surf.sw and hx1 > Xh and hz1 > surf.z0 and hz0 < surf.z0 + L:
            if hz1 - surf.z0 < L / 2:
                need = max(need, hz1 - surf.z0)
            else:
                sb = min(sb, hz0 - surf.z0 - g)
    sa = need + 1.5 * g
    if sb - sa < 30:
        warns.append("El timón de dirección queda demasiado corto: no se genera.")
        return None
    return {"sa": sa, "sb": sb, "hinge": c["hinge"], "gap": g, "label": "Timón de dirección", "group": "rudder"}


def _ctx():
    from mech3d import aircraft_ctx                         # anexo 3: mandos, servos, esqueleto/geodésica, pletinas
    return aircraft_ctx


def _mnd():
    from mech3d import aircraft_mandos                      # tipos de bisagra, larguero recto, estabilizador de una pieza
    return aircraft_mandos


def _spar_start(surf, A, B, r):
    """Primer punto del larguero A→B (marco plano) que ya no toca ninguno de los tubos de surf.passes: (estación, punto)."""
    U = np.linspace(0, 0.6, 400)
    W = surf.to_world(A + (B - A) * U[:, None])
    k = 0
    for p0, p1, rt in surf.passes:
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        v = p1 - p0
        q = np.clip(((W - p0) @ v) / (v @ v), 0, 1)
        hit = np.where(np.linalg.norm(W - p0 - q[:, None] * v, axis=1) < rt + r + 0.8)[0]
        if len(hit) and hit[0] < 200:
            k = max(k, int(hit[-1]) + 1)
    if k == 0:
        return 0.0, A
    P = A + (B - A) * U[min(k, len(U) - 1)]
    return float(P[2] - surf.z0 if surf.vert else P[1]), P


def _spar_runs(surf, s, clear, warns, label):
    """v3: tramos rectos de un larguero: [(sa, sb, A, B)] en el marco plano. Uno por tramo entre quiebros de diedro. En plantas curvas
    (elíptica, puntas redondas) el extremo se corre lo justo para que quepa con piel encima y, si no cabe hasta la punta, acaba antes."""
    L, r = surf.L, (s["d"] + clear) / 2
    if s.get("kind") == "strip":
        r = max(r, (s.get("h") or 0) / 2)
    if s.get("kind") == "printed":
        r = 0.0
    lim = [0.0] + list(surf.breaks) + [s.get("end", 1.0) * L]
    out = []
    for a, b in zip(lim[:-1], lim[1:]):
        if b - a < 5:
            continue
        A = surf.point(a / L, s["pos"])
        if s.get("line") == "straight":                     # recto: X constante, un solo tramo desde el centro
            y, A, B = _mnd().spar_line(surf, s, clear)
            sa = 0.0
            if surf.passes:
                sa, A = _spar_start(surf, A, B, r)
            return [(sa, y, A, B)] if y - sa >= 15 else []
        if a == 0.0 and surf.passes:                        # por el centro pasa un tubo (escape de la turbina, larguero de cola): empieza al lado
            a, A = _spar_start(surf, A, surf.point(b / L, s["pos"]), r)
            if b - a < 15:
                continue

        def fits(B, sb):
            m = 1e9
            for u in np.linspace(0, 1, 15):
                Q = A + (B - A) * u
                y = Q[2] - surf.z0 if surf.vert else Q[1]
                _, xl, zl_ = (v[0] for v in surf.local([Q]))
                c = surf.chord(y / L)
                if not 0.03 * c < xl < 0.94 * c:
                    return -1.0
                xs, zu, zl = surf.af(y / L)
                m = min(m, float(np.interp(xl / c, xs, zu)) * c - zl_, zl_ - float(np.interp(xl / c, xs, zl)) * c)
            return m
        lev = lambda y: np.array([A[0], y, A[2]]) if surf.level else None      # misma X y misma Z que en el centro
        B, sb = surf.point(b / L, s["pos"]) if lev(b) is None else lev(b), b
        if fits(B, b) < r + 0.7:
            best = None
            for y in np.linspace(b, a + 0.3 * (b - a), 25):
                for df in (0.0, 0.03, -0.03, 0.06, -0.06, 0.1, -0.1, 0.15, -0.15):
                    f = s["pos"] + df
                    if not 0.08 < f < 0.8 or surf.level and df:
                        continue
                    Q = surf.point(y / L, f) if lev(y) is None else lev(y)
                    if fits(Q, y) >= r + 0.7:
                        best = (float(y), Q)
                        break
                if best:
                    break
            if best:
                sb, B = best
                if sb < b - 0.12 * (b - a):                 # en una puntera redonda es normal que no llegue al final: no se avisa
                    warns.append(f"{label}: el larguero de Ø{s['d']:g} mm llega hasta {sb:.0f} mm de la raíz (más afuera el perfil es demasiado fino).")
        sb, B = _mnd().spar_stop(surf, A, B, a, sb, r, warns, f"{label}: el larguero de Ø{s['d']:g} mm")
        if sb - a >= 15:
            out.append((a, sb, A, B))
    return out


def bed_max(bed, w, diagonal=True):
    """Largo máximo (mm) de una pieza de ancho w que cabe tumbada en la cama en planta (en diagonal si se permite)."""
    bx, by = bed[0], bed[1]
    if not diagonal:
        return max(bx, by)
    q = np.radians(np.arange(0.5, 90, 0.5))
    return float(max(max(bx, by), np.minimum((bx - w * np.sin(q)) / np.cos(q), (by - w * np.cos(q)) / np.sin(q)).max()))


def chord_split(surf, s0, s1, pr, trail, sp, avoid, wall):
    """v3: un trozo con más cuerda de la que cabe en la cama (alas delta) se parte también a lo largo, por planos X = cte (marco plano).
    Devuelve ([X de cada plano], [pasadores (cilindros) que cosen las dos partes])."""
    L, Lt, pin_d, clear = surf.L, pr["tenon_len"], pr["pin_d"], pr["clear"]
    ss = surf.ss(s0, s1)
    P = [surf.place(s / L, surf.outline(s / L)) for s in ss]
    X0, X1 = min(p[:, 0].min() for p in P), max(p[:, 0].max() for p in P)
    k = 1 if surf.vert else 2
    w = max(p[:, k].max() for p in P) - min(p[:, k].min() for p in P)
    lim = bed_max(pr["bed"], w, pr.get("fit_diagonal", True)) - 2.0
    if X1 - X0 <= lim or lim < 40:
        return [], []
    n = math.ceil((X1 - X0) / (lim - 4.0))
    planes = [X0 + (X1 - X0) * i / n for i in range(1, n)]
    hx = [min(c["hf"](max(s0, c["sa"]))[0], c["hf"](min(s1, c["sb"]))[0]) for c in trail if c["sa"] < s1 and c["sb"] > s0]
    if hx:                                                  # nunca en la bisagra: por delante de ella
        hm = min(hx) - wall - pin_d - 6 - max(c.get("front", 0.0) for c in trail)
        planes = [x if x < hm or x > max(hx) + 1e6 else hm for x in planes]
        planes = sorted(set(round(x, 3) for x in planes if x > X0 + 25))
    pins, r = [], (pin_d + clear) / 2
    lines = [(A_, B_, q["d"] / 2) for q, _, _, A_, B_ in getattr(surf, "spar_runs", [])]
    for x in planes:
        ok = []
        for s in np.linspace(s0 + Lt + 6, s1 - Lt - 6, 15) if s1 - s0 > 2 * Lt + 20 else [0.5 * (s0 + s1)]:
            t = s / L
            c, le = surf.chord(t), surf.xle(t)
            f = [(x + dx - le) / c for dx in (-Lt - 1, 0.0, Lt + 1)]
            if min(f) < 0.04 or max(f) > 0.93:
                continue
            pts = [surf.point(t, q) for q in f]
            th = min(surf.mid(t, q)[1] for q in f)
            A, B = pts[0], pts[2]
            dv = float(np.linalg.norm(0.5 * (A + B) - pts[1]))
            if th - 2 * dv < 2 * r + 2.4:
                continue
            near = False
            for S0, S1, rs in lines:
                Q = S0 + (S1 - S0) * np.linspace(0, 1, 200)[:, None]
                U = A + (B - A) * np.linspace(0, 1, 9)[:, None]
                near |= bool(np.linalg.norm(Q[:, None] - U[None], axis=2).min() < rs + r + 1.5)
            cyl = _cyl(A, B, r)
            if near or any(getattr(a, "m3d_role", None) in ("servo", "spoiler", "bay") and _bb_overlap(cyl, g, 1.0) for a, g in avoid if g is not None):
                continue
            ok.append((float(s), cyl))
        if ok:
            pins += [ok[0][1]] + ([ok[len(ok) // 2][1]] if len(ok) >= 7 else []) + ([ok[-1][1]] if ok[-1][0] - ok[0][0] > 12 else [])
    return planes, pins


def _surface_pieces(kind, sp, surf, cuts, pr, ctrl, avoid, warns, post=(), opt=None):
    """Piezas del lado derecho (o de la deriva entera). avoid: [(herramienta, herramienta engordada para el hueco)].
    ctrl: un mando (dict) o una lista (anexo 3; los spoilers van aparte). post: herramientas que se restan al final (canal del cable)."""
    L, vert = surf.L, surf.vert
    joint, clear, Lt, pin_d = pr["joint"], pr["clear"], pr["tenon_len"], pr["pin_d"]
    stc = sp["structure"]
    mode = stc["mode"]
    shell, wall = mode in ("shell", "geodesic"), stc["wall"]          # piel hueca (geodésica: costillas a ±45° en vez de rectas)
    skel = mode == "skeleton"                                          # esqueleto: sin piel (aircraft_ctx.skeleton_wing)
    hollow = shell or skel
    st = [0.0] + list(cuts) + [L]
    nseg = len(st) - 1
    sdir = np.array([0.0, 0.0, 1.0]) if vert else np.array([0.0, 1.0, 0.0])
    e_t = max(2.0, wall + 0.8) if hollow else 2.0
    e_h = e_t - clear
    coll = (Lt + 3.0) if joint in ("tenon", "pins") else 3.0
    opt = opt or {}                         # v3: nombre, juntas forzadas, quiebros… (vacío = igual que siempre)
    fit = bool(opt) or pr.get("fit") == 2   # espiga y hueco con el mismo tope y la misma conicidad (v3 y aviones nuevos)
    label = opt.get("label") or {"wing": "Ala", "htail": "Estabilizador", "vtail": "Deriva"}[kind]
    breaks, fixed = set(opt.get("breaks", ())), opt.get("fixed") or {}
    e0 = surf.miter_len() if opt else 0.0   # cola en V: la raíz se prolonga y se recorta en Y = 0
    side = "R" if surf.sides == 2 else ""
    ctrls = [c for c in (ctrl if isinstance(ctrl, list) else [ctrl]) if c]
    trail = [c for c in ctrls if c.get("kind") != "spoiler"]           # mandos detrás de la bisagra (el spoiler es una tapa arriba)
    # --- largueros
    holes, tubes, spar_info = [], [], []
    spl_ = []                               # [(larguero, inicio mm, fin mm, P0, P1)]
    for s in sp.get("spars", []):
        if opt:                             # v3: un tramo recto entre quiebros de diedro, hasta donde quepa
            for a, b, A_, B_ in _spar_runs(surf, s, clear, warns, label):
                spl_.append((dict(s, t0=a / L, end=b / L), a, b, A_, B_))
        elif s.get("line") == "straight":                     # (aquí nunca llega un estabilizador de una pieza: es siempre v3)
            y_, A_, B_ = _mnd().spar_line(surf, s, clear)
            if y_ >= 15:
                spl_.append((dict(s, end=y_ / L), 0.0, y_, A_, B_))
        else:                               # end < 1: larguero que no llega a la punta
            spl_.append((s, 0.0, s.get("end", 1.0) * L, surf.point(0.0, s["pos"]), surf.point(s.get("end", 1.0), s["pos"])))
    if opt.get("one"):                      # de una pieza: el tubo sólo puede entrar por una punta, así que el agujero tiene que salir por ella
        old, spl_ = spl_, []
        for q, a, b, A_, B_ in old:
            if b < L - 0.5 and not _mnd().out_tip(surf, q, A_, B_, clear):
                warns.append(f"{label}: en una sola pieza, el larguero no puede entrar por la punta: se quita. Muévelo hacia donde el perfil es más grueso.")
            else:
                spl_.append((q, a, b, A_, B_) if b >= L - 0.5 else (dict(q, t0=0.0, end=1.0), a, L, A_, A_ + (B_ - A_) * (L / max(b, 1e-6))))
    for s, sa_, sb_, P0, P1 in spl_:
        u = (P1 - P0) / np.linalg.norm(P1 - P0)
        r = (s["d"] + clear) / 2
        skind, smeta = s.get("kind", "tube"), {}
        if skind in ("tube", "rod"):
            holes.append(_cyl(P0 - (2 + e0) * u, P1 + 3 * u, r))
            if hollow:
                tubes.append(_cyl(P0 - (2 + e0) * u, P1 + 3 * u, r + 1.2))
        else:                                   # pletina (ranura d × h) o viga impresa (alma de piel a piel)
            hl, tb, smeta = _ctx().spar_tools(surf, s, P0, P1, u, clear, wall, hollow, warns, label)
            holes.append(hl)
            if hollow:
                tubes.append(tb)
        th_tip = min(surf.mid(s.get("end", 1.0), s["pos"])[1], surf.mid(0.0, s["pos"])[1]) if s.get("line") != "straight" else 1e3
        spar_info.append({"d": s["d"], "pos": s["pos"], "length": float(np.linalg.norm(P1 - P0)),
                          "p0": [round(float(v), 3) for v in P0], "p1": [round(float(v), 3) for v in P1]})
        if skind != "tube":
            spar_info[-1].update(kind=skind, h=smeta.get("h"), eu=smeta.get("eu"), ev=smeta.get("ev"), end=s.get("end", 1.0))
        if opt and (surf.breaks or sb_ < L - 1 or sa_ > 0.5):
            spar_info[-1].update({"from": round(sa_, 1), "to": round(sb_, 1)})
        if s.get("line") == "straight":
            spar_info[-1].update({"straight": round(sb_, 1), "to": round(sb_, 1)}, **({"through": True} if sa_ < 0.5 and _mnd().through(surf, s) else {"from": round(sa_, 1)}))
        if skind in ("tube", "rod") and not opt and th_tip < s["d"] + clear + 1.6:
            warns.append(f"{label}: el larguero de Ø{s['d']:g} mm casi no cabe en el perfil (espesor {th_tip:.1f} mm en la punta). Usa uno más fino o muévelo.")
        if s.get("line") != "straight" and any(s["pos"] > c["hinge"] - 0.06 for c in trail):
            warns.append(f"{label}: el larguero al {s['pos'] * 100:.0f} % de la cuerda choca con la superficie de mando: muévelo hacia delante.")
    # --- superficies de mando (cada una con su bisagra, su corte y su tabique)
    for c in trail:
        cg = c["gap"]
        c["ctip"] = c["sb"] >= L - 0.5
        c["hf"], c["slope"] = surf.hinge_fn(c["sa"], max(c["sb"], c["sa"] + 1), c["hinge"])
        c["mlo"], c["mhi"] = c["sa"] - cg / 2, (L + 5 if c["ctip"] else c["sb"] + cg / 2)
        rnd = c.get("rnd")                      # frente redondo: el ala lleva un canal a juego (aircraft_mandos)
        c["cutm"], c["cutr"] = None if rnd else surf.cutter(c["hf"], -cg / 2, c["mlo"], c["mhi"]), []      # (con canal, se hace para cada pieza)
        c["cutc"] = surf.cutter(c["hf"], cg / 2, c["sa"] + cg / 2, L + 5 if c["ctip"] else c["sb"] - cg / 2)
        c["bay"] = ([] if rnd else [surf.cutter(c["hf"], -cg / 2 - wall, c["mlo"] - wall, c["mhi"] if c["ctip"] else c["mhi"] + wall)]) if shell else []
        c["keep"] = _ctx().hinge_keep(surf, c) if skel else None
    c0_ = trail[0] if trail else None
    hf = c0_["hf"] if c0_ else None
    g, mlo, mhi = (c0_["gap"], c0_["mlo"], c0_["mhi"]) if c0_ else (0.0, 0.0, 0.0)

    def xlim(s):
        v = [surf.local_x(s, c["hf"](s)[0] - c.get("front", c["gap"] / 2), "min") - e_t - 1.0 for c in trail if c["mlo"] - Lt - 4 <= s <= c["mhi"] + Lt + 4]
        return min(v) if v else None

    def xlims(*S):
        """Tope de cuerda de una espiga en cada estación. v3: el mismo en todas (un mando que empieza justo al acabar la espiga la dejaba coja)."""
        v = [xlim(s) for s in S]
        if fit and any(q is not None for q in v):
            v = [min(q for q in v if q is not None)] * len(v)
        return v

    def tenon_poly(s, xr, e):               # sección intermedia de la espiga en un nodo de la planta (quiebro)
        P, _ = surf.inner(s / L, e, xr=xr)
        return None if P is None else surf.place(s / L, P)

    def tenon_at(sc, start):
        ta, tb, hb = start, sc + Lt, sc + Lt + clear
        la, lb, lc = xlims(ta, tb, hb)
        Pa, xra = surf.inner(ta / L, e_t, min_t=1.6, x_max=la)
        Pb, xrb = surf.inner(tb / L, e_t, min_t=1.6, x_max=lb)
        _, xrc = surf.inner(hb / L, e_t, min_t=1.6, x_max=lc)
        if Pa is None or Pb is None:
            return None, None
        xrc = xrc or xrb
        ha = min(start, sc - 1.5)
        ka = (ta - ha) / (hb - ta) if fit else 0.0      # muy afilada (delta): el hueco sigue la conicidad de la espiga hasta ha
        xha = (xra[0] + (xra[0] - xrc[0]) * ka, xra[1] + (xra[1] - xrc[1]) * ka)
        Ha, _ = surf.inner(ha / L, e_h, xr=(xha[0] - clear, xha[1] + clear))
        Hb, _ = surf.inner(hb / L, e_h, xr=(xrc[0] - clear, xrc[1] + clear))
        if Ha is None or Hb is None:
            return None, None
        MP, MH = [], []
        for y in surf.ss(ta, tb, 0.05)[1:-1]:
            q = (y - ta) / (tb - ta)
            xm = (xra[0] + (xrb[0] - xra[0]) * q, xra[1] + (xrb[1] - xra[1]) * q)
            Pm, Hm = tenon_poly(y, xm, e_t), tenon_poly(y, (xm[0] - clear, xm[1] + clear), e_h)
            if Pm is None or Hm is None:
                return None, None
            MP.append(Pm)
            MH.append(Hm)
        return (_loft([surf.place(ta / L, Pa)] + MP + [surf.place(tb / L, Pb)]),
                _loft([surf.place(ha / L, Ha)] + MH + [surf.place(hb / L, Hb)]))

    def tenon_void(sc):
        """Hueco interior de la espiga (paredes ≥ 1 mm y tapa en la punta): la espiga maciza pesaba mucho. None si no cabe."""
        wt = max(wall, 1.0)
        la, lb, _ = xlims(sc - 1.5, sc + Lt, sc + Lt + clear)
        _, xra = surf.inner((sc - 1.5) / L, e_t, min_t=1.6, x_max=la)
        _, xrb = surf.inner((sc + Lt) / L, e_t, min_t=1.6, x_max=lb)
        if xra is None or xrb is None or Lt - wt < 3:
            return None
        x0, x1 = max(xra[0], xrb[0]) + wt, min(xra[1], xrb[1]) - wt
        P = []
        for s in surf.ss(sc, sc + Lt - wt, 0.05):
            Q, _ = surf.inner(s / L, e_t + wt, min_t=0.8, x_min=x0, x_max=x1)
            if Q is None:
                return None
            P.append(surf.place(s / L, Q))
        return _loft(P)

    def pins_at(sc):
        c = surf.chord(sc / L)
        xl = xlim(sc)
        ok = []
        for fr in (0.1, 0.13, 0.16, 0.2, 0.35, 0.42, 0.5, 0.58, 0.65):
            if xl is not None and fr * c > xl - pin_d / 2 - 1:
                continue
            th = min(surf.mid((sc - Lt) / L, fr)[1], surf.mid((sc + Lt) / L, fr)[1])
            if surf.multi and opt:              # en un quiebro el pasador recto se aparta de la línea media
                dv = 0.5 * (surf.point((sc - Lt) / L, fr) + surf.point((sc + Lt) / L, fr)) - surf.point(sc / L, fr)
                th -= 2 * float(np.linalg.norm(dv))
            if th < pin_d + clear + 3.0:
                continue
            if any(abs(fr - (s["pos"] if s.get("line") != "straight" else (surf.x0 + s["pos"] * surf.cr - surf.xle(sc / L)) / c)) * c < (s["d"] + clear) / 2 + (pin_d + clear) / 2 + 1.5 for s in sp.get("spars", [])):
                continue
            ok.append(fr)
        if not ok:
            return []
        sel = [ok[0]] if len(ok) == 1 or (ok[-1] - ok[0]) * c < pin_d + 4 else [ok[0], ok[-1]]
        if pr.get("pin_count") == 1:
            sel = sel[:1]
        elif pr.get("pin_count") == 3 and len(sel) == 2:
            mid = max(ok, key=lambda x: min(x - sel[0], sel[1] - x))
            if min(mid - sel[0], sel[1] - mid) * c >= pin_d + 4:
                sel.insert(1, mid)
        return [_cyl(surf.point((sc - Lt) / L, fr), surf.point((sc + Lt) / L, fr), (pin_d + clear) / 2) for fr in sel]

    def joint_at(sc, start):
        if sc in fixed:                         # junta impuesta (la deriva que se parte en el estabilizador: pasadores que lo atraviesan)
            return fixed[sc]
        if joint == "tenon" or (sc == 0.0 and e0 and joint != "none"):
            tn, hl = tenon_at(sc, start)
            if tn is not None:
                return ("tenon", (tn, hl))
            warns.append(f"{label}: el perfil es muy fino en el corte a {sc:.0f} mm para una espiga: se usan pasadores.")
        if joint in ("tenon", "pins") and not (sc == 0.0 and e0):
            pins = pins_at(sc)
            if pins:
                return ("pins", pins)
            warns.append(f"{label}: no caben pasadores en el corte a {sc:.0f} mm: esa junta solo se pega.")
        return ("none", None)

    J = {i: joint_at(st[i], st[i] - 1.5) for i in range(1, nseg)}
    root = joint_at(0.0, -e0 if e0 else 0.0) if not vert else ("none", None)
    miter = surf.miter_tool() if e0 else None

    def make_key():
        kr = root[1][0]
        hs = [h for h in holes if h is not None]
        if not opt:
            k_ = _single(kr.fuse(kr.mirror(Plane.XZ), glue=True))
            return _cut(k_, hs + [h.mirror(Plane.XZ) for h in hs])
        # v3: cada mitad con su agujero y en su sitio del mundo (en V, llave doblada con el ángulo exacto)
        kr = _cut(kr, hs + ([miter] if miter is not None else []))
        kr = surf.shape_world(kr)
        k_ = _single(kr.fuse(kr.mirror(Plane.XZ), glue=True))
        return _cut(k_, list(opt.get("key_tools", ())))
    key = None
    if opt and root[0] == "tenon" and _want(0):
        key = make_key()
        if not _key_solids(key):                # algo (el tubo de la turbina) ocupa el sitio de la llave: raíz maciza, sin hueco para ella
            key, root, opt["no_key"] = None, ("none", None), True
    pieces = []
    names = _seg_names(opt.get("name_r") or (f"{label} derecha" if kind == "wing" else (f"{label} derecho" if kind == "htail" else label)), nseg, vert)
    group = kind
    fx = {"type": "surf", "kind": kind, "surf": surf, "holes": holes, "tubes": tubes, "spar_info": spar_info, "shell": shell,
          "wall": wall, "stc": stc, "ctrl": c0_, "hf": hf, "g": g, "mlo": mlo, "mhi": mhi, "J": J, "root": root, "nseg": nseg,
          "st": st, "Lt": Lt, "clear": clear,     # para aircraft_build: costillas, largueros y juntas de cada pieza (features / info)
          "ctrls": ctrls, "mode": mode, "skel": skel}
    xsp = {}
    if any(c.get("pin") for c in trail):
        fx["rods"] = _mnd().rods(surf, trail)
    if opt:
        for j in range(nseg):
            pl, pn = chord_split(surf, st[j], st[j + 1], pr, trail, sp, avoid, wall)
            if pl:
                xsp[j] = (pl, pn if joint != "none" else [])
        fx.update(xsplit=xsp)
        fx.update(label=label, link_pins=opt.get("link_pins") or [], names=opt.get("names"), name_l=opt.get("name_l"), root_note=opt.get("root_note"))
    again = False
    for j, nth in [(j, n) for j in range(nseg) for n in range(4)]:      # (hasta 4 veces: con el canal de un mando, OCC a veces deja una cara sin mallar; se repite con los labios corridos una décima)
        if nth and not again:
            continue
        again, seen = False, len(pieces)
        if not _want(j):                        # construcción repartida en procesos: esta pieza la hace otro trabajo
            continue
        s0, s1 = st[j], st[j + 1]
        chan = [c for c in trail if c.get("rnd") and c["mlo"] - wall - 1 < s1 and c["mhi"] + wall + 1 > s0]
        for c in chan:
            q, c["bay"] = _mnd().fixed_cuts(surf, c, wall, shell, 0.11 * nth)
            c["cutm"], c["cutr"] = q[0], q[1:]
        shape = surf.solid(s0 - e0 if j == 0 else s0, s1)
        adds, tools = [], list(holes)
        if j == 0 and miter is not None:
            tools.append(miter)
        xpl, xpin = xsp.get(j, ([], []))        # trozo partido también a lo largo de la cuerda (deltas): tabique macizo + pasadores
        tools += xpin
        webs = [_box((x - max(1.6, wall), -2000, -2000), (x + max(1.6, wall), 3000, 3000)) for x in xpl]
        jin = J[j] if j > 0 else root
        if jin[0] == "tenon":
            tools.append(jin[1][1])
        elif jin[0] == "pins":
            tools += jin[1]
        if j < nseg - 1:
            jout = J[j + 1]
            if jout[0] == "tenon":
                adds.append(jout[1][0])
            elif jout[0] == "pins":
                tools += jout[1]
        tools += [q for c in trail if c["mlo"] < s1 and c["mhi"] > s0 for q in [c["cutm"]] + c["cutr"]]
        tools += [a for a, _ in avoid]
        if adds:
            shape = _single(shape.fuse(*adds))
        shape = _cut(shape, tools)
        if trail or avoid:                      # seguro: OCC a veces se salta un mando o un hueco de servo (aircraft_ctx)
            shape = _ctx().guard_cuts(shape, surf, [c for c in trail if c["mlo"] < s1 and c["mhi"] > s0], s0, s1, avoid)
        if opt:                                 # v3: ninguna herramienta sin cortar y sólido válido
            shape = _verify_cut(shape, tools)
        elif fit:
            shape = _recut(shape, [jin[1][1] if jin[0] == "tenon" else None] + [a for a, _ in avoid])
        ribs, va, vb, diag, hkeep = [], s0, s1, [], []
        if any(c.get("pin") or c.get("ca") for c in trail):       # orejas y taladro de la varilla, o ranuras de las bisagras de lámina
            shape, hkeep = _mnd().add_fixed(shape, surf, [c for c in trail if c["sa"] - 2 < s1 and s0 < L], s0, s1, wall, hollow)
        if hollow:
            jn_in = (J[j] if j > 0 else root) if (j > 0 or not vert) else ("none", None)
            jn_out = J[j + 1] if j < nseg - 1 else ("none", None)
            bulk = max(stc["rib_t"], wall, 1.0)
            c0 = coll if (j > 0 or not vert) else wall + opt.get("root_solid", 0.0)
            if jn_in[0] == "tenon":             # lado del hueco: tabique justo tras el fondo
                c0 = Lt + clear + bulk
            elif jn_in[0] == "pins":            # pasadores: tabique en el corte + un refuerzo macizo alrededor de cada pasador
                c0 = bulk
            c1 = coll if j < nseg - 1 else wall
            male = jn_out[0] == "tenon"
            if male:                            # lado de la espiga: sólo un tabique junto al corte (la espiga va hueca)
                c1 = 1.5 + max(stc["rib_t"], wall, 1.2)
            elif jn_out[0] == "pins":
                c1 = bulk
            bosses = list(webs)
            for jn in (jn_in, jn_out, ("pins", xpin)):
                for c in (jn[1] if jn[0] == "pins" else []):
                    a, b = np.array(c.axis_m3d[0]), np.array(c.axis_m3d[1])
                    u = (b - a) / np.linalg.norm(b - a)
                    # (los que cosen las dos partes de un trozo ya nacen pegados a su tabique: en un ala gruesa, la caja de piel a piel pesaba 30–50 g de más)
                    bosses.append((_cyl if jn[1] is xpin else lambda *q: _boss(surf, *q))(a - u, b + u, c.axis_m3d[2] + 1.2))
            if j == 0 and opt.get("one"):       # estabilizador de una pieza: en el centro, sólo una costilla
                c0 = max(stc["rib_t"], wall) / 2
            bosses += hkeep
            va, vb = s0 + c0 + (e0 if j == 0 else 0.0), s1 - c1
            cells = []
            rt = stc["rib_t"]
            if skel:                            # esqueleto: se vacía entre costillas (sin piel) y se conservan largueros y bordes
                if vb - va > 2:
                    ribs = [r for r in _rib_positions(stc, L) if va + rt + 1 < r < vb - rt - 1]
                keep = list(tubes) + bosses + [b for _, b in avoid] + [c["keep"] for c in trail if c["mlo"] - 5 < vb and c["mhi"] + 5 > va]
                shape = _ctx().skeleton_wing(shape, surf, va, vb, ribs, rt, keep, tenon_void(s1) if male else None)
            elif vb - va > 2:
                if mode != "geodesic":          # geodésica: sin costillas rectas (van en diagonal, más abajo)
                    ribs = [r for r in _rib_positions(stc, L) if va + rt + 1 < r < vb - rt - 1]
                edges = [va] + [x for r in ribs for x in (r - rt / 2, r + rt / 2)] + [vb]
                for a, b in zip(edges[0::2], edges[1::2]):
                    cell = surf.inner_solid(a, b, wall)
                    if cell is not None:
                        cells.append(cell)
            tv = tenon_void(s1) if male and not skel else None
            if tv is not None:
                cells.append(tv)
            if cells:
                vt = list(tubes) + bosses + [b for _, b in avoid] + [q for c in trail if c["mlo"] - wall < vb and c["mhi"] + wall > va for q in c["bay"]]
                if mode == "geodesic" and vb - va > 2:
                    dg, diag = _ctx().diag_slabs(surf, va, vb, rt, stc["rib_spacing"])
                    vt += dg
                void = Compound(cells)
                vt = [t for t in vt if t is not None and _bb_overlap(void, t)]
                if vt:
                    void = _no_lost(void.cut(*vt), cells, vt)
                    if mode == "geodesic":      # OCC a veces se salta en silencio las diagonales: la pieza salía hueca y sin una sola costilla
                        dg = [t for t in dg if _bb_overlap(void, t)] if vb - va > 2 else []
                        left = lambda: any((void & t).volume > 0.5 for t in dg[::3])
                        if left():
                            void = void.cut(*dg)
                            for t in dg if left() else []:
                                void = void.cut(t)
                            if left():
                                warns.append(f"{names[j]}: las costillas en diagonal no han salido en esta pieza: usa «Piel + costillas».")
                shape = _with_cavities(shape, [void])
        if post:                                # canal del cable del servo (atraviesa costillas y tabiques)
            shape = _cut(shape, list(post))
        bases = [-sdir] + ([sdir] if j == nseg - 1 else [])
        if "bases" in opt:
            bases = opt["bases"](j, nseg, sdir, bases)
        ex = (0, 0, 30 * j) if vert else (0, 30 * (j + 1), 0)
        pid = f"{kind}{side}_{j + 1}" if vert else f"{kind}_R{j + 1}"
        for q, (part, xr) in enumerate(_split_x(shape, xpl)):
            kw = {}
            if xpl:
                n_ = len(xpl)
                tag = ("delante", "detrás") if n_ == 1 else ("delante", "centro", "detrás") if n_ == 2 else [f"parte {i + 1}" for i in range(n_ + 1)]
                kw = {"xr": xr, "joints": [{"with_id": f"{pid}{'abcdef'[o]}", "kind": "pasadores" if xpin else "a tope", "at": f"X = {xpl[min(q, o)]:.0f} mm",
                                            "len": Lt if xpin else None, "clear": clear if xpin else None} for o in (q - 1, q + 1) if 0 <= o <= n_]}
                ex = (30.0 * (q - n_ / 2), ex[1], ex[2])
            pieces.append(_piece(pid + ("abcdef"[q] if xpl else ""), names[j] + (f", {tag[q]}" if xpl else ""), group, part, bases, ex,
                                 solid_mode=not shell, seg=j, fx=fx, span=(s0, s1), ribs=ribs, void=(va, vb), diag=diag, fallback=not bases, **kw))
        if chan and nth < 3 and any(_mnd().open_mesh(p["shape"]) for p in pieces[seen:]):
            again = True
            del pieces[seen:]
    # --- superficies de mando (piezas propias, partidas en los cortes si cada trozo mide ≥ 40 mm)
    plan_c, tot = [], {}
    for c in trail:
        lo_c, hi_c = c["sa"] + c["gap"] / 2, (L if c["ctip"] else c["sb"] - c["gap"] / 2)
        rng = [_mnd().span_of(c, L)[0]] + [x for x in st[1:-1] if lo_c + 40 <= x <= hi_c - 40] + [hi_c]
        plan_c.append((c, rng))
        tot[c["group"]] = tot.get(c["group"], 0) + len(rng) - 1
    slot, num = 0, {}
    for c, rng in plan_c:
        g, hf_c = c["gap"], c["hf"]
        cnames = c["label"] + opt.get("ctrl_side", "" if vert else " derecho")
        if vert:
            nh = np.array([-1.0, 0.0, c["slope"]])
        else:
            nh = np.array([-1.0, c["slope"], 0.0])
        nh /= np.linalg.norm(nh)
        for k in range(len(rng) - 1):
            slot += 1
            num[c["group"]] = n = num.get(c["group"], 0) + 1
            if not _want(slot):
                continue
            u0, u1 = rng[k], rng[k + 1]
            rnd, hk = c.get("rnd"), []
            shape = _mnd().moving(surf, c, u0, u1) if rnd else surf.solid(u0, u1) & c["cutc"]
            shape = _cut(_single(shape), [a for a, _ in avoid])
            if c.get("trim"):                   # extremos libres y, con cinta, el bisel (aircraft_mandos)
                shape = _mnd()._cut_all(shape, _mnd().trim_tools(surf, c, u1) + (_mnd().bevel(surf, c, u0, u1) if c.get("bevel") else []))
                hk = _mnd().trim_tools(surf, c, u1, wall) + (_mnd().bevel(surf, c, u0, u1, wall) if c.get("bevel") else []) if shell else []
            outer = shape
            if rnd:
                shape = _mnd()._cut_all(shape, _mnd().moving_cuts(surf, c, u0, u1))
                hk += _mnd().moving_cuts(surf, c, u0, u1, wall) if shell else []
            cribs = []
            if shell and u1 - u0 > 2 * wall + 4:
                v = surf.inner_solid(u0 + wall, u1 - wall, wall, xmin_fn=lambda s: surf.local_x(s, hf_c(s)[0] + _mnd().void_back(c), "max") + wall + 0.15)
                v2 = _mnd().moving_void(surf, c, u0, u1, wall) if rnd else None
                for v in (v, v2):
                    if v is None:
                        continue
                    vt = [b for b in [b for _, b in avoid] + hk if _bb_overlap(v, b)]
                    if vt:
                        v = v.cut(*vt)
                    shape = _with_cavities(shape, [v])
            elif skel and u1 - u0 > 2 * stc["rib_t"] + 4:
                shape, cribs = _ctx().skeleton_ctrl(shape, surf, c, u0, u1, stc, [b for _, b in avoid])
            jseg = max(i for i in range(nseg) if st[i] <= u0 + 1e-6)
            ex = (40, 0, 30 * jseg) if vert else (40, 30 * (jseg + 1), 0)
            cid = c["group"] + opt.get("sfx", "")
            kw = {}
            stand = rnd or c.get("bevel")
            if stand:                           # nariz redonda o biselada: se imprime de pie, con el taladro (o las ranuras) en vertical
                kw["hinge_outer"] = outer
                if u1 - u0 <= pr["bed"][2]:
                    kw["orient_text"] = "De pie sobre su extremo interior, con el agujero de la varilla en vertical (sin soportes)" if c.get("pin") else "De pie sobre su extremo interior (sin soportes)"
            pieces.append(_piece(f"{cid}{side}_{n}" if vert else f"{cid}_R{n}", cnames if tot[c["group"]] == 1 else f"{cnames} {n}", c["group"],
                                 shape, [-sdir] if stand else [nh, -sdir], ex, solid_mode=not shell, fallback=True, seg=jseg, fx=fx, span=(u0, u1),
                                 ctrl_piece=True, ctrl=c, ribs=cribs, **kw))
    spl = [c for c in ctrls if c.get("kind") == "spoiler"]     # spoilers: tapas del extradós (anexo 3)
    ntot = sum(_ctx().spoiler_count(c, st) for c in spl)
    for c in spl:
        sps, slot, num["spoiler"] = _ctx().spoiler_pieces(c, surf, st, avoid, holes, fx, slot, num.get("spoiler", 0), ntot, vert)
        for p in sps:
            if opt.get("sfx"):
                p["id"] = p["id"].replace("spoiler_", f"spoiler{opt['sfx']}_")
        pieces += sps
    if not opt and root[0] == "tenon" and _want(0):
        key = make_key()
    return pieces, key, spar_info, root[0], [J[i][0] for i in range(1, nseg)]


def _split_x(shape, planes):
    """Parte un sólido por planos X = cte: [(trozo, (xmin, xmax))]."""
    if not planes:
        return [(shape, None)]
    out, lim = [], [-9000.0] + list(planes) + [9000.0]
    for a, b in zip(lim[:-1], lim[1:]):
        tools = [_box((-9500.0, -3000, -3000), (a, 3000, 3000))] if a > -9000 else []
        tools += [_box((b, -3000, -3000), (9500.0, 3000, 3000))] if b < 9000 else []
        out.append((_cut(shape, tools), (a, b)))
    return out


def _verify_cut(shape, tools):
    """Seguro de las booleanas (v3): si el centro o el eje de alguna herramienta sigue dentro del sólido, se vuelve a cortar con ella sola.
    Si el sólido queda no válido se intenta reparar."""
    ctx = _ctx()
    for t in tools:
        if t is None or not _bb_overlap(shape, t):
            continue
        ax = getattr(t, "axis_m3d", None)
        P = getattr(t, "m3d_probe", None)
        if P is None and ax is not None:
            a, b = np.array(ax[0]), np.array(ax[1])
            P = [a + (b - a) * u for u in (0.15, 0.35, 0.5, 0.65, 0.85)]
        if not P:
            continue
        try:
            if any(ctx._inside(shape, P)):
                shape = _cut(shape, [t])
        except Exception:
            pass
    if not shape.is_valid:
        try:
            fx = shape.fix()
            if fx is not None and fx.is_valid and abs(fx.volume - shape.volume) < 0.01 * max(shape.volume, 1):
                shape = _single(fx)
        except Exception:
            pass
    return shape


# ----------------------------------------------------------------------------------------------------------- v3: superficies del avión
def surfaces(d, afs=None):
    """Superficies encendidas del diseño normalizado: OrderedDict clase → Surf, ya colocadas (lado derecho). Ver interfaz_v3.md."""
    out = OrderedDict()
    t = d.get("tail") or {}
    typ = t.get("type", "conventional")
    if d.get("type") == "flying_wing":
        from mech3d import aircraft_fw
        out["wing"] = aircraft_fw.make_surf(d, afs or aircraft_fw._airfoils(d))
        return out
    afs = afs or _airfoils(d)
    for k in SURF_ORDER:
        p = d.get(k)
        if not isinstance(p, dict) or (k != "wing" and not p.get("on")):
            continue
        a = afs[p["airfoil"]]
        if k == "vtail":
            two = t.get("fins", 1) == 2
            drop = t.get("ventral", 0.0) * p["height"]
            if typ == "h":
                drop = max(drop, 0.06 * d["htail"]["tip_chord"] + 2.0)
            out[k] = Surf(k, p, a, a, roll=-t.get("cant", 0.0) if two else 0.0, y0=t.get("fin_y", 0.0) if two else 0.0, drop=drop, twin=two)
        elif k == "htail":
            roll = {"v": 1.0, "inv_v": -1.0}.get(typ, 0.0) * t.get("vangle", 38.0)
            out[k] = Surf(k, p, a, a, roll=roll)
        else:
            out[k] = Surf(k, p, a, afs[p["tip_airfoil"] or p["airfoil"]], role=p.get("role") if k != "wing" else "main")
    if is_v3(d):
        two = _twin().y(d)
        for k, s in out.items():
            s.v3 = True
            s.level = bool(two) and k in ("wing", "htail") and not s.breaks and not s.dih
    return out


def make_fus(d):
    """Fuselaje del diseño (o None): la clase Fus de siempre o la de aircraft_body si el diseño usa algo de v3."""
    if not d["fuselage"]["on"]:
        return None
    if is_v3(d):
        fn = _hook("make_fus")
        if fn is not None:
            F = fn(d)
            if F is not None:
                return F
    return Fus(d["fuselage"], d["wing"])


def _in_poly(P, Q):
    """Puntos P (n,2) dentro del polígono Q (m,2) (regla par-impar)."""
    A, B = Q, np.roll(Q, -1, 0)
    x, y = P[:, 0][:, None], P[:, 1][:, None]
    c = (A[:, 1] > y) != (B[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = A[:, 0] + (y - A[:, 1]) * (B[:, 0] - A[:, 0]) / (B[:, 1] - A[:, 1])
    return ((c & (x < xi)).sum(1) % 2) == 1


def in_fus(F, P, grow=0.0):
    """¿Qué puntos del mundo caen dentro del fuselaje (engordado `grow`)?"""
    P = np.asarray(P, float).reshape(-1, 3)
    out = np.zeros(len(P), bool)
    if F is None:
        return out
    if getattr(F, "ty", 0.0):                               # dos cuerpos: se mira en el marco de uno
        P = np.c_[P[:, 0], np.abs(P[:, 1]) - F.ty, P[:, 2]]
    ok = np.where((P[:, 0] > -grow) & (P[:, 0] < F.Ln + grow))[0]
    keys = np.round(np.clip(P[ok, 0], 0.01, F.Ln - 0.01) / 2.0) * 2.0
    for X in np.unique(keys):
        sel = ok[keys == X]
        S = np.asarray(F.sec(float(min(max(X, 0.01), F.Ln - 0.01))), float)[:, 1:3]
        if grow:
            c = S.mean(0)
            v = S - c
            S = c + v * (1 + grow / np.maximum(np.linalg.norm(v, axis=1), 1.0))[:, None]
        out[sel] = _in_poly(P[sel][:, 1:3], S)
    return out


def exit_station(surf, F, grow=1.0):
    """Última estación (mm) de la superficie con alguna parte dentro del fuselaje, o None si no lo toca."""
    if F is None:
        return None
    last = None
    ty = getattr(F, "ty", 0.0)
    lim = min(surf.L, max(F.W, F.H) * 1.6 + 20 + ty)
    for s in np.linspace(0.0, lim, 160 if ty else 60):
        if in_fus(F, surf.to_world(surf.place(s / surf.L, surf.outline(s / surf.L)[::4])), grow).any():
            last = float(s)
    return last


def _free_runs(ok, S):
    runs, a = [], None
    for i, v in enumerate(ok):
        if v and a is None:
            a = i
        if (not v or i == len(ok) - 1) and a is not None:
            b = i if v else i - 1
            runs.append((float(S[a]), float(S[b])))
            a = None
    return runs


def ctrl_range(surf, d, F, surfs, hinge, gap, sa, sb, warns, lab, say=True):
    """v3: tramo más largo de [sa, sb] donde el mando puede moverse ±25° sin tocar fuselaje, derivas, estabilizador ni la otra mitad de una
    cola en V, sin cruzar un quiebro de diedro ni pasar de la puntera. Devuelve (sa, sb) o None."""
    L = surf.L
    sb = min(sb, surf.ctrl_end)
    if sb - sa < 5:
        return None
    S = np.linspace(sa, sb, max(12, int((sb - sa) / 1.5)))
    pts, idx = [], []
    for i, s in enumerate(S):
        t = s / L
        c = surf.chord(t)
        zh, _ = surf.mid(t, hinge)
        for f in (0.05, 0.35, 0.7, 1.0):
            x = hinge + (1 - hinge) * f
            zm, th = surf.mid(t, x)
            r = (x - hinge) * c
            for dg in (-25.0, 0.0, 25.0):
                a = math.radians(dg)
                pts.append((hinge * c + r * math.cos(a), zh + (zm - zh) + r * math.sin(a)))
                idx.append(i)
    pts, idx = np.array(pts), np.array(idx)
    W = np.vstack([surf.place(S[i] / L, pts[idx == i]) for i in range(len(S))])
    W = surf.to_world(W)
    g = 1.5 * gap + 0.5
    bad = in_fus(F, W, g)
    for k, o in (surfs or {}).items():
        if k == surf.kind or (k in WING_KINDS and surf.kind in WING_KINDS):
            continue
        bad |= o.contains(W, g)
    if surf.roll and not surf.vert or surf.vert and surf.y0 > 0:
        bad |= W[:, 1] < gap + 0.5                          # la otra mitad de la V / la otra deriva
    free = np.ones(len(S), bool)
    free[np.unique(idx[bad])] = False
    blocks = _hook("ctrl_blocks")
    for a, b in (blocks(d, surf.kind, surf) or []) if blocks else []:
        free[(S > a) & (S < b)] = False
    runs = []
    for a, b in _free_runs(free, S):                        # partir en los quiebros
        lim = [a] + [y for y in surf.breaks if a < y < b] + [b]
        for p, q in zip(lim[:-1], lim[1:]):
            runs.append((p + (1.5 + gap if p in surf.breaks else 0.0), q - (1.5 + gap if q in surf.breaks else 0.0)))
    runs = [r for r in runs if r[1] - r[0] >= 5]
    if not runs:
        return None
    r = max(runs, key=lambda r: r[1] - r[0])
    if say and any(sa + 1 < y < sb - 1 for y in surf.breaks):
        warns.append(f"{lab}: un mando no puede cruzar un quiebro del ala: ahora va de {r[0]:.0f} a {r[1]:.0f} mm de la raíz.")
    elif say and (r[0] > sa + 4 or r[1] < sb - 4):
        warns.append(f"{lab}: se acortó (de {r[0]:.0f} a {r[1]:.0f} mm de la raíz) para que pueda moverse sin tocar otras piezas.")
    return r


def _ctrl_v3(kind, d, surf, F, surfs, warns):
    """Como _ctrl_params, para diseños v3 (huelgos comprobados punto a punto con todas las formas de cola y fuselaje)."""
    c = d[kind].get({"htail": "elevator", "vtail": "rudder"}.get(kind, "ailerons")) or {}
    if not c.get("on"):
        return None
    L, g = surf.L, c["gap"]
    lab = {"htail": "Elevador", "vtail": "Timón de dirección"}.get(kind, "Alerón")
    if kind == "htail" and surf.roll:
        lab = "Timón en V"
    a, b = (c["start"] * L, c["end"] * L) if kind in WING_KINDS else (0.0, min(L, getattr(F, "ty", 0.0) or L) if kind == "htail" else L)      # (dos cuerpos: el elevador, sólo entre ellos)
    r = ctrl_range(surf, d, F, surfs, c["hinge"], g, a, b, warns, lab, say=kind in WING_KINDS)
    if r is None or r[1] - r[0] < 30:
        warns.append(f"{lab}: queda demasiado corto (< 30 mm) y no se genera." if kind in WING_KINDS else f"El {lab.lower()} queda demasiado corto: no se genera.")
        return None
    lo = r[0] + (1.2 * g if kind not in WING_KINDS and r[0] < 1 else 0.0)
    return {"sa": lo, "sb": L if r[1] >= L - 0.5 else r[1], "hinge": c["hinge"], "gap": g, "label": lab,
            "group": {"htail": "elevator", "vtail": "rudder"}.get(kind, "aileron")}


def tail_link(d, surfs, F):
    """Cómo se une la deriva (o las derivas) a la superficie horizontal que cruza: cola en T, cruz, derivas sobre el estabilizador o el ala, en H.
    None si no cruza ninguna. Todo del lado derecho. {'host', 'mode': top|saddle|through|tip|inside, 's' (estación de la deriva), 'sh' (del
    anfitrión), 'pins': [(P0, P1, r)] en el MUNDO, 'half': medio largo del anfitrión que ocupa la deriva}."""
    v = surfs.get("vtail")
    if v is None:
        return None
    typ = (d.get("tail") or {}).get("type", "conventional")
    pr = d["print"]
    Lt, r = pr["tenon_len"], (pr["pin_d"] + pr["clear"]) / 2
    kap = math.radians(-v.roll)
    best = None
    for k in ("htail", "wing", "wing2", "wing3"):
        h = surfs.get(k)
        if h is None or h.roll:
            continue
        Yt = h.wpoint(1.0, 0.4)[1]
        thv = v.thick_at(min(max(v.drop / v.L, 0.0), 1.0), 0.3)
        if v.y0 > Yt + thv / 2 + 1:
            continue
        sh = min(max(h.station_at(v.y0), 0.0), h.L)
        s = 0.5 * v.L
        for _ in range(6):                                  # estación de la deriva a la altura de la línea media del anfitrión
            xm = v.xle(s / v.L) + 0.45 * v.chord(s / v.L)
            f = min(max((xm - h.wpoint(sh / h.L, 0.0)[0]) / h.chord(sh / h.L), 0.02), 0.98)
            Pm = h.wpoint(sh / h.L, f)
            s = (Pm[2] - (v.z0 + v.drop)) / max(math.cos(kap), 0.3) + v.drop
            s = min(max(s, -200.0), v.L + 200.0)
        th = h.thick_at(sh / h.L, f)
        if not -th / 2 - 0.5 < s < v.L + th / 2 + 0.5:
            continue
        sc = min(max(s, 0.0), v.L) / v.L
        a0, a1 = v.xle(sc), v.xle(sc) + v.chord(sc)
        b0, b1 = h.wpoint(sh / h.L, 0.0)[0], h.wpoint(sh / h.L, 1.0)[0]
        lo, hi = max(a0, b0), min(a1, b1)
        if hi - lo < 12:
            continue
        best = (k, h, sh, s, th, lo, hi, thv)
        break
    if best is None:
        return None
    k, h, sh, s, th, lo, hi, thv = best
    if k == "htail" and v.y0 > 0 and v.y0 >= h.wpoint(1.0, 0.4)[1] - thv / 2 - 1:
        mode = "tip"
    elif s >= v.L - th / 2 - 6:
        mode = "top"
    elif s <= th / 2 + 6:
        mode = "saddle"
    else:
        mode = "through"
    if typ == "conventional" and v.y0 == 0:
        mode = "inside"                                     # como siempre: la deriva se apoya en el estabilizador, dentro del fuselaje
    elif mode in ("saddle", "through") and F is not None:
        P = [v.to_world([[0.5 * (lo + hi), 0.0, v.z0 + min(s + th / 2 + 3, v.L)]])[0]]
        if in_fus(F, P).any():
            mode = "inside"
    out = {"host": k, "mode": mode, "s": float(s), "sh": float(sh), "th": float(th), "pins": [], "x": (float(lo), float(hi))}
    if mode == "inside" or pr["joint"] == "none":
        return out
    # --- pasadores: dos, separados, donde haya espesor en las dos piezas y sin tocar largueros ni bisagras
    xmax = hi
    hc = d[k].get("elevator") if k == "htail" else None
    if hc and hc.get("on"):
        xmax = min(xmax, h.wpoint(sh / h.L, hc["hinge"])[0] - max(hc["gap"], _mnd().front0(h, sh / h.L, hc["hinge"], hc)))
    elif k != "htail":
        for c in (d[k].get("controls") or ([d[k]["ailerons"]] if d[k]["ailerons"]["on"] else [])):
            if c.get("type") != "spoiler" and c["start"] * h.L - 3 < sh < c["end"] * h.L + 3:
                xmax = min(xmax, h.wpoint(sh / h.L, c["hinge"])[0] - max(c["gap"], _mnd().front0(h, sh / h.L, c["hinge"], c)))
    rc = d["vtail"]["rudder"]
    if rc["on"]:
        xmax = min(xmax, v.point(sc, rc["hinge"])[0] - max(rc["gap"], _mnd().front0(v, sc, rc["hinge"], rc)))
    spx = []
    for q in d[k].get("spars", []):
        spx.append((h.wpoint(sh / h.L if q.get("line") != "straight" else 0.0, q["pos"])[0], q["d"] / 2))
    vsp = [(v.point(sc, q["pos"])[0], q["d"] / 2) for q in d["vtail"].get("spars", [])]
    ok = []
    s2 = min(max(s, 1.0), v.L - 1.0)
    for X in np.linspace(lo + r + 2, xmax - r - 2, 60) if xmax - lo > 2 * r + 5 else []:
        fv = (X - v.xle(s2 / v.L)) / v.chord(s2 / v.L)
        fh = (X - b0) / (b1 - b0)
        if not (0.05 < fv < 0.92 and 0.05 < fh < 0.92):
            continue
        tv, thh = v.thick_at(s2 / v.L, fv), h.thick_at(sh / h.L, fh)
        if mode == "tip":
            if thh < 2 * r + 1.6 or tv < 3.5:
                continue
        elif tv < 2 * r + 1.4 or thh < 2.0:
            continue
        if any(abs(X - x) < q + r + 1.5 for x, q in spx + vsp):
            continue
        ok.append((float(X), float(tv), float(thh), float(fh)))
    if ok:
        sel = [ok[0]] if ok[-1][0] - ok[0][0] < 2 * r + 6 else [ok[0], ok[-1]]
        for X, tv, thh, fh in sel:
            if mode == "tip":
                A = h.wpoint((h.L - Lt - tv / 2) / h.L, fh)
                Pt = h.wpoint(1.0, fh)
                Q = Pt + (Pt - A) / np.linalg.norm(Pt - A) * (tv / 2 - 1.2)
                A[0] = Q[0] = X
                out["pins"].append((A, Q, r))
            else:
                lo_s, hi_s = {"top": (s - Lt - thh / 2, s + thh / 2 + 2), "saddle": (s - thh / 2 - 2, s + Lt + thh / 2),
                              "through": (s - Lt - thh / 2, s + Lt + thh / 2)}[mode]
                out["pins"].append((v.to_world([[X, 0.0, v.z0 + lo_s]])[0], v.to_world([[X, 0.0, v.z0 + hi_s]])[0], r))
    return out


SIDE_FEM = {"wing": True, "wing2": True, "wing3": True, "htail": False, "vtail": True}


def surf_names(d, kind):
    """(etiqueta, nombre del lado derecho, nombre del lado izquierdo o None) de una superficie, según su papel."""
    t = (d.get("tail") or {})
    typ = t.get("type", "conventional")
    on = [k for k in ("wing2", "wing3") if (d.get(k) or {}).get("on")]
    roles = {k: d[k]["role"] for k in on}
    if kind == "vtail":
        return ("Deriva", "Deriva derecha", "Deriva izquierda") if t.get("fins", 1) == 2 else ("Deriva", "Deriva", None)
    if kind == "htail":
        if typ in ("v", "inv_v"):
            return "Cola en V", "Cola en V derecha", "Cola en V izquierda"
        return "Estabilizador", "Estabilizador derecho", "Estabilizador izquierdo"
    lab = "Ala"
    if kind == "wing":
        if "upper" in roles.values():
            lab = "Ala inferior"
        elif "lower" in roles.values():
            lab = "Ala superior"
        elif "tandem" in roles.values():
            lab = "Ala delantera"
    else:
        lab = {"upper": "Ala superior", "lower": "Ala inferior", "middle": "Ala media", "tandem": "Ala trasera", "canard": "Canard"}[roles.get(kind, "upper")]
    return (lab, f"{lab} derecho", f"{lab} izquierdo") if lab == "Canard" else (lab, f"{lab} derecha", f"{lab} izquierda")


def surf_cuts(d, kind, surf, link=None):
    """Cortes de una superficie: los del diseño + los obligatorios (quiebros de diedro y, si la cola la parte, el cruce con la deriva)."""
    cuts = [c for c in d["cuts"].get(kind, []) if 8 <= c <= surf.L - 8]
    must = [round(y, 3) for y in surf.breaks]
    if kind == "vtail" and link and link["mode"] == "through":
        must.append(round(link["s"], 3))
    for y in must:
        cuts = [c for c in cuts if abs(c - y) >= 16 or c in must]
        if y not in cuts:
            cuts.append(y)
    return sorted(cuts)


def _key_solids(key):
    """Trozos útiles de una llave central tras restarle lo que la cruza, de delante a detrás: los que siguen uniendo las dos mitades (cruzan Y = 0)
    y no son migajas."""
    if key is None:
        return []
    out = []
    for q in key.solids():
        b = q.bounding_box()
        if q.volume >= 300.0 and b.min.Y < -3.0 and b.max.Y > 3.0:
            out.append(q)
    return sorted(out, key=lambda q: q.center().X)


def _print_up(surf, cuts, opt, one, s):
    """Hacia dónde sube al imprimirla la pieza que lleva la estación s: 1 = hacia la punta, -1 = hacia la raíz (de pie sobre la punta), 0 = las dos mitades van en una pieza o no va de pie."""
    if one:
        return 0
    st = sorted(cuts)
    j, n = sum(1 for q in st if q <= s), len(st) + 1
    b = [-1] + ([1] if j == n - 1 else [])
    b = opt["bases"](j, n, 1, b) if "bases" in opt else b
    if surf.miter_len() and j == 0:
        b = b[1:] + [-1]
    return -b[0] if b else 0


def _build_surface_v3(kind, d, afs, F, surfs, warns):
    """Piezas de una superficie de un avión v3 (cualquier planta, papel o tipo de cola), ya en su sitio del mundo."""
    sp, surf, pr = d[kind], surfs[kind], d["print"]
    lab, nr, nl = surf_names(d, kind)
    wall, clear = sp["structure"]["wall"], pr["clear"]
    clist = kind in WING_KINDS and isinstance(sp.get("controls"), list)
    link = tail_link(d, surfs, F)
    ctrl = None if clist else _ctrl_v3(kind, d, surf, F, surfs, warns)
    avoid, key_tools, opt = [], [], {"label": lab, "name_r": nr, "name_l": nl, "breaks": surf.breaks}
    if kind in ("wing2", "wing3"):
        opt["sfx"] = kind[-1]
    if kind == "vtail" and surf.twin:
        opt["ctrl_side"] = " derecho"
    if kind == "htail" and surf.roll:
        opt["ctrl_side"] = " derecho"
    cuts = surf_cuts(d, kind, surf, link)

    def flat_cyl(P0, P1, r):
        return _cyl(*surf.to_flat([P0, P1]), r)

    if kind == "vtail" and link:
        h, m, s = surfs[link["host"]], link["mode"], link["s"]
        half = surf.thick_at(min(max(s, 0), surf.L) / surf.L, 0.3) / 2 + abs(math.tan(math.radians(surf.roll))) * link["th"] + 8
        if m != "tip":                                      # la deriva lleva la forma del estabilizador (o del ala) restada
            def seat(off):
                if link["sh"] < half:
                    return surf.shape_flat(h.seats(min(h.L, link["sh"] + half), off)[0])
                return surf.shape_flat(h.wsolid(max(link["sh"] - half, 0.0), min(link["sh"] + half, h.L), off))
            st_ = seat(clear)
            Pm = surf.to_flat([h.wpoint(link["sh"] / h.L, f) for f in (0.2, 0.4, 0.6)])
            st_.m3d_probe = [p for p in Pm if 1 < p[2] - surf.z0 < surf.L - 1]
            avoid.append((st_, seat(clear + wall)))
            if m in ("saddle", "inside") and s > 0.2:       # nada por debajo de la superficie donde se apoya
                X0, X1 = min(surf.xle(0), surf.xle(1)) - 50, surf.xle(0) + surf.cmax + abs(surf.sw) + 50
                if m == "saddle":
                    avoid.append((_box((X0, -200, surf.z0 - 50), (X1, 200, surf.z0 + s)), _box((X0, -200, surf.z0 - 50), (X1, 200, surf.z0 + s + wall))))
            opt["root_solid"] = 0.0
        pins = [flat_cyl(*p) for p in link["pins"]]
        if m == "through":
            sc = min(cuts, key=lambda c: abs(c - s))
            opt["fixed"] = {sc: ("pins", pins) if pins else ("none", None)}
        else:
            for p, q in zip(pins, link["pins"]):
                avoid.append((p, _boss(surf, *surf.to_flat([q[0], q[1]]), q[2] + 1.2)))
            opt["link_pins"] = [[[float(x) for x in p[0]], [float(x) for x in p[1]]] for p in link["pins"]]
        if m in ("top", "saddle", "through", "tip") and not pins and pr["joint"] != "none":
            warns.append(f"{lab}: no caben pasadores en la unión con «{surf_names(d, link['host'])[0].lower()}»: pégala con epoxi y un hilo de fibra.")
        if m == "saddle":
            opt["bases"] = lambda j, n, sd, b: ([sd] if n == 1 else []) if j == 0 else b
        elif m == "through":
            jc = cuts.index(sc) + 1
            opt["bases"] = lambda j, n, sd, b: b if j != jc else ([sd] if j == n - 1 else [])
        opt["root_note"] = {"top": "Arriba lleva la forma del estabilizador: se apoya en ella y se fija con dos pasadores.",
                            "saddle": f"Su base copia la forma de «{surf_names(d, link['host'])[0].lower()}»: se pega encima y se fija con pasadores.",
                            "through": "Se parte en dos a la altura del estabilizador, que queda atrapado entre las dos mitades con pasadores.",
                            "tip": "Va en la punta del estabilizador, con dos pasadores.", "inside": None}[m]
    elif link and link["host"] == kind:
        v, m = surfs["vtail"], link["mode"]
        if m == "tip":                                      # el estabilizador acaba contra la cara interior de la deriva
            a, b = max(link["s"] - 30, 0.0), min(link["s"] + 30, v.L)

            def fin(off):
                return surf.shape_flat(v.shape_world(v.solid(a, b, off)))
            st_ = fin(clear)
            avoid.append((st_, fin(clear + wall)))
            opt["bases"] = lambda j, n, sd, bs: bs[:1]
        for p in (link["pins"] if m != "inside" else []):
            pc = flat_cyl(*p)
            avoid.append((pc, _boss(surf, *surf.to_flat([p[0], p[1]]), p[2] + 1.2)))
            if link["sh"] < pr["tenon_len"] + 5:
                key_tools.append(_cyl(p[0], p[1], p[2]))
    fn = _hook("wing_tools")
    for it in (fn(d, kind, surf) or []) if fn else []:      # góndolas, montantes, largueros de cola, cables (aircraft_body)
        tl, gr = it if isinstance(it, (tuple, list)) else (it, None)
        if tl is None:
            continue
        ft = surf.shape_flat(tl)
        if getattr(tl, "m3d_pass", False):
            surf.passes.append(tl.axis_m3d)
        if surf.M is None and getattr(tl, "m3d_role", None):
            ft.m3d_role = tl.m3d_role
        avoid.append((ft, surf.shape_flat(gr) if gr is not None else ft))
        if tl.bounding_box().min.Y < pr["tenon_len"] + 3:
            key_tools.append(tl)
    if key_tools:
        opt["key_tools"] = key_tools
    if sp.get("spars"):                                     # largueros reales (tramos), para los huecos de servo y el cable
        w0 = []
        surf.spar_runs = [(q, a, b, A_, B_) for q in sp.get("spars", []) for a, b, A_, B_ in _spar_runs(surf, q, clear, w0, lab)]
    one = kind == "htail" and sp.get("one_piece")
    surf.print_up = lambda s: _print_up(surf, cuts, opt, one, s)      # (los huecos de servo se cierran a 45° hacia donde sube la pieza)
    ctrl, avoid, post = _ctx().setup(kind, d, surf, F, ctrl, avoid, cuts, warns, surfs)
    if one:                                                 # las dos mitades en una pieza: sin junta ni llave en el centro
        opt["one"], pr = True, dict(pr, joint="none")
    pieces, key, spars, rj, cj = _surface_pieces(kind, sp, surf, cuts, pr, ctrl, avoid, warns, post, opt)
    ksol = _key_solids(key)
    if opt.get("no_key"):
        for p in pieces:
            if p.get("seg") == 0 and not p.get("ctrl_piece"):
                p["notes"] = list(p.get("notes") or []) + ["No lleva llave central (por el medio pasa un tubo): encaja en su asiento del fuselaje o del soporte "
                                                           "de cola y se pega ahí con epoxi."]
    out = []
    extra_surface = kind in ("wing2", "wing3")
    keys = []
    if ksol:
        parts = []
        for ks in ksol:                                     # normalmente una; un tubo de cola que la cruza la deja en dos (delante y detrás)
            b_ = ks.bounding_box()
            lk = b_.max.X - b_.min.X
            M = bed_max(pr["bed"], min(b_.max.Y - b_.min.Y, b_.max.Z - b_.min.Z), pr.get("fit_diagonal", True)) - 3.0
            nk = math.ceil(lk / M)
            f2 = min(max(0.4, 1.0 - M / lk), M / lk)        # en dos: el corte lejos del centro (donde se corta el ala), pero que quepan los dos trozos
            parts += _split_x(ks, [] if nk < 2 else [b_.min.X + lk * (f2 if nk == 2 else i / nk) for i in range(1, nk)])
        for i, (q, _) in enumerate(parts):                  # llave más larga que la cama: en dos (o más), con el corte fuera del corte del ala
            last = i == len(parts) - 1
            keys.append(_piece(f"{kind}_key" if last else f"{kind}_front_key" if i == 0 else f"{kind}_mid{i}_key", f"Llave central ({lab[:1].lower() + lab[1:]})" +
                               ("" if len(parts) == 1 else " detrás" if last else " delante" if i == 0 else f" centro {i}"),
                               kind, q, [(0, -1, 0)], (0 if len(parts) == 1 else 20 * (i - 0.5), 0, -25), solid_mode=True, fallback=True))
    for p in pieces + keys:
        if surf.M is not None and not p["id"].endswith("_key"):
            p["shape_flat"] = p["shape"]
            p["shape"] = surf.shape_world(p["shape"])
            R = surf.M[:3, :3]
            p["bases"] = [tuple(float(x) for x in R @ np.asarray(b)) for b in p["bases"]]
            if surf.miter_len() and p.get("seg") == 0 and not p.get("ctrl_piece"):
                p["bases"] = [b for b in p["bases"][1:]] + [(0.0, -1.0, 0.0)]      # raíz en V: mejor de pie sobre la punta; si no, sobre el inglete
            p["explode"] = [float(x) for x in R @ np.asarray(p["explode"], float)]
            if surf.vert and surf.twin:
                p["explode"][1] += 25.0
        if extra_surface:
            p["surface"] = kind
            if p.get("ctrl_piece"):
                p["name"] += f" ({lab.lower()})"
        out.append(p)
    if one:
        q = next((p for p in out if p["id"] == f"{kind}_R1"), None)
        if q is not None:
            flat = not (link and link["host"] == kind and link["mode"] == "tip")      # con derivas en las puntas, la punta lleva su forma: no sirve de base
            q = dict(q, id=f"{kind}_1", name=lab, shape=_single(q["shape"].fuse(q["shape"].mirror(Plane.XZ), glue=True)), bases=[(0.0, 1.0, 0.0)] if flat else [], fallback=True, both=True,
                     explode=[q["explode"][0], 0.0, q["explode"][2]], notes=["En una sola pieza: no lleva junta ni llave en el centro."] + ([] if flat else ["Se imprime tumbada: ponle soportes por debajo."]))
            out = [q if p["id"] == f"{kind}_R1" else p for p in out]
    if surf.sides == 2:
        lefts = []
        for p in out:
            if p["id"].endswith("_key") or p.get("both"):
                continue
            a, b = (nr, nl) if p["group"] == kind else ("derecho", "izquierdo")
            pid = p["id"].replace("R_", "L_") if surf.vert else p["id"].replace("_R", "_L")
            lefts.append(_mirror_piece(p, pid, p["name"].replace(a, b)))
        keys = [p for p in out if p["id"].endswith("_key")]
        out = [p for p in out if not p["id"].endswith("_key")] + lefts + keys
    info = {"spars": spars, "root_joint": rj, "cut_joints": cj, "ctrl": bool(ctrl), "label": lab, "cuts": [round(c, 1) for c in cuts]}
    if surf.breaks:
        info["breaks"] = [round(b, 1) for b in surf.breaks]
    _hinge_info(info, surf, ctrl)
    if kind == "vtail" and link:
        info["link"] = {q: link[q] for q in ("host", "mode")} | {"pins": len(link["pins"])}
    if clist or post or isinstance(ctrl, list) or any(c.get("servo_meta") for c in (ctrl if isinstance(ctrl, list) else [ctrl] if ctrl else [])):
        info["controls"] = _ctx().info_summary(ctrl)
    return out, info, surf


def _hinge_info(info, surf, ctrl):
    h = _mnd().info(surf, ctrl if isinstance(ctrl, list) else [ctrl] if ctrl else [])
    if h:
        info["hinges"] = h
    if any(c.get("kind") != "spoiler" and c["sb"] < surf.L - 2 for c in (ctrl if isinstance(ctrl, list) else [ctrl] if ctrl else [])):
        info["ledge"] = True                                # detrás, donde acaba el mando, queda un saliente al imprimir de pie


def _build_surface(kind, d, afs, F, other, warns):
    sp = d[kind]
    surf = Surf(kind, sp, afs[sp["airfoil"]], afs[sp.get("tip_airfoil") or sp["airfoil"]])
    fwing = kind == "wing" and d.get("type") == "flying_wing"
    clist = kind == "wing" and isinstance(d["wing"].get("controls"), list)   # mandos como lista (anexo 3): alerones/elevones se ignoran
    ctrl = None if (fwing or clist) else _ctrl_params(kind, d, surf, F, other, warns)
    avoid = []
    if kind == "vtail" and other is not None:              # la deriva (y su timón) se apoyan sobre el estabilizador si se cruzan
        hz0, hz1 = _zrange(other)
        if hz1 > surf.z0 - 1 and hz0 < surf.z0 + surf.L:
            xs, zu, zl = surf.af(0.0)
            ext = min(other.L, float((zu - zl).max()) * surf.cr / 2 + 6)
            avoid = [(other.seat(ext, d["print"]["clear"]), other.seat(ext, d["print"]["clear"] + d[kind]["structure"]["wall"]))]
    cuts = d["cuts"][kind]
    if fwing:              # ala volante: quiebro, elevones, hueco de la hélice, bahía de la cápsula, unión central… (aircraft_fw)
        from mech3d import aircraft_fw
        surf, ctrl, avoid, cuts = aircraft_fw.wing_setup(d, afs, warns)
    # lista de mandos, spoilers, huecos de servo y canal del cable (anexo 3); un diseño viejo sin servos queda igual
    ctrl, avoid, post = _ctx().setup(kind, d, surf, F, ctrl, avoid, cuts, warns)
    pieces, key, spars, rj, cj = _surface_pieces(kind, sp, surf, cuts, d["print"], ctrl, avoid, warns, post)
    out = []
    if kind == "vtail":
        out = pieces
    else:
        left = {"wing": ("Ala derecha", "Ala izquierda"), "htail": ("Estabilizador derecho", "Estabilizador izquierdo")}[kind]
        cl = {"aileron": ("Alerón derecho", "Alerón izquierdo"), "elevator": ("Elevador derecho", "Elevador izquierdo"),
              "elevon": ("Elevón derecho", "Elevón izquierdo"), "flap": ("Flap derecho", "Flap izquierdo"),
              "flaperon": ("Flaperón derecho", "Flaperón izquierdo"), "spoiler": ("Spoiler derecho", "Spoiler izquierdo")}
        for p in pieces:
            out.append(p)
        for p in pieces:
            a, b = left if p["group"] == kind else cl[p["group"]]
            out.append(_mirror_piece(p, p["id"].replace("_R", "_L"), p["name"].replace(a, b)))
        if key is not None:
            nm = "Llave central del ala" if kind == "wing" else "Llave central del estabilizador"
            out.append(_piece(f"{kind}_key", nm, kind, key, [(0, -1, 0)], (0, 0, -25), solid_mode=True, fallback=True))
    info = {"spars": spars, "root_joint": rj, "cut_joints": cj, "ctrl": bool(ctrl)}
    _hinge_info(info, surf, ctrl)
    if clist or post or kind == "wing" and isinstance(ctrl, list) or any(c.get("servo_meta") for c in (ctrl if isinstance(ctrl, list) else [ctrl] if ctrl else [])):
        info["controls"] = _ctx().info_summary(ctrl)
    return out, info, surf


def _fuselage_pieces(d, F, seats, warns):
    f, pr = d["fuselage"], d["print"]
    joint, clear, Lt, pin_d = pr["joint"], pr["clear"], pr["tenon_len"], pr["pin_d"]
    wall, Ln, H = f["wall"], F.Ln, F.H
    st = [0.0] + list(d["cuts"]["fuselage"]) + [Ln]
    n = len(st) - 1
    fw_on = f["firewall"]["on"]
    v0, v1 = (max(3.0, wall) if fw_on else wall), Ln - wall
    # junta de cada corte: manguito (espiga en hueco), pasadores en un anillo engrosado, o anillo para pegar
    J, bands = {}, []
    for i in range(1, n):
        Xc = st[i]
        a, b = min(F.ab(Xc - Lt)[0], F.ab(Xc + Lt)[0]), min(F.ab(Xc - Lt)[1], F.ab(Xc + Lt)[1])
        jt = joint
        if jt == "tenon" and min(a, b) - (wall + clear + 2.0) < 4.0:
            warns.append(f"Fuselaje: en el corte a {Xc:.0f} mm no cabe el manguito: se usan pasadores.")
            jt = "pins"
        if jt == "pins" and min(a, b) - (wall + pin_d + 2.4) < 4.0:
            warns.append(f"Fuselaje: en el corte a {Xc:.0f} mm no caben pasadores: esa junta solo se pega.")
            jt = "none"
        J[i] = jt
        if jt == "pins":
            bands.append((Xc, pin_d + 2.4, Lt + 3.0))
        elif jt == "none":
            bands.append((Xc, 3.0, 5.0))

    def off_fn(X):
        o = 0.0
        for Xc, tr, lc in bands:
            dx = abs(X - Xc)
            o = max(o, tr if dx <= lc else max(0.0, tr - (dx - lc)))
        return wall + o
    extra = [x for Xc, tr, lc in bands for x in (Xc - lc - tr, Xc - lc, Xc + lc, Xc + lc + tr)]
    # tapa de batería
    ht = f["hatch"]
    hatch = None
    if ht["on"]:
        hx0, hx1 = max(ht["x0"], v0 + 2), min(ht["x0"] + ht["len"], v1 - 2)
        if hx1 - hx0 >= 15:
            bmin = min(F.ab(X)[1] for X in np.linspace(hx0, hx1, 13))
            zcut = H / 2 - 0.6 * bmin
            hatch = {"x0": hx0, "x1": hx1, "z": zcut, "open": _box((hx0, -BIG, zcut), (hx1, BIG, H / 2 + 60)),
                     "lid": _box((hx0 + clear, -BIG, zcut + clear), (hx1 - clear, BIG, H / 2 + 60))}
            lips, segs = [], [(hx0 + 5, hx1 - 5)]
            for Xc in st[1:-1]:
                nxt = []
                for p, q in segs:
                    lo, hi = Xc - Lt - 4, Xc + Lt + 4
                    nxt += [(p, min(q, lo)), (max(p, hi), q)] if lo < q and hi > p else [(p, q)]
                segs = nxt
            ztop_ok = zcut + 4 < H / 2 - wall - 2.5
            for p, q in segs:
                if q - p < 8 or not ztop_ok:
                    continue
                right = _loft([F.side_band(X, wall - 0.4, wall + clear + 1.6, zcut - 6, zcut - clear, zcut + 4, wall + clear) for X in F.stations(p, q)])
                lips.append((p, q, _single(right.fuse(right.mirror(Plane.XZ)))))
            hatch["lips"] = lips
    # cortafuegos (bancada del motor)
    fw_holes = []
    if fw_on:
        a0, b0 = F.ab(0.0)
        zt = F.zc(0.0)
        A, B = (float(v) for v in f["firewall"]["pattern"].split("x"))
        pts = [(0, A / 2, zt), (0, -A / 2, zt), (0, 0, zt + B / 2), (0, 0, zt - B / 2)]
        if max(A, B) / 2 + 1.6 + 1.5 > min(a0, b0) - wall:
            warns.append(f"Cortafuegos: la bancada {f['firewall']['pattern']} no cabe en el morro ({2 * a0:.0f}×{2 * b0:.0f} mm).")
        for (x, y, z) in pts:
            fw_holes.append(_cyl((-1, y, z), (v0 + 1, y, z), 1.6))
        if f["firewall"]["shaft"] > 0:
            fw_holes.append(_cyl((-1, 0, zt), (v0 + 1, 0, zt), f["firewall"]["shaft"] / 2))

    def sleeve(Xc):
        o1, o2, o3 = wall - 0.4, wall + clear, wall + clear + 2.0
        ring = _loft([F.sec(Xc - Lt, o1), F.sec(Xc - 0.6, o1), F.sec(Xc, o2), F.sec(Xc + Lt - 1, o2), F.sec(Xc + Lt, o2 + 0.8)])
        return _single(ring.cut(_loft([F.sec(Xc - Lt - 1, o3), F.sec(Xc + Lt + 1, o3)])))

    def fus_pins(Xc, tr):
        out = []
        for ang in (45, 135, 225, 315, 0, 180, 90, 270):
            phi = math.radians(ang)
            a, b = F.ring_point(Xc - Lt, wall + tr / 2, phi), F.ring_point(Xc + Lt, wall + tr / 2, phi)
            cyl = _cyl(a, b, (pin_d + clear) / 2)
            m = F.ring_point(Xc, wall + tr / 2, phi)
            if hatch is not None and hatch["x0"] - 3 < Xc < hatch["x1"] + 3 and m[2] > hatch["z"] - pin_d:
                continue
            if any(_bb_overlap(cyl, s, 1.0) for s in seats):
                continue
            out.append(cyl)
            if len(out) == 4:
                break
        return out

    pins = {i: fus_pins(st[i], next(tr for Xc, tr, lc in bands if Xc == st[i])) for i in J if J[i] == "pins"}
    for i in list(pins):
        if len(pins[i]) < 2:
            warns.append(f"Fuselaje: en el corte a {st[i]:.0f} mm solo caben {len(pins[i])} pasadores.")
    pieces = []
    names = _seg_names("Fuselaje", n)
    if n > 1:
        names[0], names[-1] = "Fuselaje 1 (morro)", f"Fuselaje {n} (cola)"
    fx = {"type": "fus", "F": F, "J": J, "bands": bands, "pins": pins, "st": st, "n": n, "wall": wall, "v0": v0, "fw_holes": fw_holes,
          "fw_on": fw_on, "Lt": Lt, "clear": clear, "hatch": hatch}      # para aircraft_build (features / info de cada pieza)
    for i in range(n):
        if not _want(i):                        # construcción repartida en procesos: esta pieza la hace otro trabajo
            continue
        X0, X1 = st[i], st[i + 1]
        shape = _single(F.loft(X0, X1).cut(F.loft(v0 if i == 0 else X0 - 0.5, v1 if i == n - 1 else X1 + 0.5, off_fn, extra)))
        slv = sleeve(X1) if i < n - 1 and J[i + 1] == "tenon" else None
        if slv is not None:
            shape = _single(shape.fuse(slv))
        if hatch is not None and hatch["x0"] < X1 + Lt + 1 and hatch["x1"] > X0:
            shape = _cut(shape, [hatch["open"]])
            lp = [l for p, q, l in hatch["lips"] if X0 < p and q < X1]
            if lp:
                shape = _single(shape.fuse(*lp))
        tools = (fw_holes if i == 0 else []) + [q for k in (i, i + 1) for q in pins.get(k, [])]

        def done(seats_, shape=shape, tools=tools):
            q = _cut(shape, list(seats_) + tools)
            return _drop_crumbs(_recut(q, seats_) if pr.get("fit") == 2 else q)[0]
        shape, nt, vt = ties(done, seats, F, wall, shape)
        pieces.append(tie_note(_piece(f"fus_{i + 1}", names[i], "fuselage", shape, [(-1, 0, 0)], (40 * i, 0, 0), solid_mode=False, seg=i,
                                      fx=fx, span=(X0, X1), sleeve=slv), nt, vt))
    if hatch is not None and _want(n):
        bands = [q for q in bands if J[st.index(q[0])] != "pins"]      # la tapa no lleva pasadores: sin su engrosado, que pisaba los labios del cuerpo
        lid = _single(F.loft(hatch["x0"], hatch["x1"]).cut(F.loft(hatch["x0"] - 0.5, hatch["x1"] + 0.5, off_fn, extra)))
        lid = _single(lid & hatch["lid"])
        lid = _cut(lid, list(seats))
        if pr.get("fit") == 2:
            lid = _recut(lid, seats)
        k = max(i for i in range(n) if st[i] <= hatch["x0"])
        pieces.append(_piece("hatch", "Tapa de batería", "hatch", lid, [(0, 0, 1)], (40 * k, 0, 45), solid_mode=False, fallback=True,
                             fx=fx, span=(hatch["x0"], hatch["x1"])))
    return pieces, {"joints": [J[i] for i in range(1, n)], "hatch_z": hatch["z"] if hatch else None}


# ----------------------------------------------------------------------------------------------------------- montaje + caché
_comp_cache: "OrderedDict[str, dict]" = OrderedDict()
_res_cache: "OrderedDict[str, dict]" = OrderedDict()
_cache_lock = threading.Lock()
BUILD_LOCK = threading.Lock()        # una construcción pesada a la vez


def _ck(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


_JOBCTX = threading.local()          # construcción repartida en procesos (mech3d/aircraft_build.py)


def _want(slot):
    """¿Construir la pieza nº `slot` de esta parte? En un trabajo repartido en K trozos, sólo las de slot % K == k."""
    j = getattr(_JOBCTX, "job", None)
    return j is None or j.get("K", 1) <= 1 or slot % j["K"] == j["k"]


def _memo(cache, key, fn, size):
    job = getattr(_JOBCTX, "job", None)
    if job is not None:                  # aircraft_build: «plan» = no construir nada; si no, sólo la parte pedida y sin caché
        if job.get("plan") or job.get("key") != key:
            return {"pieces": [], "warns": [], "info": {}, "_key": key, "_skip": True}
        v = dict(fn())
        v["_key"] = key
        return v
    with _cache_lock:
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
    v = fn()
    with _cache_lock:
        cache[key] = v
        while len(cache) > size:
            cache.popitem(last=False)
    return v


def _airfoils(d):
    ids = {d["wing"]["airfoil"], d["wing"]["tip_airfoil"] or d["wing"]["airfoil"]}
    for k in ("wing2", "wing3"):
        w = d.get(k) or {}
        if w.get("on"):
            ids |= {w["airfoil"], w["tip_airfoil"] or w["airfoil"]}
    if d["htail"]["on"]:
        ids.add(d["htail"]["airfoil"])
    if d["vtail"]["on"]:
        ids.add(d["vtail"]["airfoil"])
    out = {}
    for a in ids:
        out[a] = get_airfoil(a)
    return out


def _split_loose(pieces):
    """Trozos de fuselaje que un ala de cuerda larga (delta) atraviesa de lado a lado: quedan en dos mitades sueltas, arriba y abajo del ala.
    Cada mitad pasa a ser su propia pieza (fus_3a, fus_3b), con su nombre; se pegan al ala y a los trozos vecinos."""
    out = []
    fine = _hook("fine_mesh") or (lambda s: s)              # al separar los sólidos se pierde la malla fina que traía la pieza
    for p in pieces:
        sols = sorted(p["shape"].solids(), key=lambda q: -q.volume) if p["group"] == "fuselage" else []
        sols = [q for q in sols if q.volume > max(0.05 * sols[0].volume, 150.0)]
        if len(sols) < 2 or not p["id"][-1:].isdigit():
            out.append(dict(p, shape=fine(sols[0])) if len(sols) == 1 and len(p["shape"].solids()) > 1 else p)
            continue
        sols.sort(key=lambda q: -q.center().Z)
        bb = [q.bounding_box() for q in sols]
        two = len(sols) == 2 and sols[0].center().Z - sols[1].center().Z > 3
        zm = 0.5 * (bb[0].min.Z + bb[1].max.Z) if two else None
        for i, q in enumerate(sols[:6]):
            tag = ("arriba del ala" if i == 0 else "abajo del ala") if two else f"parte {i + 1}"
            other = [k for k in range(len(sols[:6])) if k != i]
            out.append(dict(p, id=p["id"] + "abcdef"[i], name=f"{p['name']}, {tag}", shape=fine(q), dropped=0,
                            explode=[p["explode"][0], p["explode"][1], p["explode"][2] + (18.0 if i == 0 else -18.0) * two],
                            zr=((zm, 9000.0) if i == 0 else (-9000.0, zm)) if two else None,
                            notes=list(p.get("notes") or []) + ["El ala pasa entera por aquí: este trozo de fuselaje va en dos mitades que se pegan al ala "
                                                                "y a los trozos vecinos."],
                            joints=list(p.get("joints") or []) + [{"with_id": p["id"] + "abcdef"[k], "kind": "a tope", "at": "sobre el ala", "len": None,
                                                                  "clear": None} for k in other]))
    return out


def _geo_key(d):
    """Todo lo que influye en la geometría (sin nombre, masas ni pintura): clave de caché de las partes de un avión v3."""
    return {k: v for k, v in d.items() if k not in ("name", "mass", "paint", "version", "cuts")}


def _components_v3(d):
    """Partes de un avión v3: cada superficie, el fuselaje y lo que aporte aircraft_body (góndolas, montantes, tren, cabina…)."""
    afs = _airfoils(d)
    F = make_fus(d)
    surfs = surfaces(d, afs)
    gk = _geo_key(d)
    comps = []

    def surface(kind):
        def run():
            w, t0 = [], time.time()
            pieces, info, _ = _build_surface_v3(kind, d, afs, F, surfs, w)
            info["time_s"] = round(time.time() - t0, 2)
            return {"pieces": pieces, "warns": w, "info": info}
        return run
    for k in surfs:
        comps.append((k, _memo(_comp_cache, _ck("v3", k, gk, d["cuts"].get(k)), surface(k), 24)))
    tw = _twin()
    ty = tw.y(d)
    if ty:                                                  # dos cuerpos: lo del cuerpo se hace una vez, en «el medio», y se pone en ±ty
        d = tw.half(d)
        F, surfs = make_fus(d), surfaces(d, afs)
    if F is not None:
        def run_f():
            w, t0 = [], time.time()
            clear = d["print"]["clear"]
            seats = []
            for k, s in surfs.items():
                ext = exit_station(s, F)
                if ext is not None:
                    for q in s.seats(min(s.L, ext + 6), clear):
                        seats.append(q)
            fn = _hook("seats")
            seats += [q for q in (fn(d, surfs) or []) if q is not None] if fn else []
            fp = _hook("fuselage_pieces")
            pieces, info = (fp or _fuselage_pieces)(d, F, seats, w)
            pieces = _split_loose(pieces)
            info["time_s"] = round(time.time() - t0, 2)
            return {"pieces": pieces, "warns": w, "info": info}
        comps.append(("fuselage", _memo(_comp_cache, _ck("v3", "fus", gk, d["cuts"]["fuselage"], [d["cuts"].get(k) for k in SURF_ORDER]), run_f, 24)))
    fn = _hook("components")
    if fn is not None:
        comps += list(fn(d, F, surfs) or [])
    if ty:
        comps = [(k, c if k in SURF_ORDER or not c["pieces"] else dict(c, pieces=tw.both(c["pieces"], ty), twin=ty)) for k, c in comps]
    return comps


def v3_warnings(d):
    """Avisos de montaje que no dependen de las piezas construidas: superficies que no tocan nada + los de aircraft_body.checks."""
    if not is_v3(d):
        return []
    out = []
    F, surfs = make_fus(d), surfaces(d)
    link = tail_link(d, surfs, F)
    f = d["fuselage"]
    struts = (d.get("struts") or {}).get("on")
    booms = (f.get("booms") or {}).get("on") or f.get("kind") in ("pod_boom", "twin_boom")
    if F is not None:
        for k, s in surfs.items():
            if exit_station(s, F) is not None:
                continue
            lab = surf_names(d, k)[0]
            if k in WING_KINDS:
                if not struts and not booms:
                    out.append(f"{lab}: no toca el cuerpo y no hay montantes que la sujeten. Activa los montantes o cambia su altura (Z).")
            elif not booms and not (link and (k == "vtail" or link["host"] == k)):
                out.append(f"{lab}: no toca el cuerpo ni otra superficie: ajusta su posición X / Z.")
    typ = d["tail"]["type"]
    v = surfs.get("vtail")
    if typ in ("t", "cruciform", "h") and v is not None and "htail" in surfs and (link is None or link["host"] != "htail"):
        out.append("El estabilizador no coincide con la deriva: muévelo en X hasta que quede encima de ella.")
    if v is not None and v.y0 > 0 and link is None and not booms and F is not None and exit_station(v, F) is None:
        out.append("Las derivas no se apoyan en nada: cambia su separación o su altura para que toquen el estabilizador, el ala o el cuerpo.")
    ws = [s for k, s in surfs.items() if k in WING_KINDS and s.role in ("main", "upper", "lower", "middle")]
    for i in range(len(ws)):
        for j in range(i + 1, len(ws)):
            gap = abs(ws[i].z0 - ws[j].z0)
            c = 0.5 * (ws[i].cr + ws[j].cr)
            if gap < 0.7 * c:
                na, nb = (surf_names(d, q.kind)[0].lower() for q in (ws[i], ws[j]))
                out.append(f"Las alas están muy juntas ({na} y {nb}, {gap:.0f} mm): sepáralas al menos 0,7 cuerdas ({0.7 * c:.0f} mm) para que no se estorben.")
    if typ == "none" and "htail" not in surfs:
        types = {c.get("type") for k in WING_KINDS for c in ((d.get(k) or {}).get("controls") or [])}
        if not types & {"elevon", "elevator"}:
            out.append("Sin cola horizontal hace falta otro mando de cabeceo: pon elevones en el ala o un elevador en el canard.")
    fn = _hook("checks")
    if fn is not None:
        out += [str(w) for w in (fn(d, F, surfs) or [])]
    return out


def _components(d):
    """Construye (o recupera de la caché) las piezas de cada parte. Devuelve (piezas, avisos, info)."""
    _JOBCTX.new = _twin().new(d)                            # lo del 25 dic 2026: con esto fine_mesh hace un intento más; los de antes, igual que siempre
    if d.get("radio"):                                      # servos y mandos: ranuras en estas piezas + cuernos, bandeja y guías
        from mech3d import radio_build
        return radio_build.components(d, _components)
    if d.get("type") == "flying_wing":                      # ala volante: ala + derivas + cápsula + bancada (mismo formato)
        from mech3d import aircraft_fw
        return aircraft_fw.components(d)
    if is_v3(d):
        return _components_v3(d)
    afs = _airfoils(d)
    geo = {k: d["print"][k] for k in ("joint", "clear", "tenon_len", "pin_d", "pin_count")}
    if d["print"].get("fit"):
        geo["fit"] = d["print"]["fit"]
    fon = d["fuselage"]["on"]
    F = Fus(d["fuselage"], d["wing"]) if fon else None
    fdims = [d["fuselage"], d["wing"]["x"], d["wing"]["root_chord"]] if fon else None
    hs = Surf("htail", d["htail"], afs[d["htail"]["airfoil"]], afs[d["htail"]["airfoil"]]) if d["htail"]["on"] else None
    vs = Surf("vtail", d["vtail"], afs[d["vtail"]["airfoil"]], afs[d["vtail"]["airfoil"]]) if d["vtail"]["on"] else None
    ws = Surf("wing", d["wing"], afs[d["wing"]["airfoil"]], afs[d["wing"]["tip_airfoil"] or d["wing"]["airfoil"]])
    comps = []

    def surface(kind, other):
        def run():
            w = []
            t0 = time.time()
            pieces, info, _ = _build_surface(kind, d, afs, F, other, w)
            info["time_s"] = round(time.time() - t0, 2)
            return {"pieces": pieces, "warns": w, "info": info}
        return run

    comps.append(("wing", _memo(_comp_cache, _ck("wing", d["wing"], geo, d["cuts"]["wing"], fdims), surface("wing", None), 24)))
    if hs is not None:
        comps.append(("htail", _memo(_comp_cache, _ck("htail", d["htail"], geo, d["cuts"]["htail"], fdims, d["vtail"]), surface("htail", vs), 24)))
    if vs is not None:
        comps.append(("vtail", _memo(_comp_cache, _ck("vtail", d["vtail"], geo, d["cuts"]["vtail"], fdims, d["htail"]), surface("vtail", hs), 24)))
    if fon:
        def run_f():
            w = []
            t0 = time.time()
            clear = d["print"]["clear"]
            ext = min(ws.L, F.W / 2 + 15)
            seats = [ws.seat(ext, clear)]
            zlo, zhi = _zrange(ws)
            a, b = F.ab(ws.x0 + ws.cr / 2)
            if zlo > F.H / 2 or zhi < F.H / 2 - 2 * b:
                w.append("El ala no toca el cuerpo: sube o baja el ala (altura Z) para que encaje en su asiento.")
            if hs is not None:
                seats.append(hs.seat(min(hs.L, F.W / 2 + 15), clear))
                zlo, zhi = _zrange(hs)
                a, b = F.ab(hs.x0 + hs.cr / 2)
                if hs.x0 > F.Ln or zlo > F.H / 2 or zhi < F.H / 2 - 2 * b:
                    w.append("La cola horizontal no toca el cuerpo: ajusta su posición X / Z.")
            if vs is not None:
                seats.append(vs.seat(min(vs.L, max(0.0, F.H / 2 - vs.z0) + 15), clear))
                if vs.z0 > F.H / 2 + 0.5 or vs.x0 > F.Ln:
                    w.append("La deriva no toca el cuerpo: bájala (Z) o muévela hacia delante para que encaje en su ranura.")
            pieces, info = _fuselage_pieces(d, F, seats, w)
            if d["print"].get("fit") == 2:                  # un trozo que el ala parte en dos (cortes a mano, cama pequeña): cada mitad es una pieza, como en v3
                pieces = _split_loose(pieces)
            info["time_s"] = round(time.time() - t0, 2)
            return {"pieces": pieces, "warns": w, "info": info}
        comps.append(("fuselage", _memo(_comp_cache, _ck("fus", d["fuselage"], geo, d["cuts"]["fuselage"], d["wing"], d["htail"], d["vtail"]), run_f, 24)))
    return comps


def _rot_to(n, target=(0.0, 0.0, -1.0)):
    """Matriz de giro que lleva el vector n a `target`."""
    a = np.asarray(n, float)
    a = a / np.linalg.norm(a)
    b = np.asarray(target, float)
    v = np.cross(a, b)
    s, c = np.linalg.norm(v), float(a @ b)
    if s < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s ** 2)


def _orient(verts, bases, bed, fallback=True):
    """Elige cómo apoyar la pieza en la cama: primero las caras de corte (bases); con fallback, también la más plana.
    Gira en planta para que quepa. Devuelve (R 3×3, [a, b, c] mm, cabe)."""
    V = verts if len(verts) <= 6000 else verts[np.linspace(0, len(verts) - 1, 6000).astype(int)]
    bx, by, bz = bed
    axes = [(0, 0, -1), (0, 0, 1), (0, -1, 0), (0, 1, 0), (-1, 0, 0), (1, 0, 0)]
    cands = [(b, True) for b in bases] + ([(a, False) for a in axes] if fallback or not bases else [])
    best, first = None, None
    flat = []
    for n, pref in cands:
        R = _rot_to(n)
        W = V @ R.T
        dz = float(W[:, 2].max() - W[:, 2].min())
        opts = []                          # (cabe en planta, área de la caja, relación de tamaño, ángulo, dims)
        for k in range(0, 180, 3):
            q = math.radians(k)
            c, s = math.cos(q), math.sin(q)
            x = W[:, 0] * c - W[:, 1] * s
            y = W[:, 0] * s + W[:, 1] * c
            dx, dy = float(x.max() - x.min()), float(y.max() - y.min())
            m = max(dx / bx, dy / by)
            opts.append((m <= 1 + 1e-6, dx * dy, m, q, (dx, dy)))
        fit = [o for o in opts if o[0]]
        o = min(fit, key=lambda o: (round(o[1], 1), o[3])) if fit else min(opts, key=lambda o: o[2])
        sc, ang, dims = o[2], o[3], o[4]
        c, s = math.cos(ang), math.sin(ang)
        Rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        item = (Rz @ R, [round(dims[0], 1), round(dims[1], 1), round(dz, 1)], sc <= 1 + 1e-6 and dz <= bz + 1e-6)
        if first is None:
            first = item
        if pref and item[2]:
            return item
        if not pref:
            flat.append((dz, item))
    for _, item in sorted(flat, key=lambda t: t[0]):
        if item[2]:
            return item
    return first


def _mass(p, dens):
    V = p["volume"]
    if p["solid_mode"]:                 # macizo: el laminador lo hace con 2 perímetros (0.8 mm) y ~15 % de relleno
        shell = min(V, p["area"] * 0.8)
        V = shell + 0.15 * max(0.0, V - shell)
    return dens * V / 1000.0


def _prepare(p):
    """Calcula (una vez) volumen, área, validez y malla de la pieza en posición de ensamble."""
    if "mesh" in p:
        return p
    sh = p["shape"]
    verts, tris = sh.tessellate(0.1, 0.3)
    V = np.array([(v.X, v.Y, v.Z) for v in verts], float) if verts else np.zeros((0, 3))
    p["verts"] = V
    p["mesh"] = {"v": [round(float(c), 3) for c in V.ravel()], "i": [int(i) for t in tris for i in t]}
    bb = sh.bounding_box()
    if len(V):
        p["bbox"] = [[round(float(x), 2) for x in V.min(0)], [round(float(x), 2) for x in V.max(0)]]
    else:
        p["bbox"] = [[bb.min.X, bb.min.Y, bb.min.Z], [bb.max.X, bb.max.Y, bb.max.Z]]
    p["volume"] = float(sh.volume)
    p["area"] = float(sh.area)
    p["valid"] = bool(sh.is_valid)
    p["nsolids"] = len(sh.solids())
    c = sh.center()                                          # centro de masas ensamblado (equilibrado del ala volante)
    p["centroid"] = [round(float(c.X), 2), round(float(c.Y), 2), round(float(c.Z), 2)]
    return p


def assemble(d):
    """Diseño normalizado → (piezas preparadas, avisos, info por parte, tiempo)."""
    t0 = time.time()
    with BUILD_LOCK:
        comps = _components(d)
        pieces, warns, info = [], [], {}
        for name, c in comps:
            info[name] = c["info"]
            for w in c["warns"]:
                if w not in warns:
                    warns.append(w)
            for p in c["pieces"]:
                pieces.append(_prepare(p))
    return pieces, warns, info, time.time() - t0


def _final_explode(p, d, nfus):
    e = list(p["explode"])
    g = p["group"]
    sf = p.get("surface")
    if _twin().y(d) and d["fuselage"]["on"]:                # (nfus viene contado con los dos cuerpos)
        nfus //= 2
    if is_v3(d) and (sf or g in SURF_ORDER or g in ("aileron", "flap", "flaperon", "spoiler", "elevon", "elevator", "rudder")):
        k = sf or (g if g in SURF_ORDER else {"elevator": "htail", "rudder": "vtail"}.get(g, "wing"))
        role = d[k].get("role") if k in ("wing2", "wing3") else None
        typ = d["tail"]["type"]
        back = 40 * max(nfus - 1, 0) + 40
        roles = {(d.get(q) or {}).get("role") for q in ("wing2", "wing3") if (d.get(q) or {}).get("on")}
        if k in ("htail", "vtail"):
            e[0] += back
            e[2] += (95 if typ == "t" else 25) if k == "htail" else 55 if typ != "t" else 30
        elif role == "canard":
            e[0] -= 40
            e[2] += 20
        elif role == "upper" or (k == "wing" and "lower" in roles):
            e[2] += 110
        elif role == "lower" or (k == "wing" and "upper" in roles):
            e[2] -= 70
        else:
            e[2] += 60 if role != "middle" else 30
        return [round(v, 1) for v in e]
    if g in ("wing", "aileron", "flap", "flaperon", "spoiler") or (g == "elevon" and d.get("type") != "flying_wing"):
        e[2] += 60                          # (los elevones del ala volante ya lo traen de aircraft_fw.components)
    elif g in ("htail", "elevator"):
        e[0] += 40 * max(nfus - 1, 0) + 40
        e[2] += 25
    elif g in ("vtail", "rudder"):
        e[0] += 40 * max(nfus - 1, 0) + 40
        e[2] += 55
    return [round(v, 1) for v in e]


def build_json(d):
    """Respuesta de /build. La arma mech3d/aircraft_build.py: piezas construidas en paralelo (procesos) con features, info,
    print_matrix y extras. OJO: los campos nuevos por pieza o de stats van allí (_record / build_json), no en build_json_serial."""
    from mech3d import aircraft_build
    return aircraft_build.build_json(d)


def build_post(d, pieces, res):
    """Gancho de aircraft_build.build_json (piezas ligeras con mass_g y centroid): datos que dependen de las piezas construidas."""
    if d.get("type") == "flying_wing":                      # largueros en V (formato del anexo) + ayuda de equilibrado
        from mech3d import aircraft_fw
        aircraft_fw.finish_stats(res["stats"], d, pieces, None)


def build_json_serial(d):
    """Respuesta de /build antigua, en serie en este proceso (sin features/info): se queda como referencia y para pruebas."""
    key = design_hash(d)
    with _cache_lock:
        if key in _res_cache:
            _res_cache.move_to_end(key)
            return _res_cache[key]
    pieces, warns, info, dt = assemble(d)
    dens = DENSITY[d["print"]["material"]]
    bed = d["print"]["bed"]
    nfus = sum(1 for p in pieces if p["group"] == "fuselage")
    out, total, too_big = [], 0.0, 0
    for p in pieces:
        R, size, fits = _orient(p["verts"], p["bases"], bed, p["fallback"])
        m = _mass(p, dens)
        total += m
        pw = []
        if not fits:
            too_big += 1
            pw.append(f"No cabe en la cama ({bed[0]:g}×{bed[1]:g}×{bed[2]:g} mm): impresa mide {size[0]:.0f}×{size[1]:.0f}×{size[2]:.0f} mm. Añade o mueve un corte.")
        if p["nsolids"] > 1:
            pw.append(f"La pieza salió en {p['nsolids']} trozos sueltos: revisa cortes y posiciones.")
        if not p["valid"]:
            pw.append("La geometría tiene algún defecto: revisa la pieza en el laminador.")
        out.append({"id": p["id"], "name": p["name"], "group": p["group"], "mesh": p["mesh"], "bbox": p["bbox"],
                    "volume": round(p["volume"], 1), "mass_g": round(m, 1), "print_size": size, "fits_bed": bool(fits),
                    "warn": pw, "explode": _final_explode(p, d, nfus), "centroid": p.get("centroid")})
    if too_big:
        warns.append(f"{too_big} pieza(s) no caben en tu impresora: usa «Cortar automático» o añade cortes.")
    if total > d["mass"]["target_g"]:
        warns.append(f"Las piezas impresas pesan unos {total:.0f} g, más que el peso objetivo del avión ({d['mass']['target_g']:.0f} g): "
                     "usa pared más fina, modo hueco o LW-PLA.")
    stats = flight_stats(d)
    stats.update(print_mass_g=round(total, 1), pieces=len(out), pieces_too_big=too_big,
                 spars={k: v["spars"] for k, v in info.items() if v.get("spars")})
    if d.get("type") == "flying_wing":                      # largueros en V + ayuda de equilibrado con las masas reales
        from mech3d import aircraft_fw
        aircraft_fw.finish_stats(stats, d, out, info)
    res = {"pieces": out, "warnings": warns, "stats": stats, "time_s": round(dt, 2)}
    txt = json.dumps(res, ensure_ascii=False, separators=(",", ":"))
    with _cache_lock:
        _res_cache[key] = txt
        while len(_res_cache) > 6:
            _res_cache.popitem(last=False)
    return txt


# ----------------------------------------------------------------------------------------------------------- exportar
def _fname(i, name):
    import unicodedata
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^\w\-]+", "_", s).strip("_") or "pieza"
    return f"{i:02d}_{s}"


def _oriented(p, bed):
    R, size, fits = _orient(p["verts"], p["bases"], bed, p["fallback"])
    rows =[[float(R[0, 0]), float(R[0, 1]), float(R[0, 2]), 0.0], [float(R[1, 0]), float(R[1, 1]), float(R[1, 2]), 0.0],
            [float(R[2, 0]), float(R[2, 1]), float(R[2, 2]), 0.0], [0.0, 0.0, 0.0, 1.0]]
    sh = p["shape"].transform_shape(Matrix(rows))
    W = p["verts"] @ R.T
    lo, hi = W.min(0), W.max(0)
    return Pos(-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]) * sh, size, fits


LAYOUT_NAMES = {"conventional": "clásico (ala + cola)", "biplane": "biplano", "triplane": "triplano", "canard": "canard (plano delantero)",
                "tandem": "alas en tándem", "tailless": "sin cola horizontal"}


def _steps_v3(d, groups, pieces, info):
    """Orden de montaje de un avión v3: fuselaje, alas (con sus quiebros), cola según su tipo, mandos y lo de aircraft_body."""
    pr, typ = d["print"], d["tail"]["type"]
    tenon = pr["joint"] == "tenon"
    ids = {p["id"] for p in pieces}
    if _twin().y(d) and "fuselage" in groups:
        fn = _hook("readme_steps")
        end = [f"Alerones: colócalos detrás del ala {_mnd().how(info, 'Alerón', d['wing']['ailerons']['gap'])}."] if "aileron" in groups and not isinstance(d["wing"].get("controls"), list) else []
        end += _ctx().readme_steps(d, groups) + [str(x) for x in (fn(d) if fn else []) or []]
        if "hatch" in groups:
            end.append("Tapas de batería: no se pegan; sujétalas con cinta o con imanes de 6×2 mm.")
        end.append("Pegamento: cianoacrilato (CA) con activador para las juntas pequeñas; epoxi de 5 minutos para la raíz del ala, la cola y la bancada.")
        return _twin().steps(d, groups, ids, info, end)
    steps = ["Prueba cada junta en seco antes de pegar; si aprieta, lija un poco la espiga. Lija ligeramente las caras de corte."]
    if "fuselage" in groups:
        steps.append("Fuselaje: pega los trozos del morro hacia la cola" + (" (el manguito de cada trozo entra en el siguiente)." if tenon else "."))
    ws = [k for k in WING_KINDS if k == "wing" or d[k]["on"]]
    for k in ws:
        lab = surf_names(d, k)[0]
        br = (info.get(k) or {}).get("breaks") or []
        t = f"{lab}: pega cada mitad de la raíz a la punta" + (" (la espiga entra en el hueco de la pieza siguiente)" if tenon else "")
        if br:
            t += (f". En el quiebro (a {', '.join(f'{b:.0f}' for b in br)} mm de la raíz) la junta ya trae el ángulo exacto: no hay que medirlo. "
                  "Antes de cerrar cada quiebro mete el larguero del tramo de dentro; el de fuera entra por la punta o por el propio quiebro")
        steps.append(t + ".")
        steps[-1] += _mnd().early(info, k)
        sp_ = [q for q in (info.get(k) or {}).get("spars", []) if q.get("kind") != "printed"]
        blind = bool(sp_) and any("from" in q or q.get("straight") for q in sp_)     # el agujero no sale por la punta: el larguero entra por la raíz
        put = ("mete antes los largueros por la raíz (el agujero no sale por la punta) con un poco de pegamento" if blind else
               "mete los largueros por las puntas con un poco de pegamento") if sp_ else ""
        if f"{k}_key" in ids or f"{k}_front_key" in ids:
            steps.append(f"{lab}: une las dos mitades por la raíz con su llave central{'; ' + put if put else ''}. Espera a que seque con el diedro correcto.")
        else:
            steps.append(f"{lab}: une las dos mitades por la raíz con epoxi{'; ' + put if put else ''}.")
    if "aileron" in groups and not any(isinstance(d[k].get("controls"), list) for k in ws):
        steps.append(f"Alerones: colócalos detrás del ala {_mnd().how(info, 'Alerón', d['wing']['ailerons']['gap'])}.")
    steps += _ctx().readme_steps(d, groups, info) + _mnd().readme_of(info, d)[1]
    inc = [(surf_names(d, k)[0], d[k]["incidence"]) for k in ws + (["htail"] if d["htail"]["on"] else []) if d[k].get("incidence")]
    if inc:
        steps.append("Incidencia: " + "; ".join(f"{n.lower()} {v:+g}°" for n, v in inc) + ". El asiento del fuselaje ya va girado: encájala hasta el fondo.")
    if "htail" in groups:
        if typ in ("v", "inv_v"):
            steps.append(("Cola en V: une las dos mitades con la llave central, que ya va doblada" if "htail_key" in ids else
                          "Cola en V: pega las dos mitades en su asiento, que ya va inclinado") + f" a {d['tail']['vangle']:g}° por lado, "
                         "comprobando que las dos puntas quedan a la misma altura.")
        elif typ == "t":
            steps.append("Cola en T: primero pega la deriva al fuselaje bien vertical. Después " + ("coge el estabilizador (una sola pieza)" if "htail_1" in ids else
                         "une las dos mitades del estabilizador") + ", apóyalo sobre la deriva "
                         "y mete los pasadores de arriba abajo con epoxi. Comprueba que queda paralelo al ala.")
        elif typ == "cruciform":
            steps.append("Cola en cruz: pega la mitad de abajo de la deriva al fuselaje, pon encima el estabilizador ya unido, mete los pasadores y cierra con la "
                         "mitad de arriba. Los pasadores atraviesan las tres piezas.")
        else:
            steps.append("Estabilizador: sale en una sola pieza; colócalo en su sitio y pégalo bien centrado y paralelo al ala." if "htail_1" in ids else
                         "Estabilizador: une sus dos mitades" + (" con la llave central" if "htail_key" in ids else "") +
                         ", colócalo en su ranura y pégalo bien centrado y paralelo al ala.")
        if "elevator" in groups and typ in ("v", "inv_v"):
            hw = _mnd().how(info, "Timón en V", 0, None)
            steps.append("Timones en V: " + (f"cuélgalos {hw}, con" if hw else "ponles bisagras y") + " un servo a cada uno; en la emisora activa la mezcla V-TAIL (los dos suben = morro arriba; uno sube y otro "
                         "baja = giro).")
        elif "elevator" in groups:
            steps.append(_mnd().elevator_step(info, d))
    if "vtail" in groups:
        lk = (info.get("vtail") or {}).get("link") or {}
        host = surf_names(d, lk["host"])[0].lower() if lk.get("host") else None
        if d["tail"]["fins"] == 2:
            where = {"tip": f"en las puntas del {host}, con sus pasadores", "saddle": f"encima de «{host}», con sus pasadores",
                     "through": f"atravesando «{host}»: pega la mitad de abajo, mete los pasadores y pon la de arriba"}.get(lk.get("mode"), "en sus ranuras")
            cant = d["tail"]["cant"]
            steps.append(f"Dos derivas: pégalas {where}. " + (f"Van inclinadas {cant:g}° hacia fuera (el asiento ya trae el ángulo)." if cant else
                                                             "Comprueba con una escuadra que quedan verticales y paralelas."))
            steps[-1] += _mnd().early(info, "vtail", True)
        elif typ not in ("t", "cruciform"):
            steps.append("Deriva: encájala en su ranura y pégala vertical (comprueba con una escuadra).")
            steps[-1] += _mnd().early(info, "vtail", True)
    if "rudder" in groups:
        steps.append(("Timones" if d["tail"]["fins"] == 2 else "Timón") + " de dirección: " + (("cuélgalos detrás de sus derivas " if d["tail"]["fins"] == 2 else "cuélgalo detrás de la deriva ") + _mnd().how(info, "Timón de dirección", 0, None) if _mnd().how(info, "Timón de dirección", 0, None) else "pon las bisagras detrás de la deriva") +
                     (" y une los dos con una varilla o usa un servo para cada uno." if d["tail"]["fins"] == 2 else "."))
    if "fuselage" in groups:
        steps.append("Ala sobre el fuselaje: encájala en su asiento y sujétala con gomas o tornillos de nylon (no la pegues si quieres desmontarla).")
    fn = _hook("readme_steps")
    if fn is not None:
        steps += [str(x) for x in fn(d) or []]
    if "hatch" in groups:
        steps.append("Tapa de batería: no se pega; sujétala con cinta o con imanes de 6×2 mm.")
    steps.append("Pegamento: cianoacrilato (CA) con activador para las juntas pequeñas; epoxi de 5 minutos para la raíz del ala, la cola y la bancada.")
    return steps


def _color_name(h):
    """Nombre aproximado en español de un color #rrggbb (para pedir el filamento)."""
    import colorsys
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    q, l, s = colorsys.rgb_to_hls(r, g, b)
    if l > 0.93 or (l > 0.88 and s < 0.35):
        return "blanco"
    if l < 0.12:
        return "negro"
    if s < 0.14:
        return "gris claro" if l > 0.6 else "gris" if l > 0.32 else "gris oscuro"
    q *= 360
    if 18 <= q < 70 and l > 0.82:
        return "crema"
    if 15 <= q < 48 and (l < 0.42 or s < 0.4):
        return "marrón"
    n = next(t for a, t in ((14, "rojo"), (38, "naranja"), (68, "amarillo"), (165, "verde"), (195, "turquesa"), (255, "azul"), (290, "morado"), (345, "rosa"), (361, "rojo")) if q < a)
    return n + (" oscuro" if l < 0.3 else " claro" if l > 0.72 else "")


PAINT_HOW = {
    "solid": "La punta de arriba de la deriva va en el color 2.",
    "stripe": "Franja del color 2 a lo largo del fuselaje y una banda cerca de cada punta del ala y de la deriva, con un filete del color 3 al lado.",
    "scallops": "Puntas de llama del color 2 en el borde de ataque de alas y cola, perfiladas con el color 3; el morro, en el color 2.",
    "bands": "Dos bandas anchas del color 2 en cada semiala y detrás en el fuselaje; las puntas del ala, en el color 3.",
    "sunburst": "Rayos del color 2 por la cara de arriba de alas y cola; por debajo, liso, para distinguir si vuela del revés.",
    "checker": "Cuadros del color 2 en las puntas del ala y en el timón; la panza, en el color 3.",
    "camo_simple": "Manchas del color 2 por arriba y todo el color 3 por debajo.",
}


def _paint_guide(d, pieces):
    """LEEME: qué piezas van en cada filamento según la pintura elegida (los mismos repartos que la vista «Acabado» de la página)."""
    p = d.get("paint")
    if not p:
        return []
    camo = p["scheme"] in ("camo_simple", "checker")
    who = {"cowl": "c1" if camo else "c2", "nacelle": "c1" if camo else "c2", "strut": "c3", "gear": "c3", "boom_mount": "c3", "canopy": "clear", "wheel": "tpu"}
    G = OrderedDict((k, []) for k in ("c1", "c2", "c3", "clear", "tpu"))
    for q in pieces:
        G[who.get(q["group"], "c1")].append(q["name"])
    tit = {k: f"Color {i} ({_color_name(p[k])}, {p[k]})" for i, k in enumerate(("c1", "c2", "c3"), 1)}
    tit.update(clear="Transparente (PETG o PLA cristal), o píntala de azul oscuro", tpu="Negro (TPU si tienes; si no, el mismo material)")
    out = []
    for k, names in G.items():
        if names and k == "c1":
            out.append(f"   - {tit[k]}: todo lo demás: alas, cola, mandos y fuselaje ({len(names)} en total).")
        elif names:
            out.append(f"   - {tit[k]}: {', '.join(names)}.")
    out.append("   - Dibujo (pintura en aerosol suave, vinilo o film; pesa menos que cambiar de filamento): " + PAINT_HOW[p["scheme"]])
    return out


def readme(d, pieces, files, info, raw=None):
    if d.get("type") == "flying_wing":                      # LEEME del ala volante (CG desde el borde de ataque central, mezcla…)
        from mech3d import aircraft_fw
        return aircraft_fw.readme(d, pieces, files, info)
    st = flight_stats(d)
    v3 = is_v3(d)
    pr, w = d["print"], d["wing"]
    dens = DENSITY[pr["material"]]
    jname = {"tenon": "espiga (tapón que entra en la pieza vecina)", "pins": "pasadores", "none": "sin junta (pegar a tope)"}[pr["joint"]]
    L = []
    add = L.append
    add("TALLER DE AVIONES RC — Mech3D")
    add("=" * 60)
    add(f"Diseño: {d['name']}")
    if v3:
        add(f"Tipo: {'dos cuerpos (un ala + una cola)' if _twin().y(d) else LAYOUT_NAMES.get(st['layout'], st['layout'])}")
    add(f"Fecha: {time.strftime('%Y-%m-%d %H:%M')}")
    add(f"Material: {MATERIAL_NAME[pr['material']]} ({dens:g} g/cm³)   Cama: {pr['bed'][0]:g}×{pr['bed'][1]:g}×{pr['bed'][2]:g} mm")
    add(f"Juntas: {jname}, holgura {pr['clear']:g} mm, largo {pr['tenon_len']:g} mm" + (f", pasadores Ø{pr['pin_d']:g} mm" if pr["joint"] == "pins" else ""))
    add("")
    add(f"1) PIEZAS ({len(pieces)})")
    add("   Cada archivo ya viene girado para imprimir: apoyado sobre su cara de corte (o la más plana) y centrado.")
    total = 0.0
    for p, f in zip(pieces, files):
        if "print_size" in p:               # piezas ligeras de aircraft_build (ya traen postura, tamaño y peso)
            size, fits, m = p["print_size"], p["fits_bed"], p["mass_g"]
        else:
            R, size, fits = _orient(p["verts"], p["bases"], pr["bed"], p["fallback"])
            m = _mass(p, dens)
        total += m
        add(f"   - {f}: {p['name']} — {size[0]:.0f}×{size[1]:.0f}×{size[2]:.0f} mm — {m:.0f} g — " + ("cabe en la cama" if fits else "¡NO CABE en la cama! añade un corte"))
    add(f"   Peso estimado de todas las piezas: {total:.0f} g (objetivo del avión listo para volar: {d['mass']['target_g']:.0f} g,")
    add("   que incluye motor, hélice, batería, servos y receptor).")
    add("   Las piezas macizas se calculan con 2 perímetros y 15 % de relleno; las huecas, tal cual (paredes impresas al 100 %).")
    add("")
    add("2) LARGUEROS A CORTAR (tubo o varilla de carbono, o varilla de madera dura)")
    any_spar = False
    nm = {"wing": ("Ala", 2, "uno por semiala"), "htail": ("Estabilizador", 2, "uno por lado"), "vtail": ("Deriva", 1, "")}
    if v3:
        nm = {k: (surf_names(d, k)[0], 2 if surf_names(d, k)[2] else 1, "uno por lado" if surf_names(d, k)[2] else "") for k in SURF_ORDER
              if k == "wing" or d[k]["on"]}
    for k in nm:
        whole = _twin().readme_tubes(d, k, (info.get(k) or {}).get("spars", []), pr["clear"]) if v3 else None
        for t in whole or []:
            any_spar = True
            add("   - " + t)
        for s in (info.get(k) or {}).get("spars", []) if not whole else []:
            label, cnt, txt = nm[k]
            if s.get("straight") and s.get("kind") != "printed":        # recto (aircraft_mandos)
                any_spar = True
                add(f"   - {label}: {_mnd().spar_text(s, pr['clear'], cnt, bool(d[k].get('one_piece')))}.")
                continue
            if "from" in s:
                txt = f"{txt}, tramo de {s['from']:.0f} a {s['to']:.0f} mm de la raíz".lstrip(", ")
            if s.get("kind", "tube") != "tube":           # varilla, pletina o viga impresa (anexo 3)
                any_spar = any_spar or s.get("kind") != "printed"
                add(f"   - {label}: " + ("" if s.get("kind") == "printed" else f"{cnt} × ") + _ctx().spar_text(s, pr["clear"]) + ".")
                continue
            any_spar = True
            add(f"   - {label}: {cnt} × Ø{s['d']:g} mm de {s['length'] - 2:.0f} mm de largo" + (f" ({txt})" if txt else "") +
                f", al {s['pos'] * 100:.0f} % de la cuerda. El agujero es de Ø{s['d'] + pr['clear']:g} mm" +
                (" y sale por la punta." if "from" not in s or s["to"] >= d[k].get("span", 0) / 2 - 1 > 0 else "."))
    if not any_spar:
        add("   - Este diseño no lleva largueros.")
    for x in _mnd().readme_of(info)[0]:
        add(f"   - {x}")
    if v3:
        npin = sum(2 if d["tail"]["fins"] == 2 else 1 for _ in range(((info.get("vtail") or {}).get("link") or {}).get("pins", 0)))
        if npin:
            add(f"   - Unión de la deriva: {npin} pasadores Ø{pr['pin_d']:g} mm (filamento, varilla o madera).")
        fn = _hook("readme_shopping")
        lines = [str(x) for x in (fn(d) or [])] if fn is not None else []
        if lines:
            add("")
            add("   OTRAS COSAS QUE HAY QUE COMPRAR")
            for x in lines:
                add(f"   - {x}")
    add("")
    add("3) CENTRO DE GRAVEDAD (CG)")
    add(f"   Recomendado: {st['cg_x']:.0f} mm desde la punta del morro (rango seguro {st['cg_min']:.0f}–{st['cg_max']:.0f} mm,")
    if v3:
        add(f"   calculado con todas las alas y la cola: el punto neutro está a {st['np_x']:.0f} mm y queda un margen de estabilidad del "
            f"{st['static_margin'] * 100:.0f} % de la cuerda media, que mide {st['mac']:.0f} mm).")
    else:
        add(f"   es decir 25–33 % de la cuerda media aerodinámica de {st['mac']:.0f} mm, que empieza a {st['mac_x']:.0f} mm del morro).")
    add("   Cómo comprobarlo: con todo montado (batería incluida) apoya el avión con dos dedos bajo las alas a esa distancia")
    add("   del morro. Debe quedar horizontal o con el morro un poco hacia abajo.")
    from mech3d import aircraft_equilibrio as eq
    for t in eq.en_leeme(d, pieces, raw):                # dónde va la batería y cuánto plomo: lo mismo que dice la página
        add("   " + t)
    add("   Nunca vueles con el CG más atrás del rango: el avión se vuelve inestable.")
    add("")
    add("4) ORDEN DE PEGADO")
    steps = ["Prueba cada junta en seco antes de pegar; si aprieta, lija un poco la espiga. Lija ligeramente las caras de corte."]
    groups = {p["group"] for p in pieces}
    if "fuselage" in groups:
        steps.append("Fuselaje: pega los trozos del morro hacia la cola" +
                     (" (el manguito de cada trozo entra en el siguiente)." if pr["joint"] == "tenon" else "."))
        half = sorted(p["name"] for p in pieces if p["group"] == "fuselage" and p["id"][-1:] in "ab" and p["id"][-2:-1].isdigit())
        if half:                                              # (sólo con print.fit: aircraft._split_loose)
            steps.append("El ala atraviesa un trozo entero del fuselaje, que va en dos mitades: " + "; ".join(f"«{x}»" for x in half) +
                         ". Une primero la de abajo a los trozos vecinos; la de arriba se pone cuando el ala ya está en su asiento, pegada a los trozos vecinos.")
    steps.append("Ala: pega cada semiala de la raíz a la punta" + (" (la espiga entra en el hueco de la pieza siguiente)." if pr["joint"] == "tenon" else "."))
    steps[-1] += _mnd().early(info, "wing")
    steps.append("Une las dos semialas por la raíz" + (" con la llave central" if any(p["id"] == "wing_key" for p in pieces) else "") +
                 ("; mete los largueros por la raíz" if any(q.get("straight") for q in (info.get("wing") or {}).get("spars", [])) else "; mete los largueros por las puntas") +
                 " con un poco de pegamento y espera a que seque con el diedro correcto.")
    if "aileron" in groups and not isinstance(w.get("controls"), list):
        steps.append(f"Alerones: colócalos detrás del ala {_mnd().how(info, 'Alerón', w['ailerons']['gap'])}.")
    steps += _ctx().readme_steps(d, groups, info) + _mnd().readme_of(info, d)[1]               # flaps, flaperones, spoilers y servos (anexo 3); nada en diseños viejos
    if "htail" in groups:
        steps.append("Estabilizador: " + ("une sus dos mitades con la llave central, " if any(p["id"] == "htail_key" for p in pieces) else "une sus dos mitades, ") +
                     "pásalo por su ranura del fuselaje y pégalo bien centrado y perpendicular a la deriva.")
    if "elevator" in groups:
        steps.append(_mnd().elevator_step(info, d))
    if "vtail" in groups:
        steps.append("Deriva: encájala en su ranura sobre el fuselaje y pégala vertical (comprueba con una escuadra).")
        steps[-1] += _mnd().early(info, "vtail", True)
    if "rudder" in groups:
        hw = _mnd().how(info, "Timón de dirección", 0, None)
        steps.append(f"Timón de dirección: cuélgalo detrás de la deriva {hw}." if hw else "Timón de dirección: ponle bisagras detrás de la deriva.")
    if "fuselage" in groups:
        steps.append("Ala sobre el fuselaje: encájala en su asiento y sujétala con gomas o tornillos de nylon (no la pegues si quieres desmontarla).")
    if "hatch" in groups:
        steps.append("Tapa de batería: no se pega; sujétala con cinta o con imanes de 6×2 mm.")
    steps.append("Pegamento: cianoacrilato (CA) con activador para las juntas pequeñas; epoxi de 5 minutos para la raíz del ala y la bancada.")
    if v3:
        steps = _steps_v3(d, groups, pieces, info)
    for i, s in enumerate(steps, 1):
        add(f"   {i}. {s}")
    add("")
    if v3 and _twin().y(d):
        add("   Antes de volar: carga las dos baterías a la vez y aterriza antes de que se agoten. Si un motor se para, el avión gira hacia ese lado: corta el gas y planea.")
        add("")
    add("5) CONSEJOS DE IMPRESIÓN")
    sm = w["structure"]
    if sm["mode"] == "shell":
        per = max(1, round(sm["wall"] / 0.4))
        add(f"   - Ala hueca: pared de {sm['wall']:g} mm = {per} perímetro(s) de 0.4 mm, 0 % de relleno y sin capas superiores/inferiores extra.")
    elif sm["mode"] == "geodesic":
        add(f"   - Ala geodésica: piel de {sm['wall']:g} mm con costillas en diagonal; 0 % de relleno.")
    elif sm["mode"] == "skeleton":
        add("   - Ala en esqueleto (sin piel): 2 perímetros y 10–15 % de relleno; después cúbrela con film termoadhesivo (plancha a ~110 °C).")
    add("   - Piezas macizas: 2 perímetros y 10–15 % de relleno.")
    add("   - Las piezas apoyadas sobre su cara de corte no necesitan soportes.")
    if any(q.get("ledge") for q in info.values() if isinstance(q, dict)):
        add("   - Menos los trozos de ala o de cola donde acaba un mando antes de la punta: por detrás les queda un saliente en el aire. Ponle un soporte sólo ahí (en árbol, desde la cama).")
    add("   - Imprime primero una junta de prueba si es tu primera vez: la holgura correcta depende de tu impresora.")
    add("")
    col = _paint_guide(d, pieces) if v3 else []
    if col:
        add("6) COLORES (como en la vista «Acabado»; son una idea, cámbialos a tu gusto)")
        for x in col:
            add(x)
        add("")
    add(f"Datos de vuelo: superficie alar {st['wing_area_dm2']:.1f} dm², alargamiento {st['aspect_ratio']:.1f}, carga alar {st['wing_loading']:.0f} g/dm²"
        + (f", volumen de cola horizontal {st['vh']:.2f}" if st["vh"] is not None else "") + (f", vertical {st['vv']:.3f}" if st["vv"] is not None else "") + ".")
    return "\r\n".join(L) + "\r\n"


def export_zip(d, fmt="stl", raw=None):
    """ZIP de /export: lo arma mech3d/aircraft_build.py en paralelo con la misma postura (print_matrix) que /build."""
    from mech3d import aircraft_build
    return aircraft_build.export_zip(d, fmt, raw)


def export_zip_serial(d, fmt="stl"):
    import io, tempfile, zipfile
    fmts = ["stl", "step"] if fmt == "both" else [fmt if fmt in ("stl", "step") else "stl"]
    pieces, warns, info, _ = assemble(d)
    buf = io.BytesIO()
    files = []
    with BUILD_LOCK, tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, p in enumerate(pieces, 1):
            base = _fname(i, p["name"])
            sh, _, _ = _oriented(p, d["print"]["bed"])
            for t in fmts:
                path = os.path.join(tmp, f"{base}.{t}")
                if t == "stl":
                    export_stl(sh, path, tolerance=0.02, angular_tolerance=0.15)
                else:
                    export_step(sh, path)
                z.write(path, f"{base}.{t}")
            files.append(base + "." + fmts[0])
        z.writestr("LEEME.txt", readme(d, pieces, files, info))
        z.writestr("diseno.json", json.dumps(d, ensure_ascii=False, indent=1))
    return buf.getvalue()
